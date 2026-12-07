#!/usr/bin/python3
"""Pruebas de los perfiles de la app (sin ventana ni hardware). Uso: python3 test_tuf_fans.py"""
import json
import os
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tuf_fans_comun as app
A, B = [20, 30, 40, 50, 60], [30, 40, 60, 80, 100]


class ProfilesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = self.tmp.name

    def load(self):
        return app.CurveProfiles(self.dir)

    def write(self, name, content):
        with open(os.path.join(self.dir, name), "w") as f:
            f.write(content if isinstance(content, str) else json.dumps(content))

    def names(self, p):
        return [i["nombre"] for i in p.items]

    def test_first_run_and_migration(self):
        self.assertEqual(self.load().current, {"nombre": "Mi curva", "cpu": app.DEFAULT_CURVE, "gpu": app.DEFAULT_CURVE})
        self.write("curvas.json", {"cpu": A, "gpu": B})
        self.assertEqual(self.load().current, {"nombre": "Mi curva", "cpu": A, "gpu": B})

    def test_create_edit_rename_and_reload(self):
        p = self.load()
        p.add("  Jugar ñandú 🎮 ")
        p.set_curves({"cpu": A, "gpu": B})
        p.save()
        q = self.load()
        self.assertEqual(q.current, {"nombre": "Jugar ñandú 🎮", "cpu": A, "gpu": B})
        self.assertEqual(q.items[0]["cpu"], app.DEFAULT_CURVE)      # editar uno no toca al otro
        q.rename("Noche")
        q.save()
        self.assertEqual((self.names(self.load()), self.load().active), (["Mi curva", "Noche"], 1))

    def test_names(self):
        p = self.load()
        for bad in ("", "   ", "mi CURVA", " Mi curva ", "x" * 41, None, 5):
            self.assertIsNotNone(p.name_error(bad), bad)
        self.assertIsNone(p.name_error("Otro"))
        self.assertIsNone(p.name_error("MI CURVA", p.current))      # cambiar solo mayúsculas

    def test_delete_keeps_at_least_one(self):
        p = self.load()
        p.add("B")
        p.add("C")
        p.active = 1
        p.delete()
        self.assertEqual((self.names(p), p.current["nombre"]), (["Mi curva", "C"], "C"))
        p.delete()
        p.delete()
        self.assertEqual(self.names(p), ["Mi curva"])

    def test_damaged_file_keeps_a_copy_and_good_profiles(self):
        good = {"nombre": "Bueno", "cpu": A, "gpu": B}
        for content, names in (("{roto", ["Mi curva"]), ("[]", ["Mi curva"]), ({"perfiles": []}, ["Mi curva"]),
                               ({"perfiles": [good, {"nombre": "Malo", "cpu": [1], "gpu": B}]}, ["Bueno"])):
            self.write("perfiles.json", content)
            self.assertEqual(self.names(self.load()), names)
        self.assertTrue(os.path.exists(os.path.join(self.dir, "perfiles.json.dañado")))

    def test_matches_what_the_service_is_running(self):
        p = self.load()
        p.add("Jugar")
        p.set_curves({"cpu": A, "gpu": B})
        p.active = 0
        p.select_matching({"cpu": A, "gpu": B})
        self.assertEqual(p.current["nombre"], "Jugar")
        p.select_matching({"cpu": B, "gpu": B})                     # ninguno coincide: no cambia nada
        self.assertEqual((p.current["nombre"], p.current["cpu"]), ("Jugar", A))

    def test_settings_and_autostart(self):
        auto = os.path.join(self.dir, "autostart", "x.desktop")
        s = app.Settings(self.dir, auto)
        self.assertEqual((s["mantener"], s["aplicar_curva"], s.autostart), (False, False, False))
        s["mantener"] = True
        s.autostart = True
        s = app.Settings(self.dir, auto)
        self.assertEqual((s["mantener"], s["aplicar_curva"], s.autostart), (True, False, True))
        s.autostart = False
        s.autostart = False
        self.assertFalse(app.Settings(self.dir, auto).autostart)
        self.write("ajustes.json", '{"mantener": "sí", "aplicar_curva": true}')
        s = app.Settings(self.dir, auto)
        self.assertEqual((s["mantener"], s["aplicar_curva"]), (False, True))
        self.write("ajustes.json", "[roto")
        self.assertFalse(app.Settings(self.dir, auto)["mantener"])

    def test_locked_kernel(self):
        path = os.path.join(self.dir, "lockdown")
        self.assertFalse(app.locked_down(path))                     # kernel sin lockdown
        for text, locked in (("[none] integrity confidentiality", False), ("none [integrity] confidentiality", True),
                             ("none integrity [confidentiality]", True), ("", False)):
            self.write("lockdown", text + "\n")
            self.assertEqual(app.locked_down(path), locked, text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
