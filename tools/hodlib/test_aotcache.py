"""Offline tests of the compiled WASM tier's Mod Loader side (aotcache.py; WASM_LOADTIME_COMPILE.md C3).

Fake tools (small Python scripts standing in for hodwasmprep and wamrc) cover the cache: the index key changes on every
input, a second start reuses the .aot, a tampered .aot is compiled again or (when the compile fails) dropped so the
script runs on wasm3 with a log line, pruning, the targets (x86_64 and
aarch64 never share an entry), the installer's native-code refusal and the Mod Loader's Start hook.
With the dev tools built (tools/hodproxy/tests/harness/out/hodwasmprep.exe, work/wamr_build_2.4.6/wamrc.exe) one real module is
also compiled end to end. The proxy's own check of a tampered .aot (wasm3 + one log line) is test_bh_aottest's.
usage: py -3 -I test_aotcache.py
"""
import hashlib
import io
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile

TOOLS = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, TOOLS)
from hodlib import aotcache, hodmod  # noqa: E402

FAILS = []
OKS = [0]


def check(cond, what):
    if cond:
        OKS[0] += 1
        print("ok    " + what)
    else:
        FAILS.append(what)
        print("FAIL  " + what)


FAKE_PREP = r'''import os, sys
pure = sys.argv[1] == "--pure"
if pure:
    del sys.argv[1]
data = open(sys.argv[1], "rb").read()
if data.startswith(b"BAD"):
    sys.stderr.write("refused: not a module\n"); sys.exit(1)
gas = data + (b"|pure" if pure else b"|gas")
h = 0xCBF29CE484222325
for c in gas:
    h = ((h ^ c) * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
open(os.path.join(sys.argv[2], "%016x.wasm" % h), "wb").write(gas)
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "prep_runs.txt"), "a") as f:
    f.write("x")
print("%016x" % h)
'''
FAKE_WAMRC = r'''import os, sys
if os.environ.get("FAKE_WAMRC_FAIL"):
    sys.stderr.write("wamrc: compile error\n"); sys.exit(3)
out = sys.argv[sys.argv.index("-o") + 1]
open(out, "wb").write(b"AOT1" + open(sys.argv[-1], "rb").read())
'''


X64_FLAGS = ["--target=x86_64", "--bounds-checks=1", "--stack-bounds-checks=1", "--disable-simd", "--opt-level=3"]


def fake_tools(d, wamrc_extra=""):
    p, w = os.path.join(d, "fake_prep.py"), os.path.join(d, "fake_wamrc.py")
    open(p, "w").write(FAKE_PREP)
    open(w, "w").write(FAKE_WAMRC + wamrc_extra)
    return [sys.executable, "-I", p], [sys.executable, "-I", w]


def runs(d):
    try:
        return len(open(os.path.join(d, "prep_runs.txt")).read())
    except OSError:
        return 0


def test_keys(tmp):
    w = os.path.join(tmp, "a.wasm")
    open(w, "wb").write(b"\0asm one")
    base = aotcache.index_key(w, "p1", "w1")
    check(base == aotcache.index_key(w, "p1", "w1"), "key: the same inputs give the same key")
    open(w, "wb").write(b"\0asm two")
    check(aotcache.index_key(w, "p1", "w1") != base, "key: changes with the script's bytes")
    open(w, "wb").write(b"\0asm one")
    check(aotcache.index_key(w, "p2", "w1") != base, "key: changes with hodwasmprep (the injector)")
    check(aotcache.index_key(w, "p1", "w2") != base, "key: changes with wamrc")
    rt, fl = aotcache.RUNTIME, list(aotcache.COMMON_FLAGS)
    aotcache.RUNTIME = rt + " next"
    check(aotcache.index_key(w, "p1", "w1") != base, "key: changes with the AOT runtime")
    aotcache.RUNTIME = rt
    aotcache.COMMON_FLAGS = fl + ["--size-level=1"]
    check(aotcache.index_key(w, "p1", "w1") != base, "key: changes with the wamrc flags")
    aotcache.COMMON_FLAGS = fl
    check(aotcache.index_key(w, "p1", "w1") == base, "key: back to the first with the first inputs")
    check(aotcache.index_key(w, "p1", "w1", True) != base, "key: the pure copy has its own key")
    keys = {aotcache.index_key(w, "p1", "w1", p, t) for t in aotcache.TARGETS for p in (False, True)}
    check(len(keys) == 2 * len(aotcache.TARGETS) and aotcache.index_key(w, "p1", "w1", False, "x86_64") == base,
          "key: every target has its own keys, x86_64 is the default")
    old = hashlib.sha256()   # (as index_key made it before targets: a player's cache stays valid)
    for part in (hashlib.sha256(b"\0asm one").hexdigest(), "p1", "w1", "wamr-2.4.6 aot", " ".join(X64_FLAGS)):
        old.update(part.encode() + b"\0")
    check(base == old.hexdigest(), "key: x86_64's is the one from before targets (no recompile after an update)")


