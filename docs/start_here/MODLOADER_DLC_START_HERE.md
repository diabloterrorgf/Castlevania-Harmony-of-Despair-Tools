# Mod Loader: DLC names, DLC codes, launch check, page layout - start here

**Status (HEAD 2026-12-05):** DLC names/codes (DLC-0..10), the launch check and page layout are done and in game-tested
releases (0.4.0-ALPHA on). Later loader work (no in-place file writes, kinds, Clear Save Data Options, Steam Online,
behaviour mods, ROM-art sources incl. Dawn of Sorrow / Portrait of Ruin, the Art & Sounds page `/artbrowser`:
`hodlib/artbrowse.py`, ROM_ART_RECIPES.md 20) is logged in CHANGELOG.md; per-feature detail
and its owed game checks are in the history file (sections 8-10 there); a game-test row lists each check's result.
Steam Online: the game test on one PC (Windows Sandbox with a second Steam account, `work/steam_sandbox/README.md`)
PASS 2026-12-05; the two-PC test is still owed (findings in that game-test-results.md section).

History: MODLOADER_DLC_HISTORY.md (old status blocks, current-state 2026-11-22, sections 8-10).

Handover of the "Mod Loader: handle DLC files named over 42 characters" session (2026-11-22). Read this first, then
the files it points to.

## 1. Purpose and scope

The Mod Loader's handling of the official DLC on **Wrexxial's HarmonyRecomp v0.6.0** (the only supported runtime):

- **Long DLC file names.** Wrexxial installs a `dlc\` package file under the first 42 bytes of its name, then its
  removal pass compares that short name with the full names in `dlc_packages.txt`, deletes the installed copy and
  unpacks it again at every start (anything changed inside it is undone). The loader detects this and offers
  **Fix names** (rename file + list line to the short name). No runtime/exe change.
- **DLC error codes** DLC-0 ... DLC-10: why an official DLC shows "not installed", with a tooltip saying what to do.
- **Launch check timing**: the chapter-list check after "Start the game" waits for the main menu.
- **Loader page layout**: long-name banner, Other DLC rows, narrow-window rules.

Files owned (wholly):
- `tools/hodlib/dlcdiag.py` - the DLC codes (read-only diagnosis).
- `tools/modloader/test_dlcdiag.py`, `tools/modloader/test_longdlcnames.py` - offline tests.
- `docs/research/DLC_ERROR_CODES.md` - the code table players quote.
- `docs/research/WREXXIAL_ISSUE_DLC_LONG_NAMES.md` - upstream issue draft for Wrexxial (dropped by the user 2026-11-30: not filed).

Parts of shared files:
- `tools/hodlib/gamepaths.py`: block "DLC package files named over 42 characters" (`XCONTENT_NAME_MAX` ...
  `fix_long_dlc_names`, before `def detect()`), plus `import threading`.
- `tools/modloader/modloader.py`: `dlcdiag` in the hodlib import line; in `state()` the `dlc_long_names` /
  `dlc_long_note` / `dlc_long_error` and `dlc_diag` blocks; the reserved chapter slot's `"package"` field;
  route `/api/dlc/fix_names`; `_lobby_screen()` and the `title_t0` / `at_title` lines in `_watch_launch`.
- `tools/modloader/static/loader.js`: `renderLongDlcNames(st)` call in `refresh()`; `dlcCode`, `renderLongDlcNames`,
  `fixLongDlcNames`; the `#other` line in `renderRest`; `dlcCode()` in the package row and in `renderChapters`.
- `tools/modloader/static/loader.css`: everything from `.dlc-long {` to the end of the file.
- `CHANGELOG.md` (CRLF): 0.4.0-ALPHA > Mod Loader bullets "Why an official DLC is 'not installed'", "Fixed: false
  'not in the game's chapter list'", "Tidier Mod Loader page", "DLC package files named over 42 characters".

## 3. How it works (key facts)

- Source facts (Wrexxial v0.6.0, `recomps/wrexxial/HarmonyRecomp`): `src/dlc.cpp` (InstallDlcPackages: removal pass
  `built.count(name)` with the installed <=42-byte name; install pass; DlcIdOf), SDK
  `rexglue-sdk/include/rex/system/xam/content_manager.h` (`file_name_raw[42]`, silent truncation).
- `dlc_packages.txt`: `<file>\t<packageNN>` (or the file alone), case-sensitive, last line of a name wins; our own
  lines (HoDMod_NN/HoDEditor_NN/HoDMusic_NN) are kept by `gamepaths._keep_listed`, which leaves other lines alone.
- Fix names order: **list first**, then the file (rename, or delete a byte-identical long copy next to a short one;
  compared again uncached right before deleting). Short name = first 42 bytes minus trailing spaces/dots (Windows
  strips them; "S." opens "S", so such names are refused and never compared). Renaming is safe: recompiled DLC code
  is keyed by the path inside the package (build.py step_dlc), not the file name. Re-running the setup copies the
  long name back from the setup's DLC folder (the banner says so).
