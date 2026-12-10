# Fire Pillar (`DLL_FuHbsr`), its own AI decoded (2026-11-29)

Read in the module's recompiled code (`external/Harmony-of-Despair/generated/dll_fuhbsr/`, the asm comments) on top of
the earlier decode in the file's `sources`. [seen] unless marked [inferred]. Used by
`tools/hodlib/ai_originals/dlc_DLL_FuHbsr.json`. Offsets are the DLL mirror object's (decimal). Units: px, px/s, s;
dt is the think's f1. Common: its room +545, its target's room +544, its home room +543, Hard = s16 (vt+64) / +560.

## Placement (s4 0x89311558)

- Word bits 0-3 -> +17612 (u32, "Size"), bits 4-7 -> +17616 (u32, "Direction"), bits 8-15 x 0.1 -> +17620 (f32,
  "Interval"), bits 16-23 x 0.1 -> +17624 (f32, "Delay"). Decoder: `tools/hodlib/ai_placement/DLL_FuHbsr.json`.

## Start (0x893115B0)

- Gravity off (vt+652 with 0), its descriptor's box off (+17480 = 1: it hurts only by the flame's boxes), +17620 =
  2.0 when below a small constant, 1.0 on Hard. Box request +668..+680 = (-2, -2, 2, 2): its body is 4 px.
- 0x893116F8 (activation): part 0 shown flag +41, rotation +80 by +17616: 0 -> 0, 1 -> [-20] (pi [inferred value]),
  2 -> -[0x89331084], 3 -> +[0x89331084] (pi/2 [inferred value]). The script's `rotate` stores the same radians at
  part +80, so `rotate -90` / `rotate 90` match 2 / 3 whatever the sign convention.

## Think 0x893119A0 (state +17600, timer +17604 keeps the remainder: t -= limit at each change)

- **0 delay:** t += dt; t > +17624 -> state 1.
- **1 hidden:** t += dt, +17568 = 0; t > +17620 -> the flame by +17612: 0 RandInt(0, 30000) / 10000 (divw: 0..2),
  1 -> anim 2, 2 -> anim 1, 3 -> anim 0, 4+ no new animation; part +28 = 1, speed +84 = 0.45 ([-20] of 7388
  [inferred value]), +40 / +43 = 0 (restart); part shown (+41 = 1); state 2.
- **2 burning:** t += dt; limit by part 0's animation: 0 -> 0.9, 1 -> 0.6, 2 -> 0.4, 3+ -> 0.9; over: part hidden
  (+41 = 0), state 1. Every frame: the sprite's boxes (0x89311DA0) turned by +17616 (1: (-x, -y); 2: (-y, x); 3:
  (y, -x)) plus its position, pushed as 36-byte hit records into the vector +396.

## Copy

Hidden = `hide` + `harmless on`; burning = `show` + `hitbox frame 0` every frame (the flame's first frame box, turned
with its rotation as 0x89311A98 turns it; since 2026-12-08, AI_ENGINE_SHARED_RULES.md §7), its body touch stays off
(`harmless on` throughout, as its start sets it), `anim` without its 0.45 speed. Live check owed (C-em-ai-hitbox-dlc).
