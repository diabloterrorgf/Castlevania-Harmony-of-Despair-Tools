# Game test coordinator 7 (GTC 7, kit owner): start here

Status (2026-12-12 ~12:55 KST): HAND-OFF pending (context 350k+). Reports go to **Main coordinator 30** (`local_a833db7a-0d8c-491a-a78f-2486713b87dc`). In flight at writing: Sonnet review of the LOOK-scale change (diff `work/gtc7/look_scale.diff`, edits uncommitted in tools/hodsense/hs_run.py + KITS.md: commit via safe_commit only if the review is CLEAN). TO DO for the next GTC 7 session: (1) CG kit fix, coordinator 30 said yes: make `work/gtc7/make_charmod_graph.py` hit checks reach-independent (fixed stand at the pen wall or count hod.strike calls), regenerate, rerun CG1-CG3 (flake paths in the Batch 3 notes: runs charmod_graph_20261212-113506/-123417/-123703); (2) when Reserve 302's window-size / capture-at-render-size option lands, re-record CG5 at 1080p (`"record": true` already on CG5; the 720p clip work/gtc7/cg5_slash_upper_hold.mp4 is with the user), and retake the CotM art shots (worm/bomber off-screen) and the debug-panel shots at full size; (3) debug-panel recheck after B-api-screen-text-zoom's next fix (own-canvas scaling, user's hint); (4) still-skipped rows: C-api-hot-reload (needs a Game-sense reload step), DP4/practice keys (keyboard step); (5) record the user's CG5 and CotM verdicts. Done so far: see rows and commits 0fe40f2e..a711df29 in git log (grep GTC 7).
Lock: `py -3 -I work/gtc7/lock.py show|take N|extend N|release` (holder text is GTC 7's). Rules: CLAUDE.local.md, `GTC4_START_HERE.md` / `GTC5_START_HERE.md` batch mechanics. Scope: feature and untested rows only; no two-PC / Steam, no Game-sense extensions (a missing step = "needs Game-sense step X", skip).

## Batches
- **B1 api_batch** (one launch, `--proxy work/gtc7/head_dxgi.dll`): C-api-mastery-read, C-api-hot-reload, C-api-debug-panel.
- **B2 em_batch** (one launch): C-em-quick-variants, C-em-timeline.
- **Later, to be sized**: PARTIAL rows that one instance can fold in (C-api-wasm-object-events, C-api-mod-save-data, C-em-ryukotsu-form3-face, C-em-enemy-sounds-limits, C-proxy-host-template-checks, C-charmods-yoko-jump-kick, C-api-script-budgets); Mod Loader overlaps/profiles/update check and Rusty/Nathan release-alias rows (check which have a game part).
- **Not run (listed for the user)**: C-editor-thirdparty-enemy-mods (CotM ROM), C-music-overnight-report and sound-by-ear parts, C-em-6, C-em-180, C-em-long-user-name. Two-PC/Steam: C-online-steam-two-pc, C-em-ai-seed-online, C-em-283, C-proxy-host-budgets.

## Done
- Boot check 02:14: engine api 1, self-check passed, demo mod loaded, event hooks ok, 59 hooks; no leftover game process.

## Added by coordinator 29 (2026-12-12)
- C-mod-practice-mode-live (035289c6): Home / Page Up / Page Down / Delete are keyboard keys (`hod.key`). Game-sense has no step that sends keyboard keys without window focus (grep of tools/hodsense: none), so those four toggles are "needs Game-sense step: keyboard key send, no focus" and stay unrun. The keyless parts (HP/MP kept full, hitbox overlay on) can ride in a later single-instance batch if the kit builder can read them from memory/log.

## Look shots: zoom first (user tip via coordinator 29, 2026-12-12)
R3 (right stick click) zooms the game. Any run that takes a shot for a look (QV_LOOK, variant colours, debug panel, practice-mode status line, timeline looks) presses R3 once through the Game-sense pad step (presses ~1 s apart), checks the zoom took, then takes the PrintWindow shot. B1's panel pad hold also toggles that zoom (the dp1_lua_b garbled-panel shot was taken zoomed out).

## More rows from coordinator 29
- C-charmods-behaviour-graph (ae68c8ef): fold into an autoplay run of a host character whose mod has a two-move graph made with the Character Builder; not yet kitted.
- C-editor-thirdparty-enemy-mods (CotM ROM): prepare the kit, then a look card asks the user for the ROM path. Not yet started.

## Shot scale rule (user via coordinator 30, 2026-12-12)
"When making screenshots to check quality, use 100% screenshots, only use 50% for driving the game." Look and quality shots (overlay text, art, colours, anything the user judges) are taken and viewed at full size (`--scale 1`, no `--scale 0.5`/0.75 in look kits). Scale 0.5 only for navigation and state. Kits to adjust at their next edit: em_batch QV_LOOK (0.5 burst `qv_pens*` is state only; the zoom shots should be scale 1), cotm_enemies (0.75 -> 1), api_batch dp* overlays (0.5 -> 1), charmod_graph CG5.

## Also queued for GTC 8 (requests that arrived while handing over)
- **dp_ovl (Debug panel own overlay, commit 5c875805):** kit `work/dpovl_1212/kits/dp_ovl.json`, proxy `work/dpovl_1212/out/dxgi.dll` md5 3373db39d27cbf9680b6ade4725f1750. Boot check first (use `work/gtc7/bh_boot_gtc7.py 45 <dll> recomps/wrexxial/game_v060_tag`), then the kit (it may need `{"wait":"stage"}` as the dp_zoom kit did). LOOK shots at 100%; crop top right x 1300-1920, y 60-320 for the user; ask the user and send PASS/FAIL plus their words to the requester (session "Debug panel own overlay", reply via the sender of that message; on PASS it commits --fixes B-api-screen-text-zoom).

## GTC 8 (local id of this session: coordinator 30 briefed it 2026-12-12; this file stays the start-here, no GTC8 file)
Lock script: `py -3 -I work/gtc8/lock.py show|take N|extend N|release` (holder text GTC 8). Run kits with `py -3.12 -I tools/hodsense/hodsense.py run KIT --lock-ok --holder "<holder>" [--proxy work/dpovl_1212/out/dxgi.dll]` (3.12 has vgamepad).
Done 13:1x: dp_ovl DZ1 PASS + user 'overlay looks way better'; CG1-CG4 PASS with the reach-independent generator (work/gtc7/make_charmod_graph.py, gitignored); commits fde9c738, b9541853, 94db312b. CG5 look FAIL (user: normal attack then holding-up stance; custom animations not shown), Reserve 306 fixing, sends a rerun kit.
Open: CG5 rerun (306 kit), CotM art retakes at 1080p, kits from Reserve 298 (wide-map x wrap, two-instance, HIGH). Overlay session `overlay-collision-ai` (local_635534ff) builds collision/AI overlays on the overlay layer with font/size settings and will send a dll + look needs.

## GTC 8 queue (reports go to Main coordinator 31 `local_edb560e9-5515-43dc-b332-914f6316a232`; updated 13:4x)
Rule (user): kits run on Wrexxial v0.6.0.
- HIGH wide maps: mi_widemap + mi_widemap_shots (proxy 7b2cb8eb): BLOCKED on the PC: XInput slot 1 reserved (pad daemon lands in slots 2,3); user to quit Steam / reboot; rerun when padd.log shows slots 1,2. Wide-maps-2 session (`local_fbe3a72b`) will send more kits.
- charmod_graph: CG1-CG5 done 13:35 (PASS); CG6 NEEDS two instances (blocked like wide maps).
- overlay (collision/AI/fonts): part 2 = reserve-316 `local_ab092646`; look kit comes after its dll.

- NEXT after the reboot, after widemap: charmod_graph rerun (kit regenerated 13:43 by Reserve 324: whip chains anims 20-21-22), new CG5 clip for the user's look, report to 31.


## GTC 8 HAND-OFF (14:55 KST, context 350k; next = GTC 9). Reports to Main coordinator 31 `local_edb560e9-5515-43dc-b332-914f6316a232`
Lock script `work/gtc8/lock.py` (holder text GTC 8; copy and change ME for GTC 9); lock is FREE, no game running.
DONE since 13:00: dp_ovl PASS; CG1-CG4 PASS (anim 21 + movement), CG5 look PASS for the moves (whip cell fix kit 324, run charmod_graph_20261212-140427 awaits a fresh look); wide maps WM1 PASS (user), WM2 PASS, WS1 look pending (wm_bone_01_15), WC1 all green + look card pending (mi_widemap_cmds_20261212-145335); overlay: user chose smooth styles as defaults, dll work/ovlstyle_1212/out4 865f94d1 OSL1 shows them (os1_zoom1.png).
OPEN / OWED: overlay legend-vs-debug-panel overlap + 'resizes when zooming' (Reserve 331 `local_4d5dd189`, rerun os1_panel_z1 when its dll arrives); CG6 two instances (mi kit for charmod); rerun CG whip clip for the user if asked.
HARNESS: work/mi_harness.py pads check requires XInput slots 1..n (committed f814e154). Steam must be closed for two-instance runs.
## GTC 9 HAND-OFF (17:58 KST, context 350k+; next = GTC 10). Reports to Main coordinator 32 `local_f2acf7b3-13b3-4490-a7ae-58e893de6990`
Lock script `work/gtc9/lock.py` (holder text GTC 9; copy and change ME). Lock FREE, no game running. Run kits: `py -3.12 -I tools/hodsense/hodsense.py run KIT [--cases X] --lock-ok --holder "<yours>"`. Shots: `<run dir>/shots/` (mi kits). User rule 2026-12-12: any FAIL -> its cause/fix gets an Opus max review before the next rerun.
DONE this session (all in game-test-results.md / TEST_STATUS_INDEX.md): overlay reruns 4-5 (OS3 user PASS); mi_widemap_dlc (WR1 small room, WD1) LOOK 2 all machine checks OK (user WD1 PASS earlier); mi_widemap_dlc2 WH1 (six clones, Igor Hunchback) LOOK 1, 30 checks OK; wide-map x-wrap row closed PASS (392100c4), CG5 PASS recorded (b1c8cde9).
OPEN / OWED: user look verdicts still pending (the user said "all pass" once; I asked which cards and got no scope): WR1 `wide_reaper` + WD1 `wide_decap` (run mi_widemap_dlc_20261212-165937 shots/), `wide_clones6` (run mi_widemap_dlc2_20261212-175305); record each as PASS via safe_commit only when the user's verdict is relayed (use `--line-only` with `--grep-hunks`). C-charmods-behaviour-graph CG6 NEEDS (two instances). Row notes: C-online-wide-map-dlc-clones2 Hunchback Igor hop now exercised. No kit is queued with me right now; owners send new kits.
