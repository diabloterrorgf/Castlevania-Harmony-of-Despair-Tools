"""No enemy code leaves this PC in a shared file or comes in from one (user 2026-12-22), neither DLLs nor the Xbox code (XEX) of
enemies made from scratch: .hodenemy, share packs, .hodchapter and mod lists; an install takes the code built here, and only
that of the very enemy the file brings. The XEX files are real builds in a temp folder, the libraries stand-ins. No game, DLC or compiler is needed.

  .venv/Scripts/python.exe -I tools/hodlib/test_no_shared_dlls.py"""
import io
import json
import os
import shutil
import struct
import sys
import tempfile
import zipfile

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOOLS)
from hodlib import chapterpack, customenemies as ce, enemyclone, enemylib, enemymodule, enemyproxy, levelmodules as lm, sharepack  # noqa: E402
from hodlib.scratch import ownedit, ownkind, selftest_m4, selftest_m5  # noqa: E402
from hodlib.stage import StageDef  # noqa: E402

FAILS = []
EID, IB, SB = "zshar", 0x86000000, 0x86100000
NAME = enemylib.clone_name(EID)
SHOT = ownkind.shot_module_name(NAME)
CLONE = "DLL_BatCV"
PE = b"MZ" + bytes(58) + struct.pack("<I", 0x80) + bytes(0x40) + b"PE\0\0" + b"attacker's code"
BAT = {"id": "b", "base": "DLL_FCbat", "name": "Cave Bat", "clone": {"name": CLONE, "image_base": "0x86200000"}}


def check(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond else " (%s)" % (str(detail)[:300],)))
    if not cond:
        FAILS.append(what)


def refused(fn, part, what, *errors):
    try:
        got = fn()
    except errors as ex:
        check(part in str(ex), what, ex)
    else:
        check(False, what, "taken: %s" % (got,))


def zipped(files):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for n, b in files.items():
            z.writestr(n, b)
    return out.getvalue()


def files_of(data):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        return {n: z.read(n) for n in z.namelist()}


def has_xex(data):
    return sorted(n for n, b in files_of(data).items() if b[:4] == b"XEX2")


def programs(root):
    """Every file under root that holds the attacker's code."""
    return [os.path.join(d, f) for d, _, fs in os.walk(root) for f in fs if b"attacker" in open(os.path.join(d, f), "rb").read()]


def lib(store, name, prof, **info):
    """A stand-in library built here."""
    d = os.path.join(store, name, prof)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "harmonyrecomp_%s.dll" % name), "wb") as f:
        f.write(b"MZ built here")
    with open(os.path.join(d, "%s.%s.json" % (name, prof)), "w") as f:
        json.dump(dict({"name": name, "profile": prof, "image_base": "0x86200000", "layout": enemyclone.LAYOUT, "built_here": True}, **info), f)


def hidden():
    known = lambda n: n.startswith("modules/")   # noqa: E731
    look = lambda f: lm.hidden_programs(zipfile.ZipFile(io.BytesIO(zipped(f))), known)   # noqa: E731
    check(look({"modules/x/a.dll": PE, "a.png": b"\x89PNG", "s.wav": b"RIFF"}) == [], "a known place and plain files: nothing hidden")
    check(look({"assets/a.png": PE}) == ["assets/a.png"], "a program under a picture's name")
    check(look({"b/lib.png": b"\x7fELF" + bytes(80)}) == ["b/lib.png"], "a Linux one too")
    check(look({"x/a.DLL": b"no"}) == ["x/a.DLL"] and look({"x/run.bat": b"no"}) == ["x/run.bat"], "a program's name with anything in it")
    check(all(look({"d/a.png": m + bytes(80)}) == ["d/a.png"] for m in (b"XEX2", b"XEX1", b"XEX?")) and look({"d/a.xex": b"no"}) == ["d/a.xex"],
          "Xbox code is one too, whatever it is called")
    check(look({"d/a.txt": b"XEXTRA lines"}) == [], "a text that starts alike is none")
    check(look({"d.dat": b"MZ" + bytes(100)}) == [] and look({"d.dat": b"MZ" + b"\xff" * 100}) == [], "data that only starts like one is none")


