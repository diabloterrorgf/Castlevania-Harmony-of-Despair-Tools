"""Custom tilesets: pictures sliced into deduplicated 16 px tiles, with per-tile physics.

tilesets/<name>/tiles.png      atlas, 64 tiles per row, tile 0 = empty
tilesets/<name>/tileset.json   {name, tiles, collision: [per tile], source: {...}, cells: optional import map,
                               layout: optional {cols, slots} (the player's own palette arrangement, "My layout")}
tilesets/_physics/<key>.json   per-tile physics overrides for library tilesets ({"fg": {tile: value}, "bg": {...}})
tilesets/_layouts/<key>_<fg|bg>.json   the player's own palette arrangement of a library tileset ({cols, slots})

A palette arrangement only says where each tile is shown in the editor's tile palette (slots: tile numbers row by row,
0 = a blank slot): tile numbers, saved levels and physics never change with it.

Project layers reference a custom tileset as "custom:<name>" in project.tilesets. Library tilesets keep
separate fg/bg atlases (bit 0x800000 of a cell picks the bg atlas); a custom tileset has one atlas.
"""
import base64
import io
import json
import math
import os
import re
import threading

import numpy as np
from PIL import Image

from . import library, saveio

ROOT = os.path.join(library.ROOT, "tilesets")
CELL = 16
COLS = 64
NAME_RE = re.compile(r"^[A-Za-z0-9_\-]{1,48}\Z")

# Physics presets offered by the editor (hit2 collision byte).
PHYSICS = {
    "empty": 0x00, "solid": 0x03, "hazard": 0x04, "platform": 0x21,
    "slope_down_right_45": 0x41, "slope_up_right_45": 0x45, "ceiling_down_right_45": 0x43, "ceiling_up_right_45": 0x47,
}


def path(name, *parts):
    if not NAME_RE.match(name):
        raise ValueError("tileset names use letters, digits, - and _")
    return os.path.join(ROOT, name, *parts)


KINDS = ("both", "fg", "bg")
MAX_TILES = (8192 // CELL) ** 2 + 1   # (the largest picture import_image takes, every cell a different tile)


def clean_meta(m, name):
    """A tileset.json rebuilt from checked fields only, as import_image writes it (without the import's cell map).

    A shared level's tileset is someone else's file: nothing but these numbers and names reaches the editor's page.
    Raises ValueError for a damaged one."""
    def num(v):   # (JSON allows Infinity and NaN, which int() refuses and the page can't read)
        return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)

    coll = m.get("collision") if isinstance(m, dict) else None
    if not isinstance(coll, list) or not 1 <= len(coll) <= MAX_TILES or not all(isinstance(v, int) and not isinstance(v, bool) for v in coll):
        raise ValueError("damaged tileset")
    out = {"name": name, "tiles": len(coll), "kind": m["kind"] if m.get("kind") in KINDS else "both",
           "collision": [v & 0xFF for v in coll]}
    lay = clean_layout(m.get("layout"), len(coll))
    if lay:
        out["layout"] = lay
    src = m.get("source")
    if isinstance(src, dict):
        st = src.get("scaled_to")
        out["source"] = {"width": int(src["width"]) if num(src.get("width")) else 0,
                         "height": int(src["height"]) if num(src.get("height")) else 0,
                         "scaled_to": [int(st[0]), int(st[1])] if isinstance(st, list) and len(st) == 2 and all(map(num, st)) else None}
    if m.get("rom") is not None:   # (made from the player's own ROM: the recipe, never the art; romtiles.py)
        from . import romtiles
        try:
            out["rom"] = romtiles.check_recipe(m["rom"])
        except romtiles.RomTilesError as e:
            raise ValueError("damaged tileset (ROM recipe: %s)" % e) from None
    return out


LAYOUT_MAX_COLS, LAYOUT_MAX_SLOTS = 512, 1 << 20
_WRITE = threading.RLock()   # (one read-change-write of a tileset's files at a time: physics and layout saves share them)


