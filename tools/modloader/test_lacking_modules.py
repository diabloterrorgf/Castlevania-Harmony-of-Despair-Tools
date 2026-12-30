"""A shared chapter whose enemies aren't built on this PC yet (no file carries their libraries): the Mod Loader refuses it before
anything changes and offers the build, a start is refused too, and the export says who builds them. Packs are made in a temp folder; nothing is installed.

  .venv/Scripts/python.exe -I tools/modloader/test_lacking_modules.py"""
import json
import os
import shutil
import sys
import tempfile
import zipfile

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOOLS)
from hodlib import customenemies as ce, enemyclone, enemylib  # noqa: E402
from modloader import modloader as ml  # noqa: E402

FAILS = []


def check(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond else " (%s)" % (detail,)))
    if not cond:
        FAILS.append(what)


SPITTER = {"id": "a", "base": "own", "name": "Spitter", "own": {"name": "DLL_QWERT", "image_base": "0x86000000", "shots": ["spit"]}}
BAT = {"id": "b", "base": "DLL_FCbat", "name": "Cave Bat", "clone": {"name": "DLL_BatCV", "image_base": "0x86200000"}}
PLAIN = [{"id": "c", "base": "DLL_FCzombi", "name": "Plain"}, {"id": "d", "base": "mod:some-mod/DLL_Other", "name": "A mod's"},
         {"id": "e", "base": "zombi", "name": "Copy"}]


def pack(path, enemies, dlls=()):
    """A .hodchapter with that recipe, and (as older tools made them) enemy DLLs [(profile, module name)]."""
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("manifest.json", "{}")
        z.writestr("package/" + ce.RECIPE, json.dumps({"format": 1, "enemies": enemies}))
        for prof, n in dlls:
            z.writestr("package/hodmods/%s/harmonyrecomp_%s.dll" % (prof, n), "x")
            z.writestr("package/hodmods/%s/%s.%s.json" % (prof, n, prof), "{}")
    return path


def lib(store, name, prof, base):
    d = os.path.join(store, name, prof)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "harmonyrecomp_%s.dll" % name), "w") as f:
        f.write("x")
    with open(os.path.join(d, "%s.%s.json" % (name, prof)), "w") as f:
        json.dump({"name": name, "profile": prof, "image_base": base, "layout": enemyclone.LAYOUT, "built_here": True}, f)


def test_install(tmp):
    p, store = os.path.join(tmp, "a.hodchapter"), ce.module_store()
    lacks = lambda dlls=(), prof="harmonyrecomp", ens=(BAT,): ce.pack_lacking_modules(pack(p, list(ens) + PLAIN, dlls), prof)  # noqa: E731
    check(lacks(ens=(SPITTER, BAT)) == ["Spitter", "Cave Bat"], "the two enemies with code of their own, no others", lacks(ens=(SPITTER, BAT)))
    check(lacks([("harmonyrecomp", "DLL_BatCV")]) == ["Cave Bat"], "a DLL in the file doesn't count")
    lib(store, "DLL_BatCV", "harmonyrecomp", "0x86200000")
    check(lacks() == [] and lacks(prof="hodfork") == ["Cave Bat"], "built here: for that game only")
    lib(store, "DLL_BatCV", "harmonyrecomp", "0x86300000")
    check(lacks() == ["Cave Bat"], "one built for another address doesn't count")
    shutil.rmtree(store)
    with open(p, "wb") as f:
        f.write(b"no zip")
    check(ce.pack_lacking_modules(p, "harmonyrecomp") == [] and ce.pack_lacking_modules(p + ".none", "harmonyrecomp") == [],
          "a file that can't be read: said elsewhere")

    em = {"profile": "harmonyrecomp", "layout": enemyclone.LAYOUT, "present": [], "any_address": False}
    bat = {"harmonyrecomp": [{"name": "DLL_BatCV", "image_base": "0x86200000", "layout": enemyclone.LAYOUT}]}
    for mods, e in (({}, em), (bat, em), ({}, dict(em, profile="hodfork"))):
        why = ml.module_refusal(mods, e, lacking=["Spitter"])
        check("Spitter" in why and "Build enemies" in why, "refused, with what to do", why)
    check(ml.module_refusal(bat, em) == "" and ml.module_refusal({}, em) == "", "nothing lacking: not refused")
    check(ml.module_refusal({}, em, play=True, lacking=["Spitter"]) == "" and ml.module_refusal({}, {}, lacking=["Spitter"]) == "",
          "the look at Play's copy, and no game known: nothing said")
    pack(p, [SPITTER])
    check(ml.lacking_modules(p, {"enemy_modules": em}) == ["Spitter"] and ml.lacking_modules(p, {}) == [], "read for the game in use")


