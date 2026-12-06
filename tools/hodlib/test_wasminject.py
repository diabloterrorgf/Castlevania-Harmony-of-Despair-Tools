"""G1's differential test (WASM_LOADTIME_COMPILE.md §14): the proxy's injection pass (bh_wasminject.h, run by
tools/hodproxy/tests/harness/out/test_bh_inject.exe, built by build_prep.cmd) and its Python reference (wasminject.py) give
byte-identical output, in both modes, on the dev modules and on fuzz mutants of them, and refuse the same modules with
the same reason; the precheck accepts every output of a module it accepted.

    py -3 tools/hodlib/test_wasminject.py [mutants]     (default 10000)
"""
import glob
import os
import random
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from hodlib import wasminject  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DEV = os.path.join(ROOT, "tools", "hodproxy", "tests", "harness")
EXE = os.path.join(DEV, "out", "test_bh_inject.exe")
OKS, FAILS = [0], []


def check(cond, what):
    if cond:
        OKS[0] += 1
    else:
        FAILS.append(what)
        print("FAIL " + what)


def mutate(rng, b):
    b = bytearray(b)
    for _ in range(rng.choice((1, 1, 1, 2, 3))):
        k = rng.random()
        i = rng.randrange(8, len(b))
        if k < 0.6:
            b[i] = rng.randrange(256)
        elif k < 0.75:
            b[i] ^= 1 << rng.randrange(8)
        elif k < 0.9 and len(b) > 16:
            del b[i]
        else:
            b.insert(i, rng.randrange(256))
    return bytes(b)


def read(p):
    with open(p, "rb") as fh:
        return fh.read()


def main():
    n_mut = int(sys.argv[1]) if len(sys.argv) > 1 else 10000
    if not os.path.isfile(EXE):
        print("no %s (run tools/hodproxy/tests/harness/build_prep.cmd)" % EXE)
        return 1
    dev = sorted(glob.glob(os.path.join(DEV, "out", "*.wasm")))
    seeds = [read(p) for p in dev]
    check(len(seeds) >= 10, "at least 10 dev modules (%d)" % len(seeds))
    tmp = tempfile.mkdtemp(prefix="wasminject_")
    try:
        names = {}
        for p, b in zip(dev, seeds):
            n = "dev_" + os.path.basename(p)[:-5]
            names[n] = b
        rng = random.Random(20261202)
        for i in range(n_mut):
            names["m%05d" % i] = mutate(rng, rng.choice(seeds))
        for n, b in names.items():
            with open(os.path.join(tmp, n + ".wasm"), "wb") as fh:
                fh.write(b)
        r = subprocess.run([EXE, tmp], capture_output=True, text=True)
        print(r.stdout.strip())
        accepted = same = 0
        for n, b in sorted(names.items()):
            base = os.path.join(tmp, n)
            if os.path.exists(base + ".chk"):
                check(not n.startswith("dev_"), "%s: a dev module the precheck refused" % n)
                continue
            accepted += 1
            for pure, ext in ((False, ".gas"), (True, ".pure")):
                try:
                    py, perr = wasminject.inject(b, pure), None
                except wasminject.InjectError as e:
                    py, perr = None, str(e)
                if os.path.exists(base + ext + ".err"):
                    cerr = read(base + ext + ".err").decode()
                    ok = py is None and perr == cerr
                    check(ok, "%s%s: C refused (%s), Python %s" % (n, ext, cerr, perr or "accepted"))
                    same += ok
                    continue
                c = read(base + ext)
                ok = py == c
                check(ok, "%s%s: C and Python outputs differ (%s)" % (n, ext, perr or "%d vs %d bytes" % (
                    len(c), len(py))))
                same += ok
                check(not os.path.exists(base + ext + ".rechk"), "%s%s: the precheck refuses the output (%s)" % (
                    n, ext, read(base + ext + ".rechk").decode() if os.path.exists(base + ext + ".rechk") else ""))
                if n.startswith("dev_"):
                    check(c[:8] == b[:8] and len(c) > len(b), "%s%s: an injected module" % (n, ext))
        print("%d modules (%d dev, %d mutants), %d accepted by the precheck, %d outputs compared equal" % (
            len(names), len(dev), n_mut, accepted, same))
        check(accepted > len(dev) + n_mut // 50, "enough mutants pass the precheck to test the pass (%d)" % accepted)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("%d ok, %d failed" % (OKS[0], len(FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