def enemy_files(tmp, store, assets):
    own, ai = selftest_m5._shooter(assets, name=NAME, stem=EID, ib=IB, sb=SB)
    e = enemylib.save({"id": EID, "version": 0, "kind": "own", "base": "own", "name": "Spitter", "desc": "", "bestiary": True,
                       "hp": 40, "attack": 14, "defense": 0, "defense2": 0, "points": 200, "common": 0, "common_chance": 0,
                       "rare": 0, "rare_chance": 0, "soul": 0, "soul_chance": 0, "resist": [0] * 11, "ai": ai, "own": own})
    ownedit.build(e, profiles=(), assets=assets, log=lambda m: None)
    st = os.path.join(store, NAME, "own")
    info = ownkind.read_store(st)
    sh = ownkind.shot_of(info)

    p = ownedit.prepare(own, ai, assets=assets)
    want = ownkind.images_elsewhere(p["spec"], IB, (p["shot_spec"], SB))
    check(ownkind.has_moves(info) and ownkind.moved(st) == want, "the shared build alone gives the images OpenHoD's library is built from")
    bad = dict(info, moves=dict(info["moves"], **{info["xex"]: [2, 2, 2]}))
    d = os.path.join(tmp, "bad")
    shutil.copytree(st, d)
    json.dump(bad, open(os.path.join(d, "own.json"), "w"))
    refused(lambda: ownkind.moved(d), "doesn't fit", "a list of moving places that isn't this build's", ce.CustomEnemyError)
    for mv in ([-2], ["2"], [True], 5):
        refused(lambda: ownkind.check_info(dict(info, moves={info["xex"]: mv}), "x"), "damaged", "a damaged list (%r)" % (mv,), ce.CustomEnemyError)

    selftest_m4._fake_modules(NAME, IB, info["sha256"][NAME + ".xex"], store)
    selftest_m5._fake_shot_modules(NAME, SHOT, sh["image_base"], info["sha256"][SHOT + ".xex"], store)
    with open(enemylib.export_pack(EID, os.path.join(tmp, "exp")), "rb") as f:
        data = f.read()
    names = list(files_of(data))
    check(not any(n.startswith(("modules/", "own/")) or n.lower().endswith((".dll", ".xex")) for n in names) and not has_xex(data),
          "a .hodenemy carries no code at all", names)
    data = zipped(dict(files_of(data), **{"own/" + rel: open(os.path.join(st, *rel.split("/")), "rb").read() for rel in ownkind.shared_files(st, info)}))
    check(has_xex(data) == ["own/%s.xex" % NAME, "own/%s.xex" % SHOT], "(what older tools wrote)", has_xex(data))

    def fresh(files, **k):
        shutil.rmtree(store, ignore_errors=True)
        shutil.rmtree(enemylib.LIB, ignore_errors=True)
        return enemylib.import_pack(zipped(files), **k)
    old = dict(files_of(data), **{"modules/wrexxial/harmonyrecomp_%s.dll" % NAME: PE, "modules/wrexxial/%s.wrexxial.json" % NAME: b"{}",
                                  "modules/hodfork/harmonyrecomp_%s.dll" % NAME: PE})
    n = fresh(old)["notes"]
    check(sum("its code in the file was left out" in x and "shared file" in x for x in n) == 1, "its author's Xbox code: left out, said once, nothing asked", n)
    check("2 enemy DLLs in the file were ignored: enemies are built on your own PC" in n, "an older file: its DLLs are ignored, said once", n)
    check(not os.path.exists(st) and not programs(tmp) and not ce.module_profiles(NAME), "and none of it is here")
    refused(lambda: fresh(dict(files_of(data), **{"assets/extra.png": b"XEX2" + bytes(80)})), "program", "Xbox code hidden as a picture: refused", enemylib.EnemyLibError)
    evil = dict(files_of(data), **{"sounds/extra.wav": PE})
    refused(lambda: fresh(evil), "program", "a DLL hidden as a sound: refused", enemylib.EnemyLibError)
    check(not os.path.exists(store) and not programs(tmp), "and nothing written")

    shutil.rmtree(enemylib.LIB, ignore_errors=True)
    clone = {"id": "batcv", "version": 1, "kind": "clone", "base": "DLL_FCbat", "name": "Cave Bat", "desc": "", "bestiary": True, "hp": 1,
             "attack": 1, "defense": 0, "defense2": 0, "points": 0, "common": 0, "common_chance": 0, "rare": 0, "rare_chance": 0, "soul": 0,
             "soul_chance": 0, "resist": [0] * 11, "clone": {"name": enemylib.clone_name("batcv"), "image_base": "0x86200000"}}
    cn = clone["clone"]["name"]
    r = fresh({"enemy.json": json.dumps(clone), "modules/wrexxial/harmonyrecomp_%s.dll" % cn: PE, "modules/wrexxial/%s.wrexxial.json" % cn: b"{}"})
    check(any("1 enemy DLL in the file was ignored" in x for x in r["notes"]) and any("Build modules" in x for x in r["notes"]) and
          not programs(tmp), "a clone's file: no question, its DLL ignored, build it here", r["notes"])
    lib(store, cn, "hodfork")
    lib(store, cn, "harmonyrecomp")
    with open(enemylib.export_pack("batcv", os.path.join(tmp, "exp")), "rb") as f:
        names = list(files_of(f.read()))
    check(not any("modules" in n or n.endswith(".dll") for n in names), "a clone's .hodenemy carries no library of any game", names)
    return data


