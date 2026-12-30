"""The cotm-enemies mod (tools/modloader/mods/cotm-enemies.hodmod, made by tools/make_hodmods.py --only cotm-enemies) and
its own build (hodlib/cotmkit.py) outside the game (docs/research/CATACOMBS_PORT.md §3.2-3.3 option B, §5, §9 C3-C7):

  * the resource recipe kinds' names agree with hodlib/moduleclone.py, and cotmkit's enemies with the contract;
  * the manifest as built: a built-in package mod (no file of another game, no native code), online safe, its ROM
    resources, its kit package's make (soul and spell tables, text, art, shot modules) and the items list;
  * the kit package assembled at a number the loader picks (23): file names renumbered, soul rows 116-118 and
    learningset row 26 with Dana's values, the text in six languages, the seven shot modules and the sprites they draw
    exactly the converters' (moduleclone, cotm_*_art), every sprite path a kit module names inside the package (the
    FCcommon redirect p_<Stem>c.opd excepted: a missing path on purpose, moduleclone's R. Fireball note);
  * the enemy kit written into a temp store: each folder follows the contract (customenemies.read_mod_enemy), its files
    are the converters' (sprites, the module, portrait.png -> the same .dds compendium_picture makes, voice banks),
    the editor's list (mod_enemies) shows them as not ready until their host libraries exist, items.json lists the
    souls and the spell (items.mod_items / mod_item_owners);
  * cotmkit.status refuses without a dev proxy, without DLC 02/04, and says "can't be built on this PC" without a builder.

  .venv/Scripts/python.exe -I tools/hodlib/test_cotm_enemies_mod.py

Needs the dev game (recomps/gamefiles, read only), its official DLC 02 and 04, the CotM USA ROM zip in the
checkout's root (taken into a temp loader folder) and the built mod. Writes only to a temp folder; never starts the game.
"""
import hashlib
import json
import os
import re
import shutil
import struct
import sys
import tempfile
import time
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from hodlib import (cotmkit, customenemies as ce, enemyproxy, gamepaths, hodmod, items, modpackage,  # noqa: E402
                    moduleclone as mc, playerhost, resources, resrecipes, txrc)
from hodlib import gamefiles  # noqa: E402
from hodlib import cotm_bomber_art as ba, cotm_cerberus_art as ca, cotm_enemy_art as ea  # noqa: E402
from hodlib import cotm_enemy_audio as au  # noqa: E402

FAILS = []
GAME = gamefiles.GAME
EXE = gamefiles.TEST_EXE
CONTENT = gamefiles.PACKAGES
MODS = os.path.join(TOOLS, "dana_mods")   # (Dana's mods, built for pull requests to her: no longer shipped, 2026-12-02)
BUILT = os.path.join(MODS, "cotm-enemies.hodmod")
COTM_ZIP = os.path.join(REPO, "Castlevania - Circle of the Moon (USA).zip")
PKG = 23


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def names_agree():
    check(resrecipes.COTM_ENEMIES == mc.ENEMIES and resrecipes.COTM_KIT_MODULES == mc.KIT,
          "resrecipes' CotM module names are moduleclone's (3 enemies, 7 kit modules)")
    check(set(cotmkit.ENEMIES) == set(mc.ENEMIES) and all(n.lower() in ce.mod_module_names() for n in cotmkit.ENEMIES),
          "cotmkit's enemies are moduleclone's and customenemies.mod_module_names'")
    check(all(cotmkit.ENEMIES[n]["template"] == mc.MODULES[n]["template"] and
              cotmkit.ENEMIES[n]["template"] in ce.BASES for n in cotmkit.ENEMIES),
          "each enemy's row template is its module's template, a customenemies.BASES enemy")
    check([cotmkit.ENEMIES[n]["boss"] for n in mc.ENEMIES] == [False, True, False] and
          [cotmkit.ENEMIES[n]["stats"]["soul"] for n in mc.ENEMIES] == [0x60074, 0x60075, 0x60076] and
          [cotmkit.ENEMIES[n]["stats"]["soul_chance"] for n in mc.ENEMIES] == [40, 0, 40],
          "only Cerberus is a boss; souls 116/117/118 at 40 / 0 (the boss chest) / 40 (Q9)")
    w, c = cotmkit.ENEMIES["DLL_PWorm"]["stats"], cotmkit.ENEMIES["DLL_Cerbs"]["stats"]
    check((w["hp"], w["attack"], w["defense"], w["points"], w["resist"][8]) == (22, 4, 0, 100, 100) and
          (c["hp"], c["attack"], c["points"]) == (1200, 20, 3000), "Dana's worm and Cerberus stats (poison immune worm)")
    for n in mc.ENEMIES:
        try:
            ce._kit_stats(n, cotmkit.ENEMIES[n]["stats"])
            ok = True
        except ce.CustomEnemyError:
            ok = False
        check(ok, "%s's stats pass customenemies' kit checks" % n)
    check([(i["type"], i["index"]) for i in cotmkit.ITEMS] == [(6, 116), (6, 117), (6, 118), (8, 26)],
          "items: souls 116-118, spell 26")


def kit_paths(name):
    """The sprite paths a kit module names (moduleclone renames), but the FCcommon redirect (missing on purpose)."""
    return [new for old, new in mc.MODULES[name]["renames"] if old != mc.FC_COMMON and new.endswith(".opd")]


