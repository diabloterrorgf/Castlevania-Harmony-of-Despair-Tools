# Hellmont (`DLL_FuSimon`), its own AI decoded (2026-11-29)

Read in the module's recompiled code (`external/Harmony-of-Despair/generated/dll_fusimon/`, the asm comments) on top of
the earlier decode in the file's `sources`. [seen] unless marked [inferred]. Used by
`tools/hodlib/ai_originals/dlc_DLL_FuSimon.json`. Offsets are the DLL mirror object's (decimal). Units: px, px/s, s;
dt is the think's f1. Common: its room +545, its target's room +544, its home room +543, Hard = s16 (vt+64) / +560.

## Think 0x88F11828 (state +17600)

- +17616 (damage/death) -> state 3 (its own death: part 0 hidden, gravity off, an effect record into +380).
- **0 walk 0x88F118B0:** vx = side * 40 (64 on Hard); wall probes +608 / +612 or floor probe +600 == 0 -> turn
  (0x88F12040: side +17608, floor probe at side * 10, 4); in range 0x88F120A0 (+545 == +544, |dx| < 128,
  -80 < dy < 80) -> state 1 with +17624 = 0.8.
- **1 chase 0x88F11A08:** faces the target on entry; out of range: +17620 += dt, > 5 -> state 0; else 0. Wall /
  ledge ahead -> vx 0 (no turn); every 0.5 s (+17604) not facing the target -> stop and face. +17624 < 0.8: += dt;
  else facing, |dx| < 80, -80 < dy < 80 -> state 2.
- **2 swing 0x88F11CD8:** anim 1 once; on key frame 4 a hit record x side*8..side*48, y -22..-16; anim done ->
  state 1 with +17624 = 0. The 5 s lost timer keeps running here.

## Copy

All of it. The swing plays `anim 1` and, while `anim_frame == 4`, `hitbox 8, -22, 48, -16` (its whip's box, as
0x88F11D74 pushes it; since 2026-12-08, AI_ENGINE_SHARED_RULES.md §7). Live check owed (C-em-ai-hitbox-dlc).
