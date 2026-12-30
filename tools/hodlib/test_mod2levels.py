"""Format 2's "levels" block (docs/research/OPENHOD_FORMAT2_STAGE_KEYS.md, T-recomp-fork-mod2-stage-keys): the reader's
keys and refusals, the game:cell/ and game:text/ names, and Enhanced Level Editor Features in format 2 (section 6): the
same boots UUIDs as its last format 1 build, and the same four kind files at a start (section 7.1).

  .venv/Scripts/python.exe -I tools/hodlib/test_mod2levels.py
"""
import copy
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
sys.path.insert(0, os.path.join(TOOLS, "editor"))
from hodlib import gamenames, hodmod, hodmod2, kinds, mod2check, modernize, textkeys  # noqa: E402
from hodlib import gamefiles  # noqa: E402
from hodlib.stage import StageDef  # noqa: E402
import make_hodmods  # noqa: E402

FAILS = []
FORK = os.path.join(ROOT, "recomps", "hodfork", "game_commonsdk", "harmonyrecomp.exe")   # (an OpenHoD build with every feature)
WREX = gamefiles.EXE
ELEF = make_hodmods.BUILTIN_UUIDS["collision-shapes"][""]


def check(cond, what, got=None):
    print("%s %s%s" % ("ok  " if cond else "FAIL", what, "" if cond or got is None else "  -> %r" % (got,)))
    if not cond:
        FAILS.append(what)


def refused(m, text, what, files=None):
    try:
        hodmod2.parse(m, files)
    except hodmod2.Mod2Error as e:
        check(text in str(e), "refused: %s (%s)" % (what, e), str(e))
        return
    check(False, "refused: %s (it passed)" % what)


# ---------------------------------------------------------------- the names (D6, D9)
check(len(kinds.ALIAS_NAMES) == len(kinds.ALIAS_CODES) == 30 and
      all(kinds.alias_code(kinds.CELL_PREFIX + kinds.alias_name(c)) == c for c in kinds.ALIAS_CODES),
      "game:cell/: 30 names, a round trip over every alias code, no two alike")
check(kinds.alias_name(0x01) == "ledge" and kinds.alias_name(0x09) == "ledge-water" and
      kinds.alias_name(0x45) == "stairs-45-rising-right" and kinds.alias_name(0x41) == "stairs-45-falling-right",
      "game:cell/: the ledges and the 45 degree pieces")
try:
    kinds.alias_code("game:cell/stairs-45-rising-rigth")
    check(False, "game:cell/: a typo is refused")
except kinds.KindsError as e:
    check("did you mean game:cell/stairs-45-rising-right" in str(e), "game:cell/: a typo is refused with did you mean (%s)" % e)
check(gamenames.find_text("enter") == (12, 28) and gamenames.find_text("enter-mirror") == (12, 26) and
      gamenames.text_name(12, 28) == "enter" and gamenames.find_text("nope") is None,
      "game:text/: enter (12, 28) and enter-mirror (12, 26)")
check(gamenames.near_text("entr")[:1] == ["game:text/enter"], "game:text/: did you mean", gamenames.near_text("entr"))

# ---------------------------------------------------------------- section 6: Enhanced Level Editor Features
m2 = make_hodmods.stamp_uuids(make_hodmods.collision_shapes_manifest())
files2 = make_hodmods.jump_boots_files()
mod = hodmod2.parse(m2, files2)
check(mod.version == 14 and mod.uuid == ELEF and mod.levels.time_limit and mod.levels.music_zones and
      len(mod.levels.kinds["collision_shapes"]) == len(kinds.ELEF_SHAPES) and
      len(mod.levels.kinds["gimmick_tags"]) == len(kinds.ELEF_TAGS) and not mod.levels.prompt_keys,
      "the format 2 manifest parses: time limit, music zones, 42 shapes, 4 tags")
