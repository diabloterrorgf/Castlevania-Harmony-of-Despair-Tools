# Editor music reinstalls and Play's game-mod start: start here

Status, 2026-12-05 (checked on HEAD 828b96d): the fixes are all on main (released from 0.5.0 on): 66a796e (save music), ec44f1e (Play's game-mod start),
cf9b348 (XMA imports), 82a0cf8 (re-exported levels replace the older export), 3022e5a (Cerberus boss-music flag).
Game-tested 2026-12-05 (PASS: save music after a reinstall, the Mod Loader's "to update", Play's game-mod start, an XMA import as stage music; game-test-results.md "Editor music reinstalls and Play's game-mod start"). The Cerberus boss-music fix is obsolete (CotM enemies are no longer shipped).
Read `LEVEL_EDITOR_START_HERE.md` and `MUSIC_PACKS_START_HERE.md` for the areas around them; the entry point is `MAIN_COORDINATOR_START_HERE.md`.

History: EDITOR_MUSIC_AND_PLAY_HISTORY.md (everything moved out of this file, word for word). 

## 1. Music that didn't change after Install (66a796e)

**Cause 1: the game's save remembers each chapter's music.** In `savedata.dat` (15,104 bytes, no checksum, big-endian):

| What | Offset | Notes |
|---|---|---|
| Music keys | `13520 + 12*ch + 4*slot` (u32) | slot 0 stage, 1 boss, 2 extra |
| Flags | `13913 + 3*ch + slot` (u8) | 1 once the key is written |

- Chapters 1-32 fit without overlap. These are the same offsets as `modloader.clear_chapters` (`SAVE_MUSIC`,
  `SAVE_MUSIC_SET`), which was game-tested.
- **A key is FNV-1 of the cue name** (basis 0x811C9DC5, multiply by 0x01000193, then XOR the byte; 0 for no cue). The
  game does this in `sub_825BFF28` (called by `sub_825992C0`), in `external/Harmony-of-Despair/generated/default`.
- **Stage start** (`sub_82593438`): a non-zero saved key is used instead of the stage def's cue.
- **`sub_823F27A8`** writes the stage's own key and sets the flag when the flag is 0, the key is 0 or the key names
  no track in the game. Otherwise it keeps the saved key. With force=1 (`sub_823F28C8`, the music menu) it always
  writes.
- **Who calls it:** `sub_823EF8F0`, the online profile message, and the music menu. In ordinary offline play every
  save here had all keys at 0. So the bug shows after the player has used the music menu or played online.
- After that, a chapter keeps the old music for as long as a track of that name exists anywhere in the game: a
  shipped track such as the editor's default `BGM_1_1`, a music pack's, or another level's.

**Fix:**
- **`tools/hodlib/savemusic.py`:**
  - `cue_key`, `chapter_music(content_dir)` (it reads only `HoDMod_NN` / `HoDEditor_NN` folders with their own
    `stageNN_def.dat`), `save_files`, `stale_slots`, `refresh`, `refresh_note`.
  - After an install, every saved key of the installed chapters that isn't the chapter's current music is cleared
    (key 0, flag 0), with a backup first.
  - This also frees saves already stuck on old music. It resets a music-menu pick for that chapter, which can't be
    told apart from a stale key: accepted.
- **Hooks:**
  - `build_package.build()` (Play and direct installs; backups in `work/save_backups`).
  - `modloader.install()` and `apply_plan()`; their backups go in `loader_data/save_backups`.

**Test:** `tools/hodlib/test_savemusic.py` (39 checks; 10 fail with the fix turned off). It runs the editor's

## 2. Play's game-mod start and plain mods (ec44f1e)
**Plain-mod rule:** `hodmods.Mods.plain_of(p, plan, code)`. A mod is plain only when all of these hold:
- it has files to write;
- every overlay replaces an existing base-game file: not `new`, not `dlc:NN/...`, not a dlc module, and its build
  kind is not in `RESOURCE_RECIPES`;
- its plan has no `features`, `early`, `early_lib`, `modules` or `feature_data`;
- it has no `packages` and no `character`;
- it has no code (`CODE & needs`).

None of the 9 built-in mods is plain. `scan()` puts `needs_start` on every entry (not plain), and the page shows the
note "Works only when the game is started from the Mod Loader's Start or the level editor's Play".

**On disk:** when `redirects_ready()`, `sync_files(..., mods=)` uses `disk_stack()`.
- A file that only plain mods change goes on disk with a backup, as in 0.4.
- A file shared with a non-plain mod is rebuilt by a second `scan(cfg, saved)` with the non-plain mods off.
- The redirect table (`write_redirects`) still holds the full stack, so starts from the tools get every mod.

**Start setup:**
- `modloader.start_setup(cfg, check_needs=True)` is the game-mod part of a start: `before_start`, chapter needs,
  `_proxy_features`, `redirects.keep` and the proxy sync, and the hub feature data.
  - It returns `{act, env, feats, off, also}`.
  - `start_env(env_add, base)` removes the old game-mod variables (FEATURES values, `HOD_REDIRECTS`, the hub
    variables) and adds this start's.

- **Play:** `server.play_mod_start()` runs only when the Mod Loader is set to the same game exe as Play.

## Open tasks

- Open: `docs/start_here/TASKS.md` ## editor; checks: `C-editor-*` and `C-music-*` in
  `docs/research/TEST_STATUS_INDEX.md`; bugs: `B-editor-*` in `docs/research/proxy_notes/KNOWN_BUGS.md`.
- Game tests: done 2026-12-05 (all PASS; Nathan / CotM / glyphs replaced by built-in start-only mods, as those ports are no longer shipped; Cerberus obsolete).
- "Any enemy as the boss": research 0ac0f88c (`docs/research/ANY_ENEMY_BOSS.md`), built 12948e06; its game checks are `C-editor-boss-exe-copy` and `C-editor-stage-boss-any`.
- The minor follow-ups, release builds (0.5.3, 0.5.4) and the XMA / re-export details are in the history file; `RELEASES_START_HERE.md` has the release list.
