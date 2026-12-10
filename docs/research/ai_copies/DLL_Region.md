# Legion (`DLL_Region`), its own AI decoded (2026-11-29)

DLL image base 0x8BF00000 (shared by the four DLC bosses). Offsets decimal (DLL mirror object). [seen] unless marked.
Builds on the earlier pass (the JSON's sources); this pass added the bob, the room rule, Hard, the hit speed-up and
the sounds.

## Every frame (s6 0x8BF122C0, think 0x8BF12548)

- Bob: vy = 5 x sin(phase), phase += 45 degrees a second (always).
- +544 == +545 (a player in its room) or a hit (s31 0x8BF13798) -> fight on (+17625); a hit also sets 1.5 s of
  doubled body rate (+18028).
- 9 pieces (0x8BF13308 each; sound 299 when one breaks); its core part broken -> all 9 (+17600 = 511).

## Bodies 0x8BF144B0

Every 0.6 s (0.4 s on Hard = s16 = vt+64, the +560 flag; half that while +18028 runs): a piece RandInt(0, 90000) /
10000, a point on its ring (70 +- 20 px), left or right 50/50, body request type 11 id 101 (0x8BF14968). Only
before the fight and in the cycle's wait; none while an attack runs (+18008) or with all pieces gone.

## Attack cycle 0x8BF12D78

Wait 3 s (2 s with all gone); octant of the player (0x8BF13908); the piece there broken -> laser (2/3) and fire
stream (4) alternating; whole -> bodies (5); all gone -> 0x8BF12F98: below 50 % (or Hard) the spin by weight w
(start 5000; picked: -1000, not: +1000), else RandInt(0, 30000) < 20000 -> ring (1), else laser.

- Bodies 0x8BF140F0: 2 s, one every 0.6 s. Laser 0x8BF13F90: 1 s, request id 6 (0x8BF146F0), 1.5 s. Fire stream
  0x8BF13DC0: 1 s, then type 11 id 100 at 280 px/s (0x8BF147F8) every 0.05 s for 2 s, **sound 108** every 0.2 s
  (timer +18004). Ring 0x8BF13BC8: 8 lasers, 0.5 s apart. Spin 0x8BF139D0: 1 s, then 4-way fire every 0.05 s while
  turning up to 30 deg/s (4.5 s) and back (4.5 s), sound 108.

## Sound call

`0x8BF16F88(this, id, &pos)`, the sound vector +236 push. Ids: 108 fire, 299 piece broken, 171 death.

## New shots

None: "legion body" (11, 101), "legion fire" (11, 100) and "legion laser" (0, 6) are in the shot list.

## Shot start point (2026-12-07, Reserve 156)

Read in the retail module (`hodxex.exe` flat image, capstone); "X ahead, Y down" as the Enemy Maker's `shoot ... from X, Y` (side = its facing, +1 right). The copy preset uses it.

- Laser 0x8BF146F0: at its position: `from 0, 0`.
- Fire 0x8BF147F8 (stream and spin): its position + the piece's offset (part r4, +0xC1C) + 10 px along the
  angle (0x8BF01DA8 = 10): the piece varies, so no `from`.
- Bodies 0x8BF14968: its position + a random point of its ring (r4): no `from`.
