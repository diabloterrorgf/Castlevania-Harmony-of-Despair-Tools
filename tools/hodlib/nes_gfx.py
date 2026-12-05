"""NES sprite art from the player's own Castlevania NES ROMs (docs/research/ROM_ART_RECIPES.md section 14).

The three USA Castlevania games on the NES (dumps.NES_GAMES: their game codes NES-CV1-USA, NES-CV2-USA, NES-CV3-USA)
draw with 8x16 sprites from an 8 KB pattern image (CHR): CV1 uploads it into CHR-RAM from its PRG, CV2 (MMC1) and
CV3 (MMC5) bank it in from CHR-ROM. A sprite is a Konami metasprite: a count byte, then parts. A part is a y byte, a
tile, an attribute and an x byte; the y byte is the offset shifted left once, and its bit 0 set means "the
attribute of the part before, no attribute byte" (the games' own draw code: CV1 $80D6, CV2 $AADC, CV3 $8079; x and
y are signed). Two engine variants, as `layout`:
  konami           the plain form (CV3)
  konami-include   a y byte 0x80 is "the parts continue at the u16 CPU address that follows, until a 0x81" (CV1);
                   the count covers the parts of both lists
  konami-template  a count with bit 7 set is followed by a u16 CPU address of another metasprite whose y, attribute
                   and x bytes are used, with this one's tile bytes, one per part (CV2)
A metasprite table is u16 CPU addresses; `cpu` says which ROM bytes the game has mapped at those addresses when it
draws (its PRG banks), as body offsets. Offsets everywhere are into the ROM's body: the PRG then the CHR, the
16-byte iNES header (and a trainer) not counted, so a re-headered copy reads the same.

Colours: a part's attribute bits 0-1 pick one of up to four sprite palettes (4 NES colour numbers each, colour 0
unused: sprites draw it clear); the four palettes' 12 colours become one 16-colour palette, palette p colour c at
slot 1 + 3p + (c - 1). The NES colour numbers become RGB through MASTER (the common 2C02 table) or the source's own
`master` (64 "RRGGBB")."""
import re

from . import dumps

# (the 2C02's 64 colours as most emulators show them: the table Wikipedia and FCEUX use)
MASTER = (0x7C7C7C, 0x0000FC, 0x0000BC, 0x4428BC, 0x940084, 0xA80020, 0xA81000, 0x881400,
          0x503000, 0x007800, 0x006800, 0x005800, 0x004058, 0x000000, 0x000000, 0x000000,
          0xBCBCBC, 0x0078F8, 0x0058F8, 0x6844FC, 0xD800CC, 0xE40058, 0xF83800, 0xE45C10,
          0xAC7C00, 0x00B800, 0x00A800, 0x00A844, 0x008888, 0x000000, 0x000000, 0x000000,
          0xF8F8F8, 0x3CBCFC, 0x6888FC, 0x9878F8, 0xF878F8, 0xF85898, 0xF87858, 0xFCA044,
          0xF8B800, 0xB8F818, 0x58D854, 0x58F898, 0x00E8D8, 0x787878, 0x000000, 0x000000,
          0xFCFCFC, 0xA4E4FC, 0xB8B8F8, 0xD8B8F8, 0xF8B8F8, 0xF8A4C0, 0xF0D0B0, 0xFCE0A8,
          0xF8D878, 0xD8F878, 0xB8F8B8, 0xB8F8D8, 0x00FCFC, 0xF8D8F8, 0x000000, 0x000000)
LAYOUTS = ("konami", "konami-include", "konami-template")
SPRITE_SIZES = ("8x16", "8x8")
CHR_SIZE = 0x2000          # (the PPU's two pattern tables: what sprites can see)
MAX_LOADS, MAX_WINDOWS, MAX_PALETTES = 16, 4, 4
MAX_PARTS = 64             # (the NES draws 64 sprites in all: a metasprite of more is not one)
MAX_FRAMES = 256           # (a table's frames: a u8 index in the games)
MAX_INLINE = 256
HEX_RE = re.compile(r"[0-9A-Fa-f]{6}\Z")


