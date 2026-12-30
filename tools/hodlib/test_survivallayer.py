"""A Level Editor level's Survival layer outside the game: the layer's helpers and warnings, the game's own Survival
files read as a layer, the build writing survival_set.dat / _hard (never in Play's copy), its .hodchapter and the Mod
Loader's install and repack carrying them, the installed chapter seen as a usable arena, and the pick between two.
Nothing is installed in the game.
  .venv/Scripts/python.exe -I tools/hodlib/test_survivallayer.py"""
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
from hodlib import build_package, chapterpack, customenemies, library, ownwalls, sharepack, survivalarena as sa, version  # noqa: E402
from hodlib.stage import SetFile  # noqa: E402
from hodlib import gamelinks  # noqa: E402

gamelinks.carry_all()   # (nothing linked: the pack's format then says what this test is about; links: test_gamelinks.py)

out = []


def ok(what, cond, detail=""):
    out.append((what, bool(cond), detail))


def block(players=6, enemies=(), gimmicks=()):
    return {"players": [[100 + 32 * i, 200] for i in range(players)], "player_floats": "", "spawners": [],
            "enemies": list(enemies), "gimmicks": list(gimmicks)}


# ---------------------------------------------------------------- the layer's helpers
ok("every placements list counts the layer", sa.PLACEMENT_MODES == ("normal", "hard", "survival", "survival_hard"))
ok("no layer: none", not sa.has_layer({}) and sa.layer_blocks({"normal": block()}) is None and sa.layer_problems({}) == [])
s = block()
n, h = sa.layer_blocks({"survival": s})
ok("no Survival (Hard): a copy of Survival with Hard's default strength", n is s and h["players"] == s["players"]
   and h["player_floats"] == "" and build_package.strength_floats(h, "hard") ==
   __import__("struct").pack(">6f", *build_package.STRENGTH_DEFAULT["hard"]))
h2 = block(3)
ok("its own Survival (Hard) when it has one", sa.layer_blocks({"survival": s, "survival_hard": h2})[1] is h2)
chest = {"x": 50, "y": 60, "name": "treasureBox", "params": "00000004" + "00" * 12, "mid": "00" * 10, "flags": 0}
plain_chest = dict(chest, params="00000001" + "00" * 12)
boss = {"x": 10, "y": 20, "name": "fafni", "flags": 0, "params": "00" * 8}
probs = sa.layer_problems({"survival": block(5, [boss], [chest, plain_chest]), "survival_hard": block()},
                          is_boss=lambda name: name == "fafni")
ok("warnings: 5 starts, a boss, a boss chest (Survival only)", len(probs) == 3 and "5 player starts" in probs[0]
   and "fafni" in probs[1] and "boss chest" in probs[2] and all(p.startswith("Survival ") for p in probs), probs)
ok("a plain chest and 6 starts: nothing", sa.layer_problems({"survival": block(6, [], [plain_chest])}) == [])

ok("custom enemies placed only in the layer count as placed",
   customenemies.placed_ids({"survival_hard": {"enemies": [{"name": "@abc"}], "spawners": [{"name": "@def"}]}}) == {"abc", "def"})
ok("own wall pictures used only in the layer count",
   ownwalls.used({"survival": {"gimmicks": [{"name": "eraseWall", "params": "%08x%08x" % (ownwalls.OWN_PACK, 0)}]}}))
warp = {"name": "warpMirror", "params": "00" * 12 + "%08x" % build_package.HIDDEN_WARP_MAGIC}
ok("a hidden warp mirror in the layer counts", build_package.hidden_warps({"survival": {"gimmicks": [warp]}}) == 1)

# share packs: a damaged layer is refused like a damaged difficulty
try:
    sharepack._check_level({"width": 10, "height": 10, "survival": {"players": [["x", 1]]}})
    damaged_refused = False
except ValueError:
    damaged_refused = True
ok("a share pack's damaged Survival layer is refused", damaged_refused)