def proxy_marks(tmp):
    """cotmkit.proxy_ready: the dev builds' explicit mark (whole, NUL-terminated), the older dev builds' module name,
    neither in a release build; the real dev and release builds in work/proxy_dev/out (skipped without them)."""
    def ready(data):
        p = os.path.join(tmp, "marks_%d.dll" % len([n for n in os.listdir(tmp) if n.startswith("marks_")]))
        with open(p, "wb") as f:
            f.write(data)
        cotmkit._PROXY.update(key=None)
        return cotmkit.proxy_ready(p)
    try:
        check(cotmkit.PROXY_MARK == b"hodshotmodules cotm\0", "the mark is the dev builds' whole, NUL-terminated text")
        check(ready(enemyproxy.PROXY_MARK + b"\0" + cotmkit.PROXY_MARK + b"x"), "a dev build with the mark: ready")
        check(ready(enemyproxy.PROXY_MARK + b"\0" + cotmkit.PROXY_MARK_OLD + b"\0"), "an older dev build: ready")
        check(not ready(enemyproxy.PROXY_MARK + b"\0hodshotmodules cotmx\0"), "the text without its NUL: not ready")
        check(not ready(enemyproxy.PROXY_MARK + b" release build"), "a release build: not ready")
        out = os.path.join(REPO, "work", "proxy_dev", "out")
        for name, want in (("dxgi.dll", True), ("dxgi_release_check.dll", False)):
            p = os.path.join(out, name)
            if os.path.isfile(p):
                cotmkit._PROXY.update(key=None)
                check(cotmkit.proxy_ready(p) is want, "the real %s: %s" % (name, "ready" if want else "not ready"))
            else:
                print("skip  the real %s (not built)" % name)
    finally:
        cotmkit._PROXY.update(key=None)


def slot_checks(tmp):
    """cotmkit.slot_clashes / status / ensure: an installed clone at one of the kit's kept slots blocks the mod (status
    incompatible, ensure unusable, so Start stops); the mod's own modules at their slots, and other slots, are fine."""
    saved = (enemyproxy.package_modules, enemyproxy.PROXY)
    mk = os.path.join(tmp, "slots_market")
    os.makedirs(mk)
    fake = {"harmonyrecomp": []}
    enemyproxy.package_modules = lambda market, prof: list(fake.get(prof, []))
    try:
        own = os.path.join(mk, "HoDGameMod_23")
        os.makedirs(own)
        with open(os.path.join(own, "mod.json"), "w", encoding="utf-8") as f:
            json.dump({"hodmod": cotmkit.MOD_ID, "package_id": cotmkit.PACKAGE_ID}, f)
        fake["harmonyrecomp"] = [(own, {"name": "DLL_Cerbs", "image_base": 0x87900000}, "x"),
                            (own, {"name": "DLL_Abcde", "image_base": 0x87A00000}, "x"),
                            (os.path.join(mk, "HoDMod_21"), {"name": "DLL_Abcde", "image_base": 0x87100000}, "x")]
        check(cotmkit.slot_clashes(mk) == [], "the kit's own package at its slots, a clone elsewhere: no clash")
        fake["harmonyrecomp"].append((os.path.join(mk, "HoDMod_20"), {"name": "DLL_Cerbs", "image_base": 0x87900000}, "x"))
        cl = cotmkit.slot_clashes(mk)
        check(cl == [], "an installed level's copy of a mod enemy (kit name at its own slot): no clash (%s)" % cl)
        fake["harmonyrecomp"][-1] = (os.path.join(mk, "HoDMod_20"), {"name": "DLL_Cerbs", "image_base": 0x87200000}, "x")
        cl = cotmkit.slot_clashes(mk)
        check(cl == ["DLL_Cerbs in HoDMod_20 (0x87200000)"], "the kit's module name elsewhere: a clash (%s)" % cl)
        fake["harmonyrecomp"].pop()
        fake["harmonyrecomp"].append((os.path.join(mk, "HoDMod_22"), {"name": "DLL_Zzzzz", "image_base": 0x87600000}, "x"))
        cl = cotmkit.slot_clashes(mk)
        check(cl == ["DLL_Zzzzz in HoDMod_22 (0x87600000)"], "a clone at the worm's kept slot: a clash (%s)" % cl)
        dev = os.path.join(REPO, "work", "proxy_dev", "out", "dxgi.dll")
        if os.path.isfile(dev):
            enemyproxy.PROXY = dev
            cotmkit._PROXY.update(key=None)
            st = cotmkit.status(EXE, mk, installed={})
            check(st and st[0] == "incompatible" and "DLL_Zzzzz" in st[1] and "take the level or mod that brings it out" in st[1],
                  "status: incompatible, names the module and what to do (%s)" % (st,))
        r = cotmkit.ensure(os.path.join(mk, "HoDGameMod_23"), EXE) if playerhost.runtime_of(EXE) else None
        if r is not None:
            check(r["state"] == "unusable" and "DLL_Zzzzz" in r["text"], "ensure (Start): unusable, Start stops (%s)" % r)
        else:
            print("skip  ensure's clash (no older PC build here)")
    finally:
        enemyproxy.package_modules, enemyproxy.PROXY = saved
        cotmkit._PROXY.update(key=None)


