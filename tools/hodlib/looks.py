"""Extra colors and alternate sprites of a character ("looks", docs/research/OPENHOD_LOOKS.md): a look's own body .opd and
palette, made on the player's PC from the character's body as it is installed.

  make(look, body, files)    {file name: bytes}, "color" or "sprite", the body's file name, notes
  check_frames(names)        the "frames" folder's file names, checked when a manifest is read

Pure functions: no loader state, nothing installed. look: a hodmod2.Look; body: a Body; files: the mod's own.

Every file made here is named by the look's UUID and by what is in it, since the game keeps sprites, pages and palettes by
their bare names: a look that changed never meets its old palette. The character's own pages keep their names and bytes, so
the game shares them with the character's body. A look changes pictures and colors alone: make() compares the
frame count, the hit boxes, the pivots and the animations with the character's own and refuses any difference.
"""
import colorsys
import dataclasses
import hashlib
import io
import re
import struct

import numpy as np

from . import bodyrows, moveart
from .scratch import artpack, csrcol, opdfile

FOLDER = "data/opd/player/l/"      # (in the shared package)
COSTUMES = 8                       # (the game's own colors: palette rows 0-7)
MAX_PAGES = 0x1000                 # (the 3 hex digits of a page's name)
MAX_SIDE = 1024                    # (px of a picture in "frames")
# The weapons whose picture has the color of the character's costume: {character host template: (rows of a costume, .opd files)}.
# Their color numbers are the body's. (Soma's p_wp61 has placeholder colors in rows 1-7: left as it is.)
EFFECTS = {"soma": (1, ("p_wp64", "p_wp62", "p_wp63")), "charlotte": (2, ("p_wp79", "p_wp76", "p_wpa0"))}
EFFECT_FOLDER = "data/opd/weapon/wp/"
FRAME_RE = re.compile(r"([0-9]{1,5})(?:_(-?[0-9]{1,4})_(-?[0-9]{1,4}))?\.png", re.I)


class LookError(ValueError):
    pass


@dataclasses.dataclass(frozen=True)
class Effect:
    """A weapon drawn in the costume's colors: the .opd's file name in EFFECT_FOLDER, {file name: bytes} as in Body, and how
    many palette rows one costume has."""
    opd: str
    files: dict
    rows: int


@dataclasses.dataclass(frozen=True)
class Body:
    """A character's body: opd, the .opd's file name, and files {file name: bytes}: that .opd, its pages and its palette.
    effects: the Effects that take its colors."""
    opd: str
    files: dict
    effects: tuple = ()


@dataclasses.dataclass(frozen=True)
class Made:
    files: dict       # ({file name: bytes})
    kind: str         # ("color" | "sprite")
    opd: str          # (the body's file name)
    notes: tuple
    effects: tuple = ()   # ((the game's file, its file name here))


def check_frames(names):
    """{frame number: file name} of the pictures in a "frames" folder. Raises LookError."""
    out = {}
    for n in names:
        m = FRAME_RE.fullmatch(n)
        if not m:
            raise LookError("%s: a picture is named by its frame's number: 0012.png, or 0012_-4_0.png with its place" % n)
        if int(m.group(1)) in out:
            raise LookError("%s and %s are the same frame" % (out[int(m.group(1))], n))
        out[int(m.group(1))] = n
    return out


# ------------------------------------------------------------------ colors
def _turned(rgb, r):
    """A color with "recolor"'s hue, saturation and brightness."""
    h, s, v = colorsys.rgb_to_hsv(*(x / 255 for x in rgb))
    got = colorsys.hsv_to_rgb((h + r.get("hue", 0) / 360) % 1, min(1, s * r.get("saturation", 1)), min(1, v * r.get("brightness", 1)))
    return tuple(int(round(x * 255)) for x in got)


def _picture(raw, what):
    try:
        return moveart._png(raw, what)
    except moveart.ArtError as e:
        raise LookError(str(e)) from None


def _differ(rows):
    """The color numbers that aren't the same in the character's 8 colors."""
    return {i for i in range(1, 16) if len({rows[r][i][:3] for r in range(COSTUMES)}) > 1}


