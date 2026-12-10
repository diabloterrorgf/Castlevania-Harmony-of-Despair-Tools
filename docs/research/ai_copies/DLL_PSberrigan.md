# Slogra (`DLL_PSberrigan`), its own AI decoded (2026-11-29)

DLL image base 0x88D00000. Offsets decimal (DLL mirror object). [seen] unless marked. Builds on the earlier pass
(the JSON's sources); this pass added the sounds, the room rule and Hard.

## Fields

- State +17600, sub +17604, side +17608 (the side it walks / faces when it started pacing), timer +17612, limit +17616,
  armed +17624, sight latch +17625, slide started +17626, home x +17628, hit +17636 (OnDamaged), died +17637.

## Think 0x88D119F0

- +17637 -> 5 (death 0x88D127A8: sound 56). +17636 with the spear and HP < 0.5 x max -> 4 (lose spear: anim 25 ->
  8 through the table, the spear effect 0x88D12A60/0x88D12B30, sound 83 from the flying spear). The hit flag also
  wakes the idle.

## States

- **1 idle 0x88D11EF0:** idle anim, 2 + RandFloat(0, 1) s, then sight 0x88D11C40(256, 80, 0): +545 == +544 and
  |dx| <= 256 and |dy| <= 80, or latch +17625 (kept while the rooms stay equal).
- **2 pace 0x88D12058:** dir = toward home when |x - home| > 200, else 50/50 (RandInt(0, 1000) * 1000 < 500 test);
  speed 47.952 px/s (59.94 with s16 = vt+64, the +560 flag = Hard), x 1.5 unarmed; faces the player; the sight
  (60, 16, in the walking direction); floor probe (side * 60, 35); 2-3 s; airborne -> restart; end: idle anim 1 s
  (skipped on Hard) -> 3.
- **3 attack 0x88D12360:** player behind (side * dx < 0) -> 1. |dx| < 200: lunge: wind-up (0.5 / 0.867 s), then
  vx = side * 119.88, a = -119.88 (unarmed 179.82 / -239.76), **sound 30 (armed) / 172 (unarmed)** through the sound
  push 0x88D14220(this, id, &pos); armed: anim 6 at the end. Else armed: far thrust (anims 2, 3, 4; shot request
  type 11 id 2 at (side * 72, -7) through PushEffect 0x88D13FD0).

## Sound call

`0x88D14220(this, id, float pos[2]*)` pushes {id, x, y} into the sound vector +236; the exe plays it with
`sub_82250AD8` (the same ids as `sound N`). Ids: 30 lunge, 172 unarmed lunge, 83 flying spear, 56 death.

## New shots

- Slogra spear: shot type 11, id 2 (DLC "Slogra" pack, `DLL_PSberrigan`): the far thrust's projectile. In the script
  as `# shoot "slogra spear"`.

## Shot start point (2026-12-07, Reserve 156)

Read in the retail module (`hodxex.exe` flat image, capstone); "X ahead, Y down" as the Enemy Maker's `shoot ... from X, Y` (side = its facing, +1 right). The copy preset uses it.

- Far thrust 0x88D126D8: (x + side * 72, y - 7) (0x88D01D1C = 72, 0x88D01D58 = 7): `from 72, -7`.
