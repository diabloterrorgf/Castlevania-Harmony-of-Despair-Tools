"""Turn an editor project into an installable HoD content package.

Project JSON (written by the editor, see tools/editor/static/editor.js):
  name, package (1..99, unused by installed DLC), chapter, title, stage (stage name, e.g. "stage20_00")
  width, height                      size in 16 px cells
  tilesets                           list of library stage keys referenced by the layers
  fg, bg                             base64 little-endian u32 per cell: 0 = empty, else (tileset+1) << 24 | tile
  hit                                base64 little-endian u16 per cell: room << 8 | collision
  far                                library stage key whose parallax background to use
  bgm, bgm_boss, area (def u30), flag34 (def u34), boss_room   (bgm_boss "" = bosses keep the stage music;
                                     a cue imported into projects/music is shipped inside the package)
  normal, hard                       placements in the library stage.json format
  survival, survival_hard            optional Survival layer (same format): written as data/stage/survival_set.dat and
                                     survival_set_hard.dat, which make the package a Survival arena (survivalarena.py)

The package is written to game/content/.../00000002/HoDEditor_<NN> with its header, ready to play.
"""
import base64
import concurrent.futures
import glob
import json
import os
import re
import shutil
import struct
import tempfile
import threading
import uuid

import numpy as np
from PIL import Image

from . import chapterpack, customenemies, dds, library, music, musicpack, roomids, saveio, savemusic, toolcaps, txrc
from . import tilesets as tilesets_mod
from .arc import write_arc
from .stage import WIDE_FEATURE, WIDE_OVER, Enemy, Gimmick, Hit2, SetFile, Spawner, StageDef, g_px, is_wide, x_px, y_px
from . import ownwalls
from . import levelscript, musiczones, nextchapter, objheap, skeletons, stagetime, survivalarena, things, tilemap

CELL = 16
LANGS = ("de", "en", "es", "fr", "it", "ja")
SAVE_BACKUPS = os.path.join(library.ROOT, "work", "save_backups")   # (saves before Play/Install changed their music)
HEADER_TEMPLATE = "Pyramid_Map_Pack.pkg"   # preferred; any installed official DLC header works (same title id and licence layout)
HEADER_LICENSE = 0x01000000   # (the license mask as those headers hold it)


def _cells(b64, dtype, n):
    a = np.frombuffer(base64.b64decode(b64), dtype) if b64 else np.zeros(n, dtype)
    if a.size != n:
        raise ValueError("layer size %d != %d cells" % (a.size, n))
    return a


def compose_layer(cells, tilesets, w, h, lib_dir):
    """Paste tiles from the library atlases into one RGBA image."""
    out = np.zeros((h * CELL, w * CELL, 4), np.uint8)
    atlases = {}
    for idx in np.nonzero(cells)[0]:
        v = int(cells[idx])
        ts, tile = (v >> 24) - 1, v & 0xFFFFFF
        key = tilesets[ts]
        bg = bool(tile & 0x800000) and not key.startswith("custom:")
        tile &= 0x7FFFFF
        if (key, bg) not in atlases:
            atlases[key, bg] = np.asarray(Image.open(tilesets_mod.atlas_path(key, bg)).convert("RGBA"))
        a = atlases[key, bg]
        r, c = divmod(tile, 64)
        if (r + 1) * CELL > a.shape[0]:
            raise ValueError("tile %d is outside tileset %s (was it re-imported smaller?)" % (tile, key))
        y, x = divmod(idx, w)
        out[y * CELL:(y + 1) * CELL, x * CELL:(x + 1) * CELL] = a[r * CELL:(r + 1) * CELL, c * CELL:(c + 1) * CELL]
    return out


def far_size(w, h):
    """The px size of the far background made from a picture for a level of w x h cells. The game draws the whole picture over
    the whole screen and never moves it (sub_82593788, slot 4; draw layer 0), whatever its size: several of its own are 1920 x
    1080. A level over 512 cells a side gets that (its own size is too long for a picture, tilemap.too_long); a smaller one
    keeps the level's size, so that it looks as before."""
    return (1920, 1080) if tilemap.too_long(w * CELL, h * CELL) else (w * CELL, h * CELL)


def _nearest(n, to):
    """Which of n pixels in a row Pillow's resize to `to` pixels takes for each, by the nearest pixel."""
    return np.asarray(Image.fromarray(np.arange(n, dtype=np.int32)[None]).resize((to, 1), Image.NEAREST))[0]


def far_from_image(path, width, height, fit="tile", pixel_art=False):
    """A parallax background from any picture (a path, or a PIL image), of far_size.

    fit "tile": scale to the height and repeat across; "cover": scale and crop to fill.
    pixel_art: scale by the nearest pixel (a ROM's layer, hodlib/romtiles.py), not smoothed.
    """
    src = (path if isinstance(path, Image.Image) else Image.open(path)).convert("RGB")
    if pixel_art:   # (the pixels the lines below would give, picked one by one: only the result is as large as the level. Scaled whole and
        #             then cut, a wide room took 1.8 GB for 352 x 352 cells: too much for the app on a phone)
        s = max(width / src.width, height / src.height)
        w, h = (round(src.width * s), round(src.height * s)) if fit == "cover" else (max(1, round(src.width * height / src.height)), height)
        x, y = ((w - width) // 2, (h - height) // 2) if fit == "cover" else (0, 0)
        return np.asarray(src.convert("RGBA"))[_nearest(src.height, h)[y:y + height, None], np.resize(_nearest(src.width, w)[x:x + width], width)]
    if fit == "cover":
        s = max(width / src.width, height / src.height)
        im = src.resize((round(src.width * s), round(src.height * s)), Image.LANCZOS)
        x, y = (im.width - width) // 2, (im.height - height) // 2
        return np.asarray(im.crop((x, y, x + width, y + height)).convert("RGBA"))
    tile = src.resize((max(1, round(src.width * height / src.height)), height), Image.LANCZOS)
    out = Image.new("RGB", (width, height))
    for x in range(0, width, tile.width):
        out.paste(tile, (x, 0))
    return np.asarray(out.convert("RGBA"))


# Enemy strength: the six floats after the player starts in a set file, which the game multiplies enemy stats by
# (sub_82240538 through sub_825928D0): HP, attack, defence of ordinary enemies, then the same three of bosses. The
# game's stages give Hard about 4x (Chapter 1's Hard below); a level without values of its own gets these.
# Extended collision (docs/research/COLLISION_SHAPES.md): the cell codes of the half and quarter blocks, and the
# built-in game mod that runs them.
EXT_CODES = (0x11, 0x12, 0x13, 0x14, 0x15, 0x16)
COLLISION_SHAPES_MOD = "collision-shapes"
# (cells: online positions are u16 tenths of a pixel and wrap at 6553.6 px, 409.6 cells; a level longer than this on an
# axis needs Enhanced Level Editor Features, which turns on the HoD proxy's wide-maps fix; editor.js WRAP_CELLS)
WRAP_CELLS = 409


def wide_level(project):
    """Whether a level is longer than WRAP_CELLS cells on an axis (it needs Enhanced Level Editor Features online)."""
    try:
        return max(int(project.get("width") or 0), int(project.get("height") or 0)) > WRAP_CELLS
    except (TypeError, ValueError):
        return False


# Hidden warp mirrors (the level editor's Behaviour setting on warpMirror): word 3 = HIDDEN_WARP_MAGIC ("HIDE"), _AUTO
# ("AUTO": warps on entry, no RT, first end only) or _DOOR ("DOOR": the prompt reads "Enter"), which the game never
# reads; Enhanced Level Editor Features declares these tags (gimmick_tags, spec v0.28 D) and its engine kind skips
# their drawing and runs the other two, so a level with one needs that mod. "hidden-warp" was a feature id of it,
# written by levels built 2026-11-29/30: kept as an alias (chapterpack.NEEDABLE_HODMODS), never written now.
HIDDEN_WARP_FEATURE = "hidden-warp"
# Custom collision shapes (spec v0.28 C, plan COMPILED_MODS_TO_LUA_PLAN.md 8.5/8.8): a game mod's shapes, known as
# (mod UUID, shape id). A cell holds a code in SHAPE_CODES in its low byte and its room in the high byte; the level's
# table collision_shapes [{room, code, mod, shape}] says which shape each (room, code) is, and goes into the chapter.
# A code with no row is Enhanced Level Editor Features' shape of that default code (LEGACY_SHAPES: levels made before
# tables). SHAPE_MODS, set by the editor's server, gives the shapes this PC has: () -> {mod uuid: {"id", "title",
# "builtin", "shapes": {shape id, ...}}}; without it (tests, tools) only the built-in mod's six are known.
SHAPE_CODES = range(0x10, 0x20)   # (0x10 too: no game stage uses it, kinds.py K1a scan)
ELEF_UUID = "0269e513-dc78-5ec0-896b-21ec5404af07"   # (Enhanced Level Editor Features, id COLLISION_SHAPES_MOD)
LEGACY_SHAPES = {0x11: "half-left", 0x12: "half-right", 0x13: "quarter-top-left", 0x14: "quarter-top-right",
                 0x15: "quarter-bottom-left", 0x16: "quarter-bottom-right"}
SHAPE_MODS = None
_SHAPE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}\Z")
_UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\Z")
HIDDEN_WARP_MAGIC = 0x48494445
HIDDEN_WARP_AUTO = 0x4155544F
HIDDEN_WARP_DOOR = 0x444F4F52
HIDDEN_WARP_SWON = 0x53574F4E   # ("SWON": off until the gimmick it is linked under sends it on, ENEMY_GATES.md)
HIDDEN_WARP_MAGICS = (HIDDEN_WARP_MAGIC, HIDDEN_WARP_AUTO, HIDDEN_WARP_DOOR, HIDDEN_WARP_SWON)


