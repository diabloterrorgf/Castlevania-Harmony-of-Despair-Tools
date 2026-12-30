"""Rusty (C-Lab, PC-98, 1993) game files: the formats the Mod Loader's resource recipes read from the player's own
hard-disk image (dumps.Pc98Hdi). docs/research/PC98_RUSTY_FORMATS.md has the layouts and how they were checked.
Standard library only; every size and offset read from a file is checked (the files are the player's, untrusted).

  unpack(b)               a file's bytes: "LZ\\x1a" + u32 size + LZSS stream (4 KB ring, zero-filled, first write at
                          0xFEE, flag bits low first, 1 = literal; a reference is 12-bit position + 4-bit length + 3),
                          or the bytes as they are when there is no "LZ\\x1a" header
  Sheet(tbl, dat)         a sprite sheet: .TBL (u16 count, 6 zero bytes, count x 12-byte entries: u16 paragraph,
                          u16 offset, u16 width, u16 height, u16 sheet x, u16 sheet y) and its .DAT (each frame at
                          paragraph*16 + offset: the mask plane, then planes 0-3, each height rows of width/8 bytes,
                          the leftmost pixel in bit 7); .frame(n) -> (w, h, [colour or None]); .used() colours drawn
  palette(rgb)            a .RGB file: 16 x (R, G, B), 4 bits each in its own byte -> [(r, g, b)] of 0-15
  rgb5(c)                 a 4-bit channel as HoD's 5-bit one (0 -> 0, 15 -> 31)
  resize(w, h, px, sx, sy)  a frame scaled nearest neighbour, rows from the feet and columns from the centre
                          (the PC-98's 640x400 pixels are 1.2 times taller than wide on a 4:3 screen)
  opaque_rows(w, h, px)   the rows of a frame that draw anything
  voice_table(ppt, n)     VOICES.PPT: u16 paragraph, u16 byte length per voice -> [(offset, length)] inside VOICES.PPL
  pps_table(pps)          a .PPS (unpacked): 14 x (u16 offset, u16 length, u8 tone, u8 volume), then the data
  mag(b)                  a .MAG picture (MAKIchan Graphics 2, 16 colours) -> (w, h, colour numbers row after row,
                          [(r, g, b)] of 0-255); w is a multiple of 8, as the format stores it
  pcm4(data)              4-bit linear samples, the high nibble first (PDR, the game's SSG PCM driver, plays them at
                          16 kHz) -> array('h') of PCM16 (level 0 -> -32760, 15 -> +32760)
  unexepack(exe)          JO.EXE's program image with Microsoft EXEPACK undone
  rusty_offsets(exe)      {PAGE0 frame: (x, y)}: where JO.EXE draws each of Rusty's 88 frames in her 64x48 box
  whip_offsets(exe)       [{motion, facing, phase, frame, x, y}]: JO.EXE's whip table, PAGE1's frames in her box
  rusty_tables(exe)       JO.EXE's other tables for Rusty's motions: hurt frames, the special move's steps
  draw_anchor(w, h)       where the game's bottom-centre draw puts a w x h frame's origin (every sheet but PAGE0's
                          own draw and the whip)
  stage_animations(com)   an ENEMYn.COM's animation scripts: {type: {"script": s} | {"actions": [s, ...]}}, each s
                          {"steps": [{"ticks", "parts": [(slot, frame, x, y)]}], "end": "loop" | "hold" | "vanish"}
                          or {"variants": [step, ...]}
"""
import re
import struct
from array import array

RATE = 16000           # (PDR's "high-speed mode", which the game's BOOT.COM loads PDR in: 16 kHz)
MAX_UNPACKED = 4 << 20  # (the largest file the game has is VOICES.PPL, about 1 MB unpacked)
MAX_SIDE = 640          # (a frame wider or taller than the PC-98 screen is not one)
PPS_ENTRIES = 14
MAX_MAG_SIDE = 1024    # (the largest picture of the game is 640x800)


