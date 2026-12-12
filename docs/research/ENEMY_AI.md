# Enemy AI for cloned enemies: how a DLC enemy works inside, and the AI engine

Static reading of the recompiled DLC enemy DLLs and the exe (2026-11-12; nothing here was checked in the game yet).
Part 1 is the engine built on it; parts 2 and 3 are the two research reports it rests on (object layout and movement;
exe services, shots, players, damage). See ENEMY_DLLS.md §6 for clones, the HoD proxy and module building.

## 1. The engine (tools/enemyai)

- **What runs:** a cloned enemy's module has the engine (`hodai_engine.cpp`, with the interpreter `hodai_vm.h`)
  linked in. The AI the Enemy Maker made is bytecode (`hodlib/enemyai.py`) in the clone's **AI area**: guest
  image + 0x80000, 64 KB, header `"HAIM"`, mode (1 = beside the enemy's own AI, 2 = instead of it), u32 length,
  bytecode. The install writes it (`customenemies.finalize` → `enemyclone.write_ai`), so changing an AI needs no
  module rebuild. The image is padded to 0x90000 for it; the call table moved to slot + 0xA0000.
- **Hook:** every generated function `sub_X` is a weak alias of `__imp__sub_X` in both SDKs. The engine defines the
  clone's think (vtable slot 7, +28; `enemyclone.THINK` lists it for all 40 bases) strongly, so the game's calls and
  the module's function table reach the engine. It calls `__imp__sub_X` for the enemy's own think (mode 1).
- **Each frame** (one VM state per enemy object, keyed by its address and handle +17404):
  - mode 1 runs the enemy's own think first;
  - the bytecode runs until it waits, ends its state or 2000 ops;
  - the movement setting is applied: velocity +172/+176 (px/s, kept finite and within ±3000; a `move`'s speed at most
    the game's step cap, 8·59.94 px/s: §1 "The game's movement rules"); the exe integrates and collides.
- **HP and the target arrive before think:** the think phase's mask +17576 stays −1 ("everything") from the base
  constructor (0x88412B28) in the bases seen, so HP (bit 0x8) and the target handle (0x20) are pushed before each
  think (§4). The masks also choose what is pulled back, so the engine never changes them. "No target" is tested by
  the target position (0, 0), which the exe always writes.
- **At an enemy's start, mode 2** shows part 0 at full size and turns the touch box on (+17480 = 0), as the enemy's
  own think would (a zombie rising). Other parts stay as they are: they are effects its own code shows (the zombie's
  part 1 is its death burst).
- **`attack`** keeps the box flag +17480 it found and puts it back when the attack ends (or when the enemy dies).
- **The AI area is read again when it changes** (its header each frame, its bytes when a new enemy starts): the game
  keeps one module per clone, and each installed level carries its own copy of the AI.
- **Dying (+64):** the AI rests. In mode 2 a box the engine turned on (its start, an attack) is turned off (+17480 = 1)
  after the enemy's own think, every dying frame; in mode 1 only once, when an attack of the AI was going on. In mode 2 the velocity is zeroed and the
  enemy's own think runs, for its death (not checked in the game).
- **Bindings:**

  | Script | Engine |
  | --- | --- |
  | `distance(player)`, `dx`, `dy` | nearest player +156/+160 (the exe picks it), none when it is (0, 0) |
  | `distance(home)` | own position +164/+168 at the first frame |
  | `on_ground` | not +67 (airborne) |
  | `wall_ahead` | the exe's wall queries asked by the engine itself past its body's wall points (review round 38: §1 "The game's movement rules"); without them the probe results +608 / +612 by facing |
  | `ledge_ahead` | the exe's floor queries asked by the engine itself under its body's floor line (round 38); without them floor probe +600 == 0 |
  | `hp`, `hp_percent` | +488 / +492 (floats) |
  | `anim_done` | part 0 +40 |
  | `move …` | velocity each frame (its speed at most the game's step cap, about 8 px a frame), facing set to the direction |
  | `gravity on/off` | +553 (a base without a box of its own: only while it has the engine's box; said before, it applies at `walls on`) |
  | `walls off` / `on` | only on a change. Off: +689 = 1 (all collision off). On: a base with a box of its own asks for it again (+688 or +687 = 1; its rectangle +668 / frame +664 is still there); any other base (flyers, Dracula, the Merman and Fish Head in mode 2) gets the engine's body box after the box check (below): +668..+680 = `HODAI_BOX_L/T/R/B` (`enemyclone.FLY_BOX`: a hitbox's sides and top, bottom b = the sprite's lowest visible row + 2; the bat: lowest visible row 7, b = 9), +688 = 1, and +553 = 1 only if the AI said `gravity on`. `walls off` while the check runs or waits cancels it (no box is asked for). Dracula in mode 1 gets the box at once, unchecked (the probe is his own think's). A box request clears a pending +689 first (the pull handles +689 last, so "off" would win). The exe's box (`sub_82243B90`) replaces every point the enemy had. While a walker's collision is off the engine adds gravity when the AI or the enemy has it on (+553); a flyer without a box never falls |
  | `face`, `turn` | (2026-11-15) the base's own turn function where it has one (16 bases, `enemyclone.TURN`: side ±1.0 in f1, Dracula r4/r5), called only when it faces the other way and has the parts that function writes (else its stores made by the engine, the same parts by the same rule: ENEMY_DLLS.md 6.6); else the library's s186 on each part whose flip (+48: 0 = art facing left, 2 = mirrored = right) differs; the flip for each side is the base's own (`enemyclone.FLIP`: the Bone Pillar, Death, the Ghost, the Medusa Head, the Fleaman and Hisyouka have art that faces right, 2 = left); nothing on the six bases whose own code never turns their body (`enemyclone.NO_FLIP`, Legion among them): the engine keeps the AI's side itself |
  | `anim N` | part 0 through the library's SetAnim s199 (+0 = N, +40 = 0, +28 = 1), with the part's own mode +43 and speed +84 passed back in |
  | `attack N` | anim N and the attack box on (+17480 = 0, stored: no library setter) for 0.6 s |
  | (all speeds, gravity, "off") | (2026-11-15) through the library on the clone: s123 velocity, s122 position (the box check's lift), s163 gravity, s75 +689, s187 / s192 part 0 at the replace start. Each slot checked first; without room on the guest stack, or a slot that differs, the engine makes the same stores (ENEMY_DLLS.md 6.6) |
  | `shoot "name"` | a 60-byte ShotReq appended to the vector at +456: (2026-11-15) through the base's own PushEffect where it links one (22 bases, `enemyclone.PUSH_EFFECT`), else by the engine, grown with the exe's allocate 0x82441500 / free 0x8245BE70. At most 3 shots a frame and 8 in any 60 frames per enemy (`hodai_vm.h` kShotsPerFrame / kShotsPerSecond, the same in `enemyai.Vm`): a shoot over a cap is dropped and the AI goes on (each shot is a heap object in the game; a shoot in a `while` with no wait asked for about 250 a frame). 3 is Dracula's three-way spread, the most a preset fires in one frame (Legion's entry volley is 3 too); no preset fires more than 4 in a second. The vector also never holds more than 16 requests (a guard: the exe empties it after think). `enemyai.check` warns, without refusing, about a shoot in a `while` with no wait and one that runs each frame (a rule or timed actions with every 0, each-frame actions); the page shows the warnings (`enemies_ai.js` shotWarnings, the same scan), and a rule whose action becomes `shoot` gets every 1 s |
  | `spawn` | not in the game, and refused by the compiler: DLC enemy code cannot create enemies (§3). The user chose (2026-11-13) projectile minions instead: `shoot "fly swarm"` (Beelzebub's flies) or `shoot "legion body"` (Legion's bodies), as the bosses do; the "summoner" preset does this |
  | `jump H` | vy = −`hodgame::jump_speed(H)` on the ground: the speed that rises H px under the game's own gravity and step cap (round 38; was −√(2·900·H), which rose about 1.5·H in the game). A base without a box of its own: only with the engine's box |
  | `leash R` | no horizontal velocity that takes it farther than R from its start |

  Shot names map to the game's (type, id) pairs in `enemyai.SHOTS`.
- **Replace mode** also makes sprite part 0 visible and full size on the first frame and turns the touch box on (a
  zombie's own think would have raised it from the floor). Without the exe's queries (their code check failed) the
  engine sets its own wall and floor probes in replace mode, and in extend mode once the AI has taken over the
  movement; with them it writes no probe (round 38). (2026-11-15: written after the AI ran, for the next frame, so a
  base turn function's own floor probe is followed by the engine's for the new side.)
- **Checked in the game** (2026-11-13, Dojutsu's release, Grave Ghoul = a zombie clone in the Enemy Maker's test room,
  frames at ~10/s):
  - mode 1 (extend), `every 2: face player; shoot "axe" speed 3 angle 20`: the buried zombies throw axes toward the
    player every 2 s (the shot request works, without preloading);
  - mode 2 (replace), chase: the zombies are visible at once (part 0 shown), walk to the player and hurt them (15
    damage, again and again: the touch box is on);
  - mode 2, `jump 120`, `gravity off`, hover, then `move fly toward player`: they rise about 100 px, hang in the air
    and fly diagonally down to the player;
  - mode 2, `move patrol 1` + `every 3: jump 48`: they walk and jump about 50 px every 3 s and land again.
  - Again at 56-93 frames a second with the enemies tracked per frame (03:07-03:12, after the per-base collision
    change): chase (floor height steady, both reach the player, red damage numbers), patrol + `every 3: jump 48`
    (jumps about 50 px every 3.0 s, about 1 s in the air, lands at the same height), `jump 120` + hover + fly (rises
    about 97 px, holds the height for 1.5 s, flies diagonally down to the player).
  - Wrexxial (v0.6.0), through the editor's Play route (which lists Play's copy in the game's DLC list): the chase
    works the same (walks on the floor, hits the player).
- **Checked in the game** (2026-11-13): a bat clone with `walls on` + `gravity on` lands and stands on the floor
  (with the box bottom b = its lowest visible row + 2: lowest visible row 7, b = 9).
- **Still to check in the game:** walls off and on; the rest of walls for flyers (a bat or ghost with `walls on`:
  stopped by a wall, by a ceiling, jumping; exe +293 / +424 / +428 / +432 after the request; the pop when the box comes
  on inside a wall; tunnelling at high speed); the box check (a flyer that turns walls on at floor level, inside a
  floor, beside or inside a wall, under a low ceiling: moved out or kept waiting, stuck only in a space tighter than its
  box; held still while it checks; the side feet and wall point rules; a jump said while it waits); Dracula's +686 feet point (does he stand on floors with his own
  think?) and his `walls on`; the other `FLY_BOX` sizes (from the art; only the bat's is checked); attack boxes and
  replace mode on other bases (several parts, bosses); a revive in place; the jump constant on other bases.
- **Collision per base** (`enemyclone.COLLISION`, built into each module as `HODAI_BASE_BOX` and
  `HODAI_BOX_IN_THINK`): a scan of the 40 DLC enemy DLLs for their own stores to +684..+689 (outside the shared
  library code), and which function makes them. 17 bases ask for a box from their rectangle (+688), 4 from their
  sprite (+687: Red Skeleton, Warg, Fish Head, Ryukotsu); the others never ask for a box, so the game gives them no
  physics (bats, ghosts, Medusa heads, Death, Medusa, the White Dragon, Gaibon, Ukobach...); the game still answers
  their wall and floor probes (the think wrapper `sub_82252E88` checks only the probe flags, and +67 comes from a
  floor query when +293 is 0). Dracula asks for one **feet** point (+686: his Init stores (0, −1) at +656 and turns
  gravity on), which turns physics on. So he most likely stands on floors, with no walls and no head point [inferred,
  to check in the game; an earlier version of this doc called +686 a ceiling point and said he had nothing to stand
  on]. Until that check the engine keeps treating him as a flyer (mode 2 turns +553 off for him, and his gravity goes
  off once the AI moves him). The Merman and the Fish Head ask only from their think, which mode 2 does not run: with
  "only my AI" they have no physics either (`COLLISION_IN_THINK`).
- **Falling and flying:** in mode 2 an enemy with a box of its own falls (the engine turns +553 on at its start, since
  walkers such as the Mummy, the Creature, the Warg and Slogra never turn the game's gravity on themselves) unless the
  AI says `gravity off`; then `move` goes up and down too. A `jump` turns gravity on when the AI did not say
  otherwise. A base without a box of its own (no physics, or Dracula's single point) flies and passes through walls
  (patrol still turns at them: the probes are answered) until the AI says `walls on`. Then the engine asks the game
  for its body box (`enemyclone.FLY_BOX`, built in as `HODAI_BOX_L/T/R/B`), after the box check (below): walls,
  floors and ceilings stop it, and `on_ground` is right for it (+67 comes from its feet points). It keeps flying
  until the AI says `gravity on` (then it
  falls and lands, and `move` is horizontal again); `jump` works for it with a box. `walls off` takes the box away
  (+689): it flies again, with no collision and no game gravity (its +553 stays as the AI set it; the exe applies
  gravity only while it collides), and it never gets the engine's own gravity. Its wall and floor probes come from its
  box, since its pivot is often its middle, and walkers' from theirs (round 38: §1 "The game's movement rules"). Requests are sent only on a change (each one resets the points). A revive
  in place puts its collision back as the base has it. Dying, the engine zeroes vy of an enemy without collision (a
  dying flyer no longer drifts on the AI's last vy).
- **Box requests** (`sub_82243B90`, from the rectangle r = {l, t, r, b}: ints, px from the position = the sprite
  pivot, y down, t < b) [seen in code]:
  - head point (+304 list, +424 = 1): (floor((l + r) / 2), t + 1), tested against ceilings at y − 1;
  - feet points (+400 list, +432 = 3): (floor((l + r) / 2), b − 1), (max(floor((l − r) / 2), −25), b − 1) and
    (min(floor((r − l) / 2), 25), b − 1), tested against floors at y + 1;
  - wall points (+320 list, +428 = n + 1, n = trunc((|b − t| − 4) / 16) ≤ 10), x = hw = |floor((l − r) / 2)| =
    ceil((r − l) / 2) clamped to 25 (the left foot's x as a magnitude: one px more than floor((r − l) / 2) for an odd
    width, round 40): n = 0: (hw, floor((t + b) / 2)); otherwise (hw, b − 4), then (hw, b − 4 − 16i) for i = 1..n;
    tested on the side of vx;
  - then +293 = 1. The counts are set, not added to: it replaces every point registered before. Pure arithmetic: it
    cannot crash; the box is at most 50 px wide and always symmetric about the pivot x (only the centre feet point
    uses (l + r) / 2).
  - The pull handles +684, +685, +686, +687, +688, then +689: "on" and "off" pending in the same frame give "off".
  - **The 16 px freeze** [seen in code, r26-r28: `sub_82243EA8`; not checked in the game]: each frame with a box the
    step puts the position back to the previous frame's (+88/+92 = +112/+116, 0x8224586C), so the enemy cannot move,
    while one of its points starts 16 px or more inside a solid. In the step's order:
    - the first push (r25, 0x82243FA4-0x82244238): the centre feet's floor depth at B (the feet point b − 1, tested
      at + 1: pivot + b) when it is 1-16 px, else the head's ceiling depth at T (head point t + 1, tested at − 1:
      pivot + t) when 1-16 px; both: by the sign of vy [inferred], none when vy = 0; deeper: none. All the tests
      below are made at y + that push;
    - with vx = 0 (0x82244640-0x822448EC), the wall points at x = ±(hw + 1), right side first: a wall cell (code & 2;
      the wall queries `823C2720` / `823C2468` look at that one cell) at the point's far column (15 on the right, 0 on
      the left: 16 px in) freezes; nearer its edge it is pushed out toward the body (the push is added to the feet and
      head x), into the cell beside it, so when that one is a wall too the next frame freezes there. (With vx ≠ 0 only
      the side of vx is tested, and it is only pushed out.)
    - the feet (0x82244918-0x82244A70, 0x82245010-0x82245188): the first of the three (centre, left, right: x =
      floor((l + r) / 2), max(−25, floor((l − r) / 2)), min(25, floor((r − l) / 2))) in a floor (`823C2D80`: code & 1,
      stepping up a cell at a time while the depth is at most 16) freezes when its test point and the cell above it
      are both floor (for the centre at B, for a side at B − 1, which comes to the same two cells);
    - the head (0x82244A94-0x82244BA8): its test point and the cell below it both ceiling (`823C29C8`: code & 2).
    A depth of exactly 16 is caught by the first push, so the two-cell rule is the freeze for full cells.
  - **The engine's box check** (bases without a box of their own, `!base_box()`; not Dracula in mode 1, below):
    `walls on` does not ask for the box at once. The engine asks the cell code of one point a frame, answered at the
    start of the next think: through the exe's cell query `823C31D8` itself (position + offset, truncated as the exe
    does), and only where that can't be asked through the cell code probe (§1.6: +629 on, +620/+624 offset, +628 the
    collision byte; out of the level = 3). The probe's origin is not the position (B-em-legion-walls-no-box, found
    2026-12-07): the think wrapper adds the offset to `sub_822400E0(stand-in, 0, 0)`, the world position of the
    stand-in's sprite part 0 (+88 plus the part's vt+60; `sub_82240C18`: +278 set, +281 clear, part 0 in its list
    +264), else the constant (0, 0) at `0x82931AC0`. Legion has no parts, so every probe question was asked around
    the map's origin and came back solid: it never got its box. The probe fallback sends the offset from (0, 0) for a
    body with no parts. All the wall and floor mailbox probes (+568..+619) have the same origin. One cell a frame: the head
    (T, then T + 16 when T is ceiling) and the centre feet (B, then B − 16 when B is floor), which give the game's
    push; then the other of those two again at the pushed y, the side feet (B − 16 first: free → fine), and every wall
    point on both sides (its cell; a wall → its column from the position: the far one → no box; else the cell beside
    it toward the body: a wall → no box), all at y + push. The centre feet deep with the head's test point free (sunk
    in a floor): up 8 px (+168; the pull's 0x4000 block copies the DLL position to the exe); the head deep (feet
    fine): down 8 px; then the whole check again. At most 4 moves (32 px) after a `walls on`, one way in a check. The
    centre feet deep with the head's test point solid too (the body inside a wall or a block: flying through a thick
    wall, or a box no taller than 16 px with its feet 16 px in a floor), anything else deep (a side foot, a wall point),
    or no move left: no box now and no move, the check again 8 frames later; meanwhile the enemy flies on as its AI
    says, without collision, and gets the box once it is clear (a flyer that flew into a wall with walls off gets it
    on the far side, at the height it flew in). While a check runs, and in the frame it asks for the box, the engine
    holds the enemy still: vx = vy = 0, also when no AI move is set (mode 1, its own think's speed), so the answers
    still hold where it asks for the box and the game's push is the one worked out. In mode 1 the speed it would have
    had (its own think's, or the AI's move) is kept and written back to +172/+176 before its own think the next
    frame: the exe copies its speed back before every think, so its think would otherwise read the held 0, and a base
    that keeps its speed across frames would lose it (the bat's swoop, `dll_fcbat` `sub_883119C8`, adds its
    acceleration to the current +172/+176 and drifted backward after the check; the Medusa Head sets its speed once
    on entering its state 2, `sub_88811B58`, and stood still there). Once the check ends its own speed is as it was.
    A base that writes its own position in its own code beside the AI (mode 1: Death, Gaibon, the Medusa Head in its
    state 3, `sub_88811C50`, and others) is not held. A `jump` said while it waits (or in the box frame) is kept, the
    latest height, and done the frame after the box came (if the box is still on and it stands on something): the
    Merman preset with "only my AI" says `walls on` and `jump` in one frame. A kept jump is dropped when the box comes
    more than 30 frames (0.5 s) after it was said (the AI has moved on by then), and `walls off` before the box drops
    it. In the air the box comes after 6 questions for the bat (1 wall point
    a side), 12 for Legion (4), 14 for Gaibon (5); a bat standing on the floor 8. Half cells and slopes count as whole
    cells, and a side foot in a wall counts as deep. **The known limit:** the check is not the game's whole collision
    step (the game's wall push, which it adds to the feet before their test, is not modelled, nor its moving branch).
    It checks the head, the feet and the wall points before asking for the box and holds the enemy still meanwhile,
    but `walls on` inside a space tighter than the box (a corridor lower than the box, or beside a pillar thinner than
    the box) can still give it a box that leaves it stuck until the AI says `walls off`; so do the first moves with
    the box at a high speed into a wall or step. A base that moves itself in mode 1 (writing its position: Death,
    Gaibon, the Medusa Head in its state 3...) is not held, so it can move between the questions and end up stuck
    when the box comes. Dracula beside his own AI gets the box at once, unchecked (below): a ceiling lower than his
    box, or a wall point 16 px in a wall, can still freeze him. A box 16 px tall or less (the bat) whose feet start
    16 px or more inside a floor waits instead of being lifted (its head point is in the floor too). Advice for
    players: turn walls on in the open. `walls off` cancels
    the check; dying stops it; a revive starts clean. The enemy's own +620..+629 are kept and given back before its
    own think the next frame. **Dracula and the Fish Man** use this probe in their own code (a scan of the 42 modules
    for +629 stores and +628 reads outside the library: Dracula `sub_8BF12380`, `sub_8BF12B08`; the Fish Man
    `sub_88911588`, `sub_889119B0`, `sub_88911B58`, `sub_88911FE8`, `sub_88912200`, `sub_88912548`,
    `sub_88912630`; no other base). Dracula's scan reads +628 = 0 as "the cell I asked is free" and asks the next
    one, so in mode 1 (his think runs) the engine does not use the probe for him: his `walls on` asks for the box at
    once, unchecked, as before (his own feet point keeps his feet out of floors, as read in the code; a ceiling lower
    than his box or a wall point 16 px in a wall can still freeze him). The Fish Man in mode 1 asks for its own box
    in its think, so it never waits for the engine's; in mode 2 neither think runs, and both are checked.
    [harness-tested with the freeze rules above, not checked in the game]
  - **+687 (box from the sprite) has two silent ways to fail**, so the engine never uses it for a base that does not:
    while the sprites are still loading the request is dropped (its pending byte already cleared); and when the
    frame (+664) has no hitbox, the sprite call returns without writing the rectangle and `82243B90` reads stack
    garbage (an absurd box, points far outside the map).
- **Tests without the game:**
  - `tools/enemyai/vm_test.py`: the C++ interpreter against the Python reference VM, frame by frame (one program
    fires in a tight loop: the shot caps).
  - `tools/enemyai/gen_fly_box.py --check`: `enemyclone.FLY_BOX` against the installed DLC's sprites (the script
    prints the table when run without `--check`). Sides and top: hitbox 0 of the first key frame that has one
    (made symmetric, at most 25); bottom: b = that frame's lowest visible row (its lowest pixel with alpha > 0) + 2
    (the bat: lowest visible row 7, b = 9; gen_fly_box.py counts it as the row below that pixel, + 1), so the feet
    points (b − 1) are on the row just below the sprite, as the walkers' boxes (hitbox bottom 0 at the feet, b = 1)
    stand on the floor. Hand-picked frames for the bat (flying frames), Dracula (standing), Beelzebub (frame 0), the White Dragon
    and Legion (frame 0); the Merman's box is what its own think sends.
  - the scratchpad checks of the compiler, the rules and graph forms, and the install into the AI area.

### The game's movement rules (review round 38, both engines: `tools/enemyai/hodai_game.h`)

A review of 2026-11-14 compared the game's own rules with both engines (the HoD proxy's on base-game clones,
`hodai_exe.h`, and this one in cloned modules) and ported them to Python as test oracles (the parity review's
`gamegrid.py`: the cell queries and `sub_82243B90`'s points; `gamestep.py`: the ground step with slope walking, the wall
push, gravity and the step cap). Both engines now share them in `hodai_game.h` [seen in code; not checked in the game]:
- **The step cap** (`sub_82241F10`, constants 0x8291CC3C / 0x8291CC40, 0x821F4974, 0x821C0328): the game moves an
  enemy at most 8·dt·59.94 px a frame (about 8 px, 479.5 px/s), whatever its velocity. The engines clamp a `move`'s
  speed there (they allowed 50 px a frame) and the AI check warns about a `move` at a speed above 8
  (`enemyai.move_warnings`, shown with the shot warnings). The cap is on the whole step: a (vx, vy)·dt longer than it
  is normalised to that length (`sub_82454930`), so a jump made while moving fast rises slower; since review round 39
  the engines and the preview work out a jump's speed with the horizontal speed the move ends that frame with (held
  for the whole jump; a turn keeps its size, a stop mid-jump makes it rise a little higher than asked).