def row_of(look, rows, files, differ):
    """The look's 16 colors [(r, g, b, t)] from the character's 8 rows of them (t: how transparent, kept). differ: _differ of
    the body's rows."""
    start = look.recolor.get("color", look.base) if look.recolor else look.base
    out = list(rows[start])
    if look.palette:
        p = _picture(files[look.palette], look.palette)
        if p.shape[1] != 16:
            raise LookError("%s: a palette picture is 16 pixels wide (%d here)" % (look.palette, p.shape[1]))
        out = [out[0]] + [tuple(int(x) for x in p[0, i, :3]) + (out[i][3],) for i in range(1, 16)]
    if look.recolor:
        # (a character whose 8 colors are all alike: nothing tells its clothes from its skin)
        change = set(range(1, 16)) if look.recolor.get("all") or not differ else differ
        for i in change - set(look.recolor.get("keep", ())):
            out[i] = _turned(out[i][:3], look.recolor) + (out[i][3],)
    for i, rgb in look.colors.items():
        out[i] = tuple(bytes.fromhex(rgb)) + (out[i][3],)
    return out


def _stored(c, top):
    """A color as a palette file holds it."""
    return bytes(csrcol._down(int(c[k]), top) for k in (2, 1, 0))


def _put_row(col, r, colors, top):
    for i, c in enumerate(colors):
        at = 0x20 + (r * 16 + i) * 4
        col[at:at + 4] = _stored(c, top) + bytes([c[3] if len(c) > 3 else 0])


# ------------------------------------------------------------------ pictures
class _Pages:
    """New pages for the frames whose pictures change."""

    def __init__(self):
        self.tiles, self.at, self.uses = [], {}, []   # (uses: (the opd's part, its tile))

    def parts(self, idx, x, y, pal):
        """The parts that draw an (h, w) array of color numbers (0: nothing) with its corner at (x, y)."""
        ys, xs = np.nonzero(idx)
        if not len(ys):
            return []
        out = []
        for ty in range(int(ys.min()), int(ys.max()) + 1, csrcol.PAGE):
            for tx in range(int(xs.min()), int(xs.max()) + 1, csrcol.PAGE):
                cut = idx[ty:min(ty + csrcol.PAGE, int(ys.max()) + 1), tx:min(tx + csrcol.PAGE, int(xs.max()) + 1)]
                if not cut.any():
                    continue
                h, w = cut.shape
                t = np.zeros((h + h % 2, w + w % 2), np.uint8)   # (the game draws even sizes)
                t[:h, :w] = cut
                key = t.shape, t.tobytes()
                if key not in self.at:
                    self.at[key] = len(self.tiles)
                    self.tiles.append(t)
                p = opdfile.Part(x + tx, y + ty, 0, 0, 0, t.shape[1], t.shape[0], pal, 0)
                self.uses.append((p, self.at[key]))
                out.append(p)
        return out

    def done(self, first):
        """The pages [128x128 array], numbered from `first` in the parts."""
        if not self.tiles:
            return []
        pos = artpack.shelves([t.shape for t in self.tiles])
        pages = [np.zeros((csrcol.PAGE, csrcol.PAGE), np.uint8) for _ in range(1 + max(p for p, _u, _v in pos))]
        for (pg, u, v), t in zip(pos, self.tiles):
            pages[pg][v:v + t.shape[0], u:u + t.shape[1]] = t
        for p, k in self.uses:
            p.page, p.u, p.v = pos[k][0] + first, pos[k][1], pos[k][2]
        return pages


def _box(frame):
    """(x0, y0, x1, y1) of a frame's picture in the file's coordinates, None without one."""
    if not frame.parts:
        return None
    return (min(p.x for p in frame.parts), min(p.y for p in frame.parts),
            max(p.x + p.w for p in frame.parts), max(p.y + p.h for p in frame.parts))


def _drawn(frame, pages):
    """(colors, palettes) of a frame's picture: which color number and which of the palette's rows each pixel has."""
    x0, y0, x1, y1 = _box(frame)
    idx, pal = np.zeros((y1 - y0, x1 - x0), np.uint8), np.zeros((y1 - y0, x1 - x0), np.uint8)
    for p in frame.parts:   # (back to front)
        if p.page >= len(pages):   # (some of the game's own parts name a page that isn't there)
            continue
        t = pages[p.page][p.v:p.v + p.h, p.u:p.u + p.w]
        t = t[:, ::-1] if p.flip & 2 else t
        t = t[::-1] if p.flip & 1 else t
        at = np.s_[p.y - y0:p.y - y0 + t.shape[0], p.x - x0:p.x - x0 + t.shape[1]]
        m = t > 0
        idx[at][m], pal[at][m] = t[m], p.pal
    return idx, pal


