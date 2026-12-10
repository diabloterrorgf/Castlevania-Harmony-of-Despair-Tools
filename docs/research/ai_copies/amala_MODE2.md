# The Amalaric Sniper (`amala`): what "Only my AI" (mode 2) needs (read 2026-12-08)

Offline read for T-em-ai-exe-replace-more (TU2 image, `tools/ppc.py`). [seen] unless marked [inferred] or [not read].
Its own AI: amala.md. Mode 2 replaces its think (vt+0x70); the activation (vt+0x68), vt+0x6C and the touch box vt+0x9C
still run, and its own think runs while it dies.

## Vtable 0x821E3A48

vt+0x8 0x822ED248 setup, vt+0x68 0x822ED3F0 activation, vt+0x6C 0x822ED590, vt+0x70 0x822EE1F8 think, vt+0x84
0x822F2438 (hit; acts only in state 4), vt+0x88 0x822F2490 death start, vt+0x9C 0x822F1918 touch box.

## After the activation alone

- Setup builds +260[0] (body), [1], [2] (loaded with 4 and 6) and +244[0] (its drop picture), [1], [2] (0x39, 0x40,
  0x38), then **hides every one** (0x822ED33C..0x822ED3D4). Only +260[0], +244[0], +260[2], +244[2] are ever shown.
- Activation: draw depth to the front and layer 5 on every sprite; nothing else (no show, colour, collision, state).
- So: **body hidden**, state 0, no collision (kNoCollision), gravity +285 = 1 (the base constructor's default; its
  state 0 clears it; the mode-2 start writes 0 for a class without collision).

## Animations (all on +260[0], loop 1, force 0, start 0.0: no conflicts)

| Anim | Its use |
|---|---|
| 0 | idle: end of state 3, states 7, 8 sub 1, 9 sub 4 |
| 1 | rise (5 -> 7), after a shot (8 sub 0), vt+0x6C state 9 sub 3 |
| 2 | shot (5 -> 8) |
| 3 | appear (state 3's start), state 11's end, vt+0x6C state 9 sub 2 |
| 4 | never played |
| 5 | special (9 sub 1) |

kReplace loop: `{1, 1, 1, 1, -1, 1, -1, ...}`; flyer: yes.

## Touch damage: gated by its state

vt+0x9C 0x822F1918 returns at once while +0xF3A4 < 4; from 4 up (death 11 / 12 too) it gives every shown +260
sprite's frame boxes with +168, no alpha test. **In mode 2 its state stays 0: it never hurts by touch.**

Fix: a mode-2 start write +0xF3A4 = 5 (its aim state). 5 rather than 4: vt+0x84 acts in state 4 [what it does: not
read], vt+0x6C acts only in 8 / 9, the touch box only needs >= 4. Same mechanism as oferia_MODE2.md.

## vt+0x6C 0x822ED590

Outside states 8 / 9 it only clears dead shot handles: harmless. 8 fires the bullet, 9 the 16 shots, both off
think-set timers (attack own 1 / 2: its kAttack rows are mode 1 only, so `attack own` does nothing in mode 2 today). Its special (9) uses the
helper object +0xF7D8 that only its state 0 makes: its think reads +0xF7D8 at 0x822F07C4 / 0x822F0D88 and skips it
when null or -1, so attack own 2 in mode 2 runs without it (its helper's effect missing). vt+0x84 0x822F2438 acts
only in state 4 and sets state 5.

## Its own appear (start-hidden)

State 1 passes at once when +0xF824 (placement "Hidden" 0), else waits for a player in its 400-px box (vt+0xB0).
State 2 shows +244[0] and drops it (`sub_82271ED0`) until +0xF7F8 reaches 2, hides it, sound 0x59. State 3 shows
+260[0], anim 3, a scale ramp (vt+0x54 [inferred: a scale]), colour flicker 0xFFFFFF00 / 0xFFFFFFFF until frame 40,
then anim 0 at frame 50 and state 4 / 5.

For mode 2: `show_at_start` (shows +260[0] once) and `kHiddenStart` (held until a player is in its room, §4), so it
appears on room entry with no drop. A preset can play its intro (`hide`, then `anim 3` and an opacity ramp).

## What its think did that mode 2 misses

Helper object +0xF7D8 (state 0; only its special uses it); +0x11D = 0; target +0xF7E0; facing sign +0xF81C every
frame; a think-only tail 0x822F0F10: `0x822F1128(obj, dt)`, a 10-point chain at +0xF3A8 (0x2C bytes each, sin/cos,
the flip; runs while +0xF7FE) [what consumes it: not read; if it is drawn (a trail), it will be missing], and sound
0x58 at each animation cycle's end in states 3..11 but 9 (its flap).

## Build

1. The mode-2 start write (oferia_MODE2.md): amala +0xF3A4 = 5. **Corrected 2026-12-09 (B-em-exe-sniper-no-target):**
   its set-target vt+0x48 (0x822EE1D0, called by the nearest-player pass sub_8224BB40) stores the handle +0x2C only in
   states 1 and 4, so at 5 from the start it never had a target (+96/+100 (0, 0)) and the start hold never let go. The
   write now keeps 1 until +96/+100 is filled, then 5, and goes back to 1 when it reads (0, 0) again.
2. kReplace row `{"amala", true, true, {1, 1, 1, 1, -1, 1, -1 x 10}}`; kHiddenStart += "amala".
3. Live check: unseen and harmless until a player enters its room, then seen and hurting by touch.
