"""GBA Castlevania art: the releases the ROM-art kinds read and the readers for Harmony of Dissonance's and Aria of
Sorrow's sprites, graphics pages, palettes and item icons (docs/research/ROM_ART_RECIPES.md section 13).

Releases (RELEASES): every GBA Castlevania dump checked on this PC, pinned by SHA-1. A release with a `base` keeps the
base release's offsets everywhere but in its `differs` ranges (found by comparing the two dumps byte for byte): a
recipe written for the base (its game code) runs on it too, as long as the offsets the recipe names itself stay out of
those ranges (`check_range`). Data the readers reach by following the ROM's own pointers needs no check: the
release's pointers lead to its own copy. The Castlevania Double Pack (16 MB, both games on one cart, laid out anew)
is two releases with codes of their own (BXKE-ACH, BXKE-A2C, BXKP-ACH, BXKP-A2C): each is the cart's game code
(`header`) and one game's offsets inside it. The Castlevania Advance Collection on Steam (hodlib/m2collection.py) holds
each region's ROM as M2 patched it: releases <code>-ADV, header the cartridge's game code, base the release whose
recipes they run (found by comparing each with the cartridge dump; the European CotM's against the USA one, as AAMP's).

Formats (the engine Harmony of Dissonance and Aria of Sorrow share; DSVEdit's notes as hints, checked on the dumps):
  graphics page   4 bytes: u8 type (0 raw, 1 LZ77 at the u32 after the header), u8 bits per pixel (4; 8 refused),
                  u8 ?, u8 size in 512-byte blocks (raw); then the 4-bit tiles, 16 to a row (128 pixels wide)
                  LZ77 data unpacks to the same: 4 bytes (0, bits, u16 size / 256 x 256), then the tiles
  graphics list   u8 ?, u8 count, u8 ?, u8 ?, then count u32 pointers to pages
  palette list    u8 0, u8 ?, u8 rows, u8 0, then rows x 16 BGR555 colours
  sprite          HoD: u16 frames, u16 ?, u32 frame list, u32 first animation (no animation list: the game's code
                  names them; a recipe gives the list it reads, `anims`); AoS: u16 frames, u16 animations, u32 frame
                  list, u32 first animation, u32 animation list (u32 pointers)
  frame           HoD 12 bytes (u16 parts at +4, u32 first part at +8); AoS 16 (u8 parts at +5, u32 first part at +12)
  part            12 bytes: s8 x, s8 y, u16 ?, u8 u, v (page pixels, the tile's), u8 w, h, u8 OBJ size/shape, u8 page,
                  u8 flips (bit 1 x, bit 0 y), u8 ?
  animation       u16 steps, u16 step kind, then the steps: kind 1 4 bytes (u8 frame, u8 ticks), 2 8 bytes and 3 12
                  bytes (u16 frame, u16 ticks, then boxes); kind 0 (another layout) is refused
Item icons are 16x16, 64 to a page (8 to a row), in the item palette list.
"""
import hashlib
import struct

from . import cotm_gfx as cg

BASE = 0x08000000
ROM_SIZE = 8 << 20
DOUBLE_PACK_SIZE = 16 << 20


class GbaArtError(Exception):
    pass


def _need(cond, what):
    if not cond:
        raise GbaArtError(what)


