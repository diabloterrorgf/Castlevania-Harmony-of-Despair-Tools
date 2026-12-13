# Level editor: start here

**Status (HEAD 388752f9, 2026-12-06):** the editor, Extended collision, Hard-mode strength, survival layer, music zones, boss rules and ROM tiles are built and offline-tested; game-test rows are in `enemy_maker_scripts/game-test-results.md`.
Last release: 0.8.1-SUPERALPHA (2026-12-06); work since is under `## Unreleased` in CHANGELOG.md (Behaviour API only, nothing editor-side).
**2026-12-13:** room-id reuse built (T-le-room-id-reuse): levels past 255 rooms export with reused game ids (`hodlib/roomids.py`, level format 12); game check C-le-room-id-reuse owed (kit `work/room_ids_1213/kits/room_ids.json`).
Open: `docs/start_here/TASKS.md` ## editor; checks: `C-editor-*` in `docs/research/TEST_STATUS_INDEX.md`; bugs and limits: `B-editor-*`. Two-player online for Extended collision and the survival layer passed 2026-12-05 (game-test-results.md). Music zones (version 3, whole-body trigger) game-checked 2026-12-05; see `MUSIC_SWITCH.md`.
ROM tiles (shipped in 0.8.0): tilesets and a far background from the player's own DoS/AoS ROMs, recipe-only in levels, packs and chapters; see `docs/research/ROM_TILES.md`.

History: LEVEL_EDITOR_HISTORY.md (old status, dated notes, per-commit narratives).

Handover for a new session that takes over the **level editor** work of "HoD Map Editor": the browser level editor,
its packages and share packs, the parts of the Mod Loader it needs, **Extended collision**, **Hard-mode enemy
strength** and the **user guide**. (Written 2026-11-22 by the session "HoD map & enemy editor (continue)".)

## 1. Purpose, scope, files

The editor makes Castlevania: Harmony of Despair levels for the PC recomp (Wrexxial's HarmonyRecomp; Dojutsu's is
dropped) and installs them as content packages; the Mod Loader installs `.hodchapter` files and built-in game mods.

Files this work owns (others edit some of them too: stage only your sections when committing):
- Editor UI: `tools/editor/static/editor.js`, `index.html`, `editor.css`; server `tools/editor/server.py`.
- Packages: `tools/hodlib/build_package.py` (stage/set files, `STRENGTH_DEFAULT`, `EXT_CODES`),
  `chapterpack.py` (`.hodchapter`, `FORMAT_*`, `NEEDABLE_HODMODS`), `sharepack.py` (share packs), `version.py`
  (`LEVEL_FORMAT` 8, `SHARE_PACK_VERSION` 6), `tilesets.py`, `stage.py`.
- Mod Loader parts: `tools/modloader/modloader.py` (`launch_game` needs check, `_proxy_features`, `_repack`),
  `tools/modloader/hodmods.py` (`CODE`, `features()`), `tools/hodlib/hodmod.py` (`.hodmod` format, `FEATURES`),
  `tools/modloader/static/loader.js` (`hodmodNeedNote`), `tools/make_hodmods.py` (`collision_shapes()`),
  `tools/modloader/mods/collision-shapes.hodmod`.
- Play: `tools/play_chapter.py` (`collision_request`, `--collision-shapes`).
- Guide: `docs/guide/guide.html` + shots, built by `tools/make_guide.py` into `docs/HoD Level Editor Guide.pdf`.
- Not mine: the HoD proxy (`tools/hodproxy/`, `tools/hodlib/enemyproxy.py`) and the Enemy Maker belong to the
  Enemy Maker session's line of work; music packs / sound heap to the music sessions.

## 3. How it works (key facts)

