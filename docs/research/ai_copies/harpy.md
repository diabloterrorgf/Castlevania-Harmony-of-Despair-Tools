# The Harpy (`harpy`), its own AI decoded (2026-11-29)

Read in TU2's image (`tools/ppc.py`) with the recompiled C (`harmonyrecomp_recomp.32.cpp`). [seen] unless marked
[inferred]. Used by `tools/hodlib/ai_originals/basegame_harpy.json`. Units: px, px/s, s. Its carrying flag comes from
its activation/placement, not a level-editor setting (no FLAG_FIELDS entry): no ai_placement file. No collision of its
own; turns through `sub_82242A88` (ENEMY_AI.md 4.5).

## Object

- Think 0x822D3590: state +0xF3A4 (0 start, 1 idle, 2 hover, 3 kick, 4 throw, 5 feathers, 6 dying), sub-state +0xF3A8.
- Flap bytes +0xF3DA (up) / +0xF3DB (side); carrying +0xF3D8; requests +0xF3DD (feathers) / +0xF3DE (throw).

## The flight (states 1 and 2)

- Every frame: when vy < 100.0 (0x821C4464): vy += dt x 90.0 (0x821DAB1C): it sinks, at most about 100 px/s.
- `sub_82242960` then, when its animation's frame (sprite +0x14) is 0x13..0x15: +0xF3DA -> vy = -60.0 (0x821F97A0);
  +0xF3DB -> vx = +70 / -70 by its heading. The bytes are set from its position: in state 1 against its spawn point
  x +-80 (0x821F9230 / 0x821F8D30) plus RandFloat(-20, 20), y -20 / +20 (0x821F8B00 / 0x821F8990) plus RandFloat(-20,
  20), and its room (`sub_823C3150`); in state 2 against the player: x +-100 (0x821F8F10 / 0x821F8D10), y -30 / -40
  (0x821F8C30 / 0x821F8E80).
- Its animation rate follows |v| x 0.01 (0x822D53E4..0x822D5430).
- State 1 -> 2: `sub_8224EEB8(-150, -100, 150, 100)` (with its sight test).
- State 2 attack pick at its animation's cycle end (+0x4A, 0x822D4C38): the box again, RandInt(0, 5) == 0, then
  RandInt(0, 3): 0 kick (not carrying), 1 throw (carrying), 2 feathers; else sub-state 0 (a new beat).

## Attacks

- **3 kick (0x822D41E8):** animation 1, a point 30 px to the player's side, flies at 100 px/s (vector 0x821F8F10) until
  5 px or 1.5 s; faces; 0.5 s; animation 5, sound 0x40 (0x822D428C), on at 30 px/s for 0.8 s; state 2. (Sub-state
  3: the push runs the whole 0.8 s; sound 0x40 plays once, flag +0xF3DC, when the kick animation's clock, inner +0x14
  in 1/60 s ticks, is > 25: 0x822D4230.)
- **4 throw (0x822D3CBC):** animation 3, a 70 px point (5 px or 2 s), 1 s, animation 2, wind-up (+0xF3D4 x 0.9, 0.5 s),
  a spin (+0xF3D0 past 2 pi), +0xF3DE: vt+0x6C sound 0x41 and its load (`sub_82481D60`) at 45 degrees, +0xF3D8
  cleared; 1 s; state 2.
- **5 feathers (0x822D38D8):** a 100 px point (5 px or 2 s), 2 s facing, animation 0/2, +0xF3DD: vt+0x6C three
  feathers 15 degrees apart (`sub_824D6D88`); 1 s; state 2. (attack own 1, as it exists.)
- **6 dying (0x822D35F0, set by vt+0x88 sub_822D55D8):** animation 7, voice "VX_HARPIE_OUT" (by name), sound 0x42
  (0x822D55B8), falls, fades, feathers (`sub_822D57D8`).

## Proxy needs (attack own 2: its throw, for a carrying Harpy)

- State field +0xF3A4 (u32) = 4, sub-state +0xF3A8 = 0; only from state 2 and only with +0xF3D8 set (it carries).
- It runs sub-states 0-5 of state 4 (its own approach, wind-up, spin, the throw through +0xF3DE / vt+0x6C, which clears
  +0xF3D8), then its own code sets state 2: the return.
- Code words to check: 0x822D3CBC (state 4 entry), vt+0x6C sub_822D3090's +0xF3DE test.
- The script can't know whether it carries (not a level-editor setting); a `carrying` value for the AI (a field read of
  +0xF3D8) would be needed with it.
