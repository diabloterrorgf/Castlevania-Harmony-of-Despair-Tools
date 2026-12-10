# Gaibon (`DLL_PSgaibon`), its own AI decoded (2026-11-29)

DLL image base 0x88D80000. Offsets decimal (DLL mirror object). [seen] unless marked. Constants: 0x88D81CF8 50,
0x88D81CFC -50, 0x88D81D00 20, 0x88D81D04 0.05, 0x88D81D08 3, 0x88D81D24 0.3, 0x88DB11C4 59.94, 0x88DB11C8 -179.82,
pi 0x88D81CC8, 1e-5 0x88D81CCC.

## Init 0x88D916F8 (Hard = s16 = vt+64, the +560 flag)

- Sight period +17624 = 1.0 s (0.5), top speed +17632 = 77.922 px/s (89.91). Gravity off.

## Think 0x88D91850

- +17657 (OnDied) -> 5. +17656 (OnDamaged) with HP < 0.5 x max and +17658 clear -> 4 (once).

## States

- **1 idle 0x88D91B28:** anim 0, every +17624 s the sight 0x88D91A80: the target handle +17608 still valid, +545 ==
  +544, |tx - x| <= 100, |ty - y| <= 200 (latch +17659). A hit wakes it.
- **2 chase 0x88D91BF8:** sub 0: side offset +17640 = -50 when the player is to the right, else +50; heading +17636
  = 0 or pi toward the target; speed 0. Sub 1: target T = (px + off, py - 50); sight fails or |T - pos| <= 20 -> sub
  2; speed = min(speed + 59.94 dt, top); want = acos(ux) (negated when uy < 0) = atan2; diff in (-pi, pi]: |diff| <
  0.05 -> heading = want, else +-0.05 (per frame, not scaled by dt); vx = cos h * speed, vy = sin h * speed; turn
  timer +17644 > 0.3: faces by vx (0x88D91A08); timer +17620 > 3 -> sub 2. Sub 2: speed -= 179.82 dt along the
  heading; at 0: v = 0, -> 3.
- **3 attack 0x88D91F78:** within 200 px; anim 1; v = (side * -29.97, -29.97) slowing by 29.97 px/s^2; the burst
  table 0x88DB1204 (calm {5, 0.3 s, (20, 10)}, enraged {10, 0.08 s, (10, 0)}): shot requests type 11 id 3 through
  PushEffect 0x88D93970; 2.5 s -> 1.
- **4 rage 0x88D922C8:** anim 7, **sound 536**, 1 s -> 1.
- **5 death 0x88D923B8:** sounds 56 and 535 (its own).

## Sound call

`0x88D93BC0(this, id, &pos)`: the sound vector +236 push, played by the exe's `sub_82250AD8`.

## New shots

- Gaibon fire: shot type 11, id 3 (DLC "Gaibon" pack, `DLL_PSgaibon`): its burst's fireballs. In the script as
  `# shoot "gaibon fire"`.

## Shot start point (2026-12-07, Reserve 156)

Read in the retail module (`hodxex.exe` flat image, capstone); "X ahead, Y down" as the Enemy Maker's `shoot ... from X, Y` (side = its facing, +1 right). The copy preset uses it.

- Burst 0x88D91F78: (x + side * e.x, y + e.y) from the burst table entry (0x88DB1204, 24 bytes: count, flags,
  power, interval, x, y): calm (20, 10), enraged (10, 0): `from 20, 10` / `from 10, 0`.
