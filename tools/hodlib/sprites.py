"""Readers for the IGA sprite formats Harmony of Despair inherited from the DS Castlevanias.

A sprite is three kinds of file in one folder (data/opd/enemy/<x>/, data/opd/boss/<x>/, DLC data/enemy/<x>/):

  c_*.col  palette bank: 0x20-byte header (magic 0x0374), then 4096 entries of 4 bytes B,G,R,0 with 5-bit
           channels (0..31) = 256 palettes x 16 colours.  Colour 0 of every palette is transparent.
  f_*.csr  (also t_*.csr) one 128x128 graphics page: 0x20-byte header (magic 0x0374), u16 w, u16 h at 0x20,
           an unused 0x200-byte area, then w*h/2 bytes of linear 4bpp pixels from 0x230, high nibble = left pixel.
  p_*.opd  sprite definition: magic 0x0374 "950508", u16 section count at 0x18, u32 total size at 0x20 and
           (offset, size) pairs at 0x24.  Sections: 0 ?, 1 palette list, 2 page (csr) list, 3 frames,
           4 animations.  The authoring tool wrote its structures field by field, big endian, unaligned;
           every string is a 16-byte field (u8 length + 15 bytes, the slack holding stale memory).

  frames section:  u16 count, 14 bytes; per frame:
      str16 name, 12 bytes, u32 (tool pointer), u8 flag, s16 ox, s16 oy, 3 bytes,
      u8 hitbox count, u16 part count, u16 0,
      hitboxes x {s16 x, y, w, h},
      parts x {s16 x, y; u16 page, u, v, w, h; u8 palette, u8 flip (2 = mirror left/right, 1 = upside down), 6 bytes}
    Parts are listed back to front.  Part and hitbox coordinates minus (ox, oy) are relative to the frame's
    pivot.  Version 0x0004 "061020" files (final) use the same layout.
  animations section:  u16 count, 14 bytes; per animation:
      str16 name, 18 bytes (long names run on into them), u8 key count, 4 bytes,
      keys x {u16 frame, u16 duration (1/60 s), 17 bytes}
"""
import os
import struct

import numpy as np

COL_HEADER = 0x20
CSR_PIXELS = 0x230


def _str16(d, o):
    n = d[o]
    return d[o + 1:o + 1 + min(n, 15)].decode("latin-1")


def read_col(path):
    """-> uint8 array (256, 16, 4) RGBA; index 0 of each palette transparent (see parse_col)."""
    return parse_col(open(path, "rb").read())


