<!-- Made by tools/docs_ai_reference.py; edit that script or tools/hodlib/luaenemy.py, not this file -->

# Everything an enemy's script can do

For looking things up. To learn it step by step: [Make your own enemy with Lua](../ENEMY_LUA_GUIDE.md).

Lengths are pixels, speeds are pixels a second, times are seconds. Words in brackets `[ ]` can be left out. A call that gives "yes / no" goes into an `if`.

### Time and states

| Call | Gives | What it does |
|---|---|---|
| `me:wait(seconds)` |  | The state stops here and goes on that many seconds later (0: next frame). Only a state (or a function it calls) can wait. |
| `me:every(seconds)` | yes / no | True when it is due: at once in a new state, then again each time that many seconds have passed. Its timer is the line it stands on: one me:every a line. |
| `me:state()` | a text | The name of the state that runs. |
| `me:time_in_state()` | a number | Seconds since this state began; in each_frame since on_enter was done. |
| `me:frame_time()` | a number | How long this frame is, in seconds. |

### Moving (kept until the next one)

| Call | Gives | What it does |
|---|---|---|
| `me:stop()` |  | Stands still. |
| `me:walk_toward(to, speed)` |  | Walks to the player, or home, and faces the way it goes. It stops when it is there. |
| `me:walk_away(from, speed)` |  | Walks away from the player. |
| `me:walk_forward(speed)` |  | Goes the way it faces. |
| `me:go_home(speed)` |  | Goes back to where it started; a flying enemy in a straight line. |
| `me:patrol(speed)` |  | Goes the way it faces and turns around at walls, at ledges and at the end of its me:leash. |
| `me:fly_toward(to, speed)` |  | Straight at the player, up and down too when it flies. |
| `me:hover()` |  | Holds its place, in the air too. |
| `me:follow_path([speed])` |  | Along the path the level gives it; without a speed at the path's own. Only copies of the game's enemies have a path. |
| `me:velocity(x, y)` |  | Moves with this speed sideways and down, without turning. An enemy made from scratch that stands on a floor keeps no downward speed from an earlier frame: to press down there, say it every frame. |
| `me:leash(pixels)` |  | It never walks farther than this from its home, to the left or right: me:patrol turns around there, every other move stops. 0: no limit. |
| `me:face(side)` |  | Turns to that side. |
| `me:turn()` |  | Turns around, once. |
| `me:jump(height)` |  | Jumps that many pixels high, at most 1700. Only when it stands on the ground. |
| `me:gravity(on)` |  | false: it floats and can fly. true: it falls again. |
| `me:walls(on)` |  | false: it goes through walls and floors. true: they stop it again. |
| `me:teleport(x, y)` |  | Moves it at once, that many pixels right and down. |
| `me:teleport_home()` |  | Back to where it started, at once. |

### Looks

| Call | Gives | What it does |
|---|---|---|
| `me:play(animation)` |  | Plays an animation from its start: once when a state begins, never each frame. |
| `me:show()` |  | Shows its picture again after me:hide. |
| `me:hide()` |  | Hides its picture. While it is hidden it can't hurt anyone or be hit. |
| `me:opacity(percent)` |  | How solid its picture is: 100 solid, 0 invisible. An invisible enemy still hurts and can be hit; a hidden one (me:hide) neither. |
| `me:rotate(degrees)` |  | Turns its picture, counter-clockwise. |
| `me:scale(size)` |  | The size of its picture: 1 is normal, 16 the most. Its boxes stay as they are. |
| `me:offset(x, y)` |  | Draws its picture that far from its body, right and down. Its boxes stay where they are. |
| `me:say(text)` |  | Shows a bubble in the preview and writes a line into the game's log. Players never see it. |

### Fighting

| Call | Gives | What it does |
|---|---|---|
| `me:attack(animation)` |  | Plays an animation. For 0.6 seconds its body and the attack boxes of its pictures hurt the player, also when it is harmless. |
| `me:attack_box(left, top, right, bottom)` |  | A box that hurts for this one frame: pixels ahead of it and below its position. Say it in every frame in which it should hurt. |
| `me:attack_box_of_frame(box)` |  | The same with a box of the picture shown now (0 the first). |
| `me:shoot(shot, [{speed = , angle = , x = , y = }])` | yes / no | Fires a shot the way it faces: me:shoot("bone", {speed = 180, angle = 20}). A speed below 0 flies backwards; angle: degrees up; x, y: where it starts, pixels ahead and below. False when one more was too many, or when it would start more than 512 pixels away (ahead or below). |
| `me:shoot_later(shot, seconds, [{speed = , angle = , x = , y = }])` | yes / no | Like me:shoot, but the shot hangs in the air that many seconds first. Only one of its own shots. One that comes after the player aims when it lets go. |
| `me:let_go(enemy, [{x = , y = }])` | yes / no | Lets go another enemy with a life of its own, by its name in the enemy's lets_go; x, y: where, pixels ahead and below. False when as many of them live as at_once allows, or when it was let go itself. It comes a moment later. Not in chapters of the game itself. |
| `me:let_go_alive(enemy)` | a number | How many of them live now, those on their way too. |
| `me:sound(sound)` | yes / no | Plays one of its own sounds, or a sound of the game by its name. False when one more was too many. |
| `me:voice(voice)` | yes / no | Says one of the game's voice lines (VX_...). False when one more was too many. |
| `me:effect(effect, [{x = , y = }])` | yes / no | Shows one of the game's small effects, at {x = , y = } from it. False when one more was too many. |
| `me:harmless(on)` |  | true: touching it doesn't hurt the player. It can still be hit. false: it hurts again. |
| `me:heal()` |  | Its HP back to full. |

