"""Custom collision shapes in level packages (spec v0.28 C; plan COMPILED_MODS_TO_LUA_PLAN.md K6): the shape table
a build derives and carries, the needs it gives, a shape no mod has is refused, levels with only Extended collision's
six at their default codes stay as before (no table, format 8), the .hodchapter format 10 and its reading, the
"hidden-warp" alias, and share pack / level format numbers. Builds into a scratch folder (nothing is installed).
  .venv/Scripts/python.exe -I tools/hodlib/test_shape_tables.py"""
import base64
import json
import os
import shutil
import sys
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from hodlib import build_package, chapterpack, sharepack, version  # noqa: E402
from hodlib import gamelinks  # noqa: E402

gamelinks.carry_all()   # (nothing linked: the pack's format then says what this test is about; links: test_gamelinks.py)

out = []
ELEF = build_package.ELEF_UUID
MINE = "5b0e9a52-3c1d-4e8f-9a7b-2d6c4e1f0a93"   # (a player's own mod with shapes)


def ok(what, cond, detail=""):
    out.append((what, bool(cond), detail))


def level():
    p = json.load(open(os.path.join(ROOT, "projects", "suite_ch1.json"), encoding="utf-8"))
    p.update(package=31, chapter=31, stage="stage31_99", name="zz_shape_tables_test", id="zzshapetables", collision_ext=True)
    p.pop("collision_shapes", None)
    return p


def paint(p, cells):
    """cells: [(nth solid cell, code)] -> the rooms of those cells (the room number stays)"""
    hit = np.frombuffer(base64.b64decode(p["hit"]), "<u2").copy()
    solid = np.flatnonzero((hit & 0xFF) == 0x03)
    rooms = []
    for k, c in cells:
        i = solid[k]
        hit[i] = (hit[i] & 0xFF00) | c
        rooms.append(int(hit[i]) >> 8)
    p["hit"] = base64.b64encode(hit.tobytes()).decode()
    return rooms


def hit_of(p):
    return np.frombuffer(base64.b64decode(p["hit"]), "<u2")


build_package.SHAPE_MODS = lambda: {
    ELEF: {"id": "collision-shapes", "title": "Enhanced Level Editor Features", "builtin": True,
           "shapes": set(build_package.LEGACY_SHAPES.values())},
    MINE: {"id": "my-shapes", "title": "My shapes", "builtin": False, "shapes": {"pool-half", "corner-l"}}}

