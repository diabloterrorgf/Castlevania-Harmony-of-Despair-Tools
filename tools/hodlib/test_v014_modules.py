"""Clone modules for OpenHoD on ReXGlue v0.14 (T-recomp-fork-v014-modules): the "hodfork" build profile
(hodlib/enemymodule.py: codegen config includes copied, the reference module's SDK sources found in its build.ninja,
imports read from every rex* library) and the Mod Loader's list for a v0.14 install (hodlib/enemyproxy.py: runtime
rexkernel.dll, its several import libraries checked, a module built for rexruntime.dll refused). Fake game folders
(with the real SDK dlls of a v0.14 fork build when there is one); nothing is built or started. Parts that need the fork's
checkout or a built v0.14 module are skipped (said so) where they are missing.
  .venv/Scripts/python.exe -I tools/hodlib/test_v014_modules.py"""
import glob
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from hodlib import enemymodule as em  # noqa: E402
from hodlib import enemyproxy as ep  # noqa: E402
from hodlib import modulelib  # noqa: E402

FAILS = []


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def skip(what):
    print("skip %s" % what)


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def test_config_includes(tmp):
    a = os.path.join(tmp, "cfg", "a.toml")
    write(a, 'x = 1\nincludes = ["b.toml", "missing.toml", "../up.toml"]\n')
    write(os.path.join(tmp, "cfg", "b.toml"), 'includes = ["c.toml", "a.toml"]\n')
    write(os.path.join(tmp, "cfg", "c.toml"), "y = 2\n")
    write(os.path.join(tmp, "up.toml"), "z = 3\n")
    got = [os.path.basename(f) for f in em._config_includes(a)]
    check(got == ["b.toml", "c.toml"],
          "config includes: b and its c, nothing outside the folder, no loop (%s)" % got)
    check(em._config_includes(os.path.join(tmp, "cfg", "c.toml")) == [], "a config without includes: none")


def test_profiles():
    check("harmonyrecomp" not in em.PROFILES, "nothing is built for the older PC build")
    check(ep.RUNTIMES["rexruntime.dll"] == "harmonyrecomp" and ep.RUNTIMES["rexkernel.dll"] == "hodfork"
          and list(ep.RUNTIMES)[-1] == "librexkernel.so" and list(ep.RUNTIMES)[-2] == "rexkernel.dll", "runtimes: rexkernel.dll is OpenHoD's, looked for last")
    if "hodfork" not in em.PROFILES:
        skip("hodfork profile (no recomps/hodfork/HarmonyRecomp-sdk here)")
        return
    if em.available("hodfork"):
        skip("hodfork reference commands (%s)" % em.available("hodfork"))
        return
    ref = em.reference_commands("hodfork")
    check(any(s.endswith("rexglue_host_alloc_stub.cpp") for s in ref["extra_sources"]),
          "hodfork: the reference module's SDK host allocation stub is found (%s)" % ref["extra_sources"])
    check([s for s in ref["extra_sources"] if not s.endswith("rexglue_host_alloc_stub.cpp")] == [],
          "hodfork: no source of the reference module's own goes into the others (%s)" % ref["extra_sources"])


def test_private_profile(tmp):
    from hodlib import customenemies as ce
    from hodlib.enemyclone import LAYOUT
    store = os.path.join(tmp, "store")
    for prof in ("harmonyrecomp", "hodfork"):
        d = os.path.join(store, "DLL_ZZZZZ", prof)
        write(os.path.join(d, "DLL_ZZZZZ.%s.json" % prof), json.dumps({"layout": LAYOUT, "profile": prof, "built_here": True}))
        write(os.path.join(d, modulelib.module_file("DLL_ZZZZZ")), "x")
    check(sorted(ce.module_profiles("DLL_ZZZZZ", store)) == ["harmonyrecomp", "hodfork"], "installs take every built profile")
    pkg = os.path.join(tmp, "pkgfiles")
    for rel in ("data/x.bin", "hodmods/harmonyrecomp/a.dll", "hodmods/hodfork/a.dll"):
        write(os.path.join(pkg, *rel.split("/")), "x")
    sys.path.insert(0, os.path.join(TOOLS, "modloader"))
    import modlist
    got = sorted(r for r, _ in modlist.folder_files(pkg))
    check(got == ["data/x.bin"], "a list's file count and hash of an installed package match its pack: no enemy modules (%s)" % got)
    import zipfile
    from hodlib import chapterpack
    hdr = os.path.join(tmp, "pkg.header")
    write(hdr, "h")
    out = os.path.join(tmp, "p.hodchapter")
    chapterpack._write_pack(out, pkg, hdr, {"title": "t"})
    with zipfile.ZipFile(out) as z:
        names = sorted(z.namelist())
    check("package/data/x.bin" in names and not any("hodmods" in n for n in names), "a pack holds no game's enemy modules (%s)" % names)
    check(not chapterpack.holds_modules(out), "holds_modules: no")
    with zipfile.ZipFile(out, "a") as z:   # (as a pack of older tools)
        z.writestr("package/hodmods/harmonyrecomp/a.dll", "x")
    check(chapterpack.holds_modules(out), "holds_modules: an older pack")