def status_checks(tmp):
    saved = enemyproxy.PROXY
    try:
        enemyproxy.PROXY = os.path.join(tmp, "nothing.dll")
        cotmkit._PROXY.update(key=None)
        st = cotmkit.status(EXE, CONTENT)
        if gamefiles.OLD_BUILD:
            check(st and st[0] == "incompatible" and "proxy" in st[1], "without a dev proxy: %s" % (st,))
        else:
            check(st is None, "OpenHoD needs no proxy: %s" % (st,))
        dev = os.path.join(REPO, "work", "proxy_dev", "out", "dxgi.dll")
        if os.path.isfile(dev):
            enemyproxy.PROXY = dev
            cotmkit._PROXY.update(key=None)
            empty = os.path.join(tmp, "empty_content")
            os.makedirs(empty)
            st = cotmkit.status(EXE, empty, installed={})
            check(st and st[0] == "incompatible" and "02" in st[1] and "04" in st[1], "without DLC 02/04: %s" % (st,))
            old = playerhost.builder
            playerhost.builder = lambda fresh=False, prof=None: (None, "no compiler")
            try:
                st = cotmkit.status(EXE, CONTENT, installed={}, store=os.path.join(tmp, "nostore"),
                                    cache=os.path.join(tmp, "nocache"))
            finally:
                playerhost.builder = old
            check(st and st[0] == cotmkit.STATUS and "can't be built on this PC (no compiler)" in st[1], "nothing cached and no builder: %s"
                  % (st,))
    finally:
        enemyproxy.PROXY = saved
        cotmkit._PROXY.update(key=None)


def pending_checks(tmp):
    """cotmkit.pending (the Mod Loader's page before Start): a usable cached build is "cached" (Start puts it in place),
    a running build "building", neither None; by ensure()'s key rules (module file, module code, the runtime)."""
    root = os.path.join(tmp, "pending")
    rt = os.path.join(root, "game", "rexruntime.dll")
    b = bytearray(0x400)
    b[0:2], b[0x80:0x84] = b"MZ", b"PE\0\0"
    struct.pack_into("<I", b, 0x3C, 0x80)
    struct.pack_into("<I", b, 0x80 + 8, 0x6AF3B5DA)
    struct.pack_into("<I", b, 0x80 + 24 + 56, 0x00D40000)
    os.makedirs(os.path.dirname(rt))
    with open(rt, "wb") as f:
        f.write(bytes(b))
    cache = os.path.join(root, "cache")
    tg = [("DLL_PWorm", os.path.join(root, "kit", "DLL_PWorm", "module", "DLL_PWorm.dll"),
           os.path.join(root, "kit", "DLL_PWorm", "hodmods", "harmonyrecomp"), False),
          ("dllshotPWorm", os.path.join(root, "pkg", "dll", "shot", "dllshotPWorm.dll"),
           os.path.join(root, "pkg", "hodmods", "harmonyrecomp"), True)]
    for name, xex, _o, _a in tg:
        os.makedirs(os.path.dirname(xex))
        with open(xex, "wb") as f:
            f.write(b"XEX2 " + name.encode())

    def cached(name, xex, xs=playerhost.extra_digest(None), lib=b"MZ host"):   # (cotmkit.extra faked as None)
        d = os.path.join(cache, "%s-x" % name)
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "harmonyrecomp_%s.dll" % name), "wb") as f:
            f.write(lib)
        with open(os.path.join(d, "%s.harmonyrecomp.json" % name), "w") as f:
            json.dump({"name": name}, f)
        with open(os.path.join(d, cotmkit.ENTRY), "w") as f:
            json.dump({"name": name, "xex_sha256": playerhost._sha_file(xex), "extra_sha256": xs,
                       "library_sha256": sha(lib), "runtime": playerhost.runtime_key(rt), "made": time.time()}, f)
        return d
    saved = (cotmkit.targets, cotmkit.extra, playerhost.runtime_of, playerhost.usable_with)
    try:
        cotmkit.targets = lambda folder, store=None, spec=None, prof=None: list(tg)
        cotmkit.extra = lambda name, spec=None: None
        playerhost.runtime_of = lambda exe: rt
        playerhost.usable_with = lambda lib, runtime: "" if open(lib, "rb").read().startswith(b"MZ host") else "old"
        pend = lambda: cotmkit.pending(os.path.join(root, "pkg"), "game.exe", cache=cache)  # noqa: E731
        check(pend() is None, "pending: nothing cached, nothing building: None (the page's problem)")
        cached("DLL_PWorm", tg[0][1])
        check(pend() is None, "pending: one module still without a usable build: None")
        d = cached("dllshotPWorm", tg[1][1])
        check(pend() == "cached", "pending: every one not in place has a usable cached build: cached (Start places it)")
        with open(os.path.join(d, cotmkit.ENTRY)) as f:
            e = json.load(f)
        with open(os.path.join(d, cotmkit.ENTRY), "w") as f:
            json.dump(dict(e, extra_sha256="another module code"), f)
        check(pend() is None, "pending: a cached build of other module code is not used (ensure's key)")
        with open(os.path.join(d, cotmkit.ENTRY), "w") as f:
            json.dump(dict(e, xex_sha256="0" * 64), f)
        check(pend() is None, "pending: a cached build of another module file is not used")
        cached("dllshotPWorm", tg[1][1], lib=b"MZ built for an old runtime")
        check(pend() is None, "pending: a cached build that doesn't load with the runtime is not used")
        with cotmkit._JLOCK:
            cotmkit._JOBS["pending-test"] = {"state": "running", "msg": "", "done_names": []}
        check(pend() == "building", "pending: one missing while a build runs: building")
        with cotmkit._JLOCK:
            cotmkit._JOBS.pop("pending-test")
        cached("dllshotPWorm", tg[1][1])
        hit = cotmkit.find("DLL_PWorm", rt, playerhost._sha_file(tg[0][1]), playerhost.extra_digest(None), cache=cache)
        cotmkit.place(hit, "DLL_PWorm", tg[0][1], tg[0][2], False)
        check(pend() == "cached", "pending: one in place, the other cached: cached")
        os.remove(tg[1][1])
        check(pend() is None, "pending: a module file missing: None")
    finally:
        cotmkit.targets, cotmkit.extra, playerhost.runtime_of, playerhost.usable_with = saved