def hidden_warps(project):
    """How many of the level's warp mirrors (both modes) are hidden (any of HIDDEN_WARP_MAGICS)."""
    n = 0
    for mode in survivalarena.PLACEMENT_MODES:
        for g in (project.get(mode) or {}).get("gimmicks") or []:
            if not isinstance(g, dict) or str(g.get("name") or "").lstrip("+") != "warpMirror":
                continue
            try:
                b = bytes.fromhex(g.get("params") or "")
            except ValueError:
                continue
            n += len(b) >= 16 and int.from_bytes(b[12:16], "big") in HIDDEN_WARP_MAGICS
    return n
def walls_room_notes(project, hit, w, h):
    """Notes for cloned enemies that fly by default (enemyclone.flies_alone) and say `walls on` in their AI, placed
    where the space around their start is smaller than the body box "walls on" gives them (enemyclone.FLY_BOX): the
    AI engine's box check then gives no box until the enemy reaches room for one, and it flies through walls until
    then (hodai_engine.cpp lift_step; found with a Gaibon under a low ceiling, 2026-12-05). The space: from the start
    cell, up to the first cell with a ceiling bit (code & 2), down to the first with a floor bit (code & 1), left and
    right to the first with a wall bit (code & 2). Only the start is looked at (the AI may say it elsewhere)."""
    from . import enemyclone
    import re
    custom = {e.get("id"): e for e in project.get("custom_enemies") or [] if isinstance(e, dict)}
    notes, seen = [], set()
    code = lambda cx, cy: int(hit[cy * w + cx]) & 0xFF if 0 <= cx < w and 0 <= cy < h else 3
    for mode in ("normal", "hard"):
        for p in (project.get(mode) or {}).get("enemies") or []:
            name = str(p.get("name") or "")
            e = custom.get(name[1:]) if name.startswith("@") else None
            ai = (e or {}).get("ai") or {}
            if not e or not re.search(r"^\s*walls\s+on\b", str(ai.get("script") or ""), re.M):
                continue
            base = e.get("base")
            # (an "original" copy installs no AI; only DLC clones get the engine's box: FLY_BOX)
            if ai.get("mode") == "original" or not str(base or "").startswith("DLL_") \
                    or not enemyclone.flies_alone(base, ai.get("mode") or "replace"):
                continue
            try:
                x, y = x_px(int(p.get("x", 0))), y_px(int(p.get("y", 0)))
            except (TypeError, ValueError):
                continue
            cx, cy = x // CELL, y // CELL
            if (name, cx, cy) in seen or not (0 <= cx < w and 0 <= cy < h):
                continue
            seen.add((name, cx, cy))
            try:   # (a clone of its own size: its body box scaled the same, spritescale.scale_box)
                size = float(((e.get("art") or {}).get("scale")) or 1.0)
            except (TypeError, ValueError, AttributeError):
                size = 1.0
            l, t, r, b = enemyclone.fly_box(base, size)
            up = cy
            while up > 0 and not code(cx, up - 1) & 2:
                up -= 1
            down = cy
            while down < h - 1 and not code(cx, down + 1) & 1:
                down += 1
            left = cx
            while left > 0 and not code(left - 1, cy) & 2:
                left -= 1
            right = cx
            while right < w - 1 and not code(right + 1, cy) & 2:
                right += 1
            tall, wide = (down - up + 1) * CELL, (right - left + 1) * CELL
            if tall < b - t or wide < r - l:
                notes.append("%s (x %d, y %d) says `walls on`, but its body (%d x %d px) doesn't fit in the space "
                             "where it starts (%d x %d px): it gets no walls until it reaches room for its body, and "
                             "flies through walls until then" % (e.get("name") or name[1:], x, y, r - l, b - t, wide,
                                                                 tall))
    return notes


def shape_table(project):
    """The level's shape table cleaned: [{"room", "code", "mod", "shape"}] sorted by (room, code), each (room, code)
    once; [] when it has none."""
    out = {}
    rows = project.get("collision_shapes")
    for r in (rows if isinstance(rows, list) else [])[:(roomids.MAX_EDITOR_ROOM + 1) * 16]:
        if not isinstance(r, dict):
            continue
        room, code, mod, shape = r.get("room"), r.get("code"), str(r.get("mod") or "").lower(), r.get("shape")
        if not (isinstance(room, int) and not isinstance(room, bool) and 0 <= room <= roomids.MAX_EDITOR_ROOM
                and isinstance(code, int) and not isinstance(code, bool) and code in SHAPE_CODES and _UUID_RE.match(mod)
                and isinstance(shape, str) and _SHAPE_ID_RE.match(shape)):
            continue
        out.setdefault((room, code), {"room": room, "code": code, "mod": mod, "shape": shape})
    return [out[k] for k in sorted(out)]


CELL_SHAPE_CODE = 0x10   # (a per-cell shape's code in the editor and the game, OPENHOD_LIMITS.md §5.3)


def cell_shapes(project, hit_ed):
    """The level's per-cell shapes (OpenHoD, more than 16 shapes in a room; OPENHOD_LIMITS.md §5.3): {cell index: (mod,
    shape)} from its collision_shape_cells [[index, mod uuid, shape id]], each counted only while its cell's code is
    CELL_SHAPE_CODE (hit_ed: the editor cells, room << 8 | code); {} when it has none."""
    out = {}
    rows = project.get("collision_shape_cells")
    n = len(hit_ed)
    for r in rows if isinstance(rows, list) else []:
        if not (isinstance(r, list) and len(r) == 3 and isinstance(r[0], int) and not isinstance(r[0], bool)
                and 0 <= r[0] < n and isinstance(r[1], str) and _UUID_RE.match(r[1].lower())
                and isinstance(r[2], str) and _SHAPE_ID_RE.match(r[2])):
            continue
        if int(hit_ed[r[0]]) & 0xFF == CELL_SHAPE_CODE:
            out.setdefault(r[0], (r[1].lower(), r[2]))
    return out


def _shape_mods():
    if SHAPE_MODS:
        try:
            got = SHAPE_MODS()
            if got:
                return got
        except Exception:  # noqa: BLE001  (the Mod Loader's list can't be read: the built-in six only)
            pass
    return {ELEF_UUID: {"id": COLLISION_SHAPES_MOD, "title": "Enhanced Level Editor Features", "builtin": True,
                        "shapes": set(LEGACY_SHAPES.values())}}


def apply_room_ids(project, hit_ed, w, h, cells=None):
    """(game cells (u16: game id << 8 | code), the project whose shape table collision_shapes() reads, roomids.Assignment) for the level's cells
    `hit_ed` (u32, editor room << 8 | code). Up to 255 rooms numbered 255 or less: the cells as they are, the project
    unchanged. Otherwise the rooms get game ids (roomids.assign) and the shape table is made again in game ids; the
    per-cell shapes' cells (cells: their indices) keep CELL_SHAPE_CODE."""
    rooms2d = (hit_ed >> 8).reshape(h, w)
    top = int(hit_ed.max(initial=0)) >> 8
    if top <= roomids.MAX_GAME_ROOMS:
        return hit_ed.astype("<u2"), project, roomids.Assignment({}, True, set())
    rows = {(r["room"], r["code"]): (r["mod"], r["shape"]) for r in shape_table(project)}
    legacy = {c: (ELEF_UUID, s) for c, s in LEGACY_SHAPES.items()}
    special = roomids.special_rooms(project, rooms2d)
    asg = roomids.assign(rooms2d, special, roomids.room_shape_keys(hit_ed, rows, legacy))
    game, table = roomids.to_game(hit_ed, asg.mapping, rows, legacy, cells)
    project = dict(project)
    project["collision_shapes"] = table
    return game, project, asg


def installed_shape_table(folder, project):
    """The game-id shape table of an editor install made before "collision_shapes_game" was saved: its saved project
    holds the editor's room numbers, data/stage/<stage>_room_ids.json the mapping, and the table is made again as the
    build made it. None when the install has no mapping (its rooms kept their numbers) or it can't be read."""
    try:
        paths = sorted(glob.glob(os.path.join(glob.escape(folder), "data", "stage", "*_room_ids.json")))
        if not paths:
            return None
        with open(paths[0], encoding="utf-8") as f:
            mapping = {int(k): int(v) for k, v in json.load(f)["rooms"].items()}
        hit_ed = roomids.project_hit(project, int(project["width"]) * int(project["height"]))
        rows = {(r["room"], r["code"]): (r["mod"], r["shape"]) for r in shape_table(project)}
        legacy = {c: (ELEF_UUID, s) for c, s in LEGACY_SHAPES.items()}
        cells = cell_shapes(project, hit_ed)
        game, table = roomids.to_game(hit_ed, mapping, rows, legacy, cells)
        return collision_shapes(dict(project, collision_shapes=table), game, cells)["table"] or []
    except (OSError, KeyError, TypeError, ValueError, AttributeError, IndexError):
        return None


def collision_shapes(project, hit, cells=None):
    """What the level's custom shapes need: {"cells": n, "table": rows for the chapter, or None when every shape is
    Enhanced Level Editor Features' at its default code (a level as before tables, which keeps no table),
    "mods": {mod uuid: {"id", "title", "builtin"}}, "missing": ["<shape id> (mod <uuid>)", ...]}.
    cells: the per-cell shapes {cell index: (mod, shape)} (cell_shapes): counted, and their mods needed, too."""
    cells = cells or {}
    rows = {(r["room"], r["code"]): r for r in shape_table(project)}
    hit = np.asarray(hit)
    lo = hit & 0xFF
    sel = (lo >= SHAPE_CODES.start) & (lo < SHAPE_CODES.stop)
    if cells:   # (a per-cell shape's cell reads its own entry, never its room's row)
        sel = sel.copy()
        sel[np.fromiter(cells, np.int64, len(cells))] = False
    used = {}
    for v, n in zip(*np.unique(hit[sel], return_counts=True)):
        room, code = int(v) >> 8, int(v) & 0xFF
        r = rows.get((room, code))
        if r is None and code in LEGACY_SHAPES:
            r = {"room": room, "code": code, "mod": ELEF_UUID, "shape": LEGACY_SHAPES[code]}
        if r is not None:
            used[(room, code)] = (r, int(n))
    table = [used[k][0] for k in sorted(used)]
    if all(r["mod"] == ELEF_UUID and LEGACY_SHAPES.get(r["code"]) == r["shape"] for r in table):
        table = None
    known = _shape_mods()
    mods, missing = {}, []
    for r, _n in list(used.values()) + [({"mod": m, "shape": s}, 1) for m, s in sorted(set(cells.values()))]:
        m = known.get(r["mod"])
        if m is None or r["shape"] not in (m.get("shapes") or ()):
            what = "%s (mod %s)" % (r["shape"], r["mod"])
            if what not in missing:
                missing.append(what)
            continue
        mods[r["mod"]] = {"id": m.get("id") or "", "title": m.get("title") or "", "builtin": bool(m.get("builtin"))}
    return {"cells": sum(n for _r, n in used.values()) + len(cells), "table": table, "mods": mods,
            "missing": sorted(missing)}