# Every release: code -> name, game, SHA-1; base and differs for a release that shares the base's offsets.
RELEASES = {
    "AAME": {"name": "Castlevania: Circle of the Moon (USA)", "game": "cotm", "sha1": None},   # (cotm_gfx's pin)
    "AAMP": {"name": "Castlevania: Circle of the Moon (Europe)", "game": "cotm",
             "sha1": "a127e0c62ce61cd72661a1af6f0bda18bcad26b3", "base": "AAME",
             # (the code, eleven pointer words into the text, and the text and data from 0x636512 on, which sit 0x4C
             # lower: the art between is the USA ROM's, byte for byte)
             "differs": ((0x0, 0xBEB15), (0xC3344, 0xC3345), (0xC339C, 0xC339D), (0xC3514, 0xC3515), (0xC3BA0, 0xC3BA1),
                         (0xC4154, 0xC4155), (0xC4170, 0xC4171), (0xC418C, 0xC418D), (0xCA968, 0xCA969),
                         (0xCA970, 0xCA971), (0xCAA40, 0xCAA41), (0xCAA48, 0xCAA49), (0x636512, 0x800000))},
    "ACHE": {"name": "Castlevania: Harmony of Dissonance (USA)", "game": "hodis",
             "sha1": "b90da0d9be0b3a0893cd9e2c399056bcf9579e21"},
    "ACHP": {"name": "Castlevania: Harmony of Dissonance (Europe)", "game": "hodis",
             "sha1": "58034adf2cf788ed308286090987ca73f807a54f", "base": "ACHE",
             # (the header, three code words and one 558-byte block of the title screen's data)
             "differs": ((0xAF, 0xB0), (0xBD, 0xBE), (0x2208, 0x220A), (0x25B4, 0x25BA), (0x29E4, 0x29E6),
                         (0x163984, 0x163BB2))},
    "ACHJ": {"name": "Castlevania: Byakuya no Concerto (Japan)", "game": "hodis",
             "sha1": "3aeb81ee60fa3e56a56ee069b0ce0d8bc34d9c4c"},
    "A2CE": {"name": "Castlevania: Aria of Sorrow (USA)", "game": "aos",
             "sha1": "abd71fe01ebb201bcc133074db1dd8c5253776c7"},
    "A2CP": {"name": "Castlevania: Aria of Sorrow (Europe)", "game": "aos",
             "sha1": "2e8302c2a5a61614749f609d7edc8c3e6af20585"},
    "A2CJ": {"name": "Castlevania: Akatsuki no Minuet (Japan)", "game": "aos",
             "sha1": "0e086345f3bef45611c252adf1f4d1fbe642f2c1"},
    # (the Double Packs: one 16 MB cart, game code BXKE / BXKP, holding Harmony of Dissonance (the USA release's data,
    # 0x7FB20 higher) and Aria of Sorrow (the USA / European release's, moved in pieces); a recipe names one game)
    "BXKE-ACH": {"name": "Castlevania Double Pack (USA): Harmony of Dissonance", "game": "hodis", "header": "BXKE",
                 "size": DOUBLE_PACK_SIZE, "sha1": "1ba25e80cfbc3d667a0f5d4cbeb295580f586edb"},
    "BXKE-A2C": {"name": "Castlevania Double Pack (USA): Aria of Sorrow", "game": "aos", "header": "BXKE",
                 "size": DOUBLE_PACK_SIZE, "sha1": "1ba25e80cfbc3d667a0f5d4cbeb295580f586edb"},
    "BXKP-ACH": {"name": "Castlevania Double Pack (Europe): Harmony of Dissonance", "game": "hodis", "header": "BXKP",
                 "size": DOUBLE_PACK_SIZE, "sha1": "e7aea4480f02822904eef1d7b51c18f169881075"},
    "BXKP-A2C": {"name": "Castlevania Double Pack (Europe): Aria of Sorrow", "game": "aos", "header": "BXKP",
                 "size": DOUBLE_PACK_SIZE, "sha1": "e7aea4480f02822904eef1d7b51c18f169881075"},
}
# (the Advance Collection's ROMs: each region's cartridge ROM with 10-20 KB patched, everything else where the
# cartridge has it; differs: where it is not the base's, merged to 1 KB gaps. The Japanese Circle of the Moon (AAMJ)
# is refused as its cartridge is)
_ADV = "Castlevania Advance Collection: "
RELEASES.update({
    "AAME-ADV": {"name": _ADV + "Circle of the Moon (USA)", "game": "cotm", "header": "AAME", "base": "AAME",
                 "collection": True, "sha1": "9483aa48b384ff3142c47fe81c13ca874a608eb0",
                 "differs": ((0x374, 0x376), (0x141E, 0x143F), (0x6968, 0x6969), (0xD3DA, 0xD3E3), (0x112FC, 0x11304),
                             (0x1380C, 0x13814), (0x151E0, 0x151E8), (0x8AC9A, 0x8AF6A), (0x8BA9E, 0x8BBE0),
                             (0x8D36A, 0x8D63E), (0xBEAB2, 0xBEAF7), (0xBF7B9, 0xC1762), (0x636400, 0x636600),
                             (0x6428A6, 0x6428BF), (0x680001, 0x6800B6), (0x682000, 0x682030), (0x683000, 0x68307C))},
    "AAMP-ADV": {"name": _ADV + "Circle of the Moon (Europe)", "game": "cotm", "header": "AAMP", "base": "AAME",
                 "collection": True, "sha1": "30a2fd3fe95a8a84b02da7ddbc8b2a90e0553d9b",
                 "differs": ((0x0, 0xBEB15), (0xBF7B9, 0xC1762), (0xC3344, 0xC3515), (0xC3BA0, 0xC3BA1),
                             (0xC4154, 0xC418D), (0xCA968, 0xCAA49), (0x636400, 0x800000))},
    "ACHE-ADV": {"name": _ADV + "Harmony of Dissonance (USA)", "game": "hodis", "header": "ACHE", "base": "ACHE",
                 "collection": True, "sha1": "58a562662f416846b7e3575da2844f2fda72f6c1",
                 "differs": ((0x372, 0x374), (0x7A4, 0x7A5), (0x27242, 0x278B7), (0x285F8, 0x28601), (0x2A6E4, 0x2A6E5),
                             (0x2ABB4, 0x2ABB5), (0x313B4, 0x313BC), (0xBB655, 0xBD73A), (0x495E60, 0x495E69),
                             (0x4B14CC, 0x4B150A), (0x4EC4E4, 0x4ECDC1), (0x52F78C, 0x53075F), (0x6A0000, 0x6A002C))},
    "ACHP-ADV": {"name": _ADV + "Harmony of Dissonance (Europe)", "game": "hodis", "header": "ACHP", "base": "ACHE",
                 "collection": True, "sha1": "3997c7a3bd3b47165f78fe96e1d20e8037fea555",
                 "differs": ((0xAF, 0x374), (0x7A4, 0x7A5), (0x2208, 0x25BA), (0x29E4, 0x29E6), (0x27242, 0x278B7),
                             (0x285F8, 0x28601), (0x2A6E4, 0x2A6E5), (0x2ABB4, 0x2ABB5), (0x313B4, 0x313BC),
                             (0xBB655, 0xBD73A), (0x163984, 0x163BB2), (0x495E60, 0x495E69), (0x4B14CC, 0x4B150A),
                             (0x4EC4E4, 0x4ECDC1), (0x52F78C, 0x53075F), (0x6A0000, 0x6A002C))},
    "ACHJ-ADV": {"name": _ADV + "Byakuya no Concerto (Japan)", "game": "hodis", "header": "ACHJ", "base": "ACHJ",
                 "collection": True, "sha1": "094ed1081bc7aa69ac2214718f54b7f99517cad8",
                 "differs": ((0x372, 0x374), (0x26716, 0x26D8B), (0x27ACC, 0x27AD5), (0x29B5C, 0x29B5D),
                             (0x2A008, 0x2A009), (0x3084C, 0x30854), (0xBAAF1, 0xBCBD6), (0x48D4E0, 0x48D4E9),
                             (0x4B1D2C, 0x4B1D6A), (0x4EC6AC, 0x4ECF89), (0x52FCB4, 0x530C87), (0x6A0000, 0x6A002C))},
    "A2CE-ADV": {"name": _ADV + "Aria of Sorrow (USA)", "game": "aos", "header": "A2CE", "base": "A2CE",
                 "collection": True, "sha1": "f2869a861f1be637a1d1b57009cb42cc06b82e09",
                 "differs": ((0x348, 0x34A), (0x2CF0, 0x2F31), (0x4366, 0x440A), (0xEA9A, 0xEAA4), (0x478D8, 0x479A9),
                             (0xD86B9, 0xDA79E), (0x1CC018, 0x1CC01B), (0x20A106, 0x20A122), (0x4F0CE5, 0x4F0D2E),
                             (0x5078D4, 0x5078D5), (0x5254B8, 0x5254F2), (0x644EC5, 0x64579F), (0x64C6FD, 0x64CFB9),
                             (0x64F805, 0x6500AE), (0x660000, 0x6610BD), (0x700000, 0x7000E4))},
    "A2CP-ADV": {"name": _ADV + "Aria of Sorrow (Europe)", "game": "aos", "header": "A2CP", "base": "A2CP",
                 "collection": True, "sha1": "02dc76fdfe464877202b3d59cd102d626d194fe6",
                 "differs": ((0x348, 0x34A), (0x2CE7, 0x2F45), (0x437A, 0x441E), (0xEAAE, 0xEAB8), (0x478EC, 0x479BD),
                             (0xD86CD, 0xDA7B2), (0x1CC02C, 0x1CC02F), (0x20A11A, 0x20A136), (0x4F0CF9, 0x4F0D42),
                             (0x50790C, 0x50790D), (0x50881C, 0x50881D), (0x50972C, 0x50972D), (0x525510, 0x52554A),
                             (0x644F1D, 0x6457F7), (0x64C755, 0x64D011), (0x64F85D, 0x650106), (0x660000, 0x6610BD),
                             (0x700000, 0x7000E4))},
    "A2CJ-ADV": {"name": _ADV + "Akatsuki no Minuet (Japan)", "game": "aos", "header": "A2CJ", "base": "A2CJ",
                 "collection": True, "sha1": "7f513361dcb5321a1d430f2fd291eb8aac9ce319",
                 "differs": ((0x348, 0x34A), (0x3F92, 0x4036), (0xDCB6, 0xDCC0), (0x4620C, 0x462DD), (0xD6C91, 0xD8D76),
                             (0x1A6E34, 0x1A6E37), (0x21CF6E, 0x21CF8A), (0x4BCC49, 0x4BCC92), (0x4D3AE0, 0x4D3AE2),
                             (0x4FBDB8, 0x4FBDF2), (0x5F948D, 0x5F9D28), (0x620000, 0x6210BD), (0x700000, 0x7000E4))},
})
DOUBLE_PACKS = {"BXKE": "Castlevania Double Pack (USA)", "BXKP": "Castlevania Double Pack (Europe)"}
# (GBA Castlevania dumps the readers refuse, by name: no Japanese Circle of the Moon was on this PC to find its
# offsets)
REFUSED = {
    "AAMJ": ("Akumajou Dracula: Circle of the Moon (Japan)", "AAME or AAMP"),
}
GAME_NAMES = {"cotm": "Circle of the Moon", "hodis": "Harmony of Dissonance", "aos": "Aria of Sorrow"}


