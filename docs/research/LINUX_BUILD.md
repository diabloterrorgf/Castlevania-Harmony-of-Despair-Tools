# OpenHoD on Linux: build, tests, what is left

**Status 2026-12-23:** OpenHoD builds for linux-x64 on a real Ubuntu 24.04 (WSL2 on this PC), with all its modules. The Mod Loader
installs it and starts a stand-in program with it, live link included. **The game reaches its title screen in Ubuntu** (2026-12-23, no graphics card; `STEAM_DECK_FIRST_RUN.md`), and has never run on a real one. Crash reports, the tools' helper programs, enemy
modules, Steam's code and a HoD Tools package work there too (offline). No Linux release exists. Rows: `T-recomp-fork-launcher-platforms`, `T-recomp-fork-linux-*`, `T-tools-linux-*`; game check: `C-fork-linux-first-run`.

## 1. Do it again
From PowerShell, in this checkout (sources and your game files come from here, everything is built in Ubuntu's own file system):

```powershell
$env:WSL_UTF8=1; wsl.exe -d Ubuntu-24.04 -u root -- bash "/mnt/c/Users/<you>/Desktop/HoD Map Editor/tools/recompfork/linux_build.sh" all
```

- **Steps:** `packages`, `sources`, `libs`, `sdk`, `game`, `helpers`, `tests`, or `all`; `package` apart (section 6). After a change: `sources game tests`; when `sdk-pin.txt` moved:
  `sources sdk game tests`. Only `packages` uses the network.
- **Times on this PC, busy, 4 jobs:** libraries 5 min, SDK 17 min, tests 25 min; the game's first build was not timed in one piece, a rebuild after a merge took 3 min.
- **Another branch:** `TOOLS_BRANCH` and `FORK_BRANCH` in the environment. `JOBS` (default 4; memory).
- **Result:** `/root/hod/recomps/hodfork/game_linux`. When nothing runs there any more: `wsl.exe --terminate Ubuntu-24.04` gives the memory back.
- **Calling WSL from PowerShell:** put commands in a script file. Quotes, `$` and backslashes inside `bash -c '...'` get lost on the way.
- Versions: Clang and LLD 22.1.8 (apt.llvm.org), GCC 13's libstdc++, CMake 3.28.3, OpenSSL 3.5.10, GameNetworkingSockets v1.6.1, protobuf v21.12.

## 2. What was tested (suites and package 2026-12-23, fork linux-rest 8f0b777d on sdk-newest 51bc2a55; the rest 2026-12-22, fork linux-build 64648360, SDK eaaa924a)

| What | Result |
|---|---|
| The fork's suites (`run_tests_linux.py`, reads the three `run_tests.cmd`) | all 339 that apply pass in one run of 15 minutes with 4 jobs (hod 301, online 33, app 5); those that test Windows itself are skipped by name |
| The SDK's own tests (`ctest`, target `unit_tests` built first; SDK 0360b058) | 2,857 of 2,857 pass |
| The build | every library found, no undefined symbol in a module, 79 `openhod_` functions exported for the modules, `openhod.json` says linux-x64 |
| Mod Loader (`test_linux_start.py`, also on Windows with a stand-in) | install, update, Settings, command line, environment, save folder, lock, instance 2, refusals |
| Mod Loader (`test_linux_start_game.py`, Linux only) | starts a program that holds the fork's own control channel: hello, online state, leave, exit code, found by `/proc`, API tokens |
| The Mod Loader's server on Ubuntu with the real build | the page's state loads, the build is recognised, mods are checked against it |

**Graphics:** `vulkaninfo` in this WSL2 shows only `llvmpipe` (Mesa's renderer on the processor, Vulkan 1.4): no graphics card. A first real
picture and any speed number need a Linux PC or a Steam Deck.

## 3. Different on Linux
- Program `harmonyrecomp`, modules `libharmonyrecomp_*.so`. Saves and DLC: `$XDG_DATA_HOME/harmonyrecomp`, else `~/.local/share/harmonyrecomp`.
- **Crash report** (`src/crash_log_linux.cpp`): same file and layout as on Windows. Names come from each library's own symbol table, no map file. A
  signal handler writes it, after the guest memory's handler and before the SDK's. A second fault inside it ends the report, not the game's exit.
- Live link and game API: Unix sockets in `$XDG_RUNTIME_DIR/openhod` (mode 0700), same hello and tokens.
- Mod Loader: `start-modloader.sh`. The game's F6 window opens it ("Open HoD Tools").
- Steam online: `libsteam_api.so` (Valve's, beside the game) is loaded when a Steam mode starts. Its callback structs are packed to 4 bytes, not 8: of
  those we read only `LobbyCreated_t`'s lobby moves. Tested with a stand-in library (`fake_steam_api.cpp`); never with Steam itself.
- **Keys for mods' scripts** (`hod.key`, the script panel's CTRL+INSERT): Linux has no `GetAsyncKeyState`, so `src/ui_overlays.cpp` listens to the
  window's key events and keeps them in `src/hod/windowkeys.h`; all are let go of when the focus changes. A key is its place on a US keyboard (the
  SDK's translation, as for F6): on other layouts letters differ from Windows. While a prompt is open its keys don't reach scripts.
- A write to a page that is read-only for good can't be caught (`platform/guarded.h`); the game does none.

## 4. Traps for the code
- libstdc++ brings in fewer headers than Windows' library: name each one you use (`<mutex>` for `unique_lock`, `<exception>`).
- A struct that holds a `std::vector` of a pair with itself needs its members defined after the struct (`ids/json_min.h`).
- `check_fork_linux.py` compiles the fork's sources for Linux on Windows, in about a minute and a half. It can't find the two kinds above.

## 5. Left
- The game's first start on a PC with a graphics card: `C-fork-linux-first-run`.
- A Steam lobby between a Linux and a Windows PC: `C-fork-linux-steam-lobby`.
- Mods' keys on a real screen: `C-fork-linux-script-keys`.
- Discord presence is a stub off Windows.

## 6. HoD Tools for Linux
- **Helpers:** `tools/build_linux_helpers.sh` puts hodxex, hodluac, hodwasmprep and wamrc into `tools/bin`. wamrc links Ubuntu's LLVM 20 in, so a
  player needs no LLVM. Scripts are compiled for `x86_64-linux` in a folder of their own in the cache.
- **Enemies:** the Enemy Maker builds modules there with Clang and the fork's Linux build tree (a clone and one from scratch: 12 s each).
- **Package:** `linux_build.sh sources package` -> `dist/linux/HoD Tools` and a `.tar.gz` (104 MB). About 14 min. It publishes nothing.
  `build_exe.py` compiles the tools, `make_linux_package.py` packs and checks them. Nuitka is the Windows checkout's copy: Ubuntu's is too old.
- **In it:** Mod Loader, Level Editor, Enemy Maker. **Not in it:** Game-sense, `hodtools test`, music packs (XACT), the Steam tunnel.
- **File dialogs:** kdialog or zenity, else Tk, else the player types the path.
- It needs glibc 2.39 (Ubuntu 24.04) or newer.
- **Traps:** WSL empties `/tmp` when it shuts down, which it does soon after the last command. Keep results under `/root/hod`.