# ---------------------------------------------------------------- the game's own Survival files as a layer
base = [st for st in library.stages() if st.key == sa.OFFICIAL_STAGE]
official = None
if base and all(os.path.isfile(base[0].path("stage", f)) for f in sa.SET_FILES):
    official = sa.official_layer(base[0].path("stage"))
    o_n, o_h = official["survival"], official["survival_hard"]
    ok("the game's Survival: 6 starts, 128 gimmicks (33 survivalItem), no enemy", len(o_n["players"]) == 6
       and len(o_n["gimmicks"]) == 128 and sum(g["name"] == "survivalItem" for g in o_n["gimmicks"]) == 33
       and not o_n["enemies"], (len(o_n["players"]), len(o_n["gimmicks"])))
    ok("its Hard: 6 starts, Gergoth, 101 gimmicks", len(o_h["players"]) == 6 and [e["name"] for e in o_h["enemies"]] == ["fafni"]
       and len(o_h["gimmicks"]) == 101)
else:
    print("(no game files here: the official Survival checks are skipped)")

# ---------------------------------------------------------------- build, chapter, install, arenas
scratch = tempfile.mkdtemp(prefix="survlayer_")
try:
    lvl = json.load(open(os.path.join(ROOT, "projects", "suite_ch1.json"), encoding="utf-8"))
    lvl.update(package=31, chapter=31, stage="stage31_77", name="zz_survival_test", id="zzsurvival")
    for k in ("survival", "survival_hard"):
        lvl.pop(k, None)
    surv = official or {"survival": block(6, [], [{"x": 300, "y": 300, "name": "survivalItem",
                                                   "params": "00000037" + "41f00000" * 2, "mid": "00" * 10, "flags": 0}]),
                        "survival_hard": block(6)}
    r0 = build_package.build(dict(lvl), install=False, out_dir=os.path.join(scratch, "plain"))
    st0 = os.path.join(r0["path"], "data", "stage")
    ok("a level without the layer: no Survival files", not any(os.path.exists(os.path.join(st0, f)) for f in sa.SET_FILES))

    r = build_package.build(dict(lvl, **surv), install=False, out_dir=os.path.join(scratch, "arena"))
    st = os.path.join(r["path"], "data", "stage")
    got = [SetFile.parse(open(os.path.join(st, f), "rb").read()) for f in sa.SET_FILES]
    ok("the layer is built as survival_set.dat and _hard", [len(g.players) for g in got] == [6, 6]
       and [len(g.gimmicks) for g in got] == [len(surv["survival"]["gimmicks"]), len(surv["survival_hard"]["gimmicks"])]
       and [len(g.enemies) for g in got] == [len(surv["survival"]["enemies"]), len(surv["survival_hard"]["enemies"])])
    if official:
        same = all(SetFile.parse(open(base[0].path("stage", f), "rb").read()).players == g.players
                   and SetFile.parse(open(base[0].path("stage", f), "rb").read()).player_floats == g.player_floats
                   and [(x.name, x.x, x.y, x.params) for x in SetFile.parse(open(base[0].path("stage", f), "rb").read()).gimmicks]
                   == [(x.name, x.x, x.y, x.params) for x in g.gimmicks] for f, g in zip(sa.SET_FILES, got))
        ok("the game's own files go through unchanged (starts, strength, gimmicks)", same)
    ok("the normal set files are still the level's own", os.path.isfile(os.path.join(st, "stage31_77_set.dat")))

    one = build_package.build(dict(lvl, survival=surv["survival"]), install=False, out_dir=os.path.join(scratch, "one"))
    hard = SetFile.parse(open(os.path.join(one["path"], "data", "stage", sa.SET_FILES[1]), "rb").read())
    ok("Survival alone: its Hard file is the same placements with Hard's default strength",
       hard.players == [tuple(p) for p in surv["survival"]["players"]]
       and hard.player_floats == build_package.strength_floats({}, "hard"))

    play = build_package.build(dict(lvl, id=chapterpack.EDITOR_TEST_ID, **surv), install=False, out_dir=os.path.join(scratch, "play"))
    ok("Play's copy leaves the layer out (never an arena)",
       not any(os.path.exists(os.path.join(play["path"], "data", "stage", f)) for f in sa.SET_FILES))
    try:
        build_package.build(dict(lvl, survival=block(0)), install=False, out_dir=os.path.join(scratch, "none"))
        ok("a layer with no start is refused (the game would crash)", False)
    except ValueError as e:
        ok("a layer with no start is refused (the game would crash)", "Survival layer has no player start" in str(e), str(e))

    # the .hodchapter, the Mod Loader's install into two packages, the arenas, the pick
    hdr = os.path.join(r["path"], r["content_id"] + ".header")
    man = {"title": "zz", "titles": {}, "author": "", "preferred_chapter": 0, "package": 31, "stage": r["stage"],
           "map": r["stage"].replace("stage", "map", 1), "music": [], "editor_id": "zzsurvival", "music_packs": [],
           "needs_hodmods": r["needs_hodmods"], "made_with": version.made_with(version.EDITOR, level_format=8)}
    pk = os.path.join(scratch, "arena" + chapterpack.EXT)
    chapterpack.export_package(r["path"], hdr, pk, man)
    names = zipfile.ZipFile(pk).namelist()
    ok("the .hodchapter carries both Survival files", all("package/data/stage/" + f in names for f in sa.SET_FILES))
    content, headers, data = (os.path.join(scratch, d) for d in ("content", "headers", "loader_data"))
    for n in (40, 41):
        chapterpack.install(pk, content, headers, n, n)
    inst = os.path.join(content, "HoDMod_40", "data", "stage")
    ok("the install keeps them by name, next to the renamed stage files",
       all(os.path.isfile(os.path.join(inst, f)) for f in sa.SET_FILES) and os.path.isfile(os.path.join(inst, "stage40_00_set.dat")))
    ok("and byte for byte", all(open(os.path.join(inst, f), "rb").read() == open(os.path.join(st, f), "rb").read()
                                for f in sa.SET_FILES))
    os.makedirs(os.path.join(content, "HoDMod_42", "data", "stage"))   # (a package without a layer: no arena)
    arenas = sa.arenas_from_content(content)
    ok("both installs are usable arenas", [(a["stage"], a["problem"]) for a in arenas] ==
       [("stage40_00", None), ("stage41_00", None)], arenas)
    ls = sa.loader_state(content, data)
    ok("two arenas and no pick: none plays, the player is asked", ls["plays"] is None and ls["chosen"] is None
       and "pick one" in ls["message"], ls)
    sa.save_choice(data, "stage41_00")
    ls = sa.loader_state(content, data)
    ok("the pick is saved and plays", ls["chosen"] == "stage41_00" and ls["plays"] == "stage41_00", ls)
    ok("the picker names the chapters by their title", [x["title"] for x in ls["arenas"]] == ["zz", "zz"], ls["arenas"])
    ok("the watcher's file is the one the pick writes", sa.chosen(data) == "stage41_00"
       and json.load(open(os.path.join(data, sa.CHOICE_FILE))) == {"stage": "stage41_00"})
    sa.save_choice(data, None)
    ok("taking the pick back removes the file", not os.path.exists(os.path.join(data, sa.CHOICE_FILE))
       and sa.loader_state(content, data)["plays"] is None)
    sa.save_choice(data, None)   # (twice: nothing to remove)
    for bad_v in ("../x", "", 5, "a" * 16):
        try:
            sa.save_choice(data, bad_v)
            ok("a bad pick (%r) is refused" % (bad_v,), False)
        except ValueError:
            ok("a bad pick (%r) is refused" % (bad_v,), True)
    os.remove(os.path.join(content, "HoDMod_41", "data", "stage", sa.SET_FILES[1]))
    ls = sa.loader_state(content, data)
    ok("an arena missing a file is listed with why; the other one plays",
       ls["plays"] == "stage40_00" and [a["problem"] for a in ls["arenas"]] == [None, "survival_set_hard.dat is missing"], ls)

    # the Mod Loader's repack (sharing an installed chapter in a mod list) carries them too
    from modloader import modloader
    rp = os.path.join(scratch, "repack" + chapterpack.EXT)
    hdr40 = os.path.join(headers, "HoDMod_40.header")
    modloader._repack({"folder": os.path.join(content, "HoDMod_40"), "package": 40, "kind": "mod", "title": "zz",
                       "mod": json.load(open(os.path.join(content, "HoDMod_40", "mod.json"), encoding="utf-8"))}, hdr40, rp)
    names = zipfile.ZipFile(rp).namelist()
    ok("a repacked install carries both Survival files", all("package/data/stage/" + f in names for f in sa.SET_FILES))
finally:
    shutil.rmtree(scratch, ignore_errors=True)

bad = [o for o in out if not o[1]]
for what, good, detail in out:
    print("%s  %s%s" % ("ok  " if good else "FAIL", what, ("  (%s)" % (detail,)) if detail and not good else ""))
print("%d/%d" % (len(out) - len(bad), len(out)))
sys.exit(1 if bad else 0)