def kit_loop_guard(tmp):
    """cotmkit.ensure with a build the check refuses (B-loader-host-rebuild-loop, 0.10.1: 0.10.0 refused every build,
    so each Start built the kit's modules again): a module is built once per run for the same module file, module code,
    runtime build and builder, then said instead of built again; a game update (another runtime build) may build it
    again."""
    root = os.path.join(tmp, "kitloop")
    rt = os.path.join(root, "game", "rexruntime.dll")

    def runtime(ts):
        b = bytearray(0x400)
        b[0:2], b[0x80:0x84] = b"MZ", b"PE\0\0"
        struct.pack_into("<I", b, 0x3C, 0x80)
        struct.pack_into("<I", b, 0x80 + 8, ts)
        struct.pack_into("<I", b, 0x80 + 24 + 56, 0x00D3F000)
        os.makedirs(os.path.dirname(rt), exist_ok=True)
        with open(rt, "wb") as f:
            f.write(bytes(b))
    runtime(0x6AF0C52D)
    pkg = os.path.join(root, "pkg")
    xex = os.path.join(pkg, "dll", "shot", "dllshotPWorm.dll")
    os.makedirs(os.path.dirname(xex))
    with open(xex, "wb") as f:
        f.write(b"XEX2 dllshotPWorm")
    tg = [("dllshotPWorm", xex, os.path.join(pkg, "hodmods", "harmonyrecomp"), True)]
    built = []

    def build_module(prof, name, src, out_dir, extra=None, log=print, spec=None):
        built.append(name)
        with open(os.path.join(out_dir, "harmonyrecomp_%s.dll" % name), "wb") as f:
            f.write(b"MZ built for another game")
        with open(os.path.join(out_dir, "%s.harmonyrecomp.json" % name), "w") as f:
            json.dump({"name": name}, f)
        return {"image_base": "0x%08X" % spec["slot"], "guest_path": "dll/shot/%s.dll" % name.lower()}

    def settle():
        for _ in range(250):
            if not any(j["state"] == "running" for j in cotmkit.job_states().values()):
                return
            time.sleep(0.02)
    saved = (cotmkit.targets, cotmkit.extra, playerhost.runtime_of, playerhost.usable_with, playerhost.builder,
             mc.build_module)
    try:
        cotmkit.targets = lambda folder, store=None, spec=None, prof=None: list(tg)
        cotmkit.extra = lambda name, spec=None: None
        playerhost.runtime_of = lambda exe: rt
        playerhost.usable_with = lambda lib, runtime: (
            "it was built for another version of the game's runtime (1 functions missing)"
            if open(lib, "rb").read(8) == b"MZ built" else "")
        playerhost.builder = lambda fresh=False, prof=None: ({"source": "kit", "tag": "v0.6.0"}, "")
        mc.build_module = build_module
        looks = []
        for _ in range(4):   # (Start after Start)
            looks.append(cotmkit.ensure(pkg, "game.exe", cache=os.path.join(root, "cache")))
            settle()
        check(built == ["dllshotPWorm"], "a kit module the check refuses is built once per run (%s)" % built)
        check(looks[0]["state"] == "building" and looks[1]["state"] == "failed"
              and "does not load with the game's runtime" in looks[1]["text"], "the next look: failed, and why (%s)"
              % looks[1]["text"])
        check(all(x["state"] == "failed" and "is not built again" in x["text"] and "functions missing" in x["text"]
                  for x in looks[2:]), "every look after it: said, never built again (%s)" % looks[2]["text"])
        runtime(0x6B100000)   # (a game update)
        r = cotmkit.ensure(pkg, "game.exe", cache=os.path.join(root, "cache"))
        settle()
        check(r["state"] == "building" and len(built) == 2, "after a game update it may be built again (once)")
    finally:
        (cotmkit.targets, cotmkit.extra, playerhost.runtime_of, playerhost.usable_with, playerhost.builder,
         mc.build_module) = saved


