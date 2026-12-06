# Level editor: history

## Moved from START_HERE 2026-12-05

**2026-12-03, boss rules (not tried in game):** per-placement "Target tag" / "Must be beaten" and Level settings "More
boss rooms"; the proxy's engine kind `boss_rules` (hub `boss-rules`). `docs/research/MULTI_BOSS.md` (status, design,
owed game checks).

## 2. Current state (2026-11-22)

- Released as **0.4.0-ALPHA** (`268ccfd`, rebuilt since; `dist/HoD-Editor-0.4.0-ALPHA.zip` / `.7z`). Contains:
  - **Hard-mode enemy strength** (`016aa53`): the six strength floats per difficulty, editable in Level settings;
    Make Hard from Normal; On Hard / On Normal row in an enemy's settings; level check warning.
  - **Extended collision** (`49430b2` + `be23f88` + `cf07097`; tested flag in `a6531e0`; proxy part `99812ac` by
    the Enemy Maker session; shared files in `a0f102a`).
  - Earlier: Charlotte triple jump (`7bf4bc9`), 0.3.1 (`957162d`), line-ending fix (`e64e1e0`).
- Uncommitted (left on purpose): `projects/ch1_remake.json` (the user's), `projects/test_level.json` edits,
  `tilesets/collision_shapes/` (coloured tiles over each Extended collision block, made for the user's visual check),
  this file and `docs/start_here/level_editor_scripts/` (the main session commits start-here files).

- UUID follow-ups (2026-11-30): `same_level_as` keyed by uuid, D3 on restored drafts, Save as copy clears the
  original's draft, a chapter missing its mod enemies' `needs_hodmods` is refused at scan: all done.

- Survival layer (2026-11-29): `survival` / `survival_hard` placements, built as the package's Survival set files
  (`survivalarena.py`, `docs/research/SURVIVAL_STAGES.md` 6); Mod Loader arena picker. Offline-tested
  (`test_survivallayer.py`), not tried in the game yet.
- Music zones (2026-12-02): layer 9 in the editor (`project.music_zones`, `tools/hodlib/musiczones.py`), the
  built-in game mod `music-zones` (a Lua behaviour mod; the Mod Loader writes its `zones` data at Start) and the
  proxy's `hod.music` / `hod.music_now` / `hod.stage` (`docs/research/MUSIC_SWITCH.md`). Offline-tested
  (`tools/hodlib/test_musiczones.py`, suite `musiczones.js`, test_bh_game); the game checks owed are in that doc.

## Status block replaced 2026-12-06 (kept word for word)

**Status (HEAD 2026-12-05):** the editor, Extended collision, Hard-mode strength, survival layer, music zones and boss rules
are built and offline-tested; boss rules have game-test rows in `enemy_maker_scripts/game-test-results.md` (2026-12-03/04).
Last release line: 0.7.3-SUPERALPHA (published 2026-12-04); work since is under `## Unreleased` in CHANGELOG.md.
Open: two-player online for Extended collision, the survival-layer game check, (music zones: version 3, whole-body trigger, game-checked 2026-12-05; see `MUSIC_SWITCH.md`).

ROM tiles (2026-12-05): tilesets and a far background from the player's own DoS/AoS ROMs, recipe-only in levels, packs and chapters; see `docs/research/ROM_TILES.md`.