class NesGfxError(ValueError):
    pass


def _need(cond, what):
    if not cond:
        raise NesGfxError(what)


def _whole(v, lo, hi):
    return isinstance(v, int) and not isinstance(v, bool) and lo <= v <= hi


def _num(v, what, lo, hi):
    """A whole number or a "0x..." string, lo to hi."""
    if isinstance(v, str) and re.fullmatch(r"0x[0-9A-Fa-f]{1,8}", v):
        v = int(v, 16)
    _need(_whole(v, lo, hi), "%s: 0x%X to 0x%X (a number or \"0x...\")" % (what, lo, hi))
    return v


def _keys(d, what, need, allow=()):
    _need(isinstance(d, dict), "%s: an object" % what)
    extra = set(d) - set(need) - set(allow)
    _need(not extra, "%s: unknown keys %s" % (what, ", ".join(sorted(extra))))
    miss = [k for k in need if k not in d]
    _need(not miss, "%s: needs %s" % (what, ", ".join(miss)))


def differs(body):
    """Where the release this body is differs from the USA dump whose offsets its recipes name: the Anniversary
    Collection's copies (dumps.NES_COLLECTION), () for any other body."""
    import hashlib
    g = dumps.NES_COLLECTION.get(hashlib.sha1(bytes(body)).hexdigest())
    return g["differs"] if g else ()


def game(code):
    """The dumps.NES_GAMES row of a game code (its body size, name, capability), or None."""
    return next((g for g in dumps.NES_GAMES.values() if g["code"] == code), None)


# ------------------------------------------------------------------------------------------------ the source

