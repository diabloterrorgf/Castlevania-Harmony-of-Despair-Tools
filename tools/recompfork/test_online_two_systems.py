"""Online play between two systems (docs/research/F7_ONLINE.md section 5.2): a player built for Windows and one built for Linux in one
room, once each as the host. Both programs are the fork's src/online/tests/test_two_systems.cpp: the real mesh and the real network
library, with another crypto library on each side (Windows' own, and OpenSSL as on Android). The Linux one is compiled with
unsigned chars, as Android's arm64 compiler has them.

  py -3 -I tools/recompfork/test_online_two_systems.py [--tree FORK_CHECKOUT]     on Windows, with Ubuntu in WSL2 (docs/research/LINUX_BUILD.md)

The two only ever use 127.0.0.1: this script carries the packets between them through WSL's own pipe, so Windows asks nothing about
its firewall. Nothing stays: both programs are made in temporary folders.

The network library in Ubuntu must have our patches, as many as link_gns.cpp asks for (HOD_GNS_RELAY): without --gns the newest one
that has them is taken. In an Ubuntu without one the test fails and says how to build it. SKIP (nothing tested) only without
Windows, its build tools, the fork's sources or Ubuntu."""
import argparse
import glob
import os
import re
import select
import socket
import struct
import subprocess
import sys
import tempfile
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
FORK = os.path.dirname(ROOT) if os.path.basename(os.path.dirname(ROOT)) == "hodfork" else os.path.join(ROOT, "recomps", "hodfork")
KEY = "ABCDEFGHIJKLMNOPQRSTUVWXY2"
PORT_HERE, PORT_THERE = 47685, 47686
DISTRO = "Ubuntu-24.04"
VCVARS = r"C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat"


def carry(near, port, source, sink):
    """One end of the wire. near "host": the host is on this side, at port: every joiner of the far side gets a socket of its own.
    "guest": the joiners are on this side and take port for the host. A packet on the pipe: joiner u16, size u16, bytes."""
    socks, lock, ends = {}, threading.Lock(), threading.Event()

    def put(who, data):
        with lock:
            sink.write(struct.pack("<HH", who, len(data)) + data)
            sink.flush()

    def take(s, who):
        while not ends.is_set():
            if select.select([s], [], [], 0.2)[0]:
                try:
                    put(who, s.recv(65535))
                except ConnectionError:   # (the player is gone)
                    pass
    if near == "guest":
        front, known = socket.socket(socket.AF_INET, socket.SOCK_DGRAM), []
        front.bind(("127.0.0.1", port))

        def listen():
            while not ends.is_set():
                if select.select([front], [], [], 0.2)[0]:
                    try:
                        data, at = front.recvfrom(65535)
                    except ConnectionError:
                        continue
                    if at not in known:
                        known.append(at)
                    put(known.index(at), data)
        threading.Thread(target=listen, daemon=True).start()
    try:
        while True:
            head = source.read(4)
            if len(head) < 4:
                return
            who, n = struct.unpack("<HH", head)
            data = source.read(n)
            if near == "guest":
                front.sendto(data, known[who])
                continue
            if who not in socks:
                s = socks[who] = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                s.bind(("127.0.0.1", 0))
                s.connect(("127.0.0.1", port))
                threading.Thread(target=take, args=(s, who), daemon=True).start()
            try:
                socks[who].send(data)
            except ConnectionError:
                pass
    finally:
        ends.set()


def wsl(*args, **more):
    return ["wsl.exe", "-d", DISTRO, "--", *args], dict(more, env=dict(os.environ, WSL_UTF8="1"))


def there(path):
    d, rest = os.path.splitdrive(os.path.abspath(path))
    return "/mnt/%s%s" % (d[0].lower(), rest.replace("\\", "/"))