- DLC codes: chain and order in `docs/research/DLC_ERROR_CODES.md`. The setup (installer/MainForm.cs) keeps its DLC
  folder in `HKCU\Software\HarmonyRecomp\DlcDir` and writes `<game>\setup.log` ("DLC folder:", build output); each
  setup run builds the list from that folder only -> DLC-3 (the user's "installer cache" case). DLC-7 comes ONLY from
  the newest `<game>\logs\*.log` "User data:" line (a start from the loader always passes its own folder).
  Levels: DLC-0/1/4/7 info (grey), others warn (amber).
- Launch check: `_watch_launch` judges the chapter list only at LOBBY_SCREEN >= 2 (dev_unlock_lib), or 3 minutes after
  the base chapters appear if the screen stays at the title.

## 4. Build, test, run

- Offline: `.venv/Scripts/python.exe -I tools/modloader/test_longdlcnames.py` and `... test_dlcdiag.py` (temp
  folders only). Also `tools/modloader/test_music.py` touches the same loader.
- Page screenshots: run a loader on a throwaway fake game (pattern: patch `ml.config`, `ml._store`,
  `dlcdiag.package_info`; `ml.Server(("127.0.0.1", <free port>), ml.Handler)`), then headless Edge
  `msedge --headless=new --window-size=W,H --virtual-time-budget=6000 --screenshot=<png> http://localhost:<port>/`
  at 1280x800, 1024x700, 900x680. Check `document.documentElement.scrollWidth <= innerWidth`.
- In-game test (only with the user's go-ahead, shared lock `C:\Users\<you>\Desktop\COMPUTER_TEST_LOCK.md`): make a
  COPY (exe + DLLs + toml without dxgi.dll, assets, one package renamed to 44 chars, `user\` with only the save
  profile), list just that package, start the copy's exe directly with `--user_data_root`, `--game_data_root`,
  `--update_data_root` all inside the copy (never run-game.ps1), check `[dlc]` lines in the copy's `logs\`, run
  `gamepaths.fix_long_dlc_names(<copy exe>)`, start twice more; delete the copy afterwards.

## 5. Open items / suggestions

- Content folder box (Settings dialog, `tools/modloader/static/index.html`, `#su-root` placeholder "content folder
  (holds 0000000000000000\58410A7A)"): the user asked what `0000000000000000` is. It is the Xbox 360 content layout's
  "all profiles" owner ID (16 zeros = no profile XUID): DLC and other shared content live under
  `0000000000000000\58410A7A\00000002` (58410A7A = the game's title ID, 00000002 = marketplace content), while
  saves live under a profile's own ID (e.g. `B13EBABEBABEBABE`). Suggested wording: "Folder with your DLC and saves
  (the one that holds a 0000000000000000 folder; Wrexxial: the game's user folder)" plus a tooltip explaining the IDs.
- The upstream fix belongs in Wrexxial (compare by `ContentData(name).file_name()`): draft in
  `docs/research/WREXXIAL_ISSUE_DLC_LONG_NAMES.md`, dropped (user, 2026-11-30).
- Minor review leftovers (not done): an unlisted identical "S - Copy" of an official package is offered for deletion
  (harmless); (the "Dojutsu wording in DLC-0" note was stale: the text doesn't name it). Done 2026-11-30: content-folder wording + tooltip, pane
  headers wrap under 650 px, Cancel button for a waiting Start (`/api/launch/stop`; wait limit 3 h), a note for packages
  with item icon sheets (`icon_sheet_notes`). Owed game check: none (page only; headless-checked).

## 6. Standing rules

- The loader never writes a game file in place (user rule 2026-12-01): `hodmods.restore_files` replaced `sync_files`/`plain_of`/`disk_stack`; changed files are served through proxy redirects. The Steam room protocol (names only, never why) is in `MODLOADER_DLC_HISTORY.md` section 8.1.

- No exe/runtime rebuilds or patches (proxy DLLs only by the Enemy Maker session).
- Ask the user before committing. Commit through a PRIVATE index (`GIT_INDEX_FILE=<temp>`, `git read-tree HEAD`,
  stage only your files/hunks, `git apply --cached` for mixed files, plain `git commit`), then
  `git restore --staged -- <committed paths>` so the shared index can't revert it. Check `--stat` equals
  `--stat --ignore-cr-at-eol`. Never push, amend or reset the shared index.
- Reviews: 3 reviewers (medium/high/max, ~5 min each) per major change until two clean rounds in a row; only
  MAJOR/CRITICAL count, minor-only rounds are clean.
- CHANGELOG.md is CRLF; everything else LF. New changes go under "## Unreleased" (released version: 0.4.0-ALPHA).
- Wrexxial only (Dojutsu dropped). No game launches without the user's go-ahead; close the game after tests; kill
  only your own PIDs (never by image name). Never touch `recomps\wrexxial\game_fresh_v060` (the user's install).
- Write scripts with the Write tool (heredocs mangle backslashes); run Python as `.venv/Scripts/python.exe -I`.
- Message the sessions that share `modloader.py` / `loader.js` / `loader.css` before editing them.

## 7. Notes and memory

- In the repo (moved from the session notes folder, which may be deleted): `docs/research/DLC_ERROR_CODES_RESEARCH.md`
  (the setup/build/game chain) and `docs/start_here/modloader_dlc/after_*.png` (the tidied loader page at 1280x800
  and 900x680).
- Claude memory: `C:\Users\<you>\.claude\projects\C--Users-<you>-Desktop-HoD-Map-Editor\memory\` (index
  `MEMORY.md`; e.g. keep-line-endings, review-every-major-change, no-game-launch-until-told, dojutsu-dropped,
  shell-command-limits).
