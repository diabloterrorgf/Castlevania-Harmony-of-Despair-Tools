"""A game mod's player module host library (hodlib/playerhost.py; enemyproxy's player module lines; the Mod Loader's
"can't be built here" status).

  .venv/Scripts/python.exe -I tools/hodlib/test_playerhost.py [--quick]
Always (temp folders, a fake game, proxy and runtime; nothing next to a real game, the real approved.json untouched):
the player_module block's parsing, seats 12-15 (CHARACTER_SLOTS §4, S4: names and bases, the pool slots, the id
function patch, seat-13 libraries side by side with Nathan's, seat clashes, the new proxy mark), modules.txt (the runtime line, exactly playermodule.MODULES_LINE after the enemy
clones' lines, the library copied; refused: another guest path, image base or library, a changed module file, a
library not let in, a second package's module; taken away with its package), the cache (a build is reused for the
same module file in another package and after a game runtime update with the same functions, not with fewer, and by
mod version before the package is installed), ensure's background build, and the status (the Mod Loader's scan and
apply). Unless --quick, with the development checkout's clone tools and work/nathan_module/dllTest12.dll: a real
dev-profile build through playerhost.build into a temp cache (skipped cleanly without them).
"""
import json
import os
import shutil
import struct
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from hodlib import enemyproxy as ep, playerhost as ph, playermodule as pm  # noqa: E402
from hodlib import gamefiles  # noqa: E402

FAILS = []
E = ph.PlayerHostError
GOOD = {"dll": "data/player/dllTest12.dll", "guest": "data/player/dlltest12.dll"}


real_builder = ph.builder


def check(ok, what):
    print("%s  %s" % ("ok  " if ok else "FAIL", what))
    if not ok:
        FAILS.append(what)


def raises(fn, what, text="", exc=E):
    try:
        fn()
    except exc as e:
        check(text in str(e), "%s (%s)" % (what, e))
        return
    check(False, "%s (no error)" % what)


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data if isinstance(data, bytes) else data.encode())


def fake_pe(ts, size, tail=b""):
    """Just enough of a PE for enemyproxy.stamp / enemymodule.runtime_stamp: e_lfanew, TimeDateStamp, SizeOfImage."""
    b = bytearray(0x400)
    b[0:2] = b"MZ"
    struct.pack_into("<I", b, 0x3C, 0x80)
    b[0x80:0x84] = b"PE\0\0"
    struct.pack_into("<I", b, 0x80 + 8, ts)
    struct.pack_into("<I", b, 0x80 + 24 + 56, size)
    return bytes(b) + tail


# ------------------------------------------------------------------------------------------------ the manifest
def manifest():
    check(ph.parse(None) is None, "no block: None")
    check(ph.parse(dict(GOOD), "nathan") == dict(GOOD, code=None), "the block is read as it is (no code)")
    check(ph.parse(dict(GOOD, code="nathan"))["code"] == "nathan", "code: nathan (tools/nathanmodule)")
    raises(lambda: ph.parse(dict(GOOD, code="../evil")), "code: only the tools' own names", "code is one of nathan")
    raises(lambda: ph.parse(dict(GOOD, code=["nathan"])), "code: not text refused", "code is one of")
    check(ph.parse({"dll": "data/player/DLLTEST12.dll", "guest": pm.GUEST_PATH})["dll"] == "data/player/DLLTEST12.dll",
          "the file name in any case")
    raises(lambda: ph.parse([GOOD]), "not an object refused", "{dll, guest, code (optional)}")
    raises(lambda: ph.parse({"dll": GOOD["dll"]}), "a missing key refused", "{dll, guest")
    raises(lambda: ph.parse(dict(GOOD, image_base="0x836C0000")), "an extra key refused", "{dll, guest")
    raises(lambda: ph.parse(dict(GOOD, guest="data/player/dllsimon.dll")), "another guest path refused", "guest must be")
    raises(lambda: ph.parse(dict(GOOD, guest="dll/enemy/dll_abcde.dll")), "an enemy guest path refused", "guest must be")
    raises(lambda: ph.parse(dict(GOOD, dll="data/player/dllSimon.dll")), "a dll of another name refused", "dll is")
    raises(lambda: ph.parse(dict(GOOD, dll="data/player/../player/dllTest12.dll")), "a path with .. refused", "dll is")
    raises(lambda: ph.parse(dict(GOOD, dll="data/enemy/dllTest12.dll")), "a dll outside data/player refused", "dll is")
    raises(lambda: ph.parse(dict(GOOD, dll=12)), "a dll that is not text refused", "dll is")
    raises(lambda: ph.parse("x", "nathan"), "the package id named in the message", "package nathan")
    m = {"packages": [{"id": "a"}, {"id": "nathan", "player_module": dict(GOOD)}]}
    got = ph.of_mod(m)
    check(len(got) == 1 and got[0][0]["id"] == "nathan" and got[0][1] == dict(GOOD, code=None),
          "of_mod: the package with one")
    check(ph.of_mod({"packages": []}) == [] and ph.of_mod({}) == [] and ph.of_mod(None) == [], "of_mod: none")
    raises(lambda: ph.of_mod({"packages": [{"id": "x", "player_module": {"dll": 1}}]}), "of_mod checks each block")
    raises(lambda: ph.check_files(GOOD, {"data/player/other.dll": b""}), "check_files: the module file missing",
           "has no data/player/dllTest12.dll")
    ph.check_files(GOOD, {GOOD["dll"]: b"x"})
    check(True, "check_files: the module file there")


# ------------------------------------------------------------------------------------------------ the fake game
class Game:
    """A temp game folder (exe, rexruntime.dll), content folder, proxy, approved list and cache, with enemyproxy's and
    playerhost's readers of PE files pointed at fakes (imports, exports); everything put back in close()."""

    def __init__(self):
        self.root = tempfile.mkdtemp(prefix="playerhost_")
        self.gdir = os.path.join(self.root, "game")
        self.exe = os.path.join(self.gdir, "harmonyrecomp.exe")
        self.rt = os.path.join(self.gdir, "rexruntime.dll")
        self.market = os.path.join(self.root, "market")
        self.cache = os.path.join(self.root, "cache")
        write(self.exe, b"MZ fake exe importing rexruntime.dll")
        write(self.rt, fake_pe(0x6AF3B5DA, 0x00D40000))
        os.makedirs(self.market)
        self.proxy = os.path.join(self.root, "proxy", "dxgi.dll")
        write(self.proxy, ep.PROXY_MARK + b"\0" + ph.PROXY_MARK + b"\0dev build")
        self.exports = {"rex_a", "rex_b"}
        self.imports = {}   # library path (normcase) -> {dll: [symbols]}
        self.saved = (ep.PROXY, ep._approved_path, ep._imports, ep._exports, ep._game_running, ph.builder,
                      pm.build, ep.package_modules)
        ep.PROXY = self.proxy
        ep._approved_path = lambda: os.path.join(self.root, "approved.json")
        ep._imports = lambda p: self.imports.get(os.path.normcase(os.path.abspath(p)), {"rexruntime.dll": ["rex_a"]})
        ep._exports = lambda p: set(self.exports)
        ep._game_running = lambda exe: False
        ph._PROXY["key"] = None
        ep._SHA.clear()

    def package(self, n, dll=b"XEX2 nathan module v1"):
        folder = os.path.join(self.market, "HoDGameMod_%02d" % n)
        write(os.path.join(folder, "000info", "package%02d.dat" % n), b"\0")
        write(os.path.join(folder, "data", "player", "dllTest12.dll"), dll)
        return folder

    def cached(self, dll=b"XEX2 nathan module v1", lib=b"MZ host library v1", stamp="6AF3B5DA00D40000", mod=None,
               made=None):
        """A cache entry as playerhost.build leaves it (for a module without code: extra_sha256 the build steps'
        digest, extra_digest(None))."""
        import hashlib
        sha = hashlib.sha256(dll).hexdigest()
        d = os.path.join(self.cache, "%s-checkout-%s" % (sha[:16], stamp))
        write(os.path.join(d, pm.LIBRARY), lib)
        write(os.path.join(d, "%s.harmonyrecomp.json" % pm.NAME), json.dumps({
            "name": pm.NAME, "guest_path": pm.GUEST_PATH, "pe_name": pm.PE_NAME, "library": pm.LIBRARY,
            "image_base": "0x%08X" % pm.IMAGE_BASE, "modules_line": pm.MODULES_LINE}))
        write(os.path.join(d, ph.ENTRY), json.dumps({
            "dll_sha256": sha, "library_sha256": hashlib.sha256(lib).hexdigest(), "source": "root", "tag": None,
            "runtime": stamp, "mod": list(mod) if mod else None, "made": made or time.time(),
            "extra_sha256": ph.extra_digest(None)}))
        return d

    def modules_txt(self):
        try:
            with open(os.path.join(self.gdir, "hodmods", "modules.txt"), encoding="utf-8") as f:
                return f.read().splitlines()
        except OSError:
            return None

    def close(self):
        (ep.PROXY, ep._approved_path, ep._imports, ep._exports, ep._game_running, ph.builder, pm.build,
         ep.package_modules) = self.saved
        ph._PROXY["key"] = None
        ep._SHA.clear()
        shutil.rmtree(self.root, ignore_errors=True)


RUNTIME_LINE = "runtime rexruntime.dll 6AF3B5DA 00D40000"