def fits(store):
    shutil.rmtree(store, ignore_errors=True)
    i = lm.items([BAT, dict(BAT, name="Twin"), {"base": "DLL_FCbat", "name": "Plain"}, {"clone": {"name": "../../x"}}, 5])
    check([x["name"] for x in i] == [CLONE], "one item per game name, bad names none")
    i = i[0]
    why = lambda prof="harmonyrecomp", **k: lm.misfit(dict(i, e=dict(BAT, **k)), prof)   # noqa: E731
    check("not built" in why(), "no library: not built")
    lib(store, CLONE, "harmonyrecomp", base="DLL_FCbat")
    check(why() == "" and "not built" in why("hodfork"), "one built for this game fits this game only")
    check("address" in why(clone={"name": CLONE, "image_base": "0x86300000"}), "another address")
    check("boss" in why(clone=dict(BAT["clone"], boss=True)), "another boss setting")
    check("size" in why(art={"scale": 2}), "another size")
    check("another enemy" in why(base="DLL_FCzombi"), "a library of an enemy that only has the same name")
    lib(store, CLONE, "harmonyrecomp", built_here=None)
    check("not built" in why(), "the older PC build library without the mark of a build here: it may be out of an old file")
    lib(store, CLONE, "hodfork", built_here=None, layout=3, relocatable=True)
    check(why("hodfork") == "", "OpenHoD's never came in a file: no mark needed")
    lib(store, CLONE, "harmonyrecomp", base="DLL_FCbat")
    real = enemyproxy.load_problem
    enemyproxy.load_problem = lambda exe, f: "built for another version of the game" if exe == "new.exe" else ""
    try:
        check(lm.misfit(i, "harmonyrecomp", exe="old.exe") == "" and "another version" in lm.misfit(i, "harmonyrecomp", exe="new.exe"),
              "one this game can't load (after its update) counts as not built")
    finally:
        enemyproxy.load_problem = real
    both = lm.items([{"base": "own", "name": "S", "own": {"name": NAME}, "clone": {}}])
    check([(x["name"], x["kind"]) for x in both] == [(NAME, "own")], "an own enemy with an empty clone part is still one")
    check(lm.cannot(i, "harmonyrecomp") == "" and lm.cannot(dict(i, e=dict(BAT, clone={"name": CLONE})), "harmonyrecomp") == ce.NO_ADDRESS,
          "what can be built here")


def put_build(store, own_data):
    """The Spitter's build on this PC, as the Enemy Maker leaves it."""
    st = os.path.join(store, NAME, "own")
    shutil.rmtree(st, ignore_errors=True)
    for n, b in files_of(own_data).items():
        if n.startswith("own/"):
            p = os.path.join(st, *n[4:].split("/"))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "wb") as f:
                f.write(b)
    return st


