# Familiars as a behaviour mod: mapping, gap list and retirement plan (2026-11-30, Opus; design only)

Plan `COMPILED_MODS_TO_LUA_PLAN.md` §2.5: Dana's Familiars (ported with permission) leave compiled code
(`tools/hodproxy/familiars.h`, 1596 lines) for a Lua mod on the behaviour API, like the Shield Rod
(`SHIELD_ROD_BEHAVIOUR_PLAN.md`, the model for this file). Sources: `familiars.h` as of `ccc5ecb`, the built engine
in `tools/hodproxy/behaviour/bh_*.h` (the calls listed in their header comments, not only the spec's wish list), spec
§2-§5 and v0.21, and `INVENTORY_FAMILIARS_CATACOMBS.md` §1. "Built" below means the call is registered in the
engine today. No code was changed for this plan.

Rule kept throughout: **nothing familiar-specific goes into the engine.** Every gap is a generic call or option that
names a game concept (a body sprite, a hurt box, a status, a skill, the soul-steal orb), never a familiar, card or
item number.

## 1. What `familiars.h` does, and what the engine has

The familiar is not a game object: it is a position, a state machine and per-frame draws owned by the code, attached
to each Alucard. The compiled feature runs every Alucard's familiar on every machine from the player update
(8244FFF8), draws it in the owner draw (824476B8), targets enemies from a hurt-box cache fed inside the collision lock
(823C4C40), hits with its own colliders ("FMLG", prepare/attack thunks), learns landed hits from the enemy-HP hook
(82246DF0) and replays Sword Brothers from the spawn event (8244CA98, tags "SB"/"RO").

| Familiar needs | familiars.h | Engine today (built) | Gap |
| --- | --- | --- | --- |
| Per-player driver, every player, every machine | 8244FFF8 after next, `frame()` | `hod.on("frame", fn, {filter={player=true}})` in each player's own update (remote copies too) | none |
| 60 Hz ticks, ≤4 per frame | own accumulator `g->ticks` | the frame handler's `dt`; the mod keeps the same accumulator (§3) | none |
| Is this player Alucard | player component vtable == 0x83002DA0 | fields have no character id | **G9** `character` field |
| Card in the Enchanted slot | equipment word 13 | `hod.get(p, "equip.13")`; `equip` event | none |
| Card item ids | `familiars.txt` `*_item` | `.hodmod` `items` → data file `items` (this start's numbers) | none |
| Copies owned (1-9), re-read every 60 ticks | save inventory byte >> 4 (82223348 +0x1018 +0x3E8) | - | **G5** `hod.owned` |
| Local or remote player | +0x930 == 1 | `p.is_local` | none |
| Position, facing, alive | +0x8EC/+0x8F0, component +0x250, stats +4 | `p.x`, `p.y`, `p.facing`, `p.alive` | none |
| HP, max HP (Faerie's 33 % rule, fallback heal) | stats +4, +16 + +28 | `p.hp`, `p.hp_max` | none (check `hp_max` = +16 + +28 in game, §6) |
| Power: `p = lo + (hi-lo)(n-1)/(max-1)`; `p + (p/64 + .25) x INT`, floor, ≥ 1 | INT total 824526D0 | `p.int` (the game's getter, modifiers included) | none |
| Enemy hurt boxes: bounds per shape (rect/circle/quad), guard bit 0x10, body-part identity (call site + flags), seen ≤ 100 ms | own cache from 823C4C40 inside the collision lock | `hod.nearest_enemy(x, y, r)`: one centre per enemy, no bounds, no flags | **G3** `hod.enemy_boxes` |
| Enemy still there and not dying | entity lookup, dead byte +0x17 | `hod.get(enemy, "alive")` (built: dying byte +466 clear and HP > 0) | none (check at §5 step 1 that it turns false when +0x17 does) |
| Target choice: nearest box in the search box, guard penalty, union box of the tracked enemy, swept lane (segment vs grown box), excluded list, 8 s immune box after two strikes without HP lost | `find_target`, `Sweep`, `first_in_approach`, `mark_immune` | - | none beyond G3: all of it is Lua over G3's boxes |
| Attack area: centre, half sizes, power, element, repeat window, repeat key | collider alloc/init/submit, thunks, key 0xFB, repeat 0.25 s | `hod.strike{owner, x, y, hw, hh, power, elements, repeat, key, life}` (owner machine only) | none for Ghost/Bat/Demon/Sword; the mod passes `repeat = 0.25` and a key itself (the defaults are 1 s and no key) |
| Sword Brothers: 64 swords, each its own repeat key (0x80 + sword) so one enemy takes a hit from every sword | key byte per sword | `key` 0-3 only | **G10: not needed** (runner 9, 2026-12-01) |
| Contact strike re-aims at the target's box at prepare (0.12 s), Bat's torso floor `min_y` | `thunk_prepare` contact target (every compiled hit passes one: Ghost, Bat, Sword, Brothers) | strike is placed once | **G11** `target` / `min_y` on `hod.strike` |
| Elements fire / ice / lightning | 0x100 / 0x200 / 0x400 | `hod.elements` (same bits) | none |
| "A familiar hit took HP" (soul steal, immune probe, Brothers count) | 82246DF0 before/after HP | `hit` event: attacker = the strike's owner, `hp_lost`, 5th argument the strike | none |
| "Its resolve met an enemy" | - | `hod.strike_touched(s)` | none |
| Soul steal: the game's orb from the enemy to Alucard, heal on arrival (≤ 180 ticks) | 8253D6D0, `entity_of(orb)` | - | **G8** `hod.soul_orb` + handle liveness |
| HP recovery (green number, online record) | 8244E268 | `hod.heal(p, hp)` (deferred to p's drain, owner only) | none |
| MP check and spend (30 MP) | stats +8 write | `hod.spend_mp(p, mp)` → bool | none |
| Combo: down, down-fwd, fwd, up-fwd, up, down, X/Y (≤ 30 ticks each) | input block +0 held, own edge detect | `p.held` (this machine's player; the input event's bits) | none: the recognizer is Lua |
| Sword Brothers to other machines | 8244CA98 kind 11 sub 1, "SB"/"RO" | `hod.net.send(p, name, value)` / `hod.net.on(name, fn(sender, value))` | none |
| Status poison / curse / stone: query and cure | component vtable +328; 8244DCA0 (the Remedy path) | - | **G6** `hod.has_status`, `hod.cure_status` |
| Faerie casts Charlotte's Heal (kind 8 index 2, level = cards - 1) | skill factory 82487EF8 | `hod.claim_skill` decides casts; nothing creates a skill object | **G7** `hod.cast_skill` |
| Fallback heal: the skill's power | 82533878 | `hod.skill_power` (kind "glyph" only today) | **G7b** spell kind (8) for `skill_power` |
| Sound bank per stage, cues by name at a point | 82590680 + 82590878; 82239218 "SE_FM_%04X" | `hod.sound_bank(xsb, xwb)`, `hod.sound(cue, x, y)` (≤ 16 a frame) | none |
| Voice-line rolls | own LCG | `hod.rand_int` | none (machines differ, as the compiled LCG already does) |
| Draw frames of Alucard's own body sprite (the art recipe appends the familiar frames to P_ARU_00.OPD, palette pages included) | scratch copy of the body sprite (+0x2C), no resource swap | `hod.draw(sprite, ...)` draws a `hod.sprite(path)` resource on a copy of the body sprite | **G1** `hod.body_sprite(p)` |
| Flip, opacity, additive, rotation, tint, scale = body's | sprite +0x1C, +80, +140, +56, tint arg | `hod.draw` `flip`, `opacity`, `blend="add"`, `angle` (radians), `tint`, `scale_x/y` | none |
| Depth 40000 (above enemies), render list 5 when the body's list is lower | sprite +0x60, +0x78 | `depth`, `list` raise "not in this engine build" | **G2** `depth` / `list` on `hod.draw` |
| Orb ring: 8 additive orbs around the Ghost | 8 draws | `hod.draw` x 8, `blend="add"` | none |
| Sword trail: tinted quad strip | rewrites the draw packet's vertices (+424) | `hod.draw_quads{source={sprite, frame}, verts}` (u/v 0..1 of the frame, AARRGGBB) | none (needs G1 for the source sprite) |
| Faerie animation tables (SotN step lists: ticks 0 loop / -1 hold / -2 jump) and frame numbers | `familiars.dat` (binary, the art recipe's frame map) | `hod.data` JSON (≤ 4 MB) and `hod.bytes` | none (§3.2: the recipe writes JSON) |
| ~44 balance values | `familiars.txt` | `hod.data("settings")` | none |
| Logs | `logf` | `hod.log` | none |

Not needed, though the plan's §2.5 guessed it might be: **a follower actor**. The familiar never was a game entity
(no collision, no hurt box, no game update); it is Lua state per player plus draws, exactly as the compiled port.
`hod.spawn_actor` (spec §5.6) stays out of this mod. The **orb ring** and the **trail** are plain draws (rows above).

## 2. The gaps, each as a generic engine part

Owner: the HoD proxy session (it owns `tools/hodproxy`). Each part follows the Shield Rod parts' rules: a game call
only inside a hook that runs game code on this worker (nil/false elsewhere), WASM imports where cheap, tests in
`tools/hodproxy/tests/harness` (`run_all.ps1`), one Sonnet high review per batch.

**G1. `hod.body_sprite(p)` → sprite.** A sprite handle that means "p's own body resource as it is now". `hod.draw`,
`hod.draw_quads` and `hod.frame_rect` take it like any sprite: the draw copies p's body sprite and does **not** swap
the resource (the compiled `draw_frame`). Generic: any mod drawing frames from a character's body file (echo effects,
spec §5.7 `player.body.resource`). Always "ready" while p's body sprite exists. WASM: `body_sprite(p) -> i32`.

**G2. `depth` and `list` on `hod.draw` / `hod.draw_quads`** (spec §5.7 names, today they raise). `depth` f32 (the
engine keeps it at or above the player's layer base, as `draw_frame`'s `max(depth, layer.depth)`); `list` 0-7 (the
render list; the engine writes it only when the body's own list is lower, as the compiled `kFamiliarList` rule).
Defaults stay as today.

**G3. `hod.enemy_boxes{x, y, hw, hh [, enemy = h]}` → array (≤ 64) of `{enemy, x0, y0, x1, y1, kind, guard, part}`.**
Every enemy hurt shape the game registered in the last 100 ms whose bounds meet the box (or, with `enemy`, that
enemy's shapes wherever they are). `kind` "rect" | "circle" | "quad" (bounds of the shape: the compiled
`hurt_bounds`); `guard` the record's guard bit (0x10); `part` a small integer stable from frame to frame for one body
part (the registration's call site and flags, as the compiled cache keys it). This is spec §4's `hod.shapes` /
`hod.enemies{box}` in one call. Engine side: the native target hook (`behaviour_target_shape`, 823C4C40 order 95,
inside the collision lock) keeps **per-shape** records (512) beside today's centres, with the compiled filter (hurt
records: flags 0x8, not 0x2; enemies only, 0x1A excluded); nothing runs a script inside the lock. Dead enemies
(+0x17) are left out at query time. The query reads a snapshot under the leaf lock, as `nearest_enemy`. Installed
only when a mod names it (as `nearest_enemy`). WASM: `enemy_boxes(x, y, hw, hh, enemy, dst, max) -> i32` count
(8 values a box). Cost: charge per box returned.

**(G4 dropped.)** Enemy fields are already built (`bh_game_api.h` `kEnemyFields`: `x`, `y`, `hp`, `alive`, ...;
the header line "players only" is stale). The built `alive` reads the dying byte (+466) and HP > 0, the compiled
code the dead byte (+0x17); §5 step 1 checks they agree on a dying enemy.

**G5. `hod.owned(p, item)` → count or nil** (spec §5.2's `hod.owned`, the item form): copies of `item` (an `items`
number) in this machine's save inventory (the byte >> 4). p must be this machine's player (nil for remote players:
their save isn't here). A read; no deferral.

**G6. `hod.has_status(p, status)` → bool and `hod.cure_status(p, status)` → bool** (spec §5.2). Statuses by name:
"poison", "curse", "stone" (the game's 0, 1, 2; more names when known). `has_status` is the player component's own
query (vtable +328), any player, a game call. `cure_status` is the Remedy item's call 8244DCA0 (p, status, 0, f1 0):
owner only (§3 of the spec), deferred to p's drain like `heal`; false for remote players.

**G7. `hod.cast_skill{player = p, kind, index, level, x, y}` → handle or nil.** The game's skill factory 82487EF8
(kind, index, p's handle, &xy, 0, 0, level, 0): the skill object the game would make for that cast, with no cast
pose, no MP and no `cast` event (it is not the player pressing a button; claims don't see it). Kinds by the cast
event's names (`hod.kinds`); level 0-based. Owner only (§3), a game call in p's update; nil when the factory returns
nothing (the skill's resources not loaded on this stage, as the compiled fallback expects). Generic: a mod may make
any base skill object for a player (a relic that casts, an item that throws). The handle answers G8's liveness.
**G7b.** `hod.skill_power` learns the spell kind (8) beside glyph (6): 82533878 with the game's kind number.

**G8. `hod.soul_orb(from, to, x, y)` → handle or nil** (the base game's soul-steal orb, 8253D6D0: enemy handle,
player handle, start point, 1, 0) and **`hod.exists(h)` → bool** for any handle the engine gave (the object is still
in the game's handle table; a stale handle false). The orb is a game effect, not a heal: the mod heals with
`hod.heal` when the orb is gone. Owner only (only the owner's machine heals, as the compiled `soul_steal`).

**G9. Player field `character`**: the character id the game runs this player as (the select screen's number; the
character host's seats included). The mod compares it with the base Alucard id from its data, not with a vtable.

**G10: not needed (2026-12-01).** Runner 9's penned run (3 enemies, HP read every 4 ms, the same combo each run):
the per-hit damage is the same and both builds land several hits per enemy with `repeat = 0` and no key, so no engine
change. The Lua run was about one hit short per enemy; the likely cause is its strikes' timing (a strike with a
`target` waits for its prepare in the next update), changed in the proof: a strike aimed at a box found now goes
without a target and is submitted at once, as the compiled `hit()` (a re-run confirms it). The text below is the
original plan.

**G10. Strike repeat keys for many independent pieces.** First check in game (§5 step 1) whether `repeat = 0` (no
repeat window) lets a new strike hit an enemy another strike of the mod hit 2 ticks ago. If yes: Sword Brothers uses
`repeat = 0` with its own per-enemy spacing (the compiled `release_strikes` already spaces 2 ticks), and **no engine
change**. If not: `key` accepts 0-63 per mod and the engine maps (mod, key) onto game key bytes from a pool
(0x80-0xFB, shared out at load by a `strike_keys <n>` line in behaviour.txt; a pool that runs out refuses the mod at
load). The Shield Rod's 0-3 stay as they are.

**G11. `target = enemy, min_y = n` on `hod.strike`.** At prepare (the strike thunk, inside the collision lock: native
only) the engine looks for that enemy's nearest G3 box that meets the area grown by its half sizes (the box's top
clipped at `min_y`); found, it re-centres the area on the box's aim point and submits; not found, it waits, up to
the strike's life (0.12 s default), as the compiled `thunk_prepare`. Every compiled hit uses this, so it is planned,
not optional: without it hits on moving enemies, or on enemies whose boxes re-register between the tick and the
prepare, are lost. Generic: any homing or "hit that enemy" strike.

Build order: G1, G2, G9 (small, one batch); G3, G5, G11 (one batch: G11 reads G3's table); G6, G7, G7b, G8 (game calls,
one batch); G10 after the first game check. The mod can be written and run offline (§5) against the fake bridge as soon as the
signatures are fixed here.

**Built (2026-12-01, HoD proxy session): G1, G2, G9** (spec "Familiars G1, G2, G9" at the end of
`BEHAVIOUR_API_SPEC.md`). Differences from the text above: the body sprite value is the player number + 1000;
`p.body.frame` is body sprite +86 (the `anim` event's frame); `list` is 0-6 (7-10 flip the mirror in the game's
draw); WASM adds `draw_placed` / `draw_quads_placed` for depth and list. The global `tick` (p == nil) runs once per
1/60 s of frame time from the first player update of a frame (checked offline). Game check owed with the next boot DLL.

**Built (2026-12-01, HoD proxy session): G3, G5, G11** (spec "Familiars G3, G5, G11" at the end of
`BEHAVIOUR_API_SPEC.md`; table `behaviour/bh_boxes.h`). Differences from the text above: G3's boxes come nearest the
point first and have no guard policy (the mod's); `part` is 1-255 per (call site, flags) this session; `hod.owned`
also takes the spec's `(p, kind, index)` form; G11 skips a guarding box while the enemy has another (the compiled
`fresh_shapes` rule) and a stale target makes no strike; WASM adds `strike_target`. Game check owed with the boot DLL
`g3_g5_g11_proxy`.

## 3. The Lua mod

### 3.1 Files (`tools/hodproxy/behaviour/proof/proof-familiars/`, later the built-in `.hodmod`)

- `behaviour.txt`: `api 1`, `lua main`, `data settings`, `data items`, `data art`.
- `main.lua`: one script (one Lua state, so the per-player tables need no `hod.shared`).
- `settings.json`: the compiled `familiars.txt` keys, same names, Dana's defaults; checked at load against the
  compiled ranges (`kRanges`): a bad value logs and errors (the mod fails closed, as the compiled feature turned off).
- `art.json`: the art recipe's frame map as JSON instead of `familiars.dat` (the same numbers: `ghost_first`,
  `ghost_orb`, `bat_first`, `demon_first`, `sword_first`, `sword_upgraded`, `sword_trail`, `faerie_part_frame[126]`,
  `faerie_anim_start[46]`, `steps[{ticks, part}]`); the Mod Loader's recipe writes both while both exist. JSON
  avoids a `bin` key in the `.hodmod` loader; the tables are small. The load check is the compiled `parse_art`'s
  (every start below the step count, animations 4, 14 and 18 present).
- `items`: ghost, bat, faerie, demon, sword → the cards' item references (their `item_slots` soul rows).

### 3.2 `main.lua` layout

```
local S, IT, ART = hod.data("settings"), hod.data("items"), hod.data("art")   -- checked at load
hod.sound_bank("data/sound/SE_FAMILIAR.xsb", "data/sound/SE_FAMILIAR.xwb")
local F = {}                                   -- per player handle: the compiled Familiar struct as a table

-- math: angle_of / step_angle / sin_a / cos_a (4096ths of a turn, y up), ease, lerp, hypot (pure Lua)
-- targets: boxes(p) = hod.enemy_boxes{...} once per tick per familiar, reused by:
--   find_target(x, y, wanted, nearest_shape, sweep, excluded), aim_point, outside, sweep_entry,
--   first_in_approach, immune list (part + enemy, 8 s), note_strike (two strikes, no HP -> immune)
-- power(p, copies, lo, hi) with p.int
-- ghost.tick(f, p)     follow / approach / cling, orb ring timing, strike, soul steal queue
-- attacker.tick(f, p)  Bat / Demon / Sword (Style tables from the compiled kBat/kDemon/kSword)
-- brothers.input(f, p) the combo from p.held; brothers.cast -> hod.spend_mp, hod.net.send(p, "brothers", copies)
-- brothers.tick(f, p)  the 8 steps, the 64-sword wheel, release queue with 2-tick spacing
-- faerie.tick(f, p)    Follow / Fly / Use / Rest, step_anim over ART.steps, cure / heal
-- draw(f, p)           ghost + ring, bat / demon / sword (+ trail via draw_quads), brothers wheel, faerie + wings

hod.on("frame", function(p, dt)                -- every player, every machine (remote copies animate)
  -- the compiled frame(): character == Alucard, equip.13 is a card, slot reset on card change,
  -- copies (hod.owned for the local player, every 60 ticks), sound on Faerie death,
  -- ticks += dt*60 (dt > .25 -> 1/60), up to 4 ticks, then draw(f, p)
end, {filter = {player = true}})
hod.on("hit", function(attacker, target, hp_lost, elements, strike) -- owner machine: the compiled landed()
  -- the event has no hit point or key: the mod keeps STRIKES[strike] = {f, x, y, sword} when it strikes
end)
hod.net.on("brothers", function(sender, copies) -- a remote Alucard's cast: start the wheel on its copy
end)
hod.on("stage_end", function() F = {} end)     -- handles never outlive a stage
```

The frame handler keeps the compiled accumulator (≤ 4 ticks, rest dropped) and draws once after its ticks, so
positions and draws match the compiled feature frame for frame (the engine's own `tick` event would draw a frame
with no tick, or draw before the ticks). Strikes, heal, cure, MP, cast and soul orb are all called from this handler
in p's own update, which is where the engine allows game calls and owner-only effects.

### 3.3 Budgets

Per handler 200,000 Lua instructions, per mod 1,000,000 a frame (spec §2). The heavy case is Sword Brothers step 6:
64 swords x the swept boxes, up to 4 ticks in a frame, for up to 6 Alucards. The Lua narrows the boxes first (only
boxes whose distance from the wheel's centre lies between the last and the new radius ± 25 px), so a tick tests 64
swords against a handful of boxes. The offline run (§5 step 2) measures it with 32 boxes; if one frame passes
150,000 instructions the wheel is split over ticks (the compiled code also releases strikes through a queue).
Draws: 6 x 65 (wheel) + trails stay under 512 a frame; trail quads ≤ 8 segments x 4 vertices. Colours: `hod.draw`
takes `tint` 0xRRGGBB, `draw_quads` vertices 0xAARRGGBB (the trail's alpha goes in the vertex colour).

## 4. Online

- Every machine runs every Alucard's familiar (the per-player frame event fires in remote players' updates too), as
  the compiled feature; remote copies are looks only.
- Owner-only by the engine (spec §3): `hod.strike` (nil for remote players), `hod.heal`, `hod.spend_mp`,
  `hod.cure_status`, `hod.cast_skill`, `hod.soul_orb`. The mod still checks `p.is_local` before them, so a remote
  copy never queues a soul steal or a cure. Damage, resistances, numbers, kill credit and drops stay the game's
  (the strike is the caster's collider), exactly as now.
- Sword Brothers: the caster's machine sends `hod.net.send(p, "brothers", copies)` after `hod.spend_mp` succeeds;
  every machine's `net.on("brothers")` starts the wheel on that sender's copy unless `sender.is_local` (the sender
  already started it). The value is checked (1-99, else ignored). The engine queues the event, so the compiled
  "held lock drops the replay" case goes away. Remote copies use the sent copies for the upgraded sword frame
  (the compiled one used 1 for remote attackers).
- Copies for remote looks: `hod.owned` is nil for remote players, so remote Ghost/Faerie/attackers animate with 1
  copy unless the owner sends `"copies"` (value 1-99) when the card is equipped, at its first frame on a stage, and
  when the count changes (at most once a second). The compiled
  code read the local save for remote Ghost/Faerie (a wrong number); this is a small, intended difference.
- Randomness (voice lines) differs per machine, as now.
- Mixed machines: a peer still running the compiled feature does not understand the hashed `net` message (and the
  Lua mod ignores "SB"/"RO"), so during the change-over a Sword Brothers cast shows only on the caster's machine;
  damage is unaffected. Peers without the mod get the native kind-11 event, which spawns nothing.

## 5. Test plan to retire `familiars.h`

The compiled feature and the Lua mod draw and strike the same way, so they never run together: one start each,
same save, same stage, same card counts (`bh_proof.py` extended as for the Shield Rod: `--mode compiled|lua`, the
built-in mod's `features` vs `behaviour` block). Game launches only with the user's OK in chat and the shared test
lock; ViGEm pad, never `--mnk_mode`; rapid frame captures or memory reads for movement (one screenshot proves
nothing); stop the game and any servers by PID afterwards.

1. **Engine checks (with G1-G11):** suites in `run_all.ps1`; `check_proxy.ps1`; one game boot. In game: the enemy
   `alive` field turns false on the same frame as the dead byte +0x17 on a dying enemy; G11 re-aims onto a walking
   enemy; G1 draws an
   appended familiar frame from Alucard's body; G3 returns rect, circle and quad boxes with the guard flag on a
   guarding enemy (Armor Knight's shield); G6 sees and cures poison/curse/stone; G7 makes the Heal object for
   Alucard; G8's orb flies and `hod.exists` turns false on arrival; G10's `repeat = 0` question.
2. **Offline:** a fake-bridge run of `main.lua` (the `test_bh_api` style): settings/art load checks; pure functions
   against numbers computed from `familiars.h` (power for 1-9 cards and INT 0/50/200, cooldowns, `step_angle`,
   `sword_slash` poses, `step_anim` over the art steps, the combo with frame-exact inputs, `release_strikes`
   spacing); a scripted Brothers wheel against 32 boxes for the instruction count (§3.3).
3. **Side by side, offline-identical logs:** both versions log the same lines ("Ghost attack <enemy>: N power",
   "Bat/Demon/Sword attack ... element", "Sword Brothers: N sword hits sent, M took HP", "Faerie cured status i",
   "Faerie cast Heal (level L)"). Same route in both modes; the logs are compared by script.
4. **Per familiar, in game (each mode):**
   - Ghost: follows at ±18/-32 with the bob; picks a target within 240 x 144; clings; the ring shows `lead` ticks
     before the hit; damage number equals the power formula (1, 5, 9 cards); from 8 cards the orb flies and heals
     ≤ 8 HP; a target that hides its boxes is waited for 60 ticks; a guard-only target is swapped.
   - Bat: takes the first enemy in its lane; dives, banks up after impact; power and cooldown 50 ticks.
   - Demon: fire, ice, lightning in turn (the enemy's resistances change the numbers the same way in both modes).
   - Sword: circle below 7 cards, rush from 7; the trail; several enemies crossed in one swing each take one hit.
   - Sword Brothers: the combo (frame-exact with the pad), 30 MP spent, refused below 30, the wheel of 64, the hit
     log's counts within 10 % of the compiled run on the same group of enemies.
     **Passed (2026-12-01, runner 9, DLL hosts5, 3 penned enemies, HP read every 4 ms, the same combo each run;
     decided by the proxy writer on Opus):** the per-hit damage is the same; after the strike-timing fix (d81b2fa: a
     wheel strike aimed at a box found now is submitted at once, as the compiled `hit()`), the Lua log reads "11 sent,
     11 took HP" each run against compiled's "10-11 sent, all took HP", and the middle enemy matches exactly (3 hits,
     292 HP). Passed on the criterion as written (the hit log's counts: 11 against 10-11).
     **The near enemy's 59s, settled (runner 9, 3 Lua runs with the test switch `debug_no_wheel_strikes`, e0a7a2c: the
     wheel plays, "0 sword hits sent"):** the near enemy still takes exactly one 59-HP drop each run, about 7.7 s after
     the combo, well after the wheel ended; the middle and far enemies take none. So one 59 is not the wheel's: another
     hit in the run (Alucard's swing or the familiar's own attack), in both builds (compiled's trace has one 59 too, and
     a wheel hit is about 97 HP: the middle enemy's 292 over 3).
     Taking it out, the wheel's hits on the near enemy are compiled 7 (8 drops - 1; its log 10-11 sent = near 7 +
     middle 3 + far 0/1) and Lua 8 (9 drops - 1; its log 11 sent = near 8 + middle 3). Lua's wheel lands one hit more
     on that enemy (the earlier note: compiled lands only one of the first and last strikes); its one run of 10 drops
     is not explained by the logs. Within the criterion on the totals (11 against 10-11; at its edge when compiled logs
     10), so the check stands; the +1
     at the wheel's edge is a known, accepted difference (Lua at or above compiled, never below). G10 (per-sword keys)
     stays not needed (§2).
   - Faerie: cures each status (applied by a test enemy or a debug write); heals below 33 % max HP with the Heal
     object; cooldowns by copies (12→4 s cure, 45→20 s heal); "oh no" on Alucard's death.
   - Positions: a 300-frame memory trace of the familiar's x/y (debug `hod.log` in Lua, the compiled log at the same
     ticks) from the same start point with no enemy near: identical within 1 px.
5. **Online (owed, needs a second machine and the user):** the caster's Brothers on the peer; no damage from the
   peer's copy; heal and cure only on the owner.
   Also: card swap mid-stage (state reset, the new familiar appears), Alucard's death and revive, a stage change
   (no state carried), moving enemies (G11: hits land on a walking and a flying enemy as often as compiled), the
   instruction count in game with Brothers against a crowd (debug cost readout under 150,000 a frame), and on one
   machine the remote-look path by a debug switch that treats the local player as remote (no strikes, no heal).
6. **Retire, in two steps:** when 1-4 pass, the built-in familiars `.hodmod` switches from `features` to the
   `behaviour` block and `familiars.h` stays in the tree, switched off, until step 5 has run once. Then the proxy
   session deletes `familiars.h`, its `features.h` rows (player update, owner draw,
   spawn event, enemy HP, shape register) and the "FMLG" thunks. The cards, art, palette pages and bank recipes stay
   (they are data). CHANGELOG entry. The Opus max release review covers it with the next build.

## 6. Open questions (decided here unless the user overrides)

- Body sprite (G1) or a separate familiar OPD? **G1**: the art recipe already appends the frames and palette pages to
  Alucard's body file; a separate file would need its own palette and a recipe change.
- `hp_max` equals stats +16 + +28? To read in game at step 1 (the Faerie's 33 % line depends on it).
- Does a skill object made by G7 for Alucard always find Charlotte's Heal resources loaded? The compiled fallback
  (skill power + `hod.heal`) stays in the Lua for when it doesn't.
- Mixed compiled/Lua peers lose the Brothers look for the change-over (§4): accepted, no compatibility shim.
