# Aliorumnas (`maze`), its own AI decoded (2026-11-29)

Read in TU2's image (`tools/ppc.py`). [seen] unless marked [inferred]. Used by
`tools/hodlib/ai_originals/basegame_maze.json` and `tools/hodlib/ai_placement/maze.json`. Units: px, px/s, s. No
collision of its own; its animations play on its second sprite (+260); its parts are placed round it every frame by
the think's preamble (ENEMY_AI.md 4.5, `ExeHost::maze_sync`).

## Object

- Vtable 0x821E4698: vt+0x4C 0x82331350 placement, vt+0x68 0x82331670 activation, vt+0x70 0x82332338 think.
- Think: state +0xF470 (0 start, 1 float, 2 windup, 3 cast, 4 send a part, 6 dying, 7 gone), sub-state +0xF494; target
  +0xF474; anchor +0xF478/+0xF47C/+0xF480; wave phase +0xF498, its sin +0xF484 and cos +0xF488, a ramp +0xF4A4; parts
  left +0xF4B6/+0xF4B7/+0xF4B8 (bytes); the picked part +0xF4BC (-1 none).

## Placement (vt+0x4C) = the level editor's "Special 1 / 2 / 3"

- Nibble 0: 0 -> +0xF4B6 = 0, 1 -> +0xF4B6 = 1, other values leave it (the constructor's value). Nibble 1 -> +0xF4B7,
  nibble 2 -> +0xF4B8, the same way.
- So each Special is one part it may send out once; with none it always casts.

## States

- **0 (0x82334300):** anchor = its position, a random wave phase, state 1.
- **1 float (0x82333C10):** the ramp +0xF4A4 grows by dt x a constant up to its limit; the wave phase advances and the
  offset from the anchor is built from its sin / cos [amplitudes and rate: not decoded]; `sub_8224F0F8(200)` (a player
  in front within 200 px, in sight) and `sub_8224EEB8(.., 200)` (a box) for its facing (`sub_82242A88`) at its
  animation's cycle ends; each frame RandInt(0, 80) == 0 (0x82334168) with the in-front test -> sub-state 0 of state 2,
  +0xF4BC = `sub_82334698` (a random one of the parts still set, -1 none).
- **2 windup (0x82333608):** 0.5 s / 1 s timers and a floor query; then 0x823336A0: +0xF4BC = -1 -> state 3, else 4.
- **3 cast (0x82333354):** faces; animations 1, 2 (an effect), 3 on its second sprite; sound 0x3C (0x8233347C); state 1.
  Sub-steps (2026-12-08): 0 animation 1; 1 at its cycle's end animation 2 (looped); 2 sound 0x3C (60) once its tick
  count passes 20 (0x82333420, latch +0xF4B5), animation 3 once it passes 60; 3 at its cycle's end state 1. The copy's
  cast is `attack own 4`, its own code, which plays the sound itself: nothing to add (T-em-ai-tick-sounds).
- **4 send a part (0x8233296C):** six sub-states that place, show and send out part +0xF4BC (voice "VX_ARIORU_ATK" by
  name at 0x82332F14), animation 5 (and 4); the part's flag cleared (0x82332F50..0x82332F8C); state 1.
- **6 dying (0x82332668):** voice "VX_ARIORU_OUT" (0x823327E0), sound 0x3B (0x82332838), alpha down 4 a frame on its
  parts, then 7 (removed).

## Proxy needs

- **attack own 1, send a part:** state +0xF470 (u32) = 2, sub-state +0xF494 = 0, +0xF4BC = the part (0-2, one whose
  byte +0xF4B6 + n is still set; its own pick `sub_82334698` can be called for it); allowed only in state 1. It runs
  state 2 then 4 (sub-states 0-5) and its own code sets state 1: the return.
- **attack own 2, cast:** the same with +0xF4BC = -1 (state 2, then 3).
- Code words to check: 0x823341FC / 0x82334218 (`ori` 0xF494 / 0xF4BC in the start), 0x823336A0.
- Beside its own AI its own float also starts them; until the entries exist the script's lines stay comments.
