"""The Level Editor side of the Catacombs port (docs/research/CATACOMBS_PORT.md section 9, L1, L2, L3, L5, L7) outside
the game: a .hodchapter's level (format 7, share pack v5, own wall pictures) opens through Share import and its
package/ files are not used; chapters name the game mods their enemies come from (needs_hodmods, format 9) and the
Mod Loader's Start refuses while one is off; chests list a game mod's items by name while it is installed. Works in
scratch folders (nothing is installed, the game is never started). The page parts (palette, boss check, snap to
ceiling, replace on both difficulties) are in tools/editor/static/tests/catacombs.js.
  .venv/Scripts/python.exe -I tools/hodlib/test_catacombs_editor.py"""
import base64
import io
import json
import os
import shutil
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from PIL import Image  # noqa: E402

from hodlib import build_package, chapterpack, items, sharepack, version  # noqa: E402
from hodlib import gamelinks  # noqa: E402

gamelinks.carry_all()   # (nothing linked: the pack's format then says what this test is about; links: test_gamelinks.py)

out = []


def ok(what, cond, detail=""):
    out.append((what, bool(cond), detail))


def png(w=32, h=48, colour=(200, 40, 40, 255)):
    buf = io.BytesIO()
    Image.new("RGBA", (w, h), colour).save(buf, "PNG")
    return buf.getvalue()


def wall(x, y, picture):   # (an eraseWall using the level's own picture: word 0 = -1)
    return {"name": "eraseWall", "x": x, "y": y, "flags": 0, "params": "ffffffff%08x00000000" % picture}


def format7_level():
    """A small level as 0.3.1-ALPHA's editor saved one (format 7): its own hidden-wall picture, a chest, enemies on both
    difficulties."""
    w, h = 32, 16
    hit = bytearray()
    for y in range(h):
        for x in range(w):
            code = 0x03 if y >= h - 2 else 0
            hit += bytes((code, 1))   # (room 1 in the high byte, little-endian u16)
    chest = {"name": "treasureBox", "x": 100, "y": 200, "flags": 0,
             "params": "00000004000000000000000000000000" + "00060075000009c4"}   # (style 4, soul 117 at 2500)
    mode = lambda: {"players": [[100 << 1, 220]], "enemies": [{"name": "YA_SK7", "x": 300 << 1, "y": 220, "flags": 0,
                                                               "params": "0000000000000000"}],
                    "spawners": [], "gimmicks": [wall(160, 160, 0), dict(chest)]}
    return {"name": "zz Catacombs format7", "id": "deadbeef", "format": 7, "width": w, "height": h, "tilesets": [],
            "hit": base64.b64encode(bytes(hit)).decode(), "normal": mode(), "hard": mode(),
            "own_walls": {"ewall": [{"image": "zz_cata_wall.png", "cells": {"0,0": 1}}], "bwall": []},
            "bgm": "BGM_1_1", "bgm_boss": "", "far": "stage00_00", "far_image": ""}


def share_pack(project, pictures):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest.json", json.dumps({"format": "hodlevel", "version": sharepack.pack_version_of(project),
                                                "project": project["name"],
                                                "made_with": {"tool": "HoD Level Editor", "version": "0.3.1-ALPHA",
                                                              "level_format": 7}}))
        z.writestr("project.json", json.dumps(project))
        for n, b in pictures.items():
            z.writestr("assets/" + n, b)
    return buf.getvalue()


