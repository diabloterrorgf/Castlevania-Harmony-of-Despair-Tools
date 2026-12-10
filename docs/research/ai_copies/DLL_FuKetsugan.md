# Peepilliary (`DLL_FuKetsugan`), its own AI decoded (2026-11-29)

Read in the module's recompiled code (`external/Harmony-of-Despair/generated/dll_fuketsugan/`, the asm comments) on top of
the earlier decode in the file's `sources`. [seen] unless marked [inferred]. Used by
`tools/hodlib/ai_originals/dlc_DLL_FuKetsugan.json`. Offsets are the DLL mirror object's (decimal). Units: px, px/s, s;
dt is the think's f1. Common: its room +545, its target's room +544, its home room +543, Hard = s16 (vt+64) / +560.

## Think 0x89091750 (state +17600, entry flag +17616)

- **0:** home +17644 / +17648, home room (s41), state 1; target handle +17624.
- **1 idle 0x89091890:** its eye wobble; spot test 0x89092A10 (target room == +543, |dx| < 128, |dy| < 128) -> 2.
- **Eye wobble (states 1, 2, 4):** part 0's offset (+64 / +68) is lerped from its value at the last pick
  (+17628 / +17632) to a random point (cos a, sin a) * 8 (+17636 / +17640; when both products with the old point are
  > 0 the y is negated: f27 [inferred -1]); the pick every 0.4 s (+17612 >= [-48]); the lerp factor clamp(t * k, 0, 1)
  with k = [12 of 7440] ([inferred] 2.5, so it arrives at the pick's end).
- **2 follow 0x89091B00:** at entry and at each 0.4 s pick: aim 0x89092918 = unit(target - (0, 80) - pos);
  v = (aim + RandFloat(-0.3, 0.3) each axis) * 50 (80 on Hard). The target's room (0x89094D68) != +543: +17652 += dt,
  > 2 -> state 4; else +17652 = 0, and the attack timer +17620 counts to 3 s; then |dx| < 32 and 0 < dy < 112 -> 3.
- **3 attack 0x89091FE8:** anim 1 (or 2 by the part's state) with the sprite hit records (vector +396), then anim 3
  (or 4), then state 2 (entry again: timer 0).
- **4 return 0x890922D8:** the same aim at home (no 80 px), 50 / 80, same wobble; snaps home, state 1. [the snap
  distance: inferred, the copy uses one frame's step]

## Copy

The aim, the random part, the 0.4 s re-aim, the eye wobble (`offset`), the rooms and Hard are all in the script. The
attack plays `anim 1` then `anim 3` with `hitbox frame 1` every frame (each frame's second box, as 0x8909210C pushes
it; since 2026-12-08, AI_ENGINE_SHARED_RULES.md §7) and always the first look. Live check owed (C-em-ai-hitbox-dlc).