def modules_txt():
    g = Game()
    try:
        folder = g.package(63)
        ph.place(folder, (g.cached(), json.load(open(os.path.join(g.cached(), ph.ENTRY)))),
                 ep._sha(os.path.join(folder, "data", "player", "dllTest12.dll")))
        check(os.path.isfile(os.path.join(folder, "hodmods", "harmonyrecomp", pm.LIBRARY))
              and json.load(open(os.path.join(folder, "hodmods", "harmonyrecomp", "dllTest12.harmonyrecomp.json")))["dll_sha256"]
              == ep._sha(os.path.join(folder, "data", "player", "dllTest12.dll")),
              "place: the library and its description (naming the module file's SHA-256) in the package")
        check(ep._sha(os.path.join(folder, "hodmods", "harmonyrecomp", pm.LIBRARY)) in ep.approved(),
              "place: the library let in (approved.json)")
        p = ep.sync(g.exe, g.market)
        lines = g.modules_txt()
        check(lines is not None and lines[1:] == [RUNTIME_LINE, pm.MODULES_LINE],
              "modules.txt: the runtime line, then exactly the player module's line (%s)" % (lines,))
        check(pm.MODULES_LINE == "module data/player/dlltest12.dll|dlltest12.dll|modules\\harmonyrecomp_dlltest12.dll",
              "the line is the one the proxy accepts")
        check(os.path.isfile(os.path.join(g.gdir, "hodmods", "modules", pm.LIBRARY))
              and os.path.isfile(os.path.join(g.gdir, "dxgi.dll")) and not p["problems"],
              "sync: the library in hodmods\\modules, the proxy placed, no problem")
        check(ph.placed(folder, g.rt), "placed: true for the package")

        # enemy clones stay as they are: their lines first, then the player module's
        elib = os.path.join(g.root, "enemy", pm.LIBRARY.replace("dlltest12", "DLL_ABCDE"))
        write(elib, b"MZ enemy clone library")
        ep.approve_files([elib])
        einfo = {"name": "DLL_ABCDE", "profile": "harmonyrecomp", "image_base": 0x86000000,
                 "guest_path": "dll/enemy/dll_abcde.dll", "pe_name": "dll_abcde.dll",
                 "library": "harmonyrecomp_DLL_ABCDE.dll", "imports": ["rex_a"], "engine": None, "xex_sha256": None}
        ep.package_modules = lambda market, prof: [(os.path.join(g.market, "HoDMod_40"), einfo, elib)]
        ep.sync(g.exe, g.market)
        lines = g.modules_txt()
        check(lines[1:] == [RUNTIME_LINE, "module dll/enemy/dll_abcde.dll|dll_abcde.dll|modules\\harmonyrecomp_DLL_ABCDE.dll",
                            pm.MODULES_LINE], "with an enemy clone: its line kept, the player module's after it")
        check(sorted(os.listdir(os.path.join(g.gdir, "hodmods", "modules"))) ==
              sorted(["harmonyrecomp_DLL_ABCDE.dll", pm.LIBRARY]), "both libraries next to the game")
        ep.package_modules = g.saved[-1]

        # refusals
        good = {"name": pm.NAME, "guest_path": pm.GUEST_PATH, "pe_name": pm.PE_NAME, "library": pm.LIBRARY,
                "image_base": pm.IMAGE_BASE}
        check(ep.player_line(good) == pm.MODULES_LINE, "player_line: the checked module's line")
        for what, bad in (("another guest path", dict(good, guest_path="data/player/dllsimon.dll")),
                          ("another PE name", dict(good, pe_name="dllsimon.dll")),
                          ("another library", dict(good, library="harmonyrecomp_dllsimon.dll")),
                          ("another image base", dict(good, image_base=0x83700000)),
                          ("an enemy module", {"guest_path": "dll/enemy/dll_abcde.dll"}), ("no info", None)):
            raises(lambda bad=bad: ep.player_line(bad), "player_line refuses %s" % what, "not a player module",
                   ValueError)
        jp = os.path.join(folder, "hodmods", "harmonyrecomp", "dllTest12.harmonyrecomp.json")
        real = open(jp, encoding="utf-8").read()
        for what, change in (("another guest path", {"guest_path": "data/player/dllsimon.dll"}),
                             ("another image base", {"image_base": "0x83700000"}),
                             ("another library name", {"library": "harmonyrecomp_dllsimon.dll"}),
                             ("no module file hash", {"dll_sha256": None})):
            write(jp, json.dumps(dict(json.loads(real), **change)))
            p = ep.sync(g.exe, g.market)
            lines = g.modules_txt() or []
            check(not p["player_modules"] and pm.MODULES_LINE not in lines and not any("dllsimon" in x for x in lines),
                  "a package description with %s is not listed" % what)
            check(any("no host library built" in x for x in p["problems"]), "... and its package is named as a problem")
        write(jp, real)
        dll = os.path.join(folder, "data", "player", "dllTest12.dll")
        write(dll, b"XEX2 another build of the module")
        ep._SHA.clear()
        p = ep.sync(g.exe, g.market)
        check(not p["player_modules"] and pm.MODULES_LINE not in (g.modules_txt() or []) and not ph.placed(folder, g.rt),
              "a module file changed since the library was built: not listed")
        write(dll, b"XEX2 nathan module v1")
        ep._SHA.clear()
        os.remove(os.path.join(g.root, "approved.json"))
        p = ep.sync(g.exe, g.market)
        check(not p["player_modules"] and any("not installed through the editor or the Mod Loader" in x and
                                               "turn its game mod off and on again" in x for x in p["problems"]),
              "a library not let in is not listed (and the fix is said)")
        ep.approve_files([os.path.join(folder, "hodmods", "harmonyrecomp", pm.LIBRARY)])
        g.imports[os.path.normcase(os.path.abspath(os.path.join(folder, "hodmods", "harmonyrecomp", pm.LIBRARY)))] = \
            {"rexruntime.dll": ["rex_a", "rex_gone"]}
        p = ep.sync(g.exe, g.market)
        check(not p["player_modules"] and any("another version of this game's runtime" in x for x in p["problems"]),
              "a library that needs functions the runtime lacks is not listed")
        g.imports.clear()
        second = g.package(62)
        ph.place(second, (g.cached(), json.load(open(os.path.join(g.cached(), ph.ENTRY)))),
                 ep._sha(os.path.join(second, "data", "player", "dllTest12.dll")))
        p = ep.sync(g.exe, g.market)
        lines = g.modules_txt()
        check(not p["player_modules"] and pm.MODULES_LINE not in (lines or [])
              and sum("seat 12's module too" in x and "neither runs" in x for x in p["problems"]) == 2,
              "two packages with seat 12's module: neither is listed, both are named")
        shutil.rmtree(second)
        shutil.rmtree(folder)
        p = ep.sync(g.exe, g.market)
        check(not os.path.exists(os.path.join(g.gdir, "hodmods", "modules", pm.LIBRARY))
              and not os.path.exists(os.path.join(g.gdir, "dxgi.dll")) and g.modules_txt() is None,
              "its package gone: the library, the list and the proxy go")
    finally:
        g.close()


# ------------------------------------------------------------------------------------------------ the cache, ensure
def caching():
    g = Game()
    built = []

    def fake_build(profile, dll_path, out_dir, image_base=pm.IMAGE_BASE, runtime=None, work=None,
                   allow_unchecked_runtime=False, log=print):
        built.append((dll_path, runtime, work))
        with open(dll_path, "rb") as f:
            data = f.read()
        write(os.path.join(out_dir, pm.LIBRARY), b"MZ built from " + data)
        info = {"name": pm.NAME, "guest_path": pm.GUEST_PATH, "pe_name": pm.PE_NAME, "library": pm.LIBRARY,
                "image_base": "0x%08X" % image_base, "modules_line": pm.MODULES_LINE}
        write(os.path.join(out_dir, "%s.%s.json" % (pm.NAME, profile)), json.dumps(info))
        return info
    try:
        pm.build = fake_build
        ph.builder = lambda fresh=False: ({"source": "root", "tag": None}, "")
        work = os.path.join(g.root, "work")
        folder = g.package(63)
        r = ph.ensure(folder, GOOD, g.exe, mod=("nathan", "1.0"), cache=g.cache, work=work)
        check(r["state"] == "building", "ensure: nothing cached, a builder: building in the background")
        r2 = ph.ensure(folder, GOOD, g.exe, cache=g.cache, work=work)
        sha = ep._sha(os.path.join(folder, "data", "player", "dllTest12.dll"))
        for _ in range(200):
            if (ph.job(sha) or {}).get("state") != "running":
                break
            time.sleep(0.02)
        check(r2["state"] in ("building", "ready") and ph.job(sha)["state"] == "done" and len(built) == 1,
              "one build per module file, also when asked again meanwhile")
        check(built[0][1] == g.rt and built[0][2] == work, "built for the game's runtime, in the build folder given")
        entries = ph._entries(g.cache)
        check(len(entries) == 1 and os.path.basename(entries[0][0]) == "%s-x%s-checkout-6AF3B5DA00D40000" % (
              sha[:16], ph.extra_digest(None)[:8])
              and entries[0][1]["dll_sha256"] == sha and entries[0][1]["mod"] == ["nathan", "1.0"],
              "cached by the module file's SHA-256, the builder and the runtime build (%s)" % os.path.basename(entries[0][0]))
        check(ph.placed(folder, g.rt) and ph.ensure(folder, GOOD, g.exe, cache=g.cache, work=work)["state"] == "ready",
              "the build placed in the package: ready")
        other = g.package(62)
        check(ph.ensure(other, GOOD, g.exe, cache=g.cache, work=work)["state"] == "ready" and len(built) == 1
              and ph.placed(other, g.rt), "the same module file in another package: from the cache, no build")
        ph.builder = lambda fresh=False: (None, "no compiler")
        write(g.rt, fake_pe(0x6B000000, 0x00D50000))   # (a game update with the same functions)
        ep._SHA.clear()
        third = g.package(61)
        check(ph.ensure(third, GOOD, g.exe, cache=g.cache, work=work)["state"] == "ready" and len(built) == 1,
              "after a runtime update with the same functions: the cached build is used, also without a kit")
        g.exports = {"rex_b"}   # (an update without a function the library needs)
        fourth = g.package(60)
        r = ph.ensure(fourth, GOOD, g.exe, cache=g.cache, work=work)
        check(r["state"] == "needs-kit" and "can't be built on this PC (no compiler)" in r["text"] and len(built) == 1,
              "a runtime without its functions and no builder: can't be built here (%s)" % r["text"])
        check(ph.find(g.rt, sha, cache=g.cache) is None, "find: no usable build for that runtime")
        g.exports = {"rex_a", "rex_b"}
        check(ph.find(g.rt, mod=("nathan", "1.0"), cache=g.cache) and ph.find(g.rt, mod=("nathan", "1.1"),
                                                                                 cache=g.cache) is None,
              "find by mod version (the package not installed yet)")
        lib = os.path.join(entries[0][0], pm.LIBRARY)
        write(lib, b"MZ damaged")
        check(ph.find(g.rt, sha, cache=g.cache) is None, "a cached library that changed is not used")
        # module code: another cache entry, keyed by what it compiles
        inc = os.path.join(g.root, "headers")
        write(os.path.join(inc, "a.h"), "#define A 1\n")
        srcf = os.path.join(g.root, "code.cpp")
        write(srcf, "int x;\n")
        extra = {"sources": [srcf], "includes": [inc], "header_define": "H", "functions": ((1, "f"),)}
        d1 = ph.extra_digest(extra)
        write(os.path.join(inc, "a.h"), "#define A 2\n")
        d2 = ph.extra_digest(extra)
        check(d1 and d2 and d1 != d2, "extra_digest: a header's change changes it")
        d0 = ph.extra_digest(None)
        check(isinstance(d0, str) and len(d0) == 64 and d0 == ph.extra_digest({}) and d0 not in (d1, d2),
              "extra_digest without module code: the build steps' code alone (still a digest)")
        # the build steps' code (playermodule.py, the patch function's file) is in the digest too
        import importlib.util
        stepf = os.path.join(g.root, "steps_mod.py")
        write(stepf, "def patch(xex):\n    return xex\n")
        spec = importlib.util.spec_from_file_location("steps_mod", stepf)
        steps_mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(steps_mod)
        with_patch = dict(extra, patch=steps_mod.patch)
        from hodlib import enemymodule as em
        files = ph.build_step_files(with_patch)
        same = lambda a, b: os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))  # noqa: E731
        check(len(files) == 5 and same(files[0], pm.__file__) and same(files[1], em.__file__) and same(files[4], stepf),
              "build_step_files: playermodule.py, enemymodule.py, its two helpers and the patch function's file (%s)"
              % files)
        check(len(ph.build_step_files(extra)) == 4 and len(ph.build_step_files(None)) == 4,
              "build_step_files: no patch function (or no module code): the tools' own four files")
        p1 = ph.extra_digest(with_patch)
        write(stepf, "def patch(xex):\n    return xex + b''\n")
        check(ph.extra_digest(with_patch) != p1, "extra_digest: a change in the patch function's file changes it")
        check(ph.cache_key("ab" * 32, "kit", "v0.6.0", g.rt, d2) == "%s-x%s-kit-v0.6.0-6B00000000D50000" % (
            "ab" * 8, d2[:8]), "cache key with module code and a kit's release")
        ph.builder = lambda fresh=False: ({"source": "root", "tag": None}, "")
        seen = []
        real_build_fn = pm.build
        pm.build = lambda *a, **k: (seen.append(k.get("extra")), fake_build(*a, **{x: y for x, y in k.items()
                                                                                 if x != "extra"}))[1]
        cf, ce = ph.build(os.path.join(folder, "data", "player", "dllTest12.dll"), g.rt, cache=g.cache,
                          work=work, extra=extra)
        check(seen == [extra] and ce["extra_sha256"] == d2 and ph.find(g.rt, sha, cache=g.cache, extra_sha=d2)[0] == cf
              and ph.find(g.rt, sha, cache=g.cache, extra_sha=d1) is None
              and (ph.find(g.rt, sha, cache=g.cache, extra_sha=None) or [None])[0] != cf,
              "a build with module code: passed to playermodule.build, cached apart, found by its digest")
        pm.build = real_build_fn
        check(ph.headers_dir("nathan", "nathan") == os.path.join(ph.HEADERS, "nathan", "nathan"), "headers_dir")
        raises(lambda: ph.headers_dir("..", "x"), "headers_dir: bad ids refused", "bad mod or package id")
        # place(): a package taken out meanwhile is never made again
        gone = g.package(58)
        shutil.rmtree(os.path.join(gone, "000info"))
        cached_e = (cf, ce)
        raises(lambda: ph.place(gone, cached_e, sha), "place: a package without its 000info is refused",
               "no longer installed")
        check(not os.path.exists(os.path.join(gone, "hodmods")), "… and nothing is made in it")
        shutil.rmtree(gone)
        raises(lambda: ph.place(gone, cached_e, sha), "place: a package folder that is gone is refused",
               "no longer installed")
        check(not os.path.exists(gone), "… and its folder is not made again")
        # a failed build is said once, then tried again
        ph.builder = lambda fresh=False: ({"source": "root", "tag": None}, "")
        pm.build = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("codegen failed"))
        shutil.rmtree(g.cache)
        fifth = g.package(59, dll=b"XEX2 nathan module v2")
        ph.ensure(fifth, GOOD, g.exe, cache=g.cache, work=work)
        sha5 = ep._sha(os.path.join(fifth, "data", "player", "dllTest12.dll"))
        for _ in range(200):
            if (ph.job(sha5) or {}).get("state") != "running":
                break
            time.sleep(0.02)
        r = ph.ensure(fifth, GOOD, g.exe, cache=g.cache, work=work)
        check(r["state"] == "failed" and "codegen failed" in r["text"] and ph.job(sha5) is None,
              "a failed build is said (and the next call tries again)")
        check(not [d for d in os.listdir(g.cache) if ".tmp-" in d] if os.path.isdir(g.cache) else True,
              "a failed build leaves no temp folder in the cache")
    finally:
        g.close()