def test_page(tmp):
    """What the page's card says: build them, or why they can't be built."""
    from hodlib import enemymodule
    p, real = os.path.join(tmp, "c.hodchapter"), enemymodule.available
    try:
        enemymodule.available = lambda prof, *a: ""
        ml._KIT_WHY.clear()
        r = ml.enemies_to_build(pack(p, [BAT]), "harmonyrecomp")
        check(r == {"names": ["Cave Bat"], "cannot": ""}, "ready to build", r)
        r = ml.enemies_to_build(pack(p, [dict(BAT, clone={"name": "DLL_BatCV"})]), "harmonyrecomp")
        check(r["cannot"].startswith("Cave Bat: "), "made for OpenHoD only: said", r)
        r = ml.enemies_to_build(pack(p, [SPITTER]), "hodfork")
        check(r["cannot"].startswith("Spitter: ") and "shared file" in r["cannot"] and "left out" in r["cannot"], "one made from scratch, not of this PC: said", r)
        why = ml.cannot_make(p, {"enemy_modules": {"profile": "hodfork"}})
        check(why == r["cannot"] and ml.cannot_make(p, {}) == "" and ml.cannot_make(pack(p, [BAT]), {"enemy_modules": {"profile": "harmonyrecomp"}}) == "",
              "and Install says the same", why)
        enemymodule.available = lambda prof, *a: "no compiler"
        ml._KIT_WHY.clear()
        r = ml.enemies_to_build(pack(p, [BAT]), "harmonyrecomp")
        check(r["cannot"] == "no compiler", "nothing here builds it: why", r)
        enemymodule.available = real   # (a player's PC: no development checkout of OpenHoD)
        ml._KIT_WHY.clear()
        fork = enemymodule.PROFILES.pop("hodfork", None)
        try:
            r = ml.enemies_to_build(pack(p, [BAT]), "hodfork")
            check("kit" not in r and "OpenHoD can't use one from a shared file yet" in r["cannot"], "OpenHoD on a player's PC: never offered, why", r)
            check(ml.enemies_to_build(pack(p, PLAIN), "hodfork") is None, "copies of base-game enemies need nothing there")
        finally:
            if fork:
                enemymodule.PROFILES["hodfork"] = fork
        check(ml.enemies_to_build(pack(p, PLAIN), "harmonyrecomp") is None, "a chapter without such enemies: nothing")
    finally:
        enemymodule.available = real
        ml._KIT_WHY.clear()


def test_install_flow(tmp):
    """install() itself refuses, before anything is written."""
    src = open(ml.__file__, encoding="utf-8").read()
    calls = [ln for ln in src.splitlines() if "why = " in ln and "module_refusal(" in ln]
    check(len(calls) == 2 and all("cannot_make(" in c for c in calls) and src.count("lacking=lacking_modules(") == 2, "both installs (one chapter, a plan) hand it over", calls)


