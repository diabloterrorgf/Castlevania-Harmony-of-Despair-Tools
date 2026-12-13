# HoD Map Editor

A map and enemy editor for *Castlevania: Harmony of Despair* (Xbox 360), played through the
[Wrexxial's HarmonyRecomp](https://github.com/Wrexxial/HarmonyRecomp) PC recompilation.

New levels are installed as **new DLC packages**, so no original map is replaced. Each level shows up as an
extra chapter in Single Player and can use tiles, enemies and gimmicks from the base game and every
official DLC stage pack you own at once.

## Quick start for players

1. Download the release zip (`HoD-Editor-<version>.zip`). It holds the tools, the editor, the Mod Loader and the
   guide PDF, and no game files.
2. Unzip it next to the game's `harmonyrecomp.exe`.
3. Double-click **HoD Tools.exe** (the Mod Loader and the editor in one window). Nothing else to install.

The user guide is `docs/HoD Level Editor Guide.pdf` (source `docs/guide/guide.html`, rendered by
`tools/make_guide.py`).

## Requirements

* Wrexxial's [HarmonyRecomp](https://github.com/Wrexxial/HarmonyRecomp) v0.6.0. Start it once, so it installs its DLC
  packages before the editor builds its library.
* At least one official DLC installed (any of them) for Play, Test here, Install and chapter packages: a level's
  package header is copied from one. Without any, the editor says so at start, and building and saving levels still
  work.
* Your own copy of the game. This repository holds no game files.

How the tools find the game, and what Wrexxial's builds do to DLC packages:
[docs/README_DETAILS.md](docs/README_DETAILS.md#the-drop-in-package-how-the-tools-find-the-game).

## Features

* **Level Editor**: paint tiles and collision, set rooms, place enemies and gimmicks, link switches to doors.
  Press **H** in the editor for all shortcuts.
  * **Play** starts the game straight into your level (about 11-13 s). **Test here** puts the players at a clicked spot.
  * **Install** packs the level as a `.hodchapter` and installs it. **Import pack…** opens one again.
  * Walkthrough: [docs/README_DETAILS.md](docs/README_DETAILS.md#editor-walkthrough-this-checkout).
* **Mod Loader** (`start-modloader.cmd`, `tools/modloader/`): puts `.hodchapter` files into the game.
  **▶ Start the game** is the way to play with them: it checks every installed package, keeps Wrexxial's builds from
  deleting them, and confirms each chapter loaded.
  Details: [docs/README_DETAILS.md](docs/README_DETAILS.md#the-mod-loader).
* **Enemy Maker** (http://localhost:8765/enemies while the editor runs): custom enemies and clones of existing ones.
  They need the HoD proxy (`dxgi.dll`). See `docs/research/ENEMY_DLLS.md` and `docs/research/ENEMY_AI.md`.
* **Music**: import tracks and use them as a level's music (see the limits on music names below).
* **Online**: lobbies only note a level's extra package names ("DLC you don't have"). There is no set-code or
  online restriction for mods. Both players need the HoD proxy for levels with clones.
* **Behaviour mods**: Lua and WebAssembly mods that change how enemies act. See `docs/HODMOD_REFERENCE_FOR_AI.md`.
* **Game-sense actions** (`hodsense.py act`, not yet tried in the game): open chests, use and pick healing items,
  list the attacks, spells and Dual Crush usable now, cast them, and strike where an enemy will be. See
  `docs/HODSENSE_FOR_MOD_CREATORS.md`.

## Mods that come with the Mod Loader

These game mods are built in. Each one is off until you turn it on in the Mod Loader's **Mods** list. Start the game
from the Mod Loader (**▶ Start the game**) so they take effect. Most need the HoD proxy that comes with the tools.

| Mod | What it does |
| --- | --- |
| **Enhanced Level Editor Features** | What the editor's extras need: half and quarter collision blocks, warp mirror tags, the Jump Boots and Speed Boots pickups (jump height or speed ×2 for 10 s), a level's own stage time limit (3 to 99 minutes instead of 30:00) and music zones (a level can switch its music when a player walks into a zone). Turn it on for levels that use any of them. |
| **Survival arena** | Survival plays a Survival arena made with the editor instead of the game's own stage. |
| **Bigger sound and object memory** | Raises the sound memory (32 to 192 MiB, for longer music), the object memory (32, 48 or 64 MiB, for busier stages) and the file table (8192 files instead of 2048, so mods' art is not skipped). Experimental above 32 MiB of sound. |
| **Hitbox overlay** | Draws attack boxes, hurtboxes and collision over the stage. F8 all, F5 hitboxes, F9 hurtboxes, F1 collision. For testing. |
| **Practice mode** | For learning bosses and testing levels: HP and MP kept full, invincibility (Page Up), optional one-hit kills (Page Down), refill on Home, a status line with the last hit's damage and the room (Delete). Turns the Hitbox overlay on too. What you gain is saved as usual. Off online. |
| **Voice language per character** | English or Japanese voices for each character, host characters and bosses. |
| **Gamepad on message boxes** | A picks Yes and B picks No on the message boxes the game pops up in its own window (ImGui boxes), such as Exit Game. Those boxes took only the mouse, and some gamepads could not answer them. Needs an XInput pad. |
| **Charlotte: dive kick** | Gives Charlotte a dive kick, with frames of her own. After a double jump, hold Down and press Jump. |
| **Yoko: dive kick** | The same dive kick for Yoko, with frames of her own. |
| **Charlotte: triple jump** | Charlotte can jump twice in the air instead of once. Idea: Dana (danacrysalis). |

Online, some of them work per player: each hears their own music zones and voices and has their own clock. Each
mod's page in **HoD Mods** lists its options and what it needs.

## Screenshots

**Level Editor**, with the game's Chapter 1 open:

![The Level Editor: layer list on the left, tile palette below it, Chapter 1 on the map](docs/images/readme/level-editor.png)

**Mod Loader**: the package plan on the left, the mods on the right, **▶ Start the game** at the top:

![The Mod Loader main window: Packages, Mods, Chapters and Other DLC lists](docs/images/readme/mod-loader.png)

The Mod Loader's other tabs open from its header:

| Tab | What it is |
| --- | --- |
| **HoD Mods** | look inside a game mod (`.hodmod`): files, code, pictures, sounds |
| **Characters** | every state of a player character, with animation, boxes and sounds |
| **Art & Sounds** | browse sprites and sounds of your own copies of other games |

![HoD Mods tab: a game mod's details and its files](docs/images/readme/tab-hod-mods.png)

![Characters tab: Soma Cruz's states, animation and sounds](docs/images/readme/tab-characters.png)

![Art & Sounds tab: the sprites and animation frames of a Castlevania ROM](docs/images/readme/tab-art-and-sounds.png)

## Building from source

1. Double-click `start-editor.cmd`. The first run builds `library/` from your game files.
2. Click **New**, then pick a name and a size (at least 120×68 cells).
3. Paint, place enemies, then press **Play**.

To build the player package:

```
python tools/build_exe.py
python tools/build_host.py
python tools/make_package.py
```

The result is `dist/HoD-Editor-<version>.zip`.

Run the game from this checkout with `run-game.ps1`. To use another install of the game (for example Wrexxial's),
run `python tools/use_game.py <its harmonyrecomp.exe>`. More: [docs/README_DETAILS.md](docs/README_DETAILS.md#running-or-switching-the-game).

## What is where

| Path | Contents |
| --- | --- |
| `game/packages` | your original STFS packages (base, TU2, 13 DLC) |
| `game/game-data`, `game/content` | the imported game and DLC (HarmonyRecomp layout) |
| `library/` | extracted stages: layer PNGs, deduplicated 16 px tilesets, collision, placements, catalogs |
| `projects/` | editor projects (`*.json`); `projects/assets/` pictures usable as far backgrounds |
| `examples/` | Example Castle, a finished level with one of everything a player meets (copy it to `projects/` and its `music/` to `projects/music/` to open it; the release package leaves it out) and the console script that built it; `levels/`, example levels the editor copies into `projects/` once at its start (Group Switch Example: enemy-switch groups, made by `build_group_switch_example.py`; the package ships them) |
| `tools/hodlib/` | file formats: arc, dds, set/hit2/def, txrc text, package builder |
| `tools/editor/` | editor server + browser UI |
| `external/` | recomp sources (`hod-editor` branch) and the runtime SDK used by `build-runtime.cmd` |

File formats (`.arc`, layers, `hit2`, `set.dat`, `def.dat`, `txrc`):
[docs/README_DETAILS.md](docs/README_DETAILS.md#file-formats).

## Known limits

The short list. Every limit with its numbers is in
[docs/README_DETAILS.md](docs/README_DETAILS.md#known-limits).

| Limit | Value |
| --- | --- |
| Level size | at least 120×68 cells; at most about 8192×4096 pixels, each side rounded up to 1024 |
| Rooms | 255 |
| Enemy slots | 201 per stage load; 4,095 live objects |
| Object memory | 63–92 KB per enemy from an 18.4 MB budget (stock game); the editor warns |
| Custom enemies | 10 per level; package 9, 10 or 17-99 (above 20: no kill count in the Compendium) |
| Bosses | of the stock Dracula, Beelzebub, Legion and Ryukotsu (Origins), one per stage; Enemy Maker clones of them don't count |
| Music names | unique in the game: one installed level per imported track |

* Enemies notice players only in their own room.
* Drops are global per enemy type. Use chests or placed items for level loot.
* Two levels may share a chapter number, but they share one high-score record.

## License

GNU GPL version 3 or later (see `LICENSE`): use, change and share it, but a program that contains or is built from this code must be shared as open source under the GPLv3 too. The documentation and research data (`docs/`, `tools/hodlib/ai_originals/`) are under CC BY-SA 4.0 (`LICENSE-docs`). Levels, music packs and mods you make with the tools are yours, under any terms. Versions up to 0.5.5-SUPERALPHA were 0BSD. Dana's ported mods are under Dana's MIT License.

This is an unofficial fan tool, not affiliated with Konami. The repository contains no game
files, and you need your own copy of the game. See `NOTICE.md` for the game's trademarks, the screenshots in `docs/`,
and the third-party parts the drop-in package bundles.