### Its parts (its data's "parts": more bodies of its own, each with a place, a box and HP)

| Call | Gives | What it does |
|---|---|---|
| `me:part_move(part, number, x, y, [degrees])` |  | Puts part number (from 1) of that name so far to the right of it and below it, turned clockwise by degrees (left out: as it is). Say it in every frame in which it moves. |
| `me:part_show(part, number, on)` |  | true: it is there. false: it can't be seen, hurts nobody and can't be hit. At the start none is there. |
| `me:part_opacity(part, number, percent)` |  | How solid its picture is: 100 solid, 0 invisible. |
| `me:part_harmless(part, number, on)` |  | true: it doesn't hurt the player. It can still be hit. false: it hurts again, if it does in its data. |
| `me:part_mend(part, number)` |  | Its HP back to full; a broken one is whole again. Say it for all that shall be whole, not only for the broken ones: online they break a moment later on other PCs. |
| `me:part_play(part, number, animation)` |  | Plays an animation on it from its start. Not for one with "turned" pictures. |
| `me:part_hp(part, number)` | a number | Its HP now. 0: it is broken (also when there is no part with that number). |
| `me:part_x(part, number)` | a number | How far to the right of the enemy it is. |
| `me:part_y(part, number)` | a number | How far below the enemy it is. |
| `me:part_turn(part, number)` | a number | How far it is turned, in degrees clockwise. |
| `me:part_was_hit(part, number)` | yes / no | True in the first frame after it lost HP; lost while the script waits. For sounds and looks: decide by part_hp. |
| `me:part_was_broken(part, number)` | yes / no | True in the first frame after it lost its last HP; lost while the script waits. For sounds and looks: decide by parts_left. |
| `me:parts_left(part)` | a number | How many of that name are not broken, those not shown too. |

### Copies of the game's enemies

| Call | Gives | What it does |
|---|---|---|
| `me:own_attack(number)` | yes / no | Its original's own attack of that number. |
| `me:own_state(number, [choice])` |  | Its original's own state of that number; the state goes on when it has ended. |
| `me:own_state_running()` | yes / no | Whether such a state still runs. |
| `me:setting(name)` | a number | What the level editor set for it where it was placed, by the setting's name there (a box: 1 or 0). |
| `me:form(number)` |  | R. The Count's form (1 or 2). |

### Chance (the same on every PC of an online game)

| Call | Gives | What it does |
|---|---|---|
| `me:chance(percent)` | yes / no | True that many times in a hundred. |
| `me:random(from, to)` | a number | A number between the two. |
| `me:random_int(from, to)` | a number | A whole number from the first to the second, both included. |

### Senses