def test_cache(tmp):
    tools = fake_tools(tmp)
    cache = os.path.join(tmp, "aotcache")
    w1, w2 = os.path.join(tmp, "m1.wasm"), os.path.join(tmp, "m2.wasm")
    open(w1, "wb").write(b"\0asm first")
    open(w2, "wb").write(b"BAD module")
    logs = []
    lines = aotcache.prepare(cache, [("moda", "main", w1), ("modb", "main", w2)], logs.append, tools, now=1000.0)
    check(len(lines) == 1 and lines[0].startswith("moda main ") and lines[0].endswith(" -"), "start 1: one line, moda's")
    key, fnv = lines[0].split()[2:4]
    aot = os.path.join(cache, key + ".aot")
    check(os.path.isfile(aot) and open(aot + ".fnv").read().strip() == fnv == "%016x" % aotcache.fnv64(open(aot, "rb").read()),
          "start 1: <key>.aot and its .aot.fnv (the .aot's FNV-1a 64, as the proxy checks)")
    check(key == "%016x" % aotcache.fnv64(b"\0asm first|gas"), "start 1: the key is the gas copy's FNV-1a 64 (the proxy's key)")
    check(any("modb/main: hodwasmprep refused it" in l and "runs on wasm3" in l for l in logs),
          "start 1: a refused script runs on wasm3, with a log line")
    txt = open(os.path.join(cache, "aotcache.txt")).read()
    check(txt == lines[0] + "\n", "start 1: aotcache.txt lists this start's compiled scripts")
    check(not [n for n in os.listdir(cache) if n.startswith("prep_")] and not os.path.exists(os.path.join(cache, key + ".wasm")),
          "start 1: no work folder or gas copy left in the cache")
    n = runs(tmp)
    logs = []
    again = aotcache.prepare(cache, [("moda", "main", w1)], logs.append, tools, now=2000.0)
    check(again == lines and runs(tmp) == n and not logs, "start 2: nothing changed -> no prep, no compile, the same line")
    open(w1, "wb").write(b"\0asm first, changed")
    l3 = aotcache.prepare(cache, [("moda", "main", w1)], logs.append, tools, now=3000.0)
    check(l3 and l3[0].split()[2] != key and runs(tmp) == n + 1, "a changed script: a new key, compiled")
    k3 = l3[0].split()[2]
    tools2 = fake_tools(tmp, "\n# wamrc 2\n")
    l4 = aotcache.prepare(cache, [("moda", "main", w1)], logs.append, tools2, now=3500.0)
    check(l4 == l3 and runs(tmp) == n + 2, "a new wamrc: compiled again (the same output here: the same key)")
    # a tampered .aot: compiled again at the next start, logged
    a3 = os.path.join(cache, k3 + ".aot")
    open(a3, "ab").write(b"!")
    logs = []
    l5 = aotcache.prepare(cache, [("moda", "main", w1)], logs.append, tools2, now=4000.0)
    check(l5 == l3 and any("doesn't match its record: compiled again" in l for l in logs) and
          "%016x" % aotcache.fnv64(open(a3, "rb").read()) == l5[0].split()[3],
          "a tampered .aot: logged and compiled again; the line matches the new file")
    # tampered and the compile fails: the file is dropped, no line (the proxy runs it on wasm3), logged
    open(a3, "ab").write(b"!")
    os.environ["FAKE_WAMRC_FAIL"] = "1"
    try:
        logs = []
        l6 = aotcache.prepare(cache, [("moda", "main", w1)], logs.append, tools2, now=4500.0)
    finally:
        del os.environ["FAKE_WAMRC_FAIL"]
    check(l6 == [] and not os.path.exists(a3) and not os.path.exists(a3 + ".fnv") and
          any("wamrc failed" in l and "runs on wasm3" in l for l in logs) and
          open(os.path.join(cache, "aotcache.txt")).read() == "",
          "a tampered .aot whose compile fails: removed, no aotcache.txt line, logged 'runs on wasm3'")
    # the failure is remembered: no prep or compile at the next start until an input changes, with a note
    n = runs(tmp)
    logs = []
    l6b = aotcache.prepare(cache, [("moda", "main", w1)], logs.append, tools2, now=4600.0)
    check(l6b == [] and runs(tmp) == n and any("an earlier start's" in l and "runs on wasm3" in l for l in logs),
          "a failed compile: not tried again at the next start (a note), until an input changes")
    tools2 = fake_tools(tmp, "\n# wamrc 3\n")
    # a tool that doesn't start (transient): logged, not remembered, so the next start tries again
    logs = []
    junk = os.path.join(tmp, "broken_wamrc.exe")
    open(junk, "wb").write(b"not a program")
    gone = [tools2[0], [junk]]
    lt = aotcache.prepare(cache, [("moda", "main", w1)], logs.append, gone, now=4700.0)
    idx = json.load(open(os.path.join(cache, "index.json")))["entries"]
    check(lt == [] and any("did not run" in l for l in logs) and not any("failed" in e and "did not run" in e["failed"]
                                                                          for e in idx.values()),
          "a wamrc that doesn't start: runs on wasm3 with a note, not remembered as failed")
    n = runs(tmp)
    # a .fnv that disagrees with the .aot (as the proxy sees it): compiled again too
    l7 = aotcache.prepare(cache, [("moda", "main", w1)], logs.append, tools2, now=5000.0)
    check(l7 == l3 and runs(tmp) == n + 1, "a new wamrc after a failure: compiled")
    open(a3 + ".fnv", "w").write("0000000000000000\n")
    logs = []
    l8 = aotcache.prepare(cache, [("moda", "main", w1)], logs.append, tools2, now=5100.0)
    check(l7 and l8 == l7 and any("compiled again" in l for l in logs) and open(a3 + ".fnv").read().strip() == l8[0].split()[3],
          "a .aot.fnv that disagrees: compiled again")
    # a damaged index: everything is compiled again, nothing breaks
    open(os.path.join(cache, "index.json"), "w").write("{not json")
    l9 = aotcache.prepare(cache, [("moda", "main", w1)], logs.append, tools2, now=5200.0)
    check(l9 == l8, "a damaged index.json: compiled again, the same line")
    ik = list(json.load(open(os.path.join(cache, "index.json")))["entries"])[0]
    open(os.path.join(cache, "index.json"), "w").write(json.dumps({"entries": {
        ik: {"key": l9[0].split()[2], "aot_fnv": l9[0].split()[3], "used": "x"},
        "other": {"key": ["not", "a", "key"], "aot_fnv": 5, "used": None}, "third": [1, 2]}}))
    try:
        l9b = aotcache.prepare(cache, [("moda", "main", w1)], logs.append, tools2, now=5300.0)
    except Exception as e:
        l9b = "raised %r" % e
    check(l9b == l8, "malformed index entries (a text 'used', a list key): dropped, nothing raised")
    # the per-Start compile budget: scripts past it stay on wasm3 this start, not remembered as failed
    w5 = os.path.join(tmp, "m5.wasm")
    open(w5, "wb").write(b"\0asm budget")
    budget, aotcache.BUDGET = aotcache.BUDGET, -1
    try:
        logs = []
        lb = aotcache.prepare(cache, [("moda", "main", w1), ("modd", "main", w5)], logs.append, tools2, now=5400.0)
    finally:
        aotcache.BUDGET = budget
    lb2 = aotcache.prepare(cache, [("modd", "main", w5)], logs.append, tools2, now=5500.0)
    check(lb == l8 and any("modd/main" in l and "used up" in l for l in logs) and len(lb2) == 1,
          "the compile budget: a cached script still listed, a new one left for a later start (then compiled)")
    # pruning: an entry unused for 30 days goes with its files; this start's keys stay; old strays go
    day = 86400
    later = 5200.0 + 31 * day
    stray = os.path.join(cache, "0123456789abcdef.wasm")
    open(stray, "wb").write(b"gas copy of a dev proxy")
    os.utime(stray, (5000.0, 5000.0))
    fresh = os.path.join(cache, "fedcba9876543210.aot")
    open(fresh, "wb").write(b"x")
    os.utime(fresh, (later - day, later - day))
    w4 = os.path.join(tmp, "m4.wasm")
    open(w4, "wb").write(b"\0asm other")
    l10 = aotcache.prepare(cache, [("modc", "main", w4)], logs.append, tools2, now=later)
    idx = json.load(open(os.path.join(cache, "index.json")))["entries"]
    check(l10 and len(idx) == 1 and not os.path.exists(a3) and not os.path.exists(stray) and os.path.exists(fresh) and
          os.path.exists(os.path.join(cache, l10[0].split()[2] + ".aot")),
          "prune: 30-day-old entries, their files and old strays go; this start's and recent files stay")


