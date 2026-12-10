# The Persephone (`pros`), its own AI decoded (2026-11-29)

Read in TU2's image (`tools/ppc.py`, the scratchpad annotator) lined up with the recompiled C where vector ops mattered. [seen] unless marked [inferred]. Used by `tools/hodlib/ai_originals/basegame_pros.json`. Units: px, px/s, s; dt is the think's f1. Sound ids are the first argument of `sub_82250AD8` / `sub_82599310`.

**vt+0x84 [inferred]:** in every class of this batch that has one it reads as the hurt call (Fleaman: dormant or hopping on the spot -> hopping; Minotaur: -> walk; Une: its sprout flag; the Imp lets go of a grab), so the copies use `hit` there.

## Object
- Vtable 0x821E4BE0: vt+0x4C 0x82342E58 placement (nibble 0 non-zero -> +0x12809 = 1: her vacuum mode), vt+0x68
  0x82343068 activation (halves her gravity +0xE8 x 0.5), vt+0x6C 0x823435E8, vt+0x84 0x82346138, vt+0x88
  0x82346150 (death, sound 75).
- Think 0x82343830: hit flag +0x12810 -> state 17; switch on +0x127DC (table 0x821DEED8, 20 states).
- Sounds 73 (0x82344A90) and 74 (0x82344B50) in her later attack states.

## The rest
States 0-8 and the attack choice as the file's sources say (the earlier read). Her vacuum mode and states 9-16, 18-19
were not read.
- State 8 (creep, 0x82344250..): animation 5 kept playing (played again when another shows); vx 0 while her first
  sprite's tick counter (inner +4, +0x14: ticks since the animation started, 1/60 s each, 0x821D4848) is <= 35
  (0x823442C8), else 30.0 px/s (0x821BFA84). A tick count, not a frame number: the copy waits 36/60 s
  (T-em-ai-anim-frame, 2026-12-08).
- State 10: once the tick counter reaches 55 (0x82344B18; latch +0x127E1) voice VX_PROS_ATK (`sub_825993B0`) and sound
  74 (0x4A) at her position, then her second sprite shown with its animation 7 (one-shot). Animation 6 is 66 ticks
  (p_pros.opd), so tick 55 is the last tick of frame 25. The copy plays sound 74 55/60 s into its attack 0 (2026-12-08,
  T-em-ai-tick-sounds); the voice (by name) and the second sprite's animation it can't play.

## Proxy needs
None yet (touch only; her attacks are her frames' hit boxes).
