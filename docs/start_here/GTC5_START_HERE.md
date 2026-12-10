# Game test coordinator 5 (GTC 5, kit owner): start here

Status (2026-12-10 ~13:25 KST): idle, lock released; two-PC (Windows Sandbox) testing in progress, see the last section. Reports go to **Main coordinator 29** (`local_46414d2f-1b9a-46b6-a470-e9159e7ea53c`), one message per finished batch. The user is asleep ("continue testing, do any two or more instance tests too").
Rules and batch mechanics: `docs/start_here/GTC4_START_HERE.md` (batch scripts `work/gtc3/batchNN.sh`, copy the last one; lock `py -3 -I work/gtc3/lock.py show|take N|extend N|release`; mi_* kits `--proxy tools/bin/hodproxy/dxgi.dll` unless the kit lacks `"proxy": "ask"`). work/mi_kit tools were refreshed from HEAD at 02:37 (`robocopy tools work\mi_kit\tools /E /XD __pycache__ bin`); zz-scripted-sync is built in mi_kit.

## Done 2026-12-10 (commit b4d17a88 has the rows)
PASS: PM1 (grabs_own 0; T-sense-avoid-iron-maidens closed), puppet_reach (state 7 only at 110 px; none at 120-300), SB2, mi_multi_boss (6a858a2f), mi_online_base (OB1, OB2), roster_pingpong (7406c39d, dll 5d819dd9).
LOOK / partial: mi_menace_rects (LEDGE look, rest PASS), mi_patrol_277 (WAKE PASS, four by-eye LOOKs), mi_status, mi_draw, mi_doors, mi_charlotte (by-eye LOOKs, shots in work/hodsense_1206/runs/).
FAIL: mi_online_scripted = real proxy bug (guest's think:instead bat paces independently, 254 compared logs; do not rerun until fixed); mi_mirror_rate (netprobe dll, 2929 of 3217 records received = 9% loss, no reordering, no queue drops; kit says "plays start and stop apart", 253 to judge).

## Open
- C-online-sync-desync (mi_online_sync.json, OS1-OS3): never run live, calibrate first (254).
- Not runnable: Windows Sandbox kits (Steam sign-in is the user's), ON1 of timelimit_setup, C-em-283, C-proxy-host-budgets.

## Two-PC / Windows Sandbox (user OK 2026-12-10 12:40 "ready for windows vm testing, steam on"; box id 56bb4275-e4d2-4daa-8e1e-b4c08fea7400, Steam user <steam account 2>, never close it)
Staged 12:41 (`stage.py remove; host; level twopc; box`, box `setup.ps1`/`block_lan.ps1` via `wsb exec ... -c 'cmd /c "powershell -NoProfile -ExecutionPolicy Bypass -File C:\share\box\X.ps1 > C:\share\X_out.txt 2>&1"'`; plain wsb exec prints nothing). Host+box Mod Loaders have collision-shapes (ELEF) turned on.
Per launch: `py -3.12 -I -X utf8 work/steam_sandbox/prelaunch.py R1` (starts both games), then `bash work/gtc3/run_R.sh R1 <hostpid> <proxylog> <gamelog>` (or `bash work/gtc3/chain.sh R1 R2 ...`; results in work/gtc3/batch62.log + batch62_Rn.out). After the last launch: `prelaunch.py stop`, ctl.py kill-game / box kill_game. Commit ade1fd13.
R1 live (13:15-13:20): C0 PASS; C1, L1 LOOK; **C2 time limit online PASS** (180 s on both, clocks 180, stage ended on both); C4 FAIL (the bot killed no skeleton in the pen: autoplay can't reach/hit it, hunted 0); C3/C5/C6 NEEDS (10 min voices; probe).
R2 and R5: prelaunch FAILS: the box game launch / join is refused with HTTP 400 (R2 turns the box's ELEF off, and the host Mod Loader's launch then refuses: "Two-PC online test needs the game mod Enhanced Level Editor Features"; R5 join 400 after a stale joined state). Needs a decision on how R2 can launch with the guest lacking the mod (Match/skip option in the loader API?). R4 needs `stage.py level f6` first and its chapter number (chapter 13 is a stale editor Play copy HoDEditor_21; zz_twopc is chapter 12). R3 needs two local instances (not an online room). Not run: ON1 of timelimit_setup (kit with setup.source game_setup_v060), C-online-steam-two-pc.
Known: `hodsense play` needs --player 9 (host) / 10 (box) online (hodsense owner: pick the local slot itself).
