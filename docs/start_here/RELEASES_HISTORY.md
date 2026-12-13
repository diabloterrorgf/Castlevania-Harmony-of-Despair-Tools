# Releases: history

Moved from START_HERE 2026-12-05 (word for word).


**Status 2026-12-04 ~23:08 KST: latest 0.7.3-SUPERALPHA, published** on GitHub (`v0.7.3-SUPERALPHA`, prerelease;
snapshot 7e642cc): 0.7.2 plus its game tests; its notes keep 0.7.2's (user). Branch `release/0.7.3-superalpha`
442b6ba = main 757418d + the version commit (worktree `work/release073`); main b048674. Proxy: 0.7.2's boot-checked
dxgi.dll, kept by build_exe (md5 8e353029). v0.7.2 stays on GitHub (cancelled, kept). Owed: two players online.
Git Bash `sed -i` strips CHANGELOG.md's CRLF.
Handover from the "Nathan release fix" side session (2026-11-25 to 2026-11-28, started by the CVHDmods plan session).
It found why the released tools broke Dana's ported mods for players, made the fixes, and built 0.5.1, 0.5.2 and
0.5.5-SUPERALPHA (0.5.3 and 0.5.4 were built by another session; summarised here so the list is whole). Everything
below is committed (never pushed); nothing is left uncommitted. The project's entry point is
`MAIN_COORDINATOR_START_HERE.md`.