def test_start(tmp):
    """A start is refused while an installed chapter's enemies can't run; the level editor's Play copy doesn't count."""
    from hodlib import enemyproxy
    real, play = enemyproxy.plan, enemyproxy.is_play_copy
    cfg = {"exe": os.path.join(tmp, "x.exe"), "content_root": tmp}
    try:
        enemyproxy.is_play_copy = lambda f: f.endswith("31")
        enemyproxy.plan = lambda *a: {"unusable": {"HoDMod_05", "HoDMod_31"}, "why": {"HoDMod_05": ["Bat has no module"]}}
        try:
            ml._need_enemies(cfg)
            check(False, "a start with an enemy that isn't built is refused")
        except ml.chapterpack.PackError as e:
            check("not started" in str(e) and "Bat has no module" in str(e), "a start with an enemy that isn't built is refused", e)
            check(not isinstance(e, ml.NeedsEnemies), "a package that is no chapter of ours: nothing to choose", e)
        needs(tmp, cfg)
        enemyproxy.plan = lambda *a: {"unusable": {"HoDMod_31"}, "why": {}}
        check(ml._need_enemies(cfg) is None, "the Play copy alone doesn't stop it")
    finally:
        enemyproxy.plan, enemyproxy.is_play_copy = real, play


def needs(tmp, cfg):
    """What Start asks about (NeedsEnemies.chapters): each chapter with its list entry, and whether it can be built."""
    from hodlib import enemymodule, enemyproxy
    bat = pack(os.path.join(tmp, "n.hodchapter"), [BAT])
    pks = [{"name": "HoDMod_05", "kind": "mod", "package": 5, "title": "Cave", "stages": [{"chapter": 12}], "mod": {"loader_id": "m1"}},
           {"name": "HoDMod_06", "kind": "mod", "package": 6, "title": "Lost", "stages": [{"chapter": 13}], "mod": {"loader_id": "m2"}},
           {"name": "HoDEditor_07", "kind": "editor", "package": 7, "title": "Mine", "stages": [], "mod": None}]
    real = ml.packages, ml._load, ml.chapterpack.read_manifest, enemymodule.available
    ml.packages, ml._load = (lambda c: pks), (lambda n, d: [{"id": "m1", "path": bat}, {"id": "m2", "path": bat + ".gone"}] if n == "mods.json" else d)
    enemyproxy.plan = lambda *a: {"profile": "harmonyrecomp", "unusable": {"HoDMod_05", "HoDMod_06", "HoDEditor_07", "HoDMod_31"}, "why": {"HoDMod_05": ["Bat has no module"]}}
    ml.chapterpack.read_manifest = lambda p: {} if os.path.isfile(p) else (_ for _ in ()).throw(ml.chapterpack.PackError("gone"))
    enemymodule.available = lambda prof, *a: ""
    ml._KIT_WHY.clear()
    try:
        ml._need_enemies(cfg)
        check(False, "chapters that can be taken out: asked")
    except ml.NeedsEnemies as e:
        c = {x["folder"]: x for x in e.chapters}
        check("not started" in str(e) and "(and 2 more)" in str(e), "every other start still gets the plain refusal", e)
        check(sorted(c) == ["HoDEditor_07", "HoDMod_05", "HoDMod_06"], "the Play copy isn't asked about", c)
        a = c["HoDMod_05"]
        check((a["id"], a["title"], a["chapter"], a["package"], a["build"]) == ("m1", "Cave", 12, 5, {"names": ["Cave Bat"], "cannot": ""}), "one that can be built", a)
        check(c["HoDMod_06"]["build"] is None, "its file is gone: only without it", c["HoDMod_06"])
        check(c["HoDEditor_07"]["id"] == "" and c["HoDEditor_07"]["kind"] == "editor" and c["HoDEditor_07"]["build"] is None, "one the editor put in: only without it")
        json.dumps(e.chapters)
    finally:
        ml.packages, ml._load, ml.chapterpack.read_manifest, enemymodule.available = real
        ml._KIT_WHY.clear()


