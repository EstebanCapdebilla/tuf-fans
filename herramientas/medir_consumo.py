#!/usr/bin/python3
"""CPU y memoria de TUF Fans (servicio y app) durante N segundos. No cambia nada."""
import json, os, socket, subprocess, sys, time
secs = int(sys.argv[1])
tick = os.sysconf("SC_CLK_TCK")


def pids():
    out = {}
    for p in filter(str.isdigit, os.listdir("/proc")):
        try:
            a = open(f"/proc/{p}/cmdline").read().split("\0")
        except OSError:
            continue
        if "/usr/local/lib/tuf-fans/tuf-fansd" in a[:4]:
            out["servicio"] = p
        elif "/usr/local/bin/tuf-fans" in a[:3]:
            out["app"] = p
    return out


def cpu(p):
    f = open(f"/proc/{p}/stat").read().rsplit(")", 1)[1].split()
    return (int(f[11]) + int(f[12]) + int(f[13]) + int(f[14])) / tick


def mem(p):
    for name, key in (("smaps_rollup", "Pss:"), ("status", "VmRSS:")):
        try:
            line = next(l for l in open(f"/proc/{p}/{name}") if l.startswith(key))
            return f"{int(line.split()[1]) / 1024:.0f} MB {key[:-1]}"
        except (OSError, StopIteration):
            pass


def mode():
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(3); s.connect("/run/tuf-fans/sock"); return json.loads(s.makefile().readline())["mode"]


ps = pids()
a = {k: cpu(p) for k, p in ps.items()}
time.sleep(secs)
print(f"modo {mode()}, {secs} s:")
for k, p in ps.items():
    rss = next(l for l in open(f"/proc/{p}/status") if l.startswith("VmRSS")).split()[1]
    print(f"  {k}: {100 * (cpu(p) - a[k]) / secs:.2f} % de un núcleo, {mem(p)}, RSS {int(rss) / 1024:.0f} MB")