**Release gate (2026-12-01, K7, 08b5594):** the built-in Glyphs (v7), Shield Rod (v6) and Familiars (v8) mods now run
as behaviour scripts. The next release must ship a proxy with the behaviour engine + hodkinds 1 + menu-icons, or these
three mods stop working. The release switches are flipped on main (2026-12-01): NATHAN_HOST_IN_MOD (9bafa05),
JUMP_BOOTS_IN_MOD, KINDS_IN_MOD and cotmkit.SCRIPTED; collision-shapes.hodmod (v8) and cotm-enemies.hodmod (v4,
scripted, no compiled code) are rebuilt. They all need the release proxy (engine + hodkinds 1 + menu-icons).
tools/hodproxy/build.cmd (the tools' installed proxy in tools/bin) built without the engine until 6ff374b (2026-12-01);
it now builds with HOD_FEATURE_BEHAVIOUR + Lua/wasm3 like work/behaviour_dev/build_proxy.cmd (sections identical to the K7
test DLL md5 e45f9377). tools/bin is still the old 03:07 build; the next tools/build_exe.py run rebuilds it.

## Releases

| Version | What it fixed | Built from | On main | Outputs |
|---|---|---|---|---|
| 0.5.1-SUPERALPHA | module sources missing from the package; the proxy's masked fingerprints | branch `release/0.5.1-superalpha` aa46896 (worktree `work/release051`) | 8d71c5f (proxy 2f297f8, bef9b3d, 050f72c before it) | `dist/`: zip/7z, `github-release-0.5.1-SUPERALPHA/`, DISCORD_, RELEASE_NOTES_ |
| 0.5.2-SUPERALPHA | chest chances /10; Sword Card arrows (`font-glyphs`); familiar card icon (`sotn-card-icon`) | branch `fix/chest-chances-arrows` b89007b (worktree `work/fix052`) | abab642 + 6173e70 | `dist/`: zip/7z (7z sha256 8843bdb7...), `github-release-0.5.2-SUPERALPHA/`, DISCORD_, RELEASE_NOTES_ |
| 0.5.3-SUPERALPHA (other session) | XMA music import in the Level Editor's Music dialog; a re-exported level (`name (1).hodchapter`) replaces its older export in the Mod Loader, so new music no longer needs another chapter number | branch `release/0.5.3-superalpha` 21195ec (worktree `work/release053`) | f0619d5 (cf9b348, 82a0cf8 before it) | `work/release053/dist/` only: zip/7z, DISCORD_ (no GitHub folder, no release notes) |
| 0.5.4-SUPERALPHA (other session) | CotM enemies: Cerberus' fight starts the level's boss music | same branch 75b2d4a (9607244 + release) | e36aa19 (3022e5a) | `work/release053/dist/`: zip/7z, DISCORD_, `HoD-Editor-Cerberus-boss-music-hotfix.zip` |
| 0.5.5-SUPERALPHA | clone building maps folders' 8.3 forms (a player's module was refused for leaking `C:\Users\NAME~1\...`); the privacy error names the leaked path, redacted | branch `release/0.5.5-superalpha` c97b2f6 = 0.5.4's 75b2d4a + 70ca2a9 + release (worktree `work/release055`) | a3779be + 553acb9 | `dist/`: zip/7z (7z sha256 a00d7e74...), `github-release-0.5.5-SUPERALPHA/` (its description also covers 0.5.3/0.5.4), DISCORD_, RELEASE_NOTES_ |
| 0.6.0-SUPERALPHA (coordinator 9) | the whole Unreleased list: behaviour engine + WASM AOT tier, host-only Lua Nathan v7, scripted CotM v4, collision-shapes v8, no compiled Dana code; 4 Opus max reviewers, 8 MAJOR fixed (9373944, ddc859d, 73c19cc) | branch `release/0.6.0-superalpha` 37e0760, built **from main** | 1af2bc0 + 37e0760 | `dist/`: zip 83.5 MB, 7z (sha256 f89a7015...60ae), `github-release-0.6.0-SUPERALPHA/`, DISCORD_ (3 messages), RELEASE_NOTES_ |
| 0.6.1-SUPERALPHA (hotfix) | `host-module-func` finds leaf functions (Dana's dllShanoa report, 5ec8b1b); Add takes an update of a built-in mod (cc9f4da, 05535b5, 1ae5747); package ships examples/wasm and five research specs | branch `release/0.6.1-superalpha` 1d70318 = 37e0760 + cherry-picks (worktree `work/release061`) | 9c7d782 | `dist/`: zip 84 MB, 7z (sha256 996dd74f...beeb), `github-release-0.6.1-SUPERALPHA/`, DISCORD_ (1 message), RELEASE_NOTES_; packaged loader smoke-checked (11 built-ins) |
| 0.7.0-SUPERALPHA (published 2026-12-03) | the Unreleased list after 0.6.1 (see its RELEASE_NOTES_) | branch `release/0.7.0-superalpha` e95f7f8, built **from main** (worktree `work/release070`) | c1755c4 | `dist/`: zip 85 MB, 7z (sha256 0ed3c57c...1719), RELEASE_NOTES_, DISCORD_; GitHub `v0.7.0-SUPERALPHA`, source snapshot 04534d8 |
| 0.7.1-SUPERALPHA (published 2026-12-04) | everything after 0.7.0: patrol paths, enemy-switch groups, one-way collision, statuses, armour abilities; 0.7.0's boss rules and gimmick tags that were off; co-op sync of scripted enemies. Opus max review 69354b2: 3 MAJOR fixed (97f9d50, d252657, 18a74f2) | branch `release/0.7.1-superalpha` f787d68 = main 284983e + the version commit, built **from main** (worktree `work/release071`) | 102b83d | `dist/`: zip 85 MB (sha256 5c767c04...3426), 7z 50 MB (sha256 30c1c8a5...8700), RELEASE_NOTES_, DISCORD_ (3 messages); release proxy boot-checked in the game; packaged loader answers `/api/state`; GitHub `v0.7.1-SUPERALPHA`, source snapshot 6c2a19e |
| 0.7.2-SUPERALPHA (published 2026-12-04, then cancelled by the user; kept on GitHub) | everything after 0.7.1: online `hod.draw` (online players get owner slots 8-15, 726c9cc), `air_jumps` restarts on every landing, pre-loader familiar cards moved to their numbers, Julius-host whip art, seat 12 pooled, host `select_voice` + menu `select-confirm`, CotM/Rusty `rom-icon`, `item_slots` sub-weapon characters, evmod.c committed (bb154d6). Opus max review 102b83d..726c9cc (4 reviewers + a Sonnet test run): 0 MAJOR | branch `release/0.7.2-superalpha` 285e9f0 = main 726c9cc + the version commit, built **from main** (worktree `work/release072`, junctions inside: unlink them before removing it) | 042e978 | `dist/`: zip 85 MB (sha256 d8909a48...29bf), 7z 50 MB (sha256 4edbe055...bdf4), RELEASE_NOTES_, DISCORD_ (2 messages); release proxy boot-checked in the game (37 hooks); packaged loader smoke-checked; GitHub `v0.7.2-SUPERALPHA`, source snapshot 207e552 |
| 0.7.3-SUPERALPHA (published 2026-12-04) | no code change after 0.7.2 (726c9cc): 0.7.2's new parts game-tested (icons ad702cc, seat 12 f1bc34e, sub-weapon mask bf74461, Julius whip hold f45f437 + Magnes swing 688148a, online draws offline b6ba0df); CHANGELOG "Tested since 0.7.2" (0f12a26, 757418d); notes and Discord keep 0.7.2's (the user's rule). Docs review (Sonnet): 1 MAJOR fixed (abfa991) | branch `release/0.7.3-superalpha` 442b6ba = main 757418d + the version commit, built **from main** (worktree `work/release073`, junctions inside: unlink them before removing it) | b048674 | `dist/`: zip 85 MB (sha256 115fe8b9...00c0), 7z 50 MB (sha256 b2f32ddf...c4d2), RELEASE_NOTES_, DISCORD_ (3 messages); proxy = 0.7.2's boot-checked dll (md5 8e353029, kept by build_exe's source stamp); packaged loader smoke-checked; GitHub `v0.7.3-SUPERALPHA`, source snapshot 7e642cc |
| 0.8.0-SUPERALPHA (published 2026-12-05; planned as 0.7.4) | everything after 0.7.3: Start Instance 2-6, local guests, the bench (more than four characters, online with an Axe Armor stand-in), Build a character (+ native moves, v0.31 attack), Character from a ROM, art/sound from many more games, modder tools, the generic proxy. Opus max review release/0.7.3..c50e3231: 0 MAJOR; packaging fix 4b9b003c (Sonnet clean) | branch `release/0.8.0-superalpha` 76e7557d = main fbcbcb90 + AI reference, version, packaging fix, snapshot privacy fix, built **from main** (worktree `work/release074`, junctions inside: unlink them before removing it) | 76e7557d (fast-forward) + the Unreleased heading | `dist/`: zip 91 MB (sha256 1a5ad0af...efde1a), 7z 54 MB (sha256 6172c5d6...d8a8), RELEASE_NOTES_, DISCORD_ (3 messages); proxy md5 6d455549 boot-checked (41 hooks); packaged loader answers `/api/state` 0.8.0-SUPERALPHA; GitHub `v0.8.0-SUPERALPHA`, source snapshot 0c7f135 |
| 0.8.1-SUPERALPHA (published 2026-12-06; first planned as 0.8.0-SUPERALPHA-hotfix 1) | Odyssey's reports (script art every stage, menu_footer on the Martial Arts page, spec v0.32), Ender Belmont's instance mod items fix, new: each instance keeps its own saves and mod saves + Settings > Instances copy. Opus max reviews: ba59e56c/5101c434 clean; 5101c434..36b18726 1 MAJOR (instance roster rows) fixed in 2319b365 (Sonnet 2 clean, not game-checked) | branch `release/0.8.1-superalpha` 3d6a9678 (worktree `work/release081`) | dcfeae1 | `dist/`: zip, 7z, update-over-0.8.0 zip (13 files), RELEASE_NOTES_, UPDATE_README.txt, DISCORD_ |
| 0.9.0-SUPERALPHA (published 2026-12-10) | everything after 0.8.1: chapters 33-99, remote mirror stream, 64 clone slots, many Only-my-AI copies and AI actions, AI view overlay, Game-sense in the package, many script calls and fixes. Opus max review 0794697f..4a022ab4 (4 reviewers): 5 MAJOR fixed (1a15913b AI seed online, 388a26e4 stage-list stop out of DllMain, 2c939d73 Game-sense x3); 5 stale tests fixed 27ec3d35 | branch `release/0.9.0-superalpha` = main 2c939d73 + 5b3f1819 + 2636fe65 + the f45d50cb scrub, built **from main** (worktree `work/release090`, junctions inside) | a923b3f | `dist/`: zip 98 MB (sha256 772dbc6f...4318), 7z 57 MB (sha256 19369a66...eecd), RELEASE_NOTES_, DISCORD_ (5 messages) + DISCORD_..._FIXES (Discord only); proxy md5 8715d0dc boot-checked (GTC 6, b4533744: 86 hooked functions); packaged loader answers `/api/state` 0.9.0-SUPERALPHA; GitHub `v0.9.0-SUPERALPHA` |
| 0.9.1-SUPERALPHA (published 2026-12-12; minor release, the user's version number) | everything after 0.9.0: wide levels online past tile 409 (official DLC bosses, clones), overlay layer + debug panel, practice mode, hot reload, Enemy Maker Timeline + Make variant, Character Builder move graph, mod profiles / Overlaps / Check for updates, hodtools new/pack, hod.mastery. The user's 36 Enemy Maker builds rebuilt first (35 built, 1 empty). Opus max review 74a08635..126866bc: 2 MAJOR fixed (95d6972e charmoves repeat cap + cue '-'); API index fix 07d47891; Sonnet fixes 2 clean | branch `release/0.9.1-superalpha` 50f958e9 = main 126866bc + version/CHANGELOG + cherry-picks (worktree `work/release0100`, junctions inside) | d6f99c1 | `dist/`: zip 100 MB (sha256 8c895b77...d4db), 7z 58 MB (sha256 2d508365...090c), RELEASE_NOTES_, DISCORD_ (5 messages); proxy md5 7cfc9c39 boot-checked (GTC 11, 68f58cc2); packaged loader answers `/api/state` 0.9.1-SUPERALPHA; GitHub `v0.9.1-SUPERALPHA` |


Also made: `dist/HoD-Editor-0.5.0-SUPERALPHA-hotfix2.7z` (0.5.0 players: the two src folders and three .py files;
superseded by 0.5.1). Investigation log for 0.5.0-0.5.2: retired 2026-12-06 (`git show 8cbbef5a:docs/start_here/releases/RELEASE_050_NATHAN_MISSING.md`);
its facts are below and in `docs/research/proxy_notes/KNOWN_BUGS_HISTORY.md`.


## What was wrong, and the fixes

1. **Nathan / CotM enemies "can't be on" (0.5.0: [Errno 2] ...nathan_module.cpp, then ...playermodule.py).** The
   compiled package shipped neither `tools/nathanmodule/src` nor `tools/cotmmodule/src`, and
   `playerhost.build_step_files` hashed .py files the compiled program doesn't have. Fixed in 0.5.1: build_exe
   `DATA`/`MODULES`, `make_package.BUILD_INPUTS` + `missing_build_inputs` (the build refuses a package without them;
   `tools/test_make_package.py`), `playerhost._step_file_digest` (compiled program: keyed by the version),
   `code_missing` / "reinstall the tools".
2. **The HoD proxy's features off on almost every PC (0.5.0).** The hub fingerprinted hooked functions over raw host
   bytes, and each player's Setup build embeds its own `__FILE__` paths, so displacements differ. Fixed by the HoD
   proxy session (masked fingerprints, `hubmasks.h`, `gen_hubmasks.py`; a changed function is hooked anyway with a
   `features: warning:` line). The Mod Loader shows those lines under each mod that is on (`hodmods.proxy_note`).
   Boot-checked 2026-11-25 on `game_release`.
3. **Chest chances 10x (0.5.2):** the game multiplies a treasureBox chance by 10 (`sub_823AA600`: `mulli r11,r11,10`)
   and rolls out of max(total, 10000). All ported chest entries divided by 10; the guides say a chance counts in
   thousandths.
4. **Sword Card arrows (0.5.2):** recipe kind `font-glyphs` (`hodlib/font_glyphs.py`, Dana's font_arrows.py) adds the
   eight arrows to the three Latin fonts of the player's font.arc.
5. **Familiar cards' icon (0.5.2):** resource kind `sotn-card-icon` (`hodlib/item_icons.py`) puts SotN's card icon into
   free cell 81 of the base `data/gimmick/icon/icon00_sub.dds`.
6. **Clone module refused for privacy (0.5.4 report, fixed in 0.5.5):** "the built module still holds the path of your
   user folder and your Windows user name". A player's user name was longer than 8 characters; the packaged tools saw
   their own folder under 8.3 names, and `enemymodule._prefix_maps` mapped folders in their long form only, so the
   CotM Poison Worm module kept `C:\Users\NAME~1\...\HODEDI~1\tools\cotmmodule\src\...` in `__FILE__`. Now every
   folder (user folder, tools, clone kit, toolchain) is mapped as given, long and 8.3; the error shows the leaked path
   with `%USERPROFILE%` / `<user name>` (`private_found`, `leak_message`; `tools/hodlib/test_leak_message.py`).
   Reproduced with the bundled clang (old maps leak, new don't).

Music reports handled along the way (no code change by this session): the save's per-chapter music is cleared on
install since 0.5.0 (`66a796e`, savemusic.py); 0.5.3's re-export fix covers the "only another chapter number helps"
case. A player's savedata.dat had no saved music for their chapter 12; the Level Editor music session's leads were
sound memory (big PCM tracks; "Bigger sound memory", or 0.5.3's XMA import) and old copies of a level.

## Not tested

- In the game: 0.5.2's arrows and card icon on screen, the new chest rates in play.
- A clone build (Nathan or the CotM enemies) from a packaged install on a PC whose Windows user name is longer than
  8 characters (this PC's is short): 0.5.5's fix is proven only by the clang repro.
- A full clone build of Nathan from a fresh packaged install.
- The HoD proxy is unchanged since the 0.5.1 boot check (0.5.2-0.5.5 didn't touch it).

- **GitHub:** 0.5.3 and 0.5.4 have no GitHub folder; 0.5.5's covers them. Nothing has been uploaded by these sessions.
- **Worktrees to clean up:** `work/release051`, `work/fix052`, `work/fixleak` (its `fix/leak-message` 6de9422 is on
  main as a3779be), `work/release053` (the other session's; its `dist/` holds the only 0.5.3/0.5.4 outputs: copy them
  to `dist/` first), `work/release055`. Each holds junctions (toolchain, external; fix052 also recomps and
  work/cvhdmods_dl) and fix052 hard links to the SotN CHD and two ROM zips: delete junctions with
  `[System.IO.Directory]::Delete` before `git worktree remove`. The branches `release/*` and `fix/*` can go after.