| Call | Gives | What it does |
|---|---|---|
| `me:distance(to)` | a number | Pixels to the player, or to its home. 1000000 without a player. |
| `me:dx(to)` | a number | How far to the right it is (negative: to the left). |
| `me:dy(to)` | a number | How far below it is (negative: above). |
| `me:facing_player()` | yes / no | Whether it looks at the player. |
| `me:has_player()` | yes / no | Whether there is a living player to go for. |
| `me:players()` | a number | 1 while there is a living player to go for, else 0: the game tells an enemy only of the nearest one. |
| `me:sees_player()` | yes / no | Whether no wall stands between it and the player. It doesn't matter which way it looks or how far away the player is. The preview always says true. |
| `me:on_ground()` | yes / no | Whether it stands on something. |
| `me:wall_ahead()` | yes / no | Whether a wall is right in front of it. |
| `me:ledge_ahead()` | yes / no | Whether the floor ends right in front of it, or goes down by one block or more. Half a block and slopes are no ledge. |
| `me:was_hit()` | yes / no | True in the first frame after it lost HP. Also true when your weapon touches its own attack box while that is out, though it lost no HP. Never in the preview: nobody hits it there. |
| `me:hp()` | a number | Its HP now. |
| `me:hp_percent()` | a number | Its HP in percent. |
| `me:animation_done()` | yes / no | Whether the animation has ended (a looped one never does). |
| `me:animation_frame()` | a number | The number of the picture shown now. |
| `me:vx()` | a number | Its speed to the right, pixels a second. |
| `me:vy()` | a number | Its speed down, pixels a second. |
| `me:in_water()` | yes / no | Whether it is in water. Never in the preview: it has no water. |
| `me:has_path()` | yes / no | Whether the level gives it a path (only copies of the game's enemies). |
| `me:hard_mode()` | yes / no | Whether the game is played on Hard. |
| `me:room([of])` | a number | The number of its room; of the player's or its home's with a word. |
| `me:room_left()` | a number | How far its room's left edge is (negative: to the left). |
| `me:room_right()` | a number | How far its room's right edge is. |

### Names and limits

- `to` is `"player"` or `"home"`, the place where the level put it. `side` is `"player"`, `"away"`, `"left"` or `"right"`.
- **The player** is always the nearest living one. The game tells an enemy of no other.
- **Animations, shots and sounds** of your enemy have the names you gave them on their tabs. In animation names all letters are small, and other signs become `_`: "Bite 2" is `"bite_2"`.
- **At most:** 3 shots at once and 8 in a second (`me:own_attack` counts too), 2 sounds and voices at once and 8 in a second, the same for effects. The rest is left out, and the call gives no. 480 pixels a second is the fastest the game moves an enemy.
- **A mistake that shows only while the script runs** switches the script of an enemy made from scratch off, until the game is started again: all enemies of that kind die as if beaten, also those that come later. The game's log names the state and the line.
- **Online** one player's PC decides which state an enemy goes into, and the others follow. Its values (`me.angry = true`: numbers, true and false, texts) go with it at each new state. A table in `me.something` and the script's own local variables stay on each PC: decide from the enemy's values, not from those.
- **From `hod`** an enemy's script has only: `hod.enemy`, `hod.log`, `hod.lerp`, `hod.clamp`, `hod.dist`, `hod.wall`, `hod.cell`, `hod.ray_cell`, `hod.stage_size`, `hod.is_host`, `hod.api`. What they do stands in the script API (`BEHAVIOUR_API_SPEC.md`).
- **Lua itself** is all there, with `math`, `string` and `table`. There are no files, no `os` and no coroutines.
- **`pairs` has no fixed order.** It may go through one table in another order on each PC, so never let the order decide what the enemy does. For that use a list and `ipairs`, or `for i = 1, #list do`.

### The game's own shots

`me:shoot` takes these names, and those on your enemy's Shots tab. Each one of the game belongs to a DLC: a player without that DLC sees no shot.

| DLC | Shots |
|---|---|
| Origins | `"axe"`, `"fireball"`, `"bone"`, `"dracula fire"`, `"dracula wave"`, `"medusa snake"`, `"mummy bandage"`, `"sickle"` |
| The One Who is Many | `"legion fire"`, `"legion body"`, `"legion laser"`, `"fish head spit"`, `"ukoback fire"` |
| Lord of Flies | `"fly swarm"`, `"slogra spear"`, `"gaibon fire"` |
| Legend of Fuma | `"fugu shot"`, `"dokugan eye"`, `"oxocutioner soul"`, `"oxocutioner pillar"`, `"chimyriad shot"`, `"ryukotsuki fire"`, `"ryukotsuki rock"`, `"dokugan bomb"`, `"ryukotsuki fan"`, `"ryukotsuki fan lead"` |

- `"ryukotsuki fan"` and `"ryukotsuki fan lead"` always fly at 150 pixels a second, and bounce off walls and floors twice (on Hard three times).
- `"ryukotsuki rock"` and `"oxocutioner pillar"` are blades that fall on the player: for them `x` counts from the player.
- `"oxocutioner soul"` stays where it is.

### What is different on a copy

A copy of a base-game or DLC enemy can have a script too. With an older OpenHoD some lines run only in the preview: the page marks them. A mistake that shows only while the script runs ends the script alone: the copy goes on as the enemy it is a copy of. What such a copy does:

| Choice on the page | What runs | Which enemies |
|---|---|---|
| Its base's own AI | It acts like the enemy it is a copy of. No script runs. | every copy, except of the bosses Gergoth, Puppet Master, Menace, Brauner, Death, Astarte, Dracula |
| Its base's AI plus mine | Its own AI runs first in each frame, then your script. Good for one more attack now and then. | every copy, except of the bosses Gergoth, Puppet Master, Menace, Brauner, Death, Astarte, Dracula |
| Only my AI | Only your script runs. The enemy's own code still draws it, takes hits and lets it die. | copies of DLC enemies, and of these base-game enemies: Zombie, Skeleton, Axe Knight, Bat, Imp, Moldy Corpse, Frozen Shade, Amalaric Sniper, Fire Demon, Thunder Demon, Sea Demon |

What is different from an enemy made from scratch:

| Calls | On a copy |
|---|---|
| `me:walk_toward`, `me:walk_away`, `me:walk_forward`, `me:go_home`, `me:patrol`, `me:fly_toward`, `me:hover`, `me:velocity`, `me:stop` | With "Its base's AI plus mine" its own code moves it until your script gives its first order to move. From then on yours counts. The Creature is the only one that can be faster than 480 pixels a second. |
| `me:gravity`, `me:walls`, `me:jump` | They do nothing on copies that have no collision of their own: Witch, Specter, Ghost, Imp, Aliorumnas, Fire Demon, Thunder Demon, Sea Demon, Spittle Bone, Frozen Shade, White Dragon, Amalaric Sniper, Bat, Ectoplasm, Harpy. A copy of a flying DLC enemy gets a body for walls and jumps only with `me:walls(true)`; say it in the open. |
| `me:walls` | With "Its base's AI plus mine", `me:walls(false)` lets some sink into the floor or get stuck: the Axe Knight, the Minotaur, Yorick, the Mimic, the Dead Warrior, the Skeleton, Glasya Labolas, the Fleaman, the Cave Troll, Malachi and the Merman. |
| `me:follow_path`, `me:has_path` | Copies of the game's enemies, those of the DLCs too (OpenHoD only), but not of bosses. The path is one you draw on the Level Editor's Paths layer. |
| `me:face`, `me:turn` | Some never turn their picture, only the side they walk and shoot to: R. Phantom Bat, R. Queen Medusa, the Fire Pillar, Peepilliary, Beelzebub, Legion, the Spittle Bone, the Treant. |
| `me:play`, `me:attack` | Animations have the names the page offers, or `animation_0`, `animation_1` and so on. With "Its base's AI plus mine" some ignore yours while their own code waits for one of its animations. Legion shows none. |
| `me:attack` | On a copy of a base-game enemy the boxes of the pictures themselves hurt, for as long as the animation runs. |
| `me:attack_box`, `me:attack_box_of_frame` | Copies of DLC enemies only. Copies of base-game enemies hurt with the boxes of their own pictures: use `me:attack`. |
| `me:own_attack` | Copies of base-game enemies only, see "Their own attacks". |
| `me:own_state`, `me:own_state_running`, `me:form` | Only with "Only my AI", see "Their own states". `me:form` is R. The Count's alone. |
| `me:setting` | The boxes and numbers the Level Editor shows for this enemy where you placed it, by the names they have there. |
| `me:sound` | Bosses' copies can't have sounds of their own. |

### Their own attacks

`me:own_attack(1)` starts the first attack of the enemy it is a copy of, with its real shot. "Plus mine only" means: only with "Its base's AI plus mine". It does nothing while the enemy dies or that attack still runs.

| Enemy | Call | Works with | What it does |
|---|---|---|---|
| Skeleton | `me:own_attack(1)` | both | Throws its own bone: the game's bone, made by the Skeleton's own code at frame 31 of its throw (animation 1). Beside its own AI it starts only while it walks (not while it rises, throws, is hurt or in the air); it turns to the player first and stands while it throws (the engine stands it at once; its own throw stops it at frame 19). |
| Axe Knight | `me:own_attack(1)` | both | Throws its own axe, its first throw: animation 1 (once) and the axe made by the Axe Knight's own code at frame 43, flying straight ahead at 150 px/s from lower down than its second throw's. Beside its own AI it starts only while it patrols or approaches (not while it attacks, is hurt or in the air); it turns to the player first and stands while it throws, then goes back to approaching, as after its own throw. |
|  | `me:own_attack(2)` | both | Throws its own axe straight, its second throw: animation 2 (once) and the axe made by the Axe Knight's own code at frame 20, flying straight ahead at 150 px/s. Beside its own AI it starts only while it patrols or approaches (not while it attacks, is hurt or in the air); it turns to the player first and stands while it throws, then goes back to approaching, as after its own throw. |
|  | `me:own_attack(3)` | both | Lobs its own axe, its third throw: animation 2 (once) and the axe made by the Axe Knight's own code at frame 20, thrown up in an arc (70 px/s ahead, 200 px/s up). Beside its own AI it starts only while it patrols or approaches (not while it attacks, is hurt or in the air); it turns to the player first and stands while it throws, then goes back to approaching, as after its own throw. |
| Skeleton Gunman | `me:own_attack(1)` | plus mine only | Fires its own bullet at once (its animation stays the one its own AI plays). |
| Merman | `me:own_attack(1)` | plus mine only | Starts its own spit: it stops for its own wind-up (animation 1, about 1.85 s), spits at its end and backs off for 0.8 s, then recovers (animation 2). Beside its own AI it starts only while it wanders or walks (not while it attacks; it has no hurt state). |
| Malachi | `me:own_attack(1)` | plus mine only | Starts its own spell: its own attack (state 3, its animations 2 and 3), the spell on its own timer about 0.9 s in. Beside its own AI it starts only while it waits between its hops; it stands while it casts. |
| Nova Skeleton | `me:own_attack(1)` | plus mine only | Fires its own beam at once (its animation stays the one its own AI plays). |
| Man-eating Plant | `me:own_attack(1)` | plus mine only | Spits one of its own seeds at once (its animation stays its own; the seed counts toward its own volley of three). |
|  | `me:own_attack(2)` | plus mine only | Makes its own second attack's object at once (its animation stays its own; it counts toward its own volley). |
| Frozen Shade | `me:own_attack(1)` | plus mine only | Starts its own ice shot: it stops (the engine stands it at once, where its own code slows it to a stop) and fires a few frames later (no animation of its own), then rests about 5 s; your moves come back after 5 s, the engine's limit, before its rest is quite over. Beside its own AI it starts only while it floats (not while it turns or attacks; it has no hurt state). |
|  | `me:own_attack(2)` | plus mine only | Starts its own frost breath: it slows to a stop (the engine stands it at once), plays its animation 1, and at its frame 187 breathes (effect 70, sound 70) at the player for 2 s, then animation 3. Beside its own AI it starts only while it floats (not while it turns or attacks; it has no hurt state). |
| Harpy | `me:own_attack(1)` | plus mine only | Starts its own feather volley: its own approach and wind-up, then three feathers (2 to 4 s in). Beside its own AI it starts only while it flies about the player (not while it wanders before it has noticed one, nor while it attacks; it has no hurt state). |
|  | `me:own_attack(2)` | plus mine only | Starts its own throw: its own approach to 70 px of the player, a 1 s wait, its wind-up and spin, then the load it carries thrown at 45 degrees (it carries nothing after). Beside its own AI it starts only while it carries something and flies about the player (not while it wanders before it has noticed one, nor while it attacks; it has no hurt state). |
| Amalaric Sniper | `me:own_attack(1)` | plus mine only | Starts its own aimed shot: animation 2, the bullet at frame 53. Beside its own AI it starts only while it stands aiming (not while it attacks or moves; it has no hurt state). |
|  | `me:own_attack(2)` | plus mine only | Starts its own special: it tips for 5 frames, then animation 5 and 16 shots of its own all round it that spin out and fade, then 1 s before it aims again. Beside its own AI it starts only while it stands aiming (not while it attacks or moves; it has no hurt state). |
| Moldy Corpse | `me:own_attack(1)` | plus mine only | Starts its own gas breath: animation 7, the gas at frame 11. Beside its own AI it starts only while it walks (not while it attacks or is in the air; it has no hurt state). |
| Imp | `me:own_attack(1)` | both | Starts its own shot: it turns, slows down while its bobbing fades for 0.5 s, stops and fires its own projectile, waits 1.5 s, then drifts back a little. Beside its own AI it starts only while it flies about (not while it attacks; it has no hurt state). |
|  | `me:own_attack(2)` | both | Starts its own swoop: it backs off from the player, slowing, for 0.75 s (a sound), then speeds at the spot where the player stood until it passes it, and brakes for 1 s with a slight rise. Beside its own AI it starts only while it flies about (not while it attacks; it has no hurt state). |
|  | `me:own_attack(3)` | both | Starts its own grab: it stops bobbing (a sound), wiggles for 1.2 s, pushes sideways, up and across for 0.7 s each, then dives at the player for up to 4 s; within 10 px it catches them (a sound) and holds on until they mash free (10 presses) or 3 s pass, or it is hit. Beside its own AI it starts only while it flies about (not while it attacks; it has no hurt state). |
| Fire Demon | `me:own_attack(1)` | plus mine only | Starts its own close attack: it closes in to 30-75 px beside the player at their height, brakes for 0.4 s, strikes with its own attack (made by its own code) for 0.5 s, is thrown back for 0.3 s and waits 1 s, then hovers again. Beside its own AI it starts only while it hovers (not while it appears, attacks, dives or is hurt); it flies through walls. |
|  | `me:own_attack(2)` | plus mine only | Starts its own dive: half the time it first climbs above the player's far side, brakes, backs off from the player's spot for 1 s, then dives at that spot (up to 600 px/s, sound 209) and brakes back to hovering. Beside its own AI it starts only while it hovers (not while it appears, attacks, dives or is hurt); it flies through walls. |
| Sea Demon | `me:own_attack(1)` | plus mine only | Starts its own strike: it closes in on a spot 70-115 px beside and 70-130 px above the player, then strikes with its jointed body (its own code's, its own damage) in steps of 0.4, 0.5 and 0.3 s, then 1 s more, and hovers again. Beside its own AI it starts only while it hovers (not while it appears, attacks, dives or is hurt); it flies through walls. |
| Succubus | `me:own_attack(1)` | plus mine only | Starts her own leap: animation 4, a lunge of about 45 px; if her body touches the player (standing or walking) she bites: she holds on to them for 0.9 s with her own bite (its own damage and sound 193), springs back for 1 s and walks again; a miss walks again after 0.8 s (her leap's sound 194 is her approach's: play it with `me:sound(194)`). Beside its own AI it starts only while she walks (not while disguised, attacking, hurt or in the air); she turns to the player first. |
| Gurkha Master | `me:own_attack(1)` | plus mine only | Starts its own attack A: its model's animation 4, its blade thrown out (300 px/s) and caught again by its own code, with its own sounds, then it rests. Beside its own AI it starts only while it rests between its moves (not while it walks, lunges, attacks or is hurt). |
|  | `me:own_attack(2)` | plus mine only | Starts its own attack B: its model's animation 5, a rush at 500 px/s that its own code stops at walls, with its own sounds, then it rests. Beside its own AI it starts only while it rests between its moves (not while it walks, lunges, attacks or is hurt). |
| Spittle Bone | `me:own_attack(1)` | plus mine only | Starts its own head shake: its spit made at its mouth and held there while its head swings 45 degrees each way for 2 s. Beside its own AI it starts only with its Spit box on, while its head rests between shakes (its own shakes also come every 7 s). |
| Lerajie | `me:own_attack(1)` | plus mine only | Starts its own shot: it turns to the player, stops and draws (animation 4 or 6), holds 2 s, lets its own arrow go (its voice and sound), recovers, then waits until the arrow is gone. Beside its own AI it starts only while it rests (not while it hops, is wary, attacks, is hurt or in the air). |
|  | `me:own_attack(2)` | plus mine only | Starts its own wary shot: it stops and draws (animation 8 or 10), holds 2 s, lets its own arrow go, recovers, waits until the arrow is gone, then is wary again. Beside its own AI it starts only while it is wary (after its hop hit a wall; not while it rests, hops, attacks or is hurt); it does not turn first. |
| Yorick | `me:own_attack(1)` | plus mine only | Starts its own kick: it stops, turns to the player and plays animation 1; at its 6th frame it kicks its own skull ahead (its kick sound), then walks on when the animation ends. Beside its own AI it starts only while it walks (not while it attacks, kicks, backs off or is in the air). |
| White Dragon | `me:own_attack(1)` | plus mine only | Starts its own breath: its head aims near the player for about 1 s, then its own breath streams for 1.5 s. Beside its own AI it starts only while it watches (not while it attacks or once defeated). |
|  | `me:own_attack(2)` | plus mine only | Starts its own neck swing: its head swings at the player in several quick phases. Beside its own AI it starts only while it watches (not while it attacks or once defeated). |
| Disc Armor | `me:own_attack(1)` | plus mine only | Starts its own disc throw: it stops, turns to the player and plays animation 2; its own disc flies out at frame 21 and comes back, it catches it (animation 3, its catch sound), then stands or backs away as its own roll says. Beside its own AI it starts only while it stands, walks or backs away (not while it throws, is dying or in the air). |
| Cave Troll | `me:own_attack(1)` | plus mine only | Starts its own close attack: it stops and turns to the player (animation 3); 0.5 s in (0.3 s on Hard) its own hit box appears just ahead of it for 1 s. Beside its own AI it starts only while it stands deciding, after a landing or an attack (not while it hops, turns, attacks or dies); it turns to the player itself. |
|  | `me:own_attack(2)` | plus mine only | Starts its own leap: it winds up (animation 5), leaps straight up, stops in the air and spins toward the player with its own hit box at its head for 0.8 s, springs back and falls, landing with its sound. Beside its own AI it starts only while it stands deciding, after a landing or an attack (not while it hops, turns, attacks or dies); it turns to the player itself. |
|  | `me:own_attack(3)` | plus mine only | Starts its own flail: it stops, turns to the player, winds up (animation 3), flails about 2 s, then 2 s more with a sound every 0.25 s and dust. Beside its own AI it starts only while it stands deciding, after a landing or an attack (not while it hops, turns, attacks or dies); it turns to the player itself. |
| Glasya Labolas | `me:own_attack(1)` | plus mine only | Starts its own beam: it stops and winds up (animation 17 six times, 18, then 19), then its own beam comes on about 0.9 s in, aimed by its own code ahead of it, and lasts 100/60 s. Beside its own AI it starts only while it stands idle (not while it turns, lunges, steps back, beams or is in the air); it fires the way it faces. |
| Witch | `me:own_attack(1)` | plus mine only | Starts her own spell: she flies to a spot just past the player and above them (turning first when it is behind her), stops, holds still 1.4 s, then casts (animation 1); her own spell, the game's shot, comes at its picture 19, then she floats again. Beside its own AI it starts only while she floats (not while she flies, casts or dies; she has no hurt state). |
|  | `me:own_attack(2)` | plus mine only | Starts her own floor spell: she looks for a floor up to 200 px under her; with one, her voice and her own attack on that floor, then 2 s; without one she goes straight back to floating. Beside its own AI it starts only while she floats (not while she flies, casts or dies; she has no hurt state). |
|  | `me:own_attack(3)` | plus mine only | Casts her own spell where she is: animation 1 and her own spell at its picture 19 (frame 37), then she floats again (without the 1.4 s hold and the voice of her own cast). Beside its own AI it starts only while she floats (not while she flies, casts or dies; she has no hurt state). |
| Aliorumnas | `me:own_attack(1)` | plus mine only | Sends out its own part 1 (Special 1): it settles, then its own code places, shows and sends that part (its voice, animation 5); it no longer has that part afterwards. Beside its own AI it starts only while it floats (not while it attacks or dies; it has no hurt state), and only while it still has part 1 (refused once it has sent it, or when the level turned it off). |
|  | `me:own_attack(2)` | plus mine only | Sends out its own part 2 (Special 2): it settles, then its own code places, shows and sends that part (its voice, animation 5); it no longer has that part afterwards. Beside its own AI it starts only while it floats (not while it attacks or dies; it has no hurt state), and only while it still has part 2 (refused once it has sent it, or when the level turned it off). |
|  | `me:own_attack(3)` | plus mine only | Sends out its own part 3 (Special 3): it settles, then its own code places, shows and sends that part (its voice, animation 5); it no longer has that part afterwards. Beside its own AI it starts only while it floats (not while it attacks or dies; it has no hurt state), and only while it still has part 3 (refused once it has sent it, or when the level turned it off). |
|  | `me:own_attack(4)` | plus mine only | Starts its own cast: it faces the player and stops, then animations 1, 2 (its own effect and sound) and 3 on its own body, then floats again (without the short settling its own cast has first). Beside its own AI it starts only while it floats (not while it attacks or dies; it has no hurt state). |
| Minotaur | `me:own_attack(1)` | plus mine only | Starts its own leap: animation 2 then 3, it jumps with its axe and lands (its own swing, jump and landing sounds and its own landing effects). Beside its own AI it starts only while it walks (not while it waits for a player, attacks, is hurt or dies); it turns to the player first, as its own walk does. |
|  | `me:own_attack(2)` | plus mine only | Starts its own axe thrust: animation 10 (its own sound). Beside its own AI it starts only while it walks (not while it waits for a player, attacks, is hurt or dies); it turns to the player first, as its own walk does. |
|  | `me:own_attack(3)` | plus mine only | Starts its own roar volley: animation 8; from frame 100 its own sound and six of its own shots (one a frame). Beside its own AI it starts only while it walks (not while it waits for a player, attacks, is hurt or dies); it turns to the player first, as its own walk does. |
|  | `me:own_attack(4)` | plus mine only | Starts its own breath: animation 4; its own attack object aimed at the player and held about 2 s, then switched off. Beside its own AI it starts only while it walks (not while it waits for a player, attacks, is hurt or dies); it turns to the player first, as its own walk does. |

These have none: Zombie, Bat, Dead Warrior, Fleaman, Ghost, Une, Persephone, Treant, Peeping Eye, Ectoplasm, Buer, Mimic, Specter. Use `me:attack` or `me:shoot`.

### Their own states

`me:own_state(number, choice)` lets these four do one of their own moves. The script goes on when it has ended. The preview can't show it: there it is over at once.

| Enemy | Numbers |
|---|---|
| R. The Count | 1 he rises, 2 he teleports (choice: the column of his room, 16 pixels each), 3 he dashes back to an end of his room, 4 hellfire, 5 he turns into his true form, 6 he hops (choice: the pattern, 0 to 4), 7 he leaps, 8 flame waves, 9 he charges, 10 his far spell. 6 to 10 need his true form, and 6, 7 and 9 the floor. |
| Chimyriad | 2 it rises to its height, 4 it glides (choice: the spot, 0 to 15), 5 it flips over, 6 it charges, 7 a stream of 13 shots (choice for 6 and 7: 1 the left wall first, 0 the right). 4 to 7 only after 2. |
| R. Queen Medusa | 1 one round of her own attacks, 2 snakes and flight (choice: the direction in degrees, 0 right, 90 down), 4 she pauses (choice: 1 her next flight goes home). |
| Ryukotsuki | 21 walk, 22 hop, 23 vanish (choice: the spot, 0 to 7), 24 fire breath, 3 the burst into his second form; in that form 61 walk, 62 high and 63 low fire breath, 7 the burst into his third. |

### Ready-made AIs

**Start from…** beside the tabs puts one of these into your enemy, as rules or as a state machine. You can then change it, there or in Lua.

| Name | Kind | What it does |
|---|---|---|
| Walker | Basic | Walks back and forth, turns at walls |
| Chaser | Basic | Walks toward the nearest player when near, goes home when far |
| Flyer | Basic | Flies toward the nearest player (no gravity, through walls) |
| Floater | Basic | Floats in place and turns to face players |
| Turret | Basic | Stands still and shoots fireballs at players in range (needs Origins installed; any projectile will do) |
| Summoner | Basic | Sends a swarm of flies at players who come near, now and then (needs Lord of Flies installed) |
| Brute | Basic | Chases, attacks up close, jumps over walls |
| Two-phase boss | Basic | Two phases: walks and shoots fireballs, then faster below half HP (needs Origins installed; any projectile will do) |
| Zombie (best on R. Zombie) | Like the game's enemies | Wanders, then shuffles toward a player who comes within 128 px |
| Skeleton (best on R. Skeleton) | Like the game's enemies | Paces near its spot and lobs bones at players within 256 px (needs Origins installed) |
| Axe Armor (best on R. Axe-Man) | Like the game's enemies | Wakes within 256 px, keeps about 100-140 px away and throws an axe in an arc every 2.5 s (needs Origins installed) |
| Spear Guard (best on R. Black Knight) | Like the game's enemies | Paces slowly and charges a player who comes within 128 px |
| Bat (best on R. Vampire Bat) | Like the game's enemies | Hangs still until a player comes within 160 px, then swoops at them and flutters about; goes back when they leave |
| Medusa Head (best on R. Medusa) | Like the game's enemies | Flies across the room through walls, weaving up and down between its own height and the player's |
| Ghost (best on R. Ghost) | Like the game's enemies | Drifts slowly toward a player within 300 px, through walls |
| Fleaman (best on R. Hunchback) | Like the game's enemies | Hops at the player in quick low jumps, with a high leap now and then |
| Panther (best on R. Black Leopard) | Like the game's enemies | Crouches until a player comes within 150 px, then leaps at them and dashes off |
| Raven (best on R. Raven) | Like the game's enemies | Perches until a player comes within 160 px, dives at them, then flies back up |
| Eagle (best on R. Eagle) | Like the game's enemies | Flies back and forth high up on the player's side of the room, through walls |
| Bone Pillar (best on R. Dragon Cannon) | Like the game's enemies | Stays put and spits two fireballs at a player within 192 px (needs Origins installed) |
| Bone Dragon (best on R. Skele-Dragon) | Like the game's enemies | Hangs in place facing the player and breathes fireballs at them within 208 px (needs Origins installed) |
| Merman (best on R. Fish Man) | Like the game's enemies | Leaps up high, then walks at the player and spits fireballs (needs Origins installed) |
| Warg (best on Warg) | Like the game's enemies | Prowls, then charges at a player within 256 px and pounces when close |
| Slogra (best on Slogra) | Like the game's enemies | Stalks the player, lunges with its spear, then hops back |
| Gaibon (best on Gaibon) | Like the game's enemies | Flies after the player, spits fireballs down at them, then dives and flies back up (needs Origins installed) |
| Ukoback (best on Ukoback) | Like the game's enemies | Floats after the player and tosses fireballs down at them (needs Origins installed) |
| Giant Bat (best on R. Phantom Bat) | Like the game's bosses | Flutters after the player, spits fireballs and swoops at them; faster, with two fireballs, below half HP (needs Origins installed) |
| Dracula-like, simple (best on R. The Count) | Like the game's bosses | A simple lookalike, not his real AI (that is the copy "R. The Count" of the official AIs): stands his ground and fires three fireballs at once; below half HP he leaps about and adds a wave of flame (needs Origins installed) |
| Grim Reaper (best on R. Grim Reaper) | Like the game's bosses | Floats after the player through walls and dashes at them; faster below half HP |
| The Creature (best on R. The Creature) | Like the game's bosses | Lumbers toward the player, leaps at them when close or at a wall, and stomps |
| Legion (best on Legion) | Like the game's bosses | Hovers and sends bodies, fire and lasers at players, more often below half HP (needs The One Who is Many installed) |
| Beelzebub (best on Beelzebub) | Like the game's bosses | Hangs in the air facing the player and keeps sending fly swarms, two at a time below half HP (needs Lord of Flies installed) |

### The pages without code

- **Rules**, **State machine** and **Timeline** make a script too. "The same in Lua" shows it, and "Change it in Lua" goes on with it on the Script page.
- A script opens on one of them when the page can show all of it. If not, the page names the line, and your script stays as it is.
- The Timeline writes comments such as `-- timeline 1` and `-- block move` into the script. Keep them if you want to go back to it.

### For makers of mods

- A mod of format 2 can bring an enemy made from scratch, with a script of its own: `HODMOD_REFERENCE_FOR_AI.md`, 9.0c.
- WebAssembly imports the same calls as `me_<call>`. Online its memory stays on each PC.
- It can raise the limits above for its enemy: `shots_a_frame`, `shots_a_second`, `sounds_a_frame`, `sounds_a_second`, `effects_a_frame`, `effects_a_second`, `attack_boxes_a_frame`, `attack_boxes_a_second`. A box is there for one frame, so `attack_boxes_a_second` is for 60 frames: at 120 FPS a second has twice as many of them, at 30 half as many.
