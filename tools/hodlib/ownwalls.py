"""A level's own pictures for hidden walls (eraseWall) and breakable walls (attackBreakWall).

The game draws such a wall with gimmick/<kind>/<kind><pack>_<picture>.dds from package <pack> (word 0 of its settings,
0 = the base game), picture = word 1: ewall for hidden walls, bwall for breakable ones. A level can bring its own by
shipping those files in its own package and naming its own package number as the pack.

In a level (the editor's project):
  "own_walls": {"ewall": [{"image": "<file in projects/assets>", "cells": {...}}, ...], "bwall": [...]}
     picture N of a kind is entry N; "cells" is the editor's painting it was made from: {w, h, bg, fg (base64 of u32 tile numbers),
     ts (the tilesets by slot)}. In a share pack an entry whose painting has tiles of the game goes without its picture and says
     "drawn": true; the importer draws it from its own game (paint, draw_missing). "stages" in an entry: the values of its maker's
     stages (gamepieces.stage_sha), as long as its picture couldn't be drawn here
  a wall whose word 0 is OWN_PACK (-1) uses the level's own picture number word 1.
Building the package (build_package) writes the pictures used as <kind><pkg>_<NN>.dds (32-bit, as the base game's)
and sets word 0 to the package number; installing it under another number (chapterpack.install) renames them and
moves the walls that use them along.
"""
import base64
import hashlib
import json
import os
import re
import struct
import time

import numpy as np
from PIL import Image

from . import dds, library, pkgnum

OWN_PACK = 0xFFFFFFFF    # word 0 meaning "this level's own picture" (-1 as a signed word)
WALL_KINDS = {"eraseWall": "ewall", "attackBreakWall": "bwall"}
MAX_PICTURES = 32        # per kind and level on the Wrex route (toolcaps.limit("own_wall_pictures"): 100 on an OpenHoD build)
DRAW_SECONDS = 10        # how long pictures are drawn from their paintings in one go (somebody's file must not cost minutes)
MAX_SHEETS = 120 << 20   # pixels of the sheets of tiles one painting may need (all of the game's have fewer)
MAX_SIDE = 1024          # pixels, either side (a picture is one texture in the console's memory)
ASSET_RE = re.compile(r"^(?!(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9]) *(?:\.|\Z))[A-Za-z0-9_\- .]{1,64}\.(png|jpg|jpeg)\Z",
                      re.I)   # (Windows' reserved device names refused)
FILE_RE = re.compile(r"^data/gimmick/(ewall|bwall)/(ewall|bwall)(%s)_([0-9]{2})\.dds\Z" % pkgnum.NUM)
ASSETS = os.path.join(library.ROOT, "projects", "assets")


def max_pictures(exe=None):
    from . import toolcaps
    return toolcaps.limit("own_wall_pictures", exe)


class OwnWallError(ValueError):
    pass


def words(params_hex):
    b = bytes.fromhex(params_hex or "")
    return [struct.unpack_from(">I", b, i)[0] for i in range(0, len(b) - 3, 4)]


def pictures(project):
    """{kind: [asset file name or None]} from the level, names checked (a bad entry is None: a wall using it is refused).
    Never cut to max_pictures(): build() refuses a wall whose picture is past it, and a share pack carries them all."""
    own = project.get("own_walls") if isinstance(project, dict) else None
    out = {}
    for kind in ("ewall", "bwall"):
        lst = own.get(kind) if isinstance(own, dict) else None
        out[kind] = []
        for e in (lst if isinstance(lst, list) else []):
            name = os.path.basename(str(e.get("image") or "")) if isinstance(e, dict) else ""
            out[kind].append(name if ASSET_RE.match(name) else None)
    return out


def uses(gimmick):
    """(kind, picture) when this placed gimmick is a wall using the level's own picture, else None."""
    if not isinstance(gimmick, dict):
        return None
    kind = WALL_KINDS.get(str(gimmick.get("name") or "").lstrip("+"))
    if not kind:
        return None
    try:
        w = words(gimmick.get("params"))
    except ValueError:
        return None
    if not w or w[0] != OWN_PACK:
        return None
    return kind, (w[1] if len(w) > 1 else 0)


