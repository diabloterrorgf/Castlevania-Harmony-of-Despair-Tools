"""The sprite definition (p_*.opd), written from scratch, and read back into the same model.

Format (FROM_SCRATCH_ENEMY_DESIGN.md P0.1; the game's parser is sub_823CC0B0). Big endian, unaligned. What the loader
reads is marked *; everything else is written with the values the shipped files hold (or kept from a file that was
read, so that a read + write gives the same bytes back).

  header (0x50 bytes)   magic 03 74 "950508"; *0x08 version = 0x0F (anything else loads an empty sprite);
                        0x18 u16 section count 5; 0x20 u32 file size; 0x24 five (offset, size) pairs, *offsets of
                        sections 1-4; 4 bytes of zeros
  section 0             never read (196 bytes of tool data in most files; we write 196 zeros)
  section 1 (232 bytes) the palette: 00 08 00 08 04, *u8 length, *the .col file name (no extension added), zeros
  section 2 (pages)     *u16 count, 00 26 (entry size), 12 zeros; then 38-byte entries: *u8 length, *name (".csr"
                        added when missing), 15 bytes of slack, 22 bytes not read (17 zeros, u16 128, u16 128, 01)
  section 3 (frames)    *u16 count, 2d 08 16 (record, hitbox and part sizes), 11 zeros; then per frame a 45-byte
                        record: name (str16), 12 bytes, u32 (an authoring-tool pointer), u8 flag, *s16 ox, *s16 oy
                        (pivot), 2 bytes, *u16 hitbox count, *u16 part count, 2 bytes; then *8 bytes per hitbox
                        (s16 x, y, u16 w, h) and *22 bytes per part (s16 x, y, u16 page, u, v, w, h, u8 palette row,
                        u8 flip: 2 = mirror left/right, 1 = upside down; 6 bytes not read)
  section 4 (anims)     *u16 count, 27 15 (record and key sizes), 12 zeros; then per animation a 39-byte record:
                        name (str16), 17 bytes, *u16 key count, 4 bytes; then 21 bytes per key: *u16 frame,
                        *u16 duration (1/60 s), u8, *s16 dx, *s16 dy (a per-key draw offset), 12 bytes (00 00 01 00 00
                        00 01 00 00 00 00 00 in every shipped key)

Coordinates are stored as in the file: a part or hitbox at (x, y) is drawn at (x - ox, y - oy) from the pivot.
Looping is not in the file: the code that starts an animation passes it (an enemy's part record +43).
"""
import struct

MAGIC = b"\x03\x74950508"
VERSION = 0x0F
HEADER = 0x50
SEC1_SIZE = 232
SEC0_DEFAULT = bytes(196)
PAGE_TAIL = bytes(17) + struct.pack(">HHB", 128, 128, 1)
KEY_TAIL = bytes.fromhex("000001000000010000000000")   # (+9..+20 of a key)
HEADS = {2: b"\x00\x26", 3: b"\x2d\x08\x16", 4: b"\x27\x15"}


class OpdError(ValueError):
    pass


def _str16(name, raw=None):
    """A 16-byte string field: u8 length + up to 15 characters. raw: the field as read (kept when it still holds
    exactly this name, so stale slack bytes survive a read + write)."""
    b = name.encode("latin-1")
    if raw is not None and len(raw) == 16 and _read_str16(raw, 0) == name:
        return bytes(raw)
    if len(b) > 15:
        raise OpdError("name too long for a 16-byte field: %r (15 characters at most)" % name)
    return bytes([len(b)]) + b.ljust(15, b"\0")


def _read_str16(d, o):
    n = d[o]
    return bytes(d[o + 1:o + 1 + min(n, 15)]).decode("latin-1")


