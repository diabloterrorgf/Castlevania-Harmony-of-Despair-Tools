"""A mod maker's helper for rom-sprite's ds-sprite source: reads YOUR OWN Dawn of Sorrow (ACVE; Japan Rev 1 ACVJ),
Portrait of Ruin (ACBE; Japan Rev 0 or Rev 1 ACBJ) or Order of Ecclesia (YR9E; Japan YR9J, Korea YR9K) ROM and prints
what a recipe needs (docs/research/ROM_ART_RECIPES.md section
12): the ds-sprite source (sprite, pages, palettes, code), the resources block's files (paths and sha256) and the
sprite's animations, and can draw an animation's frames to a PNG so you can pick them. Nothing from the ROM is kept
or sent anywhere; the PNG is for you.

  python tools/ds_sprite_info.py ROM (.nds or a .zip holding one) --player soma
  python tools/ds_sprite_info.py ROM --player soma --anim 12 --png hippogryph.png
  python tools/ds_sprite_info.py ROM --sprite 0x0229EAD8 --palette 0x022B9B04 --gfx-list 0x02079EAC
  python tools/ds_sprite_info.py ROM --list-players

Addresses are RAM addresses (DSVEdit shows the same ones). A player's sprite, palette and page list come from the
game's player table (the RAM addresses DSVEdit's constants give: GFX list +0, sprite +4, palette +8); the page files
from each page's GFX wrapper through the game's asset list. The code a RAM address is in is found among the arm9 and
the overlays the game always keeps loaded.
"""
import argparse
import hashlib
import json
import os
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hodlib import dumps, resrecipes, romart  # noqa: E402

# Per release: the asset list (start, end, entry size), the overlays always loaded, the player table entries (in
# the table's order, one entry every `stride` bytes). The USA ones are DSVEdit's constants (Portrait of Ruin's
# Richter fixed: 0x0221E954, his entry at the table's stride, not DSVEdit's 0x0221E950), checked on all three USA ROMs
# 2026-12-04. The Japanese and Korean releases (the same so/, sc/, sc2/ and .sdat files; only the code moves) were
# found from the USA ones: each player's palette list's bytes in that release's code, the entry that points at it,
# the asset list by its first name (ROM_ART_RECIPES.md section 12). `revision`: the header's ROM version (0x1E), when
# a game code's releases differ (Portrait of Ruin Japan: Rev 0 and Rev 1); None takes any.
PLAYERS = {"ACV": ("soma", "julius", "yoko", "alucard"),
           "ACB": ("jonathan", "charlotte", "stella", "loretta", "richter", "maria", "old-axe-armor"),
           "YR9": ("shanoa", "arma-felix", "arma-chiroptera", "arma-machina", "albus")}
RELEASES = {   # game code -> [(revision, asset list, overlays, first player entry, stride)]
    "ACVE": [(None, (0x0208CC6C, 0x0209A0C3, 0x28), (0, 1, 2, 3, 4, 5), 0x0222E474, 0x58)],
    "ACVJ": [(1, (0x0208CC6C, 0x02099FD4, 0x28), (0, 1, 2, 3, 4, 5), 0x0222D524, 0x58)],
    "ACBE": [(None, (0x020CDAFC, 0x020DF15B, 0x20), (0, 5, 6, 7, 8), 0x0221E7F4, 0x58)],
    "ACBJ": [(0, (0x020CDB7C, 0x020DF19C, 0x20), (0, 5, 6, 7, 8), 0x0221E834, 0x58),
             (1, (0x020C237C, 0x020D399C, 0x20), (0, 5, 6, 7, 8), 0x02217F1C, 0x58)],
    "YR9E": [(None, (0x020D8CEC, 0x020ECA0B, 0x20), (22,), 0x020EED5C, 0x5C)],
    "YR9J": [(None, (0x020DA694, 0x020EE3B4, 0x20), (21,), 0x020D939C, 0x5C)],   # (its overlay 21 is the USA's 22)
    "YR9K": [(None, (0x020DA8D4, 0x020EE5F4, 0x20), (21,), 0x020D95DC, 0x5C)],
}
SUPPORTED = ("Dawn of Sorrow USA (ACVE) or Japan Rev 1 (ACVJ), Portrait of Ruin USA (ACBE) or Japan Rev 0 / Rev 1 "
             "(ACBJ), Order of Ecclesia USA (YR9E), Japan (YR9J) or Korea (YR9K)")