def pin(code):
    """The SHA-1 a release is held to (the USA CotM ROM's is cotm_gfx.COTM_SHA1, the one every CotM kind checks)."""
    return RELEASES[code]["sha1"] or cg.COTM_SHA1


def header(code):
    """The game code in a release's ROM header (a Double Pack release's: the cart's, BXKE or BXKP)."""
    return RELEASES.get(code, {}).get("header", code)   # (any other ROM kind's code: itself)


def size(code):
    """A release's ROM size: 8 MB, a Double Pack's 16 MB (the one range a recipe for it reads)."""
    return RELEASES.get(code, {}).get("size", ROM_SIZE)


def label(code):
    """A dump's name for messages (dumps.GbaRom's label, by its header's game code): the release's name and code, or
    None for an unknown code."""
    if code in DOUBLE_PACKS:
        return "%s, %s" % (DOUBLE_PACKS[code], code)
    if code in RELEASES:
        return "%s, %s" % (RELEASES[code]["name"], code)
    if code in REFUSED:
        return "%s, %s" % (REFUSED[code][0], code)
    return None


def codes(code):
    """The releases a recipe for `code` reads: the code and the releases that keep its offsets."""
    return (code,) + tuple(c for c, r in RELEASES.items() if r.get("base") == code)


def spec_codes(code):
    """{"game_codes": the header game codes of codes(code)} for a recipe's rom_spec when they are not just `code` (other
    releases run it too, or a Double Pack release, whose dump's game code is the cart's), else {} (a rom_spec without
    the key reads its own game code only: resrecipes.rom_codes)."""
    c = tuple(dict.fromkeys(header(k) for k in codes(code)))
    return {"game_codes": c} if c != (code,) else {}