def _mosaic(idx, pal, n, ox, oy):
    """The picture in blocks of n x n pixels, each the color most of its pixels have. ox, oy: the corner's place from the
    frame's pivot (the blocks stand still from frame to frame). -> (colors, palettes, x and y the corner moved by)."""
    dx, dy = ox % n, oy % n
    h, w = -(-(idx.shape[0] + dy) // n) * n, -(-(idx.shape[1] + dx) // n) * n
    v = np.zeros((h, w), np.int32)
    v[dy:dy + idx.shape[0], dx:dx + idx.shape[1]] = np.where(idx > 0, pal.astype(np.int32) * 16 + idx, 0)
    b = np.sort(v.reshape(h // n, n, w // n, n).swapaxes(1, 2).reshape(-1, n * n), axis=1)
    # (the longest run of equal values in a sorted block)
    run, best, size = np.ones(len(b), np.int32), b[:, 0].copy(), np.ones(len(b), np.int32)
    for k in range(1, n * n):
        run = np.where(b[:, k] == b[:, k - 1], run + 1, 1)
        better = run > size
        best[better], size[better] = b[better, k], run[better]
    out = best.reshape(h // n, w // n).repeat(n, 0).repeat(n, 1)
    return (out % 16).astype(np.uint8), (out // 16).astype(np.uint8), -dx, -dy


def _own_frames(look, files, o, row, top):
    """({frame: (colors, x, y)}, own colors or None): the pictures of "frames". own colors: theirs, when they aren't all among the look's."""
    names = {n[len(look.frames):]: n for n in files if n.startswith(look.frames)}
    pics, seen = {}, {}
    for f, short in sorted(check_frames(names).items()):
        if f >= len(o.frames):
            raise LookError("%s: the character has no frame %d (the last one is %d)" % (short, f, len(o.frames) - 1))
        a = _picture(files[names[short]], names[short])
        if max(a.shape[:2]) > MAX_SIDE:
            raise LookError("%s: at most %d x %d pixels" % (short, MAX_SIDE, MAX_SIDE))
        box, m = _box(o.frames[f]), FRAME_RE.fullmatch(short)
        if m.group(2) is not None:
            x, y = (box[:2] if box else (o.frames[f].ox, o.frames[f].oy))
            x, y = x + int(m.group(2)), y + int(m.group(3))
        elif box is None:
            raise LookError("%s: this frame shows nothing: name the picture with its place from the character's pivot, "
                            "%04d_<x>_<y>.png" % (short, f))
        elif a.shape[:2] != (box[3] - box[1], box[2] - box[0]):
            raise LookError("%s: this frame's picture is %d x %d pixels (%d x %d here); a bigger or moved one has its place in its "
                            "name, %04d_<x>_<y>.png" % (short, box[2] - box[0], box[3] - box[1], a.shape[1], a.shape[0], f))
        else:
            x, y = box[:2]
        on = a[..., 3] >= artpack.ALPHA_CUT
        if not on.any():
            raise LookError("%s: the picture is empty" % short)
        small = np.unique(a[on][:, :3], axis=0)
        for c in small:
            seen.setdefault(_stored(c, top), tuple(int(v) for v in c))
        pics[f] = (a, on, x, y)
    have = {}
    for i in range(1, 16):
        have.setdefault(_stored(row[i], top), i)
    own = None
    if not set(seen) <= set(have):
        more = [c for k, c in seen.items() if k not in have]
        if look.palette:
            raise LookError('"frames": the pictures have %d colors that are not in "palette" (%s)' % (
                len(more), ", ".join("%02x%02x%02x" % c for c in more[:4])))
        if len(seen) > 15:
            raise LookError('"frames": the pictures have %d colors together, and a sprite has 15' % len(seen))
        own = list(seen.values())
        have = {k: i + 1 for i, k in enumerate(seen)}
    out = {}
    for f, (a, on, x, y) in pics.items():
        idx = np.zeros(on.shape, np.uint8)
        flat, where = np.unique(a[on][:, :3], axis=0, return_inverse=True)
        idx[on] = np.asarray([have[_stored(c, top)] for c in flat], np.uint8)[where.reshape(-1)]
        out[f] = (idx, x, y)
    return out, own


# ------------------------------------------------------------------ the look
def _named_palette(blob, name):
    """An .opd's bytes with another palette name, nothing else changed (a length byte and the text, at section 1 + 5)."""
    out, at = bytearray(blob), struct.unpack_from(">I", blob, 0x24 + 8)[0] + 5
    text = name.encode("latin-1")
    size = max(16, 1 + out[at])
    out[at:at + size] = (bytes([len(text)]) + text).ljust(size, b"\0")
    return bytes(out)


def _rows(col, rows):
    """Palette rows of a .col file as [(r, g, b, t)]."""
    return csrcol.rows_rgb(bytes(col[:8]) + b"\6" + bytes(col[9:]), rows)


def _effects(look, body, files, differ, notes):
    """({file name: bytes}, ((the game's file, its file name here))) of the weapons that take the look's colors."""
    if not (look.recolor or look.colors or look.palette) or (look.frames and look.palette):
        return {}, ()   # (the game's color "base" is right / pictures with a palette of their own: the numbers mean other colors)
    out, pairs = {}, []
    for e in body.effects:
        try:
            stock, by = e.files[e.opd], {n.lower(): n for n in e.files}
            o = opdfile.read(stock)
            col = bytearray(e.files[by[o.col.lower()]])
            if len(col) != csrcol.COL_SIZE:
                raise LookError("its palette has another size")
            top = csrcol.DEPTH_TOP.get(col[0x1F], 31)
            rows = _rows(col, range(COSTUMES * e.rows))
            row = row_of(look, {r: rows[r * e.rows] for r in range(COSTUMES)}, files, differ)
            start = (look.recolor or {}).get("color", look.base) * e.rows
            for r in range(COSTUMES * e.rows):   # (the rows of one costume have the same colors, not the same transparency)
                _put_row(col, r, [c[:3] + (rows[start + r % e.rows][i][3],) for i, c in enumerate(row)], top)
            c_name = "c%s.col" % hashlib.sha256(look.uuid.encode() + bytes(col)).hexdigest()[:10]
            blob = _named_palette(stock, c_name)
            _same_play(stock, blob)
            p_name = "p%s.opd" % hashlib.sha256(look.uuid.encode() + e.opd.encode() + blob).hexdigest()[:10]
        except (LookError, opdfile.OpdError, csrcol.ArtError, struct.error, IndexError, KeyError) as x:   # (a mod's own file)
            notes.append("%s%s stays in the game's colors: it can't be read (%s)" % (EFFECT_FOLDER, e.opd, x))
            continue
        out.update({n: b for n, b in e.files.items() if n.lower() not in (e.opd.lower(), o.col.lower())})
        out.update({p_name: blob, c_name: bytes(col)})
        pairs.append((EFFECT_FOLDER + e.opd, p_name))
    return out, tuple(pairs)


def _same_play(a, b):
    """Raise LookError unless two .opd files play alike: frames, pivots, hit boxes, animations."""
    va, vb = opdfile.loader_view(a), opdfile.loader_view(b)
    if [f[:3] for f in va[3]] != [f[:3] for f in vb[3]] or va[4] != vb[4]:
        raise LookError("its hit boxes or timing are not the character's own")


def make(look, body, files):
    """The Made of a look. Raises LookError."""
    stock = body.files[body.opd]
    by = {n.lower(): n for n in body.files}
    try:
        o = opdfile.read(stock)
    except (opdfile.OpdError, struct.error, IndexError) as e:
        raise LookError("the character's body can't be read: %s" % e) from None
    old_col = by.get(o.col.lower())
    if old_col is None or len(body.files[old_col]) != csrcol.COL_SIZE:
        raise LookError("the character's palette %s is missing" % o.col)
    col = bytearray(body.files[old_col])
    top = csrcol.DEPTH_TOP.get(col[0x1F], 31)
    rows = _rows(col, range(COSTUMES))
    differ = _differ(rows)
    row = row_of(look, rows, files, differ)
    used = {p.pal for f in o.frames for p in f.parts}
    # (a part with palette p shows row p + color: with a part on row 1 to 7 the other rows are not the look's to change)
    for r in (look.base,) if any(0 < p < COSTUMES for p in used) else range(COSTUMES):
        _put_row(col, r, row, top)
    bodyrows.cover(col, body.files[old_col], look.base, used)   # (the other rows the body is drawn with: Nathan's glow)
    names, pages, notes = [n for n, _t in o.pages], [], []
    files_of = [by.get((n if n.lower().endswith(".csr") else n + ".csr").lower()) for n in names]
    if look.frames or look.filter:
        own, colors = _own_frames(look, files, o, row, top) if look.frames else ({}, None)
        new, pal = _Pages(), 0
        if colors:
            free = moveart.free_blocks(bytes(col), used)
            if not free:
                raise LookError("the character's palette has no room for the colors of its pictures")
            pal = free[0]
            for r in range(pal, pal + COSTUMES):
                _put_row(col, r, [(0, 0, 0)] + colors, top)
        drawn = {}
        if look.filter:
            try:
                px = [csrcol.read_csr(body.files[n])[0] if n else np.zeros((csrcol.PAGE, csrcol.PAGE), np.uint8) for n in files_of]
            except csrcol.ArtError as e:
                raise LookError("a page of the character's can't be read: %s" % e) from None
        for f, fr in enumerate(o.frames):
            if f in own:
                idx, x, y = own[f]
                fr.parts = new.parts(idx, x, y, pal)
            elif look.filter and fr.parts:
                key = tuple(p.key() for p in fr.parts), fr.ox, fr.oy
                if key not in drawn:
                    x, y = _box(fr)[:2]
                    idx, pals, dx, dy = _mosaic(*_drawn(fr, px), look.filter["mosaic"], x - fr.ox, y - fr.oy)
                    drawn[key] = [(np.where(pals == p, idx, 0).astype(np.uint8), x + dx, y + dy, int(p)) for p in np.unique(pals[idx > 0])]
                got = [q for a in drawn[key] for q in new.parts(*a)]
                fr.parts = got or fr.parts   # (a frame without parts isn't drawn as an empty one)
        # the character's pages no frame draws with any more go out
        mine = {id(p) for p, _t in new.uses}
        kept = sorted({p.page for fr in o.frames for p in fr.parts if id(p) not in mine and p.page < len(names)})
        at = {k: i for i, k in enumerate(kept)}
        for fr in o.frames:
            for p in fr.parts:
                if id(p) not in mine:
                    p.page = at.get(p.page, 0xFFFF)
        pages = new.done(len(kept))
        if len(pages) > MAX_PAGES:
            raise LookError("its pictures need too many pages (%d)" % len(pages))
        o.pages = [o.pages[k] for k in kept] + [("f%013d" % i, None) for i in range(len(pages))]   # (names of the final length)
        files_of = [files_of[k] for k in kept]
        blob = o.write(check=False)
    else:
        blob = stock
    made = [csrcol.write_csr(p) for p in pages]
    h = hashlib.sha256(look.uuid.encode())
    for b in (blob, bytes(col), *made):
        h.update(hashlib.sha256(b).digest())
    tag = h.hexdigest()[:10]
    if made:
        new_names = ["f%s%03x" % (tag, i) for i in range(len(made))]
        o.pages = o.pages[:len(files_of)] + [(n, None) for n in new_names]
        blob = o.write(check=False)
    opd, pal_name = "p%s.opd" % tag, "c%s.col" % tag
    blob = _named_palette(blob, pal_name)
    _same_play(stock, blob)
    out = {opd: blob, pal_name: bytes(col)}
    out.update({n: body.files[n] for n in files_of if n})
    if made:
        out.update({n + ".csr": b for n, b in zip(new_names, made)})
    more, effects = _effects(look, body, files, differ, notes)
    out.update(more)
    return Made(out, "sprite" if look.frames or look.filter else "color", opd, tuple(notes), effects)