def chapter(tmp, store, own_data):
    """An own enemy and a clone in a chapter of older tools, with their DLLs, and hostile ones."""
    f = files_of(own_data)
    info = json.loads(f["own/own.json"])
    own = {"id": "a", "base": "own", "name": "Spitter", "own": {"name": NAME, "image_base": "0x%08X" % IB, "shots": ["spit"]}}
    base = "package/%s/%s/" % (ownkind.STAGE_DIR, NAME.lower())
    man = {"format": 1, "title": "T", "package": 31, "stage": "stage31_00", "map": "map31_00"}
    good = {"manifest.json": json.dumps(man), "package.header": bytes(chapterpack.HEADER_SIZE),
            "package/data/x.dat": b"level", "package/000info/package31.dat": b"",
            **{"package/data/stage/" + n: b"" for n in ("map31_00.dds", "stage31_00_hit.hit2", "stage31_00_set.dat")},
            "package/data/stage/stage31_def.dat": StageDef("stage31_00", "map31_00", 31, 7, 0, 0, 0, 0, "BGM_1_1", "").serialize(),
            "package/" + ce.RECIPE: json.dumps({"format": 1, "enemies": [own, BAT]})}
    good.update({base + ownkind.staged_name(n[4:]): b for n, b in f.items() if n.startswith("own/")})
    old = dict(good, **{"package/hodmods/harmonyrecomp/harmonyrecomp_%s.dll" % n: PE for n in (NAME, SHOT, CLONE)})
    old.update({"package/hodmods/harmonyrecomp/%s.harmonyrecomp.json" % n: b"{}" for n in (NAME, SHOT, CLONE)})

    def written(files):
        p = os.path.join(tmp, "c%d.hodchapter" % len(os.listdir(tmp)))
        with open(p, "wb") as g:
            g.write(zipped(files))
        return p
    shutil.rmtree(store, ignore_errors=True)
    p = written(old)
    try:
        m = chapterpack.read_manifest(p)
    except chapterpack.PackError as ex:
        check(False, "an older chapter with DLLs is read", ex)
        return
    check(m["ignored_dlls"] == 3 and m["enemy_modules"] == {} and "guest_code" not in m, "an older chapter: its DLLs don't count", m)
    check(ce.pack_lacking_modules(p, "harmonyrecomp") == ["Spitter", "Cave Bat"], "its enemies must be built here", ce.pack_lacking_modules(p, "harmonyrecomp"))
    refused(lambda: chapterpack.read_manifest(written(dict(good, **{"package/data/y.dat": PE}))), "program", "a DLL hidden as data: refused", chapterpack.PackError)
    for where in ("package/data/y.dat", "editor/y.dat", base + "sprites/p_x.opd"):
        refused(lambda: chapterpack.read_manifest(written(dict(good, **{where: b"XEX2" + bytes(80)}))), "program", "Xbox code hidden as %s: refused" % where, chapterpack.PackError)
    refused(lambda: chapterpack.read_manifest(written(dict(good, **{"package/HODMODS/wrexxial/a.dll": PE}))), "unexpected", "one beside the modules folder: refused", chapterpack.PackError)
    refused(lambda: chapterpack.read_manifest(written(dict(good, **{"editor/evil.exe": PE}))), "program", "one in the editor's part: refused", chapterpack.PackError)

    it = {i["name"]: i for i in lm.of_pack(p)}
    print("---- the Spitter's code: only this PC's own")
    check(lm.own_code(it[NAME]) == lm.NOT_SHARED, "not here: it can't be used", lm.own_code(it[NAME]))
    selftest_m4._fake_modules(NAME, IB, info["sha256"][NAME + ".xex"], store)
    selftest_m5._fake_shot_modules(NAME, SHOT, SB, info["sha256"][SHOT + ".xex"], store)
    check("code is not on this PC" in lm.misfit(it[NAME], "harmonyrecomp"), "nor with a library alone", lm.misfit(it[NAME], "harmonyrecomp"))
    shutil.rmtree(store)
    check(lm.why_not(lm.missing(lm.of_pack(p), "harmonyrecomp"), "harmonyrecomp") == "Spitter: " + lm.NOT_SHARED, "one plain line")
    refused(lambda: lm.build(lm.of_pack(p), "harmonyrecomp", tmp), "", "and can't be built from the file", ValueError)
    st = put_build(store, own_data)
    check(lm.own_code(it[NAME]) == "" and lm.cannot(it[NAME], "hodfork") == "", "built by this PC's Enemy Maker: it can")
    with open(os.path.join(st, SHOT + ".xex"), "ab") as g:
        g.write(b"x")
    check(lm.own_code(it[NAME]) == lm.OTHER_BUILD, "another build of its projectiles: not that one")
    put_build(store, own_data)

    # the build itself, with a stand-in for the compiler
    real, made = (enemymodule.available, enemymodule.build, ce.clone_image, ce.base_record), []

    def fake(prof, xex, name, ib, out_dir, **k):
        made.append((name, prof, bool(k.get("reloc"))))
        os.makedirs(out_dir, exist_ok=True)
        with open(os.path.join(out_dir, "harmonyrecomp_%s.dll" % name), "wb") as g:
            g.write(b"MZ built here")
        with open(os.path.join(out_dir, "%s.%s.json" % (name, prof)), "w") as g:
            json.dump({"name": name, "profile": prof, "image_base": "0x%08X" % ib, "layout": 3 if k.get("reloc") else enemyclone.LAYOUT,
                       "relocatable": bool(k.get("reloc")), "built_here": True, "base": k.get("base")}, g)
    x = os.path.join(tmp, "dll", "enemy")
    os.makedirs(x)
    shutil.copyfile(os.path.join(tmp, "bad", NAME + ".xex"), os.path.join(x, "DLL_FCbat.dll"))
    try:
        enemymodule.available, enemymodule.build = (lambda prof, *a: ""), fake
        ce.clone_image, ce.base_record = (lambda *a: b"clone"), (lambda *a: (None, tmp))
        enemymodule.PROFILES["harmonyrecomp"] = {"title": "a game whose modules have fixed addresses"}   # (no profile of the tools')
        for prof in ("hodfork", "harmonyrecomp"):
            done = lm.build(lm.of_pack(p), prof, tmp, lambda m: None)
            check(sorted(done) == sorted([NAME, CLONE]) and lm.missing(lm.of_pack(p), prof) == [], "%s: every enemy is built from what this PC has" % prof, done)
        check(all(m[2] for m in made if m[1] == "hodfork") and not any(m[2] for m in made if m[1] == "harmonyrecomp") and len(made) == 6,
              "OpenHoD's to run at any address, the projectiles' with them", made)
        made.clear()
        check(lm.build(lm.of_pack(p), "hodfork", tmp, lambda m: None) == [] and not made, "built already: nothing to do")
        enemymodule.available = lambda prof, *a: "no compiler"
        shutil.rmtree(store)
        refused(lambda: lm.build(lm.of_pack(p), "hodfork", tmp), "no compiler", "without a builder: why", ValueError)
        enemymodule.available = lambda prof, *a: ""
        st = put_build(store, own_data)
        j = json.load(open(os.path.join(st, "own.json")))
        j.pop("moves")
        json.dump(j, open(os.path.join(st, "own.json"), "w"))
        refused(lambda: lm.build(lm.of_pack(p), "hodfork", tmp), "older tools", "a build of older tools can't be made for OpenHoD: said", ValueError)
    finally:
        enemymodule.PROFILES.pop("harmonyrecomp", None)
        enemymodule.available, enemymodule.build, ce.clone_image, ce.base_record = real
    shutil.rmtree(store, ignore_errors=True)

    lib(store, CLONE, "harmonyrecomp")
    selftest_m4._fake_modules(NAME, IB, info["sha256"][NAME + ".xex"], store)
    selftest_m5._fake_shot_modules(NAME, SHOT, SB, info["sha256"][SHOT + ".xex"], store)
    put_build(store, own_data)
    m = chapterpack.read_manifest(p)
    check(ce.pack_lacking_modules(p, "harmonyrecomp") == [] and sorted(x["name"] for x in m["enemy_modules"]["harmonyrecomp"]) == sorted([NAME, SHOT, CLONE]),
          "built here: what an install puts in", m["enemy_modules"])
    real = ce.finalize
    ce.finalize = lambda dst, *a, **k: []   # (its records come from the game's files, which are not needed here)
    try:
        r = chapterpack.install(p, os.path.join(tmp, "content"), os.path.join(tmp, "headers"), 5, 12)
    finally:
        ce.finalize = real
    mods = os.path.join(r["folder"], "hodmods", "harmonyrecomp")
    got = {n: open(os.path.join(mods, n), "rb").read() for n in os.listdir(mods) if n.endswith(".dll")}
    check(len(got) == 3 and all(b.startswith(b"MZ") and b"attacker" not in b for b in got.values()), "the install holds the libraries built here", list(got))
    check(not [x for x in programs(tmp) if not x.endswith(".hodchapter")], "and nothing of the file's DLLs is anywhere")
    src = os.path.join(r["folder"], *ownkind.STAGE_DIR.split("/"), NAME.lower())
    code = {NAME + ".xex": NAME + ".xex", SHOT + ".xex": ownkind.staged_name(SHOT + ".xex")}
    check(all(open(os.path.join(src, b), "rb").read() == f["own/" + a] for a, b in code.items()), "and the Xbox code this PC built", os.listdir(src))
    broken = written(dict(old, **{base + NAME + ".xex": b"XEX2 attacker's code", "package/dll/shot/dllshotEvil1.dll": b"XEX2 attacker's code"}))
    ce.finalize = lambda dst, *a, **k: []
    try:
        r2 = chapterpack.install(broken, os.path.join(tmp, "content"), os.path.join(tmp, "headers"), 6, 13)
        check(not programs(r2["folder"]) and not os.path.exists(os.path.join(r2["folder"], "dll")), "other Xbox code in the file: never installed", programs(r2["folder"]))
        chapterpack.uninstall(os.path.join(tmp, "content"), os.path.join(tmp, "headers"), 6)
        j = json.loads(files_of(open(p, "rb").read())[base + "own.json"])
        j["sha256"][NAME + ".xex"] = "2" * 64
        refused(lambda: chapterpack.install(written(dict(old, **{base + "own.json": json.dumps(j)})), os.path.join(tmp, "content"), os.path.join(tmp, "headers"), 6, 13),
                "not the one this chapter was made with", "a chapter made with another build than this PC's: not installed", chapterpack.PackError)
        shutil.rmtree(os.path.join(store, NAME, "own"))
        refused(lambda: chapterpack.install(p, os.path.join(tmp, "content"), os.path.join(tmp, "headers"), 6, 13), "its code was left out",
                "a PC without a build of its own: not installed, and why", chapterpack.PackError)
        check(sorted(os.listdir(os.path.join(tmp, "content"))) == ["HoDMod_05"], "nothing half done is left", os.listdir(os.path.join(tmp, "content")))
    finally:
        ce.finalize = real
        put_build(store, own_data)
    out = os.path.join(tmp, "again.hodchapter")
    chapterpack.export_package(r["folder"], os.path.join(tmp, "headers", "HoDMod_05.header"), out, dict(man, package=5, stage="stage05_00", map="map05_00"))
    names = zipfile.ZipFile(out).namelist()
    check(not has_xex(open(out, "rb").read()) and has_xex(open(p, "rb").read()), "nor any Xbox code", has_xex(open(out, "rb").read()))
    check(not any("hodmods" in n for n in names) and not chapterpack.holds_modules(out) and chapterpack.holds_modules(p), "a pack made from the install holds none", names)
    from modloader import modlist
    h = modlist.game_hash(r["folder"])
    lib(store, CLONE, "harmonyrecomp")
    shutil.copyfile(__file__, os.path.join(mods, "harmonyrecomp_%s.dll" % CLONE))
    check(modlist.game_hash(r["folder"]) == h, "two players' own builds don't make the chapter another one")


