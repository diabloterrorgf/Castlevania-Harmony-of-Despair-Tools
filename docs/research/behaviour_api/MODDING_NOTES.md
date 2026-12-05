# Behaviour mods: notes for modders

Things we learned while remaking Dana's Refectio and Arma Custos glyphs as behaviour mods (Lua and WebAssembly) and
testing them in the game on 2026-11-29. The full API is in `BEHAVIOUR_API_SPEC.md`. These notes cover what the spec
doesn't make obvious. The behaviour engine is in dev builds of the HoD proxy only for now.

**Worked examples** (keep these as templates): `tools/hodproxy/behaviour/proof/`

- `proof-refectio`: Lua. A cast handler, a heal over time paid through the game's own recovery, mastery points, and
  cast art (rings, a plume made of quads, flecks).
- `proof-arma-custos`: Lua. A STR buff (`hod.modifier`) that follows HP, mastery over time, and cast art.
- `proof-refectio-wasm`: the same Refectio written in C and built to WebAssembly (the build line is at the top of
  `main.c`).

Each folder has `behaviour.txt` (the manifest), the script, and `settings.json` (read with `hod.data("settings")`).

## Your items' numbers

- **Never write a glyph, spell, soul or other item number into a script.** The Mod Loader numbers the items mods add
  at each start (item slots, `docs/research/ITEM_SLOTS_SPEC.md`). Name the items in your mod's behaviour block,
  `"items": {"refectio": {"item": "glyphs/refectio", "kind": "glyph"}}` (or `{"item": "my-glyph"}` for one your own
  mod adds in its `item_slots` block), and read this start's numbers with `hod.data("items")`:
  `{refectio = {kind = "glyph", type = 9, index = 8, id = 2069, cast = 6}}`. In WebAssembly:
  `hod_data_num("items", 5, "/refectio/index", 15)`.
- The proofs read Refectio's and Arma Custos's numbers this way; `test_bh_game` runs them at glyphs 12 and 13 too.
- A behaviour row can name an item too: `"rows": [{"item": "my-glyph", "default": "refuse"}]`.

## Casts

- **The cast event's `level` starts at 0**, like `hod.skill_power`'s level: level 1 in the game is 0. Print `level + 1`
  for people.
  - The game's own byte at the cast is 1-based. The engine converts it for you. The first in-game test caught
    Refectio healing at the next level's power because of this.
- **A cast handler that answers `"handled"` (or `"refuse"`) ends the cast chain.** Handlers after it, in other mods
  too, don't see that cast. Let a handler that only watches casts run first (a lower `order`), or don't answer.
- **The cast event fires for every player this machine sees**, remote copies too.
  - Show effects for everyone.
  - Do gameplay (heals, buffs) only when `p.is_local`.
- Shanoa casts the glyph in her equipment slot 8 with **B**.

## Healing and mastery

- **`hod.heal` and `hod.add_mastery` are not done at once.** They run at the end of that player's update, after the
  game's own update.
  - They return false for a player that isn't this machine's or isn't alive.
  - They go through the game's own recovery and award: the green heal numbers, online sync, and the Master Ring's
    rate.
- The game's recovery drops fractions. Pay whole HP, and clip to the room left (`p.hp_max - p.hp`). A heal at full HP
  should pay nothing and earn no mastery.
- **Never call `hod.heal` with 0 or less** (or above 1e6), and keep `hod.add_mastery`'s points at 1-16. Bad values
  raise an error in Lua, and in WebAssembly they trap, which turns the whole mod off. Check `> 0` before calling, as
  the examples do.
- `hod.skill_power(p, "glyph", index, level)` returns the game's own power formula. A negative value is a heal.

## Stats

- **`hod.modifier{stat = ..., player = p, add = n, scale = n}` changes these stats:** `str`, `int`, `def`
  (physical), `lck`, `atk`, and `mp_gain`.
  - The game has no stored totals. It computes each stat in a getter function every time, and the modifier is applied
    there. So your change reaches everything that asks: damage, drops, the status summary.
  - `atk` is a weapon's attack value, which already holds STR's share, so `atk` adds on top of any `str` bonus.
  - Change one while it runs with `hod.set_modifier(h, {add = ...})`, and remove it with `hod.withdraw(h)`.
