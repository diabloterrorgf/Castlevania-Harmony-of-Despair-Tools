# Beelzebub (`DLL_PsBeel`), its own AI decoded (2026-11-29)

DLL image base 0x8BF00000 (the four DLC bosses share it). Offsets decimal (DLL mirror object). [seen] unless marked.
Builds on the earlier pass (the JSON's sources); this pass added the placement, the room rule and Hard.

## Placement (s4 = 0x8BF11F00, vtable 0x8BF0207C)

- Nibble 0 ("Scale" in the level editor): n != 0 -> +17624 = n * 0.0625 (default 0.25, setup 0x8BF11768). Used in
  setup (0x8BF11D60) for its body parts' scale; the AI does not read it. Decoder:
  `tools/hodlib/ai_placement/DLL_PsBeel.json`.
- Byte 2: n != 0 -> +17632 (default 10) [use not traced]. Byte 3: n != 0 -> +17636 = n / 16 (default 1): the flies'
  power multiplier (0x8BF143BC). Neither is a level editor setting.

## Think 0x8BF12620 / director 0x8BF13200

- Engages (0x8BF12530) when +544 == +545 (a player in its room) or on OnDamaged (0x8BF13378).
- Per frame 0x8BF11F78: flies alive +17852; swarm size +17856 = 8 (12 on Hard: s16 = vt+64, the +560 flag) - 1.5 x
  parts lost (+17628); anger +17860 = 4 (8) + parts lost + lost HP fraction / 0.12 (0.05), clamped 4..32.
- Director (host): wait for the move's end, 0.5 s, pick: first move or (anger >= 8 and RandInt(0, 10000) < 350 x
  min(anger, 18) + 3200) and swarm size != 0 -> swarm, else wave.
- Swarm 0x8BF12B70: flies over 3 s; 9 s hover; +17840 = 1 (gather) 1 s; +17840 = 2 (chase the player's point) until
  none is left; rest 3 s (1.5). Wave 0x8BF12DE0: anger - alive flies 0.05 s apart with pattern codes (0x8BF02058:
  5, 6, 9, 8; 10-12 grouped by 0x8BF01E50); rest 1.5 s (0.5) after the last is gone.
- Fly 0x8BF142B0: shot request type 11 id 5 (our "fly swarm"), velocity 0, slot / code in +32, handle +17684.

## Sounds

No sound pushes in its AI (only its death pushes one inline, 0x8BF13BE0 area).

## New shots

None: its flies are "fly swarm" (11, 5), already in the shot list.

## Shot start point (2026-12-07, Reserve 156)

Read in the retail module (`hodxex.exe` flat image, capstone); "X ahead, Y down" as the Enemy Maker's `shoot ... from X, Y` (side = its facing, +1 right). The copy preset uses it.

- Fly 0x8BF142B0: at its position (+0xA4 copied as is): `from 0, 0`.