def game(code, revision):
    """The release's {"assets", "overlays", "players"}, or None when the code or its revision isn't one we know."""
    for rev, assets, overlays, first, stride in RELEASES.get(code, ()):
        if rev is None or rev == revision:
            return {"assets": assets, "overlays": overlays,
                    "players": {n: first + stride * k for k, n in enumerate(PLAYERS[code[:3]])}}
    return None


GAMES = {code: game(code, rows[0][0]) for code, rows in RELEASES.items()}   # (each code's first release)


class Rom:
    def __init__(self, path):
        self.dump = dumps.open_dump(path, "nds-rom")
        self.code = self.dump.game_code
        if self.code not in RELEASES:
            raise SystemExit("%s is %s, not one this helper reads: %s" % (path, self.code, SUPPORTED))
        self.files = resrecipes.RomFiles(self.dump)
        self.revision = self.files.read_file(romart.range_key(0, 512))[0x1E]
        self.game = game(self.code, self.revision)
        if self.game is None:
            raise SystemExit("%s is %s Rev %d, a revision this helper has no addresses for: %s" % (
                path, self.code, self.revision, SUPPORTED))
        self.mem = romart._DsMemory(["arm9"], self.files)
        for o in self.game["overlays"]:   # (one at a time: an overlay that shares RAM with one before it is left out)
            try:
                one = romart._DsMemory([o], self.files)
            except romart.RomArtError as e:
                print("(overlay %d left out: %s)" % (o, e))
                continue
            b, d, w = one.blocks[0]
            if all(b + len(d) <= b2 or b2 + len(d2) <= b for b2, d2, _ in self.mem.blocks):
                self.mem.blocks.append((b, d, w))
            else:
                print("(overlay %d left out: it shares RAM with one before it)" % o)
        a0, a1, n = self.game["assets"]
        self.assets, self.asset_list = {}, []
        for at in range(a0, a1, n):
            ent = self.mem.read(at, n)
            ptr = struct.unpack_from("<I", ent)[0]
            path = ent[6:].split(b"\0")[0].decode("latin-1").lstrip("/")
            self.asset_list.append(path)
            if ptr:
                self.assets[ptr] = path

    def u32(self, at):
        return self.mem.unpack("<I", at)[0]

    def where(self, at):
        """"arm9" or the overlay number the RAM address is in."""
        for b, d, what in self.mem.blocks:
            if b <= at < b + len(d):
                return "arm9" if what == "the arm9" else int(what.split()[-1])
        return None

    def pages(self, gfx_list):
        n, first = struct.unpack("<HI", self.mem.read(gfx_list + 2, 6))
        out = []
        for k in range(n):
            wrapper = self.u32(first + 4 * k)
            if wrapper not in self.assets:
                raise SystemExit("page %d's GFX wrapper 0x%08X is not a file in the asset list (its pixels are in "
                                 "the code: not read)" % (k, wrapper))
            out.append(self.assets[wrapper])
        return out


def source(rom, sprite, palette, pages):
    """The ds-sprite source and the code it needs."""
    src = {"format": "ds-sprite"}
    code = set()
    if isinstance(sprite, str):
        src["sprite"] = sprite
    elif sprite in rom.assets:
        src["sprite"] = rom.assets[sprite]
    else:
        w = rom.where(sprite)
        if w is None:
            raise SystemExit("the sprite 0x%08X is neither an asset nor in the arm9 or the always-loaded overlays"
                             % sprite)
        src["sprite"] = {"ram": "0x%08X" % sprite}
        code.add(w)
    src["pages"] = pages
    if palette:
        w = rom.where(palette)
        if w is None:
            raise SystemExit("the palette list 0x%08X is not in the arm9 or the always-loaded overlays" % palette)
        src["palettes"] = {"ram": "0x%08X" % palette}
        code.add(w)
    if code:
        src["code"] = sorted(code, key=lambda c: (c != "arm9", c if c != "arm9" else 0))
    return src