class Pc98Error(ValueError):
    pass


def _need(cond, what):
    if not cond:
        raise Pc98Error(what)


def unpack(b, what="the file"):
    """The file's contents: unpacked when it starts "LZ\\x1a", else as it is."""
    b = bytes(b)
    if b[:3] != b"LZ\x1a":
        return b
    _need(len(b) >= 7, "%s: a damaged packed file" % what)
    size = struct.unpack_from("<I", b, 3)[0]
    _need(size <= MAX_UNPACKED, "%s: unpacks to %d bytes (more than %d)" % (what, size, MAX_UNPACKED))
    ring = bytearray(4096)
    r, i, n = 0xFEE, 7, len(b)
    out = bytearray()
    flags = 0
    while len(out) < size:
        flags >>= 1
        if not flags & 0x100:
            _need(i < n, "%s: the packed data ends early" % what)
            flags = b[i] | 0xFF00
            i += 1
        if flags & 1:
            _need(i < n, "%s: the packed data ends early" % what)
            c = b[i]
            i += 1
            out.append(c)
            ring[r] = c
            r = (r + 1) & 0xFFF
        else:
            _need(i + 1 < n, "%s: the packed data ends early" % what)
            lo, hi = b[i], b[i + 1]
            i += 2
            pos = lo | ((hi & 0xF0) << 4)
            for k in range((hi & 0x0F) + 3):
                c = ring[(pos + k) & 0xFFF]
                out.append(c)
                ring[r] = c
                r = (r + 1) & 0xFFF
    return bytes(out[:size])