check(set(mod.needs_features) == {"stage-time", "music-zones", "kinds", "kinds4", "water-hazard", "gates", "gimmick-tags"},
      "needs_features: what the levels block uses", mod.needs_features)
check(hodmod2.number_fields(m2) == [], "no slot number anywhere in it")
lv = m2["levels"]
check(all("default_code" not in s for s in lv["collision_shapes"]) and
      next(s for s in lv["collision_shapes"] if s["id"] == "player-only-45")["alias"] == "game:cell/stairs-45-rising-right" and
      next(t for t in lv["gimmick_tags"] if t["tag"] == "DOOR")["prompt_text"] == "game:text/enter",
      "no default_code; aliases and DOOR's prompt by name")
f1_rows = kinds.legacy_block()
strip =lambda rows: [{k: v for k, v in r.items() if k != "default_code"} for r in rows]   # noqa: E731
check(strip(mod.levels.kinds["collision_shapes"]) == strip(f1_rows["collision_shapes"]) and
      mod.levels.kinds["gimmick_tags"] == f1_rows["gimmick_tags"],
      "the rows are format 1's (default_code aside): the same bodies, aliases, tags and DOOR's text 0x000C001C")
check(kinds.LEGACY_DEFAULTS == {"half-left": 0x11, "half-right": 0x12, "quarter-top-left": 0x13, "quarter-top-right": 0x14,
                                "quarter-bottom-left": 0x15, "quarter-bottom-right": 0x16} and
      {c: s for s, c in kinds.LEGACY_DEFAULTS.items()} == __import__("hodlib.build_package", fromlist=["x"]).LEGACY_SHAPES,
      "LEGACY_DEFAULTS is build_package.LEGACY_SHAPES turned round")

# the boots keep their UUIDs: the format 1 build's identities (from the shipped version 12 when the game is here, else
# the same manifest around a stand-in icon overlay: the UUIDs come from BUILTIN_UUIDS either way)
ICON = {"id": "jump-boots-icon", "target": "data/gimmick/icon/icon00_item.dds",
        "build": {"kind": "item-icon-art", "params": make_hodmods.JUMP_BOOTS_ICON_PARAMS, "output": "icon00_item.dds"},
        "expect_sha256": "0" * 64, "sha256": "1" * 64}
try:
    m1, files1 = make_hodmods.collision_shapes_format1(WREX)
    real1 = True
except SystemExit:
    m1, files1 = make_hodmods.collision_shapes_manifest_format1(ICON), dict(make_hodmods.jump_boots_files(),
                                                                            **make_hodmods.music_zones_files())
    real1 = False
p1 = hodmod.Patch(hodmod.build_patch(make_hodmods.stamp_uuids(m1), files1))
p2 = hodmod.Patch(hodmod.build_patch(m2, files2))
ids1 = {r["path"]: r["uuid"] for r in p1.identities()}
ids2 = {r["path"]: r["uuid"] for r in p2.identities()}
check(ids1 == ids2 and ids2["item/consumable/jump-boots"] == "baba0f77-e5ec-4b96-bbc5-0a0252485b81" and
      ids2["item/consumable/speed-boots"] == "dc63a87a-cf30-4920-bee4-ded3f0825280" and ids2[""] == ELEF,
      "format 2 gives exactly the format 1 build's UUIDs (the mod and both boots): saves keep the boots", (ids1, ids2))
shipped = hodmod.Patch(os.path.join(TOOLS, "modloader", "mods", "collision-shapes.hodmod"))
check({r["path"]: r["uuid"] for r in shipped.identities()} == ids2 and shipped.m["mod2"].version == 14 and
      shipped.m["mod2"].levels == mod.levels, "the shipped collision-shapes.hodmod is this build")

# ---------------------------------------------------------------- refusals (7.1.1)
def shape(**k):
    return dict({"id": "s", "kind": "solid", "rects": [[0, 0, 8, 16]]}, **k)


def with_levels(**lv):
    return dict(copy.deepcopy(m2), levels=lv)