def _write_json(p, obj):
    """Write a JSON file whole or not at all (a temporary file put in its place). On Windows the swap fails while
    another request is reading the file: it tries again for a moment."""
    import time
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f)
    for attempt in range(20):
        try:
            os.replace(tmp, p)
            return
        except PermissionError:
            if attempt == 19:
                try:
                    os.remove(tmp)
                except OSError:
                    pass
                raise
            time.sleep(0.05)


def _remove(p):
    """Delete a file (gone already is fine); on Windows tried again for a moment while another request reads it."""
    import time
    for attempt in range(20):
        try:
            os.remove(p)
            return
        except FileNotFoundError:
            return
        except PermissionError:
            if attempt == 19:
                raise
            time.sleep(0.05)


def clean_layout(m, tiles):
    """A palette arrangement rebuilt from checked numbers: {cols, slots} with each tile 1..tiles-1 at most once
    (a later repeat or an unknown number becomes a blank slot) and trailing blank rows dropped; None if unusable."""
    if not isinstance(m, dict):
        return None
    cols, slots = m.get("cols"), m.get("slots")
    if not isinstance(cols, int) or isinstance(cols, bool) or not 1 <= cols <= LAYOUT_MAX_COLS:
        return None
    if not isinstance(slots, list) or len(slots) > LAYOUT_MAX_SLOTS:
        return None
    seen, out = set(), []
    for v in slots:
        ok = isinstance(v, int) and not isinstance(v, bool) and 0 < v < tiles and v not in seen
        out.append(v if ok else 0)
        if ok:
            seen.add(v)
    last = max((i for i, v in enumerate(out) if v), default=-1)
    rows = last // cols + 1 if last >= 0 else 0
    out = out[:rows * cols] + [0] * (rows * cols - len(out[:rows * cols]))
    return {"cols": cols, "slots": out} if rows else None


def load_meta(name):
    """A custom tileset's metadata, checked (see clean_meta)."""
    with open(path(name, "tileset.json"), encoding="utf-8") as f:
        return clean_meta(json.load(f), name)


def list_all():
    out = []
    if os.path.isdir(ROOT):
        for d in sorted(os.listdir(ROOT)):
            if not NAME_RE.match(d) or not os.path.exists(os.path.join(ROOT, d, "tileset.json")):
                continue
            try:
                m = load_meta(d)
            except (OSError, ValueError):
                continue          # a damaged tileset is skipped, not fatal
            row = {"name": d, "tiles": m["tiles"], "kind": m["kind"]}
            if m.get("rom"):
                from . import romtiles
                row["rom"] = romtiles.label(m["rom"])
                row["rom_game"] = m["rom"]["game"]
                row["missing"] = not os.path.exists(os.path.join(ROOT, d, "tiles.png")) or \
                    os.path.exists(os.path.join(ROOT, d, ROM_PLACEHOLDER))
            out.append(row)
    return out


ROM_PLACEHOLDER = "placeholder"   # (a ROM tileset whose picture this PC couldn't make yet: tiles.png is see-through)


def _save_atlas(name, atlas):
    """A tileset's picture, whole or as it was (it may replace the one of a tileset that is there)."""
    b = io.BytesIO()
    atlas.save(b, "PNG")
    saveio.write_whole(path(name, "tiles.png"), b.getvalue())


def import_rom(name, recipe, physics="empty", kind="both"):
    """Create (or replace) a custom tileset from a ROM recipe (romtiles.py; its sha256 is filled in here). The
    tileset.json keeps the recipe; tiles.png is made from the player's ROM and never shared."""
    from . import romtiles
    r = romtiles.check_recipe(recipe, need_sha=False)
    pic = romtiles.render(r, check=False)
    r["sha256"] = romtiles.picture_sha(pic)
    if "sha256" in recipe and recipe["sha256"] != r["sha256"]:
        raise ValueError("your ROM makes another picture than the one asked for")
    atlas, n, ids = slice_image(Image.fromarray(pic, "RGBA"))
    os.makedirs(path(name), exist_ok=True)
    _save_atlas(name, atlas)
    _remove(path(name, ROM_PLACEHOLDER))
    default = PHYSICS.get(physics, 0)
    meta = {"name": name, "tiles": n, "kind": kind if kind in KINDS else "both",
            "collision": [0] + [default] * (n - 1),
            "source": {"width": int(pic.shape[1]), "height": int(pic.shape[0]), "scaled_to": None},
            "cells": {"w": int(ids.shape[1]), "h": int(ids.shape[0]), "ids": ids.reshape(-1).tolist()},
            "rom": r}
    with _WRITE:
        _write_json(path(name, "tileset.json"), meta)
    return meta


