"""Export of a level with more than 255 rooms (hodlib/roomids.py wired into build_package, T-le-room-id-reuse):
game ids 1-255 in the hit2 file, the rules R1-R5 on the exported cells, the shape table in game ids, the saved project
keeping its own room numbers, room_ids.json, the pause map in editor numbers; and a level of 255 rooms or fewer keeping
its cells exactly.

  .venv/Scripts/python.exe -I tools/hodlib/test_roomids_export.py
Builds into a temporary folder (install=False); needs projects/ch1_remake.json and the library; nothing else is written."""
import base64
import copy
import json
import os
import shutil
import sys
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "modloader"))
from hodlib import build_package as bp, kinds, roomids as ri  # noqa: E402
import make_hodmods  # noqa: E402
from modloader import modloader as ml  # noqa: E402
from hodlib.stage import Hit2  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(HERE))
FAILS = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        FAILS.append(what)


def base():
    p = json.load(open(os.path.join(ROOT, "projects", "ch1_remake.json"), encoding="utf-8"))
    p.setdefault("package", 40)
    p.setdefault("chapter", 20)
    return p


def b64(a):
    return base64.b64encode(np.ascontiguousarray(a).tobytes()).decode()


def wide_level(p, cols=30, rows=10, shape_rooms=()):
    """The level with its collision layer replaced by cols x rows rooms (numbers 1..cols*rows), floor row inside each."""
    w, h = p["width"], p["height"]
    cw, ch = w // cols, h // rows
    hit = np.zeros((h, w), np.uint32)
    for ry in range(rows):
        for rx in range(cols):
            r = ry * cols + rx + 1
            hit[ry * ch:(ry + 1) * ch, rx * cw:(rx + 1) * cw] = (r << 8)
            hit[(ry + 1) * ch - 1, rx * cw:(rx + 1) * cw] |= 3   # a floor row
    for r in shape_rooms:   # a half block (Extended collision default code 0x11) in the room's first cell
        ry, rx = divmod(r - 1, cols)
        hit[ry * ch + 1, rx * cw + 1] = (r << 8) | 0x11
    q = dict(copy.deepcopy(p))
    q.pop("hit", None)
    q["hit32"] = b64(hit.astype("<u4").reshape(-1))
    q["boss_room"] = 300
    q["boss_rooms_more"] = []
    q["collision_ext"] = bool(shape_rooms)
    return q, hit, (cw, ch)


def build(q):
    out = tempfile.mkdtemp()
    try:
        r = bp.build(copy.deepcopy(q), install=False, out_dir=out)
        return r, out
    except Exception:
        shutil.rmtree(out, ignore_errors=True)
        raise


def loader_table(pk, stage):
    """The shape table the Mod Loader reads from an editor install -> (collision_shapes.txt text, its error or None)."""
    ml.game_data_dir = lambda cfg: ""
    elef = make_hodmods.BUILTIN_UUIDS["collision-shapes"][""]
    plan = {"mods": [("collision-shapes", elef, "Enhanced Level Editor Features", kinds.legacy_block())],
            "feats": {"kinds": "HOD_KINDS"}, "notes": []}
    pkg = {"kind": "editor", "name": "HoDEditor_33", "title": "Editor", "stages": [{"stage": stage}], "folder": pk}
    try:
        got = ml._kinds_tables({"exe": None}, plan, [pkg], lambda f: True)
    except ml.chapterpack.PackError as e:
        return "", str(e)
    return got["texts"].get(kinds.FILES["collision_shapes"], ""), None


def table_text(pk, stage, rows):
    """The same text made from the install with a game-id table as its only one."""
    d = tempfile.mkdtemp()
    try:
        proj = json.load(open(os.path.join(pk, "editor_project.json")))
        proj.pop("collision_shapes_game", None)
        proj["collision_shapes"] = rows
        json.dump(proj, open(os.path.join(d, "editor_project.json"), "w"))
        return loader_table(d, stage)
    finally:
        shutil.rmtree(d, ignore_errors=True)