def used(project):
    """Whether a wall of the level uses one of its own pictures (a newer level format and share pack). Pictures no wall
    uses don't count: an older editor or loader can't trip over them."""
    from .survivalarena import PLACEMENT_MODES
    return any(uses(g) for m in PLACEMENT_MODES for g in ((project.get(m) or {}).get("gimmicks") or []))


def _painting(cells, tilesets=()):
    """A painting looked through before a picture is opened: (w, h, its tilesets, [background's cells, foreground's]). Raises
    ValueError. tilesets: the level's, for a painting that doesn't name its own."""
    if not isinstance(cells, dict):
        raise ValueError("a damaged painting")
    w, h, ts = cells.get("w"), cells.get("h"), cells.get("ts") if isinstance(cells.get("ts"), list) else tilesets
    if not (type(w) is int and type(h) is int and 1 <= w <= MAX_SIDE // 16 and 1 <= h <= MAX_SIDE // 16 and isinstance(ts, (list, tuple))):
        raise ValueError("a damaged painting")
    layers = []
    for n in ("bg", "fg"):
        a = np.frombuffer(base64.b64decode(str(cells.get(n) or ""), validate=True), "<u4")
        if a.size != w * h or ((a > 0) & (a >> 24 == 0)).any() or any(v > len(ts) or not isinstance(ts[v - 1], str) or not _tileset_ok(ts[v - 1]) for v in _slots(a)):
            raise ValueError("a damaged painting")
        layers.append(a)
    return w, h, ts, layers


def _slots(a):
    return {int(v) for v in np.unique(a >> 24)} - {0}


def _tiles_of(cells, tilesets=()):
    """The tilesets a painting really has tiles of."""
    _, _, ts, layers = _painting(cells, tilesets)
    return {ts[v - 1] for a in layers for v in _slots(a)}


def stages_in(cells, tilesets=()):
    """The game's stages a painting has tiles of; none of a damaged one."""
    try:
        return {k for k in _tiles_of(cells, tilesets or ()) if k.startswith("stage")}
    except ValueError:
        return set()


def paint(cells, tilesets=(), room=None):
    """The picture of a painting (RGBA array), as the editor's painter draws it: the background's tiles, the foreground's over them.
    Raises ValueError (or OSError: a tileset that isn't here, or a ROM's whose tiles this PC couldn't draw yet). One sheet of tiles
    is open at a time, each once; room: [pixels of sheets that may still be opened]."""
    from . import tilesets as sets
    w, h, ts, layers = _painting(cells, tilesets)
    sheets = {}
    for k, a in enumerate(layers):
        for v in _slots(a):
            key, at = ts[v - 1], a >> 24 == v
            for bg in (False, True) if key.startswith("stage") else (False,):
                part = at & ((a & 0x800000 > 0) == bg) if key.startswith("stage") else at
                if part.any():
                    sheets.setdefault((key, bg), []).append((k, np.flatnonzero(part), (a[part] & 0x7FFFFF).astype(int)))
    pictures_ = np.zeros((2, h * 16, w * 16, 4), np.uint8)
    files = {}
    for key, bg in sheets:                       # (each tile is there: seen before the first sheet is read)
        if key.startswith("custom:") and os.path.exists(sets.path(key[7:], sets.ROM_PLACEHOLDER)):
            raise OSError("the tiles of %s are not drawn yet" % key)
        with Image.open(sets.atlas_path(key, bg)) as im:
            size = im.size
        if size[0] != 64 * 16 or max(int(t.max()) for _, _, t in sheets[key, bg]) >= 64 * (size[1] // 16):
            raise ValueError("a tile that isn't in %s" % key)
        if room is not None:
            room[0] -= size[0] * size[1]
            if room[0] < 0:
                raise OSError("too many sheets of tiles")
        files[key, bg] = sets.atlas_path(key, bg)
    for q, path in files.items():
        with Image.open(path) as im:
            sheet = np.asarray(im.convert("RGBA"))
        for k, cells_, tiles in sheets[q]:
            for i, t in zip(cells_.tolist(), tiles.tolist()):
                y, x, r, c = i // w * 16, i % w * 16, t // 64 * 16, t % 64 * 16
                pictures_[k, y:y + 16, x:x + 16] = sheet[r:r + 16, c:c + 16]
        del sheet
    under, over = pictures_.astype(np.float64)
    a, b = over[..., 3:] / 255, under[..., 3:] / 255
    alpha = a + b * (1 - a)
    rgb = np.where(alpha > 0, (over[..., :3] * a + under[..., :3] * b * (1 - a)) / np.maximum(alpha, 1e-9), 0)
    return np.rint(np.concatenate([rgb, alpha * 255], axis=-1)).astype(np.uint8)


def _tileset_ok(key):
    from . import tilesets
    return bool(re.match(r"stage\d\d_\d\d\Z", key) or key.startswith("custom:") and tilesets.NAME_RE.match(key[7:]))


def _entries(project):
    own = project.get("own_walls") if isinstance(project, dict) else None
    for kind in ("ewall", "bwall"):
        lst = own.get(kind) if isinstance(own, dict) else None
        for i, e in enumerate(lst if isinstance(lst, list) else []):
            if isinstance(e, dict):
                yield kind, i, e


def drawn(project):
    """Whether a level in a share pack has walls that the importer draws."""
    return any(e.get("drawn") is True for _, _, e in _entries(project))


def drawn_name(name, cells):
    """The file name of a wall picture that is drawn from a painting: the painting is in it, so that two never share a file, also
    when neither could be drawn yet."""
    stem = re.sub(r"_[0-9a-f]{12}\Z", "", os.path.splitext(name)[0])[:45]
    return "%s_%s.png" % (stem, hashlib.sha256(json.dumps(cells, sort_keys=True).encode()).hexdigest()[:12])


def without_drawn(project, assets=ASSETS):
    """(the level for a share pack, the picture files that stay out of it): a wall's picture that is just its painting, with tiles of
    the game in it, isn't carried. A picture that is something else (changed by hand) goes as it is. Every custom tileset such a
    painting has tiles of stands in the sent level's "tilesets", so that it comes along."""
    out, names, keep = project, set(), set()
    for kind, i, e in _entries(project):
        name = os.path.basename(str(e.get("image") or ""))
        try:
            cells = e.get("cells")
            ts = _painting(cells, project.get("tilesets") or [])[2]
            used = _tiles_of(cells, ts)
            custom = [k for k in sorted(used) if not k.startswith("stage") and k not in (out.get("tilesets") or [])]
            # (one that isn't drawn here yet, for want of its tiles, goes along by name too)
            same = any(k.startswith("stage") for k in used) and len(out.get("tilesets") or []) + len(custom) <= 254 and \
                (not os.path.exists(os.path.join(assets, name)) or _alike(load_picture(name, assets), paint(cells, ts)))
        except (KeyError, TypeError, ValueError, IndexError, OSError):
            same = False
        if not same:
            keep.add(name)
            continue
        if out is project:
            out = dict(project, own_walls={k: list(v) if isinstance(v, list) else v for k, v in project["own_walls"].items()})
        out["tilesets"] = list(out.get("tilesets") or []) + custom
        # ("stages": its maker's values, of one that is passed on undrawn; one drawn here is of this PC's stages, as the manifest has them)
        waits = not os.path.exists(os.path.join(assets, name))
        out["own_walls"][kind][i] = dict({k: v for k, v in e.items() if waits or k != "stages"}, drawn=True, cells=dict(cells, ts=list(ts)))
        names.add(name)
    return out, names - keep


def painted_stages(project):
    """The game's stages the level's wall paintings have tiles of."""
    return {k for _, _, e in _entries(project) for k in stages_in(e.get("cells"), project.get("tilesets"))}


def _alike(a, b):
    """The same picture, but for a browser's rounding of see-through pixels."""
    if a.shape != b.shape:
        return False
    a, b = a.astype(int), b.astype(int)
    return bool((abs(a[..., 3] - b[..., 3]) <= 2).all() and (abs(a[..., :3] - b[..., :3])[b[..., 3] > 127] <= 3).all())


def undrawn(project, assets=ASSETS):
    """The file names of the walls whose picture is still to be drawn from its painting."""
    return [os.path.basename(str(e.get("image"))) for _, _, e in _entries(project)
            if isinstance(e.get("cells"), dict) and isinstance(e.get("image"), str) and ASSET_RE.match(os.path.basename(e["image"])) and
            not os.path.exists(os.path.join(assets, os.path.basename(e["image"])))]


def draw_missing(project, assets=ASSETS, seconds=DRAW_SECONDS):
    """Draws the wall pictures whose file isn't there from their paintings, but not from a stage that is another one than its maker's
    (an entry's "stages", which goes once it is drawn); returns the names of those it couldn't draw. It stops after some seconds:
    the rest is drawn the next time."""
    from . import gamepieces
    failed, until, here, todo = [], time.monotonic() + seconds, {}, set(undrawn(project, assets))
    for _, _, e in _entries(project) if todo else ():
        name = os.path.basename(str(e.get("image") or ""))
        path = os.path.join(assets, name)
        if name not in todo or not name.lower().endswith(".png"):
            continue
        if os.path.exists(path):                 # (two walls with one picture)
            e.pop("stages", None)
            continue
        try:
            if time.monotonic() > until:
                raise OSError("too many at once")
            for k in _tiles_of(e["cells"], project.get("tilesets") or []) & set(gamepieces.clean_shas(e.get("stages"))):
                if here.setdefault(k, gamepieces.stage_sha(k)) != e["stages"][k]:
                    raise OSError("%s here is not the one it was painted with" % k)
            picture = Image.fromarray(paint(e["cells"], project.get("tilesets") or [], [MAX_SHEETS]), "RGBA")
            os.makedirs(assets, exist_ok=True)
            picture.save(path + ".new", "PNG")
            os.replace(path + ".new", path)
            e.pop("stages", None)
        except (ValueError, OSError, TypeError, KeyError, IndexError):
            failed.append(name)
    return failed


def load_picture(name, assets=ASSETS):
    """The picture as RGBA, checked (size, readable)."""
    path = os.path.join(assets, name)
    try:
        im = Image.open(path)
        im.load()
    except (OSError, ValueError) as e:
        raise OwnWallError("own wall picture %s can't be read (%s)" % (name, e))
    if not (1 <= im.width <= MAX_SIDE and 1 <= im.height <= MAX_SIDE):
        raise OwnWallError("own wall picture %s is %d x %d px: at most %d x %d" % (name, im.width, im.height, MAX_SIDE, MAX_SIDE))
    return np.asarray(im.convert("RGBA"))


def build(dst, pkg, placed, project, assets=ASSETS, notes=None):
    """Write the level's own wall pictures that its walls use into the package folder `dst` (package number `pkg`) and
    point those walls at the package. `placed` is {"normal": {...gimmicks}, "hard": ...} as make_set takes it:
    changed in place (copies of the gimmick dicts). Returns the number of pictures written. notes: a list that gets what the
    maker should know."""
    from . import toolcaps
    pics, most = pictures(project), max_pictures()
    want = set()
    from .survivalarena import PLACEMENT_MODES
    for mode in PLACEMENT_MODES:   # (the difficulties and the Survival layer only: placed may be the whole level)
        pl = placed.get(mode)
        if not isinstance(pl, dict) or not isinstance(pl.get("gimmicks"), list):
            continue
        out = []
        for g in pl.get("gimmicks") or []:
            u = uses(g)
            if u:
                kind, n = u
                if not (0 <= n < len(pics[kind]) and pics[kind][n]):
                    raise OwnWallError("a %s uses the level's own picture %d, which the level does not have (Picture: own %d)"
                                       % ("hidden wall" if kind == "ewall" else "breakable wall", n, n))
                if n >= most:   # (most is at most 100: the file name holds two digits)
                    raise OwnWallError("a %s uses the level's own picture %d: at most %d own pictures of each kind (0-%d) on %s"
                                       % ("hidden wall" if kind == "ewall" else "breakable wall", n, most, most - 1, toolcaps.game_name()))
                want.add(u)
                p = bytearray.fromhex(g["params"])   # (word 0 only: other words and any odd tail bytes stay as they are)
                if len(p) < 8:
                    p += bytes(8 - len(p))   # (word 1, the picture, as uses() read it: 0 when it was missing)
                struct.pack_into(">I", p, 0, pkg)
                g = dict(g, params=bytes(p).hex())
            out.append(g)
        placed[mode] = dict(pl, gimmicks=out)
    if want and undrawn(project, assets):
        draw_missing(project, assets)
    waiting, see_through = set(undrawn(project, assets)), []
    for kind, n in sorted(want):
        if pics[kind][n] in waiting:             # (its tiles are of a DLC this PC doesn't have: the level can be built all the same)
            try:
                w, h = _painting(project["own_walls"][kind][n]["cells"], project.get("tilesets") or [])[:2]
            except ValueError:
                w, h = 1, 1
            img = np.zeros((h * 16, w * 16, 4), np.uint8)
            see_through.append("own %d of the %s walls" % (n, "hidden" if kind == "ewall" else "breakable"))
        else:
            img = load_picture(pics[kind][n], assets)
        h, w = img.shape[:2]
        ph, pw = -(-h // 16) * 16, -(-w // 16) * 16
        if (ph, pw) != (h, w):   # (every wall picture the game ships is a multiple of 16 px: see-through to the right/below)
            pad = np.zeros((ph, pw, 4), np.uint8)
            pad[:h, :w] = img
            img = pad
        d = os.path.join(dst, "data", "gimmick", kind)
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "%s%02d_%02d.dds" % (kind, pkg, n)), "wb") as f:
            f.write(dds.encode_argb(np.ascontiguousarray(img), mips=1))   # (32-bit, no mipmaps: as the base game's)
    if see_through and notes is not None:
        notes.append("Wall pictures that aren't drawn yet (their tiles aren't here, or there were too many at once) are see-through: %s" % ", ".join(see_through))
    return len(want)


def in_package(names, pkg):
    """{(kind, picture)} of the own wall pictures a package carries for its number `pkg` (names relative to the
    package folder, with /)."""
    out = set()
    for n in names:
        m = FILE_RE.match(n)
        if m and m.group(1) == m.group(2) and int(m.group(3)) == pkg:
            out.add((m.group(1), int(m.group(4))))
    return out


def rename(filename, old_pkg, new_pkg):
    """A wall picture's file name for the package's new number (other names unchanged)."""
    return re.sub(r"^(ewall|bwall)%02d(?=_\d\d\.dds$)" % old_pkg, lambda m: "%s%02d" % (m.group(1), new_pkg), filename)


def renumber_set(setfile, own, old_pkg, new_pkg):
    """Point the walls of a parsed SetFile that use the package's own pictures (`own` from in_package) at its new
    number. Returns how many changed."""
    n = 0
    for g in setfile.gimmicks:
        kind = WALL_KINDS.get(g.name.lstrip("+"))
        if not kind or len(g.params) < 8:
            continue
        w0, w1 = struct.unpack_from(">II", g.params, 0)
        if w0 == old_pkg and (kind, w1) in own:
            p = bytearray(g.params)
            struct.pack_into(">I", p, 0, new_pkg)
            g.params = bytes(p)
            n += 1
    return n


def asset_names(project):
    """The asset files the level's own wall pictures need (for share packs)."""
    return {n for lst in pictures(project).values() for n in lst if n}
