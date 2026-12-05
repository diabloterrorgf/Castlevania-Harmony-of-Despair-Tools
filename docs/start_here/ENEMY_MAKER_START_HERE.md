# Enemy Maker: start here

**Status 2026-12-05:** every kind is built offline (variants, clones, base-game copies, enemies made from scratch: M1-M5, own art, AI,
attack box, own shots, own sounds incl. a sound per shot, the boss setting). Packages 9, 10 and 17-99 are usable (`SAFE_PACKAGES`; ENEMY_DLLS.md "Kill counts").
Newest: ROM art and sound for from-scratch enemies (822d85d, 828b96d, part 2): Enemy Maker "From a ROM…", Mod Loader prompt, examples/rom_enemies,
reviewed; FROM_SCRATCH_ENEMY_DESIGN.md "As built". Game check PASS 2026-12-05 (game-test-results.md; it found and fixed pack_needs).
Owed in game: `enemy_maker_scripts/owed-game-tests.md` items 233-238 (boss, own sounds, attack-box hit, packages), 207, 226/230/231.
History: `ENEMY_MAKER_HISTORY.md` (older status blocks, struck-through done items).

Hand-over from the "Make-new-enemy tool for both recomps" session, 2026-11-22. Read this first, then the files it
points to. Everything targets **Wrexxial v0.6.0** (`recomps\wrexxial\game`); Dojutsu is dropped.

## 1. Purpose, scope, files owned