def callers():
    """Every place that asks what is missing, or builds it, names the game: else one it can't load counts as built."""
    import re
    for f, n in (("modloader/modloader.py", 3), ("editor/enemymaker.py", 2)):
        s = open(os.path.join(TOOLS, *f.split("/")), encoding="utf-8").read()
        calls = [re.sub(r"\s+", " ", s[m.start():s.index("\n", s.index("exe=", m.start())) if "exe=" in s[m.start():m.start() + 260] else m.end()])
                 for m in re.finditer(r"levelmodules\.(missing|build)\(", s)]
        check(len(calls) == n and all("exe=" in c for c in calls), "%s names the game" % f, calls)


def share(tmp, store, own_data):
    """Share packs: a level that places one is refused, an unplaced one is no hindrance, an older pack is read without the code."""
    own = {"id": "a", "base": "own", "name": "Spitter", "own": {"name": NAME, "image_base": "0x%08X" % IB, "shots": ["spit"]}}
    level = {"name": "zz_nocode", "width": 16, "height": 16, "tilesets": [], "custom_enemies": [own, BAT], "id": "x",
             "normal": {"enemies": [{"name": "@a", "x": 1, "y": 1, "flags": 0}, {"name": "@b", "x": 1, "y": 1, "flags": 0}]}}
    saved = sharepack.PROJECTS
    sharepack.PROJECTS = os.path.join(tmp, "projects")
    os.makedirs(sharepack.PROJECTS)
    out = os.path.join(tmp, "s.hodlevel.zip")

    def save(p):
        with open(os.path.join(sharepack.PROJECTS, "zz_nocode.json"), "w") as f:
            json.dump(p, f)
    try:
        save(level)
        put_build(store, own_data)
        refused(lambda: sharepack.export("zz_nocode", out), "Spitter is not in your enemy library any more", "a level with only its old build: refused, named", ValueError)
        check(not os.path.exists(out), "and no file is written")
        why = lm.share_refusal(level)
        check("no file was written" in why and "only its old build" in why and "Cave Bat" not in why, "with why", why)
        spawned = dict(level, normal={"enemies": [], "spawners": [{"name": "@a"}]})
        check(lm.share_refusal(spawned) and not lm.share_refusal(dict(level, normal={"enemies": []})) and not lm.share_refusal({}), "a spawner's counts, one that is nowhere doesn't")
        sharepack.export("zz_nocode", out, private=True)
        check(not has_xex(open(out, "rb").read()), "this PC's own Install carries none either")
        inner = files_of(open(out, "rb").read())
        old = zipped(dict(inner, **{"enemymods/%s/%s" % (NAME, n): b for n, b in files_of(own_data).items() if n.startswith("own/")},
                          **{"enemymods/%s/wrexxial/harmonyrecomp_X.dll" % NAME: PE}))
        check(len(has_xex(old)) == 2, "(what older tools wrote)")
        r = sharepack.import_pack(old)
        check(r["code_left_out"] == [] and any("the build of it on this PC is used" in x for x in r["renamed"]), "its author's own PC: its build here is used, said", r)
        shutil.rmtree(store)
        r = sharepack.import_pack(old)
        check(r["code_left_out"] == ["Spitter"] and sum("Spitter" in x and "left out" in x and "shared file" in x for x in r["renamed"]) == 1 and not os.path.exists(store),
              "another PC: read without the code, one line", r)
        check(os.path.isfile(os.path.join(sharepack.PROJECTS, r["project"] + ".json")), "the level itself is in")
        for where in ("enemymods/%s/own/a.dll" % NAME, "assets/a.png"):
            refused(lambda: sharepack.import_pack(zipped(dict(inner, **{where: PE}))), "program", "a DLL as %s: refused" % where, ValueError)
        refused(lambda: sharepack.import_pack(zipped(dict(inner, **{"enemymods/%s/own/own.json" % NAME: b"XEX2" + bytes(80)}))), "program", "Xbox code under another name: refused", ValueError)
    finally:
        sharepack.PROJECTS = saved