def files_of(d):
    return {n: open(os.path.join(d, n), "rb").read() for n in os.listdir(d) if os.path.isfile(os.path.join(d, n))}


def test_targets(tmp):
    tools = fake_tools(tmp, "open(out, 'ab').write(' '.join(sys.argv[1:-3]).encode())\n")   # (the flags, in the .aot)
    cache = os.path.join(tmp, "aotcache")
    w = os.path.join(tmp, "m.wasm")
    open(w, "wb").write(b"\0asm target")
    logs, day = [], 86400
    x = aotcache.prepare(cache, [("m", "main", w)], logs.append, tools, now=1000.0)
    before = files_of(cache)
    a = aotcache.prepare(cache, [("m", "main", w)], logs.append, tools, now=1000.0, target="aarch64")
    arm = aotcache.target_dir(cache, "aarch64")
    key = x[0].split()[2]
    check(len(x) == len(a) == 1 and a[0].split()[2] == key and a[0].split()[3] != x[0].split()[3] and not logs,
          "targets: the same script has the same key on both, and its own .aot")
    check(files_of(cache) == before and arm != cache and set(files_of(arm)) == set(before),
          "targets: aarch64's files are in its own folder, x86_64's untouched")
    check(files_of(arm)[key + ".aot"].endswith(" ".join(aotcache.target_flags("aarch64")).encode()) and
          before[key + ".aot"].endswith(b"|gas" + " ".join(X64_FLAGS).encode()),
          "targets: wamrc gets each target's flags, x86_64's as before")
    check({"--target-abi=gnu", "--cpu-features=+reserve-x18"} <= set(aotcache.target_flags("aarch64")) and
          "--target-abi=gnu" in aotcache.target_flags("x86_64-linux"),
          "targets: Linux and Android code is ELF, and arm64 code leaves x18 to the system")
    n = runs(tmp)
    again = [aotcache.prepare(cache, [("m", "main", w)], logs.append, tools, now=2000.0, target=t)
             for t in ("x86_64", "aarch64")]
    check(again == [x, a] and runs(tmp) == n and not logs, "targets: both reused at the next start")
    aotcache.prepare(cache, [], logs.append, tools, now=2000.0 + 31 * day)
    check(key + ".aot" not in files_of(cache) and key + ".aot" in files_of(arm),
          "targets: pruning one target's files leaves the other's")
    for bad in ("../x", "arm", ""):
        try:
            aotcache.prepare(cache, [("m", "main", w)], logs.append, tools, target=bad)
            err = False
        except ValueError:
            err = True
        check(err, "targets: %r is no target" % bad)


