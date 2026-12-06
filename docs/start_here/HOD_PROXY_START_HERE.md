# HoD proxy: start here

The "HoD Proxy" session's hand-over (updated 2026-12-05; history in `HOD_PROXY_HISTORY.md`). Read this first to pick the proxy work up again.
The session also owns Nathan's module code (`tools/nathanmodule/`).

## Status (2026-12-05)

- **Multi-instance test harness (2026-12-05):** `py -3.12 -I work\mi_harness.py run <2-6> --case room,c1,c2,c3 --lock-ok`
  starts N instances of `game_mi`, one ViGEm pad each, hosts + joins one at a time, collects logs and a peak-meter
  capture, stops by PID; the owed `mp_sandbox` checklist is scripted as cases. How-to: `MULTI_INSTANCE_HARNESS.md`.
- **Two copies on one PC (2026-12-05, Opus):** per-copy options `HOD_GAME_PORT` / `game_port` (`gameport.h`: the
  exe's WS2_32 bind/getsockname/closesocket slots; the game socket's 49000 binds elsewhere, getsockname says 49000;
  online rooms only) and `HOD_PAD` / `pad` (`padmap.h`: rexruntime's GetProcAddress slot wraps the XInput driver's
  functions, user 0 = pad n; `<n>f` = only while the window is in front; needs `input_backend = "xinput"`; with
  `HOD_PAD_OWNER=<name>` (tests, 2026-12-05) a `<n>f` copy reads its pad while shared memory `Local\<name>` names its
  HOD_INSTANCE instead, so windows stay in the background: `MULTI_INSTANCE_HARNESS.md`), read from the env or `hodmods\copy.txt`
  (`copyopts.h`); also `HOD_AUDIO_DEVICE` (`audiodev.h`: rexruntime's CoCreateInstance slot wraps the
  MMDeviceEnumerator, default render endpoint = the chosen id) and `HOD_INSTANCE` / `HOD_INSTANCE_DIR` (`instance.h`:
  title suffix; `<exe>\harmonyrecomp.toml` read/written as the instance's via msvcp140 `_Fiopen` slots; log folder).
  The Mod Loader's Start Instance 2-6 sets them (`tools/modloader/instances.py`). Tests `test_gameport.cpp` (115),
  `test_instance.cpp` (58). Design `LOCAL_COOP.md` section 5. Boot and G1-G4 PASS (2026-12-05, six in one room).
- **Character roster (2026-12-05, Opus, proxy half):** `roster.h` (hub feature "roster", mark `hodroster 1`; pure part
  `roster_core.h`, tests `test_roster.cpp`; dev probe `roster_probe.h` under `HOD_ROSTER_PROBE`) reads
  `HOD_FEATURE_DATA\roster.txt`, pulls bench records (ids 17-31) out of the character table after each build, swaps
  a seat on Character Select with **RB** (records, save rows, `redirects::set_alias` same-size aliases, art, engine
  `bh::char_swap`) and writes `characters.json` after each save. Design `docs/research/CHARACTER_ROSTER_DESIGN.md`.
  Game-tested 2026-12-05 (joint check with the Mod Loader half, game-test-results.md). **Online (2026-12-05, Opus):** a swap is told to the room as the game's message type 63 (`82441518` / `82613B68`), per-seat versions, the standing player's PC is the seat's authority, applied on Character Select or the stage enter (design §2b; `test_roster` peer simulation). Room test fixed after GT-2a (18935369: session interface + 2 members; `8243F6D0` reads off line in the lobby). Game (GT-2a rerun, two instances, 5ef4e83d): boot, swap seen, occupied seat, joiner PASS. **No bench (2026-12-05, user decision):** a room member on a seat whose character this PC doesn't have is shown as Axe Armor through the game's own unowned-DLC path (`8245C6E8` answers -1 at its four id-16 retry sites: `roster.h` `id_lookup`, design §2b). Game: PASS (GT-2a case 2, 9e9e67e5): Axe Armor in the lobby and a stage, no crash, both log lines.
- The proxy and the behaviour engine are built through the spec's steps; the last full account is the 2026-12-03 block in `HOD_PROXY_HISTORY.md` (body tint, pure kinds `hit_filter` / `cell_height` / `stat_curve`, collision_shapes v2, `air_jumps` / `backdash` / `kick`; K10 G1-G6 passed).
- Since then, in the proxy and game-checked: `hod.strike_touched` fix (759319b), online role / one-way stair / patrol-path review fixes (97f9d50, 18a74f2, d252657), host characters' select voice (e33c2ff), online players' own owner slots (726c9cc), Getsu host sword wave (e5dcb9f, game check PASS), `hod.voice_language` (95a6a48, game check PASS).
- 2026-12-05, game-checked (SB1-SB5 PASS, game-test-results.md): `hod.sound_bank` loads `package:` banks from the package's `DLCnn:` mount, and `hod.sound` answers true only when a loaded bank has the cue (behaviour/bh_soundfind.h, features.h; offline test tools\hodproxy\tests\harness\test_bh_soundfind.cpp). Spec section "Package sound banks". Found there: `hod.voice_language` set at load did not get Soma's Japanese bank queued in a fast-start chapter (her swapped cues are silent; `hod.sound` now answers false).
- Released proxy: the 0.8.1-SUPERALPHA build (2026-12-06, md5 909112a7, game-checked; `RELEASES_START_HERE.md`). Every new build needs the boot check (section 4). Owed in game: the equip-move EM items not yet PASS in game-test-results.md (EM2, EM6, EM9, EM10, EM12-EM14 passed), `hit_filter` enemy-shot `noshot` (5, 2) and the shield guard's tuple.
- History: `HOD_PROXY_HISTORY.md` (old status blocks, the engine's step-1 file table, the 3 review MAJORs, the steps plan, the build/test recipe; section 'Moved from START_HERE 2026-12-05').

## 1. What this session owns

- `tools/hodproxy/`:
  - `hodproxy.cpp`: the core (extra modules, base clones, Fast Play, boot);
  - `collshapes.h`: Extended collision;
  - `redirects.h`: CVHDmods file redirects;
  - `hub.h`, `hubcore.h`, `features.h`, `hubmasks.h` (generated by `gen_hubmasks.py`): the feature hub;
  - the ported features: `glyphs.h`, `shieldrod.h`, `familiars.h`, `cardicon.h`, `nathan.h`;
  - `behaviour/`: the behaviour engine (Lua + WebAssembly mods), step 1 + fixes (see §8);
  - `build.cmd`, `dxgi.def`, `test_collshapes.cpp` / `.py`.
- `tools/nathanmodule/` (Nathan's player-module code, DSS, terrain probes; tests in `test/`).
- The build output `tools/bin/hodproxy/dxgi.dll` (gitignored; built by `tools\hodproxy\build.cmd`).

**Not owned:** `tools/enemyai/hodai_exe.h` (the base-clone AI engine; `hodproxy.cpp` includes it, but
`hodai_exe.h` stays with this session per the 2026-11-22 handover), `hodlib/enemyproxy.py` (sync, placement, `*.keep`),
`play_chapter.py`, the Mod Loader. Other sessions ask the proxy owner for proxy changes.

**Features**, each fail-closed (an unknown build or a failed check logs "off (why)" and runs stock):
- **Extra modules:** after the exe's first `RegisterRecompiledModule`, registers the modules in
  `<exe>\hodmods\modules.txt` (only when its `runtime` line matches rexruntime). Also accepts Nathan's player-module
  line and the CotM enemies' seven shot-module lines (marks `hodplayermodule dlltest12`, `hodshotmodules cotm`).
- **Base clones** (stage hook H5, per-object vtables for "bcx" clones; never edits base-game enemies).
- **Fast Play** (`HOD_FASTPLAY` + `hodmods\fastplay.json`).
- **Extended collision** (`HOD_COLLSHAPES=1`): fingerprints, a boot self-check, 14-byte entry jumps.
- **Redirects** (`HOD_REDIRECTS=<table>`): the Mod Loader's overlays served by file redirection.
- **Feature hub** (`HOD_FEATURES=<ids>`): ordered handler chains on game functions, whitelist-decoded trampolines.
  Features: `glyphs` (refectio, arma-custos), `shield-rod`, `familiars`, `card-icon`, `nathan-dss`,
  `collision-guard` (Dana's collision lock + the request guard; implied whenever a mod's module is registered).
- **Release builds** carry the redirects and the hub since 0.5.0-SUPERALPHA (`-DHOD_FEATURE_REDIRECTS=1
  -DHOD_FEATURE_HUB=1` in `build.cmd`). Each still runs only when the Mod Loader sets its variable.

## 2. Current state

See the status at the top. The 2026-11-25 state (released proxies, the 0.5.1 AOB fingerprints, step 1's
first review and boot check) is in `HOD_PROXY_HISTORY.md`. The AOB warning lines are listed in §8.6.

## 3. Key facts

- **Hook points:** import slots (DllMain); guest functions through `FunctionDispatcher::SetFunction` at the first
  registration; direct calls through 14-byte entry jumps after a fingerprint check (collshapes) or the hub's
  trampolines.
- **Threads:** there is no single game thread. Every hooked function ran on 4+ worker threads (thread census,
  `c2249f5`, `-DHOD_THREAD_CENSUS=1`); whether calls overlap in time is unmeasured. Details:
  `docs/research/proxy_notes/RESEARCH_BEHAVIOUR_FACTS.md`.
- **Environment:** `HOD_FASTPLAY`, `HOD_COLLSHAPES=1` (+`_TRACE=1`), `HOD_REDIRECTS=<table>`, `HOD_FEATURES=<ids>`,
  `HOD_FEATURE_DATA=<folder>`, `HOD_BEHAVIOUR=<mods>` (dev builds with the engine).
- **Log:** `<exe>\hodmods\hodproxy.log`, rewritten each start. Play and the tools grep its lines: keep their wording
  stable (`hodproxy 2 (...)`, `modules: ...`, `baseclones: stage hook in place`, `fastplay: ...`,
  `collshapes: on/off (...)`, `redirects: on/off (...)`, `features: ...`, the warning lines above).
- **Recognition:** `kMark` ("dxgi.dll proxy for HarmonyRecomp enemy modules"), `hodredirects 1`, the module marks.
  Never change them.
- **Engine number:** `hodexe::kEngine` (2) must equal `enemyproxy.EXE_ENGINE`.
- **Nathan terrain:** floor push 823C2D80 (823C2340 is the water bit 0x08, not a floor); walls 823C2468/823C2720
  with flag 1. Levels with mod enemies use packages 9, 10 or 17-20 and copy the enemies' art at install (re-install
  after art changes).

## 4. Build and test

- **Shipped build:** `tools\hodproxy\build.cmd` (portable clang 20.1.8 in `toolchain\`, MSVC libs via
  `tools\vsenv.cmd`) -> `tools\bin\hodproxy\dxgi.dll`. `build_exe` compiles `tools/hodproxy` into the release, so
  anything there ships unless it sits behind a define.
- **Dev builds:** `work\proxy_dev\build_dev.cmd` (hub + redirects + harnesses), `build_census.cmd` (thread census),
  `tools\hodproxy\tests\harness\build_proxy.cmd` (+ the behaviour engine), `build_core/lua/wasm.cmd` (engine tests).
- **Vendored runtimes:** re-made from the tarballs by `tools/hodproxy/behaviour/vendor/apply_lua.py` and
  `apply_wasm3.py` (sources unpacked in `tools/hodproxy/tests/harness/src_lua` and `src_wasm3_main`; checksums in each
  `PATCHES.md`). wasm3's build flags: `tools/hodproxy/behaviour/vendor/flags.txt`.
- **Tests:** `work/proxy_dev/test_hub.py`, `test_hubmasks.py` (+ a player exe), `test_redirects.py`, the feature
  harnesses (`test_glyphs`, `test_shieldrod`, `test_familiars`, `test_nathan`, `test_cardicon`),
  `tools/hodproxy/test_collshapes.py`, `tools/nathanmodule/test` (75 pass), the behaviour tests above.
- **Boot check, every build** (a rebuild is never byte-identical): through the shared lock
  `C:\Users\<you>\Desktop\COMPUTER_TEST_LOCK.md`, on a game copy (`recomps\wrexxial\game_release` via the release
  kit's loader on port 8791, or `play_chapter.py --launch <gamepaths.launch_command>`); never `game_fresh_v060` or the
  dev install; pass = alive after ~25 s plus the expected log lines. Take the lock BEFORE writing into a game copy.
- **No `thread_local`:** it crashed the game at boot with a 66 KB DllMain. Keep DllMain small, buffers on the heap,
  no function-local statics with dynamic init (TlsAlloc slots are fine).

## 5. Open items and next steps

- **Behaviour engine: see section 8.** Each change: one Sonnet high review (two clean rounds, cap 3) and a boot check. The earlier step plan (old 8.3) is in `HOD_PROXY_HISTORY.md`.
- **Known bugs** (§8.7): `docs/research/proxy_notes/KNOWN_BUGS.md` (current list; the 0.5.0-era items are fixed or
  obsolete, see `KNOWN_BUGS_HISTORY.md`).
- **Owed game tests:** collision 226/230/231, base clones 162/163/168 (main group's `owed-game-tests.md`).
- **Minor follow-ups** (Enemy Maker hand-over): done 2026-11-30 except one: the moving-platform (object) paths are
  still not in the boot self-check (the game functions they call need the game's image, which the check runs before;
  moving the check later needs a game test). `build_exe` now keeps a dll built from the same sources
  (`--rebuild-proxy` forces a build).

## 6. Standing rules

- A new or changed WASM import must also update `tools/hodlib/wasmcheck.py` `HOD_IMPORTS` in the same commit (rule db639b3; full text in `HOD_PROXY_HISTORY.md`).

- **No exe or runtime rebuilds.** The proxy is the only native code, built by its owner.
- **Commits:** local only, never push. In shared files, use a private index (`GIT_INDEX_FILE=.git/index.mk`,
  `git read-tree HEAD`, add only your files, commit, then `git reset -q -- <files>`). Never the shared index,
  `git commit -- paths`, stash, reset or a branch switch.
- **Reviews:** one Sonnet high reviewer per change, about 5 minutes, until 2 clean rounds in a row, cap 3. The Opus
  max reviewer runs only when reviewing to ship a build, over every change since the last release (2026-11-28). (Only
  MINOR findings = clean). Wording issues and rare edge cases are MINOR. CVHDmods-style plans: finish the plan, then
  review.
- **Wrexxial v0.6.0 only** (Dojutsu dropped; `paths.json` points the checkout at Wrexxial).
- **Processes:** kill only your own PIDs, never by image name. Close the game and servers right after tests.
- **Launches:** no game launch without the user's go-ahead in chat; the shared lock; a game copy.
- **Base-game enemies:** never edit or hook their code or AI; clones are fine; gameplay interactions (hitting,
  blocking, destroying their shots) are fine.
- **Changelog:** every change in CHANGELOG.md (Unreleased); CHANGELOG.md is CRLF, everything else LF.
- **Python:** `-I`; write scripts with Write, not long heredocs (backslashes get mangled).

## 7. Where notes live

- **This file**, and `docs/research/proxy_notes/` (copies of the proxy session's side notes, 2026-11-25:
  `KNOWN_BUGS.md` (current bug list) and `KNOWN_BUGS_HISTORY.md` (old lists, retired 0.5.x files' facts),
  `BEHAVIOUR_ENGINE_STEP1.md`, `RESEARCH_BEHAVIOUR_FACTS.md`, `HOD_PROXY_FINAL_REVIEWS.md`,
  `NATHAN_PROXY_WORK.md`, `HANDBACK_PROXY_FIXES.md`, the
  Glyphs/Shield Rod/Familiars data notes, `CVHDMODS_INGAME_ITEM_TEST.md`,
  `cvhdmods-phase0.md`). The 2026-11-22 owner and hand-over notes are in `HOD_PROXY_HISTORY.md` (end).
- **The originals**, while they exist: `C:\Users\<you>\AppData\Roaming\Claude\side-session-notes\local_dff61272-...\`
  (CVHDmods group; also the plan session's `BEHAVIOUR_API_SPEC.md` and `CHARLOTTE_MODS_LUA_DRAFT.md` in
  `...\local_c47badf5-...\`).
- **Research docs:** `docs/research/FAST_PLAY.md`, `COLLISION_SHAPES.md`, `ENEMY_DLLS.md` §6-7, `ENEMY_AI.md`,
  `CVHDMODS_PLAN.md`, `GLYPHS_PORT.md`, `SHIELD_ROD_PORT.md`, `FAMILIARS_PORT.md`, `NATHAN_PORT.md`.
- **Uncommitted, mine:** nothing in the repo. Gitignored work folders: `work/proxy_dev`, `tools/hodproxy/tests/harness`
  (tests, build scripts, the unpacked Lua/wasm3 sources), `work/release_tests`, `work/release_kit`.

## 8. Behaviour engine: continuing it in a new session (written 2026-11-28 for the session that replaces this one)

The spec is `docs/research/behaviour_api/BEHAVIOUR_API_SPEC.md` (v0.2 + v0.3-v0.21, all settled; v0.21 H has the
step-1 facts). Read its "Next" section and v0.21 first. `tools/hodproxy` outside `behaviour/` is unchanged since
`38a5238`.

Sections 8.1-8.4 (the engine's file table, the 3 review MAJORs, steps 2+ and building / testing the engine) moved to `HOD_PROXY_HISTORY.md`.

### 8.5 Boot-check recipe (needs the user's go-ahead in chat)

1. Take `C:\Users\<you>\Desktop\COMPUTER_TEST_LOCK.md` before writing anything into a game copy (holder line from
   `none` to yours; detect CRLF/LF; write it from a .py file).
2. `python -I tools\hodproxy\tests\harness\bh_boot.py [seconds]`: it makes a fresh copy `recomps\wrexxial\game_bhboot` of
   `recomps\wrexxial\game` (never `game_fresh_v060`), puts `tools\hodproxy\tests\harness\out\proxy\dxgi.dll` in, starts the
   copy's exe with only `HOD_BEHAVIOUR=boot-check` (no Mod Loader), samples `Responding` every 3 s, then kills its own
   PID. (`work/release_tests/bh_boot.py` of 2026-11-25 is gone.)
3. Pass: `behaviour: engine api 1 (...)` and `behaviour: self-check passed (Lua ok, WebAssembly ok)` in the copy's
   `hodmods\hodproxy.log`, no early exit, no not-responding sample.
4. Release the lock; record the DLL's md5 in the status at the top. Any rebuild needs a new check.

### 8.6 The masks / `gen_hubmasks` workflow (AOB fingerprints, 0.5.1)

- **What it does:** `tools/hodproxy/gen_hubmasks.py` reads every hooked or checked function from Wrexxial v0.6.0's
  `harmonyrecomp.exe` and `.map` (default `recomps/wrexxial/game`): the features.h hook rows and hodproxy.cpp's
  `kCsFuncs`.
  - It masks the relocatable 4-byte fields with capstone: RIP-relative disp32, rel32 of call/jmp/jcc, `.reloc` DIR64.
  - It writes `tools/hodproxy/hubmasks.h` (47 functions, 1961 fields).
  - It asserts that the tables' raw fingerprints match the exe and that every hook row was parsed.
- **After adding a hook row:** re-run `python -I tools/hodproxy/gen_hubmasks.py`. Check another build with
  `--check <other harmonyrecomp.exe>` (exit 1 if any masked fingerprint differs).
- **Tests:** `python -I work/proxy_dev/test_hubmasks.py [player exe]` (our build, Dana's Setup build, a 1-byte change).
- **At boot:** `hub.h`'s `fingerprint_ok` takes the raw FNV-1a 64, else the masked one. A difference only warns (the
  lines in §2).
- **v0.18's hook catalogue** is data, not compiled in. Its entries can carry the same masked form (size, masked FNV,
  field offsets), made by the same script.

### 8.7 Known bugs

`docs/research/proxy_notes/KNOWN_BUGS.md` is the current list (2026-12-06): the collision lock's "held 20 ms" watch
line and the Mod Loader's Start-wait items. The old Nathan and CotM items (Tackle, terrain limits, kFeet) and the
Shield Rod deadlock are fixed or obsolete: `KNOWN_BUGS_HISTORY.md`.

The behaviour engine's own open bugs are the MAJORs in §8.2 (now in `HOD_PROXY_HISTORY.md`).
