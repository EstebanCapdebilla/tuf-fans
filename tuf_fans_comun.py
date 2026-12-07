"""Partes de TUF Fans que comparten la bandeja y la ventana. No carga GTK, para que la bandeja sea ligera."""
import glob
import json
import os
import shutil
import socket

from gi.repository import Gio, GLib

SOCKET_PATH = os.environ.get("TUF_FANS_SOCKET", "/run/tuf-fans/sock")
# Con el kernel bloqueado (el EAC de CachyOS, para Fortnite) nadie puede hablar con el EC.
LOCKDOWN_FILE = os.environ.get("TUF_FANS_LOCKDOWN", "/sys/kernel/security/lockdown")
LOCKED_TEXT = "Kernel EAC: los ventiladores los controla la BIOS"
ASUSCTL = shutil.which("asusctl")
PROFILE_FILE = "/sys/firmware/acpi/platform_profile"
PROFILES = [("quiet", "Quiet", "Silencioso"), ("balanced", "Balanced", "Equilibrado"),
            ("performance", "Performance", "Turbo")]
# RPM medidas en este portátil para cada porcentaje. El firmware nombra los ventiladores al revés:
# fan1 (cpu_fan) es el derecho, el de la GPU, y fan2 (gpu_fan) es el izquierdo, el de la CPU.
PERCENT = (20, 30, 40, 50, 60, 70, 80, 90, 100)
FANS = [("cpu", 2, "CPU (izquierdo)", (1613, 2286, 2945, 3466, 3978, 4439, 4881, 5254, 5664)),
        ("gpu", 1, "GPU (derecho)", (1430, 2143, 2822, 3401, 3965, 4445, 4918, 5314, 5780))]
# Igual que en tuf-fansd: puntos de la curva y temperatura a la que la protección pone el 100 %
CURVE_TEMPS, HOT = (40, 50, 60, 70, 80), {"cpu": 85, "gpu": 82}
DEFAULT_CURVE = [25, 35, 50, 70, 90]
CONFIG_DIR = os.path.join(GLib.get_user_config_dir(), "tuf-fans")
APP_ID = "local.tuf.Fans"
AUTOSTART_FILE = os.path.join(GLib.get_user_config_dir(), "autostart", APP_ID + ".desktop")
AUTOSTART = """[Desktop Entry]
Type=Application
Name=TUF Fans
Exec=/usr/local/bin/tuf-fans --bandeja
Icon=local.tuf.Fans
"""


def read(path):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return None


def locked_down(path=LOCKDOWN_FILE):
    text = read(path)
    return bool(text) and "[none]" not in text


def set_profile(name, done):
    """Cambia el modo de rendimiento con asusctl y llama a done(correcto)."""
    def finished(process, result):
        try:
            process.wait_check_finish(result)
            done(True)
        except GLib.Error:
            done(False)
    try:
        process = Gio.Subprocess.new([ASUSCTL or "asusctl", "profile", "set", name],
                                     Gio.SubprocessFlags.STDOUT_SILENCE | Gio.SubprocessFlags.STDERR_SILENCE)
    except GLib.Error:
        done(False)
        return
    process.wait_check_async(None, finished)


def find_hwmon(*names):
    return next((d for d in sorted(glob.glob("/sys/class/hwmon/hwmon*")) if read(d + "/name") in names), "")


def interpolate(x, xs, ys):
    x = min(max(x, xs[0]), xs[-1])
    for i in range(1, len(xs)):
        if x <= xs[i]:
            return ys[i - 1] + (ys[i] - ys[i - 1]) * (x - xs[i - 1]) / (xs[i] - xs[i - 1])


def thousands(n):
    return f"{n:,}".replace(",", ".")


def round_rpm(pct, rpms):
    return int(round(interpolate(pct, PERCENT, rpms), -2))