def rebuild_rom(name):
    """Make a ROM tileset's tiles.png again from the player's own ROM (after a share pack brought only its recipe).
    Raises romtiles.RomTilesError (no ROM, another release) or ValueError."""
    from . import romtiles
    meta = load_meta(name)
    if not meta.get("rom"):
        raise ValueError("%s is not made from a ROM" % name)
    pic = romtiles.render(meta["rom"])
    atlas, n, _ = slice_image(Image.fromarray(pic, "RGBA"))
    if n != meta["tiles"]:
        raise ValueError("the ROM's picture cuts into %d tiles, the tileset has %d" % (n, meta["tiles"]))
    _save_atlas(name, atlas)
    _remove(path(name, ROM_PLACEHOLDER))
    return meta


def rom_record(project):
    """{"custom:<name>": recipe} of the level's ROM tilesets, saved in the level ("rom_tilesets"): a level names its tilesets only by
    folder, and another picture under that name would give it other tiles. What it says already stays while the level uses it (rom_troubles)."""
    from . import romtiles
    had, out, used = project.get("rom_tilesets"), {}, set(k for k in _used(project) if isinstance(k, str))
    for key in project.get("tilesets") or []:
        if not (isinstance(key, str) and key.startswith("custom:")):
            continue
        try:
            out[key] = romtiles.check_recipe((had if isinstance(had, dict) and key in used else {}).get(key))
        except ValueError:
            try:
                rom = load_meta(key[7:]).get("rom")
            except (OSError, ValueError):
                rom = None
            if rom:
                out[key] = rom
    return out


def _used(project):
    """The tilesets (their keys) that the level's tiles come from; all of them when its layers can't be read."""
    keys, nums = project.get("tilesets") or [], set()
    try:
        for layer in ("fg", "bg"):
            v = project.get(layer)
            nums |= set(np.unique(np.frombuffer(base64.b64decode(v), "<u4") >> 24).tolist()) if v else set()
    except (TypeError, ValueError):
        return list(keys)
    return [k for i, k in enumerate(keys) if i + 1 in nums]


def rom_troubles(project, opened=False):
    """Sentences for the author about each tileset the level uses that is gone here, or is another picture now (its folder
    deleted and the room imported again, or a level file brought from another PC). The level is never changed, but opened (from its file)
    notes in it which picture a level from before "rom_tilesets" needs: it can't have been painted with one that was mended since."""
    from . import romtiles
    rec, out = project.get("rom_tilesets"), []
    rec = dict(rec) if isinstance(rec, dict) else {}
    for key in dict.fromkeys(k for k in _used(project) if isinstance(k, str)):
        if not (key.startswith("custom:") and NAME_RE.match(key[7:])):
            continue
        name = key[7:]
        try:
            here = load_meta(name)
        except (OSError, ValueError):
            here = None
        try:
            want = romtiles.check_recipe(rec.get(key))
        except ValueError:
            want = romtiles.recipe_before(here["rom"]) if opened and here and here.get("rom") else None
            if want:
                rec[key] = want
        if (here and (not want or here.get("rom") == want)) or (not here and not want and os.path.isfile(path(name, "tiles.png"))):
            continue
        bring = "bring the folder tilesets/%s over from the PC or the backup where the level looks right" % name
        if here:
            out.append("The tileset %s is not the one this level was painted with, so its tiles are wrong here. The level itself is kept as it "
                       "is: %s, or paint those tiles again with a tileset you import under another name" % (name, bring))
        elif want and not os.path.exists(path(name, "tileset.json")) and romtiles.drawn_now(want):   # (a damaged one keeps its name taken)
            out.append("The tileset %s is not on this PC. The level itself is kept as it is: import %s (scale %d) again under that name, or %s" % (
                name, romtiles.label(want), want["scale"], bring))
        else:
            out.append("The tileset %s is not on this PC. The level itself is kept as it is: %s" % (name, bring))
    if opened and rec:
        project["rom_tilesets"] = rec
    return out