def parse_source(s, what, size, extra=()):
    """An nes-sprite source (or a rom-icon icon's same keys plus `extra`) checked against a ROM body of `size`
    bytes; NesGfxError. Keys:
      chr       1-16 loads {at, size, to}: body bytes copied to pattern address `to` (0 to 0x1FF0) in order, a
                later one over an earlier (CHR-RAM uploads, or CHR-ROM banks where the game banks them in)
      palettes  1-4 sprite palettes: [c0, c1, c2, c3] NES colour numbers (0-63), or {at, count}: count x 4 bytes
                in the ROM (the game's own palette bytes)
      table, cpu, layout   a metasprite table: body offset of its u16 CPU addresses; cpu 1-4 windows
                {cpu: $8000-$E000 (a multiple of 0x2000), at, size: 0x2000 or 0x4000} the game has mapped when it
                draws; layout one of LAYOUTS (default konami)
      frames    instead of a table: 1-256 frames of 1-64 parts [y, tile, attr, x] (y and x -128 to 127), as OAM
                offsets from the object's position
      sprites   "8x16" (default: all three games) or "8x8"; base 0 or 4096: the pattern table 8x8 tiles come from
      master    optional: 64 "RRGGBB", the NES colours as RGB (default MASTER)"""
    own = ("chr", "palettes", "table", "cpu", "layout", "frames", "sprites", "base", "master")
    _keys(s, what, ("chr", "palettes"), own + tuple(extra))
    out = {}
    loads = s["chr"]
    _need(isinstance(loads, list) and 1 <= len(loads) <= MAX_LOADS, "%s chr: 1 to %d loads" % (what, MAX_LOADS))
    out["chr"] = []
    for i, ld in enumerate(loads):
        w = "%s chr %d" % (what, i)
        _keys(ld, w, ("at", "size", "to"))
        n = _num(ld["size"], w + " size", 16, CHR_SIZE)
        to = _num(ld["to"], w + " to", 0, CHR_SIZE - 16)
        _need(n % 16 == 0 and to % 16 == 0 and to + n <= CHR_SIZE, "%s: size and to are whole tiles (16 bytes), "
              "inside the 8 KB of patterns" % w)
        at = _num(ld["at"], w + " at", 0, size - 1)
        _need(at + n <= size, "%s: runs past the ROM's 0x%X bytes" % (w, size))
        out["chr"].append({"at": at, "size": n, "to": to})
    pals = s["palettes"]
    if isinstance(pals, dict):
        _keys(pals, what + " palettes", ("at", "count"))
        _need(_whole(pals["count"], 1, MAX_PALETTES), "%s palettes: count 1 to %d" % (what, MAX_PALETTES))
        at = _num(pals["at"], what + " palettes at", 0, size - 1)
        _need(at + 4 * pals["count"] <= size, "%s palettes: run past the ROM" % what)
        out["palettes"] = {"at": at, "count": pals["count"]}
    else:
        _need(isinstance(pals, list) and 1 <= len(pals) <= MAX_PALETTES and all(
            isinstance(p, list) and len(p) == 4 and all(_whole(c, 0, 63) for c in p) for p in pals),
            "%s palettes: 1 to %d of [4 NES colour numbers 0-63], or {at, count}" % (what, MAX_PALETTES))
        out["palettes"] = [list(p) for p in pals]
    _need(("table" in s) != ("frames" in s), "%s: a metasprite table (table, cpu) or inline frames, one of them" % what)
    if "table" in s:
        _need("cpu" in s, "%s: a table needs cpu (where the game's addresses point)" % what)
        out["table"] = _num(s["table"], what + " table", 0, size - 2)
        out["layout"] = s.get("layout", "konami")
        _need(out["layout"] in LAYOUTS, "%s: layout is %s" % (what, " | ".join(LAYOUTS)))
        wins = s["cpu"]
        _need(isinstance(wins, list) and 1 <= len(wins) <= MAX_WINDOWS, "%s cpu: 1 to %d windows" % (what, MAX_WINDOWS))
        out["cpu"] = []
        for i, wd in enumerate(wins):
            w = "%s cpu %d" % (what, i)
            _keys(wd, w, ("cpu", "at", "size"))
            c = _num(wd["cpu"], w + " cpu", 0x8000, 0xE000)
            n = _num(wd["size"], w + " size", 0x2000, 0x4000)
            _need(c % 0x2000 == 0 and n in (0x2000, 0x4000) and c + n <= 0x10000, "%s: cpu a multiple of 0x2000 "
                  "($8000-$E000), size 0x2000 or 0x4000, inside $8000-$FFFF" % w)
            at = _num(wd["at"], w + " at", 0, size - 1)
            _need(at + n <= size, "%s: runs past the ROM" % w)
            _need(all(c + n <= o["cpu"] or o["cpu"] + o["size"] <= c for o in out["cpu"]),
                  "%s: overlaps another window" % w)
            out["cpu"].append({"cpu": c, "at": at, "size": n})
    else:
        _need("cpu" not in s and "layout" not in s, "%s: cpu and layout go with a table" % what)
        fr = s["frames"]
        _need(isinstance(fr, list) and 1 <= len(fr) <= MAX_INLINE, "%s frames: 1 to %d" % (what, MAX_INLINE))
        out["frames"] = []
        for k, f in enumerate(fr):
            _need(isinstance(f, list) and 1 <= len(f) <= MAX_PARTS and all(
                isinstance(p, list) and len(p) == 4 and _whole(p[0], -128, 127) and _whole(p[1], 0, 255) and
                _whole(p[2], 0, 255) and _whole(p[3], -128, 127) for p in f),
                "%s frame %d: 1 to %d parts [y, tile, attr, x] (y, x -128 to 127; tile, attr 0-255)" % (
                    what, k, MAX_PARTS))
            out["frames"].append([tuple(p) for p in f])
    out["sprites"] = s.get("sprites", "8x16")
    _need(out["sprites"] in SPRITE_SIZES, "%s: sprites is %s" % (what, " | ".join(SPRITE_SIZES)))
    _need("base" not in s or out["sprites"] == "8x8", "%s: base is for 8x8 sprites" % what)
    out["base"] = s.get("base", 0)
    _need(_whole(out["base"], 0, 0x1000) and out["base"] in (0, 0x1000), "%s: base 0 or 4096 (the pattern table of 8x8 sprites)" % what)
    if "master" in s:
        m = s["master"]
        _need(isinstance(m, list) and len(m) == 64 and all(isinstance(c, str) and HEX_RE.match(c) for c in m),
              "%s master: 64 colours \"RRGGBB\"" % what)
        out["master"] = [int(c, 16) for c in m]
    return out


