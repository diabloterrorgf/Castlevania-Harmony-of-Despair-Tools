# HoD proxy: history

Moved out of `HOD_PROXY_START_HERE.md` on 2026-11-29.

## State on 2026-11-25

**Released:** 0.5.0, 0.5.1 and 0.5.2-SUPERALPHA (main session / 0.5.1 builder session built the packages).
- The 0.5.0 release proxy is built from `cf919ff` (boot check passed, per the main session).
- 0.5.1 added the AOB-style fingerprints (`2f297f8`, `bef9b3d`, `050f72c`; two clean review rounds; on
  `release/0.5.1-superalpha` as `af04d2e`). Boot check passed on `game_release` (the 0.5.1 session, 2026-11-25:
  collision-guard 3, nathan-dss 22, card-icon 6 hooks, self-check passed, no warnings, 53 s; plain start as Nathan in
  stage31_99, 51 s).
- `tools/bin/hodproxy/dxgi.dll` right now: md5 `ef9420b9`, built by the release sessions (check its log line before
  trusting it; every rebuild is a new binary).

**The AOB fingerprints (0.5.1):** a changed game function never blocks a feature; it logs one of:
- `features: warning: <feature id>: sub_XXXXXXXX differs from Wrexxial v0.6.0's (game update?): hooked anyway`
- `collshapes: warning: sub_XXXXXXXX differs from Wrexxial v0.6.0's (game update?): the self-check decides`
- `collshapes: warning: sub_XXXXXXXX differs from Wrexxial v0.6.0's (game update?): not covered by the self-check, used anyway`
Refused only when the function can't be hooked at all (no host function, under 32 readable bytes, a prologue the
decoder can't move). Details: `docs/research/proxy_notes/KNOWN_BUGS_HISTORY.md` "0.5.1 fingerprints" (the request file was retired 2026-12-06).

