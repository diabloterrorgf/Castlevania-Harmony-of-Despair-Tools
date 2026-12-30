"""A behaviour mod's own textures (spec v0.52, "assets.textures"): the mod's PNG pictures made into one sprite
the game's sprite draw takes, on the player's machine, from the mod's files only (no game file is read).

  stem(mod_id)                 "tx" + the first 6 hex digits of sha1(mod id): the sprite's file stem
  files(mod_id, textures, read) -> (files, info, notes)
      textures  [{"id", "png"}] (behaviourmod.parse_assets' "textures")
      read      read(mod file name) -> bytes (the mod's own files)
      files     {game path: bytes}: data/opd/skill/p_<stem>.opd, f_<stem>.csr, f_<stem>1.csr, ... f_<stem>f.csr (one hex digit: page names fit the
                   opd's 15-byte field), c_<stem>.col
      info      {id: {"path": the .opd's game path, "frame": k, "w", "h"}} (the "assets" data file's "textures")
      notes     ["texture glow: 37 colours reduced to 15", ...]
  Raises TextureError.

Texture k is frame k: one part, the whole picture at page k (0, 0), palette row k, pivot at its top-left corner, no
hitboxes, no animations. Written by the from-scratch writers (scratch/opdfile.py, scratch/csrcol.py) the own enemies'
sprites use. A picture: PNG, 2-128 pixels each way, even sizes (the game draws part sizes rounded up to even), alpha
below 128 transparent, at most 15 opaque colours (more: reduced by median cut, with a note).
"""
import hashlib
import io

import numpy as np

from .scratch import artpack, csrcol, opdfile

FOLDER = "data/opd/skill/"     # (the game's own folder: the HoD proxy adds new files to folders the game has)
PER_SPRITE = 16   # (a sprite holds so many, a page and a palette row each; more textures are more sprites)
MAX_SIZE = csrcol.PAGE
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


class TextureError(ValueError):
    pass


def stem(mod_id):
    return "tx" + hashlib.sha1(mod_id.encode("utf-8")).hexdigest()[:6]


def names(mod_id, count, part=0):
    """(opd, [csr pages], col) file names for count textures of the mod's sprite number part (0: its only one up to 16)."""
    s = stem("%s/%d" % (mod_id, part) if part else mod_id)
    return "p_%s.opd" % s, ["f_%s%s.csr" % (s, "%x" % k if k else "") for k in range(count)], "c_%s.col" % s


def _picture(tid, data):
    from PIL import Image
    if not isinstance(data, (bytes, bytearray)) or not bytes(data[:8]) == PNG_MAGIC:
        raise TextureError("texture %s: not a PNG" % tid)
    try:
        with Image.open(io.BytesIO(bytes(data))) as im:
            w, h = im.size
            if not (2 <= w <= MAX_SIZE and 2 <= h <= MAX_SIZE) or w % 2 or h % 2:
                raise TextureError("texture %s: %dx%d; a texture is 2-%d pixels each way, even sizes" % (
                    tid, w, h, MAX_SIZE))
            return np.asarray(im.convert("RGBA"))
    except TextureError:
        raise
    except Exception as e:   # (PIL raises many kinds for a broken file)
        raise TextureError("texture %s: the PNG can't be read (%s)" % (tid, e)) from None


def _indexed(tid, rgba, notes):
    """(h, w) indices 0-15 (0 transparent) and the row's 16 colours."""
    opaque = rgba[..., 3] >= artpack.ALPHA_CUT
    rgb = rgba[..., :3]
    info = {}
    pal = artpack._reduce(rgb[opaque], 15, info) if opaque.any() else []
    if info.get("colours", 0) > 15:
        notes.append("texture %s: %d colours reduced to 15" % (tid, info["colours"]))
    idx = np.zeros(opaque.shape, np.uint8)
    if pal:
        idx[opaque] = artpack._nearest(rgb[opaque][None, :, :], pal)[0]
    row = [(0, 0, 0)] + [tuple(c) for c in pal]
    return idx, row + [(0, 0, 0)] * (16 - len(row))


def files(mod_id, textures, read):
    textures = list(textures)
    if not textures:
        raise TextureError("no textures")
    out, info, notes = {}, {}, []
    for part in range(0, len(textures), PER_SPRITE):
        o, i, n = _sprite(mod_id, part // PER_SPRITE, textures[part:part + PER_SPRITE], read)
        if set(o) & set(out):   # (two stems of one mod alike)
            raise TextureError("two of the textures' sprites have the same file name: rename the mod's id")
        out.update(o), info.update(i), notes.extend(n)
    return out, info, notes


def _sprite(mod_id, part, textures, read):
    """files' work for one sprite of up to PER_SPRITE textures."""
    opd_name, page_names, col_name = names(mod_id, len(textures), part)
    notes, out, info, rows, frames = [], {}, {}, [], []
    for k, t in enumerate(textures):
        try:
            data = read(t["png"])
        except (KeyError, OSError):
            data = None
        if data is None:
            raise TextureError("texture %s: %s is not in the mod" % (t["id"], t["png"]))
        rgba = _picture(t["id"], data)
        h, w = rgba.shape[:2]
        idx, row = _indexed(t["id"], rgba, notes)
        page = np.zeros((csrcol.PAGE, csrcol.PAGE), np.uint8)
        page[:h, :w] = idx
        out[FOLDER + page_names[k]] = csrcol.write_csr(page)
        rows.append(row)
        part = opdfile.Part(0, 0, k, 0, 0, w, h, pal=k)
        frames.append(opdfile.Frame(("t%d" % k)[:15], 0, 0, parts=[part]))
        info[t["id"]] = {"path": FOLDER + opd_name, "frame": k, "w": w, "h": h}
    try:
        opd = opdfile.OpdFile(col_name, page_names, frames, []).write()
        back = opdfile.read(opd)
    except opdfile.OpdError as e:
        raise TextureError("the textures' sprite: %s" % e) from None
    if len(back.frames) != len(frames):
        raise TextureError("the textures' sprite does not read back")
    out[FOLDER + opd_name] = opd
    out[FOLDER + col_name] = csrcol.write_col(rows)
    return out, info, notes
