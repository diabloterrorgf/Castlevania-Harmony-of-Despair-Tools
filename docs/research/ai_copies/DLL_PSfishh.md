# Fish Head (`DLL_PSfishh`), its own AI decoded (2026-11-29)

DLL image base 0x88680000 (code from 0x88690000), read in the unpacked image (`hodxex`) and the recompiled module
`generated/dll_psfishh`. Offsets decimal (the DLL mirror object). [seen] unless marked.

## Setup and placement

- Setup 0x886916F8: gravity off (s163(0)), body box from its sprite (+687 set in state 0). The placement's "Stack" bit
  (s4 = 0x886919F8 -> +17630) only adds a second sprite part in setup (0x88691920: vt+852(0, 1)); the AI never reads
  it. Decoder: `tools/hodlib/ai_placement/DLL_PSfishh.json` (field 17630, u8).
- Activation 0x88691968: faces as placed (+188 < 0: left, side +17608 = -1, else +1), start point +17632/+17636.

## Think 0x88691A30, state +17600

- +17629 (OnDied) -> state 3 (its death 0x88692080: its sound pushed inline into the sound vector +236).
- **1 idle:** +17628 (OnDamaged, cleared every think) or (+545 == +544, same room, and |tx - x| < 128 and
  |ty - y| < 80, constants 0x88681CD4 / 0x88681CD8). Then pause +17616 = RandFloat(0, 1) + 1.5; with s16 (vt+64,
  the +560 flag = Hard) RandFloat(0, 0.5) + 1.0. Behind (side * dx < 0): anim 3 via vt+796. -> 2.
- **2 attack 0x88691C78** (sub by part 0's animation s228): anim 0: timer +17612 += dt to +17616, then anim 1; anim 1
  done (or frame time s229 >= 133): anim 2, shot request (type 11, id 1, x + side * 24, y + 2, power s152 * 1.2) through
  PushEffect 0x88693A18, plus an 88-byte effect record; anim 2 done: anim 0, -> 1; anim 3 done: turn (s186), anim 0.

## Sounds

No sound pushes in its AI (the sound vector push appears only in its death). Its other sounds, if any, come with its
animations.

## New shots

- Fish Head spit: shot type 11, id 1 (DLC "Fish Head" pack, `DLL_PSfishh`): its spit projectile. In the script as
  `# shoot "fish head spit"`.

## Shot start point (2026-12-07, Reserve 156)

Read in the retail module (`hodxex.exe` flat image, capstone); "X ahead, Y down" as the Enemy Maker's `shoot ... from X, Y` (side = its facing, +1 right). The copy preset uses it.

- Spit (0x88691E68): (x + side * 24, y + 2) (0x88681D48 = 24, 0x88681D0C = 2): `from 24, 2`.