def lists(tmp, store, own_data):
    """A mod list names an installed level with one, and never holds its file; the editor's chapter export refuses it."""
    from modloader import modloader as ml
    folder = os.path.join(tmp, "content", "HoDMod_05")   # (chapter()'s install)
    ps = [{"kind": "mod", "name": "HoDMod_05", "package": 5, "title": "Cave", "folder": folder, "stages": [{"chapter": 12, "stage": "stage05_00"}],
           "mod": {"loader_id": "m1"}}]
    olds = [os.path.join(tmp, x) for x in os.listdir(tmp) if x.endswith(".hodchapter")]
    real = ml.packages, ml._load, ml.headers_dir, ml.HODMODS, ml._is_installed
    ml.packages, ml.headers_dir, ml._is_installed = (lambda cfg: ps), (lambda cfg: os.path.join(tmp, "headers")), (lambda *a: True)
    ps[0]["mod"]["pack_sha256"] = "x"
    ml.HODMODS = type("H", (), {"list": staticmethod(lambda cfg: []), "active": staticmethod(lambda m: [])})
    try:
        for where in (os.path.join(tmp, "again.hodchapter"), os.path.join(tmp, "gone")):   # (its file is there and as installed; it is gone)
            ml._load = lambda n, d, where=where: [{"id": "m1", "path": where}] if n == "mods.json" else d
            c, _, _, notes = ml.current_setup({})
            check(len(c) == 1 and c[0]["_src"] is None and c[0]["game_sha256"] and sum("Spitter" in n and "never shared" in n for n in notes) == 1 and len(notes) == 1,
                  "a mod list names the level, says why its file isn't in it", (c, notes))
    finally:
        ml.packages, ml._load, ml.headers_dir, ml.HODMODS, ml._is_installed = real
    check(olds, "(the packs are there)")

    sys.path.insert(0, os.path.join(TOOLS, "editor"))
    import server
    level = {"name": "zz_nocode", "custom_enemies": [{"id": "a", "base": "own", "name": "Spitter", "own": {"name": NAME}}],
             "normal": {"enemies": [{"name": "@a"}]}}
    built = []

    def build(*a, **k):
        built.append(1)
        raise RuntimeError("building")
    saved, server.sharepack.PROJECTS = server.sharepack.PROJECTS, os.path.join(tmp, "projects")
    real, server.build_package.build = server.build_package.build, build
    try:
        refused(lambda: server.export_chapter(level, os.path.join(tmp, "out")), "Spitter is not in your enemy library any more", "Export chapter: refused", ValueError)
        check(not built and not os.path.exists(os.path.join(tmp, "out")), "before anything is built or written")
        refused(lambda: server.export_chapter(level, os.path.join(tmp, "out"), private_modules=True), "building", "Install on this PC goes on", RuntimeError)
    finally:
        server.sharepack.PROJECTS, server.build_package.build = saved, real
    src = open(os.path.join(TOOLS, "editor", "server.py"), encoding="utf-8").read()
    check("pack = export_chapter(project, scratch, notes, private_modules=True)" in src and "export_chapter(project, EXPORTS, notes)" in src, "(who asks for which)")