- **Measured in game (2026-11-29):**
  - Shanoa's STR read 5.00, and 25.00 with Arma Custos's +20. Her first hit on the same enemy went from 4.8 damage to
    12.
  - With +10 on each stat: DEF 3.50 → 13.50, LCK 3.00 → 13.00 and ATK 4.54 → 14.54, and that hit did 16.8 damage.
  - Charlotte's INT read 7.00, and 17.00 with +10. Her spell (B) then hit the same enemies for 13 instead of 9.
  - The dev proxy logs these totals every 3 s ("STR total of player 0: game 5.00, with modifiers 25.00").
- **`speed` and `jump`** (2026-11-30, not tried in the game yet) work in percent: the value starts at 100, so
  `scale = 1.5` walks 1.5x as fast and `add = 20` adds 20 percent. `speed` is the walk and the air drift; `jump` is the
  take-off speed of the jump and the double jump (1.25 jumps about 1.56x as high). Dashes, slides, souls and knockback
  keep their own speeds. Both work for every character, host characters too.
- **`attack_speed`** (2026-11-30, not tried in the game yet), also in percent (`scale = 1.5` = 1.5x), from 0.5x to 2x:
  while the character attacks, its body animation, the weapon swing and its hit boxes, and timed attack steps run at
  that speed. Cooldowns don't change. A host character's named motion `speed` now applies too.
- **`air_jumps`** (2026-12-03, not tried in the game yet) is a count, not a percent: it starts at the character's own
  number of air jumps (1) and is rounded and held at 0-3. `add = 1` gives a triple jump, `scale = 0` takes the double
  jump away (in water the game still allows jumps, as always). Base-game characters only; a host character uses
  `move.air_jumps_max`.
- **`backdash`** and **`kick`** (2026-12-03, not tried in the game yet), in percent like `speed`: `backdash` is the ground
  backdash's speed (its distance follows), `kick` the dive kick's speed (its angle stays; 10 % to 400 %). The bounce
  after a hit stays as it is.
- **`can_kick`** and **`air_backdash`** (2026-12-03, not tried in the game yet). Ten characters already dive kick
  (after the double jump, hold Down and press Jump); Charlotte and Yoko have the kick but the game says no.
  `can_kick` starts at the character's own answer (1 or 0): `add = 1` lets Charlotte or Yoko kick, `scale = 0` stops
  anyone. Without kick frames (Charlotte without the `charlotte-jump-kick` mod, Yoko) the dive moves but doesn't hit.
  `air_backdash` is a count from 0, held at 0-3: `add = 1` gives one backdash push in the air per jump, the ground
  backdash's push (the `backdash` percent applies), given back on landing; the character keeps the jump animation.
  Both: base-game characters only.
- `con`, `mnd`, `gravity` and the like are not in this build: asking for them raises an error.

## Drawing

- **Queue your draws again every frame.** Each frame's list replaces the last, so a frame with no draws shows
  nothing. Draw from a player's own handlers:
  - `frame` or `tick` with `{filter = {player = true}}`;
  - `before_update` or `after_update`;
  - `cast`, `equip` or `anim`.

  Anywhere else, `hod.draw` raises an error. The draws show with that player.
- **Sprites:**
  - `hod.sprite("data/....opd")` works only while the mod loads.
  - The file must be one the game can open by its game path, such as a file the Mod Loader serves.
  - The proxy loads it with each stage. Until `hod.sprite_ready(s)` is true, nothing you draw shows.
  - A missing file is logged once at the game's start, and it never draws.
- **Positions are world pixels.** Use `p.x` and `p.y` (where the game draws the player) and `p.facing` (1 right,
  -1 left).
  - Multiply your offsets and scales by `p.scale_x` and `p.scale_y`: the body's own scale, which the compiled art also
    uses.
