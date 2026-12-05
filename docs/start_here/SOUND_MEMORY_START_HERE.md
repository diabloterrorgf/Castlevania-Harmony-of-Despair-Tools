# Sound memory: start here

Status (2026-12-05): the sound-heap game mod ("Bigger sound and object memory", 32-192 MiB) and the Mod Loader's sound
memory estimate are done and shipped. Tested in game on both v0.6.0 builds (source build and the release-tagged one),
mod version 4 in `SOUND_HEAP_TESTED`. Not tried: online voices, a track over 32 MiB, boss fights at 160/192 MiB (section 5).
History: SOUND_MEMORY_HISTORY.md (state of 2026-11-22/29, pending items).

Handover for the "Music memory limit .hodmod" session (2026-11-22). Everything below points at files in this repo.

## 1. Purpose, scope, files owned

All game sound shares one heap of 16 MiB, so imported (PCM) music had to be short or low quality. This work:
- **sound-heap game mod** ("Bigger sound and object memory" since version 3): raises the heap to
  32/48/64/96/128/160/192 MiB (above 32 marked experimental) by changing two numbers in the game's boot code while it
  starts. Wrexxial only. Its second setting, Object memory (option `objects`), is documented in
  `docs/research/OBJECT_HEAP.md` (sections 8 and 11).
- **Sound memory estimate**: the Mod Loader's install summary says how much sound memory the content in the plan
  needs and which size of the mod fits.
- **Loader support** written for it: the `late_if_set` group field (too-late check, post-boot check), the ⚙ settings
  dialog for game mods, the "restart to change" / "from the next start" badges, the running-game note.

Files (owned or with owned sections):
| File | What |
|---|---|
| `tools/hodlib/soundbudget.py` | the estimate (whole file) |
| `tools/modloader/mods/sound-heap.hodmod` | the mod (built, do not edit by hand) |
| `tools/make_hodmods.py` | section "sound-heap" (`SOUND_HEAP_*`, `sound_heap_label`, `sound_heap`) and `--only` |
| `tools/hodlib/hodmod.py` | `late_if_set` (parse, `check()` `early_late`), `Session.apply_early` pre-check and `checking`, `_confirm_run`/`_confirm`, `_write_all` rollback stop, `resolve_host` known-offset rule |
| `tools/modloader/hodmods.py` | the running-game note in `apply()`, `options`/`needs_loader` in `after_start()` |
| `tools/modloader/modloader.py` | `sound_state()` and its guarded call in `state()`; the `stay` part of `launch_game`'s start message |
| `tools/modloader/static/loader.js` | `soundNote` in `renderRest`, `hmOptText`/`openHmOptions`, the gear in `hmRows`, the `#pkgs` click handler, `hmBadge`, `closeQuestion` |
| `tools/modloader/static/index.html` / `loader.css` | `dialog#dlg-hmopts`; `.hm-gear`, `.hm-chosen`, `#dlg-hmopts`, `#plan-note .snd-over` |
| `docs/research/SOUND_HEAP.md` | the research (whole file) |
| `docs/start_here/sound_memory/` | test and probe scripts (section 4) |

Other sessions share most of these files (music packs, DLC names, collision): edit only the sections above.

## 3. How it works (details in `docs/research/SOUND_HEAP.md`)

- Heap made in `sub_82221030`: descriptor `0x8291E354` {name, base `+4`, size `+8`}; `XPhysicalAlloc(0x1000000)` at
  `0x822217DC`; setup `sub_82590ED0` keeps base/end at `0x8291CB24`. Host sites (v0.6.0): alloc immediate rva
  `0x151F04` (little-endian), descriptor size rva `0x151EFD` (big-endian); patterns anchored on `0x8291E35C` and
  `0x822217E4`. Write order: alloc first (sections 2-4).
- Too-late / post-boot check: `0x8291E35C` is zero until the boot code sets it (zero-filled `.data`); it must equal
  the mod's size bytes, and the base `0x8291E358` must turn non-zero within 30 s (section 4).
- Banks: job table `0x8291C420` (64 x 0x1C: name, kind 1 xsb / 2 xwb, group 1 music / 2 voices, address, size); each
  bank costs `round_up(size + 0x18, 0x800)`; boot banks 0x4B5000; music from the top, one track; each player's
  character loads its own voice bank; stage boss voices (sections 2.3, 7).
- Estimate (section 7): relative to the game + Konami DLC references (`MUSIC_KNOWN` 0x4E7800, `OFFICIAL_VOICE`,
  `OFFICIAL_ENEMY`), 6 players, 64 KB per-bank voice margin, a level playing `BGM_007` counts it; agrees with the
  music tools' `music.music_room(mib)` to within 2 KB. The page (`soundNote`) re-implements `soundbudget.estimate()`:
  keep the two in step.
