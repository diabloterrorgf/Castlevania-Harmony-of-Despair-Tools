# OpenHoD and HoD Tools: details

The technical detail behind the [README](../README.md). The README is the short version.

## Contents

1. [Building the game](#building-the-game)
2. [How the tools find the game](#how-the-tools-find-the-game)
3. [Editor walkthrough (this checkout)](#editor-walkthrough-this-checkout)
4. [Play, Test here, Install](#play-test-here-install)
5. [What OpenHoD adds to levels](#what-openhod-adds-to-levels)
6. [The Mod Loader](#the-mod-loader)
7. [File formats](#file-formats)
8. [Known limits](#known-limits)

## Building the game

OpenHoD's program is made from your own game file: a translator turns the Xbox program and the DLC's program parts into C++,
and a compiler makes a Windows program of it. The result holds the game's own program in another form, so don't share it.

You need Visual Studio 2022 Build Tools (C++; the build scripts look for it in its usual folder), Clang 22, CMake, Ninja, Git, Python
3.15, and these folders (the two source trees aren't in this repository yet):

| Folder | What |
| --- | --- |
| `recomps/hodfork/HarmonyRecomp/` | OpenHoD's sources |
| `recomps/hodfork/HarmonyRecomp/game/` | your game file (the large file without an ending) |
| `recomps/hodfork/HarmonyRecomp/dlc/` | your DLC and title update 2 |
| `recomps/hodfork/rexglue-sdk/` | the changed ReXGlue SDK, at the commit that `sdk-pin.txt` names |
| `toolchain/clang+llvm-22.1.8-x86_64-pc-windows-msvc/` | Clang 22.1.8, unpacked ([LLVM](https://github.com/llvm/llvm-project/releases)) |
| `recomps/hodfork/protobuf/` | [Protocol Buffers](https://github.com/protocolbuffers/protobuf), tag `v21.12` |
| `recomps/hodfork/gns/` | [GameNetworkingSockets](https://github.com/ValveSoftware/GameNetworkingSockets), tag `v1.6.1` |

1. `tools\recompfork\build-gns.cmd` builds the online library, once.
2. `tools\recompfork\build-hodfork.cmd FOLDER` builds the SDK if it has to, translates the game, compiles it and puts it into
   FOLDER, with an `openhod.json` that tells the tools what this build can do.
3. Start **HoD Tools.exe** (or `start-modloader.cmd`), open **Settings…** and press **Install or update OpenHoD…**: choose that folder
   (**Build**), a new or empty folder for the game (**New folder**), a folder with the unpacked game, the one that holds `data\stage`
   (**Game data**), and your **DLC folders**. Your own files are only read.
4. A newer build later: the same window, **Newer version**, then **Update (backs up first)**. **Roll back** puts the old one back. Saves,
   settings and mods stay.

Linux: `tools/recompfork/linux_build.sh` (docs/research/LINUX_BUILD.md). Android: `tools/recompfork/android_app.py`; the app holds the
translator and the compiler and makes the game on the device.

## How the tools find the game

The Mod Loader's **Settings…** (**Where is the game?**) decides, and the editor uses the same game. The tools can also be put next to the
game: they then find it, its data and its DLC folder themselves (`tools/hodlib/gamepaths.py`; a `paths.json` next to `tools/` comes first).

* The editor builds its library of tiles, enemies and music from your own files at the first start, and again when your official DLC changes.
* No official DLC is needed for Play, Test here, Install or chapter files: the tools make a level's small package header
  themselves. A level that uses a DLC's enemies, items or stages needs that DLC.
* `docs/HoD Level Editor Guide.pdf` is the user guide (source `docs/guide/guide.html`, made by `tools/make_guide.py`).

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
     and of the installed official DLC stages (a DLC room uses that DLC's tiles, so players need that DLC too) (`tools/hodlib/room_prefabs.py`, built from the library on first use; tiny, huge or mostly empty bounding boxes and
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

Press **H** in the editor for all shortcuts (V/B/E/R/A/L tools, 1–9 layers, Tab hides panels, arrows nudge).

## Play, Test here, Install

**Play** puts a copy of the level in chapter 32 (kept for the editor) and starts OpenHoD straight in it, without logos and menus. **▾** next
to Play picks the character and difficulty. **Test here** does the same with the players at a clicked spot.

**Install** packs the level as a `.hodchapter` and installs it: in the chapter it had, or the first free one, and a free package
number. A `.hodchapter` also carries the editor's copy of the level, so **Import pack…** opens one. The editor only builds on the game
and its official DLC, never on installed chapters of others.

## What OpenHoD adds to levels

The list with pictures is in the [README](../README.md#new-things-for-levels). All of it is built into OpenHoD; a
level that uses it carries what it needs, and the Mod Loader puts the parts into a start by itself.

**Collision** (Collision layer, group **Shapes**; painting one ticks **Extended collision** in Level settings). A cell is 16 × 16 px.

| Block | Where it is solid |
| --- | --- |
| Half block, left / right | 8 px wide, the full height |
| Quarter block, top or bottom, left or right | 8 × 8 px |
| One-way wall, stops going right / going left | the whole cell, for bodies moving that way only |
| One-way ceiling | the whole cell, from below only |
| One-way floor | its top: you jump up through it; Down + jump does nothing |
| Water hazard / bottom half | hurts in the whole cell / in the lower 8 px; the rest is water to swim in. OpenHoD only |
| Player-only stairs and ledges | 45°, or over 2 or 4 cells, dry or in water: solid ground for players, air for enemies |

* They count for every body, players and enemies. Only the player-only pieces tell them apart.
* Thrown weapons and shots pass one-way walls.
* The game's own list also has blocks no stage uses that work, such as **Half block, bottom**; the editor lists them apart.
* A room takes any number of different shapes on an OpenHoD build that lists `collision-cell-shapes`; elsewhere 16.
* Mods can add shapes of their own (free heights, ledges, spikes); a level with those needs that mod.

**Warp mirrors** (gimmick **warpMirror**, field **Behaviour**). Hidden: neither mirror is drawn, the prompt stays. "Enter" door:
the same with "Enter" as the prompt. Automatic: no prompt, one way, from this end. Off until switched on: not drawn and not
usable until the gimmick it is linked under sends "on".

**Jump Boots and Speed Boots** are eaten on touch and never go into the inventory. The body flashes while they work, faster
towards the end. Two different pairs work at the same time.

**Time limit:** whole minutes, 3 to 99. Online, all players have the level's limit.

**Music zones:** any part of the player counts. Walking out keeps the music; a boss's music still starts as usual. Where zones
overlap, the one lower in the list counts.

### The game's memory

| | Stock game | OpenHoD | Measured in the game |
| --- | --- | --- | --- |
| Sound memory: music, voices and effects, loaded whole | 16 MiB | grows in steps of at least 16 MiB when a sound doesn't fit; a step no longer used is given back | 44 MiB with a 27 MiB track |
| Object memory: enemies, shots, drops and everything else that moves | 24 MiB | grows when it is full; in a custom level it takes memory the game itself never uses, and the extra goes back at the stage's end | 1,375 MiB with 18,616 enemies |

* The real limits are the console's address space (objects: about 1.4 GB), and for sound one unbroken piece of its 512 MiB of
  graphics and sound memory for each track. The tools accept a track of up to 256 MiB; so long a one has not been tried.
* A custom level that needs more than there is still loads: the bosses and the enemies the stage waits for are made
  first, then others while there is room.
* An old mod list, profile or `copy.txt` that names a size does no harm: the size is ignored, with one line in the game's log.
* OpenHoD's list of loaded files grows too, so many mods' art fits.

## The Mod Loader

`start-modloader.cmd` (`tools/modloader/`) puts `.hodchapter` files into the game, and **▶ Start the game** is the way
to play with them:

* It checks every package the tools installed (package info, header, chapter data).
* It starts the game, and then checks in the game's own chapter list that every installed chapter loaded.

Its Packages list is a plan: ◀ (or a drag) puts a mod in the next free package number with a chapter filled in,
▲ ▼ move it to another number, its Chapter box takes any free chapter from 12 up (32 is kept for the editor's Play), and **Install** applies the whole plan at
once (`/api/apply`: checked first, then take-outs, moves and installs) once no two mods share a chapter or a package.

**Overlaps…** (`tools/modloader/conflicts.py`, the state's `overlaps`) lists the pairs of game mods that are on (and
installed music packs) that change the same things, with who wins where the loader decides it; informational only, it
never blocks Start. **Profiles…** (`tools/modloader/profiles.py`, `/api/profiles/*`, stored in
`tools/modloader/loader_data/profiles.json`) saves named sets of game mods with their order and options, switches
between them as Install does, and exports / imports them as `.hodprofile` files; missing mods are shown, not dropped.
**Check for updates** (`tools/modloader/modupdates.py`, `/api/modupdates/*`) asks the GitHub API, only on that click,
for the latest release of each mod whose manifest has `published`; Update downloads and adds it (the copy in use backed
up to `loader_data/hodmod_update_backups/`), Roll back puts the backup back.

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

These are OpenHoD's limits. The game's own chapters keep the ones they had.

**Levels**

| What | Limit | Why |
| --- | --- | --- |
| Smallest size | 120 × 68 cells | the camera shows 1920 × 1080 level pixels; in a smaller level the picture jumps near the middle line |
| Largest size | 4,095 cells a side, 4,194,304 in all | the tools' own choice. A test level of 4,095 × 4,095 ran in the game |
| Rooms | 65,535 in the editor | the game tells only 255 rooms apart (one byte in the map). Past that, the editor lets rooms that are at least 40 cells apart share a number. Rooms with a boss, a spawner, an enemy switch, a custom enemy or a few of the game's enemies (Succubus and White Dragon, for example) need one of their own; if the numbers don't suffice, the editor says so. A level with 308 rooms ran in the game (on the older PC build, not on OpenHoD) |
| Enemies | as many as memory allows (18,616 in a test level) | the bosses and the enemies the stage waits for are made first, then others while there is room |
| Live objects of every kind | 65,535 | the game's 16-bit handles |
| Kinds of custom enemies | 99 | the tools' numbers |
| Different collision shapes in one level | 65,535 | a 16-bit number for each cell |
| Switch groups | 65,535 | a 16-bit number |
| Chest pools | 1,000 with 1,000 items each | the tools' numbers |
| Own wall pictures | 100 of each kind, 1,024 × 1,024 px each | the tools' numbers |
| Level script | 1 MB | |
| Player starts | the first 6 are used | every difficulty needs one for solo and one for co-op |
| Time limit | 3 to 99 minutes | the clock has two digits |

**The game**

| What | Limit | Why |
| --- | --- | --- |
| Chapters and packages | as many as memory allows; their numbers go up to 999,999 | the tools' own choice. More than 99 levels at once ran in the game |
| Players online | 6 | |
| A name online | 15 letters | the game's own room for it |
| Object memory | about 1.4 GB | the console's address space |
| Sound and graphics memory | 512 MiB together | the console's |
| One music track | 256 MiB | the tools' own choice |
| Memory of one script mod | 16 MB | so that one mod can't take all of your PC's memory; at the limit the mod goes off and the log says why |

**How the game behaves**

* Enemies notice players only in their own room; several turn back at room edges. Dracula wakes when a player is in his room **and**
  within 192 px sideways (the editor shows that zone).
* What an enemy drops is set for its kind, everywhere in the game. Use chests or placed items for a level's own loot.
* A chest's two drop pools are the game's; **Level pools…** gives linked chests items of their own (docs/research/CHEST_POOLS.md).
* An imported track can be in one installed level at a time: for a second one, import it again under another title.
* Origins' Dracula, Beelzebub, Legion and Ryukotsu all want the same place in memory. A build with the feature `big-bosses-together`
  moves the second one, so they can share a stage; without it only one of them can be in a stage. Copies made in the Enemy Maker don't
  have this limit.
* Some gimmick settings are still edited as raw numbers.