def dana_tables(t, spells):
    """Dana's soul and spell tables (transcribed, never run: poison_worm_soul.soul_table, cerberus_soul.soul_row /
    soul_table / spell_table, skeleton_bomber_soul.soul_row / add_to_package) from DLC 04's tables, with the port's text
    numbers (cotmkit.TEXT_INDEX; Dana's are 0, 2, 3, 4). His rows start 4 bytes after the header, after 4 zero bytes."""
    t_first = struct.unpack_from(">I", t, 12)[0]
    template = t[20 + 60 * (73 - t_first):20 + 60 * (73 - t_first + 1)]   # R. Zombie
    tx = cotmkit.TEXT_INDEX

    def soul(text, power, element, mp, worm=False):
        row = bytearray(template)
        struct.pack_into(">II", row, 0x00, text, text)
        struct.pack_into(">I", row, 0x08, 0x1)                        # SOMA_MASK
        struct.pack_into(">HH", row, 0x0C, 1, 26)                     # bullet soul, DLC shot module
        if element is None:
            struct.pack_into(">h", row, 0x10, power)
        else:
            struct.pack_into(">hH", row, 0x10, power, element)
        struct.pack_into(">H", row, 0x2A, mp)
        struct.pack_into(">H", row, 0x30, 0x15)                       # BULLET_ICON
        if worm:
            struct.pack_into(">HH", row, 0x36, 0, 0)
        return bytes(row)
    rows = soul(tx["worm"], 100, None, 8, True) + soul(tx["cerberus"], 40, 0x20, 24) + soul(tx["bomber"], 90, 0x08, 12)
    dsouls = b"SOUL" + struct.pack(">III", 1, 3, 116) + bytes(4) + rows
    s_first = struct.unpack_from(">I", spells, 12)[0]
    row = bytearray(spells[20 + 58 * (25 - s_first):20 + 58 * (25 - s_first + 1)])   # R. Deathscythe
    struct.pack_into(">II", row, 0x00, tx["spell"], tx["spell"])
    struct.pack_into(">H", row, 0x0C, 0x20)
    struct.pack_into(">hh", row, 0x1C, 8, 40)
    struct.pack_into(">H", row, 0x24, 24)
    return dsouls, b"LERN" + struct.pack(">III", 1, 1, 26) + bytes(4) + bytes(row)