def test_new_sdk(tmp):
    """An update of OpenHoD on another SDK version: an enemy built before it would be refused in the game. The Mod Loader (card,
    Install, Start), the Level Editor and the Enemy Maker notice it by themselves, say why in one sentence and offer the build."""
    from hodlib import enemymodule, enemyproxy, levelmodules, library, relocmodule
    game, store = os.path.join(tmp, "openhod"), ce.module_store()
    os.makedirs(game, exist_ok=True)
    exe = os.path.join(game, "harmonyrecomp.exe")
    with open(exe, "wb") as f:
        f.write(b"MZ")

    def sdk(text):
        with open(os.path.join(game, "rexkernel.dll"), "wb") as f:
            f.write(b"MZ\0\0 0.13.5 \0" + text + b"\0 more \0" + text + b"\0")

    def built(**more):
        d = os.path.join(store, "DLL_BatCV", "hodfork")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "harmonyrecomp_DLL_BatCV.dll"), "wb") as f:
            f.write(b"x")
        with open(os.path.join(d, "DLL_BatCV.hodfork.json"), "w") as f:
            json.dump(dict({"name": "DLL_BatCV", "profile": "hodfork", "image_base": "0x86200000", "layout": relocmodule.LAYOUT,
                            "relocatable": True, "built_here": True}, **more), f)

    p = pack(os.path.join(tmp, "s.hodchapter"), [BAT])
    real = ml.config, enemymodule.available, dict(library.PATHS), enemyproxy.can_read_pe
    ml.config = lambda: {"exe": exe}
    enemymodule.available = lambda prof, *a: ""
    enemyproxy.can_read_pe = lambda: False   # (only the version speaks here: these files are no real libraries)
    library.PATHS["exe"] = exe
    ml._KIT_WHY.clear()
    try:
        old, new = b"0.14.0.82-dev.g7cae8f74", b"0.15.0-dev.g2d26a5d7"
        for text, want in ((old, 1), (new, 2), (b"0.15.3.4-dev.g2d26a5d7", 2), (b"no version", None)):
            sdk(text)
            check(relocmodule.game_sdk_image(game) == want, "the game's version is read from its library: %s" % text.decode(), relocmodule.game_sdk_image(game))
        check(relocmodule.game_sdk_image(tmp) is None, "no such library: nothing said")
        # (the fast search in front of it, for a phone: the same answers, two different versions in one library too)
        for text in (old, new, b"0.15.3.4-dev.g2d26a5d7", b"no version", b"x" * 300 + new + b"y" * 5 + old, b"1." + new, b"12.0.15.0-dev.g2d26a5d7", b"0.15.0-dev.gxyz"):
            answers = []
            for fast in (False, True):
                sdk(text)
                relocmodule._GAME.clear()
                if fast:
                    enemyproxy._sdk_image_known(game)
                    check(len(relocmodule._GAME) == 1, "the answer is there before it is asked for")
                answers.append(relocmodule.game_sdk_image(game))
            check(answers[0] == answers[1], "found fast, the same: %s" % text[-30:].decode(), answers)

        built()   # (as every library before the update: no entry)
        sdk(old)
        check(ml.enemies_to_build(p, "hodfork") is None and enemyproxy.load_problem(exe, os.path.join(store, "DLL_BatCV", "hodfork", "harmonyrecomp_DLL_BatCV.dll")) == "",
              "before the update: nothing to build")
        sdk(new)
        r = ml.enemies_to_build(p, "hodfork")
        check(r == {"names": ["Cave Bat"], "cannot": "", "again": levelmodules.AGAIN}, "Mod Loader card: offered, with the reason", r)
        check(ml.lacking_modules(p, {"enemy_modules": {"profile": "hodfork"}}) == ["Cave Bat"], "Mod Loader: Install refuses before anything changes, not the game")
        check(levelmodules.AGAIN.count(".") == 1 and "update" in levelmodules.AGAIN, "one plain sentence", levelmodules.AGAIN)

        from editor import enemymaker
        from hodlib import enemylib as el
        level, lvl = {"custom_enemies": [BAT], "normal": {"enemies": [{"name": "@b"}]}}, enemymaker._level
        enemymaker._level = lambda name: level
        try:
            n = enemymaker.level_needs("Cave")
            check(n and n["names"] == ["Cave Bat"] and n["again"] == levelmodules.AGAIN and not n["cannot"], "Level Editor: Play and Install ask first", n)
            built(sdk_image=2)
            check(enemymaker.level_needs("Cave") is None, "Level Editor: built again: ready")
        finally:
            enemymaker._level = lvl
        check(not el.other_sdk("DLL_BatCV", "hodfork"), "Enemy Maker: built again: fine")
        built()
        check(el.other_sdk("DLL_BatCV", "hodfork"), "Enemy Maker: the old build is no longer called built")

        # Start: the installed chapter's own copy
        market = os.path.join(tmp, "market")
        d = os.path.join(market, "HoDMod_05", "hodmods", "hodfork")
        os.makedirs(d)
        for f in ("harmonyrecomp_DLL_BatCV.dll", "DLL_BatCV.hodfork.json"):
            shutil.copyfile(os.path.join(store, "DLL_BatCV", "hodfork", f), os.path.join(d, f))
        lib = os.path.join(d, "harmonyrecomp_DLL_BatCV.dll")
        check(enemyproxy.load_problem(exe, lib) == enemyproxy.OTHER_SDK, "Start: the installed copy is known as old", enemyproxy.load_problem(exe, lib))
        pks, parts = [{"name": "HoDMod_05", "kind": "mod", "package": 5, "title": "Cave", "stages": [{"chapter": 12}], "mod": {"loader_id": "m1"}}], (ml.packages, ml._load, ml.chapterpack.read_manifest, enemyproxy.plan)
        ml.packages, ml._load, ml.chapterpack.read_manifest = (lambda c: pks), (lambda n, x: [{"id": "m1", "path": p}] if n == "mods.json" else x), (lambda q: {})
        enemyproxy.plan = lambda *a: {"profile": "hodfork", "unusable": {"HoDMod_05"}, "why": {"HoDMod_05": ["Bat was " + enemyproxy.OTHER_SDK]}}
        try:
            ml._need_enemies({"exe": exe, "content_root": market})
            check(False, "Start: asked before the game starts")
        except ml.NeedsEnemies as e:
            b = e.chapters[0]["build"]
            check(b["names"] == ["Cave Bat"] and b["again"] == levelmodules.AGAIN and not b["cannot"], "Start: Build and start is offered, with the reason", b)
        finally:
            ml.packages, ml._load, ml.chapterpack.read_manifest, enemyproxy.plan = parts
        # the builders of character modules and mod kits: an old library in their caches or in a package is not handed out again
        from hodlib import cotmkit, playerhost, playermodule
        rt = os.path.join(game, "rexkernel.dll")
        was = playerhost.profile_for, playerhost.runtime_key, enemyproxy.approved
        playerhost.profile_for, playerhost.runtime_key = (lambda r: "hodfork"), (lambda r: "now")
        enemyproxy.approved = lambda: {playerhost._sha_file(lib)}
        try:
            check(playerhost.usable_with(lib, rt).endswith(enemyproxy.OTHER_SDK), "builders: an old library is refused", playerhost.usable_with(lib, rt))
            sc, sha = playermodule.seat_constants(13), playerhost._sha_file(lib)
            c = os.path.join(tmp, "cache", "one")
            os.makedirs(c)
            shutil.copyfile(lib, os.path.join(c, sc["library"]))

            def seat(**more):
                with open(os.path.join(c, sc["name"] + ".hodfork.json"), "w") as f:
                    json.dump(dict({"name": sc["name"], "library": sc["library"]}, **more), f)
                with open(os.path.join(c, playerhost.ENTRY), "w") as f:
                    json.dump({"dll_sha256": "d", "library_sha256": sha, "seat": 13, "profile": "hodfork", "runtime": "now"}, f)
                return playerhost.find(rt, "d", cache=os.path.dirname(c), seat=13)
            check(seat() is None and seat(sdk_image=1) is None, "character modules: an old build in the cache is built again")
            check(seat(sdk_image=2) is not None, "character modules: a new one is used, also one for a fixed address")
            k = os.path.join(tmp, "kits", "two")
            os.makedirs(k)
            shutil.copyfile(lib, os.path.join(k, "harmonyrecomp_DLL_Kit.dll"))

            def kit(**more):
                with open(os.path.join(k, "DLL_Kit.hodfork.json"), "w") as f:
                    json.dump(dict({"name": "DLL_Kit"}, **more), f)
                with open(os.path.join(k, cotmkit.ENTRY), "w") as f:
                    json.dump({"name": "DLL_Kit", "xex_sha256": "x", "library_sha256": sha, "profile": "hodfork", "runtime": "now"}, f)
                return cotmkit.find("DLL_Kit", rt, "x", cache=os.path.dirname(k))
            check(kit() is None and kit(sdk_image=2) is not None, "mod kits: the same")
        finally:
            playerhost.profile_for, playerhost.runtime_key, enemyproxy.approved = was

        # Enemy Maker: Preview and Test of one made from scratch
        bs, md = el.build_state, el.other_sdk
        el.build_state = lambda e: {"built": True, "stale": False, "modules": ["hodfork"], "modules_stale": []}
        el.other_sdk = lambda name, prof: name == "DLL_QWERT"
        try:
            check("again" in enemymaker.own_ready(SPITTER, "hodfork"), "Enemy Maker: Preview asks for the build first", enemymaker.own_ready(SPITTER, "hodfork"))
        finally:
            el.build_state, el.other_sdk = bs, md
        js = open(os.path.join(TOOLS, "editor", "static", "editor.js"), encoding="utf-8").read()
        calls = [ln for ln in js.splitlines() if "await playCopy({" in ln]
        check(len(calls) == 2 and js.count("await ceReadyLevel()") == 3, "Level Editor: Play, Test here and Install all ask first", (calls, js.count("await ceReadyLevel()")))
        n = enemymaker.level_needs("", level)
        check(n and n["again"] == levelmodules.AGAIN, "Level Editor: the open level counts, saved or not", n)

        src = open(enemyproxy.__file__, encoding="utf-8").read()
        body = src[src.index("    def unusable_why(who, lib):"):]
        check("built_for_other_sdk(exe, prof, lib)" in body[:body.index("if not can_read_pe()")], "and plan(), which Start asks, looks at it")
    finally:
        ml.config, enemymodule.available, enemyproxy.can_read_pe = real[0], real[1], real[3]
        library.PATHS.clear()
        library.PATHS.update(real[2])
        ml._KIT_WHY.clear()
        shutil.rmtree(store, ignore_errors=True)