refused(with_levels(collision_shapes=[shape(default_code=17)]), "no slot numbers (17 here)", "default_code")
refused(with_levels(collision_shapes=[shape(kind="player-only", alias=0x45, rects=None)]), "no slot numbers (69 here)",
        "a numeric alias")
refused(with_levels(gimmick_tags=[{"gimmick": "warpMirror", "tag": "DOOR", "prompt_text": 786460}]),
        "no slot numbers (786460 here)", "a numeric prompt_text")
refused(with_levels(collision_shapes=[{"id": "s", "kind": "solid", "height": "h"}]), "no pure functions yet", "height")
refused(with_levels(collision_shapes=[{"id": "s", "kind": "player-only", "alias": "game:cell/stairs-45-rising-rigth"}]),
        "did you mean game:cell/stairs-45-rising-right", "an unknown game:cell/ name")
refused(with_levels(gimmick_tags=[{"gimmick": "warpMirror", "tag": "DOOR", "prompt_text": "game:text/entr"}]),
        "did you mean game:text/enter", "an unknown game:text/ name")
refused(with_levels(collision_shapes=[shape(alias="game:cell/ledge")]), "alias goes with kind player-only", "alias on a solid")
refused(with_levels(collision_shapes=[shape(rects=[[0, 0, 1, 1]] * 257)]), "1 to 256", "257 rects")
check(hodmod2.parse(with_levels(collision_shapes=[shape(rects=[[0, y, 8, y + 1] for y in range(16)] * 16)]),
                    files2).levels.kinds["collision_shapes"][0]["mask"] == kinds.rects_mask([[0, 0, 8, 16]]),
      "256 rects (overlapping): taken, the same body as one")
refused(with_levels(time_limit=1), "levels.time_limit: true or false", "time_limit not a bool")
refused(with_levels(stage_time=True), "has no such key", "an unknown levels key")
refused(with_levels(collision_shapes=[shape(), shape()]), "used twice", "a shape id twice")
refused(with_levels(collision_shapes=[shape(code=3)]), "no slot numbers", "code")
big = hodmod2.parse(with_levels(collision_shapes=[shape(id="s%d" % i) for i in range(65)]), files2)
check(len(big.levels.kinds["collision_shapes"]) == 65, "more than format 1's 64 shapes (D7: the start's file is the bound)")
nt = hodmod2.parse(with_levels(gimmick_tags=[{"gimmick": "warpMirror", "tag": "SWON", "activation": "switched"}]), files2)
check("gates" in nt.needs_features and "gimmick-tags" in nt.needs_features and "stage-time" not in nt.needs_features,
      "needs_features by what is used", nt.needs_features)
own = hodmod2.parse(with_levels(gimmick_tags=[{"gimmick": "warpMirror", "tag": "GATE", "prompt_text": {"en": "Open", "de": "Auf"}}]),
                    files2)
check(own.text_keys == {"gimmick-tag.47415445": {"en": "Open", "de": "Auf"}} and "text-keys" in own.needs_features and
      own.levels.kinds["gimmick_tags"][0]["prompt_text"] == "gimmick-tag.47415445",
      "a tag's own prompt text: a text key gimmick-tag.<hex>, and text-keys needed")
refused(dict(with_levels(gimmick_tags=[{"gimmick": "warpMirror", "tag": "GATE", "prompt_text": "Open"}]),
             text_keys={"gimmick-tag.47415445": "x"}), "give it another name", "a text key the tag's prompt takes")

# ---------------------------------------------------------------- the start: the same four files (7.1.3, 7.1.4)
def stage_folder(root, name, stage, n, meta_name=None, meta=None):
    d = os.path.join(root, name, "data", "stage")
    os.makedirs(d)
    sd = StageDef(stage, stage.replace("stage", "map"), 1, 0, 0, 0, 0, 0, "BGM_1_1", "")
    with open(os.path.join(d, "stage%02d_def.dat" % n), "wb") as f:
        f.write(sd.serialize())
    if meta_name:
        with open(os.path.join(root, name, meta_name), "w", encoding="utf-8") as f:
            json.dump(meta, f)
    return os.path.join(root, name)


