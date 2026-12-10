# Kung Fugu (`DLL_FuFugubara`), its own AI decoded (2026-11-29)

Image base 0x88E80000. [seen] unless marked. Used by `tools/hodlib/ai_originals/dlc_DLL_FuFugubara.json`.

## States (think 0x88E91880, +17600)
- **0 walk** 0x88E91998: speed 40 (64 when `vt+0x40`, s16, Hard); walls +608 / +612, floor +600 -> its turn
  function 0x88E91CE8 (side +17608, floor probe side * 4, 6); timer +17604; after 1.0 s: +545 == +544, dx * side > 0,
  |dx| < 128, -32 < dy < 80 -> state 1.
- **1 attack** (inline): anim 1, vx 0, the shot 0x88E91E20 once, +17604 > 1.0 -> state 0.
- **2 dying** 0x88E91B78: its own.

## New shots
- 0x88E91E20: a ShotReq of type 0, id 80, at (x, y - 8), direction 1 facing left, pushed by PushEffect 0x88E93AA0.
  Its shot DLL ships with the Fugu DLC (the "Kung Fugu" enemy's projectile). The copy fires `"fugu shot"` (in the
  editor's shot list); request argument +32 is 0 (the original: 1) and the flags differ (2026-12-08, read in
  `hodai_engine.cpp`). Its shot module ignores the request velocity: the shot falls, then rolls toward its facing, and
  argument 0 behaves as 1 (2026-12-08, read in the shot module), so the copy's shot is the original's. Flight and
  damage in the game: not checked.

## Sounds
None of its own.