def fake_game(tmp, name, dlls_from):
    g = os.path.join(tmp, name)
    os.makedirs(g)
    with open(os.path.join(g, "harmonyrecomp.exe"), "wb") as f:
        f.write(b"MZ" + b"\0" * 64)
    for d in dlls_from:
        shutil.copyfile(d, os.path.join(g, os.path.basename(d)))
    with open(os.path.join(g, "hodfork.json"), "w") as f:
        json.dump({"hodfork": 1, "mod_host_api": 2, "marks": []}, f)
    return os.path.join(g, "harmonyrecomp.exe")


def market_with(tmp, name, mod_dir, prof):
    pk = os.path.join(tmp, name, "pkg1", "hodmods", prof)
    os.makedirs(pk)
    for f in os.listdir(mod_dir):
        dst = f.replace(".%s.json" % os.path.basename(mod_dir), ".%s.json" % prof)
        shutil.copyfile(os.path.join(mod_dir, f), os.path.join(pk, dst))
    return os.path.join(tmp, name)


def test_plan(tmp):
    games = sorted(glob.glob(os.path.join(ROOT, "recomps", "hodfork", "game_p6", "rexkernel.dll")))
    mods = sorted(glob.glob(os.path.join(ROOT, "projects", "enemymods", "DLL_*", "hodfork", "DLL_*.hodfork.json")))
    if not games or not mods:
        skip("plan on a v0.14 install (no recomps/hodfork/game_p6 or no built hodfork module in projects/enemymods)")
        return
    gdir = os.path.dirname(games[0])
    exe = fake_game(tmp, "g14", [os.path.join(gdir, d) for d in ("rexkernel.dll", "rexppc.dll", "rexbase.dll")])
    check(ep.runtime_of(exe) == ("rexkernel.dll", "hodfork"), "a v0.14 install: runtime rexkernel.dll, profile hodfork")
    mdir = os.path.dirname(mods[0])
    info = json.load(open(mods[0]))
    # (a clone's imports rexkernel.dll too; an enemy made from scratch only rexppc.dll and rexbase.dll)
    check(set(info["runtime_imports"]) >= {"rexppc.dll", "rexbase.dll"}
          and all(k.lower().startswith("rex") and k.lower() != "rexruntime.dll" for k in info["runtime_imports"]),
          "the built module's imports name the SDK's libraries (%s)" % sorted(info["runtime_imports"]))
    lib = os.path.join(mdir, info["library"])
    real = ep.approved
    try:
        ep.approved = lambda: {ep._sha(lib)}
        market = market_with(tmp, "m14", mdir, "hodfork")
        p = ep.plan(exe, market)
        check([m[1]["name"] for m in p["modules"]] == [info["name"]] and not p["problems"],
              "plan: the v0.14 module is used, no problems (%s)" % p["problems"])
        ep.sync(exe, market)
        txt = open(os.path.join(os.path.dirname(exe), "hodmods", "modules.txt")).read()
        check("\nruntime rexkernel.dll " in txt and "|modules\\%s" % info["library"] in txt,
              "modules.txt: the rexkernel.dll runtime line and the clone's line (%r)" % txt[:300])
        check(ep.runtime_listed(exe), "runtime_listed: the list names the install's rexkernel.dll")
        check(not os.path.exists(os.path.join(os.path.dirname(exe), "dxgi.dll")), "no HoD proxy on the fork")
        # a module whose import library is missing beside the game: refused, named for its stage
        os.remove(os.path.join(os.path.dirname(exe), "rexppc.dll"))
        ep._IMPORTS.clear()
        p = ep.plan(exe, market)
        check(not p["modules"] and any("another version" in x for x in p["problems"]),
              "a v0.14 install missing one of the module's libraries: refused (%s)" % p["problems"][:1])
        # an older PC build's (rexruntime.dll) module put in a package's hodfork folder: refused
        wx = sorted(glob.glob(os.path.join(ROOT, "projects", "enemymods", "DLL_*", "harmonyrecomp", "DLL_*.harmonyrecomp.json")))
        if wx:
            wdir = os.path.dirname(wx[0])
            wlib = os.path.join(wdir, json.load(open(wx[0]))["library"])
            ep.approved = lambda: {ep._sha(wlib)}
            exe2 = fake_game(tmp, "g14b", [os.path.join(gdir, d) for d in ("rexkernel.dll", "rexppc.dll", "rexbase.dll")])
            p = ep.plan(exe2, market_with(tmp, "m14b", wdir, "hodfork"))
            check(not p["modules"] and any("another recomp" in x for x in p["problems"]),
                  "a rexruntime.dll module in the hodfork folder: refused as built for another recomp")
    finally:
        ep.approved = real


def main():
    tmp = tempfile.mkdtemp(prefix="test_v014_")
    try:
        test_config_includes(tmp)
        test_profiles()
        test_private_profile(tmp)
        test_plan(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("FAILED: %d" % len(FAILS) if FAILS else "all ok")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
