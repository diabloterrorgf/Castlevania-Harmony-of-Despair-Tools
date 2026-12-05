# Music packs: history

## Moved from START_HERE 2026-12-05

## 2. Current state (2026-11-22)

All committed; nothing of this work is uncommitted. In **0.4.0-ALPHA** (rebuilt with be4d920, zip sha256 e54c7fe9…).

| Commit | What |
|---|---|
| 016aa53 / e64e1e0 | first music packs commit (with the sound memory mod), line-ending fix |
| 1e2fb25 | music packs in-game tested (slot 2) + hardened against damaged/hostile packs (review rounds 8-17) |
| a0f102a | main session: shared files incl. the music parts |
| 7b1f14e | Get ffmpeg, loop editor with preview, import gain, master volume, Chapter 1 reference player |
| be4d920 | Loop & volume of each track after import; progress bar while converting |
| 753dfb0, acbe6ad | main session: changelog lines (in `## 0.4.0-ALPHA`) |


- **Not heard in the game yet**: track edits after import (moved XMA loop points; volume via cue bytes). The 2026-11-22
  slot-2 test covered converted packs, XACT XMA and PCM tracks, pack tracks in levels, and the missing-pack warning.
  2026-11-30 offline trace: the edit is saved, built into the exported banks and installed byte for byte
  (`test_musicpacks.edited_export_bytes` reads the raw bank fields). The real gap was the Mod Loader: an installed pack
  showed only Take out, so a re-export never reached the game; it now shows "changed since it was installed" +
  **Update** (`music_state` `installed.changed` via `_pack_replaced`; a dropped same-uuid version replaces the loader's
  copy, `_music_same_pack`; `test_music.made_again`). Still open for the game: whether the runtime honours a moved XMA
  loop region and the sound/clip volume bytes (the game-test runner got the steps).
