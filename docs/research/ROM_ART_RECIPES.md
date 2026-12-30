# ROM art recipes: generic `rom-sprite` and `rom-sound` kinds (2026-12-01)

_The files this text names that aren't in the release package are the tools' own notes and code: you don't need them to make a mod._

Status: design + build (this file is the spec the code follows). Code: `tools/hodlib/romart.py` (readers, ops,
writer), `tools/hodlib/resrecipes.py` (the kind), canned recipes in `tools/hodlib/rom_art/*.json`, tests
`tools/hodlib/test_romart.py`. Modder walkthrough: `docs/HODMOD_REFERENCE_FOR_AI.md` 7.4.

## 1. Why

Every ROM recipe today is a named kind with its inputs and its image work in Python (`ooe-refectio-art`,
`ooe-arma-custos-art`, `cotm-nathan-art`, `cotm-worm-art`, `cotm-cerberus-art`, `cotm-bomber-art`,
`cotm-voice-banks`). A modder who wants "take these frames from the player's Order of Ecclesia ROM" can't: there
is no kind for their art, and adding one means editing our Python. The rule: no code for
specific mods, generic mechanisms that our mods use too. `rom-sprite` is that mechanism for sprite art: the
.hodmod names the ROM, the source frames, what to do with them and what files come out; the loader's converter is
shared by every mod.

## 2. The kind

```json
{"kind": "rom-sprite", "output": "p_rfx00.opd", "params": {
  "rom": "YR9E",
  "sources": {"rfx": {"format": "ooe-sprite", "sprite": "so/p_rbc05.dat", "texture": "sc2/f_rbc05.dat",
                      "palettes": {"at": "0xDA01C", "size": 68, "skip": 4}}},
  "template": {"opd": "opd/skill/rbc/p_rbc08.opd", "csr": "opd/skill/rbc/f_rbc08.csr",
               "col": "opd/skill/rbc/c_rbc08.col"},
  "sprites": [{"opd": "p_rfx00.opd", "pages": "f_rfx00", "col": "c_rfx00.col", "to": "file:data/opd/skill/rfx/",
               "pack": {"pages": [{"src": "rfx"}, {"src": "rfx", "mirror": true}]},
               "palettes": [{"src": "rfx", "index": 1}],
               "frames": [{"src": "rfx", "anim": 0, "step": 0, "only": "unflipped", "dy": 30}, "..."]}],
  "pictures": [],
  "settings": {"feature": "refectio", "values": {"ring_frames": 6, "...": 0}},
  "fallback": {"sources": {"gen": {"format": "png-pages", "pages": ["files/rfx_gen_0.png"]}}, "sprites": ["..."]}
}}
```

One run makes every file of every sprite and picture; as with every resource recipe, each output must be claimed
(an overlay whose target is the output's path, or a package's `make`). Capability: the ROM's (`ooe-convert` for
YR9E, `cotm-convert` for AAME), so the loader asks the player for that ROM exactly as today.

### 2.1 `rom`: the ROM

A game code from the loader's ROM table (one entry per release whose readers are written):