if not os.path.isfile(FORK):
    print("skip the start's files: no OpenHoD build at %s" % FORK)
else:
    from modloader import modloader as ml
    tmp = tempfile.mkdtemp(prefix="mod2levels_")
    saved = {k: getattr(ml, k) for k in ("packages", "DATA")}
    try:
        cfg = {"exe": FORK, "content_root": os.path.join(tmp, "content")}
        mk = ml.marketplace(cfg)
        os.makedirs(mk)
        zone = {"x": 256, "y": 192, "w": 128, "h": 64, "cue": "BGM_DLC01_05"}
        stage_folder(mk, "HoDMod_31", "stage31_00", 31, "mod.json", {"time_limit": 300, "music_zones": [zone],
                                                                    "needs_hodmods": ["collision-shapes"]})
        stage_folder(mk, "HoDMod_32", "stage32_00", 32, "mod.json", {"needs_hodmods": ["collision-shapes"]})
        # (a format 9 level naming shapes by id, a format 8 level with cells 0x11-0x16 and no table, and a level with a
        # time limit, music zones and a DOOR mirror: the tag rows come from the mod either way)
        table = [{"room": 1, "code": 0x11, "mod": ELEF, "shape": "half-left"},
                 {"room": 1, "code": 0x12, "mod": ELEF, "shape": "oneway-floor"},
                 {"room": 2, "code": 0x11, "mod": ELEF, "shape": "player-only-45"},
                 {"room": 2, "code": 0x13, "mod": ELEF, "shape": "water-hazard"}]
        pkgs = [{"kind": "editor", "name": "HoDEditor_33", "title": "Shapes by id", "stages": [{"stage": "stage33_00"}],
                 "mod": {"needs_hodmods": ["collision-shapes"], "collision_shapes": table}},
                {"kind": "mod", "name": "HoDMod_32", "title": "Old blocks", "stages": [{"stage": "stage32_00"}],
                 "mod": {"needs_hodmods": ["collision-shapes"]}},
                {"kind": "mod", "name": "HoDMod_31", "title": "Timed", "stages": [{"stage": "stage31_00"}],
                 "mod": {"needs_hodmods": ["collision-shapes"], "time_limit": 300, "music_zones": [zone]}}]
        for q in pkgs:
            q["folder"] = os.path.join(mk, q["name"])
        ml.packages = lambda c: copy.deepcopy(pkgs)
        ml.DATA = os.path.join(tmp, "loader_data")
        os.makedirs(ml.DATA)

        def act_of(p, extra=()):
            out = []
            for q in (p,) + tuple(extra):
                res = hodmod.check(q, FORK, ml.game_data_dir(cfg), None, set(hodmod.CAPABILITIES))
                out.append({"id": q.id, "title": q.m["title"], "patch": q, "uuid": q.uuid, "check": res})
            return out
        a1, a2 = act_of(p1), act_of(p2)
        check(a2[0]["check"]["status"] == "compatible", "format 2 on OpenHoD: compatible", a2[0]["check"].get("reason"))
        check(a1[0]["check"]["status"] in ("compatible", "potential") and a1[0]["check"]["plan"].get("fork_stage_time") and
              a2[0]["check"]["plan"].get("fork_stage_time"), "both plans set the time limit in the fork's stage start",
              (a1[0]["check"].get("reason"), real1))
        d1, d2 = ml.level_start_data(cfg, a1), ml.level_start_data(cfg, a2)
        names = ("stage_time.txt", "music_zones.txt", "collision_shapes.txt", "gimmick_tags.txt")
        for n in names:
            check(d1.get(n) and d1.get(n) == d2.get(n), "%s: byte for byte the same from format 1 and format 2" % n,
                  (d1.get(n), d2.get(n)))
        cs = d2.get("collision_shapes.txt", "")
        check("stage stage32_00" in cs and "row 1 11=" in cs and " half-left " in cs and " player-only-45 " in cs and
              "alias:45" in cs, "collision_shapes.txt: the old level's 0x11-0x16 (legacy codes) and the shapes by id")
        check(" 000c001c collision-shapes" in d2.get("gimmick_tags.txt", ""), "gimmick_tags.txt: DOOR's text 000c001c")
        check("stage31_00 300" in d2.get("stage_time.txt", ""), "stage_time.txt: the level's 5 minutes")

        # 7.1.4: a second format 2 mod whose GATE tag has its own prompt text
        gate = {"format": "hodmod", "format_version": 2, "uuid": "6f1e2d3c-4b5a-4968-8776-655443322110", "id": "gate-tag",
                "title": "Gate tag", "levels": {"gimmick_tags": [{"gimmick": "warpMirror", "tag": "GATE",
                                                                   "prompt_text": {"en": "Open the gate"}}]}}
        pg = hodmod.Patch(hodmod.build_patch(gate))
        check(pg.m["behaviour"]["kinds"]["gimmick_tags"][0]["prompt_text"] == "gimmick-tag.47415445" and
              not pg.m["behaviour"]["scripts"], "a mod with only levels: a kinds-only block, no scripts")
        a3 = act_of(p2, (pg,))
        check(a3[1]["check"]["status"] == "compatible" and a3[1]["check"]["plan"].get("fork_text_keys"),
              "the gate mod is compatible and its text goes in text_keys.txt", a3[1]["check"].get("reason"))
        d3 = ml.level_start_data(cfg, a3)
        rows = textkeys.assign([(u, k) for u, k in ml._text_key_mods(a3) if k], textkeys.load_pins(ml.DATA))[0]
        n = next(n for n, r in rows.items() if r[1] == "gimmick-tag.47415445")
        tag = [ln for ln in d3.get("gimmick_tags.txt", "").splitlines() if ln.startswith("tag warpMirror 47415445 ")]
        check(len(tag) == 1 and tag[0].split()[5] == "%08x" % textkeys.text_id(n) and tag[0].split()[5].startswith("fffe")
              and tag[0].endswith(" gate-tag"), "gimmick_tags.txt: GATE's text is this start's key id", tag)
        check("gimmick-tag.47415445" in textkeys.fork_text(rows) and "Open the gate" in textkeys.fork_text(rows),
              "text_keys.txt holds the text under gimmick-tag.<hex>")
        check(d3.get("collision_shapes.txt") == d2.get("collision_shapes.txt"), "the gate mod changes no shape")
        clash = dict(copy.deepcopy(gate), uuid="7f1e2d3c-4b5a-4968-8776-655443322110", id="door-again", title="Door again",
                     levels={"gimmick_tags": [{"gimmick": "warpMirror", "tag": "DOOR", "draw": True}]})
        try:
            ml.level_start_data(cfg, act_of(p2, (hodmod.Patch(hodmod.build_patch(clash)),)))
            check(False, "two mods giving DOOR other rows refuse the start (Q5)")
        except Exception as e:  # noqa: BLE001
            check("both tag warpMirror DOOR" in str(e), "two mods giving DOOR other rows refuse the start, naming both (%s)" % e)
    finally:
        for k, v in saved.items():
            setattr(ml, k, v)
        shutil.rmtree(tmp, ignore_errors=True)