- **Collision** is one byte per 16×16 cell (room number in the high byte of the editor's `hit`). Codes and game-tested
  behaviour: the comment block at the top of `editor.js` (`COLLISION`), `docs/research/WATER_ARMC02_LEDGES.md`.
  Slopes ≤45°: height = offset + x ÷ 1/2/4.
- **Extended collision**: codes 0x11-0x16 (left/right halves, four 8×8 quarters), only with the level's
  `collision_ext`. Spec: `docs/research/COLLISION_SHAPES.md` (sections 1-3, 6). The game's own checks, ported by the
  proxy: `COLLISION_PROBES_FLOOR.md`, `COLLISION_PROBES_WALLS.md`. The built-in mod is a hodmod **feature** (no bytes):
  the Mod Loader / Play start the game with `HOD_COLLSHAPES=1` and `hodmods\collision-shapes.keep`; the proxy detours
  the cell read and the four probes (Wrexxial v0.6.0 only) after a boot self-check against the game's functions.
- **Enemy strength**: six big-endian floats after the player starts in `_set.dat` / `_set_hard.dat` (HP, attack,
  defence of enemies, then bosses), multiplied in `sub_82240538`; Hard default = Chapter 1's 4/4/1/2.75/4/2.
- **Official-AI Dracula preset** (clone of `DLL_FcDracula`, "OA Dracula", C-em-2) wanders far from the player
  (user, 2026-12-06). A level that uses it must keep him in a small room. That is a room layout matter, not an AI
  fail. The level check now warns when his copy's room is wider than 640 px
  (`DRACULA_ROOM_MAX`, suite `tests/draculaarea.js`).
- **Formats**: `version.py` notes for level formats 1-8 and share pack versions 1-6; `chapterpack.FORMATS`.

## 4. Build, test, run

- Python: `.venv/Scripts/python.exe` (the plain `python` lacks Nuitka and libs).
- Editor: `.venv/Scripts/python.exe tools/editor/server.py --port 8823` (pick a free port; others use 8797/8811),
  open `http://localhost:8823/`. In-page suites: `tools/editor/static/tests/*.js`, run in the page console:
  `await (await fetch('/static/tests/collext.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))`
  (collext 18, strength 31, e2e 24, qol 58 at last run; they need `projects/suite_ch1.json`, made by testlevel.js).
- **All browser suites in one command:** `.venv/Scripts/python.exe -I tools/run_suites.py [name words]` (free ports,
  headless Edge, per-suite pass/fail, `--list`, `--timeout S`, report `work/suite_report.txt`, exit 1 on failure; skips
  suites needing game files when `paths.json` has none). 2026-12-01: 43/48 passed; failing: collnames, full, gimfields, musictab.
- Python tests: `tools/hodlib/test_collshapes.py` (26).
- Mods: `.venv/Scripts/python.exe tools/make_hodmods.py --only collision-shapes`.
- Release: `tools/build_exe.py`, `tools/build_host.py`, `tools/make_package.py` (refuses stale exe/guide or an
  "Unreleased" changelog top), `tools/leakcheck.py`; guide `tools/make_guide.py`.
- In game: only with the user's go-ahead, holding `C:\Users\<you>\Desktop\COMPUTER_TEST_LOCK.md` (read the
  "Current holder" line; take it with a Log line, message the other sessions, release it the same way). Start the
  game only through the editor's Play or the Mod Loader (never `run-game.ps1` / `play_chapter` without `--launch`).
  Collision runner: `docs/start_here/level_editor_scripts/cxtest.py` (Play through your editor server, player
  feet = obj+2260/2264 via the handle table, enemy HP at stand-in +152, frames); test level builder
  `make_collshapes_level.py`, coloured tiles `collshapes_tiles.py`. Close the game after each run (own PID only).

## 5. Open items and the user's decisions

- Extended collision: done. User: "Tests are fine, stop re-doing the collision test" — the setup build
  (`wrexxial-v0.6.0`) stays marked untested; don't retest. ~~Not tried: two players online~~ (230 PASS online 2026-12-05).
- Limits: `B-editor-*` in `docs/research/proxy_notes/KNOWN_BUGS.md` (Play's copy is checked at Mod Loader Start
  since 2026-12-08, a note only; `B-editor-floating-quarter` fixed 2026-12-08: the space under it reads empty).
- Hard strength: done (×4 confirmed in game). The game's own Hard swaps only 3 enemy kinds in a few places; the user
  chose per-enemy swaps (On Hard row) over an automatic swap.
- Tasks and ideas: `docs/start_here/TASKS.md` ## editor.

## 6. Standing rules

- No exe rebuilds for players; the proxy is the Enemy Maker session's. Never edit or hook base-game enemies.
- Ask the user before committing (night windows may allow commits: follow the main session's rules then).
- Reviews: three reviewers (medium/high/max) per major change, until two rounds in a row have no major (minor-only
  rounds are clean); reviewers get ~5 minutes.
- Commits: `tools/safe_commit.py` (`docs/research/TODO_TRACKING.md` §4). Never push.
- Line endings: CHANGELOG.md CRLF, everything else LF; scripts keep each file's endings. Every change goes in
  CHANGELOG.md (newest section; a new "## Unreleased" after a release).
- Wrexxial only (Dojutsu dropped). Close the game after tests; kill only your own PIDs (never by image name).
  No game launches without the user's go-ahead.

## 7. Notes and memory

- Session memory: `C:\Users\<you>\.claude\projects\C--Users-<you>-Desktop-HoD-Map-Editor\memory\` (MEMORY.md index;
  e.g. extended-collision.md, game-collision-bits.md, partial-commits-shared-files.md, keep-line-endings.md).
- Shared notes of the session family: `C:\Users\<you>\AppData\Roaming\Claude\side-session-notes\local_c47badf5-ccb1-446a-9e12-c0ecf4d1d9b7\`
  (owed-game-tests.md items 224-231, collision-test-results-2026-11-15.md, the Enemy Maker's `tools/gt.py`).
- Research: `docs/research/` (COLLISION_*.md, ENEMY_AI.md 1.4 for stats, FAST_PLAY.md, CH1_RECREATION.md).
