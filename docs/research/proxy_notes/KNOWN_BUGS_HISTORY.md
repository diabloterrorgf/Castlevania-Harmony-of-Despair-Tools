# Known bugs: history (old releases, 0.5.0 to 0.7.3)

The current list is `KNOWN_BUGS.md` next to this file. This file keeps what the old lists said and what became of
each item. Written 2026-12-06 by the old-version clean-up (coordinator 15's brief: "consolidate older files into new
ones; old bugs we never fixed tracked in current files").

## Files retired on 2026-12-06 (git keeps them: `git show 8cbbef5a:<path>`)

| Retired file | What it was | Where its content went |
|---|---|---|
| `docs/research/cvhdmods_notes/CVHDMODS_KNOWN_BUGS_0.5.0.md` | Player-facing known bugs for the 0.5.0 notes (Nathan, Start wait) and "not seen in game yet" | The same text is in CHANGELOG.md's 0.5.0 "Known bugs" (released history). Verdicts: table below |
| `docs/research/cvhdmods_notes/CVHDMODS_CHANGELOG_0.5.0.md` | Draft of the CVHDmods part of the 0.5.0 changelog | CHANGELOG.md 0.5.0-SUPERALPHA (the released text). Nothing else in it |
| `docs/research/cvhdmods_notes/RELEASE_050_NATHAN_MISSING.md` and `docs/start_here/releases/RELEASE_050_NATHAN_MISSING.md` (two copies of one log) | 0.5.0 -> 0.5.2 release investigation: missing build inputs, frozen-exe hashing, path-dependent fingerprints, the 0.5.1 build | `docs/start_here/RELEASES_HISTORY.md` "What was wrong, and the fixes" (items 1-2) already held the summary; the few extra facts are in "0.5.0-0.5.2 investigation" below |
| `docs/research/proxy_notes/PROXY_051_AOB_FINGERPRINTS.md` | The 0.5.1 request to the proxy session: AOB-masked fingerprints, warn never block | Done in 0.5.1. Workflow: `HOD_PROXY_START_HERE.md` §8.6; cause and request: "0.5.1 fingerprints" below |
| `docs/research/proxy_notes/RELEASE_TESTS.md` | The 2026-11-24/25 release test log (Nathan, CotM enemies, crash, bomb through floors) | "0.5.0 release tests" below; game rows are in `game-test-results.md` |
| `docs/research/NATHAN_KNOWN_BUGS_ANALYSIS.md` | Root causes of the compiled Nathan's Tackle bug and five terrain limits (2026-11-30) | The game's own martial-art MP check and payment (still used by `hod.cast_skill`): `RESEARCH_BEHAVIOUR_FACTS.md` "Martial arts: how the game checks and pays MP". Nathan-only parts: obsolete, summary below |

## Verdict for every item the old lists named

"Obsolete" means the feature that had the bug no longer ships: the compiled Nathan is retired (CHANGELOG:
"seat 12 is no longer kept for the retired compiled Nathan"; the host Nathan replaced it), the compiled
Glyphs, Shield Rod and Familiars ports were deleted in 27107d27, and Dana's five CVHDmods ports are not shipped since
2026-12-02 (`tools/modloader/mods/` has none of them).

| # | Item (first seen) | Verdict | How we know |
|---|---|---|---|
| 1 | Nathan's Tackle stops dashing after one MP refusal (user's hand test 2026-11-25; 0.5.0 notes) | Fixed, then obsolete | Fix 74b54311 (paid once); game PASS: `game-test-results.md` "2026-11-30 02:17-02:50 KST: Nathan's Tackle fix". Compiled Nathan retired |
| 2 | Nathan's shots near slopes and walls: arcs up a slope, Golem wave climbs a 3-cell step, Saturn shots lost by a wall, Diana fireball past a thin wall, level shots into floor slopes (2026-11-24 reviews; 0.5.0 notes) | Obsolete | Limits of the compiled module's `SweepTerrain`; proposed fixes never applied; module retired |
| 3 | Accepted minors of the 2026-11-24 reviews: Griffin spawner without a terrain check, familiar fire spawned deep in a wall, per-frame clear 823C1CA0 unlocked (RELEASE_TESTS) | Obsolete | Nathan and Familiars ports gone; `823C1CA0` appears nowhere in `tools/hodproxy` at 8cbbef5a |
| 4 | Fixed in the release tests: Nathan-only collision crash (dfe1695, 2df60b4), Apollo + Salamander bomb through floors (9cb2e3c), Skeleton Bomber 8 px into the floor (731e6aa), Uranus summons cut off (68eb579) | Fixed, then obsolete | Summons and Bomber CONFIRMED in game: `RESEARCH_BEHAVIOUR_FACTS.md` "Game run 2026-11-25" captures |
| 5 | Mod Loader: closing HoD Tools while Start waits drops the wait silently (d0b2349 reviews, 0.5.0) | Fixed 2026-11-29 | `modloader.py` `wait_left_over` (start_wait.json; the next open says the Start was dropped) |
| 6 | Mod Loader: a change made in the Level Editor doesn't call off a Start waiting in the Mod Loader (0.5.0) | Fixed 2026-12-06 (was carried open): the editor's Install and Play copy write `loader_data/editor_changed.json` (`modloader.note_editor_change`); the loader drops a waiting Start pressed before it (`_editor_change_since`), `test_start_wait.py` case 13. Before: | Only the Mod Loader's own page actions and "started another way" call `_wait_cancel` (`modloader.py` /api/launch/cancel, /api/state); `tools/editor/server.py` has no call |
| 7 | Mod Loader: a build taking over 90 minutes ends the Start wait (0.5.0) | Changed: 180 minutes, by design | bd256f47 (`START_WAIT_MAX = 180 * 60`); listed as a limit in `KNOWN_BUGS.md` |
| 8 | Mod Loader: no Cancel button for a waiting Start (0.5.0) | Fixed | bd256f47 (`btn-wait-cancel`, `loader.js`) |
| 9 | Mod Loader: Start waited for the build, then never launched the game (release tests 2026-11-24, finding 5) | Fixed | d0b2349a "Start waits for a player module / CotM kit build, then starts the game" |
| 10 | HoD proxy: the collision lock could deadlock with Shield Rod (release review round 3, 2026-11-25) | Fixed; watch item carried | 33dcef45 (bounded waits), 27107d27 (Shield Rod port removed), static re-check at 2a37a230 (`work/collision_lock_1206/FINDINGS.md`). The "held 20 ms" log line stays a watch item in `KNOWN_BUGS.md` |
| 11 | Collision lock: chandelier gimmick lock and ~400 unresolved calls "not excluded" (2026-11-30 analysis) | Covered | Same static re-check: only leaf locks and a try-only mod lock under the collision lock |
| 12 | CotM Skeleton Bomber module's kFeet = 8 (2026-11-29) | Fixed, then obsolete | kFeet dropped in `sbomb_module.cpp`; CotM enemies port not shipped |
| 13 | Not seen in game (0.5.0): Nathan's cards from enemies and Hard boss chests, the Black Dog aura, the new DSS sounds; CotM Poison Worm's small worms, Cerberus's laser, souls 116-118, the Lightning Orb, Compendium entries | Obsolete | Both ports retired / not shipped |
| 14 | Not seen in game (0.5.0): saves with a mod turned off | Dropped | The user: "doesn't matter" / "I dont care about saves" (2026-11-24) |
| 15 | 0.5.0 package lacked the player-side build inputs (`nathanmodule/src`, `cotmmodule/src`) | Fixed in 0.5.1 | `make_package.BUILD_INPUTS` + `missing_build_inputs`, `tools/test_make_package.py` (main 8d71c5f) |
| 16 | Frozen program hashed `.py` files it doesn't have (`playerhost.build_step_files`, 0.5.0 hotfix 1) | Fixed in 0.5.1 | `playerhost` keys by the version in the compiled program (main 8d71c5f) |
| 17 | `resrecipes.code_hash` keyed by file names only in the compiled program (0.5.1 follow-up) | Fixed 2026-12-06 | a6aa2d05 (`code_hash.txt`, `resrecipes.py` `_stamped_code_hash`) |
| 18 | HoD proxy features off on players' own Setup builds: fingerprints depended on the install path (0.5.0) | Fixed in 0.5.1 | `hubmasks.h` / `gen_hubmasks.py`, warn never block (`HOD_PROXY_START_HERE.md` §8.6) |
| 19 | Player report "DSS isn't working" after hotfix 2 (0.5.0) | Obsolete | Compiled Nathan retired; diagnosis kept below |
| 20 | 0.5.2: the Sword Card arrows (`font-glyphs`) and the SotN card icon (`sotn-card-icon`) not seen in game | Icon PASS; arrows owed | Icon: `game-test-results.md` "2026-12-01 08:15-09:20 KST: K7 built-ins without compiled code (runner 12)", row 5. Arrows: owed row in `TEST_STATUS_INDEX.md` |
| 21 | 0.5.2: the new chest rates in play | Obsolete | The ported chests no longer ship; the rule (a `chest-items` chance counts in thousandths) stays in the guides |
| 22 | 0.5.5: a clone build from a packaged install under a Windows user name longer than 8 characters | Untested; owed | Proven only by the clang repro (`tools/hodlib/test_leak_message.py`); owed row in `TEST_STATUS_INDEX.md` |
| 23 | 0.5.x: a full Nathan clone build from a fresh packaged install | Obsolete | Compiled Nathan retired |
| 24 | 0.7.3 draft notes' known limits: Getsu's sword wave stays at its first size | Fixed | CHANGELOG 0.8.0 "the sword's wave now grows as Getsu's does" (game-checked) |
| 25 | 0.7.3 draft: Glasya Labolas slides on its path and never goes back to it | Fixed | CHANGELOG 0.8.0 "Glasya Labolas hops along its path and goes back to it" (game-checked 2026-12-05). The Succubus following a path only with "No disguise" is a design limit (her disguise never moves) |
| 26 | 0.7.3 draft: a music zone tests the player's feet | Not a bug | That is the 0.7.3 fix itself (zones used to test the body's middle) |
| 27 | 0.7.3 draft "not yet tested": `item_slots` `characters` key, DS / PoR ROM art, `cell_height` shapes | PASS | CHANGELOG "Tested since" lines; `game-test-results.md` "2026-12-04 23:25-23:45 KST `cell_height` collision shapes" |
| 28 | 0.7.3 draft "not yet tested": two players online (draw fix, select voice, script calls on players, 0.7.1 online items) | Owed: needs two PCs | `RELEASES_START_HERE.md` status ("Owed: two players on two PCs online"), `work/two_pc_1206/PLAN.md` |

