# Multi-instance game-test harness: start here (2026-12-05)

**2026-12-07: the owed cases now run through Game-sense.** Kit `work/hodsense_1206/kits/multi_instance.json` (launches
M1-M5, `make_multi_instance.py`), steps `inst_hs` / `inst_pad` / `windows` / `with_inst_hs` (`tools/hodsense/hs_mi.py`,
design `docs/research/MULTI_INSTANCE_GAMESENSE.md`). This harness is now the library those launches use: don't
hand-run cases with it. Every launch installs the custom test level `zz_mi_flat` into game_mi (all instances share it)
and takes it out at the end; the lobby's chapter row is not learned yet (MI-CHAPTER), so MI-LEVEL fails by name off it.

Status: built, tested offline (16 tests) and game-tested 2026-12-05: boot check PASS, `run 3 --case room` PASS (3 instances,
one room, joins one at a time, same stage ~60 FPS, logs + peak meter collected, closed by PID; results folder
`work/multi_instance/results/20261205-153011`). Menu steps are calibrated in `work/multi_instance/nav.json`. The cases not
yet run in the game (`c1`, `c2`, `net_handler`, `c3`, 4-6 instances) and the no-focus check: `C-online-multi-instance-harness` in `docs/research/TEST_STATUS_INDEX.md`. History: `docs/research/LOCAL_COOP.md` section 5, `game-test-results.md` "Multi-instance Play G1-G4".
**No focus stealing (2026-12-05, Opus; owed: a game check):** the harness never brings a window to the front or sends
keys, so the user can type meanwhile. Games start without the focus (`HOD_START_NOACTIVATE`), tiles sit behind the
user's windows, shots are per-window PrintWindow grabs, and pad 4's sharers (instances 4-6) follow padd.py's owner
block (`HOD_PAD_OWNER`, below) instead of the foreground window.

## One command

```powershell
py -3.12 -I work\mi_harness.py run 4 --case room,c1 --peak 5 --lock-ok     # 4 instances, cases room + c1
py -3.12 -I work\mi_harness.py boot --lock-ok                                # boot check: instance 1 only
py -3.12 -I work\mi_harness.py cases                                         # list cases
py -3.12 -I work\mi_harness.py stop                                          # stop what it started (by PID)
```

`--lock-ok` means: you hold `C:\Users\<you>\Desktop\COMPUTER_TEST_LOCK.md`, your title starts "GAME TESTING - ", and the
user's OK came through the coordinator. Flags: `--no-stage` (stop at the room), `--keep-up` (leave it running for
hand work with `work/gameport_check/mictl.py`), `--peak S` (peak-meter seconds, 0 = off).

What `run N` does (N = 2-6), all from copy `recomps\wrexxial\game_mi` + kit `work\mi_kit` (never the install):
1. kit settings (pad-message-box on, own pads, default output), local room server (`hrnp_server.py`, UDP 47660),
   pad daemon `work/multi_instance/padd.py` (X360 pads 1-4; `xinput` must list them), kit Mod Loader `--no-browser`.
   First it sets game_mi's `netplay_remote_port = 47699` (`mictl.SEARCH_PORT`, every instance inherits it): joiners
   then find the room only through the room server. With the LAN search, members dropped 3 of 13 joins; with this
   setting, 0 of 10 (`game-test-results.md`, slot 29d). The restart-on-drop retry stays as a fallback.
2. Instance 1 (Play) hosts: nav `to_main_menu` + `host` on pad 1; the room code is read from the room-server log.
3. Instances 2..N, **one at a time**: Start Instance n, boot wait, nav `join` on its pad (1-3 own pads, read by XInput
   also in the background; 4-6 share pad 4: before each pad action the harness writes the instance's number into padd.py's
   owner block `Local\HoDPadOwner`, and only that copy's proxy reads pad 4. A sharer whose proxy log lacks the
   "owner block ... names instance n" line is a FAIL that stops the run, never a focus grab), then wait until the server log shows n members, check no
   window died. A join that does not show up is stopped, the harness waits for the room server's "gone: timed out" line of
   that name (the server keeps the stale client ~30 s; a restarted instance shares its player id with it), then retries
   (up to 3 tries; a WARN step each). Nothing keys off the virtual address (the earlier ".10 rejected" note was wrong).
4. Stage (finalize / ready / start from nav), tile (behind the user's windows, not activated) + shot (each game window by
   PrintWindow, side by side; a window that gives no picture is a grey cell, printed as "blank"), the cases (`work/multi_instance/cases.py`), peak-meter capture.
5. Evidence in `work/multi_instance/results/<stamp>/`: `summary.json`, `inst<n>/` (`hodproxy.log`, `harmonyrecomp.log`,
   `proxy_option_lines.txt`), `room_server.log`, `peak.txt`, `shots/`.