# ------------------------------------------------------------------------------------------------ the status
def status_checks():
    g = Game()
    try:
        m = {"packages": [{"id": "nathan", "player_module": dict(GOOD)}]}
        ph.builder = lambda fresh=False: (None, "no compiler")
        s = ph.status(m, g.exe, g.market, "nathan", "1.0", installed={}, cache=g.cache)
        check(s and s[0] == ph.STATUS == "needs-clone-building" and "can't be built on this PC (no compiler)" in s[1],
              "no builder, nothing cached: can't be built here (%s)" % (s and s[1]))
        check(ph.status({"packages": [{"id": "x"}]}, g.exe, g.market, "x", "1") is None, "no player module: no status")
        g.cached(mod=("nathan", "1.0"))
        check(ph.status(m, g.exe, g.market, "nathan", "1.0", installed={}, cache=g.cache) is None,
              "a build cached for this mod version: it can be turned on without a kit")
        check(ph.status(m, g.exe, g.market, "nathan", "2.0", installed={}, cache=g.cache)[0] == ph.STATUS,
              "another version: can't be built here again")
        folder = g.package(63)
        inst = {("nathan", "nathan"): {"folder": folder}}
        check(ph.status(m, g.exe, g.market, "nathan", "2.0", installed=inst, cache=g.cache) is None,
              "installed, its module file's build cached: fine")
        # module code, before Install: the build must be for the same code when this mod's headers are here
        mc = {"packages": [{"id": "nathan", "player_module": dict(GOOD, code="nathan")}]}
        keep_extra = ph.extra_for
        try:
            ph.extra_for = lambda pm_, mid, pid: (_ for _ in ()).throw(ph.PlayerHostError("no headers"))
            check(ph.status(mc, g.exe, g.market, "nathan", "1.0", installed={}, cache=g.cache) is None,
                  "module code, its headers not here: any build cached for this mod version is fine")
            inc = os.path.join(g.root, "status_headers")
            write(os.path.join(inc, "n.h"), "#define N 1\n")
            ph.extra_for = lambda pm_, mid, pid: {"sources": [], "includes": [inc], "header_define": "N"}
            s = ph.status(mc, g.exe, g.market, "nathan", "1.0", installed={}, cache=g.cache)
            check(s and s[0] == ph.STATUS, "module code, its headers here: a build without that code doesn't count")
            d = g.cached(mod=("nathan", "1.0"), dll=b"XEX2 coded")
            e = json.load(open(os.path.join(d, ph.ENTRY)))
            write(os.path.join(d, ph.ENTRY), json.dumps(dict(e, extra_sha256=ph.extra_digest(ph.extra_for(0, 0, 0)))))
            check(ph.status(mc, g.exe, g.market, "nathan", "1.0", installed={}, cache=g.cache) is None,
                  "… one built with that code does")
        finally:
            ph.extra_for = keep_extra
        ph.builder = lambda fresh=False: ({"source": "kit", "tag": "v0.6.0"}, "")
        check(ph.status(m, g.exe, g.market, "nathan", "3.0", installed={}, cache=g.cache) is None,
              "a kit set up: fine (it builds on Install)")
        write(g.proxy, ep.PROXY_MARK + b" release build")
        ph._PROXY["key"] = None
        s = ph.status(m, g.exe, g.market, "nathan", "1.0", installed={}, cache=g.cache)
        check(s and s[0] == "incompatible" and "these tools' proxy doesn't" in s[1], "a proxy without it: can't be on")
        write(g.proxy, ep.PROXY_MARK + b"\0" + ph.PROXY_MARK)
        ph._PROXY["key"] = None
        write(g.exe, b"MZ another program")
        os.remove(g.rt)
        s = ph.status(m, g.exe, g.market, "nathan", "1.0", installed={}, cache=g.cache)
        check(s and s[0] == "incompatible" and "built for OpenHoD" in s[1], "not OpenHoD: can't be on")
        # OpenHoD with a released copy of the tools: no checkout, so nothing builds here, and the game is still OpenHoD
        from hodlib import enemymodule
        write(os.path.join(os.path.dirname(g.exe), "rexkernel.dll"), fake_pe(0x6C000000, 0x00D50000))
        fork = enemymodule.PROFILES.pop("hodfork", None)
        own, ph.builder = ph.builder, real_builder
        ph._BUILDER["key"] = None
        try:
            s = ph.status(m, g.exe, g.market, "nathan", "1.0", installed={}, cache=g.cache)
            check(s and s[0] == ph.STATUS and "can't be built on this PC" in s[1] and "the game in use" not in s[1],
                  "OpenHoD, tools without its checkout: can't be built here, never another game (%s)" % (s,))
        finally:
            ph.builder = own
            ph._BUILDER["key"] = None
            if fork:
                enemymodule.PROFILES["hodfork"] = fork
    finally:
        g.close()


def compiled_program_checks():
    """0.5.0's two package faults: the compiled program has no .py files beside it (the build steps' part of the key
    falls back to the version), and a missing module source is said plainly (no raw "[Errno 2]")."""
    from hodlib import version
    import nathanmodule.nathanmodule as nm
    tmp = tempfile.mkdtemp(prefix="hodph_compiled_")
    keep_steps, keep_version, keep_sources, keep_extra = ph.build_step_files, version.VERSION, nm.SOURCES, ph.extra_for
    try:
        src = os.path.join(tmp, "m.cpp")
        write(src, "int m;\n")
        extra = {"sources": [src], "includes": [], "header_define": "M"}
        real = ph.extra_digest(extra)
        ph.build_step_files = lambda e: [os.path.join(tmp, "gone", "playermodule.py"), os.path.join(tmp, "gone", "enemymodule.py")]
        a = ph.extra_digest(extra)
        check(a != real, "compiled program (no build step files): a key all the same, not an error")
        check(ph.extra_digest(extra) == a and ph.extra_digest(None) == ph.extra_digest(None),
              "… the same key each time, with and without module code")
        version.VERSION = keep_version + "-next"
        check(ph.extra_digest(extra) != a, "… a new tools version makes a new key (the compiled code changed)")
        version.VERSION = keep_version
        ph.build_step_files = lambda e: [src]   # (a file there: an old hotfix's .py beside the compiled program)
        here = ph.extra_digest(None)
        ph.__dict__["__compiled__"] = True
        try:
            check(ph.extra_digest(None) != here and ph.extra_digest(None) == ph.extra_digest(None),
                  "compiled program: a .py file left beside it is not hashed (the version is)")
        finally:
            del ph.__dict__["__compiled__"]
        ph.build_step_files = lambda e: [os.path.join(tmp, "gone", "playermodule.py")]
        os.remove(src)
        raises(lambda: ph.extra_digest(extra), "a source the build compiles must be there", exc=OSError)
        ph.build_step_files = keep_steps
        check(ph.code_missing({"code": "nathan"}) == "" and ph.code_missing({"code": None}) == "",
              "code_missing: these tools have Nathan's module code")
        nm.SOURCES = (os.path.join(tmp, "src", "nathan_module.cpp"),)
        why = ph.code_missing({"code": "nathan"})
        check("nathan_module.cpp" in why and "reinstall the tools" in why, "code_missing: its source gone (%s)" % why)
        raises(lambda: nm.extra(tmp), "nathanmodule.extra: its source gone, said before the headers",
               "reinstall the tools", exc=nm.NathanModuleError)
        g = Game()
        try:
            mc = {"packages": [{"id": "nathan", "player_module": dict(GOOD, code="nathan")}]}
            ph.builder = lambda fresh=False: (None, "no compiler")
            s = ph.status(mc, g.exe, g.market, "nathan", "1.0", installed={}, cache=g.cache)
            check(s and s[0] == "incompatible" and "reinstall the tools" in s[1] and "Errno" not in s[1],
                  "status: Nathan's code missing from the tools: can't be on, said plainly (%s)" % (s and s[1]))
            nm.SOURCES = keep_sources
            ph.extra_for = lambda pm_, mid, pid: {"sources": [os.path.join(tmp, "absent.cpp")], "includes": []}
            s = ph.status(mc, g.exe, g.market, "nathan", "1.0", installed={}, cache=g.cache)
            check(s and s[0] == "incompatible" and "can't be read" in s[1] and "Errno" not in s[1],
                  "status: a file its code compiles unreadable: can't be on, said plainly (%s)" % (s and s[1]))
            # a broken install (its code gone from the tools) that still has a placed library runs, as ensure() allows
            nm.SOURCES = (os.path.join(tmp, "src", "nathan_module.cpp"),)
            folder = g.package(63)
            ph.place(folder, (g.cached(), json.load(open(os.path.join(g.cached(), ph.ENTRY)))),
                     ep._sha(os.path.join(folder, "data", "player", "dllTest12.dll")))
            s = ph.status(mc, g.exe, g.market, "nathan", "1.0", cache=g.cache,
                          installed={("nathan", "nathan"): {"folder": folder}})
            check(s is None, "status: code gone from the tools but a library placed: still can be on (%s)" % (s,))
            s = ph.status(mc, g.exe, g.market, "nathan", "1.0", installed={}, cache=g.cache)
            check(s and s[0] == "incompatible", "status: code gone and nothing placed: still refused")
        finally:
            g.close()
    finally:
        ph.build_step_files, version.VERSION, nm.SOURCES, ph.extra_for = keep_steps, keep_version, keep_sources, keep_extra
        shutil.rmtree(tmp, ignore_errors=True)