# ---------------------------------------------------------------- the Level Editor's list (7.1.6)
import server  # noqa: E402
cat1 = kinds.catalogue([("collision-shapes", ELEF, "ELEF", {"collision_shapes": kinds.ELEF_SHAPES})])
cat2 = kinds.catalogue([("collision-shapes", ELEF, "ELEF", {"levels": m2["levels"]})])
check(len(cat2) == 1 and len(cat2[0]["shapes"]) == 42 and strip(cat1[0]["shapes"]) == strip(cat2[0]["shapes"]),
      "kinds.catalogue: the same 42 shapes from the format 2 file")


class _Mods:
    def __init__(self, path):
        self.path = path

    def paths(self):
        return [(self.path, True)]

    def saved(self):
        return {"collision-shapes": {"enabled": True}}


real_ml = server.mod_loader
tmp = tempfile.mkdtemp(prefix="mod2levels_ed_")
try:
    out = []
    for name, data in (("f1", p1), ("f2", p2)):
        path = os.path.join(tmp, name + ".hodmod")
        with open(path, "wb") as f:
            f.write(hodmod.build_patch(make_hodmods.stamp_uuids(m1), files1) if name == "f1" else hodmod.build_patch(m2, files2))
        server.mod_loader = lambda path=path: type("ML", (), {"HODMODS": _Mods(path)})()
        out.append(server.collision_shape_catalogue())
    s1, s2 = out[0][0]["shapes"], out[1][0]["shapes"]
    check(len(s2) == 42 and [{k: v for k, v in s.items() if k != "alias_name"} for s in s1] ==
          [{k: v for k, v in s.items() if k != "alias_name"} for s in s2] and
          next(s for s in s2 if s["id"] == "half-left")["default_code"] == 0x11 and
          next(s for s in s2 if s["id"] == "player-only-45")["alias_name"] == "game:cell/stairs-45-rising-right",
          "the editor's Collision list: the same 42 shapes (legacy codes kept, alias by name too)")
    check(server.shape_mods()[ELEF]["shapes"] == {s["id"] for s in kinds.ELEF_SHAPES}, "shape_mods: the format 2 mod's ids")