def release(rom, code):
    """(ROM bytes, the release's code) of an opened dumps.GbaRom or bytes, checked: the release's size (8 MB; a Double
    Pack's 16), a game code a recipe for `code` reads (`codes`; a Double Pack release's: the cart's), and that release's
    SHA-1. The code returned is the release's (RELEASES), not always the header's."""
    want = size(code)
    if hasattr(rom, "read_range"):
        _need(getattr(rom, "size", None) == want, "not a %d MB GBA ROM" % (want >> 20))
        rom = rom.read_range(0, want)
    _need(isinstance(rom, (bytes, bytearray, memoryview)), "the ROM must be bytes or an opened GBA ROM")
    rom = bytes(rom)
    ok = codes(code)
    names = " or ".join("%s (%s)" % (RELEASES[c]["name"], header(c)) for c in ok)
    have = rom[0xAC:0xB0].decode("ascii", "replace") if len(rom) >= 0xB0 else "?"
    found = [c for c in ok if header(c) == have]
    if not found:
        if have in REFUSED:
            _need(False, "%s (%s) is not read: no copy was at hand to find its offsets. This recipe reads %s" % (
                REFUSED[have][0], have, names))
        if have in DOUBLE_PACKS:
            _need(False, "%s: this recipe reads %s; the Double Pack's games have recipes of their own (%s)" % (
                label(have), names, ", ".join(c for c in RELEASES if header(c) == have)))
        _need(False, "%s: this recipe reads %s" % (label(have) or "a GBA ROM with game code %r" % have, names))
    sha1 = hashlib.sha1(rom).hexdigest()   # (a cartridge's ROM or the Advance Collection's: the one it is)
    have = next((c for c in found if len(rom) == size(c) and sha1 == pin(c)), found[0])
    _need(len(rom) == size(have), "not the %d MB %s ROM (%d bytes)" % (size(have) >> 20, names, len(rom)))
    _need(sha1 == pin(have),
          "not the unmodified %s ROM (SHA-1 %s expected)" % (RELEASES[have]["name"], pin(have)))
    return rom, have