Also Nathan-only and not version-named, left in place as research: `HOD_PROXY_FINAL_REVIEWS.md` (its accepted minors
and netplay minors are all the compiled Nathan's: obsolete), `NATHAN_PORT.md`, `NATHAN_PROXY_WORK.md`,
`DANA_HANDBACK.md` §3.4 (bugs handed back to Dana for his own mods).

## 0.5.0-0.5.2 investigation (from RELEASE_050_NATHAN_MISSING.md)

- The released package is the compiled kind: its `tools/` is a copy of `work/exe/tools` (Nuitka), so
  `make_package.TOOL_DIRS` doesn't apply to it; only `build_exe.py` `DATA` decides what ships beside the exe.
- Hotfix 1 added the two `src` folders; hotfix 2 (`HoD-Editor-0.5.0-SUPERALPHA-hotfix2.7z`) added
  `hodlib/playermodule.py`, `hodlib/enemymodule.py` and `nathanmodule/nathanmodule.py` from 7c360c6. Both were
  superseded by 0.5.1.
- "DSS isn't working" (sound plays, no gold pulse, no fire whip, Card Swap empty): the cast sound is the module's
  code, the rest the proxy's nathan-dss handlers. Likeliest cause: the game started without the Mod Loader's Start,
  so `HOD_FEATURES` wasn't set. The real cause turned out to be item 18 (fingerprints off on every Setup build).
- The GitHub release leaves out Dana's sources (`make_github_release.py` drops the two `src` folders, user's call).
- 0.5.1 was built in worktree `work/release051` (branch `release/0.5.1-superalpha` from d352b51): af04d2e (proxy) +
  aa46896 (package fixes); main 8d71c5f. Boot check passed 2026-11-25 20:31-20:40 KST on `game_release`.

