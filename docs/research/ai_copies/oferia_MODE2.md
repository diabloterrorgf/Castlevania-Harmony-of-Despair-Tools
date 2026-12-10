# The Frozen Shade (`oferia`): what "Only my AI" (mode 2) needs (read 2026-12-08)

Offline read for T-em-ai-exe-replace-more (TU2 image, `tools/ppc.py`). [seen] unless marked [inferred] or [not read].
Its own AI: oferia.md. Mode 2 replaces its think (vt+0x70); the activation (vt+0x68), vt+0x6C and the touch box vt+0x9C
still run, and its own think runs while it dies.

## Vtable 0x821E4AE0

vt+0x8 0x823402F8 setup, vt+0x68 0x823403B0 activation, vt+0x6C 0x82340788, vt+0x70 0x82340EC8 think, vt+0x9C
0x82245AF8 (the base box), vt+0x84 0x82341F80 (sets +0xF598), vt+0x88 0x82341F98 death (writes state 6), vt+0x1C
0x82342A20 (places the +244 sprite every frame, without the think).

## After the activation alone

- Setup: 15 sprites in +260 (only +260[0] is ever animated), 1 in +244, hidden.
- Activation: every sprite of both lists flipped by +120 (2 when >= 0, else 0), vt+0x78 (animation time 25000.0 +
  u16(obj+6) * 0.001), vt+0xB0(5), vt+0xC0(0). No state, collision, animation, alpha, show or hide.
- So: **body shown, alpha 255** (the sprite's default), state 0, no collision (kNoCollision), no animation started.

## Animations (all on +260[0], loop 1, force 0: no conflicts)

| Anim | Its use | Sites |
|---|---|---|
| 0 | float / back to it | think 0x82341F48 (state 0), 0x823417F8, 0x823416C4, 0x823414DC; vt+0x6C 0x82340C30 |
| 1 | breath wind-up (state 4 sub 0) | 0x823415B0 |
| 2 | breath (vt+0x6C state 4 sub 3) | 0x8234098C |
| 3 | breath end | 0x823409D0 |
| 4 | turn (state 1's pick) | 0x82341E74 |

kReplace loop: `{1, 1, 1, 1, 1, -1, ...}`; flyer: yes (no collision of its own).

## Touch damage

vt+0x9C is the base `0x82245AF8`: shown sprites' frame hitboxes with +168, no alpha or state test. In mode 2 it hurts
by touch from the start, as the original.

## BLOCKER: vt+0x6C allocates every frame in state 0

vt+0x6C's dispatch (0x823407A8..0x823407C0) on state +0xF3A4: 0 -> 0x82340E04, 3 -> 0x82340C5C (the ice shot), 4 ->
its breath subs, else nothing. The state-0 branch [seen, 0x82340E04..0x82340EB8]: obj+0x58/+0x5C = its drawn position
(`sub_822400E0`), `sub_825FC4B0(heap, 0x1B0)`, `sub_8249A4C8(...)`, the result stored at +0xF594, **with no test of
+0xF594 first**. The original leaves state 0 in the same frame (think 0x82341F48: anim 0, state 1). In mode 2 nothing
leaves state 0, so a new breath object is made **every frame** and the old one is dropped (live, unreferenced).

Fix (engine, before or at its first mode-2 think): write state +0xF3A4 = 1, as its own state 0 does (and anim 0,
the wave timer +0xF56C random [its range: not read]). Whether vt+0x6C runs before or after the think in the base
update (`sub_82241300`) is [not read]: if after, the write comes first and no breath object is ever made; the breath
(attack own 2, should it get a mode-2 kAttack row; today mode 1 only) then takes vt+0x6C's no-object path (state 4 sub 3 tests +0xF594 for null at 0x823409A8..0x823409AC and still plays anim 3 and goes on: safe).

## What its think did that mode 2 misses

- Every frame (preamble, all states): side +0xF57C = +/-1 from the flip; alpha = 153 + 51 * cos(+0xF584) (+0xF584 +=
  dt), stored in +0xF580 and set through vt+0x8C (its ghostly shimmer, 102..204); +0xF54C/+0xF550 = +0x60/+0x64 [what
  they are: inferred, its spawn point]. In mode 2 it shows solid at 255 unless the AI uses `opacity`.
- No appear / fade-in of its own: start-hidden no.

## Build

1. A mode-2 start write (new: a per-class list of (offset, value) the engine stores once at the mode-2 start,
   word-checked like kTurn's sites): oferia +0xF3A4 = 1. The Amalaric Sniper needs the same mechanism
   (amala_MODE2.md).
2. kReplace row `{"oferia", true, false, {1, 1, 1, 1, 1, -1 x 11}}`.
3. Live check: a copy is seen, hurts by touch, and the stage's object count does not climb (one +0xF594 at most).
