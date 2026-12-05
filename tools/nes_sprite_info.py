"""A mod maker's helper for rom-sprite's nes-sprite source and rom-icon's NES icons: reads YOUR OWN Castlevania,
Castlevania II: Simon's Quest or Castlevania III: Dracula's Curse (NES, USA) ROM and prints or writes what a recipe
needs (docs/research/ROM_ART_RECIPES.md section 14): the nes-sprite source of a character, the resources block (the
ROM's body by sha256) and the frames, and can draw frames to a PNG so you can pick them. Nothing from the ROM is kept
or sent anywhere; the PNG is for you.

  python tools/nes_sprite_info.py ROM.nes --list
  python tools/nes_sprite_info.py ROM.nes --preset simon --png simon.png
  python tools/nes_sprite_info.py ROM.nes --preset simon --frames 1-15 --name simon --recipe simon.json
  python tools/nes_sprite_info.py ROM.nes --preset items --icons 80:100,43:101 --sheet sub --recipe icons.json

A preset is a character's source as the game draws it in its first stage: the pattern banks (CHR) the game has
loaded, its sprite palettes (the ROM's own bytes where the game keeps them as one block) and its metasprite table.
--source FILE.json names your own source instead (the nes-sprite keys, section 14).
"""
import argparse
import hashlib
import json
import os
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hodlib import dumps, item_icons, nes_gfx, romart  # noqa: E402


def _kb(*banks):
    """CHR loads of 1 KB CHR-ROM banks (CV3's MMC5 1 KB mode) to the pattern KBs 0, 1, ... in order (None: skip)."""
    return [{"at": "0x%X" % (0x40000 + b * 0x400), "size": "0x400", "to": "0x%X" % (k * 0x400)}
            for k, b in enumerate(banks) if b is not None]


_CV1 = {"chr": [{"at": "0x5008", "size": "0xE00", "to": "0x0"},       # (stage 1's sprite uploads: bank 1 $9008, the
                {"at": "0x5FE8", "size": "0xD20", "to": "0xFE0"},     # list at $FDBB in bank 7)
                {"at": "0x7A08", "size": "0x300", "to": "0x1D00"}],
        "palettes": {"at": "0x1CDEB", "count": 4},
        "table": "0xFBE", "cpu": [{"cpu": "0x8000", "at": "0x0", "size": "0x4000"},
                                  {"cpu": "0xC000", "at": "0x1C000", "size": "0x4000"}],
        "layout": "konami-include"}
_CV2 = {"chr": [{"at": "0x20000", "size": "0x2000", "to": "0x0"}],
        "palettes": [[15, 15, 22, 32], [15, 39, 32, 22], [15, 23, 32, 15], [15, 0, 32, 15]],
        "table": "0x2C30", "cpu": [{"cpu": "0x8000", "at": "0x0", "size": "0x4000"},
                                   {"cpu": "0xC000", "at": "0x1C000", "size": "0x4000"}],
        "layout": "konami-template"}
_CV3_CPU = [{"cpu": "0x8000", "at": "0x34000", "size": "0x4000"}]   # (banks $1A, $1B: the draw code's)
_CV3_REST = (8, 11, 64, 54, 66, 67)   # (pattern KBs 2-7 in the first stage: sub-weapons, effects)


def _cv3(own, table, pal):
    return {"chr": _kb(*(own + _CV3_REST)), "palettes": {"at": "0x%X" % pal, "count": 4}, "table": "0x%X" % table,
            "cpu": _CV3_CPU, "layout": "konami"}