class Part:
    __slots__ = ("x", "y", "page", "u", "v", "w", "h", "pal", "flip", "tail")

    def __init__(self, x, y, page, u, v, w, h, pal=0, flip=0, tail=None):
        self.x, self.y, self.page, self.u, self.v, self.w, self.h = x, y, page, u, v, w, h
        self.pal, self.flip = pal, flip
        self.tail = tail if tail is not None else bytes(6)

    def pack(self):
        return struct.pack(">hhHHHHHBB", self.x, self.y, self.page, self.u, self.v, self.w, self.h,
                           self.pal, self.flip) + bytes(self.tail)

    def key(self):
        """The fields the game reads."""
        return (self.x, self.y, self.page, self.u, self.v, self.w, self.h, self.pal, self.flip)


class Frame:
    def __init__(self, name, ox, oy, hitboxes=(), parts=(), flag=0, tool=0, raw=None):
        """hitboxes: [(x, y, w, h)] in file coordinates (hitbox 0 is the body: it hurts on touch and is what player
        attacks hit, FROM_SCRATCH_ENEMY_DESIGN.md P0.2); parts: [Part], back to front. raw: the 45-byte record as
        read (its unread bytes are kept)."""
        self.name, self.ox, self.oy = name, ox, oy
        self.hitboxes = [tuple(b) for b in hitboxes]
        self.parts = list(parts)
        self.flag, self.tool, self.raw = flag, tool, raw

    def pack(self):
        if len(self.hitboxes) > 0xFF:   # (the loader reads a u16 at +39 whose high byte must stay 0)
            raise OpdError("frame %s: too many hitboxes" % self.name)
        r = bytearray(self.raw) if self.raw is not None and len(self.raw) == 45 else bytearray(45)
        r[0:16] = _str16(self.name, r[0:16] if self.raw is not None else None)
        if self.raw is None:
            struct.pack_into(">I", r, 28, self.tool)
            r[32] = self.flag
        struct.pack_into(">hh", r, 33, self.ox, self.oy)
        struct.pack_into(">HH", r, 39, len(self.hitboxes), len(self.parts))
        out = bytes(r) + b"".join(struct.pack(">hhHH", *b) for b in self.hitboxes)
        return out + b"".join(p.pack() for p in self.parts)

    def box(self, i=0):
        """Hitbox i relative to the pivot: (x0, y0, x1, y1)."""
        x, y, w, h = self.hitboxes[i]
        return x - self.ox, y - self.oy, x - self.ox + w, y - self.oy + h


class Key:
    __slots__ = ("frame", "dur", "dx", "dy", "raw")

    def __init__(self, frame, dur, dx=0, dy=0, raw=None):
        self.frame, self.dur, self.dx, self.dy, self.raw = frame, dur, dx, dy, raw

    def pack(self):
        r = bytearray(self.raw) if self.raw is not None and len(self.raw) == 21 else bytearray(bytes(9) + KEY_TAIL)
        struct.pack_into(">HH", r, 0, self.frame, self.dur)
        struct.pack_into(">hh", r, 5, self.dx, self.dy)
        return bytes(r)

    def key(self):
        return (self.frame, self.dur, self.dx, self.dy)


class Anim:
    def __init__(self, name, keys=(), raw=None):
        """keys: [Key] or [(frame, duration in 1/60 s[, dx, dy])]."""
        self.name = name
        self.keys = [k if isinstance(k, Key) else Key(*k) for k in keys]
        self.raw = raw

    def pack(self):
        r = bytearray(self.raw) if self.raw is not None and len(self.raw) == 39 else bytearray(39)
        if self.raw is not None:
            if _read_str16(r, 0) != self.name:
                r[0:16] = _str16(self.name)
        else:
            r[0:16] = _str16(self.name)
            struct.pack_into(">H", r, 20, 1)   # (the "u16 1 at +20" most shipped animations hold; not read)
        struct.pack_into(">H", r, 33, len(self.keys))
        return bytes(r) + b"".join(k.pack() for k in self.keys)