def chapter(level_zip, with_editor=True):
    """A .hodchapter as 0.3.1-ALPHA exported one: manifest (format 7), package/ game files, header, editor copy."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest.json", json.dumps({"format": 7, "title": "Catacombs", "package": 31, "stage": "stage31_00",
                                                "map": "map31_00", "music": [], "needs_hodmods": []}))
        z.writestr("package/000info/package31.dat", b"\0" * 16)
        z.writestr("package/data/stage/stage31_00_set.dat", b"NOT A REAL SET FILE")
        z.writestr("package/data/gimmick/ewall/ewall31_00.dds", b"DDS dummy")
        z.writestr("package.header", b"\0" * chapterpack.HEADER_SIZE)
        if with_editor:
            z.writestr(sharepack.CHAPTER_EDITOR_PART, level_zip)
    return buf.getvalue()


scratch = tempfile.mkdtemp(prefix="cata_editor_")
saved = (sharepack.PROJECTS, sharepack.ASSETS, sharepack.MUSIC)
try:
    # ---------------------------------------------------------------- L1: a .hodchapter's level through Share import
    sharepack.PROJECTS = os.path.join(scratch, "projects")
    sharepack.ASSETS = os.path.join(sharepack.PROJECTS, "assets")
    sharepack.MUSIC = os.path.join(sharepack.PROJECTS, "music")
    lvl = format7_level()
    ok("the test level is format 7 and share pack v5 (own wall pictures)",
       sharepack._level_format(lvl) == 7 and sharepack.pack_version_of(lvl) == 5 <= version.SHARE_PACK_VERSION,
       (sharepack._level_format(lvl), sharepack.pack_version_of(lvl)))
    wall_png = png()
    data = chapter(share_pack(lvl, {"zz_cata_wall.png": wall_png}))
    ok("chapter_level finds the editor copy inside", sharepack.chapter_level(data) is not None)
    res = sharepack.import_any(data)
    name = res["project"]
    p = json.load(open(os.path.join(sharepack.PROJECTS, name + ".json"), encoding="utf-8"))
    ok("imports as a project", name == "zz Catacombs format7" and p["id"] != "deadbeef", (name, p.get("id")))
    ok("says the package/ files were not used", res["notes"] == [sharepack.CHAPTER_NOTE] and "package/" in res["notes"][0], res["notes"])
    ok("own_walls survive with their picture", p["own_walls"]["ewall"][0]["image"] == "zz_cata_wall.png" and
       p["own_walls"]["ewall"][0]["cells"] == {"0,0": 1} and
       open(os.path.join(sharepack.ASSETS, "zz_cata_wall.png"), "rb").read() == wall_png, p.get("own_walls"))
    ok("the wall using it, the chest and the enemies survive on both difficulties",
       all(p[m]["gimmicks"][0]["params"].startswith("ffffffff") and p[m]["gimmicks"][1]["params"].endswith("00060075000009c4")
           and p[m]["enemies"][0]["name"] == "YA_SK7" for m in ("normal", "hard")))
    ok("still format 7 (nothing raised or lost)", p["format"] == 7 and sharepack._level_format(p) == 7)
    written = sorted(os.path.relpath(os.path.join(r, f), scratch).replace(os.sep, "/") for r, _, fs in os.walk(scratch) for f in fs)
    ok("nothing of package/ was written (only the level and its picture)",
       written == sorted(["projects/%s.json" % name, "projects/assets/zz_cata_wall.png"]), written)
    res2 = sharepack.import_any(share_pack(lvl, {"zz_cata_wall.png": wall_png}))
    ok("a plain share pack: no note, a new name beside the first", res2["notes"] == [] and res2["project"] != name, res2)
    ok("the same picture is reused, not copied again",
       not os.path.exists(os.path.join(sharepack.ASSETS, "zz_cata_wall_2.png")))
    # ---- B-le-open-cuts-level: more own pictures than the older game's 32 come through whole; the build names the limit
    from unittest import mock
    from hodlib import ownwalls, toolcaps
    many = format7_level()
    many["own_walls"] = {"ewall": [{"image": "zz_cata_wall.png"}] * 90, "bwall": [{"image": "zz_cata_wall.png"}] * 40}
    many["normal"]["gimmicks"].append(wall(200, 160, 60))
    with mock.patch.object(toolcaps, "tool_exe", lambda: None):   # (the older game's numbers)
        r90 = sharepack.import_any(share_pack(many, {"zz_cata_wall.png": wall_png}))
        p90 = json.load(open(os.path.join(sharepack.PROJECTS, r90["project"] + ".json"), encoding="utf-8"))
        ok("a share pack's own pictures are never cut (90 and 40)", [len(p90["own_walls"][k]) for k in ("ewall", "bwall")] == [90, 40] and
           all(e.get("image") for e in p90["own_walls"]["ewall"]), [len(v) for v in p90["own_walls"].values()])
        ok("pictures() gives them all (a share pack carries their files)", len(ownwalls.pictures(p90)["ewall"]) == 90)
        try:
            ownwalls.build(os.path.join(scratch, "pk"), 99, {"normal": {"gimmicks": [wall(0, 0, 60)]}}, p90, sharepack.ASSETS)
            why = ""
        except ownwalls.OwnWallError as e:
            why = str(e)
        ok("building a wall past the limit is refused with the limit", "own picture 60: at most 32 own pictures" in why, why)
    with mock.patch.object(toolcaps, "is_fork", lambda exe: True):
        ok("an OpenHoD build takes it", ownwalls.build(os.path.join(scratch, "pk"), 99, {"normal": {"gimmicks": [wall(0, 0, 60)]}}, p90, sharepack.ASSETS) == 1)
    try:
        sharepack.import_any(chapter(b"", with_editor=False))
        ok("a .hodchapter without an editor copy is refused", False)
    except ValueError as e:
        ok("a .hodchapter without an editor copy is refused", "no editor copy" in str(e), str(e))
    ok("not a zip: import_pack's own words", sharepack.chapter_level(b"plain bytes") is None)

    # ---------------------------------------------------------------- L7: chapters name the game mods they need
    ok("needable: Extended collision by its own title", chapterpack.needable("collision-shapes") == chapterpack.NEEDABLE_HODMODS["collision-shapes"])
    ok("needable: another built-in mod by the loader's title", chapterpack.needable("cotm-enemies", {"cotm-enemies": "CotM enemies"}) == "CotM enemies")
    ok("needable: a mod the loader does not have", chapterpack.needable("zz-nope", {"cotm-enemies": "x"}) is None)
    ok("mod_of_base", chapterpack.mod_of_base("mod:cotm-enemies/DLL_PWorm") == "cotm-enemies" and chapterpack.mod_of_base("DLL_FCbat") is None
       and chapterpack.mod_of_base("own") is None and chapterpack.mod_of_base(None) is None)
    ok("format 9 is known (the enemy side's number too)", 9 == chapterpack.FORMAT_MOD_ENEMIES in chapterpack.FORMATS and
       getattr(__import__("hodlib.customenemies").customenemies, "FORMAT_MOD_ENEMIES", 9) == 9)

    suite = os.path.join(ROOT, "projects", "suite_ch1.json")
    worm = {"id": "worm1", "base": "mod:cotm-enemies/DLL_PWorm", "name": "Poison Worm"}
    plain = {"name": "zz", "custom_enemies": [worm], "normal": {"enemies": [], "gimmicks": []}, "hard": {}}
    ok("not placed: no need", build_package.needed_game_mods(plain) == [])
    placed = dict(plain, hard={"enemies": [{"name": "@worm1", "x": 0, "y": 0}]})
    ok("a placed mod enemy (Hard only): its mod is needed", build_package.needed_game_mods(placed) == ["cotm-enemies"],
       build_package.needed_game_mods(placed))
    if os.path.exists(suite):
        lv = json.load(open(suite, encoding="utf-8"))
        lv.update(package=31, chapter=31, stage="stage31_99", name="zz_cata_test", id="zzcata")
        r = build_package.build(lv, install=False, out_dir=os.path.join(scratch, "b"))
        hdr = os.path.join(r["path"], r["content_id"] + ".header")
        man = {"title": "zz", "titles": {}, "author": "", "preferred_chapter": 14, "package": 31, "stage": r["stage"],
               "map": r["stage"].replace("stage", "map", 1), "music": [], "editor_id": "zzcata", "music_packs": [],
               "made_with": version.made_with(version.EDITOR, level_format=7)}
        for what, needs, fmt in (("collision-shapes only: format 8", ["collision-shapes"], 8),
                                 ("another built-in mod: format 9", ["cotm-enemies"], 9),
                                 ("no need: the level's own format", [], None)):
            pk = os.path.join(scratch, "n.hodchapter")
            chapterpack.export_package(r["path"], hdr, pk, dict(man, needs_hodmods=needs))
            info = chapterpack.read_manifest(pk)
            ok("export_package: " + what, info["needs_hodmods"] == needs and (fmt is None and info["format"] < 8 or info["format"] == fmt),
               (info["format"], info["needs_hodmods"]))
        lv["custom_enemies"] = [{"id": "w1", "base": "mod:cotm-enemies/DLL_PWorm", "name": ""}]
        lv["normal"]["enemies"].append({"name": "@w1", "x": 600, "y": 300, "flags": 0, "params": "0000000000000000"})
        r = build_package.build(lv, install=False, out_dir=os.path.join(scratch, "c"))
        ok("a level placing a mod enemy builds with the mod as a need", r.get("needs_hodmods") == ["cotm-enemies"], r.get("needs_hodmods"))
        pk = os.path.join(scratch, "m.hodchapter")
        chapterpack.export_package(r["path"], os.path.join(r["path"], r["content_id"] + ".header"), pk, dict(man, needs_hodmods=[]))
        info = chapterpack.read_manifest(pk)
        ok("its .hodchapter is format 9 and names the mod (from the recipe, even when the manifest left it out)",
           info["format"] == 9 and info["needs_hodmods"] == ["cotm-enemies"], (info["format"], info["needs_hodmods"]))
    else:
        ok("projects/suite_ch1.json is here (made by tests/testlevel.js)", False)

    from modloader import modloader as ml  # noqa: E402
    pk = lambda title, needs, kind="mod": {"kind": kind, "name": title, "title": title, "mod": {"needs_hodmods": needs}}
    pkgs = [pk("Catacombs", ["cotm-enemies"]), pk("Blocks", ["collision-shapes"]), pk("Future", ["zz-future"]),
            pk("Official", ["cotm-enemies"], "official")]
    builtin = {"cotm-enemies": "CotM enemies", "collision-shapes": "Extended collision"}
    need, wanted = ml.chapter_needs(pkgs, {}, set(), builtin)
    ok("Start: a needed built-in mod that is off is unmet", need.get("cotm-enemies") == ["Catacombs"] and "Official" not in sum(need.values(), []), need)
    ok("Start: the collision feature off is unmet too", need.get("collision-shapes") == ["Blocks"], need)
    ok("Start: every need is wanted", wanted == {"cotm-enemies", "collision-shapes", "zz-future"}, wanted)
    text = ml.needs_text(need, builtin)
    ok("Start's words: turn CotM enemies on; update the tools for an unknown one",
       "Catacombs needs the game mod CotM enemies: turn it on in Game mods" in text and
       "Future needs a game mod this Mod Loader does not have (zz-future)" in text, text)
    need, _ = ml.chapter_needs(pkgs, {"collision-shapes": "HOD_COLLSHAPES"}, {"cotm-enemies"}, builtin)
    ok("Start: met once the mod is on (and the feature runs)", set(need) == {"zz-future"}, need)
    need, _ = ml.chapter_needs(pkgs[:1], {}, {"cotm-enemies"}, {})
    ok("Start: on, but not one of the tools' own mods: unmet", need == {"cotm-enemies": ["Catacombs"]}, need)

    # ---------------------------------------------------------------- L2: the editor server lists a mod's enemies
    from hodlib import customenemies  # noqa: E402
    sys.path.insert(0, os.path.join(TOOLS, "editor"))
    import server  # noqa: E402
    bdir, store = os.path.join(scratch, "builtin"), os.path.join(scratch, "store")
    os.makedirs(bdir)
    open(os.path.join(bdir, "cotm-enemies.hodmod"), "wb").close()
    kit = os.path.join(store, "cotm-enemies", "DLL_Cerbs")
    os.makedirs(os.path.join(kit, "sprites", "DLL_Cerbs"))
    open(os.path.join(kit, "portrait.png"), "wb").write(png(384, 272))
    json.dump({"format": 1, "mod": "cotm-enemies", "name": "DLL_Cerbs", "title": "Cerberus", "desc": "Hound", "boss": True,
               "template": "DLL_Region", "image_base": "0x87800000", "stats": {"hp": 1200}, "sprites": ["DLL_Cerbs"],
               "portrait": "portrait.png"}, open(os.path.join(kit, "enemy.json"), "w"))
    saved_ce = (customenemies.BUILTIN_MODS_DIR, customenemies.MOD_ENEMY_STORE)
    customenemies.BUILTIN_MODS_DIR, customenemies.MOD_ENEMY_STORE = bdir, store
    try:
        bases = server.mod_enemy_bases()
        b = bases[0] if bases else {}
        ok("the editor's bases list the mod's enemy (kit made, module not yet: placeable, not ready)",
           len(bases) == 1 and b["name"] == "mod:cotm-enemies/DLL_Cerbs" and b["title"] == "Cerberus" and b["boss"] and b["installed"]
           and not b["ready"] and b["why"] and b["picture"] is True and b["modenemy"] and b["values"].get("hp") == 1200
           and b["dlc"].startswith("Game mod: "), b)
        ok("no local paths reach the page", not any(isinstance(v, str) and scratch in v for v in b.values()), b)
        ok("its picture is served from its kit", server.mod_enemy_picture("mod:cotm-enemies/DLL_Cerbs") == os.path.join(kit, "portrait.png")
           and server.mod_enemy_picture("mod:cotm-enemies/DLL_Nope") is None and server.mod_enemy_picture("../x") is None)

        # L3 in the build: one game mod boss per difficulty and session (build_package.mod_boss_problem)
        CB = "mod:cotm-enemies/DLL_Cerbs"
        two = {"custom_enemies": [{"id": "c1", "base": CB, "name": ""}, {"id": "c2", "base": CB, "name": "Big dog"}],
               "normal": {"enemies": [{"name": "@c1", "y": 900}, {"name": "@c2", "y": 900}]},
               "hard": {"enemies": [{"name": "@c1", "y": 900}]}}
        why = build_package.mod_boss_problem(two)
        ok("build: two game mod bosses on one difficulty are refused", why.startswith("normal mode places 2 bosses from "
           "game mods (Big dog, Cerberus) for solo play"), why)
        two["normal"]["enemies"] = [{"name": "@c1", "y": 0x4000 | 900}, {"name": "@c2", "y": 0x8000 | 900}]
        ok("… one in solo, the other in co-op: fine", build_package.mod_boss_problem(two) == "")
        two["normal"]["enemies"] = [{"name": "@c1", "y": 900}]
        ok("… one per difficulty: fine", build_package.mod_boss_problem(two) == "")
        two["hard"]["enemies"] = [{"name": "@c1", "y": 900}, {"name": "@c1", "y": 0x8000 | 950}]
        ok("… the same boss twice in solo is two", "hard mode places 2" in build_package.mod_boss_problem(two))
        bad_y = dict(two, hard={"enemies": [{"name": "@c1", "y": "high"}]})
        why = build_package.mod_boss_problem(bad_y)
        ok("… a y that isn't a number (hand-edited): said plainly", "y that isn't a whole number ('high')" in why, why)
        lvl2 = format7_level()
        lvl2["custom_enemies"] = two["custom_enemies"]
        lvl2["normal"]["enemies"] += [{"name": "@c1", "x": 400, "y": 220, "flags": 0, "params": "00" * 8},
                                      {"name": "@c2", "x": 500, "y": 220, "flags": 0, "params": "00" * 8}]
        try:
            build_package.build(dict(lvl2, package=30, chapter=1, stage="stage30_00"), install=False,
                                out_dir=os.path.join(scratch, "nb"))
            ok("build() refuses them too", False)
        except ValueError as e:
            ok("build() refuses them too", "bosses from game mods" in str(e), str(e))
        except Exception as e:  # noqa: BLE001  (an earlier check of the minimal project: not this one)
            ok("build() refuses them too", "bosses from game mods" in str(e), "%s: %s" % (type(e).__name__, e))

        # Play: the level's game mods on first (server.game_mod_need_problem, the Mod Loader's own words)
        real_ml = server.mod_loader()

        class FakeHM:
            def __init__(self, on):
                self.mods = [{"id": "cotm-enemies", "title": "CotM enemies", "builtin": True, "enabled": on,
                              "status": "compatible", "check": {"plan": {"files": {}}}}]

            def list(self, cfg):
                return self.mods

            active = staticmethod(real_ml.HODMODS.active)

        class FakeML:
            cant_run, chapter_needs, needs_text, config = real_ml.cant_run, real_ml.chapter_needs, real_ml.needs_text, staticmethod(lambda: {})

        saved_mlf = server.mod_loader
        try:
            lvl = {"custom_enemies": [{"id": "c1", "base": CB, "name": ""}], "normal": {"enemies": [{"name": "@c1", "y": 900}]}}
            FakeML.HODMODS = FakeHM(False)
            server.mod_loader = lambda: FakeML
            why = server.game_mod_need_problem(lvl)
            ok("Play: the level's game mod off: refused, in the editor's words",
               why == "this level needs the game mod CotM enemies: turn it on in the Mod Loader's Game mods (it must also "
                      "work with this game), or take that mod's enemies and items out of the level", why)
            FakeML.HODMODS = FakeHM(True)
            ok("Play: on and fitting: fine", server.game_mod_need_problem(lvl) == "")
            FakeML.HODMODS.mods[0]["status"] = "incompatible"
            ok("Play: on but not fitting this game: refused", "needs the game mod CotM enemies" in
               server.game_mod_need_problem(lvl))
            ok("Play: Extended collision is not this check's (the proxy's build check is)",
               server.game_mod_need_problem({}, needs=["collision-shapes"]) == "")
            ok("Play: nothing needed: fine", server.game_mod_need_problem({"normal": {"enemies": []}}) == "")
        finally:
            server.mod_loader = saved_mlf
    finally:
        customenemies.BUILTIN_MODS_DIR, customenemies.MOD_ENEMY_STORE = saved_ce

    # ---------------------------------------------------------------- L5: a game mod's items by name
    mods_dir = os.path.join(scratch, "mods")
    kits = os.path.join(scratch, "kits")
    os.makedirs(mods_dir)

    def hodmod_file(mid, its):
        path = os.path.join(mods_dir, mid + ".hodmod")
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("hodmod.json", json.dumps({"format": "hodmod", "id": mid, "items": its}))
        return path
    cotm = hodmod_file("cotm-enemies", [{"type": 6, "index": 117, "name": {"en": "Cerberus Soul", "ja": "x"}},
                                        {"type": 8, "index": 26, "name": "Lightning Orb"},
                                        {"type": 99, "index": 1, "name": "bad type"}, {"type": 6, "index": -1}, "junk"])
    other = hodmod_file("zz-other", [{"type": 6, "index": 117, "name": "Clash"}, {"type": 6, "index": 200, "name": "Other soul"}])
    gm = {"cotm-enemies": {"title": "CotM enemies", "on": True, "path": cotm}, "zz-other": {"title": "Other", "on": False, "path": other}}
    got = items.mod_items(gm, have=[{"id": 6 << 16 | 5}], kits=kits)
    ok("installed (on): its soul and spell, by name, with the mod's title",
       [(i["id"], i["name"], i["kind"], i["mod_title"]) for i in got] ==
       [(6 << 16 | 117, "Cerberus Soul", "soul", "CotM enemies"), (8 << 16 | 26, "Lightning Orb", "spell", "CotM enemies")], got)
    ok("a mod that is off lists nothing (chests then say Unknown item)", not any(i["mod"] == "zz-other" for i in got))
    ok("off: nothing at all", items.mod_items(dict(gm, **{"cotm-enemies": dict(gm["cotm-enemies"], on=False)}), kits=kits) == [])
    ok("an id the game already has keeps the game's name", items.mod_items(gm, have=[{"id": 6 << 16 | 117}], kits=kits)[0]["id"] == 8 << 16 | 26)
    os.makedirs(os.path.join(kits, "zz-other"))
    json.dump({"items": [{"type": 6, "index": 201, "name": "Kit soul"}]}, open(os.path.join(kits, "zz-other", "items.json"), "w"))
    got = items.mod_items(gm, kits=kits)
    ok("a mod whose build's kit on this PC lists items counts as installed", any(i["name"] == "Kit soul" for i in got) and
       any(i["name"] == "Other soul" for i in got), [i["name"] for i in got])
    ok("ja names", items.mod_items(gm, kits=kits, lang="ja")[0]["name"] == "x")
    owners = items.mod_item_owners(mods_dir, kits)
    ok("owners: each mod's items; an id two mods claim belongs to neither",
       owners.get(8 << 16 | 26) == "cotm-enemies" and owners.get(6 << 16 | 200) == "zz-other" and (6 << 16 | 117) not in owners
       and owners.get(6 << 16 | 201) == "zz-other", owners)
    ok("gimmick_items: a chest's and a setItem's items",
       items.gimmick_items({"name": "treasureBox", "params": "00000004" + "0" * 24 + "00060075000009c4" + "000d0001000003e8"}) == [6 << 16 | 117, 13 << 16 | 1]
       and items.gimmick_items({"name": "+setItem", "params": "00000010000000200008001a"}) == [8 << 16 | 26]
       and items.gimmick_items({"name": "candle", "params": "00000001"}) == [] and items.gimmick_items({"name": "treasureBox", "params": "zz"}) == [])
    saved_items = (items.BUILTIN_MODS, items.MOD_KITS)
    items.BUILTIN_MODS, items.MOD_KITS = mods_dir, kits
    try:
        chest_lvl = {"normal": {"gimmicks": [{"name": "treasureBox", "params": "00000004" + "0" * 24 + "0008001a000009c4"}]}}
        ok("a chest giving a mod's spell: the level needs that mod", build_package.needed_game_mods(chest_lvl) == ["cotm-enemies"],
           build_package.needed_game_mods(chest_lvl))
        chest_lvl["normal"]["gimmicks"][0]["params"] = "00000004" + "0" * 24 + "00060075000009c4"
        ok("… not for an item two mods claim", build_package.needed_game_mods(chest_lvl) == [])
        wall_lvl = {"normal": {"gimmicks": [{"name": "candleRebirth", "params": "00000000" * 3 + "0008001a" + "000001f4"}]}}
        ok("a candleRebirth dropping a mod's spell: the level needs that mod",
           build_package.needed_game_mods(wall_lvl) == ["cotm-enemies"], build_package.needed_game_mods(wall_lvl))
        drop_lvl = {"custom_enemies": [{"id": "z1", "base": "DLL_FCbat", "name": "Bat", "soul": 0}, {"id": "z2", "base":
                    "DLL_FCbat", "name": "Bat 2", "rare": 8 << 16 | 26}],
                    "normal": {"enemies": [{"name": "@z2", "x": 10, "y": 10}]}}
        ok("a placed custom enemy dropping a mod's spell: the level needs that mod",
           build_package.needed_game_mods(drop_lvl) == ["cotm-enemies"], build_package.needed_game_mods(drop_lvl))
        drop_lvl["normal"]["enemies"] = [{"name": "@z1", "x": 10, "y": 10}]
        ok("… not when only another one is placed", build_package.needed_game_mods(drop_lvl) == [])
        ok("owners: an id the game or an official DLC has is nobody's",
           8 << 16 | 26 not in items.mod_item_owners(mods_dir, kits, have=[{"id": 8 << 16 | 26}]))
        saved_cat, saved_own = items.catalog, items.mod_item_owners
        try:
            drop_lvl["normal"]["enemies"] = [{"name": "@z2", "x": 10, "y": 10}]
            items.catalog = lambda *a, **k: [{"id": 8 << 16 | 26}]
            ok("build: a mod item the game's tables have is nobody's (catalog read after mod_item_owners)",
               build_package.needed_game_mods(drop_lvl) == [], build_package.needed_game_mods(drop_lvl))
            read = []
            items.catalog = lambda *a, **k: read.append(1) or []
            items.mod_item_owners = lambda *a, **k: {}
            build_package.needed_game_mods(drop_lvl)
            ok("build: no mod items at all: the game's tables are not read", read == [])
        finally:
            items.catalog, items.mod_item_owners = saved_cat, saved_own
        renamed = os.path.join(mods_dir, "renamed-file.hodmod")
        shutil.copyfile(other, renamed)
        os.remove(other)
        ok("owners: the mod id comes from its manifest, not its file name",
           items.mod_item_owners(mods_dir, kits).get(6 << 16 | 200) == "zz-other", items.mod_item_owners(mods_dir, kits))
        shutil.copyfile(renamed, other)
        os.remove(renamed)
    finally:
        items.BUILTIN_MODS, items.MOD_KITS = saved_items
    real = items.mod_items({k: {"title": k, "on": True, "path": os.path.join(TOOLS, "modloader", "mods", k + ".hodmod")}
                            for k in ("familiars", "glyphs", "nathan")})
    ok("the tools' own mods read without an items block (nothing listed, nothing raised)", isinstance(real, list))
finally:
    sharepack.PROJECTS, sharepack.ASSETS, sharepack.MUSIC = saved
    shutil.rmtree(scratch, ignore_errors=True)

for what, good, detail in out:
    print(("PASS " if good else "FAIL ") + what + ("" if good or not detail else "  (%s)" % (detail,)))
failed = [o for o in out if not o[1]]
print("%d/%d passed" % (len(out) - len(failed), len(out)))
if __name__ == "__main__":   # (a script: run_all_tests runs a file without this line through unittest discover, where the
    # exit below counts as an error)
    sys.exit(1 if failed else 0)