## 0.5.1 fingerprints (from PROXY_051_AOB_FINGERPRINTS.md)

- Cause: the exe embeds the build tree's `__FILE__` paths, so a player's Setup build (another install path) has a
  longer or shorter `.rdata`, and every RIP-relative disp32 to data after those strings changes. Compared with
  capstone on Dana's Setup build: all 34 hooked functions were the same code at the same host RVA; 13 matched byte
  for byte, 21 differed only in displacements. Our two builds matched only because both were built in one folder.
- The user's rule (2026-11-25): "Wrex build might change ... do not block the mods. Just make a warning." A masked
  mismatch hooks anyway and logs a fixed `features: warning:` line, which the Mod Loader shows; only what can't be
  hooked at all is refused.

## 0.5.0 release tests (from RELEASE_TESTS.md, 2026-11-24/25)

- Game copy `recomps\wrexxial\game_release`, made from the dev install without logs, editor bundle, `user\cache` and
  the proxy's runtime files; release kit `work\release_kit` (its own Mod Loader on port 8791, junctions to the
  toolchain: remove junctions with rmdir before deleting the kit).
- The Mod Loader's Start launches without `--mnk_mode`; scripted menus needed `mnk_mode = true` in the copy's toml.
- Crash 2026-11-24 17:06: Dana's core installs the collision lock (823C4C40, 823C5098) and the request guard
  (823C4EC8) for every mod; our port gave them only to familiars and shield-rod, so a Nathan-only start ran without
  them. 823C4C40 can reallocate the vector 823C5098 walks: the lock is the real fix, the guard a second layer.