class OpdFile:
    def __init__(self, col, pages, frames, anims, sec0=None, raw=None):
        """col: the palette bank's file name (e.g. "c_gloop.col"); pages: [csr name] or [(name, 22-byte tail)];
        frames: [Frame]; anims: [Anim]. sec0 / raw: what a read kept (header, section 1, section heads, gaps)."""
        self.col = col
        self.pages = [p if isinstance(p, tuple) else (p, None) for p in pages]
        self.frames, self.anims = list(frames), list(anims)
        self.sec0 = SEC0_DEFAULT if sec0 is None else sec0
        self.raw = raw or {}

    # ------------------------------------------------------------------ write
    def check(self, frame0=0, anim0=0):
        """Raise OpdError for what would load wrong in the game (the loader checks nothing itself). frame0, anim0: look
        only at the frames and animations from there on (the ones added to a shipped file, whose own the game loads
        as they are: some hold a key of 0 ticks, a frame without parts or a part on a missing page)."""
        if not self.pages:
            raise OpdError("a sprite needs at least one page")
        if not self.frames:
            raise OpdError("a sprite needs at least one frame")
        for i, f in enumerate(self.frames[frame0:], frame0):
            if not f.parts:   # (0 parts makes the frame getter return null)
                raise OpdError("frame %d (%s) has no parts" % (i, f.name))
            if len(f.hitboxes) > 4:
                raise OpdError("frame %d (%s): 4 hitboxes at most" % (i, f.name))
            for b in f.hitboxes:
                if b[2] < 0 or b[3] < 0:
                    raise OpdError("frame %d (%s): a hitbox has a negative size" % (i, f.name))
            for p in f.parts:
                if not 0 <= p.page < len(self.pages):
                    raise OpdError("frame %d (%s): a part names page %d (there are %d)" % (i, f.name, p.page, len(self.pages)))
                if p.u + p.w > 128 or p.v + p.h > 128 or p.w <= 0 or p.h <= 0:
                    raise OpdError("frame %d (%s): a part leaves its 128x128 page" % (i, f.name))
                if p.w % 2 or p.h % 2:   # (the game draws w and h rounded up to even)
                    raise OpdError("frame %d (%s): part sizes must be even (%dx%d)" % (i, f.name, p.w, p.h))
                if p.flip & ~3:
                    raise OpdError("frame %d (%s): flip is 0-3" % (i, f.name))
        for i, a in enumerate(self.anims[anim0:], anim0):
            if not a.keys:
                raise OpdError("animation %d (%s) has no keys" % (i, a.name))
            for k in a.keys:
                if not 0 <= k.frame < len(self.frames):
                    raise OpdError("animation %d (%s): key frame %d does not exist" % (i, a.name, k.frame))
                if k.dur <= 0:
                    raise OpdError("animation %d (%s): a key lasts 0" % (i, a.name))

    def write(self, check=True):
        if check:
            self.check()
        raw = self.raw
        col = self.col.encode("latin-1")
        if len(col) > 255:
            raise OpdError("palette file name too long")
        s1 = raw.get("sec1")
        if s1 is None or bytes(s1[6:6 + s1[5]]) != col:
            s1 = (b"\x00\x08\x00\x08\x04" + bytes([len(col)]) + col).ljust(SEC1_SIZE, b"\0")
        pages = bytearray(raw.get("head2") or (b"\0\0" + HEADS[2]).ljust(16, b"\0"))
        struct.pack_into(">H", pages, 0, len(self.pages))
        for name, tail in self.pages:
            kept = raw.get("pagenames", {}).get(name)
            if kept is not None and tail is not None:
                pages += bytes(kept) + bytes(tail)
                continue
            b = name.encode("latin-1")
            if len(b) > 32:
                raise OpdError("page name too long: %r" % name)
            t = bytearray(tail if tail is not None else PAGE_TAIL)
            if len(b) > 15:   # (the loader reads length bytes from +1: the rest runs on into the entry's tail)
                t[0:len(b) - 15] = b[15:]
            pages += bytes([len(b)]) + b[:15].ljust(15, b"\0") + bytes(t)
        frames = bytearray(raw.get("head3") or (b"\0\0" + HEADS[3]).ljust(16, b"\0"))
        struct.pack_into(">H", frames, 0, len(self.frames))
        for f in self.frames:
            frames += f.pack()
        anims = bytearray(raw.get("head4") or (b"\0\0" + HEADS[4]).ljust(16, b"\0"))
        struct.pack_into(">H", anims, 0, len(self.anims))
        for a in self.anims:
            anims += a.pack()
        secs = [bytes(self.sec0), bytes(s1), bytes(pages), bytes(frames), bytes(anims)]
        hdr = bytearray(raw.get("header") or (MAGIC + bytes([VERSION])).ljust(HEADER, b"\0"))
        hdr[8] = VERSION
        struct.pack_into(">H", hdr, 0x18, len(secs))
        off = len(hdr)
        for i, s in enumerate(secs):
            struct.pack_into(">II", hdr, 0x24 + 8 * i, off, len(s))
            off += len(s)
        size = off
        if raw.get("size_field") is not None and raw.get("size_of") == off:
            size = raw["size_field"]   # (a shipped file whose size field is wrong, kept as read while the size is the same)
        struct.pack_into(">I", hdr, 0x20, size)
        return bytes(hdr) + b"".join(secs)

    # ------------------------------------------------------------------ helpers
    def frame_box(self, frame, i=0):
        return self.frames[frame].box(i)


