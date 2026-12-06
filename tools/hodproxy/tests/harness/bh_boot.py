"""Behaviour-engine boot check (HOD_PROXY_START_HERE.md 8.5). Run only with the user's OK and the test lock held.

Makes a fresh copy of recomps/wrexxial/game (never game_fresh_v060), puts the dev proxy in it, starts the game with
only HOD_BEHAVIOUR=boot-check,demo and HOD_FEATURE_DATA=<copy>\bh_data (no Mod Loader; the demo mod is written there:
one Lua script and one WebAssembly module that log a line each), waits, checks hodproxy.log for the engine lines and
that the process stays alive and responding, then closes the game by its own PID and deletes nothing else.

usage: python -I bh_boot.py [seconds=45]
       python -I bh_boot.py --demo-only <data folder>
"""
import hashlib
import os
import shutil
import subprocess
import sys
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
SRC = os.path.join(ROOT, "recomps", "wrexxial", "game")
COPY = os.path.join(ROOT, "recomps", "wrexxial", "game_bhboot")
DLL = os.path.join(ROOT, "tools", "hodproxy", "tests", "harness", "out", "proxy", "dxgi.dll")
WANT = ["behaviour: engine api 1 (", "behaviour: self-check passed (Lua ok, WebAssembly ok)",
        "demo: [info] ", "main:1: demo Lua loaded\t1", "wasm: demo wasm loaded",
        "behaviour: demo loaded (Lua yes, 1 WebAssembly)", "behaviour: 1 of 1 mods loaded",
        "behaviour: event hooks: stage enter ok, leave ok, update ok"]


def leb(n):
    out = bytearray()
    while True:
        c = n & 0x7F
        n >>= 7
        out.append(c | (0x80 if n else 0))
        if not n:
            return bytes(out)


def sec(i, body):
    return bytes([i]) + leb(len(body)) + body


def name(t):
    return leb(len(t)) + t


def demo_wasm():
    """imports hod.log(i32, ptr, len); hod_init logs "demo wasm loaded" at level 1 (info)"""
    text = b"demo wasm loaded"
    body = bytes([0x00, 0x41, 0x01, 0x41, 0x00, 0x41, len(text), 0x10, 0x00, 0x0B])
    return (b"\x00asm\x01\x00\x00\x00"
            + sec(1, bytes([0x02, 0x60, 0x03, 0x7F, 0x7F, 0x7F, 0x00, 0x60, 0x00, 0x00]))
            + sec(2, b"\x01" + name(b"hod") + name(b"log") + b"\x00\x00")
            + sec(3, b"\x01\x01")
            + sec(5, b"\x01\x01\x01\x01")
            + sec(7, b"\x01" + name(b"hod_init") + b"\x00\x01")
            + sec(10, b"\x01" + leb(len(body)) + body)
            + sec(11, b"\x01\x00\x41\x00\x0B" + name(text)))


def write_demo(data):
    d = os.path.join(data, "behaviour", "demo")
    os.makedirs(d)
    with open(os.path.join(d, "behaviour.txt"), "w", newline="\n") as f:
        f.write("api 1\nlua main\nwasm beam\n")
    with open(os.path.join(d, "main.lua"), "w", newline="\n") as f:
        f.write("hod.log('info', 'demo Lua loaded', hod.api)\nhod.on('frame', function() end)\n")
    with open(os.path.join(d, "beam.wasm"), "wb") as f:
        f.write(demo_wasm())


def md5(p):
    return hashlib.md5(open(p, "rb").read()).hexdigest()


def responding(pid):
    out = subprocess.run(["powershell", "-NoProfile", "-Command",
                          "(Get-Process -Id %d -ErrorAction SilentlyContinue).Responding" % pid],
                         capture_output=True, text=True).stdout.strip()
    return out == "True"


def main():
    if len(sys.argv) > 2 and sys.argv[1] == "--demo-only":   # (only writes the demo mod's files, for demo_load.exe)
        write_demo(sys.argv[2])
        return 0
    secs = int(sys.argv[1]) if len(sys.argv) > 1 else 45
    if os.path.exists(COPY):
        shutil.rmtree(COPY)
    shutil.copytree(SRC, COPY, ignore=shutil.ignore_patterns("logs", "hodproxy.log"))
    shutil.copy2(DLL, os.path.join(COPY, "dxgi.dll"))
    log = os.path.join(COPY, "hodmods", "hodproxy.log")
    if os.path.exists(log):
        os.remove(log)
    print("copy ready, dev dxgi.dll md5", md5(DLL))
    env = dict(os.environ)
    data = os.path.join(COPY, "bh_data")
    write_demo(data)
    env["HOD_BEHAVIOUR"] = "boot-check,demo"
    env["HOD_FEATURE_DATA"] = data
    exe = os.path.join(COPY, "harmonyrecomp.exe")
    p = subprocess.Popen([exe, "--user_data_root=" + os.path.join(COPY, "user")], cwd=COPY, env=env)
    print("started pid", p.pid)
    samples, dead = [], False
    try:
        t0 = time.time()
        while time.time() - t0 < secs:
            time.sleep(3)
            if p.poll() is not None:
                dead = True
                break
            samples.append(responding(p.pid))
    finally:
        text = open(log, encoding="utf-8", errors="replace").read() if os.path.exists(log) else ""
        if p.poll() is None:
            subprocess.run(["taskkill", "/PID", str(p.pid), "/F"], capture_output=True)
            p.wait(10)
    lines = [l for l in text.splitlines() if "behaviour" in l or l.startswith("demo:")]
    print("\n".join(lines) or "(no behaviour lines)")
    ok_log = all(any(w in l for l in lines) for w in WANT)
    hung = samples.count(False)
    print("exited early:", dead, "| samples:", len(samples), "not responding:", hung)
    ok = ok_log and not dead and hung == 0
    print("BOOT CHECK", "PASSED" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