- **Gravity** (`sub_82243EA8` 0x82244BBC, airborne frames only): vy += k·600·dt + k·0.5·0.8·t², 0.8 the float at
  0x821C497C (review round 39: round 38 had written 3π/4, so the t² term was about 2.9 times too strong; tested against
  the image: `t_parity.py` and `t_bgclone.py` read 0x821C497C from `work/re/default_image.bin`), t the air time (+288,
  dt added first), k = +232 the gravity scale: 1.0 from the base constructor 0x8223FCE8; pros halves it in its
  first update (vt+8 `sub_82342E78`, called once before its first think; 0x82342F7C: `lfs f0,0xE8(r31); fmuls f0,f0,f31; stfs f0,0xE8(r31)`, 0.5), cyupa's think sets 0.7
  (0x822FE254) [seen in code]; landing zeroes vy and t; the frame of a jump is still grounded (no gravity). The
  engines assumed 900 px/s², so `jump 48` rose about 74 px (0.98 s in the air) instead of 46. **`jump H`** now sets vy =
  −`jump_speed(H, k, vx)`: a bisection over that rule (the jump frame without gravity, then gravity before each capped
  step) for the speed whose peak is H (48 px: 235 px/s, was 294). On base-game clones k is the clone's own +232
  (believed when finite and 0 < k ≤ 16, else 1); the DLC stand-in's +232 stays the base constructor's 1.0 (no stand-in
  code writes it, and the mirror object has no copy), so the DLC engine uses 1 (since 2026-11-15 times the enemy's own
  Gravity, which the engine writes there: section 4.9); the preview uses `customenemies.effective_gravity` (the class's
  own, `BASE_GAME_GRAVITY`: pros 0.5, cyupa 0.7, times the enemy's own Gravity; **known limit:** cyupa's think sets 0.7 in only one of its
  states, while the preview always uses it). **H is at most 1700** (`kJumpMax`): the engines write at most
  3000 px/s (`kMaxSpeed`), which rises 1844 px standing and 1725 px moving at the step cap at k = 1, so 1700 is
  reachable either way (round 38's 2000 needed more than 3000 px/s and was cut short silently); a constant `jump` above
  it is a warning in the Enemy Maker (`enemyai.move_warnings`). The solver's last answer is kept per enemy
  (`hodgame::JumpCache`: height, scale, horizontal speed), so `while 1: jump H` solves once, not up to 500 times a frame. The engines' own gravity while the AI has walls off follows the game's rule too since round 40 (`hodgame::fall`: k · 600 · dt + k · 0.4 · t², t its own air time; none on the frame of a jump, as the game's jump frame), so `jump 48` with walls off rises 48 px as with walls on (it was 600 px/s² alone, with gravity added on the jump frame: about 46 px). **frank** is the one class whose step is its own (vt+0x74 = `sub_82316CC8`; the other 42 classes have `sub_82241F10`, a scan of the vtables): it has no cap, so the HoD proxy's engine neither caps its speed nor solves its jump with the cap (`ClassInfo::step_cap`, the proxy's `kNoStepCap`, `customenemies.BASE_GAME_NO_STEP_CAP`; the AI check's speed warning and the preview follow it; round 40). The
  in-game checks of 2026-11-13 measured "about 50 px" for `jump 48` with the old speed but "about 1 s in the air",
  which is the review's model (0.98 s; 900 px/s² would give 0.65 s); the height was read off captures, so it is owed
  again with a known reference (`owed-game-tests.md`).
- **wall_ahead / ledge_ahead** from the enemy's own collision points, through the exe's read-only queries: the wall
  services `0x8225B080` / `0x8225B0C8`, the floor service `0x8225B150` and the cell type query `sub_823C31D8` (given
  the stage pointer `*0x8291D918`). This engine now asks them itself, as it calls the exe's allocator
  (`REX_CALL_INDIRECT_FUNC`; the same addresses in both recomps), after checking the code there against the words the
  tools know (the HoD proxy's checks for its engine: the services' stage loads and query calls; the cell query's
  head, the wall loop's calls of it and of the slope sets, the sets' first compares, the `lis` of the stage pointer),
  each word read only where `VirtualQuery` says the page is committed and readable; a mismatch leaves the probe
  mailbox below (without the cell query's words: the services with the fallback slope rule; nothing logs that: a
  module has no logging path, while the HoD proxy logs its own check of the same words, in `hodmods/hodproxy.log`, when
  base-game clones are installed). The probe mailbox
  (+568..+619) gives one point a side and one floor point, too few for what follows. The points are the game's from
  the enemy's box (`sub_82243B90`: feet at b − 1, hw = ceil((r − l) / 2) at most 25, wall points every 16 px up from
  b − 4): a base that asks for a box from its rectangle (688) is read live from +668..+680 (the Panther, the Higuruma
  and the Kyokotsu send their hitbox, Slogra the constant {−27, −25, 12, 32} of `sub_88D118E8`); a base whose box comes
  from a sprite frame (687: the Red Skeleton, the Warg, the Fish Head, Ryukotsu), or a rectangle not believable, uses
  `enemyclone.WALK_BOX` (built in as `HODAI_WALK_L/T/R/B`: hitbox 0 of its first key frame as {l, t + 1, r, b + 1};
  Ryukotsu its widest walking frames); a base without a box of its own the engine's body box (`FLY_BOX`). The
  "+1 top and bottom" of the four sprite-box walkers (the Red Skeleton, the Warg, the Fish Head, Ryukotsu) is the
  zombie's rule carried over: how the DLC library code builds a 687 box from the sprite frame was not checked
  (unverified; round 40). **Known limit:** a 687 base's `WALK_BOX` is its left-facing box, and the game mirrors the
  box by the drawn flip; that changes only r25 (the feet's floor push) on slope transitions while it faces right
  (review round 39).
  - `wall_ahead`: 2 px past every wall point on the facing side, at its height plus the game's r25 (the first feet
    point's floor push, −1 while it stands), skipping the points the game's wall loop skips on slopes (their cells
    looked up 1 px past the point, where the game's loop looks, since round 40; the wall itself 2 px past). Without the
    cell query the fallback rule never skips the highest wall point (round 40: a one-point box, the Panther's walk box
    or the Nomi's, never saw a wall; the cost, without the cell query only, is that such a box takes a 45° slope up
    ahead for a wall). **Known limit:** rising into a ceiling with its feet free, the game asks the wall points at the
    head's ceiling push instead of r25 (and, with both pushes, picks by the sign of vy: 0x82244194..0x82244234); the
    engines use the feet's push only (mirroring it needs the ceiling query on both engines: not done). The fixed probe
    at (±10, −14) left walkers wider than 9 px blind to walls: the Panther (hw 11), the Higuruma (11), the Kyokotsu
    (12), Slogra (20) and the Warg (25, its box clamped) stopped 1-16 px short and pushed the wall (the Warg preset's
    patrol for ever); its single height also missed 8 px half blocks (0x33 / 0x3B) and, on flyers given a box, low
    blocks.
  - `ledge_ahead`: from the floor line (the lowest feet point + 1): 12 px ahead, 6 px under it and at it free; then a
    floor less than 16 px down is no ledge (an 8 px step down onto a bottom-half platform or half block with open space
    under it: the game walks down it); then the deeper probe and the slope rules of base-game clones (round 37). The
    probe at +6 sat 26 px above Slogra's feet (ledge every frame on flat floor) and was free at the top of every 45°
    and 27° (two-cell) down-slope.
  - With no stage loaded (the stage pointer null: the services answer "free" everywhere) the engine asks nothing: no
    wall, no ledge (it read a ledge there before round 40). Before its queries the engine checks room on the guest
    stack (the 8 KB below r1 committed, as the HoD proxy's `gok(sp − 0x2000)`); without it that think reads the probe
    mailbox and writes its probes for the next frame (**known limit**, review round 39: the mailbox holds probe
    answers only once they were written for it, so the first think whose check fails goes one frame without probe
    answers: no wall or ledge seen that frame). A query puts back only r1 (the next call's stack); the rest of
    the context is put back by the think's restore at its end (a ~2.6 KB copy twice a query before round 40).
- **The shot's start**: the front edge of the enemy's box at its middle height (the widest wall point's x ahead,
  halfway between the highest and the lowest wall point), not (16, −26) whatever its size (a 27 px walker's head:
  above Slogra, beside a flyer).
- **Home** stays where it stands at its first think (both engines and the preview).
- The engine number (`enemymodule.engine_version`, a hash of `hodai_engine.cpp`, `hodai_game.h`, `hodai_vm.h` and the
  tables built in, `WALK_BOX` among them) changed with this round, so modules built by 0.1.0 / 0.1.1 are flagged for a
  rebuild by the Enemy Maker (`modules_old_engine`), as with every engine change; until they are rebuilt they keep the
  old rules. Since review round 39 the sources are hashed with LF line ends (a packaged copy whose sources came out
  with CRLF hashes alike; the dev tree's files are LF, so their hash did not move for that), and an old module is also
  said, never refused, by Install, Play and the Mod Loader (`enemyproxy.plan`'s problems, `OLD_ENGINE_NOTE`: each
  module's JSON records the engine it was built from; none before 0.1.1) and by the chapter and share pack exports
  (`enemylib.old_engine_notes`): "built with different AI rules than these tools: rebuild it in the Enemy Maker"
  (round 40: the engine number is a hash, which tells no order, so a module built by newer tools is said the same
  way; it said "older" before).
- **The preview** (`enemyai.SimHost`) follows the same rules: the step cap, the game's gravity and `jump_speed`, a body
  with a box resting with its side 1 px from a wall and `wall_ahead` 2 px past its half width (the server passes the
  base's: `WALK_BOX` / `FLY_BOX`, base-game classes 8), patrol turning where `wall_ahead` says, home where it starts,
  and a looped animation (the four "only my AI" base-game classes' loop flags, `customenemies.BASE_GAME_LOOPS`) ending
  a cycle every 0.5 s for a frame. What stays different: the floor is flat (no ledges, slopes or platforms, so
  `ledge_ahead` is 0, which is right for that room), animations last 0.5 s each, the shot's start is not drawn, the
  box check uses a nominal body, the leash stops it at the leash's edge.
- **The page's room preview** (2026-11-15; `SimHost(room=…)`, `hodlib/aiscenarios.py`, `enemymaker.py`
  `ai_room_preview` / `ai_sheets`, `enemies_ai.js` `simLoop`). The Enemy Maker draws the AI in a test room as the game
  would show it:
  - **Rooms**: `aiscenarios.build(layout, distance, face)`: same level, the enemy on a platform above or below, a 45° or a
    two-cell slope up or down between them, a pit (its floor 3 cells down), a wall, the enemy on a ledge. The player
    is on the left and the enemy `distance` px to its right. Cells are the game's collision bytes, and outside the
    room is solid. "Preview in game" builds its room from the same definitions.
  - **Collision**: `SimHost` simulates the room with the game's own collision, ported once to Python from the parity
    review (`gamegrid.py` / `gamestep.py`) and `hodai_game.h`:
    - the cell, floor and wall queries;
    - `sub_82243B90`'s points from the enemy's box;
    - `sub_82243EA8`'s grounded step: the wall loop with its slope skips and its one-px-short push, the feet loop,
      walking down slopes;
    - the engines' `wall_ahead` and `ledge_ahead` (cell-query rules);
    - `on_ground` from the feet points.

    So platforms, slopes, pits and walls act as in the game. Head points and freezes are left out (the rooms are open).
  - **The enemy's position** is its sprite pivot, and its body is the base's box: `WALK_BOX` / `FLY_BOX`, else made from
    its sprite (`preview_box`: hitbox 0's sides and top, the bottom 2 rows under the picture's lowest row, as
    `gen_fly_box.py`). It starts standing at y = floor − box bottom, which is where the game's collision settles its feet.
    For the b = 1 walkers this is floor − 1, the same as Test in game's `arena_enemy_y`.
  - **The player** is one of the 11 playable characters (`aiscenarios.CHARACTERS`, lobby numbers 0-10). Each one's
    **body box** comes from its player DLL's box function, the control object's vt+656. `sub_82445D78` /
    `sub_82447D40` copy that box to player+2432..2444, and `sub_82448730` makes the target point the enemies see from
    its centre (section 3.4). The values were read from the recompiled DLLs (`generated/dll<name>`, the standing branch)
    and their images (l, t, r, b from the position):

    | Character | Box | Body height |
    |---|---|---|
    | Soma, Charlotte, Julius, Yoko | (−4, −40, 4, −1) | 40 |
    | Jonathan, Shanoa | (−4, −43, 4, −1) | 43 |
    | Alucard | (−4, −19, 4, 24) | 44 |
    | Richter | (−4, −20, 4, 23) | 44 |
    | Simon, Getsu Fuma | (−4, −30, 4, −1) | 30 |
    | **Maria** | **(−4, −10, 4, 21)** | **32** |

    - Richter's function has another shape: his values are the same table in his image.
    - The crouch box is the other branch and is not used.
    - Alucard's, Richter's and Maria's sprites have their pivot near the middle, so their feet are b + 1 below it.

    The sensors (`distance`, `dx`/`dy(player)`, `facing_player`) aim at that box's centre. That point is 20.5 px above
    the feet for Soma and 16.5 px for Maria, so Maria is 4 px lower to an AI than Soma. Without a character, the flat
    world keeps the old point (the feet).
  - **Animations** (both worlds, when the server passes them; `anim_lengths`, `start_anim`, `keep_loop`,
    `attack_keeps`):
    - `anim_done` follows each animation's real length (the sum of its key durations in the base's opd; 0.5 s when
      unknown).
    - `anim N` keeps the loop setting playing now, unless `BASE_GAME_LOOPS` lists N (as both engines: the exe's `play`
      with the sprite's +0x48, the DLC library's SetAnim with the part's +43).
    - `attack N` is a one-shot on exe objects and keeps the part's mode on DLC clones (the DLC engine plays it as
      `anim`).
    - The start animation is 0, looped. This is an assumption: the base's own code chooses it in the game.

    The old preview reported `anim_done` on every frame until something played, and after every one-shot ended. With
    a looped start animation and kept loop settings, `if anim_done` now fires once a cycle, as in the game. A one-shot
    still reads "done" from its end on, which is also what the game does.
  - **Trace rows** keep their 5 fields; with `detail` a sixth gives {anim, at, loop, face, ground, touch}, and rows come
    every 2 frames.
  - **Drawing**:
    - The enemy uses its own sprite animations (one sheet per base and colours, cached on the server and the page).
      Frames follow their real durations, are mirrored by its facing (enemy sprites face left as drawn, players face
      right) and are drawn with the pivot on its position.
    - The character stands with its idle animation, read from the user's game files (a character pack's folder for the
      DLC ones).
    - Room tiles are drawn with slopes at the game's surface rows.
    - The camera is the close view, 640 × 360. That is an assumption (the game's 1280 × 720 picture at 2×), not
      measured in a close-view capture.
    - Shots are glowing markers along their speed and angle. `say` is a speech bubble.
    - "hit" is shown when an attack frame's hitboxes overlap the character's body.
    - A missing sprite (a base-game class without generic sprites, a character pack not installed) is drawn as an
      outline of the body box, and the note under the preview says so.
  - The picker controls (#ai-char, #ai-layout, #ai-distance, #ai-facing) are shared with "Preview in game".
  - **Not modelled**: the player moving or hurting the enemy; shots hitting; the base's own think beside the AI.
- Tests without the game: the review's ports drive `hodai_game.h` frame by frame (a box walked by the game's step
  over every slope steepness, pits, steps, half blocks, platforms, walls; the jump against the review's
  `sim_jump.py`), a mock exe around this engine (the code checks, the box sources, the mailbox fallback, the jump, the
  step cap, the shot's start, patrol between walls for 9 base kinds) and the HoD proxy's harness.

### Presets ("Start from" in the Enemy Maker)

- **Where:** `enemyai.PRESETS`, id → (what it does, the AI as a rule list or state machine, info). Info: `group`
  ("basic", "enemy" or "boss"), `name` (the menu's name, e.g. "Medusa Head (best on R. Medusa)"), `imitates`,
  `base` (the DLC base it fits best) and `needs` (the DLC whose projectile it shoots). The `ai_presets` op sends them
  all; the page groups the menu as "Basic", "Like official enemies" and "Like official bosses". It names the base a
  preset was made for when the enemy has another base.
- **Imitations only:** they are written in the AI language and run in cloned enemies only. Nothing hooks or copies the
  official code, and the game's own enemies are never touched. Projectiles come only from `SHOTS`, so the players
  need that DLC (each preset says which). Minions are shots too (`fly swarm`, `legion body`). No preset uses `spawn`.
- **18 enemies:** Zombie, Skeleton, Axe Armor, Spear Guard, Bat, Medusa Head, Ghost, Fleaman, Panther, Raven, Eagle, Bone
  Pillar, Bone Dragon, Merman, Warg, Slogra, Gaibon, Ukoback. **6 bosses:** Giant Bat, Count Dracula, Grim Reaper,
  The Creature, Legion, Beelzebub. The bosses get faster below half HP.
- **Numbers from the official code where it was read** (think = vt slot 7 and the state functions it calls; the
  floats they load; px/s ÷ 60 = our px per frame):
  - Zombie: wakes at |dx| < 128, |dy| < 64.
  - Axe Armor: wakes at 256 px, keeps about 96 px away, throws on 2.5 s / 5 s timers, walks at about 40 px/s.
  - Skeleton: works within ±64 px, uses 96 / 128 px ranges and a 5 s timer.
  - Bat: 90-120 px/s, ranges 96 / 160. Medusa Head: about 90 px/s on a sine of 48 px. Ghost: 40-50 px/s, wakes at 128.
  - Panther: wakes at 150, jumps at 120-250 px/s. Black Knight: 30-60 px/s, range 128. Bone Pillar: range 192.
  - Skele-Dragon: range 208. Warg: wakes at 256, runs at 2 px a frame, jumps at 4.
  - The rest come from how they play.
- **They hurt by touch:** with "only my AI" the touch box is on. Presets play no animations (except the basic brute
  and boss), because animation numbers differ per base and the exe's SetAnimation (`8225CEC0`) does not check them.
  Add `attack N` with the base's own attack animation.
- **Medusa Head's wave:** the language has no vertical speed of its own. One frame of `move fly toward player` (down)
  or `move home` (up) sets the vertical speed, and `move forward` keeps it. So it weaves between the player's height
  and its own, at most 96 px above the player, and flatter the farther it gets from its start. It uses two copies of
  the cycle (right and left), so it never turns back.
- **Checks:** every preset passes `check()` with both AI modes. It simulates 10 s as a walker and as a flyer, and the
  C++ interpreter agrees with the Python VM frame by frame (scratchpad `t_presets.py`). Not yet tried in the game.


### "Its own AI" (the official enemy's AI written down, in the Enemy Maker)

- **What:** for an enemy made from a base with a file, the Enemy Maker's AI section shows a panel, "Its own AI: <name>":
  a fidelity badge (close / partial / rough copy), a few plain-English bullets and its states. In "Its base's AI plus
  mine" the panel is outlined and says that your AI runs beside this one each frame, so you can see what you are
  adding to. **Show original AI** opens its AI in HoD Script, read-only, with the list of what the real code does that
  the script can't say. **Copy to my AI** puts that script in the enemy's own AI the way "Start from…" does. Both ask
  before replacing anything but the empty default AI (one empty state, no rules): rules with only start actions, a
  one-state machine with actions, and the parts kept from another level (a script kept while the rules are shown) all
  count, and the question names every part that goes. From "Its base's AI" the copy runs as "Only my AI", and the status
  says the mode changed and that the copy is an approximation of the real AI. In "plus mine" it asks first: beside its
  own AI, once the copy says `move`, the copy's movement replaces the enemy's own (it doesn't walk twice), but every
  attack happens twice, its own and the copy's, and the copy's `move` can also stop its own attacks that come from its
  movement (a dash, a charge, a swoop). Choices: switch to "Only my AI" and copy, copy anyway, or cancel. No switch is
  offered where "Only my AI" isn't there, nor for a base-game enemy before the base-game list has loaded. Then the AI
  check, the preview and the warnings run as usual. Badge tooltips: "close" says the script does what its real code
  does, or, when the left-out list isn't empty, "close; see what it can't do"; "rough" warns that only the outline is
  there. Without a file the panel says the summary isn't written yet; a damaged file is said to be damaged (with why),
  and a request that failed says so; neither answer is kept, so they are asked again.
- **Data:** `tools/hodlib/ai_originals/<kind>_<base>.json`, one file per base. kind is `basegame` for the classes in
  `customenemies.BASE_GAME` and `dlc` for the DLC bases (`customenemies.BASES`, file `dlc_DLL_FCzombi.json`;
  `dlc_FCzombi.json` is read too). Fields: base, kind, title, summary (3-8), states [{name, what}], script, fidelity,
  not_expressible, sources. They are read-only descriptions of the real code: shown, never run. The game runs the base's
  own code.
- **Code:** `hodlib/aioriginals.py` has load(kind, base), all(), validate(d), check_file(path) and for_base(base). Its
  validate checks the fields, the base and kind, the summary's length, the fidelity, and that the script compiles with
  `enemyai.compile_script`. The `ai_original` op {base} in `editor/enemymaker.py` answers with for_base. A file that
  doesn't validate, or whose base isn't the one asked for, is reported, not shown. Tests: scratchpad `t_aioriginals.py` (every file, plus fixtures) and the
  browser suite `tests/ownai.js` (the panel, the read-only view, copy with the "plus mine" question, what counts as an
  AI of your own, the badge tooltips, a base with no file, a damaged file, a failed request, and a base-game copy before
  the list has loaded).
- **Content checks** (2026-11-15): no state may play `anim` (or `attack N`) on frames that follow each other: both
  engines force the animation, so it would restart every frame and stay on its first picture. A state that plays one
  and then waits for something plays it once on entry and loops in a second state (R. The Creature and R. Mummy Man:
  `wait` -> `waiting`). One-off actions (`turn`, `anim`, `attack`, `jump`) in a state that starts over each frame are
  bugs (R. The Count's dash turned every frame: it now turns once, then dashes in `dash_run`). The game's random integer
  (0x825C08C8, also the DLC library's RandInt at +17396) never returns its maximum: randint(100, 150) / 100 is 1.00 to
  1.49 s. Summaries carry no addresses or offsets. Where the preview can't show a base waking (R. Queen Medusa hangs
  60 px up and needs a player within 40 px; R. Fish Man wakes only 128-144 px away; R. Black Knight needs the player
  1-47 px higher), its summary says how to see it.

## 2. The DLC enemy object and its movement (report)

Sources: Dojutsu's generated modules (`external/Harmony-of-Despair/generated/<module>`), the exe (`generated/default`),
and flat images of all 42 `dll\enemy\*.dll` (unpacked with `tools/bin/hodxex.exe` into `scratchpad/img/*.bin`).
Addresses are guest addresses. Zombie = `dll_fczombi`, image base 0x88400000. "Seen" = read in code;
"inferred" = deduced from use, not proven.

Scratchpad tools written for this: `re_map_library.py` (library mapper, part 4), `f.py` (print a function / dump
words), `vtdump.py` (vtable with one-line bodies, output `vt_zombie.txt`), `vtables.py` (factory, size, vtables and
overrides of all 42 modules, output `vtables.txt`), `exe_dllcalls.py` (which exe functions call which DLL vtable
slot, output `exe_dllcalls.txt`), `fields.py`, `vcalls.py`, `standin.py`.

### 0. The key fact: the DLL object is a mirror; the exe moves it

Seen (details in §1-§3):

- The exe's stand-in (`sub_82250B78`) is a full exe enemy (its base ctor is the exe enemy ctor `sub_8223FBB0`). The
  DLL object (17,6xx bytes) is a separate object. Its pointer is at stand-in + 0x10000 − 3112 (= +62424).
- Every exe enemy hook on the stand-in is a wrapper that
  1. pushes exe-side state into the DLL object (`sub_82254F80`; parts: `sub_82254840`, `sub_82254C10`);
  2. calls one DLL vtable slot;
  3. pulls the DLL object's state back (`sub_822555B8`; parts: `sub_82255EA0`, `sub_82256500`; sounds
     `sub_82257310`; effects in `sub_82252A68`; shots `sub_82259888`/`sub_82259BF0`; boxes `sub_82254750`).
- Position integration is done by the exe, not by the DLL library. `sub_82241F10` (exe enemy vt+116, run every
  frame by the base update) does `pos(+88) += vel(+128) * dt`, with the step length clamped and no collision.
- Collision and slopes are done by the exe too: `sub_82243EA8`, run after think when the exe flag +293 is set. That
  flag is set when the DLL has registered collision probe points (§1.6).
- Gravity is the exe's: in `sub_82243EA8` at 0x82244BBC, `if (exe+285) vy(+132) += g`. Exe +285 is mirrored from
  DLL +553.
- So an AI running inside the DLL:
  - reads the DLL fields the exe pushed in (own position, target position, rooms, airborne, probe results, HP);
  - writes velocity, facing/flip, the animation requests on its sprite parts and other flags;
  - queues sounds, effects and shots in the DLL's vectors;
  - calls exe services only through the function pointers the exe stored in the object (§2.1).
- The shared DLL library does not call the services itself (seen: `fields.py` finds 17524/17528/17564/72..92 read
  only in their setters). It is getters/setters, a parts system, std::vector/CRT, and the base ctor/dtor.

### 1. Object layout (DLL side; offsets decimal, hex in brackets)

The base class ends at +17600 (0x44C0). Each enemy's own fields start at +17600: zombie 17600-17627 (size 17628),
bat 17644 bytes, axe armour 17644, Dracula 17912 (`vtables.txt` lists every size, from each factory's `li r3,SIZE`).
The base ctor is `sub_88412B28` in the zombie.

#### 1.1 Header

| Off | Type | Meaning | Evidence | Sure |
|---|---|---|---|---|
| +0 | ptr | vtable (zombie 0x88401D98; base 0x884027A0, 309 slots) | factory `sub_884113E8` `stw r10,0(r31)`; base ctor `stw r10,0(r3)` with 0x884027A0 | seen |
| +52 | s32 | sound/voice request, one-shot: −1 = none. s22 (vt+88) returns it and resets it to −1 | `sub_88411368`; stand-in update `sub_82252A68` plays it via `sub_82453960` | seen; "sound" inferred |
| +56 | char* | the DLL's own name (`"DLL_FCzombi"` at 0x88401D6C), returned by s11 (vt+44). ENEMY_DLLS.md §3 calls this a second vtable; it is a string | factory `stw r9,56(r31)`; bytes at 0x88401D6C | seen |
| +61 | u8 | boss flag (s12, vt+48). The stand-in stores it at its +236 | stand-in ctor | seen |
| +62, +63 | u8 | boss events (s13, s14), read only when boss | `sub_82252A68` | seen (meaning inferred) |
| +64 | u8 | **dead**. Exe→DLL from exe +466. Setting it to 1 makes the exe kill the enemy on the next pull: kill count `sub_82247990`, HP=0, exe +466=1 | pull `sub_822555B8` (s33 vt+132) | seen |
| +65 | u8 | → exe +467 every pull (s35) | | seen; meaning unknown |
| +66 | u8 | after think → exe +545 (s36) | `sub_82252E88` tail | seen; meaning unknown |
| +67 | u8 | **airborne**: exe writes `sub_82240348(this,1,0)` = no floor 1 px below the feet (via `823C2D80`) | push mask 16 (s160 vt+640) | seen |
| +68 | u8 | second ground test (`sub_822403E0`, uses the exe floor probe points) | push mask 16 (s161) | seen; meaning inferred |

#### 1.2 Kinematics (floats)

| Off | Meaning | Evidence | Sure |
|---|---|---|---|
| +152 | float, s121/s126/s127. The exe reads it into its sprites (s127 in `822510C8`, `82255EA0`) | | meaning unknown |
| +156, +160 | **target (player) position x, y**. From exe +96/+100, which `sub_822438F0` fills each frame from the target handle at exe +44 | push mask 2 (s125); the zombie wakes when abs(dx)<128 and abs(dy)<64 (`sub_88411B68`) | seen |
| +164, +168 | **own position x, y** (feet; world pixels). ↔ exe +88/+92 | push mask 2 (s122); pull mask 16384 (s128 → `std 88(r31)`) | seen |
| +172, +176 | **velocity x, y** (px per second; integrated by the exe). ↔ exe +128/+132 | push s123; pull s129 → `std 128(r31)`; zombie walk `stfs 172` = dir × speed | seen |
| +180, +184 | s124/s130 setter/getter pair. The exe never calls them | | unknown |
| +188, +192 | from exe +120/+124. +188 is the facing (exe +0x78 > 0 = facing right; WATER_ARMC02_LEDGES.md §2.6). The zombie's s3/s81 call its own SetFacing with it (`lfs f1,188(r3); bl 88411F78`) | push mask 4 (s132) | seen. Exe→DLL only: never pulled back |
| +196, +200 | from exe +436/+440 | push mask 4 (s133) | unknown |

#### 1.3 Rooms, home, patrol

| Off | Meaning | Evidence | Sure |
|---|---|---|---|
| +543 | home room (u8). The stand-in ctor sets it to `RoomAt(exe pos)` through s41 (vt+164). The zombie resets it to the current room after landing | stand-in ctor; zombie state 3 `vt+164(lbz 545)` | seen |
| +544 | the target's room (`RoomAt(target pos)`) | push mask 2, s42 | seen |
| +545 | own current room | push mask 2, s43 | seen |
| +17504 | u8: a patrol box is set | s82 (vt+328, `sub_88410390`), called by the activation wrapper `sub_822524A8` with exe +62344..62356 when exe +62340 is set (from the placement) | seen; source "placement" inferred |
| +17508/+17512, +17516/+17520 | patrol box min (x, y), max (x, y). The zombie turns at x < +17508 or x > +17516 | `sub_88411DB0` | seen |
| (none) | The spawn point itself (exe +0x50/+0x54) is not pushed to the DLL. An AI must save +164/+168 at Init (s2) itself | | seen (absence) |

#### 1.4 Stats (mirrored with exe +152..+188, which come from the EnemyParam record in `sub_82240538`)

| DLL off | ↔ exe | Record source (exe `sub_82240538`) | Meaning |
|---|---|---|---|
| +480 | +520 | | unknown |
| **+488** | +152 | rec+4 × difficulty/player-count scale | **current HP (float)** |
| +492 | +156 | same | max HP |
| +496 / +500 | +168 / +172 | rec+0x0C × scale | attack (current / base) |
| +504 / +508 | +176 / +180 | rec+0x10 | defence (current / base) |
| +512 | +184 | rec+0x14 | second defence |
| +516 | +188 | rec+0x2C × k | (soul chance) |

- Pushed in mask 8: setters s137-s145, vt+548..+580. Pulled back by getters s149-s157 (vt+596..+628).
- So writing +488 changes HP (seen in the pull).
- The EnemyParam pointer is exe stand-in +192 (0xC0), resistances exe +196..+216, weakness bits +220. The DLL
  object has no record pointer. Resistances reach the DLL only through s146 (vt+584, packed 11×u16, called once in
  `822510C8`).
- Damage is computed by the exe (exe +576 pending damage → +152 in `82241300`; poison-type ticks in `822417E0`).
  The DLL is notified through s31 (damaged) and s32 (died) (§3).
- **Invincibility:** not found on the DLL side. No DLL field is pushed to an exe "invulnerable" flag. Candidates:
  exe +524/+528/+532 timers in `822417E0`, not mirrored. Unknown.

#### 1.5 Gravity / physics mode

| Off | Meaning | Evidence | Sure |
|---|---|---|---|
| +553 | **gravity on** (u8). ↔ exe +285. `82243EA8` adds gravity to vy only when exe+285 is set. The base ctor sets 0. The zombie sets 1 in Init and 0 when it dies; the bat never sets it, so it flies | push s163 (vt+652); pull s165 (vt+660); zombie `li r4,1; vt+652` in `88411570` | seen |
| +546 | u16 ↔ exe +282 (s162 set / s164 get). The zombie copies it into part0 +92 | | unknown (palette or colour?) |
| +556 | float ← exe +460 (s37) | | unknown |
| +561, +562/+564 | s167/s168, s169/s170/s171 (a flag, plus a flag and a float) | exe `82254F80` mask 64 → `82257160` | unknown |

#### 1.6 Collision probes (wall and ledge tests done by the exe for the AI)

Seen in the think wrapper `sub_82252E88` before think. Each probe is enabled by a flag and placed at
`exe pos + offset`. The exe writes the query result back:

| Enable | Offset (x, y floats) | Exe query | Result (int, 0 = free) |
|---|---|---|---|
| +616 | +568/+572 | `823C2D80` floor-below | +600 |
| +617 | +576/+580 | `823C29C8` ceiling | +604 |
| +618 | +584/+588 | `823C2468` wall (left) | +608 |
| +619 | +592/+596 | `823C2720` wall (right) | +612 |
| +629 | +620/+624 | `823C31D8` CellCodeAt | +628 (u8) |

- "exe pos" is not the object's position: each probe point is the offset plus `sub_822400E0(stand-in, 0, 0)`, the
  world position of the stand-in's sprite part 0, or (0, 0) when it has none (Legion). See §1 "Box requests".

- Query names come from WATER_ARMC02_LEDGES.md §2.1.
- The AI engine uses the CellCodeAt probe for its box check before a flyer's box (§1 "Box requests"). Dracula's and
  the Fish Man's own code use it too (+629 stores and +628 reads in `sub_8BF12380` / `sub_8BF12B08` and
  `sub_88911588`..`sub_88912630`; no other module outside the library code), so the engine leaves it to them where
  their think runs (mode 1).
- Getters and setters: s51-s54 (flags), s56/58/60/62 (offsets), s47-s50 (results; the exe calls these setters),
  s44/45/46.
- Zombie use:
  - Init sets left probe (−8, −14) and right probe (8, −14).
  - SetFacing (`88411F78`) sets the floor probe to (dir × 4, 6) and enables +616.
  - Walking left it tests +608, walking right +612; nonzero → turn (`88411DB0`).
- **Physics/collision box mailboxes:** a request = data + a "pending" byte. The exe consumes them in the pull
  `822555B8` mask 0x20000 and sets exe +293, which makes `82243EA8` (collide + gravity) run each frame.

  | Pending | Data | Exe call |
  |---|---|---|
  | +684 | +640 (vec2) | head (ceiling) point → exe +304.. (2 max), queried with `823C29C8` at y − 1 |
  | +685 | +648 (vec2) | `82243A78` wall point → +320.. (10 max) |
  | +686 | +656 (vec2) | `82243AC0` feet (floor) point → +400.. (3 max), queried with `823C2D80` at y + 1 |
  | +687 | +664 (u16) | `82243B08` (box from sprite) |
  | +688 | +668 (int rect l,t,r,b) | `82243B90`: box from rect |
  | +689 | none | clear all probes; physics off (exe +293=0) |

  Getters s65-s77 return the data pointer and clear the pending byte (the data stays). The zombie's s3 (`88411678`)
  builds the rect at +668..+680 from its current frame's opd hitbox 0 ({l, t + 1, r, b + 1}) and sets +688=1. Seen.
  (An earlier version of this table had +684 and +686 swapped: `82243EA8` queries the +400 list against floors and
  the +304 list against ceilings. §1 "Box requests" has the rectangle's rules.)

#### 1.7 Sprite parts (animation, flip, visibility)

- `+692`: `std::vector<Part>` (begin +696, end +700, cap +704), Part = 132 bytes. This is the drawn body.
- `+708`: a second vector (begin +712, end +716), same record; the exe mirrors it into its +244/+248 list.
- Count: s259 (vt+1036) / s288 (vt+1152).
- Add a part: s226 (vt+904, `88413C88`) / s227 (vt+908) `(this, id, byte→+43, int→+88)`. The zombie's Init does
  `AddPart(0,1,0)` and `AddPart(3,0,1)`.

| Part off | Meaning | Setter / getter (vt offset, array 1) | Sure |
|---|---|---|---|
| +0 | animation index | **s199 vt+796 `SetAnim(i, anim, mode(+43), f1(+84))`**: also clears +40 and sets +28=1. s180 vt+720 = raw store | seen |
| +28 | "animation changed": the exe restarts the sprite animation and clears it (`822527B0` → `8225CEC0` SetAnimation) | s183 vt+732 / s231 vt+924 | seen |
| +43 | loop/mode byte passed to SetAnimation (r5) | s184 / s232 | seen; meaning inferred |
| +84 | float passed to SetAnimation (f1) | s198 / s258 | seen; meaning unknown |
| +40 | exe writes `!(sprite byte 73/74)` each frame. Cleared by SetAnim | s188 / s236 vt+944 | inferred: **animation finished** |
| +4, +8, +12 | exe writes the sprite's anim data, current frame (u16) and frame time each frame (`82254840` → s172 vt+688) | s229 / s230 / s237 | inferred |
| +41 | visible (the zombie toggles it to flicker) | s187 vt+748 / s235 | seen (use) |
| +48 | flip flags: 0 = art facing (left), 2 = mirrored. The zombie writes 2 when facing right | s186 vt+744 / s234 | seen |
| +56, +60 | scale x, y (the zombie grows y 0→1 when rising) | s192 (both), s193, s194 / s241, s242 | seen (use) |
| +16 | float (0 → 1 at the end of rising) | s254 | unknown (alpha?) |
| +20 | float = f(id +17406): draw depth | s196 / s244 | inferred |
| +92 | u16 ← +546 | s255 | unknown |
| +94/+96/+100/+101 | animation event out (u16, float, flag); s257 vt+1028 reads and clears | | inferred |
| +102, +104, +108 | flag; u16 (−1 = none); rect | s174-s179 | unknown (hitbox link?) |

#### 1.8 Queues (the DLL fills them; the exe empties them after each hook)

| Getter | Vector at | Record | Exe consumer |
|---|---|---|---|
| s95 vt+380 | +236 | 12 B {u32 sound, float x, float y} | `82257310` → `PlaySoundAt` 0x82250AD8 |
| s96 vt+384 | +220 | 12 B, same | PlaySoundAt, handle kept (looping) |
| s97 vt+388 | +268 | u32 index | stops a kept sound (`82591AB8`) |
| s94 vt+376 | +252 | 12 B | `82239218` |
| s21 vt+84 | +456 | 60 B effect | `82252A68` → `82487EF8` / `8248DB90` |
| s119 vt+476 | +364 | 68 B spawn request | `82259888` → object made by name (s92) |
| s120 vt+480 | +380 | 88 B | `82259BF0` |
| s23/s24 vt+92/+96 | +724/+740 | 36 B / 16 × 1040 B blocks | think wrapper |

- s98-s107 (vt+392..+428) clear or append to these lists.
- The zombie module has no push_back for the 60-byte effect vector. The axe has it (`88093C60`, grow `880945E8`).
- The allocator the vectors use is the exe's allocate/free pair, stored by the factory at 0x884313E4 / 0x884313E8
  (zombie; `lis r10,-30653; stw r3,5092(r10)`).

#### 1.9 Other base fields

| Off | Meaning | Evidence |
|---|---|---|
| +72..+92 | exe service pointers (§2.1) | setters s108-s113 |
| +17392..+17404 | random services; +17404 = random channel/id ← exe stand-in +4 | s27-s30 |
| +17388 | float → exe +62292 (s26) | unknown |
| +17416..+17422, +17408/+17412 | bytes/ints set by the exe at init (s84-s91; s89 ← exe +552) | unknown |
| +17424/+17428 | vec2 ← exe +62332/+62336 (s17; mask 32) | unknown (knockback vector used in `822417E0`?) |
| +17432/+17436/+17452 | s78/s79/s80 (flag + two containers) | the exe uses them when building sprites |
| +17524, +17528, +17564 | exe service pointers (§2.1) | s291, s292, s301 |
| +17532..+17544 | linked-object handle and pointer (s293-s298), resolved in the think wrapper | inferred |
| +17560 | float (s300) ← exe | unknown |
| +17568..+17588 | sync masks per hook, all −1 (sync everything) from the ctor. s302 vt+1208 `ShouldSync(hook, bit)`. Hook number → mask: 0 = s6 → +17572, 1 = think → +17576, 2 = damaged → +17580, 3 = died → +17584, 4 = activate → +17568, 5 = s81 → +17588, 9 = always. The zombie narrows +17568 to 0x24012 | `sub_88414310` |
| +17592/+17593 | s303-s306 | unknown |
| +17596 | target handle ← exe +44 (s299; −1 = none) | push mask 32 |

#### 1.10 Zombie's own fields (+17600..)

| Off | Meaning |
|---|---|
| +17600 | state: 0 = buried, 1 = rising, 2 = walking, 3 = falling, 4 = dying |
| +17604 | timer / progress (float) |
| +17608 | direction (−1.0 / +1.0) |
| +17612 | "state entered" |
| +17613, +17614, +17615 | die requested (+17615 set by s32), activation done, … |
| +17616 | flicker bit |
| +17620 | turn timer |
| +17624 | turn timer |

Seen in `88411A00` and its callees.

### 2. Functions an AI calls

#### 2.1 Exe services (function pointers in the object; call with r3.. as shown)

The stand-in ctor `82250B78` stores them through setters. The setters keep the first non-null value.

| Field | Setter | Exe fn | What it does (seen) |
|---|---|---|---|
| +72 | s108 vt+432 | 0x823C2148 | `RoomAt(int x, int y)` → room id |
| +76 | s109 vt+436 | 0x823C2178 | `CellCodeAt(int x, int y)` → collision byte (out of level = 3 solid) |
| +80 | s110 vt+440 | 0x8225B080 | wall test (`823C2468`), args (x, y, r5) |
| +84 | s111 vt+444 | 0x8225B0C8 | wall test (`823C2720`) |
| +88 | s112 vt+448 | 0x8225B110 | ceiling depth (`823C29C8`) (x, y) |
| +92 | s113 vt+452 | 0x8225B150 | floor-below (`823C2D80`) (x, y) |
| +17392 | s27 vt+108 | 0x825C0818 | `Rand(channel)` → u32 |
| +17396 | s28 vt+112 | 0x825C08C8 | `RandInt(min, max, channel)` → [min, max). Zombie: `(0, 1000, +17404)` |
| +17400 | s29 vt+116 | 0x825C0958 | `RandFloat(f1=min, f2=max, r5=channel)` |
| +17524 | s291 vt+1164 | 0x8225ABA0 | object query around a point: (r3, vec2* pos, r5 filter, u32* outHandle) → bool. Inferred "find object near" |
| +17528 | s292 vt+1168 | 0x8225AE50 | `GetObjectPos(vec2* out, handle)` → 1 and position if the object is live and not dead (466) |
| +17564 | s301 vt+1204 | 0x8225AEC8 | (vec2* a, vec2* b) → `8224E890` → `823C37D0`. Inferred line-of-sight test |

Nearest player: the exe already chose the target. Use +156/+160 (its position) and +544 (its room). +17596 is its
handle, for `GetObjectPos`. No DLL-side "find nearest player" exists.

#### 2.2 Shared-library functions (zombie address → find elsewhere with `re_map_library.py`)

Almost all are the vtable getters/setters above. Call them as `this->vt[slot]`, or read the field directly
(identical result). Since 2026-11-15 the AI engine calls them on its clones for every write they cover, and writes a
field itself only where none exists (ENEMY_DLLS.md 6.6 has the list, the checks and the fallbacks).

- **Move:** s123 vt+492 `884104D0(this, float* vx, float* vy)` stores +172/+176 (the enemies' own code stores the
  fields itself). The exe integrates (`82241F10`) and collides (`82243EA8`) when the physics mailboxes were used.
  Without collision: leave +684..+688 alone and gravity off (+553=0); the exe still integrates. Position: s122 vt+488.
- **Gravity on/off:** s163 vt+652 `88410720` (stb +553).
- **All collision off:** s75 vt+300 `88410338` (stb r4,+689), as the Fish Man's and Dracula's code call it.
- **Land / airborne:** read +67 (exe-computed). Probe results: +600..+612.
- **Turn at walls/ledges:** set the probes (+568..+619), read +600..+612 next frame, flip direction (enemy code; the
  zombie's `88411F78` is not shared). 16 bases have such a turn function of their own (`enemyclone.TURN`, ENEMY_DLLS.md
  6.6); the others turn inline in their states.
- **Jump:** none in the library or as a function of any base (each base's jump is inline in its states).
- **Shot / effect request push:** PushEffect (the axe's `88093C60(this, &record)`), linked into 22 bases only
  (`enemyclone.PUSH_EFFECT`).
- **Set animation:** s199 vt+796 `88410A88(this, part, anim, mode, f1)`. Second part list: s223 vt+892 `88410CC8`.
- **Animation finished:** part +40 (s236 vt+944 `88410DD0`). Inferred.
- **Facing/flip:** s186 vt+744 `88410950(this, part, flags)` (+48: 0 or 2).
- **Visibility:** s187 vt+748. **Scale:** s192 vt+768.
- **Add a sprite part:** s226 vt+904 `88413C88`.
- **Collision box from a rect:** fill +668..+680, then +688=1 (s73 returns &+668 and clears +688; the enemy sets the
  byte itself).
- **Damage / die:** write +64=1 (dead), or lower +488. Hooks s31/s32 tell you when the exe damaged or killed it.
- **Sound:** push {id, x, y} into the vector from s95 (vt+380). The zombie also uses `vt+544(0x40000008)` → +476 →
  exe stand-in +62460 (meaning unknown; values 0x4000xxxx look like enemy-local ids; the axe uses 0x40000042 in an
  effect record).
- **Effects / shots:** push records into s21 / s119 / s120 vectors (record layouts not decoded).
- **Patrol box:** +17504..+17520 (from the placement).

### 3. Vtable (309 slots, same layout in all 42 modules)

#### 3.1 Hooks (slot = vt offset / 4)

| Slot (+off) | Called by (exe stand-in wrapper) | Role | Zombie | Bat | Axe armour | Ghost |
|---|---|---|---|---|---|---|
| s0 (+0) | s307, exe dtor | deleting dtor (this, flags) | 88411500 | 88311518 | 88091510 | 88191510 |
| s1 (+4) | end of stand-in ctor `82250B78` | after construction (axe: queues an effect) | base | base | 88091580 | base |
| s2 (+8) | stand-in vt+8 `822510C8` (mask 9) | **Init**: add parts, set flags/probes, gravity | 88411570 | 883115A0 | 88091638 | 88191580 |
| s3 (+12) | stand-in vt+104 `822524A8` (exe calls vt+104 once when activated, after s82) | **OnActivate/placed**: collision box, random choice | 88411678 | 883116A0 | 88091758 | 88191650 |
| s4 (+16) | stand-in vt+76 `82252780` (bool arg) | ? (bat stores +17640 = 1) | base | 88311588 | base | base |
| s5 (+20) | stand-in vt+16 `822527B0` (after exe `82240CB0` activation) | **OnSpawn** (zombie: y += 8, mark done) | 884119B0 | base | 880919C0 | base |
| s6 (+24) | stand-in vt+108 `82252DE8` (f1 = dt), from exe base update `82241300` when +279 | per-frame update #2 (rarely overridden) | base | base | base | base |
| **s7 (+28)** | **stand-in vt+112 `82252E88` (f1 = dt), from exe `822417E0` (exe vt+28) when +279 and exe +544 == 0** | **THINK (per frame)**: overridden by 41 of 42 (not DraPet) | **88411A00** | **883117E8** | **88091A10** | **88191798** |
| s8 (+32), s9 (+36) | stand-in vt+36 `82253D50`, per collision part | part/contact callbacks | 884118C0 (data-table only) | base | base | base |
| s10 (+40) | stand-in vt+12 `822522E0` | release (zombie: calls s307) | 884118B0 | 883117D0 | 880919B0 | 88191788 |
| s31 (+124) | stand-in vt+176 `822544C0` (r4 = attacker id or −1) | **OnDamaged** (most set a byte) | base | 88312268 | 880920C8 | 88191DC8 |
| s32 (+128) | stand-in vt+180 `82254578` (after exe kill count `82247990`) | **OnDied** | 88411FE8 | 88312278 | 880920D8 | 88191DD8 |
| s38 (+152) | ? | (franc, mummy, Fuma enemies) | | | | |
| s81 (+324) | stand-in vt+120 `82254650` | reset/revive (zombie: back to buried) | 88411FF8 | base | base | 88191DE8 |
| s83 (+332) | stand-in vt+128 `82254720` | (big/boss enemies) | | | | |
| s92 (+368) | `82259888`, `822510C8` | resource-name table by index (opd/csr paths) | 884114B0 | 883114C8 | 880914C0 | 881914C0 |
| s103 (+412) | `822510C8` | (Warg, Dracula, Beelzebub) | | | | |
| s307 (+1228) | s10 | `if (this) this->vt[0](this, 1)` (delete) | 884114E0 | 883114F8 | 880914F0 | 881914F0 |

- "base" means the base-vtable entry. The base hooks are `88417178` (empty `blr`), `8841B158` (`li r3,0`), and
  s307's base `884156D0` (purecall/abort).
- All 42 modules' overrides and sizes are in `vtables.txt`. Overrides only ever appear in s0-s10, s31, s32, s38,
  s81, s83, s92, s103 and s307. Every other slot is the shared library in every module.

#### 3.2 Data slots (identical in all modules)

The full list with bodies is `vt_zombie.txt`. Groups:

| Slots | What they are |
|---|---|
| s11-s30 | name, boss flags, misc, the queue getters s21-s24, the random service setters |
| s33-s62 | flags, rooms, the probe system |
| s63-s77 | physics mailboxes |
| s78-s91 | misc |
| s94-s107 | sound queues |
| s108-s113 | map-service setters |
| s114-s120 | vectors |
| s121-s171 | kinematics, stats, gravity |
| s172-s225 | part setters (two lists) |
| s226/s227 | AddPart |
| s228-s290 | part getters |
| s291-s306 | services, links, sync masks (s302) |
| s308 | setter of +212/+216 |

#### 3.3 Per-frame order for one DLL enemy

Seen, exe `822417E0` → stand-in vt+112:
1. push mask 1 (`82254F80`);
2. exe sprites → parts (`82254840`/`82254C10`);
3. probes A-D are queried (`82252E88` part 1);
4. s23/s24 data;
5. **s7 think(dt)**;
6. s24 out;
7. pull (`822555B8`), parts → sprites (`82255EA0`/`82256500`), sounds (`82257310`), shots (`82257CB8`);
8. s36 → exe +545;
9. boxes (`82254750`).

Then `822417E0` runs `82243EA8` (collide + gravity) if exe +293 is set. The base update `82241300` runs vt+116
(integrate pos += vel·dt) and vt+108 (→ s6).

Order is not proven: the exe calls vt+28 (`822417E0`) and vt+20 (`82252A68` → `82241300`) in some order from the
object manager, not traced here.

### 4. Recognising the shared library in every module

**Method** (`tools/enemyai/map_library.py`):
1. Parse each `DEFINE_REX_FUNC(sub_X)` into its PPC instruction comments.
2. Normalise:
   - branch targets inside the function → offset from the start;
   - targets outside → `EXT` (callee kept in a call list);
   - `lis/addis` of an image high half → `HI`;
   - the low halves used through such registers → `LO`.
3. Hash.
4. Equal hashes with equal counts in both modules are paired in address order: the linker keeps library order, and
   tiny getters repeat.
5. Second pass, "loose": also mask load displacements through image-derived registers. Constant-pool slots in
   .rdata sit at different offsets in different DLLs: the base ctor's `lfs f0,24(r11)` is `20(r11)` in the bat and
   `32(r11)` in the axe.
6. Propagate through call lists, and drop pairs whose callees disagree.

Run:

```
python re_map_library.py --out map.tsv            # zombie -> every dll_* (TSV, 1 row per zombie function)
python re_map_library.py --ref dll_fcaxe --out map_axe.tsv
```

It takes about 2 s.

**Results** (all 42 `dll_*` modules: the 40 base-able types plus `DLL_FcDraPet` and `DLL_FcGuillotine`):

- The zombie module has 677 functions; **645 are present in all 41 other modules**:
  - 573 real library functions;
  - 36 `__savegprlr/__restgprlr` helpers;
  - 36 static-initialiser stubs at 0x88421958-0x88421DB8. These carry per-module constants and are paired only by
    order: weak.
- 644 of the 645 match strictly; 1 needs the loose form.
- 22 more zombie functions are library code found in only some modules (8-40). In the others the compiler scheduled
  them differently:
  - the base ctor `88412B28` (found in 16; e.g. the bigbat's differs only in instruction order);
  - the part-record ctor `884129B8` (18);
  - `88414948` (40);
  - the base dtor `88413558` (22).

  For the base ctor, use the factory (`vtables.py`): the first `bl` after `li r3,SIZE; mtctr; bctrl`, or inside the
  class ctor when the factory calls one (bigbat, Dracula, Region …).
- 10 are the zombie's own: factory `884113E8`, `88411570`, `88411678`, `884118C0`, `88411A00`, `88411B68`,
  `88411C80`, `88411DB0`, `88411F78`, `88411FF8`.
  - Also its own, but found in 2-3 modules (duplicates): `884119B0` (s5) and `88411FE8` (s32).
  - `8841BCE4` is a one-instruction false entry (data).
- Per-module linking drops unused library code. With the axe as reference, only 3 functions present in ≥ 20
  modules are missing from the zombie: `88093C60` (`vector<60-byte>::push_back` for the effect queue +456),
  `880945E8` (its grow), and `88096610`.
- Practical rule: any slot or getter in §3.2 exists in every module at the same vtable slot. Calling through the
  vtable (`this->vt[n]`) needs no address map at all; direct calls need `map.tsv`.

### 5. Summary

**Solid** (seen in code):
- The architecture: the DLL object is a state mirror. The exe integrates position (`82241F10`), collides
  (`82243EA8`, probes and mailboxes) and applies gravity (DLL +553 ↔ exe +285).
- s7 (+28) is the per-frame think, with f1 = dt.
- Positions +164/+168, velocity +172/+176, target position +156/+160, rooms +543/+544/+545.
- Airborne +67, HP +488 / max +492, dead +64.
- The probe system +568..+628.
- The part animation setter s199 and flip +48.
- The service pointers and what they call.
- The 309-slot vtable, identical across all 42 modules, and each enemy's overrides (`vtables.txt`).
- 645 functions shared by all 42 modules.

**Inferred:**
- Part +40 = animation finished.
- +4/+8/+12 = frame data.
- +20 = draw depth.
- +17524 = "find object near".
- +17564 = line of sight.
- The patrol box comes from the placement.
- s3 vs s5 naming (activate / spawn).

**Unknown:**
- Invincibility (nothing found on the DLL side).
- What +476 / 0x4000xxxx means (sound or motion id).
- The meaning of +480, +180/+184, +196/+200, +546, +556, +17388, +17424.
- Record formats of the effect (60 B), spawn (68 B) and 88 B queues, i.e. how the axe armour throws its axe.
- The exact order of exe vt+20 and vt+28 within a frame.

## 3. What a DLC enemy gets from the exe: shots, players, damage, death (report)

Static reading only: Dojutsu's generated C++ (`external/Harmony-of-Despair/generated/...`, the PPC instructions in
the comments), the exe image `work/re/default_image.bin`, and flat images of the Origins DLLs made with
`tools/bin/hodxex.exe` into `scratchpad/img/`. Nothing was run in the game.

Certainty marks: **[seen]** = read in the code at the address given. **[inferred]** = follows from what was seen
but was not traced to the end. **[guess]** = a name for something whose effect was not followed.

### 0. Basics used below

- **Zombie module** (`dll_fczombi`, image 0x88400000):
  - factory (export 1) `sub_884113E8`;
  - shared base constructor `sub_88412B28`;
  - zombie vtable `0x88401D98` (309 slots, +0..+1232);
  - allocate/free pointers kept in `0x884313E4` / `0x884313E8`;
  - object size 17628. The base object takes +0..+17599 (the bat's factory clears its own fields from +17600), and
    the enemy's own fields start at +17600.
- **Same layout in every DLC enemy [seen for zombie and axe armour, inferred for the rest]:**
  - The base class is shared, so the vtable slot numbers and field offsets below are the same in every DLC enemy
    DLL.
  - Checked on `dll_fcaxe` (vtable 0x88081DB0): the same slots read or write the same fields, e.g. vt+108 writes
    +17392, vt+84 returns +456, vt+600 reads +488, vt+320 returns +17452.
  - To find something in another module, go by vtable slot: read the module's vtable from its factory.
  - Function addresses differ per module. Most library bodies sit at the same offset from the image base (zombie
    0x8841xxxx = bat 0x8831xxxx = axe 0x8809xxxx), but not all.
- **Exe globals** (each is a pointer to an object):

  | Address | What it is |
  | --- | --- |
  | `0x8291D918` | stage / collision world: tile map at +16/+20/+24, collision queries |
  | `0x8291D9F0` | object handle table; `+172` points to 16-byte entries `{u32 handle, obj*}`, indexed by `handle & 0xFFFF` |
  | `0x8291D8F4` | enemy manager (`sub_8224BB40`) |
  | `0x8291D968` | game session; `+20` points to `u32[6]` player handles |
  | `0x8291D9C4` | shot registry; vector of 424-byte entries at +68..+72 |
  | `0x828F5778` | heap; `+44` is the heap used by allocate |

- **Handles.** Every game object has its handle at `obj+4` and its type at `obj+16`: 0x20000 = enemy, 0x30000 = shot
  (`sub_825BD588`, called from the enemy constructor `sub_8223FBB0` with `lis r5,2` and from the shot constructor
  `sub_82481D60` with `lis r5,3`). [seen]
  - To resolve a handle: `e = *(0x8291D9F0)->+172 + (h & 0xFFFF) * 16`. The handle is valid if `e[0] == h`; the
    object is `e[4]`.
  - The service functions also treat the object as live only if bit `0x4` of `obj+8` is set and the byte at
    `obj+466` is 0 ("dying"). [seen in `sub_8225AE50`]
- **Stand-in fields.** The stand-in is the exe object that owns the DLL object (constructor `sub_82250B78`, vtable
  0x821E1960):
  - the DLL object pointer is at `stand-in + 62424` (`addis 1; addi -3112`);
  - its handle is at `stand-in + 4`;
  - its position is at `+88/+92` (floats).

### 1. The services the stand-in passes in

`sub_82250B78` calls these setters right after the factory returns. Every setter stores the value only if the field
is still 0 (or −1 for +17404). [seen: the setter bodies in the zombie at the addresses given]

| Setter (zombie function) | Value passed in | Stored at | What the value does |
| --- | --- | --- | --- |
| vt+108 (`88414268`) | `0x825C0818` | +17392 | `u32 rand(int key)`: the next number of a random stream chosen by `key` |
| vt+112 (`88414280`) | `0x825C08C8` | +17396 | `int randRange(int min, int max, int key)` |
| vt+116 (`88414298`) | `0x825C0958` | +17400 | `float randFloat(float min /*f1*/, float max /*f2*/, int key)` |
| vt+120 (`884142B0`) | `*(stand-in+4)`, the enemy's own handle | +17404 | key for the random streams; also "exclude me" for the search at +17524 |
| vt+164 (`88410100`) | `areaAt(stand-in pos)` | byte +543 | area id at the spawn point |
| vt+432 (`884103E0`) | `0x823C2148` | +72 | `u8 areaAt(int x, int y)` |
| vt+436 (`884103F8`) | `0x823C2178` | +76 | `u8 tileAttrAt(int x, int y)` |
| vt+440 (`88410410`) | `0x8225B080` | +80 | `int wallPushRight(int x, int y, bool slopes)` |
| vt+444 (`88410428`) | `0x8225B0C8` | +84 | `int wallPushLeft(int x, int y, bool slopes)` |
| vt+448 (`88410440`) | `0x8225B110` | +88 | `int ceilingPushDown(int x, int y)` |
| vt+452 (`88410458`) | `0x8225B150` | +92 | `int floorPushUp(int x, int y)` |
| vt+1164 (`884142C8`) | `0x8225ABA0` | +17524 | `bool findNamedAt(const char* name, float2* pos, u32 excludeHandle, u32* outHandle)` |
| vt+1168 (`884142E0`) | `0x8225AE50` | +17528 | `bool getObjectPos(float2* out, u32 handle)` |
| vt+1204 (`884142F8`) | `0x8225AEC8` | +17564 | `float rayToWall(float2* start, float2* dir)` (not in ENEMY_DLLS.md's list) |
| vt+344 (`88410360`) | `sub_82441B00` ? `sub_82441F48()` : 0 | byte +17416 | online session flag [guess] |
| vt+360 (`88410380`) | `sub_8243F6D0()` | byte +17418 | "online game with more than one member" [inferred] |
| vt+1200 (`884113B8`) | `sub_82440F20()` | float +17560 | network clock in seconds, 0.0 offline [inferred] |
| factory args | allocate `0x82441500`, free `0x8245BE70` | globals `0x884313E4`/`E8` (zombie) | |

The vt+344, +360 and +1200 setters are only called when the game is online (`*(0x8291D95C) != 0`). They are called
again from `sub_82254F80` (phase bit 1).

#### 1.1 What each exe function does [seen unless marked]

- **`0x825C0818` rand(key).**
  - `sub_825C09A8` looks the key up in a map at `*(0x8291DA08)+4`, a std::map of int to RNG object, adding a new
    RNG on first use (`sub_825C0B48`).
  - It then calls the RNG's vt+16 and returns that `u32`.
  - So each enemy has its own random stream, keyed by its handle.
- **`0x825C08C8` randRange(min, max, key).** Draws `r = rand(key)`, then returns `min + (rotl(r,16) & 0x7FFFFFFF) %
  (max − min)`, or `min` when `max <= min`. The range is [min, max).
  - Zombie: `randRange(0, 1000, +17404)` (`sub_88411678`, `li r4,1000; li r3,0`).
- **`0x825C0958` randFloat(f1, f2, key).**
  - `sub_825C0858` returns a value in [0, 1). It redraws while `r >> 7 > 0x1000000`, then multiplies by a constant.
  - The result is `f1 + t·(f2 − f1)`, clamped to f2.
  - Axe armour: `sub_88091B80` calls +17400 with f1, f2 from its constants.
- **`0x823C2148` areaAt(x, y).** Runs `sub_823C3150(*0x8291D918, x, y)`, or returns 0 if there is no stage.
  - The stage map is `u16 cells[]` at stage+20, 16-px cells. Width and height are the u16 at `(stage+16)+4/+6`.
  - It returns the high byte of the cell (`rlwinm r3,r7,24,24,31`). Out of the map, or with no map, the cell
    counts as 3, so the result is 0.
  - This is the "area/room" number: the stand-in also gives the DLL `areaAt(target)` and `areaAt(self)` (§4).
- **`0x823C2178` tileAttrAt(x, y).** `sub_823C31D8` returns the byte at stage+24 for the cell if it is non-zero,
  otherwise the low byte of the u16 cell at stage+20. Out of the map it returns 3.
  - Bits seen in the push-out functions: `0x02` solid, `0xFF` full block, `0xC0` and `0x20/0x10/0x04` slope
    shapes [partly inferred].
  - Beelzebub scans up in 16-px steps until `tileAttrAt == 3` (`sub_8BF12870`).
- **The four push-out functions.** Each checks whether the point is inside something solid and returns how far to
  move to get out, or 0.
  - **`0x8225B080` → `sub_823C2468(x, y, NULL, slopes)`.** A full block returns `16 − (x & 15)`, i.e. push right.
    So it is the probe on the left side.
  - **`0x8225B0C8` → `sub_823C2720(x, y, NULL, slopes)`.** A full block returns `−1 − (x & 15)`, i.e. push left.
  - **`0x8225B110` → `sub_823C29C8(x, y, NULL)`.** Steps down cell by cell and returns a positive total: a ceiling
    probe.
  - **`0x8225B150` → `sub_823C2D80(x, y, NULL, 0)`.** Returns a negative total (`−1 − (y & 15)` per cell): a floor
    probe.
  - All four also test moving platforms first: `sub_823C3F30(stage, x, y, 2|1, 0, 0)`, which returns a platform and
    works from its rectangle.
  - Users: Hannya (+72 only, `sub_890117D8`…), Higuruma (+72, +92), Beelzebub (+76, +88). The zombie never calls
    them.
- **`0x8225ABA0` findNamedAt(name, pos*, excludeHandle, outHandle*).**
  - Builds a 2×2 px box at pos (pos ± 1.0; the constant 1.0 is at 0x82102FDC) and queries the collision world
    (`sub_823C5098`, type mask 0x40000008, up to 3 hits).
  - It skips hits whose handle (+16 or +20 of the hit) equals `excludeHandle`, and objects that are not live
    (above).
  - It then compares `name` with the hit object's `+48` (the stand-in keeps the DLL's name pointer there:
    `vt+44` returns `obj+56`, which in the zombie points to "DLL_FCzombi" at 0x88401D6C).
  - Returns 1 and writes `*outHandle` on a match; returns 0 and writes 0 otherwise.
  - Users: Fleaman (`DLL_FCnomi`, `sub_888925A0`) calls it with `"DLL_FCaltair"` (0x88881DD4), its own pos with
    y − 26, the exclude `+17404` and out `+17640`. It then calls `getObjectPos(+17644, +17640)` every frame (riding
    the eagle). Fleaman also names `"DLL_FCfranc"`; Fuma enemies and Killer Fish use it too.
- **`0x8225AE50` getObjectPos(out*, handle).** Resolves the handle, checks it is live, copies `obj+88/+92` (x, y
  floats) to `out` and returns 1. Otherwise it returns 0.
- **`0x8225AEC8` rayToWall(a*, b*).**
  - Calls `sub_8224E890`, which casts a line through the tile/collision world (`sub_823C37D0(..., 3)`).
  - On a hit it returns the length from the start point to the hit. With no hit it returns 0.0 (0x821030C4).
  - Killer Fish (`sub_88711948`) calls it with a = (x + dir·k, y + c) and b = (dir, 0), and stops when the result
    is ≤ a constant. So b is a direction [the exact meaning of b inferred].
- **`0x82441500` allocate(size)** = `sub_825FC4B0(*(0x828F5778+44), size, 4)`.
- **`0x8245BE70` free(p)** = `sub_825FC588(p)` when p is not null.

#### 1.2 Who calls the stored pointers

Every call is an inline `lwz r11,OFF(r31); cmplwi; lwz r5,17404(r31); mtctr; bctrl` inside the enemy's own
functions. No shared library function calls them, so the zombie's copy of the library has no wrapper to reuse.
[seen: scan of every `dll_*` module; `scratchpad/fielduse.py`, `icalls.py`]

- **+17396 randRange:** 34 modules (zombie: only `sub_88411678`, the spawn handler).
- **+17400 randFloat:** most modules.
- **+17392 rand:** Dracula, Warg, Berrigan, Beelzebub, Ryukotsu.
- **+17524 / +17528:** Fleaman, Dokugan, Kyokotsu, Ryukibi, Killer Fish.
- **+17564:** Killer Fish only.
- **+72..+92:** Hannya, Higuruma, Beelzebub.

Calling convention for an engine: load the pointer from the object, test it for 0, and call it as a guest function.
The random functions take the key `*(u32*)(obj+17404)` and must not be called while it is −1, as every original
call site checks.

### 2. How a DLC enemy fires a projectile

#### 2.1 The enemy pushes a 60-byte request into a vector [seen]

- The vector is `std::vector<ShotReq>` at `obj+456`: begin +460, end +464, capacity +468. `vt+84` returns `obj+456`.
- The axe armour pushes with `sub_88093C60(this, &req)`, a push_back: copy 60 bytes, or grow through
  `sub_880945E8`, which uses the module's allocate pointer.
- **The zombie has no copy of this helper.** The linker left it out because the zombie never shoots.
  - Modules that do have it (same body): axe `88093C60`, Dracula `8BF17460`, Legion `8BF16C48`, Beelzebub
    `8BF164A8`, and 18 more.
  - Find it with: `lwz r11,460(r3)`, `addi r31,r3,456`, `li r9,60`.
  - An engine in a zombie clone has to do the push_back itself, growing the vector with the module's allocate and
    free pointers (`0x884313E4`/`E8`).

ShotReq (60 bytes). Field meanings come from the consumer `sub_8248DB90` (below); the values are from the axe
armour's throw (`sub_88091B80`) and Dracula's calls.

| Off | Type | Meaning | Axe armour | Dracula |
| --- | --- | --- | --- | --- |
| +0 | float2 | spawn position x, y (world px) | own pos (+164/+168) with y − 26/−40 at random | |
| +8 | float2 | velocity x, y (→ shot+68) | (0, 0) | set |
| +16 | u32 | shot class **type** | 0 | 11 |
| +20 | u32 | shot class **id** | 61 | 6 (fire) / 7 (maku) |
| +24 | u32 | direction / flip (→ shot+368, shot DLL) | 1 when facing left (+17612 < 0) | 0 |
| +28 | u32* | where the shot writes its handle back (shot DLL vt+348) | `this+17640` | 0 |
| +32 | u32 | extra argument (shot DLL vt+352) | 0 | 0 or a value |
| +36 | float | attack power (→ shot+272, shot DLL vt+360) | `vt+608` = `obj+496` = the stand-in's attack | |
| +40 | u32 | attack attribute flags (→ shot+176, shot DLL vt+356) | 0x4000002A | 0x40000042 / 0x40021002 |
| +44 | float | second attack value (→ shot+276, vt+364) | `vt+596` = `obj+480` | |
| +48 | u8 | 0 = full shot; 1 = "simple" spawn (below) | 0 | 1 or 0 |
| +52 | float | if > 0: `sub_82486060(shot, f)` (draw depth) [guess] | sprite+20 | |
| +56 | int | if > 0: `sub_82485F88(shot, n)` (layer) [guess] | 5 | −1 |

#### 2.2 The exe drains the vector every frame [seen]

- This happens in the stand-in's vt+20 (`sub_82252A68`, per frame, f1 = dt):
  - Only when `stand-in+544 == 0`.
  - It calls `dll->vt+84()`, walks the 60-byte elements, then sets `end = begin`.
- **`req+48 == 0`:**
  - `sub_82486AB0(type, id)` finds the shot's index in the registry. It returns −1 if absent, and then nothing is
    made.
  - The shot object is a 460-byte allocation on heap+44; its constructor is `sub_8248DB90(shot, ownerHandle =
    stand-in+4, &req)`:
    - `sub_82481D60(shot, 0, owner, 12)` registers the object (type 0x30000) and stores the owner at shot+164.
    - It loads the shot DLL from the registry entry's path (+85, Pascal string): `XexLoadImage` `sub_826565F0`,
      export 1, called with allocate/free.
    - It gives the shot DLL its services: vt+1216/1212/1208 = the rand trio; vt+1104, +1108 (`0x823C2148`), +1112
      (`0x823C2178`).
    - It copies the request fields as in the table.
- **`req+48 != 0`:** `sub_82487EF8(type, id, owner, &pos, dir = req+24, arg = req+32, 0, 0)`.
  - The exe's built-in shots are tried first: a switch on type 0..11 (table 0x821DF2D0).
  - Otherwise it falls back to the registry and `sub_8248E1C8`, a smaller constructor: position, direction and
    argument only, so velocity and attack are not passed.
  - Returns the shot handle.
- **Preloading.** The stand-in constructor drains the same vector once after `vt+4`, calling `sub_8248A690(type,
  id)` for each element, which preloads that shot's resources.
  - So an enemy's init pushes dummy requests to preload. Legion's `sub_8BF11A18` pushes (0,6), (11,100) and
    (11,101). The shot DLL's own constructor does the same with its vt+1200 queue.

#### 2.3 How shot classes are found [seen]

- **`sub_82486CC8` (called from `sub_8247FCF8`):**
  - Clears the registry (`*(0x8291D9C4)` +68..+72, 424-byte entries; each entry's module +420 is unloaded).
  - For every installed package (list at `*(0x8291D9D4)`, 36-byte entries), it takes every file (28-byte entries)
    whose name contains `"dllshot"` (`sub_8224E350`).
  - It calls `sub_82486B28` for each.
- **`sub_82486B28`:**
  - Loads the DLL, calls export 1, then the object's `vt+96(&info)`.
  - Info: +0 type, +4 id, +8 attribute flags, +12/+16 floats, +20 u8, +24 u32, +28 name (Shift-JIS display name,
    e.g. "L.アックスアーマー").
  - The entry stores type/id/flags/floats at +0..+16, the path at +84, the name at +20, the module at +420, and +20
    and +24 of the info at +412 and +416.
  - Then it destroys the object (vt+0).
- **The key is the (type, id) pair**, not a name:

  | Shot DLL | (type, id) |
  | --- | --- |
  | `dllshotFCaxe` | (0, 61) |
  | `dllshotFCdrafire` | (11, 6) |
  | `dllshotFcDraMaku` | (11, 7) |
  | `dllshotregionfire` | (11, 100) |
  | `dllshotregionhuman` | (11, 101) |
  | `dllshotregionlaser` | (0, 6) |
  | `dllshotpsbeelshot` | (11, 5) |
  | `dllshotFCfireball` | (8, 23) |
  | `dllshotFCbone` | (8, 24) |

  Read from each shot DLL's `vt+96` function, e.g. `sub_839919C0` and `sub_85611980`.
- **Consequence.** A clone can fire any DLC shot whose package is installed (and whose DLL is in the runtime's module
  table) just by its (type, id). Only DLC shot DLLs go through this registry; the base game's shots are the built-in
  switch.

### 3. How an enemy makes another enemy

- **DLC enemy code cannot.** `sub_8224CA78(name)` (create enemy by class name) has exactly two callers, neither
  reachable from a DLL object: [seen with `tools/ppc.py callers`]
  - `sub_822498E8`, which places a stage's enemies;
  - `sub_822C69F0`, the spawner gimmick.
- **What they do with the new enemy (`sub_822C69F0`):** [seen]
  - pushes its handle (`obj+4`) into the manager's enemy list (`manager+16`, `sub_824B96F8`);
  - sets `obj+284 = 0` and `obj+552 = *(r23)` (u16 spawn number);
  - calls `obj->vt+76(r9)`;
  - applies the EnemyParam record with `sub_82240538(obj, record)`;
  - keeps the handle in the spawner's lists.
  - The position is set later by the placer/spawner (not traced).
- **What the official DLC do instead:**
  - **Legion's parts** are shots: `dllshotregionhuman` (11,101), `dllshotregionfire` (11,100) and
    `dllshotregionlaser` (0,6), pushed through the request vector (`sub_8BF147F8`, `sub_8BF14968`,
    `sub_8BF146F0`).
  - **Beelzebub's flies** are the shot (11,5), `dllshotpsbeelshot` (`sub_8BF11950` with `req+48 = 1`,
    `sub_8BF142B0` with `req+48 = 0`).
  - **Dracula's pet** is placed in the stage: `library/stage00_10/stage.json` lists `DLL_FcDraPet` next to
    `DLL_FcDracula`. The Dracula DLL holds no "DraPet" string.
  - Links between two placed enemies go through `findNamedAt` + `getObjectPos`, e.g. Fleaman finding
    `DLL_FCaltair` / `DLL_FCfranc`.
- **So "summon an enemy" needs either:**
  - a shot DLL that behaves like an enemy, or
  - a stage-placed or spawner enemy that the engine finds by name (`findNamedAt`) and then steers or wakes. The
    engine cannot send it anything; it can only read its position.
  - A runtime-side `create` would mean calling `sub_8224CA78` plus the steps above. The DLL can technically branch
    to exe addresses (same address space), but nothing official does, and it would also need the manager-list and
    record steps.

### 4. How enemy code finds the players

- **The exe chooses one target per enemy every frame.** [seen, `sub_8224BB40`, the manager]
  - It builds a list of player handles from `session->+20` (`u32[6]`, non-zero entries; `*(0x8291D968)`) into
    `manager+4..+8`.
  - For each live enemy (handle valid, `+23 == 0`, `+466 == 0`, `+4 != 0`) and each player, it gets the player's
    position:
    - offline: `sub_82448730(player, &p)`;
    - online and remote: `sub_82440B70(&p, slot)` with slot from `sub_82440E68(handle)`.
  - It takes the Euclidean distance to the enemy's `+88/+92` (vrsqrte) and keeps the smallest.
  - It then calls `enemy->vt+72(handle)` = `sub_8223FB70`, which stores the handle at `stand-in+44`.
  - **No alive/dead test on the player was seen in this loop.**
- **Player position** = `sub_82448730`: `(player+2260 + (player+2432 + player+2440)/2, player+2264 + (player+2436 +
  player+2444)/2)`, i.e. the centre of the body box (the constant 2.0 is at 0x821F8940).
  - If `player+2340`'s vt+952 is true, an offset from `sub_8244D648` is added.
  - The player's "dead" field was not found.
- **What reaches the DLL:**
  - `sub_822438F0` (in the base update `sub_82241300`) resolves `stand-in+44` and writes the target's position to
    `stand-in+96/+100`, or (0, 0) when there is none.
  - The push `sub_82254F80` then hands it to the DLL:

    | Push bit | DLL setter | Stand-in source | DLL field |
    | --- | --- | --- | --- |
    | 0x2 | vt+500 | +96/+100 target position | +156/+160 |
    | 0x2 | vt+488 | +88/+92 own position | +164/+168 |
    | 0x2 | vt+492 | +128/+132 velocity | +172/+176 |
    | 0x2 | vt+168 | areaAt(target) | byte +544 |
    | 0x2 | vt+172 | areaAt(own position) | byte +545 |
    | 0x2 | vt+136 | +466 dying | byte +64 |
    | 0x2 | vt+652 | +285 | byte +553 |
    | 0x20 | vt+1196 | target handle (or −1) | +17596 |

  - The axe armour uses exactly these: `x(+156) − x(+164)` decides the throw side, and it throws only when `+545 ==
    +544` (target in the same area) and `|dx|`, `|dy|` are under a limit (`sub_88091B80`).
- **Which state is pushed, and when, is the DLL's choice** [seen]:
  - `vt+1208(phase, bit)` returns `mask[phase] & bit`, with masks at `+17572` (phase 0), `+17576` (1), `+17580`
    (2), `+17584` (3), `+17568` (4) and `+17588` (5). Phase 9 always returns true.
  - The zombie's `vt+8` (`sub_88411570`) sets `+17568 = 0x24012` and `+17572 = 0`; the think mask `+17576` stays −1
    from the base constructor (0x88412B28). Its s5 (`0x884119B0`) zeroes `+17568` after landing. (Corrected in round 2
    of the review: an earlier note said all the others were zeroed.)
- **Stand-in calls and phases:**

  | Stand-in call | Phase | DLL call in between |
  | --- | --- | --- |
  | vt+8 `sub_822510C8` (init, creates the sprite parts) | 9 | DLL vt+8 |
  | vt+104 `sub_822524A8` (spawn/activate) | 9 | DLL vt+12 (zombie `sub_88411678`) |
  | vt+112 `sub_82252E88` (per frame, dt) | 1 | DLL vt+28(dt), the AI tick (axe `sub_88091A10` → throw) |
  | vt+16 `sub_822527B0` (per frame, dt) | 4 | DLL vt+20(dt) |
  | vt+20 `sub_82252A68` (per frame) | – | shot queue and the base update `sub_82241300` |

  Each of these runs push(phase) before and pull(phase) after the DLL call.
- **Order within a frame:** not traced. For the zombie, which only sets the phase-4 mask, the AI in vt+28 sees what
  the previous phase-4 push wrote.
- **"Nearest player" is the exe's job.** The DLL gets only that one target. Other players could be read straight
  from guest memory: the session's handle array, the handle table, and the player's +2260/+2264 or `sub_82448730`.
  This was not used by any DLC enemy.

### 5. Hurting the player, and dying

#### 5.1 Damage to the player = attack boxes from sprite parts, registered by the exe [seen]

- **The DLL declares attack descriptors (52 bytes):**
  - the main one at `obj+17452` (`vt+320`);
  - more in `std::vector` at `obj+17436` (`vt+316`; begin +17440, end +17444), when `vt+312` (byte `+17432`) is
    true.
- **The stand-in mirrors the vector** into its own list at `+62372` (52 bytes each, with 7 helper objects;
  `sub_822510C8`).
- **`sub_82256AB0` (stand-in vt+156)** calls `sub_82256B88(stand-in, desc)` for the main descriptor and each
  mirrored one:
  - `desc+28 != 0` → skip (disabled).
  - `desc+4` = sprite part index; `desc+8` = which part list (1 → `stand-in+264`, 0 → `stand-in+248`).
  - The part must be visible (part vt+40 false, vt+36 true). Its current frame's collision rectangle comes from the
    part's vt+60/+56/+228/+132/+136, i.e. the hitbox from the sprite data (opd/col).
  - Attack flags = part vt+208 | vt+200 | (`stand-in+62460`, or `0x40000009` when that is 0).
  - Power = `int(stand-in+168)`; second value = `stand-in+520`; area = `areaAt(box)`.
  - It registers the box with the collision world: `sub_823C4C40(&box, …, owner = stand-in+4, …)`, and writes the
    returned id to `desc+0` (−1 first).
  - The collision system then hits the players (that side was not traced).
- **Zombie's descriptor** (`vt+8`, `sub_88411570`):
  - `+17452 = −1`, `+17456 = 0` (part 0), `+17460 = 1` (list 264), `+17480 = 1` (disabled).
  - When it attacks, `sub_88411C80` clears `+17480` and sets `vt+544(0x40000008)`, i.e. `obj+476` = attack flags,
    pulled into `stand-in+62460`.
- **So for an engine:** "attack on/off" = byte `obj+17480`. "Which hitbox" = `+17456/+17460` plus the sprite
  frame shown. The element and flags are at `obj+476`.
- **Attack power** = `obj+496` (pulled into `stand-in+168` with bit 0x10000, vt+608). It starts from the record's
  attack value scaled by `sub_82240538`.

#### 5.2 The enemy's own HP and death

- **HP lives in the stand-in** (`+152` HP, `+156` max HP, set from the record by `sub_82240538`). [seen]
  - The DLL gets HP and max HP with push bit 0x8 (`vt+552` → `obj+488`, `vt+556` → `obj+492`).
  - The DLL can send them back with pull bit 0x10000 (`vt+600`/`604`, `vt+596..628` → `stand-in+520`, `152`,
    `156`, `168..188`).
- **The exe kills it** (`sub_822404D8`, stand-in vt+92) when HP runs out: `stand-in+466 = 1` (dying), HP = 0,
  `vt+152(0)`. [seen; the HP ≤ 0 check itself not traced]
  - The dying flag reaches the DLL as `obj+64` (push bit 0x2, `vt+136`).
- **The DLL can kill itself:** set byte `obj+64 = 1` (`vt+132` reads it). [seen, `sub_822555B8`, pull bit 0x4000]
  - On the next pull, if the stand-in is not dying yet and `dll->vt+132()` is true, the exe:
    - sets `stand-in+554 = 1` and clears `stand-in+544`;
    - calls `sub_82247990` (kill handling: drops, kill count via `sub_8224B910`, score);
    - sets HP = 0 and `+466 = 1`.
  - Dracula does this itself (`sub_8BF11E40`, `sub_8BF15068`: `stb rX,64(r31)`).
  - The same pull copies `vt+512` → `stand-in+88` (own position), `vt+516` → `+128` (velocity), `vt+140` (`obj+65`)
    → `stand-in+467`, `vt+592` (`obj+476`) → `+62460`, `vt+104` (`+17388`) → `+62292`, and `vt+660` (`+553`) →
    `+285`.
- **Movement and map collision for walking enemies are on the exe side** [inferred]:
  - The DLL writes velocity (`obj+172/+176`; the zombie and axe armour set +172); the exe pulls it, moves the
    stand-in and pushes the position back.
  - The DLL's push-out services (§1) are used only by enemies that test walls themselves.
- **Boss flags** [seen stores; effects partly guessed]:
  - `obj+62` (`vt+52`) → `sub_82599F08(0)`, `sub_82224210(5, 0)`: boss start, probably music.
  - `obj+63` (`vt+56`) → `*(0x8291D9D0)+36 = 1`.
  - `obj+65` → `stand-in+467`. It is also set by base-game bosses on defeat and read by `sub_825950B0`.
  - Dracula sets 65 and 63 together when defeated (`sub_8BF147C8`).
- **Removal** [seen in part]:
  - The manager sets `obj+23 = 1` (delete) for an enemy with `+284 != 0` and `+466 != 0` (and `+21 == 0`).
  - The stage placer and the spawner both set `+284 = 0`, so for them deletion is not this path.
  - When a placed or spawned dead enemy is finally removed was not traced. Neither was whether the DLL must hide its
    sprite.
- **`vt+88`** (`obj+52`, read then reset to −1): an int handed to `sub_82453960(…, 16|17, value)` [guess: a sound
  or rumble cue].

### 6. Short list for the engine (all offsets are in the DLL object)

| What | Offset (zombie fn) | Notes |
| --- | --- | --- |
| own pos x, y | +164 / +168 | pushed by the exe (vt+488) and pulled back (vt+512) |
| velocity x, y | +172 / +176 | pulled (vt+516); the exe moves the body |
| target (nearest player) pos | +156 / +160 | vt+500; 0,0 if none |
| target handle | +17596 | vt+1196, push bit 0x20 |
| area at self / target / spawn | +545 / +544 / +543 | equal = same room |
| own handle (RNG key) | +17404 | |
| rand / randRange / randFloat | +17392 / +17396 / +17400 | key = +17404 |
| map: areaAt, tileAttrAt, push R, L, D, U | +72, +76, +80, +84, +88, +92 | ints in pixels |
| findNamedAt / getObjectPos / rayToWall | +17524 / +17528 / +17564 | |
| shot request vector | +456 (begin +460, end +464, cap +468) | 60-byte ShotReq; drained by the exe each frame |
| attack descriptor | +17452 (on/off byte +17480, part +17456/+17460) | flags +476, power +496 |
| HP / max HP | +488 / +492 | push bit 0x8 |
| dead (DLL → exe) | byte +64 | the exe runs the kill: drops, count |
| push/pull masks per phase | +17568..+17588 | vt+1208 |
| allocate / free | `*(0x884313E4)` / `*(0x884313E8)` in the zombie | per-module globals |

### 7. Still unknown

- The order of stand-in vt+112, vt+16 and vt+20 within a frame (the manager's per-frame calls were not followed).
- The meaning of the second argument of `rayToWall` (direction vs. end point), from one caller only.
- The player's alive/dead field, and whether dead (skeleton) players stay targets: no test was seen.
- When a dead placed or spawned DLC enemy is removed, and what the DLL must do for its death animation.
- The other request queues have consumers in the exe that were not characterised:
  - vt+92 (`obj+724`, 36 bytes) and vt+96 (`+740`), handled in `sub_82252E88`;
  - vt+456..480 (`+284/+300/+316/+332/+348/+364/+380`, 40-100 bytes), handled in `sub_82257CB8`, `sub_82257FA0`,
    `sub_822584D8` and others. They call sprite/effect code (`sub_8223xxxx`): probably effects, sounds, part
    spawns.
  - vt+376..388 (`+252/+236/+220/+268`), handled in `sub_82257310`.
- The meaning of `stand-in+520` (the second attack value, `req+44`), and of ShotReq +52/+56.
- What `vt+88`'s value drives.

## 4. The engine on base-game (exe) objects (2026-11-14, phases 1 and 2)

Custom enemies made from base-game classes (ENEMY_DLLS.md §7.5) have no module: the HoD proxy runs their AI.
`tools/enemyai/hodai_exe.h` is compiled into the proxy with `hodai_vm.h` (unchanged: the same bytecode and caps as in
modules). Static reading only; nothing of it has run in the game yet (owed tests: §4.7).

### 4.1 The exe object (TU2, both recomps; decimal offsets) [seen unless marked]

| What | Offset | Notes |
| --- | --- | --- |
| handle | +4 | per object; the proxy's state is keyed by address + handle + record |
| spawn point | +80/+84 | set by the create path; the activation's snap to the floor moves only +92, so it can lie 19 px over the position (the skeleton). Not "home" since round 38: home is where it stands at its first think |
| position | +88/+92 | floats |
| target (nearest player) | +96/+100 | filled from the target handle +44 by `sub_822438F0`; (0,0) read as "none" [inferred] |
| facing | +120 | float, > 0 right; the engine keeps its magnitude when it turns |
| velocity | +128/+132 | px/s: `sub_82241F10` adds velocity × dt |
| HP / max HP | +152/+156 | floats, from the record (`sub_82240538`) |
| attack power, second attack value | +168, +520 | floats from the record: what a DLC stand-in's DLL attack values are pulled into (§3 5.1, 5.2); a shot request takes them |
| record | +192 (0xC0) | its name at +0x50 finds the clone's settings |
| activated | +278 (0x116) | the base update `sub_82240CB0` (slot +16; the 21 classes that override +16 call it) sets it once the sprites are loaded, then calls the class's vt+104 ("activate": hides, registers the collision box, sets the state) |
| gravity on | +285 | `sub_82243EA8` adds gravity when set |
| collision on | +293 | gates `sub_82243EA8` (gravity included) |
| wall-hit flag | +277 (0x115) | `sub_82243EA8` clears it at its start and sets it (0x822448FC) when a wall point was pushed back sideways, moving or standing still (not moving, the still loop asks the right side's points, then the left's, so touching a wall sets it too), not on a step up a slope and not when a push of 16 px or more was seen; the zombie's think reads it (0x8236ED24). Written only while `sub_82243EA8` runs (+293 on), after the think: it describes the last frame |
| airborne | +294 | `sub_82243EA8` sets it to 1 when none of the feet points finds a floor |
| wall points | +320/+324 + 8·i, count +428 | x, y px from the position. **At most 11**: `sub_82243B90` sets count = n + 1 with n = min(int((h − 4) / 16), 10) (a box 164 px or taller has 11); `sub_82243A78` adds one while there are fewer than 10. `sub_82243EA8`'s moving loop asks the wall query at (x + (wx + 1)·side, y + wy + r25), r25 being the first feet point's floor push (−16..−1, else 0: −1 while it stands). wx is multiplied by the side, not mirrored: the classes' points have wx ≥ 0, so in practice it is a magnitude (the engine takes \|wx\|), but not always (the Final Guard's table at 0x821DA498 has negative x: harmless). The push back is one px short (0x822457D0: a push is brought 1 px toward 0 before it moves the object), so the object stops with x + 1 on the wall's first pixel. **The loop skips a point** whose cell is a slope, whose cell 16 px back is a slope, or whose cell 16 px back is a full block (3) with a slope above it or 16 px further back (0x82244350..0x82244540; the cell type is `sub_823C31D8(stage, x, y)`, the slopes 0x45, 0x47 and the sets of `sub_82245998` / `sub_82245A80`): the full blocks under a slope never stop a walker going up it |
| feet points | +400/+404 + 8·i, count +432 | x, y px from the position, at most 3 (`sub_82243B90` sets 3: the centre and both halves at y1 − 1; `sub_82243AC0` adds one while fewer than 3, e.g. the axe knight's activation `822F28D8`: (0,24), (−8,24), (10,24)). `sub_82243EA8` asks the floor at (x + fx, int(y + fy) + 1) for each (0x822449DC), so the object stands where its lowest feet point + 1 meets the floor: the position is often well above the floor (the skeleton 19 px, the axe knight 25 px). An 11th wall point lies at +400 over the first feet point (`sub_82243B90` writes the feet first, then the walls): the game reads it as its first feet point all the same (the feet loop and r25), and so does the engine. A floor answer counts only when negative (0x82244A34) |
| dying | +466 | |
| sprite lists | +260 (begin +264, end +268) and +244 (begin +248, end +252) | sprite objects (vtable 0x821E1408 family) |
| fall through platforms | +300 | `sub_82243EA8` passes it to the floor query `sub_823C2D80` as r6 (0x8224408C / 0x82244090, 0x82244A30): set, a floor cell without the wall bit (a one-way platform) is no floor. dula00 (0x823014DC) and ent (0x8230A8DC) set it |
| a sprite | +4 inner object (the loaded opd), +8 animation (u16), +0xC visible (vt+0x20 = `sub_8225BF70`: `stb r4,0xC(r3)`), +0x30 drawn flip (2 mirrored = facing right, 0 left: set only through vt+0x70 = `sub_8225C258`, `stw r4,0x30(r3); blr`, read by the draw `sub_8225CD88`; the sprite constructor `sub_8223F810` leaves 0), +0x48 loop, +0x49 playing (a one-shot: 0 once it ended), +0x4A (a looped one: its update `sub_8225C7D8` 0x8225C8D0 sets it 0 at a cycle's end), +0x4C | `anim` and `anim_done` use the first sprite only when its inner object is readable (0x70 bytes), so a sprite whose load failed or is not done yet is left alone. Nothing per frame derives +0x30 from +120: the classes set it themselves. Their turns go through the face helpers `sub_82242960` (by the velocity) / `sub_82242A88` (toward a point), which write +120 and flip **only the first sprite of +260** (0x822429E8 / 0x82242BB0: `lwz r11,0x108(r31); lwz r3,0(r11)`, vt+0x70). The activations differ: the axe knight's 0x822F2958 and the bat's 0x822C808C flip every sprite of both lists, the skeleton's 0x8236D014 the first of +260, the zombie's `sub_8236E790` none; the axe knight's think copies the first sprite's flip (vt+0x74) onto the first sprite of +244, its weapon part (0x822F3324 → 0x822F35A8; its activation the same at 0x822F2E10 → 0x822F2F18). The zombie does touch +120: its think turns through `sub_82242A88` at 0x8236EBD0 / 0x8236F3E8, which lines its drawn flip up with the player (round 38's "never touches +120" was wrong: a zombie placed facing right is drawn facing left until that think runs) |

`sub_8225CEC0(sprite, anim, loop, force, r7, f1)` [seen, a leaf]: when the sprite already plays `anim`, `force` is 0
and it loops or still plays, nothing happens; otherwise r5 → +0x48 (and the inner +0x1C), +0x49 = +0x4A = 1, r7 →
+0x4C, and f1 (clamped to ≥ 0) → inner +0x6C, which `sub_823D1F10` moves into the current time +0x68: **f1 is the start
time in the animation, not a speed** (phase 1 passed 1.0: corrected to 0.0). Every call in the four replace classes
passes r7 = 1 (phase 1 passed the old +0x4C: corrected); zombi, ya_skl and armc02 pass f1 = 0.0 (0x821030C4), axe_am a
time of its own (obj+0xF3F8). The DLC stand-in's call (`sub_822527B0`, 0x822528DC) forces (r6 = 1), r7 = 1.

### 4.2 The bindings

- Sensors: distance / dx / dy to the player and home, facing_player, `on_ground`, hp, hp_percent, time_in_state,
  `anim_done`, players (1 while it has a target). **`anim_done`** reads the first sprite as a DLC part's "finished"
  (`sub_82254840`): !(loop ? +0x4A : +0x49), so a looped animation ends at each cycle's end (round 38: it read only
  +0x49, which the sprite's update `sub_8225C7D8` clears at a loop's first cycle end, 0x8225C904..0x8225C910, so for
  a loop `anim_done` fired once and then stayed true). **Home** is where the clone stands when its AI
  starts (after the activation; the spawn point only when that is not a number): the activation's snap moves only
  +92, so the spawn point could lie 19 px over a skeleton and the chaser preset's `distance(home) < 8` never held
  (round 38, as the DLC engine and the preview). **Turning** (`face`, `turn`, the moves, patrol) uses the clone's class's own turn code (round 42, the user's
  "copy the engine"; §4.5 "Turning" lists each class): the face helper `sub_82242A88(obj, &point)` with a point 16 px
  to the side for the 14 classes whose own code turns through it (and for the 6 with no turn of their own), the
  class's own turn function with the side in f1 for frank (`sub_82316D90`) and frdm / thdm / sedm (`sub_8234EEB8`),
  and for the 17 own flips (the 11 inline turns, pros's turn, buer's turn, and nirus / syoku / wdrag / oferia, whose
  only turn code is their activation) the same sprites flipped through their own vt+0x70 (`sub_8225C258`, called)
  plus the fields those turns write with the flip (round 43: halfh's walking direction +0xF58C, succ's +0xF40C,
  sakyu's kept flip +0xF3CC, syoku's +0xF3B8, wdrag's +0xF3AC, oferia's side +0xF57C, pros's facing vector, part and
  object; evil's speed and YA_SK7's pending byte; round 44: the walk those turns set, the axe knight's +0xF3C0 and
  fm68's vx in their walk state, pros's state-6 walk, buer's +0xF3BC / vx / table; round 45: fm68's vx and wander
  timer +0xF3BC = 4.0 in its state 0, the axe knight's turn timer +0xF3FC - 5.0 in its state 1, buer's table only in
  its states 2 / 3; frank's +0xF3F0 / the dm classes' +0xF3C0 and object when their function was checked but can't
  be called, their flips alone when its words differ). **boosk and ent are never turned** (round 45,
  `ClassInfo::no_turn`): their own code never turns them after the activation (boosk's changes of direction are
  rotations of its crawl, its flip set once; ent's side and model mirror set once), so, as the DLC engine's NO_FLIP
  bases, the engine writes nothing of them and keeps the AI's side itself (`Enemy::side`, read from the class at the
  AI's start); patrol, forward, the probes and the shots go by it (round 46: the Enemy Maker's AI check warns about
  `face` / `turn` on them, as on the NO_FLIP bases: they change the AI's direction only, never the picture, and ent can
  visibly walk backwards; `enemyai.turn_warnings`, `BASEGAME_NO_TURN`). The fields that copy a side are written once the
  sprite is drawn that way; evil's negation, fm68's timers, the axe knight's timer and YA_SK7's clear only when the
  side really changed. A turn happens when the drawn side differs (pros also while its "turn again" byte is set, as
  its own early-out), or when a class drawn that way walks the other way (fm68 after its re-aim). The side the AI
  reads (`facing`, rounds 43 / 44) is the drawn sprite's flip for every class whose flip the engine can set (+260's
  first): 2 facing right, but 0 for halfh and syoku (halfh's turn pairs flip 0 with +0xF58C = +1.0 and its walk is
  vx = +0xF58C × 240; syoku's activation draws +120 > 0 with flip 0); buer's +0xF3BC; boosk's and ent's the AI's own
  side (at the start boosk's third sprite's drawn side, by its placement byte, and ent's +0x13414); +120 (halfh's the
  other way round) only when none of these can be read or turned. Many classes turn without +120: cyupa's five toggles in its think, succ's flips in its
  vt+0x6C sub `0x82355E58`, the inline turns. In mode 1 a `face` / `turn` holds its side for the rest of that AI state
  (`Enemy::hold`, `ExeHost::keep_hold`, as patrol's `pdir`), right after the class's own think, until a move faces the
  clone itself or the class turns itself with its own turn (a side field it changed, its state moved on): see §4.5
  "Mode 1: the AI's side beside the class's own think" (rounds 44 / 45). The axe knight's think re-derives its side +0xF3F0 and its shield from the first sprite's flip every
  frame (0x822F3324..0x822F35B4); the engine runs that preamble after each of its own turns and, in mode 2 (its think
  does not run), every think (`ExeHost::axe_sync`): the shield placed with the game's `sub_822400E0` /
  `sub_82271ED0`, which is what round 41's stopgap (mirroring +244's first sprite's x offset, confirmed in game)
  approximated; nothing of the preamble (its side factor included) is done unless its words and the place calls were
  checked. maze's think does the same with its parts (0x82332354..0x8233260C, `ExeHost::maze_sync`, §4.5). Round
  41's `kPartFollows` / `part_offset` are gone: grasha's turn does not flip its +244 sprite
  (its copy at 0x823220A8 belongs to one state), and the axe knight's shield flips only while it holds it
  (+0xF3E8). Each class's sites, the helper, both functions, the read-back vt+0x74 and the preamble are checked at
  the first stage, failing closed (a class whose code differs turns with the face helper; without the helper a turn
  writes +120's sign alone). Only sprites whose vt+0x70 is `sub_8225C258` and vt+0x74 `sub_8223F9C8` are touched,
  each readable, the lists bounded at 64; the face helper is called only on a believable +260 list. **Patrol beside
  the class's own think** (mode 1) keeps its own side (`Enemy::pdir`): succ's think faces it by its own vx every
  frame (`sub_82242960`), so reading the facing back made patrol turn at the wall every frame (game item 32); it now
  probes its own side and turns once. In mode 2 nothing but the AI turns it, so its side is read as before. **At the start of "only my AI"** (and again after a
  revive) the first sprite is lined up with +120 (`ExeHost::line_up`): the zombie's activation sets no flip and the
  class's own think, whose `sub_82242A88` would turn it, does not run in mode 2, so a zombie placed facing right walked
  right drawn facing left (review round 37's MAJOR, `zombie_flip.cpp`). Beside its own think (mode 1) nothing is lined
  up: its own turns do it. **`sub_82240348(obj, 1, 0)` answers
  "airborne"**: 1 in the air, 0 standing. With collision on it returns +294 (1 when no feet point finds a floor);
  without, 1 unless the floor query 1 px below the position answers negative (a positive answer is no floor). The
  skeleton's own think (0x8236D2E8) reads it so.
  `on_ground` is therefore its low byte being 0 (review round 34: engine 2 first read it the wrong way round, which
  also inverted `ledge_ahead`, `jump` and patrol's ledge turns; engine 2 had not shipped, so the number stays).
  **With its collision off** (round 53, game item 142) the engine does not take that answer: the floor 1 px under the
  position lies inside the body of every class whose position is above its feet (the Skeleton 19 px, the Axe Knight
  25 px), so a walls-off `jump` never rose and `attack own` was always refused on the ground, while a walls-off
  Skeleton falling through a floor found one and threw its bone at vy +530. There `on_ground` is 0 while it moves
  vertically (vy not 0: the engine's own walls-off gravity or the last vy applied, or that fall's timer running), else
  its feet points' floor as `sub_82243EA8`'s feet loop asks it ((x + fx, int(y + fy) + 1), a negative answer); the
  game's answer only for a class without feet points. The sensor (and the jump and `attack own`'s refusal) reads 0 on
  the think right after the AI's `jump` too (`Enemy::lift`: the game still says "standing" there). The preview does the
  same for the base-game classes (`SimHost(exe=True)`).
  `on_ground` and `anim_done` are asked once a think (cached, as the probes), so a tight loop makes one game call;
  `anim` and `attack` forget the `anim_done` answer, so a read after them in the same think asks the sprite again (as
  the reference VM and the preview: review round 35, where an attack followed by `anim_done` read the stale "done").
- **`wall_ahead` / `ledge_ahead`** (phase 2): the exe's stage-guarded collision services, the ones a DLC enemy gets
  (§3 1, 1.1): `0x8225B080` (→ `sub_823C2468`, the left side) and `0x8225B0C8` (→ `sub_823C2720`, the right side),
  `(x, y, slopes 0)`, and `0x8225B150` (→ `sub_823C2D80`), `(x, y)`; each returns 0 with no stage (`*0x8291D918`), and
  the queries write only through their out pointer, which is null here (read only) [seen]. Called from the think
  wrapper at the clone's own points, coordinates as ints toward zero (the exe's `fctiwz`), on a borrowed frame
  (`bcx_call`: the whole context put back), cached per side and think. **A class with collision of its own probes
  with its own points** (§4.1; review round 35 replaced round 34's single wall probe and the fixed floor height):
  - walls: **every wall point** is asked on the facing side, 2 px past it at its own height plus r25 (dir·(|x| + 2),
    y + r25: the game's own r25, one floor query at the first feet point), and `wall_ahead` is 1 when any asked point
    is solid: the collision stops the object where one point's x + 1 is on a wall, and a single probe at one height
    missed low blocks (the zombie's points (6,−4), (6,−20), (6,−36): a one-tile block on the floor stops it with the
    lowest point, while a probe at −20 passed over it). **Points the game's wall loop skips are skipped** (§4.1: on a
    slope, in front of one, or in the full block under one), with the same cell type query `sub_823C31D8` (read only,
    given the stage pointer `*0x8291D918` that the probe services load, up to 4 calls a point; since review round 39
    only when the stage's header +0x10 is non-null and readable (u16 width +4, height +6 in cells) and its layers +0x14
    (u16 a cell) and +0x18 (a byte a cell) are each null or readable for the whole map, as `sub_823C31D8` reads them;
    else the fallback rule below; the DLC engine checks the same): review round 36 found
    that going up a 45° slope the lowest point 2 px ahead lands in the full block under the slope tile, a false wall
    every frame, so patrol stuck at the foot of every slope. Without the cell query (its code check failed) a point less
    than its |x| + 2 px above the floor line is skipped instead (where a 45° floor could be), except the highest wall
    point (round 40: a one-point box never saw a wall), a low block then seen by +277 once it touches. The skip cells
    are looked up 1 px past the point, as the game's loop does (round 40; the wall query stays 2 px past). Without usable wall points but with feet points (evil, disk00, snip0, fu_sg) the fixed probe
    stands on the feet line (−14 above it); evil asks its own wall check instead (round 48, `kOwnCheck`: the wall
    queries at its frame hitbox's edge), the probe only when that can't be asked. Those four register feet points only
    in their activations (round 48's scan of the 43 activations for `sub_82243A78` / `82243AC0` / `82243B08` /
    `82243B90`: evil 0x822DCEE8, snip0 0x822E3D60, disk00 0x822DABC8, fu_sg 0x822E2538), so the game's collision
    never stops them sideways: an AI move toward a wall `wall_ahead` sees on the side the move goes is not made (vx 0,
    `ExeHost::feet_only`, round 48), and patrol turns there as before. At most 11 points a side, once a think.
  - the wall-hit flag +277 counts too (a plain byte read: also when the probe services are off), when the object was
    going the way it now faces with its collision on when the last think ended (the engine notes that side after its
    movement settings: the collision after the think worked with that velocity) and its collision is on now. The flag
    says only that some wall point was pushed back last frame, not on which side (standing still, touching a wall on
    either side sets it too), and it is stale when `sub_82243EA8` did not run (+293 off), hence both conditions. It
    adds what a probe could miss (the push the game really made), never a turn on the side it came from.
  - the floor ahead: `ledge_ahead` asks 12 px ahead on the facing side, **6 px below the floor line** = the lowest
    feet point + 1 (where `sub_82243EA8` stands the object): position y + max(feet y) + 1 + 6. Round 34's fixed y + 6
    sat inside the body of every class whose position is above its feet (ya_skl / YA_SK7 19 px, succ, cyupa, fm68,
    halfh, minoHD, axe_am 25 px), so with `on_ground` right `ledge_ahead` was always 1 and patrol turned every frame.
    That probe alone is free at the top of every 45° down-slope (review round 36), so when it is free: the floor line
    itself 12 px ahead must be free too (a ramp up whose underside is open: the floor ahead is higher), then a second
    probe asks deeper, at 12 + how far the feet reach behind the position (at most 10) + 6 + 2 px (the game has nothing
    steeper than 45°, so a down-slope's floor 12 px ahead is above that). Free there: a ledge. A floor found there is a
    ledge when it is 16 px or more down and either deeper than a 45° slope from under the rear feet point could put it
    (12 + that reach + 1) or, within that, neither its cell nor the cell 16 px back just above it is a slope (the foot
    of a slope); without the cell query only the deeper floor is. So a real 16 px drop still reads as a ledge. In the
    air the engine still answers when the object is within 8 px over a floor under its position (walking down a slope
    the game leaves it in the air for a frame or a few), from that floor, but not while rising (vy < 0: review round
    39, so a patrol does not turn at a ledge in the middle of a short hop that starts over a floor); higher in the air:
    no ledge. The ledge logic
    follows the feet points, not only the gravity flag: a class standing on feet points of its own uses it with gravity
    off too (round 36: a skeleton with gravity off took the flyer's probe and read ledge 1 every frame), and patrol
    turns at its ledges. Round 38: a floor less than 16 px down (12 px ahead, after the first probes found it free) is
    no ledge: an 8 px step down onto a bottom-half platform or half block with open space under it read as one (the
    deeper probe passed under the thin floor; stage00_01 has 21 such steps). The logic is `hodai_game.h`'s, shared
    with the DLC engine. A clone with +300 set (it falls through platforms) asks the floor through `sub_823C2D80`
    itself with the flag (r6 1), as `sub_82243EA8` does, only with the stage pointer set (the service passes 0); the
    proxy checks that function's head and the two flag calls in `sub_82243EA8` (off: the service, as before).
  Only the clone object's points are read: counts bounded (walls 1..11, feet 1..3) and every byte checked readable;
  none usable (count 0 or over the bound, a value not finite or more than 256 px out): the fixed probe. The fixed
  probes: a walker's walls at (±10, −14), the floor ahead at (dir·12, +6), the DLC engine's old walker probes; flying: walls
  at (±10, 0), the floor at (dir·10, +14) [the distances per class: game]. "Flying" is gravity off, or a class without
  collision of its own (§4.5: the exe's gravity never acts on those, so "gravity on" moves no probe and switches no
  ledge logic). `ledge_ahead` = on the ground and the floor ahead is free. A position that is not a number asks
  nothing (0).
- Movement settings as in modules (stop, toward, away, forward, home, fly, hover, leash), written to the velocity each
  frame after the AI ran, a speed at most the game's step cap (round 38). **`patrol` turns** at a wall ahead and, on its feet, at a ledge ahead (phase 2), as the DLC
  engine does. `gravity` sets +285; the engine puts the AI's choice back every frame after it ran (in mode 1 the
  class's own think, which runs first, may set it again).
- **`walls`, `jump` and collision** (phase 2): exe objects use the exe's own collision (+293 and the points the
  class's activation registers). `walls on/off` turns +293 on and off, and only on the 28 classes whose code
  registers collision points or a box (§4.5); on the 15 others (flyers and turrets: `kNoCollision`,
  `customenemies.BASE_GAME_NO_COLLISION`) `walls`, `gravity` and `jump` do nothing at all (jump would rise for ever;
  gravity acts only with +293 on, so the engine does not even write +285 there), as the AI check warns. Giving such a class a box of the engine's would
  need the DLC engine's freeze-safe box check (§1 "Box requests", the 16 px rule), which is not ported to exe objects
  (too risky without game tests); the Enemy Maker's AI check says so for those classes (`enemyai.basegame_warnings`).
  `walls on` never turns +293 on for a clone without feet points (count 0): collision on with no feet point is a fall
  through the floor (round 36: syoku and fm68 turn their own collision off and zero their counts, and in mode 1
  `walls on` forced it back on every frame). The engine leaves +293 as the class set it until it has feet points again,
  in both modes; a class that turns collision off but keeps its points still gets `walls on`, so the AI's choice is
  kept wherever it is safe (rather than never overriding a class's own collision off in mode 1).
  With walls off on a class that collides, the exe's gravity is off with +293, so the engine adds its own (the game's
  rule, `hodgame::fall`: its scale +232 and t² term, none on a jump's frame; round 40)
  while the AI or the class has gravity on, as the DLC engine does for walkers. The clone's points are read once a
  think (round 40: the probes, r25, patrol and shoot read them up to 4 times), and the proxy keeps the last committed
  region `VirtualQuery` found during a think (dropped after the class's own think and a shot's constructor), so the
  engine's ~35 readability checks a think cost a few queries. Known limit, as with DLC walkers that
  have a box of their own: `walls on` inside a wall or floor can freeze the enemy in place (the exe's 16 px rule)
  until `walls off`.
- `jump`: an upward speed when on the ground (`hodgame::jump_speed`: `jump H` rises H px under the game's gravity
  and step cap, §1 "The game's movement rules"), and only where something brings it
  down again: classes with collision only; not while the class has turned its own collision off (+293 0, e.g. eye /
  syoku: the exe's gravity is off with it), unless the AI turned walls off (then the engine's own gravity acts). When
  the AI never set gravity and the class has it off: in mode 2 the jump turns it on and keeps it on (the AI owns
  gravity there), as the DLC engine; in mode 1 there is no jump (review round 35: the jump used to latch the AI's
  gravity to on, so the engine forced +285 every frame and overrode the class's own gravity toggles; a one-shot write
  instead would be undone by the class's own think the next frame and leave the enemy rising). After the AI's own
  `gravity off` the jump goes on without gravity, as the DLC engine's.
- `anim N`: `sub_8225CEC0` on the first sprite, forced, r7 1, from the animation's start, looped as the class's own
  code plays that animation when known (§4.5), else with the sprite's current loop setting. `attack N` plays N as a
  one-shot (so `anim_done` sees it end): the class's own box code makes the attack box from the frame's hitboxes
  (§4.5).
- **`shoot`** (phase 2): the full DLC shot, made exactly as a DLC stand-in's queue drain `sub_82252A68` makes one from
  a request with +48 = 0: `sub_82486AB0(type, id)` (the registry index; −1: that DLC's shot DLL is not installed, and
  nothing is made), a 460-byte block of the game heap (`sub_825FC4B0(*(0x828F5778+0x2C), 0x1CC, 0)`), then
  `sub_8248DB90(shot, owner = the clone's handle, &request)`, which loads the shot DLL (`XexLoadImage`) and preloads
  its own queued shots itself (`sub_8248A690` at 0x8248E104) [seen]. That is the path checked in the game for DLC
  clones (2026-11-13, a zombie clone throwing axes). The request is the DLC engine's: from the front edge of the
  clone's box at its middle height (its wall points: the widest one's x ahead, halfway between the highest and the
  lowest one; without wall points (x + 16·dir, y − 26)), the
  speed and angle as velocity, type and id from `SHOTS`, the direction flag, +32 = the shot's argument as its own
  base passes it (`hodai_vm.h` shot_arg / `enemyai.SHOT_ARG`: the bone's 1, else 0; 2026-12-07: dllshotFCbone with
  0 is a spawner that sends its own second bone request ~0.12 s later, B-em-clone-shot-cap-double), +36 = the object's +168, +40 =
  0x4000002A, +44 = +520. The owner is an exe enemy object, as a stand-in is. The VM's caps apply before (3 a frame, 8
  in 60 frames). Every name of `SHOTS` is a DLC shot, so none is refused for base-game enemies; the players need that
  DLC, as for cloned enemies. The request sits in the borrowed frame's data; the call asks for 16 KB of stack below
  the frame (the constructor loads a module and calls into it), else nothing is fired that time (logged once per
  class as "no room on the guest stack", never as a shot that is not installed; the next `shoot` tries again).
- `say` writes the proxy's log (at most 200 lines a session).
- Fail-safe (round 37 adds three checks, each failing closed alone): the cell type query (`sub_823C31D8`'s head
  `std r31,-8(r1); lwz r6,20(r3); cmplwi cr6,r6,0`, the wall loop's calls of it at 0x82244348 / 0x822443CC and of the
  slope sets at 0x82244360 / 0x82244380, the sets' first compares with 0x41 / 0x43, the left probe service's `lis
  r10,0x8292` before its checked stage load: off, the probes use the fallback slope rules), `sub_8225CEC0`'s first
  four words (off: `anim` / `attack` play nothing) and `sub_82240348`'s `clrlwi. r11,r5,24` (+0x10) and `lbz
  r3,0x126(r3)` (+0x24) (off: `on_ground` reads 0, so no ledge and no jump). Every word was read in the TU2 image.
- Fail-safe: the probe services and the shot path are checked at the first stage against the code the tools know (the
  probe services' stage loads and query calls; the drain's calls of the index, the 0x1CC heap size, the heap and the
  constructor). These fail closed: a mismatch, a code word that can't be read or an unresolved function turns only
  that service off (`wall_ahead` / `ledge_ahead` read 0 and patrol goes straight; `shoot` does nothing), logged.
  The words are there to read on both recomps: the rexglue runtime loads `default.xex` (`ReXApp` →
  `Runtime::LoadXexImage` → `XexModule`), decompresses the whole image in place at its base address in guest memory
  and protects the code and read-only sections read-only (`heap->Protect(..., kMemoryProtectRead)`, a host
  `PAGE_READONLY` page, which the proxy's `readable` accepts) [read in external/rexglue-sdk and
  recomps/wrexxial/rexglue-sdk, src/system/xex_module.cpp and src/ui/rex_app.cpp; to confirm in the game].
  (Phase 1's loader and map-insert checks keep passing where the image can't be read: shipped and tested so, and
  other gates come before anything is written.) The object is checked readable for every field the engine reads
  (`kObjRead` = 0x220 bytes, past +520) before the AI runs or a shot is made.
- At most 64 base clones have settings (the proxy's `kMaxClones`): `enemyproxy.base_clone_settings` writes the first
  64 and names the others in a note that Install, Play and the Mod Loader show (they run as their bases).

### 4.3 Modes

- **The AI waits for the class's activation** (phase 2): while +278 is 0 (sprites still loading; vt+104 not run yet)
  no AI runs (mode 1: the class's own think only; mode 2: nothing). So the AI never turns collision on, moves or
  plays an animation before the class has registered its points and set itself up (phase 1 could turn +293 on at the
  first think, before the box existed: with gravity on that is a fall through the floor).
- Mode 1 (beside): the class's own think, then the AI. Its movement settings win once the AI moved it; until then
  the class moves it. While +466 (dying) is set the AI rests and starts again from the beginning once it is 0. [game]
  whether +466 goes back to 0 when a zombie rises again: if not, mode 1 runs no AI after its first death (owed test).
- Mode 2 (instead), only for zombi, ya_skl, axe_am and armc02 (the proxy's `kReplace` and
  `customenemies.BASE_GAME_REPLACE`): only the AI; at its start (after the activation) collision on for a class that
  collides, gravity on for a walker (off for the bat, which flies), and the zombie's body shown once (§4.5). While
  dying the class's own think runs (its death). [game] whether the classes show and hurt as expected with their state
  machines not running.

### 4.4 Versions

The program file's `engine` line (`hodai_exe.h kEngine`, `enemyproxy.EXE_ENGINE`) must match: the tools compile the
AI again at every sync, so an install always fits the proxy shipped with the same tools; a proxy from other tools
refuses the file and the clones stay data only. Engine 2 (phase 2): shoot, the probes, patrol turns, walls only on
classes with collision of their own, the activation wait, the corrected animation call. Review rounds 34 to 38 changed
what the probes answer (round 37: the slope rules; round 38: the game's jump, step cap, drawn flip, home, `anim_done`
on loops, thin floors, the fall-through flag and the shot's start) before engine 2 shipped, so the number stays 2.
`attack own` (2026-11-15: the opcode `ATTACK_OWN`, the last one, after `POP`; §4.8) also came before engine 2 shipped,
so it is part of engine 2 and the number stays 2.

### 4.5 Per class (read in the classes' code, 2026-11-14) [seen unless marked]

**Collision of its own.** A scan of the 43 classes' own code and their inherited vt+104 for calls of the box functions
(`sub_82243A78` wall point, `82243AC0` feet point, `82243B08` box from the sprite, `82243B90` box from a rectangle,
which sets +293): 28 classes register points or a box, mostly in their vt+104 (halfh and matan0 through their shared
vt+104 `sub_8232E910`). **None**: majo, spec00, sf_bor, imp, maze, frdm, thdm, sedm, boosk, oferia, wdrag, amala,
armc02, fu_he, harpy. Some that collide register their box only in some states (eye toggles +285/+293 with it) [game].

**Turning** (round 42; the proxy's `kTurn`, `hodai_exe.h ExeHost::turn_to`). Each class's code (every function in its
code range, its vtable slots, the generated C++ for the vector code) was read for calls of the face helpers, vt+0x70
calls on its sprites and stores to +120/+124. The face helpers: `sub_82242A88(obj, &point)` faces a point
(normalised dx > 1e-5 right, < -1e-5 left; nothing with an empty +260 list or a zero vector) and `sub_82242960(obj)`
faces the way it moves (vx > 0 right, else left; nothing when the velocity is zero); both store +120/+124 = (1, 0) or
(-1, 0) (the vectors at 0x821F8AB0 / 0x821F8AD0 / 0x821F8A50) and call +260's first sprite's vt+0x70 with 2 or 0,
nothing else. A, B = the lists +260, +244. Round 44 (review round 42, game items 58 / fm68): a re-scan of the 43
classes for `sub_822428D8(obj, flip, i, list)` (the base class's "flip sprite i of +260 (list 0) / +244 (list 1)"
helper, a tail call of that sprite's vt+0x70) finds amala (4 sites) and imp (2 sites), both on A0; no other class
calls it. The drawn sprite and the walk its turn sets are now per class (below), and so is what `facing()` reads.

| Kind | Classes | Their code (addresses) | Stores | The engine calls |
| --- | --- | --- | --- | --- |
| face | zombi, ya_skl, axe_am, armc02, eye, harpy, grasha, matan0, maze, minoHD, sf_bor, succ, cyupa, mimi00 (succ's own flips in its vt+0x6C sub `82355E58` (0x82356324..0x823563A0, 0x82356618..0x82356694) also set +0xF40C = 1.0 with flip 2, -1.0 with flip 0; its think's preamble keeps +0xF42C from the first flip, 0x82356B4C..0x82356B8C; cyupa also toggles +260's and +244's first in its think, 0x822FEA8C.., without +120) | zombi 0x8236EBD0 / 0x8236F3E8; ya_skl `8236E140` 0x8236E2F4 / 0x8236E4E4 (and `sub_82242960` 0x8236D93C); axe_am think 0x822F385C, 0x822F421C, 0x822F42A4, 0x822F438C (`sub_82242960` 0x822F37C4); armc02 `sub_82242960` 0x822C8B8C; eye `sub_82242960` 0x822CC858; harpy think 8 + 4 calls (0x822D396C ...); grasha 0x823213F8; matan0 0x8232F5A4; maze 0x82333328 / 0x823335D0 / 0x82334164; minoHD 0x823380A4; sf_bor 0x82352FD8 (`sub_82242960` 0x82353C40); succ 0x82356E6C ... (`sub_82242960` 0x82357D20); cyupa 0x822FE2B8 then 0x822FE2C4..0x822FE2F8; mimi00's own `82336A30` (faces its target) | +120/+124, A0 flip; cyupa also B0 = A0's flip (vt+0x74 then vt+0x70); mimi00 the same stores (+124 = -0.0 facing left); axe_am's walk state 1 (0x822F3648..) walks vx = +0xF3C0 × +0xF400 from its preamble (0x822F338C / 0x822F33A4 / 0x822F33EC / 0x822F34A4), faces by that vx every frame (0x822F37C4) and turns at a wall by negating +0xF3C0 (0x822F3738..0x822F376C); both of its state-1 turns take 5.0 (0x821D8700) off its turn timer +0xF3FC: its timer turn at a stomp pause (+0xF3FC > 5.0, +0xF400 ≤ 0.1: 0x822F36C8..0x822F372C) and its wall turn (0x822F3738..0x822F3784) | `sub_82242A88(obj, &(x ± 16, y))`; cyupa: then B0's vt+0x70 with A0's flip; succ: +0xF40C = ±1.0; axe_am: in its state 1 (+0xF3A4) +0xF3C0 given the side (its walk), so its own vx-facing keeps the AI's side, and (round 45) 5.0 off +0xF3FC when the side changed, so its timer turn does not follow the AI's; axe_am and maze: then their preambles (below) |
| fn | frank | `sub_82316D90(obj, f1)` (called 0x8231521C with +120, 0x82316400 with ±1, 0x82318080 with -side): f1 < 0.0 → A0, A1, B0 flipped 0 and +0xF3F0 = -1.0, else 2 and 1.0 | A0, A1, B0, +0xF3F0 | the same function, f1 = ±1.0, only with 2 sprites in A and 1 in B (it does not check); else those flips and +0xF3F0 = ±1.0 (round 44); its words not as known: those flips alone (round 45) |
| fn | frdm, thdm, sedm | `sub_8234EEB8(obj, f1)` (their activations 0x8231C688 / 0x8235F2B0 / 0x8234D8A8 with +120; `sub_8234EE40(obj, &v)` at 0x8234EEA4 with -1.0 when v.x < 0.0, else 1.0, called from 12 sites in their states: frdm's and thdm's too (0x8231E2B8 .., 0x82360ED8 ..), not only sedm's (0x8234F8A4 ..)): A0, B0 flipped; the object at +0xF3A8: +0x28 = 0 / 1, +0x10 bit 0 cleared / set; +0xF3C0 = -1.0 / 1.0 | A0, B0, (+0xF3A8)+0x28 / +0x10, +0xF3C0 | the same function, f1 = ±1.0, only with A0, B0 and a readable object at +0xF3A8; else the flips, +0xF3C0 = ±1.0 (round 44) and the object's +0x28 / +0x10 bit 0 as the function writes them, only on an object that passes its checks (round 45); its words not as known: the flips alone (round 45) |
| flips | halfh | think 0x82323EB0..0x82323F68 (turning round: A0's flip read, both flipped the other way, and its walking direction +0xF58C = 1.0 (0x82102FDC) with flip 0 or -1.0 (0x821030C8) with flip 2 at 0x82323F5C; its walk vx = +0xF58C × 240 (0x82324104..0x82324134), so it draws facing right with flip 0; the state / timer stores after it are its state machine's) | A0, B0, +0xF58C | A0's and B0's vt+0x70, +0xF58C = ±1.0 (right = flip 0). Its +120 means the opposite of the other classes': its activation `8232E910` flips every sprite to 2 (its left) when +120 ≥ 0.0 (0x8232E920..0x8232E9C0) and its think starts +0xF58C = -(+120) (0x823243F0..0x82324448), so +120 > 0 is left: the engine's +120 fallbacks (facing() without a readable sprite, the last resort, the face helper when its own turn can't be used, which faces a point on its other side so it is drawn its own way) use that |
| flips | evil | `822DD9F0` (from its think): A0 flipped when the side differs, its speed +0xF3C8 times -1.0 (0x822DDB0C..0x822DDB98) | A0, +0xF3C8 | A0's vt+0x70, +0xF3C8 negated when the side changes |
| flips | YA_SK7 | `822EBDD8` (from its think): A0 toward its target, +0xF458 = 0 | A0, +0xF458 | A0's vt+0x70, +0xF458 = 0 |
| flips | majo, fu_sg, snip0, imp, dula00, sakyu, disk00, fm68 | majo 0x822E87EC (both ways: 2 when A0 reads 0, 0 when it reads 2, 0x822E879C..0x822E87D4); fu_sg 0x822E3318 / 0x822E3494 / 0x822E35F0; snip0 `822E4990` 0x822E4B84, `822E4F48` 0x822E511C; imp think 0x8232B8A0 ...; dula00 0x82306DC8, then animation 6 (`sub_8225CEC0(A0, 6, 0, 1, 0, 0.0)` at 0x82306DF0) (and A1 = 0 at 0x82303AA0 / 0x823059DC); sakyu 0x82348158 and its activation 0x823478E4, each with +0xF3CC = the flip (0x82348178 / 0x82348190, 0x82347900 / 0x8234791C; its state handler 82348600 flips without it and compares the flip with +0xF3CC, 0x82348710..0x8234874C; 823489B0 flips without it; 82348B10 toggles and sets vx from the flip); disk00 `822DC058` (toward +0xF3B8) 0x822DC12C; fm68 `822E0558` 0x822E0740 (and faces by vx every frame in states 0 / 1, 0x822DF778 / 0x822DF780 .. 0x822DF804; its state 0 `sub_822E0018`, called at 0x822E1180, turns at a wall or when its timer +0xF3BC runs out: vx × (-1, ..) and +0xF3BC = 4.0, 0x822E0108..0x822E0168) | A0; sakyu +0xF3CC; fm68's walk | A0's vt+0x70; sakyu: +0xF3CC = the flip; fm68: in its walk state 1 (+0xF3A4; `sub_822E0190`, called at 0x822E1190) vx given the side and its re-aim timer +0xF3CC = 0.0, as its wall turn (vx × (-1, ..) 0x822E0504..0x822E053C, the timer 0x822E0540), and (round 45) in its state 0 vx given the side and +0xF3BC = 4.0, as its state-0 turn, so its own vx-facing keeps the AI's side in both (it moonwalked in state 0); dula00 (round 44): no animation 6 (its turn is states 9 / 10 of +0xF3B8: 9 plays 6 and goes to 10, 10 toggles A0 at animation 6's midpoint (0x82306D24..0x82306DF0) and goes to 7; an AI turn outside them would cut that state's animation, e.g. an attack, so it never plays 6, and in 9 / 10 the AI waits for its own turn; round 45: a side held then is turned once it is out of them, not dropped by its own 9 → 10 → 7) |
| flips | nirus, syoku, wdrag, oferia | their activations, their only turn code (round 43): nirus `8233E1E8` and oferia `823403B0` flip every sprite of A, then of B, to 2 when +120 ≥ 0.0, else 0; syoku `8235A178`: +120 > 0.0 → A0 and B's first nine (0..8, no bound check) 0 and +0xF3B8 = 1.0, else 2 and -1.0 (it draws facing right with flip 0); wdrag `823684B0`: flip = +120 < 0.0 ? 0 : 2, kept in +0xF3AC, A0 and B0. oferia's think keeps +0xF57C = ±1.0 from A0's flip (0x82340F18..0x82340F3C), toggles A0 (0x823417C8) and copies it onto B0 (0x82341474) in its states | A / B as listed; +0xF3B8, +0xF3AC, +0xF57C | those flips through each sprite's vt+0x70, then the side field |
| flips | pros | its own turn `82346618` (from its think, 13 sites): side of its target (handle +0x128B4, `sub_8224F358`) against A0's world position; early out when A0 already shows it and +0x12808 is clear; B 0..3 and A 0, 1, 2, 4 flipped (each when there); the object its activation builds (0x823432A8..0x82343320: `sub_82250A78`, 0x7C bytes, vtable 0x821E1A18, +0x70 = 0x10, its handle in +0x1281C) gets the flip in +0x6C (`sub_82232BA0` finds it); +0x127E8 = (±1, 0); `sub_82281500(obj, ∓10, 0, 4)` (A4's offset through `sub_82240070`); +0x12808 = 0 | A 0,1,2,4, B 0..3, its object's +0x6C, +0x127E8, A4's offset, +0x12808 | copied store by store with the side the AI chose (its own picks its target's side, so it can't be called for a side): the same flips, `sub_82232BA0` for its object (written only when it is that object), `sub_82281500` called (A4 there with vt+0x38 `sub_8223F8C8`); in its state 6 (+0x127DC), as that state does when its turn answers "turned" (0x8234402C..0x823440C4), its walk: velocity = +0x127E8 × +0x127F0 (round 44: no moonwalk); +0x127E8 is its side field (round 45): its own turn toward its target in state 6 changes it and so ends a hold |
| none | boosk | its vt+8 `822F70C0` copies +120 / +124 to its direction +0xF3B4 / +0xF3B8 (0x822F7140..0x822F7154); its activation `822F7208` flips **A2** (its third sprite; A0 never) to 2 when +0xF3B4 > 0.0 and its placement byte +0xF3AC (from its record, its vt+0x4C `822FA208`) is 0, or +0xF3B4 < 0.0 and +0xF3AC is set (0x822F74F4..0x822F7598), once; its placement `822FA258` sets +0xF3BC = +0xF3B4 and its state (+0xF3A4: 1 floor, 2 ceiling with +0xF3D8 = π, 3 / 4 walls); its think crawls along surfaces: every change of direction is a **rotation**, its corners set +0xF3B4 to an axis vector and +0xF3D7, and `sub_822FB180` rotates +0xF3BC toward +0xF3B4, adds the angle to +0xF3D8 and sets it on A0 and A2 through vt+0x64 (A2 placed by +0xF3C4); its vt+0x88 `822F9790` copies A2's flip onto B0 | — (A2 and B0 once, at its activation) | (round 45) **nothing**: an AI turn that flipped A2 and reversed +0xF3B4 (round 44) left +0xF3BC stale, so the next corner rotated 180° off, and on undersides and walls the flip-based side read backwards. A mirrored crawl along a floor or ceiling (+0xF3B4.x and +0xF3BC.x negated while +0xF3B8 = 0, +0xF3D7 = 0) is a state its placement produces for the other start side, but only with A2 flipped, a flip its code never makes after the activation: so, as the DLC NO_FLIP bases, nothing is written; the AI's side is `Enemy::side` (A2's drawn side at the AI's start, +120 when its code is not as known), which patrol, forward, the probes and the shots use; no face-helper fallback |
| flips | buer | (round 44) its three sprites are in its own vector **+0xF3A8** (its vt+8 `822C96C8`, 0x822C970C..0x822C97C8; A is not used); its activation `822C97D8` sets its side +0xF3BC = -1.0 when +120 < 0.0 (0x822C99C8..0x822C9A08); its turn, inline in its think `822C9C58` on a wall hit (+277): +0xF3BC × -1.0, vx's sign bit flipped, in its states 2 / 3 (+0xF3A4) the vector's **second** sprite flipped to 2 when +0xF3BC > 0.0, else 0 (0x822C9D6C..0x822C9E40), its five entries from +0xF3EC: +0x14 = +0xC, +0x18 = 0.0 (0x822C9E44..0x822C9E5C), then the wall's sparks and sound; its state 0 / 1 → 2 change shows that sprite and flips it by +0xF3BC (0x822CA190..0x822CA1E0). It never touches A0 | +0xF3BC, vx, (+0xF3A8)[1], its table | copied (the block can't be called): +0xF3BC and vx negated, the second sprite of +0xF3A8 and its table in states 2 / 3 (the bne at 0x822C9E18 skips both: round 45); not the sparks and sound; `facing()` reads +0xF3BC; the vector bounded and checked readable like A; no face-helper fallback |
| none | ent | no sprite of its own (no generic sprite path); its activation `8230A950`: +0x13414 = 1.0, -1.0 when +120 < 0.0; facing right its model object +0x13454 (built by its vt+8: `sub_823CECC0`, 0xE0 bytes, +0xC = 0x821F487C) +0x28 = 1 and +0x10 bit 0 set, once; its think reads +0x13414 (its attacks' places) and never writes it or the model | — (+0x13414 and the model's mirror once, at its activation) | (round 45) **nothing**: its own code never turns it, so (as boosk and the DLC NO_FLIP bases) the AI's side is `Enemy::side` (+0x13414's sign at the AI's start); round 44 wrote +0x13414 and the model's flags with each AI turn; no face-helper fallback |
| base | final, fu_he, spec00, amala, sf_une, troop | no turn of the body by their own code but the face helper's (troop's activation has none; spec00 copies a flip onto another object's sprite; amala turns A0 through `sub_822428D8(obj, flip, 0, 0)` at 0x822EFC88 / 0x822EFCAC / 0x822F0310 / 0x822F033C, flip 2 while its aim byte +0xF7FC is 0, which it sets from its target's side right before (0x822EE3F4 / 0x822EFB9C): the face helper flips the same sprite the same way, so it is compatible) | — | `sub_82242A88` (the base class's face helper) |

maze's think's preamble (0x82332354..0x8233260C, every frame before its state switch): +0xF474 = the target
position; flip = A0's vt+0x74; +0xF4A8 = 1.0 when flip ≠ 0, else -1.0; P = A0's world position (`sub_822400E0`), A2
placed at (P.x - side × 3.0 (0x821BE748), P.y) (`sub_82271ED0(obj, &point, 2, 0)`); every sprite of B, and of A
from the second on, flipped 0 and then 2 when the side is below 0.0 (drawn opposite A0). The engine does the turning
part (all but +0xF474) after each of its turns and every think in mode 2 (`ExeHost::maze_sync`); the checks are in
maze's kTurn sites (the vt+0x74 load, the constants' loads, the place call's arguments, `vsubfp128`, the loops'
vt+0x70 loads and start), 3.0 and the place calls (`place_ok`).

The axe knight's think's preamble (0x822F3324..0x822F35B4, every frame before its state switch): flip = A0's
vt+0x74; +0xF3F0 = 1.0 (0x82102FDC) when flip ≠ 0, else -1.0 (0x821030C8); its velocity (0x822F3358..0x822F3490:
on the ground from its own fields, in the air vx 0 and its own gravity added to vy: see the audit); then, while
+0xF3E8 (its shield, set by its vt `sub_822F2870`): P = `sub_822400E0(out, obj, 0, 0)` (A0's world position: the
position plus its sprite's vt+0x3C offset), +0xF3B8 = (P.x + side × 10.0 (0x82103B00), P.y),
`sub_82271ED0(obj, obj+0xF3B8, 0, 1)` (B0's offset +0x10/+0x14 = that point - the position, through
`sub_82240070` and the sprite's vt+0x38), and B0's vt+0x70 with A0's flip. So the shield's x offset is ±10 when the
body sprite has no x offset of its own: what round 41's stopgap wrote. Mode 1: its think does this next frame
anyway; the engine does it right after its own turn so the same frame is drawn right. Mode 2: nothing else does it,
so the engine runs it every think. The checks: the preamble's words at 0x822F3324 / 0x822F333C / 0x822F34A0 /
0x822F34AC / 0x822F3580 / 0x822F35A8, the three constants, `sub_822400E0`'s validity call (0x82240108),
`sub_82271ED0`'s call of `sub_82240070` (0x82271F8C) and the sprite vtable's vt+0x38 `sub_8223F8C8`. The shield
flip (B0 = A0's flip, 0x822F3584..0x822F35B0) is made whenever B is not empty, placed or not (round 44).

**Mode 1: the AI's side beside the class's own think** (round 44, game items 58 / fm68 and review round 42's minors).
In game, the mode 1 axe knight's own think turned it back 1-3 frames after each AI turn, and fm68 with `face player`
showed its other side for about 3 frames 3 times in 14 s. The memory reads show why: both face their walk every frame
(the axe knight's state 1 by vx = +0xF3C0 × +0xF400, fm68 at its think's start by vx), the AI turned the sprite but
not the walk, so they moonwalked and their own think drew them back before the engine's re-turn (the hold ran in
`apply`, after the AI's step); the reads caught that state between the two. The hold also fought the classes' own
wall turns (halfh walked into walls; evil's speed was negated twice a frame) and pros / evil moonwalked after `face`.
What the engine does now (the game's own mechanisms: the class's own turn with the fields it writes):
- the turn sets the class's walk as its own turn does (the `side` fields of kTurn: the axe knight's +0xF3C0 and fm68's
  vx in their walk state 1, fm68's re-aim timer, pros's state-6 walk, evil's speed, buer's +0xF3BC and vx, halfh's
  +0xF58C; round 45: fm68's vx and wander timer +0xF3BC = 4.0 in its state 0, the axe knight's turn timer +0xF3FC -
  5.0 in its state 1, as both of its own state-1 turns take it, so its timer turn does not follow an AI turn), so a
  class that faces its walk keeps the AI's side by itself and walks that way;
- a class drawn facing the AI's side whose walk its own code turned the other way (fm68's re-aim, the axe knight's
  wall) is turned again when the AI faces it (`walk_agrees`), so its next think does not start drawn the other way;
- the hold (`ExeHost::keep_hold`) runs right after the class's own think (before the AI's step) and ends with the AI
  state, a move that faces by itself, or the class's own turn: one of its side fields says another side than the hold
  left it, or its state (+0xF3A4 for the axe knight, fm68 and buer, +0x127DC pros, +0xF3B8 dula00) moved on (the axe
  knight's attack faces the player). Its own movement logic is never fought; a class that faces its target every
  frame without such fields is turned back right after its think, as before. Round 45: pros's facing vector +0x127E8
  is its side field (its own turn toward its target in state 6 ends the hold); a side chosen while dula00 is in its
  own turn's states 9 / 10 is held through them (its state is noted once it is out of them) and turned in state 7;
- (round 45) target-relative facing beside the class's own wall / ledge turns: `face player` every frame, and chase /
  flee / home / approach, turned a class whose walk follows its facing back toward a wall or ledge its own code had
  just turned it away from (in game the axe knight walked off ledges; buer was turned back into a wall every frame,
  so its wall hit repeated its sparks and sound). Right after the class's think the engine notes its own turn
  (`ExeHost::note_own`: a side field changed since the engine's last frame, with a wall or ledge on the side it turned
  away from: the wall-hit flag +277 while it went there, or the probes); then, for the rest of that AI state, it does
  not turn it back toward that side for `face player` / `face away` and the moves, and those moves do not push it
  that way either (`ExeHost::own_block`), until the class goes that way again by itself, the side wanted is the one
  it goes (the target crossed over), or (round 46) the goal is no longer beyond the x where it turned (the player
  dropped down between it and the wall: the path is clear). Its turns elsewhere (fm68's re-aim, a timer) are not
  walls and change nothing (game item fm68 stays fixed). `face left` / `face right` / `turn` are the AI's own choice
  and are not held back. One wall hit, one set of sparks.
  **Round 46 (review round 44's MAJOR): round 45's block never took effect for the axe knight or fm68**, so the
  claim above that the axe knight no longer walks off ledges was not true then. Both draw their own turn a frame late:
  the axe knight's preamble takes vx = +0xF3C0 × +0xF400 (std 0x822F34A4) before its state 1 runs, its state-1 turn
  negates +0xF3C0 (0x822F376C), and `sub_82242960` (0x822F37C4) faces by the old vx; fm68's think flips +260's first
  by vx (0x822DF78C..0x822DF804) before its state's wall turn negates vx (0x822E053C). Round 45 read the side from the
  drawn flip, so on the frame of their own turn it probed the side they were turning toward (nothing there), and
  `face player` / chase then turned them back every frame (the walk fields with them: its timer lost 5.0 a frame).
  Now the side is the class's walk (`ExeHost::walk_side`: the sign of a SIGN field of its turn in its states, the
  axe knight's +0xF3C0, fm68's vx, buer's +0xF3BC, when its own turn code is in use; else the drawn side), in
  `note_own` and in the block's end checks. A move the block refuses keeps the class's own vx unless that too goes
  the blocked way (then 0): fm68 draws vx 0 as left (0x822DF7B4..0x822DF7C4: flip 2 only for vx > 0.0), so the old
  vx 0 ended a block on its right at once. fm68's own probe (`sub_822E18E0`) looks 8.0 px (0x821C0328) past its
  frame's hitbox edge, the engine's 2 px past its wall points (its activation takes them from its box,
  0x822DF5D0..0x822DF610), so at the moment of its turn the engine did not see the wall and it ground closer until
  touching. (Round 46 copied that reach into the engine's probes; round 47 replaced the copy, below.) Checked with
  game-order models of both classes (bcx_harness MAX1 / 1b / 2 / 4, REVIEW44HIGH 1 / 2, R45 6, REVIEW43MAX B, R46
  1-4); **not yet in the game** (owed: the axe knight at a ledge, fm68 at a wall).
  **Round 47 (review round 45): the classes' own checks, not copies of their reach** (the user's rule: the game's
  functions every time, ours only as a last resort). Round 46's copy was wrong for the axe knight: its check
  (`sub_822F4EA8`) sweeps 15.0 px (0x821C4528) from its first sprite's world position, not 2 px past its body, so the
  engine's 2 px probe missed the wall it turned at and `face player` turned it back (MAJOR 1); and fm68's copy asked a
  ledge as the engine does (a floor within 16 px is no ledge) where fm68's own check turns at an empty cell 8 px under
  its box (a one-tile step: H2). Now `note_own` asks the class's own function on the side it turned away from
  (`ExeHost::own_check_at`, `Services::own_check`, the proxy's `kOwnCheck`): fm68's `sub_822E18E0` reads its side from
  vx's sign (it answers 1 for a wall or ledge), the axe knight's `sub_822F4EA8` from +0xF3C0's (it answers 1 when it
  can go on: no wall within 15 px along that side, the start not in a floor, and a floor cell (mask 3, or 0x103 while
  +0xF3E9 is clear) 25..30 px under a point 2.0 px ahead). That field is given the side asked for the call (its size
  kept, 1.0 when 0) and put back bit for bit after it, through the borrowed-frame guest call with its stack-room check.
  **The audit** (round 47, the whole call tree, static, VMX128 decoded): every store of both goes to their own or their
  callers' stack frames (their out pairs and boxes, `sub_823C37D0`'s cast struct in `sub_8224E7C0`'s / `sub_8224EAF8`'s
  frame), when (checked per call) the object's +0x119 is 0 (`sub_82242798`, under `sub_822400E0`'s index check
  `sub_82240C18`, writes +0x119 and calls `sub_82591728` only while it is set) and the first sprite's vt+0x3C is
  `sub_8223F8E0` (two stores into its out pair) and, for fm68, its vt+0xE4 `sub_8225D078` (its calls and its four
  stores into the out box); `sub_823C2D80`'s two stores are behind null checks of the out pointers it is given as 0.
  One exception, put back: fm68's `sub_823D4098` (the first sprite's frame) clamps the sprite's animation time (inner
  +0x14, +0x68: stw 0x823D4230, stfs 0x823D424C) when it ran past the animation's end, as the class's own call each
  frame would; `own_check_at` puts both back (only when changed). No allocator, lock or system call; the stage pointer
  0x8291D918 and two constants are read. The words (the proxy's `kOwnPos` 13, `kOwnFm68` 40, `kOwnAxe` 61, round 48's `kOwnEvil` 53 and `kOwnBox` 32, round 49's `kOwnEvil` 57 (evil's `li r5,0` before its four wall queries, 0x822DEBB8 / 0x822DEBE0 / 0x822DEC58 / 0x822DEC8C), `kOwnBox` 35 (`sub_8225D078`'s vt+0x3C load 0x8225D0D4 and its calls of `sub_823D3700` at 0x8225D118 / `sub_823D34E0` at 0x8225D138) and `kOwnDisk` 65: their call
  sites, the loads their side and answer come from, each callee's calls and stores the audit relied on, the
  constants 8.0 / 2.0 / 25.0 / 15.0 / ±1.0 / 0.0) are checked at the first stage, fail closed: a class whose words
  differ (or a shared word) has no own check and its turns are seen with the engine's probes (`wall_ahead` /
  `ledge_ahead`), the last resort. `own_wall_at` / `own_ledge_at`, `kReach` and `Services::own_reach` are gone.
  `note_own` runs only for the classes whose own wall / ledge turns write a side field, with collision of their own
  (`ClassInfo::own_turns`, the proxy's `kOwnTurn`: fm68 vx, the axe knight +0xF3C0, evil +0xF3C8, buer +0xF3BC): not
  halfh, whose turn is its timer +0xF598 running out (0x82323DB8..0x82323E44), nor succ, whose +0xF40C follows its
  own face flips toward its target; their side fields are not wall turns. The Enemy Maker's AI note and the AI check
  say the block only for those four (`enemyai.BASE_GAME_OWN_TURN`, a mirror the base-clone tests compare with
  `kOwnTurn`; the warning names the class by its shown name, and counts `move fly toward`). Turns made through the
  face helper (succ's wall turn at 0x82356E6C) write no side field and are not seen: the helper also serves the
  classes' turns toward their target, so a turn through it is not a wall turn by itself.
  **evil** (round 47, MAXR45 5): its state-1 wall bounce (`sub_822DD730`, its check `sub_822DEA40` at its box's edge on
  +0xF3C8's side, then vx and +0xF3C8 times -1, 0x822DD770..0x822DD7EC, and +0xF3E0 += 0.75) draws nothing: its walk
  side in state 1 is +0xF3C8's sign (`ClassInfo::walk_off`, its state +0xF3A4 from its think's switch
  0x822DD1D8..0x822DD1E8, the sites in its `kTurn` entry), so `note_own` sees the bounce and the block holds a chase
  back. Round 48 (review round 46, MAJOR 2): its own check `sub_822DEA40` is in `kOwnCheck` (`OWN_EVIL`): the first
  sprite's frame and world position, +0xF3C8's sign (< 0.0 left, 0x822DEAA8..0x822DEAE0), the frame's hitbox through
  the sprite's vt+0xE4, its left (+0x70) or right (+0x78) edge, 6.0 (0x821BD5BC) inside the box's top and bottom, the
  wall query on that side (`sub_823C2468` / `sub_823C2720`, each only with the stage pointer set) at the top and then
  the bottom: 1 = a wall, never a ledge. The reviewer's whole-tree audit (`audit.py 822DEA40`, rerun in round 48) found
  the same write set as fm68's check: its stack frames, the +0x119 path under the sprite position (refused per call),
  `sub_823D4098`'s animation time clamp (put back) and the wall queries' out pointer passed as 0 (their stores are
  behind its null test); 0x490 bytes of stack at most, nothing written above the caller's r1. `note_own` asks it (the
  bounce seen at its real reach), and `wall_ahead` asks it in place of the fixed probe, as evil has no wall points:
  so the AI's moves stop at a wall at its box's edge (`ExeHost::feet_only`) and patrol turns there. `set_facing` /
  `walk_agrees` read its walk field: after its bounce (drawn facing the wall, +0xF3C8 and vx going away) a `turn` or
  `face` toward the wall turns the walk back as the bounce does (+0xF3C8 and vx negated, `side_stores`' NEG on the
  walk field: made to agree with the side asked whether or not the drawn side changed; it used to do nothing, and a
  `face` away negated the walk into the wall). **The frame's hitbox** (round 48, minor): `sub_8225D078` returns 0 and
  writes no box when the frame has none (`sub_8225B9F0`'s count not above the index 0, 0x8225D0A8..0x8225D0BC), and
  fm68's and evil's checks read the box all the same (stack slots never set): `own_check_at` asks the frame
  (`sub_823D4098` on the sprite's animation +8, as the checks do) and its count (`sub_8225B9F0`, a leaf that only reads)
  first, through the borrowed-frame call, and on a frame with no hitbox does not ask the check (the engine's probes
  then). Their words are `kOwnBox` (with `sub_8225D078`'s count test and stores), checked with fm68's and evil's: any
  not as known, neither has an own check (the axe knight's reads no box). Round 49 (review round 47, minor): the inner
  object is checked readable to +0xB8 before those calls (`kInnerBox`: `sub_823D4098` reads +0xAC..+0xB7,
  `sub_823D3700` under `sub_8225D078` +0x74 / +0x76; `kInnerMin` 0x70 covered only the sprite's own reads).
  **evil's state 1 is airborne** (round 49, review round 47 MAJOR 2): it is a hop, then a float (`sub_822DD280` case 1,
  0x822DD538..0x822DD668: +0xF3E0 = 1.5 + a random 0..0.7, (vx, vy) = normalize(+0xF3C8, -3.0) × 90 = (±28.5, -85.4),
  +0xF3C8 normalised to ±1.0, gravity on; `sub_822DD730` asks its check first every frame, then its substate: 0 rises
  until vy >= 0, then vy 0 and gravity off (stb 0 to +0x11D at 0x822DD9D4), 1 floats about 7 px over the floor until
  +0xF3E0 runs out, gravity on, 2 falls until `sub_82240348` says it landed, velocity 0, 3 waits for the landing
  animation), so its wall bounces are airborne. Round 48's airborne gating (below) made the engine ignore them: no block,
  the chase refused at the wall, `move forward` pressed into it. Its check has no ledge probe (walls only), so it never
  turns its walk by itself in the air: it is exempt (`ClassInfo::own_wall_only`, the proxy's `kOwnWallOnly`, only evil;
  `ExeHost::air_gate` is `air_now()` but for it): `note_own`, `walk_side`, `walk_agrees`, `own_block` and `keep_hold`
  read it in the air as on the ground. In game order (bcx R47MAX 1a) the block holds 214 frames after its one bounce and
  it floats away from the wall (no second bounce, never refused at the wall); `move forward` follows its bounce
  (R47MAX 2a). While the block holds, a turn toward the wall does not turn its walk back toward it (`walk_agrees` and
  `side_stores` with `ExeHost::block_holds`; it bounced again at its landing so). The Enemy Maker's note for Malachi
  speaks of walls only (`enemyai.BASE_GAME_OWN_TURN_WALLS`).
  **Disc Armor's own check** (round 49, minor): `sub_822DC6A8` (its walk `sub_822DB318` calls it at 0x822DB448 and turns
  when it answers 1: the flip toggled, vx negated) is shaped like evil's for its wall part: the first sprite's frame,
  world position and frame hitbox (vt+0xE4); its side from its state +0xF3A4 (state 1 the first sprite's flip, left when
  0; state 2 left when the flip is not 0; else vx, right when > 0.0); one wall query at its box's edge on that side 40 px
  (0x821F8910) above the world y (r5 0); but when that finds nothing it asks the cell query at its x, 7, 14 and 21 px
  under that y (0x821F8B80, 0x821D87BC) and answers 1 when all three are empty: no floor under it, so it answers 1 in the
  air. It is in `kOwnCheck` (`OWN_DISC`, `kOwnDisk` 65 words, the audit `audit.py 822DC6A8` with its vt+0xE4 / vt+0x74 /
  vt+0x3C calls resolved: the same write set as evil's, plus the floor query `sub_823C2D80` with a null out pointer;
  0x590 bytes of stack at most) and its `wall_ahead` asks it while it stands (the side given through the field it reads,
  the sprite flip or vx, put back bit for bit), in the air the fixed probe. Disc Armor's turns write no side field, so
  it is not in `kOwnTurn` and has no block. The feet-only warning (a probe stops its moves) is no longer said for it.
  **Side-relative actions** (round 47, H1): `move forward`, patrol's start side, `shoot`, `turn` and the
  `facing_player` / `wall_ahead` / `ledge_ahead` sensors go by `ExeHost::ahead()` (the AI's own side for boosk / ent,
  else `walk_side()`), not the drawn flip: fm68 and the axe knight draw their own turn a frame late, so `move forward`
  wrote vx from the old side and ground fm68 into the wall (254 hits in H1).
  **Airborne** (round 48, review round 46 MAJOR 1): the axe knight's state 1 calls its check every frame
  (0x822F36BC..0x822F36C0) and so does fm68's state 1 (0x822E04F8; its state 0 has an airborne guard, 0x822E0078),
  neither testing for the air; in the air their ledge probe finds no floor, so the class turns its walk field
  (+0xF3C0 / vx) every airborne frame. `note_own` took each for a wall turn and set the block on alternate sides, so
  `toward` was held back every other frame (the Brute's hop at half speed, fm68 making no progress in the air) and
  `ahead()` followed the flip (`move forward` moved 0 px in the air; shots and sensors swapped sides). Now, while
  airborne (`ExeHost::air_now`: collision on and `sub_82240348` answering airborne, the query the classes' own thinks
  ask): `note_own` notes nothing on those frames, `own_block` holds the block unchanged (round 49, below),
  `walk_side()` / `ahead()` are the drawn side (the axe knight's preamble takes vx from +0xF3C0 only on the ground; in the air it
  stores 0.0, 0x821F8AD0 at 0x822F346C, so the walk field says nothing of where it goes) and `walk_agrees` holds. The
  AI's own `jump` ends the block (`ExeHost::jump`: the jump is the way past). In game order (bcx R46MAX 1 / 3, HIGH46)
  the Brute preset on the axe knight and fm68 now moves in the air exactly as a control in which the class's check is
  not asked airborne, clears a 2-tile wall and a step, and the hop state's jump frame ends the block (take-offs
  blocked 0, airborne frames blocked 0). **Left as the game has it**: the class's own airborne turns themselves (its
  code, not the AI's): the axe knight's turn timer +0xF3FC loses 5.0 at each (0x822F3780..0x822F3784: about 200 over a 40-frame
  hop, so its timer turn, +0xF3FC > 5.0, comes that much later after a jump), and it lands walking whichever side the
  last airborne flip left in +0xF3C0 (the next AI turn puts it back). The airborne fix stops the AI from reacting to
  them, not the class from making them: an AI `jump` beside its own AI still causes them.
  **Airborne, round 49** (review round 47): (MAJOR 3) `own_block` returned false in the air, so chase and `face` turned
  the class toward the wall in the air, rewriting its walk, and the block ended at the landing (the axe knight paced at a
  2 px step down, R47MAX 4). Now while airborne the block holds and nothing ends it there (`if (air_gate()) return d ==
  own_away`): chase and face never turn it toward the wall in the air; the end conditions are looked at again once it
  stands (bcx R47MAX 4a: one visit to the wall, flat floor or step; MED47). (MAJOR 1) `keep_hold` ended the AI's held
  side on the first airborne frame of a hop, as the class's check flipped its walk field (R47H 3): while airborne a side
  field it changed does not end the hold (a state change still does), and on landing `set_facing(hold)` turns its walk
  back (R47H 3: the hold kept through 7 hops, never walking left on the ground). (Minor) a turn of its own on an
  airborne frame was missed: the side fields it changed in the air are kept (`Enemy::own_air`, odd / even per field) and
  looked at on landing; one left on another side than it took off with, at a wall or ledge on the side it turned away
  from (its own check), is its own turn (R47MAX 5a, R49 5; two flips are none).
  **The kOwnTurn limitation** (round 48, documented, not implemented): only fm68, the axe knight, evil and buer have
  their own wall / ledge turns watched (`kOwnTurn`). Other classes have wall / ledge check functions of their own
  (round 48's scan of the classes' code for functions calling a wall query, `sub_823C2468` / `sub_823C2720` /
  `sub_8224EAF8`, beside a floor or cell query), candidates for the same treatment (an own check in `kOwnCheck` after
  an audit, the side field their turn writes): dula00 `sub_82308F38`, matan0 `sub_82330B90`, mimi00 `sub_823365C0`,
  minoHD `sub_8233AF50` (each a sweep with `sub_8224EAF8` and the ledge probe `sub_8224E7C0`, as the axe knight's),
  disk00 `sub_822DC6A8` (round 49: in `kOwnCheck` for its `wall_ahead`, above), majo `sub_822E9158` and succ
  `sub_82358F10` (wall queries and the cell / floor query), snip0 `sub_822E4F48` (both wall queries at its position and
  24 px up (0x821CBA90); it also flips its first sprite through vt+0x70 and answers 1 then, so it is a turn, not a
  read-only check; round 49: as snip0 has feet points only, the AI's moves stop where the fixed probe 10 px ahead
  (`kWallX`) finds a wall, so its own turn, which needs a wall at its own position, never comes while the AI moves it:
  documented, and the Enemy Maker's feet-only warning for Lerajie says its own turn at the wall is lost), cyupa `sub_823004C0` and grasha `sub_82322E38` (sweeps
  only), x1dr01 `sub_8227C928` / `sub_822808F8`, and the zombie's think `sub_8236E9E0` (its wall / ledge turn
  inline). boosk's `sub_822F7968` / `sub_822FA258` belong to its crawl (never turned: `no_turn`).
  **`wall_ahead` keeps its plain meaning** (round 47, MAJOR 2): round 44 made it also say the wall the class turned
  away from while the block held a move back (`own_wall_seen`); with "wall_ahead: turn" (the commonest reaction) that
  made the axe knight turn back and forth and fm68 stand stuck (MAXR45 4a-4e). Gone: `wall_ahead` is the probe on the
  side it goes. The Brute preset, which hopped on that, now faces the player as it chases and hops at a wall ahead
  or when that facing did not take (`facing_player` 0 while chasing: its own turn held it back), and waits with no
  player alive.
  - **At a ledge (a choice, may be revisited):** with the player below beyond a ledge the class's own code turned
    at, the clone does not follow: `face player` leaves it facing away and chase keeps its own walk away from the
    ledge (it stands where its own code stops it), until its AI state changes, the player comes back on its side of
    that point, or the player crosses over. Chase never drops off a ledge the class's own code turned at. The Enemy
    Maker says so in the AI note and the AI check (`enemyai.basegame_warnings`, mode "extend", a class with
    collision, `face player` / `face away` / `move toward / away / home`).
  - (Round 46 had `wall_ahead` also say the wall the block held a move back from; round 47 took that back: see
    above. The Brute preset hops when facing the player did not take instead; its hop state ends the block, a new
    AI state);
- the class's own shots and attacks fired in its think use the side it then has: with its walk set it is the AI's
  side; a class that faces its target to attack (the axe knight's state 2) attacks toward its target and the hold has
  ended;
- (round 47, seen in game) **a jump beside the class's own AI with its own airborne gravity**: the axe knight's
  preamble (every state, before its switch) asks `sub_82240348(obj, -1, 0)` (0x822F335C / 0x822F3364: +294 while its
  collision is on) and while airborne adds dt × 500.0 (0x821E0180, 499.99997 as stored; fmuls 0x822F3448) to vy
  (std 0x822F34A4), on top of the collision's own 600 px/s² and t² term, so `jump 48` rose about 29-32 px and the
  Brute could not clear a 2-tile wall. Its think runs before the collision that sets +294, so the add starts on the
  second airborne frame. The jump solver takes that extra (`hodgame::jump_speed`'s `extra`, `Services::air_g`, the
  proxy's `kAirG`: the constant's bits and the add's ten words, checked; any not as known, none) in mode 1; in mode 2
  the preamble's velocity part does not run (its think does not), so nothing is added. The scan of the 43 thinks
  (and their direct callees) for an add after an airborne query found three more, **applied in round 49** (the user's
  go-ahead, after reading each): every airborne frame, in every state, vy += g × dt (vaddfp128 onto vy alone), before
  the collision, as the axe knight's: minoHD 50.0 (0x821C4524, at the top of its think: `sub_82240348(obj, 1, 0)` at
  0x82337A24, f1 = dt untouched by it with collision on, fmuls 0x82337A40, std 0x82337AEC), succ 240.0 (0x82103B5C, at
  the end of its think, which every state reaches: 0x82358074..0x82358134, f28 = dt from 0x82356B00), mimi00 300.0
  (0x821D9470, at the end of its think, every state branching to 0x82336404: 0x82336410..0x8233648C, f31 = dt). Each in
  `kAirG` with its constant's bits and eleven words (fail closed). In game order `jump 48` in mode 1 now rises 48 px
  on each (without it 44.8 / 36.0 / 33.9 px: bcx R49 4). **Unclear, not applied**: mimi00's airborne block also stores
  vx = the first float of the vector at 0x821F8AD0 (5.4978, lvx128 from r25 at 0x82336448), not its own vx: a sideways
  drift of about 5.5 px/s the jump solver does not use (the AI's move writes vx after its think);
- (round 47, a remaining hand-written piece) the wall loop's slope rule: `hodgame::slope` holds the values of the
  slope sets `sub_82245998` / `sub_82245A80` (leaves the proxy word-checks at their heads) plus 0x45 / 0x47, instead
  of calling them per cell; calling them word-checked from the probes (several per probe, both engines) is left for
  later, per the user's rule (ours only as a last resort).

**The four "only my AI" classes** (state = obj+0xF3A4; "box" = the attack/touch box their vt+156 makes):

| Class | Activation (vt+104) | Animations in its code (loop flag) | Attack box (vt+156) | Mode 2 |
| --- | --- | --- | --- | --- |
| zombi (Zombie) | `8236E790`: hides its sprite, box from its sprite (`82243B08(obj, 8)`), state 4 with a random 1-20 timer (underground) | think `8236E9E0`: state 0 shows the sprite and plays **0** (one-shot, forced: rising), state 1 plays **1** (loop: walking) once 0 ended, state 2 plays **2** (one-shot: sinking) and goes to 3 | `823700F0`: the first sprite's frame hitboxes, except in states 2 and 3 | state stays 4 (box on); **its body is shown once after the activation** (else it would stay invisible: phase 1 missed this; phase 1 also said state 0); `anim 0` raises it, `anim 1` walks |
| ya_skl (Skeleton) | `8236CE48`: hides its second sprite list (+0xF8, the airborne sprite), box from its sprite, plays **2** (loop) | think `8236D278`: **0** (loop), **2** (loop) on landing (state 4 = airborne: main sprite hidden, the airborne one shown); helper `8236E140`: **2**, **1** (loop) | none of its own: the base `82245AF8`, every visible sprite's frame hitboxes, no state | visible from the start; the airborne sprite swap does not happen (its think does it) |
| axe_am (Axe Knight) | `822F28D8`: feet and wall points, +293 | think `822F32D8`: **0** (loop), **1**, **2**, **4** (one-shots, forced), **5** (loop), **8** (loop, forced); a start time of its own (obj+0xF3F8) | `822F6010`: each visible sprite's frame hitboxes | visible; collides |
| armc02 (Bat) | `822C7FE0`: no collision of its own | think `822C85C0`: state 0 → 1; state 1 hangs on **0** (loop) and plays **1** (loop) when it takes off (→ state 2); **2** (loop) in flight | `822C9138`: none while its sprite's alpha byte (vt+0x90 +3) is below 127.5; in state 3 the base's frame hitboxes; otherwise a fixed box around its position | state stays 0: the fixed box (hurts by touch) [alpha at start: game]; no collision, walls do nothing |

The loop flags are the proxy's `kReplace` table (`anim N` uses them; animations not played by the class's code keep
the sprite's setting). The class's own shots (below) are not part of mode 2.

### 4.6 How base-game enemies fire (read for phase 2; not used by the engine)

- Base-game classes **do not** use the request vector or `sub_82487EF8`: each creates its own projectile class
  directly, from its vt+108 (round 50: not an attack virtual its think calls, but the second per-frame update the base
  update `sub_82241300` calls; its think opens a gate that it reads every frame: §4.8): the Axe Knight `822F3030` → `822F6DE0` →
  `sub_825FC4B0(heap, 0x1B4)` + `sub_82498EA8(shot, owner handle, …)` (the axe); the Skeleton `8236D030` →
  `sub_825FC4B0` + `sub_8249DC40(shot, owner handle, …)` (the bone). Each preloads its projectile's sprites in its
  constructor: the Axe Knight `822F2598` → `sub_82498E08` (two `sub_82486F58` resource loads), the Skeleton
  `8236CBC0` → `sub_82486F58` at 0x8236CD00. `sub_82486F58(path, flag)` looks the resource up by the path's hash and
  loads it only when absent.
- `sub_82487EF8(type, id, owner, &pos, dir, arg, 0, 0)` (used by the DLC drain for requests with +48 ≠ 0 and by player
  code) first tries the exe's **built-in** shots, a switch on type 0..11 (byte table 0x821DF2D0): type 0 →
  `82488AE8`, 1 (id ≤ 11) → `82488250`, 2 → `824886C0`, 3 → `824893A8`, 4 (id ≤ 24) → `824899F8`, 6 (id 0..2) →
  `82542440` / `825405D8` / `82543880`, 7 → `82488560`, 8 (id ≤ 22) → `82489490`, 9 (id ≤ 8) → `82488880`, 10 →
  `8248A0E0`, 11 (id 0 only) → `8248D7C0`; 5, and anything they do not make, falls back to the DLC registry
  (`sub_8248E1C8`, position, direction and argument only: no velocity or attack). The bone's class is reached from
  `8248D7C0` (type 11, id 0) and `82488AE8` → `8248BBE0` (type 0); the axe's from `82488250` → `8248B820` (type 1)
  [seen callers; the ids not traced].
- `sub_8248A690(type, id)` is the matching **preload**: the same type switch (byte table 0x821DF120) to per-type
  preloaders (`8248AAB8`, `8248A828`, … the axe's `82498E08` among their callees), else the registry's
  (`sub_8248D998`). The DLC stand-in drains its queue through it once at construction (0x82250F80).
- So a built-in projectile needs its preload before it is made, and it takes no velocity (each moves by its own code
  from `dir` and `arg`). The engine does not offer them: `shoot` keeps to `SHOTS` (DLC shots, full path above), which
  load and preload themselves. Offering the base game's own projectiles (the bone, the axe) would need, per shot, its
  (type, id), its preload at the clone's construction (the factory thunk, as the classes do in their constructors)
  and a game test; left for later.

### 4.7 To check in the game (owed)

The list is in the side session's `owed-game-tests.md` (base-game clones phases 1 and 2).

### 4.8 `attack own`: a base-game class's own attack (engine 2, 2026-11-15; round 51 fixes) [seen; the Skeleton checked in the game, the rest owed]

`attack own` / `attack own N` (N 1..4, 1 when left out) makes an enemy made from a base-game class use **its class's own
attack**, so the real projectile comes out: the Skeleton's bone, the Axe Knight's axe, the Skeleton Gunman's bullet and
so on. Bytecode: `ATTACK_OWN n` (one operand byte), counted by the shot caps as a `shoot` is (3 a frame, 8 a second).
The reference VM and `hodai_vm.h` agree (`tools/enemyai/vm_test.py`, program `attackown`). The VM counts the call
before the host is asked, so a call the engine refuses (one already under way, airborne, ...) still uses up a shot:
`attack own` every frame lets the next attack wait for the second's window. Counting only accepted calls would need
the host to answer back, an edit of `hodai_vm.h`, which is part of the DLC engine's source hash (every DLC module would
be rebuilt for a change it never runs): documented instead (round 51). Its comment above `enum Op` says "engine 3";
the engine number is 2 (`kEngine`, `EXE_ENGINE`, below): the comment is left as it is for the same reason.

**Where a class makes its projectile.** In its vt+108 (slot 27). The only caller is the base update `sub_82241300`
(vt+20, the same in all 43 classes): after vt+116 (the step) it calls `vt+0x6C(obj, f1 = dt)` while +0x117 is set
(0x8224176C..0x82241784). The think (vt+112) runs from vt+28 (`sub_822417E0`, also gated by +0x117). So vt+108 is a
second per-frame update, and most classes make their projectile there, behind a **gate** their think opens and vt+108
reads every frame:
- a fire-request byte: the think sets it, vt+108 clears it, allocates (`sub_825FC4B0(heap 0x828F5778+0x2C, size)`) and
  calls the projectile's constructor;
- its state with its animation's frame and a once-flag, checked in vt+108 itself (the Skeleton, the Axe Knight, the
  Amalaric Sniper).

A clone keeps its class's vt+108 in both modes (the copied vtable replaces only +8 and +112). The engine opens the same
gate, writing only the clone's own gate fields, and plays the attack's animation through the class's own
`sub_8225CEC0` where the class's own code does; the game's own code makes the projectile, with its own constructor,
allocator, timing and placement. `sub_8225CEC0` zeroes the animation's frame counter (inner +0x14, 0x8225CF30), so a
frame gate counts from the engine's call. No helper function is called (the Axe Knight's `sub_822F6DE0` was not
audited: its audit did not finish; the gate route needs none).

**Per class (the proxy's `kAttack`; `enemyai.ATTACK_OWN` says the same, a test compares them).** Mode 1 is "beside its
own AI", mode 2 "instead of it". "Its entry" means the stores its own think makes when it starts that attack, in the
states named; the engine makes them only from those states, so it never cuts the class's own attack, hurt or death.

| Class | Gate in its vt+108 | Mode 1 (from its states) | Mode 2 |
| --- | --- | --- | --- |
| Skeleton `ya_skl` (bone `sub_8249DC40`, 0x194) | `sub_8236D030`: state +0xF3A4 3, frame > 30, flag +0xF3B9 clear | faces its target (`sub_82242A88` 0x8236E2F4), anim 1 (loop), flag clear, timer +0xF3B0 0.0, state 3; from 2 (its walk); stands | anim 1, flag clear, state 3; its state put back once anim 1's first run ended (+0x49) |
| Axe Knight `axe_am`, its three throws (axes via `sub_822F6DE0` -> `sub_82498EA8`) | `sub_822F3030`: state 3, flag +0xF3EA clear, by sub +0xF3D4: 1 frame >= 0x2B (kind 2); 2 frame >= 0x14 (kind 1, straight at +-150 px/s); 3 frame >= 0x14 (kind 0, a lob at (+-70, -200)); sub 1's axe flies straight at +-150 px/s too, from lower down (y +10 against sub 2's -16) | `attack own N` = sub N, what its sub-state 0 does when its roll picks that throw (roll 0: anim 1, sub 1; roll 1: anim 2, sub 2; roll 2: anim 2, sub 3; 0x822F40A8..0x822F4190), with state 2's entry stores: its anim (once), faces its target, flag clear, +0xF3F8 0.0, +0xF41C 0 (its cycle count, 0x822F3AA8), +0xF400 0.0 (its speed at that cycle end, 0x822F3B10), sub N, state 3; from 1 / 2; stands | its anim (once), flag clear, sub N, state 3; put back at the anim's end (one axe) |
| Skeleton Gunman `fu_sg` (`sub_824EF958`, 0x180) | `sub_822E2768`: request +0xF3BD | the request byte (its animation stays its own) | - |
| Merman `fm68` (`sub_824F6388`, 0x19C) | `sub_822DF678`: request +0xF3FC | its "next state" +0xF3A8 = 2 (table 0x821DEF00: 2 stops it and plays anim 1, waits for its key 12, about 111 frames; 3 sets the request and BACKS IT OFF at 100 px/s for 0.8 s; 4 anim 2); from 0 / 1 | - |
| Malachi `evil` (`sub_824C85C0`) | `sub_822DD060`: request +0xF408 | next state +0xF3A8 = 3 (its spell, released on its own timer about 52 frames in); from 0; stands (its state 0's entry zeroed vx, 0x822DD694; state 3 writes none) | - |
| Nova Skeleton `YA_SK7` (factory `sub_8250C098`) | `sub_822EA730`: request +0xF494 | the request byte | - |
| Man-eating Plant `syoku` (`sub_824FA768`, 0x190) | `sub_8235A6A0`: request +0xF3F5 | the request byte (counts toward its own volley of three) | - |
| Frozen Shade `oferia` (`sub_824CFBA0`, 0x188) | `sub_82340788`: state 3 + request +0xF599 | request cleared, sub +0xF568 0, state 3 (no animation: it slows, fires 3-22 frames in, rests 5 s); from 1 (2 is its turn); stands | - |
| Harpy `harpy` (3 × `sub_824D6D88`) | `sub_822D3090`: state 5 + request +0xF3DD | request cleared, sub +0xF3A8 0, state 5 (its approach and wind-up, the feathers 124-245 frames in); from 2 (not its wander, 1) | - |
| Amalaric Sniper `amala` (`sub_82497A20`, 0x1A8) | `sub_822ED590`: state 8, +0xF7E4 0, frame > 0x34, flag +0xF825 clear | anim 2 (loop), flag clear, stand timer +0xF7F0 0.0, +0xF7EC 0.0, +0xF7E4 0, state 8; from 5; stands (states 5 / 8 write no velocity); no airborne refusal (no collision) | - |
| Moldy Corpse `matan0` (gas `sub_824DAC28`, 0x1AC) | `sub_8232EBD0`: state 6 + request +0xF4FC | request cleared, timers +0xF4E4 / +0xF4E0 0.0, sub +0xF4D8 0, state 6 (anim 7, the gas past frame 10); from 4 | - |
| Imp `imp` (`sub_824DE900`, 0x1BC) | `sub_8232A8E8`: state +0xF3B0 7 + request +0xF44F | request cleared, its timer +0xF41C 0.0 (zeroed after its picker, 0x8232BD88), sub +0xF3BC 0, state 7 (what its picker `sub_8232D668` writes); from 4 | - |

Mode 2 exists only for the replace classes with a projectile (the Skeleton, the Axe Knight); the others work beside
their own AI. Not supported (the AI check refuses `attack own` with "this enemy has no attack of its own the AI can
start"): the 16 touch-only classes (zombi, armc02, halfh, nirus, sf_bor, sf_une, pros, sakyu, ent, eye, fu_he, buer,
troop, mimi00, wdrag, spec00: "it hurts by touch"); and for now the classes whose projectile hangs on a model, a linked
object, a pool or a think-only timer (majo, maze, minoHD, cyupa, disk00, snip0, grasha, boosk, frank, dula00, final,
frdm, thdm, sedm, succ). DLC bases refuse it too (their own attacks are in their modules); the DLC engine's `Host`
keeps the VM's default `attack_own`, which does nothing, so DLC modules change only by their source hash.

**The engine (`hodai_exe.h ExeHost::attack_own`, `attack_track`, `atk_holds`).**
- Refused (nothing written or played, the AI goes on) when: the clone is not activated (+278) or dying (+466), +0x117 is
  0 (its vt+108 would not run: a request would wait and fire later), its first sprite or that sprite's inner object
  can't be read (vt+108 reads them unchecked: the Skeleton's 0x8236D068), an attack own is still under way, the gate is
  already open (a request byte or "next state" not clear, its state already the attack's), it is airborne where the
  attack needs it standing (`air_refuse`: `on_ground()` says not standing, which is the game's `sub_82240348` with its
  collision on, and with its collision off "moving vertically, else no floor under its feet points", round 53, game
  item 142; "not standing" when it can't be asked: fail closed; or a `jump` in the same think or the last: the jump sets
  its speed before the game moves it, so on that frame and the next the game still says "standing"; game item 131
  started the Skeleton's throw so, mid-air, `Enemy::lift` round 52; a class without collision of its own, the hovering
  Sniper, is never airborne by it), in mode 1 its own state is not one it starts that attack from, or the animation
  call could not be made; and over the shot caps (the VM).
- Walls off (round 53): before, `air_refuse` asked the game's collision-off answer, the floor 1 px under the position:
  a Skeleton falling through a floor with walls off found one and threw (game item 142), and an Axe Knight standing on
  solid ground with walls off was always refused (its feet 24 px under its position). Now, with only its AI (mode 2),
  an Axe Knight with walls off on solid ground (gravity off, or the think it said `walls off`) can `attack own`;
  falling, never (game item 145, mode 2: passed). **Not beside its own AI** (mode 1, review round 51 and the round 53
  game test): its own think's preamble asks `sub_82240348(obj, -1, 0)` (0x822F335C), which with its collision off asks
  the floor 1 px over its position, inside its body: "airborne" on solid ground, so its preamble zeroes vx and adds
  vy += 500 · dt every frame (0x822F3434..0x822F346C). It sinks through the floor whatever the AI's gravity says (the
  game: y 711 to 9432), and `attack own` is refused since it moves vertically. The same holds for the other classes
  with an airborne gravity of their own (the proxy's `kAirG`): the Mimic asks 1 px over its position too, the
  Minotaur and Yorick (class `succ`) 1 px under it, inside their bodies (their positions sit above their feet), so each reads
  airborne on solid ground with walls off and adds its gravity (50 / 240 / 300 px/s²). Round 55 (review round 52):
  the Dead Warrior (halfh) adds 5.0 px/s to vy on every airborne frame, whatever the frame time (its think end, every
  state: `sub_82240348(obj, 1, 0)` at 0x823244A4, the vector of 5.0 at 0x821F8A10 added at 0x82324510, stored at
  0x82324550; about 300 px/s² at 60 frames a second), and its feet are 36 px under its position (its hitbox 0,
  -31..+37), so it sinks the same way; the Moldy Corpse adds the same (0x8232F894..0x8232F940) but its position is at
  its feet (its hitbox 0 ends at 0: feet points at -1), so the floor 1 px under its position is solid ground: it
  stands. The Enemy Maker's AI check warns when a script beside their own AI says `walls off`
  (`enemyai.BASE_GAME_OWN_AIR_GRAVITY`, the five that sink; `BASE_GAME_OWN_AIR_ADD`, all of `kAirG` with the Moldy
  Corpse, kept the same as `kAirG` by a test). Gravity off alone does not stop the sinking; with gravity off a move
  that sets vy every frame (`move stop`, `move hover`, `move home`, `move fly toward player`) holds it while it lasts,
  and the warning says so. Their jumps beside their own AI are solved with these adds (round 55: `hodgame::jump_speed`
  takes a per-frame `extra_f` beside the px/s² `extra`; the proxy's `kAirG` marks halfh and matan0 `per_frame`, and the
  Axe Knight's state 2, whose airborne branch adds 500 · dt again (0x822F3B60..0x822F3CCC: 1000 px/s² while it
  approaches; the state the jump starts in counts for the whole jump)). Before, their `jump 48` rose only about 34 / 35
  px.
- **Walls off beside its own AI: stuck states** (round 56, review round 53). The same collision-off answer (the floor
  1 px under the position, inside the body when the position sits above the feet) also traps classes whose own think
  changes state on it. The Skeleton's think start (0x8236D2E0..0x8236D3A4; every state but 5 and 6, its hurt and
  death) asks `sub_82240348(obj, 1, 0)`: airborne sets state 4 (+0xF3A4), hides its main sprite (vt+0x20 0) and shows
  its falling pose on the second; state 4 goes back to state 0 (animation 2) only when it reads standing. Its
  position is 19 px above its feet, so with walls off it stays in state 4 on solid ground: main sprite hidden, the
  falling pose shown, no walk or throw of its own (state 4 keeps the speed its walk set, so it glides in its falling
  pose unless the AI moves it), `attack own` refused (its throw starts only from its walk),
  and `anim` plays on the hidden main sprite (`enemyai.BASE_GAME_OWN_AIR_STUCK`). A scan of every class's think and
  the functions it reaches for calls of `sub_82240348` (r53rev_max\airq.py, r56\airdump.py and sw.py) found no
  other "airborne: fall state" preamble, but five classes with a state of their own that moves on only once they
  read standing, which with walls off never ends once their own AI goes there (`BASE_GAME_OWN_AIR_LANDING`): Glasya
  Labolas (its states 4 and 5, sub-state +0xF3D0: 1 reads airborne and goes to 2 at 0x82321830, 2 lands only on
  standing, 0x823217A4; feet about 5 px under its position), the Fleaman (0x8233E910 / 0x8233ECE0 / 0x8233F230 wait
  for standing before its state 4; about 10 px), the Cave Troll (0x822FE5FC in its state 2, 0x822FEDA0 in its state 5;
  about 16 px), Malachi (its state 1 sub-state 3, 0x822DD854: standing goes on to its landing; about 39 px) and the
  Merman (only its state 1 needs standing: its walk, `sub_822E0018`, counts its timers on to state 1 only while
  standing, 0x822E0078, so it walks for good; its state 6 comes from a water check, so it is stuck only on land; about
  26 px). The state numbers were corrected in review round 54: the round 53 scan (r56\sw.py) multiplied byte-offset
  jump tables by 4. Feet from their hitbox 0 bottoms (the Skeleton's own feet points agree). Not listed: Lerajie,
  Persephone and the Moldy Corpse (their positions are at their feet: they read standing), the five that sink (their
  own warning), the Peeping Eye and Buer (their airborne branches were not read as state changes), the Succubus (with
  walls off she never turns at walls or ledges by herself: her check `sub_8234B7D0` returns 0 while she reads
  airborne; a lost turn, not a stuck state; review round 54), and the classes without collision of their own. Read in the code, not seen in the game; owed
  game test. The Enemy Maker warns a "plus mine" script with `walls off` on each, with the hint to use walls off with
  only my AI where the class has that mode (the Skeleton).
- The Moldy Corpse with `walls off` (review round 53): its jump beside its own AI rises about 1-2 px short of the
  height asked (review round 53's run of the jump solver with its own per-frame add, 5.0 px/s on every airborne
  frame, and the collision-off airborne answer). Too small to warn about; said here only.
- `walls on` in mid-air (round 54, review round 51): +294 is written only by the collision (`sub_82243EA8`, run only
  while +293 is set, 0x82241984), so in the think whose `walls on` turns the collision back on it still holds what it
  was when walls went off ("standing"): `on_ground` read 1 there, `jump` and `attack own` passed and `ledge_ahead`
  misread. In that think the engine keeps the walls-off rule (moving vertically or its fall timer running: airborne;
  else its feet points' floor), noted by `walls()` (`ExeHost::coll0`); from the next think, the collision's own answer.
- `walls off` with the AI's own `gravity off` (round 54): since round 53 a class standing with walls off reads on the
  ground, so `jump` there would rise for ever (nothing brings it down: the engine's walls-off gravity needs gravity
  on). `jump` is refused then, as its rule says: a jump only where something brings it down again. The preview does
  the same.
- While it runs, a second one is refused and the AI's move and `jump` are held: in mode 2 it stands (a flyer hovers),
  in mode 1 its own think moves it through its attack (a request byte beside its own AI holds nothing). Where the
  class's attack states write no velocity and its own way in stood it still (`AttackOwn::still`: the Skeleton, the Axe
  Knight, Malachi, the Frozen Shade, the Sniper) the engine holds vx at 0 (and vy while its gravity is off): before
  round 51 the AI's last move carried them on, Malachi (feet only) through walls and its spell, the Sniper for ~142
  frames; else a feet-only class is still not carried into a wall it sees ahead. Mode 1: the AI's `anim` / `attack N`
  are ignored while the class is in a state (and sub-state) of its own AI whose code waits on its own animation, or
  moves on only at its animation's cycle ends (a **cycle state**), whoever began that state (`own_anim_busy`; round 55,
  review round 52 and game item 150: the masks are **per class** (`hodai_exe.h OwnWait`, the proxy's `kOwnWait`,
  `enemyai.OWN_WAITS`), not per `attack own` entry, since a class's own attacks wait whether or not our AI started them,
  and a request-byte class (the Nova Skeleton) has them too). Every state handler of the twelve classes with an entry was
  scanned for its reads of the first sprite's +0x49 (first run not over), +0x4A (cycle not over), its frame (inner
  +0x14) and its keys (`sub_823D4098`), each read in its context (a read that syncs a timer, a sound or a speed is no
  wait):
  - the Skeleton: state 3 on anim 1's first run (0x8236D6E4);
  - the Axe Knight: state 3 sub 1 on its throw's cycle end (0x822F3FDC; rounds 53-54 named 0x822F3E7C, which is subs
    2 / 3's), sub-state 5 (its lunge) on anim 4 (0x822F3DD8); state 4 (its charge) subs 1-3 (anim 8's three cycles
    0x822F46F4, the dash until anim 4 ends 0x822F46A4, anim 4 0x822F4518); cycle: state 2 (its approach) counts its
    walk's cycle ends (+0xF41C, 0x822F3848..0x822F3894) and attacks after 2-4 (0x822F3AA4);
  - the Merman: state 2 on key 12 of anim 1 (0x822E11F4: another animation froze it there; the game's run of its "its
    own AI" copy froze so at 24.1 s), state 4 on anim 2's first run (0x822E12AC);
  - Malachi (sub-state +0xF3AC): state 1 sub 3 (its landing) on its first run (0x822DD81C), state 2 (its melee,
    `sub_822DDCC8`) on anim 0's first run (0x822DDD70), state 3 subs 4 / 7 on theirs (0x822DDF20 / 0x822DDDF8; 5 / 6
    run on timers);
  - the Nova Skeleton (its state field +0xF444): states 4-6 (its beam) on first runs (0x822EAFEC, 0x822EB388,
    0x822EB3C4); cycle: states 1-3 act only at a cycle's end (0x822EAA54, 0x822EABF0, 0x822EADC8), so beside its own
    AI the AI's animations play on it only in its 1 s rest after each beam (state 7), which is not masked (review
    round 53; its start, state 0, lasts a single think: review round 54);
  - the Frozen Shade (sub-state +0xF568): state 2 (its turn) on anim 4's cycle end (0x82341794), state 4 (its dash)
    sub 1 on frame 187 of anim 1 (0x82341500: another animation freezes it there) and sub 4 on a cycle end
    (0x823414BC); cycle: state 1 (its float) picks its attack at a cycle's end (0x82341E80). Its state 3 (the shot and
    the 5 s rest) waits on nothing drawn;
  - the Harpy: cycle: state 2 picks its attack at a cycle's end (0x822D4C40); its feather volley (state 5) waits on
    nothing drawn;
  - the Sniper (sub-state +0xF7E4): state 8 sub 0 on anim 2's cycle end (0x822F0644), state 9 sub 2 on anim 5's (its
    vt+108, 0x822EDE90); cycle: states 3, 4, 5 (its aim) and 7 (0x822EEC64, 0x822EF48C, 0x822EF730 / 0x822EF9BC,
    0x822F007C);
  - the Moldy Corpse (sub-state +0xF4D8): state 2 (rising) on cycle ends (0x8232EF38..0x8232F07C), state 5 (its turn)
    on one (0x8232F590), state 6 sub 1 on frame 10 of anim 7 (0x8232F678, a freeze) and sub 3 on its cycle end
    (0x8232F618; subs 0 / 2 pass at once); cycle: state 3 (0x8232F154);
  - the Skeleton Gunman, the Man-eating Plant (its states are function pointers; its frame reads are vtable calls) and
    the Imp read none of them: no mask.
  **Cycle states** (round 55): restarting the animation before a cycle ends keeps its cycle-end flag set (SetAnimation
  writes +0x4A = 1), so an animation the AI plays again and again more often than once a cycle keeps the class in that
  state for good: the game's Axe Knight with `every 0.5: anim 0` restarted its 68-frame walk every 30 frames and sat
  in state 2 for 54 s (item 150). Two fixes, both as the game: the animation it is already playing is not started
  over (`anim` asks SetAnimation with **force 0**, in both modes, as the game's own code asks for its repeats: `sub_8225CEC0` returns
  at 0x8225CED4..0x8225CEF0 when the animation is the same, force is 0 and it loops (+0x48) or its first run is not
  over (+0x49); a one-shot that ended plays again; `attack N` stays forced so it always starts its one-shot; the
  proxy checks those words, `anim_keep`, else `anim` is forced as before), and a different animation is **ignored**
  in a cycle state (the choice of the two the review offered: playing it and warning would keep the AI's animation
  but let a script that changes animations faster than a cycle stop the class's own AI for good, and the engine can't
  tell a one-off from a repeat ahead of time; ignoring keeps the class's own AI on the game's own timing in every
  case). The Enemy Maker warns a "plus mine" script that plays `anim` / `attack N` on these classes (`basegame_warnings`,
  `BASEGAME_OWN_CYCLE_WARNING`, naming the states), and says on the page that an animation already playing goes on to
  its end. Round 56 (review round 53): with force 0, the same animation asked again no longer restarts anything, so
  what would keep a class in a cycle state is switching between different animations there, or `attack N` said again
  and again (still forced); the warning says that, and offers "only my AI" only on the classes that have it
  (`customenemies.BASE_GAME_REPLACE`: of the six with cycle states only the Axe Knight), no longer "full control"
  (`anim` uses force 0 with only my AI too). Asking for an animation that is mid-run does nothing until that run
  ends (a looped one never ends: nothing changes), and a finished one-shot plays again. So right after `attack N` (a
  forced one-shot), `anim N` of the same number does not switch it to looping: it has to be said again after the
  one-shot's run. The page's note on this shows in both modes. The waits named on the page and in the warnings are
  not only attacks: the Frozen Shade's turn, the Moldy Corpse's rising and turn, Malachi's landing and the Sniper's
  jump are waits too ("while its own AI waits on one of its animations"; another animation would cut it short).
  Before round 55 the masks sat in `kAttack` (`AttackOwn::wait` / `wait_sub`, rounds 53-54) and missed
  the Frozen Shade's turn and dash, Malachi's melee and landing, the Sniper's state 9, the Nova Skeleton (a request
  byte: skipped) and every cycle state. The lunge and the charge come only **without its shield**: sub-state 0's
  rolls 3 (the charge) and 4 / 5 (the lunge) need +0xF3E8 0 (0x822F41A4 / 0x822F422C, through r18 = obj + 0xF3E8,
  0x822F34A0); its vt `sub_822F2870` sets +0xF3E8 1 when its placement flag's low nibble is 0 and 0 when it is 1 (the
  level editor's Axe Knight field "No shield", "carries no shield: also lunges and charges", labelled "No body" until
  round 54): with that box ticked it lunges and charges from the start; a shielded knight only throws until its shield
  breaks, then lunges and charges too (`sub_822F5D38` clears +0xF3E8 at 0x822F5E5C). A sub-state that can't be read
  counts as waiting. The masks' 138 code words are checked at the first stage (`bcx_check_waits`; one off: that
  class's mask off, logged). Mode 2: another animation ends the attack at once, its state put back
  (round 48 HIGH A: an `anim 0` during the throw froze it 5 s and threw on the wrong animation).
- It is over once its own code moved on (mode 1: its state out of the attack's states and the gate closed again), or in
  mode 2 once its state is no longer the attack's (a hit: its own vt+132 / vt+136), its first sprite plays another
  animation, or the animation's first run ended (the sprite's +0x49, as the Skeleton's think reads it at 0x8236D6E4),
  when the state it had is put back (its once-flag stays set, so vt+108 does not fire again). After 5 s it is let go.
  On its death it is let go with nothing put back (its death code set its own state).
- Fail closed (the proxy's `bcx_check_attacks`, first stage): each class's live vtable slot +108 must hold its vt+108,
  and every code word its entry names must read as in TU2: the gate's state compare and field offsets, the frame
  compare, the allocation's size and its calls of the allocator and the constructor, its think's entry stores and the
  states they are made in, its animation calls (310 words with the slots, `checkwords43`; 298 site words, `realcheck`;
  round 55: 0x822F3FDC added). SetAnimation must be the one
  known for a class whose attack plays an animation. One word off turns `attack own` off for that class only (logged).

**The tools.** `enemyai.check(ai, base)` refuses `attack own` where the base has no such attack (`attack_own_errors`:
DLC bases, classes without an entry, N past its attacks, "only my AI" on a mode-1 attack); `basegame_warnings` adds
`attack_warnings` (what it does, by the display name, when it may start, the refusals). The preview cannot run the
game's code: it plays the attack's animation and draws a ghost marker from the frame the class's own code makes the
projectile (the bone at frame 31, the axe at 43, the sniper's bullet at 53, the gas at 11; at the animation's end where
not known), labelled that the real path only shows in the game. It models the engine's refusals (one under way,
airborne or jumping that frame; with walls off also while it moves vertically, round 53), the hold (mode 2: until the
animation's first run ends or another animation plays; mode 1: the class's own attack's length,
`ATTACK_OWN[...]["lasts"]`, standing where `still` or where its own code stands it (`stands`: the Moldy Corpse; the
Merman too, but (round 53) it backs off at 100 px/s from the way it faces, slowing, for 0.8 s after its spit,
`back_off`, as its state 3 does, 0x822DFBCC / 0x822E124C; the Imp only from its shot on, `stands_from`, as its own
code zeroes its velocity there, 0x8232D1AC), turned to the player first where its own entry faces it (`face`: the
Skeleton, the Axe Knight; round 52, the ghost marker leaving from where it stood at the release, the way it faced
then), `anim` / `attack N` ignored where the attack waits on an animation somewhere (`waits`; the preview does not
split it by state as the engine does: through the whole attack, but (round 54) for the Merman only in the frames of
its wind-up and recovery, `wait_frames`, not in its back-off; the page says the game plays them in the timer parts of
Malachi's and the Sniper's attacks (round 55: the Moldy Corpse's has none, its sub-states 0 / 2 pass at once)); the
class's own cycle states are not modelled, the preview does not run its own AI; round 56: a "plus mine" script that
plays animations without `attack own` on a class with waits or cycle states gets the note too, that the game ignores
some of them) and the 300-frame let-go. On a
base-game class `anim` of the animation it is playing goes on (round 55, as the engine's force 0); a DLC enemy's
restarts as before. Its `ledge_ahead` (round 54) uses
the engine's `on_ground` rule (with walls off: moving vertically is airborne), not the floor alone. It does not run the class's own AI: in
mode 1 it starts `attack own` whenever the AI says it, where the game starts it only from the class's starting states
(the page says so). The "its own AI" scripts of these twelve classes use `attack own` where their
projectile was a comment; none plays an animation while a class's own attack sequence runs (the Merman's, Malachi's
and the Sniper's were fixed in round 51; the Merman's plays none at all since round 52; the Axe Knight's three throws
are `attack own 1 / 2 / 3` where its roll picks them, the charge plays animation 8).

**Placement details (round 56, found by the editor session; the two code addresses checked here).** The Spittle
Bone (`boosk`): the level editor's "Spit" box (placement nibble 12-15, stored x 128 at +0xF3B0) turns on its
sweep-and-spit (its vt+0x6C, 0x822F7658, makes the shot through `sub_8249A4C8`); its head shake (`sub_822FCD58`, its
only caller 0x822F9780, gated at 0x822F79A8..0x822F79D4) is that sweep, so without the box it neither shakes nor
spits. The code's `cmplwi 2` tests of +0xF3B0 (0x822FCE20 / 0x822FCF40) never match: there is no quicker variant
(review round 54). Its start on a floor, ceiling or wall comes from +0xF3AC / +0xF3AD. Persephone (`pros`): the
"Vacuum" box (placement nibble 0) is her vacuum mode (animations 11-14). The Amalaric Sniper (`amala`): with the
"Hidden" box clear (its placement's low byte 0, the default) it appears at once (`sub_822ED0B0` sets +0xF824 = 1; state
1 skips its wait at 0x822EE38C..0x822EE3B8); with the box set it waits for a player within 400 px (its vt+0xB0,
0x82358150) before its first moves. The Succubus (`sakyu`): "No disguise" (+0xF3A5) starts her in her winged form;
the Axe Knight (`axe_am`): "No shield" (+0xF3E8, set by its vt `sub_822F2870`). Their "its own AI" files name the
boxes.

**Names (round 56).** Class `sakyu` is the **Succubus** (`p_sakyu.opd`: start, fly, attack, kiss, tobituki,
tobituki:kaeri, bite, die, then four unnamed ones, 8 to 11 drawn as a woman in a red dress) and class `succ` is
**Yorick** (`p_succ.opd`: A_SUCC_0..2, a skeleton). The tools had them swapped (the Enemy Maker's names, the AI
check's titles, the "its own AI" files). Yorick's file described its own code under the wrong name (now titled right;
its object of its own in state 3 is by the look of the class its skull, not checked); the Succubus's file had read its
leap (animation 4, "tobituki": its code takes a player's object by its handle, `sub_8245CD58` at 0x82349A4C, and acts
on it) as a skull kick and fetch: rewritten with the animation names, the details of the leap not traced.

**Round 51 (review 48, game items 128 / 131): the Axe Knight's states were misread.** Its think's jump table
(0x822F35D4..) is 1 0x822F3648 (its walk), 2 0x822F3824 (its approach), 3 0x822F3CD4 (its attacks), 4 0x822F4448 (its
charge). The entry 0x822F3AA4 cited as "state 1 enters 3" is in state 2, and "anim 8, sub 1" (0x822F4768..0x822F47B0)
is state 4's wind-up: the old mode 2 looped anim 8 and never threw (vt+108 waits for sub 1 in state 3), and the old
mode 1 stood in state 3 sub 0, which rolls rand(0, 5) every frame and acts only with the player inside
`sub_8224F0F8(200, -50, 20)` (in game: stuck for 25 s). The throw is sub-state 1, entered by sub 0's roll 0 with anim 1
(one-shot, 75 frames, 0x822F40A8); vt+108 throws at frame >= 0x2B. Both modes now play anim 1 and write sub 1.

**Game item 124 (round 51): the Axe Knight's airborne side.** In its state 1 only, its own think draws it LEFT on every
airborne frame: the preamble zeroes vx in the air (0x822F346C) and its state 1's `sub_82242960` (0x822F37C4) draws flip
0 for vx <= 0 whenever the velocity is not zero (0x822429D4..0x82242A30), while its state-1 check (0x822F36BC) turns
+0xF3C0 every airborne frame (no floor ahead). Its other states have no such noise: state 2's cycle-end face
(0x822F385C) and re-aim of +0xF3C0 (0x822F3A80), and state 3 sub-state 0's face (0x822F438C), are real turns, also in
the air. With the hold over (the item's `face right` was in another AI state), `move forward` followed that drawn side in
the air and every hop went backwards. Now, beside its own AI, a class whose own airborne checks turn its walk
(`own_turns`, not evil) keeps the side it took off with (`Enemy::ground_side`, or the AI's own turn since) for its
side-relative actions in the air, and on landing a walk those checks left on the other side is turned back (when no
own wall / ledge turn was noted at the landing). The harness's model (R51 12) reproduces the game's backward hops
without it. Round 52 (review 49, R49MAX A) narrowed both to the states whose airborne checks are noise
(`ClassInfo::air_noise`, the proxy's `kAirNoise`: the Axe Knight's state 1, the Merman's states 0 / 1) and to a landing
in the state it took off in, unchanged in the air: in its state 2 a cycle end mid-air faces it toward the player, and
it lands so.

**Game item 134 (round 52): the take-off think.** In game the Axe Knight hopped right for 6 s, then at x 1675, on the
think after a jump, walked back left. The game's memory (r51a, 12.64 / 12.67 s) shows why: on that think its own code
took its ground branch (vx from +0xF3C0, drawn by it: flip 2 with vy -297) while 5.7 px up, and its state-1 check,
seeing no floor 25-30 px under, turned +0xF3C0 (and +0xF3F0 with it): the airborne flag +294 it reads is still the
"standing" of the frame before. The engine read "standing" too, so it took that turned walk as the side it went
(`ground_side`) and `move forward` sent it left. Its own state-1 timer turn (5 s at a step pause) was not it: each
airborne frame's turn takes 5 off that timer. Now the think after the AI's `jump` counts as airborne for the walk, its
own turns, the hold and `air_side` (`Enemy::lift`), and refuses a second `jump` and `attack own` there. The hold works
as documented: it ends with the AI state, a move that faces by itself, its own state change, or its own turn on the
ground (with `face right` / `move forward 1` and no jumps, its 5 s timer turn ends it and it walks left; then its own
walk timer turns it every 5 s again, back and forth, as without the AI: game note 138, harness R52 1b).

**Timer turns in the air (round 53, review round 50).** In the air-noise states a walk change on an airborne think was
all taken as noise and undone on landing, also when it was the class's own timer turn. Now (`Services::air_tmr`, the
proxy's `kAirTimer`, its words checked) a walk change on an airborne think whose own timer came due in that think (the
timer as the engine left it at the last frame's end, plus / minus that think's dt, passing its limit) is a real turn of
its own: the side it took off going (`ground_side`) is flipped, the hold ends, and nothing is turned back on landing.
The Axe Knight's state 1: +0xF3FC counts up by dt (0x822F367C); its timer turn needs the timer past 5.0 **and** its
speed field +0xF400 at or under 0.1 (a stomp pause, 0x822F36D0..0x822F36E8; its walk sets +0xF400 30.0 and zeroes it
on some frames of its walk animation, 0x822F3680..0x822F36B8), then 5.0 off (0x822F3728); else its check's turn,
when its check says so, takes 5.0 off as well (0x822F3780). So a due timer can wait through thinks mid-stomp and come
due on a later airborne think if no check turn took the 5.0 off first (review round 51: round 53's "only on the
take-off think" was wrong). The engine reads the timer alone, not +0xF400: on an airborne think with the timer past
5.0 mid-stomp the walk change is the check's, yet it is counted as a timer turn (probe M3; not changed). The Merman's state 0: +0xF3BC counts down, below 0.0 one turn and 4.0 (0x822E00B0,
0x822E0118..0x822E0168; its state 0 does nothing on airborne frames, 0x822E0078, so only on the take-off think). **Not
told apart**: the Merman's state 1 re-aim every 1.0 s (+0xF3CC, 0x822E0200..0x822E02D8), which its airborne check
(0x822E04F8) turns again in the same think, so which way it re-aimed can't be read from its walk: such a re-aim in the
air is still turned back on landing as the noise (its check also resets that timer every airborne frame, so it comes
due in the air only on the take-off think). The harness's game-order model (R52 1: +294 still 0 on the take-off think, its timer turn, its step pauses, its
200 px box) reproduces the game's reversal without the fix.

**Preview rooms (round 51).** `aiscenarios` rooms are at least the game's view, 120 x 68 cells (the level editor's
MIN_W / MIN_H, as the Enemy Maker's "Test in game" arena), the floor 5 rows from the bottom; `enemypreview.build`
refuses a smaller room. The page's preview draws halfh's and syoku's sprites mirrored the other way (their art faces
right).

**Uncertain.** inner+0x14 is read as the animation's frame counter (its reset by `sub_8225CEC0` is seen; its advance is
inferred). The Skeleton's bone came out in the game in both modes (2026-11-15, proxy 13:11); the round-51 fixes
(the Axe Knight's throw, the airborne refusal, the holds) and the other classes' projectiles are not checked there yet.
The Axe Knight's other two attacks are also axe throws (round 52, review 49): sub-state 0 clears the once-flag every
frame (0x822F400C), so its rolls 1 and 2 throw too, in sub-states 2 and 3 (`attack own 2` straight, `attack own 3` a
lob, both with animation 2, 55 frames, the axe at frame 20). Not checked in the game yet. Its +0xF418 (the cycles it
waits in state 2, re-rolled by the game's random `sub_825C08C8` at its entry, 0x822F3ADC) is left as its last roll
(its activation rolled the first, 0x822F2F58): the engine has no copy of that roll.

### 4.9 An enemy's own gravity (the Enemy Maker's Gravity, 2026-11-15) [seen in code; harness-tested; owed in the game]

The first thing the tools add that the game's own enemies can't do. A custom enemy made from a base-game class (one
with collision of its own: not `customenemies.BASE_GAME_NO_COLLISION`) or a cloned DLC enemy can have a **Gravity**
multiplier, 0.25 to 3 (`customenemies.GRAVITY_MIN` / `GRAVITY_MAX`; absent = as its base; a variant runs its base's
shared code, so it can't have one). It goes through the game's own mechanism, never a gravity of ours: the gravity
scale +232, which `sub_82243EA8` (the collision, after the think) multiplies both gravity terms by (k · 600 · dt +
k · 0.4 · t², section 1 "The game's movement rules"). The game's own collision code then applies it.

- **Storage.** `"gravity"` in the enemy's data (`customenemies.clean_gravity`: a number, kept to 2 decimals, 1 dropped).
  It rides in the library file (`enemylib.validate`, no format bump: an older editor ignores the key), the level's copy
  (`enemylib.to_level`, the level editor's sanitiser and "Update from library"; a base change in the level editor drops
  it), share packs (`.hodenemy`: the same-content check includes it) and chapter packs (the recipe; a base-game copy
  with only a gravity of its own still needs the proxy-run format `FORMAT_BASEGAME_AI`).
- **Base-game clones (the HoD proxy).** The install marks the clone (`installed` enemies' `"gravity"`); the proxy's
  settings get a line `gravity <name> <k>` right after the clone's `clone` line (`enemyproxy.base_clone_settings`; a
  clone with nothing else of its own gets `clone <name> 0 0 -` so it is made with the copied vtable and our think). The
  proxy checks it (`bcx_read_gravity`: 1 digit, a point, 1 or 2 digits, 0.25..3, a clone line of that name before it,
  one per clone, a class with collision of its own); anything else is refused and logged and the clone keeps the
  class's gravity. A proxy from before these lines refuses only that line ("unknown"), so the clone still runs, with its
  class's gravity; `engine` stays 2 (a program means the same).
  In our think (only objects made with the copied vtable reach it: never the original class) the proxy writes the
  clone's +232 = the class's own value × the user's (`bcx_grav_*`):
  - at the start of each think, the class's own value is what +232 holds when it is not the product written last (the
    base constructor's 1.0 at 0x8223FCE8; **Persephone**'s first update (vt+8 `sub_82342E78`) multiplies it by 0.5 at
    0x82342F7C, so she gets 0.5 × k; the Treant's first update sets 1.0); then the product;
  - **the first update runs before the first think** (G1 review, read in the binary): the object manager's step handler
    `sub_825BF680` calls vt+8 on every object whose +0x14 is still 0 (set to 1 first, 0x825BF74C..0x825BF76C; the
    base object constructor `sub_825BD588` clears it), then vt+0x10 / vt+0x14 on all; it is registered on scheduler
    channel +0x20 (0x825BE184..0x825BE1A4). The think (vt+0x1C = `sub_822417E0`, which calls vt+0x70 at 0x82241978)
    runs from the object's own handler `sub_825BD7D0` (its +0x1C), registered on channel +0x24 (0x825BF308..0x825BF328,
    by `sub_825BF378` on channel +0xC for the objects added since); and the scheduler's setup `sub_825C2280` chains
    the channels in order, +0x20 before +0x24 (0x825C2598..0x825C25B4). Both handlers skip the frame when dt is not
    above the same threshold (0x8210378C). So our think already finds her 0.5. All the same, should vt+8 ever run
    after a product was written, the proxy puts the class's own value back around it as around the think (`bcx_vt8`),
    so she gets 0.5 × k, never 0.5 × k²;
  - around the class's own think (beside its own AI, and with no AI): its own value goes back before it runs (its code
    reads and writes its own), and whatever +232 holds after it is the class's own, so the product goes in again before
    the collision. **The Cave Troll**'s state 0 (its first think, 0x822FE234..0x822FE25C) sets 0.7 and moves to state 1:
    it gets 0.7 × k from its first frame, again if it ever enters state 0 again. It has no "only my AI" (not in
    `BASE_GAME_REPLACE`), where its think would never run and its own value would stay the constructor's 1.0;
    `customenemies.effective_gravity(base, k, mode)` already gives 1.0 × k for it in that mode
    (`BASE_GAME_GRAVITY_IN_THINK`), should it get one. How they combine: always a product, never "the user's value
    replaces the class's".
  - **When the proxy forgets a clone's entry** (new settings between stages; the table past 4096 entries, which now
    drops dead objects first and forgets live ones only if that is not enough: `bcx_forget_enemies`), the class's own
    value goes back into each live clone whose +232 still holds the product (`bcx_grav_release`; its object readable
    with the entry's handle and record), so the fresh entry takes the class's own value, not the product (no k² once).
    Dead entries are never written.
  - Fail closed: +232 not readable, a value not believable (finite, 0 < k ≤ 16, `hodgame::gravity_k`'s range) or a
    product past 16: nothing written (logged once per class). Known limit: code outside the class's think and first
    update that multiplies +232 (none known) would multiply the product.
- **DLC clones (the engine in the module).** The DLL object has no copy of the scale (its +553 is only the on/off); the
  exe stand-in's +232 is the base constructor's 1.0 and no stand-in code writes it. The install writes the record
  `"HAIG"` + big-endian float in the last 8 bytes of the clone's AI area (`enemyclone.write_gravity`, after `write_ai`,
  which keeps programs out of those bytes). The engine reads it every think, with or without an AI
  (`hodai_engine.cpp apply_gravity`), and finds the stand-in once per enemy (looked up again at most every 30 thinks
  while none answers: the stand-in not made or linked yet; G1 review) through the game's object handle table, read as
  one exe service, `sub_8225AE50`, resolves a handle (0x8225AE5C..0x8225AE90): the entry
  `*(0x8291D9F0)+0xAC + (handle & 0xFFFF) × 16` = {handle, object}, taken when its handle is that one and the object
  has the live bit 0x4 of +8. That service's further test (the byte +0x1D2 is 0) is its own and left out on purpose;
  whether the object is this enemy's stand-in is decided by our own checks (below). Every game object's base constructor `sub_825BD588` fills it (0x825BD684..0x825BD698), the
  stand-in's too (the DLL object's +17404 is the stand-in's handle +4, given by its constructor). Only reads, no call.
  The code of the resolve, the fill, the handle store 0x825BD598 and the stand-in constructor's vtable store
  (0x82250BA4 / 0x82250BAC) is checked first. (Owed item 168, failed in game 2026-11-22: the engine first used
  `sub_82232BA0(&handle)`, which is another registry, 0x8291D8F0's, holding objects of `sub_8222FF60`'s kind such as
  pros's activation object. It never answers for a stand-in, so +232 stayed 1.0 and jumps were the same at 0.5 and
  2.0.) It takes the answer only when it is a stand-in (vtable 0x821E1960) with that handle whose DLL object pointer
  (+62424) is this object, checks all of it again each think before a write (G168-1 review: the entry still holds
  that handle and that stand-in, the live bit, the vtable, handle and DLL object pointer; a freed entry with stale
  memory that still looks like the stand-in is dropped and looked up again), and writes +232 = its own × the record's
  (another value someone wrote becomes its own, as on base-game clones). No record, a value out of 0.25..3, the
  table's code not as known, an entry or object not readable or not live, an answer that is not this enemy's
  stand-in: nothing is written. The per-enemy table (`g_grav`) past 4096 entries drops only entries whose enemy or stand-in is
  gone, and if that is not enough puts each live stand-in's own value back before dropping all (`prune_grav` /
  `forget_grav`); and as no stand-in code writes +232, a fresh entry that finds exactly 1.0 × k there takes 1.0 as the
  stand-in's own (no k² after a lost entry). The engine number (`enemymodule.engine_version`) changed, so modules
  built before are flagged for a rebuild; an old module ignores the record.
- **Consistency.** `jump H` still rises H px: on base-game clones the jump solver reads the clone's own +232
  (`hodai_exe.h gravity_k`), which now holds the product; in DLC modules `jump_v` and the engine's walls-off fall use
  `standin_k` (the stand-in's +232 once the engine wrote it, else 1). The per-class airborne adds (`kAirG`: the axe
  knight's 500 px/s², halfh / matan0's 5 px/s a frame, ...) are the class's own and stay unscaled. The Enemy Maker's
  preview uses `customenemies.effective_gravity` (the class's own × the user's: Persephone 0.5 × k, the Cave Troll
  0.7 × k, DLC 1 × k), and the AI check warns about a `jump` higher than the fastest jump (3000 px/s) reaches at that
  scale (`enemyai.move_warnings(script, base, gravity, mode)`; about 717 px at 3). "Its own AI" scripts and presets need no
  change.
- **Tests.** The proxy harness (round 57: lines, clones only, Persephone, the Cave Troll's reset, the jump at 0.5 and
  3.0 rising 48 px through the fake collision, fail closed; G1: new settings and a full table keep 1 × k, a first
  update after a think gives 0.5 × k), the DLC harness (every kind; item 168: the handle table with its generation, fail closed per word and field, no
  call into the game, sub_82232BA0 never called: the lookup once, jumps at 2.0 and 0.5, walls-off
  fall, no AI, fail closed, the context put back; G1: the lookup retried every 30 thinks, a full table and a lost entry
  keep 1 × k), Python (`t_r57.py`, `t_g1.py`) and the browser suite `tests/gravity.js`. In the game: owed (`owed-game-tests.md`).

### 4.10 Quick variants: why no size (2026-12-12, T-em-quick-variants) [from the facts above; not game-tested]

The Enemy Maker's **Make variant…** (`enemylib.make_variant`) gives an existing enemy its own name, colours (hue,
saturation, light, a tint, palette-row swaps: `customenemies.recolor_col`) and stats in one step. It offers **no size**,
because the engine has no lever that scales an enemy as a whole:

- The only size the game has is a sprite part's draw scale (part +56 / +60, set through s192 vt+768; the AI's
  `scale SIZE`, section 1.7 and AI_SCRIPT_REFERENCE.md). It scales the **picture** only.
- The boxes come from the opd, not from the picture: the exe's attack / hurt boxes are the current frame's opd hitbox,
  read through part vt+60 / +56 / +228 / +132 / +136 (`sub_82256B88`, FROM_SCRATCH_ENEMY_DESIGN.md "What the game does
  with an opd"); whether that read applies the part's scale was never traced. The body box for walls and floors is the
  rectangle +668..+680 that each base's own code fills (hitbox 0 or constants), so it stays the base's either way.
- A plain variant (no module) runs its base's shared code and a mod enemy is the mod's: neither has an engine of ours
  that could set the scale at spawn.

So a "bigger" variant would draw bigger but be hit, hurt and collide at its base's size. Doing it right needs (1) a
trace of whether `sub_82256B88`'s box read honours the part scale, (2) for each kind, a scale set at spawn by our
engines (clones: hodai_engine; base-game copies: the HoD proxy) and the body rectangle scaled with it, or the copy's own
opd rewritten with scaled pivots, boxes and pages. That is the follow-up `T-em-variant-scale`.
