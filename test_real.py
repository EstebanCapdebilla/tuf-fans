#!/usr/bin/python3 -I
"""Prueba en el equipo real: mata y congela el servicio con los ventiladores al 90 % y comprueba
que vuelven a la BIOS. Uso: sudo ./test_real.py"""
import glob, json, os, socket, subprocess, sys, time

UNIT = "tuf-fansd.service"


def sh(*cmd):
    return subprocess.run(cmd, capture_output=True, text=True).stdout.strip()


def rpm():
    d = next(d for d in glob.glob("/sys/class/hwmon/hwmon*") if open(d + "/name").read().strip() == "asus")
    return [int(open(f"{d}/fan{i}_input").read()) for i in (1, 2)]


def status(order=None):
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(5)
        s.connect("/run/tuf-fans/sock")
        if order:
            s.sendall(json.dumps(order).encode() + b"\n")
        return json.loads(s.makefile().readline())


def trial(name, sig):
    print(f"\n== {name}", flush=True)
    status({"cmd": "manual", "cpu": 90, "gpu": 90, "keep": True})
    end = time.monotonic() + 25
    while min(rpm()) < 5000 and time.monotonic() < end:
        time.sleep(1)
    print(f"  antes: {rpm()} RPM, modo {status()['mode']}", flush=True)
    pid, since, start = sh("systemctl", "show", "-P", "MainPID", UNIT), time.time(), time.monotonic()
    sh("systemctl", "kill", "--kill-whom=main", f"--signal={sig}", UNIT)
    while time.monotonic() - start < 60:
        new = sh("systemctl", "show", "-P", "MainPID", UNIT)
        if new not in ("0", pid) and sh("systemctl", "is-active", UNIT) == "active":
            break
        time.sleep(0.2)
    print(f"  servicio de nuevo activo a los {time.monotonic() - start:.1f} s", flush=True)
    restored = "Control devuelto a la BIOS" in sh("journalctl", "-u", UNIT, f"--since=@{int(since)}", "-o", "cat")
    time.sleep(30)
    after, mode = rpm(), status()["mode"]
    ok = restored and mode == "auto" and max(after) < 4500
    print(f"  --restore ejecutado por systemd: {'sí' if restored else 'NO'}", flush=True)
    print(f"  30 s después: {after} RPM, modo {mode}  ->  {'CORRECTO' if ok else 'FALLO'}", flush=True)
    return ok


if os.geteuid() != 0:
    sys.exit("Uso: sudo ./test_real.py")
results = []
try:
    results = [trial("Muerte súbita (SIGKILL)", "SIGKILL"), trial("Servicio congelado (SIGSTOP)", "SIGSTOP")]
finally:
    sh("systemctl", "reset-failed", UNIT)
    sh("systemctl", "restart", UNIT)
print(f"\nFin: {'todo correcto' if all(results) else 'HAY FALLOS'}")