def build_here(tree, out):
    """The Windows program, with the compiler and the libraries the fork's own online tests use."""
    llvm = os.environ.get("LLVM_BIN") or os.path.join(os.path.dirname(os.path.dirname(FORK)), "toolchain", "clang+llvm-22.1.8-x86_64-pc-windows-msvc", "bin")
    gns = os.path.join(FORK, "gns-out", "win-amd64")
    src = os.path.join(tree, "src", "online")
    line = [os.path.join(llvm, "clang-cl.exe"), "/nologo", "/std:c++latest", "/EHsc", "/O2", "/MD", "/W3", "/DSTEAMNETWORKINGSOCKETS_STATIC_LINK",
            "/I", os.path.join(gns, "include", "GameNetworkingSockets")] + [
        os.path.join(src, *f.split("/")) for f in ("tests/test_two_systems.cpp", "mesh/mesh.cpp", "link/link_gns.cpp")] + [
        "/Fo" + out + "\\", "/Fe" + os.path.join(out, "two.exe"), "/link", os.path.join(gns, "lib", "GameNetworkingSockets_s.lib"),
        os.path.join(gns, "lib", "protobuf.lib")] + [n + ".lib" for n in ("ws2_32", "iphlpapi", "bcrypt", "winmm", "crypt32")]
    make = os.path.join(out, "make.cmd")
    with open(make, "w", encoding="utf-8") as f:
        f.write('@echo off\nchcp 65001 >nul\ncall "%s" >nul 2>nul || exit /b 1\n%s\n' % (VCVARS, subprocess.list2cmdline(line)))
    subprocess.run(["cmd", "/c", make], check=True)
    return os.path.join(out, "two.exe")


def relay_number(text, pattern):
    m = re.search(pattern, text)
    return int(m.group(1)) if m else 0


def find(need, given):
    """In Ubuntu: prints "use FOLDER" for the library to take, and "old FOLDER N" for each that lacks our patches."""
    libs = [os.path.join(g, "lib", "libGameNetworkingSockets_s.a") for g in given] or [
        p for d in ("/root/*/gns-out", "/root/*/recomps/hodfork/gns-out") for p in glob.glob(d + "/linux-x64/lib/libGameNetworkingSockets_s.a")]
    for lib in sorted(filter(os.path.isfile, libs), key=os.path.getmtime, reverse=True):
        folder = os.path.dirname(os.path.dirname(lib))
        try:
            with open(folder + "/include/GameNetworkingSockets/steam/steamnetworkingsockets.h", encoding="utf-8", errors="replace") as f:
                has = relay_number(f.read(), r"#define HOD_GNS_RELAY (\d+)")
        except OSError:
            has = 0
        if has >= need:
            print("use " + folder)
            return
        print("old %s %d" % (folder, has))


def library(a):
    """The network library's folder in Ubuntu, or None after saying what is missing."""
    with open(os.path.join(a.tree, "src", "online", "link", "link_gns.cpp"), encoding="utf-8") as f:
        text = f.read()
    need = relay_number(text, r"HOD_GNS_RELAY < (\d+)")
    if not need and "HOD_GNS_RELAY" in text:
        print("FAIL: nothing tested: link_gns.cpp asks for HOD_GNS_RELAY in words this test doesn't know")
        return None
    cmd, kw = wsl("python3", "-I", there(__file__), "--find", str(need), *([a.gns] if a.gns else []))
    said = subprocess.run(cmd, check=True, stdout=subprocess.PIPE, encoding="utf-8", **kw).stdout.splitlines()
    for ln in said:
        if ln.startswith("use "):
            print("the network library in Ubuntu: " + ln[4:], flush=True)
            return ln[4:]
    print("FAIL: nothing tested: %s has no network library with our patches (HOD_GNS_RELAY %d) in %s" % (DISTRO, need, a.gns or "/root"))
    for ln in said:
        print("  too " + ln)
    print("  build it in Ubuntu: python3 -I tools/recompfork/build_gns.py --target linux-x64 (docs/research/LINUX_BUILD.md)")
    return None