def write_recipe(path, rom, src, files, frames, palette, name):
    """A hodmod fragment: "resources" (your ROM's files by sha256) and "make" (one rom-sprite entry for a package),
    to merge into a hodmod (examples/rom_art/README.md)."""
    if not (1 <= len(name) <= 5 and all(c.isalnum() or c == "_" for c in name)):   # (c_<name>.col: the template's
        raise SystemExit("--name: 1 to 5 letters, digits or _")                     # palette name slot is 11 long)
    # (the accept entry pins the code the recipe reads, the arm9 or an overlay: the sprite and page files are the same
    # in every release, the code tells the release and revision apart)
    code = [f for f in files if f["get"].get("path", "").startswith(("ftc/arm9.bin", "ftc/overlay9_"))]
    first = code[0] if code else next(f for f in files if "path" in f["get"])
    frag = {
        "resources": {
            "sources": [{"id": "rom", "kind": "nds-rom", "label": romart.ROMS[rom.code]["name"] + " ROM",
                         "accept": [{"id": rom.code.lower(), "label": romart.ROMS[rom.code]["name"],
                                     "game_code": rom.code, "files": {first["get"]["path"]: first["sha256"]}}]}],
            "files": files, "make": []},
        "make": {"data/%s/p_%s.opd" % (name, name): {"kind": "rom-sprite", "params": {
            "rom": rom.code, "sources": {"src": src},
            "template": {"opd": "opd/skill/rbc/p_rbc08.opd", "csr": "opd/skill/rbc/f_rbc08.csr",
                         "col": "opd/skill/rbc/c_rbc08.col"},
            "sprites": [{"opd": "p_%s.opd" % name, "pages": "f_%s" % name, "col": "c_%s.col" % name,
                         "to": "package:data/%s/" % name, "pack": "rows",
                         "palettes": [{"src": "src", "index": palette}],
                         "frames": [{"src": "src", "frame": n, "trim": True} for n in frames]}]}}}}
    romart.parse(frag["make"]["data/%s/p_%s.opd" % (name, name)]["params"])   # (it parses, or this stops here)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(frag, f, indent=1)
        f.write("\n")


