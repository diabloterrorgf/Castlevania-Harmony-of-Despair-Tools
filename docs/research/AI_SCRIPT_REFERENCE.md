<!-- Made by tools/docs_ai_reference.py from tools/hodlib/enemyai.py; edit that script, not this file -->

# Annex: Enemy AI script reference

This annex lists everything the Enemy Maker's AI language (HoD Script) has, to look things up while you write. The **Rules** and **State machine** tabs are turned into the same script ("Edit as script" shows it), so it also says what they do. Where an enemy behaves differently, the Enemy Maker's AI check under the editor says so for that enemy: read its warnings.

## A.1 How a script is built

- A script is a list of **states**. Each starts with `state NAME:` at the left edge; the lines that belong to it are indented under it. The first state is where the enemy starts.
- **Each frame** (60 a second) the current state runs from where it left off: from its top, or from the line after a `wait` that has ended. When it reaches its end it starts over from its top on the next frame. So lines at a state's top level run every frame unless a `wait` holds them.
- **Indentation** makes blocks: a line ending in `:` (`state`, `if`, `elif`, `else`, `while`, `every`) is followed by lines indented deeper. Any depth works as long as a block's lines line up; a tab counts as 4 spaces.
- **Comments** start with `#` and run to the end of the line (so `#` can't be used inside a text).
- **Movement settings** (`move`, `gravity`, `walls`, `leash`) stay in force until changed, across `wait` and `goto`. **One-off actions** (`turn`, `jump`, `anim`, `attack`, `shoot`) happen each time they run: put them under an `every`, after a condition that changes, or in a state you enter once, never bare at a state's top level (they would run every frame).
- A state that does something once on entering and then loops is written as two states: `state charge:` with the one-off actions and `goto charge_loop`, then `state charge_loop:`. The state machine tab does this for "on entering" actions (its second state is called NAME__loop).
- **Variables** are shared by all the states of one enemy (each enemy has its own), start at 0 and keep their value across `goto`.

```
# comments start with #
state idle:                      # the first state: it starts here
    move stop
    face player
    if distance(player) < 200:
        goto chase
    wait 0.5                     # seconds; then the state starts over

state chase:
    move toward player 1.5       # kept every frame until another move
    every 3:                     # at most once per 3 s in this state
        if chance(40):
            shoot "axe" speed 3
    if distance(player) > 400 or distance(home) > 300:
        goto idle
```

## A.2 Statements

| Statement | What it does |
|---|---|
| `state NAME:` | Starts a state, at the left edge only. The first state is where the enemy starts. Names: letters, digits and _, not starting with a digit. |
| `if C: / elif C: / else:` | Runs the indented lines below when C is true (not 0). `elif` and `else` must line up with their `if`. |
| `while C:` | Repeats the indented lines while C is true. Put a `wait` inside, or it spins: after 2000 steps in one frame the state is stopped for that frame and goes on next frame. |
| `every T:` | Runs the indented lines at most once every T seconds while in this state. Due at once when the state is entered; `every 0:` is every frame. T is worked out each time it is reached. |
| `goto NAME` | Enters state NAME: it starts from its top on the next frame (the lines after `goto` do not run). `time_in_state` and the `every` timers start again, also for a `goto` to the same state. |
| `wait T` | Pauses this state for T seconds (0 or less: until the next frame); then it goes on with the next line. Movement settings keep acting meanwhile. |
| `stop` | Ends this run of the state; it starts again from its top next frame. (`move stop` is the movement.) |
| `NAME = EXPR` | Sets a variable. To add: `count = count + 1`. |
| `ACTION ...` | One of the actions below (move, face, shoot...). |

## A.3 Values: numbers, units, operators, functions

- **Numbers** are written plainly: `3`, `1.5`, `.25` (no exponents). `true` is 1 and `false` is 0. A minus sign in front makes a negative number. All values are numbers; conditions are true when not 0.
- **Units**: positions and distances in **px** (y grows downward: positive `dy` is below); **speeds** of `move` and `shoot` in **px a frame** (1 = 60 px/s; the game moves an enemy at most about 8 px a frame); times (`wait`, `every`, `time_in_state`) in **seconds**; `chance` and `hp_percent` in **percent**; `shoot` angles in **degrees** above straight ahead.
- **Variables**: any name that is not a built-in word (letters, digits, _). Set one with `name = value`; add with `name = name + 1`. Using one before it is set gives 0.
- **Texts** (projectile names, `say`) are in double quotes.

Operators, from the loosest to the tightest:

| Operator | Meaning |
|---|---|
| `or` | True when either is; the right side is not worked out when the left is true. |
| `and` | True when both are; the right side is not worked out when the left is false (so a `chance` there is not rolled). |
| `not` | 1 when its value is 0, else 0. |
| `<  <=  >  >=  ==  !=` | Comparisons: 1 when true, 0 when false. One per expression level: write `a < b and b < c`, not `a < b < c`. |
| `+  -` | Plus, minus. |
| `*  /  %` | Times, divided by, remainder. Dividing by 0 gives 0; `%` takes the divisor's sign (`-1 % 4` is 3). |
| `-X` | Minus (unary). |
| `( )` | Grouping. |

Functions:

| Function | Gives |
|---|---|
| `chance(P)` | 1 with P % odds, else 0 (rolled each time it is reached: `chance(25)` is true one time in four). |
| `random(A, B)` | A random number from A up to (not quite) B. Not a whole number: `random(1, 3)` can give 2.37. |
| `abs(X)` | X without its sign: `abs(dx(player)) < 64` is "within 64 px sideways". |
| `min(A, B)` | The smaller of A and B. |
| `max(A, B)` | The larger of A and B. |
| `sin(DEG)` | The sine of an angle in degrees: `offset 0, sin(t * 360) * 16` bobs 16 px once a second. |
| `cos(DEG)` | The cosine of an angle in degrees. |
| `sqrt(X)` | The square root (0 for a negative X): `sqrt(dx(player) * dx(player) + dy(player) * dy(player))`. |
| `atan2(Y, X)` | The angle of the point (X, Y) in degrees (0 right, 90 down, 180 left, -90 up; 0 for (0, 0)). |
| `floor(X)` | X rounded down to a whole number. |
| `round(X)` | X rounded to the nearest whole number (halves up). |
| `randint(A, B)` | A random whole number from A up to B - 1, as the game's own random number (never B itself): `randint(0, 3)` is 0, 1 or 2. |
| `sign(X)` | 1 when X is above 0, -1 below, 0 for 0. |

`chance`, `random` and `randint` give each enemy its own numbers, different in every play (in the game: from the enemy's handle, the game's own random number for it and a number that changes each play). For tests that need the same choices every play, set the environment variable `HOD_AI_SEED` to a whole number for the game (a Game-sense kit: `"setup": {"env": {"HOD_AI_SEED": "1"}}`).

## A.4 Sensors (what an enemy can sense)

Sensors are values: use them in conditions and expressions. `distance`, `dx` and `dy` take `(player)` or `(home)`; the others take nothing. In the Rules and State machine tabs they appear as conditions (A.11).

| Sensor | Unit | Meaning and notes |
|---|---|---|
| `distance(player)` | px | Distance to the nearest living player (the centre of the player's body box). 1000000 when the game gives the enemy no player to aim at. |
| `distance(home)` | px | Distance to its home: where it stood on its first frame. |
| `dx(player)` | px | Horizontal offset to the player: positive when the player is to the right, negative to the left. 0 when there is no player. |
| `dx(home)` | px | Horizontal offset to its home (positive: home is to the right). |
| `dy(player)` | px | Vertical offset to the player: positive when the player is **below**, negative above. 0 when there is no player. |
| `dy(home)` | px | Vertical offset to its home (positive: home is below). |
| `facing_player` | 1 / 0 | 1 when it faces the side the player is on (0 with no player). |
| `on_ground` | 1 / 0 | 1 when it stands on something. On a base-game enemy with `walls off` it is 0 while it moves up or down, and 0 on the frame after its own jump. |
| `wall_ahead` | 1 / 0 | 1 when a wall is just ahead on the side it faces (2 px past its body's wall points). On Lerajie and the Skeleton Gunman (feet only, no wall points): a probe 10 px ahead. |
| `ledge_ahead` | 1 / 0 | 1 when the floor ends ahead (12 px ahead of its feet; a step down of less than 16 px is not a ledge). In the Enemy Maker's preview it works in the rooms with a pit or a ledge; on flat floor it is always 0. |
| `hp` | HP | Its current HP. |
| `hp_percent` | % | Its HP as a percent of its maximum (0 to 100). |
| `time_in_state` | s | Seconds since the current state was entered. A `goto` (also to the same state) sets it back to 0; a `wait` or the state starting over does not. |
| `anim_done` | 1 / 0 | 1 when the animation playing has ended: a one-shot from its end on, a looped one at each cycle end. |
| `players` | 1 / 0 | 1 when the game gives the enemy a player to aim at, else 0. The game gives an enemy only its nearest player, so in the game this is never more than 1 (the preview always says 1). |

More values (from the tools' 2026-11-29 engine; an enemy built with older tools gets its own AI back until its modules are built again): its speed, the frame's length, the game's difficulty, a hit, water, the line to the player, rooms and its placement settings.

| Value | Unit | Meaning |
|---|---|---|
| `vx` | px a frame | Its horizontal speed now (positive: right). |
| `vy` | px a frame | Its vertical speed now (positive: down). |
| `frame_time` | s | How long this frame is (about 1/60): add `speed * frame_time` to keep time with the game. |
| `hard_mode` | 1 / 0 | 1 when the game is played on Hard. |
| `hit` | 1 / 0 | 1 on the frame after it lost HP (it was hit). |
| `in_water` | 1 / 0 | 1 when its position is in water (the game's own water test). |
| `sees_player` | 1 / 0 | 1 when no wall lies between it and the player (the game's own line test), 0 with no player. |
| `has_path` | 1 / 0 | 1 when the level links a patrol path to this placement (the Level Editor's Paths layer): `move path` follows it. 0 in the preview, which has no level. |
| `anim_frame` | number | The frame number its animation shows now (the sprite's own frame number, the one the original enemies' code compares: R. The Count casts on frame 4). Wait for a frame with `when anim_frame == K`, not with a guessed `wait`. The preview counts the sprite's frames when it has them, else 0. |
| `room_left` | px | Its room's left edge minus its x (negative: the edge is to its left), along the room cells at its feet; 0 outside a room. In the preview: its one room. |
| `room_right` | px | Its room's right edge minus its x (positive: to its right); 0 outside a room. |
| `own_running` | 0 / 1 | 1 while an `own state N` it started is still running (R. The Count, Chimyriad, R. Queen Medusa, Ryukotsuki). `own state` already waits for it, so a script rarely needs it. 0 in the preview. |
| `room` | number | `room`: the number of the room it is in; `room(player)`: the player's room; `room(home)`: the room it started in (0: outside any room). `room(player) == room(home)` is "the player is in its room". |
| `placement` | number | `placement(N)`: the level editor's placement setting N of this enemy (1 is the first setting the level editor lists for it), as the number the box or field shows. Only on enemies whose settings are decoded (the AI check says so). |
| `carrying` | 1 / 0 | Only on the Harpy (made from the base-game Harpy): 1 while it carries something to throw (set by its activation, not a level-editor setting; its own throw clears it). Read only. |

## A.5 Actions

An action is a line of its own. "DLC clones" are enemies made from a DLC enemy (they run in their own module); "base-game enemies" are made from one of the base game's enemies (the HoD proxy runs them).

| Syntax | What it does | DLC clones / base-game enemies |
|---|---|---|
| `move stop` / `move toward player SPEED` / `move away player SPEED` / `move forward SPEED` / `move home SPEED` / `move patrol SPEED` / `move fly toward player SPEED` / `move hover SPEED` / `move path` / `move path SPEED` | A movement setting: it is kept and applied every frame until another `move` (also during a `wait` and after a `goto`). SPEED is in px a frame (1 = 60 px/s); its sign is ignored. See "Moves" below. | Both kinds. The game moves an enemy at most about 8 px a frame, so speeds above 8 are cut there (the Creature, `frank`, has no such cap). With "plus mine" the enemy's own code moves it until your AI's first `move`; from then on your movement setting wins. |
| `gravity on` / `gravity off` | Off: it floats, and `move` goes up and down too (fly toward, home). On: it falls and lands. | DLC clones: a walker falls by default with "only my AI"; a flyer (no body box of its own) gets gravity only once `walls on` has given it a box (said before, it applies then). Base-game enemies: only on enemies with collision of their own; on the others it does nothing (the AI check says so). |
| `walls on` / `walls off` | Off: it passes through walls, floors and ceilings, so a walker with gravity on falls through the floor and out of the level (say `gravity off` too to keep it at its height). On: they stop it. | DLC clones: a flyer (bat, ghost, Medusa head...) gets a body box after a short check of the space around it, then walls, floors and ceilings stop it; turn walls on in the open. Base-game enemies: only on enemies with collision of their own. Beside its own AI, `walls off` makes some base-game enemies sink or get stuck (warned). |
| `leash RANGE` | It never moves sideways farther than RANGE px from its home (a move that would take it farther is stopped). 0: no limit. | Both kinds. Horizontal only. |
| `face player` / `face left` / `face right` / `face away` | Turns it to that side (`away`: away from the player). With no player, `face player` / `face away` do nothing. | On six DLC bases whose own code never turns their body (Legion, Beelzebub, R. Phantom Bat, R. Queen Medusa, the Fire Pillar, Peepilliary) and on the Spittle Bone and the Treant, the picture does not turn: only the side it moves, shoots and probes toward (warned). Beside its own AI, the Merman, the Axe Knight, Malachi and Buer are not turned back toward a wall or ledge their own AI just turned away from. |
| `turn` | Turns it around (a one-off: do it once, not every frame). | As `face`. |
| `jump HEIGHT` | Jumps HEIGHT px high, only when it stands on the ground (else nothing). Gravity comes on for the jump unless the AI said `gravity off`. At most 1700 px (higher is cut, warned). | DLC clones: a flyer jumps only with a body box (`walls on`; a jump said while the box is being checked is done when it comes, within 0.5 s). Base-game enemies: only with collision of their own, not while its own attack holds it, and with "plus mine" not while its own code has turned gravity off. |
| `anim N` | Plays animation N of its sprite (numbers differ per base: see the Enemy Maker's Look preview). | DLC clones: the animation starts over each time it is said, so never say it every frame (it would stay on its first picture): play it once on entering a state. Base-game enemies: the animation it is already playing is not started over (a finished one-shot plays again); beside its own AI it is ignored while its own AI waits on one of its animations (warned). |
| `attack N` / `attack own` / `attack own N` | `attack N`: plays animation N with its attack boxes hurting players. `attack own [N]`: a base-game enemy's own attack N (1 when left out, 1 to 4), with its real projectile: see "attack own" below. | DLC clones: `attack N` plays N and turns its touch box on for 0.6 s. Base-game enemies: N plays as a one-shot, always from its start, and the frames' own hit boxes hurt. `attack own` works on base-game enemies only, and only on the ones listed below; it is refused on the others. |
| `shoot "NAME"` / `shoot "NAME" speed SPEED` / `shoot "NAME" angle DEGREES` / `shoot "NAME" from X, Y` | Fires a projectile from the front of its body, at its middle height, toward the side it faces. SPEED in px a frame (1 = 60 px/s; 0 when left out, so give one); DEGREES above (positive) or below (negative) straight ahead. Give both with `speed 3 angle 20`. `from X, Y` starts it X px ahead of the enemy's position and Y px below it (negative: above), plain numbers within 512 px: `from 6, -24` is the Fish Man's mouth. NAME from the projectile list below. | Both kinds (`from`: not on enemies made from scratch). The players need the DLC the projectile comes from; without it nothing is fired. At most 3 shots a frame and 8 a second per enemy: a shoot over a cap is dropped and the AI goes on. |
| `spawn "NAME" [at DX, DY]` | Not in the game: refused by the compiler. Enemies can't create other enemies; for minions shoot "fly swarm" or "legion body". | Kept only so an old script says why it is refused. |
| `say "TEXT"` | Writes a line, for testing. At most 63 characters (letters, digits, plain punctuation; no `#`). | The Enemy Maker's preview shows it as a speech bubble. Base-game enemies: written to hodmods/hodproxy.log (the first 200). DLC clones: nothing in the game. |
| `velocity VX, VY` | A movement setting: it moves at VX, VY px a frame (1 = 60 px/s; positive right / down), every frame until another `move` or `velocity`, without turning it. With `vx` / `vy` it steers by accelerations: `velocity vx + 0.1, vy`. | Both kinds. The game moves an enemy at most about 8 px a frame; with gravity on the game's gravity still pulls it. |
| `offset DX, DY` | Draws its picture DX, DY px from its body (its body and hit box stay where they are): bobs and wiggles. | Both kinds: base-game enemies, their first picture; DLC clones, every part of their body (the parts their own turn flips: R. The Count's cape and head in his first form). |
| `opacity PERCENT` | Its picture's opacity: 100 solid, 0 invisible (it still hurts and can be hit: `harmless on` too). | Both kinds, as offset. |
| `rotate DEGREES` | Turns its picture DEGREES clockwise (from its normal look; say it every frame for a spin). | Both kinds, as offset. |
| `scale SIZE` | Its picture's size: 1 normal, 2 twice as big. | Both kinds, as offset. |
| `show` | Shows its picture again after `hide`. | Both kinds, as offset. DLC clones: shows the parts the last `hide` hid (every body part when there was none), so a part its own code keeps hidden stays hidden. |
| `hide` | Hides its picture (it still hurts and can be hit). | Both kinds, as offset. |
| `sound N` / `sound "NAME"` | Plays the game's sound N at its position. The AI page's **Sounds…** button lists the game's sound effects by name, plays each, and puts the one you pick into the script; the "its own AI" scripts name theirs. `sound "NAME"` plays one of the enemy's own sounds, by its name in its **Sounds** list (audio files you import: up to 16, 10 s each). | Both kinds. Numbers the game doesn't have play nothing. Own sounds: clones of DLC enemies and copies of base-game enemies (not bosses); a name not in its list is an error. |
| `voice "VX_NAME"` | Says one of the game's voice lines by its name, at its position, in the voice language the player set (English or Japanese: the game swaps `VX_` and `VXJ_` itself). Write the English name, for example `voice "VX_PROS_ATK"` (Persephone's attack voice); her preset says it with her sound 74. | Both kinds. Only `VX_` names the game's sound table has: other names are an error (`VXJ_` names are not taken, and for other game sounds write `sound N`). 45 enemy voices (Persephone, the Succubus, Frankenstein, Aliorumnas, the witches, the Zombie...) are in the always-loaded preset sounds and play anywhere; a boss's voice (for example `VX_ASH_*`) plays only where its boss sounds are loaded. The preview logs it as an event. |
| `effect N` / `effect N at DX, DY` | Shows the game's small particle N (the dust, sparkles and puffs enemies make; 2 is the Axe Knight's dust) at its position, or DX px ahead of it and DY px below. | Both kinds. |
| `teleport DX, DY` / `teleport home` | Moves it at once, DX px right and DY px down (or back to where it started). | Both kinds. Into a wall, the game's collision pushes a body with collision back out. |
| `harmless on` / `harmless off` | On: touching it does not hurt players (it can still be hit). Off: it hurts again. | Both kinds. |
| `heal` | Its HP back to its maximum. | Both kinds. |
| `form N` | R. The Count only: switches him to form N (0 or 1: his first form, the cape and head; 2: his true form). The game then shows that form's body, plays `anim` on it and takes hits on it (his head in the first form). | Only on enemies made from R. The Count (`DLL_FcDracula`) with "only my AI"; refused on others. His preset switches at 60% HP, as his own transform. |
| `hitbox L, T, R, B` / `hitbox frame N` | Adds an attack box that hurts players for this frame only: from L to R px ahead of it and from T to B px below its position (negative: above), or `hitbox frame N`: box N (0 the first) of the frame its animation shows now, turned with its picture. Write it every frame it should hurt, for example `if anim_frame == 4:` then `hitbox 8, -22, 48, -16` (Hellmont's whip). | Only on clones of DLC enemies (refused on base-game enemies, which hurt through their own frames' boxes). The box hurts as the enemy's own attacks do; its body's touch is unchanged (`harmless`). A frame with no box N adds nothing. The preview shows no boxes. |
| `own state N` / `own state N, COLUMN` | R. The Count, Chimyriad, R. Queen Medusa and Ryukotsuki only (below): its own code runs its state N, as the original does, and the AI waits until it ends (then the next line runs). His states: 1 his rise (ends in his first form), 2 his teleport (COLUMN: which column of his room, 16 px each from its left edge; left out: his own random pick), 3 his backdash to an end of his room, 4 his hellfire, 5 his transform into his true form, 6 his hops (COLUMN: his hop pattern 0..4; left out: his own pick), 7 his leap, 8 his flame waves, 9 his charge, 10 his far spell (6-10: true form). State 0, his room measure, runs once by itself at his start. | Only on enemies made from those bases with "only my AI"; refused on others. R. The Count (`DLL_FcDracula`): his hops, leap and charge (6 / 7 / 9) jump with the game's gravity (turned on while they run): they start only while he stands on his room's floor with collision on (not after `walls off`). When his code can't run the state now (his room measure missing, a state of the other form, not standing on the floor), nothing happens and the AI goes on at once: test `time_in_state` before and after to fall back to script lines, as his preset does. Shown and hittable follow his own code while it runs; afterwards `harmless` decides again. The preview can't run his code: there the state is over at once. Chimyriad (`DLL_FuRyukibi`): 2 his rise to his hover height, 4 his glide (COLUMN: spot 0..15 across his room), 5 his flip (vanishes, turns upside down or back), 6 his charge and 7 his stream of 13 shots (COLUMN: 1 the left wall first, 0 the right; left out: the nearer); his room measure runs once by itself at his start; 4-7 start only at his hover height (after 2). R. Queen Medusa (`DLL_FCmedusa`): 1 one round of her own attack loop, 2 her wind-up, snakes and flight (COLUMN: the direction in degrees, 0 right, 90 down), 4 her pause with her wake look (body shown, waiting picture hidden; COLUMN: 1 her next flight goes home). Their states need no gravity: it is off while they run. Ryukotsuki (`DLL_Ryukotsu`): his form 1 moves 21 walk, 22 hop, 23 vanish (COLUMN: spot 0..7 across his room; left out: a random spot inside it; refused in a room too narrow for the spot), 24 fire breath; his form 2 moves 61 walk, 62 high and 63 low fire breath; 3 his first burst (into form 2: needs him standing at the height he was placed at, collision on) and 7 his second (into form 3, reforming where he was placed). His hop turns the game's gravity on while it runs. His copies' HP gates are off, so his HP falls past 80 % and 60 % and he can die; his bursts come only from the AI. |

> **Animations restart.** On DLC clones `anim N` and `attack N` start the animation over each time they run, and `attack N` always does on both kinds. A state that says them on every frame keeps the enemy on the animation's first picture: play them once (on entering a state, or under an `every`), then wait for `anim_done` or a time.

## A.6 Moves

| Script | In the Rules / State machine tabs | What it does |
|---|---|---|
| `move stop` | stop | Stands still (sideways; a flying enemy also stops rising or sinking). |
| `move toward player SPEED` | walk toward player | Walks sideways toward the nearest player and faces them; stops when within about SPEED + 1 px sideways. Horizontal only. |
| `move away player SPEED` | walk away from player | Walks sideways away from the nearest player. |
| `move forward SPEED` | walk forward | Goes the way it faces. A vertical speed set before is kept, so a flyer keeps drifting up or down. |
| `move home SPEED` | go back to its start | Goes back to its home (where it started); a flying enemy goes there in a straight line, up or down too. |
| `move patrol SPEED` | patrol (turns at walls) | Goes the way it faces and turns around at walls (and, when it walks, at ledges). |
| `move fly toward player SPEED` | fly toward player | Heads straight for the player, up or down too, when it flies (gravity off, or a flyer). A walker with gravity on goes only sideways. |
| `move hover SPEED` | hover in place | Holds it in place, in the air too (sets both speeds to 0 every frame; the speed is needed but not used): use it with gravity off. |

- Only one movement setting is in force at a time: the latest `move`.
- `move` turns the enemy toward where it goes (toward, away, home, fly toward), and patrol turns it at walls.
- `leash R` limits every move sideways to R px from home.
- Flying or walking: a walker with gravity on moves sideways only; `gravity off` (or a flyer) lets `home` and `fly toward player` move it up and down too.
- `move path [SPEED]` (in the Rules / State machine tabs: "follow its patrol path"): along the patrol path the level links to this placement (the Level Editor's Paths layer), pausing at each point and turning at its ends as the path says; SPEED px a frame, left out or 0: the path's own speed. Each frame of `move path` is one step of the path, so it picks up where it left off. With no path it stands (so does the preview). Only enemies made from base-game enemies (not bosses): a DLC base's AI runs in its own module, which has no paths. On a copy with "plus mine" the path walks it until your AI's first `move`, and comes back only with `move path` (for example `if has_path: move path` in its calm state).

## A.7 Projectiles (shoot)

The names `shoot` takes. Each comes from a DLC's shot code, so **the players need that DLC installed**; without it nothing is fired. They work on DLC clones and on base-game enemies alike.

| Name | Needs the DLC |
|---|---|
| `"axe"` | Origins |
| `"fireball"` | Origins |
| `"bone"` | Origins |
| `"dracula fire"` | Origins |
| `"dracula wave"` | Origins |
| `"legion fire"` | The One Who is Many |
| `"legion body"` | The One Who is Many |
| `"legion laser"` | The One Who is Many |
| `"fly swarm"` | Lord of Flies |
| `"medusa snake"` | Origins |
| `"mummy bandage"` | Origins |
| `"sickle"` | Origins |
| `"fish head spit"` | The One Who is Many |
| `"ukoback fire"` | The One Who is Many |
| `"slogra spear"` | Lord of Flies |
| `"gaibon fire"` | Lord of Flies |
| `"fugu shot"` | Legend of Fuma |
| `"dokugan eye"` | Legend of Fuma |
| `"oxocutioner soul"` | Legend of Fuma |
| `"oxocutioner pillar"` | Legend of Fuma |
| `"chimyriad shot"` | Legend of Fuma |
| `"ryukotsuki fire"` | Legend of Fuma |
| `"ryukotsuki rock"` | Legend of Fuma |
| `"dokugan bomb"` | Legend of Fuma |
| `"ryukotsuki fan"` | Legend of Fuma |
| `"ryukotsuki fan lead"` | Legend of Fuma |

Some are sent as their own enemy sends them. `"ryukotsuki fan"` and `"ryukotsuki fan lead"` (Ryukotsuki's fan: the lead one is big and makes its sound) fly at 150 px/s along the `angle` you give, whatever their speed, and bounce off walls and floors twice (three times on Hard); `"ryukotsuki fire"` is his breath, straight ahead. `"ryukotsuki rock"` is a blade dropped over the player: its `from X, Y` counts X from the player's x (not turned with the enemy's facing) and Y down from the enemy's own position. `"oxocutioner pillar"` is the Oxocutioner's pillar as he sends it (the same blade); `"oxocutioner soul"` is only his souls' object: without his own code it is not thrown.

## A.8 AI modes

| Mode (in the Enemy Maker) | What runs | Which enemies |
|---|---|---|
| Its base's own AI | The enemy acts exactly like its base: no script runs. | Every enemy. |
| Its base's AI plus mine | The base's own AI runs first each frame, then yours. Good for extra attacks on a timer. Once your AI says `move`, your movement setting wins over its own; its own attacks still happen. | Every enemy. |
| Only my AI | Only your AI runs. The base's code still draws it, takes hits and dies (its death runs as its own), and it still hurts players by touch. | Every DLC clone; of the base-game enemies only Zombie, Skeleton, Axe Knight, Bat, Imp, Moldy Corpse, Frozen Shade, Amalaric Sniper, Fire Demon, Thunder Demon, Sea Demon (the others show it greyed out). |

- Base-game enemies without collision of their own ignore `walls`, `gravity` and `jump`: Witch, Specter, Ghost, Imp, Aliorumnas, Fire Demon, Thunder Demon, Sea Demon, Spittle Bone, Frozen Shade, White Dragon, Amalaric Sniper, Bat, Ectoplasm, Harpy.
- DLC bases whose own code never turns their body (face / turn change only the AI's direction): R. Phantom Bat, R. Queen Medusa, the Fire Pillar, Peepilliary, Beelzebub, Legion; on Legion `anim` and an attack's animation show nothing either.
- Base-game enemies whose picture never turns: the Spittle Bone, the Treant.
- With the Creature (base game) there is no 8 px a frame cap on speed.

## A.9 attack own (base-game enemies only)

`attack own` starts the base-game enemy's **own** attack N (1 when left out), so the game's own code makes its real projectile with its own timing. Only these enemies have one; the AI check refuses it on every other enemy, and on DLC clones. "Both modes" is plus mine and only my AI; where the table says "plus mine only", the attack needs its own AI running (it is refused with "only my AI"). The engine also refuses it, without stopping the AI, while the enemy is dying or not there yet, while that attack is already under way, and over the shot caps (it counts as a shot).

| Enemy | Script | Works with | What it does |
|---|---|---|---|
| Skeleton | `attack own` | both modes | Throws its own bone: the game's bone, made by the Skeleton's own code at frame 31 of its throw (animation 1). Beside its own AI it starts only while it walks (not while it rises, throws, is hurt or in the air); it turns to the player first and stands while it throws (the engine stands it at once; its own throw stops it at frame 19). |
| Axe Knight | `attack own 1` | both modes | Throws its own axe, its first throw: animation 1 (once) and the axe made by the Axe Knight's own code at frame 43, flying straight ahead at 150 px/s from lower down than its second throw's. Beside its own AI it starts only while it patrols or approaches (not while it attacks, is hurt or in the air); it turns to the player first and stands while it throws, then goes back to approaching, as after its own throw. |
|  | `attack own 2` | both modes | Throws its own axe straight, its second throw: animation 2 (once) and the axe made by the Axe Knight's own code at frame 20, flying straight ahead at 150 px/s. Beside its own AI it starts only while it patrols or approaches (not while it attacks, is hurt or in the air); it turns to the player first and stands while it throws, then goes back to approaching, as after its own throw. |
|  | `attack own 3` | both modes | Lobs its own axe, its third throw: animation 2 (once) and the axe made by the Axe Knight's own code at frame 20, thrown up in an arc (70 px/s ahead, 200 px/s up). Beside its own AI it starts only while it patrols or approaches (not while it attacks, is hurt or in the air); it turns to the player first and stands while it throws, then goes back to approaching, as after its own throw. |
| Skeleton Gunman | `attack own` | plus mine only | Fires its own bullet at once (its animation stays the one its own AI plays). |
| Merman | `attack own` | plus mine only | Starts its own spit: it stops for its own wind-up (animation 1, about 1.85 s), spits at its end and backs off for 0.8 s, then recovers (animation 2). Beside its own AI it starts only while it wanders or walks (not while it attacks; it has no hurt state). |
| Malachi | `attack own` | plus mine only | Starts its own spell: its own attack (state 3, its animations 2 and 3), the spell on its own timer about 0.9 s in. Beside its own AI it starts only while it waits between its hops; it stands while it casts. |
| Nova Skeleton | `attack own` | plus mine only | Fires its own beam at once (its animation stays the one its own AI plays). |
| Man-eating Plant | `attack own 1` | plus mine only | Spits one of its own seeds at once (its animation stays its own; the seed counts toward its own volley of three). |
|  | `attack own 2` | plus mine only | Makes its own second attack's object at once (its animation stays its own; it counts toward its own volley). |
| Frozen Shade | `attack own 1` | plus mine only | Starts its own ice shot: it stops (the engine stands it at once, where its own code slows it to a stop) and fires a few frames later (no animation of its own), then rests about 5 s; your moves come back after 5 s, the engine's limit, before its rest is quite over. Beside its own AI it starts only while it floats (not while it turns or attacks; it has no hurt state). |
|  | `attack own 2` | plus mine only | Starts its own frost breath: it slows to a stop (the engine stands it at once), plays its animation 1, and at its frame 187 breathes (effect 70, sound 70) at the player for 2 s, then animation 3. Beside its own AI it starts only while it floats (not while it turns or attacks; it has no hurt state). |
| Harpy | `attack own 1` | plus mine only | Starts its own feather volley: its own approach and wind-up, then three feathers (2 to 4 s in). Beside its own AI it starts only while it flies about the player (not while it wanders before it has noticed one, nor while it attacks; it has no hurt state). |
|  | `attack own 2` | plus mine only | Starts its own throw: its own approach to 70 px of the player, a 1 s wait, its wind-up and spin, then the load it carries thrown at 45 degrees (it carries nothing after). Beside its own AI it starts only while it carries something (carrying) and flies about the player (not while it wanders before it has noticed one, nor while it attacks; it has no hurt state). |
| Amalaric Sniper | `attack own 1` | plus mine only | Starts its own aimed shot: animation 2, the bullet at frame 53. Beside its own AI it starts only while it stands aiming (not while it attacks or moves; it has no hurt state). |
|  | `attack own 2` | plus mine only | Starts its own special: it tips for 5 frames, then animation 5 and 16 shots of its own all round it that spin out and fade, then 1 s before it aims again. Beside its own AI it starts only while it stands aiming (not while it attacks or moves; it has no hurt state). |
| Moldy Corpse | `attack own` | plus mine only | Starts its own gas breath: animation 7, the gas at frame 11. Beside its own AI it starts only while it walks (not while it attacks or is in the air; it has no hurt state). |
| Imp | `attack own 1` | both modes | Starts its own shot: it turns, slows down while its bobbing fades for 0.5 s, stops and fires its own projectile, waits 1.5 s, then drifts back a little. Beside its own AI it starts only while it flies about (not while it attacks; it has no hurt state). |
|  | `attack own 2` | both modes | Starts its own swoop: it backs off from the player, slowing, for 0.75 s (a sound), then speeds at the spot where the player stood until it passes it, and brakes for 1 s with a slight rise. Beside its own AI it starts only while it flies about (not while it attacks; it has no hurt state). |
|  | `attack own 3` | both modes | Starts its own grab: it stops bobbing (a sound), wiggles for 1.2 s, pushes sideways, up and across for 0.7 s each, then dives at the player for up to 4 s; within 10 px it catches them (a sound) and holds on until they mash free (10 presses) or 3 s pass, or it is hit. Beside its own AI it starts only while it flies about (not while it attacks; it has no hurt state). |
| Fire Demon | `attack own 1` | plus mine only | Starts its own close attack: it closes in to 30-75 px beside the player at their height, brakes for 0.4 s, strikes with its own attack (made by its own code) for 0.5 s, is thrown back for 0.3 s and waits 1 s, then hovers again. Beside its own AI it starts only while it hovers (not while it appears, attacks, dives or is hurt); it flies through walls. |
|  | `attack own 2` | plus mine only | Starts its own dive: half the time it first climbs above the player's far side, brakes, backs off from the player's spot for 1 s, then dives at that spot (up to 600 px/s, sound 209) and brakes back to hovering. Beside its own AI it starts only while it hovers (not while it appears, attacks, dives or is hurt); it flies through walls. |
| Sea Demon | `attack own` | plus mine only | Starts its own strike: it closes in on a spot 70-115 px beside and 70-130 px above the player, then strikes with its jointed body (its own code's, its own damage) in steps of 0.4, 0.5 and 0.3 s, then 1 s more, and hovers again. Beside its own AI it starts only while it hovers (not while it appears, attacks, dives or is hurt); it flies through walls. |
| Succubus | `attack own` | plus mine only | Starts her own leap: animation 4, a lunge of about 45 px; if her body touches the player (standing or walking) she bites: she holds on to them for 0.9 s with her own bite (its own damage and sound 193), springs back for 1 s and walks again; a miss walks again after 0.8 s (her leap's sound 194 is her approach's: play it with `sound 194`). Beside its own AI it starts only while she walks (not while disguised, attacking, hurt or in the air); she turns to the player first. |
| Gurkha Master | `attack own 1` | plus mine only | Starts its own attack A: its model's animation 4, its blade thrown out (300 px/s) and caught again by its own code, with its own sounds, then it rests. Beside its own AI it starts only while it rests between its moves (not while it walks, lunges, attacks or is hurt). |
|  | `attack own 2` | plus mine only | Starts its own attack B: its model's animation 5, a rush at 500 px/s that its own code stops at walls, with its own sounds, then it rests. Beside its own AI it starts only while it rests between its moves (not while it walks, lunges, attacks or is hurt). |
| Spittle Bone | `attack own` | plus mine only | Starts its own head shake: its spit made at its mouth and held there while its head swings 45 degrees each way for 2 s. Beside its own AI it starts only with its Spit box on, while its head rests between shakes (its own shakes also come every 7 s). |
| Lerajie | `attack own 1` | plus mine only | Starts its own shot: it turns to the player, stops and draws (animation 4 or 6), holds 2 s, lets its own arrow go (its voice and sound), recovers, then waits until the arrow is gone. Beside its own AI it starts only while it rests (not while it hops, is wary, attacks, is hurt or in the air). |
|  | `attack own 2` | plus mine only | Starts its own wary shot: it stops and draws (animation 8 or 10), holds 2 s, lets its own arrow go, recovers, waits until the arrow is gone, then is wary again. Beside its own AI it starts only while it is wary (after its hop hit a wall; not while it rests, hops, attacks or is hurt); it does not turn first. |
| Yorick | `attack own` | plus mine only | Starts its own kick: it stops, turns to the player and plays animation 1; at its 6th frame it kicks its own skull ahead (its kick sound), then walks on when the animation ends. Beside its own AI it starts only while it walks (not while it attacks, kicks, backs off or is in the air). |
| White Dragon | `attack own 1` | plus mine only | Starts its own breath: its head aims near the player for about 1 s, then its own breath streams for 1.5 s. Beside its own AI it starts only while it watches (not while it attacks or once defeated). |
|  | `attack own 2` | plus mine only | Starts its own neck swing: its head swings at the player in several quick phases. Beside its own AI it starts only while it watches (not while it attacks or once defeated). |
| Disc Armor | `attack own` | plus mine only | Starts its own disc throw: it stops, turns to the player and plays animation 2; its own disc flies out at frame 21 and comes back, it catches it (animation 3, its catch sound), then stands or backs away as its own roll says. Beside its own AI it starts only while it stands, walks or backs away (not while it throws, is dying or in the air). |
| Cave Troll | `attack own 1` | plus mine only | Starts its own close attack: it stops and turns to the player (animation 3); 0.5 s in (0.3 s on Hard) its own hit box appears just ahead of it for 1 s. Beside its own AI it starts only while it stands deciding, after a landing or an attack (not while it hops, turns, attacks or dies); it turns to the player itself. |
|  | `attack own 2` | plus mine only | Starts its own leap: it winds up (animation 5), leaps straight up, stops in the air and spins toward the player with its own hit box at its head for 0.8 s, springs back and falls, landing with its sound. Beside its own AI it starts only while it stands deciding, after a landing or an attack (not while it hops, turns, attacks or dies); it turns to the player itself. |
|  | `attack own 3` | plus mine only | Starts its own flail: it stops, turns to the player, winds up (animation 3), flails about 2 s, then 2 s more with a sound every 0.25 s and dust. Beside its own AI it starts only while it stands deciding, after a landing or an attack (not while it hops, turns, attacks or dies); it turns to the player itself. |
| Glasya Labolas | `attack own` | plus mine only | Starts its own beam: it stops and winds up (animation 17 six times, 18, then 19), then its own beam comes on about 0.9 s in, aimed by its own code ahead of it, and lasts 100/60 s. Beside its own AI it starts only while it stands idle (not while it turns, lunges, steps back, beams or is in the air); it fires the way it faces. |
| Witch | `attack own 1` | plus mine only | Starts her own spell: she flies to a spot just past the player and above them (turning first when it is behind her), stops, holds still 1.4 s, then casts (animation 1); her own spell, the game's shot, comes at its picture 19, then she floats again. Beside its own AI it starts only while she floats (not while she flies, casts or dies; she has no hurt state). |
|  | `attack own 2` | plus mine only | Starts her own floor spell: she looks for a floor up to 200 px under her; with one, her voice and her own attack on that floor, then 2 s; without one she goes straight back to floating. Beside its own AI it starts only while she floats (not while she flies, casts or dies; she has no hurt state). |
|  | `attack own 3` | plus mine only | Casts her own spell where she is: animation 1 and her own spell at its picture 19 (frame 37), then she floats again (without the 1.4 s hold and the voice of her own cast). Beside its own AI it starts only while she floats (not while she flies, casts or dies; she has no hurt state). |
| Aliorumnas | `attack own 1` | plus mine only | Sends out its own part 1 (Special 1): it settles, then its own code places, shows and sends that part (its voice, animation 5); it no longer has that part afterwards. Beside its own AI it starts only while it floats (not while it attacks or dies; it has no hurt state), and only while it still has part 1 (refused once it has sent it, or when the level turned it off). |
|  | `attack own 2` | plus mine only | Sends out its own part 2 (Special 2): it settles, then its own code places, shows and sends that part (its voice, animation 5); it no longer has that part afterwards. Beside its own AI it starts only while it floats (not while it attacks or dies; it has no hurt state), and only while it still has part 2 (refused once it has sent it, or when the level turned it off). |
|  | `attack own 3` | plus mine only | Sends out its own part 3 (Special 3): it settles, then its own code places, shows and sends that part (its voice, animation 5); it no longer has that part afterwards. Beside its own AI it starts only while it floats (not while it attacks or dies; it has no hurt state), and only while it still has part 3 (refused once it has sent it, or when the level turned it off). |
|  | `attack own 4` | plus mine only | Starts its own cast: it faces the player and stops, then animations 1, 2 (its own effect and sound) and 3 on its own body, then floats again (without the short settling its own cast has first). Beside its own AI it starts only while it floats (not while it attacks or dies; it has no hurt state). |
| Minotaur | `attack own 1` | plus mine only | Starts its own leap: animation 2 then 3, it jumps with its axe and lands (its own swing, jump and landing sounds and its own landing effects). Beside its own AI it starts only while it walks (not while it waits for a player, attacks, is hurt or dies); it turns to the player first, as its own walk does. |
|  | `attack own 2` | plus mine only | Starts its own axe thrust: animation 10 (its own sound). Beside its own AI it starts only while it walks (not while it waits for a player, attacks, is hurt or dies); it turns to the player first, as its own walk does. |
|  | `attack own 3` | plus mine only | Starts its own roar volley: animation 8; from frame 100 its own sound and six of its own shots (one a frame). Beside its own AI it starts only while it walks (not while it waits for a player, attacks, is hurt or dies); it turns to the player first, as its own walk does. |
|  | `attack own 4` | plus mine only | Starts its own breath: animation 4; its own attack object aimed at the player and held about 2 s, then switched off. Beside its own AI it starts only while it walks (not while it waits for a player, attacks, is hurt or dies); it turns to the player first, as its own walk does. |

No own attack the AI can start (they hurt by touch or by their frames' hit boxes): Zombie, Bat, Dead Warrior, Fleaman, Ghost, Une, Persephone, Treant, Peeping Eye, Ectoplasm, Buer, Mimic, Specter. Use `attack N` or `shoot` on them.

## A.10 Limits

| What | Limit |
|---|---|
| States | 32 |
| Variables | 32 per enemy |
| `every` blocks | 255 per script |
| Texts and projectile names | 255 different ones; each at most 63 characters |
| Script length | 20000 characters; 61440 bytes of compiled code |
| Expression depth | the engine's stack holds 64 values; a very nested expression is refused: split it with variables |
| Steps a frame | 2000 (a loop without `wait` goes on next frame) |
| Shots | 3 a frame and 8 in any second per enemy (`attack own` counts too); over a cap they are dropped |
| Speed | about 8 px a frame (the game's own cap; not on the Creature) |
| Jump | 1700 px high |
| `attack own N` | N from 1 to 4 (and only what the enemy has) |

## A.11 The Rules and State machine tabs

Both tabs are another way to write a script; "Edit as script" switches to the script they make (the tabs keep their own copy). How they turn into HoD Script:

- **Rules**: "At the start" actions go in a first state (`state start:` ... `goto main`); each rule becomes `if CONDITION:` in `state main:`, checked top to bottom every frame. A rule's "every N s" (not 0) adds `every N:` inside the `if`, and a chance below 100 % adds `if chance(P):`. Rules have no `go to state`.
- **State machine**: each state becomes `state NAME:`. "On entering" actions run once (an extra state NAME__loop holds the rest), "each frame" actions run every frame, "timed actions" become `every N:` (with `if chance(P):` below 100 %), and each arrow becomes `if CONDITION: goto OTHER`. The first state is the start ("start here" changes it).
- The `wait` action pauses the whole state it is in, rules included.

| Condition in the tabs | Script |
|---|---|
| always | `1` (always true) |
| distance to the nearest player | `distance(player)` |
| distance from its start | `distance(home)` |
| player is to the right by | `dx(player)` |
| player is below by | `dy(player)` |
| its HP (%) | `hp_percent` |
| seconds in this state | `time_in_state` |
| on the ground (1/0) | `on_ground` |
| wall ahead (1/0) | `wall_ahead` |
| ledge ahead (1/0) | `ledge_ahead` |
| animation ended (1/0) | `anim_done` |
| faces a player (1/0) | `facing_player` |
| players alive | `players` |

A condition is the sensor, a comparison and a number: "distance to the nearest player < 250" is `distance(player) < 250`. "players alive" is the `players` sensor, 1 or 0 in the game (A.4).

| Action in the tabs | Script (example values) |
|---|---|
| move | `move toward player 1.5` |
| face | `face player` |
| turn around | `turn` |
| jump (height px) | `jump 48` |
| gravity | `gravity off` |
| walls | `walls on` |
| stay within (px of its start) | `leash 200` |
| attack (animation) | `attack 2` |
| play animation | `anim 1` |
| shoot | `shoot "axe" speed 3 angle 20` |
| wait (s) | `wait 1` |
| go to state (state machine only) | `goto NAME` |
| its own attack (number), base-game enemies only | `attack own 1` |

## A.11b The Timeline tab

A third way to write a script: the attack patterns as **lanes** of **blocks** played left to right (a block's width is its time), in **phases**. Each lane becomes one `state`; the blocks become the lines below, in order. "Edit as script" switches to the script it makes (the timeline is kept beside it). Back on the Timeline tab the script is read back: when the timeline would write exactly that script again (numbers, names and conditions may be changed by hand) it opens editable; otherwise it opens read-only with a note naming the first line it can't show, and the script stays what runs.

- **Blocks**: Move (for a time, until a condition with an "at most", or as a setting that stays on), Wait (a fixed or random time), Wind-up and Attack (an animation for a time or until it ends; an attack can shoot, play a sound or a voice, show an effect or say something at times inside it), Cooldown, Jump (and wait for the landing), Face, Turn, Shoot, Sound, Voice, Effect, Say, a Setting, "If → lane" and "Chance → lane".
- "Until" blocks wait for their condition but never longer than their "at most" (at most 60 s), using the variable `tl_t`; the lane end "pick at random" uses `tl_r`. Lane names follow state names (A.1).
- **Phases**: a later phase starts when its condition holds, checked before each block and at each lane's end, so the running block always finishes first. A phase is never left for an earlier one, and lanes go only to lanes of their own phase.
- Marker comments (`# timeline 1`, `# phase NAME`, `# block KIND`) say where each block's lines start: keep them if you want to edit the script and go back to the timeline.
- **Graph** shows a phase's lanes as nodes: "If → lane" and "Chance → lane" blocks are solid arrows (click one to pick its block), lane ends dashed ones. Dragging from a lane's round port onto another lane adds an "If → lane" block at the end of the first. It only draws the lanes: the script is the same.

A wind-up, an attack with a sound 0.2 s into it and a cooldown, then a second phase under half HP:

```
# timeline 1
# phase calm
state slash:
    if hp_percent < 50:
        goto fury
    # block windup
    face player
    anim 2
    wait 0.4
    if hp_percent < 50:
        goto fury
    # block attack
    attack 3
    wait 0.2
    sound 98
    wait 0.8
    if hp_percent < 50:
        goto fury
    # block cooldown
    move stop
    wait 0.8
    if hp_percent < 50:
        goto fury
    # end loop
# phase rage when hp_percent < 50
state fury:
    # block attack
    attack 3
    wait 0.6
    # end loop
```

## A.12 Ready-made AIs (Start from...)

**Start from...** copies one of these into the enemy's AI, as rules or a state machine you can then change. The "like official" ones imitate official enemies with this language only (the game's own enemies are never touched); they hurt by touch, and play no animations (numbers differ per base): add `attack N` with your base's attack animation.

| Name | Group | Form | What it does |
|---|---|---|---|
| Walker | Basic | Rules | Walks back and forth, turns at walls |
| Chaser | Basic | State machine | Walks toward the nearest player when near, goes home when far |
| Flyer | Basic | Rules | Flies toward the nearest player (no gravity, through walls) |
| Floater | Basic | Rules | Floats in place and turns to face players |
| Turret | Basic | Rules | Stands still and shoots fireballs at players in range (needs Origins installed; any projectile will do) |
| Summoner | Basic | Rules | Sends a swarm of flies at players who come near, now and then (needs Lord of Flies installed) |
| Brute | Basic | State machine | Chases, attacks up close, jumps over walls |
| Two-phase boss | Basic | State machine | Two phases: walks and shoots fireballs, then faster below half HP (needs Origins installed; any projectile will do) |
| Zombie (best on R. Zombie) | Like official enemies | Rules | Wanders, then shuffles toward a player who comes within 128 px |
| Skeleton (best on R. Skeleton) | Like official enemies | Rules | Paces near its spot and lobs bones at players within 256 px (needs Origins installed) |
| Axe Armor (best on R. Axe-Man) | Like official enemies | Rules | Wakes within 256 px, keeps about 100-140 px away and throws an axe in an arc every 2.5 s (needs Origins installed) |
| Spear Guard (best on R. Black Knight) | Like official enemies | Rules | Paces slowly and charges a player who comes within 128 px |
| Bat (best on R. Vampire Bat) | Like official enemies | State machine | Hangs still until a player comes within 160 px, then swoops at them and flutters about; goes back when they leave |
| Medusa Head (best on R. Medusa) | Like official enemies | State machine | Flies across the room through walls, weaving up and down between its own height and the player's |
| Ghost (best on R. Ghost) | Like official enemies | Rules | Drifts slowly toward a player within 300 px, through walls |
| Fleaman (best on R. Hunchback) | Like official enemies | State machine | Hops at the player in quick low jumps, with a high leap now and then |
| Panther (best on R. Black Leopard) | Like official enemies | State machine | Crouches until a player comes within 150 px, then leaps at them and dashes off |
| Raven (best on R. Raven) | Like official enemies | State machine | Perches until a player comes within 160 px, dives at them, then flies back up |
| Eagle (best on R. Eagle) | Like official enemies | State machine | Flies back and forth high up on the player's side of the room, through walls |
| Bone Pillar (best on R. Dragon Cannon) | Like official enemies | Rules | Stays put and spits two fireballs at a player within 192 px (needs Origins installed) |
| Bone Dragon (best on R. Skele-Dragon) | Like official enemies | Rules | Hangs in place facing the player and breathes fireballs at them within 208 px (needs Origins installed) |
| Merman (best on R. Fish Man) | Like official enemies | State machine | Leaps up high, then walks at the player and spits fireballs (needs Origins installed) |
| Warg (best on Warg) | Like official enemies | State machine | Prowls, then charges at a player within 256 px and pounces when close |
| Slogra (best on Slogra) | Like official enemies | State machine | Stalks the player, lunges with its spear, then hops back |
| Gaibon (best on Gaibon) | Like official enemies | State machine | Flies after the player, spits fireballs down at them, then dives and flies back up (needs Origins installed) |
| Ukoback (best on Ukoback) | Like official enemies | Rules | Floats after the player and tosses fireballs down at them (needs Origins installed) |
| Giant Bat (best on R. Phantom Bat) | Like official bosses | State machine | Flutters after the player, spits fireballs and swoops at them; faster, with two fireballs, below half HP (needs Origins installed) |
| Dracula-like, simple (best on R. The Count) | Like official bosses | State machine | A simple lookalike, not his real AI (that is the copy "R. The Count" of the official AIs): stands his ground and fires three fireballs at once; below half HP he leaps about and adds a wave of flame (needs Origins installed) |
| Grim Reaper (best on R. Grim Reaper) | Like official bosses | State machine | Floats after the player through walls and dashes at them; faster below half HP |
| The Creature (best on R. The Creature) | Like official bosses | State machine | Lumbers toward the player, leaps at them when close or at a wall, and stomps |
| Legion (best on Legion) | Like official bosses | State machine | Hovers and sends bodies, fire and lasers at players, more often below half HP (needs The One Who is Many installed) |
| Beelzebub (best on Beelzebub) | Like official bosses | State machine | Hangs in the air facing the player and keeps sending fly swarms, two at a time below half HP (needs Lord of Flies installed) |

## A.13 Warnings and refusals

The AI check runs as you type. A **refusal** names the line, and the AI does not compile until it is fixed. A **warning** does not stop anything: the AI runs, but the game will do something other than the script seems to say.

| Warning | What it means |
|---|---|
| A `shoot` in a `while` loop with no `wait`. | The game fires at most 3 shots a frame and 8 a second per enemy and drops the rest. Put a `wait` in the loop. |
| A `shoot` that runs every frame (a rule or timed actions with every 0, or each-frame actions). | Only 8 a second get out. Give it an `every` of 1 s or more (the rule editor gives a new shoot rule every 1 s). |
| `move ... SPEED` with a number above 8. | The game moves an enemy at most about 8 px a frame: it goes no faster. |
| `jump` higher than 1700 px. | The engines rise no higher than that (with a strong gravity less: next row). |
| `jump` higher than its fastest jump rises under its gravity (Gravity × above 1). | It rises only that high: the warning says how high. |
| `face` / `turn` on a DLC base whose own code never turns its body. | Its art is not flipped; only the side it moves, shoots and looks for walls toward changes. |
| `face`, `turn`, `anim` or `attack` on Legion. | Legion has no body parts the engine can turn or animate: nothing shows. |
| `face` / `turn` on the Spittle Bone or the Treant. | Their picture never turns; only the AI's direction does (the Treant can visibly walk backwards). |
| `walls`, `gravity` or `jump` on a base-game enemy without collision of its own. | They do nothing on it: it flies through walls as its own code moves it. |
| "Plus mine" on the Merman, the Axe Knight or Buer, with `face player`, `face away` or a move toward / away / home. | Its own AI turns it at walls and ledges, and yours does not turn it back there, so it does not follow a player down off a ledge it turned at. |
| The same on Malachi. | Its own AI turns it at walls only (no ledges), and yours does not turn it back there. |
| Moves or jumps on Lerajie or the Skeleton Gunman. | They have no wall points: a probe 10 px ahead stops your moves; its own walk or a jump can still carry it into a wall. On Lerajie turn it yourself (`if wall_ahead: turn`). |
| "Plus mine" with `anim` / `attack N` on an enemy whose own AI moves on only at the end of its animations in some states. | Your animations are ignored there; switching animations there, or `attack N` again and again, would keep it in that state for good. |
| "Plus mine" with `walls off` on the Axe Knight, the Minotaur, Yorick, the Mimic or the Dead Warrior. | Its own AI pulls it down whenever it finds no floor, and with walls off it never finds one: it sinks through the floor. Keep walls on (or use "only my AI" where it exists). |
| "Plus mine" with `walls off` on the Skeleton. | It stays in its fall state on solid ground: no walk or throw of its own, `attack own` refused. Keep walls on. |
| "Plus mine" with `walls off` on Glasya Labolas, the Fleaman, the Cave Troll, Malachi or the Merman. | Some of its own states wait for a floor under it, which walls off never gives: it can get stuck there. Keep walls on. |
| `attack own` on an enemy that has it. | Says what its own attack does, when it may start beside its own AI, and that the engine refuses it while the enemy is dying or not there yet, while that attack is under way, and over the shot caps (it counts as a shot). |

| Refusal | What to do |
|---|---|
| `attack own` on an enemy made from a DLC base. | Only base-game enemies have an own attack the AI can start: use `shoot` or `attack N`. |
| `attack own` on a base-game enemy not in the list. | It has no attack of its own the AI can start (some hurt by touch only). |
| `attack own N` with N above its number of attacks. | Use a number it has (see the list). |
| `attack own` with "only my AI" on an attack that works beside its own AI only. | Pick "Its base's AI plus mine". |
| `spawn`. | Enemies can't create enemies in the game: shoot "fly swarm" or "legion body" for minions. |
| "there is no projectile ..." | A `shoot` name not in the projectile list (the message lists them). |
| "expected 'state NAME:' here" | A command outside a state, or a state line indented. |
| "this line is indented more than the lines above it" | Indent only after a line ending in `:`. |
| "the block after ':' is empty" | Indent the lines that belong to the `if` / `while` / `every` / state. |
| "there is no state ..." | A `goto` to a state name the script does not have. |
| "... is a built-in name" | A variable named like a sensor, function or action. |
| "this expression is nested too deeply" | Split it over several lines with variables. |

## A.14 Examples

**A walker.** Walks back and forth between walls and ledges, and turns to a player who comes close.

```
state walk:
    move patrol 1
    if distance(player) < 120 and not facing_player:
        turn
        wait 0.5
```

**A chaser.** Waits, chases a player who comes within 250 px, gives up when they are far or it is far from home.

```
state idle:
    move stop
    if distance(player) < 250:
        goto chase

state chase:
    move toward player 1.5
    if wall_ahead and on_ground:
        jump 48
    if distance(player) > 400 or distance(home) > 300:
        goto back

state back:
    move home 1
    if distance(home) < 4:
        goto idle
    if distance(player) < 200:
        goto chase
```

**A shooter.** Stands still and fires fireballs at a player in range, two at a time below half HP (needs Origins installed for the fireball).

```
state guard:
    move stop
    if distance(player) < 350:
        face player
        every 2:
            shoot "fireball" speed 3
            if hp_percent < 50:
                shoot "fireball" speed 3 angle 20
```

**A base-game "plus mine" add-on.** For an enemy made from the base game's Skeleton, with "Its base's AI plus mine": its own AI walks and throws as usual, and this adds an extra bone throw (its own attack) now and then when a player is near. It says no `move`, so its own walk stays in charge.

```
state extra:
    every 4:
        if distance(player) < 200 and chance(50):
            attack own
```
