# Custom time limit: start here

Status (2026-12-06): since 2026-12-06 the time limit is part of **Enhanced Level Editor Features** (`collision-shapes` v11; `time-limit` and its uuid are aliases: `hodlib/levelrefs.py` FOLDED_*, `shippedmods.FOLDED`); the merged mod's game re-check is `C-timelimit-elef-merged`. Before: done and shipped (0.6.0-SUPERALPHA on). A level can ask for its own stage countdown (3-99 minutes); the built-in game mod **Custom time limit** (`time-limit`) has the Mod Loader write it as the stage starts. Tried in game on v0.6.0 (5:00 on Chapter 1, and through Play).
Checks: `C-timelimit-*` in `docs/research/TEST_STATUS_INDEX.md` (online and the setup build `wrexxial-v0.6.0`: `C-timelimit-online-setup`). Research and reasons: `docs/research/TIME_LIMIT.md`.
History: `TIME_LIMIT_HISTORY.md`.

## Files

| File | What |
|---|---|
| `docs/research/TIME_LIMIT.md` | the research: stage manager fields, the stage-start and per-frame code, game tests |
| `tools/hodlib/stagetime.py` | limits (3-99 min, 1800 = none), `limits_from_content`, `Watcher` (the guarded write) |
| `tools/hodlib/hodmod.py` | capability `stage-time`, `stage_time` block (parse, `check`), `Session._stage_time` thread |
| `tools/modloader/hodmods.py` | `CODE` (built-in only, not the "program code" flag), `after_start` limits, `describe` |
| `tools/modloader/modloader.py` | launch message "keep the loader open", `_repack` keeps `time_limit` |
| `tools/modloader/static/loader.js` (+ `index.html`, `loader.css`) | `timeCheck`, `renderTimeBanner`, `timeFix`, `timeAsk`, `#tl-banner`, row note in `hodmodNeedNote` |
| `tools/hodlib/chapterpack.py` | manifest `time_limit`, `NEEDABLE_HODMODS["time-limit"]` |
| `tools/hodlib/build_package.py` | the level's limit -> `needs_hodmods` + result `time_limit` |
| `tools/editor/server.py` | export manifest `time_limit`; Play warning when the mod is off |
| `tools/editor/static/editor.js` (+ `index.html`, `editor.css`) | Level settings > Time limit (`custom_time_limit`, `time_limit_minutes`), level check |
| `tools/make_hodmods.py` | section "time-limit" (`--only time-limit`); `tools/modloader/mods/time-limit.hodmod` |
| `tools/hodlib/test_stagetime.py` | offline tests (fake game, format, content scan, build + manifest) |

## Test

- `.venv/Scripts/python.exe -I tools/hodlib/test_stagetime.py` (40), `tools/hodlib/test_collshapes.py`.
- Editor suites (collext, strength, qol) in the page; loader page: run the loader with a scratch data folder (a
  wrapper replacing `DATA` in `modloader.py`), add a `.hodchapter` with `time_limit`, plan it; never Install there.
- In game (user's OK, test lock, a copy of `recomps/wrexxial/game`): a script running `hodmod.Session` with a
  `stage_time` plan and `stage_limits`, `play_chapter --launch` into the stage, read `[0x8291D9C8]+0x64`.

## Decisions and limits

- Runtime only: no exe, runtime or proxy change. Per chapter, so a boot patch could not do it (the constant is shared,
  `docs/research/TIME_LIMIT.md` section 1).
- No new level format or share pack version: an older editor just plays the level with 30:00. The `.hodchapter` is
  format 9 like any pack that needs a game mod, so an older Mod Loader refuses it.
- The Mod Loader must stay open while playing. Survival is never changed. The HUD shows at most 99:59.