def test_old_engine(tmp):
    """After an update of HoD Tools that changes the AI engine, a copy built before it is built again, where this PC can."""
    from hodlib import enemymodule, levelmodules
    store, real, config, p = ce.module_store(), enemymodule.available, ml.config, os.path.join(tmp, "o.hodchapter")
    from hodlib import dlccopies
    supported = dlccopies.supported
    shutil.rmtree(store, ignore_errors=True)
    lib(store, "DLL_BatCV", "harmonyrecomp", "0x86200000")
    path = os.path.join(store, "DLL_BatCV", "harmonyrecomp", "DLL_BatCV.harmonyrecomp.json")

    def engine(e):
        d = json.load(open(path, encoding="utf-8"))
        d.pop("engine", None)
        json.dump(dict(d, **({"engine": e} if e else {})), open(path, "w", encoding="utf-8"))
    pack(p, [BAT])
    try:
        enemymodule.available = lambda prof, *a: ""
        ml.config = lambda: {}   # (no game to load the made-up library)
        dlccopies.supported = lambda exe=None: False   # (as for a copy that needs a library of its own there)
        ml._KIT_WHY.clear()
        engine(enemymodule.engine_version())
        check(ml.enemies_to_build(p, "harmonyrecomp") is None, "built by these tools: nothing to build")
        engine("0123456789ab")
        r = ml.enemies_to_build(p, "harmonyrecomp")
        check(r == {"names": ["Cave Bat"], "cannot": "", "again": levelmodules.AGAIN_TOOLS}, "built by other tools: built again, with the reason", r)
        its = levelmodules.of_pack(p)
        check(levelmodules.misfit(its[0], "harmonyrecomp") == "", "it still fits: an install that can't build takes it")
        folder = os.path.join(tmp, "HoDMod_07")   # (an installed chapter with that library)
        d = os.path.join(folder, ce.MODULES_DIR, "harmonyrecomp")
        os.makedirs(d)
        shutil.copyfile(path, os.path.join(d, os.path.basename(path)))
        entry = {"path": p, "ok": True, "exists": True, "enemy_modules": {"harmonyrecomp": []}}
        ready = lambda **k: ml._update_ready(dict(entry, **k), {}, folder, "harmonyrecomp")  # noqa: E731
        check(not ready(to_build=r) and not ready(), "installed: no Update before it is built again")
        engine(enemymodule.engine_version())
        check(ready(), "built again: Update puts the new one in")
        shutil.copyfile(path, os.path.join(d, os.path.basename(path)))
        check(not ready() and not ml._update_ready(entry, {}, folder), "put in: no Update any more")
        # (installed under another name, as beside another level's other build of it: found by the enemy's id)
        os.remove(os.path.join(d, os.path.basename(path)))
        with open(os.path.join(d, "DLL_QWERT.harmonyrecomp.json"), "w", encoding="utf-8") as f:
            json.dump({"name": "DLL_QWERT", "engine": "0123456789ab"}, f)
        recipe = os.path.join(folder, *ce.RECIPE.split("/"))
        os.makedirs(os.path.dirname(recipe), exist_ok=True)
        with open(recipe, "w", encoding="utf-8") as f:
            json.dump({"enemies": [dict(BAT, clone=dict(BAT["clone"], name="DLL_QWERT"))]}, f)
        check(ready(), "installed under a name of this PC's: Update too")
        engine("0123456789ab")
        check(not ready(), "nothing newer here: no Update")
        enemymodule.available = lambda prof, *a: "no compiler"
        check(ml.enemies_to_build(p, "harmonyrecomp") is None, "nothing here builds it: used as it is, never refused")
    finally:
        enemymodule.available, ml.config, dlccopies.supported = real, config, supported
        ml._KIT_WHY.clear()
        shutil.rmtree(store, ignore_errors=True)


