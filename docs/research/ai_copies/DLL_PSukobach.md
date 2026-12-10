# Ukoback (`DLL_PSukobach`), its own AI decoded (2026-11-29)

DLL image base 0x88780000. Offsets decimal (DLL mirror object). [seen] unless marked. Constants: table 0x88781CF8
(1, 1.2, 0 ...), 0x88781D10 (-16, -1, pi/4, -pi/4, 3pi/4, -3pi/4, 2 ...), pi 0x88781CDC, pi/2 0x887B113C.

## Placement (s4 = 0x887919E8)

- Bit 0 ("Start" in the level editor): 0 -> +17612 = -1.0 (moving up), 1 -> +1.0 (moving down). Decoder:
  `tools/hodlib/ai_placement/DLL_PSukobach.json` (`field(17612, f32) > 0`).

## Setup 0x887916F8 / activation 0x88791950

- Gravity off; collision probes at +-16 px (results +600 floor, +604 ceiling, +608 left wall, +612 right wall).
- Shot period +17620 = 1.0 s; speed +17624 = 59.94 px/s (71.928 with s16 = vt+64, the +560 flag = Hard).
- Activation: side +17608 from +188 (0x88791B28 also flips its 3 parts); angle +17628 = pi/4 (right, down),
  -pi/4 (right, up), 3pi/4 (left, down), -3pi/4 (left, up); home room +17632 = +545; start point +17640/+17644.

## Think 0x88791A28

- Every frame (not dying): part 0 s189(0, (+17636 & 1) * 128 - 256), +17636 += 1 [a colour flicker: inferred].
- +17649 (OnDied) -> 2 (death 0x88791F60, its sound pushed inline). State 1 = 0x88791C28 for all of its life.

## Fly 0x88791C28 (y down; angle in radians)

1. T = RandFloat(0, pi/8) + pi/2 (each frame).
2. +545 != +17632: if latch +17650 clear: angle += pi, latch; "turned". Else latch cleared.
3. Not turned, side < 0 and +608 set, or side >= 0 and +612 set: angle += T when (side < 0) == (vside < 0), else -= T.
4. Not turned: vside < 0 and +604: angle -= T (side < 0) / += T; vside >= 0 and +600: angle += T (side < 0) / -= T.
5. |angle| > pi: +-2pi. vx = speed * cos(angle), vy = speed * sin(angle); side = vx < 0 ? -1 : 1, vside = vy < 0 ? -1 :
   1; faces by side.
6. Same room (+544 == +545): timer +17616; at >= 1.0: 0, shot request (type 0, id 55, at its position, power
   s152 * 1.2, flags 0x4000010A) through PushEffect 0x88793600. Not same room: timer 0.

## Sounds

No sound requests in its AI (only its death pushes one).

## New shots

- Ukoback fire: shot type 0, id 55 (DLC "Ukoback" pack, `DLL_PSukobach`): the fireball it throws once a second. In
  the script as `# shoot "ukoback fire"`.

## Shot start point (2026-12-07, Reserve 156)

Read in the retail module (`hodxex.exe` flat image, capstone); "X ahead, Y down" as the Enemy Maker's `shoot ... from X, Y` (side = its facing, +1 right). The copy preset uses it.

- Fire 0x88791ED8: at its position (+0xA4/+0xA8): `from 0, 0`.
