# Editor music reinstalls and Play's game-mod start: history

## Moved from START_HERE 2026-12-05

The full text of this start-here file as it stood on HEAD before the 2026-12-05 trim, unchanged.

# Editor music reinstalls and Play's game-mod start: start here

Handover for a session that picks up two fixes made on 2026-11-25 by a side session of the main session, for
**0.5.0-SUPERALPHA** (built from main). Both are committed on main and neither has been game-tested.

- `66a796e`: a reinstalled level plays its new music (the save's per-chapter music, and Mod Loader updates).
- `ec44f1e`: the editor's Play gets the Mod Loader's start setup, and plain game mods are written into the game again.

Read `LEVEL_EDITOR_START_HERE.md` and `MUSIC_PACKS_START_HERE.md` for the areas around them.

Later work (2026-11-26), in §5-6: the Level Editor's XMA imports (`cf9b348`), re-exported levels replacing their older
export in the Mod Loader (`82a0cf8`), the CotM Cerberus boss-music fix (`3022e5a`), releases 0.5.3 and 0.5.4, and the
open tasks. The project's entry point is `docs/start_here/MAIN_COORDINATOR_START_HERE.md`.

## 1. Music that didn't change after Install (66a796e)

**Player's report (0.4.1-ALPHA):** music imported into a chapter "permanently set to that chapter number": changes
didn't take effect on reinstall, even with a new package number. Only another chapter number helped.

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

**Cause 2: Mod Loader plans skipped re-made files.** `apply_plan` never reinstalled a chapter whose `.hodchapter` was
made again at the same package and chapter.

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
- **"To update" in the Mod Loader:**
  - `state()` marks an installed entry `replaced` (`_update_ready`) when its file's `pack_hash` differs from the
    installed `mod.json` `pack_sha256`. A file that brings enemy modules never agreed to is left out.
  - `loader.js` shows "to update" and sends the plan. `apply_plan` reinstalls it at the same numbers.
  - An update that fails a placement check is skipped with a warning; it never fails the whole plan.

**Test:** `tools/hodlib/test_savemusic.py` (39 checks; 10 fail with the fix turned off). It runs the editor's
`install_level`, the Mod Loader's `apply_plan` and Play's `build()` on a throwaway level in a temp DLC folder. The
offline repro behind it showed that the editor's own Install already handled changed music; the Mod Loader's
same-numbers plan didn't.

## 2. Play's game-mod start and plain mods (ec44f1e)

**Problem:** from baa9a52 the release proxy carries the redirects and the feature hub, so `redirects_ready()` is true
for everyone.
- `sync_files` then kept every mod's files off the disk, so plain data/ mods ran stock from Steam or a shortcut.
- The editor's Play set none of the start variables, so levels needing Nathan, CotM enemies or glyphs ran without them.

**The user's choice, verbatim:** "Play works, simple mods everywhere (Recommended)".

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
  - `launch_game` uses both; its Start-wait path (cvhdmods-plan's d0b2349) is unchanged.
- **Play:** `server.play_mod_start()` runs only when the Mod Loader is set to the same game exe as Play.
  1. Under `ml.LOCK`, it closes a running game so that `after_start` follows the new one.
  2. It refuses while a mod is still making its files, or while game-mod packages can't be synced.
  3. It runs `start_setup(check_needs=False)`: Play checks its own level's needs with `game_mod_need_problem`.
  4. `/api/play` writes `work/play_start_env.json`, passes `--start-env`, and calls `HODMODS.after_start` after
     starting `play_chapter`.
  5. `play_chapter.play_fast` removes the old variables and applies the file's. `HOD_COLLSHAPES` stays Play's own
     choice.

**Test:** `tools/modloader/test_play_start.py` (37 checks). It covers a real plain mod on disk with and without
redirects, the `plain_of` rules, `disk_stack` with a mixed file, `start_setup` / `start_env`, `play_mod_start` and
`play_chapter --start-env`.

Also run, all passing at commit time: `test_start_wait.py`, `test_shieldrod_mod.py` ("the game's folders are
unchanged"), `test_familiars_mod.py`, `test_hubfeatures.py`, `test_modpackage.py`, `test_music.py`,
`test_longdlcnames.py`, `test_savemusic.py`.

## 3. Not game-tested

1. **Save music:** use the music menu (or go online) on a chapter, change the level's music, Install, and check that
   the new track plays.
2. **Mod Loader "to update":** export a level again, and check that Install updates it and that its music changes in
   the game.
3. **Play with Nathan, the CotM / Catacombs enemies or the glyphs on:** the level starts with them.
4. ~~A plain data/ mod on, game started from Steam or a shortcut: the mod's change shows.~~ Dropped 2026-12-01: mods
   never change game files now (user rule), so a Steam/shortcut start runs the stock game; see
   side-session-notes `runner_check_no_inplace_writes.md`.

## 4. Minor follow-ups (accepted, not done)

- **A start with only plain mods still writes a redirect table**, so it needs the proxy next to the game. On a build
  the proxy can't run, Start (as before) and now Play are refused. A fix would write redirects only when an active
  mod has `needs_start`.
- **Play's busy check** sees only the editor process's resource jobs, not the Mod Loader process's. The editor's first
  scan may also sweep a `.partial` extraction the other process is writing; that extraction then has to run again.
- ~~Play refuses while a game mod's host library is built~~ and ~~`hodmod_packages_sync` runs on each Play~~: done
  2026-11-30 (`server.play_mod_start`: waits up to 10 min; syncs only when dirty, differing or the last try failed).
- ~~Left for later~~: done 2026-11-30: a failed plan's save note is now part of its message (`apply_plan`'s except
  runs `savemusic.refresh_note` first); `replace_entry` sets `swapped`, so `_pack_replaced` shows "to update" for
  installs from before pack hashes.
- ~~`work/save_backups` isn't capped~~: done 2026-11-30 (`savemusic._trim_backups`, newest 20).
- **Smaller ones:**
  - ~~in a mixed rescan, a mod that becomes active only then is left off the disk~~: that is right (it is off in the real
    scan, so the proxy doesn't serve it either; Opus, 2026-11-30). `disk_stack`'s second scan now switches every enabled
    non-plain mod off, so such a mod can't turn on there and change the plain mods' files.

## 5. Later work (2026-11-26): XMA imports, re-exported levels, 0.5.3 and 0.5.4

### 5.1 Level Editor music imports as XMA (`cf9b348`, in 0.5.3)

**Why:** the Level Editor's Music dialog imported only PCM. A player's `.wav` tracks at the default "Standard (22 kHz
stereo)" were 5.3 MB (60 s) and 8.2 MB (93 s), over the stock game's music room of 5.1 MB (`music.STOCK_MUSIC`). The
editor only warned about that. The Music tab already made XMA with XACT.

**What:**
- **`tools/editor/server.py`:**
  - `GET /api/music` adds `encoder` (`xmatracks.any_encoder()`) and `ffmpeg`.
  - `POST /api/music/import` with `preset: "xma"` calls `xmatracks.encode` (the Music tab's encoder: XACT first, else
    xma2encode; ffmpeg makes the MP3 preview). An `XmaError` becomes a 400. Other presets keep
    `music.import_upload` (PCM).
  - MIME `.mp3` → `audio/mpeg`.
- **`tools/editor/static/editor.js`:**
  - `PRESET_NAMES.xma`. `refreshMusic()` lists "Game quality (XMA, 48 kHz stereo)" first and selects it when an
    encoder exists. Without one it's disabled, with `#mu-xma-hint` pointing to the Music tab (`/music`).
  - The chosen quality is kept across refreshes, except that it switches to XMA once XACT appears (`S.muHadXma`).
  - ▶ Play and the preview after an import use the track's `preview` extension.
- **`tools/editor/static/index.html`:** `#mu-xma-hint`.

**Sizes measured** (`xmatracks.encode` with XACT): the player's tracks came out at 1.4 MB and 1.7 MB as XMA 48 kHz
stereo.

**Checked:** in the browser (options, the no-encoder state, an XMA import with MP3 preview, then removed), and two
high review rounds.

**Known (fixed 2026-11-30):** an XMA import without ffmpeg had no preview, so Play was silent; the page now says so,
and the preview is built once ffmpeg exists.

### 5.2 A level exported again replaces its older export (`82a0cf8`, in 0.5.3)

**Why:** the player's "music only changes with another chapter number" in 0.5.x most likely came from this.
1. The editor's "Export chapter" downloads `Name-<id>.hodchapter`.
2. A second export is saved by the browser as `Name-<id> (1).hodchapter`.
3. The Mod Loader listed that as a new entry, while the old file kept the level's chapter. Installing from the old
   entry put the old music back.

**What** (`tools/modloader/modloader.py`):
- **`older_export(entry)`:** after `/api/mods/upload` and `/api/mods/add`, it returns the installed entry of the same
  level (the manifest's `editor_id`) that uses another file. It never picks the editor's own `work/chapters` copies
  (`_editor_install_copy`), and never an entry that is itself installed.
- **`replace_entry(new_id, old_id)` and `POST /api/mods/replace`:** the installed entry takes the new file, and the
  new entry leaves the list. A copy the loader made for the old entry is deleted.
- **The page** (`tools/modloader/static/loader.js`): `offerReplace()` asks with `confirm()`, naming the chapter. Cancel
  keeps both entries. Then the entry shows "to update" (`replaced` from §1) and Install updates it in place.

**Test:** `tools/hodlib/test_savemusic.py` step 7 (48 checks). Three high review rounds: the second found a MAJOR (an
installed entry re-added could fold another copy's chapter away), which is fixed; the third was clean. The fourth was
stopped when the user asked for the build.

**Known:** installs from before pack hashes never show "to update" after a replace. Two players' levels from the same
example can share an id: the dialog names the level, and Cancel keeps both. The dialog doesn't compare export dates.

### 5.3 CotM Cerberus never started the boss music (`3022e5a`, in 0.5.4)

**Player's report:** "no proper boss music". Their Catacombs `.hodchapter` (made with 0.5.3) was correct:
- boss music `BGM_U_PROOF_OF_BLOOD_3C173`, with both banks inside, at the "Long" preset, 2.7 MB each;
- the boss is the CotM mod's Cerberus, in room 24, which is the level's `boss_room`.

**Cause:** the game switches to boss music when the boss sets its boss-start flag, object +62, read through vtable
slot 13 (+52); see `docs/research/ENEMY_AI.md` §1.1 and the boss flags section.
- Legion sets it in his own fight code (`sub_879122C0`: `stb 1,62(r31)` while it reads 0).
- Cerberus (`tools/cotmmodule/src/cerbs_module.cpp`) replaces Legion's update while he lives, so it never happened.

**Fix:** when Cerberus wakes, `if (e.base[e.o + 62] == 0) e.base[e.o + 62] = 1;`.
`tools/cotmmodule/test_cotmmodule.py --build --only DLL_Cerbs` passed: 78 checks, the C++ harness, and the module
built. **Not seen in the game.**

**Shipping:** the change is not in `cotm-enemies.hodmod`, which holds only its manifest. Players compile the module on
their own PC from `HoD Editor Files/tools/cotmmodule/src`, and `playerhost.extra_digest` hashes the source, so a new
file triggers one rebuild at the next Start. One-file hotfix for 0.5.1-0.5.3 (the file was identical in all three):
`work/release053/dist/HoD-Editor-Cerberus-boss-music-hotfix.zip`.

### 5.4 Other findings on the players' music reports

- **0.4.1-ALPHA** has neither the save fix nor the export-replace fix. Its Music tab "Remove" resets a level's music to
  `BGM_1_1` / `BGM_1_B1`. A shared `.hodlevel`/`.hodchapter` whose track name exists here with other sound gets
  `BGM_1_1` and "keep stage music" (`sharepack.py`, the music loop). Main still has both resets, and the user hasn't
  asked to change them.
- **A player's save (`savedata.dat`):** chapters 1-11 held the stage defaults (music menu or online play), ch12
  nothing, ch13 a stage key that brute force matched to `BGM_U_WANDERING_GHOSTS_3C173` (creator id 3C173). Decoder
  sketch: `cue_key` over the stage defs; FNV-1 can be brute-forced for `BGM_U_<TITLE>_<5 hex>` in seconds.
- **Not tried in the game:** stage and boss music both in memory at once (`SOUND_HEAP.md`).

### 5.5 Releases built here (see also `RELEASES_START_HERE.md`)

- **0.5.3-SUPERALPHA:**
  - Branch `release/0.5.3-superalpha`, worktree `work/release053`: 0.5.2's `b89007b` + `cf9b348` + `82a0cf8`, release
    commit `21195ec`. Main `f0619d5`.
  - `dist/HoD-Editor-0.5.3-SUPERALPHA.7z` (sha256 8c478af8…) and `.zip`, `DISCORD_0.5.3-SUPERALPHA.md`.
  - The packaged Mod Loader reported 0.5.3; 0.5.2's HoD proxy (from `work/fix052/tools/bin`).
- **0.5.4-SUPERALPHA:**
  - The same branch: + `9607244` (the Cerberus fix), release commit `75b2d4a`. Main `3022e5a` + `e36aa19`.
  - `dist/HoD-Editor-0.5.4-SUPERALPHA.7z` (f9592de8…) and `.zip`, `DISCORD_0.5.4-SUPERALPHA.md`.
- Main's behaviour-engine note stayed under Unreleased in both.
- A later 0.5.5 was made by another session (`release/0.5.5-superalpha`): see `RELEASES_START_HERE.md`.

## 6. Open tasks (carry over)

1. **Game tests, with the user's OK and the test lock:**
   - the save-music clearing and the Mod Loader "to update" (§3);
   - an XMA import in the editor, used as stage or boss music in a level and played;
   - Cerberus' boss music switching when he wakes, and stage plus boss music together in memory.
2. **"Any enemy as the boss"**: the user asked; research step proposed, not started (needs the user's go-ahead).
   - What makes an enemy the boss: the object's boss flag +61 (vt+48) and the boss events +62/+63/+65.
   - Precedent: Cerberus is a copy of Legion's module that hands his death to Legion's code (gauge, chest, chapter
     clear).
   - Options:
     - **A. Boss copy:** a copy of a DLC boss module running the common enemy's behaviour, then the boss death.
       Recommended.
     - **B. Patched copy:** the common enemy's own copy patched to report +61 and set +63/+65 on death.
   - First step: a test copy of a common DLC enemy with the flags, seen in the game.
3. **Optional, not asked:** have the editor say when "Remove" or a shared-level import resets a level's music
   (§5.4).
4. **Minor follow-ups** of §4 still stand.
