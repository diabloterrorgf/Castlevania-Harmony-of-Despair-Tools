# Multi-instance checks through Game-sense (2026-12-07)

Status: run live 2026-12-07 (M1, M2, M3, M6; b8392e06, 2e738111). Room join, host start, chapter pick
(`lobby create --chapter`, Create Team form row 4), no-focus, covered-window pads, C2, net_handler and 2-player
Survival work. Open: C-online-multi-instance-harness and C-editor-survival-solo in
`docs/research/TEST_STATUS_INDEX.md`. The calibration and lobby-chapter gaps written below are closed.
Older chapters in game_mi (their game mods are off in this kit, so they blocked the start) are moved to
`work/mi_kit/aside_chapters` before the level install and put back at the end (`hs_mi.set_aside`). Kit:
`work/hodsense_1206/kits/multi_instance.json` (written by `make_multi_instance.py` there). Code:
`tools/hodsense/hs_mi.py` plus a few hooks in `hs_run.py`.

## Why

User rule (2026-12-06): every game check runs through Game-sense, and a missing ability is added to Game-sense. The old
multi-instance harness (`work/mi_harness.py`, `docs/start_here/MULTI_INSTANCE_HARNESS.md`) drove menus with blind
timed pad scripts (`nav.json`). Its owed cases (`c1`, `c2`, `net_handler`, `c3`, 4-6 instances, no-focus) now run as a
kit, with Game-sense's own menu walks (`lobby create / quick / start`, `wait`), reads and autoplay on every instance.

## Decisions