def mods():
    """A game mod (.hodmod) holds none either, under any name."""
    from hodlib import hodmod
    def made(name, blob):
        import hashlib
        return hodmod.Patch(zipped({"hodmod.json": json.dumps({
            "format": "hodmod", "format_version": 1, "id": "x", "title": "X", "version": 1, "author": "t", "needs": ["file-overlay"], "online": "safe",
            "uuid": "3f2b8c1e-1d2a-4b5c-9d8e-7f6a5b4c3d2e", "builds": [{"name": "harmonyrecomp-v0.6.0", "family": "harmonyrecomp", "tested": True}],
            "overlays": [{"id": "o", "target": "data/enemy/a.dat", "file": name, "expect_sha256": "0" * 64, "sha256": hashlib.sha256(blob).hexdigest()}]}), name: blob}))
    check(made("files/a.dat", b"plain").files, "(a plain mod is read)")
    refused(lambda: made("files/a.xex", b"no"), "native code", "a mod with an .xex: refused", hodmod.PatchError)
    refused(lambda: made("files/dllshotEvil1.dat", b"XEX2" + bytes(80)), "native code", "Xbox code under another name in a mod: refused", hodmod.PatchError)


def main():
    tmp = tempfile.mkdtemp(prefix="hod_nodll_")
    store, assets = os.path.join(tmp, "store"), os.path.join(tmp, "assets")
    os.makedirs(assets)
    saved = enemylib.LIB, enemylib.ASSETS, ce.module_store
    enemylib.LIB, enemylib.ASSETS = os.path.join(tmp, "lib"), assets
    ce.module_store = lambda root=None: store
    try:
        hidden()
        data = enemy_files(tmp, store, assets)
        fits(store)
        chapter(tmp, store, data)
        share(tmp, store, data)
        lists(tmp, store, data)
        mods()
        callers()
    finally:
        enemylib.LIB, enemylib.ASSETS, ce.module_store = saved
        shutil.rmtree(tmp, ignore_errors=True)
    print("\n%s" % ("all passed" if not FAILS else "%d FAILED" % len(FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