def parse_col(d, top=None):
    """c_*.col bytes -> uint8 array (256, 16, 4) RGBA; index 0 of each palette transparent.

    The bytes are B, G, R, 0 (read as R, G, B every sprite had red and blue swapped: axe_am came out gold with a blue
    plume, the mermen blue, the pendulums cyan; the game draws them blue with a red plume, red, and gold)."""
    raw = np.frombuffer(d, np.uint8, offset=COL_HEADER, count=(len(d) - COL_HEADER) // 4 * 4).reshape(-1, 4)
    rgb = raw[:, 2::-1].astype(np.uint16)
    if top is None:   # (the header's byte 0x1F: 2 = 5-bit channels, 1 = 6-bit (Fuma's fire pillar), 0 = 8-bit)
        top = {2: 31, 1: 63, 0: 255}.get(d[0x1F] if len(d) > 0x1F else -1) or (63 if rgb.size and int(rgb.max()) > 31 else 31)
    if top == 255:
        rgb = rgb.clip(0, 255).astype(np.uint8)
    elif top == 63:
        rgb = ((rgb << 2) | (rgb >> 4)).clip(0, 255).astype(np.uint8)
    else:
        rgb = ((rgb << 3) | (rgb >> 2)).clip(0, 255).astype(np.uint8)
    out = np.zeros((len(raw), 4), np.uint8)
    out[:, :3] = rgb
    out[:, 3] = 255
    out[::16, 3] = 0
    n = len(out) // 16
    return out[:n * 16].reshape(n, 16, 4)


def read_csr(path):
    """-> uint8 array (h, w) of 4-bit colour indices."""
    d = open(path, "rb").read()
    w, h = struct.unpack_from(">HH", d, 0x20)
    if not w or not h:
        w = h = 128
    px = np.frombuffer(d, np.uint8, offset=CSR_PIXELS, count=w * h // 2)
    out = np.empty(w * h, np.uint8)
    out[0::2] = px >> 4
    out[1::2] = px & 15
    return out.reshape(h, w)


class Part:
    __slots__ = ("x", "y", "page", "u", "v", "w", "h", "pal", "flip")

    def __init__(self, x, y, page, u, v, w, h, pal, flip):
        self.x, self.y, self.page, self.u, self.v, self.w, self.h, self.pal, self.flip = \
            x, y, page, u, v, w, h, pal, flip


class Frame:
    def __init__(self, name, ox, oy, hitboxes, parts):
        self.name, self.ox, self.oy, self.hitboxes, self.parts = name, ox, oy, hitboxes, parts

    def bbox(self):
        """(x0, y0, x1, y1) relative to the pivot, or None for an empty frame."""
        if not self.parts:
            return None
        return (min(p.x for p in self.parts) - self.ox, min(p.y for p in self.parts) - self.oy,
                max(p.x + p.w for p in self.parts) - self.ox, max(p.y + p.h for p in self.parts) - self.oy)


class Anim:
    def __init__(self, name, keys):
        self.name, self.keys = name, keys      # keys: [(frame index, duration in 1/60 s)]


class Opd:
    def __init__(self, path):
        self.path = path
        d = open(path, "rb").read()
        if d[:2] not in (b"\x03\x74", b"\x00\x04"):      # 0x0004 "061020": a later tool version (final)
            raise ValueError("not an opd: %s" % path)
        n = struct.unpack_from(">H", d, 0x18)[0]
        self.sections = [struct.unpack_from(">II", d, 0x24 + 8 * i) for i in range(n)]
        self.pages = self._pages(d)
        self.palettes = self._palettes(d)
        self.frames = self._frames(d)
        self.anims = self._anims(d) if n > 4 else []
        try:
            self.name_fields = self._name_fields(d)
        except (IndexError, struct.error):   # (a file of another layout: no names known)
            self.name_fields = []

    # Where the game reads the file names an opd holds (sub_823CC0B0, read-only trace 2026-11-16): the palette is the
    # length-prefixed name at section 1 + 5 (u8 length, then the text), the pages the str16 at the start of each
    # 0x26-byte entry from section 2 + 0x10. Section 1 + 0xA2 holds a further str16, the authoring tool's label (most
    # files: the opd's own stem, "p_zombi"; some another one: succ's says "p_ya_skl", sakyu's is empty): nothing the
    # game loads by, listed so a rename can keep it matching the file.
    LABEL_AT = 0xA2

    NAME_MAX = 16   # (Medusa Head's and the White Dragon's c_FCmeduhead.col / f_FCwhitedra.csr: 16 characters)

    def _name_fields(self, d):
        """[(offset of the length byte, kind "palette" / "page" / "label", text)] of the names in this opd."""
        out = []
        o1, s1 = self.sections[1]
        if s1 > 6 and 0 < d[o1 + 5] <= self.NAME_MAX:
            out.append((o1 + 5, "palette", d[o1 + 6:o1 + 6 + d[o1 + 5]].decode("latin-1")))
        if s1 > self.LABEL_AT + 1 and 0 < d[o1 + self.LABEL_AT] <= self.NAME_MAX:
            a = o1 + self.LABEL_AT
            out.append((a, "label", d[a + 1:a + 1 + d[a]].decode("latin-1")))
        o2, _ = self.sections[2]
        for i in range(struct.unpack_from(">H", d, o2)[0]):
            p = o2 + 16 + 38 * i
            if 0 < d[p] <= self.NAME_MAX:
                out.append((p, "page", d[p + 1:p + 1 + d[p]].decode("latin-1")))
        return out

    def _pages(self, d):
        o, _ = self.sections[2]
        cnt = struct.unpack_from(">H", d, o)[0]
        p, out = o + 16, []
        for _ in range(cnt):
            out.append(_str16(d, p))      # then 17 bytes, u16 w, u16 h, u8
            p += 16 + 22
        return out

    def _palettes(self, d):
        """Palette file names mentioned in section 1 (the first one is the .col to use)."""
        o, s = self.sections[1]
        names = []
        blk = d[o:o + s]
        for ext in (b".col", b".COL"):
            i = blk.find(ext)
            while i >= 0:
                j = i
                while j > 0 and 0x20 < blk[j - 1] < 0x7f:
                    j -= 1
                names.append((i, blk[j:i + 4].decode("latin-1")))
                i = blk.find(ext, i + 4)
        return [n for _, n in sorted(names)]

    def _frames(self, d):
        o, s = self.sections[3]
        cnt = struct.unpack_from(">H", d, o)[0]
        p, out = o + 16, []
        for _ in range(cnt):
            name = _str16(d, p)
            p += 16 + 12 + 4
            ox, oy = struct.unpack_from(">hh", d, p + 1)
            p += 8
            nh, npart = d[p], struct.unpack_from(">H", d, p + 1)[0]
            p += 5
            hb = [struct.unpack_from(">hhhh", d, p + 8 * i) for i in range(nh)]
            p += 8 * nh
            parts = []
            for _ in range(npart):
                x, y, page, u, v, w, h = struct.unpack_from(">hhHHHHH", d, p)
                parts.append(Part(x, y, page, u, v, w, h, d[p + 14], d[p + 15]))
                p += 22
            out.append(Frame(name, ox, oy, hb, parts))
        if p != o + s:
            raise ValueError("frame section size mismatch in %s" % self.path)
        return out

    def _anims(self, d):
        o, s = self.sections[4]
        cnt = struct.unpack_from(">H", d, o)[0]
        p, out = o + 16, []
        for _ in range(cnt):
            name = _str16(d, p)
            nk = struct.unpack_from(">H", d, p + 33)[0]   # (a u16: Nathan's whip has 971 steps)
            p += 16 + 19 + 4
            keys = []
            for _ in range(nk):
                keys.append(struct.unpack_from(">HH", d, p))
                p += 21
            out.append(Anim(name, keys))
        if p != o + s:
            raise ValueError("animation section size mismatch in %s" % self.path)
        return out


class Sprite:
    """An opd with its pages and palette bank loaded from the same folder (case-insensitive)."""

    def __init__(self, opd_path, col_path=None):
        self.opd = Opd(opd_path)
        folder = os.path.dirname(opd_path)
        files = {f.lower(): os.path.join(folder, f) for f in os.listdir(folder)}
        self.pages = []
        for name in self.opd.pages:
            p = files.get(name.lower())
            if not p:   # names are cut at 15 chars ("f_ryukotsu00.cs") or lack the extension ("f_honeb")
                stem = name.lower()
                cand = [f for f in files if f.endswith(".csr") and (f.startswith(stem) or f == stem + ".csr")]
                p = files[cand[0]] if len(cand) == 1 else files.get(stem + ".csr")
            self.pages.append(read_csr(p) if p else None)
        if col_path is None:
            for name in self.opd.palettes:
                if name.lower() in files:
                    col_path = files[name.lower()]
                    break
        if col_path is None:
            cols = sorted(f for f in files if f.endswith(".col"))
            if cols:
                col_path = files[cols[0]]
        self.col_path = col_path
        self.col = read_col(col_path) if col_path else None
        self.pal_shift = 0   # (rows added to each part's own, for classes whose code draws other rows: the Enemy Maker)

    def render(self, frame, box=None):
        """Draw one frame. -> (RGBA uint8 array, (x0, y0)) where (x0, y0) is the image's top-left relative
        to the pivot.  box = (x0, y0, x1, y1) to draw into a fixed canvas."""
        if isinstance(frame, int):
            frame = self.opd.frames[frame]
        bb = box or frame.bbox()
        if bb is None:
            return np.zeros((1, 1, 4), np.uint8), (0, 0)
        x0, y0, x1, y1 = bb
        img = np.zeros((y1 - y0, x1 - x0, 4), np.uint8)
        # Parts are listed back to front (checked on FRANK / axe_am: later parts cover the belt tiles).
        for pt in frame.parts:
            page = self.pages[pt.page] if pt.page < len(self.pages) else None
            if page is None or self.col is None:
                continue
            idx = page[pt.v:pt.v + pt.h, pt.u:pt.u + pt.w]
            # Bit 2 mirrors left/right and bit 1 turns upside down: across all the game's sprites a part repeated
            # side by side uses 2 (581 times, 1 twice) and one repeated above/below uses 1 (159 times, 2 four
            # times); gear0 builds its wheel from one quarter with 0, 2 (top right), 1 (bottom left) and 3.
            if pt.flip & 2:
                idx = idx[:, ::-1]
            if pt.flip & 1:
                idx = idx[::-1, :]
            rgba = self.col[(pt.pal + self.pal_shift) % len(self.col)][idx]
            dx, dy = pt.x - frame.ox - x0, pt.y - frame.oy - y0
            h, w = idx.shape
            sx0, sy0 = max(0, -dx), max(0, -dy)
            ex, ey = min(w, img.shape[1] - dx), min(h, img.shape[0] - dy)
            if ex <= sx0 or ey <= sy0:
                continue
            src = rgba[sy0:ey, sx0:ex]
            dst = img[dy + sy0:dy + ey, dx + sx0:dx + ex]
            m = src[..., 3] > 0
            dst[m] = src[m]
        return img, (x0, y0)


def sheet(sp, anims, limit=None, width=1024):
    """One picture of the frames the listed animations use, packed in rows, shared by the Enemy Maker's previews and
    the Character Viewer. anims: [(key, Anim)]. limit: the most frames drawn (the rest of a big sprite's animations
    stay out). -> (RGBA uint8 array, frames, anims, order):
      frames  [[x, y, w, h, ox, oy, hitboxes]] per sheet frame (ox, oy: the picture's top left from the pivot;
              hitboxes [[x, y, w, h]] from the pivot, in the file's order)
      anims   {str(key): {"keys": [[sheet frame, ticks (1/60 s, at least 1)]], "len": total ticks}} (an animation
              left with no keys is left out)
      order   the opd frame index of each sheet frame"""
    order, index, out_anims = [], {}, {}
    for n, a in anims:
        keys = []
        for f, d in a.keys:
            if f >= len(sp.opd.frames):
                continue
            if f not in index:
                if limit is not None and len(order) >= limit:
                    continue
                index[f] = len(order)
                order.append(f)
            keys.append([index[f], max(1, d)])
        if keys:
            out_anims[str(n)] = {"keys": keys, "len": sum(max(1, d) for _, d in a.keys)}
    pics, x, y, row_h, frames = [], 0, 0, 0, []
    for f in order:
        img, (ox, oy) = sp.render(f)
        h, w = img.shape[:2]
        if x + w > width:
            x, y, row_h = 0, y + row_h + 1, 0
        fr = sp.opd.frames[f]
        frames.append([x, y, w, h, int(ox), int(oy), [[hx - fr.ox, hy - fr.oy, hw, hh] for hx, hy, hw, hh in fr.hitboxes]])
        pics.append((x, y, img))
        x, row_h = x + w + 1, max(row_h, h)
    out = np.zeros((max(1, y + row_h), width if y else max(1, x), 4), np.uint8)
    for px, py, img in pics:
        out[py:py + img.shape[0], px:px + img.shape[1]] = img
    return out, frames, out_anims, order