class Sheet:
    """A .TBL/.DAT sprite sheet (both as stored: packed or not)."""

    def __init__(self, tbl, dat, name="the sheet"):
        self.name = name
        t = unpack(tbl, name + " .TBL")
        self.dat = unpack(dat, name + " .DAT")
        _need(len(t) >= 8, "%s: not a .TBL (too short)" % name)
        count = struct.unpack_from("<H", t, 0)[0]
        _need(1 <= count <= 4096 and len(t) >= 8 + 12 * count, "%s: not a .TBL (%d frames in %d bytes)" % (
            name, count, len(t)))
        self.entries = []
        for k in range(count):
            para, off, w, h, sx, sy = struct.unpack_from("<6H", t, 8 + 12 * k)
            at = para * 16 + off
            _need(w % 8 == 0 and 0 < w <= MAX_SIDE and 0 < h <= MAX_SIDE,
                  "%s frame %d: %dx%d is not a frame (width a multiple of 8, at most %d)" % (name, k, w, h, MAX_SIDE))
            _need(at + 5 * (w // 8) * h <= len(self.dat), "%s frame %d: its pixels run past the .DAT" % (name, k))
            self.entries.append((at, w, h, sx, sy))
        # (the game's frames never share pixels: all 66 of Rusty's sheets add up to exactly their .DAT. A table whose
        # frames need more bytes than the .DAT holds reuses them, and could make a reader decode one block thousands
        # of times: refused)
        _need(sum(5 * (w // 8) * h for _at, w, h, _x, _y in self.entries) <= len(self.dat),
              "%s: its frames need more bytes than its .DAT holds (frames that overlap)" % name)

    def __len__(self):
        return len(self.entries)

    def frame(self, n):
        """(w, h, pixels): row by row, a colour 0-15 where the mask is set, None where it is clear (transparent)."""
        _need(0 <= n < len(self.entries), "%s has no frame %d (%d frames)" % (self.name, n, len(self.entries)))
        at, w, h, _sx, _sy = self.entries[n]
        bw = w // 8
        plane = bw * h
        d = self.dat
        out = []
        for y in range(h):
            row = at + y * bw
            for xb in range(bw):
                m = d[row + xb]
                p0, p1, p2, p3 = (d[row + plane * k + xb] for k in (1, 2, 3, 4))
                for bit in range(7, -1, -1):
                    if not (m >> bit) & 1:
                        out.append(None)
                        continue
                    out.append(((p0 >> bit) & 1) | ((p1 >> bit) & 1) << 1 | ((p2 >> bit) & 1) << 2 |
                               ((p3 >> bit) & 1) << 3)
        return w, h, out

    def used(self):
        """The colours any frame draws (where its mask is set)."""
        seen = set()
        for n in range(len(self.entries)):
            seen.update(v for v in self.frame(n)[2] if v is not None)
            if len(seen) == 16:
                break
        return seen


def palette(rgb, name="the palette"):
    """[(r, g, b)] of 0-15 from a .RGB file (48 bytes: 16 colours, R G B a byte each)."""
    b = unpack(rgb, name)
    _need(len(b) == 48 and max(b) <= 15, "%s: not a .RGB palette (48 bytes of 0-15)" % name)
    return [tuple(b[3 * i:3 * i + 3]) for i in range(16)]


def rgb5(c):
    return c * 2 + (c >> 3)


def voice_table(ppt, ppl_size, name="VOICES.PPT"):
    """[(offset, length)] of each voice in the unpacked VOICES.PPL (entries: u16 paragraph, u16 byte length)."""
    t = unpack(ppt, name)
    _need(len(t) >= 4 and len(t) % 4 == 0, "%s: not a voice table" % name)
    out = []
    for k in range(len(t) // 4):
        para, n = struct.unpack_from("<HH", t, 4 * k)
        _need(para * 16 + n <= ppl_size, "%s voice %d: runs past the voice data" % (name, k))
        out.append((para * 16, n))
    return out


def pps_table(pps, name="the .PPS"):
    """(unpacked data, [(offset, length, tone, volume)] of the 14 slots; an empty slot is (0, 0, 0, 0))."""
    d = unpack(pps, name)
    _need(len(d) >= 6 * PPS_ENTRIES, "%s: not a .PPS (too short)" % name)
    out = []
    for k in range(PPS_ENTRIES):
        off, n, tone, vol = struct.unpack_from("<HHBB", d, 6 * k)
        _need(not n or (off >= 6 * PPS_ENTRIES and off + n <= len(d)), "%s sound %d: outside the file" % (name, k))
        out.append((off, n, tone, vol))
    return d, out


def opaque_rows(w, h, px):
    """How many rows of a frame draw anything (its standing height when it is a pose)."""
    return sum(1 for y in range(h) if any(v is not None for v in px[y * w:(y + 1) * w]))


def resize(w, h, px, sx, sy):
    """(W, H, pixels) of a frame scaled sx wide and sy tall, nearest neighbour only (every pixel stays one of the
    sheet's colours or None). Rows are counted from the bottom (the feet) and columns from the centre, so every
    frame of a sheet repeats or drops the same body lines and an animation doesn't shimmer (Dana's rusty_extract).
    The columns are mirror-symmetric and the width keeps the frame's parity, so a frame the sheet stores mirrored
    (PAGE0's 39-72) scales to the exact mirror of its partner; a tie at a pixel's edge goes to the feet."""
    W, H = max(1, round(w * sx)), max(1, round(h * sy))
    if (W - w) % 2:
        W += 1 if w * sx > W or W == 1 else -1
    rows = [h - 1 - min(h - 1, int((j + 0.5) / sy - 1e-9)) for j in range(H)]   # (j counted from the bottom)
    cols = [0] * W
    for x in range((W + 1) // 2):
        c = min(w - 1, max(0, int(w / 2 + (x + 0.5 - W / 2) / sx)))
        cols[x], cols[W - 1 - x] = c, w - 1 - c
    out = []
    for j in range(H - 1, -1, -1):
        base = rows[j] * w
        out.extend(px[base + c] for c in cols)
    return W, H, out


MAX_EXE_IMAGE = 1 << 20   # (an EXEPACK'd program unpacks to at most 1 MB: JO.EXE is 425 KB with its zero data)


def unexepack(exe, what="JO.EXE"):
    """The load image of a Microsoft EXEPACK'd MZ program (its run-length commands undone from the end; segment
    constants stay relative to the image, as there is no load address)."""
    exe = bytes(exe)
    _need(len(exe) >= 32 and exe[:2] == b"MZ", "%s: not a DOS program" % what)
    hdr = struct.unpack_from("<H", exe, 8)[0] * 16
    cs = struct.unpack_from("<H", exe, 0x16)[0]
    img = exe[hdr:]
    ep = cs * 16
    _need(hdr <= len(exe) and ep + 18 <= len(img) and img[ep + 16:ep + 18] == b"RB",
          "%s: not an EXEPACK'd program" % what)
    dest = struct.unpack_from("<H", img, ep + 12)[0] * 16
    _need(ep <= dest <= MAX_EXE_IMAGE, "%s: unpacks to %d bytes" % (what, dest))
    buf = bytearray(dest)
    buf[:ep] = img[:ep]
    src, dst = ep - 1, dest
    for _ in range(16):   # (up to 16 0xFF pad bytes)
        if src < 0 or buf[src] != 0xFF:
            break
        src -= 1
    while True:
        _need(src >= 2, "%s: damaged EXEPACK data" % what)
        cmd = buf[src]
        n = buf[src - 1] << 8 | buf[src - 2]
        src -= 3
        if cmd & 0xFE == 0xB0:
            _need(src >= 0 and n <= dst, "%s: damaged EXEPACK data" % what)
            buf[dst - n:dst] = bytes([buf[src]]) * n
            src -= 1
        elif cmd & 0xFE == 0xB2:
            _need(n <= src + 1 and n <= dst and dst - n >= src + 1 - n, "%s: damaged EXEPACK data" % what)
            buf[dst - n:dst] = buf[src + 1 - n:src + 1]
            src -= n
        else:
            raise Pc98Error("%s: damaged EXEPACK data (command %#x)" % (what, cmd))
        dst -= n
        if cmd & 1:
            return bytes(buf)


def _find_one(img, pattern, what):
    found = [m for m in re.finditer(pattern, img, re.S)]
    _need(len(found) == 1, "%s: Rusty's draw code is not there (%d matches): another program?" % (what, len(found)))
    return found[0]


RUSTY_FRAMES = 39   # (PAGE0's frames 0-38 face left, facing -1, whose whip reaches left; 39-77 mirrored, facing 1)
RUSTY_EXTRA = 10    # (PAGE0's frames 78-87: the game draws them only as "frame 39-48 + 39", from table entries 39-48)
BOX_W, BOX_H = 64, 48   # (Rusty's player box: her frames' x and y count from its top-left)


def rusty_offsets(exe, what="JO.EXE"):
    """{frame: (x, y)} of Rusty's draw offsets in pixels, PAGE0's frames 0-87: where the game draws each frame's
    top-left in her 64x48 player box, read from JO.EXE (docs/research/PC98_RUSTY_FORMATS.md 4). Found through the code
    that reads the tables, not fixed addresses: the draw (mov bp, table; xor ah, ah; mov al, bl; shl ax, 2; add bp,
    ax: 4 bytes a frame, x then y, signed; x counts 8-pixel bytes, as the graphics driver's draw (GRPEGC function 4)
    takes its column in bytes) and the extra x of frames 36-38, the rope-swing poses, by facing (mov si, table; ...
    sub ax, 0x24: bytes at even offsets, +6 for the mirrored facing). The table is read before the facing's +39, so a
    mirrored frame (+39) is drawn at its partner's place, and frames 78-87 (the upward whip and hurt poses, which the
    game only draws as frame 39-48 + 39) at entries 39-48."""
    img = unexepack(exe, what)
    t = struct.unpack("<H", _find_one(img, rb"\xBD(..)\x32\xE4\x8A\xC3\xC1\xE0\x02\x03\xE8", what).group(1))[0]
    k = struct.unpack("<H", _find_one(
        img, rb"\xBE(..)\x32\xE4\xA0..\x83\x3E..\xFF\x74\x03\x83\xC6\x06\x2D\x24\x00", what).group(1))[0]
    ds = _data_segment(img, what)
    n = RUSTY_FRAMES + RUSTY_EXTRA
    _need(ds + t + 4 * n <= len(img) and ds + k + 12 <= len(img), "%s: the tables are outside it" % what)
    out = {}
    for f in range(n):
        x, y = struct.unpack_from("<hh", img, ds + t + 4 * f)
        _need(abs(x) <= 8 and abs(y) <= 64, "%s: frame %d's offset (%d, %d) is not one" % (what, f, x, y))
        if f >= RUSTY_FRAMES:
            out[f + RUSTY_FRAMES] = (8 * x, y)
            continue
        dx = dm = 0
        if f >= 36:
            dx, dm = struct.unpack_from("<b", img, ds + k + 2 * (f - 36))[0], \
                struct.unpack_from("<b", img, ds + k + 6 + 2 * (f - 36))[0]
        out[f] = (8 * (x + dx), y)
        out[f + RUSTY_FRAMES] = (8 * (x + dm), y)
    return out


def _data_segment(img, what):
    """The data segment's image offset: the one the program loads into ds most often (mov ax, seg; mov ds, ax)."""
    segs = {}
    for m in re.finditer(rb"\xB8(..)\x8E\xD8", img, re.S):
        v = struct.unpack("<H", m.group(1))[0]
        segs[v] = segs.get(v, 0) + 1
    _need(segs, "%s: no data segment" % what)
    return max(segs, key=segs.get) * 16


WHIP_MOTIONS = ("up", "stand", "crouch")   # (the code picks the table in this order: up first, then crouch or not)
WHIP_PHASES = 5


def whip_offsets(exe, what="JO.EXE"):
    """[{motion, facing, phase, frame, x, y}] of Rusty's whip as the game draws it, read from JO.EXE (docs 4): per
    motion ("up", "stand", "crouch") and facing (-1: her frames 0-38, 1: the mirrored ones) the attack phases 1-5
    (later phases repeat 5), each a PAGE1 frame and where its top-left goes in her 64x48 box, in pixels. Found through
    the code: mov si, up; cmp [attack up], 1; je; mov si, stand; cmp [crouch], 0; je; mov si, crouch; cmp [facing],
    1; jne; add si, 0x1e: 6 bytes an entry (s16 x in 8-pixel bytes, s16 y, u16 frame), 5 a facing. The frame gets +12
    attacking up, else +6 facing -1."""
    img = unexepack(exe, what)
    m = _find_one(img, rb"\xBE(..)\x80\x3E..\x01\x74\x0D\xBE(..)\x80\x3E..\x00\x74\x03\xBE(..)\x83\x3E..\x01"
                       rb"\x75\x03\x83\xC6\x1E", what)
    ds = _data_segment(img, what)
    out = []
    for motion, g in zip(WHIP_MOTIONS, (1, 2, 3)):
        t = struct.unpack("<H", m.group(g))[0]
        _need(ds + t + 60 <= len(img), "%s: the whip table is outside it" % what)
        for facing, at in ((-1, 0), (1, 30)):
            for ph in range(WHIP_PHASES):
                x, y, f = struct.unpack_from("<hhH", img, ds + t + at + 6 * ph)
                _need(abs(x) <= 32 and abs(y) <= 128 and f < 12, "%s: whip entry (%d, %d, %d) is not one" % (
                    what, x, y, f))
                f += 12 if motion == "up" else 6 if facing == -1 else 0
                out.append({"motion": motion, "facing": facing, "phase": ph + 1, "frame": f, "x": 8 * x, "y": y})
    return out


def whip_anchors(entries):
    """{PAGE1 frame: (x, y)} from whip_offsets: each frame's top-left in Rusty's box, standing if the frame is drawn
    standing, else its first other entry (a frame drawn both standing and crouching sits lower crouching)."""
    out = {}
    for e in sorted(entries, key=lambda e: e["motion"] != "stand"):
        out.setdefault(e["frame"], (e["x"], e["y"]))
    return out


def rusty_tables(exe, what="JO.EXE"):
    """JO.EXE's small tables of Rusty's motions (docs 4): {"hurt": [frames by hurt timer / 2], "special": {facing:
    [(frame, dx, dy)]}}. The hurt frames (43-48) are drawn as +39 (82-87). "special" is the 8-step sequence the game
    plays while [0x25FD] is set (index [0x25FE] / 2), dx in pixels (already times the facing), dy in rows; the frame
    is drawn at frame 34's offset plus (dx, dy)."""
    img = unexepack(exe, what)
    ds = _data_segment(img, what)
    h = struct.unpack("<H", _find_one(img, rb"\x32\xE4\xA0..\xD1\xE8\xBE(..)\x03\xF0\x8A\x04\xA2", what).group(1))[0]
    m = _find_one(img, rb"\xBE(..)\x83\x3E..\x01\x74\x03\xBE(..)\x03\xF0\x8B\x04\x8A\xD8", what)
    out = {"hurt": [], "special": {}}
    _need(ds + h + 6 <= len(img), "%s: the hurt table is outside it" % what)
    out["hurt"] = list(img[ds + h:ds + h + 6])
    for facing, g in ((1, 1), (-1, 2)):
        t = struct.unpack("<H", m.group(g))[0]
        _need(ds + t + 48 <= len(img), "%s: the special-move table is outside it" % what)
        steps = []
        for i in range(8):
            f, dx, dy = struct.unpack_from("<Hhh", img, ds + t + 6 * i)
            _need(f < RUSTY_FRAMES and abs(dx) <= 8 and abs(dy) <= 64, "%s: special step (%d, %d, %d) is not one" % (
                what, f, dx, dy))
            steps.append((f, 8 * dx * facing, dy))
        out["special"][facing] = steps
    _need(all(f < RUSTY_FRAMES + RUSTY_EXTRA for f in out["hurt"]), "%s: the hurt table is not one" % what)
    return out


def draw_anchor(w, h):
    """(x, y) of the game's bottom-centre draw (GRPEGC function 5) in a w x h frame: the point the game places, as
    the frame's x = -8 x (w >> 4) (whole 8-pixel bytes), y = -h (its last row just above the point, as Rusty's
    frames stand on her box's bottom row). Enemies, items, bosses, the stage-clear pose: every sheet but Rusty's
    PAGE0 and the whip."""
    return 8 * (w >> 4), h


STAGE_SLOTS = ("PAGE0", "PAGE1", "PAGE2", "PAGE3_<n>R", "PAGE3_<n>L", "PAGE3_<n>M")   # (slot 3 is BOSS<n> in the boss
# fight, slot 0 KIME at the stage clear: STORYn.COM swaps them in)
MAX_SCRIPT = 256   # (the longest script on the disk has 100 steps)


def stage_animations(com, what="ENEMYn.COM"):
    """{type: {"script": s} | {"actions": [s, ...]}} of a stage program's (ENEMYn.COM's, packed or not) animation
    scripts (docs 4), as JO.EXE plays them: the file's first word points to a list of a pointer a type; a type's
    pointer is a script, or a list of a pointer an action (the object's action byte picks one). A script is 4-byte
    entries: u16 0 then a slot and frame (one sprite), or a pointer to parts (4 bytes each: slot, frame, s8 x in
    8-pixel bytes, s8 y; 0xFFFF ends them), or a command: -1 loop to the start, -2 n hold the step before n + 1 ticks
    more, -3 the object vanishes, -4 hold the step before, -5 a still pose picked by the object's variant (then each
    entry is -5 and a pointer to the entry to draw). s is {"steps": [{"ticks", "parts": [(slot, frame, x, y)]}],
    "end": "loop" | "hold" | "vanish"} or {"variants": [step, ...]}; x is in pixels, every part drawn bottom-centre
    (draw_anchor) at the object's place plus (x, y); slots are STAGE_SLOTS. A turning object whose direction byte is
    below 0x80 draws slot s + 1 for s below 5 (3 -> 4: the L sheet, R's frames mirrored) with x as written; above
    0x80, slot s with x negated (JO.EXE 0x4E74, 0x4EB3)."""
    b = unpack(com, what)
    w = lambda at: struct.unpack_from("<H", b, at)[0] if at is not None and 0 <= at <= len(b) - 2 else None
    d = w(0)
    _need(d is not None and 2 <= d < len(b), "%s: no animation list" % what)

    def parts(p):
        out = []
        while True:
            x = w(p)
            _need(x is not None, "%s: parts at %#x run off the file" % (what, p))
            if x == 0xFFFF:
                return out
            _need(len(out) < 64 and p + 4 <= len(b) and b[p] < len(STAGE_SLOTS), "%s: parts at %#x are not parts" % (
                what, p))
            out.append((b[p], b[p + 1], 8 * struct.unpack_from("<b", b, p + 2)[0],
                        struct.unpack_from("<b", b, p + 3)[0]))
            p += 4

    def entry(at):
        x = w(at)
        _need(x is not None and at + 4 <= len(b), "%s: an entry at %#x runs off the file" % (what, at or 0))
        if x == 0:
            _need(b[at + 2] < len(STAGE_SLOTS), "%s: entry at %#x is not one" % (what, at))
            return [(b[at + 2], b[at + 3], 0, 0)]
        return parts(x)

    def is_script(p):
        if w(p) == 0xFFFB:
            return True
        for i in range(MAX_SCRIPT):
            x, y = w(p + 4 * i), w(p + 4 * i + 2)
            if x is None:
                return False
            if x in (0xFFFF, 0xFFFC, 0xFFFD):   # (the end; first: an unused type, drawing nothing)
                return True
            if x == 0xFFFE:
                if i == 0:
                    return False
            elif x >= 0x8000 or (x and y):
                return False
        return False

    def script(p):
        if w(p) == 0xFFFB:
            vs = []
            while w(p) == 0xFFFB and len(vs) < 16:
                vs.append({"ticks": 1, "parts": entry(w(p + 2))})
                p += 4
            return {"variants": vs}
        steps = []
        for i in range(MAX_SCRIPT):
            at = p + 4 * i
            x = w(at)
            if x == 0xFFFE:
                _need(steps and w(at + 2) is not None, "%s: script at %#x holds nothing" % (what, p))
                steps[-1]["ticks"] += w(at + 2) + 1
            elif x in (0xFFFF, 0xFFFC, 0xFFFD):
                return {"steps": steps, "end": {0xFFFF: "loop", 0xFFFC: "hold", 0xFFFD: "vanish"}[x]}
            else:
                _need(x < 0x8000, "%s: script at %#x has command %#x" % (what, p, x))
                steps.append({"ticks": 1, "parts": entry(at)})
        raise Pc98Error("%s: script at %#x has no end" % (what, p))

    types = []
    low = len(b)
    at = d
    while at < low:   # (the list ends where the first thing it points to starts)
        v = w(at)
        _need(v is not None and d < v < len(b), "%s: type %d points outside it" % (what, len(types)))
        types.append(v)
        low = min(low, v)
        at += 2
    out = {}
    for t, tp in enumerate(types):
        if is_script(tp):
            out[t] = {"script": script(tp)}
            continue
        acts = []
        at = tp
        end = min([v for v in types if v > tp] + [len(b)])   # (a list ends at the next thing a pointer names)
        while at < end and len(acts) < 64:
            ap = w(at)
            if ap is None or not d < ap < len(b) or not is_script(ap):
                break
            try:
                acts.append(script(ap))
            except Pc98Error:
                if not acts:
                    raise
                break
            end = min(end, ap)
            at += 2
        _need(acts, "%s: type %d (at %#x) is neither a script nor a list of them" % (what, t, tp))
        out[t] = {"actions": acts}
    return out


# (MAKIchan Graphics 2: a flag of 1 to 15 copies the two bytes this many bytes to the left and lines above)
MAG_LEFT = (0, 2, 4, 8, 0, 2, 0, 2, 4, 0, 2, 4, 0, 2, 4, 0)
MAG_UP = (0, 0, 0, 0, 1, 1, 2, 2, 2, 4, 4, 4, 8, 8, 8, 16)


def mag(b, what="the picture"):
    """A .MAG picture: (w, h, bytes of colour numbers 0-15, 16 x (r, g, b)). The header (after "MAKI02  " and a comment that
    0x1A ends): 0, machine, machine's flag, screen mode (bit 7: 256 colours), u16 left, top, right, bottom, u32 offsets of
    flag A, flag B, u32 flag B's size, u32 the pixels' offset and size; then 16 x (G, R, B). Flag A has a bit for every
    byte of flags (two flags, of 4 pixels each): 1 = the byte changes, by flag B's next one (xor with the line above's)."""
    b = unpack(b, what)
    end = b.find(b"\x1a")
    _need(b[:8] == b"MAKI02  " and end > 0 and len(b) >= end + 1 + 32 + 48, "%s: not a MAKI02 picture" % what)
    h0 = end + 1
    _need(not b[h0 + 3] & 0x80, "%s: a picture with 256 colours" % what)
    left, top, right, bottom, at_a, at_b, size_b, at_px, size_px = struct.unpack_from("<4H5I", b, h0 + 4)
    left &= ~7
    w, h = (right | 7) + 1 - left, bottom + 1 - top
    _need(0 < w <= MAX_MAG_SIDE and 0 < h <= MAX_MAG_SIDE, "%s: a damaged picture (%dx%d)" % (what, w, h))
    row, flags = w // 2, w // 8   # (bytes of pixels, and of flags, in a line)
    a = b[h0 + at_a:h0 + at_a + (flags * h + 7) // 8]
    changes, pixels = b[h0 + at_b:h0 + at_b + size_b], b[h0 + at_px:h0 + at_px + size_px]
    _need(len(a) == (flags * h + 7) // 8, "%s: a damaged picture (it ends too early)" % what)
    out, line = bytearray(row * h), bytearray(flags)
    n = i = k = 0
    for y in range(h):
        for x in range(flags):
            if a[n >> 3] & 0x80 >> (n & 7):
                _need(i < len(changes), "%s: a damaged picture (it ends too early)" % what)
                line[x] ^= changes[i]
                i += 1
            n += 1
        for x in range(2 * flags):
            f = line[x >> 1] >> 4 if not x & 1 else line[x >> 1] & 15
            o = y * row + 2 * x
            if f:
                _need(2 * x >= MAG_LEFT[f] and y >= MAG_UP[f], "%s: a damaged picture (a copy from outside it)" % what)
                s = o - MAG_LEFT[f] - MAG_UP[f] * row
                out[o:o + 2] = out[s:s + 2]
            else:
                _need(k + 2 <= len(pixels), "%s: a damaged picture (it ends too early)" % what)
                out[o:o + 2] = pixels[k:k + 2]
                k += 2
    pal = b[h0 + 32:h0 + 32 + 48]
    return w, h, bytes(c for v in out for c in (v >> 4, v & 15)), [(pal[3 * c + 1], pal[3 * c], pal[3 * c + 2]) for c in range(16)]


def pcm4(data):
    """4-bit linear samples (high nibble first) -> PCM16 mono at RATE."""
    out = array("h")
    lv = [(2 * v - 15) * 2184 for v in range(16)]
    for b in data:
        out.append(lv[b >> 4])
        out.append(lv[b & 15])
    return out
