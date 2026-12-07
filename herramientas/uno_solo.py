#!/usr/bin/python3
"""Deja un canal al 100 % y el otro al 20 % durante N segundos (por el servicio, sin root). Uso: uno_solo.py 0|1 [segundos]"""
import json, socket, sys, time
ch, secs = int(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 300
with socket.socket(socket.AF_UNIX) as s:
    s.connect("/run/tuf-fans/sock")
    a, b = (100, 20) if ch == 0 else (20, 100)
    s.sendall(json.dumps({"cmd": "manual", "cpu": b, "gpu": a}).encode() + b"\n")
    end = time.monotonic() + secs
    while time.monotonic() < end and s.recv(4096):
        pass
