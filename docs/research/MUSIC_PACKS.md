# Music packs and XMA tracks

How music-pack DLC is built, how older packs are read, and how the tools get XMA music. Tags: **[static]** read
from files or code, **[offline]** checked by a script, **[game]** seen in the game. Code: `tools/hodlib/stfs.py`,
`musicpack.py`, `xmatracks.py`; Music tab `tools/editor/musicmaker.py` + `static/music.*`; Mod Loader section
"music packs" in `tools/modloader/modloader.py`. Tests: `tools/hodlib/test_musicpacks.py` (39),
`tools/modloader/test_music.py` (18), `tools/editor/static/tests/musicpacks_api.py` (14), browser suites
`musictab.js` (12) and `musicpacks.js` (7).

## 1. A music pack in the game **[static]**

The official Music Packs 1 and 2 (packages 28 and 29) and a shared pack (Blue Custom Music Pack 1, package 46) hold
only:

| File | What it is |
|---|---|
| `000info/packageNN.dat` | `PackageInfo\r\n` |
| `data/sound/bgmNN_def.dat` | 36 bytes per track: u32 text id, char[32] cue name |
| `data/sound/<cue>.xsb`, `.xwb` | the track's sound bank and wave bank |
| `data/text/textresNN_<lang>.txrc` | titles, group 12, string = the text id's low 16 bits (from 0) |
| `icon.png`, `data/text/*.png` | pictures some packs carry |

Text id = `chapterpack.text_bank(pkg) | 0x0C << 16 | index` (package 46: `0xB80C0000 + i`; package 28: `0x700C...`).
Above package 63 the bank byte wraps (it names package NN−64's text), so music packs are kept to 1-63.

All shipped music and the Blue pack's tracks are **XMA**, 48 kHz stereo, with a seek table (wave bank flag
0x80000). The Blue pack's sound banks have checksums that don't match (`xact.read_soundbank` refuses them), and they
play: the game doesn't check, so converted banks are copied byte for byte, never re-parsed.

## 2. Older packs: Xbox content files (STFS) **[static, offline]**

Shared packs are LIVE packages (`stfs.py`, read only): header size at 0x340 (data from the next 4 KiB), volume
descriptor at 0x379 (block separation, file table block count and first block, total blocks), display name at
0x411 (UTF-16BE). Blocks are 4 KiB; a level-0 hash block precedes every 170 data blocks, a level-1 block every
170², and "male" packages (separation bit 0 clear) have two tables per level. Files not marked consecutive follow
the hash entries' next-block field (the Blue pack's are all like that). **[offline]** the Blue pack's 48 files read
correctly; installed again as package 46 from the .hodmusic, 42 of them are byte-identical to the originals and
the 6 text files decode to the same titles (they are written new).

## 3. .hodmusic **[offline]**

A zip: `manifest.json` (format "hodmusic" 1: id, title, author, summary, tracks with titles per language, codec,
length) and `package/` = the files under package number 00. Installing renumbers file names and the text ids, writes
`<content>/HoDMusic_NN` + `Headers/00000002/HoDMusic_NN.header` (a copy of an installed official DLC header with the
display name "HoD Music: <title>" and the content id at 0x108). Reading checks that the manifest's track list is the
def file's (the loader shows the manifest; the game reads the files).

**Soundtrack packs** (format 2, 2026-12-05): `manifest.json` only, a recipe naming a game's tracks (GBA m4a songs, DS
sequences and streams, DxLib `.wav`s). The Mod Loader makes a format-1 pack from the player's own copy of the game and
installs that; Install refuses the recipe itself. Spec: `docs/research/ROM_ART_RECIPES.md` section 21.

## 4. XMA **[static, offline]**

