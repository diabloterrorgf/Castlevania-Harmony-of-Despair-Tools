# The Minotaur (`minoHD`), its own AI decoded (2026-11-29)

Read in TU2's image (`tools/ppc.py`, the scratchpad annotator) lined up with the recompiled C where vector ops mattered. [seen] unless marked [inferred]. Used by `tools/hodlib/ai_originals/basegame_minoHD.json`. Units: px, px/s, s; dt is the think's f1. Sound ids are the first argument of `sub_82250AD8` / `sub_82599310`.

**vt+0x84 [inferred]:** in every class of this batch that has one it reads as the hurt call (Fleaman: dormant or hopping on the spot -> hopping; Minotaur: -> walk; Une: its sprout flag; the Imp lets go of a grab), so the copies use `hit` there.

## Object
- Vtable 0x821E4800: vt+0x4C 0x82336EC8 (placement, ignored by the editor), vt+0x68 0x82336FB8, vt+0x6C 0x82337340,
  vt+0x84 0x82339728 (-> state 2), vt+0x88 0x82339770 (-> state 9), vt+0xB0 0x82339940.
- Think 0x82337A00 (jump table 0x821DF1D0, states 0-10); walk 0x82337CA0.
- Sounds in its think: 118 (0x823384C4), 121 (0x82338A2C), 120 (0x82338BE4), 122 (0x82338D5C), 119 (0x82339140):
  one per attack state by the look of them [inferred, not matched to states]; 171 and 116 in states 9-10 (death).

## The rest
- **Walk speed (read 2026-12-09, 0x82337CA0..0x82338068) [seen]:** +0xF3EC = 10.0 every frame; it moves at
  +0xF3EC + +0xF3F0 px/s along its aim; then, by walk animation 0's clock (sprite inner +0x14, 1/60 s ticks, 75 a
  cycle; not the key frame: anim 0 shows frames 0-3, 72, 75): ticks 5-20 and 44-60 set +0xF3F0 = 0, the others add
  120 x dt. (The earlier read had "+120 px/s on stride frames 5-20": the other way round, and frames for ticks.)
As in the file's sources (the earlier read): wait box 200, attack choice rand % 3 then rand % 5 with boxes via `sub_8224EEB8`.

## Proxy needs
Its five attacks would best be `attack own` entries (their moves, dust, debris and screen effect are its own code):
state field +0xF3A4, attack states 3-7 (anims 2+3, 10, 8, 4, 9), entered from state 2's pick; sub-states not read.
Not added here (not decoded far enough).