finally:
    server.mod_loader = real_ml
    shutil.rmtree(tmp, ignore_errors=True)

# ---------------------------------------------------------------- modernize (7.1.5)
tmp = tempfile.mkdtemp(prefix="mod2levels_mz_")
try:
    src = os.path.join(tmp, "elef1.hodmod")
    with open(src, "wb") as f:
        f.write(hodmod.build_patch(make_hodmods.stamp_uuids(m1), files1))
    import contextlib
    import io
    with contextlib.redirect_stdout(io.StringIO()):
        code = modernize.main([src, "-o", os.path.join(tmp, "out")])
    with open(os.path.join(tmp, "out", "hodmod.json"), encoding="utf-8") as f:
        mz = json.load(f)
    todo = mz.get("_todo") or []
    check(code == 1 and mz["levels"]["time_limit"] is True and mz["levels"]["music_zones"] is True and
          mz["levels"]["collision_shapes"] == lv["collision_shapes"] and mz["levels"]["gimmick_tags"] == lv["gimmick_tags"],
          "modernize: the format 1 mod's levels block is the shipped one's", {k: mz["levels"].get(k) for k in ("time_limit", "music_zones")})
    check(sorted(t["from"] for t in todo) in (["behaviour.data.zones"], ["behaviour.data.zones", "scripts"]),
          "modernize: only script lines and the music-zones script are left to the author (the shipped version 12, with "
          "its api 1 scripts, gives 14 lines)", [t["from"] for t in todo])
finally:
    shutil.rmtree(tmp, ignore_errors=True)

# ---------------------------------------------------------------- readiness
env = mod2check.Env("x.exe", True, lambda f: f not in ("stage-time",), True, lambda n: True)
why, _n = mod2check.readiness(mod, env, None, files2)
check(why and "time limit" in why and "stage-time" in why, "a build without stage-time: refused, saying so", why)
env = mod2check.Env("x.exe", True, lambda f: f != "kinds", True, lambda n: True)
why, _n = mod2check.readiness(mod, env, None, files2)
check(why and "kinds" in why, "a build without engine kinds: refused", why)

print("%s" % ("all passed" if not FAILS else "%d FAILED" % len(FAILS)))
sys.exit(1 if FAILS else 0)