STRENGTH_DEFAULT = {"normal": (1.0, 1.0, 1.0, 1.0, 1.0, 1.0), "hard": (4.0, 4.0, 1.0, 2.75, 4.0, 2.0)}


def needed_game_mods(project):
    """The built-in game mods (other than Extended collision) a level needs, sorted: the mods of the custom enemies it
    places from a game mod (base "mod:<mod id>/<enemy>", CATACOMBS_PORT.md L2/L7) and of the mod items its chests,
    placed items and other gimmicks with an item (items.gimmick_items) give, and its placed custom enemies drop (their
    common and rare drops and souls: items.enemy_items). items.mod_item_owners says whose: an id the game or an
    official DLC already has is nobody's. The mods of the item-slot items in the level's item map (levelrefs; by
    their UUIDs, at their ids on this PC) are needed too, when they come with the tools (this release's Mod Loader
    matches only those by id; a mod the player adds is named in needs_mods only)."""
    from . import levelrefs
    used = customenemies.placed_ids(project)
    placed = [c for c in project.get("custom_enemies") or [] if isinstance(c, dict) and c.get("id") in used]
    mods = set(customenemies.mod_ids(placed))   # (the tools' own mods: one a player adds is named in needs_mods)
    from . import items
    owners = items.mod_item_owners()
    if owners:   # (the game's tables only then: an id the game or an official DLC has is nobody's, as with have=)
        try:
            have = {it["id"] for it in items.catalog()}
        except Exception:  # noqa: BLE001  (no game data here: only the mods' own claims)
            have = set()
        owners = {k: v for k, v in owners.items() if k not in have}
    if owners:
        for mode in survivalarena.PLACEMENT_MODES:
            for g in (project.get(mode) or {}).get("gimmicks") or []:
                mods |= {owners.get(i) for i in items.gimmick_items(g)}
        for c in placed:
            mods |= {owners.get(i) for i in items.enemy_items(c)}
    mods |= set(levelrefs.needs_ids(levelrefs.needs_refs([], more=levelrefs.item_mods(
        levelrefs.clean_map(project.get("item_slots"))))[0]))   # (a mod the player adds: needs_mods only, never here)
    return sorted(m for m in mods if m)


def mod_boss_problem(project):
    """'' or why the level can't be built: a difficulty places more than one boss from a game mod for one session
    (solo or co-op; CATACOMBS_PORT.md L3: a game mod's boss is the stage's boss, one per stage). The editor's
    stageLimits says the same; this is the build's own check (an imported or hand-made project)."""
    bosses = {}
    for c in project.get("custom_enemies") or []:
        if isinstance(c, dict) and customenemies.is_mod_base(c.get("base")) and isinstance(c.get("id"), str):
            try:
                k = customenemies.read_mod_enemy(c["base"], need_module=False)
                if k["boss"]:
                    bosses["@" + c["id"]] = c.get("name") or k["title"]
            except customenemies.CustomEnemyError:   # (no kit here: said by the custom enemies' own check)
                continue
    if not bosses:
        return ""
    for mode in survivalarena.PLACEMENT_MODES:   # (a Survival set file is a stage of its own too)
        placed = []
        for e in (project.get(mode) or {}).get("enemies") or []:
            if isinstance(e, dict) and str(e.get("name")) in bosses:
                try:
                    placed.append((bosses[str(e["name"])], int(e.get("y") or 0)))
                except (TypeError, ValueError):   # (a hand-edited project)
                    return ("%s mode places %s with a y that isn't a whole number (%r): fix it in the project"
                            % (mode, bosses[str(e["name"])], e.get("y")))
        for sess, skip in (("solo", 0x4000), ("co-op", 0x8000)):
            names = [n for n, y in placed if (y & 0xC000) != skip]
            if len(names) > 1:
                return ("%s mode places %d bosses from game mods (%s) for %s play: a stage has one such boss (keep one)"
                        % (mode, len(names), ", ".join(sorted(set(names))), sess))
    return ""


def strength_floats(p, mode="normal"):
    """A placements block's enemy strength as the set file's 24 bytes (its own values, or the mode's default)."""
    h = p.get("player_floats") or ""
    try:
        b = bytes.fromhex(h)
    except (TypeError, ValueError):   # (not text, or not hex: the default)
        b = b""
    if len(b) != 24 or not all(0.0 < v <= 100.0 for v in struct.unpack(">6f", b)):
        b = struct.pack(">6f", *STRENGTH_DEFAULT["hard" if mode == "hard" else "normal"])
    return b


# Gimmicks that keep their points as 16-bit halves (sub_82398B60, sub_8239BEB8): the params word their (x, y) pairs start
# at, all stage pixels. In a stage with the 32-bit table the game reads those halves without a sign.
HALF_POINTS = {"magnetHook": 0, "moveFloor": 5, "moveFloor2": 5}


