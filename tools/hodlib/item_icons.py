"""Item icons: the game's icon sheets, Symphony of the Night's item icons (the generic resource recipe kind rom-icon:
parse, rom_spec, outputs, run below) and its familiar-card icon (the old kind sotn-card-icon, rom-icon with
hodlib/rom_art/sotn_card_icon.json), hodlib/resrecipes.py.

Ported from Dana's (GitHub: DanaCrysalis) CVHDmods tools mods/familiars/tools/alucard_familiars.py (the SotN card
icon) and mods/nathan/tools/nathan_card_icons.py (the sheet layout), used with permission.

HoD draws an item's menu icon and its pickup from one 16x16 cell of an icon sheet: four sheets, 256 px wide, 16 cells
a row, uncompressed 16-bit big-endian A1R5G5B5 after a 128-byte DDS header (data/gimmick/icon/icon00_item, _sub,
_armor, _weapon.dds). Souls, and so the familiar cards, draw from the sub sheet; a soul row's icon word is its cell.
The game takes all four sheets from the highest-numbered DLC package that ships data/item/icon/icon<NN>_*.dds
(82595678); no official package does, so the base sheets are the ones in use and a mod's icon goes into a free cell
of the base sub sheet (one sheet for every mod: each adds only its own cell, and finds it already there when run on
another mod's version). A package of a level or another tool that ships its own sheets would hide these cells.

SotN's familiar card: its seven card relics (Bat ... Nosedevil Card, relics 18-24 of DRA.BIN's relic table at +0x8720,
16-byte rows, icon and palette words at +8) share icon 265 / palette 272 of its 16x16 4-bit item icons (DRA.BIN
+0x25324, 128 bytes each; palettes +0x388D4, 16 PS1 colours of 15 bits each, colour 0 transparent).
"""
import struct

from . import dumps as _dumps

CELL, COLUMNS = 16, 16
HEADER = 128
SUB_SHEET = "data/gimmick/icon/icon00_sub.dds"
CARD_CELL = 81   # (Dana's: row 5, free in the base sub sheet; Nathan's CotM cards took 80 in Dana's build)
SOTN_RELICS, SOTN_RELIC_SIZE, SOTN_BAT_CARD = 0x8720, 16, 18
SOTN_ICONS, SOTN_PALETTES = 0x25324, 0x388D4


class IconError(ValueError):
    """A sheet or a disc file that is not laid out as expected, or a cell that is taken."""


def sheet_size(data):
    """(width, height) of an icon sheet; IconError unless it is one."""
    if len(data) < HEADER or data[:4] != b"DDS ":
        raise IconError("not a DDS icon sheet")
    height, width = struct.unpack_from("<II", data, 12)
    bits, masks = struct.unpack_from("<I", data, 88)[0], struct.unpack_from("<4I", data, 92)
    if bits != 16 or masks != (0x7C00, 0x3E0, 0x1F, 0x8000):
        raise IconError("not an A1R5G5B5 icon sheet (%d bits, masks %s)" % (bits, ", ".join("%X" % m for m in masks)))
    if width != CELL * COLUMNS or not height or height % CELL or len(data) != HEADER + width * height * 2:
        raise IconError("not a %d px wide 16-bit icon sheet (%dx%d, %d bytes)" % (CELL * COLUMNS, width, height, len(data)))
    return width, height


