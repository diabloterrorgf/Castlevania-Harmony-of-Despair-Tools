# R. Red Skeleton (`DLL_FCredskl`), its own AI decoded (2026-11-29)

Image base 0x88580000 (flat image from `tools/bin/hodxex.exe`; disassembled with capstone). [seen] unless marked.
Used by `tools/hodlib/ai_originals/dlc_DLL_FCredskl.json`. DLL object offsets decimal.

## Fields (+17600..)
- +17600 state (0 pile, 1 rise, 2 walk, 3 collapse, 4 dead), +17604 previous state, +17608 walk sub-state (0 stand,
  1 step), +17612 step timer, +17616 side (-1/+1), +17620 "state entered", +17621 done, +17623 hit (OnDamaged
  0x88591DE8), +17624 died (OnDied 0x88591DF8), +17628 not-same-room timer, +17632/+17636/+17640 where it fell.
- Touch box +17480 (1 = off): 1 in states 3/4 (collapse 0x885918CC turns it off), 0 at the end of state 1. Init
  (0x88591568) never stores it (code read 2026-12-08, T-em-ai-start-hidden): the bone pile's touch is on.

## Think 0x885917B0
- Dead flag -> state 4 (previous kept); hit flag -> +17628 = 0. Switch on +17600.
- **0 pile** 0x885919D8: on entry anim 5, rate 0 (part +16 = 0: its first picture held), vx 0. Wakes when previous
  state was 4 (revive) or +545 == +544 (same room) and |dx| < 80, |dy| < 64 (0x88581CFC / 0x88581D00) -> state 1.
- **1 rise** (inline 0x88591934): anim 5 at rate 1; when part +40 (done) -> +17480 = 0, state 2.
- **2 walk** 0x88591AE8: speed 50, interval 1.0; `vt+0x40` (s16: Hard) -> 100, 0.2. Entry: timer = interval,
  sub 0, anim 3 rate 0, vx 0. Every frame: side < 0 tests wall +608, else +612, or floor +600 == 0 -> its turn
  function 0x88591D68 (-side) and vx *= -1. Sub 0: timer += dt; > interval -> face the player (turn function with
  the sign of dx), vx = side * speed, vy = 64, anim 3 at rate speed * 0.02, sub 1. Sub 1: when done -> timer 0,
  v = 0, anim 3 rate 0, sub 0. +545 != +544: +17628 += dt, > 5.0 -> state 3; else +17628 = 0.
- **3 collapse** 0x885918CC: anim 4 rate 1, +17480 = 1; when done -> state 0.
- **4 dead** 0x8859184C: v 0, parts hidden, keeps its spot and side, probes off; its death is its own.

## Sounds
None in its own code (no sound queue pushes; the +52 one-shot is only the library's accessor).
