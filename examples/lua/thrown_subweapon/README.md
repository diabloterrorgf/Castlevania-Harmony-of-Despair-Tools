# A thrown sub-weapon as a Lua actor

A new sub-weapon whose throw is a Lua script: a spinning star that hits through the game's own collider and bursts on a wall,
a floor or its first hit. `hodmod.json` and `main.lua` are a whole mod in format 2 (OpenHoD). It is a pattern to copy, not a finished
mod. Its picture comes from the player's own Rusty (PC-98) disk image; the Rusty mod itself is Dana's.

## How it works

1. **The item.** `items` in `hodmod.json` has the sub-weapon `blade`: a copy of the Knife with its own power, MP cost and `art`.
   `characters` lists who may use it. The script finds it with `hod.item("blade")`, never by a number.
2. **The cast.** `hod.claim_skill{item = BLADE, result = "handled"}` answers every cast of it "handled": the game plays the throw
   pose and spends the MP, but makes no knife.
3. **The throw frame.** At the moment the game would have made its object, the engine sends `cast_fire(p, e)`: `e.x` and `e.y` are
   the place (stage pixels), `e.dir` the facing (1 or -1), `e.level` the level. It comes in the cast's own frame, so a hit can't cut
   it short.
4. **The actor.** The script keeps a Lua table per blade and moves it in `after_update` (each player's update, on every machine).
   `hod.wall` and `hod.floor_push` stop it. `hod.strike` makes the hit each frame on the thrower's machine (`repeat` = the
   blade's life: each enemy is hit once per throw; `key` is another number for each blade, so the next throw hits again at once); the `hit` event, whose 5th argument is the strike, says it hit.
   `hod.skill_power(p, BLADE, level)` gives the item's own power. `hod.draw` draws it (`angle` spins it, `flip` turns it).
5. **Mastery.** `hod.add_mastery(p, BLADE, 1)` on a hit, as the game gives its own sub-weapons.
6. **Online.** Every machine runs the cast (a remote player's copy too) and gets `cast_fire`, so every screen draws the blade; only
   the thrower's machine makes hits (`p.is_local`), as with the game's own shots. A hit is seen only there, so on other screens the
   blade flies on to a wall, the floor or the end of its life; send a `hod.net` message from the thrower if they must burst it too.

A sound: make a bank with a `rom-sound` recipe, name it in `sounds`, load it with `hod.sound_bank` and play its cue where the blade
is made; `examples/script_features/oos_art` does the first three.

## Try it

```
hodtools test examples/lua/thrown_subweapon
hodtools pack examples/lua/thrown_subweapon -o thrown.hodmod
hodtools check thrown.hodmod
```

`tests/throw.json` throws it once (the `cast` step) and checks that it hits, flies on and bursts.

## Rusty's four

| Sub-weapon (Dana's module) | As a script |
| --- | --- |
| Chappy, the owl (`Wing`) | This example's actor with PAGE1's bird frames 17-28 (her flight) and its own path: `hod.nearest_enemy` or `hod.enemy_boxes` to steer, `target = enemy` on `hod.strike` to hit that enemy's nearest box |
| Mind Slasher (`Bomb`) | This example's actor with her blade or bomb frames; for an arc add your own gravity to a `vy`; the burst (PAGE2 38-50) as a wider `hod.strike` for a few frames |
| Time Slow (`Hour`) | No actor: `cast` (or the claim) + `hod.modifier{stat = "speed"}` for 8 s + 0.5 s a level, the faster whip with `hod.motion_map` / `hod.weapon_clip`, a timer that calls `hod.add_mastery` once a second |
| Shadow Dance (`Shld`) | No actor: a `hurt` handler that answers `{cancel = true}` for her while it lasts (4 s + 0.3 s a level), the afterimages from `hod.body_history` drawn with `hod.draw(hod.body_sprite(p), ...)`, mastery as Time Slow |

Each of the four is the mod's own item, so each needs a claim (or a `cast` handler answering "handled"); the buffs can
start in the `cast` event itself or in `cast_fire` (both come in the same frame).

## Checked

Offline only: the test above, and the install of its item and art with a real Rusty disk image (`tools/hodlib/test_example_packages.py`;
the English patch's release). The events and calls themselves were game-tested on the proxy in 2026-12; this mod was not run in the game.