scratch = tempfile.mkdtemp(prefix="shapetables_")
try:
    # a level as before tables: the six at their default codes, no table written
    p = level()
    paint(p, [(0, 0x11), (1, 0x16)])
    r = build_package.build(p, install=False, out_dir=os.path.join(scratch, "a"))
    ok("legacy blocks only: no table, needs collision-shapes", r["collision_shapes"] == [] and r["needs_hodmods"] == ["collision-shapes"],
       (r["collision_shapes"], r["needs_hodmods"]))
    ok("… and the share pack / level format stay 6 / 8", sharepack.pack_version_of(dict(p)) == 6 and sharepack._level_format(dict(p)) == 8)

    # a player's own mod's shape next to a legacy block, in the same room
    p = level()
    rooms = paint(p, [(0, 0x11), (1, 0x17)])
    p["collision_shapes"] = [{"room": rooms[1], "code": 0x17, "mod": MINE.upper(), "shape": "pool-half"},
                             {"room": 200, "code": 0x18, "mod": MINE, "shape": "corner-l"},   # (no cell uses it)
                             {"room": 1, "code": 0x20, "mod": MINE, "shape": "pool-half"}]   # (a bad row)
    r = build_package.build(p, install=False, out_dir=os.path.join(scratch, "b"))
    want = sorted([{"room": rooms[0], "code": 0x11, "mod": ELEF, "shape": "half-left"},
                   {"room": rooms[1], "code": 0x17, "mod": MINE, "shape": "pool-half"}], key=lambda e: (e["room"], e["code"]))
    ok("the table: rows cells use only, the legacy block written out, UUIDs lower-cased", r["collision_shapes"] == want, r["collision_shapes"])
    ok("needs: the built-in mod by id; a player's own mod only by UUID", r["needs_hodmods"] == ["collision-shapes"] and
       any(e["uuid"] == MINE and e.get("added") and e["name"] == "My shapes" for e in r["needs_mods"]), (r["needs_hodmods"], r["needs_mods"]))
    proj = json.load(open(os.path.join(r["path"], "editor_project.json"), encoding="utf-8"))
    ok("Play's copy carries the table (the Mod Loader reads it)", proj.get("collision_shapes") == want)

    # the .hodchapter
    hdr = os.path.join(r["path"], r["content_id"] + ".header")
    pack = os.path.join(scratch, "t.hodchapter")
    man = {"title": "zz", "titles": {}, "author": "", "preferred_chapter": 0, "package": 31, "stage": r["stage"],
           "map": r["stage"].replace("stage", "map", 1), "music": [], "editor_id": "zzshapetables", "music_packs": [],
           "needs_hodmods": r["needs_hodmods"], "needs_mods": r["needs_mods"], "collision_shapes": r["collision_shapes"],
           "made_with": version.made_with(version.EDITOR, level_format=9)}
    chapterpack.export_package(r["path"], hdr, pack, man)
    info = chapterpack.read_manifest(pack)
    ok("a chapter with a table is format 10 and carries it", info["format"] == chapterpack.FORMAT_COLLISION_SHAPES == 10 and
       info["collision_shapes"] == want, (info["format"], info.get("collision_shapes")))
    chapterpack.export_package(r["path"], hdr, pack, dict(man, collision_shapes=[]))
    info = chapterpack.read_manifest(pack)
    ok("an empty table: no key, format 9 at most", info["collision_shapes"] == [] and info["format"] < 10, info["format"])
    import zipfile
    with zipfile.ZipFile(pack) as z:
        ok("… and the manifest leaves it out", "collision_shapes" not in json.loads(z.read("manifest.json")))
    # "hidden-warp" (levels built 2026-11-29/30) is an alias of collision-shapes
    chapterpack.export_package(r["path"], hdr, pack, dict(man, needs_hodmods=["hidden-warp"], collision_shapes=[]))
    m2 = dict(json.loads(zipfile.ZipFile(pack).read("manifest.json")))
    m2.pop("needs_mods", None)
    import io
    buf = io.BytesIO()
    with zipfile.ZipFile(pack) as zi, zipfile.ZipFile(buf, "w") as zo:
        for n in zi.namelist():
            zo.writestr(n, json.dumps(m2) if n == "manifest.json" else zi.read(n))
    old = os.path.join(scratch, "old.hodchapter")
    open(old, "wb").write(buf.getvalue())
    ok("hidden-warp reads as collision-shapes", chapterpack.read_manifest(old)["needs_hodmods"] == ["collision-shapes"],
       chapterpack.read_manifest(old)["needs_hodmods"])
    ok("hidden-warp stays needable", "hidden-warp" in chapterpack.NEEDABLE_HODMODS)

    # share packs and level formats
    saved = dict(level(), collision_shapes=want)
    ok("a level with a table: share pack 7, level format 9", sharepack.pack_version_of(saved) == 7 <= version.SHARE_PACK_VERSION
       and sharepack._level_format(saved) == 9 <= version.LEVEL_FORMAT)

    # an Extended collision block at a code other than its default (the room's 0x11 held by another shape) keeps a table
    p = level()
    rooms = paint(p, [(0, 0x11), (1, 0x12)])
    p["collision_shapes"] = [{"room": rooms[0], "code": 0x11, "mod": MINE, "shape": "corner-l"},
                             {"room": rooms[1], "code": 0x12, "mod": ELEF, "shape": "half-left"}]
    r = build_package.build(p, install=False, out_dir=os.path.join(scratch, "c"))
    ok("the six off their default codes: the table is kept", len(r["collision_shapes"]) == 2, r["collision_shapes"])

    # code 0x10 (the 16th per room) is a shape code with a row, a plain code without one
    p = level()
    rooms = paint(p, [(0, 0x10)])
    r = build_package.build(dict(p), install=False, out_dir=os.path.join(scratch, "d"))
    ok("0x10 without a row: no shape, no need", r["collision_shapes"] == [] and r["needs_hodmods"] == [], r["needs_hodmods"])
    p["collision_shapes"] = [{"room": rooms[0], "code": 0x10, "mod": MINE, "shape": "corner-l"}]
    r = build_package.build(p, install=False, out_dir=os.path.join(scratch, "e"))
    ok("0x10 with a row: the shape", r["collision_shapes"] == p["collision_shapes"], r["collision_shapes"])

    # a shape no mod here has: refused, naming it
    p = level()
    rooms = paint(p, [(0, 0x13)])
    p["collision_shapes"] = [{"room": rooms[0], "code": 0x13, "mod": MINE, "shape": "nope"}]
    try:
        build_package.build(p, install=False, out_dir=os.path.join(scratch, "f"))
        ok("a missing shape is refused", False, "built")
    except ValueError as e:
        ok("a missing shape is refused", "nope (mod %s)" % MINE in str(e), str(e))
    # shapes with the setting off: refused (as the six were)
    p = level()
    p.pop("collision_ext")
    rooms = paint(p, [(0, 0x17)])
    p["collision_shapes"] = [{"room": rooms[0], "code": 0x17, "mod": MINE, "shape": "pool-half"}]
    try:
        build_package.build(p, install=False, out_dir=os.path.join(scratch, "g"))
        ok("shapes with Extended collision off: refused", False, "built")
    except ValueError as e:
        ok("shapes with Extended collision off: refused", "Extended collision is off" in str(e), str(e))
    # without the editor's list: only the built-in six are known
    build_package.SHAPE_MODS = None
    p = level()
    rooms = paint(p, [(0, 0x17)])
    p["collision_shapes"] = [{"room": rooms[0], "code": 0x17, "mod": MINE, "shape": "pool-half"}]
    try:
        build_package.build(p, install=False, out_dir=os.path.join(scratch, "h"))
        ok("no list of mods: another mod's shape is refused", False)
    except ValueError as e:
        ok("no list of mods: another mod's shape is refused", "no game mod here has" in str(e), str(e))
    ok("chapterpack cleans a table", chapterpack.clean_shape_table([{"room": 1, "code": 0x10, "mod": MINE.upper(), "shape": "a"},
                                                                     {"room": 1, "code": 0x10, "mod": MINE, "shape": "b"},
                                                                     {"room": 1, "code": 0x0F, "mod": MINE, "shape": "c"},
                                                                     {"room": True, "code": 0x11, "mod": MINE, "shape": "d"},
                                                                     "x"]) == [{"room": 1, "code": 0x10, "mod": MINE, "shape": "a"}])
    # Play: the level's shape mods that are off go on for that run only (editor server's play_shape_mods)
    sys.path.insert(0, os.path.join(TOOLS, "editor"))
    import server  # noqa: E402

    class FakeMods:
        def __init__(self, kinds_ready):
            self.kinds_ready = kinds_ready

        def saved(self):
            return {"my-shapes": {"enabled": False}, "collision-shapes": {"enabled": True}}

        def list(self, cfg):
            return [{"id": "my-shapes", "title": "My shapes"}, {"id": "collision-shapes", "title": "Enhanced Level Editor Features"}]

        def hub_ready(self, fid):
            return self.kinds_ready

        def runs_feature(self, fid, cfg):
            return self.kinds_ready

    class FakeLoader:
        def __init__(self, ready):
            self.HODMODS = FakeMods(ready)

        def config(self):
            return {}

    real = (server.play_copy_project, server.mod_loader, server.shape_mods)
    try:
        server.play_copy_project = lambda stage: {"collision_shapes": [{"room": 1, "code": 0x17, "mod": MINE, "shape": "pool-half"}],
                                                  "needs_hodmods": ["collision-shapes"]}
        server.shape_mods = lambda: {MINE: {"id": "my-shapes", "title": "My shapes", "builtin": False, "shapes": {"pool-half"}}}
        server.mod_loader = lambda: FakeLoader(True)
        ids, notes = server.play_shape_mods("stage31_99")
        ok("Play: a shape mod that is off goes on for the run (one already on is left)", ids == ["my-shapes"] and
           any("Switched on for this Play only" in n and "My shapes" in n for n in notes) and not any("engine kinds" in n for n in notes),
           (ids, notes))
        server.mod_loader = lambda: FakeLoader(False)
        ids, notes = server.play_shape_mods("stage31_99")
        ok("… without a kinds proxy it stays off (the Mod Loader would refuse the start) and Play says the shapes act as "
           "other codes", ids == [] and any("can't run engine kinds" in n for n in notes), (ids, notes))
        server.play_copy_project = lambda stage: None
        ok("… no Play copy: nothing", server.play_shape_mods("stage31_99") == ([], []))
    finally:
        server.play_copy_project, server.mod_loader, server.shape_mods = real
    import inspect
    from modloader import hodmods as hm
    import importlib.util
    spec = importlib.util.spec_from_file_location("ml_for_shapes", os.path.join(TOOLS, "modloader", "modloader.py"))
    ml = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ml)
    ok("the Mod Loader's start takes a planned state (Play's mods for one run)",
       "saved" in inspect.signature(ml.start_setup).parameters and "saved" in inspect.signature(hm.Mods.before_start).parameters)
finally:
    shutil.rmtree(scratch, ignore_errors=True)

for what, good, detail in out:
    print(("PASS " if good else "FAIL ") + what + ("" if good or not detail else "  (%s)" % (detail,)))
failed = [o for o in out if not o[1]]
print("%d/%d passed" % (len(out) - len(failed), len(out)))
sys.exit(1 if failed else 0)
