# ROM tiles: tilesets and backgrounds from the player's own GBA / DS ROMs (2026-12-05)

Code: `tools/hodlib/romtiles.py` (formats, recipes, package side), `tilesets.py` (`import_rom`, `rebuild_rom`),
`build_package.py`, `chapterpack.py`, `sharepack.py`, the editor (`server.py` `/api/romtiles*`, `editor.js` `importRom`)
and the Mod Loader (`modloader.py` `/api/romtiles/source`, `loader.js` `romNeedNote`). Tests:
`hodlib/test_romtiles.py` (set `ROMTILES_DOS` / `ROMTILES_AOS` to ROM paths for the real-ROM part) and the browser
suite `tests/romtiles.js`.

## 1. What the modder and the player see

- **Editor, Tilesets, Import, "Your own GBA / DS ROM":** pick the game (Pick ROM… once per game), a room (listed by
  sector and room number), one of its layers, and what to make of it:
  - *the layer as laid out*: the room's layer as the game draws it, cut into 16 px tiles; it becomes the brush, so one
    click stamps the whole room's art (bg or fg layer, like any custom tileset);
  - *its tiles in a grid*: every block of the layer's tileset, to paint with;
  - *as the parallax background*: the layer becomes the level's far background (`far_rom`, drawn with nearest
    scaling); Level settings shows it and Clear drops it.
  Scale 1 or 2 (2 = each ROM pixel is 2x2, the size HoD's own art has next to a GBA/DS room).
- The tileset is a custom tileset (`custom:<name>`) whose `tileset.json` holds the **recipe**; its `tiles.png` is drawn
  on this PC and never leaves it.
- **Share packs** carry only `tileset.json`. The importer draws the tiles from its own ROM; with no ROM (or one that
  makes a different picture) it keeps a placeholder atlas, says so, and the Tilesets list offers **Rebuild** once the
  ROM is picked. A level cannot be built while a placeholder is in it.
- **Chapters** (`.hodchapter`): the ROM cells are cleared out of the layer pictures and the far background is black;
  `package/romtiles.json` keeps the recipes and the cells. The Mod Loader's chapter row says "needs your own <game>
  ROM" with **Pick ROM…**; Install draws the art again from that ROM and refuses (with that message) when the ROM is
  missing or its picture's sha256 differs.

## 2. Dawn of Sorrow (NDS, ACVE USA)

DSVEdit's tables, each checked by drawing every room (354 rooms listed; ~10 s for all).
- Sector list: pointer at `0x02006FC4` (arm9). Sector i's rooms are in overlay `(14,11,6,16,8,7,17,15,9,10,12,13,18,19,
  20,21,22)[i]`; overlays 0-5 are always loaded.
- Asset list `0x0208CC6C`..`0x0209A0C3`, stride `0x28`: GFX wrapper pointer at +0, file name at +6 (`bc/f_*.dat`).
- Room: 8 u32; [2] layer list, [3] GFX list (8-byte entries, 0 ends), [4] palette wrapper -> list with a 4-byte header
  (0, ?, rows, 0) then rows x 16 BGR555 colours.
- Layer entry `<BBBBHHBBHI`: z, scroll, opacity, _, width px, height px, main gfx, palette offset, _, meta pointer.
  Scroll 0 is a fixed backdrop.
- Layer meta `<BBHIII`: width and height in screens, tileset type, tileset, collision, tile data. A screen is 16x12
  blocks of 16 px; tile data is u16 per block (index bits 0-13, x-flip 14, y-flip 15).
- Tileset: entry 0 blank, then 1023 u32: block on the page bits 0-5, page bits 12-16, hflip 17, vflip 18, palette
  bits 24-31 (0xFF: nothing drawn).
- Pages: 0x2000 bytes = 128x128 4 bpp, 0x8000 = 256x256 4 bpp, 0x4000 / 0x10000 = 8 bpp. Colour = palette[p*16+idx];
  index 0 is transparent.
- Left out: the 56 layers whose GFX list is a RAM buffer the game fills at run time (`0x0219xxxx`); those rooms don't
  appear in the list.

## 3. Aria of Sorrow (GBA, A2CE USA)

Checked the same way (342 rooms; ~14 s for all).
- Sector list: pointer at `0x08001990`; each sector a list of room pointers ending at 0, `0xDEADBEEF`, a non-pointer
  or the next sector's start.
- Room `<HHIIIIIIII`: [3] layers, [4] GFX list, [5] palette wrappers.
- Layer entry `<BBHHHI`: z, scroll, BG control, width, height, meta (the same 16-byte meta as the DS). BG control
  `& 0x80` = a 256-colour layer: skipped (not drawn here).
- Tileset type `& 2` = LZ77 (BIOS 0x10); type 1 = raw 0x1000 bytes. A block is 32x32 px: 4x4 minitiles of 8 px, each
  u16 = index bits 0-7, page 8-9, hflip 10, vflip 11, palette 12-15. A screen is 8x8 blocks (256x256).
- GFX list entries (pointer, load offset, first chunk, chunks, _); the wrapper (type, bpp, _, n512): type 1 = LZ77 at
  +4 whose first 4 decompressed bytes are a header to skip, type 0 = raw at +4. 8-bit wrappers are skipped.
- Minitile lookup: chunk = base_block*8 + page*4 + ((idx & 0xC0) >> 6), base_block = (BG control & 0xC) >> 2; the
  minitile is at ((idx & 0x3F) + chunk offset*0x40)*64 nibbles.
- Palette wrappers (list, load slot, index, count) fill 16 slots; a slot the room never loads is drawn red, as DSVEdit
  does (some rooms really show it).

## 4. Onto HoD's layers

HoD's level cells are 16 px; the picture is cut by `tilesets.slice_image`, the same cut every time, so tile numbers in a
level stay valid on every PC whose ROM makes the same picture (the recipe's sha256: RGBA bytes plus size). Painted
into the editor's bg (draw layer 2) or fg (5) like any custom tileset; the far background (draw layer 0) takes the
whole layer picture, scaled like any far image but with nearest-neighbour sampling.

Version numbers: level format 11 (a ROM tileset or `far_rom`), share pack 9, chapter format 12 (`romtiles.json`).

## 5. Checked, not checked

- Checked offline: every room of both games draws, the same bytes every time; build -> strip -> install redraw is
  pixel-exact (synthetic game and the real ROMs); a wrong ROM / changed picture / no ROM is refused; share pack
  export carries no picture; import, placeholder, Rebuild; the editor dialog, brush, painting, far_rom, format 11
  (headless Edge suite `romtiles`).
- Not supported: other releases (EU/JP), Portrait of Ruin, Order of Ecclesia, Harmony of Dissonance, Circle of the
  Moon, HoD itself; 256-colour GBA layers; the DS rooms with run-time GFX lists; tile animation and palette cycling
  (not read: what the room data holds is drawn). Each would be a new entry in `GAMES` and an engine checked by drawing its rooms.