def release_without_code():
    """A release has no tools/nathanmodule (proxyrelease.DANA_PACKAGES, user 2026-12-01): a mod naming code "nathan" (an
    old nathan.hodmod) is refused plainly, at status, at the build and at its headers, never with a crash."""
    from hodlib import modpackage
    keep = {k: sys.modules.get(k) for k in ("nathanmodule", "nathanmodule.nathanmodule")}
    for k in keep:
        sys.modules[k] = None   # (import halted: ModuleNotFoundError, as in a package without the folder)
    try:
        pmb = dict(GOOD, code="nathan")
        why = ph.code_missing(pmb)
        check("don't ship" in why and "Errno" not in why, "code_missing: not shipped, said plainly (%s)" % why)
        raises(lambda: ph.extra_for(pmb, "nathan", "nathan"), "extra_for: refused plainly", "don't ship")
        raises(lambda: ph.code_module(pmb), "code_module: refused plainly", "don't ship")
        raises(lambda: modpackage.write_headers("nathan", {"id": "nathan", "player_module": pmb}, {}),
               "write_headers: refused plainly", "don't ship", exc=modpackage.ModPackageError)
        g = Game()
        try:
            mc = {"packages": [{"id": "nathan", "player_module": pmb}]}
            s = ph.status(mc, g.exe, g.market, "nathan", "1.0", installed={}, cache=g.cache)
            check(s and s[0] == "incompatible" and "don't ship" in s[1],
                  "status: an old compiled Nathan can't be on in a release, said plainly (%s)" % (s and s[1]))
        finally:
            g.close()
    finally:
        for k, v in keep.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v


def pending_checks():
    """Before Start: playerhost.pending by ensure()'s key rules, enemyproxy.plan's player_unbuilt, and the Mod Loader's
    host_library_notes: a usable cached build (or one being built) is a neutral note, not the red problem."""
    from modloader import modloader as ml
    g = Game()
    saved = (ml.marketplace, ml.HODMODS)

    class FakeMods:
        def patch_of(self, mod_id):
            if mod_id != "nathan":
                return None
            p = type("P", (), {})()
            p.id, p.m = "nathan", {"title": "Nathan", "version": "1.0",
                                   "packages": [{"id": "nathan", "player_module": dict(GOOD)}]}
            return p

        def by_id(self):
            return {}

        def kit_of(self, mod_id, mods=None):   # (the built-in cotm-enemies mod: its constants' kit)
            from hodlib import cotmkit
            return (None, cotmkit.cotm_spec()) if mod_id == "cotm-enemies" else (self.patch_of(mod_id), None)
    try:
        ml.marketplace, ml.HODMODS = (lambda cfg: g.market), FakeMods()
        cfg = {"exe": g.exe}
        folder = g.package(63)
        write(os.path.join(folder, "mod.json"), json.dumps({"hodmod": "nathan", "package_id": "nathan"}))
        sha = ep._sha(os.path.join(folder, "data", "player", "dllTest12.dll"))
        p = ep.plan(g.exe, g.market)
        check([os.path.basename(f) for f, _t in p["player_unbuilt"]] == ["HoDGameMod_63"] and
              p["player_unbuilt"][0][1] in p["problems"], "plan: the package without its host library in player_unbuilt")
        check(ph.pending(folder, GOOD, g.exe, cache=g.cache) is None, "pending: nothing cached, nothing building: None")
        ph.CACHE, keep_cache = g.cache, ph.CACHE
        try:
            probs, notes = ml.host_library_notes(cfg, p)
            check(any("no host library built" in x for x in probs) and not notes,
                  "loader: no usable build and none being built: still the problem (%s)" % probs)
            g.cached(dll=b"XEX2 another module file")
            check(ph.pending(folder, GOOD, g.exe, cache=g.cache) is None, "pending: a build of another module file: None")
            d = g.cached()
            check(ph.pending(folder, GOOD, g.exe, cache=g.cache) == "cached", "pending: its module file's build cached")
            probs, notes = ml.host_library_notes(cfg, p)
            check(not any("no host library built" in x for x in probs) and len(notes) == 1 and
                  "Nathan (HoDGameMod_63)" in notes[0] and "Start puts it in place" in notes[0],
                  "loader: a cached build is a note, not a problem (%s)" % notes)
            e = json.load(open(os.path.join(d, ph.ENTRY)))
            write(os.path.join(d, ph.ENTRY), json.dumps(dict(e, extra_sha256="ab" * 32)))
            check(ph.pending(folder, GOOD, g.exe, cache=g.cache) is None,
                  "pending: a build with module code the block doesn't have is not used (ensure's key)")
            write(os.path.join(d, ph.ENTRY), json.dumps(e))
            g.exports = {"rex_b"}
            check(ph.pending(folder, GOOD, g.exe, cache=g.cache) is None,
                  "pending: a build that doesn't load with the game's runtime: None")
            g.exports = {"rex_a", "rex_b"}
            shutil.rmtree(d)
            with ph._JLOCK:
                ph._JOBS[sha + ph.extra_digest(None)] = {"state": "running", "msg": "", "started": time.time()}
            check(ph.pending(folder, GOOD, g.exe, cache=g.cache) == "building", "pending: its build running: building")
            probs, notes = ml.host_library_notes(cfg, p)
            check(not any("no host library built" in x for x in probs) and len(notes) == 1 and "being built" in notes[0],
                  "loader: a build running is a note, not a problem (%s)" % notes)
            with ph._JLOCK:
                ph._JOBS.pop(sha + ph.extra_digest(None))
            d = g.cached()
            ph.place(folder, (d, json.load(open(os.path.join(d, ph.ENTRY)))), sha)
            check(ph.pending(folder, GOOD, g.exe, cache=g.cache) == "placed", "pending: placed")
            p = ep.plan(g.exe, g.market)
            check(not p["player_unbuilt"] and ml.host_library_notes(cfg, p) == (p["problems"], []),
                  "placed: no problem, no note")
            # the cotm-enemies kit package's modules (cotmkit.pending, faked here: test_cotm_enemies_mod checks it)
            from hodlib import cotmkit
            kit = g.package(23)
            os.remove(os.path.join(kit, "data", "player", "dllTest12.dll"))
            write(os.path.join(kit, "mod.json"), json.dumps({"hodmod": "cotm-enemies", "package_id": "cotm-kit"}))
            keep_pending = cotmkit.pending
            try:
                for st, want in (("placed", (0, 0)), ("cached", (0, 1)), ("building", (0, 1)), (None, (1, 0))):
                    cotmkit.pending = lambda *a, st=st, **k: st
                    ml._COTM_PENDING["key"] = None
                    probs, notes = ml.host_library_notes(cfg, p)
                    got = (sum("enemy game modules whose host libraries are not built" in x and "Start or Apply" in x
                               for x in probs),
                           sum("HoDGameMod_23" in x for x in notes))
                    check(got == want, "loader, CotM kit modules %s: %d problem(s), %d note(s) (%s)"
                          % (st, want[0], want[1], probs + notes))
            finally:
                cotmkit.pending = keep_pending
                ml._COTM_PENDING["key"] = None
        finally:
            ph.CACHE = keep_cache
    finally:
        ml.marketplace, ml.HODMODS = saved
        g.close()


def loader_scan():
    """The Mod Loader's scan and apply with a mod that has a player module (hodmod's reading faked: the packages block
    keeps player_module once modpackage.parse is wired)."""
    from modloader import hodmods
    from hodlib import hodmod
    g = Game()
    saved = (hodmod.Patch, hodmod.check, hodmod.Stack, hodmod.Files)

    class FakePatch:
        def __init__(self, path, frozen=None):
            self.id = "nathan"
            self.uuid, self.sha256 = "bdfa65ec-5776-56e0-aff3-5faf57048e5b", "0" * 64
            self.m = {"title": "Nathan", "summary": "", "author": "", "version": "1.0", "online": "", "needs": ["packages"],
                      "options": [], "overlays": [], "touches": [], "requires": [], "conflicts": [], "backup": [],
                      "warning": "", "resources": None, "features": [], "groups": [],
                      "packages": [{"id": "nathan", "title": "Nathan", "max_package": 63, "player_module": dict(GOOD)}]}

        def option_values(self, v):
            return {}

        def identities(self):
            return []

    class FakeStack:
        data = {}

        def __init__(self, *a):
            pass

        def commit(self, *a):
            pass

        def has_folder(self, t):
            return True
    try:
        builtin = os.path.join(g.root, "mods")
        write(os.path.join(builtin, "nathan" + hodmod.EXT), b"PK")
        hodmod.Patch, hodmod.Stack = FakePatch, FakeStack
        hodmod.Files = lambda *a: None
        plan = {"overlays": [], "modules": [], "early": [], "features": []}
        hodmod.check = lambda *a, **k: {"status": "compatible", "reason": "", "build": None, "plan": plan}
        store = {}
        mods = hodmods.Mods(builtin, os.path.join(g.root, "data"), lambda n, d: store.get(n, d),
                            lambda n, v: store.__setitem__(n, v), lambda cfg: os.path.join(g.root, "gd"),
                            lambda cfg: g.market)
        cfg = {"exe": g.exe, "content_root": g.root}
        ph.builder = lambda fresh=False: (None, "no compiler")
        m = mods.list(cfg)[0]
        check(m["status"] == ph.STATUS and m["needs_kit"] and "no compiler" in m["needs_kit"]["why"],
              "scan: can't be built here, with why (%s)" % m["reason"])
        raises(lambda: mods.apply(cfg, {"nathan": {"enabled": True}}, None), "apply: it can't be turned on",
               "can't be turned on: its player character's module can't be built", hodmod.PatchError)
        check(not mods.active(mods.list(cfg)), "not among the mods applied at the start")
        ph.builder = lambda fresh=False: ({"source": "root", "tag": None}, "")
        m = mods.list(cfg)[0]
        check(m["status"] == "compatible" and m["needs_kit"] is None, "with a builder: it can be turned on")
        mods.user_dir = builtin   # (the same file as an added mod: not one that comes with the tools)
        mods.builtin_dir = os.path.join(g.root, "none")
        m = mods.list(cfg)[0]
        check(m["status"] == "incompatible" and "only the mods that come with the tools" in m["reason"],
              "an added mod with a player module: can't be on")
    finally:
        hodmod.Patch, hodmod.check, hodmod.Stack, hodmod.Files = saved
        g.close()


