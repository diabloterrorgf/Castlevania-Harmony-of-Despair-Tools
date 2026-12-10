# Two-PC online tests (window C): start here (2026-12-06)

**Status:** the folded kit `work/hodsense_1206/kits/two_pc_folded.json` (generator `make_two_pc_folded.py`) is built and committed
(`run --check` + `--selftest run` ok); NOTHING has run in a game yet; no results recorded. Waiting for a lock slot from
Main coordinator 16 (`local_0dfb3c25-6c44-4e78-ab75-c1e80fa77341`; was sixth in coordinator 15's queue). Report to it with SendMessage.
Rules: user rule "runs that aren't testing Game-sense are forbidden" is lifted only for kits folded into autoplay (done); never close the
Sandbox box; no host driver installs; no firewall rules; a launch that can't reach the box = ERROR (network/firewall), not FAIL.

**BLOCKED 2026-12-07 09:05 (owner: session 51):** the PC rebooted at 02:29, so the Windows Sandbox box and its Steam sign-in are gone
(`wsb list` empty). Every launch needs the box. To unblock: start `work/steam_sandbox/steam_box.wsb`, **the user installs/signs in to Steam
in it with the second account**, then restage (below). Nothing has run; the lock was not taken.

**SKIPPED (user in chat, 2026-12-07: "Skip two-PC"):** don't ask for the box again or queue these kits unless the user reopens
two-PC testing. The checks stay unrun (not PASS or FAIL).

**Scripted steps left (2026-12-07, user: almost none):** the lobby finalize/ready/start is now Game-sense `lobby start` (was hand-timed `select --row 1` presses). Still hand-written: the menu walk to page 14 (`goto`/`select --row`, Game-sense menu commands, rows unverified), the box Quick Match presses (`box_hs`), loader REST calls (`ml`: launch plumbing, not gameplay), R3 `with_pad` RT presses (the dual crush input; `act dualcrush` exists but is single-instance), swap_proxy runs. No fighting or walking is scripted: play does it.
**Kit launches:** R1 (C0 ping, C1 Online dialog by API, L1 lead-in, C2+C4 one play on both instances), R2 (L2 guest ELEF off, C7, C8),
R3 (Dual Crush CV1/CV2), R4 (L4 + F6V online voices, reserve 63's ask), R5 (L5 NETPROBE dev proxy on both, MR mirror rate, MRX restore).
C3/C5/C6 stay `needs` (fold notes in the kit). Planned order: R1, R2, R4, R5, R3.
**Unverified (calibrate in the first live run):** the lobby lead-in menus (Co-op row 0, Create a Team row 2, Create Team row 5, lobby
page 14 row 1 Finalize, then Start; chapter row not learned: twopc = chapter 13, zz_f6boss = chapter 14).

**Staging (already done; redo after any commit that changes tools or levels):** `stage.py host` (once), `stage.py level twopc`,
`stage.py level f6`, remove `share\game` + `share\kit`, `stage.py box`, then in the box through `wsb exec --id <wsb list> -r ExistingLogin -c
"powershell -NoProfile -ExecutionPolicy Bypass -File C:\share\box\setup.ps1"` and `...block_lan.ps1` (block rules already in the box).
Test toml has netplay_enabled. Host copy is always `recomps\wrexxial\game_st1` (one fixed path). The box was staged and signed in
(Steam user <steam account 2>) at 19:00; check `share\out\ready.json` and `ctl.py box ping`.
**Run:** take the lock (`py -3.12 -I work/steam_sandbox/lock.py take 90`, title "GAME TESTING - ..."), `hodsense.py run work/hodsense_1206/kits/two_pc_folded.json --lock-ok --launch R1`
(see tools/hodsense/KITS.md); release + title back after. Results go to game-test-results.md + TEST_STATUS_INDEX.md (Edit only, private index via `tools/safe_commit.py`).
Commits so far: 677a9de9, 699e180e, 5ed9214e, 104a1110, 6b7530e1, 3fd85ef0.
**Remaining offline idea:** the PLAN.md mod lists are updated (ELEF v11); C3 voices-by-matcher and C5/C6 (probe on both machines needs a Match API step) could still be folded.
