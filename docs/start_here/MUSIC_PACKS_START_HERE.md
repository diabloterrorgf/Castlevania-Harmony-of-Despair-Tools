# Music packs: start here

Status (2026-12-06): the Music tab, `.hodmusic` packs, older-pack conversion, XACT/xma2encode XMA and ffmpeg are done and shipped (0.7.3; unchanged since). In-game tests passed, including a track edit after import (game-test-results.md).
Still unverified: the xma2encode command-line flags (section 5).
Soundtrack packs (shipped in 0.8.0, tried in game with a Dawn of Sorrow track): a game's music (GBA, DS, DxLib) as a recipe-only `.hodmusic` the Mod Loader makes from the player's own copy; Music tab "From a game" box; spec ROM_ART_RECIPES.md section 21, examples in `examples/soundtracks/`.
History: MUSIC_PACKS_HISTORY.md (status block of 2026-11-22, commit table, old open items).

Handover for a new session picking up the **Music Packs** work (the Music tab, `.hodmusic`, older-pack conversion,
XMA/XACT, ffmpeg). Written 2026-11-22 by the session that built it. Read this, then `docs/research/MUSIC_PACKS.md`.

## 1. Purpose and scope

Make and install music-only DLC for Castlevania HD (Harmony of Despair) on the HarmonyRecomp runtime:

- **Music tab** (HoD Tools, fourth tab; also `/music` in the editor): make packs from the music library, new imports
  and converted older packs; per-track title, loop and volume; Export writes a `.hodmusic`.
- **.hodmusic**: our pack format (zip: `manifest.json` + `package/`), installed by the **Mod Loader** as
  `HoDMusic_NN` + `Headers/00000002/HoDMusic_NN.header`.
- **Older packs** (e.g. `examples/CVHD Blue Custom Music Pack 1 V2.zip`): Xbox content (STFS) file, a zip holding one,
  or an unpacked folder, converted byte for byte.
