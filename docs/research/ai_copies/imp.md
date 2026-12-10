# The Imp (`imp`), its own AI decoded (2026-11-29)

Read in TU2's image (`tools/ppc.py`) lined up with the recompiled C (`harmonyrecomp_recomp.7.cpp`; the bob in
`.117.cpp`). [seen] unless marked [inferred]. Used by `tools/hodlib/ai_originals/basegame_imp.json` and the proxy's Imp
entries. Units: px, px/s, s; dt is the think's f1.

## Object and vtable

- Vtable 0x821E4500: vt+0x4C 0x82329BA0 placement, vt+0x58 0x8232DEA8 death start, vt+0x68 0x8232A210 activation,
  vt+0x6C 0x8232A8E8 per-frame extras (the shot, the catch), vt+0x70 0x8232B1C0 think, vt+0x84 0x8232A858 (hit while
  grabbing: let go [inferred]).
- Think state +0xF3B0 (jump table 0x821DF430, states 0-10); sub-states +0xF3B4 (5), +0xF3B8 (6), +0xF3BC (7); timers
  +0xF3C0 (5, 7, 9), +0xF3FC (6).
- Acceleration +0xF3CC/+0xF3D0. The shared tail (0x8232D388) runs every state: v += a * dt, then when byte +0xF3D4 is set
  (the activation sets it) and v != 0, |v| is clamped to **100 px/s** (the whole speed).
