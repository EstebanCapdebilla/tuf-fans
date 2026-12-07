#!/usr/bin/python3
"""¿Qué ventilador enfría cada chip? Carga la CPU y luego la GPU, alternando cuál gira fuerte.
Sin root: usa el servicio tuf-fansd, que vuelve a la BIOS si este script muere."""
import ctypes as C, glob, json, multiprocessing as mp, os, socket, statistics as st, subprocess, time

STRONG, WEAK, SETTLE, SAMPLE = 100, 20, 70, 30
SRC = b"""__kernel void burn(__global float *a){int g=get_global_id(0);float x=a[g],y=1.0001f;
for(int i=0;i<20000;i++){x=mad(x,y,0.0001f);y=mad(y,0.9999f,0.0001f);}a[g]=x+y;}"""


def read(p):
    with open(p) as f:
        return f.read().strip()


def hwmon(name):
    return next(d for d in glob.glob("/sys/class/hwmon/hwmon*") if read(d + "/name") == name)


def burn_cpu(core, duty):
    os.sched_setaffinity(0, {core})
    while True:
        end = time.perf_counter() + 0.010 * duty.value
        while time.perf_counter() < end:
            sum(i * i for i in range(200))
        time.sleep(0.010 * (1 - duty.value))


def burn_gpu(duty):
    cl = C.CDLL("libOpenCL.so.1")
    P, n, e = C.c_void_p, C.c_uint(), C.c_int()
    for f in ("clCreateContext", "clCreateCommandQueue", "clCreateProgramWithSource", "clCreateKernel", "clCreateBuffer"):
        getattr(cl, f).restype = P
    cl.clGetPlatformIDs(0, None, C.byref(n))
    plats = (P * n.value)()
    cl.clGetPlatformIDs(n, plats, None)
    dev = P()
    for p in plats:
        name = C.create_string_buffer(200)
        cl.clGetPlatformInfo(P(p), 0x0902, C.c_size_t(200), name, None)
        if b"NVIDIA" in name.value:
            cl.clGetDeviceIDs(P(p), C.c_ulong(4), 1, C.byref(dev), None)
    if not dev:
        raise SystemExit("sin OpenCL de NVIDIA")
    ctx = P(cl.clCreateContext(None, 1, C.byref(dev), None, None, C.byref(e)))
    q = P(cl.clCreateCommandQueue(ctx, dev, C.c_ulong(0), C.byref(e)))
    prog = P(cl.clCreateProgramWithSource(ctx, 1, C.byref(C.c_char_p(SRC)), None, C.byref(e)))
    assert cl.clBuildProgram(prog, 0, None, None, None, None) == 0
    k = P(cl.clCreateKernel(prog, b"burn", C.byref(e)))
    size = C.c_size_t(1 << 20)
    buf = P(cl.clCreateBuffer(ctx, C.c_ulong(1), C.c_size_t(4 << 20), None, C.byref(e)))
    assert cl.clSetKernelArg(k, 0, C.c_size_t(8), C.byref(buf)) == 0
    while True:
        t = time.perf_counter()
        assert cl.clEnqueueNDRangeKernel(q, k, 1, None, C.byref(size), None, 0, None, None) == 0
        cl.clFinish(q)
        t = time.perf_counter() - t
        time.sleep(t * (1 - duty.value) / duty.value)


class Intervened(Exception):
    pass


def run(target, svc, asus, core):
    duty = mp.Value("d", 0.6)
    procs = ([mp.Process(target=burn_cpu, args=(c, duty), daemon=True) for c in range(4)] if target == "CPU"
             else [mp.Process(target=burn_gpu, args=(duty,), daemon=True)])
    for p in procs:
        p.start()
    try:
        while True:
            try:
                return phases(target, svc, asus, core, duty, procs)
            except Intervened as e:
                duty.value *= 0.75
                print(f"  {e}; bajo la carga a {duty.value:.2f} y empiezo de nuevo", flush=True)
                for _ in range(40):
                    svc()
                if duty.value < 0.15:
                    raise SystemExit("no se logra una carga estable")
    finally:
        for p in procs:
            p.terminate()


def phases(target, svc, asus, core, duty, procs):
    res = {"A": [], "B": []}
    for phase in "ABBA":
        a, b = (STRONG, WEAK) if phase == "A" else (WEAK, STRONG)
        svc(cmd="manual", cpu=b, gpu=a)
        cpu, gpu, watts, start = [], [], [], time.monotonic()
        while (t := time.monotonic() - start) < SETTLE + SAMPLE:
            s = svc()
            if not all(p.is_alive() for p in procs):
                raise SystemExit("la carga se detuvo")
            if s["boost"]:
                raise Intervened(f"protección por calor en fase {phase} a los {t:.0f} s")
            if t > SETTLE:
                cpu.append(int(read(core + "/temp1_input")) / 1000)
                if target == "GPU":
                    out = subprocess.run(["nvidia-smi", "--query-gpu=temperature.gpu,power.draw",
                                          "--format=csv,noheader,nounits"], capture_output=True, text=True).stdout
                    g, w = out.split(",")
                    gpu.append(float(g)); watts.append(float(w))
        main = gpu if target == "GPU" else cpu
        res[phase].append(st.mean(main))
        extra = f" | GPU {st.mean(gpu):.1f} °C a {st.mean(watts):.0f} W" if gpu else ""
        print(f"  {phase}: canal0={a:3}% canal1={b:3}% (cpu_fan {read(asus + '/fan1_input')}, "
              f"gpu_fan {read(asus + '/fan2_input')} RPM) | CPU {st.mean(cpu):.1f} °C{extra}", flush=True)
    a, b = st.mean(res["A"]), st.mean(res["B"])
    print(f"  => {target}: canal 0 fuerte {a:.1f} °C, canal 1 fuerte {b:.1f} °C. La enfría más el canal {0 if a < b else 1} "
          f"por {abs(a - b):.1f} °C", flush=True)


def main():
    s = socket.socket(socket.AF_UNIX)
    s.settimeout(5)
    s.connect("/run/tuf-fans/sock")
    f = s.makefile()

    def svc(**msg):
        if msg:
            s.sendall(json.dumps(msg).encode() + b"\n")
        return json.loads(f.readline())
    try:
        for target in ("CPU", "GPU"):
            print(f"Carga solo en la {target}:", flush=True)
            run(target, svc, hwmon("asus"), hwmon("coretemp"))
    finally:
        s.close()
        print("Fin (control devuelto a la BIOS)", flush=True)


if __name__ == "__main__":
    main()
