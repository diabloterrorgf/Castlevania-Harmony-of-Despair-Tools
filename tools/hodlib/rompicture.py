"""Generic ROM pictures: one whole picture of the player's own Rusty (PC-98) hard-disk image as a .png, as a mod's data says
(resource recipe kind "rom-picture", docs/research/ROM_ART_RECIPES.md 23). Meant for a format 2 character's "menu_art": a
portrait that no mod file has to carry.

  {"rom": "PC98-RUSTY", "file": "VS6_01.MAG", "crop": [left, top, right, bottom] in its pixels (optional: the whole),
   "clear": [[x, y], ...] (optional, up to 16 points in the picture before the crop: from each, the area of that one colour
   becomes transparent), "size": [w, h] (optional: nearest neighbour; the PC-98's pixels are 1.2 times taller than wide)}
  -> portrait.png

  parse(p), rom_spec(p), outputs(p), package_folders(p), carried(p), run(p, disc, read)
"""
import io
import re

from . import pc98


class RomPictureError(ValueError):
    pass


def _need(cond, what):
    if not cond:
        raise RomPictureError(what)


ROMS = {"PC98-RUSTY": {"source": "pc98-hdi", "name": "Rusty (PC-98)", "capability": "pc98-convert"}}
NAME = "portrait.png"
FILE_RE = re.compile(r"[A-Za-z0-9_\-]{1,8}\.MAG\Z", re.I)
MAX_CLEAR = 16
MAX_SIZE = 2048
KEYS = ("rom", "file", "crop", "clear", "size")


def _wholes(v, n, lo, hi):
    return isinstance(v, list) and len(v) == n and all(isinstance(x, int) and not isinstance(x, bool) and lo <= x <= hi for x in v)


def parse(p):
    """rom-picture params checked and normalised (RomPictureError)."""
    _need(isinstance(p, dict), "params are an object")
    extra = sorted(set(map(str, p)) - set(KEYS))
    _need(not extra, "unknown key(s) %s" % ", ".join(extra))
    _need(isinstance(p.get("rom"), str) and p["rom"] in ROMS, "rom is a game code the loader reads: %s" % ", ".join(
        "%s (%s)" % (k, v["name"]) for k, v in ROMS.items()))
    _need(isinstance(p.get("file"), str) and FILE_RE.match(p["file"]), "file: a .MAG picture of the disk, such as \"TITLE.MAG\"")
    out = {"rom": p["rom"], "file": p["file"]}
    if "crop" in p:
        c = p["crop"]
        _need(_wholes(c, 4, 0, pc98.MAX_MAG_SIDE) and c[0] < c[2] and c[1] < c[3], "crop: [left, top, right, bottom] in the picture's pixels")
        out["crop"] = list(c)
    if "clear" in p:
        c = p["clear"]
        _need(isinstance(c, list) and 1 <= len(c) <= MAX_CLEAR and all(_wholes(x, 2, 0, pc98.MAX_MAG_SIDE - 1) for x in c),
              "clear: 1 to %d points [x, y] in the picture" % MAX_CLEAR)
        out["clear"] = [list(x) for x in c]
    if "size" in p:
        _need(_wholes(p["size"], 2, 1, MAX_SIZE), "size: [w, h], 1 to %d each" % MAX_SIZE)
        out["size"] = list(p["size"])
    return out


def rom_spec(p):
    r = ROMS[p["rom"]]
    return {"kind": r["source"], "game_code": p["rom"], "inputs": (p["file"],), "fallback": False, "capability": r["capability"]}


def outputs(p):
    """{name: ("picture", name)}: no game file, as rom-icon's pictures."""
    return {NAME: ("picture", NAME)}


def package_folders(p):
    return ()


def carried(p):
    return {}


def _clear(w, h, px, x, y):
    """The area of one colour around (x, y) in px (colours, row after row) to None: neighbours left, right, above, below."""
    c = px[y * w + x]
    if c is None:   # (an earlier point's area)
        return
    todo = [(x, y)]
    px[y * w + x] = None
    while todo:
        x, y = todo.pop()
        for a, b in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
            if 0 <= a < w and 0 <= b < h and px[b * w + a] == c:
                px[b * w + a] = None
                todo.append((a, b))


def run(p, disc, read, carried_files=None):
    """{"portrait.png": bytes} from the player's disk."""
    from PIL import Image
    _need(disc is not None, "the recipe needs its disk image")
    _need(not carried_files, "a ROM picture recipe reads no file of the mod's")
    try:
        w, h, px, palette = pc98.mag(disc.read_file(p["file"]), p["file"])
    except pc98.Pc98Error as e:
        raise RomPictureError(str(e)) from None
    px = list(px)
    for x, y in p.get("clear", ()):
        _need(x < w and y < h, "clear: the point %d, %d is outside the picture (%dx%d)" % (x, y, w, h))
        _clear(w, h, px, x, y)
    colours = {None: bytes(4), **{i: bytes(c) + b"\xff" for i, c in enumerate(palette)}}
    im = Image.frombytes("RGBA", (w, h), b"".join(colours[c] for c in px))
    if "crop" in p:
        c = p["crop"]
        _need(c[2] <= w and c[3] <= h, "crop: the picture is %dx%d" % (w, h))
        im = im.crop(tuple(c))
    if "size" in p:
        im = im.resize(tuple(p["size"]), Image.NEAREST)
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return {NAME: buf.getvalue()}