# ------------------------------------------------------------------------------------------------ drawing

def _s8(b):
    return b - 256 if b > 127 else b


class Sprites:
    """An nes-sprite source over the ROM body's bytes."""

    def __init__(self, spec, body, name="the NES sprites"):
        self.spec, self.body, self.name = spec, body, name
        self.differs = differs(body)
        pat = bytearray(CHR_SIZE)
        for ld in spec["chr"]:
            self._guard(ld["at"], ld["size"], "its chr")
            pat[ld["to"]:ld["to"] + ld["size"]] = body[ld["at"]:ld["at"] + ld["size"]]
        self.pat = bytes(pat)
        p = spec["palettes"]
        if isinstance(p, dict):
            self._guard(p["at"], 4 * p["count"], "its palettes")
            self.pals = [list(body[p["at"] + 4 * i:p["at"] + 4 * i + 4]) for i in range(p["count"])]
            _need(all(c < 64 for pal in self.pals for c in pal), "%s: the palette bytes at 0x%X are not NES colours" % (
                self.name, p["at"]))
        else:
            self.pals = p
        self.master = spec.get("master") or MASTER

    def _guard(self, at, size, what):
        """Refuse an offset the recipe names itself where this copy differs from the USA dump (the Anniversary
        Collection's: its own pointers lead to its own data, but a named offset may not be the same thing there)."""
        for lo, hi in self.differs:
            _need(not (at < hi and lo < at + size), "%s: %s reads 0x%X-0x%X, where the Castlevania Anniversary "
                  "Collection's copy differs from the USA cartridge: this recipe needs the cartridge ROM" % (
                      self.name, what, at, at + size))

    # ---- the game's metasprites
    def _cpu(self, addr):
        for w in self.spec["cpu"]:
            if w["cpu"] <= addr < w["cpu"] + w["size"]:
                return w["at"] + addr - w["cpu"]
        raise NesGfxError("%s: the address $%04X is in none of the cpu windows" % (self.name, addr))

    def _byte(self, o):
        _need(0 <= o < len(self.body), "%s: a metasprite runs past the ROM" % self.name)
        return self.body[o]

    def _u16(self, o):
        return self._byte(o) | self._byte(o + 1) << 8

    def parts(self, n):
        """[(y, tile, attr, x)] of frame n (OAM offsets from the object's position, in drawing order)."""
        if "frames" in self.spec:
            _need(0 <= n < len(self.spec["frames"]), "%s has no frame %d (%d)" % (self.name, n, len(self.spec["frames"])))
            return list(self.spec["frames"][n])
        _need(0 <= n < MAX_FRAMES, "%s: frame %d: a table entry is 0 to %d" % (self.name, n, MAX_FRAMES - 1))
        self._guard(self.spec["table"] + 2 * n, 2, "its table")
        ptr = self._u16(self.spec["table"] + 2 * n)
        layout = self.spec["layout"]
        o = self._cpu(ptr)
        count = self._byte(o)
        o += 1
        tmpl = None
        if layout == "konami-template" and count & 0x80:
            tmpl = self._cpu(self._u16(o)) + 1    # (the other metasprite's parts, after its own count byte)
            o += 2
            count &= 0x7F
        _need(count <= MAX_PARTS, "%s frame %d: %d parts" % (self.name, n, count))
        out, attr, ret = [], 0, None
        steps = 0
        while len(out) < count:
            steps += 1
            _need(steps <= 4 * MAX_PARTS, "%s frame %d: its parts do not end" % (self.name, n))
            if tmpl is None and layout == "konami-include":
                b = self._byte(o)
                if b == 0x80:
                    _need(ret is None, "%s frame %d: a part list continued twice" % (self.name, n))
                    ret = o + 3
                    o = self._cpu(self._u16(o + 1))
                    continue
                if b == 0x81:
                    _need(ret is not None, "%s frame %d: a 0x81 with no list to return to" % (self.name, n))
                    o, ret = ret, None
                    continue
            src = tmpl if tmpl is not None else o
            b = self._byte(src)
            y = _s8(b) >> 1
            if tmpl is not None:
                tile = self._byte(o)
                o += 1
                if b & 1:
                    x = self._byte(src + 2)
                    tmpl += 3
                else:
                    attr, x = self._byte(src + 2), self._byte(src + 3)
                    tmpl += 4
            else:
                tile = self._byte(o + 1)
                if b & 1:
                    x = self._byte(o + 2)
                    o += 3
                else:
                    attr, x = self._byte(o + 2), self._byte(o + 3)
                    o += 4
            out.append((y, tile, attr, _s8(x)))
        return out

    # ---- pixels
    def tile(self, t):
        """The 2-bit pixels of a sprite tile, rows of 8: 16 rows for 8x16 sprites (bit 0 of t picks the pattern
        table, the pair t & 0xFE, t | 1), 8 for 8x8 (from `base`)."""
        if self.spec["sprites"] == "8x16":
            bases = [(t & 1) * 0x1000 + (t & 0xFE) * 16 + k * 16 for k in (0, 1)]
        else:
            bases = [self.spec["base"] + t * 16]
        rows = []
        for b in bases:
            for y in range(8):
                lo, hi = self.pat[b + y], self.pat[b + y + 8]
                rows.append([((lo >> (7 - x)) & 1) | (((hi >> (7 - x)) & 1) << 1) for x in range(8)])
        return rows

    def image(self, n, flips=True):
        """(x, y, w, h, pixels) of frame n: its parts composed, earlier parts on top (the NES draws a lower OAM slot
        over a higher one); pixels are slots of palette(0) (1 + 3 x palette + colour - 1), 0 clear."""
        parts = self.parts(n)
        _need(parts, "%s frame %d draws nothing (no parts)" % (self.name, n))
        th = 16 if self.spec["sprites"] == "8x16" else 8
        x0 = min(p[3] for p in parts)
        y0 = min(p[0] for p in parts)
        x1 = max(p[3] for p in parts) + 8
        y1 = max(p[0] for p in parts) + th
        w, h = x1 - x0, y1 - y0
        px = [0] * (w * h)
        for y, t, a, x in reversed(parts):
            pal = a & 3
            _need(pal < len(self.pals), "%s frame %d: a part uses sprite palette %d, the source gives %d" % (
                self.name, n, pal, len(self.pals)))
            rows = self.tile(t)
            for ry in range(th):
                sy = th - 1 - ry if flips and a & 0x80 else ry
                row = rows[sy]
                for rx in range(8):
                    c = row[7 - rx if flips and a & 0x40 else rx]
                    if c:
                        px[(y - y0 + ry) * w + x - x0 + rx] = 1 + 3 * pal + c - 1
        return (x0, y0, w, h, px)

    def rgb(self):
        """The 16 slots of the frames' palette as (r, g, b) 8-bit: slot 0 black (clear), then each palette's colours
        1-3, the slots no palette fills black."""
        out = [(0, 0, 0)] * 16
        for p, pal in enumerate(self.pals):
            for c in (1, 2, 3):
                v = self.master[pal[c] & 0x3F]
                out[1 + 3 * p + c - 1] = (v >> 16, (v >> 8) & 255, v & 255)
        return out

    def palette5(self):
        """rgb() with 5-bit channels, as HoD's .col palettes hold them."""
        return [tuple(c >> 3 for c in rgb) for rgb in self.rgb()]


def body_range(code):
    """(0, size): the one ROM range an NES recipe reads, its whole body (as rom-sprite reads the CotM ROM)."""
    g = game(code)
    _need(g is not None, "%s is not an NES game the loader reads" % code)
    return 0, g["size"]
