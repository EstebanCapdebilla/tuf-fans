#!/usr/bin/python3
"""Prueba la app entera con bandeja, servicio y pantalla simulados. Uso: dbus-run-session python3 test_bandeja.py"""
import json, os, subprocess, sys, tempfile, time

sys.dont_write_bytecode = True
import gi
from gi.repository import Gio, GLib

here = os.path.dirname(os.path.abspath(__file__))
DAEMON = """
import sys; sys.dont_write_bytecode = True; sys.path.insert(0, sys.argv[1])
import test_tuf_fansd as t
class S:
    cpu = lambda self: 58.0
    gpu = lambda self, now: 66.0
t.fansd.Server(t.fansd.Controller(t.FakeEc(), S()), sys.argv[2], None).run()
"""
tmp = tempfile.mkdtemp(prefix="bandeja-")
sock, config, lockdown = tmp + "/sock", tmp + "/config", tmp + "/lockdown"
with open(tmp + "/asusctl", "w") as f:              # no se cambia el modo de rendimiento de verdad
    f.write(f'#!/bin/sh\necho "$@" >> {tmp}/asusctl.log\n')
os.chmod(tmp + "/asusctl", 0o755)


def set_lockdown(text):
    with open(lockdown, "w") as f:
        f.write(text)


set_lockdown("[none] integrity confidentiality\n")
env = dict(os.environ, XDG_CONFIG_HOME=config, TUF_FANS_SOCKET=sock, TUF_FANS_LOCKDOWN=lockdown,
           PATH=tmp + ":" + os.environ["PATH"], GDK_BACKEND="broadway", BROADWAY_DISPLAY=":9",
           G_DEBUG="fatal-criticals", GSK_RENDERER="cairo", ADW_DISABLE_PORTAL="1", GDK_DEBUG="no-portals")
bus, loop, registered = Gio.bus_get_sync(Gio.BusType.SESSION), GLib.MainContext.default(), []
XML = """<node><interface name="org.kde.StatusNotifierWatcher"><method name="RegisterStatusNotifierItem">
<arg type="s" direction="in"/></method></interface></node>"""


def on_register(_b, sender, _p, _i, _m, params, invocation):
    registered.append((sender, params.unpack()[0]))
    invocation.return_value(None)


bus.register_object("/StatusNotifierWatcher", Gio.DBusNodeInfo.new_for_xml(XML).interfaces[0], on_register, None, None)


def wait(condition, what, timeout=8):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        while loop.iteration(False):
            pass
        if condition():
            print("  ok  ", what, flush=True)
            return
        time.sleep(0.05)
    raise SystemExit(f"  FALLO  {what}")


def call(path, interface, method, args=None, reply=None):
    return bus.call_sync(registered[-1][0], path, interface, method, args, reply and GLib.VariantType(reply),
                         Gio.DBusCallFlags.NONE, 5000).unpack()


def menu():
    layout = call("/MenuBar", "com.canonical.dbusmenu", "GetLayout", GLib.Variant("(iias)", (0, -1, [])), "(u(ia{sv}av))")
    return {p.get("label", f"---{i}"): (i, p) for i, p, _ in layout[1][2]}


def click(label):
    call("/MenuBar", "com.canonical.dbusmenu", "Event",
         GLib.Variant("(isvu)", (menu()[label][0], "clicked", GLib.Variant("i", 0), 0)))


def marked():
    return [k for k, (_, p) in menu().items() if p.get("toggle-state") == 1]


def prop(name):
    return call("/StatusNotifierItem", "org.freedesktop.DBus.Properties", "Get",
                GLib.Variant("(ss)", ("org.kde.StatusNotifierItem", name)), "(v)")[0]


def service():
    import socket
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(3)
        s.connect(sock)
        return json.loads(s.makefile().readline())


def start(*args):
    return subprocess.Popen([here + "/tuf-fans", *args], env=env)


def window_open():
    return bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "NameHasOwner",
                         GLib.Variant("(s)", ("local.tuf.Fans",)), None, 0, 2000).unpack()[0]


def close_window():
    bus.call_sync("local.tuf.Fans", "/local/tuf/Fans", "org.gtk.Actions", "Activate",
                  GLib.Variant("(sava{sv})", ("salir", [], {})), None, 0, 3000)