- Target handle +0xF448 (state 1/2 take +0x2C, the nearest player's); P = the player's point (`sub_82448730`), O = its
  own drawn position (`sub_822400E0`: +88/+92 plus the first sprite's offset, so the bob counts).

## Placement (vt+0x4C)

- Nibble 0 ("Idle" in the level editor): 0 -> +0xF440 = 0; 1 -> +0xF440 = 1; 2 -> +0xF440 = 0, +0xF441 = 1; 3+ nothing.
- Nibble 1 ("Sight"): +0xF444 = n * 16.0, 0 -> 256.0.

## Activation (vt+0x68)

- +0xF3D8 = random(30, 70) (sideways gap), +0xF3DC = random(80, 120) (keep distance), +0xF430 = 16 (bob amplitude,
  constructor), +0xF3EC = 160, +0xF3F0 = 2000 (the swoop's numbers).
- Sprites (read again 2026-12-08, `tools/ppc.py dis 8232A210`, T-em-ai-exe-imp-fade): first sprite 0 (+0x108 list)
  colour 0xFFFFFFFF (vt+0x8C), flip (vt+0x70), then sprites 0 and 1 **both hidden** (vt+0x20(0) at 0x8232A404 /
  0x8232A438; sprite vt+0x20 0x8225BF70 stores byte +0xC, which the sprite's draw/update methods vt+0x0C..0x1C test
  first and skip when 0). Then, with r = the sprite's inner object (vt+0x98 0x825DDD20 returns +4):
  - **+0xF440 set ("Idle" 1):** r(0)+0x4C = 0.0, +0xF435 = 0, +0xF3C9 = 1, **sprite 0 shown** (vt+0x20(1)), fade mode
    +0xF3C8 = 0, timer +0xF3C4 = 0.0 (the fade at rest: nothing changes). Bob phase +0xF42C random.
  - **Clear ("Idle" 0 and 2):** r(0)+0x4C = 1.0, +0xF435 = 1, +0xF3C9 = 0, **sprite 0 stays hidden** (vt+0x20(0)),
    fade mode 1, timer 2.0 (also at rest).
  - Both: r(1)+0x4C = 0.0 (the catch sprite).
- The 2026-11-29 note "+0xF440 set: opacity starts 0" was wrong: r+0x4C is not the opacity (see Fade). Constants: 0.0 at
  0x821030C4, 1.0 at 0x82102FDC, 2.0 at 0x821D8F38 [seen].

## Fade `sub_8232D750(obj, dt)` (called once a frame by the think, 0x8232B4A0)

Only sprite 0. Timer T = +0xF3C4, mode +0xF3C8, done flag +0xF3C9. [seen]
- Mode 1: while T < 2: T += dt, r+0x4C = clamp(T * 0.5, 0, 1). At T >= 2, once (done == 1): r+0x4C = 1.0, done = 0,
  **sprite 0 hidden**.
- Mode 0: while T > 0: T -= dt, r+0x4C = clamp(T * 0.5, 0, 1). At T <= 0: r+0x4C = 0.0 every frame; once (done == 0):
  done = 1, +0xF435 = 0, **sprite 0 shown**.
- Only two places start it, both mode 0 with T = 2.0: state 3 (notice, with sound 190) and state 1 with +0xF441
  ("Idle" 2). Mode 1 is never started by the think (only the activation's rest state uses it).
- So in the base game: an "Idle" 1 imp is **shown from its activation**; an "Idle" 0 imp is **hidden until 2 s after
  it notices** a player (in its room and within Sight); an "Idle" 2 imp is hidden until 2 s after its first think.
- What r+0x4C is: [inferred] an animation time factor of the inner object, not the alpha. If it were the alpha an
  "Idle" 1 imp could never be seen (the fade at rest writes 0.0 every frame and no path from states 2 / 4 starts the
  fade). The opacity the death fades is the colour byte (vt+0x8C). Not followed into the frame code; a game look settles it.

## "Only my AI" (mode 2)

The replace start runs this activation but not the think, so the fade never runs (T-em-ai-exe-imp-fade):
- "Idle" 1 copy: shown at the start, r+0x4C = 0.0. It shows correctly.
- "Idle" 0 (the default) and 2 copies: sprite 0 stays hidden for good. The imp's `kReplace` row has show_at_start
  false, so the engine never shows it. Only the AI's own `show` shows it.
- The catch sprite (1) starts hidden either way, as in the base game.

## Every frame (think preamble)

- Not in states 0-2, not dying, and the target handle no longer a player: state 2 (back to the bobbing wait).
- Dying (+466): vt+0x58 every frame (see Death).
- Its room: `sub_823C3150(stage, x, y)` = the high byte of the stage cell word (the room id; 0 outside), asked at the
  **target's** point.

## States

- **0 start:** home = its drawn position; +0xF3A4 = the room at its own point; a = v = 0; state 2 when +0xF440, else 1.
- **1 wait (still):** a = v = 0, target = the nearest player. With +0xF441: fade setup, sound 190, state 2. Else wakes
  (state 3) when |dx| < +0xF444 and |dy| < +0xF444 and room(target) == +0xF3A4.
- **2 wait (bobbing):** the same test, then state 4 (no sound); bobs.
- **3 notice:** faces the target (first sprite flip 2 when the player is to the right, else 0), fade setup (+0xF3C4 =
  2.0, +0xF3C8 = 0: shown 2 s later, see Fade), **sound 190** at its position, state 4.
- **4 hover:** faces the target; bob(dt, |v|); attack timer +0xF41C capped at 7, += dt.
  - dist > keep (+0xF3DC): a = 1.2 * (dx, dy) - v (steers toward 1.2 x the offset).
  - else |dx| < gap (+0xF3D8): ax = 150 away from the player's side; ay = (O.y > P.y - 48) ? ay - 150 (it adds up) : -5 vy.
  - else: ax = -5 vx; ay = (O.y > P.y - 48) ? -150 : -5 vy; when the timer > 7: the pick `sub_8232D668`
    (RandInt(0, 15): < 5 state 5, < 10 state 6, else 7; sub-state 0), timer 0.
- **5 swoop:** sub 0: faces, aim = P, u = unit(P - O), a = 0, +0xF3E8 = (O.x > P.x), +0xF3D4 = 0. Sub 1 (0.75 s):
  v = -u * 160 * (1 - t/0.75)^2 (backs off, slowing). Then a = u * 2000, **sound 0x41**, sub 2 until it passes the aim
  point's x; sub 3 (1 s): a = (-3.5 vx, -5 vy - 700); then +0xF3D4 = 1, state 4.
- **6 grab:** faces every frame. Sub 0 (aborts with no player or player+0x93C set): sub 1 (1 s): bob amplitude 16*(1-t),
  drag; **sound 0xBC**. Subs 2/3: picture wiggle -12*sin(2 pi t / 0.3) for 1.2 s; pushes of 80 for 0.7 s each: away
  sideways, up, diagonal. Sub 4 (up to 4 s): dives at the player's body point; catch when within 10 px (decided on the
  player's own machine; online a 0x10-byte message, kind 0, then the same on every machine). Sub 5: v = a = 0, **sound
  0xBD**, its second sprite placed on the player and shown, anim 1 on it; the player held (player+0x93C = 1). Sub 6:
  stays on the player; 10 button presses or 3 s free them (+0xF44C). Sub 7: released (player+0x93C cleared), bob
  amplitude 16, state 4.
- **7 shot:** no animation of its own. Sub 1 (0.5 s): faces, bob amplitude 16*(1-2t), drag. Then v = a = 0, shot
  request +0xF44F (vt+0x6C makes the shot, class 0x1BC `sub_824DE900`, sets +0xF410 = 1.5), aim = unit to the player.
  Sub 2: after 1.5 s v = -aim * 10. Sub 3: bob amplitude 16, state 4.
- **9 dying:** (vt+0x58 first: unless already 9/10, timer 0, v = (+-100, -200) away from the player, a = (0, 800),
  +0xF3D4 = 0, second sprite hidden, **sound 0x38**, state 9.) For 1 s: colour/alpha 255 -> 0, **spin +-5 turns a
  second** (`sub_82240178(obj, 2 pi t * +-5, 0, 0)`); then removes itself (state 10).

## Bob `sub_8232D950(obj, dt, speed)`

Called in states 2, 4, 6 (subs 0-1), 7 (sub 1). Phase +0xF42C += dt; the first sprite's drawn offset (its vt+0x38) =
(0, sin(2 pi phase) * +0xF430 * (200 - speed) / 200): 16 px, once a second, less when it flies fast. The position
does not bob; only the picture.

## Sound call

`sub_82250AD8(id, int x, int y)` -> `sub_82599310(id, float pos[2]*, 0)`: a positional sound. Ids seen: 190 notice,
0x41 swoop, 0xBC grab, 0xBD catch, 0x38 death.