def write_file(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w") as f:
        f.write(text)
    os.replace(path + ".tmp", path)


def valid_curve(curve):
    return (isinstance(curve, list) and len(curve) == len(CURVE_TEMPS) and curve == sorted(curve)
            and all(type(p) is int and 20 <= p <= 100 for p in curve))


class CurveProfiles:
    """Perfiles con nombre, cada uno con la curva de los dos ventiladores. Siempre hay al menos uno."""
    MAX_NAME = 40

    def __init__(self, folder=CONFIG_DIR):
        self.path = os.path.join(folder, "perfiles.json")
        self.items, self.active = [], 0
        try:
            with open(self.path) as f:
                data = json.load(f)
            for p in data["perfiles"]:
                if not self.name_error(p["nombre"]) and valid_curve(p["cpu"]) and valid_curve(p["gpu"]):
                    self.items.append({key: p[key] for key in ("nombre", "cpu", "gpu")})
            if len(self.items) != len(data["perfiles"]):
                raise ValueError("hay perfiles no válidos")
            self.active = next((i for i, p in enumerate(self.items) if p["nombre"] == data.get("activo")), 0)
        except FileNotFoundError:
            pass
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            try:                        # no se pierde lo que hubiera: queda una copia
                with open(self.path, "rb") as old, open(self.path + ".dañado", "wb") as copy:
                    copy.write(old.read())
            except OSError:
                pass
        if not self.items:
            self.items = [{"nombre": "Mi curva", **self.old_curves(folder)}]

    @staticmethod
    def old_curves(folder):
        """La versión anterior guardaba una sola curva, en curvas.json."""
        try:
            with open(os.path.join(folder, "curvas.json")) as f:
                data = json.load(f)
            if valid_curve(data["cpu"]) and valid_curve(data["gpu"]):
                return {"cpu": data["cpu"], "gpu": data["gpu"]}
        except (OSError, ValueError, KeyError, TypeError):
            pass
        return {"cpu": list(DEFAULT_CURVE), "gpu": list(DEFAULT_CURVE)}

    @property
    def current(self):
        return self.items[self.active]

    def name_error(self, name, ignore=None):
        """Motivo por el que no vale ese nombre, o None. `ignore` es el perfil que se está renombrando."""
        if not isinstance(name, str) or not name.strip():
            return "Escribe un nombre"
        if len(name.strip()) > self.MAX_NAME:
            return f"Como mucho {self.MAX_NAME} caracteres"
        if any(p is not ignore and p["nombre"].casefold() == name.strip().casefold() for p in self.items):
            return "Ya hay un perfil con ese nombre"

    def set_curves(self, curves):
        self.current.update(cpu=list(curves["cpu"]), gpu=list(curves["gpu"]))

    def add(self, name):
        """Crea un perfil a partir del actual y lo activa."""
        self.items.append({"nombre": name.strip(), "cpu": list(self.current["cpu"]), "gpu": list(self.current["gpu"])})
        self.active = len(self.items) - 1

    def rename(self, name):
        self.current["nombre"] = name.strip()

    def delete(self):
        if len(self.items) > 1:
            del self.items[self.active]
            self.active = min(self.active, len(self.items) - 1)

    def select_matching(self, curves):
        """Elige el perfil que tiene esas curvas (el actual tiene preferencia). Devuelve si lo hay."""
        for i in [self.active] + list(range(len(self.items))):
            if all(self.items[i][k] == curves[k] for k in ("cpu", "gpu")):
                self.active = i
                return True
        return False

    def save(self):
        write_file(self.path, json.dumps({"activo": self.current["nombre"], "perfiles": self.items},
                                         ensure_ascii=False, indent=1))


class Settings:
    """Ajustes sueltos de la app. El inicio con el equipo es un archivo estándar de autoarranque."""
    KEYS = ("mantener", "aplicar_curva")

    def __init__(self, folder=CONFIG_DIR, autostart=AUTOSTART_FILE):
        self.path, self.autostart_path = os.path.join(folder, "ajustes.json"), autostart
        self.values = dict.fromkeys(self.KEYS, False)
        try:
            with open(self.path) as f:
                data = json.load(f)
            self.values.update({k: data[k] for k in self.KEYS if isinstance(data.get(k), bool)})
        except (OSError, ValueError, AttributeError):
            pass

    def __getitem__(self, key):
        return self.values[key]

    def __setitem__(self, key, value):
        self.values[key] = bool(value)
        write_file(self.path, json.dumps(self.values))

    @property
    def autostart(self):
        text = read(self.autostart_path)
        return text is not None and "Hidden=true" not in text

    @autostart.setter
    def autostart(self, on):
        if on:
            write_file(self.autostart_path, AUTOSTART)
        elif os.path.exists(self.autostart_path):
            os.unlink(self.autostart_path)


class Service:
    """Conexión con tuf-fansd. Llama a on_change(primero) con cada estado que llega y al perder la conexión."""

    def __init__(self, on_change):
        self.on_change, self.status, self.error, self.locked = on_change, None, "", False
        self.sock, self.buffer, self.watch = None, b"", 0

    def connect(self):
        if self.sock:
            return
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.setblocking(False)
        try:
            s.connect(SOCKET_PATH)
        except OSError as e:
            s.close()
            self.locked = locked_down()
            self.error = (LOCKED_TEXT if self.locked else
                          "Tu usuario no tiene permiso para usar el servicio" if isinstance(e, PermissionError)
                          else "El servicio tuf-fansd no está activo")
            return
        self.sock, self.buffer, self.error, self.locked = s, b"", "", False
        self.watch = GLib.io_add_watch(s.fileno(), GLib.PRIORITY_DEFAULT,
                                       GLib.IOCondition.IN | GLib.IOCondition.HUP, self.on_data)

    def close(self):
        if self.watch:
            GLib.source_remove(self.watch)
        if self.sock:
            self.sock.close()
        self.sock, self.watch, self.status = None, 0, None

    def on_data(self, *_args):
        try:
            data = self.sock.recv(4096)
        except BlockingIOError:
            return True
        except OSError:
            data = b""
        if not data:
            self.watch = 0      # al devolver False, GLib retira la fuente
            self.close()
            self.on_change(False)
            return False
        *lines, self.buffer = (self.buffer + data).split(b"\n")
        if lines:
            first = self.status is None
            self.status = json.loads(lines[-1])
            self.on_change(first)
        return True

    def send(self, **message):
        try:
            self.sock.sendall(json.dumps(message).encode() + b"\n")
        except (OSError, AttributeError):
            self.close()
            self.on_change(False)