def test_export(tmp):
    level = {"custom_enemies": [SPITTER, BAT] + PLAIN, "normal": {"enemies": [{"name": "@" + e["id"]} for e in [SPITTER, BAT] + PLAIN]}}
    n = enemylib.old_engine_notes(level)
    check(len(n) == 1 and "Cave Bat" in n[0] and "OpenHoD players can't play" in n[0] and "Plain" not in n[0], "the export says who can play it", n)
    check(enemylib.old_engine_notes(dict(level, normal={"enemies": []})) == [] and enemylib.old_engine_notes({}) == [] and
          enemylib.old_engine_notes(None) == [], "enemies the level doesn't place: nothing")


def main():
    tmp = tempfile.mkdtemp(prefix="hod_lacking_")
    real, ce.module_store = ce.module_store, lambda root=None: os.path.join(tmp, "store")
    try:
        for t in (test_install, test_page, test_install_flow, test_start, test_new_sdk, test_old_engine, test_export):
            try:
                t(tmp)
            except Exception as e:  # noqa: BLE001
                check(False, t.__name__, "%s: %s" % (type(e).__name__, e))
    finally:
        ce.module_store = real
        shutil.rmtree(tmp, ignore_errors=True)
    print("\n%s" % ("all passed" if not FAILS else "%d FAILED" % len(FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