# ---------------------------------------------------------------------- read
def read(data):
    """An .opd's bytes -> OpdFile, keeping every byte the model does not name (write() gives the same bytes back)."""
    d = bytes(data)
    if len(d) < HEADER or d[8] != VERSION:
        raise OpdError("not an opd the game loads (byte 0x08 must be 0x0F)")
    n = struct.unpack_from(">H", d, 0x18)[0]
    if n != 5:
        raise OpdError("unexpected section count %d" % n)
    secs = [struct.unpack_from(">II", d, 0x24 + 8 * i) for i in range(n)]
    if not 0x4C <= secs[0][0] <= HEADER or any(secs[i][0] + secs[i][1] != secs[i + 1][0] for i in range(n - 1)) \
            or secs[-1][0] + secs[-1][1] != len(d):
        raise OpdError("unexpected section layout")
    raw = {"header": d[:secs[0][0]]}
    if struct.unpack_from(">I", d, 0x20)[0] != len(d):   # (one shipped file: never read by the game)
        raw["size_field"], raw["size_of"] = struct.unpack_from(">I", d, 0x20)[0], len(d)
    sec0 = d[secs[0][0]:secs[0][0] + secs[0][1]]
    o1, s1 = secs[1]
    raw["sec1"] = d[o1:o1 + s1]
    col = d[o1 + 6:o1 + 6 + d[o1 + 5]].decode("latin-1")
    o, s = secs[2]
    raw["head2"] = d[o:o + 16]
    cnt = struct.unpack_from(">H", d, o)[0]
    p = o + 16
    pages, names = [], {}
    for _ in range(cnt):
        nm = _read_page_name(d, p)
        names[nm] = d[p:p + 16]
        pages.append((nm, d[p + 16:p + 38]))
        p += 38
    if p != o + s:
        raise OpdError("page section size mismatch")
    raw["pagenames"] = names
    o, s = secs[3]
    raw["head3"] = d[o:o + 16]
    cnt = struct.unpack_from(">H", d, o)[0]
    p = o + 16
    frames = []
    for _ in range(cnt):
        rec = d[p:p + 45]
        ox, oy = struct.unpack_from(">hh", rec, 33)
        nh, npart = struct.unpack_from(">HH", rec, 39)
        p += 45
        hb = [struct.unpack_from(">hhHH", d, p + 8 * i) for i in range(nh)]
        p += 8 * nh
        parts = []
        for _ in range(npart):
            x, y, page, u, v, w, h, pal, flip = struct.unpack_from(">hhHHHHHBB", d, p)
            parts.append(Part(x, y, page, u, v, w, h, pal, flip, d[p + 16:p + 22]))
            p += 22
        frames.append(Frame(_read_str16(rec, 0), ox, oy, hb, parts, rec[32], struct.unpack_from(">I", rec, 28)[0], raw=rec))
    if p != o + s:
        raise OpdError("frame section size mismatch")
    o, s = secs[4]
    raw["head4"] = d[o:o + 16]
    cnt = struct.unpack_from(">H", d, o)[0]
    p = o + 16
    anims = []
    for _ in range(cnt):
        rec = d[p:p + 39]
        nk = struct.unpack_from(">H", rec, 33)[0]
        p += 39
        keys = []
        for _ in range(nk):
            f, t = struct.unpack_from(">HH", d, p)
            dx, dy = struct.unpack_from(">hh", d, p + 5)
            keys.append(Key(f, t, dx, dy, d[p:p + 21]))
            p += 21
        anims.append(Anim(_read_str16(rec, 0), keys, raw=rec))
    if p != o + s:
        raise OpdError("animation section size mismatch")
    return OpdFile(col, pages, frames, anims, sec0=sec0, raw=raw)