def test_install_refusal():
    check(aotcache.native_entry(["files/main.wasm", "hodmod.json"]) is None, "install: .wasm only is fine")
    for n in ("files/x.aot", "files/behaviour/y.DLL", "files/z.o", "files/run.Exe", "files/packages/c/a.exe",
              "files/packages/c/data/player/dllTest12.dll", "files/packages/e/dll/enemy/e01.dll"):
        check(aotcache.native_entry(["hodmod.json", n]) == n, "install: %s is refused" % n)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("hodmod.json", "{}")
        z.writestr("files/behaviour/main.wasm", b"\0asm")
        z.writestr("files/behaviour/main.aot", b"AOT")
    try:
        hodmod.Patch(buf.getvalue())
        err = ""
    except hodmod.PatchError as e:
        err = str(e)
    check("patch holds native code: files/behaviour/main.aot" in err, "install: hodmod.Patch refuses a .hodmod carrying a .aot")
    payload = b"MZ not really a module"   # (an overlay whose target is a module, its bytes under another name)
    for target in ("data/player/dllCharlotte.dll", "data/enemy/DLL_Zombi/harmonyrecomp_DLL_Zombi.DLL",
                   "data/player/run.exe", "data/x.o", "data/x.aot", "data/player/p_char00.dat"):
        m = {"format": "hodmod", "format_version": 1, "id": "probe", "version": 1, "title": "Probe",
             "uuid": "3f2b8c1e-1d2a-4b5c-9d8e-7f6a5b4c3d2e", "needs": ["file-overlay"], "online": "safe",
             "builds": [{"name": "harmonyrecomp-v0.6.0", "family": "harmonyrecomp", "tested": True}],
             "overlays": [{"id": "x", "file": "files/payload.bin", "target": target, "expect_sha256": "0" * 64,
                           "sha256": hashlib.sha256(payload).hexdigest()}]}
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("hodmod.json", json.dumps(m))
            z.writestr("files/payload.bin", payload)
        try:
            hodmod.Patch(buf.getvalue())
            err = ""
        except hodmod.PatchError as e:
            err = str(e)
        if target.endswith(".dat"):
            check(err == "", "install: an overlay of a data file is still fine (%s)" % err)
        else:
            check("is native code" in err, "install: an overlay targeting %s is refused" % target)