# ------------------------------------------------------------------------------------------------ a real build
def real_build():
    from hodlib import enemymodule
    why = enemymodule.available("harmonyrecomp")
    dll = os.path.join(REPO, "work", "nathan_module", "dllTest12.dll")
    p = None if why else enemymodule.profile("harmonyrecomp")
    rt = pm._game_runtime(p) if p else None
    if why or p.get("source") != "root" or not os.path.isfile(dll) or not rt:
        print("(no development checkout with clone tools, work/nathan_module/dllTest12.dll or game runtime here "
              "(%s): the real build was skipped)" % (why or "files"))
        return
    cache = os.path.join(REPO, "work", "player_modules", "test_host_cache")
    work = os.path.join(REPO, "work", "player_modules", "test_host_work")
    try:
        t = time.time()
        folder, entry = ph.build(dll, rt, mod=("test", "0"), cache=cache, work=work, log=lambda s: None)
        lib = os.path.join(folder, pm.LIBRARY)
        check(os.path.isfile(lib) and entry["source"] == "root" and entry["modules_line"] == pm.MODULES_LINE
              and entry["image_base"] == "0x836C0000" and entry["dll_sha256"] == ep._sha(dll),
              "real build: the library cached with its entry (%.0f s)" % (time.time() - t))
        check(not ph.usable_with(lib, rt) and ph.find(rt, entry["dll_sha256"], cache=cache)[0] == folder,
              "real build: it loads with the game's runtime, and find returns it")
        check(not os.path.exists(work) and not [d for d in os.listdir(cache) if ".tmp-" in d],
              "real build: no build folder or temp folder left")
    except Exception as e:  # noqa: BLE001
        check(False, "real build: %s" % e)
    finally:
        shutil.rmtree(cache, ignore_errors=True)
        shutil.rmtree(work, ignore_errors=True)


def proxy_marks():
    """proxy_ready: the dev builds' explicit mark (whole, NUL-terminated), the older dev builds' library path, neither
    in a release build; and the real dev build work/proxy_dev/out/dxgi.dll (skipped without it)."""
    tmp = tempfile.mkdtemp(prefix="ph_marks_")
    try:
        def ready(data):
            p = os.path.join(tmp, "dxgi_%d.dll" % len(os.listdir(tmp)))
            write(p, data)
            ph._PROXY["key"] = None
            return ph.proxy_ready(p)
        check(ph.PROXY_MARK == b"hodplayermodule dlltest12\0", "the mark is the dev builds' whole, NUL-terminated text")
        check(ready(ep.PROXY_MARK + b"\0.rdata\0" + ph.PROXY_MARK + b"more"), "a dev build with the mark: ready")
        check(ready(ep.PROXY_MARK + b"\0" + ph.PROXY_MARK_OLD + b"\0"), "an older dev build (the library path): ready")
        check(not ready(ep.PROXY_MARK + b"\0hodplayermodule dlltest12x\0"), "the mark's text without its NUL: not ready")
        check(not ready(ep.PROXY_MARK + b"\0hodplayermodule dlltest1\0"), "a part of the mark: not ready")
        check(not ready(ep.PROXY_MARK + b" release build"), "a release build: not ready")
        check(not ph.proxy_ready(os.path.join(tmp, "absent.dll")), "no proxy file: not ready")
        dev = os.path.join(REPO, "work", "proxy_dev", "out", "dxgi.dll")
        rel = os.path.join(REPO, "work", "proxy_dev", "out", "dxgi_release_check.dll")
        if os.path.isfile(dev):
            ph._PROXY["key"] = None
            check(ph.proxy_ready(dev), "the real dev build (work/proxy_dev/out/dxgi.dll) registers the player module")
        else:
            print("skip  the real dev build (no work/proxy_dev/out/dxgi.dll)")
        if os.path.isfile(rel):
            ph._PROXY["key"] = None
            check(not ph.proxy_ready(rel), "the real release build (dxgi_release_check.dll) does not")
        else:
            print("skip  the real release build (no work/proxy_dev/out/dxgi_release_check.dll)")
    finally:
        ph._PROXY["key"] = None
        shutil.rmtree(tmp, ignore_errors=True)


def fake_clone(seat_id=12, base=pm.IMAGE_BASE, entries=None, word0=None, word1=pm.BLR, nathan=False):
    """A plain XEX2 just big enough for pe_sections / id_function: PE at 0x1000, .text RVA 0x10000 size 0x20000 (and
    .nathan at 0x2C000 when asked), the vtable at RVA 0x28E8 with entries 143/144, the id function at RVA 0x24018."""
    b = bytearray(0x1000 + 0x30000)
    b[0:4] = b"XEX2"
    struct.pack_into(">I", b, 8, 0x1000)
    pe = 0x1000
    b[pe:pe + 2] = b"MZ"
    struct.pack_into("<I", b, pe + 0x3C, 0x80)
    nt = pe + 0x80
    b[nt:nt + 4] = b"PE\0\0"
    secs = [(b".text", 0x10000, 0x20000)] + ([(b".nathan", 0x2C000, 0x200)] if nathan else [])
    struct.pack_into("<H", b, nt + 6, len(secs))
    struct.pack_into("<H", b, nt + 20, 0xE0)
    for i, (n, va, size) in enumerate(secs):
        h = nt + 24 + 0xE0 + 40 * i
        b[h:h + len(n)] = n
        struct.pack_into("<I", b, h + 8, size)
        struct.pack_into("<I", b, h + 12, va)
    e = entries if entries is not None else (base + 0x24018, base + 0x24018)
    for i, a in zip(pm.ID_ENTRIES, e):
        struct.pack_into(">I", b, pe + pm.ID_VTABLE_RVA + 4 * i, a)
    struct.pack_into(">II", b, pe + 0x24018, pm.LI_R3 | seat_id if word0 is None else word0, word1)
    return bytes(b)