- Memory ceiling: about 394 MiB free when the heap is made; 256 MiB crashed a large stage (section 2.4).

## 4. Build, test, run

- Build the mod: `.venv/Scripts/python.exe -I tools/make_hodmods.py --only sound-heap` (only this mod's file).
- Offline checks (run from the repo root with `.venv/Scripts/python.exe -I`):
  - `docs/start_here/sound_memory/check_sh.py`: the mod on every Wrexxial build and size, pattern-only resolve,
    capability gate, loader listing.
  - `late_test.py`, `confirm_test.py` (same folder): `Session` against a fake game process (in time, too late,
    already in, rollback, post-boot check, known-offset rule).
  - `harness5.js`: the live `soundNote` from `loader.js` under node:
    `node docs/start_here/sound_memory/harness5.js tools/modloader/static/loader.js docs/start_here/sound_memory/hm.json docs/start_here/sound_memory/snd4.json docs/start_here/sound_memory/official.json`
  - `findhost.py` / `dishost.py`: find and disassemble the host sites in an exe.
- In-game (only with the user's go-ahead, under the lock, see 6):
  1. Start a private Mod Loader: `.venv/Scripts/python.exe -I tools/modloader/modloader.py --port 8797 --no-browser`
     (check the port is free; others use 8791). Save a copy of `tools/modloader/loader_data/hodmods.json` first.
  2. `slot_run.py on 32` / `off` / `launch` / `status` (same folder) drives it; POSTs need the `X-HoD-Loader: 1` header
     (in the script). The loader starts the game the real way (Wrexxial paths from `paths.json`).
  3. `.venv/Scripts/python.exe -I tools/play_chapter.py --stage <stage> --no-launch --exe <wrexxial exe> [--character N]`
     drives into a stage of the game the loader started. Never `run-game.ps1` or `play_chapter` without `--launch`
     on its own: they use the old Dojutsu paths (and Wrexxial then prunes DLC).
  4. `snd_probe.py [--watch N]` reads the heap and the bank table.
  5. Close the game (own PID), restore `hodmods.json`, stop the private loader.

## 5. Open items and the user's decisions

- Not tried in the game: online play (several players' voices), stage + boss music together, a track needing more
  than 32 MiB, boss fights at 160/192 MiB, v0.5.1. Whether players can pick `BGM_007` as stage music (if so, the
  music reference could be 6.6 MB).
- Decisions: one mod with sizes up to the tested limit (user: "more/larger options to the theoretical max"); a ⚙ gear
  for game mod settings; Dojutsu no longer supported, tests on Wrexxial; estimate covers DLC levels, DLC characters,
  music packs and chapters; 48 kHz PCM preset belongs to the music tools (music pack session).

## 6. Standing rules

- No exe or runtime rebuilds; game mods only patch memory through the Mod Loader's guarded writes.
- Ask the user before committing (except windows the user opens for it). Commit through a private index:
  `GIT_INDEX_FILE=<temp>`, `git read-tree HEAD`, stage only your files or sections, check `git diff --cached --stat`
  (and with `--ignore-cr-at-eol`), plain `git commit`, unset it, then `git restore --staged -- <those paths>`. Never
  stage into or reset the shared index; never push, tag or amend.
- Reviews: three reviewers (medium, high, max effort, ~5 min) per major change; a round with only minor findings is
  clean; two clean rounds in a row ends the loop.
- `CHANGELOG.md` is CRLF, everything else LF: patch scripts keep each file's endings; new files LF.
- Wrexxial only (Dojutsu dropped). No game launch without the user's go-ahead; use the shared lock
  `C:\Users\<you>\Desktop\COMPUTER_TEST_LOCK.md`; close the game after every run; kill only your own PIDs; message
  the next session when releasing the lock.
- Message the other sessions before editing shared sections; re-read files after they say they changed them.

## 7. Notes and memory

- Research: `docs/research/SOUND_HEAP.md`. Changelog: `CHANGELOG.md` (0.4.0-ALPHA).
- Shared notes of this session family: `C:\Users\<you>\AppData\Roaming\Claude\side-session-notes\local_c47badf5-ccb1-446a-9e12-c0ecf4d1d9b7\sound-heap-mod-2026-11-22.md`.
- Memory: `C:\Users\<you>\.claude\projects\C--Users-<you>-Desktop-HoD-Map-Editor\memory\` (`dojutsu-dropped.md`,
  `keep-line-endings.md`, `review-every-major-change.md` and the index `MEMORY.md`).