def test_redirects_refuse_native(tmp):
    from modloader import hodmods

    class Stack:
        data = {"data/player/dllcharlotte.dll": b"MZ", "data/player/p_char00.dat": b"x"}
    mods = hodmods.Mods.__new__(hodmods.Mods)
    mods.built = os.path.join(tmp, "built")
    try:
        mods.write_redirects(Stack())
        err = ""
    except hodmod.PatchError as e:
        err = str(e)
    check("native code (data/player/dllcharlotte.dll)" in err and not os.path.exists(mods.built),
          "install: write_redirects refuses a native-code game file, writing nothing")


def test_start_hook(tmp):
    from modloader import modloader as ml
    tools = fake_tools(tmp)
    root = os.path.join(tmp, "features")
    for mid in ("m1", "m2"):
        os.makedirs(os.path.join(root, "behaviour", mid))
    open(os.path.join(root, "behaviour", "m1", "main.wasm"), "wb").write(b"\0asm hook")
    open(os.path.join(root, "behaviour", "m1", "main.lua"), "w").write("--")
    open(os.path.join(root, "behaviour", "m2", "main.lua"), "w").write("--")
    check(aotcache.start_scripts(root, ["m1", "m2"]) == [("m1", "main", os.path.join(root, "behaviour", "m1", "main.wasm"))],
          "start: the start's .wasm scripts, Lua ones left out")
    cache = os.path.join(tmp, "loader_aot")
    notes = []
    got = ml.start_aot(root, ["m1", "m2"], notes, cache=cache, tools=tools)
    kept = aotcache.target_dir(cache, aotcache.host_target())   # (off Windows a folder of its own in the cache)
    check(got == os.path.abspath(kept) and not notes and os.path.exists(os.path.join(kept, "aotcache.txt")),
          "start: start_aot compiles into the cache and names it for HOD_WASM_AOT_DIR")
    check(ml.start_aot(root, ["m2"], [], cache=cache, tools=tools) == "", "start: no WASM script -> no HOD_WASM_AOT_DIR")
    check(ml.AOT_CACHE.startswith(os.path.join(TOOLS, "modloader")) and "LOCALAPPDATA" not in ml.AOT_CACHE.upper(),
          "start: the cache is in the tools' own loader data (portable)")
    # (the manifest's "compile": "never": behaviour.txt's nocompile line keeps the script out of the compile, §13)
    open(os.path.join(root, "behaviour", "m1", "behaviour.txt"), "w").write("api 1\nwasm main\nnocompile main\n")
    open(os.path.join(root, "behaviour", "m1", "fast.wasm"), "wb").write(b"\0asm fast")
    check(aotcache.start_scripts(root, ["m1"]) == [("m1", "fast", os.path.join(root, "behaviour", "m1", "fast.wasm"))],
          "start: a nocompile script is left out, the mod's other WASM script compiled")
    check(aotcache.nocompile_ids(os.path.join(root, "behaviour", "m2")) == set(), "start: no behaviour.txt: none")
    # (pure lines, §14: the named script again as its pure copy; a nocompile one not at all)
    open(os.path.join(root, "behaviour", "m1", "behaviour.txt"), "w").write(
        "api 1\nwasm main\nwasm fast\nnocompile main\npure d fast damage_formula native f\n"
        "pure e main damage_formula native g\n")
    fast = os.path.join(root, "behaviour", "m1", "fast.wasm")
    check(aotcache.start_scripts(root, ["m1"]) == [("m1", "fast", fast), ("m1", "fast", fast, True)],
          "start: a pure script comes again as its pure copy; a nocompile one not at all")
    pc = os.path.join(tmp, "pure_aot")
    lines = aotcache.prepare(pc, aotcache.start_scripts(root, ["m1"]), notes.append, tools)
    keys = [ln.split()[2] for ln in lines]
    check(len(lines) == 2 and lines[1].startswith("m1 fast+pure ") and keys[0] != keys[1] and
          all(os.path.isfile(os.path.join(pc, k + ".aot")) for k in keys),
          "start: the pure copy prepped with --pure, compiled under its own key (%r)" % lines)
    open(os.path.join(root, "behaviour", "m1", "behaviour.txt"), "w").write("api 1\nwasm main\nnocompile main\n")
    os.remove(os.path.join(root, "behaviour", "m1", "fast.wasm"))
    check(ml.start_aot(root, ["m1"], [], cache=cache, tools=tools) == "" and
          open(os.path.join(kept, "aotcache.txt")).read() == "",
          "start: only never scripts -> nothing compiled, no HOD_WASM_AOT_DIR, an empty aotcache.txt")
    env = ml.start_env({"X": "1"}, base={aotcache.AOT_VAR: "old", "PATH": "p"})
    check(aotcache.AOT_VAR not in env and env["PATH"] == "p", "start: an earlier start's HOD_WASM_AOT_DIR is not passed on")


