# Game test results 2026-12-05 12:51-13:00 KST Voice language: Soma's bank on a fast start (slot 23, coordinator 14)

Copy recomps\wrexxial\game_vb + kit work\vb_kit (git archive HEAD tools), proxy md5 7115cec9bfa310474d606de8bb4d3776 (tools\bin's), `play_chapter --number 1 --character 0 --no-mnk --keep-proxy --start-env` (fast start, 11.6 s), one ViGEm pad, Mod Loader with voice-language (option soma = ja, which sets the tags SOMA and SOM) and pad-message-box on. Log: `pad-message-box: on`, `Voice language: 1 of 20 choices differ`, `features: on (behaviour: 44 hooks ...; self-check passed)`.

| Check | Result |
|---|---|
| Fast start, both tags set: Soma's Japanese bank queued | **PASS**: `voice language: bank game:\data\sound\VX_SOMA queued in Japanese` |
| Select-screen start | not rerun (passed at 00:48 with the same mod) |

Cause of the earlier miss (SB run B, 06:20): that run set only `SOM`. A tag matches whole, so the bank `VX_SOMA` (tag `SOMA`) never matched. Not a fast-start or timing bug (the mods load at the proxy's first game call, before any bank hook). Doc only: bh_sound.h and the spec now say to set both tags. Game PID 26856 stopped; pad daemon quit; copy and kit removed; lock released.

# Game test results 2026-12-05 06:46-06:50 KST clone-kit re-check: Gaibon walls with room, Dracula's visible turn (coordinator 14 slot 21, Reserve 23)

Copy recomps\wrexxial\game_r23, proxy built from 46df6b5d (pad-message-box: on in hodproxy.log), --no-mnk, one ViGEm
pad. Library clones "zz r23 gaibon" (DLL_TDEJG) and "zz r23 drac" (DLL_J52QJ) built with the kit at engine a8da42b8867d;
level lvD3 (stage09_99, chapter 32). The export gave no warnings (the new walls-room note stays quiet with room).

- **Gaibon (item 1), ceiling at row 40 (80 px of room for its 72 px box): PASS.** It got its box at the start, landed at
  y 696, its push held at the pen wall (x 767), `up` held under the ceiling (y 687); with walls off it rose through the
  ceiling and landed on top of the block (y 600.5); the second push held at the wall again.
- **Dracula mode 2, `every 2: turn` (item 69): PASS.** Parts 1 and 2 shown, part 0 hidden; both parts' flips go 0 / 2
  with +17704 (+1 / -1). The drawn body turns: his caped stand is nearly symmetric, but its collar detail sits right of
  centre at side +1 and left of centre at side -1 (frames t 6.1 and 7.5).

# Game test results 2026-12-05 06:17-06:20 KST Level Editor: tiles and backgrounds from your own ROMs (coordinator 14 slot 15)

Copy recomps\wrexxial\game_rt + kit work\rt_kit (the tools of c6cd807's tree), started through play_chapter with the
kit Mod Loader's start env, no mnk, one ViGEm pad, `pad-message-box: on` in hodproxy.log, HEAD proxy (md5 7115cec9).
The level: Dawn of Sorrow (USA) sector 0 room 16 layer 0 imported at scale 2 as a ROM tileset (776 tiles, 128x48
cells) and painted into the bg layer (3048 cells); Aria of Sorrow (USA) sector 0 room 15 layer 2 as `far_rom`
(tiled). The ROMs are the zips in the checkout root, picked in the kit (`romtiles.add_source`).

| Check | Result | Notes |
|---|---|---|
| Export strips the art | **PASS** | the .hodchapter (format 12) carries `package/romtiles.json` (bg tileset + far recipe); manifest `needs_roms` lists both games |
| Install redraws from the ROMs | **PASS** | the kit Mod Loader installed it as chapter 12 (package 21, stage21_00) with no warnings |
| bg tiles in game | **PASS** | the DoS room (towers, dead trees, the hanging body, stumps, pines) drawn as the editor renders it |
| Far background in game | **PASS** | the AoS layer drawn behind it, tiled, the same picture as the editor's |
| Runs | **PASS** | the stage timer ran and both layers stayed drawn while moving |

Launches 06:18 (asked for stage12_00: not a stage name, the game stayed at the menu) and 06:18 (stage21_00), each
closed by its own PID; pad daemon stopped; copy, kit and test level deleted; lock released. Captures: side-session-notes
`local_de363c0a-...\rom_tiles_game_check\` (shot1, shot2, ref_dos, ref_aos .png).

# Game test results 2026-12-05 06:07-06:16 KST Character from a ROM: Jonathan from the PoR ROM, chapter 1 (RC-G1, coordinator 14 slot 14)

Copy recomps\wrexxial\game_rc + kit work\rc_kit (the romchar worktree's tools, 7ab7db1 plus the fix below; the
clone kit junctioned from work\clonekit), started through play_chapter with the kit Mod Loader's start env, no mnk, one
ViGEm pad, `pad-message-box: on` in hodproxy.log. The mod was made in-process by `romchar_api("build")` (the dialog's
button): Castlevania - Portrait of Ruin (USA).zip, jonathan-por on the jonathan host (368 frames, 47 pages; 26 files
taken from the ROM), turned on, the seat-13 clone built, chapter 1 as seat 13.

| Check | Result | Notes |
|---|---|---|
| Body draws (first try) | **FAIL** | invisible player: the folder `take` put the body at `chost13/p_body.opd`; the seat's clone loads `chost13/p_ch13.opd` (the stock host test character installs that name and drew in the same copy). Maria on the Jonathan host (7 pages) was invisible too: not the page count |
| Body draws (fix) | **PASS** | recipe opd `p_rmchr.opd`, a second make entry takes it by name at `chost/p_body.opd` (one run), seat_names -> `chost13/p_ch13.opd`; Jonathan drawn standing in chapter 1 |
| Walk, jump, crouch | **PASS** | frame sequences (0.08 s): walk cycle, jump rise and fall poses, crouch |
| Whip attack | **PASS** | the whip swing drawn; it hit a zombie (blood, damage 8) |
| Hurt | **PASS** | walking into zombies: knockback pose, damage 5 |
| No voice bank | **PASS** | the mod carries no VX_CH13 bank: no crash on hits taken or given; silent |

Launches 06:08 (Jonathan, before the fix), 06:10 (Maria), 06:11 (Maria, palette copied under the host's name: still
invisible), 06:12 (stock Jonathan host test character: drawn), 06:15 (Jonathan, fixed), each closed by its own PID;
copy and kit deleted, lock released. Captures: side-session-notes `local_de363c0a-...\rc_game_check\` (j1, walk, jump,
crouch, attack, hurt .png).

# Follow-up 2026-12-05 (offline, Reserve 23): the Gaibon FAIL and Dracula's turn in the section below

- **Gaibon (item 1): not an engine bug; the test layout.** Its walls-on box (enemyclone.FLY_BOX -15, -31, 15, 41) is
  72 px tall; the pen's low ceiling (row 41, bottom y 672) left 64 px above the floor. The engine's box check
  (hodai_engine.cpp, lift_step) lifted it 4 x 8 px (735 -> 703, as read), the feet's push (-9) was fine, but its top wall
  points (5 for 72 px, the top at y - 27 + push = 667) fell in the ceiling block with the cell beside them toward the
  body solid too: "deep in a wall", so no box and a retry every 8 frames, flying on without collision meanwhile, as
  designed (the game itself would freeze a box that starts inside a solid). That is how it crossed the pen wall; it got
  its box at x 712, clear of every ceiling. Guide row for `walls on` now says so. Re-check owed with a ceiling at
  row 40 (room for the box).
- **Dracula, mode 2 (item 69): engine fix.** The "only my AI" start showed part 0 (anim 5, another body), while in
  forms 0 and 1 his body is parts 1 and 2 (mode 1 read: part 0 hidden, parts 1 and 2 shown) and his turn function
  flips only those. The start now shows the parts of his form (dracula_parts, the turn function's own mask; part 0 for
  a form it does not know). Re-check owed: lvD3 (Gaibon under row 40, Dracula mode 2 `every 2: turn`).

# Game test results 2026-12-05 05:42-05:54 KST owed items 247, 251, item 1 (clone kit), 66-72 and 85 (Reserve 23, coordinator 14 slot 12)

Fresh copy recomps\wrexxial\game_r23 (deleted after); proxy built privately from HEAD 4d465fd tools/hodproxy (md5 e244f31abf94f8435f386dcd965f0bcd: pad-message-box, hodkinds, oneway-walls), passed with Play's `--proxy`; hodproxy.log: `pad-message-box: on`, `oneway-walls: 1 hook`, self-check passed. --no-mnk, one ViGEm pad, Jonathan (character 2, his default Knife). The editor server ran on the copy (PID 49864), 9 launches, each closed by its own PID. The DLC clones were built with the clone kit (`HOD_CLONEKIT=1`, work\clonekit\wrexxial-v0.6.0). Only 6 clone guest addresses were free (the library's 32 are taken), so item 1 ran on a bat and a Gaibon (no Legion) and item 72 on Ryukotsu and a zombie (no Death); the six library entries "zz r23 ..." were deleted after.

Test harness note: a sub-weapon press (B) only fired right after the player turned around. The first B of a launch, and a second B without a turn in between, did nothing. Reruns turned away and back before each throw.

| Item | Result | Notes |
|---|---|---|
| 251 item drop on a player-only flight | **PASS** | two armc02 copies (HP 1, Potion at 100%) hanging over a player-only "^" and over a stock filled "^", each killed with the Knife: the Potion from the player-only one fell through the peak and lay on the floor under it (y ~735); the one over the filled peak rested on its top (y ~672). Falling through is what ONE_WAY_COLLISION.md section 5 expects. First try: the bats hang from the ceiling above them (snapped to y 16, then y 608 under a 1-cell ceiling, out of the Knife's line at feet - 37 px); a ceiling at row 36 put them at y 592 |
| 247 shots through one-way walls | **NOTED** | Knife, room 2 (the room the collision-shapes table covers): **no wall stops it**: thrown right it passed L1 (oneway-wall-left, both from 320), R2 (oneway-wall-right) and the stock solid C2 (from 520, 620 and 320); thrown left it passed L1 (from 520 and 632). Thrown left, every knife stopped with a spark at col 12 (x 192-207, room 1, outside the table so not a one-way wall there): the same with that wall made stock solid (variant run), so walls in room 1 stop it and walls in room 2 do not; why is not known (not a one-way-wall effect). Whip: reaches over L1 as over any wall (no wall check). Player for reference: walked right through L1, held walking right at R2 (x 635) and walking left at L1 (x 468). Enemy shots: not run (no shots aimed at the player; nothing to aim at the walls in this level) |
| 1 flyer walls box, bat (clone kit) | **PASS** | walls on at floor level (y 735 -> 728), pushed left: held at the pen wall (x 456); up with gravity off: held under the low ceiling (y ~679); walls off: rose through it to y 592; walls and gravity on again: fell and landed on top of the ceiling block (y 648); push 2: held at the wall |
| 1 flyer walls box, Gaibon (clone kit) | **FAIL** | walls on (y 735 -> 703), but gravity stayed off (+553 = 0) until the push; pushed left it flew through the stock solid pen wall at x 768-783 into the bat's pen (x 808 -> 623; seen in the frames). There, rising with gravity off and walls on, nothing was above it; walls off, then gravity on: it landed on the floor (y 696.6); push 2 was held at the bat pen's ceiling block (x 623). So its box stops it after landing, not on the first push. Owner: Enemy Maker / DLC engine |
| 1 Dracula standing, mode 1 and 2 | **PASS** | mode 1 (extend, his own AI): walked and turned at y 736 for 40 s; mode 2 (replace, `every 2: turn`): stood at y 736 for 45 s |
| 66 zombie turns, mode 1 and 2 | **PASS** | mode 1 (extend, `move patrol 2` + `every 2: turn`) and mode 2 (replace, phased script): after each turn +17608 = -1.0 / 1.0, part 0's flip 0 / 2 with it, +568 = -4 / 4, +616 = 1; it walks the new way (vx -120 / 120) |
| 67 Warg turns, mode 2 | **PARTIAL** | `every 2: turn`: +17608 = -1.0 / 1.0 and part 0's flip 0 / 2 at each turn; part 0's +104 read 6 / 7 at the 2 s samples (not -1: s178's -1 may be overwritten by its next frame, not judged); the script has no walk, so "walks the way it is drawn" was not run |
| 68 Ryukotsu patrol + anim, mode 2 | **PASS** | `move patrol 2` with `anim` 4..10 every 1.5 s: part 0 played 4, 5, 6, 7, 8, 9, 10; its flip stayed 0; +17640 = 191 walking left / 63 walking right; the patrol turned at both pen walls (x 967 and 1264 in a pen of 944-1295) |
| 69 Dracula turns, mode 2 | **PASS (report)** | +17704 = -1.0 / 1.0 every 2 s; form +17624 = 0 and parts 1 and 2 flip 0 / 2 with it. Drawn: **the visible body does not turn** (same picture and facing in frames at 21, 23, 25, 27, 29 and 31 s) |
| 70 speeds through s123 | **PASS** | zombie (mode 2): `move forward 2` = 120 px/s (2 px a frame); `jump 48` rose from y 735 to 687 (48 px); `gravity off` / `on`: +553 0 / 1; `walls off`: dropped through the floor (y 735 -> 5758 by the end). The DLC engine's +689 stayed 0 in the read |
| 71 anim 3 on a zombie, mode 2 | **PASS** | part 0's animation 3 for 6 s while stopped (the start's full-size check not judged from the zoomed-out frames) |
| 72 shots through PushEffect | **PASS** | Ryukotsu (mode 2, `every 2: shoot "fireball" speed 2 angle 0`) and the zombie: small fireballs came out at floor height every 2 s and flew right (frames at 22.1 and 23.7 s). Death not run |
| 85 after the pointer-argument frame change | **PASS** | covered by the same build: Ryukotsu shoots (72), `move forward 2` = 2 px a frame (70), the bat with `walls on` gets its box (item 1 bat) |

Artifacts: scratchpad (deleted after); harness run.py / analyse.py / mk247.py / mk251.py / mkdlc.py in the Reserve 23 session.

# Game test results 2026-12-05 03:49-03:55 KST Enemy Maker: an enemy made from scratch drawn from the player's ROM (ROM enemies part 2, 32242c2)

Fresh copy recomps\wrexxial\game_re + kit work\re_kit (git archive HEAD 0e65d52 tools + the pack_needs fix below), proxy tools/bin md5 7115cec9bfa310474d606de8bb4d3776, pad-message-box on (hodproxy.log `pad-message-box: on`), --no-mnk, one ViGEm pad. The example `examples/rom_enemies/Skeleton__CotM_-zrcsk.hodenemy` (Circle of the Moon's Skeleton, its frames references into the USA ROM) with a ROM sound "Hit" (CotM song 355) on its hurt and hp 400, built for Wrexxial, placed in a penned level, exported as a .hodchapter and installed through the Mod Loader's functions.

| Check | Result | Notes |
|---|---|---|
| The .hodchapter carries no ROM art | **PASS** | its enemy files are own.json and the XEX only; the manifest's `needs_rom` names the CotM USA ROM |
| Mod Loader card and Install without the ROM | **PASS after a fix** | first run: the card listed no need and "Choose your copy…" answered ready without asking (only the install-time check refused). Cause: `ownrom.pack_needs` read the recipe's own section, which in a built chapter holds only the ROM summary; the ROM block is in the build's own.json `rebuild` record. Fixed (pack_needs reads it; selftest rompackage now checks the card and the refusal). After: card `ready: False`, Install refused with "needs your Castlevania: Circle of the Moon (USA) ROM ... choose it with "Choose your copy…" on its card first" |
| "Choose your copy…" | **PASS** | the dialog asked for `dump:gba-rom` (answered with the ROM zip); the store was taken, the card turned ready |
| Install draws it on this PC | **PASS** | chapter 12 / package 20: p_zrcsk.opd, f_zrcsk.csr, c_zrcsk.col drawn, VX_/VXJ_ENEMY_O_ZRCSK banks built, the module registered (hodproxy.log `registered dll/enemy/dll_zrcsk.dll`) |
| In the game: drawn and walking | **PASS** | the grey CotM Skeleton stood in the pen and walked its patrol (x 163 -> 207 over 3 s) |
| In the game: takes hits | **PASS** | Soma's sword put damage numbers over it (three swings, frames 5-7 of a 0.25 s sequence) |
| ROM hurt sound heard | NOT JUDGED | no audio capture; the bank holding it was built at install |
| No crash | **PASS** | about 3 min in the stage; closed by its PID 51492 (a first launch, 55576, given the project's stage name instead of the installed stage20_00, closed by its PID too) |

State: game closed by PID, pad daemon quit, test enemy and project removed, copy and kit removed, lock taken 03:49 and released 03:55.

# Game test results 2026-12-05 02:41-03:05 KST voice language: a real Death fight and host seats 12, 14, 15 (reserve session for coordinator 14)

Fresh copy recomps\wrexxial\game_vb + kit work\vb_kit (git archive HEAD tools, HEAD 78bced3), proxy built from that HEAD (md5 8ebf2ea2364fcb9139534c530bd30eb2; includes the 0f76d80 log wording), the Mod Loader's start (in-process, the repo's .venv). One ViGEm pad for the menus, no keyboard/mouse mode.

Seats: `make_test_character.py` (Simon host) built for seat 12, 14 and 15 (the script's SEAT constant from an environment variable in the kit copy; mod id and UUIDs renamed per seat) with `select_voice` {bank VX_DEATH, cue VX_DEATH_LOSE1, cue_ja VX_DEATH_ATK1}; one seat's mod on at a time, voice-language with that seat's row = Japanese (others "game's setting"), the game in English; Character Select, the host's entry, A, A.

Boss: voice-language with Death = Japanese and Dracula = Japanese, the game in English; `play_chapter.py --stage stage00_07` (Chapter 5, Death's stage; fast start, `--no-mnk`, `--start-env` from the Mod Loader's start, `--proxy` the build above). The player (Soma) was moved into Death's room by writing his position floats (player+2260 / +2264; the memory x is the stage placement's x / 2: Death's placement (4216, 573) -> x about 2108), nothing saved.

| Check | Result | Notes |
|---|---|---|
| Seat 12 row (= Japanese, game English) | **PASS** | `behaviour: select voice of character 12: VX_DEATH_ATK1 played (...)`: the `cue_ja` (not `VX_DEATH_LOSE1`) |
| Seat 14 row | **PASS** | same, `character 14: VX_DEATH_ATK1` |
| Seat 15 row | **PASS** | same, `character 15: VX_DEATH_ATK1` |
| Real boss: Death's bank | **PASS** | the stage's own Death queued his bank in the chosen language: `voice language: bank VX_DEATH.xsb queued in Japanese` |
| Real boss: Death's cue | **PASS** | in the fight (the player was moved into his room, he attacked and killed the player: `first death`): `voice language: cue VX_DEATH_ATK9 played as VXJ_DEATH_ATK9` |
| Dracula | NOT RUN | the Death fight covers the boss rows' shared code (the tag from the name, the swap in 82591818); Dracula's stage (stage00_08) was not played |
| Online | NOT RUN | |

Harness notes: a Mod Loader started in-process leaves a host build's `_building` mark behind when the process ends before the build finishes (remove the mark, rerun with the process kept alive); the Mod Loader's sync keeps listing an unrelated "DLL_ZzPtL ... not installed through the editor" note (an old test level in the copy), so a wait loop must test for "being built" only; `build.cmd` needs its own object folder when another session builds (the default `%TEMP%\hodproxy_build` is shared).

State: game closed by its PID, pad daemon quit, copy and kit and build folders removed, lock taken 02:41 and released ~03:05.

# Game test results 2026-12-05 02:39-02:41 KST Character Viewer: Soma's axe starts with the body (CHARACTER_VIEWER_DESIGN.md 9.1)

Fresh copy recomps\wrexxial\game_cvw (deleted after) + kit work\cvw_kit (git archive HEAD tools at 2a63acf), proxy built from HEAD md5 aadfe074f62804cf67a7d8e03d9c705a, pad-message-box on (hodproxy.log: `pad-message-box: on`), --no-mnk, one ViGEm pad. Chapter 1 as Soma (the copy's save has an axe equipped), 8 X presses; each fast grab (about 11 ms apart) logged the player's motion (ent+0x38) and frame id (high half of ent+0x3C) read just before and after it.

| Check | Result | Notes |
|---|---|---|
| Axe swing is state 23's axe motion | **PASS** | swings 3-7 played motion 145 (the viewer's axe motion), frame ids 128-140, then back to motion 2. Swings 0-2 did not start (motion stayed 2: the first presses right after the stage start) |
| Weapon starts on the body's first frame | **PASS** | swings 3, 5 and 7 looked at grab by grab: the first picture change after the body's frame 128 shows the new body pose and the axe (held low behind) together; no grab shows the attack pose without the axe or the axe on the idle pose |
| Weapon keys follow the body's keys | **PASS** | in swings 3-7 the picture changes once per body frame id (128, 129, 130, ...), with the axe raised, swung and laid down in the same grabs as the body. The screen trails the memory read by 1-2 grabs for both alike |
| No crash | **PASS** | about 15 s in the stage; closed by its PID 60480 |

Result: the viewer's model (the weapon's clock starts with the body clip of states 23-25) matches the game; no viewer change.

# Game test results 2026-12-05 01:28-02:20 KST Steam Castlevania collections ROM art: one art per game from the Advance, Anniversary and Dominus Collections (collections session, for coordinator 14; user OK via the coordinator)

Copy recomps\wrexxial\game_coll + kit work\coll_kit (git archive of 6affaea's tools), proxy work\vb_out\dxgi.dll (the voice-language check's HEAD build, which has pad-message-box), started through the kit's Mod Loader (`launch_game`, no mnk), one ViGEm pad, pad-message-box on (`pad-message-box: on`, answered the Exit Game box twice). Every file taken by the kit's Mod Loader from the collections' `game.exe` (X:\STEAM\steamapps\common, read only). Five local test mods (not kept): `zz-coll-icon-adv` (a carried `subweaponset.dat` pointing sub-weapon rows 0-3 and 5 at sub-sheet cells 80, 85-88, and `rom-icon` from the Advance Collection's CotM USA (AAME recipe: Nathan's card), HoD USA (ACHE: Fire Book), AoS USA (A2CE: Short Sword)), `zz-coll-icon-ann` (`rom-icon` from the Anniversary Collection's Simon's Quest (Simon's head and shoulders) and Dracula's Curse (items frame 32), on the sheet as the first leaves it; a mod has 4 sources at most), and the DS host-body mods of the DS check made again with the Dominus Collection as their dump: `zz-coll-dos` (Julius host, seat 12, Soma's animation 10, `ds-sprite`, its palette list a ROM range found by content), `zz-coll-por` (Jonathan host, seat 14, animation 1), `zz-coll-ooe` (Shanoa host, seat 13, Arma Custos, `ooe-sprite`). Proxy: `redirects: on (15 files: 15 replaced ...)`, the three hosts placed. Evidence: side-session-notes `local_de363c0a-...\` (coll_icons_compare.png, por_*.png, ooe_*.png, dos_*.png, coll_hodproxy.log).

| Check | Result | Notes |
|---|---|---|
| CotM (Advance, AAME copy), cell 80 | **PASS** | Knife shows Nathan's card in the Item Compendium |
| HoD (Advance, ACHE copy), cell 85 | **PASS** | Axe shows the Fire Book |
| AoS (Advance, A2CE copy), cell 86 | **PASS** | Holy Water shows the Short Sword |
| Simon's Quest (Anniversary), cell 87 | **PASS** | Cross shows Simon |
| Dracula's Curse (Anniversary), cell 88 | **PASS** | Bible (row 5) shows the cross item |
| Icons equal the built sheet | **PASS** | the five in-game icons look as cells 80, 85-88 of the sheet the loader built (coll_icons_compare.png: sheet above, game below); not compared pixel by pixel |
| Dawn of Sorrow (Dominus, `ds-sprite`) | **PASS** | Soma's spin frames (white coat) cycling on the seat-12 character in chapter 1, and in its colour picker |
| Portrait of Ruin (Dominus, `ds-sprite`) | **PASS** | Jonathan's DS walk frames (red coat) cycling on the seat-14 character |
| Order of Ecclesia (Dominus, `ooe-sprite`) | **PASS** | Arma Custos's crescent and beast-head frames cycling on the seat-13 character |
| Sounds from the collections (a6b53b7) | NOT RUN | offline only: the banks equal the cartridges' (Advance, DoS, PoR), OoE's re-encoded voices the same lengths |

Notes: the kit's character host build ran in the short "turn mods on" process and stopped when it exited, leaving a fresh `_building` mark that refused every later build (status alternating "being built" / "another build is using"); removing my own kit's mark and syncing from a process that stays up built it in a minute. The launcher logged `not in the game's chapter list: ... (303) (stage09_99)` from the copied user data (not this check's).

State: game closed by its PID (68192), launcher and pad daemon stopped, lock taken 01:28 and released 02:20, copy and kit removed.

# Game test results 2026-12-05 01:26-01:36 KST voice language: a boss's own row and a host seat's row (reserve session for coordinator 14)

Fresh copy recomps\wrexxial\game_vb + kit work\vb_kit (git archive HEAD tools), proxy built from HEAD plus only the comment/log fix of `behaviour_game_sound` / `behaviour_select_voice` (features.h; md5 6ef360fc2f9701e7044db609a115f770), the Mod Loader's start (in-process, the repo's .venv) with two mods on: voice-language with Death = Japanese and Host character seat 13 = Japanese (the rest "game's setting", the game itself in English), and charhost-test13 (Simon host, seat 13) with `select_voice` {bank VX_DEATH, cue VX_DEATH_LOSE1, cue_ja VX_DEATH_ATK1}. `--no-mnk` not needed (the Mod Loader's start, no keyboard mode), one ViGEm pad, the menus walked by hand to Character Select, seat 13 confirmed.

| Check | Result | Notes |
|---|---|---|
| Mod loads | **PASS** | `Voice language: 2 of 20 choices differ from the game's setting` |
| A boss's own row (Death = Japanese, game English) | **PASS (cue path)** | the confirm played the Death cue by name through 82591818: `voice language: cue VX_DEATH_ATK1 played as VXJ_DEATH_ATK1`. The cue came from the host's select voice, not from a Death fight: the boss row's tag (DEATH) and the swap are the same code a boss's own plays go through; a real Death or Dracula fight was NOT RUN |
| A host seat's row (seat 13 = Japanese, game English) | **PASS** | the select voice of seat 13 took the `cue_ja` (`VX_DEATH_ATK1`, not `VX_DEATH_LOSE1`): `behaviour: select voice of character 13: VX_DEATH_ATK1 played (...)` |
| New log wording | **PASS** | the select-voice line shows the new text (`played (nothing plays if its bank isn't loaded yet)`): the comment/log fix is in the DLL that booted |
| Boot | **PASS** | title, Start, Single Player, profile, Character Select, colour picker, confirm: no crash; game closed by its PID 57800 |
| Seats 12, 14, 15; a real boss fight; online | NOT RUN | seats share the code path of seat 13 (tag `C<seat>`) |

State: game closed by its PID, pad daemon quit, copy and kit removed, lock taken 01:25 and released ~01:37.

# Game test results 2026-12-05 01:04-01:35 KST owed Enemy Maker items 246, 19, 16, 20, 207 and item 1's base-game part (owed-tests triage session for coordinator 14)

Wrexxial game copies `recomps\wrexxial\game_ow246` (246, 19, 16, 20, 1) and `game_em207` (207), dev proxy `tools\bin\hodproxy\dxgi.dll` md5 78138101..., the editor server started on the copy with Play's start forced to no mnk, a ViGEm pad, enemies penned between kerbs, the player and enemies read from memory every few ms. Three launches.

| # | check | evidence | result |
|---|---|---|---|
| 246 | enemies against one-way walls (base-game Axe Armor copies walking on their own AI) | walls one cell wide at rows 43-45: walker P (x 960, facing left) stopped at the solid right face of W1 (left-only wall) at x ~920 on every leg; Q passed W2 going left (to 1363.6) and stopped at x ~1368 going right on every later leg; R passed W3 going right (to 1837.8) and stopped at x ~1816 going left on every later leg | **PASS** |
| 247 | shots through one-way walls | not judged: Simon's default sub-weapon (Bible) circles him and Soma's default bullet soul lands ~30 px away, so no shot reached a wall; the whip has no target; enemy shots are not allowed (user rule). Needs a straight-flying sub-weapon (knife or axe) equipped | NOT JUDGED |
| 19 | a killed zombie copy with an AI never revives (mode extend `zx`, mode replace `zr`) | zx said its line every 2 s; the HP-1 write was undone by the zombie's own sink-and-rise cycle (states 0-4, HP back to 8 at each rise, +466 stayed 0); a whip kill at 52.5 s gave +466 = 1, HP -1.9, state 5 then 6, its 25 lines all before death and no rise in the next 32 s. zr killed at 15.1 s: +466 = 1, state 5 then 6, 7 lines all before death, no rise in 40 s | **PASS** |
| 16 / 20 | a second stage start in the same game: settings re-read, no stale AI state | pause, Exit Game, Yes, title, the same chapter again; before it armc02.092's line was taken out of `hodmods\baseclones.txt`: log `bcx: zombi.090: AI beside its own`, `zombi.091: only its AI`, `baseclones: zombi.090/091 -> zombi present`, `armc02.092 -> armc02 now data only`. Both zombies (same object addresses as stage 1, zr had died there) said their lines from the start again (5 each in ~15 s); the bat said nothing | **PASS** |
| 1 (base-game part) | walls / gravity on a base-game bat copy (armc02, replace script `walls on`, `gravity on`, move) | the bat flew straight through a solid wall at col 116 and on past the map's right edge (x 4022 vs 2816 px), y fixed at 704: as documented, base-game flyers are kNoCollision and `walls` / `gravity` do nothing on them (the AI check warns). Item 1 proper needs DLC clones (the DLC engine's box check): still owed with 66-72 / 85 | as documented; item 1 still owed |
| 207 | a from-scratch enemy's Monster Compendium entry (`EM207 Snort`, own enemy DLL_EMbos as a boss, bestiary on) | boss killed (HP 1 then whip; +466 = 1), chest RT: Success, results, back to the menu: Kills 1. Monster Compendium, last entry: No. 93 `EM207 Snort` with its own picture, Score 200, Kills 1, Items Potion, description `owed test 207: a from-scratch enemy` | **PASS** |

- Harness note: Play's subprocess (play_chapter) syncs `baseclones.txt` from the content of paths.json's install, not the server's copy, so a server run on a copy must give the play subprocess the copy's paths too (scratchpad `play_copy.py`); the first 246 runs had a stale `ya_skl.090` line and no copy AI (246's walkers are the class's own AI, so 246 stands).
- Minor seen: a base-game flyer copy can leave the map to the right (no collision at all); documented behaviour.
- Not run (low priority, see the owed list's triage): 251, 226, 231, 2, 17, 66-72, 85.
- State: every game closed by its own PID, the pad daemon quit, both copies deleted, the lock taken 01:04 and released ~01:35.

# Game test results 2026-12-05 00:52-01:04 KST owed single-PC checks: worn ring + grant and the chest counter, air_jumps after a room change, the VXJ_ twin with 3 copies and a second start (owed-checks session for coordinator 14)

Proxy: HEAD 6e7c11a built with `tools\hodproxy\build.cmd` from a `git archive` kit, plus ONE test-only log line in `behaviour_ability_count` (`TESTLOG ring counter id N: game G, grant V, answer A`; never committed), md5 cf43b220a80d76b45d154e3d61778078, placed with play_chapter `--proxy`. Fresh copies `recomps\wrexxial\game_ab` / `game_jp` of `game` (deleted after), `--no-mnk`, ViGEm pad, through the lock (taken 00:52, released 01:04). Harnesses in the session scratchpad: `ab\run_ab.py` (+ `abtest.lua`, `ajtest.lua`; level = test_level_bosses emptied to one floor, room 1 cols 0-47, room 2 cols 48+) and `jp\em_boss.py` (runner 26's, plus a thread that keeps the voice flag [0x8291CB84] = 1 from the process start).

`hod.strike_touched` on a penned enemy (also on this session's list): already fixed and game-tested, 759319b (the 2026-12-04 04:39 section, ST2 PASS); not re-run.

| # | check | evidence | result |
|---|---|---|---|
| OW1 | worn Thief Ring + `ability.thief_ring` grants (Soma) | the runner gave the save one Thief Ring (item 655, memory only); `hod.equip` put it in slot 6 (slots 2-5 refused). Ability 14 (status [ctrl+0x58] +404 + 4*14): worn 1.0; + grant 1: 2.0; grant changed to 2: 3.0; ring off (`hod.equip(p, 6, 0)`), grant 2: 2.0; grant withdrawn: 0.0. Each value held for its whole phase | **PASS** |
| OW2 | the chests' ring counter 823AAC68 (one chest opened per phase, RT) | TESTLOG: worn only `game 1, no modifiers, answer 1`; worn + 1 `game 1, grant 1.00, answer 2`; worn + 2 `game 1, grant 2.00, answer 2` (the game's cap); ring off, grant 2 `game 0, grant 2.00, answer 2`. The Soul Eater counter 823AAD18 ran beside it each time: `game 0 ... answer 0` | **PASS** |
| OW3 | `air_jumps` +1 after a room change (Soma) | state-12 enters per three-press jump: room 1: 2 (the first sequence's later presses were lost to window focus: one jump only); walked to x 1004 (room 2 from x 768): 2 and 2; walked back to x 296 (room 1): 2 and 2. The air-jump byte ctrl+598 went 0 -> 1 at the second air jump each time and 0 on landing. The frame is the whole-stage view, so the room is read from the level's room ids, not the camera | **PASS** |
| OW4 | own sounds, Japanese voices: 3 copies of the enemy (DLL_EMbos boss3), then a second stage start | bank lists every 2 s: `DLC13:\data\sound\VXJ_ENEMY_O_EMbos.xsb` / `.xwb` listed once from 2 s (3 copies placed), next to `VXJ_CIMON`; player HP 0 at 15 s, back to the menu, the bank left the list at 27 s; Start the Game again: listed again, once, from 59.1 s to the end (85 s) | **PASS** |

- First OW4 try (not counted): also writing the system language word [0x82931B84] = 0 from boot turned the whole menu Japanese and play_chapter's fast start stopped ("the main menu did not come up"); writing only the voice flag kept the menus English and the game loaded the `VXJ_` banks itself. A second try lost its pad daemon (killed with an earlier shell).
- Not covered: two players (ring counts on another machine), the heart-pickup counters 82382AF8 / 82382BA0.
- State: every game closed by its own PID, the pad daemon and servers gone, both copies deleted, the lock "none".

# Game test results 2026-12-05 00:48-01:00 KST voice language per character (the voice-language built-in mod; Host character select voice session)

Fresh copy recomps\wrexxial\game_vl + kit work\vl_kit (git archive HEAD tools + this change's hodmod.py options cap and the mod), dev proxy md5 812a7433621e580b6c948f1e5af6eb41 (with the hooks' capped "voice language:" log lines), the Mod Loader's start with only voice-language on: Soma Japanese, Alucard English, other enemies and bosses Japanese, the rest the game's setting (English, profile word 1). --no-mnk, ViGEm pad, the menus walked by hand.

| Check | Result | Notes |
|---|---|---|
| Mod loads | **PASS** | `Voice language: 3 of 20 choices differ from the game's setting`; the hub rows bank by path 825912B8, bank by id 825910F0, play by name 82591818 |
| Soma Japanese, game English | **PASS** | Character Select confirm: `cue VX_SOM_SELECT played as VXJ_SOM_SELECT` |
| Alucard English, game Japanese | **PASS** | the game held in Japanese for 25 s (a writer every 20 ms: [0x82931B84] = 0, the switch 1; both restored after): the confirm `cue VXJ_ALC_SELECT played as VX_ALC_SELECT`. With the game in English the same confirm logged nothing (nothing to swap) |
| Player bank | **PASS** | Chapter 1 as Alucard: `bank game:\data\sound\VX_ALUCARD queued in English` |
| Other enemies Japanese | **PASS** | Chapter 1's zombies: `cue VX_ZONBIE_COME played as VXJ_ZONBIE_COME` (12 plays) |
| No crash | **PASS** | menus, two confirms, the stage for ~40 s; closed by its PID 42232 |
| A boss's own row (Death, Dracula, ...), a host seat, online | NOT RUN | the boss rows share the code path of the rows tested |

The menu font turned Japanese after the 25 s writer, as known for [0x82931B84] = 0 (the test's writer, not the mod). State: game closed by its PID, pad daemon quit, copy and kit removed, lock taken 00:48 and released ~01:00.

# Game test results 2026-12-05 00:43-01:05 KST Getsu host wave level (Fix 3, template `base_id_sites`; reserve session for the coordinator)

Proxy built from HEAD plus only the template change (fuma.json + charhost_templates.h), md5 eb5ae51e..., game copy game_sw2 + kit work\sw_kit2 (git archive HEAD tools), the Getsu host test character `charhost-fuma13` (make_test_character.py --template fuma, seat 13, char index 12; the Mod Loader built its host in 31 s), stock Getsu (char 10) for the comparison, ViGEm pad, `--no-mnk`, Ch1 stage00_00, a penned enemy (`sf_bor` at +70). Per run: the owned bytes 0x82934FA8-AA set to 0x10 (stock Getsu's were 0x43), the character's three use counters written (host 0x8293757C/80/84, Getsu 0x829373EC/F0/F4) to 0 / 0 / 0, then 16384 / 16384 / 4096, then 99999 x 3 (level sums 3, 20, 27), one standing X swing after each, ctrl+752 read before and after (the drv log `WAVE`). Nothing saved; all bytes written back; game closed by PID, copy and kit removed, lock released.

| Check | Result | Notes |
|---|---|---|
| Proxy log | **PASS** | `seat 13: the id word answers 11 at 2 exe sites (host fuma), 13 elsewhere` |
| Record reads | **PASS** | host: entity+2348 = 11, +2352 = 1 (local), ctrl+752 = 0 at start (Fix 2's init); Getsu: +2348 = 10, ctrl+752 = -1 at start (the exe's first setter call) |
| Wave level after the swing, sums 3 / 20 / 27 | **PASS, identical** | host 0 -> 1 -> 2, stock Getsu 0 -> 1 -> 2 (before the first swing Getsu showed -1, the host 0) |
| Damage on the penned enemy (5000 HP) | **PASS, identical** | host 5000 -> 4995 -> 4982 -> 4966, Getsu 5000 -> 4995 -> 4982 -> 4966: the wave hits harder with each level, the same numbers on both |
| Visible wave size | not compared | the window captures were too small to judge; ctrl+752 and the damage steps carry the check |
| Not covered | note | a host whose def has collection count 0 and a non-local copy end at -1 (no wave), as stock Getsu does: the doc states it; the counters rising by use in play (item 2 of the doc) was not run |

# Game test results 2026-12-05 00:24-00:40 KST Order of Ecclesia glyph art: Refectio and Arma Custos from the USA ROM (DS art session, for the coordinator; user: "Test the Order of Ecclesia glyph recipes with Shanoa too", then "dont test the Korean and Japanese recipes in-game, make a good assumption if they work and move on")

Copy recomps\wrexxial\game_gl + kit work\gl_kit (git archive HEAD tools), the game's own dxgi.dll. In the kit's Mod Loader: Dana's glyphs mod as built in `tools/dana_mods/glyphs.hodmod` (v9, not shipped; test only), its optional `ooe` source taken from the USA dump (YR9E), on; the Start env (`HOD_BEHAVIOUR=glyphs`, redirects with the nine `data/opd/skill/rfx/` and `acx/` files). Its art overlays are `rom-sprite` with the canned params of `ooe-refectio-art` / `ooe-arma-custos-art` (`rom_art/refectio.json`, `arma_custos.json`; the mod's build checks they make the named kinds' files byte for byte). `play_chapter` (no mnk) into Chapter 1 as Shanoa, one ViGEm pad; the glyph written into her equipment word 8 by memory (Refectio 0x815 = item 2069, Arma Custos 0x816 = 2070, the loader's numbers), MP refilled, B to cast (runner 9 and 12's way), RS for the close camera. Evidence: side-session-notes `local_de363c0a-...\ooe_glyph_art_game_check\` (captures, hodproxy.log, scripts).

| Check | Result | Notes |
|---|---|---|
| Art loaded | **PASS** | hodproxy.log: `behaviour-art: art found as "p_rfx00"` and `"p_acx00"` |
| Refectio (`ooe-refectio-art`'s recipe, USA ROM) | **PASS** | `refectio: cast at level 1: 64.1 HP over 20 ticks`; blue-green rings and a plume around Shanoa through the heal, green heal numbers |
| Arma Custos (`ooe-arma-custos-art`'s recipe, USA ROM) | **PASS** | `arma-custos: cast at level 1: STR +12.9 now, 60 s`; Order of Ecclesia's red Cerberus head drawn over her shoulder, see-through, held for the buff |
| Japanese (YR9J) and Korean (YR9K) dumps | offline only | the two canned recipes with each release's game code and palette offsets (+0x70 Japan, +0x2A4 Korea; the same 68 bytes) make the same 4 + 5 files byte for byte as from the USA dump. The named kinds and Dana's mod accept only YR9E (their palette inputs are fixed USA offsets): taking the other releases needs an accept entry and the offsets per release in the mod (note for a PR to Dana's repo) |

State: game closed by its PID (22596), pad daemon stopped, lock taken 00:24 and released, copy and kit removed.

# Game test results 2026-12-05 00:12-00:21 KST GBA ROM art: Circle of the Moon (Europe), Harmony of Dissonance (Europe), Aria of Sorrow (Japan), Castlevania Double Pack (Europe) (GBA session, for the coordinator; user: "make sure we work with all of them", "Do the Double Pack follow-up too")

Copy recomps\wrexxial\game_gba + kit work\gba_kit (git archive of the tools tree committed as 6d07385, built on 984f732), the game's own dxgi.dll, started through the kit's Mod Loader (`launch_game`, no mnk), ViGEm pad. Test mod `zz-gba-icon-test` (local only, not kept; script in the notes folder gba_rom_art_game_check): a carried `subweaponset.dat` pointing sub-weapon rows 0-3 and 5 at sub-sheet cells 80, 85, 86, 87, 88, and five `rom-icon` overlays on `icon00_sub.dds`, each from the player's own dump taken through the Mod Loader's resources (four gba-rom sources, the Double Pack's a 16 MB file). Hashes filled by `hodtools build-hashes`; the mod showed compatible.

| Check | Result | Notes |
|---|---|---|
| CotM European ROM (`AAMP`) running a USA (`AAME`) recipe, cell 80 | **PASS** | Knife shows Nathan's DSS card in the Item Compendium |
| HoD European ROM (`ACHP`) running a USA (`ACHE`) recipe, cell 85 | **PASS** | Axe shows the Fire Book |
| AoS Japanese ROM (`A2CJ`), cell 86 | **PASS** | Holy Water shows the Short Sword |
| Double Pack (Europe, `BXKP`): its Harmony of Dissonance (`BXKP-ACH`), cell 87 | **PASS** | Cross shows the Fire Book |
| Double Pack (Europe, `BXKP`): its Aria of Sorrow (`BXKP-A2C`), cell 88 | **PASS** | Bible shows the Short Sword |
| Same pixels as the built sheet | **PASS** | the five in-game icons look as the cells of the sheet the loader built (game_rows.png, sheet_cells.png in the notes folder); a pixel-by-pixel compare was not made |

Note: the copy's save owns Knife, Axe, Holy Water, Cross and Bible only (row 4, Ricochet Rock, shows nowhere), so the last icon went on row 5. The pause menu's Exit Game opens a system dialog the pad and Escape don't answer: the game was closed by its PID there and started again. Equipment is under Single Player > Main Menu.

State: game closed by its PID (three runs), launcher and pad daemon stopped, lock released 00:21, copy and kit removed.

# Game test results 2026-12-04 23:55 - 2026-12-05 00:20 KST DS ROM art: Dawn of Sorrow, Portrait of Ruin, Order of Ecclesia, USA and Japanese (DS art session, for the coordinator; user: "Yes, run them", "Also test Order of Ecclesia", "Also add the Japanese DS")

Copy recomps\wrexxial\game_ds + kit work\ds_kit (git archive HEAD tools, then 1785fbe's four files from HEAD), the game's own dxgi.dll, started through the kit's Mod Loader (`launch_game`, no mnk), ViGEm pad. Three local test mods (not kept), each make_test_character's host character with its body made by `rom-sprite` from the player's own ROM (a package `make` with `take`, `seat_names`), in place of the carried stand-in: `zz-dsart-dos` (Julius host, seat 12): Soma's animation 10 (frames 164-175, the Hippogryph spin), `ds-sprite`; `zz-dsart-por` (Jonathan host, seat 14): Jonathan's animation 1 (frames 11-22, walk), `ds-sprite`; `zz-ooeart` (Shanoa host, seat 13): Arma Custos's 15 frames (`so/p_rbc09.dat`), `ooe-sprite` (the generic route). Every host animation cycles the frames. Run 1 took the files from the USA dumps, run 2 the same mods from the Japanese dumps (ACVJ Rev 1, ACBJ Rev 1, YR9J). Evidence: side-session-notes `local_de363c0a-...\ds_rom_art_game_check\` (captures, scripts).

| Check | Result | Notes |
|---|---|---|
| Dawn of Sorrow (`ds-sprite`, ACVE) | **PASS** | Soma's spin frames (white coat) drawn and cycling on the seat-12 character in chapter 1 |
| Portrait of Ruin (`ds-sprite`, ACBE) | **PASS** | Jonathan's DS walk frames (red coat) on the seat-14 character |
| Order of Ecclesia (`ooe-sprite`, YR9E) | **PASS** | Arma Custos's crescent and beast-head frames on the seat-13 character, matching the frames drawn offline from the ROM |
| Japanese dumps (ACVJ, ACBJ Rev 1, YR9J) | **PASS** | the loader took the files from each and made the same files byte for byte as from the USA ones (installed package files hashed); Soma's spin showed the same in the game |
| Korean OoE, PoR Japan Rev 0 | offline only | the same files byte for byte as the USA ones (not started in the game) |
| Named OoE kinds (`ooe-refectio-art`, `ooe-arma-custos-art`) | NOT RUN | only in Dana's glyphs mod (not shipped since 12-02); showing them needs Shanoa casting the glyph |

Notes: the test-character select shows the template's name with the placeholder portrait (Julius Belmont, Shanoa, Jonathan Morris at the end of the list). A base-game template path has no `data/` (`opd/player/tpm/P_TPM.OPD`): with it the loader said `data/data/... is missing` (my test mod, fixed). The pause menu's Exit Game box took no pad input; each character was started from a fresh launch instead.

State: game closed by its PID after each run (18136, 10280, 26268, 62268), launchers and pad daemon stopped, lock taken 23:55 and released, copy and kit removed.

# Game test results 2026-12-05 00:04-00:06 KST own enemy sounds with Japanese voices: the VXJ_ twin (owed 236's JP part; Host character select voice session)

Harness: docs/start_here/enemy_maker_scripts/run_snd.py, run as a scratchpad copy (run_snd_jp.py: `--no-mnk`, outputs in the scratchpad, and a thread that every 20 ms writes [0x82931B84] = 0 and the voice flag [0x8291CB84] = 1 in the copy's process only; this build has no voice-language menu, and the game sets the flag itself from that word at boot, title and the Character Select confirm). Fresh copy recomps\wrexxial\game_snd (removed after), dev proxy md5 d96a400485099ba0fb9b1c050c6c1ea7, Play's fast start of zz_test_snd: one Imp copy (`imp.090`, "only my AI") with two own tones (440 / 880 Hz, 0.4 s), `sound "beep"` / `sound "boop"` every second, Soma, 25 s.

| Check | Result | Notes |
|---|---|---|
| Japanese voices on | yes | flag 1 from 2.45 s after the harness started and for the whole run (memory dumps at 3 s and 12 s: `jp 1`) |
| VXJ_ twin loads | **PASS** | the proxy asks for `DLC13:\data\sound\VX_ENEMY_B_imp_090`; the game's swap loaded `DLC13:\data\sound\VXJ_ENEMY_B_imp_090.xsb` / `.xwb` (sound-bank and wave-bank lists at 12 s), next to the player's own `VXJ_SOMA` (the game's own Japanese switch); both language pairs are in the level's data\sound |
| VXJ_ twin plays | **PASS** | `own sound 0 (VX_B_imp_090_S00) played: 001A0001`, `own sound 1 ... 001B0001`, 8 plays, every handle valid (none -1); peak meter bursts of 0.27-0.33 (121 of 357 samples above 0.2; music on, so probable) |
| No crash | **PASS** | game ran to the harness's end and was closed by its PID 17352 |

Owed 236 now: bank once with 1 copy (runner 22) and the JP twin PASS; 3 copies and a second stage start still owed. Lock taken 00:04, released 00:06.

# Game test results 2026-12-04 23:25-23:45 KST `cell_height` collision shapes, shipped 0.7.3 proxy, real Mod Loader route (reserve session for the coordinator)

Runner 25 (2026-12-03, C1) had passed this on a dev proxy with kind files written by hand. This run is the route a player uses: the shipped proxy `tools\bin\hodproxy\dxgi.dll` md5 4641eac3 (HEAD, 0.7.3), the test mod `cellheight-test` (work\behaviour_dev\cellheight_test, repacked with a `builds` list because the Mod Loader refuses a behaviour mod without one: "made for only") added and turned on in the kit's Mod Loader, and `projects/zz_test_cellheight.json` (needs_mods) played through the editor's Play (stage31_99). Game copy game_sw2 + kit work\sw_kit2 (git archive HEAD tools), Simon (char 9), ViGEm pad, `--no-mnk`. Everything closed by PID, copy and kit removed, lock released.

| Check | Result | Notes |
|---|---|---|
| Proxy log | **PASS** | `cellheight-test loaded (1 WebAssembly)`, `1 of 2 shapes made by cell_height functions built`, one `kinds: warning:` for toolow (column 0 more than 4 rows from the cell's halves), none for step, `kinds: collision_shapes on (stage stage31_99: 3 shapes from cellheight-test)`, hodkinds 1-4 |
| Walk onto and stand on the `step` shape (cells 28-31, WASM height) | **PASS** | blocked by its left wall at x 445.0 (cell starts 448), jumped on: stands at y 2339.0 on the left half (x 504.6) and y 2346.0 on the right half (x 475-477); floor is y 2352 |
| Same on `step-mask` (cells 34-37, the plain mask) | **PASS, identical** | wall at x 539.0 (cell 544), stands y 2339.0 left half (x 566) and y 2346.0 right half (x 573): the same two heights and the same wall offset as step |
| `toolow` (refused body) | **PASS** | acts as a full 16 px block (wall x 669.5, cell 672; stands y 2336.0 on top), no crash, the game read its stock code as in runner 25 |
| note | info | a behaviour mod without `"builds"` can't be turned on (examples/wasm/pack_hodmod.py adds the list); the dev test mod builder (make_cellheight_test.py) writes none, so a Mod Loader install of its output needs repacking |

# Game test results 2026-12-04 23:20-23:25 KST host select voice, Japanese cue (Host character select voice session, for the coordinator; owed since e33c2ff)

Copy recomps\wrexxial\game_sv + kit work\sv_kit (git archive HEAD tools), dev proxy md5 d96a400485099ba0fb9b1c050c6c1ea7, one mod on: charhost-test13 (Simon host, seat 13) with select_voice {bank VX_DEATH, cue VX_DEATH_LOSE1, cue_ja VX_DEATH_ATK1}. --no-mnk, ViGEm pad, audio peak meter (100 ms). The voice language: this build has no menu for it; the game sets the flag [0x8291CB84] itself at the Character Select confirm (82411E2C) from [0x82931B84] and profile setting 10 (824451B0(10)). Writing 1 to the flag alone is undone by that confirm; writing 0 to [0x82931B84] in the copy's process (memory only, nothing on disk) made the game set the flag to 1 (Japanese) itself. Side effect: the menus switch to another font, still English text.

| Check | Result | Notes |
|---|---|---|
| Host Japanese cue (`cue_ja`) | **PASS** | [0x82931B84] = 0: the confirm of seat 13 set the flag to 1 and logged `select voice of character 13: VX_DEATH_ATK1 played` (the cue_ja), peak 0.33 at 1.7 s (a short attack voice) |
| Host English cue, same run | **PASS** | before the write (flag 0 at the confirm): `VX_DEATH_LOSE1 played`, peak 0.16-0.24 for ~2 s |
| Stock voices | **PASS** | Soma confirm with Japanese on: peak 0.25 (its own voice from the game's table), `select-confirm 1`; with English: 0.35 |
| No crash | **PASS** | no FATAL or critical lines in hodproxy.log |

State: game closed by its PID 58400, pad daemon quit, lock released 23:25, copy and kit removed. Note for lock users: my lock script read another holder's "expected end 00:08" as past (no midnight wrap) and cleared it at 23:19; restored within a minute, script fixed.

# Game test results 2026-12-04 22:04-22:15 KST rom-icon CotM / Rusty icons and chained icon overlays (rom-icon session, for the coordinator; Dana's request)

Copy recomps\wrexxial\game_ri + kit work\ri_kit (git archive HEAD 042e978 tools, which has 262d20d), the game's own dxgi.dll, started through the kit's Mod Loader (`launch_game`, no mnk), ViGEm pad. Test mod `zz-rom-icon-test` (local only, not kept): a carried `subweaponset.dat` pointing rows 0-7 at sub-sheet cells 80, 48, 49, 50, 51, 82, 83, 84, and three overlays on `icon00_sub.dds` in a row: rom-icon AAME (Nathan's card, cell 80), rom-icon PC98-RUSTY (PAGE2 frames 9/8/6/7, crop [6, 26], 16x15, cells 48-51), item-icon-art with three drawings (cells 82-84). Files taken in the kit from the CotM USA ROM and Rusty's English-patch .hdi; `hodtools build-hashes` filled the chain's hashes (status compatible, every hash matches). The copy's save got all 12 sub-weapons x1. Proxy: `redirects: on (2 files: 2 replaced ...)`. Evidence: side-session-notes `local_de363c0a-...\rom_icon_game_check\` (compare.png, qsheet.png, ksheet.png, hodproxy.log, scripts).

| Check | Result | Notes |
|---|---|---|
| CotM icon (rom-icon AAME, cell 80) | **PASS** | Knife shows Nathan's DSS card in Jonathan's Offensive Gear (slot and list) and in Soma's Item Compendium |
| Rusty icons (rom-icon PC98-RUSTY, cells 48-51) | **PASS** | Axe = Chappy, Holy Water = Hourglass, Cross = Mind Slasher, Ricochet Rock = Shadow Dance |
| item-icon-art with 3 drawings (cells 82-84) | **PASS** | Bible, Boomerang, Shuriken show the three test drawings |
| Three overlays chained on one sheet | **PASS** | all eight cells in one served sheet; each in-game icon has the same pixels as the cell of the sheet the loader built (compare.png, 4x zoom) |
| Other cells untouched | **PASS** | Wrecking Ball, Grenade, Kunai, Paper Airplane keep their stock icons |

Note: Soma's soul lists draw the soul type's orb, not the soul row's cell (first try with soul rows: all six showed the red orb), so the check used sub-weapon rows. A soul's own cell shows in the Item Compendium only, for souls recorded as obtained.

State: game closed by its PID (twice: soul try, then sub-weapon run), launcher and pad daemon stopped, lock released 22:15, copy and kit removed.

# Game test results 2026-12-04 13:08-13:11 KST host select voice (Host character select voice session, for the coordinator; Dana's request)

Copy recomps\wrexxial\game_sv + kit work\sv_kit (git archive HEAD tools + this change's behaviourmod.py), dev proxy md5 d96a400485099ba0fb9b1c050c6c1ea7, one mod on: charhost-test13 (Simon host, seat 13) with select_voice {bank VX_DEATH, cue VX_DEATH_LOSE1} and a script logging the menu event. --no-mnk, ViGEm pad, audio peak meter (music_pack_tools/audio_meter.ps1, 100 ms).

| Check | Result | Notes |
|---|---|---|
| Host select voice | **PASS** | bank queued on Character Select (`sound bank D:\data\sound\VX_DEATH.xsb queued (mask 3)`); confirm seat 13 (the colour picker's A): `select voice of character 13: VX_DEATH_LOSE1 played`, peak 0.19-0.28 for ~2 s against 0.02-0.05 menu music |
| Stock voices unchanged | **PASS** | Soma confirm peak 0.34, Alucard 0.42 (own voices), `select-confirm 1` / `2` |
| Script hook | **PASS** | `select-confirm` once per confirm with the character (1, 13, 2); `select` second value = hovered character (1-11, 13); `hod.sound("VX_DEATH_ATK1", 0, 0)` in the Alucard confirm handler -> true |
| Stage after the menus | **PASS** | stage00_00 as Alucard: `hod.sound` of a VX_DEATH cue at 8 s and 14 s -> true (banks queued on the menu stay for the stage) |
| cue_ja / online | NOT RUN | |

State: game closed by its PID, pad daemon quit, lock released 13:11, copy and kit removed.

# Game test results 2026-12-04 12:36-13:35 KST air_jumps landing fix, the rest of the cases (3dc5a26; reserve session for the coordinator)

Same kit as the first check (game copy game_sw2, ViGEm pad, `--no-mnk`, Ch1 stage00_00 unless said), proxy 4d026f36 (the fix). A script gives player 0 `hod.modifier{stat="air_jumps", add=1}` (n = 2: two air jumps per jump). "Air jumps" = enters of state 12 in the segment (drv log, ctrl+572).

| Case | Result | Notes |
|---|---|---|
| All 11 stock characters (Soma, Alucard, Jonathan, Julius, Richter, Shanoa, Charlotte, Yoko, Maria, Simon, Fuma): ground jump + 2 air jumps, forward landing (state 21), jump again, air-attack landing, jump again | **PASS** | every one: 2 air jumps in all of S1 stand, S2 forward, S3 after the forward landing, S5 after the attack landing. Soma, Yoko, Maria, Simon, Julius, Fuma, Richter, Shanoa landed from the air attack (state 23) straight to 1; Alucard and Jonathan's X in the air did not attack (landing 17). Yoko and Maria first showed 1 in S3/S4 because my taps came after their short jump landed; a rerun with faster taps gave 2 |
| Air-attack landing | **PASS** | Soma (and the others above): jump, air jump, X, land 23 -> 1 (no 17/18), next jump 2 air jumps |
| Hurt landing | **PASS** | Soma, a penned zombie hit in the air: states 12, 28, 19, 8, 9, 1 (hurt landing through 19), the next two sequences 2 air jumps each. The release-era proxy 15fda9df, same setup, was not hit that run but still failed after its forward landing (1 air jump) |
| Water landing | **PASS** | level `projects/zz_test_triple_water.json` through the editor's Play (kit server, chapter 32): jump from x 2086 holding right, landed in the water at x 2181 (state 21 into 3/4), in water jump + 2 air jumps, walked out, on dry ground 2 air jumps again |
| Other host template | **PASS** | Simon host (seat 13, charhost-sprites13): S1-S5 two air jumps each, forward and air-attack landings included. Axe Armor host passed in the first check |
| Equip / unequip handles (example's make/withdraw logic on a timer) | **PASS** | Soma, 22 jump cycles: 0 handles 1 air jump; 1 handle 2; 2 handles (stacking) 3; withdrawn 1 (no leftover); made again 2. Reading the worn item is the script's own `hod.get(p, "equip.N")` and was not part of this |
| Room change mid-air / after landing | **NOT TESTED** | no way found to change rooms in the game here: Ch1's start corridor has no door (the player stops at x 1436), and warp mirrors placed in the test level did not warp on Up or RT (state 33 only), cause not looked into. By code: a new room is a new player ctrl; its record starts at 0 (features.h behaviour_air_jumps_rec), and a record unseen for 1 s starts again |

# Game test results 2026-12-04 12:25-12:45 KST air_jumps modifier landing fix (reserve session for the coordinator)

Game copy game_sw2 + kit (removed after), ViGEm pad, `--no-mnk`, Ch1 (stage00_00), a script that makes `hod.modifier{stat="air_jumps", add=1}` once per stage for player 0. Timeline: ground jump + 2 air jumps, land standing (S1), land holding forward (S2, state 21), jump again (S3), forward landing (S4), jump again (S5). A good run shows two state-12 enters per jump sequence. Proxies: pinned sweep build 15fda9df, the release 0.7.1 DLL 4641eac3, and the fix 4d026f36.

| Character | Proxy | Result |
|---|---|---|
| Soma | 15fda9df | S1, S2 two air jumps; S3 (after the forward landing) only ONE: bug reproduced; S4 two (the stand landing 18 reset it) |
| Soma | fix 4d026f36 | S1-S4 two air jumps each (S5 disturbed by an enemy hit) |
| Alucard | 15fda9df | S3 only one air jump (bug); fix: S1-S4 two each |
| Axe Armor host (seat 13) | release 4641eac3 | S1, S2, S4 two; S3 only one (same stall) |
| Axe Armor host | 15fda9df | only one air jump in all sequences (older host handling); fix: two in every sequence S1-S5 |

Cause: the proxy's count reset only on the landing states 17/18; the game also lands into state 21 (holding forward) and clears the byte there. Not tested in game: landing during an air attack, hurt landing, leaving water, boots equip/unequip (the equip check is the example script's); a room change was not tried.

# Game test results 2026-12-04 04:10-04:23 KST music zones: the feet fix and a boss fight (reserve-1204-3 for the coordinator): owed 296

Copy recomps\wrexxial\game_mz + kit work\mz_kit, dev proxy md5 bb33218acc2bb13776679d41fc32f0d6 (HEAD ece2df3 + the feet fields), music-zones version 2 (only that mod on), --no-mnk, ViGEm pad. Manager [0x8291D9D0] +4/+76 read every 30-50 ms. (The 03:20 section's "Simon" was play_chapter character 0, which is Soma.)

| Check | Result | Notes |
|---|---|---|
| Thin zone at floor height (MUSIC_SWITCH 4), Soma / Alucard / Jonathan | **PASS** | level zz_test_sw_music_zones: zone D (x 1800-2000, y 720-740) switches 39 -> 0 (BGM_1_1) at x 1803-1804 for all three. Standing on the floor at 736: position y 736 / 711 / 736, box top..bottom -40..-1 / -19..24 / -43..-1, so feet_y (position + bottom) 735 for each; p.y 715.5 / 713.5 / 714.0. A first build with feet_y = the position alone passed for Soma and FAILED for Alucard (711): fixed to the box bottom |
| Boss fight with zones (MUSIC_SWITCH 3) | **PASS** (race not hit) | level zz_test_mz_boss (Puppet Master at x 1150, boss_room 3; zone E x 850-1000 BGM_DLC01_05, zone G x 1050-1110 BGM_1_1), Soma: the fight's own switch played track 3 (BGM_1_B1) at 11.4 s from state 2; walking into E during the fight 3 -> 39, into G 39 -> 0, each 3 -> 4 -> 5, no hang. A boss starting inside a zone switch's 0.03-0.1 s (states 3/4) would lose its music call: not hit, left as a known limit (MUSIC_SWITCH.md) |
| Online (MUSIC_SWITCH 5) | NOT RUN | still owed |

State: each game closed by its PID, the pad daemon stopped (own PIDs), the lock released at 04:23.

# Game test results 2026-12-04 04:00-04:15 KST sweep batch 2 (reserve session for the coordinator): items 5, 6, 7 and 11

Game copy recomps\wrexxial\game_sw2 + kit work\sw_kit2 (the sweep's sw.py, git archive HEAD tools), pinned proxy md5 15fda9df... for items 6 and 7; item 5 used a scratch proxy built from HEAD with a test flag. Simon (char 9) and the seat-13 host (char 12), ViGEm pad, `--no-mnk`, Ch1 (stage00_00). Everything closed by PID, copy and kit removed, lock released. The test mods and build scripts stay in the session scratchpad (mods\, mods\src\build_mods.py, build_var.py).

| Check | Result | Notes |
|---|---|---|
| 5 late art, forced | **PASS (simulated delay)** | The scratch proxy (HEAD + env `HOD_TEST_ART_DELAY_MS=14000`, art lookup answers "not found" for 14 s after the first request; the flag is not in the repo) with a script sprite (p_ram02.opd): `art requested` attempts 1-4, then `not loaded 4 s into the stage (registry entry: yes, sprite object: yes, file state: 5): still looking every 5 s`, then `art found as "p_ram02"` and `found 14 s into the stage`; the script's `sprite_ready` turned true at 14.1 s. A real late file could not be made (the redirect table is read at start and a missing replacement stays stock), so this tests the proxy's re-look and its two log lines, not a real slow load |
| 11 WASM debug view `collision_boxes` n=0 | **PASS, by design** | Lua script (not WASM) reading `hod.collision_boxes()`: cold read at 3.0 s n=0, then 3.1 s n=41, 3.2 s n=41; cold read after 20 s idle n=0, next read n=177; every frame at 30 s: first n=0, then 158-179. The call arms the capture for 0.5 s and the first read after idle returns nothing, as the spec says. The earlier n=0 at frame 1800 was a cold read, not a bug. (The WASM import path was not run in game; it has the same capture) |
| 7 host weapon row with own `sprites` + 197-file mod | **PASS** | charhost-sprites13 (Simon host, weapon 168 with sprites 0xFFE2E1E0, p_wpe0-e2.opd in the package, 180 padding files): the Mod Loader installed all 197 entries with no file-limit error, the whip is drawn from the own sprites (purple line in atk_sprites.png), the penned Axe Armor took hits (HP 5000 -> 4954, 4977) |
| 6 Axe Armor host with own weapon (159) and sub-weapon (64) rows: X, B work | **PASS (fires, spends MP, shot spawns); damage PARTIAL** | charhost-axeown13: start loadout equip.0=210 equip.8=1615, X = state 23 motion 73 (7 swings), B = motion 239/240, MP 100 -> 88 -> 77 -> 66, and a thrown axe is drawn (hit_b.png). Damage: with the enemy penned 40 px ahead and 25 px up (`penn axe_am 40 -25`) HP stayed 5000 in all three variants (whip row, no-sprite row, own-sprite row). With the enemy at the player's height (`penn axe_am 30 0`) HP fell by only 1-2 (4998, 4999). So the weapon does touch, but the damage is tiny and the -25 offset misses; the cause is not the row's sprites (a row without sprite ids and a row with own sprite files behave the same) and not the sub-weapon row. Likely the host's attack value/strength, or Axe Armor's motion 73 box; not traced |
| 6 variant A (row without sprite ids, Yoko-style) / variant B (whip row with own sprite files) | **same as above** | Opus diagnosis guessed "the row's whip art stops his axe swing being a hitbox"; the #298 session guessed "no weapon sprite files, so no hit clips". Both were tested (charhost-axeowna13 and charhost-axeownb13): neither changes the damage. In B the whip is not drawn on X either (motion 73 does not use weapon art) |
| 11 Character Viewer G3 (custom character) | **PASS offline** | `test_charviewer.py` (a custom character in a temp mod folder) passes |
| 11 Character Viewer G2 (voice per state) | **NOT RUN** | the game gives no readable voice id (the voice queue entries are code), so the audio meter's earlier PARTIAL stays |
| 11 gravity-clone timing | **NOT RUN** | needs old and new Enemy Maker clone modules built and a stage with many clones; the only data is runner 25's GC1 (8 clones, pace 1.0) |
| 11 256 files per mod | **PASS** | see item 7 (197 entries); a 256-entry mod was not built |
| note: sub-weapon shot | info | the #298 session said a mod sub-weapon row at a new index spawns no shot (82487EF8 builds type-1 shots for id <= 11 only); here a thrown axe was drawn, so a shot does spawn for a copy of the Axe row (item 0x64F, mask 0x1000). HP still did not drop in the -25 runs |
| note: pad cleanup | info | my first cleanup killed five paddaemon.py processes, four of them not mine (the coordinator warned the pad sessions); the second cleanup killed only mine |

# Game test results 2026-12-04 03:46-04:00 KST move modifiers on host characters (task E, for the coordinator): owed 299 (EM16, EM17)

Proxy commit ae64152, out\movehost_proxy\dxgi.dll md5 12114a84b981420f7ca5ec2c82983feb. The game copy was recomps\wrexxial\game_mh (assets junction) with kit work\mh_kit (the sweep's sw.py, git archive HEAD tools); both were removed afterwards. Every launch used --no-mnk and a ViGEm pad, chapter 1 (stage00_00), normal. The test mod was the sweep's sw-mods (`air_jumps`, `can_kick` and `air_backdash`, each `add = 1` on player 1). Timeline: three jumps; then jump + Down/Jump; then jump, air jump, Down/Jump; then a jump with LB in the air. Files: scratchpad mh\ (drv_/an_/proxy_mh_axe, mh_alucard).

| Check | Result | Notes |
|---|---|---|
| Axe Armor host (charhost-axearmor13, char 12): extra air jump | **PASS** | 11 -> 12 -> 15 -> 12 -> 15 -> 18: two air jumps (stock 1). `SWM MADE` x3, `can_kick: ctrl vtable word 85702918 (stock 85718DD0, answers 1) -> thunk` |
| Axe Armor host: Down+Jump before any air jump | **PASS** | 16 -> 12: takes the air jump, as stock |
| Axe Armor host: Down+Jump after one air jump (one left) | **PASS** | 15 -> 22 (motion 45): dive kick. Before the fix it took the second air jump |
| Axe Armor host: air backdash | **PASS** | `air backdash of player 0 (state 16): vx -270.0 ax 810.0` |
| Alucard (char 1) control, same mod | **PASS** | base template alucard (TU2 code); the same sequences: two air jumps, 16 -> 12 on the first Down+Jump, 15 -> 22 -> bounce 11 on the second, the air backdash line |

# Game test results 2026-12-04 03:20-03:40 KST music zones after the state-2 fix (reserve-1204-3 for the coordinator): owed 296

Copy recomps\wrexxial\game_mz (assets junction) + kit work\mz_kit (the sweep's sw.py/mz.py, git archive HEAD tools), dev proxy md5 362a04688be0a7f753c19bf21e2e7e9e (HEAD 06de805 + the musicstate fix, committed as e3b52e7), --no-mnk, ViGEm pad, Simon, level zz_test_sw_music_zones as stage31_99 (stage bgm BGM_1_1 = track 0; zones A x 600-900 BGM_1_B1, B x 1000-1300 BGM_1_B1, C x 1400-1700 BGM_DLC01_05, D x 1800-2000 y 720-740 BGM_1_1), only the music-zones mod on. Manager [0x8291D9D0] +4/+76/+48 read every 30-50 ms while walking.

| Check | Result | Notes |
|---|---|---|
| Boot with the fix (MUSIC_SWITCH 6) | **PASS** | `music-zones loaded`, behaviour-music guest block, no errors |
| Walk into a zone (MUSIC_SWITCH 1) | **PASS** | zone A at x 604: state 2 (stage music, +76 0) -> 3 -> 5, +76 3 (BGM_1_B1) at 7.42-7.48 s; zone C at x 1404: 5 -> 3 (+48 borrowed = 39) -> 4 (+48 back to 3) -> 5, +76 39 (BGM_DLC01_05); back into B at x 1298: 39 -> 3. Proxy log: `music switched to BGM_1_B1 (track 3)`, `BGM_DLC01_05 (track 39)`, `BGM_1_B1 (track 3)` |
| Same track, out and in (MUSIC_SWITCH 2) | **PASS** | A -> B -> A -> B (both BGM_1_B1), 23 s: no state change, nothing restarted |
| Thin zone at floor height (MUSIC_SWITCH 4) | **FAIL (by design of p.y)** | zone D (y 720-740) never switched. Second launch: standing Simon has p.y (object +0x8F0) 715.5 while his body is drawn at y 736 (body +328); p.x = 300.0 both. p.y is 20.5 px above the feet, so a zone must reach above the feet. Not fixed (follow-up: the script or the editor uses the feet) |
| Boss during a switch, online (MUSIC_SWITCH 3, 5) | NOT RUN | still owed |

State: the game was closed by PID both times; the pad daemon stopped; the lock is "none". The copy and kit are kept for re-runs (remove with sw.py remove).

# Game test results 2026-12-04 03:25-03:40 KST untested-features sweep, chest slot (local_de363c0a child): owed 301

Same copy/kit/proxy (md5 15fda9df...), --no-mnk, Alucard, chapter 1 normal, mod sw-chest-test (stage00_00_set.dat style-5 chests: remove [7,1], add [7,2,1000]); proxy `redirects: on (1 files: 1 replaced)`. A custom test level can't carry the recipe (overlays reach only the game's and official DLC files), so the player was moved to the Ch1 gold chest: writing x,y at player entity +0x40/+0x8D4/+0x8DC/+0x8EC/+0x8F4 and body +0x140/+0x148 for 30 frames holds (body +328 alone is undone).

| Check | Result | Notes |
|---|---|---|
| chest-items remove + add in the game (owed 301) | **PASS** | at (3930, 2119) by the chest at (3950, 2144), RT: the save inventory byte of global item 0x73D (dark magic base 0x73B + 2 = dark magic 2, the added entry) went 0 -> 0x13; nothing else changed. The game's own entry there is dark magic 1 at 10% (removed) |

# Game test results 2026-12-04 03:09-03:27 KST untested-features sweep, second slot (local_de363c0a child): Fuma wave, owed 297

Same copy game_sw / kit work\sw_kit / pinned proxy md5 15fda9df37e60d06f11269e40fa2c00f, --no-mnk, ViGEm pad. Test scripts are behaviour mods put straight into the kit's feature data (HOD_BEHAVIOUR), checked with hodluac first.

| Check | Result | Notes |
|---|---|---|
| Fuma host wave with `li r4,0x90` (owed 295) | **FAIL (open)** | rvas 0x114E4/0x11704/0x118AC written to 38800090 in the live module (read back), facing right, Axe Armor penned 40 px ahead: 4 swings (state 23 / motion 73), the sword drawn and touching him, no wave, HP stays 5000 (stock Getsu: 4978 on the same timeline). So the host's sword does no damage at all, not only the wave; 144 at the request sites is not the cause. Needs a reverse-engineering pass on the hit path of the package's weapon row (index 0x9E) |
| Modifiers on stock Alucard (air_jumps / can_kick / air_backdash +1) | **PASS** | log `SWM MADE` x3, `can_kick: ... answers 1`, `air backdash of player 0 (state 16): vx -270.0 ax 810.0`. Three jumps (12/32 twice after the first) vs two in the control; air backdash only with the mod. Side effect: with an air jump left, Down+A in the air does that jump, not the dive kick (the control, with no jump left, kicks: 22/45) |
| Same modifiers on the Axe Armor host | **FAIL (proxy)** | `SWM MADE` x3, but the state sequences are identical to the control: no third jump, no kick, no air backdash line in hodproxy.log, no can_kick vtable line. The modifiers don't reach the seat-13 copy of his program (no log line says so) |
| cast_fire (R9-2), cast answered "handled" | **FAIL (proxy)** | Simon: `cast` arrives (kind 2, index 5 Bible, 3 Cross), MP is spent, but the native Bible / Cross still fly (castfire.png) and no `cast_fire` comes. Same with `hod.claim_skill{kind="subweapon", index=5/3, result="handled"}` (castfire2.png). The proxy's "handled" skips the launcher's factory call 82487EF8; Simon's sub-weapons apparently spawn another way |
| Script art in Chapter 6 (stage00_08) | **PASS (late path not reached)** | `hod.sprite('data/opd/skill/ram/p_ram02.opd')`: `art found as "p_ram02"`, `SWA READY true` 1.0 s into the stage, drawn above Simon at 20 s (art2.png). It was never late, so the 5 s look-again path did not run |
| chest-items remove (Ch1 gold chests: remove [7,1], add [7,2,1000]) | **PASS offline / in-game open owed** | Mod Loader built stage00_00_set.dat (sha feb83309...) with both style-5 chests = [(7, 2, 1000)]; proxy `redirects: on (1 files: 1 replaced)`. The chest at (3950, 2144) was not reached: tp writes are undone by the game and walking stops at x 1435 |
| item_slots max_index | **PASS offline** | test_itemslots (max_index cases) passes; nothing to see in the game beyond the item's index |

# Game test results 2026-12-04 KST untested-features sweep (local_de363c0a child): character hosts, music zones, solid cells

Copy recomps\wrexxial\game_sw (assets junction), kit work\sw_kit (git archive HEAD tools + the Alucard fix), pinned proxy md5 15fda9df37e60d06f11269e40fa2c00f. Every launch --no-mnk, ViGEm pad, chapter 1 (stage00_00) normal, character index 12 (seat 13). Hosts built with make_test_character (charhost-<t>13.hodmod). State/motion sequences compared with the stock character on the same timeline (X, hold X, U+X, U+R+X, XD, air X, double jump, B/UB/DB, Y, RB, hold RB, LB, air LB/RB/B, hurt). Hits: an Axe Armor (axe_am) penned 40 px in front, 25 px up (y 2327); pinned at the player's y no character hits it, stock Simon included.

| Check | Result | Notes |
|---|---|---|
| Julius host | **PASS** | sequences = stock (whip hold 39/43/42, sub-weapons 239/240/222, backdash 6/42, hurt 26/50); proxy `on the Julius host, seat 13`, no fail-closed line; Axe Armor HP 5000 -> 4941 |
| Jonathan host | **PASS** | = stock incl. MP skill 41/42; HP -> 4960 |
| Richter host | **PASS** | = stock incl. item crash 38/218; HP -> 4922 |
| Yoko host | **PASS** | = stock; HP -> 4968 |
| Alucard host (before fix) | **FAIL -> fixed** | the Mod Loader refused the package: it carried wp/p_wp00.opd, a base-game file (weapon sprite 0). Fixed: the seat's weapon art is published as p_wp0c.opd with seat sprite id 0x0C (template key seat_sprites) |
| Alucard host (after fix) | **PASS** | boots, sword 23/121 drawn, mist 37/38 costs MP; = stock except Y (stock has a shield equipped, the host none); HP -> 4986 |
| Axe Armor host | **PASS (by design)** | boots, walks, jumps; X and B do nothing: he has no equipment rows, a mod must bring them. The 0.7.0 changelog's "keeps his weapon swing and axe throw" overstates this |
| Fuma host moves | **PASS** | = stock sequences |
| Fuma host GF12 (sword wave) | **FAIL (open)** | the four own_weapon compares read 0x9E (the package's index), ctrl+312 = 0x9E, ctrl+0x348 passes 0.1 and ctrl+0x34C goes 0 -> 1, yet no wave spawns; the request (rva 0x1CCA0) passes r4 = ctrl+312 = 0x9E where stock passes 144. Penned Axe Armor HP 5000 (stock Getsu 4978). The `li r4,0x90` check at rvas 0x114E4/0x11704/0x118AC was stopped by the 02:15 stage-start crash pause; owed |
| Music zones (MUSIC_SWITCH owed 1/2/4) | **FAIL (proxy)** | level zz_test_sw_music_zones as stage31_99: stage music plays (audio meter from 7.7 s) but the manager sits in state 2 with +76 = 0 (stock stage00_00 the same); behaviour_game_music (tools/hodproxy/features.h ~441) answers -1 unless state == 5, so no zone ever switches. reported to the coordinator for the HoD proxy session |
| Solid cells (example-solid-cells) | **PASS** | Y in the air made 3 cells (`hod.cell`, script=true); the player stood on them at y 720 (floor 736) until walking off |

# Game test results 2026-12-03 07:22-07:36 KST runner 26: multi-boss MB-4 (DLC stand-in +466, proxy e35a94c)

Proxy: work\behaviour_dev\out\proxy_e35a94c\dxgi.dll, md5 421da9eb58c82e183af24a510d404e79. Each start logged "proxy next to the game ... md5 421da9eb... (NOT tools/bin's)", and the copy still had 421da9eb... at the end. Fresh game_em23 (copied from game\, which has the Ryukotsu DLC: content 00000002\E939382F..., harmonyrecomp_DLL_Ryukotsu.dll), level projects\zz_test_mb_mb4.json exported as Play's copy of the fresh copy (stage09_99, HoDEditor_09; needs_hodmods ["collision-shapes"]; the package carries data\enemy\DLL_ryukotsu\* and dll\enemy\DLL_RYuKOtsu.dll) through an in-process editor server, boss_rules.txt from the export (`tag/need stage09_99 2300 735 *`) in an own feature folder, play_chapter `--stage --proxy --no-mnk` (Simon, char 9), ViGEm pad. Scripts runner26\mb4_setup.py, mb4_drive.py; files runner26\mb4\ (tries 1-3 in mb4\try1..try3).

| Check | Result | Notes |
|---|---|---|
| MB-4 boot | **PASS** | hodproxy.log: `kinds: boss_rules on (1 tag rows, 1 need rows)`, `features: on (boss-rules: 3 hooks; ... self-check passed)`, `boss-rules: stage09_99: placement DLL_RYuKOtsu (1150, 735) recorded (handle 00000002)`, `boss-rules: intro with 1 Target tags` |
| MB-4 stand-in loads | **PASS** | handle 0x2 -> object 0x40b84850 (vt 0x821e1960) at (1150, 736), HP (+152) 300.0 = the recipe's; boss slot (enemy manager +652) = 0x2. It fights (contact, fire, hops, vanish) |
| MB-4 +466 vs +467 | **PASS** | HP written 1, then real whip hits. 5 ms samples (mean 4.52 ms, max 5.2): 12528.0 ms +466 0 / +467 0, HP 1.0, flags 0x104e -> 12532.1 ms +466 **1** / +467 0, HP -8.13 -> 12550.0 ms flags **0x10ce** (+466 1, +467 0). +467 showed 1 in a single sample at 14012.7 ms (0 again at 14017.3), 1.48 s after the clear. So +466 set first (18 ms before the clear) and the clear did not wait for +467. Handle 0x2 stayed in the enemy list with the same object (its death explosions are in the frames from 13.3 s) through the end. mb4\samples.txt (all), mb4\changes.txt |
| MB-4 clear | **PASS** | stage flags 0x104e before, 0x10ce after; log `boss-rules: every required enemy is beaten (1): the stage clears` |
| MB-4 chest at px 2160 | **PASS** | walked to x 2076 after the clear: a treasure chest on the floor about 70-80 px right of Simon (mb4\f_20_at2078.png, crop mb4\f_21_chest_zoom.png). As in MB-CH, no frame of px 2160 before the kill |
| game log | **PASS** | harmonyrecomp log: 0 [error]/[critical] lines (mb4\game_harmonyrecomp_001.log) |
| tries 1-3 (no hit) | note | Tries 1-3 landed no hit: the HP stayed 1.0 (+466/+467 0). Try 1 used 8 s of ground whips, try 2 jump and ground whips, and try 3 used 60 s with Simon's HP topped up but often walking to other offsets. Simon died twice ("Failed", flags 0x20e, results screen with no clear time). Try 4 used ground and jump whips 30-70 px left of its origin with Simon's HP topped up (memory writes): hit at 12.5 s. The stand-in itself is hittable. Its body is tall (153 px) and it vanishes and hops, so hits are hard to land |
| cleanup | done | game PID 56488 stopped, Get-Process harmonyrecomp empty; game_em23 deleted (with the Play's copy and the feature folder in it); nothing written to the dev install or projects\ (projects\zz_test_mb_mb4.json left as is) |
# Game test results 2026-12-03 07:14-07:19 KST runner 26: 7d shot_path rerun (proxy e35a94c)

Proxy `work\behaviour_dev\out\proxy_e35a94c\dxgi.dll` md5 421da9eb58c82e183af24a510d404e79 (HEAD e35a94c, with fb15572: shot_path writes the shot's module object, not its wrapper), put in as the kit's tools\bin\hodproxy. Fresh copy `recomps\wrexxial\game_r26h` + kit `work\r26h_kit` remade with runner26\h11\r26h.py make (git archive HEAD tools), `cotm-enemies-RESOURCES-1724f5f6e42c` copied from work\r6_kit's loader data again (no ROM touched). Every start logged "proxy next to the game: ...game_r26h\dxgi.dll md5 421da9eb... (tools/bin's)". Mods `work\behaviour_dev\shotpath_test\out\cotm-enemies-shotpath-sine.hodmod` (md5 1ad00bc7fb3e5d5b18877704d7953e40) and `-trap.hodmod` (md5 b14fc391694bbce251fb30660e801761), Added one at a time (id cotm-enemies v90, status compatible). Same level zz_test_r26h_sp (stage09_99): Poison Worm under the ceiling ledge at x 660 y 620, Simon (char 9) below at x 592, `--no-mnk`, ViGEm pad. Shot reader runner26\h12\shots.py: every ~5 ms it walks the handle table ([0x8291D9F0]+0xAC), takes obj = wrapper+0x180, keeps objects whose vtable is the thunked shot copy, and logs obj+0x5C/+0x60 as big-endian floats; runner26\h12\ana.py splits per shot, removes the straight line from y and fits the wave. Files: runner26\h12\ (sine1/sine2/trap .txt, .shots.txt, .proxy.log, start_*.log, s1.png, s2.png, t1.png, go12.sh). Copy and kit removed afterwards.

| Check | Result | Notes |
|---|---|---|
| boot: proxy log clean | **PASS** | all 3 starts: `behaviour: self-check passed (Lua ok, WebAssembly ok)`, `features: ... self-check passed`, `cotm-enemies loaded (Lua yes, 1 WebAssembly)`, 0 lines with "error" |
| sine: no crash, small worms follow the path | **PASS** | 2/2 runs ran the full ~24 s with no crash (stopped by PID; the old proxy crashed 2/2 at 4.6-7 s). 12 small worms per run, first at ~7 s. Every one: x 120.0-120.6 px/s from its own start x (rightward ones +120.3, leftward ones -120.0..-120.4, so mirrored), y straight-line trend 0 to -1.2 px/s, wave half peak-to-peak 24.1-26.6 px (sampling jitter included; 24.1-24.9 on the long tracks), period 0.79-0.80 s (zero crossings 0.793-0.798 s, best fit 0.80 s on all 24 tracks). Example sine1 shot 40bb2500 (obj 40bb26f0): t+0.27 x+31.9 y+16.2, t+0.55 x+66.2 y-26.2, t+0.82 x+98.2 y+3.4, ... t+16.8 x+2016.8. s2.png (16 frames): the pink worms float in mid-air left of the ledge at different heights instead of crawling the floor. Simon was never hit (HP 300 throughout: the worms travel at y ~650, above him) |
| trap (control) | **PASS** | proxy log: `cotm-enemies: pure function trap (shot_path): [trap] unreachable`, `cotm-enemies: turned off for the rest of this start: pure function trap failed`, `undone: 0 rules and claims withdrawn ...`. No crash over the full ~24 s. Only 1 small worm appeared (then the mod was off); it moved by the native code (-30 px/s, no 0.8 s wave) |

Note: the rightward worms keep going far past the room (x 2700 after 17 s) and live until the run ends; leftward ones vanish at x ~-38. Not part of this test; the native (trap) run had no such long flight to compare.
# Game test results 2026-12-03 07:00-07:07 KST runner 26: 7d shot_path in game (proxy_8b452a9)

Proxy `work\behaviour_dev\out\proxy_8b452a9\dxgi.dll` md5 1052d47937c7145244556f04639f7e52 (supersedes proxy_6f50e98 per the pure kinds 3 note), same kit/copy as above. Every start logged "proxy next to the game: ...game_r26h\dxgi.dll md5 1052d479... (tools/bin's)". Mods `work\behaviour_dev\shotpath_test\out\cotm-enemies-shotpath-sine.hodmod` (md5 1ad00bc7) and `-trap.hodmod`, Added in the kit's Mod Loader one at a time (id cotm-enemies v90). It first asked for the CotM ROM files, so I copied the already extracted `cotm-enemies-RESOURCES-1724f5f6e42c` from work\r6_kit's loader data into the kit (no ROM touched). Then: compatible, the clone modules were built (rexglue codegen, about 5 min), and the proxy log has `cotm-enemies: 10 enemies and shots declared, 21 field lines` and `behaviour: cotm-enemies loaded (Lua yes, 1 WebAssembly)`. Simon (char 9), `--no-mnk`, pad. Level zz_test_r26h_sp: a ceiling ledge (cells 36-48 x rows 36-37) with the Poison Worm (`@pworm`, custom enemy `mod:cotm-enemies/DLL_PWorm`) hanging under it at x 660 y 620, Simon below it at x 592, so the mass is in range and releases small worms. Files: runner26\h11\ (sp_sine3/sp_sine4/sp_trap .txt/.proxy.log, crash_20261203_070721_1/2.txt, sp_sine3_crash.txt, q1/q2/t1/t2/u1.png, z_sp_sine.png). The first two sine runs (worm on the floor, never fires) are in sp_sine1\ and sp_sine2\.

| Check | Result | Notes |
|---|---|---|
| trap: the path traps, the log says why, the mod goes off | **PASS** | proxy log: `cotm-enemies: pure function trap (shot_path): [trap] unreachable`, then `cotm-enemies: turned off for the rest of this start: pure function trap failed`. The game ran the full 20 s with no crash (stopped by PID). The worm's x froze (656) once the mod was off. Simon lost 3 HP a second from the first hit on (300->275 by 9.4 s), likely the worm's poison |
| sine: the small worms follow the path | **FAIL (crash)** | Both sine runs crashed the game. sp_sine3: the mass released small worms (z_sp_sine.png: they fall and wiggle along the floor toward Simon), one hit (HP 300->299 at 5.8 s, `first hurt`), then at ~7 s `exception 0xC0000005 at harmonyrecomp.exe+0x224EE3`, read 0x1442A6DBA, stack via exe+0x10CFACB. sp_sine4: crash at ~4.6 s after `first shot_think`, before any hit: `exe+0x1AE81CD` read 0x100000000, stack #01 exe+0x224FA8, #02 exe+0x10CFACB. The same mod with the path trapped (= native path) does not crash, so the sine path (positions set after the shot update) is the suspect. The wave itself was not readable in the frames before the crash: the worms on the floor look the same as native |

To the owner (pure kinds writer): the shot_path sine crash reproduces 2/2 on proxy_8b452a9 (crash logs saved, both through exe+0x10CFACB). Diagnosis needs Opus (engine/native).
# Game test results 2026-12-03 06:56-06:59 KST runner 26: player default hurtbox (RE request, overlay on, Soma)

Proxy: `out\hitbox_overlay_proxy\dxgi.dll` md5 e1ed923d71e7232c979186dc2f56066d as the kit's tools\bin\hodproxy (same kit/copy as above). play_chapter logged "proxy next to the game: ...game_r26h\dxgi.dll md5 e1ed923d... (tools/bin's)". The kit's built-in `hitbox-overlay.hodmod` (md5 7211b36e) was turned on with start = shown_pad, status compatible. Mod Loader start_setup: act ['hitbox-overlay'], env HOD_BEHAVIOUR=hitbox-overlay + redirects. Proxy log: `hitbox-overlay loaded (Lua yes, 0 WebAssembly, 2 data)`, 40 hooks, self-check passed, 0 errors. Soma (char 0), `--no-mnk`, empty flat level zz_test_r26h_hb. Reader runner26\h11\hbr.py: it finds the player the way drv.py does (handle table [0x8291D9F0]+0xAC, entity +8 bit 2, +0x930 == 1). It reads entity+0x980..0x98C as 4 big-endian floats plus state ctrl+572, about every 16 ms. Files: runner26\h11\hb1.txt, hb1.proxy.log, hb_idle.png, hb_crouch.png, z_hb1.png.

| Check | Result | Notes |
|---|---|---|
| (a) standing idle | **PASS** | 120/120 samples state 1: -4.00, -40.00, 4.00, -1.00 (8 px wide, 40 px above the feet to 1 px above). z_hb1.png left: the green hurtbox is a narrow upright box from the feet up to about the head |
| (b) crouched (Down held) | **PASS** | 117 samples state 8 + 3 samples state 7: -4.00, -16.00, 4.00, -1.00 (8x15). Note: the held crouch is state **8**, and 7 is only the first frames. z_hb1.png right: a short green box, same width, from the feet up |
| (c) jump frame with an art box | **not shown** | 60 jump samples (states 11 and 9): +0x980 stayed -4, -40, 4, -1. Either Soma's jump frames have no art box or +0x980 holds only the default (the art box sits elsewhere). No jump frame was captured |

Note: hbr.py's RS press put the camera at the far zoom, so the overlay boxes are small. z_hb1.png is a 6x crop (nearest-neighbour).
# Game test results 2026-12-03 06:46-06:58 KST runner 26: pure kinds 3 H1 noshot (enemy shot) on proxy_8b452a9

Proxy: `work\behaviour_dev\out\proxy_8b452a9\dxgi.dll` md5 1052d47937c7145244556f04639f7e52, as the kit's tools\bin\hodproxy (kit work\r26h_kit = git archive HEAD 7f08dac tools; fresh game copy recomps\wrexxial\game_r26h; Play copy exported into game_r26h\user, not the dev install). Every start logged "proxy next to the game: ...game_r26h\dxgi.dll md5 1052d479... (tools/bin's)" and the game's dxgi.dll still had that md5 after the start. Simon (char 9), `--no-mnk`, ViGEm pad daemon (PID 46592). Level zz_test_r26h_h1 (stage31_99): flat floor, Simon at x 560, a Skeleton Archer (`ya_skl`) at x 700 facing left, held between two 1-cell kerbs (x 640 / 768, arrows/bones fly over them), and a `honeb` skull at x 440. Same timeline in every run: HP 300, then short walks right (150 ms each, 3 s waits) toward the archer and back left (26 s). Driver runner26\h11\drv.py (hbo9's) + r26h.py + go.sh. Files: runner26\h11\ (h1ctl*.txt/.proxy.log, h1ns*.txt/.proxy.log, ta/na/nb/nc.png sheets, z_h1_ctl_hit.png, z_h1_noshot.png).

**The .hodmod can't be turned on:** the HEAD Mod Loader refuses `out\hitfilter-noshot.hodmod` (md5 01f2f3ec..., added fine): status incompatible, "made for  only (the HoD proxy runs it on that build)". Cause: the manifest has `needs: [behaviour]` but an empty `builds` list, and hodmod.py ~2958 wants the running build in `builds` for a feature mod with no exe groups. So the mod's own block went into the game as a feature-data behaviour folder (like runner 25's r25noshot): `behaviour.txt` = "api 1 / wasm hitfilter / pure noshot hitfilter hit_filter native noshot" (made by the kit's behaviourmod.parse_block + pure_lines from the hodmod's manifest), hitfilter.wasm from the hodmod (md5 1ed87d36, same as out\hitfilter.wasm), env HOD_BEHAVIOUR=r26noshot. Proxy log: `behaviour: r26noshot loaded (Lua no, 1 WebAssembly)` and the hub row `hit filter (hit_filter, WASM 18) 823C4EC8`. 0 error lines.

| Check | Result | Notes |
|---|---|---|
| Control (mod off): an enemy shot damages Simon | **PASS** | h1ctl4: 6 hits of 7 HP (300->261) in 26 s; h1ctl6: 2 hits (300->286). ctl_as_ns1 (the refused-mod run = mod off): 4 hits. z_h1_ctl_hit.png (ta frames 4-9): the archer's thrown bone arcs onto Simon and the hit spark shows, the archer stands about 60 px away behind its kerb (no contact). Hits put Simon in state 4 briefly, with no knockback (x unchanged) |
| H1 noshot: the shot reaches Simon and does no damage | **PASS** | h1ns2 and h1ns3, same timeline: HP 300 the whole 26 s, 0 drops (control 2-6). z_h1_noshot.png: in na 8-12 the bone passes through Simon's body and head with no spark, and in nb/nc the bones bounce on the floor behind him. No knockback |
| H1: contact still hurts, whip still hits | not rerun | runner 25 PASS (same proxy, r25noshot) |

Notes: (a) **For the owner:** the test .hodmod needs a `builds` entry (or the loader rule an exception for dev mods) to be turned on through the Mod Loader. (b) Pressing RS (zoom) in the control seemed to stop the hits (h1ctl2/3/5: 0 hits in 10-15 s, a bone even touched Simon in sa.png with no HP change). Unexplained: maybe the closer camera changes what the archer aims at. The PASS rows use only runs without RS.
# Game test results 2026-12-03 06:30-06:42 KST runner 26: YK2-6 yoko-dive-kick (lunge close-up, double jump back, landing, hurt box, remote)

Mod: built-in `yoko-dive-kick` (f17c690, docs/research/YOKO_DIVE_KICK.md). Owner session: not named in the notes or docs (the mod's start-here is MODLOADER_DLC_START_HERE.md). Kit: runner 24's work\r24_kit (git archive tools of that time) with game copy recomps\wrexxial\game_r24 (not the dev install, not game_fresh_v060). Proxy: runner24\proxy_c98397f\dxgi.dll md5 b4bb6cc5b4342d35a23b7cde64bcff52 (has f9eec8d + fde7c57), copied into the kit's tools\bin\hodproxy (the kit had 1052d479 = proxy_8b452a9, which lacks fde7c57). The md5 of game_r24\dxgi.dll after every start was b4bb6cc5 (the kit's old play_chapter has no "proxy next to the game" line). Proxy log: redirects on (1 file replaced), modules rexruntime match. Each run: a fresh mlrun.py (the kit's Mod Loader in-process, `yoko-dive-kick=on`, start_setup + after_start) reported "applied (dllyoko.dll loaded 1 time)", 3 writes, then the kit's play_chapter `--number 1 --character 7 --launch <cmd> --no-mnk` (--no-mnk patched into the kit's copy the way 736a6db does; the launch command has no mnk flag). Pad: the ViGEm daemon (PID 46592), window in front (probe moved 31 px every run). Camera: RS close zoom. Driver: runner26\yk26\drv26.py (runner24 yk\drv.py + in-loop PrintWindow captures tagged with state/m584/vy/HP, `capon/capoff`, `findz`, `relon22` = enemy follows the player once state 22 starts). Sheets: sheet26.py. Files: runner26\yk26\ (yk2b/yk3b/yk45/yk5b .txt logs, *_idx.txt, *_sheet.png, ml_*.log). Kick: state 22, action (m584) 45 straight / 46 diagonal; bounce = vy -300, state 11, m584 28.

| Check | Result | Notes |
|---|---|---|
| YK2 lunge close-up | **PASS** | k2d_sheet.png (diagonal, state 22 m46): frames 10-13 show the lunge, one leg thrust down-forward and the body back, from takeoff to touchdown (render about 1 frame behind the state). k2s_sheet.png / k4s_sheet.png (straight, m45): the same lunge frame for the whole dive (k4s 34-37, facing left). The old crops were too wide; these are full-res crops |
| YK3 hits an enemy, bounces, double jump back | **PASS** | k3c_sheet.png: diagonal kick into a penned zombie (`zombi`, HP 5000): hit spark + damage "2" on the zombie (frames 16-18), bounce vy -279.6 (state 22 -> 11). A pressed in the rise -> state 12 (double-jump state) with vy reset to -192.9, the same as a normal double jump (-193..-195). Control in the same game (yk3.txt 10.5 s): after a normal double jump a third A does nothing (state 15 stays). In k3b A came at the bounce's top: state 13 with vy +11 and no new rise. A press during the rise is needed. The straight kick also bounces off the candle at x 504 (k2s, destroyed, coin) |
| YK4 landing after a kick | **PASS** | k4s_sheet.png: straight kick lands in state 18 (m37, the normal landing animation; crouched landing pose frames 39-42), stands (state 1) 0.73 s later, then walks (state 5, x 467 -> 493) and jumps normally. Diagonal (k2d): lands to state 7 (m20), then state 9 because Down was still held. No stuck state, no sliding |
| YK5 hurt box during the dive | **PASS** (diagonal) | k5d_sheet.png / yk5b.txt: a zombie (made active first, penned at dx -70 for 2 s) moved onto her body (x-6, y-20) as state 22 began. HP 300 -> 294 at t 8.229 **while state 22 (m46)**, then hurt state 28 with knockback; damage "6" shown (frames 17-19). Straight (k5e, zombie at x+4, y-28): the leg box hit the zombie first and she bounced (state 22 -> 11), and was hit later in the rise (state 28, HP 294), not in the dive. First tries (k5a-c) were INVALID: a buried zombie was moved and never touched her |
| YK6 remote player sees the same frames | **BLOCKED** | Needs a second machine or online session (like EM15). Not run |

Notes: (a) the straight kick bounces off breakable candles too (vy -300), as a hit should. (b) Teardown: `python -I runner25\yk\kit_setup.py remove` -> "removed"; work\r24_kit and game_r24 are gone; the junction targets (recomps\wrexxial\game\assets, toolchain, work\r6_kit\work\enemy_modules) still exist. `git status --short work` is the same before and after. No harmonyrecomp and no mlrun process left. Lock still held by runner 26 (extended).
# Game test results 2026-12-03 06:24-06:28 KST runner 26: CV-G1..G3 Character Viewer in game (426b963)

Same run set-up and proxy as above (md5 e1ed923d71e7232c979186dc2f56066d, verified in the play_chapter line and after the start; `--no-mnk`, game env without HARMONY_MNK_MODE). The character was Soma (`--character 0`). The hitbox overlay stayed on to show boxes. Viewer side: `hodlib.charviewer.base_data("soma")` run from the kit against the same game copy (runner26\hbo9\cv_soma.json). Game side: cvdrv.py (drv.py + per-sample log of ent+0x38, ent+0x3C and sprite+0x00..0x4F). It logs about every 16 ms: state ctrl+572, motion ctrl+584, ent+0x38, the frame id = high half of ent+0x3C (0xFFFF on the state's first tick), and the motion tick = sprite+0x14. Other enemies were killed (HP 0) during the runs. Files: runner26\hbo9\cv1.txt, cv1_tr.txt (transitions), cmp.py output in this note, cv2.txt + meter2.txt, sjump2.png.

| Check | Result | Notes |
|---|---|---|
| CV-G1 state/motion ids | **PASS** | stand: state 1 motion 2; walk: 2 / 9; backdash: 6 / 42; jump: 11 / 28. All four equal the viewer's state -> motion rows. Also matching: 19 -> 38, 8 -> 21, 27 -> 55, 28 -> 56 (hurt), and 24 -> 146 (crouch attack = the 145 pair +1). New for the viewer: state 9 "stand up" plays motion 22 (the viewer has no motion), and states 14/16 -> 34 and 17 -> 35 after the jump. Motion 31 was not hit: a standing jump picks 28 |
| CV-G1 "entity+0x38 = playing animation" | **MISMATCH in the check text, not the viewer** | ent+0x38 holds the **motion** id (2, 9, 42, 28, 56...), always equal to ctrl+584, not the anim id (0, 2, 21, 11). The game's frame id is the high half of ent+0x3C. It equals the viewer frame's `opd` field, not its index in `frames` |
| CV-G1 keys at 60 fps | **PASS** | Frame@tick, game vs viewer: stand 1@2 2@4 3@8 4@13 5@18 6@21 7@25 6@36 5@39 4@45 3@50 2@56 vs 1@1 2@5 3@9 4@13 5@17 6@21 7@25 6@35 5@40 4@45 3@50 2@56. Walk 7@2 24@3 25@4 393@7 394@10 395@12 396@17 397@22 398@25 vs 7@1 24@2 25@4 393@7 394@10 395@13 396@17 397@22 398@25. Backdash 107@2 108@4 107@11 36@16 37@19 38@22 1@24 vs 107@1 108@4 107@11 36@15 37@19 38@22 1@25. Every key and length matches within the +-1 tick of the sampling |
| CV-G1 keys at 30 fps (F7) | **PASS** | At 30 fps the motion tick steps by 2 (odd values only). The frame shown at tick T is the viewer's key at the even tick T-1. Stand: 1@3,5 2@7,9 3@11,13 ... 7@27-35 6@37,39: all match. Backdash: 38 is still shown at tick 25, then 2@27. So the 1-tick key opd 1, which starts on the odd tick 25, is **never drawn** at 30 fps, while at 60 fps it was (1@24-26). The 1-tick key opd 2 (even tick 26) is drawn. This is what the viewer's key strip says |
| CV-G1 backdash tail | **NOTE** | The game leaves state 6 for stand at tick 25-27. So the anim-21 tail (1-tick keys 2..7..0, ticks 26-37) is never played at 60 fps either; at 30 fps only opd 2 shows. The viewer shows the whole 37-tick anim. It could mark the part after the state's exit |
| CV-G1 boxes | **PARTIAL** | Jump frames 75/76: the viewer lists hurt box 0 (x -4, y -40, 8x32). The game overlay draws a narrow green hurtbox of about that size (sjump2.png). But the overlay also draws the same green hurtbox in the **stand** pose, where the viewer's anim-0 frames list no boxes (sstand2.png / sjump2.png frame 1). So the game's player hurtbox does not come only from the frame's box list, or the viewer misses stand's boxes: the owner should check. Not done: the "enemy shot hits inside box 0 only" test (no penned shooter run in the time) and Soma body attack boxes (box 1: none seen) |
| CV-G2 voice at state enter | **PARTIAL** | 9 standing attacks (state 23, motion 145) 1.5-1.6 s apart, with the Core Audio peak meter (docs\start_here\music_pack_tools\audio_meter.ps1, 5 ms polling, its timestamps rounded to 0.1 s). Stage music is on all the time (median peak 0.144). 8 of 9 attacks give a burst > 0.25 at the attacks' 1.57-1.60 s spacing (meter2.txt). But the meter can't tell the voice from the swing SE. Its 0.1 s stamps and the drv/meter clock offset (fitted from the same bursts, about 4.2 s) can't place it on the first frame. The voice queue "ctrl entries 277/278" are vtable entries (code), not data words, so there was nothing cheap to read. Not done: which voice id plays on which state change |
| CV-G3 custom character | **SKIPPED (not available)** | The only test13 package (work\charhost\charhost-test13.hodmod, Simon host) has no script states: test13.lua has no `hod.state`, and the manifest has no `states` list. The check says to skip in that case |

Clean-up: game PIDs 54656 (task A) and 56012 (task B) stopped; Get-Process harmonyrecomp empty. game_r26q and r26q_kit removed (`r26q.py remove`). projects\zz_test_r26_hbq.json (made by this export) deleted. projects\zz_test_r26_c163.json is from an earlier block and was not touched. No servers left (the export's editor server ran in-process on 127.0.0.1:8831 and was shut down). The test lock is still held (extended to 07:20).
# Game test results 2026-12-03 06:19-06:23 KST runner 26: hitbox overlay draw order recheck (890dab0)

Proxy: `out\hitbox_overlay_proxy\dxgi.dll` md5 e1ed923d71e7232c979186dc2f56066d. play_chapter logged "proxy next to the game: ...game_r26q\dxgi.dll md5 e1ed923d... (tools/bin's)", and game_r26q\dxgi.dll still had that md5 after the start. Kit work\r26q_kit = git archive HEAD (736a6db) tools. Its `tools\modloader\mods\hitbox-overlay.hodmod` is 8645 bytes, md5 7211b36e4f87404d7a94c6caad3c6a9b (checked in the kit). This DLL is the kit's tools\bin\hodproxy, with a fresh game_r26q. The Play copy was exported into game_r26q\user (HoDEditor_31, stage31_99), not the dev install. The kit's Mod Loader in-process turned on `hitbox-overlay` with start = `shown_pad` (apply notes [], status compatible). Then the Loader's start_setup gave env `HOD_BEHAVIOUR=hitbox-overlay` + redirects, and the kit's play_chapter ran `--launch <exe cmd> --no-mnk` with Simon. **No mnk:** the launch command has no mnk flag. psutil read the running game's environment: `HARMONY_MNK_MODE` was absent (None), `HOD_BEHAVIOUR=hitbox-overlay`. The exe has no "HARMONY_MNK_MODE" string anyway; only the release launcher script reads it. Level: block 4_1/7's cell row and wall pen with the Axe Armor (axe_am), plus a Final Guard (`final`) and a Disc Armor (`disk00`) in their own pens. Proxy log: `hitbox-overlay loaded (Lua yes, 0 WebAssembly, 2 data)`, 40 hooks, self-check passed. No error, budget or exceed lines over both runs. Driver: runner26\hbo9\r26q.py (from hbo7\r26p.py) + drv.py (vks = key held 600 ms with the game window in front, fg=True every time). Pad: the ViGEm daemon (PID 46592). Camera at the close zoom (RS). The Axe Armor was penned at Simon +60 px with HP 5000. Files: runner26\hbo9\ (A/B/C/D.png 12-frame sheets, z_axe.png zoomed crops, fps_*.png, z_fps_*.png, run*.txt).

| Check | Result | Notes |
|---|---|---|
| Hurtboxes over the attack fill (F5 + F9 on) | **PASS** | z_axe.png: with F9 off (C) the Axe Armor shows two red attack boxes with red fill: its body and its shield. With both on (A, and D after the toggles) the green hurtbox and the yellow guard box are drawn over those red boxes in the same places. Their outlines are fully visible, and only the fill underneath is tinted orange. All 12 frames of A and D show this, including while it throws axes (the thrown axe keeps its own red box). Block 7's note (the red fill hides the green/yellow boxes) is fixed |
| F5 off | **PASS** | B: no red. Green hurtbox (green fill) + yellow guard box only |
| F9 off (F5 on) | **PASS** | C: red attack boxes only, no green/yellow |
| (2) Shield guard box | **PASS** | No extra enemy was needed: the Axe Armor's shield has a yellow GUARD box (legend: yellow = GUARD). It covers the shield sprite on the left of its body (z_axe.png, B and A/D) and sits in front of the body's green hurtbox |
| (1) F2 frame-time/FPS counter | **PASS** | F2 shows the runtime's counter at the window's top left. PrintWindow can't see it. A screen grab (PIL ImageGrab of the window rectangle, game in front, hbo9\fs.py) can. Overlay on: 59/60/60 FPS, 16.9/16.6/16.7 ms (z_fps_on.png). F8 off: 60 FPS x5, 16.6-16.8 ms. F8 on again: 60 FPS x5, 16.6-16.7 ms (z_fps_offon.png). No measurable cost from the overlay on this stage |

Notes (not fix targets unless the owner says so): (a) the Final Guard (`final`, in its own pen) is drawn with a big **orange** box, the PLAYER ATTACK colour (f0.png, g2.png, sstand.png). Either the overlay classes its body/attack box as a player attack, or the colour is shared. Worth a look by the owner. (b) The FPS counter sits under the legend's top rows: it overlaps the "PLAYER ATTACK" swatch, but both stay readable. (c) The test level's HP writes (hpset 300) kept Simon alive under the axes.
# Game test results 2026-12-03 05:59-06:16 KST runner 26: TINT-1..5 body tint / Prismatic Plodders (1cf56f1)

Proxy: `work\behaviour_dev\out\proxy_1cf56f1\dxgi.dll` md5 41c2859d987ae99f67459c6bfdf0cabf. play_chapter (kit's, `--keep-proxy`) logged "proxy next to the game: ...game_r26t\dxgi.dll md5 41c2859d... (tools/bin's)", and game_r26t\dxgi.dll still had that md5 after the start. Set-up: a fresh copy recomps\wrexxial\game_r26t, plus kit work\r26t_kit (git archive HEAD tools, this DLL as the kit's tools\bin\hodproxy, paths.json pointing at the copy). Not the dev install's Play slot. The kit's Mod Loader in-process added and turned on the mod. Then start_setup gave env `HOD_BEHAVIOUR=example-prismatic-plodders` + redirects, and the kit's play_chapter ran `--number 1 --character 0` (Soma). Driver: runner26\tint\r26t.py (from hbo7\r26p.py). Pad: the ViGEm daemon (PID 46592). Files: runner26\tint\ (s*.png frames, z_*.png sheets, jump_*.txt memory logs, r26t_hodproxy.log).

**Package FINDING (not a game check):** the 1cf56f1 package `example-prismatic-plodders.hodmod` (2853 bytes, beside the DLL) **can't be turned on in the Mod Loader**. HODMODS.apply refuses it with "Prismatic Plodders (example) can't be turned on: made for  only (the HoD proxy runs it on that build)". The manifest has no `"builds"` list, so hodmod.py:2958 refuses every build for a behaviour mod. For the game checks the same package was repacked with only the `builds` list of the built-in hitbox-overlay.hodmod added (wrexxial-v0.6.0-2d977c2 and wrexxial-v0.6.0; runner26\tint\plodders_builds.hodmod). The Lua and settings are byte-identical. The example (or the packer) needs `builds`.

Shop + equip through the game's menus: play_chapter's fast start put Soma in Chapter 1. Then Start -> Exit Game -> Yes (one mouse click on the runtime's message box: click.py) -> title -> Single Player -> Shop -> Buy -> Legs. Prismatic Plodders was listed at 1 G, with its name and text (s10_legs.png). The save had 0 gold, so the gold word game+13452 was set to 100 (SHOP_RE.md). Bought 1: stock 1, gold 99 (s13_bought.png). Main Menu -> Defensive Gear -> Legs -> equipped (s18_equipped.png). Then Start the Game.

| Check | Result | Notes |
|---|---|---|
| TINT-1 boot | **PASS** | booted with md5 41c2859d. Log: "example-prismatic-plodders loaded (Lua yes, 0 WebAssembly, 2 data)", features self-check passed, all 37 hooked functions Wrexxial v0.6.0. No crash over 3 stage loads and 2 exits to the title. No error lines; budget peak lua 314/1000000 |
| TINT-2 equipped | **PASS** | log "Prismatic Plodders on: jump x0.71, stats -1" at the stage start. **Pulse:** red, orange, yellow, green, cyan, blue, violet, magenta, back to red, about 14 frames in 2.0 s, so a loop of about 1.5-1.6 s (s24_pulse.png, s33_hurt.png). **Stats:** log "STR total ... game 5.00, with modifiers 4.00"; ATK 9.50 -> 8.50; LCK 5.00 -> 4.00; DEF 4.50 -> 3.50; INT 5.00 -> 4.00, so all 5 are -1. **Jump:** "jump of player 0: vy -280.8 -> -195.8 (k 0.71)". Memory rise 39.3 / 39.6 px with the boots vs 74.9 / 74.9 px without, a ratio of 0.53 (jump_on.txt vs jump_off.txt). In the lobby the status page shows the game's own numbers (DEF 3 -> 4 from the Sandals row, rest 5): the script only runs in a stage, as designed |
| TINT-3 unequip | **PASS** (in the lobby) | Defensive Gear -> Legs -> Y Unequip (s43_unequip.png), then the stage. Soma has his normal white colours, still over 8 frames (s46_off.png, s47_offseries.png). Jump rise back to 74.9 px. After an attack and a cast, no "total of" or "jump of" modifier lines and no "on" line in the new log tail. Not done: taking the boots off in the middle of a stage (HoD's stage pause menu has no equipment page), so the script's own withdraw path ("Prismatic Plodders off") was not hit |
| TINT-4 stage change while equipped | **PASS** | with the boots still worn: Exit Game -> title -> Select a Chapter -> Chapter 2 -> Start, with no re-equip. Log again "Prismatic Plodders on: jump x0.71, stats -1" (509 s). The rainbow pulse shows in Chapter 2 (s41_ch2pulse.png), jump vy -280.9 -> -195.9 (k 0.71), rise 39.3 px (jump_ch2.txt), STR 5 -> 4 and ATK 9.5 -> 8.5 |
| TINT-5 hurt flash | **PASS** | zombie hits captured every frame against HP read from memory (hurt.py). With the boots (HP 219 -> 213, s34_hurt.png) the game's hurt look still shows over the tint: the bluish-white glow afterimage, white edge highlights on the body, and the white hit arc. It matches the same hit without the boots (HP 303 -> 297, s49_hurt_off.png). Side-by-side: z_hurt_compare.png |

Notes: play_chapter's fast start sets `HARMONY_MNK_MODE=true` in the game's environment (play_chapter.py:536). That is the same for every runner start; the game was driven only by the ViGEm pad, plus one click on the Exit Game "Yes" box each time (3 clicks). Clean-up: game PID 51316 stopped; game_r26t and r26t_kit removed (`r26t.py remove`); no projects\zz_test_* made. The test lock is still held.
# Game test results 2026-12-03 05:52-05:58 KST runner 26: hitbox overlay recheck (968c9a8)

Proxy: `out\hitbox_overlay_proxy\dxgi.dll` md5 e1ed923d71e7232c979186dc2f56066d. The start logged "proxy next to the game: ...game_r26p\dxgi.dll md5 e1ed923d... (tools/bin's)" and game_r26p\dxgi.dll had that md5 after play_chapter (hodproxy.log itself prints no md5). Kit work\r26p_kit (git archive HEAD tools, so the built-in `tools\modloader\builtin\hitbox-overlay` and `mods\hitbox-overlay.hodmod` 8550 bytes of 968c9a8; the .hodmod's hitbox_overlay.lua md5 e4b6ad65 = the checkout's built-in file, so no rebuild was needed) with this DLL as the kit's tools\bin\hodproxy, and a fresh game_r26p. The kit's Mod Loader in-process (runner26\hbo7\r26p.py, from hbo\r26o.py) turned on `hitbox-overlay` with start = `shown_pad` ("Shown; holding the left stick click 1 s also turns it on/off"; apply notes [], status compatible), then the Loader's start_setup -> env `HOD_BEHAVIOUR=hitbox-overlay` + redirects, the kit's play_chapter --stage stage31_99 (Play copy exported into game_r26p\user, not the dev install), Simon. Same level as block 4_1 (cell samples on row 38, Axe Armor, wall pen). Proxy log: `hitbox-overlay loaded (Lua yes, 0 WebAssembly, 2 data)`, art found as "p_dbg00", 40 hooks; the only overlay line is the start's `[info] ... waiting for its art`; no error, budget or exceed lines (r26p_hodproxy.log). Keys: keybd_event with the game window in front; "quick" = key down and up with no wait between (shorter than a frame), "slow" = held 600 ms. Pad: the ViGEm daemon (PID 46592). Files: runner26\hbo7\ (run_a..run_e.txt driver logs, a*/b*/c*/d*/e*.png frames, z_*.png labelled sheets).

| Check | Result | Notes |
|---|---|---|
| a) F9 hurtboxes, quick taps | **PASS** | with F5 hits hidden so the green boxes are not covered: on -> off -> on -> off (z_c9.png c0, c_q9_1..3). (In the first pass with hits shown the red/orange fill covers the green boxes, so z_a9 could not be judged.) |
| a) F9 hurtboxes, slow presses | **PASS** | off -> on -> off -> on (c_s9_1..3); also b9a/b9b/b59/b59b in z_b.png |
| a) F1 collision, quick taps | **PASS** | blue cells -> brown real tiles -> blue -> brown (z_a1.png a_s9_3, a_q1_1..3). Block 4_1's F1 FAIL is fixed |
| a) F1 collision, slow presses | **PASS** | brown -> blue -> brown -> blue (a_s1_1..3) |
| b) F5 hitboxes | **PASS** | slow: red boxes off/on (b5a, b5b); quick: on/off (c_q5_1, c_q5_2) |
| b) F8 everything | **PASS** | quick: all off (legend gone, brown tiles) / on (c_q8_1, c_q8_2); slow: off / on (c_s8_1, c_s8_2) |
| c) LS hold 1 s | **PASS** | hold LS 1.3 s: shown -> hidden (d0, d1); again -> shown (d2) |
| c) LS held 3 s | **PASS** | one toggle only: series d3s.png (12 frames over ~4 s from the hold's start) shown for the first 3 frames, hidden in the other 9; d3 after release hidden; another 1.3 s hold -> shown (d4) |
| c) LS short tap (200 ms) | **PASS** | no toggle (d5) |
| c) RS click | **PASS** | three RS clicks cycle the camera zoom (d6 close, d7 far, d8 normal); the overlay stays shown in all three |
| d) F8 with another window in front | **PASS** | focus moved with SetForegroundWindow to the taskbar (Shell_TrayWnd; the log confirms the game was not in front), F8 tapped, focus back with SetForegroundWindow on the game window (no mouse click). Three timings: return after 0.5 s (e1), return at once (e2), return after 2 s (e3): no toggle in any; e1o (taken while the taskbar was in front) also unchanged. Control: F8 in the game then toggled off/on (e4, e5) |
| Proxy log | **PASS** | no error/budget/exceed lines over the whole run |

Note (not a fix target): with F5 hits shown, Simon's own box is drawn orange (player attack colour) instead of the green hurtbox, and the Axe Armor's red fill hides its green/yellow boxes (b0 vs b5a); hurtboxes are only seen clearly with F5 off.
# Game test results 2026-12-03 05:45-05:51 KST runner 26: WASM enemy rerun after the art fix (zz-wasm-enemy, check 4, tools at 7e5ad14 incl. 3db08e6)

Rebuilt `work/test_mods/zz_wasm_enemy.hodmod` (5570 bytes; recipe `"art": "template"`) with tools/make_test_wasm_enemy_mod.py. Fresh kit work\r26r_kit (git archive HEAD tools, HEAD 7e5ad14, its hodlib/moduleclone.py has `TEMPLATE_ART`) + copy game_r26r; the kit's work\mod_enemies was a fresh folder (not the r6_kit cache), enemy_modules stayed on the shared cache. Proxy: the par5 dev DLL, md5 cff8471337a5180af96d1424658d24b0, in the kit's tools\bin\hodproxy\dxgi.dll; both starts logged "proxy next to the game ... md5 cff84713... (tools/bin's)". The mod was added in the kit's Mod Loader in-process and turned on (built in about 30 s). The kit then had `work/mod_enemies/zz-wasm-enemy/DLL_ZzWsm/sprites/DLL_ZzWsm/` with p_FCbat.opd, c_FCbat.col, f_FCbat.csr. Test level: one DLL_ZzWsm at x 520 y 700, exported as Play's copy through the kit's editor server; the export path was asserted to be in game_r26r (`game_r26r\user\...\HoDEditor_09`), and the package had `data\enemy\DLL_ZzWsm\` with p_FCbat.opd (1056), c_FCbat.col (16416) and f_FCbat.csr (8752). Started via the Loader's `start_setup` (`HOD_BEHAVIOUR=zz-wasm-enemy`), play_chapter `--start-env`, char 9, ViGEm pad, no mnk. Two starts. Scripts: runner26\r26r.py, memr.py, rsz.py, grab.py. Logs: runner26\r26r_run1/run2_hodproxy.log, r26r_run1/run2_game.log, r26r_fight.log, r26r_fight2.log; frames in r26r_frames\.

| Check | Result | Notes |
|---|---|---|
| 4 kit art (`"art": "template"`) | **PASS** | the three FCbat sheets were in the kit's mod_enemies and in the package's `data\enemy\DLL_ZzWsm\` |
| 4 modules + load | **PASS** | `zz-wasm-enemy: 2 enemies and shots declared`, `wasm-enemy: loaded, handlers registered=1`, `behaviour: zz-wasm-enemy loaded (Lua no, 1 WebAssembly)`, `1 of 1 mods loaded`. No `turned off`, no `wasm trap`, no crash (0 matches in both proxy logs) |
| 4 drawn as the Bat | **PASS** | game log: no NtCreateFile failure for `p_FCbat.opd` (run 1's `DLC13:\data\enemy\DLL_FCbat\p_FCbat.opd` failure is gone). Full-resolution crops (r26r_frames\n05_zoom.png) show the Bat's hanging sprite, moving with the sway. Expected failures only: `DLC14:\data\enemy\DLL_region\p_region.opd` and `DLC13:\data\enemy\DLL_ZzWsm\p_ZzWsmc.opd`; also `DLC13:\data\enemy\DLL_ZzWsm\p_FCbat_idx.dds` / `p_FCbat_uv.uvb` (the optional texture probes that base sheets fail the same way, such as `p_com00_idx.dds`) |
| 4 think / enemy_move / held | **PASS** | `think decl_id=wbat kind=2 x=520 y=700 hp=10`, `enemy_move 40,0 -> 1`. Memory over 10 s: x swayed about 520-580, y fixed at 700, no chase |
| 4 enemy_shot / shot_think / shot_end | **PASS** | `enemy_shot id=16466 -> 1 fired=1..4 refused=0` every 3 s (the mod logs the first 4 only), `shot_think decl_id=wball kind=4 owner_kind=2 owned=1..2`, `shot_end after 4 s -> 1 ended=1..3`. Shots not drawn, as expected |
| 4 hits lower HP | **PASS** | one whip hit: HP 10 -> -18.5 (28.5 damage, a `28` popup in r26r_frames\k_sheet.png), the bat died on that hit in both starts. Run 2: HP was written to 60 first, but the game put it back to 10 (max HP) before the hit, so several hits could not be shown |
| 4 kill -> `dying` | **PASS** | run 1 `119.294 ... dying decl_id=wbat kind=2 answer=-1 (the template's own death)`; run 2 `25.347 ... dying decl_id=wbat kind=2 answer=-1 (the template's own death)`, after `first hit`, `first death`, `first dying`. The Bat's red death burst in k_sheet.png; afterwards the bat is not drawn (n06_after_pl3.png). Its object stays in the enemy list with +466 = 1 and HP -18.5 |
| 4 game log | observed | the same 2 `[error] Unknown module magic: 7B0A2022` / `4D5A7800` lines as run 1; no critical lines. The game log stops being written at the stage start (both runs, as in run 1) |
| other | observed | the right stick did not zoom the camera in this room (it already shows the whole map) |
| cleanup | done | game stopped by PID both times (Get-Process harmonyrecomp empty); game_r26r (junctions removed first) and work\r26r_kit deleted; work\test_mods\zz_wasm_enemy.hodmod and projects\zz_test_r26r_wasm_enemy.json removed. The dev install was not touched. The module build stays in the shared cache work\r6_kit\work\enemy_modules\wrexxial\DLL_ZzWsm |
# Game test results 2026-12-03 05:39-05:44 KST runner 26: Enemy Maker 237 attack box recheck (descriptor on D, box 1 apart)

Same proxy (each run logs md5 9972d840... NOT tools/bin's). Normal variant (DLL_EMnrm, attack box on, touch off) with frame 9's boxes `[[-3,15,40,40],[55,15,95,40]]` (box 1 15 px past the picture's body box). Snort's picture faces left, so image +x is its rump: placed at x 400 facing left, box 1 lies on the rump side, and Simon (player x 640) comes from the right, faces left and whips toward it. Two runs, a script with no movement and no turning: atk5i (`anim 0` loop, no box 1: measures the whip reach on the body) and atk5b (`attack 4` loop: frame 9 with box 1 all the time). Per step: walk (memory x) to dx = player x - enemy x, then 7 X swings in 3.4 s. Each enemy HP drop logged with the positions, then HP written back to 200; player HP topped up below 150. Files runner26\atk5i_*, atk5b_*, atk5b_crop.png (frames 26.24/26.36/26.45 at dx 92, 34.3 at dx 72).

| Check | Result | Notes |
|---|---|---|
| 237 descriptor on D | **PASS** | D = [S+62424] (0x40b93390 / 0x40b933e0): u8 D+17432 = 1 from 1.61 s; D+17440/D+17444 = 0x40b7f680/0x40b7f6b4 (atk5b 0x40b7f800/0x40b7f834): one 52-byte element `ffffffff 00000001 01000000 ... 43480000 43480000` (first word becomes 0x40400001 at 6.2 s in atk5b). Stand-in mirror S+62372: begin/end/cap 0x43e87bd0/0x43e87c04/0x43e87c04 (atk5b 0x472296a0/0x472296d4): one 52-byte element. S+17432 stays 0 (block 1's 0 was the wrong object) |
| 237 body reach (atk5i, no box 1) | reference | 0 hits in 7 swings at dx 148, 131, 112, 99, 88, 78; 6 of 7 hit at dx 69, 58, 48 (19 HP each). So the whip reaches the body only below dx about 70-78 |
| 237 bite from box 1 hurts | **PASS** | atk5b: player hurt 11 HP per bite at dx 72, 64, 53, 43 (3 bites per 3.4 s step, then every 1.24 s while standing at dx 43); never at dx 83 or more (touch is off, so the damage is box 1's) |
| 237 whip on box 1 alone takes no HP | **PASS** | atk5b at dx 148, 129, 114, 103, 92, 83: 0 enemy HP loss in 42 swings while box 1 is out. At dx 92 the crop shows the whip tip just short of the rump, i.e. across the 15 px gap and box 1 (box 1 also reaches Simon's body at dx 72, so at dx 83/92 the whip overlaps it). Positions: enemy x 400.0 y 735, player y 736 every step |
| 237 whip on the body still hurts | **PASS** | atk5b at dx 72, 64, 53, 43: 4 of 7 swings hit for 19 HP each (fewer than atk5i's 6/7: the bites interrupt Simon's swings) |
# Game test results 2026-12-03 05:33-05:39 KST runner 26: Enemy Maker 163 recheck (walls off + gravity off)

Same proxy as block 1 (runner26\build_head\work\behaviour_dev\out\proxy_aot\dxgi.dll): the run logs "proxy next to the game ... md5 9972d84003c7969824747fa13475e132 (NOT tools/bin's)". Fresh game_em23, Simon (char 9), ViGEm pad, no mnk, player HP top-up. Harness runner26\em5.py (em_boss.py + variants c163b/atk5i/atk5b), `python -I em5.py c163b 45`. Same level as block 1 (all cells floor, player at x 928), same five classes in mode "extend", script `state a: / walls off / gravity off`. Files runner26\c163b_* (c163b_series.txt = the time series below, from ana163.py).

| Check | Result | Notes |
|---|---|---|
| 163 nothing sinks with gravity off | **PASS** | no class goes below its start y in 45 s (block 1: three fell out of the level). Glasya y 736 all run; Fleaman 735 +/-4 between hops; Merman 710 all run; Cave Troll and Malachi go UP, not down (below) |
| 163 Glasya Labolas (x 480) | not stuck, idle | st 0 -> 1 at 6.3 s, then st 1, +0xF3D0 = 0, x 480 y 736 to 45 s. Never state 4/5, sub 2 never seen (player 448 px away: it never noticed him) |
| 163 Fleaman (x 672) | **not stuck** | st 2 (hop in place, sub 0/1/2, y 702-740) 6.3-10.8 s, then st 4 from 10.8 s: hops around x 474-1092, y back to about 735 after every hop (its hop height is its own, not gravity). Reaches state 4 normally |
| 163 Cave Troll (x 768) | **stuck (in the air)** | jump st 2 at 6.3 s: x 768 -> 1044, y 712 -> 25 by 10.9 s (no gravity: it never comes down), st 2/3 flips to 12.0 s at y -8 (the level's top), then st 3 at x 1027 y -7.86 from 12.0 s to 45 s. It waits in state 3 for a landing that never comes |
| 163 Malachi (x 1088) | not stuck in a landing, leaves | st 0/3 in place (sub 0x51, 0xa0, -1) 7.3-19.9 s at y 697, then st 1 (sub -1, never sub 3) from 19.9 s: drifts up and left, y 697 -> 492 (22 s) -> -24 (28 s) -> -1309 (43 s), out of the top of the level |
| 163 Merman (x 1216) | **never leaves its walk** | st 0 the whole run, sub constant: walks right at about 40 px/s at y 710, x 1216 -> 2703 at 43 s (through the walls, past the level). Never enters state 1, as the warning says |
| 163 the Enemy Maker's landing-wait warning | **confirmed in part** | with gravity off, the Cave Troll is stuck in its state 3 and the Merman never leaves its walk; the Fleaman is fine; Glasya never acted; Malachi flies off instead of waiting |
# Game test results 2026-12-03 05:24-05:31 KST runner 26: hitbox overlay built-in mod (proxy f413ab32)

Proxy: `out\hitbox_overlay_proxy\dxgi.dll` md5 f413ab3241f3032dcaf34784c0b99982. Each start logged "proxy next to the game: ...game_r26o\dxgi.dll md5 f413ab32..." and game_r26o\dxgi.dll had that md5 after play_chapter. Kit work\r26o_kit (git archive HEAD tools, with this DLL as the kit's tools\bin\hodproxy) and a fresh game_r26o. The kit's Mod Loader, in-process (runner26\hbo\r26o.py, from r26k.py), turned on the built-in `hitbox-overlay` with option start = `shown_pad` (apply notes [], status compatible). Then the Loader's start_setup -> env `HOD_BEHAVIOUR=hitbox-overlay` + redirects, and the kit's play_chapter --stage, Simon. Level: flat floor with sample cells on row 38 (0x01 0x02 0x03 0x23 0x33 0x07 0x08 0x41 0x81 0xC1 0x05), an Axe Armor (HP set to 5000) and the player inside one wall pen. Proxy log: `behaviour: hitbox-overlay loaded (Lua yes, 0 WebAssembly, 2 data)`, `behaviour-art: art found as "p_dbg00"`, 40 hooks including "shape register (debug view)" / "collision lists (debug view)". The only overlay line is `[info] ... waiting for its art` at the start; no error, budget or exceed lines. Keys sent with keybd_event to the focused game window, pad through the ViGEm daemon. Files: runner26\hbo\ (hbo1-7.txt, hbo_run1/run3.proxy.log, hb*.png; z_sheet.png, z_toggles.png, z_h7.png are enlarged sheets).

| Check | Result | Notes |
|---|---|---|
| Boot + mod via the Loader's start | **PASS** | as above; the legend (13 classes + "F8 ALL F5 HIT F9 HURT F1 CELLS") appears top-left at the stage start (hb_on0.png) |
| Hurtboxes (players and enemies) | **PASS** | green boxes on Simon and on the Axe Armor (hb6_on in z_toggles.png) |
| Guard box | **PASS (seen on an enemy)** | a yellow box inside the Axe Armor's green one (hb6_on, hb6_nohit). No shield test: Simon has none |
| Player attack (whip) | **PASS** | an orange horizontal box out in front during the swing (hb_x.png frames 4-5) |
| Enemy attack / shot | **PASS** | red box on the Axe Armor and a red square on its thrown axe (z_sheet.png) |
| Collision cells | **PASS (visual)** | solid floor and walls drawn blue, the row-38 samples drawn in different class colours. Not checked one by one against the legend (too small at this zoom) |
| F8 all on/off | **PASS** | off: no boxes, no legend, the floor shows its real brown tiles; on again: back (hb6_off / hb6_on) |
| F5 hitboxes | **PASS** | red/orange boxes gone, green/yellow kept (hb6_nohit); back on after the second F5 |
| F9 hurtboxes | **PARTIAL** | F9 hid the green boxes (hb6_nohurt). The next F9 (sent right after, followed by F1) did not bring them back in hb6_nocells. A slower retry (h7_f9a/b) is too small to judge |
| F1 collision | **FAIL? (needs the owner)** | F1 changed nothing visible in 3 presses (hb6_nocells, h7_f1a, h7_f1b): the cells stay blue. It may be the key (F1 sent by keybd_event) or the mod. Recheck with a real keyboard or another key option |
| Pad chord LS+RS (start = shown_pad) | **FAIL / INVALID** | LS+RS also zooms the camera (RS click = HoD zoom): hb6_padoff is zoomed in with the overlay still drawn, and hb6_padon is a dark sky view. So the chord did not hide the overlay, or it toggled twice. Conflicts with the game's RS zoom |
| Frame time off vs on | **PARTIAL** | The F2 FPS counter does not show in PrintWindow captures. Proxy measure: walking speed 88.6 px/s with the overlay on vs 90.9 px/s off (the other directions were blocked by the enemy). No visible slowdown, no budget lines |
# Game test results 2026-12-03 05:15-05:32 KST runner 26: K10-G5/G6 (collision_shapes v2) on the G2-fix proxy

Proxy: fef5edd dev build `work\behaviour_dev\out\k10_g2fix_proxy\dxgi.dll` md5 ba9165b4 (the one runner 24's G2 recheck passed on). The start logged "proxy next to the game ... game_r23\dxgi.dll md5 ba9165b448f549f1f544c7babf9cdb97" (our DLL; the label says tools/bin's only because the script sets enemyproxy.PROXY to it), and game_r23\dxgi.dll had that md5 after the run. Proxy log: `collshapes: on (self-check: 1596036 comparisons equal ...)`, `kinds: collision_shapes on (stage stage31_99: 2 shapes from k10test)`, no errors. Fresh game_r23 copy of game\, Simon (char 9), ViGEm pad. Level (runner26\k10g5\k10g5.py, from runner24\k10.py): floor5 0x12 solid [[0,5,16,16]] as two floating platforms on row 42 (cells x 20-27 and 62-69, exact top y 677) inside wall pens (x 18/29 and 60/71, rows 34-45); a zombi on the first, an axe_am on the second; spikes4 0x15 hazard [[0,4,16,16]] at x 38-40 row 45 (body top 724). Files: runner26\k10g5\ g5a.txt (4 ms memory rows plus a `W` line per enemy), g5a.proxy.log, run_g5a.log, g5a_*.png.

| Check | Result | Notes |
|---|---|---|
| K10-G5 penned patroller on a row-5 floor | **PASS** | The Axe Armor patrols the floor5 platform (992-1119) for 25 s: x 993-1101, turning at 993 (left edge 992) and at 1100/1101 (right edge 1119; it also turns mid-platform at 1024, its own AI). Its y stays at 653.0 in all 6211 samples. Its anchor is 24 px above the feet (on stock floors its y is always 16k+8, e.g. 1944/1736/792), so the feet are at exactly 677, the shape's top. It never fell through or sank. The zombie never woke (it stayed at x 400/401) but stood at y 676-678 (the top is 677) for the whole run without falling. |
| K10-G6 hazard from row 4 | **PASS within §7.3's ±4 px (the hurt starts below the body's top, not above it)** | Two running jumps onto spikes4. The player does not land on it and falls in. The last safe samples have feet at y 727.9 and 727.4. Hurt (HP 300 -> 270, knock-back) comes at 730.9 and 730.4 (x 635 / 624). So the hurt edge is about 728, which is the quantised half cell: 4 px BELOW the body's top (724). §7.4's "up to 4 px above" was not seen; §7.3 allows "up to 4 px more or less". The owner decides whether below counts. |
# Game test results 2026-12-03 05:08-05:17 KST runner 26: WASM enemy proof (zz-wasm-enemy, commit fcac5d3)

Built `work/test_mods/zz_wasm_enemy.hodmod` (5690 bytes) with tools/make_test_wasm_enemy_mod.py. Fresh kit work\r26_kit + copy game_r26k, the dev DLL (md5 cff84713) in the kit's tools\bin\hodproxy\dxgi.dll. The mod was added in the kit's Mod Loader (in-process, as mlstart.py) and turned on: both modules built in about 51 s. Test level: one custom enemy on base `mod:zz-wasm-enemy/DLL_ZzWsm` in an open room, exported as Play's copy (stage09_99, `needs_mods` = the WASM enemy mod) through the kit's editor server. Started via the Loader's `start_setup` (env `HOD_BEHAVIOUR=zz-wasm-enemy`, HOD_FEATURE_DATA = kit features), play_chapter `--start-env`, char 9. Two starts: bat at y 600 (run 1), then y 700 (run 2) to get it into reach.

| Check | Result | Notes |
|---|---|---|
| 4 modules + load | **PASS** | `modules: registered dll/shot/dllshotzzwasm.dll`, `modules: registered dll/enemy/dll_zzwsm.dll`; `zz-wasm-enemy: 2 enemies and shots declared`; `wasm-enemy: loaded, handlers registered=1`. No `turned off`, no `wasm trap` (0 in both runs), no crash |
| 4 think / enemy_move / held | **PASS** | `think decl_id=wbat kind=2 x=520 y=600 hp=10` (run 2: `y=700`), `enemy_move 40,0 -> 1`. Memory over 10 s: x swayed 520 -> 580 -> 520, y fixed at 600 (700), no chase |
| 4 enemy_shot / shot_think / shot_end | **PASS** | every 3 s `enemy_shot id=16466 -> 1 fired=1..4 refused=0`; `shot_think decl_id=wball kind=4 owner_kind=2 owned=1..3`; `shot_end after 4 s -> 1 ended=1..3`. The shots were not seen in frames, and the player took no damage |
| 4 kill -> `dying` | **INVALID (blocked)** | The bat could not be hurt. Its HP stayed 10 (or 1 after an HP write) through whip hits on the ground and in jumps that overlapped it in memory (bat y 700, jump peak 662), sub-weapons and spells. It was not visible in full-resolution crops (r26k_frames\k06.png). Game log, run 2: `NtCreateFile FAILED: path='DLC13:\data\enemy\DLL_FCbat\p_FCbat.opd'` and the same for `DLL_FCcommon\p_FCcommon.opd` (DLC13: links to Content\15). The FCbat art is in the B7ED140B... DLC (`is installed`), and its `dllshotSoulFCbat.dllp` probe goes to Content\11. Likely, not proven: the clone looks for the template's art on a DLC13 path that is empty here, so it has no sprite and so no hurt boxes. No `dying` line. Also `DLC14:\data\enemy\DLL_region` not found (the wball's RegionHuman art), which may be why the shots never show. Needs a look (Opus) at the clone's art drive |
| 4 game log | observed | 2 `[error] Unknown module magic: 7B0A2022` / `4D5A7800` lines right after the base modules registered (a JSON and an MZ file met by a module scan); no critical lines |
| cleanup | done | game_r26w, game_r26k (junctions removed first) and work\r26_kit deleted; work\test_mods\zz_wasm_enemy.hodmod and projects\zz_test_r26_wasm_enemy.json removed. Module builds stay in the shared cache work\r6_kit\work\enemy_modules\wrexxial\{DLL_ZzWsm,dllshotZzWasm} and the seat-13 host build in r6_kit's charhost cache |
# Game test results 2026-12-03 05:01-05:20 KST runner 26: Lua/WASM parity proof mods (wasm-parity, wasm-host, wasm-enemy)

Proxy: the par5 dev DLL (scratchpad out_par5\dxgi.dll), md5 cff8471337a5180af96d1424658d24b0, checked before the runs. Checks 1-3: each start logged "proxy next to the game ... md5 cff8471337a5180af96d1424658d24b0 (NOT tools/bin's)" (checks 1-2: fresh game_r26w, play_chapter `--proxy`). Check 4 and the second check-3 start ran from a fresh kit (work\r26_kit, git archive HEAD tools, copy game_r26k) with the DLL in the kit's tools\bin\hodproxy\dxgi.dll. Its start logged "md5 cff84713... (tools/bin's)", the kit's own copy, and the game's dxgi.dll was still cff84713 afterwards. ViGEm pad, no mnk. F9 was sent with plain keybd_event while the game window was in front. Scripts: runner26\r26w.py, r26k.py, r26h.py, memw/memk.py, padw/padk.py, f9.py. Logs: runner26\r26w_par_hodproxy.log, r26h_hodproxy.log, r26k_run1/run2_hodproxy.log, r26k_run2_game.log; frames in r26w_frames\, r26k_frames\.

| Check | Result | Notes |
|---|---|---|
| 1 boot, HOD_BEHAVIOUR=wasm-parity | **PASS** | chapter 1, char 9. `wasm-parity: loaded, handlers registered=1`, `behaviour: wasm-parity loaded (Lua no, 1 WebAssembly)`, `1 of 1 mods loaded`. No `turned off` line and no `wasm trap` / `hod.answer` / `hod.on` lines |
| 2 frame / spawn / draw_body | **PASS** | `frame handlers run`, `spawn kind=1`, `spawn kind=2`, `spawn kind=4` (also `spawn kind=3` x2), `draw_body frame=3` |
| 2 hit / death | **PASS** | two start zombies written to HP 1 and hit with one whip strike: `hit attacker_kind=4 target_kind=2 hp_lost=22 elements=192`, `death kind=2` (x2) |
| 2 hurt (player), damage unchanged | **PASS** | `hurt target_kind=1 source_kind=2 by=0 amount=8 answer=1`, `hit attacker_kind=2 target_kind=1 hp_lost=5`. Player HP 300 -> 295 (5 lost = the hit line). Enemies: `hurt target_kind=2 source_kind=4 by=1 amount=22 answer=1` |
| 2 attack / mp_gain / mastery | **PASS** | `attack player_kind=1 hit=1 answer=1`; `mp_gain amount=5 source=4 answer=1` came after MP was spent on B/Y (MP 100 -> 77), probably regen; no heart was picked up. Also `mastery kind=2 index=5 points=1 answer=1` |
| 2 input / key F9 | **PASS** | `input pressed=2`, `input pressed=32`; `key F9 held` (x3) while F9 was held 1.5 s |
| 2 debug view (collision_boxes / cells) | **PARTIAL** | frame 600 `collision_boxes n=0`, frame 601 `collision_boxes n=64 first kind=1 owner=1`, frame 1800 **`n=0`** (expected above 0). `cells around player n=81 w=9 h=9 mask_below=0 ceiling_push=num` at each. Likely cause, not proven: bh_colview.h keeps the capture only for kArmMs after the last read, and frame 1800 is 20 s after 601. A single read 20 s later arms the capture again and returns 0, which fits the frame 600 pattern. So the README/mod expectation may be wrong, not the engine |
| 3 host character, seat 13 (wasm-host) | **PASS** | First try with play_chapter `--proxy` only: "Seat 13 (host) is not in this game (that character's pack is not installed)" (the seat needs a character pack). Done again in the kit: built work\charhost\charhost-test13.hodmod (Simon host, seat 13), added and turned on in the kit's Mod Loader (host built), ran the Loader's start_setup, then swapped HOD_BEHAVIOUR to `wasm-host` with the proof folder in the feature data (HOD_REDIRECTS kept), chapter 1, `--character 12` (Seat 13). Lines: `spawn character=whost local=1 grounded=1 walk_x100=100`; `native_off weapon_y 1 -> 1 motion_map clear -> 1 mute_native_voice 0 -> 1` at 15.041, then `native_off weapon_y 0 -> 1` at 17.024 (2.0 s); `state_enter`/`state_exit` 1, 3, 5, 15, 17; `land` x2; `set velocity.x 120 -> 1 read back=120` x3. No `turned off`/trap lines. Placeholder portrait on the HUD (r26k_frames\h01.png) |
# Game test results 2026-12-03 04:56-05:00 KST runner 26: multi-boss MB-CH (boss chest at px 2160)

Same proxy (md5 9972d840, "NOT tools/bin's" logged; still 9972D840... in the copy at the end). Fresh game_em23, runner 25's runner25\mb_MB5_level.json (no flags; puppet 1150, zombi 1420, ya_skl 1480; boss_room 3; treasureBox style 4 at x 2160, y 735), exported as Play's copy (stage31_99) through an in-process editor server, boss-rules on with an empty feature folder (as mb3.py MB5). Simon, ViGEm pad. Script runner26\mbch2_setup.py + r238_mem.py (goto/fight/gim). Frames and reads in runner26\mb_chest2\.

| Check | Result | Notes |
|---|---|---|
| MB-CH 1 boss kill | **PASS** | walked to x 1005 and waited for the intro: flags 0x102e -> 0x104e. Puppet Master (h 0x2) HP 1800 -> wrote 1, one whip hit: HP -18.65, +466 = 1. Stage flags 0x104e -> 0x10ce within about 10 s (zombi and ya_skl still alive) |
| MB-CH 2 chest at px 2160 | **PASS** | walked to x 2078 after the clear: a treasure chest stands on the floor about 80 px to the right of Simon, at x 2160 (mb_chest2\03_at2160.png, crop 04_chest_zoom.png). No frame of px 2160 was taken before the kill, so this run does not show the chest missing before the clear |
| MB-CH 3 chest entity | observed | gimmick manager [0x8291D8FC] = 0x40b77f80; +168 = handle 0x1 -> object 0x40b80530 (vt 0x821e7700), the same before the kill, after it, after 0x10ce and at the chest. Its +88/+92 read 5.86/5.86, so they are not its position; the first 0x80 bytes did not change either (gim_*.json). Handle 0x1 is probably not the chest, or the chest's position is kept somewhere else |
# Game test results 2026-12-03 04:47-05:00 KST runner 26: Enemy Maker 238 (custom enemy in package 21)

Proxy: the HEAD 63434fc build, md5 9972d840 (runner26\build_head\work\behaviour_dev\out\proxy_aot\dxgi.dll). Each start logged "proxy next to the game ... md5 9972d84003c7969824747fa13475e132 (NOT tools/bin's)". Fresh game_em23 (copied from game\), Simon (char 9), ViGEm pad, no mnk. Level zz_test_r26_238: one custom enemy `rz` = a DLL_FCzombi (R. Zombie) variant, HP 77, drop 851969 at 1000/1000, bestiary on, at px 900; players at px 640. Install: in-process Mod Loader (`ml.DATA` = runner26\ml238_data, config = the copy), `server.export_chapter` -> `ml.track` -> `ml.install(id, 12, package=21)`. Start: play_chapter `--stage stage21_00 --proxy`. Scripts runner26\r238_setup.py, r238_mem.py, padr.py; files runner26\r238_*.

| Check | Result | Notes |
|---|---|---|
| 238 install in package 21 | **PASS** | `INSTALL RESULT {"package": 21, "chapter": 12, "warnings": []}`, folder HoDMod_21, stage21_00. The pack lists packages [20, 19, 18, 17, 10, 9, 21, ...] for it, and the loader honours package=21. Files EnemyParam21.dat, dictionary\enemy_256.dds (index 56+20*10+0 = 256), dll\enemy\DLL_fcZOMbi.dll + the FCzombi/FCcommon art |
| 238 spawns, own HP | **PASS** | handle 0x1 at (900, 735), HP (+152) = 77.0 = the recipe's |
| 238 fights | **PASS** | it walks at the player and bites (player 300 -> 298 -> 296 -> 294) |
| 238 kill + drop | **PASS** | HP write 1, then real whip hits: HP -19.9, +466 = 1. It dropped a "Potion" (label in the frames), picked up: player 294 -> 300 (r238_f08_after.png) |
| 238 kill count | **PASS (none, as designed)** | kills[] (0x829345A0+14080) and the 64 bytes after it identical before and after the kill (r238_kills_before/after.json): no count and no write past index 255 |
| 238 Monster Compendium | **PASS (partial evidence)** | Exit Game -> title -> Single Player -> Main Menu -> Monster Compendium: the list opens. Up from the top wraps to the last entry, "???" (r238_f22_comp.png, r238_f23_last.png). A on it opens no page (never-defeated entries don't). No crash, and the game kept running. The frames can't show that this last "???" is index 256 rather than the last official entry: the save has almost no kills, so most entries are "???". The pause menu has no Compendium (Resume, Help & Options, Achievements, Leaderboards, Download Content, Exit Game). Back opens chat messages |
| 238 game log | **PASS** | harmonyrecomp log: 0 [error]/[critical] lines. The custom-enemy lines are the normal ones: DLL_fcZOMbi.dllp is not found on Content\15 (the usual optional patch), dll_fczombi.dll is registered (713 functions), DLC13's p_FCzombi_idx.dds is missing (same as the stock run). Logs r238_game_harmonyrecomp_001.log, r238_hodproxy.log |
| 238 regression: same level in package 20 | **PASS** | reinstalled with package=20 (stage20_00): HP 77, killed with HP 1 + whip: kills[246] 0 -> 1 (= 56+19*10+0). r238_pkg20_kills_*.json |
| cleanup | done | package 20 uninstalled through the loader (`uninstall_package(20)` True, no mod packages left). Package 21's copy was thrown away with the fresh copy. game_em23 deleted after task B, projects\zz_test_r26_238.json removed |

# Game test results 2026-12-03 04:25-04:50 KST runner 26: Enemy Maker 233/234/236 rerun on the HEAD proxy, 237, 163

Proxy built from HEAD 63434fc (git archive + work\behaviour_dev\build_proxy_aot.cmd), md5 9972d840, runner26\build_head\work\behaviour_dev\out\proxy_aot\dxgi.dll; placed with play_chapter `--proxy`: every run logs "proxy next to the game ... md5 9972d840... (NOT tools/bin's)", and game_em23\dxgi.dll is still 9972d840 after the runs (tools\bin is BF240EF3). The proxy log's `features: on (collision-guard ...)` line is the same as tools\bin's because the behaviour/hub features need the Mod Loader's start variables; it does not show which build ran. Fresh game_em23, Simon (char 9), ViGEm pad, no mnk. Harness runner26\em_boss.py (runner 22/23's, plus `--proxy`, WALKFIRST, DIEAT retry, NOHPWRITE, c163). Files runner26\<variant>_*. First tries kept in try1_boss1\ and try1_boss2\ (the walk was too early, or the whip hit copy A).

| Check | Result | Notes |
|---|---|---|
| 233 boss alone: intro pan | **PASS** | frames 5.2-8.3 s: the camera pans to the `Target` tag on it (boss1_sheet_intro.jpg) |
| 233 boss slot, HP | **PASS** | [mgr+652] = 0x2 (its handle) from 1.52 s; HP 200; +61 = 1 |
| 233 boss music on entry | **PASS** | +62 0->1 at 12.22 s once it reached the player's room; banks BGM_1_1 -> BGM_1_B1 (try 1: +62 at 16.79 s, audio peak 0.38-0.42 at 17.1 s) |
| 233 kill sets flags | **PASS** | HP 1 + whip: +466/+467 = 1 and +63/+64/+65 = 1 at 12.26 s; stage flags 0x104e -> 0x10ce |
| 233 boss chest -> stage clear | **PASS** | walked to x 1494, "Open chest", RT: 0x10ce -> 0x11ce -> 0x98e at 23.6 s, "Success" (boss1_sheet_kill.jpg); slot 0 and enemies gone at 30.9 s |
| 233 HUD boss bar | none | no boss HP bar in any frame (as runner 23) |
| 234 two bosses, kill copy B alone | **PASS** | slot 0x2 = copy A (handle 0x2). Walked next to B (x 1446) first: B down at 18.48 s (+466/+467 = 1, +63-65 = 1) while A lived (HP 29). Stage flags stay 0x104e (no 0x80), slot stays 0x2, RT on the chest did nothing, to 70 s |
| 236 bank once with 3 copies | **PASS** | 3 copies placed: VX_ENEMY_O_EMbos.xsb/.xwb listed once at every dump (2-36 s) |
| 236 second stage start loads it again | **PASS** | player HP 0 at 36 s (0x20e), back to the menu: the bank leaves the list at 48 s; Start the Game again at 78.5 s: listed again from 80.1 s, once |
| 236 sounds (`sound "toneA"`, `sound 193`, hurt, death, shot) | **PARTIAL** | the audio meter shows 0.4 s bursts (0.38-0.54, music about 0.18) at 10.7, 13.9 and 16.8 s, when the three copies noticed the player: the length of the 0.4 s toneA. Loud peaks (0.3-0.65) during the whip hits at 18.3-23.0 s (hurt toneB, death 70). The meter gives one peak value with no pitch, so it can't say which sound played. No proxy log line for sounds. OWED: a loopback recording to tell the tones apart |
| 236 JP voice twin `VXJ_` | OWED | not run (needs the game's voice language set to Japanese) |
| 237 attack box | **PARTIAL** | normal variant (box 1 = attack box, touch off), standing and whipping it for 20 s without an HP write: the bite hurts (player 300 -> 245 in 5 bites of 11) and the body takes whip hits (200 -> -9 in 11 hits of 19, one per 0.4 s swing, no double hits). A hit on box 1 alone was not tested: box 1 overlaps the body, and the extra descriptor (+17432/+17436) read 0 the whole run (wrong offset or not there). OWED: an enemy whose box 1 is well apart from its body |
| 163 walls off beside their own AI (mode 1), on the floor | **observed (differs from the code reading)** | `walls off` in mode "extend" for grasha, nirus, cyupa, evil, fm68 (one level, player in the middle). Glasya (state 1), Malachi and the Merman (state 0) fall through the floor at stage start (6.4 s) and keep falling: y 736 -> 18,880 by 44 s. The Cave Troll jumps (state 2, x 768 -> 819), goes to state 3 and falls through the same way. Only the Fleaman stays: it hops in place at x 672 (state 2, +0xF3D0 cycles 0/1/2), y 672-735. None stays stuck on the floor in a landing wait as the item says; they fall out of the level instead. The Enemy Maker's warning is right that it breaks. Sub-state +0xF3D0 = 2 for Glasya was never seen (it stayed 0). Files c163_*, c163_sheet.jpg |
| 238 custom enemy in package 21+ | NOT RUN | time; needs the Mod Loader install (pack, install(package=21)), a start through the loader with the dev proxy, the kill and the Monster Compendium menus |
# Game test results 2026-12-03 runner 25: MB-8c (secret boss slot stays empty)

Proxy built from HEAD adc17aa (contains a6d15db), md5 7c3d4131, runner25\mb_proxy_a6d15db; log `boss_rules on (0 tag rows, 1 need rows)`, "NOT tools/bin's". MB-8b level (A at px 2300, player px 640). Files runner25\mb_MB8c_*, mb3.py.

| Check | Result | Notes |
|---|---|---|
| log "no tag rows: the boss slot stays empty (secret bosses)" + `intro with 0 Target tags` | **PASS** | present |
| +652 = 0 all run | **PASS** | 0x0 in all 14,442 samples (0-67 s) |
| no face close-up after the intro | **FAIL** | face close-up still plays at 7.1-13.6 s (MB-8b 6.9-13.9) although +652 stayed 0: not driven by the boss slot; looks like the Puppet Master's own stage-start entrance |
| walk into A's room: fight | PASS | entered room 3 at 36.3 s, A hit the player from 43.9 s; no close-up on entering |
| boss music on room entry | not heard | audio meter file empty; bank table 0x8291C420 at 36.31 s: 0xefff rows freed and reloaded with a different stream (0x2de800 -> 0x13d800), reads as a track change |
| boss HP bar | not shown | HUD only |
| kill A | **PASS** | A down at 59.53 s after 6 swings, flags 0x104e->0x10ce at 59.54, `every required enemy is beaten (1)` |

# Game test results 2026-12-03 runner 25: H2 hit_filter nosub rerun x3

proxy_8b452a9 (md5 1052d479, verified after every run), nosub 4-on-3 (hodmod 36043b17, wasm 1ed87d36), AOT, Simon, penned zombie, B x3 / 5 s / X x5. Files runner25\h2r2_*, drv15.py (zombie x logged).

| Run | Result | Notes |
|---|---|---|
| H2 rerun, mod run 1 | **PASS** | sub-weapon HURTs 0 (MP 100->62: thrown and blocked), whip HURT 22.8 el 192 x2; dx before X +40.0 |
| H2 rerun, mod run 2 | **PASS** | same: 0 sub-weapon, 2 whip, dx +40.0 |
| H2 control (no mod) | observed | 3 sub-weapon HURTs (10, el 2048), 2 whip HURTs. The earlier H2r (0 whip hits with the mod) did not reproduce; 5 X gave only 2 whip hits in every run (zombie HP resets to 5000 after a few seconds) |

# Game test results 2026-12-03 runner 25: MB-8b and boss chest

Proxy aab2036 df0619e9 (boss_rules on, "NOT tools/bin's"). Files runner25\mb_MB8b_*, mb_chest\, mb_MBCH_*, mb2.py.

| Check | Result | Notes |
|---|---|---|
| MB-8b Puppet Master alone in room 3 (A px 2300, player room 1 px 640), must-be-beaten only | **FAIL** | the face close-up still plays at 6.9-13.9 s with the player 1660 px away; none when walking into A's room (36-54 s). Slot +652: 0x2 at load, 0x0 at 4.4 s, 0x2 at 5.95 s. The face looks like the Puppet Master's own stage-start entrance wherever placed, not a room wake-up. No Target tag; camera stays on the player |
| boss chest after the clear (MB-2 style) | **FAIL** | clear 0x104e->0x10ce at 40.10 s; A's +467 = 1 at 44.6 s; crop at 56.6 s: no chest at px 1080 (editor x 2160). Gimmick manager [0x8291D8FC]+168 = 0x1 from load to end, unchanged by the clear (not an address; probably an object handle, not resolved); also no chest in MB-5 (no flags) or MB-8b, so not a boss-rules issue |

# Game test results 2026-12-03 runner 25: census XM/BXM, par3 boot check, MB-5/MB-6

Files runner25\census_xm*, census_bxm*, par3boot.*, par3wasm.*, mb_MB5_*, mb_MB6_*.

| Test | Result | Notes |
|---|---|---|
| census XM (census proxy cfda7cde + nosub 4-on-3, X x3) | observed | whip 821E9B78: 10 tuples hit 1, 1 at hit 0 (`80000008 mode 15`, also hit 0 in the X-only control); HURT 22.8 el 192; zombie 5000->4977 |
| census BXM (B x3, X x3) | observed | whip 12 at hit 1, 1 at hit 0 (same tuple); 23 of 26 sub-weapon (821EE1E0) tuples hit 0; whip HURT 22.8 landed, no sub-weapon hit. The H2r whip FAIL did NOT reproduce on the census build (H2r ran proxy_8b452a9 1052d479; cause open: build or hit timing) |
| par3 boot (proxy f821883e, shipped mods collision-shapes/hitbox-overlay/music-zones) | **PASS** | self-check ok, 3 of 3 mods loaded, behaviour 40 hooks, all 37 hooked functions Wrexxial v0.6.0's, no behaviour errors, game responding after ~20 s |
| par3 WASM mods (r22auto, r25nosub, AOT) | **PASS** | `AOT: compiled tier` for both, `pure pool hitfilter on the compiled tier (16 instances)`, no fallback; whip HURT landed. Shipped WASM examples flagged incompatible by the loader scan in my harness (harness gap). OWED: WASM debug view, WASM host character set/grounded/native_off, WASM enemy think + enemy_shot, WASM spawn/hit/death handler |
| MB-5 no flags | **PASS** | boss_rules off; one stock intro; clear on A's death (0x104e->0x10ce) |
| MB-6 Hard, flags on Normal only | **PASS** | `boss_rules on (3 tag rows, 2 need rows)`, no Target intro/'clear waits'; stock clear on A's death |
| MB-4 DLC stand-in | OWED | no DLC boss placement ready |
| boss chest | not seen | zoomed out, floor at the frame edge; no chest at the test spot (px 1080) even 16 s after clear |

# Game test results 2026-12-03 runner 25: multi-boss MB-0..MB-8 (not 4-6) and FT5 rerun

Proxy built from HEAD aab2036 (8f1ae84 is an ancestor), md5 DF0619E9, runner25\mb_proxy_aab2036\dxgi.dll, placed with play_chapter --proxy + copy-back; every level run logs `boss_rules on (...)`. Fresh game_em23, Simon, ViGEm pad. Test level: A Puppet Master (px 1150), B Zombie (1420), C Skeleton (1480), room 3; kills = HP 1 + a real whip hit (HP writes alone don't kill). Frames: runner25\mb_<check>_frames\.

| Check | Result | Notes |
|---|---|---|
| MB-0 stock chapter 11 | **PASS** | boss_rules off; one boss marker, slot +652 = 0x7b, one Target tag |
| MB-1 intro | **PASS** | `intro with 3 Target tags`; slot 2->3->4->2 at 14.8/18.7/22.5 s; music restart per pan not measured (no audio capture) |
| MB-2 A first | **PASS** | A down 29.0 s: no clear ("clear waits, 2 of 2"); B down 37.35 s: 0x104e->0x10ce, "every required enemy is beaten (2)"; C alive |
| MB-3 B first | **PASS** | B first: no clear; clear on A's death (0.9 s and 8 s gaps) |
| MB-7 retry | **PASS** | A beaten, player dies (0x20e), Start the Game again, intro again, same result; caveat: handles reused (0x2-0x4), a stale handle wasn't truly tested |
| MB-8 secret boss | **PASS** | `0 tag rows, 1 need rows`, `intro with 0 Target tags`, slot 2->0 (no-boss intro) ->2, no Target in frames; clear on A's death; music not checked |
| FT5 rerun | **PASS** | 3 tag rows/3 need rows; Oxo down 28.5 s (clear waits 3 of 3), Chimyriad 40.2 s no clear; Decapiclops hit after writing base y +17644 = player y-30, x +17640 = player x+50: one whip killed it, clear 0x10ce at 46.50 |
| MB-4, MB-5, MB-6 | OWED | not run (budget) |
| chest | unconfirmed | no chest seen in any strip (zoomed out; test chest at x 2160 maybe off-screen) |

# Game test results 2026-12-03 runner 25: hit census X-only / B-only (for pure kinds 3)

Census proxy proxy_hitcensus_8b452a9 (md5 cfda7cde; `hitcensus: on` in both logs), no hit_filter mod, Simon, penned zombie (5000 HP). Files runner25\census_x_only.*, census_b_only.*.

| Run | Result | Notes |
|---|---|---|
| X-only (X x3) | **PASS** (diagnosis) | 821E9B78 +8 0x20 flags 800200C1: 13 tuples; 821EE1E0: 0 tuples; HURT 22.8 el 192 once, zombie 5000 -> 4977 |
| B-only (B x3) | **PASS** (diagnosis) | 821EE1E0 +8 0x08 flags 80000802: 25 tuples; 821E9B78: 0 tuples; HURT 10 el 2048 once, zombie 5000 -> 4990 |

Classes are disjoint (confirms runner 24's swap), so the H2 whip loss with nosub (4 on 3) is not the whip using class 4 in the first-appearance logs; cause still open (hit_filter answer for a class-4 tuple may also cover the whip's hit via another path).

# Game test results 2026-12-03 runner 25: FT5 proxy note

FT5 run 2 (boss rules on, Oxocutioner first, no clear after kills 1-2) did NOT run on tools\bin BF240EF3: it used the HEAD 65a0173 build copied back after the fast start (md5 C7840C4B; log `boss_rules on (3 tag rows, 3 need rows)`). That build predates 8f1ae84 (secret bosses; not an ancestor of 65a0173), so FT5 is **re-queued with the MB batch** on a proxy >= 8f1ae84, plus the Decapiclops kill (base y +17644 / x +17640 written to player height). FT5 run 1 (rules off, BF240EF3) was the control only.

# Game test results 2026-12-03 runner 25: proxy audit of tonight's PASSes (coordinator 13's check)

Cause: play_chapter's fast start (enemyproxy.prepare_fastplay) puts tools\bin's proxy (md5 BF240EF3, features: collision-guard only) beside the game in scripts that launch through the editor/em_boss path. Checked every proxy log of runners 22-25 (`features: on (...)` line): the behaviour-based runs (r22run.py/emgo/go.sh/k10: EM2/EM7/EM9-EM14, K10 G2 + ledges, H2/H2c/H1/C1/B1, 7a/7b census, D7, YK) log `behaviour: N hooks` or `hitcensus: on` = the intended dev proxy: VALID. game_r23's dxgi.dll after the runs is the runner's own build (1052d479).

| Test | Result | Notes |
|---|---|---|
| 233 own boss chest->clear, 234 two bosses, 236 bank with 3 copies, and the boss1/boss2/boss3/normal runs of runners 22-24 | **INVALID (proxy)** | em_boss.py runs: proxy logs show only `collision-guard: 3 hooks` = tools\bin BF240EF3, not the dev proxy_aot/6104b54 the notes name. Rerun with the dev proxy copied back after the fast start (em_fuma2.py's `_prep_mine` pattern); OWED with 237/163 |
| Fuma trio FT1.1/FT2/FT3/FT6 (runner 25 round 2) and round 1 | note | ran on tools\bin proxy; clone engine fixes are in the clone modules, FT5 run 2 and GC1 used the HEAD build |

# Game test results 2026-12-03 runner 25 (cont. 2): Fuma trio round 2 (ecc7e51, 74d66a9), GC1

Fresh game_em23, Simon char 9, ViGEm pad, no mnk. **WARNING: play_chapter's fast start overwrites the game copy's dxgi.dll with tools\bin's proxy (md5 BF240EF3, no boss rules)**; so FT1.1/FT2/FT3/FT6 and all earlier runner scripts that fast-start ran on that proxy, not on the one they copied in. em_fuma2.py copies the HEAD build (65a0173, runner25\fuma2_proxy_65a0173, md5 C7840C4B) back after the fast start; FT5 run 2 and GC1 used it. Files: runner25\fuma2_*, gc1_*.

| Test | Result | Notes |
|---|---|---|
| FT1.1 trio, no freeze | **PASS** | all three in state 1 within 0.5 s (9.55-10.04 s); stage time 1.0 s per wall s, longest flat span 0.04 s |
| FT1.2 slots | **PASS** | partner's D +17708 / +17760 / +17788 |
| FT2 Oxocutioner alone | **PASS** | 2->4->6 at 9.5/12.5/15.5 s, slots 0, active from 21 s, hops, 30 s no freeze |
| FT3 Chimyriad / Decapiclops alone | **PASS** | slots 0, glide / fly, 30 s no freeze (longest flat 0.038 s) |
| FT6 no clear, +652 stays 0 | **PASS** (partial) | flags 0x104e after Oxocutioner and Chimyriad died from real hits |
| FT6 third kill | **INVALID** | 17 whip swings on Decapiclops: HP stays 1, never dies (hurtbox not hit in its flying state? not proven) |
| FT5 boss rules on | **PASS** | proxy log "boss_rules on (3 tag rows, 3 need rows)", "intro with 3 Target tags"; +0xEC = 1 on all three |
| FT5 Oxocutioner first: no clear | **PASS** | "holder is beaten; the clear waits (3 of 3 required recorded)"; flags 0x104e; no clear after kill 2 either |
| FT5 clear + chest after kill 3 | **INVALID** | Decapiclops could not be killed |
| FT5 control, tools\bin proxy (rules off) | info | killing Oxocutioner first cleared at once (0x104e -> 0x10ce): the bug the rules fix |
| GC1 gravity 0.5 | **PASS** | all 8 stand-ins +232 = 0.5 once the stage starts |
| GC1 pace / no crash | **PASS** | ~1.0 stage s per wall s over 37 s, no error lines, no 'old engine' warning |
| GC1 floaty jumps | **INVALID** | no ghoul left the floor (y 735); two walked, six never moved |

# Game test results 2026-12-03 runner 25 (cont.): pure kinds 3 H2 rerun, H1, C1

Proxy `proxy_8b452a9` (md5 1052d479; cd58e4e is comments only, the fix is in the mod), Simon (char 9), penned zombie, ViGEm pad. Files: side-session-notes `local_a372b2e4-...\runner25\` (h2r_*, h1_*, c1_*; c1.py/c1go.sh launcher). First two H2 runs started as Soma (default changed): moved to invalid_soma\, rerun with char 9.

| Test | Result | Notes |
|---|---|---|
| H2 rerun: B sub-weapon blocked | **PASS** | r25nosub (rebuilt wasm md5 1ed87d36, AOT): no hit, zombie 5000. Control lands 1 sub-weapon hit (10, el 2048, 4990) |
| H2 rerun: X whip still hits | **FAIL** | with the mod the zombie stays 5000 through 3 X, no HURT lines; control lands 2 whip hits (22.8, el 192). Likely the whip also passes the class 4 (+8 0x08, vt 821EE1E0) check, so 4-on-3 removes both; the census logs each tuple only once so it could not show this (needs per-phase counts or X before B). Not proven |
| H1 noshot: whip + contact still hurt | **PASS** | whip 22.8 el 192; contact 8 twice (300->295->290) like control |
| H1 noshot: enemy shot does no damage | **INVALID** | no enemy shot reached the player even in controls (axe armor, bone pillar, skeleton archer tried) |
| C1 proxy log | **PASS** | hodkinds 3, one warning (toolow: column 0 more than 4 rows), none for step; 1 of 2 shapes built |
| C1 step == step-mask | **PASS** | walls at x 444.8-445.5 (step) / 540.6-540.9 (step-mask); landing y 2346 on both |
| C1 toolow | **PASS** | acts as full 16 px block (wall x 668.6-669.3, stand y 2336, fall off ~711), no crash |

# Game test results 2026-12-03 runner 25 (from ~02:36 KST): Fuma trio FT1-FT3, FT6 (FT5 skipped by r16)

Proxy `proxy_6104b54`, fresh `game_em23`, ViGEm pad, no mnk, penned/HP-write; 0 proxy error lines. Files: side-session-notes `local_a372b2e4-...\runner25\` (em_fuma.py, fuma_*).

| Test | Result | Notes |
|---|---|---|
| FT1.1 setup under 3 s | **FAIL** | sub-states right (0->1, 2->4->6, state 1) but each partner search freezes the whole game ~4.4 s (stage time flat across six freezes); last clone in state 1 ~30 s after start. Suspect fuma_link blocking the game thread (hodai_engine.cpp), not diagnosed in code. Sent to the Fuma session |
| FT1.2 partner slots | **PASS** (note) | slots point INTO the partner's D (Oxo D+17708, Chimyriad D+17760, Decapiclops D+17788), not at D |
| FT1.3 active with player | **PASS** | Oxo 1->4->2 hops, Chimyriad glides, Decapiclops flies; soul/eye shots not seen (frames too small) |
| FT1.4/1.5 heads, pillars | **INVALID** | HP writes (S+152, D+488) do not kill these clones; they die only from a real hit. Head fields read 0x00010000 at state 1 (offsets doubtful) |
| FT2/FT3 alone | **FAIL** (level) | zz_test_fuma_alone.json holds all three clones so they link; need one-clone levels. Oxo/Chimyriad 30 s no crash; Decapiclops ~7 s seen |
| FT6 mini-boss | partial **PASS** | [0x8291D8F4]+652 = 0 and +0xEC = 0 in every row; kill-clears-nothing untested (kills invalid) |
| FT5 | SKIPPED | r16 sends a new one after boss_rules lands |

# Game test results 2026-12-03 runner 24 (from ~01:50 KST): EM7 recheck, EM9-EM13, YK1-YK2, K10 ledge

User's OK 2026-12-03 ~00:30 KST ("until I tell you to stop"). Wrexxial v0.6.0, fresh copies of recomps\wrexxial\game (game_r23, game_r24). ViGEm pad, no mnk flag. Proxies: EM7 `work\behaviour_dev\out\proxy_em7_60e9c8e` md5 c7033266; HEAD c98397f build (git archive, build_proxy_aot.cmd) md5 b4bb6cc5 (notes folder runner24\proxy_c98397f). Logs, traces, scripts: side-session-notes `local_a372b2e4-...\runner24\`.

| Test | Result | Notes |
|---|---|---|
| boot 60e9c8e / c98397f | **PASS** | bh_boot 15/15 for both |
| EM7 kick scale 1.5 (60e9c8e) | **PASS** | Simon, Soma, Jonathan straight + diagonal: vy 675 every frame of state 22 until the landing (Soma: one 480 frame at the landing frame); no modifier 450; after the withdraw 450 again. Scale 4: vy 1800, floor reached with one frame 16.7 px below it, then snapped to the floor, no fall-through. Scale 0.5: 225, nothing written. r13 told |
| EM9 can_kick boot | **PASS** | log "can_kick: ctrl vtable word ... (stock ..., answers 0) -> thunk" for Yoko and Charlotte, "answers 1" for Soma |
| EM10 can_kick add 1 | **PASS** | Yoko and plain Charlotte enter state 22 (straight and diagonal) after a double jump; controls without the modifier never do. Animation not captured |
| EM12 can_kick scale 0 | **PASS** | Soma never enters state 22 (control: 40 frames); double jump unchanged (states 12/13) |
| EM13 air_backdash add 1 (525cd3f proxy md5 626ef330) | **PASS** | after the fix (mode >= 2): Simon push -31 px falling (log 'air backdash ... vx -270 ax 810'), rising press pushes too, second press before landing nothing, landing mid-push no drift, press in the dive kick nothing, Richter same; Richter state 39 and Shanoa/Magnes not tested; vx/ax not read directly. Earlier FAIL on c98397f (mode == 2 only, runner24\em13_cap.txt) |
| (EM13 first try c98397f) | FAIL | | no push in any press (Simon, Richter). Air mode c+308 is 2 only while rising, 3 while falling; features.h `mode == 2` rejects the fall. input+4 shows 0x200 on the press frame. Fix: mode >= 2. runner24\em13_cap.txt. Sent to coordinator 12 |
| EM11, EM14, EM15 | OWED | EM11 needs a 2nd local player; EM14 needs the EM13 fix; EM15 two machines |
| YK1 yoko-dive-kick | **PASS** | Mod Loader (kit work\r24_kit, HEAD tools, HoD proxy c98397f), Loader session applied 3 writes ("dllyoko.dll loaded 1 time"), game boots with Yoko |
| YK2 / YK3 | **PASS** (state level) | state 22 on the straight and diagonal kick; straight kick bounced (vy -300). Lunge frames NOT seen: my screenshot crops were too wide. OWED: close-up capture, double jump back after the bounce |
| YK4-YK6 | OWED | landing visual, hurt box, remote player |
| K10 4-row solid ledge (ledge4 0x16 solid [[0,0,16,4]], x 6-8 row 45) | **PASS** | walking left into it stops at x 147.1 (slab right edge 144, the same 3-4 px stand-off as the other shapes): the wall probe sees the thin solid |
| K10 G2 recheck (fef5edd, k10_g2fix_proxy md5 ba9165b4) | **PASS** | floor4 stands 724.0, floor5 725.0, walk end to end and off, walls 317.8 / 443.4, solid thin ledge solid4 [[0,2,16,6]] blocks (stops 147.2), ledge2 674.0 |
| K10 G5, G6 | OWED | |
| pure kinds 3 B1 (8b452a9, md5 1052d479) | **PASS** | boot 14 samples responding |
| pure kinds 3 H2 hit_filter nosub | **FAIL** | sub-weapon hit (amount 10) still lands, same as control, AOT on, hook installed (33 hooks); Opus code review: no missing bake step, cause unknown, needs a census run (hit 0 or 1 for the shot-vs-enemy tuples). runner24\h2_nosub.* |
| pure kinds 3 H2c census (proxy_hitcensus_8b452a9 md5 cfda7cde) | **PASS (diagnosis)** | nosub (6 on 3 -> 0) removes the WHIP: whip hit objects are source vt 821E9B78 +8 0x20 flags 800200C1 (`hit 0` with the mod, HURT 22.8 gone); the thrown sub-weapon is vt 821EE1E0 +8 0x08 flags 80000802 and stays `hit 1`. Class names swapped in the writer's mapping. runner24\h2c_* |
| EM14 air_backdash + backdash scale 1.5 | **PASS** | push vx -405 / ax 1215 (1.5x), travel 48.8 vs 32.4 px, body+336/+344 read each frame: smooth decay, no second push. runner24\em14_simon.txt |
| H1, C1, 7d | OWED | |

# Game test results 2026-12-03 00:59-02:35 KST: HEAD proxies, own-enemy boss leftovers, census, stat_curve, equip moves, K10, runner 23

User's OK 2026-12-03 ~00:30 KST ("until I tell you to stop"). Wrexxial v0.6.0, fresh copies of recomps\wrexxial\game (game_bhboot, game_r23, game_em23). Proxies built from HEAD via git archive: plain `work\behaviour_dev\out\proxy_6104b54\dxgi.dll` md5 f85f225e (6104b54: c84667a + 70a03f0 + dce38b8 + fa01275 + cdb21ca) unless named; census `out\proxy_hitcensus_6104b54` md5 e0520479 (dev only). ViGEm pad, no mnk flag, penned enemies / HP writes. Logs, scripts, FAIL notes: side-session-notes `local_a372b2e4-...\runner23\`.

| Test | Result | Notes |
|---|---|---|
| boot 6104b54 plain / census | **PASS** | bh_boot 15/15; 31 hooked functions Wrexxial v0.6.0's (title update 2); census adds "hitcensus: on", 32 functions |
| 233 own boss: chest -> clear | **PASS** | memory-guided walk onto the chest (x 1500), first RT: stage flags 0x10ce -> 0x11ce -> 0x98e, "Success", Results. HUD boss bar: none (base HoD has no boss gauge art in data/menu) |
| 234 two bosses, kill the second alone | **PASS** | copy B (HP 1 + whip): its +466/+467 = 1, but slot stays copy A, stage flags unchanged (no 0x80), no chest |
| 236 bank with 3 copies | **PASS** (part) | VX_ENEMY_O_EMbos listed once at 2/5/10/20/30 s. OWED: sounds by ear (no loopback recorder), JP twin, second start |
| 237, 163 | OWED | not run |
| 7a/7b hit-flags census | **PASS** | Simon 149 / Alucard 164 distinct tuples, no crash; shield guard not confirmed (census_7b_runner23.md; sent to the writer) |
| stat_curve (pure `half` on STR) | **PASS** | "STR total of player 0: game 5.00, with modifiers 2.50"; Soma's hit on a penned zombi 9.9 -> 8.8. Status screen not reached in a stage |
| EM2 air_jumps add 1 | **FAIL -> fixed, PASS** | Simon PASS; Soma no extra jump (.dllp TU2 fingerprints, FAIL_EM2_soma.md); fix fde7c57: proxy_em2_fde7c57 md5 ca618b9a: Soma + Jonathan 2 air jumps, 1 after withdraw, "base template soma (TU2 code)" |
| EM3 scale 0 / EM4 withdraw mid-air | **PASS** | Simon: no air jump, back after withdraw; withdrawn in the air keeps that air's jump, native count from the next landing. Ledge/water not tried |
| EM5 | SKIP | needs the Charlotte triple-jump loader mod |
| EM6 backdash scale 1.5 | **PASS** | Simon, Soma, Charlotte, Shanoa: 47.2 -> 70.9 px, walk unchanged |
| EM7 kick scale 1.5 | **FAIL** | vy 675 on the enter frame, then 480 (the body physics' max fall speed clamp, sub_835B5B20); vx scales (FAIL_EM7_kick.md; fix with r13) |
| K10-G1 | **PASS** | collshapes self-check line, "hodkinds 1, hodkinds 2"; v1-only kinds 1 start unchanged |
| K10-G2 | **FAIL** | walls OK; standing on rows-4 floor at y 720 (exact 724), rows-5 floor at 729.3 (exact 725) (FAIL_K10_G2.md) |
| K10-G3 / G4 | **PASS** | under the hanging body OK, jump stops on it; platform ledge: through from below, stand at exactly 674, walk under/off |
| K10-G5 | OWED | penned patrolling enemy not set up |
| K10-G6 / G7 | observed | hurt starts at player x 813.6 vs the hazard edge 832 (on the floor); trace census of callers in FAIL_K10_G2.md |

# Game test results 2026-12-03 00:19-01:00 KST: proxy boot checks, WASM pure functions, Dana 7, own-enemy boss, runner 22

User's OK 2026-12-03 ~00:30 KST ("until I tell you to stop"). Wrexxial v0.6.0, fresh copies of recomps\wrexxial\game (game_bhboot, game_r22, game_em22; never game_fresh_v060), dev proxy c84667a `work\behaviour_dev\out\proxy_aot\dxgi.dll` md5 4c8b6b07 unless named. ViGEm pad, no mnk flag, penned enemies (HP 5000). Logs and scripts: side-session-notes `local_a372b2e4-...unner22\` (queue `runner22_queue.md`).

| Check | Result | Evidence |
| --- | --- | --- |
| Boot check, dev proxy c84667a (4c8b6b07) | **PASS** | bh_boot.py 45 s, 15/15 responding, all WANT lines; `features: game code: all 31 hooked functions are Wrexxial v0.6.0's (title update 2)`; 31 hooks. |
| Boot check, tools/bin proxy bf240ef3 (b81ad8a) | **PASS** | same, 31 hooks. |
| Boot check, 0.6.1 release proxy fb6e8b42 (work/release061) | **PASS** | same, 30 hooks (the 0.6.x release proxy's first boot). |
| WASM damage_formula doubles (AOT pool) | **PASS** | Ch1, Soma, penned sf_bor contact hits: baseline hurt amount 8 / HP -6 per hit; with `pure dbl pf damage_formula native dbl`: amount 16 / HP -14 (DEF 2). |
| AOT pure pool log line | **PASS** | `r22dbl: AOT: pure pool pf on the compiled tier (16 instances)` (dev hodwasmprep --pure + tools/bin wamrc via aotcache.prepare). |
| Trapping damage_formula, both tiers | **PASS** | traps on amount 8: `pure function tro (damage_formula): a trap` (AOT) / `[trap] unreachable` (wasm3), `turned off for the rest of this start`, the native 8 answered (HP -6), hits every 1.25 s, no stall, game alive. |
| Manifest compile never vs auto | **PASS** | same demo.wasm bytes in two mods: `r22never: AOT: compile never (its manifest): runs on wasm3`, `r22auto: AOT: compiled tier (key 3075e6e00a7b8b71)`. |
| D7-1 attack cancel (whip, Simon; weapon, Alucard) | **PASS** | Lua `attack` returns cancel for the first 50 s: 6 swings each at a penned zombi, `ATTACK ... cancel true`, no hurt, HP 5000; after the switch the same shot #259 hits: Simon 22.8 (5000 -> 4977), Alucard 4.4 x3. (A penned sf_bor takes no whip hits even with no mod: not a cancel bug.) |
| D7-2 hurt `by` | **PASS** | Simon's thrown sub-weapon (B) on a penned enemy: `HURT <enemy #133> from <shot #287> amount 10 by <player #242>` x5; the enemy's contact hit on the player: `by nil`. |
| D7-3 hod.camera() | **PASS** (left/bottom edges) | 1920x1080 view at (0,1352)-(1920,2432) at the stage's left/bottom edge; RS presses: 640x360 -> whole stage 4324x2432 -> 1920x1080. Right/top edges not reached. |
| D7-4 two players | SKIP | needs two PCs online. |
| 233 own-enemy boss (DLL_EMbos, em_boss.py boss1) | **PASS** but chest/clear and HUD bar | intro pans to it with the `Target` tag; +61 = 1, boss slot [mgr+652] = its handle; HP 200; entering its room raises +62 and the music bank BGM_1_1 -> BGM_1_B1; killed (HP 1 + whip): +63/+64/+65 = 1, the exe's +466 and +467 = 1, stage flags 0x104e -> 0x10ce, a chest appears. NOT verified: opening the chest (RT beside it did nothing visible) and the stage clear. No boss HP bar seen on the HUD. |
| 234 two boss copies | **PARTIAL** | both +61 = 1; the first in the list (handle 2) holds the slot; both raise +62. Killing the second alone not done (whips hit copy A first). |
| 235 normal own enemy (DLL_EMnrm) | **PASS** | +61 = 0, slot stays 0, BGM stays BGM_1_1, death sets only +64 (+466 = 1, +467 = 0), stage flags unchanged. |
| 236 own sounds | **PARTIAL** | `VX_ENEMY_O_EMbos` / `_EMnrm` .xsb/.xwb load once and stay listed the whole run (1 copy placed); audio peak in `*_meter.txt` not attributed; 3 copies, JP twin, second stage start not run. |
| 237 attack-box hit | NOT RUN | |

# Game test results 2026-12-01 18:27-18:45 KST: scripted CotM quick check, runner 20

One launch, Catacombs variant (zz_test_catacombs with the enemies moved to x 420 / 900 / 1500, worm at y 1040), Alucard, `cotm-enemies` built `--cotm-scripted` in a fresh kit at HEAD 153ac70 (clean loader_data, only cotm-enemies on; no "soul 116 is given twice" note). DLL drawbody_filter_proxy md5 ea0810ef (checked). **The user played this session and killed the enemies themselves** (the HP drops of the enemies and their deaths are the user's play, not my pad). Logs in the coordinator's notes folder, `runner20\R1.txt`, `R1.proxy.log`, `R1.runtime.log`.

| Check | Result | Evidence |
| --- | --- | --- |
| 1. Boot + Catacombs, three scripted enemies, no crash 3 min | **PASS** | run alive 199 s after the player appeared, game killed by me at the end; 0 FATAL/critical lines in the proxy log and the runtime log; no crash through the enemies' deaths (`first death`, `first dying` logged). |
| 2. Each enemy spawns, moves, attacks | **PASS** (spawn/move), attacks partly | all three registered with think thunks; Worm, Bomber and Cerberus all moved (bomber walked 407 -> 589, Cerberus 750 -> 591/886, worm followed the player at y 1040); `first shot_think` with `pworm-small` and `sbomb-bomb`, `first hurt`/`first hit`/`first remove` logged. Cerberus shots and bomb ending not individually seen. |
| 3. Poison Worm poisons the player | **PASS** (probable) | standing under the worm: HP 300 -> 297 -> 294 -> 291 -> 288, exactly -3 each 1.0 s (48.6-52.8 s) after a refill; the status word at body +0x130 stayed 0 (not the poison flag here). |
| 4. Kills and soul drops | **killed by the user**; soul pickup seen only for the Poison Worm | enemies died (Cerberus HP 300 -> 3, Bomber and Worm gone) while the user played; the 175 s capture shows the "Poison Worm" soul message at the bottom left (picked up). Bomber and Cerberus soul drops/pickups not seen by me (user may confirm). I did not repeat the kills. |
| 5. Equip and use a CotM soul | NOT RUN | time; game closed. |

# Game test results 2026-12-01 17:50-18:30 KST: dss-text, palette (partial), Nathan step 5 redo (PARTIAL), runner 19

Kit `work/r16_kit` (`git archive HEAD tools` at 6070fe8) + copy `game_r16`, DLL `drawbody_filter_proxy` md5 ea0810ef (checked in the copy at every run; no dss.lua workaround), `nathan.hodmod` built `--nathan-host` (fresh cotm-nathan-art run), flat test stage stage31_99, ViGEm pad (own PID), test lock. Evidence + scripts: side-session-notes `local_b0e9c068-...unner19\`. Host Nathan loads on HEAD now (draw_body filter fix works).

| Check | Result | Evidence |
| --- | --- | --- |
| dss-text (offline, loader output) | **PASS (1-4)** | `dss-text.json` = `{"pair_text_first": 4228775956}`; `nathan-dss.txt` `pair_text_first 4228775956`; N = 0xFC0E0014 = (63 x 4 << 24) | 0x0E0014 and Nathan's package is HoDGameMod_63; `behaviour.txt` lists `dss-text`. Check 5 (pause-menu text) waits for step 7. |
| Palette 1 boot + old draws | **PASS** | Host Nathan boots, plays batch D (Pluto + Golem / Salamander / Serpent / Black Dog) without a crash. |
| Palette 5/7 Skeleton colours | **FAIL (known)** | Host Skeleton keeps Nathan's costume colours, compiled is white/grey (cmp_d18_plu_bd.png, zoom_d18_plu_bd.png); log "body_override ... palette_of resource is not loaded yet" 8 lines in the host run, 0 in compiled = p_wpf0 never loads for host Nathan (fix pending). |
| Palette 2 / 3 / 4 | **NOT JUDGED** | The Pluto + Golem echo crops are unusable: the host Nathan was being attacked and set on fire and the echo drew offset beside a block (user's reading). Palette 3 (p_wpf0 effect layer) and 4 (stage change) depend on the p_wpf0 fix. |
| Step 5 redo with every enemy cleared (new driver op `clearon axe_am`: HP 0 on all other enemies, rescanned every 0.4 s; target pinned) | **MP + heal PASS, damage NOT MEASURABLE** | MP min identical on both seats (Sal 60, Gol/Thb/Bd/Uni 75/50/75/75; hp.py). Heal: Uranus + Unicorn 200 -> 248 on both seats. Host section HP is clean until the summon ends (then two 7 HP hits, st=28, after ~51 s = outside the check); compiled u1_sal still lost 6 HP three times (st=26, every ~4.5 s: something outside the pen still hits, source not found) so that section is INVALID. Compiled enemy HP reads 5000 throughout although crops show damage numbers (19/22/23) on both seats (cmp_s5v.png): the E HP read does not work for the compiled seat (wrong object), so host/compiled damage ratios cannot be compared this way. |
| Not run | | palette 3/4, Nathan steps 6-8, runner-16 leftovers, weapon_clip, G6.2/Japanese/re-seat, migration 5.3, second AOT mod, C3, item 12. |


# Game test results 2026-12-01 17:37-18:20 KST: gaps2 mastery + character filter, palette (Skeleton), Nathan step 5 (PARTIAL), runner 18

Kit `work16_kit` (`git archive HEAD tools` at d0ca764) + game copy `game_r16`, DLL `body_palette_proxy` md5 60a0a1f7 (checked in the copy at every run), `nathan.hodmod` built `--nathan-host` (fresh cotm-nathan-art run), flat test stage as stage31_99, ViGEm pad, test lock. **Blocker found: host Nathan does not load on HEAD + this DLL** (dss.lua:1711 `hod.on("draw_body", ..., BY_CHARACTER)`: "filter key 'character' is not one this event reads"; bh_api.h filter_key_ok has no EV_DRAW_BODY). Kit-only workaround (BY_CHARACTER removed there, never committed). Evidence + scripts + RESULTS.md: side-session-notes `local_b0e9c068-...unner18\`.

| Check | Result | Evidence |
| --- | --- | --- |
| gaps2 F1 character filter | **PASS** | `attack` and `mastery` handlers with `{filter = {character = "nathan"}}` inside the nathan mod fire for host Nathan; a filter `simon` (not a host character of the mod) is refused at load, as is any character filter in a mod with no host characters. |
| gaps2 M1 mastery event | **PASS (event); 10x rate not read** | Sub-weapon throws (B, Pluto + Salamander): log `mastery kind 2 index 5 points 1` once per throw (3/3). The status page is not reachable in a stage, so the x10 rate was not read. |
| Palette 5 + 7 (Pluto + Black Dog Skeleton) | **FAIL** | Host Skeleton draws pink (costume colours), compiled white/grey (cmp_d18_plu_bd.png). Log: "body_override frame N drawn as the game's: its palette_of resource is not loaded yet" doubling to 128+ in one run (p_wpf0 never loads with host Nathan here); compiled run: 0 lines. |
| Step 5 Uranus RB, 5 pairs, MP | **PASS** | MP minima identical on both seats (Sal 60, Gol 75, Thb 50, Bd 75, Uni 75); Uranus + Unicorn heal HP 200 -> 248 on both. |
| Step 5 damage rows | **INVALID, not measured** | Host HP dropped in 3 sections (an enemy touched him), compiled enemy HP not readable with penr. Redo with a pinned enemy and crops. |
| Not run | | Palette 1-4, dss-text, Nathan steps 6-8, runner 16 leftovers, weapon_clip reach, G6.2 / Japanese / re-seat 14, migration 5.3, second AOT mod, C3, item 12. |

# Game test results 2026-12-01 17:04-17:50 KST: in-game B5 timing, DSS gaps 2 (partial), runner 17

Game copy `game_bhproof` (runner 15's), DLL `dss_palette_aot_proxy` md5 b781ad78 (8bffaa9; matches its check note), test lock, own ViGEm pad (stopped by PID), no kit, no `crash_*.txt`. Evidence (logs, timeline txt, proxy logs, scripts b5run.py / g2run.py / mkmods.py) in side-session-notes `local_b0e9c068-...\runner17\`.

| Check | Result | Evidence |
| --- | --- | --- |
| **B5 in game** (`stage_bench.py --go --set reps=4 --set window_frames=600 --timing 30`; wasm3 vs AOT with `HOD_WASM_AOT_DIR` = c2_aot_dir, log "compiled tier (key 2509e77c3ab0eb77)") | **PASS: ship rule MET** | timing_report: median us/frame wasm3 -> aot: math 323.83 -> 40.09, array 135.55 -> 10.88, calls 527.56 -> 594.81, div 17.45 -> 3.71, all 899.38 -> 625.69, idle 6.22 -> 2.60. Speed-up (cycles/frame net of idle): **math 8.47x (met), array 15.63x (met)**, calls 0.88x, div 10.14x, all 1.43x. 19 lines per window, 4.00 calls/frame both, no WARNING, checksums equal (math 348478387, array 3447874, calls 1565000). Files `b5_report.txt`, `b5_wasm3.log`, `b5_aot.log`. "Off is free" run (no `--timing`) and the bench-lua column: NOT run. |
| Gaps2 1 boot | **PASS** | hub row list has `mastery award 8245D008`, "30 hooks ... self-check passed" in every run, no refusal, no crash file. |
| Gaps2 5 speed limits (Simon, 2.5 s walk right, penned level = chapter 1 start) | **PASS** | no modifier 206 px; `at_least = 200` 397 px (1.93x); `at_most = 50` 110 px (0.53x). Needs a `hod.players()` loop for the local player in a `frame` handler (the global `frame` gets p = nil; `hod.local_player` does not exist). |
| Gaps2 3 attack `scale`, whip (Simon, chapter 1 enemies) | **PASS** | whip hit on an enemy: baseline 22.8 HP; `scale = 2` 45.6 (exactly 2x); `scale = 0.01` 1.2 (floor to 1, plus 0.2 of other math). Player-damage hits (5, 7) unchanged. |
| Gaps2 4 attack `scale`, other weapons | **PASS (scaled, path not told)** | Soma: baseline 9.9, `scale = 2` 20.9; Alucard: 4.4 -> 9.9 (attack/enemy mix not controlled, so the ratio is not exact). Damage rose ~2x on both: one of the two paths applies; which one is not distinguished. |
| Gaps2 2 mastery (M1) | **NOT RUN** | no sub-weapon/soul/glyph cast could be made: with a plain dev save no `cast` event fired for Simon, Soma or Shanoa on B / RB; needs equipment set through the save/equipment record (ids unknown to this runner). |
| Gaps2 6 character filter (F1, host Nathan) | **NOT RUN** | needs the Nathan kit (kit_setup.py + mlstart.py); not built this session. |

| Step 4 W1 `p.weapon_atk` (Simon, starting weapon) | **PASS** | `p.atk` 19.01, `p.weapon_atk` 15.56 (>0, below atk), steady for 5+ s. Empty slot 0 -> nil: not run. |
| Step 4 D1 `hod.drain_hp(p, 10)` once a second (Simon, idle) | **PASS (HP and floor); popup/hurt not looked at** | returns true; HP falls about 10 a second (150 -> 120 -> 90 -> 60 -> 30 -> 1 at 3.2 s samples) and stops at 1, Simon stays alive 25 s more. The first 2 s lost ~90 more HP than the drain explains (an enemy hit at the chapter start is likely; not separated). No damage number / reaction check by eye. |
| Step 4 C1 `hod.clear_enemy_shots(p, 32, 0, -26)` every update, and radius 200 | **PASS for boot/call (no shooter in the room)** | both return true every update for 25 s in chapter 1, no crash file, no hub warning; whether shots vanish was NOT checked (no shooting enemy was penned in chapter 1). Remote-copy C2 not run. |

Not reached (still owed, brief items 4-11): hod.draw palette, host Nathan dss-text, Nathan DSS steps 5-8, runner 16 leftovers, weapon_clip reach, G6.2 draw / Japanese / seat 14, migration 5.3, second WASM mod on AOT.

# Game test results 2026-12-01 16:15-17:50 KST: Nathan host vs compiled rows 3/5/6/7/15 and step-4 shots (PARTIAL), runner 16

Kit `work\r16_kit` (`git archive HEAD tools` at bed579d, DLL `dss_step4_proxy` 41b755a3, `nathan.hodmod` built with `--nathan-host`, loader_data identity/hodmods/mods + RESOURCES copied) + game copy `game_r16`, Wrexxial dev save (cards 0x6CE/0x6CF/0x6D0/0x6D1/0x6D3/0x6D4/0x6D5/0x6D9 written to 9 copies in savedata.dat), one ViGEm pad, test lock. **Seat naming:** `play_chapter --character N` is the 0-based list position, so the compiled Nathan (seat 12) is `--character 11` and the host Nathan (seat 13) is `--character 12` (`--character 13` = "Seat 14 (host)" is not in the game). Driver: runner 15's drv14.py + new gen4.py/rr.sh/cmp.py (side-session-notes `local_b0e9c068-...\runner16\`, evidence PNGs and logs there too). No crash_*.txt in any run. Kit, copy, pad removed; lock released. Not run (context ran out): items 3-7 of the brief (gaps2, step-4 proxy calls, G6.2/Japanese/re-seat 14, migration 5.3, second WASM mod).

| Check | Result | Evidence |
| --- | --- | --- |
| Row 5 Venus + Salamander, 9 copies each | **PASS (host only read)** | hodproxy.log: "STR total of player 0: game 7.00, with modifiers 8.68" = +24 %. Compiled seat logs nothing; its status page was not opened. |
| Row 7 Venus + Mandragora (LCK) / Griffin (INT) | **PASS for LCK (host), INT not read** | LCK game 4.00, with modifiers 6.00 (x1.5 at 9 copies: bonus doubles at max level). INT is not queried during play (status page only). **Note:** the check table says Serpent/Mandragora = INT/LCK, dss.lua has LCK = Mandragora (attribute index 2) and INT = Griffin (index 6). Compiled seat not read. |
| Row 6 Venus + Manticore heart pickup (candle drops a small heart) | **PASS** | MP 26->36 (host) and 25->35, 38->48 (compiled) = +10 per heart; without the pair +5 (MP 30->35). |
| Row 15 Neptune + Salamander vs Fire Demon (frdm, free, 20 s windows) | **PASS (fire halved), ice not run** | no pair: hits of 12, 12, 12 (every window); Neptune+Salamander: host 5, 5, 12, 5; compiled 12, 12, 5 (Fire Demon has two attacks, only one is fire-element in both seats). No ice enemy used. |
| Row 3 Mercury + Manticore / Griffin, hold swing (spin) | **NOT MEASURABLE** | hold X gives one swing then the whip stays out (state 23 held); no damage to the pinned enemy on either seat at dx -100..120 with Manticore, so the x.63 / x.01 spin scale cannot be read. |
| Step 4 row 1 Apollo + Salamander (cast) | **PASS** | MP -5 on both; 6-frame crops (cmp_a1_apollo_sal.png): bomb arcs, bursts on the floor, same on both seats. |
| Step 4 rows 2, 3 Apollo + Golem / Thunderbird / Unicorn / Black Dog / Serpent | **MP PASS, art differs** | MP -8 / -20 / -20 / -30 / -5 identical on both seats. Serpent crops (cmp_a3_apollo_ser.png): both lob an orb that bursts into 8 shards; host orb is a small pale ball with white shards and a pink ring, compiled a dark blue swirl with blue shards (art difference). |
| Step 4 rows 4, 5, 6 Diana (swing, X pressed 1.5 s after RB) | **MP PASS** | Serpent -45, Mandragora -69, Cockatrice -9, Thunderbird hold -20 (lowest MP in the window, regen included), identical on both seats. Salamander: a separate run with 1.5 s waits gave -8 per swing x3 on both; in the batch run (first section after start) host -13 vs compiled -21, not reproduced (see next row). Shot art not compared. |
| Cast pose timing | **DIFFERENCE (minor)** | X pressed 0.7 s after RB: compiled swings and pays (3 swings -21), host (still in the cast pose) pays for fewer. With 1.5 s after RB both are identical (-8 x3). |
| Step 4 rows 7, 8, 9 Mars + Salamander / Golem / Thunderbird | **MP PASS** | -3 / -1 / -4 on both. Shot/shockwave art not compared. |
| Step 4 row 10 Mars + Griffin, hold attack and release | **DIFFERENCE (look at)** | compiled: held whip (state 23), white charge flash, MP -4; host: state 26 only, no MP cost, no charge flash, and a green snake-like projectile in the crops (cmp_b10_mars_gri.png). Needs the Opus diagnosis if it matters. |
| Step 4 rows 11, 12 Jupiter + Salamander / others | **PASS (Salamander), MP PASS** | two orbiting pink flames on both seats (cmp_c11_jup_sal.png); MP unchanged (0 cost) on both for Serpent / Manticore / Unicorn / Black Dog; orbit counts not counted. |
| Step 4 row 13 Jupiter + Mandragora heal | **PASS** | HP 200 -> 210 in 3.5 s on both seats. |
| Step 4 rows 14, 15 Saturn | **MP PASS** | -1 MP on both (Salamander, Serpent, Griffin); familiar attacks not compared (enemy pinned out of reach). |
| Step 4 rows 16, 18, 19, 20 Pluto | **MP PASS** | Salamander RB (Item Crash): host 100->70 (min 68), compiled 100->68 (min 67); Serpent sub-weapon throw 74 on both; Black Dog survived one run (host died once when a hit landed while the DSS was on, as row 12 expects); Golem no MP. Bone / second-hit visuals not compared. |
| Step 4 rows 17 (axe / cross / holy water on B) | NOT RUN | needs the sub-weapons equipped. |

Method note: the pinned enemy turned out to stand on the player's left while the player faced right, so the enemy-HP column of the logs is NOT a reliable hit measure for shots; MP and the crops are what these rows rest on. Whip reach is a narrow band (hits at dx 95 only with Mercury + Salamander, 2 of 2 taps on compiled).

# Game test results 2026-12-01 15:24-16:20 KST: Nathan host vs compiled (DSS steps 2-3), weapon_clip reach, WASM AOT tier, no in-place writes, save backups / Play put-back (runner 15)

Kit `work\r15_kit` made from `git archive HEAD tools` (HEAD 038476a) + game copy `game_r15` (real copy of `assets` for the write checks), Nathan `--nathan-host` built in the kit, Wrexxial dev save copy, one ViGEm pad, test lock. DLLs: `redirects_long_proxy` 09f50af1 for the Nathan rows and the loader checks' first steps, `c2_aot_proxy` a77549b7 in `game_bhproof` for the AOT checks, `dss_step4_proxy` 41b755a3 for the later loader checks (the new DLLs of coordinator 9 arrived mid-run; the Nathan rows were NOT re-run on them). Evidence (driver logs, bench logs, hash lists) in side-session-notes `local_b0e9c068-...\runner15\`. No crash_*.txt in any run. **Found: HEAD's `tools/modloader/modloader.py` (038476a) has a SyntaxError at `state()` (try without except, ~line 1150); the working tree has the fix (uncommitted), used in the kit.** Kit also needs `loader_data` ROM extraction folders + `identity.json`, else Nathan reads "needs files" / "seat 13 gets two player modules".

| Check | Result | Evidence |
| --- | --- | --- |
| Nathan rows 1, 2, 16, 17 (MP numbers) | **PASS** (same on 12 and 13) | regen 1 per 0.5 s DSS off; Mercury+Salamander swing -2 MP x3; Mercury+Unicorn -5 per swing and +3 HP per swing (1 % of 274 max HP); Uranus+Salamander RB 100 -> 60. |
| Row 4 Venus + Black Dog idle 10 s | **PASS (same), differs from the note** | MP stays 100 on both seats (the drain equals the regen, regen also runs with DSS on); DEF x.5 seen on the host in hodproxy.log ("DEF total ... modifiers 2.75"); compiled has no such log, status page not opened. |
| Rows 8, 9, 11, 12 (contact hits, pinned axe_am, RB on) | **PASS** (same on both) | baseline 3 hits/6 s; Jupiter+Golem 1 hit; Jupiter+Thunderbird hits of 1-2 instead of 6; Pluto+Unicorn no HP loss (MP drains ~3/s); Pluto+Black Dog dies at the 2nd hit (4.0 s / 4.5 s). |
| Rows 10, 13 walk | **PASS** | base 91/92 px/s, Jupiter+Cockatrice 46/47, Pluto+Griffin 191 (host, cut short by a wall at x 635) / 187. |
| Row 14 Pluto+Manticore sub-weapon (B) | **PASS** | cost 15 -> 100 to 85; with the pair: compiled 100 -> 92, host 100 -> 85 then +7 in the same update (net 92). |
| Rows 3, 5, 6, 7, 15 | **NOT RUN** | 3 known engine gap; 5/7 need the status page, 6 a heart pickup, 15 an elemental enemy. |
| Row 18 + weapon_clip visible | **PARTIAL** | Enemies pinned at +60/+90/+120: no whip hit at any distance with the plain Hunter Whip (both seats, 6 swings). Mercury+Salamander (fire clip 2): host hits +90 3 of 6 swings (86 dmg), compiled 0 of 6 (an earlier run: 1 of 3 at +85) = **difference, noted**. Mars sword (clip 32): host 5/6, compiled 6/6 at +90. So `hod.weapon_clip` visibly changes the hit reach; the swing PICTURE was not judged (crops too small, `cmp_clip.png`). |
| G6.2 draw, Japanese, re-seat host to 14 | NOT RUN | |
| WASM C2 boot, tier off | **PASS** | c2_aot_proxy, no AOT_DIR: bench-wasm loads, no AOT lines, no crash. |
| WASM C2 boot, empty AOT dir | **PASS** | "AOT (dev): no .aot for this module (key 2509e77c3ab0eb77); runs on wasm3", `2509e77c3ab0eb77.wasm` appears in the folder, mod works. |
| B5 in game (reps=4, window 600 frames) | **NOT MEASURABLE (60 fps cap)** | Lua, wasm3 and compiled ("AOT (dev): compiled tier (key 2509e77c3ab0eb77)") all show every window = 10.00 s (600 frames at the cap, also the idle gaps 2.00 s): the load is below the frame slack, the limit of raising it is the op budget. Checksums equal in all three runs: math 348478387, array 3447874, calls 1565000, div 106813, all 353491261. The user's >= 2x ship rule cannot be read from the log timestamps at allowed loads; offline numbers stand (math 9.1x, array 18x). No budget/stopped line (game was killed at DONE, `budget peak` is written at stage end: not read). |
| Compiled tier stability | **PASS (partial)** | 400 s idle after the bench finished (compiled): process alive (651 s CPU), 0 crash files. A second WASM mod with its own .aot: NOT RUN. |
| No in-place writes 1.1-1.3 | **PASS** | hash list (2170 files under assets): A (fresh) == B (Nathan on, applied) == C (after a Start from the loader's start_setup + game run); hodproxy.log "redirects: on (36 files: 35 replaced, 1 new, 1 new folders; 0 skipped; hodredirects new-folders)". Card icons screenshot: not taken. |
| 1.4 Level Editor Play, Nathan on | **PASS** | Play (POST /api/play, game_r15): redirects line again, assets hash D == A. |
| 1.5 direct start (no loader env) | **PASS** | no redirects line, assets == A. The stock-art screenshot not taken. |
| 2 Nathan off restores nothing | **PASS** | off + apply: hash == A; `loader_data\hodmod_backups` never created. |
| 3 migration of an old modded file (a, b, c) | NOT RUN | |
| Save backups 6.1 (keep 3, 4 starts via start_save_backup, save changed between) | **PASS** | exactly 3 automatic folders left (`..._start_*`), each with `<XUID>\58410A7A\00000001\dchd_savedata` and `_mod_save_data`; older `_nathan_` folders untouched. (Automatic count includes Play backups, they are pruned in the same pool.) In-process call, not the Start button. |
| 6.2 Play leaves the save as it was | **PASS** | Play, save changed on disk while the game ran (stands in for the game saving), game killed: save md5 back to before in ~5 s, play_pending.json gone, `<time>_play_<id>\_after_play` holds the modified save + mod save data. Only non-save markers differed (fastplay.used, store.lock.info). The game itself earned nothing to save. |
| 6.3 kill mid-Play | **PASS** | editor server killed (PID) while the game ran with a changed save, then the game: play_pending.json stays, save still modified; editor restarted: save back, pending gone, status note "The level editor's last Play ended without putting the save back ... kept in ...\_after_play". |

Not run (queue from coordinator 9): the dss_step4_proxy checks, the dss_gaps2 checks (mastery event, attack scale, modifier at_least/at_most, character filter), `hodproxy_dss_step4_checks`, `nathan_dss_host_vs_compiled_checks_step4.md`. Copy, kit, pad, editor server removed; game_bhproof dxgi.dll put back (aa37e93b); lock released.

# Game test results 2026-12-01 12:06-13:00 KST: DSS G7 martial row, anchor, input.suppress, item_text, menu_footer, weapon_clip, two-pad heal (runner 14)

DLL `work\behaviour_dev\out\dss_engine_proxy\dxgi.dll` md5 ec5f4eea (f861948), checked in the copy. Fresh copy `game_r14` + kit `work\r14_kit` (Nathan + `--nathan-host` built in the kit only), Wrexxial dev save copy (Tackle item 0x8B8 written into savedata.dat), test lock, one ViGEm pad (a second one plugged for the last check only). Probe mods `zzg7`, `zzpl` (Lua; copies in side-session-notes `local_b0e9c068-...\runner14\`), test stage = `flat_en.json` exported as stage31_99. No crash_*.txt in any run. Evidence (screens, logs, sample files) in the same notes folder.

| Check | Result | Evidence |
| --- | --- | --- |
| Boot (G7 / engine DLL) | **PASS** | engine + `features: rows of behaviour ... Martial Arts page (G7) 823ED2E0 ... item description (item_text) 823C90C0 ... menu footer 823E4AB0 ...`, `behaviour: first stage_start`, no crash files. |
| Nathan's own Lua mod on this DLL | **blocked: WIP DSS script (not a proxy FAIL; coordinator 8)** | `nathan: dss:348: hod.on('input'): filter key 'character' is not one this event reads` -> `not loaded: a Lua script failed at load` (also `attack` dss:478 and `hurt` dss:514 after the first is removed); `filter_key_ok` (bh_api.h) accepts `character` only for the player events. history_proxy (r13) had no such line. The kit build picked up r18's uncommitted dss.lua from the working tree; build from HEAD (or after r18 commits). Workaround used: kit-only copy of dss.lua with the filter removed from the input / attack / hurt hooks (never commit). |
| G7.1 Tackle row | **PASS** | Martial Arts page (lobby Main Menu > Martial Arts, Tackle owned): the probe's `hod.menu_text("martial.11", "6{attack}{attack}")` row shows an arrow glyph + two X glyphs, not the compiled `345X` (q3.png, zoom). Compiled Nathan DSS was on too: the probe, later in load order, wins. |
| G7.2 `martial` event | **PASS** | Log "martial menu" once when the page opens (tick 613); still 1 after 5 s idle. How often on a row change: not measured (one row only). |
| G7.3 button remap | **PASS** | Controller Settings: Attack 1 set to RB; reopening the page shows RB RB glyphs (q8.png); Attack 1 set back to X afterwards. |
| G7.5 other pages | **PASS** | Offensive Gear / controller settings / main menu look as before. G7.4 (base art 0): not run. |
| anchor | **PASS** (3 s hold, release) | `hod.anchor(p, nil, nil, 3)` in the air at x 612.47 y 698.19: the same x/y at every 20-tick log from tick 780 to 960 (3 s) while holding a direction; then it fell to 727.5 and walked normally. Early release `anchor(p, nil)` and the remote copy: not run. |
| input.suppress | **PASS** | `hod.input.suppress(p, <A mask 16>, 120)`: jump presses at ticks +29 and +58 did nothing (y 720.5 flat in the log), the press at +153 (after the 120 reads) and one more jumped (y 702.9 / 696.8). The `input` handler still sees the suppressed presses (as the spec says). |
| item_text | **PASS** | `hod.item_text(0x610, 0)`: Axe's description reads "Death Scythe" (was "Throwing weapon that is especially effective ..."); `item_text(0x611, 5)`: Holy Water reads "Axe"; Bible and Cross unchanged (v_all.png). Text ids used as plain table indexes of the item's own text bank; a full category/table id not tried. |
| menu_footer | **PASS** | `hod.menu_footer(0x60F + k, 3 + k, 25 + k)` for k 0-11: Bible LV. 8 MP 30, Axe LV. 4 MP 26, Holy Water LV. 5 MP 27, Cross LV. 6 MP 28 (native "LV. 1 MP 15"). `(item, lv, nil)` (LV only) not run. |
| weapon_clip | **PARTIAL** | On host Nathan (seat 13, kit-only dss.lua workaround): `hod.weapon_clip(p, 5, 0x91)` in `before_update` returns true; `weapon_clip(p, nil, 0x91)` true; clip 900 true and the game kept running, no crash. The visible change of the swing (clip 5 geometry, hits) was NOT confirmed: the 12-frame strips (w_base / w_c5 / w_nat / w_c900.png) were too busy to judge. |
| G5.2 second-player heal (two ViGEm pads) | **NOT POSSIBLE in this build** | Both pads plugged before the game started; the probe saw ONE player only (`0/true`, char 13) and either pad moves it (pad 2 L: x 635 -> 530; pad 1 L: -> 421). One local player per game (merge_controllers, docs/research/LOCAL_COOP.md), so a second local player to heal does not exist; the two-machine case stays a later check. |
| G6.2 draw, Japanese, re-seat to 14, remote copy | NOT RUN | not reached (draw needs the sprite API for the body; the others need more setup). |

# Game test results 2026-12-01 11:17-13:00 KST: G5 ally strikes + G6 body_history, equip after a cleared stage, host Nathan cards 3-5 / G9 pages, voices (runner 13)

DLL `work\behaviour_dev\out\history_proxy\dxgi.dll` md5 1451d27d (a6b5342), checked in the copy at every run. Fresh copy `game_r13` + kit `work\r13_kit` (Nathan `--nathan-host` built in the kit only), Wrexxial dev save copy, one ViGEm pad, the test lock. Probe mods (`zzprobe`, `zzeq`, `zzeq2`, Lua) saved in side-session-notes `local_44920cc0-...\runner13_probes\`. New test level `projects/zz_test_clear.json` (Brauner boss + boss chest, boss room 3: clears the stage). No crash_*.txt files in any run; hodproxy.log had no error lines.

| Check | Result | Evidence |
| --- | --- | --- |
| G5.0 / G6.0 boot | **PASS** | `behaviour: zzprobe loaded`, 1 of 1 mods, no crash files. |
| G5.1 enemies take nothing from an ally strike | **PASS** | `hod.strike{power = -500, team = "ally", ...}` returned a strike; the enemy's HP read 20 before and 20 one second after (also the player's HP). The `hit` event was not instrumented. |
| G5.2 a second player is healed | **NOT RUN** | needs a second local player (second pad on its own slot); the paddaemon plugs one pad. |
| G5.3 refusals | **PASS** | team ally + power 5: "power must be a number from -1e+06 to -1e-06"; team ally + elements: "elements must be hod.elements bits"; team enemy: `team must be "player" or "ally"`; mod stayed loaded (pcall). |
| G5.4 normal strikes unchanged | **PASS** | `hod.strike{power = 50}` over three enemies: HP 20,20,20 -> 12,8,15. |
| G6.1 echo trail | **PASS** | Walking right: n 0 = p.x/p.y every sample; n 8 lags (679.8 vs 691.7, 724.8 vs 737.1, 770.0 vs 782.1: 12 px at walk speed), equal when standing; facing -1 walking left with n 8 on the other side (788.0 vs 775.9); frame close to p.body.frame. |
| G6.2 draw it | NOT RUN | optional. |
| G6.3 new stage | **PASS (first update)** | first update after the stage start: n 47 = n 0 (640.0, 715.5 both). A second stage change in one session was not run. |
| Equip kept after a CLEARED stage | **PASS** | Soma, soul 1675 owned in the save: `hod.equip(p, 8, 1675)` -> true, event, `equip.8` 1675. Brauner killed (strikes 100000 after walking into room 3), boss chest opened with RT (`stage_end` logged), Results > A through the screens to the lobby: savedata.dat (written 11:47:45) holds 1675 in word 8 of Soma (was 1674 before). |
| G9 host Nathan name + biography (seat 13) | **PASS** | Character list "Nathan Graves" twice (12 and 13), host selected shows Nathan's whip portrait; Y page: title "Nathan Graves", "Morris Baldwin's student, a vampire hunter armed with the Hunter Whip." (not Simon). |
| G9 compiled Nathan (12), Simon, others | **PASS** | Seat 12's page is the same Nathan Graves text; Simon's page "Simon Belmont", Shanoa, Charlotte Aulin, Yoko Belnades, Maria Renard, Getsu Fuma unchanged. |
| G9 Japanese, re-seat to 14 | NOT RUN | language not switched; a second host mod is needed for 14. |
| G8-3 cards list and stay after stage start (host 13) | **PASS** (seat 13; re-seat to 14 not run) | at tick 90 `equip.12/13` = 1741/1742 (the start items); `hod.equip` 12 -> 1753, 13 -> 1743 with both events; 3 s later 1753, 1743. |
| G8-4 compiled Nathan equips cards at 12 | **PASS** (host not turned off) | char 12: same words and the same equips; "nobody else lists the cards" not checked. |
| G8-5 Simon / Soma / Alucard equipment unchanged | **PASS** (memory words, not the screens) | words at stage start equal the save's: Soma 56,56,0,753,..,1675; Alucard 98,172,0,747,...,1852,..,8321 (familiar card in 12); Simon 164,0,0,747,...,2161,2163,2161,2162. |
| motion_map pose look | **NOT RUN (feature absent)** | this Nathan build's lua has no motion_map/k7c4 (no such line in hodproxy.log; grep none). Whip swing frames in the first 30 s and after 33 s looked the same (12-frame strips at 0.05 s). |
| Voices (peak meter) | **PASS (probable)** | audio_meter 50 ms, same timeline (3 whips, 3 jumps, Tackle, whip) for host 13 and compiled 12: bursts above the ~0.13 music floor at the same times (16.5, 18.0, 19.7, 26.0, 28.7 s; peaks .18-.24 vs .17-.25). Japanese voices NOT RUN. |
| Old save with compiled Nathan | **PARTIAL** | played as 12 on the save copy (the same save as above): stage plays, cards equip, no crash. Play-time growth after a save not checked. |
| Remote copy (two machines) | NOT RUN | needs two machines. |

# Game test results 2026-12-01 09:31-09:45 KST: wr_image AV fix on equip_av_proxy (runner 12 group 5, only item 1)

DLL `work\behaviour_dev\out\equip_av_proxy\dxgi.dll` md5 df701601 (d87acfc), fresh copy + kit, Nathan v6 `--nathan-host` built in the kit, Nathan mod on, host Nathan (seat 13) in flat_en: whip, Tackle (37/193, MP 100 -> 85), 25 s.

| Check | Result | Evidence |
| --- | --- | --- |
| Host Nathan spawn: no crash files | **PASS** | `logs\crash_*.txt`: 0 files (equip_proxy runs wrote three per spawn). |
| Install read-backs in hodproxy.log | **PARTIAL** | `seat 13: held rules: 2, setState word 85702A40 -> thunk 828CC8FC (read back 828CC8FC, stock 85714690)` is there, plus the first-call and held-rule lines. No command/martial-query or voice-cue read-back line was found (greps for read back, command, martial, voice, cue, VX_ matched nothing else). |

Not run (hand-over `runner12_handover_2026-12-01.md` in side-session-notes `local_44920cc0-...`): equip kept after a cleared stage, G8 cards 3-5, biography/Japanese/re-seat, voices, motion_map look, old-save replay, remote copy. Stopped at a clean point because of context length; runner 13 takes them.

# Game test results 2026-12-01 09:16-09:45 KST: hod.equip (DSS G2) on equip_proxy, G9 status page (runner 12 group 4)

DLL `work\behaviour_dev\out\equip_proxy\dxgi.dll` md5 90cfd1ce (cb9cf05). Fresh copy `game_r12` + kit `work\r12_kit` (working tree at HEAD 5470ab1; Nathan v6 `--nathan-host` built in the kit only), only the Nathan mod on (seat 12 compiled, seat 13 host). Probe code appended to the kit's `behaviour\nathan\nathan.lua` (host Nathan, `character_spawn`, p.character = 13) and a throwaway mod `zzprobe` (`after_update`, for Soma; `character_spawn` only reaches host characters). Cards and souls for the checks were written into the inventory bytes of `savedata.dat` BEFORE launch: the driver's memory writes to the live inventory (`inv`) are NOT counted as owned by the game's equip check (8245A000 refused owned-by-memory cards; the same ids pass once they are in the save). One ViGEm pad. Everything removed afterwards, lock released. Logs: side-session-notes `local_44920cc0-...\runner12g4_*`.

| Check | Result | Evidence |
| --- | --- | --- |
| 0. Boot | **PASS** | `nathan loaded`, `zzprobe loaded`, no new errors (also the group's other runs). |
| 1. Equip a card (host Nathan, cards owned in the save) | **PASS** | `hod.equip(p, 13, 0x6CF)` (Serpent, attribute) -> true; `equip.13` = 1743 one second later (was 1742 Salamander); `equip event slot 13 item 1743` 19 ms after the call; `hod.equip(p, 12, 0x6D9)` (Venus, action) -> `equip.12` 1741 -> 1753 with its event. Not seen: the pause menu page (no equipment page in a round). |
| 2. Refused | **PASS** | An unowned attribute card (0x6D0 = 1744) -> true (queued), slot 13 unchanged, one log line `hod.equip: item 1744 not equipped in slot 13 (the game refused it: not owned, not that slot's kind, or not this character's; 1 time(s) this run)`; a weapon (196) into 13 -> refused the same way (second, logged at power of two). |
| 3. Remove (item 0) | **PASS** | Host Nathan slot 13 -> 0 (an empty slot) with `equip event slot 13 item 0`; Soma `hod.equip(p, 1, 0)`: `equip.1` 56 -> 172 (the default), events `slot 0 item 172` and `slot 1 item 172`, no crash, no refusal. |
| 4. Kept after the stage | **NOT KEPT as observed** | After the host run set slot 12 = Venus (1753) and slot 13 = empty, I left through pause > Exit Game > Yes, title, lobby, Main Menu > Offensive Gear of the host Nathan: RB shows Mercury and the diamond row Salamander (the loadout the save had), i.e. not the changed one. Exit Game is not a save and no stage was cleared, so this is not a clean test of "the setter writes the save model, saved at the next save"; a clear-and-save run is still owed. |
| 5. Remote copy | not run | needs two machines. |
| 6. Skill preload | **PASS** | Soma: `hod.equip(p, 8, 1675)` (a soul owned in the save) -> `equip.8` 1674 -> 1675 with the event; B then casts (state 23 / motion 239) and the MP cost differs from before (100 -> 92 instead of 100 -> 88), so the new soul is in effect; no missing-resource line in the log. A soul id (1557) the character could not use was refused. The effect art was not looked at. |
| G9 status page (host Nathan) | **PASS** | Lobby Main Menu page: "Nathan Graves" with his portrait (ATK 19, STR 7, INT 7); the character list shows "Nathan Graves" twice. Biography page, Japanese and re-seat to 14 not checked. |
| Host Nathan crash files | known case, not a FAIL | Three `crash_*_1..3.txt` per run at the host's spawn (dxgi.dll+0x20E10, writes to 0x85702A40 / 0x85702D18 / 0x85702D38), game running on; r12's diagnosis (first plain store to read-only module pages). Saved in `runner12g4_crash\`. |

Not run: remote copy, a clear-and-save run for check 4, G8 host cards 3-5, G9 biography / Japanese / re-seat, motion_map pose look, voices, an in-game replay of the old save with the compiled Nathan.

# Game test results 2026-12-01 09:01-09:25 KST: leech round 3, host Nathan vs compiled Nathan, K7 C4 calls, shot-pool close (runner 12 group 3)

Fresh copy `game_r12` + kit `work\r12_kit` (tools from the working tree at HEAD aafc562; shield-rod v7 from 2423405, Nathan v6 built in the kit with `--nathan-host` only, never committed), DLL `work\behaviour_dev\out\frames_proxy\dxgi.dll` md5 80994bd2, all built-ins + cotm-enemies + Nathan on (seat 12 compiled, seat 13 host), the k7c4 snippet appended to the installed `behaviour\nathan\nathan.lua` (the script file is nathan.lua, not main.lua). One ViGEm pad, no mnk mode. Driver drv14 (adds `penr` = pinned relative to the player's live x, `regen`, `fcount`). Game, pad, kit, copy removed; lock released. Logs: side-session-notes `local_44920cc0-...\runner12g3_*`.

| Check | Result | Evidence |
| --- | --- | --- |
| Leech round 3 (shield-rod v7) | **PASS** | Needs two setup rules (they were the cause of rounds 1-2's FAIL as seen from the game): the rod/shield must be equipped natively (equipment words written into savedata.dat before launch; memory-written hand words never set the guard hand, so no box is learned), and the pinned enemies must follow the player's x (Alucard is knocked about; a fixed-x pen ends up behind him). Then: `leech: guard box learned (-18,-19)-(5,6) from the player`, `first strike over (589,694)-(612,720)`, `first contact (40 HP taken): +8 HP, +1 MP`; the enemy at -18 loses ~40 HP every ~0.1 s (5000 -> 3260 in 6 s); HP 44 -> 148+ in +8 steps about every 0.1 s (the heal repeats at every strike, not once per 96 frames); the enemies at +18, -45, +45 never lose HP. |
| Host Nathan boot | **PASS** | `nathan loaded (Lua yes, 0 WebAssembly, 4 data)`, `seat 13: held rules: 2, setState word 85702A40 -> thunk 828CC8FC`, no `scripts stopped`, no `seat 13 ... off:`. |
| Step 1 side by side (host idx 12 vs compiled idx 11, same timeline) | **PASS** | Whip 23/187, crouch whip 24/188, held spin 23/191 (host also shows the held-rule lines for 23->191, 24->192), Tackle 37/193 with MP 100 -> 85 once (both), jump / double jump / land states identical (11-18). Voice, DSS, drawing not judged (no ears / captures). |
| K7 C4 calls on the host | **PASS** | `k7c4: regen userdata: ..., motion_map true, playtime 0`; `k7c4: withdrawn, map cleared` 29.9 s later; mp_regen float (ctrl+88 -> +0x2C) 2.00 at 3 s and 31 s... 2.00 twice before the withdraw, 1.00 after. The standing swing's changed pose (anim 28) was not looked at. |
| G9 name | **PASS** (list) | The lobby character list shows "Nathan Graves" twice (compiled and host, the host last), not Simon. The status/biography pages were not opened. |
| Shot-pool clean close (cotm-enemies shot modules registered, stage09_99 as the host Nathan, quit through the game's own menu: pause > Exit Game > Yes, title, Single Player page, B, B > Yes, Exit Game > Yes) | **PASS** (exit); see crash files | Process gone within 1 s of the last Yes, no new entry in %LOCALAPPDATA%\CrashDumps. |
| Soma frame count read | **PASS** | 425 with frames_proxy. |
| Old save with compiled Nathan | **PARTIAL** | Nathan off -> on: Start notes ("progress kept in its mod's save folder"), save backed up, savedata.dat unchanged (md5 same before and after both starts). Not played as 12 in game; play-time growth not checked. |
| **Crash handler files with host Nathan** | **FAIL (possible)** | Twice `logs\crash_*_1..3.txt`: 09:06:24 about 1.3 s before the host-Nathan run was killed (idle after its timeline) and 09:08:22 while leaving the cat_near stage as host Nathan (pause > Exit Game > Yes). Each time three files: `exception 0xC0000005 at dxgi.dll+0x20E10`, write to guest 0x185702D18 / 0x185702A40 / 0x185702D38 (seat 13's host def words; setState word 85702A40), rsi 828CC8F8. The game kept running and later exited normally. None for compiled Nathan, Alucard, Shanoa, Soma or the Charlotte host. Files in `runner12g3_crash\`. |

Not run: G8 host cards 3-5 (re-seat to 14, compiled Nathan alone, Simon/Soma/Alucard screens), G9 status/biography pages and Japanese, the motion_map pose capture, voices, Nathan played as 12 on the old save.

# Game test results 2026-12-01 08:46-10:00 KST: leech re-check, Charlotte C7, spell shields, glyph list, Nathan, frame counts (runner 12 group 2)

Fresh copy `game_r12` + kit `work\r12_kit` again (tools from the working tree at HEAD 3d3edf4, `tools/hodlib/hodmod.py` still carrying reserve 8's uncommitted edit), DLL k7_retired_proxy md5 e45f9377, built-ins glyphs v7 / familiars v8 / shield-rod v6 (+ cotm-enemies, nathan for the multi-mod env), one ViGEm pad, no mnk mode, driver drv13 (samples HP, MP and penned enemies' HP every ~3 ms). Logs: side-session-notes `local_44920cc0-...\runner12g2_*`. Game, pad, kit and copy removed by PID/path (junctions first); lock released.

| Check | Result | Evidence |
| --- | --- | --- |
| 1. Alucard Shield leech re-check (hpset 50, MP 100, rod X, Alucard Shield 0x8F Y, cast, hold Y 9.5 s; run G1 enemies at +18, -18, +45, -45; run G2 at +-30, +-65, 95) | **FAIL** (strikes never land) | The leech runs: MP falls 1 per ~0.11 s (8 frames) from ~3 s after the cast (80 -> 37 by 13 s). No enemy loses HP after the cast: the -18 (G1) and -30 (G2) enemies take one 36-37 hit at the CAST only; the others never change; HP never rises (only -2 hits by the pinned enemies). Also: the cast-time -36 is probably not a spell hit but Alucard's own rod swing from the X press (the Herald/Iron/... casts hit the nearest enemy for 36 too). Logs `runner12g2_G1.*`, `runner12_...leech...`. |
| 2. Charlotte C7: host with native_off spell,spell_charge (`charhost-charlotte13-nativeoff.hodmod`, seat 13, slot 8 = 0x74D) | **PASS** | Log: `charhost-charlotte13: on the Charlotte host, seat 13, native_off spell,spell_charge`. B, Up+B, crouch B, air B: states only 1/2, 33/6, 7/20, 9/22, 11/28.. (never 23/239..25), MP stays 100. RB standing, D+RB, air RB, RB held 2 s: never 37-39, MP 100. Book: X 23/73 -> 1/77, crouch X 24/74 (twice), air X 16/75; walk, jump, double jump states 3/5/11-18 normal. No crash, no `turned off`, no FATAL. |
| 2b. Control: plain `charhost-charlotte13` | **PASS** | B and Up+B 23/239, crouch B 23/239, MP 100 -> 92; RB 37/258, D+RB 38/259, air RB 39/260, MP drops with each charge. |
| 3. Other spell shields (Alucard, penned enemies +-60, +-150, 300; 8 s apart, MP 100 each) | **PASS** (hits); effects not read | Casts: Herald (alone, 10 MP), Iron, Axe Knight, Dark (`Dark area at (524,714), 854x480`), Medusa, Skull, Fire, Goddess, Shaman, Knight, Leather, each with the right MP. Enemy HP: Iron 5 steps 54-55 apart within 1.4 s (5000 -> 4783 / 4730); Axe Knight 4 more steps of 33-36; Dark hits 3 enemies (about 40-45 each, several); Medusa hits (beams homing: 4 steps of 28-70 on the near and the 150 px enemy); Skull 28-point steps; Fire hit (4394). Not read: Herald/Goddess resistance halving, Leather/Knight/Shaman numbers, notice sprites, the Axe Knight's floor-walking. |
| 4. Shanoa lobby glyph list (old save with Refectio and Arma Custos x1) | **PASS** | Lobby Main Menu > Offensive Gear > B slot list: Arma Custos x1 ("The third head of Cerberus raises STR for 60 s, more at low HP. LV. 1, MP 80"), Ignis x0, Refectio x1. |
| 5. Nathan in a stage (seat 12, id 12, character index 11, flat_en) | **PASS** | Starts, `nathan-dss: character 12 ... whip item 196, cards 1741/1753/1742`; walked, jumped (states 1/5/11/14/16/17/23/26), whip attacks; no crash or FATAL over 20 s. Whip damage on the pinned test enemies not verified (only one far enemy changed, 5000 -> 4966). |
| 6. Refectio heal, damage-free | **PASS** (by sum) | A damage-free run was not needed: summing only the upward HP steps of run A3 over the 20 s after the cast gives exactly +64 (with 14 HP lost separately). |
| 7. Frame count be16 at `*(*(*(player+0x2C)+0x0C)+0x38)` | Soma **425**, Shanoa **338** (as expected); Alucard **386** | Alucard reads 386, not 284, with Familiars on (the mod appends frames to his body file); not read without the mod. |

Not run: C4 effects close-up capture; Herald/Goddess resistance halving; Axe Knight walking and no-floor line; Alucard without Familiars (284).

# Game test results 2026-12-01 08:15-09:20 KST: K7 built-ins without compiled code (runner 12)

DLL `work\behaviour_dev\out\k7_retired_proxy\dxgi.dll` (md5 e45f9377, from 27107d2). Fresh copy `game_r12` + kit `work\r12_kit` (tools from the working tree on top of HEAD 64945c8: `tools/hodlib/hodmod.py` carried reserve 8's uncommitted phase-2 edit; built-in mods glyphs v7, familiars v8, shield-rod v6, plus cotm-enemies v3 and nathan v5 built in the kit, SotN disc + OoE ROM resources taken in the kit). One ViGEm pad (paddaemon, port 47615), no mnk mode; enemies penned (`pen`), HP/MP written by memory. Start env: `HOD_BEHAVIOUR=familiars,glyphs,shield-rod`, `HOD_FEATURES=menu-icons` (+ `card-icon,nathan-dss` with Nathan on); no hub row for refectio, arma-custos, shield-rod or familiars. Drivers were runner 9's drv11 + an `mpw` op (MP = body+8). Logs: side-session-notes `local_44920cc0-...\runner12_*.hodproxy.log`. Game, pad and kit/copy closed or deleted by PID/path; lock released.

| Check | Result | Evidence |
| --- | --- | --- |
| 1. Boot with all built-ins on (`bh_boot` with this DLL; every real run) | **PASS** | bh_boot "BOOT CHECK PASSED", 15 samples, none unresponsive. Real runs: `behaviour: familiars/glyphs/shield-rod loaded`, `3 of 3 mods loaded`, `features: on (behaviour: 37 hooks ... menu-icons: 6 hooks; self-check passed)`; with Nathan: `50 hooked functions`, card-icon and menu-icons both on the same six icon rows, no error. |
| 2.1 Refectio (Shanoa, HP 100, enemies penned) | **PASS** (log); HP rise partly masked | `refectio: cast at level 1: 64.1 HP over 20 ticks` (3 runs). HP 100 -> 150 in 20 s while something unpenned still hit her for about 7 every few seconds (net +50); a damage-free +64 was not captured. |
| 2.2 Arma Custos | **PASS** | `arma-custos: cast at level 1: STR +18.9 now, 60 s` and `buff ended (time)` 59.85 s later (in another run, with Shanoa killed, `buff ended (HP 0)`). STR value differs from runner 9's +17.5 (+21.4 and +18.9 here: depends on her stats, not compared). |
| 3. Shield Rod, Alucard, rod item 0xD3 in X, shield in Y, `hold Y` then `Y+X` | **PASS** (12 of 13 spells; buff blocking as designed) | Fire (50 MP, 50 left); Iron, Axe Knight, Dark (+ `Dark area at (606,714), 854x480`), Medusa, Skull, Goddess, Alucart, Leather, Knight, Shaman each `cast the <name> Shield spell for N MP`. **MP refusal:** MP 5 + Fire: `Fire Shield spell: 50 MP needed, 5 left`. Herald right after Shaman: `not cast (another is still active); no MP spent`. Buff effects (ATK/DEF/INT numbers) not read; only the log. Herald (alone) not cast separately. |
| 3b. Alucard Shield leech | **FAIL (possible)** | Alucard Shield cast ok (`for 20 MP (80 left)`), enemies pinned at +-45, hold Y 8 s: one enemy took 36 HP once (5000 -> 4964) at the cast, no heal of +8 (HP 100 stayed 100, then -2 steps at 7.9, 10.1, 13.5 s), no later enemy HP drop. No compiled reference left, so unknown if a regression. Evidence `runner12_shieldrod_leech_FAIL.*`; coordinator told. |
| 4.1 Familiars Faerie Heal, copies | **PASS** | 1 card: `Faerie cast Heal (level 1)`, HP 60 -> 91; 9 cards: `(level 9)`. A second Heal 4 s after the first did not come (cooldown, not checked). |
| 4.2 Faerie cure, REAL poison (cat_poison, compiled CotM Poison Worm from cotm-enemies v3) | **PASS** | `Faerie on ... 9 card(s)`, then `Faerie cured status 0` nine times, 27.7 s .. 65.6 s (every ~4.7 s). |
| 4.3 Soul Steal (Ghost, 9 cards) | **PASS** | `Ghost on`, `Ghost attack ...: 44 power` every 0.72 s; HP 150 -> 215 in +8/+9 steps as orbs arrive. |
| 4.4 Bat, Demon (9 cards) | **PASS** | Bat attacks 33 power; Demon casts 53 power with elements 100/200/400 in turn. |
| 4.5 Sword Brothers combo (D, D+R, R, U+R, U, D, then a later D+X press; MP 100) | **PASS** | `Sword Brothers cast for 30 MP (70 left)`, `10 sword hits sent, 10 took HP, 0 dropped`; pinned enemies lost 59-190 HP. (Pressing D+X in the same frame as the last D does not cast: the script needs X pressed one frame after the final Down, as written.) |
| 5. Enchanted-row card icon (menu-icons), lobby Main Menu > Offensive Gear (Alucard) | **PASS** | Enchantment Soul list: Bat, Demon, Faerie, Ghost, Sword Card x9, each with the orange card icon beside its description; equipped Faerie Card shows it in the slot panel. Screens m1/L14-L16 (scratchpad, not kept). |
| 6. Nathan (card-icon + nathan-dss on) | **PASS** | Starts as id 12, selectable last in the list; Offensive Gear: Hunter Whip, Card Swap, Mercury (blue card icon), Salamander; both icon features hook the same rows without error. CotM enemies (Poison Worm) started too. In a stage Nathan was not walked this run. |
| 7. OLD SAVE (the Nov 11 save plus Refectio 0x815, Arma Custos 0x816, Shield Rod 0xD3 x1 and the five cards x9 written into the inventory bytes; loader Start run on it) | **PASS** | The loader's remap left savedata.dat byte for byte unchanged (md5 same before and after); item numbers are the old ones (registry: glyph 8/9, weapon 160, souls 119-123). In the lobby: Shield Rod x1 in Alucard's Attack list, five Card x9 in the Enchantment Soul list. Shanoa's glyph list not opened (Refectio/Arma worked by equipment-word write, check 2). |

Not run: Shanoa's lobby glyph list; Nathan in a stage; real Faerie cure with curse/stone; a damage-free Refectio 20 s heal.

# Game test results 2026-12-01 07:45-07:56 KST: own enemy sounds, commit 028dfdb (runner 11)

Clone kit set up first (user's OK in chat for the two downloads): `work\clonekit\wrexxial-v0.6.0`, 227 MB, Wrexxial's v0.6.0 package + toolchain zips (SHA-256 checked), Visual Studio's installed C++ tools (nothing from Microsoft); match same-api. Test enemy: own (from scratch) `asbhr` "R11 Sound Test" (DLL_ASBHR, Spikelet's art), sounds Roar (440 Hz) / Hiss (880 Hz, 0.4 s each), hurt = Roar, death = game 40, shot "spit" with Hiss, script `sound "Roar"; wait 2; sound 12; shoot "spit" speed 3; wait 2`; built for Wrexxial, copied into `work\r6_kit\projects`. Level: flat_en (stage09_99, HoDEditor_09), 3 copies at x 1060/1150/1500 (`move stop`), Alucard. DLL `vtcopy_proxy` (aa37e93b), copy `game_r6`, mods as runner 10 left them. Scripts and logs: runner 11's scratchpad `r11` (mon.py, peek.py, meter1.txt, mon2.txt).

| Check | Result | Evidence |
| --- | --- | --- |
| 1. One load | **PASS** | run 2 (bank lists read at array + 0x1000): at stage start the sound-bank list holds `DLC13:\data\sound\VX_ENEMY_O_ASBHR.xsb` once (with SE_Presets, BGM_1_1, VX_ALUCARD) and the wave-bank list `VX_ENEMY_O_ASBHR.xwb` once; unchanged for 56 s; live requests `*0x82902840` = 0 throughout. (Run 1's monitor read the lists without the +0x1000 and saw nothing: a reader fault, not the game.) |
| 2. Heard | **PASS** (probable: peak meter only, music on) | run 1 Core Audio peak meter of the game (0.1 s): from 7.4 s on, 0.4-0.5 s plateaus every 2.0 s (34 in a row, e.g. 21.5/23.5/25.5/27.5 ... 68.0 s), alternating peak ~0.5 and ~0.37 over the music floor ~0.14: the script's cadence (Roar, then sound 12 + the spit's Hiss). Extra bursts during the X hits (9.9-17.7 s). Hurt Roar and death sound 40 not told apart from the rest; enemy deaths not confirmed (my enemy scan found no objects). |
| 3. Japanese voices | NOT RUN | voice flag 0x8291CB84 = 0 in both runs. |
| 4. Next stage / retry | NOT RUN (partly) | run 2 was a new game start: the bank loaded again. Run 1's stage ended by itself at 07:49:43 (~93 s, modules unregistered, no FATAL); after it the lists hold only presets + BGM (bank unloaded). No same-session restart tried. |
| 5. Own enemy without sounds | NOT RUN | |
| No crash | **PASS** | both runs: no FATAL/critical lines in the game log or hodproxy.log; run 2 still in its stage after 60 s. |

Finding (editor, not the game): the level editor's `ceFromLib` (tools/editor/static/editor.js) gives an own enemy's level entry `own: {name, image_base}` without `shots`, while `enemylib.to_level` (Python) adds them; a level with a library own enemy that shoots then fails to export ("no projectiles yet"). My level used the Python form.

# Game test results 2026-12-01 05:45-07:10 KST: real poison + Faerie cure, Shanoa/Maria/Charlotte hosts (runner 10)

DLC-free flat_en (stage31_99) and cat_poison (stage09_99); DLL `work\behaviour_dev\out\vtcopy_proxy` (md5 aa37e93b), copy `game_r6`, kit `work\r6_kit` (Host12-15 added to the kit's dev_unlock_lib CHARACTERS so play_chapter --character 12/13 works; kit only). Mods rebuilt from HEAD e3ed6ca. One pad daemon (runner 9's, stopped at the end), no mnk mode. Runner 9's scripts (drv11.py = drv10 + `wpos`, `rdw`, `eqd`) are in its scratchpad `r8`.

| Check | Result | Evidence |
| --- | --- | --- |
| Faerie cure with REAL poison (cat_poison: only the Poison Worm, moved to y 1040, Alucard at x ~182, 9 Faerie cards 0x6EC, probe10 logs `hurt` status and has_status poison) | **PASS** | `hurt amount=2.0 elements=0x40 status=0x4000` 22.209 -> `poison changed -> true` 22.362 -> `Faerie cured status 0` 23.077 -> false 23.111; again 23.445 / 23.611 / cured 27.711 (false 27.96), 28.61 hurt + true, cured 32.644 and 37.428. Poison ticks `hurt amount=3.0 status=0x0` each 1.0 s between. Poison tint not captured. Only the SMALL worms poison (the worm drops them only while the player is within |dx| 96 and 0 < dy <= 156 below it; in cat_near the ceiling worm sat 384 px above the floor). |
| Shanoa host seat 13 and 14 (rebuilt charhost-shanoa13, imm16 + art publish) | **PASS** | memory words at the six rvas (0x11700,0x11750,0x119B4,0x11A04,0x11BFC,0x11C48) = 2B0B0097 at 0x85711700.. (seat 13) and 0x85911700.. (seat 14); crouch X (D+X) 9/22 -> 23/109 -> 1/113 (0.42 s) twice at each seat, identical to stock Shanoa (0.40 s). |
| Maria host seat 13 vs stock Maria | **PASS** | sub-weapon B 23/222 and Up+B 23/239 both; beast RB ground 38/234 both, air 39/235 both; equipment slots 8-12 identical (beasts 0x8A7,8A4,8A3,8A5,8A6). Air sub-weapon (240) never cast with my timings in stock or host. |
| Charlotte host C2/C3/C5/C6 vs stock Charlotte | **PASS** | C5 seat 13: 0x857030DC = 85711218, 0x85711218 = 3860000D 4E800020, 0x857030EC = 85715090 (38600001 4E800020); C6 seat 14 (test13 + charlotte13, id 14): 0x859030DC = 85911218, 0x85911218 = 3860000E 4E800020, 0x859030EC = 85915090. C2 spell (slot 8 = 0x74D): B 23/239, Up+B 23/239, crouch X 23/73 then B 23/239 (no 24/25 seen in stock or host). C3 charge: RB ground 37/258, D+RB 37/258, air 39/260 -> 37/258, host = stock. C4: a yellow shot is drawn beside the seat-14 host in a 0.5-scale capture (no close zoom). C7 (native_off spell groups) NOT run (needs a mod that turns them off); C5 package listing / def size / log open lines not checked. |
| Worm kill with a ranged hit (cat_poison, Alucard's slot-8 sub-weapon 0x73C, Up+B under the worm) | **PASS** (probable) | worm HP 6 in `wpos`, enemy list empty after the first throw (state 23 / motion 8); no kill line in the log, no visual capture. |

# Game test results 2026-12-01 06:08-06:20 KST: scripted CotM bombs counted (runner 9, part 4)

| Check | Result | Evidence |
| --- | --- | --- |
| Scripted CotM, cat_near, bomber alive (no familiar), probe10 logging `spawn`/`remove` | **PASS** (bombs) | 9 bomb-class shot handles (type 04) spawned between 10.6 s and 39.3 s of the run, each removed 1.8-2.0 s later (e.g. spawn 10.63 / remove 12.58, 14.00 / 15.83, 18.10 / 19.95 ... 39.30 / 41.15); alive past 40 s, no crash, no FATAL. Worm kill still not observed. |

# Game test results 2026-12-01 05:37-06:05 KST: debug_no_wheel_strikes, scripted CotM GC2 on the module object (runner 9, part 3)

| Check | Result | Evidence |
| --- | --- | --- |
| Sword Brothers with `debug_no_wheel_strikes` (e0a7a2c; key in the kit's settings.json only, removed and package rebuilt after), penned run x3 | wheel strikes off; **one 59-HP drop on the near enemy each run** | log: `debug_no_wheel_strikes: this Sword Brothers wheel makes no strikes`, `0 sword hits sent`. The 59 lands ~7.7 s after the combo's X, long after the wheel ended: not a wheel strike (a Sword familiar attack or Alucard's own swing). Middle and far enemy: no drop. |
| GC2 on the scripted Skeleton Bomber, fields on its MODULE OBJECT (entity +0xF3D8; vtable +0 = the proxy's copy 40BA02F4 as logged) | **PASS** (one deviation) | +0x229 = 1 alive, 0 at death; +0x268.. = 01010101; sensors 12.0, 0, -34.0, -8.0, -14.0, 8.0, -14.0; +0x44A0 = 0x24012, +0x44A4 = 0; sprite (+0x2B8) +0x66 = 1. **+0x1DC = 0x40000029: bit 0x4000 NOT set on the bomber** (the Poison Worm's is 0x40004029); the check note's "bit 0x4000" for the bomber may be wrong. |
| GC2 Cerberus (module object) | **PASS** | layer 0 shown, layers 1-30 hidden through life; at death the same, corpse mask +0x44C4 = 0x1FF. Killed by 9 Ghost cards (HP 300 -> -8). |
| Scripted CotM + Lua Familiars (Ghost) in cat_near, 41.5 s | no crash | Ghost killed the bomber at 4.4 s (before it threw anything I could see) and Cerberus; the worm (ceiling, HP reading 6) not hit. "3 bombs ending" and "worm killed" still not observed (the object table count stays 4096, so bombs can't be counted from it). |

# Game test results 2026-12-01 05:10-05:55 KST: vtcopy proxy, scripted CotM, Lua Brothers from HEAD, poison probe, shot pool (runner 9, part 2)

DLL `work\behaviour_dev\out\vtcopy_proxy` (md5 aa37e93b; the kit's `tools\bin\hodproxy\dxgi.dll` replaced, because the loader copies that one into the game at each start; the old one kept as `work\r6_kit\dxgi.hosts5.r9`). Kit tools refreshed from HEAD 9fe3d47.

| Check | Result | Evidence |
| --- | --- | --- |
| Scripted CotM (`--cotm-scripted`) on vtcopy, cat_near, Alucard | **PASS** (no crash) | alive 92.7 s (and 42-48 s twice), no FATAL/critical; `shot sbomb-bomb (slot 87E00000) gets the shot think thunk (vtable 87E01D88, 356 slots, copied to 40BEC0F0)`, also `cerbs-orb` and `cerbs-shot` with 356 slots; think thunks for pworm/sbomb/cerbs. Start after the off/on switch worked without editing the registry (8836b50). Cerberus took damage (300 -> 252). **Not seen:** 3 bombs ending, a worm killed (writing HP 0 into +0x98 does not kill: dead byte +0x17 stays 0). |
| GC2 memory reads on a live Skeleton Bomber | partial | only +0x229 = 1 reads as expected from the entity base; the other offsets (+0x1DC bit 0x4000, +0x23C.., +0x44A0, sprite +0x66) read pointers/zeros: the note's offsets are for another object. |
| Lua Sword Brothers from HEAD (d81b2fa), penned run x3 | near enemy **9 / 680, 9 / 680, 10 / 740** HP; middle **3 / 292** x3 | compiled: near 8 / 621, middle 3 / 292. One extra 59-HP hit on the near enemy (first and last strike both land); per-hit damage identical; no one-hit shortfall left. |
| Poison probe (probe9 mod, cat_near, no Faerie, standing at x 624 for 35 s) | hits carry **no poison** | `hurt` status bits 0x0 on all 8 hits (5 at 24.0 s with elements 0x20, then 20 each ~1.23 s); `has_status` poison/curse/stone false in 65 of 65 samples, never nil; no poison tint in the 0.5-scale capture. (The source of the 20-damage hits not logged.) |
| Added shot pool check (zz_shot_pool test mod, vtcopy, enemy DLL_ZzTst) | **PASS** (steps 1-4 except a clean close) | status OK, `modules.txt` has `module dll/shot/dllshotzztest.dll|...|0x86F00000`, module file present; `hodproxy.log` registers `dll/shot/dllshotzztest.dll` and `dll/enemy/dll_zztst.dll`, no refused/clone slot/pool full lines; level exported with the mod enemy, game alive 63 s, the bat flew (x 1000 -> 543). Closed with the kit's kill (by PID), so the clean-close step was not tested. |

# Game test results 2026-12-01 04:33-05:15 KST: seat 14 hosts, Familiars soul steal/cure, Sword Brothers, Arma Custos, K7 C2 (runner 9)

Copy `recomps\wrexxial\game_r6` + kit `work\r6_kit` (DLL `hosts5_proxy`, md5 5a07931a), K7 copy `game_bhproof`. Kit fix: the kit's `item_slots.json` held the scripted-CotM uuids at soul 116-118 / spell 26, which clash with the seeds ("soul 116 is given twice": no start worked); those four entries were removed (backup `item_slots.json.runner9_backup`), compiled cotm-enemies rebuilt in the kit, left ON. Tools in my scratchpad (`drv9.py`/`drv10.py` add `inv`, `pen`, enemy HP logging).

| Check | Result | Evidence |
| --- | --- | --- |
| Maria host seat 14 (test13 = id 13, Maria = id 14, flat_en) | **PASS** | X 23/73 for 0.30 s (stock 0.30); crouch X 24/74 -> 8/21 -> 9/22; air X 16/75, 23/73 on landing; only `_idx/_uv` fallbacks fail for `chost14\p_ch14`. |
| Charlotte host seat 14 | **PASS** | X 23/73 -> 1/77 (0.59 s), crouch 24/74 -> 8/78 -> 9/22, air 16/75 -> 17/35 (same as seat 13). |
| Shanoa host seat 14 | **PASS** (core) | X 23/109 -> 1/113 (0.42 s), air 16/111 -> 17/35; `p_wp0b.opd` in the package (only `_idx/_uv` fallbacks fail). Crouch X, memory words 2B0B0097 and C5 vtable reads not captured. |
| Familiars Lua: soul steal (Ghost, 9 cards by inventory byte, free enemies) | **PASS** (HP only) | `Ghost on ... 9 card(s)`, `Ghost attack: 44 power`; HP 86 -> 87 -> 95 -> 88 (+8 = ghost_steal_max). No orb/green number captured, no dedicated log line. |
| Familiars Lua: Faerie Heal | **PASS** | `Faerie cast Heal (level 9)`, HP 63 -> 94. |
| Familiars Lua: Faerie cure | **FAIL** | Catacombs level (compiled cotm + Lua familiars), Alucard beside the Poison Worm, 9 Faerie cards: HP -18 every 1.25 s from 12.3 s to 29.6 s (300 -> 40), no `Faerie cured status` line, one Heal at proxy 45.4. Status itself not read. Log + samples in the coordinator's notes folder (`runner9_familiars_cure_hodproxy.log`, `runner9_cu3_samples.txt`). |
| Sword Brothers controlled re-run (3 enemies pinned at +120 axe_am, +250 ya_skl, -400 eye, HP 5000, enemy +0x98 read each ~4 ms, 9 Sword cards) | **no G10** (Lua within ~1 hit) | Compiled x3 (identical): axe_am 8 hits / 621 HP, ya_skl 3 / 292, eye 0 (once 1 / 65). Lua x3: axe_am 7 / 541, 7 / 562, 7 / 541; ya_skl 2 / 195, 3 / 292; eye 1 / 65 once. Per-hit damage identical. Both several hits per enemy; Lua varies by about one hit. |
| K7 C1 Arma Custos, compiled glyphs (Arma in slot 8 = 0x816, HP 150 of 300, B) | **PASS** | `arma-custos: cast at level 1: STR +17.5 now, 60 s`. Slot 12 is not a cast slot for B/Y/X/RB/LB/LT/RT/RS (nothing happens; U+B only cast the slot-8 glyph). |
| K7 C1 Arma Custos, package `glyphs-behaviour` (slot 8 = 0x818) | **PASS** | same line `cast at level 1: STR +17.5 now, 60 s`, `buff ended (time)` 59.9 s later. |
| K7 C2 Shield Rod casts, Fire Shield (0x96 in Y, rod in X, hold Y then Y+X), compiled vs package | **PASS** | both: `shield-rod: cast the Fire Shield spell for 50 MP (50 left)`; compiled second cast `(11 left)`. Other shields, MP-refused case, buffs, leech: not run. |

# Game test results 2026-12-01 03:43- KST: seat-14 Soma, held spin, shot pool/GC1, Familiars Lua (runner 8)

Copy `recomps\wrexxial\game_r6` + kit `work\r6_kit` (kit tools refreshed from HEAD 4b07291, dev_unlock_lib.py kept). DLL `work\behaviour_dev\out\heldfix3_proxy` (md5 a13dbcba) for the seat-14 run, then `heldfix3b_proxy` (md5 232eafe5, 2d0d7cf: the checks file's newer DLL) for everything else. Mods built in the kit (charhost test13/soma13, nathan `--nathan-host`, cotm-enemies, familiars `--familiars-lua`). One ViGEm pad (paddaemon). Scripts: runner 8 scratchpad `...\917c7e8f-...\scratchpad\r8`.

| Check | Result | Evidence |
| --- | --- | --- |
| Seat-14 Soma swing (a82824c), both charhost mods on, Soma = id 14 | **PASS** | packages: test13 `chost13\p_ch13.opd`, soma `ch14\p_ch14.opd`, def +0x7C `ch14/p_ch14`, no `p_body.opd`. X: state 23 motion 145 for 1.13 s; Y: 23/145 1.12 s; crouch X: 24/146 1.11 s. Runtime log: only `p_ch13`/`p_ch14` `_idx.dds/_uv.uvb` fallbacks (opd opened), no `D:\...\ch14` line. Not seen: the 1.13 s idle loop (idle t568 climbs to 2.2 s without wrapping); memory word 0x8590309C not read. |
| Boot check heldfix3b | **PASS** | alive 40 s, 13/13 responding, WANT lines, marks `hodshotmodules cotm, 2, 3, hodshotpool 32`. |
| Held whip spin, host Nathan seat 13 | **PASS** | stand: state 23 motion 187 (0.6 s) then 191 held until X released (2.54 -> 4.52 s); crouch: 24/188 then 192 until release. Log: `seat 13: held rules: 2, setState word 85702A40 -> thunk 828CC8FC (read back 828CC8FC, stock 85714690)`, thunk's first call at the first swing, no `WRITE DID NOT LAND`, no `could not be written`. |
| Shot pool GC1 (Catacombs + cotm-enemies) | **PASS** | seven `dll/shot/dllshot*.dll` and three enemy modules registered; no `refused line`, `offered by two different lines`, `clone slot`; player HP 300 -> 291 in 20 s. Spit/Worm soul not individually seen. |
| GC2 (A2 field lines) | **NOT JUDGED** | no `its think ...` lines (nothing logged for the enemy templates); that run had HOD_BEHAVIOUR empty (cotm-enemies compiled path), so the template path was probably not exercised; no memory reads on a Skeleton Bomber object. |
| Familiars Lua: load (check 2) | **PASS** | `familiars: cards 1771 1770 1772 1773 1774 (ghost, bat, faerie, demon, sword); 76 Faerie steps`. |
| Familiars Lua: Ghost / Bat / Demon (cards written into equipment word 13 = E+52, raw item id) | **PASS** (log) | `Ghost on for player 0 (local), 1 card(s)`, `Ghost attack ...: 12 power`; `Bat attack: 9 power, element 0`; `Demon attack: 16 power, element 100/200/400`; a green orb beside Alucard in the capture (small, not judged closely). Hurt-box skip line for one part. |
| Familiars Lua: Sword, Faerie | partial | `Sword on` / `Faerie on` logged; no sword attack line in 9 s (enemies probably dead); Faerie heal/cure not tested (full HP). Sword Brothers, soul steal, G5 copies, budget: NOT RUN. |
| Familiars Lua: Sword Brothers (combo down, down-fwd, fwd, up-fwd, up, down, X; pad holds 120 ms each; flat_en level with enemies), compiled vs Lua | **PASS** (numbers differ) | both: `Sword on`, `Sword Brothers cast for 30 MP (70 left)`. Compiled: `27 sword hits sent, 3 took HP, 0 dropped`. Lua: `7 sword hits sent, 4 took HP, 0 dropped` (G10 question: Lua sends fewer hits; enemies/timing not identical between runs). The second combo (Y) logged no cast in either run. |
| Familiars Lua: Faerie heal (card 0x6EC, HP written to 60 of 300) | **PASS** | `Faerie on`, `Faerie cast Heal (level 1)` 0.9 s after the write; no "no Heal object" fallback line; HP 52 -> 83 next second. Cure and soul steal: NOT RUN. |
| Shanoa host re-check (e3ed6ca: weapon index patch + art publish), seat 13, flat_en level | **PASS** (partial) | package `data\opd\weapon\wp\` holds `p_wp0b.opd`, `f_rap0b.csr`, `c_rap0b.col`; X 23/109 for 0.4 s, Y 23/115, crouch X 24/110; no FAILED line for `p_wp0b`/`rap0b`. Not read: memory words 2B0B0097, air X 111/117 (enemies hit the player in that level), art look. |
| K7 C1 Glyphs re-check after the claim fix | **PASS** (Refectio) | `refectio: cast at level 1: 64.1 HP over 20 ticks`, HP 100 -> 164 over 20 s (same as compiled). Arma Custos not triggered: slot 12 = 0x818 written, buttons Y, X, RB did nothing (cast button unknown). |
| GC2 / scripted CotM (`--cotm-scripted`, 5e4f7ce), Catacombs as Alucard | **FAIL (game crash)** | twice, ~6-7 s after the player appears: `[critical] FATAL Call to invalid or unregistered function at guest address 0x00000000`. Before it: `cotm-enemies: 10 enemies and shots declared, 21 field lines (hodfields 1)`, think thunks for pworm/sbomb/cerbs, `sbomb-bomb shot think thunk`, no `think is at`/`code is not template` line. The compiled build on the same level did not crash. Loader note: `soul 116 is given twice`. Logs in the coordinator's notes folder (`runner8_cs1_hodproxy.log`, `runner8_cs_crash_runtime_tail.log`). |
| Boots B3b (a13e805: a second pickup refreshes the 10 s), Speed Boots at x740 and x1500 | **PASS** | walking right: 181 px/s from 1.9 s and still 181 px/s at 12.0-12.9 s (unrefreshed it would end ~11.6 s); the wall at x 2798 hid the real end; `first pickup`, no error lines. (An earlier pair at x740/800, 0.3 s apart, ended at ~11.8 s as expected.) |
| Own enemy sounds (own-sounds-game-check.md) | **NOT RUN (blocked)** | needs an own enemy built in the Enemy Maker; the kit's clone building is not set up (`kit_plan` ready false: no `work\clonekit\wrexxial-v0.6.0`; setup downloads Wrexxial's package + MSVC). `projects/zz_test_snd.json` (untracked) has no built module; its WAVs `snd_zzsnd_1/2.wav` were missing (made two sine tones into the kit's projects/assets). Asked the coordinator. |
| K7 C1 Glyphs, side by side (`bh_proof.py` game_bhproof, k7_pkg.py) | **FAIL** (behaviour package) | compiled: Shanoa slot 8 = 0x815, pad B: cast 23/73 0.6 s, `refectio: cast at level 1: 64.1 HP over 20 ticks`, HP 100 -> 164 in 20 ticks. Package `glyphs-behaviour` (ids 2071/2072, slot 8 = 0x817): same cast animation, HP stays 100 for 25 s; log has `glyphs-behaviour loaded (Lua yes, 0 WebAssembly, 2 data)`, `behaviour-art: art ... p_rfx00.opd (106 frames)`, `no art (p_acx00.opd is not there)`, no error/panic/budget/`turned off` line. Log tail + samples in the coordinator's notes folder (`runner8_k7_glyphs_*`). Arma Custos not run. |
| K7 C2 Shield Rod, side by side | partial **PASS** | compiled and package both log `rod item 211 (weapon 160); 139640 quads, 29650 ticks, 158 children, 241 sounds`; sound bank `SE_SHIELDROD.xsb` queued in both; package: no `turned off`/budget/panic, spells.bin 9127 KB loaded. Casts (needs a spell shield equipped: item id not known to me), MP, ATK, buffs, leech: NOT RUN. |
| (DLL from here: `hosts5_proxy` md5 5a07931a, all fixes + A5 + five host templates) | | |
| Boots aura B7 palette probe, psweep mod (`hod.body_override palette = N`, N = 0..18, 1 s each, Soma, 18 frames at 1 s) | **PASS** (palette fix works) | a different costume colour per N: pink, green, red, blue, orange, dark/near black (several seconds in the 6-9 range), silver, bright green, silver-blue ...; no error line, no crash. (Mapping second -> N is approximate: no per-frame marker.) |
| Speed Boots aura (collision-shapes level, Soma, 20 frames at 0.2 s) | **PASS** (alternates) | the body alternates between its normal blue-grey and a pink-red every 0.2-0.4 s while the boost runs; the "Speed Boots" popup shows; which palette number the red is was not read. |
| A5 GC3 regression, host Nathan, hold X 2 s | **PASS** | 23/187 then 191 held (3.145 -> 4.53 s) until release, then state 1; ctrl+612 cycles 0/1/2 during the spin (written by the game, no forced 2/3); log `held rules: 2, setState word 85702A40 -> thunk 828CC8FC (read back 828CC8FC)`, no `WRITE DID NOT LAND`, no `phase` refusal. |
| Maria host seat 13 (alone), vs stock Maria in the same stage | **PASS** (core) | X 23/73 0.32 s (stock 0.30), crouch X 24/74 -> 8/21 -> 9/22 (same as stock), air X 16/75 then 23/73 on landing (same as stock); body drawn (red/orange at close zoom, `chost13/p_ch13.opd`; only the `_idx.dds/_uv.uvb` fallbacks fail); `charhost-maria13: on the Maria host, seat 13`. Not run: walk/jump compare, sub-weapon, beast, id memory reads, seat 14, M7-M11. |
| Charlotte host seat 13 (alone), vs stock Charlotte | **PASS** (core) | identical state/motion sequence and timings to stock for X (23/73 -> 1/77), crouch X (24/74, 8/78, 9/22), air X (16/75, 17/35). Not run: C2-C4 (spells), C5 memory reads, C6 seat 14, C7. |
| Shanoa host seat 13 (alone), vs stock Shanoa | **PASS** (core, known gaps not judged) | identical sequence to stock: X 23/109 -> 1/113 (0.4 s), crouch 24/110 -> 8/114, air 16/111 -> 17/35. Weapon pose and weapon art (`DLC14:\...\wp\p_wp0b` fallbacks only) not looked at closely. |

# Game test results 2026-12-01 03:20- KST: held-spin cause, boots B3/B5/B7 (runner 7)

Copy `recomps\wrexxial\game_r6` + kit `work\r6_kit` of runner 6, DLL `g6_g8_proxy` (md5 5bddb7a8), host Nathan seat 13 and
the kit's collision-shapes mod (boots). One ViGEm pad (paddaemon). Scripts and logs: the session scratchpad `...\ba17df36-...\scratchpad\r7`
(drv.py has the extra P lines; psweep mod in gdata\behaviour\psweep).

| Check | Result | Evidence |
| --- | --- | --- |
| Held-spin cause (memory reads, host Nathan seat 13, hold X 2 s) | **CAUSE CONFIRMED** | ctrl+0 = 857028E8; the setState word at 85702A40 reads **85714690 (stock)** the whole time (before, during and after the swing) although the install line says thunk 828CC8FC; state-23 object vtable 85702D68; ctrl vtable entry 144 = 85711150, first instruction 3860000D; ctrl+556 = 1; input word 0x20 bit set while X held. Unpatched: 23/187 for 0.62 s, then state 1 with X held. |
| Same, after writing 828CC8FC into 85702A40 (VirtualProtectEx first: the page is read-only) | **PASS (spins)** | hold X 2 s: state 23 for 2.0 s, motion 187 then 191 (153 / 350 samples), ctrl+612 toggles 1/2 per loop, state 1 when X is let go. So the thunk works once installed; the word is never set (or reset) in the real run. |
| B3 second pair while on | **PASS** | speed pair at x740/800 both eaten (popup twice); 90 -> 180 px/s from 5.3 s; ~87 px/s again at 12.2 s (first pickup ~2.3 s + 10 s, not extended). Jump pair afterwards works: `vy -279.2 -> -399.4 (k 1.41)`, rise 146 px (stock 75). |
| B5 chest holding Jump Boots | **PASS** | `first pickup` fires, `jump of player 0 ... vy -281.7 -> -401.9 (k 1.41)`, rise 147 px; equipment record E+56 (consumable slot) empty: nothing in the inventory. |
| B7 aura palette | **FAIL (no visible effect)** | `hod.body_override(p, {palette=N})` N = 0..18, 1 s each, player at 280x100 crop: mean player colour constant (133-138/121-125/127-130); the same in the first 1.6 s of the Speed Boots aura (palette 2); returning {palette=k} from a `draw_body` handler (palette arg 0): no change either. No Lua error in hodproxy.log. |
| Shield Rod v5, chest (shield-rod mod on, SotN CHD extracted into its resources in the kit) | **FAIL / unclear (reported, no diagnosis)** | log `shield-rod: rod item 211 (weapon 160); 139640 quads ...`, 14 hooks 2 thunks, redirects 63 files. Flat level, two treasureBox (style 2): ref 0x000300A0 (rod, weapon index 160) -> popup "2000G"; ref 0x00030069 (Leather Shield in the editor index) -> popup "Cinquedea". No rod item reached, so equip/attack not run. The editor's item index (kit server /api/index) lists no mod item for the rod. |
| Held spin on a2_held_proxy (44f7142c), host Nathan seat 13 | **FAIL** | 23/187 for 162 samples, never 191. Log: `setState word 85702A40 -> thunk 828CC8FC (read back 85714690, stock 85714690)`, then `reads 85714690 (stock), not thunk 828CC8FC: re-installed (read back 85714690; N time(s) ...)` N = 1, 2, 4 ... 512: the proxy's write never lands (the page is read-only; my external write after VirtualProtectEx did). No `neither thunk`, no first-call or exit lines. |
| Familiars Lua package, own enemy sounds, older owed items, K7 side-by-side | NOT RUN | stopped at a clean point (session long); the kit's tools lack `--familiars-lua` (copy from HEAD first). |

# Game test results 2026-12-01 02:55-03:30 KST: g6_g8 proxy (58dcd25): boot, held spin, seat-14 Soma, Catacombs, Familiars engine calls, Boots (runner 6)

Copy `recomps\wrexxial\game_r6` + kit `work\r6_kit` (junctions: library, toolchain, external, HarmonyRecomp, rexglue-sdk,
work\cvhdmods_dl; kit-only patch: dev_unlock_lib CHARACTERS + "Nathan", "Nathan host", "Seat14"). DLL
`work\behaviour_dev\out\g6_g8_proxy\dxgi.dll` (md5 5bddb7a8) for every run. Mods built in the kit only (nathan v6
`--nathan-host`, collision-shapes `--jump-boots --speed-boots` with kinds, charhost test13/soma13). One ViGEm pad
(paddaemon). The game, editor server (8895) and pad are closed; the copy and kit are left in place for the next runner;
lock released. Scripts, logs, captures: side-session-notes `local_876cf27e-...\runner6_logs\`.

| Check | Result | Evidence |
| --- | --- | --- |
| Boot check (g6_g8) | **PASS** | alive 40 s, 13/13 responding, all WANT lines; `hodshotmodules cotm, hodshotmodules 2`; `hodkinds 1` is in the DLL (log shows no line). |
| Held whip spin, host Nathan seat 13 | **FAIL** | install lines present (`2 held rule(s) (23 -> 191, 24 -> 192)`; `seat 13: held rules: 2, setState word 85702A40 -> thunk 828CC8FC (stock 85714690)`), no `held rule N: setState` line. Hold X 2 s: state 23 motion 187 for 0.62 s, then state 1 with X held; no 191. Crouch (D then D+X): 7/20, 8/21, 24/188 0.62 s, 8/21; no 192. Same as runner 5. |
| Seat-14 Soma swing (B2) | **FAIL** | both charhost mods on, Soma = id 14: X, Y, crouch X = state 23/24 motion 145/146 for 0.01-0.02 s (expect 1.1 s); idle t568 never loops. Runtime log: FAILED opens `DLC14:\...\chost13\p_body.opd`, `D:\...\ch14\p_ch14.opd`, `DLC15:\...\p_wp08_idx.dds/_uv.uvb` (may be root-search misses). |
| Simon host seat 13 alone (A) | **PASS** swings | stand X state 23/187 0.33 s, crouch 24/188 0.34 s, air 16/189 0.30 s. Chain art and an enemy hit not judged. |
| Catacombs (GC1 part) | **PASS** partly | `zz_test_catacombs` + cotm-enemies: seven `dll/shot/dllshot*.dll` and three enemy modules registered, no `modules: refused line`; Cerberus alive, player HP 303 -> 300 (15.5 s) -> 297 (19.1 s) with enemies moved to x 450-900; source of the hits not identified, Worm soul / Cerberus spit not seen. |
| G1 body_sprite draw | likely **PASS** | test mod (runner6_logs\gprobe_mod): translucent copy of Alucard's pose drawn right of the body (gpb_z.png, overlapping at +40 px); `p.character` = 2. Not judged: frame 65535. |
| G3 enemy_boxes | **PASS** | 4 enemies: count 1 -> 4 as they come in, rect boxes 8-34 px wide following the enemies, `part` stable per enemy per second, guard false. |
| G5 owned | partial | `hod.owned(p, "consumable", 0)` = 0 (Alucard has no Potion); not compared after a purchase. |
| G6 has_status | partial | false, no poison source; cure_status not run. |
| G7 cast_skill spell 2 | **PASS** (no crash) | returned a handle on a stage with no Charlotte; nothing logged wrong. Heal object not seen. |
| G8 soul_orb / exists | **PASS** | orb handle returned, `exists` true for 1.4 s, false from 1.5 s. |
| A4 skill_power(spell, 2, 0) | **PASS** | -31.09 (negative). |
| G11 targeted strike | inconclusive | 14-28 strikes made, none nil; hit events with a strike argument: 0 (the probe counted only those; no enemy HP read). |
| Jump Boots pickup (B1) | **PASS** | `first pickup`, `jump ... vy -279.9 -> -400.0 (k 1.41)` twice while on, stock jump after ~10 s; popup "Jump Boots" with icon shown. |
| Speed Boots pickup (B2), both together (B4) | **PASS** | walk 88 px/s -> 172-180 px/s after the touch at x 900, jump boosted at the same time, stock again 10 s later (86 px/s). Speed popup not captured. |
| B3 second pair, B5 chest, B7 aura palettes | NOT RUN / not judged | aura captures missed the player (framing); no palette numbers to report. |
| Familiars Lua package, own sounds, Shield Rod v5, older owed items, K7 | NOT RUN | stopped at a clean point because the session got long. |

# Game test results 2026-11-30 22:02-22:35 KST: motionend proxy, double jump, host Nathan, Jump Boots P2, shop, host cards (runner 5, slot 2)

Copy `recomps\wrexxial\game_r5` + kit `work\r5_kit`, made again (same setup as runner 5's first slot; kit tools brought up
to HEAD 315c991/3e54498 for the host checks; kit-only patch: play_chapter/dev_unlock_lib accept character 12 = id 13).
DLL `work\behaviour_dev\out\motionend_proxy\dxgi.dll` (md5 03c97fd6, fd43cd0). One ViGEm pad for the slot
(paddaemon.py). Menus driven from screenshots: lobby equipment = **Main Menu**; leave a stage = Start -> Exit Game ->
**mouse-click Yes** on the confirm box (pad A doesn't answer it) -> title. Mods built in the kit only (nathan v6
`--nathan-host`, charhost-test13, collision-shapes `--jump-boots`, a shop test mod). Game, editor server (8895) and pad
closed by PID; kit and copy deleted; lock released. Stopped on the user's word. Logs: side-session-notes
`local_876cf27e-...\runner5_logs\`.

| Check | Result | Evidence |
| --- | --- | --- |
| Boot check, motionend 03c97fd6 | **PASS** | alive 40 s, 13/13 responding, all WANT lines; `features: rows of behaviour: player update 8244FFF8, module update (speed, jump) 82447D40, ...`, no "off". |
| Regression S1/J1/attack_speed | **PASS** | walk 174-181 px/s at speed 2 (90 stock); ground jump 115.2 px (74.9); whip state 23 0.12 s, sprite+32 2.0. |
| Double jump at jump 1.25 (flat level, headroom) | **PASS** | rise above take-off 43.7/43.9 px stock, 62.1/61.4 px at k 1.25 (x1.41); state 12 0.40 -> 0.48 s, ends with vy +17..+20; `jump of player 0 (state 12, +36): vy -195.5 -> -246.2 (k 1.25)`. (The earlier stage00_00 FAIL was the corridor ceiling: Opus diagnosis.) |
| h5b named motion (charhost-test13, seat 13) | **PASS** | one `enter from=1 motion=193` per push, `update n=10 motion=193`, `update n=30 leaving`, `exit to=1`; 8 pushes 4 s apart; state 37 for 0.50 s, +56 px, x stops after; a push off a ledge logged one `exit to=15`. |
| Host Nathan Tackle (nathan v6, seat 13) | **PASS** | clean Tackle: state 37 1.08 s, dash +238 px, back to 1 by itself, input works after; two Tackles hit mid-dash: one knockback (26) each, then normal. |
| Held whip spin (315c991 held rules) | **FAIL** | hold X 2 s: 23/187 for 0.63 s (as a tap), then 1/2 with X held; no motion 191. Crouch + X held: stand swing, then crouch 7/20 -> 8/21; no 24/192. Loaded characters.json has both held rules; hodproxy.log has no held-rule line. |
| Host files C (host Nathan visible) | **PASS** (C1, C4), C3 likely, C2 not judged | chost13\ 84 files + wp\ 9 Simon files, no chost\ left; body drawn at close zoom (hn_view.png); swing shows a whip arc; no NtCreateFile FAILED for chost13/nath/wpa. |
| Jump Boots P2 (next stage) | **PASS** | boosted 138.6 px in the test stage; after Exit Game and a new stage (Simon, chapter 1): 74.9 / 75.0, no jump line. (Boots since changed to instant pickups, 3e54498.) |
| Shop 1: mod consumable sold | **PASS** listing | "Shop Pot" first in the Item tab at 120, its name and text; buying not tried (0 gold). |
| Shop 2: mod weapon by mask | **PASS** | "Shop Blade" (copy of base row 4 Battle Axe, mask 1) at 1000 for Soma; absent for Alucard. |
| Shop 3: not sold without the key | **PASS** | "Unsold Blade" (same row, no shop key) never listed. Placeholder-slot part, checks 4-6: not run. |
| Host cards 1 (Main Menu > Offensive Gear, host Nathan seat 13) | **PASS** partly | RB row "Mercury" and the Enchanted row "Salamander" pre-equipped; RB list ("Personal Skill") shows only Mercury, Enchanted list ("Enchantment Soul") only Salamander, with the card icon. The save owns no other cards, so the 10-card lists weren't seen. The page shows Simon's name (known) and a Soma-like portrait. |
| Host cards 2 (stage-start keep) | **PASS** | in the stage: equipment word 12 = 0x6CD, word 13 = 0x6CE. |
| Host cards 3-5, host files A/B, modloader rows A, M5 5, test13 rest, Soma, Shield Rod, bench, CotM souls/Orb | NOT RUN | stopped (user). |

# Game test results 2026-11-30 21:24-21:59 KST: speedfix proxy boot, S1/J1 re-run, S3, C3, Jump Boots P1/U1 (runner 5)

Copy `recomps\wrexxial\game_r5` (assets and HoD Editor Files junctioned) + kit `work\r5_kit` (tools copied, its
paths.json on the copy; library, HarmonyRecomp, rexglue-sdk, work\cvhdmods_dl junctioned; the DLL under test also at the
kit's `tools\bin\hodproxy\dxgi.dll`). DLL `work\behaviour_dev\out\speedfix_proxy\dxgi.dll` (md5 af223413) for every run.
Starts: `play_chapter --launch` (no mnk mode) after `gamepaths.keep_listed` (without it the first start prunes the
exported HoDEditor_31). Test levels exported through the kit editor (stage31_99). **Pad: one ViGEm pad per slot**
(paddaemon.py, plugged before the first start and never re-plugged; the driver sends it button states). The first
probe walks after the stage start still don't move the player (~4-6 s), so the game ignores early input; re-plugging
was never the fix. **Item button on the 360 build: hold LT, press RT** (RT alone opens chests). Mods built in the kit
only (ELEF `--jump-boots`). Games, editor server (8895) and pad closed by PID; kit and copy deleted; lock taken and
released. Scripts, logs and captures: side-session-notes `local_876cf27e-...\runner5_logs\`.

| Check | Result | Evidence |
| --- | --- | --- |
| Boot check, speedfix af223413 | **PASS** | alive 40 s, 13/13 responding; engine api 1, self-check passed; `features: on (behaviour: 27 hooks ...)` (26 on items_proxy; the log doesn't name hub rows), no "off". |
| S1 speed 2 (Simon, stage00_00) | **PASS** | walk R 90.7 -> 180.5 px/s, L -92.1 -> -179.9. |
| J1 jump 1.25 | **PASS** | held-A peak 74.9 -> 115.2 px; `jump of player 0 (state 11, +28): vy -281.5 -> -354.0 (k 1.25)`. |
| J1 double jump | **FAIL** | state 16 -> 12 peak 46.0 before, 43.0 after; no `+36` jump line. Same with Jump Boots (43.4 / 46.6 px). |
| attack_speed with this DLL | **PASS** | whip state 23 0.12-0.14 s, sprite+32 2.0 while attacking. |
| S3 water and slope (test level: 0x08 pool, 0x41 45-degree hill) | **PASS** | water walk 44.6 -> 89.2 px/s (slowdowns multiply); slope 62.7 -> 124.9 px/s, no stall, y follows the hill 736 -> 611 to the plateau; dry 89.1 -> 178.2. |
| S3 jump in water | note | not scaled: peak 111.9 (k 1) vs 111.3 (k 1.25), no jump line. |
| C3 Simon state 53 | NOT REACHED | X/Y standing, up, crouch, air, after a backdash, repeated: states 23/33/8/16 only; Y does nothing with the default equipment (53 needs ctrl entry 42's condition, not known). |
| C7, H1 | NOT RUN | C7 needs a weapon with a 1-tick hit frame and a penned enemy (not set up); H1 needs a host with a `motions` speed entry. |
| Jump Boots: boot with ELEF v6 `--jump-boots` | **PASS** | collision-shapes loaded (1 data), `features: on (behaviour: 34 hooks ...)`, no "off". |
| P1 field pickup (setItem, two pairs) | **PASS** | `first pickup` + `first item_use`; held jump 75.0 -> 138.5 px, `jump of player 0 ... vy -279.9 -> -400.1 (k 1.41)`; second pair: 140.2 (no change). |
| Chest (treasureBox type 2, boots 0x000D0040) | **PASS** | RT opens it, `first pickup`, no boost (goes to the inventory, as the script says). It did not fill the equipped consumable slot (E word 14 stayed 0). |
| U1 use from the slot | **PASS** | slot written by memory (E+56 = global id 0x951 from the loader's items.json, E+76 count); hold LT + RT: `first item_use`, held jump 74.9 -> 140.0, count -1. Second use with the boost on: refused, count kept. |
| P2 next stage, shop items, host cards, modloader rows, M5 check 5, test13 rest, Soma, Shield Rod fight, bench | NOT RUN | handed back (coordinator session gone; runner stopped at a clean point). |

# Game test results 2026-11-30 20:32-21:20 KST: items proxy boot, speed/jump/attack speed, item events, charhost R1-R3, H5 part 2 motion, H6 host Nathan (runner 4)

Copy `recomps\wrexxial\game_r4` (assets and HoD Editor Files junctioned) + kit `work\r4_kit` (tools copied 20:32, its
paths.json on the copy; library, HarmonyRecomp, rexglue-sdk, work\cvhdmods_dl junctioned; the DLL under test also put
at the kit's `tools\bin\hodproxy\dxgi.dll`, since Play's fast start replaces the copy's dxgi.dll with that one). DLL
`work\behaviour_dev\out\items_proxy\dxgi.dll` (md5 384f3ca6) for every run. Starts: `play_chapter --launch` (no mnk
mode) with the kit Mod Loader's `start_setup` env run in-process; ViGEm pad (py -3.12) + memory log every ~4 ms. Test
mod builds (ELEF `--jump-boots`, nathan `--nathan-host`, charhost-test13 / soma13) made in the kit only, never in the
checkout. Games closed by PID, editor server (8891) stopped by PID, kit and copy deleted, lock taken and released.
Logs, scripts and captures: side-session-notes `local_876cf27e-...\runner4_logs\`.

| Check | Result | Evidence |
| --- | --- | --- |
| Boot check, items_proxy 384f3ca6 | **PASS** | alive 40 s, 13/13 responding; `engine api 1 (Lua 5.4.9, wasm3 28ecb9af)`, `self-check passed (Lua ok, WebAssembly ok)`, demo mod loaded. bh_boot.py prints FAILED only because its expected "event hooks ... player update ok" now reads "update ok (the player update: the hub's "behaviour")". |
| C1/C2 attack_speed 2 | **PASS** | Simon whip state 23 0.31 -> 0.14 s, sub-weapon 0.25 -> 0.13, crouch 0.33 -> 0.18; body sprite+32 = 2.0 only while attacking. |
| C4 no leak | **PASS** | sprite+32 1.0 while walking/jumping at k = 2. |
| C6 other characters | **PASS** | Soma X/Y 1.08 -> 0.52 s, B 0.61 -> 0.29; Alucard X 0.39 -> 0.19, B 1.27 -> 0.63; Charlotte X 0.53 -> 0.27, B 0.43 -> 0.19 (ctrl+608 0/1/2). |
| S1 speed 2 | **FAIL** | walk 90 px/s before and after on Simon, Soma, Alucard, Charlotte. |
| J1 jump 1.25 | **FAIL** | held jump peak 74.5 px before and after (all four); no `jump of player` line in hodproxy.log. |
| S3, C3, C7, H1 | NOT RUN | |
| Item events: boot with ELEF v6 (`--jump-boots`) | **PASS** | collision-shapes loaded (1 data), hooks 26 -> 33, no "off" line; the hub rows are not named in the log. |
| P1 field pickup (Jump Boots = consumable 13/64) | **PASS** pickup / **FAIL** boost | popup "Jump Boots" with its icon, both pairs taken; `first pickup` and `first item_use` (as a315903's script does); jump peak 74.6 / 73.9 px after the boots (no boost, as J1). |
| N1 ordinary consumable | **PASS** | Popcorn popup, taken as normal. |
| U1, P2 | NOT RUN | |
| Kit finding | note | with `--jump-boots`, the editor's Play export refuses any level holding Jump Boots: `collision_build_problem()` calls `hodmod.check(..., game_data=None)` and v6's item-icon-art overlay needs the data folder ("the game's data folder was not found (it holds data/gimmick/icon/icon00_item.dds)"). Patched in the kit only. |
| R1 test13 (Simon host, seat 13) attacks | **PASS** | X state 23 0.33 s (608 0), crouch, air, B throws (608 2). Seat 13 had no save row in this copy (nothing to clear). |
| R1 memory E = [entity+2504] | **PASS** | E[0] = 0xC6, E[3] = 0x2CA, E[20] = 0x10D. |
| R1 whip art | **FAIL** | zoomed captures: swing pose, no whip chain; stock Simon in the same copy shows the chain (whip_zoom.png vs whipctl_sheet.png). |
| R2 soma13 (seat 13) | **PASS** swings | X/Y 1.08 s (608 0/1), crouch, air, B casts; E[0] = E[1] = 0xC7; a purple slash arc beside the body (low confidence). |
| R3 re-seat (both on) | **FAIL** at seat 14 | Soma test character got id 14 (dlltest14 registered, E[0] = 0xC7): X/Y enter state 23 for ~0.02 s then idle; B works. |
| R1.1/R1.5, Soma gaps C1 (lobby menus) | NOT RUN | C2 skipped (free-motion header regen not in this DLL). |
| H5 part 2 named motion (h5b_motion_test13.lua) | **FAIL** | spawn `mute=true atk=19.006944656372`; then 439 x `enter from=1 motion=193` + `exit to=nil` in the same frame, 0 `update`; meanwhile ctrl+572 = 37 for seconds, x +120 px/s until a wall. No crash. |
| H6 host Nathan: setup / boot | **PASS** | `Nathan Graves (host) plays as id 13`, `nathan loaded (Lua yes, 0 WebAssembly, 4 data)`, dlltest13 registered, no "scripts stopped". |
| H6 body | **FAIL** | invisible at close zoom from the stage start (nbody_sheet.png); HUD shows Nathan's face. |
| H6 Tackle | **FAIL** | state 37 entered (slow input), dash 276 -> 522 px, then stuck in 37 for good (state time 44 s), input ignored, MP 100 -> 100. Held X: no spin. Y nothing, B throws. |
| Shop items, M5 check 5, test13 rest, Soma S2/S3/S5, Shield Rod fight | NOT RUN | handed back (runner long). |

# Game test results 2026-11-30 18:48-19:05 KST: M5 own shots after a2f44df (owner filter), user's "Check it now"

Copy `recomps\wrexxial\game_m5s` (assets junctioned) + kit `work\m5s_kit` (tools copied at a2f44df, its paths.json on
the copy; recomp checkout and rexglue SDK junctioned for the module build); DLL_M5sht rebuilt in the kit
(`m5_test_enemies.py ... shots`, the lob changed to `speed 12 angle 0` for the cap check), Play's copy exported by the
kit's editor server (stage09_99) and listed (`keep_listed`), started with `play_chapter --launch` (no mnk mode), ViGEm
pad + memory reads every ~10 ms (`drive.py`). Game closed by PID, server stopped by PID, kit and copy deleted (junctions
removed first), lock taken and released. Logs and scripts: side-session-notes
`local_876cf27e-...\m5_owner_filter_game_logs\` (run1-run4 + summaries).

| Check | Result | Evidence |
| --- | --- | --- |
| 0. The spit leaves the mouth and flies | **PASS** | run 1: the pen biter's spit starts at x 312.5 (mouth), v = -180, +0x2D5..7 = 1,0,1, flies to 288.4. run 2: the open biter's spit flies 829.4 -> 718.4 (59 samples). |
| 1. Hits end | **PASS** | run 2: spit `bca040` ends (k = 1, attack 0, v 0) at x 718.4 with the player at 698.6; HP 219 -> 207 on the next sample, object removed. |
| 2. Pass shots pass | **PASS** | the lob (walls pass, hits pass, speed 12) flies through the pen wall and the player (HP 231 -> 219) and ends by life at x ~2800. |
| 3. Walls end | **PASS** | spits end at x 288.3-288.4 (pen wall at x 256-272, the shot's box half-width 16), or at once when fired with the mouth against a wall (264.7, 275.7, 381.6). |
| 4. 600 px/s cap | **PASS** | speed 12: +0x64 reads -720 for one sample, then -600; +0x5C moves ~10 px a frame (244.6 -> 234.6 -> 225.6 -> 214.0 -> 204.1). |
| 5. Hit on the attack box | NOT RUN | |
| Control A: no filter (+0x2D5..7 = 0), mouth 24 px ahead | flies, ends at the player | run 3: 830.1 -> 719.2, HP 267 -> 255. |
| Control B: no filter, spit spawned at the body's centre (`at` 0) | **flies** (no death at spawn) | run 4: starts at 854.4 with the shooter at ~857, flies to 743 and on to the player. So the shooter's own body does NOT end the spit through s17, filter or not. |

**Conclusion.** Runner 3's "dead at the mouth (288,993)" was the pen's wall: that biter paces between two 2-tile walls
(x 256-272 and 384-400) and its mouth was against the left one, so "walls end" killed the spit at once. 595014d's s17
fix works (check 1). The owner filter of a2f44df is harmless (checks 0-4 pass with it) but was not needed: own-body
contact does not reach s17 in game (control B). Whether to keep or drop it is for the user / Enemy Maker session.

# Game test results 2026-11-30 04:33-05:29 KST: proxy boots, Shield Rod hang, axe/Dead Warrior, charhost seat 13 + H5 smoke, Soma reads and host S6, Clear Save group 4, M5 shots (runner 3)

Copy `recomps\wrexxial\game_r3` driven by a kit `work\r3_kit` (runner 2's kit_setup/drive scripts; kit tools copied at
04:34; drive.py and every kit script under the checkout's `.venv` Python 3.15, ViGEm pads under py -3.12). Proxies:
the dev build `work\behaviour_dev\out\proxy\dxgi.dll` (md5 f5141115, 03:27) for items 1-4, the release build
`tools\bin\hodproxy\dxgi.dll` (03:23, sha256 5C43776E, md5 a46829d5) for its boot, and the H5 build
`work\behaviour_dev\out\h5_proxy\dxgi.dll` (md5 8e88b772) for everything with the character host. Games closed by
PID, the kit's editor server (8861) stopped by PID, kit and copy deleted; `recomps\wrexxial\game` untouched (its
dxgi.dll is a46829d5, put there by another session). Captures and logs: the runner's scratchpad.

| Check | Result | Evidence |
| --- | --- | --- |
| Proxy boot, dev f5141115 (33dcef4 + 766d954 + 20e42d3) | **PASS** | features self-check passed (shield-rod 14 hooks), extra lists `dlltest12-15`, chapter 1 in 10.6 s. |
| Proxy boot, release 03:23 (tools\bin) | **PASS** | chapter 1 in 10.4 s, responding at 35 s, log clean. |
| Shield Rod hang test (COLLISION_LOCK_ANALYSIS §8) | **PASS (no hang), low stress** | compiled shield-rod mod, Alucard with rod on X and Leather Shield on Y (runner 2's save), 10 min pad loop: responding at every 15 s check for 640 s, frames changing, 65 casts logged; 0 `state lock busy`, 0 `collision lock was held 20 ms`. The camera stayed on the overview and Alucard took 1 hit, so few hit callbacks ran: a zoomed-in fight among enemies (two players) is still owed. |
| Mod save boot (MOD_SAVE §8b.9 check 6) | **PASS (boot, exit)** | the start made `user\hodmods\_profiles` + `store.lock`; the game booted and ran with them, left alone at exit; `store: on (hodstores 1 ...)` with the H5 build. No save commit in that run. |
| Axe Knight copy's thrown axe (766d954) | **PASS** | `axe of axe_am.090 draws from DLC13:data/opd/enemy/axe_am_090/2iaxe_am.opd`; hue-180 copy beside a stock Axe Knight, full-res crops: the copy's axe has cream edges and a teal haft, the stock one blue-silver edges and a red haft. |
| Dead Warrior vy_keep (766d954) | **PASS** | copy beside its own AI, `every 2: jump 48`, 60 s: 27 jumps, every rise 48.1-49.9 px (before: 28/39/46/24), 23 with state 2 inside the air time. The skid not looked at. |
| H5 boot (8e88b772) | **PASS** | `behaviour: engine api 1 (Lua 5.4.9, wasm3 28ecb9af)`, `self-check passed (Lua ok, WebAssembly ok)`, store on. |
| Charhost test13, seat 13 Simon host (Mod Loader Start built and placed the host) | **PASS** boot, stage, movement, hits; **FAIL** attack | `registered data/player/dlltest13.dll`, `1 host character(s)`, the script's `on the Simon host, seat 13`; chapter 1 as character 12, Simon's art, HUD 300/100; jump 11/14/16, double 12/13/15, landing 17/18; HP 300 -> 288 from zombies. **X, Y and B give no whip and no attack** (ctrl+572 stays 1), while stock Simon in the same copy whips on X. Death/revive, select-list walk, status page, save/reload, seat-14 re-seat: NOT RUN. |
| H5 smoke (h5_smoke_test13.lua) | **mostly PASS** | spawn line `character=test13 seat=13 walk_base=90.0 atk=nil grounded=true local=true`; 12 enters (`update n=1 vx=120.0`, `strike ok`), ctrl+572 = 37 in the slides, +54 px each; only 2 `exit to=1` against 9 `exit to=nil`: zombies kept hitting (HP 282), so most slides were cut by a hit (item 6's case); re-entered 15-100 ms after a nil exit. No `seat 13 ... off`, no `scripts stopped`. |
| Soma S1 (layout) | **PASS** | ctrl+0 0x83092E50, +528 0x83, +344 9, +348 0, +340 1, +596 1, body+316 90.0, jump+28 -290.0, ctrl+708 580.0; zero slot ids exactly 0, 29, 40-52. |
| Soma S11 (states) | **PASS** (ledge, water NOT RUN) | crouch 7/8/9 (+308 1), jump 11/14/16, double 12/13/15 (+598 1), jump-kick 22 (+308 3), landing 17/18. |
| Soma S9 (movement fields) | **PASS** (persistence NOT RUN) | 180.0: walk 61 -> 153 px/s; -400: peak 75 -> 119 px; 1160: peak 39 px, air 1.25 -> 0.52 s. |
| Soma S4 (hurt kind) | short sample | 2 hits, both kind 1 -> state 26; no 13. S2, S3, S5 NOT RUN (souls/weapons). |
| Soma host S6 (he81044bd) | **PASS** 1-3, movement; **FAIL** attack | registered; listed last in the select list as "Soma Cruz" with the placeholder art; ctrl+0 0x85702E50, entries 143/144 0x85721468, stub 3860000D 4E800020; the shared `li r3,1` is at **0x8571CC10** (the note's 0x8570CC10 is zeros), unchanged. Movement as stock. **X standing / crouching / in the air gives no 23/24/25** (memory-set start and a real lobby start); stock Soma gives 24 and 23. Its Offensive Gear is not empty (Axe on X/Y, Skeleton, Tailcoat). Hits/death NOT RUN. |
| Clear Save group 4 (Nathan) | **PASS** | `act: ['nathan']`; lobby: Nathan's second colour + Mercury unequipped, saved on leaving the Main Menu; options list `id 12 (Nathan Graves): equipment, mastery points, play time, counters and colour reset`; `clear seat:12` changed 16 bytes (703-755, 9779, 13012), backup written; after it: default colour, Mercury on RB again; Soma kept (kills 2, 0:04:33); start as character 0 fine. The "unsaved data" Yes/No box ignores pad and keyboard: a mouse click on Yes works. |
| M5 own shots after 595014d, check 2 (pass shots pass) | **PASS** | DLL_M5sht rebuilt from the kit; the slow lob hit the player (303 -> 291) and flew on to x 31. |
| M5 check 1 (hits end) | **FAIL (new symptom)** | every spit object is dead from its first read: at the mouth (288,993), +0x1F0 = 1, +0x208 = 0, velocity 0: it never flies (before the fix it flew on past the player). Checks 3-5 NOT RUN. |


# Warp mirrors: automatic one-way and "Enter" door (2026-11-30 04:18-04:33 KST, the warp-mirror session)

Copy `recomps\wrexxial\game_hw` + kit `work\hw_kit` (copy deleted after), dev hub proxy from d61ea47's tree
(work\hiddenwarp_dev, md5 792dd20d...), `HOD_FEATURES=hidden-warp`, no mnk, ViGEm pad, memory reads of both mirrors
(vtable 821E7908). Level: test_level without enemies, an AUTO mirror at 400,735 -> 1000 (mode 1) and a DOOR mirror at
1600,735 -> 2200 (mode 1). Script: side-session-notes local_5827b28d...\warp_mirror_check\hw_game.py.

| Check | Result | Evidence |
| --- | --- | --- |
| Boot (d61ea47 hooks 82461BF8, 825A0E88) | **PASS** | Log `features: on (hidden-warp: 4 hooks; 4 hooked functions ...; self-check passed)`, `hidden-warp: a hidden warp mirror was set up`. |
| Automatic mirror warps on entry, no button | **PASS** | Walking right only: the AUTO mirror left idle 3.5 s in (+0xE4 2 -> 4 -> 5 -> 6 -> 2, +0x1B4 2 -> 3 -> 0), no RT pressed, no prompt in the frame mid-warp; log `an automatic warp mirror started a warp`; camera at the destination. |
| One way | **PASS** | At the destination (1000) and later at 2200: both mirrors idle with +0x1A4 = -1, no prompt, nothing starts. |
| Door prompt reads "Enter" | **PASS** | Frame at x 1600: prompt "[RT] Enter" (not "Enter mirror"); log `a door warp mirror's prompt reads Enter`; RT -> warp states 4/5/6, back to idle 1.3 s later at 2200. |
| Neither drawn | **PASS** | No mirror picture at 400, 1000, 1600 or 2200 in the frames (scratchpad hw_1..hw_5.png). |

# M5 attack box and own shots (2026-11-30 03:32-03:54 KST, the M5 fix session)

Copy `recomps\wrexxial\game_m5` + kit `work\m5_kit` (both deleted after), release proxy from HEAD (with 07c6b60), Play
of zz_test_m5_attack.json / a shots variant through the kit's editor server; memory reads (m5_bite_walk.py,
m5_shots.py), ViGEm pad. Details: FROM_SCRATCH_ENEMY_DESIGN.md "Game test 2026-11-30".

| Check | Result |
| --- | --- |
| Attack box registered during the bite | **PASS**: 0x40000001, power 14, mirrored with the facing |
| 3. a bite hurts in front of its mouth | old test enemy **FAIL (geometry)**: box 825..843, player hurt box 846.6..854.6 (8 px wide); player stepped into it: −12 per bite. Rebuilt with a box reaching into the body's front: **PASS**, −12 every bite with the player standing still (279 → 183) |
| Touch off / body hit | PASS (no hurt between bites) |
| Own shots boot | **FAIL → fixed**: crash at boot (the staged `data/enemy/own/…/dllshot<5>.xex` loaded by the "dllshot" boot scan); after `ownkind.staged_name` the game boots and registers `dll/shot/dllshot<5>.dll` |
| Shots fly / draw / mirror / speed / angle | PASS: (−180, 0) for speed 3; (−56, −21) for speed 1 at 20°; mirrored when flying right |
| Shot hurts | PASS: −12 from a ranged spit |
| Ends at life | PASS (1.5 s, 4 s) |
| Ends at a wall | likely PASS (ended within 0.2 s at the pen's pillar) |
| "hits end" | **FAIL**: the spit hurt the player and flew on to its life's end |
| "pass" | PASS (lobs flew through the player) |
| 600 px/s cap, a hit on the attack box | not run |

# Game-test queue update (2026-11-30 03:40 KST, runner 2 stopping: long session)

Lock order now: M5 attack-box fix (reserve-16, until ~04:22), then BG3 "Monday test window" (~60 min, coordinator 5);
the warp-mirror session (local_95fef033) runs its own d61ea47 boot + in-game check in its own slot. New requests,
added before the list below:
1. Proxy boot, tools\bin build 03:23 (33dcef4 collision-lock fix + 766d954 axe part): alive ~25 s; neither
   "bcx: the Axe Knight's thrown axe is not as the tools know it" nor "bcx: halfh's skid is not as the tools know it".
2. Shield Rod hang test (COLLISION_LOCK_ANALYSIS.md §8): unblocked by 33dcef4. Equip from the lobby menu (recipe
   below), ~10 min against enemies; grep "shield-rod: state lock busy in" and "hubcore: the collision lock was held 20 ms".
3. Mod save 20e42d3 boot (dev proxy work\behaviour_dev\out\proxy\dxgi.dll, 03:27 md5 f5141115, marks `hodstores 1`
   and `hodplayermodule dlltest12-15` present): plain boot with a behaviour mod listed -> "store: no stores.txt: mod
   save data off"; with the Mod Loader's stores.txt -> "store: on (hodstores 1; root ...)", "store: profile
   B13EBABEBABEBABE" after Start, <root>\hodmods\store.lock(+.info), save loads/saves, clean exit.
4. Charhost seat-13 test character G1 + H3 steps 2-4 (`charhost_test13_g1_h3_steps_2026-11-30.md`; Start now places
   the host, c26a196: no place_host by hand) + the seat-14 re-seat check (local_715b2896's note: a second host mod
   whose UUIDs sort first -> test character on id 14, dlltest14, `character test13 14 simon`). After BG3's slot.
5. Axe Knight copy colours + Dead Warrior `every 2: jump 48` (axe_part_proxy_brief.md).
6. H8 Soma S1-S5 reads (charhost_h8_soma_checks_2026-11-30.md), not urgent.
Results of 1/2/5 go to coordinator 5 (local_876cf27e), not the archived proxy session.

# Game tests still queued (2026-11-30 03:35 KST, after runner 2's slot)

Still to run, by the coordinator's priority:
1. Clear Save Data Options, the other groups: 1-3 (custom chapter records / cleared marks / music: needs an
   installed custom chapter with a record; the save had records only at 12 and 30, neither installed), 4 (Nathan:
   the kit's `drive.py start nathan` gave `act: []` and "Nathan is not in this game": find out why first), 6 (kills),
   7 (store). Group 5 and the "game running" refusal PASS (below).
2. H2 C5 (a) persistence of body+316 over a room change, an equipment change, a hurt and a death/revive; C7 walking
   off a ledge; C2's select menu walked by hand (play_chapter set the character in memory).
3. Survival arena solo + two-arena pick; Ectoplasm rows 7/8 look; behaviour proofs' open checks; Tackle step 4.
4. After the proxy's collision-lock fix: the Shield Rod hang test (COLLISION_LOCK_ANALYSIS.md §8).
5. M5 bite retest after the fix session's change (local_09a13234).
How the runners did it: a kit = a copy of tools\ whose Mod Loader and editor point at a game copy;
`play_chapter --launch '[exe, --user_data_root=...]'`, **never `--mnk_mode`**, ViGEm pads with the game window
focused first (wait ~2.5 s after plugging the virtual pad or the first press is lost; system message boxes sometimes
need A twice); level checks: the editor only for `/api/export`. Lobby menus by pad: pause > Exit Game > Yes goes to
the title; Single Player > Main Menu > Offensive Gear is the equipment list; lobby equipment changes are saved to
savedata.dat at once (memory-only inventory writes are lost when the round is left).
Runner 4 (2026-11-30): Play's fast start copies the kit's `tools\bin\hodproxy\dxgi.dll` over the game copy's
dxgi.dll, so put the proxy under test there in the kit too; RS cycles the camera zoom (medium, close, whole map); the
first virtual pad often reaches nothing: plug it again until a short walk moves the player.

# Game test results 2026-11-30 03:05-03:32 KST: H2 Simon checks, Shield Rod from the menu, proxy 07c6b60, Clear Save (runner 2)

Copies `game_gt` (kit `work\gt_kit`, release-flag proxy built from HEAD d9a655e's tools/hodproxy via `git archive`,
md5 6d11d6be..., so 07c6b60 inside) and `game_bhproof` (`bh_proof.py setup`, the dev proxy
`work\behaviour_dev\out\proxy\dxgi.dll` md5 68c1103e as found, built 03:09 from the working tree). Games, the kit's
editor server (8851) and a Mod Loader server (8852) closed by PID; both copies and the kit deleted; `game` untouched
(dxgi md5 ef9420b9). The user was at the PC and took focus a few times.

| Check | Result | Evidence |
| --- | --- | --- |
| H2 C7 states (stock Simon, ch 1) | **PASS** (ledge NOT RUN) | ctrl+572 / ctrl+308 every 10 ms: stand 1 (0); walk start 2/5, walk 3, stop 4 (0); Down 7 -> 8 crouch, up 9 (+308 1); jump 11 (2) -> 14 -> 16 (3); double jump 12 (2) -> 13 -> 15 (3); kick (Down+A late in the double jump) **22 (3)**; landing 17 / 18 (0); landing with Down held 19 (1); pushing a step 26; landing in water 21. Walking off a ledge not done (no ledge found near the start). |
| H2 C5 movement fields | **PASS (a, b, c)**; one stock value differs | Stock: body+316 = **90.0** OK, [jump]+28 = **-290.0** OK, ctrl+708 = **580.0** (template says 313.6). (a) 180.0: walk distance in the same 1.4 s press 116 -> 203 px and 107 -> 210 px (1.75-1.97x; steady speed ~70 -> ~130 px/s); still 180.0 after ~2 min of walking and jumps (room change, equipment, hurt, death NOT RUN; a new stage starts at 90). (b) -400.0: peak 75 -> 129 px. (c) 1160.0 (2x stock): peak 75 -> 39 px, air time 1.22 -> 0.67 s: gravity. |
| H2 C8 in_water | **PASS** | Level `zz_test_triple_water` (water column x 2144-2431) via the kit editor's `/api/export`: ctrl+724 = 1 exactly from x 2144.3 to 2144.0 on the way back, 0 elsewhere; in water jump + **two** air jumps with ctrl+598 staying 0 (free); out of water +598 = 1 after the air jump. Walking in water ~45 px/s. |
| H2 C2 def model folder | **PASS (unused)** for lobby + stage | player_simon.def +0x7C `simon/p_simon` -> `simon/p_nobody` on the copy: boot, lobby (Simon's name card) and stage fine; Simon draws exactly as with the stock def (same sprite, compared side by side, scratchpad c2_jump.png / c2_base.png); states run. The select menu was not walked by hand (play_chapter sets the character in memory); there is no status screen in a round (user). Def restored after. |
| Shield Rod compiled, rod + shield equipped **from the lobby menu** | **PASS** | `run sr-compiled`, left the round, Alucard > Main Menu > Offensive Gear: Shield Rod on X (ATK 4 -> 19), Leather Shield on Y. In the stage, hold Y + tap X / hold X + tap Y: `shield-rod: cast the Leather Shield spell for 10 MP (90 left)` x3 (of 4 tries), HUD MP 90, spell flash at Alucard (scratchpad sr_cast.png). So the 02:49 failure was the memory-written equipment. |
| Shield Rod Lua (`run sr-lua`), same equipment | **PASS** | `proof-shield-rod ... main:464: shield-rod: cast the Leather Shield spell for 10 MP (90 left)` x2 (of 3 tries), the same text as the compiled one; sound bank queued; budget peak lua 473/1000000. `sr-summary` saved both logs (out\sr_log_sr-*.log). |
| Proxy 07c6b60 boot (own shot module line) | **PASS** | No M5 shot module is built yet, so a stand-in: harmonyrecomp_dllshotCerbs.dll copied as `modules\harmonyrecomp_dllshotm5tst.dll`, line `module dll/shot/dllshotm5tst.dll|dllshotm5tst.dll|modules\harmonyrecomp_dllshotm5tst.dll` (not a CotM kExtra name), direct start: `hook ... (1 module(s) to add)`, `modules: registered dll/shot/dllshotm5tst.dll -> ...harmonyrecomp_dllshotm5tst`, no refusal, responding at 45 s. (Through drive.py/play_chapter the start re-synced modules.txt and dropped the line, as the last runner noted.) |
| Clear Save Data Options, group 5 (mod items) | **PASS** | Save from the lobby equip above (Shield Rod owned + on X). The loader's own `clear_options` (kit code, direct call): "Shield Rod (Alucard): items taken out of the inventory (weapon 160); 1 equipped slot emptied, and their mastery points reset"; `clear_selected` changed exactly 2 bytes (0x4BB = 0x3E8+211: 0x13 -> 0, 0x67 hand slot 0xD3 -> 0), backup written. In game (with the shield-rod feature on): the list shows Alucard Sword x1 and Leather Shield (still equipped on Y), no Shield Rod; X slot empty (Bare Knuckles). |
| Clear Save: game running | **PASS** | with the copy's game up: `game_running: true`, and the clear refused: "close the game first (it keeps its packages open)". |
| Clear Save groups 1-4, 6, 7 | **NOT RUN** | see the queue above. |

# Game test results 2026-11-30 02:49-03:20 KST: Enemy Maker M5 attack box, Shield Rod compiled (user watching)

| Check | Result | Evidence |
| --- | --- | --- |
| Enemy Maker M5 Biter (own attack box, touch off) | **FAIL (step 3)**; steps 1, 2, 4 (body), 5 PASS | Full table: side-session-notes `local_5827b28d-...\m5_attack_box_results.md`. DLL object +476 = 0x40000000, byte +17432 = 1; touching its body never hurt (HP 303 for 20 s at a time); hits on its body did damage and it died (user confirmed); **the bite plays but never damages the player**, also with the player in front of the mouth (user tried it by hand too). The M5 session (reserve-12) was gone, so the result is in the notes for the coordinator. |
| Shield Rod compiled (`bh_proof.py run sr-compiled`) | **INCONCLUSIVE** | Feature on (`shield-rod: 14 hooks, 2 thunks ... self-check passed`, rod item 211, sound bank queued). Rod 211 and shield 154 written into Alucard's live hand words (0xD3, 0x9A); held Y + tapped X, held X + tapped Y (the user: "Usually X and Y on pad"), then B/RB/LB pairs: **no cast line**. Likely the equipment: written to memory, not equipped from the menu (the feature shipped and worked in 0.5.0). Lua side not run. Next try: equip rod + shield from the in-game menu with the pad. |
| Clear Save Data Options (098e753) | **NOT RUN** | needs a save built up by playing first (custom chapter records, Nathan played, mod items, custom enemy kills); left for a longer slot. |
| Character host H2 Simon checks (C7, C5, C8, C2) | **NOT RUN** | queued (low priority). |
| Shield Rod hang test | waiting | for the proxy session's collision-lock fix. |

Rule from the user during this slot: no keyboard/mouse mode (`--mnk_mode=true`, which the editor's Play adds) for
test launches; ViGEm pads only, the game window focused first.


# Game test results 2026-11-30 02:31-02:50 KST: glyphs after C1, Skeleton Bomber bomb height, hidden warp mirror

Same proxies as above (dev behaviour build for glyphs via `bh_proof.py`, copy `game_bhproof`; release-flag build in the
test kit `work\gt_kit` -> copy `game_gt` for the rest; editor server of the kit on port 8834). All closed by PID and
deleted afterwards.

| Check | Result | Evidence |
| --- | --- | --- |
| Glyphs at their numbers after C1 | **PASS** | `bh_proof.py setup`: the Mod Loader's own numbers `glyphs/refectio 8`, `glyphs/arma-custos 9`; `run compiled`, Shanoa, HP set to 150, B: `refectio: cast at level 1: 64.1 HP over 20 ticks`, HP 150 -> 175 in 8 s, MP 100 -> 77. (`arma-custos: no art (data/opd/skill/acx/p_acx00.opd is not there)` as at the boot check; not cast here.) |
| Skeleton Bomber bomb height (30eeda8) | **PASS** | Play of `zz_test_catacombs.json` with cotm-enemies on. The bomber stand-in (object +0x30 = its module vtable 0x87D01D84): position +0x58/+0x5C = 771.9, 1184 (feet on the floor), the player as it sees it +0x60/+0x64. Two throws read from memory: bomb object +0x2C/+0x30 first at 80.0, 1160.0 and 81.4, 1160.0 with the bomber's feet at 94.0/95.4, 1184.0: 14 px in front and **24 px above the feet** (feet - 24 as the fixed code; before the fix 1168), then rising (1157, 1155). (Our position writes to the player don't stick: the bomber walked up to the player by itself.) |
| Start-wait note (30eeda8, Mod Loader) | not a game check | covered offline by `test_start_wait.py` check 12. |
| Hidden warp mirror in game (fcc9283) | **PASS** | Level: test_level without enemies, a hidden warpMirror at 300,735 (to 900, mode 1, word 3 "HIDE") and a normal one at 600,735 (to 1100). Log `hidden-warp: a hidden warp mirror was set up`, features self-check passed. Frame: pictures at x 600 and 1100 only, none at 300 or 900. The prompt is **"RT Enter mirror"** (right trigger, not Up). RT at the normal mirror: pulled in; RT at the hidden mirror (x 310): player at **900** 0.4 s later. Scratchpad warp2.png, warp_prompt.png. |
| Shield Rod compiled vs Lua, CotM behaviour API §5, Survival arena, Ectoplasm rows, behaviour proofs, Tackle step 4 | **NOT RUN** | CotM on the API needs plan part G (the three behaviour mods), not built yet. Shield Rod: driver ready (`bh_proof.py sr-setup`, `run sr-compiled` / `sr-lua`; rod 211 in hand 0 = X, a shield in hand 1 = Y, hold Y + press X; shields 143-155 in shield-rod.dat), not run in this slot. |


# Game test results 2026-11-30 02:17-02:50 KST: Nathan's Tackle fix, G2 boot, music edit after import (user at the console)

Main at 1d560e0, release-flag proxy built from 7e32aee's unchanged tools/hodproxy (md5 281b93ef). Copy `game_gt` driven
by a test kit `work\gt_kit` (a copy of tools\ whose Mod Loader and editor point at the copy; scratchpad kit_setup.py,
drive.py, tackle.py, bootmods.py, music.py). Both were deleted afterwards; `recomps\wrexxial\game` untouched. Game and
the kit's editor server (port 8833) closed by PID.

| Check | Result | Evidence |
| --- | --- | --- |
| Nathan at seat 12 (S2-S8) into a stage | **PASS** | Mod Loader start of `nathan` (the host library rebuilt by the start), play_chapter character 12, chapter 1 in 10.8 s; HUD with Nathan's portrait (scratchpad nathan_stage.png); `nathan-dss: character 12 ... cards 1741/1753/1742`; walking, crouch, attack, dash all reacted to a virtual pad. |
| Tackle after an MP refusal (74b5431), NATHAN_KNOWN_BUGS_ANALYSIS §1 steps 1-3 | **PASS** | Input down, down-forward, forward + X on a ViGEm pad; MP (stats +8) and state (player +572) read every ~15 ms. MP 25 -> 10.4, state 37, dash 245 px (before the fix: 30 MP and no dash). MP 14 -> refused (state 23, no MP taken). MP 25 right after that refusal -> dash again (211 px). From 100: three Tackles 15 MP each (100 -> 85, 90 -> 76, 81 -> 67; those three at the left wall, so no travel). Step 4 (Pluto + Manticore / Serpent) NOT RUN. |
| Character slots G2, boot half: a module at 0x85700000 | **PASS** | Seat-13 host library built from Alucard's official module (1d560e0: official_clone + find_id_vtable; id 2 -> 13); its `modules.txt` line added after the start setup, direct start: `hook ... (2 module(s) to add)`, `registered data/player/dlltest12.dll` and `registered data/player/dlltest13.dll`, features self-check passed, alive 35 s, all responding. Note: the Play path's package sync rewrites modules.txt and drops a library no installed package brings, so this needs the direct start. |
| G2, stage-load half | **NOT RUN** | the game loads dllTest13 only for a character whose def names Test13 (a seat-13 def-clone character: G1). |
| Music pack edit heard after the Mod Loader's Update (315ec75) | **PASS (volume), PASS (loop)** | `edit_test_packs.py base` -> Add + Install = HoDMusic_62, verify 7.80 -> 38.40 s, sound byte 90; the editor's Play of test_level with Stage music BGM_U_EDIT_TEST (stage31_99). Meter 50 s: median peak 0.075 (max 0.147), envelope period ~30.4 s (autocorrelation r 0.60; the meter's real step is 0.262 s). `edited` -> the list showed `changed: true`, Update (music_install of the same entry) kept package 62, verify 2.00 -> 12.00 s, sound byte 45. Second run: median 0.014 (max 0.034), 0.19 x the base (about -14.5 dB; -12 dB expected, the two loops play different parts of the track), envelope period ~9.95 s (r 0.81, harmonics at 19.9 / 29.9 s). Meter files: scratchpad meter_base.txt / meter_edited.txt. loaded_banks.py printed the job table without names. |
| Skeleton Bomber, hidden warp mirror in game, glyph casting after C1, CotM behaviour API, Shield Rod compiled vs Lua, Survival arena, Ectoplasm rows, behaviour proofs, Tackle step 4 | **NOT RUN** | each needs its own level or mod setup; left for the next slot. |


# Game test results 2026-11-30 01:38-02:00 KST: owed checks after the night's offline work, Wrexxial v0.6.0 (user's OK in chat ~01:40, relayed by the coordinator)

Main at 7e32aee. Both proxies rebuilt from that tree (tools/hodproxy clean): the dev build with the behaviour engine
(`work\behaviour_dev\build_proxy.cmd`, md5 3e69b684...) and the release flags (REDIRECTS + HUB, built into the
scratchpad, md5 281b93ef...). Copies `game_bhboot`, `game_relboot`, `game_gt` (and a test kit `work\gt_kit`: a copy
of tools\ whose Mod Loader points at `game_gt`) were all deleted afterwards; `recomps\wrexxial\game` untouched.

**The Windows session was disconnected** (`quser`: state `Disc`, no foreground window, LogonUI running). The game
starts, runs its guest code and answers `Responding`, and the proxy's fast start skipped the logos and pressed Start on
the title ("Start pressed on the title (after 171 updates)"), but the lobby screen byte stayed 0 (title) for 90 s and
PrintWindow grabs were black. play_chapter then needs window focus for its keys, which a disconnected session can't
give. So **nothing that needs a stage could run tonight**; only boot-level checks did.

| Check | Result | Evidence |
| --- | --- | --- |
| Dev proxy boot (behaviour engine, S5 + CotM A-D + upkeep) | **PASS** | `bh_boot.py 45`: engine api 1 (Lua 5.4.9, wasm3 28ecb9af), self-check passed, demo Lua + WASM loaded, 1 of 1 mods, `features: on (behaviour: 23 hooks, 8 thunks; ... self-check passed)`, 15 samples all responding. The script printed FAILED only because its expected line `... update ok, player update ok` is stale: hodproxy.cpp:4252 now logs `... update ok (the player update: the hub's "behaviour")` (moved to the hub on purpose). `bh_boot.py`'s WANT list needs that line updated (not changed here). |
| Release proxy boot (no mods) | **PASS** | direct start, 40 s: `extra lists: hodplayermodule dlltest12, hodplayermodule dlltest12-15, hodshotmodules cotm`, runtime 6AF3B5DA match, 13 samples all responding. |
| Release proxy boot with every tool mod on (Mod Loader start setup of nathan, glyphs, familiars, shield-rod, cotm-enemies, collision-shapes, both Charlotte mods, time-limit) | **PASS** | 40 s alive, 13/13 responding. `features: on (refectio 3, arma-custos 4, familiars 8 + 2 thunks, collision-guard 3, nathan-dss 22, card-icon 6, hidden-warp 2 hooks; 33 hooked functions; self-check passed)`; Extended collision self-check 1,596,036 comparisons equal; redirects 63 files; 8 modules registered (7 CotM shots + `data/player/dlltest12.dll`); `nathan-dss: character 12, player vtable 836C28E8, whip item 196, cards 1741/1753/1742`; `card-icon: frames 180/181 for characters 12, 2, 0, 0, 0`; glyphs at 8 / 9 (`refectio: glyph 8`, `arma-custos: glyph 9`). Notes: shield-rod was on but not in the start's act list (no "off"/"also" entry printed: probably left out by a conflict with familiars; not checked); `arma-custos: no art (data/opd/skill/acx/p_acx00.opd is not there)`. |
| Hidden warp mirror boot | **PASS (boot only)** | hidden-warp's 2 hooks in the features line above, self-check passed. In-game: NOT RUN (session). |
| Glyphs at their numbers after C1 | **boot only** | the start gave 8 / 9 and the proxy read them; casting in a stage NOT RUN. |
| Nathan at seat 12 after S2-S8 | **boot only** | his host library was rebuilt by the start (cache key changed) and registered; nathan-dss / card-icon settings read as above. Playing him (cards on item slots, triple jump v5, jump kick v4): NOT RUN (session). |
| Character slots G2 (module at 0x85700000) | **NOT RUN: no seat-13 module can be made yet** | `playerhost.build(seat=13)` needs a plain XEX whose id function is `li r3,<id>; blr` at the template's vtable entries 143/144: the only such template is Nathan's Simon clone (xexclone + Dana's patches, fixed 0x836C.... addresses, S9). An official module (dllAlucard.dll) is a compressed XEX ("the module's PE image is not plain") and enemyclone.clone refuses its 0x90000 image (MAX_IMAGE 0x80000). G2 needs a seat-13 test module recipe first (S10 / G1 work). |
| Nathan's Tackle after an MP refusal (74b5431) | **NOT RUN** | added at 02:00; the session showed `Active` (RDP) for a moment, so the lock was taken again 02:00-02:08 and the kit rebuilt, but it was `Disc` again by the time the game window came up (same "never got the focus" stop). Check as written in NATHAN_KNOWN_BUGS_ANALYSIS.md "Game test that confirms it". Note for whoever runs it: the Tackle's command input isn't written down anywhere I found (the row in martialartsset holds it); the doc's steps assume it is known. |
| Skeleton Bomber bomb height + Start-wait (30eeda8); CotM behaviour API §5; Shield Rod compiled vs Lua; Survival arena; Ectoplasm rows 7/8; behaviour proofs' open checks | **NOT RUN** | all need a stage (session disconnected). |

# Game test results 2026-11-29: custom enemy sounds + `attack own` entries, Wrexxial v0.6.0 (20:56-21:15 KST, user's OK)

Dev proxy from the scratchpad (bp.cmd), copies recomps\wrexxial\game_snd / game_atk (removed after), scripts run_snd.py
and run_atk.py here. Two bugs found and fixed during the runs (both in code the reviews had passed):
- the cue-play gate words: the research gave 825993B0's three words as consecutive; there is a null test between them
  (+0x18, +0x24, +0x28): the proxy turned own sounds off ("not as the tools know them"). Fixed in hodai_sound.h.
- the game's sound lists live above 0xE0000000, which the SDK maps 0x1000 further on (REX_PHYS_HOST_OFFSET, as
  collshapes.h GA): the "ready" test never matched. hodai_sound.h host(); the module's mount read through REX_LOAD_U8.

**Own sounds, base-game copy (Imp, only my AI, two 0.4 s tones every 1 s): PASS.** Proxy log: bank asked for once
(`DLC13:\data\sound\VX_ENEMY_B_imp_090`), "ready", each play a handle (001A0001...). Memory: the sound-bank list holds
`DLC13:\data\sound\VX_ENEMY_B_imp_090.xsb` and the wave-bank list the .xwb (names as hodai_sound.h expects). Audio peak
meter (8-16 s): 46 % of samples above 0.2 (max 0.33) vs the control run without the sound lines 0 % (max 0.147).
**Own sounds, DLC clone (DLL_FCzombi clone DLL_ZSnd1, module engine c16286acf1d3): PASS.** Banks VX(J)_ENEMY_C_ZsNd1 in
the package (the per-package case flip of its game name), meter 46 % above 0.2, max 0.33 (same pattern).

**`attack own`, all 18 classes: code words PASS** (no "not as the tools know it" line in 5 runs). Behaviour, from each
copy's state field read every frame against the script's request times (wait 3, then every 6 s):
- PASS (the attack state entered at the request): frdm 1 (0x8231EE40) / 2 (0x8231E478); sedm 1 (0x823503F0, back to
  hover); troop 1 (0x823651A8) / 2 (0x82365880); oferia 2 (state 4); boosk 1 (sub 1-2-3-0; needs Spit on); syoku 1 / 2
  (+0xF3F5 / +0xF3F6 set and taken); snip0 1 (state 3); succ 1 (state 3); wdrag 1 (3) / 2 (4); disk00 1 (3); cyupa 1 (6)
  / 3 (7); grasha 1 (6); majo 1 (3) / 2 (2); maze 4 (cast, state 3); amala 1 (8) / 2 (9); minoHD 1 (3) / 2 (4) / 4 (6).
- Refused as designed: harpy 2 (not carrying), maze 1-3 (its part bytes read 0), boosk without Spit.
- Not reached in these runs: sakyu 1 (she unmasks only when hit), snip0 2 (needs its wary state 4), cyupa 2 (requests
  fell where its start condition was off), majo 3 (unclear), minoHD 3 (both requests fell inside its own attacks).

Restored: recomps\wrexxial\game untouched (copies only); the test module DLL_ZSnd1 and its approval entry removed;
game closed by PID, editor servers were in the test processes.

# Game test results 2026-11-22: part 34, 0.4.0-ALPHA rebuilt proxy 789e31c6 boot check, Wrexxial v0.6.0 (20:34-20:38 KST; stopped on the user's word)

- **Collision OFF (editor's Play of a plain level): PASS.** Stage reached ("started stage31_99 in 10.6 s"); the game's dxgi after Play = 789e31c6674f7f1c5dbc0ff8f4e6e7f5; proxy log: hodproxy 2, "modules: ... match", "RegisterRecompiledModule hooked", "baseclones: stage hook in place"; **no "collshapes" line**. (My runner first watched a short-lived harmonyrecomp PID 25392 and reported "alive: False"; the real game, PID 37496 from recomps\wrexxial\game, kept running until I closed it by its PID.)
- **Collision ON (run_coll short): partial PASS.** dxgi after Play 789e31c6; "collshapes: on (self-check: 1596036 comparisons equal in 281 ms; ...)"; standing on 0x15: feet (546.5, **2344.0**). The game then closed itself in an orderly way at 20:36:46, about 29 s into the run (the runtime log ends with modules unregistered; no crash or exception line), before the 0x13 and 0x14 checks. No harmonyrecomp from game_fresh_v060 was running then or after. Not repeated (user: stop re-doing the collision test). 0x13 / 0x14 on this exact build: not measured (bd4ff976 and 6a78ff05, same source, passed them in parts 31-32).

Restored: recomps\wrexxial\game with no packages, hodmods and dlc_packages.txt byte-identical, dxgi 932d8ea9 as found. Server stopped, no game running.

# Game test results 2026-11-22: part 33, 168 retest (engine 1b48d0cdce10) + two-installs Play test, Wrexxial v0.6.0 (20:17-20:22 KST)

**Both PASS.** No crash.

- **168 (DLC clone gravity), PASS:** Grave Ghoul u4g7s rebuilt through the editor server's build (both recomps built; module JSON "engine": "1b48d0cdce10"). Gravity 0.5: stand-in +232 = 0.5, jumps rise 47.9-49.5 px, 0.54-0.56 s to the apex, 1.10-1.12 s in the air. Gravity 2.0: +232 = 2.0, rises 47.7-49.6 px, 0.26-0.27 s to the apex, 0.54-0.56 s in the air. The stock DLC zombie placed beside it was not read (my scan finds only the clone module's objects).
- **Two installs, PASS:** a game started from recomps\wrexxial\game_v060_tag with its own launch command (PID 39456), then an editor Play in recomps\wrexxial\game ("started stage31_99 in 10.5 s", its game PID 12092). The game_v060_tag game stayed alive through the Play and 5 s after it; both were then closed by their own PIDs. No game_fresh_v060 game was running before either start. Not covered: Play closing its own earlier game (none was running).

Restored: recomps\wrexxial\game (no packages, hodmods and dlc_packages.txt byte-identical, dxgi 932d8ea9) and game_v060_tag (hodmods, dlc_packages.txt, dxgi as found).

# Game test results 2026-11-22: part 32, 0.4.0-ALPHA release proxy check, Wrexxial v0.6.0 (20:03-20:07 KST)

**PASS.** Release proxy tools/bin/hodproxy/dxgi.dll md5 6a78ff05cfc35e26d070b550497d5b79 (Play's sync put it next to the game;
the game's dxgi read 6a78ff05 after each Play). No crash. Evidence: scratchpad gt15\slot1 (play_*), gt15\rel_coll.

| Check | Result |
| --- | --- |
| Extended collision OFF: editor's Play of a plain level (slot1.py run 1) | Stage reached ("started stage31_99 in 10.6 s"), alive 15 s more. hodproxy.log: hodproxy 2, fastplay armed, "modules: ... rexruntime.dll 6AF3B5DA 00D40000: match", "RegisterRecompiledModule hooked", "baseclones: stage hook in place", the fastplay hook lines; **no "collshapes" line**. |
| Extended collision ON: run_coll.py short on zz_test_collshapes | "collshapes: on (self-check: 1596036 comparisons equal in 281 ms; the cell read and the four probes run the ports; 0 of the 5 jumps span two pages)". Standing on 0x15: feet (546.6, **2344.0**). Right into 0x13: feet **635.22** (body 639.2, the quarter's edge 640). Landing on 0x14: feet (700.3, **2336.0**). |

Restored: no editor packages; hodmods and dlc_packages.txt byte-identical; dxgi.dll back to 932d8ea9 as found at 20:03.
Server stopped, no game running. Only recomps\wrexxial\game was used (the user's game_fresh_v060 and its HoD Tools untouched).

# Game test results 2026-11-22: part 31, slot 9 on Wrexxial v0.6.0: collision retests (Extended collision), 229, owed AI items (19:16-19:55 KST)

No crash in any run. Every run: backup (slot1.py) before, restore after (editor packages, hodmods, dlc_packages.txt and dxgi
put back byte for byte). Games started through the editor's Play (for collision levels the server adds --collision-shapes)
or play_chapter --launch with gamepaths.launch_command; never run-game.ps1. Evidence: scratchpad gt15\coll5, coll6,
coll_trace, coll7, t229b, t229c, s9_*.

## Collision (projects/zz_test_collshapes.json; player feet obj+2260/2264, local-player u32 obj+2352 == 1)

| Proxy | Result |
| --- | --- |
| 932d8ea9 (coll5) | "collshapes: on (self-check: 1596036 comparisons equal ...)". Left into 0x11: feet 460.05 (body 456 = cell x + 8) PASS; left into 0x15: 556.86 PASS; standing on 0x15: y 2344 PASS; right/left into 0x12 499.1/516.7, right into 0x15 539.4, 0x16 595.0/612.7 PASS; landing on 0x12: 2336 PASS. **FAIL: the top quarters 0x13/0x14 on the floor row are walked through both ways.** Slope joints cols 52-57: smooth up and down, stopped only by the facing half block (883.5 going right, 860.2 going left). |
| fec3bacf (coll6) | The top quarters are still walked through. A landing on 0x14 is pushed sideways to x 708.8 at y 2339 and falls to the floor. Standing on 0x16: 2344.3 PASS; the regression is the same. |
| fec3bacf trace (coll_trace, HOD_COLLSHAPES_TRACE=1 via the editor server) | No wall-probe calls at all on 0x13/0x14; only floor probes and cell reads at y 2351 / 2344, plus 82458F14 at y 2343 (-8 inside the part) and 8244BD28 at y 2338 (0x35 inside the part). The wall callers 8245640C / 82456468 appear on 0x11, 0x12 and 0x16. The trace filled at 3000 lines before the landing. |
| **bd4ff976 (coll7)** | **All PASS.** Right into 0x13: 635.00 (body 639); left: 652.97. Right into 0x14: 691.92; left: 708.11. Landings on top, no sideways push: 0x13 (643.4, 2336), 0x14 (701.5, 2336), 0x12 (507.3, 2336). Standing on 0x15: 2344 (x 547.1); on 0x16: 2344 (x 604.7). Left into 0x11: 460.30; into 0x15: 556.98. 0x12: 499.4 / 516.9. 0x15: 539.9. 0x16: 595.9 / 612.3. Slope joints as before. Trace (cap 20000) in coll7\hodproxy.log. |

## 229: walking base-game copies (Skeleton, mode replace, `move patrol 0.6`) in a copy of zz_test_collshapes

On 932d8ea9 (t229b) and bd4ff976 (t229c): y constant 2333-2334 (feet 2352), so no float or sink. They turn at every block by
its solid part:
- between 0x11 and 0x12 at 462 / 498;
- between the bottom quarters 0x15 and 0x16 at 558 / 594;
- between 0x16 and the top quarter 0x13 at 614 / 634;
- between 0x13 and 0x14 at 654 / 690.

No quarter is treated as empty or one-way. Not covered: stepping up onto or landing on a quarter (the patrol turns first). PASS.

## Owed AI items (proxy 932d8ea9; one copy each, near the player at col 58 unless penned)

| Item | Result |
| --- | --- |
| 154 Axe Knight mode 1 `every 0.5: anim 0` | PASS: state (+0xF3A4) 2 -> 3 (attack) 9 times in 35 s; state 2 lasts 1.1-4.5 s, never stuck. The walk frame field was not readable in my part reads (unchecked). |
| 155 `every 0.25: anim 0` + `every 0.5: anim 3` | It attacks repeatedly (8 times). In state 2, anim 3 shows in about 10% of samples (205 of ~2100), so state 2 does not fully ignore it. Partial. |
| 156 Frozen Shade `every 0.5: anim 0` | At 140 px away and 135 px above: stays in state 1, no attack. Close (80 px, same height, a156b): 1 -> 3 (shot, 5.1 s) -> 1 -> 4 (dash: anim 1, 0, 2, 0, 3) -> back to 1 at 22.8 s, and again at 33 s. The dash completes. Anim 0 also shows inside state 4, between its animations (the item says only states 0/3). Mostly PASS. |
| 157 Nova Skeleton | PASS: +0xF444 cycles 3 -> 4 -> 5 -> 6 -> 7 -> 3 every ~7.3 s (beam states 4-6), 5 full cycles, none stuck. Anim 0 is also seen in state 3 (its walk), not only in states 0/7. |
| 157 Amalaric Sniper | PASS: +0xF3A4 cycles 5 -> 8 -> 5 every ~5.3 s (6 cycles) while it moves left on a ledge; state 9 not seen. |
| 158 Malachi | Casts in a loop: 0 -> 3 (+0xF3AC sub 4, 5, 6, 7) -> 0 every ~4.2 s, 8 cycles, none stuck. No hop or melee at 140 px (x constant). Partial (melee and landing not triggered). |
| 159 Skeleton mode 2 `every 0.2: anim 0` | PASS: anim 0 loops with its natural cycle end every ~0.48 s (play/cycle flags), not restarted every 0.2 s. (It did not walk: the script has no move.) |
| 160 | Dead Warrior `walls off + gravity off`: sinks from y 700 to 739.6 between 5.9 and 10 s (about 40 px into the floor), then stays there; it does not fall through. Moldy Corpse with the same script: stays at 736, PASS. Dead Warrior with `move stop` added: stays at 699-700, PASS. |
| 161 | Moldy Corpse `jump 48`: rises 46.2-48.3 px each time, PASS. Axe Knight `every 2: jump 48` while approaching: rises 47.7-49.0 px, PASS (some jumps that land during its attack are only 6-7 px hops). **Dead Warrior `jump 48`: rises 28 / 39 / 46.3 / 24.8 px plus 3-5 px hops**: its own glide (anim 2) sets vy to about +15 mid-jump and cuts the rise. Partial. |
| 165 Moldy Corpse `walls off + gravity on + jump 48` | The first jump rises 46.8 px (PASS); then, with walls off, it falls through the floor and out of the level (y 19211 at the end). |
| 166 `attack 1` then `anim 1` (mode 2) | PASS. Skeleton: anim 1 with loop 0 (plays once, ends after ~1.3 s), then `anim 1` again -> loop 1 (loops), each cycle. Axe Knight: anim 1 stays a one-shot (loop 0) each time. |
| 129 `attack own` (mode 1, every 3) | The request bytes are set every 3 s and taken the next frame, for all three: Skeleton Gunman +0xF3BD, Nova Skeleton +0xF494, Man-eating Plant +0xF3F5 (13 times each). The Nova Skeleton's beam shows clearly in the frames; the Gunman's bullet and the Plant's seed are too small to confirm at this capture size. No crash. |
| 168 DLC clone gravity (Grave Ghoul u4g7s, modules rebuilt 18:15) | **FAIL for gravity.** Gravity 0.5 and 2.0 both read +232 = 1.0 on the stand-ins (found via +62424), and the jumps are identical (rise 47.5-49.5 px, 0.38 s to the apex, 0.78 s in the air) for 0.5 and 2.0. The jump height itself is right (~48 px). The no-AI variant never left the floor, so there was no fall to compare. |
| 207 | Not run (no stage clear). |

Restored after slot 9: no editor packages, hodmods and dlc_packages.txt byte-identical to the 19:16 backup, dxgi.dll 932d8ea9
(as found at the start of the slot). Servers stopped, no game running, the slot's test levels deleted.

# Game test results 2026-11-22: part 30, slot 1 baseline boot of the combined tree on Wrexxial v0.6.0 (18:15-18:20 KST)

**PASS, no boot problem.** All new game mods off (loader list: charlotte-jump-kick, charlotte-triple-jump, collision-shapes,
sound-heap, none on), HOD_COLLSHAPES unset in every start, standard proxy dxgi.dll md5 39234e43 left in place (not swapped).
Backed up first (no editor packages installed, hodmods, dlc_packages.txt, dxgi.dll) and restored byte for byte. Runner:
scratchpad gt15\slot1.py; logs and screens in gt15\slot1.

| Start | Result | Evidence |
| --- | --- | --- |
| 1. Editor's Play of a plain level (no custom enemies, no Extended collision) | PASS | Exported as Play's copy (HoDEditor_31, stage31_99, needs_hodmods []), POST /api/play: status code 0 "started stage31_99 in 10.7 s"; the stage is on screen (slot1_screens.png); alive 15 s more, then closed. hodproxy.log: "hodproxy 2 ...", "fastplay: armed by Play", "modules: built for rexruntime.dll 6AF3B5DA 00D40000; running ... match", "hook: rexruntime.dll!RegisterRecompiledModule hooked (0 module(s) to add)", "baseclones: stage hook in place", "bcx: no hodmods\baseclones.txt at start ...", "fastplay: hooks in place (logos, title)", "(menus)". **No "collshapes" line.** |
| 2. Mod Loader start, every new mod off (modloader.py on port 8821, POST /api/launch) | PASS (boot) | "starting the game: your chapters are checked once it reaches its main menu"; the game reached its title screen ("Press the START button"), alive 30 s, then closed. hodproxy.log: the same hook lines, stage hook in place, **no "collshapes"**. Note: the loader's chapter check reported "not in the game's chapter list: zz_test_slot1_plain (stage31_99) ... (the game did not list 5 official DLC chapters: stage00_03, 00_04, 00_09, 00_10, 00_11)" 20 s after the start, while the game sat on its title. That is my run-1 Play copy, still installed then, and a list read before the save loaded; nothing to do with the boot. |
| 3. Plain game start (gamepaths.launch_command: harmonyrecomp.exe --mnk_mode=true, game/update/user data roots) | PASS | Title screen, alive 30 s, then closed; hodproxy.log as above, **no "collshapes"**. Runtime logs of all three: no error/exception lines. |

Owed item 224 (boot without HOD_COLLSHAPES): PASS on all three starts.

Restored: Play copy HoDEditor_31 + header removed (none were there before); hodmods and dlc_packages.txt byte-identical;
dxgi.dll 39234e43. Servers stopped (editor 8811, loader 8821), no game running.

# Game test results 2026-11-16: part 29, 0.3.0 package: clone kit setup + Build modules for M4 Spikelet on Wrexxial (18:48-18:58 KST)

**All PASS.** A fresh copy of dist\HoD-Editor-0.3.0-ALPHA.zip in the scratchpad, set to recomps\wrexxial\game with its
own `hodtools.exe use-game` (paths.json in the package). Library built with `hodtools.exe extract-library`
(2 min 33 s, from Wrexxial's assets). Compiled server `hodtools.exe editor-server --port 8811`, driven through the
package's enemies.html in the desktop app's browser pane. Spikelet imported as in part 28 (POST /api/enemylib/import with a
.hodenemy exported from the checkout library).

| Step | Result | Key lines |
| --- | --- | --- |
| Build modules **before** the kit (as asked) | **PASS for the art + XEX + store part (the capstone path)**; no module built (expected) | build log (2 s): **"DLL_APD3Z: art 6 frames on 1 page(s), XEX 200704 bytes, 369 functions"**; result `store` = the package's own projects\enemymods\DLL_APD3Z\own, `xex` 200704, `functions` 369, `box` (-8,-22,8,1), art {frames 6, pages 1, rows 1}, no warnings. **The package's store was rewritten** (own\DLL_APD3Z.xex, own.json, portrait.dds, sprites\c/f/p_apd3z.* from 18:51:39 at import to 18:52:05). No "No module named capstone", no DLL error. skipped: dojutsu "codegen is missing (...\HoD Editor Files\external\rexglue-sdk\out\win-amd64\rexgluerd.exe)", wrexxial "clone building is not set up for Wrexxial's v0.6.0 (Enemy Maker: Set up clone building…)". |
| Set up clone building… (package's own dialog) | **PASS** | The dialog lists the steps: harmonyrecomp-package.zip (24 MB) and harmonyrecomp-toolchain.zip (140 MB) "asks first", from https://github.com/Wrexxial/HarmonyRecomp/releases/download/v0.6.0/..., and **"done Microsoft C++ components: Visual Studio's C++ build tools 14.44.35207 and a Windows SDK are installed (C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools)"**. So **no Microsoft license question appeared** and nothing system-wide was installed. Start, then two questions: "Download harmonyrecomp-package.zip (24 MB) from Wrexxial's official v0.6.0 release on GitHub (...)?" -> Download (24 MB); "Download harmonyrecomp-toolchain.zip (140 MB) ...?" -> Download (140 MB). Both are covered by your yes; there were no other prompts. Log: "harmonyrecomp-package.v0.6.0.zip: 25338203 bytes, SHA-256 75a7a427... (the release's)", "harmonyrecomp-toolchain.v0.6.0.zip: 147199338 bytes, SHA-256 8ecb630d... (the release's)", unpack, build.py [1/5]..[4/5] (codegen with the release's rexglue.exe), cmake --preset win-amd64-release, "Kept 30 items (227 MB), removed 52 (390 MB)", **"Clone kit ready: 227 MB (617 MB at most while it was made), 29 s"**. |
| Build modules with the kit (Wrexxial) | **PASS** | 20 s: "DLL_APD3Z: art 6 frames on 1 page(s), XEX 200704 bytes, 369 functions", "Wrexxial's HarmonyRecomp: building", "codegen (Wrexxial's HarmonyRecomp, clone kit v0.6.0)…", "compiling 3 sources…", "linking…"; result built ["wrexxial"] (dojutsu still skipped: codegen missing, which a Dojutsu release can't have). New wrexxial\harmonyrecomp_DLL_APD3Z.dll (130 048 bytes, md5 1b5f21d8, 18:54:39) and DLL_APD3Z.wrexxial.json. No capstone or DLL errors. |
| Test in game (Wrexxial) with the fresh module (lock 18:55-18:58) | **PASS** | The tools deployed the new module (hodmods\modules\harmonyrecomp_DLL_APD3Z.dll md5 1b5f21d8); hodproxy.log "modules: registered dll/enemy/dll_apd3z.dll"; runtime log "Registered recompiled module: pe='dll_apd3z.dll' ...", "Registering module: dll/enemy/dll_apd3z.dll (code_base=87410000)". Two Spikelets (x 384 / 544, y 1039) walk, then bite (state 3 for 0.69 s -> 4 with say +1 "done" -> 1 s rest), repeating. |

**Kept for reuse (as asked):** the package copy with the kit in
C:\Users\<you>\AppData\Local\Temp\claude\5884175b14474b45\6a38c08c-66fc-47a5-a678-60e05e914204\scratchpad\pkg030kit
(665 MB in all; the kit at HoD Editor Files\work\clonekit\wrexxial-v0.6.0 is 231 MB, and the downloaded release zips in
HoD Editor Files\work\clonekit\downloads are 165 MB). It is set to Wrexxial and has its own library and the imported
Spikelet.

Restored: Wrexxial hodmods (the package's module gone), dlc_packages.txt and dxgi.dll (md5 78f69047, as found at 18:55:
newer than earlier today, so another session updated it) are byte-identical to the 18:55 backup; HoDEditor_09 + header
removed. Dojutsu was not touched (HoDEditor_31 in place). Server stopped, no game running, browser tab closed.

# Game test results 2026-11-16: part 28, the 0.3.0-ALPHA package's Enemy Maker buttons (release layout) + Fire Demon copy (17:17-17:41 KST)

**Package:** dist\HoD-Editor-0.3.0-ALPHA.zip, unzipped into a fresh scratchpad folder (deleted afterwards). I set it to the
release Dojutsu install with its own compiled `hodtools.exe use-game runtime\release\HarmonyRecomp-windows-amd64\harmonyrecomp.exe`
(it wrote the package's own paths.json, layout "release"). The library was built with `hodtools.exe extract-library`
(1 min 59 s: 86 enemies, 54 gimmicks). The compiled server ran as `hodtools.exe editor-server --port 8811` (the server
HoD Tools.exe starts on 8765, put on a spare port as the test rules ask) and was driven in the desktop app's browser pane
(enemies.html), clicking the package's own buttons. The checkout's server.py was not used.

| Step | Result | Details |
| --- | --- | --- |
| 1. Import M4 Spikelet | **PASS** | Exported from the checkout library (enemylib.export_pack -> M4_Spikelet-apd3z.hodenemy: enemy.json, 6 PNGs, own/ XEX + sprites, modules/dojutsu + modules/wrexxial). Imported through the package's import call (POST /api/enemylib/import with the file as a data URL, what the Import button sends): "ok", id apd3z, notes "brought its build (its XEX...)", "brought its module for dojutsu...", "brought its module for wrexxial...". It lists as "M4 Spikelet · made from scratch". |
| 2. Build modules | **FAIL (not built) on both recomps**. The capstone path was not reached | Dojutsu: "Modules built for nothing; not built: dojutsu (codegen is missing (...\HoD Editor Files\external\rexglue-sdk\out\win-amd64\rexgluerd.exe)); wrexxial (the kit is for Wrexxial's HarmonyRecomp; Dojutsu's release has no build files to make one from (its clones are built from a checkout of its sources))". With the package switched to Wrexxial v0.6.0: "...not built: dojutsu (codegen is missing (...rexgluerd.exe)); wrexxial (clone building is not set up for Wrexxial's v0.6.0 (Enemy Maker: Set up clone building…))". Setting the kit up downloads ~170 MB (+ MS C++ components), which needs your OK, so I didn't run it. The imported .hodenemy's prebuilt modules stayed and were used below. |
| 3. Test in game, **Dojutsu release** | **FAIL** | The page: "Starting the game straight into the test room (about 11-13 s)..." then "Play could not start the stage: game window not found"; package work\play_chapter.log "fast start asked of the HoD proxy", "game window not found"; no harmonyrecomp process in 4 min. The package's Play passes `--launch [powershell ... -File runtime\release\...\Setup-Harmony.ps1]` (the release layout). **Cause found:** started on its own, Setup-Harmony.ps1 opens a "**HarmonyRecomp Player Name**" dialog ("Choose a player name"), because %LOCALAPPDATA%\HarmonyRecomp\launcher-profile.cfg has HARMONY_USER_NAME empty. The game starts only after that dialog is answered. I closed the dialog without entering anything. With HARMONY_USER_NAME set in the process environment, the same command started the game in 1 s. A second package try with that variable in the server's environment still ended "game window not found"; not explained (the launcher is started detached). |
| 3b. Test in game, **Wrexxial v0.6.0** (package switched with use-game) | **PASS** | The game started in 2.5 s; play log "window 0.4 s, main menu 7.7 s, lobby set 9.3 s, single player 9.9 s, started by the HoD proxy 10.5 s"; page "In the game: M4 Spikelet's test room (chapter 32). Walk right to meet it." Memory: two Spikelets (vtable 0x8740124C) at x 384 / 544, y 1039, walk (state 1), bite (2 -> 3 for 0.68 s -> 4 with say +1 "done", rest 1 s) repeatedly when the player is near. |
| 4. Preview in game, **Wrexxial** (Behaviour tab, layout "Same level", 240 px, toward, character **Maria**) | **PASS** | The button's confirm ("Start the game in a "Same level" room with M4 Spikelet, playing as Maria? ... the level editor's Play copy (chapter 32) is replaced") answered yes; play log as above (10.5 s); the HUD shows Maria; one Spikelet at x 440 walks to her and bites (state 3 0.68 s, say 1..7, rest 1 s) repeatedly. |
| 4b. Preview in game, Dojutsu | NOT RUN | It uses the same launch as 3. |
| 5. Wrexxial | done as 3b / 4 | |

**Fire Demon (optional):** checkout tools on Dojutsu: frdm copy 'tfd', rows 0-15 all magenta, placed alone (x 560). hodproxy.log
"frdm.090: sprite file 2ifrdm00.opd", "draws from DLC01:data/opd/enemy/frdm_090/2ifrdm00.opd". All parts are shown and
animated in every frame (body, head flames, flapping wings, legs); nothing is missing after the rename. The wings are
magenta. Body, head and flames keep the stock red/orange, which is expected if those parts draw from other rows or a
fixed path. No crash (frdm_zoom.png).

Restored:
- Dojutsu: the editor session's HoDEditor_31 + header and runtime\release hodmods are byte-identical to the 17:20 backup;
  dxgi ef4a5011; HoDEditor_09 removed.
- Wrexxial: hodmods (the package's Spikelet module removed), dlc_packages.txt and dxgi ef4a5011 are byte-identical to the
  17:36 backup; HoDEditor_09 + header removed.
- launcher-profile.cfg untouched (the name is still empty).
- The package copy and the .hodenemy export are deleted; servers stopped, no game running, browser tab closed, checkout
  tools on --default.

# Game test results 2026-11-16: part 27, the Axe Knight copy's thrown axe with every palette row recoloured (Dojutsu, 16:50-16:57 KST)

1 start, no crash. Copy 'tac' of axe_am with **all 256 rows x colours 1-15 = #ff00ff** (3 840 entries: the whole
C_AXE_AM.COL bank), placed **alone** (x 400, no stock Axe Knight), 30 s of frames every ~0.08 s. Installed through
Play's export, with the per-copy names: "bcx: axe_am.090: sprite file 2iaxe_am.opd", "draws from
DLC01:data/opd/enemy/axe_am_090/2iaxe_am.opd". Evidence: scratchpad gt15\ax_all, ax_all_sheet.png.

- **Body:** fully magenta in every frame (walk, guard, throw pose).
- **Thrown axe: still silver with red** (the stock colours) in every throw seen (about 12, 14 and 22 s). It flies and
  hits the player (the player's hurt flash at about 13 s). It is not magenta, black or missing.
- So the thrown axe does not take its colours from the copy's palette bank at all, even with every row changed and no
  stock Axe Knight in the stage. It must be drawn from another sprite set with its own palette. Candidates: the stock
  data\opd\enemy\axe_am folder under its fixed stock name, or a shared common set such as data\opd\common p_com00/01
  with c_com00/01.col.
- **The runtime log can't say which:** it records only failed opens. There is no line for any axe or common opd file
  in this run (the stock HD files exist, so they open without a log line), and no failed open for the copy's folder
  either.

Restored: Dojutsu Play slot = the editor session's HoDEditor_31 ("own wall picture test") + header, byte-identical to the
16:51 backup; my HoDEditor_09 removed; hodmods byte-identical; dxgi.dll ef4a5011 as found. Server stopped, no game
running, zz_test_col.json deleted, tools on --default.

# Game test results 2026-11-16: part 26, Enemy Maker "Test in game" / "Preview in game" (214/215) and the Axe Knight throw (Dojutsu, 16:11-16:27 KST)

## 214 / 215: the Enemy Maker's buttons for "M4 Spikelet": NOT REACHED (the game never started in this checkout)

I opened the Enemy Maker page (http://127.0.0.1:8811/enemies.html, editor server on 8811) in the desktop app's browser
pane and selected "M4 Spikelet" ("made from scratch · DLL_APD3Z").
- **Status / refusals:** both buttons are enabled with no refusal: "Test in game" (title "Start the game in a small test
  room with this enemy (saves first)") and "Preview in game" (in the AI preview). The AI status reads "OK: 5 states, 109
  bytes of code of 61440."
- **Test in game**, tried 3 times with the server started three ways (hidden, normal console, and in the foreground of
  a PowerShell tool job). Each time the page said "Starting the game straight into the test room (about 11-13 s)...",
  the server ran /api/enemylib/arena, /api/game/stop, /api/export and /api/play?stage=stage09_99, and play_chapter.log
  read "fast start asked of the HoD proxy" then "game window not found". **No harmonyrecomp process ever appeared**
  (polled every 0.5 s for 4 minutes). The page ended with "Play could not start the stage: game window not found".
- **Why:** in this checkout (`library.PATHS["layout"] == "dev"`, no paths.json) the server does not pass `--launch` to
  play_chapter.py (server.py: "the checkout runs its own run-game.ps1"). play_chapter then starts
  `run-game.ps1 -Exe build\runtime\harmonyrecomp.exe` (the checkout's own build), and that never started a game from
  here. My own runs pass `--launch` with gamepaths.launch_command and work. The same Dojutsu "game window not found"
  was noted for the editor's preview_in_game earlier. It is specific to the dev checkout: a release layout passes
  --launch.
- **Side effect:** the button's install step put the current proxy and the Spikelet module next to the checkout's build:
  build\runtime\dxgi.dll (ef4a5011, 16:13), hodmods\modules\harmonyrecomp_DLL_APD3Z.dll, a "module ..." line in
  hodmods\modules.txt, and hodmods\fastplay.json. I removed the module, its modules.txt line and fastplay.json. I had no
  backup of build\runtime's earlier dxgi.dll, so it stays at the current proxy.
- **Preview in game** was not tried: it uses the same launch path.

## Axe Knight throw (stock axe_am x 360 + magenta copy 'tac' x 440, row 0 magenta; 30 s, frames every ~0.07 s)

Both throw their axes at the player (stock: 11.0-11.6 s, the axe flies left and comes back; the copy: about 12.0-12.7 s). **Both
thrown axes are drawn, silver with red, the stock colours, for the copy too** (ax_throw_zoom.png). They are not black or
missing. The copy's body is magenta. The axe's colours don't come from palette row 0 (the only row this copy changes),
or the axe uses the stock set. A copy with every row recoloured would tell which. No crash.

Restored: Dojutsu Play slot = the editor session's HoDEditor_31 ("own wall picture test") + header, byte-identical to the
16:12 backup; my HoDEditor_09 removed; runtime\release hodmods byte-identical; dxgi.dll ef4a5011 as found. build\runtime
as above. Server stopped, no game running, browser tab closed, zz_test_col.json deleted, tools on --default.

# Game test results 2026-11-16: part 25, old-proxy fallback and an older (pre-rename) package (Dojutsu, 15:43-15:49 KST)

3 starts on Dojutsu, **no crash**. Zombie levels from part 24's specs (stock zombi x 520, magenta copy 'tzc' x 720, or the
copy alone). Evidence in scratchpad gt15\old_z, old_za, p223 (logs, frames) and old_z_zoom.png, old_za_full.png,
p223_zoom.png.

## 1. Old proxy with a renamed package (reviewers' open point)

Installed with the current tools (export + gamepaths.keep_listed): baseclones.txt = "clone zombi.090 0 1 -" plus
"opd zombi.090 2izombi.opd"; the copy's folder holds 2izombi.opd / .col / .csr. Then I put the old proxy
(scratchpad dxgi_before.dll, md5 4c81b12e, the pre-fix build) in place of dxgi.dll. I started with `play_chapter
--no-proxy-start`, so nothing synced the current proxy back.

| Run | Result |
| --- | --- |
| stock + copy (old_z) | **No crash**, alive 12 s. hodproxy.log: "bcx: line 4 refused: unknown" (the opd line), then "zombi.090 draws from DLC01:data/opd/enemy/zombi_090/p_zombi.opd". Both zombies are visible, **both in the stock colours**: the copy shares the stock set, not invisible. |
| **copy alone (old_za)** | No crash, but **the copy is invisible**: the runtime log has "[NtCreateFile] FAILED: path='DLC01:\data\opd\enemy\zombi_090\p_zombi.opd'", and no zombie appears in 11 s of frames (only the player). With no stock zombie in the stage there is no shared set to fall back on. |

So with the old proxy, a renamed copy beside a stock one falls back to the stock look. **A renamed copy with no stock
enemy of its class in the stage is invisible.** That only happens if the old proxy stays in place: Play and
keep_listed put the current proxy next to the game on every install, and the fast start syncs too.

## 2. Item 223: an older package (stock file names, no opd key) with the current proxy

I made the package by hand from a fresh export: in HoDEditor_09\data\opd\enemy\zombi_090 I replaced 2izombi.opd with the
stock p_zombi.opd and renamed 2izombi.col -> c_zombi.col (the recoloured palette) and 2izombi.csr -> f_zombi.csr
(byte-equal to stock). I removed the "opd" key from data\enemy\custom_enemies.json "installed". This is the state a
pre-fix install left.

- `enemyproxy.sync` (current tools): notes/problems = "zombi.090 (HoDEditor_09): its sprite files have the stock names,
  so it shares one look with the stock enemy in a stage that has both: install its level again so it keeps its own look
  beside stock enemies". baseclones.txt = "clone zombi.090 0 1 -" with **no opd line**. Proxy ef4a5011.
- In game (p223): hodproxy.log "bcx: zombi.090: sprite file p_<stem>.opd (shared with the stock enemy)", "draws from
  DLC01:data/opd/enemy/zombi_090/p_zombi.opd". Both zombies are **stock-coloured** (the shared look, as item 205). No
  crash, alive 11 s. **PASS.**
- I didn't run "install it again", since part 24 already covers a fresh install.

Restored: Dojutsu Play slot = the editor session's HoDEditor_31 ("own wall picture test") + header, byte-identical to the
15:44 backup; my HoDEditor_09 removed; hodmods byte-identical; dxgi.dll = the current proxy ef4a5011 (as found). Server
stopped, no game running, zz_test_col.json deleted, tools on --default. Wrexxial not touched.

# Game test results 2026-11-16: part 24, per-copy sprite names ("fix 1") with the new proxy (14:38-14:47 KST)

**All PASS: a recoloured copy and a stock enemy of the same class now show their own looks together, in both placement
orders, on both recomps.** 12 starts (2 boot checks + 10 Play installs), no crash. The levels were installed through
Play's export with the new finalize (renamed sprite files + the "opd" line in baseclones.txt) and the new proxy
(tools\bin\hodproxy\dxgi.dll, md5 ef4a5011, 2026-11-16 14:31).

| Item | Result | Evidence (scratchpad gt15\sn_*, snw_*; sheets sn_z_zoom.png, sn_ax_zoom.png, snw_zoom.png) |
| --- | --- | --- |
| 216 boot check, Dojutsu | PASS | `boot.py 25`: alive after 25 s; hodproxy.log "hodproxy 2 ...", "modules: ... rexruntimerd.dll 6AD44AE7 00EB7000: match", "hook: ... RegisterRecompiledModule hooked", "baseclones: stage hook in place". Dojutsu already had ef4a5011 when I arrived. |
| 216 boot check, Wrexxial v0.6.0 | PASS | deployed by the tools (gamepaths.keep_listed -> enemyproxy.sync, f202a70c -> ef4a5011), then `boot.py 25 wrexxial`: alive after 25 s; "modules: ... rexruntime.dll 6AF3B5DA 00D40000: match", hook and stage hook lines. |
| 217 zombie, stock first | PASS (both) | a normal zombie (x 520) and a magenta one (x 720) on screen together. hodproxy.log "bcx: zombi.090: sprite file 2izombi.opd", "draws from DLC01:data/opd/enemy/zombi_090/2izombi.opd" (Wrexxial: DLC13:). Runtime log opens both D:\data\opd\enemy\zombi\p_zombi_* and DLC..:\data\opd\enemy\zombi_090\2izombi_* (item 205 before: only the stock folder). |
| 218 zombie, copy first | PASS (both) | the copy (x 520) magenta, the stock (x 720) stays stock; both folders opened. |
| 219 zombie, copy alone | PASS | magenta, rises and walks like a stock zombie; no missing frames; only the copy's folder opened; no "refused" line. |
| 220 two copies + stock | PASS | magenta (x 420), stock (x 600) and green (x 780) together. Two names: "zombi.090: sprite file 2izombi.opd", "zombi.091: sprite file 2jzombi.opd"; folders zombi_090\2izombi_* and zombi_091\2jzombi_* plus the stock folder. |
| 221 Axe Knight pair | PASS (both orders; Wrexxial stock-first too) | a stock Axe Knight (blue, red plume) and a magenta one together in both orders; alone: magenta. "axe_am.090: sprite file 2iaxe_am.opd". No black or missing parts in the frames. The axe throw was not seen: no throw happened in 10 s without the player near. |
| 222 Wrexxial | PASS for 216, 217, 218, 221 (stock first) | as above |
| 223 old package | NOT RUN | optional |

Note: the code is "2i"/"2j" for the Play slot (package 9, slots 0/1), as sprite_code gives (base 36 of 9 x 10 + k = 90 -> "2i").

Restored: Dojutsu Play slot = the editor session's HoDEditor_31 ("own wall picture test") + header byte-identical to the
14:39 backup; my HoDEditor_09 removed; hodmods byte-identical; dxgi.dll ef4a5011 as found. Wrexxial: HoDEditor_09 +
header removed; hodmods and dlc_packages.txt byte-identical to the 14:39 backup. **Its dxgi.dll is now the new proxy
ef4a5011** (was f202a70c): it passed the boot check and all runs, and the tools would deploy it on the next Play
anyway. Tools on --default, my servers stopped, no game running, the run level zz_test_col.json deleted.

# Game test results 2026-11-16: part 23, M4 Spikelet on both recomps, 205 (copy colours vs stock), 206 (Ectoplasm rows) (14:02-14:13 KST)

10 starts (6 Dojutsu, 4 Wrexxial), **no crash**. Installed through Play's export (Play slot HoDEditor_09). Before
installing I backed up each game's state as found (Dojutsu: the editor session's HoDEditor_31 "own wall picture test" + header +
hodmods + dxgi; Wrexxial: dxgi, hodmods, dlc_packages.txt), and I put it back afterwards (diff/cmp identical). Memory
reads every frame (scratchpad gt15\run_m4.py: the DLL_APD3Z vtable is found at run time as **0x8740124C**, the AI fields
as item 202: state +17740, say count +17780) plus frame captures. Evidence in gt15\m4k, m4n, m4kw, m4nw, c205_*, c206 and
the sheets m4k_zoom.png, m4n_hp.png, c205_zoom.png, c206_zoom.png.

## M4 Spikelet (208-213)

| Item | Result | Evidence |
| --- | --- | --- |
| 208 install / load | PASS (both) | Played through the export (the editor's Play path, not the editor UI). modules.txt "module dll/enemy/dll_apd3z.dll\|dll_apd3z.dll\|modules\harmonyrecomp_DLL_APD3Z.dll"; runtime log "Registering module: dll/enemy/dll_apd3z.dll (code_base=87410000)", "registered 369 functions" (both); no trap. |
| 209 look and patrol | PASS | Purple body, yellow back spikes, white eye (m4k_zoom.png); y 1007.0 throughout; walk vx +/-30 (0.5 px/frame = 30 px/s); P paced to its block, A patrolled 410..900 (Dojutsu pen run). Mirroring: the side field flips -1/+1 with direction; frames show it facing its walk direction. |
| 210 anim_done on the non-looping bite | **PASS (both)** | State sequence per bite: 2 (bite) -> 3 (biting) for **0.68-0.70 s** -> 4 (rest) with the say count +1 ("done") exactly at the switch -> 1.03-1.04 s rest -> 0/1 (walk) -> bite again. Dojutsu A: bites at 8.45, 10.21, 11.97, 13.76, 19.06, 20.81, 22.57, 24.34 s, say 1..8, each biting phase 0.68 s. P in the pen: the same. Wrexxial: identical timings (biting 0.69-0.70 s). Never looped, never "done" early, always left the bite. The lunge frame shows the body pushed forward (m4k_zoom.png, 7.35 s). The "done" speech text was not checked in the frames (memory only). |
| 211 touch damage via box 0 | PASS (both) | Player HP drops by 10 each time (attack 12 vs Soma's defence): Dojutsu at 9.50 (A resting), 19.40 (during the lunge, 0.34 s into biting), 20.68, 21.91, 25.57 (resting), 24.35 (bite start): 303 -> 293 -> ... -> 253. Wrexxial: 9.46, 10.69, 19.28 (lunge), 20.54, 23.00, 24.23, 25.49. So contact hurts while resting and during the lunge. A pure walking contact was not isolated (the Spikelet bites first whenever the player is within 56 px). |
| 212 pen kill | PASS (both) | P bites at the block between rests while Soma hits it: HP 30 -> 21 -> 12 -> 3 -> -6 (4 hits, 9 each; Dojutsu 8.34-12.39 s, Wrexxial 8.29-12.36 s). It vanishes, **drops nothing** (as recorded), no hits land after. Points: the heap diff found a 0 -> 200 word, not 150, so the points were not confirmed. |
| 213 Wrexxial | PASS for 208, 210, 211, 212 | as above |
| 214 / 215 Enemy Maker "Test in game" / "Preview in game" | NOT RUN | these need the editor UI |

## 205: a recoloured copy beside a stock enemy of the same class (zombi)

Copy "tzc" of zombi, rows 0-9 all #ff00ff; placements at x 520 and x 720 on the floor.

| Run | Placement order | Seen | Folder the game opened (runtime log) |
| --- | --- | --- | --- |
| stock first | zombi (520), copy (720) | **both stock-coloured** (the copy too) | only D:\data\opd\enemy\zombi\ |
| copy first | copy (520), zombi (720) | **both magenta** (the stock zombie too) | only DLC01:\data\opd\enemy\zombi_090\ |
| copy alone | copy (720) | magenta | DLC01:\data\opd\enemy\zombi_090\ |

**General, not only the Ectoplasm:** the game loads one sprite set per class per stage, from whichever instance of
that class is placed first. Every instance of the class then draws with it, stock or copy alike. The proxy logs "zombi.090
draws from DLC01:data/opd/enemy/zombi_090/p_zombi.opd" in all three runs, but that only takes effect when the copy is the
first of its class. Copies with own colours therefore look right only when no stock enemy of that class is placed
before them. If the copy comes first, the stock ones take the copy's colours.

## 206: which palette rows the Ectoplasm blob uses

fu_he copy alone, rows 2 red, 3 green, 4 blue, 5 yellow, 6 magenta, 7 cyan, 8 white, 9 orange, 10 grey; frames every
~0.06 s for 11 s, the blob's colour classified per frame.

- Only **row 7 (cyan) and row 8 (white)** ever appear. Rows 2-6, 9 and 10 never showed in 11 s.
- The sequence from the first visible frame (4.70 s): cyan 4.70-5.66 (~1.0 s), white 5.73-5.99, cyan 6.05-6.11,
  white 6.17, cyan 6.23-6.60, white 6.66-6.92, cyan 6.98, white 7.04, cyan 7.10-7.54, white 7.60-7.85,
  cyan 7.91-8.47, white 8.53-8.89, ... then mostly white from 10.18 on. It alternates in roughly 0.3-0.6 s holds, with
  single-frame flickers between them.
- With part 22 (row 8 green: green 37% of frames, red otherwise), this shows the blob alternates between row 8 (the
  shifted row of opd row 7) and row 7 itself. Recolouring both rows 7 and 8 should colour it fully. Rows 2-6 (the
  stock's rotating reds/blues) are not the blob's idle/float palette here, maybe its hit or death effect (not seen).
- The draw-row field in memory was not looked for.

Restored: Dojutsu Play slot = the editor session's HoDEditor_31 + header byte-identical; my HoDEditor_09 removed;
hodmods byte-identical to the 14:02 backup; dxgi 4c81b12e unchanged. Wrexxial: HoDEditor_09 + header removed, hodmods
and dlc_packages.txt byte-identical to the 14:11 backup, dxgi f202a70c. Tools on --default; my servers stopped; no
game running. Test levels zz_test_m4_near and zz_test_col_* deleted (zz_test_m4_ui.json kept: it is yours).

# Game test results 2026-11-16: part 22, Ectoplasm (fu_he) palette shift check (Dojutsu, 08:55-09:01 KST)

**Row 8 is read: the shift of +1 is right for part of the blob's animation, but not for all of it.** I also found two
other effects. 3 starts on Dojutsu, no crash.

Setup: a test level (projects\zz_test_ecto.json, deleted afterwards) built from test_level_bosses. It holds a base-game
copy of fu_he, "tfh", with art colors {8:1..8:15 = #00ff00} (later 7:1..7:15), in the level's custom_enemies (the same
backend the Enemy Maker uses). Placements: a stock fu_he at x 520 and the copy at x 720, both at y 620, player at x 160.
Installed through Play's export (Play slot HoDEditor_09). Before installing, I backed up the editor session's Play slot
(HoDEditor_31 "own wall picture test", exported 08:51) exactly as found.

| Run | What | Result |
| --- | --- | --- |
| ec8 | stock + copy, copy row 8 green | **Both blobs look the same**: red/pink, cycling, no green in any frame (ec8_zoom.png). The package is right: data/opd/enemy/fu_he_090/c_fu_he.col has row 8 = all 001F00 (green) and every other row = the stock bank; hodproxy.log: "bcx: fu_he.090: no AI, own sprites", "draws from DLC01:data/opd/enemy/fu_he_090/p_fu_he.opd". But the runtime log shows only the stock folder (D:\data\opd\enemy\fu_he\...) being opened, never fu_he_090. |
| ec7 | stock + copy, copy row 7 green | the same: both look stock, no green (ec7_zoom.png) |
| ec8c | **the copy alone**, row 8 green | the runtime log now opens DLC01:\data\opd\enemy\fu_he_090\... and **the blob turns bright green in 31 of 84 frames**, red in the other 53. It flips between green and red over time (ec8c_zoom.png). |

Findings:
1. **The +1 shift is right for row 8**: whatever frame shows green is drawing palette row 8, which the .opd calls 7.
   The stock row 8 is 1F0000 (blue) then reds/oranges ("orange with a blue edge").
2. **The blob cycles through palette rows.** The red frames (about 60%) use other rows. Stock rows 2-6 are rotations of the
   same five reds/blues (a palette-cycling animation), and row 7 is close. So recolouring only row 8 recolours the
   blob only part of the time. To recolour it fully, all the cycled rows (2-8?) need the colour. Animation 6 (row 9 -> 10)
   was not seen separately in these 14 s captures.
3. **A copy placed beside a stock Ectoplasm shows the stock look**: with both in the level, the game loads the sprite
   set once (the stock folder) and the copy uses it. Its own recoloured folder is never opened. Alone, the copy loads
   its own folder.

Restored: the editor session's Play slot HoDEditor_31 and its header are back byte for byte (diff -r identical). My
HoDEditor_09 and its header are removed. hodmods is identical to the 08:57 backup (modules empty, no baseclones.txt).
dxgi.dll unchanged (4c81b12e). Test level deleted, server on 8811 stopped, no game running, tools on --default.
Wrexxial not run (no time).

# Game test results 2026-11-16: part 21, why a from-scratch kill seems not to count (Dojutsu, 08:32-08:36 KST)

**Short answer: the kill does count, in memory, at the moment of death. None of the three hypotheses holds.** The count
is lost because nothing writes the save afterwards: Exit Game ("Any unsaved data will be lost") reloads the save
from disk, and killing the process writes nothing. Also, the count goes to the **Play slot's** index (package 9 ->
kills[136]), not package 19's kills[236].

Setup: projects\zz_test_scratch_m3.json installed through Play's export (Play slot HoDEditor_09, package 9,
chapter 32); penned P killed with L (5 hits). Reads every frame (scratchpad gt15\run_kc.py, logs in gt15\kc1 and
gt15\kc2). The stand-ins were found as heap words equal to each DLL object's address, at stand-in + 62424 (stand-in vtable
0x821E1960). 2 starts, no crash.

| Read | Value |
| --- | --- |
| kills[] base | guest 0x829345A0 + 14080 = 0x82937CA0 is right: at the start it holds the save's counts [2]=1, [4]=1, [226]=2, and our kill changed it. (0x82933588 itself starts 00000000 00000000 B13EBABE BABEBABE, not a pointer.) |
| stand-in +0xC0 (record ptr) | **non-null**: 0x43F0704C (kc1) / 0x43F0724C (kc2), the same for all three Snorts. record+0x40.. = 00000000 00000000 000003E8 0000FFFF 0001005D "DLL_SNOrt" (Potion 1000 per mille, the finalized name). |
| stand-in +0x1C4 (box id) | FFFFFFFF before the AI's first frame. 0x40400000 for P from its first frame through the killing frame (the other two: 0x40400000 / 0x40400001). Back to FFFFFFFF one frame after death. It did not change from frame to frame. |
| stand-in +0x1C0 | 0 until the first hit, then 0x44774767 |
| stand-in +0xF3A1 ("counted") | 0 until death; **1 in the death frame** (t 7.875 s, HP 4 -> -5); stays 1. The other two stay 0. |
| stand-in +466 (dead) | 0 -> 1 in the same frame |
| kills[] at death | **kills[136] 0 -> 1 in the death frame** (both runs). 136 = 56 + (9 - 1) x 10 + 0: the Play slot's package 9, first enemy. sub_82247990 ran and passed all three checks (record non-null, counted byte 0, index < 256). |
| after Exit Game -> main menu (kc2) | within 1 s of the main menu kills[136] was **0 again** (array back to [2]=1, [4]=1, [226]=2) and stayed so for 12 s: the save was reloaded, so the in-memory kill was dropped. The next start (kc2 after kc1) also began with kills[136] = 0: a process kill doesn't save either. |

Hypotheses: 1 (box id differs) no, the id matched and the kill counted. 3 (+0xC0 null) no. 2 (save written later)
is the closest: the in-memory count is right, but it only reaches the save if the game saves after the kill
(presumably at a stage result / clear, sub_82479998, not tested). Quitting through Exit Game discards it. The earlier
"kill-count array unchanged" reads (parts 17-18) compared the start against after Exit/kill, or read index 236.

Not done: a base-game comparison kill (not needed: the array changes at the package formula's index), the compendium
screen itself, and a save after a stage clear.

Restored: Dojutsu Play slot re-exported with the plain level (HoDEditor_31), hodmods\modules emptied (modules.txt
lists none). dxgi.dll left at the current proxy 4c81b12e (= tools\bin\hodproxy). Server stopped, no game running.
Wrexxial not touched.

# Game test results 2026-11-16: part 20, Wrexxial "second stage and back" retest (08:22-08:30 KST)

**PASS.** Setup as part 19 (projects\zz_test_scratch_m3.json installed through Play's export into the Play slot
HoDEditor_09 on Wrexxial). 2 starts (one aborted by me, see below). No crash.

**Why the box would not confirm before:** the "Any unsaved data will be lost. Are you sure?" box on Wrexxial is not
the game's own menu. It is the runtime's XamShowMessageBoxUI, drawn as an ImGui modal ("Message Box", buttons
**Yes** / **No**) in rexglue-sdk src/kernel/xam/xam_ui.cpp (MessageBoxDialog). It does not read the game pad that the mnk
key bindings feed, so Space, Shift, Return and the arrows never reach it. Wrexxial's key bindings (rexglue-sdk
src/input/mnk/mnk_input_driver.cpp defaults; harmonyrecomp.toml sets none) are: A = Space, B = Shift, X = R, Y = E,
Start = Escape, Back = Tab, d-pad = arrow keys, left stick = WASD, LB/RB = Q/F, LT/RT = right/left mouse. **A mouse click on
"Yes" works**, at (563, 378) in the 1280x720 client area: the box's green title bar + (20, 41). A click on the title
bar does nothing (the aborted first run). This is the same box as the "Create save data now?" one the fast start
already clicks.

| Step | Result | Evidence (scratchpad gt15\m3s6w\log.txt, frames, box*.png) |
| --- | --- | --- |
| Stage start | the 3 Snorts (0x40B94660 / 0x40BA8020 / 0x40BBB9E0) | 13.7 s |
| Leave the stage | Escape, Down x5 (Exit Game), Space, then a click on Yes: the box closed, the title -> main menu | 29.4-32.5 s; after_yes shot has no box |
| Another stage | `play_chapter --no-launch --stage stage00_00` -> **Chapter 1** started (the castle in the frames), no Snort objects in memory | 51.5 s, 57.6 s |
| Leave Chapter 1 | the first try clicked the wrong spot (the menu/box sat elsewhere in Chapter 1's frame), so play_chapter refused ("already in a stage"); the retry's box was at the usual place and Yes worked | 65-83 s |
| Back to the test level | `--stage stage09_99` started it again | 103.0 s |
| Snort present and acting | **new** objects 0x40B91120 / 0x40BA4AE0 / 0x40BBB320, HP 40, AI clock restarted at 0, all states 0 -> 1 (pacing): A 829-900+, B 1909-2089 on its platform, P in its pen | 106-120 s |
| No crash | process alive at 120 s, then I closed it | |

Restored: Wrexxial dxgi.dll f202a70c, hodmods files from backup, modules emptied, HoDEditor_09 + header removed,
dlc_packages.txt line removed (CRLF, 13 lines). Tools on --default; my server on 8811 stopped; no game running.
Dojutsu was not touched in this slot. Its dxgi.dll is now md5 4c81b12e (not the b89d4bd9 backup I restored at
02:3x), so another session changed it in the meantime. I left it alone.

# Game test results 2026-11-16: part 19, M3 leftovers (give-up branches, second stage and back) (02:19-02:40 KST)

Same setup as part 18 (Play slot HoDEditor_09, memory reads of the Snort objects, frame captures, keys timed from the AI
clock's start). Test copies of zz_test_scratch_m3.json, deleted afterwards: **_away** (a 2-cell block at cols 44-45,
player starts at x 770 right of it) and **_ledge** (a 3-cell step at cols 70-71 and a 6-cell ledge at cols 72-79,
player starts at x 1040). 9 starts (5 Dojutsu, 4 Wrexxial). **No crash** in any. Evidence: scratchpad gt15\m3a, m3l,
m3lw, m3s3, m3s4w (logs, mem.jsonl, frames) and the sheets m3a_strip.png, m3l_strip.png, m3s2_sheet.png,
m3s3_sheet.png, m3s3w_sheet.png.

| Check | Result | Evidence |
| --- | --- | --- |
| 1. Walk-away give-up (> 260 px) | NOT REACHABLE by walking; the escape gives up through the "> 64 px up" rule instead (PASS for that) | Soma walks at about 100 px/s and Snort runs at 96 px/s (1.6 px/frame), so walking away never opens a 260 px gap. Run m3a (Dojutsu): A noticed (say 1) and ran; the player walked left and jumped (a double jump) over the 2-cell block. While the player was high in the air, A stopped at x 828.6 (st 6 rest, 1.03 s), decided, then trotted home (st 8/9, vx +48) and paced again at 9.65 s. The player then landed ~370 px away. The leash branch (320 px from home) was PASS in part 18. |
| 2. Ledge give-up | PASS (both) | Run m3l (Dojutsu): A noticed and ran toward the player, who jumped onto the step (48 px up, below the ledge). A stopped at x 1018 while the player was in the air (st 6 rest 1.01 s at 7.56 s), then st 7, then st 8/9 home (vx -48), and paced again at 11.03 s. It never went to the base of the step: no freeze or jitter there (one rest, then home, no state flapping). Wrexxial (m3lw): the same sequence (rest at x 1014.6 at 7.57 s, home at 8.62 s, pacing at 10.97 s). Note: the player stayed on the 3-cell step and did not reach the 6-cell ledge, so the give-up came from the jump's height. A did not re-notice the player standing 48 px up on the step ~150 px away. |
| 3. Second stage and back | PASS (Dojutsu); NOT DONE (Wrexxial) | Dojutsu m3s3: pause (Return) -> Exit Game -> "unsaved data will be lost" box confirmed -> title -> main menu; then `play_chapter --no-launch --stage stage00_00` started **Chapter 1** (the frames show its castle, no Snort objects in memory); exit again, then `--stage stage09_99` brought our level back. **New Snort objects** (0x40B93FA0 / 0x40BA7960 / 0x40BBB320), the AI clock restarted from 0, all three paced (A 829-990, B 1909-2090, P at its pen), HP 40, process alive after 115 s, no crash. (An earlier run, m3s2, re-entered our own stage after an exit: also fresh objects, all acting.) Wrexxial: Escape opens the pause menu and Exit Game opens the confirm box, but my keys (Space; A then Space; Return) never confirmed it. The game stayed in the stage (the same objects, AI clock 146 s), so no second stage there. |
| 4. Compendium | SKIPPED | Cost: the bestiary is not in the pause menu (Resume, Help & Options, Achievements, Leaderboards, Download Content, Exit Game) or on the main menu page shown (Single Player, Multiplayer, Leaderboards, Replays, Achievements, Help & Options, Storage Device, Download Content, Exit Game). It probably sits behind the Single Player lobby; not explored. |
| Contact damage while pacing / trotting home | NOT RUN | Not cheap: Snort notices the player before contact while pacing. |

Restored: Dojutsu Play slot re-exported with the plain level (HoDEditor_31), dxgi.dll b89d4bd9, hodmods files from
backup, modules emptied. Wrexxial dxgi.dll f202a70c, hodmods files from backup, modules emptied, HoDEditor_09 + header
removed, its dlc_packages.txt line removed (CRLF, 13 lines). Tools on --default. My servers stopped, no game running,
both test copies deleted.

# Game test results 2026-11-16: part 18, M3 from-scratch enemy "Snort" (compiled HoD Script AI) + Fungo re-check (01:38-01:54 KST)

Installed through the normal Play path (Play slot HoDEditor_09, chapter 32; no refusal, no warnings). 8 starts: 4 Dojutsu
(m3k, m3k2, m3c, m2s), 4 Wrexxial (m3kw, m3cw, m3sw x2). **No crash** in any. Memory reads every frame (Snort objects by
vtable 0x87C012B0; AI fields per item 202) + frame captures. Keys are timed from the moment the AI clock (+17632)
starts, which is the real stage start (~5.8 s after launch; the first run m3k pressed keys too early). Chase runs use a
copy with the player at x 560 (projects\zz_test_scratch_m3_chase.json, deleted afterwards). Evidence in the scratchpad
gt15\m3k2, m3c, m3kw, m3cw, m3sw, m2s and the sheets m3k2_zoom.png, m3c_full.png, m3kw_zoom.png, m3cw_hp.png.

| Item | Result | Evidence |
| --- | --- | --- |
| 193 module loads | PASS (both) | runtime log "Registering module: dll/enemy/dll_snort.dll (code_base=87C10000)", "Module 'dll/enemy/dll_snort.dll' registered 369 functions" on both; AI clock runs from the stage's first frame; no trap. |
| 194 stand and pace | PASS | Brown boar, pink snout, pale tusk (frames). y stays 1007.0 (P, A) / 943.0 (B) in every run. A paces 803.5..~997 around home 900 (state 1, vx +/-36, move 5) until the player comes; B paces 1903.5..2096.5 on its platform (home 2000: ~96 px each way). |
| 195 notice and chase | PASS (both) | A: state 2 (notice) at 33.6 s, say count 0 -> 1, "!" over its head in the frames (P shows it too, m3k2_zoom.png); 0.5 s later state 3/4 (run), vx -96 (1.6 px/frame). P: notice at the stage start (player 70-90 px away), runs to the pen block (x 281.9) and stops there. |
| 196 bite | PASS (both) | A reached the player: state 5 (bite) 34.60-35.24 s (0.64 s), then state 6 (rest) 1.03 s, state 7 (decide), then ran again (player still near). Player HP 303 -> 291 at the bite on both recomps (m3c_full.png, m3cw_hp.png). |
| 197 give up and go home | PASS (leash case) | Second chase ran to x 1222 (322 px from home) -> rest 1.02 s -> decide -> state 8/9 trot home, vx -48 (0.8 px/frame), reached ~904 and paced again (state 0 -> 1) at 47.4 s. Same timings on Wrexxial. The "player walks away > 260 px" and "player jumps onto a ledge" branches were not separately driven. B never left its platform (y 943 throughout, x within 1903-2097) while the player walked by below. |
| 198 pen kill | PASS (both); points probable | P at the block: HP 40 -> 31 -> 22 -> 13 -> 4 -> -5 (5 hits, 9 each; Dojutsu 8.31-13.69 s, Wrexxial 8.31-13.71 s). It vanished and **a Potion lay in its place** (both); the player kept swinging ~3 s more with no damage numbers (no box left); x frozen 281.9; the AI clock froze at 7.90 (no thinking after death). **Points:** a 32 MB heap diff (0x40000000-0x42000000) between the stage start and after the kill found exactly two u32s going 0 -> 200 (0x40B1C200 and 0x40BC2788, Wrexxial m3sw): very likely the 200 points; the score isn't on the HUD. |
| 199 touch hurts | PASS (bite / run contact) | -12 on both recomps when A reached the player. Contact in each separate state (pace, rest, trot) was not driven. |
| 200 compendium | NOT RUN | Needs menu navigation (no time). Memory: the save kill-count array (save+14080, all 256 entries) did not change during any kill on Dojutsu; on Wrexxial that 1 MB block couldn't be read in one piece, and index 236 stayed 0. Either the count is written later (stage end) or the Play-slot package (9) counts elsewhere. |
| 201 Wrexxial | PASS for 193-198 | Same state sequence and timings within 0.02 s; attack R with a focus click works. |
| 202 memory | PASS | vtable 0x87C012B0; box (-9,-24,9,1); +17632 time rising 1/60 a frame (frozen after death); +17656 home x = placement x; +17740 state values 0-9 as listed; +17748 move 5 pacing / 1 toward / 0 stop / 4 home; +17780 say +1 per notice; +17600 side -1/+1 s32; +172 = +/-36 pacing, -96 running, -48 trotting home, 0 resting. |
| 203 Fungo slope foot | PASS | Reinstalled zz_test_scratch_m2.json (m2s, Dojutsu, 50 s). D's pauses: x 1831.6 y 1007.5 (on the floor, past the slope foot), 1649.8/1007.5, 2058.1/960.5, 2070.9/960.5, 2585.7/991.6, 2697.2/991.6: **none perched at the slope foot**. Going down (left) D's y is still ~9 px higher than going up at the same x (1848-1878, the trailing foot on the slope), but it never stops there. Resting y 1007.5 / 960.5 / 991.6 as the item allows. |
| 204 Xenia | NOT RUN | Optional. |
| M1/M2 second stage and back | NOT RUN | 8 fresh starts loaded the modules each time, no crash; no stage change in one session. |

Restored: Wrexxial dxgi.dll f202a70c, hodmods files from backup, modules emptied (harmonyrecomp_DLL_Snort.dll removed),
HoDEditor_09 package + header removed, its dlc_packages.txt line removed (CRLF, 13 lines). Dojutsu: Play slot
re-exported with the plain level (HoDEditor_31), dxgi.dll b89d4bd9, hodmods files from backup, modules emptied. Tools on
--default. My servers stopped, no game running, the chase copy deleted.

# Game test results 2026-11-16: part 17, M2 from-scratch walking enemy "Fungo" (00:40-01:07 KST)

Installed through the normal Play path (/api/export as Play's copy -> Play slot HoDEditor_09, chapter 32; no refusal, no
warnings). 5 starts: 3 Dojutsu (m2d/m2k/m2b), 2 Wrexxial (m2kw/m2bw). **No crash** in any. Memory reads every frame
(guest base found by "MZ" at guest 0x82000000 = host 0x100000000; Fungo objects by vtable 0x87D01160) plus 2-per-frame
captures. Kill pen (the user's tip): projects\zz_test_scratch_m2_kill.json = the M2 level with only Fungo A (x 400) and
solid blocks at cols 23 and 26 (rows 61-62), player at col 21; deleted afterwards. Evidence in the scratchpad gt15\m2k,
m2b, m2kw, m2bw (mem.jsonl, frames, runtime.log) and the sheets m2k_zoom.png, m2b_zoom.png, m2b_slope2.png, m2kw_zoom.png.

| Item | Result | Evidence |
| --- | --- | --- |
| 181 module loads | PASS (both) | modules.txt "module dll/enemy/dll_fungo.dll\|dll_fungo.dll\|modules\harmonyrecomp_DLL_Fungo.dll"; hodproxy.log "modules: registered dll/enemy/dll_fungo.dll"; runtime log "Function table initialized for module: code=87D10000-87D123CC, image=87D00000-87D30000", "Registering module: dll/enemy/dll_fungo.dll (code_base=87D10000)", "registered 326 functions". Same lines on Wrexxial. Only p_fungo_idx.dds / _uv.uvb missing (derived files, as for every enemy). No trap. |
| 182 stands, walks, mirrored | PASS, one minor | y stays exactly on the floor: A/C 1007.0, B 943.0 (platform) the whole run; box (-9,-35,9,1), +553 gravity 1. Frames: red cap / white spots / cream stem, feet on the floor, feet alternate between frames (stepping), eyes/face turn to the walking side (walking left vs right differ, m2b_zoom.png). **Minor:** D at the foot of the first (left-going) 45-degree slope stood ~10-15 px above the floor for ~2 s (8.3-9.9 s, y 995.4 while its centre was already past the slope foot; it was pausing there), then dropped to 1007.5 (m2b_slope2.png). After the slopes D sits at 1007.5 / 960.5 instead of 1007.0 / 959.0 (half-pixel offsets). |
| 183 walls and edges | PASS | Turn points from the +17620 counter: A at x 10 (room's left edge) and x 725 (the wall), never inside it; B at 1203-1204 and 748-749 (both platform edges, y stays 943: never fell); C at 1459-1460 (pit edge) and 1226-1227 (platform side), 8 turns in 60 s. Wrexxial: same ranges (A 10.., B ..1204, C 1226..1460). Note: the facing field +188 reads -1.0 always; the turn counter is reliable. |
| 184 pauses | PASS | vx goes 40 -> 0 -> 40: pause lengths 0.49-1.42 s (A 1.13/1.42/1.40/0.50; B 0.53/0.52/0.81/1.41; C 0.83..1.42 x10; D 0.80..1.40 x7). The first 2.75 s stop is the stage start. |
| 185 slopes | PASS for the first loop half (60 s run) | D: 1950/959 down the 45-degree slope (y 970 -> 995 -> 1007.5), on to the pit's far edge, turned at x 1564 (y 1007), back up the slope to 960.5, over the plateau with pauses, down the two-cell slope (973.8 -> 989.2 -> 991.2) and was still walking right at x 3056 when the run ended; only one turn, never on a slope. The closing wall was not reached in 60 s. |
| 186 touch hurts | PASS (both) | Dojutsu: player HP 303 -> 293 walking into A (~8.5 s), later 273. Wrexxial: 303 -> 293 between 7 and 8 s (HUD crops m2bw_hp.png). |
| 187 full kill | PASS (both), points not checked | Dojutsu (m2k, L): HP 30 -> 21 (8.51 s) -> 12 (9.88) -> 3 (11.23) -> -6 (12.56) = 9 per hit. Wrexxial (m2kw, R; key input reached the window after a focus click): 30 -> 21 (8.47) -> 12 (9.84) -> 3 (11.17) -> -6 (12.53). On the kill frame it vanishes and **a Potion lies in its place** on both (m2k_zoom.png, m2kw_zoom.png); it never came back, did not slide or fall (x/y frozen at 400.9/1007 and 404.3/1007). The player kept swinging on the spot for ~8 s more: no new damage numbers, so no hittable box left (the object's +668 box ints still read (-9,-35,9,1) in memory, but nothing hits). Memory says 4 hits; the user watching counted about 3. **Points (150) not checked**: the score is not on this HUD. |
| 188 compendium | NOT RUN | No time in the slot (menu navigation). |
| 189 second stage and back | NOT RUN | Each of the 5 fresh starts loaded the module again with no crash, but no stage change within one session. |
| 190 Wrexxial | PASS for 181, 183, 186, 187 | See above. Wrexxial key input works: SetForegroundWindow + a mouse click at the window centre, then keybd_event. |
| 191 memory | PARTIAL | vtable 0x87D01160 PASS; box (-9,-35,9,1), +688 = 0, +553 = 1 PASS; +17620 / +17624 counters rise PASS; +172 = +/-40 walking, 0 pausing PASS. **+17600 "dir" is not a float**: it reads 1.4e-45 (int 1) or NaN, so it is an int / flag, not +/-1.0f as the item says. +188 facing reads -1.0 even when walking right. |
| 192 Xenia | NOT RUN | Optional. |

Restored: Wrexxial dxgi.dll (md5 f202a70c), hodmods files from backup, hodmods\modules emptied, HoDEditor_09 package +
header removed, its dlc_packages.txt line removed (CRLF, 13 lines). Dojutsu: Play slot re-exported with the plain level
(HoDEditor_31), dxgi.dll md5 b89d4bd9, hodmods files from backup, modules emptied. Tools back on --default (Dojutsu).
My servers on 8811 stopped; no game running. No test library enemies were made.

# Game test results 2026-11-15/16: part 16, M1 from-scratch enemy "Gloop" (23:45-00:02 KST)

Installed through the normal Play path (/api/export of projects\zz_test_scratch_m1.json as Play's copy). The export
put it in the Play slot (HoDEditor_09, package 9, chapter 32), not package 20. **No refusal for the new "own" kind**:
the export answered ok with no warnings. Proxy in the game folders: the tools/bin build of the day (cd40ddcc).
6 starts: 5 on Dojutsu, 1 on Wrexxial. **No crash** in any (no Application Error).

| Item | Result | Evidence |
| --- | --- | --- |
| 172 module loads | PASS (both) | Dojutsu: modules.txt has "module dll/enemy/dll_gloop.dll\|dll_gloop.dll\|modules\harmonyrecomp_DLL_Gloop.dll"; hodproxy.log "modules: registered dll/enemy/dll_gloop.dll"; runtime log "Function table initialized for module: code=87F10000-87F11A44, image=87F00000-87F30000", "Registering module: dll/enemy/dll_gloop.dll (code_base=87F10000)", "registered 315 functions". The sprite loads from DLC01:\data\enemy\DLL_Gloop (only the derived _idx.dds / _uv.uvb are missing, as for every enemy). Wrexxial: the same registration lines, image 87F00000-87F30000, 315 functions. One VFS line asked for '\Device\Content\15\dll\enemy\DLL_GLOop.dllp' (a name-case probe) before loading it. No trap at the stage start. |
| 173 stands and animates | PASS (Dojutsu) | Three green one-eyed horned slimes stand on the floor at x 825 / 880 / 1125 (the placements) at the floor line: no float or sink visible at this zoom. They animate: the eye closes (a blink) in some frames, and the bob / squash shows (m1_sheet.png, m1k_sheet.png). Wrexxial: visible only as small green shapes on the floor in the zoomed-out whole-stage view (its window is small; the view never zoomed in during my run). |
| 174 touch hurts | PASS (Dojutsu) | Walking into a Gloop shows a red "10" damage number over the player (its attack 12 against Soma's defence) and the hurt knockback flash (m1_sheet.png, bottom row). |
| 175 hits, death, drop | PASS with HP 1 / partial at HP 30 | Hits land: the player's swing shows a "9" damage number on a Gloop (m1d at 9.5 s). With a copy of the level where the Gloops have **HP 1** (projects\zz_test_gt15_m1hp1.json, deleted afterwards), one hit killed the Gloop next to the player: it vanished and **a Potion lay on the floor in its place** (m1h_sheet.png, 8.7 -> 9.9 s), and it never came back in the remaining 30 s. **The full-HP kill (30 HP) was not completed:** I could not pin down the keyboard attack key in time (J / K appear to toggle the whole-stage zoom; X / U / I did nothing visible). Points and "no leftover box after death" were not checked. |
| 176 compendium | NOT RUN | It needs the menu (Monster Compendium) after a kill; there was no time. |
| 177 reload / another stage / back | NOT RUN | Five fresh starts of the level on Dojutsu each loaded the module again with no crash, but a second stage in one session was not done. |
| 178 other recomp | Partial | Wrexxial: the module loads (as above), the stage runs 42 s, and green slimes are on the floor in the overview. Keys did not reach the game there (the view never zoomed), so touch and kill were not tested. |
| 179 memory reads | NOT RUN | |
| 180 Xenia | NOT RUN (optional) | |

State after part 16 (00:02):
- Both recomps restored (dxgi.dll to the 11-14 builds, hodmods restored, Wrexxial's Play copy and dlc_packages.txt line removed).
- Dojutsu's Play slot holds the plain level again, so the Gloop test package is gone.
- The HP-1 test copy of the level was deleted.
- The Gloop modules in projects\enemymods\DLL_Gloop are untouched.
- Tools target Dojutsu. Servers stopped. No game running.

---

# Game test results 2026-11-15: part 15, release checks for 0.2.0-ALPHA (22:28-22:50 KST)

Proxy builds used (md5 recorded per run):
- 730959c6 (22:14): the first gravity run, rg.
- cd40ddcc (22:36, the gravity fix): the quick checks rq, the gravity re-run rg2, the Wrexxial soak rqw and the previews.

Each build booted in its first run; there was no crash or hang in any run and no Application Error. The logs had no
"not the one" / "can't be read" / "refused" lines.

## Per-enemy gravity (items 167-171), run rg2 on cd40ddcc (rg on 730959c6 gave the same numbers)

| Item | Result | Evidence |
| --- | --- | --- |
| 167 base-game Zombie `jump 48`, Gravity 0.5 / 2.0 | PASS | +232 reads 0.5 / 2.0 after activation (1.0 before). k 0.5: rise 46.5-48.0 px, 1.07-1.12 s in the air. k 2.0: rise 47.1-47.8 px, 0.52-0.57 s in the air. The k 1 reference from earlier rounds is about 0.78 s. |
| 169 fall speed, Skeleton k 0.5 / 1 / 2 (walls off off a platform, then walls on in the air) | PASS (roughly) | vy 0.3 s into the fall: 110 / 220 / 461 px/s (0.5 : 1 : 2.1). Time to land (about 100 px): 0.83 / 0.57 / 0.45 s = 1.46 : 1 : 0.79, against the expected k^-1/2 = 1.41 : 1 : 0.71. k 2 is slower than the model at the end of its fall: likely the 8 px a frame step cap (480 px/s), which a k 2 fall reaches. |
| 170 Persephone / Cave Troll | PASS | Persephone at Gravity 2.0: +232 = 1.0 (her own 0.5 x 2), her own `jump 48` hops rise 47-48 px. At 0.5: +232 = 0.25, hops 46 px with 1.5 s in the air (floaty). Cave Troll at 0.5: +232 reads **0.35** in memory (its own 0.7 x 0.5). But the log line says "a cyupa clone's gravity scale: 0.5 (its own 1 x 0.50)": **a log text mismatch** (the log assumes its own 1.0). |
| 171 log lines | PASS | "bcx: zombi.090: gravity x0.50", "zombi.091: gravity x2.00", ya_skl / pros / cyupa likewise, and one "a <class> clone's gravity scale: ..." per class. No refused lines. |
| 168 DLC clone (Zombie) Gravity 0.5 / 2.0 | NOT SEEN | Both modules were built with the gravity (42 s each, both recomps) and registered in the game, but the two DLC zombies never showed in the frames of their pens (probably still underground: a DLC zombie rises only when a player comes near; the player stood about 500 px away). Module objects can't be read from memory. |

## Preview in game (item 121)

- **Dojutsu: FAILS from this session.** With the editor server started through the PowerShell tool, preview_in_game made
  the room and installed it, but Play's start ended with "game window not found" and **no game process started at all**
  (no new game log). That is the same as last time; it is this session's launch context.
- **Wrexxial: WORKS.** With the server started the same way and the tools switched to Wrexxial:
  - flat / Maria: the game started straight into the room in 10.7 s, with Maria on the floor at the left (her portrait in the HUD).
  - pit / Soma: Soma on the floor, a pit, and the Wickwalker standing beyond the pit (prev23.png, top).
  - above / Maria: Maria on the floor and the Wickwalker on a platform above to the right (prev23.png, bottom).
  - The room's background is plain black (no far layer); the floor tiles are drawn. Slope layouts were not run.
- Preview warns that the Wickwalker module "was built with different AI rules than these tools: rebuild it in the Enemy
  Maker". The shipped example's build is older than the current engine, so a rebuild may be needed before the release.

## Quick checks of the newest behaviour (run rq, cd40ddcc, 60 s Dojutsu; Wrexxial soak rqw the same layout)

- **Skeleton `attack own`:** state 3 + animation 1, bone (+0xF3B9 1) every 2 s. PASS.
- **Axe Knight `attack own` 1 / 2 / 3:** animation 1 / 2 / 2, throw flag +0xF3EA 1 each call, state back each time. PASS.
- **Merman "its own AI" copy, next to the player:** 13 attack cycles in 60 s, every state-2 run 1.82-1.88 s with animation 1. No freeze. PASS.
- **Walls-off Skeleton:** falls through the floor with no throw. Its pose while falling stays animation 2 (the walk / standing pose, not a fall pose) all the way down.
- **Walls-on patrols** (zombie with hops, Axe Knight turns, fm68 forward, Disc Armor patrol): turn at walls as before.
- **Soak: 60 s on each recomp, 10 clones, no crash.** Dojutsu rq; Wrexxial rqw, every object read to 60.0 s.

## Wickwalker example (item 5 of the request), projects\zz_test_new_enemy.json, Dojutsu

The level installs (with the same "built with different AI rules" warning) and starts ("Normal, Chapter 32, Wickwalker
test"), no crash. The level is tall (270 x 152), so the Play view is zoomed far out and the Wickwalker can't be told
apart in my frames there. In the Wrexxial previews it shows with its candle colours (orange flame, cream wax), standing
on its floor. Walking, attacking and the bestiary entry were **not verified**.

State after part 15 (22:50):
- Dojutsu: dxgi.dll back to the 11-14 18:31 build, hodmods restored, and the Play slot is the plain level.
- Wrexxial: dxgi.dll back to the 11-14 10:05 build, hodmods restored, its Play copy and dlc_packages.txt line removed.
- The two gravity test DLC enemies (abdky, fxv5w) were deleted and their module folders removed. tta9x is untouched (version 4).
- Tools target Dojutsu. Servers stopped. No game running.

---

# Game test results 2026-11-15: part 14 (18:37-18:45 KST; proxy round 54, md5 F9CC12AA, unreviewed)

## Boot and soak

**No crash or hang.** Each recomp ran the same 8-clone stage for 60 s (Dojutsu r54, Wrexxial r54w), read to 60.0 s. No
Application Error; both dlls synced with md5 F9CC12AA. No "not the one" / "can't be read" lines.

## Items (Dojutsu r54)

| Item | Result | Evidence |
| --- | --- | --- |
| 150 Axe Knight "No shield" (placement flags 1), mode 1, `every 0.5: anim 0`, near the player | **NOT EXERCISED / suspicious** | Both the no-shield and the shielded knight (flags 0, for comparison) went 0 -> 1 -> 2 at 5.8 s and then **stayed in state 2 with animation 0 for the remaining 54 s**. They walked about (x 783..1137) but never reached state 3 or 4, so no lunge and no charge to judge. Possibly the every-0.5 `anim 0` keeps its state-2 picker from moving on; that is a guess. (On Wrexxial the no-shield knight also only showed states 0 / 1 / 2.) |
| 151 mid-air `walls on`, mode 2 Skeleton and Axe Knight | Air part PASS; afterwards **FAIL** | From a platform (y 590): walls off at 5.78 s, falling (vy +10 ... +264). `walls on` at about 6.19 s while airborne (+293 1, +294 1): **no rise, no attack, no "landed" said** (0 lines), and it kept falling and landed on the floor at 6.42 (y 719 / 713). But its next state (`wait 3 / jump 48 / attack own`, on the ground) **never acted**: no jump (y stayed 719) and no attack (state stayed 0) for the remaining 53 s, for both enemies. |
| 152 Enemy Maker sinking warning | PASS (backend) | /api/enemylib/ai with `walls off / gravity off` in "plus mine": the warning "...own AI pulls it down with a gravity of its own whenever it finds no floor ... beside its own AI, walls off makes it sink ..." appears for the Axe Knight, Minotaur, Succubus and Mimic by name. The Axe Knight in "only my AI": no warning. In game, the mode 1 minoHD with `walls off / gravity off` sank through the floor (y 696 -> 3986), as the Axe Knight did. |
| 153 walls off + gravity off + `jump`, mode 2 Axe Knight | PASS | `walls off / gravity off / wait 0.5 / jump 48 / wait 2`: y stayed 711 the whole run: **no jump, no endless rise**. The Skeleton variant with `gravity on` and the same 0.5 s wait had already fallen through the floor before the jump (walls off with gravity on), so its jump came in the air and was (rightly) refused. That version doesn't test the rise; round 53 showed the rise with the jump right after walls off. |
| 145 again, mode 2 | PASS | Axe Knight `walls off / gravity off / wait 0.5 / attack own / wait 3`: y constant, state 3 + animation 1 at each call, the throw at +0.7 s (+0xF3EA 1), back at +1.2 s, every 3.6 s. |

State after part 14 (18:45):
- Dojutsu: dxgi.dll back to the 11-14 18:31 build, hodmods restored, and the Play slot is the plain level.
- Wrexxial: dxgi.dll back to the 11-14 10:05 build, hodmods restored, its Play copy and dlc_packages.txt line removed.
- Tools target Dojutsu. Servers stopped. No game running.

---

# Game test results 2026-11-15: part 13 (17:36-17:43 KST; proxy round 53, md5 d51cad5e, unreviewed)

## Boot and soak

**No crash or hang.** Each recomp ran the same 10-clone stage for 60 s (Dojutsu r53a, Wrexxial r53aw); every object was
read to 60.0 s. No Application Error; both dlls synced with md5 D51CAD5E; no "not the one" / "can't be read" lines.
Wrexxial gave the same results (for example 19 "G landed", the walls-off Skeleton rising to y 670 with no throw).

## Items (Dojutsu r53a)

| Item | Result | Evidence |
| --- | --- | --- |
| 144 / 142 walls off + jump + `attack own`, mode 2 Skeleton | PASS | Both the `wait 0.3` and the `wait 1.0` versions: the jump now **rises** (y 718 -> 670, 48 px), then it falls through the floor. +0xF3A4 never 3 and +0xF3B9 stays 0 the whole run: **no throw at any point**. Same on Wrexxial. |
| 145 Axe Knight walls off on solid ground, mode 2 | PASS | `walls off / gravity off / wait 0.5 / attack own / wait 3`: y constant (711), and at each call state 3 + animation 1, +0xF3EA 1 at +0.8 s (the throw), back at +1.3 s, every 3.5 s. |
| 145 the same beside its own AI (mode 1) | **FAIL** | `walls off / gravity off`, then `every 4: attack own`: it **fell through the floor** (y 711 -> 9432) and never attacked (state stayed 1). The class's own think seems to put gravity back on in mode 1, and with walls off it then falls. |
| 146 busy mask with `every 0.5: anim 0` | Merman PASS; Frozen Shade / Imp NOT EXERCISED | Merman: its states 2 / 4 kept animations 1 / 2 in every read (0 reads with animation 0) and it cycled 2 -> 3 -> 4 -> 0 every about 4.5 s (no freeze). Animation 0 showed only in state 3. The Frozen Shade stayed in states 0 / 1 and the Imp in state 0: neither reached its attack, so the rest / state 7 cases were not seen. |
| 147 on_ground after a jump | PASS | `jump 48 / goto b`; b: `if on_ground == 1: say "G landed" / goto c`; c: `wait 2 / goto a`: 19 "G landed" lines in 60 s, one per hop. The hops are 2.86 s apart = 0.78 s in the air + the 2 s wait, so the reaction came only at the landing, never on the think right after the take-off (that would give about 2.0 s cycles). |
| 149 timer turn at a take-off | NOT SEEN | Mode 1 Axe Knight with `while 1: move forward 1 / jump 48 / wait 1`: it went right to the far wall (1440 -> 2707), back left to the other wall, and right again, turning only at walls. No own 5 s timer turn happened in 60 s, so the take-off case never came up. |
| Walls ON regression | PASS | The zombie (mode 2, `move patrol 1` + `every 3: jump 48`) turned at both pen walls (1143 / 1303) every about 2.7 s, and its hops rose 48 px (y 736 -> 688). The Axe Knight hop loop is as in the last rounds (walls only). The Skeleton on_ground jumps are clean. |

State after part 13 (17:43):
- Dojutsu: dxgi.dll back to the 11-14 18:31 build, hodmods restored, and the Play slot is the plain level.
- Wrexxial: dxgi.dll back to the 11-14 10:05 build, hodmods restored, its Play copy and dlc_packages.txt line removed.
- Tools target Dojutsu. Servers stopped. No game running.

---

# Game test results 2026-11-15: part 12 (16:26-16:38 KST; proxy round 52, md5 1627b459, unreviewed)

## Boot and soak

**No crash or hang.**
- Dojutsu run r52a: 60 s, 9 clones, read to 60.0 s.
- Dojutsu soak r52s: 62 s, 10 clones (the earlier soak layout, minus 3 clones to stay within the 10-custom-enemy limit, plus the two holds and the Merman copy), read to 62.0 s.
- Wrexxial soak r52sw: 62 s, the same 10, read to 62.0 s.
- No Application Error; both dlls synced with md5 1627B459. No "not the one" / "can't be read" lines.
- The log header still says "AI engine 2".

## Items

| Item | Result | Evidence |
| --- | --- | --- |
| 137 / 134 hold through jumps, two-state version | PASS | Player far left, `face right / goto b` + `while 1: move forward 1 / jump 48 / wait 1`: it walked right through every hop at about 62 px a second, 1616 -> 2774 (the wall), in 20 s, **no mid-floor turn**. Then it turned at the wall, walked left to the other wall, and right again: it turns only at walls. |
| 137 hold through jumps, one-state version | PASS | `face right / while 1: ...`: right 1952 -> 2775 (the wall) in about 13 s, back to the left wall, right again; walls only. |
| 138 hold without jumps | Hold ends as documented; see the note | `face right / move forward 1 / wait 1000` on a long shelf: it walked right; at 10.9 s its own timer turned it (+0xF3C0 -1) and it walked left. **But it then kept turning every 5.0 s** (+0xF3C0 +1 at 15.9, -1 at 20.9, ... 51.0), back and forth (x 1959..2252), not "left for good". That is its own walk timer after the hold ended. The item's "for good" is not met if read strictly. |
| 139 Axe Knight `attack own 2` / `3`, mode 2 | PASS | Both: state 3, animation 2, +0xF3EA 0 -> 1 about 0.3 s in (about 20 frames), state back about 0.9 s after the call, every 3 s. Frames (follow crop): with 2 **one axe flies straight and level** toward the player (r52a\own2_r52.png); with 3 **one axe is lobbed up in an arc** and comes down (r52a\own3_r52.png). (+0xF3D4 read 0 at its first byte, as before: the sub-state was not seen in that byte.) `attack own 1` again: animation 1, the throw at +0.7 s, back at +1.3 s. |
| 140 the same in mode 1 | PASS (memory) | `every 4: attack own 2` / `3` far from the player: state 3 + animation 2, +0xF3EA 1, then its own state 2, every 4 s. Frames not reviewed for mode 1. Near the player not run. |
| 141 Merman "its own AI" copy | PASS | Re-fetched script (no `anim` lines), "plus mine", next to the player (r52s): 60 s of attack cycles 0 -> 1 -> 2 -> 3 -> 4 -> 0 every about 4 s. All 14 state-2 runs lasted 1.81-1.87 s with animation 1, with **0 reads in state 2 with another animation: no freeze**. The `every 0.5: anim 0` variant (r52a) never entered its wind-up because a wall stood between it and the player (not exercised). |
| 142 refusal with walls off | **FAIL** | Mode 2 Skeleton `walls off / gravity on / jump 48 / wait 0.3 / attack own / wait 2`: with walls off the jump gave no rise; it fell through the floor at once. While falling (vy +235, y 762) the attack started: state 3 + animation 1 at 6.16, and **the bone was thrown at 6.64 while falling at y 944** (+0xF3B9 1). Its airborne flag +294 reads 0 with collision off, so the refusal probably doesn't see the fall. |

State after part 12 (16:38):
- Dojutsu: dxgi.dll back to the 11-14 18:31 build, hodmods restored, and the Play slot is the plain level.
- Wrexxial: dxgi.dll back to the 11-14 10:05 build, hodmods restored, its Play copy and dlc_packages.txt line removed.
- Tools target Dojutsu. Servers stopped. No game running.

---

# Game test results 2026-11-15: part 11 (15:16-15:28 KST; proxy round 51 built 15:09, md5 18b62e6f, unreviewed)

## Boot and crashes

**No crash or hang.**
- Dojutsu, run r51a: 30 s, 7 clones, read to 30.0 s.
- Dojutsu, run r51b2: 32 s, 5 clones, read to 32.0 s.
- Wrexxial, run r51aw: 30 s, the r51a set, read to 30.0 s.
- No Application Error; both dlls synced with md5 18B62E6F. No "not the one" / "can't be read" lines.
- The log header still says "AI engine 2".
- One start (r51b) stalled at the main menu: the fast start stopped after "Start pressed on the title" and never reached the stage. No crash. The rerun (r51b2) went straight in (11.3 s). Most likely a one-off fast-start or focus hiccup; noted, not reproduced.

## Items

| Item | Result | Evidence |
| --- | --- | --- |
| 132 Axe Knight, mode 2 | PASS | `face player / attack own / wait 3`: state 3 + animation 1 at each call. +0xF3EA 0 -> 1 about 0.7 s later (the throw). State back to 0 about 1.23 s after the call, every 3 s. The follow crop shows **one axe** flying out toward the player and on (r51a\axe2_r51.png). Wrexxial: +0xF3EA set at 6.4, 9.4, 12.5 ... every 3 s. (+0xF3D4 read 0 at its first byte: the item's "+0xF3D4 1" was not seen; the field may sit at another byte.) |
| 132 Axe Knight, mode 1 | PASS | Far from the player (its walk): state 3 + animation 1, the throw at +0.7 s, then its own state 2; the crop shows **one axe** (r51a\axe1_r51.png). Near the player: the calls at 5.55 / 9.54 gave animation 1 + throw each, then state 2. |
| 133 airborne refusal | PASS | Mode 2 Skeleton `jump 48 / attack own / wait 2`, and `jump 48 / wait 0.3 / attack own / wait 2`: through 24 s of hops the state stayed 0, animation 2, +0xF3B9 0 (no throw in the air, ever). |
| 133 `attack own / wait 0.2 / anim 0` | PASS | Each call: state 3 + animation 1, then 0.2 s later state 0 + animation 0, no bone (+0xF3B9 0). It walked on at once (x 608 -> 735): no 5 s stand. |
| 133 Merman `every 4: attack own` + `every 1: anim 0` | PASS | Its sequence 2 (animation 1, about 1.8 s) -> 3 -> 4 -> 0 ran every 4 s, uncut by the `anim 0` calls. |
| 134 hold through jumps | **Partial / FAIL** | Player far on its left, `face right` + `goto b` / `while 1: move forward 1 / jump 48 / wait 1`: it moved RIGHT through the hops at about 60 px a second (1248 -> 1671, 6.4-12.7 s), then **turned round at 1671 (not a wall) and walked left** back to the left wall (1207), staying there to the end. 326 ground reads with flip 0 against 93 with flip 2. The hold held about 6 s, then was lost. |
| 135 Malachi | PASS | `move toward` + `every 4: attack own`: state 3 (animations 2 / 3) every 4 s, not moving during it (vx 0). Frames: it casts its spell (the skull portal) standing (r51b2\evil_r51.png). |
| 135 Frozen Shade | PASS | State 3 at the call, standing (vx / vy 0) through it, then state 1. Frames: the ice shots fly to the right, toward the player (r51b2\oferia_r51.png). |
| 135 Amalaric Sniper | PASS | From its state 5, each call gave state 8 + animation 2 at once (18.0, 22.0, 26.0, 30.0), back to 5. The frames show it drawing and loosing an arrow (r51b2\amala_r51.png). Its earlier calls landed while it was in its other states (2 / 3 / 7 / 9) and were not taken. |
| Merman's "its own AI" copy | **FAIL (freeze)** | The /api/enemylib/ai_original script for fm68, in "plus mine": it went wander -> approach -> its attack (states 2 -> 3 -> 4 -> 0) twice (16.3-19.5, 20.0-23.2). Then at 24.1 it **stayed in state 2 with animation 0 for the remaining 8 s** (no wind-up animation, no spit). Data: r51b2\mem.jsonl, object 40BB7680. |

State after part 11 (15:28):
- Dojutsu: dxgi.dll back to the 11-14 18:31 build, hodmods restored, and the Play slot is the plain level.
- Wrexxial: dxgi.dll back to the 11-14 10:05 build, hodmods restored, its Play copy and dlc_packages.txt line removed.
- Tools target Dojutsu. Servers stopped. No game running.

---

# Game test results 2026-11-15: part 10 (13:29-13:43 KST; proxy built 13:11, md5 91fc2d96, unreviewed: `attack own`)

## Boot and crashes

- Dojutsu: 3 runs (r50a, r50b, r50c), each 30 s with 7-10 clones.
- Wrexxial: 1 run (r50aw), 30 s, the attack-own set.
- No crash or hang: every object was read to the end, there was no Application Error, and both dlls synced with md5 91FC2D96.
- No "own attack is not as the tools know it" / "not the one" / "can't be read" lines.

**But the log header says "base clones with AI engine 2"**, not 3 as the item asks, on both recomps. Either the header
isn't updated, or the dll isn't the engine-3 build; `attack own` does run, though.

## `attack own`

| Item | Result | Evidence |
| --- | --- | --- |
| 127 Skeleton, mode 2 | PASS | `face player / attack own / wait 2`: state +0xF3A4 0 -> 3 with animation 1 at each call. +0xF3B9 0 -> 1 about 0.6 s later (the throw). State back to 0 after about 1.3 s, repeated every 2 s. The follow crop shows ONE bone leaving its hand (r50a\skel_atk.png, about 6.6 s). |
| 127 Skeleton, mode 1 | PASS | r50c, walking near the player (state 2): each `attack own` gave state 3 + animation 1, then its own think went back to 2 (6.7 -> 8.0, 8.9 -> 10.2, ...), and +0xF3B9 reached 1 (one bone each time). In r50a, standing still in state 0 far from the player, it did nothing, as expected for a refused state. |
| 128 Axe Knight, mode 2 | **FAIL** | `face player / attack own / wait 3`: state 3 with animation 8 (the wind-up) at each call. After 0.24 s the state is back to 0, but animation 8 keeps looping, and **no axe is ever thrown**: +0xF3D4 and +0xF3EA stay 0. The follow crop over 6.0-9.2 s shows only the wind-up swing (r50a\axe_atk.png, axe_atk2.png). The same with `attack own` twice in a row. |
| 128 Axe Knight, mode 1 | **FAIL** | `every 4: attack own` (r50a far from the player; r50c near it): state 3 at the first call and then **stuck in state 3 for the rest of the run** (25 s), animation 0, not moving (x constant), no axe (+0xF3D4 0). |
| 129 request classes, mode 1 | Partial | fu_sg, YA_SK7 and syoku with `every 3: attack own`: no crash. fu_sg cycles states 0 -> 1 -> 2 with animations 0-4; YA_SK7 plays animations 4, 0, 1, 2, 3. The request bytes and projectiles were not checked (no time for frames). |
| 130 state classes, mode 1 | Mostly PASS (memory) | `every 4: attack own`:<br>- fm68: +0xF3A8 = 2 set, then states 2 -> 3 -> 4 -> 0 every 4 s;<br>- evil: +0xF3A8 = 3, state 3 with animations 2/3, back to 0;<br>- oferia: state 3, back to 1 (5 s cycle);<br>- amala: state 5 -> 8 with animation 2, back to 5.<br>harpy stayed in state 1 and imp in state 0, so neither reached its starting state (not exercised). matan0: its +0xF3A8 is not a clean field (noise). Projectiles were not checked in frames. |
| 131 refusals | **FAIL** (mid-air) / partial | Mode 2 Skeleton `jump 48 / attack own / wait 2`: the attack **started in the air** (state 3 and animation 1 at 6.01 with y 709, rising to 671; +0xF3B9 1 at 6.66 while still airborne at y 695). The item expects nothing until it lands. "Twice in a row" on the axe: no second wind-up, but no axe either (see 128). fu_sg `while 1: attack own / wait 0`: no crash, state unchanged. The dying / before-activation / hurt cases were not run. |

## Other items

| Item | Result | Evidence |
| --- | --- | --- |
| 126 gravity jumps | PASS | `every 3: jump 48` in mode 1: minoHD rises 48.0 px, succ 48.3, mimi00 49.4. No "airborne gravity is not as the tools know it" line. |
| 125 Disc Armor | PASS (memory) | `move toward`: stops at 407 (wall 416). `move patrol 1`: turns at each wall (442 / 598, walls 416 / 608), 10 turns in 24 s, no wall hits. No "disk00's own wall / ledge check" line. The flip toggles in memory at its stop, but earlier frames showed no flicker. The Enemy Maker warning for it was not re-checked. |
| 124 hold through jumps | Suspicious | `face right`, then `while 1: move forward 1 / jump 48 / wait 1` (my layout had the player on its RIGHT, not its left as the item asks): it flipped about every 0.5 s (48 flips in 24 s) between x 55 and 97, with 23 wall-hit onsets, and made no progress right. It did not keep facing right through the hops. |
| 122 evil hop at a wall | NOT SEEN | Malachi stayed in state 0 the whole run again (+0xF3E0 0), even placed 5 cells from the player. |
| 123 axe at a small step near a wall | NOT RUN properly | My step cells (hit 0x35 on the floor row) acted as a raised step: the knight stopped at x 695 in front of them and never reached the wall. The layout was wrong for the item. |
| 121 Preview in game | NOT RUN (harness) | Through the backend op on a spare-port server: preview_options lists the 10 layouts and 11 characters (Maria among them). preview_in_game on a ya_skl clone (layout "below", Soma) made the room, installed it as chapter 32 ("stage09_99") and asked Play to start. But Play ended with "game window not found" and no game started. That is this session's known limit: Play's own launch from a server started by this session fails, as in the memory note. It needs a normal HoD Tools start. Not a judgement on the feature. |

State after part 10 (13:43):
- Dojutsu: dxgi.dll back to the 11-14 18:31 build, hodmods restored, and the Play slot is my plain level (clean; zz_ct_s2 was a throwaway, per the editor session).
- Wrexxial: dxgi.dll back to the 11-14 10:05 build, hodmods restored, its Play copy and dlc_packages.txt line removed.
- The preview's test library enemy (sre3f) was deleted.
- Tools target Dojutsu. Servers stopped. No game running.

---

# Game test results 2026-11-15: part 9 (11:29-11:36 KST; proxy round 48 built 11:13, md5 37d21fae, unreviewed)

## Boot and soak

**No crash or hang.** Each recomp ran the same 10-clone stage for 60 s:
- Dojutsu (run r48): every object read to 60.0 s, 2585 rows;
- Wrexxial (run r48w): every object read to 60.0 s, 6611 rows;
- the clones: axe timer, snip0, disk00, fu_sg, 2 evil, axe at a ledge, Brute axe, Brute fm68, axe jump + forward.

Both dlls synced with md5 37D21FAE. Windows logged no Application Error, and there were no "own turn code" / "not the one"
lines. Wrexxial's positions match Dojutsu's.

## Items (Dojutsu r48; Wrexxial the same positions)

| Item | Result | Evidence |
| --- | --- | --- |
| 116 Brute hop in the air | PASS (mostly) | Axe Knight: vx -108 (1.8 px a frame toward the player) in the airborne reads, with 2 reads of vx 0 mid-air (7.33 / 7.38) in the first hop. It **cleared the 2-tile wall and landed beyond** (1434 -> 1400). fm68 Brute: vx -108 in every airborne read, and it cleared its 2-tile wall too (1654 -> 1620). Afterwards both stood boxed against my next pen's wall (my layout), hopping there. |
| 117 `jump 48` + `move forward 1` (axe, mode 1) | PASS (mostly) | In the air x moves about 1 px a frame the way it is drawn, steadily (1854 -> 1786 over 4 hops). About 1 in 8 airborne reads shows vx 0, but x keeps changing. Its flip stays 0 in the air (one 2 on a landing frame). At the pen wall it then keeps hopping in place (81 wall-hit onsets in 60 s). |
| 118 Malachi state 0 at a wall | PASS (state 0) | `move toward` with the player beyond the wall: it stopped at x 861 with the wall at 880 (before: 881, inside the wall) and stayed there, never inside. It stayed in state 0 (+0xF3A4 = 0) for the whole 60 s, so **state 1 and its bounce were never reached** (+0xF3E0 0.0). |
| 119 Malachi `turn` after its bounce | NOT SEEN | The second Malachi (move toward + `if not facing_player: turn`) also stayed in state 0 (x 1296 -> 1268, 20 px off its wall), so no bounce happened. |
| 120 feet-only classes | PASS | `move toward` into a wall: snip0 stops at 343 (wall 352), disk00 at 519 (wall 528), fu_sg at 695 (wall 704): about 9 px short, never in it. Memory showed disk00's flip toggling often at its stop (318 changes), but the follow-crop frames over 14.0-15.4 s (r48\disk_flk.png) show it facing the same way in every frame (mid-think samples). snip0 had a few such toggles. The Enemy Maker check (/api/enemylib/ai) gives the feet-only warning for Lerajie, Disc Armor and Skeleton Gunman by name. |
| 105 Axe Knight at a ledge | PASS (accepted behaviour) | It never stepped off in 60 s (y 615-616). It stands short of the edge (x 1095, the edge at 992), facing the player. |
| 89 Axe Knight timer | PASS | 29 flips in 54 s: the 27 AI turns plus a short own wall turn at its pen wall (11.8-12.3 s), which is allowed. |

State after part 9 (11:36):
- Dojutsu: dxgi.dll back to the 11-14 18:31 build, hodmods restored, and the Play slot is the plain level.
- Wrexxial: dxgi.dll back to the 11-14 10:05 build, hodmods restored, its Play copy and dlc_packages.txt line removed (13 lines, CRLF).
- Tools target Dojutsu. Server stopped. No game running.

---

# Game test results 2026-11-15: part 8 (10:01-10:07 KST; proxy round 47 built 09:57, md5 c8e82f04, unreviewed)

## Crash check (our think calls the Axe Knight's and fm68's own wall / ledge check functions)

**No crash or hang on either recomp.** The same stage was played 34 s on Dojutsu (run r47) and 34 s on Wrexxial (run
r47w), each with 9 clones:
- Axe Knight, mode 1: face player at a wall; face player at a ledge; `move toward` + `if wall_ahead: turn`; the Brute preset at a 2-tile wall; `every 3: jump 48`;
- fm68, mode 1: `move forward 1` into walls; `move toward` + `if wall_ahead: turn`; face player at a one-tile step;
- evil, mode 1: `move toward`.

Every object was read to the end (34.0 s; Dojutsu 1092 rows, Wrexxial 2590 rows), and Windows logged no Application
Error. Both dlls synced with md5 C8E82F04. No "own turn code" / "not the one" / "can't be read" lines. Wrexxial's
numbers match Dojutsu's (the same turn positions and counts, below).

## Items (Dojutsu r47, Wrexxial the same)

| Item | Result | Evidence |
| --- | --- | --- |
| 109 Axe Knight at a WALL, `face player` | PASS | It turned by itself 14 px before each wall (x 162 with the wall at 176; x 46 with the wall at 32), once per arrival (4 flips in 28 s), and was never turned back. No wall-hit flag. |
| 105 / 109 Axe Knight at a LEDGE, `face player` | Never steps off: PASS. Turns back: FAIL | It walked toward the ledge (1184 -> 1065, the edge at 1024) and then stood 41 px short of it for the rest of the 34 s, with no flip, y constant, and +0xF3FC constant (no own turn). The player was below, past the edge. It neither stepped off nor turned and walked back. |
| 110 fm68 at a one-tile step down, `face player` | PASS | It turned by itself 11 px before the step's edge (x 1291, the edge at 1280), walked back to the far wall, and returned every about 4 s (7 turns). It never went down the step. |
| 110 fm68, `move forward 1` into walls | PASS | It turned 12-13 px before each wall (205 / 340, walls at 192 / 352), 12 turns in 30 s. Never pressed into the wall: no wall-hit flag. |
| 111 / 107 Brute preset on an Axe Knight | PASS | The hop now rises 45-46 px (y 712 -> 667), and it **cleared the 2-tile wall** (x below 1530 from 7.3 s). Past the wall my level boxed it into a 2-cell gap in front of a tall wall (col 93: my layout's mistake), where it kept hopping (30 wall-hit onsets). `every 3: jump 48` on a standing mode 1 axe_am: the peak is 51 px above the ground (712.9 -> 662), against the 48 expected (about 3 px over the item's 2 px). |
| 112 `move toward` + `if wall_ahead: turn` | PASS | Axe Knight: 5 flips in 28 s, turning 15 px before the walls (513 / 383): no back-and-forth. fm68: it walks away from the wall as its own AI does, about 3 flips per 7 s (one per arrival). No wall hits. |
| 113 evil at a wall, `move toward` | NOT SEEN / suspicious | It went from 784 to 881 (the wall's x is 880) and stayed there with no flip, no wall-hit flag, +0xF3E0 always 0.0 (no bounce counted), y 696 constant. No bounce happened, and its position reads as at or in the wall. Frames: r47\crop\<evil address>\. |
| 114 Enemy Maker notes | PASS (backend) | /api/enemylib/ai with "plus mine" + `face player`: the note names "Merman", "Axe Knight", "Malachi" and "Buer" (never axe_am), and none for succ, dula00 or zombi. `move fly toward player 2` on the Axe Knight gets it too. The Bat with `walls on`: "Bat has no collision of its own ...". The page's separate "AI note" was not opened. |
| 115 Chimyriad fallback | NOT RUN | No time (needs a DLC build and a part missing). |

State after part 8 (10:07):
- Dojutsu: dxgi.dll back to the 11-14 18:31 build, hodmods restored, and the Play slot is the plain level.
- Wrexxial: dxgi.dll back to the 11-14 10:05 build, hodmods restored, its Play copy and dlc_packages.txt line removed (13 lines, CRLF).
- No DLC enemies were made. Tools target Dojutsu. Server stopped. No game running.

---

# Game test results 2026-11-15: part 7 (08:31-08:44 KST; proxy round 46 built 08:25, md5 94425dd9; Dojutsu only; DLC engine as built at 08:4x, unreviewed)

Boot: the first Play synced the 08:25 dll (md5 94425DD9 in the game folder) and reached the stage. 3 base-game runs and
1 DLC run, no crash. No "own turn code" / "not the one" lines.

**Crops now follow each enemy.** The player stands at col 40-48, so the camera stays at x 0, and each frame is cropped
around every clone's memory position (scratchpad gt15\r46*\crop\<object address>\, about 30 fps). DLC objects are not
in memory, so for them I tracked the moving blob in the frames and zoomed in on it.

| Item | Result | Evidence |
| --- | --- | --- |
| 89 Axe Knight timer | PASS | r46: in 24 s the flips came only at the 10 AI turns (5.70 ... 23.78), with 0 turns of its own between them. |
| 105 Axe Knight at a ledge, `face player` | Never steps off: PASS. Turns back at the edge: FAIL (as the item expects it) | r46b: a plateau 9 cells long ending at x 592, the player on the lower floor 144 px past the edge, 40 s. It walked to the edge in 7 s (stomp steps, x 496 -> 590.4) and then **stood at the edge for 27 s, facing the player** (flip 2, +0xF3C0 = 0 from 12.9 s). Its state alternated 2 / 3 (it throws axes at the player: an axe shows in the frames). It never turned round and walked back, and y stayed 616 (never off the ledge). +0xF3FC stayed 2.75 (no own turn). Frames r46b\axeledge.png (cropped round it, 2x) show it at the edge, facing the player and throwing. So the block works (no step off, no turning back toward the ledge), but the expected "turns by itself at the floor's end and walks back" does not happen while the player stays in reach of its attack. Two trips were not possible. |
| 106 fm68 at a wall, `face player` | PASS | Wall at x 720 between it and the player: it reached 732 (12 px off the wall), turned by itself, walked to 772, and the re-aim brought it back. That is 16 flips at about 1 s intervals, alternating at 732 / 772 for 18 s, and no wall-hit flag (+277) ever. |
| 106 fm68, `move toward player 1` | PASS | Wall at x 944: it turned at 955 (11 px off) and walked away with its own speed to the far wall (1126), and back. 6 turns in 18 s, one per arrival, no wall hits, never standing at vx 0 facing the wall. |
| 107 Brute preset (axe_am, mode 1) | PASS with a note | At the 2-tile wall (x 1184) it turns by itself and in the next frame faces the player again (flip 2 -> 0 within 0.03 s), then hops toward the player. That repeats every 0.55 s, with 9 wall-hit onsets in 24 s. The `jump 48` rises only about 32 px for a mode 1 Axe Knight (as item 35 found), so it never clears a 32 px wall and keeps hopping at it. |
| 100 buer, `move toward player 2` into a wall | PASS | 3 wall-hit onsets in 18 s (8.55, 18.38, 21.63): one bounce per approach, not every other frame. |
| 102 pros walk state | PASS | `face left` (+0x127E8 -> -1) at 7.81. At its own turn toward the target (8.39) +0x127E8 went back to +1 and it walked toward the target (vx +50) and stayed so: the hold ended. |
| 101 dula00 hold | Partial | The `face right` came while it was not turning by itself (+0xF3B8 = 0), so the "during its own turn" case was not exercised. It flipped with no animation 6. |
| 108 Enemy Maker warnings | PASS (backend) | Through /api/enemylib/ai, the call the AI page makes (spare port 8811, no game): boosk with `face player` / `turn` returns "the Spittle Bone never turns its picture in its own code ... face and turn only change the AI's direction ..."; ent the same text plus "(so the Treant can visibly walk backwards)"; axe_am in "extend" mode with `face player` or `move toward player` returns the ledge note ("...does not follow a player down off a ledge it turned at"); axe_am in "replace" mode returns no note. The page itself was not opened in a browser. A small wording point: the ledge note says "axe_am's own AI ..." (the code name, not "the Axe Knight's"). |
| DLC Medusa Head (73) | Not settled | Blob-tracked and zoomed 3x (dlc4\zoom_FCmeduhead_clone.png): it held still facing the player for 4 s, then patrolled back and forth (x 34..339). The zoomed sprite shows two looks, but they don't line up cleanly with the movement direction, and the head's own animation frames make it ambiguous. The original Medusa Head flew out of its crop by 7.6 s. |
| DLC Dracula mode 1 (82) | PASS (frames, weak) | His tracked centre steps between two positions (253 / 260 px) every about 2 s and holds in between: he turns at each AI turn and is not turned back by his own think. The zoomed sprite (dlc4\zoom_FcDracula_clone.png) is small, but alternate frames look mirrored. |

State after part 7 (08:44):
- Dojutsu: dxgi.dll back to the 11-14 18:31 build, hodmods restored (modules empty, no baseclones.txt), and the Play slot is the plain level.
- Wrexxial: untouched (still as restored).
- The 2 test DLC enemies (zbp6g, eyqjy) were deleted and their enemymods folders removed.
- Tools target Dojutsu. Server stopped. No game running.

---

# Game test results 2026-11-15: part 6 (07:30-07:42 KST; proxy round 45 built 07:25, md5 13c60dd2; DLC engine 95b6eae15ec4; both unreviewed)

## Boot (103)

PASS on both recomps. Dojutsu: the first Play synced the 07:25 dll (md5 13C60DD2 in the game folder) and reached the
stage. Wrexxial: the same dll synced (md5 13C60DD2), hodproxy.log starts as before ("hodproxy 2 ...", "modules: ...
match", "hook: rexruntime.dll!RegisterRecompiledModule hooked", "baseclones: stage hook in place", "bcx: 129 thunks
made"), and the stage ran 14 s. The dxgi.chain.dll case was not tried. No crash in any run, and no "own turn code" / "not
the one" lines.

## Base-game (run r45 on Dojutsu, r45w on Wrexxial; memory about 45 reads a second)

| Item | Result | Evidence |
| --- | --- | --- |
| 95 boosk never turned | PASS | With `every 2: turn` + `face player`, its third sprite stayed 2 all run. Clone and original, placed the same way on identical blocks, matched read for read for 22 s (0 differences in x / y / third flip): they crawled round the block from y 415 to 735 together. No upside-down art was checked in frames. |
| 96 ent never turned | PASS (memory) | +0x13414 stayed 1.0 and its flip 0 all run despite `every 2: turn`. The model object was not read, and the frames are not usable (see the note). |
| 89 / 98 Axe Knight timer | PASS | Mode 1 `every 2: turn`, player away: in 22 s the drawn flip changed only at the 9 AI turns (5.83, 7.84, ... 21.89), with **0 extra turns of its own** between them. +0xF3FC drops by about 5.0 at each AI turn (0 -> -5.0; -3.14 -> -7.97; ...). Wrexxial: flips only at the AI turns too (5.84 ... 13.90). |
| 99 Axe Knight `face player` at a ledge | PASS (partial) | On a plateau with the player on the lower floor beyond the ledge: it walked toward the ledge (x 1344 -> 1493, the plateau ends at 1552) and never walked off (y stayed 616). A turn-back at the floor's end was not seen within the run, and the "player walks round" part was not run. |
| 97 fm68 state 0 | PASS (memory) | `face left` while wandering right (8.84 s): flip 0 and vx -40 in the same read (no moonwalk), +0xF3BC = 4.0 right after. Its own timed turns follow every 4.0 s (12.85, 16.86, 20.86), with vx sign = drawn side each time. Frames not checked (see the note). |
| 100 buer, 101 dula00, 102 pros | NOT RUN | No time. |
| Note on frames | - | The player stood at x 1600, so the camera scrolled and my fixed crop boxes missed the enemies: no usable crops for r45. The half-size full frames are in r45\. |

## DLC engine 95b6eae1 (run dlc3, Dojutsu; clones next to the player's start, full-res crops per pen, originals beside)

Builds: Ghost, Medusa Head, Kyokotsu, Dracula (mode 1), Legion took 38-40 s each, 195 s total for both recomps. The run
lasted 22 s with no crash. The module objects' addresses are not in hodproxy.log (modules have no log path), so there
are no memory reads of part flags.

| Item | Result | Evidence |
| --- | --- | --- |
| 73 Ghost | PASS (frames) | `face player` for 4 s, then `move patrol 2`: it stayed in place while facing the player (on its right), then flew back and forth (x 31..188 in the pen). Zoomed 4x (dlc3\ghost_zoom.png), the sprite has one orientation while facing the player and while moving right, and the mirrored one while moving left: it is drawn the way it moves, and facing the player. The ORIGINAL ghost beside it was never seen in its crop, so there is no comparison with an original. |
| 73 Medusa Head | NOT JUDGED | The clone and the original left their crops by 7.6 s (Medusa Heads fly off); too few frames. |
| 83 Kyokotsu | PASS (frames) | 2x crops: the clone's body looks whole in every sampled frame next to the original, which was attacking with its swords. Part flags were not read. |
| 84 Legion | PASS with a note | Full-pen crop (not cut): it crosses the pen and reverses once at each wall, with no back-and-forth. At the right wall it then stays still for about 2.5 s (left edge constant at 144 px from 11.7 to 14.3 s and 17.9 to 20.4 s) before coming back; at the left wall it turns straight away. Its round picture can't show mirroring. |
| 82 Dracula mode 1 | NOT JUDGED | Crops saved (dlc3\crop\FcDracula_clone) but not reviewed in time. |
| 66-72, 85, 104 | NOT RUN | No time. |

## State after part 6 (07:42)

- Dojutsu:
  - dxgi.dll back to the 11-14 18:31 build;
  - hodmods restored (modules empty, no baseclones.txt);
  - the Play slot is the plain level.
- Wrexxial:
  - dxgi.dll back to the 11-14 10:05 build;
  - hodmods restored, no baseclones.txt;
  - its Play copy HoDEditor_09 (package and header) and its dlc_packages.txt line removed (13 lines, CRLF).
- The 5 test DLC library enemies were deleted and their projects\enemymods folders removed.
- Tools target Dojutsu (no paths.json). Server stopped. No game running.

---

# Game test results 2026-11-15: part 5 (06:18-06:32 KST, Dojutsu; proxy 06:16 md5 da3ecf35; DLC engine af801e53ef36; both unreviewed)

Boot check: the first Play synced the 06:16 dll (md5 DA3ECF35 in the game folder) and reached the stage. 3 runs, no crash.
None of the logs has an "own turn code ..." or "not the one" line, and none has glued lines (r44a / r44b; 94 PASS for
these short sessions). Data are in scratchpad gt15\r44a, r44b and dlc2 (mem.jsonl, crop\<class>\ frames).

| Item | Result | Evidence |
| --- | --- | --- |
| 89 Axe Knight mode 1 | PASS (memory) | `every 2: turn` with an original in the same pen and the player away. The drawn flip changes once at each AI turn (6.11, 8.14, 10.14, 12.17, 14.18, 16.18) with +244 following, and no flick back within frames any more. The other flip changes (11.64, 13.84, 15.0, 17.42) are 0.6-1.5 s after an AI turn: its own turns (it bumps into the original in the shared pen). Frames were not reviewed one by one. |
| 90 fm68 mode 1 `face player` | PASS (from frames) | Memory still shows single-sample flips to the other side (6.34, 6.57, 11.10, ...), but the frame crops at 30 fps over 6.28-6.62 (two of those samples) show it facing the player in every frame (r44a\fm_zoom.png). Those samples were mid-think, as the item warns. armc02 `face player`: steady, no flip change. |
| 86 boosk | PASS | Its THIRD +260 sprite flips 0 / 2 at each AI turn; the first keeps its flip; +120 unchanged. While crawling (+0xF3B8 0.0) +0xF3B4 took the side (-1); while climbing (+0xF3B8 -1.0 / 1.0) +0xF3B4 stayed 0.0. No original was placed. |
| 87 buer | PASS | +0xF3BC changes sign at each AI turn and vx reverses at once (+30 / -30); +260 is not touched. States 2 / 3 and the sparks were not seen. |
| 88 ent | PASS (memory) | +0x13414 = -1 / +1 at each AI turn. The model object and the body mirroring in frames were not checked. |
| 92 dula00 | PASS | AI turns at 6.11 and 8.14 flipped it with no animation 6 (its animation stayed 0 / 1). Animation 6 at 9.97 came from its own turn before the 10.14 AI turn. Waiting during its own turn was not seen directly. |
| 91 hold, halfh | PASS | `face left` + `wait 20`: it walked left, turned by itself at the wall (and at the original in the same pen) and walked away. No pushing; F58C follows. |
| 91 hold, evil | NOT SEEN | evil stood still for the whole run (vx 0), so no wall turns happened. |
| 91 hold, pros | PASS | After `face left` (+260 0,0,0,2,0) it walked left (vx -50): no moonwalk. |
| 66 / 83 / 73 / 82 / 84 (DLC) | Partial (frames only) | 6 modules were rebuilt with engine af801e53: zombie, Kyokotsu, Ghost, Medusa Head, Dracula (mode 1), Legion. 38-40 s each, 233 s total for both recomps. One 22 s run on Dojutsu with no crash. Modules have no log path, and at the zoom the Play view uses the sprites are small:<br>- the Ghost patrols back and forth after face player (its facing is too small to judge);<br>- Kyokotsu's body looks whole in every sampled frame;<br>- Legion (84) crosses its pen both ways, about 3.5 s per crossing. Near each wall the tracked centre wobbles for 0.3-0.9 s (several sign changes): this may be jitter, or just my tracking where the sprite is cut off at the crop edge, so it is not settled.<br>- Medusa Head and Dracula sheets were not reviewed.<br>No memory reads of DLC objects (their addresses are not logged). |
| 67-72, 85 | NOT RUN | No time. |

State after part 5:
- Dojutsu: dxgi.dll back to the 11-14 18:31 build, hodmods restored (modules empty, no baseclones.txt), and the Play slot is the plain level (HoDEditor_31).
- The 6 test DLC library enemies (hee3s, bpqx9, hwunv, di5ji, stykr, dwxt7) were deleted and their projects\enemymods folders removed; projects\enemies holds only u4g7s again.
- Wrexxial untouched. Tools target Dojutsu. Server stopped. No game running.

---

# Game test results 2026-11-15: part 4 (04:55-05:10 KST, Dojutsu; proxy build 04:47, round-43 turning, md5 d1a87c92, unreviewed)

Boot check: the first Play synced the 04:47 dll (its hash matched tools/bin) and reached the stage in 11.4 s. No crash in
any of the 3 runs (r43a, r43b, r43c). None of the 3 logs has "own turn code is not as the tools know it", "not the one",
or "can't be read". Method:
- each clone (mode 1, `every 2: turn` unless noted) stands next to an ORIGINAL of its class in a split pen;
- every sprite of +260 / +244 (flip +0x30, +0x10, anim) and the named fields were read about 45 times a second;
- frame crops of each pen were grabbed at about 25-30 fps (scratchpad gt15\r43a, r43b, r43c, crop\<class>\).

| Item | Result | Evidence |
| --- | --- | --- |
| 74 halfh | PASS | Its first sprites of +260 and +244 flip together. +0xF58C = +1.0 after the turn to flip 0, and -1.0 after the turn to flip 2. Between turns its own walk goes that way (flip 0: vx +240; flip 2: vx -240), the same as the original (flip 0 with F58C +1 walks right). **It LOOKS right with flip 0**: frames r43a\halfh_look.png, horse's head to the right, the same as the original walking right with flip 0. +120 never changes on either. |
| 75 pros | PASS (memory) | Turn left: +260 = 0,0,0,2,0 (the fourth keeps its placed 2), +244 = 0000, the fifth's +0x10 = 10, +0x127E8 = -1. Turn right: 22222 / 2222, the fifth's +0x10 = -10, +0x127E8 = 1. The original turning toward the player: 22202 / 2222, +0x10 -10, +0x127E8 1 (its fourth keeps its placed 0). The extra object's +0x6C was not read, and "looks joined" was not checked in frames. |
| 76 nirus | PASS | Both lists (1 + 1 sprites) flip at each turn. |
| 76 syoku | PASS | Placed right: flip 0 with +0xF3B8 = 1.0. After a turn: body flip 2, all 9 +244 sprites 2, +0xF3B8 -1.0, the same as the original placed left (2 / 2s / -1.0). In frames (r43b\b_look.png) the turned clone's head points left like the original's. |
| 76 wdrag | PASS | Body and +244 first sprite flip; +0xF3AC = 2 / 0 with the flip; +244's second stays 0. The original was placed left: 0 / 0. |
| 76 oferia | PASS | All 16 +260 sprites and the +244 sprite flip together; +0xF57C = +1 right / -1 left. The original was placed left: all 0, F57C -1. |
| 77 maze | PASS | Turn left: +260 = 0,2,2, third +0x10 = 3.0 (the first's 0 - (-1 x 3)), all +244 = 2, +0xF4A8 = -1. Turn right: 2,0,0, third +0x10 = -3.0, +244 all 0, +0xF4A8 = +1. Its own think's own facing-left state on the original is exactly 022 / 2222222222 / +3 / -1. The next reads keep it. |
| 78 succ, patrol 2 | PASS (memory), frames inconclusive | In 14 s it turned 7 times, once per wall (x 54..314, a turn every 2.1-2.2 s, no back-and-forth in about 25 reads a second). The frame crops at this zoom show the succubus too small to judge its facing. |
| 78 succ, face left hold | PASS | No flip change during the 4 s `face left` state. 0.4 s after the state change (log "SH state b") it turned to the player (flip 2). +0xF40C was not checked. |
| 79 dula00 | PASS | After each AI flip its first sprite plays animation 6 (+8 = 6). "No animation when it already faced that side" was not tried. The original never turned (no player near). |
| 80 sakyu | PASS | +0xF3CC = 2 / 0 with the flip after each AI turn; +0xF3D0 stays 0. The original never turned. |
| 81 | PASS | The mode 2 zombie is visible from its AI start (5.81 s, "ZS shown"). No glued lines in the 3 logs (31 / 35 / 42 lines: short sessions, not a long one). |
| 40 | PASS | Mode 2 axe_am patrol: +260 / +244 flip together at each wall turn and the +244 +0x10 = +-10, the same as the original's own turn (-10 to +10 at 7.62 / 7.66). |
| 58 | PASS, with a note | Mode 1 axe_am `every 2: turn`: the shield follows the body, but its own think turns it back toward the player within 0.04-0.1 s (20 flip changes in 14 s, in pairs). On screen that is a 1-3 frame flick at each AI turn (mode 1 by design: the class's own think wins). |
| fm68 mode 1 `face player` | FLICKERS | 3 brief flips to the wrong side in 14 s (10.02-10.09, 11.54-11.58, 11.65-11.69). Frames r43c\fm68_flk.png show the body mirrored for about 3 frames (10.05-10.12), then back. |
| armc02 mode 1 `face player` | PASS | One flip at its AI start, then steady. |
| 16, 19, 20 | NOT RUN | Play (play_chapter) refuses to start while the game is in a stage ("go back to the main menu first"), and there is no scripted way back to the menu here. Item 19 also needs killing a clone. |
| 1-7 | NOT RUN, except 7 | 1 and 2 need DLC modules (not to be touched tonight). 3, 4 and 5 were not done. 4 is partly covered by other runs: ent and armc02 clones ran on Dojutsu, and armc02 on Wrexxial in part 3. 7: every fast Play tonight worked, 11.2-11.6 s to the stage on both recomps; the cursor fallback and title box were not specifically tested. |

State after part 4 (05:10):
- Dojutsu: dxgi.dll is back to the 11-14 18:31 build, hodmods restored, no baseclones.txt, and the Play slot is the plain level zz_test_gt15_plain (HoDEditor_31).
- Wrexxial: not touched in this slot; still as restored in part 3.
- Tools target Dojutsu (no paths.json). Server stopped. No harmonyrecomp running.

---

# Game test results 2026-11-15: part 3 (03:43-03:57 KST; proxy build 03:40, the turning rework, md5 09412ed1, unreviewed)

All 5 runs below used tools/bin/hodproxy/dxgi.dll 2026-11-15 03:40:05: it was synced into each game folder at Play,
and the md5 matched every time. No crash on either recomp. The first Wrexxial run doubles as the boot check of this
build. A small log observation: in runt, two "bcx: ... AI runs" lines were written onto one line with no newline
between them (frdm / YA_SK7 / halfh). That looks like concurrent log writes.

## Wrexxial smoke (run runw, recomps\wrexxial\game, tools switched with use_game.py and back with --default)

| Item | Result | Evidence |
| --- | --- | --- |
| boot / 22 / 31 | PASS | The 03:40 build booted; fast Play reached the stage in 11.6 s. The log has "129 thunks made", "43 vtables copied", and no "not the one the tools know" / "can't be read" line. |
| 24 | PASS | zombi turned at 536.6 (one-tile block) and 311.9 (wall). ya_skl turned at both platform ends (900.5 / 651.7), feet on the platform. axe_am turned at 1174.4 / 984.9 (pen walls 1184 / 976). |
| 40 | PASS | The axe_am clone's +244 sprite flips with the body, with at most one read of lag (the original lags the same way). Its +0x10 is -10 facing left and +10 facing right at every turn, the same as the original next to it. With this build, +0x10 sometimes reads 9.99994 / 10.00006 for a frame (rounding in the class's own turn code). |
| 49 | PASS | Placed right: invisible until its AI starts, then flip 2 from the first visible frame. Placed left (forward 1): flip 0 throughout, walked left to the wall. |
| 41 | PASS | jump 48: rise 48.1 / 47.9 px, 0.78 s in the air (the same as Dojutsu). |

## Dojutsu, turning next to originals (run runt, mode 1 `every 2: turn` unless noted)

| Item | Result | Evidence |
| --- | --- | --- |
| 58 | PASS | Mode 1 axe_am: at each AI turn the shield flips with the body, +0x10 = +-10, and +0xF3F0 = +-1 with the body. Its own think then faces it back toward the player 0.05-0.2 s later; the shield follows each time. Mode 2 axe_am: every 2 s the shield flips (at most one read late), +0x10 = +-10 and +0xF3F0 = +-1, matching the original's values at its own turn (original: F3F0 -1 / +1, +0x10 -10 / +10). |
| 59 / 53 | PASS (turns) | halfh: the +260 and +244 first sprites flip together at every turn, and +120 stays 1.0. The patrol-2 part was not run. |
| 60 | PASS | cyupa: +120 / +124 = (+-1, 0). The +260 first sprite flips, and the +244 first sprite takes the same flip in the same read. |
| 61 | PASS | grasha: the body flips with +120; the +244 first sprite stays 2 (does not flip). The ORIGINAL grasha did the same at its own turn (t 8.12: +260 -> 2, +244 stays 0), so the per-frame copy is not happening in the game. |
| 62 | PASS | frank: the +260 first and +244 first sprites flip together, +0xF3F0 = +-1, +120 stays 1.0. It walks the way it is drawn (x decreased while drawn left). The second +260 sprite was not read. |
| 63 | PASS (frdm) | The +260 and +244 first sprites flip together, and +0xF3C0 = +-1. The object at +0xF3A8 was not read, and its attack was not checked. thdm / sedm were not run. |
| 64 | Jittery (as the item expects) | succ, mode 1, patrol 2: at each wall the drawn flip toggles 2 / 0 about 8 times within 0.3 s (vx alternates +35 / -120), then it walks away (1751 -> 1719, later 1903 -> 1722). That is better than part 2's endless jitter on the 03:13 build with patrol 1: it gets free now. |
| 65 | PASS | evil: the body flips and +0xF3C8 changes sign at each turn (-1 / +1). YA_SK7: the body flips and +0xF458 = 0 throughout. |

## Dojutsu, phase 1 (runp) and the fall-through flag (runq)

| Item | Result | Evidence |
| --- | --- | --- |
| 9 | PASS (mechanics) | The data-only zombi.090 is added to the class map with the class's own factory ("-> zombi (8236E708) added", no "our factory"). Its object's +0 is 0x821E55F0 (the class's own vtable). HP 4321 from its record. Its behaviour against an original could not be compared: both depend on the zombies' random rise timers, and the clone and one original stayed underground for all 18 s. |
| 10 | PASS | Mode 1 zombi with an empty AI: +0 is the copied vtable (40B848F0) and the originals' +0 is 0x821E55F0. It rose and turned toward the player like an original that rose at a similar time. |
| 11 | PASS | Mode 1 `move toward player 1`: zombi 704 -> 956, axe_am 800 -> 1006, bat 1056 -> 930, all toward the player (928). Flip matched facing in every visible read. |
| 13 | PASS (log) | "bcx: zombi.095 draws from DLC01:data/opd/enemy/zombi_095/p_zombi.opd" and "armc02.096 draws from DLC01:data/opd/enemy/armc02_096/p_armc02.opd" ("no AI, own sprites"). The recolour was not confirmed in frames: at that sampling the clone showed only as the red mound. |
| 14 | PASS (partial) | HP from its record: the data-only clone's +152 = 4321. Kill / destructor were not run: it needs killing in game. |
| 15 | PASS | A spawner of "@tsp" made 3 clones (x 1609 / 1640 / 1796, +0 = the copied vtable). Each said "SP spawned clone thinks", so the group path reaches our factory thunk. |
| 17 | NOT RUN | A hand-damaged hodmods\baseclones.txt is rewritten by Play's sync at launch (before == after in runq), so a damaged file can't reach the game through Play. It needs a launch without Play, which doesn't reach a stage here. |
| 48 | PASS | dula00 and ent (mode 1, patrol 1) placed on one-way platform cells (hit 0x01) both have +300 = 1 and fell through the platform to the floor once their collision came on (feet y 79 / 53 put them on the floor at 736). ledge_ahead stayed 0 on the floor: it follows what the game did to their feet. |
| 16, 19, 20, 21, 1-7 | NOT RUN | No time. 16/20 need a second stage in one game session. 19 needs killing a clone. 21 is hard to force. |

## State after part 3 (03:57)

- Both game folders were put back from my backups:
  - Dojutsu dxgi.dll = the 2026-11-14 18:31 build;
  - Wrexxial dxgi.dll = the 2026-11-14 10:05 build;
  - hodmods files restored, no baseclones.txt, modules folders empty.
- Wrexxial:
  - the Play copy HoDEditor_09 (package and header) that my export created was removed;
  - its "HoDEditor_09" line was removed from recomps\wrexxial\game\dlc_packages.txt (CRLF kept, 13 lines as before).
- Dojutsu's Play slot holds the plain level zz_test_gt15_plain (HoDEditor_31), with no clones.
- Tools target Dojutsu (no paths.json, as before). The editor server on 8811 is stopped. No harmonyrecomp running.

---

# Game test results 2026-11-15: part 2 (02:58-03:24 KST, Dojutsu release runtime, proxy 02:57 then 03:13)

10 Play runs (fast Play: 11.2-11.4 s to the stage), with no crash. Each run read every clone object's fields from guest
memory about 50 times a second, from hodproxy.log's "object X made with the copied vtable Y" plus a scan for the copied
vtable values: position, +120, velocity, +152, +232, +277/+278/+285/+293/+294, wall/feet points, and the first sprites
of +260/+244 (flip +0x30, anim, visible, loop flags, raw bytes). Each run also grabbed frames at about 25-30 fps.

Files are in the scratchpad gt15\ folder:
- the levels: projects\zz_test_gt15_*.json;
- per run: runN\mem.jsonl, hodproxy.log, sheet_*.jpg and frame PNGs;
- the analysis scripts ana.py, ana_jump.py and ana_parts.py.

## Results

| Item | Result | Evidence |
| --- | --- | --- |
| 8 | PASS | Every run logs:<br>- "bcx: 129 thunks made (828CC8C8..828CCAC8)";<br>- "43 vtables copied";<br>- the settings lines ("only its AI" / "AI beside its own");<br>- "added (our factory: its own settings)";<br>- "object ... made with the copied vtable". |
| 22 / 31 | PASS | No "not the one the tools know" or "can't be read" line in any of the 10 logs. |
| 18 | PASS | `say` writes "ai <obj>: ..." lines. |
| 23 | PASS (partial) | "bcx: a zombi clone fired shot 11:100": legion fire is installed here, so the "not installed" path could not be tried. Axes are visible in the run5 frames, from mode 1 zombi with face player + shoot axe, and from a mode 2 zombi shooting every frame. No crash, and the memory-read rate stayed steady at 52 a second. Shot counts per second, and whether the axes hurt, were not measured. |
| 24 | PASS | run1, patrol 1:<br>- zombi turned at x 536.7 (one-tile block at 544) and at 311.7 (wall at 304);<br>- ya_skl turned at both platform ends (899.7 / 651.1; platform 640..912) with its feet on the platform;<br>- axe_am turned at 1268.6 (2-tile step at 1280) and 1017.9 (wall at 1008).<br>run2: the bat on the ceiling (y 16) turned only at the walls (1206 / 986). |
| 25 | PASS | run4:<br>- zombi with walls off fell through the platform (+293 = 0);<br>- walls on in the air (+293 = 1): it landed on the floor (y 736);<br>- at walls on, x moved 400 -> 393 (pushed out, 7 px);<br>- the bat with walls on + jump 50: y stayed 16, +293 stayed 0.<br>The "walker frozen inside a wall" limit was not tried. |
| 26 | PASS (partial) | The zombie's body is shown (visible 0 -> 1) once the AI starts. anim 1 loops on the zombie, anim 0 on ya_skl and axe_am. The attack-box hurt was not measured. |
| 27 | PASS (partial) | A zombi placed at x 2640 (off-screen) was activated at the same time as the others (1.65 s), with no fall (y 736) and normal patrol. No late activation could be produced, so "waits until activated" was not seen as a delay. |
| 28 | PASS | on_ground said 1 standing and 0 in the air, at every jump (run3: 5 jumps on each of 2 clones). |
| 29 | PASS | Wall points read (x): succ 2 at 5, cyupa 3 at 4, fm68 3 at 4, halfh 5 at 16, minoHD 4 at 17, syoku 2 at 16; final has 0. Turns sit about \|x\| + 1-2 px from the wall: cyupa 490.7 (wall 496), halfh 958.5 (976), minoHD 1059 (1040). |
| 30 | PASS (bat) | The bat's +285 became 0 at its AI start (mode 2 turns its gravity off) and stayed 0 after its own `gravity on` / `gravity off`. |
| 32 | PASS / FAIL | PASS:<br>- ya_skl feet y 18, axe_am feet y 24;<br>- they turn at platform ends with their feet on;<br>- mode 1 patrols of cyupa, fm68 and halfh are clean.<br>minoHD, mode 1: extra turns mid-pen (its own think, toward the player).<br>**FAIL, succ mode 1 patrol:** it jitters against the left wall from 7.8 s to the end of the run (x 54-56, about 60 turns, wall_ahead toggling 1/0). See the notes. |
| 33 | PASS (partial) | Turns at a one-tile block (zombi), a full wall, and a 2-tile step (axe_am). The tall class (11 wall points) was not found: final has no points. |
| 34 | PASS (partial) | +277 became 1 when a forward-walking zombi pushed into a wall (run2, from t 7.51 on). Patrols always turned before touching, so "turns once on the flag" was not seen. |
| 35 | PASS with a note | mode 1 axe_am `every 3: jump 50` jumps and lands, but rises only 24-31 px. See the notes. |
| 36 | PASS | "Z36 stale" was never said. "a1 done" then "a2 done" repeat in order. |
| 37 | PASS with a note | 45 and 22.5 degree ramps: zombi, zombi (22.5), ya_skl and axe_am walked up and down without turning, and turned only at the walls (positions match the walls). No "cell type query" log line. **Note:** every walker said "ledge 1" then "ledge 0" once, going UP its ramp. It caused no turn. |
| 38 | PASS (borderline) | Going down the ramp: airborne (+294 = 1) for 0.15-0.2 s twice per descent. The worst float is 8.0 px over the slope line under the position: zombi, and ya_skl 8.0. |
| 39 | PASS | syoku mode 1 with walls on stayed on the floor (y 736) for 18 s. Its counts were not zeroed here (walls 2 / feet 3). ya_skl with gravity off + patrol: ledge_ahead stayed 0 on the flat floor. |
| 40 | FAIL with proxy 02:57, PASS with proxy 03:13 | Flip +0x30 matched on both sprites in both builds. With 02:57, the axe_am clone's +244 sprite kept +0x10 = +10.0 facing left; the original sets -10.0 (shield behind the body, frames run2\cmp_zoom.png). With 03:13 (run9): the clone's +0x10 is -10.0 facing left and +10.0 facing right at every turn, the same as the original, and frames run9\cmp_fix.png show the shield in front, matching the original. |
| 41 | PASS | jump 48: rise 46.2-48.0 px, 0.78-0.79 s in the air. jump 96: rise 95-97 px, 1.13-1.15 s. |
| 42 | PASS (from frames) | Rebuilt modules (45 s for the first build on both recomps, 39 s each after). Warg (patrol 1) went back and forth between walls 928..1216 without getting stuck. Kyokotsu turned at the 8 px half block (0x33) at x 1440. The 1-16 px-short detail can't be judged from frames. |
| 43 | PASS (from frames) | Slogra (patrol 1) on a 27-cell platform walked its full length and turned at both ends without falling. No jitter seen at 0.5 s sampling. The slope part was not run. |
| 44 | PASS | 5 rebuilt DLC modules ran for 22 s with no crash. Patrols turned. |
| 45 | PASS | ya_skl anim 0 said "S45 cycle" on edges and never "done stays 1". "A45 attack done" came once per attack. |
| 46 | PASS | ya_skl: forward 2 s, then `move home 1` until `distance(home) < 8`. "HM home reached" was said and it stopped at 966.9 (home 960). The chaser preset itself could not be tested: a walking player cannot outrun it. |
| 47 | PASS | forward 20: 7.95-7.99 px/frame (vx field 480). |
| 49 | PASS | Placed right: +120 = 1 and flip 2 from the moment it shows; walks right. Placed left: flip 0; walks left. Before the AI starts, the zombie is invisible (visible 0). |
| 50 | PASS | pros: +232 = 0.5, rise 46-48. cyupa: +232 reads 1.0 (as the item allows), rise 47.8-48.2. |
| 51 | PASS | Running jump (forward 8, jump 96): rise 95.3-98 px. |
| 52 | PASS | patrol 2 + jump 6: the turn at the platform end at 6.82 happened while falling (vy +19, 5 px over the floor), not while rising. It never fell off the platform. |
| 53 | PASS | halfh mode 1 `every 2: turn`: the +244 first sprite flip equals the +260 first sprite at every turn. |
| 54 | PASS | frank: forward 20 measured 20-21 px/frame. jump 300: rise 298-300 px, 1.95 s. |
| 55 | PASS | zombi: walls off + jump 48 rose 47.7 px, then fell through. DLC skeleton (rebuilt module), from frames: rose about 48 px (32 half-px at 0.662 scale), then fell through the platform. |
| 56 | PASS (from frames) | The Panther clone with patrol 2 turned at both walls. |
| 57 | PASS (indirect) | The patrols turned at walls and ledges, so the queries ran. No crash. |
| 1-7, 9-17, 19-21, 48 | NOT RUN | No time in this slot. Wrexxial smoke tests (22/31, 24, 40/49, 41): NOT RUN, left for the next slot. |

## Notes

- **35, mode 1 axe_am jump:** the same start speed as a zombie's jump 48 (vy -240), but vy reaches 0 in about 0.21 s,
  against 0.33-0.37 s on the zombie. That is about 1.6 times the deceleration (about 1100 vs 700 px/s²). Rise 24-31 px,
  air time 0.45 s (run4, run9). +232 reads 1.0 and +285/+293 stay 1. So the class's own think probably adds a gravity
  step of its own in those frames on top of the base gravity. pros and cyupa in mode 1 rise the full 48. Trace:
  run4\mem.jsonl, key 1_axe_am_*, t 5.67-6.15.
- **AI start delay:** in every run the AI starts about 4 s after the activation (+278 at 1.6-1.8 s, first AI action at
  about 5.7 s). Probably the stage's start fade, not a fault.
- **32, succ (mode 1) with patrol 1:** at the left wall, the class's own think gives vx -35 (its own walk), which keeps
  it pressed on the wall. The engine turns it right each time (+277 / probe), the class turns it back, and it turns
  every 0.05-0.2 s. Rows: run7\mem.jsonl, key 0_succ_*.
- **37 ledge blip:** each ramp walker said "ledge 1" then "ledge 0" once, on its way up. The say lines have no times,
  so the exact spot (the foot or the top of the ramp) is not known. It did not turn.
- **DLC modules** have no log path (`say` does nothing in a module, hodai_engine.cpp:814), so items 42-44 and 55-57 on
  DLC clones are judged from frames only.

## State after this slot

- Dojutsu folder:
  - dxgi.dll put back to the 2026-11-14 18:31 build (the user's state before tonight);
  - hodmods files (fastplay.used, hodproxy logs, modules.txt) put back from my backup;
  - no baseclones.txt; hodmods\modules is empty.
- Play's next sync will copy in the current tools/bin/hodproxy/dxgi.dll (03:13) again.
- Test library enemies (5 DLC clones: ct5a3, jiur4, byu3w, p8yqi, gx3sv) were deleted through /api/enemylib/delete, and
  their built folders were removed from projects\enemymods. projects\enemymods\approved.json was rewritten by the run10
  export (03:21) with Play's copy approval; I had no earlier copy to put back.
- Play's slot holds the plain test level zz_test_gt15_plain (HoDEditor_31).
- Test levels kept in projects\: zz_test_gt15_patrol, _plain, _run2.._run9, _slopes.
- The editor server on 8811 is stopped. No harmonyrecomp running. Tools still target Dojutsu. Wrexxial untouched.

---

# Part 1 (history): the boot crash

# In-game test results, 2026-11-15 (02:37-02:54 KST, Dojutsu release runtime)

## Summary: BLOCKED. The current HoD proxy crashes the game at boot

The proxy build tools/bin/hodproxy/dxgi.dll (321024 bytes, 2026-11-15 02:28, log line "hodproxy 2 ... base clones
with AI engine 2") kills harmonyrecomp.exe about 3 s after start on Dojutsu. That happens with or without
hodmods\baseclones.txt, and with or without fast Play. No stage was ever reached, so no enemy item could run.

Evidence (4 starts, all the same):
- Windows Application log, event 1000: faulting module dxgi.dll (time stamp 0x6af89a50), exception 0xC00000FD (stack
  overflow), fault offset 0x170F7. Seen at 02:45:21 (Play run 1, base clones in the level), 02:48:46 (Play run 0, no
  base clones: Play's export had removed baseclones.txt) and 02:51:08 (game started directly, no Play, no fast start;
  exit code C00000FD after 3.3 s).
- hodproxy.log stops after its 4th line every time:
  ```
  hodproxy 2 (dxgi.dll proxy for HarmonyRecomp enemy modules; base clones with AI engine 2)
  fastplay: armed by Play          (only in the Play runs)
  modules: built for rexruntimerd.dll 6AD44AE7 00EB7000; running rexruntimerd.dll 6AD44AE7 00EB7000: match
  hook: rexruntimerd.dll!RegisterRecompiledModule hooked (0 module(s) to add)
  ```
  The next line, which older builds write, is "baseclones: stage hook in place" (install_hooks, hodproxy.cpp:1615).
  So the overflow happens after DllMain/patch_exe, when the runtime calls RegisterRecompiledModule: hook_register
  (hodproxy.cpp:1660), which runs install_hooks, or something it calls, before that log line.
- The game log (runtime\...\logs\harmonyrecomp_027/028.log) ends at "[gpu] DXGI adapter: NVIDIA GeForce RTX 4090".
- Copies: scratchpad gt15\crashlogs\hodproxy.log / hodproxy.prev.log.

Control runs, same game and same session, direct start:
- The previous proxy (the one that was beside the game, 2026-11-14 18:31, "AI engine 1") boots: alive after 15 s, with
  "baseclones: stage hook in place" and "bcx: no hodmods\baseclones.txt at start ...".
- The round-33 test build (scratchpad r33rev_high\dxgi_test.dll, 2026-11-14 18:40, also "engine 1") boots: alive
  after 12 s, the same lines.
- No engine-2 build older than 02:28 was found, so I could not bisect further.

Where it faults: offset 0x170F7 is the stack-probe loop of __chkstk (`movb $0,(%r11)` at 0x1800170F7, in the
function at 0x1800170C0). Only 5 functions in the DLL call __chkstk with a fixed frame:
- 0x103B8 bytes: the DllMain/load_real path (file_has_mark's 64 KB buffer). It already ran fine, since its log lines
  are there.
- 0x10158 bytes: bcx_read_settings, which also has a 64 KB buffer. It is not reached at boot.
- 0x1450 / 0x1450 / 0x1470 bytes: three functions at 0x18002DF16 / 0x18002E01E / 0x18002E13E, probably CRT printf
  internals.

No single frame is big enough to use up a 1 MB stack, so the likeliest cause is unbounded recursion on the
registering thread, ending in one of those probes. A huge inlined frame is the other possibility. I did not pin it down.
- install_hooks and hook_register are unchanged since the r38 backup (scratchpad hodproxy.r38.bak, 2026-11-14
  23:10).
- Things that are new since engine 1 and worth a look first:
  - `static thread_local BcxOkCache t_okc` (hodproxy.cpp:789-790, round 40's region cache), which brings a .tls
    section into the DLL;
  - anything in the engine-2 code that runs from hook_register / install_hooks / bcx_boot, or at static init.

Not a display or session problem: the engine-1 proxies boot on the same machine minutes apart.

## Per item

All Dojutsu items 1-57: NOT RUN (blocked by the boot crash). Items 8 / 22 / 31 count as FAIL because they are boot
checks and the boot itself fails. Wrexxial: NOT RUN. Syncing the Wrexxial game would have put the same crashing
build there, and the user's game would then not start, so I left Wrexxial untouched (its dxgi.dll is still the
2026-11-14 10:05 build).

| Item | Result | Evidence |
| --- | --- | --- |
| 8 | FAIL (boot) | no "bcx: ... thunks made" line: the game dies before install_hooks logs |
| 22 / 31 | FAIL (boot) | the first-stage checks never run: crash 3 s after start (0xC00000FD in dxgi.dll +0x170F7) |
| all others (1-7, 9-21, 23-30, 32-57) | NOT RUN | blocked: no stage can be reached with the current proxy |

## Ready for a retest once the proxy boots

- scratchpad gt15\gt.py: level builder (test_level_bosses with the air letters removed, floor top y 736), Play
  through an editor server on port 8811, per-frame guest memory reads of every clone object named in hodproxy.log
  ("object X made with the copied vtable Y": the guest base is found from the vtable copy). It reads x/y, +120,
  velocity, +152, +232, +277/+278/+285/+293/+294/+300, wall/feet points, +466, and the first sprites of +260/+244
  (flip +0x30, anim, visible, loop flags). It also grabs frames and closes only the game PID it found.
- scratchpad gt15\run1.py: patrol lab for items 24, 26, 28, 32, 33, 34, 40 and 49:
  - zombi m2 between a wall and a one-tile block;
  - ya_skl m2 on a floating platform (ledges);
  - axe_am m2 between a wall and a 2-tile step;
  - armc02 m2 between air walls;
  - a zombie placed facing left with forward 1;
  - each one `say`s its wall/ledge/ground changes.
- scratchpad gt15\boot.py: a 15 s boot check (start directly, watch the exit code).
- Notes:
  - Launch from the PowerShell tool. From Bash, Play's own launch reports "game window not found"; here the game
    had died in any case.
  - Play's launch path calls procs.kill("harmonyrecomp.exe") before starting. gt.play() refuses to Play while any
    harmonyrecomp is running, so that kill can never hit a game that is not ours.

## State left behind

- Dojutsu folder:
  - dxgi.dll put back to the build that was there before (2026-11-14 18:31);
  - hodmods\fastplay.used, hodproxy.log, hodproxy.prev.log and modules.txt put back from my backup;
  - no baseclones.txt (there was none before).
- Play's copy (the editor's Play slot) now holds my plain test level zz_test_gt15_plain (HoDEditor_31, chapter 32).
- projects\zz_test_gt15_patrol.json and projects\zz_test_gt15_plain.json are kept for the retest.
- Tools still target Dojutsu (dev layout); Wrexxial untouched.
- No harmonyrecomp running. My editor server (PID 32124, port 8811) is stopped.
- The lock was released at 02:54.

# Game test results 2026-12-03 20:52 KST: one-way collision master check (owed 239-252), one launch, one level

User's OK, quoted by the coordinator: "Do one master game check run, one level only."
- Setup: Wrexxial v0.6.0, copy `recomps\wrexxial\game`, tools\bin\hodproxy\dxgi.dll rebuilt from 0366d5b (md5
  F4C6254B..., `hodkinds 4`). Editor Play through my own server (port 8857, no mnk). ViGEm pad, player read every
  frame, frames every 1-3 frames.
- Lock: taken 20:52, released 20:55. The game, the server and the pad were closed by PID; the save was put back by Play.
- Test level (scratchpad, not kept in projects/): test_level_bosses floor row 46.
  - Stock one-way 45° flight at cols 6-13.
  - Player-only 45° / 2-cell / 4-cell flights at cols 20-27 / 32-47 / 52-83.
  - Two pens with 2 axe armors each, on a player-only and an enemies-use 45° flight.
  - One-way wall "stops going left" at (142,45) and "stops going right" at (150,45).
  - One-way ceiling at row 40, cols 163-168.
  - Every flight is free-standing: nothing under its pieces, as ONE_WAY_COLLISION.md §1 designs it.
- Results: player.jsonl 8,729 rows, 3,906 frames, in the session scratchpad `ow\run`.

| Owed | Result | Evidence |
|---|---|---|
| 243 boot | **PASS** | hodproxy.log: `collshapes: on (self-check: 1596036 comparisons equal ...)`; kinds line names `hodkinds 1 ... hodkinds 4`; `stage stage31_99: 23 shapes from collision-shapes`; no kinds error |
| 239 walk stairs (stock one-way 45°) | **FAIL** | going right the player climbs 3 of 4 pieces, stays at y 689 and walks off the top piece's foot (never reaches the peak, y 672); going left from the far side it climbs to 704, then falls to the floor at x 166. The user saw it: "Character kept falling through stairs" |
| 248 player-only vs stock | alias **PASS**, stairs **FAIL** | the player-only 45° y profile equals the stock one within 1 px up to rel x 50 (same plateaus, same 8 px steps); after that one run reaches the peak and the other does not (689 vs 688 sub-pixel). The return over the po45 flight stuck at x 428.85 for 6 s, then fell. The 2-cell and 4-cell flights reached y 672 |
| 249 / 250 enemies | **FAIL** (inconclusive for 249) | all 4 axe armors ended on the pen floors, including the one placed on the peak of the **enemies-use** (stock code) flight |
| 244 walls | **FAIL** | the player walked through "stops going left" going left (x 2338 -> 2176, no stop at 2288) and through "stops going right" going right (2176 -> 2441) |
| 245 ceiling | from below **PASS**, from above **not run** | jump under it: feet apex 698 against 662 in the open (head stopped at the ceiling). The climb onto it used stock one-way stairs and failed like 239, so the fall-through-from-above check never ran |
| 240-242, 246, 247, 251, 252 | not run | the layout depended on stairs that hold a body |

**Diagnosis (Opus).**
- **Stairs:** floor probe 823C2D80 (port `collshapes.h` floor_probe).
  - A floor slope without 0x02 pushes up only while the feet are inside its own cell, and an air cell ends the probe
    with "no ground".
  - Only solid cells (0xFF / full kinds) step up and go on into the cell above.
  - The stock stages always put solid under their floor slopes: Chapter 1 has 112 floor slopes without 0x02, and all
    112 have 0x03 directly below.
  - So "a floor slope with nothing solid under it" (the §1 inference) loses the body at each piece boundary: the feet
    sit in the empty cell under the next piece. Climbing then depends on sub-pixel luck, and enemies drop.
  - The player-only alias itself works: same profile as stock.
- **Walls:** the stand-in 0x00 lets the player's walk check (82455AD0, raw cells) pass. The wall probes alone do not
  stop a walking player. The probe's shape branch is right; the blocking has to come from the walk check (a
  direction-aware hook), so §4's stand-in plan does not work for walking bodies.
- **Ceiling:** works from below as designed.

**Fix proposal (not built; needs the user's go-ahead, then ONE re-run):**
1. Floor probe: when the feet are in the top 7 px of an empty cell and the cell above is a one-way floor slope whose
   surface at x is within reach, continue the climb into it, as the stock solid fill does.
   - Bodies walking under a stair have their feet at yy 15 (or 7 on half cells), so they are untouched.
   - Going down is the same as stock (the cell above a slope is air in stock stages too).
2. One-way walls: a hook on the walk check that blocks motion into the wall's blocking side; the probes stay as they are.
3. In the re-run level, put the ceiling's approach on solid stairs.

## State left behind

- No harmonyrecomp running; server PIDs 33212 / 58876 stopped; pad unplugged; lock "none".
- The `recomps\wrexxial\game` dxgi.dll is the 0366d5b build (play_chapter copies tools\bin's).

## One-way collision re-run (2026-12-03 23:55, Wrexxial `recomps\wrexxial\game`, proxy 87afccb)

One launch, one level (kit docs/start_here/level_editor_scripts/oneway_check). The pad runner walked every step, and
then the user played the level by hand (the user's words are the main result). The runner was stopped before its end
so the game stayed open for the user, so its per-frame player log is lost; frames and step positions are kept.

| Item | Result | Evidence |
|---|---|---|
| 253 boot | **PASS** | features line `oneway-walls: 1 hook`; collshapes self-check 1,596,036 comparisons equal; kinds line names hodkinds 1-4; 2,210 `floor (stair support)` trace lines |
| 254 stairs, player | **FAIL (better, still buggy)** | user: stock-code 45° "a little buggy, can fall through where they meet"; player-only 45° "fell through in the middle of the slope but top works better, still buggy walk up/down"; 2-cell "buggy walk up/down but not near as much, top seems okay"; 4-cell "less buggy walk but still buggy, top fine" |
| 256 stairs, enemies | **FAIL** | user: pen 1 (player-only flight): "stuck inside"; the enemy in the other pen "cant walk up slope"; on the enemies-use flight both axe armors "stuck outside, cant walk up" |
| 257 walls | **FAIL** | user: "can walk through either side" of both walls. The runner also walked left through the "stops going left" wall (2337 -> 2175) |
| 258 / 245 ceiling from above | **PASS** | user: the stock stairs to the ceiling "works fine"; "One way ceiling works fine" |
| 255 drop | not judged | runner's drops ended on the floor (y 731-736); the user reported no drop issue |

New request from the user: a **one-way floor** (jump up through it from below, but no dropping down through it).

# One-way collision round 2 game check (2026-12-04 00:33-00:49 KST, Opus; user's OK relayed by the coordinator)

Proxy df5dcf9 (tools\bin\hodproxy\dxgi.dll copied by Play), Enhanced Level Editor Features v9, Wrexxial v0.6.0 copy
`recomps\wrexxial\game`, server_nomnk.py (no mnk), ViGEm pad. The user watched and commented during the runs. Kit:
`docs/start_here/level_editor_scripts/oneway_check` (README). Four launches:
1. the master level (mklevel.py);
2. stairs from behind and below (mkunder.py), added after the user's note "you never test walking/jumping through
   them from the other side";
3. the master level again, with stair tiles drawn in their collision shapes (mktiles.py, custom tileset
   `oneway_stairs`, asked by the user) and the player's state logged;
4. 45° stairs onto solid ground and "^" peaks, each as player-only, stock-code one-way and stock filled
   (mktop.py, asked by the user).

| # | result | evidence |
|---|---|---|
| 259 boot | **PASS** | self-check equal (1,596,036 comparisons); `hodkinds 4`; `oneway-walls: 1 hook` |
| 260 stairs | **PASS** | All four flights were walked up to y 672 and down without a drop; Down + jump dropped through. Y moves in 1 px steps, with no reversal on any stair. User: "these are way smoother stairs" |
| 260 from behind / below | **PASS** | Run 2: walked under every flight both ways; player-only and stock-code behave the same (a 10 px step onto the lowest piece from behind, as before). Short hops under a high end fell back to the floor (nothing caught mid-air). Full jumps up through it landed on the stairs (y 674-684) |
| 261 walls | **PASS** | Left wall stopped at x 2292, right wall at x 2395; both let the player through the other way. User: "walls seems to work now" |
| 262 one-way floor | **PASS** | Jumping from below landed on it at y 688; Down + jump stayed at 688; walking off its end fell to the floor |
| 258 ceiling | **PASS** (as before) | jump under it stopped the head (feet apex 696); falls through from above |
| 263 control pen | answered | All three pens end the same: both axe armors stand on the pen floor, none on the stairs. This includes the stock filled control flight, so the base axe AI doesn't stay on or climb these stairs. The one-way kinds are not the cause of 250 / 256 |
| 264 one-way pens | as the control | same picture as the control pen |
| top-of-stairs "landing" (user) | **vanilla, left as is** | Run 4, the player's state logged: past a "^" peak (up slope meeting down slope) the ground class (player +2400) reads 0 for one frame. Then the control object's +580 shows 15 and 21 (a landing) and x stalls a frame. It happened on 2 of 4 passes on player-only, 2 of 4 on stock filled (the base game's build) and 1 of 4 on stock-code peaks. It never happened where 45° stairs meet solid ground. The user agreed: "only happen on peak meeting slopes"; same in normal slopes, so no fix |

- Why the peak blip happens [code, sub_82454AA8]: the class comes from the code at the feet, paired with the floor
  probe's push there. Past the peak, x is already on the down piece while y is still the peak's, so the feet are
  1 px above the surface. The game's own geometry; it does not depend on the fill.
- Not run: 251 (item drop on a player-only flight) and 252 (a room with both kinds and other shapes).
- State left behind: no harmonyrecomp running; server PIDs 36556 / 28232 stopped; pad unplugged; the save put back
  after each Play; lock released ("none"). The data is in `%TEMP%\oneway_check\run1..run3` and `run` (run 4).

## One-way collision: can enemies climb stairs at all? (2026-12-04 00:51-01:20 KST, same OK, user watching)

Asked by the user ("make sure these enemies can even go up normal slopes, does their AI allow it?") and the
coordinator (the user's report: "Enemies still cant seem to walk past or up these slopes"). Kit: `mkclimb.py <kind>
<enemy> <col>` + `OW_STEPS=climb` (CLIMB_N steps, CLIMB_PX the player's spot). Each run has one enemy and one flight
on the floor, filled (the base game's build) first.

| try | enemy | result |
|---|---|---|
| 1 | axe armor, player on a plateau 64 px up, 224 px away (3 kinds) | never woke (HP unchanged): too far, user "not close enough" |
| 2 | axe armor on the player's floor, 240 px, a 4-step "^" between (3 kinds) | did not engage; user "still not close enough" |
| 3 | spear skeleton (ya_skl) | first launches refused: the other session's in-progress `kinds.py` gimmick-tag change (my server held the old module); a server restart fixed it. User: it throws too |
| 4-5 | Minotaur (minoHD), 116 px | engaged (player hit, HP 303 -> 283) but jump-attacks over the flight (user: "he will do jump attacks over collision") |
| 6-7 | zombie (zombi), 116 / 80 px | rises beside the flight and sinks back before crossing it (user: "zombie goes under before getting to the collision") |
| 8 | Enemy Maker pacing clone (EM22 normal) | not exportable: its sound files are gone and a changed script needs its compiled build again (not done: no compiled mod code) |

- **Not settled:** whether a base-game walker climbs even normal filled stairs. None of the Chapter 1 walkers tried
  walks far toward the player at floor level. The axe armor keeps its distance and throws; the skeleton throws; the
  Minotaur jumps; the zombie sinks. The base game has no patrol paths or navmesh: each enemy's think decides where to
  go, and the shared step sub_82243EA8 moves the body.
- **What is known:**
  - In the pens, enemies walked **down** the enemies-use flight. The trace shows the floor probe holding them, with
    stair support from 82244094 / 82244A34.
  - Offline, enemies read player-only pieces as air.
  - Nothing showed an enemy blocked by a player-only flight. None of these enemies tried to cross one at floor level.
- **Next:** a patrolling test walker that ignores the player and crosses the flight both ways. That is an Enemy Maker
  scripted (Lua) clone, or fixing EM22 normal's sounds and build. Then one launch per kind: filled, enemies-use,
  player-only.
- State: no harmonyrecomp; server PIDs 50004 / 64456 stopped; pad unplugged; save put back after every Play; lock
  "none".

## One-way collision: scripted patrol walker on the three stair kinds (2026-12-04 ~01:05-01:13 KST, same OK)

Asked by the coordinator after the climb tries above. The walker is an Enemy Maker base-game copy of the axe armor
(`base: "axe_am"`, `ai: {mode: "replace", level: "script"}`). Its script only walks (`move forward 1.0`) and turns at
home - 24 px and home + 240 px, whatever the player does. The proxy's base-clone engine runs it, with no compiled code
and no base-game AI changed; the game's own enemy step moves the body. Kit: `mkclimb.py <kind> walker 60` with
`CLIMB_N=4 CLIMB_PX=300`, then `OW_STEPS=climb`. Proxy: the enemy-gate session's 01:05 dxgi.dll (2,104,320 bytes).
Its boot check: behaviour self-check passed, collshapes self-check equal, `hodkinds 4`, base clones engine 3.
One launch per kind; the walker's sprite was tracked in every capture (scratchpad `track.py`, crop 120,290-400,358).

| kind | crossings | feet at the peak columns (floor = 56) | result |
|---|---|---|---|
| filled (stock 45° over 0x03, the base game's build) | 5 passes over the "^", both ways, x 119-208 | 29-41: up and over | **PASS** |
| enemies-use (stock-code one-way) | 5 passes, both ways | 34-41: up and over | **PASS** |
| player-only | 5 passes, both ways | 51-57: walks through at floor level | **PASS** |

- It never stopped at the flight: x is the same for more than 12 frames only in the 30 frames after it spawned.
- So base-game bodies climb and walk down the enemies-use stairs, and pass through player-only ones. The earlier
  "enemies can't climb" reports came from the enemies' own AI, which won't walk them toward the player (see the table
  above), not from the collision.
- Data: `%TEMP%\oneway_check\walk2_filled`, `walk2_code`, `walk2_po` (`strip.png` in each). The first filled try,
  `walk1`, had the turn sign inverted and walked off to the left; the code run was repeated once after typing
  reached the game window.

## Enemy patrol paths (owed 271-276), 2026-12-04 02:07-02:19 KST (patrol paths session)

Uncommitted patrol paths build on 0d33eed, `tools/bin/hodproxy/dxgi.dll` (the stairs run used the 02:16 build, md5
e37abf32...), copy `recomps\wrexxial\game`, no mnk, through the lock. Kit:
`docs/start_here/level_editor_scripts/patrol_check` (mklevel.py, mkstairs.py, patrol_run.py, vanilla_run.py, analyse.py).
- Probe 1 (custom stage, 10 paths and an unpathed control Skeleton): PASS. The log said `kinds: enemy_paths on (20
  placements on 20 paths)`, 2 hooks and no fingerprint warning. While the player stood away (14 s), each pathed enemy
  covered its path at the path's speed, paused and turned at each end: the Skeleton, Axe Knight and miniboss Minotaur
  on the floor; the Peeping Eye, Imp and Witch in 2D; the DLC Bat (500-800, flying animation) and Gaibon (2550-2750);
  a data-only Skeleton copy (stock vtable) and an Axe Knight copy with gravity 1.25 (copied vtable). The control
  Skeleton stayed at 1250. Walking up to them, each left its path (`left its idle state`) and fought as stock; the
  Skeleton went back to its path afterwards (resume).
- Found: the Peeping Eye's own vy kept growing while on the path, so it drifted. Fixed (rest_vy: its vy goes back to
  0 after each frame), not yet game-tested (owed 289). Gaibon never woke: the player was more than 200 px below it.
- Default chapter (chapter 1 with the same kind file and both hooks in): PASS. No `recorded on path` line; its
  Skeletons, Axe Knights, Minotaur and Peeping Eyes acted as stock.
- Stairs (mkstairs.py: three 4-row 45-degree flights on one floor, a Skeleton and an Axe Knight on a there-and-back
  path across each): PASS. On the stock filled stairs and the enemies-use one-way stairs both walked up and over (top
  64 px above the floor: Skeleton y 718 to 654, Axe Knight 712 to 648). On the player-only one-way stairs both walked
  straight through at floor level (y never left 718 / 712). Walking up to flights A and B, the enemies left their paths
  and fought, and the flight A Skeleton went back to its path. The player never reached flight C (the walk step
  timed out at x 1398), so there the wake was not covered; probe 1 covers it.
- Data: `%TEMP%\patrol_check\run`, `run_stairs`, `vanilla`. State: no harmonyrecomp; the editor server's PIDs were
  stopped; the lock is "none".
- State: no harmonyrecomp; server PIDs 38500 / 40596 stopped; lock "none"; the enemy-gate session was told dxgi.dll is
  free.

## Enemy-switch groups and switched mirrors (2026-12-04 01:13-01:23 KST, tonight's OK; owed 265-268)

Level `docs/start_here/level_editor_scripts/gate_check/mklevel.py`, a one-room stage with three penned zombies
(melee only: no projectile enemies, the user, 2026-12-04). E1 and E2 are in group 1. A group-1 enemySwitch (send on)
has bossDoor D1 and a SWON warpMirror under it. A plain enemySwitch sits on E3 with bossDoor D2. It ran through
`gate_run.py` (ViGEm pad, no mnk mode, HP 1 by memory write). Proxy: rebuilt 01:17 from 563c379 plus the hub decoder
fix below.

| # | check | evidence | result |
|---|---|---|---|
| 265 | boot | `kinds: boss_rules on (0 tag rows, 0 need rows, 2 gate rows; hodgates 1)`; boss-rules 5 hooks, gimmick-tags 5 hooks, self-check passed | **PASS** |
| 266 | group door | after E2 died the player stopped at x 347 (D1 at 352); after E1 died: `enemy switch group 1 fires: its 2 enemies are beaten`; walked back through D1 | **PASS** |
| 267 | switched mirror | before: not drawn, no prompt, RT did nothing (x stayed 296); after: drawn with "Enter mirror", RT warped to x 648; log `a switched warp mirror was turned on` | **PASS** |
| 268 | stock switch | E3 killed, walked through D2 at 840 to x 880 | **PASS** (D2 was not walked into before the kill) |
| 269 | retry | not run | owed |
| 270 | online | not run | owed |

- First launch (01:14): both features were OFF: `sub_8238F070 / sub_823AF7D0 starts with an instruction the hub does
  not move`. The hub's prologue decoder had no `bswap r32` or `cmp eax, imm32`. Both were added to `hub.h`'s whitelist,
  and the self-check got two new vectors. Every other hooked function is unchanged.
- Second launch: `boss_rules off (no boss_rules.txt)`. HEAD's `kinds.write_files` writes only the three mod kind
  files, so the loader's `boss_rules.txt` never reached the game. This affected multi-boss need/tag rows too. The
  patrol-paths session's uncommitted `ENGINE_FILES` change fixes it; the third launch ran with it.
- The player's HP stayed full (303) in the third launch: no hits. In the first launch the axe knights' thrown axes
  hit the player and broke the scripted inputs.
- Data: `%TEMP%\gate_check\run` (frames, player.jsonl, log.txt). State: no harmonyrecomp; the server's PIDs were
  stopped; the lock is "none".

## Scripted enemies online, single-player regression (owed 284), 2026-12-04 02:05-02:15 KST (reserve-1204-3)

Commit 1ec1604, dev proxy `workehaviour_dev\out\enemysync_proxy\dxgi.dll` (md5 98148910...), copy
`recomps\wrexxial\game_bhboot`, no mnk, through the lock.
- Boot check (`bh_boot.py 40`): PASS. The engine loaded, the demo mod ran, the event hooks were ok, 13 samples, none not responding.
- Chapter 1 as Simon (`play_chapter.py --no-mnk`, demo mod on, ~60 s in the stage): PASS. The player updates ran
  (first frame, tick, spawn and remove lines), and with them the new role query, which runs every 500 ms. There was no
  `online role` and no `first enemy following` line (offline stays offline), and no crash.
- Not covered: a level with a scripted `instead` enemy offline (that code returns at once while offline; the
  fields_golden suite covers the thunk), and the two-player items 285-288.
- `bh_proof.py setup` is broken (`itemslots` KeyError for the refectio glyph's uid), which has nothing to do with this
  change. State: the game was closed by PID, and the lock is "none".


## Enemy-switch groups: retry (EG-5) and the editor's Play path (2026-12-04 02:19-02:24 KST, tonight's OK; owed 269)

Run with `gate_check/gate_retry.py`, one launch through the editor's Play (no mnk mode, ViGEm pad). The level is
mklevel.py's, with E3 also set to "must be beaten" (one need row). Zombies only. Proxy: tools\bin\hodproxy\dxgi.dll
from 01:31 (the patrol session's build of the tree with 563c379, 0017435 and c4d75de; it has "hodgates 1").

| check | evidence | result |
|---|---|---|
| Play writes the rows | `kinds: boss_rules on (0 tag rows, 1 need rows, 2 gate rows; hodgates 1)`. Play wrote `boss_rules.txt` itself (c4d75de); the stale copy had been deleted first | **PASS** |
| first run | E2 then E1 killed; `enemy switch group 1 fires`; walked through door 1 to x 400 | **PASS** |
| retry (269) | player HP 0 by memory write; menu after 10.5 s; Down x4 + A "Start the Game"; new run after 32.6 s. Door 1 shut again (stopped at x 347). After E2 alone it was still shut (stopped at 347) | **PASS** |
| online (270) | needs a second player | owed |

- State: no harmonyrecomp; server PID 19484 stopped; lock "none". Data: `%TEMP%\gate_check\retry`.

## Equipment abilities (ability.<name>), 2026-12-04 02:22-02:42 KST (ability-grants session, tonight's OK): NOT RUN, game crashes

Commit 8d648e0 (scripted `ability.<name or id>` grants). Dev proxy (scratchpad build of the working tree, md5 67b88e9d...),
copies `recomps\wrexxial\game_abtest` (of `game`, then of `game_bhboot`), `play_chapter.py --number 1 --no-mnk --launch
<exe + roots> --proxy <dll>`, a test mod via HOD_BEHAVIOUR/HOD_FEATURE_DATA, through the lock.

| Run | Result |
|---|---|
| 6 starts (Soma and Simon, chapters 1 and 2, with and without the mod, with and without memory reads, with and without a ViGEm pad) | **CRASH** every time about 4 s after the first player update: `exception 0xC0000005 at harmonyrecomp.exe+0x18EC63F, read address 0x10000000A` (guest 825A5A60 +0x8F, called from 825A5618 / 825A4860 / 825A8280, on a thread that is not the player update). The proxy log stops after `first after_update` |
| Baseline: the 0.7.0 release proxy (`work\behaviour_dev\out\release_proxy`, md5 2175ba5c...), no mod at all | **Same crash, same address** at 02:37, so it is not the ability change |

- The 02:05 sweep (game_bhboot, Simon, chapter 1) ran 60 s without a crash; something shared changed between 02:15
  and 02:30 (not play_chapter.py, dev_unlock_lib.py or gamepaths.py, which are older). Cause not found.
- Owed: the ability check itself (stat +404 + 4 id rises for 3/12/14 while granted, falls on withdraw). Crash files:
  `%TEMP%\claude\s\660784862920\scratchpad\crashes`. State: no harmonyrecomp, game_abtest deleted, lock "none".
- **Cause found (2026-12-04 ~03:10, offline, Opus; reserve session):** nothing shared changed. The copy step in the
  crashed runs' scripts (`ab_plain.py` / `ab_noread.py` line 101, `ab_test.py` before its fix) is `shutil.copytree(SRC, COPY,
  ignore=shutil.ignore_patterns("logs", "hodproxy.log", "game_*"))`, and ignore_patterns applies in EVERY folder, so
  it also left out `assets\data\menu\game_ui0.dds`, the HUD texture and the only game data file named `game_*`. The
  crashed log has `NtCreateFile FAILED: D:\data\menu\game_ui0.dds` at stage load, which no good run has. With the
  texture NULL, the HUD's 2D quad draw (guest 825A5A60 begins `lhz r10,10(r3)`, the texture's height; r3 = 0) reads
  guest 0xA shortly after the stage starts. The real installs all still have the file (131200 bytes). To fix it, filter
  `game_*` only at the copy's top level. Not re-run in game yet.
- Side note, not checked: `play_chapter.py 1` (positional chapter) takes the slow path, which ignores `--launch` and
  starts run-game.ps1 ("game window not found" for Wrexxial); use `--number`.

## Statuses inflicted: `hod.add_status` and poison on hits (S1-S4), 2026-12-04 02:42-03:00 KST (status-infliction session, tonight's OK)

Level `docs/start_here/level_editor_scripts/status_check/mklevel.py` (one room, one penned zombie, no projectile
enemies), runner `status_run.py` (ViGEm pad, no mnk mode, dev proxy `work\behaviour_dev\out\proxy_status\dxgi.dll` md5
623f9c46... built from 9ecc64f plus the working tree), behaviour mod `statustest.lua` through `--start-env`. Soma.

| # | check | evidence | result |
|---|---|---|---|
| S1 | `hod.add_status(p, "curse", 5)` | player +2816 read 5.0, then 4.50, 3.49, 2.49, 1.49, 0.49 one second apart; `has_status(p, "curse")` false afterwards | **PASS** |
| S2 | `hod.add_status(p, "poison")` (the game's time) | +2812 read 30.0 and counted down one per second; +2824 (tick period) 1.0; a 3 HP poison tick each second in the `hit` log | **PASS** |
| S3 | `ability.39` granted, then `hod.add_status(p, "curse", 5)` | the call queued (true), but `has_status` stayed false and +2816 never moved: the game's immunity check refused it | **PASS** |
| S4 | `hod.attack_rule{add_elements = {"poison"}}` and a whip on the penned zombie (its +216 poison value set to -100) | the first hit: enemy +524 0 -> 1, +528 30.0 counting down, HP falling 1 a second | **PASS** |

- Run 1 stopped at x 213 and didn't reach the zombie. Run 2 killed it in one hit (8 HP). Run 3 set its HP to 500 after it rose (a zombie sets its HP when it rises). The game then set +152 back to 8 when the poisoning hit landed, and the zombie died at 7.3 s.
- Not covered: stone, online (two machines), and a control whip without the rule. Soma's base weapon carries no poison, so the bit came from the rule.
- Data: `%TEMP%\status_check\run` (rows.jsonl, proxylog.txt, frames). State: no harmonyrecomp; editor server stopped by its PID; the
  dev game's dxgi.dll is tools\bin's again (play_chapter put it back); lock "none".
- Side note for the ability-grants session: this run's proxy included the working tree's `bh_ability.h`, and the
  `ability.39` grant worked with no crash (its 02:22 check above crashed).

## 2026-12-04 02:46-02:56 KST: Cerberus HP in "The Moonlight Within" (cotm-enemies v5): not cut (reserve-1204-3)

The tester's chapter (.hodchapter, Cerberus row HP 2500, placement flags 0), installed as chapter 12 (package 20,
stage20_00), with Dana's cotm-enemies v5 (ROM files extracted), on a private copy `recomps\wrexxial\game_r24` (kit
`work\r24_kit`, proxy 1ec1604's dev build). Single player, Soma (character 0), no mnk, ViGEm pad, shared lock.

| # | Check | Seen | Result |
|---|---|---|---|
| C1 | Cerberus at spawn: stand-in +152 / +156 | 2500 / 2500 (the row's HP, no 20-25 % share) | **not cut** |
| C2 | Awake and fighting (player start moved beside it in the copy's set.dat, restored after) | max HP stayed 2500; stock hits took 9 each (2500 -> 2437 after 7 hits) | **not cut** |
| C3 | Current HP written to 30 (max kept), then hit | 30 -> 21 -> 12 -> 3 -> dead (death + dying events) | +152 is the pool that kills it |

- Verdict: with `"think": "instead"` Legion's HP split doesn't touch Cerberus. It has the full row HP, about 280 Soma
  hits at level 1. No PR to Dana. The "died in about 3 hits" report fits the online desync fixed in 1ec1604, not the HP.
- Not covered: online play (two machines), Dana's own row (1200) and placement flags other than 0.
- Moving the player through body +328 or entity +0x58 doesn't stick. Moving the player start in set.dat does
  (game coordinates are half the set.dat values).
- Data: scratchpad `r24\{A..F}.txt`, `*.proxy.log`. State: no harmonyrecomp, pad daemon stopped by its PID, set.dat
  restored, lock "none".

## Statuses inflicted: stone (owed), 2026-12-04 03:04-03:12 KST (status-infliction session, tonight's OK)

The same kit as above (`status_check/status_run.py <port> <dll> stone [mash_at]`, behaviour mod `stonetest.lua`), the
same dev proxy (md5 623f9c46...), the dev game, no mnk, ViGEm pad, one penned zombie. Two launches: mashing from 18 s
(`run_stone`) and from 45 s (`run_stone_45`).

| # | check | evidence | result |
|---|---|---|---|
| ST1 | `hod.add_status(p, "stone")` | `has_status(p, "stone")` true from the next update; the player didn't move; HP unchanged (303) | **PASS** |
| ST2 | stone has no timer | +2820 (the stone slot of the timer row) counts DOWN from 0 while stone (-7.9 after 8 s, -34.4 after 34 s) and nothing cures it: no input for 7 s (run 1) and 34 s (run 2), still stone | as the RE said |
| ST3 | the game's own break-out | A/X alternately every 0.1 s, stick flipping: free ~0.9 s after mashing began (run 1; the first move at 18.8 s), ~1-2 s (run 2) | **PASS** |
| ST4 | `ability.40` granted, then `hod.add_status(p, "stone")` | queued (true), `has_status` stayed false (run 1, after the break-out) | **PASS** |
| ST5 | `attack_rule{add_elements = {"stone"}}` whip on the zombie (its +214 stone value set to -100) | the first hit: enemy +544 0 -> 1 (stoned); the next whips killed it within 1.2 s (HP 8 -> -11.8; the game set its HP back to 8 at the stoning hit, as with poison) | **PASS** |

- **Soft-lock:** stone lasts until the player mashes. A player who presses nothing stays stone for good (34 s
  measured, no timer in the code). No other way out was seen. A script can end it with `hod.cure_status(p, "stone")`.
  A stone add while already stone, or right after the immunity grant while still stone (run 2, t 35), changed nothing.
- Not covered: online (two machines); whether an enemy's hit on a stone player breaks it.
- Data: `%TEMP%\status_check\run_stone`, `run_stone_45`. State: no harmonyrecomp; editor server stopped by its PID;
  the dev game's dxgi.dll put back to tools\bin's (md5 afa33086..., copied after the lock was released and no game ran);
  lock "none".

## Equipment abilities (ability.<name>), retry 2026-12-04 03:08-03:12 KST (ability-grants session): PASS

Correction to the 02:22 entry above: that crash was my test copy. Its `ignore_patterns("game_*")` applied at every
folder level and left out assets\data\menu\game_ui0.dds (coordinator 13, 2e23650). It was not the game or the 0.7.0
proxy. This time the copy skipped `logs`/`game_*` only at the top level. Same dev proxy (md5 67b88e9d...), a copy of
`game`, Simon, chapter 1, `--no-mnk`, no input, through the lock. The test mod calls `hod.add_mastery(p, "subweapon",
5, 1)` once a second. Phase 1 grants ability.thief_ring 1, ability.master_ring 1 and ability.spiked_boots 50; phase 2
withdraws them.

| Check | Result |
|---|---|
| Ability totals by memory (status stat +404 + 4 id, every 0.25 s) | **PASS**: phase 0: none. Phase 1: 3 = 50.0, 12 = 1.0, 14 = 1.0 (39 samples). Phase 2: all 0.0 (201 samples) |
| Engine line | `behaviour: equipment abilities: 3 granted to player 0 (object 4122D5C0) in the equipment sum` |
| Mastery path (8245D008 reads id 12) | **PASS**: 1 point per award before (6 awards), 2 while the Master Ring is granted (9 awards), 1 after (50 awards). Each phase change had one award with the previous phase's points, from the order within that frame |
| Crash | none |

- Not covered: the drop roll's Thief Ring count (needs kills: penned enemies), the chest counter, two players.
- State: the game was closed by PID, game_abtest was deleted, and the lock is "none".

## Equipment abilities: the Thief Ring's drop count, 2026-12-04 03:22-03:24 KST (ability-grants session): PASS

Same dev proxy (md5 67b88e9d...), a fresh copy of `game`, Simon, chapter 1, `--no-mnk`, no input, through the lock. The
test mod's phases: phase 0 grants ability.thief_ring 1, phase 1 adds a second grant (count 2), phase 2 withdraws both.
Every 2.5 s it kills the nearest enemy with `hod.strike` (power 9999 at the enemy's place, not chased). The kill goes
through the game's own death handler (82247990), which calls the drop roll 82242F18, and the roll reads ability 14
(LUCK.md 3.2). Python read the slot the roll reads (stat +404 + 4*14) every 0.25 s and noted its value at each `death`.

| Phase | Kills | Ability 14 at the kills | Expected |
|---|---|---|---|
| 0: one grant | 6 | 1.0 | 1 |
| 1: two grants | 5 | 2.0 | 2 |
| 2: withdrawn | 3 | 0.0 | 0 |

- Not covered: the drop roll was not stepped through (the value is read from memory at the kill, not inside the roll), a
  worn ring plus a grant, the chest counter 823AAC68 (needs a chest), and two players. No crash.
- State: the game was closed by PID, game_abtest was deleted, and the lock is "none".

## Enemy patrol paths phase 2 (owed 289-294, `move path`, two bosses), 2026-12-04 02:56-03:25 KST (patrol paths session)

Uncommitted phase-2 build on 4f62288, `tools/bin/hodproxy/dxgi.dll` (02:43 build; Gaibon rerun on the 03:08 build),
copy `recomps\wrexxial\game`, no mnk, ViGEm pad, through the lock. Kit: `docs/start_here/level_editor_scripts/
patrol_check` (mkphase2.py writes the copies, flyers and bosses levels; `PATROL_LEVEL=<name> patrol_run.py`; control
and gaibon levels made from them). Positions read every ~5 ms (analyse.py).
- **Copies (owed 293, 294, phase 2): PASS.** Yorick (succ) walked its ping-pong path (703-947) the whole run. The
  `extend` Skeleton copy walked its path by the hook, then at its AI's first move the log said `its AI has it now,
  the path lets go` and it chased (90 px/s). The `replace` Skeleton copy with `move path` walked its path at the
  path's 60 px/s and turned at each end (log `an enemy's own AI or script walks its path`), then chased when the player
  came within 200 px. The Zombie copy (`replace`, `move path`; a class with no hook row) walked its path all run. The
  `replace` copy whose AI says only `move stop` stood at 2400 (the level check warned that its AI never says `move
  path`). Not reached: the hand-back (`move path` again once the player is far); the player stayed close.
- **Flyers (owed 289, 290): PASS, the Medusa Head refused.** The Peeping Eye rose from its spawn (y 730) to its box
  loop and then held y 560-640 for 48 s (no drift: the rest_vy fix works). It left the loop and chased once the player
  was near. The Ghost, Harpy, Ectoplasm, Crow, Ketsugan and Phantom (Giant) Bat each flew their paths; the Harpy and
  Ectoplasm turned, the others keep one facing as stock. None of these woke with the player 150-220 px below. **A
  control run with no paths: they didn't wake there either** (stock wake ranges), so the paths don't block wakes. The
  **R. Medusa Head failed**: about 3 s in, its appear state put it at the left edge of its patrol box (the whole room)
  and it crossed from there, in the control run too. It is taken out of the path classes (proxy, tools, editor, docs).
- **Bosses: PASS.** Glasya Labolas slid along its path (804-1146) in its idle pose, facing each way. It noticed the
  player as they walked past, fought (states 3, 4, 6) and never went back to the path. The Succubus placed with "No
  disguise" walked its path (1554-1897), then left it and chased the player (to x 863).
- **Gaibon wake (owed 292): PASS on the rerun.** The first layout kept the player over 100 px away in x (its wake needs
  |dx| <= 100, |dy| <= 200). Rerun with its path at y 690 over 1150-1450 and the player walking to it: it left the path
  (states 2, 3) and fought; the player was stopped by its hits at 1147.
- Not run in game: a game mod's scripted enemy with `hod.enemy_path` (needs a test mod; built and compiled only). The
  game, the editor server and the pad were closed by PID after each run.

## Timed stone: hod.add_status(p, "stone", 3) ends by itself, 2026-12-04 03:30-03:35 KST (status-infliction session, the coordinator's follow-up)

The status_check kit in its new `stonetimed` mode (`status_run.py <port> <dll> stonetimed`, behaviour mod
`stonetimed.lua`). The dev proxy with the timed stone (`work\behaviour_dev\out\proxy_status`, md5 4d206bcb...), the dev
game, no mnk, the ViGEm pad only whips the penned zombie before t 12 and then presses nothing.

| # | check | evidence | result |
|---|---|---|---|
| TS1 | `hod.add_status(p, "stone", 3)` at script t 12.01 | returned true; `has_status(p, "stone")` true from t 12.04 | **PASS** |
| TS2 | the timer | player +2820 read 3.0, then counted down to 0 in 3.0 s (runner 10.71 -> 13.71) | **PASS** |
| TS3 | it frees itself with no input | stone true at t 14.84, false at t 15.09 and after (the engine's Remedy call); HP unchanged (303) | **PASS** |

- Data: `%TEMP%\status_check\run_stonetimed`. State: no harmonyrecomp; editor server (port 8849) stopped by its PID;
  lock released; the dev game's dxgi.dll put back to tools\bin's (md5 9b3073f8..., copied with no game running).

## Cast "handled" really replaces the sub-weapon, 2026-12-04 03:00-03:50 KST (reserve-1204-6, coordinator task; commit ac10d45)

Proxy from HEAD + the fix (md5 932c8ef5..., then rebuilt on ae64152 as 4e08e1fd..., same region), a copy of the dev game
(`recomps\wrexxial\game_cf`, removed afterwards), Ch1, no mnk, ViGEm pad. Test mod `sw-cf`: odd casts answered
"handled", even ones "native"; it logs cast, cast_fire and shot-kind spawns.

| # | check | evidence | result |
|---|---|---|---|
| CF1 | Simon (9), Bible (index 5) | each handled cast: one "cast handled" proxy line, one cast_fire (at 432, 2336, dir 1), 1 shot spawn (the launcher); native casts: 2 | **PASS** |
| CF2 | Jonathan (2), index 0 | handled cast: cast_fire, no knife made | **PASS** |
| CF3 | Soma (0), kind 3 index 23 | handled: 1 shot spawn, native: 2 | **PASS** |
| CF4 | Charlotte (6), spell kind 5 index 8 | handled: cast_fire at the cast point, 1 spawn; native: the spell's own spawns | **PASS** |

- The spawns logged after a handled cast that came right after a native one belong to the earlier native object (they start
  0.5 s or more later, at that object's cadence). MP and the throw pose stay on a handled cast (spec). The game and the
  pad daemon were closed by PID, the lock released.


## Getsu host: the sword's wave (#298), 2026-12-04 03:48-04:12 KST (reserve 8b956e86, coordinator task)

Copy `recomps\wrexxial\game_fw` with kit `work\fw_kit` (HEAD tools + this fix's template.py, build.py, fuma.json; both
removed afterwards), pinned proxy md5 15fda9df..., Ch1, no mnk, ViGEm pad. Test character `charhost-fuma13` (seat 13,
own sword row 0x9E). An Axe Armor penned 40 px ahead and 25 px up.

| # | check | evidence | result |
|---|---|---|---|
| FW1 | host with `wave_request` only (li r4,0x90 rebuilt in) | record queued (+0 0x90, kind 1) per swing, but no shot object, no wave, HP 5000 | **FAIL** (led to FW2) |
| FW2 | cause: ctrl+752 | stock Getsu's record +12 = 0, the host's -1; ctrl+752 written to 0 live: wave shows, 4-5 HP a swing | found |
| FW3 | host rebuilt with `wave_level` (li r5,0) | ctrl+752 = 0 from the start; wave on each standing swing; HP 5000 → 4996 → 4991 → 4987 → 4982 (stock Getsu: 5000 → 4996 → 4991 → 4987) | **PASS** |
| FW4 | Axe Armor host: batch 2's `charhost-axeown13` and the plain `charhost-axearmor13` | no HP loss at 40/-25, 24/0 and 30/-20, facing the enemy; the first run faced away | **FAIL**, not the Fuma cause (open) |

- The crouching (XD) and air swings didn't hit the enemy penned 25 px up; not checked further. The host's wave stays at
  level 0 (stock picks 0-2 from the sword's level, for character ids 10-11 only). The game and the pad daemon were
  closed by PID, the lock released.

## cast_fire R9-3, R9-4, R9-6 (the thrown sub-weapon example), 2026-12-04 04:24-04:55 KST (reserve-1204-6, coordinator task)

Proxy from HEAD + the handled fix (md5 4e08e1fd..., then 276e6406... with the dir fix), a copy of the dev game
(`recomps\wrexxial\game_cf`, removed afterwards), stock Simon (9), Ch1, no mnk, ViGEm pad. Test mod `sw-r9`: the worked
example `examples/lua/thrown_subweapon/main.lua` with Simon's Bible (5) and index 2 claimed "handled", no PC-98 art
(nothing drawn; the base-game sprite path was refused by hod.sprite), log lines for cast, cast_fire, burst, hit, mastery.

| # | check | evidence | result |
|---|---|---|---|
| R9-3 | a hit cutting a throw short | `cast` and `cast_fire` arrive in the same frame on all 11 casts (0 ms apart): the object is made inside the cast; there is no frame for a hit to cut. A live hit wasn't got (the penned sf_bor never hurt Simon) | **PASS** (by construction) |
| R9-4 | state 16 and its throw point | state 16 = in the air (jump: 11, 14, 16, 17 landing); crouch is 7/8, a crouch cast stands into the throw state 23 (index 2). The point is `p.x`, `p.y` for standing (2336.5), crouch (2336.5) and the jump (2296.4) | **answered** |
| R9-6a | terrain | a throw to the left burst on the wall at x 278 (0.42 s); right throws ran their 1 s life | **PASS** after the fix |
| R9-6b | facing | **FAIL, fixed**: the left throw came with dir 1 (launcher +0x58 is a 0/1 flag; flip 1 facing left). After the fix dir -1 and the blade flew left | **PASS** after the fix |
| R9-6c | one hit per enemy | enemy HP -10 once per throw; blade 1 hit three different enemies once each (`hit` events with the blade's strike) | **PASS** |
| R9-6d | mastery | **FAIL in the example as written**: `hod.strike_touched` stayed false on every strike (all polled each frame) although they hit, so no burst and no mastery. Through the `hit` event's strike: `add_mastery` true, `mastery` event (2, 5, 1) each hit. The example now uses the `hit` event | **PASS** after the fix |

- Owed: R9-5 (two machines); why `hod.strike_touched` never turns true in the game (bh_strike.h / features.h
  behaviour_strike_attack). The game and the pad daemon were closed by PID, the lock released.


## Axe Armor host: its own axe attack (base_id_sites + the proxy's char_id thunk), 2026-12-04 04:30-04:39 KST (reserve 8b956e86, coordinator task)

Copy `recomps\wrexxial\game_fw` with kit `work\fw_kit` (HEAD tools + the fix's template.py and axearmor.json; both
removed afterwards), proxy built from e63b9e2 + the fix (md5 0ee18fca...: AXF1, AXF2, AXF4, AXF5; four runs, among them AXF3 and an AXF2
repeat, on a logging-only debug build of it, md5 a78e39d4...),
Ch1, no mnk, ViGEm pad. Test characters: batch 2's `charhost-axeown13` (own weapon row) and the plain
`charhost-axearmor13` (no weapon).

| # | check | evidence | result |
|---|---|---|---|
| AXF1 | the id word on seat 13 | proxy: "seat 13: the id word answers 16 at 6 exe sites (host axearmor), 13 elsewhere" | **PASS** |
| AXF2 | `charhost-axeown13` X on an Axe Armor penned 24 px ahead | motion 73 frames give 2 boxes (entity+2448; before 1); HP 5000 → 4991 → 4981 → 4972, "9" shown | **PASS** |
| AXF3 | the same on a zombie (penned after 2.5 s) | 10 HP on each swing that landed (two of four) | **PASS** |
| AXF4 | plain `charhost-axearmor13` | X never starts an attack (state stays 1): no equipped weapon (82450860); not a bug of the fix | note |
| AXF5 | Getsu host (`charhost-fuma13`, no sites) | wave hits 4-5 a swing, as before | **PASS** |

- Penned 40 px ahead and 25 px up, the Axe Armor host doesn't reach the enemy (a short axe). The game and the pad
  daemon were closed by PID, the lock released.

## hod.strike_touched on a penned enemy, 2026-12-04 04:39-04:50 KST (reserve-1204-6, coordinator task)

Copy of the dev game (`recomps\wrexxial\game_cf`, removed afterwards), stock Simon, Ch1, no mnk, ViGEm pad; test mod
`sw-r9` (the thrown sub-weapon example on Simon's Bible, polling `hod.strike_touched` on every strike it made); the
penned enemy at dx 110 (HP 5000).

| # | check | evidence | result |
|---|---|---|---|
| ST1 | why it stayed false (logging build) | the attack thunk ran for every strike with +0xAC = ffffffff (59 calls): the collider's +0x10 step 82482128 resets it each frame, so the resolve never ran; a resolve right after the submit (valid id 8bc00000) met nothing either (32 calls, struck 0) | cause found |
| ST2 | the fix (proxy md5 2a65ef9c..., HEAD + the enemy-HP hook mark) | 3 throws: enemy HP 5000 -> 4990 -> 4980 -> 4970; each time `strike_touched` true on the update after the hit, for that strike only, and the blade burst on the enemy | **PASS** |

- The game and the pad daemon were closed by PID, the lock released.

## Host-check fix (release review MAJOR #1), single-player regression, 2026-12-04 05:21-05:24 KST (reserve-1204-3)

Commit 97f9d50 (the online role copies the game's check: 8243F6D0, then 82441B00 and 82441F48(me)), proxy built from
HEAD + the fix (md5 51a8de77...), copy `recomps\wrexxial\game_r24`, `play_chapter.py --number 1 --no-mnk`, a one-file
Lua mod `hostcheck` logging `hod.is_host()` at load and every 600 frames, through the lock.
- Boot and chapter 1 (fast start 11.8 s): PASS. 20 samples over 60 s, all responding; first stage_start, spawn,
  frame, tick and remove lines.
- `hod.is_host()` offline: **true** at load and at frames 1, 600, ..., 3000. No `online role` line (offline stays
  offline, so no records are sent or followed).
- Not covered: two players (owed 285: the guest must now log `online role guest` and `is_host` false).
- State: the game was closed by PID, and the lock is "none".

## Enemy patrol paths: 1024-path tables (release review MAJOR 2), 2026-12-04 05:25-05:30 KST (patrol paths session)

Uncommitted caps fix on 69354b2, `tools/bin/hodproxy/dxgi.dll` (05:23 build), copy `recomps\wrexxial\game`, no mnk,
ViGEm pad, through the lock. Kit: `docs/start_here/level_editor_scripts/patrol_check/mkcap.py` (70 Skeletons, each on
its own 24 px back-and-forth path, no Hard layer), `PATROL_LEVEL=cap [PATROL_DIFF=hard] patrol_run.py <port>`.
- **Normal: PASS.** hodproxy.log: `kinds: enemy_paths on (70 placements on 70 paths)` (one shared row each; the old
  code wrote 140 and stopped at 64 paths). All 70 Skeletons went back and forth (x span 17 px each) in state 0 for 20 s.
- **Hard: PASS** on the rerun: the same 70 rows, all 70 Skeletons moved (span 16.7 px). The first Hard run had an
  empty Hard layer, which the build makes a Hard with no enemies (nothing spawned): not a paths matter.
- The game, the editor server and the pad were closed by PID after each run.

## One-way stair support only in stages with a table: release review MAJOR 3 game check (2026-12-04 05:35-05:50 KST)

Asked by the coordinator for fix 18a74f2: the opted-in stairs still work, and a 0.7.0-style level next to it plays as
stock. The proxy was built from a clean HEAD export plus the fixed collshapes.h (md5 33360f9b) and placed by Play's
`play_chapter --proxy` (`OW_PROXY`; play_chapter.log: "NOT tools/bin's"). Boot was clean: behaviour self-check
passed, collshapes self-check equal (1,596,036), `hodkinds 4`, features self-check passed. Copy `recomps\wrexxial\game`,
no mnk, ViGEm pad. Kit: `mktop.py` (`OW_PLAIN=1` gives the 0.7.0-style level), `m3chapter.py`, `server_nomnk.py` with
`OW_PROXY` / `OW_ALSO_ON=collision-shapes` (the mod on for Play's run only, as a player with a Stairs chapter has it).
Both launches had the opted-in mktop level installed as its own chapter (chapter 12, package 21, needs
collision-shapes).

| launch | level played | proxy log | player (OW_STEPS=top, right then left, twice) | result |
|---|---|---|---|---|
| A | 0.7.0-style: the same flights as open stock one-way slopes, no Extended collision, needs nothing | ports on, `1 stage tables` (the installed chapter's); no table line for the played stage31_99; **0** stair-support trace lines | walked under the first open flight and stopped at the plateau wall (x 380): no stair support | **PASS** (stock) |
| B | the opted-in mktop level (Stairs on) | `2 stage tables`; `stage stage31_99: 8 shapes`; 4,189 stair-support trace lines | crossed the whole level both ways; every flight (player-only, stock-code, filled; ground and peak) climbed to its top, y 672 | **PASS** |

- Before the fix, launch A's stage would have had stair support too: the ports were on, and the old gate was only
  `ext`.
- Cleanup: the test chapter was removed (Mod Loader forget + uninstall, its `.hodchapter` and the saved project
  deleted). Server PIDs 41356 / 18192 stopped; no harmonyrecomp; Play put tools\bin's dxgi.dll back; lock "none".
  Data: `%TEMP%\oneway_check\m3A`, `m3B`.

## Old familiar cards: save remap at Start (a55d286, Dana's report), 2026-12-04 13:03-13:30 KST (session 8b956e86, coordinator task)

Copy `recomps\wrexxial\game_fam` with kit `work\fam_kit` (HEAD tools; both removed afterwards), the HEAD proxy
`tools\bin\hodproxy\dxgi.dll` (md5 4641eac3...), no mnk, ViGEm pad. Mods: `familiars` (from `tools/dana_mods`, files
taken from the SotN USA CHD) and `collision-shapes` (a test chapter in the copy needs it). The COPY's save was patched as
an old CVHDmods player's: Bat x2 at soul 111 (0x6E2) in Alucard's word 13, Ghost x1 at 112, Sword x3 at 115; souls
119-123 empty; the record (numbers.json) listing only the CotM pins 116-118.

| # | check | evidence | result |
|---|---|---|---|
| FC1 | Mod Loader Start 1 (the save step) | notes "Bat Card from before the Mod Loader moved to its number now (soul 111 -> 119: 2 copies, equipped)", Ghost 112 -> 120, Sword 115 -> 123; bytes 119:23 120:13 123:33, 111-115 all 00, Alucard word 13 0x6E2 -> 0x6EA; backup `...-remap.dat`; record lists the cards at 119-123 | **PASS** |
| FC2 | launch as Alucard (its Start = Start 2) | no card notes, save md5 unchanged (1615fcda...); proxy: `familiars: Bat on for player 0 (local), 2 card(s)` | **PASS** |
| FC3 | lobby (Exit Game, Single Player, Alucard, Main Menu, Offensive Gear) | the Enchanted row shows **Bat Card** (not "Unused slot"); Enchantment Soul list: Bat Card x1 (+1 equipped), Ghost Card x1, Sword Card x3 | **PASS** |
| FC4 | Start 3 after the game closed | no card notes, save md5 unchanged, record unchanged | **PASS** |

- The in-stage pause menu's "Exit Game" confirm box ignores the pad and a posted Enter; a click posted to the window at
  "Yes" works (the cursor isn't moved). The game and the pad daemon were closed by PID, the lock released.

## Seat 12 pooled (the compiled Nathan's pin dropped, d882f40), 2026-12-04 22:15-22:23 KST (Drop Nathan seat-12 pin session)

HEAD 2415f94 kit (`git archive HEAD tools`), copy `recomps\wrexxial\game_pin12`, `tools/bin/hodproxy/dxgi.dll` (md5
4641eac3), `--no-mnk`, ViGEm pad, through the lock (user's OK relayed by the coordinator). Kit script: the session's
`pin12.py` (make / mods / save / start / check / remove).
- **Four host characters at once: PASS.** Added and turned on in the kit's Mod Loader: Nathan (`tools/dana_mods/nathan.hodmod`,
  files from the CotM ROM taken through the resources API) and three test characters from `make_test_character.py`
  (soma, shanoa, charlotte; all prefer 13). The scan gave Charlotte 12, Soma 13, Shanoa 14, Nathan 15 (by UUID; the
  others "preferred seat 13 is held by Soma"); all four hosts built (99 s), all compatible.
- **Save with the compiled Nathan on 12: PASS.** The copy's savedata.dat got marker rows on seat 12 and a record
  `{6e55c659 (compiled Nathan): 12}` (a 0.7.1 start's). The Loader's Start said "seat 12 now holds Charlotte Host Test
  13 (new); Nathan Graves's progress is kept in its mod's save folder": his rows are byte-for-byte in
  `user\hodmods\bdfa65ec...-SAVES\B13EBABEBABEBABE\character_rows.bin` under his uuid, seat 12 starts empty, and the
  record names the four.
- **Each selectable and playable: PASS.** play_chapter chapter 1 with `--character 11/12/13/14` (ids 12-15): each
  started in 11.5-12 s, the timer ran, the pad moved the player right, jumped and attacked (captures before/after; the
  Charlotte-art, Soma, Shanoa and Nathan bodies, Nathan's portrait on 15). No crash or exception line in hodproxy.log.
- Test-kit note (minor, not the change): the Maria test character (`make_test_character --template maria`, weapon
  index 150) can't be on with the host Nathan, who also uses 150 now; the test used Shanoa (151) instead.
- State: each game closed by PID, the pad daemon quit, copy and kit removed, lock "none".

## 2026-12-04 22:29 KST - online-draws fix 726c9cc: offline regression (reserve-1204-3, user "Yes, launch" via coordinator 13)
- Setup: copy `recomps/wrexxial/game_r24` with the proxy built from HEAD 726c9cc (dxgi.dll md5 78a74a13; play_chapter
  `--number 1 --no-mnk --keep-proxy`, lock taken), a scratch Lua mod `drawcheck` drawing from `after_update` three
  base-game bell frames (`data/gimmick/bell/p_bell00.opd`, scale 0.4) above the player and a tinted copy of the
  player's body with `hod.body_sprite(p)` 60 px to the right; ~75 s in chapter 1, two 3-frame captures.
- Result: **PASS.** Log: `index 0`, `body_sprite 1000` (owner slot 0 + 1000), every `hod.draw` call ok (pcall true);
  captures show the three small bells above the player and the blue-tinted body copy beside it. No error line.
- Kit note: without `--keep-proxy`, play_chapter puts tools/bin's dxgi.dll back next to the game (it said "md5 ...
  (tools/bin's)"); the first two runs tested the old proxy that way and are not counted.
- **Owed (needs a second PC and player):** the online two-player part: both PCs show the orbs and the other player's
  copy; the log has `index 32`/`33` and a budget line `owner=player 8` (not `owner=global`); `hod.body_sprite` gives
  1008 for the local player. Also owed there: whether `frame` with `filter = {character = ...}` (host character) runs
  (log line in the handler). Draws from the global `frame` event stay refused by design (not part of this fix).
- State: game closed by own PID, game_r24's previous proxy (51a8de77) put back, lock "none".

## 2026-12-04 22:40 KST - item_slots sub-weapon character mask (+0x22), 9f30696 (reserve-1204-6, user OK via coordinator 13)
- Setup: copy `recomps/wrexxial/game_cf` and a kit from HEAD (tools with 9f30696), standard proxy (md5 4641eac3),
  `--no-mnk`, lock taken 22:30. Scratch mod `swmask-test`: two Dagger copies (row 0 of `data/player/subweaponset.dat`)
  as item_slots, `set` +34 u32 = 0x200 (Simon only, item 0x623) and 0x4 (Jonathan only, 0x624); one copy of each put
  in the save's inventory bytes by memory; its Lua equips each into slot 8 with `hod.equip` (the game's own check) and
  logs `equip.8`. No pad input needed.
- Result: **PASS.** Simon (character 10): Simon's dagger equipped (e8 1571); Jonathan's refused ("the game refused
  it", e8 stays 1571). Jonathan (character 3): Simon's refused (e8 stays 1551, his own sub-weapon); Jonathan's equipped
  (e8 1572). So the game's can-use check reads the mask at row +0x22, as the loader now sets it.
- Not covered in game: the `characters` key itself (it names mod seats 12-15 only); its OR into +0x22 is in the
  offline tests (test_itemslots).
- Fixture notes (test mod, not the loader): a mod with `behaviour` needs `builds`; the item number is
  `hod.data("items").<name>.id`; the per-player event is `after_update`.
- State: game closed by own PID, copy and kit removed, lock "none" at 22:40.

## 2026-12-04 22:41-22:52 KST - Julius host: own whip art on the hold and the Magnes swing, 38d7478 (Julius whip-art session, user OK via coordinator 13)
- Setup: copy `recomps/wrexxial/game_wa` and a kit from HEAD (tools with 38d7478), standard proxy (md5 4641eac3),
  `--no-mnk`, ViGEm pad, lock taken 22:41. Test mod `charhost-juliusart13` (scratch, not kept): a seat-13 Julius host
  whose weapon row names sprite 0xE0 and whose package carries `p_wpe0.opd` (Julius's art, every colour bright green),
  its 3 pages and `c_wpe0.col`. Stage00_00, X held for the whip hold (state 23 -> 39).
- Build: the Mod Loader built the host in 31 s; its guest image names `data/opd/weapon/wp/p_wpe0.opd` (no `p_wpa9`).
- Result: **PASS (whip hold).** The host (character 12) loaded `DLC14:\data\opd\weapon\wp\p_wpe0` (the package's
  device, game log), and the hanging chain of the whip hold is green in every frame. Stock Julius (character 3, same
  launch setup, mod on) loaded `D:\data\opd\weapon\wp\p_wpa9` and shows his blue-grey chain. Picture:
  `julius_whip_art_hold_2026-12-04.png` in the coordinator's notes folder.
- Not reached: **the Magnes swing (40/41).** Chapter 1's hooks at (1408,1712)/(1616,1712) are 192 px above the floor
  (y 1904); a full jump rises about 70 px; X pressed while falling after a teleport starts no whip; the swing needs the
  diagonal whip (stick direction, entry 261) and the pad daemon has no left stick; the enemies there knock the player
  out of the air (states 26-28). The swing's component gets its art from the same once-per-player load (82464FE8,
  component+52) as the hold's, so it should match; owed: a test level with a hook within jump reach.
- State: game closed by own PID each run, pad daemon quit, copy and kit removed, lock "none" at 22:52.

## 2026-12-04 22:54-22:59 KST - Julius host own whip art: the Magnes swing (owed from 22:41), 38d7478 (Julius whip-art session, user OK via coordinator 13)
- Setup as at 22:41 (copy `game_wa`, kit from HEAD, standard proxy 4641eac3, `--no-mnk`, ViGEm pad with the left stick
  added, test mod `charhost-juliusart13`). No new level was needed: Chapter 1's hooks at (1408,1712)/(1616,1712) are in
  reach once the right input is known. Enemies cleared by the driver (HP 0); some still hurt from below.
- How the swing starts (read from dllJulius rva 0x11748 and the exe's `82450860`, then seen in memory): ctrl+0x148 is
  the bit number of the button that started the whip, and the swing needs 8 (pressed 0x100 = **RB**); X is 5 (0x20).
  Jump, then hold **up on the left stick + RB** near the hook: 11 -> 40 (snaps to the hook) -> 41. X whips find the
  hook (ctrl+0x214 set for a frame) but never swing.
- Result: **PASS (Magnes swing).** Host (character 12): 40 -> 41 on both hooks (x 1408 and 1616); the chain from the
  hook to the player is green in every frame. Stock Julius (character 3, same input): 40 -> 41, grey chain. (Both
  bodies look light green while swinging: the game's swing effect, the same on stock Julius.) Picture:
  `julius_whip_art_magnes_2026-12-04.png` in the coordinator's notes folder.
- State: game closed by own PID each run, pad daemon quit, copy and kit removed, lock "none" at 22:59.

## 2026-12-04 23:20 KST - item_slots "characters" key on a sub-weapon, host character (reserve-1204-6, user "Yes, run them" via coordinator 13)
- Setup: copy `recomps/wrexxial/game_cf` and a kit from HEAD, standard proxy (md5 4641eac3), `--no-mnk`, lock
  taken 23:18. Mods on: `charhost-test13` (make_test_character, Simon host, made by the kit) and a scratch mod
  `swchar-test`: one Dagger copy (row 0 of `data/player/subweaponset.dat`) with `set` +34 u32 = 0 and
  `"characters": [{"character": <Host Test 13's uuid>, "tested": 13, "name": "Host Test 13"}]` (item 0x623 = 1571).
  One copy was put in the save's inventory by memory; the mod's Lua calls `hod.equip(p, 8, item)`, so the game's own
  check decides, and logs `equip.8`. No pad input needed.
- Start: "Host Test 13 plays as id 13 this start".
- Result: **PASS.** Host Test 13 (character 13): equipped (e8 1571). Stock Simon (character 10, the host's
  template): refused ("the game refused it", e8 stays 1556). So the loader put seat 13's bit (0x1000) into row +0x22
  from the `characters` key, and only that bit.
- State: game closed by own PID, copy and kit removed, lock "none" at 23:20.

## Owed 302: a game mod's scripted enemy on a patrol path (hod.enemy_path, Lua and WASM), 2026-12-05 00:09-00:11 KST (patrol paths session, the user's OK in chat)

Test mod `zz-path-enemy` (DEV ONLY, `patrol_check/make_path302_mod.py` -> `work/test_mods/zz_path_enemy.hodmod`): two
Bat clones (module-clone of DLL_FCbat, art "template"), `lpath` (DLL_ZzPtL, think instead, `path302/lpath.lua`:
`hod.enemy_path(e)` -> `hod.enemy_move`) and `wpath` (DLL_ZzPtW, think instead, `path302/wpath.c` as WASM:
`enemy_path(e, 0, flying 1, dst)` -> `enemy_move`). Added to the checkout's Mod Loader and turned on (its clones built
on this PC), level `mkpath302.py` played through the editor's Play (`PATROL_LEVEL=p302 patrol_run.py`), dev game,
no mnk, ViGEm pad, tools/bin proxy (md5 4641eac3...). Three placements: A `@lpath` on path 1 (pingpong 560 <-> 760 at
y 640, 60 px/s, pause 1.0 s), B `@lpath` with no path, C `@wpath` on path 2 (loop round the box 1300-1460 x 600-680,
60 px/s, pause 0.5 s). The player stood far left.

| # | check | evidence (hodproxy.log `path302` lines, 5 ms memory samples) | result |
|---|---|---|---|
| 302-1 | mod and rows load | `zz-path-enemy: 2 enemies and shots declared`, `behaviour: zz-path-enemy loaded (Lua yes, 1 WebAssembly)`, `kinds: enemy_paths on (2 placements on 2 paths)` (rows `*`) | **PASS** |
| 302-2 | Lua walks and pauses | A: `walk vx=-60` from 600 to 564, `wait` 1.015 s (61 calls), `walk vx=60` to 756.3, `wait` 1.016 s, back; 5 full legs in 25 s, y 640 throughout | **PASS** |
| 302-3 | no path: nil | B: `state=nil` every 2 s, x 1000.0 the whole run | **PASS** |
| 302-4 | WASM, flying | C: corners 1456 x 600 -> 1460 x 676 (vy 59.9) -> 1303 x 680 -> 1300 x 604 (vy -59.9), `k=0` pauses 0.51 s at each, two full loops | **PASS** |

- No `wasm trap`, no `turned off`, no crash. Each leg stops within about 4 px of its point (the step's arrival
  distance); the next leg's heading then carries a small vy (±1.5 px/s), as designed.
- State: the game was closed by PID, the Mod Loader (10144) and the editor server (47512) were stopped by PID, the
  test mod was removed (hodmods.json back as before), and the lock is "none". Data: `%TEMP%\patrol_check\run_p302`
  (rows.jsonl, hodproxy.log, frames). 303 is still owed.

## 2026-12-05 00:22 KST - Gamepad on message boxes (pad-message-box, 7c38d7c): game check (reserve-1204-3, user OK via coordinator 13)
- Setup: copy `recomps/wrexxial/game_r24`, the proxy built from 7c38d7c's code (play_chapter `--number 1 --no-mnk
  --proxy`, start env `HOD_FEATURES=pad-message-box`), one ViGEm X360 pad, lock taken.
- Log: `pad-message-box: on (A picks the first button, B the last)`; the hub logged nothing false (no `features: off`).
- Start -> pause menu -> Down x5 -> Exit Game -> A: the runtime's box "Any unsaved data will be lost. Are you sure?"
  (Yes / No) opened, and the A that picked Exit Game did **not** answer it. B: the box closed, `answered button 1 of 2`,
  the pause menu stayed open with Exit Game highlighted (the B didn't also back out of the menu). A on Exit Game again,
  then A on the box: `answered button 0 of 2`, the game went to the title screen. **PASS** (captures s3-s6).
- Not covered: Wrexxial's setup build (same byte patterns: test_padbox passes on its rexruntime.dll, 57314107); a pad
  that only SDL sees (XInput only, by design).
- State: game closed by own PID, pad unplugged, game_r24's proxy (51a8de77) put back, lock "none".

## Music zones on the body box (music-zones version 3, proxy box_* fields), 2026-12-05 00:22-00:30 KST (reserve session for coordinator 13)

Kit from HEAD at 00:22 (`git archive HEAD tools` + this change's script, .hodmod, shipped.json version 3 and the editor's
index.html), copy `recomps\wrexxial\game_mzbody`, proxy built from the working tree with the box fields (md5
c31a9448), the kit's editor server Play with the no-mnk launch, ViGEm pad, through the lock (user's test OK for the
day relayed by the coordinator). Level: test_level_bosses emptied to one floor (feet y 735), Soma (Play's default;
body box x -4..4, y -40..-1), zones HIGH x 400-560 y 640-656 (BGM_1_B1) and CHEST x 800-960 y 688-704
(BGM_DLC01_05); manager [0x8291D9D0] +4 / +76 and the player's box (+0x8D4 / +0x8D8 + 2432..2444) read every ~5 ms.
Scripts: the session's `mzkit.py` (make / level / server / remove) and `mzrun.py`.
- **Standing under a zone above the head: PASS (no switch).** Box top 696 under HIGH (bottom edge 656): track stays 0
  (BGM_1_1), state 2.
- **A zone reached only by a jump: PASS.** Jump under HIGH: the box top crossed 656 at t 19.737 and the switch began
  at 19.750 (state 3, then track 3 BGM_1_B1); the feet never rose above y 660.9, so the old feet-only test could not
  have entered it. Again after walking back under it from CHEST: 39 -> 3 within 23 ms of the box top entering.
- **A zone at chest height: PASS.** Walking right into CHEST switched 3 -> 39 (BGM_DLC01_05) on the first frame the
  box's right edge (802) passed x 800; the feet stayed at 735, below the zone.
- **Walking out keeps the music: PASS.** Back under HIGH without jumping: track 39 kept.
- hodproxy.log: `music-zones loaded`, three "music switched to" lines, no error, crash or exception line.
- State: the game closed by PID, the editor server stopped by PID, pad released, copy and kit removed, lock "none".

## Glasya Labolas path fixes + owed 303 (2026-12-05 00:14-00:33, dev copy recomps\wrexxial\game)

Patrol paths session, through the lock, no-mnk launch from the editor's Play (server_nomnk.py), ViGEm pad, user's test OK
for the day relayed by the coordinator. Proxy: built from HEAD's tools/hodproxy plus the new enemypaths.h only (others'
uncommitted proxy edits left out), md5 78138101143168ceec5bda45a594f88b. Level: test_level_bosses emptied to one floor
(feet y 735), Soma. Kit: patrol_check/mkgrasha.py, mk303.py, patrol_run.py (steps "grasha", "h303"); memory rows every
~5 ms (x, velocity, facing, state +0xF3A4, the first sprite's animation).

**Glasya Labolas on a path (650 <-> 1000, pause 0.5 s, Resume on): PASS.**
- Hops, no slide: it moved only through its own lunge (state 4: animation 13 wind-up, then the hop 14), about 73-75 px
  a hop, never in its standing pose. Points reached in order 800 -> 725 -> 651 -> 725 -> 800 -> 874 -> 948 -> 1024 and
  back; about 1.35 s still at the ends (the pause) and 0.65 s between hops.
- Fight unchanged: woke when the player was about 160 px away, turned (state 3) and fired its beam (state 6).
- Back to its path: after the player left (x 197 from about 43 s) it made one more lunge and beam, then from about
  46.6 s hopped the path again, 650 <-> 1022, until the end. hodproxy.log: "a grasha hops along its path (its own
  hop)", "a grasha left its idle state (1)", "a grasha lost the player for 3 s: back to its path"; no error line.

**Owed 303, an Enemy Maker copy's AI hands back (`extend` AI: calm -> chase within 220 px, chase -> back over 500 px,
back says `move path`): PASS on position, animation finding.** The copy was penned (walls at x 1136 and 1504) so the
player could get 500 px away; a stock Skeleton on path 2 was the control.
- It walked its path 1200 <-> 1450 at 60 px/s with its walk (animation 0) and 0.5 s pauses (animation 2), chased the
  player to the pen wall (state 2) and attacked (state 3).
- After the player left (x 257), it went back onto the path at 27 s and walked it on, 1206 <-> 1446 at 60 px/s, to the
  end (56 s). hodproxy.log: "an Enemy Maker copy's AI moved it", "an enemy's own AI or script walks its path (to point
  1 of 2)".
- **Finding:** during the hand-back walk its sprite stayed on animation 2 (the standing picture the pauses use), not the
  walk 0 it used before the chase, so it slides along the path. Not seen on screen (it was off the view), read from
  memory. The control Skeleton walked with animation 0 throughout.
- State: the game closed by PID, the editor server stopped by PID, lock "none".

## 2026-12-05 00:34-01:05 KST - Castlevania NES games as ROM-art sources (632c25f): game check (reserve-1204-6, user OK via coordinator 13)
- Setup: copy `recomps/wrexxial/game_nes`, kit from HEAD with 632c25f, the install's proxy, one ViGEm X360 pad, lock taken.
  Test mod `zz-nes-icon-test` (scratchpad, not kept): `rom-icon` overlays drawn from the user's three USA `.nes` dumps
  into the item sheet: CV1 dagger, holy water, axe (cells 48-50), CV2 heart and thrown dagger (51, 80), CV3 cross, axe,
  dagger (82-84); sub-weapon rows 0-7 pointed at those cells.
- Mod Loader (kit, in-process): all three dumps accepted as compatible, the recipe built the sheet (sha e8d48021b821...),
  the proxy redirected 2 files.
- In game: Jonathan, sub-weapons given by inventory write; the stage pause menu has no equipment page, so Start ->
  Exit Game -> Yes (the runtime's in-window box: a posted click, no cursor move) -> title -> Single Player -> Change
  Characters (Jonathan) -> Main Menu -> Offensive Gear -> B slot list. The five owned rows show the NES icons:
  CV1 dagger, CV1 holy water bottle, CV1 axe, CV2 heart, CV3 cross; they match the offline preview.
  **PASS** (art from all three games shows in game). Not seen: the icons on rows 4, 6 and 7 (CV2 thrown dagger, CV3 axe
  and dagger); the list shows only Jonathan's five sub-weapons. They come from the same recipe and sheet.
- Evidence: side-session notes `local_de363c0a-.../nes_check/` (subs.png, list.png, preview.png).
- State: game closed by own PID, pad unplugged, copy and kit removed, lock "none".

## Slide check: path enemies' moving pictures + time-based pauses (2026-12-05 02:20-02:27, dev copy recomps\wrexxial\game)

Patrol paths session, through the lock (slot from coordinator 14; the user's test OK for the day, overnight). No-mnk
launches from the editor's Play (server_nomnk.py), ViGEm pad, built-in mod "Gamepad on message boxes" on (hodproxy.log
`pad-message-box: on`; set back to off after). Proxy from HEAD + this change (enemypaths.h, hodproxy.cpp, hodai_exe.h),
md5 7115cec9bfa310474d606de8bb4d3776. Kit: patrol_check/mkview.py (fly / walk: every class a path moves in view at once,
the player at x 60), mk303.py, mkpath302.py, patrol_run.py (`PATROL_CROP=0,0,1280,720`: full-size frames every ~60 ms;
steps vfly, vwalk, h303b), patrol_run_mem.py (rows now carry DLC part 0's animation and its +16 / +84).

- **Boot check: PASS.** `features: on (... enemy-paths: 2 hooks ...; self-check passed)`, behaviour self-check, no error
  line; four more launches without a problem.
- **Flyers: PASS (none slides).** R. Vampire Bat and R. Raven fly with part animation 1 (the hook's), hang / perch 0 at
  the points; R. Phantom Bat, Gaibon and Peepilliary keep their own idle loops; all five change shape frame to frame
  (part speed +16 1.0 on all). Harpy flaps (slow cycle), Ghost drifts, Ectoplasm pulses, Witch's broom flame moves.
  Peeping Eye: its own nearly still eyeball, as when it wanders by itself. Imp: faded out, as in its own idle.
- **Walkers, bosses, copies: PASS.** Skeleton and its data-only copy, Axe Knight and its gravity copy, Yorick and the
  Minotaur walk (walk animation 0 while moving, legs moving in the frames), stand at the points; the Succubus ("No
  disguise") floats along with her one animation, wings beating. The `replace`-AI Skeleton copy (`move path`) walks
  with animation 0 (it slid in its stand, 2, in the 2026-12-04 copies run).
- **Owed 303 re-run (`extend` copy hands back with `move path`): PASS.** After the player left it walked 1200 <-> 1450
  with animation 0 and stood (2) only at the ends; the frames at x 900 show it walking. Pauses 0.48-0.53 s for 0.5 s
  before and after the hand-back (**time-based pauses at normal speed: PASS**).
- **Scripted enemies (owed-302 test mod zz-path-enemy, Bat template):** with the 302 scripts all three stayed on part
  animation 0 (the hang) while they moved: **slid**. With one `hod.enemy_sprite` / `enemy_sprite` call when the path
  state changes (path302/lpath.lua, wpath.c) they fly with animation 1 and flap: **PASS**.
- State: games closed by PID, editor and loader servers stopped by PID, test mod removed, pad-message-box back off,
  lock "none" at 02:27.

## 2026-12-05 02:28-02:33 KST - Soundtrack packs from ROMs: a Dawn of Sorrow track as stage music (Music: soundtrack packs from ROMs, user OK via coordinator 14)

- Setup: copy recomps\wrexxial\game_st + kit work/st_kit (the change's tools, HEAD proxy md5 7115cec9), --no-mnk, one
  ViGEm pad, pad-message-box on (hodproxy.log: `pad-message-box: on`), lock taken.
- The example pack `examples/soundtracks/Dawn of Sorrow (DS) - soundtrack.hodmusic` (recipe only, 1 KB) added to the
  kit's Mod Loader, made from `Castlevania - Dawn of Sorrow (USA).zip` (music_render: 4 tracks in 9.0 s, 22 kHz mono
  PCM: ARR1 60.5 s, ST01 83.5 s, ST02 110.0 s, BOSS1 65.7 s), installed as HoDMusic_63.
- A flat test level with Stage music BGM_EX_DOS_ST01, exported as Play's copy (stage31_99); the build listed the
  pack under `music_packs`. Started as Soma.
- In game: the music manager in state 2 with +76 = 45; the track table (M+12) entry 45 is `BGM_EX_DOS_ST01`, bank
  `DLC14:\data\sound\BGM_EX_DOS_ST01` (44-47 are the pack's four tracks after BGM_DLC01_09). Audio meter: 20 s
  peaks 0.016-0.089; then 95 s from about 25 s in, past the loop point (83.5 s -> 6.98 s), 360 samples, none under
  0.005 (median 0.041), still track 45. **PASS** (a ROM track made from the player's copy plays and keeps playing
  across its loop as stage music). Not judged by ear: how seamless the loop sounds.
- Window (coordinator 14 asked, 2026-12-05): both launches were my copy game_st (PIDs 51380, 25216; the track read
  with dump_guest targeted at game_st's exe, the meter on that PID): launches 02:28:52 and 02:31:05, last meter
  02:33:20, game closed before the release at 02:33. The lock lines were logged late (not in the queue).
- State: game closed by own PID, pad unplugged, copy and kit removed, lock "none".

# Game test results 2026-12-05 02:33-02:45 KST Touhou Luna Nights and Gestalt art (pc-game sources, ROM_ART_RECIPES 16; reserve session for coordinator 13/14)

Copy recomps\wrexxial\game_pcg (assets and HoD Editor Files junctioned; the copy's save owns souls 0-7) + kit work\pcg_kit (the change's tools, base 588e89d), proxy built from HEAD 78bced3 tools (`hodproxy.log`: `pad-message-box: on`, `redirects: on (2 files: 2 replaced ...)`), started through the kit's Mod Loader (`launch_game`, no mnk), one ViGEm pad. Test mod `zz-pc-icon-test` (local only, not kept): a carried `subweaponset.dat` pointing sub-weapon rows 0-1 at sub-sheet cells 90-91, plus the two chained rom-icon overlays of `examples/script_features/pc_icons`. The Mod Loader read both games from the player's Steam installs (`touhou_luna_nights.exe`, `Gestalt.exe`; nothing in them written): both sources "ready", the mod "compatible".

| Check | Result | Notes |
|---|---|---|
| Touhou Luna Nights icon (rom-icon LUNANIGHTS-STEAM, `item_time_up`, cell 90) | **PASS** | Jonathan > Main Menu > Offensive Gear > B list: the Knife shows Sakuya's pocket watch |
| Gestalt icon (rom-icon GESTALT-STEAM, `iconset_16x16_gear_weapons` rect 0,0,16,16, cell 91) | **PASS** | the Axe shows Gestalt's sword |
| Pixels | **PASS** | each in-game icon has the pixels of the cell in the sheet the loader built (scratchpad pcg_compare.png, 4x) |
| Two chained overlays on one sheet | **PASS** | both cells in one served `icon00_sub.dds` |

State: game closed by its PID 17020, pad daemon quit, lock released, copy and kit removed, title restored.

# Game test results 2026-12-05 03:05-03:30 KST Castlevania rom-sound for every source (fdb729a; reserve session for coordinator 14)

Copy recomps\wrexxial\game_rs (assets and HoD Editor Files junctioned) + kit work\rs_kit (git archive HEAD tools),
launched with play_chapter --no-mnk --keep-proxy --start-env (Chapter 1, fast start), one ViGEm pad; `hodproxy.log`:
`pad-message-box: on`, both test mods loaded. Two local test mods (never shipped), banks made in the kit's Mod Loader
from the user's own dumps (read only): NES CV1/CV2/CV3 (USA) sounds 0x0B/0x15/0x16 (`nes-sound`, 2 s) and the Double
Pack USA/Europe, HoD song 120 and AoS song 1 of each cart (`m4a-song`, 2 s); rate 22050, category 9, peak 29000. A
behaviour script plays each source alone: 3 plays 2 s apart (6 s), then 6 s quiet, all 7 sources, twice. Per-process
audio peak meter every 100 ms, aligned to the `rs-check` log lines by wall time.

| Source (bank) | hod.sound | 6 s with the cue: mean / max / share > 0.2 (two rounds) | 6 s after (quiet) | Result |
|---|---|---|---|---|
| NES-CV1-USA (VX_NCV1) | true x6 | 0.366 / 0.584 / 81 %; 0.375 / 0.592 / 80 % | 0.127-0.176, max 0.269 | **PASS** |
| NES-CV2-USA (VX_NCV2) | true x6 | 0.327 / 0.584 / 55 %; 0.325 / 0.574 / 55 % | 0.143-0.170, max 0.284 | **PASS** |
| NES-CV3-USA (VX_NCV3) | true x6 | 0.313 / 0.564 / 62 %; 0.299 / 0.538 / 59 % | 0.154-0.167, max 0.260 | **PASS** |
| BXKE-ACH (VX_DPEH) | true x6 | 0.328 / 0.634 / 46 %; 0.308 / 0.611 / 44 % | 0.158-0.163, max 0.247 | **PASS** |
| BXKE-A2C (VX_DPEA) | true x6 | 0.352 / 0.515 / 95 %; 0.347 / 0.518 / 98 % | 0.156-0.167, max 0.264 | **PASS** |
| BXKP-ACH (VX_DPPH) | true x6 | 0.315 / 0.591 / 44 %; 0.330 / 0.689 / 44 % | 0.147-0.173, max 0.271 | **PASS** |
| BXKP-A2C (VX_DPPA) | true x6 | 0.374 / 0.485 / 98 %; 0.373 / 0.583 / 96 % | 0.153-0.167, max 0.274 | **PASS** |

- **Found on the way (engine fact):** a behaviour script's `hod.sound_bank` opens only `D:\data\sound\<name>` (the
  game's files and `file:` overlays). The first two runs put the banks in the mod's package (`to:
  "package:data/sound/"`): the runtime log shows `NtCreateFile FAILED: path='D:\data\sound\VX_NCV1.xsb'` for every
  bank, `hod.sound` still answered true for all 21 plays, and the meter showed no difference (cue windows 0.116-0.151
  mean vs quiet 0.132-0.169). With the same recipes as `file:data/sound/` overlays (new files, made from the
  player's copy) every bank opened and every cue was heard (table above).
- Window (coordinator 14's overnight OK): launches 03:07 (Mod Loader launch, closed: no stage yet), 03:10 (closed:
  started with --mnk_mode=true because my launch command asked for menu keys; closed by PID 36740 at once), 03:11,
  03:14 (package banks, the no-sound runs), 03:23 (overlays, the PASS run), all on game_rs by own PIDs; lock 03:05-03:30.
- State: game closed by its PID 58648, pad daemon quit, copy and kit removed, nothing written into the game's assets,
  lock released, title restored.

## Sweep of the untested since 0.7.3: icons from the Steam installs and collections, Group Switch Example (2026-12-05 03:25-03:49 KST, coordinator 14's overnight OK)

Copy `recomps\wrexxial\game_swp` + kit `work\swp_kit` (git archive HEAD tools), the copy's own dxgi.dll, started through the kit's Mod Loader (`launch_game`, no mnk), one ViGEm pad, `pad-message-box` on (`pad-message-box: on` in hodproxy.log; the copy had it off until turned on). Test mod `zz-sweep-icons` (not kept): a carried `subweaponset.dat` pointing sub-weapon rows 0-3 at sub-sheet cells 90-93 and chained `rom-icon` overlays; hashes filled by `hodtools build-hashes` (without them the mod showed "potential"). Files taken in the kit from the Steam installs (read only): `CaveStory+.exe`, `LaMulanaWin.exe`, `rks.exe`, `rksf.exe`, and the Advance and Anniversary Collections' `game.exe`. A mod may name 4 sources at most, so the six games went into two mods. Proxy: `redirects: on (2 files: 2 replaced ...)`. Equipment is under Single Player > Main Menu; icons in Jonathan's Offensive Gear and Soma's Item Compendium (RB for the sub-weapon tab).

| Check | Result | Notes |
|---|---|---|
| Cave Story+ (`png-game`, cell 90), Knife | **PASS** | Polar Star |
| La-Mulana (`png-game`, cell 91), Axe | **PASS** | its axe |
| Rosenkreuzstilette (`dxlib-game`, cell 92), Holy Water | **PASS** | Spiritia's head |
| Rosenkreuzstilette Freudenstachel (cell 93), Cross | **PASS** | the Schnee Kristall |
| Castlevania Advance Collection (`gba-rom`, AAME copy), Knife | **PASS** | Nathan's card, as from the cartridge |
| Castlevania Anniversary Collection (`nes-rom`, NES-CV3-USA frame 33), Axe | **PASS** | the Dracula's Curse item frame |
| Dominus Collection (`nds-rom`) | offline only | art byte for byte as from the cartridges; the game-side DS recipes were tried on real ROMs before |
| Group Switch Example: door shut with one of two zombies down | **PASS** | player stopped at x 699 (door at 704) with one zombie dead, one alive |
| Door opens when both are down | **PASS** | walked on to x 793-801 after the second died |
| Mirror off until the third zombie is down | **PASS** | no mirror in the frames before it died, "Enter mirror" prompt after |
| Mirror warp (RT at x 1041, one way to x 1400) | **PASS** | player at x 1400, past the wall at x 1200 (RT held 1 s; at x 1004 and 0.25 s nothing happened) |

- Not a fail, a trap: the stock Axe and La-Mulana's axe look alike in the Item Compendium, so the first captures looked like "only Knife changed". A probe mod (rows 0-11 on cells 48-51) showed Bible with the axe art, so every row was working.
- Cave Story+ / La-Mulana icon check of 373a83f (rom-icon, png-game cells 90-91): covered by this sweep (7b89008), **PASS**; its own slot 13 was dropped, no separate launch.
- Group Switch Example by memory reads (player and enemy list, zombies set to HP 1, penned by the room) and the editor's Play (`server_nomnk.py`, Chapter 32, `__playtest__`). Evidence: side-session-notes `local_de363c0a-...\sweep_since_073\` (shots, gs\ logs and frames, scripts).
- State: game closed by its PID, editor server stopped by PID, pad daemon quit, copy and kit removed, nothing written into the game's assets, lock released, title restored.

## Rosenkreuzstilette icons (e675267): owed game check covered by the 0.7.3 sweep (2026-12-05)

The game check owed for e675267 (`dxlib-game` sources, `rom-icon` RKS-STEAM / RKSF-STEAM) is covered by the sweep above (7b89008, run 03:25-03:49 KST): its kit was a git archive of a HEAD that contains e675267, and its test mod carried the two chained overlays of `examples/script_features/rks_icons` unchanged except the cell numbers (92, 93 instead of 90, 91; same files, rects and sizes: `item_1up.bmp` [2,27,53,37] to 16x11, `schnee_kristal.bmp` [0,0,32,32] to 16x16), files taken from both Steam installs (read only), with `pad-message-box` on. Both showed in the sub-weapon list: Spiritia's head and the Schnee Kristall, **PASS**. No separate run.

## Item icon merge (d4df6f7, Behaviour API follow-up C): two mods on one icon cell (2026-12-05 03:57-04:01 KST, coordinator 14's queue slot 4)

Copy `recomps\wrexxial\game_im` + kit `work\im_kit` (git archive of HEAD tools, with tools/bin's HoD proxy md5 7115cec9: the
copy's own dxgi.dll had no pad-message-box, so the kit's Mod Loader refused it), started with play_chapter `--stage stage00_00
--no-mnk` and the kit's start env, one ViGEm pad, `pad-message-box: on (A picks the first button, B the last)` in hodproxy.log
(it answered the runtime's "Any unsaved data will be lost" box with A). Two test mods `zz-icon-merge-a` / `-b`: each an
`item-icon-art` overlay on item-sheet cell 122 with id `mark-a` / `mark-b` (red cross / blue square), and one blank consumable
(Icon Test A / B) whose icon word (set +0x34) is `{"icon": id}`. The copy's save got one of each (consumable index 64 / 65).

| Check | Result | Notes |
|---|---|---|
| Both mods compatible together, cells placed | **PASS** | Mod Loader: A `icon_cells {'mark-a': 122}`, B `{'mark-b': 123}` (B moved to the next free cell) |
| Icon Test A shows mod A's drawing | **PASS** | lobby, Main Menu > Defensive Gear > item row: red cross |
| Icon Test B shows mod B's drawing (cell 123, not A's 122) | **PASS** | same list: blue square |

- Wrong first launches: `--stage 0` and `--stage 1` (it takes a stage name) and once without `--no-mnk`; both games were closed by their PIDs (36024, 30052) before the run that counted (33700).
- In a stage the START menu has no equipment; the item list is in the lobby (Exit Game, then Single Player > Main Menu).
- Evidence: side-session-notes `local_f03d9725-...\icon_merge_game_check\` (s13.png, s14.png, icons_ab.png, check.py).
- State: game closed by its PID, pad daemon quit, copy and kit removed, nothing written into the game's assets, lock released, title restored.

## 2026-12-05 04:01-04:12 KST - Build a character: the script move library (L3), the seven moves on a host (L3 session, user OK via coordinator 14)

Copy recomps\wrexxial\game_mv + kit work\mv_kit (HEAD tools), proxy built from 9115a9b tools (`hodproxy.log`: `pad-message-box: on`, `behaviour: charparts-movetest loaded (Lua yes, 0 WebAssembly, 3 data)`), no mnk, one ViGEm pad. Test mod `charparts-movetest` (local only, not kept): Simon frame and body, seat 13, all seven moves, script states in pick order (dash 37, slide 38, roll 39, uppercut 40, pound 41, counter 42). Six launches, stage00_00; hits on a zombie penned at the player's floor (HP 5000).

First launch: only the dash tackle fired. An input log showed why: the game's input gives the D-pad one read after buttons pressed at the same moment (Jump read 940, Down read 941), holding Up is the native state 33 (not counted as ground), and the counter's X came during the knockback (28). Runner fix (this commit): combo triggers take a button from up to two reads (0.05 s) before the direction, ground includes 17-18 and 33, the counter also fires in 26-30 and 19-20.

| Check | Result | Notes |
|---|---|---|
| Dash tackle (forward twice) | **PASS** | state 37; zombie 5000 -> 4969 in 37 |
| Slide (Down + Jump pressed together) | **PASS** | state 38 for 0.45 s on the floor (y 2352), 58 px, through the late path; no hit by default (power 0) |
| Dodge roll (RB) | **PASS** | state 39 |
| Uppercut (Up + X together) | **PASS** | state 40 twice; zombie -> 4969 in 40 |
| Ground pound (Down + X in the air) | **PASS** | state 41 from a jump; zombie -> 4977, then 4935 in 41 |
| Backdash x3 (LB) | **PASS** | 6 -> 1 -> 6 chained on presses 2 and 3, the 4th press is a plain backdash |
| Counter (X after a hit) | **PASS** | after a zombie hit, state 42; zombie -> 4956 in 42 |
| Errors | **PASS** | no Lua error or warning lines in hodproxy.log |

- Seen: right after a hit, Down + X pressed together gives the counter, not the pound: its X read comes before the Down. As designed (X opens the counter); noted for the moves' help text.
- Not covered: the roll passing through a projectile, the moves online, a Jonathan or Soma frame in the game.
- State: every game closed by its own PID, pad daemon stopped by PID, copy and kit removed, lock released.

## Leftovers: NES icons not seen yet, Getsu host wave size, voice switch race (2026-12-05 04:17-04:28 KST, reserve-13-12-05, coordinator 14's queue slot 6)

Copy `recomps\wrexxial\game_lo` + kit `work\lo_kit` (git archive of HEAD tools), HoD proxy built from HEAD 0f76d80 tools
(md5 333e1b63), `--no-mnk`, one ViGEm pad, `pad-message-box: on (A picks the first button, B the last)` in hodproxy.log
on every launch. Three launches: host Getsu (PID 12444), stock Getsu (55772), NES icons as Jonathan (9996), each
closed by its own PID.

**Getsu host wave size (e5dcb9f).** `charhost-fuma13` (made with `make_test_character.py --template fuma` from HEAD,
seat 13) against stock Getsu (10), stage00_00, the same timeline: owned bytes 0x82934FA8-AA = 0x10, then the three
sub-weapon use counters (host 0x8293757C/80/84, stock 0x829373EC/F0/F4) set to 0/0/0, 16384/16384/4096 and
99999 x3 before one standing swing each, 24 frames at 0.02 s from the swing. ctrl+752 read 0 / 1 / 2 after the
swings on both. The wave's orange pixels measured per frame (candles masked):

| Level | Host | Stock Getsu | Result |
|---|---|---|---|
| 0 | small wave, 50-52 px tall (42 on the in-between frames), last seen at x 466-488 | same heights, last seen one frame later at x 478-504 | **PASS** (the host's wave last seen about 16 px earlier; capture timing not ruled out) |
| 1 | grows from 54 to 134 px tall by x 550-576 | 56 to 132 px by x 550-576 | **PASS** |
| 2 | grows from 58 to 214 px tall by x 550-576 | 58 to 214 px by x 552-578 | **PASS** |

- Start and end heights agree within 2 px and the growth curve is the same; mid-sweep frames differ by up to about
  16 px, as the 0.02 s frames fall at different moments of the wave's growth in the two captures.

**NES icons not seen before (632c25f, e970954).** Test mod `zz-nes-icon-test2` (local, not kept): `rom-icon` from the
player's CV2 and CV3 USA ROMs (repo-root dumps, read only), CV2 `simon` frame 173 (thrown dagger) into sub-sheet cell
80, CV3 `items` frames 36 (axe) and 39 (dagger) into cells 83 and 84; subweaponset rows 0, 1, 2 (Knife, Axe, Holy Water)
pointed at 80, 83, 84. The Mod Loader took both ROMs ("Choose your copy") and built the sheet; hodproxy.log: `redirects:
on (2 files ...)`. Jonathan with the three items given by inventory write; Start > Exit Game > Yes > title > Single
Player > Change Characters (Jonathan) > Main Menu > Offensive Gear > B list.

| Row | Icon in the B list | Result |
|---|---|---|
| Knife | CV2 thrown dagger (red and white), matches the built sheet's cell 80 | **PASS** |
| Axe | CV3 axe (blue), cell 83 | **PASS** |
| Holy Water | CV3 dagger (blue and pink), cell 84 | **PASS** |
| Bible, Cross | stock icons | **PASS** |

- With the 00:34 check (rows 0-3 and 5 of that test), all eight icons of the NES icon test have now been seen in the game.

**Voice switch race (95a6a48, offline analysis, no game).** `vl_with_switch` in tools/hodproxy/features.h sets the
game's voice word [0x8291CB84] for one 825912B8 / 825910F0 call and puts it back. In Wrexxial's generated code every
reader (823DC320, 824537B8, 82477D00, 82478148, 825910F0, 825912B8, 825919B0, 825AEEE0) and writer (82221030,
82411980, 82478148, 82478540, 82479998, 82590ED0) is reached only from game-object, boot or menu code: the game
thread. None of the 11 threads the game starts through its CreateThread wrapper 826581D8 (sound loader 82590930,
online, XACT / XAudio, net, storage) reaches any of them by direct calls; the sound loader gets the path or id already
chosen at queue time. So no other thread can see the brief value, and no writer can land inside the window (static call graph;
a game callback run by a library thread through a function pointer is not excluded, judged unlikely). Not a bug; no
code change. Notes: side-session-notes `local_f03d9725-...\voice_switch_race_2026-12-05.md`.

- Evidence: scratchpad of reserve-13-12-05 (wv*_h / wv*_s frame sequences, wsize2.py, rows.png, cmp.png; not kept).
- State: game closed by its PID each time, pad daemon quit, copy and kit removed, nothing written into the game's
  assets, lock released, title restored.

## Editor music reinstalls and Play's game-mod start: owed checks (2026-12-05 04:28-04:31 KST, coordinator 14's queue slot 7)

Copy `recomps\wrexxial\game_om` + kit `work\om_kit` (git archive of HEAD e4ec5b2 tools; HEAD's `hodlib/romtiles.py`
added, as the kit's chapterpack imports it), HoD proxy built from those tools (md5 f3a4123c, has pad-message-box),
`--no-mnk`, one ViGEm pad, `pad-message-box: on (A picks the first button, B the last)` in hodproxy.log. Music read
from the game's music manager ([0x8291D9D0] +4 state, +76 track index: BGM_1_1 = 0, BGM_1_B1 = 3).

**Save music cleared on a reinstall (66a796e) and the Mod Loader's "to update" (82a0cf8): PASS.** Level
`zz_test_om_music` (stage music BGM_1_1) exported, tracked and installed by the kit's Mod Loader (chapter 13,
package 21). Its chapter's saved key was then set to BGM_1_1 (slot 0 key 37c0528d, flag 1: what the music menu
writes). Stage music changed to BGM_1_B1 and exported again as "name (1).hodchapter": `older_export` found the first
export, `replace_entry` set `replaced` (the "to update" mark), `apply_plan` said "updated zz_test_om_music as chapter
13 (package 21)", and the save key and flag for chapter 13 read 0 afterwards (stage def music BGM_1_B1). The game
started on stage21_00 played track 3 (BGM_1_B1). Control: the stale key BGM_1_1 written back and the game started
again played track 0 (BGM_1_1), so the game does follow the saved key and the clearing is what made the new music play.

**Play's game-mod start (ec44f1e) and an XMA import as stage music (cf9b348): PASS.** The kit's editor server (Play on
the no-mnk launch) imported an 8 s 48 kHz tone with preset `xma` through XACT (cue `BGM_U_OM_TONE_35E6D`, codec XMA,
61,440 bytes, fits). With the Mod Loader's pad-message-box, hitbox-overlay and time-limit on (none plain: all
`needs_start`), Play of the level with that cue as stage music (stage31_99, Jonathan) started in 10.8 s.
`start_setup` gave act [hitbox-overlay, pad-message-box, time-limit], feats behaviour + pad-message-box; hodproxy.log
had pad-message-box on and `behaviour: hitbox-overlay loaded`, and hitbox-overlay's script ran in the stage (time-limit
has nothing to do on a level without a time limit). The music manager played track 44, past the stock tracks (the
imported cue). The music was read from memory only, not heard.

**Not run, and why:** Play with Nathan / CotM enemies / glyphs (Dana's ports, no longer shipped: built-in
`needs_start` mods used instead, above); Cerberus' boss music on waking (CotM enemies no longer shipped: obsolete);
Character Viewer G2 (already PASS 2026-12-04, "Alucard host (after fix)"), S6 Soma (PASS, "R2 soma13"), C2-C9 (done
in the 12-04 sweep), C1 (online only); CV-G2 voice per state stays PARTIAL (the game gives no readable voice id).

- Note: my first Play request hit a wrong status URL and the script sent Play a second time; Play's own guard put the
  save back as it was before the first Play, and only one game was left running (closed by its PID).
- State: every game closed by its own PID (37036, 7932, 39120), editor server and pad daemon stopped by their PIDs,
  copy, kit and test level removed, nothing written into the game's assets, lock released, title restored.

## 2026-12-05 04:35-05:09 KST - Charlotte's two mods as behaviour scripts (41a2727): CM1-CM5 side by side with the patched v5 / v4 (lock slot 8, coordinator 14, user OK 2026-12-05)
- Setup: copy `recomps/wrexxial/game_cm`. Two kits: the new tools (triple jump v6 / kick v5 scripts) and HEAD~1's tools
  (the patched triple jump v5 / kick v4). Both ran on the same dev proxy (HEAD plus `hodmotions 1`, md5 fed74c12),
  with pad-message-box on (log: "pad-message-box: on"), one ViGEm pad and `--no-mnk`, as Charlotte (`--character 6`).
  Runs in Chapter 1 and in the water test level `projects/zz_test_triple_water.json` (stage31_99). Her controller
  (+598 air-jump byte, +724 water, +576 state) was read every 2 ms. The motion table copies were found by the image's
  first 64 bytes.
- **CM1 PASS:** the proxy boots. The log has `charlotte-jump-kick: 2 base-module motion(s) (hodmotions 1)`, both mods
  loaded, and `base motions: 2 word(s) of player 0's motion table (template charlotte) written`. New: her copy has
  45/46 = 53/54 and the module image keeps 30/29. Patched v4: the image and the copy both have 53/54.
- **CM2 PASS:** two air jumps (state 12 twice), and the third press is refused, in both runs and in both stages. In the
  water every stroke is allowed. Swimming out (holding Left), she gets the stroke that leaves the water, then two air
  jumps, and the next two presses are refused; the state sequences are the same in both runs.
- **CM3 PASS:** straight and diagonal Down + Jump after the double jump enter the dive (state 22, then 21 or 28) with
  the same frames as v4. A kick into a zombie shows the same hit, 6 damage and the same after-hit states (28, 19).
- **CM4 PASS:** with both mods on, Down + Jump after one air jump, and after both, kicks. The patched v5 + v4 do the
  same, state for state. The CHANGELOG/spec line that called this new was wrong and is corrected.
- **CM5 PASS:** the slide choice writes 16/16 in both runs, and the kick shows her slide pose.
- **CM6 owed:** a remote Charlotte's kick frames on a second machine (needs two machines).
- Mods marked tested on Wrexxial v0.6.0: triple jump v7, jump kick v6 (the same scripts).
- State: the game was closed by its own PID, the pad unplugged, the copy and kits removed, and the lock set to "none".

## 2026-12-05 05:09-05:18 KST - Build a character from parts (ada0486): CP-1 mixed character, and the v2 move-borrow probe (lock slot 9, coordinator 14, user OK 2026-12-05)
- Setup: game copy `recomps\wrexxial\game_cp` and a kit from HEAD (`git archive`), proxy built from HEAD with
  pad-message-box on (hodproxy.log says so), one ViGEm pad, no mnk.
- **CP-1 PASS** ("Vlad": Jonathan frame, Alucard's body and voice, HP 320, MP 120, walk 1.2, 2 air jumps; seat 13,
  stage00_00):
  - The HUD and memory show HP 320 / MP 120.
  - The pad timeline ran without a crash: stand, walk, jump, crouch, X (state 23), down + X, air X, the sub-weapon
    (26) and a hurt (28; HP 320 -> 283 over the run).
  - The close-up shows Alucard's body on the Jonathan frame.
  - Not checked: the voices (no sound capture; the voice bank was among the 8 redirected files) and the whip stand-in
    frame by frame. CP-2 (seat 14) is still owed.
- **v2 probe** (a scratch proxy build, not committed; `CHARACTER_PARTS_DESIGN.md` §9; probe mod: Soma frame with
  Simon's body):
  - Simon's module was loaded mid-stage by the game's own loader (`826565F0`) with export 1 (factory), and Simon's
    state-23 object was built on Soma's ctrl. All of this worked.
  - In Soma's slot 29 it went back to idle in the same update. That run still had ctrl+0x260 = 6, so the slot is
    not really tested.
  - In engine slot 45 the state is entered. Simon's enter needs ctrl+0x260 (Soma: 6, so it does nothing). With 0
    written there, the borrowed whip state ran for about 0.33 s and returned to idle, with no crash.
  - Not seen: the picture (the crop missed the player), the hit box and damage, and online.
- Found on the way: `play_chapter` copies the kit's `tools\bin\hodproxy\dxgi.dll` over the game copy's, so a test
  proxy has to go in the kit too.
- State: the game was closed by its own PID, the pad unplugged, the copy and kit removed, and the lock set to "none"
  (released 05:18).

## 2026-12-05 05:19-05:42 KST - Character roster joint check (proxy half roster.h + Mod Loader half 7d46bb9/697f1cb) and the 1 MB mod store (lock slot 10, coordinator 14, user OK 2026-12-05)

- Setup: copy `recomps\wrexxial\game_ros` (assets junctioned, its own save backed up first), kit `work\ros_kit` from HEAD
  68f5b5e9, `--no-mnk`, one ViGEm pad, pad-message-box on (`hodproxy.log`: `pad-message-box: on`).
- Proxies: a roster dev build with the probe (`HOD_ROSTER_PROBE=1`, work\roster_dev, not committed) for the first run;
  then the release-equivalent build (`tools\hodproxy\build.cmd` flags from a private snapshot of HEAD plus the roster
  files), which carries `hodroster 1` and `hodstores 3`.
- Mods: run 1 had charhost-soma13 (seat 12) and charhost-test13 (Simon host, seat 13). The joint runs had six copies of
  charhost-soma13 with new uuids (`charhost-ros1..6`, work\roster_dev\make_soma_set.py; one weapon index each) plus
  the big-store test mod (100 keys of 1,000 characters).

| Check | Result | Notes |
|---|---|---|
| Boot with hodstores 3 + roster | **PASS** | `store: on (hodstores 1, hodstores 2, hodstores 3 ...)`, `roster: on (hodroster 1: 4 seated, 2 benched, 60 aliases)`, self-check passed, all 48 hooked functions are v0.6.0's. |
| Swap button (R2) | **PASS: RB** | The probe logged the select screen's bindings: logical 8 = pad mask 0x800. Of RB, LB, RT, LT, BACK and X, only RB swapped. |
| Record exchange (R1) | **PASS** | Probe: seat 12 (Soma host) <-> seat 13 (Simon host) records and save rows exchanged; the row names traded places, a stage as the swapped seat 13 ran (Soma stand-in body, walking), no crash. The table is rebuilt at every title visit (the probe saw the second build). |
| Bench records | **FAIL, fixed by hand** | `roster: ... (bench id 17) has no record in the table`. RE of 8245BFA8: per package the builder reads its first `data\player\*.def` file, then makes a record only for a def entry whose name (def +104, "Test12") is in one of that package's `data\player\*.dll` file names. The bench packages carried the def but no dll. With a 512-byte placeholder `data\player\dllTest12_b17.dll` (and `_b18`) added before launch: `table built: 18 records, 2 benched ones taken out`. Sent to the Mod Loader session (modpackage.bench). |
| Swap cycle on the select screen | **PASS** | Seat 12: ros1 -> ros5 (17) -> ros6 (18) -> ros1 -> ros5; seat 13 then skipped ros5 (held by seat 12) and took ros6. |
| Aliased padded body (R3) | **PASS** | As seat 13 holding ros6 (bench 18), the stage loaded the Soma stand-in body from the aliased `p_ch13.opd` (padded to 58,877 bytes) and the character walked. Voice not checked by ear. All six share one portrait, so the art refresh can't be told apart. |
| characters.json after a save | **PASS** | After a save (forced by a Main Menu option change: the game doesn't save at stage start or on Exit Game): `roster: characters.json written`, format 1, `save_sha256` equals savedata.dat's SHA-256, seats 12 = ros5, 13 = ros6, 14 = ros3, 15 = ros4, bench = ros1 and ros2 with 290-byte rows. |
| Second Start (Mod Loader filing) | **PASS, one question** | `characters.filed` written; `character_rows.bin` written for ros1, ros2 (their bench rows) and ros5, ros6; roster.txt back to ros1-4 seated, ros5/6 benched. roster.txt had no `rows` lines for ros5/ros6 although their rows were filed (asked the Mod Loader session). |
| Mod store over 64 KB kept across a restart (09c57e6) | **PASS** | The test mod wrote 100 keys (101,093 bytes; 1,048,576 allowed) and flushed them at stage_end (`flush true`; `store.json` 101,262 bytes). After a restart: `store loaded status ok size 101093/1048576`, `100 keys found, 100 correct`. |

- Found on the way: leaving a single-player stage with Exit Game goes to the title, whose constructor drops a store's
  unwritten changes. A mod that must keep data from a stage should flush it in `stage_end`.
- State: the game was closed by its own PID, the pad unplugged, the copy and kit removed, the lock set to "none"
  (released 05:42). Logs and files in the side-session notes `roster_probe\evidence\`.

## 2026-12-05 05:56-06:06 KST - Inti Creates sources: icons from all four games and Gal Guardians sounds (lock slot 13, coordinator 14, user OK 2026-12-05)

Copy recomps\wrexxial\game_inti (assets and HoD Editor Files junctioned; the copy's save owns souls 0-7) + kit work\inti_kit (git archive HEAD 92fbfbd tools), proxy from tools/bin (md5 7115cec9bfa310474d606de8bb4d3776; `hodproxy.log`: `pad-message-box: on`, `redirects: on (6 files: 2 replaced, 4 new ...)`, `behaviour: zz-gg-sound-test loaded`), `play_chapter --stage stage00_00 --no-mnk`, one ViGEm pad. The kit's Mod Loader took the four Steam installs as a player who says yes to Steamless (downloaded into the kit, run on copies in the kit, keys kept in the kit; the installs only read): all sources ready. Two test mods (local only, not kept): `zz-inti-icon-test` (sub-weapon rows 0-3 drawn from sub-sheet cells 92-95, four chained rom-icon overlays: CotM IconWeapon00 frame 30, CotM2 IconFace00 frame 4 cropped, Demon Purge ItemCmm frame 1, Servants ItemCmm frame 6) and `zz-gg-sound-test` (rom-sound banks VX_GGDP from Demon Purge's `GGAC_VOICE_JP/stream/GGAC_VJ_DM_1ST_OP_000.bigrp` and VX_GGSD from Servants' `GGAC2/stream/GGAC2_AMB_ADD_COMMON_BONFIRE_LP.bigrp`, 3 s each, as `file:data/sound/` overlays, built by the kit with the dct tables found with the keys; a Lua script plays each cue 3 times, then all again).

| Check | Result | Notes |
|---|---|---|
| Gal Guardians sound (inti-sound, the .bigrp DCT codec, 92fbfbd) | **PASS** | 12 `gs-check` lines, `hod.sound` true each time; Core Audio peak meter (50 ms) on the game's PID: stage music floor 0.14-0.15, a burst of 0.45-0.60 (mean 0.30-0.42) at every logged play, back to the floor in the 4 s gap between rounds |
| Curse of the Moon icon (cell 92) | **PASS** | Jonathan > Main Menu > Offensive Gear > B list: the Knife shows the CotM heart |
| Curse of the Moon 2 icon (cell 93) | **PASS** | the Axe shows Dominique's portrait top |
| Demon Purge icon (cell 94) | **PASS** | Holy Water shows ItemCmm frame 1 (a ring) |
| Servants of the Dark icon (cell 95) | **PASS** | the Cross shows ItemCmm frame 6 (a small orb) |
| Control | **PASS** | the Bible keeps its own icon; four chained overlays on one served `icon00_sub.dds` |

Not checked: Curse of the Moon 1/2 sounds (97f052d) in the game. The icons were compared by shape with the built sheet's cells (PIL reads the sheet's colours wrongly, so no pixel compare). First two starts went to the main menu only (a wrong `--stage` value), closed by their PIDs.

State: game closed by its PID 43936, pad daemon quit, lock released, copy and kit removed (Steamless, unpacked copies and keys with it), title restored.

# Game test results 2026-12-05 06:20-06:27 KST Package sound banks SB1-SB5 (0e65d52; coordinator 14 slot 16)

Copy recomps\wrexxial\game_sb (assets and HoD Editor Files junctioned) + kit work\sb_kit (git archive HEAD tools), dev
proxy built from 0e65d52's code (md5 45849078378f43be5a9765a8505f9243), play_chapter --no-mnk --keep-proxy --start-env
--character 0 (Soma, Chapter 1, fast start), one ViGEm pad, `hodproxy.log`: `pad-message-box: on`. Two local test mods
(never shipped), banks made in the kit's Mod Loader from the user's own NES dumps (read only): zz-sb-pkg, bank VX_NCV1
(CV1 sound 0x0B) as `to: "package:data/sound/"` plus the script; zz-sb-file, bank VX_NCV2 (CV2 sound 0x15) as
`file:data/sound/` overlays. The script loads both banks and plays 7 cues in turn (each 3 times 2 s apart, then 6 s
quiet), twice; per-process audio peak meter every 100 ms, aligned to the `sb-check` log lines. Run A: voice language
"game" (English). Run B: the same with `hod.voice_language("SOM", "ja")` at load.

| Check | Run A: hod.sound / meter in the cue's 6 s (mean / max), two rounds | Run B | Result |
|---|---|---|---|
| SB1 boot (dev proxy) | game started, both mods' scripts ran, no crash | same | **PASS** |
| SB2 `package:` bank VX_NCV1_S | true x6; 0.369 / 0.596, 0.372 / 0.589 (quiet after: 0.14-0.16) | true x6; 0.366 / 0.584 | **PASS** |
| SB3 cue in no bank: VX_SB_NOPE, SE_SB_NOPE | false x12; 0.135-0.142 / max 0.224 (as quiet); log `in no loaded sound bank, not played` | false x12, same | **PASS** |
| SB4 `file:` bank VX_NCV2_S | true x6; 0.333 / 0.601, 0.326 / 0.591 | true x6; 0.338 / 0.602 | **PASS** |
| SB4 game bank (SE_Presets) VX_SOM_SELECT | true x6; max 0.42 / 0.40 | true x6; played as VXJ_SOM_SELECT (log), max 0.34 / 0.31 | **PASS** |
| SB5 Soma's voice VX_SOM_ATK1 / VXJ_SOM_ATK1 | true x12; max 0.31-0.37 (short clips) | false x12; max 0.18-0.23 (as quiet): nothing played | **PASS** (answers match what plays) |

- `hodproxy.log`: `sound bank VX_NCV1: from package 63 (not a game file)`, `sound bank DLC14:\data\sound\VX_NCV1.xsb
  queued` (the game mounted package 63 as DLC14: the mount name is the game's, not the package number),
  `D:\data\sound\VX_NCV2.xsb queued`; no "did not load", no "not mounted"; no `NtCreateFile FAILED` for the banks.
- **Found (voice language, not this change):** with `hod.voice_language("SOM", "ja")` called at load, Soma's
  Japanese bank was never queued in this fast-start chapter (no `voice language: bank ... queued in Japanese` line),
  so her cues, swapped to `VXJ_SOM_*` by the play hook, are silent: the player's bank seems to load before the mod's
  scripts make the call. `hod.sound` now says so (false); before 0e65d52 it answered true. The select-screen path
  (the user's own start) was not tried.
- Window: user OK via coordinator 14 (queue slot 16, after slot 15's release at 06:19); lock 06:20-06:27; launches
  06:21 (run A, PID 49116) and 06:25 (run B, PID 61380), each closed by its own PID; pad daemon quit; copy and kit
  removed; nothing written into the game's install.

## 2026-12-05 05:40-06:37 KST - Modder tools (Behaviour API follow-up B): the dev proxy boot check (slot 11) and the owed game checks (slot 17), coordinator 14, user OK via coordinator 14

- Proxy: the dev build (build_proxy.cmd's flags) from a `git archive` of HEAD a124d237's `tools/hodproxy` + `tools/enemyai`
  (parts 1-8, with 5c31cee Reload; no uncommitted edits), md5 642f05229fa954715993aeb19c9da778, TLS 8 bytes, 0 unexpected
  imports. Slot 17: kit `work/fb_kit` (HEAD's tools + examples, `tools/bin` from the checkout, `hodmod_test.exe` rebuilt
  from HEAD, the checkout's clone kit junctioned), copy `recomps/wrexxial/game_fb`, the kit's Mod Loader in-process
  (add, Debug option, Start, Reload as the Mod log's Reload does), `--no-mnk`, one ViGEm pad, pad-message-box on (log:
  "pad-message-box: on"). Test mods (local only, not kept): fb-lua v1-v4 (Lua), fb-wasm v1-v4 (WASM, C), each logging
  its version; fb-off (Debug off); fb-inspect (debug_inspect's script, hooks of "dllCharlotte.dll" and
  "host:charlotte"); fb-mod (hooks again ~2 s in).

| Check | Result | Notes |
|---|---|---|
| Boot check (slot 11, HOD_PROXY_START_HERE §8.5) | **PASS** | `engine api 1 (Lua 5.4.9, wasm3 28ecb9af)`, `self-check passed (Lua ok, WebAssembly ok)`, the demo's Lua + WASM loaded, event hooks stage enter / leave / update ok; 15 samples, 0 not responding, no early exit |
| Reload "stage", Lua + WASM | **PASS** | requested after the boot load, before the first stage: `fb-lua: reload <n>: done at the stage start`, the same for fb-wasm; run C v3 -> v4: `fb-lua v4 loaded`, `fb-wasm v4 init`, then `fb-lua v4 stage_start` and v4 frame lines |
| Reload "now", Lua + WASM | **PASS** | in the stage, the Mod Loader's Reload of v3 (block `"reload": "now"`): `reload <n>: done now` for both, `fb-lua v3 loaded` / `fb-wasm v3 init`, then v3 frame lines, no new stage. Also an engine "now" request (v2 files): `done now (... reload 2 of this start)` |
| Reload refused | **PASS** | fb-off (Debug off): the Mod Loader refuses ("Reload is for this start's script mods with Debug on: turn Debug on ... and start the game again"); an engine request for it: `refused: only for a mod in debug mode (its Debug option, then a new start) (the running scripts stay)` |
| `hod.debug.record` | **PASS** | a Jump press (pad A) started it from the input handler: `record 1: {"begin": 1, "player": 1, "character": 7, ...}`, 120 updates (input with the game's answer, frame), `{"end": "ticks", "updates": 120, "bytes": 36972}` |
| `hodtools test --from-log` | **PASS with `--no-log`** | 239 steps written; with `--no-log` the test passes. Without it the test FAILS: the line the starting handler logs after `begin` (`fb-lua v2 jump, ... record true`) is attached to step 1 as an expected line, and the replay has no Jump there (finding 1) |
| `debug_inspect` on a Charlotte host seat | **PASS** | test character on the Charlotte host, seat 13 (`--character 12`): all six hooks (constructor, try_hurt, no_floor, martial_query, voice_silent, start_motion) `ok (seat 13)`, from both mods; 39 fields listed (`character = 13`, `hp = 300.0`) |
| `debug_inspect` on her player module | **PARTIAL** | Charlotte (`--character 6`): with no movement modifier of air_jumps / can_kick / air_backdash and no `hod.trace` template field, every hook reads `unchecked (not in memory)` (a `jump` modifier doesn't count). After a `hod.trace{fields = {"state"}}` (log: `player module (character 7, ...): base template charlotte (TU2 code)`): constructor and try_hurt `ok (player module)`, but no_floor, martial_query, voice_silent and start_motion `missing`: only those two have title-update fingerprints (kBaseTu2), so the other four are checked at the plain module's addresses (finding 2) |
| Errors | **PASS** | no error, warning or trap lines in the three runs' logs |

- Finding 1 (`hodlib/modtest.py` from-log): log lines between a recording's `begin` and its first step belong partly to
  the handler that started it; a recording started from a button press (the usual way) makes a test that fails as
  written. Not fixed here.
- Finding 2 (`features.h` behaviour_hooks): on a title-update base module (Soma, Charlotte, Shanoa, Jonathan, Alucard,
  Axe Armor) four hooks read "missing" though only their fingerprints are missing; "unchecked" would be right. The
  spec's "a base-game player's module met this start" also doesn't say which calls meet it. Not fixed here.
- Not covered: `hod.debug.net` between two machines (two-player window); a WASM trap with a `.wasm.map` in game;
  `debug_tools` / `input_tools` examples in game; the stage-end `stats:` / `measure` lines (no stage end reached).
- State: four launches (boot check PID 35220; runs A 43604, C 63860, B 51512), each closed by its own PID; pad daemon
  quit; copies `game_bhboot` and `game_fb` and the kit removed (junctions first); nothing written into the install;
  lock released, title restored.

## 2026-12-05 06:36-06:40 KST - Build a character from parts: CP-2 re-seat check (lock slot 19, coordinator 14, user OK 2026-12-05)
- Setup: game copy `recomps\wrexxial\game_cp`, kit from HEAD 61fb4187, proxy built from that HEAD (pad-message-box on,
  as hodproxy.log says), one ViGEm pad, no mnk, one launch.
- Two built characters that both ask for seat 13 were turned on: "Probe Borrow" (Soma frame) and "Vlad" (Jonathan
  frame, Alucard's body and voice). The Mod Loader moved Vlad to **seat 12** (not 14: it takes the first free seat),
  and Probe Borrow kept 13.
- **PASS (re-seat):** Vlad's package came out with seat-12 names: `p_ch12.opd` with Alucard's `T_ARU_*` textures,
  `VX_CH12` voice bank, `player_test12.def`, `dllTest12.dll`. The proxy registered `dlltest12`. Played as seat 12 in
  stage00_00, HP 320 / MP 120 showed, and the pad timeline ran stand, walk, jump, double jump, crouch, X (23), down +
  X, air X and the sub-weapon (26, MP 120 -> 114) with no crash.
- Not checked: the body on screen at seat 12 (the zoomed-out view hid the player in the captures), the voices (no
  sound capture), and seat 14 itself (the same code path as 12 and 13).
- State: game closed by its PID, pad unplugged, copy and kit removed, lock set to "none".

## 2026-12-05 06:41-06:45 KST - Character roster short check: header-only roster.txt and a refused holder alias (9e16989, lock slot 20, coordinator 14, user OK 2026-12-05)

- Setup as in slot 10: copy `recomps\wrexxial\game_ros` (its save backed up first), kit `work\ros_kit` from HEAD (with
  a124d23: the Mod Loader now makes the bench packages' stand-in `dllTest12_b17/_b18.dll` itself), the release-equivalent
  proxy from HEAD 9e16989, the six Soma-host characters (ros1-4 seated, ros5/6 benched), `--no-mnk`, one ViGEm pad,
  pad-message-box on. One launch per check; roster.txt edited after Start wrote it (test only).

| Check | Result | Notes |
|---|---|---|
| Header-only roster.txt ("roster 1": every benched character dropped) | **PASS** | `roster: on (hodroster 1: 0 seated, 0 benched, 0 aliases)`; `a record with bench id 17 (18) that roster.txt doesn't list: left out of the list`; `table built: 18 records`. On Character Select the list wraps from seat 15's row back to the top (ids 17/18 not shown); RB: `no other character of its template is free`. |
| Refused holder alias (seat 12's holder's 5 alias lines pointed at same-size copies outside roster.txt's folder) | **PASS** | Five `alias of seat 12's holder ... refused (its replacement is not in roster.txt's folder) ...: its template's bench can't swap`; `roster: on (... 55 aliases)` (the 5 dropped). The outside copies were then moved away before the stage: RB on seat 12 `no other character of its template is free`, and a stage as seat 12 loaded and ran (HP 303, timer running, no crash), so the dropped lines were never applied. The body itself was not picked out in the zoomed-out view. |

- State: the game was closed by its own PID, the pad unplugged (its daemon killed by its own PID), the copy and kit
  removed, the lock set to "none" (released 06:45). Logs in the side-session notes `roster_probe\evidence\slot20_*`.

## 2026-12-05 06:50-06:52 KST - Curse of the Moon 1/2 sounds in the game (97f052d; lock slot 22, coordinator 14, user OK 2026-12-05)

Set up as slot 13's Gal Guardians sound check: copy recomps\wrexxial\game_inti + kit work\inti_kit (git archive HEAD 81df7c2 tools), the kit's Mod Loader took both Steam installs (Steamless on copies in the kit, keys kept in the kit; the installs only read), `play_chapter --stage stage00_00 --no-mnk`, one ViGEm pad (`hodproxy.log`: `pad-message-box: on`, `redirects: on (4 files: 0 replaced, 4 new ...)`, `behaviour: zz-cotm-sound-test loaded`). Test mod `zz-cotm-sound-test` (local only, not kept): rom-sound banks VX_COTM (COTM-STEAM) and VX_COTM2 (COTM2-STEAM), each entry 1 of bank `2431152bdfcd58f25bba2bdac163a08a.snd` (a 1.8 s effect; both games carry that bank) as `file:data/sound/` overlays; a Lua script plays each cue 3 times, then all again.

| Check | Result | Notes |
|---|---|---|
| Curse of the Moon 1/2 sound (inti-sound, 97f052d) | **PASS** | 12 `cs-check` lines, `hod.sound` true each time; Core Audio peak meter (50 ms) on the game's PID: a peak of 0.45-0.56 within 1.8 s of every logged play; the 4 s gap between rounds stays at the music floor (median 0.145, max 0.20) |

State: game closed by its PID 32552, pad daemon quit, lock released, copy and kit removed (Steamless, unpacked copies and keys with it).

## 2026-12-05 13:41-14:27 KST - Two-player tests on one PC with Windows Sandbox: C0 proof launch, C1-C3 (lock slot 24, coordinator 14, user OK 2026-12-05)
- Setup (`work\mp_sandbox`, README.md / CHECKLIST.md): host copy `recomps\wrexxial\game_mp1` (assets and HoD Editor
  Files junctioned to the install) and the sandbox copy `game_mp2` (a real copy, VC++ runtime app-local) run in Windows
  Sandbox (`hod_mp.wsb`, started only through WindowsSandbox.exe: `wsb start` + `wsb connect` gave "too many
  sessions"). Local room server `hrnp_server.py` on UDP 47660 (public rooms); one ViGEm pad per instance (host pad
  agent, sandbox agent with ViGEmBus installed inside), input_backend xinput, `--no-mnk`, pad-message-box on in both.
  Kit `work\mp_kit` from HEAD (Mod Loader 8794, editor 8795) installed the mods and a plain test level (chapter 12
  "Two-player test", made by `mklevel_mp.py`: no background tiles, one zombie in a pen; user, 2026-12-05).
  The sandbox copy gets the Mod Loader start's variables with paths moved to `C:\hod\mp_data` (`capture_env.py`,
  `mkbox.py make2`). One launch per check.

| Check | Result | Notes |
|---|---|---|
| C0 both copies in one room | **PASS** | Room made by P1, P2 joined by Quick Match; 60 FPS on both (sandbox too, vGPU), no graphics faults; game traffic direct (hrnp "relay 0") |
| C1 Charlotte CM6: a remote Charlotte's kick seen on the other machine | **PASS** (one way) | P2 (sandbox) Charlotte with `charlotte-jump-kick` + `charlotte-triple-jump`: P1's screen shows her triple jump (broom spin) and the dive-kick pose falling diagonally, then the landing. Both logs: `2 of 2 mods loaded`, the remote Charlotte's `base motions ... written` and `can_kick ... -> thunk`, `online role host` / `guest`, no script errors. Not run: P1 as Charlotte seen on P2 (role swap) |
| C2 `hod.debug.net` between two machines, `examples/script_features/debug_inspect` as shipped | **FAIL (API bug)** | Debug mode on in both. Every Jump press logs `net send: name=ping ... not sent (the game call can't be made now)` on both machines, so nothing is received. Cause: `features.h` `behaviour_input` (824495E8) runs the `input` event with no `bh::GameScope`, so `game_call` (bh_game.h:288) refuses every game call from an input handler (hod.net.send, and likely hod.sound and the rest). Fix for the proxy owner: open a `bh::GameScope scope(c, b)` there, as the update hook does |
| C2b the same mod with the send moved to a `frame` handler (scratch copy, flag set in `input`) | **PASS** | Host debug on, sandbox debug off (`behaviour.txt` `debug 0` in game_mp2). Host: `net send ... sent`, `net recv ... from=p9 (local)` and `net recv ... from=p10 (remote)` for each sandbox press, plus the mod's `ping ... from player 33`. Sandbox: receives both ways (`ping 65260 from player 32` / `33`) and logs no `net send` / `net recv` lines: debug.net is per machine and off there |
| C3 online roster seat swap seen on the other PC | **BLOCKED** | Not built: `roster.h:28` "Online (a swap told to the room) is not built yet: a swap changes only this PC's game". Run again once R-b Online is built |

- Seen while testing: the first Down after START on the title is eaten while the menu fades in, so a fixed input list can
  land in Single Player. A screenshot after each menu step catches it. In the sandbox a Windows "can't open this
  'ms-gamebar' link" dialog appeared once (cause not looked at); the game kept reading the pad behind it.
- State: games, pads, the sandbox and the room server were stopped by their own PIDs, the kit servers by PID, game_mp1/game_mp2 and
  the kit removed (junctions unlinked first), install untouched, lock released 14:27. Logs and shots:
  `work\mp_sandbox\results\` (c0, c1, c2a, c2b).

## 2026-12-05 14:30 KST - Build a character v2: borrowed moves (5cffebb), first game check (lock slot 25, coordinator 14, user OK 2026-12-05)
- Setup: copy `recomps\wrexxial\game_cp`, kit from HEAD 5cffebb, proxy built from that tree (md5 bb9a5dd3...,
  pad-message-box on), one ViGEm pad, no mnk, one launch. Test character from the builder: Soma frame, Simon's body,
  Simon's whip (state 23, ctrl+0x260 = 0) on Up + X, seat 13, stage00_00.
- **PASS (load, enter, motion, hit, no crash):**
  - The log says `borrow: loaded 'DLC00:\data\player\dllSimon.dll' (simon, handle 3011C000, image 835A0000, its
    factory ran)` and `borrow: seat 13: simon state 23 in slot 52 (fields 1, remaps 0)`.
  - Up + X entered state 52 eight times (standing and after a jump), about 0.34 s each, with motion 187 (Simon's
    whip, mapped to his body's animation 16), then back to idle each time. Soma's own X (state 23, motion 145)
    still works beside it.
  - An enemy pinned in front lost 18 HP (5000 -> 4982) while only the borrowed attack was used.
  - About 12 s of play with no crash and no error lines.
- Not checked:
  - the picture (the zoomed-out view hid the player in the captures);
  - stage end and a second stage (unload is by design never; the module stays loaded for the session);
  - a remap; a refused borrow;
  - Charlotte / Yoko / Axe Armor moves;
  - online (two-player list).
- State: game closed by its PID, pad unplugged, copy and kit removed, lock set to "none".

## 2026-12-05 14:40-14:43 KST - Strike keys 0-127: Uranus with Dana's Nathan v11 (a6dcaaac; lock slot 27, coordinator 14, user OK 2026-12-05)
- Setup: copy `recomps\wrexxial\game_sk`, kit from HEAD (git archive) with the proxy built from a6dcaaac's tree
  (md5 de8fc217..., pad-message-box on), one ViGEm pad, no mnk, one launch. Dana's Nathan v11
  (`Downloads\nathan.hodmod`, unchanged) added through the kit's Mod Loader, files taken from the CotM USA ROM, host
  built by clone building; Nathan on seat 13, stage00_00. Uranus (0x6E0) and Salamander (0x6CE) owned and equipped in
  memory (words 12 / 13), MP topped up, two `sf_bor` penned in front at 5000 HP.
- **PASS:** RB cast Uranus: Nathan floated in the summon state for about 7 s, MP 100 -> 62, both penned enemies lost
  HP through the summon (5000 -> 4772 each). The log has `behaviour: nathan loaded`, no error, no "key must be" and
  no fail-closed line; the mod stayed on. Before this proxy, the same cast stopped the mod with "key must be a number
  from 0 to 3".
- Not checked: online; the summon's picture (the cast captures were not taken).
- State: game, pad and capture helper closed by their own PIDs; copy and kit removed (junctions unlinked first);
  install and the shared clone kit untouched; lock released.

## 2026-12-05 14:45-15:04 KST - Multi-instance Play G1-G4: own pads, audio devices, Start Instance 2-6, six in one room (5c150d91 + uncommitted pad focus mode; lock slot 28, coordinator 14, user OK via coordinator 14)
- Setup: copy `recomps\wrexxial\game_mi`, kit `work\mi_kit` (git archive HEAD + junctions; proxy rebuilt with the focus
  mode, md5 5f7839e7..., TLS 8, no new imports), pad-message-box on, no mnk, ViGEm X360 pads from `work/multi_instance/padd.py`,
  local room server, driver `work/gameport_check/mictl.py`.
- **Boot: PASS** (title at 60 FPS; log: pad 1, audio on the A50).
- **G3 PASS:** Mod Loader "Start Instance 2": own toml, lobby port 47663, game port remapped (bound 51484), pad 2, LG TV
  output, title " - Instance 2"; a second press refused ("instance 2 is running already").
- **G2 PASS:** peak meter: instance 1 only on the A50 (0.090), instance 2 only on the LG TV (0.110), nothing on the default device.
- **G1 PASS:** pad 1 START moved only instance 1; rooms 5J9T2W and J29G2X: instance 2 joined, both lists show both players.
- **G4 PASS:** six instances in one room: every screen listed all six; Finalize Team / Ready / Start the Game seen by all;
  all six entered the same chapter 1 stage with the same timer; player 1 walking right seen on instances 2 and 4.
  59-60 FPS on all six in the stage (`work/gameport_check/run_mi/shots/fps6.png`). Each about 716-749 MB working set
  (total 4.3 GB), CPU about 26% of 32 threads, GPU 46%, 3.4 GB VRAM (RTX 4090). Tiled shot:
  `work/gameport_check/run_mi/shots/six_in_one_stage_tiled.png`.
- Limits found: XInput has 4 pad slots (instances 4-6 share pad 4 with `HOD_PAD=4f`, read only while in front; SDL
  can't be steered per window); three players joining within 30 ms crashed a member (base game, XSessionJoin thread
  sub_827A51D0): joins go one at a time; a client given virtual address 10.66.0.10 was rejected by every non-host
  member (restarted at .13 it joined): room server / online layer, not the proxy.
- State: six games, pad daemon, kit Mod Loader and room server closed by their own PIDs; copy game_mi and kit kept for
  the harness; install untouched; lock released.

## 2026-12-05 15:04-15:20 KST - C2 rerun as shipped: hod.net.send from an input handler (74ab5790, lock slot 29, coordinator 14)
- Setup: the multi-instance harness (copy `recomps\wrexxial\game_mi`, kit `work\mi_kit`), its proxy swapped for a dev
  build of HEAD 74ab5790 for this check (restored afterwards). Play, then Start Instance 2 from the kit's Mod Loader, each
  with its own ViGEm pad (`work\multi_instance\padd.py`, 2 pads). The local room server, `--no-mnk`, pad-message-box on.
  `examples/script_features/debug_inspect` unchanged (its ping is sent from its `input` handler), with Debug on.
  Chapter 1 (no custom level: the check reads only log lines).

| Check | Result | Notes |
|---|---|---|
| C2 as shipped: `hod.net.send` from an `input` handler between two machines, `hod.debug.net` on both | **PASS** | Each Jump: `net send: name=ping value=65260 ... sent` on the presser, `net recv ... (local)` there and `net recv ... from=p9/p10 (remote)` plus `ping 65260 from player 32/33` on the other instance, both ways. No errors or "not sent" lines in either log. Before 74ab5790 every send logged "not sent (the game call can't be made now)" (slot 24) |

- State: both games, the pad daemon, the kit Mod Loader and the room server closed by their own PIDs; the example mod
  turned off in mi_kit, mi_kit's proxy restored, game_mi kept for the harness; lock released. Logs:
  `work\mp_sandbox\results\c2_shipped\`.

## 2026-12-05 15:09-15:20 KST - Dana's PRs 1-3 ported (4e25f62f): boot check + menu_labels look (lock slot 29b, coordinator 14)
- Setup: copy `recomps\wrexxial\game_dk`, kit `work\dk_kit` (git archive of 4e25f62f), the proxy built from a clean
  export of 4e25f62f (proxyrelease: clean). A test mod with only `menu_labels` (Alucard, character 2: rb "TEST RB
  HEADER", enchanted "TEST ENCH HEADER"), turned on with the kit's Mod Loader. `--no-mnk`, one ViGEm pad, pad-message-box
  on. Chapter 1 as Alucard.

| Check | Result | Notes |
|---|---|---|
| Boot with the ported proxy | **PASS** | `kinds: menu_labels on (2 labels from test-menu-labels; hodlabels 1)`; `features: on (menu-icons: 1 hook, boss-rules: 5 hooks; ... self-check passed)`; `rows of menu-icons: list header 823EAC40`; `game code: all 6 hooked functions are Wrexxial v0.6.0's`. The stage started and ran |
| menu_labels header in the equipment list | **not seen (test setup)** | Alucard's equipment lists don't include display slot 2 or 3: LB/RB skip his RB slot (Mist form is fixed), and his B list is "Hunter Skills". The header needs a character with an RB or Enchanted list page (a host character at seats 12-15, such as Nathan). Still owed |
| Card icon's Enchanted name on Defensive Gear (PR 1) | not run | Needs a `menu_icons` character. Owed |

- State: the game was closed and the pad daemon stopped, each by its own PID; `game_dk` and `dk_kit` were removed; the
  lock was released. PR 2 (`solid_box` "bottom") and PR 3 (`saved_equip`, `owned(nil)`, `cast_skill` facing) were
  compiled only, not tried in the game.

## 2026-12-05 15:13-15:21 KST - Build a character v2 leftovers: borrowed moves picture, stage end, remap, refusal, donors (bbd3eac6 proxy; lock slot 30, coordinator 14)
- Setup: copy `recomps\wrexxial\game_oi`, kit `work\oi_kit` (git archive of HEAD), the proxy built from an export of
  ce79adb2 (bbd3eac6 tools). Test mods `borrow-four.hodmod` (charparts-borrow-four, seat 13, Soma frame, Simon body:
  Simon 23 Up+X, Charlotte 23 RB, Yoko 23 Down+Jump, Axe Armor 23 forward twice) and its version 2 (a remap of donor
  23 to `borrow-simon-23`, the Yoko entry changed to `from: jonathan`). `--no-mnk`, one ViGEm pad, pad-message-box on.
  Stage 00_00. Kit, logs and screenshots: `work\open_issues_1205\v2\`.

| Check | Result | Notes |
|---|---|---|
| Simon's whip (Up+X) | **PASS** | slot 52, motion 187, ~0.34 s, back to idle; the whip pose shows on Simon's body (the earlier "picture" doubt was the zoomed-out view: RS zooms in) |
| Yoko's staff entered by its state | **PASS** | entered with nothing held (drv14 setst): motions 73/77, 0.31 s, back to idle |
| Yoko's staff on Down+Jump | **FAIL -> fixed 0de5e3f4** | her attack reads the held Down and turns into her crouch (state 7) after ~12 ms. The builder no longer offers Down+Jump for native moves |
| Charlotte (RB), Axe Armor (forward twice) | **FAIL -> fixed 0de5e3f4** | always refused: "dllCharlotte.dll loaded, but its code at 831B0000 is not template charlotte's". Both modules run the title update's code at other rvas; the proxy now accepts the TU2 code (re-check owed, Game Testing GT-1a) |
| Stage end and a second stage | **PASS** | START > Exit Game > title > Single Player > the stage again: the borrows are seated again with no module reload, Up+X works, no crash |
| Remap (v2 mod) | **PASS (installed)** | "1 remap(s) through the setState thunk"; its path didn't run (Simon's whip never asks for 23 again) |
| Refused borrow (Jonathan 23 on a Soma frame) | **PASS** | refused for the ctrl tail with a log line; its trigger returns to idle at once, no crash |
| Damage | not re-confirmed | the penned enemies were unreliable this run; the earlier v2 run saw 18 |
| Built character's bio text | **FAIL -> fixed 0de5e3f4** | the biography ("...on's looks.") was drawn at the screen's top left in the menus and the stage: the builder wrote it to text group 8 (the short name); the base banks hold it in group 7 |

- State: the game and the pad daemon closed by their own PIDs, `game_oi` and `oi_kit` removed, the lock released.
  The Survival layer was not run.

## 2026-12-05 15:30-15:34 KST - Multi-instance harness: boot + run 3 --case room (c2003585 + nav calibration; lock slot 29c, coordinator 14, user OK via coordinator 14)
- Setup: copy `recomps\wrexxial\game_mi`, kit `work\mi_kit` (proxy md5 5f7839e7...), pad-message-box on, `py -3.12 -I work\mi_harness.py`.
- **Boot: PASS** (title at 60 FPS, proxy option lines, `pad-message-box: on`).
- **`run 3 --case room`: PASS** (every step and check): host opened room F75SWW; instances 2 and 3 joined one at a time (server log showed 2, then 3
  members before the next start), all windows up; Finalize / Ready / Start; all three in the same chapter 1 stage at about 60 FPS (tiled shot
  `work\multi_instance\results\20261205-153011\shots\stage.png`); each `harmonyrecomp.log` shows the online connection, peers and direct links;
  peak meter captured per PID (0.19-0.20 each, default device); closed by PID (games, pad daemon, Mod Loader, room server).
- Found while calibrating (`work/multi_instance/nav.json`): the title eats the first input during "Loading..." (about 5 s after START): wait 7 s before the
  first menu input, else A opens Single Player. Quick Match joins in about 30 s. A killed instance leaves a stale client on the room server until its timeout.
- Not run in the game yet: cases `c1`, `c2`, `net_handler`, `c3`; 4-6 instances through the harness (G4 did six by hand).
- State: everything closed by its own PID; game_mi and mi_kit kept; lock released.

## 2026-12-05 15:36-16:06 KST - Join-drop repro: normal search vs vip-only search, 6 instances through the harness (lock slot 29d, coordinator 14, user OK via coordinator 14)
- Setup: copy `recomps\wrexxial\game_mi`, kit `work\mi_kit`, `py -3.12 -I work\mi_harness.py run 6 --case room --peak 0`,
  local room server, joins one at a time; drop finder `work\online_addr_1205\drops.py` (a member's XSessionJoin and
  XSessionLeave of the same remote within 100 ms). Write-up: `work\online_addr_1205\FINDINGS.md`; guest-code reading
  in `docs/research/LOCAL_COOP.md` 5.7.
| Run | Search | Joins (incl. retries) | Dropped by members | Results folder |
| --- | --- | --- | --- | --- |
| A | normal (`netplay_remote_port = 47658`: LAN broadcast reaches the host) | 6 | 1 (instance 3 at 10.66.0.3, refused by member 2) | `work\multi_instance\results\20261205-153520` |
| B | vip-only (`netplay_remote_port = 47699` in game_mi's toml) | 5 | 0 | `20261205-154304` |
| B2 | vip-only | 5 | 0 | `20261205-154922` |
| A2 | normal | 7 | 2 (instance 3 by member 2; instance 5 by members 2, 3, 4) | `20261205-155534` |
- **The address is not the cause (PASS):** run A dropped a player at 10.66.0.3, so ".10 rejected" was a one-off.
- **Normal search: 3 of 13 joins dropped.** The members join the newcomer and leave it again within 8 ms (the game's
  batch leave, guest sub_82787D30 loc_82788420 after sub_82784A58 fails). Every restart rejoined.
- **Vip-only search: 0 of 10 joins dropped (PASS).** Every joiner found the host at 10.66.0.1 and joined
  "session ... host 10.66.0.1". All game traffic went through the online layer (no native "first packet to
  192.168.50.113" lines). All six reached the same stage in both B runs.
- Workaround for one-PC multi-instance: `netplay_remote_port` set to a port no lobby listens on (47699), so the search
  goes only through the room server. Two clean runs against two runs with drops; not yet a fix in a tool.
- State: all games, pads, the kit Mod Loader and the room server closed by their own PIDs; game_mi toml restored to
  47658; install untouched; lock released.

## 2026-12-05 16:07-16:14 KST - Character roster online swap (829055ea), Game Testing batch GT-2a (coordinator 14 slot 32, user OK via coordinator 14)
- Setup: the multi-instance harness (`work\game_testing\gt_harness.py`: mi_harness with the batch's mods kept on from
  the first Play), copy `recomps\wrexxial\game_mi`, kit `work\mi_kit` with the batch proxy from a clean export of HEAD
  46e789da (contains 829055ea; md5 9df087cb..., proxyrelease clean; the kit's own 5f7839e7 restored afterwards). The six
  Soma-host roster characters `work\roster_dev\soma_set\charhost-ros1..6.hodmod` built in the kit (ros1-4 on seats
  12-15, ros5/ros6 benched 17/18). Two instances in one room (P1 host), both Soma, own ViGEm pads, `--no-mnk`,
  pad-message-box on. Game windows read with PrintWindow (`work\game_testing\winshot.py`), since a Windows Sandbox
  (another session's queued Steam tunnel test) covered the desktop.

| Check | Result | Notes |
|---|---|---|
| Boot of the batch proxy on both copies (also the shipped-proxy boot check for 74ab5790) | **PASS** | `roster: on (hodroster 1: 4 seated, 2 benched, 60 aliases)`, `table built: 18 records, 2 benched ones taken out`, `game code: all 50 hooked functions are Wrexxial v0.6.0's (title update 2)`, self-check passed, `pad-message-box: on` |
| 1 Swap seen on the other PC | **FAIL** | In the lobby (team finalized, Preparations > Change Characters) neither copy ever logs `roster: online: in a room`: the online read (kFnOnline 0x8243F6D0) is false there. P1's RB swapped seat 13 (`20000200-... -> 50000200-...`, ros2 -> ros5); P2 got nothing until Start the Game, when both logged `online: in a room` and P2 `online: seat 13: the room swapped it to 50000200-...`. P2 never applied it: at the stage's end both log `roster: online: off line`, and the apply only runs while online with no stage |
| 2 No bench, 3 occupied seat, 4 joiner | not run | Same cause (the lobby is "off line"); rerun after the owner's fix |

- State: games, pad daemon, kit Mod Loader and room server closed by their own PIDs; kit proxy restored; game_mi kept;
  lock released. Evidence: `work\game_testing\results\GT-2a\` (both hodproxy.log, shots). Sent to the roster owner
  (local_a84f96b9).

## 2026-12-05 16:18-16:38 KST - Steam tunnel on one PC with Windows Sandbox: first game test (Reserve 8, coordinator 14 queue after GT-2a, user OK via coordinator 14)
- Setup: host = the user's main Steam account, copy `recomps\wrexxial\game_st1` + kit `work\st_kit` (tools at HEAD
  c60ac2e8, proxy 46e789da md5 9df087cb); box = Windows Sandbox (`work\steam_sandbox\steam_box.wsb`) with the user's
  second Steam account, game at `C:\hod`, its own kit and Python from the share (`work/steam_sandbox/README.md`). The
  plain level (`mklevel_mp.py`) as chapter 12 on both. Both Soma, `--no-mnk`, one ViGEm pad each (XInput slot 0 on
  both). The Online button's Steam room (App 480, relay only) on both Mod Loaders. The box was driven with `wsb exec`
  and its agent: no click by the user was needed. Two launches (run 1, run 2).

| Check | Result | Notes |
|---|---|---|
| Room: Host on the main account, Join by code on the second | **PASS** | Rooms 031G0-0162-CPPF and 031G0-0163-HMZB; the box got 127.66.0.2; each player list shows the other with route relay, ping 8-10 ms, link ok, loss 0, quality 100 |
| Settings written at launch | **PASS** | `netplay_enabled = true`, `netplay_server = ""`, `netplay_ip` 127.66.0.1 / .2, `netplay_peers` the other five |
| The game's Search finds the host's team through the tunnel | **PASS** (with the box's LAN path blocked) | Run 1's first Quick Match joined over the sandbox's Hyper-V switch, not the tunnel: host log "first packet to 172.18.84.155:49000", bridge 2 packets each way. With the box game's LAN traffic blocked (box firewall only, `box\block_lan.ps1`) that team broke ("The team has been disbanded") and the next Quick Match joined through the tunnel: "first packet to 127.66.0.2:49000". Run 2 (block kept) joined through the tunnel at once |
| One room, one stage | **PASS** | Both games in chapter 12 with both players; positions the same on both screens |
| A hit seen on both sides | **PASS** | The box's player attacked the zombie: the host's screen shows it standing, the hit flash, then collapsed (`results\hz_x1-3.png`); on the box it is gone afterwards (`bz_x3.png`) |
| 60 FPS | **PASS** | Host 60, box 60-61 (F2 counter) in the menus and the stage (the box on vGPU) |
| Tunnel heartbeat and ping | **PASS** | Online state on both sides through both runs: ping 8-13 ms, link ok, 0 % loss, quality 100; bridge about 3,000 packets each way, none too big, none dropped on the host while both played. No heartbeat lines in the logs: they are written only when a link changes state, and none did |
| Clean leave | **PASS** | Run 1, the box's Mod Loader Leave: the box went idle at once and stopped its bridge; the host's player list dropped it and the host's game took P2 out of the stage and went on (60 FPS, no crash; its bridge then counted 466 dropped packets addressed to the player who left). Run 2, Exit Game in the box's stage (the pad answered the runtime's message box, pad-message-box on): the box went to its title, P2 left the host's stage. Closing each game: each Mod Loader said "the game was closed: left the room and put your online settings back"; both settings files back to `netplay_enabled = false`, the backup files gone |

- **Found: the game's own LAN search bypasses the tunnel when both PCs share a network** (MAJOR for one-PC and LAN
  tests; players on different internet connections are not affected). Its broadcast reached the box over the
  Hyper-V switch and the game then sent its traffic to the box's real address. Spec section 4.4 already says the
  search also goes out on the real LAN. Tests must block the box's LAN path (`block_lan.ps1`).
- **Found: a non-Latin Steam name shows blank on the game's gamer cards.** The host account's name is in CJK
  characters; `netplay_name` took it and the game's font has no glyphs for it. The Latin name on the box showed.
- **Found: the Online state gives the other players' stand-in address as empty** (only the player's own is filled).
- **Kit note: pad-message-box was off in run 1.** The kit's Python 3.12 has no `pefile`, so the Mod Loader marked the
  code mod "incompatible" ("can't read the game's exe") and the start said nothing about it. Run 2 used the repo's
  `.venv` on the host and `pefile` in the box's Python: "pad-message-box: on" in both `hodproxy.log` files.
- Also: the box's Windows Firewall asked about harmonyrecomp (left unanswered; the tunnel uses loopback only), and
  mouse or key input sent through `wsb exec` did not reach the box's game.
- State: games, pads, both Mod Loaders and the box agent closed by their own PIDs; `game_st1` and `st_kit` removed;
  install untouched (dxgi.dll md5 7115cec9); lock released. The Windows Sandbox stays open with Steam signed in, its
  game at `C:\hod` and the LAN block in place. Evidence: `work\steam_sandbox\results\` (shots, both Mod Loader
  logs, both hodproxy and game logs).

## 2026-12-05 16:39-16:45 KST - Character roster online swap rerun after fix 18935369, Game Testing batch GT-2a (coordinator 14 slot 32, user OK via coordinator 14)
- Setup as the 16:07 run (harness via `work\game_testing\gt_harness.py`, copy `game_mi`, kit `mi_kit` with ros1-6 built,
  two instances in one room, P1 host, own ViGEm pads, `--no-mnk`, pad-message-box on), with the owner's DLL
  `work\roster_dev\out\online_proxy_head2\dxgi.dll` (clean export of 18935369, md5 dcfe0d4b) on both; the kit's own
  proxy restored afterwards. One launch.

| Check | Result | Notes |
|---|---|---|
| Lobby online | **PASS** | Both log `roster: online: in a room: swaps are told to it (2 members)` in the lobby before any stage; `off line (1 members)` on P1 and `off line (0 members)` on P2 when P2 left the team; `in a room (2 members)` on both again when P2 rejoined; no off line at stage start |
| 1 Swap seen | **PASS** | P1 RB on seat 12: P1 `seat 12: 10000200-... -> 50000200-...` (ros1 -> ros5); P2 at once `online: seat 12: the room swapped it to 50000200-...` and, on opening Character Select, `seat 12: 10000200-... -> 50000200-...`. P2 picking seat 12 got "Already taken". Stage with P1 on seat 12: both alive, P2's screen shows both players |
| 3 Occupied seat | **PASS** (main path) | P2 picked and confirmed seat 14 (ros3); P1 RB on seat 14: `seat 14: another player in the room is on it: no swap`, no seat 14 swap line on either copy |
| 4 Joiner | **PASS** | P2 left; P1 alone (off line) RB on seat 15: `seat 15: 40000200-... -> 60000200-...` (local). P2 rejoined by Quick Match: right after `in a room (2 members)` P2 logs `online: seat 15: the room swapped it to 60000200-...`, and at Character Select `seat 15: 40000200-... -> 60000200-...` |
| 2 No bench | **not run** | Needs instance 2 without ros5: Start Instance reuses Play's mods and shares the player's DLC folder, so one PC can't give the two instances different sets. Asked the owner for a way |

- No `message from member ... dropped` line in either log. State: games, pad daemon, kit Mod Loader and room server
  closed by their own PIDs; kit proxy restored (5f7839e7); game_mi kept; lock moved to GT-1a. Evidence:
  `work\game_testing\results\GT-2a_rerun\`.

## 2026-12-05 16:46-17:12 KST - Game Testing batch GT-1a: single player (Dana PRs D1-D4, v2 borrowed moves, bio text, Order of Shadows) in one launch (user OK via coordinator 14)
- Setup: copy `recomps\wrexxial\game_gt` and kit `work\gt_kit` (tools from HEAD 19ae77a6 by `git archive`), batch proxy
  `work\game_testing\proxy_46e789da\dxgi.dll` (md5 9df087cb, built from 46e789da, proxyrelease clean), one ViGEm pad,
  `--no-mnk`, pad-message-box on. Test level = `work\mp_sandbox\mklevel_mp.py` (walls and a flat floor, one zombie in a
  pen), installed as chapter 12 "GT-1a test". Mods on together: d1_labels, d3_solid, d4_saved (`work\dana_prs_1205\gt1a`),
  Dana's Nathan v11 (CotM ROM), charparts-borrow-three (`work\open_issues_1205\v2`), vlad_bio_check, and the OoS check
  split in three (`mk_oos_split.py`: example-oos-art, example-oos-icons, zz-oos-check), because the owner's
  zz-oos-test mixes a package with file overlays, which HEAD refuses (a360a897). Boot: 64 hooks, self-check passed.
  Seats: Borrow Three 12, Vlad 13, Nathan 14.

| Check | Result | Notes |
|---|---|---|
| D1 menu labels | **PASS** | Nathan's RB list header "TEST RB HEADER" and Enchanted list "TEST ENCH HEADER", on opening and after LB/RB page turns; the B list ("Hunter Skills") and Soma's "Enchantment Soul" keep their own headers; log `kinds: menu_labels on (8 labels from test-gt1a-d1-labels; hodlabels 1)` |
| D2 Enchanted row | **PASS** (Nathan) / Soma not checkable | Defensive Gear's right column shows the card icon and "Salamander" (later "Serpent") on the Enchanted row; the Offensive Gear column is unchanged. Soma owns no enchantment soul in this save (empty list), so his row is blank as expected; his soul-name half was not checked |
| D4a saved_equip from menus | **PASS with a delay** | Before any stage, `D4 menu character 1..16 slots ...` lines with `owned(nil, slot 0)` 1+ (nil for empty seats 15-16). A Knife equipped on Nathan's →B changed the save model at once (guest memory slot 10 1554 -> 1551), but the D4 line came only minutes later (346 s): the script scans every 30 "menu" events, and the menu event is far rarer than once a frame, so "within about 1 s" is not met. `stage_start` lines match the stage (Pluto 1761 / Serpent 1743 in slots 12/13) |
| D3 solid_box | **PASS** (shapes) / **finding** (walking) | Full: `cell code 3`, player y 683.5 on row 704; bottom: `cell code 51`, y 675.5 on row 688 (8 px lower than full in the same row); `9 made, 3 refused (not empty)`. Standing on a 3-cell bottom row (body y 712), the player could not walk off either side: x stayed at 49.5 for 1.5 s of walking each way, freed when the 10 s cells expired. Walking into a bottom row from the floor was not set up |
| D4b Pluto + Serpent facing | **not confirmed** | Pluto + Serpent equipped (save model), DSS on (Nathan's DSS colour). Knife (→B) and Axe (↑B) thrown facing right and left: the native sub-weapon goes the way he faces, but no second DSS object was visible in any throw, so the fix could not be judged. Bible throws (orbiting) unclear. Owner to say how to see the second shot |
| v2 borrow lines | **PASS** | `borrow: seat 12: simon state 23 in slot 52`, `charlotte ... slot 51`, `axearmor ... slot 50`; Charlotte's and Axe Armor's DLLs load as "TU2 code", Simon's from DLC00 (plain code); no "is not template" refusal |
| v2 moves enter | **PASS** Simon, Charlotte / **FAIL?** Axe Armor | Up+X -> state 52 and RB -> state 51 every time, back to idle in ~0.35 s, no crash. Forward tapped twice: the first try walks; when state 50 is entered it lasts 11-20 ms and walking (2) takes over, so no Axe Armor swing plays |
| v2 damage | Simon **PASS**; Charlotte, Axe Armor not confirmed | Pinned enemies take no hits (plain X neither, same as slot 30). On the free pen zombie Simon's move hit (5000 -> 4990, sparks). The zombie dives and re-emerges next to the player, so later strikes, plain X included, mostly found it unhittable; Charlotte's and Axe Armor's moves never landed in reach |
| Bio text (v2 and Vlad) | **PASS** | Vlad: top-left card and Main Menu heading "Vlad"; "Built from parts: Jonathan's moves, Alucard's looks." only in Character Select's description page. Title, menus and stage top-left show nothing beyond the normal HUD (Borrow Three too) |
| OoS sub-weapon icon | **PASS** | Jonathan's Knife row shows the OoS item icon (cell 94) instead of the stock dagger |
| OoS file: bank | **PASS** (log) | `oos-check VX_ZZOOS_01 true` at t=915 and t=1915; the peak meter can't single it out because the stage music plays the whole time (0.10-0.15 steady) |
| OoS package bank / Desmond | **not checkable** | The shipped example `oos_art` package fails to install: "rom-sprite also made data/oos/c_desm.col, data/oos/f_desmd.csr, which the package does not take", so `behaviour-art: no art (data/oos/p_desmd.opd is not there)` and VX_OOSTHEME_01 "in no loaded sound bank" (`false`). Example finding for its owner |

- State: game (PID 3456) and pad daemon closed by PID; `gt1a.py remove` deleted game_gt and gt_kit; install untouched.
  Evidence: `work\game_testing\results\GT-1a\` (shots t0-t52, `hodproxy.log`, `drv\` timelines and sheets).

## 2026-12-05 17:14-17:20 KST - Mod Loader Start Instance 2-6 with room-server-only search (eb54f41e), Game Testing batch GT-2d (user OK via coordinator 14)
- Harness `work\game_testing\gt_harness.py run 6 --case room` with `GT_NO_SEARCH_ONLY=1` (the harness's own 47699
  setting off, so only the Mod Loader's `instances.py` sets the search port), copy `game_mi`, kit `mi_kit` with tools
  refreshed to HEAD 4ef9bc1e, kit proxy 5f7839e7, own pads, `--no-mnk`, pad-message-box on. The player's toml was set
  back to `netplay_remote_port = 47658` before the run (the GT-2a run had left 47699). One launch of 6.

| Check | Result | Notes |
|---|---|---|
| Instance tomls | **PASS** | After Start Instance, `loader_data\instances\2..6\harmonyrecomp.toml` each have `netplay_remote_port = 47662` (ports 47663-47667); before the run they had 47699 |
| Player's toml untouched | **PASS** | game_mi's toml `netplay_port = 47658`, `netplay_remote_port = 47658` before and after |
| Joins | **PASS** | 5 of 5 joins on the first try (no retry, no WARN); room server 6 members; all 6 in one stage; online/peer/pad-message-box checks PASS; peak meter 0.17-0.19 on all |
| Drops / path | **PASS** | `work\online_addr_1205\drops.py --since 17:13`: drops 0 on every instance, no LAN first-sends; each joiner's `XSessionCreate ... join session` reads `host 10.66.0.1` (baseline: 3/13 dropped with the LAN search, 0/10 with the harness's 47699) |

- State: games, pad daemon, kit Mod Loader and room server stopped by the harness by PID; game_mi kept. Evidence:
  `work\multi_instance\results\20261205-171355\`, `work\game_testing\results\GT-2d\` (harness log, tomls before/after).

## 2026-12-05 17:24-17:40 KST - Steam tunnel re-run (19ae77a6) + local guest (a02a5482) with Windows Sandbox, Game Testing batch ST (user OK via coordinator 14)
- Setup: `work\steam_sandbox\stage.py` host/level/box from HEAD 440e3a10: host copy `recomps\wrexxial\game_st1`, kit
  `work\st_kit`, plain test level as chapter 12, Windows Sandbox (second Steam account ArashiKishuuGF) with its own copy;
  the old LAN block rules removed first (no HoD firewall rule left, no `block_lan.ps1`). `--no-mnk`, ViGEm pads (host
  pad 1, box pad, and for ST2 a second host pad on XInput slot 1 via `work\game_testing\st_pad2.py`), pad-message-box on.
  For ST2 the kit's `loader_data\instances.json` had `own_pads: true` (instance 1 reads slot 0, instance 2 slot 1).
  Two launches on the host (ST, then ST2 with own pads), plus instance 2.

| Check | Result | Notes |
|---|---|---|
| ST 1: Quick Match through the tunnel, LAN not reachable | **PASS** | Room 031G0-0166-F57Y. The box joined the host's team at once; host log `first packet to 127.66.0.2:49000`, box `first packet to 127.66.0.1:49000`; no 172.x address in either log |
| ST 2: names | **PASS** (host side) | Host's gamer card reads "Player 1"; box "ArashiKishuuGF" |
| ST 3: both lists | **PASS** | `/api/online/state` on both sides: two rows, addresses .1 and .2 |
| ST tomls | **PASS** | Host: name "Player 1", ip 127.66.0.1, peers .2-.6, `netplay_remote_port = 47662`; box: ArashiKishuuGF, .2, remote 47662 |
| ST stage | **PASS** | Chapter 12, 60 FPS on both, positions the same; the box player's hit and the zombie's collapse seen on the host. Bridge host out 1122 / in 1168 / dropped 0, box out 1171 / in 1125 / dropped 8; local 0, unknown_source 0 |
| ST 5: clean end | **PASS** | Closing each game put its toml back (`netplay_enabled = false`, name "") with "left the room and put your online settings back". Minor: when the host's game closed, the box Mod Loader stayed "playing" with only itself listed and the box game went on alone |
| ST 4: pefile alert | not run | Optional |
| ST2 1: three players in one stage | **PASS** | Room 031G0-0166-F6JF. Host instance 1 created the team (chapter 12); the box and `POST /api/online/guest` instance 2 ("Player 1 2", 127.66.0.3) joined by Quick Match; Finalize, Ready x3, Start: three players and three HUD portraits on all three screens; positions the same on all three after moving each player |
| ST2 instance 2 setup | **PASS** | `loader_data\instances\2\harmonyrecomp.toml`: ip 127.66.0.3, port 47663, server "", peers .1/.2/.4/.5/.6, remote 47662; hodproxy.log `gameport: game socket port 49000 bound as 49132`; both lists show three rows with the guest at .3 and the host's `guests: [2]` |
| ST2 2: logs and bridge | **PASS** | Instance 2's log (`harmonyrecomp.log`, not hodproxy.log): first packets to 127.66.0.1:49000 and 127.66.0.2:49000; host to .2 and .3; box to .1 and .3; no 172.x in any of the three. Host bridge `local` 35 in the menu -> 3227 in the stage, unknown_source 0 |
| ST2 3: hits and FPS | **PASS** | Each player's attack (Soma's swing) seen on the other two screens; 60 FPS on all three. The zombie's place differed a little between screens in captures taken up to ~0.5 s apart |
| ST2 4: close and re-add | **PASS** | Instance 2 killed at 17:35:04: by +5 s its row left the host list (`guests: []`) and the box list; host and box kept playing. `POST /api/online/guest` again: slot 2 at 127.66.0.3 again, new window; after the host left the stage and made a new team, it rejoined by Quick Match on the first try. `vips:` is lobby data, not shown in the API or logs, so the slot was judged by the lists and the re-add |
| ST2 5: clean end | **PASS** | All three games closed: both Mod Loaders "the game was closed: left the room and put your online settings back"; host and box tomls `netplay_enabled = false`, name "" |

- Input note: twice a press after START on the title was lost, so a copy landed in Single Player's Character Select
  (backed out and redone; a 4.5 s wait after START avoids it). Exit Game from a co-op stage takes the host to the title,
  and the box went on alone in the stage.
- State: host games, both host pads, both Mod Loaders, box game and box agent closed by PID; `stage.py remove` deleted
  game_st1, st_kit and the share; Windows Sandbox left open; install untouched. Evidence:
  `work\game_testing\results\ST\` (shots, states, tomls, instance 2 / host / box logs).

## 2026-12-05 17:50-18:19 KST - Game Testing batch GT-1b: single player (generic proxy, Dana D3b/D4a/D4b, Order of Shadows, v2 borrow-hit) (user OK via coordinator 14)
- Setup: copy `recomps\wrexxial\game_gt`, kit `work\gt_kit` (tools from HEAD 8d8df416 by `git archive`), batch proxy
  `work\game_testing\proxy_8d8df416\dxgi.dll` (md5 62e7b3fe52424b4524ede5d13c3f9753, built from 8d8df416: has 53d3bc5d
  and b548a69e; proxyrelease clean), one ViGEm pad, `--no-mnk`, pad-message-box on. Mods on together: Enhanced Level
  Editor Features (collision-shapes), example-oos-art, example-oos-icons, zz-oos-test (owner's three, .jar read only),
  Dana's d3_solid, d4_saved, d4b_cast_dir (`work\dana_prs_1205\gt1a`), open issues' borrow-hit (seat 13). Test level
  `work\game_testing\mklevel_gt1b.py`: flat floor and walls, the half and quarter blocks drawn with the
  `custom:collision_shapes` tiles, HIDE and AUTO warp mirrors, a skeleton pen. Two launches (the first level had the pen
  between the start and the blocks; the second level fixed that), plus one Level Editor Play launch.
- M5 (music pack loop) was not run: it already passed on 2026-11-30 (see that entry).

| Check | Result | Notes |
|---|---|---|
| PG 1 boot | **PASS** | No "legacy switch" line; `modules: extra lists: hodplayermodule dlltest12, hodplayermodule dlltest12-15, hodshotmodules 2, hodshotmodules 3, hodshotpool 32`; self-check passed; all 62 hooked functions are v0.6.0's |
| PG 2 half/quarter blocks (Mod Loader start) | **PASS** | `kinds: collision_shapes on (6 shapes, 2 stage tables ...)` and `(stage stage21_00: 6 shapes from collision-shapes)`. Half block (0x11): the player stands on it at y 720 and walks off at x ~662, about 7 px sooner than a full cell would allow. Quarter block (0x15): from the floor it is an 8 px wall on both sides (stops at x ~697-702 and 720; no step up); one landing on it stood at y 728, 8 px below a full cell. The other landings fell short or overshot |
| PG 3 mirrors (Mod Loader start) | **PASS** / **finding** | `kinds: gimmick_tags on (4 tags from collision-shapes)`. HIDE pair (x 900 <-> 1150): neither mirror drawn; the "Enter mirror" prompt shows and RT warps 902 -> 1150. AUTO (x 1400 -> 1800, one way): touching it warps 1401 -> 1802 with no prompt. **But the AUTO entry mirror is drawn** (Behaviour "hidden, automatic"; its far end is a normal inactive mirror) |
| PG 4 Editor Play | **PASS** (same finding) | Play from the kit's editor (export as `__playtest__`, package 31, `/api/play?...&collision=1`): `kinds: collision_shapes on (stage stage31_99: 6 shapes ...)`, gimmick_tags on; half block passed over / quarter block stops walking at x 696; hidden mirror RT 900 -> 1150; AUTO 1401 -> 1800 on touch; the AUTO entry mirror is drawn here too |
| PG 5 CotM enemies | moved to GT-1c | Needs the Catacombs kit |
| DN2 boot | **PASS** | Behaviour rows include `cell read (solid_box bottom) 823C31D8`; `features: on (... self-check passed)` |
| D4a saved_equip | **PASS** | B slot Knife -> Axe in Offensive Gear, one cursor move: the new `D4 menu 1 character 3 slots ... 1552 ...` line came right after (slot 9 1551 -> 1552), within seconds (GT-1a: 346 s) |
| D4b cast direction | **likely PASS** (by eye) / **script finding** | `D4b native sub-weapon cast, index 0` logged. RS needs the game window in front (`hod.key` reads only then; brought it to the front). Each RS gives `D4b dir 1 / dir -1 / default dir handle true x0 nil`: `hod.get(h, "x")` is nil on the cast frame, so the script watches nothing and prints no verdict. Frame bursts: facing right, one knife goes left and two go right; facing left, the left knives hit the wall and one goes right. Overlapping knives can't be counted for sure. RS also toggles the game's camera zoom |
| D3b walk along a bottom row | **PASS** | `D3 made bottom cells 3 at x0 512 y0 704`, `cell code 51`; standing at y 712 (8 px lower than full, y 704) he walks right off the end (x 540 -> 564, falls at ~573) and left off the other end (612 -> 595, falls to the floor). GT-1a: stuck at x 49.5 |
| D3b sides | **FAIL** | Same sequence on a full row and a bottom row (cells x 512-560, y 704): from the floor the full row stops him at x 564, he walks back out, and a jump into its side is stopped (falls at x ~566). The bottom row lets him 9-11 px further in (x 555), then he is stuck (R 400 doesn't move him), and a jump pops him through it at 16 px per frame (x 552 -> 536 -> 520 at feet y 722-714, inside the solid band) onto its top. Head bump not set up |
| OoS (b) package bank | **PASS** | `oos-check package bank true`; VX_OOSTHEME_01 true at 300 and 1300; VX_ZZOOS_01 true at 800 and 1800 |
| OoS (a) Desmond frames | **FAIL** | The package installs now (HoDGameMod_63 holds `data/oos/p_desmd.opd`), but the boot logs `behaviour-art: no art (data/oos/p_desmd.opd is not there): nothing is drawn`, no `sprite ready`, nothing above the player |
| OoS sub-weapon icon | **PASS** | Jonathan's Knife row shows the round OoS icon, not the stock dagger |
| V3 borrow lines | **PASS** | `borrow: seat 13: charlotte state 23 in slot 52` and `axearmor state 23 in slot 51`, both "TU2 code", factories ran; no "is not template" |
| V3 moves enter | **PASS** | Up+X -> state 52, RB -> state 51, back to idle in ~0.3 s each time, no crash |
| V3 damage | **FAIL** | Free skeleton (HP 12) in the pen: plain X hits (12 -> 3). Up+X x5 and RB x3 from 16-29 px, facing it: HP stays 3, no spark. Up close, Up+X draws an axe swing (Axe Armor-like art) through the skeleton; RB shows a short pose with no visible attack. Note: Up+X (slot 52 = Charlotte's state) drawing an axe looks swapped |

- Harness notes: player and enemy x in a project file are doubled (bit 0 = facing), so the first level's skeleton
  stood at x 372, outside its pen. Writing the player's x (body+328) or an enemy's +0x98 doesn't stick (the game
  restores them), so the HP checks use the skeleton's own HP.
- State: games (PIDs 17520, 32096, 30208), editor server and pad daemon closed by PID; `gt1b.py remove` deleted
  game_gt and gt_kit; install untouched. Evidence: `work\game_testing\results\GT-1b\` (shots, drv logs, three
  hodproxy logs).

## 2026-12-05 18:22-18:38 KST - Steam tunnel: the room's host leaves mid-game, slot table (8d8df416), Game Testing batch ST6 with Windows Sandbox (user OK via coordinator 14)
- Setup: `work\steam_sandbox\stage.py` host/level/box from HEAD a470f627 (has 8d8df416): host copy
  `recomps\wrexxial\game_st1`, kit `work\st_kit`, the plain two-player level as chapter 12, Windows Sandbox (second Steam
  account) with its own copy; `--no-mnk`, ViGEm pads (host pad, box pad, and a second box pad for the local guest),
  pad-message-box on; box `loader_data\instances.json` `own_pads: true`. Three host launches (case 1, case 2, case 1
  again with timing), box instance 1 four times, box instance 2 once.
- Harness: instance 2 can't start from the Sandbox's mapped folder (`instance 2 was not started: the DLC link for
  instance 2 could not be made: Access is denied.`: no junctions in `C:\share`), so for case 2 the box Mod Loader ran
  from a local copy `C:\kit` (`box\mllocal.py`; its stdout UTF-8). Not a product issue for players (their kit is on a
  normal disk). The box agent got a second pad (`set2`/`reset2`), `games`, `kill_pid`, `focus_pid`; `ctl.py pad 3`.

| Check | Result | Notes |
|---|---|---|
| 1: host + box playing, host closes its game | **PASS** | Room 031G0-016B-1XQ5 (rerun with timing; first run 031G0-016A-6PBF the same). Host game ended by PID; 0.9 s later the box state went `idle` with "the room's host (<host name>) left and nobody else is in the room, so you left it too: your game plays on alone, and your online settings go back when you close it", slots and players empty. The box game kept playing alone (moved, host's portrait gone). Closing the box game: box toml `netplay_enabled = false` again |
| 2: host + box + local guest on the box, host closes its game | **PASS** | Room 031G0-016A-6QZC, three players in chapter 12 (host, box, box guest "ArashiKishuuG 2" at 127.66.0.3). Host game ended by PID; at +0.5 s the box became the players' host, at +0.9 s the box stayed `playing` with "the room's host (<host name>) left the room; you hold it now (the game picks its team's new host itself)", slots .2 and .3 (instance 2), `guests: [2]`. Both box windows show the other one's portrait; the guest's walk shows on the box's screen. Closing both box games: "the game was closed: left the room and put your online settings back", toml back |
| 3: slot table in the log and the state | **PASS** | Both Mod Loader logs: `room slots: 127.66.0.1 <host>`, then `..., 127.66.0.2 ArashiKishuuGF`, then `..., 127.66.0.3 ArashiKishuuGF (local guest 2)`, once per table change (not per tick); after the host left, `room slots: 127.66.0.2 ArashiKishuuGF`. `/api/online/state` `slots` on host and box: (1, .1, host, 1), (2, .2, box, 1), (3, .3, box, 2), the same as the log |
| finding: log line crashes on a non-ASCII name | **FAIL (minor)** | Box Mod Loader started by the agent (`python -I`, stdout to a file, Windows code page cp1252): each `room slots` line with the host's CJK Steam name raised `[online] tick: UnicodeEncodeError: 'charmap' codec can't encode characters ...` (10 times), so that tick's refresh stopped at the log call (`allow_peers`, share round and bridge tables after it were skipped for that tick; not checked whether a later tick redoes them). The table itself, the leave and case 1 still worked. A player's Mod Loader with stdout to a cp1252 console/file and a non-ASCII friend name hits the same. Owner: Steam tunnel (log writes need `errors="replace"` or UTF-8 stdout) |
| note: failed guest starts flap the slot table | note | The four refused `POST /api/online/guest` (junction error) each gave the guest a slot that was dropped again (host log lines 88-95: .3 added/removed four times). Harmless; the table settles |
| note: box message after its game closes | note | After case 1 the box keeps showing the "...so you left it too..." text when its game closes (the toml is put back; the message doesn't say so). Wording only |

- State: host game, host pad, both Mod Loaders, box games (by PID), box Mod Loader (by PID) and box agent closed; box
  `C:\kit` deleted; `stage.py remove` deleted game_st1, st_kit and the share's staged folders; Windows Sandbox left open
  (Steam signed in); install untouched. Evidence: `work\game_testing\results\ST6\` (shots, state JSONs, both Mod Loader
  logs, box toml).

## 2026-12-05 18:44-19:40 KST - Multi-instance batch GT-2b: music zones, patrol paths, collision blocks, Charlotte kick, borrowed moves online (batch proxy 8d8df416; user OK via coordinator 14)
- Setup: `work\game_testing\gt_harness.py run 2 --case gt_up --no-stage --keep-up` (copy `recomps\wrexxial\game_mi`, kit
  `work\mi_kit` refreshed to HEAD, proxy `proxy_8d8df416` md5 62e7b3fe in the kit and the copy), mods on in both instances:
  collision-shapes, music-zones, charlotte-triple-jump, charlotte-jump-kick, charparts-borrow-three (borrow-three.hodmod),
  pad-message-box ("5 of 5 mods loaded", `collshapes: on`, `kinds: boss_rules on (... 2 gate rows)`, `enemy_paths on`
  in both logs). `--no-mnk`, two ViGEm pads. Test level `mklevel_gt2b.py` installed as chapter 13 (plain floor, no
  background, collision cells drawn with `custom:collision_shapes` tiles): player starts x 230-290, music zones A x 600-800
  BGM_1_B1 and B x 850-1050 BGM_DLC01_05, skeleton on path 1 (x 1250-1450) and axe knight on path 2 (x 1500-1650), control
  skeleton x 1860, blocks 0x11-0x16 at x 1696-1792, two zombies in pens + switch + door at x 2080-2340. Inst 1 = Borrow
  Three (seat 13), inst 2 = Charlotte. Two stage runs (the first had the door at x 352 and shut every other check off).
- **New harness fact, the online chapter pick** (`run_gt2b\NAV_NOTES.md`): the host chooses the chapter in the Create
  Team form (Chapter row, a custom chapter shows by its number: `Chapter 13 / GT-2b online test` in both lobbies and the
  guest's Quick Match follows it); disband + create again to change it. The row steps +2 per tap at times (1 -> 11 with
  5 taps), so read the shot. Mod host characters (Borrow Three) are at the END of the Character Select list (Up from
  Soma); Charlotte is 6 Downs from Soma. B returns to the lobby's left column (Left does nothing).

| Check | Result | Notes |
|---|---|---|
| 296.5 music zones online (check 5) | **PASS** | Inst 2 walked right from x 230: its log `music switched to BGM_1_B1 (track 3)` at zone A, then `BGM_DLC01_05 (track 39)` at B. Inst 1 stood at the start: **no** `music switched` line. No script error. |
| 277 host drives patrol paths | **PASS (screens)** | Four screen pairs of both windows (`p_c.png`): the skeleton turns between the same two points and the axe knight stays on its stretch on both screens, the control skeleton stands still on both. Exact simultaneity can't be read from sequential shots (about 1 s apart). Both logs: `recorded on path 1`; the guest logs `online role guest (scripted enemies: following the host's positions)` and `a ya_skl walks its path` too (that line is only the integrate hook's first-use line). |
| 230 collision blocks online | **PASS (partial)** | Both screens show the same six blocks at the same cells; Charlotte (inst 2) walked to them, stopped at the first block face and jumped past them; on inst 1 she is at the same spot. Not isolated: her standing ON a block top (my jumps went past). The "only one machine has the mod" half is not testable on one PC. |
| V2o borrowed moves online | **PASS (weak)** | Inst 1 (Borrow Three) did Up+X, RB, forward-forward: all three poses show on the host and in inst 2's off-screen player frame (`v_c.png`); logs have the three `borrow: seat 13 ... state 23 in slot 52/51/50` lines on both; no crash/desync/drop for the run. Damage is a known no-op (V3). |
| CM6 Charlotte kick | **NOT JUDGED** | Inst 2's Charlotte did double jump + Down+Jump three times (can_kick thunk logged on both: `can_kick: ctrl vtable ... -> thunk`), but she stood in the axe knight's range (HP 40/300) and the pose wasn't caught in a shot; the reverse direction needs Charlotte on inst 1 (a second launch). |
| 270 group door online | **NOT DONE** | Pens moved to the far right (x 2080-2340). In the first stage the Borrow Three host's hits did 7 damage a time and the zombies burrow, so kills can't be judged by screenshot (user note: the zombie vanishes); the door never opened and no `enemy switch group 1 fires` line came. Needs a different method (read enemy HP from guest memory per PID, or a sturdier melee enemy) and a stronger attacker. |
| SK strike keys 0-127 (Nathan v11) | **NOT RUN** | Nathan is built in `mi_kit` (extract + clone host done, caches kept) but borrow-three also claims seat 13, so Nathan needs its own launch (`gt2b.py mods B`). |
| GT-2a case 2 (no bench) | **NOT RUN** | Needs its own HOD_FEATURE_DATA for instance 2 and a launch of its own. |

Files: `work\game_testing\results\GT-2b\` (`run1\`, `run2\` both instances' hodproxy.log, shots), tools `gt2b.py`, `mklevel_gt2b.py`.
Closed: both game instances, pad daemon, kit Mod Loader, room server by PID (`mi_harness.py stop`). Install untouched; `mi_kit` keeps
the 8d8df416 proxy, chapters 12 and 13 and mod set A on.

## GT-2c multi-instance batch: Survival arena S1 + Catacombs cotm-enemies online (2026-12-05, Game Testing runner 3)

Kit work/mi_kit (HEAD tools 4ef9bc1e, proxy 8d8df416 md5 62e7b3fe), copy game_mi, 2 instances, mods pad-message-box, survival-arena, cotm-enemies (tools/dana_mods copy, CotM ROM from work/cotm_rom; ten enemy modules built first). Evidence: `work/game_testing/run_gt2c/` (cata/, surv/).
- **S1 Survival arena: FAIL.** Arena chapter installed (chapter 14, "Survival check"), survival-arena mod on, Mod Loader running, Survival Mode > Create a Team > finalize/ready/start on 2 instances (guest joined the Survival room via Quick Match). The stage that loads is the game's own Survival castle map (timer 2:37, screenshots surv/g1.png), not the flat arena. The Mod Loader reports `survival_arenas.plays = stage22_00` but `hodmod_session` for survival-arena is `failed: this game's Survival stage loading is not the one this mod was made for: nothing was changed` (surv/ml_state.json). So pass items 1-3 (arena with pen, items, timer on arena) not met; item 4 trivially true (nothing swapped); item 5 not met. Not a crash: Survival starts and runs on both instances. Owner: open issues (local_2ca4ff9a), sweep S1.
- **Catacombs "The Moonlight Within" (chapter 12) online, cotm-enemies:** both instances load the stage from a custom chapter pick (Create Team Chapter row 12; Quick Match guest follows). **285 PASS**: host log `behaviour: online role host (scripted enemies: this machine sends their positions)`, guest log `online role guest (... following the host's positions)` and `first enemy following the host's record (net id 151)` (cata/inst*_hodproxy.log). Same stage start screenshots on both (cata/a3.png, b3.png): same enemy/player spots. **286, 287, 279-282 not judged**: the players spawn in a walled start shaft, hold-R/jump macros did not leave it and Cerberus is far; reaching the boss room needs a set.dat start move or a memory writer (none in mictl). 288 not run (one dxgi per copy).
- Harness notes: gt_harness `gt_up` with `GT_MODS` works with chapters/arena installed by `work/game_testing/gt2c.py chapters|mods` (cotm-enemies must be added before the Catacombs chapter installs). The GT-2b chapter (zz_gt2b) has to be uninstalled first (it needs collision-shapes, else Start Instance 1 is refused).

## 2026-12-05 19:31-20:12 KST - Game Testing batch GT-1c: single player (AUTO mirror alone, CotM Cerberus shot, Order of Shadows Desmond art, Dana D3b/D4b, B8 borrowed attacks) (runner 4, user OK via coordinator 14)
- Setup: copy `recomps\wrexxial\game_gt`, kit `work\gt_kit` (tools from HEAD 3319d253 by `git archive`), `--no-mnk` not on the command line (as GT-1b), one ViGEm pad, pad-message-box on (log: `pad-message-box: on`). Test level `work\game_testing\mklevel_gt1c.py` (flat floor, no tiles on collision cells, ONE AUTO warp mirror at x 1400 -> 1800 with nothing at x 1800, a skeleton pen at x 736-928, variant B adds a Cerberus (cotm-enemies) at x 2650). Three launches: (1) proxy `proxy_46e789da` (md5 9df087cb), mods d3_solid + Enhanced Level Editor Features (the mirror tag needs it) + pad-message-box, level A; (2) proxy 285046a4 from the coordinator's notes folder (`borrow_attack_285046a4\dxgi.dll`, md5 e3dfb459740ed574a3ff79116e396543; it contains 8d8df416, b548a69e and fd681f04, so it stands for all three), mods example-oos-art, example-oos-icons, zz-oos-test (owner's three, .jar read only), d3_solid, d4b_cast_dir, cotm-enemies (ROM extracted, package built), and a B8 host "Borrow Attack" (Soma frame, Simon body, Simon 23 on Up+X, Charlotte 23 on RB, both `"attack": 0`), level B; (3) the same proxy, cotm-enemies + host "Borrow Axe" (Axe Armor 23 on Up+X, `"attack": 0`), level B. The B8 hosts were built in the kit with `charbuild.py` after turning off the `not_working` gate in the KIT's copy of `nativemoves.py` (HEAD still offers only Up+X and RB for native moves, so Axe Armor got its own host).

| Check | Result | Notes |
|---|---|---|
| PG1c AUTO mirror alone (proxy 285046a4) | **PASS** | `kinds: gimmick_tags on (4 tags from collision-shapes)`. Standing at x 1440 and at x 1821 (the far end): no mirror drawn at either place (shots `m_at1440z.png`, `m_at1800.png`). Walking into x 1400 warps the player to x 1800 (y 704, falls to the floor), no prompt; the warp log line `gimmick-tags: a touch warp mirror started a warp` |
| PG5 CotM Cerberus (proxy 285046a4) | **PASS** | The game starts with cotm-enemies on (no "can't run" refusal; `modules: registered dll/enemy/dll_cerbs.dll`, `dllshotcerbs`, `dllshotlearncerbs`...). In the stage Cerberus (HP 2000) sleeps until the player is within 160 px (at 230 px: nothing), then walks to the player and fires Lightning Orbs: `shot cerbs-shot ... gets the shot think thunk`, `first shot_think`, `shot cerbs-orb ...`; shots `pg5d.png` (white orbs with bolts, the player's HP drops 18 per hit) |
| OoS Desmond art (proxy 285046a4) | **PASS** | Boot: `behaviour-art: art data/oos/p_desmd.opd (4 frames, from package 61)`, then `art requested (attempt 1) as DLC14:data/oos/p_desmd.opd`, `art found as "p_desmd"`, `oos-check sprite ready 62` (player update 214). Desmond's upper body (red hair) is drawn about 60 px above the player and cycles through frames (`desm2z.png`, 8 frames). Bank still passes: `oos-check package bank true`, VX_OOSTHEME_01 true at 300 and 1300, VX_ZZOOS_01 true at 800 and 1800. The Knife icon was not looked at again (no Offensive Gear visit) |
| D3b bottom-row walk, proxy 46e789da (before the fix) | as expected | Same sequence on Soma, full row then bottom row (row x 512-560, y0 704, `cell code 3` then `51`): full row: walks along it and off the right end (x 539 -> 672), from the floor stops at x ~563 at its side. Bottom row: after landing on it (y 712) R 1500 and L 1000 move him 0 px (x stays 539): **stuck** until the cells expire, then a jump L passes through the row's x range (539 -> 488) |
| D3b bottom-row walk, proxy 285046a4 (has b548a69e) | **PASS** | Identical sequence (`gt1a_tools\drv14.py`, `d3b_285.txt`): full row: walk-off 539 -> 672.2, floor side stop ~564. Bottom row: lands y 712, R 1500 walks him along and off the end (539 -> 672.9), from the floor L stops at ~563-566 like the full row, a jump L into the side stops at ~565. So the bottom row now behaves like the full row (the traces match within 1 px; the 46e789da run is stuck). Head bump not tried |
| D4b cast direction | **no verdict** (script finding) | Needs a character with a real sub-weapon: Soma-frame hosts have a soul on B (item 1674, so the mod's fallback finds no index). With Richter (stock): `D4b native sub-weapon cast, index 0`, LS click (window in front): `D4b casting index 0 player facing -1`, three handles `true`, but `hod.get(h, "x")` is nil for all three (cast frame, frame 9 and frame 30): each prints `GONE (no x to read)`, so the script never gets dir 1 / dir -1 / default x to compare. Same cause as GT-1b (the object's x is not readable by `hod.get(h,"x")`). By eye not captured (burst frames missed the knives) |
| B8 Simon 23 on Up+X (`"attack": 0`) | **PASS** | `borrow: seat 13: simon state 23 in slot 52`. Every swing stays in slot 52 for 0.33-0.35 s (20 frames) then idle, pressing a direction right after the start does not cut it (0.35 s), a plain X afterwards works (no stuck state, state 23 for 0.35 s). Damage next to Cerberus (HP 2000, 9 per hit, same as plain X): 5 of 6 completed swings hit (misses: Cerberus hit the player in between); on the free skeleton 2 of 8 (plain X: 1 of 3, the skeleton keeps moving) |
| B8 Charlotte 23 on RB | **PASS** | `borrow: seat 13: charlotte state 23 in slot 51 (TU2 code)`. Swings 0.33-0.35 s in slot 51 then idle; against Cerberus 6 of 8 reps lost HP (9 each); no stuck state |
| B8 Axe Armor 23 on Up+X | **PASS** | `borrow: seat 13: axearmor state 23 in slot 52 (TU2 code)`. Swings 0.33-0.35 s, back to idle; against Cerberus 5 of 8 reps hit (9 each); misses: rep 1 at 154 px, rep 3 interrupted by a hurt, rep 6 a full swing at 16 px |
| B8 weapon-object draw | not captured | Burst frames missed the swings (timing); no visual note |

- Harness notes: the pen walls (x 736, 928) cannot be walked through: the runs jump them (`A; hold R 220; hold R+A 100; hold R 900`). Pinned enemies (`pen`, `penn`, `penr`) do not hold inside a pen wall, they get pushed back to x 756. A new drv14 op `php <value>` sets the player's HP (body+4) so a Cerberus fight is survivable. Per-rep tables: `work\game_testing\b8tab2.py` (run with the log and the watch index), `segsum.py`, `segstate.py`. Player died once in launch 2 to Cerberus (results screen), nothing else lost.
- Not run: GT-1c item "Catacombs kit PG5 via the Catacombs chapter" (done on the plain level instead, same proxy path), D3b head bump, B8 weapon draw note.
- State: games (PIDs 34020, 27748, 30420) and the pad daemon closed by PID; `gt1c.py remove` deleted game_gt and gt_kit; install untouched. Evidence: `work\game_testing\results\GT-1c\` (shots, drv logs, three hodproxy logs, mods logs, the two B8 host mods).

## 2026-12-05 20:10-21:30 KST - Game Testing runner 5: S1b Survival per instance, GT-2c2 Catacombs online v2, GT-2b2 leftovers (lock taken 20:10, user OK in chat)
- Setup: kit `work\mi_kit` (tools from HEAD 5bcb94d4 by `git archive`), copy `recomps\wrexxial\game_mi`, proxy 8d8df416, two instances by `gt_harness.py run 2 --case gt_up --no-stage --keep-up --no-mnk`, one ViGEm pad each, pad-message-box on. Driven with `work\game_testing\p5.sh <n> "<pad steps>"` with no window fronting (the game reads its pad in the background); shots with `winshot.py` / `w5.py` / `b5.py` (PrintWindow of each game window, no full-screen grabs). Evidence: `work\game_testing\results\GT-2r5\` (s2_*, c1_*, c2_*, b2_*, logs `<run>_inst1.log` / `_inst2.log`).

| Check | Result | Notes |
|---|---|---|
| S1b Survival per instance (5bcb94d4) | **PASS** | `/api/state` `instance_sessions["2"]` has survival-arena applied; both instances load the flat arena (not the castle); the guest picks up an item (score 290); the timer runs out and both go to Results, no crash. Chapter 1 co-op afterwards still loads Chapter 1. Closing instance 2 marks its sessions "ended" and keeps instance 1's; a restart gets a fresh session. Shots `s2_*` |
| 282 Catacombs v2 (19637214): no early chest | **PASS** | Stage start inside Cerberus's room: no chest at its spot on either screen, no `first dying` / `first death` in either log (c1_start, c1_f_01) |
| 279 same start | **PASS** | Both players start at the same spot in the boss room, roles host/guest in the logs |
| 286 same place on both screens | **PASS** | Cerberus idle in the same place in 10 shot pairs 3 s apart (c1_286_00..09, montage) |
| 287 Cerberus once, chest at the end | **PASS** | C1 (guest fights) and C2 (host fights): the death burst is in the same capture pair on both screens, one death, the chest appears in the same spot on both (c1_f_10..15, c1_chest_z; c2_f_13/14, c2_after_room). C2 logs: host l.83-84, guest l.92-93 `first death` / `first dying` (Cerberus) |
| 280 B fights alone | **PASS** (shots) | Guest (pad 2) killed it; host sees the death and the chest at the same time. Cerberus also attacked the idle host (HP 303 -> 280). C1's `first death` line was used up by a player death (it prints once per process), so C1 is judged from shots |
| 281 A fights alone | **PASS** | Host (pad 1) killed it in 14 attack rounds; the guest (never pressed) sees the death at the same moment and the chest in the same spot; guest log has `first death` |
| 288 old 0.6.1 dxgi on one side | **DROPPED** | The user: the old 0.6.1 proxy is irrelevant. game_mi2 deleted |
| CM6 reverse (Charlotte kick, host -> guest) | **NOT JUDGED** | Charlotte on inst 1, `can_kick: ... -> thunk` in both logs. Every Down+Jump in the air gave another jump of the triple jump, or a crouch after landing; the kick pose never came out (bursts b2_cm6a/b/c/k120/k200/x). The jump, spin, broom and landing poses match frame by frame on both screens. Needs the kick input from the mod's owner |
| V2o reverse (Borrow Three on inst 2) | partial | RB and forward-forward poses show in the same frames on both screens (b2_v2o2/3); Up+X not caught. `borrow: seat 13` lines (simon/charlotte/axearmor state 23) in both logs |
| 230 standing on blocks / 270 group door | **NOT DONE** | Charlotte could not get past the axe knight at x 1500-1650 (HP 300 -> 90 in attack rounds and two jump tries; b2_walk_1..8). A rerun needs a strong host (Soma) or a level without the knight in the way. The first skeleton died on both screens at the same time |
| GT-2a case 2 | **BLOCKED** | Needs its own mod set and a helper that restarts instance 2 with its own `HOD_FEATURE_DATA` (owner: Opus) |

- Findings: the Catacombs stage does not end after Cerberus dies and the chest is opened (guest opened it in C1 with Up then RT; waited ~40 s, timer kept running, no Results). The host draws the side-room treasure chests as white squares from the stage start (guest draws them normally). `behaviour: first <event>` prints once per game process, so a player death uses up `first death`. The user watched C2: "Cerberus is perfectly insync".
- Harness notes: `p5.sh` sends pad input with no fronting; presses in menus need about 1.1 s between them (faster ones get dropped). Lobby: Create a Team > D x4 to Chapter, R per step (read the shot); Preparations > Change Characters (Charlotte = 6 Downs from Soma, Borrow Three = 1 Up). `mictl.py tile 2 1280 760` makes the players big enough for pose checks. `mi_harness.py` / `mictl.front` still front windows during launch (follow-up).
- State: both games, the pad daemon, the kit Mod Loader and the room server closed by `mictl.py stop-all` (own PIDs); kit left with zz_gt2b as chapter 12, Survival check 14, Catacombs uninstalled; game_mi kept.

## 2026-12-05 21:30-22:00 KST - Game Testing runner 5: GT-2b3 leftovers on a plain level, GT-2a case 2, single player Yoko + D4b (same lock, user OK in chat)
- Setup: GT-2b3 and GT-2a in `work\mi_kit` / `recomps\wrexxial\game_mi` (two instances, `gt_harness.py run 2 --case gt_up --no-stage --keep-up --no-mnk`, one ViGEm pad each, pad-message-box on, no window fronting, PrintWindow shots). GT-2b3 level `work\game_testing\mklevel_gt2b3.py` (chapter 12, "GT-2b3 blocks and door": flat floor, collision blocks at x 480-576, a pen with two 1-HP zombie copies `@zz1hpz` (data-only copy of zombi, the user asked for 1 HP so Charlotte can kill them), a bossDoor at x 1010 and an enemySwitch for group 1). Both players Charlotte in different colours (the user: two players can share a character in different colours). Single player in `recomps\wrexxial\game_gt` / `work\gt_kit` with proxy eb8b886c. Evidence: `work\game_testing\results\GT-2r5\` (b3_*, b4_*, c3_*, `<run>_inst1.log` / `_inst2.log`, sp_yoko.log, sp_d4b.log) and `work\game_testing\run_gt1c\r5_yoko2.txt`.

| Check | Result | Notes |
|---|---|---|
| CM6 reverse (Charlotte dive kick, host -> guest) | **PASS** | With the triple-jump mod the kick needs the third jump first: three full A holds, then Down+A. The straight-down kick pose shows in the same frames on both screens, both ways (host kicks / guest kicks). Bursts b3_cm6*, b4_cm6* |
| 230 standing on the collision blocks online | **PASS** | Each player stands on the blocks at x 480-576 in turn; both screens show the player on top of the blocks at the same height (b3_230on_*, b3_230a_*, b3_230g_*) |
| 270 group door opens for both | **PASS** | Host log: `boss-rules: stage20_00: enemy switch group 1 fires: its 2 enemies are beaten`; the door at x 1010 is gone on both screens (the user watched: "gate opened on both"); the guest walked through x 1010 (b4_270*) |
| V2o reverse (Borrow Three on inst 2) | partial | Unchanged from the first section: RB and forward-forward seen on both, Up+X not caught |
| GT-2a case 2 (roster: a seat with no bench on one PC) | **PASS** | Instance 2 started with its own feature data: `roster: on (hodroster 1: 4 seated, 1 benched, 40 aliases)` and `a record with bench id 17 that roster.txt doesn't list`. Instance 1 `seat 13: 20000200-... -> 50000200-...`; instance 2 `online: seat 13: the room's character (hash b59388c4e17683e1) is not on this PC's bench: it keeps showing 20000200-...`. The Chapter 1 stage ran, no crash (c3_*, c3_inst1/2.log). The user noted: since custom characters use the Soma template, the fallback may be that template rather than Axe Armor |
| Yoko borrow item, staff attack (single player, eb8b886c) | **PASS** | Up+X gives the staff move (slot 52 for 0.33-0.35 s), Left/Right/Down + X don't cancel into it, plain X before and after still works, the hit does 9 damage like plain X. Timeline `run_gt1c\r5_yoko2.txt`, log sp_yoko.log. Owner already committed daa66be0 on it |
| D4b cast direction (single player) | **NOT DONE** | The mod's trigger reads `hod.key("PAD_LS")`, which only sees input while the game window is in front; the no-focus rule forbids fronting it. Sent to Reserve 10 for a rebuilt mod with a pad/background trigger (sp_d4b.log) |
| GT-2c3 Catacombs stage end | **CANCELLED** | The user: the boss chest appearing means the stage clear works; opening it is stock game flow. No launch |

- State: all game instances, pad daemons, kit Mod Loader and room server closed by own PIDs; lock released 22:00. `game_mi` / `mi_kit` kept (chapter 12 = GT-2b3 level, Catacombs uninstalled); `game_gt` / `gt_kit` kept for the D4b re-run.

## 2026-12-05 22:02-22:28 KST - Game Testing runner 5 queue 2: no-focus harness, GT-2a case 2 with the Axe Armor stand-in, D4b, hod.key pad in the background, CF1 crash files (user OK via coordinator 14: "Go ahead and test")
- Setup: `work\mi_kit` tools and proxy from HEAD a90a84aa (`git archive`; proxy built by `build_proxy.cmd` from the export `work\r5_head_a90a84aa`, md5 5098c091, has 060c6a37 + e687e083 + a90a84aa), copy `recomps\wrexxial\game_mi`. The hod.key run used Reserve 10's dev proxy `work\dana_prs_1205\hodkey_pad\dxgi_ad941937.dll` (md5 1fb4323e; has a90a84aa); the kit was put back on 5098c091 afterwards. D4b in `recomps\wrexxial\game_gt` / `work\gt_kit` with proxy eb8b886c. A foreground logger (`work\game_testing\fglog.py`, GetForegroundWindow every 0.25 s, read-only) ran during each launch. Evidence: `work\game_testing\results\GT-2r5q\`.

| Check | Result | Notes |
|---|---|---|
| No-focus harness (e687e083), `mi_harness.py run 4 --case room` | **PASS** | All steps PASS (`work\multi_instance\results\20261205-220251`). The foreground logger saw only claude.exe and the user's Windows Sandbox: no game window took the focus at launch or before pad steps (nofocus_fg.txt). Joins 2-4 PASS with covered windows; instance 4 log: `pad: on (XInput pad 4 is this copy's only pad, read while the owner block Local\HoDPadOwner names instance 4 ...)` and `owner block Local\HoDPadOwner found`. Shots show the game, no blank cells; FPS 60 on all four covered windows (`20261205-220251_fps.png`, fps_z.png). Stale join_3_try2 / join_5 / join_6 shots in that folder are from earlier runs |
| GT-2a case 2 rerun with the Axe Armor stand-in (060c6a37) | **PASS** | Boot: both logs `roster: 8 hooks`. Instance 2 started with its own feature data (50000200 dropped). The host's RB swapped seat 15 (`40000200-... -> 50000200-...`). Instance 2 log: `roster: online: seat 15: the room's character there is not one this PC can show: a player on it is shown as Axe Armor (id 16) ... (site 824004BC)` and `... is not on this PC's bench: a player on that seat is shown as Axe Armor ...; the seat's row here keeps 40000200-...`. Instance 2's lobby panel shows the host as "???" with the Axe Armor portrait (q_c2_pick_z), and in Chapter 1 the host's player is Axe Armor next to instance 2's own Soma (q_c2_stage_p). The user watched: "shows axe armor, good". Both games ran 60 s in the stage, no crash file, no exception lines (c2_inst1/2.log). During this launch the logger saw game windows in front four times (c2_fg.txt, while the user was watching): the `--override-inst` start path may not use the no-activate start (not confirmed) |
| Correction to the 21:30 section's GT-2a case 2 row | baseline | That run used proxy 8d8df416 (before 060c6a37, `roster: 7 hooks`): "keeps showing 20000200" is the pre-fallback baseline (no crash), not the final PASS. The row above is the PASS |
| D4b `hod.cast_skill` direction (rebuilt timer-triggered mod, no button) | **PASS** | The user drove Richter by hand (Up + attack throws). 8 throws, 24 casts, all PASS, none FAIL / NO ATTACK BOX: `dir 1` always right and `dir -1` always left whatever the facing; the default followed the facing at cast time (dx about +/-80, 2-3 attack boxes). Gap: every default cast happened while facing right (the player walked right during the waits), so default-left is not shown (d4b_hodproxy.log) |
| hod.key pad buttons in the background (ad941937) | **PASS** | Plain level GT-2b4 (chapter 12, mklevel_gt2b4.py: one 1-HP zombie copy and one base `zombi`), mods test-hodkey-pad + test-r5-hurt + collision-shapes, two instances. A, LS, RS on pad 1 (ViGEm) with instance 1 in the background (the logger saw claude.exe and Floorp in front): instance 1 logs exactly one `KEYCHK PAD_A`, `PAD_LS`, `PAD_RS` line each; instance 2 logs none of them (hk_inst1/2.log). F5 skipped (needs focus). The user joined instance 2 by hand on their own pad: the harness's join retry failed (`FAIL window 2 up`) |
| CF1 proxy crash files on base-enemy hits (a90a84aa) | **PASS** | A hurt-handler-only mod (`test-r5-hurt`, make_cf1_mod.py) on both. The user hit and killed the base `zombi`. No new crash_*.txt in the game's logs folder or the instance folders (cf1_before.txt / cf1_after.txt: only the new harmonyrecomp_032.log), no exception lines in either hodproxy.log |
| Netem matrix (Reserve 6) | **SKIPPED** | The user: skip it for now |
| ST6b | not run | Steam sandbox batch only |

- State: all games, pad daemons, kit Mod Loader and room server closed by own PIDs; lock released 22:28. mi_kit: chapter 12 = GT-2b4 level, proxy 5098c091 (HEAD a90a84aa); game_gt / gt_kit kept.

## 2026-12-05 ~22:50 KST - 0.8.0-SUPERALPHA release proxy boot check (Release 0.8.0, local_de363c0a; user: "finish up and release")
- Setup: `work/behaviour_dev/bh_boot.py` (through a scratchpad wrapper that points its DLL at the release build) on a fresh copy
  `recomps/wrexxial/game_bhboot`, the release's `tools/bin/hodproxy/dxgi.dll` md5 6d455549 (branch release/0.8.0-superalpha;
  the packaged dll has the same md5), 45 s, lock taken and released.
- Result: **PASS.** `engine api 1 (Lua 5.4.9, wasm3 28ecb9af)`, self-check passed (Lua ok, WebAssembly ok), demo Lua + WASM
  loaded, 1 of 1 mods, `features: on (behaviour: 41 hooks, 18 thunks; 41 hooked functions ... self-check passed)`, event
  hooks ok; 13 samples, none not responding. Game closed by its own PID.

## 2026-12-06 03:08-03:21 KST - Gabriel Belmont report fixes (proxy ba59e56c, coordinator 14; user: "Run game, then push to github as hotfix.")
- Setup: copy `recomps\wrexxial\game_gab` with kit `work\gab_kit` (both removed afterwards), proxy
  `work\gabriel_report_1206\proxy\dxgi.dll` md5 909112a77da5373d9f91bd63d0f953d0 (release build of ba59e56c), test mod
  `work\gabriel_report_1206\test_mod` (draws `data/opd/skill/uy/p_uy00.opd` above the player, `hod.menu_footer(item, 7, 3)`
  on 2221-2231, logs `test:` lines), custom chapter 12 "Gabriel fixes test" (`work\game_testing\mklevel_gab.py`: flat
  floor, outer walls, no enemies), save owning arts 2221-2231. `--no-mnk`, one ViGEm pad, pad-message-box on, no window
  focus (PrintWindow shots). Shots and log: `work\game_testing\results\GAB\`.

| Case | Result | Notes |
|---|---|---|
| 0 Boot | **PASS** | `features: game code: all 62 hooked functions are Wrexxial v0.6.0's (title update 2)`; "Martial Arts cursor detail" and "Martial Arts page update" listed, no fingerprint warning |
| 1 Art, stage 1 | **PASS** | `art requested (attempt 1)`, `art found as "p_uy00"`, `sprite_ready now true`; sprite drawn above Richter (c1_stage1.png) |
| 2 Art, same stage again (the bug) | **PASS** | Exit Game to the title, chapter 12 again, twice (runs 2 and 3, Soma): each new `stage_start` was followed by a new `art requested (attempt 1)`, `sprite_ready now false`, then `true`, and the sprite was drawn (c2_stage2.png, c2_stage3.png). Note: inside the `stage_start` handler `hod.sprite_ready` still read true (the previous stage's value); it reads false from the first update |
| 3 Martial Arts page before a stage | **PASS** | Richter, lobby Main Menu > Martial Arts: the cost line reads `LV. 7  MP 3` and fits the widget, following the cursor (Uppercut, Tackle, Spin Kick); description unchanged; `test: menu event, screen 6`. Without the mod: `MP 5` (c3_*.png) |
| 4 Pause menu in a stage | **n/a** | START in a stage: Resume Game, Help & Options (How to Play, Controls, Settings, compendiums), Achievements, Leaderboards, Download Content, Exit Game. No Martial Arts page (the user: it is only on the pre-mission equipment screen); no `test: menu event` while open. Known limit, nothing to fix |
| 5 No regression | **PASS** | Offensive Gear footer is the game's own (`HP +3` for the Axe); the Martial Arts input rows look as before |

- Martial Arts is greyed out for characters whose martial mask leaves them out (base mask 0x1C: Jonathan, Julius, Richter).
- State: game, pad daemon closed by their own PIDs; copy and kit removed; lock released 03:21.


## 2026-12-06 03:39-03:58 KST - Instance 2 strips mod items from equipment (Ender Belmont report, coordinator 14; user: "Run game, then push to github as hotfix.")
- Setup: multi-instance copy `recomps\wrexxial\game_mi` + kit `work\mi_kit` (kit Mod Loader started from the shell,
  `--no-browser`, own pads on, two ViGEm pads, no window focus, PrintWindow shots). Proxy: the hotfix build
  `work\gabriel_report_1206\proxy\dxgi.dll` (md5 909112a77da5373d9f91bd63d0f953d0). Mods: Gabriel Belmont v130 (the
  author's), Enhanced Level Editor Features (an installed test chapter needs it), pad-message-box. The main save's seat 14
  (Gabriel) seeded offline with Gabriel's Coat 0x321 (word 3) and sub-weapons 0x637-0x63A (words 8-11), owned
  (`work\game_testing\inst_setup.py seat`); instance 2's profile removed before each run so Start Instance 2 copied it.
  Equipment read from guest memory (`work\game_testing\memeq.py`, model 0x829345A0). Lobby menus only: no stage.

| Run | Result | Notes |
|---|---|---|
| Control: kit Mod Loader code of HEAD 5101c434 | **bug reproduced** | Instance 1, Single Player: seat 14 `173 0 0 321 0 0 0 0 637 638 639 63A`; instance 2 with the same save: `173 0 0 0 0 ...` (coat and sub-weapons gone) right after the save loaded |
| Fix: `instances.redirects_env` | **PASS** | Instance 2's `redirects-instance2.txt` has `root content ...\instances\2\user\0000000000000000\58410A7A\00000002`; both instances keep `321` and `637-63A`; instance 2 as Gabriel: Offensive Gear lists Silver Daggers, Axe, Holy Water, Cross and Gabriel's Coat, and the equipment in memory is unchanged after opening Offensive and Defensive Gear (`work\game_testing\results\INST\`) |

- Limits (reviewer notes, not changed): with five or more character mods (a bench), a benched character swapped in
  inside an instance keeps the seat holder's files (roster.txt's root is Play's); mod save data (`hod.store`) is off in
  instances (its root is Play's content folder).
- State: both games, the kit Mod Loader and the pads stopped by their own PIDs; game_mi's proxy, the kit's code, mod list,
  main save and instance 2's profile restored from backup; lock released.

## 2026-12-06 04:08-04:13 KST - Per-instance saves and mod saves, Copy my saves (0.8.1 feature; user asks in the instance hotfix session)
- Setup: as the Instance 2 check above (game_mi + mi_kit with the worktree's Mod Loader code, hotfix proxy md5
  909112a77da5373d9f91bd63d0f953d0, own pads, no window focus), mods pad-message-box, Enhanced Level Editor Features and
  a test mod `work\instance2_items_report_1206\zz-test-instance-store.hodmod` (on the first footer-screen `menu` event
  with the store ready: logs `count`, stores `count + 1`, `flush()`). Instance 2's profile and mod saves removed first.

| Check | Result | Notes |
|---|---|---|
| Instance 1's store | **PASS** | Offensive Gear: `store event loaded, status new`, `count was 0`, `flush true`; Play's `user\hodmods\7c2e...-SAVES\B13EBABEBABEBABE\store.json` holds `{"count":1}` |
| Instance 2: its own stores | **PASS** | Its log: `store: on (...; root ...\instances\2\user ...)`, no `store.lock is held` line; `status ok`, `count was 1` (copied at its first start), `flush true`; its own store.json `{"count":2}`, Play's still `{"count":1}` |
| Copy my saves while games run | **PASS** | `/api/instances/copy_saves` refused: "close the games first (Play's and the instances')..." |
| Copy my saves, games closed | **PASS** | Instance 2's store back to `{"count":1}`; its own `{"count":2}` in `instances\2\old-saves\20261206-041145\hodmods\...` |
| Settings page | **PASS** | `test_instances_page.py` (headless Edge, worktree): the Copy row (instances 2-6), asks first naming the instance, No does nothing, Yes shows the loader's answer |

- State: games, kit Mod Loader, pads stopped by their own PIDs; game_mi's proxy, the kit's code, mods and saves
  restored; lock released.

## 2026-12-06 04:33-04:50 KST - Instance roster rows: an instance's benched character gets its own rows (2319b365, 0.8.1 max-review MAJOR; user OK 2026-12-06 "Run the game check on it")
- Setup: copy `recomps\wrexxial\game_mi` + kit `work\mi_kit` with main's Mod Loader code (2319b365's), release proxy md5
  909112a77da5373d9f91bd63d0f953d0, two ViGEm pads (own pads), no window focus. Mods: pad-message-box,
  collision-shapes and the six roster test characters charhost-ros1..6 (ros1-4 seated 12-15, ros5 and ros6 benched 17,
  18). ros5's stored rows (`character_rows.bin`, `work\game_testing\ros_check.py rows`): Play's with mastery word 0 =
  0x111, instance 2's (written after its first start) 0x222. Instance 2's profile removed first.

| Check | Result | Notes |
|---|---|---|
| Play's roster.txt | **PASS** | `bench 17` ros5, `bench 18` ros6, `rows` ros5 mastery 0x111 |
| Instance 2, first start | **PASS** | its saves copied from Play's; its roster.txt copy has `rows` ros5 0x111 (a copy of yours at its first start) |
| Instance 2, next start with its own rows | **PASS** | its roster.txt: `rows` ros5 **0x222**; Play's still 0x111 (before the fix the copy kept Play's 0x111) |
| Swap in instance 2's game | **PASS** | Single Player > Change Characters, cursor on id 12, RB: `roster: seat 12: 10000200-... -> 50000200-...` (ros5); the save model's seat 12 rows read **mastery 0x222** (the instance's own), nonzero bytes 2 |

- Found (test tool, not fixed): `tools\dump_guest.py` reads a second game instance as zeros. The instance's guest memory
  is at 0x400000000, not 0x100000000 (VirtualQueryEx), and `read_guest` calls ReadProcessMemory without argtypes.
  `work\game_testing\rosmem.py <pid> <base> <seats>` reads it.
- State: games, pads and the kit Mod Loader stopped by their own PIDs (`mictl.py stop-all`); game_mi's proxy, user
  hodmods and main save, the kit's code, mods and instance 2's profile restored; lock released.
