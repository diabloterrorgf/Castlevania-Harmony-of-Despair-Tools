# R. Mummy Man (`DLL_FCmummy`), its own AI decoded (2026-11-29)

Read in the DLL's flat image (image base 0x88B80000, unpacked with `tools/bin/hodxex.exe`) lined up with
`external/Harmony-of-Despair/generated/dll_fcmummy`. [seen] unless marked [inferred]. Used by
`tools/hodlib/ai_originals/dlc_DLL_FCmummy.json`. Offsets decimal (hex in brackets) on the DLL mirror object; units px,
px/s, s; dt is the think's f1. "Hard" = its s16 (vt+0x40), the flag the reports called +560 (`hard_mode`).

## Object and vtable

- Vtable 0x88B81DD8: s0 0x88B91638, s1 0x88B91738, s2 Init 0x88B917E8, s3 activation 0x88B918D0, s7 think 0x88B91BA8,
  s31 0x88B92A90 (damaged: +17619 [inferred use]), s32 0x88B92AA0 (died: +17620 -> state 6).
- State +17600 [0x44C0], previous +17604, "entered" byte +17616 [0x44D0], timer +17608 [0x44C8], side +17612 [0x44CC]
  (-1 / +1, set by its turn function 0x88B92BF0: part 0 flip +48 = 0 left / 2 right, floor probe (side x 4, 15)).
- Next command +17624 [0x44D8] (the state after the pause), walk time +17652 [0x44F4], pause length +17696 [0x4520],
  chosen side +17716 [0x4534], target handle +17656 [0x44F8].

## Init (s2) and activation (s3)

- Init: parts (AddPart s226), +17540 = 1, pause length = 2 s (1.5 on Hard); online it registers its sync buffer.
- Activation: faces as placed (+188 -> 0x88B92BF0), its collision box from its sprite.

## Think 0x88B91BA8

Preamble: died flag +17620 -> state 6; the target handle refreshed when no longer valid. Switch (bdzf chain) on +17600:

- **0:** state 1.
- **1 wait / 2 decide:** entering: animation 0 (part 0: anim 0, mode +43 = 1, restart +28 = 1), timer 0, vx 0. Then the
  decision 0x88B922F0 every frame.
- **3 walk 0x88B91DD0:** entering: animation 1, vx = side x 50 (100 Hard). Turns (0x88B92BF0 with -side) when the wall
  probe on its side answers (+608 walking left, +612 right) or the floor probe +600 is 0. After the walk time: state 5.
- **4 throw 0x88B91F38:** entering: animation 2, vx 0, turns to the chosen side. After 1 s: bandage, state 3.
- **5 throw again (inline):** entering: animation 2, vx 0 (no turn). After 1 s: bandage, state 2.
- **6 dying:** v = 0, part 0 hidden (+41 = 0), gravity off (s163 0), +17540 = 0; when its death part ends (+172 of part
  0) the dead byte +17617 is set. Its own code in every mode.
- **7 pause 0x88B91FF8:** entering: animation 0, vx 0. After +17696 s: state = next command. (Online guest: its position
  is eased toward the host's over the pause.)

## Decision 0x88B922F0 (offline)

- State 1: only when its own room +545 == its target's room +544 (a player in its room).
- State 2: target = 0x88B927D8 (one player: the game's target when it is in its room, else -1; several: the nearest
  player whose room == +545). None: next command 1 (wait), state 7.
- Walk time = RandFloat(0.5, 2) (Hard 0.3, 1.5).
- Side: RandInt(0, 10000) < 5000 -> toward the target (0x88B929D0: +1 when the target is to the right, else -1); else
  a second roll < 5000 -> +1 (right), else -1 (left).
- Next command 4, state 7. Online host: 0x88B92218 sends the command; a guest reads it from its queue instead.

## Bandage 0x88B92AB0

60-byte shot request (pushed by 0x88B94860): position = its position with y - 24, type 0, id 76, direction flag 1
when it faces left (side <= 0), extra argument 1, attack = s152 x 1.2, flags 0x4000000A, second value 1.0, full shot,
depth from part 0 +20, layer 5. Velocity field (1, 0); on Hard three requests: (1, 0), (1, -0.3), (1, -0.6) (the shot
DLL sets its own speed [inferred]). In the script: `angle 0`, `17`, `31` (atan 0.3, atan 0.6).

## Sounds

None of its own (no record pushed to the sound vectors +220 / +236, no +52 request).

## New shots

| Name | Type | Id | DLC | What |
|---|---|---|---|---|
| mummy bandage | 0 | 76 | Origins (`dllshotSoulFCmummy.dll` reports (0, 76) from its vt+96) | the bandage it throws straight ahead (three fanned upward on Hard) |

## Shot start point (2026-12-07, Reserve 156)

Read in the retail module (`hodxex.exe` flat image, capstone); "X ahead, Y down" as the Enemy Maker's `shoot ... from X, Y` (side = its facing, +1 right). The copy preset uses it.

- Bandage 0x88B92AB0: (x, y - 24) (0x88B81D44 = 24): `from 0, -24`, all three Hard requests too.
