# Game test coordinator 6 (GTC 6, kit owner): start here

Status (2026-12-10 ~14:30 KST): STOPPED on the user's "stop testing, push a release"; lock released, games stopped, the Windows Sandbox box left open (id below). Idle. Reports go to **Main coordinator 29** (`local_46414d2f-1b9a-46b6-a470-e9159e7ea53c`). Rules and batch mechanics: `GTC5_START_HERE.md`, `GTC4_START_HERE.md`. Box id 56bb4275-e4d2-4daa-8e1e-b4c08fea7400, never close it.

## Done (commit "Two-PC kit: play --hunt ...")
- R1 C2 + C4 PASS: C4 failed because `play --until time` never hunted (hs_play.py `hunt()` ran only for `--until clear`); new opt-in `play --hunt` (global HUNT_TIME) used by both two-PC plays; pen is 1 cell high. Re-staged the box kit by `git archive HEAD tools/hodsense tools/modloader` into `work/st_kit` and `work/steam_sandbox/share/kit`.
- prelaunch.py: box leaves a stale joined room; R2 launches with `{"anyway": true}` (Reserve 262's loader fix 6f4d33e5); every launch except R2 turns the box's collision-shapes back on (R2 leaves it off, which made R5 refuse with 400); stage.py `level` overwrites an existing project.
- Re-installing a level: `stage.py level twopc|f6`, then copy `recomps/wrexxial/game_st1/user` + `dlc_packages.txt` into `share/game`, `work/st_kit/work/chapters/*.hodchapter`, `identity.json`, `editor_changed.json` into `share/kit`, `py -3.12 -I work/steam_sandbox/sync_mods_json.py`, then `wsb exec ... resync.ps1` (robocopy share\game\user C:\hod\user), and `ctl.py box ml_stop` so the box loader reloads.

## Open
- R2 C7: Game-sense reads codes 0x14/0x15/0x16 as base-game hazards, ignoring collision-shapes: the host stops at x 548 and never crosses the blocks (the guest, mod off, stands in the block and dies). Needs a Game-sense extension (read the codes when the proxy log says `collshapes: on`). C8: its own second play starts after the stage ended (fold C8's clock expects into C7; accept guest limit 1800).
- R4 F6V PASSED after: `swap_proxy.py current` (the staged game proxy was from 12-05, no stage boss rules; prelaunch R4 now swaps it), boss at x 2000, loud/track expects cut at boss_dead, track source F6_SRC.wav.
- R5 NETPROBE: `swap_proxy.py netprobe` swaps the game dir and the kit proxies but the launched proxy is still the stock one (no NETPROBE lines, no "netprobe" in hodproxy.log); not found where the loader takes its proxy from (kit tools/bin/hodproxy was swapped too). Prior non-sandbox mi_mirror_rate numbers exist (9 % loss, GTC 5).
- R3 (two local instances) has no prelaunch branch yet (prelaunch always builds the online room); ON1 of timelimit_setup and C-online-steam-two-pc (real two PCs) not run.
- C1 shots (Online dialog missing-mods list, after Match) are a Mod Loader web page: no browser pane allowed here; L1 lobby/stage shots are in the kit now (`ctl.py hshot|bshot lobby_final|stage_l1`, run/shots).
- Queued next: Reserve 266's rerun kits for mi_patrol_277 and mi_menace_rects with zoomed shots (after the sandbox batch).

## Left unrun (2026-12-10 stop)
- R3 (two local instances; prelaunch has no branch), ON1 of timelimit_setup, C-online-steam-two-pc in the box (Coordinator 29 said the sandbox counts as the second PC; kits/prelaunch branch for R3 missing).
- R2 C7/C8 rerun after Reserve 268's Game-sense fix of the 0x14-0x16 hazard misread; R5 rerun after Reserve 269's NETPROBE swap fix.
- Rerun kits from Reserves 266/267 (mi_patrol_277, mi_menace_rects with zoomed shots; mi_doors, mi_draw, roster_pingpong, two_pc_folded numeric reads).
- mi_mirror_stream (Reserve 263, dll work/remote_stream_m3/bin md5 0dbdbb31): ran 14:20-14:23, FAIL: stream lines fine, but `SPROBE copy exit buttons remote p..` never logged and the buttons-state input replay max count was 180 (inst 1) / 279 (inst 2) of the 400+ expected; evidence in work/gtc3/mirror_stream.out and the game-test-results.md section 14:20-14:23. Cause not analysed (kit or dll question for Reserve 263/Opus).