def png(path, frames, pal):
    """The frames side by side on one transparent strip, each frame's origin on a common baseline."""
    ims = [f for f in frames if f[2]]
    if not ims:
        raise SystemExit("no pixels in those frames")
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
                    rgba[o:o + 4] = bytes((pal[v][0] * 255 // 31, pal[v][1] * 255 // 31, pal[v][2] * 255 // 31, 255))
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
    ap.add_argument("--list-players", action="store_true")
    ap.add_argument("--player")
    ap.add_argument("--sprite", help="the sprite's RAM address (or an asset pointer: its so/ file)")
    ap.add_argument("--palette", help="the palette list's RAM address")
    ap.add_argument("--gfx-list", help="the GFX list's RAM address (u16 ?, u16 pages, u32 wrappers)")
    ap.add_argument("--anim", type=int, help="list this animation's steps")
    ap.add_argument("--png", help="draw --anim's frames (or --frames) to this PNG")
    ap.add_argument("--frames", help="frame numbers for --png, comma separated")
    ap.add_argument("--palette-index", type=int, help="the palette for --png (default: the first part's own)")
    ap.add_argument("--recipe", help="write a hodmod fragment here: the resources block for your ROM and a "
                    "rom-sprite make entry with --anim's frames (or --frames)")
    ap.add_argument("--name", default="dsart", help="the made sprite's name, up to 5 characters (p_<name>.opd, "
                    "f_<name>, c_<name>.col)")
    a = ap.parse_args(argv)
    rom = Rom(a.rom)
    print("%s (%s)" % (romart.ROMS[rom.code]["name"], rom.code))
    if a.list_players:
        for name, at in rom.game["players"].items():
            print("  %-16s entry 0x%08X" % (name, at))
        return 0
    if a.player:
        if a.player.lower() not in rom.game["players"]:
            raise SystemExit("players: %s" % ", ".join(rom.game["players"]))
        entry = rom.game["players"][a.player.lower()]
        gfx_list, sprite, palette = rom.u32(entry), rom.u32(entry + 4), rom.u32(entry + 8)
        print("player %s: entry 0x%08X (in %s): GFX list 0x%08X, sprite 0x%08X, palette 0x%08X" % (
            a.player, entry, rom.where(entry), gfx_list, sprite, palette))
        if sprite not in rom.assets and rom.where(sprite) is None:
            if rom.code.startswith("ACV"):   # (no asset index in Dawn of Sorrow's table: +0x10 is a file name's pointer)
                name = rom.u32(entry + 0x10)
                text = rom.mem.read(name, 64).split(bytes(1))[0].decode("latin-1") if rom.where(name) else ""
                raise SystemExit("the sprite 0x%08X is a buffer filled while the game runs; the entry's file name "
                                 "field says %r: name the sprite with --sprite (an so/ file's asset pointer or a RAM "
                                 "address)" % (sprite, text))
            idx = struct.unpack("<H", rom.mem.read(entry + 0x12, 2))[0]   # (Portrait of Ruin, Order of Ecclesia)
            sprite = rom.asset_list[idx]
            print("  (the sprite pointer is a buffer filled while the game runs: its file is asset %d, %s)" % (
                idx, rom.asset_list[idx]))
    else:
        if not (a.sprite and a.gfx_list):
            raise SystemExit("name --player, or --sprite and --gfx-list (and --palette)")
        sprite, gfx_list = int(a.sprite, 16), int(a.gfx_list, 16)
        palette = int(a.palette, 16) if a.palette else 0
    pages = rom.pages(gfx_list)
    src = source(rom, sprite, palette, pages)
    spec = romart._ds_source(src, "source", 0x7FFFFFFF)
    reader = romart._DsSprite(spec, rom.files)
    print("frames %d, animations %d" % (reader.nframes, reader.nanims))
    print("\nthe rom-sprite source (\"rom\": \"%s\"):" % rom.code)
    print(json.dumps({"src": src}, indent=1))
    print("\nthe resources block's files (from your ROM; \"from\" is your source's id):")
    files = [{"name": "raw/rom/" + k.replace("@", "range_").replace(":", "_"), "from": "rom",
              "get": ({"offset": romart._range_of(k)[0], "size": romart._range_of(k)[1]} if k.startswith("@") else
                      {"path": k}),
              "sha256": hashlib.sha256(rom.files.read_file(k)).hexdigest()} for k in romart._ds_inputs(spec)]
    print(json.dumps(files, indent=1))
    if a.anim is not None and not 0 <= a.anim < reader.nanims:
        raise SystemExit("--anim: the sprite has animations 0 to %d" % (reader.nanims - 1))
    if a.recipe and not palette:
        raise SystemExit("--recipe needs the palette list (--palette)")
    if a.anim is not None:
        count = reader.src.unpack("<I", reader.anims_at + 8 * a.anim)[0] if a.anim < reader.nanims else 0
        steps = [(reader.anim_frame(a.anim, k),
                  reader.src.unpack("<H", reader.steps_at + reader.src.unpack("<II", reader.anims_at + 8 * a.anim)[1]
                                    + 8 * k + 2)[0]) for k in range(count)]
        print("\nanimation %d: %s" % (a.anim, ", ".join("frame %d for %d ticks" % s for s in steps)))
    if a.png or a.recipe:
        if a.frames:
            nums = [int(x, 0) for x in a.frames.split(",")]
        elif a.anim is not None:
            nums = [reader.anim_frame(a.anim, k) for k in range(count)]
        else:
            raise SystemExit("--png needs --anim or --frames")
        if not nums:
            raise SystemExit("no frames: that animation has no steps")
        if a.palette_index is not None:
            pi = a.palette_index
        else:
            n0 = nums[0]
            _, _, cnt, _, off = reader.src.unpack("<HBBII", reader.frames_at + 12 * n0)
            pi = reader.src.unpack("<hhHHHHBBBB", reader.parts_at + off)[8] if cnt else 0
        if a.recipe:
            write_recipe(a.recipe, rom, src, files, nums, pi, a.name)
            print("\nwrote %s" % a.recipe)
    if a.png:
        png(a.png, [reader.image(n) for n in nums], reader.palette(pi) if "palettes" in spec else
            [(v * 2, v * 2, v * 2) for v in range(16)])
        print("\nwrote %s (frames %s, palette %d: the sprite's palettes entry {\"src\": ..., \"index\": %d})" % (
            a.png, ",".join(map(str, nums)), pi, pi))
    return 0


if __name__ == "__main__":
    sys.exit(main())
