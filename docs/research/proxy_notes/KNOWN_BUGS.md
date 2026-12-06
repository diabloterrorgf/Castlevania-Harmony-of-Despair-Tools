# Known bugs (current list)

**Status 2026-12-06:** this is the one list of open bugs and accepted limits carried from older releases, plus the
HoD proxy and Mod Loader items, and the owed checks that were listed only in research docs. Every item from the
0.5.0-0.8.0 lists, release drafts, old hand-overs and research "owed" sections was checked at 8cbbef5a-ae16ba27: fixed
and obsolete ones, with how we know, are in `KNOWN_BUGS_HISTORY.md` next to this file. Area lists are linked at the
end.
Add a new bug here with the date and where it was first seen; when one is fixed, move it to the history file.

## Open

- None carried from old releases (2026-12-06). Add new ones here.

## Accepted limits

- **Mod Loader: a Start waits at most 180 minutes for a build**, then drops with "press Start again"
  (`START_WAIT_MAX`, bd256f47; was 90 minutes in 0.5.0). The page's Cancel ends a wait at any time.
- **Mod Loader: about 15 rarely used `mlscv` symbols** (∞ ≠ ≤ ≥ ...) move cells and lose a little smoothing
  (from `docs/start_here/RELEASES_START_HERE.md` "Known minors").

- **HoD proxy: the hooks 8238F070, 8238F0A8 (enemy-switch groups) and 823AF7D0 (warp mirror messages) share the
  feature ids `boss-rules` / `gimmick-tags`** (`tools/hodproxy/features.h`): a player build whose decoder refused one
  would also turn off 0.7.0's boss tags and hidden warps. Unlikely (the 2026-12-02 player log shows all prologues
  decode). From the 0.7.3 release review.
- **Online: abilities granted mid-stage show on other players' screens only at the game's next send** (visual only;
  0.7.3 release review).

## Open design items (need a decision or a design, not a fix)

- **Plan Q5:** move `modules.txt` and the clone libraries out of `<exe>\hodmods\` (HoD proxy owner note,
  2026-11-22; never done).
- **The item icon-sheet merge as a Lua/WebAssembly capability** (user: "make sure the new LUA/WebAssembly version can
  and does it"; given to the behaviour API sessions, not re-checked 2026-12-06).
- **"Any enemy as the boss"** research: started 2026-12-06 (user's go-ahead; `EDITOR_MUSIC_AND_PLAY_START_HERE.md`).
  Charlotte's `hold_for` kick: decided no (user, 2026-12-06: same feel as the other characters; it already is).

## Watch items (no bug seen)

- **HoD proxy: the collision lock.** The Shield Rod deadlock was fixed in 33dcef45 (bounded waits) and 27107d27
  (port removed); the static re-check at 2a37a230 found no other cycle (`work/collision_lock_1206/FINDINGS.md`,
  `COLLISION_LOCK_ANALYSIS.md`). If a player's `hodproxy.log` shows "the collision lock was held 20 ms", a holder was
  stuck and the game slowed down instead of hanging: report that line's thread id.

## Untested carried from old releases (rows in `docs/research/TEST_STATUS_INDEX.md`)

- 0.5.5: a clone build from a packaged install under a Windows user name longer than 8 characters.
- 0.5.2: the `font-glyphs` arrows on screen (the `sotn-card-icon` part passed in the game).
- 0.7.x online items: two players on two PCs (`RELEASES_START_HERE.md` status, `work/two_pc_1206/PLAN.md`).

## Owed checks listed only in research docs (found 2026-12-06; in no test list before)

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

## Other open lists (by area)

- Untested features: `docs/research/TEST_STATUS_INDEX.md`; owed game tests:
  `docs/start_here/enemy_maker_scripts/owed-game-tests.md`.
- Enemy Maker: `docs/start_here/ENEMY_MAKER_START_HERE.md` §5 "Open items, known issues, decisions".
- Level Editor: `docs/start_here/LEVEL_EDITOR_START_HERE.md` "Known limits (accepted)".
- Music packs: `docs/start_here/MUSIC_PACKS_START_HERE.md` §5 "Open items, known issues, decisions".
- HoD proxy and behaviour engine: `docs/start_here/HOD_PROXY_START_HERE.md` §5 "Open items and next steps" and §8.
