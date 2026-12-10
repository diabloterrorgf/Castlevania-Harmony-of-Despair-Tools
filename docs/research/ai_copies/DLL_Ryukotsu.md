# Ryukotsuki (`DLL_Ryukotsu`), its own AI decoded (2026-11-29)

DLL image base 0x8BF00000 (shared by the four DLC bosses). Offsets decimal (DLL mirror object). [seen] unless marked.
Builds on the earlier pass (the JSON's sources); this pass added the sounds, the room rule, Hard and the 16 px steps
as position jumps.

## Init 0x8BF11B38

- HP thresholds: +17688 = 80 % of max HP (form 2), +17692 = 60 % (form 3). Speeds table 0x8BF31188: pause 0.4 s
  (0.3 on Hard = s16 = vt+64, the +560 flag), walk 59.94 (89.91), hop vy -299.7 (-329.67), form-2 walk 29.97,
  third-form step 16 px. Start point +17704/+17708.

## Think 0x8BF11FF8 (jump table 0x8BF01D28 over +17600)

- 0 wait 0x8BF13060: +545 == +544 once, then 1 s -> 2.
- 2 form 1 0x8BF13138: hop repeated while its count <= 1, else (Rand >> 3) & 3 avoiding the last move; walk 1 s;
  hop vx = side * 3 x walk, vy = hop vy; vanish (flicker, unhurtable, x = 3724 + n * 62.2857 of its stage at 0.75 s);
  breath (shot 11/4 at 0.5 s).
- 3-4 burst 0x8BF137D0 / 0x8BF13938 with 0x8BF129E8: **sound 40**, 1.5 s, anim 2, **sound 53**, 1.5 s, anim 3,
  **sound 53** [the exact frames of the two 53s: inferred], 1 s.
- 6 form 2 0x8BF13A38: walk 29.97 px/s 1 s; breaths at 0.5 - 15/59.94 s, from (16, -34) or (16, -17).
- 7-8 second burst 0x8BF13EF0 / 0x8BF14030 (sound 40); reform at the start point, facing left.
- 10 form 3 0x8BF14140: weights 0x8BF01E8C (100 / 400 / 250 / 250 of 1000) with the repeat rules; 0x8BF14800
  16 px position steps; 0x8BF14858 slam (**sound 301**; on Hard a falling object 0/88 above the player); fire fan
  0x8BF14AE8 / 0x8BF14D08 (11/4 from (50, -130)); rain 0x8BF15138 / 0x8BF15210 (0/86, 0/88, 0/89 at spaced x of
  its stage, x 3710-4180).
- 11 dying 0x8BF14700 (its own).

## Form 3 side rule (2026-12-09, T-em-ryukotsu-form3-face-rule)

Read in the recomp (`dll_ryukotsu` recomp.0.cpp 5403-5929, sub 0 of 0x8BF14140, authority branch) [code]; words read
from the DLC module: 0x1CE0 = 4055, 0x1D48 = -1.0, 0x1E88 = 1.0.
- Player x (+156) > his x (+164): side +17640 = +1.0 and the move is the fan (3); no weighted pick, no repeat rule.
- Else: rand % 1000 < 700 -> side -1.0 (toward the player), else +1.0 (away); then **x < 4055 -> side *= -1** (turned,
  not forced right: left of the line he faces right 70 %, left 30 %).
- After a slam (last move 2): x < 4055 -> a step (1), else fan / rain 50/50; then the slam repeat rule (80 % / 10 %).
- His turn 0x8BF12550 draws part 0 unflipped for animations 4-10, so he looks left all form 3; the side only moves
  his 16 px steps. Steps 0x8BF14800: next = x + 16 x side; next outside 3880-4170 -> side *= -1 and the step goes the
  other way (no second check: outside the band he moves away from it).
- His form-3 start is his placement: the burst 2 puts him at +17704 / +17708, written by his placement method
  0x8BF11E20 (`DLL_Ryukotsu_OWN_STATE.md` §2). His stock placement is (4128, 768) in room 3664-4288
  (`BOSS_STAGE_DEPENDENCIES.md` §6.3): right of the line, inside the band.

The preset copies the side rule, the after-slam step and the step band. In a copy's room the line and band are the
same share of the room as in stock [inferred], computed from `room_left` / `room_right` as RoomXScope maps the words
for his own code. Not copied: a vt+64 test [meaning unread] that lowers the second-slam chance to 30 % and, after a
fan, picks the fan again when vt+600 < 0.4 x vt+604 (0x1CDC). The start point is not moved (the original reforms where placed, not at a fixed stage spot), so the
Level Editor's level check asks for a clone between the mapped 4055 line and band edge (63-81 % across his room). Live
check owed: C-em-ryukotsu-form3-face.

## Sound call

`0x8BF17378(this, id, &pos)`, the sound vector +236 push. Ids: 40 burst, 53 rebuild, 301 slam.

## New shots

- Ryukotsuki fire: shot type 11, id 4 (DLC "Ryukotsuki" pack, `DLL_Ryukotsu`): its breath and fire fan. Script:
  `shoot "ryukotsuki fire"` (the breath, argument 0); `shoot "ryukotsuki fan lead"` / `"ryukotsuki fan"` (the fan's
  fireballs along the shoot's angle: "Form 3 shots" below).
- Ryukotsuki rocks: shot type 0, ids 86 / 88 / 89 (same DLC): the slam's falling blade (88) and the rain. Script:
  `shoot "ryukotsuki rock" from X, Y` (88 with argument 2; X from the player's x).

## Form 3 shots (2026-12-09, the copy's aim)

Read in the recomp (`dll_ryukotsu` .0 6092-6719 = 0x8BF14D08, .1 5632-6354 = 0x8BF14858 / 0x8BF14AE8, .1 6356-6971 =
0x8BF15138 / 0x8BF15210; `dllshotfumaryukotsushot` .1 2277-3101, its setup 0x85411AC8) [code]; words read from the DLC
modules.
- **His fire's argument** (request +32, four bytes): the top one a sound at the shot, then the bounces (off walls and
  floors, 0x85412370 [outline]), the angle in 2-degree steps from straight right, clockwise (y down), and the mode: 0 the
  form-1 breath (150 px/s straight ahead along the request's facing +24, with a trailing mode-1 flame), 2 the form-2
  breath, 3 / 4 the fan's fireball (150 px/s along the angle; 4 the big one), 5 Hard's spray (75 px/s). The request's own
  velocity is not used. Form 1 sends 0x01000000, form 2 0x01000002.
- **The fan:** aimed at his pick (sub 0, 0x8BF14AE8, the player's +156 / +160 then): aim = atan2(player y - (y - 130),
  player x - (x - 50)); three angles aim + 0..29 degrees more than -50, -15 and +20, cut to whole degrees and halved
  (+17633..+17635). On Hard 30 % of fans are ten shots at fixed angles 210-330 degrees, mode 5, instead. At the fire
  (animation 8, 0x8BF14D08) three requests from (x - 50, y - 130): 0x01020004 | angle << 8 first, then 0x00020003 | angle
  << 8 (Hard 0x01030004 / 0x00030004); +24 from his side +17640; power his attack x 1.2 (0x1CF4); flags 0x4000100A
  (0x4000900A for mode 4). His side only picks which way he steps: the fan aims at the player either way.
- **The rain** (0x8BF15138 picks n = rand % 3; 0x8BF15210 fires at animation 8): n 1: shot 0/88 argument 2 (the falling
  blade), velocity 0, at the player's x + k x 60 (k = 0, 1, -1 .. 4, -4) where that is inside 3710-4180, y - 160; n 0: one
  0/86 argument 0 (the Decapiclops' soul shot) from (x - 100, y - 130), its velocity toward the player; n 2: one 0/89
  argument 0 (Chimyriad's) from there, velocity (-1, 1).
- **The slam** (0x8BF14858): on Hard only, as the wind-up 7 ends: one 0/88 argument 2 at (player x, y - 160).

**The copy until 2026-12-09** (run `form3_face_20261209-184749`): its fan was `shoot "ryukotsuki fire"`, argument 0, the
form-1 breath: one fireball straight along its facing 130 px above its feet, over the player's head (its play report's
attack boxes 0x4000002A at y -136..-128 and 48..280 px ahead; video 130-132 s); its rocks, `shoot "ryukotsuki rock"`
(0/88 argument 0: the Oxocutioner's player-soul mode), sat at the map's top-left corner (boxes 0x4000003A at world x
-44..-12, y -31..1). **Now** (`hodai_vm.h` shot_arg / shot_at_target, both engines): `"ryukotsuki fan lead"` /
`"ryukotsuki fan"` send the fan's arguments with the shoot's direction (and Hard's bytes); `"ryukotsuki rock"` sends 2
and its `from` X counts from the player's x. The preset aims at its pick and fires the three with his spread, drops the
blade rain at every rain and the slam's blade on Hard. Not copied: Hard's ten-shot spray (over the AI's 3 shots a
frame / 8 a second), the soul-shot rains, the ninth blade (8 a second), the power x 1.2 and the flags.

## Shot start point (2026-12-07, Reserve 156)

Read in the retail module (`hodxex.exe` flat image, capstone); "X ahead, Y down" as the Enemy Maker's `shoot ... from X, Y` (side = its facing, +1 right). The copy preset uses it.

- Form 1 breath (0x8BF1327C): (x + side * 8, y - 16) (0x8BF01DA0 = 8, 0x8BF01E80 = 16): `from 8, -16`.
- Form 2 breath (0x8BF13B88): (x + side * 16, y - 34) in its move 2, y - 17 in move 3 (+17604; 0x8BF01D98,
  0x8BF01D9C): `from 16, -34` / `from 16, -17`.
- Form 3 fan 0x8BF14D08: (x - 50, y - 130) whichever way it faces (0x8BF14F8C, not times side): the preset
  picks `from -50, -130` facing right, `from 50, -130` facing left.
- Rocks: the slam's blade over the player, the rain's at the player's x + k x 60, both 160 px above his feet:
  `from K, -160`, which for `"ryukotsuki rock"` counts from the player's x (2026-12-09).