def activate():
    call("/StatusNotifierItem", "org.kde.StatusNotifierItem", "Activate", GLib.Variant("(ii)", (0, 0)))


def order(**message):
    import socket
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(3)
        s.connect(sock)
        s.sendall(json.dumps(message).encode() + b"\n")
        s.recv(999)


def pss(pid):
    with open(f"/proc/{pid}/smaps_rollup") as f:
        return int(next(l for l in f if l.startswith("Pss:")).split()[1]) / 1024


def own_watcher():
    return Gio.bus_own_name_on_connection(bus, "org.kde.StatusNotifierWatcher", Gio.BusNameOwnerFlags.NONE, None, None)


os.makedirs(config + "/tuf-fans")
profiles = [{"nombre": "Mi_curva", "cpu": [25, 35, 50, 79, 96], "gpu": [25, 35, 50, 70, 90]},
            {"nombre": "Jugar", "cpu": [40, 50, 70, 90, 100], "gpu": [40, 50, 70, 90, 100]}]
with open(config + "/tuf-fans/perfiles.json", "w") as f:
    json.dump({"activo": "Mi_curva", "perfiles": profiles}, f)
procs = [subprocess.Popen(["gtk4-broadwayd", ":9"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL),
         subprocess.Popen([sys.executable, "-c", DAEMON, here, sock])]
try:
    wait(lambda: os.path.exists(sock), "servicio simulado en marcha")
    time.sleep(0.5)
    print("Inicio con el equipo, antes de que exista la bandeja")
    app = start("--bandeja")
    procs.append(app)
    time.sleep(2)
    watcher = own_watcher()
    wait(lambda: registered, "se registra cuando aparece la bandeja")
    wait(lambda: marked() == ["BIOS"], "arranca en BIOS (no se pidió aplicar la curva)")
    assert service()["mode"] == "auto"
    assert prop("IconName") == "local.tuf.Fans-tray" and prop("Menu") == "/MenuBar"
    call("/StatusNotifierItem", "org.freedesktop.DBus.Properties", "GetAll", GLib.Variant("(s)", ("org.kde.StatusNotifierItem",)))
    print("  ok   propiedades del icono:", list(menu()))

    print("Menú de la bandeja")
    click("Curva: Jugar")
    wait(lambda: service()["mode"] == "curve" and service()["curves"]["cpu"] == profiles[1]["cpu"], "pone la curva Jugar")
    wait(lambda: marked() == ["Curva: Jugar"] and "Jugar" in prop("ToolTip")[3], "el menú y el texto lo reflejan")
    click("Curva: Mi__curva")
    wait(lambda: service()["curves"]["cpu"] == profiles[0]["cpu"], "cambia a otro perfil")
    click("Velocidad fija")
    wait(lambda: service()["mode"] == "manual", "pasa a velocidad fija")
    click("BIOS")
    wait(lambda: service()["mode"] == "auto", "vuelve a la BIOS")

    print("Salir")
    click("Curva: Jugar")
    wait(lambda: service()["mode"] == "curve", "curva puesta")
    click("Salir")
    wait(lambda: app.poll() is not None, "el programa termina")
    assert app.returncode == 0, app.returncode
    wait(lambda: service()["mode"] == "auto", "y los ventiladores vuelven a la BIOS")

    print("Inicio con «Poner también la curva» y «Mantener al salir»")
    with open(config + "/tuf-fans/ajustes.json", "w") as f:
        json.dump({"mantener": True, "aplicar_curva": True}, f)
    registered.clear()
    app = start("--bandeja")
    procs.append(app)
    wait(lambda: registered, "se registra en la bandeja")
    wait(lambda: service()["mode"] == "curve" and service()["curves"]["cpu"] == profiles[1]["cpu"], "pone el último perfil solo")
    click("Salir")
    wait(lambda: app.poll() is not None, "el programa termina")
    time.sleep(1.5)
    assert service()["mode"] == "curve"
    print("  ok   la curva sigue puesta tras salir")

    print("Apertura normal: no aplica nada por su cuenta")
    order(cmd="auto")
    with open(config + "/tuf-fans/ajustes.json", "w") as f:
        json.dump({"mantener": False, "aplicar_curva": True}, f)
    registered.clear()
    app = start()
    procs.append(app)
    wait(lambda: registered, "se registra en la bandeja")
    wait(window_open, "abre la ventana, en otro proceso")
    time.sleep(1.5)
    assert service()["mode"] == "auto"
    print("  ok   no pone ninguna curva sola")

    print("Ventana y bandeja se reparten el trabajo")
    order(cmd="curve", cpu=profiles[1]["cpu"], gpu=profiles[1]["gpu"], keep=True)      # lo que envía la ventana
    wait(lambda: service()["mode"] == "curve" and not service()["keep"], "la bandeja se hace cargo del control")
    wait(lambda: marked() == ["Curva: Jugar"], "y marca el perfil que corresponde")
    close_window()
    wait(lambda: not window_open(), "la ventana se cierra y libera su memoria")
    time.sleep(1.5)
    assert service()["mode"] == "curve" and app.poll() is None
    print(f"  ok   la curva sigue puesta; la bandeja usa {pss(app.pid):.0f} MB")
    activate()
    wait(window_open, "un clic en el icono la vuelve a abrir")
    activate()
    second = start()
    wait(lambda: second.poll() is not None, "abrirla dos veces no duplica nada")
    assert len(registered) == 1
    click("Curva: Mi__curva")
    wait(lambda: service()["curves"]["cpu"] == profiles[0]["cpu"], "cambiar desde la bandeja con la ventana abierta")
    time.sleep(2.5)
    assert service()["curves"]["cpu"] == profiles[0]["cpu"]
    print("  ok   la ventana lo respeta, no lo deshace")
    with open(config + "/tuf-fans/ajustes.json", "w") as f:
        json.dump({"mantener": True, "aplicar_curva": False}, f)
    wait(lambda: service()["keep"], "un cambio en Ajustes llega a la bandeja")
    with open(config + "/tuf-fans/ajustes.json", "w") as f:
        json.dump({"mantener": False, "aplicar_curva": False}, f)
    wait(lambda: not service()["keep"], "y también al quitarlo")
    click("Salir")
    wait(lambda: app.poll() is not None and not window_open(), "Salir cierra la bandeja y la ventana")
    wait(lambda: service()["mode"] == "auto", "y vuelve a la BIOS")

    print("La bandeja muere de golpe")
    registered.clear()
    app = start("--bandeja")
    procs.append(app)
    wait(lambda: registered and marked() == ["BIOS"], "se registra en la bandeja y recibe el estado")
    click("Curva: Jugar")
    wait(lambda: service()["mode"] == "curve", "curva puesta")
    app.kill()
    wait(lambda: service()["mode"] == "auto", "los ventiladores vuelven a la BIOS")

    print("Kernel EAC: el servicio no puede funcionar")
    procs[1].terminate()
    procs[1].wait()
    os.unlink(sock)
    set_lockdown("none [integrity] confidentiality\n")
    with open(config + "/tuf-fans/ajustes.json", "w") as f:
        json.dump({"mantener": False, "aplicar_curva": True}, f)
    registered.clear()
    app = start("--bandeja")
    procs.append(app)
    wait(lambda: registered and "Kernel EAC" in prop("ToolTip")[3], "la bandeja explica lo que pasa")
    labels = [label for label in menu() if not label.startswith("---")]
    assert labels == ["Abrir TUF Fans", "Modo Silencioso", "Modo Equilibrado", "Modo Turbo", "Salir"], labels
    click("Modo Silencioso")
    wait(lambda: os.path.exists(tmp + "/asusctl.log"), "cambia el modo de rendimiento")
    with open(tmp + "/asusctl.log") as f:
        assert f.read() == "profile set Quiet\n"
    activate()
    wait(window_open, "la ventana se abre")
    time.sleep(2.5)
    assert window_open() and app.poll() is None
    click("Salir")
    wait(lambda: app.poll() is not None and not window_open(), "Salir cierra las dos")

    print("Escritorio sin bandeja")
    Gio.bus_unown_name(watcher)
    app = start()
    procs.append(app)
    wait(window_open, "abre la ventana")
    time.sleep(1)
    close_window()
    wait(lambda: app.poll() is not None, "cerrar la ventana termina el programa")
    print("TODO CORRECTO")
finally:
    for p in procs:
        if p.poll() is None:
            p.terminate()
