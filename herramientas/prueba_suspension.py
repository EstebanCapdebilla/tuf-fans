#!/usr/bin/python3
"""Deja CPU 70 % / GPU 40 %, espera a que el equipo se suspenda y despierte, y anota qué pasó."""
import glob, json, socket, sys, time

d = next(d for d in glob.glob("/sys/class/hwmon/hwmon*") if open(d + "/name").read().strip() == "asus")


def rpm():                                  # (CPU izquierdo, GPU derecho)
    try:
        return int(open(d + "/fan2_input").read()), int(open(d + "/fan1_input").read())
    except OSError as e:
        return str(e)


def asleep():                               # segundos que el equipo ha pasado suspendido desde el arranque
    return time.clock_gettime(time.CLOCK_BOOTTIME) - time.clock_gettime(time.CLOCK_MONOTONIC)


out = open(sys.argv[1], "w")


def log(text):
    out.write(f"{time.strftime('%H:%M:%S')} {text}\n")
    out.flush()


s = socket.socket(socket.AF_UNIX)
s.connect("/run/tuf-fans/sock")
s.sendall(json.dumps({"cmd": "manual", "cpu": 70, "gpu": 40, "keep": True}).encode() + b"\n")
f, base, woke, start = s.makefile(), asleep(), None, time.monotonic()
for line in f:
    st = json.loads(line)
    slept = asleep() - base
    if woke is None and slept > 2:
        woke = time.monotonic()
        log(f"=== DESPIERTO tras {slept:.0f} s suspendido")
    log(f"modo={st['mode']} suspendido={st['suspended']} aplicado={st['applied']} RPM(cpu,gpu)={rpm()} {st['message']}")
    if woke and time.monotonic() - woke > 45 or time.monotonic() - start > 1500:
        break
else:
    log("=== el servicio cerró la conexión")
log("FIN")