def both(a, own):
    src, far = there(os.path.join(a.tree, "src", "online")), "/tmp/openhod_two_systems"
    cmd, kw = wsl("clang++", "-std=c++2c", "-O2", "-funsigned-char", "-DSTEAMNETWORKINGSOCKETS_STATIC_LINK", "-I", a.gns + "/include/GameNetworkingSockets",
                  src + "/tests/test_two_systems.cpp", src + "/mesh/mesh.cpp", src + "/link/link_gns.cpp", "-o", far, "-L", a.gns + "/lib",
                  "-lGameNetworkingSockets_s", "-lprotobuf", "-lcrypto", "-lpthread")
    subprocess.run(cmd, check=True, **kw)
    bad = 0
    for host in ("Windows", "Linux"):
        print("== the host on %s, the joiner on %s" % (host, "Linux" if host == "Windows" else "Windows"), flush=True)
        cmd, kw = wsl("python3", "-I", there(__file__), "--carry", "guest" if host == "Windows" else "host",
                      str(PORT_THERE), stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        wire = subprocess.Popen(cmd, **kw)
        near = threading.Thread(target=carry, args=("host" if host == "Windows" else "guest", PORT_HERE, wire.stdout, wire.stdin), daemon=True)
        near.start()
        try:
            port = PORT_HERE if host == "Windows" else PORT_THERE
            first = ([own, "host", str(port), KEY], {}) if host == "Windows" else wsl(far, "host", str(port), KEY)
            second = wsl(far, "join", "127.0.0.1:%d" % PORT_THERE, KEY) if host == "Windows" else (
                [own, "join", "127.0.0.1:%d" % PORT_HERE, KEY], {})
            h = subprocess.Popen(first[0], stdout=subprocess.PIPE, encoding="utf-8", **first[1])
            print("  host: " + h.stdout.readline().strip())
            j = subprocess.run(second[0], capture_output=True, encoding="utf-8", timeout=180, **second[1])
            said = h.communicate(timeout=180)[0]
            for who, text, code in (("host", said, h.returncode), ("joiner", j.stdout + j.stderr, j.returncode)):
                print("  %s: exit %d" % (who, code))
                print("".join("    %s\n" % ln.strip() for ln in text.splitlines()), end="")
                bad += code != 0
        finally:
            wire.stdin.close()
            wire.wait(20)
    return bad


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--tree", default=os.environ.get("HOD_FORK_TREE") or os.path.join(FORK, "HarmonyRecomp-sdk"))
    p.add_argument("--gns", help="the network library's folder in Ubuntu (else the newest one there with our patches)")
    a = p.parse_args()
    if os.name != "nt" or not os.path.isfile(VCVARS) or not os.path.isfile(os.path.join(a.tree, "src", "online", "tests", "test_two_systems.cpp")):
        print("SKIP: nothing tested: needs Windows with the build tools, and the fork's sources in " + a.tree)
        return 0
    try:
        cmd, kw = wsl("true")
        r = subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace", **kw)
        why = "" if r.returncode == 0 else (r.stdout + r.stderr).strip() or "exit %d" % r.returncode
    except OSError as e:
        why = str(e)
    if why:
        print("SKIP: nothing tested: %s in WSL2 does not start (docs/research/LINUX_BUILD.md): %s" % (DISTRO, why))
        return 0
    a.gns = library(a)
    if not a.gns:
        return 1
    with tempfile.TemporaryDirectory(prefix="twosys_") as tmp:
        own = build_here(a.tree, tmp)
        bad = both(a, own)
    print("two systems: %d failed" % bad)
    return 1 if bad else 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["--carry"]:
        carry(sys.argv[2], int(sys.argv[3]), sys.stdin.buffer, sys.stdout.buffer)
    elif sys.argv[1:2] == ["--find"]:
        find(int(sys.argv[2]), sys.argv[3:])
    else:
        sys.exit(main())