# game code -> preset -> (source, the frames it is, what they are)
PRESETS = {
    "NES-CV1-USA": {
        "simon": (_CV1, list(range(1, 16)), "Simon: frames 1-15 (walk 1-3, crouch, whip 4-9, hurt, stairs); his whip "
                                            "16-24"),
        "items": (_CV1, [38, 74, 39, 43, 76, 80, 81, 82, 73, 75, 114],
                  "pickups: big heart 38, small heart 74, cross 39, holy water 43, axe 76, dagger 80, double and "
                  "triple shot 81-82, money bag 73, pot roast 75, rosary 114"),
    },
    "NES-CV2-USA": {
        "simon": (_CV2, list(range(1, 14)), "Simon: frames 1-13"),
    },
    "NES-CV3-USA": {
        "trevor": (_cv3((0, 1), 0x3425C, 0x984), list(range(1, 32)), "Trevor: frames 1-31; sub-weapons 32-39"),
        "grant": (_cv3((2, 3), 0x34324, 0x997), list(range(1, 32)), "Grant"),
        "sypha": (_cv3((4, 5), 0x342CC, 0x9AA), list(range(1, 32)), "Sypha"),
        "alucard": (_cv3((6, 7), 0x34378, 0x9BD), list(range(1, 32)), "Alucard"),
        "items": (_cv3((0, 1), 0x3425C, 0x984), list(range(32, 40)), "Trevor's thrown sub-weapons: frames 32-39"),
    },
}


class Rom:
    """The player's NES ROM: its game code (by its body's SHA-1) and its body."""

    def __init__(self, path):
        d = dumps.open_dump(path, "nes-rom")
        try:
            if not d.game_code:
                raise SystemExit("%s is %s: this helper reads the USA Castlevania I, II and III" % (path, d.label))
            self.code, self.label = d.game_code, d.label
            self.body = d.read_range(0, d.body_size)
            self.sha256 = d.content_sha256()
        finally:
            d.close()


def _frames(text):
    out = []
    for part in text.split(","):
        a, _, b = part.partition("-")
        out += list(range(int(a, 0), int(b, 0) + 1)) if b else [int(a, 0)]
    return out


def resources_block(rom, sid="rom"):
    """A resources block that takes the ROM's body, pinned by its sha256 (the body: no iNES header)."""
    g = nes_gfx.game(rom.code)
    return {"sources": [{"id": sid, "kind": "nes-rom", "label": g["name"] + " ROM",
                         "accept": [{"id": "usa", "label": "USA", "game_code": rom.code, "sha256": rom.sha256}]}],
            "files": [{"name": "raw/%s/body.bin" % sid, "from": sid, "get": {"offset": 0, "size": len(rom.body)},
                       "sha256": hashlib.sha256(rom.body).hexdigest()}],
            "make": []}


def write_recipe(path, rom, src, frames, name):
    """A hodmod fragment: "resources" (your ROM's body by sha256) and "make" (one rom-sprite entry for a package)."""
    if not (1 <= len(name) <= 5 and all(c.isalnum() or c == "_" for c in name)):   # (c_<name>.col: the template's
        raise SystemExit("--name: 1 to 5 letters, digits or _")                     # palette name slot is 11 long)
    params = {"rom": rom.code, "sources": {"src": dict(src, format="nes-sprite")},
              "template": {"opd": "opd/skill/rbc/p_rbc08.opd", "csr": "opd/skill/rbc/f_rbc08.csr",
                           "col": "opd/skill/rbc/c_rbc08.col"},
              "sprites": [{"opd": "p_%s.opd" % name, "pages": "f_%s" % name, "col": "c_%s.col" % name,
                           "to": "package:data/%s/" % name, "pack": "rows", "palettes": [{"src": "src"}],
                           "frames": [{"src": "src", "frame": n} for n in frames]}]}
    romart.parse(params)   # (it parses, or this stops here)
    frag = {"resources": resources_block(rom), "make": {"data/%s/p_%s.opd" % (name, name): {
        "kind": "rom-sprite", "params": params}}}
    _write(path, frag)


def write_icons(path, rom, src, pairs, sheet):
    """A hodmod fragment: "resources" and "overlay" (one rom-icon overlay on the base sheet)."""
    params = {"rom": rom.code, "sheet": sheet, "icons": [dict(src, cell=c, frame=f) for f, c in pairs]}
    item_icons.parse(params)
    frag = {"resources": resources_block(rom), "overlay": {
        "target": item_icons.sheet_path(sheet), "build": {"kind": "rom-icon", "output": "icon00_%s.dds" % sheet,
                                                          "params": params}}}
    _write(path, frag)


