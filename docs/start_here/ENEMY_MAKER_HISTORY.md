# Enemy Maker: history

Older status blocks and notes moved out of `ENEMY_MAKER_START_HERE.md` (2026-12-02). Newest first.

## Status blocks (2026-11-29 .. 2026-12-01)

**Status 2026-12-01 (own sounds for enemies made from scratch, offline):** Sounds list + `sound "NAME"` / `sound N` +
picks for hurt / death / each shot; the exe loads the bank through s103 (once a stage, deduped) and plays through the
s94/s95 queues (`hodlib/scratch/soundlib.py`; design: FROM_SCRATCH_ENEMY_DESIGN.md "Own sounds"). Game check owed:
side-session-notes\local_876cf27e-...\own-sounds-game-check.md.

**Status 2026-11-30 (M5 game test):** the separate attack box works (flags 0x40000001, mirrored, hurts; check 3 had
failed on geometry: the player's hurt box is 8 px wide, so a box only starting at the body's edge misses; the Frames
tab now warns). Own shots: a boot crash fixed (the boot scan loads every package file named "dllshot…": the staged
XEX is `shot<5>.xex` now, `ownkind.staged_name`); shots fly, draw, hurt and end by life; **"hits end" didn't end
them: a player hit is s17, not s14 (s14 = terrain); fixed in shotlib `CONTACT_ENDS`; s17 also fired on the shooter's own body (spit ended at spawn), so the factory turns
on the exe's owner filter (+0x2D5/+0x2D7, `CONTACT_FILTER_U8`); game-checked 18:48: hits end, walls end, pass and
the 600 px/s cap all pass; the spawn death was a wall at the mouth, and own-body s17 never happens (the filter is not
needed; kept as a safeguard, user 2026-11-30; attack-box hit check 5 still owed)**. Details: FROM_SCRATCH_ENEMY_DESIGN.md "Game test 2026-11-30"; scripts
enemy_maker_scripts/m5_*.py.

**Status 2026-11-29 (own sounds, attack own):** custom enemies' own sounds: Sounds list (import via ffmpeg),
`sound "NAME"` (EXT own_sound 43), a VX_ENEMY_<tag> bank per enemy built at install (`hodlib/enemysounds.py`), loaded
once a stage by the DLC module (HAIS record) or the HoD proxy ("sound" line), `tools/enemyai/hodai_sound.h` (runtime
facts: `docs/research/ENEMY_SOUNDS_RUNTIME.md`). `attack own` entries for 18 more classes (decoding:
`docs/research/ai_copies/attack_own/`; AttackOwn need_* / no_sprite). Game-tested 2026-11-29 (own sounds on a base-game
copy and a DLC clone, heard via the audio meter; all 18 classes' code words; most attacks: enemy_maker_scripts/
game-test-results.md, run_snd.py / run_atk.py). Astarte / Dracula own-AI files written (asyu, x1dr00). Skeleton Bomber's thrown bomb no longer 8 px low (`kFeet` dropped in
`tools/cotmmodule/src/sbomb_module.cpp`, 2026-11-29; game check owed).

**Status 2026-11-29 (Imp AI copy):** AI bytecode format 2 (engine 3: velocity, room, picture, sound, effect...;
`docs/research/AI_COPY_FIDELITY.md`), every "its own AI" file rewritten from new decoding (`docs/research/ai_copies/`),
the Imp with "only my AI" and its own three attacks (game-tested).

**Status 2026-11-29 (boss settings):** every clone and base-game copy can be the stage's boss or not; base-game copies
of Gergoth (can keep the floor), Puppet Master, Menace, Brauner and Death; HoD proxy `poke` lines; level check for the
boss chest. Game-tested (not yet Menace, Brauner or Death copies). Astarte and Dracula copies too (2026-11-29,
game-tested): Astarte's record from the Pyramid Map Pack (customenemies.BASE_GAME_DLC); Dracula's copies keep base
stats (BASE_GAME_BASE_STATS) and get their forms' net ids from the proxy; Astarte wakes only for a player in the room
of her floor cell (level check). Notes: side-session-notes\local_e4aa0fe9-...\astarte-wake.md. What each boss needs:
`docs/research/BOSS_STAGE_DEPENDENCIES.md`.

## Section 2 "Current state" as of 2026-11-22

