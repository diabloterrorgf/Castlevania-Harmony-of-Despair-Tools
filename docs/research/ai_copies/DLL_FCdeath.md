# R. Grim Reaper (`DLL_FCdeath`), its own AI decoded (2026-11-29)

Retail module flat image (`hodxex.exe`, image base 0x88380000) lined up with `generated/dll_fcdeath`. Offsets are the
DLL mirror object's (decimal). [seen] unless marked. Used by `tools/hodlib/ai_originals/dlc_DLL_FCdeath.json`.
Vtable 0x88381DE8.

## Fields

+17600 state, +17604 previous, +17608 measure sub-state, +17612 timer, +17616 side, +17620 entered, +17621 removed,
+17623 died, +17624 flicker bit, +17628 command (2 appear, 4 hop), +17632/+17636 start position, +17640 sideways
flag of the current hop, +17644 bottom / +17648 top / +17652 right / +17656 left edge, +17660/+17664 room middle,
+17668 kept hop direction (+-1), +17672/+17676 hop direction (cos, sin), +17680 aimed hop air time, +17696 sickle
timer, +17700 60 s clock, +17704 sickles on, +17708 target, +17756 pause, +17776 facing for the pause, +17780
sideways flag of the command, +17781 sickle pending (cleared every frame by s5 0x88391A20).

## Activation 0x883917D0

+17756 = 1.0 when vt+64 (Hard), else 1.5. Probe point (+568, +572) = (0, 20), +616 = 1 (a floor probe 20 px below).
vt+544(0x40001009) [its box/attack setup; inferred]. Online host: a 16-byte message buffer.

## States

- **0 measure 0x88391BE0:** entry v = 0, vt+164 (home room), start position saved. Sub 0..3: each frame, while
  +545 == +543 its position moves 16 px (down, up, right, left); once outside, the edge = last inside position
  (y - 16, y + 16, x - 16, x + 16) and the position goes back. Sub 4: middle = ((left + right) / 2, (top + bottom) / 2),
  state 1.
- **1 hidden / 3 decide 0x883923E8** (offline or online host; an online guest runs received commands):
  - state 1: wake 0x88392AE8 (target room == +545 and target x < middle x + 64): target = 0x88392978 (nearest living
    player whose room is +543, else +17596); +17776 = +17616, command 2, +17780 = 1, state 6.
  - state 3 (entry: sickles on, v = 0): target as above; target room == +543 and +545 == +543: angle 0 or 180 by
    +17668's sign, +17776 = sign(target x - x), +17780 = 1; else angle = atan2(dy, dx) to the target in whole
    degrees, +17776 = sign(cos), +17780 = 0. Command 4, state 6. The host sends the command (0x88392308).
- **2 appear 0x88391D90:** entry v = 0, timer 0, +17668 = +17616. t < 0.5: visible toggled every frame, part offset
  y = -80 * (1 - clamp(2t, 0, 1)); t < 1.5: toggled, offset 0; then vt+544(0x40001009), visible, state 3.
- **4 hop 0x88391EF8:** g = 156.8 (Hard 320); sideways: v = (dir * 70, -140) (Hard 100, -200); aimed:
  v = (cos * 105, sin * 105 - 140) (Hard 150 / -200), air = 2 * 140 / g. Every frame vy += g * dt, sickles.
  Sideways: (vx > 0 and x > right) or (vx < 0 and x < left) -> vx = -vx; lands when vy > 0 and y > start y and
  left < x < right and floor (+600). Aimed: lands when the timer >= air and floor. Landing: +17668 = vx > 0 ? 1 : -1,
  v = 0, state 3.
- **5 dying:** v = 0, part+41 = 0, part+173 = 1, sickles off (+17540 = 0), probes off; removed when part+172.
- **6 pause 0x88392118:** entry v = 0, faces by +17776 (< 0: side -1, flip 2). Sickles. After +17756: state =
  command, +17640 = +17780, position = the decision's.

## Sickles 0x88392C98

When +17704: the clock +17700 += dt (mod 60). Offline/host: S = 2.5 (Hard 1.0), halved when +17640 == 0. Unless
pending (+17781): +17696 += dt; > S: -= S; spot = (RandFloat(left, right), RandFloat(top, bottom)) when +17640, else
own position + (RandFloat(-128, 128), RandFloat(-128, 128)); queued with time clock + 1.0 (sent online), pending = 1.
The queue fires an entry when the clock passes its time (within 30 s): 0x88393018 ShotReq type 0, id 78 (0x4E) at
the spot, velocity 0, flip = side <= 0.

New shot: type 0, id 78, the Grim Reaper's sickle (DLL_FCdeath, the Origins DLC).

Constants 0x88381CE4..: -80, 0.5, 1.5 (CEC), 100 (CF0), -200 (CF4), 320 (CF8), 150 (CFC), 1 (D0C), 2.5 (D10),
128 (D18), 20 (D1C), 64 (D20), 0 (D38), 360 (D3C), -1 (D40), 2 (D44), 16 (D48), 1/360 (D54), 60 (D58), -128 (D5C),
30 (D60), 156.8 (D64), 70 (D68), -140 (D6C), 105 (D70), -2 (D74). No placement setting read.

## Shot start point (2026-12-07, Reserve 156)

Read in the retail module (`hodxex.exe` flat image, capstone); "X ahead, Y down" as the Enemy Maker's `shoot ... from X, Y` (side = its facing, +1 right). The copy preset uses it.

- Sickles 0x88392C98: at a random spot of its room, or its position + RandFloat(-128, 128) each way: no fixed point, no `from`.