def real(tmp):
    """The compiled build (version 3, cotm_enemies(scripted=False): retired since cotmkit.SCRIPTED, kept for
    comparisons and old saves) built into tmp, and its kit package made as the loader makes it."""
    need =[p for p in (EXE, COTM_ZIP) if not os.path.isfile(p)]
    if need:
        print("(not here: %s: the real-file checks were skipped)" % need[0])
        return
    import make_hodmods as mh
    m3, f3 = mh.cotm_enemies(EXE, gamefiles.USER, COTM_ZIP, scripted=False)
    built = os.path.join(tmp, "cotm-compiled.hodmod")
    with open(built, "wb") as f:
        f.write(hodmod.build_patch(mh.stamp_uuids(m3), f3))
    gd = hodmod.exe_game_data(EXE)
    g = hodmod.Patch(built)
    m = g.m
    check(g.id == cotmkit.MOD_ID and m["online"] == "safe" and set(m["needs"]) == {"packages", "resources", "cotm-convert"}
          and not m["overlays"] and not m["features"] and not m["character"],
          "the manifest: a package mod, online safe, needs %s" % ", ".join(m["needs"]))
    check(set(zipfile.ZipFile(built).namelist()) == {"hodmod.json"}, "it carries no file (no game, ROM or native code)")
    raw = json.loads(zipfile.ZipFile(built).read("hodmod.json"))
    check(raw.get("items") == cotmkit.ITEMS, "its items list (the editor's chest pickers)")
    owners = items.mod_item_owners(MODS, kits=os.path.join(tmp, "nokits"))   # (the shipped, scripted mod's)
    check(all(owners.get(i) == cotmkit.MOD_ID for i in (0x60074, 0x60075, 0x60076, 0x8001A)),
          "mod_item_owners (from the manifest alone): a level whose chests give them needs cotm-enemies")
    spec = m["packages"][0]
    want = {"data/item/soulset_dlc10.dat": "table-row", "data/item/learningset_dlc10.dat": "table-row",
            "data/enemy/DLL_PWorm/": "cotm-worm-art", "data/enemy/DLL_Cerbs/": "cotm-cerberus-art",
            "data/enemy/DLL_SBomb/": "cotm-bomber-art", "dll/shot/": "cotm-kit-modules",
            **{"data/text/textres10_%s.txrc" % lang: "text-bank" for lang in cotmkit.LANGS}}
    check(len(m["packages"]) == 1 and spec["id"] == cotmkit.PACKAGE_ID and spec["built_package"] == 10 and
          {k: v["kind"] for k, v in spec["make"].items()} == want and spec["shot_modules"] == ["dll/shot/"] and
          modpackage.carries_modules(m["packages"]), "one kit package (built as 10): tables, text, art, shot modules")

    res = resources.Resources(os.path.join(tmp, "loader", "hodmods"), g.id, m["resources"])
    t0 = time.time()
    check(res.extract("cotm", COTM_ZIP)["ready"], "the ROM taken into a temp loader folder (%.1f s)" % (time.time() - t0))
    stack = hodmod.Stack(gd, None, CONTENT)

    def read(rel):
        b = stack.original(rel)
        if b is None:
            raise OSError("the game's %s is missing" % rel)
        return b
    r = hodmod.check(g, EXE, gd, None, None, CONTENT, stack, res.reader())
    check(r["status"] in ("compatible", "potential"), "hodmod.check on the dev game: %s (%s)" % (r["status"], r["reason"]))

    # ---- the kit package at a loader-chosen number
    t0 = time.time()
    files = modpackage.assemble(spec, g.files, res, PKG, read, mod_id=g.id)
    print("     package assembled at %d: %d files in %.1f s" % (PKG, len(files), time.time() - t0))
    check("000info/package%02d.dat" % PKG in files and "data/item/soulset_dlc%02d.dat" % PKG in files and
          "data/text/textres%02d_ja.txrc" % PKG in files and not any("10" in r.rsplit("/", 1)[-1] for r in files
                                                                      if r.startswith("data/item/")),
          "names renumbered from 10 to %d" % PKG)
    souls = files["data/item/soulset_dlc%02d.dat" % PKG]
    magic, ver, count, first = struct.unpack_from(">4sIII", souls)
    row = lambda k, o, f=">H": struct.unpack_from(f, souls, 16 + 60 * k + o)[0]  # noqa: E731
    check((magic, ver, count, first, len(souls)) == (b"SOUL", 1, 3, 116, 16 + 180 + 4) and
          [row(k, 0x04, ">I") for k in range(3)] == [0, 1, 3] and [row(k, 0x0C, ">I") for k in range(3)] == [1, 1, 1] and
          [(row(k, 0x10), row(k, 0x12)) for k in range(3)] == [(1, 26)] * 3 and
          [row(k, 0x14) for k in range(3)] == [100, 40, 90] and [row(k, 0x16) for k in range(1, 3)] == [0x20, 0x08] and
          [row(k, 0x2E) for k in range(3)] == [8, 24, 12] and [row(k, 0x34) for k in range(3)] == [0x15] * 3 and
          [row(k, 0, ">I") for k in range(3)] == [0, 3, 3],
          "soul rows 116-118: text 0/1/3, Soma, bullet souls of DLC shot modules, power 100/40/90, lightning/fire, MP "
          "8/24/12, icon 0x15 (Dana's values)")
    learn = files["data/item/learningset_dlc%02d.dat" % PKG]
    lr = lambda o, f=">H": struct.unpack_from(f, learn, 16 + o)[0]  # noqa: E731
    check(struct.unpack_from(">4sIII", learn) == (b"LERN", 1, 1, 26) and len(learn) == 16 + 58 + 4 and
          (lr(0x04, ">I"), lr(0x10), lr(0x20), lr(0x22), lr(0x28), lr(0x2E, ">I")) == (2, 0x20, 8, 40, 24, 0x40),
          "learningset row 26: the Lightning Orb, Charlotte's, lightning, power 8-40, MP 24 (Dana's)")
    check(struct.unpack_from(">I", souls, len(souls) - 4)[0] == 3 and struct.unpack_from(">I", learn, len(learn) - 4)[0] == 2,
          "the tables' last words, the last rows' rarity: soul 118 3, spell 26 2 (Dana's)")
    dsouls, dlearn = dana_tables(read("dlc:04/data/item/soulset_dlc04.dat"), read("dlc:04/data/item/learningset_dlc04.dat"))
    check(souls == dsouls and learn == dlearn,
          "soulset and learningset = Dana's poison_worm_soul / cerberus_soul / skeleton_bomber_soul tables (with the "
          "port's text numbers), byte for byte")
    for lang in cotmkit.LANGS:
        groups = txrc.read(files["data/text/textres%02d_%s.txrc" % (PKG, lang)])[1][0]
        check(len(groups) == 17 and [list(x) for x in zip(groups[13], groups[14])] == [list(t) for t in cotmkit.texts(lang)],
              "text %s: %s" % (lang, ", ".join(groups[13])))
    clones = mc.clone_all(mc.content_reader(CONTENT))
    for name in mc.KIT:
        check(files.get("dll/shot/%s.dll" % name) == clones[name][0], "dll/shot/%s.dll is moduleclone's (%s)" % (
            name, mc.MODULES[name]["what"]))
    rom = res.reader().read("raw/cotm/rom.gba")
    fc = lambda rel: read("dlc:04/data/" + rel)  # noqa: E731
    lg = lambda rel: read("dlc:02/data/" + rel)  # noqa: E731
    worm = ea.build(rom, fc, stem="PWorm", shot_stem="PWrmw")["sprites"]
    cerb = ca.build(rom, lg, stem="Cerbs", shot_name="Cerbss")["sprites"]
    bomb = ba.build(rom, fc, lg, stem="SBomb", shot_stem="SBombs")["sprites"]
    soul = ea.soul_sprite(rom, fc, stem="PWrms")["p_PWrmss.opd"]
    want_pkg = {"data/enemy/DLL_PWorm/" + n: worm[n] for n in ("p_PWormw.opd", "f_PWrmw.csr", "c_PWrmw.col")}
    want_pkg.update({"data/enemy/DLL_PWorm/p_PWorms.opd": soul, "data/enemy/DLL_PWorm/f_PWrms.csr": worm["f_PWorm.csr"],
                     "data/enemy/DLL_PWorm/c_PWrms.col": worm["c_PWorm.col"]})
    want_pkg.update({"data/enemy/DLL_Cerbs/" + n: b for n, b in cerb.items() if n.startswith(("p_Cerbss", "c_Cerbss",
                                                                                                "f_Cerbss"))})
    want_pkg.update({"data/enemy/DLL_SBomb/" + n: b for n, b in bomb.items() if n.startswith(("p_SBombs", "c_SBombs",
                                                                                                "f_SBombs"))})
    have_pkg = {r: b for r, b in files.items() if r.startswith("data/enemy/")}
    check(have_pkg == want_pkg, "the kit package's sprites are the converters' (%d files: the shots', souls' and the "
          "spell's; the worm soul on its own copies of the body's page and palette)" % len(want_pkg))
    lower = {r.lower() for r in files}
    for name in mc.KIT:
        miss = [p for p in kit_paths(name) if p.lower() not in lower]
        check(not miss, "%s draws %s: in the package" % (name, ", ".join(kit_paths(name))) + (
            " (MISSING %s)" % miss if miss else ""))
    check(all(r.lower() not in lower for name in mc.KIT for o, r in mc.MODULES[name]["renames"] if o == mc.FC_COMMON),
          "the FCcommon redirects (p_PWormc / p_Cerbsc / p_SBombc.opd) stay missing paths, as moduleclone means them")
    sp = ss_opd_refs(files["data/enemy/DLL_Cerbs/p_Cerbss.opd"])
    check(all(("data/enemy/DLL_Cerbs/" + n).lower() in lower for n in sp), "p_Cerbss.opd's pages and palette are "
          "beside it: %s" % ", ".join(sp))

    # ---- the enemy kit into a temp store
    store = os.path.join(tmp, "kits")
    saved = ce.MOD_ENEMY_STORE
    ce.MOD_ENEMY_STORE = store
    try:
        t0 = time.time()
        written = cotmkit.build_kit(res, read, m["version"])
        check(len(written) > 30, "the enemy kit written in %.1f s (%d files)" % (time.time() - t0, len(written)))
        check(cotmkit.build_kit(res, read, m["version"]) == [], "made again: nothing changes")
        banks, _ = au.voice_banks(rom)
        mods = mc.clone_all(mc.content_reader(CONTENT), names=mc.ENEMIES, scripted=cotmkit.SCRIPTED)   # (as resrecipes)
        art = {"DLL_PWorm": (worm, ea, "PWorm"), "DLL_Cerbs": (cerb, ca, "Cerbs"), "DLL_SBomb": (bomb, ba, "SBomb")}
        for name in mc.ENEMIES:
            d = ce.mod_kit_dir(cotmkit.MOD_ID, name)
            k = json.load(open(os.path.join(d, ce.KIT_FILE), encoding="utf-8"))
            e = cotmkit.ENEMIES[name]
            check(k == {"format": 1, "mod": cotmkit.MOD_ID, "name": name, "title": e["title"], "desc": e["desc"],
                        "boss": e["boss"], "template": e["template"], "image_base": "0x%08X" % mc.MODULES[name]["slot"],
                        "stats": e["stats"], "sprites": [name], "portrait": "portrait.png", "mod_version": m["version"],
                        "kit_shots": e["kit_shots"], **({"voice": e["voice"]} if e["voice"] else {})},
                  "%s/enemy.json follows the contract (%s, slot 0x%08X)" % (name, e["title"], mc.MODULES[name]["slot"]))
            kit = ce.read_mod_enemy("mod:%s/%s" % (cotmkit.MOD_ID, name), need_module=False,
                                    builtin_dir=MODS)
            sprites, conv, stem = art[name]
            body = {n: b for n, b in sprites.items() if n.split(".")[0] in ("p_" + stem, "c_" + stem) or
                    n.startswith("f_%s" % stem) and not n.startswith("f_%ss" % stem) and not n.startswith("f_PWrm")}
            have = {n: open(os.path.join(kit["sprites"][name], n), "rb").read() for n in os.listdir(kit["sprites"][name])}
            check(have == body, "%s: sprites/%s/ is the converter's body sprite (%d files)" % (name, name, len(body)))
            check(open(kit["module"], "rb").read() == mods[name][0] and enemyproxy._xex_base(kit["module"]) ==
                  mc.MODULES[name]["slot"], "%s: module/%s.dll is moduleclone's, at its slot" % (name, name))
            check(ce._portrait(None, None, kit["portrait"]) == conv.compendium_picture(rom),
                  "%s: portrait.png installs as the very .dds compendium_picture makes" % name)
            if e["voice"]:
                want_v = {n: b for n, b in banks.items() if e["voice"] in n}
                have_v = {os.path.basename(p): open(p, "rb").read() for p in kit["voice_files"]}
                check(have_v == want_v and len(have_v) == 4, "%s: its voice banks (%s)" % (name, ", ".join(sorted(have_v))))
        listed = ce.mod_enemies(CONTENT, builtin_dir=MODS)
        check([x["name"] for x in listed] == sorted(mc.ENEMIES) and all(not x["ready"] and "host library" in x["why"]
                                                                          for x in listed) and
              [x["boss"] for x in listed] == [True, False, False] and all(x["picture"] for x in listed),
              "mod_enemies: the three listed, Cerberus the boss, not ready until their host libraries are built (%s)"
              % listed[0]["why"][:60])
        got = items.mod_items({cotmkit.MOD_ID: {"title": "CotM", "on": False, "path": ""}}, kits=store)
        check(sorted((i["type"], i["index"], i["name"]) for i in got) ==
              [(6, 116, "Poison Worm"), (6, 117, "Cerberus"), (6, 118, "Skeleton Bomber"), (8, 26, "Lightning Orb")],
              "items.json on this PC: the chest pickers list the souls and the spell by name")
    finally:
        ce.MOD_ENEMY_STORE = saved