def _write(path, frag):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(frag, f, indent=1)
        f.write("\n")


def png(path, frames, rgb):
    """The frames side by side on one transparent strip, each frame's origin on a common baseline."""
    ims = [f for f in frames if f[2]]
    top = min(y for x, y, w, h, _ in ims)
    bottom = max(y + h for x, y, w, h, _ in ims)
    W, H = sum(w + 4 for x, y, w, h, _ in ims), bottom - top
    rgba = bytearray(W * H * 4)
    cx = 0
    for x, y, w, h, px in ims:
        for r in range(h):
            for c in range(w):
                v = px[r * w + c]
                if v:
                    o = ((y - top + r) * W + cx + c) * 4
                    rgba[o:o + 4] = bytes(rgb[v] + (255,))
        cx += w + 4
    raw = b"".join(b"\0" + bytes(rgba[r * W * 4:(r + 1) * W * 4]) for r in range(H))

    def chunk(t, b):
        return struct.pack(">I", len(b)) + t + b + struct.pack(">I", zlib.crc32(t + b))
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 6, 0, 0, 0)) +
                chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("rom")
    ap.add_argument("--list", action="store_true", help="list the presets of this game")
    ap.add_argument("--preset", help="a character's source (--list)")
    ap.add_argument("--source", help="your own nes-sprite source, a JSON file (instead of --preset)")
    ap.add_argument("--frames", help="frame numbers, e.g. 1-15 or 4,5,6 (default: the preset's)")
    ap.add_argument("--png", help="draw the frames to this PNG")
    ap.add_argument("--recipe", help="write a hodmod fragment here: the resources block and a rom-sprite make entry")
    ap.add_argument("--name", default="nesart", help="the made sprite's name, up to 5 characters")
    ap.add_argument("--icons", help="frame:cell pairs for a rom-icon fragment (--recipe), e.g. 80:100,43:101")
    ap.add_argument("--sheet", default="sub", help="the icon sheet for --icons (item, sub, armor, weapon)")
    a = ap.parse_args(argv)
    rom = Rom(a.rom)
    print("%s (%s), body sha256 %s" % (rom.label, rom.code, rom.sha256))
    presets = PRESETS[rom.code]
    if a.list:
        for k, (_s, _f, what) in presets.items():
            print("  %-8s %s" % (k, what))
        return 0
    if a.source:
        with open(a.source, encoding="utf-8") as f:
            src, frames = json.load(f), []
        src.pop("format", None)
    elif a.preset:
        if a.preset not in presets:
            raise SystemExit("--preset: %s" % ", ".join(presets))
        src, frames, _ = presets[a.preset]
    else:
        raise SystemExit("name --preset (--list shows them) or --source")
    if a.frames:
        frames = _frames(a.frames)
    try:
        sp = nes_gfx.Sprites(nes_gfx.parse_source(src, "the source", len(rom.body)), rom.body)
        print("\nthe rom-sprite source (\"rom\": \"%s\"):" % rom.code)
        print(json.dumps({"src": dict(src, format="nes-sprite")}, indent=1))
        if a.png:
            if not frames:
                raise SystemExit("--png needs --frames")
            png(a.png, [sp.image(n) for n in frames], sp.rgb())
            print("\nwrote %s (frames %s)" % (a.png, ",".join(map(str, frames))))
        if a.recipe and a.icons:
            pairs = [tuple(int(v, 0) for v in p.split(":")) for p in a.icons.split(",")]
            write_icons(a.recipe, rom, src, pairs, a.sheet)
            print("\nwrote %s (rom-icon: %s)" % (a.recipe, ", ".join("frame %d in cell %d" % p for p in pairs)))
        elif a.recipe:
            if not frames:
                raise SystemExit("--recipe needs --frames")
            write_recipe(a.recipe, rom, src, frames, a.name)
            print("\nwrote %s" % a.recipe)
    except (nes_gfx.NesGfxError, romart.RomArtError, item_icons.IconError) as e:
        raise SystemExit("refused: %s" % e)
    return 0


if __name__ == "__main__":
    sys.exit(main())