# 1. a level with 300 rooms
p = base()
q, hit_ed, (cw, ch) = wide_level(p, shape_rooms=(10, 290))
# (rows of its own, so the level keeps a table: rooms 10 and 290 use another block's shape for code 0x11)
q["collision_shapes"] = [{"room": n, "code": 0x11, "mod": bp.ELEF_UUID, "shape": bp.LEGACY_SHAPES[0x12]} for n in (10, 290)]
r, out = build(q)
try:
    pk = r["path"]
    stage = r["stage"]
    h2 = Hit2.parse(open(os.path.join(pk, "data", "stage", stage + "_hit.hit2"), "rb").read())
    game = np.array(h2.cells, np.uint32)
    gid = game >> 8
    check(int(gid.max()) <= 255 and int(gid.min()) >= 0, "hit2: every room id is 1-255 (max %d)" % gid.max())
    ids = json.load(open(os.path.join(pk, "data", "stage", stage + "_room_ids.json")))
    mp = {int(k): v for k, v in ids["rooms"].items()}
    check(not ids["identity"] and len(mp) == 300 and max(mp.values()) <= 255, "room_ids.json: 300 rooms mapped, not identity")
    ed = (hit_ed >> 8)
    check(all((gid[ed == r_] == mp[r_]).all() for r_ in mp), "the cells of every room carry its mapped id")
    check(int(mp[300]) in ids["own"] or 300 in ids["own"], "the boss room 300 has an id of its own")
    own_ids = [mp[o] for o in ids["own"]]
    check(len(set(own_ids)) == len(own_ids) and all(sum(1 for v in mp.values() if v == i) == 1 for i in own_ids),
          "rooms with an id of their own share it with nobody")
    conf = ri.conflicts(ri.room_geometry(ed.astype(np.uint32)))
    check(all(mp[a] != mp[b] for a in conf for b in conf[a]), "R1/R2: no two close rooms share an id")
    check(len(set(mp.values())) < 300, "ids are reused (%d ids for 300 rooms)" % len(set(mp.values())))
    # the collision codes other than shape codes are untouched
    lo_ed, lo_game = hit_ed & 0xFF, game & 0xFF
    plain = (lo_ed < 0x10) | (lo_ed > 0x1F)
    check((lo_ed[plain] == lo_game[plain]).all(), "plain collision codes are unchanged")
    # the shape cells: half blocks of rooms 10 and 290 keep their shape (code 0x11 or a renumbered one with a table row)
    man = r.get("collision_shapes") or []
    sh = [(t["room"], t["code"]) for t in man]
    cells = [(int(v) >> 8, int(v) & 0xFF) for v in game[(lo_ed >= 0x10) & (lo_ed <= 0x1F)]]
    check(len(cells) == 2 and all(c in sh or 0x11 <= c[1] <= 0x16 for c in cells), "shape cells keep a shape code in the game's table (%s)" % cells)
    saved = json.load(open(os.path.join(pk, "editor_project.json")))
    check(saved.get("hit32") and not saved.get("hit"), "the saved project keeps its own cells (hit32)")
    check(not saved.get("collision_shapes") or all(t["room"] in (10, 290) for t in saved["collision_shapes"]),
          "the saved project's shape rows are in editor room numbers")
    text, err = loader_table(pk, stage)
    check(err is None, "the Mod Loader takes the renumbered editor install (%s)" % err)
    check(bool(man) and text == table_text(pk, stage, man)[0] and "\nstage %s\n" % stage in text,
          "… with its shape rows in game ids, as the package's table")
    # (an install made before "collision_shapes_game": made again from the saved project and room_ids.json)
    ppath = os.path.join(pk, "editor_project.json")
    now = json.load(open(ppath))
    old = {k: v for k, v in now.items() if k != "collision_shapes_game"}
    json.dump(old, open(ppath, "w"))
    otext, oerr = loader_table(pk, stage)
    check(oerr is None and bool(text) and otext == text, "an older install loads the same table (%s)" % oerr)
    check(bp.installed_shape_table(pk, old) == now["collision_shapes_game"], "… the same rows as the build's")
    bare = {k: v for k, v in old.items() if k != "collision_shapes"}   # (six default blocks only: no table)
    check(bp.installed_shape_table(pk, bare) == [], "… and none for a level with the default blocks only")
    json.dump(now, open(ppath, "w"))
    check(os.path.exists(os.path.join(pk, "data", "stage", "map%s.dds" % stage[5:7 + 3])) or
          any(f.startswith("map") and f.endswith(".dds") for f in os.listdir(os.path.join(pk, "data", "stage"))),
          "the pause map is made")
finally:
    shutil.rmtree(out, ignore_errors=True)

# 2. more rooms than the budget allows: a clear error
p = base()
q, hit_ed, _ = wide_level(p, cols=30, rows=10)
q["boss_rooms_more"] = list(range(1, 33))
q["normal"]["spawners"] = list(q["normal"].get("spawners") or [])
w = p["width"]
many = [{"x1": 16 * x, "y1": 16 * y, "x2": 16 * x + 8, "y2": 16 * y + 8, "name": "sf_bor", "params": "0903000000000000",
         "tail": "0000000000000000"} for y in range(0, 150, 15) for x in range(0, w, 9)]   # a spawner (R4) in nearly every room
q["normal"]["spawners"] = many
try:
    r, out = build(q)
    shutil.rmtree(out, ignore_errors=True)
    check(False, "a level where nearly every room needs an id of its own: error")
except ValueError as e:
    check("id of their own" in str(e) or "game id" in str(e), "too many rooms with ids of their own: %s" % str(e)[:90])

# 3. a level of 255 rooms or fewer: the cells are the project's, no room_ids.json, and the saved project is as it was
p = base()
r, out = build(p)
try:
    h2 = Hit2.parse(open(os.path.join(r["path"], "data", "stage", r["stage"] + "_hit.hit2"), "rb").read())
    orig = np.frombuffer(base64.b64decode(p["hit"]), "<u2")
    check((np.array(h2.cells, np.uint16).reshape(-1) == orig).all(), "255 rooms or fewer: the exported cells are the project's, unchanged")
    check(not os.path.exists(os.path.join(r["path"], "data", "stage", r["stage"] + "_room_ids.json")), "… and no room_ids.json is written")
    saved = json.load(open(os.path.join(r["path"], "editor_project.json")))
    check("hit32" not in saved and saved["hit"] == p["hit"], "… and the saved project keeps its u16 cells")
finally:
    shutil.rmtree(out, ignore_errors=True)

# 4. the project's u16 and u32 forms read the same
a = ri.project_hit(base(), 270 * 152)
check(a.dtype == np.uint32 and (a.astype(np.uint16) == np.frombuffer(base64.b64decode(base()["hit"]), "<u2")).all(), "project_hit: u16 level -> u32 cells")

print("%d failure(s)" % len(FAILS))
sys.exit(1 if FAILS else 0)
