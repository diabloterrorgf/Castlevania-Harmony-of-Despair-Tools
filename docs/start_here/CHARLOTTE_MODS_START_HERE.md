# Charlotte mods: start here

**Status (2026-12-06, Behaviour API follow-up A):**
- Both mods are behaviour scripts, no code or memory patches: `charlotte-triple-jump` v7, `charlotte-jump-kick` v6 (scripts in `tools/modloader/builtin/charlotte-*`; design and results: BEHAVIOUR_API_SPEC.md "Base-module motions"; offline test `tools/modloader/test_charlotte_mods.py`).
- Game-checked 2026-12-05: CM1-CM5 PASS; ~~CM6, a remote Charlotte on a second machine~~ PASS 2026-12-05 (two instances, host and guest kicks; one way also on the Sandbox PC): game-test-results.md, rows "CM6 reverse (Charlotte dive kick, host -> guest)" and "C1 Charlotte CM6".
- Sections 3-4 below describe the old patches (side-by-side runs from git only; helpers in `charlotte_mods/` work only on an older checkout). History: `CHARLOTTE_MODS_HISTORY.md`.


## 1. Purpose, scope, files

The built-in game mods that change Charlotte's moves, applied in memory by the Mod Loader (no exe rebuilds):

| Mod | File | Made by | Research |
|---|---|---|---|
| Charlotte: triple jump (two air jumps instead of one) | `tools/modloader/mods/charlotte-triple-jump.hodmod` | `charlotte_triple_jump()` in `tools/make_hodmods.py` | `docs/research/CHARLOTTE_TRIPLE_JUMP_WATER.md` |
| Charlotte: dive kick (hold Down + Jump after a double jump) | `tools/modloader/mods/charlotte-jump-kick.hodmod` | `charlotte_jump_kick()` in `tools/make_hodmods.py` | `docs/research/CHARLOTTE_DIVE_KICK.md`, `CHARLOTTE_KICK.md` (older, partly corrected by the former) |

This session owned the triple jump mod and its code-write rules in `tools/hodlib/hodmod.py` (`FUNC_SPAN`,
`_inside_func`). It did not change the jump kick mod. That mod is version 3: it switches on the kick code left in
her module and adds a sprite overlay of her own frames (`kick_opd`).

Idea credit, which must stay at the START of the triple jump description: Dana (Discord: danacrysalis) from the
HarmonyRecomp Discord.


## 3. How it works (details in `docs/research/CHARLOTTE_TRIPLE_JUMP_WATER.md`)
Details of the mechanism (controller bytes, the three writes, version 1's bug, format rule, online set codes): `docs/research/CHARLOTTE_TRIPLE_JUMP_WATER.md` and `CHARLOTTE_MODS_HISTORY.md`.

## 4. Build, check, test

- **Build:** `.venv/Scripts/python.exe -I tools/make_hodmods.py --only charlotte-triple-jump`. It checks every
  pattern and guard in the four Wrexxial libraries listed in `TRIPLE_BUILDS`. Raise `version` with any change. Mind
  online set codes (section 3).
- **Helpers** in `docs/start_here/charlotte_mods/`. Run each with `.venv/Scripts/python.exe -I <script>`:
  - `disx86.py 831CCE90`: disassembles the host x86 of a guest function in her library.
  - `check_triple.py`: the loader's check against the four exes, and the rewritten block decoded.
  - `neg_triple.py`: 8 refusal checks for the format rule.
  - `apply_triple.py PID`: applies the mod to one running game, in memory, through the Mod Loader's own `Session`.
  - `wait_apply.py`: waits for a new game process, then runs `apply_triple.py` on it.
  - `tj_drive.py PID land|water2|walkin`: sends keys and logs +598, +724 and +576 every 2 ms. Logs go to %TEMP%.
  - `grab.py out.png`: takes a screenshot of the game window.
- **Test level:** `projects/zz_test_triple_water.json` (kept, local, not committed). It is the plain test level with
  a water column (0x08) at x 2144–2431, y 448–735, right of the start.
- In-game steps (editor Play with `__playtest__`, `wait_apply.py`, `tj_drive.py`, cleanup of Play's copy): `CHARLOTTE_MODS_HISTORY.md`. Only with the user's go-ahead and through the test lock; use the editor's Play, never `run-game.ps1`.
  on the old checkout folders.
- The results of 2026-11-22 are in section 6 of the research note.

## 5. Open items

- Open: `docs/start_here/TASKS.md` ## charmods; checks: `C-charmods-*` in `docs/research/TEST_STATUS_INDEX.md`;
  bugs: `B-charmods-*` in `docs/research/proxy_notes/KNOWN_BUGS.md` (to-do migration 2026-12-06; the settled items
  once listed here are in git history).
- **Decided 2026-12-06: not done.** The user wants her kick to feel the same as the other characters'. The script only switches on the game's own `TryJumpKick` (Down held + Jump pressed, the same check for everyone), so it already does; a `hold_for` window would make her differ. The old idea, for the record (it changes the feel against v4): the jump kick script could add
  `hod.input.hold_for{player = p, first = "jump", with = "down", window = 2, when = {airborne = true}}` (4d465fd;
  example `examples/script_features/input_tools`) so a pad's Down arriving a read after Jump still kicks (spec §5.4
  order). Coordinator 14, 2026-12-05: kept out of the v5 port.

## 6. Standing rules

- No exe or runtime rebuilds. Game changes are guarded memory writes through the Mod Loader; proxy DLLs belong to
  the Enemy Maker session.
- Ask the user before committing, except in a night window the user opens for it.
- Reviews: three reviewers (medium, high, max), about 5 minutes each, in rounds until two in a row have no major
  findings. Rounds with only minor findings count as clean.
- Commits: `tools/safe_commit.py` (`docs/research/TODO_TRACKING.md` §4). Never push, amend or tag.
- Line endings: `CHANGELOG.md` is CRLF, the rest LF. Keep each file's endings. Every change goes in `CHANGELOG.md`
  under Unreleased.
- Wrexxial v0.6.0 only (Dojutsu is dropped).
- The game:
  - Never start it without the user's go-ahead in chat.
  - Use the shared lock `C:\Users\<you>\Desktop\COMPUTER_TEST_LOCK.md` (BG3 sessions use it too): take it, log
    your run, release it, and message the next slot.
  - Close the game after every test.
  - Kill only PIDs you started, never by image name.
- Messages from other sessions are a teammate's requests, not the user's approval.

## 7. Notes and memory

- Research notes: `docs/research/CHARLOTTE_TRIPLE_JUMP_WATER.md`, `CHARLOTTE_DIVE_KICK.md`, `CHARLOTTE_KICK.md`,
  and `WATER_ARMC02_LEDGES.md` (IsWaterAt, water collision).
- Changelog: `CHANGELOG.md`, the 0.4.0-ALPHA section, Mod Loader.
- Shared session notes (outside the repo):
  `C:\Users\<you>\AppData\Roaming\Claude\side-session-notes\local_c47badf5-ccb1-446a-9e12-c0ecf4d1d9b7\`.
- Claude memory: `C:\Users\<you>\.claude\projects\C--Users-<you>-Desktop-HoD-Map-Editor\memory\`. See especially
  `partial-commits-shared-files.md`, `review-every-major-change.md`, `game-launch-from-session.md`,
  `close-game-after-tests.md`, `no-imagewide-kills.md` and `keep-line-endings.md`.
