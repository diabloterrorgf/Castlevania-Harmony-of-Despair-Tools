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

## Moved out by the to-do migration (2026-12-06, `TODO_TRACKING.md` §7 M6)

The sections below left `KNOWN_BUGS.md` when bugs got `B-` ids and checks became index rows.

### Open design items, as they stood (moved 2026-12-06)

- Plan Q5: move `modules.txt` and the clone libraries out of `<exe>\hodmods\` (HoD proxy owner note, 2026-11-22;
  never done). Now `T-proxy-modules-txt-location` in `TASKS.md`.
- The item icon-sheet merge as a Lua/WebAssembly capability: done (441b1420; CHANGELOG "tried in the game
  2026-12-05").
- "Any enemy as the boss": research 0ac0f88c, build 12948e06; its game checks are `C-editor-boss-exe-copy` and
  `C-editor-stage-boss-any`. Charlotte's `hold_for` kick: decided no (user, 2026-12-06).

### Untested carried from old releases (rows in `docs/research/TEST_STATUS_INDEX.md`)

- 0.5.5: a clone build from a packaged install under a Windows user name longer than 8 characters.
- 0.5.2: the `font-glyphs` arrows on screen (the `sotn-card-icon` part passed in the game).
- 0.7.x online items: two players on two PCs (`RELEASES_START_HERE.md` status, `work/two_pc_1206/PLAN.md`).

### Owed checks listed only in research docs (found 2026-12-06; in no test list before)

Matched against `owed-game-tests.md`, `TEST_STATUS_INDEX.md` and `game-test-results.md` on 2026-12-06; done and tracked
items are in `KNOWN_BUGS_HISTORY.md`. Each needs a game run (the user's OK and the lock) unless marked "static".

- `ATTACK_SPEED_RE.md` §7: C3 (state time, Simon state 53 not reached), C5 (online remote copy, two PCs), C7 (a
  1-tick hit frame).
- `ENEMY_DLLS.md` §5.4: a custom DLC boss fight (Legion with its own HP).
- `FROM_SCRATCH_ENEMY_DESIGN.md` P1.6: Gloop's second load, Wrexxial run and memory reads (old owed 177/179, "not
  run"; 178 partial).
- `FAST_PLAY.md` item 5: fast Play restores the clear flags and leaves achievements untouched (the save part passed).
- `OBJECT_HEAP.md` §5: the release-tagged build; a stage with 201 boss-sized enemies at 48 MiB; the 201-slot,
  4095-handle and 2048-record limits in the game.
- `DLC_99_AND_HODPATCH.md` §10: `stage-list-99` on Wrexxial's build, 99 stages' preview memory, starting from list
  position 32+, Charlotte chosen through the menu in a script; static: opd per-record index, unused opd records,
  `module_check` values.
- `GIMMICK_PARAMS.md`: the setItem pickup flag and candleDlc flag 2 (static).
- `TIME_LIMIT.md` §5: Survival's 180 s and the +0x58 penalty (static); online parts are in `work/two_pc_1206/PLAN.md`.
- `SURVIVAL_STAGES.md`: solo Survival on the arena; open questions 7 (start slots, winner, per-chapter records).
- `ONLINE_SYNC_AND_DESYNC.md` §5: flags 3 reliable, mid-stage join / host quits (two PCs); static: death/gimmick
  fingerprint, exe boss registrars.
- `SHOT_MODULE_CONTRACT.md` open questions 1-3 and 5-7 (static: s5/s7/s9/s27 callers, flags, wall probes, owner
  death).
- `behaviour_api/MOD_SAVE_DATA_DESIGN.md` §8b.9 checks 1-5: hook log, which pages commit, new-save op 3 -> 0x12, an
  online guest, closing the window during a commit.
- `CHARACTER_HOST_DESIGN.md` H4: budgets with 4 local plus 2 online hosts.
- `ENEMY_SOUNDS_RUNTIME.md` §6: the 32-request ring, 64 jobs, 64-bank lists, 16 MiB heap, a bank loaded twice.
- `charhost/*_TEMPLATE_RE.md` owed checks not run by id (the hosts' core checks passed): Alucard A1-A4, A7, A8,
  A11-A13; Axe Armor AX7-AX12 except air jumps; Fuma GF1, GF7-GF11, GF13; Jonathan N1, N7-N11, N13; Julius J1,
  J7-J11 and the Magnes swing 40/41; Maria M1, M7-M11 and her beast summon; Richter RC1, RC7-RC11; Shanoa S1-S4, S5's
  `Up` glyph absorb, S6 hurt kind 13; Simon C6 hurt kind 5; Soma S2, S3 (S4 partial); Yoko Y1, Y7-Y12; Charlotte C4
  effects close-up.
- `docs/OVERNIGHT_TEST_REPORT.md` (2026-10-27): imported music heard by ear, titles per language in the game,
  play-time memory near the object limit. (The DLC boss clash on a console can't be tested here.)
- From the old CVHDmods plan: budgets with large scripts and 6 players, engine-wide caps, stack headroom, the hazard
  kill-byte lock, enemy AI online, call overlap (not re-checked).

### Other open lists (by area)

- Untested features: `docs/research/TEST_STATUS_INDEX.md`; owed game tests:
  `docs/start_here/enemy_maker_scripts/owed-game-tests.md`.
- Enemy Maker: `docs/start_here/ENEMY_MAKER_START_HERE.md` §5 "Open items, known issues, decisions".
- Level Editor: `docs/start_here/LEVEL_EDITOR_START_HERE.md` "Known limits (accepted)".
- Music packs: `docs/start_here/MUSIC_PACKS_START_HERE.md` §5 "Open items, known issues, decisions".
- HoD proxy and behaviour engine: `docs/start_here/HOD_PROXY_START_HERE.md` §5 "Open items and next steps" and §8.

## Fixed 2026-12-06: Gunner feedback (`docs/research/GUNNER_FEEDBACK_1206.md`, spec v0.53)

- **B-proxy-sound-cue-guard** A behaviour mod's `hod.sound` cue starts counted toward its 20 ms CPU time guard (the
  game's cue lookup in every bank and its play run on the handler's thread): two starts in one handler stopped it, and
  three stops in 10 s turned the mod off (an outside author's Lua character, 0.8.1). Fixed: the game's sound calls are
  excluded from the guard. Game check: `C-proxy-gunner-feedback`.
- **B-proxy-log-dropped-count** The engine's 16 KB of lines about a mod could fill and hide a later stop or "turned
  off" line, and nothing said how many lines the caps dropped. Fixed: those lines have a reserve of their own, and
  stage end logs "N log lines dropped". Game check: `C-proxy-gunner-feedback`.
- **B-proxy-set-state-hurt** `hod.set_state` during a hurt state (Simon's knock-back 28) was taken and bounced back
  by the game in the same frame, leaving the player floating in the knock-back. Fixed: refused (false) in the
  template's hurt states and death. Game check: `C-proxy-gunner-feedback`.
- **B-loader-may-not-work-wording** An overlay stacked on another mod's version of its file read "it may still not
  work", which worried players when the stack was fine. Fixed: the reason says the result was checked for structure
  only, which is usually enough, and to try without the other mod if it misbehaves.

## Fixed 2026-12-07: B-api-wall-dir

- **B-api-wall-dir** `hod.wall` spec vs code (found 2026-12-06, docs-vs-code check): the spec gives `wall` a `dir`
  argument, but the code's `wall(x, y)` takes none. `HODMOD_REFERENCE_FOR_AI.md` §10.3 documents the code. The
  decision is `T-api-wall-dir`.
  Fixed 2026-12-07: the spec (§5 terrain list) now says `hod.wall(x, y)` with no `dir`, as the code and the reference doc do.
- **B-charmods-yoko-kick-unpatched** Built-in mod yoko-dive-kick: on, but Yoko's ctrl vt+0x258 is unpatched (`li r3,0;
  blr`), so no dive kick (state 22 never seen). Found 2026-12-06 19:55-19:59 KST in the Game-sense run nav_gamecheck,
  NF1 (`work/hodsense_1206/nav_run2_out.txt`); the mod worked on 12-03 (runner 26 YK2/YK3, `C-charmods-yoko-jump-kick`).
  Cause found 2026-12-07 (reserve 100): Game-sense never ran the Mod Loader's hodmod.Session, which makes the mod's
  module writes; fixed in `tools/hodsense/hs_setup.py` (`_mod_session`, commit 37a38a5a). Live rerun PASS 2026-12-07 02:21 (nav_gamecheck NF1, reserve 100):
  `work/hodsense_1206/kits/nav_gamecheck.json` (log `mod session: ... applied`, vt+0x258 -> 8340B0F8, state 22 seen).
- **B-loader-list-import-folded** Mod Loader: Import of a 0.8.1 mod list saved with files that holds Custom time limit
  or Music zones failed with a 400 (`_add_from_list` passed the folded mods to `HODMODS.add`, which refuses them).
  Found 2026-12-07 by the Opus max review (F1).
  Fixed 2026-12-07 (reserve 109): `_folded_into` in `tools/modloader/modloader.py`, shared with `check_list`; test
  `tools/modloader/test_folded_mods.py` section 4.

## Fixed 2026-12-07: B-em-copy-sound-only-dropped

- **B-em-copy-sound-only-dropped** A base-game enemy copy whose only setting is its own sounds lost them:
  `bcx_read_settings` did not count `snd_n`, so it got the stock factory and its bank never loaded. Found 2026-12-07
  (live LIM run).
  Fixed 2026-12-07: `tools/hodproxy/bcxkeep.h`; test `tests/harness/build_bcxkeep.cmd`; live check
  C-em-copy-sound-only. A copy without an AI still plays nothing (only an AI script's `sound` plays a cue):
  T-em-sounds-without-ai-note.

## Fixed 2026-12-07: B-api-palette-of-skeleton

- **B-api-palette-of-skeleton** `palette_of` on the host Skeleton: the Skeleton host's palette is not read (FAIL,
  2026-12-01, Reserve 59; check row `C-api-palette-of-skeleton`; cause found 2026-12-07 (reserve 100): the FAIL runs predate fixes 9840a012 + 9bafa059 (dss.lua
  `hod.sprite` p_wpf0 + nathan.hodmod serves p_wpf0-2 files), so only the live recheck is owed: kit
  `work/live_checks_1206/palette/palette_live.json`).
  Live recheck passed 2026-12-07 (C-api-palette-of-skeleton).

## Fixed 2026-12-07

- **B-proxy-shot-level-zero-before-update** (2026-12-07, api_folded F1 run 07:23, FU1; C-proxy-api-batch-followups) A
  declared shot's `level` read 0 right after `hod.cast_skill` returned and in its `spawn` event, and the cast level (3)
  only from its first `shot_think`. Cause [code]: the skill factory 82487EF8 passes the level (r9) to the registry
  constructor 8248E1C8 as r10, which stores it at the wrapper's +0x9E; the module's +0x204 (what `s.level` read) is
  written only by the wrapper's per-frame push 82491D08 (bit 0x8, slot 92) at the shot's first update. Fix (built
  offline, not game-checked): `features.h` `behaviour_game_shot_field` SF_LEVEL takes the wrapper's +0x9E while the
  module's byte is 0 (`hod.spawn_shot` with level -1 reads it the same way); golden `shot_level_reads`. Dev build
  `work/fu1_level_1207/dxgi.dll`; rerun FU1 with it.
  Fixed 2026-12-07; the live recheck is C-proxy-api-batch-followups.

## Fixed 2026-12-07: B-em-oa-preset-no-clone

- **B-em-oa-preset-no-clone** (2026-12-06, em_folded run 23:13, C-em-2) The OA_ official-AI preset levels (`work/em_dlc_levels_1206/mk_dlc_levels.py`) place a plain copy of a DLC enemy with an `ai` and no clone module, and `customenemies.py` (~1138, plain-copy path) ignores `ai` without an error. The official module runs: the Medusa Head flies to x 0 / y 0 and its label sits top-left; the other four presets probably ran stock code too. Fix and checks: `MEDUSA_OA_FIX_DIFF.md` (session notes of reserve 61); task `T-em-oa-preset-clone`.
  Fixed in 98d1ea3a (the OA_ presets build real library clones; customenemies refuses a non-original ai on a plain
  copy). Live 2026-12-07 07:36-07:47: all five preset clones loaded and passed their reads (em_folded, em_folded_b).
- **B-sense-early-mods-not-applied** (2026-12-07, F6B) Game-sense `hs_setup` attaches the Mod Loader's hodmod Session only for mods whose plan has `modules` or `early_lib`, so mods with plain early code writes (sound-heap) are never applied: every Game-sense sound-heap run so far ran at the stock 16 MiB (F6B's silent 42 MiB track; the heap-size results of F6M/F6H160/F6H192 and other kits' sound-heap cases are void until rerun). Fix: keep `early` too, and read guest u32 0x8291E35C after the stage starts. FIXED 2026-12-07 (`hs_setup`: every act mod gets a Session, attached as the game starts; a launch whose early writes did not take effect is an ERROR). Offline tests; the live proof is the F6 rerun's `early mod sound-heap: in effect` line.

## Fixed 2026-12-07 (first fix, superseded by the third fix below): Brauner copy leaves his room

- **Brauner copy leaves his room, first report** (2026-12-07, BRC-B on boss_roomx4) A Brauner copy in another room starts his
  fight but moves back to his stock room's place (x 3208-3700, y 509-633) within 60 s, so the agent can't reach him.
  His `RoomTable` misses whatever sets his move or teleport x (values near 3285 and 3692); map it, or remake the
  derived field after his think as `brau_gate` does (`tools/hodproxy/hodproxy.cpp`).
  Cause: his moves use four arena-centre floats made once at boot (.bss 8291F514/518/51C/520), not in his room table,
  and his vt+0x24 / vt+0x6C ran outside the room scope. Fix (built offline, not game-checked): four rows in `kBrauW`,
  `brau_vt24` / `brau_vt6c` wrappers; dev build `work/brauner_room_1207/dxgi.dll` (md5 88d416fc). His falling children
  still land at the stock height (BOSS_STAGE_DEPENDENCIES.md §6.1).
  Fixed 2026-12-07; the live check (boot and BRC-B rerun) is owed under C-proxy-boss-room-consts.

## Fixed 2026-12-07 (third fix, game-checked): B-proxy-brauner-copy-leaves-room

- **B-proxy-brauner-copy-leaves-room** (2026-12-07, BRC-B on boss_roomx4; reopened after BRC-B on 88d416fc 11:18) A Brauner
  copy in another room still moves back to his stock room (x 3276-3692, y 552-606) with 7cde6536's Brauner centres.
  The proxy log shows his draw wrapper picking a room at (0, 0) before he is placed. Cause not found yet.
  Second fix built (home room per copy, diagnostics; dll df121701): how he first leaves is unproven; rerun BRC-B.
  BRC-B 11:43 on df121701: every think mapped (centre 1136.5), yet his state 2 flight still ends at x 3276.
  Third fix built (the two boot-made perch points of his flight added; dll 3957c7a8); BRC-B rerun owed.
  Fixed in 7cde6536 + 300b150f + 392842fa. Live BRC-B 11:59 (dll 3957c7a8): he stayed in his room (snapshots and
  think trace x 933-1344, y 666-753). The same run's stage clear failed only because the autoplay player died.

## Fixed 2026-12-07: B-em-legion-walls-no-box

- **B-em-legion-walls-no-box** Enemy Maker: a Legion clone (DLL_Region, "only my AI") never got its body box from `walls on` (passed a pen wall, never
fell). Seen live 2026-12-07 (C-em-1, `em_flip_walls.json` WLG). Cause: the box check asked cells through the exe probe,
whose origin is sprite part 0 or (0, 0) for a body with no parts, so every answer was "solid". Fix:
`tools/enemyai/hodai_engine.cpp` calls the exe cell query at position + offset (ENEMY_AI.md, box check). Two clean
reviews; in-game recheck is C-em-1.

## Fixed 2026-12-07: B-proxy-equip-consumable-no-count

- **B-proxy-equip-consumable-no-count** (2026-12-07, live C-api-grant-item G4; Opus read) `hod.equip(p, 14, item)` with
  a consumable left it unusable: the item button needs a carried count (`equipment+76`, copied by the setter `8245A400`
  from the save byte `save + 12984 + (char - 1)`), and only the equip menu's commit `823EBCC8` wrote that byte. Fix:
  `behaviour_equip` (`tools/hodproxy/features.h`) writes it before the setter for slot 14 (the copies owned; 0 on a
  remove). Harness `fields_golden` checks it; two clean Sonnet reviews. In-game recheck: the modify_item kit's G4
  (C-api-grant-item). The open side question became the watch item B-proxy-modify-item-give-slot14.

## Fixed 2026-12-07: B-proxy-motion-map-per-seat

- **B-proxy-motion-map-per-seat** (2026-12-07, player report; source read c23) `hod.motion_map` is kept per host seat, not per player: two players on the same host character (both Nathan) share one map (`HostChar::mmap`, `bh_character_api.h` api_motion_map / `bh_character.h` char_motion_map), so the last script call sets the whip poses for both. The restore record `charhost.h` `g_mmap[seat-12]` also flips between the two player objects every update (`r.entity != p` resets it), so original words can be lost.
  Fix: one map row per player object (`HostChar::pmap`, `bh_character_api.h` char_mmap_put / char_mmap_get) and one
  restore record per player object (`charhost.h` g_mmap[16], dropped at the object's set-up); a new player object
  starts with no map. Same audit: a remote copy's spawn no longer resets this machine's player's native_off and
  air_jumps switches, and remote copies read the load's values. Mute voice stays per seat: B-proxy-mute-voice-per-seat.
  Harness char and charhost cover two players on one seat; two clean Opus max reviews. In-game check:
  C-proxy-motion-map-per-player.

## Fixed 2026-12-07: B-proxy-mute-voice-per-seat

- **B-proxy-mute-voice-per-seat** (2026-12-07, found in the B-proxy-motion-map-per-seat audit, source read; not seen
  live) `hod.mute_native_voice(p, on)` is one switch per host seat (`HostChar::mute_voice`): the proxy swaps the
  voice-cue word of the seat's module clone (`charhost.h` charhost_before), which every player object of that
  character shares, so with two players on one host character (both Nathan) one player's mute silences the other
  too. A per-player mute needs a thunk on the voice-cue entry that asks which player is speaking; not the same
  one-line pattern as the motion map.
  Fix: one switch per player object (`HostChar::mute_guest`, `bh_character_api.h` char_mute_put) and a voice thunk
  on the clone's voice_cue word (`charhost.h` charhost_thunk_voice, while any player of the seat is muted): it finds
  the player by its ctrl and answers "no cue" only for a muted one, else the stock answer. A new player object starts
  unmuted. Harness charhost covers two players on one seat and the one-player case. In-game check:
  C-proxy-mute-voice-per-player.

## Fixed 2026-12-07: B-loader-list-code-folded

- **B-loader-list-code-folded** (2026-12-07, code reading in the F1 fix review, not reproduced; minor) A mod list from
  older tools that holds Custom time limit or Music zones has their hashes in its set code, so the code never matches
  after Import and the page keeps saying to import the list again, which shows nothing new (`static/loader.js`,
  `imApply`).
  Fix: the list check names those mods (`folded`) and the Import dialog and status line say the list is from older
  tools and its set code can't be reached (`test_foldedlist_page.py`).

## Fixed 2026-12-07: B-em-clone-shot-height

- **B-em-clone-shot-height** (2026-12-07, the user watching the OA Merman rerun; cause from code, not rechecked in game)
  An own-AI clone's `shoot` always starts at half the body box's height (`tools/enemyai/hodai_engine.cpp` ~1398-1407),
  not at the base enemy's shot point: the R. Fish Man clone (`DLL_FCfishman`) fires at (side 6, -11) where stock fires
  at (side 6, -24, mouth height; `docs/research/ai_copies/DLL_FCfishman.md`), so the fireball skims the floor; Hard's
  second shot too. Other copy presets whose stock shot is not at half height are likely off the same way.
  Fix (Reserve 151): HoD Script `shoot "NAME" ... from X, Y` (X px ahead, Y px down of the enemy's position, plain
  numbers within 512 px), carried as "@X,Y" on the shot key so the bytecode format is unchanged; both engines read it
  (`hodai_vm.h` `shot_from`: the DLC module engine and the proxy's base-game engine, the latter from its next build);
  the preview draws it. The copy presets with a documented stock point use it: Fish Man (6, -24), Bone Pillar (0, -20),
  Axe Armor (0, -23 or -5), Skeleton (0, -16), Giant Bat (0, 0), Kung Fugu (0, -8). Offline: vm_test `shotfrom`, a
  Fish Man clone module build. In-game check: C-em-clone-shot-height. Presets whose stock point is not written down
  yet: T-em-preset-shot-points.

## Fixed 2026-12-07: B-loader-chapter-package-order

- **B-loader-chapter-package-order** (2026-12-07, F3 elef_v11 MZ1/MZ2) The game keeps its stage list in package order and the stage-music lookup (`sub_82593438`) stops at the first higher chapter number, so a custom chapter installed in a later package than a higher chapter gets no stage music, no boss music and no music-zone switches (`playing` stays -1). `modloader.install` takes the first free package and neither it nor Game-sense keeps chapter order in line with package order. Fix idea: pick the chapter/package that keeps the order, or warn. The elef_v11 kit now installs at chapter 14; the AB2 boss kit has the same cause.
  Fix: `modloader.install` takes a package number that keeps the stage list in chapter order where it picks one itself
  (Game-sense and the Level Editor install through it), and Install warns where a chosen number costs a chapter its
  music (`order_breaks`, `test_chapter_order.py`). Play's copy keeps its numbers; the warning names it.

## Fixed 2026-12-08: B-sense-recorder-next-case

- **B-sense-recorder-next-case** (2026-12-08, live run brc_bcp_20261208-000058) A Game-sense case video failed with
  "hsrec exit 1:" (no stderr, header-only frames.csv) after 3 minutes when the case ended within about 50 ms of its
  recording's start (DP and DW, log-only checks right after D1, which recorded fine). Cause: hsrec deadlocked when
  stopped before ffmpeg had read a video frame: ffmpeg opens its inputs in order and waited on the still-open, empty
  video pipe before opening the audio pipe, while hsrec closed the video pipe only after the audio writer ended;
  hs_record killed it at 180 s. Not about back-to-back cases or the game window: reproduced offline with an instant stop.
  Fix (reserve 168): each pipe writer closes its own pipe when its stream ends, and a stop before the first frame still
  writes tick 0 (a 1-frame MP4, ok) (`tools/hodsense/recorder/hsrec.cpp`). Selftest `--selftest record` 3b: two instant
  stops in a row, each done in under a second. Next live check: any kit case that ends at once.

## Fixed 2026-12-08: B-em-clone-shot-cap-double

- **B-em-clone-shot-cap-double** (2026-12-07, live, kit em_clone_checks CCS) A DLC clone whose script shoots `"bone"`
  in a tight loop made 16 shot objects a second (6 in one poll), twice the cap of 8 and 3. Cause (reserve 161, live
  2026-12-07 23:20 + the recompiled dllshotFCbone): not the engine. Its VM cap held (8 requests a second) and each
  request was pushed and drained once, but the bone shot reads ShotReq+32 (its SetArg, s88 -> module +0x284) as its
  mode: 0 = a bone spawner (+792 = 1) that sends its own request (8, 24, arg 1) through vt+1204 after ~0.12 s and then
  ends; 1 = the thrown bone, which falls as it flies. The Skeleton's own throw passes 1, and both engines sent 0, so
  every bone was two objects (once-a-second case EMCS1: 2 a second, both of module 83A81DD0, the second ~44 px
  ahead). Fix: `hodai_vm.h` shot_arg (the bone's 1, every other shot 0), used by the DLC engine and the base-clone
  engine (`hodai_exe.h`; in the proxy from its next build); `enemyai.SHOT_ARG` mirrors it. Rechecked live 2026-12-08
  00:45: EMCS 64 shots in 8 s, at most 3 a frame and 8 a second (C-em-3 PASS); EMCS1 8 in 8 s, one module.
  Left: the behaviour API's own request (B-api-shot-bone-spawner).

## Closed 2026-12-08: B-proxy-dra-ctl-think-hooks (not needed)

- **B-proxy-dra-ctl-think-hooks** (2026-12-08, static image + review) Dracula's copy controller (x1dr00) never thinks, so
  `bcx_think_in`'s hooks never run for it: its own sounds' bank (`bcx_snd_think`) and the +467 defeat set. Closed by
  reserve 176 as not needed, since a Dracula copy can have neither: x1dr00 is data only (`kDataOnly`), so `bcx_read_poke`
  takes only `poke EC 00` for it (a mini-boss; +467 needs `EC 01`, and the stock update 8225DAE8 already ends the stage
  on DRA3's death), and the tools give no boss copy own sounds (`customenemies.py` ~1054, `BASE_GAME_BOSSES` holds
  x1dr00). Found live: a BRC-D run with a sound on the Dracula copy stopped at install (11:07, CustomEnemyError
  "... (not bosses) can have sounds of their own"; no game ran). A move into `dra_ctl_vt14` was built and reviewed
  clean (bh_boot PASS, dev dll 4ce738e6) but dropped as dead code; `bcx_think_in` carries a comment instead.

## Fixed 2026-12-08: B-proxy-test-dra3walk-stale

- **B-proxy-test-dra3walk-stale** (found 2026-12-08 by coordinator 25 after 750e8613; fixed the same day by reserve
  180) `tools/hodproxy/tests/harness/test_dra3walk.cpp` `t_source` failed 2 checks: it looked in `hodproxy.cpp` for
  the old 5-field `kDraForms` row of DRA3 (`..., &g_rt_dra3, true}`) and the old install skip
  (`if (!kDraForms[f].t->n && !kDraForms[f].walk)`). 750e8613 added the `pick` field (`..., true, false}`) and moved the
  skip into `drapk::form_hooked(n, walk, pick)` (`n > 0 || walk || pick`), which still hooks DRA3 for its walk. The
  code was right (live BRC-D PASS 3 at 10:40 on its dll); the test was stale. Fix: the two checks read the new row
  and the `form_hooked` skip. Offline: `test_dra3walk` PASS.

## Fixed 2026-12-08: B-proxy-dra2-pick-unhooked, B-api-shot-bone-spawner

- **B-proxy-dra2-pick-unhooked** (found 2026-12-08 by reserve 169, live BRC-D 00:37 + source): the Dracula copy's 2nd-form
  pick redo (`drapick.h` / `dra2_pick`, e4c138e3) never runs in game. The bcx install loop (`hodproxy.cpp` ~4971) skips a
  form whose room table is empty and `walk` is false, and `kDraForms[0]` (x1dr01) is exactly that, so it logs "Dracula's
  2nd form: its room words are exe-wide literals: its copies keep the stock room values", gives it no copied vtable and
  never installs `dra2_vt6c`. In the 00:37 run the 2nd form ran about 50 s with no "2nd form at x ... picks" line.
  `test_drapick` passes because it calls the functions directly. Fix: let form 0 through (for example a flag like
  `walk` for "redo after the call"), then update the D1 expect in `work/bcp_1207/make_kit.py` that requires the "keep the
  stock room values" line (C-proxy-boss-copy-picks).
  Fix (proxy dra2-pick session, three causes, each found live): (1) the install skipped the 2nd form: `DraForm` got
  a `pick` flag and the install asks `drapk::form_hooked(words, walk, pick)`; (2) the forms were adopted from the
  copy controller's think, which never runs (its vt+0x10 is its own start, not the base activation that sets
  +0x116, and the think dispatcher 822417E0 returns while +0x116 is 0): they are adopted after its update vt+0x14
  (8225DAE8, `dra_ctl_vt14`); (3) the form handles were looked up with 82232BA0, another registry, so none was
  found: `dra_handle_obj` resolves them as 8225DAE8 does inline (table *(*(0x8291D9F0) + 0xAC), entry
  (h & 0xFFFF) * 16). `test_drapick` t_install reads the install data from the source. Live 2026-12-08 10:40
  (brc_bcp BRC-D, dev dll 68ef1a05, bh_boot PASS): both forms adopted, the 2nd form picked from its room
  (C-proxy-boss-copy-picks PASS), the 3rd form walked to its room's centre (C-proxy-dra3-walk PASS). The other
  hooks that rode the controller's think are still dead: B-proxy-dra-ctl-think-hooks.

- **B-api-shot-bone-spawner** (2026-12-08, code reading in the B-em-clone-shot-cap-double fix review; not seen live)
  The behaviour API's enemy shot request (`tools/hodproxy/features.h` near 2025, `behaviour_game_enemy_shot`) never
  sets ShotReq+32, so a Lua `shoot` of the bone (8, 24) probably makes a bone spawner and two bones, as the AI engines
  did (KNOWN_BUGS_HISTORY.md "B-em-clone-shot-cap-double"; `hodai_vm.h` shot_arg holds the argument table).
  Fix: `behaviour_game_enemy_shot` writes request +0x20 = `hodai::shot_arg(category, id)` (the bone's 1), the rule
  the AI engines got in 3b4d1fa2. Code only: no Lua bone shot was run live (the engines' same fix was, C-em-3).

## Closed 2026-12-08: tool limits batch (play copy, start wait, mlscv symbols, music preview and convert lock)

- **B-editor-play-copy-unchecked** Fixed: the Mod Loader's Start reads the needs of the editor's own installs from their built project (`_chapter_info`). Play's copy missing a game mod or object memory only adds a note (it is rebuilt by the next Play, so it never stops a Start); any other editor install is refused like a chapter. `test_play_start.py`.
- **B-music-convert-lock** Fixed: converting into a new pack no longer holds the draft lock, so other saves don't wait (`test_music_leftovers.py`). One convert job at a time across tabs stays, by design: the tab has one progress bar and the page says a conversion is running.
- **B-loader-start-wait** Closed, by design: a Start waits at most 180 minutes for a build (`START_WAIT_MAX`) so a game never opens much later than it was asked for; the longest first build known (ten CotM modules) fits well inside, and the page's Cancel ends a wait at any time.
- **B-loader-mlscv-symbols** Closed, accepted: `mlscv` cells are 43x38, so glyphs moved one cell by the font-glyphs recipe are DXT1-compressed again on a shifted 4x4 grid and lose a little smoothing; the format keeps records in code order, so they must move. Only Dana's familiars port uses the recipe and it is not shipped (2026-12-02). A better block encoder (tried 2026-12-08) about halves the loss (pixels off by more than 16: 82 -> 36) but changes the `font.arc` bytes that mod pins and was tested with; take it up if a shipped mod uses the recipe.
- **B-music-preview-needs-ffmpeg** Closed, accepted: XMA can only be decoded by ffmpeg here; the Music tab offers Get ffmpeg, saves gain and loops without a preview, and builds the missing previews when ffmpeg arrives (`musicpack.build_missing_previews`).

## Fixed 2026-12-08: B-online-midstage-abilities

- **B-online-midstage-abilities** (0.7.3 release review; accepted limit until 2026-12-08) Online: abilities granted
  mid-stage show on other players' screens only at the game's next send (visual only).
  Cause (static image): the game's own sender `8245F528(player)` builds message type 2 (the 15 equipment words, then
  50 bytes of the status object's ability part, status vt+0x150, with the 44 ability values as signed bytes, grants
  included) and sends it to every remote player, but the game calls it only at the start countdown (`8247BE48`) and
  when the menu book closes (`82417208`). Nothing mid-stage sends it, so a grant (`hod.modifier` `ability.*`),
  `hod.modify_item` or `hod.equip` in a stage reached the others at the next stage.
  Fix (`features.h` `behaviour_net_resend_mark` / `_flush`): those three paths mark this machine's player, and the
  player's update sends `8245F528` once, only in a net game (`8243F6D0`), at most once a second per player and not in
  a stage's first 2 s (the last change kept for a later frame), dropping a mark from another stage. The receiver queues it and applies it in the stage task
  (`82479998` -> `8245F690`: the equip setter per slot, an unchanged item a no-op, then the block and `8245B008`), as
  at the countdown. Side effect, read in `8245B008`: each receipt scales the copy's regen fields +0..+12 again (x0.2,
  x0.33), as the countdown's send already does once; a copy's HP and MP come from its owner's snapshots.
  Offline: `test_bh_fields_golden` 313 ok (`net_resend`: two local players, the stage-start hold, both markers). Live check owed: C-online-midstage-resend.

## Fixed 2026-12-08: B-editor-floating-quarter
- **B-editor-floating-quarter** (accepted limit since 2026-11-22, fixed 2026-12-08 on the user's request) Level Editor: a floating top quarter read solid underneath to cell-read callers. Cause: the proxy's cell read (`collshapes.h` `cell()`) answered 0x03 in all 16 rows of a top quarter's columns, because the player's walk check (82455AD0, cell read returning to 82455F74) samples rows from the body's top (r27) 16 px apart and walked through a quarter answering only in rows 0-7; so the 8 px under it read solid to enemies, items, shots and the water test. Fix: the open rows under a T column's body (`Shape::below`) read the empty code to every caller; only the walk check gets the fill, and only while its body's top is at or above the quarter's last body row (so a head under the quarter walks on). Offline: `test_collshapes.py` 89 PASS; live check owed as C-editor-floating-quarter.

## Fixed 2026-12-08: B-em-oa-skl-bone-gravity
- **B-em-oa-skl-bone-gravity** (2026-12-08, live `em_oa_numbers` 10:04 OA_BONE + retail `DLL_FCskl` 0x885122A0 read)
  The Official-AI Skeleton preset lobbed its bones twice as high and far as the original (132..194 px up; original
  64..96): the retail code sets vy = -sqrt(1280 h) with a flight time of 2 vy / 640, so the bone's gravity is 640, not
  the 1280 the script used. Fix 081aa62d (`up = sqrt(2 * 640 * h)`, `fw = d * 640 / (2 * up)`, md and sources
  corrected). Live PASS: `em_oa_numbers` 11:09 OA_BONE (Reserve 175).

## Fixed 2026-12-08: B-proxy-puppet-master-not-secret
- **B-proxy-puppet-master-not-secret** (limit since 2026-12-03 MB-8b/MB-8c, fixed in code 2026-12-08 by Reserve 185)
  A stock Puppet Master could not be a fully secret boss: his entrance close-up played ~7-14 s after the stage start
  wherever he stood, even with the boss slot +652 kept 0. Cause (static read of the recomp, notes
  `RE_185_PUPPET_INTRO.md` in the coordinator-25 side notes): he wakes himself in his vt+28 `822AE278` (`+279 = 1`
  once the camera zoom is 1.0, no player or room test), then state 0 -> 4 `822AFF70`, which moves and scales him into
  whatever the camera shows. No HUD or boss-slot call is involved. Fix (`bossrules.h` "secret", generic, custom
  chapters with rows only): a need row without a tag whose object has the boss byte +236 (not the stand-in) keeps the
  shared base frozen byte +544 set from its spawn and on every stage update until a player first stands in its map
  area, then +544 = 0 once. While +544 is set the base think `822417E0` skips the state call and the base update
  `82241300` skips its step, so he plays his entrance when a player reaches him. It defers the entrance; removing it
  would need his own state fields (class-specific). Offline: `test_bossrules.py` 107/107 (12 new harness cases).
  Live check owed: C-proxy-secret-boss-wake.

## Limit 2026-12-08: B-boss-selfvanish-handle-alive
- **B-boss-selfvanish-handle-alive** (limit; live 2026-12-07 AB-4, T-sense-ab4-bat-no-damage; studied 2026-12-08 by
  Reserve 185, notes `RE_185_SELFVANISH.md` in the coordinator-25 side notes) A "Stage boss" whose own AI vanishes when
  it leaves its home room (DLL_FCbat and its clones: fly -> vanish state 3 once own room +545 != home room +543; then
  hidden, speed 0, done +17617, never thinks again) keeps a live handle with its HP, so the P3 stale-handle guard
  (`bossrules.h` row_beaten) never fires and the stage clear stalls for the run.
  Why it stays a limit (no proxy fix within the rules):
  - Nothing the vanish sets is unique to a gone enemy. vt+544 only stores obj+476 (0x40000008: hittable, no touch
    damage); vt+668(1) only asks the exe (`82254F80` -> `82257160`) to clear its ailments once. Neither removes,
    kills or deactivates the object, and the exe keeps updating it.
  - Live enemies use the same states: vt+668(1) in the Fish Man (entering water) and the Medusa Head (respawn);
    vt+544(0x40000008) in Altair, the Fish Man, the Medusa Head and the rising Zombie; hidden, no hurt box and not
    moving with no time limit in the buried Zombie and the hidden Ghost. A generic "gone" check would beat live bosses.
  - The only marker is the module's own done byte (+17617 in FCbat), per module: a class table breaks "nothing
    mod-specific in the proxy".
  - Stopping the vanish (keeping +543 = +545) would trap DLL_FCdeath in its first state (it walks out of its home
    room to find its edges) and change the home-room rules of Altair, the Panther, the Zombie, the Giant Bat, Medusa
    and Ketsugan.
  - A timed "hidden, no box, unmoved for ~20 s with a player in its room" rule misses the real case (the bat vanishes
    in a room nobody is in) and would need a per-row opt-in and a game check: not worth it.
  What players get: the editor's "Stage boss" checkbox warns for a DLL_FCbat-based enemy in a level with more than one
  room (f1867854), and `ANY_ENEMY_BOSS.md` §5 P3 names the limit. Pick another boss.

## Closed 2026-12-08: not bugs (B-em-own-module-needs-proxy, B-em-own-ai-anim-flash, B-em-old-proxy-renamed-copy)

Reserve 181; the user, 2026-12-08: "None of these are bugs." Each is the tools working as designed (mods run through
the HoD proxy; a script beside an enemy's own AI shares the animations with it; the tools always put the current
proxy in place). Why each one is not a bug: **[code + game]**

- **B-em-own-module-needs-proxy** (2026-12-07, live F4P): a level with an enemy that has its own module crashes at
  stage load ("call to an unregistered function") when the game runs without the HoD proxy.
  - **Why it can't be fixed:** an own module is the game's guest XEX plus host code built per recomp. Only the proxy registers that code with the runtime (`ENEMY_DLLS.md` §6). A game without the proxy can't run the module's code.
  - **What the tools already do:** every Install, Play and Mod Loader Start runs `gamepaths.keep_listed`, which puts the current proxy next to the exe (`enemyproxy.sync`). Starting the exe by hand loads it too. Loader Start refuses to start without it, and so does Editor Play when the level it plays has cloned or own enemies. Install shows the sync error as a warning, for example when `tools/bin/hodproxy/dxgi.dll` is missing, when a foreign dxgi.dll and a dxgi.chain.dll are both present, while the game is running, or when the game folder can't be written; the next Install, Play or Start tries again.
  - **When the crash can still happen:** only when the player removes dxgi.dll, or starts another copy of the game that holds the listed packages but no proxy.
  - **Not done, and why:** a package layout the game can't see without the proxy (the module stored under a name the game never loads, with the proxy redirecting to it) would need a live check first: what the game does when a placed enemy's DLL can't be opened is unread. It is not worth it for a case that needs the player to remove the proxy.
- **B-em-own-ai-anim-flash** (old owed items 155-157, 2026-11-22): beside its own AI (mode 1), a script's `anim` shows
  briefly in some of the enemy's own states.
  - **This is by design:** both AIs run every frame. A script `anim` shows until the enemy's own AI sets its next animation, and that is what the script asked for. It is ignored only while the enemy's own AI waits on one of its animations, so that AI never gets stuck; the Enemy Maker warns about this (`enemyai.BASEGAME_OWN_CYCLE_WARNING`).
  - **The player-facing docs say so:** `AI_SCRIPT_REFERENCE.md`, `anim`.
  - **To control animations fully,** use "only my AI", where the enemy's own AI doesn't run (`BASEGAME_OWN_CYCLE_REPLACE`). This is not the cause of the glide.
- **B-em-old-proxy-renamed-copy**: an old proxy plus a renamed copy, with no stock enemy of its class in the stage,
  gives an invisible copy (game-test-results "Old proxy with a renamed package"). With a stock enemy present, the copy falls back to the stock look.
  - **Why it can't be fixed:** the bug is in the old proxy build, which refuses the newer `opd` line, and an old binary can't be changed.
  - **Why it can't happen with the current tools:** every Install, Play, keep_listed and Loader Start puts the current proxy back. `enemyproxy.sync` replaces a dxgi.dll that is ours but differs from `tools/bin/hodproxy/dxgi.dll` (sha check, the "proxy" step). Only a dxgi.dll swapped by hand after the last sync shows it, and the next start undoes that.

## Closed 2026-12-08: proxy bugs batch (Reserve 182)

- **B-proxy-feature-id-sharing** Fixed: a hub hook can name a part of its feature (`hub.h` `Spec::part`). A part's hook
  the hub can't install (not a function of the exe, a prologue its decoder doesn't move) turns off only that part's
  hooks, logged as "features: warning: <id>: part <p> off (why) ..." (the Mod Loader shows it as a warning); a plain
  hook still turns its whole feature off. The enemy-switch group hooks 8238F070 / 8238F0A8 are part `switch-groups`
  of `boss-rules` (off: the game's own switches, the nearest enemy) and the warp mirror message hook 823AF7D0 is part
  `switched` of `gimmick-tags` (off: switched mirrors start on, as normal mirrors, since nothing could switch them on).
  Feature ids and the Mod Loader are unchanged. Offline: `test_bh_hubparts.exe` 15 pass (in `run_all.ps1`).
- **B-editor-quarter-head-clearance** Fixed: the wall probe's rows 4 / 8 px above a point no longer count above the
  body's top for the player's push-out scans (82456280 / 82456668, the four `bl` sites): the probe reads the scan's
  object (r26 / r27) and y (f31) and skips rows above Ytop - 1, Ytop = floor(y + object +0x984 + 1.0), as the scan
  computes it (disassembly 2026-12-08). Every other caller keeps every row. Offline: `test_collshapes.py` (6 new cases
  per top-quarter code); live check owed as C-editor-quarter-head-clearance.
- **B-proxy-modify-item-give-slot14** Closed, game behaviour: the give 82459050 (disassembled 2026-12-08: score, gold,
  the inventory map 82459868, the save byte 82224B48) and the refresh 8245ABE8 never write equipment +76 or the save's
  slot-14 count byte. The game's own chest pickup (82460F40) is the same two calls, so a `hod.modify_item` give onto
  an equipped consumable leaves the item button's count exactly as a chest pickup does (`features.h` comment).
- **B-proxy-collision-lock** Closed, mitigated: the Shield Rod deadlock fixed (33dcef45 bounded waits, 27107d27 port
  removed) and the static re-check (2a37a230, `work/collision_lock_1206/FINDINGS.md`) found no other cycle. A stuck
  holder now slows the game instead of hanging it and logs "the collision lock was held 20 ms" with its thread id: a
  player log with that line reopens this.
- **B-proxy-four-locks** Closed, mitigated: the art, voice language, roster and Martial Arts cost locks wait bounded
  (`srwwait.h`: 20 ms, roster 50 ms; `test_bh_waits`) and a timeout skips safely. The roster's three unbounded sites
  (table build, save request, save write) hold no game section and make no game call under the lock (FINDINGS §3),
  so no cycle runs through them. A "<lock>: the lock was held 20 ms by another thread" line in a player log reopens it.

## Fixed 2026-12-08: B-proxy-attack-speed-state53 (Reserve 190)

- **B-proxy-attack-speed-state53** (found 2026-12-08, live `mi_skeleton` MI-ASC3, Reserve 187) `hod.modifier`
  attack_speed did not scale time in state (hook A3) in Simon's state 53 (his co-op skeleton form): slope 1.00 at
  k = 2, ctrl+608 stays 6 there, and `behaviour_attacking` (`features.h`) only tested ctrl+608 <= 5 or ctrl+597.
  Fixed: `behaviour_attacking` also counts the state when it is the player's template's X / Y action state
  (`charhost::action_state`: native_off `action_53`'s redirect source, 53 in all twelve templates), found as the
  movement modifiers find the template (`behaviour_tmpl_quiet`: a base module by fingerprint, a host seat's clone once
  charhost checked it); a module no template matches stays as before. A1 (body rate) uses the same test. States 22-25
  were left out on purpose: attacks started by the attack request already set ctrl+608 / +597, and 24 is a crouch
  state in the templates (a state list there would speed up crouching).
  `test_charhost` `test_attacking_state53` (base Simon, the seat-13 clone, no template). Game check owed:
  `mi_skeleton` MI-ASC3 rerun (C-proxy-attack-speed-re).
- **B-proxy-sl99-empty-records** (found 2026-12-08, live C-loader-stage-list-99 run 4) The score panel of never-played
  chapters above 32 showed 600000 / 0:00.00 (38-59) or 0 / 0:00.00 (68-98) instead of "no record". Cause
  (CHAPTERS99_REVIEW_1208 F1): `chapters.h`'s panel hook read the tab lists at +892/+896, but stage-list-99 moves them
  by 1608 bytes, so it found no row of 33-99 and the game read the save's aliased slots. Fixed: `selectgrow::g_grow`
  (set by `stagelist::boot` only after its writes went in) is added to the hook's offsets; `test_chapters.cpp` grown
  layout case. Game check owed: the sl99 kit rerun (C-loader-stage-list-99).
- **B-em-halfh-silent-walk-after-leap** (found 2026-12-08, Reserve 211 reading the Dead Warrior copy for
  T-em-ai-tick-sounds, offline) After a leap the Dead Warrior copy (`basegame_halfh.json`) walks on with its leap
  animation 0, as the original does (its landing 0x82323AA4..0x82323B18 plays no animation), but the copy's foot steps
  keyed only on animation 1's frames 6 / 8, so that walk was silent while the original's tick-timed steps go on. Fixed:
  the step block also steps on animation 0's frames 1 / 3 (4 and 2 ticks in: ticks 10 / 20); no `anim 1` added (the
  original doesn't play it). `work/tick_sounds_1208/test_tick_sounds.py` after-leap case (fails on the old preset). In
  the preview the walk after a leap lasts a frame or two (the leap ends past its 70 px range, so it skids). Game check
  owed: C-em-tick-sounds (by ear).
- **B-proxy-sl99-row-titles** (found 2026-12-08, live C-loader-stage-list-99 run 4) Select a Chapter's right page and
  the single player panel showed another chapter's title (or none) for chapters installed in packages 64-99. Cause
  (CHAPTERS99_REVIEW_1208 F4): a text id's bank is 6 bits, so package n of 64-99 names package n-64's text. Fixed in the
  Mod Loader, data only: `hodlib/titlepack.py` keeps one package of its own, `HoDTitles_NN` (NN below 64, the last free
  low number is kept for it), whose text holds the titles and music names of packages 64-99; their stage and bgm
  definitions' ids point there, originals kept in each package's `hodtitles.json`; synced at Start and after every
  install change. `test_titlepack.py`. Game check owed: the sl99 kit rerun (C-loader-stage-list-99, eyes on rows of
  packages 64-99); open fact: the game serves another package's stage ids from a text-only package's bank.

## Fixed 2026-12-09: B-em-ai-show-hidden-parts (Reserve 241)

- **B-em-ai-show-hidden-parts** (2026-12-09, code read for T-em-multipart-parts-states, Reserve 241; not seen live)
  A DLC "Only my AI" script's `show` with no `hide` before it (or after a hide that found nothing shown) shows every
  body part (`hodai_engine.cpp` case 37, `want = ~0u`; body parts = the parts the base's turn flips, enemyclone.TURN).
  On four bases some of those parts are not body pictures: R. Red Skeleton's part 1 is its death animation (shown only
  in its state 4), and the Decapiclops / Oxocutioner / Chimyriad parts 1-2 are the trio partners' heads (shown only
  after a partner dies). Such a `show` would draw the death pose or two floating heads on a live copy. None of the four
  written-down scripts uses show / hide. Fix idea: a per-base "shown at the start" body mask (part 0 for these four) for
  the no-hide `show`, as the anim-part table does. Engine (tools/enemyai), after 245 releases it.
  **Fixed (engine, Reserve 241):** `look_parts` = body parts minus `enemyclone.EFFECT_PARTS` (`HODAI_EFFECT_PARTS`) for the
  no-hide `show`, a start-hidden copy's first `opacity` and an own state's end. Live check C-em-ai-show-hidden-parts (kit
  `em_ai_show_parts`) owed.

- **B-em-ai-anim-frame-key-vs-clock** (2026-12-09, GTC 3 batch 1 FP_AXE, Reserve 238) The Axe Knight preset
  (`basegame_axe_am.json`, 007109f9) timed its stomps by `anim_frame` 0-16 / 33-48. Its own code (0x822F3680..
  0x822F36B4) compares the walk sprite's animation clock (inner +0x14, 1/60 s ticks, 0..67 a cycle), not its key
  frame number (`sub_823D4098`, what `anim_frame` returns). Its walk animation's frames are only 0-3, so speed was 0
  on every frame and the copy never moved (live: x 1150 for 12 s; SimHost with its real keys: 1 px). **Fixed:** walk
  and approach time the stomps by their own cycle clock again (`floor(ct * 60)`, reset at each cycle end). SimHost
  with its real keys: 79.5 px in 12 s, still 49% of the time. Rerun owed (C-em-ai-shared-boot, FP_AXE). The
  `anim_frame` comment in enemyai.py SENSOR_IDS now says it is the key frame, not the clock (2026-12-09, Reserve 244).
  **Four more presets from 007109f9, read in their code (2026-12-09, Reserve 245):** the Harpy, the Minotaur and the
  Moldy Corpse had the same bug; the Disc Armor did not. **Harpy** (0x822D48B0..0x822D48CC): wing beat on clock ticks
  19-21 (its anim 0 keys are 0-4, so it never flapped: SimHost sank y 916 -> 2063 in 12 s). **Minotaur**
  (0x82338024..0x82338068): speed 10 + a surge (+0xF3F0) that grows 120 px/s each second and goes back to 0 on clock
  ticks 5-20 and 44-60 (the preset and minoHD.md had it the other way round, on key frames 5-20; anim 0's keys are
  0-3, 72, 75: it walked a steady 10 px/s). **Moldy Corpse** (0x8232F1BC..0x8232F210): +3 px/s a frame on clock ticks
  <= 18, 35-50, > 64, back to 10 on the others (anim 6's keys are 27-30: a steady 10 px/s). **Fixed:** the three time
  by their own cycle clock (as the Axe Knight). SimHost with their real keys: Harpy flaps and holds its height, the
  Minotaur 31 -> 64 px in 3 s, the Moldy Corpse 76 -> 229 px in 12 s. **Disc Armor ruled out:** its walk calls
  `sub_823D4098(inner, 1)` (0x822DB40C, the key frame) and its walk anim 1 shows frames 6-15, so 7, 8, 11-13 are
  real. Also clock-timed but left as they are: the Harpy kick's push (clock > 25, 0x822D4230; the preset uses a
  wait) and the Moldy Corpse's gas (clock > 10, its own code). No game check: all three presets use an `attack own`
  that works only beside their own AI ("extend"), where the class's own think moves them, so the fix shows in the
  Enemy Maker's preview (and in any "Only my AI" script copied from them); nothing in the game to rerun.
  **Closed 2026-12-09 (coordinator 28):** FP_AXE PASS in GTC 4 batches 17-21 (b21b5471); the Harpy kick sound now waits for clock 25 (171fca13, preview only).
- **B-em-oa-dracula-leaves-room** (2026-12-08, live `em_oa_numbers` 10:04 OA_DRAC, video at 26-31 s) The Official-AI
  Count Dracula preset (`dlc_DLL_FcDracula.json`) dashes out of his room: `dash_run` runs 400 px/s until a wall or 3 s,
  while the original stops at the room's edges. In the test level (no wall at the boss room's edge) he ran from x 1150
  to the level's left wall (x 27) and stayed there. Fix: keep the dash and the teleport glide inside his room, rerun
  OA_DRAC (C-em-2).
  **Fixed in 081aa62d, OA_DRAC rerun (C-em-2, kit `em_oa_numbers`) owed:** his backdash goes to his room's edge column
  and his glide stops 16 px inside the room's edges.
  **GTC 4 batch 9 (2026-12-09) still left the room** (x 32..2768): his own states 2 / 3 ran, and their room is his
  own state 0's measure (0x8BF12B08), the nearest walls (+17740 / +17744), not the room cells; that level had no wall
  between rooms 1 and 3. Room bytes and engine reader checked: they split at column 60 on every row. **Engine fix
  (Reserve 245):** after his state 0 the engine cuts +17740 / +17744 to his room's cells along his row (as room_left /
  room_right) and remakes N +17748; a walled room is unchanged. The kit level is also walled now (78d41f68). Rerun owed.
  **Closed 2026-12-09 (coordinator 28):** 171fca13 cuts his room to its cells after his state 0; OA_DRAC and OA_DRAC_NW (no wall between rooms) PASS in GTC 4 batches 17-21 (b21b5471).

- **B-em-ai-ryukotsu-form3-anim** (2026-12-09, GTC 4 batch 29: HP 1 -> 1 over 50+ form-3 swings on his hurt record; code
  read `ai_copies/DLL_Ryukotsu_OWN_STATE.md` F-inv) An "Only my AI" Ryukotsuki copy takes no damage in form 3. Not an HP
  floor or gate: his per-frame method 0x8BF12610 (vt+20, native in "Only my AI") sets +66 while part 0 plays animation
  5..8, the exe pulls it into the stand-in's +545, and the hit function 82246DF0 then does no damage. The game's form 3
  leaves 5..8 only in its slam (9, 10) and fan / rain hold (4); the copy's form 3 (preset script) never changed
  animation and stayed on 5. **Fix built 2026-12-09** (preset only, offline): the form-3 states play his animations.
  Open until the kit em_ai_own_state_ryukotsu shows form-3 damage ("he can die", C-em-ai-own-state-ryukotsu).
  **Closed 2026-12-09 (coordinator 28):** RYU_OWN PASS in GTC 4 batch 30 (32948064) on ba18483a: HP 10 -> 1 -> -8 (state 12), killed in form 3 by a ledge swing.
- **B-em-ai-ryukotsu-hp-gate** (2026-12-09, code read for T-em-ai-own-state-rest, `ai_copies/DLL_Ryukotsu_OWN_STATE.md`
  F-hp; suspected, not seen live) Ryukotsuki's method 0x8BF12FE0 (probably his damage hook, which runs natively in
  "Only my AI" too) holds his HP at 80 % and clears the dying flag while his state +17600 <= 3. His think never runs in
  "Only my AI", so the state stays 0: his copies may be unkillable below 80 %. Check live (C-em-ai-ryukotsu-hp-gate);
  the likely fix is writing -1.0 to his HP gates +17688 / +17692 at the replace start (T-em-ai-own-state-ryukotsu).
  **Fix built 2026-12-09** (T-em-ai-own-state-ryukotsu, offline only): the engine's kind 4 replace start writes -3e38
  to both gates (only Init, his think's header and the two clamps 0x8BF12FE0 / 0x8BF11ED0 read them; the clamp is
  "HP < gate", so none holds). Open until C-em-ai-ryukotsu-hp-gate passes (kit em_ai_own_state_ryukotsu also reads it).
  **Closed 2026-12-09 (coordinator 28):** RYU_OWN PASS in GTC 4 batch 30 (32948064) on ba18483a: HP 10 -> 1 -> -8 (state 12), killed in form 3 by a ledge swing.

## Closed 2026-12-09: game checks passed (coordinator 28)

- **B-em-oa-gaibon-still** (2026-12-09, GTC 4 batches 9 and 11, em_oa_numbers OA_FLY, C-em-2; suspected kit, not a freeze) The Gaibon preset copy hung still for the whole 20 s read (x 1249.3, y 624.6, speed 0) after the fight play. Read: the preset, like the original (ai_copies/DLL_PSgaibon.md), wakes and chases only while the player is in his sight (same room, |dx| <= 100, |dy| <= 200; the chase ends on its first frame out of it; a burst also needs him within 200 px), and each burst drifts him 15 px away from the player; the burst frame shows the player ~190 px to his left, so a still Gaibon is his own idle. The kit now walks the player under him before the fight and reads the player's position, his rooms and part-0 animation: a FAIL of "kit placement" confirms this; a FAIL of "no freeze" with the player in sight is a real engine/preset freeze. Close when OA_FLY passes.
  **Closed 2026-12-09 (coordinator 28):** OA_FLY PASS 2026-12-09 09:04-09:15 KST (GTC 4 batch 22, em_oa_numbers; after the kit fix f9cf8037, 05:37).
- **B-em-exe-sniper-no-target** (2026-12-09, GTC 4 batch 8 ERM_B_SNIPER and the walk kit's ERM B; cause from the image,
  Reserve 245) An Amalaric Sniper copy with "Only my AI" stayed unseen with attack 0 while a player stood in its room.
  Its set-target vt+0x48 (0x822EE1D0), which the nearest-player pass sub_8224BB40 calls for every enemy each frame,
  stores the player handle +0x2C only while its state +0xF3A4 is 1 or 4. The proxy's mode-2 start write (kStartWrite)
  put it in state 5 at once (its touch box needs >= 4), so it never got a handle: sub_822438F0 kept its target
  +96/+100 at (0, 0), hodai_exe.h's player_in_room() stayed false and the start hold never let go (every target sense
  read "none" too). **Fixed 2026-12-09 (proxy, offline-built):** kStartWrite's new `wait` state: amala stays in 1
  until +96/+100 is filled, then 5, and goes back to 1 whenever it reads (0, 0) again (its player gone); its
  set-target's words are checked with the rest. Open until C-em-exe-replace-more passes (kits em_exe_replace_more /
  em_walk_exe_hidden now also read +96/+100).
  **Closed 2026-12-09 (coordinator 28):** C-em-exe-replace-more ERM_B_SNIPER PASS 2026-12-09 04:42-04:43 KST (and WALK_EXE PASS 04:43-04:45; after 84090c6a, 04:16).
- **B-em-ai-chimyriad-forced-stop** (2026-12-09, GTC 4 batch 4 OSR_RYUKIBI; cause from the run's reads, Reserve 245)
  A Chimyriad copy's own stream (7) in a 2655-px-wide measured room ran past its 900-frame cap. The forced stop left
  +17600 = 7, y 24 px under his hover height (his stream's sink) and +553 = 1 (given back from before the state), so
  own_allowed refused every later 4-7 (`|y - hover| > 8`) and his script copies ran for the rest of the play. An
  earlier run (batch 3) had the same with his glide (4) stopped in its 56 px dip. **Fixed 2026-12-09 (engine,
  offline-built):** 4 / 6 / 7 get a cap from his measured width (1.5 x width at 100 px/s + 10 s, 900..5400 frames);
  a forced stop of 2 / 4-7 writes +17600 = 3 (as their own end) and puts y back at +17636; +553 is given back as 1
  only when the AI gave him a box (else 0: he has no collision of his own). His measure's cap went 240 -> 480 frames
  (a wide room). The preset's `rise` asks `own state 2` again for up to 3 s before its script copy. The kit closes
  room 3 with a wall and starts the players inside it (his measure had taken the whole open level). Not proved: why
  rise was refused in batch 4 (the play's reads began after it); the rerun's 20 s read shows it. Open until
  C-em-ai-own-state-rest passes.
  **Closed 2026-12-09 (coordinator 28):** C-em-ai-own-state-rest OSR_RYUKIBI PASS 2026-12-09 05:20-05:24 KST (after 84090c6a, 04:16).
- **B-proxy-chapters-online-form** (2026-12-09, GTC 3 batch 3 sl99 LN N; cause from the generated code, Reserve 242)
  With chapter 33 installed, the online host's Create Team Chapter field stepped onto chapter 33 (form +152 = 11)
  and the lobby-watch warning fired: the form's stepping (sub_824043D8) asks B with no table (r6 = 0, return
  address 0x82404438), which chapters.h took for single player and answered "unlocked". Four more online call sites
  do the same (DLC_99_AND_HODPATCH.md §11.8). **Fixed 2026-12-09 (proxy, offline-tested):** A and B from those five
  return addresses run the game's own code (0 above 32), with a log line per address. Open until sl99 LN N passes.
  **Closed 2026-12-09 (coordinator 28):** sl99 case N (LN N) PASS 2026-12-09 03:34-03:45 KST (new proxy build, after 093b5fd1, 02:59).
- **B-em-ai-own-state-measure-cut** (2026-12-09, GTC 3 batch 1 em_ai_own_state OS_COUNT; cause from the recomp
  0x8BF12B08 + the run's reads) R. The Count's room measure (his state 0), which the engine runs at his replace start,
  is given up after kOwnAutoFrames = 60 frames, but it probes one 16 px cell a frame (floor, ceiling, left, right): a
  2816 px room needs ~200+ frames. The run read his floor +17736 = 735 stored and his columns +17748 = 0 for the whole
  play, so his own teleport, dash and transform (2 / 3 / 5, which need the columns) were always refused and their
  script copies ran. **Worked around 2026-12-09 (preset, Reserve 237):** his preset's `measure` state now runs
  `own state 0` itself once a player is in his room (an AI-started state gets the 1800-frame cap). Suggested engine fix
  (not made: engine lock): kOwnAutoFrames 60 -> 600 in hodai_engine.cpp kind 1. **Engine fix built 2026-12-09
  (Reserve 244): kOwnAutoFrames = 600 (kind 1 only, R. The Count; the other kinds keep their own caps).** Open until
  C-em-ai-own-state passes.
  The same kit placed the player in room 1 (game x 900; the level's room 3 starts at 960), so his script measure
  waited the whole 20 s read: the kit now starts the player at x 1450.
  **Closed 2026-12-09 (coordinator 28):** C-em-ai-own-state OS_COUNT PASS 2026-12-09 05:30-05:35 and 08:07-08:14 KST (after the engine fix b8b3cd52, 02:38).
- **B-em-whitedra-mouth-anim** (2026-12-09, GTC 3 batch 3 HB_SKELE, Reserve 246) The R. Skele-Dragon preset
  (`dlc_DLL_FCwhitedra.json`) never fired: it waits for its mouth's `anim_frame == 1` but never said `anim`, and its
  start animation 0 ("dragon head close") is frame 0 alone; the original's attack entry (0x88611E1C) sets animation 1
  ("dragon head open": frame 1 39 ticks, frame 0 26, looping) and its sway entry (0x88612054) animation 0 (game: part 0
  anim 0 frame 0 for 8 s with the player in sight, 0 shots). Not sight. **Fixed 2026-12-09 (preset), rerun owed**
  (C-em-ai-hitbox-dlc): `anim 1` on entering attack, `anim 0` on entering sway; offline a fireball every 2.17 s (1.08 s
  Hard), as the original. The preview sim's made-up table (anim 0 looping) hid it; it now uses the .opd's.
  **Closed 2026-12-09 (coordinator 28):** C-em-ai-hitbox-dlc HB_SKELE PASS 2026-12-09 04:30-04:41 and 08:22-08:33 KST (after 6338ab54, 02:58).
- **B-em-exe-kits-d-fields** (2026-12-09, GTC 3 batch 3 em_walk_exe_hidden, Reserve 246) em_exe_start_hidden,
  em_exe_replace_more and em_walk_exe_hidden read the base-game copies' attack +168, collision +293, state +0xF3A4 and
  breath +0xF594 as `d+` words, i.e. of the DLC object at +0xF3D8, which a base-game copy has not: every one read None
  (not the walk: all rooms were reached). **Fixed 2026-12-09 (kits), rerun owed** (C-em-exe-start-hidden,
  C-em-exe-replace-more): they read the exe object's own words; room / proom stay `d+` notes (written down only).
  **Closed 2026-12-09 (coordinator 28):** C-em-exe-start-hidden ESH_B_ZOMBIE PASS 04:29 and C-em-exe-replace-more ERM_B_SNIPER PASS 04:42 / WALK_EXE PASS 04:43 on 2026-12-09 KST, reading the exe objects' own words (after 6338ab54, 02:58).
- **B-hodsense-walk-blocked-no-fight** (2026-12-09, GTC 3 batch 2 walk-through kits, Reserve 246) `play --no-fight`
  gave up at a room link with "no jump clears E3/E5": a placed copy too big to hop (Slogra, the Warg running out of its
  room, a DLC copy at x 1281-1741) stood in the straight walk-through corridor, so rooms 6-8 were never reached
  (em_ai_hitbox_dlc_walk Slogra / Skele / Dokugan, em_walk_start_hidden Merman / Medusa Head, em_walk_exe_hidden in
  part). Moving the copies out of the corridor can't keep the contact checks in reach. **Fixed 2026-12-09
  (Game-sense), rerun owed:** with `--no-fight` (`Nav.push_through`) an enemy no jump clears is walked through, the hit
  taken (keep_alive), at most 4 times per enemy per walk; without `--no-fight` nothing changes. Same batch, kit-only:
  multipart's plain copy id `mpownkyokotsu` was 13 letters (ids are 1-12; now `mpo<key>`); Fire Pillar walk stopped
  14 px short of the pillar (P1 now steps onto it); hitbox walk case names are per case (`s_skele`), so a case whose
  walk failed can't pass on the case before's value; the R. Vampire Bat (wakes within 160 px) was
  305 px away after the walk (P1 now walks to ~140 px); Aliorumnas's 14 s read could miss its 12 s hide/show cycle
  (26 s now).
  **Closed 2026-12-09 (coordinator 28):** walk kits reached rooms 6-8: em_ai_hitbox_dlc_walk (Slogra / Skele / Dokugan) PASS 2026-12-09 03:04-03:10 KST, em_walk_start_hidden WALK_SH PASS 03:13-03:16, em_walk_exe_hidden WALK_EXE PASS 04:43-04:45 (after 2a9f1441, 02:43).
- **B-hodsense-hits-rect-as-shot** (2026-12-09, GTC 3 batch 1 em_ai_hitbox_dlc, Reserve 239) Game-sense `hits` tags a
  hit "shot" when the box that overlapped is filed under another owner than its source. The exe files a `hitbox` rect
  (the +396 attack-shape vector) that way too, so the Hellmont and Peepilliary copies' hits were all tagged "shot"
  (they fire nothing) and the kit's "no shot" expect failed. Code under test not involved: their boxes hurt (18 / 16).
  **Fixed 2026-12-09 (Game-sense), rerun owed** (C-em-ai-hitbox-dlc): a tagged hit now has `shot_kind` "object" (a
  shot object's box, entity type 0x30000: a projectile) or "record" (no shot object's: a rect); the kit leaves out
  only "object" hits, so Slogra's thrown spear no longer passes its slot-5 case. Same batch, kit-only: the Fire
  Pillar's hits were read after the autoplay had walked P1 182 px off it (now read first, P1 standing on it). The
  Skele-Dragon's 0 shots after the play are unexplained (suspected: out of its sight, it sways and never fires;
  else its mouth's frame `anim_frame` reads does not cycle); the kit now reads its part 0 side, flip and frame, and
  shots before the play with P1 in front. Selftest `hodsense.py hits --selftest`.
  **Closed 2026-12-09 (coordinator 28):** C-em-ai-hitbox-dlc HB_HELLMONT and HB_PEEP PASS 2026-12-09 04:30-04:41 and 08:22-08:33 KST (after 2052d0ee, 02:14).
- **B-hodsense-read-dlc-copy-names** (2026-12-09, GTC 3 batch 1: em_exe_start_hidden A/B, em_exe_replace_more A/B) Game-sense `read dlc` / `read shots` find an enemy by a substring of its game name (record +0x50), but the kits named base-game copies by their editor id (eshzombi, ermmatan): in game they are `zombi.200`, `imp.201` (`<class>.<package><k>`, customenemies.basegame_name), so every read returned 0 samples. Code under test not involved.
  **Fixed 2026-12-09 (Game-sense, Reserve 240), reruns owed** (C-em-exe-start-hidden, C-em-exe-replace-more, walk kit em_walk_exe_hidden): setup reads the installed package's custom_enemies.json `installed` list (id -> game name); `"name": "@id"` finds that game name exactly (a plain id also falls back to it). Kits use `@id`. Test `tools/hodsense/test_hs_clone.py`. Move to the history file once a rerun reads samples.
  **Closed 2026-12-09 (coordinator 28):** C-em-exe-start-hidden / C-em-exe-replace-more (reads with samples) PASS 2026-12-09 04:29-04:45 KST, walk WALK_EXE PASS 04:43-04:45 (after 7129d1dd, 02:09).
- **B-em-ai-own-state-gravity** (2026-12-08, code read R-own-1, Own-state gravity (226); not seen live) R. The Count's
  own hops (6), leap (7) and charge (9) take off with an upward vy and wait for the exe's gravity to turn it, then for
  the floor answer +600. "Only my AI" turns his gravity off (+553 = 0, hodai_engine.cpp replace start), so `own state
  9` would leave him rising until the 1800-frame cap. Worked around in the preset first (2026-12-08: his charge ran its
  script copy). **Fix built 2026-12-08 (T-em-ai-own-state-hops, offline only):** the engine turns gravity on for 6 / 7 /
  9 and gives it back at the stop, starts them only standing on his measured floor with collision on, and stops a jump
  after 600 frames with speed (0, 0). His preset uses all three again. Open until the live check C-em-ai-own-state
  passes (kit `em_ai_own_state`: true-form own states seen, and he never gets more than 240 px above his floor).
  Read: `docs/research/ai_copies/DLL_FcDracula_OWN_STATE.md` §5.
  **Closed 2026-12-09 (coordinator 28):** C-em-ai-own-state OS_COUNT PASS 2026-12-09 08:07-08:14 KST (true form reached, true-form own states ran, never more than 240 px above his floor).
- **B-em-oa-medusa-double-body** (2026-12-08, code read for T-em-ai-start-hidden, AI start-hidden (215); not seen live)
  R. Medusa (`DLL_FCmedusa`) waits as a picture of the second list (+712 part 0, shown) with her body (+696 part 0)
  hidden by her activation 0x88B11920. In "Only my AI" the replace start (hodai_engine.cpp `show_start`) shows part 0 of
  the first list, so her body likely shows on top of the waiting picture until the script hides one. Fix after a live
  look: a per-base start-look table (which list's parts the replace start shows), or her preset hides the body first.
  **Code read 2026-12-08 (Reserve 222): the double body before she wakes isn't in the code.** In her first think the
  replace start shows first-list part 0 and then, in the same think and before the frame is drawn, her preset's
  `state start` runs `hide` (engine case 37 hides first-list parts). What's left is the known limit in her preset's
  `not_expressible`: once she wakes, the waiting picture (second list) stays drawn, because the AI can't hide the
  second list. Live look owed: C-em-oa-room-home (kit `em_oa_room_home`, RH_MEDUSA).
  **Closed 2026-12-09 (coordinator 28):** C-em-oa-room-home RH_MEDUSA PASS 2026-12-09 03:18-03:19 KST (body hidden while she waits).
- **B-em-oa-room-home-unset** (2026-12-08, live `em_oa_numbers` 11:09 OA_DRAC, Reserve 175; suspected for the others)
  In a DLC copy whose AI replaces the original's, `room(home)` (byte +543) did not hold the copy's room: the Dracula
  preset's `room != room(home)` fired on every teleport while he stood in his room (x 1203..1291, ~19 px steps). The
  original's own state 0 sets +543 (`ai_copies/DLL_FCaltair.md`, `DLL_FCbat` the same), and a replace copy never runs
  it. Dracula now keeps `myroom = room` (+545, pushed every frame) instead. The other DLC presets that read
  `room(home)` (FCaltair, FCbat, FCbigbat, FCdeath, FCmedusa, FCpanther, FuKetsugan, PSukobach) may turn, stop or
  return wrongly; base-game presets get +543 from the stand-in's constructor and are likely fine. Fix: the same
  `myroom` pattern per preset (or the engine sets +543 for a replace copy at its first think), then a live check.
  **Fixed in the engine by 9d8a044f, live look owed (C-em-oa-room-home, kit `em_oa_room_home`: RH_BAT, RH_UKO).** In
  "Only my AI", `room(home)` returns the room the copy is in at its first think (+545; hodai_engine.cpp `home_room`),
  not +543. Code read 2026-12-08 (Reserve 222): every listed preset means "the room it started in", so no preset edit
  is needed.
  **Closed 2026-12-09 (coordinator 28):** C-em-oa-room-home RH_BAT and RH_UKO PASS 2026-12-09 03:18-03:19 KST (RH_UKO also 02:45-02:47).
- **B-em-oa-ukoback-ceiling-sign** (2026-12-08, review of kit `em_oa_room_home`, Reserve 222; SimHost, not seen live)
  The Ukoback preset (`dlc_DLL_PSukobach.json`) computed `moved = lasty - dy(home)`. Since dy(home) = home y - y, that
  is negative on every frame it climbs, so its "a ceiling stopped it" test fired 0.1 s into each climb: it turned down
  at once and stayed near the floor (SimHost: it never rose; after the fix it climbs 42 px/s). **Fix built:**
  `moved = dy(home) - lasty`. Live look owed: C-em-oa-room-home (RH_UKO).
  GTC 3 batch 1 (2026-12-09, Reserve 238): RH_UKO rose 38 px (y 650 -> 612, heading up-left from x 1000) and then
  flew down-right: a 180-degree turn, which is the preset's `room != room(home)` turn back (a ceiling bounce would
  have gone down-left). It was placed about 40 px from room 3's left edge (game x ~962). Later in the same read it
  climbed to y 153 (150+ px above its start: PASS), so the ceiling fix holds. The kit now places it at level x 2800
  (mid room 3) and writes down where its first climb ends. Rerun owed (C-em-oa-room-home).
  **Closed 2026-12-09 (coordinator 28):** C-em-oa-room-home RH_UKO PASS 2026-12-09 02:45-02:47 and 03:18-03:19 KST (150+ px above its start).

- **B-em-ryukotsu-room-x-rain-no-rocks** (Fixed 2026-12-09 (proxy, offline-built), live check owed; opened 2026-12-09, GTC 4 batch 33, run `work/hodsense_1206/runs/owed_186_rocks_20261209-154935`, kit `work/owed_186/owed_186_rocks.json`) A Ryukotsuki CLONE (DLL_STUJM, stock-code clone, room x 960-2816) in form 3 played his rain nine times in 170 s (part-0 animation 5 -> 4 -> 8 without a 7 before; the fan is 7 -> 4 -> 8; watch times 29.1, 52.7, 54.5, 95.9, 97.7 s ... from the play start) but no rock appeared in the frames of the first two rains (video 173-177 s and 197-201 s, 6 fps, collision view on; only sparks and shot rings). Cause (Opus medium, read-only, medium confidence, from before the rain was confirmed): the rock rain `8BF15210` drops a rock only where the player's x +- k * 60 is inside the band words 0x1D0C / 0x1D10 (BOSS_STAGE_DEPENDENCIES.md:341); the clone's RoomXScope fix moves the band into its room (lines 348-355) but is only compile-checked, and the player's x during the rains is not recorded (the play ended with the player at x 1576, clone x unknown). Not known: whether RoomXScope covers 8BF15210 at run time, or the player stood outside the moved band. **Cause settled 2026-12-09 (GTC 4 batch 34, from run 154935's play report `ryux_f3.json` snaps + a second Opus medium read-only agent, high confidence for the data, medium for the fix):** RoomXScope works as written (the clone's image 0x87300000, words at 0x87301CE0..D10, the rain runs inside his think so it sees the moved band), but the moved band is 1622-2092 (stock 3710-4180 + dx -2088, room centre 1888) and in all 159 snaps of the form-3 play (183 s) the player stood at x 231-1576 (median 1114, none inside the band) and the clone at x 1134-1166, his room's far left (room 960-2816). At the five rains in the log (29.1, 52.7, 54.5, 95.9, 97.7 s) the player was at x 1112, 1078, 1078, 1148, 1177: 450-540 px left of the band, so no rock's x +- k * 60 lands in it. The stock room is 624 px wide and the 470 px band covers most of it; in a 1856 px room it covers the middle quarter, and a fight at the left end gets no rain. Not a code defect in the shift itself; a limit of shifting without scaling. Suggested fix (not built): widen the band by the room's width (left word - (room width - 624) / 2, right word + the same, or clamp to the room), or have the Level Editor warn for rooms wider than ~700 px. Open question: why he stands at x 1150 in form 3 (his steps band 1792-2082 would turn him back at 1150; the sampled x never moves past 1166). Confirming run: put the player inside 1622-2092 (a narrower room, or a level start at x ~1850) and look for rocks. **Fix 2026-12-09 (Opus medium, engine lock; `hodai_engine.cpp` RoomXScope + `hodai_game.h` room_x_word / kRoomX, test `tools/enemyai/roomx_test.py`):** the band words now cover the same share of the copy's room as in stock: each word = new centre + (stock - 3976) x (room width / 624), for a room of the stock width exactly the old shift. Scaled: the rain band 0x1D0C / 0x1D10, the steps band 0x1CE4 / 0x1CE8 and the form-3 pick 0x1CE0 (all read as limits on x, same problem); shifted as before: the vanish spots 0x1CEC / 0x1CF0 (positions; the step 0x1DA8 is not mapped and own_spots works them out the same way). In room 960-2816: rain 1097-2495, steps 1602-2465, pick 2123 (was 1622-2092, 1792-2082, 1967). The five rain-time player x (1078-1177) now get rocks at x + k x 60. Engine version changes: clone modules are flagged for Build modules again (rebuild the kit's clone). **Why he stood at x ~1150 (not the mapping, read 2026-12-09):** he was placed there: `work/owed_186/mklevels.py` puts him at level x 2300, and level x is twice game x (the em284 Bat uses `760 << 1`), so game x 1150, the room's far left (his stock spot 4128 maps to ~2340); the form-3 entry burst reforms him at his placement (+17704). The steps `8BF14800` do next = x + speed x facing and flip the facing when next is outside the band, so from outside the band every step flips: he shuffles in place (stock: placed at 4128, inside 3880-4170). Not fixed (the game's own rule; also outside the scaled band 1602-2465); the kit's placement is the cause. **Kit spec for the confirming run (`C-em-ryukotsu-room-x`, Game-sense autoplay):** the owed_186 RY level with the clone module rebuilt for the new engine and the clone placed at game x ~2340 (level x 4680, y as now) in room 960-2816; `boss_hp` 75000 then 55000 to reach form 3; `play` (autoplay fights him, so the player stays near and under him) with a `watch` of DLL_STUJM anim / x / y and the player x, `read shots` at each rain (part-0 anim 4 -> 8 without a 7 before) or video at 6 fps with collision view. Expect: rock objects (0/86, 0/88, 0/89 family) falling at each rain while the player x is inside 1097-2495; his form-3 x moves inside 1602-2465 (not stuck at one spot). Optional second case: player held at x ~1000-1100 (left end) still gets rocks at x + 60..240.
  **Closed 2026-12-09 (GTC 4 batch 35):** C-em-ryukotsu-room-x rocks: after 69168969 (clone module rebuilt, placed at game x 2340) the rain at video 161.2 s dropped a row of 7 shots spaced 60 px that fell to the floor with the player at x 2063-2649 inside the scaled band (run owed_186_rocks_20261209-161930, cut RYUX_rain_480p.mp4).

- **B-tools-baseclones-filter** (Fixed 2026-12-10, offline test `hodlib.test_copy_sprites` `test_room_boss_copies_always_get_a_line`; opened 2026-12-10, found by Reserve 256 building the Menace multi-instance kits, worked around in d199971a with a gravity zombie copy) `enemyproxy.base_clone_settings`: c72d6f90 (2026-12-07) gave every Gergoth, Menace and Brauner copy a clone line so the proxy's factory runs its RoomScope, but only in the line test; the `wanted` pre-filter still named Dracula alone, so a plain copy of those three (no AI, sprites, gravity, boss setting or sounds of its own) never reached the test and got no `hodmods\baseclones.txt` line. With no other base copy installed no file was written, the proxy's bcx_boot ran nothing ("bcx: no hodmods\baseclones.txt at start"), and the copy fought with the stock room's words and no "menace-rects" (with the file present, a proxy since ecff4314 already gives these three its factory without a line). Both now read `ALWAYS_LINE_BASES` (x1dr00, fafni, last, brau). Live check: the next boss-copy kit run should see the copy's `clone` line and RoomScope logs without the pocket zombie.

## Fixed 2026-12-10: B-modloader-share-consent-owner-change

- **B-modloader-share-consent-owner-change** (found 2026-12-10 by the Opus max Steam online review, MAJOR 1; code
  read, not seen live) A new Steam room owner inherited the old owner's download consent. Steam keeps lobby data when
  the owner leaves, and the owner branch of `steamtunnel.Online._share_round` re-read lobby `share` into `share_on`
  every tick, so after A (who ticked "Let players download") left and Steam made B the owner, B's `_asked` /
  `_serve_bundle` packed and sent B's own chapters and game mods to any player who asked; B's Online dialog showed the
  box ticked (`loader.js` reads it from the lobby). The same stale-key pattern left `ver` naming A's game build (review
  MINOR 1: wrong version warning). Fix: `share_on` is this Mod Loader's own switch only (set by `set_share`, cleared
  whenever it is not the owner, never read back from the lobby); each owner tick (`_own_room_keys`) rewrites `share`,
  a new `share_by` (the owner's SteamID, only while on) and `ver` from its own state; players allow a download only
  when `share == "1"` and `share_by` names the current owner (`_share_allowed`), so A's switch counts as off even before
  B's first tick. Test: `test_steamtunnel.py` `test_room_share_owner_change` (three fake accounts). Not game-tested:
  it needs three Steam accounts. An older Mod Loader as owner never writes `share_by`, so newer players see its
  downloads as off.


## Fixed 2026-12-10: B-proxy-roster-seat-pingpong

- **B-proxy-roster-seat-pingpong** (Fixed 2026-12-10, offline test `tools/hodproxy/test_roster.cpp`
  `test_net_two_authorities`; found 2026-12-10 by the Opus max Steam online review, MAJOR 2; code read, not seen live)
  Two players in one room on the same character seat 12-15, whose PCs had different holders on it (one swapped that
  seat earlier, or a different bench choice), made their PCs answer each other forever: each was the seat's
  "authority" (its player stands on it) and claimed the seat back (`roster_core.h` `net_receive`, `net_set_stand`:
  seq + 1, sent at once) without looking at whether the sender stood on it too. One claim per round trip until seq
  saturated at 0xFFFF (20 min to 1.5 h of log lines), the seat swapping back and forth (save rows, aliases, art) on
  every other PC in Character Select, and afterwards a seat version later swaps could no longer beat. Fix: an
  authority does not answer while another PC's player stands on the same seat (`net_remote_stands`, the sender
  included); it takes the newer version as the room's record and keeps its own holder for its own player. The room's
  version order (the larger (seq, nonce)) decides what the other PCs show, so it settles in one exchange; the answer
  comes once the other player leaves the seat (or its stand is 6 s old). A local swap on such a seat was already
  refused (`roster.h` `swap_seat`). Live two-instance check owed (C-online-roster-seat-pingpong).

## Fixed 2026-12-10: B-proxy-esync-net-id-zero

- **B-proxy-esync-net-id-zero** (Fixed 2026-12-10, offline test `tools/hodproxy/test_enemysync.cpp` `test_id_zero`;
  found 2026-12-10 by the two-instance kit `mi_online_scripted` (C-online-scripted-enemy-sync FAIL, run
  20261210-034526: the guest never logged "first enemy following the host's record"), cause read from the code; the
  Opus max Steam review had flagged the same line as an open question) A scripted (`instead`) enemy with net id 0 was
  never kept in step online: the think thunk (`features.h` `behaviour_enemy_sync`) dropped id 0 as "no net id", so the
  host never noted it and the guest had no record to steer to. But 0 is a real id: the enemy manager's counter at
  `+648` is reset to 0 (`sub_8224BA98`) and the spawn `sub_8224C478` gives it to the stand-in's `+552` before counting
  up, so a stage's first ordinary enemy gets 0 (the kit's level has one enemy, the bat). Fix: ids 0-4095 are kept
  (`esync::id_ok`); the tables, packing and steering already handled 0.
  No two live enemies share an id (settled 2026-12-10 from the code): all three makers of stand-ins count from the
  one manager counter. The spawn `sub_8224C478` uses `manager+648` itself. Stage placement `sub_822498E8` and the
  spawner `sub_822C69F0` are group vt+0x48, take the counter's address as r7 (`mr r25,r7` / `mr r23,r7`), write
  `*r7` to `+552` and count it up by one; their one caller `sub_8224C8B8` passes `r7 = manager + 648` (8224CA28
  `addi r7,r30,648`, r30 = `[0x8291D8F4]`, the manager global). The two special classes the spawn picks by name take
  their ids from the same counter (a base id at `+62372`, the counter moved on by 3; or a base id at `+62464`, moved
  on by the count at `+62440`; their parts' `+552` is that base plus an index), and the stand-in think thunk only
  runs for objects the stand-in hook recorded, which one of those makers built. The counter is reset to 0 per stage
  (`sub_8224BA98`); ids from 4096 up are not synced (one log line). Live check: the `mi_online_scripted` rerun (C-online-scripted-enemy-sync).

## Fixed 2026-12-10: B-loader-online-join-stale-room, B-loader-online-launch-elef-refusal (Reserve 262)

- **B-loader-online-join-stale-room** (found 2026-12-10 by GTC 6, two-PC kit `two_pc_folded` R5, `work/gtc3/prelaunch_R5.log`)
  `/api/online/join` answered HTTP 400 "leave the current room first" on the box. Left-behind state: the R2 launch
  had been refused on the box (below), so its loader went back to phase "joined" in room FY06; the host then started,
  closed its game and left FY06, and Steam made the box the owner of the empty room (by design: rooms survive their
  host leaving). The box stayed "joined" there (the "alone in the room" rule only runs while playing), and
  `steamtunnel.Online.join` / `host` refused any phase but idle. Fix: `Online._leave_stale` leaves an earlier room
  before a new join or host while no game of it is starting or running (phases launching/playing or a bridge still
  refuse); joining the room it is already in, or Host while already hosting, changes nothing. Test:
  `test_steamtunnel.py` `test_stale_room` (two fake accounts, the R5 sequence).
- **B-loader-online-launch-elef-refusal** (found 2026-12-10 by GTC 6, R2, `work/gtc3/prelaunch_R2.log`) The box's
  `/api/online/launch` answered HTTP 400 after `prelaunch.py R2` turned its Enhanced Level Editor Features
  (collision-shapes) off: `start_setup` refuses a start while an installed chapter (the box's copy of the test chapter
  12, zz_twopc) needs a game mod that is off. Decision (Opus medium): the refusal is correct product behaviour, the
  same as the plain Start, and stays the default; a chapter using extended collision without the mod can play wrong.
  What was missing was a deliberate way through for the kit's mixed-room check (C7/C8: the mod only on the host).
  Fix: `/api/online/launch` takes `{"anyway": true}` -> `Online.launch(anyway)` -> `_online_launch` -> `launch_game(anyway)`
  -> `start_setup(allow_unmet=True)`: the unmet need becomes a start note ("started anyway, as asked: ...") instead of
  the refusal. Only that check is relaxed (object memory shortfall, missing proxy parts and the rest still refuse).
  No page button. Tests: `test_play_start.py` (allow_unmet note), `test_steamtunnel.py` `test_stale_room` (anyway
  reaches the game's launch). The kit side: `work/steam_sandbox/prelaunch.py` R2 sends `{"anyway": true}` with the box's launch
  (GTC 6's file), and the box's kit tools are restaged from HEAD (`stage.py`: `git archive HEAD tools`).

## Fixed 2026-12-10: B-sense-mirror-stream-log-cap

- **B-sense-mirror-stream-log-cap** (found 2026-12-10 by GTC 6, `mi_mirror_stream.json` run 14:20-14:23,
  `work/gtc3/mirror_stream.out`; C-online-remote-mirror-stream) The kit's FAIL ("SPROBE copy exit buttons" never
  logged; the copy's input replay count maxed at 180 / 279, not 400+) was the test mod's log, not the proxy: the
  probe (`work/remote_stream_m3/stream_probe/main.lua`) logs one "copy stream" line a frame for 600 frames, which
  filled the mod's 64 KB script log cap just after the buttons state began. Both instances' proxy logs end with
  "charhost-stream13: log cap (64 KB) reached: further lines dropped this start". Up to the cap the proxy did what
  spec v0.68 says: instance 2's copy entered buttons at t~1324 and its replay count was 279 at t=1602, one replay a
  frame, with the owner's presses (2, 512) as edges. Fix (kit only, no proxy change): `make_mi_mirror_stream.py` turns
  the mod's Debug mode on (`"options": {"behaviour-debug": "on"}`: the 1 MB cap), and each instance's expects gain an
  absent-wanted "log cap ... reached" line, so a cap reached again fails as itself. The check stays owed: rerun the
  kit (the M3 dll, md5 0dbdbb31) when game testing reopens.

## Fixed 2026-12-12: B-loader-release-build-alias (Reserve 275)

- **B-loader-release-build-alias** (found 2026-12-12 reviewing Dana's Rusty v2, whose `builds` lists only
  `wrexxial-v0.6.0`; the user: "Her mod works on our version too") `hodmod.check` refused a proxy-run mod as
  "made for Wrexxial v0.6.0 only" on the tools' hash-known build `wrexxial-v0.6.0-2d977c2`, which is compiled from the
  v0.6.0 tag's own commit (HarmonyRecomp: `v0.6.0` = 2d977c2; likewise v0.3.1 = 9255d5a, v0.5.1 = f966936), and a mod
  listing only the hash-known name was likewise "potential" on a Setup build named `wrexxial-v0.6.0`. Fix:
  `hodmod.release_alias` / `named_build` treat a KNOWN_BUILDS name `<family>-v<X.Y.Z>-<commit7>` and its tag name
  `<family>-v<X.Y.Z>` as one release for mods without exe writes (behaviour, features); exe-writing mods stay exact
  (a Setup build is compiled per PC). `-no-title-update` and other builds are still refused. Test:
  `tools/hodlib/test_release_alias.py`.

## Fixed 2026-12-12: B-proxy-hubmasks-sse-riprel (Reserve 279)

- **B-proxy-hubmasks-sse-riprel** (found 2026-12-12 by a build comparison) `tools/hodproxy/gen_hubmasks.py`
  masked a RIP-relative displacement only when capstone reported `disp_size == 4`; capstone 5.0.7 reports 2 for some
  SSE operands (e.g. `paddq xmm0, xmmword ptr [rip + x]`), so those fields stayed in `hubmasks.h`'s fingerprints and a
  build whose code moves relative to its data (+0x20) failed 61 of the 117 hooked functions.
  Fix: every RIP-based memory operand is a 4-byte field at `disp_offset` (asserted: those bytes read back as the
  operand's displacement); `hubmasks.h` regenerated (117 functions, 6423 fields); `--check` reads the other build's
  functions at its own map's RVAs (`--check-map`); `compare_builds.py` uses the same rule. Offline: 0 of 117 differ on
  `recomps/wrexxial/game` and `game_v060_tag` (the old rule: 61 on a build with moved code), C++ `test_hubmasks.py`
  passes (a 1-byte change is still caught), harness run_all and check_proxy pass.
  Boot check of the new DLL (md5 daabb5d4) on stock.

## Fixed 2026-12-12: B-em-variant-colours-not-applied (Reserve 282)

- **B-em-variant-colours-not-applied** (found 2026-12-12 by GTC 7's C-em-quick-variants run, user's look) A quick
  variant's colours never reached the game for (a) a clone of a clone and (b) a plain DLC variant; base-game copies
  worked. (a) The game keys sprite files by bare name (ENEMY_DLLS.md "Per-copy sprite sets"): a clone's own folder
  kept the stock names (`p_FCarmor.opd`, `c_FCarmor.col`), so the plain source clone, loaded first, gave both its
  palette. Fix: `customenemies.clone_image` renames the main .opd in the DLL's path string and `finalize` renames the
  clone's own folder to match (`clone_sprite_name`: first character + the clone's five letters + the rest, lower-case,
  same length; the palette and pages inside the .opd too, `rename_sprite_set`, shared with base-game copies; `sprites.Opd`
  now reads names of 16 characters, Medusa Head's and the White Dragon's palette and page). 38 of
  the 40 DLC bases get their own names (Beelzebub's DLL builds its path otherwise; Killer Fish's stem is too short:
  both keep the stock names). The guest data comes from the package's DLL, so built modules stay valid. (b) A DLC
  variant runs the official module and draws from the official DLC's sprites (`DLC09:` in the run log): quick
  variants refuse colour changes on a DLC variant (`enemylib.make_variant`) and the dialog defaults a DLC base to an
  own module, colours off for a variant. The Level Editor's DLC-variant colours stay open as B-em-dlc-variant-colours.
  Offline: `hodlib.test_copy_sprites` (CloneNames, CloneDlc: every owned DLC base), `hodlib.test_quick_variants`,
  suite quickvariants 28/28. Game recheck: C-em-quick-variants QV_LOOK (GTC 7, kit pair D as an own module).

## Fixed 2026-12-12: B-api-screen-text-zoom (Reserve 286)

- **B-api-screen-text-zoom** (found 2026-12-12 by GTC 7's C-api-debug-panel run, `tools/hodsense/shots/dp1_lua_a.png`
  / `dp1_lua_b.png`) The script debug panel's 5x7 letters were garbled while the camera was zoomed out (R3: 0.68), clean
  at zoom 1 (`dp4_lua_off`, `dp5_wasm`); the backing and the line spacing were right, each letter lost its top row
  and left column ("T" read as "I"). Cause (static reading of the recomp's 823D2648 / 823D69E0): the owner draw's
  route for `space = "screen"` and `snap` (v0.66 / v0.67) drew the frame at scale 1 and scaled its vertices itself;
  the game moves a frame's u / v by `c / (frame size * scale * zoom)`, half a pixel of the size it expects, so at
  zoom 0.68 the move was about 0.74 texel and the point-sampled letters slid one texel. Fix: the draw is given the
  scale the frame lands at, the vertices written in its units (`tools/hodproxy/behaviour/bh_screenfit.h`, used in
  `features.h` `behaviour_art_one`); at zoom 1 the same draw as before. Covers `hod.draw` screen / snap and
  `hod.debug.text` too. Offline: harness `test_bh_screenfit.cpp` 404/404 (the old route fails 102 of them, every zoom
  but 1). Game recheck: C-api-debug-panel, pad hold then R3 to zoom out, panel letters read (GTC 7).

## Fixed 2026-12-12: B-online-wide-map-x-wrap ("Wide maps" session)

- **B-online-wide-map-x-wrap** (found 2026-12-12, HIGH, player report via the user; "Wide maps" session)
  On custom maps wider than ~410 tiles, online, other players' x wraps back to the map's left side past ~410 tiles
  (display only: their hits land where they really are), and projectile enemies don't shoot past that mark.
  Cause (static, [code]): the player record (type 0/1, parser `82440108`) packs positions as u16 tenths of a pixel
  (scale 0.1 at `0x821037D8`), so x wraps at 6553.6 px = 409.6 tiles of 16 px; the per-member history the enemy AI
  targets with (`82441280` / `82440B70`) packs u16 x/y too. Projectiles: online only, the same history: a Skeleton
  throws only with its target within 160 px (`8236D278`), and the wrapped target is ~6553 px away; no shot field is
  16-bit.
  - **Effect:** remote players drawn at the wrong place past tile 409; enemy targeting and shots wrong there.
  Fix (proxy feature "wide-maps", `tools/hodproxy/widemap.h`, `features.h` wmap; implied on every hub start; only on
  an axis longer than 6553.6 px): the remote copy's PAMA / PASH positions are unwrapped in the replay `824626F0` to the
  period nearest the copy's position or the sender's hint (exact position, spawn-event channel kind 11/1, r10 0x0E03:
  on a period change, a jump of 1024 px, and every second once sent); the AI history `82440B70` answer to the period
  nearest the member's player now. Left: B-online-wide-map-host-points. Offline: `test_widemap.cpp` 2239/2239,
  harness run_all. Game check owed: C-online-wide-map-x-wrap (GTC 7, kits in `work/widemap_1212/kits`).


## Fixed again 2026-12-12: B-api-screen-text-zoom (Reserve 294 "Debug panel own overlay")

- **B-api-screen-text-zoom** (reopened 2026-12-12 by GTC 7: the user's look at the 6526fefb recheck shots dz1_a..dz4,
  "Same issue as before, the overlay is unreadable"; user's direction: "The overlay may need to be rendered on its own
  canvas with proper scaling applied based on window and resolution.") Through the game's sprite route the 5x7 letters
  lost rows at zoom != 1 and at back buffers not 720 high (1080: 1.5 px a texel; "LUA" read "LUN").
  Fix 5c875805: the panel is drawn by the proxy's own overlay layer (`tools/hodproxy/ovl_raster.h`, `ovl_d3d12.h`):
  the factory's swap chain calls and the D3D12 swap chain's Present / Present1 patched in dxgi.dll's vtables, the
  panel rasterised on the CPU at a whole-number scale of the back buffer (720: 1, 1080: 2, 1440: 3, 4K: 4) and copied
  into the back buffer on the swap chain's queue before Present; `bh_panel.h` publishes a snapshot, no game sprites.
  Offline: harness test_ovl_raster 41/41, test_ovl_d3d12 29/29 (WARP), test_bh_panel 63/63, run_all pass; Sonnet high
  review 3 rounds (R1 MAJOR fixed, R2 + R3 clean). Game: GTC 8 dp_ovl DZ1 PASS (proxy 3373db39, boot check PASS,
  1920x1080), user's look: "overlay looks way better". Screen-space `hod.draw` / `hod.debug.text` stay on the game
  route (B-api-screen-quads-uv-zoom open).

## Fixed 2026-12-12: B-overlay-hodmod-stale (Reserve 324)

- **B-overlay-hodmod-stale** (found 2026-12-12 in GTC 8's C-api-overlay-style run 14:20: OS2's legend and AI labels
  looked the same as the defaults) The shipped `tools/modloader/mods/hitbox-overlay.hodmod` was still version 3 after
  e7c45697 changed `builtin/hitbox-overlay/hitbox_overlay.lua` to v4 (the hod.overlay route) and raised the version in
  `make_hodmods.py`, so the game ran the old sprite-only overlay. Its "waiting for its art" log line was at line 612,
  the v3 file's. The proxy had parsed `HOD_OVERLAY_STYLE`, but no text was drawn on its layer. Fix: package rebuilt
  (`make_hodmods.py --only hitbox-overlay`, shipped.json version 4). test_hitbox_overlay now checks that the package's
  lua and overlay.json equal the sources and that shipped.json's version equals the manifest's (it fails on the v3
  package). Sonnet high review 2 rounds, both clean. Game recheck: C-api-overlay-style rerun at GTC 8 (same proxy
  f06395f7).

## Fixed 2026-12-12: B-online-wide-map-host-points (official DLC modules, proxy late hub hooks; user look PASS, C-online-wide-map-dlc-official)

- **B-online-wide-map-host-points** (accepted limit 2026-12-12, from B-online-wide-map-x-wrap; "Wide maps" session, Opus;
  narrowed 2026-12-12 by "Wide maps 2")
  The host's boss commands for DLC bosses (and clones built from them) carry points packed by `8243F648` as u16
  tenths of a pixel. The bosses decode them in their own module code (`dll_fcdeath` 88392C98, `dll_fudokugan`
  89192C68; the stand-in `822510C8` -> `822546D8`, type 10 or 15), which the proxy's exe hub can't hook. Past 6553.6
  px (409.6 tiles), a guest's copy gets the wrapped point and may move there.
  - **Covered since 2026-12-12 ("wide-maps", which Enhanced Level Editor Features turns on):** every exe receiver in
    `ONLINE_SYNC_AND_DESYNC.md` §1.7.1. That covers the bosses of type 10, Dracula's forms (11-13), the 4 type-15
    classes that send a point, the spawners' respawn points (16), Shanoa's held magnet, players and the AI's
    position history.
  - **Covered since 2026-12-12 for Enemy Maker clones of these two bosses ("Wide maps DLC clones", Reserve 335, Opus):**
    a clone's module is built by the tools, so its engine overrides the base's own unpacking function
    (`enemyclone.WIDE_POINTS`; `hodai_engine.cpp` HODAI_WIDE_SPOT / HODAI_WIDE_MOVE): the Grim Reaper's sickle spot
    (`88393018`, fed by its sickle fire `88392C98`; every machine queues the spot packed, so the host's and offline
    sickles past the line are mended too), the Grim Reaper's hop target (+17768/+17772 after `883923E8`, a guest's
    received hop) and Decapiclops's sync point (+17896/+17900, the host's position at his move command after `89192C68`), each to the period nearest the boss. No proxy change; clones built before need a rebuild (the engine version changed). Check:
    C-online-wide-map-dlc-clones.
  - **Fixed since 2026-12-12 for the official DLC modules** (Grim Reaper, Decapiclops, Phantom Bat, Queen Medusa, Mummy
    Man, Hunchback, The Creature, Ryukotsuki): the proxy's late hub hooks (`hub.h` ModSpec / late_install; `features.h`
    wmap::module_load with `kModSites` / `kModSpecs`, triggered from the exe module-load wrappers 826565F0 / 826565A8;
    feature wide-maps part dlc-modules) unwrap their packed points when the module loads. Machine checks passed in two
    Game-sense kit runs (`work/widemap_dlc_official`); user look verdicts pending: C-online-wide-map-dlc-official
    (T-proxy-wide-maps-dlc-official). Ryukotsuki official teleports to x 3724-4160, so his case only verifies the hook
    line. The owner closes this row with `--fixes` in the commit.
  - **Limit that stays:** the unwrap picks the period nearest the boss, so it is right only within +-3276.8 px of the
    boss; the decide's ease flag comes from the wrapped point (harmless).
  - **Effect (before the fix):** on levels over 409 tiles wide or tall, the official DLC bosses could act at the wrong
    place on guests (the Grim Reaper's sickles on every machine).

## Fixed 2026-12-13: B-loader-seat-move-clash (0.10.0, "0.10.0: char seats + option-install warning"; game check owed: C-loader-seat-move)

- **B-loader-seat-move-clash** (found 2026-12-12 by a mod author on 0.9.1, a mod author's notes file (2026-12-13)
  §1; fixed 2026-12-13) Turning one host character off moved the others' seats (seats follow character UUID order),
  and the next character's package was refused: "it carries data/opd/player/chost12/p_ch12.opd, which the installed
  package HoDGameMod_63 has too", because the moved character's old package, made again later in the same sync,
  still held that seat's body file; pressing Install again worked. Fix: the package sync
  (`tools/modloader/modloader.py` `_hodmod_packages_sync`) takes such a pending package (one of this sync's own mods
  not made yet) out first and makes it again in its turn; a clash with a package outside the sync, or a file two
  mods really both carry, is still refused. Seats stay in UUID order (the same on every PC online). Offline test
  `tools/modloader/test_seat_move_sync.py` (move, swap, real clash, outside package).

## Fixed 2026-12-13: B-charhost-counter-knockback-offline (fix 9fe3d9a0; game check PASS, closed by Reserve 409)

- **B-charhost-counter-knockback-offline** (found 2026-12-12 by the T-charmods-behaviour-graph owner)
  `tools/charhost/moves/offline/engine.cmd` failed 1 of 42: "counter: X during the knockback (28) -> state 42".
  Cause: 800c2d17 (Gunner feedback, 2026-12-06) made `hod.set_state` answer false in a hurt state, so the move
  library's counter pressed during a knockback was refused and X went to the game (in game too the press did nothing).
  Fix 9fe3d9a0: `tools/charhost/moves/runner.lua` takes the press and starts the counter on the first frame after the
  knockback (`v.queued`, dropped after 2 s); engine_test 45/45. Game check C-charhost-counter-queue **PASS**
  2026-12-13 (game_wrex3, proxy md5 ca59e590 with 9fe3d9a0; kit `work/wrex3_1213/kits/wrex3_batch.json` W2 rerun:
  3+ hurt runs of 0.17 s each, the counter within 0.07 s of each knockback's end).

## Fixed 2026-12-13: B-api-texture-early-draw (Reserve 409; game-checked 2026-12-13: C-api-texture-early-draw PASS)

- **B-api-texture-early-draw** (found and fixed 2026-12-13 while chasing B-api-screen-quads-uv-zoom's W3 FAIL)
  A script mod that draws its own texture (`hod.draw` / `hod.draw_quads`) from the stage's first frame, before
  `hod.sprite_ready`, never sees it that stage: the W3 / W3b observer (`work/wrex3_1213/make_wrex3b_kit.py`) drew
  nothing in runs wrex3_batch 03:13, wrex3b_rerun 05:04 (proxy ca59e590) and 17:32 (960995ce), though every call
  returned true and `hod.frame_rect` was learned, while the same draws gated on `hod.sprite_ready` showed in every
  launch of w3d_split 17:27 (`make_w3d_kit.py`). Cause: the owner draw route (`features.h` `behaviour_art_one`)
  looked the resource up on every pass and drew as soon as the game's lookup named it, which comes before the art
  keeper's find (`bh_art.h` `art_keep`, a look 1 s after the load request); menu_draw already waited for the find.
  Fix: `gc::art_resource_found` (the find for this resource manager in this stage) for both routes; the draw path no
  longer sets `sprite_ready`. Offline: `test_bh_art` 104/104 (the gate, incl. a repeated manager address in the next
  stage), `test_bh_fields_golden` 316 ok. Reviews: Sonnet high 3 rounds (round 1: golden stub, stale find at a stage
  start, both fixed; rounds 2 and 3 clean), Opus max of cause and fix (cause plausible, code correct; one MAJOR
  risk: the find is a time margin, not readiness, filed as B-api-texture-find-not-ready). Not mod-specific (every texture-drawing mod
  that draws from its first frame).

## Fixed 2026-12-13: B-api-screen-quads-uv-zoom (session "Fix 3 Wrex bugs", Reserve 409; game look PASS: C-api-screen-quads-uv-zoom)

- **B-api-screen-quads-uv-zoom** (fixed, game-checked 2026-12-13; minor, 2026-12-12, found while fixing B-api-screen-text-zoom, Reserve 286)
  A screen-space `hod.draw_quads` (space "screen", v0.66; `features.h` `behaviour_art_one`, the quads route) still
  draws its frame at scale 1 and takes u0..u1 / v0..v1 from the packet. The game's sprite draw 823D2648 moves a
  frame's u / v by `c / (frame size * scale * zoom)`, so with the view zoomed out (0.68) a textured quad's sampling
  window sits about a quarter texel off (more for a quad stretched well above or below one texel a pixel).
  - **Effect:** none seen. Solid-colour quads (the debug panel's backing, the overlay's boxes and swatches) are
    unaffected; a point-sampled textured frame drawn as a screen-space quad at zoom != 1 could lose or repeat an
    edge row or column of texels.
  - **Next:** take the game's move off again: subtract `c / (frame size * zoom)` (the draw's scale 1) from the
    packet's u / v before spanning them, once `c` is read from the exe (the float at 0x82103838; 0.5 assumed in
    `test_bh_screenfit.cpp`); offline test like test_bh_screenfit's.
  - **Fix (2026-12-13, session "Fix 3 Wrex bugs"):** c = 0.5 (read from `work/re/default_image.bin`); zoom 1 on render
    lists 7-10; the rectangle-table frames are not moved by the zoom. The route reads the game's move back from the
    packet (a no-table frame spans exactly [m, 1 + m]) and gives the quad the same half-pixel move at the size it lands
    (`m * frame px / edge * span`, `bh_screenfit.h`), so it matches B-api-screen-text-zoom's sprite route; harness
    `test_bh_screenfit` 920/920. Open until the game look C-api-screen-quads-uv-zoom (kit
    `work/wrex3_1213/kits/wrex3_batch.json` W3).
  - **2026-12-13 GTC 12 run 03:13 (W3 user LOOK FAIL "dont see quads"): nothing the observer drew reached the
    picture,** neither the quads nor the `hod.draw` reference that 9fe3d9a0 does not touch, though both logged true
    (true = queued). So the u/v move was never judged; the cause is open (Opus max review found none in the source;
    the owner draw hook is live for host characters). Rerun `work/wrex3_1213/kits/wrex3b_rerun.json` W3b / W3s splits
    it: world-space controls, overlay-layer frames, `hod.frame_rect` (set only once the game drew a quad), and a
    stock character (Soma) in L2.
  - **2026-12-13 Reserve 409, the 05:04 rerun read (run `wrex3b_rerun_20261213-050448`, shots w3b_* / w3s_*):** the
    overlay's cyan frames show, but none of the texture draws do, world-space controls included, with W3 Tester AND
    with Soma; every call logged true and `hod.frame_rect` learned 0,0,8,8 (so 823D2648 made a packet). The u / v
    move is still unjudged: a mod texture draw vanishes before the picture. TX1 of C-api-textures (the same route)
    was seen by the user on 2026-12-07, and since then the art path changed only in the screen route (6526fefb,
    9fe3d9a0; `bh_art.h` untouched), so the difference is in the setup: TX1 drew from after_update, only once
    `hod.sprite_ready`, with layer "front", on a plain level with no custom enemy or host mod; W3 drew from "frame",
    from the stage's start, default layer, on a level with a recoloured custom zombie and charparts-w3-tester
    loaded. Split kit `work/wrex3_1213/kits/w3d_split.json` (`make_w3d_kit.py`, docstring maps each verdict to a
    cause): 8 labelled draw ways + TX1's own script as control; L1 plain level + Soma, L2 W3's level + host mod
    + Soma, L3 the same with W3 Tester.
  - **2026-12-13 17:27-17:32 (Reserve 409): cause found, not this route.** w3d_split (proxy 960995ce): every way
    and TX1 show in all three launches; W3b's observer right after on the same proxy: nothing. The difference is
    that W3b drew from the stage's first frame: a mod texture drawn before the art keeper's find vanishes for the stage
    (B-api-texture-early-draw, fixed, see KNOWN_BUGS_HISTORY.md). Drawn once ready, the quads (G) and the hod.draw
    reference (H) both show at 1x, 3x and 0.68x (both soft at 0.68x: screen-space draws still go through the world
    pass). Open until the user's look of G vs H (`w3d1_z1_screen.png`, `w3d1_z2_screen.png`), C-api-screen-quads-uv-zoom.
  - **Closed 2026-12-13 (Reserve 426):** the user's looks via coordinator 36: G vs H in `w3d1_z1_screen.png` /
    `w3d1_z2_screen.png` PASS, and W3b's per-zoom shots (w3b_z1..z3, proxy e892a33e) PASS with a note: a slightly
    odd render during the zoom change only, filed as B-api-screen-quads-zoom-transition.

## Fixed 2026-12-13: B-api-texture-find-not-ready (Reserve 426; C-api-texture-find-not-ready PASS)

- **B-api-texture-find-not-ready** (fixed 2026-12-13, Reserve 426, game-checked as a regression check; MAJOR risk, 2026-12-13, Opus max review of
  B-api-texture-early-draw's fix)
  - **Fix (RE from the recomp, 2026-12-13):** 823D2520 itself answers the readiness: it returns 1 ("still loading")
    unless the instance's file record is settled, and, once +12 holds the resource, while 823CCCE0(resource) returns 1:
    the palette (.col) object at +0x24 (823CEAE0), any page (.csr) object in +0x28[] (823CEBD0) or, unless byte +0x20
    is set, the file records at +0x5C / +0x64 not in state 0 / 5 / 7. Only when all are settled does it fill the
    resource's +0x60 / +0x68 (the texture and per-frame rect table 823D2648 draws with) and the palette object's +8, and return 0. The proxy
    read +12 and ignored the return. Now `bh_art.h` `art_resource` and `features.h` `behaviour_pal_of` take a
    resource only on a 0 return (the rule the game's own sprite instances wait on), so the art keeper's find and every
    draw route are ready by the engine's own test, not by a time margin. The mechanism of "hidden for the stage" stays
    unproven; a likely one: a draw before +0x60 / +0x68 are filled takes 823D2648's other route (823D17D0).
    Offline: `tests/harness/build_art.cmd` -> `out/test_bh_art.exe` 107/107 (a resource named but still loading is
    not found). Kit: `work/texbusy_1213/kits/texbusy.json` (C-api-texture-find-not-ready; 17:56 run FAIL, a kit
    fault, fixed; a regression check only: its level does not reach the timing window). Left alone:
    `nathan.h` `effect_palette` (p_wpf0, a base-game file, the legacy compiled Nathan) reads +12 the old way.
  The early-draw fix gates mod texture draws on the art keeper's find (`bh_art.h` `art_resource_found`), but the find
  is the same game lookup made on a 1 s / 5 s schedule: the lookup runs on a copy of the player's body instance, so
  823D2520's readiness step checks the body's file, not the mod sprite's, and the resource is named as soon as
  823CC0B0's parse maps it, when its page (.csr) and palette (.col) files are only queued. W3b was protected by a
  margin (parse ~0.4 s after the request, first look at 1 s); in a busy stage (OBJECT_HEAP.md §12.3, art found
  more than 4 s late) a look can land just after the parse with the pages still queued, and the texture would again stay
  invisible for the stage, now and then. Mechanism of "drawn early, hidden for the stage" unproven (likely 823D2648
  binding a page / palette that is not loaded yet and keeping it for the resource's life).
  - **Effect:** none seen yet; possible intermittent invisible mod textures in heavy stages.
  - **Next (Opus medium, RE):** gate on the engine's own readiness: the mod sprite's own file record and its page and
    palette records settled (states 0 / 5 / 7; `art_registry` already reads the opd's state), or 823D2520 run on a
    lookup instance whose +4 is the mod sprite object's file id; at least log those record states at the find.
    Also `behaviour_pal_of` (features.h, palette_of by name) still looks resources up without the gate. Kit: a busy
    level (many distinct enemy classes) with an ungated texture-drawing observer, and a second stage in one launch.
  - **Closed 2026-12-13:** texbusy rerun 18:15 on proxy 45f28adf PASS (C-api-texture-find-not-ready): mod textures
    turn ready and show with the gate. The timing window itself was not reproduced; the fix rests on the engine's
    own readiness rule (823D2520's answer), the one the game's sprites wait on.

## Fixed 2026-12-13: B-game-slow-unfocused (session "Game slow when unfocused", Reserve 456; game check owed: C-game-fps-unfocused)

- **B-game-slow-unfocused** (fixed 2026-12-13; found 2026-12-13 in game testing, reported by the user: "Game testing
  shows the game running slower when not in focus"; Wrex 0.6.0 + proxy, every Game-sense run)
  - **Cause [seen in code]:** Windows 11 throttles a process whose window is not in front. Once the window is covered
    or minimized its timeBeginPeriod(1) is ignored (IGNORE_TIMER_RESOLUTION), and a background process may get EcoQoS
    (EXECUTION_SPEED). The runtime paces the game with plain ::Sleep(1): the guest vblank thread (rexglue-sdk
    `src/graphics/graphics_system.cpp` "GPU VSync": MarkVblank, then `rex::thread::Sleep(1 ms)`) and every guest
    KeDelayExecutionThread (`src/system/xthread.cpp` XThread::Delay), which then wake in 15.6 ms steps. Ruled out: the
    SDK's focus handling only turns mouse and keyboard off (`mnk_input_driver.cpp`); presentation is decoupled from
    guest frames; nothing pauses on focus loss. Game-sense never takes focus, so every test game ran throttled.
  - **Fix:** the game process opts out of both kinds (SetProcessInformation(ProcessPowerThrottling), control
    EXECUTION_SPEED | IGNORE_TIMER_RESOLUTION, state 0; execution speed alone where Windows refuses the timer flag).
    Not a priority change. Proxy at boot: `tools/hodproxy/powerqos.h` (log line `power throttling: opted out ...`).
    Game-sense's launch for any game it starts: `tools/hodsense/hs_fps.py` optout, `hs_setup.py` `_power_optout`.
    `HOD_POWER_THROTTLE=default` leaves Windows' choice everywhere (the kit's "before" launch).
  - **Check:** kit `work/fps_unfocused_1213/kits/fps_unfocused.json` (new Game-sense step `fps S` + `window
    minimized`: frames a second from the stage clock, the window minimized without focus): L1 before, L2 57+ FPS
    minimized (C-game-fps-unfocused).
  - **Game check 2026-12-13 19:16 (GTC 12, proxy cbe057fe): PASS, but the slowdown did not reproduce [seen in game].**
    FU2 (fix): minimized 58.0 / 60.2 FPS, as is 60.1, process control 0x5 / state 0. FU1 (HOD_POWER_THROTTLE=default):
    minimized 60.1 FPS too, control 0 / state 0. Windows 11 drops the timer resolution only for a process that is
    hidden AND inaudible, and the test game plays sound, so the opt-out matters for a muted or silent game; the
    user's "slower when not in focus" may have another cause. Candidate [guess]: CPU contention (sessions' builds at
    100% CPU) plus Windows' foreground quantum boost, which favours the focused window over a background game.
  - **Closed 2026-12-13 as done with the shipped fix (e3813a3d):** not reproduced; user: "Dont worry about it" (via
    coordinator 38), so the CPU-contention candidate is not pursued.

## Fixed 2026-12-13: B-em-dlc-variant-colours (Reserve 408 + session "Fix B-em-dlc-variant-colours 2" = Reserve 420; C-em-dlc-variant-names PASS)

- **B-em-dlc-variant-colours** (fixed 2026-12-13: C-em-dlc-variant-names PASS, GTC 12 run work/hodsense_1206/runs/dlcspr_alone_20261213-185131; sessions R408 + "Fix B-em-dlc-variant-colours 2"; open
  2026-12-12, from B-em-variant-colours-not-applied, Reserve 282)
  - **Cause [seen in code + run logs, 2026-12-13]:** not a wrong drive. A DLC variant does load from its own package
    (the stand-in's first update 0x822510C8 prefixes the package's mount, kept at stand-in +0xF3B4, to the module's
    relative sprite path), but the resource cache keys files by bare name, so whoever loads `p_FCskl.opd` first in the
    stage wins. The first loader is the enemy's OWN shot preload (Opus max review 2026-12-13): DLL_FCskl's init
    (vt+4, 0x885115B0) queues a shot request (type 8 id 24, the bone) that the stand-in constructor drains at
    0x82250F78 through sub_8248A690 -> the registry preload sub_8248D998 -> sub_82486F58, BEFORE the stand-in's first
    update; that loads dllshotFCbone's resources (`p_FCskl`, `p_FCcommon`) from the official package. GTC 7's log
    l.792-797 (`DLC09:` p_FCskl, p_FCcommon, then `skill\UY0a` = dllshotFCaxe's, from the stage's FCaxe clone) fits
    exactly; the earlier "Soma's equipped soul" reading does not explain UY0a. So every recoloured variant of a base
    whose init preloads a shot naming the base's main .opd drew stock even ALONE: FCskl, PSberrigan, PSfishh,
    PSgaibon, PSukobach, Region, Ryukotsu (scan of the module images); the R. Zombie has no such preload (W1b's peach
    zombie fits). A soul shot would win the same race (a stock copy beside the variant crashes v0.6.0 instead:
    B-em-dlc-stock-beside-variant).
  - **Fix (game-checked 2026-12-13, D1a PASS: the game log opens Origins' `DLC09:` p_FCskl first, then
    `DLC15:\data\enemy\DLL_FCskl\5kfcskl`; the variant drew red):** `customenemies.dlc_sprite_set` also writes the recoloured main set under names of its
    own (package + slot code, same length); `enemyproxy` lists it as `dlcopd <game name> <folder> <stock> <own>` in
    hodmods/baseclones.txt and places the proxy best effort; the proxy (`hodproxy/dlcspr.h`, hooks on 0x822510C8 and
    0x8225BF80) swaps the main .opd's name in the variant's own loads (only paths with a drive: the package's
    mount). It does not care who loaded the stock name first. Without the proxy it draws as before. Owed:
    C-em-dlc-variant-names (kit dlcspr_alone.json D1a: the red variant alone; the stock + variant kit D1 crashed for
    B-em-dlc-stock-beside-variant). Limits: only the main set (the parts the
    module flags for the mount) gets own names; the variant's SHOTS (preloaded from the official package) and
    Legion's spawned objects (loaded through direct calls 0x82259888 -> 0x823D2280, which neither hook sees) keep
    the stock look, as before the fix.
  A DLC enemy's variant (no module) draws with the official DLC's sprite files in the game: GTC 7's run log shows the
  two FCskl variants' sprites opened from `DLC09:` (Origins) and never from the level's package (`DLC15:`). The module
  is shared by its lower-cased name and its data holds the literal `DLL_FCskl` (stored at obj+0x38), so its sprite
  drive is most likely found from that name (not confirmed in the exe). So the level's per-folder colours
  (`enemy_art`, the Custom enemies dialog's colours on a DLC variant) never show. Quick variants now refuse colours on
  a DLC variant and default to an own module (fixed under B-em-variant-colours-not-applied).
  - **Effect:** recoloured DLC variants placed through the Level Editor look stock in the game.
  - **Next:** confirm the drive source in the exe (who reads obj+0x38 / the `+92` map for DLC sprite paths); then
    either refuse colours on DLC variants in the Level Editor too, or make a recoloured DLC variant an own module.
  - **2026-12-13 (session "Fix 3 Wrex bugs"): likely not a new bug but the known limit.** `docs/research/ENEMY_DLLS.md`
    §5.1 / §5.4 (game checks 2026-11): a variant's sprites come from the drive its shared module was *first* loaded from
    in that stage; with only variants in the stage they drew from the package, recoloured (pink zombies, axe armours),
    while a custom skeleton drew from Origins' files in every test (the save's Soma "R. Skeleton" soul, the likely early
    loader). GTC 7's pair was DLL_FCskl, so `DLC09:` fits that limit. The Level Editor already says so in its colours
    note (the original enemy or a soul a player brings loads first). No code change until the game says which: check
    C-em-dlc-variant-alone (kit `work/wrex3_1213/kits/wrex3_batch.json` W1: an R. Zombie variant alone, hue +120). PASS
    -> close this as the known limit (and consider lifting the quick-variant refusal for bases with no soul loader);
    FAIL -> the original Next above (refuse in the Level Editor, or a recoloured DLC variant becomes an own module).
  - **2026-12-13 GTC 12 run 03:13 (W1 user LOOK FAIL "normal colors"): a kit fault, not a game result** (Reserve 367,
    Opus max review). The shot `w1_zombie` holds no zombie: an R. Zombie stays buried until a player is within 128 px
    (`docs/research/ai_copies/DLL_FCzombi.md`), the player stopped 132 px away; the figure judged was the player. The
    kit also asked for the wrong colour: the STOCK R. Zombie is lavender, hue +120 is PEACH / ORANGE. The same run's
    `w3_z2` shows the risen variant peach, sprites from `DLC16:` (the package) - likely a PASS
    (`tools/hodsense/shots/w1_evidence_z2_zombie.png`: shot, tint removed, stock and +120 renders). Rerun:
    `work/wrex3_1213/kits/wrex3b_rerun.json` W1b (`make_wrex3b_kit.py`).


## Fixed 2026-12-13: B-em-dlc-stock-beside-variant (T-proxy-dlc-module-reuse; C-proxy-dlc-module-reuse PASS)

- **B-em-dlc-stock-beside-variant** (fixed 2026-12-13, C-proxy-dlc-module-reuse PASS; found by GTC 12's run dlcspr_20261213-182052,
  cause by its Opus max review work/gtc12/dlcspr_review.md)
  On Wrexxial v0.6.0 a stage with an official DLC enemy (e.g. stock DLL_FCskl from Origins) and a plain copy of it
  (a DLC variant: a byte copy of the module under a case-flipped name, in the level's package) crashes the game.
  - **Cause [seen in code + log]:** the two module paths are on different drives (`\Device\Content\11` vs
    `\Content\17`), so `XexLoadImage`'s `GetModule` does not reuse the loaded module; `LoadUserModule` runs
    `LoadFromFile` (AllocFixed at 0x88500000 succeeds on the live range, memset 0, decompress) BEFORE its duplicate
    check, so the live module's .data is reset (its allocator globals 0x885313E4/E8 back to 0), then the load is
    refused. The original's init (vt+8 via the stand-in's first update) grows its parts vector with no allocator and
    writes to guest 0x2A. Any proxy, or none. Dojutsu reused the module (ENEMY_DLLS §5.2). Two copies of one base
    from one package are fine (their paths match). Official names a stock enemy spawns itself are not covered by
    the guard yet.
  - **Guard (tools, untested in game):** `customenemies._stock_beside_variant` refuses a level (check_project:
    the editor's placed names; finalize: the set files) that places the official base of a plain copy, asking to
    make the copy a clone (its own module at its own address, unaffected).
  - **Full fix (built 2026-12-13, T-proxy-dlc-module-reuse; tested offline, game check owed C-proxy-dlc-module-reuse,
    kit `work/dlcreuse_1213/kits/dlcreuse.json`):** the HoD proxy's `dlc-module-reuse` (on without HOD_FEATURES;
    `tools/hodproxy/dlcreuse.h`, features.h `dlcmod`; design `DLC_MODULE_REUSE_DESIGN.md`) hooks the load wrappers
    0x826565F0 / 0x826565A8 and the unload wrapper 0x82656530 and points a second drive's load of an already-loaded
    official `dll\enemy` module at the first path (ref-counted), so the runtime reuses it. The guard now lets such
    a level through when the tools' proxy has the feature (`customenemies.proxy_reuses_dlc_modules`). Game-checked PASS 2026-12-13 (GTC 12 run work/hodsense_1206/runs/dlcreuse_20261213-193552, proxy bca9a858: no crash, no refusal, both modules reused, slot freed once per launch).

## Fixed 2026-12-13: B-em-resist-status-labels

- **B-em-resist-status-labels** (fixed 2026-12-13, labels only; found by GTC 12's Opus max review work/gtc12/fill_review3.md §5): the Level Editor, Enemy Maker, `customenemies.ELEMENTS` and ENEMY_DLLS.md §5.3 named the last three resistances (record +0x40/+0x42/+0x44) poison, curse, stone; the game tests curse 0x2000 against +0x40, stone 0x8000 against +0x42 and poison 0x4000 against +0x44 (`82227B70`; ST5 and the poison check). Now curse, stone, poison; the saved byte layout (11 s16 at +0x30, by index) was always right, so saved files are unchanged on disk, but an author's earlier "Poison" value (index 8) now shows as Curse, "Curse" (9) as Stone, "Stone" (10) as Poison. The three signs are unchecked in the game.

## Fixed 2026-12-13: B-strike-submit-race (session "Proxy strike submit race", Reserve 473; C-proxy-strike-first-try PASS)

- **B-strike-submit-race** (fixed 2026-12-13, C-proxy-strike-first-try PASS: GTC 13 run work/hodsense_1206/runs/api_0100_strike_first_try_20261213-201357, proxy bc33add6, 10/10 strikes on the first try; MAJOR for behaviour mods; found by GTC 12 in the 0.10.0 fill_stone
  runs, `work/gtc12/fill_review4.md`, run `api_0100_fill_stone_20261213-195645`)
  A target strike (`hod.strike{target = e}`) landed only about 35-45% per try. Cause (static reading of the v0.6.0
  recomp; `SHOT_MODULE_CONTRACT.md` §7 q1, `ENEMY_AI.md`): the strike has one contact frame and was aimed and submitted
  in its prepare (vt+0x1C), which runs in the parallel scheduler channel +0x24. Each enemy's collision query (823C5098,
  at the end of its own +0x1C think) runs in that channel too, so an enemy whose query ran first never saw the strike.
  The game's own colliders submit in vt+0x10 (82482128 -> vt+0x78), on the serial channel +0x20 that comes first.
  - **Fix:** a target strike's vtable copy gets a third thunk at +0x10 (`behaviour_strike_step`, features.h). It runs
    the game's own +0x10, then the aim and the submit, before every enemy query. The prepare keeps the old submit only
    when that thunk is missing.
  - **Not covered:** a strike without a target (and area strikes) still submits from the player's own job when made
    (channel +0x24 too). Players' jobs usually run first, but that is not guaranteed: watch item, no misses seen.
  - **Check:** `C-proxy-strike-first-try` PASS (fill_stone FS1, kit `strike_first_try.json`: 10 `FST touched X try 1 via target`, no retry, no miss; before the fix about 4 in 10 landed). Fix commit 5ec9aadf.

## Fixed 2026-12-13: B-api-enemy-fill-death (Reserve 475's fix b52f3f14 + a6646b6a; C-api-enemy-fill PASS)

- **B-api-enemy-fill-death** (fixed 2026-12-13, C-api-enemy-fill PASS: machine checks GTC 13 + the user's LOOK "fill look PASS" on run work/hodsense_1206/runs/api_0100_fill_stone_20261213-202643 (deathB frames: the collapse stays in the fill colour and fades); Reserve 475; found by GTC 12, LOOK FAIL of fill_stone check 2,
  run `api_0100_fill_stone_20261213-195645`, shots `look_B.png`, `death_B.png`)
  A Skeleton filled green by `hod.enemy_fill` drew its death collapse in its normal colours from the kill frame on.
  Cause (static RE of the v0.6.0 image; spec v0.72 "Death pieces"): the enemy and its handle live through the death,
  but its death sprite's cells are drawn one by one (`82241BA0` -> the class's vt+0xA8 `822483F8` -> part vt+0x18 -> the one-cell draw `823D5008`;
  the animated parts also via `823D5BE8`), which the fill's `823D2648` hook never sees.
  - **Fix:** the same fill on `823D5008` and `823D5BE8` (features.h `behaviour_fill_cell_draw`; colour in r10), only
    when a mod names `enemy_fill`. Each cell's own alpha is kept, so the pieces fade.
  - **Check:** `C-api-enemy-fill` check 2 (fill_stone kit, B's death step).
