# HoD Map Editor: details

The technical detail behind the [README](../README.md). The README is the short version.

## Contents

1. [The drop-in package: how the tools find the game](#the-drop-in-package-how-the-tools-find-the-game)
2. [Wrexxial's build and `dlc_packages.txt`](#wrexxials-build-and-dlc_packagestxt)
3. [Editor walkthrough (this checkout)](#editor-walkthrough-this-checkout)
4. [Play, Test here, Install](#play-test-here-install)
5. [The Mod Loader](#the-mod-loader)
6. [Running or switching the game](#running-or-switching-the-game)
7. [File formats](#file-formats)
8. [Known limits](#known-limits)

## The drop-in package: how the tools find the game

`python tools/build_exe.py`, `python tools/build_host.py`, then `python tools/make_package.py` build
`dist/HoD-Editor-<version>.zip` (the tools compiled into one program, the editor, the Mod Loader and the guide PDF; no
game files). Unzip it next to the game's `harmonyrecomp.exe` and double-click **HoD Tools.exe** (the Mod Loader and
the editor in one window): nothing else to install.

* The tools find the game data (launch scripts, `harmonyrecomp.toml`, `%LOCALAPPDATA%\HarmonyRecomp\game-data`) and
  the DLC/save folder (`Documents\harmonyrecomp`) themselves (`tools/hodlib/gamepaths.py`; `paths.json` next to
  `tools/` overrides).
* The editor builds its library from the player's own files on first start and again when the installed DLC changes.
* Play, Test here, Install and chapter packages need at least one official DLC installed (any of them: a level's
  package header is copied from one). Without any, the editor says so at start, and building and saving levels still
  work.
* Wrexxial's [HarmonyRecomp](https://github.com/Wrexxial/HarmonyRecomp) is found too: its game data is the `assets`
  folder next to the exe, and its DLC and saves are wherever a launch script next to the exe points `--user_data_root`
  (else `Documents\harmonyrecomp`). Its DLC packages are installed when the game first starts, so start it once
  before the editor builds its library.
* Play's automatic start is confirmed on Wrexxial's v0.5.1 and v0.6.0 (its v0.3.1 last stopped at the menu cursor
  before Start the Game).

The user guide is `docs/HoD Level Editor Guide.pdf` (source `docs/guide/guide.html`, rendered by
`tools/make_guide.py`).

## Wrexxial's build and `dlc_packages.txt`

Wrexxial's v0.3.2 and later delete, every time the game starts, each DLC package missing from the
`dlc_packages.txt` next to their exe (the packages that build compiled code for), installed levels included, also
those of another build sharing the DLC folder.

* Our packages hold no code, so the editor and the loader recognise such a build and list theirs in that file. They
  do it only in the list of the game they are set to use: another such build that shares the DLC folder and is
  started some other way still deletes them.
* `gamepaths.keep_listed` adds only `HoDMod_NN` / `HoDEditor_NN` lines; the build's own lines stay. This happens on
  every install, Play and start of either tool.
* Updating or rebuilding that game rewrites the file. Start the game from the loader (**▶ Start the game**), which
  puts the list right just before the start. A start any other way after an update deletes the levels (install them
  again from the loader's list).
* Online lobbies only note the extra names ("DLC you don't have").
* Background: `docs/research/WREXXIAL_DLC_CLEANUP.md`.

## Editor walkthrough (this checkout)

1. Double-click `start-editor.cmd` (first run builds `library/` from your game files).
2. **New** → name and size (one screen is 16×12 cells; at least 120×68, the game's view; the top-left 34×12 cells sit
   under the player's HUD, and the check warns about objects there). Levels have no chapter or
   package number: the mod loader assigns free ones on install (chapter 32 and package 31 are kept for Play).
3. Pick a **layer** on the left — the tools and palette below it follow the layer (as in LDtk):
   * **Background / Foreground tiles**: choose a tileset, drag over tiles for a brush, paint with **B** (palette tiles go
     into the layer you are on; **Paint into this layer** does the same for every other brush).
     **Copy from stage…** (top bar) grabs a whole piece of any chapter: tiles, physics, rooms, enemies, gimmicks.
     The tile palette shows each tileset laid out as in its stage (each tile where it first appears; **Packed**
     shows the plain tile order). **Rooms from the game** lists the rooms of the base game's six chapters
     and of the installed official DLC stages (a DLC room uses that DLC's tiles; players get them drawn in the level's package) (`tools/hodlib/room_prefabs.py`, built from the library on first use; tiny, huge or mostly empty bounding boxes and
     exact duplicates are left out); placing one copies its tiles, walls and collision and makes it a new room.
     The tileset list is grouped by level. The **Prefabs** tab holds named multi-tile pieces of the level's tileset
     (`prefabs/tilesets/<stage>.json`, `tools/hodlib/tile_prefabs.py`; committed, not shipped in the package): one click
     places a whole piece with its tile physics, **Select** (V) on its layer moves, copies and deletes it as one, and
     **Suggest…** lists tile groups the level repeats. Placed pieces are written into the tile grids at once and noted in
     the level file (`prefabs`, editor-only), so export and the game are unchanged. **Saved areas** (any tilesets, with
     objects, kept in `prefabs/`, grouped by the level they came from) paint as loose tiles.
   * **Collision** / **Rooms**: paint physics and camera rooms (**Auto rooms** makes one per screen).
   * **Enemies / Gimmicks**: search, click one, click the map. Select an object to edit it in the inspector on
     the right: facing, co-op/solo spawning, decoded behaviour flags, spawner counts, chest loot, links.
     Enemies carry their names from the Castlevania Wiki's Harmony of Despair bestiary next to the internal ones
     (`ENEMY_NAMES` in `editor.js`). Gimmicks are drawn with their pictures (`tools/extract_gimmick_sprites.py`,
     the look a parameter word picks); moving floors show their route, distance and time per pass, and a selected
     one shows its stops to drag (a **+** adds one, Alt-click removes one). Walking enemies, chests and push boxes land
     on the floor under the cursor (Alt: as clicked), with a preview before the click. Shift-click or Shift-drag selects
     several objects (move, nudge, duplicate, delete, facing and co-op/solo together); Shift+F zooms to the selection.
     Stage-wide gimmicks (at 0,0 with no place of their own) are listed in a tray on the map. Recent brushes sit under
     the tile tabs, the side panels can be dragged wider, and an unsaved level is kept in the browser every minute and
     offered back after a crash.
   * Gimmicks → **Script** view or the link tool (**L**): `switch → shutterV`, `footSwitch → bossDoor`, `light → warpFrame`.
4. Click the **level name** (top left) for title, music, background and size.
5. **Play**, **Test here** and **Install**: see the next section.

Press **H** in the editor for all shortcuts (V/B/E/R/A/L tools, 1–8 layers, Tab hides panels, arrows nudge).

## Play, Test here, Install

**Play** puts a copy of the level in chapter 32 (kept for the editor) and starts the game straight into it
(about 11-13 s): `tools/play_chapter.py` launches the game normally, so the player's controller works; the HoD
proxy (`tools/hodproxy`, a `dxgi.dll` placed next to the game) skips the logos and menus on Play's own starts
(docs/research/FAST_PLAY.md; an empty `hodmods/fastplay.off` turns it off), and Play follows the lobby in guest
memory and writes stage, difficulty and character there
(`tools/dev_unlock_lib.py`); **▾** next to Play picks the character and difficulty.

**Test here** does the same with the players at a clicked spot.

**Install** packs the level as a `.hodchapter` and installs it with the mod loader's
own code (`tools/editor/server.py` `install_level`): the chapter it had, or the first free one, and a free package
number. A `.hodchapter` also carries the editor's copy of the level (`editor/level.hodlevel.zip`), so **Import
pack…** opens one. The editor only builds on the game and its official DLC, never on installed user chapters.

## The Mod Loader

`start-modloader.cmd` (`tools/modloader/`) puts `.hodchapter` files into the game, and **▶ Start the game** is the way
to play with them:

* It checks every package the tools installed (package info, header, chapter data).
* It keeps a build that deletes unlisted DLC from deleting them (`dlc_packages.txt`, see above).
* It starts the game, and then reads the game's own chapter list from its memory (`dev_unlock_lib.stage_list`, once
  the main menu is up) to confirm every installed chapter loaded.

Its Packages list is a plan: ◀ (or a drag) puts a mod in the next free package number with a chapter filled in,
▲ ▼ move it to another number, its Chapter box takes any chapter 12–31, and **Install** applies the whole plan at
once (`/api/apply`: checked first, then take-outs, moves and installs) once no two mods share a chapter or a package.

**Overlaps…** (`tools/modloader/conflicts.py`, the state's `overlaps`) lists the pairs of game mods that are on (and
installed music packs) that change the same things, with who wins where the loader decides it; informational only, it
never blocks Start. **Profiles…** (`tools/modloader/profiles.py`, `/api/profiles/*`, stored in
`tools/modloader/loader_data/profiles.json`) saves named sets of game mods with their order and options, switches
between them as Install does, and exports / imports them as `.hodprofile` files; missing mods are shown, not dropped.
**Check for updates** (`tools/modloader/modupdates.py`, `/api/modupdates/*`) asks the GitHub API, only on that click,
for the latest release of each mod whose manifest has `published`; Update downloads and adds it (the copy in use backed
up to `loader_data/hodmod_update_backups/`), Roll back puts the backup back.

## Running or switching the game

Run the game with `run-game.ps1` (release build) or `run-game.ps1 -Exe build\runtime\harmonyrecomp.exe`
(self-built runtime with crash reporting). All paths stay inside this folder.

Another install (for example Wrexxial's HarmonyRecomp, built into `recomps\wrexxial\game` by
`recomps\wrexxial\build-wrexxial.cmd`, started with its `Play Harmony of Despair.cmd`): `python tools/use_game.py
<its harmonyrecomp.exe>` makes the editor, the mod loader and Play use it (`paths.json`), `--default` switches back.
Restart the editor and the loader after a switch. A game folder saved in the mod loader's Settings wins over
`paths.json` for the loader: choose the same game there (or delete `tools\modloader\loader_data\config.json`), or the
editor's Install refuses ("set to another game folder").

## File formats

* `.arc` — zlib container. Texture names inside must match the stage name.
* Stage layers — one 32-bit ARGB (or DXT3) DDS per layer; far background DXT1; minimap 16-bit A1R5G5B5.
* `*_hit.hit2` — 16 px cells, `room << 8 | collision` (3 solid, 4 hazard, 0x21 platform, slopes 0x41–0xF7: 0x4_ one cell, 0x8_/0xA_ two cells, 0xC_–0xF_ four cells; +2 ceiling, +4 rising, +8 water).
* `*_set.dat` — player starts, spawner areas, enemies, gimmicks. Enemy/player x = `pixel << 1 | facing`; spawner x1/x2 are plain pixels;
  enemy/player y is 14-bit, bit 14 = spawn only in co-op, bit 15 = only solo (a spawner's y has no such bits in the game's stages: in a solo
  test one with them spawned nothing; a gimmick's y is a plain
  signed 16-bit value; its co-op/solo gate is in its own flags). Enemy behaviour comes from its type's
  code plus one flags word (decoded per type in the editor). Spawner params: total, alive at once, floor snap,
  child flags.
  A `+` before a gimmick name makes it the child of the trigger above it.
* `stageNN_def.dat` — chapter number, title text id `(pkg*4)<<24 | 0x0C<<16`, minimap boss marker, music.
* `textresNN_<lang>.txrc` — XOR-masked UTF-8 strings; category 12 holds the chapter title.

## Known limits

* Enemies notice players only in their own room; several turn back at room edges. Dracula wakes when a
  player is in his room **and** within 192 px horizontally (the editor shows that zone).
* Drops are global per enemy type (shown read-only); use chests / placed items for level loot.
* A chest's two drop pools are the game's (item records carry a pool number, loaded for every stage), so a level can't
  change them; the editor lists their items, and **Level pools…** keeps named item lists in the level that linked
  chests get as their own items (docs/research/CHEST_POOLS.md).
* Two levels may share a chapter number: both are listed and play in single player, but they share one
  high-score / clear record and online lobbies pick the first.
* Some gimmick parameters are still edited as raw words.
* Music names must be unique in the game, so an imported track can be in one installed level at a time: for a second
  installed level, import the track again under another title. Imported names end in this installation's own id
  (`projects/music/creator_id.txt`), so two people's tracks with the same title don't clash. Example Castle's theme
  gets such a name at the editor's first start (`BGM_EX_CASTLE` becomes `BGM_U_EX_CASTLE_<id>`, and the levels that
  use it follow).
* Enemy slots: the game keeps 201 per stage load, counting placed enemies, every spawner's whole pool (made at
  load) and mimic chests; extras are dropped silently. Live objects of every kind share 4,095 handles.
* Every difficulty needs a player start for solo and for co-op play (none crashes the game); only the first 6 are used.
* Object memory (the game's own 24 MiB; the figures here are for that): every enemy instance takes 63–92 KB (bosses more; a bone pillar 127 KB or more) from an
  18.4 MB budget left after a stage loads; going over crashes the game while loading. The editor sums the
  measured costs (tools/editor/static/enemy_costs.json) and warns once less than 3.5 MB would be left, about the
  headroom the busiest shipped stage keeps for projectiles and drops. Doors, switches and other gimmicks
  take well under 1 KB each (counted as 0.5 KB; breakable-block grids 10 KB per block); tiles and collision don't count here.
  The game mod **Bigger sound and object memory** (experimental) can raise it to 32, 48 or 64 MiB; the level check
  knows that setting (`docs/research/OBJECT_HEAP.md`).
* Origins' Dracula, Beelzebub, Legion and the Ryukotsu boss (DLL_FcDracula, DLL_PsBeel, DLL_Region, DLL_Ryukotsu) load
  at one fixed address: one of them per stage. This holds for the stock ones: clones made in the
  Enemy Maker do not share that address (editor hint, `tools/editor/static/editor.js`).
* Rooms: 255 at most (8-bit ids).
* Custom enemies (an enemy's code with a level's own name, stats, drops, colours and bestiary entry): 10 per level.
  A variant borrows one of the 40 DLC enemy types (5 from one base; players need that DLC). A clone made in the
  Enemy Maker (http://localhost:8765/enemies) gets its own copy of the base's code as a native-code module and has
  no per-base limit; one of the 50 base-game enemy classes (`BASE_GAME` in `tools/hodlib/customenemies.py`) can be a data-only base (its own stats and bestiary entry,
  the original's look and moves). Clones and base-game ones need the HoD proxy (`dxgi.dll`, put next to the game by
  the editor and the Mod Loader; online, both players need it), and the tools ask before letting another person's
  module in. A level with custom enemies installs only into package 9, 10 or 17-99 (the loader tries 20, 19, 18, 17, 10, 9 first).
  The save keeps kill counts for 256 enemy entries, which covers packages up to 20: an enemy of a package above 20
  works, but the Monster Compendium shows it as never defeated. See docs/research/ENEMY_DLLS.md and docs/research/ENEMY_AI.md.
* Level size (measured in game): round each side's pixels up to 1024; the product must stay within
  8192×4096 or the game runs out of texture memory while loading. 512×256, 256×512 and 320×320 cells fit;
  352×352 and 512×512 do not. Install refuses levels that don't fit.
* Minimum level size 120×68 cells (measured in game): the camera shows 1920×1080 level pixels and stays inside
  the level. In a smaller level it lands on one edge or the other depending on which side of the middle line the
  players are, so near that line (960 px from the left / 540 px from the top) the picture jumps every frame.
  120×68 stays still and 119×67 already jumps; the size counts, not what is painted (a small level grown to
  128×72 with the extra space left empty is still). New and Resize never go below it; an older, smaller level
  gets an error in the level check and a red band on the map.