**XACT from XNA Game Studio 4.0 Refresh** (2026-11-22, `hodlib/xnatools.py`, test `tools/hodlib/test_xnatools.py`):
- Microsoft still serves `XNAGS40_setup.exe` (42,809,792 bytes, SHA-256 `e905f67e…5154b`, Authenticode "Microsoft
  Corporation"): https://download.microsoft.com/download/E/C/6/EC68782D-872A-4D58-A8D3-87881995CDD4/XNAGS40_setup.exe
  (page: microsoft.com/download/details.aspx?id=27599).
- Layers: the setup exe holds an LZX cabinet (7-Zip reads it; Windows' expand.exe says "Not implemented") with
  `redists.msi`; that MSI's cabinet holds `SharedFilesInstaller_File` (xnags_shared.msi, Microsoft-signed). XACT is
  there, **not** in the platform tools MSI as guides online say. `msiexec /a <msi> /qn TARGETDIR="<dir>"` (an
  administrative extract: no install, no admin prompt) gives `Program Files\Microsoft XNA\XNA Game Studio\v4.0\Tools`
  with Xact3.exe, XactBld3.exe, AudConsole3.exe and their DLLs (~8.5 MB).
- `XactBld3 /XBOX360 /F /X:HEADER /X:CUELIST /X:REPORT proj.xap` (run in the project's folder) builds content
  version 46 (the game's). Generated projects build, but a "Compression Preset" (Global Settings, `Xbox Format Tag =
  357`, `XMA Quality = 60`, referenced by the wave bank's `Compression Preset Name`) is applied **only when the wave
  has a `Cache` block** (format, channels, rate, `Play Region Offset/Length` of the PCM data) as XACT's own window
  saves it; without one XactBld3 writes the wave as PCM, silently. Found by comparing with a project the user saved in
  Xact3.exe (its window builds for Windows only; XactBld3 /XBOX360 builds that project as XMA). Pitfall: run XactBld3
  with an argument list, never through Git Bash, which rewrites `/XBOX360` and `/X:...` into paths ("The system
  cannot find the file specified"). The loop comes from the WAV's `smpl` chunk (asked 1-5 s: loop 48384 + 192000
  samples, the start moved to XMA's alignment). `xnatools.build_xma` writes such a project; `xmatracks.encode` uses
  it when XACT is set up (else xma2encode). A 6 s 48 kHz stereo tone: 116,736 bytes of XMA (1,152,000 as PCM).
- XACT refuses an in-memory XMA wave over 8 MB ("The size of the in-memory XMA-encoded wave file exceeds 8M"):
  `xmatracks.XMA_MAX`.
- XACT writes PCM banks with the seek-table flag and an empty seek table (`xact.read_wavebank` now accepts that).

- The tools can't encode XMA (Microsoft's codec; the encoders come only with Microsoft's SDKs and can't be shipped
  or downloaded by the tools). ffmpeg (toolchain/ffmpeg) **decodes** it: previews are MP3s decoded from an XMA2
  RIFF made from the wave bank entry (`xmatracks.entry_to_riff`, with a big-endian `seek` chunk). **[offline]**
  the Blue pack's 20 tracks decode with the right lengths.
- **Importing XMA** (`xmatracks.import_xma`): an XACT-built `.xwb` (one entry, XMA, with a seek table) or an XMA2
  RIFF (`.xma`, format 0x166, `seek` chunk). The entry is kept as is (data, seek table, loop); the wave bank is
  renamed to the cue (XACT names banks "Wave Bank"; names must be unique in the game) and the sound bank is made
  new from BGM_1_1's, as `import_music` does for PCM. **[offline]** `write_wavebank` round-trips an XMA entry
  byte for byte, seek table included.
- **Encoding** (`xmatracks.encode`): the player's own `xma2encode.exe` (Xbox 360 SDK; path set in the Music tab,
  or found in the SDK's default folder). The tool decodes the source to 48 kHz stereo 16-bit with a `smpl` loop
  (xma2encode keeps loop points), runs `xma2encode in.wav /TargetFile out.xma /Quality 60`, and imports the result as
  above. **Not tested**: no SDK on this machine. If xma2encode ignores the `smpl` loop, the loop is set from the
  requested points instead. XNA Game Studio's XACT is driven by the tools too (xnatools.build_xma, above), and
  tracks built in XACT's own window can be imported as .xwb.

## 5. Levels using pack tracks

The level editor lists installed packs' tracks (`musicpack.installed_tracks`) in the music lists. `build_package`
leaves the banks of any cue that an installed pack has out of the chapter (also the player's own `BGM_U_` tracks
once they are in an installed pack: two banks of one name can't both be in the game) and records
`music_packs: [{id, title, cues}]` in the build and the chapter manifest; the Mod Loader's missing-music warning names
the pack.

## 6. In-game tests (waiting for the user's go-ahead)

Wrexxial v0.6.0, under the shared test lock, game closed after each:
1. The converted Blue pack installed from the Mod Loader: its 20 tracks are in the game's music list with their
   titles, and play.
2. A pack exported from the Music tab with a library PCM track and an imported XMA track: both play, the XMA one
   loops.
3. A level whose stage music is a pack track: plays with the pack installed; without it the Mod Loader warns.
4. (Needs the Xbox 360 SDK) a track encoded with xma2encode plays and loops seamlessly.
