# A thrown sub-weapon as a Lua actor

`main.lua` is a worked example for porting a compiled sub-weapon shot module (Rusty's four, Dana's request 9) to a
script. It throws a spinning blade drawn from Rusty's PC-98 art, hits through the game's own collider and bursts on a
wall, a floor or its first hit. It is a pattern to copy, not a finished mod: the Rusty mod itself is Dana's.

It needs a HoD proxy after 0.6.1 (the `cast_fire` event). Everything else it calls is older.

## How it works

1. **The item.** The sub-weapon is the mod's own `subweapon` row (`item_slots`: a base row with its own MP cost and
   ATK). The loader tells the engine the row is the mod's (claimed "refuse" until the script claims it), and the
   `items` data file gives the script this start's item id.
2. **The cast.** `hod.claim_skill{kind = "subweapon", index = ..., result = "handled"}` answers every cast of that row
   "handled": the game plays the throw pose and spends the row's MP, but makes no native object.
3. **The throw frame.** At the moment the game would have made its object, the engine sends
   `cast_fire(p, kind, index, level, x, y, dir)`: the place (the point the game's launcher took, stage pixels) and
   facing (1 or -1). The game makes a sub-weapon's object inside the cast itself, so `cast_fire` comes in the cast's
   own frame (game-tested 2026-12-04: standing, crouching and in a jump) and a hit can't cut it short.
4. **The actor.** The script keeps a Lua table per blade and moves it in `after_update` (each player's update, on every
   machine). `hod.wall` and `hod.floor_push` stop it. `hod.strike` makes the hit each frame on the thrower's machine
   (`key = 0` with `repeat` = the blade's life: each enemy is hit once per throw); the `hit` event, whose 5th argument
   is the strike, says it hit. `hod.skill_power` gives the row's own power at the cast's level. `hod.draw` draws it
   (`angle` spins it, `flip` turns it).
5. **Mastery.** `hod.add_mastery(p, "subweapon", index, 1)` on a hit, as the game gives its own sub-weapons.
6. **Online.** Every machine runs the cast (a remote player's copy too) and gets `cast_fire`, so every screen draws the
   blade; only the thrower's machine makes hits (`p.is_local`), as with the game's own shots. A hit is seen only there
   (the `hit` event), so on other screens the blade flies on to a wall, the floor or the end of its life;
   send a `hod.net` message from the thrower if the other screens must burst it too.

## The manifest pieces

Placeholders in `<>`. The resources block for the PC-98 disk is in `docs/research/PC98_RUSTY_FORMATS.md` section 7;
take `PAGE2.TBL` and `PAGE2.DAT` from it too.

```json
"needs": ["item-slots", "behaviour", "pc98-convert", "..."],
"item_slots": [{"uuid": "<blade item uuid>", "id": "blade", "kind": "subweapon", "tested_index": 20,
                "from": "<a sub-weapon table>", "from_sha256": "<its sha256>", "row": 0,
                "set": [["<the MP cost's offset>", "u16", 30]], "text": {"en": ["Blade", "Thrown blade."]}}],
"recipes": [{"kind": "rom-sprite", "output": "p_rusty_sw.opd", "params": {
  "rom": "PC98-RUSTY",
  "sources": {"p2": {"format": "pc98-tbl", "tbl": "PAGE2.TBL", "rgb": "BG1.RGB", "origin": "center"}},
  "template": {"opd": "opd/skill/rbc/p_rbc08.opd", "csr": "opd/skill/rbc/f_rbc08.csr", "col": "opd/skill/rbc/c_rbc08.col"},
  "sprites": [{"opd": "p_rusty_sw.opd", "pages": "f_rusty_sw", "col": "c_rsw00.col", "to": "package:data/rusty/",
               "pack": "rows", "palettes": [{"src": "p2"}],
               "frames": [{"src": "p2", "frame": 51}, {"src": "p2", "frame": 40}, {"src": "p2", "frame": 41},
                          {"src": "p2", "frame": 42}, {"src": "p2", "frame": 43}]}]}}],
"behaviour": {"api": 1, "scripts": [{"id": "main", "lua": "files/behaviour/main.lua"}],
              "items": {"blade": {"item": "<blade item uuid>"}}}
```

Check every key against `docs/HODMOD_REFERENCE_FOR_AI.md` (sections 2, 7.4 and 10.3) and
`docs/research/ITEM_SLOTS_SPEC.md` section 5 before packing: this block shows
which pieces a sub-weapon needs, `hodtools check` says whether they are written right. The sounds come from
`rom-sound` (`pc98-voice` / `pc98-pps`, section 7.5) as a bank the script loads with `hod.sound_bank`.

## Rusty's four

| Sub-weapon (Dana's module) | As a script |
| --- | --- |
| Chappy, the owl (`Wing`) | This example's actor with PAGE1's bird frames 17-28 (her flight) and its own path: `hod.nearest_enemy` or `hod.enemy_boxes` to steer, `target = enemy` on `hod.strike` to hit that enemy's nearest box |
| Mind Slasher (`Bomb`) | This example's actor with her blade or bomb frames; for an arc add your own gravity to a `vy`; the burst (PAGE2 38-50) as a wider `hod.strike` for a few frames |
| Time Slow (`Hour`) | No actor: `cast` (or the claim) + `hod.modifier{stat = "speed"}` for 8 s + 0.5 s a level, the faster whip with `hod.motion_map` / `hod.weapon_clip`, a timer that calls `hod.add_mastery` once a second |
| Shadow Dance (`Shld`) | No actor: a `hurt` handler that answers `{cancel = true}` for her while it lasts (4 s + 0.3 s a level), the afterimages from `hod.body_history` drawn with `hod.draw(hod.body_sprite(p), ...)`, mastery as Time Slow |

Each of the four is the mod's own row, so each needs a claim (or a `cast` handler answering "handled"); the buffs can
start in the `cast` event itself or in `cast_fire` (both come in the same frame).

## Checked

Offline only: `tools/hodproxy/tests/harness/test_bh_castfire.cpp` loads this script in the engine, casts the row (the claim
answers it), sends `cast_fire` and runs 70 updates without an error. Not run in the game yet.