**Behaviour engine, step 1: committed `682dcb1` (local, not pushed), NOT reviewed yet.**
- The behaviour API spec (plan session's `BEHAVIOUR_API_SPEC.md`, v0.2 + v0.3-v0.17, v0.18 under review) "Next" 1:
  Lua 5.4.9 with 63 patches, wasm3 main@28ecb9af with 5 patches, handles, per-mod locks, snapshot tables, draw lists,
  CPU time guard, memory/stop rules. No script API, no game hooks yet.
- Compiled in only with `-DHOD_FEATURE_BEHAVIOUR=1` (dev: `work/behaviour_dev/build_proxy.cmd` ->
  `work/behaviour_dev/out/proxy/dxgi.dll`); runs only with `HOD_BEHAVIOUR` set (then a boot self-check of both
  runtimes). The release `build.cmd` is unchanged.
- Tests in `work/behaviour_dev` (gitignored): `test_bh_core` 53, `test_bh_lua` 57, `test_bh_wasm` 19, all pass.
  The dev DLL adds no static TLS (the CRT's 8 bytes, as the release DLL) and no exception/console-handler imports.
- **Review round 1:** the high reviewer reported 3 MAJORs (below, §5); the max reviewer was stopped unfinished when
  the user asked all sessions to stop. None is fixed yet. Rounds continue until two are clean in a row.
- **Boot-checked in game, 2026-11-25 22:51-23:00** (the user: "Do you need to do one check in-game? Do it if so"):
  dev DLL md5 `c5b4e917` on the copy `game_release` (`work/release_tests/bh_boot.py`, only `HOD_BEHAVIOUR` set), as
  Nathan in stage31_99. The log had `behaviour: engine api 1 (Lua 5.4.9, wasm3 28ecb9af)` and
  `behaviour: self-check passed (Lua ok, WebAssembly ok)`, with collision-guard on. The game ran for 30 s (alive.py:
  59 samples, none unchanged). The game was closed by PID and the copy's dxgi.dll restored (`6ea9c436`). Any rebuild
  after the review fixes needs its own boot check.
- The spec corrections found against the code are in `docs/research/proxy_notes/BEHAVIOUR_ENGINE_STEP1.md`
  (wasm3 v0.9.0 lacks metering; gas units; `<close>` guard moved to the VM; the CRT's TLS; and more). They were
  written for the plan session but **not yet sent** (the stop came first).

**Known bugs:** `docs/research/proxy_notes/KNOWN_BUGS.md` (the Tackle stops dashing after one MP refusal; small
terrain limits; the collision lock is not proven deadlock-free; Start-wait minors; Skeleton Bomber kFeet).

## The 3 step-1 review MAJORs as found (2026-11-25; fixed 2026-11-29)

1. **`bh_wasm.h:65` and `:89`: a wasm3 memory limit of 0 means "unlimited".** `wm_sync_memory` sets
   `c_m3Limit_MemoryBytes` to `now + room`, and `wm_load` sets it to `room`. Both are 0 when the mod's 16 MB is used
   and the module has 0 pages. wasm3 (`wasm3/m3_env.c`: `ResizeMemory` only enforces a non-zero limit) then lets
   `memory.grow` reach 65536 pages (4 GB) in the game process before the post-call check runs.
   **Fix:** never pass 0. When the limit would be 0, refuse the load or call (fail closed, "memory cap"), or pass 1.
   Test: fill the mod's cap from Lua (or set `mem.total = cap`), then a WASM module with 0 initial pages calls
   `memory.grow(1)`: it must get -1 (or the load is refused).
2. **`bh_lua.h:405` (nested entries in `lm_call`): nested work is never charged.** On a nested exit,
   `lm->budget_left = saved.budget_left` throws away what the nested call spent (spec v0.17: the nested call's
   instructions are part of the outer budget). And `:417` re-arms the hook with `kHookStep` instead of the outer
   entry's remaining count (v0.16: save and restore it).
   **Fix:** at nested entry save `bh_hookcount(L)`. On nested exit keep `lm->budget_left` as the nested call left it,
   minus the part of its last hook step that ran (`kHookStep - bh_hookcount(L)`), then re-arm the hook with the saved
   count. Also save and restore `lm->dropped` in `LuaEntryState` (MINOR).
   Test: `for i=1,1e6 do nest(function() for j=1,190000 do end end) end` must end in a fatal budget stop.
3. **`bh_lua.h:519-527` (`lm_load`), also `bh_engine.h:52` (`self_check`) and the tests' `run()`: Lua calls that can
   raise run outside any protected call.** `lua_newuserdatauv`, `lua_setfield(LUA_REGISTRYINDEX, ...)`,
   `lua_pushstring(L, scripts[i].id)` and `lua_getglobal` can raise (a memory refusal near the cap; a script
   `__index` on `_G`). With no handler, `lm_panic` returns and Lua calls `abort()`: the game process dies.
   **Fix:** move all of it inside protected C functions run through `lm_call`. For example, an `lm_load_protected`
   C function, pushed with `lua_pushcfunction` (a light C function: no allocation) plus `lua_pushinteger` of the
   script index (no allocation), that makes the load context and calls `lm_require` itself. Handler lookups go the
   same way: a C trampoline that does the `lua_getglobal`/registry lookup inside the protected call, then calls the
   handler. Rule for every later engine path: outside `lm_call`, only push C functions, integers, numbers,
   booleans, nil and light userdata. A Lua panic has no safe recovery, so the fix must make panics unreachable.
   Test: a script fills its heap to just under the cap (calibrate with `collectgarbage("count")`), and a second
   script id isn't interned yet. The mod must fail closed and the process must live.

MINORs from the same review: `bh_drawlist.h` `drawlist_alloc` after a partial failure (only `buf[0]` set) leaves
null buffers that later calls dereference (check all three, or free on failure). `mem_decide` + `mem_book` are two
steps (fine while one mod's Lua and WASM run only under its one lock). The max reviewer was stopped unfinished, so
after the fixes run a fresh round (rule since 2026-11-28: Sonnet high on the diff, 2 clean rounds, cap 3; Opus max
only at build time).

## The 2026-11-25 boot-check recipe (game_release, bh_boot.py in work/release_tests)

1. Take `C:\Users\<you>\Desktop\COMPUTER_TEST_LOCK.md` before writing anything into a game copy.
   - Change the holder line from `none` to yours: detect CRLF/LF, and write it from a .py file.
   - Message the other sessions that test (on 2026-11-25: "Monster and Dryad Race mod fix").
2. Use the copy `recomps\wrexxial\game_release`: never `game_fresh_v060`, never the dev install
   `recomps\wrexxial\game`. Back up its `dxgi.dll` (md5 `6ea9c436` at the stop), then copy the dev DLL in.
3. Run `python -I work\release_tests\bh_boot.py`. It starts the copy without the Mod Loader, with only
   `HOD_BEHAVIOUR=boot-check`, as Nathan in stage31_99, through `work\nathan_module_n3\pc_nathan.py --no-proxy-start`.
4. Pass:
   - `hodmods\hodproxy.log` has `behaviour: engine api 1 (...)` and
     `behaviour: self-check passed (Lua ok, WebAssembly ok)`;
   - `python -I work\release_tests\alive.py 30` reports no unchanged samples.
5. Clean up:
   - close the game by its PID, after checking that the path is the copy's exe;
   - restore the backed-up `dxgi.dll` and release the lock;
   - message the other sessions, and record the DLL's md5 here.
   - The last pass was 2026-11-25 22:51-23:00, dev DLL `c5b4e917`, before the MAJOR fixes. Any rebuild needs a new
     check.


## Status block of 2026-11-29 (moved from the start-here file in the evening)

- **Behaviour engine:** step 1 (`682dcb1`) plus the 3 review-MAJOR fixes (`484e7ec`, §8.2): reviewed (Sonnet high,
  rounds 2 and 3 clean), boot-checked in game 2026-11-29 (dev DLL md5 `3c1ff736`, `work/behaviour_dev/bh_boot.py`).
  Dev builds only; the release `build.cmd` doesn't define `HOD_FEATURE_BEHAVIOUR`.
- **Spec:** v0.2-v0.21 settled (`ad93e0a`; v0.21 adds declared checks/state rules, read-only condition handlers,
  metered debug formatting, the icon-sheet merge with `hod.icon` for Lua and WASM).
- **Engine step 2 (`bh_wasmcheck.h`, `bh_loader.h`, `bh_api.h`, §8.3):** the WASM pre-validator (its old build
  `10f4aeaa` boot-checked, `4527e7b`), mod loading from `HOD_FEATURE_DATA\behaviour\<id>\` and the first `hod.*` calls.
  Reviews 2026-11-29: pre-validator 3 more rounds, each a wasm3 load-time MAJOR (globals, local.set x stack height,
  blocks x locals x stack height), all fixed and measured, the last fix reviewed clean once; loader + API 3 rounds
  (2 MAJORs fixed, round 3 clean). Tests: WASM 80, API 63, loader 42, Lua 69, core 53; ASan fuzz 300k clean.
  **Boot-checked in game 2026-11-29 16:30** (dev DLL md5 `b92008f7`): self-check passed, the demo mod (Lua +
  WASM, `bh_boot.py`) loaded and logged, 45 s responsive.
- **Step 2 part 1 `hod.data` (`bh_data.h`, 2026-11-29):** done, reviewed (Sonnet high: round 1 2 MAJORs fixed,
  rounds 2-3 clean), dev DLL md5 `d11ca085` passed the §8.4 checks; not boot-checked in game yet. Tests: data 102
  (`build_data.cmd`); all suites: `powershell -File work\behaviour_dev\run_all.ps1`; proxy build + §8.4 checks:
  `powershell -File work\behaviour_dev\check_proxy.ps1`.
- **Part 2 timers (`bh_timers.h`, 2026-11-29):** done, reviewed (rounds 1-2 clean), dev DLL `f6595b47` passed §8.4;
  not boot-checked. Tests: timers 41 (`build_timers.cmd`). No driver calls `timers_run` yet (part 5).
- **Part 3 vars/shared (`bh_shared.h`, 2026-11-29):** done, reviewed (rounds 1-2 clean), dev DLL `2eef6c2e` passed
  §8.4; not boot-checked. Tests: state 29 (`build_state.cmd`).
- **Part 4 debug mode (2026-11-29):** done, reviewed (rounds 1-2 clean), dev DLL `d461f3be` passed §8.4; not
  boot-checked. Tests: debug 32 (`build_debug.cmd`).
- **Part 5 first game events (`bh_events.h`, 2026-11-29):** stage_start / stage_end / global frame + tick + timers,
  hooked in `hodproxy.cpp` (only with behaviour mods loaded); reviewed (see §8.3 item 5), dev DLL `853a1142` passed §8.4
  (with `SwitchToThread` now allowed). **Boot-checked in game 2026-11-29 17:37** (DLL `853a1142`, parts 1-5 together):
  self-check passed, the demo mod loaded, "event hooks: stage enter ok, leave ok, update ok, player update ok", 45 s
  responsive at the menus. **Stage test 2026-11-29 17:50** (`work\behaviour_dev\bh_stage.py`, Chapter 1 by Play's
  fast start with the dev DLL, demo mod "evdemo"): the first build's dispatcher hook on the player update never ran
  (its callers reach it directly), so it is now the hub's implied feature "behaviour" (features.h, order 5). With that
  (DLL `669ca0aa (the committed source differs only in a comment)`): stage_start at the stage task's enter, the first frame ~5 s later (once the stage loaded), frame
  ~60/s with dt ≈ 0.0167 on a worker thread, tick exactly 60/s, a 1 s timer on time, 70 s without a problem.
  **Pause and stage_end, 17:47** (a virtual pad: `work\behaviour_dev\bh_pad.py`, ViGEm under py -3.12): the in-stage
  START menu doesn't pause HoD (the stage clock runs on), and frames, ticks and timers go on with it (as the game
  does); Exit Game -> Yes (the runtime's message box takes a mouse click, `bh_click.py`, not the pad) -> the title:
  stage_end fired (frames 4078, ticks 4088, timers 68; a different thread from stage_start) and nothing ran after it
  (the stage timer was dropped). Not tried: game over, a cleared stage, online. Tests: events 25; all 10 suites 536.
- **For the plan session:** the Mod Loader's start build must write `behaviour.txt` + scripts + `data <name>` lines
  and `<name>.json` files as §8.3 says.
- **Item 5's last part (2026-11-29, not tried in game):** before/after_update, cast, cast_preload, equip, anim,
  draw_body, menu (§8.3 item 5); events tests 121, all suites 632; dev DLL `064daeae` passed §8.4.
- **WASM `on` for item 5 (2026-11-29, reviewed 2 rounds clean, dev DLL `4206d4c9`):** before/after_update,
  equip, anim, menu, cast (i32 0/1/2), cast_preload, with fixed signatures (`kSigs` in wapi_on); players as WASM
  handles (`wasm_handle`: slot index 16 bits | gen low 16 bits << 16; no WASM call takes one yet). Events 130.
- **Item 6 deferred work (`bh_deferred.h`, 2026-11-29, reviewed: round 1 one MAJOR fixed, rounds 2-3 clean; dev DLL
  `615242a9` passed §8.4; not tried in game):** per-(mod, owner) queues, §8.3 item 6. Tests: deferred 45; all 11
  suites 686 (`run_all.ps1`).
- **Item 7 declared tables (`bh_rules.h`, `bh_rules_api.h`, 2026-11-29; reviewed: round 1 one MAJOR fixed (a claim's cast handlers now hear only of casts that go ahead, after the MP check: `ev_cast_paid`), rounds 2-3 clean; dev DLL `5359563d` passed §8.4; not tried in game):**
  §8.3 item 7. Tests: rules 58, events 131; all 12 suites 745. **Mod Loader contract addition** (tell the plan
  session): `row <kind 1-11> <index 0-65535> [native]` lines in `behaviour.txt` list a mod's added skill rows.
- **Item 8 budgets and undo (`bh_budget.h`, `ev_undo`, 2026-11-29; reviewed: round 1 no MAJOR (2 minors fixed), round 2 clean; dev DLL `c7c38833` passed §8.4; not
  tried in game):** §8.3 item 8. Tests: budget 23; all 13 suites 768. Items 6-8 done: step 2 is complete.
- **Budget report lines (2026-11-29, for the Mod Loader's meter; reviewed: round 1 two MAJORs fixed, rounds 2-3
  clean; dev DLL `e299f476`):** at stage_end per (mod, owner) that spent anything: `<mod>: budget peak: owner=<global|player
  N> pct=<P> lua=<n>/1000000 wasm=<n>/4000000 top=<label>` (P = the larger share of the costliest frame; top = that
  frame's costliest entry: an event name or `timer`, ≤15 chars); `budget warning: owner= pct= top=` the first frame past
  75% per stage; `budget over: owner= pct= top=` when it fails closed. Own 32 KB cap per start. Told to the plan session.
  Tests: budget 28; all suites 773.
- **Next:** a game test of items 5-8 (the user's OK first: §8.5's recipe, then a stage with a test mod using the new
  events, claims and rules; label the menu screens; check whether the weapon object is reused between swings, and
  the per-frame budgets with many spawns). Then the proof (spec step 3, §8.3). Release proxy unchanged since 0.5.5;
  known bugs in §8.7.

## Behaviour engine proof parts 2-3 and their game test (2026-11-29, evening)

- **Built:** part 2 (cast art: `bh_draw_api.h`, draw lists published per player, drawn in the owner draw through
  glyphs.h's Art helpers) and part 3 (WASM imports for part 1's calls and the draws; `proof-refectio-wasm` in C).
  Committed as `4002681` (reviews: two clean rounds each). Deferred actions from WASM are queued settled (its only stop
  is a trap, which turns the mod off; the drain drops an off mod's actions).
- **Game test** (copy `recomps\wrexxial\game_bhproof`, driver `work\behaviour_dev\bh_proof.py`: setup builds the glyphs
  mod's start for the copy with the Mod Loader's own `hodmods.Mods`, then `run compiled|lua|wasm [s] [glyph]`; Shanoa,
  chapter 1; Refectio or Arma Custos written into her saved slot 8 before the stage; B casts; R3 zooms in):
  - compiled: Refectio level 1, 64.1 HP over 20 ticks, healed about 3.2 HP/s, art drawn (green glow, ring above the
    head, flecks); Arma Custos +17.5 STR at half HP (10 x 1.75).
  - Lua (first try): heals refused (`hod.heal` false) and the cast read "level 2: 76.4". Two bugs, fixed: (1) a player's
    handle made by its spawn event had owner -1, which the player's update now replaces with its index
    (`handle_set_owner` in `obj_get`); (2) the cast event's level byte is 1-based, now passed 0-based. After: "level 1:
    64.1", heals with the game's green numbers, Arma Custos +16.8 at HP about 162/300 (the formula). The plume showed as a dark
    flat band at head height: a frame rectangle learned from a tiny-scale draw. Now only scale-1 draws teach it (the
    Lua teaches with an opacity-0 draw); after that no band, and the Lua art looks like the compiled one. Not shown:
    whether the plume's quads draw at all (an opacity-0 draw the game might skip would leave no rectangle).
  - WASM: "level 1: 64.1", heals at the same rate, rings and flecks drawn.
  - bh-items (step 2 items 6-8): a damage rule, an MP-gain modifier (x2: MP refilled twice as fast) and a body override
    made in a frame handler; the deferred heal path; no mod turned off, no error. Not seen: budget peak lines (they come
    at stage_end; the game was closed in the stage) and the body override's palette (its draw hooks are installed only
    for mods that register draw_body at load, which bh-items doesn't).
  - Open: the status summary's character number (there is no status page in a stage; the lobby's has no live buff).
  - Dev DLL `20a27956` (check_proxy passed); game, pad and lock closed after each slot.
- **Later the same evening (the user's asks):**
  - **Plume:** 80 of 80 band rectangles were learned after a cast, so the opacity-0 teaching draw works. Frame 26 is
    10x2 px at -5,-21. The Lua plume shows in close-ups as smoke wisps at her head, and the user saw it.
  - **STR, read in game:** the getter hook logged the game's total and the modified one, "game 5.00, with modifiers
    25.00" with Arma Custos's +20. The same first hit on the same enemy did 4.8 damage without the buff and 12 with it.
  - **New stats:** int, def, lck and atk modifiers hook the getters 824526D0, 82451AA8, 822300F0 and 824519C8. With
    +10 each: DEF 3.50 -> 13.50, LCK 3.00 -> 13.00 (r3 is the player, as for STR), ATK 4.54 -> 14.54, hit 16.8.
    INT, checked after (Charlotte, chapter 1, her spell on B): 7.00 -> 17.00, the spell's hits 9 -> 13. The status summary takes
    ATK, DEF and INT; LCK's place in it is not known.

## Shield Rod on the behaviour API: plan and batch 1 (2026-11-29, night)

- Plan (gap list, engine parts A-I, build order): `docs/research/behaviour_api/SHIELD_ROD_BEHAVIOUR_PLAN.md`.
- The Shield Rod's data built from the SotN USA disc with the Mod Loader's own code (no game run):
  `work\behaviour_dev\out\sr_loader\` (script `out\sr_scripts\build_sr.py`, about 10 s). `features\shield-rod\`
  holds `shield-rod.dat` (9,346,262 bytes; counts 13, 1, 13, 139640 quads, 29650 ticks, 26, 48, 158, 241, 184, 221)
  and `shield-rod.txt`; `built\e1186f43600b6ce9\` the redirects (`redirects.txt`), the SE_SHIELDROD bank, the
  P_ARSH/T_SF art and the DLC 02 rows. HOD_FEATURE_DATA = its `features\`, HOD_REDIRECTS = that redirects.txt.
- Batch 1 = parts A, D, E: fields `guard`, `held`, `int`; `hod.players`, `spend_mp`, `restore_mp`, `floor_push`,
  `wall`, `stage_size` (Lua + WASM); `weapon=` on atk modifiers (Lua); `pivot_x/pivot_y` on `hod.draw` (Lua). Tests
  in `work\behaviour_dev\test_bh_game_shield.inc` (the game suite: 165). All 14 suites pass; check_proxy passes.
- Next: parts B (binary data views: `bin <name>` lines, `hod.bytes`), C (sound + bank), then F, G, H, then the mod.

## Shield Rod on the behaviour API: parts B-I (2026-11-29/30, second session)

- Batch 2 `3240fcc` (B, C): `bin <name>` lines + `hod.bytes(name):unpack(fmt, off)` (bh_bytes.h; 8 files, 32 MB,
  outside the 16 MB; WASM bytes_len/bytes_read); `hod.sound_bank` (load only; features.h queues each bank once per
  audio queue after the players' updates) and `hod.sound(cue, x, y)` (82239218, 16 a frame; 16 guest cue slots).
- Batch 3 `ae305f2` (F, G, H): `hod.net.send/on` (bh_net.h: the spawn event 8244CA98 kind 11/sub 1, r9 = mod tag
  with bit 15, r10 = name tag; queued from the cast hook, the sender's machine too; 4/s); `hod.strike{...}` +
  `strike_touched` (bh_strike.h; shieldrod.h's colliders, tag "BHSK", thunks behaviour/strike_prepare and
  strike_attack; the hit event's 5th argument); `hod.guard_box`, `hod.nearest_enemy` (823C4C40 at orders 10/95).
  The collision lock and request guard are "behaviour" rows with a `when` (mods that name strikes): **no
  hodproxy.cpp change** (hub_implied untouched). Strike cap raised 32 -> 768 per mod (2048 slots) after the mod's reviews (Fire
  makes ~228 areas a 6-frame pulse, 3 pulses live); slots live life + 0.1 s.
- Part I: `tools/hodproxy/behaviour/proof/proof-shield-rod/` (behaviour.txt: api 1, lua main, bin spells, data
  settings, data items; rod_item = items["shield-rod"].id, rod_weapon = .index). Its accepted differences from
  shieldrod.h are listed at the top of main.lua (no Alucard check: no character field; modifiers updated once per
  update; no status-screen numbers; the net announce's own tags, so compiled and Lua machines don't replay each
  other). Offline test `work\behaviour_dev\test_bh_game_srmod.inc` (real .dat: 139640 quads, 29650 ticks; Fire
  peaks ~76k of the 200k handler budget). Game-test driver: `bh_proof.py sr-setup`, `run sr-compiled|sr-lua [s]`,
  `sr-equip [shield]`, `sr-summary`, `--dry-run`.
- Dev DLL after the strike cap 768: `b98f6f39` (check_proxy passes; also has the hidden-warp rows; no boot check yet: needs the game).
- Not tried in game: everything above. To check there: the sprite preload of P_ARSH (open question in the plan),
  the bank queue, strikes' damage and the leech, guard_box values, whether the cast hook sees the sender's own
  spawn event.

## CotM enemies on the behaviour API: plan and part A (2026-11-30)

- Plan: `docs/research/behaviour_api/COTM_ENEMIES_BEHAVIOUR_PLAN.md` (parts A-G, open questions). Static facts with
  file:line refs: the session notes folder's `COTM_BEHAVIOUR_FACTS.md` (not kept). Key finding: a boot-time
  SetFunction on module addresses would be overwritten when the module loads, so the route is the stand-in
  constructor 82250B78 (hub row "behaviour", order 50, `when` = any enemy declared) + a vtable copy per declaration
  (hub block "behaviour-enemies", 48 x 1236 bytes) with s7 = hub thunk "behaviour"/"enemy_think".
- Part A: `bh_enemies.h` (declarations, ≤16 per mod, ≤48 in all, slots 86000000-87F00000), loader `enemy` lines,
  `EV_THINK` (Lua only; `{enemy = id}` filter = the handler's findex; only the declaring mod; a busy lock skips the
  frame), `ev_enemy_think`, enemy fields EF_* (stand-in +88/+92/+128/+132/+120/+152/+156/+466/+96/+100) for
  `hod.get` / `e.<field>`, `hod.enemy_move` (module +0xAC/+0xB0), `hod.enemy_kill` (module +64). Hubmasks: 59.
- Tests: `work/behaviour_dev/test_bh_game_enemy.inc` (game suite 334); all 14 suites, check_proxy (dev DLL
  `beb7bb2e`), test_hub (20) and test_hubmasks pass. Reviewed: Sonnet high, rounds 1 and 2 clean.
- Owed game checks (user's OK + the lock): the boot check of the dev DLL; the plan's open questions 1, 2, 4, 5 (the
  stand-in's r3 and +62424, the copy taking effect, the velocity pull under `instead`, reloads) with a small Lua mod
  on a CotM clone slot.

## Minor proxy follow-ups (2026-11-30, after the CotM part A)

- `bh_budget.h`: the engine-wide frame cost in one 64-bit atomic (frame << 32 | saturating total); a late charge of
  an older frame is dropped (test_bh_budget 31).
- `collshapes.h`: the wall trace labels name the 4 or 8 px row; `patch_entries` counts pages whose protection
  restore failed, logged as `collshapes: warning: N code page(s) stay writable ...` (a new line; the others unchanged).
- `tools/build_exe.py`: `build_proxy` keeps tools/bin/hodproxy/dxgi.dll when `dxgi.dll.sources` next to it holds the
  hash of tools/hodproxy + tools/enemyai/*.h + tools/vsenv.cmd and the dll's size and mtime; `--rebuild-proxy`.
- Left: the object paths in the boot self-check (needs the game's image; a later check point needs a game test).
- Owed game checks: a boot check of the next release-flag proxy (collshapes.h and hodproxy.cpp changed).

## Character slots S5 (2026-11-30, the third proxy session)

- `hodproxy.cpp` `read_modules`: `kExtra` gains `data/player/dlltest13.dll`..`dlltest15.dll` (same rules as Nathan's
  dlltest12 line: PE in lower case, library compared in any case, refused when the exe registers the path). No address
  checks (the runtime refuses overlaps). Marks: `kMarkPlayerModule` kept, `kMarkPlayerSeats`
  ("hodplayermodule dlltest12-15") added; both logged at start so they stay linked.
- `cardicon.h`: `character_1`..`character_5` (any subset; 1 Soma ignored; older two-key files unchanged).
- Tests: `work/proxy_dev/test_cardicon` 23 (five-character cases added), glyphs 99, shieldrod 52, familiars 28,
  nathan 73 (with `out\nathan_art_test.dat`), test_hub 20; both marks found in the dev DLL. No modules.txt harness
  exists (boot check owed). Reviewed: Sonnet high, rounds 1 and 2 clean. Mark and names sent to the S4 session.

## CotM enemies on the behaviour API: parts B + F (2026-11-30, the third proxy session)

- B: event `dying(e)` -> `{sequence_ticks = n}` (0..1800, the declaring mod only, at the first think after +466 or
  +64); the think thunk holds the template's think n frames and runs the mod's think (`e.death_ticks`,
  `hod.enemy_move` allowed); hurt `{absorb = true}` (declaring mod only) marks the object and the next think clears
  the template's hit flag (Bat +0x44D2). Named `dying`, not `death`: `death` stays the queued notice for everyone.
- F: `option <enemy id> <name> [value]` (bh_enemies.h `enemy_option_parse`): template bat|legion (checked against
  the clone's s7 offset), poison_touch, floor_walker [sensor] (bat), no_collision_dying, hide_layers a-b (legion),
  no_corpses (legion), bank <name>. Copy thunks s2/s3/s32/s103 only where needed; setup/activation also at the first
  think. Bank names in the "behaviour-enemies" block after the copies (60,864 bytes).
- Tests: all 14 suites (game 383: `test_bh_game_enemy_bf.inc`), check_proxy (dev DLL 6c4be29c), test_hub, build_dev.
  Reviewed: Sonnet high, rounds 1 and 2 clean. Open for the game test: plan §5 questions 6-7. Mod Loader writes the
  option lines in part G (not built).

## CotM enemies parts C + D (2026-11-30, a fresh proxy session)

- Plan `docs/research/behaviour_api/COTM_ENEMIES_BEHAVIOUR_PLAN.md` parts C + D, built offline (no game launch):
  - C: `hod.enemy_shot(e, {...})` writes one 60-byte request at the end of the module object's list +0x1C8, grown
    with the allocator / free the game writes into the template's module globals (Bat +0x314A4, Legion +0x31564), filled
    as `cotm_common.h` FillShot; allowed only while that enemy's own think/dying handlers run on the worker
    (`ThreadState::thinking`, set by `ev_enemy_think` / `ev_enemy_dying`). `preload <enemy id> <category> <shot id>`
    lines: the stand-in hook calls 8248A690 for each new object after the copy is given. `hod.ceiling_push`
    (GF_CEILING_PUSH 823C29C8, stage needed).
  - D: `shot <id> <slot> beside|instead` lines share the enemy table; hub row "DLL shot made (shots)" after 8248DB90
    (size 0x2650, fingerprint 0x0D68523B433C24AD; hubmasks.h regenerated, 60 functions); the copy's s9 (+36) is the
    thunk `shot_think`; per-object map module object -> wrapper (1024 entries); `shot_end` for template
    `legion_body` (update +0x11D40): velocity 0, +0x324 = 4, its update, then only its update.
  - Tests: test_bh_game 449 (`test_bh_game_enemy_cd.inc`), all 14 suites, check_proxy, test_hub, test_hubmasks (60).

## Compiled WASM tier C3 and release packaging (2026-12-01; moved 2026-12-02)

- **Before (2026-12-01, Opus, proxy + release-packaging writer):** the compiled WASM tier is release-ready (no
  release built): `tools/hodproxy/build.cmd` links WAMR's AOT runtime (vendored in `behaviour/wamr/src`),
  `build_exe.py` fills `tools/bin/wamr` (wamrc rebuilt path-free by `build_wamrc.cmd`, hodwasmprep, notices),
  `make_package.py` requires it (+23 MB zipped). Checks `work/behaviour_dev/check_release_proxy.ps1`; doc
  WASM_LOADTIME_COMPILE.md section 12. **Next:** the manifest `compile` key, C4; boot check of the release proxy.
- **Before (2026-12-01, Opus, proxy writer body_override palette_of, later):** WASM C3: in-game B5 met (math 8.47x,
  array 15.63x; wamrc ships next release). `tools/hodlib/aotcache.py` + `start_aot` (modloader.py): each Start preps +
  compiles WASM scripts (hodwasmprep, wamrc) into `tools\modloader\loader_data\aotcache`, sets HOD_WASM_AOT_DIR;
  index reuse, failures remembered, 120 s budget, 30-day prune; `hodmod.Patch` refuses .aot/.o/.exe (.dll under
  files/behaviour/). Doc WASM_LOADTIME_COMPILE.md §11; `test_aotcache.py`. **Next:** release packaging of the tools
  (tools\bin\wamr) + the AOT proxy build, the manifest `compile` key, C4.

## WASM compile key, C4 blocked (2026-12-02; moved 2026-12-02 when G1/P/C4 were built)

- **WASM `compile` key built; C4 blocked (2026-12-02, Opus, proxy writer):** a wasm script's `"compile": "never"`
  -> behaviour.txt `nocompile <id>` -> `bh_loader.h` loads it with `wm_load(..., aot=false)` (wasm3 whatever the
  cache holds, logged "compile never"); `aotcache.start_scripts` skips it. C4 not built: the pure pool (Stage P) and
  G1 don't exist, and gas differs by tier, so pure answers would differ by machine. Order G1 -> P1 -> P2 (tier-aware
  pool) -> C4: WASM_LOADTIME_COMPILE.md section 13. **Owed (game, user's OK):** boot check, then a never + an auto mod.

## G1, Stage P and C4 (2026-12-02; moved 2026-12-03 when stat_curve went live)

- **G1, Stage P and C4 built (2026-12-02, Opus, proxy writer):** pure functions: `behaviour.pure` -> behaviour.txt `pure` lines -> `bh_pure.h` (16-instance pool, injected gas + depth on both tiers, CAS claim, fail-closed drain); `damage_formula` live in `ev_hurt`, other kinds refused "not yet"; the pool on AOT from `hodwasmprep --pure` + aotcache, all-or-nothing fallback. WASM_LOADTIME_COMPILE.md section 14. **Owed:** boot check, then a doubling damage_formula on a hit, a trapping one (no stall, mod off), the AOT pool log line; `tools/bin/wamr/hodwasmprep.exe` rebuilt at the next release (`--pure`).

## Moved from START_HERE 2026-12-05

The "HoD Proxy" session's hand-over (updated 2026-11-30; history in `HOD_PROXY_HISTORY.md`). Read this first to pick the proxy work up again.
## Status (2026-11-30, H5 character host engine surface; earlier: mod save data + M5 shot modules)

- **Body tint (2026-12-03, Opus, equipment-effects session):** `hod.body_override` `tint` (one colour or 1-8 in a
  loop over `period`), multiplied into the body draw's r8 (`features.h` `behaviour_frame_draw`; `bh_rules.h`
  `body_tint_at` / `body_tint_apply`; WASM `body_override_tint`). Spec "Equipment effects" (with the overview of what
  equipment scripts can do). Example `examples/silly_soma_item` (Prismatic Plodders). **Owed (game, runner):** boot
  check; the example on Soma (pulse, half jump, stats -1, back on removal, kept after a stage change).

- **Pure kind `hit_filter` live (2026-12-03, Opus, proxy writer; the last of the five):** `(attacker 0-7, target
  0-7, how 0-3) -> 0/1`, baked 256; `features.h` `behaviour_hit_filter` (823C4EC8 order 12, inside the request guard,
  whose `when` now also counts `g_pure_hit`): after the game's answer, the mode picks the attacking record
  (`bh_events.h` `hit_attacker_side`), classes from each source handle's entity +8 (`hit_class`), how from bit 0x2;
  any on mod's 0 removes the hit. WASM 18.1. **Game (runner 25, WASM 18.2):** boot, H2 `nosub` (4, 3) PASS
  (classes 4 / 6 were swapped at first: 4 sub-weapon, 6 the whip), H1 whip / contact PASS. **Owed:** an enemy shot
  on the player with `noshot` (5, 2); the shield guard's tuple.
- **Pure kind `cell_height` live (2026-12-03, Opus, proxy writer):** `(x) -> top`, baked; a `collision_shapes`
  entry's `"height": "<pure id>"`, written `pure:<id>` in a `kinds 3` file (mark `hodkinds 3`); `hodproxy.cpp` fills
  those shapes after `bh::boot` (`collshapes::fill_pure`, `bh::pure_cell_tops`); refused / failed -> stock code + a log
  line; editor placeholder. WASM 17.1. **Game: C1 PASS** (runner 25, zz_test_cellheight: the height shape walks
  like its mask copy; the refused one reads stock, one warning).
- **collision_shapes v2, free heights (2026-12-03, Opus, K10 proxy side):** `collshapes.h` `build_shape` takes the
  quantised profile (a half is body at >= 4 of 8 rows; column within 4 rows both ways, kinds.py `check_body`),
  `parse_kinds` reads `kinds 1` or `kinds 2`, mark `hodkinds 2`. Offline: test_collshapes 59 (v1 77 + v2 207 vectors
  byte-identical); 240k-case parity with kinds.py. `cell_height`: built (above). Game (runner 23): G1/G3/G4 pass,
  **G2 FAIL** (stood at row 0 of a row-4 floor, sank on a row-5 one: the ground class 82454AA8 reads the stand-in at
  the feet) -> stand-ins: air above a column's first body row, the other half's code on body rows reading empty
  (COLLISION_SHAPES.md §7.1 correction, §7.2), fef5edd: G2 recheck PASS (724.0 / 725.0, walks clean) and the G4
  4-row solid ledge blocks (runner 24). G5 PASS (Axe Armor patrols a row-5 floor, feet at the top) and G6 PASS (hurt starts ~4 px below a hazard body's top, inside §7.3's 4 px; accepted, runner 26, de0b7d1). K10 proxy side done.
- **`air_jumps`, `backdash`, `kick` modifiers (2026-12-03, Opus, equip-move session; Dana's equip/de-equip
  question):** `hod.modifier` stats 11-13. air_jumps: a base-game player's air jumps from the native 1, held 0-3, by
  the template's air-jump state counter (`charhost.h` `base_template`; host seats left alone). backdash: body+400, the
  backdash's own percent field (scan: read only by state 6's enter/update in all 12 modules), written around the
  update like speed's +388. kick: state 22 (air mode 3) vx/vy times k on the entering update. `features.h`
  `behaviour_move_*`; spec "Equipment moves". Offline: suite `rules`. **Owed (game, user's OK):** EM1-EM8 (spec
  section). Then stats 14 `can_kick` (thunk `behaviour/can_kick` on base modules' ctrl vtable word 150, per-ctrl
  answer; stock N 1 in ten, 0 Charlotte/Yoko) and 15 `air_backdash` (the ground backdash's vx/ax in the air on 0x200,
  count per landing); spec "Equipment moves 2", owed EM9-EM15.
- **Pure kinds: `stat_curve` live (2026-12-03, Opus, proxy writer; G1/P/C4 of 2026-12-02 in HISTORY):** HoD has no
  levels, so `stat_curve` is `(stat, total 0-1023) -> f64`, baked, applied in the stat getters and the summary before
  the modifiers (`ev_stat_chain`). `cell_height` built (WASM 17.1, above); `hit_filter` live (WASM 18.1/18.2, above);
  **`shot_path` live (2026-12-03 later):** a shot line's `option path <pure id>` / `path_args`, two calls a frame after
  the shot's update (`features.h` `behaviour_shot_path`, `ev_pure_path`): origin + offset, x mirrored, the shot's own
  path on a native failure. Game 7d: trap PASS; the sine crashed the game, because the path was written to the wrapper's
  +0x5C..+0x68 instead of the module object's. Fixed; the sine rerun is owed (WASM 16). **Census build (dev only, never ships):** `work/behaviour_dev/build_proxy_hitcensus.cmd`,
  logs `hitcensus:` tuples; queued with runner 22. Facts and decisions: WASM_LOADTIME_COMPILE.md sections 15-16.
  **Owed (game, runner):** boot check; the G1 checks (doubling / trapping
  damage_formula, the AOT pool line); a `stat_curve` halving STR (the "STR total ... with modifiers" log line); whether
  824519C8 calls the STR getter; the hit-flags census (runner 22 queue 7a/7b); a `shot_path` shot (a sine) and one
  whose function traps (needs a test mod with a declared shot clone); `hodwasmprep.exe` `--pure` at the next release.
- **Guest-code fingerprint check (2026-12-02, Opus, PLAYER_LOG_2026-12-02.md 1.7):** `gen_hubmasks.py` also writes
  each function's guest size + FNV-1a 64 (`hubmasks.h` gsize/gfnv, TU2 image, 71 functions, 53,576 bytes); `hub.h`
  boot: host-code differences are one info line; the first chain call (`entry<N>`, armed at boot's end) runs
  `guest_check` once and warns per feature and function only on a real guest difference (PROXY_WARN_RE form, no
  "differs from Wrexxial" so the loader's old note shows). Offline: suite `hubguest`, test_hubfeatures. **Owed (game,
  user's OK):** boot check on `game_setup_v060` (expect "game code: all N ... (title update 2)", no warning).
- **Lua sub-weapons (2026-12-02, Dana's request 9 third bullet, Opus):** new event `cast_fire` (player, kind, index, level, x, y, dir), queued from `behaviour_factory`'s skip of a handled cast (launcher +0x8C/+0x88/+0x94/+0x48/+0x58); `kDeferArgs` 5 -> 7; `hod.claim_skill` takes cast-kind names. Spec "Dana's request 9" (gap list: only `cast_fire` was missing). Example `examples/lua/thrown_subweapon/`. Offline: `test_bh_castfire` 24, run_all green. **Owed (game, user's OK):** boot check, R9-2..R9-6.
- **Held attacks on remote copies (2026-12-02, Dana's request 7c, Opus):** `charhost.h` sends a held record while this
  machine's host player holds a `held` rule's attack (kind 11 / sub 1, **r9 0**, r10 the mod tag; sub 2 would spawn:
  RESEARCH_BEHAVIOUR_FACTS Q3), keep-alive 0.5 s, held 0 at the let-go, 6/s per player; a remote copy refuses the
  release while a record is fresh (<= 1 s) and lets go otherwise. Generic (every host). Spec "Dana's requests 2 and
  7" D. Offline: test_charhost `test_held_record`. **Owed (game, user's OK):** boot check, D7-4 on two machines online.

- **Script art keeps loading for the whole stage (2026-12-02, Dana's request 8):** `behaviour/bh_art.h` `art_keep`
  no longer stops looking about 4 s into a stage. After the 4th request it logs once, with `art_registry`'s read of
  the game's preload registry, then looks every 5 s (`kArtLateLookMs`) and logs when the art is found. Facts:
  `OBJECT_HEAP.md` §12. Offline: `work/behaviour_dev/test_bh_art.cpp` (suite `art` in `run_all.ps1`); release build
  compiles. Owed in game: Chapter 6 with a script-art mod and 4 players, and a boot check of the next proxy build.
- **Newest (2026-12-02, Opus, proxy writer for Dana's requests 2 + 7):** `attack` answer `cancel` (weapon-query shape
  skipped by a new 823C4C40 row at order 5; whip hit marked, 0 damage at 8245F478 / refused at 8244BF10), `hurt`'s 6th
  arg `by` (+0xA4 owner of a shot/hit), `hod.camera()` / WASM `camera` (camera [0x8291D9B8] +664/+736/+740, back
  buffer ints). 7c (remote held attacks) designed only; request 2 not found statically. Spec "Dana's requests 2 and
  7"; notes `side-session-notes\local_8ab32b44-...\dana_requests_2_7_proxy_2026-12-02.md`. **Owed (game, user's OK):**
  boot check, D7-1..D7-5; 7c's build.
- **Six more host templates in the proxy (2026-12-02, julius-proxy session):** jonathan, richter, alucard,
  axearmor, fuma, yoko in `gen_charhost.py` (TEMPLATES + EXTRA as their template sessions gave them; no slotaccept, each
  slot vtable's accept is `li r3,0`); `charhost_templates.h` regenerated (12 templates). Checked in the module images
  (jonathan/alucard/axearmor: the plain images; `generated/` holds TU2 code): ctor/tryhurt/nofloor are Simon's code
  but the addresses, every startmotion stores Simon's set (31-word ones: other registers), each is vt[5] of 3 state
  vtables. run_all green, test_charhost green, Sonnet review clean. Dev DLL `work\behaviour_dev\out\hosts12_proxy`
  (md5 a97bd1b8; HEAD + this change only). **Owed (game, user's OK):** boot check, then per host (RE doc §10): Jonathan N1,
  N6-N13; Richter RC1, RC6-RC12; Alucard A1-A4, A6-A13; Yoko Y1, Y6-Y12; Axe Armor AX1, AX6-AX12; Getsu GF1, GF6-GF13.
- **Julius host template in the proxy (2026-12-02, julius-proxy session):** `gen_charhost.py` TEMPLATES +=
  `julius`, EXTRA ctor 0x1E5E8/26, tryhurt 0x1E650/84, nofloor 0x1E7A0/30, startmotion 0x1DDE8/29 (each matches
  Simon's code word for word but the addresses, in `generated/dlljulius`; startmotion = vt[5] of the state vtables at
  0x32C0/0x32D8/0x32F0; no slotaccept: state 10's accept is `li r3,0`). `charhost_templates.h` regenerated (6
  templates). run_all green, test_charhost 124, Sonnet review clean. Dev DLL `work\behaviour_dev\out\julius_proxy`
  (md5 2860dd74). **Owed (game, needs the user's OK):** boot check, then J1, J6-J12 (`JULIUS_TEMPLATE_RE.md` §10).
- **Newest (2026-12-02, Opus, proxy writer for Dana's request 1):** solid cells `hod.solid_box` / `solid_clear` /
  `cell` (Lua + WASM, `bh_solid.h`, `features.h` `behaviour_game_cell`): the game's overlay layer (stage +24), not a
  hook on 823C31D8 (the fallback). Spec "Solid cells"; proof `proof-solid-cells`. Offline suites pass; dev DLL
  `work\behaviour_dev\out\proxy` (md5 dc02d7b5), release check PASS (2c5638e6). **Next:** boot check + the proof's
  standing test in game (needs the user's OK).
- **Before (2026-12-01, Opus, proxy writer body_override palette_of):** `hod.body_override` `palette_of` (Lua) /
  WASM `body_override_palette`: frames its frame_map names draw with another loaded resource's palette (row
  `palette`, else 0; nathan.h E3 effect_palette on the body; the game's frame + palette until loaded). dss.lua uses it
  for Pluto + Black Dog's Skeleton. Spec "DSS step 6 gap 2". DLLs `out\body_palette_proxy` (md5 60a0a1f7) and
  `out\body_palette_aot_proxy` (82f57c8b; supersede dss_palette), checks `hodproxy_dss_palette_checks_2026-12-01.md`.
- **Before (2026-12-01, Opus, proxy writer in-game B5 timing, later):** Nathan DSS step 6's gap: `hod.draw` /
  `draw_quads` `palette` (row 0-255, sprite copy +0x55) and `palette_of` (another loaded resource's palette table on a
  112-byte resource copy, nathan.h effect_palette: "p_wpf0"; skipped until loaded); WASM `draw_palette` /
  `draw_quads_palette`; `layer` still raises. Spec "DSS step 6 gap". DLLs `out\dss_palette_proxy` (md5 8e300601) and
  `out\dss_palette_aot_proxy` (b781ad78; both supersede the b5_timing ones), checks `hodproxy_dss_palette_checks_2026-12-01.md`.
- **Before (2026-12-01, Opus, proxy writer in-game B5 timing):** `HOD_BH_TIMING=<N>` (dev/test only, off = one branch
  per entry): each counted handler's own CPU per tier (lua / wasm3 / aot, the guard's cycle reads) as a `<mod>: timing:`
  line every N stage frames (`bh_tiertime.h`); `stage_bench.py --timing N`, `timing_report.py` (per-window medians, AOT
  over wasm3 from raw cycles). Offline: math 10.0x, array 17.8x. DLLs `out5_timing_aot_proxy` (md5 5ec6ae21, the B5
  run) and `out5_timing_proxy` (becc0bc6; both supersede dss_step4_proxy), checks `hodproxy_b5_timing_checks_2026-12-01.md`.
- **Before (2026-12-01, Opus, proxy writer DSS gaps 2, later):** Nathan step 4's gaps: `p.weapon_atk` (8245D178, the
  ATK without STR), `hod.drain_hp` (stats +4, never below 1), `hod.clear_enemy_shots` (HolyBarrier's walk, +0x17);
  Lua + WASM, deferred to p's drain. Spec "DSS step 4 gaps". Boot DLL `out\dss_step4_proxy` (md5 41b755a3; supersedes
  dss_gaps2_proxy), checks `hodproxy_dss_step4_checks_2026-12-01.md` (runner folder). **Next:** C3, or what coordinator 9 sends.
- **Before (2026-12-01, Opus, proxy writer DSS gaps 2):** reserve 18's four host-Nathan gaps: the `mastery` event (hub row
  8245D008; RE: the award raises one word of the save's mastery block, the hook diffs it), `attack` `scale` (at
  8246C408's two callers by return address: the whip hit +0x110 / r8), modifier `at_least` / `at_most` (WASM
  `modifier_limits`), the `character` filter on input/attack/hurt/mastery. Spec "DSS gaps 2". Boot DLL
  `out\dss_gaps2_proxy` (md5 2b90a87c; supersedes redirects_long_proxy), checks `hodproxy_dss_gaps2_checks_2026-12-01.md`
  (runner folder).
- **Before (2026-12-01, Opus, proxy writer WASM C2, later):** no in-place writes, proxy part (r16's spec
  `no_inplace_writes_proxy_spec_r17.md`): `redirects.h` `longp()` (\\?\ past 240 chars for the table, replacements,
  roots, folders) and a self-made `_stat64i32` for those; log formats unchanged; "(game update?)" warnings now say
  "this exe is not the Wrexxial v0.6.0 build these tools know". Test: `work/proxy_dev/test_redirects.py` scale mode
  (300 base rows, >260-char paths, junction). Boot DLL `out\redirects_long_proxy` (behaviour build). **Next:** the
  DSS gaps reserve 18 asked for (mastery event, attack scale, speed at_least/at_most, character filter); C3 later.
- **Before (2026-12-01, Opus, proxy writer WASM C2):** WASM C2, the dev AOT tier: WAMR 2.4.6's AOT runtime behind
  `HOD_WASM_AOT=1` (dev builds only) and `HOD_WASM_AOT_DIR` (run time); wasm3 the default and fallback. `bh_wasm_aot.h`
  (import trampoline onto the wasm3 bodies), `bh_wasminject.h` (AOT gas), `behaviour/wamr/` (W2/W3 platform, build,
  make_aot.py; README). Offline: 14 suites on both tiers, `test_bh_aottest`, B5 offline math 9.1x / array 18x. Boot
  DLL `out\c2_aot_proxy` + `out\c2_aot_dir`, runner note `hodproxy_wasm_c2_aot_checks_2026-12-01.md` (the in-game B5
  decides the ship rule). Spec §10 of WASM_LOADTIME_COMPILE.md. **Next:** redirect-only base files (r16's spec, ahead
  of C3); then the DSS gaps reserve 18 asked for (mastery event, attack scale, speed at_least/at_most).
- **Before (2026-12-01, Opus, proxy writer G7, later):** DSS `hod.weapon_clip` (host character weapon animation 0/1 -> clip, picture + hit clips), `hod.anchor` (position held after the native update), `hod.item_text` / `hod.menu_footer` (retained menu rows), `hod.input.suppress` (masked input reads); Lua + WASM; spec's last two sections. Boot DLL `out\dss_engine_proxy` (supersedes martial_proxy). **Next:** WASM C2 (hand-over `hodproxy_handover_2026-12-01_dssgaps_4.md`, the coordinator's notes folder: the import bridge is the big part); not built: `menu_palette`, `input.claim` / `inject`.
- **Before (2026-12-01, Opus, proxy writer G7):** DSS G7: `menu` screen "martial" (after the Martial Arts page's update
  823ED2E0) and the retained `hod.menu_text("martial.<art>", text)` (WASM `menu_text` i(*i*i); `{attack}` = the save's
  attack glyph): `bh_menutext.h`, `features.h` `behaviour_martial_rows` (the row widgets' set-text, as nathan.h E9).
  Spec "DSS G7". Boot DLL `out\martial_proxy` (supersedes history_proxy).
- **Before (2026-12-01, Opus, proxy writer reserve 15, later):** DSS G6 `hod.body_history(p, n)` -> x, y, frame, facing
  (WASM `body_history` i(ii*)): `bh_history.h`, 16 rings x 48 player updates, recorded in `ev_player_update` before
  after_update, only when a mod names/imports it; n = 8 is the compiled Pluto+3 echo. Spec "DSS G6". Boot DLL
  `out\history_proxy` (supersedes ally_proxy). **Next:** G7 martial page (findings in hand-over 3:
  `hodproxy_handover_2026-12-01_dssgaps_3.md`, coordinator 8's notes folder), `weapon_clip`, `anchor`, menu/item text, input claim.
- **Before (2026-12-01, Opus, proxy writer reserve 15):** DSS G5 ally strikes: `hod.strike{power < 0, team = "ally"}` (WASM:
  a negative power), the game's negative-damage player record (Uranus+Unicorn, Charlotte's Heal): enemies reject it, other
  players' hurt query heals them on their own machine; also for a remote owner (the replay); no elements/target; never
  `strike_touched`. Spec "DSS G5". Boot DLL `out\ally_proxy` (supersedes equip_av_proxy). Store audit for d87acfc: no other
  plain `wr` into module image words. **Next:** G6 `body_history`, G7, `weapon_clip`, `anchor`, menu/item text, input claim.
- **Before (2026-12-01, Opus, proxy writer reserve 11, later):** `hubcore::wr_image` asks the page first (VirtualQuery) and never
  makes a faulting store: the game's vectored crash logger wrote a crash_*.txt for each swallowed first-chance AV (r12's
  host-Nathan "AV at dxgi+0x20E10" diagnosis, 3 per host start). Test `work/proxy_dev/test_wr_image.cpp` (untracked; real pages,
  0 AVs vs HEAD's 6). Boot DLL `out\equip_av_proxy` (equip + this; supersedes equip_proxy).
- **Before (2026-12-01, Opus, proxy writer reserve 11):** DSS G2 `hod.equip(p, slot, item)` (Lua + WASM): deferred to
  p's drain, then the equip menu's path by the bridge (`features.h` `behaviour_equip`: item 0 = the slot's default
  822248A8 unchecked, else the check 8245A000, then the setter 8245A400; spec "DSS G2"). Boot DLL `out\equip_proxy`
  (supersedes frames_proxy), checks `hodproxy_dss_g2_equip_checks_2026-12-01.md` (runner folder). **Next:** G5 ally
  strikes, G6 `body_history`, G7 martial page, `weapon_clip`, `anchor`, menu/item text, input claim; r2's Shield Rod
  leech fix first if one comes. Hand-over: `hodproxy_handover_2026-12-01_dssgaps_2.md` (coordinator 8's notes folder; G5 findings inside).
- **Before (2026-12-01, Opus, proxy writer reserve 13):** K7 C4 prep: inventory
  `behaviour/proof/proof-nathan-host/K7C4_INVENTORY.md` (host Nathan = step 1 only, the DSS unwritten: `nathan.h`
  stays); built `hod.modifier{stat="mp_regen"}`, `hod.motion_map`, `p.playtime`, mp_gain source 2 renamed "curse"
  (spec section "K7 C4 prep"); then body_override frame_map checked against the body's own frame count (823D1660's
  check; r11's `body_override_frame_counts_re.md`; golden body_frames). Boot DLL `out\frames_proxy` (md5 80994bd2;
  supersedes k7c4_proxy), checks `hodproxy_k7c4_nathan_side_by_side_checks_2026-12-01.md` (runner folder; incl. the
  shot-pool clean close, sound offline: no proxy close path; and the Soma 425 read). **Next** (coordinator 8): the
  DSS engine gaps in the inventory's order: G2 `hod.equip`, G5-G7, `weapon_clip`, `anchor`, menu/item text, input
  claim; G8 is r12's (Mod Loader, local_913bf5c8).
- **Before (2026-12-01, Opus, proxy writer reserve 1, later):** K7 C1-C3 DONE 27107d2 (`glyphs.h`, `shieldrod.h`,
  `familiars.h` deleted; built-ins are behaviour mods, Mod Loader 08b5594; runner 12 checks boot DLL
  `out\k7_retired_proxy`, md5 e45f9377, note `hodproxy_k7_retired_checks_2026-12-01.md`); release `build.cmd` compiles
  the behaviour engine 6ff374b (never run it: it writes tools\bin); shot vtable copies 356 slots + guard 4bfa381
  (scripted CotM crash); Shanoa + template fact `slot_accept` 4d3fab2; glyph proofs claim their glyph 6839ed2;
  Familiars Brothers strikes at once d81b2fa + test switch `debug_no_wheel_strikes` e0a7a2c (plan d6eab0a: passed).
  **Next:** K7 C4 prep (compiled Nathan vs host Nathan: inventory, proxy gaps, side-by-side note; nathan.h stays until
  that check passes), then the shot-pool clean-close check offline. Hand-over: `hodproxy_handover_2026-12-01_k7c4.md`
  (coordinator 7's notes folder).
- **Before (2026-12-01, Opus, proxy writer reserve 1):** shot-module pool 7b1e7de (`modlines.h`: names 1-24, optional
  clone-slot 4th field, one name/slot offered twice refused, pool 32; marks `hodshotmodules 3`, `hodshotpool 32`; GC1
  passed, runner 8); K7 prep 4b07291 (`-DHOD_RETIRED_GLYPHS/_SHIELDROD/_FAMILIARS/_NATHAN`, every combination builds,
  default byte-identical; port deletion still waits for each side-by-side game check); held-spin fix 3 2d0d7cf
  (`hubcore::wr_image`: module image pages are READ-ONLY; spin PASSED in game, runner 8); body_override palettes 0-255
  9100ac0; host templates maria + charlotte cbceeec; A5 a6d7bc0 (held `phase` as data; behaviourmod.py `phase` key owed
  by the Mod Loader side). Boot DLL `out\a5_hosts_proxy` (md5 8b641653; regression run owed). K8 parked: due the release
  after K5/K6 ship (still Unreleased). **Next:** Shanoa template line when it arrives; K7 C1-C4 deletions after game checks.
- **Before (2026-12-01, Opus, A2 rest + held-spin fix 2):** field lines (spec v0.30 B-E; part I "Built"): parser `behaviour/bh_fields.h`
  (the generator's rules), `field` lines in `bh_loader.h` (manifest on the heap), `EnemyDecl.fields[32]`,
  `features.h` `behaviour_apply_fields` at the six moments (small writes via `behaviour_field_ok`, never block_ok),
  `behaviour_tmpl_match` (rva + 8 words), recipes, catalogued reads (field codes; WASM get_num for enemies/shots);
  the five options refuse, `kEnemyTemplates`/`ET_*`/Bat sync/shot end code/`SF_DIR`+S2 gone; template keys `sprite`,
  `extra_layers`; mark `hodfields 1`. Golden 8/8 + a2_9 + refusals (67), run_all green, CotM proof 66. Held-spin
  fix 2 (`charhost.h`: word read back, re-checked/re-installed each update, thunk first-call/exit logs; charhost 108).
  A5 written but held back (notes `hodproxy_a5_heldback/`, coordinator's folder; needs `attack_phase` in the charhost templates, owned elsewhere).
  Boot DLL `out\a2_held_proxy\dxgi.dll` (notes `hodproxy_a2_held_checks_2026-12-01.md`, local_876cf27e's folder;
  replaces g6_g8). GC2 owed (the code words in the clone's guest image). **Next:** A5, shot-module pool, K7 prep, K8.
- **Before (2026-12-01, Opus, batch 4):** Familiars G6+G7+G7b(A4)+G8 (`hod.has_status`, `hod.cure_status`
  (CharOp CO_CURE), `hod.cast_skill`, `hod.soul_orb`, `hod.exists`; file `behaviour/bh_skill_api.h`; GameFn
  GF_HAS_STATUS (virtual, special-cased in features.h behaviour_game_call) and GF_CURE_STATUS; bridge `cast_skill`,
  `soul_orb`, `object_kind` appended; `game_skill_kind` is the full launcher table 0x821DF3A0; spec section at the
  end of BEHAVIOUR_API_SPEC.md). Tests `test_bh_game_skill.inc` + `wasm_test/skills.c`; game 580. Boot DLL
  `out\g6_g8_proxy\dxgi.dll` (notes `hodproxy_g6_g8_checks_2026-12-01.md`, local_876cf27e's folder; replaces
  g3_g5_g11). A2 piece 1 (df59267) before it. **Next:** the rest of A2 (field lines, apply_fields with small writes
  not gated by block_ok, golden passing, then delete the options), A5, K7, K8, G10 after its game check.
- **Before (2026-12-01, Opus, A2 first piece; no proxy code changed, no DLL):** template JSON
  `tools/enemyhost/templates/` -> `gen_enemy_templates.py` -> `behaviour/bh_enemy_templates.h` (namespace `bhtmpl`;
  op enum `FOP_*`: windows.h owns `FO_COPY`) + `tools/enemyhost/catalogue.json`; golden recorder
  `work/behaviour_dev/test_bh_fields_golden.cpp` (suite `fields_golden`, thunks copied out of features.h by
  `extract_features.py`, names `golden/a2_names.txt`; swap that list when the new code lands), files `golden/a2_1..8`.
  Found: `hubcore::block_ok` refuses n < 4 and n > 4096, so in the game floor_walker (0x44A8), no_collision_dying,
  sprite.ground and the hit absorb (1 byte) never wrote; apply_fields must check each write's own bytes another way.
  **Next:** Familiars G6+G7+G7b(A4)+G8, then the rest of A2 (field lines, apply_fields, golden passing), A5, K7, K8.
- **Before (2026-12-01, Opus, batch 3):** Familiars G3+G5+G11 (`hod.enemy_boxes`, `hod.owned`, strike `target` /
  `min_y`; WASM `enemy_boxes`, `owned`, `strike_target`; box table `behaviour/bh_boxes.h`, bounds `gc::shape_bounds`,
  game object without a call `gc::game_object`; spec section at the end of BEHAVIOUR_API_SPEC.md). Boot DLL
  `out\g3_g5_g11_proxy\dxgi.dll` (notes `hodproxy_g3_g5_g11_checks_2026-12-01.md`, local_876cf27e's folder; replaces
  g1_g2_g9). **Next:** G6-G8 + A4 (folded into G7b), then A2 (spec v0.30), A5, K7, K8.
- **Before (2026-12-01, Opus, batch 2):** Familiars G1+G2+G9 (`hod.body_sprite`, `p.body.frame`, `depth`/`list`
  on draws, WASM `draw_placed`/`draw_quads_placed`, `p.character`; spec section at the end of
  BEHAVIOUR_API_SPEC.md). Boot DLL `out\g1_g2_g9_proxy\dxgi.dll` (notes `hodproxy_g1_g2_g9_checks_2026-12-01.md`,
  local_876cf27e's folder; replaces heldfix_a1). **Next:** G3/G5/G11, then G6-G8 + A4, A2, A5, K7, K8.
- **Before (2026-12-01, Opus, writer after the kinds hand-over):** the held-spin fix (setState word re-installed at
  every set-up, no latch; spin through the template's `startmotion` vt[5]; load/install/refusal log lines; test_held),
  audit A1 (helpers to `gamecore.h` / `behaviour/bh_art.h` / `behaviour/bh_gamefacts.h`, `gc::`) and A3 (generic
  3-12 char dllshot rule, mark `hodshotmodules 2`). Boot DLL `out\heldfix_a1_proxy\dxgi.dll` (replaces kinds_proxy;
  notes `hodproxy_heldfix_a1_checks_2026-12-01.md` in local_876cf27e's folder). **Next:** Familiars G1+G2+G9, then the
  audit queue (G3/G5/G11, G6-G8 + A4, A2, A5, K7, K8).
- **Before (2026-11-30, ~23:00, Opus):** engine kinds K2-K4 (spec v0.28): `collshapes.h` table driven from
  `kinds\collision_shapes.txt` (per-stage tables at the stage enter by name; legacy `HOD_COLLSHAPES=1` = the six),
  `gimmick-tags` (hiddenwarp.h; legacy `hidden-warp`), `menu-icons` (cardicon.h), mark `hodkinds 1`. Tests
  test_collshapes.py 55 (golden vs frozen `test_collshapes_ref.h`), dev harnesses hiddenwarp 40 / cardicon 38, run_all
  green. Boot check owed: `out\kinds_proxy\dxgi.dll` (notes `hodproxy_kinds_checks_2026-11-30.md`, coordinator 7's
  folder; replaces motionend). **Next:** Familiars gaps, G1 first (`hod.body_sprite`, `p.body.frame`; hand-over
  `hodproxy_handover_2026-11-30_familiars.md`). Open from v0.28 G: hod.debug's shape cell view.
- **Before (2026-11-30, ~22:00, Opus):** spec v0.29 (end of BEHAVIOUR_API_SPEC.md): the host motion-end fix (vt[2]
  is also the game's motion end: script `exit` only inside TryHurt's call, no blind re-enter; optional `motion_end`),
  motions `loop` written, `held` rules (generic hold-to-spin via the clone's setState word 86), the double jump's
  held rise scaled, `features: rows of` log line, wasm3 divide 900 units. Tests charhost 92 (work/behaviour_dev, not
  in run_all), run_all green. Boot check owed: `out\motionend_proxy\dxgi.dll` (notes
  `hodproxy_motionend_checks_2026-11-30.md`, replaces speedfix). **Next:** K2-K4 engine kinds, then Familiars G1-G11
  (hand-over `hodproxy_handover_2026-11-30_kinds.md`).
- **Before (2026-11-30, later that night, Opus):** hub room 64 -> 256 hooked functions (e2c5c23), CotM D2 (c15745b:
  8248E1C8 row, template `zombie_soul`, `hod.spawn_shot` / `shot_keep` / `shot_place`) and CotM part E (sprites, Bat
  sync, `dying` `template = "beside"` + option `own_shots_only`, boss start, probe fields, `shot_mode`, `shot_end(s,
  "die")`; plan doc "Built" notes under D2 and E). Game 486, run_all green. Boot check owed: `out\hub_d2_e_proxy\dxgi.dll`
  (notes `hodproxy_hub_d2_e_checks_2026-11-30.md`, replaces items). **Next:** hand-over
  `hodproxy_handover_2026-11-30_kinds.md` (coordinator's notes folder): K2-K4 engine kinds, then Familiars G1-G11.
- **Before (2026-11-30 late night, Opus):** item events `item_use` / `pickup` (spec "v0.27", ITEM_EVENTS_RE §5):
  hooks 8245B100 / 82460F40 / 82459050 (only when a mod has `item` lines or names the events; hub 63/64), "handled"
  consumes by game calls, `result=`/`miss=`, `hod.item_kinds`, behaviour.txt `item <type> <index>` (own rows refuse
  unless the mod answers; the Mod Loader doesn't write them yet). Tests events 157, run_all green. Boot check owed:
  `out\items_proxy\dxgi.dll` (notes `hodproxy_items_checks_2026-11-30.md`, replaces speed_atk). shop_list skipped (2
  more hooks; the data way covers it). **Next:** CotM D2.
- **Before (2026-11-30 night, Opus, the speed hand-over's writer):** `hod.modifier` stats `speed` (body+388 written
  around each player update) and `jump` (take-off from the state object's +28/+36 scaled after the update), spec
  "v0.25", `behaviour/bh_move.h` (f246230); then `attack_speed` (A1 82449C30 body rate, A2 824699B8/823D31C8 weapon
  rate, A3 time in state; k 0.5-2 while attacking) + host motion `speed` -> ctrl+12, spec "v0.26". Tests rules 71,
  char 130, charhost 61, run_all green. Boot check owed: `out\speed_atk_proxy\dxgi.dll` (notes
  `hodproxy_speed_atk_checks_2026-11-30.md`, replaces h5d). **Next:** hand-over `hodproxy_handover_2026-11-30_items.md`
  (coordinator's notes folder): item events (proof mod: the user's Jump Boots), then CotM D2. Also done:
  gen_charhost.py reads free motion ids from `template.free_motions` (Soma 45 ids, first 194; test char 129).

- **Latest (2026-11-30 evening, Opus):** H5 part 4 (b31fe03: WASM `hod_state` + set_state/play_motion/facing/
  is_replay, the online state record; spec H5-21..25) and the store version guard MS-8 (600c8da: `mod_version` line,
  stamp, `newer_mod`, `hod.store.writable()`, mark `hodstores 2`; spec v0.24 "The proxy half"). Tests: char 129,
  charhost 61, store 145, run_all green. Boot check owed: `out\h5d_proxy\dxgi.dll` (md5 6945d753...; notes
  `hodproxy_h5part4_ms8_checks_2026-11-30.md` in the coordinator's notes folder; it replaces h5c). **Next:** hand-over
  `hodproxy_handover_2026-11-30_speed.md` (same folder): speed/jump modifiers, attack speed, item events, CotM D2.
- **H5, the character host engine surface (2026-11-30, v0.23 B-G; offline only):** `behaviour/bh_character_api.h` +
  `bh_character.h` (engine), `charhost.h` (guest half: per-seat slot vtable copy, slot objects, TryHurt/no-floor first
  (Q1), native_off, the command word), `charhost_tmpl.h` + generated `charhost_templates.h` (`gen_charhost.py
  [--check]`). Tests: `work/behaviour_dev/test_bh_char.cpp` (61), `test_charhost.cpp` (35; needs `out/simon_image.bin`).
  Decisions + Q1-Q10: the spec's "v0.23: the proxy half, H5". Part 1's boot check passed, smoke mostly (50af83d).
  **Part 2 (named motions H5-12..17, `hod.mute_native_voice`):** template `free_motions` + voice word in
  `gen_charhost.py` EXTRA (Simon 193-235, Soma none); tests 85 + 48 (bf3089f). **Part 3:** `hod.facing`,
  `hod.is_replay`, `p.atk` (H5-18..20). Part 4: see Latest. Owed: the boot check + game checks.
- **Mod save data, the proxy half (spec v0.22; committed 2026-11-30, `git log -- tools/hodproxy/behaviour/bh_store.h`; offline only):** `behaviour/bh_store.h` (stores.txt,
  root/XUID check, the `store.lock` boot worker, file format, load/write, transactions, the hook entry points) and
  `bh_store_api.h` (Lua `hod.store.*`, WASM `store_*`); four hub rows in `features.h` (8259E7B8 request, 8259CC08
  write, 8259CF98 load, 8247FE00 title; only with a good stores.txt); dev builds carry `hodstores 1`. Tests:
  `work/behaviour_dev/test_bh_store.cpp` (115, in `run_all.ps1`). Decisions (profile reason dropped, root from
  `--user_data_root`, WASM buffers, ...): the spec's "v0.22: the proxy half". **Owed:** boot check (asked of the
  runner) and the game checks (design §8b.9, brief §7).
- **Enemy Maker M5 shot modules (07c6b60):** `read_modules` (hub builds) takes
  `module dll/shot/dllshot<5 a-z0-9>.dll|dllshot<5>.dll|modules\harmonyrecomp_dllshot<5>.dll`, never
  `dllshotfcaxe` nor a path the exe registers. Owed: boot check.
- **Collision-lock fix (2026-11-30, analysis §6.1-6.3 all done):** `hubcore::lock_for` (bounded); Shield Rod's
  `incoming`/`buff_bonus`/`recover`/`observe_guard` wait 0.5 ms then skip ("state lock busy in ..."); `collision_locked`
  waits 20 ms, then a fallback lock (20 ms), then unlocked ("the collision lock was held 20 ms"); behaviour builds count
  `ThreadState::collision_lock`. Tests in `work/proxy_dev/test_shieldrod.cpp` (62). Owed: boot check + the Shield Rod
  hang test (analysis §8), asked of the runner.
- **Axe Knight axe + Dead Warrior vy_keep (2026-11-30, `axe_part_proxy_brief.md`):** `bcx_axe_paths` (after each own
  think: the copy's axes before their first update get +0x12C = its obj+0x34; logs "axe of <name> draws from"),
  `kVyKeepHalfh` -> Services vy_keep. Owed: the game checks (brief), then customenemies.BASE_GAME_SPRITES_PARTIAL["axe_am"].
- **`character` line (2026-11-30, v0.23 B):** parsed (bh_loader.h, `g_seat_mod`, `Mod::char_seats`); `ev_claims` scopes a
  host mod's claims to its seats' players (others: its added rows' defaults); id = `PF_CHARACTER` (ctrl vtable entry
  144 decoded, never called; any `li r3,N; blr` stub, Soma's too). `hod.character`, `filter = {character}`: H5. Owed: a game read.
- **Next:** hand-over `hodproxy_handover_2026-11-30_speed.md` (main coordinator's notes folder): speed/jump
  modifiers, attack speed, item events; H5's game checks; then CotM D2 per `COTM_ENEMIES_BEHAVIOUR_PLAN.md`.
  **Rule (db639b3):** a new or changed WASM import also updates `tools/hodlib/wasmcheck.py` HOD_IMPORTS in the same
  commit.
- **Earlier (2026-11-30):** CotM parts C + D (2981b84; questions 8-9 in the plan doc), character slots S5
  (`dlltest12`..`15` lines, marks `hodplayermodule dlltest12` and `dlltest12-15`; owed: boot check, G2).

- **Behaviour engine:** steps 1-2 and proof parts 1-3 (spec step 3) done, reviewed, committed (parts 2-3:
  `4002681`; game-test fixes after it). Game-tested 2026-11-29 evening: Refectio compiled, Lua and WASM all heal
  "level 1: 64.1 HP over 20 ticks" with the game's green numbers and draw their art. Arma Custos compiled +17.5 STR and
  Lua +16.8 STR, both by the formula. Three bugs found and fixed: player handles made by spawn had no owner (heals
  refused), the cast level was 1-based, and frame rectangles learned from scaled draws. Driver:
  `work\behaviour_dev\bh_proof.py`. Detail: `HOD_PROXY_HISTORY.md` (last section).
- **Modders' notes:** `docs/research/behaviour_api/MODDING_NOTES.md`. Examples: `tools/hodproxy/behaviour/proof/`.
- **Stats:** `hod.modifier` takes str, int, def, lck and atk (getter hooks; in game DEF/LCK/ATK/STR read +10/+20,
  hits hit harder; INT 7 -> 17 made Charlotte's spell hit 9 -> 13). The Lua plume draws (seen in game).
- **Open:** the status summary's character number (no status page in a stage); budget peak lines at stage_end; the
  body override in game. **Item slots (2026-11-29, own session):** mods name their items (every kind) and the Mod
  Loader numbers them per start (`docs/research/ITEM_SLOTS_SPEC.md`, `hodlib/itemslots.py`); the glyphs and
  familiars mods and the three proofs (`hod.data("items")`) carry no fixed index; no proxy change. Game-tested at
  glyphs 12/13 (`bh_proof.py setup 12`): compiled, Lua and WASM all cast and heal/buff. Keys move to UUIDs later.
  **Shield Rod on the behaviour API:** plan `docs/research/behaviour_api/SHIELD_ROD_BEHAVIOUR_PLAN.md`; engine parts
  A-H committed (`0616b38`, `3240fcc`, `ae305f2`), the Lua mod `proof/proof-shield-rod` (part I) built and reviewed,
  offline tests pass; **next: the game test** beside the compiled feature (`bh_proof.py sr-setup`, `run sr-compiled`
  / `run sr-lua`; user's OK + the lock). **CotM enemies on the API:** plan
  `docs/research/behaviour_api/COTM_ENEMIES_BEHAVIOUR_PLAN.md`; part A (enemy lines, `think`, enemy fields,
  `enemy_move`/`enemy_kill`; hook 82250B78 + vtable copy, no hodproxy.cpp change) committed, offline only; parts B + F
  (`dying` -> `{sequence_ticks}`, `e.death_ticks`, hurt `{absorb}`, `option` lines; thunks s2/s3/s32/s103 in the copy)
  committed 2026-11-30, offline only (plan §5 questions 6-7 for the game test); C + D committed 2026-11-30
  (questions 8-9); next E (sprites), then G (the three mods). Then Familiars, Nathan. Dev DLL: see the history's last section;
  release proxy unchanged since 0.5.5.

- **Behaviour engine: see §8.** The 3 MAJORs are fixed, reviewed and boot-checked (2026-11-29); next is step 2+
  (§8.3), each change reviewed (Sonnet high, two clean rounds, cap 3) and boot-checked.
### 8.1 What step 1 is (commit `682dcb1`)

All in `tools/hodproxy/behaviour/`, header-only C++ plus two vendored C runtimes:

| File | What |
| --- | --- |
| `bh_engine.h` | entry point: `bh::boot(sink)` reads `HOD_BEHAVIOUR`; if set: TLS slot, clock calibration, handle table, a self-check (one Lua script, one embedded 41-byte WASM `add`) |
| `bh_thread.h` | per-worker state in a `TlsAlloc` slot (never `thread_local`): held mod, game critical-section count, owner scope |
| `bh_clock.h`, `bh_timeguard.h` | QPC wall clock + `QueryThreadCycleTime`; the 20 ms CPU guard with excluded calls and nested entries |
| `bh_handles.h` | handle table: 64-bit `kind / index<<8 / gen<<32`, 32-bit generation, 1 s reuse delay, per-owner counts |
| `bh_modlock.h` | per-mod recursive lock: depth 4, one mod per worker, waits 0.25 / 2 ms, 50 ms total per owner update, try-only under a game section |
| `bh_snapshot.h` | lock-free immutable snapshot tables (two-parity reader counts; a publish waits as pending, never dropped) |
| `bh_drawlist.h` | three-buffer draw lists per (mod, owner): 512 draws, 2048 quad vertices; a stopped handler's draws are cut back |
| `bh_memory.h` | 16 MB per mod (Lua + WASM pages), allocator decisions, the 256 KB reserve inside engine functions, the 75% collection trigger |
| `bh_mod.h` | one mod: id, off flag, lock, memory, 64 KB capped log |
| `bh_lua.h` | Lua layer: allocator, count hook every 1000 instructions (re-raises stops past `pcall`), charge hook, `lm_call` (protected and nested entries; 3 time stops in 10 s = fatal), curated libraries, `require` at load only, light-userdata handles under one locked metatable, three-phase markers `bh_engine_enter/leave/dropped` |
| `bh_wasm.h` | wasm3 layer: gas armed before compile, `m3_CompileModule` at load, any trap fatal, `memory.grow` limited to the mod's room, no nested entry |
| `bh_wasmcheck.h` | (step 2) the WASM pre-validator: MVP only, `hod` imports, ≤256 pages, caps that bound wasm3's unmetered load |
| `bh_loader.h` | (step 2) loads `HOD_BEHAVIOUR`'s mods from `HOD_FEATURE_DATA\behaviour\<id>\` (`behaviour.txt`, §8.3) |
| `bh_api.h` | (step 2) the `hod.*` calls that need no game hook, `lm_emit`, the WASM imports (§8.3) |
| `lua/` | Lua 5.4.9 + 63 patches (`lua/PATCHES.md`); `lbh.h`/`lbh.c` = the charge hook |
| `wasm3/` | wasm3 main@`28ecb9af` + 5 patches (`wasm3/PATCHES.md`). NOT the v0.9.0 tag: it lacks gas metering, `M3_THREAD_LOCAL` and `d_m3GuardedMemory` |
| `vendor/` | `apply_lua.py`, `apply_wasm3.py` (re-make lua/ and wasm3/ from the tarballs; each patch is an exact replacement that must match once), `flags.txt` (wasm3's compile flags), `lbh.h`/`lbh.c` |

Budgets in the code: Lua 200,000 instructions per handler (x10 at load); wasm3 10^8 gas units per handler (about 2M
typical ops; 1 gas = 10,000 units; an ALU op costs 45 units); 20 ms CPU (200 ms at load); 16 MB per mod; 256 KB of
native stack needed to enter.

`hodproxy.cpp` calls `bh::boot` at the top of `install_hooks()` under `#ifdef HOD_FEATURE_BEHAVIOUR` (two small
blocks). The release `tools\hodproxy\build.cmd` does NOT define it: shipped proxies don't contain the engine.

### 8.2 The 3 review MAJORs: fixed 2026-11-29

1. wasm3's memory limit is never 0 (`wm_set_mem_limit`: 1 byte when no room is left, so `memory.grow` gets -1; the
   setter's refusal fails closed).
2. Nested same-mod entries spend the outer budget: `lm_call` charges the outer's cut hook step at the nested entry and
   the nested's at its exit (`lm_partial_step`: base - left), and re-arms a fresh step; `dropped` is saved/restored.
3. No unprotected raise: the load context lives in `LuaMod` (no registry userdata), scripts load through
   `lm_load_protected` (only an integer pushed outside), handlers are called by name through `lm_call_global`'s
   trampoline (the lookup is inside the pcall). The rule for every later path is in the comment above `lm_call`.
Also: `lm_set_stop` skips the hook while `lua_newstate` runs (round 1's conditional MAJOR), `drawlist_back` retries a
partial allocation, a stop at return drops results with `lua_settop` (MULTRET too). Tests added for each (Lua 69,
WASM 26, core 53). The old finding text is in `HOD_PROXY_HISTORY.md`.

### 8.3 Steps 2+ (the spec's "Next", with the plan session's parts)

- **Engine (this area):**
  - **done 2026-11-29:** the WASM pre-validator `bh_wasmcheck.h`, called first in `wm_load`: MVP only (every
    post-MVP opcode, form and section refused), function imports from `hod` only, one memory with a declared max ≤
    256 pages. Tests in `test_bh_wasm` (`test_precheck`, with a byte-flip fuzz through wasm3) and an ASan fuzz
    (`build_fuzz.cmd` → `out\fuzz_precheck.exe [n]`, 300k mutations clean). Also caps what makes wasm3's unmetered
    load slow: 1024 exports, 1024 locals per body and 65536 in all, the "name" section's subsections (the caps'
    largest module loads in ~11 ms). A second review loop (2026-11-29, rounds 1-3) added caps on what else makes wasm3's load
    slow: 4096 globals (wasm3 reallocates per global: 100000 took 33 s), 10000 data and 10000 element segments,
    10000 functions, 512 imports, one name budget across all name sections, 200,000 `local.set`/`local.tee` per
    module (wasm3's compile scans the operand stack at each: 2.8 s before), a block budget (the module's sum of
    params + locals + 1 over every block/loop/if ≤ 500,000: `PreserveArgsAndLocals` scans the stack per local, 25 s
    before), and wasm3 built with `-Dd_m3MaxFunctionStackHeight=2048` (was 8000; `vendor/flags.txt`). Each worst
    case at its cap loads in ≤ ~100 ms. Borderline, not capped: slot allocation under a deep stack (~0.3 s at 4 MB);
  - **done 2026-11-29 (`bh_loader.h`):** loading the mods `HOD_BEHAVIOUR` lists (comma-separated ids; `boot-check`
    alone loads nothing) from `HOD_FEATURE_DATA\behaviour\<mod id>\`. **The contract for the Mod Loader's start
    build** (the plan session writes it): `behaviour.txt` = ASCII lines, first `api <n>`, then `lua <script id>` or
    `wasm <script id>` per script in the block's order (1-16; `#` comments); the scripts as `<script id>.lua` (≤1 MB)
    and `<script id>.wasm` (≤4 MB) next to it. Ids follow `^[a-z0-9][a-z0-9-]{0,39}$`. Lua scripts share one state
    and load first (the first is the entry); then each WASM module, whose exported `hod_init` (no arguments or
    results) runs at the load budget. Any failure: that mod off with the reason logged, the others still load;
  - **done 2026-11-29 (`bh_api.h`, first part):** `hod.api`, `hod.log(level, ...)` (print is `hod.log("info")`;
    "debug" dropped until debug mode exists; v0.21 C metering: 256 values, 4 KB, 8 per value + 1/16 per byte),
    `hod.on(event, fn, {order, filter})` (§5.1's events; filter keys checked per event; `net:` and state hooks
    refused until they exist; 64 per mod; at load or in `stage_start` only), `lm_emit` (handlers by order then
    registration, each its own entry; a handler with a filter runs only when the event passes a match function; any
    stop in `stage_start` turns the mod off), `hod.rand`/`rand_int` (per-mod xorshift128+), `lerp`/`clamp`/`dist`,
    `hod.deferred()` (false). WASM imports from `hod`: `log(i32 level, ptr, len)`, `rand() -> f64`,
    `rand_int(f64, f64) -> f64`; an import of anything else is refused when compiled. Registrations made in
    `stage_start` last until `stage_end` (and are dropped at the next `stage_start` too). WASM log calls are capped
    (4 KB, the 64 KB log cap) but not yet gas-charged (wasm3 has no call to spend gas from a host function);
  - **next, in this order** (the rest of step 2; each part: tests in `work/behaviour_dev`, a Sonnet high review loop,
    a dev-proxy build with the §8.4 checks; game launches only with the user's OK). The rule for every engine
    function stays the three phases (v0.15/v0.16) and the unprotected-raise rule above `lm_call`:
    1. **done 2026-11-29 (`bh_data.h`):** `hod.data(name)`: strict iterative JSON (RFC 8259, UTF-8 checked, BOM
       skipped, duplicate keys refused, integers kept when they fit 64 bits) into C memory counted in the mod's
       16 MB (about 3x the JSON: 16-byte nodes, kids, a string pool), ≤4 MB per mod, depth ≤32, ≤32 files. Lua:
       full-userdata views (locked metatable `hod.data`: index, `#`, `pairs` in key order, `==`; writes raise;
       charged 8 per node + 1/16 per byte; `lm_to_dview` for phase 1). WASM (v0.7 E caller buffers, no `hod_alloc`):
       `data`/`data_num`/`data_len`/`data_str`/`data_key` by JSON pointer (RFC 6901, indexes from 0). Host imports
       now pay gas (`bh_wasm_spend_gas`, a wasm3 patch; `wm_pay` also checks the time guard), WASM `log` included.
       Engine log lines (off reasons) have their own 16 KB cap. Loader contract addition: `data <name>` lines in
       `behaviour.txt`, files `<name>.json` (told to the plan session). `K_DATA` handles stay unused (views are
       full userdata);
    2. **done 2026-11-29 (`bh_timers.h`):** timers: Lua `hod.after`/`hod.every` -> id, `hod.cancel(id)` -> bool;
       WASM imports `after`/`every(f64 s, i32 fn) -> i32`, `cancel(i32) -> i32` (fn: a table index, checked
       `void(i32 id)`). A `TimerSet` in the Mod record (256 per mod), counted in ticks of the mod's clock (s rounded
       up, ≥1/60 s, ≤ a year). `timers_run(mod, lm)` = one tick: sweep dead Lua references (protected), then fire due
       timers in (due, id) order, each its own entry with the handler budget; an `every` is rescheduled first (no
       catch-up), an `after` is killed after its call (retried next tick if the call couldn't enter). Registrations
       rule: Lua timers are `pending` until the outermost `lm_call` ends (`timers_settle`; a stop discards them).
       Timers made outside the load (`mod.loading` / `load.loading`) are stage timers, killed in `lm_stage_clear`
       (WASM-only mods need the part 5 driver to call `timers_stage_clear`). Extension beyond the spec:
       `hod.cancel` (the spec names no way to stop an `every`). `wm_call_fn` calls a function the engine holds;
    3. **done 2026-11-29:** `hod.vars(h)` (players, enemies, actors, shots): a full-userdata proxy (locked
       metatable `hod.vars`: index, newindex, `pairs`, `#`, `==`) over registry tables "hod.vars" (handle light
       userdata -> table) and "hod.vars.n" (key counts, 64 per object); the script never gets the table itself.
       `lm_vars_purge(lm, h)` drops one object's vars (to call from the remove event, part 5); no liveness check
       yet. `hod.shared.get/set` (`bh_shared.h`; the record `bh_sharedstore.h` in the Mod): per mod (its Lua and
       WASM share it), 256 keys / 256 KB counted in the mod's 16 MB, keys 1-64 bytes; values booleans, numbers
       (integers kept), strings ≤4 KB, flat tables ≤256 entries (keys strings/integers), each a tagged blob;
       raw reads (metatables ignored); charged 8 per value + 1/16 per byte. WASM: `shared_num`,
       `shared_set_num`, `shared_str`, `shared_set_str`, `shared_del` (numbers and strings; sets return 1/0).
       The store has no lock of its own: entries must run under the mod lock (part 5's driver takes it);
    4. **done 2026-11-29:** debug mode: `debug 1` / `debug 0` manifest line (Mod Loader contract addition, told to
       the plan session) -> `Mod.debug`: `hod.log("debug")` and WASM level 0 lines, script log cap 1 MB (64 KB
       off), `hod.debug.on()`, `hod.debug.assert(cond, msg)` (logs msg + traceback, then an uncatchable off-stop;
       a no-op off debug mode); `hod.debug.dump(v, depth)` works in both modes (raw reads, depth ≤4, 64 entries per
       table, 256 nodes, 4 KB, cycles, handles `<kind #i gen=N>` (no alive/stale yet), data views `<data name/path>`,
       vars `<vars of ...>`; charged 8/node + 1/16 byte). Tracebacks: `LuaMod::tb` (4 KB, outside the Lua heap),
       first error of an outermost entry, logged when it fails the mod closed: `lm_msgh` (the message handler
       `lm_call` now puts under every entry) for script errors, and `lm_raise_stop` / `lm_alloc` ("Sl" only) for
       stops, because a spent budget refuses the stop's message and Lua raises that as a memory error, which never
       calls a message handler. First line: the event and its C arguments (`api_format_args`). WASM:
       `debug_on() -> i32`, `debug_assert(i32, ptr, len)`. Not yet: WASM tracebacks (wasm3 built without
       backtraces), on-screen visualisers, `hod.debug.watch/stats/mark`, the last-5-starts logs (Mod Loader);
    5. **first part done 2026-11-29 (`bh_events.h`, not tried in game):** the global `stage_start`, `stage_end`,
       `frame` (player nil, dt) and `tick` (nil, 1/60). Hooks (`hodproxy.cpp`, dispatcher SetFunction as H5, only
       when `bh::g_nmods`): stage_start after H5's original enter (sub_82479490: the stage loads in the task's next
       updates); stage_end before the stage task's leave sub_82479568; a frame mark in its update sub_82479620; the
       global frame in the first player update sub_8244FFF8 (the hub's implied feature "behaviour", order 5: a
       dispatcher hook there never ran; after the game's update; dt = f1 at ctx+0x158 read before the call, clamped
       to 0..0.25) of each marked frame, one worker per frame (v0.6 C), serialised by an
       SRW try-lock; ticks at 60 Hz from the frames' time, ≤4 per frame, each followed by every mod's `timers_run`.
       One chain per event across mods (§2): (order, load order, registration; Lua and WASM share `Mod::reg_seq`
       and the 64-handler cap `Mod::nhandlers`), collected and run under each mod's lock (2 ms; stage events retry
       to 100 ms, then fail the mod closed; frame skips counted and logged at stage_end); `lm_emit_seq` runs one Lua
       handler; stage_start entries get the load budgets (v0.17). WASM `on(name, len, fn, order) -> i32` (frame/tick
       `void(i32 player, f64 dt)`, stage events `void()`; only in hod_init or its stage_start handlers). Log lines
       for the in-game check: "behaviour: event hooks: ...", "behaviour: first <event> (thread N)". From the source
       (FAST_PLAY.md §1/§2.5, RESEARCH_BEHAVIOUR_FACTS.md): the stage task's slots; the player update rotates over
       4+ workers. Unknown until the game test: whether the stage task's update and the player update run while
       paused, and whether leave runs on game over / quit / return to the lobby. **Per-player frame/tick done
       2026-11-29 (reviewed, 2 rounds clean; dev DLL `5ef62488`; stage-tested 17:58 in Chapter 1: Alucard's handle
       `<player #1 gen=1>`, his frame once per game frame and his ticks 60/s next to the global ones, nothing
       after stage_end; not tried with 2+ players or online):** the hub handler passes the
       player object (r3) and its number (+0x938); after the global work, each player's update runs its own frame
       (player, dt) and ticks (60 Hz from its own time, ≤4 per update) for the Lua handlers with a player filter
       (`{player=h}` or `{player=true}`: every player, an extension until mods can get handles; `hod.on` refuses
       other values), under `OwnerScope` with WAIT_OWNER_UPDATE, from a per-worker chain buffer (a dynamic TLS slot:
       no function-local static, its guard would add TLS). Player handles: `ev_player` (16 slots, K_PLAYER, owner =
       player number, ref = guest address), released at stage_start and stage_end. WASM has no per-player events
       yet (its `on` takes no filter); timers are still global (per-owner timers: later). **spawn/remove/death/revive done
       2026-11-29 (`bh_objects.h`; reviewed: round 1 two MAJORs fixed, rounds 2-3 clean; not tried in game):** hook
       points from an Opus static study of v0.6.0 (the object manager `*(0x8291D9F0)`: a 4096-entry handle table at
       +0xAC, the active tree at +0xC0; notes in the session notes folder `SPAWN_REMOVE_DEATH_RESEARCH`, not kept):
       spawn = the tree insert 825BDD98 when r4 == manager+0xC4 (r7 -> {key, handle}; once per object after its
       constructors; inside the critical section at manager+0x30), remove = the base destructor 825BD700 (r3; still
       readable), enemy death = the kill handling 82247990 (r3 = enemy; may miss remote kills online), player death
       and revive = HP (player +0x924 -> +88 -> +4 float) crossing 0 after each player update (no game function).
       Kind = base entity flags +8: 2 player, 4 enemy, 8/0x10/0x20 shot, 1 gimmick (actor); others make no events.
       Hooks only queue (1024; drops logged at stage_end); the queue drains at the stage task's update (objects spawn
       while the stage loads) and at the global frame, under `g_global_lk`. The registry (4096 open-addressing slots,
       one SRW lock) gives players the same handle as their frame events; remove purges `hod.vars` in every mod and
       releases the handle; a spawn over a still-registered address (a lost remove) starts a new handle. **input done
       2026-11-29 (reviewed, 2 rounds clean; not tried in game):** after the input builder 824495E8 (r3 = player,
       local only: +0x930 == 1; remote copies get zeros), the character's input block (player+0x924 -> +0x2C0: +0
       held, +4 pressed, +8 released, +0xC a fourth mask, +0x10..+0x1C sticks; 13 game-button bits: 0-3 directions,
       4-11 the remappable actions via the button config, 12 Start; names unknown beyond Shield Rod's X = 0x20, Y =
       0x40) is offered to the `input` chain inline (`ev_input`, owner scope): `{consume=true}` zeroes it (sticks too),
       `{buttons=[, pressed=, released=]}` replaces it (edges from `PlayerSlot::last_held`). `EmitReadFn` reads a
       blocking event's answer inside the handler's protected call (the pattern for the next blocking events); a
       handler whose entry didn't end cleanly changes nothing. Not handled: scripted input (+0x93C) and the pause
       flags (+0x94C, +0xB74) are not checked (field sizes unknown). **hurt/hit/mp_gain/attack done
       2026-11-29 (reviewed, 2 rounds clean; not tried in game):** `ev_block` = a blocking event's chain inline (args
       from the state, `EmitReadFn` answer, copy-restore on a miss), `ev_has` fast path. hurt: player = 8244BF10
       before (r3 player, f1 power (<0 heal: skipped), r7 type|status bits, r9 attacker game handle; cancel = r3 -1
       and no next(), as Shield Rod/Nathan); enemy = the damage scale 8245F478's f1 at return, for the thread inside
       an enemy's HP transaction 82246DF0 (a 32-slot thread table in features.h; the descriptor is shared by all
       targets, so it isn't written). hit: queued, from HP before/after (player stats+4, enemy +152; enemy hits fire
       only on the attacker's machine). mp_gain: 8244E3C8 before (f1; source by return address: 8244C6BC hit,
       8244E138 curse drain (was "regen"), 8245BA38 item, 8245BD64 hearts). attack: 8246C408 after (r3 weapon -> owner +0x2C handle;
       add_elements ORed into the returned flags; `scale` not here: the power is in the hit, collider +364). Bits:
       0x20 slash, 0x40 strike, 0x80 pierce, 0x100 fire, 0x200 ice, 0x400 lightning, 0x800 holy, 0x1000 dark,
       0x2000 curse, 0x4000 poison, 0x8000 stone (`hod.elements`). Left out: mastery (8245D008 computes the points
       itself into a per-character save word: the rewrite needs each character's save index), subweapon_cost
       (8246D8E8 is a generic row lookup; Nathan's module measures MP spent across the update instead). **Rest of item 5 done 2026-11-29
       (reviewed: round 1 two MAJORs + one borderline fixed, round 2 one MAJOR fixed, round 3 clean (the 3-round cap: one clean round); dev DLL `064daeae`; not tried
       in game; hooks from an Opus static study, notes `CAST_EQUIP_ANIM_DRAW_MENU_RESEARCH.md` in the session notes
       folder):** `before_update` / `after_update` (player, dt) around 8244FFF8 (Lua; `{player=}` filter). **cast**
       (player, kind, index, level) at 8244CA98 before (r3 player, r4 index in its item type, r5 spawn kind, r6 sub,
       r7 slot 1-4, level = caller's r1+100; kind 11/sub 1 = the mod channel, skipped): "refuse" skips it (no
       launcher, no packet) and a local player gets back the MP of this late update (saved at 824474D8 before);
       "handled" lets it run, then its launcher's factory call (82487EF8 from 0x8246FC40, launcher = r6-0x48) is
       skipped with r3 = 0 and fired byte +0x9C = 1 (only while still the launcher in that player's slot this stage).
       `miss=` (load only) is the declared answer when the handler can't run, by its filter, also lock-free for a busy
       mod. Kinds: 1 weapon, 2 subweapon, 5 spell, 6 glyph (others numbers; `hod.cast_kinds`). Not covered: held items
       (824501D0/824504F0), enemy casts (82252A68). **cast_preload** (player, kind, index) at the equip setter 8245A400
       (r3 equipment, +104 player handle, r4 item id -> type by first ids); handled/refuse skips 8248D998 on that thread
       (mod rows' preload only). **equip** / **anim**: diffs after the player update (15 words at *(player+0x9C8);
       body sprite *(player+0x2C) +100 clip, +86 frame, +88 change counter, player +56 motion), baseline first.
       **draw_body** (Lua, load only; hooks installed only then via `when`): scope at the owner draw 824476B8, then
       823D2648 for that body sprite: frame r4, palette byte +0x55, hide = skip with r3 = 0; frames/palettes bounded by
       the largest the game drew on that sprite+resource this stage. **menu** (screen code, nil): footer 823E4AB0 by
       return address (0x823EA31C equip; 0x823E6560, 0x823F42B0, 0x824347FC, 0x8243A924 unnamed: label in game),
       82412880 select; `hod.menu_screens`. WASM handlers for them: see the status block. Then items 6-8;
    6. **done 2026-11-29 (`bh_deferred.h`; not tried in game):** per (mod, owner) (owners: players 0-15 by +0x938, 16 =
       global) two queues of 256: deferred actions (a C function + 48-byte payload, run at the drain with no mod lock
       held; a full queue refuses: soft limit) and queued notifications (a non-blocking event's handler whose mod lock
       was busy, or that ev_chain left out, is queued instead of skipped, v0.7 E; full: the oldest lossy one (frame,
       tick, hit, anim, before/after_update, menu) is evicted, then the oldest plain one (spawn, remove, death, revive,
       equip); keep-class ones are never evicted and refuse when full, v0.10). Delivery keeps the handler (seq, or every
       handler / every filtered one when the whole mod was left out) and its filter (kind, player, screen). Drain points:
       the end of each player's update (its own queue, under its owner scope: the action context is "immediate"), the
       end of the global frame and the menu frame point (the global queue, under `g_global_lk`); a still-busy lock
       leaves the rest, in order; ≤512 entries per drain per mod; a drain reached under a mod lock does nothing.
       Lua actions are pending until the outermost entry ends (`defer_settle` next to `timers_settle`: a stop
       discards them, their function called with run = false). stage_start / stage_end drop every queue (counts
       logged per mod at stage_end); a player object's remove drops its owner's queues. `hod.deferred([h])` (WASM
       `deferred(i32 h) -> i32`): false only inside a player's own update for that player or no object. No API
       action uses the queue yet (the actions of v0.6 C come with their game calls); the object queue (1024) is
       unchanged (drops new events when full);
    7. **done 2026-11-29 (`bh_rules.h` tables, `bh_rules_api.h` calls; not tried in game):** per mod, per table an
       authoring copy (its lock) published as an immutable `bh_snapshot.h` snapshot hooks read lock-free; a publish
       that must wait (a reader holds the retired one) or fails sets `needs_flush`, retried at every drain point
       (v0.9). `g_rules_live[]` is each hook's fast path (`ev_wants(ev)` = handlers or a table, used by features.h).
       Readers order hits by (order, load order, id) and treat an off mod as withdrawn (its added rows answer their
       default, the rest are ignored: v0.10/v0.12). **Claims** (`hod.claim_skill{kind, index, result, mp_cost,
       player, order}`; WASM `claim_skill`): any matching claim decides `cast` and `cast_preload` (the first
       non-native; all native = native) and the event's handlers become KEEP/NOTE notifications at the player's drain;
       the deciding claim's `mp_cost` is checked and spent by features.h's cast hook on the local player only (short:
       refused, the native spend refunded). Added rows: `row` lines pre-claim refuse (or native) before any script
       (v0.9); two mods listing one row: the later one is refused; claiming another mod's row raises. Claims made at
       load last the start; changed outside the load they return to the load answer at the stage clear; stage claims go.
       **Damage rules** (`hod.damage_rule{target = player, when = {elements, status}, cancel | scale | set,
       strip_status, seconds, order}`): before the hurt chain, players only (cancel skips the chain). **Attack rules**
       (`{player, add_elements, hits, seconds, order}`): a swing = a new weapon object at 8246C408 (to check in game:
       does the game reuse the object between swings?); coverage fixed at the swing's start. **Modifiers**:
       `stat = "mp_gain"` (add, scale, source); since 2026-11-29 also str, int, def, lck, atk (getter hooks; see the status). **Body overrides**
       (`hod.body_override(p, {frame_map, palette, hide})`): read by the body draw (first mod in load order);
       `draw_body` handlers are now lossy notifications (their return value is unused) and the draw hooks are
       installed for mods whose Lua source names `body_override` or whose WASM imports it. `hod.withdraw(h)`,
       `hod.rule_uses(h)` (hits / swings), `hod.set_modifier`. Rules made outside the load are stage rules. Not in
       this build (they raise): `character=`, `absorb`, `flag`, `after_hit_seconds`, `heals = true`, attack
       `weapon`/`scale`/`swing_motions`, modifier `part`/`weapon`/`round`, menu tables, input claims;
    8. **done 2026-11-29 (`bh_budget.h`, `ev_undo` in bh_events.h; not tried in game):** every outer handler or
       timer entry with the handler budget (not the engine's own entries, not load / hod_init / stage_start) is
       charged after it ends to its (mod, owner) for this frame (owner = the player whose update runs it, else the
       global one; a frame = the stage frame mark or a menu frame point, `g_budget_frame`): Lua ≤1,000,000
       instructions, WASM ≤4,000,000 ops (gas left from the new wasm3 patch `bh_wasm_gas_left`, ÷50); past it the
       mod fails closed. Engine-wide ≤2,000,000 Lua-instruction equivalents per frame (a WASM op = 1/10): past it,
       further counted entries answer as declared (a one-shot timer retries next tick), nobody is turned off, the
       count is logged at stage_end. First figures, to measure in game; risk to measure: the global owner's bucket
       holds timers, object events and menus together (many spawns while a stage loads). `ev_undo` (once per off
       mod, at the end of the global frame, the menu frame point and stage_end, under its own lock with a try-lock,
       no other mod lock held): `rules_undo` (everything but the added rows, kept at their default), its queues
       dropped (actions released), its timers killed, every handle it owns released; its Lua/WASM stay allocated.
       Nothing yet to undo for actors, shots, strikes, sounds, overrides and input masks (no API makes them).
       (The frame rollover's spurious refusal: fixed 2026-11-30, one 64-bit word for frame and total.)
    Known gaps from step 2 so far: no per-tick total CPU cap for 256 timers + 64 handlers (part 8); `order` accepts numeric strings; wasm3 slot
    allocation under a deep stack ~0.3 s at 4 MB (not capped).
- **Proof (spec step 3):** Refectio and Arma Custos in Lua, side by side with the compiled `glyphs` feature
  (`tools/hodproxy/glyphs.h`). Then one glyph compiled to WASM (`clang --target=wasm32 -mcpu=mvp -nostdlib`; the
  toolchain's clang has the target and `wasm-ld`).
  - **Part 1 done 2026-11-29 (not tried in game; reviewed: round 1 two MAJORs fixed (status summary only for r3 == 0,
    other r3 logged once; the cast level's low byte), round 2 one MAJOR fixed (no game scope across next() or a game
    call: the call builds its frame below the context's r1), round 3 clean; the 3-round cap, so one clean round):**
    `bh_game.h` (GameScope in ThreadState: the hook's ctx + base; `g_game` = features.h's `behaviour_game_call` /
    `behaviour_game_field`, set by a static constructor), `bh_game_api.h` (`hod.get(p, f)` / `p.<f>`: hp, hp_max, mp,
    is_local, alive, index, `equip.0-14` (hod.get only); `hod.heal`, `hod.add_mastery` deferred to the player's drain,
    local live players only; `hod.skill_power(p, kind, index, level 0-based)` now; kind glyph only: game kind 3), the
    `str` modifier (MS_STR; features.h hooks 82452658 STR total, 8245D9A0 status summary; WASM stat 2). Hubmasks
    regenerated (55 functions: step 2's hooks had none yet). Tests `test_bh_game.cpp` (mock bridge) 68.
  - **The game test of part 1 (user's OK):** install `proof/proof-refectio` and `proof/proof-arma-custos` as
    behaviour mods (`HOD_BEHAVIOUR`, files under `HOD_FEATURE_DATA\behaviour\<id>\`) on glyph rows the Mod Loader
    adds, beside the compiled `refectio` / `arma-custos` on Dana's indexes 8/9 (or alternate runs on the same index).
    Compare: the cast log lines (the compiled ones print r9 + 1; the Lua ones `level + 1`: **check the cast event's
    level is 0-based like the factory's r9**), HP per tick and the green numbers, mastery points, STR on hits and on
    the status screen (the dev log line "status summary asked for character N": if Shanoa's live screen passes 6, the
    r3 == 0 gate needs a rule for it), the buff's end at death / time / stage exit.
  - **Part 2 plan (the cast art; the user asked 2026-11-29 evening: "do part 2 and 3, then test all"):** what the
    compiled art does is all in `glyphs.h` (header comment + `Art`, `art_resource`, `art_request`, `art_draw`,
    `draw_smoke`): the sprite file served by the Mod Loader (`data/opd/skill/rfx/p_rfx00.opd`, `acx/p_acx00.opd`),
    loaded with the skill-resource preload 82486F58 by game path, found with the sprite lookup 823D2520 (FNV-1 of the
    resource name, 825BFF28), drawn with 823D2648 on a scratch copy of the caster's body sprite (a hub block), r8 the
    vertex RGBA (alpha byte = opacity), r7 2 = mirrored; the plume rewrites the returned packet's 4 vertices (+424,
    40 bytes each). Engine side: `bh_drawlist.h` already has the per-(mod, owner) three-buffer lists (DrawCmd, quads
    ≤2048 verts) but nothing queues or draws them yet. Suggested shape: `hod.sprite(path, {names})` -> asset handle
    (loaded/kept like `art_request`/`art_keep`), `hod.draw(sprite, frame, x, y, {relative="after_body", blend,
    opacity, flip, scale_x/y})` and `hod.draw_quads{source={sprite, frame}, verts={{x,y,u,v,color}x4n}}` queued
    from a player's frame handler and drawn in that player's owner draw 824476B8 after next() (features.h's
    `behaviour_owner_draw` exists for draw_body: its hook is installed only when draw_body is wanted, so it needs its
    own `when` for draws; open a GameScope only around the engine's draw call, never across next()). Sound
    (`hod.sound`): glyphs have none; shieldrod.h plays cues by name ("SE_SR_%04X", its own bank): copy that path only
    if cheap, else leave it for Shield Rod. Then the proof mods get their art (Refectio rings, wisps, flecks, the
    plume; Arma's head and ring burst) following glyphs.h's numbers.
  - **Part 3 plan:** WASM imports for part 1's calls (`get_num(p, field_id)`, `heal`, `add_mastery`,
    `skill_power`) and part 2's draws; note WASM entries don't settle pending deferred actions yet (only
    `bh_lua.h:614` calls `defer_settle`): decide (queue as not pending, or add the settle to the WASM entry). Then
    Refectio's logic in C compiled to WASM (`clang --target=wasm32 -mcpu=mvp -nostdlib`, as `build_rules.cmd`
    builds `wasm_test\rulemod.c`), a proof mod `proof-refectio-wasm`, tests beside the Lua one.
  - **"Test all" (the user's OK in chat, 2026-11-29 evening):** game tests of items 5-8 and of parts 1-3, via the
    test lock and §8.5 / `bh_stage.py` (Wrexxial copies only, never game_fresh_v060; close the game after).
    **Done 2026-11-29 evening** (parts 2-3 built and committed `4002681`; the test's results, its three fixes and what
    stayed open: `HOD_PROXY_HISTORY.md`, last section). Rerun: `python -I work\behaviour_dev\bh_lock.py take 30`, then
    `bh_proof.py setup`, then `bh_proof.py run lua 3 8` (8 Refectio, 9 Arma Custos). Wait for the stage, press R3,
    and cast with B (`bh_pad.py`). Release with `bh_lock.py release`.
- **Then:** Shield Rod, the CotM enemies, Familiars, Nathan. Each one gets a Sonnet high review; game tests only with
  the user's OK.
- **Licences:** Lua and wasm3 are MIT. A release that ships the engine needs both notices in the package.

### 8.4 Building and testing the engine

- **Tests** (in the gitignored `work/behaviour_dev`):
  - `build_core.cmd` → `out\test_bh_core.exe` (53 checks);
  - `build_lua.cmd` → `out\test_bh_lua.exe` (69);
  - `build_wasm.cmd` → `out\testmod.wasm` + `out\test_bh_wasm.exe` (80). Run it from `work\behaviour_dev`: it opens
    `out\testmod.wasm` by relative path.
  - `build_loader.cmd` → `out\test_bh_loader.exe` (42; writes `out\loader_tmp`) and `build_api.cmd` →
    `out\test_bh_api.exe` (63). Both link the objects of `build_lua.cmd` and `build_wasm.cmd`: run those first.
  - Build from PowerShell with `cmd /c "<full path>\build_x.cmd"` (Git Bash can't run a .cmd by name). The
    "vswhere not recognized" line is harmless.
- **Dev proxy:** `work\behaviour_dev\build_proxy.cmd` → `work\behaviour_dev\out\proxy\dxgi.dll`. Never into
  tools\bin.
  - It compiles `lua\*.c` and `wasm3\*.c` as C, with `-ffunction-sections -fdata-sections` and wasm3's flags from
    `vendor\flags.txt`.
  - Then it compiles `hodproxy.cpp` with the release flags plus `-DHOD_FEATURE_BEHAVIOUR=1`, linked with
    `/OPT:REF`.
- **After every build,** check with `toolchain\clang+llvm-20.1.8-x86_64-pc-windows-msvc\bin\llvm-readobj.exe`:
  - `--coff-tls-directory` must show only the CRT's 8 bytes (End - Start = 8, the same as the release DLL);
  - `--coff-imports`, diffed against `tools\bin\hodproxy\dxgi.dll`, may add only `CompareStringW`,
    `GetCurrentThread`, `GetCurrentThreadStackLimits`, `QueryPerformanceFrequency`, `QueryThreadCycleTime` and
    (since part 5's mod-lock waits, 2026-11-29) `SwitchToThread`; `work\behaviour_dev\check_proxy.ps1` builds and
    checks all of this;
  - no `SetConsoleCtrlHandler` and no vectored or unhandled-exception handlers (without function sections, wasm3's
    console handler gets linked).
- **Re-making the vendored sources:**
  - the unpacked `lua-5.4.9.tar.gz` (sha256 2335b6c5...) and the wasm3 tarball of commit 28ecb9af (sha256
    5ecbb885...) are already in `work/behaviour_dev/src_lua` and `src_wasm3_main`;
  - run `python -I tools/hodproxy/behaviour/vendor/apply_lua.py`, then `apply_wasm3.py`;
  - new downloads need the user's OK.


## Retired hand-over notes (moved here verbatim 2026-12-06 by the old-version clean-up)

Their open items are carried: owed tests 226/230/231/232 and 162/163/168 in `owed-game-tests.md` (triaged 2026-12-05);
the minor follow-ups are done except the moving-platform self-check (`HOD_PROXY_START_HERE.md` §5); Plan Q5 is in
`docs/research/proxy_notes/KNOWN_BUGS.md` "Open design items".

### From `docs/research/proxy_notes/hod-proxy-owner.md` (takeover note, 2026-11-22)

#### Title: HoD proxy: owner note (HoD Proxy session, from 2026-11-22)

The user decided on 2026-11-22 that the HoD proxy gets its own session. That session is now its owner. Before this,
the Make-new-enemy tool session (local_6be41279-df8b-4da8-8fd6-d4a37a36f38a) owned it.

**Owned:** `tools/hodproxy/` (`hodproxy.cpp`, `collshapes.h`, `build.cmd`, `dxgi.def`, `test_collshapes.cpp/.py`) and
the `tools/bin/hodproxy/dxgi.dll` it builds.

**Not owned:** `tools/enemyai/hodai_exe.h`. The proxy includes this AI engine, but it stays with the Enemy Maker
session unless that session hands it over. Same for `hodlib/enemyproxy.py` (sync and placement; its keep-files are
`fastplay.keep` and `collision-shapes.keep`) and `play_chapter.py`. Other sessions ask this session for proxy changes.

Status: takeover only. No code changed, nothing built, committed or launched.

#### What the proxy is (as of 2026-11-22, `hodproxy 2`)
- A `dxgi.dll` next to `harmonyrecomp.exe`. It forwards the 20 dxgi exports through jump stubs to
  `dxgi.chain.dll` (refused if it is another HoD proxy, detected by `kMark`) or to the system dxgi.
- **DllMain** (`proxy_attach`, small frame, heap buffers, no `thread_local`):
  - only in `harmonyrecomp.exe`, it opens `hodmods\hodproxy.log`;
  - `arm_fastplay` (the `HOD_FASTPLAY` nonce must match `hodmods\fastplay.json`, which is then renamed `.used`);
  - `patch_exe` patches the exe's import slot for `rexruntime!KernelState::RegisterRecompiledModule`.
- **At the first registration** (`hook_register`; no guest thread is running yet):
  - `install_hooks` finds the FunctionDispatcher by scanning `Runtime::instance()` for the vtable[0] == SetFunction.
  - Then, in this order:
    1. `collshapes_boot` when `HOD_COLLSHAPES=1`;
    2. H5 stage-enter (`sub_82479490`) for base clones, plus the bcx thunks (`AllocateThunk`);
    3. if Fast Play is armed, H0/H1 (logos and title) and H3/H4 (menus).
  - Finally it registers the `hodmods\modules.txt` modules, only when their `runtime` line matches rexruntime's
    TimeDateStamp and SizeOfImage.
- **Base clones / bcx:**
  - At each stage start, H5 inserts `hash(name) -> factory` into the exe's class map using the game's own insert.
  - Clones with their own AI or sprites get a per-object copy of the class vtable, with think (+112) and first update
    (+8) set to proxy functions.
  - `hodmods\baseclones.txt` (`engine`/`clone`/`gravity`/`opd` lines) is untrusted and checked line by line.
  - Every service is checked against the known code at the first stage; a mismatch turns off only that service.
- **Extended collision** (`collshapes.h`, Wrexxial v0.6.0 only):
  - Each function gets a size + FNV-1a 64 fingerprint check (`kCsFuncs`, 8 functions).
  - A boot self-check of 1,596,036 comparisons runs on scratch memory.
  - Then 14-byte `jmp [rip]` entry jumps go over the 5 functions. There is no trampoline: the ports replace the
    functions entirely.
- **Log lines other tools parse:**
  - Play and the Mod Loader read `hodproxy.log`: "hooks in place (logos, title)", "hooks in place (menus)", "the
    stage started", "baseclones: stage hook in place", "collshapes: on/off (...)".
  - The tools find the proxy by `kMark` ("dxgi.dll proxy for HarmonyRecomp enemy modules").
  - Don't change these strings without updating the readers.
- **Build:** `tools\hodproxy\build.cmd` (portable clang 20.1.8 in `toolchain\`, MSVC libraries via `tools\vsenv.cmd`;
  `-static`, `/DEF:dxgi.def`, libcmt).
- **Offline check:** `.venv/Scripts/python.exe -I tools/hodproxy/test_collshapes.py`.

#### Rules I follow (standing + proxy-specific)
- **Native code:** no exe/runtime rebuilds; the proxy is the only native code we ship. No `thread_local`. DllMain work
  stays small, with heap buffers.
- **Every build:**
  - Fingerprint per build, fail closed: an unknown build logs "off (why)" and runs stock.
  - Boot-check: start with and without each `HOD_*` switch, still alive after ~25 s, and the expected log lines.
  - Record the md5 of every build given to testers.
- **Game launches:** only with the user's go-ahead in chat. Close the game and test servers by PID; never kill by
  image name.
- **Commits:** ask before committing. In shared files, partial commits with a private index.
- **Line endings:** LF, except CHANGELOG.md (CRLF).
- **Changelog:** every change goes in `CHANGELOG.md` (Unreleased).
- **Reviews:** 3-reviewer rounds (medium/high/max) until 2 clean rounds in a row.

#### Hand-over received 2026-11-22 ~21:45 (proxy-handover-from-enemy-maker.md, the authoritative list)
- **Uncommitted work:** none. The last proxy commit is 99812ac, and tools/hodproxy plus hodai_exe.h are clean.
- **Builds:**
  - tools/bin dxgi.dll is **471b2df5**, the 0.4.0 rebuild of the 99812ac source. It is **not boot-checked**; the
    user said no more re-tests.
  - The game folder has **789e31c6**, partly checked.
  - Builds that passed in game: bd4ff976 (full) and 6a78ff05.
- **Owed in-game tests:** 226 (Chapter 1 with the mod on), 230 (two players online) and 231 (game_v060_tag).
- **Couplings:**
  - kEngine=2 must equal enemyproxy.EXE_ENGINE.
  - The parsed log lines are listed in the hand-over §3.
  - baseclones.txt limits: 8 MB and 64 clones.
- **Minor follow-ups:**
  - trace label wording;
  - restore-protect failure ignored;
  - the moving-platform (object) paths are not in the boot self-check;
  - build_exe could reuse the tested dll when the source hash is unchanged (rebuilds aren't byte-identical).

#### Open items inherited (before the hand-over; superseded by the section above where they differ)
- **Extended collision:**
  - Passed in game with proxy bd4ff976: 224, 225 and section 5.
  - Still owed: two players online (230), another build (231), and the procs test (232, not proxy).
  - Risks noted in COLLISION_SHAPES.md §6.
- **Base clones** (owed-game-tests.md): many items of rounds 54-57 were tested on 2026-11-22 (part 31).
  - Still open: 162/163 (walls off in mode 1), and 168's Wrexxial gravity FAIL (+232 = 1.0).
  - Also open: "present" path (same stage twice), skeletal classes, and armc02 bat.
- **Unreviewed builds** noted earlier: f9cc12aa, 730959c6 and cd40ddcc. Which dxgi.dll is current (repo vs. game
  folder) is asked in the hand-over.
- **Plan Q5** (later): move `modules.txt` and the clone libraries out of `<exe>\hodmods\`.

#### CVHDmods: status 2026-11-22 late
- **Approval:** the plan is approved (not for the current release). Phase 0b and Phase 3 (virtual packages) are
  dropped: Dana's packages install like chapters.
- **Phase 0c:** done (static).
- **Phase 0a:** the spike is built in `work/proxy_spike` (gitignored, not shipped; `tools/hodproxy` unchanged) and
  reviewed in 5 rounds (rounds 4 and 5 clean). Offline tests pass.
- **Game-copy run:** done 23:31-23:33 on the user's yes. **Verdict: YES**, every game-data access goes through
  rexruntime's imports. The copy was unchanged and then deleted.
- **Phase 0 status:** complete for the proxy side. Phase 2 (M1) and Phase 5 wait for the plan session's go.
- **Details:** `cvhdmods-phase0.md`.

#### CVHDmods plan (docs/research/CVHDMODS_PLAN.md): proxy phases 0, 2, 3, 5 are mine. NOT built until the user approves.

#### Phase 0 feasibility, from reading the sources (rexglue-sdk commit pinned by Wrexxial v0.6.0, the v0.6.0 binaries)

**(a) Which game file opens go through rexruntime's imports.**
- **Guest file access always goes through the VFS:**
  - The guest CRT shims (`kernel/crt/file.cpp`: `CreateFileA_entry`, `FindFirstFileA_entry`, ...) and `NtCreateFile`
    all go through `VirtualFileSystem::OpenFile` / `ResolvePath`. None touches host files directly.
  - A `HostPathDevice` mount (`game:`/`d:`, `update:`, and each DLC package root) **builds its whole entry tree at mount
    time** (`PopulateEntry`, recursive `ListFiles` = `FindFirstFileW` / `FindNextFileW`).
  - Sizes come from that listing (`nFileSize*` -> `entry->size_`).
  - Opens use `FileHandle::OpenExisting` -> `CreateFileW`; mapped opens use `MappedMemory::Open` -> `CreateFileW`.
  - Missing entries are resolved lazily through `ListFiles` again.
  - So **listing hooks must report the replacement's size** (mandatory, not cosmetic), and the hooks must be live
    before `SetupVfs`.
- **Timing is fine:**
  - `rexruntime.dll` imports `dxgi.dll`, so the proxy's DllMain runs before any rexruntime code.
  - The IAT is already bound then; `patch_exe` relies on the same fact for the exe.
  - Patching a few rexruntime IAT slots in DllMain is the same small kind of work as today.
- **rexruntime's KERNEL32 imports:**
  - Relevant to the four hooks: `CreateFileW`, `GetFileAttributesExW`, `FindFirstFileW`, `FindNextFileW`.
  - Also imported: `CreateFileA`, `FindFirstFileExW`, `GetFileInformationByHandleEx`, `GetFileSize(Ex)`,
    `ReadFile`, `CreateFileMappingW`.
  - The STL (`std::filesystem`) is linked **statically** into rexruntime: MSVCP140 exports no `__std_fs_*`.
    `std::filesystem::exists`/`file_size`/`is_directory`/`directory_iterator` therefore go through rexruntime's own
    `GetFileAttributesExW` / `FindFirstFileExW` / `CreateFileW` + `GetFileInformationByHandleEx`.
  - **Add `FindFirstFileExW`** to the hook list.
- **Gap the plan does not list:** `rex::filesystem::OpenFile` = **`_wfopen`** (UCRT, `api-ms-win-crt-stdio`). The UCRT
  calls `CreateFileW` from its own imports, so the rexruntime `CreateFileW` hook never sees these opens. They are:
  - the **content header** reads (`ReadContentHeaderFile`, `LoadPackageLicenseMask`);
  - `HostPathEntry::Truncate`;
  - other `OpenFile` callers.
  - rexruntime imports `_wfopen`, `_fsopen`, `fopen` and `_stat64i32`, so these can be hooked the same way, through
    the import slot. **Add `_wfopen` (and `_fsopen`/`fopen`/`_stat64i32` for safety)**.
- **The exe's own imports** (`CreateFileW`, `FindFirstFile(Ex)W`, `GetFileAttributesExW`) belong to its `dlc.cpp`
  installer and other host code. Leave them unhooked, as the plan says.
- **Conclusion:** M1 is feasible with about 8 import hooks, not 4. The rest of the design stands: per-start table,
  read-only, normalised paths, targets only inside loader_data.
- **Spike 0a still needs a logging-only build on a game copy** to confirm that no game read goes another way.

**(b) Virtual packages.**
- **How the content manager enumerates:**
  - `ListContent` lists `content_root/<xuid>/58410A7A/00000002/` with `FindFirstFileW` (directories only).
  - For each directory it then needs `Headers/00000002/<id>.header`: `std::filesystem::exists`, then `_wfopen`, then
    `file_size`, then a `XCONTENT_AGGREGATE_DATA` read. A license mask follows it, via `LoadPackageLicenseMask`.
  - Without a header, the package is skipped.
- **The mount is writable:** each package is mounted as a **writable** `HostPathDevice`
  (`ContentPackage`, read_only = false).
  - Its `Initialize` **creates the folder** when `exists()` says it is missing.
  - So the virtual folder must answer `GetFileAttributesExW` as a directory, or the runtime writes a real folder into
    the user content tree. That would break the runtime-only rule.
- **Design implication:**
  - Use a **prefix redirect** (the whole `<content>/<id>/...` tree maps to `loader_data/built/pkg/<id>/...` in
    `CreateFileW`/`GetFileAttributesExW`/`FindFirstFile(Ex)W`), not per-file lines.
  - Inject `<id>` into the parent's listing, and virtualise the header file (served through the `_wfopen` hook).
- Feasible on paper. The spike is still needed: the game may also check something through Xam (license, content
  flags).

**(c) Trampolines on the recompiled host functions** (capstone over harmonyrecomp.exe v0.6.0 with its .map).
- **Across all 34,306 `sub_` functions:**
  - 98.5% have a plain prologue in the first 14 bytes (push/mov/sub/movaps): copy it as is.
  - 297 have a `jmp` there (tail thunks), 173 return within 14 bytes, 45 have a `jcc`, and 7 have a RIP-relative
    operand.
  - None is shorter than 14 bytes to the next symbol.
  - **No direct branch anywhere targets bytes 1..13 of any function.** The recompiler never loops back into the host
    prologue, so a 14-byte entry jump cannot be jumped into.
- **The 61 exe functions Dana's code names** (`REX_EXTERN(sub_...)`; an upper bound, since some are only called):
  - **all 61 have plain prologues**, with no RIP-relative, branch or ret in the first 14 bytes;
  - their sizes are 336-20,032 bytes.
  - A small x64 length decoder is therefore enough: push/pop, mov/lea reg-mem with no RIP, sub/add imm, movaps
    [rsp+x], nop. Refuse anything else, so that function's feature stays off. The fingerprint gate stays as in
    collshapes.
- **Conflict:** Dana overrides `sub_823C31D8` (the cell read) and uses `823C3F30`/`823C5098`. Extended collision
  replaces `823C31D8` fully.
  - Phase 5's hub must own that entry and run collshapes as one chain participant (or its port as the "original").
  - Don't write two jumps on one entry.
- **Also:** about 44 of Dana's 105 addresses are module functions (`836D....`, `85xx`/`89xx`/`8BF1....`). Those live
  in the module host DLLs (`harmonyrecomp_DLL_*.dll` / clone-kit builds), so they need their own fingerprints per DLL.
  For clone-kit modules, a source edit is preferable.
- **Unwinding:** while the relocated prologue runs in the trampoline, there is no unwind info for that address. An
  exception or a stack walk (Tracy, crash dumps) in those few instructions would fail. Add RtlAddFunctionTable entries
  for the trampoline pages, or accept this and document it.

#### My view of the CVHDmods proxy phases
- **Phase 0:** a logging-only build on a game copy settles (a) and (b) in one launch. (c) is answered statically
  above and is favourable.
- **Phase 2 (M1): feasible, medium.**
  - The hook list grows to `CreateFileW`, `GetFileAttributesExW`, `FindFirstFileW`, `FindFirstFileExW`,
    `FindNextFileW`, `_wfopen`/`_fsopen`/`fopen`/`_stat64i32`.
  - Plus the size patching in listings, and a per-handle find-state for injected entries.
- **Phase 3 (M2): feasible on paper, highest uncertainty.**
  - Prefix redirect, header virtualisation, and avoiding the writable mount's `create_directories`.
  - The fallback (Q4) exists.
- **Phase 5 (M4): feasible, low risk for the 61 exe functions.** Trampolines with a whitelist decoder, the hub with
  chain order, `HOD_FEATURES`, and folding collshapes into the hub for `823C31D8`.
  - Porting ~360 KB of C++ into the proxy is the real cost. It must follow the proxy rules: heap state, no
    `thread_local`, nothing in DllMain.
  - Recommend separate .h/.cpp files per feature and per-feature self-tests like `test_collshapes`.

Scratch scripts (read-only), in `C:\Users\<you>\AppData\Local\Temp\claude\5884175b14474b45\c2b5988a-7624-4dca-a7fb-2b9912a395d8\scratchpad\`:
- `entries.py` (all functions);
- `dana_entries.py`, `dana_targets.py` (Dana's 61 functions and the branch-target scan);
- `dana_funcs.txt`.

### From `docs/research/proxy_notes/proxy-handover-from-enemy-maker.md` (2026-11-22 ~21:45)

#### Title: HoD proxy hand-over from the Enemy Maker session ("Make-new-enemy tool for both recomps")

Written 2026-11-22 ~21:45 KST.

#### 1. Open proxy work

**None uncommitted.** `git status` shows tools/hodproxy/* and tools/enemyai/hodai_exe.h clean against HEAD.

My last proxy commits:
- **99812ac** "HoD proxy: Extended collision". Files: collshapes.h (new), test_collshapes.cpp/.py (new), hodproxy.cpp, tools/hodlib/enemyproxy.py (collision-shapes.keep).
- **8e65d6c / df0c66a**: per-copy sprite names for base-game copies. hodproxy.cpp parses the `opd <name> <file>` line in baseclones.txt.
- **Comment-only edits**: collshapes.h's "rows 4 and 8 px above" comment went into 99812ac. Nothing pending.

Known small follow-ups, not done (review minors, all judged MINOR):
- The boot self-check doesn't drive the moving-platform (object) paths. They're covered offline by test_collshapes.py, and the 8-function size+hash pin ties that to v0.6.0.
- The trace labels in collshapes.h say "row 4 px away" for the 8-px row too (cosmetic).
- The page-protection restore in patch_entries ignores a VirtualProtect failure on restore (harmless).
- An idea from the main session: build_exe could reuse the tested dxgi.dll when the proxy source hash is unchanged, because rebuilds aren't byte-identical and each forced a new boot check.

#### 2. Builds and tests

**Fingerprints (md5):**
- tools/bin/hodproxy/dxgi.dll: **471b2df5be67f5c5d5a6ef958aac2e46**. This is the main session's latest 0.4.0-ALPHA rebuild, from the same source as 99812ac. NOT boot-checked by me; the user said no more re-tests.
- recomps\wrexxial\game\dxgi.dll: **789e31c6674f7f1c5dbc0ff8f4e6e7f5**. The previous 0.4.0 rebuild, partly checked (part 34): collision off PASS; collision on, self-check equal and standing on a bottom quarter PASS. The game was then closed by something else, probably another session's Stop, before the 0x13/0x14 checks.
- game_fresh_v060's dxgi.dll: I didn't check it. The main session reinstalled 0.4.0 there.

**Builds tested in game with this source:**
- bd4ff976: full collision pass.
- 6a78ff05: boot off/on and the block checks PASS (part 32).

Results are in side-session-notes\local_c47badf5-ccb1-446a-9e12-c0ecf4d1d9b7\game-test-results-2026-11-15.md (parts 24-34).

**Owed in-game tests** (side-session-notes\local_c47badf5-...\owed-game-tests.md):
- **Done:** 224 (boot without the mod) PASS. 225/227/228/229 are effectively covered by parts 31-33 on bd4ff976/6a78ff05: every block from every side, landings, slopes, patrolling enemies.
- **Still owed:** 226 (Chapter 1 with the mod on), 230 (two players online), 231 (game_v060_tag build check). 232 (Play leaves another install's game running) PASSED in part 33.

#### 3. Rules I followed (beyond the standing ones)

- **kMark** (hodproxy.cpp:93) = "dxgi.dll proxy for HarmonyRecomp enemy modules". enemyproxy.py uses it to recognise our dxgi.dll (file_has_mark); never change it.
- **Log lines the tools/tests parse or check:**
  - "hodproxy 2 (… AI engine N)"
  - "modules: …" (match / refused / none added)
  - "RegisterRecompiledModule hooked"
  - "baseclones: stage hook in place"
  - "fastplay: …"
  - "collshapes: on (self-check: N comparisons equal in X ms; …)" or "collshapes: off (<reason>)"
  - "bcx: line N refused: unknown"

  Play/fastplay and our test runners grep these; keep the wording stable or tell the sessions.
- **baseclones.txt** (written by tools/hodlib/enemyproxy.base_clone_settings; parsed in bcx_read_settings):
  - An `engine N` line must equal hodexe::kEngine, or the whole file is refused.
  - Then `clone <game> <mode> <spr> <hex|->`, optional `gravity <game> <k>`, and optional `opd <game> <file>`.
  - Unknown lines are refused singly ("unknown"); an old proxy must keep the clone.
  - Whole-file limit: 8 MB (enemyproxy MAX_BASE_CLONES_BYTES) and 64 clones (MAX_BASE_CLONES).
- **modules.txt**: one line per module, naming this rexruntime build (name + timestamp + size); a mismatch is refused.
- **hodexe::kEngine coupling:** hodai_exe.h's kEngine (currently 2) must equal enemyproxy.EXE_ENGINE. Bump both with any change to the base-clone AI engine in hodai_exe.h. The DLC module engine is separate: hodai_engine.cpp, its version = enemymodule.engine_version (a source hash, currently 1b48d0cdce10), and it doesn't touch the proxy.
- **Keep files** in hodmods\: fastplay.keep (unless fastplay.off) and collision-shapes.keep keep the proxy in place (enemyproxy._kept); sync never deletes collision-shapes.keep.
- **Extended collision:** only with env HOD_COLLSHAPES=1 (play_chapter --collision-shapes sets it for levels needing it) AND the size+FNV hash pin of 8 functions for Wrexxial v0.6.0. All-or-none 14-byte entry jumps at hook_register time, never in DllMain. Trace: HOD_COLLSHAPES_TRACE=1 (cap 20000).
- **Base-game rule (user):** never edit or hook original base-game enemies/AI; act only on copies (copied vtables per clone object).

#### 4. How I build and boot-check

- **Build:** `tools\hodproxy\build.cmd`. It calls tools\vsenv.cmd for the MSVC libs and uses the portable LLVM in toolchain\clang+llvm-20.1.8 (clang++ -O2 -std=c++20, static, lld, dxgi.def). The output is tools\bin\hodproxy\dxgi.dll.
- **Offline tests:**
  - `python tools/hodproxy/test_collshapes.py` (compiles the game's recompiled functions plus collshapes.h with build.cmd's flags; 10 tests, includes the full self-check).
  - The keep-file test (tools/hodlib, 11 tests).
- **Boot check:** Wrexxial v0.6.0 in recomps\wrexxial\game only (Dojutsu is dropped). Through the shared lock (Desktop\COMPUTER_TEST_LOCK.md).
  1. Collision off: the editor's Play of a plain level, or a plain start via gamepaths.launch_command. Never run-game.ps1 for Wrexxial; it refuses now.
  2. Collision on: a level needing Extended collision through Play. Pass = "collshapes: on (self-check: 1596036 comparisons equal …)".

  After Play, the game's dxgi.dll must equal tools/bin's (Play's sync places it). Pass for 1 = the stage reached, normal hook lines, no collshapes line. Restore the folder afterwards (Play copy, hodmods, dlc_packages.txt in CRLF).
- **Runner scripts** are in my scratchpad (gt15\slot1.py, run_coll.py); copies of gt.py/run_m4.py are in side-session-notes\local_c47badf5-...\tools\.

hodai_exe.h (the base-clone AI engine) stays with me, unless the user decides otherwise.

## Moved from START_HERE 2026-12-06

Old status block (2026-12-05), word for word:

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
