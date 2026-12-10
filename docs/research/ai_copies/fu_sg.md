# The Skeleton Gunman (`fu_sg`), its own AI decoded (2026-11-29)

Read in TU2's image (`tools/ppc.py`) with the recompiled C (`harmonyrecomp_recomp.121.cpp` for the sight test's vector
ops). [seen] unless marked [inferred]. Used by `tools/hodlib/ai_originals/basegame_fu_sg.json`. Units: px, px/s, s.
Its placement (start part, sight) is not a level-editor setting (no FLAG_FIELDS entry): no ai_placement file.

## Object

- Think 0x822E2840: state +0xF3A4 (0-2 parts, 3-5 waits, 6 dying, 7 gone), sub-state +0xF3A8, timer +0xF3B0.
- Activation 0x822E2538: sight +0xF3B8 = 320.0 / 368.0 / 344.0 by its start part (from its placement).
- vt+0x6C 0x822E2768: its gun, on the request byte +0xF3BD (attack own 1 sets that byte: its animation stays its own).
- Turning: flips (0x822E3318 / 0x822E3494 / 0x822E35F0, ENEMY_AI.md 4.5).

## Sight test 0x822E37B8 (each frame in the waits)

- +0xF3D8 = its position (+0x60/+0x64), +0xF3C4 (byte) cleared. Room ids (`sub_823C3150`) at its point and at the
  player's point must match.
- Box: y from its y - 48.0 (0x821F89E0) to y + 24.0 (0x821F8950) [which bound is above: inferred, 48 above]; x from its
  x to x + sight when its first sprite's flip (vt+0x74) is 2 (faces right), else x - sight to x.
- In the box: +0xF3C4 = 1 (the wait starts its part).
- 0x822E3648 (between parts): the same-room test only.

## Parts

- **0 (part 1, 0x822E2C30; start 0x822E3210 faces the target):** animation 0 for 2.333 s (its gun at frame 6 of each
  loop: its first sprite's frame, inner +0x58, == 4 clears +0xF3BC, == 6 with it clear sets the request +0xF3BD,
  0x822E2D98..0x822E2DD8), animation 2 for 0.5 s, animation 3 for 2.0 s with vx = +0x78 x 24.0 x -1.0 (its placed facing, which its
  turns don't change), animation 4 for 0.5 s; then part 2, or wait 2 (state 4) without a player in its room.
- **1 (part 2, 0x822E2E30; start 0x822E3370):** animation 1 for 3.667 s: at 0.567 s (0x821DFB68) sound 0x6E, at
  1.667 s (0x821DF980) sound 0x6F (each once, flags 1 / 2 in the sub-state word), via `sub_82599310(id, pos, 0)`;
  animation 2 for 0.667 s; animation 3 backing off for 1.0 s; then part 3 or wait 3.
- **2 (part 3, 0x822E3018; start 0x822E34F0):** frozen 3.667 s, animation 3 backing off 1.0 s, animation 4 0.667 s;
  then part 1 or wait 1.
- **3-5 waits:** animation frozen; the sight test starts parts 1 / 2 / 3.
- **6 dying (0x822E2884):** a timer; every 0.06 s sound 0x38 (sparks); fades by 0.02 a frame; then gone (7).