ELF64, COFF64 = 2, 6   # (WAMR's bin types: aot_runtime.h)


def aot_header(b):
    """(bin type, machine, arch name) of a .aot: its target info section, the first one (aot_loader.c)."""
    magic, _version, section, _size, bin_type, _abi, _type, machine = struct.unpack_from("<4sIIIHHHH", b)
    assert magic == b"\0aot" and section == 0
    return bin_type, machine, b[48:64].split(b"\0")[0].decode("ascii")


def test_real_tools(tmp):
    t = aotcache.find_tools()
    root = os.path.abspath(os.path.join(TOOLS, ".."))
    mod = os.path.join(root, "tools", "hodproxy", "tests", "harness", "out", "rulemod.wasm")
    if not t or not os.path.isfile(mod):
        print("(dev hodwasmprep / wamrc or rulemod.wasm not built: the real compile skipped)")
        return
    cache = os.path.join(tmp, "real")
    logs = []
    lines = aotcache.prepare(cache, [("rules", "rulemod", mod)], logs.append, t)
    ok = len(lines) == 1
    if ok:
        key, fnv = lines[0].split()[2:4]
        aot = os.path.join(cache, key + ".aot")
        ok = (os.path.getsize(aot) > 100 and open(aot + ".fnv").read().strip() == fnv and
              "%016x" % aotcache.fnv64(open(aot, "rb").read()) == fnv)
    check(ok, "real tools: rulemod.wasm prepped and compiled, its .aot.fnv right (%s)" % ("; ".join(logs) or "no log"))
    if ok:
        x64 = open(aot, "rb").read()
        direct = os.path.join(tmp, "direct.aot")
        gas = os.path.join(tmp, "gas")
        os.makedirs(gas)
        subprocess.run(t[0] + [mod, gas], check=True, capture_output=True)
        subprocess.run(t[1] + X64_FLAGS + ["-o", direct, os.path.join(gas, key + ".wasm")], check=True, capture_output=True)
        check(open(direct, "rb").read() == x64, "real tools: the x86_64 .aot is byte for byte the one from before targets")
        check(aot_header(x64) == (COFF64, 0x8664, "x86_64"), "real tools: its header: Windows code, x86_64")
        for target, want in (("aarch64", (ELF64, 0xB7, "aarch64v8")), ("x86_64-linux", (ELF64, 0x3E, "x86_64"))):
            lines = aotcache.prepare(cache, [("rules", "rulemod", mod)], logs.append, t, target=target)
            p = os.path.join(aotcache.target_dir(cache, target), key + ".aot")
            got = aot_header(open(p, "rb").read()) if lines and os.path.isfile(p) else None
            check(got == want, "real tools: the %s .aot's header: ELF, %s (%r)" % (target, want[2], got))
        check(open(aot, "rb").read() == x64, "real tools: the x86_64 .aot is untouched by the others")
    pm = os.path.join(root, "tools", "hodproxy", "tests", "harness", "out", "puremod.wasm")   # (build_pure.cmd)
    dev_prep = os.path.join(root, "tools", "hodproxy", "tests", "harness", "out", "hodwasmprep.exe")   # (build_prep.cmd: --pure; a
    if os.path.isfile(pm) and os.path.isfile(dev_prep):                               #  release's tools\bin one
        from hodlib import wasminject                                                 #  may predate it)
        lines = aotcache.prepare(cache, [("p", "puremod", pm, True)], logs.append, ([dev_prep], t[1]))
        want = "%016x" % aotcache.fnv64(wasminject.inject(open(pm, "rb").read(), True))
        check(len(lines) == 1 and lines[0].split()[1:3] == ["puremod+pure", want] and
              os.path.isfile(os.path.join(cache, want + ".aot")),
              "real tools: puremod.wasm's pure copy compiled under the proxy's key (%r)" % lines)


def main():
    tmp = tempfile.mkdtemp(prefix="aotcache_")
    try:
        for name, fn in (("keys", test_keys), ("cache", test_cache), ("targets", test_targets), ("start", test_start_hook), ("real", test_real_tools)):
            d = os.path.join(tmp, name)
            os.makedirs(d)
            print("-- " + name)
            fn(d)
        print("-- install")
        test_install_refusal()
        test_redirects_refuse_native(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("%d ok, %d failed" % (OKS[0], len(FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