| code | game | source kind | inputs the kind reads |
| --- | --- | --- | --- |
| `YR9E` | Castlevania: Order of Ecclesia (USA) | `nds-rom` | each source's files by ROM filesystem path, palettes by range |
| `AAME` | Castlevania: Circle of the Moon (USA) | `gba-rom` | the whole 8 MB ROM as one range `{offset: 0, size: 8388608}` (sources follow pointers anywhere); the European ROM `AAMP` runs these recipes too (section 13) |
| `ACHE`, `ACHJ` | Castlevania: Harmony of Dissonance (USA; the European `ACHP` runs `ACHE`'s), Byakuya no Concerto (Japan) | `gba-rom` | the whole ROM, as `AAME` (capability `hodis-convert`, section 13) |
| `A2CE`, `A2CP`, `A2CJ` | Castlevania: Aria of Sorrow (USA, Europe), Akatsuki no Minuet (Japan) | `gba-rom` | the whole ROM, as `AAME` (capability `aos-convert`, section 13) |
| `BXKE-ACH`, `BXKE-A2C`, `BXKP-ACH`, `BXKP-A2C` | Castlevania Double Pack (USA, Europe): its Harmony of Dissonance, its Aria of Sorrow | `gba-rom` (game code `BXKE` / `BXKP`) | the whole 16 MB ROM `{offset: 0, size: 16777216}` (section 13.1) |
| `PC98-RUSTY` | Rusty (PC-98, C-Lab), either release | `pc98-hdi` | each source's `.TBL`, `.DAT` and `.RGB` by path (capability `pc98-convert`) |
| `COTM-STEAM`, `COTM2-STEAM` | Bloodstained: Curse of the Moon, Curse of the Moon 2 (Steam) | `inti-game` (the install folder, from its program) | each sprite bank by the game's name for it (`PlZangetsu.osb`, `Win/PlDominique.osb`), decrypted and unpacked (capability `inti-convert`, section 17) |

A PC-98 disk has no game code: `PC98-RUSTY` is the name the resources block's `pc98-hdi` accept entries give the game,
and the release (Japanese, or the English patch: the same art and sound files, in another folder) is the accept entry
whose files' sha256 match; its `folder` puts the paths under the release's game folder, or `"*"` finds each file by
name anywhere on the disk.

The resources block must take every input from one source accepting that game code (`resrecipes.source_of`,
`hodmod._disc_source`: unchanged rules). The block's sha256 pins (one on every taken file: `resources.py` requires it) are the only version check: a recipe names frame
numbers and offsets of that one release. Another release (EU/JP) is another game code with its own table row,
added when someone needs it; nothing in a mod can name a reader that isn't in the table.

### 2.2 `sources`: named readers over the ROM (and the mod's own files)

| format | ROM | keys | frames are | palettes |
| --- | --- | --- | --- | --- |
| `ooe-sprite` | NDS | `sprite` (an `so/*.dat`), `texture` (its `sc2/*.dat` 4-bit page, 128 wide), `palettes` `{at, size, skip}` (a ROM range; 16-colour palettes from byte `skip`) | the sprite's frame table; `anim`/`step` look a frame up in its animation table | `index` k: the k-th 32 bytes after `skip` |
| `cotm-enemy` | GBA | `enemy` (index in CotM's enemy tables) | the enemy's OAM part frames (tiles LZ77-unpacked from its graphics row) | `index` k: the k-th palette bank its parts use |
| `cotm-sheet` | GBA | `parts`, `script` (part block bounds), `tiles`, `tiles_size`, `tile_base`, `palette` (ROM offsets, hex strings), optional `lz77` | the block's frames (a part with flag bit 0 ends one) | `index` 0: the palette at `palette` |
| `pc98-tbl` | PC-98 | `tbl` (a `.TBL`), `dat` (default: the `.TBL`'s name as `.DAT`), `rgb` (a `.RGB`), `black` (1-15, default the lowest colour the sheet never draws), `origin` (`bottom-center` default, `center`, `top-left`, or `game`: where the game draws each frame, PAGE0 (Rusty) and PAGE1 (her whip) from `exe`, the game's `JO.EXE`, any other sheet at the game's draw point with no `exe`), `exe`, `scale` (default `aspect`: the PC-98's 1.2-tall pixels corrected; `none`, a HoD character's height (`shanoa`, ...), `match` pixels or `factor` x/y) | the sheet's frames (`frame` n), one image each: `pack` `rows` only; opaque colour 0 drawn as `black` | `index` 0: the `.RGB` (4 to 5 bits a channel), slot `black` = its colour 0 |
| `gba-sprite`, `gba-cells` | GBA (HoD, AoS) | section 13.3 | a HoD or AoS sprite's frames; a page cut into equal cells (Soma's poses) | `index` k: row k of the source's palette list |
| `png-pages` | the mod | `pages`: carried indexed PNGs (`files/...`, 128x128, at most 16 colours) | only `raw` frames (below) | `index` 0: the first page's PNG palette (8-bit channels >> 3) |

`png-pages` is for the fallback (2.7): a mod's own art, carried, written into the same container.

### 2.3 `template`: the HoD container

Game paths under `data/` (`opd/...`) or an official DLC's (`dlc:NN/data/...`): an `.opd` whose first frame gives the
frame head and the part tail, whose first page entry gives width/height/flag, and whose animations (when the sprite
has `anims`) give the animation heads and step tails; a `.csr` whose header (and any bytes after the page) are kept;
a 5-bit `.col` whose header is kept. A sprite may name its own `template`. The template's own frames, pages,
palette and animations never reach the output: only those headers.

### 2.4 `sprites`: what is written

| key | meaning |
| --- | --- |
| `opd`, `col` | file names (`p_*.opd`, `c_*.col`; the col name is at most 11 characters, `c_` + 5 + `.col`: the sprite keeps it in an 11-character palette-name slot, and parse refuses a longer one) |
| `pages` | a stem `f_x` (pages `f_x.csr`, `f_x_1.csr`, ...) or a list of names |
| `to` | `file:data/opd/<folder>/` or `file:data/enemy/<folder>/` (new game files: an overlay claims each) or `package:data/<folder>/` (files of the mod's package) |
| `pack` | `"rows"`: each frame is one image, packed left to right in rows on 128x128 pages (a new page when full); or `{"pages": [{"src", "mirror"}]}`: the source textures kept as the pages, frames keep their parts' page coordinates (an x-flipped part draws from a `mirror` page) |
| `frames` | the output frames, in order (2.5) |
| `palettes`, `rest` | the palettes written (`{src, index, clear0}`: `clear0` makes colour 0 black), then the rest of the 256 palettes: zero (default) or a copy of palette `rest` |
| `palettes` `{template: row}`, any entry's `set`, `rest: "template"` | a row (0-255) of the template's own palette file instead of a source's; `set` `{"1"-"15": "rrggbb"}` changes single colours after; `rest: "template"` keeps the template file's own rows for the rest (2026-12-15) |
| `origin: "template"` | the template frame's own origin (two s16 at +33 of a frame record; Alucard's (32, 31), Maria's (16, 26), 0 on most bodies) is added to every part: without it those two bodies are drawn out of place. Boxes are written as given, so give them from that origin (2026-12-15) |
| `up` | optional, -128 to 128, not 0: every frame is drawn that many pixels higher, its boxes with it. Build a character writes it for a ROM body on a frame whose position is at another height, such as Alucard's body on Jonathan (`hostparts.rise`, 2026-12-27) |
| a frame's `part_palettes` | ds-sprite, pack rows, without `trim` or `ops`: `{"<the ROM part's palette>": palette row}`; the frame is written as one image per run of parts with one palette, the others use `palette` (2026-12-15) |
| `boxes` | `{"inset": [ix, iy], "min": m}`: each frame with one part gets the hitbox (x+ix, y+iy, max(w-2ix, m), max(h-2iy, m)); none without it |
| `anims` | `{"count", "default", "set": {"<n>": steps}, "head": "own" or n, "tail": n}`: animation n's steps `[[frame, ticks], ...]` from `set`, else `default`; heads from the template's animation n (`own`, falling back to animation `tail` past its count) or all from animation `head`; every step's tail from animation `tail`'s first step. No `anims`: the sprite has none |
| `frame_count` | optional: refuse a run that makes another number of frames |
| `share`, `pages_max` | rows only, optional: `share: true` draws identical images (same pixels, place and palette) once, later frames reusing the picture; `pages_max` 1-64 (default 16) is the most pages the frames may take (the stem's page names run to it). Made for whole player bodies |
| `own` | rows with a `pages` stem and `anims` only, optional, not with a fallback: `{"move_art.json": "files/...", "<name>.png": "files/..."}`, a character's own animations (the mod's files, `hodlib/moveart.py`), merged in after the ROM's |

### 2.5 Frames

| entry | pack | meaning |
| --- | --- | --- |
| `{"src", "frame": n}` or `{"src", "anim": a, "step": k}` | pages | the source frame's parts; `only`: `"flipped"` / `"unflipped"` keeps those parts (x flip); `dx`, `dy` move them |
| the same | rows | the source frame's parts composed into one image (earlier parts on top); `flips: false` ignores the parts' flip bits; `trim: true` crops to the drawn pixels; then `ops` in order; `palette`: the HoD palette number; `box`: an explicit hitbox `[x, y, w, h]`, or `false`; or `boxes`: a list of up to 16 `[x, y, w, h]` in order (box 0 hurt, 1 attack; not with `box`) |
| `{"empty": true}` | both | a frame with no parts |
| `{"band_of": i, "band": b, "bands": n}` | pages | horizontal strip b of n of output frame i (one part), as HoD's warped plumes use |
| `{"raw": [[x, y, page, u, v, w, h, flags], ...]}` | pages | parts as given (pages are the sprite's page list) |

Ops (rows): `["move", dx, dy]`, `["flip", "x" | "y"]`, `["tilt", degrees, squash]` (squash vertically, rotate,
nearest pixel, crop: the DS's affine draw), `["rotate", degrees]` (`tilt` with squash 1),
`["scale", factor]` (nearest pixel), `["crop", x, y, w, h]` (in the image's own coordinates, origin-relative).

### 2.6 `pictures`

`{"name", "to", "w", "h", "scale", "palette": {src, index}, "poses": [{"src", "frame", "x", "y"}]}`: an RGBA
picture, each pose's composed frame scaled by `scale` and drawn with its origin at (x, y) (in unscaled units),
written as PNG (`.png`) or the game's 32-bit ARGB `.dds` (`.dds`). `to` is a full path (`package:...`).

### 2.7 `settings` and `fallback`

`settings` `{feature, values}`: frame numbers a HoD proxy feature draws by. The check (hodmod) refuses a mod whose
feature of that id doesn't state each of these values in its settings, or states another value: the art and the
code that draws it can't drift apart (today's `_glyph_layouts`, generic).

`fallback`: what the kind makes when its ROM is an **optional** source the player hasn't given. Absent: the ROM is
required (an optional source is refused, as today for a kind with `fallback: False`). `{}`: nothing (Arma Custos).
`{"sources", "sprites", "pictures"}`: the mod's own carried art (only `png-pages` sources), written the same way;
each overlay names `res.<source>` ready/absent in `enabled_if` as today. `note` (optional, 1-120 plain characters): what the
no-ROM art is, in the mod's words; the Mod Loader's description of the mod shows it (`resrecipes.fallback_note`,
audit A8). Its outputs may be a subset of the ROM
run's. A recipe with a fallback makes `file:` outputs only (the loader takes a package's files only from a required
source).

## 3. Validation

All in `resrecipes.parse("rom-sprite", p)` (so the Mod Loader's check, the editor and `make_hodmods` refuse the same
things): known keys only; `rom` in the table; source formats for that ROM; paths and names by the same rules as
resources (`[A-Za-z0-9_./-]`, no `..`); offsets inside the ROM size; frame/anim/step references resolvable at run
time (a missing frame is a RecipeError naming the sprite and frame index); ops by name and arity; numbers bounded
(moves ±1024, scale 1/8-8, 1-4096 frames, 1-256 anims); `to` folders `file:data/...` or `package:data/...`; output
names unique across sprites and pictures; carried PNGs only in the fallback. Cost limits: an image over 512 px a side after any op is refused, the ops of one run touch at most 16 M pixels, a
carried PNG is at most 1 MB and is checked as indexed 128x128 before it is decoded. Run-time checks: every part fits its
page, every page index and palette exists, the written sprite reads back, `frame_count` matches.

Limits by design: no code runs from a mod (no traces, no scripts); every output is a new file (`file:` never names
a game file that exists; replacing game art stays the overlay/opd-append's job).

## 4. Our mods as data (golden: same bytes)

The canned recipes in `tools/hodlib/rom_art/` are those params, used by the old kinds' thin wrappers
(`ooe-refectio-art`, `ooe-arma-custos-art`, `cotm-worm-art` keep their names, params and outputs for one release
and run `rom-sprite` with the canned params). `test_romart.py` checks with the player's ROMs (read only, from the
zips in the checkout's root as the other tests) that the generic run gives today's converters' bytes.

**Refectio** (`refectio.json`): source `ooe-sprite` rbc05; `pack.pages` = the texture and its mirror; frames: anim
0 steps 0-5 `only: unflipped, dy: 30` (ring A), anim 0 steps 1-5 `only: flipped, dy: 30` and one `empty` (ring B,
a pose later), anim 1 steps 0-7 (plume), frames 14-19 (flecks: the frames after the plume's), 80 `band_of` frames
(12+k, band b of 10); palette index 1; `settings` = the refectio feature's layout. Fallback: generated art
as carried `png-pages` + 26 `raw` frames + the same 80 bands (`refectio_fallback.json` and the PNGs; the wrapper
keeps calling the old generator, the test checks the carried form is the same bytes).

**Arma Custos** (`arma_custos.json`): `pack: rows`; frames 0-5 twice, `flips: false, trim: true` (the reader
reads the parts' flip from an unused byte, so it never flips: kept for identical bytes), ops `move 0 -cy` (cy, the
ring centre, computed once from frames 2 and 3: a number in the data) then `tilt +75 0.5` (ring A) or `tilt -75
0.5` (ring B); frames 6-8 `trim: true, palette: 1`; palettes 0 and 1 `clear0`. Fallback `{}`.

**Poison Worm** (`cotm_worm.json`): source `cotm-enemy` 50 and a `cotm-sheet` (CotM's explosion); template DLC 04's
Bat (`dlc:04/data/enemy/DLL_FCbat/...`); three sprites (body `p_PWorm.opd`, shot `p_PWormw.opd` with the explosion
frames on palette 1 and 128 animations, soul `p_PWorms.opd` with its own copies of page and palette), `boxes`
inset (2, 1) min 2, moves of 8 / 16 px on the small-worm frames, the module's animations as `anims`; the
Compendium picture as `pictures` (`DLL_PWorm.png`, 384x272 at 3x). The wrapper maps the outputs to the kit and
package exactly as today.

**Cerberus, Skeleton Bomber**: expressible in part, not converted (no golden yet). The Bomber's body and bomb are
`cotm-enemy` frames packed in rows with Legion's template, but its explosion boxes come from per-part blast tables
and its frames are cut to 32 px blocks across several pages (`cotm_bomber_art._pack`): needs a `pack: blocks`
mode. Cerberus composes heads on bodies at a per-frame anchor table and rotates the head through 31 beam angles,
builds beams from ROM tile maps and scales an orb six ways: `rotate`/`scale` ops cover the pixels, but the anchor
table, the beam tile maps and its block-derived hitboxes would need three more frame kinds. Planned when a third
mod needs them; until then those two kinds stay as they are.

**Nathan (body, DSS art)**: not expressible, by design. His DSS art is what the CotM spell code draws: the
converter runs the ROM's ARM code (`cotm_trace`) to record each card combination's draws, then lays them out; the
frame numbers go into the proxy's `nathan-dss.dat`. A data recipe can't run ROM code (section 3). His body sprite
alone (`cotm_nathan.body_sprite`) maps CotM frames onto Simon's DLC sprite by Simon's animation slots and
retargets weapon parts: possible with `rows` + `anims` and a `cotm-player` source format later.

**CotM voice banks, Nathan's banks**: now `rom-sound` data (section 7): `nathan_bank.json` and `cotm_voices.json`,
golden byte for byte (`test_romsound.py`); `cotm-nathan-bank` and `cotm-voice-banks` are thin wrappers for one
release (the voice banks stay kit outputs through the wrapper's names).

## 5. The loader side (unchanged for the player)

The player still picks their ROM in the mod's settings (the gear); the resources block takes the files; the
recipe's capability and the block's source accept the game code. `resrecipes.rom_of(kind, p)` gives a kind's
`{kind, game_code, inputs, fallback}` from its params (the static `KINDS[kind]["rom"]` for the old kinds), and
`hodmod` asks it instead of the table. The run is cached by the same key (params are part of it, and the canned
recipe files are in `CODE_FILES`).

## 6. Not in this step

`pack: blocks`; a `cotm-player` source; other ROM releases; switching cotm-enemies' kit flow
(`cotmkit` runs the old kind names: the wrappers keep it identical); Nathan.

## 7. `rom-sound`: XACT banks from ROM sounds (2026-12-01)

Code `tools/hodlib/romsound.py`, tests `test_romsound.py`.

```json
{"kind": "rom-sound", "output": "VX_ENEMY_X.xwb", "params": {
  "rom": "YR9E", "rate": 22050, "channels": 1, "trim": true, "fade": true,
  "sounds": {"roar": {"format": "sdat-strm", "sdat": "data/sound_data.sdat", "strm": "STRM_EN_WWOLF_OUTV"},
             "hit": {"format": "sdat-wave", "sdat": "data/sound_data.sdat", "swar": "WAVE_SE_00", "wave": 3,
                     "seconds": 2}},
  "banks": [{"name": "VX_ENEMY_X", "twin": {"name": "VXJ_ENEMY_X", "cues": "vxj"}, "to": "package:data/sound/",
             "category": 7, "volume": 110, "peak": 29000,
             "cues": [{"name": "VX_X_ROAR", "sound": "roar", "cut": 3.0}, {"name": "VX_X_HIT", "sound": "hit",
                       "gain_db": -3, "category": 9}]}]}}
```

| source | ROM | keys | decoded as |
| --- | --- | --- | --- |
| `m4a-song` | AAME, every GBA release (13.6), the Double Packs' four | `song` (m4a song number), `seconds` | gba_m4a's render (44.1 kHz stereo), box-averaged to `rate` 44100 / 22050 / 11025 |
| `nes-sound` | NES-CV1-USA, NES-CV2-USA, NES-CV3-USA | `sound` (the game's own sound number, 1 to $54 / $5B / $6C), `seconds` | the game's sound driver on a 6502 and an APU model (`nes_sound.py`, section 14), 44.1 kHz mono, box-averaged to `rate` 44100 / 22050 / 11025 |
| `sdat-strm` | YR9E | `sdat` (ROM path), `strm` (symbol name: OoE's voices are `STRM_SHA_*`, enemy voices `STRM_EN_*`), `seconds` | the stream (PCM8 / PCM16 / IMA-ADPCM, mono or stereo), resampled linearly to `rate` |
| `sdat-wave` | YR9E | `sdat`, `swar` (wave archive symbol), `wave` (index), `seconds` | one SWAV (its loop region played once), resampled |
| `mix` | every ROM | `of`: a list of up to 8 sources of this table, each with `at` (ticks of 1/60 s, 0 to 600; 100 in all) | each decoded as alone (untrimmed), begun at its ticks and added; a DS sound archive's player ends its oldest sound when one more begins than it plays at once (its `INFO` entry); a sum past 16 bits is turned down as a whole. No mix in a mix |
| `pc98-voice` | PC98-RUSTY | `ppl` (`VOICES.PPL`), `ppt` (`VOICES.PPT`), `index` (a voice, 0-71 in Rusty), `seconds` | 4-bit linear PCM, high nibble first, 16 kHz mono (`pc98.pcm4`): the PPT row's bytes of the unpacked PPL; resampled |
| `pc98-pps` | PC98-RUSTY | `pps` (a `.PPS`), `index` (slot 0-13), `seconds` | the same 4-bit PCM, one PPS slot (its tone byte, PMD's drum pitch, not applied); resampled |
| `sotn-sound` | SLUS_00067 | `id` (DRA.BIN sound table id 0x600-0xFFF, a number or "0x..."), `bank` (`common`: DRA.BIN's VAB, slot 0; else a `SERVANT/<bank>.VH/.VB`, slot 2), `seconds` | `sotn_audio.build_clip`: the row (or its script) as SPU register writes, pitch from the disc's own `_spu_note2pitch`, rendered by ps1audio at 44.1 kHz stereo and trimmed 20 ms after the last audible frame; resampled |

The SotN row is a PS1 disc: its "game code" is the disc's volume id `SLUS_00067`, which the resources block's
`ps1-disc` accept names (`volume_id`); `resrecipes._code_key` and `hodmod._disc_source` compare it there. Inputs:
`SLUS_000.67`, `DRA.BIN` and the `SERVANT/` VABs the sounds name (one required `ps1-disc` source).

Steps, per sound: decode (at most `seconds`, 20 s), convert to `rate`/`channels` ((L+R)/2 for mono), `trim` (frames above 12, 4 ms before / 60 ms after, scaled to the rate), `fade` (5 ms linear). Per cue: `cut` (seconds,
then faded again), then the bank's `peak` (one gain so its loudest sample is `peak`) times the cue's `gain_db`,
rounded half to even and clipped. Banks: one wave and one simple cue per cue entry, category (bank default, per cue
override) and the XACT volume byte; a cue with `loop` (`true`: the whole wave; `{"start", "end"}`: sample frames at
`rate` after `cut`, start < end <= the wave's frames; refused in a `cvhd` bank) gets the wave entry's loop region and
a complex sound whose one PlayWave event has loop count 255 (as the game's stage music: `xact.music_soundbank`), and
a bank with any looping cue has its sound bank written by `xact` (`romsound.write_loop_bank`, the names chained as
`sotn_audio.pack_banks`) and checked by reading both banks back; the twin holds the same waves with the cue names `same` or `vxj` (VX_ -> VXJ_: the
game swaps a cue's VX_ for VXJ_ when Japanese voices are on). `to`: `file:data/sound/` (new game files; an overlay
claims each) or `package:data/sound/`.

**Distance** (2026-12-27; read from the game's code and `DHD_Sound.xgs`): the game cuts nothing itself. At a
start `sub_82591D70` pans the sound and sets one of five variables, `CameraMode_01_Small` ... `CmaeraMode_05_All` (index 7-11, the zoom of
now at `0x8291CB80`, written by `sub_82598BB8`), to the distance in pixels from the listener (`0x82930B14`), who stands the zoom's depth before the picture (100, 500, 1000, 2000, 2000), the other four to 0. Only a sound
with the RPC block (flags 2, `cotm_enemy_audio.DISTANCE_RPC`) has their volume curves:

| zoom | full until | -6 / -7 dB (Huge -4) | silent from |
| --- | --- | --- | --- |
| Small | 220 px | 400 | 900 |
| Normal | 360 | 650 | 1600 |
| Big | 1000 | 1650 | 2500 |
| Huge (full-screen view, "Play All SFX" off) | 2100 | 3600 | 4500 |
| All (full-screen view, "Play All SFX" on) | -4 dB at 0, -5 at 2000, -8 from 3000 on: never silent | | |

The distance is set once, when the sound starts. The block costs 4.13 dB at any distance, so `soundbank(near=True)` writes
`near_volume(volume)`: as loud close by as before. `"heard"` (a bank or a cue): `near`, the default but for categories 2-5, 17 and 18,
or `everywhere` (no block). A `cvhd` bank's `volume` is written as it is, as always.

Writer: the shared one (`cotm_nathan_audio.wavebank` + `cotm_enemy_audio.soundbank` / `verify`), which the Enemy
Maker's own sounds (`enemysounds.build_bank`) use too; `romsound.write_bank` wraps the three. A bank with `"layout":
"cvhd"` goes through `sotn_audio.pack_banks` instead (`romsound.write_cvhd_bank`: CVHDmods' layout, one complex cue
per wave with instance limit 1, the game's distance RPC on each sound, 16 hash buckets, the wave bank unpadded after
its last wave), and its cues may carry their own `volume`. Both writers already existed; there is no third.

SotN banks as data (A7, 2026-12-01): `rom_art/shield_rod_bank.json` (15 common sounds, SE_SR_xxxx, category 9,
volume 68) and `familiar_bank.json` (17 sounds, SE_FM_xxxx; servant voices category 30 volume 90, the ghost ring 56),
both `rate` 44100, `channels` 2, `trim`/`fade` false (build_clip has trimmed), layout cvhd: golden byte for byte against
`sotn_audio.shield_rod_bank` / `familiar_bank` (`test_romsound.py`). `sotn-shield-rod-bank` and `sotn-familiar-bank`
are thin wrappers over them for one release.

Limits: 64 sounds, 600 s decoded in all, 8 banks, 256 cues a bank, a bank's .xwb 4 MiB (the game's whole sound heap is
16 MiB; the Mod Loader's sound memory estimate counts installed banks, "Bigger sound memory" raises the heap). Names:
cue and bank names 1-63 `[A-Za-z0-9_]`; a cue name only once across the recipe's banks (the game plays the first
match among loaded banks; a twin may repeat its own bank's). How a script plays a cue: the bank must be loaded (an
enemy module's bank name, or a behaviour script's `hod.sound_bank("data/sound/VX_ENEMY_X.xsb",
"data/sound/VX_ENEMY_X.xwb")`), then `hod.sound("VX_X_ROAR", x, y)` or the module's cue list.
A script's `hod.sound_bank` loads the game's files and `file:` overlays from `D:\data\sound\`; from the proxy after
0.7.3 it also loads a `package:` bank from the one HoD package holding both files (its `DLCnn:` mount;
game-checked 2026-12-05), and `hod.sound` answers false for a cue no loaded bank has. Proxy 0.7.3 and older open only
`D:\data\sound\`: there a script's bank must be `to: "file:data/sound/"` (an overlay per file), since a `package:`
bank fails to open and `hod.sound` still answers true (game-checked 2026-12-05).

Not in this step: loop points (the XWB loop fields and a looping XSB sound are an engine fact not tested in game yet;
a looping CotM sound is `cut`, as Cerberus's laser hum); other ROM releases; a fallback (a sound recipe needs its ROM).

## 8. More kinds and texts (2026-12-01)

- **A4** `character-menu-art` (resrecipes.py, `nathan_menu_art.build(reference_slot=, frame=)`): any character's four
  menu textures from a portrait, laid out like a reference character's (`dlc:NN` or `base`, its menu `slot`), `seat`
  required. Frame: the recorded ten-panel frame for Simon's panel (dlc:15 slot 9: Nathan's bytes, unchanged), else
  a rule over the reference's panel and the base game's five (no stored positions). `nathan-menu-art` runs it
  (golden: `test_character_menu_art.py`).
- **A8** the Mod Loader's text about generated art is
  data: rom-sprite's `fallback.note`, which `refectio.json` (glyphs mod) carries.

## 9. `rom-icon`: item icons from the SotN disc, the CotM ROM and Rusty's disk (A7, 2026-12-01; 9.1, 9.2 2026-12-04)

Code `tools/hodlib/item_icons.py` (parse, rom_spec, outputs, run), tests `test_font_icons.py`.

```json
{"kind": "rom-icon", "output": "icon00_sub.dds", "params": {
  "rom": "SLUS_00067", "sheet": "sub",
  "icons": [{"cell": 81, "relic": 18}, {"cell": 90, "icon": 120, "palette": 5}]}}
```

| key | meaning |
| --- | --- |
| `rom` | `SLUS_00067` (the SotN USA disc's volume id; the only reader so far). Reads `DRA.BIN`; capability `sotn-convert` |
| `sheet` | `item`, `sub`, `armor` or `weapon`: the base sheet `data/gimmick/icon/icon00_<sheet>.dds` (the output; the game's own file, changed) |
| `icons` | 1-8 entries, each `{cell, relic}` (the icon and palette words of relic 0-29's row of DRA.BIN's relic table, +0x8720 + 16n + 8) or `{cell, icon, palette}` (DRA.BIN's 4-bit icon table +0x25324, 0-618; palettes +0x388D4, 0-511); cells 0-127 (`weapon` 0-255, `armor` 0-383: each sheet's own cells, spec v0.54), each once |

Each icon is drawn as `item_icons.sotn_icon` (PS1 15-bit colours to the sheet's A1R5G5B5, colour 0 transparent) and
put with `put_icon`: the same sheet when the cell holds exactly that icon, refused when the cell holds anything else
(so two mods stack; the kind is in `hodmod.COMPOSING_KINDS`). Another disc's icon tables would be another `rom` row.

Why a
generic kind that reads the disc itself: item-icon-art is a game-only kind (no dump), and changing whether a kind reads
a dump by its params would touch every `is_game` caller. A recipe output feeding another recipe is a loader feature
nobody has built. rom-icon is the same shape as rom-sprite and rom-sound.

Golden: `rom_art/sotn_card_icon.json` (relic 18 into cell 81 of sub) gives `item_icons.with_card_icon`'s bytes, on a
synthetic sheet and disc and on the real ones. `sotn-card-icon` is a thin wrapper over it for one release.
`with_card_icon` also checked that relics 18-22 share one icon (a USA-disc check); the generic run relies on the
resources block's sha256 pins instead.


### 9.1 Circle of the Moon and Rusty (PC-98) (2026-12-04)

`rom` `AAME` (CotM USA ROM, `gba-rom`, capability `cotm-convert`, reads the whole ROM as `rom-sprite` does and is
held to the same SHA-1 by `cotm_gfx.check_rom`) and `PC98-RUSTY` (`pc98-hdi`, `pc98-convert`, reads the files its
icons name). Code `item_icons._icon_cotm`, `cotm_icon`, `_icon_pc98`, `pc98_icon`; tests `test_rom_icons.py`.

| `rom` | icon keys | drawn as |
| --- | --- | --- |
| `AAME` | `cell`, `parts`, `tiles`, `tiles_size`, `palette`, optional `tile_base` (default 0), `lz77` (default false) | the part records from `parts` to the first with flag bit 0 (at most 16), each baked with its flips (`cotm_gfx.baked`) from the tiles (raw `tiles_size` bytes, or BIOS LZ77) loaded at VRAM tile `tile_base`, in the palette at `palette`; at most 16x16, centred |
| `PC98-RUSTY` | `cell`, `tbl`, `rgb`, `frame`, optional `dat`, `crop` `[x0, x1]`, `size` `[w, h]` | `pc98.Sheet` frame `frame` (unmasked pixels clear) in the `.RGB`'s colours (`c * 17`), columns `x0`-`x1` kept, then nearest-neighbour to `w` x `h` as Pillow's `Image.NEAREST` (`item_icons._taps`: the step added in doubles, so 16 to 15 rows takes row 7, not 8); at most 16x16, centred |

Two icons as data (the original mods' `mods/nathan/tools/nathan_card_icons.py` `drop_sprite` and
`mods/rusty/tools/rusty_subweapons.py` `icon_images`, read for the addresses and the method, not run):

```json
{"kind": "rom-icon", "output": "icon00_sub.dds", "params": {"rom": "AAME", "sheet": "sub", "icons": [
  {"cell": 80, "parts": "0x454140", "tiles": "0x4548A4", "tiles_size": 7104, "tile_base": 768, "palette": "0x453EC0"}]}}
{"kind": "rom-icon", "output": "icon00_sub.dds", "params": {"rom": "PC98-RUSTY", "sheet": "sub", "icons": [
  {"cell": 48, "tbl": "PAGE2.TBL", "rgb": "BG1.RGB", "frame": 9, "crop": [6, 26], "size": [16, 15]},
  {"cell": 49, "tbl": "PAGE2.TBL", "rgb": "BG1.RGB", "frame": 8, "crop": [6, 26], "size": [16, 15]},
  {"cell": 50, "tbl": "PAGE2.TBL", "rgb": "BG1.RGB", "frame": 6, "crop": [6, 26], "size": [16, 15]},
  {"cell": 51, "tbl": "PAGE2.TBL", "rgb": "BG1.RGB", "frame": 7, "crop": [6, 26], "size": [16, 15]}]}}
```

Checked on real images (2026-12-04): the CotM ROM (SHA-1 d661b01e..., the one `cotm_gfx` pins) holds the card's
two 8x16 part records at 0x454140/0x454148 (the second ends the frame), the sheet the game DMAs from 0x084548A4 to
object VRAM 0x06016000 (tile 768, 0x1BC0 bytes; the copies at ROM 0xD1CC and 0x62928) and palette 0x08453EC0 loaded
to object palette 1 (0x62940). Nathan's card and Rusty's four pickups (the English-patch disk, 46 OkuMen v1.0.3) come
out with the same visible pixels as the original mods' steps; empty cells differ only in the colour bits behind alpha 0, which
`put_icon` clears as it always has. Cells 48-51 and 80 are free in the base sub sheet. Not tried: the Japanese Rusty
disk, and the icons in the game.

### 9.2 More than one icon recipe on a sheet (2026-12-04)

`item-icon-art` takes up to 8 drawings (`item_icon.png` + `cell`, `item_icon2.png` + `cell2` ... `item_icon8.png` +
`cell8`, in order, every cell different; cells as `rom-icon`'s: item and sub 0-127, weapon 0-255, armor 0-383). One mod may also have several overlays of `hodmod.CHAINING_KINDS`
(`item-icon-art`, `rom-icon`, `sotn-card-icon`) on one sheet: the loader runs each later one on the sheet as the one
before it left it (`_resource_run`'s `base`), instead of refusing "made twice by this mod". Its `expect_sha256` is
that sheet's. A chain stops at any other overlay of the file, and every other resource recipe still makes a file only
once per mod.

### 9.3 Icons that move, and rows that follow them (2026-12-05, the icon merge as built)

An icon with an id (`rom-icon` icon `"id"`; `item-icon-art` `"id"`, `"id2"` ... `"id8"`) whose cell holds a different
drawing goes into the next free cell after it on that sheet (`item_icons.place_icons`; cells the recipe names for its
other icons are skipped). The run says where each went in an extra output, `icon00_<sheet>.cells.json` (output kind
`"cells"`, never served). hodmod's `_overlays` collects these per mod (`plan["icon_cells"]`), and `{"icon": id}`
references take them: in table-edit params at the overlay (tested with the declared cell first, the pins unchanged),
in `item_slots` `set` values at the loader's item step (`hodmods.item_step`, from each mod's plan). Mods run in load
order, so the same enabled set always gives the same cells. Behaviour API spec "Item icon merge, as built" says what
of v0.21 G this replaces and what is left out.

### 9.4 The DS games: Dawn of Sorrow, Portrait of Ruin, Order of Ecclesia (2026-12-06)

`rom` `ACVE`, `ACVJ` (Dawn of Sorrow USA, Japan Rev 1), `ACBE`, `ACBJ` (Portrait of Ruin USA, Japan Rev 0 and Rev 1),
`YR9E`, `YR9J`, `YR9K` (Order of Ecclesia USA, Japan, Korea): `nds-rom`, the games' capabilities (`dos-convert`,
`por-convert`, `ooe-convert`), the files read by romart's keys as `ds-sprite` reads them. Code
`item_icons._icon_nds`, `nds_icon`, `DS_ITEM_ICONS`; tests `tools/hodlib/test_rom_icons_ds.py`.

| icon keys | drawn as |
| --- | --- |
| `cell`, `pages` (1-8 ROM files, the item pages in order), `palettes` (the palette list's RAM address), `code` (`"arm9"` or the overlay number holding it), `icon` (0 to 64 a page - 1), `palette` | icon `icon` (page `icon // 64`, 8 to a row) of the item pages, each 128x128 4-bit pixels in 8x8 tiles, 16 tiles a row, low nibble first (not the linear layout of the sprite pages); colours from row `palette` of the list (u8 0, u8 ?, u8 rows, u8 0, then rows of 16 BGR555 colours; a header that is not this, or a palette past its rows, is refused); colour 0 transparent; 16x16, the whole cell |

**Found on the player's own ROMs (2026-12-06):** the item pages are `sc/f_item0`-`2.dat` (Dawn of Sorrow, 3 pages)
and `sc/f_item00`-`05.dat` (Portrait of Ruin and Order of Ecclesia, 6 pages), 0x2000 bytes each, and the same bytes
in every release. The palette lists were found by scoring every list in the code against the item tables' icons
(the list that darkens the icons' outlines), then checked by drawing each USA consumable table and DoS's weapons
by eye; each list's bytes are found once in each other release's code:

| code | palette list (RAM) | in | palettes | item table (first consumable, arm9) | icon word |
| --- | --- | --- | --- | --- | --- |
| `ACVE` | 0x022C4684 | overlay 4 | 3 | 0x0209BA68, 16 bytes a row (weapons 0x0209C368, 28) | icon \| palette << 8 |
| `ACVJ` Rev 1 | 0x022C3724 | overlay 4 | 3 | | |
| `ACBE` | 0x022C2B14 | overlay 7 | 3 | 0x020E2724, 12 bytes a row | icon \| palette << 11 |
| `ACBJ` Rev 0 / Rev 1 | 0x022C23B4 / 0x022B58D0 | overlay 7 | 3 | | |
| `YR9E` | 0x020D177C | arm9 | 16 | 0x020F04C8, 12 bytes a row (item id 0x75 first) | icon \| palette << 11 |
| `YR9J`, `YR9K` | 0x020D17EC, 0x020D1A20 | arm9 | 16 | | |

The icon word is the item row's u16 at +2. The Potion is icon 0x50 palette 0 in Dawn of Sorrow and Portrait of Ruin
(the same pixels) and icon 0x10 palette 6 in Order of Ecclesia. A recipe for a Japanese release names that release's
list address (the resources block's sha256 pins tell Portrait of Ruin's two Japanese revisions apart). Dawn of
Sorrow Japan Rev 0 has no addresses here (not dumped). The Mod Loader's Art & Sounds page lists every icon that draws
something (palette 0) for a release in `DS_ITEM_ICONS` (`artbrowse._find_ds_icons`). Example:

```json
{"kind": "rom-icon", "output": "icon00_sub.dds", "params": {"rom": "YR9E", "sheet": "sub", "icons": [
  {"cell": 100, "pages": ["sc/f_item00.dat", "sc/f_item01.dat", "sc/f_item02.dat", "sc/f_item03.dat",
   "sc/f_item04.dat", "sc/f_item05.dat"], "palettes": "0x020D177C", "code": "arm9", "icon": 16, "palette": 6}]}}
```

Not tried: the icons in the game; the glyph icons (Order of Ecclesia's
32x32 glyph pages) and the souls' icons are not item icons and are not read.

## 10. What stays a named SotN kind (2026-12-01)

- **`sotn-familiar-art`, `sotn-shield-spells`**: they trace the disc's own code (sotn_trace) to lay the art out. A data
  recipe can't run disc code (section 3), and K7 retires both kinds (audit C3). They are not generalised. The Lua
  Familiars still need their frame map, so `sotn-familiar-art` takes `{"behaviour": true}`. That run makes the same
  sprites and `art.json` (`sotn_familiars.art_json` of the run's own familiars.dat, checked against its P_ARU_00.OPD as
  before) instead of familiars.dat. `resrecipes.output` gives `("data", "art.json")`, a behaviour data file
  (`hodmod.BEHAVIOUR_OUTPUTS`, the Mod Loader's side of audit C3). A behaviour block names it as `"data": {"art":
  {"build": {"kind": "sotn-familiar-art", "params": {"behaviour": true}, "output": "art.json"}, "sha256": ...}}`, so no
  .hodmod carries art made from the builder's disc. The `{}` run is unchanged (the shipped Familiars v6 claims all of
  its outputs). Golden: the same sprites and `art_json(familiars.dat)` on the real disc (`test_familiars_mod.py`).
  `make_hodmods.py --familiars-lua` builds the Lua Familiars that way (`FAMILIARS_ART_BUILD`): its sotn-familiar-art
  overlays come from the `{"behaviour": true}` run and its `data.art` names that run's art.json by recipe, so the .hodmod
  carries only main.lua, settings.json and the card drawing. The art.json is byte for byte the file the build carried
  before (golden on the real disc).
- **`sotn-rod-sprite`** becomes data: `rom-weapon` (section 11) with `rom_art/shield_rod_sprite.json`.

## 11. `rom-weapon`: a SotN weapon slot as a HoD weapon sprite (A7, 2026-12-01)

Code `tools/hodlib/romweapon.py`, tests `test_romweapon.py`.

```json
{"kind": "rom-weapon", "output": "P_ARSW1B.OPD", "params": {
  "rom": "SLUS_00067", "slot": 7, "animations": "0x8017AC28", "count": 1,
  "template": "opd/weapon/ar/P_ARSW04.OPD", "palette": "C_ARSW03.COL", "page_header": "opd/weapon/ar/T_ARSW03.CSR",
  "sprite_id": 27, "package": 2}}
```

| key | meaning |
| --- | --- |
| `slot` | BIN/WEAPON0.BIN slot 0-63 (0x7000 bytes each: 0x4000 of 4-bit graphics, then the overlay code loaded at 0x8017A000) |
| `animations`, `count` | the slot's WeaponAnimation records (16 bytes each, an address in the overlay's code) and how many (1-8): each record's palette offset, seven pose lists and hitbox table |
| `template` | a game sprite (`opd/...` under data/ or `dlc:NN/data/...`) whose frame head, animation heads and step tails the output takes (HoD's own club sprites are the model: the Mace for the rod) |
| `palette` | optional: the palette name the template must name (the output draws with it: no .col is written) |
| `page_header` | a game .csr whose 0x230-byte header the pages take |
| `sprite_id`, `package` | names P_ARSW<id>.OPD, T_ARSW<id>.CSR (T_ARSW<id>B.CSR when the parts use the sheet's right half); in `dlc:NN/data/opd/weapon/ar/` (the package whose weapon table holds the weapon's row: the game looks a DLC weapon's sprite up there) or, without `package`, the base `data/opd/weapon/ar/`. All new files |

The conversion is `sotn_sprites.convert_weapon`, the rules HoD used for its own SotN clubs: SotN
frame n -> HoD frame n - 1, parts moved by (32, 31) in reverse order, clut + the slot's palette offset, flag bit 1 ->
flip, hitbox (cx, cy, w, h) -> (cx + 32 - w, cy + 31 - h, 2w, 2h), pose list i + 1 -> animation i. `validate_clubs`
rebuilds HoD's Mace, Holy Rod and Moon Rod from their slots by the same rules. WEAPON0.BIN is checked against the USA
release's SHA-1 (`sotn_sprites.check_disc`).

Why not a `rom-sprite` source format: rom-sprite writes its own palette and pages with a fixed folder rule
(`file:data/opd|enemy/...`), takes frames one by one and builds animations from a step list. A SotN weapon keeps the
template's palette, goes into an official DLC's folder, and takes all its frames, hitboxes and animations from the
slot's pose lists. As a rom-sprite mode it would have been a second writer inside rom-sprite, so it is its own small
kind.

Golden: `shield_rod_sprite.json` plus the old kind's `sprite_id`/`package` gives `sotn_sprites.rod_sprite`'s bytes
(`test_romweapon.py`, real disc and dev game). `sotn-rod-sprite` is a thin wrapper for one release: its params stay
`{sprite_id, package}` and the rest comes from the canned file (`resrecipes.CANNED_WEAPON`).

## 12. `ds-sprite`: Dawn of Sorrow and Portrait of Ruin (2026-12-04)

A tester asked for Dawn of Sorrow art (the Hippogryph soul's high jump; "Gryphon" in the request). DoS (`ACVE`) and
PoR (`ACBE`), USA releases, join `YR9E` as `nds-rom` games: `rom-sprite` source format `ds-sprite`, `rom-sound`'s
`sdat-strm` / `sdat-wave`, capabilities `dos-convert` / `por-convert` (one per game, as the loader names the player's
ROM per game). `ds-sprite` also works on `YR9E`; `ooe-sprite` stays as it is. `rom-icon` was not extended then (done 2026-12-06,
section 9.4).

**The engine (DSVEdit's format notes as hints, checked on OoE's ROM):** all three games share the sprite structures.
A frame is 12 bytes (u16 ?, u8 hitboxes, u8 parts, u32 first hitbox, u32 first part), a part 16 (s16 x, y, u16 u, v,
w, h, u8 page, u8 flip: bit 1 x, bit 0 y, u8 palette, u8 ?), an animation 8 (u32 steps, u32 first step), a step 8
(u16 frame, u16 ticks, u32 ?). A sprite is either an `so/` file (u32 `0xBEEFF00D`, then u32 offsets: parts, hitboxes,
frames, frame delays, animations, two unused, the footer, then u32 frames, u32 animations; offsets in frames and
animations count from their lists) or kept in the game's code at a RAM address (u16 frames, u16 animations, u32 frame
list, u32 animation list; every pointer a RAM address). Pages are plain files (`sc/`, `sc2/`), 4-bit, low nibble
first: 128x128 (0x2000 bytes) or 256x256 (0x8000, which takes four page numbers, as the game counts them); 0x4000 and
0x10000 are 8-bit (256-colour) pages, refused. A palette list is u8 0, u8 ?, u8 rows, u8 0, then rows x 16 BGR555
colours. The arm9 and the overlays are not compressed (no OoE overlay has the compressed flag; one that has it is
refused).

**Source:** `{"format": "ds-sprite", "sprite": "so/p_x.dat" | {"ram": A} | {"ptr": A}, "pages": [up to 64 files, in
the sprite's page order], "palettes": {"ram": A} | {"ptr": A} | {"at", "size", "skip"}, "code": ["arm9", <overlay
numbers>]}`. `ptr` reads a u32 at A (a game table's field, as DSVEdit's player list: GFX list +0, sprite +4, palette
+8). `code` is needed exactly when something is given by RAM; each listed block is placed at its RAM address (the
header's arm9 address at 0x28, the overlay table's), and two that share RAM are refused. Frames take `frame` or
`anim` + `step`; pack rows only (pack pages stays `ooe-sprite`'s). A part's own palette byte is not followed: the
sprite's `palettes` entry (`{"src", "index"}`) picks one palette for the frame.

**Inputs:** the `so/` file and pages by path; a palette range by `{offset, size}`; for `code`, the header range
(`{offset 0, size 512}`) with `ftc/arm9.bin`, and `ftc/arm9_overlay_table.bin` with `ftc/overlay9_<n>` per overlay.
These `ftc/` names (DSVEdit's) are files `hodlib/dumps.NdsRom` serves from the header, the overlay table and the
FAT; a real file of the same name wins.

**`tools/ds_sprite_info.py` (the author's side):** reads the author's own ROM; `--player <name>` follows the player
table (DSVEdit's USA addresses) to the sprite, the GFX list's pages (wrapper -> asset list -> file) and the palette
list, finds which code holds each address (the arm9 and the overlays the game keeps loaded), prints the source and the
resources files with sha256, lists an animation (`--anim`), draws its frames (`--png`) and writes a hodmod fragment
(`--recipe`, `--name` up to 5 characters: `c_<name>.col` must fit the template's 11-character palette slot). PoR and
OoE players name their files by asset index (+0x12 sprite) when the sprite pointer is a buffer filled at run time. On
DoS, a sprite pointer that is neither an asset nor in the code stops with the entry's file-name field shown: name the
sprite with `--sprite`.

**Checked** (`tools/hodlib/test_ds_sprite.py`): synthetic (file, RAM and pointer sprites give the same frames; 128
and 256 pages; refusals) and on OoE's ROM: `so/p_rbc05`/`p_rbc09` read as `ooe-sprite` does, `arma_custos.json` with a
`ds-sprite` source makes the same files byte for byte, every `so/` file parses, the common sprite in the arm9 (RAM)
draws its candle and money bag in the right colours, and the helper's Shanoa fragment parses as a hodmod and runs.
**On the real ROMs (2026-12-05, the player's own dumps):** DSVEdit's USA addresses hold, but one: Portrait of Ruin's
Richter entry is 0x0221E954 (the table's 0x58 stride), not 0x0221E950; his pages are in the code, which the helper
refuses. Every player is an `so/` file, found through the asset list (DoS) or the entry's asset index (PoR, OoE):
Soma `so/p_soma.dat` (402 frames, 101 animations, pages `sc/f_soma00`-`4a`, palette list 0x022BBBCC in overlay 4;
animation 10, frames 164-175, is the Hippogryph spin), Jonathan `so/p_tpm.dat` (424 frames, 80 animations, pages
`sc2/f_tpm00`-`16`, palette list 0x022C7948 in overlay 7; animation 1 is his walk). The `.sdat` paths: DoS
`sound_data.sdat`, PoR `snddat/sound_data.sdat` (with `ds_data_hed.sdat`, `ds_data_vow.sdat`), OoE
`data/sound_data.sdat`.

**Other releases** (`ds_sprite_info.RELEASES`; `romart.ROMS` and `romsound.ROMS` rows with the USA game's
capability): Dawn of Sorrow Japan Rev 1 `ACVJ`, Portrait of Ruin Japan `ACBJ` (Rev 0 and Rev 1 share the code; the
header's revision, byte 0x1E, picks the addresses), Order of Ecclesia Japan `YR9J` and Korea `YR9K`; any other release
or revision (DoS Japan Rev 0) is refused with the list. Their `so/`, `sc/`, `sc2/` and `.sdat` files are the USA ones
byte for byte (a few menu-text pages aside); only the code moves:

| code | asset list (start, end) | player table (first entry) | overlays |
| --- | --- | --- | --- |
| `ACVJ` Rev 1 | 0x0208CC6C, 0x02099FD4 | 0x0222D524 | 0-5 |
| `ACBJ` Rev 0 | 0x020CDB7C, 0x020DF19C | 0x0221E834 | 0, 5-8 |
| `ACBJ` Rev 1 | 0x020C237C, 0x020D399C | 0x02217F1C | 0, 5-8 |
| `YR9J` | 0x020DA694, 0x020EE3B4 | 0x020D939C | 21 (the USA's 22) |
| `YR9K` | 0x020DA8D4, 0x020EE5F4 | 0x020D95DC | 21 |

Found from the USA releases: each player's palette list's bytes in the release's code, the entry pointing at it
(+8), the asset list by its first name. Every player of every release reads the same frames, pages and palettes as the
USA one, and a recipe made from either gives the same files byte for byte. A recipe still names its release: its RAM
(and ROM-range) addresses and the code file's sha256 are that release's, and `--recipe`'s accept entry pins the code
file the recipe reads (so Rev 0 and Rev 1 are told apart). OoE's `ooe-sprite` palette ranges move too (Arma Custos's
0xDA14C is 0xDA1BC on `YR9J`, 0xDA3F0 on `YR9K`), so the named Refectio / Arma Custos kinds stay USA-only.

**Game-checked (2026-12-05):** host test characters whose body art is a `rom-sprite` package make: Soma's spin
(`ds-sprite`, DoS) on the Julius host, Jonathan's walk (`ds-sprite`, PoR) on the Jonathan host and Arma Custos's 15
frames (`ooe-sprite`, OoE) on the Shanoa host all showed in chapter 1; then the same mods with the files taken from
the Japanese dumps (`ACVJ`, `ACBJ` Rev 1, `YR9J`): the loader made byte-identical files and Soma showed the same.
Template paths of the base game have no `data/` (`opd/player/tpm/P_TPM.OPD`; with it the loader says
`data/data/... is missing`).

## 13. GBA: Harmony of Dissonance, Aria of Sorrow and the other regions (2026-12-04)

The ROM art works with the other GBA Castlevania games too. Code
`tools/hodlib/gba_art.py` (the releases, the readers), `romart.py` (sources `gba-sprite`, `gba-cells`), `item_icons.py`
(`rom-icon`), `romsound.py` (`m4a-song`); tests `tools/hodlib/test_gba_art.py`; example recipes for every release
`tools/hodlib/rom_art/gba_examples.json` (Juste, Soma, one item icon each).

### 13.1 The releases

Every dump was compared byte for byte with its USA release and pinned by SHA-1 (`gba_art.RELEASES`):

| code | release | read as | capability |
| --- | --- | --- | --- |
| `AAME` | Circle of the Moon (USA) | its own recipes (sections 2, 9.1) | `cotm-convert` |
| `AAMP` | Circle of the Moon (Europe) | `AAME`'s recipes: it keeps the USA offsets for everything between 0xBEB15 and 0x636512 (all the art) except 11 pointer words; the code below and the text from 0x636512 on (0x4C lower) differ | `cotm-convert` |
| `ACHE` | Harmony of Dissonance (USA) | its own recipes | `hodis-convert` |
| `ACHP` | Harmony of Dissonance (Europe) | `ACHE`'s recipes: it differs only in the header, three code words and 558 bytes at 0x163984 | `hodis-convert` |
| `ACHJ` | Castlevania: Byakuya no Concerto (Japan) | its own recipes (every offset moved) | `hodis-convert` |
| `A2CE`, `A2CP`, `A2CJ` | Aria of Sorrow (USA, Europe), Akatsuki no Minuet (Japan) | each its own recipes (the European ROM's offsets move by 0x14 and more, the Japanese one's further) | `aos-convert` |
| `BXKE-ACH`, `BXKP-ACH` | Castlevania Double Pack (USA, Europe): Harmony of Dissonance | its own recipes: the 16 MB cart (game code `BXKE` / `BXKP`) holds the USA release's data 0x7FB20 higher, its pointers moved with it | `hodis-convert` |
| `BXKE-A2C`, `BXKP-A2C` | Castlevania Double Pack (USA, Europe): Aria of Sorrow | its own recipes: the USA (`BXKE`) or European (`BXKP`) release's data, moved in pieces | `aos-convert` |
| `AAMJ` | Circle of the Moon (Japan) | refused by name: no copy was at hand to find its offsets | |

**A European ROM on a USA recipe.** The recipe names the USA code (`"rom": "AAME"` or `"ACHE"`); the resources block's
`gba-rom` source accepts `AAMP` / `ACHP` as well (or only), each variant with its whole-ROM sha256, and the
`{offset 0, size 8388608}` file's sha256 per variant (section 8 of the reference). `rom_spec` gives `game_codes`
(`gba_art.codes`), which `resrecipes.source_of` and `hodmod._disc_source` match. At run time `gba_art.release` reads the
ROM's game code (one of `game_codes`) and checks that release's SHA-1; the offsets a recipe names itself (a sheet's
parts, tiles and palette, a source's sprite, pages, graphics list, palettes and animation list, an icon's pages and
palettes) are refused where the European ROM differs (`gba_art.check_range`, naming both releases). Data reached
through the ROM's own pointers needs no check: the European ROM's pointers lead to its own copy. Checked on the real
dumps: the Poison Worm (`cotm_worm.json`, an enemy and a sheet), Nathan's card icon, all 128 `cotm-enemy` indexes and an
m4a song come out of `AAMP` with the bytes `AAME` gives. The named CotM kinds (`cotm-nathan-art` and the rest) trace the
USA ROM's code and stay USA only (`cotm_gfx.check_rom`).

Another region (`ACHJ`, the Aria releases) is its own game code with its own offsets; one recipe can't serve two of
them, so a mod that wants both makes one per release.

**The Double Pack** is one 16 MB cart with both games, laid out anew. Each game on it is a release of its own: the
recipe names `BXKE-ACH` (its Harmony of Dissonance), `BXKE-A2C` (its Aria of Sorrow), or `BXKP-` for the European
cart. The dump's game code stays the cart's (`BXKE` / `BXKP`): the resources block's `gba-rom` source accepts that
code with the cart's sha256, and its file is the whole ROM, `{offset 0, size 16777216}` (`rom_spec` gives
`game_codes` `["BXKE"]`, `gba_art.header`). A single release's recipe given the Double Pack is refused with the codes to
use. `rom-sound` reads each game's own m4a engine on the cart (13.6).

### 13.2 The engine's formats (Harmony of Dissonance and Aria of Sorrow)

DSVEdit's notes (its `hod_constants.rb`, `aos_constants.rb`, `sprite.rb`) were the hints; every structure was checked
on the dumps by drawing it:

- **Graphics page:** 4 bytes (u8 kind: 0 raw, 1 LZ77 at the u32 after the header; u8 bits a pixel, 4 read, 8 refused;
  u8 ?; u8 size in 512-byte blocks), then 4-bit tiles, 16 to a row (128 pixels wide). A part reads from the tile its
  `u`, `v` fall in (rounded down to 8).
  What LZ77 data unpacks to begins with 4 such bytes of its own (0, bits, u16 bytes of tiles): skipped since 2026-12-27; before, every tile was drawn one row off.
  All 351 packed pages of the USA Harmony of Dissonance and all 342 of the USA Aria of Sorrow have them.
- **Graphics list:** u8 ?, u8 count, u8 ?, u8 ?, then count u32 pointers to pages.
- **Palette list:** u8 0, u8 ?, u8 rows, u8 0, then rows x 16 BGR555 colours.
- **Sprite:** HoD: u16 frames, u16 ?, u32 frame list, u32 first animation; it has no animation list (the game's code
  names each animation), so a recipe gives the list it reads (`anims`; the player table's animation pointer). AoS: u16
  frames, u16 animations, u32 frame list, u32 first animation, u32 animation list (u32 pointers).
- **Frame:** HoD 12 bytes (u16 parts at +4, u32 first part at +8); AoS 16 bytes (u8 parts at +5, u32 first part at +12).
  **Part:** 12 bytes: s8 x, s8 y, u16 ?, u8 u, v, u8 w, h, u8 OBJ size/shape, u8 page, u8 flips (bit 1 x, bit 0 y),
  u8 ?. Earlier parts are drawn on top.
- **Animation:** u16 steps, u16 step kind, then the steps: kind 1 four bytes (u8 frame, u8 ticks), kind 2 eight and
  kind 3 twelve (u16 frame, u16 ticks, then boxes). Kind 0 (another layout, DSVEdit doesn't read it either) is refused.
- **Item icons:** 16x16, 64 to a page (8 to a row), in the item palette list. An item row's icon word: the low byte is
  the icon number plus 1; the high byte the palette (Aria of Sorrow's plus 4: its list loads at object palette 4).

**Soma** is not drawn as other sprites are: his sprite has one frame (two 64x32 parts) and the game copies each pose's
tiles into it as he moves. His graphics list holds 37 pages of 8 KB (128x128), four 64x64 poses a page (left to
right, top to bottom: his run animation steps through them smoothly in that order), 148 poses; his animations' steps
name poses. `gba-cells` reads that layout.

### 13.3 `rom-sprite` sources

| format | keys | frames are |
| --- | --- | --- |
| `gba-sprite` | `sprite`, `gfx_list` (or `pages`: a list of 1-64 page offsets), `palettes` (a palette list), optional `anims` `{at, count}` (a list of u32 animation pointers; needed for HoD's `anim`/`step`, AoS reads its sprite's own list when it is absent) | the sprite's frames (`frame` n or `anim` + `step`) |
| `gba-cells` | `gfx_list` or `pages`, `palettes`, `cell` `[w, h]` (multiples of 8, w dividing 128), optional `origin` `[x, y]` (where the cell's top left corner is drawn; default the bottom centre), optional `anims` | cell n (each page's cells left to right, top to bottom, page after page) |

Offsets are ROM offsets (numbers or `"0x..."`). Palettes: `{"src", "index"}` picks a row of the list. Pack `rows` only.

### 13.4 `rom-icon`

`"rom"` one of `ACHE`, `ACHJ`, `A2CE`, `A2CP`, `A2CJ`, `BXKE-ACH`, `BXKE-A2C`, `BXKP-ACH`, `BXKP-A2C` (`ACHE`'s
recipes run on `ACHP` too); icon keys `cell`, `pages`
(1-8 page offsets), `palettes` (the palette list), `icon`, `palette`. `AAME`'s icons (9.1) run on `AAMP`.

### 13.5 Offsets per release (in `gba_examples.json`)

| release | Juste / Soma source | item icon pages, palettes |
| --- | --- | --- |
| `ACHE` (and `ACHP`) | `gba-sprite` sprite 0x132990, gfx_list 0xE1B80, palettes 0x124104 (row 0), anims at 0x4B1AD0, 52 (the player table at 0xE1FFC) | 0xE8A04, 0xEAA08, 0xECA0C, 0xEEA10; 0x124104 |
| `ACHJ` | sprite 0x12A0A0, gfx_list 0xD9290, palettes 0x11B814, anims at 0x4B2330, 52 (player table 0xD970C) | 0xE0114, 0xE2118, 0xE411C, 0xE6120; 0x11B814 |
| `A2CE` | `gba-cells` gfx_list 0xE11D4, palettes 0x2097D4, cell [64, 64], origin [-32, -47], anims at 0x639660, 83 (his sprite 0xE11C4) | 0x1C5E00, 0x1C7E04, 0x1C9E08; 0x2099FC |
| `A2CP` | gfx_list 0xE11E8, palettes 0x2097E8, anims at 0x6396B8, 83 (sprite 0xE11D8) | 0x1C5E14, 0x1C7E18, 0x1C9E1C; 0x209A10 |
| `A2CJ` | gfx_list 0xDF71C, palettes 0x1CF8A0, anims at 0x5FD67C, 83 (sprite 0xDF70C) | 0x1A0CD4, 0x1A2CD8, 0x1A4CDC; 0x1CFAC8 |
| `BXKE-ACH`, `BXKP-ACH` | sprite 0x1B24B0, gfx_list 0x1616A0, palettes 0x1A3C24, anims at 0x5315F0, 52 (`ACHE`'s + 0x7FB20) | 0x168524, 0x16A528, 0x16C52C, 0x16E530; 0x1A3C24 |
| `BXKE-A2C` | gfx_list 0x8E10D4, palettes 0xA26980, anims at 0xE4FE70, 83 | 0x9C9D30, 0x9CBD34, 0x9CDD38; 0xA26BA8 |
| `BXKP-A2C` | gfx_list 0x8E10E8, palettes 0xA26994, anims at 0xE4FEC8, 83 | 0x9C9D44, 0x9CBD48, 0x9CDD4C; 0xA26BBC |

Found from the USA offsets (DSVEdit's) by finding the same data in each release and the pointers to it (on the
Double Packs: each structure rebuilt with the cart's pointers and found; Soma's graphics list and the animation list are
there twice, as in the single releases, and the copy of the same rank is the one), then checked:
every release gives the same frames, animation steps, palettes and icons as its USA release, and the example recipes
the same files byte for byte. Examples: Juste (idle and twelve run frames), Soma (idle and his 17-step run), the Fire
Book (HoD spellbook 0: icon 87, palette 2) and the Short Sword (Aria weapon 0: icon 64, palette 2).

### 13.6 `rom-sound`

`m4a-song` reads every GBA release: Harmony of Dissonance and Aria of Sorrow play through the same m4a engine, which
`gba_m4a.find_engine` finds by its signature (song tables: ACHE/ACHP 0x81A6B5C and ACHJ 0x819E1DC, 413 songs; A2CE
0x827CD38, A2CP 0x827CD4C, A2CJ 0x8248C9C, 495; AAME/AAMP 0x8106E38, 455).

**The Double Packs** (2026-12-05) hold two engines, one per game: Harmony of Dissonance's signature at 0x13BE0C (both
carts), Aria of Sorrow's at 0x8D9278 (`BXKE`) or 0x8D928C (`BXKP`). A Double Pack release's recipe (`BXKE-ACH` ...)
reads the whole 16 MB cart and searches from its game's half (`romsound.ROMS` `m4a_from`: 0 for `-ACH`, 8 MB for
`-A2C`, `gba_m4a.find_engine(rom, start)`); the engine found must have that game's song count (413 or 495), else the
run is refused. Checked on both carts (`test_nes_sound.py`): songs 1, 120, 300 and the last of each game come out
sample for sample as the single release's (`ACHE`; `A2CE` for `BXKE-A2C`, `A2CP` for `BXKP-A2C`).

### 13.7 Checked, not checked

Offline (`test_gba_art.py`): synthetic pages, lists, palettes, both sprite layouts, animation kinds, cells, the
refusals (a modified ROM, the Double Pack for a single release's recipe, an 8 MB file with a Double Pack's code, the
other cart, the Japanese CotM, another game, a USA recipe's own offset where the European ROM differs); on the real dumps every example on every release it runs on, and the CotM cross-checks of 13.1. Not
checked: 8-bit pages, animation step kind 0, and sound
banks made from HoD or AoS songs.

## 14. `nes-sprite`: the Castlevania NES games (2026-12-04)

The three USA Castlevania NES games. They join the ROM-art system as `nes-rom`
dumps (`hodlib/dumps.NesRom`), with the `rom-sprite` source format `nes-sprite` (`hodlib/nes_gfx.py`) and NES icons in
`rom-icon`. Capabilities: `cv1-convert`, `cv2-convert`, `cv3-convert`.

**The releases.** An iNES file has no game code, so `dumps.NES_GAMES` names a known release by the SHA-1 of its
body. The body is the PRG then the CHR; the 16-byte header and any 512-byte trainer are not counted. A re-headered
copy therefore reads the same.

| code | game | body | mapper |
| --- | --- | --- | --- |
| `NES-CV1-USA` | Castlevania (USA, Rev A) | 0x20000 | 2 (UxROM), CHR-RAM |
| `NES-CV2-USA` | Castlevania II: Simon's Quest (USA) | 0x40000 | 1 (MMC1) |
| `NES-CV3-USA` | Castlevania III: Dracula's Curse (USA) | 0x60000 | 5 (MMC5) |

Any other dump opens as "not a release the Mod Loader knows", with no game code. An accept entry gives the body's
`sha256`, which is what `dumps.dump_sha256` returns for an NES ROM. The recipe reads the body whole as one range,
`{"offset": 0, "size": <body>}`.

**The engine** (the games' own draw code: CV1 $80D6, CV2 $AADC, CV3 $8079 in bank $1A; checked against an emulator
run's OAM and palettes):
- **Sprites.** All three draw 8x16 sprites. Bit 0 of a tile number picks the pattern table; `t & 0xFE` is the top tile.
- **Metasprites.** A metasprite is a count byte, then parts. A part is a y byte, a tile, an attribute and an x byte.
  The y byte holds the offset shifted left once. Bit 0 of the y byte means "keep the previous part's attribute", and
  then the part has no attribute byte. x and y are signed.
- **`layout` variants:**
  - `konami` (CV3): the plain format.
  - `konami-include` (CV1): a y byte of 0x80 jumps to the u16 CPU address that follows, and 0x81 returns. The count
    covers both lists.
  - `konami-template` (CV2): a count with bit 7 set is followed by a u16 address of another metasprite. That
    metasprite's y, attribute and x bytes are used with this one's tile bytes.
- **Colours.** Attribute bits 0-1 pick a sprite palette. The four palettes become one 16-colour palette: palette p,
  colour c goes to slot 1 + 3p + c - 1. The NES colour numbers go through the common 2C02 table (`nes_gfx.MASTER`)
  or the source's `master`.
- **Draw order.** Earlier parts draw on top.

**Source:** `{"format": "nes-sprite", "chr": [{at, size, to}], "palettes": [[c0, c1, c2, c3], ...] | {at, count},
"table", "cpu": [{cpu, at, size}], "layout"}`.
- **`chr`.** Copies body bytes into the 8 KB of patterns in order; a later load covers an earlier one. These are
  CHR-RAM uploads in CV1, and the CHR-ROM banks the game has switched in for CV2 and CV3.
- **`palettes`.** NES colour numbers written out, or the game's own bytes with `{at, count}`.
- **`table`.** The body offset of the u16 frame addresses.
- **`cpu`.** The PRG windows the game has mapped while it draws, given as body offsets.
- **Instead of a table:** inline `frames` as `[[y, tile, attr, x], ...]`.
- **Optional:** `sprites` `"8x8"` with `base`, and `master`.
- **Offsets** are numbers or `"0x..."`, and are checked against the body.
- **Frames** take `frame` (a table entry, 0-255), with pack rows only.

**rom-icon:** `{cell, frame}` plus the same source keys draws one frame, at most 16x16, centred in the cell.

**Presets** (`tools/nes_sprite_info.py --list`). Each preset is a source as the game draws in its first stage:

| game | preset | CHR | palettes | table | frames |
| --- | --- | --- | --- | --- | --- |
| CV1 | `simon` | uploads 0x5008 (0xE00 to 0), 0x5FE8 (0xD20 to 0xFE0), 0x7A08 (0x300 to 0x1D00) | `{at 0x1CDEB, count 4}` | 0xFBE, `konami-include`, cpu $8000 = 0, $C000 = 0x1C000 | Simon 1-15, whip 16-24 |
| CV1 | `items` | as `simon` | | | big heart 38, small heart 74, cross 39, holy water 43, axe 76, dagger 80, II/III 81-82, money bag 73, pot roast 75, rosary 114 |
| CV2 | `simon` | CHR-ROM 8 KB bank 0 (0x20000) | the town's four, written out | 0x2C30, `konami-template`, cpu as CV1 | Simon 1-13; heart 141, thrown dagger 173 |
| CV3 | `trevor`, `grant`, `sypha`, `alucard` | 1 KB banks: own KB0-1 (0,1 / 2,3 / 4,5 / 6,7), then 8, 11, 64, 54, 66, 67 | `{at 0x984 / 0x997 / 0x9AA / 0x9BD, count 4}` | 0x3425C / 0x34324 / 0x342CC / 0x34378, `konami`, cpu $8000 = 0x34000 (16 KB) | 1-31 |
| CV3 | `items` | as `trevor` | | | thrown sub-weapons 32-39 |

**`tools/nes_sprite_info.py`** (the author's side) reads the author's own ROM and prints the preset's source. It
draws frames (`--png`, `--frames 1-15`) and writes hodmod fragments. `--recipe` with `--name` writes a `resources`
block (the body by sha256) and a `rom-sprite` package make. `--icons frame:cell,...` with `--sheet` writes a `rom-icon`
overlay. `--source x.json` reads your own source in place of a preset.

**Checked** (`tools/hodlib/test_nes_gfx.py`):
- Synthetic ROMs: headers, trainer, NES 2.0, the three layouts, flips, palette slots, and refusals.
- All three real dumps: each preset draws, its fragment parses as a hodmod and is accepted by the body's sha256, and
  the recipe runs with the dev game's container.

**Not done:**
- CV2's sub-weapon pickups in their own areas' CHR banks.
- Enemies and bosses: their CHR banks differ per stage, so name them with `chr` yourself.
- CV1's stopwatch frame is not identified.

**rom-sound: `nes-sound` (2026-12-05).** The NES has no recorded sounds: the APU makes them (two pulse waves, a
triangle, noise and 1-bit DPCM samples) and each game's sound driver writes its registers every frame. So a sound is
played as an NSF player does (`hodlib/nes_sound.py`): a 6502 (`nes_cpu.py`, official opcodes; anything else stops the
run) calls the game's own "play sound n" routine once, then its per-frame update 60 times a second, with the PRG banked
as the game banks it for those calls; the register writes, timed by the CPU's cycles, drive an APU model (frame
counter, envelopes, sweeps, length and linear counters, the DMC reading the game's samples, the 2A03's mixer and the
NES's output filters), rendered at 44.1 kHz mono. The drivers (Konami's), found by tracing each game's NMI handler and
its sound-request routine:

| game | mapper, banks for the calls | play (A = sound) | update | sounds |
| --- | --- | --- | --- | --- |
| CV1 | UNROM, PRG bank 0 at $8000 | $8187 | $838A (NMI: `LDY #0; JSR $C1D6`) | 1-$54 (songs from $26, a song in parts) |
| CV2 | MMC1, PRG bank 0 at $8000 | $A29B | $967D (NMI: `JSR $C0FB`) | 1-$5B ($5D-$5F, $61 are commands) |
| CV3 | MMC5 PRG mode 2, $5115 = $98 (8 KB banks $18-$19), $5116 = $9E (its DPCM; $87 holds the same) | $8837 | $89DE (NMI via $E23A) | 1-$6C ($4E on are songs; $6D on are commands) |

Sound effects and music share one number space; a song loops until the sound's `seconds` (at most 20) ends it, then
the bank's `cut` and `trim` apply as for any source. CV3 (USA)'s MMC5 has two more pulse waves, but its driver never
writes them (checked on every sound); the Japanese releases (Akumajou Densetsu's VRC6 and the others) aren't read.
CV1's $31 and $3A and CV3's $06 are silent for their first second (song parts that start later). The resources block
is the one for `nes-sprite` (the body, by its sha256); capability `cv1-convert` / `cv2-convert` / `cv3-convert`; the
rate is 44100, 22050 or 11025. **`tools/nes_sound_info.py`** lists a ROM's sounds with how long each plays (`--list`,
about a minute) and saves one as a WAV to listen to (`--wav 3 --out s.wav`). Checked (`tools/hodlib/test_nes_sound.py`):
the CPU and APU on synthetic programs (a 440 Hz pulse, a length counter's end), the refusals, and on the real dumps
every sound number plays, sound 3's samples pinned by sha256, a hodmod with the recipe parses and is accepted, and
`resrecipes.run` makes the bank from each dump. Not checked: against a hardware recording or another emulator (the
APU model follows the NESdev wiki's description). **The Anniversary Collection's copies** (section 19, `dumps.NES_COLLECTION`)
play too: the bus refuses a PRG read inside the copy's `differs` ranges (`nes_gfx.differs`), so a sound plays only
where the driver reads the cartridge's own bytes. Checked: every sound of all three copies plays (1 s each), sound 3
and the last sample for sample as the cartridge's.

## 15. DxLib games on the PC: Rosenkreuzstilette and Freudenstachel (Steam) (2026-12-05)

Both are DxLib games (`rks.exe`, `rksf.exe`). The player's install is
only read: nothing in its folder is changed or run, and no file of it is in a mod or in this checkout. Code:
`tools/hodlib/dxlib.py` (the archive, the folder, the sheets); tests `tools/hodlib/test_dxlib.py`.

### 15.1 The source: a game's folder (`dxlib-game`)

The player picks the game's program (`.exe`, never a zip) next to its `data` folder; the folder is the dump
(`dumps.open_dump` kind `dxlib-game`, the Mod Loader's file dialog asks for "The game's program (.exe)"). There is no
game code, as on a PC-98 disk: a resources block's accept entries name the game for the recipes (`"game_code":
"RKS-STEAM"` or `"RKSF-STEAM"`) and are told apart by their files' sha256 (the program's: Steam's `rks.exe`
`0d52e507...db691a0`, `rksf.exe` `85b21c53...920c0ef`). No `folder`, no whole-file `sha256`, no `{offset, size}` gets.
A path is the file's path under the folder with `/` and goes on into an archive as the game sees it:
`data/graphic/player.dat/player00.bmp` is `player00.bmp` inside `data/graphic/player.dat` (names match without case).

### 15.2 The archive (DxLib `.dxa` versions 1-5, named `.dat` by these games)

Every byte is XORed with a 12-byte key at its file offset mod 12. The key comes from the game's password; the reader
works it out from each archive's header instead (the same in every archive of both games here, but nothing relies on
that). Header: `DX`, u16 version, u32 header-block size, u32 data start (24; 28 from version 4, which adds a u32 code
page, 932, at 24), u32 header-block offset (the block ends the file), u32 file-table and u32 directory-table offsets
inside the block. The block: the name table (u16 length in 4-byte units, u16 check, the name in capitals, then as
written, cp932), 44-byte file entries (name, attributes with 0x10 for a folder, three u64 times, data offset or a
folder's directory entry, size, packed size or 0xFFFFFFFF when stored) and 16-byte directory entries (own entry,
parent or 0xFFFFFFFF for the root, count, first entry). A packed file is DxLib's LZ (u32 size, u32 packed size, a key
byte; the key byte starts a copy of 4 or more bytes from 1 to 16 MB back). Version 6 and later (64-bit tables) is
refused with a message. Every size and offset is checked before use. All 23 archives of Rosenkreuzstilette (1,887
files) and 36 of Freudenstachel (3,624) read.

### 15.3 What is in them

Sprites are 24-bit `.bmp` sheets of equal cells on black (DxLib's transparent colour): Spiritia
`data/graphic/player.dat/player00.bmp` to `player09.bmp` (288x672, 3x7 cells of 96x96) in Rosenkreuzstilette, Grolla
`data/graphic/player.dat/grolla.bmp` (288x960) in both games. `*_a.bmp` files are alpha masks (not read). Item and
system pictures are in `system.dat` and `weapon.dat`. Sounds are plain RIFF WAVE files (8- or 16-bit PCM, mono or
stereo, 11-48 kHz) in `data/sound.dat` and `data/voice.dat`.

### 15.4 `rom-sprite` source `dxlib-cells`

`{"format": "dxlib-cells", "file": <a .bmp path>, "cell": [w, h]}` and optionally `origin` (`bottom-center`, the
default, `center`, `top-left` or `[x, y]` in the cell), `key` (the transparent colour, `[0, 0, 0]`), `palette`
(`sheet`: one palette for every cell, index 0; `cell`: palette n is cell n's) and `colours` (1-15, 15). Frame n is
cell n (left to right, top to bottom), trimmed to what is drawn. A frame has about 1,400 colours, so each palette is
cut to 15 with Pillow's median cut on 5-bit colours, without dithering; with `palette: cell` give each frame its own
palette (`"palettes": [{"src": "s", "index": n}, ...]`, frame `"palette": k`). Capability `rks-convert`.

### 15.5 `rom-icon` and `rom-sound`

`rom-icon` with `"rom": "RKS-STEAM"` or `"RKSF-STEAM"`: `{cell, file, rect: [x, y, w, h]}` and optionally
`size: [w, h]` (nearest-neighbour as Pillow's, at most 16x16; a rect over 16x16 needs it); black is transparent and
the picture is centred in the cell. `rom-sound` format `dxlib-wav`: `{"file": <a .wav path>, "seconds"}`, resampled to
the bank's rate and channels as the other sources are.

### 15.6 Examples, checks

`examples/script_features/rks_art` (Spiritia's cells 0-3 as an item's sprite), `rksf_art` (Grolla's) and `rks_icons`
(Spiritia's head from `system.dat/item_1up.bmp` rect `[2, 27, 53, 37]` size `[16, 11]` in sub-sheet cell 90, the
Schnee Kristall from Freudenstachel's `weapon.dat/schnee_kristal.bmp` in cell 91). `test_dxlib.py`: a synthetic folder
and version 5 archive (stored and packed files, a folder, an unknown key), the resources rules and the params'
refusals; on the Steam installs, every archive file, the files taken through a resources block, Spiritia's and
Grolla's cells read back from the made sprite (both palette modes) and both icons equal to Pillow's shrink.
**Not checked:** other releases (the Japanese download versions, older patches) have other program hashes; a mod
for them names their sha256 in another accept entry.

## 16. GameMaker and Unity games on the PC: Touhou Luna Nights and Gestalt: Steam & Cinder (Steam) (2026-12-05)

Touhou Luna Nights is a GameMaker Studio 2 game (`touhou_luna_nights.exe`, its art in `data.win`); Gestalt: Steam &
Cinder a Unity 2021.3.29f1 game built with IL2CPP (`Gestalt.exe`, its art in `Gestalt_Data/*.assets` and their
`.resS` files). La-Mulana 2 (section 18.6) is a Unity 2017.2.2f1 game read the same way since 2026-12-06. The
player's installs are only read: nothing in their folders is changed or run, and no file of them is in a mod or in
this checkout. Code: `tools/hodlib/pcgames.py`; tests `tools/hodlib/test_pcgames.py`.

### 16.1 The source: a game's folder (`pc-game`)

The player picks the game's program (`.exe`, never a zip); its folder is the dump (`dumps.open_dump` kind `pc-game`,
the Mod Loader asks for "The game's program (.exe)"). The engine is told by what is next to the program: a `data.win`
is GameMaker, a `<program name>_Data/globalgamemanagers` Unity; neither is refused. No game code: accept entries name
the game for the recipes (`"game_code": "LUNANIGHTS-STEAM"`, `"GESTALT-STEAM"` or `"LAMULANA2-STEAM"`) and are told
apart by their files' sha256 (Steam's `touhou_luna_nights.exe` `866d17df...2a291f0`; for Gestalt, whose `Gestalt.exe`
is Unity's own launcher, `GameAssembly.dll` `aa494310...e164c9`; for La-Mulana 2, a Mono build,
`LaMulana2_Data/Managed/Assembly-CSharp.dll` `1c8bff6a...620e3c5`). No `folder`, no whole-file `sha256`, no `{offset, size}` gets. A
path names a file under the folder with `/` (whole files up to 64 MB), or goes on into the game's data and gives the
art as **frames**:

| path | gives |
| --- | --- |
| `data.win/sprites/<name>` | a GameMaker sprite's frames (`player_stop`: 21 frames), each frame's origin the sprite's |
| `<file>.assets/sprites/<prefix>` | a Unity file's Sprites named `<prefix><n>`, in the order of n, each cut from its texture (or its Sprite Atlas's) at its rect, the origin at its pivot (`Gestalt_Data/sharedassets2.assets/sprites/aletheia_revamp_idle_`: 8 frames) |
| `<file>.assets/sprites/<prefix>/<set>` | the same, of one set: where sprites of the same names were cut from several pictures, the first 8 hex digits of their render data key (its source picture's GUID); the message refusing the path without one lists the sets (`LaMulana2_Data/resources.assets/sprites/p/a2495e0f`: Lumisa, 41 frames) |
| `<file>.assets/textures/<name>` | a Unity Texture2D whole, one frame (icons cut from it by rect) |

A Unity name's spaces are written `_` in a path (sprites, textures and sounds).

The frames are one file, the same bytes every time for the same game files (so a resources block checks their
sha256): `HODFRM1\0`, u32 header size, a JSON header `{"frames": [{"name", "w", "h", "ox", "oy"}]}` (sorted keys, no
spaces: each frame's size and origin from its top-left), then each frame's RGBA pixels top down. The Mod Loader takes
this file, not the game's: a `.resS` is up to 316 MB.

### 16.2 GameMaker's data.win

`FORM`, then chunks (4-byte name, u32 size). `STRG` holds strings (u32 length before the bytes a pointer points to).
`SPRT`: a pointer list (u32 count, u32 pointers) of sprites: u32 name pointer, width, height, four margins,
transparent, smooth, preload, bounding-box mode, separate masks, i32 origin x and y; GameMaker Studio 2 then has
i32 -1, u32 version (1-3), u32 type (0 bitmap; others are refused), f32 speed, u32 speed type, from version 2 a
sequence pointer, from 3 a nine-slice pointer; then the frames' pointer list to `TPAG` items. A `TPAG` item is 11 u16:
source x, y, w, h on the page, target x, y, w, h in the sprite's box, bounding w, h, page. `TXTR`: a pointer list of
page entries; the PNG's pointer is found in the entry (its fields differ by GameMaker version), the PNG ending at
`IEND`. A frame is the item's source rect of its page, its origin the sprite's origin less the item's target x, y (the
frames are cropped, so each has its own size). Pages packed with QOI or bzip2 (GameMaker 2022.1 and later) and
scaled items are refused. Luna Nights: 896 sprites; Sakuya stands in `player_stop` (21 frames, about 35x62, origin
about 16,30: her middle), runs in `player_run`; items are `item_*` (the pocket watch `item_time_up`, 24x28).

### 16.3 Unity serialized files (2021.3 and 2017.2, no type trees)

Two versions, each only with its own Unity version (the class layouts below are those versions'): version 22 with
`2021.3.` (Gestalt) and version 17 with `2017.2.` (La-Mulana 2); any other is refused. Version 22's header
(big-endian): u32 x2, u32 version, u32, u8 endianness (0, little), 3 bytes, u32 metadata size, u64 file size, u64
data offset, u64; the metadata from byte 48. Version 17's: u32 metadata size, u32 file size, u32 version, u32 data
offset, u8 endianness, 3 bytes; the metadata from byte 20. The metadata: the Unity version (C string), u32 platform,
u8 type trees (0 only), the types (i32 class, u8, i16 script index, 16 hash bytes; 32 for class 114), the objects
(aligned to 4: i64 path id, the offset from the data offset (u64; version 17: u32), u32 size, i32 type index).
Strings are i32 length, bytes, aligned to 4. A `.assets` file is read whole, up to 128 MB (La-Mulana 2's
`resources.assets` is 88 MB).
**Texture2D** (class 28): name, i32 fallback format, two u8, align, i32 width, height, size, mips stripped, format, mip
count, four u8 flags, align, 11 i32/f32 (image count, dimension, the sampler, lightmap format, colour space), the
platform blob, the image data, then the stream (u64 offset, u32 size, the `.resS` file's name next to the `.assets`;
size 0 when the data is inline). 2017.2's has no fallback format, its two flags or mips stripped, one u8 flag
(readable) and no mip priority before the image count, no platform blob, and a u32 stream offset. Only the top mip
is read from the stream. Read: Alpha8 (1), RGB24 (3), RGBA32 (4), ARGB32 (5), DXT1 (10), DXT5 (12); the rows are
stored bottom up. All 2,527 textures in Gestalt's files and all 1,831 in La-Mulana 2's `.assets` files parse to their
object's end (formats 4, 3, 12, 1, 10).
**Sprite** (class 213): name, rect (4 f32, y from the texture's bottom), offset, border, pixels to units, pivot (2 f32,
0-1, y up), u32 extrude, u8 is polygon, align, the 24-byte render data key, atlas tags, the Sprite Atlas (i32 file,
i64 id), the render data (texture, alpha texture, secondary textures, sub-meshes, index buffer, vertex data, bind
poses), texture rect, its offset, atlas rect offset, u32 settings (bit 0 packed, bits 2-5 rotation), uv
transform, downscale. 2017.2's Sprite has no secondary textures or bind poses, 44-byte sub-meshes (no base vertex)
and a u32 of current channels before the vertex count.
**SpriteAtlas** (class 687078895): name, packed sprites (PPtrs), their names, the render data map (the sprite's
24-byte render data key, then texture, alpha texture, texture rect, its offset, atlas rect offset, uv transform,
downscale, u32 settings; 2021.3 then secondary textures: that layout is not checked on a real 2021.3 file yet), tag, is variant. A Sprite whose atlas is set is cut from the
atlas entry's texture at its texture rect (whole pixels) and put at its offset in a frame of the Sprite's rect size.
Its settings say how it was packed: bit 0 packed, bit 1 rectangle (0: tight), bits 2-5 rotation. Packed tight,
another sprite may lie inside its rect, so only the pixels whose centres the Sprite's own mesh covers are kept (its
vertices' channel 0, float x, y in units from the pivot, times pixels to units; its u16 triangles), as Unity draws
it. Rotated atlas sprites, sprites packed without an atlas, an atlas or texture in another file are refused. Aletheia: `sharedassets2.assets`, texture `aletheia_revamp_idle` (192x192 RGBA32 in the `.resS`), Sprites
`aletheia_revamp_idle_0` to `7` (64x64 each, pivot the middle; her feet at the frame's bottom), `aletheia_revamp_run_0`
to `15`. The 16x16 gear icons: `sharedassets0.assets` texture `iconset_16x16_gear_weapons` (160x160, a grid of
16x16).
La-Mulana 2 (`LaMulana2_Data/`, 2026-12-06): 3,778 Sprites without an atlas read; 1,167 are in its 5 Sprite Atlases
(4 in `resources.assets`: `player_menu` (431), `effects1` (206), `holy` (37), `mask` (5)), all packed tight, none
rotated (`holy`'s rects are not whole pixels, refused); 113 Sprites' textures are in another file (refused). Lumisa:
`resources.assets` Sprites `p1` to `p41` (plus `p1h`, `p40-2` ...), 7 sets of the same names in `player_menu` (her
costumes; `a2495e0f` the pink-hatted one in the examples), about 30x29 each, pivot (0.5, 0): her feet. Item icons:
`resources.assets` textures `icons_itemmenu` (408x408, 32x32 icons: the Leather Whip at rect `[1, 1, 32, 32]`),
`icon_map` (20x20), `status_weapon`, `icons_shops` (50x50); their Sprites have the items' names (`Whip`,
`Shuriken`), several of a name, one per texture.

### 16.4 `rom-sprite` source `pc-frames`

`{"format": "pc-frames", "file": <a frames path>}` and optionally `origin` (`game`, the default: the frames' own
origin; `bottom-center`, `center`, `top-left` of the untrimmed frame; or `[x, y]`), `palette` (`sheet`: one for every
frame, index 0; `cell`: palette n is frame n's) and `colours` (1-15, 15). Alpha under 128 is transparent; the
colours are cut to 5 bits a channel, then to 15 with Pillow's median cut without dithering, as `dxlib-cells` does.
Frame n is the path's frame n, trimmed to what is drawn. For Aletheia use `origin: bottom-center` (her feet); Sakuya's
`game` origin is her middle, about 30 px above her feet, as the game places her. Capability `pcgame-convert`.

### 16.5 `rom-icon`

`"rom": "LUNANIGHTS-STEAM"`, `"GESTALT-STEAM"` or `"LAMULANA2-STEAM"`: `{cell, file}` and optionally `frame` (0), `rect` `[x, y, w, h]` in
the frame (absent: the whole frame) and `size` `[w, h]` (nearest-neighbour as Pillow's, at most 16x16; a picture over
16x16 needs it); alpha under 128 is transparent and the picture is centred in the cell.

### 16.6 `rom-sound` format `pc-wav`

`{"format": "pc-wav", "file": <a sound path>, "seconds"}` with `"rom": "LUNANIGHTS-STEAM"`, `"GESTALT-STEAM"` or
`"LAMULANA2-STEAM"`;
capability `pcgame-convert`. The path gives a WAVE, resampled to the bank's rate and channels as `dxlib-wav`'s:
`data.win/sounds/<name>` is a GameMaker sound as data.win holds it (`SOND`: name, flags, type, file, effects, volume,
pitch, group, audio id; the id's `AUDO` entry is u32 size and the file). Luna Nights has 200, all 16-bit PCM WAVEs
(`s02_shot`, `s01_landing` ...). Its music is Ogg Vorbis files in the folder (`data/bgm00.ogg` ...): an `.ogg`'s
path is taken whole and decoded by ffmpeg (`pcgames.to_wav`: the player's ffmpeg through `hodlib/ffmpegtools.py`,
none ships; without it the message says how to get it), its first `seconds` only.
`<file>.assets/sounds/<name>` is a Unity AudioClip (class 83: name, load type, channels, frequency, bits, length,
two u8, align, subsound index, three u8, align, the resource: the `.resource` file's name, u64 offset, u64 size,
then the compression format), its name with spaces written `_` (`Gestalt_Data/sharedassets2.assets/sounds/
Aletheia_Jump`). Its data is an FMOD FSB5 bank of one sample: the 60-byte header (`FSB5`, version, sample count,
sample-header, name-table and data sizes, codec), a u64 sample header (bit 0 more chunks, bits 1-4 the rate's code,
bit 5 stereo, bits 6-33 the data offset in 32-byte units, bits 34-63 the length in samples), its chunks (type 1:
the channels, 2: the real rate, 11: the Vorbis setup header's CRC-32). Codec 2, 16-bit PCM, is a WAVE: 93 of
Gestalt's 778 clips, most of Aletheia's and the enemies' effects (jump, blade swings, hurt, death; up to 96 kHz,
averaged down to 48 kHz or less). Codec 15, Vorbis, the other 685 (the music and the rest, such as
`sfx_aletheia_double_jump`), is rebuilt as an Ogg Vorbis file that ffmpeg decodes (`tools/hodlib/fsb5vorbis.py`,
pure Python; added 2026-12-05): FSB5 keeps only the audio packets (u16 size, the
packet; a size 0 or the end stops them), so the three headers are put back. The id header comes from the channels
and rate (block sizes 256 and 2048, FMOD's), a comment header with no comments, and the setup header from FMOD's
table of them by the chunk-11 CRC-32: `tools/hodlib/fsb5/vorbis_headers.bin`, python-fsb5's
`fsb5/vorbis_headers.py` (MIT, Simon Pinfold, HearthSim, https://github.com/HearthSim/python-fsb5 commit
`5acfaed9b44167eeebbd5f0414745cc23a2104a7`; `fsb5/LICENSE.txt`, NOTICE.md) as data: `HODFSB5V`, u32 version 1, u32
count (161), u32 CRC-32 of the packed entries, then zlib of the entries sorted by key (u32 key, u32 length, the
header). Each packet's granule position is Vorbis's (0 for the first, then the sum of (its block size + the one
before) / 4), the block size from its mode's flag: the modes are read backward from the setup header's framing bit
(as ffmpeg's Vorbis parser does; 154 of the table's headers have 2 modes, 7 have 1), so the codebooks before them are
not parsed. The last packet's granule is the sample's length when that is shorter (the decoder drops the padding).
The first audio packet has an Ogg page of its own: ffmpeg, reading a page that holds every audio packet, counts the
first as 128 samples long and cuts that much off the end. All 672 of the 685 Vorbis clips that a path can name decode
to their exact length; 13 of Gestalt's clip names (2 `hello`s, 3 `espannol`s, names with `(` `)` or `'`) cannot be
named by a path yet. Sounds in a GameMaker audio group other than 0 (`audiogroupN.dat`) are refused (Luna Nights has
none). La-Mulana 2's AudioClips have 2021.3's layout: all 393 (`resources.assets` 45, `sharedassets0` 1,
`sharedassets1` 346 (its music `00_opening` ... and effects `se00` ..., Lumisa's voice `se05_lumissa`),
`sharedassets20` 1) are Vorbis FSB5 banks in the `.resource` files, and all read (ffmpeg decodes them).

### 16.7 Examples, checks

`examples/script_features/luna_art` (Sakuya's `player_stop` frames 0, 4, 8, 12, 16 and 20 as an item's sprite),
`gestalt_art` (Aletheia's 8 idle frames) and `pc_icons` (Sakuya's pocket watch `item_time_up` size `[14, 16]` in
sub-sheet cell 90, Gestalt's top-left sword of `iconset_16x16_gear_weapons` rect `[0, 0, 16, 16]` in cell 91);
`lamulana2_art` (Lumisa's frames 0, 1, 3 and 4 of set `a2495e0f` as an item's sprite, and `se05_lumissa` as a bank
`VX_LUMISA`) and `lamulana2_icons` (the Leather Whip of `icons_itemmenu`, rect `[1, 1, 32, 32]` size `[16, 16]`, in
cell 92).
`test_pcgames.py`: a synthetic data.win and a synthetic Unity file with a `.resS` in game folders, the frames file's
checks, the converter, the resources rules and the params' refusals; on the Steam installs, the examples' frames
taken through a resources block with the examples' sha256, Sakuya's and Aletheia's frames read back from the made
sprite (both palette modes) and both icons. **Not checked:** other releases (another patch of either game, a
GameMaker 2022+ build with packed pages, another Unity version) are refused or have other hashes; a mod for them names
their sha256 in another accept entry. The sounds: a synthetic data.win sound and FSB5 banks (mono, 96 kHz stereo, an
extra-chunk rate; a Vorbis bank as an Ogg file, one without its CRC-32 or with one the table lacks refused; paths
out of the folder refused) and, on the installs, Luna's `s02_shot`, Aletheia's `Aletheia_Jump` and (Vorbis, with
ffmpeg) `sfx_aletheia_double_jump` taken and made into banks. Unity 2017.2 (synthetic): a version 17 file, its
textures (a stream longer than the top mip), sprites, names with spaces, a Sprite Atlas (a tight set masked by its
mesh, a rectangle set, two sets of one name told apart, a rotated sprite refused), an AudioClip, other 2017
versions refused; on the La-Mulana 2 install, Lumisa's frames and the Whip icon through a resources block with the
examples' sha256, read back from the made sprite (both palette modes), and `se05_lumissa` (Vorbis, with ffmpeg) made
into a bank. `test_fsb5vorbis.py`: the table (161 headers, each
one's modes), Ogg pages (CRC, lacing, a packet over 255 segments, granules) and a round trip, a tone made Ogg Vorbis
by ffmpeg's libvorbis taken apart as FSB5 keeps it, rebuilt and decoded to the same samples.

## 17. Inti Creates games on the PC: Bloodstained: Curse of the Moon 1 and 2 (Steam); Gal Guardians (2026-12-05)

Curse of the Moon (2018) and Curse of the Moon 2 (2020) share one engine and one
file format. The player's install is only read: nothing in its folder is changed or run, and no file of it is in a mod
or in this checkout. Code: `tools/hodlib/inti.py` (the folder, the cipher, the sprite banks); tests
`tools/hodlib/test_inti.py`.

### 17.1 The source: a game's folder (`inti-game`)

The player picks the game's program (never a zip): Curse of the Moon's `exe/COTM.exe` (its files are in `Data/`
beside `exe/`), Curse of the Moon 2's `game.exe` (its files in `DataHash/` beside it). The folder is the dump
(`dumps.open_dump` kind `inti-game`, one of `dumps.FOLDER_KINDS`; the Mod Loader asks for "The game's program
(COTM.exe in its exe folder, or game.exe)"). No game code: the accept entries name the game (`"game_code":
"COTM-STEAM"` or `"COTM2-STEAM"`, capability `inti-convert` for both) and are told apart by the program's sha256
(Steam's `COTM.exe` `6f73a7fb...7684997`, `game.exe` `e276ac35...6b76881`). No `folder`, no whole-file `sha256`, no
`{offset, size}` gets.

A path is the name the game asks for, and the data file is the MD5 of that name in lower-case hex: `PlZangetsu.osb`
is `Data/<md5("PlZangetsu.osb")>`. Curse of the Moon 2 asks for its sprite banks as `Win/<name>.osb` (the program
puts its `"Win"` platform folder in front); a file an update replaced is asked for as `Patch/<name>` first (Curse of
the Moon's `Patch/Title00.osb`), and `Addon:` names map to `DataAddon/` (`DataAddonHash/`), which the Steam installs
here don't have. The program itself is read by its file name. Only `.osb` files are read for now.

### 17.2 The cipher and its keys (Steamless, optional)

Every data file is XORed with a stream from a 64-bit state: the state starts at the game's seed and takes each byte of
a key string (as a signed byte) as `s = (s + b) * multiplier mod 2^64`; then byte i of the file is
`c ^ ((s >> (i & 31)) & 0xFF)` and the state takes the encrypted byte c the same way. Each kind of file has its own
key string; a sprite bank (`.osb`) is a u32 size and a zlib stream after decrypting. **None of the game's values (seed,
multiplier, key strings) is in the tools, the docs or a mod** (2026-12-05). They are found in the player's own program:

- Steam ships both programs wrapped in SteamStub 3.1 (x86), which encrypts their code. When the player first chooses
  a Curse of the Moon program that has no keys yet, the Mod Loader asks (its question lists every step) whether to use
  Steamless (atom0s's open-source SteamStub remover, github.com/atom0s/Steamless: an optional download; without it these programs aren't supported). On yes,
  `hodlib/steamless.py` downloads the fixed release zip (v3.1.0.5, 610,646 bytes, its SHA-256 checked) from its GitHub
  release page into `tools/steamless` (only `Steamless.CLI.exe`, its config and the unpacker plug-ins), copies the
  program into a fresh folder under the tools' `work` folder and runs Steamless on the copy there. The game's install
  is only read; the tools never ship Steamless or an unpacked program.
- `inti.find_keys` reads the unpacked copy: the routine that ANDs the byte index with 31 loads the seed's two 32-bit
  halves and pushes the multiplier; the key is one of the short words the code loads by address. Each candidate is
  tried on one of the game's own sprite banks that the program names, and only keys that decrypt it to a size and a
  zlib stream are taken (about 0.2 s).
- The keys are kept in the tools' folder (`projects/game_keys/inti-<the program's sha256>.json`, never in the install
  or `%LOCALAPPDATA%`), and both copies of the program are deleted. Without kept keys an `inti-game` source refuses the
  folder and says Steamless is needed; nothing else in the tools is affected.

Checked on the Steam releases: with the keys found, 298 of Curse of the Moon's 299 files and 378 of Curse of the
Moon 2's 407 decode (25 more of the second's are its sound banks, not encrypted; four small files are unknown).

### 17.3 The sprite bank (`.osb`)

A header, the texture (32-bit BGRA, 512x512 for the characters, alpha 0 or 255) and the frame table:

- Curse of the Moon (header 0x38 bytes): u32 0x38, texture size, 0, width, height, texture offset, frame table size,
  frame table offset, animations, frames, ...; a second texture of the same size follows the first (the frames'
  one-colour silhouette, not read).
- Curse of the Moon 2 (header 0x6C bytes): frame table size and offset at 0x18 and 0x1C, the texture record's offset
  at 0x4C; the record is offset, size, hash, width, height.
- The frame table: u32 count, then 24 bytes a frame (u32 24, 0, vertex offset and index offset, both from the start of
  the frame's 24 bytes, vertex count, index count). A vertex is five floats (x, y up from the frame's origin, z, u, v
  over the texture); every four vertices are one rectangle of the texture drawn unscaled (indices 0 1 2 0 2 3), later
  rectangles on top, a rectangle whose u (or v) runs backwards mirrored.

The characters draw 4 or 5 colours a frame. Of the banks the programs name, 195 draw in Curse of the Moon and 256 in
Curse of the Moon 2, every character (`Pl*`) and icon (`Icon*`) bank among them; 6 in each are refused with a reason:
text and cut-scene banks drawn scaled or with hundreds of vertices, banks with no texture, stage banks whose texture
is stored another way.

### 17.4 `rom-sprite` source `inti-osb`

`{"format": "inti-osb", "file": "PlZangetsu.osb"}` and optionally `palette` (`sheet`, the default: one palette for
the bank, index 0; `frame`: palette n from frame n's colours), `colours` (1-15, default 15) and `palette_from` (with
`sheet`: the frames, 1 to 256, whose colours make the palette; default every frame). Frame n is the bank's frame n
drawn, its origin the game's; colours are cut to 5 bits a channel and to `colours` by the same median cut as
`dxlib-cells`. Zangetsu: `PlZangetsu.osb` frames 1-4; Dominique: `Win/PlDominique.osb` frames 1-4.

### 17.5 `rom-icon`

`"rom": "COTM-STEAM"` or `"COTM2-STEAM"`: `{cell, file, frame}` and optionally `crop: [x, y, w, h]` (of the drawn
frame, from its top left) and `size: [w, h]` (nearest-neighbour, at most 16x16; a frame or crop over 16x16 needs it),
centred in the cell. The sub-weapon icons are `IconWeapon00.osb` (38 frames of 16x16, frame 30 the heart; the same
bank in Curse of the Moon 2 as `Win/IconWeapon00.osb`); the portraits are `Win/IconFace00.osb` (37 frames of 16x24).

### 17.5a `rom-sound` source `inti-sound`

`"rom": "COTM-STEAM"` or `"COTM2-STEAM"` (capability `inti-convert`): `{"format": "inti-sound", "file":
"<data file>.snd", "entry": N, "seconds"}`. The banks' logical names are not known (the program builds them from a
number, "Sounds/%08x"), so a bank is named by its data file (32 hex digits) and `.snd`; `entry` is the sound's number
in the bank. Curse of the Moon 2's banks are plain; Curse of the Moon's are encrypted with a key of their own, which
`find_keys` finds with the others (tried on the first bytes of the data files, proven by a bank's header).

A bank: u32 header size (0x0C or 0x10), u32 entry size (0x34 or 0x40), u32 entries, then the entries. An entry: type
at +8 (0 a waveform; 1 an instrument table and 2 a MIDI file: the music, **not read**), rate at +0xC (48,000), channels
at +0x10 (all 1), flags at +0x14 (bit 0 loops), samples a block at +0x18 (100), then an intro and a main part (+0x1C
and +0x28: u32 samples, u32 packed size, u32 offset from the entry), each a u32 size and a zlib stream. The stream
("Range" codec, the program's IceSoundCodecDecoderRange): per block a 3-byte header a channel, v: `bits = (v & 7) + 1`,
`lo = int16((v >> 3) << 5)`, `hi = int16((v >> 14) << 6)`; then the block's codes, `bits` bits each, least
significant bit first; `sample = lo + (hi - lo) * code / (2^bits - 1)`, the division truncated (`inti.decode_sound`,
pure Python). The sound is its intro then its main part, cut at `seconds`, resampled to the bank's rate.

Checked: every waveform of both games decodes to exactly the end of its stream (Curse of the Moon 675 in 16 banks,
Curse of the Moon 2 4,221 in 25), equal sample for sample to a transcription of the program's decoder; music entries
(449 and 409) are refused with "music is not read". To find a sound, list a bank's entries with
`inti.sound_entries(game.read_file("<data file>.snd"))` (type 0, samples) and decode one with `inti.decode_sound`.

### 17.6 Gal Guardians: Demon Purge and Servants of the Dark (Steam)

Grim Guardians: Demon Purge (`GGDP-STEAM`, Steam's folder "Grim Guardians Demon Purge") and Gal Guardians: Servants of
the Dark (`GGSD-STEAM`) are `inti-game` sources too (capability `inti-convert`, `rom-sprite` format `inti-osb` and
`rom-icon`; the programs' sha256 only label the folder: `6ec943c9...251d078`, `49194bdb...6df422e`). They use a newer,
64-bit form of the engine, wrapped in SteamStub 3.1 x64 (Steamless's Variant31 x64 unpacker, already in
`steamless.WANT`). The same Mod Loader flow applies: the player picks `game.exe`, Steamless unpacks a copy, the keys
are found and kept, the copy is deleted.

**The folder.** `game.exe` with `Data/` beside it (and `DataAddon/<n>/` for DLC). `Data/` holds platform folders
(`Win` or `WinDX11` for sprites and UI, `Common` for sound, text and maps), each a tree of folders and files named by 8
hex digits: each part of a file's name hashed on its own. `Game` tells this layout by those 8-hex-digit folders (the
Curse of the Moon games have flat 32-hex-digit files).

**Names.** A path is the game's logical name with its asset root: `CgAssets/OBJ/Pl/Pl1_01/Pl1_01.osb` (Demon Purge),
`CGAssets/OBJ/PL/Pl1_01/Pl1_01.osb` (Servants: the root and folders differ in case). The name hash is a 32-bit
`h = (h + signed byte) * multiplier` from a start value; the start value is also the hash of "" and the type of every
folder's record.

**The file index is compiled into the program,** in its read-only data (not its code), so the wrapped program has the
same bytes at the same place as the unpacked copy. A block table (u32 0x0C, 8, 3, then three u32 offset, size from
its start): a hash table of buckets (not read), the records (u32 0x0C, u32 stride, u32 count, then the records) and a
pool of NUL-ended physical paths ("Win/<8 hex>/..."). A record (44 bytes in Demon Purge, 56 in Servants): u64 stamp,
u32 hash, u32 0, u32 parent, u32 path (in the pool), u32 type (the hash of the extension), u32 offset, u32 size,
[Servants: u32 unpacked size], u32 flags (bit 0: packed), u32 flags2 (high 16 bits: 0, or the DLC folder's number +
1), [Servants: u64 check]. The record's hash is the name hash of the logical name with `/` and `.` turned into `_`. A
loose file (sprite banks, maps, text) is a whole file (offset 0; in Demon Purge the file has 8 bytes more than the
record, not read); sounds are slices (offset, size) of pack files. A few records are templates whose path is not a
path (`..._%s_osb`), and the movie files (hundreds of MB, plain) are not in the index.

**The cipher** is Curse of the Moon's (17.2), with **one key a file**: `"%08x/" % record hash + the game's word`
(each game its own word). Packed files are then a u32 size and a zlib stream (Servants' record also holds that size).

**The finder** (`inti.find_keys` on a 64-bit program, dispatched on the PE's machine; about 0.2 s and 0.5 s):
1. the index: every block table in the program's data (never its code) that parses as the format above with record
   paths; exactly one must;
2. the name hash: a folder type (a record type) that the code loads as an immediate, with an `imul` immediate just
   after it, such that the hash of "osb" is a record type and at least 4 of the program's own `..._osb` strings hash to
   records;
3. the cipher: a 64-bit immediate (`mov r64, imm64`) and an `imul` immediate within 0x200 bytes before code that ANDs
   an index with 31;
4. the word: the short strings the code loads by address (`lea r64, [rip + x]`) within 0x100 bytes before it loads
   the index's address;
5. proof: up to 8 of the smallest packed files the index names, read from the install's `Data/`, must mostly decrypt
   to a size and a zlib stream that unpacks to that size (and to the record's unpacked size).
The keys kept: `seed`, `mul`, `gg: {hash0, hmul, secret, index, index_size, index_sha256}` (the index's file offset,
size and sha256), `sound_checked: true`. `Game` re-reads the index from the WRAPPED install program at that offset and
refuses it ("find the keys again") when its sha256 differs.

**Reading a file:** the record by the name's hash; a loose file's physical path must be the hashes of the name's parts
(so a hash collision is refused); the slice is read from `Data/<path>` or `DataAddon/<n - 1>/<path>`, decrypted with the
record's key, unpacked when packed. Any file in the index can be read; recipes take `.osb` banks.

**Sprite banks** are Curse of the Moon 2's 0x6C layout. Textures are 32-bit BGRA (1024x1024 or 2048x1024 for the
characters); a bank whose texture record's size is not width x height x 4 is refused with "not 32-bit BGRA"
(Servants' `CGAssets/UI/ItemBox/ItemBox.osb`: 2048x2048 with a block-compressed texture of w*h + 0x50 bytes).
Checked: Demon Purge's `Pl1_01` (Shinobu, 570 frames) and `Pl1_02` (Maya, 580); Servants' `Pl1_01` (838) and `Pl1_02`
(736), every frame drawn; icons from `<root>/OBJ/Eff/ItemCmm/ItemCmm.osb` (hearts, coins, money bags).

**Sound: read (17.6a).** Each `.bigrp` is a slice of a pack under `Common/<8 hex>/<group>/`, plain after the file
key; the engine's own codec, decoded in Python. The `.bisar` record of each group is a sound-id table under a second,
inner key (not read).
**Not done:** the BC-compressed UI textures; names other than the ones the program holds are guessed by hand.

### 17.6a `rom-sound` from Gal Guardians (`.bigrp`, the engine's DCT codec)

The tools' own decoder for Gal Guardians' `.bigrp` audio (2026-12-05), in pure
Python, with no game constants or keys in the tools, matching the game sample for sample where it can.

**Use.** `"rom": "GGDP-STEAM"` or `"GGSD-STEAM"` (capability `inti-convert`): `{"format": "inti-sound", "file": "<a
.bigrp>", "seconds"}` (`entry`, if given, is 0: a `.bigrp` holds one sound). The file is the game's logical name
(Demon Purge: `SoundAssets/GGAC_VOICE_JP/stream/GGAC_VJ_DM_1ST_OP_000.bigrp`; Servants:
`SoundAssets/GGAC2/stream/GGAC2_AMB_ADD_COMMON_BONFIRE_LP.bigrp`) or, since most of Servants' names are built at run
time and are not in its program, its index record's hash as 8 hex digits and `.bigrp` (`28ef518e.bigrp`; the record
must be a `.bigrp`). The names in a program are its strings `SoundAssets_<group>_[stream_]<NAME>_bigrp` with the
folders' `_` back to `/`. Effects, voices, ambience and music are all `.bigrp` (one entry of type 3; 44.1, 48 or 96
kHz, mono or stereo); `rom-sound` takes at most its 20 `seconds` of one (the decoder itself stops at 120 s). Demon Purge's English voice files are silent in the game's data
(every band one bit, every bit 0; it speaks Japanese only): take `GGAC_VOICE_JP`.

**The bank.** Curse of the Moon 2's layout (17.5a): header 0x10, one 0x40-byte entry: type 3 at +8, rate at +0xC,
channels at +0x10, flags at +0x14 (bit 0 loops), then the intro and main parts (+0x1C, +0x28: u32 samples, u32 size,
u32 offset from the entry). 1,108 of the 17,254 sounds have an intro; the sound is its intro, then its main part.

**A part (the program's `IceSoundCodecDecoderDCT`).** u32 0x114 (the header's size); u8 at 4 the scale q (unsigned:
one Servants file has 160); u8 at 5 the bands B (1-16; 10, 12 and 14 in the games); u8 at 6 the channels; u32 at 8 the
samples; at 0xC 32 u32 offsets and at 0x8C 32 u32 sizes (from the part's start) of the band streams, channel * 16 +
band; at 0x10C the offset and size of one bit stream. A band stream is a u32 size and a zlib stream of 4-bit widths,
one a frame, the low nibble first. A frame is 16 samples. For each frame, then each channel, then each band k:
`w` = its width; `w = 0` reads 1 bit and `r = -bit`; else `w` bits `v` (the bit stream is read least significant bit
first) and `r = v - 2^w` when `v < 2^(w-1)`, else `r = v`; the band's coefficient `c = 2 * c[frame - 1] - c[frame - 2]
+ r` (16-bit, both earlier ones 0 at the start). Then each of the 16 samples n is the float32 sum over k, in band
order, of `float32(c[k] * T[k][n])`, rounded half away from zero and kept as 16 bits. `T[k][n] = float32(step[k] *
b)`: with `i = (2n + 1) * k`, its quarter `(i >> 4) & 3` and `j = i & 15`, `b` is `+B[j]`, `-B[16 - j]`, `-B[j]` or
`+B[16 - j]` for quarters 0 to 3, `B[m] = float32(q * basis[m])` (a cosine folded into a quarter wave). Two channels are mid and
side: left `a + b`, right `a - b` (16-bit). (The decoder also multiplies by 16 per-band gains, always 1.0.)

**The tables.** `basis` (16 floats: 1/4, then about `sqrt(1/8) * cos(m * pi / 32)`, to 6 decimals and not all of them
rounded the same way) and `step` (16 whole numbers) are the codec's own; they are not in the tools. `find_keys` finds
them in the player's unpacked program with the other keys (`inti._find_dct`, its own 20 s): the basis by its values (to
1e-5), the table of band counts (1, 8, 4, 8, 2, 8, 4, 8, ...: how many distinct cosines a band has) by its values, the
code that loads that table by address with a load of the basis near it, and beside it the one other table of 16 whole
numbers it loads: the steps. They are kept with the keys (`"gg": {"dct": {"cos", "step"}}`, float32 bits; `null` when
not found). Keys kept before this were looked for lack `dct`: `keys_complete` says so and the Mod Loader offers to find
them again. Both games have the same tables.

**Where the build finds them.** A mod takes the `.bigrp` itself into its raw files (its sha256 is the decrypted bank's,
stable whatever the decoder does); `rom-sound` decodes it when it builds. The tables come from the keys kept for the
program the source accepts: `ResourceFiles.program_shas()` (the recorded variant's `files` sha256s; `Game` and
`DiscFiles` give theirs), then `inti.sound_tables`. Without them the sound is refused ("find the keys again").

**Checked.** The game's own decoder (the DCT class's set-up, transform-table and decode functions, run from the
player's unpacked Servants program under an x86-64 emulator with zlib's inflate stood in, in the tools' work folder
only, nothing kept) against `inti.decode_sound`: 402 sounds of both games (78.5 million samples; every q and band
count, 44.1/48/96 kHz, mono and stereo, intros, a 120 s cut) equal sample for sample. `test_inti.py`: synthetic parts
(made-up tables) against a plain float32 transcription, the refusals (no tables, damaged or cut parts, wrong channels,
bands too short), the finder on a tiny program, a `.bigrp` by name and by hash, `rom-sound` (with and without tables);
on the installs three sounds equal by sha256 to the game's decoder's output, 61 sounds of each game decoded by hash,
a `rom-sound` bank from a taken file. About 1-3 s of Python per second of stereo sound.

### 17.7 Examples, checks

`examples/script_features/cotm_art` (Zangetsu's frames 1-4 as an item's sprite, one palette from those frames),
`cotm2_art` (Dominique's) and `cotm_icons` (the heart in sub-sheet cell 92, the top of a portrait cropped to 16x16 in
cell 93). `test_inti.py`: synthetic folders in both layouts (both headers, a mirrored rectangle, packing and the
cipher), the resources rules, the refusals of the params and of damaged banks; on the Steam installs, both programs
told by their sha256, every bank the programs name drawn or refused with a reason, Zangetsu's and Dominique's frames
read back from the made sprite as the banks draw them (all palette modes) and both icons equal to the drawn frame;
sounds: a synthetic bank (plain and encrypted, three code widths, intro and main), the sound key found, the
refusals; on the installs every waveform decoded and one made into a `rom-sound` bank.
Gal Guardians: a tiny synthetic 64-bit program with made-up keys and an index of both record sizes, made-up encrypted
files (loose, a pack slice, DLC, a cut file, a compressed texture), the finder and its refusals (a wrapped program, a
word that opens nothing, no name hash, no index, an index moved); on the installs (keys from the Steamless copies:
`GGDP_UNPACKED`, `GGSD_UNPACKED`), the wrapped program opened, both player banks drawn, `ItemBox` refused, an icon and
a `rom-sprite` sprite made; their sounds as 17.6a says.
**Not checked:** other releases (GOG, consoles) may differ in their files' hashes; a mod for them names their sha256
in another accept entry.

## 18. PC games with plain picture files: Cave Story+ and La-Mulana (Steam); La-Mulana 2 (2026-12-05)

This section is
Cave Story+ and La-Mulana; the others are sections 16 and 17. Both games keep their art as ordinary `.png` files: no
archive, no key. The player's install is only read: nothing in its folder is changed or run, and no file of it is in a
mod or in this checkout. Code: `tools/hodlib/cavestory_lamulana.py` (the folder, the `.mdd`, the pages); tests
`tools/hodlib/test_cavestory_lamulana.py`.

### 18.1 The source: a game's folder (`png-game`)

The player picks the game's program (`CaveStory+.exe`, `LaMulanaWin.exe`; never a zip) next to its `data` folder; the
folder is the dump (`dumps.open_dump` kind `png-game`, the Mod Loader's file dialog asks for "The game's program
(.exe)"). There is no game code: a resources block's accept entries name the game for the recipes (`"game_code":
"CSPLUS-STEAM"` or `"LAMULANA-STEAM"`) and are told apart by their files' sha256. The examples check the page they take
(a resources path has no `+`, so Cave Story+'s program cannot be named; a page also outlives a program patch): Steam's
`data/MyChar/MyChar01.1.png` `57abeb4e...41f2972`, `data/graphics/00/00prof.png` `c9bf06bc...4567b1`. No `folder`, no
whole-file `sha256`, no `{offset, size}` gets. A path is the file's path under the folder with `/`
(`data/graphics/00/00prof.png`); paths match the folder's names as Windows does (without case).

### 18.2 Cave Story+ (`data/`, 250 MB)

Every picture is a 32-bit RGBA `.png`. The number before `.png` is the scale: `.0` the original 1x art (16-pixel
cells), `.1` the 2x art (32-pixel cells) drawn for this release. Quote: `data/MyChar/MyChar01.1.png` to
`MyChar16.1.png` (2x, 432x256: 13 columns by 4 rows of 32x32 at the top, cell 0-12 facing left, 13-25 right, rows 2-3
the same with the Mimiga mask; the lower half holds soft half-transparent glows) and `MyChar17.0.png` to
`MyChar32.0.png` (1x, 216x64, the same layout in 16x16 cells). The 1x originals of the rest are under
`data/Graphic/Classic/data/` (`ArmsImage.0.png`: the weapon icons, 16x16 each, slot 2 the Polar Star; `ItemImage.0.png`;
`Npc/`, `Face/`), the 2x ones in `data/` (`ArmsImage.1.png`, `ItemImage.1.png`, `Npc/`). Maps (`.pxm`, `.pxa`,
`.pxe`), scripts (`.tsc`, `.lua`) and sounds (`.ogg`, `.wav`, `.org`) are not read.

### 18.3 La-Mulana (`data/`, 105 MB; the 2012 remake)

Pages are 1024x1024 RGBA `.png` files in `data/graphics/00/`: `00prof.png` Lemeza (the lower half the same frames in
another costume), `00item.png` items and menus; the other pages are named for what they hold (`02comenemy.png`,
`b00.png`-`b08.png`). Which part of a page a sprite uses is in `data/anime/*.mdd`:

`.mdd` (big-endian): u8 rect count n, then n rects of 9 bytes: u16 x, u16 y, u16 w, u16 h, u8 (0 in every file
seen); then the animations, which place rects by number with offsets (a u8 count first; their layout is not worked out
or read). The page is not named in the file. `player_body.mdd` lists Lemeza's 160 body rects on `00prof.png` (most
40x48: rect 0 at `[0, 0]`, rect 1 at `[40, 0]` ...); his hands and whip have their own
lists (`player_handF.mdd`, `player_handB.mdd`, `weapon.mdd`). `00item.mdd` lists 95 rects of
`00item.png`, but the inventory icons are a grid the code draws: 28x28 from `[362, 86]`, 10 a row (the Leather Whip
first).

### 18.4 `rom-sprite` source `png-sheet`

`{"format": "png-sheet", "file": <a .png path>}` with exactly one of `cell` `[w, h]` (the page's whole cells, left to
right, top to bottom; a part cell at the right or bottom edge is left out), `rects` `[[x, y, w, h], ...]` (1 to 256,
each side 1 to 512) or `mdd` (a La-Mulana `.mdd`'s path: frame n is its rect n). At most 4,096 cells, and the rects at
most 4M pixels together. Optionally `origin` (`bottom-center`, the default, `center`, `top-left` or `[x, y]` from the
rect's top left), `key` (a colour `[r, g, b]` drawn transparent too; absent: alpha alone), `palette` (`sheet`: one
palette for every frame, index 0; `cell`: palette n is frame n's) and `colours` (1-15, 15). A pixel whose alpha is below
128 is transparent; the frame is trimmed to what is drawn and its colours cut to 15 as `dxlib-cells` does (Pillow's
median cut on 5-bit colours, no dithering). Capabilities `csplus-convert` (Cave Story+) and `lamulana-convert`
(La-Mulana).

Quote: `{"format": "png-sheet", "file": "data/MyChar/MyChar01.1.png", "cell": [32, 32]}`, frames 0-3 the first four
cells of the top row. Lemeza: `{"format": "png-sheet", "file": "data/graphics/00/00prof.png", "mdd":
"data/anime/player_body.mdd"}`, frames 0-3 his first four body rects.

### 18.5 `rom-icon` and `rom-sound`

`"rom": "CSPLUS-STEAM"` or `"LAMULANA-STEAM"`: `{cell, file, rect: [x, y, w, h]}` and optionally `size: [w, h]`
(nearest-neighbour as Pillow's, at most 16x16; a rect over 16x16 needs it); alpha below 128 is transparent and the
picture is centred in the cell. Polar Star: `data/Graphic/Classic/data/ArmsImage.0.png` rect `[32, 0, 16, 16]` (no
shrink); Leather Whip: `data/graphics/00/00item.png` rect `[362, 86, 28, 28]` size `[16, 16]`. `rom-sound` format
`png-game-wav`: `{"file": <a .wav path>, "seconds"}`, read as `dxlib-wav` is (RIFF WAVE, 8- or 16-bit PCM) and resampled
to the bank's rate. Cave Story+'s effects are `data/Sound/<n>.wav` (86, mostly 8-bit mono 22,050 Hz), La-Mulana's
`data/sound/se<nn>.wav` (167, 16-bit mono 24,000 Hz). `png-game-ogg`: `{"file": <an .ogg path>, "seconds"}` takes the
first seconds (20 at most) of a song: the music of both is Ogg Vorbis (Cave Story+
`data/Music/Soundtrack/<set>/<song>.ogg`, the sets `Remastered` (songs split into `<song>_intro.ogg` and `_loop.ogg`),
`Famitracks` and `Ridiculon`; the `CaveStory+` set's folder has a `+`, which a path cannot hold; La-Mulana
`data/music/<nn>/<nn>.ogg`, 44,100 Hz stereo). No decoder ships: the file goes on a pipe to ffmpeg (`ffmpegtools`, the
player's own or the one the Music tab fetches; forced to the Ogg demuxer, a stereo 44.1 kHz PCM16 WAVE back on a pipe),
and without ffmpeg the recipe stops with a message saying so. Not read: Cave Story+'s Organya songs
(`data/Music/Soundtrack/Organya/*.org`): Organya plays them on a table of 100 waveforms that is not a file of the
install (not found as raw data in `CaveStory+.exe` either).

### 18.6 La-Mulana 2

Installed by 2026-12-05 (the request expected it might not be) (`LaMulana2.exe`, `LaMulana2_Data/`, 2.9 GB): a Unity
2017.2.2f1 game (Mono), its art in Unity serialized files (`sharedassets*.assets`, `level*`, `resources.assets`; not
encrypted). **Read since 2026-12-06 as a `pc-game` source** (section 16: `"game_code": "LAMULANA2-STEAM"`, told by
`LaMulana2_Data/Managed/Assembly-CSharp.dll`'s sha256 `1c8bff6a...620e3c5`): section 16.3's Unity reader takes its
version 17 files, its Sprite Atlases (Lumisa is in one) and its FSB5 Vorbis sounds; `pc-frames`, `rom-icon` and
`pc-wav` as for Gestalt. A `png-game` source still refuses its folder, with a message naming the `pc-game` source.
Not read: the `level<n>` files (no `.assets` name in a path; the art is in `sharedassets<n>.assets`), sprites whose
texture is in another file, `holy`'s atlas sprites (rects not whole pixels).

### 18.7 Examples, checks

`examples/script_features/csplus_art` (Quote's cells 0-3 as an item's sprite, one palette a frame), `lamulana_art`
(Lemeza's body rects 0-3) and `csplus_lamulana_icons` (the Polar Star in sub-sheet cell 90, the Leather Whip in cell
91). `test_cavestory_lamulana.py`: a synthetic folder (a page with half-transparent shadows, an `.mdd`), cells, rects,
the `.mdd`, the key, the resources rules, a zip and a Unity folder refused and the params' refusals; on the Steam
installs, the files taken through a resources block, Quote's cells and Lemeza's `.mdd` rects read back from the made
sprite (both palette modes), both icons equal to Pillow's crop and shrink, an effect of each game as a bank, the start
of a song of each decoded by ffmpeg (when it is there), and La-Mulana 2 refused when it is installed.
**Not checked:** other releases (GOG's La-Mulana, the Nicalis Cave Story+ outside Steam) may differ in their pages'
hashes; a mod for them names their sha256 in another accept entry.

## 19. Konami's Steam Castlevania collections as sources (2026-12-05)

For a player who owns a
Castlevania game only through the Steam collections: the recipes written for the cartridge dumps (sections 12-14) run
on the collection's copy, read from the install in memory. Nothing is ever written into the install, copied into the
checkout or shipped; a mod carries only the sha256 values below.

### 19.1 Reading an install (`hodlib/m2collection.py`)

The player picks the collection's `game.exe` for a `gba-rom`, `nes-rom` or `nds-rom` source (the Mod Loader's file
dialog offers `.exe` for those kinds). `dumps.open_dump` opens it as a collection (`dumps._Collection`) when
`windata\alldata.psb.m` and `windata\alldata.bin` are beside it, and `resources.identify` tries each game the
collection holds of that kind, as if it were the dump, taking the first one an accept entry takes (a GBA or DS game is
skipped unread when its game code is in no accept entry). The format (M2's; the public MArchive tools describe it, the
code is our own):

| Item | Layout |
| --- | --- |
| `.m` file | u32 magic `mdf\0` (zlib), i32 unpacked size, then the zlib stream XORed from byte 8 with a key repeated: MT19937 `init_by_array` of the four little-endian u32 words of MD5(seed + the file's own name in lower case), its outputs as little-endian bytes, cut to the key length |
| keys | 64 bytes (Advance, Anniversary) or 92 (Dominus). The seed is Konami's and stands nowhere in our code, tests or notes: it is one of the strings in the collection's own `game.exe`. `m2collection.find_seed` tries the strings of the player's copy on the index, those nearest to the archive's name first (read only, under a second; kept in memory, never written down or shown) |
| `alldata.psb.m` | a PSB (M2's binary JSON, version 3: key-name trie, strings, streams, root) whose root is `{id: "archive", file_info: {name: [offset, size]}}` into `alldata.bin` (files 2048-aligned) |
| members | Advance: `system/roms/0N_<Circle|Byakuya|Akatsuki>_<US|EU|JP>.patch_<date>m.bin.m`; Anniversary: `system/roms/*.nes.m`; Dominus: `draNN/data/files.bin` (the NitroFS files) with `files_info.psb` (`list` of `{path, offset, bytes}`) and `bindata.psb` |

Caps: the index at most 4 MB packed (16 unpacked), a member 64 MB, 20,000 entries, PSB nesting 32; a damaged file
is a `DumpError` that says what was wrong.

### 19.2 What each collection holds, as the existing kinds read it

| Collection | Games read | How they map |
| --- | --- | --- |
| Advance | Circle of the Moon USA, Europe; Harmony of Dissonance USA, Europe, Japan; Aria of Sorrow USA, Europe, Japan (8 MB GBA ROMs) | each is its cartridge's ROM with 10-20 KB patched (the audio is not stripped): `gba_art.RELEASES` `<code>-ADV`, header the cartridge's code, `base` the release whose recipes it runs (`AAMP-ADV` runs `AAME`'s, `ACHP-ADV` `ACHE`'s, as the cartridges do), `differs` where it is not that release's (merged to 1 KB gaps). The Japanese Circle of the Moon (`AAMJ`) is refused, as its cartridge is |
| Anniversary | Castlevania, Simon's Quest, Dracula's Curse (USA) | `dumps.NES_COLLECTION`: the body's SHA-1 -> the USA game code, with `differs` (merged to 256-byte gaps); `nes_gfx.Sprites` refuses a recipe's own offsets (chr loads, a palette range, its table's entries) there. Simon's Quest differs in 38 bytes, Dracula's Curse in 376: every preset of `tools/nes_sprite_info.py` draws the cartridge's pixels. Castlevania's fixed bank is laid out anew (16 KB moved): its presets read their palettes there and are refused ("this recipe needs the cartridge ROM") |
| Dominus | Dawn of Sorrow `ACVE`, Portrait of Ruin `ACBE`, Order of Ecclesia `YR9E` | `dumps.CollectionNds`: the NitroFS files by path (1340, 2187 and 2496 files are the USA cartridges' byte for byte; the rest are title screens, a few models and menus, which a file's sha256 check refuses). A cartridge ROM range (a recipe's palette list in the game's code) is found by its bytes: the mod's sha256 of the range, looked for in `bindata.psb`'s `drgraph_palette` stream (u32 count, u32 0, count x (u32 1, u32 offset), then the lists as the cartridge has them; their names `c_<name>_pal` in `name_list.drgraph_palette_list`). The program code (`ftc/arm9.bin`, the overlays) is not there (the collection runs the games as PC code): a recipe reading it, or a palette `{ram}`, is refused. Its sound archives are served at the cartridge's paths (19.5) |

Not read: the Super Famicom, Mega Drive, Game Boy and Famicom ROMs (no source kind reads them), and the
collections' own art and music.

### 19.3 A mod that takes the collection's copy

| Kind | Accept entry |
| --- | --- |
| `gba-rom` | the cartridge's code and the collection ROM's own whole `sha256`, an entry beside the cartridge's; files are taken by range as from the cartridge (`{"offset": 0, "size": 8388608}`), the file's `sha256` per variant |
| `nes-rom` | the USA code (`NES-CV2-USA`, ...) and the collection body's `sha256`, an entry of its own |
| `nds-rom` | the USA code and `files` checks of NitroFS files the two share (an `so/` file): the same entry takes both. A palette list is a range `{offset, size}` with the cartridge's `sha256`; give it as `{"at", "size", "skip": 4}` in the recipe's `palettes` rather than `{"ram"}` |

The whole `sha256` of each copy (GBA: the 8 MB ROM; NES: the body, the iNES header not counted):

| Copy | sha256 |
| --- | --- |
| `AAME` (Advance) | `2ea06ceae0d1c6c2689551f8c596041e7aa42bd3264a22622385487977f4770e` |
| `AAMP` (Advance) | `086c9f17c03d56e82b04507c2f8c2947434643c0c377034c22560de68f52da18` |
| `ACHE` (Advance) | `ff27e065385994c427a89b8b4f1529aeafd484a1a08b7fed2859bf7e8e49c4fc` |
| `ACHP` (Advance) | `fd6bbbdb0f400888fe2acdef4b1cc9268ca271872e0409b0f50436a8ee37da28` |
| `ACHJ` (Advance) | `2606be0a3fae8f8f47331cf231bd98a991e1b656a7f51df0f162b2ae8161da6f` |
| `A2CE` (Advance) | `f80c131195ecd5845f83e8a51a5b63118b1ddce2ca66bff176b4e7b26c00763d` |
| `A2CP` (Advance) | `9455154ac80b1554ee856531e10636cd7b6fbee6a2c4727fec4761966667383d` |
| `A2CJ` (Advance) | `25ccd1467ab3bc8bcc85096fc673c54dfa9a885ad09f96454c960a974916ddf9` |
| `NES-CV2-USA` (Anniversary) | `f014d4746b2c16f27f87330827091d28720199b5d9d9f5f41cb1fd9f6d97e3f6` |
| `NES-CV3-USA` (Anniversary) | `37417bda9b0aa9136620eb7e061886c9a6ff215b60c18458982a11cf57d6192c` |

### 19.4 Checked (`hodlib/test_m2collection.py`)

Synthetic: MT19937's reference output, `.m` files and PSB documents written by the test and read back, damaged ones
refused; fake installs of each layout through `open_dump`, `resources.identify` and `extract` (a mod accepting only the
cartridge is refused with the games the collection holds; another program, an index no key opens, the wrong kind);
a DS range found by content, the code refused; the `-ADV` release chosen by SHA-1 and its differs refused; an NES load
in a differs range refused. On the installs (2026-12-05, read only): every Advance ROM is its pinned release (`AAMJ`
refused), and every GBA example of `rom_art/gba_examples.json` plus `cotm_worm.json` (CotM USA and Europe) makes the
cartridge's bytes from it; the NES presets draw the cartridge's pixels (Castlevania's refused, as above); Refectio and
Arma Custos (`ooe-sprite`), and Soma's and Jonathan's sprites from `tools/ds_sprite_info.py` with their palette list
as a ROM range, make the cartridge's bytes from the Dominus Collection.

### 19.5 Sound (`rom-sound`)

The same sources and capabilities as the cartridges'
(`cotm-convert`, `hodis-convert`, `aos-convert`, `dos-convert`, `por-convert`, `ooe-convert`); the Mod Loader's
browse prompt already offers a collection's `game.exe` for these kinds.

| Collection | What `rom-sound` reads |
| --- | --- |
| Advance | `m4a-song`. The collection replaces `m4aSongNumStart` and the engine code around it (it plays the music on the PC; CotM Europe: 0xC022B-0xC0643), so the signature scan finds nothing; the song table, the player table and the songs are where the cartridge has them. `gba_m4a.KNOWN_TABLES` gives each code's cartridge tables (song table, player table, sound mode, song count); `find_engine` uses them only when the signature is missing, with the scan's checks (players, every song header) and the song count required exactly. All eight Advance releases (`AAMJ` not: no cartridge to take its tables from) |
| Dominus | `sdat-strm`, `sdat-wave`. `draNN/data/sound_data_draNN_replace_<date>.sdat` (beside `files.bin`) is served as the cartridge's `sound_data.sdat` (DoS at the root, PoR `snddat/`, OoE `data/`: `m2collection.DS_SDAT_FOLDER`), PoR's `ds_data_hed.sdat` and `ds_data_vow.sdat` at `snddat/` (the cartridge's bytes). Against the USA cartridges: every wave archive, sequence and bank is the same; every stream too except the opening movie's (DoS `STRM_DSCASTLEVOP`, PoR `SE_SDS_MOVIE`: emptied) and OoE's 336 of 1102 streams (Shanoa's voices among them) re-encoded as IMA-ADPCM at about 43.6 kHz instead of 22.8 kHz (the same lengths) |
| Anniversary | `nes-sound` (section 14, rom-sound), `rom` `NES-CV1-USA` / `-CV2-` / `-CV3-` as for the cartridge; the sound player's bus refuses a read inside the copy's `differs` (`nes_gfx.differs`). Checked: every sound of the three copies plays, sound 3 and the last sample for sample as the cartridge's (`test_nes_sound.py`) |

A mod that takes the Dominus Collection's sounds names the file's own `sha256` (the archives differ from the
cartridge's): an accept entry of its own for the collection, before the cartridge's, with the `sound_data.sdat` check
below, and the file's `sha256` a map per variant. The Advance copies need nothing new: the 19.3 entry takes the whole ROM.

| File (Dominus) | Bytes | sha256 |
| --- | --- | --- |
| DoS `sound_data.sdat` (`dra01/data/sound_data_dra01_replace_231213.sdat`) | 11144832 | `83b17b24f7418a84f72d718d26784a17599a286bc3cb1c1088ebeb6d33c7520c` |
| PoR `snddat/sound_data.sdat` (`dra02/data/sound_data_dra02_replace_231213.sdat`) | 16728896 | `e0c66d07a246c72960510282042635bae08c31d2dd66e4cd4fae46f6e930c429` |
| OoE `data/sound_data.sdat` (`dra03/data/sound_data_dra03_replace_231219.sdat`) | 25331904 | `8bbcc19b495f7d4e2fb348ad765f16dab9845f6981029159503000607189c953` |

`romsound.ROM_PATH_RE` now lets a path's first part hold a dot: DoS's `sound_data.sdat` is at the root (the
cartridge's too, which no recipe could name before).

Checked (2026-12-05, read only): the cartridge's renders of 30 songs per Advance release equal the collection's; the
built-in `cotm_voices.json` from CotM USA and Europe and three songs across each other release's table make the
cartridge's banks byte for byte; 4-5 streams and a wave per Dominus game give the cartridge's samples (OoE: the wave,
and the streams decode to the cartridge's lengths); synthetic: the known tables found without the signature, refused
for a wrong count, a longer table or another code, and the replace SDAT served at the cartridge's path.

## 20. The Mod Loader's Art & Sounds page: browse a source, get a recipe (2026-12-05)

A page of the Mod Loader (`/artbrowser`, the **Art & Sounds** link in its top bar; it opens in its own browser tab, as
HoD Mods and Characters do) for mod makers: pick one of your own copies, browse its sprites, animations, icons and
sounds with previews, and get a ready snippet. Code: `tools/hodlib/artbrowse.py` (logic and routes), page
`tools/editor/static/artbrowser.{html,js,css}`; tests `tools/hodlib/test_artbrowse.py` (synthetic game folders, and
every dump and Steam install on the PC, read only) and `tools/modloader/test_artbrowser_page.py` (headless Edge).

- **Sources.** Added with the loader's own file dialog (the same kinds a resources block asks for: a ROM or a `.zip`
  of one, a disc image, a PC-98 disk image, a game's program in its install folder, a collection's `game.exe`). The
  list keeps each source's kind and path in `loader_data/art_browser.json` on this PC; nothing from the games is
  written anywhere. Previews (frames as PNG, sounds as WAV, icons) are made in memory for the page.
- **Games.** The kinds and games come from the readers' tables (`romart.ROMS`, `romsound.ROMS`,
  `item_icons.ROM_ICON_ROMS`): a source added to them appears here without a change to the page. A dump is told by
  its game code or volume id (GBA through `gba_art.codes`, a Double Pack's two games by its cart code); a codeless
  one (PC-98, DxLib, png-game) by the pins of the resources blocks the tools know, else every game of its kind is
  offered; a collection lists each held game.
- **Items.** Generic: every source, sound and icon that a known recipe names for that game (the tools' mods, built-in
  mods, `examples/`, `tools/hodlib/rom_art/`, mods added in the Mod Loader, the drafts open on the HoD Mods page),
  tagged *recipe*. Then what `artbrowse.FINDERS` lists in the dump, tagged *found*: the DS players
  (`tools/ds_sprite_info.py`'s tables), every SDAT stream and wave, every m4a song, the NES presets
  (`tools/nes_sprite_info.py`), a DxLib game's `.bmp` sheets and `.wav` files (into its `.dat` archives), a png-game's
  `.png` pages, a PC-98 disk's `.TBL` sheets, `.PPS` and `.PPT`/`.PPL` sounds. A found sheet's `cell` starts as the
  picture's size (the largest side up to the reader's limit that cuts it into whole cells).
- **Previews.** Each item's reader spec is shown as JSON and can be edited (cell size, palette, origin, ...); Show
  reads it again. Sprites: every frame (palette picker, zoom), the animations from the sprite's table, and the picked
  frames or an animation played in order. Sounds: played at 22,050 Hz mono as the recipe reads them (no trim or fade),
  20 s at most. Icons: the 16x16 icon; a DxLib or png-game frame can be made into an icon (its cell's rect).
  A reader's refusal (a collection copy that differs, a spec it doesn't take) is shown in its own words.
- **Snippet.** A fragment `{needs, resources, make | overlay}`: the resources block takes the files the recipe reads
  from this copy, each pinned by its sha256, with an accept entry that tells this release (the game code and up to 8
  files, the program first for a game folder; a whole ROM's sha256 for GBA and NES); checked by `resources.parse` and
  the kind's own parse. Sprites: a `rom-sprite` package `make` entry (`p_<name>.opd` in `package:data/<name>/`, pack
  `rows`, the frames in the order picked, the template `opd/skill/rbc/p_rbc08.opd`). Sounds: a `rom-sound` bank in
  `package:data/sound/` (several sounds ticked go in one bank). Icons: a `rom-icon` overlay on the chosen sheet and
  cell, its `expect_sha256` and `sha256` made from the game's sheet when the game's files are set up.
- **Add to draft.** Merges the fragment into a mod open on the HoD Mods page (only that draft changes; Save as there
  writes the file): `needs` added, a source the mod already has for the same game reused (its files' names follow),
  the make entry put in the chosen package (a mod without one is told to add one), an overlay given a free id. The
  page then shows the Mod Loader's own check of the mod.

Not here: Unity games (none read yet), recipes that read a DS game's code ranges in a collection (the readers find
those ranges by a sha256 only a recipe gives, section 19).

## 21. Soundtrack packs: a game's music from the player's own copy (2026-12-05)

A modder picks tracks from a game the tools read and exports a `.hodmusic` that carries no audio: only the recipe.
Each player's Mod Loader makes the music from their own copy (the ROM, a `.zip` of it, a Steam collection's
`game.exe`, a DxLib game's `.exe`) and installs the made copy like any music pack. Code: `tools/hodlib/rommusic.py`
(recipes, loops, banks), `tools/hodlib/nds_sseq.py` (a DS SDAT reader and sequence renderer), `gba_m4a.render_song`
(GBA, with `loop_tail` for the loop marks), `musicpack.py` (recipe packs), the Mod Loader's Music page and the Music
tab's **From a game** box. Tests: `tools/hodlib/test_rommusic.py` (synthetic SDAT, packs, drafts, loader, and the AoS
and DoS loops when `HOD_ROMS` holds the USA zips). Examples in the tools' source (four AoS songs, four DoS
sequences, 22 kHz mono).

**Sources** (`source.format`, by the game's kind in `romsound.ROMS`):

| format | games | what |
|---|---|---|
| `m4a-song {song}` | every GBA game in `romsound.ROMS` | an m4a song, `gba_m4a`'s renderer at 44.1 kHz, resampled |
| `sseq {sdat, seq}` | DoS, PoR, OoE (any region listed) | an SSEQ on its SBNK/SWAR, `nds_sseq` at the track's rate |
| `sdat-strm {sdat, strm}` | the DS games | an STRM stream, its own loop when it has one |
| `dxlib-wav {file}` | Rosenkreuzstilette, Freudenstachel | a `.wav` of the game (looped whole on `"auto"`) |
| `j2me-midi {file}` | Order of Shadows (J2ME `.jar`) | a MIDI resource (`"186"`), the tools' synth (looped whole on `"auto"`; section 22) |

`seq`/`strm` are a symbol name (`SDL_BGM_ARR1_`) or a number. The Music tab's list leaves out sequences under 64 bytes
(DoS has ten: silent stubs). A collection's `game.exe` opens as the pack's game; the Music tab opens its first game
the tools take music from (choose a ROM for another). Checked on the real Advance and Dominus Collections: both
example packs made from their `game.exe` give the ROMs' sha256 for every track (`test_rommusic.py`, `M2_STEAM`).

**Recipe** (`rommusic.parse`, the manifest's `recipe`): `{"rom": code, "rate", "channels", "tracks": [{cue, title,
titles, source, loop, seconds, gain_db, volume_db, rate, channels}]}`. Cues are `BGM_` + up to 27 of `A-Z0-9_`; rates
16000, 22050, 32000 or 44100; at most 64 tracks of at most 300 s. `loop` is `"auto"` (the song's own), `"none"` (plays
once) or `{start, end}` in seconds (at least half a second, inside the song).

**Loops ("auto").** A sequenced song's loop is its backward jump (m4a GOTO, SSEQ `0x94` back or an endless `FC`
loop). The renderer marks, per track, the frame where each jump's target first played; the loop runs from that frame
to the jump (the latest first jump of all the tracks, so every track is in its loop). Two seconds are rendered past
the jump; they are copied over the loop's start (the second pass, with the loop end's notes still sounding), and the
10 ms before the loop start are crossfaded into the loop end, so the jump back is seamless. A song that ends plays
once; one that neither loops nor ends within its seconds is refused (give `"none"` or a loop). Golden: AoS song 1
loops 36.549..97.393 s; DoS `SDL_BGM_ARR1_` 1.0..60.5 s, `ST01_` 6.98..83.51 s.

**Level.** Each track's peak is set to -1 dBFS, then `gain_db`; the cue's volume is the stage music's (90/180), then
`volume_db` (the Music tab's Loop & volume). Banks are PCM (XMA needs XACT, which a player may lack), made with
`xact.music_soundbank`/`music_wavebank` and a fixed build time, so the same ROM gives the same bytes.

**Pack** (`.hodmusic` `format_version` 2): `manifest.json` only, with `rom {code, name}`, `recipe`, and per track the
usual fields plus `sha256` (the wave bank as the author made it) and `bytes`; `needs_sound_heap_mib` as for any pack
(22 kHz mono fits the stock music room, 5,138,432 bytes, for songs up to about 2 minutes; stereo or 32 kHz tracks
mostly need the sound-heap mod). A soundtrack pack holds one game's tracks only: the Music tab locks its own-tracks
box once a game's track is in, and refuses a game's track in a pack of own tracks.

**The Mod Loader.** Added, a soundtrack pack is made at once from the copy of its game the player chose before
(`music_roms.json` in the loader's data), else its row says "Choose your copy…". Making runs in the background
(`POST /api/music/render {id, path}`; the row shows the step) and writes `loader_data/music/rendered/<id>.hodmusic`,
a normal format-1 pack, which Install puts in the game. A new version of the pack (same uuid, other bytes) is made
again by itself. A track whose sha256 differs from the pack's (another release of the game) is still made; the row
says which. Forget deletes the made copy too. Nothing is written into the player's game files or install.

**Levels.** Once installed, the pack's cues are in the Level Editor's music lists like any pack's
(`musicpack.installed_tracks`), for stage music and music zones.

**Accuracy.** GBA songs use the m4a renderer that the sound recipes already trust. The DS renderer follows the SDAT
sequencer (192 Hz updates, tempo per 240, dB/10 volume, ADSR, LFO, sweep, portamento, PSG and noise channels) but is
not the hardware mixer: levels and envelopes are close, not exact.

Not here: SotN's CD-DA/XA music (its disc tracks are not read yet), sequences that need the game's code to start
(sound effects driven by the program), and the per-track sha256 for other regions (the pack keeps the author's).

## 22. J2ME: Castlevania: Order of Shadows, the phone game (2026-12-05)

The player's copy is a Java phone game's
`.jar` (a zip of classes and data), or a `.zip` holding such `.jar` files. It is only read: never changed, extracted to
disk or run, and nothing from it is in a mod or in this checkout. Code: `tools/hodlib/j2me.py` (the `.jar`, its
formats, the MIDI rendering); tests `tools/hodlib/test_j2me.py` (synthetic, and golden against the player's files when
present: `OOS_JAR`, `OOS_ZIP`).

### 22.1 The two types (told from the files, 2026-12-05)

Both are v1.0.8 in English (manifest `MIDlet-Name: Castlevania Order of Shadows`, `MIDlet-Vendor: Konami Digital
Entertainment`, `MIDlet-Version: 1.0.8`):

| Build | Files | sha256 of the `.jar` | Entries |
| --- | --- | --- | --- |
| generic MIDP 2.0 | `Castlevania Order of Shadows (2008)(Konami Digital Entertainment)(v1.0.8).jar` in `Castlevania-Order-of-Shadows_J2ME_EN_v108.zip` | `a111a422...b123c60521` | 324: 62 classes |
| Motorola A1000 | `Castlevania-Order-of-Shadows_J2ME_EN_v108-Motorola-A1000.jar`, and `...(v1.0.8)(a).jar` in the same zip (the same file byte for byte) | `204914102c...cc857089fdd` | 332: 70 classes |

The A1000 build adds stand-ins for Motorola's `com/hellomoto/fullscreen` and Nokia's `com/nokia/mid/ui` and sound
classes; four game classes (`am`, `ba`, `d`, `e`) and the manifest differ. **Every one of the 261 data entries (the
numbered resources `0`-`259` and `metainfo.bin`) is the same in both**, so a recipe reads either, and a resources block
tells the game by `metainfo.bin`'s sha256 (`c0f8e1af...7b9fe08`). The dump kind `j2me-jar` opens a `.jar`, or a `.zip`
of them (the first `.jar` whose sha256 is a known build, else the first whose manifest names this game: build
`other`). The label says which build was read. Detection is by content (the manifest and `metainfo.bin`), so another
release of the game opens too; its files are pinned by sha256 like any dump's.

What cannot be read reliably: the manifest names `icon.png` (the phone menu's icon), which neither `.jar` holds; the
"DAC v1.0" files (`30`-`34`, behaviour scripts) are not decoded; the enemies' and Desmond's animations are stepped in
the game's code (and maybe the DAC files), not in data; boss sheets (`18`-`29`) are not placed as type-2 objects in the
rooms, so no data names them.

### 22.2 What the `.jar` holds

Worked out from the files and the game's classes (disassembled with the JDK's `javap`; class `ai` reads
`metainfo.bin`, `p` cuts pictures, `aw` and `g` place enemies). The module docstring of `j2me.py` has the byte layouts.

- `metainfo.bin` (big-endian): size, resource count (260), property bytes; a record per resource; then per resource
  its properties (ints and strings). A picture's are `[kind, frame width]`: with a width, its frames are cells that
  wide and the picture's full height, left to right; without one the picture is one frame. Kind 0 width 8: a room
  tileset (8x8 tiles in one row).
- Pictures (indexed PNG): `0`-`29`, `35`-`93`, `228`-`236`. Desmond is drawn in two parts the code puts together: `36`
  (upper body, 27 frames of 16x16) and `35` (legs, 12 frames of 16x16). `40`: the item icons (39 frames of 8x8; frame 0
  the Hamburger). `5`-`17` the enemies (below), `18`-`29` bosses and others.
- Rooms: 31, three resources each from `93`: the tileset, the tile map (big-endian `8, w, h`, then `w*h` tile numbers)
  and an `ssguile v1.1` file (little-endian: the cells' collision flags, then objects `type, count, x, y, values`).
  Type 2 objects are enemies: value 0 the kind (its line in `259`), value 3 its sheet's resource number.
- Enemy sheets placed in the rooms (name from `259`): 5 Skeleton, 6 Medusa Head, 7 Watcher, 8 Zombie, 9 Giant Armor,
  10 Fleaman, 11 Harpy, 12 Witch, 13 Bat, 14 Skeleton Archer, 15 Axe Armor, 16 Minotaur, 17 Giant Ghost.
- `186`-`227`: Standard MIDI files (the music and the effects). `237`-`259`: text (`258` item names, `259` enemy
  names).

### 22.3 Recipes (capability `oos-convert`, code `OOS-J2ME`, source kind `j2me-jar`)

A resources path is a resource's number (`"36"`) or `metainfo.bin`; nothing else in the `.jar` (classes, the manifest)
can be named. Accept entries: `{"game_code": "OOS-J2ME", "files": {"metainfo.bin": <sha256>}}`.

- `rom-sprite` source `j2me-frames`: `{"format": "j2me-frames", "file": "36"}`, frame n the picture's frame n as the
  game cuts it (needs `metainfo.bin` taken too), or `"rects": [[x, y, w, h], ...]` of its own (then `metainfo.bin` is
  not needed). Optional `origin`, `palette` (`sheet` or `cell`), `colours` (1-15) as `png-sheet` (18.4): trimmed,
  colours cut to 15, palette transparency kept.
- `rom-icon`: `{"cell", "file": "40", "frame": 3}` (a frame as the game cuts it) or `"rect": [x, y, w, h]`, optional
  `size` (nearest-neighbour, at most 16x16); centred in the cell.
- `rom-sound`: `{"format": "j2me-midi", "file": "186", "seconds": 6}`, the MIDI rendered by the tools' built-in synth
  (`import_music.synth_midi`: square, triangle and sine voices by program, noise drums; 44.1 kHz stereo, the same on
  every PC, no SoundFont), then the recipe's rate and channels. It is not the phone's sound: the phone's MIDI player
  and its instruments are not known, so tunes sound alike but not the same.
- `rom-music` (soundtrack packs, 21): `{"format": "j2me-midi", "file": "186"}`; `"loop": "auto"` loops the whole tune
  (MIDI 186 is 61 s), as the phone repeats it.

Examples: `examples/script_features/oos_art` (Desmond's first four upper-body frames as an item's sprite, and 6 s of
MIDI 186 as a bank) and `oos_icons` (item icon frame 3 in cell 94 of the sub sheet).

### 22.4 The tools

- **Level Editor** (ROM tiles): the `.jar` or the `.zip` is picked like a ROM; the 31 rooms are in sector 0, each one
  layer drawn from its tileset and map (every pixel opaque, as on the phone).
- **Enemy Maker** (Art: From a ROM...): table `oos` (`hodlib/rom_enemies/oos.json`, made by `python
  tools/rom_enemy_tables.py --oos <.jar or .zip>`) lists the 13 enemies above with their frames, palette 0 and no
  animations. Use gives such an enemy one stand-in animation, every frame in order at 8 ticks (so a patrol or a
  projectile still names one), and says so: make its own in the Anims tab. Its sounds are the 42 MIDI files by number;
  a few (206, 207) only start after a long silence, so Listen and Add, which take the first seconds, refuse them.
- **Mod Loader**: the dump kind is in the resources dialog ("J2ME phone games (.jar)"); the **Art & Sounds** page (20)
  lists every picture (enemy sheets named), every MIDI and the item icons, and makes snippets pinned by
  `metainfo.bin`.
- **Music tab** (soundtrack packs): the `.jar` or `.zip` opens as a game; its MIDI files are the tracks.
- **Character tools**: not plugged in. `charhost/romchar.py` reads DS sprites and their animation tables only;
  Order of Shadows has no animation data to map onto a host's moves. Desmond's frames are there for `rom-sprite`.

## 23. `rom-picture`: a whole picture as a `.png` (2026-12-27)

Why: a character's `menu_art` could only be files the mod carries, and Rusty's was a drawing that isn't ours to ship. Code:
`hodlib/rompicture.py` (params, run), `pc98.mag` (the format). Output `portrait.png`, `("picture", name)` as rom-icon's pictures.
`sharedchars.pictures_like` and `modcheck` treat it as a portrait: it is laid out like `menu_like`'s menu pictures.

**`.MAG` (MAKIchan Graphics 2):** `"MAKI02  "`, a comment up to `0x1A`, then the header: u8 0, machine, machine flag, screen mode
(bit 7: 256 colours, refused), u16 left, top, right, bottom, u32 offset of flag A, of flag B, size of flag B, offset and size of
the pixels; then 16 colours as G, R, B. All offsets count from the header. A line has a flag byte for every 8 pixels, two flags
of 4 pixels each. Flag A has a bit for each flag byte: 1 = it changes, by xor of flag B's next byte with the line above's. Flag 0:
the next two pixel bytes; 1 to 15: a copy from (left, up) in bytes and lines: (2,0) (4,0) (8,0) (0,1) (2,1) (0,2) (2,2) (4,2) (0,4)
(2,4) (4,4) (0,8) (2,8) (4,8) (0,16). All 58 `.MAG` pictures of 100 pixels and more on the English disk read by eye as pictures. The
`.MGX` files start `"MAKI02A "` and aren't read.
`VS6_01.MAG` (176x272, Rusty standing) is the same file in both releases, sha256 `367d5c42...176c`.

**Nathan's two dive kicks from the ROM** (`cotm-nathan-art` with `{"kicks": "rom"}`, 2026-12-27): compared pixel for pixel, the two pictures the mod
used to carry are pieces of the ROM's own frames (the straight kick: 198 px of resource 10 frame 4 and 94 px of resource 22 frame 0; the diagonal one: 217 px
of resource 22 frame 2 and 98 px of frame 0) with 6 and 7 pixels of the foot changed. `rom_art/nathan_kicks.json` says which pixels come from
where; `cotm_nathan.dive_kick_poses` cuts them. `p_nathan.opd` and its eight other files are byte for byte the same as with the pictures.
