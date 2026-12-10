# Stage gimmicks for navigation (Game-sense nav, T-sense-nav-gimmicks)

**Status 2026-12-06:** facts from code and files. Nothing here is game-read yet; the G3 kit
`work/hodsense_1206/kits/gimmick_gamecheck.json` checks it. The inventory of every base stage's traversal gimmicks is in
`work/hodsense_1206/gimmicks/` (INVENTORY.md, inventory.json; G1). Tags: [code] read in the recompiled code,
[files] from the stage files, [game] seen in the game, [guess].

## Two ways a gimmick changes where the player can go
1. **Cells in the override layer** (stage +24, one byte per cell; the cell read takes it before the hit2 cell when it
   is non-zero) [code COLLISION_SHAPES.md "Direct readers"]. Its only writer is `sub_823C21A8`, called by
   attackBreakWall, bossDoor, cell (cellController's cells) and fafniFloor [code: calls to 0x823C21A8 in
   `work/re/notes_gimmicks/cls/*.txt`]. Game-sense already sees these: `Grid.from_memory` merges the layer.
2. **Collision objects**, which the floor and wall probes test before any cell [code COLLISION_PROBES_FLOOR.md §3,
   COLLISION_PROBES_WALLS.md §5]. The objects are kept in per-area lists:
   - stage (0x8291D918) +4/+8 = a vector of list pointers, one per area (the room byte);
   - each list +20/+24 = the object pointers;
   - object +0 is an id, +4 flags, +8 a shape;
   - flags: 0xC0000000 = disabled, 1 = met by the floor probe, 2 = met by the ceiling and wall probes, 1 without 2 =
     one-way;
   - shape +4 = type: 1 box (floats +8/+12, +16/+20), 2 circle, 3 quad.
   Gimmicks that don't write cells (moveFloor, elevator, shutterV/H, drawBridge, turnFloor, ...) are expected here
   [guess, settled by G3 GS1/GC1]. `hs_nav.solids_of` reads the lists, and `nav solids` prints them twice, 1 s apart,
   named after the nearest stage-file gimmick. `NavMap(solids=...)` stamps the objects in as cells: a solid one fills
   its box with 0x03, and a one-way one puts 0x01 on its top row. Autoplay plans with the objects that stay still over
   0.5 s (`still_solids`).

## Collision codes 0x25 and 0x35 are ledges, not spikes
The player's hazard check (8244BB88) needs 0x04 set, 0x08 clear, no slope, and piece (c >> 4) & 3 of 0 or 1
[code, memory note game-collision-bits]. So 0x25 and 0x35 are full-cell ledges, like 0x01. `hs_nav.hurts` and
`hodsense.code_class` counted them as hazards until 2026-12-06. Chapter 1's room 42 is built from them, so the nav map
from the start reached only rooms 41, 42 and 47. With the fix it reaches 48 too [files: `gimmicks/ch1_reach.py`].

They are **wheel floors**: a player standing on one is pushed along it, 0x25 left and 0x35 right, toward the wall
spikes in Chapter 1's rooms 10, 42 and 44 (the user's "spinning wheel room") [code, not yet checked live]:
- `82454C78` classes the floor under the feet (0x25 class 7, 0x35 class 8); `82457B80` stores it each frame at player
  +0x960; `82458C58` (from the movement step `82458448`) then moves x by step * 60 (const at 0x821C3000): 1 px a frame.
- Standing, walking and from the landing frame on. Position only, so a jump takes none of it. No push while the player
  object's vtable slot +652 returns 2 or 3 (which states those are is not read).
- `hs_nav.carry` / `CARRY_V` model it: walks cost 30 or 150 px/s, `settle` does not wait on such a floor.

## Chapter 1 from the start (room 41), from files
- **41 -> 33:** a 4-cell gap in the ceiling (x 1104-1167). It is reached only from moveFloor #58 (x 1184, between
  y 2200 and 2304, 40 px/s, back and forth): a lift step. Needs a ride move.
- **48 -> 44:** two 256 px pits with spikes (cols 115-130 and 139-154, row 145) on either side of a pillar. That is too
  wide for Soma's jump, and no moveFloor is placed there. What spans them is not known yet. It is not the drawBridge:
  that one is hard-wired at (1383, 1192), far from x 1840-2464, y 2320 [code WATER_ARMC02_LEDGES.md §2, drawBridge
  shape 823B0F48].
- **Gates on the way to the boss (room 9):** shutterV #111 (x 2512) is opened by switch #110 in room 35. bossDoor #106
  is opened by footSwitch #105. A gimmick's parent is the earlier gimmick one "+" shallower in the set file
  [files, G1].

## Switches (triggers)
- A lever `switch` is used by hitting it: "when the switch is hit, the hatch opens" [code WATER_ARMC02_LEDGES.md §1.1].
  Its w0 only picks the look (1 lever, 0 stub) [code GIMMICK_PARAMS.md]. Chapter 1's water switch has w1 = 1, "one use",
  and w2 = 0, starts off [code WATER_ARMC02_LEDGES.md §1.1 item 4]. A switch that is not one-use flips its child each
  hit [guess from the elevator's on/off pairing, WATER_ARMC02_LEDGES.md "Shipped uses"], so a second hit can close a
  gate again: hit once, then look.
- **A lever is used at a button prompt, not by attacks** (RE 2026-12-06, after game GS3: a hit and Up at x 1145 did
  nothing). With w3 and w4 both set, set-up 823A7B80 builds the box x +-w3, y-w4..y (y first snapped to the floor
  within 64 px). While idle (+0xE4 = 2), 823A7D70 -> 82372980 checks whether the local player's point is in the box;
  facing is not checked. Inside, message 262 to the player opens a prompt (82460B38 -> 825A0E88; its handle is
  player +0xB98, -1 for none). A confirm after the prompt's 0.2 s appear animation sends 521 back; 823A8158 stores the
  player at +0x110 and the update goes 3 (sound 230) -> 4, flips +0xEA and sends 522 to its children [code]. The
  confirm button is RT [guess: same as mirrors and items; not read from 825A0970]. The 8 px hurt record seen at a
  lever plays no part [guess]. Game-sense's `use_switch` presses RT at the prompt first.
- A switch sends on/off (message 522) to its own children only [code WATER_ARMC02_LEDGES.md §1.1].
- attackSwitch and menuSwitch: w0 (menuSwitch w0, w1) is the size of the zone the player must touch
  [code GIMMICK_PARAMS.md]. footSwitch: stood on [guess from its name]. searchSwitch: see GIMMICK_PARAMS.md
  "searchSwitch Needs".
- Autoplay's plan [design]: when no room it wants is reachable, go to an untried switch it can reach, hit it once,
  wait, read the collision objects again, rebuild the map and plan again.

## Open (next)
- Ride edges: board a moving floor where it stops, stay on it, and get off at the other end, using its live position.
- Trigger edges: a lever switch is used how (attack, Up)? Its reach box comes from words 3/4.
- What a G3 run shows about the objects' flags and boxes.
