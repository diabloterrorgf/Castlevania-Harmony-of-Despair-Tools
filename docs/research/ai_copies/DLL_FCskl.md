# R. Skeleton (`DLL_FCskl`), its own AI decoded (2026-11-29)

Image base 0x88500000, vtable 0x88501DD0. [seen] unless marked. Used by
`tools/hodlib/ai_originals/dlc_DLL_FCskl.json` and `tools/hodlib/ai_placement/DLL_FCskl.json`.

## Placement
- vt+16 (s4) 0x88511598 `(this, r4)`: r4 bit 0 -> +17648 = 1 (u8; the factory clears it). The level editor's
  "Ledges" (FLAG_FIELDS `DLL_FCskl`, bit 0). In state 2 a ledge then reverses it like a wall.

## States (think 0x88511A70, +17600)
- Hit (+17627, OnDamaged) wakes it from 0 and resets the out-of-range timer +17644; died (+17628) -> 5.
- Range 0x88512430: +545 == +544, |dx| < 176, |dy| < 96. Out of range 5 s -> 0.
- **1 decide** 0x88511C30: faces the player; after 0.1 s: |dx| < 96, |dy| < 128 and the throw pause +17632 >= 0.2
  and RandInt(0, 10000) >= 6000 -> 3, else 2.
- **2 shuffle** 0x88511E38: 0.2 s at 100 px/s, toward the player beyond 64 px, away within; wall reverses
  (+17616); ledge (+600 clear): +17648 -> reverse; else start direction +17620 x +17616 > 0 -> 4, else stop.
- **3 throw** 0x88512068: RandInt(1, 3) bones; `vt+0x40` (s16, Hard) RandInt(2, 5); one every 0.2 s.
- **4 jump** 0x885121C0: vx side * 70, vy -220; at a wall vx 16; ceiling +604 stops the rise; lands -> 1.
- Bone 0x885122A0: from y - 16; height h = RandFloat(64, 96), vy = -sqrt(1280 h), flight time 2 vy / 640, so
  gravity 640 (not 1280: B-em-oa-skl-bone-gravity), distance RandFloat(48, 80); ShotReq type 8
  id 24 ("bone"), flags 0x4000004A.

## Sounds
None of its own.