- **`hod.frame_rect(s, frame)` is nil until that frame was drawn once at scale 1**, with no angle and no flip. To learn
  it without showing anything, draw it once with `{opacity = 0}`.
  - A rectangle learned from a scaled draw came out flat in the game. That is why only unscaled draws teach it now.
- **`hod.draw_quads`:**
  - Give the 4 vertices of each quad in the order top-left, top-right, bottom-right, bottom-left.
  - `x` and `y` are world pixels.
  - `u` and `v` run 0..1 across the frame's own texture.
  - Colours are `0xAARRGGBB`, and the alpha fades the vertex.
- **Blending:** `blend = "add"` suits glows and rings. The default, alpha, suits smoke.
- **Limits per frame per mod and player:** 512 draws and 2048 quad vertices. Past them, a call returns false.

## Binary data, sounds, attacks, messages (dev builds, not tried in the game yet)

- **Binary data:** a `bin <name>` line in `behaviour.txt` loads `<name>.bin` (up to 8 files, 32 MB in all, outside
  the 16 MB). `local v = hod.bytes("name")`, then `v:unpack("HHi", offset)` reads little-endian values from byte
  `offset` (0-based): `b B h H i I f` (8, 16, 32-bit signed/unsigned, float), `x` skips a byte, a count repeats a code
  (`"H6"`). At most 32 values per call. Parse it once at load into tables; reading it every frame costs budget.
- **Sounds:** `hod.sound_bank("data/sound/NAME.xsb", "data/sound/NAME.xwb")` while the mod loads (files the Mod
  Loader serves); the proxy loads the bank with every stage. `hod.sound(cue, x, y)` plays a cue at world (x, y) and
  returns false when the cue isn't loaded. At most 16 a frame.
- **Attacks:** `hod.strike{owner = p, x, y, hw, hh, power}` makes an attack area the game resolves like its own
  (optional `elements`, `repeat` (the game's repeat-hit window, s), `key` 0-127 (strikes with one key share a target's
  repeat immunity), `life` (s, default 0.12; write `["repeat"] = s`, repeat is a Lua keyword), `regions = true` for a large area clipped to the stage). Only this
  machine's live player can own one, so the damage happens once, on the caster's machine. `power` is the damage the
  game takes: apply your own formula first (SotN's spells: P + (P/64 + 0.25) x `p.int`). At most 768 live per mod.
  `hod.strike_touched(s)` says whether one of its hits took HP from an enemy (true from the next update). The `hit`
  event's 5th argument is the strike, and its
  attacker the strike's owner.
- **Probes:** `hod.guard_box(p)` gives the held shield's guard rectangle (world l, t, r, b) while p guards;
  `hod.nearest_enemy(x, y, r)` gives the nearest enemy seen in the last 250 ms and its centre.
- **Messages to the other machines:** `hod.net.send(p, "name", value)` (value 0-65535, from p's own update, 4 a
  second) and `hod.net.on("name", function(sender, value) ... end)`. The sender's own machine gets it too: check
  `sender.is_local`. Treat the value as untrusted.

## Your own enemies (dev builds, not tried in the game yet)

- **Declare each enemy in `behaviour.txt`:** `enemy <id> <clone slot> beside|instead`, for example
  `enemy pworm 87600000 instead`. The slot is the clone module's image base (1 MB slots from `86000000` to
  `87F00000`; the Mod Loader writes it). Two mods can't declare the same slot.
- **`hod.on("think", fn(e, dt), {filter = {enemy = "pworm"}})`** runs every frame for each of your enemies of that id.
  Leave out the filter to get all of your enemies. Only your own enemies ever reach your handlers. Lua only for now.
  When your mod is busy on another thread (its lock held), that frame's think is skipped, not queued.
  - `beside`: the template's own think runs first, then yours. `instead`: only yours runs while the enemy lives.
  - Once the enemy is dying, the template's own think always runs, so its death, drops and Compendium entry happen
    (after your death sequence, if you asked for one: below).