- `823C2340` is the whole-cell water query (bit 0x08), never a floor: shots must use the floor push `823C2D80` and
  the wall probes `823C2468` / `823C2720`. The wall probes count bit 0x02 only (flag 1 adds ceiling-slope solids);
  the floor push counts bit 0x01, below a slope's surface. (Also in `COLLISION_PROBES_FLOOR.md` / `_WALLS.md`.)
- A level copies its mod enemies' sprites at install, so after a mod's art changes its levels need installing again
  (fixed later in d352b51, `_refresh_mod_art`).
- Clock note: on 2026-11-24 a lock line read 05:33 KST for a check that may have run in the daytime; cause unknown.

## Nathan's two known bugs (from NATHAN_KNOWN_BUGS_ANALYSIS.md, 2026-11-30)

- Tackle: every Tackle was paid twice. The game's command starter already checks and pays a martial art's MP (see
  `RESEARCH_BEHAVIOUR_FACTS.md`), and the module's `BeginTackle` paid again, so at 15-29 MP the starter took 15,
  entered state 37, and `BeginTackle` refused: MP taken, no dash. The starter's payment was also counted as a
  sub-weapon throw (Pluto + Manticore refunds, Pluto + Serpent extras). Fixed in 74b54311, game PASS.
- Terrain: the five limits in item 2 came from the port's own sweep (`nathan_projectiles_guest.h`): wall probes
  don't see floor slopes; the floor push counted only while a shot moved down; a shot starting in terrain could
  leave only while young and moving toward Nathan. Proposed fixes (a spawn sweep from the body centre; the 48-px
  first-frame climb only in floor-slope cells; floor slopes for level shots via the raw cell) were never applied.

## Second sweep (2026-12-06, every past version and stale notes)