def seats():
    """Seats 12-15 (S4): seat_constants, the pool bases and slots, placement per seat, the id function patch and its
    FUNCTIONS entry; playerhost and enemyproxy with a seat-13 module next to Nathan's; seat clashes; the new mark."""
    from hodlib import charseats
    # names and addresses
    n = pm.seat_constants(12)
    check((n["name"], n["pe_name"], n["guest_path"], n["image_base"], n["target"], n["library"], n["modules_line"])
          == (pm.NAME, pm.PE_NAME, pm.GUEST_PATH, pm.IMAGE_BASE, pm.TARGET, pm.LIBRARY, pm.MODULES_LINE),
          "seat_constants(12) is Nathan's module exactly as before seats")
    t = pm.seat_constants(13)
    check(t["modules_line"] == "module data/player/dlltest13.dll|dlltest13.dll|modules\\harmonyrecomp_dlltest13.dll"
          and t["name"] == "dllTest13" and t["image_base"] == 0x85700000, "seat 13: dllTest13 at 0x85700000, its line")
    check([pm.BASES[x] for x in pm.SEATS] == [0x836C0000, 0x85700000, 0x85900000, 0x85B00000]
          and pm.BASES == charseats.BASES, "the bases: Nathan's, then the pool (2 MB apart), as charseats gives mods")
    for bad in (11, 16, "13", True, None):
        raises(lambda bad=bad: pm.seat_constants(bad), "seat_constants refuses %r" % (bad,), "not a character seat",
               pm.PlayerModuleError)
    check(pm.seat_of_guest("data/player/DLLTEST14.dll") == 14 and pm.seat_of_guest("data/player/dlltest16.dll") is None
          and pm.seat_of_guest(None) is None, "seat_of_guest: any case; 16 and non-text are none")
    # placement per seat: every seat's module fits its slot, the slots never touch, the pool stays clear of the game
    sl = sorted(pm.SLOTS.values())
    check(all(a[1] <= b[0] for a, b in zip(sl, sl[1:])), "the four slots don't overlap")
    for x in pm.SEATS:
        try:
            r = pm.placement(pm.BASES[x], 0x80000, 0x1BED4, slot=pm.SLOTS[x])
            check(r[0] == pm.BASES[x] + 0x80000, "seat %d: a Nathan-sized module fits its slot (table 0x%08X)" % (x, r[0]))
        except pm.PlayerModuleError as e:
            check(False, "seat %d placement (%s)" % (x, e))
    check(pm.placement(pm.IMAGE_BASE, 0x80000, 0x1BED4, slot=pm.SLOTS[12]) == pm.placement(pm.IMAGE_BASE, 0x80000,
                                                                                              0x1BED4),
          "seat 12's slot changes nothing for Nathan's module")
    raises(lambda: pm.placement(0x85700000, 0x180000, 0x40000, slot=pm.SLOTS[13]), "a module too big for its slot",
           "does not fit seat 13's pool slot", pm.PlayerModuleError)
    raises(lambda: pm.placement(0x85900000, 0x80000, 0x1BED4, slot=pm.SLOTS[13]), "a module at another seat's base",
           "does not fit", pm.PlayerModuleError)
    check(pm.SLOTS[15][1] <= 0x86000000, "the pool ends below the enemy clone slots")
    # the id function
    x12 = fake_clone(12, nathan=True)
    out, a, was = pm.patch_id(x12, 12)
    check(out == x12 and a == 0x836E4018 and was == 12, "seat 12, Nathan's clone (li r3,12): bytes unchanged")
    check(pm.seat_functions(12, a, pm.IMAGE_BASE, pm.pe_sections(x12)) == pm.FUNCTIONS,
          "seat 12 with the .nathan section: exactly FUNCTIONS (Nathan's list as before)")
    x13 = fake_clone(12, base=0x85700000)
    out, a, was = pm.patch_id(x13, 13)
    check(a == 0x85724018 and was == 12 and pm.id_function(out, 0x85700000) == (0x85724018, 13)
          and len(out) == len(x13) and sum(i != j for i, j in zip(out, x13)) == 1,
          "seat 13: li r3,12 -> li r3,13 (one byte), found through the vtable")
    f = pm.seat_functions(13, a, 0x85700000, pm.pe_sections(x13))
    check(len(f) == 1 and "0x85724018 = {}   # character id 13" in pm.functions_text(f, image_base=0x85700000),
          "seat 13's FUNCTIONS: its id function at its base, no .nathan entries without the section")
    check(pm.missing_functions("DEFINE_REX_FUNC(sub_85724018)", f, image_base=0x85700000) == [],
          "missing_functions finds it at the seat's base")
    raises(lambda: pm.patch_id(fake_clone(entries=(0x836E4018, 0x836E401C)), 12), "entries 143/144 disagree",
           "not one id function", pm.PlayerModuleError)
    raises(lambda: pm.patch_id(fake_clone(base=0x85700000), 14), "a module at another base (entries outside .text)",
           "outside the module's .text", pm.PlayerModuleError)
    raises(lambda: pm.patch_id(fake_clone(word0=0x7C0802A6), 13, image_base=0x836C0000),
           "not li r3 at the function", "not li r3,<id>; blr", pm.PlayerModuleError)
    raises(lambda: pm.patch_id(fake_clone(word1=0x60000000), 13, image_base=0x836C0000), "no blr after it",
           "not li r3,<id>; blr", pm.PlayerModuleError)
    raises(lambda: pm.patch_id(b"XEX2" + b"\0" * 8, 13), "not a plain module", "", pm.PlayerModuleError)
    raises(lambda: pm.build("harmonyrecomp", "x.dll", "out", seat=13, image_base=pm.IMAGE_BASE), "build: a seat's base only",
           "seat 13's module is at 0x85700000", pm.PlayerModuleError)
    real = os.path.join(REPO, "work", "nathan_module", "dllTest12.dll")
    if os.path.isfile(real):
        with open(real, "rb") as fh:
            rx = fh.read()
        out, a, was = pm.patch_id(rx, 12)
        check(pm.find_id_vtable(rx, pm.IMAGE_BASE) == pm.ID_VTABLE_RVA,
              "the real dllTest12.dll: find_id_vtable gives Simon's 0x28E8 (entries into .nathan count as code)")
        check(out == rx and a == 0x836E4018 and was == 12
              and pm.seat_functions(12, a, pm.IMAGE_BASE, pm.pe_sections(rx)) == pm.FUNCTIONS,
              "the real dllTest12.dll: id function 0x836E4018 found through the vtable, unchanged, FUNCTIONS as before")
    else:
        print("skip  the real dllTest12.dll (no work/nathan_module/dllTest12.dll)")

    # playerhost: the block, the new mark
    s13 = {"dll": "data/player/dllTest13.dll", "guest": "data/player/dlltest13.dll"}
    check(ph.seat_of(ph.parse(dict(s13))) == 13 and ph.seat_of(ph.parse(dict(GOOD))) == 12
          and ph.parse(ph.parse(dict(s13))) == ph.parse(dict(s13)), "parse: a seat-13 block (it parses again as it is)")
    raises(lambda: ph.parse(dict(s13, code="nathan")), "module code on another seat refused", "for seat 12's module")
    raises(lambda: ph.parse({"dll": "data/player/dllTest16.dll", "guest": "data/player/dlltest16.dll"}),
           "seat 16 refused", "guest must be")
    raises(lambda: ph.parse({"dll": "data/player/dllTest12.dll", "guest": "data/player/dlltest13.dll"}),
           "a file of another seat refused", "dll is")
    check(ph.for_seat(ph.parse(dict(GOOD)), 14) == {"dll": "data/player/dllTest14.dll",
                                                    "guest": "data/player/dlltest14.dll", "code": None},
          "for_seat: the block moved to this start's seat")
    raises(lambda: ph.for_seat(ph.parse(dict(GOOD, code="nathan")), 13), "for_seat: Nathan's code stays on 12",
           "for seat 12 only")
    tmp = tempfile.mkdtemp(prefix="ph_seats_")
    try:
        def ready(data, seat):
            q = os.path.join(tmp, "dxgi_%d.dll" % len(os.listdir(tmp)))
            write(q, data)
            ph._PROXY["key"] = None
            return ph.proxy_ready(q, seat=seat)
        check(ph.PROXY_MARK_SEATS == b"hodplayermodule dlltest12-15\0", "the new mark: whole, NUL-terminated")
        new = ep.PROXY_MARK + b"\0" + ph.PROXY_MARK_SEATS + b"x"
        check(ready(new, 12) and ready(new, 15), "a build with the new mark: every seat")
        old = ep.PROXY_MARK + b"\0" + ph.PROXY_MARK + b"x"
        check(ready(old, 12) and not ready(old, 13), "an older build (one seat): seat 12 only")
        check(not ready(ep.PROXY_MARK + b"\0hodplayermodule dlltest12-1\0", 13), "a part of the new mark: no")
    finally:
        ph._PROXY["key"] = None
        shutil.rmtree(tmp, ignore_errors=True)
    # seat clashes in one mod
    m2 = {"packages": [{"id": "a", "player_module": dict(s13)}, {"id": "b", "player_module": dict(s13)}]}
    c = ph.seat_clashes(ph.of_mod(m2))
    check(len(c) == 1 and c[0][0] == ["a", "b"] and "seat 13" in c[0][1], "seat_clashes: two packages, one seat")
    check(ph.seat_clashes(ph.of_mod({"packages": [{"id": "a", "player_module": dict(GOOD)},
                                                  {"id": "b", "player_module": dict(s13)}]})) == [],
          "seat_clashes: two seats, none")
    check(ph.expected_seats({"characters": [{"uuid": "u1", "package": "a"}, {"uuid": "u2"}]}, {"u1": 14, "u2": 13})
          == {"a": 14} and ph.expected_seats({"characters": [{"uuid": "u1", "package": "a"}]}, None) == {},
          "expected_seats: a package's character's seat this start")

    # a seat-13 module next to Nathan's: two libraries, two lines, in seat order of the packages
    g = Game()
    try:
        write(g.proxy, ep.PROXY_MARK + b"\0" + ph.PROXY_MARK_SEATS + b"\0dev build")
        ph._PROXY["key"] = None
        nat = g.package(63)
        ph.place(nat, (g.cached(), json.load(open(os.path.join(g.cached(), ph.ENTRY)))),
                 ep._sha(os.path.join(nat, "data", "player", "dllTest12.dll")))
        sec = os.path.join(g.market, "HoDGameMod_64")
        write(os.path.join(sec, "000info", "package64.dat"), b"\0")
        dll13 = b"XEX2 seat 13 module"
        write(os.path.join(sec, "data", "player", "dllTest13.dll"), dll13)
        import hashlib
        sha13 = hashlib.sha256(dll13).hexdigest()
        lib13 = b"MZ seat 13 host library"
        cd = os.path.join(g.cache, ph.cache_key(sha13, "root", None, g.rt, ph.extra_digest(None), 13))
        check(cd.endswith("-s13-checkout-6AF3B5DA00D40000"), "cache_key: seat 13's has its seat")
        write(os.path.join(cd, t["library"]), lib13)
        write(os.path.join(cd, "dllTest13.harmonyrecomp.json"), json.dumps({
            "name": "dllTest13", "seat": 13, "guest_path": t["guest_path"], "pe_name": t["pe_name"],
            "library": t["library"], "image_base": "0x85700000", "modules_line": t["modules_line"]}))
        write(os.path.join(cd, ph.ENTRY), json.dumps({
            "dll_sha256": sha13, "library_sha256": hashlib.sha256(lib13).hexdigest(), "source": "root", "tag": None,
            "runtime": "6AF3B5DA00D40000", "mod": ["second", "1.0"], "made": time.time(), "seat": 13,
            "extra_sha256": ph.extra_digest(None)}))
        check(ph.find(g.rt, sha13, cache=g.cache) is None and ph.find(g.rt, sha13, cache=g.cache, seat=13),
              "find: a seat-13 build is found for seat 13 only")
        pm13 = ph.parse(dict(s13))
        ph.builder = lambda fresh=False: (None, "no kit")
        r = ph.ensure(sec, pm13, g.exe, mod=("second", "1.0"), cache=g.cache)
        check(r["state"] == "ready" and ph.placed(sec, g.rt, seat=13) and not ph.placed(sec, g.rt),
              "ensure: the seat-13 build placed (placed for seat 13, not 12)")
        info = json.load(open(os.path.join(sec, "hodmods", "harmonyrecomp", "dllTest13.harmonyrecomp.json")))
        check(info["seat"] == 13 and info["guest_path"] == t["guest_path"] and info["image_base"] == "0x85700000",
              "place: the seat-13 description names its seat and base")
        p = ep.sync(g.exe, g.market)
        lines = g.modules_txt() or []
        check(lines[1:] == [RUNTIME_LINE, pm.MODULES_LINE, t["modules_line"]] and not p["problems"],
              "modules.txt: Nathan's line and seat 13's (%s)" % lines)
        check(sorted(os.listdir(os.path.join(g.gdir, "hodmods", "modules"))) == sorted([pm.LIBRARY, t["library"]]),
              "both libraries next to the game")
        check(ep.player_line(dict(info, image_base=0x85700000)) == t["modules_line"],
              "player_line: seat 13's line for seat 13's module")
        for what, bad in (("a seat that disagrees with its guest path", dict(info, seat=14)),
                          ("seat 12's base", dict(info, image_base=pm.IMAGE_BASE)),
                          ("seat 14's library", dict(info, image_base=0x85700000, library="harmonyrecomp_dlltest14.dll"))):
            raises(lambda bad=bad: ep.player_line(bad), "player_line refuses %s" % what, "not a player module",
                   ValueError)
        # a seat-13 module needs the new mark
        write(g.proxy, ep.PROXY_MARK + b"\0" + ph.PROXY_MARK + b"\0dev build")
        ph._PROXY["key"] = None
        mm = {"id": "second", "version": "1.0", "packages": [{"id": "x", "player_module": dict(s13)}]}
        st = ph.status(mm, g.exe, None, "second", "1.0", installed={}, cache=g.cache)
        check(st and st[0] == "incompatible" and "seats 13-15" in st[1], "status: seat 13 with a one-seat proxy (%s)"
              % (st,))
        write(g.proxy, ep.PROXY_MARK + b"\0" + ph.PROXY_MARK_SEATS + b"\0dev build")
        ph._PROXY["key"] = None
        check(ph.status(mm, g.exe, None, "second", "1.0", installed={}, cache=g.cache) is None,
              "status: seat 13 with the new mark and a cached build for the mod: fine")
        mm2 = dict(mm, characters=[{"uuid": "c1", "package": "x"}])
        st = ph.status(mm2, g.exe, None, "second", "1.0", installed={}, cache=g.cache, seats={"c1": 14})
        check(st and st[0] == ph.STATUS, "status: its character on seat 14 this start, no seat-14 build, no kit (%s)"
              % (st,))
        st = ph.status(dict(mm, packages=m2["packages"]), g.exe, None, "second", "1.0", installed={}, cache=g.cache)
        check(st and st[0] == "incompatible" and "seat 13" in st[1], "status: two packages of one seat (%s)" % (st,))
        # a second seat-13 package: neither seat-13 module runs, Nathan's still does
        third = os.path.join(g.market, "HoDGameMod_65")
        shutil.copytree(sec, third)
        os.rename(os.path.join(third, "000info", "package64.dat"), os.path.join(third, "000info", "package65.dat"))
        ep._SHA.clear()
        p = ep.sync(g.exe, g.market)
        lines = g.modules_txt() or []
        check(lines[1:] == [RUNTIME_LINE, pm.MODULES_LINE]
              and sum("seat 13's module too" in x for x in p["problems"]) == 2,
              "two packages with seat 13's module: neither listed, Nathan's still is")
        # a damaged description under another seat's name is not used
        shutil.rmtree(third)
        jp = os.path.join(sec, "hodmods", "harmonyrecomp", "dllTest13.harmonyrecomp.json")
        write(jp, json.dumps(dict(info, seat=12, guest_path=pm.GUEST_PATH)))
        ep._SHA.clear()
        p = ep.sync(g.exe, g.market)
        check(t["modules_line"] not in (g.modules_txt() or []) and pm.MODULES_LINE in (g.modules_txt() or []),
              "a seat-12 description in seat 13's file: not listed")
    finally:
        g.close()


def fake_template(runs, base=0x85700000):
    """A plain XEX2 for find_id_vtable: .text at RVA 0x10000 (0x20000), .rdata at RVA 0x2000 (0x4000). `runs`:
    [(rva, count, id or None)]: `count` words from rva, all pointing into .text; with an id, entries 143/144 point at
    one li r3,<id>; blr (each run its own function), else at a mflr (not an id function)."""
    b = bytearray(0x1000 + 0x30000)
    b[0:4] = b"XEX2"
    struct.pack_into(">I", b, 8, 0x1000)
    pe = 0x1000
    b[pe:pe + 2] = b"MZ"
    struct.pack_into("<I", b, pe + 0x3C, 0x80)
    nt = pe + 0x80
    b[nt:nt + 4] = b"PE\0\0"
    secs = [(b".rdata", 0x2000, 0x4000), (b".text", 0x10000, 0x20000)]
    struct.pack_into("<H", b, nt + 6, len(secs))
    struct.pack_into("<H", b, nt + 20, 0xE0)
    for i, (n, va, size) in enumerate(secs):
        h = nt + 24 + 0xE0 + 40 * i
        b[h:h + len(n)] = n
        struct.pack_into("<I", b, h + 8, size)
        struct.pack_into("<I", b, h + 12, va)
    for k, (rva, count, cid) in enumerate(runs):
        fn = 0x20000 + 0x100 * k
        for i in range(count):
            struct.pack_into(">I", b, pe + rva + 4 * i, base + 0x10000 + 4 * i)
        for i in pm.ID_ENTRIES:
            struct.pack_into(">I", b, pe + rva + 4 * i, base + fn)
        struct.pack_into(">II", b, pe + fn, *((pm.LI_R3 | cid, pm.BLR) if cid is not None else (0x7C0802A6, pm.BLR)))
    return bytes(b)


