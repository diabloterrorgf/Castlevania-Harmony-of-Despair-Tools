# Catacombs online test kit: 279-282, 286-288 (batch item for Game Testing)

Follows GT-2c (3319d253): 285 PASS, but the players start in the walled start shaft and never reach Cerberus.
Owed text: `owed-game-tests.md` 278-288. Older recipe: `work\game_testing\recipes\cotm_online.md`.

**v2 (2026-12-05):** the starts are now inside the boss room. In GT-2c2 (runner 5), the v1 starts in the corridor
faced the left boss door, which stays shut until Cerberus dies. Already judged from the v1 corridor: 282 PASS, and 286
for the corridor worm and bomber looked the same on both.

## The kit
- **Chapter:** `work\catacombs_online_kit\Catacombs-test-start.hodchapter` (v2 md5 8a82ce80...; v1 was 2e257ad1...).
  It is the tester's real "The Moonlight Within" (Downloads, md5 65e5a3d4..., read only) with three changes in both
  set files, made by `make_kit.py --check`:
  1. All six starts are inside Cerberus's boss room (room 24, between the boss doors at x 2256 and 2784), on its floor
     at x 2300-2380, y 1247, facing right. Cerberus is at (2536, 1246), about 160-240 px away. It may wake at once.
  2. Boss HP is x0.04 and ordinary-enemy HP x0.25, so Cerberus has about 80-100 HP. If its bar shows far more,
     Cerberus counts as ordinary (about 500): note it and fight anyway.
  3. One extra Poison Worm (ceiling, x 1990) and one Skeleton Bomber (floor, x 1930) at the corridor's left end. They
     can't be reached from the v2 start, and 286 for them was judged on v1.

  Its title is "The Moonlight Within (test start)" and it gets its own uuid, so it installs beside the original.
- **Install:** same as GT-2c (`work\game_testing\gt2c.py`). Point `CATA` at the kit file, run `mods` first
  (cotm-enemies) and then `chapters`. A free chapter number is taken. Use that number in the Create Team chapter row.
  Proxy: the kit's HEAD proxy (has the enemy position record).
  **Replacing v1:** in the kit's Mod Loader, uninstall and remove the v1 entry (same title) first, then install v2.
- **288 only:** run `old_dxgi_inst2.py` with py -3.12 (it has psutil). It needs `prepare` and `swap` (see below).

## Runs
Two instances, `gt_up --keep-up`, A = instance 1 (host), B = instance 2 (guest, Quick Match), Soma or Alucard, normal
difficulty. Take tiled shots at scale 0.5 on both, as in GT-2c. Keep both `hodproxy.log` files from every run.
Cerberus dies once per stage, so each fight below is its own stage start. Both players start inside the boss room and
can't leave it until Cerberus is dead.

**Run 1 (B fights, A watches): 282 (re-check), 279, 286, 287a**
1. **282**, at stage start: shoot both screens and the map.
   PASS: no boss chest at (2526, 1247) on either screen, and no cerbs `first dying` / `first death` line in either log
   before the fight (`grep -i cerbs`). v1 already passed this.
2. **279**, at stage start: shoot both screens.
   PASS (current build): Cerberus stands in the same place on both. 0.6.1's report said it could differ: record what
   is seen either way.
3. **286 (boss room):** if Cerberus stays idle, both stand still for 30 s with shots every 3 s, and nobody attacks.
   If it wakes and attacks at once, take the 30 s of shots during the fight in step 4 instead.
   PASS: Cerberus is in the same spot on A and B in every shot pair (a lag under ~0.3 s is fine). FAIL: a gap that
   keeps growing, or Cerberus jumping back and forth.
4. **287a:** B fights Cerberus while A watches.
   PASS:
   - It is in the same place on both screens.
   - Its HP bar falls on both.
   - It dies on both at the same moment: the cerbs `first death` line in both logs, shots ±1 s. "Once" is judged
     from the shots and the chest, since the log line only prints the first time: no second death animation and no
     second chest.
   - The chest appears only then, on both.

**Run 2 (A fights, B watches): 287b.** Same as step 4 with the roles swapped. Same PASS.

**Run 3 (B fights, A stays at the room's far left by the shut door, x ~2300, never attacking): 280.**
"A away from the boss room" can't be done, since the doors are shut. This is the closest version: A doesn't take part.
PASS: A's log shows the death (type-9 / `first death` for cerbs) at the moment B's does, and the chest is there for A.
If Cerberus kills A, note it: the check is Cerberus's death line, not A's.

**Run 4: 281.** Run 3 with A and B swapped. Same PASS.

**Run 5 (288, old proxy on B):**
1. After the installs and module builds, with the lock held and before launching, run
   `py -3.12 -I old_dxgi_inst2.py prepare --fresh`. It makes `recomps\wrexxial\game_mi2`: hard links to game_mi, with
   the 0.6.1 release's dxgi.dll, and without logs or the top user folder.
2. Launch with `gt_up`, then run `py -3.12 -I old_dxgi_inst2.py swap`. It restarts instance 2 from game_mi2 with the
   same command and environment, and prints the new PID. The 0.6.1 proxy has no instance support, so `swap` first
   copies instance 2's own `harmonyrecomp.toml` (online name, ports, xinput) over `game_mi2`'s copy. That proxy also
   ignores `HOD_PAD` and `HOD_GAME_PORT`: if B takes A's pad or fails to join, note it. That counts as an old-build
   limit, not a 288 FAIL, as long as nothing crashes.
3. B re-joins by Quick Match, A starts the test chapter, and both play 60 s with Cerberus in the boss room.

PASS:
- No crash on either side.
- A's log has `online role host`.
- B's old proxy log has no `online role` line. It is under `game_mi2\hodmods\` or the instance folder.
- B's enemies act on their own (they may differ from A's).

Stop B by the PID that `swap` printed, never by window title: the old proxy may not add "Instance 2" to the title.
Then delete `game_mi2` (`rmdir /s` removes only the links).

Write the results to `game-test-results.md` (append) as "GT-2c2" lines per item, and mark the items in `owed-game-tests.md`.