def _cell_origin(width, height, cell):
    if not 0 <= cell < (height // CELL) * COLUMNS:
        raise IconError("cell %d is outside the sheet (%d cells)" % (cell, (height // CELL) * COLUMNS))
    return cell % COLUMNS * CELL, cell // COLUMNS * CELL


def cell_pixels(data, cell):
    """The cell's 256 16-bit pixels (row by row)."""
    width, height = sheet_size(data)
    x0, y0 = _cell_origin(width, height, cell)
    return [struct.unpack_from(">H", data, HEADER + ((y0 + y) * width + x0 + x) * 2)[0]
            for y in range(CELL) for x in range(CELL)]


def cell_is_empty(data, cell):
    """No opaque pixel (alpha bit 0x8000) in the cell."""
    return not any(px & 0x8000 for px in cell_pixels(data, cell))


def icon_pixels(icon):
    """A 16x16 icon ([[(r, g, b, a)] x 16] x 16, a 0 or 255) as the sheet's 256 A1R5G5B5 pixels."""
    out = []
    for row in icon:
        for r, g, b, a in row:
            out.append((0x8000 | (r >> 3) << 10 | (g >> 3) << 5 | (b >> 3)) if a else 0)
    return out


# An icon with an id (rom-icon's "id", item-icon-art's "id", "id2" ...) may move: when its cell holds another drawing
# (the game's or another mod's), it goes into the next free cell after it on that sheet (cells this recipe names for
# its other icons skipped), and the mod's rows that name it as {"icon": id} (hodmod: table-edit params, item_slots
# "set") take the cell it got. Without an id a taken cell is refused, as before. Where each icon with an id went is
# the run's "<sheet>.cells.json" output ({id: cell}), which hodmod reads (output kind "cells", never a game file).
ICON_ID_RE = r"[a-z0-9][a-z0-9_-]{0,39}"
MAX_MOD_ICONS = 64   # (icons with an id per mod: spec v0.21 G)


def cells_name(sheet):
    """The run output that says where a recipe's icons with an id went."""
    return "icon00_%s.cells.json" % sheet


def check_id(v, what):
    import re
    if not isinstance(v, str) or not re.fullmatch(ICON_ID_RE, v):
        raise IconError("%s: an icon id is 1-40 lower-case letters, digits, - and _ (starting with a letter or digit)"
                        % what)
    return v


def place_icons(data, entries, sheet="sub"):
    """(sheet, {id: cell}): each (cell, icon, id or None) put in its cell in order (put_icon); one with an id whose
    cell is taken goes into the next free cell after it, skipping the cells the entries name. IconError when a cell
    without an id is taken, or no cell after it is free."""
    width, height = sheet_size(data)
    last = (height // CELL) * COLUMNS - 1
    named = {c for c, _i, _id in entries}
    got, used = {}, set()
    for cell, icon, iid in entries:
        px = icon if isinstance(icon, list) and len(icon) == CELL * CELL and isinstance(icon[0], int) else \
            icon_pixels(icon)
        if iid is None or cell_pixels(data, cell) == px or cell_is_empty(data, cell):
            data = put_icon(data, cell, px, sheet)
            at = cell
        else:
            at = next((c for c in range(cell + 1, last + 1) if c not in named and c not in used and
                       cell_is_empty(data, c)), None)
            if at is None:
                raise IconError("icon %s: cell %d of the %s sheet is taken and no cell after it is free" % (
                    iid, cell, sheet))
            data = put_icon(data, at, px, sheet)
        used.add(at)
        if iid is not None:
            got[iid] = at
    return data, got


def put_icon(data, cell, icon, sheet="sub"):
    """The sheet with `icon` (icon_pixels form or rows of RGBA) in `cell`; the same bytes when the cell already holds
    exactly it; IconError when the cell holds something else."""
    px = icon if isinstance(icon, list) and len(icon) == CELL * CELL and isinstance(icon[0], int) else icon_pixels(icon)
    have = cell_pixels(data, cell)
    if have == px:
        return bytes(data)
    if any(p & 0x8000 for p in have):
        raise IconError("icon cell %d of the %s sheet is taken (by the game or another mod)" % (cell, sheet))
    width, height = sheet_size(data)
    x0, y0 = _cell_origin(width, height, cell)
    out = bytearray(data)
    for y in range(CELL):
        for x in range(CELL):
            struct.pack_into(">H", out, HEADER + ((y0 + y) * width + x0 + x) * 2, px[y * CELL + x])
    return bytes(out)


# A mod's own 16x16 drawing in a free cell of one of the four sheets (resource recipe item-icon-art). Which sheet an
# item draws from goes by its kind: consumables use the item sheet, and a consumable row's icon word (game record +48,
# u16) is its cell (sub_823C9448 reads useset +48; the base rows hold their own index, 0-61); the base item sheet
# fills cells 0-75 (checked 2026-11-30 on the dev game files; to confirm in game with Jump Boots).
SHEETS = ("item", "sub", "armor", "weapon")
# The base sheets' cells (16 a row; the game's data/gimmick/icon/icon00_<sheet>.dds, 256 px wide: item and sub 128 px
# high, armor 384, weapon 256). The base armor sheet draws in cells 0-251 and the weapon sheet in 0-139 (checked
# 2026-12-06 with cell_is_empty on the older install), so the game draws cells past 127 (spec v0.54).
SHEET_CELLS = {"item": 128, "sub": 128, "armor": 384, "weapon": 256}
SHEET_CELLS_TEXT = "item and sub 0-127, weapon 0-255, armor 0-383"


def sheet_path(sheet):
    """The game path of a base icon sheet ("item", "sub", "armor" or "weapon")."""
    if sheet not in SHEETS:
        raise IconError("an icon sheet is one of %s" % ", ".join(SHEETS))
    return "data/gimmick/icon/icon00_%s.dds" % sheet


def png_icon(png):
    """A 16x16 PNG drawing as 16 rows of 16 (r, g, b, a) pixels, alpha 0 or 255 (the sheets have one alpha bit: a pixel
    half or more opaque is drawn). IconError for another size or a file Pillow can't read."""
    import io
    try:
        from PIL import Image
    except ImportError:
        raise IconError("an icon drawing needs Pillow to read it") from None
    try:
        img = Image.open(io.BytesIO(png))
        img.load()
        img = img.convert("RGBA")
    except Exception as e:  # noqa: BLE001  (Pillow raises many kinds for a damaged file)
        raise IconError("the icon drawing is not a PNG Pillow can read (%s)" % e) from None
    if img.size != (CELL, CELL):
        raise IconError("the icon drawing is %dx%d, not %dx%d" % (img.size[0], img.size[1], CELL, CELL))
    rows = [[(lambda r, g, b, a: (r, g, b, 255) if a >= 128 else (0, 0, 0, 0))(*img.getpixel((x, y)))
             for x in range(CELL)] for y in range(CELL)]
    if not any(a for row in rows for *_c, a in row):
        raise IconError("the icon drawing is empty")
    return rows


def with_drawing(sheet_bytes, cell, png, sheet="item"):
    """The sheet with a mod's PNG drawing in `cell` (the same bytes when it is there already)."""
    return put_icon(sheet_bytes, cell, png_icon(png), sheet)


def sotn_card_icon(dra):
    """SotN's familiar-card icon from its DRA.BIN: 16 rows of 16 (r, g, b, a) pixels."""
    if len(dra) < SOTN_PALETTES + 512 * 32:
        raise IconError("DRA.BIN is too short")
    icons = {struct.unpack_from("<HH", dra, SOTN_RELICS + (SOTN_BAT_CARD + i) * SOTN_RELIC_SIZE + 8) for i in range(5)}
    if len(icons) != 1:
        raise IconError("DRA.BIN's card relics do not share one icon (%s): not the USA disc" % sorted(icons))
    icon, palette = icons.pop()   # (265, 272 on the USA disc)
    return sotn_icon(dra, icon, palette)


def sotn_relic_icon(dra, relic):
    """(icon, palette) numbers of SotN relic `relic` (its row of DRA.BIN's relic table: the words at +8)."""
    at = SOTN_RELICS + relic * SOTN_RELIC_SIZE
    if not 0 <= relic < SOTN_MAX_RELICS or at + 12 > len(dra):
        raise IconError("relic %d is outside DRA.BIN's relic table" % relic)
    return struct.unpack_from("<HH", dra, at + 8)


def sotn_icon(dra, icon, palette):
    """SotN's 16x16 4-bit item icon `icon` drawn in its palette `palette` (DRA.BIN's icon and palette tables): 16 rows
    of 16 (r, g, b, a) pixels; IconError for an icon or palette outside the file, or an empty icon."""
    if not (0 <= icon < SOTN_MAX_ICONS and 0 <= palette < SOTN_MAX_PALETTES) or \
            SOTN_ICONS + icon * 128 + 128 > len(dra) or SOTN_PALETTES + palette * 32 + 32 > len(dra):
        raise IconError("DRA.BIN's icon %d / palette %d is outside the file" % (icon, palette))
    pixels = dra[SOTN_ICONS + icon * 128:SOTN_ICONS + icon * 128 + 128]
    colours = struct.unpack_from("<16H", dra, SOTN_PALETTES + palette * 32)
    rows = []
    for y in range(CELL):
        row = []
        for x in range(CELL):
            i = y * CELL + x
            c = colours[pixels[i // 2] >> 4 * (i % 2) & 15]
            row.append((0, 0, 0, 0) if c == 0 else
                       ((c & 31) * 255 // 31, (c >> 5 & 31) * 255 // 31, (c >> 10 & 31) * 255 // 31, 255))
        rows.append(row)
    if not any(a for row in rows for *_c, a in row):
        raise IconError("DRA.BIN's icon %d is empty" % icon)
    return rows


def with_card_icon(sheet, dra, cell=CARD_CELL):
    """The sub sheet with SotN's card icon in `cell` (the same bytes when it is there already)."""
    return put_icon(sheet, cell, sotn_card_icon(dra))


# ------------------------------------------------------------------------------------------------ rom-icon
# The generic ROM icon kind (resource recipe "rom-icon", docs/research/ROM_ART_RECIPES.md 9): icons drawn from the
# player's own disc, ROM or disk image into free cells of one base icon sheet, as a mod's data says. No mod's icon is
# named here: the Familiars' card icon is data too (hodlib/rom_art/sotn_card_icon.json, run by the old kind
# sotn-card-icon).
#   {"rom": <a ROM_ICON_ROMS key>, "sheet": "item" | "sub" | "armor" | "weapon", "icons": [{"cell": item and sub 0-127, weapon 0-255, armor 0-383, ...}, ...]}
# Each icon's other keys go by the rom:
#   SLUS_00067 (SotN USA disc, DRA.BIN): {relic} (the icon and palette SotN draws that relic with: its relic-table
#       row) or {icon, palette} (any of its 16x16 item icons).
#   AAME (Circle of the Moon USA ROM): {parts, tiles, tiles_size, palette} and optionally tile_base, lz77: one OAM
#       frame (cotm_gfx's part records from `parts` up to the first that ends a frame, at most MAX_COTM_PARTS) drawn
#       from 4-bit tiles at `tiles` (BIOS LZ77 when lz77; tile_base: the VRAM tile the game loads them at) in the
#       16-colour palette at `palette` (ROM offsets, numbers or "0x..." strings). At most 16x16, centred in the cell.
#       Nathan's card: parts 0x454140, tiles 0x4548A4 (0x1BC0 bytes, tile_base 768), palette 0x453EC0. The European
#       ROM (AAMP) runs these recipes too where it keeps the USA offsets (hodlib/gba_art.RELEASES).
#   ACHE, ACHJ (Harmony of Dissonance USA (and Europe), Japan), A2CE, A2CP, A2CJ (Aria of Sorrow USA, Europe,
#       Japan): {pages, palettes, icon, palette}: item icon `icon` (16x16, 64 to a page, 8 to a row, as the game's item
#       tables count them less one) of the graphics pages at the offsets `pages` (1-8, gba_art.Page), in palette
#       `palette` of the palette list at `palettes` (gba_art.palette; Aria's items name it plus 4). Offsets per release:
#       docs/research/ROM_ART_RECIPES.md 13.
#   PC98-RUSTY (Rusty's PC-98 hard-disk image): {tbl, rgb, frame} and optionally dat (the .TBL's name with .DAT),
#       crop [x0, x1] (the columns kept, the whole height) and size [w, h] (nearest-neighbour to it, at most 16x16):
#       frame `frame` of a .TBL/.DAT sheet (hodlib/pc98.py) in the .RGB's colours, centred in the cell. Rusty's
#       sub-weapon pickups: PAGE2.TBL frames 6-9 in BG1.RGB, crop [6, 26], size [16, 15].
#   RKS-STEAM, RKSF-STEAM (an installed Rosenkreuzstilette or Freudenstachel, Steam: a DxLib game's folder): {file,
#       rect} and optionally size: the pixels rect [x, y, w, h] of the .bmp `file` (a path into the game's archives,
#       hodlib/dxlib.py), black transparent, nearest-neighbour to size [w, h] (at most 16x16; without size the rect
#       is at most 16x16), centred in the cell. Spiritia's head: data/graphic/system.dat/item_1up.bmp rect
#       [2, 27, 53, 37], size [16, 11]; Freudenstachel's Schnee Kristall: data/graphic/weapon.dat/schnee_kristal.bmp
#       rect [0, 0, 32, 32], size [16, 16].
#   CSPLUS-STEAM, LAMULANA-STEAM (an installed Cave Story+ or La-Mulana, Steam: a png-game folder): {file, rect} and
#       optionally size: the pixels rect [x, y, w, h] of the .png `file` (a path in the game's folder,
#       hodlib/cavestory_lamulana.py), alpha below 128 transparent, nearest-neighbour to size [w, h] (at most 16x16;
#       without size the rect is at most 16x16), centred in the cell. Cave Story+'s Polar Star: the 1x weapon icons
#       data/Graphic/Classic/data/ArmsImage.0.png rect [32, 0, 16, 16]; La-Mulana's Leather Whip:
#       data/graphics/00/00item.png rect [362, 86, 28, 28], size [16, 16].
#   COTM-STEAM, COTM2-STEAM, GGDP-STEAM, GGSD-STEAM (an installed Bloodstained: Curse of the Moon or Curse of the
#       Moon 2, Grim Guardians: Demon Purge or Gal Guardians: Servants of the Dark, Steam: an Inti Creates game's
#       folder; Gal Guardians' names are the game's logical ones, "CgAssets/OBJ/Eff/ItemCmm/ItemCmm.osb"): {file,
#       frame} and optionally crop [x, y, w, h] (of the drawn frame, from its top left)
#       and size [w, h]: frame `frame` of the sprite bank `file` (the game's name for it, hodlib/inti.py) drawn,
#       cropped, nearest-neighbour to size (at most 16x16; without size the frame or crop is at most 16x16), centred
#       in the cell (ROM_ART_RECIPES.md 17).
#   LUNANIGHTS-STEAM, GESTALT-STEAM, LAMULANA2-STEAM (an installed Touhou Luna Nights, Gestalt: Steam & Cinder or
#       La-Mulana 2, Steam: a GameMaker or Unity game's folder, hodlib/pcgames.py): {file} and optionally frame (0),
#       rect [x, y, w, h] (in the frame; absent: all of it) and size: frame `frame` of the frames the path `file`
#       gives (data.win/sprites/<name>, <file>.assets/sprites/<prefix>[/<set>], <file>.assets/textures/<name>),
#       alpha under 128 transparent,
#       nearest-neighbour to size [w, h] (at most 16x16; without size the picture is at most 16x16), centred.
#       Sakuya's pocket watch: data.win/sprites/item_time_up, size [14, 16]; a Gestalt sword:
#       Gestalt_Data/sharedassets0.assets/textures/iconset_16x16_gear_weapons rect [0, 0, 16, 16]; La-Mulana 2's
#       Leather Whip: LaMulana2_Data/resources.assets/textures/icons_itemmenu rect [1, 1, 32, 32] size [16, 16].
#   NES-CV1-USA, NES-CV2-USA, NES-CV3-USA (the USA Castlevania NES ROMs, hodlib/dumps.NES_GAMES): {frame} and the keys
#       of rom-sprite's nes-sprite source (hodlib/nes_gfx.parse_source: chr, palettes, table + cpu + layout or inline
#       frames, sprites, base, master): that metasprite frame in its sprite palettes, at most 16x16, centred. CV1's
#       dagger pickup: frame 80 of the table at 0xFBE (docs/research/ROM_ART_RECIPES.md section 14).
#   OOS-J2ME (Castlevania: Order of Shadows's .jar, or a .zip holding it: hodlib/j2me.py): {file} and one of frame (the
#       picture's frame as the game cuts it: metainfo.bin's frame width) or rect [x, y, w, h], and optionally size:
#       the picture (a resource number, "40"), palette transparency kept, nearest-neighbour to size [w, h] (at most
#       16x16; without size at most 16x16), centred. The items are resource 40, 8x8 frames: frame 0 the Hamburger
#       (ROM_ART_RECIPES.md section 22).
#   ACVE, ACVJ (Dawn of Sorrow USA, Japan Rev 1), ACBE, ACBJ (Portrait of Ruin USA, Japan), YR9E, YR9J, YR9K (Order of
#       Ecclesia USA, Japan, Korea): {pages, palettes, code, icon, palette}: item icon `icon` (16x16, 64 to a page, 8 to
#       a row; an item table's icon word holds it, DS_ITEM_ICONS) of the item pages `pages` (ROM files, sc/f_item*.dat,
#       in order) in palette `palette` of the palette list at RAM address `palettes`, in the code block `code` ("arm9"
#       or an overlay number). Each release's: DS_ITEM_ICONS (ds_item_icons); ROM_ART_RECIPES.md section 9.4.
# Each icon goes into its cell as put_icon does (the same sheet when it is there already; a taken cell is refused).
ROM_ICON_ROMS = {"SLUS_00067": {"source": "ps1-disc", "name": "Castlevania: Symphony of the Night (USA)",
                                "capability": "sotn-convert"},
                 "AAME": {"source": "gba-rom", "name": "Castlevania: Circle of the Moon (USA)",
                          "capability": "cotm-convert"},
                 "ACHE": {"source": "gba-rom", "name": "Castlevania: Harmony of Dissonance (USA)",
                          "capability": "hodis-convert"},
                 "ACHJ": {"source": "gba-rom", "name": "Castlevania: Byakuya no Concerto (Japan)",
                          "capability": "hodis-convert"},
                 "A2CE": {"source": "gba-rom", "name": "Castlevania: Aria of Sorrow (USA)", "capability": "aos-convert"},
                 "A2CP": {"source": "gba-rom", "name": "Castlevania: Aria of Sorrow (Europe)",
                          "capability": "aos-convert"},
                 "A2CJ": {"source": "gba-rom", "name": "Castlevania: Akatsuki no Minuet (Japan)",
                          "capability": "aos-convert"},
                 # (the Double Packs: a code per game on the cart, gba_art.RELEASES; the whole 16 MB ROM)
                 "BXKE-ACH": {"source": "gba-rom", "name": "Castlevania Double Pack (USA): Harmony of Dissonance",
                              "capability": "hodis-convert"},
                 "BXKE-A2C": {"source": "gba-rom", "name": "Castlevania Double Pack (USA): Aria of Sorrow",
                              "capability": "aos-convert"},
                 "BXKP-ACH": {"source": "gba-rom", "name": "Castlevania Double Pack (Europe): Harmony of Dissonance",
                              "capability": "hodis-convert"},
                 "BXKP-A2C": {"source": "gba-rom", "name": "Castlevania Double Pack (Europe): Aria of Sorrow",
                              "capability": "aos-convert"},
                 # (a PC-98 hard disk has no game code: the name a pc98-hdi source's accept entries give Rusty, as
                 # rom-sprite's; the release is told by its files' sha256)
                 "PC98-RUSTY": {"source": "pc98-hdi", "name": "Rusty (PC-98, C-Lab)", "capability": "pc98-convert"},
                 # (a DxLib game's folder has no game code either: romart's names for the games, the release told by
                 # its files' sha256)
                 "RKS-STEAM": {"source": "dxlib-game", "name": "Rosenkreuzstilette (Steam)", "capability": "rks-convert"},
                 "RKSF-STEAM": {"source": "dxlib-game", "name": "Rosenkreuzstilette Freudenstachel (Steam)",
                                "capability": "rks-convert"},
                 # (PC games whose art is .png pages, a png-game folder: no game code either)
                 "CSPLUS-STEAM": {"source": "png-game", "name": "Cave Story+ (Steam)", "capability": "csplus-convert"},
                 "LAMULANA-STEAM": {"source": "png-game", "name": "La-Mulana (Steam)",
                                    "capability": "lamulana-convert"},
                 # (an Inti Creates game's folder: romart's names, the release told by its program's sha256)
                 "COTM-STEAM": {"source": "inti-game", "name": "Bloodstained: Curse of the Moon (Steam)",
                                "capability": "inti-convert"},
                 "COTM2-STEAM": {"source": "inti-game", "name": "Bloodstained: Curse of the Moon 2 (Steam)",
                                 "capability": "inti-convert"},
                 "GGDP-STEAM": {"source": "inti-game", "name": "Grim Guardians: Demon Purge (Steam)",
                                "capability": "inti-convert"},
                 "GGSD-STEAM": {"source": "inti-game", "name": "Gal Guardians: Servants of the Dark (Steam)",
                                "capability": "inti-convert"},
                 # (GameMaker and Unity games' folders: romart's names, the release told by its files' sha256)
                 "LUNANIGHTS-STEAM": {"source": "pc-game", "name": "Touhou Luna Nights (Steam)",
                                      "capability": "pcgame-convert"},
                 "GESTALT-STEAM": {"source": "pc-game", "name": "Gestalt: Steam & Cinder (Steam)",
                                   "capability": "pcgame-convert"},
                 "LAMULANA2-STEAM": {"source": "pc-game", "name": "La-Mulana 2 (Steam)",
                                     "capability": "pcgame-convert"},
                 # (a J2ME phone game's .jar: its resources by number, hodlib/j2me.py)
                 "OOS-J2ME": {"source": "j2me-jar", "name": "Castlevania: Order of Shadows (J2ME)",
                              "capability": "oos-convert"},
                 # (the DS games: romart.ROMS's names and capabilities; the item pages and the palette list a recipe
                 # names, DS_ITEM_ICONS for each release's)
                 "ACVE": {"source": "nds-rom", "name": "Castlevania: Dawn of Sorrow (USA)",
                          "capability": "dos-convert"},
                 "ACVJ": {"source": "nds-rom", "name": "Akumajou Dracula: Sougetsu no Juujika (Japan)",
                          "capability": "dos-convert"},
                 "ACBE": {"source": "nds-rom", "name": "Castlevania: Portrait of Ruin (USA)",
                          "capability": "por-convert"},
                 "ACBJ": {"source": "nds-rom", "name": "Akumajou Dracula: Gallery of Labyrinth (Japan)",
                          "capability": "por-convert"},
                 "YR9E": {"source": "nds-rom", "name": "Castlevania: Order of Ecclesia (USA)",
                          "capability": "ooe-convert"},
                 "YR9J": {"source": "nds-rom", "name": "Akumajou Dracula: Ubawareta Kokuin (Japan)",
                          "capability": "ooe-convert"},
                 "YR9K": {"source": "nds-rom", "name": "Castlevania: Order of Ecclesia (Korea)",
                          "capability": "ooe-convert"}}
# (the NES games: an iNES file has no game code, these are the names hodlib/dumps gives them by their body's SHA-1;
# the ROM's body is read whole, one range, as rom-sprite reads it)
for _g in _dumps.NES_GAMES.values():
    ROM_ICON_ROMS[_g["code"]] = {"source": "nes-rom", "name": _g["name"], "capability": _g["capability"],
                                 "size": _g["size"]}
del _g
SOTN_MAX_RELICS, SOTN_MAX_ICONS, SOTN_MAX_PALETTES = 30, 619, 512   # (the tables' sizes in DRA.BIN, USA)
MAX_ROM_ICONS = 8
MAX_COTM_PARTS = 16
COTM_ROM_SIZE = 8 << 20   # (cotm_gfx.ROM_SIZE: the one range every AAME recipe reads)
MAX_PC98_FRAME = 4095
PC98_NAME = r"[A-Za-z0-9_.\-]{1,64}(/[A-Za-z0-9_.\-]{1,64}){0,7}\Z"   # (romart.PC98_PATH_RE: a file on the disk)
# The DS games' item icons (ROM_ART_RECIPES.md section 9.4, found on the player's own ROMs 2026-12-06): pages of
# 128x128 4-bit pixels in 8x8 tiles, 16 tiles a row (low nibble first), 64 icons of 16x16 a page (8 a row); the
# palette list the game draws them in is in its code (u8 0, u8 ?, u8 rows, u8 0, then rows of 16 BGR555 colours;
# colour 0 transparent). An item table's icon word: Dawn of Sorrow icon | palette << 8, Portrait of Ruin and Order of
# Ecclesia icon | palette << 11 (icon counted over the pages in order).
DS_PAGE_BYTES, DS_ICONS_A_PAGE, MAX_DS_PAGES = 0x2000, 64, 8
DS_RAM = (0x02000000, 0x023FFFFF)
_DOS_PAGES = ["sc/f_item%d.dat" % i for i in range(3)]
_DS_PAGES = ["sc/f_item%02d.dat" % i for i in range(6)]
# code -> [(header revision (byte 0x1E) or None for any, pages, palette list RAM address, the code holding it)]; the
# pages are the USA files byte for byte in every release, the list's bytes too (only its address moves)
DS_ITEM_ICONS = {"ACVE": [(None, _DOS_PAGES, 0x022C4684, 4)],
                 "ACVJ": [(1, _DOS_PAGES, 0x022C3724, 4)],
                 "ACBE": [(None, _DS_PAGES, 0x022C2B14, 7)],
                 "ACBJ": [(0, _DS_PAGES, 0x022C23B4, 7), (1, _DS_PAGES, 0x022B58D0, 7)],
                 "YR9E": [(None, _DS_PAGES, 0x020D177C, "arm9")],
                 "YR9J": [(None, _DS_PAGES, 0x020D17EC, "arm9")],
                 "YR9K": [(None, _DS_PAGES, 0x020D1A20, "arm9")]}


def ds_item_icons(code, revision):
    """{pages, palettes, code} of a DS release's item icons (DS_ITEM_ICONS), or None for a release without them."""
    for rev, pages, pal, blk in DS_ITEM_ICONS.get(code, ()):
        if rev is None or rev == revision:
            return {"pages": list(pages), "palettes": "0x%08X" % pal, "code": blk}
    return None


def _whole(v, lo, hi):
    return isinstance(v, int) and not isinstance(v, bool) and lo <= v <= hi


def _offset(v, what, limit):
    """A ROM offset: a whole number or a hex string "0x..." (as rom-sprite's)."""
    import re
    if isinstance(v, str) and re.fullmatch(r"0x[0-9A-Fa-f]{1,8}", v):
        v = int(v, 16)
    if not _whole(v, 0, limit):
        raise IconError("%s: an offset in the ROM (0 to 0x%X, a number or \"0x...\")" % (what, limit))
    return v


def _pc98_path(v, what):
    import re
    if not isinstance(v, str) or not re.fullmatch(PC98_NAME, v) or any(x in ("", ".", "..") for x in v.split("/")):
        raise IconError("%s: a file on the disk (letters, digits, _ . -; folders with /)" % what)
    return v


def _pair(v, lo, hi, what, rule):
    if not (isinstance(v, list) and len(v) == 2 and all(_whole(x, lo, hi) for x in v)):
        raise IconError("%s: %s" % (what, rule))
    return list(v)


def _icon_sotn(ic, what):
    if set(ic) not in ({"cell", "relic"}, {"cell", "icon", "palette"}):
        raise IconError("%s: {cell, relic} or {cell, icon, palette}" % what)
    if "relic" in ic:
        if not _whole(ic["relic"], 0, SOTN_MAX_RELICS - 1):
            raise IconError("%s: relic 0 to %d" % (what, SOTN_MAX_RELICS - 1))
        return {"cell": ic["cell"], "relic": ic["relic"]}
    if not _whole(ic["icon"], 0, SOTN_MAX_ICONS - 1) or not _whole(ic["palette"], 0, SOTN_MAX_PALETTES - 1):
        raise IconError("%s: icon 0 to %d, palette 0 to %d" % (what, SOTN_MAX_ICONS - 1, SOTN_MAX_PALETTES - 1))
    return {"cell": ic["cell"], "icon": ic["icon"], "palette": ic["palette"]}


def _icon_cotm(ic, what):
    need, opt = {"cell", "parts", "tiles", "tiles_size", "palette"}, {"tile_base", "lz77"}
    if not need <= set(ic) <= need | opt:
        raise IconError("%s: {cell, parts, tiles, tiles_size, palette} and optionally tile_base, lz77" % what)
    out = {"cell": ic["cell"]}
    for k in ("parts", "tiles", "palette"):
        out[k] = _offset(ic[k], "%s %s" % (what, k), COTM_ROM_SIZE - 1)
    if not _whole(ic["tiles_size"], 32, 1 << 20):
        raise IconError("%s: tiles_size 32 to 1 MB" % what)
    if not _whole(ic.get("tile_base", 0), 0, 1023):
        raise IconError("%s: tile_base 0 to 1023" % what)
    if not isinstance(ic.get("lz77", False), bool):
        raise IconError("%s: lz77 is true or false" % what)
    out.update(tiles_size=ic["tiles_size"], tile_base=ic.get("tile_base", 0), lz77=ic.get("lz77", False))
    return out


def _icon_gba(ic, what, rom_size=COTM_ROM_SIZE):
    if set(ic) != {"cell", "pages", "palettes", "icon", "palette"}:
        raise IconError("%s: {cell, pages, palettes, icon, palette}" % what)
    pg = ic["pages"]
    if not isinstance(pg, list) or not 1 <= len(pg) <= 8:
        raise IconError("%s: pages, 1 to 8 offsets of the icon pages" % what)
    out = {"cell": ic["cell"], "pages": [_offset(x, what + " page", rom_size - 1) for x in pg],
           "palettes": _offset(ic["palettes"], what + " palettes", rom_size - 1)}
    if not _whole(ic["icon"], 0, 64 * len(pg) - 1) or not _whole(ic["palette"], 0, 255):
        raise IconError("%s: icon 0 to %d (64 a page), palette 0 to 255" % (what, 64 * len(pg) - 1))
    out.update(icon=ic["icon"], palette=ic["palette"])
    return out


def _icon_nds(ic, what):
    from . import romart
    if set(ic) != {"cell", "pages", "palettes", "code", "icon", "palette"}:
        raise IconError("%s: {cell, pages, palettes, code, icon, palette}" % what)
    pg = ic["pages"]
    if not isinstance(pg, list) or not 1 <= len(pg) <= MAX_DS_PAGES or not all(
            isinstance(x, str) and romart.ROM_PATH_RE.match(x) and not any(
                y in ("", ".", "..") for y in x.split("/")) for x in pg):
        raise IconError("%s: pages, 1 to %d item pages (ROM files, sc/...), in the game's order" % (what, MAX_DS_PAGES))
    if len({x.lower() for x in pg}) != len(pg):
        raise IconError("%s: a page twice" % what)
    v = ic["palettes"]
    import re
    if isinstance(v, str) and re.fullmatch(r"0x[0-9A-Fa-f]{1,8}", v):
        v = int(v, 16)
    if not _whole(v, *DS_RAM) or v & 3:
        raise IconError("%s: palettes, the RAM address of the palette list (0x%08X to 0x%08X, a multiple of 4; a "
                        "number or \"0x...\")" % ((what,) + DS_RAM))
    c = ic["code"]
    if c != "arm9" and not _whole(c, 0, 255):
        raise IconError("%s: code, the block holding the palette list: \"arm9\" or an overlay number" % what)
    if not _whole(ic["icon"], 0, DS_ICONS_A_PAGE * len(pg) - 1) or not _whole(ic["palette"], 0, 255):
        raise IconError("%s: icon 0 to %d (64 a page), palette 0 to 255" % (what, DS_ICONS_A_PAGE * len(pg) - 1))
    return {"cell": ic["cell"], "pages": list(pg), "palettes": v, "code": c, "icon": ic["icon"],
            "palette": ic["palette"]}


def _icon_pc98(ic, what):
    need, opt = {"cell", "tbl", "rgb", "frame"}, {"dat", "crop", "size"}
    if not need <= set(ic) <= need | opt:
        raise IconError("%s: {cell, tbl, rgb, frame} and optionally dat, crop, size" % what)
    tbl = _pc98_path(ic["tbl"], what + " tbl")
    if not tbl.upper().endswith(".TBL"):
        raise IconError("%s: tbl names a .TBL file" % what)
    out = {"cell": ic["cell"], "tbl": tbl, "dat": _pc98_path(ic.get("dat", tbl[:-4] + ".DAT"), what + " dat"),
           "rgb": _pc98_path(ic["rgb"], what + " rgb")}
    if not _whole(ic["frame"], 0, MAX_PC98_FRAME):
        raise IconError("%s: frame 0 to %d" % (what, MAX_PC98_FRAME))
    out["frame"] = ic["frame"]
    if "crop" in ic:
        c = _pair(ic["crop"], 0, 640, what + " crop", "[x0, x1]: the columns kept, 0 <= x0 < x1")
        if c[0] >= c[1]:
            raise IconError("%s crop: [x0, x1]: the columns kept, 0 <= x0 < x1" % what)
        out["crop"] = c
    if "size" in ic:
        out["size"] = _pair(ic["size"], 1, CELL, what + " size", "[w, h], 1 to %d each" % CELL)
    return out


def _icon_nes(ic, what, size):
    from . import nes_gfx
    try:
        out = nes_gfx.parse_source({k: v for k, v in ic.items() if k not in ("cell", "frame")}, what, size)
    except nes_gfx.NesGfxError as e:
        raise IconError(str(e)) from None
    if "frame" not in ic or not _whole(ic["frame"], 0, nes_gfx.MAX_FRAMES - 1):
        raise IconError("%s: frame is a metasprite number, 0 to %d" % (what, nes_gfx.MAX_FRAMES - 1))
    out.update(cell=ic["cell"], frame=ic["frame"])
    return out


def _icon_dxlib(ic, what):
    from . import dxlib
    need, opt = {"cell", "file", "rect"}, {"size"}
    if not need <= set(ic) <= need | opt:
        raise IconError("%s: {cell, file, rect} and optionally size" % what)
    f = ic["file"]
    if not isinstance(f, str) or not dxlib.PATH_RE.match(f) or not f.lower().endswith(".bmp") or any(
            x in (".", "..") for x in f.split("/")):
        raise IconError("%s: file is the path of a .bmp in the game's folder or archives" % what)
    r = ic["rect"]
    if not (isinstance(r, list) and len(r) == 4 and all(_whole(v, 0, dxlib.MAX_SHEET) for v in r) and r[2] and r[3]):
        raise IconError("%s: rect is [x, y, w, h] of the sheet, w and h 1 or more" % what)
    out = {"cell": ic["cell"], "file": f, "rect": list(r)}
    if "size" in ic:
        out["size"] = _pair(ic["size"], 1, CELL, what + " size", "[w, h], 1 to %d each" % CELL)
    elif r[2] > CELL or r[3] > CELL:
        raise IconError("%s: rect is %dx%d: give a size of at most %dx%d to shrink it to" % (what, r[2], r[3], CELL, CELL))
    return out


def _icon_inti(ic, what):
    from . import inti
    need, opt = {"cell", "file", "frame"}, {"crop", "size"}
    if not need <= set(ic) <= need | opt:
        raise IconError("%s: {cell, file, frame} and optionally crop, size" % what)
    f = ic["file"]
    if not isinstance(f, str) or not inti.PATH_RE.match(f) or not f.lower().endswith(".osb") or any(
            x in (".", "..") for x in f.split("/")):
        raise IconError("%s: file is the game's name of a sprite bank (.osb)" % what)
    if not _whole(ic["frame"], 0, inti.MAX_FRAMES - 1):
        raise IconError("%s: frame 0 to %d" % (what, inti.MAX_FRAMES - 1))
    out = {"cell": ic["cell"], "file": f, "frame": ic["frame"]}
    if "crop" in ic:
        c = ic["crop"]
        if not (isinstance(c, list) and len(c) == 4 and all(_whole(v, 0, 2 * inti.MAX_SIDE) for v in c) and c[2]
                and c[3]):
            raise IconError("%s: crop is [x, y, w, h] of the drawn frame, w and h 1 or more" % what)
        out["crop"] = list(c)
    if "size" in ic:
        out["size"] = _pair(ic["size"], 1, CELL, what + " size", "[w, h], 1 to %d each" % CELL)
    elif "crop" in ic and (ic["crop"][2] > CELL or ic["crop"][3] > CELL):
        raise IconError("%s: crop is %dx%d: give a size of at most %dx%d to shrink it to" % (
            what, ic["crop"][2], ic["crop"][3], CELL, CELL))
    return out


def _icon_png(ic, what):
    from . import cavestory_lamulana as cslm
    need, opt = {"cell", "file", "rect"}, {"size"}
    if not need <= set(ic) <= need | opt:
        raise IconError("%s: {cell, file, rect} and optionally size" % what)
    f = ic["file"]
    if not cslm.good_path(f) or not f.lower().endswith(".png"):
        raise IconError("%s: file is the path of a .png in the game's folder" % what)
    r = ic["rect"]
    if not (isinstance(r, list) and len(r) == 4 and all(_whole(v, 0, cslm.MAX_SHEET) for v in r) and r[2] and r[3]):
        raise IconError("%s: rect is [x, y, w, h] of the page, w and h 1 or more" % what)
    out = {"cell": ic["cell"], "file": f, "rect": list(r)}
    if "size" in ic:
        out["size"] = _pair(ic["size"], 1, CELL, what + " size", "[w, h], 1 to %d each" % CELL)
    elif r[2] > CELL or r[3] > CELL:
        raise IconError("%s: rect is %dx%d: give a size of at most %dx%d to shrink it to" % (what, r[2], r[3], CELL, CELL))
    return out


def _icon_j2me(ic, what):
    from . import j2me
    need, opt = {"cell", "file"}, {"frame", "rect", "size"}
    if not need <= set(ic) <= need | opt or ("frame" in ic) == ("rect" in ic):
        raise IconError("%s: {cell, file} and one of frame or rect, and optionally size" % what)
    f = ic["file"]
    if not isinstance(f, str) or not j2me.MIDI_RE.match(f):
        raise IconError("%s: file is a picture's resource number in the .jar (\"40\")" % what)
    out = {"cell": ic["cell"], "file": f}
    if "frame" in ic:
        if not _whole(ic["frame"], 0, j2me.MAX_RESOURCES - 1):
            raise IconError("%s: frame 0 to %d" % (what, j2me.MAX_RESOURCES - 1))
        out["frame"] = ic["frame"]
    else:
        r = ic["rect"]
        if not (isinstance(r, list) and len(r) == 4 and all(_whole(v, 0, j2me.MAX_SIDE) for v in r) and r[2] and r[3]):
            raise IconError("%s: rect is [x, y, w, h] of the picture, w and h 1 or more" % what)
        out["rect"] = list(r)
    if "size" in ic:
        out["size"] = _pair(ic["size"], 1, CELL, what + " size", "[w, h], 1 to %d each" % CELL)
    elif "rect" in out and (out["rect"][2] > CELL or out["rect"][3] > CELL):
        raise IconError("%s: rect is %dx%d: give a size of at most %dx%d to shrink it to" % (
            what, out["rect"][2], out["rect"][3], CELL, CELL))
    return out


def _icon_pc(ic, what):
    from . import pcgames
    need, opt = {"cell", "file"}, {"frame", "rect", "size"}
    if not need <= set(ic) <= need | opt:
        raise IconError("%s: {cell, file} and optionally frame, rect, size" % what)
    f = ic["file"]
    if not pcgames.frames_path(f) or any(x in (".", "..") for x in f.split("/")):
        raise IconError("%s: file is data.win/sprites/<name>, <file>.assets/sprites/<prefix>[/<set>] or "
                        "<file>.assets/textures/<name>" % what)
    out = {"cell": ic["cell"], "file": f, "frame": ic.get("frame", 0)}
    if not _whole(out["frame"], 0, pcgames.MAX_FRAMES - 1):
        raise IconError("%s: frame 0 to %d" % (what, pcgames.MAX_FRAMES - 1))
    if "rect" in ic:
        r = ic["rect"]
        if not (isinstance(r, list) and len(r) == 4 and all(_whole(v, 0, pcgames.MAX_SIDE) for v in r) and r[2]
                and r[3]):
            raise IconError("%s: rect is [x, y, w, h] in the frame, w and h 1 or more" % what)
        out["rect"] = list(r)
    if "size" in ic:
        out["size"] = _pair(ic["size"], 1, CELL, what + " size", "[w, h], 1 to %d each" % CELL)
    elif "rect" in out and (out["rect"][2] > CELL or out["rect"][3] > CELL):
        raise IconError("%s: rect is %dx%d: give a size of at most %dx%d to shrink it to" % (
            what, out["rect"][2], out["rect"][3], CELL, CELL))
    return out


_ICON_PARSERS = {"ps1-disc": _icon_sotn, "gba-rom": _icon_cotm, "pc98-hdi": _icon_pc98, "dxlib-game": _icon_dxlib,
                 "png-game": _icon_png,
                 "inti-game": _icon_inti, "pc-game": _icon_pc, "j2me-jar": _icon_j2me, "nds-rom": _icon_nds}


def parse(p):
    """rom-icon params checked and normalised (IconError). Without "sheet" (a format 2 mod's art recipe: it knows no sheet and
    no cell) each icon becomes a 16x16 .png of its own, named by its id (picture_names)."""
    if not isinstance(p, dict) or set(p) not in ({"rom", "sheet", "icons"}, {"rom", "icons"}):
        raise IconError("params are {rom, sheet, icons}, or {rom, icons} for pictures")
    pictures = "sheet" not in p
    if not isinstance(p["rom"], str) or p["rom"] not in ROM_ICON_ROMS:
        raise IconError("rom is a game code the loader reads: %s" % ", ".join(
            "%s (%s)" % (k, v["name"]) for k, v in ROM_ICON_ROMS.items()))
    if not pictures and p["sheet"] not in SHEETS:
        raise IconError("sheet is one of %s" % ", ".join(SHEETS))
    icons = p["icons"]
    if not isinstance(icons, list) or not icons or not pictures and len(icons) > MAX_ROM_ICONS:
        raise IconError("icons: 1 or more" if pictures else "icons: 1 to %d" % MAX_ROM_ICONS)
    r = ROM_ICON_ROMS[p["rom"]]
    if r["source"] == "nes-rom":   # (offsets are checked against the ROM body's size)
        def one(ic, what):
            return _icon_nes(ic, what, r["size"])
    else:
        one = _ICON_PARSERS[r["source"]]
    if ROM_ICON_ROMS[p["rom"]]["source"] == "gba-rom" and p["rom"] != "AAME":
        from . import gba_art as ga
        one = lambda ic, what: _icon_gba(ic, what, ga.size(p["rom"]))   # noqa: E731 (a Double Pack's: 16 MB)
    out = []
    for k, ic in enumerate(icons):
        what = "icon %d" % k
        if not isinstance(ic, dict) or not pictures and "cell" not in ic:
            raise IconError("%s: an object%s" % (what, "" if pictures else " with a cell"))
        if pictures:
            if "cell" in ic:
                raise IconError("%s: a picture has no cell (a cell needs a sheet)" % what)
            ic = dict(ic, cell=k)   # (the parsers below check it with the rest; taken out again at the end)
        elif not _whole(ic["cell"], 0, SHEET_CELLS[p["sheet"]] - 1):
            raise IconError("%s: cell 0 to %d on the %s sheet (%s)" % (what, SHEET_CELLS[p["sheet"]] - 1, p["sheet"],
                                                                     SHEET_CELLS_TEXT))
        iid = check_id(ic["id"], what) if "id" in ic else None   # (may move to a free cell: place_icons)
        out.append(one({k: v for k, v in ic.items() if k != "id"}, what))
        if iid is not None:
            out[-1]["id"] = iid
    if len({ic["cell"] for ic in out}) != len(out):
        raise IconError("icons: a cell is used twice")
    if len({ic["id"] for ic in out if "id" in ic}) != sum(1 for ic in out if "id" in ic):
        raise IconError("icons: an id is used twice")
    if pictures:
        out = [{x: v for x, v in ic.items() if x != "cell"} for ic in out]
        names = picture_names(out)
        if len(set(names)) != len(names):   # (an id such as "icon2" and the third icon without one)
            raise IconError("icons: two pictures are both named %s: give them other ids" % next(
                n for n in names if names.count(n) > 1))
        return {"rom": p["rom"], "icons": out}
    return {"rom": p["rom"], "sheet": p["sheet"], "icons": out}


def picture_names(icons):
    """The files the icons of params without a sheet become, in order: <id>.png, or icon<k>.png (k from 0) without an id."""
    return ["%s.png" % ic.get("id", "icon%d" % k) for k, ic in enumerate(icons)]


def icon_png(icon):
    """A 16x16 .png of a drawn icon (icon_pixels form or rows of RGBA), with the colours the game's sheets can show:
    png_icon and icon_pixels give the same words back."""
    import io
    from PIL import Image
    px = icon if isinstance(icon[0], int) else icon_pixels(icon)
    raw = bytearray()
    for w in px:
        raw += bytes((v << 3 | v >> 2) for v in (w >> 10 & 31, w >> 5 & 31, w & 31)) + b"\xff" if w & 0x8000 else bytes(4)
    buf = io.BytesIO()
    Image.frombytes("RGBA", (CELL, CELL), bytes(raw)).save(buf, "PNG")
    return buf.getvalue()


def _range_key(offset, size):   # (romart.range_key: a ROM range a resources block takes by {offset, size})
    return "@0x%X:%d" % (offset, size)


def rom_spec(p):
    """{kind, game_code, inputs, fallback, capability} of parsed params: the disc's DRA.BIN, the whole CotM ROM (one
    range, as rom-sprite's), or the PC-98 files the icons name."""
    r = ROM_ICON_ROMS[p["rom"]]
    if r["source"] == "ps1-disc":
        inputs = ("DRA.BIN",)
    elif r["source"] == "gba-rom":
        from . import gba_art as ga
        inputs = (_range_key(0, ga.size(p["rom"])),)
    elif r["source"] == "nes-rom":
        inputs = (_range_key(0, r["size"]),)
    elif r["source"] in ("dxlib-game", "png-game", "inti-game", "pc-game"):
        inputs = tuple(dict.fromkeys(ic["file"] for ic in p["icons"]))
    elif r["source"] == "nds-rom":   # (the pages, and the code holding each palette list: romart's ftc/ names)
        from . import romart
        keys = []
        for ic in p["icons"]:
            keys += ic["pages"]
            keys += [romart.NDS_HEADER, romart.FTC_ARM9] if ic["code"] == "arm9" else [
                romart.FTC_Y9, romart.FTC_OVERLAY % ic["code"]]
        inputs = tuple(dict.fromkeys(keys))
    elif r["source"] == "j2me-jar":   # (a frame number needs metainfo.bin: the frame width)
        from . import j2me
        inputs = tuple(dict.fromkeys([ic["file"] for ic in p["icons"]] +
                                     [j2me.META for ic in p["icons"] if "frame" in ic]))
    else:
        seen = []
        for ic in p["icons"]:
            seen += [k for k in (ic["tbl"], ic["dat"], ic["rgb"]) if k not in seen]
        inputs = tuple(seen)
    from . import gba_art as ga
    return dict({"kind": r["source"], "game_code": p["rom"], "inputs": inputs, "fallback": False,
                 "capability": r["capability"]}, **ga.spec_codes(p["rom"]))


def outputs(p):
    """{name: ("file", game path, False)}: the one sheet, the game's own file changed; with icons that have an id, also
    where they went ({cells_name: ("cells", sheet)}). Without a sheet: {<name>.png: ("picture", name)}, no game file."""
    if "sheet" not in p:
        return {n: ("picture", n) for n in picture_names(p["icons"])}
    out = {"icon00_%s.dds" % p["sheet"]: ("file", sheet_path(p["sheet"]), False)}
    if any("id" in ic for ic in p["icons"]):
        out[cells_name(p["sheet"])] = ("cells", p["sheet"])
    return out


def package_folders(p):
    return ()


def carried(p):
    return {}


def _centred(w, h, rgba, what):
    """A w x h picture (rows of (r, g, b, a)) centred in a 16x16 cell (Dana's put_icon: the spare pixels split, the
    odd one after), as 16 rows of 16."""
    if w > CELL or h > CELL:
        raise IconError("%s is %dx%d: an icon is at most %dx%d" % (what, w, h, CELL, CELL))
    x0, y0 = (CELL - w) // 2, (CELL - h) // 2
    rows = [[(0, 0, 0, 0)] * CELL for _ in range(CELL)]
    for y in range(h):
        rows[y0 + y][x0:x0 + w] = rgba[y * w:(y + 1) * w]
    if not any(a for row in rows for *_c, a in row):
        raise IconError("%s draws nothing" % what)
    return rows


def cotm_icon(rom, ic, have="AAME"):
    """A CotM OAM frame (parsed icon params) as 16 rows of 16 (r, g, b, a); rom: the ROM's bytes (gba_art.release), have:
    its release (the European ROM: the icon's offsets must be where it keeps the USA ROM's, gba_art.check_range)."""
    from . import cotm_gfx as cg
    from . import gba_art as ga
    what = "the frame at 0x%X" % ic["parts"]
    try:
        for k, size in (("parts", 8 * MAX_COTM_PARTS), ("palette", 32),
                        ("tiles", ic["tiles_size"] + (ic["tiles_size"] // 8 + 8 if ic["lz77"] else 0))):
            ga.check_range(have, ic[k], min(size, COTM_ROM_SIZE - ic[k]), what + "'s " + k)
    except ga.GbaArtError as e:
        raise IconError(str(e)) from None
    try:
        t = ic["tiles"]
        tiles = cg.lz77(rom, t) if ic["lz77"] else rom[t:t + ic["tiles_size"]]
        if len(tiles) < ic["tiles_size"] and not ic["lz77"]:
            raise IconError("%s: its tiles run past the ROM" % what)
        end = ic["parts"]   # (up to the first record that ends a frame: what follows it may not be part records)
        while end + 8 <= min(len(rom), ic["parts"] + 8 * MAX_COTM_PARTS):
            end += 8
            if struct.unpack_from("<H", rom, end - 2)[0] & 1:
                break
        frames, _rest = cg.read_parts(rom, ic["parts"], end)
        if not frames:
            raise IconError("%s: no part ends a frame within %d parts" % (what, MAX_COTM_PARTS))
        pieces = []
        for part in frames[0]:
            if part.tile < ic["tile_base"]:
                raise IconError("%s: a part below the first tile" % what)
            pieces.append(cg.baked(part, tiles, ic["tile_base"]))
        _x, _y, w, h, px = cg.compose(pieces)
        pal = cg.palette5(rom, ic["palette"])
    except cg.CotmGfxError as e:
        raise IconError("%s: %s" % (what, e)) from None
    rgba = [(0, 0, 0, 0) if not v else cg.rgb8(pal[v]) + (255,) for v in px]
    return _centred(w, h, rgba, what)


def gba_icon(rom, ic, have):
    """A Harmony of Dissonance / Aria of Sorrow item icon (parsed icon params) as 16 rows of 16 (r, g, b, a); rom: the
    ROM's bytes (gba_art.release), have: its release."""
    from . import cotm_gfx as cg
    from . import gba_art as ga
    what = "icon %d" % ic["icon"]
    try:
        def guard(off, size):
            ga.check_range(have, off, size, what)
        for at in ic["pages"]:
            guard(at, 4)
        w, h, px, pal = ga.icon(rom, ic["pages"], ic["palettes"], ic["icon"], ic["palette"], what, guard)
    except ga.GbaArtError as e:
        raise IconError(str(e)) from None
    rgba = [(0, 0, 0, 0) if not v else cg.rgb8(pal[v]) + (255,) for v in px]
    return _centred(w, h, rgba, what)


def nds_icon(read, ic, memo=None):
    """A Dawn of Sorrow / Portrait of Ruin / Order of Ecclesia item icon (parsed icon params) as 16 rows of 16 (r, g,
    b, a); read(key): the ROM's files by romart's keys; memo: a dict shared by one run's icons (each page and code
    block read once)."""
    from . import cotm_gfx as cg
    from . import romart
    memo = {} if memo is None else memo
    what = "icon %d" % ic["icon"]
    page = ic["pages"][ic["icon"] // DS_ICONS_A_PAGE]
    try:
        if ("page", page) not in memo:
            memo[("page", page)] = read(page)
        tex = memo[("page", page)]
        if ("code", ic["code"]) not in memo:
            class _Files:   # (romart._DsMemory reads through read_file)
                read_file = staticmethod(read)
            memo[("code", ic["code"])] = romart._DsMemory([ic["code"]], _Files)
        mem = memo[("code", ic["code"])]
        head = mem.read(ic["palettes"], 4)
        if head[0] or head[3] or not head[2]:
            raise IconError("%s: RAM 0x%08X is not a palette list (u8 0, u8, u8 rows, u8 0)" % (what, ic["palettes"]))
        if ic["palette"] >= head[2]:
            raise IconError("%s: palette %d, the list at RAM 0x%08X has %d" % (
                what, ic["palette"], ic["palettes"], head[2]))
        cols = struct.unpack("<16H", mem.read(ic["palettes"] + 4 + 32 * ic["palette"], 32))
    except romart.RomArtError as e:
        raise IconError("%s: %s" % (what, e)) from None
    if len(tex) != DS_PAGE_BYTES:
        raise IconError("%s: %s is not an item page (0x%X bytes, 4-bit 128x128)" % (what, page, DS_PAGE_BYTES))
    k = ic["icon"] % DS_ICONS_A_PAGE
    x0, y0 = (k % 8) * 16, (k // 8) * 16
    rgba = []
    for y in range(y0, y0 + 16):
        for x in range(x0, x0 + 16):
            b = tex[((y >> 3) * 16 + (x >> 3)) * 32 + (y & 7) * 4 + ((x & 7) >> 1)]
            v = b >> 4 if x & 1 else b & 15
            c = cols[v]
            rgba.append((0, 0, 0, 0) if not v else cg.rgb8((c & 31, (c >> 5) & 31, (c >> 10) & 31)) + (255,))
    return _centred(16, 16, rgba, what)


def _taps(n, new):
    """The source column (or row) of each of `new` nearest-neighbour pixels from `n`: Pillow's Image.NEAREST pixel for
    pixel (ImagingScaleAffine: the first centre at half a step, then the step added in doubles, truncated; so 16 to 15
    rows takes row 7, not 8, as Dana's Image.resize does)."""
    step, at, out = n / new, n / new * 0.5, []
    for _ in range(new):
        out.append(min(n - 1, int(at)))
        at += step
    return out


def _nearest(w, h, px, nw, nh):
    """Nearest-neighbour resize of w x h pixels to nw x nh, as Pillow's Image.NEAREST (_taps)."""
    cols = _taps(w, nw)
    return [px[y * w + x] for y in _taps(h, nh) for x in cols]


def pc98_icon(read, ic):
    """A PC-98 sheet frame (parsed icon params) as 16 rows of 16 (r, g, b, a); read(path) -> the disk file's bytes."""
    from . import pc98
    what = "%s frame %d" % (ic["tbl"], ic["frame"])
    try:
        sheet = pc98.Sheet(read(ic["tbl"]), read(ic["dat"]), ic["tbl"])
        pal = pc98.palette(read(ic["rgb"]), ic["rgb"])
        w, h, px = sheet.frame(ic["frame"])
    except pc98.Pc98Error as e:
        raise IconError(str(e)) from None
    if "crop" in ic:
        x0, x1 = ic["crop"]
        if x1 > w:
            raise IconError("%s is %d wide: crop [%d, %d] is outside it" % (what, w, x0, x1))
        px = [px[y * w + x] for y in range(h) for x in range(x0, x1)]
        w = x1 - x0
    if "size" in ic:
        px = _nearest(w, h, px, *ic["size"])
        w, h = ic["size"]
    rgba = [(0, 0, 0, 0) if v is None else tuple(c * 17 for c in pal[v]) + (255,) for v in px]
    return _centred(w, h, rgba, what)


def nes_icon(body, ic, name="the NES frame"):
    """An NES metasprite frame (parsed icon params) as 16 rows of 16 (r, g, b, a); body: the ROM's body."""
    from . import nes_gfx
    what = "%s %d" % (name, ic["frame"])
    try:
        sp = nes_gfx.Sprites(ic, body, name)
        _x, _y, w, h, px = sp.image(ic["frame"])
        pal = sp.rgb()
    except nes_gfx.NesGfxError as e:
        raise IconError(str(e)) from None
    rgba = [(0, 0, 0, 0) if not v else pal[v] + (255,) for v in px]
    return _centred(w, h, rgba, what)


def dxlib_icon(read, ic):
    """A DxLib game's .bmp rect (parsed icon params) as 16 rows of 16 (r, g, b, a); read(path) -> the file's bytes."""
    from . import dxlib
    x, y, w, h = ic["rect"]
    what = "%s [%d, %d, %d, %d]" % (ic["file"], x, y, w, h)
    try:
        rgba = dxlib.picture_rgba(read(ic["file"]), ic["rect"], ic["file"])
    except dxlib.DxlibError as e:
        raise IconError(str(e)) from None
    if "size" in ic:
        rgba = _nearest(w, h, rgba, *ic["size"])
        w, h = ic["size"]
    return _centred(w, h, rgba, what)


def inti_icon(read, ic, banks=None):
    """A sprite bank's frame (parsed icon params), cropped and shrunk, as 16 rows of 16 (r, g, b, a); read(path) ->
    the bank's bytes (banks: {path: inti.Sprites} kept between icons)."""
    from . import inti
    what = "%s frame %d" % (ic["file"], ic["frame"])
    try:
        if banks is None or ic["file"] not in banks:
            sp = inti.Sprites(read(ic["file"]), ic["file"])
            if banks is not None:
                banks[ic["file"]] = sp
        else:
            sp = banks[ic["file"]]
        _x, _y, w, h, rgba = sp.frame(ic["frame"])
    except inti.IntiError as e:
        raise IconError(str(e)) from None
    if not w * h:
        raise IconError("%s draws nothing" % what)
    if "crop" in ic:
        cx, cy, cw, ch = ic["crop"]
        if cx + cw > w or cy + ch > h:
            raise IconError("%s is %dx%d: crop [%d, %d, %d, %d] is outside it" % (what, w, h, cx, cy, cw, ch))
        rgba = [rgba[(cy + y) * w + cx + x] for y in range(ch) for x in range(cw)]
        w, h = cw, ch
    if "size" in ic:
        rgba = _nearest(w, h, rgba, *ic["size"])
        w, h = ic["size"]
    return _centred(w, h, rgba, what)


def png_game_icon(read, ic):
    """A PC game's .png rect (parsed icon params) as 16 rows of 16 (r, g, b, a); read(path) -> the file's bytes."""
    from . import cavestory_lamulana as cslm
    x, y, w, h = ic["rect"]
    what = "%s [%d, %d, %d, %d]" % (ic["file"], x, y, w, h)
    try:
        rgba = cslm.picture_rgba(read(ic["file"]), ic["rect"], ic["file"])
    except cslm.PngGameError as e:
        raise IconError(str(e)) from None
    if "size" in ic:
        rgba = _nearest(w, h, rgba, *ic["size"])
        w, h = ic["size"]
    return _centred(w, h, rgba, what)


def j2me_icon(read, ic):
    """An Order of Shadows picture's frame or rect (parsed icon params) as 16 rows of 16 (r, g, b, a); read(name) -> a
    resource's bytes."""
    from . import cavestory_lamulana as cslm
    from . import j2me
    png = read(ic["file"])
    try:
        if "frame" in ic:
            rects = j2me.frame_rects(png, j2me.metainfo(read(j2me.META)), int(ic["file"]))
            if ic["frame"] >= len(rects):
                raise IconError("resource %s has %d frames, no %d" % (ic["file"], len(rects), ic["frame"]))
            rect = rects[ic["frame"]]
            what = "resource %s frame %d" % (ic["file"], ic["frame"])
        else:
            rect = ic["rect"]
            what = "resource %s [%d, %d, %d, %d]" % ((ic["file"],) + tuple(rect))
        rgba = cslm.picture_rgba(png, rect, "resource " + ic["file"])
    except (cslm.PngGameError, j2me.J2meError) as e:
        raise IconError(str(e)) from None
    w, h = rect[2], rect[3]
    if "size" in ic:
        rgba = _nearest(w, h, rgba, *ic["size"])
        w, h = ic["size"]
    elif w > CELL or h > CELL:
        raise IconError("%s is %dx%d: give a size of at most %dx%d to shrink it to" % (what, w, h, CELL, CELL))
    return _centred(w, h, rgba, what)


def pc_icon(read, ic):
    """A GameMaker or Unity game's frame (parsed icon params) as 16 rows of 16 (r, g, b, a); read(path) -> FRAMES."""
    from . import pcgames
    what = "%s frame %d" % (ic["file"], ic["frame"])
    try:
        w, h, rgba = pcgames.picture_rgba(read(ic["file"]), ic["frame"], ic.get("rect"), what)
    except pcgames.PcGameError as e:
        raise IconError(str(e)) from None
    if "size" in ic:
        rgba = _nearest(w, h, rgba, *ic["size"])
        w, h = ic["size"]
    elif w > CELL or h > CELL:
        raise IconError("%s is %dx%d: give a size of at most %dx%d to shrink it to" % (what, w, h, CELL, CELL))
    return _centred(w, h, rgba, what)


def run(p, disc, read, carried_files=None):
    """{icon00_<sheet>.dds: bytes}: the game's sheet (read(rel under data/)) with each icon in its cell; without a sheet,
    {<name>.png: bytes}: each icon as a picture. disc: the source's files by the keys rom_spec names (read_file)."""
    if disc is None:
        raise IconError("the recipe needs its disc")
    if carried_files:
        raise IconError("a ROM icon recipe reads no file of the mod's")
    sheet = None
    if "sheet" in p:
        path = sheet_path(p["sheet"])
        sheet = read(path[5:])
        if sheet is None:
            raise IconError("the game's %s is missing" % path)
    src = ROM_ICON_ROMS[p["rom"]]["source"]
    if src == "ps1-disc":
        dra = disc.read_file("DRA.BIN")
        drawn = [sotn_icon(dra, *(sotn_relic_icon(dra, ic["relic"]) if "relic" in ic else (ic["icon"], ic["palette"])))
                 for ic in p["icons"]]
    elif src == "gba-rom":
        from . import gba_art as ga
        try:
            rom, have = ga.release(disc.read_file(_range_key(0, ga.size(p["rom"]))), p["rom"])
        except ga.GbaArtError as e:
            raise IconError(str(e)) from None
        draw = cotm_icon if p["rom"] == "AAME" else gba_icon
        drawn = [draw(rom, ic, have) for ic in p["icons"]]
    elif src == "nes-rom":
        body = disc.read_file(_range_key(0, ROM_ICON_ROMS[p["rom"]]["size"]))
        drawn = [nes_icon(body, ic) for ic in p["icons"]]
    elif src == "dxlib-game":
        drawn = [dxlib_icon(disc.read_file, ic) for ic in p["icons"]]
    elif src == "pc-game":
        drawn = [pc_icon(disc.read_file, ic) for ic in p["icons"]]
    elif src == "png-game":
        drawn = [png_game_icon(disc.read_file, ic) for ic in p["icons"]]
    elif src == "j2me-jar":
        drawn = [j2me_icon(disc.read_file, ic) for ic in p["icons"]]
    elif src == "nds-rom":
        memo = {}
        drawn = [nds_icon(disc.read_file, ic, memo) for ic in p["icons"]]
    elif src == "inti-game":
        banks = {}
        drawn = [inti_icon(disc.read_file, ic, banks) for ic in p["icons"]]
    else:
        drawn = [pc98_icon(disc.read_file, ic) for ic in p["icons"]]
    if sheet is None:
        return {n: icon_png(icon) for n, icon in zip(picture_names(p["icons"]), drawn)}
    sheet, got = place_icons(sheet, [(ic["cell"], icon, ic.get("id")) for ic, icon in zip(p["icons"], drawn)],
                             p["sheet"])
    out = {"icon00_%s.dds" % p["sheet"]: sheet}
    if any("id" in ic for ic in p["icons"]):
        import json
        out[cells_name(p["sheet"])] = json.dumps(got, sort_keys=True).encode("utf-8")
    return out
