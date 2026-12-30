# OpenHoD

A static recompilation of **Castlevania: Harmony of Despair** (Xbox Live Arcade, title ID `58410A7A`) with mod support and online co-op. It is a fork of [HarmonyRecomp](https://github.com/Wrexxial/HarmonyRecomp), modelled on [NocturneRecomp](https://github.com/birabittoh/NocturneRecomp), on a changed copy of the [ReXGlue SDK](https://github.com/rexglue/rexglue-sdk) (graphics, audio and the Xbox system services; derived from [Xenia](https://github.com/xenia-project/xenia)). OPENHOD.md says what the fork added.

The PowerPC code of `default.xex` and the character modules is translated to C++ at build time, on your computer, from your copy of the game.

> **There is no game code and no game data to read here.** You need your own copy of the game, dumped from your own console or purchase. Never share `game/`, `assets/`, `dlc/`, `generated/`, a finished build, or this source after a build has completed it (see [The game's code](#the-games-code)): they contain the game or code derived from it.

**To play, use the HoD Tools** ([README](../../../README.md) at the top of this repository): they build, start and update the game for you. This page is for people who build OpenHoD from source.

## The game's code

Some files under `src/hod` are functions of the game with our changes in them. Here every stretch of the game's own lines is one line that names it:

```
//@game default sub_824A5920 1 135
	below = Odds(ctx.r4, frames);  // openhod: ...
//@game default sub_824A5920 136 5
```

After codegen has translated **your** game, `build.py` writes those lines back into the files (`scripts/game_copies.py`), and a checksum in each file's first line says that it came out as we built it. From then on the source holds parts of the game: **don't commit or share it.** `git checkout -- recomps/hodfork/HarmonyRecomp-sdk/src tools`, at the top of the repository, takes them out again (and your own changes there with them): a few of the tools' files are filled in, too.

More than a hundred whole files follow the game's functions step by step, or hold words and numbers of its program for a check or a test (`scripts/game_copies_locked.txt` names them). They are here only locked: packed, and mixed with the text of one of the translated functions. The same step opens them with your game; without it they can't be read.

## Building

You need Windows 10/11 x86-64, [Clang 22 or newer](https://github.com/llvm/llvm-project/releases), CMake, Ninja, Python, git and the Visual Studio 2022 Build Tools (C++), about 30 GB of space and some hours. `OPENHOD_SOURCE.md` at the top of this repository has the steps from the download on. In short:

1. Your game package goes into `game\` (exactly one file), your DLC packages and title update 2 into `dlc\` (see [DLC](#dlc)). **Title update 2 is needed.**
2. `python scripts\build.py`

`build.py` runs every step in order and skips what is already done:

1. Extract the game package into `assets\`, DLC packages into `assets\dlc\` and a title update over `assets\`
2. Check that the SDK in `..\rexglue-sdk\`, **next to** this folder, is the one of `sdk-pin.txt`. Plain upstream ReXGlue builds a game that misbehaves
3. Build and install the SDK, including the `rexglue` codegen tool (takes the longest)
4. Run codegen (about 2 minutes), output in `generated\`, and write the game's lines back into `src\`
5. Build the game into `out\build\win-amd64-release\`

Options: `--debug`, `--codegen-only`, `--force-codegen` (`python scripts\build.py --help` lists all). Codegen reruns automatically when the manifest, a `harmonyrecomp_*.toml`, the DLC set or the SDK pin change.

## Running

```powershell
cd out\build\win-amd64-release
.\OpenHoD.exe
```

The executable finds the game data by itself: `--title.game_root`, then `game_root` under `[title]` in `OpenHoD.toml` (a v0.8 `game_data_root` is moved there; a folder without `default.xex`, for example after the game moved, is skipped for that run), otherwise `assets` next to the exe or in the project folder.

Settings live in `OpenHoD.toml` next to the exe (copied there on the first build, your edits are kept). `license_mask = 1` reports the full game; without it the game runs as the trial version. The license of your purchase stays on your Xbox account and cannot be read by the recompiled game.

| Key | Function |
| --- | --- |
| F2 | FPS counter |
| F3 | SDK debug overlay (frame times) |
| F4 | All SDK runtime settings |
| F6 | Settings menu: graphics, controls, online, saves ("Save" writes `OpenHoD.toml`); its title shows your OpenHoD version |
| F11 | Borderless fullscreen on/off (remembered; the window size is not, the window opens at its default size) |
| F7 | Frame rate limit 30 / 60 FPS (for speedruns: glitches that need the console's frame drops) |
| `^` | Log console |

### Controls

A controller works out of the box, also in the game's system dialogs ("create a new save?", sign-in): D-pad or left stick to move, A to confirm, B to go back. Xbox and other XInput controllers are read through XInput every millisecond, others through SDL (`[hid] drivers = "xinput,sdl3"`). A tap shorter than a frame or a quick diagonal is not lost, and nothing is queued (the game reads the newest state). The buttons are remapped in HoD Tools, which writes `[remap] a = "B"` and so on into `OpenHoD.toml` before the start (`None` turns a game button off); the game has no remap screen. The remap applies everywhere the game reads the pad, its system dialogs included.

All connected controllers control player 1 (`[hid] shared_pads = true`, the default), so an extra device such as a wheel or the virtual pad of DS4Windows/Steam does not take over. To play several copies on one PC, each with its own controller, give each copy `[hid] only_pad = 1` to `4` (the controller's player light; HoD Tools does this for its instances, or `HOD_PAD=<n>`, with `<n>f` reading the controller only while that copy's window is in front).

Keyboard and mouse are off by default; switch them on in F6 > Controls > Keyboard & mouse (or `mnk_mode = true` in `OpenHoD.toml`):

| Key | Button | Key | Button |
| --- | --- | --- | --- |
| W A S D | Left stick | Arrow keys | D-pad |
| Space | A | Shift | B |
| R | X | E | Y |
| Q / F | LB / RB | Right / left mouse button | LT / RT |
| Escape | Start | Tab | Back |

Every key can be changed in F6 > Controls > Keyboard & mouse: click the key, then press the new key or mouse button. In the file they are `keybind_a = "J"`, `keybind_start = "Return"`, ...

### Saves and language

Save data is stored in `B13EBABEBABEBABE\58410A7A\00000001\dchd_savedata\` under the save folder: `user` beside the game, or `Documents\OpenHoD Saves` (`save_location` in `OpenHoD.toml`). **F6 > Saves** shows the folder, opens it, and makes a dated backup with one click (`save-backups\` in the save folder). Saves from an Xbox 360 are STFS packages; extracting their files (e.g. with Horizon or Velocity) into this folder might work but is untested, the game may check that the save belongs to the profile.

The game's language (text and voices) follows the Xbox 360 system language: F6 > Graphics > Language, then restart (`user_language` in `OpenHoD.toml`: 1 English, 2 Japanese, 3 German, 4 French, 5 Spanish, 6 Italian).

Logs are written to `logs\` next to the exe. If the game crashes, a `crash_*.txt` appears there as well; please attach it (and the matching log) to bug reports. The log leaves out the players' public internet addresses and the key of your direct code, and shortens Steam ids; it does have the players' names and the folder the game is in. The build also writes `OpenHoD.map`, which turns the addresses in a crash report into function names.

## Online co-op

On the Xbox 360 the game's co-op (up to six players) only works over Xbox Live. OpenHoD replaces the required services in `src/online/`. Steam and direct play need no server of ours; rooms by code need a small one:

- **Starting online:** the HoD Tools Mod Loader starts the game online for one start (Steam host/join, or direct IP host/join; command line `--hod.online`, `--hod.join`, `--hod.port`, `--hod.upnp`, `--hod.name`, `--hod.lobby`, `--hod.ipjoin`). Nothing is saved: the next plain start is offline. Without the Mod Loader the game plays offline.
- **Steam:** lobbies (friends, private or public), invites and "Join game"; the game's traffic goes through Valve's relays (SDR), so nobody sees another player's IP address.
- **Direct IP:** the host shares `ip:port#key` (the key is new each start); others join by typing it. The game asks the router to open the port (PCP, NAT-PMP, and UPnP on Windows) and closes it at the end; if the router doesn't, forward UDP port 47661. Behind a second router or a provider's shared address no port helps: use Steam. A Steam host may also take IP joiners. Every link is encrypted (GameNetworkingSockets, AES-GCM).
- **Room code:** the host gets a code like `K7QM-4XTR-9BHD`; others join by typing it. The game's traffic goes through Cloudflare's relay, so nobody sees another player's IP address, and no router setting is needed. A small server of ours only brings the players together: it gets half of the code, not the key, and passes on what it can't read. Mods and chapters are never sent this way. Command line: `--hod.online=code-host`, or `code-join` with `--hod.join=<code>`.
- **In the game:** each player has a fixed virtual address for the whole session; the game's own sockets, XNet, QoS and sessions run over these links with no extra receive hop, and online play runs at 60 FPS.
- **Mods:** players with different mods can play together; the Mod Loaders compare setups and can fetch the host's chapters and game mods ("Match the host's setup").

The log shows every step with `[online]`.


## DLC

The game's downloadable characters, stage packs and music packs are content packages, the files in `58410A7A/00000002/` of your console dump. They only work with **title update 2** (game version 2.04), the file in `58410A7A/000B0000/`: the DLC was built for the updated game, and version 1.04 crashes at the title screen as soon as DLC is installed. Without the title update the build therefore leaves the DLC out (with a warning). Use your own files:

1. Copy the DLC packages **and** the title update file into `dlc\` in the project folder (with the setup: into the folder you select as DLC folder). Subfolders are searched too, so you can select the `58410A7A` folder of a console dump (with `00000002` and `000B0000` inside); with the `00000002` folder, the title update in the neighbouring `000B0000` folder is found as well. The packages must be the original files: DLC unpacked by Xenia (folders with a `data` folder inside) or still zipped is not recognized, and the build says so.
2. Run `python scripts\build.py`. It applies the title update over `assets\`, unpacks the DLC into `assets\dlc\` and recompiles the code modules in it (characters, enemies, bosses, projectiles: about 100 modules with all DLC). This makes the build noticeably longer.
3. Start the game. On the first start the packages are installed into the runtime's content folder (this takes a moment); the log shows `[dlc] installed ...`.

Notes:

- The game installs every DLC package in the DLC folder and never deletes an installed one. A package whose code modules were not recompiled by this build (DLC added later, or a package the recompiler could not handle) stays installed but turned off, with a `[dlc] ... turned off` line in the log, because the game would crash calling into it; run the build again with it in the DLC folder and it is turned on. A module the mod host registers from `hodmods/modules.txt` counts as recompiled, and a package's own `hodmods/` folder (the HoD tools' host libraries for the mod host, not game code) is not checked. A build without the title update turns every DLC package off. A package the recompiler cannot handle is left out of the build with a warning instead of stopping it (`generated/dlc_skipped.txt`).
- The names of your DLC files don't matter: the 13 official packages are known by their content, installed under their own names, and a DLC that is there twice is used once. Online, the players' DLC is compared the same way, but for the six character DLC and the two music packs: a player without a character sees another one in its place, and everyone hears the music they picked themselves.
- The title update can also be used without DLC. To build version 1.04 although the update is in `dlc\`, set `HARMONYRECOMP_TITLE_UPDATE=0`.
- For online co-op, all players should use the same version (all with or all without the title update).

Tested with 12 DLC packages: the DLC characters and the Dracula's Castle, Legion and Getu-Fuma stages, also one after another. The 13th, the Lord of Flies stage, builds as well. If something crashes, please open an issue with the log and the crash report from `logs\`.

## Project layout

| Path | Content |
| --- | --- |
| `harmonyrecomp_manifest.base.toml` | Codegen entry: `default.xex` and the six character modules. `build.py` writes `harmonyrecomp_manifest.toml` from it (title update, DLC modules, each module's `function_table_base`) |
| `harmonyrecomp_config.toml` | Game-specific codegen settings (functions, CRT addresses, jump tables) for version 1.04 |
| `harmonyrecomp_config_tu2.toml` | The same for version 2.04 (title update 2) |
| `harmonyrecomp_dll*.toml` | Codegen settings per character module |
| `OpenHoD.toml` | Template for the runtime settings |
| `src/` | Host code: app, settings menu, controller remapping, crash reports, runtime fixes, DLC installation |
| `src/online/` | Online co-op: links (Steam, GameNetworkingSockets), mesh, Live replacement, sessions, game sockets, the Mod Loader pipe |
| `scripts/build.py` | Complete build |
| `scripts/extract_game.py` | STFS package extractor (game and DLC) |
| `sdk-pin.txt` | Our SDK fork's commit the project is built with (`build.py` checks it) |

## Technical notes

- `default.xex`: original name `dcHD_Master.exe`, version `0x00000104`, base `0x82000000`, size `0x960000`, entry `0x8263BA90`, XDK 2.0.9328.0.
- Character modules are XEX DLLs in `data\player_dll\` with fixed load addresses (Alucard `0x83000000`, Soma `0x83090000`, Jonathan `0x83120000`, Charlotte `0x831B0000`, Shanoa `0x83240000`, Axe Armor `0x83510000`).
- Every recompiled module has an indirect-call table in guest memory, normally right behind its image. The main table (~13 MB) would cover the character load addresses, so it lives at `0x8C000000`; the DLL modules' tables follow from `0x8D000000`. This needs the relocatable-table patches in `build.py`.
- `sub_8277ECF0` uses a byte jump table without bounds check; its 16 real entries are listed in `harmonyrecomp_config.toml`.
- The game's SDK changes are commits in our SDK fork (`sdk-pin.txt`), no longer patches applied by `build.py`. On ReXGlue v0.8 they were: switch tables in the function scanner, relocatable function tables, readable message box text, settings file escaping, stale handles cached in guest dispatcher headers (a crash source in online sessions), DLL modules that share a load address (the DLC bosses all load at `0x8BF00000`), functions only referenced from data tables in DLL modules, title update patches during codegen on Windows, unloading recompiled DLLs by their resolved path (otherwise replaying a DLC stage crashes), shutting down the input drivers before the window (otherwise closing the game corrupted the heap), a frame counter that counts only frames, and a configurable frame rate (`vsync_rate`).
- Title update 2 replaces the whole executable (nearly every function moved by about `+0x1C000`). Its config was rebuilt by instruction matching and by the same pointer/thunk scan that reproduces the 1.04 lists. The game reads the updated data from `update:`, which points to `assets` as well.
- DLC: about 100 code modules with fixed load addresses between `0x83000000` and `0x8BF80000`. Their indirect-call tables are packed by size from `0x8D000000` (see `CMakeLists.txt`).
- The game's frame clock is the guest vblank, made by a host thread that sleeps 1 ms at a time. The game sets Windows' timer resolution to 1 ms at start; with the default 15.6 ms the vblanks came in bursts and the game often ran at 30 FPS. The game measures time itself, so a higher frame rate limit is smoother, not faster.
- The online layer keeps the game's sockets virtual (no native socket) and implements overlapped `WSARecvFrom`/`WSASendTo`/`WSAGetOverlappedResult`, which the SDK only stubs.

## Credits

- [HarmonyRecomp](https://github.com/Wrexxial/HarmonyRecomp) and its contributors: the recompilation OpenHoD is built on
- [ReXGlue SDK](https://github.com/rexglue/rexglue-sdk) and [Xenia](https://github.com/xenia-project/xenia): recompiler and runtime
- [NocturneRecomp](https://github.com/birabittoh/NocturneRecomp): project structure and the original STFS extractor
- Xbox 360 structure layouts as documented by the Xenia project

## License

- HarmonyRecomp's code is under the BSD 3-Clause License, see [LICENSE](LICENSE). `scripts/extract_game.py` is based on MIT-licensed code, see `scripts/LICENSE-NocturneRecomp.txt`.
- What OpenHoD added (`src/hod`, `src/online` and our changes elsewhere) is under the GNU General Public License, version 3 or later, like the HoD Tools (`LICENSE` at the top of this repository). `src/hod/behaviour/proxy` holds files of the HoD Tools themselves.
- Lua, wasm3, WAMR, Monocypher and toml++ keep their own licenses, in their folders. `NOTICE.md` at the top of this repository lists every part.

Castlevania and Harmony of Despair are trademarks of Konami Digital Entertainment. This project is not affiliated with or endorsed by Konami or Microsoft.