1. **How a kit names instance n.** A launch whose setup has `"instances": {"n": 2-6, ...}` runs N copies of
   `recomps/wrexxial/game_mi` (kit `work/mi_kit`). Instance 1 is the launch's own game, so every existing step (`hs`,
   `press`, `pad`, `read`, `watch`, `wait`, `shot`) acts on it. Other instances use new steps with `"inst": n`:
   `inst_hs` (any hodsense command on instance n: its PID, its pad and its local player) and `inst_pad` (timed holds,
   hs_run's pad grammar). Logs are `inst<n>_proxy` / `inst<n>_game`. Picked over a separate "box-like" agent per
   instance because the instances are local: a selector on the step is enough.
2. **Instance commands run as their own processes** (`py -3.12 -I -B hodsense.py --pid P --pad BRIDGE --player S ...`).
   In-process hodsense commands capture stdout with `redirect_stdout`, which is process-wide, so two at once would mix
   their output. Separate processes can run in parallel: `with_inst_hs: {"2": "play ...", "3": "play ..."}` on an `hs`,
   `inst_hs` or `watch` step plays several instances at once (folded autoplay), like `with_box_hs` does for the box.
   A `read KIND` command's value is its JSON line. The player is the instance's local player (entity +0x930 == 1)
   when it can be read, else the instance number [guess: join order]; a step's `"player"` overrides it.
3. **Starting and stopping reuses the old harness as a library.** `hs_mi.MiSetup` has hs_setup.Setup's interface and
   wraps `mi_harness.Harness`: `preflight` (no game_mi process running), `start_stack` (kit settings, room-server-only
   search, room server, `padd.py` pads 1-min(n,4) + owner block, kit Mod Loader `--no-browser` with
   `HOD_START_NOACTIVATE` and `HOD_PAD_OWNER`), `write_mods`, `start_instance` (Play / Start Instance / `inst_override`
   for `"override": {"n", "drop", "env"}`), `collect`, `stop`. Mods are written before the starts (the old harness
   wrote a case's mods only after the stage was up, too late for them to load). Every game_mi PID seen during the
   run is stopped by its PID (preflight proved none ran before); the stack by its own PIDs. Nothing is stopped by image
   name, no window is brought to the front, no keys are sent. hodsense's own one-pad daemon (47615) must be down, or its
   pad would take XInput slot 1 before padd's pads.
4. **Pads reach instance n through a bridge.** hodsense's pad client speaks paddaemon's lines (`set A,R` / `reset`).
   `MiSetup` opens one local bridge per instance (127.0.0.1, free port) that passes them to `padd.py` as pad min(n, 4).
   Instances 1-3 have their own XInput pads (read in the background). Instances 4-6 share pad 4: the bridge sends
   `owner 4 n` before each line, under one lock, so only that copy's proxy reads the pad. A sharer whose proxy log lacks
   the owner-mode line fails the step. Validation refuses two pad-4 sharers acting in one step.
5. **Expects.** The old `cases.py` checks are read by the generator. `"all"` and `"others"` become one log expect per
   instance, `"since": "launch"`. Shots become `windows` steps with a `sheet` (every window by PrintWindow, side by side)
   and `eyes` expects. The pose, art and portrait judgements stay `eyes`.
6. **No-focus is a read.** The `windows` step (seconds S) returns per instance: `up`, `fg` (its window is
   `GetForegroundWindow()`), `iconic`, `lit` (more than 2 % of its PrintWindow picture brighter than 16/255), `mean`,
   `fps` (stage clock advance x 60 over S, [guess: the stage clock is frame-stepped, as hs_hits' frame numbers assume]),
   `started_fg` (its window was in front at any 0.25 s sample in `focus_watch_s` after it showed), and `local_slot`.
   Kit expects: no `started_fg`, no `fg`, all `lit`, `fps` > 5 (the numbers are shown; Windows may throttle a covered
   flip-model window: write it down, never front it). "Pads drive covered windows" = the instance's own player moved
   (read status before/after an `inst_pad` walk) while no game window was in front.
7. **Menu cases stay menu steps.** `c3` (roster swap in the room) uses `lobby create` / `lobby quick` and pad steps, no
   stage. `net_handler` and the 4-instance check use folded autoplay on every instance (`with_inst_hs`).
8. **The custom test level (`setup.level` with `instances`, 2026-12-07).** User rule: game tests run in a custom test
   level. The kit's level (`work/hodsense_1206/mklevel_mi.py` -> `run/mi_level.json`: `zz_mi_flat`, flat floor, outer
   walls, no enemies, six player starts at game x 160-400) is made, exported by `work/mi_kit`'s editor and installed by
   mi_kit's Mod Loader (`hs_mi.KitLevel`, in the runner's process, after `preflight` saw no game_mi process and before
   the stack's Mod Loader or any instance starts) as the first free chapter 12-31 (or `level.chapter`). All copies get
   it at once: Play's `--user_data_root` is `game_mi/user`, and every Start Instance / `inst_override` instance's
   `user/0000000000000000` is a junction to `game_mi/user/0000000000000000` (`instances.prepare`), so the chapter data
   the online room needs is the same on every copy. `remove()` (after `stop()`: games and the stack's Mod Loader gone)
   takes it out with the Mod Loader's `forget` (package, list entry, exported file; the editor project when this run
   wrote it). A leftover of an earlier run (an entry with the same export path) is taken out before the install. It
   refuses a game folder that is not `game_mi` or a source install, and a kit whose Mod Loader writes outside the copy;
   `setup.cleanup: false` is refused with a level (it would stay in the shared copy). **Lobby chapter:** `lobby create`
   / `lobby start` do not pick a chapter (the row is not learned), so the `windows` read now also gives, per instance,
   `stage_pos` (u8 GameData+0xFC3: the chosen stage list position, the online-synced chapter [code FAST_PLAY;
   ONLINE_SYNC_AND_DESYNC "Stage"]), `chapter` and `stage_name` (that stage list entry: +0 chapter, +0x10 name),
   `chapters` (the whole list), `level_chapter`, `level_listed` (the level is in that copy's list) and `on_level`
   (selected chapter == the level's). The room cases expect `level_listed` on every instance and, with a stage,
   `on_level` ("MI-LEVEL"), so a room that starts another chapter FAILs by name.

## Kit launches and lock time (estimates; boot ~20-30 s per instance, joins ~30-60 s each)

| Launch | Instances | Cases | Lock time |
| --- | --- | --- | --- |
| M1 | 2, Charlotte mods | room, NF1-3, pads 1-2 on covered windows, C1 (both roles) | ~10 min |
| M2 | 2, `example-debug-inspect` | room, C2, net_handler (folded autoplay 1.5 min) | ~10 min |
| M3 | 2, instance 2 by `inst_override` (one roster uuid dropped) | room (no stage), C3 | ~6 min |
| M4 | 4 | room, owner mode on instance 4, NF1-3, pads 3-4 covered, folded autoplay on all four | ~15 min |
| M5 | 6 | room, owner mode on 4-6, pad 4 handed to 4, 5, 6, NF2-3 | ~18 min |
| M6 | 2, `survival-arena` + the `zzsurvcheck` arena | Survival with 2 players (`C-editor-survival-solo`): arena = MI-SURV-LEVEL, timer, folded autoplay both, Results | ~12 min |

M7 (2, as M6) is Survival on Hard (`lobby create --mode survival --difficulty hard`). In Survival, `lobby start` fails
after 10 s when Finalize Team leaves the page as it is (the game refuses it with one member, `sub_8240B700`).

Each launch also makes, installs and takes out `zz_mi_flat` (about 20-40 s, before the first start and after the stop).

`py -3.12 -I tools/hodsense/hodsense.py run work/hodsense_1206/kits/multi_instance.json --launch M1 --lock-ok --holder "<your lock line>"`
(needs the user's OK and the test lock, like every launch; run one launch at a time).

## Gaps (written into the kit, never dropped)

- **MI-CHAR:** both pick Charlotte in the single player menu before joining. MI-C3 opens Character Select from the
  lobby with `lobby chars --id N [--pick]` (the guest page 13 left row is a guess, not seen live).
- **MI-C2OFF (`needs: build`):** debug off on ONE instance needs per-instance mod options (the Mod Loader gives every
  instance the same).
- **Calibration:** the guests' Quick Match landing page is not learned (`hs_menu.ONLINE_JOINED`). Lobby start order
  (2026-12-07, every launch): host `lobby start --presses 1` (Finalize Team), each guest nav.json's `ready` pad
  sequence (one instance per step), host `lobby start --presses 7` (Ready, Start the Game). [guess] the host's later
  presses don't toggle Ready back off. A stall shows as a named FAIL of `lobby quick` / `lobby start`.
- **M6 arena:** KitLevel forgets older installs of the same level (export path, file name or editor id) and, for a
  Survival arena, every installed zz* test arena (the 12-05 `Survival check`, entry 8eb777c2a745, chapter 14 in
  work/mi_kit), and refuses to install next to any other arena. MI-SURV-LEVEL reads the running stage (stage manager
  +0x0C list index; Survival runs index 0, where survival-arena swaps in the arena), since +0xFC3 means nothing in
  Survival. [code/guess] +0x0C as a list index is from hodlib/survivalarena.py, not seen in an MI run yet.
- **Tunnel (ported 2026-12-10, offline only):** `instances.tunnel: true` + the `netem` step replace the old
  `--tunnel` set-up (hs_mi docstring, KITS.md). The `netmatrix` case itself (its condition table and Recorder
  verdicts) is not ported: a kit writes its own conditions with `netem` steps and checks with reads/expects. [guess]
  the game's room steps (`lobby create` / `lobby quick`) work through the tunnel as with the room server: the old
  harness drove the same nav.json host / join in both modes, but no tunnel run of it is recorded in
  work/multi_instance/results (all say `"tunnel": false`). Unverified live: the loader's online host / launch / guest
  starts under hodsense, Quick Match finding the host through the bridge, guests' slots, the leave restoring
  game_mi's toml. The peak-meter capture is replaced by the `windows` reads.
- **Pad-4 timing:** `inst_hs` subprocesses on instances 4-6 must run one at a time. Validation refuses two of them in
  one step.
- **Lobby chapter row (`MI-CHAPTER`, `needs: learn`):** the level is installed on every copy, but the online lobby's
  chapter row is not learned, so the room starts on whatever chapter the lobby has selected. The room cases' MI-LEVEL
  expect fails by name when a stage is not `zz_mi_flat`; the first live run learns the row (`ui learn` on pages 7/14)
  and `lobby create` then gets a chapter option. [guess] `level_listed` assumes the stage list (stage manager
  +0xCC/+0xD0) is built in the menus as in single player (dev_unlock_lib reads it at the main menu).