Retired (git keeps them: `git show 8cbbef5a:<path>`):
- `docs/release_drafts/RELEASE_NOTES_NEXT.md`, `DISCORD_NEXT.md`, `REVIEW_NEXT.md`: the 0.7.3 drafts and the
  0.7.0-0.7.3 Opus review, left after 0.7.3 was published (2026-12-04). The published text is in CHANGELOG.md 0.7.3.
- `docs/research/proxy_notes/hod-proxy-owner.md` and `proxy-handover-from-enemy-maker.md` (2026-11-22 hand-over
  notes): moved verbatim to the end of `docs/start_here/HOD_PROXY_HISTORY.md`.

Moved to history (stale status): MAIN_COORDINATOR_START_HERE §2-§4 (to MAIN_COORDINATOR_HISTORY, with verdicts);
CVHDMODS_START_HERE's old "Next" plan (to CVHDMODS_HISTORY); Charlotte mods' v0.5.1 and v5-patch items marked
obsolete (the v7/v6 scripts replaced the patches); HOD_PROXY_START_HERE's "released proxy 0.7.3" line now 0.8.1.

| # | Item (first seen) | Verdict | How we know |
|---|---|---|---|
| 29 | 0.7.3 review MAJOR 1: the online role check made every machine the host (`hod.is_host`) | Fixed before 0.7.3 | `features.h` now asks 8243F6D0, 82441B00, 82441F48 (the game's two-call check); review fixes 97f9d50, 18a74f2, d252657 (HOD_PROXY_START_HERE status) |
| 30 | 0.7.3 review MAJOR 2: patrol paths stop past 64 paths / 256 placements | Fixed | CHANGELOG patrol paths: 1024 paths and 4096 enemies, game-tested with 70 paths |
| 31 | 0.7.3 review MAJOR 3: one-way stairs changed custom levels that never opted in | Fixed | `collshapes.h` `stair_support` now needs the stage's table (`t &&`, lines 419, 596; df5dcf91) |
| 32 | 0.7.3 review minor: `resources.py` `"\,"` escape | Fixed 2026-12-06 | `RUSTY\\,` in the docstring; `python -W error` compiles the file; `hodlib/test_resources.py` all passed |
| 33 | 0.7.3 review minor: new hooks share feature ids | **Accepted limit: carried** | `features.h` rows 5841, 5846, 5847 |
| 34 | 0.7.3 review minor: mid-stage abilities seen late online | **Accepted limit: carried** | visual only |
| 35 | 0.7.3 review minor: `hod.enemy_path` wording read as tested | Fixed | CHANGELOG now says it was tried in the game 2026-12-05 |
| 36 | 0.7.3 review minor: patrol paths online (owed 277), the 0.7.3 notes' two-player items | Tracked | owed-game-tests 277, 285; two-PC plan |
| 37 | 0.7.3 review minor: stage-name check case-sensitive (`modloader.py:726`) | Not found at HEAD | no "official stage" check left in `modloader.py` (code changed since) |
| 38 | 0.7.3 review minor: one-way stairs in default chapters under runtime cell changes | Obsolete | MAJOR 3's fix keeps stairs to stages with a table |
| 39 | Proxy hand-over 2026-11-22: owed 226/230/231/232, 162/163/168, "present" path, skeletal classes, armc02 bat | Tracked / done | owed-game-tests (230 PASS 2026-12-05, 232 PASS, 168 PASS part 33; item 4 triage covers armc02 and the classes) |
| 40 | Proxy hand-over minors: trace labels, VirtualProtect restore, build_exe reuse, moving-platform self-check | Done except the self-check | HOD_PROXY_START_HERE §5 ("done 2026-11-30 except one") |
| 41 | Proxy owner note: Plan Q5 (modules.txt out of `<exe>\hodmods`) | **Open design item: carried** | never done |
| 42 | MAIN_COORDINATOR §4 2026-12-02 tasks (Dana's answers, 0.6.x proxy boot check, runner19 lists, Dana v8 updates, scripted CotM v4, WASM C4) | Done / superseded / obsolete | see MAIN_COORDINATOR_HISTORY "Old sections 2-4" |
| 43 | RELEASES "given to other sessions": Nathan's CotM card icon via `item_icons` | Done | `rom-icon` `AAME`, game-tested (CHANGELOG "Item icons from Circle of the Moon and Rusty") |
| 44 | RELEASES "given to other sessions": icon-sheet merge in Lua/WASM | **Open design item: carried** | not re-checked |
| 45 | Charlotte mods: v0.5.1 builds never tried; v5 water-flag edge owed | Obsolete | the patches were replaced by scripts v7/v6 (CHARLOTTE_MODS status) |
| 46 | GLYPHS_PROXY_SETTINGS: 82486F58 loads bare `data/` paths through the redirects | PASS | game-test-results 2026-12-05 00:24-00:40 ("Art loaded PASS", Refectio and Arma Custos) |
| 47 | Research "owed" sections, done parts: COLLISION_SHAPES §7.4 K10-G1..G6; ATTACK_SPEED C1, C2, C4, C6; ENEMY_DLLS §7.5.6 and per-copy sprites; ENEMY_AI 4.7-4.9 and 168; FROM_SCRATCH M2; FAST_PLAY 1-4, 6; SURVIVAL step 4 (S1b); SHOT_MODULE question 4; MOD_SAVE check 6; CHARACTER_HOST H1, H3, H5; the hosts' core checks | PASS | game-test-results rows found by the 2026-12-06 triage (K10, C1/C2, owed 8-48 and 216-222, 127-171, 181-187, S1b, "Mods bring shot modules too", "Mod save boot", charhost sections) |
| 48 | Research "owed" sections, tracked parts: Gloop/Fungo compendium (owed 207), Xenia (180, 192), host remote views (YK6, two PCs), Axe Armor damage, Shanoa rapier, enemy sounds tones | Tracked | owed-game-tests and TEST_STATUS_INDEX rows |
| 49 | Research "owed" sections, untracked parts | **Carried** | `KNOWN_BUGS.md` "Owed checks listed only in research docs" |
| 50 | Open questions in the Dana-port research (GLYPHS_PORT, SHIELD_ROD_PORT, FAMILIARS_PORT, CATACOMBS_PORT Q2, the behaviour plans for those ports, NATHAN_DSS_NUMBERS checks, cvhdmods overnight/morning notes) | Obsolete | the ports no longer ship; the files stay as research |
| 51 | `docs/OVERNIGHT_TEST_REPORT.md` (2026-10-27) "not verified" items | **Carried** (3), not testable (1) | kept as the measured-limits report other notes cite |

## The old KNOWN_BUGS.md, as it stood at 8cbbef5a (2026-12-06)


Started 2026-11-25 by the HoD proxy session, at the user's request: "Just keep track of the bug for now, we need to release. Known Bugs."

### Nathan (CVHDmods port; module tools/nathanmodule, proxy feature nathan-dss)

- **The Tackle stops dashing after one refusal for lack of MP.** Reported by the user in a hand test, 2026-11-25.
  - **To reproduce:** with too little MP, do the Martial Art (down, down-forward, forward + attack). The Tackle is refused. From then on, even with enough MP, the same input takes the MP but doesn't dash.
  - **Code:** nathan_tackle_guest.h BeginTackle / UpdateTackle / EndTackle, with the state-37 hooks in nathan_module.cpp (sub_836D16C8 / 17A8 / 18B8). The logic is the same as Dana's original (the port only adds the kTacklePaid record), so it is probably in his version too.
  - **Cause:** not found yet. A refusal writes the Tackle word as 2 and returns without setting the motion (+0x248), the move flags or the state timer (+0x238). The next update ends the state through the game's own exit.
  - **Next step:** work/release_tests/tacklewatch.py logs the state, the Tackle word, the timer and MP while someone reproduces it in game. It wasn't run while Nathan was in a stage.
- **Small gameplay limits** accepted in the 2026-11-24 reviews of the terrain fix:
  - Arcs (Diana + Mandragora/Cockatrice lobs, the Pluto bone and axe) cast facing up a slope die at spawn.
  - A Diana + Golem ground wave cast into a step up to 3 cells high pops onto it.
  - Saturn + attribute familiar shots aimed 30° or more upward, with Nathan's back near a wall, are lost.
  - A Diana fireball can appear past a wall 1-2 cells thick when Nathan touches it.
  - Level shots pass into floor slopes, as in Dana's original.

### Fixed during the release tests (for reference)

- A Nathan-only game crashed in the collision code: dfe1695 + 2df60b4.
- Apollo + Salamander's bomb fell through the floor: 9cb2e3c and its review fixes.
- The Skeleton Bomber was drawn 8 px into the floor: 731e6aa, plan session.
- Uranus summons were drawn cut off: 68eb579, plan session.

### Mod Loader: Start waiting for a build (plan session, d0b2349; accepted minors from its reviews)
- (Fixed 2026-11-29) Closing HoD Tools while Start waited for a build dropped it silently: now loader_data/start_wait.json
  is left while it waits, and the next open says the Start was dropped (not resumed): modloader.py wait_left_over.
- A change made in the Level Editor (its own window) does not call off a Start waiting in the Mod Loader.
- A first CotM enemies build that takes over 90 minutes ends the wait with a note: press Start again.
- There is no Cancel button for a waiting Start: any change in the Mod Loader calls it off.

### HoD proxy (0.5.0 release build; watch item, not a seen bug)
- **(Resolved 2026-12-06) The collision lock could deadlock with Shield Rod.**
  - Fixed in 33dcef45: the waits on the collision lock are bounded (20 ms, then a 20 ms fallback lock, then the thread
    goes on unlocked). Shield Rod's port (`shieldrod.h`) was removed in 27107d27.
  - Re-checked at HEAD 2a37a230 (static): the collision lock can't be part of a deadlock. Only leaf locks and a
    try-only mod lock are taken under it.
  - Details, the whole proxy's lock graph and small follow-ups: `work/collision_lock_1206/FINDINGS.md`.
  - **Still to watch:** the log line "the collision lock was held 20 ms" means a holder was stuck. The game then slows
    down instead of hanging. Report that line's thread id.
  - The history below is kept for reference.
- **Was: the collision lock can deadlock with Shield Rod** (release review round 3, 2026-11-25; analysed 2026-11-30,
  static, not seen in game). Full analysis and the fix brief: `COLLISION_LOCK_ANALYSIS.md`.
  - Since 0.5.0 the lock is on for every start that registers a mod's module (collision-guard), including CotM-only and Steam-started Nathan games.
  - **Concrete cycle (shield-rod on):**
    - Thread A: Shield Rod's `frame` holds its `g_lock` while it submits colliders, and so waits for the collision lock.
    - Thread B: holds the collision lock in 823C5098 and runs a hit callback. The callback reaches 82246DF0 enemy HP (`recover`), 8244BF10 incoming damage or 82451AA8 DEF, and each blocks on `g_lock`.
    - Single player is enough (the Alucard Shield leech hitting an enemy updated on another worker). The result is a hang, not a crash.
  - Fix brief sent to the proxy session: bounded waits on `g_lock` in those hooks, and a 20 ms bounded wait on the collision lock as the safety net.
  - **Not excluded:** the chandelier (82388720 holds its gimmick lock +0xB0 while querying) and about 400 unresolved virtual calls and module callbacks under the lock.
  - Behaviour, Nathan, glyphs and Familiars take only leaf, try or bounded locks under the collision lock.
  - **To watch:** a game hang in a Shield Rod game; after the fix, the log lines "state lock busy" / "collision lock was held 20 ms".
- (Fixed 2026-11-29) CotM enemies: the Skeleton Bomber module kept Dana's kFeet = 8, so its bomb left from (and throw ranges counted from) 8 px lower than intended (the game keeps it on the floor). kFeet dropped in sbomb_module.cpp; not seen in game yet.