def check_half_points(gimmicks):
    """ValueError on a hook's or moving floor's point left of or above a level with the 32-bit table: it would stand
    65536 px away there. (A magnet hook keeps its own place the same way.)"""
    for g in gimmicks:
        first = HALF_POINTS.get(str(g["name"]).lstrip("+"))
        if first is None:
            continue
        b = bytes.fromhex(g["params"])
        words = struct.unpack(">%di" % (len(b) // 4), b[:len(b) // 4 * 4])
        at = g_px(g["x"]), g_px(g["y"])
        pts = [words[k:k + 2] for k in range(first, len(words) - 1, 2)] + ([at] if first == 0 else [])
        for x, y in pts:
            if not (0 <= x <= 0xFFFF and 0 <= y <= 0xFFFF):
                raise ValueError("%s at (%d, %d) has a point at (%d, %d): in a level over %d cells a side every point of "
                                 "it must be inside the level" % (g["name"], *at, x, y, WIDE_OVER))


def make_set(p, mode="normal", wide=False):
    """A layer's set file; wide: with the 32-bit table of its places (stage.is_wide: a level over 512 cells a side)."""
    if wide:
        check_half_points(p["gimmicks"])
    sf = SetFile(wide=wide)
    sf.players = [tuple(x) for x in p["players"]]
    sf.player_floats = strength_floats(p, mode)
    sf.spawners = [Spawner(s["x1"], s["y1"], s["x2"], s["y2"], s["name"], bytes.fromhex(s["params"]),
                           bytes.fromhex(s.get("tail", "00" * 8))) for s in p["spawners"]]
    sf.enemies = [Enemy(e["x"], e["y"], e["name"], e.get("flags", 0), bytes.fromhex(e["params"])) for e in p["enemies"]]
    sf.gimmicks = [Gimmick(g["x"], g["y"], g["name"], bytes.fromhex(g["params"]), bytes.fromhex(g.get("mid", "00" * 10)),
                           int(g.get("flags", 0))) for g in p["gimmicks"]]
    return sf.serialize()


def minimap_image(hit, w, h, boss_room, more_rooms=()):
    """The pause-menu map as a PIL image: parchment with one box per room (boss room in red; more_rooms: more rooms
    painted red, the level's "boss_rooms_more", e.g. decoys or several bosses: the marker stays on boss_room).

    Returns (image, boss marker (x, y), {room id: (x0, y0, x1, y1)}, (ox, oy, scale)) in the 511x399 map's
    pixels; a map pixel (px, py) shows level cell ((px - ox) / scale, (py - oy) / scale).
    """
    W, H = 511, 399
    rooms = hit >> 8
    margin = 40
    scale = min((W - 2 * margin) / w, (H - 2 * margin) / h)
    ox, oy = (W - w * scale) / 2, (H - h * scale) / 2
    img = Image.new("RGB", (W, H), (150, 112, 62))
    px = np.asarray(img).astype(np.int16).copy()
    noise = np.random.default_rng(7).integers(-18, 18, (H, W, 1))
    px = np.clip(px + noise, 0, 255).astype(np.uint8)
    img = Image.fromarray(px)
    from PIL import ImageDraw
    d = ImageDraw.Draw(img)
    marker = (W // 2, H // 2)
    boxes = {}
    for rid in sorted(set(np.unique(rooms).tolist()) - {0}):
        ys, xs = np.nonzero(rooms.reshape(h, w) == rid)
        x0, y0 = ox + xs.min() * scale, oy + ys.min() * scale
        x1, y1 = ox + (xs.max() + 1) * scale, oy + (ys.max() + 1) * scale
        fill = (170, 50, 40) if rid == boss_room or rid in more_rooms else (110, 92, 70)
        d.rectangle([x0, y0, x1, y1], fill=fill, outline=(90, 20, 15), width=2)
        boxes[rid] = (round(x0), round(y0), round(x1), round(y1))
        if rid == boss_room:
            marker = (int((x0 + x1) / 2), int((y0 + y1) / 2))
    return img, marker, boxes, (ox, oy, scale)


def more_boss_rooms(v):
    """A level's boss_rooms_more: room numbers 1-65535 (a list, or a text "3, 5"), each once, at most 32."""
    if isinstance(v, str):
        v = re.findall(r"\d+", v)
    out = []
    for r in v if isinstance(v, list) else []:
        try:
            r = int(r)
        except (TypeError, ValueError):
            continue
        if 1 <= r <= roomids.MAX_EDITOR_ROOM and r not in out:
            out.append(r)
    return out[:32]


def make_minimap(hit, w, h, boss_room, template_path, more_rooms=()):
    """511x399 A1R5G5B5 minimap DDS bytes + boss marker."""
    img, marker, _, _ = minimap_image(hit, w, h, boss_room, more_rooms)
    rgba = np.asarray(img.convert("RGBA")).astype(np.uint16)
    v = (0x8000 | (rgba[..., 0] >> 3) << 10 | (rgba[..., 1] >> 3) << 5 | (rgba[..., 2] >> 3)).astype(">u2")
    header = open(template_path, "rb").read(128)
    return header + v.tobytes(), marker


STAGE_RE = re.compile(r"^stage[0-9A-Za-z_]{1,10}\Z")      # file stem; the def's 16-byte field keeps a NUL
KEY_RE = re.compile(r"^(stage\w{1,16}|custom:[A-Za-z0-9_\-]{1,48})\Z")


def _num(project, key, default):
    v = project.get(key)
    return default if v is None or v == "" else int(v)


def _installed_project(folder):
    try:
        return json.load(open(os.path.join(folder, "editor_project.json")))
    except (OSError, ValueError):
        return {}


def _same_project(installed, project, strict=False):
    """Editor projects carry a stable id (survives renames); older installs only have the name, which only
    counts when not strict (strict: removing *other* packages needs a matching id)."""
    if installed.get("id") and project.get("id"):
        return installed["id"] == project["id"]
    # Installs from before ids: matched by the names this level had (the editor records the name of a level it
    # opened without an id); strict (removing other packages) never matches a merely equal current name.
    names = set(project.get("former_names") or []) | (set() if strict else {project.get("name")})
    return bool(installed.get("name")) and installed.get("name") in names


_INSTALL_LOCK = threading.Lock()      # one install at a time: they share game/content and the stage list


def installed_cues(skip_folder=None):
    """Sound banks in every installed content package folder except `skip_folder`: lower-case name -> the sound
    folder that has it."""
    out = {}
    for folder in glob.glob(os.path.join(glob.escape(library.CONTENT), "*")):
        name = os.path.basename(folder)
        if name == skip_folder or name.endswith(".old") or name.startswith("hodmod_") or not os.path.isdir(folder):
            continue
        if not glob.glob(os.path.join(glob.escape(folder), "000info", "package*.dat")):   # (as the mod loader counts packages)
            continue
        if _installed_project(folder).get("id") == chapterpack.EDITOR_TEST_ID:   # (other Play copies go when it is built)
            continue
        sound = os.path.join(folder, "data", "sound")
        for f in os.listdir(sound) if os.path.isdir(sound) else []:
            if f.lower().endswith(".xsb"):
                out.setdefault(os.path.splitext(f)[0].lower(), sound)
    return out


def music_elsewhere(project, skip_folder=None):
    """The imported tracks of a level (stage and boss music, music zones) that another installed package has already:
    Play leaves them out of its copy (a bank name can be in the game once). Only when that is the same import, else Play
    would play the old one: then ValueError."""
    have, out = installed_cues(skip_folder=skip_folder), []
    in_packs = {t["cue"].lower() for t in musicpack.installed_tracks(library.CONTENT)}   # (stay in their pack)
    for cue, _, xsb, xwb in music.package_tracks([c for c in [project.get("bgm"), project.get("bgm_boss")] +
                                                  [music.current_cue(c) for c in musiczones.cues(musiczones.project_zones(project))]
                                                  if c and c.lower() not in in_packs]):
        where = have.get(cue.lower())
        if where and not same_banks(where, cue, xsb, xwb):
            raise ValueError("the music %s is also installed in %s, as another version than the one in your "
                             "music library (a bank name can be in the game once): Install that level again, "
                             "or take it out in the mod loader, then Play"
                             % (cue, os.path.basename(os.path.dirname(os.path.dirname(where)))))
        if where:
            out.append(cue)
    return out


def same_banks(sound_dir, cue, xsb, xwb):
    """Whether `sound_dir` holds this track's banks byte for byte (the same import, not an older one)."""
    files = {f.lower(): os.path.join(sound_dir, f) for f in os.listdir(sound_dir)} if os.path.isdir(sound_dir) else {}
    for src, ext in ((xsb, ".xsb"), (xwb, ".xwb")):
        other = files.get(cue.lower() + ext)
        if not other or os.path.getsize(other) != os.path.getsize(src):
            return False
        with open(src, "rb") as a, open(other, "rb") as b:
            while True:
                x, y = a.read(1 << 20), b.read(1 << 20)
                if x != y:
                    return False
                if not x:
                    break
    return True


def editor_installs_of(project):
    """This level's installs from before the mod loader did the installing (HoDEditor_NN with its id; never Play's
    copy): [(folder, package, chapter)]."""
    out = []
    for folder in _editor_folders():
        other = _installed_project(folder)
        if other.get("id") != chapterpack.EDITOR_TEST_ID and _same_project(other, project, strict=True):
            out.append((folder, int(other.get("package") or 0), int(other.get("chapter") or 0)))
    return out


def remove_editor_folder(folder):
    gone = "%s.%s.old" % (folder, uuid.uuid4().hex[:6])
    try:   # (retried: the Mod Loader's poll or a virus scanner may be reading its files for a moment)
        chapterpack.retry(os.rename, folder, gone)
    except OSError as e:
        raise ValueError("the game is using %s: close the game first (%s)" % (os.path.basename(folder), e.strerror or e))
    shutil.rmtree(gone, ignore_errors=True)
    header = os.path.join(os.path.dirname(os.path.dirname(folder)), "Headers", "00000002", os.path.basename(folder) + ".header")
    try:   # (a header without its folder is harmless: the game lists no package for it)
        if os.path.exists(header):
            chapterpack.retry(os.remove, header)
    except OSError:
        pass


def _editor_folders():
    """Installed editor packages (never the .old backups a swap leaves behind)."""
    return [f for f in glob.glob(os.path.join(glob.escape(library.CONTENT), "HoDEditor_*"))
            if os.path.isdir(f) and not f.endswith(".old")]


def dlc_not_unpacked():
    """Whether the game is an OpenHoD copy that has DLC files in its dlc folder and none unpacked: it unpacks them and
    writes their headers at its first start (the fork's src/dlc.cpp InstallDlcPackages)."""
    from . import enemyproxy, gamepaths
    exe = toolcaps.tool_exe()   # (the Mod Loader's: the game of its Settings, which may be newer than library.PATHS)
    exe = exe and (gamepaths.game_exe(exe) or exe)
    if not exe or not enemyproxy.is_fork(exe) or library.official_folders():
        return False
    try:
        with os.scandir(os.path.join(os.path.dirname(exe), "dlc")) as d:
            return any(f.is_file() for f in d)
    except OSError:
        return False


def own_header():
    """A marketplace header of the tools' own, 332 bytes as the game's runtime writes them for a DLC it unpacks (rexglue
    src/xam/content_manager.cpp WriteContentHeaderFile: XCONTENT_AGGREGATE_DATA, then the license mask), without a name
    or a file name: whoever takes a template writes those two."""
    h = bytearray(332)
    struct.pack_into(">II", h, 0, 1, 2)               # the hard disk, marketplace content
    struct.pack_into(">I", h, 320, 0x58410A7A)        # the game's title id
    struct.pack_into(">I", h, 328, HEADER_LICENSE)
    return bytes(h)


def header_template(hdr_dir):
    """A marketplace header to base a level's on: the preferred one, else any official DLC's (header files are named
    after each player's own package files), else on OpenHoD one of the tools' own (own_header), so that nobody needs an
    official DLC for a level or a mod."""
    p = os.path.join(hdr_dir, HEADER_TEMPLATE + ".header")
    if os.path.exists(p) and os.path.getsize(p) == 332:
        return p
    for f in library.official_folders():
        p = os.path.join(hdr_dir, os.path.basename(f) + ".header")
        if os.path.exists(p) and os.path.getsize(p) == 332:
            return p
    from . import enemyproxy, gamepaths
    try:   # (the Mod Loader's folders, when library's are another game's)
        found = sorted(f for f in os.listdir(hdr_dir) if f.endswith(".header") and gamepaths.is_official(f[:-7]))
    except OSError:
        found = []
    for f in found:
        if os.path.getsize(os.path.join(hdr_dir, f)) == 332:
            return os.path.join(hdr_dir, f)
    if dlc_not_unpacked():
        raise ValueError("start the game once first: OpenHoD unpacks its DLC at its first start, and installing a level "
                         "waits for that. Then install again")
    exe = toolcaps.tool_exe()
    if exe and enemyproxy.is_fork(gamepaths.game_exe(exe) or exe):
        p = os.path.join(gamepaths.loader_data(), "package_header.bin")
        try:
            with open(p, "rb") as f:
                if f.read() == own_header():
                    return p
        except OSError:
            pass
        try:
            os.makedirs(os.path.dirname(p), exist_ok=True)
            tmp = "%s.%d.%d.tmp" % (p, os.getpid(), threading.get_ident())
            with open(tmp, "wb") as f:
                f.write(own_header())
            os.replace(tmp, p)
        except OSError as e:
            raise ValueError("%s can't be written: %s" % (p, e)) from None
        return p
    raise ValueError("no official DLC header found in %s: installing a level needs at least one official DLC "
                     "installed (any of them)" % hdr_dir)

def build(project, lib_dir=None, install=True, out_dir=None, shared=False):
    """shared: the package goes into a file for other people (customenemies.write_recipe)."""
    # (references by UUID, UUID_IDENTITY_DESIGN C5: game mod enemies' bases from their UUIDs, item-slot items' words at
    # this PC's numbers, the item map made again; on a copy)
    from . import gamepieces, levelrefs
    gone = []
    project, ref_notes = levelrefs.prepare(gamepieces.without_absent(gamepieces.fill(project), gone))   # (a level file as it is may only name its parts of the game)
    wrong = tilesets_mod.rom_troubles(project)
    if wrong:   # (never built with other tiles than the author painted)
        raise ValueError(". ".join(wrong))
    from . import scriptenemies
    project = levelrefs.complete(project)   # (its enemies made from scratch, whole: from the library)
    zones = [dict(z, cue=music.current_cue(z["cue"])) for z in musiczones.project_zones(project, strict=True)]
    playable, music_notes = music.without_menu_music(dict(project, bgm=music.current_cue(project.get("bgm")),
                                                          bgm_boss=music.current_cue(project.get("bgm_boss")), music_zones=zones))
    r = _build_locked(playable, lib_dir, install, out_dir, shared)
    r["warnings"] = list(r.get("warnings") or []) + [n for n in gone + music_notes + ref_notes + scriptenemies.let_go_missing(project) if n not in (r.get("warnings") or [])]
    return r


def table_notes(stage, boss_rows, boss_rooms, level_rooms):
    """What of a level's boss rules and boss rooms the game leaves out, in words ([] for nothing): more than its tables
    hold by itself, or boss rooms whose room isn't in the level (level_rooms: how many the level lists)."""
    from . import bossrooms, bossrules, toolcaps
    out, rows, rooms, caps = [], {}, {}, toolcaps.limits()
    bossrules.text({stage: boss_rows}, dropped=rows, caps=caps)
    bossrooms.text({stage: boss_rooms}, dropped=rooms, caps=caps)
    high = sum(1 for r in boss_rows if toolcaps.over(r.get("gate") or 0, caps["gate_id"]))
    if high:
        out.append("%d enemy marks are for switch groups past %d, the last one %s runs: those groups do nothing" % (
            high, caps["gate_id"], toolcaps.game_name()))
    if rows and rows[stage] > high:
        out.append("the level has %d boss tags, must-be-beaten marks, Stage bosses and switch groups: %s runs %d, so the "
                   "last %d do nothing" % (len(boss_rows), toolcaps.game_name(), caps["boss_rows"], rows[stage] - high))
    if level_rooms > len(boss_rooms):
        out.append("%d of the level's %d boss rooms are left out: their rooms are not in the level"
                   % (level_rooms - len(boss_rooms), level_rooms))
    if rooms:
        out.append("the level has more boss rooms, doors or enemies in them than %s runs (%d rooms, %d doors, %d enemies); "
                   "left out of %s" % (toolcaps.game_name(), caps["boss_rooms"], caps["boss_room_doors"], caps["boss_room_enemies"],
                                       bossrooms.left_out(rooms, {stage: "the level"})))
    return out


def script_notes(project):
    """What this game doesn't do of what the level's script asks for (levelscript.py's features), or of its Skeletons fight on and
    Next chapter."""
    out = []
    if levelscript.changes_blocks(project) and not toolcaps.has_feature(levelscript.BLOCKS_FEATURE):
        out.append("the level script changes blocks, which %s can't: they stay as they are. A newer OpenHoD does it" % toolcaps.game_name())
    if levelscript.works_objects(project) and not toolcaps.has_feature(levelscript.OBJECTS_FEATURE):
        out.append("the level script works doors, switches or lifts, which %s can't: they don't move for it. A newer OpenHoD does it" % toolcaps.game_name())
    if things.used(project) and not toolcaps.has_feature(things.FEATURE):
        out.append("players can pick up things, or it has some, which %s can't: the Mod Loader doesn't start with this level installed. "
                   "Update OpenHoD" % toolcaps.game_name())
    if not toolcaps.has_feature(skeletons.FEATURE):
        if skeletons.on(project):
            out.append("the stage goes on when every player is a skeleton (Skeletons fight on), which %s can't: the Mod Loader doesn't "
                       "start with this level installed. Update OpenHoD" % toolcaps.game_name())
        elif skeletons.SCRIPT_RE.search(project.get("level_script") or ""):
            out.append("the level script lets the stage go on when every player is a skeleton, which %s can't: the call fails there. "
                       "Update OpenHoD" % toolcaps.game_name())
    if not toolcaps.has_feature(nextchapter.FEATURE):
        if nextchapter.of(project):
            out.append("the level leads into another chapter (Next chapter), which %s can't do: the menus open after it. Update OpenHoD"
                       % toolcaps.game_name())
        elif nextchapter.SCRIPT_RE.search(project.get("level_script") or ""):
            out.append("the level script leads into another chapter, which %s can't do: the call fails there. Update OpenHoD" % toolcaps.game_name())
    return out


def _build_locked(project, lib_dir, install, out_dir, shared=False):
    if install:
        with _INSTALL_LOCK:
            # Scratch folders of earlier (possibly failed) installs; nothing else builds while we hold the lock.
            scratch = os.path.join(library.ROOT, "work", "build_tmp")
            for f in glob.glob(os.path.join(glob.escape(scratch), "*")):
                shutil.rmtree(f, ignore_errors=True)
            for f in glob.glob(os.path.join(glob.escape(library.CONTENT), "HoDEditor_*.old")):   # leftovers of earlier swaps
                shutil.rmtree(f, ignore_errors=True)
            r = _build(project, lib_dir, True, out_dir, shared)
            # (the save keeps the music a chapter had: changed music would not play, hodlib/savemusic.py)
            savemusic.refresh_note(library.CONTENT, [r["chapter"]], r["warnings"],
                                   SAVE_BACKUPS)
            return r
    return _build(project, lib_dir, False, out_dir, shared)


def recipe_enemies_cloned(folder):
    """Whether an installed package has cloned enemies (whose modules must be in place for its stage to run)."""
    from . import scriptenemies
    from .safejson import load
    try:
        with open(os.path.join(folder, *customenemies.RECIPE.split("/")), encoding="utf-8") as f:
            inst = (load(f).get("installed") or {}).get("enemies") or []
        return any(isinstance(o, dict) and (o.get("clone") or o.get("own")) and
                   not scriptenemies.runs_script(o) for o in inst)   # (own: made from scratch, the old way)
    except (OSError, ValueError, AttributeError):
        return False


def _write_layer_arc(dst, stage, layer, tex):
    """A level layer's picture `tex` as its .arc in the package folder dst."""
    arc = write_arc([("data/stage/%s_%s.dds" % (stage, layer), tex)])
    with open(os.path.join(dst, "data", "arc", "%s_%s.arc" % (stage, layer)), "wb") as f:
        f.write(arc)


def _borrowed_far(key):
    """The file of a stage's far background; a ValueError that says whose it is when it isn't here."""
    from . import gamepieces
    src = [s for s in library.stages() if s.key == key]
    if not src and gamepieces.GAME_STAGE.fullmatch(str(key)):
        raise ValueError("the level's far background is from %s, which is missing here: add it to your game, or pick another far background "
                         "in the level's settings" % gamepieces.stage_owner(key))
    if not src or not os.path.exists(src[0].far):
        raise ValueError("stage %s has no parallax background to borrow; pick another far background" % key)
    return src[0].far


def _build(project, lib_dir=None, install=True, out_dir=None, shared=False):
    """Build the package. install=True replaces game/content/.../HoDEditor_NN (+ its header) only once every
    file has been written; install=False writes the package folder to out_dir and touches nothing else."""
    lib_dir = lib_dir or os.path.join(library.ROOT, "library")
    pkg = int(project["package"])
    top = toolcaps.top_number()
    if not 1 <= pkg <= top:
        raise ValueError("package number must be 1..%d" % top)
    taken = {n: f for n, f in library.package_drive_folders().items() if not os.path.basename(f).startswith("HoDEditor")}
    if install and pkg in taken:   # (a build that is not installed, e.g. a chapter package, may reuse any number)
        raise ValueError("package %02d is used by %s" % (pkg, os.path.basename(taken[pkg])))
    for mode in ("normal", "hard"):        # the game divides by the number of starts: none crashes it
        for sess, skip in (("solo", 0x4000), ("co-op", 0x8000)):
            if not any((int(pp[1]) & 0xC000) != skip for pp in (project.get(mode) or project["normal"])["players"]):
                raise ValueError("%s mode has no player start for %s play (the game would crash)" % (mode, sess))
    survival = survivalarena.layer_blocks(project) if project.get("id") != chapterpack.EDITOR_TEST_ID else None
    for word, q in zip(("Survival", "Survival Hard"), survival or ()):   # (Play's copy: never an arena, see below)
        for sess, skip in (("solo", 0x4000), ("co-op", 0x8000)):
            if not any((int(pp[1]) & 0xC000) != skip for pp in q.get("players") or []):
                raise ValueError("the %s layer has no player start for %s play (the game would crash): place %d"
                                 % (word, sess, survivalarena.STARTS))
    if int(project.get("chapter") or 0) == chapterpack.EDITOR_CHAPTER and project.get("id") != chapterpack.EDITOR_TEST_ID:
        raise ValueError("chapter %d is kept for the editor's Play and Test here: pick another chapter number" % chapterpack.EDITOR_CHAPTER)
    stage = project.get("stage") or "stage%02d_00" % pkg
    if not STAGE_RE.match(stage):
        raise ValueError("stage file name must look like stage21_00 (letters, digits, _; max 15 chars)")
    w, h = int(project["width"]), int(project["height"])
    # (test_size: a marked test level may be as large as a tile map can be, to find what the game takes; OpenHoD only)
    size_caps = toolcaps.limits()
    most, most_cells = size_caps["level_side"], size_caps["level_cells"]
    if project.get("test_size") is True and tilemap.openhod_target():
        most, most_cells = tilemap.MAX_CELLS, tilemap.MAX_CELLS ** 2
    far_table = is_wide(w, h)   # (its placements need the stage file's 32-bit table: OPENHOD_WIDE_PLACEMENTS.md)
    if far_table and tilemap.openhod_target() and not toolcaps.has_feature(WIDE_FEATURE):
        raise ValueError("a level over %d cells a side needs a newer OpenHoD (one that lists \"%s\"): this one would put "
                         "its far enemies, objects and starts in the wrong places" % (WIDE_OVER, WIDE_FEATURE))
    if not (16 <= w <= most and 12 <= h <= most):
        raise ValueError("level size must be 16..%d x 12..%d cells, this one is %d x %d" % (most, most, w, h))
    if w * h > most_cells:
        raise ValueError("a level has at most {:,} cells in all (2048 x 2048, or any other shape), this one has {:,} "
                         "({} x {})".format(most_cells, w * h, w, h))
    # (measured in game: past this the load runs out of texture memory and crashes; OpenHoD draws such a level's
    # layers from their tiles instead, tilemap.py. So too with a side over 512 cells, however small the level: no picture is that long)
    # (so is a level whose script changes blocks, whatever its size: OPENHOD_SCRIPT_STAGE_CHANGES.md)
    blocks = levelscript.changes_blocks(project) and tilemap.openhod_target()
    tiled = tilemap.over_budget(w, h) or (blocks and toolcaps.has_feature(levelscript.BLOCKS_FEATURE))
    if tiled and not tilemap.openhod_target():
        raise ValueError("a %d x %d cell level does not fit in the console's texture memory (the game crashes "
                         "while loading); e.g. 512 x 256, 256 x 512 or 320 x 320 cells fit. OpenHoD draws bigger "
                         "levels from their tiles" % (w, h))
    for key in project["tilesets"]:
        if not KEY_RE.match(key):
            raise ValueError("bad tileset key %r" % key)
    if project.get("far_image"):
        project["far_image"] = "projects/assets/" + os.path.basename(project["far_image"])
    n = w * h
    fg = _cells(project.get("fg"), "<u4", n)
    bg = _cells(project.get("bg"), "<u4", n)
    hit_ed = roomids.project_hit(project, n)   # (the level's own room numbers: u32 cells, room << 8 | collision)
    # Room ids: the game's is one byte. A level whose rooms are numbered 255 or less goes out as it is; one with more
    # rooms gets game ids at export, reused where the game can't tell two rooms apart (roomids.py, OPENHOD_ROOM_IDS.md 2)
    cells = cell_shapes(project, hit_ed)   # (OpenHoD's per-cell shapes: more than 16 shapes in a room)
    hit, shape_src, room_assign = apply_room_ids(project, hit_ed, w, h, set(cells))
    editor_shapes = project.get("collision_shapes")   # (editor room numbers: the saved project keeps them; the chapter gets game ids)
    # Custom collision shapes (Extended collision's half and quarter blocks among them), run by their game mods'
    # collision_shapes kind. A level uses them only with its setting on; its chapter carries the shape table and needs
    # those mods (Start refuses while one is off). A shape no mod here has is refused.
    shapes = collision_shapes(shape_src, hit, cells)
    ext = shapes["cells"]
    if ext and not project.get("collision_ext"):
        raise ValueError("%d cell%s use custom collision shapes (half or quarter blocks, or a mod's shapes) but Extended "
                         "collision is off in Level settings" % (ext, "" if ext == 1 else "s"))
    if shapes["missing"]:
        raise ValueError("the level uses custom collision shapes that no game mod here has: %s. Install the mod in the "
                         "Mod Loader, or give those cells other collision" % ", ".join(shapes["missing"][:6]))
    if shapes["table"]:
        from . import kinds   # (the Mod Loader's own rule for a stage's table: one check on both sides)
        try:   # (over 255 distinct shapes: an OpenHoD build only, toolcaps "stage_shapes")
            project["collision_shapes"] = kinds.check_stage_table(shapes["table"], max_shapes=toolcaps.limit("stage_shapes"))
        except kinds.KindsError as e:
            raise ValueError("the level's collision shape table: %s" % e) from None
    else:
        project.pop("collision_shapes", None)
    if cells:   # (per-cell shapes: an OpenHoD build only, toolcaps "cell_shapes"; the chapter's collision_cells)
        from . import kinds
        if not toolcaps.limit("cell_shapes"):
            raise ValueError("%d cell%s hold collision shapes past their room's %d (more than %d shapes in one room), "
                             "which only an OpenHoD build can play: set the tools to an OpenHoD game, or use fewer "
                             "shapes in those rooms" % (len(cells), "" if len(cells) == 1 else "s",
                                                        len(kinds.ALLOC_CODES), len(kinds.ALLOC_CODES)))
        both = {(r["mod"], r["shape"]) for r in project.get("collision_shapes") or []} | set(cells.values())
        if len(both) > toolcaps.limit("stage_shapes"):
            raise ValueError("the level uses %d different collision shapes (at most %d in one stage)" % (
                len(both), toolcaps.limit("stage_shapes")))
        project["collision_cells"] = kinds.check_cell_table(
            {"w": w, "h": h, "cells": [[i % w, i // w, m, s] for i, (m, s) in sorted(cells.items())]},
            max_shapes=toolcaps.limit("stage_shapes"))
    else:
        project.pop("collision_cells", None)
    shape_ids = sorted({m["id"] for m in shapes["mods"].values() if m["builtin"] and m["id"]})
    shape_refs = [{"uuid": u, "name": m["title"]} for u, m in sorted(shapes["mods"].items()) if not m["builtin"]]
    why = mod_boss_problem(project)
    if why:
        raise ValueError(why)
    # The level's own time limit (Level settings > Custom time limit): set in the game by Enhanced Level Editor Features
    # as its stage starts, so its chapter needs that mod (raises ValueError for a limit out of range).
    time_limit = stagetime.project_seconds(project)
    # Music zones (places that change the music as a player walks in): run by Enhanced Level Editor Features' script.
    zones = musiczones.project_zones(project, strict=True)
    if zones:
        project["music_zones"] = zones
    else:
        project.pop("music_zones", None)
    # Boss rules (placements' boss_tag / boss_need: Target tags at the start, enemies that must all be beaten): the HoD
    # proxy's engine kind boss_rules, which Enhanced Level Editor Features turns on (hodlib/bossrules.py).
    from . import bossrules, enemygrab
    boss_rows = bossrules.project_rows(project)
    grab_rows = enemygrab.project_rows(project)   # (OpenHoD's enemy grab switches by placement: enemy_grab.txt)
    # Boss rooms (the level's "boss_rooms"): OpenHoD's rooms that seal their doors (hodlib/bossrooms.py), with game
    # room ids; they bind boss rows and need Enhanced Level Editor Features like them.
    from . import bossrooms
    level_rooms = bossrooms.project_entries(project)
    boss_rooms = bossrooms.game_entries(level_rooms, room_assign.mapping)
    # Patrol paths of placed enemies: the proxy's engine kind enemy_paths, which Enhanced Level Editor Features turns on
    # (hodlib/enemypaths.py, ENEMY_PATROL_PATHS.md)
    from . import enemypaths
    enemy_paths = enemypaths.project_data(project)
    gated = bossrules.gated_needs(project)
    if gated:
        raise ValueError(gated[0] + " (place it for both solo and co-op, or untick Must be beaten)")
    # One-way stairs (the Slope line's Stairs option, ONE_WAY_COLLISION.md): an Enhanced Level Editor Features option,
    # so a level drawn with it needs that game mod (its cells are the game's own floor slopes)
    stairs = project.get("oneway_stairs") is True and project.get("collision_ext") is True
    # A level over WRAP_CELLS cells on an axis: online, the game packs positions into 16 bits (tenths of a pixel) and
    # they wrap past 6553.6 px; Enhanced Level Editor Features turns on the HoD proxy's wide-maps fix (ONLINE_SYNC §1.7).
    # OpenHoD sends 32-bit positions itself: a level built for it doesn't ask for the mod because of its size
    wide = wide_level(project) and not toolcaps.is_openhod()
    # (enemy switches waiting for a group of enemies, ENEMY_GATES.md: gate rows, or a switch's group with no enemies)
    needs = shape_ids + ([COLLISION_SHAPES_MOD] if hidden_warps(project) or boss_rows or boss_rooms or stairs or enemy_paths or
                         bossrules.uses_gates(project) or wide else []) + \
        needed_game_mods(project) + ([stagetime.MOD_ID] if time_limit else []) + ([musiczones.MOD_ID] if zones else [])
    project["needs_hodmods"] = [h for i, h in enumerate(needs) if h not in needs[:i]]
    # A busy level (the level editor's object memory estimate, saved as object_memory_mib): more object memory from the
    # Bigger sound and object memory game mod, at least that size (hodlib/objheap.py).
    obj_mib = objheap.need_of(project.get("object_memory_mib"))
    if obj_mib and objheap.MOD_ID not in project["needs_hodmods"]:
        project["needs_hodmods"].append(objheap.MOD_ID)
    # (the same needs by UUID, UUID_IDENTITY_DESIGN 3: what newer loaders match; needs_hodmods stays for this release's,
    # which match ids; an item's mod this PC has no file of keeps the map's {uuid, name})
    from . import levelrefs
    project["needs_mods"], _ = levelrefs.needs_refs(project["needs_hodmods"],
                                                    more=levelrefs.item_mods(levelrefs.clean_map(project.get("item_slots"))) +
                                                    shape_refs + customenemies.added_mod_refs(
                                                        [c for c in project.get("custom_enemies") or []
                                                         if isinstance(c, dict) and
                                                         c.get("id") in customenemies.placed_ids(project)]))
    # (a player's own mod with shapes or enemies: by UUID only)
    tilesets = project["tilesets"]

    content_id = "HoDEditor_%02d" % pkg
    final = os.path.join(library.CONTENT, content_id)
    if install:
        other = _installed_project(final)
        if other and not _same_project(other, project):
            raise ValueError("package %02d is already used by editor project %r; pick another package number"
                             % (pkg, other.get("name")))
        shipped = library.stages()
        if stage in {s.key for s in shipped}:
            raise ValueError("stage name %s belongs to a shipped stage; pick another" % stage)
        mods = library.loader_chapters()   # (chapters the mod loader installed take slots and stage names too)
        if stage in {c["stage"] for c in mods}:
            raise ValueError("stage name %s is used by a mod-loader chapter; pick another" % stage)
        # The chapter-select screen holds so many stages in all (base game + every DLC); one more overruns it.
        # (folders other than this package count unless they will really be replaced: id match only)
        others = [f for f in _editor_folders()
                  if os.path.normcase(f) != os.path.normcase(final) and not _same_project(_installed_project(f), project, strict=True)]
        most = toolcaps.max_stages()
        if len(shipped) + len(others) + len(mods) + 1 > most:
            raise ValueError("the chapter list of %s holds at most %d stages; %d are installed (%d shipped + %d editor "
                             "levels + %d mod-loader chapters). Remove one first"
                             % (toolcaps.game_name(), most, len(shipped) + len(others) + len(mods), len(shipped), len(others), len(mods)))
        for folder in _editor_folders():
            other = _installed_project(folder)
            if os.path.normcase(folder) != os.path.normcase(final) and not _same_project(other, project, strict=True) \
                    and other.get("stage") == stage:
                raise ValueError("stage name %s is already used by editor level %r (%s); stage names must be unique"
                                 % (stage, other.get("name"), os.path.basename(folder)))
        # Write everything into a fresh scratch folder first: a failed build must not leave a broken package.
        os.makedirs(os.path.join(library.ROOT, "work", "build_tmp"), exist_ok=True)
        dst = os.path.join(tempfile.mkdtemp(prefix=content_id + "_", dir=os.path.join(library.ROOT, "work", "build_tmp")),
                           content_id)
    else:
        if not out_dir:
            raise ValueError("install=False needs out_dir")
        dst = os.path.join(out_dir, content_id)
    if os.path.exists(dst):
        shutil.rmtree(dst)
    for sub in ("000info", "data/arc", "data/stage", "data/text"):
        os.makedirs(os.path.join(dst, sub), exist_ok=True)
    saveio.write_new(os.path.join(dst, "000info", "package%02d.dat" % pkg), b"PackageInfo\r\n")

    for key in tilesets:   # (a ROM tileset a share pack brought whose picture this PC couldn't make: see-through tiles)
        if key.startswith("custom:") and os.path.exists(tilesets_mod.path(key[7:], tilesets_mod.ROM_PLACEHOLDER)):
            raise ValueError("tileset %s is made from a ROM this PC doesn't have yet: pick the ROM in Tilesets, "
                             "From a ROM, then Rebuild" % key[7:])
    tile = tilemap.tile_source(tilesets, tilesets_mod.atlas_path, Image.open) if tiled else None
    with concurrent.futures.ThreadPoolExecutor(2) as pool:   # (packing takes most of the time: the second layer is drawn and
        packing = []                                         # packed beside the first)
        for layer, cells in (("fg", fg), ("bg", bg)):
            if tiled:   # (OpenHoD, tilemap.py: the layer as its tiles beside a see-through placeholder arc)
                with open(os.path.join(dst, "data", "arc", "%s_%s.tmap" % (stage, layer)), "wb") as f:
                    f.write(tilemap.build_tmap(cells, w, h, tile))
                tex = tilemap.placeholder_dds()
            else:
                img = compose_layer(cells, tilesets, w, h, lib_dir)
                tex = dds.encode_argb(img, mips=2)
            packing.append(pool.submit(_write_layer_arc, dst, stage, layer, tex))
        for job in packing:
            job.result()
    # Tiles and a far background from the player's own ROMs (romtiles.py): which cells they are and their recipes, so
    # an exported chapter leaves the art out and the player's own ROM draws it on install
    from . import romtiles
    # (a tile map level: its ROM tiles are written into the .tmap files on install, not into arc pictures)
    rom_info = romtiles.package_info(project, {"fg": fg, "bg": bg}, w, h, tilesets_mod.load_meta, tiled=tiled)
    if rom_info:
        with open(os.path.join(dst, romtiles.PACKAGE_FILE), "w", encoding="utf-8") as f:
            json.dump(rom_info, f)

    grid = Hit2(w, h, [hit[r * w:(r + 1) * w].tolist() for r in range(h)], [])
    saveio.write_new(os.path.join(dst, "data", "stage", stage + "_hit.hit2"), grid.serialize(recompute_rooms=True))
    if room_assign is not None and not room_assign.identity:   # (editor room -> game id, for the minimap builder and tools)
        with open(os.path.join(dst, "data", "stage", stage + "_room_ids.json"), "w", encoding="utf-8") as f:
            f.write(room_assign.dumps())

    # Custom enemies: placed ones get placeholder names here, made real by customenemies.finalize() once the
    # package number is final (below when installing, else by the mod loader's install).
    placed, ce_recipe = customenemies.placeholders(project)
    placed = dict(placed)   # (with no custom enemies placed it is the level itself: its copy in the package keeps -1)
    # The level's own hidden/breakable wall pictures: written as this package's, the walls pointed at it (ownwalls.py)
    wall_notes = []
    try:
        ownwalls.build(dst, pkg, placed, project, notes=wall_notes)
    except ownwalls.OwnWallError as e:
        raise ValueError(str(e))
    normal = placed["normal"]
    hard = dict(placed.get("hard") or normal)
    if not placed.get("hard"):
        hard["player_floats"] = ""   # (Normal's placements on Hard, with Hard's own strength)
    saveio.write_new(os.path.join(dst, "data", "stage", stage + "_set.dat"), make_set(normal, "normal", far_table))
    saveio.write_new(os.path.join(dst, "data", "stage", stage + "_set_hard.dat"), make_set(hard, "hard", far_table))
    # The Survival layer: the package's own survival_set files, which Survival loads from the arena's package (the
    # Survival arena game mod). Play's copy leaves them out: it would be one more arena to pick from, and Play never
    # starts Survival.
    if survival:
        s_normal, s_hard = survivalarena.layer_blocks(placed)
        for f, q, mode in zip(survivalarena.SET_FILES, (s_normal, s_hard), ("normal", "hard")):
            saveio.write_new(os.path.join(dst, "data", "stage", f), make_set(q, mode, far_table))

    far_path = os.path.join(dst, "data", "stage", stage + "_far.dds")
    if project.get("far_rom"):   # (a ROM layer as the far background: drawn from this PC's ROM, romtiles.py)
        try:
            pic = romtiles.render(project["far_rom"])
        except romtiles.RomTilesError as e:
            raise ValueError("far background: %s" % e) from None
        img = far_from_image(Image.fromarray(pic, "RGBA"), *far_size(w, h), project.get("far_fit", "tile"),
                             pixel_art=True)
        saveio.write_new(far_path, dds.encode_dxt1(img))
    elif project.get("far_image"):
        img = far_from_image(os.path.join(library.ROOT, project["far_image"]), *far_size(w, h),
                             project.get("far_fit", "tile"))
        saveio.write_new(far_path, dds.encode_dxt1(img))
    else:
        key = project.get("far") or "stage00_00"
        shutil.copyfile(_borrowed_far(key), far_path)

    map_name = stage.replace("stage", "map", 1)
    template = [s for s in library.stages() if s.key == "stage00_00"][0].minimap
    mm, marker = make_minimap(hit_ed, w, h, _num(project, "boss_room", 0), template,
                              more_boss_rooms(project.get("boss_rooms_more")))
    saveio.write_new(os.path.join(dst, "data", "stage", map_name + ".dds"), mm)

    sdef = StageDef(stage, map_name, int(project["chapter"]), chapterpack.text_bank(pkg) | 0x0C << 16 | 0,
                    marker[0], marker[1], _num(project, "area", 3), _num(project, "flag34", 0),
                    project.get("bgm") or "BGM_1_1", project.get("bgm_boss", "BGM_1_B1") or project.get("bgm") or "BGM_1_1")
    saveio.write_new(os.path.join(dst, "data", "stage", "stage%02d_def.dat" % pkg), sdef.serialize())

    title = project.get("title") or project["name"]
    files = [[[] for _ in range(17)]]
    files[0][12] = [title]
    # Imported music used as stage or boss music or by a music zone: banks + bgmNN_def.dat entry + title (text group 12,
    # index 1..).
    # Music from an installed music pack (hodlib/musicpack.py) stays in that pack: the level only names it, and the
    # chapter says which pack it needs (two banks of one name can't both be in the game).
    in_packs = {t["cue"].lower(): t for t in musicpack.installed_tracks(library.CONTENT)}
    packs = {}
    used = [c for c in dict.fromkeys([project.get("bgm"), project.get("bgm_boss")] +
                                     musiczones.cues(project.get("music_zones") or [])) if c]
    for c in used:
        t = in_packs.get(c.lower())
        if t:
            packs.setdefault(t["pack_id"] or t["pack_title"], {"id": t["pack_id"], "title": t["pack_title"],
                                                               "cues": []})["cues"].append(c)
    project["music_packs"] = list(packs.values())
    tracks = music.package_tracks([c for c in used if c.lower() not in in_packs])
    # (Play's copy leaves out tracks another installed package already has: two banks with one name clash)
    elsewhere = {c.lower() for c in project.get("music_elsewhere") or []}
    tracks = [t for t in tracks if t[0].lower() not in elsewhere]
    if tracks:
        os.makedirs(os.path.join(dst, "data", "sound"), exist_ok=True)
        defs = b""
        for i, (cue, track_title, xsb, xwb) in enumerate(tracks, 1):
            shutil.copyfile(xsb, os.path.join(dst, "data", "sound", cue + ".xsb"))
            shutil.copyfile(xwb, os.path.join(dst, "data", "sound", cue + ".xwb"))
            defs += struct.pack(">I32s", chapterpack.text_bank(pkg) | 0x0C << 16 | i, cue.encode("ascii"))
            files[0][12].append(track_title)
        saveio.write_new(os.path.join(dst, "data", "sound", "bgm%02d_def.dat" % pkg), defs)
    titles = project.get("titles") or {}      # optional per-language chapter titles
    for lang in LANGS:
        files[0][12][0] = (titles.get(lang) or "").strip() or title
        saveio.write_new(os.path.join(dst, "data", "text", "textres%02d_%s.txrc" % (pkg, lang)), txrc.write(files))
    files[0][12][0] = title

    hdr_dir = os.path.join(os.path.dirname(library.CONTENT), "Headers", "00000002")
    hdr = bytearray(open(header_template(hdr_dir), "rb").read())
    name16 = ("HoD Editor: " + title.replace("\n", " ")).encode("utf-16-be")[:254]
    if len(name16) >= 2 and 0xD8 <= name16[-2] <= 0xDB:   # don't leave half a surrogate pair
        name16 = name16[:-2]
    hdr[8:8 + 256] = name16.ljust(256, b"\0")
    hdr[0x108:0x108 + 42] = content_id.encode().ljust(42, b"\0")
    ce_notes = wall_notes
    if ce_recipe:   # (an AI from before spawn was refused goes in without it: said, never written in the recipe)
        ce_notes = wall_notes + [e.pop("ai_note") for e in ce_recipe["enemies"] if e.get("ai_note")]
        customenemies.write_recipe(dst, ce_recipe, assets_dir=os.path.join(library.ROOT, "projects", "assets"), shared=shared, notes=ce_notes)
        if install:
            ce_notes += [o["note"] for o in customenemies.finalize(dst, pkg, library.CONTENT)
                         if o.get("note") and o["note"] not in ce_notes]
    saved = project
    if not room_assign.identity:   # (the saved level keeps its own room numbers and their shape table)
        saved = {k: v for k, v in project.items() if k != "collision_shapes"}
        if editor_shapes:
            saved["collision_shapes"] = editor_shapes
    saved = {k: v for k, v in saved.items() if k not in ("boss_rooms_game", "collision_shapes_game")}
    if not room_assign.identity:   # (the Mod Loader reads the editor's install: game room ids, [] for no table)
        saved["collision_shapes_game"] = project.get("collision_shapes") or []
        saved["boss_rooms_game"] = boss_rooms   # ([]: none of them has a game id; never the editor's numbers)
    with open(os.path.join(dst, "editor_project.json"), "w") as f:
        f.write(json.dumps(saved))   # (dumps, not dump: the same text, several times as fast on a large level)
    if not install:
        saveio.write_new(os.path.join(dst, content_id + ".header"), hdr)
        return {"content_id": content_id, "stage": stage, "path": dst, "chapter": sdef.chapter, "removed": [],
                "warnings": list(ce_notes) + table_notes(stage, boss_rows, boss_rooms, len(level_rooms)) + script_notes(project), "music_packs": project.get("music_packs") or [],
                "needs_hodmods": project.get("needs_hodmods") or [], "needs_mods": project.get("needs_mods") or [],
                "item_slots": project.get("item_slots") or {}, "time_limit": time_limit,
                "needs_object_heap_mib": obj_mib, "collision_shapes": project.get("collision_shapes") or [],
                "music_zones": project.get("music_zones") or [], "boss_rules": boss_rows,
                **({"enemy_grab": grab_rows} if grab_rows else {}),
                **({"boss_rooms": boss_rooms} if boss_rooms else {}),
                **({"collision_cells": project["collision_cells"]} if project.get("collision_cells") else {}),
                **({"enemy_paths": enemy_paths} if enemy_paths else {}),
                **({skeletons.KEY: True} if skeletons.on(project) else {}),
                **nextchapter.key(project),
                **({things.KEY: True} if things.on(project) else {}),
                **({"level_script": levelscript.package_script(project)} if levelscript.has_script(project) else {})}

    # Swap the finished package in, then drop older installs of this project under other package numbers
    # (the game would otherwise list the same stage twice).
    os.makedirs(hdr_dir, exist_ok=True)   # (no official DLC: nothing made it yet)
    header = os.path.join(hdr_dir, content_id + ".header")
    old_header = open(header, "rb").read() if os.path.exists(header) else None
    saveio.write_whole(header, hdr)   # (first: if it can't be written, nothing has changed yet)
    backup = "%s.%s.old" % (final, uuid.uuid4().hex[:6])   # never collides with a half-deleted leftover
    if os.path.exists(final):
        try:
            chapterpack.retry(os.rename, final, backup)   # fails cleanly (nothing changed) if the game holds files open
            os.utime(backup)              # fresh: the mod loader leaves young .old folders alone
        except PermissionError:
            chapterpack._put_back(header, old_header)
            raise ValueError("the game is using %s: close the game, then install again" % content_id)
    try:
        shutil.move(dst, final)
    except Exception:
        if os.path.exists(final):   # half copied (a move to another drive copies): never leave half a package
            shutil.rmtree(final, ignore_errors=True)
        if os.path.exists(backup) and not os.path.exists(final):
            os.rename(backup, final)
        chapterpack._put_back(header, old_header)
        raise
    if os.path.exists(backup):
        shutil.rmtree(backup, ignore_errors=True)
    removed, warnings = [], list(ce_notes)
    warnings += [n for n in walls_room_notes(project, hit, w, h) if n not in warnings]
    try:   # (OpenHoD: the level's UUID declarations, openhod_ids.json; the HoD-proxy route has no such file)
        from . import enemyproxy, forkids
        if enemyproxy.fork_has_feature(library.PATHS.get("exe"), "ids"):
            warnings += [n for n in [forkids.write_folder(final)[1]] if n and n not in warnings]
    except (OSError, ValueError, TypeError) as e:
        warnings.append("its UUID declarations (openhod_ids.json) could not be written (%s)" % e)
    test_copy = project.get("id") == chapterpack.EDITOR_TEST_ID   # (Play's copy: the level's own install stays)
    if test_copy:   # (copies Play made in other packages before package 31 was kept for it)
        for folder in _editor_folders():
            if os.path.normcase(folder) != os.path.normcase(final) and _installed_project(folder).get("id") == chapterpack.EDITOR_TEST_ID:
                try:
                    remove_editor_folder(folder)
                    removed.append(os.path.basename(folder))
                except ValueError as e:
                    warnings.append(str(e))
    for folder in [] if test_copy else _editor_folders():
        if os.path.normcase(folder) != os.path.normcase(final) and _same_project(_installed_project(folder), project, strict=True):
            # The new package is installed whatever happens here: a locked old copy is only reported.
            gone = "%s.%s.old" % (folder, uuid.uuid4().hex[:6])
            try:
                os.rename(folder, gone)          # _editor_folders() no longer lists it
            except OSError as e:
                warnings.append("The old copy in %s could not be removed (%s); close the game and remove it."
                                % (os.path.basename(folder), e.strerror or e))
                continue
            shutil.rmtree(gone, ignore_errors=True)
            header = os.path.join(hdr_dir, os.path.basename(folder) + ".header")
            try:
                if os.path.exists(header):
                    os.remove(header)
            except OSError:
                pass
            removed.append(os.path.basename(folder))
    warnings.extend(table_notes(stage, boss_rows, boss_rooms, len(level_rooms)) + script_notes(project))
    if boss_rooms:   # (on any other game the placed doors stay shut: the level may not be finishable)
        try:
            from . import enemyproxy
            if not enemyproxy.fork_has_feature(library.PATHS.get("exe"), bossrooms.HUB_ID):
                warnings.append("its boss rooms only work on an OpenHoD build with boss rooms: on this game their "
                                "doors stay shut as placed")
        except (OSError, ValueError, ImportError):
            pass
    blocking = []   # problems of this package's own enemy modules: its stage would stop the game (Play refuses)
    try:   # (enemy modules of cloned enemies, and the HoD proxy, next to the game: hodlib/enemyproxy.py)
        from . import enemyproxy
        approve_note = None
        try:
            enemyproxy.approve_package(final)   # (built on this PC)
        except OSError as e:
            approve_note = "the level's enemy modules could not be recorded as let in (%s)" % e
            warnings.append(approve_note)
        res = enemyproxy.sync(library.PATHS.get("exe"), library.CONTENT)
        for p in res["problems"]:
            warnings.append(p)
        own = res.get("why", {}).get(os.path.basename(final), [])
        if os.path.basename(final) in res.get("unusable", ()):   # (only this package's own clones, never another's)
            blocking.extend(([approve_note] if approve_note else []) + own or ["its cloned enemies can't run in this game"])
        else:   # (notes that are this package's only, such as another level's build of its enemy running instead)
            warnings.extend(p for p in own if p not in warnings)
    except OSError as e:
        warnings.append(str(e))
        if recipe_enemies_cloned(final):
            blocking.append(str(e))
    return {"content_id": content_id, "stage": stage, "path": final, "chapter": sdef.chapter, "removed": removed,
            "warnings": warnings, "blocking": blocking, "music_packs": project.get("music_packs") or [],
            "needs_hodmods": project.get("needs_hodmods") or [], "needs_mods": project.get("needs_mods") or [],
            "item_slots": project.get("item_slots") or {}, "time_limit": time_limit,
            "needs_object_heap_mib": obj_mib, "collision_shapes": project.get("collision_shapes") or [],
            "music_zones": project.get("music_zones") or [], "boss_rules": boss_rows,
                **({"enemy_grab": grab_rows} if grab_rows else {}),
                **({"boss_rooms": boss_rooms} if boss_rooms else {}),
                **({"collision_cells": project["collision_cells"]} if project.get("collision_cells") else {}),
                **({"enemy_paths": enemy_paths} if enemy_paths else {}),
                **({skeletons.KEY: True} if skeletons.on(project) else {}),
                **nextchapter.key(project),
                **({things.KEY: True} if things.on(project) else {}),
                **({"level_script": levelscript.package_script(project)} if levelscript.has_script(project) else {})}