def placeholder_atlas(tiles):
    """A see-through tiles.png with room for `tiles` tiles: a ROM tileset this PC can't make yet still loads."""
    rows = max(1, (tiles + COLS - 1) // COLS)
    return Image.new("RGBA", (COLS * CELL, rows * CELL), (0, 0, 0, 0))


def slice_image(img, scale_to=None, default_physics=0):
    """RGBA image -> (atlas image, tile count, per-cell tile ids (h, w), cell size)."""
    img = img.convert("RGBA")
    if scale_to:
        img = img.resize((int(scale_to[0]), int(scale_to[1])), Image.LANCZOS)
    w_cells, h_cells = (img.width + CELL - 1) // CELL, (img.height + CELL - 1) // CELL
    a = np.zeros((h_cells * CELL, w_cells * CELL, 4), np.uint8)
    a[:img.height, :img.width] = np.asarray(img)
    cells = a.reshape(h_cells, CELL, w_cells, CELL, 4).transpose(0, 2, 1, 3, 4).reshape(-1, CELL * CELL * 4)
    empty = cells.reshape(-1, CELL * CELL, 4)[:, :, 3].max(1) == 0
    cells[empty] = 0
    uniq, inverse = np.unique(cells, axis=0, return_inverse=True)
    inverse = inverse.reshape(-1)
    zero = np.where(uniq.reshape(len(uniq), -1, 4)[:, :, 3].max(1) == 0)[0]
    order = np.arange(len(uniq))
    if len(zero):
        order = np.concatenate([[zero[0]], np.delete(order, zero[0])])
        remap = np.empty(len(uniq), np.int64)
        remap[order] = np.arange(len(uniq))
        tiles = uniq[order]
    else:
        remap = np.arange(len(uniq)) + 1
        tiles = np.concatenate([np.zeros((1, uniq.shape[1]), np.uint8), uniq])
    ids = remap[inverse].reshape(h_cells, w_cells)
    rows = (len(tiles) + COLS - 1) // COLS
    atlas = np.zeros((rows * CELL, COLS * CELL, 4), np.uint8)
    for i, t in enumerate(tiles.reshape(-1, CELL, CELL, 4)):
        r, c = divmod(i, COLS)
        atlas[r * CELL:(r + 1) * CELL, c * CELL:(c + 1) * CELL] = t
    return Image.fromarray(atlas), len(tiles), ids


def import_image(name, data, scale_to=None, physics="empty", kind="both"):
    """Create (or replace) a custom tileset from picture bytes. Returns its metadata incl. the cell map."""
    img = Image.open(io.BytesIO(data))
    if img.width * img.height > 8192 * 8192 or (scale_to and int(scale_to[0]) * int(scale_to[1]) > 8192 * 8192):
        raise ValueError("pictures up to 8192×8192 pixels")
    atlas, n, ids = slice_image(img, scale_to)
    os.makedirs(path(name), exist_ok=True)
    _save_atlas(name, atlas)
    default = PHYSICS.get(physics, 0)
    meta = {
        "name": name, "tiles": n, "kind": kind,
        "collision": [0] + [default] * (n - 1),
        "source": {"width": img.width, "height": img.height, "scaled_to": scale_to},
        "cells": {"w": int(ids.shape[1]), "h": int(ids.shape[0]), "ids": ids.reshape(-1).tolist()},
    }
    with _WRITE:
        _write_json(path(name, "tileset.json"), meta)
    return meta


def save_physics(name, collision):
    with _WRITE:
        meta = json.load(open(path(name, "tileset.json")))
        if len(collision) != meta["tiles"]:
            raise ValueError("collision list must have one value per tile")
        meta["collision"] = [int(v) & 0xFF for v in collision]
        _write_json(path(name, "tileset.json"), meta)
    return meta


def default_layout(name):
    """A custom tileset's palette as its picture was imported: each tile once, where the picture first shows it
    (repeats left blank, tiles the map doesn't place at the end). None without the import's cell map."""
    meta = json.load(open(path(name, "tileset.json")))
    cells, tiles = meta.get("cells"), int(meta.get("tiles") or 0)
    if not isinstance(cells, dict) or not isinstance(cells.get("ids"), list) or not isinstance(cells.get("w"), int):
        return None
    w, ids = max(1, cells["w"]), cells["ids"]
    if w > LAYOUT_MAX_COLS:   # (a picture wider than the widest palette: wrapped it would come out scrambled)
        return None
    seen, slots = set(), []
    for v in ids[:LAYOUT_MAX_SLOTS]:
        ok = isinstance(v, int) and 0 < v < tiles and v not in seen
        slots.append(v if ok else 0)
        if ok:
            seen.add(v)
    rest = [t for t in range(1, tiles) if t not in seen]
    if rest:
        slots += [0] * ((-len(slots)) % w) + rest
    return clean_layout({"cols": w, "slots": slots}, tiles)


def save_layout(name, layout):
    """Keep (or with None drop) a custom tileset's palette arrangement in its tileset.json."""
    with _WRITE:
        meta = json.load(open(path(name, "tileset.json")))
        lay = clean_layout(layout, int(meta["tiles"])) if layout is not None else None
        if layout is not None and not lay:
            raise ValueError("an arrangement needs columns and at least one tile")
        if lay:
            meta["layout"] = lay
        else:
            meta.pop("layout", None)
        _write_json(path(name, "tileset.json"), meta)
    return lay


def _layout_file(key, layer):
    if not re.match(r"^stage\w{1,16}\Z", key) or layer not in ("fg", "bg"):
        raise ValueError("bad library tileset key")
    return os.path.join(ROOT, "_layouts", "%s_%s.json" % (key, layer))


def library_layout(key, layer, tiles):
    """The saved arrangement of a library tileset: None when there is none (or only a damaged file). A file that can't
    be read just now is an error, never "nothing saved" (the next move would overwrite it)."""
    p = _layout_file(key, layer)
    try:
        with open(p, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return None
    except ValueError:
        return None
    return clean_layout(data, tiles)


def save_library_layout(key, layer, layout, tiles):
    p = _layout_file(key, layer)
    with _WRITE:
        if layout is None:
            _remove(p)
            return None
        lay = clean_layout(layout, tiles)
        if not lay:
            raise ValueError("an arrangement needs columns and at least one tile")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        _write_json(p, lay)
    return lay


def library_physics(key):
    if not re.match(r"^stage\w{1,16}\Z", key):
        raise ValueError("bad library tileset key")
    p = os.path.join(ROOT, "_physics", key + ".json")
    return json.load(open(p)) if os.path.exists(p) else {"fg": {}, "bg": {}}


def save_library_physics(key, data):
    if not re.match(r"^stage\w+\Z", key):
        raise ValueError("bad library tileset key")
    os.makedirs(os.path.join(ROOT, "_physics"), exist_ok=True)
    clean = {layer: {str(int(k)): int(v) & 0xFF for k, v in (data.get(layer) or {}).items()} for layer in ("fg", "bg")}
    with _WRITE:
        _write_json(os.path.join(ROOT, "_physics", key + ".json"), clean)
    return clean


def atlas_path(key, bg):
    """Atlas file for a project tileset key ('stageXX_YY' or 'custom:<name>')."""
    if key.startswith("custom:"):
        return path(key[7:], "tiles.png")
    return os.path.join(library.ROOT, "library", key, "tiles_%s.png" % ("bg" if bg else "fg"))