**My recent commits (all local, none pushed):**
- `99812ac`: proxy Extended collision. Now proxy-owner territory.
- `8e65d6c` / `df0c66a`: per-copy sprite names (base-game copies keep their colours beside stock ones).
- `29008a1`: M4, enemies made from scratch in the editor.
- `d961a8c`: the DLC clone Gravity fix, the handle-table lookup. Engine version 1b48d0cdce10.
- `6dc4326`: Play/tools close only their own install's game. Its shared-file parts are in `9932b7a`.
- `b2c6061`: the Axe Knight thrown-axe note.

**Releases:**
- 0.3.0-ALPHA (`fc20efc`) shipped M4.
- 0.4.0-ALPHA (`268ccfd`, rebuilt after) carries the gravity and Play fixes. Every enemy module is flagged "built with another version of the AI engine" until rebuilt.

**Uncommitted:** nothing of mine. Throwaway test levels and the built test stores live in projects/ (git-ignored or untracked), see section 7.

## Moved from START_HERE 2026-12-05

**Status 2026-12-02:** enemies made from scratch are feature-complete offline: M1-M5 (own art, AI, attack box, own
shots), own sounds (incl. a sound per shot, 028dfdb) and now the **boss setting** (`own.boss`: +61, boss music/defeat
events from the getters s13/s14/s35; FROM_SCRATCH_ENEMY_DESIGN.md "Boss setting (2026-12-02)"). Nothing open offline.
Owed in game: `enemy_maker_scripts/owed-game-tests.md` items 233-237 (boss, own sounds, attack-box hit) and 207, 226/230/231.
**2026-12-03:** custom enemies may go in packages 9, 10 and 17-99 (`SAFE_PACKAGES`; the old six are `PREFERRED_PACKAGES`, tried first;
`packages_for` says which a level's names fit); above 20 no kill count (ENEMY_DLLS.md "Kill counts"). Owed in game: item 238.
Older status blocks: `ENEMY_MAKER_HISTORY.md`.
- ~~The Mod Loader's game folder isn't passed to the from-scratch art lookup.~~ Done 2026-11-30 (game_data through ownedit.art_folder ... ownkind.finalize_one).
- ~~The level check doesn't warn ahead of time that a base game/DLC is needed.~~ Done 2026-11-30 (ceCheck; tests/levelneeds.js).
- ~~Ectoplasm copies: the blob alternates palette rows 7/8 (set both).~~ Done 2026-11-30 (BASE_GAME_PAL_MIRROR); in-game look owed.
- ~~The Axe Knight's thrown axe stays stock colours~~ (own object loaded the stock `p_axe_am.opd`, ai_copies/axe_am.md).
  Done 2026-11-30: proxy fix 766d954, passed in game (runner 3, 50af83d; record efa1bff).
- ~~The Dead Warrior's own glide cuts `jump 48` to 28-46 px.~~ 2026-11-30: its skid writes vy = 0; engine keeps the
  jump's vy (hodai_exe.h Services::vy_keep, vykeep_test.py); the proxy's kVyKeep fill passed in game 2026-11-30 (runner 3, 50af83d).
- ~~Native-Linux process matching in procs.py doesn't work.~~ Done 2026-11-30 (unit test; not run on real Linux).

## Status block replaced 2026-12-06 (kept word for word)

**Status 2026-12-05:** every kind is built offline (variants, clones, base-game copies, enemies made from scratch: M1-M5, own art, AI,
attack box, own shots, own sounds incl. a sound per shot, the boss setting). Packages 9, 10 and 17-99 are usable (`SAFE_PACKAGES`; ENEMY_DLLS.md "Kill counts").
Newest: ROM art and sound for from-scratch enemies (822d85d, 828b96d, part 2): Enemy Maker "From a ROM…", Mod Loader prompt, examples/rom_enemies,
reviewed; FROM_SCRATCH_ENEMY_DESIGN.md "As built". Game check PASS 2026-12-05 (game-test-results.md; it found and fixed pack_needs).
Owed in game: `enemy_maker_scripts/owed-game-tests.md` items 233-238 (boss, own sounds, attack-box hit, packages), 207, 226/230/231.
History: `ENEMY_MAKER_HISTORY.md` (older status blocks, struck-through done items).