- **Fields of any enemy:** `e.x`, `e.y`, `e.vx`, `e.vy` (px/s), `e.facing` (1 right, -1 left), `e.hp`, `e.hp_max`,
  `e.alive`, `e.target_x`, `e.target_y` (the player the game targets), `e.death_ticks` (the frames left of your
  death sequence, else 0). `hod.get(e, name)` gives the same.
- **Only on your own live enemies:** `hod.enemy_move(e, vx, vy)` sets the speed (px/s; the game moves it), and
  `hod.enemy_kill(e)` makes it die by the game's own path. Both return false when they did nothing. `enemy_move`
  also works during your death sequence (to sink or stop it).
- **Patrol paths:** when the level links a patrol path to one of your live enemies (the Level Editor's Paths layer),
  `hod.enemy_path(e [, speed [, flying]])` gives the velocity toward its next point, `vx, vy, "walk"` (pass them to
  `hod.enemy_move`), `0, 0, "wait"` while it pauses at a point, `0, 0, "end"` when a "once" path is over, or nil
  (no path). Each call is one frame of the path: call it once a think. `speed` px/s (0 or left out: the path's own);
  `flying`: toward the point up and down too. WASM: `enemy_path(e, speed, flying, dst) -> 1 walk / 0 wait / 2 end /
  -1 none`, vx and vy as two f64 at dst. **Set the picture yourself:** the path only moves the enemy, so when the
  state changes to "walk" play your walk (`hod.enemy_sprite(e, {anim = WALK})`, WASM `enemy_sprite(e, 1, WALK, 0,
  0, 0)`) and on "wait" / "end" your stand, or it slides in its last picture. A flying enemy may keep flapping.
- `hod.floor_push`, `hod.wall`, `hod.sound` and `hod.vars(e)` work inside a think handler.
- **Your own death sequence:** `hod.on("dying", fn(e), {filter = {enemy = "pworm"}})` runs once, at the first frame
  after the enemy's death starts. Answer `{sequence_ticks = n}` (a whole number, 0 to 1800): for n frames the
  template's own think waits and your think handlers run (the enemy is no longer alive; `e.death_ticks` counts down
  to 1). Then the template's own death runs. No answer, or 0: the template's death at once. The `death` event is
  still the after-the-fact notice for every enemy.
- **Absorb a hit:** a `hurt` handler of the mod that declares the enemy may answer `{absorb = true}`. The damage
  still lands, but the template's hit reaction never starts (template `bat` only: below). Other mods' `absorb` is
  ignored.
- **Options** (`behaviour.txt`, after the enemy's line): `option <enemy id> <name> [value]`.
  - `template bat` or `template legion`: the DLC enemy the clone is made from. The options marked "bat" or
    "legion" need it. The proxy checks it against the clone (the template's think must sit where that template's
    does); if it does not match, those options do nothing and the log says so.
  - `poison_touch`: touching the enemy poisons.
  - `floor_walker [sensor]` (bat): gravity and floor collision like the 8-bit Skeleton's; sensor in px, 0-64,
    default 8.
  - `no_collision_dying`: its collision goes off when its death starts.
  - `hide_layers <first>-<last>` (legion): those sprite layers (1-30) are hidden when it is placed; layer 0 shows.
  - `no_corpses` (legion): Legion's corpses are all marked broken, so its core death runs at once.
  - `bank <name>`: the sound bank its cues play from (1-31 letters, digits or _).
  - A bad option line refuses the mod. Options apply only while your mod is on.
- **Fire shots:** `hod.enemy_shot(e, {id = 0x4068, category = 11, x = .., y = .., power = 1, attributes = ..,
  marker = ..})` queues one shot request on your own enemy; the game fires it from its shot registry at its next
  drain. Only inside that enemy's own `think` or `dying` handlers (anywhere else it returns false). `id` is needed;
  `category` defaults to 11 (enemy shots; 8 is spells), `x`/`y` to the enemy's position, `power` (0-1000) multiplies
  the enemy's attack value, `attributes` is the touch word (default `0x40000000`, harmless; `| 0x4000` poisons) and
  `marker` (a whole number) is handed to the shot (its `marker` field). Needs `option <id> template bat|legion`.
- **Preload shot art:** `preload <enemy id> <category> <shot id>` lines (up to 4 per enemy, after its enemy line):
  the proxy asks the game to load those shots when each of the enemies is made.
- **`hod.ceiling_push(x, y)`**: the stage ceiling's push-out (non-zero: a ceiling there), like `floor_push`.
- **Your own shots:** declare a DLL shot module clone with `shot <id> <clone slot> beside|instead` (the same slot
  space and the same 16-per-mod count as enemies; ids are shared, so an id names one line).
  `hod.on("shot_think", fn(s, dt), {filter = {shot = "beam"}})` runs every frame for each of those shots. `beside`:
  the template's update runs first; `instead`: only yours (the game still moves the shot by its speed).
  - Fields: `s.x`, `s.y`, `s.vx`, `s.vy`, `s.marker`, `s.owner` (the enemy that fired it, or nil); nil for shots
    that aren't declared.
  - `hod.shot_move(s, vx, vy)` sets its speed (px/s); `hod.shot_end(s)` ends it at its next frame by its template's
    own end. Both only on your own shots. `shot_end` needs `option <shot id> template legion_body` (Legion's
    falling body, the CotM puppet shots' template), the only option a shot line takes.
  - Puppet shots: fire with a marker, keep your own table keyed by `s.marker`, and set the speed each frame to
    `(target - position) / dt`. Sprite control (frame, flip, rotation, scale) comes later (part E).

## WebAssembly

- **Only imports from `"hod"` are allowed.** A module that imports anything else is refused at load.
  - Build with `-nostdlib -fno-builtin`. Otherwise the compiler may call `memset` or `memcpy`, which would be an
    `env` import.
  - There is no libm. `__builtin_floor` and `__builtin_ceil` become plain instructions. Write your own `sin` if you
    need one.
- **A WebAssembly `frame` handler gets only the global frame** (player 0). For per-player work use `after_update`,
  which every player's update calls with `(player, dt)`.
- **Handlers are function-table indices:** `hod_on("cast", 4, (int)(unsigned long)on_cast, 0)`. The signature must
  match the event's: cast is `int (int player, int kind, int index, int level)` and returns 0 native, 1 handled or
  2 refuse.
- **Player fields come from `get_num(p, "hp", 2)`**, which returns NaN when unreadable.
  - `heal`, `add_mastery` and `skill_power` match the Lua calls (`skill_power` returns NaN when unavailable).
  - Draw calls take numbers in place of option tables (see the comments in `bh_draw_api.h`).
- **Any trap turns the whole mod off for the rest of the start.** Actions it queued are dropped.

## Testing in the game

- **Stage start:** the camera always starts zoomed far out. Press **R3** each time to zoom in on the player.
  - Button presses during the chapter's intro page do nothing. Wait until the stage is running.
- **There is no status page inside a stage.** The status screen is only in the lobby, where stage buffs aren't live.
- **To give a character items for a test**, edit memory, then start the stage:
  - The save model is at game state `0x82933588` + `0x1018`.
  - A character's 15 saved equipment slots are at save model + `(character id x 15 + slot) x 4 - 20`, where the
    character id is the 0-based character number + 1 (Shanoa: 6).
  - Inventory bytes are at save model + `0x3E8` + item id (`0x13` = owned).
  - A glyph's item id is `0x80D` + its glyph index.
  - Write all this **before the stage starts**: the stage equips the character from the save model. Changing a live
    equipment slot does nothing, because the game builds the cast launchers when it equips.
  - Not every glyph fits every slot: Arma Custos put in Shanoa's slot 12 was dropped.
- The proxy's log, `hodmods\hodproxy.log` next to the game, has the mods' `hod.log` lines and every mod the engine
  turns off, with the reason.