def check_range(have, off, size, what):
    """Refuse an offset a recipe names itself when the release `have` differs there from the base it shares offsets
    with (a recipe for the USA ROM run on the European one)."""
    r = RELEASES.get(have, {})
    for lo, hi in r.get("differs", ()):
        if off < hi and lo < off + size:
            _need(False, "%s reads 0x%X-0x%X, where %s differs from %s: a recipe that runs on both reads only data "
                         "the two share" % (what, off, off + size, r["name"], RELEASES[r["base"]]["name"]))


def _u32(rom, at, what):
    _need(0 <= at and at + 4 <= len(rom), "%s: read past the ROM at 0x%X" % (what, at))
    return struct.unpack_from("<I", rom, at)[0]


def pointer(rom, at, what):
    """The ROM offset the u32 at `at` points to."""
    p = _u32(rom, at, what)
    _need(BASE <= p < BASE + len(rom), "%s: the pointer at 0x%X is 0x%08X, not into the ROM" % (what, at, p))
    return p - BASE


# ------------------------------------------------------------------------------------------------ pages, palettes

MAX_PAGE = 0x8000          # (a page's tiles: 32 KB at most, 128x512 pixels)


class Page:
    """A graphics page: its 4-bit pixels, 128 wide (pixel (x, y) at px[y * 128 + x]), `rows` tall."""

    def __init__(self, rom, at, what, guard=None):
        _need(0 <= at and at + 8 <= len(rom), "%s: no graphics page at 0x%X" % (what, at))
        kind, bpp, _u, blocks = rom[at:at + 4]
        _need(bpp == 4, "%s: the page at 0x%X has %d bits a pixel (4-bit pages are read)" % (what, at, bpp))
        if kind == 0:
            size = 512 * blocks
            _need(0 < size <= MAX_PAGE and at + 4 + size <= len(rom), "%s: the page at 0x%X is %d bytes" % (
                what, at, size))
            if guard:
                guard(at, 4 + size)
            tiles = rom[at + 4:at + 4 + size]
        else:
            _need(kind == 1, "%s: the page at 0x%X is of kind %d (0 raw, 1 LZ77)" % (what, at, kind))
            if guard:
                guard(at, 8)
            try:
                tiles = cg.lz77(rom, pointer(rom, at + 4, what))
            except cg.CotmGfxError as e:
                raise GbaArtError("%s: the page at 0x%X: %s" % (what, at, e)) from None
            if len(tiles) % 32 == 4 and tiles[:2] == b"\0\4":         # (what comes out has a header of a raw page's kind itself)
                tiles = tiles[4:]
            _need(0 < len(tiles) <= MAX_PAGE, "%s: the page at 0x%X unpacks to %d bytes" % (what, at, len(tiles)))
        n = len(tiles) // 32
        self.rows = (n + 15) // 16 * 8
        px = bytearray(128 * self.rows)
        for t in range(n):
            ox, oy = (t % 16) * 8, (t // 16) * 8
            src = tiles[32 * t:32 * t + 32]
            for r in range(8):
                row = (oy + r) * 128 + ox
                for c in range(4):
                    b = src[4 * r + c]
                    px[row + 2 * c] = b & 15
                    px[row + 2 * c + 1] = b >> 4
        self.px = px

    def crop(self, u, v, w, h, fx=False, fy=False, what="a part"):
        _need(u + w <= 128 and v + h <= self.rows, "%s: %dx%d at (%d, %d), outside its page (128x%d)" % (
            what, w, h, u, v, self.rows))
        return [self.px[(v + (h - 1 - r if fy else r)) * 128 + u + (w - 1 - c if fx else c)]
                for r in range(h) for c in range(w)]


def gfx_list(rom, at, what, guard=None):
    """The page offsets of a graphics list."""
    _need(0 <= at and at + 4 <= len(rom), "%s: no graphics list at 0x%X" % (what, at))
    n = rom[at + 1]
    _need(1 <= n <= 64, "%s: the graphics list at 0x%X names %d pages (1 to 64)" % (what, at, n))
    if guard:
        guard(at, 4 + 4 * n)
    return [pointer(rom, at + 4 + 4 * k, what) for k in range(n)]


def palette(rom, at, i, what, guard=None):
    """Palette i of the palette list at `at`: 16 (r, g, b), 5 bits each."""
    _need(0 <= at and at + 4 <= len(rom), "%s: no palette list at 0x%X" % (what, at))
    z0, _u, rows, z1 = rom[at:at + 4]
    _need(z0 == 0 and z1 == 0 and rows, "%s: no palette list at 0x%X" % (what, at))
    _need(0 <= i < rows, "%s: no palette %d (the list at 0x%X has %d)" % (what, i, at, rows))
    _need(at + 4 + 32 * rows <= len(rom), "%s: the palette list at 0x%X runs past the ROM" % (what, at))
    if guard:
        guard(at, 4 + 32 * rows)
    cols = struct.unpack_from("<16H", rom, at + 4 + 32 * i)
    return [(c & 31, (c >> 5) & 31, (c >> 10) & 31) for c in cols]


# ------------------------------------------------------------------------------------------------ sprites

STEP_SIZES = {1: 4, 2: 8, 3: 12}
MAX_PARTS, MAX_FRAMES, MAX_ANIMS, MAX_STEPS = 128, 4096, 512, 512


def anim_list(rom, at, count, what, guard=None):
    """The animation offsets of a list of u32 pointers (0: no animation there)."""
    _need(1 <= count <= MAX_ANIMS and 0 <= at and at + 4 * count <= len(rom), "%s: no list of %d animations at 0x%X" % (
        what, count, at))
    if guard:
        guard(at, 4 * count)
    out = []
    for k in range(count):
        p = _u32(rom, at + 4 * k, what)
        out.append(None if p == 0 else pointer(rom, at + 4 * k, what))
    return out


def anim_step(rom, anims, a, k, what):
    """The frame number of step k of animation a."""
    _need(0 <= a < len(anims), "%s has no animation %d (%d)" % (what, a, len(anims)))
    at = anims[a]
    _need(at is not None, "%s: animation %d is empty" % (what, a))
    _need(at + 4 <= len(rom), "%s: animation %d is past the ROM" % (what, a))
    count, kind = struct.unpack_from("<HH", rom, at)
    _need(kind in STEP_SIZES, "%s: animation %d has steps of kind %d (1, 2 and 3 are read)" % (what, a, kind))
    _need(0 <= k < count <= MAX_STEPS, "%s: animation %d has %d steps, no step %d" % (what, a, count, k))
    s = at + 4 + STEP_SIZES[kind] * k
    _need(s + STEP_SIZES[kind] <= len(rom), "%s: animation %d step %d is past the ROM" % (what, a, k))
    return rom[s] if kind == 1 else struct.unpack_from("<H", rom, s)[0]


class Sprite:
    """A HoD or AoS sprite: frames of parts (x, y, u, v, w, h, page, fx, fy) and, for AoS, its animations."""

    def __init__(self, rom, game, at, what, guard=None):
        _need(game in ("hodis", "aos"), "%s: no sprite reader for %s" % (what, game))
        size = 16 if game == "aos" else 12
        _need(0 <= at and at + size <= len(rom), "%s: no sprite at 0x%X" % (what, at))
        if guard:
            guard(at, size)
        nf, na = struct.unpack_from("<HH", rom, at)
        _need(1 <= nf <= MAX_FRAMES, "%s: the sprite at 0x%X has %d frames" % (what, at, nf))
        fl = pointer(rom, at + 4, what)
        fsize = 16 if game == "aos" else 12
        _need(fl + fsize * nf <= len(rom), "%s: the frame list runs past the ROM" % what)
        self.frames = []
        for i in range(nf):
            f = fl + fsize * i
            if game == "aos":
                np_ = rom[f + 5]
                pp = pointer(rom, f + 12, what) if np_ else 0
            else:
                np_ = struct.unpack_from("<H", rom, f + 4)[0]
                pp = pointer(rom, f + 8, what) if np_ else 0
            _need(np_ <= MAX_PARTS and pp + 12 * np_ <= len(rom), "%s frame %d: %d parts" % (what, i, np_))
            parts = []
            for k in range(np_):
                x, y, _u, u, v, w, h, _s, page, fl_, _z = struct.unpack_from("<bbHBBBBBBBB", rom, pp + 12 * k)
                parts.append((x, y, u // 8 * 8, v // 8 * 8, w, h, page, bool(fl_ & 2), bool(fl_ & 1)))
            self.frames.append(parts)
        self.anims = None
        if game == "aos" and na:
            _need(na <= MAX_ANIMS, "%s: the sprite at 0x%X has %d animations" % (what, at, na))
            self.anims = anim_list(rom, pointer(rom, at + 12, what), na, what)


# ------------------------------------------------------------------------------------------------ icons

def icon(rom, pages, palettes, n, pal, what, guard=None):
    """(16, 16, pixels, palette) of item icon n (64 to a page, 8 to a row) in palette `pal` of the list at
    `palettes`."""
    _need(0 <= n < 64 * len(pages), "%s: icon %d (the pages hold %d)" % (what, n, 64 * len(pages)))
    pg = Page(rom, pages[n // 64], what, guard)
    j = n % 64
    px = pg.crop((j % 8) * 16, (j // 8) * 16, 16, 16, what=what)
    return 16, 16, px, palette(rom, palettes, pal, what, guard)