6. Stop: the game_mi processes (by PID from the copy's path), pad daemon (`quit`, then its PID), Mod Loader, room server.
   Never by image name.

## Cases (the owed `work\mp_sandbox\CHECKLIST.md`)

| Case | Checklist item | Notes |
| --- | --- | --- |
| `room` | C0 + v2 online check | all join, same stage, logs show online + peers + pad-message-box |
| `c1` | C1 Charlotte CM6 | both Charlotte mods; kick sequences on instance 2, then roles swap (instance 1): shots `c1_*` show the pose |
| `c2` | C2 `hod.debug.net` | `example-debug-inspect`, Jump on each side; send/receive lines both ways |
| `net_handler` | C2 input-handler rerun | same mod, pad inputs on both; receive on the others |
| `c3` | C3 roster online swap | select screen only (`stage: False`: run it alone); the judgement is slot 32's |

Limits: debug-off on ONE machine only (third C2 bullet) needs per-instance mod options (the Mod Loader gives all
instances the same); the "v2 online check" is read as the `room` case (the coordinator's note does not define it
further). Log regexes in `cases.py` are the best guesses from the notes: a failing check prints the lines it found; fix
the regex from real output.

## One instance with its own mod data (test only)

For checks where two copies must run different game mod data (GT-2a case 2: the other player has no bench entry for
a character). `work/multi_instance/inst_override.py` starts instance n like Start Instance (the kit's own
`instances.prepare/start_env/start_cmd`) from instance 1's command line and variables, read from Play's process with
psutil, then gives it a copy of Play's `HOD_FEATURE_DATA` (in `work/gameport_check/run_mi/features_inst<n>`) whose
`roster.txt` has no line of the dropped uuids (seat, bench, alias, rows) and whose paths point into the copy, and/or
extra variables. Instance 1, its feature folder and the player's files are only read; a refused start writes nothing.
That instance has no Mod Loader game-mods session (no Survival arena, stage times or module writes).

```powershell
py -3.12 -I work\mi_harness.py run 2 --case c3 --no-stage --override-inst 2 --drop-uuid 50000200-3963-40c8-b068-ac8f6a4458fa --lock-ok
py -3.12 -I work\gameport_check\mictl.py inst-override 2 --drop <uuid>[,<uuid>] [--features DIR] [--env K=V]
```

`--inst-env K=V,K2=V2` sets variables for that instance only (an empty V removes one). Tests:
`py -3.12 -I -B work\multi_instance\test_inst_override.py`.

## Running in the background (2026-12-05)

The user works on this PC during tests, so nothing here may take the focus: no `SetForegroundWindow`, no synthetic
keys (`test_mih.py` NoFocus checks the sources). How each part works unfocused:
- **Pads 1-3:** `input_backend = "xinput"` (the Mod Loader sets it for own pads) reads XInput whatever window is in
  front; the runtime gates nothing on focus (`LOCAL_COOP.md` section 3).
- **Pad 4 (instances 4-6):** the proxy option `HOD_PAD_OWNER=<name>` (`tools/hodproxy/padmap.h`; only with `HOD_PAD=4f`,
  off unless set) replaces the foreground test: shared memory `Local\<name>`, byte k = the instance reading pad k+1.
  `mictl.ml_start` gives the Mod Loader `HOD_PAD_OWNER=HoDPadOwner`, padd.py holds the block, `mictl.py owner <n>` /
  the harness's `drive` set it. Until the block exists the pad reads as untouched (logged once).
- **Starts:** `HOD_START_NOACTIVATE=1` in the Mod Loader's environment makes `tools/hodlib/procs.start_detached` pass
  SW_SHOWNOACTIVATE, so the game's first window shows without the focus. Off unless set.
- **Windows and shots:** `tile` places windows behind the user's (HWND_BOTTOM, SWP_NOACTIVATE); `shot` grabs each
  window by PrintWindow (PW_RENDERFULLCONTENT), so covered windows still give pictures. Not minimized: a minimized
  window has no picture.
- **Fails loudly:** a pad 4 sharer without the owner line in its proxy log stops the run with a FAIL step; a window
  PrintWindow can't read is a grey cell listed as "blank".
- **Game check** (`C-online-multi-instance-harness`): windows start without the focus; pads 1-3 drive covered windows; owner mode on instances 4-6
  (`run 4`); shots of covered windows are not black; FPS while covered (a flip-model window behind others may be
  throttled by Windows: if so, note it, don't front it).

## Calibrating nav.json

Found: the title eats the first input while "Loading..." shows (about 5 s after START), so `to_main_menu` is `START; w 7000`;
without it the D is lost, A opens Single Player and the instance never joins. Cursors remember their position: steps are for
fresh launches. Host: Multiplayer > Co-op Mode > Create a Team > (form: 5x Down) Create Team. Join: Multiplayer > Co-op Mode >
Quick Match (joins the room, ~30 s). Then Finalize Team (host), Ready (everyone), Start the Game (host).

Recalibrate

Menus: Main menu (Single Player, Multiplayer, ...) > Multiplayer: Quick Match / Custom Match / Create a Team. Joiners use
Quick Match (public rooms are on in the copy's toml). The cursor remembers its position and short taps get missed: use
`hold X 150`. Use `mictl.py pad <i> "<steps>"`, `mictl.py shot <name>`, `mictl.py owner <n>` (4-6: pad 4) by hand, then write
`work/multi_instance/nav.json` (keys of `mih.DEFAULT_NAV`, plus `finalize`, `ready`, `start_game`, `stage_wait_s`).

## Offline tests

`py -3.12 -I -B work\multi_instance\test_mih.py` (step language, pad client vs a fake daemon, the room-log parser on real
log lines, peak parser, log collection, case table, the whole host/join/restart/collect/stop flow against a fake mictl).

## Game run

Boot check, then one short `run 3 --case room` (and `c1`/`c2` when the mods are in the kit's Mod Loader). Needs the lock
and the user's OK (ask coordinator 14). Slot 32 (Roster online swap) uses `run 2 --case c3 --no-stage` after its own
roster package is on every copy.
