# The Moldy Corpse (`matan0`): what "Only my AI" (mode 2) needs (read 2026-12-08)

Offline read for T-em-ai-exe-replace-more (TU2 image, `tools/ppc.py`). [seen] unless marked [inferred] or [not read].
Its own AI: matan0.md. Mode 2 replaces its think (vt+0x70); the activation (vt+0x68), vt+0x6C and the touch box vt+0x9C
still run, and its own think runs while it dies (hodai_exe.h, `kDying`).

## Vtable 0x821E45C8

vt+0x8 0x8232E780 setup, vt+0x68 0x8232E910 activation (shared with halfh, ENEMY_AI.md 4.5; halfh's slot not
re-checked), vt+0x6C 0x8232EBD0, vt+0x70 0x8232ED70 think, vt+0x9C 0x82245AF8 (the base box), vt+0x84 0x8232F958 hit.

## After the activation alone (what mode 2 starts from)

- Setup: body +260[0]; +244[0..3] (id 0x32, scale 1.1), +244[4] (0x35, scale 0.8), +244[5] (0x34), all six hidden
  (0x8232E7B0..0x8232E8E4).
- Activation: every sprite of both lists flipped by +120 (2 when >= 0, else 0), vt+0xC0(0) on each (clears an inner
  byte +0xA4; not a hide [inferred]: nothing in enemy code calls it with 1), box from its sprite (`sub_82243B08(obj, 0)`).
  No show / hide, alpha, animation, state or timer.
- So: **body shown** at the default alpha, state 0 (constructor), gravity +285 = 1 (constructor). Animation: the
  sprite's default from its load [not read]; its own state 0 plays anim 0 looped (the buried pose) at 0x8232EEC4.
- Collides (not in kNoCollision; the engine turns +293 on at the mode-2 start when it has feet points).

## Animations (all on +260[0], loop 1, force 0, r7 1: no conflicts)

| Anim | Its use | Site |
|---|---|---|
| 0 | buried (state 0 -> 1) | 0x8232EEC4 |
| 1, 2, 3, 4, 5 | the rise, one per sub-state (anim 2 repeats while +0xF4EC <= 2) | 0x8232F0C8, F094, F058, EFA8, EF54 |
| 6 | walk | 0x8232F4C8, 0x8232F5C0 |
| 7 | gas | 0x8232F6A0 |
| 8 | turn | 0x8232F41C |
| 9 | death | 0x8232F84C |

kReplace loop: `{1, 1, 1, 1, 1, 1, 1, 1, 1, 1, -1, -1, -1, -1, -1, -1}`.

## Touch damage

vt+0x9C is the base `0x82245AF8` (as ya_skl): every shown sprite's frame hitboxes with +168, no state or alpha test.
In mode 2 it hurts by touch from the start, wherever the shown frame has boxes; the original does the same while
buried [the buried frames' boxes: not read].

## vt+0x6C 0x8232EBD0

Acts only in state 6 with its request byte +0xF4FC set (the gas, attack own 1); else returns. Harmless in mode 2.

## What its think did that mode 2 misses

- State 0: +244[5] scale 0.8, anim 0, state 1, +0xF4D0 cleared.
- Every frame: position copied to +0xF4C8/+0xF4CC (its range test's home), side +0xF4E8 from the flip, +285 = 1 in
  state 1, and its own gravity add at the think's end (kAirG `per_frame` 5.0; mode 2 has the engine's gravity instead).
- `0x8232FA00(obj, 0..3)` in states past 2: its four parts +244[0..3] (structs at +0xF3A8 + i * 0x30). matan0.md says
  its death throws its body parts through it, so these are its death pieces [inferred; its body not read]. Its death runs
  its own think in mode 2, so they still fly.

## Blockers

None found. Start-hidden: no (it is shown buried in the original too). Open, not blocking: the default animation
before any `anim` (a preset says `anim 0` first to show the buried pose), and the rise needs `anim 1`..`anim 5`, each
to its end.

## Build

kReplace row `{"matan0", false, false, {1 x 10, -1 x 6}}`; no kHiddenStart. Live check: a copy stands buried, hurts
by touch, rises with anims 1-5 and walks with 6.
