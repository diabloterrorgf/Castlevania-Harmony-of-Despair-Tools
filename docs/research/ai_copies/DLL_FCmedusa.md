# R. Queen Medusa (`DLL_FCmedusa`), her own AI decoded (2026-11-29)

Read in the DLL's flat image (image base 0x88B00000, unpacked with `tools/bin/hodxex.exe`) lined up with
`external/Harmony-of-Despair/generated/dll_fcmedusa`. [seen] unless marked [inferred]. Used by
`tools/hodlib/ai_originals/dlc_DLL_FCmedusa.json`. Offsets decimal (hex in brackets) on the DLL mirror object; units px,
px/s, s; dt is the think's f1. "Hard" = her s16 (vt+0x40), the flag the reports called +560 (`hard_mode`).

## Object and vtable

- Vtable 0x88B01DE0: s2 Init 0x88B117B8, s3 activation 0x88B11920, s7 think 0x88B11A08, s31 0x88B12AB8 (damaged,
  +17622), s32 0x88B12AC8 (died, +17623 -> state 3).
- State +17600 [0x44C0], "entered" +17620 [0x44D4], sub-state +17608 [0x44C8], timer +17612 [0x44CC], home-flight flag
  of the running flight +17624 [0x44D8], start point +17628/+17632 [0x44DC/0x44E0], bob phase +17636 [0x44E4], direction
  +17640/+17644 [0x44E8/0x44EC], flight time +17648 [0x44F0], target +17660 [0x44FC], pause length +17700 [0x4524],
  home-flight flag being decided +17729 [0x4541].
- Two part lists: the first (+692, part 0 = her body, AddPart id 4) and the second (+708, part 0 = her waiting picture,
  AddPart id 0). Activation: the second list's part 0 shown, the body hidden. Entering states 1, 2 and 4 swaps them
  (body shown, waiting picture hidden).

## Think 0x88B11A08

Preamble: died -> state 3; target handle refreshed. Then the state, then the bob 0x88B12A10 every frame.

- **0 wait:** entering: v = 0, home room = her room now (s41 with +545), start point = her position. Then the decision.
- **1 decide again:** entering: the part swap, v = 0. Then the decision (always: no wake test here).
- **2 attack + fly 0x88B11BE0:** entering: the part swap, animation 1 (part 0), v = 0, sub 0, timer 0.
  - Sub 0: after 1 s: animation 0, v = direction x 80 (120 Hard), snakes, sub 1.
  - Sub 1: timer += dt; state 1 when timer >= flight time, or when the flight's home flag is set and her room +545 !=
    her home room +543. The bob phase += dt, wrapped at the period (1.5 s, 1 s Hard): it advances only here.
- **3 dying:** v = 0, part 0 hidden, gravity off, +17540 = 0; when her death part ends, dead. Her own code always.
- **4 pause 0x88B11DA0:** entering: the part swap, v = 0. After +17700 s (1.5, 1 Hard): state 2, the flight's home flag
  = +17729. (Online guest: eased toward the host's position.)

## Decision 0x88B12088 (offline 0x88B12334)

- State 0: wakes when 0x88B127C8: her room +545 == the target's room, |dx| < 80, |dy| < 40 (the target's point, or
  +156/+160 with no handle). Then +17729 = 1.
- State 1: +17729 = (the target's room == home room +543) and (her room == home room).
- Target 0x88B12658: one player: the game's target; several: the nearest player whose room is her home room (none:
  the game's target).
- Direction 0x88B128A0: home flight: x = +1 when the target is to the right (dx >= 0), else -1; y = (start y - her y) /
  64 clamped to -1..1; normalised (0 when |v|^2 < 1e-5). Else the unit vector to the target.
- Then rounded: a = atan2(y, x) (+2 pi when negative), whole degrees (truncated), direction = (cos a, sin a).
- Flight time = RandInt(100, 150) x 0.01 (Hard RandInt(30, 100)); the game's RandInt never draws its maximum.
- State 4. Online host: 0x88B11FD8 sends the command.

## Bob 0x88B12A10

Part 0's drawn offset (+64/+68) = (0, 16 x sin(2 pi x phase / period)), period 1.5 s (1 s Hard). The body does not move.

## Snakes 0x88B12AD8

60-byte requests (pushed by 0x88B14818) at her position: type 0, id 75, extra argument 1, attack s152, flags
0x4000800A, second value 1.0, full shot, depth part 0 +20, layer 5; velocity (-60, 0) with direction flag 1 and
(60, 0) with flag 0; on Hard also (-120, -100) / (120, -100) and (-60, -250) / (60, -250).

## Sounds

None of her own (no record pushed to the sound vectors, no +52 request).

## New shots

| Name | Type | Id | DLC | What |
|---|---|---|---|---|
| medusa snake | 0 | 75 | Origins (`dllshotSoulFCmedusa.dll` reports (0, 75) from its vt+96) | the snakes she releases, one to each side at 60 px/s (six on Hard, the extra pairs thrown upward) |

## Shot start point (2026-12-07, Reserve 156)

Read in the retail module (`hodxex.exe` flat image, capstone); "X ahead, Y down" as the Enemy Maker's `shoot ... from X, Y` (side = its facing, +1 right). The copy preset uses it.

- Snakes 0x88B12AD8: at her position (+0xA4/+0xA8 copied as is): `from 0, 0`.
