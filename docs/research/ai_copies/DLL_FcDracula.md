# The Count (`DLL_FcDracula`), its own AI decoded (2026-11-29)

Image base 0x8BF00000 (the DLC boss slot). [seen] unless marked; the existing decoding (sources in the JSON),
rechecked at the addresses below. Used by `tools/hodlib/ai_originals/dlc_DLL_FcDracula.json`.

## States (think 0x8BF12800 -> 0x8BF129A8, +17604, table 0x8BF01DB8)
- **0 measure**: waits for +545 == +544 (a player in his room), measures the room's columns. **1 rise**
  0x8BF12EA0: a part rises 44 px at 14.67 px/s (3 s).
- **2 teleport** 0x8BF12F50: fades out, glides unseen to a random column in 1.5 s (1 s when `vt+0x40`, s16, Hard),
  fades in facing the player or away from a near edge. **3 dash** 0x8BF131B0: 400 px/s to the room edge behind him
  (chance 4000 / 10000; 8000 on Hard, from 0x8BF149B8).
- Room columns (2026-12-08, Reserve 175, B-em-oa-dracula-leaves-room): +0x454C / +0x4550 room left / right px,
  +0x4554 column count N, target column +0x44E4; a column's x is left + 16 c clamped to [left + 16, right - 16]
  (0x8BF13260, 0x8BF130D4), so he never ends a move outside his room. Teleport (after the hellfire, 0x8BF149B8):
  c = RandInt(-2, N + 2) clamped to 0..N-1; the landing turn flag +0x44E8 is 1 (right) when c < 4, 0 when c >= N - 4,
  else toward the player's x at the decision; 0x8BF14FA8 writes +0x4528 = +1 right / -1 left. The glide is
  vx = (x(c) - x) / 1.5 (1 s Hard), then x = x(c). Dash (after a teleport): only when the player is **behind** him
  (+0x4528 > 0 and player x < x, or the mirror) and at least 4 columns lie behind him (c >= 4 facing right,
  c < N - 4 facing left); chance 4000 (8000 Hard) of RandInt(0, 10000); target c = 0 facing right, N - 1 facing
  left. The dash does not turn him: a backdash at 400 px/s (0x8BF01E94) until x(c) or a wall (0x8BF15020), then
  x = x(c) and 1 s (0x8BF01EEC) before the next decision.
- **4 hellfire** 0x8BF13348 + 0x8BF15328: shot 11/6, 5 shots -0.87..-0.26 rad, 700..500 px/s (Hard: a second
  volley of 7).
- **5 transform** 0x8BF135B8 at HP <= 60% (0x8BF15068), 1.5 + 0.5 s.
- **6 hops** 0x8BF13888 (table 0x8BF01D2C), **7 leap** 0x8BF13B78, **8 flame waves** 0x8BF13F30, **9 charge**
  0x8BF14100, **10 far spell** 0x8BF145F0 (when the player leaves his room), **11** death (its own).
- Decisions 0x8BF148E8 (0.5 s pause), 0x8BF14C58 true form (4000 / 6400, 2000 + |dx| * 15.625 capped 9500).
- Online: the host decides; message queue +17900.

## Sounds
None of his own in the decision code read.

## Shot start point (2026-12-07, Reserve 156)

Read in the retail module (`hodxex.exe` flat image, capstone); "X ahead, Y down" as the Enemy Maker's `shoot ... from X, Y` (side = its facing, +1 right). The copy preset uses it.

- Hellfire 0x8BF13348 -> 0x8BF15328: from (x - side * 8, y - 32) (0x8BF01EBC = 8, 0x8BF01DF0 = 32), passed
  as r4; the Hard second volley (r5 = 1, -side) from the same point: `from -8, -32`.
- Flame waves 0x8BF13F30: the emitter +17800 (0x8BF15558) keeps the cast point (x + side * 8, y - 44)
  (0x8BF01EC0 = 44); each wave 0x8BF125B8 starts 2 px out along its angle (0x8BF01DA0 = 2): `from 8, -44`.

## Presentation constants (2026-12-08, the AI engine shared-fixes session)

Read in the retail module's image (`enemyclone.unpack`, image 0x8BF00000), the words the Opus max review listed as R1
(DRACULA_AI_REVIEW_1208.md "How the original presents him"):

| Word | Value | Used for |
|---|---|---|
| 0x8BF01D38 | -44.0 | the rise's target: his head part (part 2) drawn 44 px up (+17688) in the fight pose |
| 0x8BF31154 | -14.67 | the rise's speed, px/s (3 s for 44 px) |
| 0x8BF01EB8 | 1.5 | the rise's cape blink; the teleport glide (Normal) |
| 0x8BF01EEC | 1.0 | the teleport's blink-in; the glide on Hard |
| 0x8BF01E98 | 0.3 | hellfire: from the cast's frame 4 to the fan |
| 0x8BF01D6C | -1.0 | hellfire's head blink after the fan: a negative time, so no visible blink (the fader then leaves it, unhittable) [inferred from the fader 0x8BF113E8's mode 4] |
| 0x8BF01D34 | 0.5 | hellfire's end: the cape turns "shown, not hittable" 0.5 s after the fan's 1.5 s |

His cape's frame (`anim_frame`): part 1 +8 is the sprite's frame number the exe writes each frame (82254840 ->
s172 with sub_823D4098's answer); his hellfire fires at `lwz r11,140(r11)` (part 1 +8) == 4.