**Purpose:** the Enemy Maker tab of HoD Tools. It makes custom enemies for Harmony of Despair levels, in four kinds:
- **variants** (stats/drops of a DLC enemy);
- **clones** of DLC enemies (an own module, AI, colours, gravity);
- **base-game copies** (AI beside or instead of the class's own, colours, gravity, run by the HoD proxy);
- **enemies made from scratch** (own art, frames, hitboxes, animations, AI compiled to PowerPC; M1-M4).

**Owned code:**
- **Editor:** `tools/editor/enemymaker.py`, `tools/editor/static/enemies*.{html,js,css}` (enemies_ai.js, enemies_own.js).
- **Library:** `tools/hodlib/enemylib.py`, `customenemies.py`, `enemyclone.py`, `enemymodule.py`, `enemyai.py` (the script language + VM + preview), `aioriginals.py` and `ai_originals/`, `aiscenarios.py`, `enemypreview.py`, `procs.py` (the kill-by-path fix).
- **Engines:** `tools/enemyai/hodai_engine.cpp` (the DLC module engine), `hodai_vm.h`, `hodai_game.h`, `hodai_exe.h` (the base-clone engine run by the proxy; `kEngine` must equal `enemyproxy.EXE_ENGINE`).
- **From scratch:** everything under `tools/hodlib/scratch/` (ownedit, ownkind, ownstart, aicomp, ailib, guestlib, walker, ppcasm, ppcsim, XEX writer/checker, selftests).
- **Proxy side:** `tools/hodlib/enemyproxy.py` (the sync/settings side of the proxy).

**NOT mine any more:** `tools/hodproxy/` and `dxgi.dll` belong to the "HoD Proxy (dxgi.dll) owner" session, from 2026-11-22. Ask it for proxy changes; see `HOD_PROXY_START_HERE.md` and side-session-notes\local_dff61272-…\proxy-handover-from-enemy-maker.md.

## 2. Current state

Every kind is built: variants, clones, base-game copies, enemies made from scratch (M1-M5, own sounds, boss setting).
Releases and older commit notes: `ENEMY_MAKER_HISTORY.md`. Throwaway test levels and built test stores live in
projects/ (git-ignored or untracked), see section 7.

## 3. How it works (pointers)

- **Design and game facts:**
  - `docs/research/ENEMY_AI.md`: the AI language, both engines, the game's movement rules and gravity (section 4.9: the handle table at `*(0x8291D9F0)+0xAC`), base-game classes and their own AI.
  - `docs/research/ENEMY_DLLS.md`: DLC enemy DLLs, records, sprite caching by bare file name, per-copy sprite sets.
  - `docs/research/FROM_SCRATCH_ENEMY_DESIGN.md`: from-scratch enemies M1-M4, the PPC generator, guest slots, the M4 plan, and the user's decisions.
- **Language docs:**
  - `docs/research/AI_SCRIPT_REFERENCE.md` + `docs/research/ai_reference/`: the AI language annex in the guide PDF.
  - `docs/research/NEW_ENEMY_WALKTHROUGH.md`: a reskin walkthrough (a clone, not from scratch).
  - `docs/research/enemy_contract.json`: the 309-slot DLC enemy vtable contract (guestlib reads it at runtime; the package ships it).
- **Key rules:**
  - **Copy the engine:** the AI calls the game's own functions for every action; own code only as a last resort.
  - **Never edit or hook original base-game enemies/AI;** act only on copies (copied vtable per clone object).
  - **The game loads one sprite set per file name per stage.** So copies get unique same-length sprite names (`customenemies.rename_copy_sprites`).
  - **Game art in from-scratch enemies is a reference only, never embedded** (the user's decision): installs, chapters and share packs redraw it from the player's own files or refuse.

## 4. Build, test, run

- **Offline suites** (from `tools/`):
  - `python -m hodlib.scratch.selftest`: all from-scratch tests, 50 (2026-12-02: 49 pass; `opd` counts the game's
    sprite files and finds 325 of 395 on this PC's install, unrelated to the code).
  - `python -m hodlib.test_copy_sprites`.
  - `python -m unittest hodlib.test_procs_paths`.
  - `python tools/enemyai/vm_test.py`.
- **Browser suites:** `tools/editor/static/tests/*.js` (enemymaker, enemylib, customenemies, ownai, ownmaker, ownedit, ownflow, ownshots, ownshotslevel, ownsounds, ownboss, gravity, cereopen, previewgame, clonekit). Run them with `.venv/Scripts/python.exe -I tools/run_suites.py [name words]` (starts its own editor server and headless Edge on free ports, stops them by PID; `--list`, `--timeout S`). The older `docs/start_here/enemy_maker_scripts/runsuites.py` needs PORT edited by hand.
- **DLC module engine harness:** it lived in the scratchpad (fix168/harness, run_dlc.py, 1408 tests). It's not kept; rebuild one from enemyai/vm_test.* if needed.
- **Building modules:** the Enemy Maker's "Build modules". On Wrexxial it needs clone building set up first ("Set up clone building…": downloads Wrexxial's release package + toolchain after asking; MSVC needed). Dojutsu's release can't build.
- **In-game tests:** only with the user's go-ahead, through `C:\Users\<you>\Desktop\COMPUTER_TEST_LOCK.md`. Take it with a Log line, release with one, message the next session, close the game after every run, kill only your own PIDs.
  - Start Wrexxial through the editor's Play or `play_chapter.py --launch` with `gamepaths.launch_command`. NEVER through run-game.ps1, which refuses Wrexxial now.
  - Runner scripts: `docs/start_here/enemy_maker_scripts/` (gt.py: export + Play + per-frame memory reads; slot1.py: backup/restore of the game folder; run_coll.py, run168.py, run_slot9.py, run_m4.py). They have scratchpad paths inside, so adjust before use.
- **Owed tests and past results:** `docs/start_here/enemy_maker_scripts/owed-game-tests.md` and `game-test-results.md`, copies of the group notes.
- **Reviews:** one Sonnet high reviewer per change, ~5 minutes; repeat until two rounds in a row have no MAJOR, at most 3 (global rules 2026-11-28); minor-only counts as clean. Opus max only for a release. Example brief: `docs/start_here/enemy_maker_scripts/review_brief_example.md`.

## 5. Open items, known issues, decisions

**Open:**
- M5 for from-scratch enemies: own projectiles and a separate attack box built 2026-11-30, offline only
  (FROM_SCRATCH_ENEMY_DESIGN.md "M5"; shotlib.py; contract SHOT_MODULE_CONTRACT.md). The proxy's
  `dll/shot/dllshot<5>.dll` modules.txt line is committed (07c6b60; boot passed, b1ba9af); game-checked 2026-11-30
  but for the attack-box hit check (owed 237). Own sounds (shots too) built 2026-12-01 (028dfdb); the boss setting
  built 2026-12-02. Both owed in game (233-236).
- Owed in-game: 207 (compendium after a stage clear), 226/230/231 (collision: Ch1, online, setup copy).
- Follow-up (2026-12-05, Reserve 23): a refused `walls on` box is now only warned at export (build_package.walls_room_notes: the start space vs enemyclone.FLY_BOX; test_walls_room.py). A runtime note in hodproxy.log when the engine's box check keeps refusing (hodai_engine.cpp lift_step / wait_retry) needs a channel from the enemy module to the proxy that does not exist yet (and nothing mod-specific in the proxy): not done; design it with the engine owner if wanted.

**Known issues:**
- An old proxy plus a renamed copy alone = invisible copy (only with a hand-swapped dxgi.dll).
- Some own-AI states show the AI's anim briefly (items 155-157): mode 1 by design (both set animations); not the
  glide's cause.

**User decisions (verbatim where given):**
- From scratch: own C++/library engine; real PPC XEX; LLVM-only; no shooting until own projectiles.
- "Copying an enemy to fill in the gaps should just be a helper".
- "Allow game art but make it require dependency that the base game or dlc is installed".
- M4 then M5.
- Base-game AI: read-only, clones fine.
- Tests are fine: no more collision re-tests.

## 6. Standing rules

- No exe rebuilds or patches. Runtime changes only via the proxy, which is the proxy owner's now.
- Ask the user before committing (overnight windows may allow commits; follow what the user said then).
- Commit through a PRIVATE index: `GIT_INDEX_FILE=<tmp>; git read-tree HEAD`, stage only your files or hunks, then a plain `git commit`, unset, and `git restore --staged -- <those paths>`. Never `git add -A`, `.`, `-a`, or `-- <paths>`; leave shared files to the main session.
- CHANGELOG.md is CRLF: edit with the Edit tool or byte-safe code, never `sed -i`.
- Minor-only review rounds count as clean.
- Wrexxial only.
- Close the game after tests; kill only your own PIDs, never by image name.
- No game launches without the user's go-ahead.
- Don't put the user's name or personal data in modules or exports.
- Downloads only with the user's OK; never accept Microsoft's licence for them.

## 7. Notes and memory

- **Memory:** `C:\Users\<you>\.claude\projects\C--Users-<you>-Desktop-HoD-Map-Editor\memory\` (MEMORY.md index). Notable files: enemy-ai-plan, from-scratch-enemy-goal, from-scratch-next-2026-11-16, copy-the-engine, no-engine-on-base-game-ai, game-collision-bits, test-window-2026-11-23, proxy-owned-by-proxy-session.
- **Group notes:** `C:\Users\<you>\AppData\Roaming\Claude\side-session-notes\local_c47badf5-ccb1-446a-9e12-c0ecf4d1d9b7\`. Owed tests, results parts 1-34, summaries. Copies of the two main files are in `enemy_maker_scripts/`.
- **Test stores (git-ignored):** `projects/enemymods/` holds DLL_Gloop/Fungo/Snort (M1-M3 examples), DLL_APD3Z (M4 Spikelet), DLL_U4G7S (the Grave Ghoul gravity test clone), DLL_TTA9X (the Wickwalker reskin).
- **Test levels kept:** `projects/zz_test_scratch_m1..m3.json`, `zz_test_m4_ui.json`.