def ss_opd_refs(opd):
    """The page and palette file names a sprite file names."""
    from hodlib import sotn_sprites as ss
    doc = ss.OpdDoc(opd)
    pages = [t[1:1 + t[0]].decode("ascii") for t in doc.textures]
    return pages + [doc.palette]


def scripted_build(tmp):
    """The scripted build (cotmkit.SCRIPTED, the default since 2026-12-01) is the committed .hodmod; it parses as the
    loader reads it, its kit is plain (no compiled code), its items sit at the pinned
    indexes, and every module-clone recipe makes moduleclone.clone_all(scripted=True)'s bytes. Nothing is written into
    the checkout (the scripted .hodmod goes to tmp)."""
    print("-- the scripted build (cotmkit.SCRIPTED, shipped)")
    need = [p for p in (EXE, BUILT, COTM_ZIP) if not os.path.isfile(p)]
    if need:
        print("skip (no %s)" % ", ".join(need))
        return
    import make_hodmods as mh
    check(cotmkit.SCRIPTED is True and mh._cotm_scripted() is True, "cotmkit.SCRIPTED is on: CotM ships scripted")
    m1, f1 = mh.cotm_enemies(EXE, gamefiles.USER, COTM_ZIP, scripted=True)
    with zipfile.ZipFile(BUILT) as z:
        # (made_with.version is the tools' version at build time: the committed copy is the old reference build
        # (Dana's mods no longer ship, 72559a4), so only that stamp may differ; every other byte must match)
        fresh = json.loads(json.dumps(mh.stamp_uuids(m1)))
        old = json.loads(z.read("hodmod.json").decode("utf-8"))
        check(isinstance(old.get("made_with"), dict) and set(old["made_with"]) == set(fresh["made_with"]) and
              old["made_with"]["tool"] == fresh["made_with"]["tool"], "the committed manifest's made_with stamp: "
              "the same keys and tool (version %s, this build %s)" % (old.get("made_with", {}).get("version"),
                                                                     fresh["made_with"]["version"]))
        text = z.read("hodmod.json").decode("utf-8")
        old_text = json.dumps(old, indent=1)
        old["made_with"]["version"] = fresh["made_with"]["version"]   # (that one field, in the parsed copy)
        # (and the label Dana is named by: the committed copy is from before 2026-12-26)
        old = json.loads(re.sub(r"\(Discord: [^)]*\)", "(GitHub: DanaCrysalis)", json.dumps(old)))
        check(sorted(z.namelist()) == sorted(["hodmod.json"] + list(f1)) and text == old_text and
              json.dumps(mh.stamp_uuids(m1), indent=1) == json.dumps(old, indent=1) and
              all(z.read(n) == b for n, b in f1.items()),
              "the committed cotm-enemies.hodmod is the scripted build (manifest and scripts)")
    out = os.path.join(tmp, "cotm-scripted.hodmod")
    with open(out, "wb") as f:
        f.write(hodmod.build_patch(mh.stamp_uuids(m1), f1))
    p = hodmod.Patch(out)
    check(p.m["version"] == 4 and {"behaviour", "item-slots"} <= set(p.m["needs"]) and
          sorted((it["kind"], it["tested_index"]) for it in p.m["item_slots"]) ==
          [("soul", 116), ("soul", 117), ("soul", 118), ("spell", 26)],
          "scripted: version 4, needs behaviour and item-slots, the souls and the Lightning Orb at 116-118 / 26")
    spec = cotmkit.spec_of(p.m, builtin=True)
    check(not spec.native and all(cotmkit.extra(n, spec) is None for n in list(spec.enemies) + list(spec.shots)),
          "scripted: the kit is plain clones (no compiled module code for any of its ten modules)")
    check(all(e["own_fields"] > 0 and not e["translated"] for e in p.m["behaviour"]["enemies"] if not e["shot"]),
          "scripted: the enemies' options are their own field lines (spec v0.30)")
    make = p.m["packages"][0]["make"]
    check(not {r["kind"] for r in make.values()} & {"table-row", "text-bank", "cotm-kit-modules"} and
          sorted(k for k, r in make.items() if r["kind"] == "module-clone") == sorted("dll/shot/%s.dll" % n
                                                                                   for n in mc.KIT),
          "scripted package: no tables, text or compiled kit modules; the seven shot modules as module-clone")
    read = mh.glyph_reader(EXE, gamefiles.USER)[0]
    clones = [(k, pp) for k, pp in spec.recipes if k == "module-clone"] + [
        ("module-clone", r["params"]) for r in make.values() if r["kind"] == "module-clone"]
    ref = mc.clone_all(read, scripted=True)
    check(len(clones) == 10 and all(resrecipes.run(k, pp, None, read)[pp["name"] + ".dll"] == ref[pp["name"]][0]
                                    for k, pp in clones),
          "each of the ten module-clone recipes makes clone_all(scripted=True)'s module (Cerberus without s103)")


def main():
    tmp = tempfile.mkdtemp(prefix="cotm_mod_")
    try:
        names_agree()
        proxy_marks(tmp)
        slot_checks(tmp)
        status_checks(tmp)
        pending_checks(tmp)
        kit_loop_guard(tmp)
        real(tmp)
        scripted_build(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print()
    print("%d failed" % len(FAILS) if FAILS else "all passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
