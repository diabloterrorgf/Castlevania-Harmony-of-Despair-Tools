# The Moldy Corpse (`matan0`), its own AI decoded (2026-11-29)

Read in TU2's image (`tools/ppc.py`). [seen] unless marked [inferred]. Used by
`tools/hodlib/ai_originals/basegame_matan0.json`. Units: px, px/s, s. No level-editor placement settings (no
FLAG_FIELDS entry). Collision and gravity of its own; turning through its face helper 0x8232F5A4.

## Object

- Think 0x8232ED70: state +0xF3A4 (jump table, 0-8: 0 start, 1 buried, 2 rise, 3 stand, 4 walk, 5 turn, 6 gas, 8/9
  death), sub-state +0xF3B8 (+0xF4D8 for the gas's sub-states, enemyai.OWN_WAITS).
- Its gas: vt+0x6C past animation 7's frame 10 (attack own 1, as it exists: OWN_BESIDE).

## Tests

- **Range 0x82330848:** the target within the given x range either side; y: from its y - 100.0 (0x821C4464, with a
  -20.0 offset 0x820F8CDC [which point: not decoded]) to its y + 80.0 (0x821D64D0) [bounds: inferred from the
  constants' order]; two room queries (`sub_823C3150`) that must match (its room and the target's).
- **Walls / ledges 0x82330B90:** its own sweep; vx 0 when it fails (it stops, it doesn't turn).

## States

- **1 buried:** range test (200) -> 2.
- **2 rise:** animations 1, 2, 3 (three loops, the rising effect; sound 0x63 at 0x8232F040 once the loop count is
  past 2 [inferred: the third loop's end]), 4, 5, each to its end; -> 3.
- **3 stand:** at least 1 s, then the range test -> 4.
- **4 walk:** animation 6; speed 10 px/s, +3 a frame on ticks up to 18, 35-50 and past 64 of its clock (sprite
  inner +0x14, 1/60 s ticks, 0x8232F1BC; not the key frame, 27-30 here), back to 10 on the others; each frame RandInt(0, 100) == 0 with the player behind -> 5; RandInt(0, 100) == 0 within 100 px -> 6.
- **5 turn:** animation 8 to its end, faces, -> 4.
- **6 gas:** animation 7, its gas past frame 10, -> 4 at the end; sound 0x64 at 0x823302EC [inferred: its breath].
- **8 / 9 death:** voice "VX_MOLDCORPS_OUT" (by name, 0x8232F834), animation 9, its body parts (0x8232FA00) fly off,
  fade.