OFFICIAL_IDS = {"dllSoma.dll": 1, "dllAlucard.dll": 2, "dllJonathan.dll": 3, "dllShanoa.dll": 6, "dllCharlotte.dll": 7,
                "dllAxeArmor.dll": 16}


def official_templates():
    """Any official player module as a seat's template: find_id_vtable picks the one player vtable whose entries
    143/144 are an id function (never guessed); xexclone.official_clone unpacks and rebases a retail module past an
    enemy clone slot's size (Alucard's image is 0x90000); the real modules of the game in use, when it is there."""
    from hodlib import enemyclone, xexclone
    x = fake_template([(0x2DA0, 456, 2), (0x34E8, 288, None)])
    check(pm.find_id_vtable(x, 0x85700000) == 0x2DA0, "find_id_vtable: the run with the id function, not the other")
    out, a, was = pm.patch_id(x, 13, vtable_rva=pm.find_id_vtable(x, 0x85700000))
    check(was == 2 and pm.id_function(out, 0x85700000, 0x2DA0)[1] == 13, "and patch_id moves its li r3,2 to 13")
    raises(lambda: pm.find_id_vtable(fake_template([(0x34E8, 288, None)]), 0x85700000), "no id vtable", "nowhere",
           pm.PlayerModuleError)
    raises(lambda: pm.find_id_vtable(fake_template([(0x2100, 200, 2), (0x34E8, 288, 3)]), 0x85700000),
           "two id vtables", "2 times", pm.PlayerModuleError)
    raises(lambda: pm.find_id_vtable(fake_template([(0x2DA0, 140, 2)]), 0x85700000),
           "a run that breaks before entries 143/144",
           "nowhere", pm.PlayerModuleError)
    raises(lambda: pm.find_id_vtable(fake_template([(0x2DA0, 456, 2)]), 0x836C0000), "another base", "nowhere",
           pm.PlayerModuleError)
    raises(lambda: xexclone.official_clone(b"MZ" + b"\0" * 64, 0x85700000, "dlltest13.dll"), "not an XEX2",
           "not an XEX2 module", xexclone.XexCloneError)
    raises(lambda: xexclone.official_clone(b"XEX2" + b"\0" * 64, 0x85700000, "dlltest13.dll",
                                           unpack=lambda b, n: b"\0" * 16), "no PE after unpacking",
           "did not unpack to a PE image", xexclone.XexCloneError)
    game = os.path.join(gamefiles.DATA, "player_dll")
    if not (os.path.isdir(game) and os.path.isfile(enemyclone.HODXEX)):
        print("skip  the official player modules (no recomps/gamefiles or no tools/bin/hodxex.exe)")
        return
    for name, cid in sorted(OFFICIAL_IDS.items()):
        with open(os.path.join(game, name), "rb") as fh:
            src = fh.read()
        if name == "dllAlucard.dll":
            img = xexclone.unpack_bytes(src, name)
            raises(lambda: enemyclone.clone(src, img, 0x86000000, {}), "Alucard: still too big for an enemy clone slot",
                   "image too large", enemyclone.CloneError)
        sc = pm.seat_constants(13)
        out, rep = xexclone.official_clone(src, sc["image_base"], sc["pe_name"], name=name)
        vt = pm.find_id_vtable(out, sc["image_base"])
        a, was = pm.id_function(out, sc["image_base"], vt)
        size = pm.xex_image_size(out)
        r = pm.placement(sc["image_base"], size, pm.pe_sections(out)[".text"][1], slot=sc["slot"])
        check(was == cid and rep["to"] == sc["image_base"] and size == rep["image_size"] and r[0] >= sc["image_base"] + size,
              "%s at seat 13: unpacked, rebased (%d lis, %d words), vtable 0x%X answers %d, image 0x%X fits the slot"
              % (name, rep["lis"], rep["words"], vt, was, size))


# ------------------------------------------------------------------------------------------------ real PE files, the loop
# B-loader-host-rebuild-loop (0.10.1): 0.10.0's enemymodule.runtime_imports took one argument and enemyproxy._imports
# passed two; the TypeError was taken for a damaged file, so every library read as "damaged or built for another
# recomp" and the Mod Loader built each player module and character host again after every build. Game() fakes the
# import and export readers, which hid it: these checks read real PE files with the real readers.
REAL_PE_READERS = (ep._imports, ep._exports)
OLD_DIGEST = "874e7c36" + "5" * 56   # (another tools version's build steps' digest: 0.9.1's began 874e7c36)


def real_pe(imports=None, exports=None, ts=0x6AF0C52D, image_size=0x00D3F000):
    """A small but real PE32+ DLL, as pefile reads it (enemymodule.runtime_imports, export_names, runtime_stamp): an
    import table of `imports` ({dll: [symbol]}) and an export table of `exports` ([name]) in one section at RVA 0x1000;
    TimeDateStamp `ts` (two links of one library differ only there), SizeOfImage `image_size`."""
    rva0, data = 0x1000, bytearray()

    def put(b, align=1):
        while len(data) % align:
            data.append(0)
        at = rva0 + len(data)
        data.extend(b)
        return at
    imp = exp = (0, 0)
    if imports:
        names = {d: put(d.encode() + b"\0", 2) for d in imports}
        hints = {(d, s): put(b"\0\0" + s.encode() + b"\0", 2) for d in imports for s in imports[d]}
        thunks = {d: [put(b"".join(struct.pack("<Q", hints[(d, s)]) for s in imports[d]) + bytes(8), 8)
                      for _ in range(2)] for d in imports}   # (the lookup table and the address table)
        desc = b"".join(struct.pack("<IIIII", thunks[d][0], 0, 0, names[d], thunks[d][1]) for d in imports) + bytes(20)
        imp = (put(desc, 4), len(desc))
    if exports:
        names = [put(n.encode() + b"\0") for n in sorted(exports)]
        own = put(b"rexruntime.dll\0")
        funcs = put(struct.pack("<%dI" % len(names), *[rva0] * len(names)), 4)
        ptrs = put(struct.pack("<%dI" % len(names), *names), 4)
        ords = put(struct.pack("<%dH" % len(names), *range(len(names))), 2)
        d = struct.pack("<IIHHIIIIIII", 0, ts, 0, 0, own, 1, len(names), len(names), funcs, ptrs, ords)
        exp = (put(d, 4), len(d))
    raw = (len(data) + 0x1FF) & ~0x1FF
    h = bytearray(0x200)
    h[0:2] = b"MZ"
    struct.pack_into("<I", h, 0x3C, 0x40)
    h[0x40:0x44] = b"PE\0\0"
    struct.pack_into("<HHIIIHH", h, 0x44, 0x8664, 1, ts, 0, 0, 0xF0, 0x2022)   # (AMD64, one section, a DLL)
    o = 0x58   # (the PE32+ optional header)
    struct.pack_into("<HBBIIIII", h, o, 0x20B, 14, 0, 0, raw, 0, 0, rva0)
    struct.pack_into("<QII", h, o + 24, 0x180000000, 0x1000, 0x200)
    struct.pack_into("<HHHHHHIIII", h, o + 40, 6, 0, 0, 0, 6, 0, 0, max(image_size, 0x2000), 0x200, 0)
    struct.pack_into("<HHQQQQII", h, o + 68, 2, 0x160, 0x100000, 0x1000, 0x100000, 0x1000, 0, 16)
    struct.pack_into("<IIII", h, o + 112, exp[0], exp[1], imp[0], imp[1])
    h[o + 0xF0:o + 0xF8] = b".rdata\0\0"
    struct.pack_into("<IIIIIIHHI", h, o + 0xF8, max(len(data), 1), rva0, raw, 0x200, 0, 0, 0, 0, 0x40000040)
    return bytes(h) + bytes(data) + bytes(raw - len(data))


def real_tables():
    """The import and export tables of real PE files with the real readers (nothing faked)."""
    if not ep.can_read_pe():
        print("skip  real PE files (no pefile in this Python)")
        return
    from hodlib import enemymodule as em
    tmp = tempfile.mkdtemp(prefix="playerhost_pe_")
    saved = (ep._imports, ep._exports)
    try:
        ep._imports, ep._exports = REAL_PE_READERS
        ep._IMPORTS.clear()
        rt = os.path.join(tmp, "rexruntime.dll")
        write(rt, real_pe(exports=["rex_a", "rex_b"]))
        lib = os.path.join(tmp, "lib.dll")
        write(lib, real_pe({"rexruntime.dll": ["rex_a"], "KERNEL32.dll": ["Sleep"]}))
        check(em.runtime_imports(lib) == em.runtime_imports(lib, "rexruntime") == {"rexruntime.dll": ["rex_a"]},
              "enemymodule.runtime_imports: a real library's runtime imports, with or without the prefix argument")
        check(ep._imports(lib) == {"rexruntime.dll": ["rex_a"]},
              "enemyproxy._imports reads them (0.10.0: None, every library 'damaged')")
        check({"rex_a", "rex_b"} <= em.export_names(rt) and ph.runtime_key(rt) == "6AF0C52D00D3F000",
              "the runtime's exports and its build (the tester's stamp 6AF0C52D 00D3F000)")
        check(ph.usable_with(lib, rt) == "", "usable_with: a library whose imports the runtime exports loads (%r)"
              % ph.usable_with(lib, rt))
        more = os.path.join(tmp, "more.dll")
        write(more, real_pe({"rexruntime.dll": ["rex_a", "rex_gone"]}))
        check("another version of the game's runtime (1 functions missing)" in ph.usable_with(more, rt),
              "... one that needs a function the runtime lacks is refused (%s)" % ph.usable_with(more, rt))
        other = os.path.join(tmp, "dojutsu.dll")
        write(other, real_pe({"rexruntimerd.dll": ["rex_a"]}))
        check("damaged or built for another recomp" in ph.usable_with(other, rt), "... one of another recomp is refused")
        bad = os.path.join(tmp, "bad.dll")
        write(bad, b"MZ but no PE after it" * 8)
        check("damaged" in ph.usable_with(bad, rt), "... a damaged file is refused")
        real_ri = em.runtime_imports
        em.runtime_imports = lambda dll: real_ri(dll)   # (0.10.0's one-argument form against _imports' two)
        ep._IMPORTS.clear()
        try:
            ep._imports(lib)
            check(False, "a call of runtime_imports that fails in itself is raised (it was taken for a damaged file)")
        except TypeError:
            check(True, "a call of runtime_imports that fails in itself is raised, never taken for a damaged file")
        finally:
            em.runtime_imports = real_ri
            ep._IMPORTS.clear()
    finally:
        ep._imports, ep._exports = saved
        shutil.rmtree(tmp, ignore_errors=True)


