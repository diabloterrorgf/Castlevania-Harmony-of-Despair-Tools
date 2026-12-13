"""A level's own pictures for hidden walls (eraseWall) and breakable walls (attackBreakWall).

The game draws such a wall with gimmick/<kind>/<kind><pack>_<picture>.dds from package <pack> (word 0 of its settings,
0 = the base game), picture = word 1: ewall for hidden walls, bwall for breakable ones. A level can bring its own by
shipping those files in its own package and naming its own package number as the pack.

In a level (the editor's project):
  "own_walls": {"ewall": [{"image": "<file in projects/assets>", "cells": {...}}, ...], "bwall": [...]}
     picture N of a kind is entry N; "cells" is the editor's painting it was made from (kept, never read here)
  a wall whose word 0 is OWN_PACK (-1) uses the level's own picture number word 1.
Building the package (build_package) writes the pictures used as <kind><pkg>_<NN>.dds (32-bit, as the base game's)
and sets word 0 to the package number; installing it under another number (chapterpack.install) renames them and
moves the walls that use them along.
"""
import os
import re
import struct

import numpy as np
from PIL import Image

from . import dds, library

OWN_PACK = 0xFFFFFFFF    # word 0 meaning "this level's own picture" (-1 as a signed word)
WALL_KINDS = {"eraseWall": "ewall", "attackBreakWall": "bwall"}
MAX_PICTURES = 32        # per kind and level on the Wrex route (toolcaps.limit("own_wall_pictures"))
MAX_SIDE = 1024          # pixels, either side (a picture is one texture in the console's memory)
ASSET_RE = re.compile(r"^(?!(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9]) *(?:\.|\Z))[A-Za-z0-9_\- .]{1,64}\.(png|jpg|jpeg)\Z",
                      re.I)   # (Windows' reserved device names refused)
FILE_RE = re.compile(r"^data/gimmick/(ewall|bwall)/(ewall|bwall)(\d\d)_(\d\d)\.dds\Z")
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
    """{kind: [asset file name or None]} from the level, names checked (a bad entry is None: a wall using it is refused)."""
    own = project.get("own_walls") if isinstance(project, dict) else None
    out = {}
    for kind in ("ewall", "bwall"):
        lst = own.get(kind) if isinstance(own, dict) else None
        out[kind] = []
        for e in (lst if isinstance(lst, list) else [])[:max_pictures()]:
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


def build(dst, pkg, placed, project, assets=ASSETS):
    """Write the level's own wall pictures that its walls use into the package folder `dst` (package number `pkg`) and
    point those walls at the package. `placed` is {"normal": {...gimmicks}, "hard": ...} as make_set takes it:
    changed in place (copies of the gimmick dicts). Returns the number of pictures written."""
    pics = pictures(project)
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
                if n > 99:
                    raise OwnWallError("own wall pictures are numbered 0-99")
                want.add(u)
                p = bytearray.fromhex(g["params"])   # (word 0 only: other words and any odd tail bytes stay as they are)
                if len(p) < 8:
                    p += bytes(8 - len(p))   # (word 1, the picture, as uses() read it: 0 when it was missing)
                struct.pack_into(">I", p, 0, pkg)
                g = dict(g, params=bytes(p).hex())
            out.append(g)
        placed[mode] = dict(pl, gimmicks=out)
    for kind, n in sorted(want):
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