def _read_page_name(d, o):
    """A page entry's name as the loader reads it: u8 length, then that many bytes from +1 (a length of 16 reads one
    byte past the 15-byte slack, into the entry's tail)."""
    n = d[o]
    return bytes(d[o + 1:o + 1 + n]).decode("latin-1")


def loader_view(data):
    """Everything the game's loader reads from an opd, as plain values (for field-equal comparisons):
    (version, col, [page names as the loader sees them, ".csr" added], [(ox, oy, [hitbox], [part key])],
    [[(frame, duration, dx, dy)]])."""
    d = bytes(data)
    n = struct.unpack_from(">H", d, 0x18)[0]
    secs = [struct.unpack_from(">II", d, 0x24 + 8 * i) for i in range(n)]
    o1 = secs[1][0]
    col = d[o1 + 6:o1 + 6 + d[o1 + 5]].decode("latin-1")
    o = secs[2][0]
    pages = []
    p = o + 16
    for _ in range(struct.unpack_from(">H", d, o)[0]):
        nm = _read_page_name(d, p)
        pages.append(nm if nm.lower().endswith(".csr") else nm + ".csr")
        p += 38
    o = secs[3][0]
    frames = []
    p = o + 16
    for _ in range(struct.unpack_from(">H", d, o)[0]):
        ox, oy = struct.unpack_from(">hh", d, p + 33)
        nh, npart = struct.unpack_from(">HH", d, p + 39)
        p += 45
        hb = [struct.unpack_from(">hhHH", d, p + 8 * i) for i in range(nh)]
        p += 8 * nh
        parts = [struct.unpack_from(">hhHHHHHBB", d, p + 22 * i) for i in range(npart)]
        p += 22 * npart
        frames.append((ox, oy, hb, parts))
    o = secs[4][0]
    anims = []
    p = o + 16
    for _ in range(struct.unpack_from(">H", d, o)[0]):
        nk = struct.unpack_from(">H", d, p + 33)[0]
        p += 39
        ks = []
        for _ in range(nk):
            f, t = struct.unpack_from(">HH", d, p)
            dx, dy = struct.unpack_from(">hh", d, p + 5)
            ks.append((f, t, dx, dy))
            p += 21
        anims.append(ks)
    return d[8], col, pages, frames, anims


def clean_copy(opd):
    """The same sprite with nothing kept from a read: what our writer makes from the model alone."""
    frames = [Frame(f.name[:15], f.ox, f.oy, f.hitboxes, [Part(*p.key()) for p in f.parts]) for f in opd.frames]
    anims = [Anim(a.name[:15], [Key(*k.key()) for k in a.keys]) for a in opd.anims]
    return OpdFile(opd.col, [n for n, _ in opd.pages], frames, anims)