def v091_description(dll_sha, extra_sha):
    """Seat 12's description as a 0.9.1 install placed it (playermodule.build's keys, then playerhost.place's):
    extra_sha256, runtime_stamp, runtime_check "checked"; no kit_xex_sha256, engine or layout (an enemy kit module's
    own keys, hodlib/cotmkit.py, read only for those)."""
    sc = pm.seat_constants(12)
    return {"name": sc["name"], "seat": 12, "profile": "harmonyrecomp", "source": "kit", "guest_path": sc["guest_path"],
            "pe_name": sc["pe_name"], "library": sc["library"], "image_base": "0x%08X" % sc["image_base"],
            "image_size": "0x80000", "text": ["0x836D0000", "0x1BED4"], "code_size": "0x1BED4",
            "code_range": ["0x836D0000", "0x836FBED4"], "table_base": "0x83740000", "table_end": "0x83790000",
            "table_alloc_end": "0x837A0000", "thunk_pool": "0x836EBED4", "thunk_margin": 75, "functions": [],
            "extra_sources": [], "runtime_imports": {"rexruntime.dll": ["rex_a"]}, "runtime_checked": "rexruntime.dll",
            "runtime_check": "checked", "runtime_stamp": ["6AF0C52D", "00D3F000"], "id_function": "0x836E4018",
            "id_was": 12, "modules_line": sc["modules_line"], "seconds": {"total": 53.0},
            "dll_sha256": dll_sha, "extra_sha256": extra_sha}


def _settle(state_of):
    for _ in range(250):
        if (state_of() or {}).get("state") != "running":
            return
        time.sleep(0.02)


def rebuild_loop():
    """A package whose library a 0.9.1 install placed, and new tools (another build steps' digest), with real PE files
    and the real readers: exactly one build, then ready, Start after Start; a library these tools placed: ready, no
    build. 0.10.0 built it again after every build, forever."""
    if not ep.can_read_pe():
        print("skip  the rebuild loop with real PE files (no pefile in this Python)")
        return
    g = Game()
    built = []
    stamps = iter(range(0x6B000001, 0x6B000100))

    def fake_build(profile, dll_path, out_dir, image_base=pm.IMAGE_BASE, runtime=None, work=None,
                   allow_unchecked_runtime=False, log=print):
        built.append(dll_path)
        write(os.path.join(out_dir, pm.LIBRARY), real_pe({"rexruntime.dll": ["rex_a"]}, ts=next(stamps)))
        info = {"name": pm.NAME, "guest_path": pm.GUEST_PATH, "pe_name": pm.PE_NAME, "library": pm.LIBRARY,
                "image_base": "0x%08X" % image_base, "modules_line": pm.MODULES_LINE, "runtime_check": "checked"}
        write(os.path.join(out_dir, "%s.%s.json" % (pm.NAME, profile)), json.dumps(info))
        return info
    try:
        ep._imports, ep._exports = REAL_PE_READERS
        ep._IMPORTS.clear()
        write(g.rt, real_pe(exports=["rex_a", "rex_b"]))
        pm.build = fake_build
        ph.builder = lambda fresh=False: ({"source": "kit", "tag": "v0.6.0"}, "")
        work = os.path.join(g.root, "work")
        folder = g.package(60)
        sha = ep._sha(os.path.join(folder, "data", "player", "dllTest12.dll"))
        d = os.path.join(folder, "hodmods", "harmonyrecomp")
        write(os.path.join(d, pm.LIBRARY), real_pe({"rexruntime.dll": ["rex_a"]}, ts=0x6A000000))
        ep.approve_files([os.path.join(d, pm.LIBRARY)])
        write(os.path.join(d, "dllTest12.harmonyrecomp.json"), json.dumps(v091_description(sha, OLD_DIGEST)))
        check(ph.placed(folder, g.rt) and not ph.placed(folder, g.rt, ph.extra_digest(None)),
              "0.9.1's description is read: in place, but built by tools of another digest")
        p = ep.plan(g.exe, g.market)
        check(len(p["player_modules"]) == 1 and not p["problems"],
              "the sync lists 0.9.1's library (no 'damaged': %s)" % p["problems"])
        states, then = [], []
        for _ in range(4):   # (Start after Start, as the Mod Loader's start asks)
            states.append(ph.ensure(folder, GOOD, g.exe, cache=g.cache, work=work,
                                    then=lambda s, m: then.append(s))["state"])
            _settle(lambda: ph.job(sha))
        check(states == ["building", "ready", "ready", "ready"] and len(built) == 1 and then == ["done"],
              "exactly one build, then ready (%s, %d builds; 0.10.0: building every time)" % (states, len(built)))
        check(ph.placed(folder, g.rt, ph.extra_digest(None)), "... in place for these tools")
        p = ep.plan(g.exe, g.market)
        check(len(p["player_modules"]) == 1 and not p["problems"], "... and listed by the sync (%s)" % p["problems"])
        second = g.package(61)
        ph.place(second, ph.find(g.rt, sha, cache=g.cache, extra_sha=ph.extra_digest(None)), sha)
        r = ph.ensure(second, GOOD, g.exe, cache=g.cache, work=work)
        check(r["state"] == "ready" and len(built) == 1, "a library these tools placed (0.10.x's keys): ready, no build")
    finally:
        g.close()


def loop_guard():
    """However a finished build comes out refused, it is made once per run for the same inputs: the next looks say
    why instead of building it again (a game update, another runtime build, may build it again)."""
    g = Game()
    built = []

    def fake_build(profile, dll_path, out_dir, image_base=pm.IMAGE_BASE, runtime=None, work=None,
                   allow_unchecked_runtime=False, log=print):
        built.append(dll_path)
        write(os.path.join(out_dir, pm.LIBRARY), b"MZ built for another game")
        write(os.path.join(out_dir, "%s.%s.json" % (pm.NAME, profile)), json.dumps({"name": pm.NAME}))
        return {}
    try:
        pm.build = fake_build
        ph.builder = lambda fresh=False: ({"source": "kit", "tag": "v0.6.0"}, "")
        ep._imports = lambda p: {"rexruntime.dll": ["rex_a", "rex_gone"]} if open(p, "rb").read(8) == b"MZ built" \
            else {"rexruntime.dll": ["rex_a"]}
        work = os.path.join(g.root, "work")
        folder = g.package(57, dll=b"XEX2 a module this kit builds wrong")
        sha = ep._sha(os.path.join(folder, "data", "player", "dllTest12.dll"))
        looks, then = [], []
        for _ in range(4):
            r = ph.ensure(folder, GOOD, g.exe, cache=g.cache, work=work, then=lambda s, m: then.append((s, m)))
            looks.append((r["state"], r["text"]))
            _settle(lambda: ph.job(sha))
        check(len(built) == 1, "a build the check refuses is made once per run (%d builds)" % len(built))
        check(then and then[0][0] == "failed" and "does not load with the game in use either" in then[0][1]
              and "functions missing" in then[0][1], "its build ends as failed, with why (%s)" % (then,))
        check(looks[0][0] == "building" and looks[1][0] == "failed" and "functions missing" in looks[1][1],
              "the next look: failed, and why (%s)" % looks[1][1])
        check(all(s == "failed" and "is not built again" in t and "functions missing" in t for s, t in looks[2:]),
              "every look after it: said, never built again (%s)" % looks[2][1])
        check(not ph.placed(folder, g.rt), "nothing refused is put in place")
        write(g.rt, fake_pe(0x6B100000, 0x00D50000))   # (a game update: another runtime build)
        ep._SHA.clear()
        r = ph.ensure(folder, GOOD, g.exe, cache=g.cache, work=work)
        _settle(lambda: ph.job(sha))
        check(r["state"] == "building" and len(built) == 2, "after a game update it may be built again (once)")
        # a build the check takes, but that the next look still can't find or see in place (a fault elsewhere, as
        # 0.10.0's was): never built again either
        ep._imports = lambda p: {"rexruntime.dll": ["rex_a"]}
        real_find, real_approve = ph.find, ep.approve_files
        ph.find = lambda *a, **k: None
        ep.approve_files = lambda paths, names=None: None   # (never let in: never in place)
        try:
            other = g.package(56, dll=b"XEX2 a module the cache never gives back")
            sha2 = ep._sha(os.path.join(other, "data", "player", "dllTest12.dll"))
            looks = []
            for _ in range(3):
                looks.append(ph.ensure(other, GOOD, g.exe, cache=g.cache, work=work))
                _settle(lambda: ph.job(sha2))
            check(len(built) == 3 and looks[-1]["state"] == "failed" and "is not taken" in looks[-1]["text"],
                  "a build the next look can't find is not built again either (%s)" % looks[-1]["text"])
        finally:
            ph.find, ep.approve_files = real_find, real_approve
    finally:
        g.close()


def kit_shot_words():
    """enemyproxy.plan's words for a game mod's kit shot module that can't be used: its host library is built on this
    PC by the Mod Loader (hodlib/cotmkit.py), so Start or Apply builds it again; never "its author must build it
    again" (0.10.0 said so of the seven of Dana's CotM enemies). An enemy's own shot module keeps the author's words."""
    from hodlib import moduleclone
    g = Game()
    try:
        def mod(folder, name, base, imports):
            lib = os.path.join(g.market, folder, "hodmods", "harmonyrecomp", "harmonyrecomp_%s.dll" % name)
            write(lib, b"MZ " + name.encode())
            ep.approve_files([lib])
            g.imports[os.path.normcase(os.path.abspath(lib))] = {"rexruntime.dll": imports}
            return (os.path.join(g.market, folder), {
                "name": name, "profile": "harmonyrecomp", "image_base": base, "guest_path": "dll/shot/%s.dll" % name.lower(),
                "pe_name": name.lower() + ".dll", "library": "harmonyrecomp_%s.dll" % name, "imports": imports,
                "engine": None, "xex_sha256": None, "shot": True}, lib)
        kit = mod("HoDGameMod_61", "dllshotPWorm", moduleclone.MODULES["dllshotPWorm"]["slot"], ["rex_a", "rex_gone"])
        own = mod("HoDMod_40", "dllshotAbcde", 0x8A100000, ["rex_gone"])
        ep.package_modules = lambda market, prof: [kit, own]
        p = ep.plan(g.exe, g.market)
        said = [x for x in p["problems"] if "dllshotPWorm" in x]
        check(len(said) == 1 and "functions missing" in said[0] and "Start or Apply" in said[0]
              and "its author" not in said[0], "a kit shot module for another runtime: Start or Apply builds it again "
                                               "(%s)" % said)
        said = [x for x in p["problems"] if "dllshotAbcde" in x]
        check(len(said) == 1 and "build its enemies again" in said[0] and "its author" not in said[0],
              "an enemy's own shot module: built again on this PC (%s)" % said)
        os.remove(os.path.join(g.root, "approved.json"))
        g.imports.clear()
        p = ep.plan(g.exe, g.market)
        said = [x for x in p["problems"] if "dllshotPWorm" in x]
        check(len(said) == 1 and "press Start or Apply in the Mod Loader (it puts it in place again)" in said[0],
              "a kit shot module not let in: Start or Apply puts it in place again (%s)" % said)
    finally:
        ep.package_modules = g.saved[-1]
        g.close()


if __name__ == "__main__":
    seats()
    official_templates()
    proxy_marks()
    manifest()
    modules_txt()
    caching()
    status_checks()
    compiled_program_checks()
    release_without_code()
    pending_checks()
    loader_scan()
    real_tables()
    rebuild_loop()
    loop_guard()
    kit_shot_words()
    if "--quick" not in sys.argv:
        real_build()
    print("\n%s" % ("all passed" if not FAILS else "%d FAILED" % len(FAILS)))
    sys.exit(1 if FAILS else 0)