- **Sound quality**: XMA tracks (the game's format) via Microsoft's XACT (fetched by the tab from XNA Game Studio 4.0
  Refresh) or the player's own xma2encode; PCM imports as a fallback. ffmpeg (fetched by the tab, or a set path)
  decodes MP3/OGG/FLAC… and makes previews.
- **Levels** can use pack tracks as stage or boss music (the chapter manifest lists the packs it needs).
- Original idea: Jonblu (Discord: galaxybluejohn), HarmonyRecomp Discord; credited in the tab's footer.

Out of scope here: the sound memory game mod (`sound-heap.hodmod`, its own session: see
`docs/start_here/sound_memory/` and `docs/research/SOUND_HEAP.md`).

### Files this work owns

| Area | Files |
|---|---|
| Pack format, convert, export, track edits | `tools/hodlib/musicpack.py` |
| Xbox content packages (read only) | `tools/hodlib/stfs.py` |
| XACT banks (read/write .xsb/.xwb) | `tools/hodlib/xact.py` (shared with the music import) |
| XMA tracks, encode, previews | `tools/hodlib/xmatracks.py` |
| XACT fetch + build | `tools/hodlib/xnatools.py` |
| ffmpeg fetch + lookup | `tools/hodlib/ffmpegtools.py` |
| Bounded zip reads | `tools/hodlib/ziputil.py` |
| Text banks (track titles) | `tools/hodlib/txrc.py` (`read_group`) |
| Music library, heap rules, presets | `tools/hodlib/music.py`, `tools/import_music.py` (PCM import, MIDI limits) |
| Music tab server routes | `tools/editor/musicmaker.py` |
| Music tab page | `tools/editor/static/music.{html,js,css}`, `tools/editor/static/loopedit.js` (loop editor, reference player) |
| Shared files with music parts | `tools/modloader/modloader.py` (music section), `tools/modloader/static/loader.js` + `index.html` (renderMusic), `tools/editor/server.py` (`/api/music`, index `music_packs`/`music_big`), `tools/editor/static/editor.js` (fillMusicSelects, checkLevel), `tools/hodlib/{chapterpack,sharepack,build_package,gamepaths}.py` (music_packs, needs_sound_heap_mib, HoDMusic_ prefix) |
| Tests | `tools/hodlib/test_musicpacks.py`, `tools/hodlib/test_xnatools.py`, `tools/hodlib/test_ffmpegtools.py`, `tools/modloader/test_music.py`, `tools/editor/static/tests/musicpacks_api.py`, `tools/editor/static/tests/musictab.js`, `tools/editor/static/tests/musicpacks.js` |
| Research notes | `docs/research/MUSIC_PACKS.md` |
| In-game test helpers | `docs/start_here/music_pack_tools/` (see section 4) |

## 3. How it works (pointers)

- **HoD pack layout** (`MUSIC_PACKS.md` §1): `000info/packageNN.dat` ("PackageInfo\r\n"), `data/sound/bgmNN_def.dat`
  = 36-byte records (u32 text id = text_bank(pkg) | 0x0C<<16 | index, char[32] cue), banks `<cue>.xsb/.xwb`, titles in
  `textresNN_<lang>.txrc` group 12. Packages 1-63 only (text banks wrap above 63); `.hodmusic` stores package 00 and
  the Mod Loader renumbers (highest free first).
- **STFS** (`MUSIC_PACKS.md` §2, `stfs.py`): header 0x340, volume descriptor 0x379, hash blocks every 170 data blocks,
  display name at 0x411 (UTF-16BE). Block chains capped and loop-checked.
- **XMA** (§4): shipped music is XMA 48 kHz stereo with seek tables (one entry per 64 KiB block). XACT's in-memory XMA
  limit is 8 MB. XactBld3 `/XBOX360` builds content version 46 (the game's); the XMA preset applies only when the wave
  has a `Cache` block (`xnatools.XAP`). Call it from Python (Git Bash mangles `/XBOX360`). ffmpeg decodes XMA2 RIFF
  (`xmatracks.entry_to_riff`) for MP3 previews.
- **Game loop model**: plays from the start, at the loop end jumps to the loop start forever; import cuts audio after
  the loop end. The wave bank entry holds loop_start/loop_length (samples); the sound's PlayWave event byte 5 is the
  loop count (255 forever, 0 once). XMA loops sit on 128-sample steps (as every shipped loop).
- **Volume**: XACT volume byte → dB `(3969*log10(b/28240)+8715)/100` (FAudio/Mednafen): 180 = 0 dB, 255 = +6 dB.
  Imports copy `BGM_1_1`'s cue (sound 90 = −11.9 dB, clip 180); `BGM_1_B1`'s cue is 105 = −9.3 dB (boss plays ~2.7 dB
  louder). Track gain after import = sound/clip volume bytes (`musicpack.apply_edit`), up to ~+24 dB; the import-time
  gain scales the samples (`import_music.import_track`, `xmatracks.encode`).
- **Sound memory**: stock music room 5,138,432 bytes; larger tracks need the sound-heap mod (32…192 MiB, read from the
  mod's own option list: `music.heap_sizes()`); `music.heap_needed`, `heap_note`. 256 MiB was dropped (crashed).
- **Track edits after import** (be4d920): kept per pack track as `edit` {loop, loop_start_s, loop_end_s, gain_db}
  (`musicpack._clean_edit`), applied only at export in `draft_banks` → library banks never change. Older packs' .xsb
  checksums are unset: `xact.read_soundbank(check_crc=False)`.
- **Conversion** runs as a background job (`musicmaker._start_convert` / `convert_job`), polled by the page; resumes
  after a reload (`state()["convert"]`).
- **Security work** (1e2fb25, review rounds 8-17): every untrusted reader bounded — zip file list checked by
  `ziputil.check_directory` (end record as zipfile reads it), `BoundedZip`, txrc/xwb counts checked, no unused banks
  or case-duplicate names in a `.hodmusic`, MIDI over 30 min / too many notes refused before rendering.

## 4. Build, test, run

Always `.venv/Scripts/python.exe -I` (bare `python` hangs on the Store stub). Write long scripts to files (Bash
mangles heredoc backslashes).

```
.venv/Scripts/python.exe -I tools/hodlib/test_musicpacks.py        # 94
.venv/Scripts/python.exe -I tools/hodlib/test_ffmpegtools.py       # 12 (file:// zip, nothing downloaded)
.venv/Scripts/python.exe -I tools/hodlib/test_xnatools.py          # needs work/xna/download/XNAGS40_setup.exe
.venv/Scripts/python.exe -I tools/modloader/test_music.py          # 20
.venv/Scripts/python.exe -I tools/editor/server.py --port 8791     # a test server (stop it after: your PID only)
.venv/Scripts/python.exe -I tools/editor/static/tests/musicpacks_api.py 8791   # 24
```
Browser suites (open the page in the built-in browser at 1400-1600 px wide, then in the console):
`await (await fetch('/static/tests/musictab.js',{cache:'no-store'})).text().then(t=>(0,eval)(t))` on `/music` (34)
and `.../musicpacks.js` on `/` (9).

**In-game tests** (only with the user's go-ahead, Wrexxial v0.6.0 `recomps\wrexxial\game`, through the shared lock
`C:\Users\<you>\Desktop\COMPUTER_TEST_LOCK.md`: take it with a Log line, release with a Log line):
1. Install packs/chapters with the Mod Loader (its functions or page).
2. Launch like the editor's Play: `docs/start_here/music_pack_tools/play_stage.py stageNN_00` (play_chapter with
   `--launch <gamepaths.launch_command>`). **Never `run-game.ps1`** for Wrexxial (old folders; now guarded).
3. Check the loaded music bank: `loaded_banks.py` (guest job table 0x8291C420, 64 × 0x1C; group 1 kind 2 = music
   .xwb, size = file size rounded to 0x800).
4. Check that sound plays/loops: `audio_meter.ps1 -ProcessId <pid> -Seconds 45` (per-process Core Audio peak meter).
5. Close the game (`taskkill //PID <your pid> //F`), uninstall what you installed, release the lock.

## 5. Open items, known issues, decisions

- **xma2encode** hookup untested (no Xbox 360 SDK here); XACT path is the tested one. 2026-11-30 code read: its RIFF
  reader round-trips shipped XMA exactly (same mini-format: align 4, seek per 64 KiB). Unverified: the CLI flags
  (`/TargetFile`, `/Quality`) and whether its default block size is 64 KiB (if not, imports are refused with a clear
  message; adding `/BlockSize 64` would need the real tool to confirm the flag).
  2026-12-06 re-check (offline): xma2encode.exe is NOT on this PC (searched the repo, Program Files, user profile,
  PATH, XEDK) and the repo holds no help text or docs for it; the only call is `xmatracks.encode`
  (`xma2encode in.wav /TargetFile out.xma /Quality <1-100, default 60>`). Flags stay unverified and unchanged; the
  fallback (loop set on a 128-sample grid when the output has none) and the refusal messages cover a mismatch.
  Needs a player with the SDK to settle.
- **Previews need ffmpeg**: without it XMA tracks have no preview (the panel still saves gain / loops tick, keeping
  the loop points). Missing previews are built when ffmpeg arrives (Get ffmpeg, or its path set): `musicpack.
  build_missing_previews`; the warning says why and counts (2026-11-30).
- Minor review leftovers (accepted): conversion holds the draft lock (saves wait), one convert job at a time across
  tabs. (The 31-minute decode cap, `import_music.MAX_DECODE_SECONDS`, stays on purpose: importers refuse anything over
  30 minutes, so nothing real is cut.)
- **User decisions**: Mod Loader installs .hodmusic; Music tab uses library + new imports; convert accepts STFS file,
  zip or folder; levels may use pack tracks; XMA via both XACT and xma2encode; XACT downloadable from the tab (and a
  manual path); ffmpeg downloadable from the tab (ffmpeg 9.0.2 gyan.dev, pinned SHA-256); per-track loop & volume
  editing in a collapsible panel; master volume, gain, Chapter 1 reference; 48 kHz "Best" PCM preset; credit line.
- **Review severity** (user): MAJOR only if a typical user doing normal things hits it; edge cases are minor.

## 6. Standing rules

- No exe/runtime rebuilds (proxy DLLs only via the Enemy Maker session's rules).
- Ask the user before committing (night windows had special rules; they are over).
- Review: 3 reviewers (medium/high/max, ~5 min) per major change; rounds with only minor findings count as clean;
  commit after two clean rounds in a row (or when the user says).
- Commits: **private index** (`GIT_INDEX_FILE=<temp>`, `git read-tree HEAD`, `git add` own files, plain `git commit`,
  unset, then `git restore --staged -- <those paths>`). Never `git commit -- <paths>`; never stage mixed files whole.
  Shared files (CHANGELOG.md, modloader.py, loader.js, loader/editor index.html, server.py, gamepaths.py) go to the
  main session. End messages with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. No push.
- `CHANGELOG.md` is CRLF (keep it); new files LF; patch scripts keep each file's endings. Changelog lines go in the
  current release section until the user calls it final (0.4.0-ALPHA at the time of writing).
- Wrexxial only (Dojutsu dropped). Close the game after tests; kill only your own PIDs (never by image name).
- No game launches without the user's go-ahead; respect freezes announced by the main session.
- Downloads only with the user's OK (state file, source, size).

## 7. Notes and memory

- Research: `docs/research/MUSIC_PACKS.md` (format, STFS, XMA/XACT findings), `docs/research/SOUND_HEAP.md`.
- Changelog: `CHANGELOG.md` → `## 0.4.0-ALPHA`, "### Music packs (new)".
- Session memory (Claude): `C:\Users\<you>\.claude\projects\C--Users-<you>-Desktop-HoD-Map-Editor\memory\`
  (`MEMORY.md` index; `test-night-2026-11-23.md`, `review-severity-text.md`, `game-launch-from-session.md`,
  `wrexxial-recomp-progress.md`).
- Local, not in git: `tools/xna/` (fetched XACT), `tools/ffmpeg/` (fetched ffmpeg 9.0.2), `work/xna/` (XNA installer
  + unpacked XACT used by `test_xnatools.py`; `projects/music/xna.json` points at it), `projects/musicpacks/` (drafts,
  exports, `reference/` = decoded Chapter 1 cache).
