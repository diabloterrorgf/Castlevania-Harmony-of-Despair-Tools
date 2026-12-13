# HoD behaviour API, specification v0.2 (plan session, 2026-11-25; draft for review)

**Status of every check: `docs/research/TEST_STATUS_INDEX.md`** (since 2026-12-06; `C-api-*` rows). The "owed" lines
below are history; a new owed check is an index row, written here as "Game check: `C-api-<slug>`".

v0.2 answers review round 1 (high: 17 majors, max: 21). Mods describe behaviour as **Lua scripts and/or WebAssembly
modules** plus **JSON data**; one engine in the HoD proxy runs them through the game's own functions.

User rules:
- "Let's support both LUA and WebAssembly."
- "Nothing that is specific to that attack, character or spell should be hard-wired in our engine. If Shield Rod didn't
  exist, the LUA/WebAssembly/JSON should have the capability to completely re-create it."
- The engine owns *how* a capability is done safely, never *what* a mod does. Acceptance: re-create each of Dana's mods
  (Shield Rod first) from scripts + data alone, side by side with today's compiled features, then retire those.
- Slot reservations for new characters/modules: "Not yet" (so §10 builds on the existing player-module path).

Companions in this folder: FIELD_CATALOGUE.md (named fields; its character-specific rows are to be renamed by base
module, §4), the three INVENTORY_*.md, BEHAVIOUR_API_DRAFT.md.

---

## 1. In the .hodmod

Capability **`behaviour`** (third-party mods allowed; the Mod Loader notice says the mod runs scripts that can use only
this API). Block:

```json
"behaviour": {
  "api": 1,
  "scripts": [{"id": "rod", "lua": "files/behaviour/rod.lua"},
              {"id": "beam", "wasm": "files/behaviour/beam.wasm"}],
  "data": {"spells": "files/behaviour/spells.json"},
  "assets": {"sprites": [{"id": "rod", "path": "data/opd/weapon/ar/p_arsw1b.opd"}],
             "sounds": [{"id": "voice", "bank": "data/sound/vx_nathn.xsb"}]},
  "enemies": [], "characters": [],
  "families": ["wrexxial"]
}
```

| Key | Rule |
| --- | --- |
| `api` | API version (this spec: 1); a newer one than the proxy's: incompatible ("update the tools") |
| `scripts` | 1-16; `id` `^[a-z0-9][a-z0-9-]{0,39}$`; exactly one of `lua` (UTF-8 text ≤1 MB, loaded as text only) or `wasm` (≤4 MB, must pass the loader's validator, §8.4) under `files/behaviour/` |
| `data` | named JSON files (≤4 MB total, nesting depth ≤32) read with `hod.data(name)` |
| `assets` | ids for sprites, sound banks and the mod's own textures (PNG, v0.52 "`assets.textures`"); each `path`/`bank` a game-data path (`data/...` or `dlc:NN/data/...`, the loader's own path rules: lower case, no `..`, no device or absolute names) made by the mod's overlays/packages/recipes or the game's own |
| `enemies`, `characters` | §9, §10 |
| `families` | builds it runs on |

The loader writes the block's files for the start (`HOD_FEATURE_DATA\behaviour\<mod id>\`) and lists the mods in
`HOD_BEHAVIOUR`. Only mods on for that start load. `hod.data` is the only file access.

## 2. Execution model

- **One instance per mod per start**: one Lua state per Lua script, one WASM instance per module. Scripts of a mod
  exchange data through `hod.shared` (§5.10: copied values, not shared references).
- **Game thread only.** Every handler runs on the game thread at defined points. Engine hooks that fire on other threads
  (enemy shape registration, stat getters queried by other threads) never call scripts: they queue an event for the next
  game-thread point, or (stats, §5.4) apply modifiers the scripts declared beforehand.
- **One handler chain per event across all mods**, sorted by `order` (lower first, its result the next one's input), ties
  by the mod list; as the proxy's hub does today.
- **Budgets are instructions, not wall-clock** (so every machine turns a mod off at the same point): each handler call
  ≤200,000 Lua VM instructions (count hook, re-raised until the call unwinds: `pcall` can't catch it) or ≤2,000,000 WASM
  metered ops (§8.4); each mod ≤1,000,000 per frame. Wall-clock is logged, not enforced.
- **Re-entrancy:** handler depth ≤4. Actions that would fire `hurt`/`hit`/`stat`/`attack` from inside such a handler are
  queued and run after the outermost handler returns.
- **Failing closed:** a script error, a budget stop or a refused argument logs `<mod>: <script>:<line>: <why>` and turns
  that mod off for the rest of the start. The engine then **undoes everything the mod owns** (it tracks it): removes its
  actors and shots, ends its strikes, cancels its buffs, modifiers, timers and sounds, restores overrides and input
  masks, drops its handlers. The game continues. (A mod turned off in the Mod Loader is off from the next start.)
- **Time:** events `frame` (each rendered frame) and `tick` (a fixed 60 Hz step; the engine runs at most 4 ticks to
  catch up, then drops time). Handlers get `dt` (seconds, clamped to (0, 0.1]). `hod.time()` (seconds since stage start) was planned and is
  not built (the API index skips it): scripts count `tick` events or add up `dt`.

## 3. Online: authority

HoD's netcode runs each player's character on their machine; no mod restricts online play.
- **Owner-only effects:** `heal`, `restore_mp`, `spend_mp`, `buff`, modifiers, `add_mastery`, status changes, item and
  equipment changes, `strike` on a player's behalf, writes to a player's fields: they take effect only on the machine
  that owns that player (the local player); elsewhere they return false and do nothing. Remote players' fields are
  read-only. Copies of a remote player's actions run with `hod.is_replay() == true`.
- **Shared state** goes through `hod.net` (§5.12), which the engine carries on the game's own event channel.
- Enemies follow the game's own model (the host machine runs them); enemy scripts run where the game runs the enemy.

## 4. Types, units, objects

| Type | Meaning |
| --- | --- |
| number | Lua number / WASM f64 or i32 where marked; **NaN and ±inf are refused** by every call |
| px | world pixels, x right, y down |
| seconds | f64; `ticks` (60 Hz) where marked |
| angle | radians, 0 right, clockwise |
| handle | opaque, kind-checked, with a generation: a stale or wrong-kind handle makes the call a no-op returning nil/0 (Lua userdata compare and hash by identity; WASM i32 with generation bits) |
| element | names from the game's own element table (to be read from game data and checked in game; Dana's mods disagree on bits) |
| stat | `str, con, int, mnd, lck, atk, def` (getters) plus `hp_max, mp_max`; `hp`, `mp` through actions |
| box | `{x, y, w, h}` px relative to the object's origin unless `world=true`; w, h ≤ 1024 |

Objects are handles; data through **named fields** (`hod.get(h, "velocity.x")`, Lua sugar `h.velocity.x`), mapped per
build and base module by the field catalogue; read-only or writable within listed limits. **No field, kind, slot or
state is named after a mod or a mod's character**: identities come from the base module (e.g. "simon's slot 12",
"bat-based enemy") and from mod data.

Selectors (all capped): `hod.players()` ≤6, `hod.local_player()`, `hod.enemies{near=h, range=px, box=box, alive=true,
by="hurtbox"|"origin"}` ≤64 returned (512 scanned), `hod.actors{kind}` ≤96 (built v0.45), `hod.owner(h)`.
Shapes: `hod.shapes(h)` → the object's hurt shapes (`rect|circle|quad`, flags incl. `guard`), `hod.guard_box(player)`
(the native held-guard rectangle), `hod.union_box(h)`.

## 5. API (Lua names; WASM ABI in §8.3)

### 5.1 Events (`hod.on(event, fn, {order=n, filter=...})`, ≤64 registrations per mod, only during load or `stage_start`)

| Event | When | Args → return |
| --- | --- | --- |
| `frame`, `tick` | per frame / per 60 Hz tick (`filter={player=h}` for per-player) | (player or nil, dt) |
| `before_update` / `after_update` | around a player's native update | (player, dt) |
| `stage_start` / `stage_end` | | () |
| `spawn` / `remove` / `death` | an object appears / is removed / dies (`filter={kind}`) | (h) |
| `revive` | a player revives | (player) |
| `input` | local player only, before the native update | (player, buttons) → {consume=true} / {buttons=...} |
| `cast` | a skill/item/subweapon/art starts (`filter={kind, index}`) | (player, kind, index, level) → `"native"` (default) / `"handled"` (no native object, the cast succeeds) / `"refuse"` |
| `cast_preload` | the game preloads a skill's resources | (player, kind, index) → `"native"`/`"handled"` |
| `equip` | equipment or card slots change | (player, slot, item) |
| `hurt` | before damage lands on a player or enemy | (target, source, amount, elements, status, by) → {amount=, cancel=true (no hit reaction), strip_status={...}} |
| `hit` | after an attack lands | (attacker, target, hp_lost, elements) |
| `attack` | the player's own native hit is built | (player, hit) → {add_elements={...}, scale=n, cancel=true} |
| `mp_gain` | MP is gained (hearts, regen) | (player, amount, source) → new amount |
| `mastery` | the game awards mastery | (player, kind, index, points) → new points |
| `subweapon_cost` | the B-slot item's MP cost is read for a throw (sub-weapons, bullet souls, B-slot glyphs; built v0.35) | (player, item, cost) → new cost |
| `anim` | an object's animation event/frame | (h, anim, frame) |
| `draw_body` | the player's body is about to be drawn | (player, frame, palette): a notification, its return value is ignored; only `hod.body_override` changes the draw (below) |
| `menu` | a menu screen draws (`filter={screen="equip"|"status"|"pause"|"select"}`) | (screen, character id or nil) |
| `net:<name>` | §5.12 | (sender, payload) |

### 5.2 Characters (owner-only where §3 says)

`hod.heal(p, hp)`, `hod.restore_mp(p, mp)` (the game's recovery: popup + sync); `hod.spend_mp(p, mp)` → bool;
`hod.add_mastery(p, kind, index, points)`; `hod.has_status(h, status)`, `hod.cure_status(h, status)`,
`hod.add_status(h, status, seconds)`; `hod.modify_item(p, kind, index, change)` (built: v0.41), `hod.equip(p, slot, item)`,
`hod.owned(p, kind, index)` → count; `hod.invulnerable(h, seconds)`; `hod.set_state(p, state)` and
`hod.play_motion(p, motion)` (ids from the base module's tables); `hod.anchor(p, x, y, seconds)`;
`hod.fire_subweapon(p, item)` (the game's own launcher, for a second subweapon); `hod.input.suppress(p, buttons,
ticks)`, `hod.input.inject(p, buttons, ticks)`; `hod.with_override(h, {field=value}, fn)` (restored on every exit,
error and budget stop included; ≤4 nested); `hod.override_during(h, {field=value}, event_or_native_call)` for the game's
own calls the script doesn't make (Nathan's speed scope around native movement), named from a fixed list of hookable
native calls. (Both dropped v0.45: the `speed` / `jump` / `attack_speed` / `air_jumps` / `can_kick` modifiers and the
host templates' fields cover them.)

### 5.3 States and moves

`hod.state{id="new" or native id, enter=fn, update=fn, exit=fn}` → a custom state on top of the base module's state
machine; `hod.motion_map(p, {slot=motion...})` remaps the motion table for the frame; `hod.weapon_clip(p, clip)` chooses
the weapon hitbox clip; `hod.martial_art{command={...}, state=id, cost=mp}` registers an art and its command.

### 5.4 Stat and rule modifiers (declarative: applied natively, also on other threads)

`hod.modifier{player=p, stat="atk"|"str"|...|"speed"|"mp_regen"|"mp_gain"|"jump", add=n, scale=n, part="base"|"bonus"|
"total", weapon=item_or_nil, order=n, seconds=n_or_nil}` → handle. The engine applies the chain (by `order`) whenever
the game reads the value, on any thread, without calling scripts. Scripts change a modifier with `hod.set_modifier(h,
{add=, scale=})` from game-thread handlers. `hod.buff(p, stat, amount, seconds)` is shorthand.

### 5.5 Attacks (the game's collider; `hod.damage` doesn't exist: all damage goes through colliders)

`hod.strike{owner=h, box=box, power=n, elements={...}, status={...}, period=seconds (≥1/60), life=seconds, hits=n
(per target), group=id (pieces sharing a group hit a target once per period), follow=h, team="player"|"enemy",
on_hit=fn(target, hp_lost)}` → handle. `power` is the attack value the game's damage formula takes. `team="enemy"`
only for a mod's enemies (§9). `hod.hurtbox`: built in its own form ("v0.48: `hod.hurtbox`" at the end of this
file): a player's real hurt box replaced or grown; there is no script-made damage-taking box beside it.

### 5.6 Shots and scripted actors

`hod.spawn_shot{kind="<catalogue id>", owner=h, team, x, y, vx, vy, power, elements, variant, category, level, params}`
→ handle (the game's shot types and the installed mods' shot modules; `category`/`level` so the game treats it as a
spell, e.g. one a guard absorbs). `hod.preload_shot(category, id)` (built v0.45 with the preload lines' numbers: no catalogue kinds). `hod.spawn_actor{sprite=id, anim=n, x, y, layer, team, box,
hp=nil, script={tick=fn, hurt=fn, death=fn}}` → a scripted object moved/drawn by its `tick`. `hod.remove(h)` (own
objects, and hazards/shots the game allows removing). Physics: `hod.gravity(h, px_per_s2)`, `hod.floor_below(x, y)` (dropped v0.45: a `hod.cells` column and `hod.floor_push`),
`hod.floor_push(x, y, half_w)` (the stage's floor push-out), `hod.ceiling(x, y)`, `hod.wall(x, y)` (true if the game's left or right wall probe finds a wall there; no `dir` argument),
`hod.is_water(x, y)`.

### 5.7 Drawing (queued in handlers, drawn at the next render; a frame's queue is dropped while paused)

`hod.draw(sprite, frame, x, y, {layer, depth, list, relative="world"|"before_body"|"after_body", palette, tint,
blend="alpha"|"add", scale_x, scale_y, angle, pivot_x, pivot_y, opacity, flip})`; `hod.draw_quads{source={sprite,
frame} or {texture = id} (v0.52), verts={{x,y,u,v,color}...} (uv in the source's own space), layer, depth, blend}` (≤2048 vertices
per frame per mod); `hod.palette(sprite, row, colours)`; `hod.draw_layer(h, layer_index, {frame, visible, palette,
scale})` for multi-part objects; reads `player.body.frame`, `player.body.resource` and a 48-frame body history
(`hod.body_history(p, n)`) for echo effects.

**The proxy's overlay layer (`hod.overlay`, 2026-12-12; Lua only; `tools/hodproxy/behaviour/bh_overlay.h`).** For debug
overlays: quads and text drawn in back buffer pixels over the finished picture at Present (`ovl_d3d12.h`), so they stay
sharp at every zoom and use none of the mod's sprites, 512 draws or 2048 vertices. `hod.overlay.ready()` → bool (the
layer is drawing: a D3D12 swap chain hooked; false or no `hod.overlay`: draw with `hod.draw_quads` instead);
`hod.overlay.quads(verts [, {space}])` (4 vertices a quad, `{x, y, u, v, color}` or `{x, y, color}`, 0xAARRGGBB);
`hod.overlay.text(x, y, str [, {color, size, style, outline, space}])` (≤128 printable ASCII; size 0.25-16 = 1280x720
screen pixels a 5x7 font pixel, never scaled by the zoom; style `"collision"` (default), `"ai"` or `"panel"`);
`hod.overlay.text_width(str [, {size, style}])` → width, line: 1280x720 screen pixels (line: the font's line to line height, for spacing rows; 2026-12-12). `space` `"world"` (default, placed with the
camera the game draws the frame with) or `"screen"` (1280x720). Limits: 16384 quads and 1024 texts a frame for all
mods; a call lasts one frame; no publish for 250 ms or 2 frames: the layer is empty. **Styles** (`ovl_font.h`): the
player's font and size for the debug panel, the Hitbox overlay's collision text (its legend) and its AI labels, from
the Mod Loader's Settings, Overlay text, passed as `HOD_OVERLAY_STYLE="panel=<font>@<pct>;collision=...;ai=..."`
(font `5x7`, `5x7bold`, `outlined` or a Windows face name, `" Bold"` for its bold weight, a missing face: 5x7; pct
25-800 (the Mod Loader offers 50-400); defaults panel Consolas 125, collision Segoe UI 150, ai Consolas 125: user 2026-12-12). The Hitbox overlay
(version 4) draws there whenever `ready()`.

### 5.8 Sound

`hod.sound(asset_id, cue_name_or_index, {x, y, volume})` → handle; `hod.stop_sound(h)` (as built: `hod.sound(cue, x, y)` →
bool, handle, `hod.stop_sound(h)` and `hod.sound_playing(h)`, v0.45); `hod.voice_bank(p, asset_id)`
and `hod.mute_native_voice(p, true)` for a character's voice.

### 5.9 UI and menus (during `menu` events)

`hod.menu_text(slot_name, text)` (footer, status lines; ≤256 chars; built as a retained call, any time, 16 bytes:
"DSS G7" at the end), `hod.item_text(kind, index, name, description)`,
`hod.menu_value(name, value [, character])` (status-screen numbers, names from a fixed list; built: v0.38 at the
end), `hod.menu_draw(sprite, frame, x, y,
opts)` (built: Character Select v0.42, the lobby pages v0.51), `hod.menu_palette(costume, row [, character])` (per costume, not per player or slot: "v0.43:
`hod.menu_palette`" at the end). Status summaries for a non-live character read the save model
(`hod.saved_equip(character, slot)` and `hod.owned(nil, ...)` read this machine's save with no player; `hod.save_slot` was never built, and `hod.saved` is not built either).

### 5.10 Data, state, randomness, math

`hod.data(name)` (Lua: a read-only table; WASM: copied into a buffer the module allocates, §8.3); `hod.vars(h)` (lives
until the object is removed; players keep theirs across death and revive); `hod.shared.get/set(key, value)` (copied
numbers, strings ≤4 KB, flat tables); timers `hod.after(s, fn)`, `hod.every(s, fn)` (s ≥ 1/60; ≤256 per mod);
`hod.rand()`, `hod.rand_int(a, b)` (not synchronised between machines: an owner rolls and sends with `hod.net` when it
must agree; Lua's `math.random` is removed); math: Lua `math`, `hod.lerp`, `hod.clamp`, `hod.dist`.

### 5.11 Limits per mod (refusal beyond them; numbers to confirm by measuring)

Live strikes 32, actors 64, shots 64, timers 256, modifiers 64, buffs 32, handlers 64, draws 512 per frame, quad
vertices 2048 per frame, sounds 16 per frame, `net` sends 4 per second per player, log 64 KB per start, Lua memory 16 MB,
WASM memory 64 pages initial/256 max (16 MB).

### 5.12 Network

`hod.net.send(name, payload)`: payload ≤ 8 bytes (two u16 and one u32, the capacity of the game's spawn-event channel
Dana's cast announce uses); names hashed with the mod id (no clashes between mods); best effort (it can be lost: a script
resends what matters); ≤4 per second per player; delivered to every machine running the mod, sender included
(`sender == local` lets it ignore its own); peers without the mod get nothing extra beyond the native event the game
already handles. Receivers must treat payloads as untrusted (`hod.net.on(name, fn)` gets numbers only).

## 6. Removed or changed from v0.1

`hod.damage` (no game function: use `strike`); `hurt` returning 0 to cancel (use `{cancel=true}`); wall-clock budgets;
per-mod-first chain order; text `load()`; character names in fields (renamed by base module).

## 7. Lua front end

Lua 5.4 (MIT). Per script: `luaL_newstate` with a capped allocator (`lua_setallocf`, 16 MB per mod); libraries:
`base` without `load`, `loadfile`, `dofile`, `collectgarbage` (except `"count"`), `print` (→ the capped mod log);
`table`, `math` (no `random`, `randomseed`), `utf8`; a **curated `string`**: no `dump`, `rep` result ≤64 KB, pattern
functions (`find`, `match`, `gmatch`, `gsub`) refuse subjects over 4 KB and patterns over 128 chars, `format` output
≤4 KB; `table.concat` output ≤64 KB. No `io`, `os`, `debug`, `package`, `coroutine` (v1). Script files load in mode
`"t"` only. `require(id)` returns another of the mod's Lua scripts. The API is the global `hod`. The count hook re-raises
the budget error at every hook point until the handler unwinds; `__gc` metamethods are disabled (setmetatable refuses
`__gc`).

## 8. WebAssembly front end

### 8.1 Runtime

Chosen at implementation between wasm3 and WAMR (both permissive licences) by: maintenance status, security record,
metering support. Whichever is chosen runs only modules that passed §8.4. MVP + bulk memory + reference types (for the
function table); no threads, no WASI except a capped `log` import.

### 8.2 What an author does

Write C/C++ against the shipped `hod.h` (the imports below) and compile with clang `--target=wasm32` (wasi-libc or
`-nostdlib`), exporting `hod_init`, `hod_alloc(i32 len) → i32` and the module's function table. Players need no compiler.

### 8.3 ABI

- Module `hod` imports; numbers f64, handles i32 (with generation), booleans i32.
- Strings and buffers: (i32 ptr, i32 len) in the module's memory, bounds-checked by the engine each call; the engine
  never keeps a pointer across calls (memory may grow). Data the engine returns (`hod_data`, strings) is written into a
  buffer the engine gets from the module's `hod_alloc`.
- **Options tables** (`strike`, `spawn_shot`, `draw`, filters...) are passed as one JSON text (ptr, len) parsed by the
  engine with the same schema as the Lua tables (depth ≤8, ≤4 KB): one schema, two front ends.
- **Callbacks** (handlers, `on_hit`, actor scripts, timers, `with_override`'s function, `net` handlers) are i32 indices
  into the module's exported function table, with fixed signatures per callback kind (listed in `hod.h`); a wrong
  signature is refused at registration.
- Return values from handlers: a JSON text written into a module buffer (the same shapes as Lua's return tables), or 0
  for "no change".
- `hod_init` runs metered at load; a trap there turns the mod off.

### 8.4 Validation and metering

The Mod Loader validates every `.wasm` at install (a standard validator in hodlib) and **injects gas metering** (a
counter decremented per basic block, the import `hod_gas_out` called at zero) before writing it for the start. The proxy
refuses a module without the metering marker. Memory: declared max ≤256 pages or refused.

## 9. Enemies (a mod's enemies with behaviour)

An enemy is a clone of a game enemy module (as the Enemy Maker and the CotM enemies use today: `mod:<mod>/<enemy>` in
levels), with its data and a script:

```json
"enemies": [{"id": "pworm", "base": "bat", "stats": {...}, "drops": [...], "soul": {...}, "compendium": {...},
             "sprites": "...", "voice_bank": "voice", "preload_shots": ["worm-shot"],
             "script": "pworm", "think": "instead"|"beside", "touch": {"status": ["poison"]}}]
```

Its script gets `enemy` events: `think(e, dt)` (instead of or beside the base think), `hurt(e, source, amount, elements)
→ {amount, cancel, absorb=true}`, `death(e)` → `{sequence_ticks=n}` (the script runs a custom death for n ticks, then
the base death runs: chests, souls, Compendium, stage clear for bosses), plus §5's actions (`spawn_shot` with
`team="enemy"`, `strike{team="enemy"}`, layers, physics). The Level Editor places it like today's mod enemies; the loader
builds the clone as today (clone kit), with the script as its behaviour. `hod.enemy_tick(e, fn)` for enemies the mod
didn't spawn is refused (each mod owns only its own).

## 10. Characters

A character mod starts from an existing character's module (`"base": "simon"`), using today's player-module path (one
extra character; more slots: "not yet"). Its data: row, name, costumes and menu palettes (the host entry's
`"menu_palettes"`, "v0.43: `hod.menu_palette`"), voice bank, stats, starting
items, card/equipment slot names (from the mod, not the engine). Its scripts use §5.1 `before_update`/`after_update`,
`input`, `cast`, `attack`, `draw_body`, `menu`, §5.3 states/motions/arts, §5.4 modifiers. The engine adds no
character-specific code.

## 11. Acceptance plan

1. Engine skeleton + Lua: Refectio and Arma Custos re-created (cast level, mastery, modifiers, draw with blend,
   draw_quads from a sprite frame, sound), side by side with the compiled features.
2. WASM: Dana's refectio logic compiled against `hod.h`, same checks.
3. Shield Rod re-created entirely (13 timelines as data, Axe Knight and Medusa as scripted actors, guard box, leech
   on `hit`, invulnerability via `hurt{cancel}`, the rod's ATK via a weapon modifier), then retire the compiled feature.
4. The CotM enemies (§9), Familiars (shapes, status cure, owned copies, soul-steal shot), the card icon (`menu`), and
   Nathan (§10) last; each retires its compiled feature.
5. Each step: high + max reviews; game tests only with the user's OK.

## 12. Open questions

- Measure the budgets and limits on Nathan-sized scripts.
- The element table from game data; max MP offset; enemy clone `+0x229` meaning.
- The native calls `override_during` may wrap, and the menu slot names: lists to fill from the inventories.
- wasm3 vs WAMR (§8.1): check maintenance and metering before choosing.

---

# v0.3 amendments (answers review round 2: high 12+ majors, max 16; these override §1-§12 where they differ)

## A. Actions added
- **Self-damage / ally heal:** `hod.hurt_self(p, amount)` (owner-only, through the game's own damage path, never
  below 1 HP unless `lethal=true`; built as v0.46: `hod.hurt_self`); `hod.strike{power<0, team="ally"}` heals allies through the game's negative-damage
  collider (the way Uranus+Unicorn does), so a remote ally is healed on its owner's machine by the game.
- **Player motion in states:** writable `velocity.x/y` on the local player (±3000 px/s) inside `hod.state` handlers;
  `hod.base_call(p, name)` calls a **whitelisted, named base-module check** (list filled from the inventories:
  e.g. a slide's terrain-interrupt checks), returning its result. (Dropped v0.45: the checks became rules,
  `air_jumps`, `can_kick`, `air_backdash`.)
- **Modifiers:** `round="floor"|"ceil"|"none"` applied after `scale`; `part` removed (stats are getter totals; a
  bonus-only multiplier is the script's own recompute of `scale`, e.g. 1+(m-1)*growth, via `set_modifier`).
- **Mod shots:** a `shots` block (id, base shot module from the kit's shot clones, sprite, category, spell id,
  variant, preload) and per-tick control of a spawned native shot (`hod.shot_set(h, {x, y, vx, vy, anim, frame,
  mirror, angle, scale})`), so a guard can absorb and learn it as a native spell; `spawn_shot` gets `team` restricted
  as `strike` (enemy team only for a mod's own enemies).
- **Enemy layers:** `draw_layer` adds `anim`, `anim_speed`, `mirror`, `angle`, `offset_x/y` (hurtboxes follow the
  native layer).
- **Menus (card icon):** events `menu_slot_icon(screen, slot, dim) → {sprite, frame}` and `menu_column(screen,
  column) → {as_character=base}` during that column's draw only; screen names from a fixed list of the 5 equipment
  screens plus status/pause/select.
- **Mastery:** `add_mastery(p, kind, index)` awards one point per call (the game's 8245D008), up to 60 calls a frame.

## B. Limits are soft, and per owner
- Hitting a limit returns nil/false (the script decides); only errors and instruction budgets turn a mod off.
- Limits count **per owning player** (each player's instance of a mod's behaviour), so a 6-player game gets 6x;
  plus an engine-wide cap across all mods (to measure). The "every machine turns off at the same point" rationale
  is dropped: a mod may stop on one machine only, and it says so in the log.
- WASM budgets restated in one unit: per handler ≤2,000,000 gas, per owner per frame ≤4,000,000 gas.
- **Work inside engine calls is charged:** every API call costs gas/instructions in proportion to its work (items
  scanned, bytes copied or parsed, vertices); Lua's library functions that walk data (`table.sort`, `utf8.len`,
  `string.upper/lower/reverse/byte/char/sub`) are wrapped and charged by length; WASM bulk memory ops are charged per
  byte by the metering pass.
- Caps added: `hod.shared` 256 keys / 256 KB; `hod.vars` 64 keys per object; deferred-action queue 256; off-thread event
  queue 1024 per frame (older dropped, logged); net receive queue 64 per sender per second (extra dropped before any
  handler runs, so a peer can't turn another's mod off); registrations: `net.on` 32, `state` 32, `martial_art` 16,
  `override_during` 16; live sounds 32.
- `hod.data` in Lua is a lazy read-only view (no 4 MB materialised table); in WASM it's read by key path into a
  caller-supplied buffer (returns the needed size; no `hod_alloc` callback from inside imports).

## C. Safety
- **Integer arguments** are range-checked against the base module's and the game's tables (items < the game's item
  count, slots by class, states/motions per base, layers per object, palette rows 0-15, cue indices per bank).
- **Save writes** (`modify_item`, `equip`): only items the mod declares in its `behaviour.items` list (its own, another mod's, or the game's own by `{"official", "kind"}`), counts ≤ the game's
  per-item max (9; 1 for kind 15; v0.41 clamps to it), slot class and "usable by" checked; they are permanent (listed in the Mod Loader notice), and not part
  of the fail-closed undo.
- **Base-game enemies:** scripts get `hurt`/`death`/status/`remove`/`invulnerable` only for their own mod's enemies and
  objects; base-game enemies are read-only (standing rule: never hook or edit base-game enemies; reading them is fine).
- **Fail-closed undo, completed:** a player in a mod's custom state is returned to the base module's idle state;
  motion maps, martial arts, `draw_body`, voice banks/mutes, anchors, invulnerability, palettes and item texts revert;
  a mod enemy whose script stops runs its base death at once (drops/chest/clear still happen), so no boss is left
  undying; mod shots are removed.
- **Net carrier:** payloads never reach the game's own handler as an item id: the engine sends a reserved, invalid item
  value in the item register and carries the payload in fields the native handler ignores; the usable size is **to be
  measured** (proven: a 16-bit tag + 16 bits). Names map to tags per mod. The sender field is the game's own owner of the
  event (checked against the sending machine's players); forged owners are dropped.
- **WASM metering:** the injector refuses input that already imports `hod_gas_out` or carries the marker; the proxy
  checks the marker signature the Mod Loader writes (HMAC with a per-install key) and refuses anything else.
- **WASM runtime choice** adds: no `thread_local`, no exception/signal handlers, software bounds checks, a boot check
  (the proxy's known `thread_local` boot crash); MVP only (the exported function table is MVP; reference types dropped).
- `with_override` excludes authority fields (`is_local`, owner, team).

## D. Characters without Nathan's shape
§10 is generalised: a character's def-clone, ID/name, model folder, the module functions the host library must force,
and the player-extension size (8192 for Nathan) are **all mod data** in `characters[]`; FIELD_CATALOGUE's `nathan`
enum entry and Nathan's slot names are removed (a character is identified by its base module plus the mod's row).

## E. To verify in code and in game before v1 (research, not spec)
1. Which thread each hooked function runs on (incoming damage, enemy HP, stat getters, the attack build, MP gain,
   mastery): return-value events must be game-thread or become declarative like modifiers.
2. Where enemies run online (host only, or every machine as Dana's modules suggest) and where a client's hit on a
   scripted enemy is decided; then fix §3/§9 per event (think, hurt, death, actor ticks).
3. The spawn-event channel's real payload capacity and which fields the native handler reads.
4. The game's element table; max MP; the enemy clone `+0x229` field.
5. The budgets and limits on Nathan- and Familiars-sized scripts with 6 players.
6. wasm3 vs WAMR against §C's runtime rules.

---

# v0.4 amendments (research results, 2026-11-25; sources: RESEARCH_WASM_RUNTIME.md here, RESEARCH_BEHAVIOUR_FACTS.md in the proxy session's folder)

- **WASM runtime: wasm3** (MIT, v0.9.x pinned), built into the proxy with `-Dd_m3GuardedMemory=0` (software bounds
  checks, no `__try` handler), `-DM3_THREAD_LOCAL= -DM3_HAS_THREAD_LOCAL=0` (no thread-local), checked with `dumpbin`
  (no TLS directory, no vectored-handler import). **Its built-in gas metering** (`m3_SetResourceLimit`, weighted per op)
  replaces §8.4's install-time injection and signed marker (simpler, and no marker to forge). Its weak CVE history means:
  the commit pinned, the 0.9.x CVEs re-checked, a separate validator (and a fuzz pass in tests) in front of it. Fallback:
  WAMR's classic interpreter (needs a local patch for its thread-locals).
- **Net channel (confirmed in the generated code):** for kind 11/sub 1 the native handler reads only owner, kind/sub
  and three stack words; the rest is a raw 20-byte record: **88 payload bits after a 16-bit tag** (§5.12's 8 bytes fit;
  amend to "≤11 bytes"). Each channel gets its own r9/r10 tag; any item value is safe natively. **Lossy:** ≤31 records
  per outgoing packet, and a receiver drops whole packets when a player's queue holds 10; the engine paces sends so
  mods stay under both (the per-mod rate is a share of that). The owner isn't in the record (the game applies it to the
  routed player), so a peer can't forge it; whether routing is tied to the sender's connection is still to trace.
- **Elements (bit order confirmed in 82240538):** 0x400 lightning, 0x800 holy, 0x1000 dark; status 0x8000 stone, and
  0x2000/0x4000 curse/poison (one more check: Nathan's table uses 0x2000 for poison). The engine's names map to these.
- **Max MP** = stats+20 + stats+32 (confirmed); **enemy clone +0x229 = the gravity flag**.
- **Online hits:** only the attacker's machine takes HP off an enemy (8224E700 inside 82246DF0, confirmed), so an
  enemy's `hurt` handler runs on the attacker's machine; §3/§9 amended: enemy `hurt`/`death` decisions run where the
  hit is applied; whether enemy AI (`think`) runs on every machine is still open (needs a game run). **Answered
  2026-12-05 (`ONLINE_SYNC_AND_DESYNC.md` §1.6): it runs on every machine; only 12 exe classes (type 15) and the
  bosses (type 10) take the host's decisions.**
- **Still open:** (1) which thread each hook runs on: needs a thread census in the hub (a dev-proxy change) and one game
  run; (2) where enemy AI runs online: one game run with two machines or careful tracing; (5) budgets: need the
  prototype.

---

# v0.5 amendment: threads (confirmed in game, 2026-11-25 run; RESEARCH_BEHAVIOUR_FACTS.md)

There is **no single game thread**: every hooked function (player update, shape registration, incoming damage, stat
getters, attack build, colliders, owner draw, sub-weapon cost, spawn event, enemy HP) ran on 4+ host worker threads of
one pool; the player update rotated through all 4 within 8 calls. Whether calls overlap in time is still unmeasured.
So §2's "game thread only" is replaced by:
- **Each mod instance has one lock.** Every handler of that mod runs under it (on whatever worker thread fires the
  event); a mod's Lua states / WASM instances are only ever touched under its lock. Return-value events (`hurt`, `stat`
  via modifiers, `attack`, `cast`, `subweapon_cost`, `mp_gain`, `mastery`) block their worker until the handler returns,
  bounded by the instruction budget.
- **Lock order** is fixed: a mod's lock is never taken while a game lock (the collision lock) is held. Events fired
  from inside game-lock regions (shape registration, collision lists) are queued and run after the game lock is
  released (§2's queued path), never synchronously; actions that need a game lock take it inside the mod's lock, and
  the engine never takes a mod's lock from inside one.
- **Modifiers** (§5.4) stay declarative and lock-free to read (atomic snapshots), so getters on any thread never wait.
- Per-object state (`hod.vars`) belongs to the mod and is guarded by its lock.
- To measure before v1: overlap (an in-flight counter per hook) and the cost of the per-mod lock under 6 players.

---

# v0.6 amendments (review round 3: high 5 majors + 1, max 5; all on the v0.5 threading model; override earlier text)

## A. Locks
- **One recursive lock per mod** (re-entry on the same thread allowed, depth ≤4). **A worker holds at most one mod's
  lock at a time.** A handler chain runs each mod's handler under that mod's lock in turn, releasing it before the next
  mod's handler.
- **Actions that fire events** (`heal`/`restore_mp` → `mp_gain`, `add_mastery` → `mastery`, `fire_subweapon` → `cast`/
  `subweapon_cost`, `equip`, `spawn_*`, `remove`, `strike`, `set_state`...) never run while a mod lock is held: they are
  **deferred** (C) and run with no mod lock held.
- **Native critical sections:** the engine counts, per thread, the game's critical sections held (through the import
  thunks of EnterCriticalSection/LeaveCriticalSection and its own collision lock). When a return-value event fires
  while any is held, or would wait longer than the cap below for a mod lock: the engine **try-locks**; on failure the
  event gets its **declared default** and a logged miss (as the Familiars port already does at 82246DF0).
  [Built only for the collision lock (`ThreadState::collision_lock`). The critical-section count was never hooked; its
  unused field `game_cs` was removed 2026-12-06 (work/collision_lock_1206/FINDINGS.md §4.2: mod-lock waits stay
  bounded, at most 50 ms, so this is a stall risk, not a deadlock). Counting it needs a hook on the
  `RtlEnterCriticalSection` import: only if a stall is ever seen.]
  [Proxy locks held across game calls (2026-12-06, not an API change): `g_bh_art_lk`, `g_vl_lk`, the roster's lock and
  `g_bh_mcost_lk` are waited for with `srwwait::srw_for` (20 ms; roster 50 ms) instead of a plain acquire. A timeout logs
  (the first 8, then every 1000th) and degrades: the frame's mod art / palette_of / menu_draw sprites are not drawn,
  a voice bank is queued without the language switch, a roster tick or swap press is skipped (a received message is
  kept, a failed send's dirty mark owed), the Martial Arts line stays the game's. The roster's table build and save
  sites stay unbounded. So no cycle through an unresolved indirect call can hang the game
  (`work/proxy_followups_1206/BOUNDED_WAITS_PLAN.md`; test `tests/harness/test_bh_waits.cpp`).]
- **Lock-free rules for hit resolution:** besides modifiers (stats), a mod declares **damage rules** the engine applies
  without calling scripts and without locks: `hod.damage_rule{target=p|mod_enemy, when={elements=..., status=...,
  flag=field}, cancel=true | scale=n | strip_status={...} | absorb=true, seconds=n}`. Shield Rod's invulnerability,
  Neptune's resist, Pluto's immunity and the Poison Worm's absorb become rules a script turns on and off; the `hurt`
  event remains for anything a rule can't say (with try-lock + default).
- **Wait cap:** a hook on an enemy, collider or hit path waits ≤ 0.25 ms for a mod lock, then takes the default; other
  hooks wait ≤ 2 ms (to measure).

## B. Overrides
`with_override`/`override_during` use an **engine-owned override stack per object and field**, under a short engine
leaf lock: each override pushes, restoring pops and recomputes from the base value (never a saved copy), so two mods
on two threads can't leave a field wrong; no mod lock is held across the wrapped native call.

## C. Immediate and deferred actions; drain points
- **Immediate** (allowed inside any handler): reads, `vars`, `shared`, modifiers and damage rules (set/clear), queuing
  draws and sounds, `hurt_self`/`heal` amounts recorded for C's drain.
- **Deferred** (queued): `spawn_shot`, `spawn_actor`, `strike`, `remove`, `set_state`, `play_motion`, `fire_subweapon`,
  `equip`, `modify_item`, `heal`/`restore_mp`/`add_mastery` (applied through the game), `net.send`, the fail-closed undo.
  They run at the **owning object's next update hook** (the player's update 8244FFF8, or the mod enemy's think), with no
  mod lock held, in order.
- **Drain points named:** per-player `frame`/`tick` events, timers of that player's owner, and its deferred actions run
  in that player's update hook; global `frame`/`tick` (player nil) and global timers run in the first player update of
  each frame (one designated worker per frame by an atomic frame counter); enemy-owned work in the enemy's think.
- **Draw queue:** double-buffered per mod; handlers write the back buffer, a frame swap (atomic) at the global frame
  point, the owner-draw hook reads the front buffer without any mod lock.
- Every entry from a hook into a script is its own protected call (`lua_pcall` / wasm3 call with trap capture): an
  error never unwinds across native frames.

## D. Online
`strike` and player-team `spawn_shot` run **on replays too** (other machines then show the hits and numbers, as the
game does; the game itself takes enemy HP only for the local attacker, 8224E700), with `on_hit` reporting
`hp_lost = 0` there; heal, MP, buffs, mastery, status and items stay owner-only. A negative-power ally strike exists on
the ally's machine through the replay.

## E. wasm3 on a worker pool
With wasm3's thread-local removed, a **per-runtime stack base is set at each call entry** (a small local patch) plus a
call-depth cap, so its stack check uses the current worker's stack; nested calls into the same runtime from inside an
import are allowed to depth 4 (to verify on 0.9.x). Bulk memory is refused by the validator (MVP only; authors
compile with `-mcpu=mvp`). §8.3's `hod_alloc` callback is replaced everywhere by caller-supplied buffers that return
the needed size.

## F. Smaller fixes
- Lock granularity: one lock per mod (not per owner); `hod.vars` of an object is guarded by the owning mod's lock.
- Blocking events list completed: `hurt`, `attack`, `cast`, `cast_preload`, `input`, `draw_body`, `subweapon_cost`,
  `mp_gain`, `mastery`, `menu_slot_icon`, `menu_column`, enemy `hurt`/`death`; each declares its default result.
  `stat` is modifiers only (§5.4: "from handlers", not "game-thread handlers").
- Chains: a `cancel=true` result stops the rest of that chain.
- `menu_value(name, {add=n})` adds to the native value (or `{set=n}`). (Built as v0.38 at the end: retained rows,
  every character or one.)
- Net: 120 bits − the 32-bit tag = 88 bits, about 10 usable bytes (floats only as normal finite values); pacing checks
  the live record vector before appending (the game's own records must not be pushed out); one rate rule: a share of the
  measured channel, per mod per player (the "4 per second" figures removed); the compiled features' tags reserved while
  they run side by side.
- API gaps: `hod.point_solid(x, y)` (823C2340, for the code that wants it), `hit`'s attacker can be a shot handle, a
  generic "filter the base's death shots" option for mod enemies.
- FIELD_CATALOGUE to be updated (v0.3 D: the `nathan` enum and slot names removed); `behaviour.items` added to §1's
  table.

## G. Needs the user's decision
**Nathan's Holy Barrier** (Jupiter+Unicorn) removes hazards near him, which are mostly **base-game enemies' shots**.
v0.3 C made base-game enemies read-only. Does destroying a base-game enemy's projectile (as a shield blocks a shot)
count as editing base-game enemies? If allowed: a hazard selector plus `hod.destroy_hazard(h)` (projectiles only, never
the enemy itself).

**G answered (user, 2026-11-25):** "Yes, gameplay modification to base enemies in this was an interactive is just like
attacking, blocking, etc." So gameplay *interactions* with base-game enemies are allowed: hitting them (`strike`),
blocking or destroying their projectiles (a hazard selector + `hod.destroy_hazard(h)`), statuses applied through the
game's own hit rules. What stays forbidden is editing or hooking their AI/code (the standing rule); scripts get no
`think`/`hurt` handlers or field writes for base-game enemies, only these interactions.

---

# v0.7 amendments (review round 4: high 4 majors, max 2; override earlier text)

## A. Declared answers for every blocking event (a miss never changes behaviour)
Every return-value event also has a **declarative form the engine applies without a lock**, so a lock miss falls back
to the mod's own declared answer, never to the native default:
- `cast`: each registration declares `result="handled"|"native"|"refuse"` and `miss=` (default = `result`); a mod that
  owns a skill declares it in a lock-free claim table (`hod.claim_skill{kind, index}`), so replays drained under the
  game's critical section (82463A68) still get "handled" on every machine.
- `input`: declared consumes (`hod.input.claim{combo, consume=true}`), lock-free; the handler is notified afterwards.
- `draw_body`: a lock-free body override record per player (`hod.body_override(p, {frame_map=..., palette=...,
  layers={...}})`) the draw path reads; `draw_body` handlers only update it.
- `subweapon_cost` (built v0.35), `mp_gain`, `mastery`: modifiers (`hod.modifier{stat="subweapon_cost"|"mp_gain"|"mastery", source=
  "hearts"|..., add, scale, round}`), lock-free.
- enemy `death`: `death_ticks` and `death_script` in the enemy's data; the base death waits that long regardless of a
  miss. `hurt` already has damage rules (v0.6 A); each event lists its declarative form, and the script handler is
  delivered afterwards through the deferred path (never dropped: queued, capped, logged when full).

## B. Drawing in the same frame
- **No global swap.** Each owner publishes its draw list **at the end of its own update hook** (its draw comes after its
  update); `draw_body` may add **layers drawn in that same draw call** (body-frame-keyed overlays stay in step).
- **Buffers:** three per owner with an epoch: the writer fills one, publishing makes it current, the draw path reads
  the current one under a reader count; a buffer is reused only when its reader count is 0 (no use-after-free, whether
  or not update and draw overlap).
- `menu_draw` and menu work (C) don't use the frame queue.

## C. Menus
`menu`, `menu_slot_icon` and `menu_column` run **synchronously on the menu's own draw path** (try-lock, declared
default: draw nothing extra); menu screens have their own frame point (the menu draw) for their timers and drawing, so
Character Select, pause and the equipment/status screens work with no player updating.

## D. Base-game projectiles
`hod.destroy_hazard(h)` goes through **the game's own shot-destroyed/blocked path** (as a guard or shield block does),
applied at the shot's own update (deferred to it), never an immediate free; it follows `strike`'s online rule (runs on
replays too, so every machine shows the shot gone). No field of a base-game enemy or its shot is written by a script.

## E. Smaller rules
- **Action classes completed:** immediate only from the owning object's own update/think (field writes, `spend_mp`
  with its bool, `invulnerable`, `anchor`, statuses, `input.suppress/inject`, `motion_map`, `weapon_clip`, `palette`,
  `voice_bank`, `shot_set`, `draw_layer`, `base_call`); from any other handler they are deferred (and `spend_mp` returns
  a handle whose result is known after the drain). While the game critical-section count is above 0, immediate actions
  that call game code are refused (the game takes obj+0xB0 before the collision lock).
- **Drain timing:** a hook's deferred actions run at the **end of that same owner's hook** when queued during it;
  otherwise at the end of its next update. A deferred state change is dropped if the native state changed since it was
  queued (a hurt transition wins). `on_hit`, `on_touch`, actor ticks (each actor owned by its spawner's owner),
  `net:` handlers and queued notifications drain at their owner's update; a missed non-blocking notification is queued.
- **with_override vs deferral:** it wraps only immediate work; the game's own calls are wrapped with `override_during`.
  A native write made during an override is kept (the stack records the base value written by the game).
- **Re-entry:** a chain fired on a worker already holding mod A's lock gives other mods their declared answers (A) and
  queues their handlers.
- **Fail-closed undo:** modifiers, damage rules, claims and body overrides are withdrawn **at once** (lock-free tables);
  object removal and the base death of a mod enemy run through C's/D's paths; anything left is flushed at `stage_end`.
- **Damage rules:** rules of all mods are applied in `order` (ties by mod list) before the `hurt` chain; a cancelled or
  absorbed hit still fires `hit` (with `hp_lost = 0`, `cancelled=true`) so effects can react; rules can be timed after a
  hit (`after_hit_seconds`), and `mp_gain` modifiers take a `source` filter.
- **wasm3:** no nested entry into the same WASM runtime (a re-entrant event gives its declared answer); host callbacks
  are replaced by push/pop imports.

---

# v0.8 amendments (review round 5: high 3 majors, max 2; override earlier text)

- **Attack rules:** `hod.attack_rule{player, add_elements={...}, scale=n, hits=n|seconds=n}` (`weapon` dropped in v0.47) lock-free,
  set from the owner's update (Mercury's paid swing), read by the attack build (8246C408) on any thread; `cast_preload`
  is answered by the same claim table as `cast`.
- **Withdrawn claims refuse:** when a mod is turned off, everything it claimed for a **mod-added row** (a skill, glyph,
  slot icon, column) answers `refuse`/"draw nothing" from then on, never the native default (the game can't build a row
  it doesn't have); a row the game owns returns to native.
- **Snapshots for every lock-free table:** claims, rules, modifiers, body overrides and menu tables are published as one
  immutable, range-checked snapshot under the same epoch/reader-count scheme as the draw buffers; withdrawing publishes an
  empty snapshot; nothing is freed while read. `body_override` is checked at draw time: a remapped frame must be 0 to the
  body resource's own frame count - 1 and not an empty frame (the game's frame lookup 823D1660 checks the same:
  resource +0x38 count, +0x44 entries, entry +41 part count; since 2026-12-01); a palette may be any row 0-255
  (every player's .col has 256 rows; rows past a character's costumes may draw black). A value it can't use is logged
  (first time, then at each power of two) and that draw keeps the game's own.
- **destroy_hazard (no hook):** the engine sets the game's own dead/ignore byte (+0x17) of a hazard entity (flag 0x10,
  neither player nor enemy) with one atomic store, from the destroyer's update; the game's entity manager removes it.
  Selector: `hod.hazards{near=h, range=px}` (≤64). No base-game code is hooked or edited.
- **Declared answers are final:** handlers of a blocking event are notifications once a declared form exists; a claim
  table entry may carry `mp_cost` the engine checks and spends atomically (a miss never gives a free cast). Claims and
  input claims of several mods combine in chain order, `cancel` stopping the rest. `claim_skill` takes an optional
  `character=base` scope.
- **Menus are tables:** `menu_slot_icon`, `menu_column` and `menu_value` are lock-free per-character/slot tables
  (card icons are data); the menu event only updates them. (Replaced for `menu_value` by v0.38: rows in the shared
  256-row menu table under its SRW lock, as `item_text` / `menu_footer` / `item_name`; the hook only reads.)
- **spend_mp:** returns `true`/`false` when immediate; from elsewhere returns `nil, handle` (never a truthy handle);
  `hod.result(handle)` → nil until drained, then bool; deferred actions take `if_paid=handle`.
- **Owner's own update:** no wait limit there (it's the owner's own work); "immediate" includes handlers fired inside it
  (`before/after_update`, `input`, `cast`, `attack`, `state`); deferred work drains at the end of update/think only, never
  in a hit-path hook.
- **Owner scope for owner-less calls:** `subweapon_cost` and hearts `mp_gain` find their player through a per-thread
  owner scope set around the player's update; in menus, the local player.
- **Draw buffers:** per (mod, owner), published under that mod's lock; if no buffer is free the previous list stays and
  this frame's is dropped; global-handler draws publish at the menu or first-player frame point to a world list drawn by
  the stage's draw; enemy-owned draws publish in the enemy's think and draw with the enemy. §5.7's "dropped while
  paused" is replaced by this.
- **Menus online:** the menu frame point drives only menu-registered work (no double `frame`/timers).
- FIELD_CATALOGUE: its per-character text is removed before implementation starts (tracked since v0.3 D).

---

# v0.9 amendments (review round 6: high 1 major, max 5; override earlier text)

- **MP on claims, owner only:** a claim's `mp_cost` is checked and spent only on the owner's machine; on a replay or a
  non-owner machine the claim gives its declared result with no MP check or write (§3). When several mods claim one
  skill, the first non-native claim in chain order decides and only it charges.
- **Added rows are pre-claimed:** the `behaviour` block lists the mod's added rows (`"rows": [{kind, index,
  default="refuse"}]`); the engine claims them as `refuse` at load, before any script runs. Scripts can only upgrade
  them; a load failure (syntax error, trap, refused module) or any later withdrawal leaves the `refuse` entries (the
  withdrawal snapshot keeps them).
- **Tables never drop a publish:** lock-free tables use allocated snapshots freed when no reader holds them (epoch);
  a publish that can't happen yet stays pending and goes out at the next point; readers also check the mod's "off"
  flag (a turned-off mod's rules stop applying at once even before the empty snapshot lands). Only draw lists may drop a
  frame.
- **Counters beside snapshots:** each rule has a stable id with lock-free counters/timestamps kept across republishes
  (never below 0); `attack_rule` counts **swings** (the engine's swing start), or uses `seconds`.
- **Locks inside the owner's update:** the unlimited wait applies only when this thread holds no game critical section
  and no game lock; otherwise v0.5's queueing and v0.6 A's try-lock with the declared answer still apply.
- **Damage rules and heals:** rules apply to damage only (negative amounts are heals and pass) unless `heals=true`;
  rules take `set=n` besides `scale`/`cancel`.
- **Hazards:** `hod.hazards{near, range≤256, enemy_owned=true (default)}` excludes player-owned objects, engine-owned
  objects (any mod's shots, actors, strikes) and anything not flagged as a projectile; the engine re-checks the handle
  (table slot, flag 0x10, not engine-owned) in the same call right before the +0x17 store; the engine re-validates its
  own objects by game handle on every use.
- **Owner scope:** stored in a TLS slot or a thread-id table, never `thread_local`; cleared outside updates; no scope =
  the native value.
- **Timing of table changes:** a change made in `input`/`before_update` is seen by `cast`/`attack` in the same update.
- **Full queues:** a full notification queue drops the oldest and logs it (the earlier "never dropped" is withdrawn).
- **An owner leaving online:** its actors, strikes, timers and deferred work are removed/cancelled when the game drops
  the player.
- **Menus fully retained:** `menu_text`, `menu_draw`, `menu_palette` and `item_text` are retained tables too (no per-frame
  try-lock flicker).

---

# v0.10 amendments (review round 7: high 1 major, max 1; override earlier text)

- **Off flag = withdrawn answers:** a reader that sees a mod's "off" flag answers as withdrawn (refuse for the mod's
  listed added rows, native for rows the game owns), never "skip the mod"; rules and modifiers of an off mod stop.
- **Lua budget holes closed:** (1) lstrlib's `match()` gets a step counter charged to the handler's budget (raises the
  budget error at zero), so pattern backtracking can't run unmetered; (2) every metatable the engine creates has
  `__metatable` set (scripts can't reach or edit them; no `__gc` finalizers, which Lua runs with hooks off); (3) every
  string is capped at 64 KB when created (concatenation included), the allocator charges bytes to the budget, and
  table-shifting functions (`table.insert/remove/move/unpack`) and long-string comparisons are charged per element/byte.
  All Lua work the engine does in C (pushing arguments, making handles, formatting errors) runs inside the protected
  call; non-string error values are logged by type only (never `__tostring`), so nothing reaches `lua_atpanic`.
- **Lua states:** one state per mod (its scripts share it; `require(id)` loads another of the mod's scripts into it).
- **Queues by class:** lossy notifications (`hit`, `anim`, `frame`) are evicted first; correctness notifications
  (claimed casts that charged MP, mod-enemy `death`, paid handles) are never evicted: if their reserved room overflows,
  the MP is refunded and the mod fails closed with the undo.
- **Owner's update wait:** capped at 50 ms (then the declared answer, queue, log): a guard for game locks the engine
  can't see.
- **Owner scope:** set around the player's update, at the menu frame point (local player), and at a fixed list of base
  functions whose arguments carry the player (heart pickup 8245BCA8 sets `source="hearts"`); otherwise native.
- **Claims:** the loader derives each mod's added rows from its own overlays and packages (beyond the base tables) and
  pre-claims them `refuse` (a `rows` entry can say `default="native"` for package rows that work natively); scripts can
  change a claim's answer (including back to `refuse`) but never remove it; when the deciding claim's MP check fails the
  cast is refused. A `refuse` claim answers `cast_preload` with "load nothing". Claims, input claims and menu tables are
  scoped by base module **plus** the mod's character row (or a player), so a character built on Simon doesn't affect
  real Simons.
- **Swings:** a swing is generic: a new native attack
  instance (`swing_motions` dropped in v0.47); an attack rule's coverage is fixed at swing start for all that swing's attack builds; scripts can read rule
  counters.
- **Hazards:** `enemy_owned=true` includes stage-owned (unowned) hazards and **enemy-team shots of mod enemies** (removed
  through the owning mod's own removal path, with a notice to its script); player-owned and other engine objects stay
  excluded. The remaining race with the game freeing an entity on another worker is the same one the game's own code
  has. §5.6's `hod.remove` is own objects only.
- **Damage rules:** `set=n` is ≥0 unless `heals=true`.
- **hurt_self:** takes `reaction=false` (no flinch), for drains. (Built as v0.46: `hod.hurt_self`.)
- **Reserved net tags** for the compiled features are a data list, each dropped when its feature retires.

---

# v0.11 requirement (user, relayed 2026-11-25): item icon sheets

User, verbatim: "We dont need to fix it now, but make sure the new LUA/WebAssembly version can and does it." ("it" =
the item icon-sheet merge.) The game takes all four item icon sheets (icon21_{item,sub,armor,weapon}.dds) from the
highest-numbered package that ships any (82595678), so per-mod sheets can't coexist.
- **Capability:** a mod declares icon cells in its `behaviour` block (`"icons": [{"id": "familiar-card", "sheet":
  "sub"|"item"|"armor"|"weapon", "art": <asset id or a resources file: e.g. the player's SotN DRA.BIN icon 265 with
  palette 272>}]`). The **loader** builds one merged set from the stock sheets plus every enabled mod's declared cells,
  puts it in the highest mod package, and assigns cell numbers; each mod gets its numbers by reference (`hod.icon(id)`
  in scripts, and `{"icon": "familiar-card"}` references in its table recipes, resolved at install). No mod hard-codes
  a cell number; no engine code is specific to any mod's icons.
- **Acceptance:** the re-created Familiars shows Dana's SotN card relic icon on the five cards, in the item description
  and in the lists (the compiled port today shows the gold Enchanted-soul icon, FAM_ICON = 22).
- Recorded with it (not fixed, the user's call): chest chances are multiplied by 10 by the game (sub_823AA600) before the
  roll over max(total, 10000); the ported mods' chest weights (and Dana's) are therefore ~10x the intended chance. The
  behaviour API's chest data should state chances in the game's real units.

---

# v0.12 amendments (review round 8: high 0 majors, max 1; override earlier text)

- **Lua built with tighter limits:** `MAXTAGLOOP` 16 (an `__index`/`__newindex` chain at most 16 deep), a `__call`
  chain cap (as Lua 5.5), `LUAI_MAXSTACK` lowered (e.g. 64k slots) and `OP_VARARG`/multi-result moves charged per value;
  `setmetatable` refuses `__gc`, `__close` and `__mode` (no finalizers, no to-be-closed variables, no weak tables: all run
  with hooks off or unwind unmetered); `table.concat` charged per element; once a handler's budget is spent the
  allocator returns NULL (a memory error at once, inside the protected call).
- **Wall-clock backstop:** the count hook also checks elapsed time; a handler past 20 ms is stopped and the mod fails
  closed (a guard, on top of the instruction budget; it may differ between machines, which v0.3 B already allows).
- **Owner's update wait:** the 50 ms cap is a total per update, not per wait.
- **Off mid-swing:** turning a mod off stops its attack rules at once, even mid-swing (the off flag wins).
- **Rows:** a `default="native"` package row returns to native when its mod is off; added rows also come from recipe
  outputs (the loader derives them from overlays, packages and recipes); a mod may claim only its own added rows and the
  game's rows, never another mod's.
- **Scope:** a mod without a character row scopes its claims to the base game's own row (e.g. real Alucard), not to
  mod characters built on that base.
- **MP refund** on a queue overflow is a raw MP restore, not through the game's MP gain (no modifiers apply).
- **To verify** (moved from settled): whether the game sets an entity's +0x17 kill byte under a lock (collision lock or
  obj+0xB0); if so `destroy_hazard` takes it around its re-check and store.

---

# v0.13 amendments (review round 9: high 2 majors, max 3; override earlier text)

**Lua VM build (replaces v0.12's metatable refusals where they differ):**
- Weak tables and to-be-closed variables are removed in the build, not at `setmetatable`: the collector ignores
  `__mode` (`lgc.c` treats every table as strong; no ephemerons) and the parser refuses the `<close>` attribute
  (`luaF_newtbcupval` also raises, as a second guard). The `__gc` refusal at `setmetatable` stays (Lua marks finalizers
  only there).
- **Memory cap = an uncatchable stop.** The allocator never triggers the emergency full collection (`tryagain` patched
  out / `gcstopem` kept set); a refusal at the 16 MB cap or a spent budget fails the mod closed like a spent instruction
  budget (the hook count is set to 1 and the next hook unwinds past every `pcall`), never a catchable memory error. The
  allocator also checks the time guard.
- **Hook interval:** the count hook fires every 1,000 instructions (the budget is charged in those steps); the time guard
  is checked there and in the allocator.
- **Charged C work:** `next`/`pairs` charge the slots they scan; `string.find`/`match` without special characters
  (`lmemfind`) charge per compared byte; `string.pack`/`unpack` charge per format item; `utf8` functions per code point;
  `table.concat` per element (v0.12). Anything else proportional to input length is charged by length or left out.
- **C stack:** `LUAI_MAXCCALLS` lowered to 64 (and lstrlib's `MAXCCALLS` to 64); each handler entry checks the worker's
  remaining stack (from the thread's stack limits) and, below 256 KB headroom, answers as declared without running.
- **`require` only at load:** modules are loaded and parsed once at mod start (outside any handler, charged to the load);
  `require` inside a handler returns the already-loaded module or raises.

**Time guard (replaces v0.12's 20 ms wall-clock backstop):** the guard measures the handler's own thread CPU time
(`QueryThreadCycleTime`, converted with a calibration at start), excluding time inside engine calls (`base_call`,
physics queries, lock waits). On an overrun past 20 ms CPU the handler is stopped and that event answers as declared;
the mod fails closed only after 3 overruns within 10 s. Instruction and memory budgets stay the main limits.
**WASM gets the same guard:** every function is compiled at load (wasm3 `m3_CompileModule` + compile of all functions,
outside any handler, so no lazy compile in a hot path), the same CPU-time guard runs at its gas checks, and the same
3-overrun rule applies.

**MP refund:** the raw restore is queued to the owner's next update (never written from the worker whose queue
overflowed).
**Off mid-swing:** an attack rule stopped by turning its mod off keeps any cost already paid (no refund); the swing
ends as the base game's swing.

**Icon sheets and appended frames (v0.11, clarified):**
- **When:** cell numbers are re-assigned and re-resolved by the loader at each start build whenever the set of enabled
  mods changes (never fixed at install); assignment order is deterministic (mod load order, then each mod's declared
  order).
- **Base:** the merge starts from the sheets the game would otherwise use (stock, official DLC, and any package that
  ships whole `icon21_*` sheets); for a whole-sheet package the loader takes its cells that differ from stock as that
  package's cells; two packages changing the same stock cell is a conflict shown in the loader (the later one wins,
  as package order does today).
- **Capacity:** free cells are those past the stock sheets' last used cell up to the item table's icon field limit (to
  measure); when they run out the later mod's icons are refused with a message and it uses its fallback icon (none:
  cell 0).
- **Where:** the merged sheets go in a loader-owned package numbered above every mod package (as the loader's other
  generated outputs).
- **Appended sprite frames** (e.g. the card-slot frame both Familiars and Nathan add to `p_ui_equip0.opd`) use the same
  mechanism: a mod declares the frame by id, the loader appends and numbers it per start, scripts use `hod.frame(id)`.
- **Use:** `hod.icon(id)` gives a cell number usable in item rows (JSON) and in menu answers, which accept `{icon=n}` as
  well as `{sprite, frame}`.
- **Art sources:** only files the mod carries or files from the loader's resources mechanism (CVHDmods `accept`), no
  free paths. The loader has generic decoders (PNG, raw indexed pixels with a palette: format, size, offsets given as
  mod data); the SotN DRA.BIN offsets for icon 265 / palette 272 are mod data, not loader code.

**Chest chances (v0.11):** a mod states the effective chance in percent; the loader converts it to the game's stored
value (÷10) and refuses values the stored field can't hold.

---

# v0.14 amendments (review round 10: high 1 major, max 0; override earlier text)

**WASM time stops (major):** a time-guard stop inside a WASM handler leaves the module's own state broken (its
`__stack_pointer` global not restored; a stop inside `malloc`/`free` leaves its heap half-updated). So for WASM the
**first** time-guard stop fails the mod closed (as a spent gas budget does). Lua keeps the 3-overrun rule (the VM stays
consistent after an error). wasm3 traps at gas exhaustion with no callback, so the time check at its gas checks is a
small local wasm3 patch (the gas-check op also reads the cheap timestamp below), listed with the build flags.

**Time guard cost:** at handler entry the engine stores a cheap wall-clock timestamp (`QueryPerformanceCounter`); the
hook / allocator / gas check compares against it, and only once 20 ms of wall time has passed reads the thread's CPU
time (`QueryThreadCycleTime`, CPU time can't exceed wall time). A time overrun found in the allocator takes the time-stop
path (that handler stopped, counted toward the rule above), not the memory-cap path.

**What a stop does (any stop: time, budget, memory, error):**
- That handler call's queued work (deferred actions, draws, sounds) is discarded; field writes and `vars` already made
  stay (documented: a handler is not a transaction).
- MP the handler already spent (`spend_mp`) is refunded by the engine; the event's declared answer then runs (so a
  declared "native" cast is not paid twice).
- The next call of that mod's handlers sees `hod.last_stop()` = `{event, why}` once (nil otherwise), so a script can
  repair its own state. (Dropped v0.45; rebuilt v0.49: one record per mod, kept until `hod.clear_stop()`.)
- **Engine-owned refunds:** MP refunds (stops, queue overflows) are an engine-owned pending amount per owner, applied at
  the owner's next update as a raw restore; they survive the mod failing closed (never in the mod's own queue).

**Lua build, corrected wording:**
- No emergency collection: `tryagain` patched out (drop "`gcstopem` kept set": `singlestep` resets it).
- `<close>`: the parser patch refuses only the `<close>` attribute (`marktobeclosed` is untouched: generic `for` uses
  it); `luaF_newtbcupval` raises only after its existing nil/false early return.
- `__gc`: `setmetatable` refuses a metatable with any non-nil raw `__gc` value (`false` included), and `rawset`/table
  stores of a `__gc` key into a table already used as a metatable raise (engine-created metatables are locked anyway).
- **Allocator:** budget, cap and time refusals apply only to growing requests; shrinks and frees always succeed.
- **Collection at the cap:** once a mod's heap passes 75% of its cap, the engine runs a full collection at the next drain
  point (outside any handler, charged to the mod); safe now (no finalizers, no weak tables).
- **Memory scope:** one Lua state (or WASM instance) per mod per start, 16 MB, not multiplied per owner; plus an
  engine-wide cap across all mods (to measure).
- **Accounting:** on handler exit the engine charges the unrun part of the hook step (`1000 - hookcount`), so short
  calls are charged in full.
- **`LUAI_MAXCCALLS` 64** also limits parser nesting (each `..` in a chain uses a level); the author docs say so.

**Stack headroom:** the check covers Lua and WASM entries (wasm3 uses the native stack). Below the headroom, blocking
events answer as declared; non-blocking work is re-queued to the next drain (correctness notifications are never
dropped, v0.10). The 256 KB figure is to measure against the game's worker threads.

**Icon cells and frames:** cells and frames already used by stock, official DLC and any whole-sheet/whole-file package
keep their numbers (compiled ports and those packages' item rows point at them); free cells start after the last of
those. The generic decoder's format data includes 4bpp/8bpp indexed pixels and 15-bit BGR palettes with index 0
transparent.

**Chest chances (corrects v0.13):** the game uses 10 x stored out of max(total, 10000), so the real chance is stored/10
percent; a mod states percent and the loader stores **percent x 10**. If a chest's merged entries pass 100% (the game then
rescales them all) the loader warns, naming the mods.

---

# v0.15 amendments (review round 11: high 1 major + 1 borderline, max 1 major; override earlier text)

**No Lua error inside engine C code holding anything (major, both reviewers).** A Lua error unwinds with `longjmp`
and skips any release in the engine function it passes through. Two rules, both required:
1. **Engine API functions are written in three phases:** check every argument (errors raised here hold nothing); take
   locks / reader counts, copy what they need into engine-owned C memory, release everything; only then build Lua
   values. No Lua API call that can raise (allocation, `luaL_*` checks, table sets) happens while a game lock, the
   collision lock, a critical-section count, the override leaf lock or a snapshot/draw-buffer reader count is held.
   Review checklist item for every engine function; a debug build asserts "nothing held" at every Lua allocation.
2. **Deferred stops inside engine code:** while an engine API function runs (an `in_engine` flag per state), the
   allocator never refuses: a growing request that would trip the cap, the budget or the time guard is served from a
   per-mod 256 KB reserve and sets the hook count to 1, so the stop happens at the next Lua instruction after the
   engine function returns. If the reserve is also spent, the engine function's result is dropped and it returns nil
   before building more (phase 3 builds in steps that check this). Outside engine functions the allocator refuses as in
   v0.13/v0.14 (only Lua's own library code is on the stack then; it holds no engine state).
Callbacks the engine calls (e.g. `with_override`'s function) keep their restore-on-every-exit rule (v0.6 B), implemented
with `lua_pcall` around the callback, never a raw call.

**The 75% collection, bounded:** it runs at a drain point only when the heap is ≥75% of the cap **and** has grown by
≥2 MB since the last full collection, at most once per 60 frames per mod; it takes the mod's lock by try-lock (skipped
if busy); its cost is logged, never charged to a budget, and never turns a mod off (the cap rule alone does that).

**Time guard, workable form (replaces v0.14's cost paragraph):** at handler entry the engine reads the wall clock and the
thread's CPU cycles (`QueryThreadCycleTime`; one read per entry is accepted, measured with the budgets). The deadline is
entry + 20 ms of wall time, plus any time spent inside excluded engine calls; at the deadline the guard reads CPU once,
and if CPU used < 20 ms it sets a new deadline = now + (20 ms − CPU used); a stop only when CPU used ≥ 20 ms. Lua checks
at its 1,000-instruction hook and in the allocator; WASM checks every 64 gas checks (counter in the patched gas op).
**At load:** the top-level chunk and `require` run under their own 200 ms CPU guard and the same budgets × 10; past them
the mod fails closed at start.

**Memory scope:** 16 MB is the total per mod across its Lua state and all its WASM instances (`memory.grow` refused
once the total would pass it).

**Stops, clarified:** only Lua time stops 1-2 are survivable (everything else fails the mod closed), so `hod.last_stop()`
applies only to those; it is kept per (owner, event), readable until the script calls `hod.clear_stop()`. A stopped
call's discarded `spend_mp` handles resolve `false` (later `if_paid=` actions on them don't run); timers and
registrations made in the stopped call are discarded too.
**Refund timing:** if the stop happened inside the owner's own update, the refund is restored at once (before the
declared answer runs); otherwise at the owner's next update. Refunds clamp to max MP.
**Accounting wording:** on handler exit the engine charges the part of the hook step that ran (`1000 − remaining count`)
and resets the count at each handler entry (`lua_sethook`).
**`__gc`:** only the `setmetatable` refusal (drop v0.14's `rawset` rule: Lua marks finalizers only in `setmetatable`).

**Chest percents:** rounded to the nearest 0.1% (the stored unit); a non-zero chance that rounds to 0 is refused.
**Icon cells past stock:** two whole-sheet packages putting different art at the same cell past stock is a conflict like
a stock-cell conflict (loader warning, later package wins).
**Today's route (0.5.2, abab642):** the loader resource kind `sotn-card-icon` writes one cell of the base
`icon00_sub.dds` (familiar cards: cell 81; Nathan's CotM card can use cell 80, as Dana). It works only while no package
ships its own sheets; the merge above replaces it, and its DRA.BIN offsets become mod data for the generic decoder.

---

# v0.16 amendments (review round 12: high 0 majors, max 0 majors - CLEAN; minors applied; override earlier text)

**Stops, made reliable:**
- A deferred stop sets a **pending-stop flag** as well as the hook count of 1; the flag is checked in the hook and when
  the protected call returns (a tail call into an engine function, or an engine function registered directly as a
  callback, runs no further instruction). A pending stop at return is treated as the stop it was (counted, queued work
  discarded). The "remaining count" is the VM's internal `L->hookcount` (patched accessor), not `lua_gethookcount`.
- **Time stops repeat** like budget stops: re-raised at every hook until the handler unwinds, so neither a script
  `pcall` nor `with_override`'s `lua_pcall` can keep running past them (`with_override` restores, then re-raises).
- **Nested same-mod entries** (the recursive lock) save and restore the hook count, the pending flag, the time-guard
  baseline and `in_engine`; only the outermost entry resets them.

**`in_engine`, defined:** a depth count, raised at the end of phase 1 (after arguments are checked) and lowered on return;
reset to 0 at every protected-call boundary; zeroed (saved/restored) around callbacks run under `lua_pcall` and around
nested handler entries. Phase 1 reads argument and option tables **raw, once**, into a C struct (`lua_rawget`/
`lua_rawgeti`; no metamethods run inside an engine function; no check-then-reuse). `print` logs non-strings by type only.
The allocator's hard ceiling is cap + the remaining reserve.

**Rule 1, reworded:** "No Lua API call that can raise is made while the engine function itself holds any engine or game
lock, count or reservation (game critical sections, the collision lock, override leaf lock, snapshot/draw-buffer reader
counts, queue locks, the log buffer, handle slots)." Handlers that legitimately run inside a game critical section the
*game* took (the try-lock path, v0.6 A / v0.9) are allowed: the debug build records what is held at each protected-call
entry and asserts it is unchanged at every Lua allocation.

**CPU guard and excluded calls:** the engine reads cycles around each excluded call (`base_call`, physics queries, lock
waits) and subtracts them, so the 20 ms is the script's own CPU, as v0.13 intended.

**Memory, one measure:** the 75% collection and its 2 MB growth step measure Lua heap + WASM pages against the mod's
16 MB total; the growth step is min(2 MB, a quarter of the remaining room). The collection's cost per run is bounded:
it is an incremental collection in steps of bounded work across drain points (to measure), not one full stop-the-world
run; near the cap the GC pause is lowered (e.g. 120%). Load-time budgets ×10 are instruction/gas budgets only, never
memory. WASM initial pages count toward the 16 MB total; instantiation is refused at start if they'd pass it (author
docs warn about toolchains with large default initial memory, e.g. Emscripten's 16 MB).

**WASM load guard:** `hod_init` runs under the same 200 ms CPU guard and ×10 gas as Lua's load.

**Registrations in a stopped call:** "registrations" = `hod.on`, `net.on`, states, martial arts, timers. Modifiers,
damage rules, attack rules and claims are immediate and kept (as `vars`, v0.14). A stop in `stage_start` (where `hod.on`
is allowed) fails the mod closed (a stage without its handlers but with its claims would be worse).

**`hod.last_stop(owner, event)` / `hod.clear_stop(owner, event)`**; with no arguments, `last_stop()` returns the list of
records. Lua only (WASM stops are fatal). (Both dropped v0.45; rebuilt v0.49 without arguments, see there.)

**Handle identity without weak tables:** handles are light userdata (an index + generation into the engine's handle table)
sharing one locked metatable per kind, so they compare and hash by value with no per-object cache; `hod.vars` storage is
keyed by (index, generation) and purged on removal or a generation change.

**Wording fixes:** outside engine functions the stack may also hold the C code that builds a hook entry's arguments; it
runs inside the protected call (v0.10) and holds nothing. A time-guard trigger in the allocator doesn't take memory from
the reserve; it only sets the stop.
**Tracked, not new:** wasm3's compiled-code memory is covered by the engine-wide cap (to measure); `sotn-card-icon` is a
temporary loader kind replaced by the icon merge (v0.15).

---

# v0.17 amendments (review round 13: high 0 majors, max 0 majors - CLEAN; rounds 12 + 13 = two clean in a row)

**Status: the design is settled.** v0.2 + v0.3-v0.17 is the spec to build from. These are round 13's minors.

**Nested same-mod entries:**
- A **fatal** stop (error, budget, memory, or a WASM time stop) sets the pending flag and hook count 1 on **every**
  active entry of that mod (the restore ORs the flag in); every API entry and every drain checks the mod's off flag and
  refuses or discards; the mod's state is closed only after the outermost entry unwinds.
- A **survivable** time stop in a nested entry carries up to the outer entry as the same stop, counted once; a nested
  entry that inherits a pending stop answers as declared without counting it.
- **Accounting** is charged only at the outermost exit (the nested call's own instructions are part of it).
- **Excluded-call CPU:** a nested entry inside an excluded call adds its own CPU back (the exclusion pauses while it runs).
- **Cycle reads** only around lock waits and `base_call`; physics queries are excluded by wall time (the v0.15 deadline
  already tracks it; CPU can't exceed wall).

**Handles (light userdata, corrected):** Lua 5.4 has one metatable for all light userdata, so all handles share **one
locked metatable**; the kind is stored in the handle's bits (kind | index | generation), and `__index`/`__newindex`
and every engine function check kind and generation in phase 1/2. The engine pushes no other light userdata. Generation
width ≥ 16 bits plus a reuse delay of ≥ 1 s per slot, so a stale handle can't match a reused slot. §3's "compare and hash
by identity" reads "by value".

**Engine data views in arguments:** phase 1 recognises the engine's own `hod.data` views and reads the parsed JSON
directly (no script code runs), so `hod.strike(spells.rod[3].strike)` works. Script tables with metatables are read raw;
defaults supplied through `__index` are ignored (author docs say so).

**Handles created in a stopped call:** modifiers, rules and claims made in a stopped call are kept (v0.16), and their
handles are listed in the `last_stop` record so the repair can reach them; a rule with no lifetime made in a fatally
stopped call is withdrawn with the mod's undo anyway.

**`stage_start`:** gets the load-time guard (200 ms CPU, instruction/gas budgets ×10), since a stop there is fatal.

**Memory:** the 75% collection is triggered by **Lua heap growth** (≥ min(2 MB, a quarter of the remaining room) since
the last completed incremental cycle) and skipped while the Lua heap is under 1 MB; the 16 MB cap itself still counts
Lua + WASM.

**`print`:** numbers, booleans and nil print their values; tables, userdata and functions log by type only.

## Next (build order, unchanged from v0.2 §12 with the reviews applied)
1. Engine (HoD-proxy session): the Lua 5.4 build with the listed patches, wasm3 with its patches, the handle table, the
   locks/tables/snapshots, the three-phase engine functions, the time guard; release-built and boot-checked.
2. Plan session: the `.hodmod` `behaviour` block (scripts, data, claims), its parser and checks in hodmod.py, the
   loader's start-build parts (rows, icon and frame merge), and the author docs.
3. Proof: Refectio and Arma Custos in Lua, side by side with the compiled features; then one glyph compiled to WASM.
4. Then Shield Rod, the CotM enemies, Familiars, Nathan; each high + max reviewed; game tests only with the user's OK.
Measurements still open: budgets and limits on Nathan-sized scripts with 6 players, the engine-wide caps, stack headroom
on the worker threads, the hazard kill-byte lock, enemy AI online, call overlap.

---

# v0.18 amendments: Charlotte's mods join the acceptance tests (user, 2026-11-25: "convert the new Charlotte mods to
# the new .hodmod using LUA/WASM")

Both built-in Charlotte mods (charlotte-triple-jump v3: x86 code rewrites in harmonyrecomp_dllCharlotte.dll;
charlotte-jump-kick v3: guest table writes + a sprite recipe) are re-created on this API and retired from code/memory
patches after side-by-side checks, like the six proxy features. Drafts: CHARLOTTE_MODS_LUA_DRAFT.md (this folder).
They need three **generic** capabilities, none naming Charlotte:

**A. Hook points are catalogue data, not engine code.** The hookable native calls (`override_during`, `base_call`,
the checks below, native state enter/exit) are entries in a hook catalogue shipped with HoD Tools as a data file
(per base module and build: module, guest function or vtable slot, call shape, result meaning, AOB-style fingerprint
of the function's head, thread class), read by the engine at start. Adding an entry (e.g. Charlotte's
`try_double_jump` = `sub_831CB278`, `can_jump_kick` = ctrl vt+0x258) is a data change: no proxy rebuild. A failed
fingerprint turns off only the mods that use that entry (`<mod>: off (hook <name> not found on this build)`). Mods
cannot add entries (arbitrary hook addresses would be native code by another name).

**B. Answering a base character's yes/no checks:** `hod.check{base=module, name=entry, answer=true|false|fn(p,
native_answer) -> bool}` (an owner-update event, blocking, declared answer = the native answer). JSON form (no script)
for a constant answer: `"checks": [{"base": "dllCharlotte.dll", "name": "can_jump_kick", "answer": true}]`. Scope
rule (v0.12): without a character row it applies to the base game's own character of that module.

**C. Native state hooks and action animations:**
- `hod.on("state_enter", {base=module, state=n, after_native=true}, fn(p))` and `"state_exit"`: run in the owner's
  update right after (or before, `after_native=false`) the native enter/exit of a base-module state.
- `"motions"` (JSON): a base module's action -> animation entries, written once per start through the engine's checked
  table write (restored when the mod is off): `{"base": "dllCharlotte.dll", "action": 45, "anim": {"overlay": "frames",
  "new_anim": 0}}`, with option-dependent values as the existing value maps (`{"frames=new": ..., "frames=slide": 16}`).
  `hod.motion_map` (v0.2 §5.3) stays for per-frame remaps.
- Controller fields through the field catalogue (per base module): e.g. `air_jumps` (u8, writable 0-3, owner-only) and
  `in_water` (read-only) for dllCharlotte.

Online: both stay "same-set" (each owner's machine runs its own Charlotte's checks; jump counts are the owner's local
physics). Credit stays at the start of the triple jump's summary (Dana's idea).

---

# v0.19 amendments (v0.18 review round 1: high 3 majors, max 1; override v0.18 where they differ)

**Catalogue entry kinds (replaces v0.18 A's "check (bool result)"):**
- **`condition`**: a named test at a fingerprinted spot *inside* a function (e.g. TryDoubleJump's "air-jump byte is 0 or
  in water" test, the spots v3 rewrites: host x86 rva 0x4CA8F / 0x4CAAC on Wrexxial v0.6.0, found by AOB pattern per
  build as v3's TRIPLE_BUILDS checks do). `hod.check` on a condition replaces only that test's outcome; the function
  then runs its own code (stores the next state, returns) with the game's own timing. This is how the triple jump works.
- **`pure`**: a function or vtable method with no side effects (e.g. ctrl vt+0x258, a plain return 0/1). Only `pure`
  entries may have their result answered or be used by `base_call`.
- **`slot`**: a vtable slot whose answer is a checked write of an existing function of the same module (stock value
  checked, e.g. expect 0x831C5560 `return 0`, write 0x831C5118 `return 1`; restored when off). A constant `answer` on a
  vtable check uses this (exactly what v3 did; nothing shared is edited). Script-function answers on vtable slots are
  not in v1.
- **`state`**: a base-module state's enter/exit, for state hooks.
- **`table`**: a base-module table (start, entry size, count, per-player copy offset) for `motions`.
Every entry records its **side effects** (state change, input use) and an **`answerable`** flag; local-control
(ctrl+556), authority, ownership and save checks are never answerable. `condition`/`pure` entries are fingerprinted by
a hash of the whole function, `slot` entries by the slot's stock value. Call shapes are a fixed set the engine knows;
addresses must lie in the named module's code range.

**Where the catalogue lives:** in the HoD Tools install next to the proxy (read-only for the game), never read from
`HOD_FEATURE_DATA`, packages or overlays, so "mods cannot add entries" is enforced.

**When hooks go in:** at **each load** of the module (her library loads at each stage start), before any of its code
runs on any worker, and out at unload; `motions` writes happen at each module load too.

**`motions` scope:** written to each player's own copy of the table (vt+0x264 copies it to player+116 at creation),
right after creation, only for the players the mod's scope covers (v0.12: the base game's own character when the mod
has no character row). Entries carry `expect` (e.g. 30 / 29). Two mods on the same entry use the v0.6 B override
stack (turning one off restores the one below, not stock).

**Misses (v0.7 A kept):** a check or state hook that can't run in time uses the mod's **declared** answer `miss=`
(required; a mod may declare `"native"`). State hooks run synchronously in the owner's own update (no queued late run).
`hod.check` and state hooks register only during load or `stage_start` (at most 32 checks per mod). State hooks fire
only for the local owner's players.

**Signature fix:** `hod.on(event, fn, opts)` as §5.1.

**Shared layout:** ctrl+0x256 (`air_jumps`), +0x2D4 (`in_water`), vt+0x258 and the Try functions are the controller
layout Soma, Jonathan and Charlotte share: catalogued as that shared layout, with one entry per module.

**Engine keeps the game's input order:** the engine never re-reads, stores or reorders presses and keeps the game's
order of air actions (kick before air jump on the same press, with the same gates). Any change of priority belongs to
a mod's own script or data (see CHARLOTTE_MODS_LUA_DRAFT.md §5).

**Calls to find and fix the jump/kick input issue (user: solve it when Lua/WASM mods can be tested; for now make sure
the calls exist):**
- *To find it:* `hod.input.history(p, ticks)` (≤ 16) -> the held and pressed words for the owner's recent ticks, as the
  game read them; `hod.trace{player=p, fields={...}, state=true, next_state=true, ticks=n}` logs the named catalogue
  fields, the state and the pending next state (ctrl+580) every tick into the mod's log (capped as the log is).
- *To fix it (a mod's choice):* the kick's test is also a `condition` entry (`jump_kick_allowed`, inside TryJumpKick),
  so a script can widen it (e.g. accept Down held within the last few ticks from `hod.input.history`) or narrow the air
  jump's test while Down is held; both keep the game's own timing and order. No engine change is needed for either.

---

# v0.20 amendments: debugging for mod makers (user, 2026-11-25: "consider in general what calls modders will need in
# the LUA/WASM to be able to debug their mods")

Until now a mod maker had only `print` into a 64 KB log and the one-line fail-closed message. That is not enough to
build a character or a spell. Everything below is generic (no mod- or character-specific code), the same for Lua and
WASM (WASM gets each call as an import with the same arguments), and **local only**: nothing here sends to other
players or changes another player's game.

## A. Debug mode (per mod, in the Mod Loader)
- A per-mod "Debug" switch in the Mod Loader (off by default, off for downloaded mods until the player turns it on).
  It turns on the calls marked *(debug)* below; with it off they are cheap no-ops (`hod.debug.on()` -> false), so a mod
  can ship with its debug calls left in.
- Debug mode raises the log cap to 1 MB per start, keeps the last 5 starts' logs, and turns on the visualisers (C).
- Budgets, memory caps and the time guard are **not** relaxed in debug mode (a mod must behave the same in both), but
  their warnings are louder (B).

## B. Logs, errors and warnings
- `hod.log(level, ...)` with `level` = "debug" | "info" | "warn" | "error" ("debug" lines only in debug mode); `print`
  stays as `hod.log("info", ...)`. Each line: start time, tick, owner (player 1-6 or "-"), event, `<script>:<line>`.
  Values are formatted safely (no metamethods run; tables by `hod.debug.dump` rules below).
- **Errors carry a traceback**: the engine builds it itself (the `debug` library stays out): up to 16 frames of
  `<script>:<line> in <function name>`, plus the event and its arguments (dumped, depth 2). WASM: function names from
  the module's name section and the byte offset; if the module ships a source map (`files/behaviour/<id>.wasm.map`,
  optional), file:line.
- **Budget warnings** (logged once per handler per start): a handler past 75% of its instruction/gas budget, the mod past
  75% of its memory cap, a time-guard overrun (with its CPU time), a soft limit hit (which one, e.g. "shots 64"), a
  dropped queue item, a miss that used the declared answer (event and answer). In debug mode each is also shown on
  screen for 3 s (C).
- `hod.debug.assert(cond, msg)` *(debug)*: when false, logs `msg` with a traceback and fails the mod closed (so a
  wrong state is caught where it happens, not three frames later). Off debug mode it is a no-op.
- The log is a plain UTF-8 file per mod per start, in the Mod Loader's logs folder, and the Mod Loader shows it live
  (a tail view with level filter) while the game runs. Logs never contain other players' names or save data.

## C. Seeing what the game sees (debug)
- `hod.debug.text(x, y, str, opts)` and `hod.debug.box(box, color, opts)`, `hod.debug.line(x1, y1, x2, y2, color)`,
  `hod.debug.point(x, y, color)`: drawn on top of everything, this frame only, in stage or screen coordinates
  (`opts.space`), capped (256 items per frame). For "where is my hitbox / target / spawn point".
- **Built-in visualisers** (toggles in the Mod Loader's debug panel, or `hod.debug.show{...}`): the mod's live strikes
  and hurtboxes (with power/element labels), its actors and shots (handles and anims), the players' hurt shapes and
  guard box, the hazards the mod can see, terrain probes the mod made this frame (floor/wall rays and results), and the
  stage's collision cells near the player (floor, wall, half cells, hazard, water bits).
- `hod.debug.watch(name, value)`: a named value shown in a small on-screen table, updated each frame (e.g. "air_jumps",
  "state", "target"). Up to 32 names.

## D. Inspecting values
- `hod.debug.dump(value, depth)` -> string: tables (depth ≤ 4, 64 entries per table, cycles marked), handles as
  `<kind #index gen=N alive|stale>`, data views as their JSON path. No metamethods run.
- `hod.debug.fields(h)` -> every catalogue field of the handle's kind with its current value and whether it's writable
  for this mod (so a mod maker doesn't have to guess names). `hod.debug.hooks(base)` -> the catalogue entries for a
  base module on this build and whether each was found (fingerprint ok / missing).
- `hod.input.history` and `hod.trace` (v0.19) are general: `hod.trace` takes any catalogue fields of any handle the
  mod may read, plus `state`, `next_state`, `anim`, `frame`, `velocity`, `hp`, `mp`.

## E. Cost and timing
- `hod.debug.stats()` -> per handler: calls, instructions/gas (last, max, total), CPU time (last, max), and per mod:
  memory, live counts against each soft limit, queue depths, overruns. The Mod Loader's debug panel shows the same, so a
  mod maker sees which handler is near its budget before players hit it.
- `hod.debug.mark(name)` ... `hod.debug.measure(name)` *(debug)*: instructions and CPU between two points in a handler,
  logged at the end of the start (min/avg/max).

## F. Changing and re-running quickly
- **Reload without restarting the game** *(debug)*: the Mod Loader's "Reload" button (or a hotkey) turns the mod off
  (the normal fail-closed undo), re-reads its scripts and data from the mod's folder, and starts it again at the next
  stage start (or at once for mods with no stage-scoped state, declared `reload: "now"`). Only for unpacked mods in the
  Mod Loader's working folder, only while not playing online.
- **Build-time checks** in the Mod Loader before the game starts (so most mistakes never reach the game): Lua syntax
  (parsed, not run), the WASM validator and import list, every `hod.*` call name and option name the parser can see
  statically, catalogue names (`base`, `name`, fields) against the hook catalogue for this build, asset ids, JSON
  schemas of `behaviour` blocks, and the capability list; each error names the file and line.
- **An offline test runner** (HoD Tools, no game): `hodmod test <mod>` runs the mod's scripts in the same sandbox
  against a recorded or hand-written event list (`tests/*.json`: events with arguments, the fields they read, the
  expected calls), and reports the calls the mod made, its log, its stats and any stop. A mod maker can run the triple
  jump's counting logic, or a spell's timeline, a hundred times without launching the game. Recordings come from
  `hod.debug.record{events={...}, ticks=n}` *(debug)* in the game (events, arguments and catalogue field reads for the
  owner's player, written to the mod's logs folder).

## G. Online
- Each machine logs only what runs on it, and lines say which machine's player owns the event. `hod.debug.net(true)`
  *(debug)* logs the mod's `net` sends and receives (tag, size, sender), so a mod maker can see what another player's
  game received. Debug mode is per machine and changes nothing for other players.

## H. Not in v1
- Breakpoints and stepping (a debugger attached to the game would stop a worker thread the game needs); pausing or
  slowing the game (would desync online). Instead: asserts, traces, records and the offline runner.

## I. Input words and a combo window (from the dive-kick finding, CHARLOTTE_MODS_LUA_DRAFT.md §5.4)
- The `input` event and `hod.input.history` give both words the game reads: **held** (buttons down) and **pressed**
  (went down this read); an injected press (`hod.input.inject`) counts as pressed on the tick it's injected.
- An `input` handler may call the game, as `before_update` may (it runs in the player's own think, 82446AD8, after
  the input builder and before the think acts on the buttons): `hod.net.send`, `hod.sound`, the stage and item
  lookups. Heal, cure, equip, mastery and hearts only queue for the update's drain, as from any handler. (Before
  2026-12-05 the hook opened no game scope and every such call failed: two-player check C2.)
- `hod.input.combo{player=p, first="jump", with="down", window=n}` (n ≤ 3 reads; owner-only): when `first` is pressed
  without `with` held, the engine holds that press back for up to n reads; if `with` arrives, the game sees both on the
  same read, else it sees `first` alone, n reads late. The game's own code still chooses the move. Generic (any two
  buttons), the mod's choice, local only. Costs up to n frames on a lone `first`.

---

# STATUS at the stop (2026-11-25, user: "find a stopping point and write their notes to file")

- **v0.2 + v0.3-v0.17: settled** (review rounds 12 and 13 both clean, high + max). Build from this.
- **v0.18-v0.20: NOT settled.** Charlotte addendum round 1: high 3 majors, max 1 (answered in v0.19). Round 2 (on v0.19
  + v0.20): high found 2 majors + 9 minors (below, not yet applied); the max reviewer was stopped at the user's stop
  and its findings (if any) are appended below when it reports. Next: write v0.21 from these, then rounds until two
  clean in a row.

## Round 2 findings to apply in v0.21 (high reviewer)
MAJOR
1. `miss=` vs v0.7 A / v0.8: v0.8 makes a blocking event's handlers notifications once a declared form exists, so the
   triple jump's answer fn would never decide. Fix: `miss=` is only the fallback, not a declared form; or (better)
   lock-free declared forms: a check as a field comparison (`{field="air_jumps", lt=2}`) and an enter rule
   (`{add=1, max=2, keep_native_if=0}`), which also make the triple jump script-free. Draft fix either way: the
   after-hook acts only if the before-hook recorded this enter; clear `before` after use.
2. Unmetered C work in formatting: `hod.debug.dump`, `hod.log` table formatting, tracebacks with dumped args,
   `hod.debug.fields` run in engine C where the count hook (and the time guard) can't fire, and dump/log work outside
   debug mode. Fix: cap nodes walked (e.g. 256) and output (e.g. 4 KB per call), charged per node/byte (as v0.10).
MINOR
1. `jump_kick_allowed`: say which of TryJumpKick's five gates it replaces (vt+0x258, +598 != 0, Down, not water,
   vt+0xA8): make it the Down test only (`jump_kick_down`) or pass the other gates' results; `combo` makes widening
   unnecessary.
2. `condition` rows need: patch site and length, yes/no exit targets, how the native outcome is formed (TryDoubleJump's
   test has two branches: v3's spots 0x4CA8F / 0x4CAAC).
3. ctrl+580 (next state) and ctrl+556 (local) are written into engine text: make them catalogue fields/flags per module.
4. Draft §3 table: add `jump_kick_allowed` and the read-only trace fields (+576 state, +580 next state, +608 attack,
   +556 local); its header still says "Spec v0.18".
5. `slot` answers are module-wide (v0.12 scope can't apply): mod characters built on dllCharlotte would kick with
   Jonathan's leftover anims 30/29. Say so or warn in the loader.
6. v0.19 "the engine never re-reads, stores or reorders presses" vs v0.20 I (`history` stores, `combo` holds back):
   reword "never on its own; only on a mod's own request".
7. `combo` needs `when` (states / airborne only), else every lone Jump (ground jumps too) is delayed; say which layer it
   edits (held and pressed kept consistent, before the game forms "pressed") and its order vs `inject` and claims.
8. `hod.debug.record` needs a size/tick cap (under the 1 MB per-start log cap).
9. Reload "now" loses `motions`/`slot` writes (made at module load / player creation): re-apply on reload or refuse
   "now" for mods that have them.
Also confirmed by that reviewer: the drafts match v3 when nothing misses; the calls suffice to find and fix the dive
kick input issue; nothing Charlotte-specific in the engine apart from minor 3.

## Round 2 findings to apply in v0.21 (max reviewer, reported after the stop)
MAJOR
1. Handlers on a `condition` spot (inside an optimised host function) may run game code (`base_call`, `spend_mp`,
   statuses: "immediate" in the owner's update, v0.8) while the guest context in memory is stale (values live in host
   registers, r1 included); a nested guest call could clobber the interrupted function's stack slots or registers.
   Fix: `condition` and state-hook handlers may only read, use `vars`, write fields as plain stores and answer;
   anything that runs game code is refused or deferred to the owner's drain (or the catalogue entry certifies the
   context is current at its spot). Charlotte's two spots look safe (v3's patterns store before the test): a rule gap,
   not a draft bug.
Checks: the drafts match v3 (motions route checked in code: `sub_82445D78` copies the table to player+116 via vt+0x264,
its only caller; `sub_8244A250` reads player+116 + action*8; `sub_831C1290` copies 268 entries from 0x831B2390, so the
table row is [code]); nothing Charlotte-specific in the engine; the §5.4 runtime claim checks out in
`sdl_input_driver.cpp`. Note: "widen the kick to accept Down from recent history" can't fix §5.4 (Down comes after
Jump); fixes are `hod.input.combo`, or refuse the air jump on a Jump-without-Down read and `inject` Jump next read.
MINOR
1. `slot` writes are module-wide (v0.12 scope); say how two mods on one slot resolve; `miss` means nothing on a slot.
2. "motions at each module load" vs "per-player copy after creation": keep the second; name the point after the
   vt+0x264 call in `sub_82445D78`.
3. Write remote players' table copies too (else a remote Charlotte's kick shows poses 30/29 here; display only).
4. Define `condition`'s `native`, what false does, where the result goes (0x4CA8F/0x4CAAC cover the `598 == 0` test;
   the water test is a separate later branch).
5. `jump_kick_allowed` = the Down test (input+0 bit 3), the third of TryJumpKick's five tests.
6. `pure` answering must refuse shared/merged functions (vt+0x258's target is shared by 43 slots).
7. Checks/state hooks registered in `stage_start` after module load can't be installed safely: install all a module's
   entries at load, or allow these registrations only at mod load.
8. Slot restores only while the module is loaded, after checking the word still holds the mod's value.
9. State hooks filter by state id (shared enter functions).
10. Docs disagree on the state offset (ctrl+572 vs +576).
11. Rename `air_jumps` -> `air_jumps_used`.
12. Draft: clear `before` after use; pick the one-hook-missed fallback on purpose.
13. Units: history/trace per "tick", combo per "read": define all per game read.
14. `combo` needs a state filter and an on/off handle (else every Jump, ground jumps too, is delayed); a rule for a
    held press when the mod fails closed; the name clashes with `hod.input.claim{combo}` (v0.7 A).
15. Reword v0.19's "never stores or reorders presses" as "only when a mod asks".
16. The `input` event's `{buttons=...}` return: say which word (held or pressed) it sets.
17. Caps for `hod.debug.record` (size/ticks) and `hod.trace` (fields).
18. Tracebacks built in engine memory (work after a budget/memory stop).
19. `reload: "now"` must not install code hooks. 20. Reload covers scripts and data only; manifest/behaviour changes need a new start.
21. Say v0.20 overrides v0.17's `print` rule. 22. Size cap for the WASM `.map` file.
23. Nice to have: `input=true` in `hod.trace`; watch-only hooks for unanswerable conditions (ctrl+580, +608); a "what
    does my mod own now" listing.

## Corrections from building engine step 1 (HoD proxy session, 682dcb1; details in
## docs/research/proxy_notes/BEHAVIOUR_ENGINE_STEP1.md); to fold into v0.21 as facts
- **wasm3:** v0.9.0 has no gas metering, `M3_THREAD_LOCAL` or `d_m3GuardedMemory`; the engine pins wasm3 main
  `28ecb9af`, which has them. The build flags in v0.6/RESEARCH_WASM_RUNTIME apply to that commit, not to v0.9.0.
- **Gas units:** wasm3's gas counts in 1/10,000 units. The engine's per-handler budget is 1e8 units (about 2M ops),
  which is v0.3 B's 2,000,000 restated in the real unit.
- **`<close>` guard (corrects v0.14/v0.15):** a guard in `luaF_newtbcupval` breaks lauxlib's buffers, which use
  to-be-closed slots internally. The guard is in `OP_TBC` instead: a generic `for`'s closing value must be nil or false,
  and the parser still refuses the `<close>` attribute.
- **TLS directory:** the release DLL already has one, from the C runtime; v0.4's "no TLS directory" is wrong as a fact.
  The real rule stays: no `thread_local` in our code (it crashed the game at boot).
- **Finalizers:** `lua_setmetatable` called from C also marks objects for finalization, so the `__gc` refusal covers
  the C API too, not only Lua's `setmetatable`.
- **Physics exclusion** from the CPU guard is implemented as wall time only, as v0.17 allows.
- **Still to measure:** several numbers (the list is in BEHAVIOUR_ENGINE_STEP1.md).
- **Step 1 review:** the high reviewer found 3 majors in the code, unfixed at the stop (the proxy session's to fix).
- **Hook catalogue (v0.18/v0.19):** entries can use the masked AOB form from `gen_hubmasks.py` / `hubmasks.h`.

**Handover (2026-11-28):** the v0.21 to-do list, settled-line map, mod mappings and icon merge are collected in
`V021_HANDOVER.md` (this folder). Start there.

---

# v0.21 amendments (2026-11-29, HoD proxy session; settles v0.18-v0.20 with the round 2 findings; overrides earlier text)

v0.18-v0.20 stay in force as amended here. The STATUS lists above are the to-do this section answers. Review rule
(user, 2026-11-28): specs get one Sonnet reviewer, one round.

## A. Blocking answers: declared forms and functions (round 2 major 1, high)
v0.8's "declared answers are final" stays. For `hod.check` and state hooks it now reads:
- **`miss=` is not a declared form.** It is only the fallback answer when the handler can't run in time (lock missed,
  mod off, budget stop). A check whose `answer` is a function decides whenever the function runs; `miss` is used only
  when it doesn't.
- **Lock-free declared forms** (no script runs, no mod lock; the engine evaluates them in the hook with plain loads
  and stores of catalogue fields of the hooked player). When a check or a state hook has a declared form, it is final
  and a function on the same registration is refused at load.
  - Check: `answer = {all = {{field = "air_jumps_used", lt = 2}}}` (the triple jump's).
    `all` is an AND of comparisons (`eq`, `ne`, `lt`, `le`, `gt`, `ge` against an integer); `native = "or"` ORs the
    game's own outcome in, `"and"` ANDs it in, `"ignore"` (default) leaves it out. At most 8 comparisons. JSON form:
    the same table under `"checks": [{"base", "name", "answer": {...}}]`. A constant `true`/`false` is still allowed.
  - State rule: `hod.state_rule{base = m, state = 12, field = "air_jumps_used", before_plus = 1, max = 2,
    keep_native_if = 0}` (JSON `"state_rules"`): the engine reads the field just before the game's own enter of the
    state (b) and just after it (n); if `n == keep_native_if` the game's value stays, else the field becomes
    `min(b + before_plus, max)`. Fields must be catalogue fields marked writable for the owner (u8/u16/i32 only).
- **The triple jump is script-free:** the check above on `double_jump_allowed` plus the state rule above on state 12.
  It matches v3, which rewrites the same `ctrl+598 == 0` comparison as "below 2": first air jump (0 -> the game stores
  1 -> the rule keeps 1), second (1 -> 2), a third is refused by the comparison and then by the game's own water test
  unless in water, where the game allows it as natively; in water the enter stores 0 and the rule keeps it (the water
  fix). Landing, a new jump and the kick's bounce still store 0 natively.
- `miss=` is required on a check or state hook whose answer is a function, and not allowed with a declared form.
- A mod's checks, rules and state hooks install all or nothing: if any catalogue entry it uses is missing on this
  build, the mod is off (v0.18 A), so a check never runs without its rule. Declared forms, like state hooks, run only
  for the local owner's players (each machine runs its own players'). The Lua draft stays valid
  as an example of the function form, with `before` cleared after use and the one-hook-missed case taking the native
  value on purpose (draft §1 to be updated with the docs).

## B. What a condition or state-hook handler may do (round 2 major 1, max)
A `condition` spot runs inside an optimised host function: guest values may still be in host registers, so the guest
context in memory may be stale, and a nested guest call could overwrite the interrupted function's stack slots.
- **Inside a `condition` handler and a state-hook handler** a script may: read catalogue fields and handles, use
  `hod.vars`, write catalogue fields as plain stores, log/trace/watch (debug), and return its answer. Nothing that runs
  game code runs there: `base_call`, `spend_mp`, statuses, `heal`/`hurt_self`, spawns, strikes, sounds and every other
  "immediate" action of v0.6 C/v0.8 are **deferred** to the owner's drain at the end of the owner's update, exactly as
  when called from elsewhere (`spend_mp` returns `nil, handle`; `hod.result(handle)` after the drain). This overrides
  v0.8's "immediate includes handlers fired inside the owner's update" for these two kinds.
- A catalogue entry may set `context_current = true` only where the hook point is a call boundary at which the guest
  context is known to be in memory (checked in code when the entry is written); there the v0.8 immediate rule applies.
  `condition` entries never set it in v1.
- Declared forms (A) only load and store fields, so they are always allowed.
- A deferred call returns what it returns from elsewhere (v0.8: `nil, handle` for `spend_mp`; `nil` for actions with
  no result) and never raises for being deferred; `hod.deferred()` -> true inside these handlers.

## C. Formatting and debug calls are metered (round 2 major 2, high)
`hod.debug.dump`, `hod.log`/`print` table formatting, error tracebacks with dumped arguments, `hod.debug.fields` and
`hod.debug.hooks` run in engine C, where the count hook and the time guard don't fire:
- Every such call walks at most **256 nodes** (table entries, frames, fields) and writes at most **4 KB** per call
  (longer output ends in `...`); each node charges 8 instructions and each output byte 1/16 instruction to the
  handler's budget (the v0.10 rule for library work; WASM: 50 gas units per instruction, H); the cost is charged before the output is kept, and a spent budget
  makes the call return what it has with the stop pending (raised after the engine function, v0.15).
- They work the same outside debug mode (only the *(debug)* calls are no-ops there).
- **Tracebacks** are built in engine memory (a fixed 4 KB buffer per mod, outside the Lua heap and the WASM memory),
  never in the mod's heap, so they are still made after a budget or memory stop; they never run metamethods.
- WASM: the same caps on the imported equivalents; the `.wasm.map` source map is at most 1 MB (else ignored, logged).

## D. Catalogue entries (round 2 minors)
- **`condition` rows** carry: the patch site (host rva) and its length, the yes and no exit targets, how the native
  outcome is formed, and what "false" does. An answer replaces only that one comparison's outcome: true takes the
  comparison's yes-branch, false its no-branch, and the function goes on from there with its own code. TryDoubleJump's
  `double_jump_allowed`: v3's two spots 0x4CA8F / 0x4CAAC (Wrexxial v0.6.0, found by AOB per build) are the
  `ctrl+598 == 0` comparison; native = that comparison's result; its no-branch goes on to the game's own water test (a
  separate, later branch, a second condition `double_jump_in_water` if a mod ever needs it), so false means "not by
  the count", never "no air jump". The answer goes nowhere else.
- **`jump_kick_allowed`** is the Down test only (input+0 bit 3), the third of TryJumpKick's five gates (vt+0x258,
  +598 != 0, Down, not in water, vt+0xA8); the other gates keep running natively.
- **`pure`** entries refuse shared or merged functions: an answer on a function more than one slot or caller uses
  (vt+0x258's target is shared by 43 slots) is refused at catalogue load; such checks must be `slot` entries.
- Controller offsets are **catalogue fields and flags per module**, never engine text: `state` (ctrl+572: in game
  Charlotte's kick reads 22 there, and Nathan's code on Simon's layout reads +572), `next_state` (ctrl+580), `attack`
  (ctrl+608), `local` (ctrl+556, a flag the engine uses for "local player" on that module), `air_jumps_used` (renamed
  from `air_jumps`, ctrl+0x256), `in_water` (+0x2D4). The +576 in the Charlotte draft is wrong for `state`; +576 is not
  catalogued until read in code.
- **State hooks filter by state id** (enter functions are shared between states).
- **Install time:** all of a module's catalogue entries that any enabled mod uses are installed at module load, before
  any of the module's code runs; `hod.check`, `hod.state_rule` and state hooks register only at **mod load** (not in
  `stage_start`), so nothing is installed while the module's code may be running.
- **`slot` answers are module-wide:** v0.12 scope can't apply to a vtable word, so a `slot` answer reaches every
  character built on that module (mod characters on dllCharlotte would also kick, with whatever actions 45/46 hold);
  the loader warns when such a mod is enabled with a mod character on the same module. Two mods on one slot: the
  later mod in load order is refused for that slot at load (logged) unless both write the same value; `miss` means
  nothing on a slot (the write is made or not). A slot is restored only while the module is loaded and only if the
  word still holds the mod's value.
- **`motions`:** written to each player's own copy right after creation (after the vt+0x264 call in
  `sub_82445D78`), not "at each module load"; remote players' copies are written too (display only), so a remote
  Charlotte's kick shows the same poses here. The table row is [code]: `sub_831C1290` copies 268 entries from
  0x831B2390.
- Draft §3's table gets `jump_kick_allowed` and the read-only trace fields `state`, `next_state`, `attack`, `local`;
  its header says v0.21.

## E. Input (round 2 minors)
- **Units:** every input count (`hod.input.history`, `hod.trace{ticks}`, `combo` windows) is in **game reads** of the
  owner's input (one per owner update).
- v0.19's "the engine never re-reads, stores or reorders presses" becomes: **only when a mod asks** (`history` keeps
  the last 16 reads; `combo` holds a press back).
- **`hod.input.hold_for`** (the v0.20 I `combo`, renamed so it doesn't clash with `hod.input.claim{combo}`, v0.7 A):
  `local h = hod.input.hold_for{player = p, first = "jump", with = "down", window = n, when = {airborne = true} |
  {states = {...}}}`; returns a handle (`hod.input.release(h)` turns it off). `when` is required (a lone ground Jump is
  never delayed). It edits the input object's held and pressed words together, before the game forms "pressed" for
  that read, after claims and before `inject`. When the mod fails closed or the handle is released, a held-back press
  is delivered at the next read (never lost, never doubled).
- The `input` event's `{buttons = ...}` return sets the **held** word; the engine derives pressed from it (went down
  since the last read).
- The fixes for the §5.4 order (Down arrives a read after Jump): `hold_for`, or refuse the air jump on a Jump-without-
  Down read and `inject` Jump at the next read. "Widen the kick from history" can't fix it and is dropped.

## F. Debug (round 2 minors)
- `hod.debug.record`: at most 600 reads and 256 KB per recording, inside the 1 MB debug log cap; `hod.trace`: at most 16
  fields, 600 reads.
- Reload covers scripts and data only (manifest and `behaviour`-block changes need a new start). `reload: "now"`
  installs no hooks: it is refused for mods with `motions`, `slot` checks, `condition` checks or state hooks (they
  reload at the next stage start).
- v0.20 B's `print` = `hod.log("info", ...)` overrides v0.17's `print` rule (same formatting: values print, others by
  type, no `__tostring`).
- Nice to have (not v1): `input = true` in `hod.trace`; watch-only hooks on unanswerable conditions; a "what does my
  mod own now" listing.

## G. Item icon sheets: the merge, and the Lua/WASM side that does it (v0.11; user: "make sure the new LUA/WebAssembly
## version can and does it")
**Facts (checked against game data and the shipped 0.5.2 code, `tools/hodlib/item_icons.py`):** the stock sheets are
`data/gimmick/icon/icon00_{item,sub,armor,weapon}.dds` (256 px wide, 16x16 cells, 16 a row, A1R5G5B5 big-endian after
a 128-byte DDS header). A DLC package may ship its own four sheets as `data/item/icon/icon<NN>_*.dds` (NN = the
package number: Dana's familiars package 21 shipped `icon21_*`); the game takes all four from the highest-numbered
package that ships any (82595678); no official package ships them. v0.11's `icon21_*` names were that one package's;
the sheets in use are the stock `icon00_*` unless a package ships its own. A soul row's icon word is its sub-sheet
cell (familiar cards are souls).

**Declaring (the `.hodmod` `behaviour` block):**
```json
"icons": [{"id": "familiar-card", "sheet": "sub",
           "art": {"file": "files/icons/card.png"}
                 | {"res": "sotn-dra", "icon": 265, "palette": 272, "format": "psx4bpp"},
           "prefer": 81}]
```
`art` is a 16x16 PNG carried by the mod (index or alpha 0 = transparent) or a cell read from a resources file through
the loader's generic decoders (4bpp/8bpp indexed, 15-bit BGR palettes with colour 0 transparent; the DRA.BIN offsets
are mod data, not loader code). `prefer` is optional. At most 64 icons per mod.

**The loader's merge (at every start build; Python, `tools/hodlib`):**
1. Start from the sheets the game would use: the highest-numbered enabled package that ships sheets, else the stock
   `icon00_*` sheets.
2. A cell is free when all 256 pixels are transparent and no row of the game's item, soul, armour or weapon tables
   (stock and every enabled package's, as built) uses it.
3. Assign cells deterministically: mods in load order, icons in declaration order; `prefer` is kept when free, else the
   lowest free cell of that sheet. The same enabled set always gives the same numbers.
4. Put the merged four sheets in a **loader-owned package** (`hod-icons`) that the start build numbers above every
   other package (mod and official), as `data/item/icon/icon<NN>_*.dds` with its own NN: the game takes all four sheets
   from it (82595678). No package's own files are changed; enabling or disabling a sheet-shipping package changes only
   the merge's input (step 1). One merged set for every mod: per-mod sheets never compete. When no icon is declared
   and no package ships sheets, no `hod-icons` package is made. If the start build has no package number left above
   the others, the merge is skipped with a loader message and every declared icon gets its fallback.
5. Write the result table `behaviour/icons.json` (`{mod id: {icon id: {sheet, cell}}}`) into `HOD_FEATURE_DATA`.
6. Out of cells on a sheet: the later icons get their own `fallback` cell (per icon: a stock cell of the same sheet
   the mod names, default that sheet's cell 0) and a loader message naming the mod; ids are per mod.
The sheets keep their height in v1 (taller sheets: not until measured in game). Appended sprite frames (the card-slot
frame in `p_ui_equip0.opd`) use the same steps (`"frames"`, `hod.frame(id)`).

**The engine side (Lua and WASM do it, not only the loader):**
- The engine reads `icons.json` at start (read-only snapshot, v0.8 tables) and resolves:
  - Lua `hod.icon(id)` -> the cell number (one integer: the merged cell, or the icon's fallback cell), or nil if the
    id isn't one of the mod's icons; `hod.icon_info(id)` -> `{sheet = "sub", cell = n, fallback = bool}`. The sheet is
    the one the declaration names. WASM imports with the same meaning: `hod.icon(id_ptr, id_len) -> i32` (cell, or -1)
    and `hod.icon_fallback(id_ptr, id_len) -> i32` (1 when the fallback was given, 0, or -1).
  - `{"icon": "familiar-card"}` in a mod's table recipes and in its row writes (`hod.data` rows, menu tables,
    `menu_slot_icon`, a soul row's icon word) are resolved to the cell at install, by the engine for runtime tables and
    by the loader for start-built rows.
- A script may set an icon at run time only through these resolved numbers (e.g. `hod.data.souls[row].icon =
  hod.icon("familiar-card")`), never a literal cell the merge didn't give it (a literal is refused at write: the engine
  checks the cell is the mod's or a stock-used cell).
- **The 0.5.2 `sotn-card-icon` resource kind** becomes a declaration fed into the same merge (`prefer: 81`), so old
  and new mods share one merged set; once Familiars runs on the API the resource kind is retired.
- **Acceptance (all three must pass):** (1) a `hodmod test` case: two mods each declaring a sub-sheet icon plus an
  enabled package that ships its own sheets gives one merged set with both icons in distinct free cells, the package's
  icons kept, and the same numbers on a second build; (2) a Lua mod and a WASM mod each read their cell with
  `hod.icon` and write it into a soul row, and both icons show in game; (3) the re-created Familiars shows Dana's SotN
  card relic icon on the five cards, in the description and in the lists.

## H. Engine step 1 facts (folded in; replace the earlier text where they differ)
- wasm3 is pinned to main `28ecb9af` (v0.9.0 has no gas metering, `M3_THREAD_LOCAL` or `d_m3GuardedMemory`); the
  build flags of v0.6/RESEARCH_WASM_RUNTIME apply to that commit.
- Gas counts in 1/10,000 units: the per-handler budget is 1e8 units (about 2M typical ops; an ALU op costs ~45 units),
  v0.3 B's 2,000,000 in the real unit; load ×10.
- The `<close>` guard is in `OP_TBC` (a generic `for`'s closing value must be nil or false), not `luaF_newtbcupval`
  (lauxlib's buffers use to-be-closed slots); the parser still refuses `<close>`.
- The release DLL has a TLS directory from the C runtime (8 bytes); v0.4's "no TLS directory" is withdrawn. The rule is
  no `thread_local` in our code.
- `lua_setmetatable` from C also marks finalizers: the `__gc` refusal covers the C API too.
- The physics exclusion in the CPU guard is wall time only (v0.17 allows it).
- **The three step-1 code bugs, as rules:** (1) wasm3's memory limit is always set and never 0 (0 means "no limit" to
  wasm3; with no room left the engine passes 1 byte so every `memory.grow` gets -1); (2) a nested same-mod entry spends
  the outermost entry's budget (v0.17): the outer's cut hook step is charged at the nested entry, the nested's at its
  exit; (3) every Lua call that can raise or allocate runs inside a protected entry, the handler lookup and the load's
  id strings included; outside one the engine only pushes C functions, integers, numbers, booleans, nil and light
  userdata (a Lua panic has no recovery: Lua calls `abort()`). Fixed in the engine 2026-11-29.

## I. Unchanged
Everything else in v0.18-v0.20 stands. Measurements still open: budgets with Nathan-sized scripts and 6 players, the
engine-wide caps, stack headroom on the workers, the hazard kill-byte lock, enemy AI online, call overlap, the node and
byte charges of C.

## J. Build check (2026-12-05, coordinator 14's brief; decided on Opus; code read at HEAD 822d85d)

v0.21 was written and reviewed on 2026-11-29 (A-I above). Since then the engine grew to v0.30 and many feature
sections. This part checks every v0.18-v0.21 point against the code: **built** (as written), **built differently**
(the spec follows the code; the real names and limits are given), **superseded** (a later design does the job; not
to be built unless a mod needs it), or **to build** (still wanted; in the follow-up list). Where this part and A-I
differ, this part wins.

**Hook catalogue and answers (v0.18 A-C, v0.19, v0.21 A, B, D)**
| Point | Status |
|---|---|
| Hook catalogue as a data file read at start | **Built differently.** The catalogue is per host character: `tools/charhost/templates/<host>.json` (`fields`, `hooks`, `events`, `states`), compiled by `gen_charhost.py` into `charhost_templates.h` with fingerprints baked in (masked AOB form, `hubmasks.h`). Mods still can't add entries (v0.19's rule holds: they ship with HoD Tools). Hook kinds in use: `state`, `state_replace`, `table`, `command`, `slot` (`voice_cue`). A missing entry fails the host character closed (v0.23 F), not "only the mods that use it". |
| `hod.check` (declared forms `all` / `native`, function answers, `miss=`, JSON `"checks"`); `condition` and `pure` entries; `double_jump_allowed`, `jump_kick_allowed`; `slot` answers on base modules | **Superseded** by the modifiers "Equipment moves" 1-3: `air_jumps` (base-game players' air jumps 0-3, counted by the proxy per landing) answers the triple jump's "may I air jump again", and `can_kick` (a per-player answer on ctrl vtable entry 150, plus Down + Jump ordering with air jumps left) answers the kick's. They are per player, not module-wide (v0.21 D's `slot` caveat goes away), and they patch nothing inside an optimised host function (v0.21 B's hazard never arises). Not planned; reopen only for a game yes/no check that no modifier covers, with A, B and D above as the design. |
| `hod.state_rule` / JSON `"state_rules"` | **Superseded** (same reason: the `air_jumps` count is the proxy's). |
| State hooks `hod.on("state_enter"/"state_exit", {base, state, after_native})` | **Built differently** for host characters: plain events `state_enter(p, state)` / `state_exit` (character mods only). For base-game characters: **to build** only if a mod asks (no current mod needs it; `p.state` polling in `after_update` covers the known uses). |
| JSON `"motions"` per base module (action -> animation, per-player copy, `expect`, remote copies) | **Built differently** for host characters (`"motions"` names a file of named motions, at most 128; `hod.motion_map`, `hod.play_motion`). `hod.motion_map` is refused for a mod without a host character, so a base-game character's action table (Charlotte's kick actions 45/46 still hold Jonathan's 30/29) has no call: **to build** (follow-up 1). |
| Controller fields (`air_jumps_used`, `in_water`, `state`, `next_state`, `attack`, `local`) | **Built differently**: catalogue fields of the host templates, read with `hod.get` / written with `hod.set` (WASM `get_num` / `set`); `attack` is `attack_request`, `attack_kind`, `attack_phase`. Base-game players get the modifiers instead of raw controller writes. |
| v0.21 B (what a condition / state-hook handler may do; `context_current`) | **Superseded** with the condition hooks. `hod.deferred()` is built and answers for the existing deferral (v0.6-v0.8). |
| Charlotte's two built-in mods re-created on the API, code patches retired | **To build** (follow-up 1). Both still ship as patches (`charlotte-triple-jump` v5: `code-patch`; `charlotte-jump-kick` v4: `memory-patch`, `file-overlay`, `sprite-edit`). The way is now: `air_jumps` for the triple jump, `can_kick` plus her kick frames and the action remap for the kick, then side-by-side checks before the patches go. Her kick sprite recipe stays a loader recipe (data, not code). |

**Input (v0.19, v0.20 I, v0.21 E)**
| Point | Status |
|---|---|
| The `input` event's words | **Built differently**: a handler may return `{consume = true}` or `{buttons = held [, pressed =, released =]}`; a `pressed` or `released` left out is the edge against the last update's held (v0.21 E). `hod.input.suppress` (WASM `input_suppress`) is built. |
| `hod.input.history`, `hod.trace`, `hod.input.hold_for` / `hod.input.release` | **To build** (follow-up 2). The §5.4 kick-order fix (Down arriving a read after Jump) still needs `hold_for` or `inject`; the "Down + Jump with air jumps left" fix of Equipment moves 3 does not cover it. `hod.input.inject` and `hod.input.claim` (v0.2 / v0.7 A, not v0.18-v0.20) are not built either. |

**Debug (v0.20 A-G, v0.21 C, F)**
| Point | Status |
|---|---|
| Per-mod debug switch, `hod.debug.on()`, log cap 1 MB in debug mode (64 KB otherwise) | **Built** (the `behaviour-debug` option: on / on with the test store). Keeping the last 5 starts' logs: **to build** (follow-up 3). |
| `hod.log(level, ...)`, `print`, debug lines only in debug mode | **Built differently** in the line format: `[level] secs event script: text` (WASM `[level] secs - wasm: text`); no tick or owner column yet. Each call is capped at 4 KB and charged (v0.21 C). |
| Lua tracebacks (16 frames, a 4 KB engine buffer, the event and its arguments first) | **Built.** WASM tracebacks (name section, `.wasm.map`): **to build** (follow-up 3; wasm3 is built without backtraces). |
| `hod.debug.dump` caps (256 nodes, 4 KB, charged) | **Built**; handles print as `<kind #i gen=N>` without alive/stale yet. |
| `hod.debug.assert` | **Built.** |
| Budget warnings at 75% | **Built differently**: one per-frame budget warning at 75% (`budget warning` lines, also shown by the Mod Loader's budget meter) and the pure-function gas warning; the memory-cap 75% warning and the soft-limit / dropped-item warnings are **to build** (follow-up 3). |
| Built-in visualisers / `hod.debug.show` | **Built differently**: the debug-view calls `hod.key`, `hod.collision_boxes`, `hod.cells`, `hod.cell_runs`, `hod.cell_mask` and the built-in Hitbox overlay mod that draws with them. |
| `hod.debug.text` / `box` / `line` / `point`, `hod.debug.watch`, `hod.debug.fields`, `hod.debug.hooks`, `hod.debug.stats`, `mark` / `measure`, `hod.debug.record`, `hod.debug.net` | **To build** (follow-up 3); `hod.debug.hooks` only once there is a base-module catalogue (it can list the host templates' entries meanwhile). |
| Mod Loader live log view; reload without restarting (`reload: "now"`) | **To build** (follow-up 4). |
| Build-time checks | **Built** for Lua syntax (`luacheck.py`, `hodluac`), the WASM validator and its import table (`wasmcheck.py`), the `behaviour` block checks and the host character's catalogue names; static checks of `hod.*` call names in Lua: **to build** (follow-up 4). |
| Offline runner `hodmod test <mod>` with `tests/*.json` | **To build** (follow-up 4; also needed by G's acceptance test 1). |

**Item icon sheets (v0.21 G)**
| Point | Status |
|---|---|
| `"icons"` declarations, the loader's merge into a loader-owned `hod-icons` package, `behaviour/icons.json`, `hod.icon` / `hod.icon_info`, WASM `icon` / `icon_fallback`, `{"icon": ...}` resolved in rows, the `sotn-card-icon` kind fed into the merge and retired | **To build** (follow-up 5), with G's three acceptance tests. Today a mod's icon comes from the `rom-icon` recipe or the old `sotn-card-icon` kind. |

**Engine step 1 facts (v0.21 H)**: **built** as written (wasm3 pinned to 28ecb9af, the 1e8-unit handler budget, the
`<close>` guard in `OP_TBC`, the `__gc` refusal, no `thread_local`: a dynamic TLS slot is used instead).

**Follow-ups (to build; not built by this check)**
1. Charlotte's mods on the API: `charlotte-triple-jump` on `air_jumps`; `charlotte-jump-kick` on `can_kick` plus her
   kick frames and the action 45/46 remap, which needs the base-module `"motions"` write of v0.19 / v0.21 D (per
   player copy after creation, remote copies too; `hod.motion_map` serves host characters only). Then side-by-side game checks and retire
   the code and memory patches (Charlotte mods session with the HoD proxy session).
2. Input: `hod.input.history` (16 reads, held and pressed), `hod.trace`, `hod.input.hold_for` / `release` (v0.21 E),
   and `hod.input.inject`; this also gives the fix for the kick's input order (draft §5.4).
3. Debug calls: `hod.debug.text` / `box` / `line` / `point`, `watch`, `fields`, `hooks`, `stats`, `mark` / `measure`,
   `record`, `net`; WASM tracebacks; the memory and soft-limit warnings; keeping the last 5 starts' logs; the tick and
   owner columns in log lines.
4. Mod Loader: the live log view, reload without restarting, static `hod.*` name checks, and the offline runner
   `hodmod test`.
5. The item icon merge of G, end to end, with its three acceptance tests.

# STATUS (2026-11-29): v0.2-v0.21 settled
v0.21 had its one Sonnet review (the 2026-11-28 rule for specs): 3 majors (the condition's false branch and the water
test; `hod.icon`'s return shape; the merged sheets' package), all fixed in the text above; its minors applied. Build
from v0.2 + v0.3-v0.21. Next: the engine's step 2 (the "Next" list above; HOD_PROXY_START_HERE.md §8.3).
**2026-12-05:** v0.21 J checks every v0.18-v0.21 point against the code (built, built differently, superseded, to
build): the check / condition / state-rule route is superseded by the `air_jumps` and `can_kick` modifiers; the
Charlotte conversion, base-module `motions`, the input and most debug calls, the Mod Loader tools and the icon merge
are still to build (J's follow-ups 1-5).

# v0.22 amendments: mod save data (2026-11-30; design `MOD_SAVE_DATA_DESIGN.md`; overrides earlier text)

Merged from the design's proposed text (rewritten in 4db4736 for the user's 2026-11-30 move next to the game save), its
§9 decisions 9-15, and the Mod Loader side as built (`tools/hodlib/modstores.py`, `behaviourmod.py`; 106b1a7, 7b0ee60).
Where this text and the design differ, this text is the contract; the conflicts settled here are listed in I.

## A. Store and paths
- Each behaviour mod has one key-value store per game profile, next to the game save, under the content root the game
  runs with (`Documents\harmonyrecomp` by default): `<root>\hodmods\<uuid32>-SAVES\<XUID>\store.json`. It is keyed by
  the mod's **UUID** (32 lower-case hex digits, no dashes), never by its `id`: a renamed id needs nothing. `<XUID>` is
  16 hex digits in upper case.
- **Inputs from the start.** The loader writes `<feature root>\behaviour\stores.txt`, UTF-8 without BOM, LF, exactly
  three lines: `format 1`, `root <absolute content root>` (may hold non-ASCII), `tools <HoD Tools version>`. Each mod's
  `behaviour.txt` gains `uuid <uuid32>` (once; a mod without it has status `off`), 0-4 `store_from <uuid32>` lines
  (E) and `debug_store 1` (only together with `debug 1`, H). The lines may come anywhere after `api`; a malformed one
  is refused like the other lines. No `stores.txt`, a bad one, a line over 1,024 bytes or `format` > 1: stores off for
  every mod (status `off`).
- **Gate (the build mark).** A proxy build that keeps stores carries the NUL-terminated mark `hodstores 1` in
  `.rdata`. The Mod Loader writes `stores.txt` and the three line kinds **only** when the placed proxy carries it
  (older proxies refuse unknown `behaviour.txt` lines); without it stores are off and the start says so.
- **The root check.** At boot the root must be absolute (drive or UNC), have no `..` part and not be the game's own
  folder. At the game's open of its save (`<root'>\<XUID>\58410A7A\00000001\dchd_savedata\savedata.dat`) the proxy
  compares `GetFullPathNameW(root)` with `root'`, case-insensitively; different: status `off`, logged
  (`store: root <a> is not the save's root <b>: stores off`). The XUID is taken from that save path (never
  `0000000000000000`, never `XamUserGetXUID`, which answers the online XUID under netplay).
- **Where the proxy writes, and nothing else:** `<uuid32>-SAVES\<XUID>\` (debug: `<uuid32>-SAVES\debug\<XUID>\`) with
  `store.json`, `store.json.tmp`, `store.json.bak`, `save_id.json`, `store.json.bad-<yyyymmdd-hhmmss>` and
  `store.json.bak.bad-<...>`; set-aside stores `<XUID>.old-<yyyymmdd-hhmmss>\` (local time); and
  `<root>\hodmods\store.lock` with `store.lock.info`. Folders are made only at a store's first write (and `hodmods`
  for the lock). The proxy never writes `owner.json` (the Mod Loader's, display only), `_profiles\` or `_backups\`.
  `hodmods` or a mod's `-SAVES` folder that is a reparse point: status `off`, logged.
- **`save_id.json`** (information only), written with a profile's first store write when missing:
  `{"format":1,"xuid":"<XUID>","first_seen":"<yyyy-mm-ddThh:mm:ssZ>","save_size":15104,"save_mtime":<savedata.dat's
  last write, Unix seconds>}`. The proxy updates `save_mtime` after each successful store write that follows a game
  commit (B).
- Install, update, reinstall, resources and turning a mod off never touch `-SAVES`; removing a mod keeps it unless the
  player ticks "Also delete its save data" (a backup first). Only the game creating a new save sets a store aside
  (B); the proxy never deletes a store.

## B. Shared by installs, one writer: `store.lock`
Every HoD Tools install that plays this content root sees the same stores. When `stores.txt` is valid, the game's
proxy opens `<root>\hodmods\store.lock` with no sharing (`GENERIC_READ|GENERIC_WRITE`, share 0, `OPEN_ALWAYS`), off the
boot critical path and not in `DllMain`, retrying for 5 s, and keeps the handle to process end (Windows frees it on a
crash). Then it writes `store.lock.info` (temp + replace, UTF-8, LF), exactly the lines `exe <full path of the game
exe>`, `pid <decimal>`, `time <yyyy-mm-ddThh:mm:ssZ>`, `tools <stores.txt's tools>`. Not got after 5 s: every store
read-only and never ready, status `in_use`, logged with the holder's `exe` when `store.lock.info` reads.
The Mod Loader of any install views, exports, imports, clears, restores and deletes stores only while it holds the
lock itself (1 s wait; sharing violation, lock violation and access denied mean "held", and the refusal names
`store.lock.info`'s `exe`) and no game process runs; it releases it before it launches a game and never writes
`store.lock.info`. Its copies go to `<root>\hodmods\_backups\` first.

## C. File format
- Two LF-terminated lines of UTF-8: a header JSON object, then the data JSON object exactly as serialized. Header
  keys: `format` (1), `mod` (the mod id), `mod_version` (the `.hodmod` version, 0 if unknown), `data_version`
  (integer ≥ 0), `written` (`yyyy-mm-ddThh:mm:ssZ`, UTC), `tools` (from `stores.txt`; optional on read), `data_bytes`
  (line 2's length without its LF), `crc32`.
- **`crc32`** = the zlib/IEEE CRC-32 of the ASCII text `"<format>:<data_version>:"` followed by line 2's bytes, as 8
  lower-case hex digits. Test vector: data `{"rod_level":4,"seen_intro":true,"kills":{"bone_pillar":12}}` (60 bytes),
  format 1, data_version 2 -> `fe0e7dbb`. (The design's §3.1 example value is illustrative only.) Checks are over these
  bytes, never over a re-serialization; the Mod Loader moves files byte for byte; nothing but the proxy rewrites line 2.
- **Values and caps** (per mod, per save): keys `^[a-z0-9_.-]{1,64}$`, ≤16,384 keys (1,024 before `hodstores 3`, 2026-12-05); values as `hod.shared` (§5.10):
  finite numbers (integers exact to 2^53), booleans, strings ≤4 KB, flat tables (one level, ≤256 entries, string keys
  or a 1..n array, never mixed; WASM: a JSON object or array). Serialized data ≤1 MB (1,048,576 bytes; 64 KB before `hodstores 3`): a `set` past it
  returns `false, "store full"` and the store is unchanged. Non-ASCII is written as UTF-8; `\u` escapes are accepted
  on read.
- **Load:** `store.json` good -> `ok`; else a good `.bak` -> `backup` (logged); else no files -> `new`; else the bad
  files are renamed `*.bad-<yyyymmdd-hhmmss>` and the store starts empty, `lost` (logged). A header `format` > 1:
  `newer`, the file left alone, an empty read-only store. Anything after line 2 but its LF is bad.
- **Write:** `store.json.tmp` + `FlushFileBuffers`; `ReplaceFileW(store.json, tmp, store.json.bak)` (first write:
  `MoveFileExW(MOVEFILE_WRITE_THROUGH)`); a few retries on a sharing error; on failure log `<mod>: store: write
  failed (<why>)` and keep the changes pending. Never block or crash the game.

## D. Commits, transactions and the `store` event
- A handler call's store changes (one event handler, timer or callback, nested same-mod entries included) are one
  transaction, rolled back with the fail-closed undo (§2). A mod turned off by fail-closed keeps its last committed
  store, read-only for the rest of the start.
- **With the game's save** (scripts never run on the save worker): at the game's save request (8259E7B8 with
  `r4 == 2`, game thread) every changed store is serialized into a pending snapshot (a later request replaces it). When
  the game's write ends (8259CC08's return, the job-pool worker) with the save manager's result (0x82931EB8+0x20) 0,
  the snapshot is written there, synchronously, after the game's file; on failure it is dropped and the changes wait
  for the next commit. If that write created a new save (0x82931EB8+0xE8 was 0 at 8259CC08's entry), every mod's live
  `<XUID>\` is first renamed to `<XUID>.old-<date>\` and those stores start empty (`new`).
- **`hod.store.flush()`** writes this mod's store synchronously on the game thread: only in `stage_end` and `menu`
  handlers, ≤1 per 10 s per mod, false when nothing changed. Nothing else is written; there is no exit hook.
- **Load:** after the game's load (8259CF98's return, result 0) the proxy reads every enabled mod's store (and E's
  `store_from`) on that thread and queues **`store(reason)`** for the next game-thread point. Reasons: `"loaded"` (first
  ready) and `"profile"` (the profile changed; the old store was written first only if the game committed). The event
  comes after the mods' first events and before the first `stage_start`; the store is ready from its delivery. Mods
  migrate in this handler (set the new `data_version` last). The title's constructor (8247FE00) drops unwritten
  changes and makes the store not ready, so the next load sends `"loaded"` again. A failed or declined load leaves the
  store not ready until the game writes a new save (the new-save case above).

## E. Calls
| Lua | WASM (§8.3; values as JSON) | Returns |
|---|---|---|
| `hod.store.ready()` | `hod_store_ready() -> i32` | bool |
| `hod.store.get(key)` | `hod_store_get(kp, kl) -> i32` | a copy, or nil (WASM: the JSON into a `hod_alloc` buffer, its length; 0 for nil) |
| `hod.store.set(key, value)` | `hod_store_set(kp, kl, jp, jl) -> i32` | true, or false + reason; nil (WASM `jl == 0`) deletes |
| `hod.store.keys()` | `hod_store_keys() -> i32` | sorted array (WASM: JSON array, as get) |
| `hod.store.clear()` | `hod_store_clear() -> i32` | bool |
| `hod.store.version()` / `set_version(n)` | `hod_store_version()` / `hod_store_set_version(i32) -> i32` | int / bool |
| `hod.store.status()` | `hod_store_status() -> i32` | `ok` 0, `new` 1, `backup` 2, `lost` 3, `newer` 4, `debug` 5, `off` 6, `in_use` 7 |
| `hod.store.flush()` | `hod_store_flush() -> i32` | bool |
| `hod.store.size()` | `hod_store_size(out) -> i32` | used, allowed (WASM: two little-endian i32 at `out`, returns 1) |

- Each mod sees only its own store; all its scripts share it. Metered as v0.21 C: one node per key or table entry, one
  per 64 bytes of string, in the handler's budget (`keys()` walks ≤1,024 nodes).
- **Allowed in every handler**, condition and state-hook handlers included (they touch only the engine's copy),
  except `flush()` (D). Declared forms (v0.21 A) don't reach the store in v1.
- **Read-only** (`set`, `clear`, `set_version` return false): before `store`; with status `newer`, `off` or `in_use`
  (with `off` and `in_use` the store is never ready and `get` returns nil); after fail-closed; when `hod.is_replay()`
  is true (built v0.40: a display handler, the event or a state's display function; `writable()` false there too); in the offline runner without a test store (H).
- Patterns (MODDING_NOTES): "give once" keys land in the same commit as the item, so never `flush()` them; counts the
  game must agree with stay in the game's save (`hod.saved_equip` / `hod.owned(nil, ...)`); never store raw item or chapter numbers (they differ
  between installs), only names or UUIDs; another install may share the store, so don't write when `version()` is
  higher than your code knows.

## F. Online
Each machine keeps and sees only its own local save's store; nothing is sent by itself (use `hod.net`). No online
restriction.

## G. `.hodmod`
`"behaviour": {"store_from": ["<uuid>", ...]}`: up to 4 other mods' UUIDs (any case, with or without dashes or braces;
written as `store_from <uuid32>` lines; never the mod's own, no repeats). On a load where the mod has no
`<XUID>\store.json` or `.bak` of its own, the proxy reads the first listed mod's store that exists, and copies it byte
for byte into the mod's folder at the mod's first write; the source stays.

## H. Debug and the offline runner
A mod in debug mode (v0.20 A) can tick "Use a test store": `debug_store 1`, the store is `<uuid32>-SAVES\debug\<XUID>\`
and `status()` is `debug`, so testing never touches real progress. "Reload" (v0.20 F) keeps the store in memory. The
offline runner (v0.20 F) uses a throwaway in-memory store from the test's `"store": {...}`; without one the store is
read-only.

## I. The Mod Loader side (built), and what this merge settled
- **Built (106b1a7, 7b0ee60; design §9 items 9-15):** the "Mod save data..." window lists stores per profile (live,
  set aside, debug) and views, exports, imports, clears, restores and deletes them, each after a `_backups` zip. Clear
  takes a profile's live and debug stores; set-aside stores have their own Restore and Delete; a `*.bad-*` file can only
  be deleted. Export takes what the proxy would load (`store.json`, or a good `.bak`), and a profile's export carries
  its `_profiles\<XUID>\numbers.json`; Import never imports `numbers.json` (the numbering travels with the save) and
  replaces a store only after a yes, dropping its old `.bak` and `save_id.json`. "May belong to another save" is shown
  when `save_id.json`'s `xuid` differs from its folder, the profile has no game save now, or the save's last write is
  more than 2 s older than `save_mtime`; file times never hide or move a store. The start refreshes `owner.json` in a
  mod's existing `-SAVES` folder (never creates one), skipped while a game holds the lock.
- **Settled by this merge** (Opus, 2026-11-30, the user asleep; built code wins):
  1. The key is the UUID (design §9 item 11). The design's §4.1 line "keyed by the `.hodmod` `id`" was stale and is
     corrected there.
  2. The CRC's test vector is `fe0e7dbb` (computed; matches `modstores.encode`), not the design's illustrative value.
  3. `debug_store 1` is written only with `debug 1`; the stores gate on the `hodstores 1` mark (design §9 item 12),
     which the design's proposed text did not name.
  4. `store_from`'s copy happens at the mod's first write, not at load (the proxy brief and the built Python side;
     the proposed text said "copies on the first load"). Reading it at load and copying it at the first write keep
     the source untouched and write nothing when the mod never writes.

# v0.23 amendments: the character host (2026-11-30; design `docs/research/CHARACTER_HOST_DESIGN.md`; overrides earlier text)

Merged from the design's §5 (piece H0) with its §4 details. The user settled CH-1..CH-6 on 2026-11-30 (design §11);
CS-4: no mod brings a player module, a markup character runs on a built-in host. **Replaces §10 and v0.3 D** where they
differ. Conflicts with code built since are settled in I.

## A. Hosts
- A **host** is a clone of an official player module (a **template**: `simon` first, then `soma`, which becomes the
  default; CH-1), built per seat (12-15) on the player's PC, with the seat's id and per-seat art and voice names patched
  in and nothing else. No native code in the clone (CH-5): every hook is a catalogue entry in the proxy.
- Templates are HoD Tools data (`tools/charhost/templates/`), with their catalogue entries under
  `base = "host:<template>"`; mods can't add templates or entries. Fields and states stay named by template
  (`host:simon`), never by the mod or its character (§4 rule). A mod whose template's module isn't installed is
  incompatible for that start.

## B. Characters in the `.hodmod`
- The behaviour block's **`characters`** is the object already built by the Mod Loader: `{"<local name>": {"character":
  "<character uuid>", ...}}`, 1-16 entries, names by the `.hodmod` id rule (`^[a-z0-9][a-z0-9-]{0,39}$`). An entry
  without `host` only names a character the scripts use (the mod's own, or another mod's with `tested`); each start
  writes the data file `characters` (`{name: {"uuid", "seat", "id", "bit", "index", "base"}}`, `charseats.Seats.info`).
- An entry **with `"host": "<template>"`** is a host character: its `character` must be the mod's own top-level
  `characters[]` UUID (S2), at most 4 per mod, and it takes the keys `"scripts": ["<script id>", ...]`,
  `"motions": "<data name>"`, `"states": [...]`, `"native_off": [...]`, `"move": {...}`, `"voice_bank": "<asset id>"`,
  `"select_voice": {"bank", "cue", "cue_ja"}` (2026-12-04: the voice on Character Select; section "Host characters'
  select voice" at the end).
  The loader writes a `character <name> <seat> <template>` line in `behaviour.txt` for each (the line also scopes
  v0.10's claims by the character's row).
- A player is the character when its id (GameData+0xFC1 for the local player, the player's id field for every player)
  equals the seat. `hod.character(p)` -> the calling mod's local name for it, or nil. Events take
  `filter = {character = "<name>"}`: the handler runs only for that character's players, local and remote (remote with
  `hod.is_replay()`).
- **Scope (v0.12):** a host character's checks, slots, motions and state rules reach only its seat's module (each seat
  has its own clone, unlike v0.21 D's dllCharlotte warning).

## C. Script states
- Two catalogue kinds are added: **`state_replace`** (a reserved state's enter, update and exit replaced at a call
  boundary, `context_current = true`, local owner only; its handlers follow v0.8's owner-update rules, not v0.21 B)
  and **`command`** (a result-filling module query answered from a declared table, lock-free).
- Each template reserves **K script-state slots** (base state ids from its data, states the character never needs
  natively, for example Simon's state 37; target K ≥ 8, CH-3). `hod.state{id, enter, update, exit, display, motion,
  cancel}` takes slots in declaration order at load, so every machine with the mod maps an id to the same base state;
  more than K: refused at load, the mod off. WASM: `hod_state(opts_ptr, opts_len, enter, update, exit, display) -> i32`
  (the options as JSON; the four callbacks as table indices, -1 for none; 1 ok, 0 refused).
- `hod.set_state(p, "<id>")` requests it (deferred, v0.6 C) through the game's own next-state field, so the game's
  transition, hurt priority and PAMA sync apply. The native hurt, death and landing transitions win, and `exit` runs.
- **Online:** PAMA carries the base state id. When a script state is entered, the owner's engine sends a **state
  record** `(slot, motion, 2 small args)` on the engine's own channel (v0.4: not counted against the mod's `net` rate,
  but it shares the channel's pacing and losses). A remote copy runs the state's `display` handler (draw and sounds
  only, `hod.is_replay()` true); without the record it shows the slot's default `motion`.

## D. Motions, movement and native groups
- `motions` data: `{"<name>": {"anim": n, "speed": s, "loop": bool}}` over the character's own body art, plus native
  action remaps (`{"action": 45, "anim": 12}`, v0.18 C's form); ≤128. Written into each host player's own copy after
  creation (v0.21 D's timing), for this seat's players only, remote ones included. `hod.play_motion(p, "<name>")` takes
  the names; `hod.motion_map` stays for per-frame remaps.
- Movement fields (template data gives each one's range and writability), owner-writable inside the owner's update,
  range-checked: `move.walk_speed`, `move.jump_velocity`, `move.gravity_scale`, `move.air_jumps_max`; read-only
  `state`, `next_state`, `motion`, `frame`, `grounded`, `crouching`, `in_water`, `air_jumps_used`, `hurt_ticks`,
  `seat`. `"move"` sets them once at spawn. `velocity.x/y` (v0.3 A, ±3000 px/s) work inside script states.
- `native_off` groups (template data: buttons, input claims, checks) turn the template's own specials off;
  `hod.native_off(p, group, bool)` changes them at run time (owner only, immediate in the owner's update).
- Also added: `hod.facing(p, dir)` (owner, in its update) and `hod.grounded(p)`.

## E. Events
| Event | When | Args -> return | Declared form (v0.21 A) |
|---|---|---|---|
| `character_spawn` | a host player of this character is created at stage start or join (local and remote) | (p) | none |
| `character_off` | the character's scripts fail closed (F) | (p, reason) | none; runs in the mod's other scripts |
| `state_enter` / `state_exit` | v0.18 C, widened to script states (`state = "<id>"`) | (p, state) | as v0.21 |
| `land` | the native landing transition | (p) | none |
| `hurt_react` | the native hurt reaction is chosen (v0.44: TryHurt's setState call) | (p, kind, native, from) -> `{state = "<script state>" \| n}` or nil (Lua only) | the character entry's `"hurt"` list or `hod.hurt_rule{character, kind \| native, from, state}`, lock-free |
| `display` | a remote copy enters a script state (the state record) | (p, state, args) | none |

The other events (`input`, `cast`, `attack`, `hurt`, `hit`, `death`, `revive`, `stage_start`, `stage_end`, `menu`,
`draw_body`, `before_update`/`after_update`) are unchanged and take the `character` filter.

## F. Failing closed (CH-2)
A character can't be taken out of a running stage, so a host character's mod failing closed leaves its script states
for the template's idle state, withdraws its claims, rules and `native_off` answers (the template's own buttons work
again), and keeps its motions and art (data, not script): the player goes on as the bare host. `character_off` fires
in the mod's other scripts if they still run. One log line and a one-time on-screen line ("<mod>: scripts stopped;
playing on the host's own moves"); the mod stays off for the rest of the start. A remote copy whose owner fell back
shows the base states the snapshots carry.

## G. Budgets (CH-4)
A **character owner class** for the character's own local player: per owner per frame 2,000,000 Lua instructions /
8,000,000 gas (4e8 units, v0.21 H), twice v0.3 B; per handler unchanged. Remote copies get the normal owner budget.
Per character: script states ≤ the template's K, motions ≤128; soft limits (v0.3 B) live strikes 32, shots 64, actors
32. To confirm by measuring (M1: Nathan on the Simon host, 4 local players and 2 online, peaks at `stage_end`).

## H. Online
No restriction. The game's own player records carry the base state and action ids; the state record adds which script
state. A machine without the mod shows what its own seat holds (CHARACTER_SLOTS §6, G4).

## I. Settled by this merge (Opus, 2026-11-30, the user asleep; built code wins)
1. **`behaviour.characters` is an object keyed by local name, not an array with `id`.** The Mod Loader already parses
   and writes the object form (`behaviourmod.parse_characters`, the `characters` data file); the design's §5 B
   `behaviour.characters[]` with `"id"` is replaced by B above. The local name is the character's id for
   `hod.character`, filters and `character` lines. H4 extends `parse_characters` with `host` and its keys (the
   16-entry cap stays for references; ≤4 host entries).
2. The design's `^[a-z0-9-]{1,40}$` id rule becomes the `.hodmod` id rule the loader checks.
3. WASM's `hod_state` signature (C) was not in the design; added here in §8.3's callback style.

# STATUS (2026-11-30): v0.2-v0.23 settled
v0.22 and v0.23 merged into the spec (docs only; one Sonnet review, one round). Build from v0.2 + v0.3-v0.23. Open:
the v0.22 proxy half (HoD proxy session, the brief `mod_save_proxy_brief.md`); v0.23 pieces H2-H6
(`CHARACTER_HOST_DESIGN.md` §12) and the M1 budget measurement.

# v0.22: the proxy half (HoD proxy session, 2026-11-30; decisions taken on Opus, the user away)
Built in `tools/hodproxy/behaviour/bh_store.h` and `bh_store_api.h` (hooks in `features.h`; dev builds carry the mark
`hodstores 1`), offline only (`tools/hodproxy/tests/harness/test_bh_store.cpp`); the game checks of the design's §8b.9 and of
the brief's §7 are owed. What the build settles:
1. **The reason `"profile"` is dropped from D.** Wrexxial v0.6.0 has one fixed profile per run (design §8b.2), so
   nothing changes it during a run and there is nothing to hook: `store` has the one reason `"loaded"`. A runtime
   with profile changes would add it back in an amendment.
2. **The save's root and XUID.** Seeing the game open its save would need a runtime hook, so the proxy compares
   `stores.txt`'s root with the root the game runs with: its `--user_data_root` (command line; without one
   `Documents\harmonyrecomp`, as the runtime), after `GetFullPathNameW`, case-insensitively. The XUID is the profile
   folder under that root that holds `58410A7A\00000001\dchd_savedata\savedata.dat`: the SDK's `B13EBABEBABEBABE`
   first, else the only one; none, or several others: `off`, logged. Checked once, at the first good load (or a new
   save's write).
3. **WASM signatures** (E's "a `hod_alloc` buffer" read as v0.3's caller-supplied buffers, which replaced `hod_alloc`
   everywhere): `store_ready() i`, `store_get(kp, kl, buf, bl) i` (the JSON's length, written when it fits; 0 nil),
   `store_set(kp, kl, jp, jl) i`, `store_keys(buf, bl) i` (a JSON array, as get), `store_clear() i`,
   `store_version() i`, `store_set_version(i) i`, `store_status() i`, `store_flush() i`, `store_size(out) i`. A WASM
   `store` handler is `v(i)`, the reason as 0 (`"loaded"`).
4. **Delivery:** `store` runs at the next menu frame after the load, or before `stage_start`'s chain, whichever comes
   first. `status()` before it is `new` (stores on), `off` or `in_use`; it is meaningful from the event on.
5. **`flush()` commits the open transaction so far:** a later failure in the same handler rolls back only what
   followed. A flush that tried to write counts for the 10 s limit, a failed one too.
6. `mod_version` is written as 0 (no `behaviour.txt` line carries the `.hodmod` version; C allows 0).
7. `store_from` reads the other mod's real store (never its test store). `debug_store 1` without `debug 1` is ignored
   (logged). A new game save also sets a debug store's own folder aside.
8. A store's memory (≤1 MB, and one copy of its entries per transaction that changes it) is outside the mod's 16 MB.
9. Not built, because the engine has no such case yet: the read-only `hod.is_replay()` copies and the offline
   runner's test store (H). They come with those features.
10. A loaded file is also checked against C's value rules (keys, flat tables, strings ≤4 KB, integers within 2^53,
    ≤16,384 keys, ≤1 MB; 1,024 and 64 KB before `hodstores 3`); one that breaks them is bad, as a damaged one (the `.bak`, then `lost`).
# Mod Loader side, 2026-11-30: validator, derived rows, assets, characters, shots (decisions; the user was away)

Built in `tools/hodlib/wasmcheck.py`, `behaviourmod.py`, `hodmod.py` (tests `test_wasmcheck.py`, `test_behaviourmod.py`).
Decisions taken on Opus for the user; each with its reason.

- **§8.4 validator = the proxy's pre-validator + WebAssembly 1.0 validation + the API's imports.** wasmcheck repeats
  `bh_wasmcheck.h` rule for rule, then validates as the core spec does (indexes, every body's operand stack, constant
  expressions, start, unique exports, natural alignment) and what wasm3 refuses at instantiation (a data or element
  segment past the initial memory or table; names that are not UTF-8). No metering is injected (v0.4: wasm3's own gas).
  Checked by a differential fuzz (180,000 mutants of the dev modules against the real `wasm_precheck` and a wasm3
  parse + link + compile): nothing either of them refuses is taken. Reason: an install-time refusal with the reason
  beats a "not loaded" line in the proxy log at the game's start.
- **Unknown `hod` imports and wrong signatures are refused at install.** wasm3 refuses a signature mismatch when it
  links; an import the proxy doesn't link would trap at its first call. The table (`wasmcheck.HOD_IMPORTS`) is
  compared with `bh_api.h`'s `kImps` by the test; the loader and the proxy ship together, so a new import is added in
  both. An exported `hod_init` must be `() -> ()` (bh_loader.h refuses it otherwise).
- **Rows derived (v0.9, v0.10, v0.12):** the loader adds to `row` lines, pre-claimed `refuse`, every skill row the mod
  adds: its `item_slots` items of a kind with a cast kind (this start's index), and the rows past the kind's official
  ones (`itemslots.KINDS[].official`) of every item table its overlays (those on) and packages make, from a table-row
  recipe's magic, `first` and row count or a carried table's header. `rows` still lists rows that work natively
  (`default: "native"`, which wins over the derived refuse) and rows the loader can't see (a table a resource recipe
  or package kind makes, a kind the tools don't know). Over 64 in all: the mod is refused when read (the same rows
  renumbered each start). Reason: v0.10 says derive; keeping the list for the native default and the unseen tables
  means no mod is ever blocked by the derivation.
- **`assets`:** `{"sprites": [{id, path, names}], "sounds": [{id, bank, wave}]}` written as the data file `assets`
  (`hod.data("assets")`: id -> paths); the paths follow the proxy's `hod.sprite` / `hod.sound_bank` rules (64 / 4 per
  mod). `dlc:NN/` paths are refused (the proxy takes the game path `data/...` only); `textures` is refused (a texture is a one-frame sprite, v0.36; taken again since v0.52 `assets.textures`). No check that the file exists: another mod's package may make it, and the proxy logs a missing file
  once and draws nothing. Reason: the API takes paths, so ids are a data-file map, with no new proxy line.
- **`characters`:** `{local name: character reference}` (charseats: the mod's own character's uuid, or another mod's
  with `tested`) written per start as the data file `characters`: `{name: {uuid, name, id, bit, index, base}}`, this
  start's seat (`hodmod.check(seats=)`). The character itself stays the top-level `characters` block (S2) and its
  package; the behaviour block only names those its scripts use. Reason: one place defines a character; the scripts
  get every number form. **Open (proxy):** v0.10's claim scoping by "the mod's character row" needs a proxy line
  (for example `character <seat>`); until then scripts filter by player.
- **`enemies[].preload_shots`** are `{category 0-11, id 0-0xFFFF}` (the proxy's `preload` line takes numbers, not the
  §9 example's shot names); **`shots`** `[{id, slot, think, base: legion_body}]` are written as `shot` lines and share
  the enemies' 16 per mod, 48 in all, ids and slot space (bh_loader.h reads them as one table).
- **Loader data names:** `items`, `assets`, `characters` are the loader's; a mod's own `data` can't use them.

# v0.23: the proxy half, H5 (HoD proxy session, 2026-11-30; decisions taken on Opus, the user away)
Built in `tools/hodproxy/behaviour/bh_character_api.h` (load steps, Lua calls), `bh_character.h` (the engine's entry
points), `tools/hodproxy/charhost.h` (the guest half: thunks, slot objects, interrupts, input) and the template tables
`charhost_tmpl.h` + `charhost_templates.h` (generated by `gen_charhost.py` from `tools/charhost/templates/*.json`).
Offline only: `tools/hodproxy/tests/harness/test_bh_char.cpp` (61, engine) and `test_charhost.cpp` (35, the guest half on Simon's
real unpacked image). Owed: the boot check and the runner's first H5 check (H6's `smoke/` mod).

**What the build settles:**
- **H5-1 `state_replace` is a vtable copy, not SetFunction.** Each host seat gets one 5-word state vtable in the engine's
  guest block: words 0-2 the engine's enter/update/exit thunks, 3-4 copied from the template's slot vtable (accepts no
  attack; resets the attack fields). Empty slots get objects from the clone's own allocator word and constructor
  (teardown frees them); a slot with a native object (Simon's 37) gets its object's vtable pointer replaced. No
  native function or vtable changes, so a live native state (Soma's 39) is never touched, and the `serves` list of
  the template's `script_states` hook is only the slot list. The thunk picks the script state by ctrl+572.
- **H5-2 Templates are compiled data, fingerprinted at run time.** `gen_charhost.py` turns the JSON into tables (and
  adds the three functions H2 didn't record, each fingerprinted in the module: the state-object constructor, TryHurt,
  the no-floor check). At a host player's first update the seat's clone is checked (its ctrl vtable at image base +
  the template's rva, 64 KB aligned; the code_sig of the constructor, TryHurt, the no-floor check and the martial
  query); a miss fails that seat closed with one line `behaviour: seat N (host T) off: <why>`. Re-run the script
  after a template changes (`--check` says when the header is stale).
- **H5-3 The character id** is ctrl vtable entry 144 read through whatever stub it points to (`li r3,N; blr`): Simon's
  patched id function and Soma's private stub at rva 0x21468 both decode; no Simon layout is assumed.
- **H5-4 `hod.set_state` writes ctrl+580 and +588** (what setState, entry 86, does: no game call, so it works from
  timers too), for the mod's own character and this machine's player only; a slot id only where a script state is
  declared; a native id 1..count-1 otherwise.
- **H5-5 Exit:** a normal change never calls exit, so the after-update runs `exit(p, to)` when ctrl+572 leaves the
  slot; TryHurt's own vt[2] call runs `exit(p, nil)`; each exit runs once.
- **H5-6 State events for host players** (`state_enter`, `state_exit`, `land`, `display`) come from the after-update's
  view of ctrl+572 (state numbers, or a script state's id), not from native enter hooks; `hod.on('state_enter'|
  'state_exit')` is allowed for mods with host characters only. `hurt_react` was refused here (TryHurt compiles its
  kind table into a switch); v0.44 builds it at TryHurt's setState call instead.
- **H5-7 native_off** acts before the game's update on this machine's player: pressed bits out of the input object
  (its offset decoded from ctrl entry 271, `lwz r3,N(r3)`), a next state a suppressed group would start (`also_stops`)
  or a redirect's `from` becomes its target; `clear_bits` groups once at spawn. `hod.native_off(p, group, off)` flips
  a group (a template's `required` group stays off).
- **H5-8 `move.*`** are scales of the field's native value (`hod.set(p, "move.walk_speed", 1.5)` writes walk_base
  90 x 1.5); the data entry's `move` applies at spawn (this machine's player). `move.air_jumps_max` is the engine's
  counter over the air-jump state's enters (template `move.air_jumps_max`).
- **H5-9 Budgets (G):** a mod's host characters' local players get 2x the per-owner frame budget
  (`ModBudget.char_owners`, set at `character_spawn`); remote copies the normal one.
- **H5-10 Fallback (CH-2):** a host mod that goes off logs exactly `<mod>: scripts stopped; playing on the host's own
  moves` once (through the sink, so the engine log's cap never drops it; at the first look or at the undo); its
  native_off and command answers read as off at once, its claims and rules go with the undo, and this machine's
  players in or entering a slot get the idle state. `character_off` never fires (the whole mod is off: no script is
  left to run it). The on-screen line is the Mod Loader's (H7).
- **H5-11 `command`:** the seat clone's ctrl vtable word for the martial query points to the engine's thunk only when
  the mod has answers; the thunk answers from the load-time table (lock-free), else calls the stock function.
- **Not in this build (owed):** named motions (D; built in part 2 below), the online state record (C; remote copies get `display(p, nil)` and the base state
  PAMA carries), `hod.facing`, `hod.is_replay`, WASM `hod_state`, `p.atk`, item references
  as a command's art.

**H6's questions (proof-nathan-host README "Spec questions"), answered:**
- **Q1 (MAJOR) TryHurt in script states: built.** The update thunk calls the template's TryHurt (Simon rva 0x1C760,
  Soma 0x1B088) and no-floor check (0x1C8B0 / 0x1B1D8) with the state object first, as every native state update
  does; on either it zeroes body+336..348, calls the state's vt[4] and skips the script's update (TryHurt has already
  run vt[2]: the script's exit). `air = true` in `hod.state` skips only the no-floor check. The "interrupts" list is
  the generator's (`gen_charhost.py` EXTRA), not the template JSON's yet.
- **Q2 the command table: a data file named by the host entry.** `"commands": "<data name>"` beside `"motions"`, the
  file `{"martial_query": [{"command": 0-63, "art": n (-1 none), "type": 9 or 10}]}` (at most 32; each command
  once); an unlisted command gets the native answer. **Mod Loader change:** `behaviourmod.HOST_KEYS` gets "commands"
  (checked as a data name, as "motions"), and the characters data entry carries it. Until then the engine also takes
  a data file named `commands` when the mod has one host character (the proof's form). Art as an item reference: not
  yet (numbers).
- **Q3 `p.atk`:** not in this build (nil); later a game-call field over 824519C8 with the weapon's slot.
- **Q4 walk speed:** `hod.get(p, "walk_base")` works on hosts (and `hod.set`, 22.5..270); no `walk_vx` (scripts compute
  it; C5 decides the boots offset).
- **Q5 velocity:** `hod.set(p, "velocity.x"|"velocity.y", v)` writes body+336/+340 and zeroes +344/+348 (±3000 px/s);
  `hod.get` reads them. WASM `set_num`: not yet.
- **Q6 leaving a slot:** `hod.set_state` takes native ids (any 1..count-1; a slot only with a script state there). A
  normal leave runs only the script's exit: no zeroing or vt[4], which would undo the new state's enter (that happens
  only on an interrupt, as state 37's own update does).
- **Q7 named motions:** not in this build (D). The `free_motions` proposal (193 first, in `motions` order; `action`
  entries remap) is accepted for when D is built; it needs the 8-byte motion entry's layout first.
- **Q8 handler arguments:** `enter(p, from)`, `update(p, dt)`, `exit(p, to)`, `display(p, args)`; from/to are a script
  state's id or a native number; `to` is nil when the game itself exits (TryHurt); `args` nil until the state record.
- **Q9 the Tackle item:** not the engine's; the def-clone's start items as recommended (the matcher's ownership check
  stays H6's R-check).
- **Q10 swing start:** not in this build; a later `state`-kind notify on vt[5] of states 23-25 (Simon rva 0x1BEF8).
- **Minor:** `states[0]` is slot 37 on host:simon (the first of the template's slots; host:soma's first is 40); a
  declaration order other than the data's `states` is refused at load; `hod.log` takes a level first (the smoke and
  main.lua calls were fixed to `hod.log("info"|"warn", ...)`).

**H5 part 2 (2026-11-30, HoD proxy session on Opus): named motions (D, Q7) and `hod.mute_native_voice`.** Offline only
(`test_bh_char.cpp` 85, `test_charhost.cpp` 48); owed: the boot check and a game check of the Tackle's pose and the
muted voice.
- **H5-12 The motion entry (RE):** 8 bytes per motion id, the table at the template's `motions` rva (268 entries), each
  player's own copy at entity+0x74 (ctrl entry 153 at creation). Word 0 is the animation index in the character's
  .opd animation list; 0xFF means "keep the current animation" (the exe's `8244A250` returns it for the motion at
  entity+0x38, with fixed overrides for some ids below 0x4A, and `823D4098` looks it up in the sprite's list). Word 1
  is 0 or 2; no reader was found in the exe or the module, so remaps keep it and new motions get 0. The base update
  starts a motion when ctrl+584 (the module's own motion request) differs from the playing one (entity+0x38).
- **H5-13 Free ids:** `gen_charhost.py` keeps each template's `free_motions` (as its other H5-only facts) and checks
  every id's stock word 0 is 0xFF. host:simon 193-235 (43 ids): no animation in Simon's table, none set by Simon's
  module (its constant motion writes are 2-81, 187, 236-253; the held spins 188-192 are computed) and above the exe's
  overrides. host:soma has none yet: its module sets ids all through 133-239 from its soul tables, so new names are
  refused at load until that is traced (remaps work).
- **H5-14 The data:** the characters entry's `"motions": "<data name>"` (or, for a mod with one host character, a data
  file named `motions`: the proof's form until the Mod Loader writes the key); `{"<name>": {"anim": 0-254, "speed",
  "loop"}}` takes the next free id in the file's order (not the key order), `{"<name>": {"action": id, "anim": n}}`
  remaps native motion `id` (each id once); names `[a-z0-9_-]{1,40}`, at most 128; more new names than free ids, or a
  bad entry, refuses the load. `speed` and `loop` are accepted, not applied (the .opd animation's own timing; one log
  line when given).
- **H5-15 Writes:** the proxy writes word 0 (and a new motion's word 1) of each host player's own copy at its set-up
  (remote copies too; again after a stage rebuilds the player). A fallen mod's motions stay (CH-2: data, not script).
- **H5-16 Requests:** `hod.play_motion(p, name) -> bool` writes ctrl+584 for the mod's own character on any copy (a
  remote copy's display handler shows it locally); an unknown name raises. `hod.state{motion = name}` must name one
  of the character's motions (else the load is refused); the enter thunk writes its id before the handlers, on every
  copy. Dana's extra player bytes +7/+8 are not written (unknown; the game check says whether the pose needs them).
- **H5-17 `hod.mute_native_voice(p, on) -> bool`:** player p's switch (any copy; each player object its own since
  2026-12-07, B-proxy-mute-voice-per-seat: two players on one host character never mute each other). While any player
  of the seat is muted, each update points the clone's `voice_cue` word (entry 276, r3 ctrl, r4 index -> the cue name)
  at the engine's voice thunk, else back at its stock function, only when the word holds one of the two and the
  template's "silent" answer's fingerprint checks out at the seat check. The thunk answers "no cue" for a muted player's
  ctrl and the stock answer for any other; back to stock once the mod falls. A new player object starts unmuted; false
  when 16 live players of the character are already muted.

**H5 part 3 (2026-11-30, same session): `hod.facing`, `hod.is_replay`, `p.atk`.** Offline only (`test_bh_char` 90,
`test_bh_game` 450); owed: the boot check, then `p.atk` read in game next to the whip's own hit.
- **H5-18 `hod.facing(p, dir) -> bool`** (dir 1 right, -1 left; anything else raises): the mod's own character, this
  machine's player, not fallen: writes ctrl+592 (1 = left), which is all both templates' ctrl entry 15 does (`stw
  r4,0x250(r3)`; PAMA's facing path calls it), so no game call and no scope is needed.
- **H5-19 `hod.is_replay() -> bool`:** true while a `display` handler runs (the display event or a state's display),
  false elsewhere.
- **H5-20 `p.atk` / `hod.get(p, "atk")` (Q3), any player:** the game's physical attack value for the weapon in
  equipment slot 0: `823C8BE8` turns the item id into its weapon row, then `824519C8(player, row)` (STR's share and
  every `atk` modifier in, as Dana's MeleePower asks it with the whip's row). Two game calls: nil outside a scope, with
  slot 0 empty, or when the row is negative. WASM reads it through `get_num` like `int`.

**H5 part 4 (2026-11-30, HoD proxy session on Opus): WASM `hod_state` and the online state record (C).** Offline only
(`test_bh_char` 129, `test_charhost` 61); owed: the boot check, and a two-machine check of the record.
- **H5-21 The record's args are two values, not a table:** `enter(p, from)` may return `a, b` (integers 0-255; nil or
  nothing: 0; anything else: 0 and one log line); `display(p, a, b)` and the `display` event `(p, state, a, b)` get
  them, nil without a record (this replaces C's `args` and Q8's `display(p, args)`: no table is built on the hook's
  path, and WASM gets the same two numbers).
- **H5-22 The record on the wire:** the spawn-event channel (bh_net.h's carrier, kind 11 / sub 1) with r4 = slot | a
  12-bit layout tag << 4, r7 = a, r8 = b, r9 = the mod's tag (as `hod.net`'s), r10 = 0 (a mod message's name tag is
  never 0), f1 = the motion id + 1 (ctrl+584 after the enter; 0 none). The owner sends it after each script-state
  enter on its own player (whether or not the state has handlers), at most 8 a second per character; not counted
  against the mod's `net` rate. The layout tag hashes the template, the states' ids and motions in slot order and the
  named motions, so the record is the design's "data version": another tag is not used (one log line per seat).
- **H5-23 The remote side:** a remote copy's script-state enter writes the slot's default motion (as before), then
  runs `display` with a record that came first (at most 1 s old, same slot), else waits: the record runs it when it
  comes, or after 6 updates (~0.1 s) it runs without args; never once the copy left that state. A record that comes
  after its display ran is dropped. The record's motion is requested only when it is the state's own or one of the
  character's named motions (payloads are untrusted). The `display` event fires with the display run (no longer from
  the after-update's state change).
- **H5-24 WASM `hod_state(opts_ptr, opts_len, enter, update, exit, display) -> i32`** (in `hod_init` only): opts is a
  JSON object with Lua's keys but the functions (`id`, `motion`, `air`, `character`, `cancel`; unknown keys refused);
  callbacks are table indices, -1 none: `enter` `v(ii)` or `i(ii)` (the i32 is `a | b << 8`), `update` `v(iF)`,
  `exit` `v(ii)`, `display` `v(iii)` (`a = b = -1` without a record). States as i32: a native number, a script state
  `-(its declaration index + 1)`, 0 none (exit's nil). Every refusal traps (the load fails, as `on`'s), so it returns
  1 or never returns. The checks and slots are Lua's (declaration order, the data's `states`, K).
- **H5-25 The WASM calls a script state needs:** `set_state(p, id_ptr, len, n) -> i32` (len 0: the number n),
  `play_motion(p, name_ptr, len) -> i32` (an unknown name traps), `facing(p, dir) -> i32`, `is_replay() -> i32`, the
  Lua rules each. In `tools/hodlib/wasmcheck.py` HOD_IMPORTS. WASM state events (`state_enter` etc.) are not in this
  build.

# v0.24 amendments: store version guard (user, 2026-11-30; design `MOD_SAVE_DATA_DESIGN.md` §3.4; overrides v0.22)
An older version of a mod never overwrites a store that a newer version of the mod wrote. Replaces v0.22 E's last
pattern ("don't write when `version()` is higher") and v0.22 proxy half item 6 (`mod_version` written as 0).
- **Input:** each behaviour mod's `behaviour.txt` gains `mod_version <n>` (the `.hodmod` `version`, 1-1,000,000; once,
  after `api`; a malformed one is refused like the other lines). The Mod Loader writes it only when the placed proxy
  carries the new mark `hodstores 2` (kept beside `hodstores 1`). R = that value, 0 without the line.
- **Stamp:** every store write sets the header's `mod_version` (v0.22 C) to R. On load, S = the header's
  `mod_version` of the file used (`store.json` or `.bak`); missing or 0 (stores from before the stamp) is 0; not an
  integer 0-1,000,000: the header is bad (v0.22 C's load order). A `store_from` source's stamp is never compared.
- **Guard, decided once at load:** S > R -> the store is read-only for the whole start. `set` (nil included), `clear`
  and `set_version` return `false, "newer mod version"` (WASM 0); `flush()` returns false. Reads (`ready`, `get`,
  `keys`, `version`, `size`, `status`) stay allowed. Not an error and not fail-closed. S ≤ R: writable, stamped R.
- **Calls:** `status()` gains **`newer_mod`** (WASM 8), shown instead of `ok`/`backup` (a debug store keeps `debug`;
  the debug store has its own stamp and the same rule). New **`hod.store.writable()`** / `store_writable() i`: false
  whenever a write would be refused for any of E's read-only reasons or this one. The `store` event's reason stays
  `"loaded"`.
- **Log:** at load `<mod>: store: written by version <S> of this mod, this is version <R>: store read-only`; at the
  start's first refused write `<mod>: store: write refused (newer mod version)`. Each once per start.
- **Mod Loader:** the store table shows the stamp and "written by a newer version: read-only in game" when it is above
  the installed version; Start's summary names each enabled behaviour mod with such a store (live, or debug with
  `debug_store`) and says to update the mod or Clear its data. Clear and Import are not refused (Clear, after its
  backup, is the way back for a deliberate downgrade; Import keeps the stamp and says so in its confirm).
- **Online:** each machine compares its own store with its own installed version; nothing is sent.
- **The proxy half (built 2026-11-30, HoD proxy session; `bh_store.h`, `bh_store_api.h`, `bh_loader.h`; offline,
  `test_bh_store` 145):** dev builds carry `hodstores 1` and `hodstores 2` (both in the boot line). Settled while
  building: a header `"mod_version": null` is a bad header (not an integer), a missing key is 0; a store that loads
  as `new` or `lost`, or started from a `store_from` copy, has S = 0; a new game save (the folders set aside) starts a
  writable store;
  `clear` and `set_version` return a second value only for this reason (`set` already names every refusal; the other
  read-only reasons keep their v0.22 returns); WASM `store_writable() -> i32` is in wasmcheck's HOD_IMPORTS.

# v0.25: speed and jump modifiers (HoD proxy session, 2026-11-30; decided on Opus; overrides §5.4 where they differ)
`hod.modifier` takes **`stat = "speed"`** and **`stat = "jump"`** (WASM `modifier` stat **7** and **8**; `source`,
`weapon`, `part` refused as for str). Both chains run on a value in **percent of stock**: 100 in, `scale = s`
multiplies, `add = n` adds percent points. Per player, on every machine for every player's copy (each machine runs
every player's module update), so remote copies move the same.
- **speed** = the walk (and the air drift, which reads the same fields). Every module walks with
  `vx = ((body+392 + body+388) * 0.01 + 1) * body+316`; the base game never writes +388/+392. Before each player update
  (a behaviour hub row around 0x82447D40, the module update's call from the entity update 824470B8; game test
  2026-11-30: 0x8244FFF8 is only the input pre-update) the engine writes +388 so that the percent is the chain's
  result (the chain's input is 100 + +388 + +392), and puts the old value back after (unless the game changed it in
  between). Result clamped 0-1000 %. Not scaled: dashes and backdashes, slides, Alucard's bat/mist/wolf, Soma's
  movement souls, knockback (their own constants).
- **jump** = the **take-off velocity** (k = result / 100, clamped 0-4; the height grows about k²), the same quantity
  as a host character's `move.jump_velocity`, and the two multiply. No field is shared, but every module's ground jump
  enter copies its state object's +28 into vy (body+340) and its air (double) jump enter the state object's +36 (one
  site each in all 12 modules). After each update, when vy equals the current state object's +28 or +36 (exactly, or
  plus the one gravity step of an integrator that ran after the enter), differs from the vy before the update, and the
  update entered a state (+572 changed or its time +568 went back), vy
  becomes k times that value (and y is moved by what the unscaled step already did). Not scaled: knockback, soul
  impulses, jump kicks and anything else that loads other constants; a jump taken in water may be missed (the
  integrator's water factor), to check in game.
- **gravity** stays a later stat (ctrl+708, one offset in all modules, but it changes air time and the fall too).
- Checks owed (game): S1 walk x per frame doubles with `scale = 2` (Simon, then Soma, Alucard, Charlotte, Julius,
  Shanoa, Axe Armor, a Simon host seat), air drift too, backdash not; S3 water and slopes; J1 Simon `scale = 1.25`:
  the log line `jump of player N (state 11, +28)`, peak about 1.56x; the double jump (`+36`) too; a hit in the air
  unchanged; O1 a remote copy's walk matches.

# v0.26: attack speed and host motion speed (HoD proxy session, 2026-11-30; design `docs/research/ATTACK_SPEED_RE.md` §5; decided on Opus)
- **`hod.modifier{stat = "attack_speed"}`** (WASM stat **9**): the chain on percent of stock like speed/jump (100
  in; `scale = 1.5` or `add = 50` is 1.5x), k = result / 100 clamped **0.5-2.0** (faster skips 1-tick hit frames,
  RE §6). Per player, on every machine for every player's copy. Applied only while the player **attacks**: the
  attack kind ctrl+608 is 0-5 (6 = none) or the busy byte ctrl+597 is set (one test for all 12 modules and host
  characters; RE C6 checks it per character). Three exe hooks, so base, DLC and host characters alike:
  - **A1 body:** after `82449C30` (which rewrites the body sprite's rate +32 every draw) the rate times k, if above 0
    (a frozen 0 stays). The body hit and hurt boxes and the motion's end follow.
  - **A2 weapon:** during `824699B8` of a weapon whose owner (weapon +0x2C) has k ≠ 1, its single `823D31C8` call runs
    with the weapon sprite's rate times k, put back after. The swing picture, its hit clips and the busy hold follow.
  - **A3 seconds:** before each player update ctrl+568 (time in state) gets (k − 1) × the frame's dt more, so states
    that time a spawn by it (Simon's state 53 at 0.1 s) come k× sooner. Cooldowns (ctrl+484, +504..524) and the exe's
    attack timer entity+2500 (A4) are not scaled.
  - `p.attack_speed` (a read of k) and a `cooldowns` option: not in this build.
- **Host motion `speed` (replaces H5-14's "accepted, not applied" for `speed`):** a named motion's `speed` (above 0
  to 8) is written to ctrl+12 (the motion's rate, ctrl entry 226, which A1's 82449C30 copies to the body sprite)
  whenever the engine writes that motion: a script state's enter (`motion`), a remote copy's display from the state
  record, and `hod.play_motion`; a motion that is not a named one gets 1.0, as every native enter writes. attack_speed
  multiplies on top while attacking. A remapped native motion played by a native state keeps 1.0 (the native enter
  writes it). `loop` stays the art's own (one log line).
- Game checks owed: ATTACK_SPEED_RE.md §7 C1-C7, plus H1: a host motion with `speed: 2` plays in half the frames.

---

# v0.27: item events `item_use` and `pickup` (HoD proxy session, 2026-11-30; design `docs/research/ITEM_EVENTS_RE.md` §5; decided on Opus; overrides §5.1 where they differ)
- **Events** (blocking, v0.7 list; Lua and WASM):
  - `item_use(player, kind, index, how)`: the owner's game applies a consumable (hook 8245B100 before). Only item type
    13, never index 62 (the `cast` hook sees it as (spell, 2)), local and able players (char vt+156 / vt+168).
    `how` = `"button"` (the item button, the player's own update, owner wait class) or `"pickup"` (an instant field
    pickup, the message drain).
  - `pickup(player, kind, index, x, y, src)`: before the owner's game gives a message-260 item (82460F40 before; only
    when player +4 == 8245CCE8(), so replays on other machines don't fire). **x, y are the player's position in this
    build** (no generic object position is known yet); `src` is the source object's handle when the engine knows it
    (players, enemies, actors, shots), else nil.
  - `kind` is the **item type** (new table **`hod.item_kinds`**: money 1, hearts 2, weapon 3, armor 4, subweapon 5,
    soul 6, darkmagic 7, spell 8, glyph 9, spirit 10, beast 11, martial 12, consumable 13, special 14), not a cast
    kind. `index` = item id - the type's first id (the decoder table at 0x821D4878, as 823C8BE8).
- **Answers:** `"native"` / `"handled"` / `"refuse"`; the first non-native answer in chain order decides. As RE §5.3:
  - item_use refuse: 8245B100 skipped (nothing applied, nothing consumed). handled: skipped, then the game's own
    consume (button only: the save count byte and slot-14 word, equipment +76 and `8245A7D0(eq, 14)` at 0,
    `82459188(inventory, item, 1)`) and feedback (voice 183, the use motion char vt+1120(index) via 82453960) by game
    calls; not 824490C8.
  - pickup refuse: 82460F40 skipped (no give, popup or found bit). handled: 82460F40 runs with its give skipped on
    that thread (hooks on 8245B100 and 82459050 answer 0; a thread-id table, no thread_local), so the popup and found
    bit stay; money and non-instant consumable 22 skip 82460F40 entirely. An instant item handled at `pickup` never
    reaches `item_use`.
- **`hod.on` options for both:** `result =` (the answer of a run that returns no valid answer; default `"native"`) and
  `miss =` (a handler that can't run: busy lock, error; default = `result`), both at load only when not native. A miss
  applies only to an item its filter's kind and index match (player / how are not checked for a miss). Filter keys:
  `kind` (1-15 or a name), `index`, `player` (handle or true), `how` (item_use only). No claim table (no replay, RE
  §5.4).
- **Added item rows:** behaviour.txt line **`item <type 1-15> <index 0-65535>`** (the Mod Loader writes one per
  consumable `item_slots` row the mod adds; not written yet). Such a row answers `"refuse"` in both events unless a
  registration **of its own mod** answered (a run's answer, or a non-native miss): its useset data never runs natively
  without the script. Registered before the scripts run and kept if the mod fails (fail closed). Two mods with one item
  row refuse the second.
- **WASM:** `item_use` `i(iiii)` (how: **1 button, 2 pickup**), `pickup` `i(iiiFFi)` (src a WASM handle, 0 = nil);
  the i32 answer 0 native, 1 handled, 2 refuse; anything else is no answer.
- **Hooks installed** only when a mod has `item` lines or its Lua / WASM names `item_use` or `pickup` (the strike
  hooks' plain search). The hub then has 63 of its 64 functions.
- Game checks owed: RE §6 (1, 3, 5, 8, 10) with the Jump Boots (`make_hodmods --jump-boots`).

---

# v0.28 amendments: level and menu kinds (2026-11-30, plan `COMPILED_MODS_TO_LUA_PLAN.md` §2-§3, §6, §8-§9; decided on Opus; overrides earlier text where they differ)

Compiled mod code leaves the HoD proxy (user, 2026-11-30: everything not in base HoD goes in Lua/WASM). Paths a script
can never run on (hot, off-thread, inside a game lock, or a return value that must answer at once) get **kinds**.
A kind is a table that a mod's markup fills and the engine applies natively. Kinds are generic: they name game
concepts (a cell shape, a gimmick tag, a menu slot), never a mod. Enhanced Level Editor Features (mod
`collision-shapes`) becomes an ordinary behaviour mod built from them. Build order, owners and tests are in the
plan's §4 (K0-K11).

## A. `.hodmod` `behaviour` block

New optional keys. A mod with kinds and no `scripts` is valid, so `scripts` becomes 0-16.

| Key | Rule |
| --- | --- |
| `collision_shapes` | ≤64 shapes `{id, name?, kind, rects \| mask, water?, default_code?}`. `id` matches `^[a-z0-9][a-z0-9-]{0,39}$` and is unique in the mod. `kind` is `solid` \| `platform` \| `hazard` \| `hazard-platform` (`walls` from v1b). The body is either `rects` (1-16 `[x0, y0, x1, y1]` in the 16×16 cell, ends exclusive) or `mask` (16 strings of 16 `#`/`.`), never both. `water` is a bool, only with `solid`/`platform`. `default_code` (0x11-0x1F) is only for legacy levels (§C). `slopes` is reserved for v3 and refused before it. The body rules depend on the stage (§E) |
| `gimmick_tags` | ≤32 rows `{gimmick, tag, draw?, activation?, prompt_text?}`. `gimmick` is `"warpMirror"` (v1 only). `tag` is 4 printable ASCII characters, read as word 3 of the gimmick's params (big-endian; the game never reads that word), not all zero. `draw` is a bool (default true). `activation` is `"prompt"` (default) or `"touch"` (a touch mirror warps from its first end only). `prompt_text` is a u32 game text id (group << 16 \| line), checked against the text tables the start will load |
| `menu_icons` | ≤5 rows `{slot, characters, frame, dim_frame}`. `slot` is `"enchanted"` (v1 only). `characters` is 1-5 character numbers (2, 12-15; 1 Soma refused). `frame` / `dim_frame` name an overlay output, which the loader resolves to frame numbers in `data/opd/menu/p_ui_equip0.opd` |

## B. Collision shapes: what the engine answers

These rules apply at a point (x, y) of a cell whose code the current stage allocates to a shape. "Run" is the
contiguous body pixels through the point: vertically for floor and ceiling, horizontally for walls.

| Kind | Floor probe `823C2D80` | Ceiling `823C29C8` | Walls `823C2468` / `823C2720` | Stock class |
| --- | --- | --- | --- | --- |
| `solid` | on a body pixel `step = run_top - 1 - y` (the climb goes on), else return `acc`; `pass` ignored | body: `step = run_bottom - y`, else `acc` | body: left `run_right - x`, right `run_left - 1 - x`, else 0 | 0x03 |
| `platform` | as `solid`, but `pass` (dropping down) returns `acc` | passes | passes | 0x01/0x21/0x31 |
| `hazard` | passes | passes | passes; entering the body hurts | 0x04 |
| `hazard-platform` | as `platform`; entering from the side or below hurts | passes | passes | 0x05 |
| `walls` (v1b) | passes | as `solid` | as `solid` | 0x02 |

- Wall probes also count the rows 4 and 8 px above the point. Such a row counts where it lands on a body pixel of
  any allocated shape with walls, using that shape's horizontal run (today's six-block rule).
- The cell read `823C31D8` never shows a custom code. Every other caller gets a stock code **per point**, derived
  by the engine from the body's column profile and the kind (the plan's §8.4 table; E empty, F full, T rows 0-7,
  B rows 8-15). Mods never write stand-ins. The `solid` column is exactly the six blocks' tested `cell_standin`:
  E → 0x00, F → 0x03, T → 0x03 in all rows, B → 0x33 at rows ≥ 8 and 0x00 above. The water, platform and hazard
  columns use the game-tested codes 0x08/0x0B/0x09/0x29/0x39/0x3B/0x21/0x31/0x05/0x04. `hazard-platform` with a B
  column is refused (there is no stock hazard ledge at row 8).
- Per shape, the engine builds `mode`, `top`, `bottom`, `left`, `right` and `standin` tables (256 entries each)
  once at boot. A call costs a fixed number of table loads, whatever the shape, with no lock, atomic,
  allocation or script. The proxy derives the tables itself. The loader's `kinds.py` derives them too, to
  validate and to draw them, and both must agree byte for byte on a shared vector file.
- With no custom code the ports equal the game (the boot self-check is unchanged).

## C. Collision shapes: identity, codes, stages

- A shape is `<mod UUID>/<shape id>` (as item slots are). Shapes of different mods never conflict.
- **Codes are allocated per room** (plan §8.8; confirmed by the user 2026-11-30). The cell's low byte is the code and its high byte the room number. The
  Level Editor gives each custom shape a room uses a code in **0x11-0x1F**, plus 0x10 if the stage scan K1a clears
  it: 15 (or 16) shapes per room, at most 255 distinct shapes per stage. Without the engine, 0x1x reads like 0x0x.
  A cell whose room changes in the editor is remapped into its new room's codes.
- The project (`LEVEL_FORMAT` 9) and the `.hodchapter` (format bump) carry, per stage,
  `collision_shapes: [{room, code, mod, shape}]` (room 0-255). The loader resolves the entries. A shape that no enabled mod defines
  refuses the start.
- The proxy keeps one immutable code table per stage of the start's chapters: `room_row[256]` plus `slot[row][256]`,
  read with the room byte the cell read already loads (two byte loads, fixed cost). The code looked up is the one
  the cell read returns (the override-layer byte when non-zero, else the main low byte), as today; the room always
  comes from the main cell. The loader materialises each room's row: its own entries plus the stage's defaults
  for codes it doesn't use; `room_row = 0` is a stock-only room. The wall probes' extra rows use their own cell's
  room. At the stage enter (`82479490`) it publishes the
  table for that stage's name (read from stage manager `0x8291D9C8`: index +0x0C, list +0xCC,
  entry +0x10). Stages without a table, base stages included, stay stock. K2 must confirm that no collision call of
  the new stage runs before the enter; if one does, the table is keyed by the stage pointer instead. The loader
  refuses two stages with the same name in one start.
- **Legacy levels** use codes 0x11-0x16 and have no table. They get the `default_code`s of the mod their chapter
  needs, in a default row that applies in every room: ELEF's six shapes declare 0x11-0x16. Two enabled mods with the
  same `default_code` refuse the start.
- More than 16 per room: a per-cell side grid is staged for later (plan §8.8 b). Codes outside 0x1x stay staged, only
  with RE proof of each code's fallback (0x40-0xFF are slopes, 0x2x/0x3x half cells and platforms).

## D. Gimmick tags and menu icons

- `gimmick_tags` (warpMirror): with `draw = false` the mirror is not drawn. With `activation = "touch"`, the warp
  starts when the game would show the prompt for the first end, and no prompt is shown; the game's own checks still
  run. `prompt_text` replaces the text id of the mirror's prompt only (the prompt constructor's `r4 = 0x000C001A`,
  `r5 = 267`, sender a tagged mirror). Untagged mirrors and other prompts don't change. The tags HIDE, AUTO
  and DOOR are not built into the engine: ELEF declares them.
- `menu_icons`: the slot's icon frame for those characters, drawn while the column draws (today's card icon).
- Both run as hub rows. The loader names the engine features `gimmick-tags` / `menu-icons` in `HOD_FEATURES` when
  their merged table has rows. No `.hodmod` names them.

## E. Stages of `collision_shapes`

| Stage | Allowed bodies and kinds | Engine work |
| --- | --- | --- |
| v1 | Every column E/F/T/B, in 8-px column groups (unions of the four quarters), not empty and not the full cell. Kinds `solid`, `platform`, `hazard`, `hazard-platform`, plus `water` | the tables only |
| v1b | The same profiles at 1-px column resolution (runs at least 4 px wide, confirmed in game), and kind `walls` (its stand-in column is added before it opens) | none: validation opens after game checks |
| v2 | Free run tops and bottoms per column, several runs per column | RE of the callers that classify cells themselves (`82454AA8`, `82456150`, enemy edge checks), then a shape-aware answer for them |
| v3 | Slopes at the game's gradients (1, 1/2, 1/4; never steeper than 45°), alone or beside v1 columns in one cell. A segment must lie on a stock slope line | a per-pixel "answer as stock code" mode in the probes; the stand-in is that slope code |

## F. Loading, merging, fail-closed

- The loader validates every kind and writes the merged tables to `HOD_FEATURE_DATA\kinds\`
  (`collision_shapes.txt` holds the definitions of the shapes the start uses plus the per-stage code tables;
  `gimmick_tags.txt`, `menu_icons.txt`). Identical tag or icon rows from two mods are allowed. Different rows for
  the same (gimmick, tag) or (slot, character) refuse the start, naming both mods.
- The proxy reads `collision_shapes.txt` in its collision boot, before the self-check and the patch. It reads the
  other two in their rows' boot check. Kind files are read whether or not `HOD_BEHAVIOUR` lists any mod.
  `collision_shapes` is on only when its file has rows (`HOD_COLLSHAPES` is not set). A bad file turns that kind
  off with one log line, which the Mod Loader reports.
- A proxy build that runs kinds carries the mark **`hodkinds 1`**. Without it, a start with kinds is refused
  ("update the HoD proxy").
- **Kinds are fixed for the start.** Scripts never change them, and a mod that fails closed keeps its kinds: level
  and menu contracts must not change mid-stage. This is an exception to §2's "undo everything the mod owns", for
  kinds only.
- **Compatibility (one release):** for old loaders the proxy keeps honouring `HOD_COLLSHAPES=1` and
  `HOD_FEATURES=hidden-warp`, with the six codes and three tags as test defaults. The release after removes this.
  `needs_hodmods: ["hidden-warp"]` stays an alias of `collision-shapes`. A manifest that still names
  `features: collision-shapes / hidden-warp` is translated by the loader to the legacy tables, with a warning, for
  one release. `SHARE_PACK_VERSION` is bumped only when a share pack carries a level with a shape table.

## G. Events, debug, online

- No new events. A `mirror_warp` notification is deferred: it would need a new hook on the mirror's step.
- `hod.debug`'s cell view shows a custom cell's mod, shape id, body/open state and stand-in. The Mod Loader's debug
  mode lists the merged kind tables.
- Online: there is no mod-matching rule (user 2026-11-23). Each machine moves its own player on its own collision,
  as today. The needs check refuses a chapter that needs a mod the machine lacks.
- Game checks owed: G1-G7 (plan §4.1).

# v0.29: host motion end, motion loop, held rules, double-jump scale (HoD proxy session, 2026-11-30; decided on Opus; overrides H5-5, H5-14, H5-15 and v0.25 where they differ)

Game tests (runner 4/5) found: a non-looping named motion re-ran the script's `exit`/`enter` every frame (the host
Nathan's Tackle stuck; diagnosis `h5_named_motion_loop_diagnosis.md`), no held whip spin (`host_nathan_body_diagnosis.md`
§B), and the double jump not scaled by `jump`.

- **H5-5 (amended) vt[2] is also the motion end.** The game's draw calls ctrl entry 98 every frame while ctrl+4 (u8,
  "motion ended", entry 97) is set, and entry 98 calls the current state object's vt[2]. The exit thunk runs the
  script's `exit(p, nil)` only inside the update thunk's own TryHurt call (the player is marked with that thread's id
  under the guest half's lock; no thread_local). Any other vt[2] call is a motion end. A busy enter is retried; the
  update thunk never re-enters after an exit. A script state entered over a script state the after-update never saw
  left (A -> B, or A -> A through the game's own change) runs A's `exit(p, B)` first, from the enter thunk.
- **`motion_end(p)` (new, optional, Lua):** a `hod.state{...}` key. Runs on this machine's player at a motion end in
  that state, once per (state, ctrl+584) until ctrl+4 clears again (a new enter re-arms it too). `hod.set_state` and
  `hod.play_motion` are allowed in it (it runs as an update). WASM states have no motion_end in this version.
- **H5-14/H5-15 (amended) `loop`:** `"loop": true` writes word 1 = 2 (the motion loops; the value Dana's Nathan uses for
  191/192), `false` writes 0 (plays once; the motion end follows). A new motion without `loop` gets 0; a remap without
  `loop` keeps its word 1. The "follows the art's own animation" log line is gone.
- **`held` rules (new; the characters entry's `"held"`):** `[{"state": n, "release": n, "swing": motion id, "motion":
  a named motion or a native motion id, "button": a native_off group that suppresses pressed bits}]`, at most 4, one
  per state; `state`/`release` native states of the template (not a script slot, not death, not equal). The guest half
  points the seat clone's setState word (ctrl vtable entry 86; both templates' stock code checked word for word) at a
  thunk. On this machine's player, in `state`, with the button's bits held (the input object's word 0): the state's
  own `setState(release)` is refused while the motion is `swing` (then `motion` starts, with its `speed`) or `motion`;
  the attack phase ctrl+612 = 2. Before each update, in `state` playing `motion` with no next state: held keeps phase
  2, let go requests `release` (arg 0) with phase 3. Anything else calls the stock function. This re-makes Dana's
  336-byte `.nathan` hold-to-spin as data: host Nathan's spin is `{"state": 23, "release": 1, "swing": 187, "motion":
  "whip_spin", "button": "whip"}` and `{"state": 24, "release": 8, "swing": 188, "motion": "whip_spin_crouch",
  "button": "whip"}` with motions.json `whip_spin` / `whip_spin_crouch` remapping 191/192 with `"loop": true`. The
  Mod Loader must accept and pass the `held` key.
- **v0.25 (amended) jump:** a state object field a take-off came from (+28 or +36) holds k x its value during each later
  module update in that state (put back after, before the take-off check), since the state's own update may load it
  into vy again: Simon's air jump does every update while jump is held and its time is under +24 (exe 835B970C), which
  left the double jump nearly unscaled. The take-off log line is rate-limited per field (+28, +36) now.

# Familiars G1, G2, G9: body sprites, draw placement, `character` (HoD proxy session, 2026-12-01; plan `FAMILIARS_BEHAVIOUR_PLAN.md` §2; decided on Opus; built)

- **G1 `hod.body_sprite(p)` -> sprite or nil.** The value is p's owner slot + 1000: its player number offline; online, where
  the game numbers players from 32, 32-39 give 1008-1015 (`owner_of_number`, 2026-12-04). The same for every
  mod; it means whoever holds that slot when the draw is made. `hod.draw`, `hod.draw_quads`, `hod.frame_rect` and
  `hod.sprite_ready` take it like a `hod.sprite` value. The proxy draws it on a scratch copy of that player's body
  sprite instance (player +0x2C) with its own resource (+12), with no resource swap. Frames are 0..65535: the game's
  sprite draw already refuses a frame past the resource's count (823D1660 reads the count at resource +0x38 before
  823D2648 indexes anything), so a wrong frame draws nothing. `sprite_ready` is true while that player's last update
  saw a body sprite. `frame_rect` is learned from this machine's unscaled draws of that body (frames 0-1023), and is
  forgotten when the body's resource changes or the stage ends. Not a player handle: raises; stale: nil. A mod that
  names `body_sprite` (Lua source, or the WASM import) gets the owner-draw hook and its lists published with no
  `hod.sprite` file. WASM: `body_sprite(p) -> i32` (0: stale).
- **G1 `p.body.frame`** (and `hod.get(p, "body.frame")`, WASM `get_num(p, "body.frame")`): body sprite +86 (s16), the
  frame the game drew it with last, the same number the `anim` event gives; nil right after a restart (-1). `p.body`
  is a new table `{frame = n}` on each read, nil when the frame can't be read.
- **G1 global `tick`:** checked offline (test_bh_game `test_body_art`). A `tick` handler with p == nil runs once per
  1/60 s of frame time (1 a frame at 60 fps, 2 at 30, at most 4), from the first player update of each frame; the
  global `frame` runs once a frame. With no player updating (menus) neither runs.
- **G2 `depth` and `list`** on `hod.draw` and `hod.draw_quads` (they raised before). `depth` -1e6..1e6: the draw's
  sprite depth (+0x60) is the larger of `depth` and the body's own (never below the player's layer base, as the
  compiled familiars' `max`). `list` 0-6: the render list (+0x78) becomes `list` only where the body's own is lower
  (the compiled familiars' list 5 rule). Lists 7-10 are refused because 823D2648 flips the mirror bit on them. Left
  out, both stay the body's own (as before). `layer` since v0.47: an exact list, see that section (`palette`: since the "DSS step 6 gap" section). WASM: `draw_placed(the draw's
  arguments, f64 depth, i32 list)` and `draw_quads_placed(the draw_quads' arguments, f64 depth, i32 list)` (NaN / -1:
  the body's own); `draw` and `draw_quads` are unchanged.
- **G9 `p.character`** (`hod.get`, WASM `get_num`): the character id the game runs the player as, read from its
  module's id function (ctrl vtable entry 144, `li r3,N; blr`), host seats included (their clone's own id). The engine
  already used this field for claim scoping; now it is a player field. nil when the function has another shape.

# Familiars G3, G5, G11: enemy boxes, owned copies, strike targets (HoD proxy session, 2026-12-01; plan `FAMILIARS_BEHAVIOUR_PLAN.md` §2; decided on Opus; built)

- **G3 `hod.enemy_boxes{x, y, hw, hh [, enemy = e]}` -> array.** Up to 64 tables `{enemy, x0, y0, x1, y1, kind, guard,
  part}`, nearest (x, y) first: the enemy hurt shapes the game registered (823C4C40, inside the collision lock) in the
  last 100 ms whose bounds meet `[x - hw, x + hw] x [y - hh, y + hh]`; with `enemy`, every fresh box of that enemy
  wherever it is (x, y still order them). Records with flag 0x8 and not 0x2, from an enemy object (flag 4, not 0x1A),
  as the compiled familiars cache; a dead enemy (+0x17) is left out when asked. `kind` "rect" | "circle" | "quad" (the
  shape's +4; the bounds as the compiled `hurt_bounds`, now `gc::shape_bounds` in `bh_gamefacts.h`, which familiars.h
  uses too); `guard` the record's 0x10 bit (no damage there); `part` 1-255, one number per (registration call site,
  flags) this session (0 once 255 pairs are known), so one body part keeps its number from frame to frame. A part whose
  centre moved less than 8 px since its last registration updates its record (512 records, then the oldest goes).
  x, y within ±1e7, hw, hh 0-4096; an unknown field, a non-enemy `enemy` raise; a stale `enemy` gives an empty array.
  No guard or immunity policy in the engine: the mod decides (the compiled "a guarding box only when the enemy has no
  other" and its 8 s immune list are Lua over these boxes). Cost: 32 + 16 a box. WASM: `enemy_boxes(f64 x, y, hw, hh,
  i32 enemy (0 any), f64* dst, i32 max <= 64) -> i32 count`, 8 f64 a box: the enemy handle, x0, y0, x1, y1, kind 1-3,
  guard 1/0, part (max 65 or more traps).
- **G5 `hod.owned(p, item)` or `hod.owned(p, kind, index)` -> count or nil.** The save inventory byte >> 4 of the item
  (one byte an item id below 0x208B at game + 0x1018 + 0x3E8, the game's own count 82224B48). `item` an item id 1-8330;
  `kind` 1-15 or a name of `hod.item_kinds` with its index (the id decoder's bounds at 821D4878). p must be this
  machine's player (`is_local`); nil for a remote player (the save is not here), an item that does not exist, or before
  the game object is made (82223348's function-static 82933588, read without a call: a plain read anywhere). WASM:
  `owned(p, kind, index) -> i32` (kind -1: index is the item id; -1 nil; a bad kind or index traps).
- **G11 `target = e` and `min_y = n` on `hod.strike`.** A strike with a target is made as before but not submitted;
  each prepare (the strike thunk, inside the collision lock) looks for the target's nearest fresh G3 box that meets
  the point (x, y) grown by hw, hh, the box's top clipped at `min_y` (a box wholly above it is skipped; a guarding box
  only when the enemy has no fresh box that does not guard). Found: the strike is re-centred on the box's aim point (a
  rect: (x, y) clamped into the box, 8 px in from its edges where it is wide enough; a circle or quad: its centre, y
  clamped into the clipped box) and submitted. Not found, or the target dead: it waits, up to its `life` (0.12 s by
  default), as the compiled `thunk_prepare`. `target` must be an enemy (raises otherwise); a stale one makes no strike
  (nil). `min_y` (±1e7) needs a target; `target` with `regions` raises. Kept in the collider at +0x19C (the target's
  game handle) and +0x1B0 (min_y). WASM: `strike_target(the strike's arguments without regions, i32 enemy, f64 min_y
  (-inf none)) -> i32 handle`; `strike` is unchanged.
- **Hooks:** the box table rides the existing 823C4C40 order-95 handler (no game call: the bounds are read from the
  shape). It is installed for a Lua source that names `enemy_boxes`, or names both `strike` and `target`, and for the
  WASM imports `enemy_boxes` / `strike_target`; with it, the collision lock (order 90) too.

# v0.30: module templates and named field writes (audit A2, 2026-12-01; `PROXY_GENERIC_AUDIT_2026-11-30.md` §2.2; decided on Opus; built 2026-12-01, see I; overrides part F's options, the E2 Bat sync, `kEnemyTemplates` and part D2's end code where they differ)

One generic mechanism replaces the compiled CotM enemy options. Base-game facts about DLC enemy and shot modules
become **template data**, which a generator turns into a table, like the character host's (`gen_charhost.py` ->
`charhost_templates.h`). A mod's own numbers become **named field writes** in its markup. The proxy keeps no
mod-specific numbers: the Skeleton Bomber's sensors and Cerberus's layers move into the CotM mod's markup.

Removed from the proxy: the options `poison_touch`, `floor_walker`, `no_collision_dying`, `hide_layers`, `no_corpses`;
`behaviour_bat_sync`; the `legion_body` / `zombie_soul` end code in `behaviour_shot_think`; the hard-coded template
checks in `enemy_option_parse` / `enemy_options_check` / the shot ops; `kEnemyTemplates`. Kept as generic options:
`template`, `bank`, `own_shots_only` (now "needs an enemy template", any one).

## A. Template files (base-game facts)

`tools/enemyhost/templates/<name>.json`, one per DLC module class, schema `hod-enemy-template/1`. Two **base
catalogues** hold the base-class fields every module object of that kind has: `enemy.json` and `shot.json` (`"kind":
"base_enemy"` / `"base_shot"`). They are not templates a declaration can name.

```json
{"schema": "hod-enemy-template/1", "name": "bat", "kind": "enemy",
 "module": {"file": "dllFCbat.dll", "package": 0},
 "sources": ["tools/cotmmodule/src/sbomb_module.cpp", "cotm_common.h GiveGravity, BatSpriteSync"],
 "think": "0x117E8", "hit_flag": "0x44D2", "alloc": "0x314A4",
 "pointers": {"sprite": "0x2B8"},
 "fields": {"floor_probe": ["u8[4]", "0x268"], "sensor_x": ["f32", "0x23C"], "sensor_y": ["f32", "0x240"],
            "body_top": ["f32", "0x244"], "body_left": ["f32", "0x248"], "body_right": ["f32", "0x24C"],
            "floor_sensor": ["f32", "0x250"], "body_bottom": ["f32", "0x254"],
            "collision_mask": ["u32", "0x44A0"], "collision_mask2": ["u32", "0x44A4"],
            "sprite.ground": ["u8", "sprite+0x66"], "sprite.pos": ["u8[8]", "sprite+0x40"],
            "sprite.drawn_pos": ["u8[8]", "sprite+0xC4"]},
 "lines": ["after_think sprite.drawn_pos copy sprite.pos"]}
```

- `kind`: `enemy` (think = vtable s7) or `shot` (think = the update, s9). `think` is the rva from the clone's image
  base; a declaration's template **matches** when its clone's own think is there (today's `tmpl_ok`). The generator
  also reads 8 code words at `think` from the recompiled module image and stores them; the engine checks them in the
  clone once, when its vtable copy is made (a mismatch: no match, logged once, as today).
- `hit_flag`, `alloc`, `end_now` (a vtable slot number), `pointers` (name -> object offset of a guest pointer): optional.
- `fields`: name -> `[type, at]`. Types `u8 i8 u16 i16 u32 i32 f32`, or `T[n]` (n 2-8) for a run of n elements.
  `at` is `"0x…"` (object offset) or `"<pointer>+0x…"`. Big-endian, as every guest write.
- `arrays`: name -> `{"pointer": p, "count": n <= 64, "stride": "0x…", "fields": {name: [type, "0x…"]}}`: a table of
  structs behind a pointer, named `<array>[i].<field>`.
- `recipes` (shot templates): `"end"` / `"die"` -> `{"repeat": "once" | "each_think", "lines": [...]}` (part F).
- `lines`: the template's own field lines (the grammar of B without the enemy id), applied to every declaration of that
  template, before the mod's lines at the same moment. They are the template's own behaviour, so no mod writes them.
- Names: `[a-z][a-z0-9_]*`, at most one `.` part (`sprite.pos`), 31 chars at most. A template's field name may not
  repeat a base catalogue's or an engine field name of its kind (enemies: `on_floor`, `wall_left`, `hp`, ...; the
  generator refuses). The shot S2 names `state`, `wall_left`, `wall_right` are the exception: their engine cases are
  deleted and the catalogue fields take the names over (D).

The CotM set (the generator checks names and offsets against the RE notes: the names are not a fixed list):

| File | Content |
| --- | --- |
| `enemy.json` | `attributes u32 0x1DC`, `collision_on u8 0x229` |
| `shot.json` | `vel_x f32 0x64`, `vel_y f32 0x68`, `wall_left i32 0x23C`, `wall_right i32 0x240` |
| `bat.json` | as above (think 0x117E8, hit flag 0x44D2, alloc 0x314A4) |
| `legion.json` | think 0x12548, alloc 0x31564, pointer `layers 0x2C8`, array `layer` (31, stride 0x84, `shown u8 0x29`), `corpse_mask u32 0x44C4` |
| `legion_body.json` | shot, update 0x11D40, `state i32 0x324`; recipes `end` once `[vel_x set 0, vel_y set 0, state set 4]`, `die` once `[vel_x set 0, vel_y set 0, state set 2]` |
| `zombie_soul.json` | shot, update 0x11D38, `end_now 16`, `state i32 0x318`, `timer f32 0x320`, `facing f32 0x324`, `limit f32 0x32C`; recipe `end` each_think `[vel_x set 0, vel_y set 0, timer copy limit 1]` |

**Generator:** `tools/hodproxy/gen_enemy_templates.py [--check]` (the proxy writer's; `--check` in `run_all`) writes:

1. `behaviour/bh_enemy_templates.h`: plain tables, no code. `EnemyTemplateGen {name, kind, think, words[8], hit_flag,
   alloc, end_now, first_field, nfields, first_line, nlines, recipe_end, recipe_die}` (at most 16 templates),
   `EnemyFieldGen {name, type, count, pointer (-1 none), at, array (-1 none), stride, array_count}` (at most 64 a
   template, base fields included once in their own rows), and the parsed template lines and recipes as
   `FieldLineGen` records (C), so the proxy parses nothing at boot for them.
2. `tools/enemyhost/catalogue.json` (committed, generated): what the Mod Loader validates against.

```json
{"schema": "hod-enemy-catalogue/1", "generated": "<sha256 of the template files>",
 "moments": ["setup", "activate", "died", "death_start", "death_beside", "after_think"],
 "ops": ["set", "or", "clear", "copy"],
 "max_lines": 32,
 "bases": {"enemy": {"attributes": {"type": "u32", "count": 1}, "collision_on": {"type": "u8", "count": 1}},
           "shot": {"vel_x": {"type": "f32", "count": 1}, "...": {}}},
 "templates": {"bat": {"kind": "enemy", "fields": {"floor_probe": {"type": "u8", "count": 4}, "...": {}},
                       "recipes": [], "end_now": false},
               "legion": {"kind": "enemy", "fields": {"layer.shown": {"type": "u8", "count": 1, "array": 31},
                                                     "corpse_mask": {"type": "u32", "count": 1}}},
               "zombie_soul": {"kind": "shot", "fields": {"...": {}}, "recipes": ["end"], "end_now": true}}}
```

No offsets are in the catalogue: the Mod Loader needs only names, types, counts, array sizes, kinds and recipes.

## B. Field lines (the mod's declaration)

Markup: `behaviour.enemies[i].fields`, a list of strings, at most 32 an enemy, each the tail of one line. The start
build writes them after the enemy's `enemy` and `option` lines as

```
field <enemy id> <moment>[:before|:after] <name> <op> [<value>]
```

- **Names:** a field of the base enemy catalogue, or of the declaration's `template` (so a template field needs
  `option template`). `name` is a scalar (`collision_mask`), one element (`floor_probe[2]`), a whole run
  (`floor_probe`), an array element (`layer[0].shown`) or an array range (`layer[1..30].shown`, `a <= b < count`). No
  raw offsets: `behaviourmod.py`'s "never raw pokes" stays true.
- **Ops:** `set v`; `or v` and `clear v` (integer types only: `|= v`, `&= ~v`); `copy <name> [k]` (the source a field
  of the same template or base, same type and count; `k` adds to each element, f32 and integer scalars only; with no
  `k` it is a byte copy, as the Bat sync's). `copy ... k` is refused at `setup` and `activate` (they run twice) and
  outside recipes is otherwise allowed.
- **Values:** an integer (decimal or `0x`, may be negative; must fit the type) or, for `f32`, a number. A run takes
  one value for every element (`[1,1,1,1]`, no spaces) or one value for all. A range applies the op to each element.
  `set`/`or`/`clear` write one element at a time (a `u8[4]` run is four 1-byte writes, as today's `floor_probe`); a
  byte `copy` is one write of the whole run (as `gcopy`). The catalogue names an array field `layer.shown` with
  `"array": 31`; lines write it as `layer[i].shown` / `layer[a..b].shown`.
- **Moments** (the engine runs the lines of one moment in order: the template's `lines` first, then the mod's in
  markup order):

| Moment | When (the code points of today's options) |
| --- | --- |
| `setup` | After the module's own s2, and again at the first think, before the template's think (the s2 thunk is installed only for an enemy with setup lines) |
| `activate` | After the module's own s3, and at the first think after `setup` (the s3 thunk only with activate lines) |
| `died` | Around the module's own s32: before and after (the s32 thunk only with died lines) |
| `death_start` | Once, at the first dying think, before the mod's `dying` event |
| `death_beside` | A dying think with the answer's `template = "beside"` (in the sequence and on each dying frame after it): before and after the template's think, then `own_shots_only` |
| `after_think` | After the mod's think handlers when the declaration is `instead`, or the template's think did not run that frame (death sequences included): today's Bat sync point |

  `:before` / `:after` pick one side of `died` and `death_beside`; with no suffix a line runs on both sides. Other
  moments refuse a suffix.
- **Gating:** a base-catalogue line always runs; a template line only while the template matches. No line runs while
  the mod is off (`behaviour_enemy_mod_off`). A pointer is read at each apply; 0 or an unreadable pointer skips that
  line. Each write is checked for its own bytes by the guarded small-write helpers (not `hubcore::block_ok`, which
  refuses blocks under 4 or over 4096 bytes, so a 1-byte or 0x44A8-byte check through it always fails); a refused write
  skips that line alone. (Found 2026-12-01, df59267: the old `floor_walker` 0x44A8-byte check and the 1-byte
  `no_collision_dying` / `sprite.ground` checks and the hit absorb went through `block_ok`, so they never wrote in the
  game since CotM part F; the field lines do write them, and GC2's old-vs-new reads differ there on purpose.)
- **Where:** only the declared clone's own module object and the pointers its template names; never a base enemy
  object, never a player. Applied natively, lock-free (the lines are fixed after load), with no script and no event.
- **Refusals** (the line and its enemy are refused as an option line's error is today, with the reason logged): an
  unknown name or op, a template field with no template or another template's field, a value out of range or the
  wrong count, a suffix on a moment that takes none, a `copy` across types, more than 32 lines, a field line on a
  `shot` line (shots get recipes and reads only in this version), and the five removed option names (`option X: use
  field lines (spec v0.30)`).

Parsed form (shared by the template lines, the recipes and the mod's lines): `FieldLine {u8 moment, u8 side (both,
before, after), u16 field, u8 first, u8 last (element or array index range), u8 op, u16 src (copy), u8 nvals, f64
vals[8]}`; `apply_fields(obj, decl, moment, side)` is the only code that writes them.

## C. `apply_fields` and the six moments

The per-option code is replaced by one call at each point: `setup_opts` -> `apply_fields(setup)`, `activate_opts` ->
`apply_fields(activate)`, the s32 corpse mask -> `apply_fields(died, before / after)`, the dying `ask` branch ->
`apply_fields(death_start)`, `behaviour_enemy_death_beside` -> `apply_fields(death_beside, before)`, the template's
think, `apply_fields(death_beside, after)`, then `own_shots_only` as now; `behaviour_bat_sync` -> `apply_fields(after_think)`
at the same two call sites with the condition `decl.instead || !template_ran`. The thunk choice in
`behaviour_standin_made` follows from which moments have lines (template lines included) instead of option bits.

## D. Reads: `e.<name>` and `s.<name>` (no new call)

The existing handle fields read every catalogued field of the declaration's template and base: `e.<name>` /
`s.<name>` (Lua, scalar names), `hod.get(e, "<name>")` for any name of B including elements (`"floor_probe[2]"`,
`"layer[0].shown"`), WASM `get_num(h, "<name>")`. `enemy_field_of` / `shot_field_of` try the engine's own names first,
then the template table. Integer types read as integers, f32 as numbers, a whole run reads its first element. nil
when the template does not match, the pointer is 0, the object is gone or the bytes are refused. A name no catalogue
has raises in `hod.get` and is nil as `e.x`, as today.

Old shot field names, for one release (removed at K8 with the other aliases):

| Old | Now |
| --- | --- |
| `s.state` (legion_body +0x324, zombie_soul +0x318) | the templates' own `state` field (same name, same value) |
| `s.wall_left`, `s.wall_right` | the base shot catalogue's fields (same names) |
| `s.dir` (zombie_soul) | template data: `zombie_soul.json` `"signs": {"dir": "facing"}` (a read-only name that reads the sign, 1 or -1, of a catalogued f32; generic, generated like the fields) |
| `s.ends` | unchanged: an engine count (hod.shot_keep's swallowed "end now" calls), not a memory field; it now needs "the template has `end_now`" instead of `ET_ZOMBIE_SOUL` |

`SF_DIR` and the S2 cases in `behaviour_game_shot_field` go; `SF_ENDS` and `SF_LEVEL`/`SF_STRUCK` stay. The base shot
fields read only on a shot whose template matches (as the S2 reads today); the generator checks 0x23C/0x240 against
both shot templates' RE notes before they stay in `shot.json`, else they move into each template.

## E. Shot recipes

`hod.shot_end(s)` runs the template's `end` recipe, `hod.shot_end(s, "die")` its `die` recipe; with no such recipe (or
no match) they return false, as today for other templates. A `once` recipe's lines run at the shot's next think,
before its update; an `each_think` recipe's at that think and every think after it. What the engine does after an end
(only the template's update runs) is unchanged. `hod.shot_keep` needs the template's `end_now` slot (the engine
copies and points that vtable slot at `shot_end_now`, as it does for slot 16 today). Recipe lines use the base shot
catalogue and the template's fields (`vel_x set 0`, `timer copy limit 1`), with the B grammar and no moment.

## F. One-release translation of the old option names (Mod Loader)

The Mod Loader translates an old markup `options` key into field lines and logs `behaviour: <mod> enemy <id>: option
<name> is now field lines (spec v0.30)`; K8 removes the translation. The proxy itself no longer reads the five names.
Exact lines, in this order (the golden test depends on it):

| Old option | Field lines |
| --- | --- |
| `poison_touch` | `setup attributes or 0x4000` |
| `floor_walker [n]` (n default 8) | `setup collision_on set 1`, `setup floor_probe set [1,1,1,1]`, `setup sensor_x set 12`, `setup sensor_y set 0`, `setup body_top set -34`, `setup body_left set -8`, `setup body_right set -14`, `setup floor_sensor set <n>`, `setup collision_mask set 0x24012`, `setup collision_mask2 set 0`, `setup body_bottom set -14`, `setup sprite.ground set 1` |
| `no_collision_dying` | `death_start collision_on set 0` |
| `hide_layers a-b` | `activate layer[0].shown set 1`, `activate layer[a..b].shown set 0`, `death_beside:after layer[0].shown set 1`, `death_beside:after layer[a..b].shown set 0` |
| `no_corpses` | `died corpse_mask or 0x1FF`, `death_beside corpse_mask or 0x1FF` |
| (Bat sync, implicit for `template bat`) | nothing: `bat.json`'s own `lines` |
| (`legion_body` / `zombie_soul` ends, `shot_keep`) | nothing: the templates' recipes and `end_now` |

Option order when several are given: `poison_touch`, `floor_walker`, `no_collision_dying`, `no_corpses`,
`hide_layers`. This is today's write order at every moment (`death_beside`'s after side writes the corpse mask before
the layers). The worst case is 14 lines (all three of poison, walker and collision on one enemy; the CotM kit's
Skeleton Bomber has walker + collision, 13 lines, and no poison: correction 2026-12-01, see below). The old ranges still apply
(`floor_walker` n 0-64, `hide_layers` 1 <= a <= b <= 30); the Mod Loader refuses as before. The catalogue's
`"sides": ["died", "death_beside"]` names the moments that take `:before`/`:after`.

One deliberate difference: with a template that does not match, the base lines (`attributes`, `collision_on`) still
run while the template lines do not; today `floor_walker`'s `collision_on = 1` was skipped with the rest. A mismatch is
already a logged fault (the clone is not the template it names), so no mod depends on it.

## G. Golden test (the proxy writer must pass it before the old code is deleted)

**Record first, from today's code:** a test in `tools/hodproxy/tests/harness` (`test_bh_fields_golden`) drives the current
option functions on fake guest objects and writes `tools/hodproxy/tests/harness/golden/a2_*.txt`: for each moment step, the
ordered list of writes `(object-relative address, size, bytes)` recorded through the write helpers (`gc::wr`, `wrf`,
`hubcore::wr8`, `gcopy`), with a stub template think between `before` and `after` that writes a marker (clears
`corpse_mask`, sets every layer shown) so the after side is visible. The golden files are committed before the
option code is removed.

Fixtures (objects filled with 0xA5, sprite and layer blocks behind their pointers):

1. Bat, `instead`: `poison_touch`, `floor_walker` (8), `no_collision_dying`: s2, first think, two living thinks,
   death start, a 3-frame death sequence (not beside), one dying frame after.
2. Bat, `beside`, `floor_walker 20`: s2, first think, a living think (no sync: the template ran), a beside sequence.
3. Legion, `beside`: `hide_layers 1-30`, `no_corpses`: s3, first think, s32, death start, a 3-frame beside sequence,
   two dying frames after it.
4. Legion: `hide_layers 3-7` only (the range edge).
5. Fixture 1 with the sprite pointer 0 (`sprite.ground` and the sync skipped).
6. Shots: `legion_body` end and die (one think each), `zombie_soul` end over 3 thinks; `s.state`, `s.dir`,
   `s.wall_left`, `s.wall_right` read before and after.

**Pass:** the new code, given the F translation of each fixture's options, writes exactly the recorded list at every
step (same addresses, sizes, bytes, order), and the shot reads give the recorded values. One extra fixture covers the
F difference: fixture 1 with a mismatched think writes only the `attributes` and `collision_on` lines (its expected
file is written by hand). Plus: a template field name that equals an engine name, a template with a bad fingerprint, and
each refusal of B fail as specified; `gen_enemy_templates.py --check` is clean.

Game check: GC2 in the audit (side by side, memory reads of the written fields), only with the user's OK.

## H. Mod-side work (for the coordinator)

- **Mod Loader** (`tools/hodlib/behaviourmod.py`, `hodmods.py`): load `tools/enemyhost/catalogue.json`; validate
  `enemies[i].fields` against it (B: names, ops, values, counts, ranges, suffixes, the 32 cap, template needed, no
  fields on shots) with the same messages as the proxy; take `base` names from the catalogue's templates (kind
  `enemy` for enemies, `shot` for shots) instead of the hard-coded lists; write `field` lines after the enemy's
  `option` lines; translate the five old `options` keys per F (order, log line) and stop writing those `option`
  lines; keep `own_shots_only` and `bank` as options. Tests: each F row gives exactly its lines; each refusal; a mod
  with both `options.floor_walker` and its own `fields` gets the translated lines first.
- **CotM kit** (`tools/make_hodmods.py` ~2170-2190, the Catacombs `.hodmod`): write `fields` instead of the five
  options (Poison Worm: poison + collision; Skeleton Bomber: walker 8 + collision, no poison: the compiled
  `sbomb_module.cpp` never sets +0x1DC's 0x4000, only `pworm_module.cpp` does (correction 2026-12-01, GC2: the bomber's
  +0x1DC reads the game's own 0x40000029); Cerberus: layers 1-30 + corpses, as F), raise the mod
  version. The Bat sync and the shot ends need no markup.
- **Later (K8):** drop the F translation and the `s.dir` alias in both the Mod Loader and the proxy.

## I. Built (HoD proxy session, 2026-12-01, Opus)

Built as A-H say, with these additions and choices (the Mod Loader's checks are the same rules):

- **Code:** `behaviour/bh_fields.h` (the parser, line for line `gen_enemy_templates.py`'s `parse_line` / `resolve` /
  `parse_value`, and the read codes), `bh_enemies.h` (`EnemyOptions` keeps `template` (a `bhtmpl::kTemplates` row),
  `bank`, `own_shots_only`; `EnemyDecl.fields[32]`; `enemy_field_add`), `bh_loader.h` (`field` lines; the manifest is
  now on the heap), `features.h` (`behaviour_apply_fields`, the only writer; `behaviour_tmpl_match`,
  `behaviour_run_recipe`, `behaviour_tmpl_field_read`). `kEnemyTemplates`, `ET_*`, the five options' code,
  `behaviour_bat_sync`, the shot end code, `SF_DIR` and the S2 shot cases are gone.
- **Small writes** are checked by `behaviour_field_ok`: the aligned words at the access's two ends readable (1-64
  bytes), never `hubcore::block_ok`. The hit absorb uses it too (its 1-byte `block_ok` never passed in the game).
- **Template match** = the think rva and its 8 code words (opcode 15 immediates masked), checked once when the vtable
  copy is made; a mismatch logs `its think is at +X, not template T's` or `its think's code is not template T's`.
  Game check owed (GC2): that the clone's guest image holds the module's code words (else every template turns off).
- **Template keys added** (base-game facts, so the sprite calls stop naming Bat / Legion): `"sprite": "<pointer
  name>"` (the layer `hod.enemy_sprite` / `hod.shot_sprite` write: bat `sprite`, legion `layers`, both shot
  templates a new pointer `layer` 0x258) and, for shots, `"extra_layers": "0x268"` (the begin/end pair `hide_layers =
  true` hides). `EnemyTemplateGen` gains `sprite` (-1 none) and `extra_layers`; the catalogue is unchanged in form.
- **Values:** an integer has no leading zero (`010` refuses, as the Mod Loader); hex is `0x` lowercase, 1-16 digits;
  an f32 is digits, sign, `.`, `e` only (Python's `float`, no hex floats). A field line's tail is under 192 characters.
- **Reads:** a name resolves to a field code (`bh_fields.h tmpl_field_code`: the first `kFields` row of that name, or
  a sign) and the proxy finds the declaration's own field of that name at the read, so `state` reads legion_body's
  +0x324 and zombie_soul's +0x318. `e.<name>` / `s.<name>` take names without `[`; `hod.get` takes elements. Base
  enemy fields read on any declared enemy; base shot fields and template fields only while the template matches.
  WASM `get_num(h, name, len)` now reads enemies' and shots' fields too (engine names and catalogued names; names up
  to 48 bytes; a shot's `owner` traps there: a handle); its import signature is unchanged.
- **Mark:** `hodfields 1` (the Mod Loader writes field lines only for a proxy that has it); the loader logs
  `N enemies and shots declared, M field lines (hodfields 1)` per mod.
- **Tests:** `fields_golden` (run_all): the 8 recorded files match with the new code fed the F lines, `a2_9` (the
  mismatch, by hand) matches, no `block_ok` call of a refused size, every B refusal, the template match, enemy reads
  through the bridge; 67 checks. The game suite's enemy tests and the CotM proof's offline test (66) use field lines.
# Familiars G6, G7, G7b (A4), G8: statuses, skill objects, the cast-kind table, soul orbs, liveness (HoD proxy session, 2026-12-01; plan `FAMILIARS_BEHAVIOUR_PLAN.md` §2, audit A4; decided on Opus; built)

- **G6 `hod.has_status(p, status)` -> bool or nil.** The player component's own query (p +0x924, its vtable +328,
  called (component, status) -> r3 low byte), as the compiled familiars' `status_active`; any player, a game call now
  (nil outside a hook that runs game code here). `status` "poison", "curse", "stone" or 0-2 (the game's numbers).
- **G6 `hod.cure_status(p, status)` -> bool** (queued). Deferred to p's drain like `hod.heal` (this machine's live
  player only; false for a remote one). At the drain the status is queried and only a status p has is cured, by the
  Remedy item's call 8244DCA0 (p, status, 0; f1 0), as the compiled Faerie cure.
- **G7 `hod.cast_skill{player = p, kind, index, level = 0, x = p.x, y = p.y, dir = p.facing}` -> handle or nil.**
  The skill object the game's factory 82487EF8 makes (game kind, index, p's entity handle (+4), &xy, dir, 0, level, 0):
  no cast pose, no MP, no `cast` event, no claim sees it. `kind` a cast kind (1-11 or a name of `hod.cast_kinds`),
  turned into the game's kind as the launcher does (G7b); index 0-0xFFFF, level 0-98 (0-based), dir 1 or -1. Only from
  p's own update on this machine (its handlers: the thread's owner scope is p's player update); nil elsewhere, for a
  remote p, and when the factory makes nothing (an index the kind has no object for, martial arts, the skill's
  resources not loaded on this stage). The handle's kind is the object events' (a skill object is a shot), so
  `hod.exists` and the object events agree on it. WASM `cast_skill(p, cast kind, index, level, f64 x, f64 y, dir) ->
  i32 handle or 0`.
- **G7b / A4: the cast-kind table.** One table, the launcher's own conversion before the factory (824881C8: kind - 1
  into the byte table 0x821DF3A0); the same number is the factory kind, the skill power's kind (82533878) and the
  mastery's (8245D008). `bh_game.h` `game_skill_kind`, so `hod.skill_power` and `hod.add_mastery` take every kind:

  | Cast kind | Name (`hod.cast_kinds`) | Game kind | Notes |
  | --- | --- | --- | --- |
  | 1 | weapon | 10 | the factory makes objects for some weapon indices only |
  | 2 | subweapon | 1 | index 0-11 |
  | 3 | soul | 0 | factory index 0-0x33 |
  | 4 | dark_magic | 2 | index 0-4 |
  | 5 | spell | 8 | index 0-0x16 (Charlotte's Heal: 2) |
  | 6 | glyph | 3 | factory index 0-3 |
  | 7 | spirit | 6 | index 0-2 |
  | 8 | beast | 7 | index 0-4 |
  | 9 | weapon_skill | 4 | index 0-0x18 |
  | 10 | martial_art | 5 | no object (8246C4B0 has no launcher for it): since "v0.39: the martial-art launcher", `cast_skill` asks p's character for its own martial art through the command path (true or nil) |
  | 11 | union | 9 | index 0-8; sub 1 is the engine's net message |

  `hod.add_mastery` takes only the kinds the mastery call counts (game kinds 1, 3, 6, 7: subweapon, glyph, spirit,
  beast); another kind raises (WASM traps). The names other than weapon, subweapon, spell, glyph are new (additive).
- **G8 `hod.soul_orb(from, to, x, y)` -> handle or nil.** The game's soul-steal orb 8253D6D0 (enemy handle, player
  handle, &xy, 1, 0) from enemy `from` to player `to`, starting at (x, y): a game effect, not a heal (the mod heals
  with `hod.heal` when `hod.exists` turns false, as the compiled soul steal after at most 180 ticks). Only from `to`'s
  own update on this machine. WASM `soul_orb(enemy, p, f64 x, f64 y) -> i32 handle or 0`.
- **G8 `hod.exists(h)` -> bool.** h is live in the engine's table and, for a game object (player, enemy, actor, shot),
  the game's handle table still names it (its own handle at +4 resolves to it); for other handles (timers, rules, ...)
  the engine's liveness alone. nil is false; another value raises. A read, any time. WASM `exists(h) -> i32`.
- **Handles of objects a call makes** (`hod.cast_skill`, `hod.soul_orb`, and now `hod.spawn_shot`): the object's
  spawn event, queued during the game call and drained at the next frame point, adopts the handle the call returned
  (the registry's early mark) instead of taking it for a lost remove's, so the handle stays valid and spawn handlers
  see the same one. An object of none of the object events' kinds gets an actor handle without the mark, which
  `hod.exists` drops when it finds the object gone.
- Bridge (appended): `GF_HAS_STATUS`, `GF_CURE_STATUS`; `GameBridge::cast_skill`, `::soul_orb`, `::object_kind`
  (the object events' kind while the object is in the game's table, -1 gone). xy go through the spawn slots
  ("behaviour-spawn"). wasmcheck HOD_IMPORTS updated.

# v0.29 addendum: a `held` rule's phase as data (audit A5; HoD proxy session, 2026-12-01; decided on Opus; built)

The v0.29 `held` rules wrote ctrl +612 (2 while the button is held, 3 at the release) for every rule: Nathan's whip-spin
side effect (Dana's hold-to-spin) inside a generic rule. Now a rule writes a phase field only when it names one:

- **Rule key** (`characters.json` entry `"held"`, optional): `"phase": {"field": "<name>", "held": n, "release": n}`.
  `field` is a catalogued field of the host template (`tools/charhost/templates/<host>.json` `"fields"`) on object
  `ctrl` with type `i32` or `u32`; `held` and `release` are whole numbers of that type. Anything else refuses the
  character (`held rule N: "phase": {...}`).
- **Writes:** while the rule's button is held in its state (the setState thunk's refusal, and each update while held
  in the rule's motion) the field gets `held`; at the release (the update that requests `release`) it gets `release`.
  A rule without `phase` writes no phase field (its state change and motion work as before).
- **Template field:** `attack_phase` (ctrl +612, `i32`, read: scripts may read it) is in the host templates (simon,
  soma, maria, committed 7c9257d; the proxy's `charhost_templates.h` regenerated with them).
- **Nathan's host package** (its builder) may name `"phase": {"field": "attack_phase", "held": 2, "release": 3}` in
  its `held` rules to write the old values again (the field reads 2 while held, 3 at the release). Without it the
  proxy writes no phase: runner 7's game run showed the game toggling +612 itself during the spin. The Mod Loader's
  `behaviourmod.py` (`check_held`, `HELD_KEYS`) must accept the optional `phase` key before a package can name it
  (Mod Loader side, owed).
- Code: `bh_mod.h` `CharHeld.phase_at / phase_held / phase_release`, `bh_character_api.h` `char_held_parse`,
  `charhost.h` (the update's release branch and `charhost_thunk_setstate`; the fixed `kAttackPhaseAt` write is gone).
  Test: `tools/hodproxy/tests/harness/test_charhost.cpp` (a phase named: written 2 / 3; none named: ctrl +612 untouched; four
  refused shapes).
- Landed 2026-12-01 (HoD proxy writer) on top of held-spin fix 3 (the setState word written with its read-only page made writable). Runner 7's hand-written run showed the game toggling ctrl +612 itself during the spin, so the old fixed write was not what made the spin work. Rules without `phase` work as before minus the fixed write.

# K7 C4 prep: `mp_regen`, `motion_map`, `playtime`, mp_gain source "curse" (HoD proxy session, 2026-12-01; `proof-nathan-host/DSS_PLAN.md` G1, step 2, G3; decided on Opus; built)

For the host Nathan's DSS (compiled vs host inventory: `proof-nathan-host/K7C4_INVENTORY.md`).

- **`hod.modifier{stat = "mp_regen", ...}`** (WASM `modifier` stat 10; no `source`): the natural MP regeneration per
  second, stats +0x2C (Simon's module sets 1.0 at each level/life init). No exe code reads it (the readers are in the
  character modules), so the proxy holds the field each player update, right after `before_update`, on every copy:
  while a modifier applies the field is `base x scale + add` (0-10000); a field that no longer holds the proxy's value
  (a new init, an equipment change) is the new base; once none applies the base goes back (only over the proxy's own
  value). Dana's Nathan: `add = 1` (2.0/s on Simon's 1.0, equipment bonuses kept, as her init did).
- **mp_gain source 2 is `"curse"`** (`hod.mp_sources.curse`), the curse status's MP drain (8244E138: the status loop,
  a negative amount). It was named `"regen"`; natural regeneration never passes 8244E3C8 (its four exe callers: hit,
  curse, item, hearts). `source = "regen"` raises with that reason; `hod.mp_sources.regen` is nil.
- **`hod.motion_map(p, {[motion id] = anim, ...} | nil) -> bool`** (Lua; the mod's own host character, any copy): word
  0 of the player's own motion table copy (entity +0x74: the .opd animation a native motion id plays) for each id, held
  from the same update on (right after `before_update`). Each call replaces the whole map; an id that leaves it (nil:
  all) gets back the word it had before the first change (a named motion's or the native one), also once the
  character falls. At most 16 entries; ids within the template's motion table, anims 0-65535 (anything else raises).
  A motion already playing keeps its animation until it starts again (as Dana's `Animations()`).
  Per player object (B-proxy-motion-map-per-seat, 2026-12-07; before, one map per host seat was shared by every player
  of that character): the call sets player p's map only; a new player object (its `character_spawn`) starts with none.
  A script that caches the map it sent must cache it per player (or call every update).
- **`hod.get(p, "playtime")`** (also `p.playtime`, WASM `get_num`): this machine's player only (nil for a remote
  copy): its character's play time in seconds in this machine's save (save model +0x2474 + id x 4, u32, ids 1-15). The
  game adds to it when it saves: a stage's own time comes on top (Dana adds her elapsed time).
- Code: `bh_rules.h` `MS_MP_REGEN`, `bh_move.h` `regen_base` / `regen_commit` (16 records keyed by the stats block; a
  full table takes a gone player's record, never a live one's), `features.h` `behaviour_mp_regen`; `bh_mod.h`
  `HostChar.pmap` (B-proxy-motion-map-per-seat), `bh_character_api.h` `api_motion_map`, `bh_character.h` `char_motion_map`, `charhost.h`
  `charhost_motion_map`; `bh_game.h` `PF_PLAYTIME`. Tests: test_bh_rules (mp_regen chain, record rules, the refused
  source), test_bh_char (motion_map entries and refusals), test_charhost (the words held, given back on a new map, a
  cleared map and a fallen mod), test_bh_game (playtime local only).

# DSS G2: `hod.equip` (HoD proxy session, 2026-12-01; `proof-nathan-host/DSS_PLAN.md` G2, step 7 Card Swap; decided on Opus; built)

- **`hod.equip(p, slot, item) -> bool`** (WASM `equip(p, slot, item) -> i32`): item id 1-8330 into equipment slot
  0-14; item 0 is the slot's default item (the equip menu's "remove": 822248A8(character, slot)). Deferred to p's drain
  like `hod.heal`; true = queued (this machine's live player), false for a remote copy, a dead player or a stale
  handle. Slot or item out of range raises (WASM traps).
- At the drain the bridge does what the equip menu's commit (823EBCC8) does with the seat: item 0 becomes the
  slot's default (172 for slots 0-1, else 0: an empty slot), set without a check as the menu does; any other item
  first passes the game's check 8245A000(character, item, slot) (the item is owned in the save, the slot takes that item's kind, the character may
  use it: 823C98B0), then the setter 8245A400(equipment, item, slot): the slot word, the item's skill preload, this
  machine's save-model loadout (82224948, save + 0x28 + (character - 1) x 60 + 4 x slot), and 8245ABE8's refresh. The
  stage-start loadout (82459E30) pairs the same two calls. character is the id the setter itself reads (player +0x924's
  vtable entry 144, `p.character`), so a host seat equips its own seat's loadout. A refusal by the game's check is
  logged (the first time, then at powers of two). The `equip` event fires for the change, as for the menu's.
- Not done by the call: the save file itself (the game writes it at its next save, as for the menu); a remote copy's
  slots (the other machines see equipment through the game's own player records: a RUN check). The compiled Card
  Swap's cycle (owned cards of the slot's class) stays in the script: `hod.owned` per card id, then `hod.equip`.
- Code: `bh_game.h` `GF_EQUIP`, `bh_game_api.h` `CO_EQUIP` / `api_equip` / `wapi_equip`, `features.h`
  `behaviour_equip`; `tools/hodlib/wasmcheck.py` knows the import. Tests: test_bh_game (`test_bh_game_equip.inc`: Lua
  and WASM, queued/remote/dead, the bridge's arguments, item 0, the refusal logged), test_bh_fields_golden
  (`equip_menu_calls`: the three game calls and their arguments, the refusals before any call).

# DSS G5: ally strikes (HoD proxy session, 2026-12-01; v0.3 A and §D; `DSS_PLAN.md` G5, Uranus+Unicorn; Opus; built)

- **`hod.strike{..., power = -n, team = "ally"}`**: `team` is `"player"` (the default: power 1e-6 to 1e6, as before)
  or `"ally"` (power -1e6 to -1e-6); anything else raises, and so does a power whose sign doesn't match the team.
  `"enemy"` is not taken here (a mod's own enemies' strikes are another call). WASM: `strike` with a negative power is
  an ally strike (no new import; `strike_target` stays player-only).
- What the game does with it (compiled Uranus+Unicorn, `nathan_uranus_guest.h` `UpdateSummon`; Charlotte's Heal): the
  collider is the ordinary player attack record with a negative damage at +0x110. Enemies' damage (82227B70) rejects
  a negative attack, so enemies take nothing and no `hit` event comes. Another player's hurt query (8244B018 ->
  8244BF10) turns it into the game's recovery 8244E268 (green number, online sync) on the machine that owns that
  player. The owner's own query skips records he owns: heal the caster with `hod.heal` (Unicorn: 16% of max HP).
- **Online:** an ally strike may be made for a remote owner (a replay; a player strike for a remote owner is still
  nil). The ally's own machine must hold the collider that heals it, so a script that heals allies makes the strike
  on every machine (the owner's copy too). Each ally is healed on its own machine only: as far as the compiled port
  tells, the query never heals a remote copy (needs a two-machine RUN check).
- No elements and no `target` on an ally strike (both raise); `regions`, `repeat`, `key` and `life` work as for any
  strike. `strike_touched` stays false for an ally strike (the bridge's resolve still runs; it marks nothing).
- The proxy's own hooks already let a negative amount through: `behaviour_player_hurt` (8244BF10) passes power <= 0
  straight to the game (no `hurt`/`hit` event, no damage rule), and the enemy damage scale hook works only on
  amounts > 0.
- Code: `bh_strike.h` (`StrikeReq::ally`, `api_strike` team, `strike_now` owner check, `wapi_strike`), `features.h`
  `behaviour_strike_one` (negative power for an ally request) and `behaviour_strike_attack` (no touch). Tests:
  test_bh_game (`test_bh_game_shield.inc` step 9: local and remote owners, the requests, the refusals;
  `wasm_test/boxes.c`: a negative WASM power is an ally strike). Game check (runner): enemies take nothing from an
  ally strike; a second player is healed (two machines, or a local second pad).

# DSS G6: `hod.body_history` (HoD proxy session, 2026-12-01; §5.7; `DSS_PLAN.md` G6, Pluto+3's shadow echo; Opus; built)

- **`hod.body_history(p, n) -> x, y, frame, facing`** or nil (WASM `body_history(p, n, f64* dst4) -> i32` 1 / 0;
  frame -1 when unreadable): player p as its update n updates ago, 0 = its latest update, at most 47 (48 kept; n out
  of 0-47 or not an integer raises, WASM traps). x, y = `p.x`, `p.y` (where the game draws it); frame = the body
  sprite's drawn frame (`p.body.frame`; nil when that update could not read it); facing 1 / -1.
- Fewer than n + 1 updates recorded (a new stage, a new object at that address): the oldest recorded, as the compiled
  echo starts on the player (`nathan_dss_combinations.h` fills all 48 entries with the first). nil when none is
  recorded or p is a stale player (a non-player raises; WASM: 0). Any player, this machine's or a copy: each machine
  records its own copies. A nil frame: that update could not read the body sprite, or it had just restarted (-1).
- Recorded at the end of each player update, before its `after_update` handlers (so n = 0 inside them is this
  update), and only once a loaded mod's Lua source names `body_history` or its WASM imports it. Cleared at stage start
  and end and when another object takes a player's address.
- The compiled Pluto+3 draws its echo (and places its delayed hit) at the entry 8 updates before the latest:
  `hod.body_history(p, 8)`. Its frame was the canonical frame the game asked to draw; this is the frame the body was
  drawn with (the same unless a mod remaps it, e.g. `body_override`).
- Code: `bh_history.h` (the ring, 16 players x 48, its own lock; `api_body_history` / `wapi_body_history`),
  `bh_events.h` `ev_player_update` (the record) and the stage clear, `bh_loader.h` / `bh_api.h` (the wants flag),
  `tools/hodlib/wasmcheck.py`. Tests: test_bh_game (`test_bh_game_history.inc`: n 0/3/8/47, a remote copy, an
  unreadable frame, the ring wrapping, a new stage, nothing recorded unless named; `wasm_test/boxes.c`).

# DSS G7: the Martial Arts page, `hod.menu_text` (HoD proxy session, 2026-12-01; §5.9, v0.9 "Menus fully retained"; `DSS_PLAN.md` G7, Nathan's Tackle row; Opus; built)

- **Screen "martial"** (`hod.menu_screens.martial` = 6, appended: the other codes are unchanged): the `menu` event
  fires after the Martial Arts page's own update 823ED2E0 (the page sets its rows' widgets, then the event, then the
  retained rows below). How often the game calls 823ED2E0 while the page is open (each frame, or on a row change) is
  not measured yet; handlers must not count on either.
- **`hod.menu_text(slot, text) -> true / false`** (WASM `menu_text(slot*, slot_len, text*, text_len) -> i32`,
  text_len < 0 = withdraw): a **retained** row, callable at any time (load, stage_start, any event); text nil (or
  missing) withdraws it. false: the table is full (256 rows over the mods that are on; an off mod's rows are reused).
  An unknown slot, a non-string text or a
  bad text raises (WASM traps).
- Slots in this build: **`"martial.<art>"`** (art 0-63, decimal, no leading zeros): the input row of the page entry
  whose item is 0x8AD + art (Dana's Tackle: 11). Text: at most 16 bytes, each 0x20-0x7E; **`{attack}`** counts as one
  byte, the glyph of the button the save maps to attack (save byte 0 -> 41 42 58 59 5F 60 5D 5E 3C; button 2 without a
  save; a space past 8). Any other `{` raises. The page font draws 3 / 4 / 5 as down / down-forward / forward: the
  compiled Tackle row is `hod.menu_text("martial.11", "345{attack}")`. Base arts 0-10 may be replaced too (the exe's
  own table covers them; the mod's row is set after it).
- Applied by the hook for each of the page's rows k < min(page+0xB8, 5) whose item has a row: written to the proxy's
  guest block (0x20 bytes per row) and set on the row's two text widgets through their own set-text (label, text, 1)
  (vtable entry 2 of `*(*(page + 4 * *(table + 4k)) + 0x10)`, tables 821D34B4 / 821D356C), as `nathan.h` E9.
- Several mods on one slot: the latest in load order that is on wins; a withdrawn row, or one of a mod turned off, is
  no longer written (the next mod's row is; the game's own text comes back only if the page sets its rows again,
  not measured yet); the rows go with the mod record. A row is not undone when the call that set it is stopped.
- The footer and status slots (`menu_text` for 823E4AB0), `item_text` and `menu_palette` are the next part of gap 6;
  they extend this table's slot names.
- Code: `bh_menutext.h` (table, Lua / WASM), `bh_api.h` (MS_MARTIAL, registration), `bh_loader.h` (drop on free),
  `features.h` `behaviour_martial_page` / `behaviour_martial_rows`, `tools/hodlib/wasmcheck.py`. Tests: test_bh_game
  (`test_bh_game_menutext.inc`, `wasm_test/menutext.c`), the golden test's `martial_rows`.

# DSS `weapon_clip` and `anchor` (HoD proxy session, 2026-12-01; §5.2, §5.3; `DSS_PLAN.md` steps 3 and 5; Opus; built)

- **`hod.weapon_clip(p, clip [, weapon]) -> true / false`** (WASM `weapon_clip(p, clip, weapon) -> i32`, clip -1 =
  native, weapon -1 = any): while player p's weapon object of kind 1 (weapon +0x8C == 1, as the compiled whip clip)
  plays its animation 0 or 1 (the attack's), it plays animation `clip` (0-65535) of its own sprite instead: the picture
  (823D31C8 under the weapon's frame 824699B8) and the hit clips (823D4098 under 824699B8 and the collision query
  82469D18). `weapon`: only that WEPN row (weapon +0x88). clip nil: native. Held until changed, the stage ends,
  another object takes p's address, or the mod goes off / the character falls. p: a player of this mod's host
  character (any copy; each machine sets its own); false for any other player, raises for a mod with no host
  character. A clip past the sprite's animations plays nothing: 823D4098 checks it against the sprite resource's
  count (u16 at resource +0x3C; resource = sprite +0x0C) [code]. Compiled Nathan: clip 2 + attribute x 3 + pose
  (motions 188 / 192: 1, 189: 2), 32 for Mars and Pluto + Black Dog, on the Hunter Whip (row 0x91); a mod calls it
  from `before_update` with p's motion. The clip hooks are installed only when a mod names or imports `weapon_clip`.
- **`hod.anchor(p, x, y, seconds) -> true / false`** (WASM `anchor(p, x, y, seconds) -> i32`, seconds <= 0 =
  release, x / y NaN = where p is now): holds this machine's player p at (x, y) (p.x / p.y pixels; nil = where it is
  now) for `seconds` (0 < s <= 600; counted in its updates' dt, so rounded up to whole updates): after each native
  update, before `after_update` and the body history, the six position words are written back (x: player +0x8D4,
  +0x8DC, +0x8EC; y: +0x8D8, +0x8E0, +0x8F0, as Dana's AnchorSummon), so that update's movement, gravity and
  knock-back do not move it. `hod.anchor(p, nil)` releases at once. The latest call wins (any mod). false: a remote
  copy (its own machine moves it) or the table is full (16). Ends when its time is used, at stage start / end, when
  another object takes p's address, or when its mod goes off. The velocity is not cleared (as AnchorSummon).
- Code: `bh_weaponclip.h`, `bh_anchor.h`, `bh_api.h` / `bh_loader.h` (registration, wants flag, drop on free),
  `bh_events.h` (the clears), `features.h` `behaviour_weapon_scope` / `behaviour_weapon_rate` /
  `behaviour_weapon_clip_query` / `behaviour_anchor`, `tools/hodlib/wasmcheck.py`. Tests: test_bh_char (weapon_clip
  rows, copy, refusals, off, clear), test_bh_game (`test_bh_game_anchor.inc`, `wasm_test/anchor.c`), the golden test's
  `weapon_clip_and_anchor`.

# DSS gap 6 part 2 and input: `item_text`, `menu_footer`, `input.suppress` (HoD proxy session, 2026-12-01; §5.2, §5.9, v0.9 "Menus fully retained"; `DSS_PLAN.md` step 7; Opus; built)

- **`hod.item_text(item, text_id) -> true / false`** (WASM `item_text(item, text_id) -> i32`, text_id -1 = the game's
  own): item 0-8330's description in every menu that shows one (the item description 823C90C0's answer, read by
  seven menu screens) is the game text `text_id` (a whole number 0-0xFFFFFFFE: the game's text id, category << 22 |
  table << 16 | index, e.g. a row the mod's package added; the game's text lookup 825B3890 refuses an unknown table,
  showing nothing [code]); nil: the game's own. This replaces §5.9's `item_text(kind, index, name, description)`:
  free strings would need text rows made at run time; names stay the package's.
- **`hod.menu_footer(item, lv, mp) -> true / false`** (WASM `menu_footer(item, lv, mp) -> i32`, -1 hides a side,
  both -1 = the game's own): the item's menu footer (823E4AB0) shows "LV. <lv>" left and "MP <mp>" right (the game's
  layout 1, as the compiled DSS cards; whole numbers 0-99999; nil hides that side; both nil: the game's own). The
  `menu` event for the screen still fires before the footer, so a row set in that handler shows the same frame.
  The Martial Arts page, which has no footer, shows the row on its cost line (v0.32, at the end).
- Both retained, any time, this machine's menus only (nothing is sent), the latest mod in load order that is on
  wins; false: the table is full (256 rows over the mods that are on; an off mod's rows are reused); the rows go with
  the mod record. The compiled DSS: `item_text(attribute card, pair_text_first + 10 a + c)` when the equipped Action
  card changes (the `equip` event), `menu_footer(attribute card, pair level, pair MP)`.
- **`hod.input.suppress(p, buttons, reads) -> true / false`** (WASM `input_suppress(p, buttons, reads) -> i32`):
  for this machine's player p's next `reads` input reads (0-3600; one per owner update), the game-button bits in
  `buttons` (the input block's mask, as the `input` event's words) are cleared from held, pressed and released after
  the `input` handlers (features.h `behaviour_input`), so the native update's button checks never see them. Not
  masked: the builder's own history ring (player +0x96C, `held & 0x7F`, pushed inside 824495E8 before the hook) and
  the block's fourth word (+0xC); command inputs that read the ring may still see a suppressed press [code]. The latest call wins
  (any mod); buttons 0 or reads 0 releases. false: a remote copy or a full table (16). Ends when its reads are used,
  at stage start / end, when another object takes p's address, or when its mod goes off. `hod.input.claim` (declared
  consumes) and `inject` are not built: the `input` event's consume / replace covers them today.
- Code: `bh_menuitems.h`, `bh_inputsup.h`, `bh_api.h` (registration; `hod.input` table), `bh_loader.h`,
  `bh_events.h`, `features.h` `behaviour_item_text` / `behaviour_footer_row` / `behaviour_input`,
  `tools/hodlib/wasmcheck.py`. Tests: test_bh_game (`test_bh_game_menuitems.inc`, `test_bh_game_inputsup.inc`,
  `wasm_test/menuitems.c`), the golden test's `menu_items_rows`.

# DSS gaps 2: `mastery`, attack `scale`, modifier `at_least` / `at_most`, the `character` filter (HoD proxy session, 2026-12-01; §5.1, v0.7 A/E; reserve 18's four gaps for host Nathan; Opus; built)

- **`mastery` event** (§5.1 row; it was listed but never sent): `(player, kind, index, points) -> number`, the points
  instead (floored, 0-99999; nil: unchanged). Sent on this machine's player only, when the game awards mastery
  (8245D008: sub-weapons, glyphs, spirits, beasts). `kind` is the cast kind (2 subweapon, 6 glyph, 7 spirit, 8 beast),
  `index` the skill's index as the cast event's, `points` what the game added (int(stat 12 + c) x the mode's factor,
  at least 1; less at the save's 99999 cap). Each handler sees the points so far. RE (v0.6.0, recomp.21): the game
  turns (kind, index) into an item id and, through 823C8BE8 with the character (vt+576), into one word of the save's
  mastery block (82223348 + 0x1018 + 0x98E x 4: 16 characters x 50 words). The hook (`features.h`
  `behaviour_mastery`) copies the block before the native call, finds the one word the call raised and sets it to the
  word before + the answer; two words changed or none (at the cap): no event. Pluto + Mandragora's +20 % with carry
  (nathan.h E11) is the script's: `return points + carry` with the fraction kept in `hod.vars`. Lua only (as the other
  blocking events). The `mastery` modifier stat stays "later".
- **`attack` answer `scale = n`** (0-1000; out of range or NaN ignored): multiplies the hit's damage; each handler's
  scale multiplies the product so far. Applied by the caller of the flags function 8246C408 (its two exe callers, told
  apart by the return address): the whip hit setup 8246F5C0 (the hit's float +0x110, copied from the weapon's +0x6C
  just before the call; the hit in r30) and the weapon collision query 82469D18 (the integer damage in r8 for the
  shape registration 823C4C40 right after). The damage becomes floor(damage x scale), at least 1 (0 stays 0): the
  compiled RefreshWhip's rule (Mercury + Manticore held spin x .63, + Griffin x .01). The game sets the damage again
  on each call, so it never compounds. `attack_rule` takes a `scale` too since v0.47 (option keys).
- **`hod.modifier{..., at_least = n, at_most = n}`** (any stat; within 1e9; at_least not above at_most): after this
  modifier's `value x scale + add`, the value is held at or above / at or below n, in chain order (later modifiers
  still change it). `hod.set_modifier(h, {at_least = n or false, at_most = n or false})` (false clears one). WASM:
  `modifier_limits(i32 h, f64 at_least, f64 at_most) -> i32`, both at once, NaN = none on that side (wasmcheck knows
  it). The DSS speed pairs: Pluto + Griffin `{stat = "speed", at_least = 200}` (the compiled max(boots, 100) on
  +388), Jupiter + Cockatrice `{stat = "speed", at_most = 50}` (min(penalty, -50) on +392). Exact on the Simon host,
  whose module never writes +388 / +392 (bh_move.h); on a module that does, the limit is on the whole walk.
- **`character` filter** (v0.23 B's promise, §B "take the character filter"): `input` and `attack` take
  `{player =, character =}`, `mastery` too; `hurt` takes `{character =}` (the target's character; an enemy target
  never matches). A handler with a filter is skipped when it doesn't match.
- Code: `bh_events.h` (`ev_attack(..., scale)`, `ev_attack_scaled`, `ev_mastery`, `input_match`, `hurt_match`,
  modifier limits in `ev_modifiers`), `bh_api.h` (`filter_key_ok`, `player_filter`, the import), `bh_rules.h`
  (`Modifier.lim/lo/hi`), `bh_rules_api.h` (`rl_limits`, `rules_limit_modifier`, `wapi_modifier_limits`),
  `features.h` (`behaviour_attack`, `behaviour_mastery`, hub row 8245D008 order 5), `tools/hodlib/wasmcheck.py`.
  Tests: test_bh_events (scale chain, `ev_attack_scaled`, mastery answers and kinds), test_bh_rules (limits, Lua and
  `wasm_test/rulemod.c`), test_bh_char (the character filter on the four events).

# DSS step 4 gaps: `p.weapon_atk`, `hod.drain_hp`, `hod.clear_enemy_shots` (HoD proxy session, 2026-12-01; §5.2; the Nathan DSS step 4 hand-over's "Engine gaps"; Opus; built)

- **`p.weapon_atk`** (`hod.get(p, "weapon_atk")`, WASM `get_num`): the ATK of the weapon in equipment slot 0 alone,
  the game's 8245D178 (player +0x92C, the weapon's row): the row's collection-scaled ATK with no STR share. It is the P
  of the magic power rule P + (P / 64 + 0.25) x INT (82533878; nathan_uranus_guest.h WhipAttack); `p.atk` (824519C8)
  holds STR's share and the bonuses. A game call, so nil outside a game scope or with slot 0 empty, as `p.atk`.
- **`hod.drain_hp(p, hp) -> bool`** (WASM `drain_hp(p, f64 hp) -> i32`): at p's drain, p's HP (stats +4) goes down
  by hp (0-1e6), never below 1: no popup, no `hurt` event, no hit reaction, no death (the compiled Jupiter + Black Dog
  writes the field the same way: 1 % of max HP a second). This machine's live player only (false / 0 otherwise).
- **`hod.clear_enemy_shots(p, radius [, dx, dy]) -> bool`** (WASM `clear_enemy_shots(p, radius, dx, dy) -> i32`):
  at p's drain, every enemy shot (entity flags 0x10 set, 2 / 4 clear) whose position (+0x2C / +0x30) is within radius
  (1-256 px) of p's +0x8D4 / +0x8D8 plus (dx, dy) (-256..256) gets its +0x17 byte set, as the compiled Jupiter +
  Unicorn holy barrier (`HolyBarrier`, nathan_dss_combinations.h) does: (p, 32, 0, -26). This machine's live player
  only. Shots of base-game enemies are only marked (a gameplay interaction), never their AI.
- Code: `bh_game.h` (GF_WEAPON_BASE_ATK, GF_DRAIN_HP, GF_CLEAR_SHOTS), `bh_game_api.h` (the field, CO_DRAIN,
  CO_CLEAR, the Lua and WASM calls), `bh_api.h` (registration), `features.h` `behaviour_game_call` (the three bridge
  cases), `tools/hodlib/wasmcheck.py`. Tests: test_bh_game (`weapon_atk`, drain and clear at the drain, ranges;
  `wasm_test/equip.c`'s third update).

# DSS step 6 gap: `hod.draw` `palette` and `palette_of` (HoD proxy session, 2026-12-01; §5.7; Nathan DSS 5-8's step 6; Opus; built)

- **`palette = n`** (`hod.draw` and `hod.draw_quads`; 0-255): the draw uses palette row n of its sprite's palette table:
  the scratch sprite copy's row byte +0x55 (+0x54 reset, as before), as the compiled Nathan's `layer_sprite`; his
  Pluto + Golem shadow echo is row 1 of his body. Left out: row 0, as every draw before (byte-identical).
- **`palette_of = "<resource name>"`** (both; 1-31 printable bytes, case-sensitive): the palette table of that loaded
  game resource replaces the sprite's own, as the compiled Nathan's `effect_palette` (Dana's EffectPalette) draws the
  DSS effect frames with the invisible weapon "p_wpf0"'s: the game's sprite lookup by FNV-1 name (825BFF28) on a
  lookup copy of the drawing player's body sprite, its palette pointer res +0x24 written into a 112-byte copy of the
  drawn resource, the scratch sprite pointed at the copy; nothing shared is changed. Until the named resource is
  loaded that draw is skipped (nothing drawn; the call still returns true: the draw was queued). Rows apply within it.
- WASM: `draw_palette(draw_placed's arguments, i32 palette, palette_of ptr, i32 len) -> i32` ("i(iiFFFFFFiiFii*i)")
  and `draw_quads_palette(draw_quads_placed's arguments, i32 palette, ptr, i32 len) -> i32` ("i(ii*iiFii*i)");
  palette -1 = row 0, len 0 = no palette_of. Bad values trap, as the other draws. `hod.draw`'s `pivot_x` / `pivot_y`:
  `draw_pivot(draw_palette's arguments, i32 pivot_x, i32 pivot_y) -> i32` ("i(iiFFFFFFiiFii*iii)", v0.40).
- `layer` is still not offered (it raises): no draw-layer field in this draw path beyond `list` / `depth`.
- Code: `bh_drawlist.h` (DrawCmd `palette_of`), `bh_draw_api.h` (options, `draw_name_hash`, the two imports),
  `bh_api.h`, `bh_art.h` (`copy_draw` / `art_draw` `palette_row`), `features.h` (`behaviour_pal_of`, `behaviour_pal_res`:
  guest block "behaviour-pal", a lookup sprite + 16 resource copies, one per (resource, palette) pair, rewritten with
  the same bytes at each use; a name is looked up again every pass, never kept), `tools/hodlib/wasmcheck.py`. Tests:
  test_bh_game (draw mode "palette"; `wasm_test/bodyart.c`), test_wasmcheck (the import table).

# DSS step 6 gap 2: `hod.body_override` `palette_of` (HoD proxy session, 2026-12-01; §5.7; Nathan DSS step 6; Opus; built)

- **`palette_of = "<resource name>"`** in `hod.body_override(p, {...})` (1-31 printable bytes, case-sensitive, as
  `hod.draw`'s): a draw of a body frame that the override's `frame_map` names (an entry's `from` is the frame the game
  draws; identity entries count) uses that loaded resource's palette table, at row `palette` (row 0 when `palette` is
  left out). This is the compiled Nathan's E3 `frame_draw` for his transformed body (a frame in the DSS effect range,
  Pluto + Black Dog's Skeleton): `effect_palette` on the body itself. Draw path (`features.h` 823D2648): the body
  sprite's resource +0x0C is pointed at a 112-byte copy with the palette pointer +0x24 changed (`behaviour_pal_of` /
  `behaviour_pal_res`, under `g_bh_art_lk`), its row byte +0x55 set and its packet cache reset (+0xA0 = 0, +0xA4 = 1,
  as `layer_sprite`: +0xA0 is the draw packet 823D2648 reuses while +0xA4 is 0; the palette is read from +12 / +0x55
  at every draw); the resource and row are put back after the game's draw, +0xA0 / +0xA4 left at 0 / 1 (as nathan.h's
  E3, game-tested: the body then draws with fresh packets). Other frames: the override as before (its
  `palette` still applies to them). Without `frame_map` it does nothing.
- Until the named resource is loaded such a draw shows the game's own frame and palette (the compiled Nathan's
  fallback "draw him as he is meanwhile"); logged the first time and then at each power of two. A mapped frame the
  body can't draw (past its count or empty): the game's whole draw, as before.
- WASM: `body_override_palette(body_override's arguments, palette_of ptr, i32 len) -> i32` ("i(iii*i*i)"); len 0 = no
  palette_of (then it is `body_override`). `body_override`'s own signature is unchanged. Importing either installs the
  draw hooks.
- Code: `bh_rules.h` (BodyOverride `palette_of`), `bh_rules_api.h` (`rules_body`, the Lua option, `wr_body`, the
  import), `bh_events.h` (`ev_body_override` / `ev_draw_body` `pal_of`), `bh_api.h`, `features.h`
  (`behaviour_frame_draw`, `behaviour_body_unloaded`), `tools/hodlib/wasmcheck.py`. Tests: test_bh_rules (Lua and
  WASM, `wasm_test/rulemod.c`), test_wasmcheck; dss.lua's offline `test_dss.lua` (the Skeleton's override, an engine
  without it).

# Solid cells: `hod.solid_box`, `hod.solid_clear`, `hod.cell` (HoD proxy session, 2026-12-02; Dana's request 1, OoE's Cubus as a script mod; `CUBUS_TECHNICAL.md` §5-9; Opus; built)

**Decision: Dana's route 9.2 (the game's own overlay layer), with 9.1 (a hook on the cell read) as the fallback.**
Checked against the generated code (`recomps/wrexxial/HarmonyRecomp/generated/default`) and the v0.6.0 exe:
- **The overlay is always there with a stage map.** The stage load `sub_823C1DB8` stores the header at stage +16, the
  grid at +20, then allocates width x height bytes (`825FC4B0`), stores the pointer at +24 and zeroes it (`82655B00`).
  `sub_823C1FF0` frees it and stores 0 at +24. A stage with no map data has no grid either, and then every cell reads
  0x03 anyway. (The stage object is `[0x8291D918]`, the r3 the cell read takes.)
- **Every walker sees it.** The cell read `823C31D8` answers the overlay byte when it is non-zero, before the grid; so
  do Extended collision's ports (`collshapes.h` `cell_raw`). A hub hook on `823C31D8` would **not** see the ports'
  reads (they read cells inline: `hub.h`'s note), so route 9.1 would need hooks on the five terrain functions whenever
  `HOD_COLLSHAPES=1`, and a chain on the game's hottest terrain function. The overlay route costs walkers nothing.
- **Route 9.1 would catch same-shard calls (checked).** The hub patches the host function's entry (a 14-byte jump), so
  direct C calls reach it too: harmonyrecomp.exe has 169 `call`/`jmp rel32` sites to host `sub_823C31D8`, the same 169
  as the generated `sub_823C31D8(ctx, base)` calls (six in shard 16: `823C2340`, `823C2468`, `823C2720`, `823C29C8`,
  `823C2D80`, `823C37D0`, plus a tail jump in `823C2178`). Nothing is inlined (`DEFINE_REX_FUNC` is a weak alias).
  So 9.1 stays a working fallback if the overlay proves unsuitable in game.
- **Conflicts with native terrain objects** (`8237BA10`, `82380448`, `82383C18`, `82383E90`, `823B3540` write 3 / 0
  through `823C21A8`): a script fills only cells whose grid low byte **and** overlay byte are 0, and a clear writes 0
  only when the byte still holds 3 and the stage still has the overlay the fill wrote into (its address, kept as the
  cell's stamp). A native object that takes the cell meanwhile keeps it.

**Calls** (bh_solid.h; Lua and WASM):
- **`hod.solid_box(owner, x0, y0, x1, y1, ticks) -> n`**: every 16x16 cell the box `[x0, x1) x [y0, y1)` (world
  pixels, |v| <= 1e6, x1 > x0, y1 > y0, at most 64 cells) covers is made solid (0x03) for `ticks` stage frames
  (whole, 1-3600). Only empty cells are filled; a cell this owner already holds gets the new time (call it again to
  refresh); a cell another owner or mod holds is refused. `n`: the cells of the box this owner now holds (0: a stale
  owner, no stage, every cell taken, or the cap). `owner`: a player, enemy, actor or shot handle (its cells go when it
  does), or nil (the mod itself). A Cubus block is exactly one cell when its centre is snapped to the grid on both
  axes: x to its column, and y on landing (`y = floor((y + 9) / 16) * 16 - 8`: the probe at y + 9 stops the block
  1 px high, or at a fraction, otherwise its box spans two cells); then `hod.solid_box(owner, x - 8, y - 8, x + 8,
  y + 8, ticks)`.
- **`shape`** (7th argument, Dana's request 2026-12-04: a Cubus block on a half ledge): `"full"` (default, 0x03) or
  `"bottom"`, the stock bottom half block 0x33 (rows 8-15 solid: `COLLISION_SHAPES_SCOPE.md` §1, game-tested; every
  walker's floor, wall and ceiling probe already knows it). The half ledges 0x21 / 0x31 have their top 8 px into the
  cell, so a block resting on one has its top 8 px into the cell above: a `"bottom"` cell there is flush with the
  block's drawn top. The overlay byte holds the code (0x03 or 0x33), and clear / held test for that same byte; a cell
  this owner holds in the other shape is changed (dropped and filled afresh). An older proxy ignores the argument and
  makes a full cell, which a script sees with `hod.cell`. WASM: `solid_box_shape(owner, x0, y0, x1, y1, ticks, shape)`
  ("i(iFFFFii)", shape 0 full, 1 bottom, another value traps).
- **Walking on a `"bottom"` row** (GT-1a D3, 2026-12-05: a player standing on a 3-cell bottom row could not walk
  either way until the cells expired). Cause, the game's own: a body standing on a bottom half has its lowest rows
  inside that cell (the surface is row 8), and the player's walk check 82455AD0 samples the cell read at the body's
  rows from its top to its bottom (`y + box_top` .. `y + box_bottom`, 16 px apart, the last row the one above the
  surface) and returns "blocked" (82455F74 -> 82455FB8 -> 82455E38) for any plain cell with 0x01 and 0x02, whatever
  its half bits; the wall and ceiling probes would have let it pass. So a stock 0x33 can be stood on but not walked
  on. Fix: the behaviour row `behaviour_cell_read` on the cell read 823C31D8 answers 0x00 in rows 0-7 of a cell whose
  overlay byte is 0x33 (only script cells write 0x33 there; a level's own 0x33 in the grid stays stock) to every caller
  except the four probes (lr in [823C2468, 823C3150): 2468, 2720, 29C8, 2D80), which keep the real byte. That is
  Extended collision's stand-in for a bottom quarter (`COLLISION_SHAPES.md` §5 3: 0x00 above row 8, 0x33 from row 8;
  game-tested), so the floor probe still lands bodies on row 8, walls still stop at rows 9-15 and the head still bumps.
  The walk check itself (lr 82455F74) gets the air only while the body stands on that cell: its Ybot (r28 at the call)
  is row 7 of the same cell. A body passing the cell's side with a mid-body sample in rows 0-7 keeps the stock block,
  which is all that stops it there (the wall probes free rows 0-8 of a bottom half; review round 2). The ground class
  82454AA8 reads at the feet row (row 8) and still sees 0x33. Shots and other direct readers see air in rows 0-7 of a
  script bottom cell. Cost: one relaxed load per cell read while no script cell exists (plus the hub's entry, on every
  start with behaviour mods). With Extended collision on, its probe ports read the real byte themselves and the row
  sits in front of its cell-read port. Game-tested (GT-1c, 6d6ed863): on a bottom row the player walks along and off
  the end, and from the floor or a jump its side stops him like a full row (within 1 px; the proxy before it left him
  stuck); the head bump was not tried.
- **`hod.solid_clear(owner [, x0, y0, x1, y1]) -> n`**: this mod's cells of that owner (nil: the mod's own), all or
  those in the box, emptied; n cleared.
- **`hod.cell(x, y) -> code, script` or nil**: what the cell read answers at (x, y) (0x03 off the grid) and whether a
  script's cell is there; nil without a stage. A plain memory read: no game scope needed.
- WASM: `solid_box(owner i32, x0, y0, x1, y1 f64, ticks i32) -> i32` ("i(iFFFFi)", traps on a bad box or ticks);
  `solid_clear(owner, x0, y0, x1, y1) -> i32` ("i(iFFFF)", x0 NaN: all); `cell(x, y) -> i32` ("i(FF)": the code,
  `| 0x100` for a script cell, -1 no stage). Owner 0: the mod itself; a stale owner: 0 cells.

**Lifetimes, so no cell gets stuck:** a cell goes when its `ticks` are used, its owner's handle goes stale or its mod
goes off (a sweep at each stage frame mark, `ev_frame_mark`), at stage start and at stage end (before and after the
stage_end handlers), at the mod's unload, and by `hod.solid_clear`. Times use the engine's stage frame counter
(`g_frame_no`), not the wall clock (Dana's §7 edge case). A script that refreshes should ask for the rest of its time
plus a margin, not 1-2 frames: the frame marks and the owners' updates are separate hooks.

**Caps and budget:** 64 cells per mod, 256 in all. Lua charges 8 instructions per call plus 32 per cell of the box
(clear 32, cell 8); WASM the same as gas. At stage end each mod that made or was refused cells logs
`<mod>: solid cells this stage: N made, M refused (not empty), K refused (the cap of 64 per mod, 256 in all)`.

**Locks:** one SRW leaf lock; under it only plain guest byte reads and writes (the bridge's `cell` op) and the handle
table's own leaf lock (owner liveness), never a game call, so it can't join the collision lock's wait cycle
(`KNOWN_BUGS.md`). The calls work from any handler, inside or outside a game scope.

**Falling blocks need no new call:** the floor probe is `hod.floor_push(x, y + 9)` (the game's push-out, which also
counts every solid cell, so a landed block below answers too); `hod.cell` tells a script's cell from the stage's. A
script that keeps its own block list (as Dana's module did) can test "a landed block directly below" exactly from it.

**Online:** each machine runs its own scripts and fills its own cells; nothing is sent. A glyph's cast reaches the
other machines as the game's spawn event, so a script driven by that cast runs on each of them (Dana's §8: every
machine simulates its own player, so the local player stands on the local copy).

**Not yet checked in game:** the boot check of a proxy with these calls and the proof's standing test
(`tools/hodproxy/behaviour/proof/proof-solid-cells`: Y forms a block that falls, stacks, stands 150 updates and
crumbles). If the overlay misbehaves in a stage, route 9.1 is the fallback.

- Code: `bh_solid.h`, `bh_game.h` (`GameBridge::cell`, `SolidOp`), `bh_api.h` (registration), `bh_events.h` (sweep,
  stage clears, the stage line), `bh_loader.h` (unload), `features.h` `behaviour_game_cell`,
  `tools/hodlib/wasmcheck.py`. Tests: test_bh_game (`test_bh_game_solid.inc`: fills, refusals, refresh, clears,
  stale owner, time, cap, mod off, another map's overlay, stage end, unload; `wasm_test/solid.c`; the proof).

# Dana's requests 2 and 7: attack `cancel`, hurt `by`, `hod.camera`, held attacks on remote copies (HoD proxy session, 2026-12-02; `DANA_REQUESTS_START_HERE.md` items 2 and 7; Opus)

Generic engine features (nothing Nathan-specific in the proxy). Built: A, B, C (offline suites pass; not game-tested).
D built later the same day (request 7c session; not game-tested). Not found: E.

- **A. `attack` answer `cancel = true`** (request 7a; Lua, as the other blocking answers): ends the chain (later
  handlers don't run) and drops the hit. The flags function 8246C408 has two exe callers (return address):
  - the weapon collision query 82469D18: its shape registration 823C4C40 follows the flags call with nothing in
    between and returns to 8246A0BC (r3 not read). The attack hook arms this thread (a 32-entry table of thread ids;
    no thread_local); a new hub row on 823C4C40 at order 5 (`behaviour_attack_shape`, outermost of the behaviour rows)
    skips the registration when it returns to 8246A0BC on an armed thread. So the shape is never registered: no hit.
  - the whip hit setup 8246F5C0: its hit (r30) is a game collider of the strikes' layout (+0x110 damage, +0xB0 flags,
    +0x9F key, +0xA4 owner handle) the weapon reuses for each swing. The hook marks it (address and its handle +4,
    16 marks); an enemy's hurt whose attacker handle (descriptor +0x10, 8245F478's r4) names a marked collider gets
    damage 0 and no `hurt` event (the hurt event's own enemy cancel), a player's hurt by
    it is refused (8244BF10 r3 = -1). Every whip setup clears its hit's mark first, so the next swing decides again
    (also after the mod is turned off). **Limit:** only that damage is dropped: the whip hit still touches breakables
    and gimmicks (their damage paths are not hooked), and an enemy may still react (flinch, hit-stop, sound, MP gain).
    A full drop needs the collider's target flags (+0xB0): later. Reading the descriptor +0x10 as the collider is by analogy with the strikes
    (game-checked): game check D7-1.
  - `scale` and `add_elements` of a cancelled hit are not applied.
- **B. `hurt`'s sixth argument `by`** (request 7a, Pluto + Unicorn's native sub-weapons): the player behind the hurt's
  source: the source itself when it is a player; else, when the source is neither a player nor an enemy (a shot
  wrapper, a game collider: a native sub-weapon's or a whip's hit, a mod's strike), the player its owner handle
  (+0xA4) names; else nil. Native sub-weapons don't go through `attack` (item A's reading): a script cancels its
  player's sub-weapon damage with an unfiltered handler `if by == p then return {cancel = true} end` (enemy targets:
  damage 0). A `character` filter matches the target's character, so an enemy target never reaches a filtered
  handler: the sub-weapon handler must be unfiltered. Game check D7-2.
- **C. `hod.camera() -> x0, y0, x1, y1`** (request 7b; WASM `camera(f64* dst) -> i32`, 1 = four f64 written, 0 =
  none): this machine's view in stage pixels (y down, as `p.x` / `p.y` and the cells), nil without a camera. Static
  reading of v0.6.0: the camera object [0x8291D9B8] has the zoom at +664 and the scroll at +736 / +740 (+744 / +748:
  a shake offset the projection adds); the back buffer's size is the ints [0x8291CFB8] (width) and [0x8291CFAC]
  (height). The world-to-screen function 824731F0 is sx = x * zoom - [+736], sy = y * zoom + [+740]; the projection
  82472F08 divides x by the width int and y by the height int. So the view is x0 = [+736] / zoom, x1 = ([+736] +
  width) / zoom, y0 = -[+740] / zoom, y1 = (height - [+740]) / zoom. A view under 16 px or over 1e5 px answers nil.
  Each machine has its own camera: a summon's hits belong on its owner's machine (strikes are owner-only), so the
  owner's view is the right box. **Not game-checked (D7-3):** the signs and which int is the width are read from
  code; the check compares the box with `p.x` / `p.y` at the screen's edges. Code: `features.h`
  `behaviour_game_camera`, `bh_game.h` `GameBridge::camera`, `bh_game_api.h` `api_camera` / `wapi_camera`,
  `tools/hodlib/wasmcheck.py`.
- **D. Held attacks on remote copies (request 7c; built, see below; a two-player test is owed).** The cause: a
  `held` rule (v0.29) refuses its state's `release` only on the owner's machine (`charhost_thunk_setstate`: `local`);
  a remote copy runs the stock setState with no buttons, so its spin ends on the other screen. Design (generic: every
  host character with `held` rules):
  1. *Held record:* the owner's engine sends `(rule k, held 1/0)` on the state record's channel (the spawn-event
     channel, kind 11, a new sub 2, inside the state record's 8-a-second pacing): at the first refusal of a hold
     (held 1), every 0.5 s while it lasts (a keep-alive), and at the release (held 0).
  2. *Remote copy:* charhost keeps, per remote copy, the last held record (rule, held, time). The thunk treats a copy
     like the owner when the record says held and is under 1 s old: in the rule's state, its release is refused and
     the rule's motion starts when the swing plays (the same code with the record's bit for the button).
  3. *Fail-safe:* a lost release or a stale record (over 1 s, the owner gone, the copy out of the rule's state) lets
     the stock function run: at worst the copy ends the spin early, as today; it never spins forever.
  4. No script call is needed (the rules are data); `hod.is_replay()` stays as it is.
  **Built 2026-12-02 (request 7c session, Opus; not game-tested)**, with three changes to the design above:
  - *Not a new sub:* the game's handler skips its spawn block only for kind 11 **and** sub 1
    (`RESEARCH_BEHAVIOUR_FACTS.md` Q3), so sub 2 would spawn. The held record is kind 11 / sub 1 with **r9 = 0** and
    **r10 = the mod tag** (bit 15 set): r4 = rule | layout tag << 4, r7 = held (0/1), r8 = a sequence number (u8),
    f1 = 0. Every other reader skips it: mod messages and state records carry the mod tag in r9 (`ev_net_seen` and
    the state-record branch need bit 15 there), the compiled ports match ASCII pairs, the cast path passes sub 1 on.
    An older proxy on the other machine ignores it (its copies behave as before).
  - *Sent from the start of the hold, not the first refusal:* a refusal happens at the swing's end, and a record sent
    then reaches the copy after the copy's own swing has ended. The owner sends held 1 at its first update in a rule's
    state with the button down and the swing or the rule's motion playing, again every 0.5 s while that lasts, and
    held 0 once when it ends (retried while refused, until 1 s after the last held 1). Its own pacing: 6 held records
    a second per player (a tap costs two), apart from the state record's 8.
  - *The copy's let-go:* a copy in a rule's state playing the rule's motion with no fresh held record (held 1, at
    most 1 s old) requests the rule's release at its update, as the owner's let-go does; held 0, a stale record (over
    1 s), or none ends the spin there. A record is taken when its sequence number is newer (u8 window) or the last one
    is stale, so a reordered older held 1 never revives a released spin.
  Code: `charhost.h` (`charhost_held_out`, `charhost_held_copy`, `charhost_held_record`, `held_got`, the setState
  thunk's `got`), `bh_character.h` (`char_held_send`, `char_held_check`), `features.h` `behaviour_cast`. Test:
  `test_charhost` `test_held_record` (owner records, keep-alive, pacing; copy refuses while fresh, lets go after 1 s,
  at held 0, reordered and foreign records). Owed (game, user's OK): boot check of the dev DLL, then D7-4.
- **E. The Defensive Gear page's card slot (request 2): not found by static reading.** Every caller of the slot-icon
  function 823E0410 is one of the five icon columns `menu_icons` already hooks (823E6958 from 823E5950, 823EA810 from
  823E8F50, 823ED418 from 823ECAE0, 823F46A8 and 823F47C8 from 823F36F8; each loops slots 0-7 and draws slot 3 only
  while its screen's "Soma" byte is set). No other menu function reads those bytes or the character id for a Soma
  test before a slot 3 draw. The empty slot is likely the equipped item's icon or name (the item-category icon path
  in 823E5950 / 823F36F8 at the selected slot, or the item list 823EA968), not the slot icon. Owed (game, D7-5): open
  Alucard's Defensive Gear page with a card equipped and log which of these functions runs with slot 3 (a temporary
  hub row with a log line), then hook that one generically.
- Game checks owed (need the user's OK): boot check of the dev DLL first; D7-1 a cancelled whip and a cancelled
  weapon query hit nothing (an `attack` handler returning cancel, enemy HP unchanged); D7-2 `by` is the player for a
  thrown sub-weapon's hurt; D7-3 the camera box at the edges and with RS zoom; D7-4 two players (after D's build);
  D7-5 the Defensive Gear capture.
- Tests: test_bh_events (cancel answered, stops the chain, decided again; `by`), test_bh_game (`hod.camera` and nil
  without a stage), test_wasmcheck (the import table).

# Music: `hod.music`, `hod.music_now`, `hod.stage` (music zones session, 2026-12-02; the user's "a collision to change music"; Opus; built)

Research: `docs/research/MUSIC_SWITCH.md` (static reading of v0.6.0, not yet game-checked). Generic calls: nothing
in them knows about zones; the built-in game mod **Music zones** (`tools/modloader/builtin/music-zones/`) is their
first user.

- **`hod.music(cue) -> true | false | nil`** (WASM `music(cue ptr, n) -> i32`: 1, 0, -1): switch this machine's music
  to the track with that cue name (any track in the game's `bgmNN_def.dat`: a stage's, a boss's, a music pack's, a
  level's own; 1-63 of `[A-Za-z0-9_]`, else an error; a level's zones take at most 31, as the game's cue names). `true`: switching, or that track is already playing (then
  nothing happens: the game's own test, nothing restarts). `false`: the game has no such track. `nil`: not now (no
  stage music yet, the intro, a clear / game-over jingle, a switch still under way, or called outside a hook that
  runs game code); ask again later. The game's own switch (sub_82599F08 on the extra slot, put back after) fades the
  old cue out and loads the new one; one music bank at a time. At most 4 calls per mod per frame (more: `nil`).
  Each machine plays its own music: the call changes only this machine's.
- **`hod.music_now() -> cue | nil`** (WASM `music_now(dst, cap) -> i32` length, 0 none): the cue playing, being
  loaded or being switched to; nil during the intro or a jingle.
- **`hod.stage() -> name | nil`** (WASM `stage(dst, cap) -> i32` length, 0 none): the running stage's name, e.g.
  `"stage31_99"` (the stage list manager's current entry); nil between stages.
- Code: `features.h` `behaviour_game_music` / `behaviour_music_keep` / `behaviour_game_music_now` /
  `behaviour_game_stage_name`, `bh_game.h` `GameBridge::music` / `music_now` / `stage_name`, `bh_sound.h`
  `api_music` / `wapi_music` and the rest, `bh_api.h`, `tools/hodlib/wasmcheck.py`.
- Tests: test_bh_game (`test_music_lua`: true / false / nil, the cap, bad cues, no call outside a scope;
  `test_music_zones_script`: the real zones script, enter once, overlap order, walk-out keeps the music, "not now"
  retried, remote players never switch, a new stage).
- Game checks owed (need the user's OK): the proxy boot check; a zone switch; the "already playing" no-op; a boss
  fight starting during a zone's switch (the game ignores a switch while one is under way); `p.y` at the feet or the
  centre; two machines online.
- **2026-12-04 (game-checked; reserve session for the coordinator, Opus):** the switch now acts while the stage's own
  music plays (the game leaves its manager in state 2 then; `tools/hodproxy/musicstate.h`, MUSIC_SWITCH.md
  "States"): zone switch and the "already playing" no-op PASS in the game. `p.x` / `p.y` are the player's body
  box's centre (`sub_82448730`: the position +0x8D4 / +0x8D8 plus the middle of the box, +2432 left, +2436 top,
  +2440 right, +2444 bottom), and where the position sits differs per character (on a floor at 736: Soma 736,
  Alucard 711), so a thin zone along a floor missed. New player fields **`feet_x`, `feet_y`** (also
  `hod.get(p, "feet_y")`, WASM `get_num`): the middle of the box's bottom edge, the point the player stands on, the
  Level Editor's frame (`feet_x` = `p.x`; `feet_y` = position y + the box's bottom: 735 for Soma, Alucard and
  Jonathan in the game). The Music zones script (version 2) tests the feet, and falls back to `p.x` / `p.y` on a
  proxy without them (`hod.get` raises on an unknown field; `p.feet_x` would only be nil). A boss fight's own music
  starts with zones in the level (game-checked); walking into another zone during the fight switches it away.
  Tests: test_bh_game `test_music_zones_script` (a thin floor zone holds the feet, one at the centre's height does
  not), `test_music_zones_old_proxy`.
- **2026-12-05 (the user's request, from the 0.7.3 notes' known limit; reserve session, Opus):** a zone tested
  only the feet, so one at head or chest height, or reached by a jump, never switched. New player fields
  **`box_left`, `box_top`, `box_right`, `box_bottom`** (`hod.get`, `p.<field>`, WASM `get_num`): the body box
  in world pixels, the Level Editor's frame, the game's own sums (`sub_82448730`'s): the position +0x8D4 / +0x8D8
  plus the box +2432 left, +2436 top, +2440 right, +2444 bottom (`box_bottom` = `feet_y`; `x` / `y` are its
  middle). The Music zones script (version 3) counts a player as in a zone when any part of that box is
  (`box_right >= x`, `box_left < x + w`, the same for y: the box's edges are its last pixels), the last listed
  zone winning as before, so every zone that held the feet still switches. Falls back to the feet on a proxy
  without the box (2026-12-04's), and to `p.x` / `p.y` on an older one. Tests: test_bh_game
  `test_music_zones_script` (zones at the feet, the middle and the head switch; one ending just above the head
  doesn't; one beside the body once the box's edge reaches it), `test_music_zones_old_proxy` (both fallbacks).
  Game-checked 2026-12-05 (Soma, body box x -4..4, y -40..-1): a zone above the head switched on a jump while the
  feet stayed below it, one at chest height on walking in, none while standing under the high one
  (game-test-results.md).

# Dana's request 9: sub-weapons as Lua actors, `cast_fire` (HoD proxy session, 2026-12-02; `DANA_REQUESTS_START_HERE.md` item 9, third bullet; Opus; built)

Rusty's four sub-weapons were compiled shot modules (`dllshotSubRusty{Wing,Hour,Bomb,Shld}`, SWPN DLC rows 20-23,
items 0x623-0x626); compiled mod code is no longer allowed, so each becomes a script. Dana's module code was not
available here: the needs below come from her notes (`HoD_mod_updates_for_tools_dev.md`, "Rusty as a mod") and the
art (`PC98_RUSTY_FORMATS.md` 4: PAGE1 17-28 the bird, PAGE2 38-50 bursts, 51 the four-point star, 69-77 blades).

- **Gap list** (what a thrown sub-weapon as a Lua actor needs, and what the engine had):

  | Need | Call | Before this |
  | --- | --- | --- |
  | The mod's own row, no native object, MP and throw pose kept | `hod.claim_skill` / `cast` "handled" (the loader claims the mod's `item_slots` rows "refuse" until then) | had; indexes 0-65535 (rows 20-23 fine), `hod.add_mastery` / `hod.skill_power` take them |
  | **When and where the object appears** (the throw frame, the launcher's point, facing; nothing when the cast is cut short) | **`cast_fire`** | **gap**: a script could only guess a delay after `cast` and use `p.x`, `p.y` |
  | Move, terrain | Lua table in `after_update`; `hod.wall`, `hod.floor_push`, `hod.ceiling_push` | had |
  | Hits through the game's collider, once per enemy, homing | `hod.strike` (`key`, `repeat`, `target`), `hod.strike_touched`, the `hit` event's strike, `hod.nearest_enemy`, `hod.enemy_boxes` | had |
  | Damage from the row's own power at the cast's level | `hod.skill_power(p, "subweapon", index, level)` | had |
  | Art from her PC-98 sheets, spin, flip, bursts | `rom-sprite` `pc98-tbl` → `hod.sprite` + `hod.draw{angle, flip, scale_x}` | had (the `angle` option was not in the reference table Dana had; it is in §10.3 now) |
  | Sounds | `rom-sound` `pc98-voice` / `pc98-pps` → `hod.sound_bank`, `hod.sound` | had |
  | Mastery | `hod.add_mastery(p, "subweapon", index, n)` | had |
  | Online | every machine runs the cast (and now `cast_fire`); hits only where `p.is_local` | had |
  | Time Slow, Shadow Dance (buffs, no actor) | `hod.modifier{stat = "speed"}`, `hod.motion_map`, `hod.weapon_clip`, `hurt` `{cancel = true}`, `hod.body_history` + `hod.body_sprite` | had (Dana's own mapping) |
  | `hod.claim_skill{kind = "subweapon"}` | a cast-kind name | **small gap**: claim took only 1-11, every other skill call names too; now both |

  Not needed: `hod.spawn_actor` (§5.6, never built). A Lua table drawn with `hod.draw` and hitting with `hod.strike`
  is what Nathan's DSS pool and the Familiars already do; a game object would add nothing a sub-weapon uses.

- **`cast_fire` (player, kind, index, level, x, y, dir)**, a notification. When a cast answered "handled" (a claim
  or a `cast` handler) reaches the skill-factory call its launcher makes (8246FB18, the call the factory hook skips
  for it: features.h `behaviour_factory`), the engine queues `cast_fire` to that player's drain. `kind` / `index` the
  launcher's (+0x8C, +0x88: the cast event's numbers), `level` 0-based (launcher +0x94 - 1, the factory's r9), `x`,
  `y` the launcher's point (+0x48, +0x4C: 82448730's point for the player, with the y shift the launcher applies while the player component's state is 16:
  in the air, game-tested R9-4), `dir` 1 or -1 (+0x58 is the facing flag 8244CA98 stores from the player ctrl's
  vt+648: 0 right, 1 left; before 2026-12-04 it came out 1 both ways). The game makes the object inside the cast
  (8244CA98 runs the launcher's factory call at once), so `cast_fire` comes in the cast's own frame. Every machine
  that ran the cast gets it (a remote player's copy too: its replay makes the same launcher). None for a native cast (its object's own
  `spawn` event is there), for a point that isn't finite, or for an object the engine has no handle for. Filter `kind`
  (1-11 or a name) and `index`, as `cast`; no `miss=` (not blocking). Class DC_NOTE; a notice of an ended stage is not
  delivered. WASM `v(iiiiFFi)`. Deferred notices now carry up to 7 arguments (`kDeferArgs` 5 → 7).
  The native object is already skipped when the notice is queued: a notice that never arrives (the stage ends
  first, a full queue, a lock busy past the stage) means that throw makes nothing. Rare; no retry.
  A handled cast still costs its MP, like the sub-weapon it replaces; a script that wants it free refunds it with
  `hod.restore_mp` (coordinator 2026-12-04).
  Every player cast goes through this launcher: the factory's other callers are enemy casts (82252A68) and held items
  (824501D0 / 824504F0), which the `cast` event doesn't cover either.
- **Worked example:** `examples/lua/thrown_subweapon/` (main.lua + README.md): a spinning star from PAGE2 thrown at
  `cast_fire`, hits once per enemy, bursts (PAGE2 40-43) on a wall, a floor, its first hit or after 1 s; the README
  has the manifest pieces and how each of Rusty's four maps onto the calls.
- Tests: `tools/hodproxy/tests/harness/test_bh_castfire.cpp` (24: delivery at the drain, the arguments, the filter, nothing for
  a NaN point / unknown object / a mod that is off / an ended stage, WASM signature and arguments, the claim's kind
  names, the example script loaded and run 70 updates); `run_all.ps1` suite `castfire`.
- **Game checks** (2026-12-04, stock Simon, Ch1; game-test-results.md): R9-1, R9-2 PASS (after the proxy fix
  ac10d45: no native object, one `cast_fire` per throw at the player's point). R9-3 PASS by construction: `cast` and
  `cast_fire` came in the same frame on all 11 casts, so there is no frame for a hit to cut. R9-4: state 16 is the
  air (a jump: 11 take-off, 14 rising, 16 in the air, 17 landing; crouching is 7/8, and a crouch cast stands up
  into the throw state 23); the point is the player's own `p.x`, `p.y` in all three (dy 0). R9-6 PASS after two
  fixes: `dir` (left throws flew right) and the example's hit test (`hod.strike_touched` stayed false on every
  strike although the strikes hit; the example now uses the `hit` event's strike). A wall stops it, each enemy is
  hit once per throw, `add_mastery` fires the `mastery` event. Still owed: R9-5 (two machines).
- **`hod.strike_touched` fixed (2026-12-04):** it was never set in the game: the attack thunk's resolve read the
  registration id +0xAC after the collider's +0x10 step (82482128) had set it back to -1 (and a resolve right after
  the submit met nothing either). Now the proxy's enemy-HP hook marks the strike whose collider took HP (the hit
  event's strike): `strike_touched` is true from the script's next update while the strike's slot lives. A contact
  that takes no HP (a guard, the repeat window) doesn't count. Game-tested on a penned enemy; test_bh_char.

# Equipment moves: `air_jumps`, `backdash` and `kick` modifiers (equip-move session, 2026-12-03; Dana's equip/de-equip question; Opus; built)

Dana asked how equipment scripts can change the jump, the dive kick and the backdash (move speed and a slide already
work). What the API had: `stat = "jump"` (v0.25: the take-off velocity of the ground and air jump). Missing: the
number of air jumps of an ordinary (base-game) character (only a host character had `move.air_jumps_max`), the
backdash and the dive kick (both use constants of their own: `speed` and `jump` scale neither). The user (through the
coordinator): extending the API is expected. Three new `hod.modifier` stats, all generic (no character named), all
the game's own values or fields:

- **`stat = "air_jumps"`** (WASM `modifier` stat **11**): the air jumps p gets before landing. The chain starts from
  the module's native count (the charhost template's `aj_native`: 1 in all 12); the result is rounded and held at
  0..`aj_max` (3). `add = 1` gives a triple jump, `scale = 0` (or `at_most = 0`) none.
- **`stat = "backdash"`** (WASM stat **12**): the ground backdash's speed in percent of stock (100 in; `scale = 1.5`
  is 1.5x; distance follows the speed). The air move on the backdash button (Richter's 39) is not covered.
- **`stat = "kick"`** (WASM stat **13**): the dive kick's speed in percent (both axes scaled, so its angle stays),
  k = result / 100 held at 0.1-4 (a kick never stops in the air). The bounce after a hit and the landing are unchanged.
  Who may kick: `can_kick` (the next section).
`source`, `weapon` are refused as for the other stats. Like speed and jump: every machine, every player's copy.

**How (features.h `behaviour_move_before/after`, around the module update 82447D40, bh_move.h):**
- **air_jumps:** the engine counts the enters of the air-jump state (template `aj_state`, 12) since the last reset
  state (`aj_reset`, landings 17/18), the counter a host character's `move.air_jumps_max` already uses (charhost.h
  `charhost_after`). After an enter while the count is below n it writes the air-jump byte ctrl+598 = 0 (one more
  allowed); for n = 0 it writes 1 on the enter of a take-off state (`aj_takeoff`, 11/15). An enter is a state number
  change since the player's last update or its time going back inside this one (re-entering 12 from 12 counts). A
  record unseen for 1 s starts again from 0 (a new stage; a pause in mid-air longer than that gives the count back:
  **Landing reset (fix 2026-12-04, a player's report "the extra jump stops"):** the count is also given back on every
  update that ends on the ground (air mode ctrl+308 0 or 1) or in water (ctrl+724), not only on states 17/18. The game's
  landing helper (Soma 830ABB10, Alucard 8301D020) clears the byte on every landing but enters 17/18 only when no air
  attack runs and no horizontal key is held; holding forward it enters 21, a hurt landing goes through 19/20, an air attack
  lands without a new state. With the reset list alone the count stayed at n and only the native air jump was left.
  minor). The game's own rules stay: landing stores 0, and in water TryDoubleJump allows a jump whatever the byte
  holds. Players: a base-game character whose ctrl vtable and module match a charhost template (vtable at the
  template's rva in a 64 KB-aligned module, state-object constructor and TryHurt fingerprints, `charhost.h
  base_template`). A host character's seat (ids 12-15, or a player charhost knows) is left alone; an unknown module:
  nothing.
- **backdash:** every module's ground backdash (state 6) computes its speed and slow-down from
  `((body+400 * 0.01 + 1) * body+316) * its own constants`, in its enter and again in its update (Simon 835B8710 /
  835B8848, the same 0.01 constant as the walk's). Scan 2026-12-03 of the 12 modules' generated code: +400 is read only
  by that enter/update pair in each module (reached from state 6 directly or through the character's own wrapper:
  Soma's update, Charlotte's update, both of Shanoa's) and stored only by the body constructor's zeroing. So +400 is a
  free percent field like the walk's +388: before the update the engine writes +400 so the percent is the chain's
  result (input 100 + +400, clamped 0-1000 %) and puts the old value back after (unless the game changed it).
- **kick:** the dive kick (state 22, air mode ctrl+308 = 3) sets vx (+-260, or the stick's share) and vy (+450) once
  in its enter, with gravity and acceleration 0, and keeps them until a hit (the bounce, -300) or the landing (Simon
  835B98A8 / 835B9AC0; Soma, Jonathan, Charlotte in `CHARLOTTE_DIVE_KICK.md`). After the update that entered state 22
  (number changed, or its time went back) with air mode 3 and vy > 0, vx and vy become k times themselves (the
  enter frame's own step at the old speed is not redone: (k - 1) x 7.5 px at most at 60 fps).
- **The fall cap (FAIL EM7, runner 23, 2026-12-03; fixed after):** every module's shared body step (Simon 835B5B20)
  moves the body by the old vy (+332 += vy x dt), then stores vy + ay x dt and, above the module's cap (Simon
  835A1D98 = **480.0**), stores 480 and ay 0. vx has no cap. So a kick scaled past 480 (k > 1.067) kept its speed for
  one frame, then fell at 480. The engine keeps w = k x the entered vy per player and, after every later update of the
  same kick (still state 22, air mode 3), writes w back when the game left 0 < vy < w (`bh_move.h`
  `move_kick_follow`); vy <= 0 (the bounce), leaving the kick, or the modifier gone ends it. Each frame then moves at
  w (the step uses the vy we wrote). The shared cap is never changed (it is every fall's cap).
- Tests: `test_bh_rules` (each parse and chain, rounding and holds, the air-jump counter for 0, 2 and 3 and the
  landing reset, the +400 field value, kick's k; no `source`). Proxy compile: `check_proxy.ps1`.
- **Game checks owed** (need the user's OK; none run): EM1 boot check; EM2 Soma (or Simon) with `air_jumps add = 1`:
  three jumps before landing, then again after landing; EM3 `air_jumps scale = 0`: no air jump after the ground jump
  or off a ledge, but still in water (the game's rule); EM4 withdraw mid-air: the native count from the next landing;
  EM5 Charlotte with the triple-jump mod on and `air_jumps add = 1` (both free the byte: note what happens); EM6
  `backdash scale = 1.5` on Simon, Soma, Charlotte, Shanoa: distance about 1.5x (log body+336 per frame), the walk
  unchanged; EM7 `kick scale = 1.5` on Soma and Jonathan: the dive 1.5x as fast at the same angle (straight and
  diagonal), the bounce on a hit unchanged; EM8 two machines: a remote copy's extra jumps, backdash and kick look the
  same.

# Equipment moves 2: `can_kick` and `air_backdash` (equip-move session, 2026-12-03; the user: "letting other characters kick, and a backdash in the air"; Opus; built)

Two more `hod.modifier` stats, generic (no character named), the game's own code and values:

- **`stat = "can_kick"`** (WASM stat **14**): may p dive kick. The chain starts from the character's own answer, 1
  or 0; a result of 0.5 or more lets p kick. `add = 1` lets Charlotte or Yoko kick, `scale = 0` stops any character.
- **`stat = "air_backdash"`** (WASM stat **15**): the backdashes p gets in the air before landing. The chain starts
  from 0; the result is rounded and held at 0-3. Each one is the ground backdash's push (with the `backdash` percent).

**Engine facts (scan 2026-12-03 of the 12 modules' generated code and images):**
- Every module has TryJumpKick (Simon 835BCF00, Soma 830AB978, ... Yoko 8340D008), called from four or five air
  states: ctrl vtable entry 150 (vt+0x258) answers whether the character may kick, then ctrl+598 != 0 (after the
  double jump), Down held, ctrl+724 == 0, !vt[42], setState(22). Entry 150 is a `li r3,N; blr`: **N = 1 in ten
  modules, 0 in Charlotte's and Yoko's.** So ten characters already kick; Charlotte and Yoko have the code but answer 0.
- Kick art: motions 45/46 (straight, diagonal). Charlotte's still hold Jonathan's 30/29 (no attack box in her sprite:
  the kick moves but doesn't hit or bounce); the Mod Loader's `charlotte-jump-kick` gives her frames and switches her
  answer to 1 for everyone. Yoko's hold her own 22/21 (not checked for an attack box).
- The backdash button is bit 0x200 of the input object's pressed word (+4) in all 12 (TryBackdash, Simon 835BD018:
  !vt[42], setState(6)); Richter also starts his own state 39 with it.
- The ground backdash's enter stores vx = -3 x base and ax = 9 x base on its state object (base =
  (body+400 x 0.01 + 1) x body+316; -3 and 9 in all 12), and its first update copies both to the body (+336, +344),
  negated when ctrl vtable entry 162 (ctrl+592 in all 12, the facing) answers 1, not at all above 1. The air states'
  drift (Simon 835BC9A0) leaves the stick alone while ax != 0 and runs the backdash's own slow-down (835BC928: vx +=
  ax dt, both 0 once vx crosses 0); the fall enter keeps vx/ax (a jump out of a backdash carries on natively).

**How (features.h, bh_move.h):**
- **can_kick:** for a base-game player with a live can_kick modifier, the before-update hook points the module's
  entry-150 word at a thunk (`behaviour/can_kick`; hubcore::wr_image, as the `held` rules' setState word) when it
  holds a stock `li r3,0|1; blr`, remembers N, and stores the player's answer (the chain from N) by ctrl. The module is
  shared by every player of that character, so the thunk answers per ctrl: the stored answer (kept 0.5 s, refreshed
  each update; removed at once when the modifier goes) or N. The word stays on the thunk (it answers N with nothing
  live); a module loaded again holds its stock word and is pointed again. A word that isn't stock (another mod's
  function) is left alone and logged: can_kick does nothing for that character. Charlotte with `charlotte-jump-kick`
  on: her word holds the mod's `return 1`, a stock shape, so her N is 1 (`scale = 0` stops her).
- **air_backdash:** after the module update, for a base-game local player (ctrl+556 = 1) in air mode 2 (rising) or 3
  (falling; FAIL EM13, runner 24: Simon's jump is mode 2 in states 11/14 and 3 in 16, so a mode-2-only check missed
  every press while falling) whose update neither left nor re-entered its state (a native use of the button,
  Richter's 39, wins), not in the dive kick (state 22, also mode 3 with +608 = 6), not attacking (+608 = 6, as the
  kick's callers check), out of water (+724 = 0), not in a hurt or the death state (template lists), on a press of
  0x200 while the count since the last time on the ground (air mode 0/1) is below n: body vx and ax get the ground
  backdash's values (facing from ctrl+592; the backdash percent the `backdash` stat set for this update). The player
  keeps the air state and its animation; gravity goes on. Remote copies: their owner's position.
- Host characters (seats 12-15) are left alone by both (their own states and rules).
- Tests: `test_bh_rules` (parse, chains, the 0.5 threshold, scale 0, the push values for both facings and +400, the
  per-landing count, an unknown stat still raising). Proxy compile: `check_proxy.ps1`.
- **Game checks owed** (need the user's OK; none run): EM9 boot check, the `can_kick` install log line;
  EM10 Yoko and plain Charlotte with `can_kick add = 1`: the dive after a double jump with Down + Jump (note the
  animation; no hit expected without kick frames); EM11 Charlotte with `charlotte-jump-kick` and a second player's
  Charlotte with `can_kick scale = 0`: only the first kicks; EM12 Soma `can_kick scale = 0`: no kick, the double jump
  still works; EM13 Simon and Richter with `air_backdash add = 1`: one push back per jump, rising or falling (state 16:
  its update 835B7E00 runs the drift 835BC9A0 through 835B7A58), none in the dive kick (Richter's own air move still
  his), the push ends as the ground backdash's, a second press does nothing until landing, the walk and the ground
  backdash unchanged, a landing mid-push leaves no drift (body+344 back to 0, as after a jump out of a ground
  backdash); EM14 `air_backdash` with `backdash scale = 1.5`: a 1.5x push; EM15 two machines: the remote copy
  follows.

# Equipment moves 3: host characters, and Down + Jump with air jumps left (2026-12-04, Opus; built)

The sweep's #299 (game test 2026-12-04) found that `air_jumps`, `can_kick` and `air_backdash` did nothing on the Axe
Armor host (seat 13), and logged nothing. The same modifiers pass on stock Alucard. They did nothing because the
three skipped host seats on purpose: the sections above say "a host character's seat is left alone". This section
replaces that rule.

- **Host characters get all three.** A host's clone runs its template module's code. charhost's seat check proves
  this: the ctrl vtable sits at the template's rva, and the constructor, TryHurt, no-floor and martial-query
  fingerprints match. So the template's air-jump, take-off, landing and hurt states and its entry-150 word are the
  clone's own. `features.h behaviour_move_tmpl` returns the base template for a base-game player and the seat's
  template for a host whose clone passed the check, then runs the same code as for base-game players. The checks:
  same ctrl vtable, the clone's base recorded by the check, `ok`.
  - `air_jumps`: the chain starts from the host's own `move.air_jumps_max` when its mod sets one, else from the
    template's native count. While the modifier is live, `charhost_after`'s own counter stays out of the way
    (`behaviour_air_jumps_owned`), so only one counter writes ctrl+598.
  - `can_kick`: the clone's own entry-150 word goes to the thunk, as a base module's does.
  - `air_backdash`: uses the template's hurt and death states.
- **Never silent.** Each case below logs one line per (ctrl vtable, stat): `behaviour: <stat> modifier: host
  character seat N (ctrl vtable X): ...: no effect on its players`.
  - A host whose seat no loaded mod names.
  - A host whose clone failed the check.
  - A template without an air-jump state (`air_jumps`; none of the 12 today).
  - A base module that no template matches: `base_template` already logs this.
  - A word that isn't a stock `li r3,N; blr` (`can_kick`).
- **Down + Jump with an air jump left (decided, Opus, copy the engine).** In every module, TryJumpKick runs before
  TryDoubleJump. The kick needs ctrl+598 set ("the double jump was used"); the air jump needs it clear. `air_jumps`
  writes 0 after each air jump while more are allowed, so the kick could never start until the last air jump
  (#299's side effect on Alucard). Stock rule: after the double jump, Down + Jump kicks; before it, Down + Jump
  double jumps (598 is still 0). That rule is kept for any number of air jumps:
  - **No air jump used yet:** Down + Jump takes the air jump, as stock.
  - **At least one air jump used (counted since the last reset state):** Down + Jump kicks whenever the character may
    kick. Jump without Down takes the next air jump.
  - **Implementation:** `behaviour_kick_gate`, before the module update. Conditions: the local player (+556 1), not
    attacking (+608 6), +724 clear, the byte 0, Down held (input +0 bit 8), Jump pressed (+4 bit 0x10), at least one
    air jump counted, and entry 150 answering 1 (the can_kick modifier's answer included; a non-stock word: no).
    The gate writes 598 = 1 for that update. After the update the byte goes back to 0 unless state 22 (the kick)
    started, so the air jumps left stay for after the bounce.
  - **Rejected: "Down + Jump always kicks when the character can kick".** It changes stock play: with no air jump
    used, it would kick before the double jump, which the game never allows.
  - **`air_jumps` = 0:** 598 is 1 from take-off, so Down + Jump kicks on the first jump. That is the engine's own
    gate, with no double jump to wait for.
- **Game checks owed:**
  - EM16: the Axe Armor host with `air_jumps add 1`, `can_kick` and `air_backdash`: a third jump, the kick, one air
    backdash, and the install lines in hodproxy.log.
  - EM17: Alucard with `air_jumps add 1`. Down + Jump before any air jump: an air jump. After one: the kick. Jump
    alone after one: the second air jump.
  - EM18: a host whose clone fails the check: the log line, nothing else changes.

# Debug view: `hod.key`, `hod.collision_boxes`, `hod.cells`, `hod.cell_runs`, `hod.cell_mask` (2026-12-03, Opus; built, not tried in game)

Generic calls for mods and tools that show what the game is doing (the built-in Hitbox overlay is the first user).
Design and the reasons: `docs/research/HITBOX_OVERLAY_DESIGN.md` §2. Code: `behaviour/bh_debugview.h` (Lua calls),
`behaviour/bh_colview.h` (the capture table), `tools/hodproxy/colview.h` (two hook rows inside the collision lock,
order 96, at 823C4C40 and 823C5098, installed only when a mod's Lua names `collision_boxes` or its WASM imports it; the
shape-mask bridge). WASM imports with the same meaning (Lua/WASM parity, user 2026-12-03; buffers are the caller's, as
the other imports; the same costs; an unknown key or a buffer outside the memory traps):
`key(name, len) -> i32` (1 held, 0 not); `collision_boxes(dst, max) -> i32` (≤1024 boxes, 20 f64 each: kind 1 rect /
2 circle / 3 quad, x0, y0, x1, y1, cx, cy, r, flags, list, query 0/1, owner 0 other / 1 player / 2 enemy, then the
quad's 8 numbers or zeros); `cells(x0, y0, x1, y1, dst, max, rect) -> i32` (one byte per cell, row-major, ≤ max ≤16384
cells, the bottom rows cut; rect i32[4] = cx, cy, w, h; the count, -1 for nil);
`cell_runs(x0, y0, x1, y1, classes, dst, max) -> i32` (classes 256 bytes; dst i32[4] per run: cx, cy, n, code; ≤ max
≤4096; the count, -1 for nil); `cell_mask(x, y, rows) -> i32` (0 nil, else kind + 1 (1 solid, 2 platform, 3 hazard,
4 hazard-platform) | 0x100 for water; rows i32[16], the top row first). `ceiling_push(x, y) -> f64` (NaN for nil, as
`floor_push`) joins them, the last Lua-only terrain call.

- **`hod.key(name) -> bool`**: held now (a key: or tapped since the last read, so a tap shorter than a frame counts once; best effort, as GetAsyncKeyState's low bit is shared by every reader in the process) and, for a key, the game window in front (the foreground window's process is the game's). A pad button needs no window focus (2026-12-05): it reads the pads this copy reads (`padmap::reads`): with the pad option `HOD_PAD=<n>` only pad n (with `<n>f` only while the window is in front or the launcher's owner block names this copy), without it any XInput pad 0-3, as the game itself reads pads in the background.
  Keys by name (F1-F24, letters, digits, NUM0-9, SHIFT, CTRL, ALT, SPACE, TAB, ENTER, ESC, BACKSPACE, INSERT, DELETE,
  HOME, END, PAGEUP, PAGEDOWN, arrows) and XInput pad buttons (PAD_A ... PAD_RS, the pads this copy reads, as above). User32 and XInput
  are found at the first call (no link change, no hook). The script does its own edge detection.
- **`hod.collision_boxes() -> array`**: the last complete frame's registrations and queries (≤1024; one shape seen
  twice in a frame keeps its last place): kind, bounds, centre, `r` (circle), `quad` (8 numbers), the raw `flags`,
  `list` (the request's byte +8), `query`, `owner` ("player" / "enemy" / "other" from the owner's object +8 bits 0x2 /
  0x4). A call arms the capture for 0.5 s; unarmed, the rows cost one atomic load. Records are copied from the shape
  (no game call) under a leaf SRW lock; the buffers flip on the engine's frame number.
- **`hod.cells(x0, y0, x1, y1)`** and **`hod.cell_runs(x0, y0, x1, y1, classes)`**: the cell read's codes over an area
  (≤16384 cells), raw or merged natively into row runs by the script's 256-byte class string (0 out, 1-127 merge,
  128-255 per cell; ≤4096 runs), so no script loops over cells.
- **`hod.cell_mask(x, y)`**: a `collision_shapes` cell's kind, water and 16 row masks from the stage's published
  shape table (`Shape::mode`); nil for stock cells.

Tests: `tools/hodproxy/tests/harness/test_bh_game_debugview.inc` (suite `game`: the table, key names, runs, the Lua calls, the
Hitbox overlay script on the mock map); `tools/hodproxy/tests/harness/test_bh_parity.cpp` (`build_parity.cmd`; the WASM imports
through a real module on a mocked stage, 27 checks, the same on the compiled tier with `run_aot.sh parity`).
**Owed (game, runner):** boot check; the overlay's checks (design §4); a WASM module's debug-view calls.

# Lua/WASM parity: the host-character, enemy and shot calls and events (2026-12-03, Opus; built, not tried in game)

The user: "All calls should be available in both lua and wasm". After the debug view (above), the calls that were
Lua-only become WASM imports with the same rules and costs (`bh_character_api.h`, `bh_game_api.h`; wasmcheck.py's
table follows). Tables become arguments; "not given" is NaN (numbers) or -1 / 0 (integers); a refusal Lua raises traps.

- **Host characters:** `set(p, name, len, v) -> i32` (char_field_set: hod.set's rules; a refusal logs why and traps),
  `character(p, dst, cap) -> len` (0 nil; copied when it fits), `grounded(p) -> i32` (1 / 0, -1 nil),
  `native_off(p, group, len, off) -> i32` (a group the host lacks traps), `motion_map(p, pairs, n) -> i32` (n i32
  pairs {motion id, anim}, n 0-16, n 0 = nil: all back), `mute_native_voice(p, on) -> i32`. `get_num` reads the host
  fields as hod.get does (char_field_get). hod_state / set_state / play_motion / facing / is_replay were there.
- **Enemies and shots:** `enemy_move(e, vx, vy)`, `enemy_kill(e)`, `enemy_boss_start(e)`,
  `enemy_shot(e, id, category, x, y, power, attributes, marker)` (x, y NaN: the enemy's position),
  `enemy_sprite(e, has, anim, flip, shown, palette)`, `shot_move(s, vx, vy)`, `shot_place(s, x, y)`,
  `shot_end(s, die)`, `shot_mode(s, mode)` (0 its line's, 1 beside, 2 instead), `shot_keep(s, on)`,
  `shot_sprite(s, has, anim, flip, shown, rotation, scale_x, scale_y)` (has: SpriteSet's bits, SS_*),
  `spawn_shot(s, kind, id, x, y, dir, level) -> shot` (x, y NaN, dir 0, level -1: the shot's), `shot_owner(s) ->
  handle` (get_num can't return a handle), `decl_id(h, dst, cap) -> len` (the mod's own enemy or shot line's id).
- **Events:** WASM `on` takes `think` `v(iF)`, `dying` `i(i)` and `shot_think` `v(iF)`. ev_enemy_think /
  ev_enemy_dying / ev_shot_think build one mod's chain from its Lua handlers (with their filter) and its WASM handlers
  (no filter: every declaration of the mod; `decl_id` tells them apart), by (order, seq). A dying answer is -1 (none)
  or ticks (0-1800) | 0x10000 (template beside) | 0x20000 (instead), as Lua's table.
- **Events, stage 4:** WASM `on` also takes `spawn`, `remove`, `death`, `revive` `v(i)`, `hit` `v(iiFi)` or `v(iiFii)`
  (attacker or 0, target, hp_lost, elements; the 5-argument form also the strike that made the hit or 0, v0.40), `character_spawn` `v(i)`, `state_enter` / `state_exit`
  `v(ii)` (p, state: a native number, a script state as -(index + 1)), `land` `v(i)` and `display` `v(iiii)`
  (p, state, a, b; -1 for nil). The object events reach every WASM handler (Lua's `kind` filter has no WASM form:
  the new import `kind(h) -> i32` answers 1 player, 2 enemy, 3 actor, 4 shot, 0 nil or gone); the character events
  go to the mod's own character's players only (char_emit, bh_character.h; no player / character filter).
- **Events, stage 5 (the answered ones, input, draw_body, net):** WASM `on` also takes `hurt` `v(iiFiii)` (target,
  source or 0, amount, elements, status, by or 0), `attack` `v(ii)` (player, hit or 0), `mp_gain` `v(iFi)` (player,
  amount, source), `mastery` `v(iiii)` (player, kind, index, points), `input` `v(iiii)` (player, held, pressed,
  released) and `draw_body` `v(iii)` (player, frame, palette; only in hod_init, a lossy notice at the player's drain as
  Lua's). A WASM handler answers with the new import `answer(key, len, f64) -> i32`, one call per field of Lua's answer
  table: hurt `amount`, `cancel`, `strip_status` (a mask), `absorb` (the target's declaring mod only, else 0); attack
  `add_elements` (a mask), `scale` (0-1000, each call multiplies), `cancel`; mp_gain `amount`; mastery `points`
  (floored, 0-99999); input `buttons`, `pressed`, `released`, `consume` (pressed / released only with buttons, as Lua's;
  the order of the calls doesn't matter). Booleans are 0 / 1. It returns 1 taken, 0 a value the event ignores (Lua
  ignores the same ones), and traps outside such a handler or on a key the event lacks. The answers go to a copy of the
  event's state that is taken only when the handler ends cleanly (a trap after an answer changes nothing), on the
  ev_block chain's order with the Lua handlers (bh_events.h `BlockSpec::wasm_answer`; input: `input_answer`). Why an
  import and not the handler's result: the answers are several fields of mixed types, and the return value is one i32 /
  f64; the import keeps Lua's field names. Masks are numbers only (Lua also takes lists of names).
- **net, stage 5:** the new import `net_on(name, len, fn, order) -> i32` is `hod.net.on`'s form: fn `v(ii)` (sender,
  value) gets the mod's own messages of that name. The object queue's net event now carries the tags as a third
  argument that only WASM's filter reads (ev_wasm_run checks the mod's tag and the handler's name tag; Lua handlers still
  get 2 arguments). `on("net")` stays refused (as Lua's `hod.on("net:")` outside `hod.net.on`).
- **WASM `on` refusals as Lua's** (stage 5): state_enter / state_exit need a host character in the mod, think / dying
  a declared enemy, shot_think a declared shot. Lua's `miss=` on `cast` / `item_use` / `pickup` is the import
  `on_miss(name, len, fn, order, miss) -> i32` (v0.40; hod_init only; miss 0 native, 1 handled, 2 refuse).

Not given to WASM, on purpose: `hod.vars` (Lua-side storage per handle: a module keeps its own in linear memory);
`hod.clamp`, `hod.lerp`, `hod.dist`, `hod.dump` (language helpers); `get`, `assert`, `send`, `bytes`, `suppress`
have their WASM forms under other names (`get_num`, `debug_assert`, `net_send`, `bytes_len` / `bytes_read`,
`input_suppress`). Not in WASM because the engine never emits it (for Lua either; `hod.on` takes the name):
`character_off`. It joins WASM when its hook exists. (`subweapon_cost` was built in v0.35: both languages.)

Tests: `tools/hodproxy/tests/harness/test_bh_char.cpp` (the host calls from `wasm_test/charmod.c`, 166 checks with the rest),
`test_bh_game_enemy_w.inc` in `test_bh_game.cpp` (`wasm_test/enemyw.c` on the enemy mocks); stage 4: the character
events in `test_bh_char.cpp` (170 checks), the object events in `test_bh_events.cpp` `test_wasm_objects`
(`wasm_test/objmod.c`, 176 with the rest); stage 5: `test_bh_events_answers.inc` (`wasm_test/ansmod.c`: every answer
key, input's order, draw_body's drain, net_on's tags, a trap after an answer; 202 checks with the rest, the same on the
compiled tier). In-game proof mods: `behaviour/proof/proof-wasm-parity` (`wasm-parity`: the debug view, the object and
answered events, input, draw_body; `wasm-host`: the host-character calls and events; `wasm-enemy`: a declared Bat
clone and shot clone's think, enemy_move, enemy_shot, dying and shot_think, shipped as the test mod
`tools/make_test_wasm_enemy_mod.py` writes), which also load on the mocks (`test_wasm_parity_proof`,
`test_wasm_host_proof`, `test_wasm_enemy_proof`). **Owed (game, runner):** the three proof mods' lines (their
README); net delivery (two machines).

# Equipment effects: an overview, and the body tint (equipment-effects session, 2026-12-03; the user: "can our custom equipment have many different types of special effects?"; Opus; built)

**Answer: yes.** A mod's own item (`item_slots`, kind `armor` or `weapon`) does nothing by itself beyond its row's
own numbers; its special effects are a behaviour script that sees the item worn (`hod.get(p, "equip.<0-14>")` is the
item id in that slot) and turns effects on and off. What such a script can do today:

| Kind of effect | How | Notes |
| --- | --- | --- |
| Stats | `hod.modifier{player, stat = "str" \| "int" \| "def" \| "lck" \| "atk", add, scale}` | one per stat: lowering "all stats" is one modifier each (the Prismatic Plodders example) |
| MP | `stat = "mp_regen"`, `"mp_gain"` (by source); the `mp_gain` and `subweapon_cost` events | `stat = "subweapon_cost"` (v0.35; `item = id` limits it to one item) |
| Movement | `stat = "speed"`, `"jump"`, `"attack_speed"`, `"backdash"`, `"kick"`, `"air_jumps"`, `"can_kick"`, `"air_backdash"` | percent of stock, or a count; "Equipment moves" 1 and 2 |
| The game's armour abilities | `stat = "ability.<name or 1-43>"` (`ability.thief_ring`, `ability.master_ring`, `ability.spiked_boots`, ...) | stacks with what is worn; "Equipment abilities" below |
| Damage taken | `hod.damage_rule{target = p, when = {elements, status}, cancel \| scale \| set, strip_status}`; the `hurt` answer `{amount, cancel, strip_status}` | resistances, immunities, status protection; healing on an element is a `hurt` handler with `cancel` + `hod.heal` (the answer's `absorb` is for a mod's own enemies only) |
| Damage dealt | `hod.attack_rule{player, add_elements, hits, seconds}`; the `attack` answer `{add_elements, scale, cancel}` | elemental weapons, damage scaling |
| On hit / on hurt | `hit` event (attacker, target, hp lost, elements), `hurt` with `by` | life steal (`hod.heal`), mastery (`hod.add_mastery`), MP on hit (`hod.restore_mp`) |
| Status | `hod.has_status`, `hod.cure_status`, `hod.add_status` (poison, curse, stone; players, owner-only); on enemies a hit's status bits: `hod.attack_rule{add_elements = {"poison"}}`, `hod.strike` `elements` | the game's checks hold (immunity `ability.38`-`40`, each enemy's own table); always poisoned / cursed while worn: `ability.fools_tablet` / `skull_ring`; "Statuses inflicted" below |
| Own attacks and objects | `hod.strike`, `hod.spawn_shot`, `hod.cast_skill`, `hod.solid_box` | auras, retaliation, platforms |
| Looks | `hod.draw` (sprites before / after the body, tint, additive), `hod.body_override` (frame map, palette row, `palette_of`, hide, **`tint`**: below), `hod.draw_quads` | glows, trails, recolours |
| Sound | `hod.sound`, `hod.sound_bank`, `hod.mute_native_voice` | |
| Timing | `hod.after`, `hod.every`, `tick`, `after_update` | pulses, cooldowns |

**Limits** (the pattern in "Equipment moves" §1 handles both): the `equip` event fires only for a change (an item worn
when a stage starts sends nothing), and modifiers, rules and body overrides made after the mod's load are stage rules,
dropped when the stage clears. A script checks what is worn in `after_update`, forgets its handles at `stage_start`,
and withdraws exactly its own handles when the item comes off.

**The gap filled here: a colour on the wearer's body.** Before this, a script could swap the body's palette row (a
row the character's `.col` has) or draw extra sprites, but not tint the body itself.

- **`tint`** in `hod.body_override(p, {..., tint = 0xRRGGBB})`, or `tint = {c1, ..., cN, period = seconds}` (1-8
  colours `0x000000`-`0xFFFFFF`, `period` 0.1-60 s, default 1): the body is drawn multiplied by that colour; with 2 or
  more colours the engine blends from each to the next and back to the first over `period` (a pulse, a rainbow),
  timed by the PC's clock, with no call per frame. White (0xFFFFFF) is the body as the game draws it. A bad colour,
  count or period raises.
- How: the body's own draw call (823D2648, `features.h` `behaviour_frame_draw`) takes the vertex colour in r8 as
  0xRRGGBBAA (the same argument `hod.draw`'s `tint` sets on its copies, `bh_art.h` `copy_draw`); the engine multiplies
  each of R, G, B by the tint's channel (`/ 255`, rounded) and keeps the game's alpha, so the game's own colour
  changes (a hurt flash, a fade) still show through. Every frame of the body, mapped or not; with `palette_of` too.
- It belongs to the body override: one per player per mod, the first mod in load order with one wins (v0.7 A), and
  `hod.body_override(p)` (no options) clears it with the rest. A stage rule like the others.
- WASM: `body_override_tint(body_override_palette's arguments, i32* colours, i32 ncolours, f64 period) -> i32`
  (`"i(iii*i*i*iF)"`); ncolours 0 = no tint; a colour past 0xFFFFFF or ncolours past 8 traps, and so does a period outside 0.1-60 with 2 or more colours.
- Code: `bh_rules.h` (BodyOverride `tint`, `body_tint_at`, `body_tint_apply`), `bh_rules_api.h` (the Lua option, the
  import), `bh_events.h` (`ev_body_override` / `ev_draw_body` give the tint), `bh_api.h` (the import), `features.h`
  (`behaviour_frame_draw`), `tools/hodlib/wasmcheck.py`. Tests: test_bh_rules (Lua and WASM, `wasm_test/rulemod.c`).
- **Owed in game:** the boot check of a proxy with it, then the Prismatic Plodders example
  (`examples/silly_soma_item`) on Soma: the pulse shows, the jump is about half as high, the stats drop by 1 on the
  status screen, all back when the boots come off, still on after a stage change.

# Scripted enemies online: the position record and `hod.is_host()` (online-sync session, 2026-12-04; `ONLINE_COOP_REPORT_2026-12-04.md` §2; Opus; answers E.2 for `instead` enemies)

**The problem [code].** The game runs every DLC enemy's think on every machine (`82252E88` -> s7 `vt+28`, no host
gate) and tells the module whether it is the host (`82254F80` -> s86 `vt+344`). The stock class code splits the work:
the host decides and sends type 10 (bosses) or type 15 (ordinary enemies: net id, time, packed position, action), and
the others apply it. A declared enemy with `"think": "instead"` drops the template's think, so that split is gone:
each machine runs its own copy of the script (its own wake, target, `hod.rand`), and only HP deltas (type 3) and
deaths (type 9) are shared. Position drifts apart, an enemy can fall or leap out of the arena on one machine only, and
a boss's local death there clears the stage early.

**Options weighed.**
1. `hod.is_host()` alone. Correct for a script written for it (decide on the host, send the choice with `hod.net`, as
   type 10 does), but it fixes no existing mod, and `hod.net`'s 4 sends a second can't carry positions.
2. A host-only `instead` think with nothing on the guests. Positions could be copied, but the guests' scripts would
   spawn no shots and make no strikes, and each machine decides the hits on its own player (type 0/1 records), so a
   scripted boss would be harmless to every guest.
3. The guest runs the template's stock think. Legion's guest half waits for type-10 messages that the host's script
   never sends, and its layers show Legion's animation numbers: Cerberus invisible (report §3a.2).
4. **Chosen: the host's position record, with the script still running everywhere.** The engine copies the type-15
   model's one shared part, the position, for every `instead` enemy. Each machine keeps running the script, so its
   attacks, shots, strikes and sounds still happen on every machine and still hit each machine's own player. The
   engine only steers the guest's copy to where the host has it. Plus `hod.is_host()`, so a mod that wants identical
   decisions can make them on the host and send them with `hod.net` (option 1 on top). This is the smallest change
   that makes position agree. Alive state then agrees through the game's own type 3 and type 9.

**OE-1 Who is host.** The game's own check (the enemy-switch update `sub_8238F0A8` at 8238F1D0-8238F1F4), three
read-only calls, each result's low byte tested as the game's `clrlwi.` does: `8243F6D0()` (non-zero: an online session
with more than one member; offline and solo give 0) and, only then, `me = 82441B00()` (the local session member's id,
non-zero on every machine in a session) and, only when `me & 0xFF`, `82441F48(me)` (1 when that member hosts; it
doesn't check the member lookup, so never without both guards). The proxy asks every 500 ms from a local player's
update (whether or not any mod has enemies) and keeps one role: `offline` (not online), `host`, `guest`
(`esync::role_of`). Until the first answer the role is `offline`, which behaves like the host. (Fixed 2026-12-04 after
the release review: the first build took `82441B00()` alone as "host", so every machine was the host.)

**OE-2 `hod.is_host() -> bool`** (Lua; WASM `is_host() -> i32`): true offline and on the host, false on a guest.
Anywhere, no scope needed (it reads the kept role).

**OE-3 The record on the wire.** The spawn-event channel (`bh_net.h`'s carrier, kind 11 / sub 1, which spawns
nothing). The game queues it as a 20-byte entry in the player's vector `+2548` (`8244CA98`: r4 u16, r9 u16, r10 u16,
kind u8, sub u8, r7 u8, r8 u8, f1 as f32) and sends it in that player's record [code]. Fields:
- r4 = the enemy's net id (stand-in `+552`; the type-3/9 key; 0-4095: ids start at 0, the manager's counter `+648`
  reset to 0 by `sub_8224BA98` and handed out by the spawn `sub_8224C478`, stage placement `sub_822498E8` and the
  spawner `sub_822C69F0` (r7 = `manager+648` from `sub_8224C8B8`), so ids are unique in a stage and its first enemy
  has id 0: 0 is a real id, not "no id") | `0x8000` when the host's copy didn't move
  since its previous think ("still": the guest drops the old velocity, so a stopping charge doesn't overshoot);
- r7 = y's low byte, r8 = y's high byte (y in whole pixels, int16);
- f1 = x (pixels, f32);
- r9 = 0, r10 = `0x0E01`. A mod message's and a state record's r9 is a mod tag (bit 15 set), a held record's r10 has
  bit 15 set, and the compiled ports use ASCII pairs, so the pair (0, 0x0E01) belongs to this record only. An older
  proxy or an unmodded machine passes it to the game, where kind 11 / sub 1 spawns nothing.

**OE-4 The host sends.** Only while a declared `instead` enemy line exists. Every live (not dying) `instead` enemy line whose mod is on has its position noted by its
think on the host. A local player's update then sends at most **2 records a frame** (well under the 31 records
a packet holds), picking first the enemies that moved more than 2 px since their last record and were last sent at
least 100 ms ago, then any not sent for 2 s, oldest first. A still enemy costs one record every 2 s; Catacombs-sized
stages (59 scripted enemies) stay at 120 records a second at most, about 2.4 KB/s. Net ids above 4095 are not sent
(one log line).

**OE-5 The guest follows.** The record is kept per net id, stamped with this machine's time; the last two give the
host's velocity (when they are at most 1 s apart, a busy stage sending each enemy about twice a second; none after a
still record). In a guest's think thunk, after the script's think and before the
`after_think` lines, for an `instead` enemy that is not dying and whose record is at most 2.5 s old (a still enemy is resent every 2 s):
- the target is the record's position moved on by its velocity for the record's age (at most 0.25 s);
- error = target - the stand-in's position (`+88`, `+92`);
- over 160 px: the module's velocity (`+0xAC`, `+0xB0`, what `hod.move` writes) is set to error / dt (the think's
  frame time), clamped to 12000 px/s, so the game's own movement carries it there in one frame (walls still apply);
- otherwise velocity = the host's velocity + error x k, k = 8 a second or 1/dt if smaller (closes most of the gap in
  about 0.2 s, and never steps past it on a slow frame).
- So the game moves the enemy, as `hod.move` does: no position write, the template's own movement and collision.
  The script's own `hod.move` that frame is overridden. Its animation, facing, layers, shots and sounds are not.
- No record yet (the host lacks the mod, or the enemy was never sent): the script's own movement stands.
- Records are dropped at a stage change (the stage generation), and from a sender that isn't a remote player.

**OE-6 Unchanged.** Offline play, the host's own enemies, `beside` enemies (the template's own host/guest split
runs), shot lines, stock enemies and default chapters: no record is sent or applied. Dying enemies are left alone
(type 9 carries deaths).

**OE-7 Mods.** Nothing to change for existing mods; positions now agree. For identical attacks too, a script can
decide on `hod.is_host()` and send its choice with `hod.net` (at most 4 a second). Payloads stay untrusted.
(v0.74: decide on `hod.owns(e)` instead; on the proxy the owner is the host.)

**Owed (game):** the single-player regression check (no records offline; the CotM proof enemies as before), and the
two-machine check in `owed-game-tests.md` (Cerberus in the same place on both, one death, the chest only at the end).

# Equipment abilities: the game's own armour abilities by script (ability-grants session, 2026-12-04; the user: "Add this and any other accessory effects to be scriptable"; Opus; built)

**The gap.** A mod's item could change stats and moves, but not carry one of the game's own armour abilities (the
Thief Ring's drop boost, the Master Ring's mastery boost, the Spiked Boots' kick damage, ...) beyond the one its
guardset row names, and no script could add one. Research: `docs/research/EQUIPMENT_ABILITIES.md` (every ability id,
where the game sums it, where it is read).

**EA-1 The call.** `hod.modifier{player = p, stat = "ability.<name>" | "ability.<1-43>", add = n [, scale, at_least,
at_most, seconds, order]}` -> handle, like any modifier (`hod.set_modifier`, `hod.withdraw`). The chain starts from 0;
its result is the amount granted. WASM: `modifier(player, 16, id, add, scale, seconds, order)` (stat 16, source = the
ability id 1-43; another source traps). A name that isn't in the table, `ability.0` or `ability.44` raises.

**EA-2 What it does.** The grant goes into the game's own equipment sum (`8245AD10`, before the record is applied), by
the rule the game uses for a worn row of that id, so it stacks with what the player wears and every reader of the
total sees it (`82452ED0`, the status object's vt+340 in every character module, the record fields `8245B008` reads):
- **counts** (ids 10-14, 18: the rings and the Heart Brooch): `floor(n)` more, as that many more worn rings; the total
  is held at 6;
- **highest / lowest** (1 run speed, 2 slide, 36 backdash: the highest of worn and granted; 30 Heavy Armor's slowdown:
  the lowest);
- **day/night stones** (24, 25): the engine calls the game's own `8245ECE8`, which adds n to the five stats while the
  clock is in the stone's hours;
- **every other id**: n is added to the total.
- A value total is held at -127..127. A grant the game would skip for a worn row (0, NaN, the wrong sign: ids 20-22,
  27, 30 take negative values only, the others positive) is skipped.
- The worn-ring counters that don't read the total are hooked too: chests (`823AAC68` Thief Rings, `823AAD18` Soul
  Eater Rings; the game's cap of 2 kept) and heart pickups (`82382AF8` Heart Brooches, `82382BA0` Gold Rings).

**EA-3 When.** The engine has the game sum the equipment again (`8245ABE8`, as an equip change does) after a local
player's update in which that player's grants changed (made, changed, withdrawn, expired, or dropped with the stage).
Nothing is added in the special state (the game adds no worn armour then). Local players only: a grant on another
machine's copy is ignored (its owner's sum carries it). A stage rule like the other modifiers: the "Equipment moves"
§1 pattern applies.

**EA-4 Decisions (Opus).** (a) The boots' character mask (0x63F) is an equip permission, not part of the ability, and
no reader checks the character: a grant applies to whoever the script names (a Spiked Boots grant strengthens
Charlotte's kick). (b) The game's caps are kept where it has them (chests 2); counts get 6 (one per armour slot) and
values +-127 (another machine's copy of the record is filled from signed bytes) so a script can't push a total the
game never sees from armour. (c) Copy the engine: no reader is re-implemented; the grant is one more worn row.

| Name (`ability.<name>`) | Id | Kind |
| --- | --- | --- |
| `winged_boots` | 1 | highest (running speed) |
| `slick_boots` | 2 | highest (slide) |
| `spiked_boots` | 3 | value (kick damage) |
| `combo_boots` | 4 | value (kick damage per bounce) |
| `gambler_glasses` | 5 | value (no reader found) |
| `chaos_ring` | 6 | value (MP recovery) |
| `healing_mail` | 9 | value (HP while walking) |
| `soul_eater_ring` | 10 | count |
| `gold_ring` | 11 | count |
| `master_ring` | 12 | count |
| `miser_ring` | 13 | count (no reader found) |
| `thief_ring` | 14 | count |
| `astral_ring` | 15 | value |
| `astral_brooch` | 17 | value |
| `heart_brooch` | 18 | count |
| `hercules_ring` | 19 | value |
| `fools_tablet` | 20 | negative value |
| `skull_ring` | 21 | negative value |
| `tough_ring` | 23 | value |
| `sunstone` / `moonstone` | 24 / 25 | stats by the clock |
| `staurolite` | 26 | value |
| `feather_gear` | 27 | negative value |
| `impervious_mail` | 28 | value |
| `ancient_armor` | 29 | value |
| `heavy_armor` | 30 | lowest (negative) |
| `benten_raiment` | 31 | value |
| `spiked_mail` | 32 | value |
| `brilliant_mail` | 33 | value |
| `fury_plate` | 34 | value |
| `cape_of_invisibility` | 35 | value |
| `moonwalkers` | 36 | highest (backdash) |
| `blessed_ankh` | 37 | value |
| `dragon_helm` | 41 | value |
| `bloodstone` | 42 | value |
| `berserker_mail` | 43 | value |

Ids without a name (7, 8, 16, 22, 38-40) take `ability.<id>`; no base item has them. The value each worn item uses
(Spiked Boots 50, Astral Ring 30, ...) is in the research note's table.

**Can't be granted (or not shown to work):** Gambler Glasses and the Miser Ring: the total rises, but no reader of it
was found (the drop-chance display and the money-based attack may count worn items in code not found); owed a game
check.

**Code:** `bh_ability.h` (the rules, names, caps), `bh_events.h` `ev_ability_grants`, `bh_rules_api.h` (Lua, WASM
stat 16), `features.h` `behaviour_ability_sum` / `_keep` / `_count`. Tests: test_bh_rules (Lua, WASM, the rules).
Example: `examples/script_features/fused_ring` (a ring with Thief Ring + Master Ring).
**Owed (game):** the boot check; the fused ring on a local player: `82452ED0(player, 14)` and `(player, 12)` read 1
while worn (2 with a real Thief Ring) and 0 after it comes off; a penned enemy's drop roll and the mastery gain
`8245D008` read it.

---

# Statuses inflicted: `hod.add_status`, and poison / curse / stone on enemies by hits (status-infliction session, 2026-12-04; coordinator's brief, the Equipment effects gap; Opus; built; S1-S4 passed in the game 2026-12-04)

**RE (v0.6.0 TU2, generated code).**
- **Players: `8244DCA0(player, status 0-2, flag; f1)`** is one function for both directions. Flag 0 is the cure (the
  Remedy item, `hod.cure_status`). Flag 1 is the add path, which the game's incoming damage `8244BF10` calls for each
  status bit of a hit (0x4000 poison -> 0, 0x2000 curse -> 1, 0x8000 stone -> 2; f1 the hit's amount). The add path
  checks, in order: the player component's vt+168 and vt+156 refusals; the armour ability 38 + status (`82452ED0`: any
  non-zero total refuses, so `ability.38` / `.39` / `.40` are poison / curse / stone immunity); for stone the extra
  checks `82451E70`, the component state 30 and `82455910` (a place where stone can stand). Then it sets the timers
  (player +2812 + 4 x status, a float in seconds: poison **30 s** (TU2 constant `821BFA84`), curse **10 s**
  (`82103B00`); +2824 the poison tick period 1 s), makes the status effect (`8222D7B8`, kind 2 + status), plays the voice (323 poison,
  181 otherwise) when the player didn't already have it and the motion 15 (`82453960`), and calls the component's
  set (vt+320). `8244DF80` counts the
  timers down by the frame's seconds and cures poison and curse at 0; stone has no timer (the player breaks out).
- **Permanent statuses already exist:** `8244DF80` keeps poison on while ability 20 (Fool's Tablet) is worn and curse
  while 21 (Skull Ring) is, by refreshing the timer each frame and bypassing the immunity. So a wearer's permanent
  drawback is `hod.modifier{stat = "ability.fools_tablet" | "ability.skull_ring", add = -10}` ("Equipment abilities").
- **Enemies: no add call; hits carry it.** The enemy hit path `82246DF0` passes the hit's attribute word (the attack's
  +4: the same word `attack_rule` and `hod.strike`'s `elements` write) through the damage formula `82227B70`, which
  keeps a status bit only by the enemy's own table (enemy +196: s16 at +16 curse, +18 stone, +20 poison; -100 or less
  always; other values a chance from the hit's random number, read in the code but not measured). The bits kept then
  poison (+524 flag, +528 timer, the 168 effect), curse (+536) or stone the enemy. This block runs inside the
  local-apply branch (`8224E700`): **only the attacker's machine applies an enemy's status**, as it does the HP.

**Decisions (Opus).**
1. **Enemies (a poison dagger, a cursing aura):** no new call. `hod.attack_rule{player = p, add_elements = {"poison"}}`
   adds the bit to the player's own weapon hits (the `attack` answer's `add_elements` does the same per hit), and
   `hod.strike{..., elements = hod.elements.poison | ...}` to a script's own strikes. The game's table decides
   whether each enemy is affected (most bosses refuse), its timer, effect and damage. A status on a base-game enemy is
   a gameplay interaction (allowed); nothing of the enemy's AI is touched. `hod.add_status` on an enemy is an error
   (copying the enemy block would be own code and would skip the enemy's table).
2. **Players: `hod.add_status(p, status [, seconds or {seconds = n}]) -> bool`.** Queued like `hod.cure_status`
   (a deferred character action, `CO_STATUS`): at p's drain, for this machine's live player only (false for a remote
   or dead one), the game's add path runs (`8244DCA0(p, status, 1; f1 1)`, a positive hit amount as
   the damage path passes), with every check above: an immune player (ability 38-40) stays clean, a player already
   poisoned is poisoned again (the timer restarts at 30 s, no second voice). `seconds` (1/60 s to 1 hour) is written
   to the timer afterwards, only if the status took (a refused status gets no write). nil keeps the game's 30 s /
   10 s, and for stone none (the player mashes out). Stone with seconds also ends by itself ("Timed stone" below).
   `status` "poison", "curse", "stone" or 0-2.
3. **Online:** players' statuses are owner-only, like heal and cure (§3): the call runs on the player's own machine,
   the same function the game's damage path runs there for a hit's status, so whatever the game sends other machines
   about a status from a hit, it sends here (not traced further; INFERRED). Enemies: the attacker's machine, by the
   game (above). A script that wants another machine's player cursed sends a `net:` message and that machine's script
   calls `hod.add_status` for its own player.
4. **Budget:** two game calls (`kGameCallCost * 2`), as `cure_status`.

**WASM:** `add_status(p, status, f64 seconds) -> i32` (1 queued, 0 not; seconds 0 = the game's time; a bad status,
player, or seconds (not 0 and outside 1/60-3600) traps). `tools/hodlib/wasmcheck.py` `"i(iiF)"`.

**Code:** `bh_skill_api.h` `api_add_status`, `wapi_add_status`; `bh_game_api.h` `CO_STATUS` in `char_action_run`
(the call through `GF_CURE_STATUS` with flag 1, the timer by `game_host_wr` on the player object, `kStatusTimerAt`).
No new hook, no `features.h` change. **Tests:** test_bh_game (`test_add_status_lua`, `test_add_status_wasm`: queued, the
drain's arguments, the timer writes, a refused status gets none, the errors, the WASM trap).
**Game (2026-12-04, `game-test-results.md` "Statuses inflicted"; Soma, a penned zombie):** S1 `hod.add_status(p,
"curse", 5)`: +2816 read 5.0 and counted down to 0, then cured. S2 poison with no seconds: +2812 30.0, 3 HP a second.
S3 `ability.39` granted: a curse add was refused. S4 an `attack_rule` with `add_elements = {"poison"}`: the first whip
set the zombie's +524 to 1 and +528 to 30, and its HP fell 1 a second (its +216 set to -100 for the test). All PASS.
**Stone (game, 2026-12-04):** `hod.add_status(p, "stone")` petrifies; no timer (+2820 counts down from 0,
never cures): a player who presses nothing stays stone for good (34 s measured), mashing frees them in about 1 s;
`ability.40` refuses it; a stone whip stones an enemy (+544). Scripts that stone a player should cure it
(`hod.cure_status`) if a soft-lock matters, or give it seconds (below). **Owed:** two machines online.

**Timed stone (2026-12-04, the coordinator's follow-up; Opus):** a script writing `hod.add_status(p, "stone", 5)`
expects the stone to end after 5 s, so with seconds the engine ends it. At the drain, once the add took, `seconds` is
written to stone's own slot +2820 (the one the game counts down each frame and never acts on) and the player's stone
end is armed (`bh_game_api.h` `g_stone_end`, one per player number). `stone_end_tick`, at the end of the player's
update right after its drain (`bh_events.h` `ev_player_update`), cures the stone with the Remedy call
(`8244DCA0(p, 2, 0)`, as `hod.cure_status`) once +2820 reaches 0: the game's clock (it stops when the game does) and
the game's cure path. It is withdrawn when the stone ends first (mashing, a cure), and dropped at stage start / end,
when the player object changes, or when the mod that armed it goes off. A later timed add re-arms it; an untimed one
(nil, or a hit's stone) keeps the game's behaviour. Known edge (minor): a stone that ends and comes back between two
updates is cured at once. WASM: seconds now allowed for stone. **Tests:** test_bh_game `test_add_status_stone_end`
(the write, not cured above 0, cured once at 0, withdrawn, stage drop, mod off) and the WASM stone with 3 s.
**Timed stone, game (2026-12-04 03:30-03:35, `game-test-results.md` "Timed stone"):** `hod.add_status(p, "stone", 3)`
at script t 12.01 with no input: +2820 read 3.0 and counted down to 0 in 3.0 s; `has_status(p, "stone")` true at
t 12.04-14.84 and false from t 15.09 on, the player not moving and no pad pressed. PASS.

## Addendum (2026-12-04): `hod.enemy_path` (enemy patrol paths, phase 2)

- **Lua:** `hod.enemy_path(e [, speed [, flying]]) -> vx, vy, state` or nil. `e` must be one of the calling mod's
  own live enemies (as `hod.enemy_move`); `speed` px/s, 0..4800 (0 or nil: the path's own speed; others raise);
  `flying` true: the step heads for the point in y too (else vy is 0). `state` is `"walk"` (vx, vy toward the next
  point), `"wait"` (pausing at a point, 0, 0) or `"end"` (a "once" path is over, 0, 0). nil: the enemy has no path
  record, isn't the mod's own or isn't alive, or the proxy has no path file. kGetCost.
- **WASM:** `enemy_path(e i32, speed f64, flying i32, dst i32) -> i32` (`i(iFi*)`): 1 walk, 0 wait, 2 end, -1 none;
  always writes vx, vy as two f64 at dst (0 unless walking). A bad speed traps.
- **Semantics:** one call = one frame of the path (`enemypaths.h path_step`: the same step the HoD proxy's integrate
  hook and the Enemy Maker's `move path` use). Since 2026-12-05 pauses are timed by the game's own frame time (the
  dt the game's integrate last moved the enemy by), not by counting calls, so machines at different frame rates
  pause alike. **The picture is the script's:** the path gives only the velocity; set the walk / stand animation
  with `hod.enemy_sprite` when the state changes, or the enemy slides in the picture it had
  (docs/research/ENEMY_PATROL_PATHS.md §8.1). The script moves the enemy itself with
  `hod.enemy_move`. The record comes from the level's kind file: a game mod's enemy is the row `*` (any name at its
  placement's spot), recorded AI-only, so the proxy never steers it (docs/research/ENEMY_PATROL_PATHS.md §8).
- **Build:** bh_game_api.h `api_enemy_path` / `wapi_enemy_path` ask `bh_path_step`, which hodproxy.cpp points at
  `g_ep_path_step` (`BH_ENEMY_PATH_STEP`); the offline harnesses have none and answer nil / -1.

# Host characters' select voice, the `select-confirm` menu screen, `hod.sound` on menus (host select voice session, 2026-12-04; Dana's request; Opus; built)

Dana asked for a voice when a host character is confirmed on Character Select. The game's select voice 823DC320
(r3 = the character's number: 1-11 the base characters, 12-15 the host seats) plays a cue by name for 1-9 only
(two sound ids per character on its stack, 502-529, English / Japanese by the word [0x8291CB84]; 82591790 copies the
id's name from the table 0x821091C0, 128 bytes each, and calls 82591818(name, 0)). Simon, Getsu Fuma and every host seat are silent. Dana's script workaround failed for three reasons,
now fixed: the menu emits opened no game scope (so `hod.sound` made no call and answered false); the mods' banks were
queued only from a player's update (in a stage), never on Character Select; the event's second value was always nil.

- **`select_voice`** (a host entry's key, beside `voice_bank`): `{"bank": "<assets.sounds id>", "cue": "<cue name>",
  "cue_ja": "<cue name>"}` (`cue_ja` optional: used when the game's voice language is Japanese). The Mod Loader checks
  it (`behaviourmod._host`; cue names `[A-Za-z0-9_]`, 1-63) and writes it into the `characters` data entry; the proxy
  (`bh_character_api.h` `char_select_voice`) takes the bank's paths from the mod's `assets` data file and adds it to the
  mods' sound banks (not one of the mod's 4 `hod.sound_bank` calls; 16 in all still). A bad shape refuses the mod's
  load. No compiled code: the proxy's generic hook plays the named cue.
- **The hook** (`features.h` `behaviour_select_voice`, 823DC320, both callers: Character Select's confirm 82411BA8 and
  823F12C4): the game's own voice first (base characters unchanged), then, for a host seat whose mod is on and names a
  `select_voice`, the cue by name through 82591818(name, 0), the same call the game makes for its own. One proxy log
  line per play (8 at most): `behaviour: select voice of character 13: <cue> played` (or `is not loaded`).
- **Banks on Character Select:** its draw (82412880) queues the mods' banks each frame (`behaviour_banks_keep`, once
  per audio queue), so a select-voice bank is loaded before the confirm and `hod.sound` finds the mods' cues there.
- **Menu event:** every emit opens a game scope, so `hod.sound` works in `menu` handlers; with no stage running it
  plays without a position (82591818(name, 0), as the select voice; x and y are ignored). On screen `"select"` the
  second value is now the character under the cursor (the record list [0x8291D968], record = +4 + cursor (menu
  +0x138) x 0x328, word 0), nil when unreadable. New screen **`"select-confirm"`** (`hod.menu_screens["select-confirm"]`
  = 7, appended: the other codes are unchanged): once per confirm, after the game's voice, second value the confirmed
  character's number (every character, base ones too). WASM: the menu handler's (screen, character) with character
  -1 for nil, as before.
- **Tests:** test_bh_events (select-confirm once with its character, the filter), test_bh_char (`select_voice`: the
  cues, the bank listed and not counted, a bad bank or cue refuses, null loads, nothing for an off mod),
  test_charhost_mods (the key's checks, no null written).
- **Game (2026-12-04, Wrexxial v0.6.0, dev proxy md5 d96a4004...):** PASS. A Simon host on seat 13 with
  `select_voice` VX_DEATH / VX_DEATH_LOSE1 (a boss bank the menus never load): the bank queued on Character Select;
  confirming the host logged `select voice of character 13: VX_DEATH_LOSE1 played`, peak 0.2-0.28 for ~2 s (menu
  music ~0.02-0.05), and `select-confirm 13`. Soma and Alucard kept their own voices (peaks 0.34 / 0.42) with
  `select-confirm 1` / `2`; `hod.sound` from the Alucard confirm's handler answered true; the hover value walked 1-11
  and 13. In the stage after (stage00_00) `hod.sound` of a VX_DEATH cue answered true twice: queueing on Character
  Select keeps the banks for the stage. Note: the confirm is the colour picker's A, not the list's. Not tried:
  `cue_ja` with the Japanese voice setting; online (each machine plays its own confirm).

# Voice language per character: `hod.voice_language` and the Voice language mod (voice-language session, 2026-12-05; the user's request; Opus; built)

The user asked for English or Japanese voices chosen per character (bosses too) instead of the game's one switch.
The game's switch is the word [0x8291CB84] (0 English, 1 Japanese), set from the profile at the Character Select
confirm 82411E2C (from [0x82931B84] and profile setting 10), the title 8247B908 and boot 822217F8; the menus have no
option for it. Setting it outright also changes the menu font (through [0x82931B84]), so the switch is never set for
long. Its readers (every `lwz -13436` of the exe, Wrexxial v0.6.0):

| Reader | What it chooses |
|---|---|
| 825912B8 (bank queue by path) | a file name beginning `VX_` / `VXJ_` becomes the switch's twin (`SEL` banks excepted), as ENEMY_SOUNDS_RUNTIME.md |
| 825910F0 (bank queue by id) | the id table 0x828F5190 (64 rows {id, group, xsb index, xwb index}): group 2 rows are ids 10-29 in pairs, even English, odd Japanese (ALUCARD, SOMA, JONATHAN, CHARLOTTE, SHANOA, DRA, DEATH, BRONEL, ASH, PAPPET); the loader names xsb index k from 0x82105BE0 + k x 0x80 (8258FED8) |
| 825919B0 (play by name) | swaps the cue's `VX_` / `VXJ_` to the switch's, then 82591818(name, 0); 825993B0 and 82599468 (the positional and voice plays by name) go through it |
| 823DC320 (select voice) | the id pair of the character's `VX_<c>_SELECT` / `VXJ_<c>_SELECT` (both in SE_Presets, always loaded); 82591790 then plays it by name with 82591818 |
| 824537B8 (a player's bank) | passed to its module's bank path (entry 274), which 825912B8 then swaps anyway |
| 82477D00 / 82478148 | the online profile (copied out / restored) |

Voice names carry a tag: banks `VX_SOMA`, cues `VX_SOM_ATK1` and `VX_SOM4_ATK1` (the colour variants), the select
voice `VX_SOM_SELECT`; DLC `VX_JULIUS`/`JUL`, `VX_YOKO`/`YOK`, `VX_RICHTER`/`RIC`, `VX_MARIA`/`MAR`, `VX_CIMON`/`CIM`;
host seats `VX_CH<seat>` / `VX_C<seat>_`; bosses `VX_DRA`, `VX_DEATH`, `VX_ASH`, `VX_BRONEL`/`BRN`, `VX_PAPPET`/`PAPET`;
other enemies' voices in SE_Presets (`VX_MAJO_`, `VX_SUCB_`, ...). Getsu Fuma and Axe Armor have none.

- **`hod.voice_language(tag, lang)`** (bh_sound.h; load only; 64 tags; `"*"` every tag not set; lang `"en"`, `"ja"`,
  `"game"`; a later call replaces). A tag not set is tried without its trailing digits (`SOM4` -> `SOM`), then `"*"`.
  A tag matches whole, so a character's bank tag and cue tag are two tags: Soma's bank `VX_SOMA` is `SOMA`, her cues
  `VX_SOM_*` are `SOM`; set both (the Voice language mod does). With only `SOM` set, no Japanese bank is queued and the
  swapped cues play nothing (the SB run B finding, 2026-12-05: not a fast-start bug; fast start with both: bank queued).
  WASM `voice_language(tag, n, lang 0/1/-1)`.
- **Hooks** (features.h, feature `behaviour`, only when a mod made a call): 825912B8 and 825910F0 run with the switch
  set to the bank's language for that call only (one call at a time under a lock, nested calls on that thread allowed);
  82591818 plays the name with its prefix swapped to the cue's language (82591818 only claims a cue slot and queues
  the play, 825CE970 / 825CEA80, so a twin that isn't there is silent, as with the game's own setting). The host select voice (`select_voice`) takes `cue` / `cue_ja` by the seat's tag `C<seat>`.
- **Risks, accepted:** another thread reading the switch while a bank call has it set (824537B8's path is swapped again
  by 825912B8; 82477D00 could copy it into the online profile); a Japanese choice for a bank without a Japanese file
  (a host mod without `VXJ_CH`) loads nothing, as the game's own Japanese setting does.
- **The mod** (`tools/make_hodmods.py` `voice_language`, `tools/modloader/builtin/voice-language`): 21 options (the
  format's limit is 24 from today, 8 before), one per row: Soma, Alucard, Jonathan, Charlotte, Shanoa, Julius, Yoko,
  Richter, Maria, Simon, host seats 12-15, Dracula, Death, Astarte, Brauner, Puppet Master, other enemies and bosses
  (`"*"`); each "The game's setting" (default), English or Japanese. Every character row is set ("game" too) so `"*"`
  never reaches a character.
- **Tests:** test_bh_events `test_voice_language` (the lookup, the refusals, the name parser),
  test_voice_language.py (the mod, its rows and options, 24 / 25 options), test_hubmasks (88 functions),
  test_hubfeatures. Game: see game-test-results.md.

# Item icon merge, as built (follow-up 5 of v0.21 J; reserve session, 2026-12-05; Opus; built, offline tests)
**What v0.21 G still added beyond 262d20d (item-icon-art + rom-icon chaining):** chaining already lets several icon
recipes of one mod, and of every mod, add icons to the one base sheet (each run on the sheet as the mods before left
it; the same icon in its cell is kept; a loader note when a package ships its own sheets). What it could not do was
let two mods that picked the same cell both be on: the second was refused ("cell N is taken"), and its rows named the
cell as a fixed number. That is the gap built here; the rest of G is left out or replaced:
- **Built:** an icon with an id (`rom-icon` icon `"id"`, `item-icon-art` `"id"` ... `"id8"`; at most 64 per mod)
  moves to the next free cell after its own when that holds another drawing (G's `prefer` = the icon's `cell`; G's
  "lowest free cell" became "next free after it", so icons stay in the area the mod chose, above the game's cells).
  `{"icon": "<id>"}` in table-edit params and `item_slots` `set` values is the cell this start gave it (the tested
  number is the declared cell, so pins hold). Load order decides, so the same enabled set gives the same cells.
  Code: `item_icons.place_icons`, the runs' `icon00_<sheet>.cells.json` output, `hodmod._overlays` (`icells`,
  `plan["icon_cells"]`), `hodmods.item_step`. Test: `tools/hodlib/test_icon_merge.py` (G's acceptance 1, as built:
  two mods on one cell over a sheet another mod changed, both icons in distinct cells, the other kept, the rows on the
  moved cell, the same numbers on a second build).
- **Not built (no consumer yet):** `behaviour/icons.json`, `hod.icon` / `hod.icon_info` and the WASM imports. No script
  call writes an item or soul row at run time, so a script has nowhere to put a cell; rows get theirs at the start
  build. When a row-writing call exists, give it the start's cells through a generated `hod.data` file (no new
  native call needed) and add `hod.icon` then. G's acceptance 2 waits for that call.
- **Left out:** the loader-owned `hod-icons` package (no official package ships sheets; the Mod Loader's note covers a
  mod package that does); per-icon `fallback` cells (out of free cells is a clear refusal, as before); retiring
  `sotn-card-icon` and G's acceptance 3 (Dana's Familiars port is no longer shipped, 2026-12-02); the run-time refusal
  of literal cells (nothing writes rows at run time).
- **Game check (owed, optional):** the row word and sheet pixels are checked offline; the game reads them as it
  already does for the Jump Boots (cell 120). One run with two such mods would confirm both icons in the menu.

# Base-module motions, and Charlotte's two mods on the API (v0.21 J follow-up 1; Behaviour API follow-up A, 2026-12-05; decided on Opus; game-checked CM1-CM5, 2026-12-05)

v0.21 J left Charlotte's two built-in mods on code and memory patches and named what they still needed: `air_jumps`
for the triple jump, `can_kick` plus her kick frames and a remap of her actions 45/46 for the jump kick. The remap
had no call: `hod.motion_map` serves only a mod's own host character. This section adds the generic base-module
motion write (v0.18 C / v0.21 D's JSON `"motions"`, built differently) and ports both mods.

**The block's `"motions"`** (`.hodmod` `behaviour`; `hodlib/behaviourmod.py` `parse_motions`):
`[{"base": "<template>", "action": n, "anim": value}]`, 0-16 entries.
- `base`: a character host template's name (`tools/charhost/templates/<name>.json`), standing for the base game's own
  character of that module ("charlotte", "soma", ...). Not a host character: a host seat has its own motions.
- `action`: a motion id of that template's table (0 to its count - 1; 268 for Charlotte). Each (base, action) once.
- `anim`: the `.opd` animation number (0-65535), or `{"overlay": <one of the mod's opd-append recipes>, "new_anim": k}`
  (the number that recipe's k-th new animation gets in this start's file, as group writes take it), or an option map
  `{"<option>=<value>": either of those}` (1-8 entries; an entry with no value for the chosen options is left out).
- `hodlib/hodmod.py` checks the recipes and conditions when the mod is read and resolves the values at each start
  (`plan["behaviour"]["motions"]`); the Mod Loader writes one behaviour.txt line per entry.

**behaviour.txt `motion <template> <action> <anim>`** (`bh_loader.h`; decimal, action 0-1023, anim 0-65535, at most
16 per mod, each (template, action) once). At load the template must be one this proxy has, the action inside its
motion table, and no other mod may name the same (template, action): otherwise the mod is refused ("motion charlotte
46 is also another mod's"). The Mod Loader refuses the later mod first (`motion_clashes`). The proxy carries the mark
`hodmotions 1` (logged with the count: `<mod>: 2 base-module motion(s) (hodmotions 1)`); without it in the placed
proxy the Mod Loader refuses a start with motion lines ("update the tools"), since an older proxy refuses unknown lines.

**What the engine writes** (`bh_basemotions.h`, `features.h` `behaviour_base_motions`):
- Every player object holds its own copy of its module's motion table, inline at entity+0x74, 8 bytes per motion
  (word 0 the animation, word 1 flags), copied from the module image when the player is made (Charlotte's
  `sub_831C1290` copies 268 entries from 0x831B2390) [code]. The game reads that copy when a state starts a motion.
  So the copy is written, never the image (the old mod wrote the image before any player existed).
- Each player update, right after `before_update` (where `hod.motion_map` writes a host seat's table), for every copy
  (local and remote: a remote Charlotte's kick shows the same poses here): the player's module is matched with
  `charhost.h base_template` (ctrl vtable at a template's rva plus its fingerprints; host seats 12-15 return none and
  are left alone); the live entries for that template (mods not off) are written to word 0 when they differ.
- One record per player object (8): what each changed word held before the engine's first write. An entry whose mod
  went off gets its old word back, only while the word still holds the engine's value. A new object, or another
  module behind the same address, starts a fresh record (its table is a fresh copy).
- Word 1 is never touched. Nothing names a character.

**The two mods** (`tools/make_hodmods.py`, scripts in `tools/modloader/builtin/charlotte-*`; ids and UUIDs kept, so
players' toggles carry over; the shipped files are rebuilt with the tools):
- **`charlotte-triple-jump` v6** (needs `behaviour`; no code writes): in `before_update`, each player whose
  `p.character` is 7 (her module's id) gets `hod.modifier{player = p, stat = "air_jumps", add = 1}`, made again in
  each stage (a modifier made after load is a stage rule). Landing, a new jump and the bounce give the jumps back
  (the game's byte rules plus the engine's count reset on the ground); in water the count starts again on every
  update (`move_air_jumps_ground`), so leaving water mid-swim leaves both air jumps, as v5 did.
- **`charlotte-jump-kick` v5** (needs `behaviour`, `file-overlay`, `sprite-edit`; no memory writes): the same pattern
  with `stat = "can_kick", add = 1` (her answer 0 + 1), and `"motions"` 45 and 46 = the recipe's new animations 0
  and 1 (53 and 54 on the game's own sprite) with "Her own kick frames", her slide (16) with the test choice. The
  sprite recipe and its option are unchanged.
- Together: Down + Jump after the first air jump kicks and Jump alone takes the second air jump. The game check
  showed the patched v5 + v4 do the same (state for state), so nothing changes for players here.
- Versions 7 (triple jump) and 6 (kick) are the same scripts with Wrexxial v0.6.0 marked tested (2026-12-05).
- **Differences from the patches, accepted:** the triple jump's count lives in the engine, not her code, so a host
  character built on her template is not changed (v5's code rewrite reached every clone of her library); a full modifier
  table (a soft limit) leaves that player without the change until the next stage. Builds: Wrexxial v0.6.0 only
  (the behaviour engine's), not Dojutsu or v0.5.1, which the old versions listed.
- **Tests (offline):** test_bh_loader `test_motions` (the line, the three load refusals, an off mod, the merge and
  the records); `tools/modloader/test_charlotte_mods.py` (the shipped files are the builder's, the old UUIDs, the
  start's motion lines for both choices, the block checks, clashes, an older proxy refused).
- **Game check 2026-12-05 (CM1-CM5 PASS, CM6 owed):** side by side with the patched v5 / v4 (HEAD~1's tools), both
  runs on the same dev proxy, in Chapter 1 and the water test level (`projects/zz_test_triple_water.json`), Charlotte,
  one ViGEm pad, her controller's state read from memory every 2 ms. Details: game-test-results.md.
  - CM1: the proxy boots; `charlotte-jump-kick: 2 base-module motion(s) (hodmotions 1)`, both mods loaded,
    `base motions: 2 word(s) of player 0's motion table (template charlotte) written`.
  - Motion words: new = her copy 45/46 = 53/54, the module image left at 30/29; patched v4 = image and copy 53/54.
    Slide choice: 16/16 in both.
  - CM2: two air jumps, the third refused, in both; landing gives them back. Water: every stroke allowed; swimming
    out, the stroke that leaves the water and then two air jumps, the next presses refused, in both.
  - CM3: straight and diagonal kicks enter the dive state (22) with the same frames as v4; the hit does the same
    damage (6) and the same after-hit states. CM4: Down + Jump after one air jump, and after both, kicks, in both.
  - CM5: the slide choice shows her slide pose at the kick, as v4's.
  - CM6 (a remote Charlotte's kick frames on a second machine) needs two machines: owed. The proxy writes every
    copy, remote ones too.
- The patch code is gone from the builder (git has v5 / v4); `make_hodmods.py` keeps `TRIPLE_BUILDS`, which other
  patches use.

# Package sound banks and an honest `hod.sound` (proxy session, 2026-12-05; coordinator 14's task; Opus; built, game-checked 2026-12-05)

Found in the Castlevania rom-sound game check (c94f64b): `hod.sound_bank` queued every bank as
`D:\data\sound\<name>.xsb`, which the game opens only for its own files and the Mod Loader's redirects, so a bank in
a mod's package (`package:`) never loaded, and `hod.sound` still answered true (the game plays a cue by name with no
lookup: 82591818 only claims a cue slot; the audio thread looks the name up later, 825CDB84..825CDBB0).

- **Where a bank comes from** (features.h `behaviour_bank_where`, behaviour/bh_soundfind.h): a game file or a file a
  redirect serves (both `.xsb` and `.xwb`): `D:` as before. Else the HoD package folders (`HoDGameMod_NN`,
  `HoDMod_NN`, `HoDEditor_NN`, `HoDMusic_NN`) under every `<user data root>\<profile>\58410a7a\00000002` (the game's
  `--user_data_root`, else `<exe folder>\user`) that hold both files: exactly one package: queued on its mount,
  `DLCnn:\data\sound\<name>.xsb` (the game's 8259B9C0(*0x8291D9D4, NN), as a DLC boss's voices are). None, or two
  packages: logged, not loaded. A package the game didn't mount: logged once, not loaded. Decided once per bank.
- **A bank that never loads:** 10 s of stage time after it was queued, a bank still not in the game's list is logged
  once ("did not load").
- **`hod.sound`:** before playing, the proxy takes the bank loader's mutex ([0x82930B10], 4 ms at most; banks are
  added and freed only under it) and makes the audio thread's own lookup (every loaded sound bank's method 0 with the
  cue name the game will look up, after the language swaps: `bhsnd::cue_as_played`). Found: played, true. In no loaded
  bank: not played, false, logged (8 times at most). Not known (the mutex busy, memory unreadable): played as before,
  but false. The game code it calls is checked once by its words (8259B9C0, 82657AA8, 82657AB0, 825CDB84); on a
  mismatch it logs once, banks are queued on `D:` only (as before) and `hod.sound` plays as before but answers false.
- **Tests (offline):** tools\hodproxy\tests\harness\test_bh_soundfind.cpp (build_soundfind.cmd): the swaps, the lookup on a
  fake guest (found, absent, unreadable, no call), bank names, package numbers, `--user_data_root` parsing, and the
  package scan on a temp folder.
- **Game checks (2026-12-05, all PASS; game-test-results.md):** SB1 boot check; SB2 a behaviour mod's `package:` bank loads (the log's "from package NN")
  and its cue is heard, `hod.sound` true; SB3 a cue in no loaded bank: false and the log line, nothing played;
  SB4 a `file:` bank and a game bank still play (true); SB5 a voice cue under each voice language answers true.
  SB5 as run: Soma's voice true and heard in English; under `hod.voice_language("SOM", "ja")` set at load,
  false, and nothing played: her Japanese bank was never queued in that fast-start chapter (a voice-language
  matter; `hod.sound` answers what plays). The package bank was mounted as DLC14: for package 63 (the game's name).

## A mod's sprites in its own package (2026-12-05, built; not tried in the game yet)

Found in the Order of Shadows game check GT-1b (a470f627): `example-oos-art`'s package (HoDGameMod_63) held
`data/oos/p_desmd.opd`, but the boot logged `behaviour-art: no art (data/oos/p_desmd.opd is not there)`: the art check
asked only for a game file or a redirect (redirects.h `game_file`), and the load asked for the bare `data/...` path,
which reaches only `D:`. Sprites now follow the banks' rule:

- **Where a sprite comes from** (bh_art.h `art_check`, features.h `behaviour_art_package`, bh_soundfind.h
  `file_packages`): a game file or a file a redirect serves: as before. Else the one HoD package folder (the same
  folders as the banks) that holds the file: its frames are read from that file at boot and the log says
  `art <path> (<n> frames, from package NN)`. In two or more packages: logged, not drawn (the game keys a sprite by
  its bare file name, so only one of them could load).
- **Loading it:** at the first request of a stage the package's mount name is asked for (the game's 8259B9C0, after
  the same code check as the banks) and the preload gets `DLCnn:data/<path>`, the form the game's own resource paths
  use (`"%s:data/enemy/dictionary/enemy_%03d.dds"`; Dana's Glyphs found `DLCnn:\data\...` crashes the loader). The log
  line `art requested (attempt n) as DLCnn:data/...` shows it. A package the game didn't mount: logged once, not
  loaded. The lookup by the sprite's names is unchanged.
- **Tests (offline):** tools/hodproxy/test_artfind.cpp: the package scan on a temp folder (one package, two,
  the same package under two profiles, official and misnamed folders, a folder named like the file) and
  `--user_data_root` parsing.

# Modder tools, as built (v0.21 J follow-ups 2-4; Behaviour API follow-up B, 2026-12-05; decided on Opus; built, not tried in game)

v0.21 J listed v0.20 B-G, v0.20 I, v0.21 E and F as "to build" (follow-ups 2-4). Follow-up B built them in seven
commits: 9115a9b (part 1: log columns, warnings, last 5 logs, live log, static name checks), 6720c3a (part 2: debug
draws), c8bceb2 (part 3: WASM tracebacks), 4d465fd (part 4: input tools and `hod.trace`), 5c31cee (part 5: reload),
12fdac4 (part 6: `hod.debug.record` and `hodtools test`), b23640c (part 7: `fields`, `hooks`, `stats`, `mark` /
`measure`, `net`). Each call exists for Lua and WebAssembly (imports in `bh_api.h` `kImps`, mirrored in
`tools/hodlib/wasmcheck.py` `HOD_IMPORTS`; Lua names dumped to `tools/hodlib/hod_names.json`). The engine headers
(`tools/hodproxy/behaviour/bh_*.h`, named below) hold the full rules. Where this part and v0.20 / v0.21 F differ, this
part wins. The modder-facing reference: `docs/HODMOD_REFERENCE_FOR_AI.md` 10.3, "Debug and modder tools".

**Logs and warnings (v0.20 A, B; part 1; `bh_mod.h`, `hodproxy.cpp`, `tools/modloader/proxylog.py`).**
- Built: each engine log line now has the tick and the owner after the time (`t=<frame> p<n>`, `-` for none), the
  columns v0.21 J found missing. One `memory warning` line when a mod passes 75% of its memory cap (once per start);
  one line per soft limit hit per start (the draw list's 512 draws, the draw buffer, 768 strikes).
- Built: the HoD proxy keeps the last 5 starts' logs (`hodproxy.log`, `hodproxy.1.log` .. `hodproxy.4.log`); the
  editor's Play start rotates them the same way (`enemyproxy.rotate_proxy_logs`; `hodproxy.prev.log` is gone).
- Built: the Mod Loader's **Mod log...** tails the log live (`GET /api/proxylog`), filtered by mod, level and text,
  with the older four logs to look back at.
- Differs: no on-screen copy of a warning (v0.20 B's 3 s on screen); warnings are log lines only. Per-handler budget
  warnings stay as v0.21 J found them (the per-frame 75% `budget warning`).

**Static `hod.*` name checks (v0.20 F "Build-time checks"; part 1; `tools/hodlib/luanames.py`).** Every
`hod.<name>` and `hod.<table>.<name>` a mod's Lua spells out is checked against `hod_names.json` (the engine's own
tables, dumped by test_bh_api and written by `gen_hod_names.py`). Warnings, not errors: at Add in the Mod Loader and in
`hodtools check`. Option names inside a call's table are not checked statically; the engine still raises on an
unknown key at run time.

**Debug draws (v0.20 C; part 2; `bh_debugdraw.h`).** `hod.debug.box` / `line` / `point` / `text` / `watch`, WASM
`debug_box` / `debug_line` / `debug_point` / `debug_text` / `debug_watch`. As v0.20 C, with these facts:
- Debug mode only (off: false / 0 before any argument check, so a shipped mod may keep them; `record`, `mark`
  and `measure` check their arguments first). Only from a player's
  own update (elsewhere false). This frame only.
- Cap: 256 debug draws a frame **per player** (each text one), inside the draw list's 512 draws and 2048 quad
  corners; past it false and one limit line. `watch`: 32 names a mod, values cut at 48 characters, a column per mod.
- `opts.space`: "world" (stage pixels) or "screen" (a 1280x720 view of this machine's camera).
- The art is the `debug-font-art` sprite (`p_dbg00.opd`: an 8x8 white block and a 5x7 font, glyphs 32-126), which the
  Mod Loader serves whenever a script mod that is on has Debug on (`hodmods.py add_debug_art`); a debug-mode mod
  takes it as one of its sprites at load. Until the stage has it loaded the calls return false. Text: printable
  ASCII, at most 128 characters, lower case drawn as upper case.
- Not built: v0.20 C's built-in visualisers and `hod.debug.show` (v0.21 J: replaced by `hod.key`,
  `hod.collision_boxes`, `hod.cells` and the Hitbox overlay mod).

**WASM tracebacks (v0.20 B; part 3; `bh_wasmtrace.h`, wasm3 patches in `vendor/apply_wasm3.py`).** Up to 16 frames
after a trap, innermost first, `at <name> [func n] @0x<file offset> <file>:<line>`, then the rest's count. Names from
the name section (else `func[<index>]`); `file:line` from `files/behaviour/<id>.wasm.map` (at most 1 MB, the single-line
form wasm tools write; a malformed map is logged and ignored, never a reason to refuse the mod; the Mod Loader carries
it into the engine's folder). Differs: the compiled (AOT) tier records no frames, so a debug-mode mod always runs on
wasm3, and a trap on the compiled tier says to turn Debug on. wasm3 is built with `d_m3RecordBacktraces=1`,
`d_m3EntryKeepsFrame=0` (native stack per call level unchanged).

**Input tools (v0.19, v0.20 I, v0.21 E; part 4; `bh_inputsup.h`, `features.h behaviour_input`).** This machine's
players only (a remote copy: nil / false); not debug-only.
- `hod.input.history(p [, n])` (WASM `input_history(p, out, n)`): the last 1-16 reads, newest first, held and pressed
  as the native update saw them (after the handlers, suppress, holds and inject).
- `hod.input.inject(p, buttons, reads)` (WASM `input_inject`): bits added to held for 1-3600 reads; pressed on the
  first read where the previous one didn't hold them (v0.20 I said "on the tick it's injected"), released on the read
  after the last. The latest call wins (any mod); 0 buttons or 0 reads ends it.
- v0.20 I's `hod.input.combo` is built as `hod.input.hold_for{player, first, with, window, when}` (v0.21 E's name),
  plus `hod.input.release(handle)` (WASM `input_hold_for`, `input_release`). `window` 1-3 reads; `when` is required
  (`{airborne = true}` or `{states = {...}}`, 1-8 states), so a ground press is never delayed; `first` / `with` are
  "jump" (0x10), "down" (0x8) or masks with no bit in common. 16 holds at once. A released handle or a mod going off
  delivers a held-back press at the next read (never lost, never doubled). This is the kick's input-order fix
  (CHARLOTTE_MODS draft §5.4); `examples/script_features/input_tools` shows it. Not moved into Charlotte's jump-kick
  mod yet (that is the Charlotte area's choice).
- Order in a read: the `input` handlers, suppress, holds, inject, then the read is recorded for history.
- Not built: `hod.input.claim` (v0.2 / v0.7 A).

**`hod.trace` (v0.19, v0.20 D, v0.21 F; part 4; `bh_trace.h`).** `hod.trace{player, fields, state, next_state,
ticks}` (WASM `trace(p, names, len, ticks)`, names comma-separated): one log line per update of p for 1-600 updates
(default 60; 0 ends it), at most 16 fields (`state` / `next_state` count). Differs from v0.20 D: players only (any
player, remote copies too), not any handle; fields are hod.get's player reads (not the game-call ones `int`, `atk`,
`weapon_atk`), the mod's host character's fields, and the character module's template fields (`state`,
`air_mode`, `grounded`...), for native players too (their module found by fingerprint). `anim`, `frame`, `velocity`
are not separate names. One trace per mod and player; 16 at once. Not debug-only.

**Reload without restarting (v0.20 F, v0.21 F; part 5; `bh_reload.h`, `behaviourmod.py`, the Mod Loader).**
- Built: the Mod log dialog's **Reload** (no hotkey) for this start's script mods with Debug on. It takes the mod's
  `.hodmod` as it is now in the Mod Loader (not only unpacked mods: v0.20 F's "working folder" rule is dropped),
  writes its scripts and data again into `HOD_FEATURE_DATA\behaviour\<id>\` (behaviour.txt kept) and a request line
  `<id> <n> <stage|now>` into `behaviour\reload.txt`. The engine reads it at each stage start and, while a stage runs,
  every 30 global frames when a mod is in debug mode. The behaviour block's `"reload"`: `"stage"` (default) or
  `"now"`.
- Under the mod's lock: off, the fail-closed undo plus its menu rows, clips, anchors, input masks and solid cells; the
  Lua state and WASM runtimes closed in place and data freed; `hod_init` and the scripts' top level run again; on
  again, `store("loaded")` delivered again. The record, rows, seats, enemies, motions, sprites and store stay.
- Refused (the old scripts run on; one `<mod>: reload <n>: ...` line, shown in the dialog): online, not debug mode, a
  changed manifest (the Mod Loader names what: scripts, data files, rows, items, enemies, characters, motions, pure
  functions, Debug switch...), host characters, pure functions, motion lines that failed at the start. `"now"` is
  refused for base-module `motions` or host state hooks and reloads at the next stage start (v0.21 F also named
  `slot` and `condition` checks: those are not in this engine). Failed (off until a new start): new scripts that need
  a game hook the start didn't install (the word search, the WASM imports, a new `hod.sprite` path).
- v0.21 F holds: scripts and data only.

**`hod.debug.record` and the offline runner (v0.20 F, v0.21 F, v0.22 H; part 6; `bh_record.h`,
`tools/hodlib/modtest.py`, `tools/hodmodtest/runner.cpp`).**
- `hod.debug.record{player, events, ticks}` (WASM `debug_record(p, events, len, ticks)`): debug only. One player's
  events (those holding p's handle or no player), their arguments, the fields of p the handlers read (at most 32 a
  step) and the answers to `input` and `hurt`, as JSON lines `record <n>: {...}` in the mod's log (begin, steps
  `{"u", "ev", "args", "reads", "answer"}`, end). Caps as v0.21 F: 600 updates, 256 KB a recording; 8 recordings at
  once, one per mod. Ends: ticks, bytes, replaced, ended, stage, player, off. Differs: it goes into the mod's log
  (the 1 MB debug cap applies), not a file of its own in the logs folder.
- `hodmod test` is built as **`hodtools test <mod folder | .hodmod>`** (`--tests`, `--test`, `-v`), and
  `hodtools test <mod> --from-log <log> [--record N] [--out FILE] [--no-log]` turns a recording into a test (the
  lines the handler that started the recording logs after the call, at the begin's tick, are no step's). The
  runner is the real engine (the proxy's headers, Lua and wasm3) with a mock game and one local player
  (`hodmod_test.exe`, built by `tools/hodmodtest/build.cmd`, a dev tool never shipped in a `.hodmod`); each test is a
  fresh load in debug mode. Steps: `update`, `input`, `hurt`, `stage_start`, `stage_end`, `spawn`, `state`;
  expectations on answers, fields, calls, log lines and the mod going off. Events it can't drive (hit, attack, cast,
  an enemy's) are listed as `skipped` in a converted recording. Net messages loop back as received.
- Differs from v0.22 H: no `"store"` in a test (an unknown key is refused); the mod gets no test store offline.
  Stats: `-v` prints each handler's stats ("end stats").

**`hod.debug.fields`, `hooks`, `stats`, `mark` / `measure`, `net` (v0.20 D, E, G, v0.21 C; part 7; `bh_debugx.h`,
`bh_dbgstats.h`).**
- `fields(h)` (any mode; WASM `debug_fields`, JSON, 4 KB with a cut list ending "..."): every catalogue field of h's
  kind that hod.get reads, value now and whether hod.set may write it for this mod; 128 fields at most.
- `hooks(base)` (any mode; WASM `debug_hooks`, length 0 lists the bases, -1 an unknown base): the template's
  fingerprinted functions (constructor, try_hurt, no_floor, martial_query, voice_silent, start_motion, slot_accept)
  ok / missing / unchecked, checked in a host seat's clone, else a base-game player module this start met (met by an
  air_jumps / can_kick / air_backdash modifier, a template field read: `hod.trace`, `hod.input.hold_for`'s `when`, or
  base-module `motions` on a player of it). On a title-update base module (Soma, Charlotte, Shanoa, Jonathan, Alucard,
  Axe Armor) only constructor and try_hurt have fingerprints; the others read unchecked (game check 2026-12-05). Differs:
  v0.20 D's "catalogue entries for a base module" are the host templates' fingerprints (no base-module catalogue).
- `stats()` (any mode; WASM `debug_stats`, JSON, 16 KB, `"cut": true` when cut): per handler (80 rows, the last
  "other") calls, instructions last / max / total, CPU ms last / max; memory, limits used, queue, overruns, limits hit.
  Counted for every outermost entry in any mode. Differs: no Mod Loader debug panel; in debug mode each stage end logs
  one `stats:` line (the three costliest handlers, memory), which the live log shows.
- `mark(name)` / `measure(name)` (debug; WASM `debug_mark`, `debug_measure` -> f64 instructions, NaN none): a span in
  one handler entry, 16 names a mod (1-23 characters); min / avg / max logged at **each stage end** (v0.20 E said "the
  end of the start"), then reset. WASM's measure gives instructions only (Lua also CPU ms).
- `net([on])` (debug; WASM `debug_net`): every net message the mod sends (sent or not, and why) or receives on this
  machine goes into the log. What is sent does not change.

**Owed in game (none tried yet):** a boot check of the dev proxy with parts 1-7 (HOD_PROXY_START_HERE §8.5); then
`examples/script_features/debug_tools` (draws in world and screen space, watch), `input_tools` (the hold in the air,
history and trace lines), a WASM trap with a `.wasm.map`, Reload of a Lua and a WASM debug mod ("stage" and "now"),
a debug-mode recording replayed with `--from-log`, `debug_inspect` on a real Charlotte seat / player module (hooks
"ok"), and `hod.debug.net` between two machines.

# v0.31: borrowed moves, the characters entry's `"borrow"` (Build a character v2, 2026-12-05; coordinator 14's task; `CHARACTER_PARTS_DESIGN.md` §9; Opus; built, not game-checked)

A host character can run another player module's own native state (a "donor" state: Simon's whip, Charlotte's
attack) in one of its script slots. The proxy loads the donor's module through the game's own loader, builds the
donor's state object for the host's ctrl the way the donor's init does, and puts it in the slot. Nothing per character
is compiled in: which module, which state, the ctrl fields and the remap come from the mod's data; how each module
builds each state object is read from the 12 modules' code by a generator.

- **Key** (`characters.json` entry, optional): `"borrow": [{"name": id, "from": a template name or its character id,
  "state": n, "fields": {"<ctrl offset>": n}, "remap": {"<donor state>": a host state number or a name},
  "attack": 0}]`.
  - `name`: a script-state id (a-z, 0-9, -; up to 40), not also in `"states"` and not declared by `hod.state`. It is
    what `hod.set_state` / WASM `set_state` and remap targets take; the slot's number works too.
  - `from`: `"simon"` or `10`, etc. (the 12 templates). `state`: the donor's native state, 1-53.
  - `fields` (at most 8): ctrl words (big-endian 32-bit) written at each enter of the borrowed state, the host's own
    values put back once the player leaves it. Offset in hex (`"0x260"`) or decimal; 8 up to the host's ctrl size - 4,
    a multiple of 4; not the state slots (0x5C-0x133) nor the state words 556-595. Values: whole numbers (negative
    ones as two's complement).
  - `remap` (at most 8): while the player is in this borrowed state, a setState the donor's code asks for with that
    id becomes the target: a host native state number (1-53, not a script slot), or a script-state / borrowed name
    (resolved once the scripts declared their states; an unknown name refuses the load). Use it for the donor's own
    follow-up ids (Jonathan 23-25 -> 43, Julius -> 39/40, Richter -> 42, Shanoa -> 37, Maria 38/39), which mean other
    things in the host.
  - `attack` (optional, 0 or 1; added 2026-12-05 after GT-1b): the donor state is one of the game's weapon attacks
    (the base attack code, state 23 with ctrl+0x260 = kind), and its enter starts the exe's attack record for that
    weapon kind (below). Without it a borrowed weapon attack is cut after a few frames and does no damage
    (`CHARACTER_PARTS_DESIGN.md` §9.5). Anything else (2, 0.5, a string, true) refuses the load.
- **Limits:** at most 4 borrows per character (fewer on a host with fewer slots). Borrow k takes the host template's
  slot `nslots - 1 - k` (the last ones, from the top down); script states keep theirs from the first one up, so
  borrows and script states together are at most the template's slot count. A parse error refuses the mod's load with
  the reason. The layout tag of the state record mixes the borrows in (both machines must have the same moves).
- **At each set-up of the host player** (its first update in a stage; charhost.h `borrow_setup`, before the engine's
  own slots), per borrow, logged as `behaviour: borrow: seat N: <donor> state S in slot K (fields n, remaps m)`:
  1. **The donor's module:** loaded once per game session (charhost.h `donor_load`): its record in the character
     table ([0x8291D968], 808-byte records, +0 the id, +5 the path), XexLoadImage's wrapper 826565F0(path, 0), its
     image checked at the template's base (the constructor's and TryHurt's fingerprints), and, when its allocator word
     is still 0 (no player of it yet), its factory: 82656568(handle, 1) then factory(82441500, 8245BE70), as the stage
     start does. The handle is kept per template: later stages, seats and borrows reuse it; no second load.
  2. **The object:** from `charhost_borrow.h` (generated by `tools/hodproxy/gen_charhost_borrow.py` from the module
     images: the init's allocator call's size, the constructor it calls, the init's own stores into the object after
     it, its vtable, and the highest ctrl offset at or past 0x348 the state's code uses). Allocated through the donor's
     allocator word (it must equal the host clone's: the host's teardown frees all 54 slots through its own free word),
     zeroed, the constructor (obj, host ctrl), the init's stores, then a per-seat copy of the donor's vtable whose
     enter and exit words are the engine's thunks (`char_borrow_enter` / `char_borrow_exit`: the fields, then the
     donor's own function); the update word and the rest are the donor's.
  3. **Again on the same ctrl:** a slot that already holds this borrow's object is kept (no second object). Each new
     player object gets one object per borrow, freed by the game's teardown with the engine's own slot objects.
- **Refused** (one log line `behaviour: borrow: seat N: '<name>' (<donor> state S in slot K) refused: <why>`; the slot
  gets the engine's empty script state, whose enter goes to idle; the mod and its other borrows go on): the donor's
  DLC not installed or the loader failing, its image not the template's at its base, no factory allocator, a state the
  generator could not read, a donor state that uses the ctrl tail (≥ 0x348: Jonathan, Julius and Richter's 23-25,
  Richter's 1 and 37-39) on a host of another template (past an 840-byte ctrl, or the 844/848-byte host's own private
  field), a field past the host's ctrl, an allocator unlike the host's, the slot holding another object.
- **Fields:** written by the enter thunk (every copy: the remote copies run the donor's code too), the host's values
  saved once per stay; put back by the exit thunk once that left the state, else before the next update or after this
  one (charhost_before / charhost_after) as soon as ctrl+572 is another state or ctrl+580 asks for one.
- **Attack record** (`"attack"`; charhost.h `borrow_attack_start`): the enter thunk, on this machine's player only
  (ctrl+556 = 1), before the donor's enter and after the fields, does what the exe's own attack input (TryAttack
  82450860) does once the ctrl took an attack: player+2476 = kind, the attack direction 82451610(player), +2736 = kind,
  +2728 = 1, +2496 = 0 (not a combo). The game's own code then runs the attack: the weapon swing (82450FA8, per frame
  while +2476 < 2) renews the swing's hit record (+2480-2492) at the state's phase 1 and builds the weapon object from
  the host's equipment (+2504), the player update (824470B8) keeps the ctrl's cancel lock (entry 113) set while +2476 is
  not 6, and the donor's own reset (phase 3) ends it (+2476 = 6). A hurt and the return to idle (82447D40) put it back
  too, as for the game's attacks. Remote copies get +2476 from the owner's PAMA record (824626F0). The exit thunk
  doesn't touch it (a native attack chained from the borrowed one has already set its own record when the borrowed
  state's exit runs). The swing's weapon and its damage are the host's equipped weapon's (kind 0 the main hand, 1 the
  sub), as for any attack of the host's.
- **Remap:** in the clone's setState thunk (installed when a borrow has remaps, with or without `held` rules), and
  before each update for a next state the donor's code wrote through its own setState (a `bl`, not the clone's vtable
  word). Logged once per seat.
- **Unload:** not at stage end. XexUnloadImage's wrapper is 82656530 (r3 the handle), but stage_end fires before the
  game's own leave while the players may still update with the donor's objects in their slots, so the module stays
  loaded for the session (one reference, one load per module; the wrapper only drops a reference this code just took
  when the image then fails its checks). Memory: the module's image and one factory ctrl per donor module.
- **What is borrowed:** the donor state's enter / update / exit code and the code it calls in the donor's module, its
  motion ids (read from the host's motion table: the host's `motions` / charbuild must map them), its native hit and
  damage. **What isn't:** the ctrl vtable calls the donor's code makes go to the host clone's entries: the voice
  picker (entry 279), the character-id calls (143/144/287) and the private input entries (36/37) run the host's code,
  so id-dependent branches take the host's path and voices are the host's. The donor's weapon art and resources (a
  weapon object's sprite, entry 152) are not loaded for the host. The donor init's stores after the object went into
  the slot, if any, are not repeated.
- **Online:** the donor module must be on both PCs (the same DLC); both machines build the object and remap the same
  way; the state record's layout tag differs when the moves differ (refused, as before).
- **Tests (offline):** tools\hodproxy\tests\harness\test_bh_char.cpp `test_borrow` (the parse, both "from" forms, field order and
  values, remap by name / number / script state, no remap outside the state or with the mod off, set_state targets,
  16 refusals at load, the generated Simon 23 and Jonathan 23 rows; `"attack"` kept, none -1, three refusals);
  tools\hodproxy\tests\harness\test_charhost.cpp `test_borrow` (the enter thunk: with `"attack": 0` the record's four words
  and the direction call before the donor's enter; a remote copy writes none); tools\charhost\test_nativemoves.py
  (check_borrow takes 0 / 1, refuses 2, 0.5, true); `gen_charhost_borrow.py --check`.
- **Game checks owed:** B1 boot check; B2 Soma host with Simon's 23 (`"fields": {"0x260": 0}`) entered by
  `hod.set_state(p, "<name>")` from an input claim: the loaded and set-up lines, the swing plays (motion 0xBB),
  it hits and does damage, back to idle; B3 a second stage: no second "loaded" line, the set-up line again, no crash at
  stage end; B4 a remap target taken; B5 a refused borrow (Jonathan 23 on Soma) logs and the slot goes to idle;
  B6 a real Simon player in the party with the borrow across two stages; B7 online, two PCs;
  B8 (`"attack": 0`, 2026-12-05) Simon, Charlotte and Axe Armor 23 borrowed by a Soma host: each swing lasts its full
  motion (about 0.33 s, not 4-6 frames), hits a penned enemy every time it connects (not only once after a plain X),
  the attack can't be cancelled by moving; note what the weapon object draws.

# Strike repeat keys 0-127 (strike-keys session, 2026-12-05; coordinator 14's task, the user's question about key 4; Opus; game-checked 2026-12-05)

- **`hod.strike{..., key = k}` takes k = 0-127** (was 0-3); `strike` and `strike_target` (WASM) too. Strikes with one
  key share a target's repeat immunity, as before. A key out of range, or not whole, still raises in Lua ("key must be
  a number from 0 to 127" / "key must be a whole number from 0 to 127") and traps in WASM; no key (nil, -1) leaves the
  collider's byte at the init's 0, as before.
- **The collider byte** (+0x9F): keys 0-3 stay 0xFC-0xFF (unchanged: same immunity sharing as older proxies); keys
  4-127 run down from 0xFB to 0x80 (`bh_strike.h` `strike_key_byte`, `kStrikeKeyMax`). 128 keys, 128 distinct bytes.
- **What the game does with the byte** [code, the v0.6.0 recomp]: 82484180 (the collider submit) reads +0x9F
  (`lbz` + `clrlwi 24`) and passes it to the shape registration 823C4C40, which keeps it as a word at request +40. On
  a hit, 8224E4E8 picks the target's history table: one per attacking owner (+0xA4 of a collider, the object itself
  when its flags +8 have 2) only online with two or more players (8243F6D0) and an owner whose +2352 isn't 1;
  otherwise one shared table (and a seventh for an attack with no owner). The entry key is
  `(key & 0xFFFF) | team`, team from the request flags (flags & 1 -> 0x80000000, & 2 -> 0x40000000, & 4 ->
  0x20000000); a match whose byte +4 is set refuses the hit, else 8224AEA0 adds or refreshes `{key, 1, repeat}`.
  **0 is not special**: it is the key most of the game's attacks use. "Type" isn't part of the key.
- **The game's own keys** [code]: 262 calls of 823C4C40 pass 0 (143), a collider's +0x9F (118) or, in the player attack
  8244A450, the player's character module (+2340) method +976 (else 0). The +0x9F writers give the constants 0, 1 (822236B0),
  16 (82487EF8's type dispatch: `0 | 16`) and 32 (7 sites), or copy another collider's byte; the shot wrapper's byte
  is pushed into the shot module (+0x209) and back (no shot module calls its own setter); the whip setup 8246F5C0
  copies its weapon object's +0x68. No constant above 32. **Not read:** the values behind the module method +976
  and the weapon object's +0x68 (data); the old compiled Familiars used 0xFB and 0x80-0xBF in the game without a
  clash reported. So 0x80-0xFF is the free range as far as the code shows; a clash would only share a repeat window.
- **Online and replays:** the key never leaves the machine. A strike resolves on its caster's machine; a mod's net
  message carries whatever the mod sends (Uranus' ally heal is made again on each machine with the mod's own key).
  An older proxy refuses keys above 3 (the mod's error), so a mod that uses them needs this proxy on every machine.
- Code: `bh_strike.h` (`kStrikeKeyMax`, `strike_key_byte`, the Lua check, `wapi_strike` / `wapi_strike_target`),
  `features.h` `behaviour_strike_one`. Tests: test_bh_game (step 10: keys 4, 127, 0 reach the game; -1 / 128 / 1.5
  raise; the 128 bytes distinct and >= 0x80, 0-3 unchanged; WASM boxes: keys 127 and 4), the Nathan host proofs'
  checks. Offline runner: Dana's Nathan (v11) with Uranus + Salamander: the summon's view strike (key 4) and its
  particles strike; before, `key must be a number from 0 to 3` turned the mod off.
- **Game check PASS** (2026-12-05, lock slot 27): Dana's Nathan v11 through the Mod Loader, Uranus + Salamander, RB:
  the summon ran about 7 s, two penned enemies lost HP (5000 -> 4772 each), no error, the mod stayed on.

# Saved equipment and the save's items with no player: `hod.saved_equip`, `hod.owned(nil, ...)` (Dana's request, 2026-12-04; built, compiled, not tried in the game)

- **Why:** the host Nathan's Attribute cards show their pair with the equipped Action card through `hod.item_text` /
  `hod.menu_footer` (DSS gap 6 part 2). In a stage his script reads `equip.12` and the card counts off his player. On
  the menus before a stage no player exists: the `menu` event for that equipment screen (screen 3) names none (his
  v11 logs `menu screen 3 hands over nil nil`), so the rows kept whatever the last stage set, or the cards' own text
  in a fresh start, and a change of Action card there never showed. The compiled nathan-dss feature (nathan.h E7/E8,
  now `HOD_RETIRED_NATHAN`) read the save model at each query instead: the loadout at save + 0x28 + (character - 1) x
  60 and the inventory bytes at + 0x3E8.
- **`hod.saved_equip(character, slot) -> item or nil`** (WASM `saved_equip(character, slot) -> i32`, -1 nil):
  character 1-16's slot 0-14 in this machine's save model (82224948's word; the equipment screens' commit 823EBCC8
  and the setter 8245A400 both write it), a plain read as G5's (`gc::game_object`, no call), any time; 0 an empty
  slot; nil (-1) before the game object is made. A bad character or slot raises (WASM traps). `GameBridge::saved_equip`
  (features.h `behaviour_game_saved_equip`).
- **`hod.owned(nil, item)` / `hod.owned(nil, kind, index)`**: this machine's save inventory with no player (the
  inventory is one for every character); a player still has to be this machine's. WASM `owned(0, kind, index)` now
  answers for the save instead of trapping.
- **Use (the host Nathan's menus):** on each `menu` event with no player of his, `hod.saved_equip(id, 12)` (the Action
  card) and `(id, 8)` (the B sub-weapon for Item Crash's cost), `id` = `hod.data("characters").nathan.id`, and
  `hod.owned(nil, card)` for the pair level; the rows are set before the description and footer are drawn (the `menu`
  event fires before the footer).
- **Checks:** clang `-fsyntax-only` of hodproxy.cpp with the release build's flags (build.cmd) is clean; no test run
  here (the tests weren't run on this machine). wasmcheck.py knows `saved_equip` `i(ii)`.

# `hod.cast_skill`'s direction: the game's facing word (Dana's report, 2026-12-04; built, compiled, not tried in the game)

- **Symptom:** Nathan v11's Pluto + Serpent makes its second sub-weapon with `hod.cast_skill{kind = "subweapon", index,
  level, dir}`. Facing left it flew left; facing right it also flew left, with `dir` 1 and with 0 (0 is turned into
  the player's facing, 1, by `cast_skill_now`).
- **Cause:** the skill factory 82487EF8's r7 is the game's facing word, not a sign. The native cast 8244CA98 stores the
  character's vt+648 answer at launcher +88 and 8246FB18 passes it as r7 (0 right, 1 left). The sub-weapon spawners
  (82488250 by index) read it as non-zero = left: 8248B820 (axe) sets flag 2 only when it is 0 and picks its art by
  `== 1`; 82529F28 stores (dir != 0) at +380, 8250E3B0 (Bible) at +388. `behaviour_game_cast_skill` passed the API's
  1 / -1 unchanged, so every object faced left.
- **Fix:** `behaviour_game_cast_skill` passes `r.dir < 0 ? 1 : 0`. The API is unchanged (1 right, -1 left, default the
  player's facing). `hod.spawn_shot` (`behaviour_game_spawn_shot`) still passes its `dir` as it was: its users are
  enemy kits' shot modules, which were not checked here and work as they are.

# The `death` event and the "first" log lines (Catacombs online leftovers, 2026-12-05; coordinator 14's task; Opus; built, not game-checked)

GT-2c2 found that `behaviour: first death (thread n)` printed for a player's death, so it could not show Cerberus's.
**The API is as designed:** `death` (and `dying`, `hurt`, `hit`, ...) fires for every death of every object it covers,
every time, in every stage. Only the proxy's log line is once: `ev_note` (`bh_events.h`) prints
`behaviour: first <event> (thread n)` the first time each event fires in the process, for any kind of object and any mod.
It is a boot diagnostic (the hook runs, on which thread), never evidence that one object died.

- **For tests, a per-enemy line:** a declared enemy that starts dying logs
  `behaviour: enemy <id> dying (<n> this stage run; x <x>, y <y>)` the first time in each stage run (stage start to
  stage end, `g_stage_gen`), then at each power of two of its count in that run (2, 4, 8, ...). So "Cerberus died, once"
  is `enemy cerbs dying (1 this stage run ...)` and no `(2 this stage run` line. `features.h`
  `behaviour_enemy_death_note`, called where the thunk asks the mod's `dying` answer (once per object's death). Logged on
  every machine that runs the enemy (host and guests).
- A mod that wants its own evidence logs from its filtered `dying` / `death` handler (`hod.log`).

# v0.32: script art in every stage, and `menu_footer` on the Martial Arts page (Gabriel Belmont report, 2026-12-06; proxy session for coordinator 14; Opus; built, not game-checked)

Two reports from the Gabriel Belmont mod's author against 0.8.0 (`work/gabriel_report_1206/REPORT.md`). Both are
generic: every mod gets them; nothing in the proxy names that mod.

- **`hod.sprite` art loads again in every stage.** The proxy (`bh_art.h` `art_keep`) sent the game's skill-resource
  preload once per resource manager (`[0x8291D920]`, "one per stage") and took a new manager address as the sign of a
  new stage. The report shows no request after the second run's `stage_start`; most likely the same stage played twice
  got the first run's manager address back [read from the code, not seen in a log], so the second run sent no request,
  `hod.sprite_ready` stayed true from the first run and every `hod.draw` drew nothing (package art and game art alike).
  The load state is now also keyed by the engine's stage number (`g_stage_gen`, bumped at every stage start and end):
  a new stage starts the requests over (`art requested (attempt 1)` in the log after each `stage_start`), and
  `sprite_ready` is false until the art is found in that stage. Nothing changes for mods.
- **What the Martial Arts page draws [code, TU2 image]:** the page (book page type 20, built by the page factory
  82417E48 through 823EC468; its object at page+0x9C) never calls the footer 823E4AB0, whose only callers are the five
  footer screens (823E6340, 823EA0C8, 823F4090, 82434480, 8243A600). Its rows are set once when it is built
  (823EC7A0 -> 823ECD20 -> 823ED2E0, the input row `hod.menu_text("martial.<art>")` writes); its update 823EC8C8
  (vtable entry 3, each frame while the page is open) calls the cursor detail 823ED1C8 when the cursor moves. 823ED1C8
  sets the cursor art's description on the widget at +0x58 (the item description 823C90C0, so `hod.item_text` already
  works there) and a cost line on +0x5C: `"%s %d"` of text 0x100263 ("MP") and the art's cost (823CA298).
- **`hod.menu_footer(item, lv, mp)` now shows on the Martial Arts page:** for the art under the cursor whose item has
  a footer row, the cost line becomes `"<text 0x100269> <lv>  <text 0x100263> <mp>"` (the labels the footer screens'
  layout 1 uses, through the game's text lookup 823DC188, so in the game's language; a nil side is left out). No row:
  the game's own cost line. Written after 823ED1C8 and, when the cursor art's row changed since the last write, after
  the page update, so a row set in a `menu` handler shows the same frame without moving the cursor; a row withdrawn
  puts the game's line back (823ED1C8 called again). One widget, not the footer's two: a long label may not fit
  (not measured).
- **The `menu` event for screen "martial" now also fires every frame while the page is open** (before the page's
  update 823EC8C8), besides once when it is built (823ED2E0). The spec already said handlers must not count on how
  often it fires.
- **The in-stage pause menu [settled 2026-12-06, game check]:** the START menu in a stage (Resume Game, Help &
  Options, Achievements, Leaderboards, Download Content, Exit Game) has no Martial Arts page, and no `menu` event
  fires while it is open; the Martial Arts page exists only in the lobby's menu before a mission (user, 2026-12-06).
  Nothing to add for it. The text below is the reading from code before that check.
  Before: no screen there calls the footer, so before this change no `menu` event fired
  while it was open. Code that opens a book page of type 17 from a stage object (82399608: `ui+0x395 = 1`,
  `ui+0x398 = 17`) suggests the pause menu is book page 17 (823ED5A8, update 823EDAA8), whose Martial Arts tab is
  enabled by a count of owned arts (823ED898). If its Martial Arts list is the type-20 page above, the event and the
  footer line now work there too; if it is drawn by page 17 itself, neither does yet. The game check decides; a
  `menu` screen for page 17 is the next step if needed. [static only]
- Code: `bh_art.h` (`Art::stage_for`, `art_keep`'s `stage`), `features.h` `behaviour_art_keep`,
  `behaviour_martial_detail` / `behaviour_martial_update` / `behaviour_martial_cost` (hooks 823ED1C8, 823EC8C8;
  `hubmasks.h` regenerated). No new imports.

# v0.33: `hod.item_name`, an item's shown name at run time (item-name session, 2026-12-06; coordinator 14's task, a modder's request; Opus; built, not game-checked)

A modder's Offensive Gear item should rename itself as its owner's sub-weapon mastery rises ("Leather Whip", then
"Chain Whip"; the tier rule is `work/simon_whip_1206/FINDINGS.md`). `item_text` (DSS gap 6 part 2) changes the
description only, and §5.9's free strings were left out because they "would need text rows made at run time". They
don't: the game copies every text into a buffer its caller owns.

- **What the game does [code, TU2 image]:** the item name 823C8D50(item) -> text id (-1: none) is the description
  823C90C0's twin: the same item-kind switch, the name field of the kind's row (a weapon's +56, text table 0, against
  the description's +60, table 1). Its 51 call sites: 46 hand the id to the text copy 823DC188(buffer, 256, id) (two
  of them, 82434FE8 and 8243B110, beside the price 823C9C98), three to the text widgets' 823DE440 (the id kept, read
  later), the pickup popup 82448F08 keeps it for its widget [the read path inferred], and the pickup message 82460F40
  only tests it for -1 ("has a name" decides the name popup above the player). The shop list (`SHOP_RE.md` §2) skips
  an item whose formatted name is empty. None writes the id to the save or to a network message.
- **Every text read ends in 825B3890** (manager, buffer, size, category, table, index -> 0 found, 1 too long, 2 no
  such string, 3 no such file): 823DC188 into the caller's buffer, 825B3598 into the manager's own 1032-byte one,
  82481CD0 into a widget's 256 bytes. It writes the NUL first, decodes the TXRC string (UTF-8, `tools/hodlib/txrc.py`)
  and refuses a string whose length + 1 is over the size. The game's files are `category >> 4` (0-63); file 63 is
  past every text file the game loads, so category 0x3FF never names a game string.
- **`hod.item_name(item, name) -> true / false`**: item 0-8330's name wherever the game shows one is `name`:
  - a game text id (a whole number 0-0xFFFFFFFE, as `item_text`'s: category << 22 | table << 16 | index, e.g. a row
    of the mod's package text bank, so it follows the game's language), or
  - a string of 1-63 characters, each 0x20-0x7E, shown as it is in every language. Every game font has those 95
    glyphs (the three Latin fonts and the Japanese ones; `font.arc`'s glyph tables, 2026-12-06); the Japanese fonts
    lack most of Latin-1, so other bytes raise rather than draw nothing in one language. 63 bytes fit every buffer
    (the smallest is 256);
  - nil: the game's own name.
  WASM `item_name(item, text_id) -> i32` (-1: the game's own) and `item_name_text(item, name*, name_len) -> i32`
  (`name_len < 0`: the game's own; a bad name traps).
- **How a string is shown:** a string row answers 823C8D50 with the text id 0xFFFF0000 | its row (category 0x3FF,
  table 0x3F, index 0-255). The 825B3890 hook (`features.h` `behaviour_text_lookup`) checks the three numbers first
  (any other id goes on to the game untouched) and copies the row's name and NUL into the caller's buffer, answer 0.
  So the text lives in the caller's own buffer and there is no pointer to keep alive. A widget that kept the id of a
  row that has since been withdrawn or reused reads "" (answer 2) or the row's new name until its next refresh.
  A text id 0xFFFF0000-0xFFFF00FF given to `item_name` or `item_text` names such a row too (whatever string it holds,
  or ""): those ids are no game text.
- Rules as `item_text` / `menu_footer`: retained (callable at any time; nil restores), this machine's menus only, the
  latest mod in load order that is on wins, the same 256-row table (false when it is full; an off mod's rows are
  reused), the rows go with the mod record. A name on an item the game has no name for (-1) makes it nameable: the
  pickup popup then shows on this machine, and the shop list may list it if it is sold.
- **Online:** nothing is sent. The pickup message carries the item id; each machine formats the name with its own
  table, so other players see their own (or the game's) names.
- Code: `bh_menuitems.h` (`MI_NAME` rows, `menu_item_name`, `menu_name_text`, `api_item_name`, `wapi_item_name`,
  `wapi_item_name_text`), `bh_api.h` (registration), `features.h` `behaviour_item_name` / `behaviour_text_lookup`
  (hooks 823C8D50, 825B3890; `hubmasks.h` regenerated; both prologues movable), `tools/hodlib/wasmcheck.py`,
  `hod_names.json`. No new imports. Tests: the golden test's `item_name_rows`; test_bh_game's `test_itemname_lua` /
  `test_itemname_wasm` (17 checks). Example: `work/simon_whip_1206/whip_tier_names.lua`.
- **Game check owed:** a renamed weapon in the equipment screen, the shop, the pickup popup; a text id row in another
  language; boot (`features: on`, game code all 100 hooked functions TU2's).

# v0.34: gravity modifier (gravity session, 2026-12-06; GRAVITY_PLAN, Sonnet build; built, not game-checked)

Amends v0.25's "gravity stays a later stat" line: it is a stat now.

- **`hod.modifier{stat = "gravity", scale = s, add = n, player = p, ...}`**, WASM `modifier` stat **17**
  (`MS_GRAVITY`, `MS_LAST`). The chain runs on percent of stock (100 in); k = result / 100 clamped 0.25-3 (NaN -> 1).
  `source`, `weapon` and `part` are refused, as for speed and jump; WASM source other than -1 traps, stat 18 traps.
  Removed from the "not in this engine build" list.
- **Engine:** ctrl+708 (f32, stock 580, the player's gravity) is held once per player update (`features.h`
  `behaviour_gravity`, right after `behaviour_mp_regen`, before the game's update, so this update's state enters copy
  the held value into body+348): the written value is base x k within 145-1740 (the host templates' `jump_g` range). The
  base is the record's while the field still holds what was written, else the field (a host's `move.gravity_scale`
  write, a respawn's init): never compounds. Removing the gear puts the base back, only over the engine's own value.
  Own table `g_grav` (16 records keyed by the ctrl, own lock, early-out when no modifier is live and no record held);
  `bh_move.h` `regen_commit` takes a clamp (`grav_clamp`), mp_regen's 0-10000 unchanged.
- **Mid-air:** when body+348 holds exactly the old field value (an arc that copied it) it gets the new value too; any
  other body+348 (0 on the ground, the dive kick's, a constant) is left. Jumps: height / k, rise time / k; knock-back
  and bounce arcs that read ctrl+708 scale too; the fall speed cap (480) is the module's and unchanged.
- Per player on every machine, local physics only (not saved, not sent). Host characters: the modifier multiplies their
  `move.gravity_scale`. `hod.set(p, "move.gravity_scale", k)` stays host-only; `hod.gravity(h, px_per_s2)` stays unbuilt.
- No new hook or import; `wasmcheck.py` and `hod_names.json` need no change (no stat list in them).
- Tests: test_bh_rules (k, held value, the hold's records and the body+348 rule, Lua and WASM acceptance and refusals).
- **Game check owed:** G1-G6 and O1 of the plan (flat test level; ctrl+708 290 at rest with scale 0.5, body+348 in the
  air, peak about 2x, air time about 1.4x, double jump, toggle mid-air, water, host Simon).

## v0.35: `subweapon_cost` built (2026-12-06; game check owed)

The event and the modifier stat both work now (Lua and WebAssembly). Plan: `work/api_plans_1206/SUBWEAPON_COST_PLAN.md`.

- **Hook:** 823CA298 (item type r3, index r4 -> the u16 MP cost in r3; 17-byte prologue, size 0x720). It has four exe
  callers; only the throw's, inside the shared sub-weapon input 82450C88 (return 0x82450ED8), is changed. The other three
  (menus 823E4AB0 / 823ED1C8, the player's construction 82445D78) go straight on, so **menus keep showing the native
  cost**. At the throw call r26 is the player entity and r31 the item id: both are read before the game's call. The same
  r3 feeds the MP check and the spend, so a new cost is both needed and paid; a cost above the player's MP makes the game
  refuse the throw itself. Local players only (the cost is read and paid on the thrower's machine; remote copies replay
  the cast with no cost read: no online rule). The item must be 1-8331; any other value does nothing.
  8246D8E8, which older notes (RESEARCH_BEHAVIOUR_FACTS row 58, the threads amendment) call the cost, is a generic
  table-row lookup (about 60 callers): not hooked.
- **Event:** `hod.on("subweapon_cost", function(p, item, cost) return n end, {player = p})`: `item` the global item id
  thrown, `cost` the cost so far (the row's value after the modifiers); a number answer is the new cost (a non-number or
  NaN is ignored). Filters `player`, `character`. WASM: `on` with `v(iiF)`, `answer("cost", n)`. Blocking class: the owner's
  own update (the throw), as `cast`.
- **Modifier:** `hod.modifier{stat = "subweapon_cost", scale, add, at_least, at_most, order, seconds, player, item = id}`
  (WASM stat 18, `MS_SUBWEAPON_COST`; `MS_LAST` moves). `item` (1-65535; refused for any other stat) limits the
  modifier to that item (stored as `atk`'s `weapon` is). WASM (follow-up 2026-12-06; it had no item field before):
  `modifier`'s `source` is the item id 1-65535 for stat 18, as stat 6's is the weapon index; -1 every item; 0 or above
  65535 traps. Lua's `source`, `weapon` and `part` are refused. Modifiers run first, then the handlers.
- **Rounding:** the final cost is `floor(x + 0.5)` clamped to 0-65535; 0 is a free throw.
- **Covered:** the B-slot item path of every exe-driven character: sub-weapons, Soma's bullet souls, Shanoa's B-slot glyphs
  (`item` tells them apart). **Not covered:** Charlotte's spells, Maria's beasts, the held items (824501D0's 0x100 path),
  host characters whose template replaces B, Nathan's DSS port (module code, it refunds itself). Rusty's DLC shot modules
  only if they use this path [guess].
- Tests: test_bh_events (Lua chain, rounding, answers ignored, WASM acceptance and bad signature, WASM answer), test_bh_rules
  (stat, `item` filter and refusals, clamps, WASM stat 18, stat 19 refused), fields golden (the call site: the throw's
  return address only, remote, dead, item range, no wanter). Hook fingerprint: hubmasks.h (101 functions).
- **Game check owed:** plan section 5 S1-S8 (custom test level, knife and axe, a bullet soul; MP before and after).

## v0.36: enemy keys (2026-12-06; Mod Loader only, no proxy change)

Section 9's enemy keys, settled (plan `work/api_plans_1206/ENEMY_KEYS_PLAN.md`). Section 9 predates the clone kit; an
enemy's data now lives in the manifest's `enemy_kit` (`"module": "DLL_xxxxx"`, `"slot": "auto"`), so a second copy in the
behaviour block would be two places for one fact:

- **Dropped, refused with a message that names where each lives:** `stats`, `drops`, `soul` (the kit's `stats`: hp, attack,
  defense, points, resist, common, rare, common_chance, rare_chance, soul, soul_chance), `compendium` (the kit's `title`,
  `desc`, `portrait.png`), `sprites` (the kit's `files` or an art recipe; `hod.enemy_sprite` at run time), `voice_bank`
  (the kit's `voice`; the `bank` option stays; `hod.sound` plays any declared bank), `script` (every script of the mod gets
  its enemies' events; pick one with `{filter = {enemy = "<id>"}}`). The section 9 example above is read with these keys
  removed.
- **Built, Mod Loader only:** `touch: {"status": ["poison" | "curse" | "stone", ...]}` (1-3 different names, nothing else in
  the object; enemies only) is one field line `setup attributes or <mask>` (poison 0x4000, curse 0x2000, stone 0x8000,
  or'd), written first among the enemy's field lines (it counts towards the 32-line cap). The hit is the game's own touch
  hit, so a player's status immunities apply. Poison by touch is game-proven (the CotM Poison Worm); curse and stone use
  the same word and damage path but are **not game-checked** [guess]. Stone has no timer on a player: a player who does not
  mash out can be stuck. Needs a proxy with `hodfields 1`; no proxy change.
- **Dropped:** `assets.textures` and `draw_quads` `source = {texture}`. The proxy draws quads through the game's own sprite
  draw, so a texture is a one-frame `.opd` sprite listed under `assets.sprites`, drawn with `source = {sprite, frame}`
  (u/v 0..1 spans the frame). Refused with a message that says so.
- **Game check owed (touch):** a penned melee clone on a custom test level: `["curse"]` -> curse timer +2816 (10.0 counting
  down), `["stone"]` -> +2820, `["poison"]` -> +2812 (30.0), and ability 39 refuses the curse; read +0x1DC of the clone.
- Tests: `tools/hodlib/test_behaviourmod.py` (each message, masks, order, refusals, the 32-line cap).

## v0.37: menu event character (2026-12-06; built, offline-tested; game check owed)

The `menu` event's second argument is the character id on the equipment screen (`"equip"`), where it was nil: the footer
hook (features.h `behaviour_menu_footer`, `behaviour_equip_character`) reads the game context's byte +0xFC1 (GameData+4033,
the current character's id, set at Character Select and read by the equipment list 823EAC40) [code]; nil without a game
object or outside 1-63. A generic mod can now tell whose equipment screen is open and read that character with
`hod.saved_equip(id, slot)`. The Character Select screen (`"select"`, the character under the cursor) and
`"select-confirm"` already passed an id; the other footer screens and `"martial"` still pass nil. Section 5.9, the `menu`
row of the event table and the section 9 patterns of the save-data notes name `hod.saved_equip` / `hod.owned(nil, ...)`
instead of the never-built `hod.save_slot`. `hod.saved` is not built (`SAVE_SLOT_PLAN.md`).
- **Game check owed:** on the equipment screen before a stage, log the second argument and compare it with a guest read of
  `0x829345A0 + 0xFC1`; one character, then another after Character Select.
# v0.38: `hod.menu_value`, the status pages' numbers (menu_value session, 2026-12-06; MENU_VALUE_PLAN, Opus build; built, not game-checked)

Replaces §5.9's "`hod.menu_value(name, value)` ... names from a fixed list" and §F's `{add = n}` note.

- **What the game does [code]:** the status summary 8245D9A0(r3 character, r4 out) fills a 0x60-byte block of floats
  on its caller's stack: r3 != 0 that character's numbers from the save (base 8245CE90, then the 15 equipped slots,
  id < 16 checked); r3 0 the live local player's (8245CCE8 -> the object; its component at +0x924; the component's
  vt+576 is the id; HP/MP now from vt+660 / vt+664). No local player: it returns at once and the block is never
  written. Only menu code calls it (the 18 status getters 823E4348-823E4950, the equipment screens' readers, the
  status page's widgets 823EE6E0 and the resistance page's 823EF3C0): nothing reaches a stage, the save or the net.
- **`hod.menu_value(name, value [, character]) -> true / false`**:
  - `name`: `hp` (+0x00), `mp` (+0x04), `hp_max` (+0x08), `mp_max` (+0x0C), `atk` (both hands), `atk1` (+0x10),
    `atk2` (+0x14), `def` (+0x18), `str` (+0x1C), `int` (+0x20), `con` (+0x24), `mnd` (+0x28), `lck` (+0x2C),
    `resist.<element>` (+0x30 + 4i: slash, strike, pierce, fire, ice, lightning, holy, dark, poison, curse, stone).
    The 12th resistance float (+0x5C) is not exposed (no getter reads it). Any other name raises.
  - `value`: a whole number or `{set = n}` (show n), `{add = n}` (the game's number + n), nil (withdraw the row);
    n -99999..99999. A float, a string, `{}`, a table with both keys raise.
  - `character`: 1-16 (the save's id, as `hod.saved_equip` and the `menu` event's argument) or nil (every
    character); a row for one character and a row for nil are separate rows. 0, 17 or a non-number raise.
  - false: the shared 256-row menu table (`item_text`, `menu_footer`, `item_name`, `menu_value`) is full; an off mod's
    rows are reused. Retained (callable at any time), this machine's menus only, the rows go with the mod record.
- **Several rows on one number:** applied in load order, mod by mod (lowest `mod->index` first); inside a mod the
  any-character row, then this character's; inside those by name (so `atk` goes before `atk1` / `atk2`). `set`
  replaces the number so far, `add` adds to it: the latest mod's `set` wins and adds stack. Rows of mods that are off
  are skipped. A word that is not a finite number is left alone.
- **WASM** `menu_value(name*, name_len, mode, value, character) -> i32` (`i(*iiii)`): mode 0 set, 1 add, -1 withdraw
  (value ignored); character 0 every one, 1-16 one; 1 written, 0 the table is full. A bad name, mode, value (past
  +-99999) or character traps.
- **Only the shown numbers change.** The game's stats, damage and the save are untouched (use `hod.modifier` for real
  stat changes; those already show on the status page, below). The game's clamps still apply after the rows (stats
  0..999, resistances -999..999, max HP/MP 0..9999, HP/MP now clamped to max): `set` 5000 STR shows 999. A number
  changed while a page is open shows the next time the page draws its numbers [unchecked: whether 823EE6E0 runs every
  frame]. If an equipment screen previews "with this item" through 8245D9A0, a `set` row hides the difference; use
  `add` for bonuses [unchecked].
- **The hook (`features.h` `behaviour_status_summary`, the existing order-5 row at 8245D9A0):** after `next()` (the
  game and the compiled features at orders 10-61) and the modifier chains (now `behaviour_status_modifiers`, unchanged),
  `behaviour_menu_values`: nothing unless the menu table has rows and the block is readable; the character as the game
  reads it (r3, or for r3 0 the local player's component's vt+576 through `hub::call`; no player or no component:
  nothing); the block's 24 words read, `menu_value_apply` (rows copied under the shared lock, sorted, applied), only the
  words a row touched written back. No new hook, fingerprint or hubmask; the table needs no per-kind count (the hook
  tests the table's row count, then scans 256 rows under the shared lock: about 20 calls per page refresh).
- **[unchecked] engine facts:** INT +0x20 / CON +0x24 (the page draws +0x1C, +0x24, +0x20, +0x28, +0x2C as STR, CON,
  INT, MND, LCK; Shield Rod puts INT at +0x20); poison +0x50 / curse +0x54 (`kElementBits` has curse before poison);
  which of +0x10 / +0x14 is the right hand (the names say first / second slot).
- **Online:** nothing is sent; each machine's menus show its own mods' rows.
- Code: `bh_menuitems.h` (`MI_VALUE` rows: item = character << 8 | the name's index, a = value, b = mode;
  `kMenuValueNames`, `menu_value_apply`, `api_menu_value`, `wapi_menu_value`), `bh_api.h` (registration),
  `features.h` (`behaviour_menu_values`; the status summary split), `tools/hodlib/wasmcheck.py` (one import, appended:
  the master renumbers nothing, imports are by name), `hod_names.json`. Tests: the golden test's `menu_value_rows`;
  test_bh_game's `test_menuvalue_lua` / `test_menuvalue_wasm` (`test_bh_game_menuvalue.inc`, `wasm_test/menuvalue.c`).
- **Game check owed** (MENU_VALUE_PLAN §5.2): a lobby status page (per-character rows, INT/CON places), the START menu
  status in a stage (HP "1/max" after damage), the resistance page (poison/curse), an equipment screen's preview, the
  refresh timing.
# v0.39: the martial-art launcher (Reserve 30, 2026-12-06; MARTIAL_LAUNCHER_PLAN; built, not game-checked)

Amends G7b's cast kind 10 row ("power only"): `hod.cast_skill{kind = "martial_art"}` now performs an art.

- **`hod.cast_skill{player = p, kind = "martial_art" | 10, index = art}`** -> **true** or **nil** (no handle: no object
  is made). p's character performs its own martial art `art` (the base `martialartsset` row) the way a pressed command
  does. `level`, `x`, `y`, `dir` are accepted and not used. WASM `cast_skill(p, 10, art, level, x, y, dir)` -> 1 / 0;
  for kind 10 the last four are neither used nor checked (NaN and 0 don't trap). No new import.
- **nil when:** p isn't this machine's live player; no game scope (a game call can't be made); p's character asks no
  commands (ctrl+528 bit 1 off: Shanoa, Yoko, Fuma, Axe Armor); no command of its with type 10 answers `art` (type-9
  characters: Simon, Soma, Alucard, Charlotte; an art outside the character's own list); the art isn't usable (the
  game's ctrl+836 test answers 0); MP is under the art's cost; a request is already waiting (the game's ctrl+356, or
  this call's own one not yet placed).
- **true means "placed like a pressed command".** The game's starter (in the neutral states' updates) still makes its
  own checks that frame: this machine's player, can-act (ctrl+596), not busy (entry 42), MP >= cost. A state that may
  not be cancelled (mid-attack, hurt) refuses it with nothing spent. The starter pays the cost: **a script never
  spends MP for an art launched this way** (the Tackle double payment; the game's check and payment: `proxy_notes/RESEARCH_BEHAVIOUR_FACTS.md` "Martial arts:
  how the game checks and pays MP").
- **Characters:** Jonathan, Julius, Maria, Richter (type-10 commands), and host characters on those templates, whose
  `commands` data answers the martial query (their entry for a command replaces the stock one). A host state that
  replaced the command's state runs as for a pressed command.
- **Engine:** the game's chain (recompiled code): the think 82446AD8 builds the input (824495E8), asks entry 265
  (ctrl+528 bit 1), runs the matcher 82449A40: entry 267 the command index, entry 268 its type and art, the cost from
  `8246E8E8(art)` (+34 u16; 0 without a base row), then **ctrl entry 89** (vtable +356: r4 command, r5 art, r6 -1,
  r7 0, r9, f1 cost), which stores the request (ctrl+352 = 1, +356 = (ctrl+336)[command], +364 art, +376 cost) unless
  +356 is set. The call checks through the bridge (`GF_MARTIAL` op 0, `features.h` `behaviour_martial_find`: the same
  command scan, ctrl+836 (12, art), the row's cost, +356) and MP, and leaves one request per player (`bh_skill_api.h`
  `martial_cast`, `g_martial`). The input hook (`features.h` `behaviour_input`, after the input handlers, in its game
  scope) places it with op 1 (`martial_take`): entry 89 through the vtable with the matcher's arguments. That is the
  point right before the think's own matcher, so the request lands where a pressed command's does; the matcher's own
  entry-89 call then finds +356 set. A request not placed within 2 stage frames, or from another stage, is dropped.
- **Online:** only this machine's player (the starter needs ctrl+556 == 1; the input hook runs for local players only).
  The result is the same fields and state change as a pressed art, which the game syncs; nothing new is sent. Saves:
  none. Base-game enemies: untouched.
- **[unchecked]:** what ctrl+836 tests (read as "the art usable / owned"); r9 = 1 (the matcher passes entry 267's out
  word != 5, which no starter or martial state read so far uses).
- Code: `bh_game.h` (`GF_MARTIAL` = 18, `GF_COUNT` 19), `bh_skill_api.h` (`martial_cast`, `martial_put`,
  `martial_take`, the Lua and WASM kind-10 branch), `features.h` (`kBhMartialRow`, `behaviour_martial_find`,
  `behaviour_martial`, the `behaviour_input` step), `charhost.h` (`behaviour_martial_host`). No new hook.
- Tests: `tools/hodproxy/tests/harness/test_bh_martial.cpp` (`build_martial.cmd`, wasm `wasm_test/martialmod.c`: Lua and WASM,
  the refusals, the one request, its drop after 2 frames, at a stage end, the game's own pending request winning);
  the golden test's `martial_bridge` (the command scan, host seat, entry 89's arguments and f1).
- **Game check owed** (flat test level, one penned zombie; reads: ctrl = player +0x924): Jonathan with an owned art
  launched from a key: ctrl+352 / +356 / +364 the frame of the call, then ctrl+572 the command's state, MP down by the
  row's cost once, the motion and hit; the same art pressed (the same fields and ctrl+376); an art not owned (nil:
  confirms ctrl+836); MP under the cost (nil); mid-attack (true, nothing happens, nothing spent); Simon and Shanoa
  (nil); online, the guest sees the host's art.
# v0.40: Lua/WASM parity and the store's replay rule (parity session, 2026-12-06; PARITY_PLAN parts 1 and 2a-2d, Sonnet build; built, not game-checked)

- **1. The store is read-only while `hod.is_replay()` is true** (v0.22 E's rule, now built). In a `display` handler
  (the display event or a state's display function, `EV_DISPLAY`) `hod.store.set`, `clear`, `set_version` and WASM
  `store_set`, `store_clear`, `store_set_version` return false / 0 (Lua's reason `"read-only (is_replay)"`), and
  `hod.store.writable()` / `store_writable()` are false. Reads (`get`, `keys`, `size`, `version`) and `status()` are
  unchanged. One mod log line per start: `store: write refused (is_replay)`. A timer made there runs later outside the
  handler and may write. Code: `bh_store_api.h` (`lm_is_replay` / `wm_is_replay`, shared with `hod.is_replay` /
  `is_replay`; a `replay` argument on the four write helpers), `bh_store.h` (`store_refused_replay`).
- **2a. WASM `hit` takes the strike:** `on("hit", fn)` takes `v(iiFi)` or `v(iiFii)`; the 5th argument is the strike
  handle that made the hit (what `strike` returned), 0 for every other hit. Old 4-argument modules are unchanged
  (`ev_wasm_run` passes as many arguments as the handler has). No new import.
- **2b. WASM `modifier` `weapon`:** for stat 6 `atk`, `source` is the global weapon index 0-65535 (Lua's `weapon`),
  -1 any; 65536 or more traps. Before, any source other than -1 trapped for atk, so no module changes meaning.
- **2c. `draw_pivot`** (new import, `"i(iiFFFFFFiiFii*iii)"`): `draw_palette`'s arguments, then `pivot_x`, `pivot_y`
  (whole frame pixels, -4096..4096, out of range traps), as `hod.draw{pivot_x, pivot_y}`. `draw_quads` has no pivot
  (Lua's neither).
- **2d. `on_miss`** (new import, `"i(*iiii)"`): `on_miss(name, len, fn, order, miss) -> i32` registers a `cast`,
  `item_use` or `pickup` handler (on's signature for that event) with Lua's `miss=`: 0 native, 1 handled, 2 refuse,
  the answer when it can't run: its mod's lock busy when the chain is built or when its turn comes, or its run trapped.
  In hod_init only; other events, values or a later call trap. WASM handlers have no filter, so a declared miss answers
  every cast / item of that event. Before, a busy WASM mod's cast handler let the game's own cast through. Code:
  `bh_wasm.h` (`WasmHandler::miss`, `WasmMissDecl` table, published as Lua's `cast_misses`), `bh_events.h` (`ev_chain`
  adds a busy mod's WASM misses; `ev_block` applies a WASM handler's miss on a busy lock or a failed run),
  `bh_reload.h` (`wm_hollow` empties the table).
- **Imports:** 2 new (`draw_pivot`, `on_miss`, at the end of `kImps`); `wasmcheck.py` lists them; `hod_names.json`
  unchanged (WASM-only names). No hook, no hub row. No new event, stat or enum value.
- **Tests:** test_bh_store `test_replay_rule` and its WASM checks (156); test_bh_events `test_wasm_objects` (the 5-argument
  hit, a strike's and a plain hit); test_bh_rules (WASM atk by weapon, 65536 traps); test_bh_game `test_body_wasm`
  (draw_pivot reaches the DrawCmd, 4097 traps); test_bh_castfire `test_wasm_miss` (busy lock, trap, refusals, wm_hollow).
- **Game check owed (rides on others):** a host character test mod whose display handler writes the store (one log line,
  no key on disk after stage_end); a 5-argument WASM hit handler logging the strike handle against `strike`'s.
# v0.41: `hod.modify_item`, give or take a mod's declared items (grant_item session, 2026-12-06; coordinator 14's API batch; `work/api_plans_1206/GRANT_ITEM_PLAN.md`; built, not game-checked)

**The call.**
- Renamed from `hod.grant_item` on 2026-12-07 (user: it gives and takes); the old name never shipped, so no alias.
- Lua: `hod.modify_item(p, item, change)` or `hod.modify_item(p, kind, index, change)` -> bool. The item forms are
  `hod.owned`'s: an item id 1-8330, or a kind (1-15 or a name in `hod.item_kinds`) and its index 0-65535. Use the
  `items` data file's `id` (or its `type` and `index`).
- `change` is a whole number from -9 to 9, a change and not a target. Above 0 gives that many, up to the item's maximum
  (`823C9800`: 9 for most kinds, 1 for kind 15). Below 0 takes that many, down to 0 (-9 takes every copy). 0 does
  nothing and returns false, not an error, so `hod.modify_item(p, id, want - have)` is safe.
- true: the change is queued for `p`'s next drain (this machine's live player, as `hod.equip`). false: a remote copy, a
  dead player, a stale handle, or a change of 0. Read `hod.owned` again on the next update to see the new count.
- **Raises** (WASM traps): `p` is not a player; the kind, index, id or change is out of range; the item is not in this
  mod's `behaviour.items` ("the item is not one of this mod's behaviour.items"); the item's kind is 1 (money) or 2
  (hearts), which are not inventory items (their maximum is 0).
- WASM: `modify_item(i32 p, i32 kind, i32 index, i32 change) -> i32`; kind -1: index is the item id. 1 queued, 0 not.
- Owner-only (§3): only the machine that owns `p` changes anything. Nothing is sent online.
- No name popup (a mod can draw its own text); nothing on the menus outside a stage (it needs a player); the save
  file is written at the game's next save, as for a chest.
- Cost `kGameCallCost * 4` (256). At most 64 queued per mod per frame (the deferred queue's limit).

**The declared items.** The Mod Loader's `items` data file (a block's `behaviour.items` with this start's numbers:
`{name: {kind, type, index, id, cast, uuid}}`; a mod's own data can't use the name: refused at check time, `behaviourmod`
"the Mod Loader's own data file"). The engine reads it at each load and reload into `Mod::grants` (the first 256 entries; an
entry whose `type` (0-15), `index` (0-65535) or `id` (1-8330) is not a whole number in range is skipped: not grantable,
and the mod still loads, since scripts read the same file and an older Mod Loader's or a test's file may lack `type`). Type 0 is `hodtools test`'s offline numbering. No new manifest line and no proxy mark. A mod without an
`items` file grants nothing.

**The game side (`features.h` `behaviour_modify_item`, through `GF_MODIFY_ITEM`).** At the drain, for this machine's
live player with a character id 1-15:
- `have` = the save byte at game +0x1018 +0x3E8 + id, >> 4 (`hod.owned`'s read); `max` = `823C9800(id)`.
- **Give:** n = min(change, max - have); none when n ≤ 0 (full, or a maximum of 0). The chest's give
  `82459050([p +0x9CC], id, n)`: the stage score (100 x n; 5000 x n for kind 14; 0 for kind 13), the live inventory map
  `82459868` (its insert takes n unclamped: never more than the room) and the save byte through `82224B48` (bit 0 found,
  bit 1 collected: 300 collected items reach the achievement `82227480(9)`, as chests). Then `8245ABE8([p +0x9C8])`.
- **Take:** n = min(-change, have); none at 0. The consumable's (and the shop sell's) take
  `82459188([p +0x9CC], id, n)`: the map entry lowered or erased, then `82224B48(save, id, -n)` (bits 0 and 1 stay).
  Then `8245ABE8`.
- **A take to 0** unequips the item from each of `p`'s slots that holds it. Slot 14 by the consumable's own path:
  equipment +76 = 0, the save's per-character slot-14 count byte (save + 12984 + character - 1) = 0, the save's slot-14
  word cleared, then `8245A7D0(equipment, 14)`. Slots 0-13 by the menu's remove (`hod.equip(p, slot, 0)`: `822248A8`'s
  default, then the setter `8245A400`, whose hook fires the `equip` event). A take that leaves copies lowers +76 and the
  slot-14 count byte to at most the copies left [unchecked]. Other characters' saved loadouts are left to the game's
  own repair at their next stage start (`82459E30` / `8245A000` / `82224A50`).
- r3 1 when the count changed; a refusal is logged once, then at powers of two ("hod.modify_item: item N change +n not
  made (...)").
- No new hook and no fingerprint: plain game calls through `hub::call`, as `behaviour_equip`.

**Official items (addendum 2026-12-07, user: "Allow it").** A `behaviour.items` entry may also name one of the game's
own items: `{"official": <index>, "kind": "<itemslots.KINDS name>", "name": <optional text>}`, e.g.
`{"official": 2, "kind": "consumable"}`. The index is 0 to the kind's `official` - 1 (`hodlib/itemslots.py` `KINDS`:
weapon 145, armor 250, subweapon 20, soul 90, darkmagic 5, spell 26, glyph 8, spirit 3, beast 5, martial 11,
consumable 64, special 12), so never a mod's number (new items, pins and reserved numbers start at `official`); money
and hearts are refused. The data file gets the fixed `type`, `index`, `id`, `cast` and `uuid` null; nothing enters the
item registry or the save remap. Indexes from `itemslots.BASE_COUNT[kind]` up are an official DLC's (weapon 135+,
armor 231+, subweapon 12+, soul 53+, spell 23+, glyph 5+, consumable 62+, special 9+): when that DLC's table is not
installed the mod is incompatible at Start, so no save entry is written for an item the game has no row for. The proxy
is unchanged (it matches the file's `id`, or `type` and `index`). `hodtools test` gives an official entry its real
numbers. [unchecked] in the game: `C-api-grant-official`.

**The Mod Loader.** A behaviour mod whose scripts name `modify_item` (a byte scan of its Lua and WASM files,
`behaviourmod.grants_items`) is listed with `grants_items` and `backup: ["saves"]`: the confirm before it goes on says
"This mod can add or remove items in your save", and the saves are backed up first.

**Offline.** `hodtools test`'s runner keeps a count per item id (0 at each test), applies the clamps at the drain
(a call line "modify_item <id> +n -> count"), and `hod.owned` reads it.

**Code:** `bh_mod.h` (`Grant`, `Mod::grants`), `bh_game_api.h` (`grants_config`, `api_modify_item`, `wapi_modify_item`,
`CO_GRANT`), `bh_loader.h` (the read after the data), `bh_game.h` (`GF_MODIFY_ITEM` = 18, `GF_COUNT` 19), `features.h`
(`behaviour_modify_item`), `bh_api.h` (Lua table, WASM import at the end), `wasmcheck.py`, `hod_names.json`,
`behaviourmod.py` (`grants_items`), `hodmods.py` / `loader.js` (the notice), `hodmodtest/runner.cpp`.
**Tests:** test_bh_game (`test_bh_game_grant.inc`: Lua and WASM, both forms, queued / remote / dead, raises and traps,
the refusal log, the `items` file's shapes), test_bh_fields_golden (`grant_calls`: the calls in order, the clamps, the
slot removes), test_modtest (the runner), test_behaviourmod (the data name refused in a .hodmod, `grants_items`).
**[unchecked], for the game check:** +76 and the slot-14 count byte on a partial take; whether `8245A7D0` passes the
`equip` event's hook; whether a newly owned martial art (kind 12) works at once or only after equipping.
**Game check owed:** G1-G7 of the plan (a plain test level; save byte and loadout words read from guest memory).
## v0.42: `menu_draw` (part 1: Character Select; 2026-12-06, built; not tried in the game yet)

Plan: `work/api_plans_1206/MENU_DRAW_PLAN.md` (Reserve 27). Replaces §5.9's `hod.menu_draw` sketch for Character
Select; the equipment / status screens and the Martial Arts page are part 2 (they raised in this build; part 2,
v0.51, draws on them).

**Lua.**

```
hod.menu_draw(sprite, frame, x, y, {screen, name, depth, scale_x, scale_y, angle, opacity, flip, tint, blend,
                                    palette, pivot_x, pivot_y}) -> true / false
hod.menu_draw(nil, {screen, name}) -> true       -- withdraws that row (none there: true too)
hod.menu_draw_clear([screen]) -> count            -- this mod's rows withdrawn (on that screen, or every screen)
```

- **Retained** (v0.9 "Menus fully retained"). A row is keyed by (mod, screen, name); a second call with the same key
  replaces it. Callable at any time (load, `stage_start`, any event, the `menu` handler). The proxy draws every row of
  the shown screen each menu frame until it is withdrawn, the mod goes off or its record is freed. Animate by
  re-setting the row (a table write) in a `menu` handler.
- `screen` (required): a `hod.menu_screens` name or code. This build draws on `"select"` only; the other screens raise
  "not in this engine build (only "select")" (part 2); `"select-confirm"` raises (an event, not a screen).
- `name`: 1-31 bytes 0x21-0x7E, default `"1"`.
- `sprite`: a `hod.sprite` value; a `hod.body_sprite` value raises (no players in menus). `frame` 0-65535 within the
  file's count (raises past it once the boot check knows the count).
- `x`, `y`: the menu's own pixels, rounded to integers as the game's own menu draws pass them. **[unchecked: G1]** a
  1920 x 1080 space, origin top left, y down (the numbers Character Select passes: x 753-1713, y 639-648).
- The options mean what `hod.draw`'s mean, with the same ranges (`bh_draw_api.h` `lua_draw_opts`). `depth`
  (-1e6..1e6) is added to the menu sprite's own depth and may go below it (`hod.draw`'s only raises). `list`,
  `relative`, `palette_of` and `layer` raise "not for menus": the row keeps the menu's own UI render list.
- `false`: the table is full (64 rows over the mods that are on; an off mod's rows are reused). Bad arguments raise.
- `hod.sprite_ready(sprite)` answers for the menu too: a sprite with a row on the shown screen is loaded there.
- Any mod (not host-only). This machine's menus only: nothing is sent, the menus are not synchronised state.
- Rows of several mods are drawn in load order (a later mod over an earlier one).

**WASM.** `menu_draw(screen, name*, name_len, sprite, frame, f64 x, f64 y, flags, tint, f64 scale_x, f64 scale_y,
f64 angle, f64 opacity, palette, f64 depth) -> i32`, signature `i(i*iiiFFiiFFFFiF)` (flags: bit 0 additive, bit 1
flipped; tint 0xRRGGBB; palette -1 or 0-255; name_len 0: `"1"`; sprite < 0 withdraws the row; 1 / 0; a bad value
traps; no pivot, as `draw`); `menu_draw_clear(screen) -> i32` `i(i)` (screen -1: every screen; the count). f64 where
the plan said f32, to match `draw`.

**Engine facts.**

- [code] Character Select's draw 82412880 (the hook `behaviour_select_draw`, already installed) returns at once when
  the menu's byte +334 is 0; otherwise it draws the instances at menu +212 / +216 / +220 with the sprite draw 823D2648 /
  823D31C8 and integer x / y (the instance at +212: frame 4 at (x, 639) on the cursor's portrait).
- [code] 823D2648 queues its packet in the instance's own render list (+0x78), so a copy of a menu instance lands in
  the menu's list. The menu overlay 823DCD28 uses list 10 (the UI list).
- The proxy's draw (`features.h` `behaviour_menu_draw`), right after the game's own draw in that hook: the template is
  the instance at menu +212 while +334 is set (read in the same hook, never kept across frames). Each row: the
  template copied to the guest block "behaviour-menu" (0x340 bytes), its depth +0x60 moved by the row's `depth`, then
  `gc::copy_draw` on that copy with the row's resource, frame and options (list 0xFF: the template's own, never raised
  or lowered). The draw hook reads the row table with a try-lock and draws its last copy of the same screen when a mod
  holds the table that instant (never waits). (The plan's three-buffer epoch was not needed: the menu draws run on the
  game thread only.)
- Loading: `gc::art_keep` / `art_resource` now take the lookup instance (`body`) instead of the owner (the stage pass
  passes owner +0x2C: no change there); the menu pass passes the template, with the stage generation as its key (a
  menu between stages has its own: it requests again). Only sprites with a row on the shown screen are kept.
  **[unchecked: G3]** whether the resource manager `[0x8291D920]` and registry `[0x8291D9C4]` are set on Character
  Select (when not: nothing is drawn, `sprite_ready` stays false, the proxy logs "menu_draw: no resource manager on
  this menu" once), and whether the game's sprite lookup 823D2520 works on a copy of a menu instance as on a body's.
- [unchecked: G1] whether `flip` (the instance's +0x1C and r7 = 2) mirrors in the UI list as in the world: the game's
  sprite draw flips the mirror flag on lists 7-10.
- No new hook, fingerprint or hub row. No wants flag: the row count gates the work (the hook is installed already).
- `frame_rect` still learns only from stage draws.

**Tests.** test_bh_game `test_bh_game_menudraw.inc` + `wasm_test/menudraw.c` (set / replace / withdraw / clear,
screen names and codes, select-confirm, other screens, body sprites, list / relative / palette_of raise, names,
ranges, the frame count, load order, a full table and an off mod's row reused, rows freed with the mod; WASM set,
default name, flags, withdraw, clear, the trap). Golden `menu_draw_rows` (the template and its +334 gate, keep and
lookup on the template, one draw per row with the template copy's depth moved and the list kept, a frame past the
count / an off sprite / another screen skipped, a busy table, no manager, no template, no rows).

**Game checks owed** (Character Select; one ViGEm pad, no focus, `winshot.py`): G1 a marker at (0, 0), (960, 540),
(1919, 1079), flip and depth -1 / +1 against the portraits; G3 `[0x8291D920]`, `[0x8291D9C4]` on Character Select,
in the lobby and back from a stage, the proxy log's "art requested" / "art found", `sprite_ready`; a `menu` handler
cycling frames for 10 s (no flicker); withdraw and mod off remove the row the next frame.
# v0.43: `hod.menu_palette`, a host character's palette row in the menus (menu_palette session, 2026-12-06; MENU_PALETTE_PLAN step A and B; Opus; built, not game-checked)

Replaces §5.9's `hod.menu_palette(p_or_slot, rows)`: the lookup sees only the sprite, never a player or a lobby slot,
and the menus draw one body sprite for every player who picked a character, so the call is per costume.

- **`hod.menu_palette(costume, row [, character]) -> true`**: costume 0-7 (the game's costume index, which is the row
  the menus draw the body with), row 0-255 (a row of the character's own palette bank, its `c_*.col` as the package
  built it), nil withdraws (the game's own row). `character`: a name from the mod's `character` lines; left out, the
  mod's only host character. Retained, callable at any time (load, `stage_start`, `menu`, any event). Raises: a mod
  with no host character; a character that is none of the mod's, not a string, or left out when the mod has several;
  a costume or row that is not a whole number in range (a numeric string is not a number here).
  WASM `menu_palette(costume, row, character*, character_len) -> i32` ("i(ii*i)"): row -1 withdraws,
  `character_len` 0 = the only host character; returns 1; anything bad traps.
- **Data form:** the host entry's `"menu_palettes": {"<costume 0-7>": <row 0-255>, ...}` (behaviour block
  `characters.<name>.menu_palettes`, written into the characters data entry by the Mod Loader; `{}` and leaving it
  out are the same) fills the same table at load, so most mods need no script. Another shape refuses the load
  (`character <name>: "menu_palettes" must be {"<costume 0-7>": <row 0-255>, ...}`). A reload sets the rows again
  from the entry and the scripts.
- **The hook (`features.h` `behaviour_palette_lookup`, the palette lookup 823D7170, order 5, installed only when a
  mod names or imports `menu_palette` or has the data form):** the game's lookup first. Then, only when a row was ever
  set and no stage runs (`g_stage_live`, true from `stage_start` to `stage_end`), with r3 (the palette texture) not 0:
  the sprite's name hash (+8) is a host seat's body (`p_ch<seat>`; `chost<seat>/p_ch<seat>` is matched too), or it is
  Character Select's captured preview; the costume is the byte +0x55 (0-7); that seat's row for the costume, when set,
  replaces `*r4` with `float(float(row) * f[0x821BDD38]) * f[0x821DF924]`, the game's own two single-precision
  multiplies (read from the recompiled code: lis -32228 / -8904 and lis -32226, -2512 + 756). Nothing is written to
  the sprite (unlike `nathan.h` E4's scoped +0x55 write), so nothing can be left behind.
- **Character Select's preview (`behaviour_select_draw`, one line: `MenuPalPreviewScope`):** while the select draw
  runs, the preview sprite of the record under the cursor (`menu + (index + 0x38) * 4`, as `nathan.h` E4) is held
  with its seat when that record's character is a host seat with rows; the lookup matches it by pointer and thread,
  so it works whatever name hash the preview carries. Cleared when the draw returns.
- One mod per seat (the loader refuses two), so there is no load-order contest. A mod that goes off: the game's rows
  again (the reader checks the off flag); the rows go with the mod record. A stage body is never touched: in a stage
  `hod.body_override{palette}` keeps its rules. The row numbers mean the same thing as `body_override`'s and `draw`'s.
- **Online:** per machine only; nothing is sent or saved, and gameplay reads nothing of it. Every machine with the mod
  runs the same data and script, so all show the same rows; a machine without it shows the game's.
- **Not in it:** new colours at run time (§5.7's `hod.palette`): the palette is a GPU texture the parser 823CBD10
  makes once, shared by every user of the stem; the package's `.col` already carries any rows a costume needs. A
  `palette_of` option (another resource's palette) would fit the same hook later.
- **[unchecked]** (the game check settles them): whether +8 hashes the stem or the folder path (both matched); that the
  preview's frame draws reach 823D7170 inside the select draw (as Nathan's E4 recolour assumes); which menus draw the
  body sprite (Character Select's preview and swatches, the lobby's player list, the results screen).
- Code: `bh_menupal.h` (the table, `menu_palette_answer`, `char_menu_palettes`, `api_menu_palette`,
  `wapi_menu_palette`), `bh_api.h` (registration, the import's wants flag), `bh_character_api.h` (`char_config` reads
  `"menu_palettes"`), `bh_loader.h` (the Lua wants flag, drop on free), `bh_reload.h` (`hod.menu_palette` as a hook a
  reload cannot add), `bh_game.h` / `bh_events.h` (`g_stage_live`), `features.h` (`MenuPalPreviewScope`,
  `behaviour_palette_lookup`, the hub row on 823D7170 with `nathan-dss`'s fingerprint; already in `hubmasks.h`),
  `tools/hodlib/wasmcheck.py`, `hod_names.json`, `behaviourmod.py` (`HOST_KEYS` + `menu_palettes`, checked; left out
  of the data when empty, as `borrow`). One new WASM import (`menu_palette`, at the end of the table).
- Tests: test_bh_char `test_menupal_lua` / `test_menupal_wasm` (`test_bh_char_menupal.inc`, `wasm_test/menupal.c`;
  36 checks); the golden test's `menu_palette_rows` (the formula, the stage, the preview scope); test_charhost_mods
  (`menu_palettes` parse and refusals); test_wasmcheck.
- **Game check owed** (one window, a host test character at seat 12, no level except for step 4): a mod with
  `hod.menu_palette(0, 40)` and a `.col` whose row 40 is a loud colour. 1. Character Select: the preview in costume 1
  shows row 40, costumes 2-8 unchanged. 2. The lobby's player list (and any other screen that draws the body): costume
  1 shows row 40; label each screen. 3. Withdraw from a `menu` handler: the native colours the next frame. 4. The test
  level (`mklevel_mp.py`): the stage body keeps its own row. 5. Guest reads on Character Select: the preview sprite's
  +8 hash and +0x55 (settles the first [unchecked]).
# v0.44: `hurt_react` and `hod.hurt_rule` through the setState word (hurt_react session, 2026-12-06; HURT_REACT_PLAN; built, not game-checked)

Overrides H5-6's refusal and the templates' `events.hurt_react` "supported": false. A host character (seats 12-15) can
send a hit to one of its states in place of the native flinch or knockback. This machine's player only.

- **Where:** TryHurt picks the reaction in a compiled switch, then every path (death too) makes one call: setState
  through ctrl vtable entry 86, returning to **TryHurt+0x58** (all 12 templates; `gen_charhost.py` checks `lwz
  r11,344(r11); mtctr; bctrl` at +0x4C..+0x54 in each image). The seat clone's entry-86 word already points at the
  engine's `char_setstate` thunk for `held` rules and borrow remaps; it is now also installed when the character has
  `hurt` rules or its mod a Lua `hurt_react` handler. The thunk tells TryHurt's call by its return address: the
  recompiled `bctrl` sets ctx.lr to the module's own address (`recomp_base` = `module.image_base`, new in the
  `Template` table) or, if a clone reports its own, the clone base; TryHurt's plain or TU2 start (`kBaseTu2`). Only
  r4 26-30 on a local ctrl (ctrl+556 = 1) is asked about; 31 (death), a remote copy and every other setState pass
  through. An answer goes straight to the stock setState (held rules and borrow remaps are skipped for it); no answer
  runs the thunk as before. The native reaction's enter never runs (no frame of the flinch).
- **Rules (Lua and WASM alike, lock-free):** the character entry's `"hurt"`: a list of at most 8
  `{"kind": 1-13 | [kinds] | "any"` or `"native": 26-30, optional "from": a state, "state": a state}`; or, in Lua's
  main chunk, `hod.hurt_rule{character = "<id>", kind = ..., native = ..., from = ..., state = ...}` (`character` may be
  left out with one host character; it adds after the data's rules; after the load it raises "only while the mod
  loads"). A state is a script state's or borrowed move's id, or a native state number (a script slot's number only
  where one is declared), never death. Names and numbers are checked once the scripts declared their states; a bad rule
  refuses the load with one line (as `held` and `borrow`). The first matching rule wins (`kind` is ctrl+692, `native`
  the reaction TryHurt picked, `from` ctrl+572). WASM needs no import (the data key is the whole API).
- **`hod.on('hurt_react', fn, {filter = {character = "<id>"}})` (Lua only):** `fn(p, kind, native, from)` (`from`: a
  script state's id or a number). Return `{state = id | n}` to redirect, nil to leave it to the rules. It runs before
  the rules, synchronously inside the thunk (under a GameScope, the mod's lock, the handler budget); the first
  handler's answer wins (the rest still run). `hod.set_state` inside it raises ("return {state = ...} instead"). A
  refused answer (no state of the character, death, another shape) keeps the native reaction, logged once per
  (character, state). A busy lock: the rules answer that hit, logged once per character. Allowed only in a mod with a
  host character (else `hod.on` raises); WASM's `hod_on` has no signature for it (traps, as other Lua-only events).
- **Order:** the old state's exit has already run (TryHurt calls vt[2] first; a script state's `exit(p, nil)`); the
  redirect only picks the next state. Redirecting to the state being left re-enters it. Not super-armour: to ignore hits
  use `damage_rule` / invulnerability.
- **Online:** nothing new. The owner's state reaches the others through PAMA and the state record's `display`, as
  `hod.set_state`; a remote copy's own TryHurt call passes through.
- **Logs:** the set-up line is now "setState rules: N held, hurt_react on/off, setState word ..." (was "held rules:
  N, ..."); the thunk's first-call line adds `lr` and the clone base; the first TryHurt call per install logs
  "hurt_react: setState(n) from TryHurt (lr X = module|clone + 0x..), kind k, from state s -> t".
- **Mod Loader:** `behaviourmod.py` `HOST_KEYS` + `"hurt"` (`check_hurt`: the same shapes; names checked against the
  entry's `"states"` when it lists them); the engine data gets `"hurt"` only when the entry has rules (as `"borrow"`).
- **Templates:** `events.hurt_react` is `"supported": true` with `"via"` in all 12; the `hurt_reactions` table stays
  `answerable: false` (its note says why). `hod_names.json` + `hurt_rule`. Event `EV_HURT_REACT` appended after
  `EV_CAST_FIRE` (the master may renumber).
- **Tests:** `test_charhost.cpp` `test_hurt_react` (Simon's image: the call-site words, `tryhurt_call` for Simon,
  Soma TU2/plain and a clone base; rules by kind, native, from; other lr, death, remote, mod off; the handler first,
  nil, unknown / death answers, a busy lock, `hod.hurt_rule` late, `hod.set_state` inside; ten refused data shapes,
  nine rules, `hod.hurt_rule` shapes and names, no host character); `test_bh_char.cpp` (hurt_react with / without a
  host); `test_template.py`, `test_host_files.py` (`check_hurt`).
- **[unchecked] for the game check:** which lr a clone reports (both accepted; the first-call and hurt_react lines show
  it); that no frame of the native pose shows; a hit in a native state and in a script state both redirect; death
  unchanged; online `display` on the remote copy.
# v0.45: small calls (small-calls session, 2026-12-06; SMALL_CALLS_PLAN, Opus build; built, not game-checked)

Three calls built, four dropped. Amends §4 (selectors), §5.8 (sound) and §8 ("live sounds 32"); the older lines above
carry a "built" or "dropped" note.

## Sound handles (amends §5.8)

- **`hod.sound(cue, x, y) -> bool, handle`**: the first result is unchanged; the second is a sound handle (kind
  `K_SOUND`) whenever the game played the cue, also when the first result is false because the bank check couldn't
  be made, else nil. Old scripts (`if hod.sound(...)`) are unchanged.
- **`hod.stop_sound(h) -> bool`**: the game's stop by handle on this machine, at once (no fade). true: the stop was
  sent (h is spent); false: h is stale, already stopped or ended, another mod's, of another stage, or no game call is
  possible now (outside a hook that runs game code here, as `hod.sound`).
- **`hod.sound_playing(h) -> bool or nil`**: the game still plays the cue. false also for a stale or another mod's
  handle; an ended cue's handle is spent. nil: no game call now.
- A non-sound argument raises (`h must be a sound handle`).
- **Caps:** 32 live sound handles per mod. At the cap every ended cue is reclaimed first (each live one asked once);
  past it the cue still plays with no handle (logged once a start).
- **Lifetime:** a handle belongs to the mod that played it and to the stage it was played in: `stage_start` and
  `stage_end` make it stale (the stage teardown stops every cue anyway). A mod that fails closed, or is reloaded, has
  its live cues stopped at the next player update (a queue of the game's cue handles, 128 in all, drained once).
- **Online:** none. Each machine plays and stops its own cues; a handle names a cue on this machine only.
- **WASM:** `sound` stays `i(*iFF)` (1 / 0). New: `sound_play(cue*, n, f64 x, f64 y) -> i32` a sound handle, 0 none;
  `stop_sound(h) -> i32` 1 sent / 0 not; `sound_playing(h) -> i32` 1 / 0, -1 no call now. A live handle of another
  kind traps; a stale one answers 0.
- **Engine [code]:** 82239218 and 82591818 return the cue handle `(gen << 16) | slot` in r3 (-1 none);
  `features.h` `behaviour_game_sound_h` keeps it. The stop is `82591AB8(handle, 0)`: -1 returns at once; fade 0 posts
  the immediate stop (0x00800002, or 0x80000000|2 for a handle with its top bit) through the sound queue 825CCDE0; the
  game's 62 callers all pass 0 and handles they may already have lost. The state is `82591BF0(handle)`: 825CEB68
  (under the cue mutex [0x82931704]) reads entry `[0x8291CCD4] + (handle & 0xFFFF) * 868` and returns its state only
  when the entry's u16 +4 equals `(handle >> 16) & 0x7FFF`; true for state bits 0x08, 0x10 or 0x40. 82591BF0(-1)
  asks about every cue instead, so the proxy never passes -1. The first 6 words of 82591AB8, 82591BF0 and 825CEB68
  are checked once (others: no call, "no call now").

## `hod.actors{kind}` (amends §4)

- **`hod.actors{kind = "enemy" | "shot" | "actor" | "player", max = 96} -> {h, ...}`** (possibly empty), or nil with no
  stage: the live objects of that kind, as the object events' handles. `max` 1-96; an unknown field raises. A read:
  any handler, any time during a stage.
- **Source:** the game's own object handle table (entity manager `[0x8291D9F0]` +0xAC begin / +0xB0 end, 16-byte
  entries `{handle, object, ...}` indexed by `handle & 0xFFFF`), not the proxy's registry: `stage_start` empties the
  registry and drops queued spawn events, so objects made while the stage loads may never get a spawn event. An
  entry counts only when its handle is not 0 or -1, its low 16 bits are the entry's index, and the object's own +4
  is that handle; the kind is the object events' (+8 flags: 2 player, 4 enemy, 0x38 shot, 1 actor/gimmick). How the
  game marks a freed entry was not read [unchecked]; the three tests reject both a zeroed and a reused entry.
- An object whose spawn event is still queued gets the handle that event will carry (the early mark, as
  `hod.cast_skill`'s objects).
- **Order and count are machine-local** (guest addresses differ online): never keep machines in step by them.
- **Cost:** one game call's charge plus one unit per 256 entries read (Lua budget and WASM gas). The walk reads 4 KB at
  a time (`block_ok`), at most 65536 entries. A full object registry (3072) leaves objects out.
- **WASM:** `actors(i32 kind (1 player, 2 enemy, 3 actor, 4 shot), i32* dst, i32 cap 0-96) -> i32` the count, -1 no
  stage; a bad kind or cap traps.
- **Game check owed (and an open question):** whether placed enemies and gimmicks get `spawn` events at all; the
  answer goes here.

## `hod.preload_shot(category, id)` (run time)

- **`hod.preload_shot(category, id) -> true / false / nil`**: the game's per-request shot preload for this stage.
  category: 0-11, or a cast kind name of `hod.cast_kinds` turned into it as `hod.cast_skill` does (soul 0, subweapon 1,
  dark_magic 2, glyph 3, weapon_skill 4, martial_art 5, spirit 6, beast 7, spell 8, union 9, weapon 10); id
  0..0xFFFF. Asynchronous: `hod.cast_skill` / `hod.spawn_shot` may answer nil for a few frames.
- true: asked (or already asked this stage by this mod: once per stage); false: 16 different asks this stage already
  (logged once); nil: no stage, or no game call now. Each machine loads its own resources: call it on every machine
  that casts. `stage_start` runs with no game scope (`hodproxy.cpp` `h_stage_enter`), so the call answers nil
  there: use each machine's first `after_update` (or an enemy's or shot's own handler).
- **Engine [code]:** `8248A690(category, id)` switches on category 0-11 with the same numbers and the same index limits
  per kind as the skill factory 82487EF8 (kind 1 ids 0-11, kind 6 ids 0-2, kind 11 id 0 only, kind 5 nothing), and both
  fall back to the DLC registry (82486AB0 / 8248D998) for an id the kind lacks; an id nobody has loads nothing. Its
  first 6 words are now checked once, also for the enemies' `preload` lines.
- **WASM:** `preload_shot(i32 category 0-11, i32 id) -> i32` 1 asked / 0 cap / -1 not now (out of range traps).

## Dropped (doc only)

- **`hod.last_stop` / `hod.clear_stop`** (v0.13, v0.16; rebuilt in v0.49, Lua only): use `hod.debug.stats().overruns` (survivable stops this
  start) and a busy flag: set it in `hod.vars(h)` (or a global) at a long handler's start and clear it at its end; field
  writes and vars made before a stop are kept, so the next entry that finds it set knows which handler was cut.
- **`hod.floor_below(x, y)`**: one `hod.cells(x, y, x, y + range)` column (its `codes`, top down) finds the first
  floor cell below, then
  `hod.floor_push(x, cell_top + 15)` gives the exact surface on a slope or half block.
- **`hod.with_override`, `hod.base_call`, `hod.override_during`**: orphaned by v0.21 J; the `speed` / `jump` /
  `attack_speed` / `air_jumps` / `can_kick` modifiers, the `air_jumps` / `can_kick` / `air_backdash` rules and the host
  templates' fields cover them. `bh_timeguard.h`'s excluded calls are lock waits only.

## Code and tests

- `bh_sound.h` (`sound_handle_new`, `sound_find`, `sound_stop_now`, `sound_playing_now`, `sound_stops_queue` /
  `sound_stops_drain`, `api_stop_sound`, `api_sound_playing`, `wapi_sound_play`, `wapi_stop_sound`,
  `wapi_sound_playing`), `bh_game_api.h` (`actors_now`, `api_actors`, `wapi_actors`, `preload_shot_now`,
  `api_preload_shot`, `wapi_preload_shot`), `bh_game.h` (bridge `sound_h`, `stop_sound`, `sound_alive`, `actors`,
  `shot_preload`), `bh_mod.h` (`ModSound`, `ModPreloads`), `bh_events.h` (`ev_undo`, `ev_stage_clear`), `bh_reload.h`,
  `features.h` (`behaviour_game_sound_h`, `behaviour_game_stop_sound`, `behaviour_game_sound_alive`,
  `behaviour_game_actors`, `behaviour_game_shot_preload`, `behaviour_preload_ok`; the drain in the player update), 5
  new WASM imports, `wasmcheck.py`, `hod_names.json`. No new hook.
- Tests: the golden test's `small_calls_game` (12 checks); test_bh_game's `test_smallcalls_lua` /
  `test_smallcalls_wasm` (`test_bh_game_smallcalls.inc`, `wasm_test/smallcalls.c`; 36 checks).
- **Game check owed** (one custom test level: flat floor, two penned zombies, a candle if the editor has one): a looping
  cue stopped by a key; `sound_playing` logged each second; leaving the stage and a script error while a loop plays;
  `#hod.actors{kind = "enemy"}` at `stage_start` and the first frame, and a `spawn` handler's count; a thrown
  sub-weapon in `hod.actors{kind = "shot"}` with the same handle its `spawn` gave; a soul not equipped: `cast_skill` ->
  nil, `preload_shot`, then the cast makes the object.
# v0.46: `hod.hurt_self` (planner build, 2026-12-06; HURT_SELF_PLAN.md, Opus plan; built, not game-checked)

Builds v0.3 A's `hod.hurt_self` and v0.10's `reaction = false` line (NOT_BUILT #5).

- **Lua:** `hod.hurt_self(p, amount [, opts]) -> bool`, `opts = {reaction = true, lethal = false, elements = names or
  mask, from = "front" | "back"}`. The earlier form `(p, amount [, reaction [, lethal]])` is accepted too (a boolean
  third argument). `amount` 1-1e6. Raises: amount out of range, `lethal` without `reaction`, an element name it doesn't
  know, a status (by name or bit: statuses are `hod.add_status`'s), `from` not front / back, a non-boolean flag.
  **WASM** `hurt_self(i32 p, f64 amount, i32 opts, i32 elements) -> i32`: opts bit 0 reaction, 1 lethal, 2 from back;
  another bit, lethal without reaction, elements outside 0x1FE0 or an amount outside 1-1e6 trap. 1 queued, 0 not.
- **Owner-only, queued:** like `drain_hp`, the call queues a `CO_HURT` action for p's drain (the end of p's update on
  the game thread, no mod lock held); false for a remote copy, a dead player, a stale handle, a replay (a display
  handler). The result of the hit (refused by i-frames, cancelled, a kill) is not returned: the `hurt` / `hit` events
  and HP show it.
- **The call (`features.h` `behaviour_hurt_self`, bridge `GF_HURT_SELF`):** the game's incoming damage 8244BF10 with
  no attacker, with the arguments its own callers give it: r3 the player, r4 / r10 two (x, y) pairs in a 16-byte guest
  block ("hurt-self"), r5 = 0 (no request), r7 the element bits (0x1FE0 only), r9 = 0 (no attacker handle), f1 the
  amount, f2 the shake: the stage hazards' 8244BB88 passes [0x82102FDC] = 1.0 with reaction byte 1, the poison tick
  8244DF80 passes [0x821030C4] = 0.0 with byte 0 (read from the TU2 image at the build). The reaction byte is BF10's
  r1+423 = the caller's sp+87 (its frame is 336 bytes); `hub::call_ex` (new `Services` member; `hodproxy.cpp`
  `hub_call_ex`, `bcx_call`'s frame bytes) writes it into the call frame's zeroed stack-argument area. The hazard's
  own power is [0x82103B00] = 10.0; ours is the amount. The hit point is 16 px on the `from` side of the player's
  position +0x8D4 / +0x8D8 (by its facing) and 24 px up [unchecked: game check K3].
- **What the game does with it** [code, `sub_8244BF10`]: refused (no change) while the player is dead or dying, in
  its i-frames (the +0x9A0 hit lock a reaction hit sets) or another invulnerable state, and for a remote copy.
  Reaction: DEF, Ancient Armor / Berserker / Fury Plate, the knock-back kind (Hercules Ring, Feather Gear), the HP
  change 8244E268, the hurt reaction, Astral Brooch / Blood Cloak, i-frames. No reaction: no DEF or abilities, power
  cut to leave at least 1 HP, no flinch, no hit lock. No attacker record, no mastery, no kill credit; a lethal hit is
  an ordinary death (the game's death count and flow, the proxy's `death` event).
- **The mark:** `bh_game.h` `g_self_hurt {tid, player, lethal}` (a plain static, never `thread_local`) is set around
  the call on the game thread. Readers compare the thread id with their own.
- **Events:** while the mark names the player, the incoming-damage hook passes **source = the player, kind player,
  `by` = the player** instead of the attacker handle's entity (and skips the attack-cancel check, which needs a
  source). So `hurt` and `hit` see source == target. `damage_rule`s and pure `damage` functions apply as usual (an
  element immunity also stops a self-hurt of that element); a `hurt` answer can cancel or rescale it.
- **Non-lethal (the clamp):** a new hook on 8244E268 (the HP change; host 0xB50 bytes, prologue movable; `hubmasks.h`
  regenerated), `behaviour_self_hp`, order 5, installed only when a loaded mod names or imports `hurt_self`
  (`g_wants_self_hurt`; a reload that newly wants it is reported like the other load-time hooks). It acts only on
  BF10's damage step (return address 0x8244C5B0) of a non-lethal self-hurt of that player on this thread: the change
  is cut to leave 1 HP (floor(HP) - 1), and when nothing is left to take the call is consumed (no HP change, no
  number; BF10 sees no death and still runs the flinch). DEF and the armour abilities change the damage after the hurt
  hook, so this is the one exact place. Without the hook installed, a non-lethal reaction call is refused (false at the
  drain; lethal and no-reaction calls still run).
- **Loops:** inside the `hurt` / `hit` handlers of a self-hurt (the mark on this thread) `hod.hurt_self` answers false,
  logged once per power of two. A self-hurt from an ordinary hurt (an enemy's hit) is allowed: it runs at the next
  drain. At most 4 asks per player per frame are queued (more answer false); reaction hits are limited further by the
  game's own hit lock.
- **Online:** nothing is written to a remote copy (BF10 refuses them, and 8244E268's HP write is local only). Other
  machines see the owner's HP through the game's own player record and the flinch / knock-back through its state
  sync [guess: game check O1]. The damage number is likely shown only on the owner's machine (each machine runs its own
  8244B258 for real hits; no other machine runs a hurt_self); a mod that wants it shown sends `hod.net` and draws it.
  A lethal self-hurt dies through the game's own death flow [O2].
- `hod.drain_hp` stays: no number, no event, never below 1.
- Code: `bh_game.h` (`GF_HURT_SELF`, `kHurt*` opts, the mark, `g_self_hp_on`, `g_wants_self_hurt`), `bh_game_api.h`
  (`CO_HURT`, `hurt_self_put`, `api_hurt_self`, `wapi_hurt_self`), `bh_api.h` (registration; WASM import
  `hurt_self` "i(iFii)"), `bh_loader.h` / `bh_reload.h` (the load-time flag), `features.h` (`behaviour_hurt_self`, the
  `GF_HURT_SELF` case, `behaviour_player_hurt`'s source, `behaviour_self_hp`, `behaviour_self_hurt_when`, the hub
  row), `hub.h` (`Services::call_ex`, `FrameByte`, `hub::call_ex`), `hodproxy.cpp` (`hub_call_ex`, `bcx_call`'s frame
  bytes), `hubmasks.h`, `tools/hodlib/wasmcheck.py`, `hod_names.json`, `tools/hodmodtest/runner.cpp` (the mock).
- Tests: `test_bh_hurtself.cpp` (`build_hurtself.cmd`, 42: both forms, the opts and element bits, every refusal and
  trap, owner-only, the cap, the loop guard, source == target); the fields golden `hurt_self_rows`, `self_hp_rows`,
  `player_hurt_rows` (the call's arguments and frame byte, the hit point, the mark, the clamp's cases, the hook's
  source).
- **Game check owed** (plan §6.2; a flat test level, Simon then Alucard): R1-R7, K3 (the hit point's side and offsets),
  O1 / O2 (two instances: the other machine's HP, number, flinch, death). Unknowns: the hit point's offsets, the other
  machines' view.
# v0.47: option keys (option-keys session, 2026-12-06; OPTION_KEYS_PLAN, Opus build; built, not game-checked)

Keys the engine refused as "not in this engine build". No new hook: everything lands in the existing hooks
(8244BF10 player damage, 8246C408 weapon flags, the stat getters, the claim readers).

- **`hod.modifier{..., round = "none" | "floor" | "ceil" | "nearest"}`** (any stat; default `"none"`): applied to the
  value right after this modifier's `value x scale + add`, before its `at_least` / `at_most` (v0.3 A). `"nearest"`
  rounds half away from zero (2.5 -> 3, -2.5 -> -3). `hod.set_modifier(h, {round = ...})` changes it (`"none"` clears).
  WASM `modifier_round(i32 h, i32 mode (0 none, 1 floor, 2 ceil, 3 nearest)) -> i32` (another mode traps). Many game
  consumers truncate anyway (int stats), so `floor` matters mainly for negative values.
- **`part`** on `hod.modifier` raises "'part' was removed (v0.3 A): use the modifier's scale" instead of "not in this
  engine build".
- **`hod.attack_rule{..., scale = n}`** (0-1000): the covered swings' damage x n, as the `attack` answer's `scale`
  (floor(damage x scale), at least 1, 0 stays 0; the whip setup's float +0x110 and the weapon query's r8). One of
  `add_elements` and `scale` is required. Rules multiply (each counts its own `hits`), then the answers' scales
  multiply on top. WASM `attack_rule_ex(i32 player, i32 add, f64 scale (1 none), i32 hits, f64 seconds, i32 order) ->
  i32` (`add` may be 0 when scale isn't 1; nothing to do traps); `attack_rule` is unchanged (scale 1).
- **`hod.claim_skill{..., character = "<local name>"}`**: the claim reaches only players whose character is that one of
  the calling mod's host characters (the names `hod.on`'s `character` filter takes). It is part of the claim's key: the
  same (kind, index) with and without `character` are two claims. Raises with `player`, on an added row (rows answer
  for every player, v0.10), and in a mod with no host characters ("character needs one of this mod's host
  characters"). The seat is looked up at each cast (a roster swap moves a character to another seat); an id that
  can't be read matches nothing (fail closed, as v0.23 B). WASM `claim_skill_character(i32 h, name ptr, i32 len) ->
  i32`: a setter on a claim handle (len 0 clears; a name that isn't one of the mod's host characters, an added row or a
  claim with a player traps; 0 when h is not one of the mod's claims). A deviation from the plan, which took a
  character id: the name survives a roster swap, the id doesn't.
- **`hod.damage_rule{..., after_hit_seconds = s}`** (1/60-60): the rule applies only within s seconds after the
  target's last hit that took HP (timed i-frames after a hit, v0.7). The hit that arms it is never changed by it: the
  rules are read before that hit's damage lands, the stamp is made after (`features.h behaviour_player_hurt`, when HP
  dropped, before the `hit` event's handlers: `ev_note_hurt`). Works with every op and with `seconds` (the rule's own
  lifetime). The stamps are a 64-row table by handle (`bh_rules.h` `g_hurt_stamps`, the oldest gives way); a hit on a
  player who has no handle yet is not stamped. Local, as every rule.
- Files: `bh_rules.h` (the fields, `rule_round`, the stamps), `bh_rules_api.h` (the keys, `rl_keys`' removed list, the
  three imports), `bh_events.h` (`ev_claims`, `ev_damage_rules`, `ev_attack_rules`, `ev_modifiers`, `ev_note_hurt`),
  `bh_api.h` (the imports), `features.h` (the stamp), `tools/hodlib/wasmcheck.py`.
- Tests: test_bh_rules (round modes and order, `part`'s message; two attack scales and their swings; a claim for one of
  two host characters of a mod; after_hit before, inside, after the window; the three imports and their traps, each
  in its own load).
- **Game check owed:** `{player = p, scale = 2, hits = 3}`: three whip swings with double numbers, then normal;
  `{target = p, after_hit_seconds = 3, cancel = true}`: one hit, 2 s in the zombie with no HP loss, a hit at 4 s
  (custom flat test level, one penned zombie; HP at the player's stats +4).

**Part 2 (the second commit): absorb, heals, enemy targets, layer, the dropped keys.**

- **`hod.damage_rule{..., absorb = true}`** (players): a fourth op with `cancel`, `scale` and `set` (one of them).
  The hit does no damage and heals the target by the amount reached so far in chain order (earlier `scale` / `set`
  rules apply first; absorb stops the chain as `cancel` does; the `hurt` handlers don't run and no `hit` event fires).
  The hook turns the power negative (`f1 = -amount`), clears the status bits in r7 and calls the next hook: 8244BF10's
  own heal branch (f1 < 0 and player +0x930 == 1: the recovery 8244E268, green number and online sync included) does
  the rest. WASM: `damage_rule_ex` op 4. Three cases refuse the hit instead (r3 = -1, as `cancel`): an amount of 0
  reached (a `set = 0` or `scale = 0` rule before the absorb; follow-up 2026-12-06: the hook passed `f1 = -0` before,
  which is no heal and reaches the damage branch), a source that is one of compiled Nathan's own colliders (`nathan::own_collider`; Nathan's E13 hook runs
  after ours, hub order 20 against 5, and de-duplicates negative powers by (owner, source), so an absorb from it could
  be dropped as a repeat; the release proxy has no Nathan), and an absorbed hit whose heal the heal rules then refuse.
  On an enemy target `absorb` raises "absorb on an enemy is the hurt answer's absorb" (that answer means "no hit
  reaction"; an enemy has no game heal to call).
- **`hod.damage_rule{..., heals = true | "only"}`**: `true` covers damage and heals, `"only"` heals only; left out (or
  `false`), damage only (as before). On a heal the rule's `cancel` / `scale` / `set` act on the heal's size (a positive
  number); `set` may be any n >= 0. Not with `absorb`, `when` or `strip_status` (they raise: they are for damage). A
  heal the rules cancel (or set to 0) returns r3 = 0 without calling the next hook (the heal branch's own result)
  [unchecked: safe for every caller of the heal branch]. Scope, plainly: **heals that reach the damage hook (8244BF10
  with a negative power)**: ally strikes, Uranus + Unicorn, Charlotte's Heal, other players' heal colliders, and an
  absorb. Not covered: potions and food (8245B100 item apply), blood healing (82460B38), `hod.heal`, another machine's
  heal record (824626F0) and 8252CC00 (not identified), which call the recovery 8244E268 directly. (Correction: the
  proxy's old comment "heals don't reach the damage hook" held only for those direct callers.) WASM: `damage_rule_ex`'s
  last argument (0 damage only, 1 both, 2 heals only).
- **Enemy targets.** `target` may be one of the calling mod's own enemies (its enemy lines), alive, as well as a
  player: `cancel`, `scale`, `set` (and `seconds`, `after_hit_seconds`, `order`) work on the enemy HP transaction
  (82246DF0) as they do for players, read only for hits on the mod's own declared enemies. Another mod's live enemy
  or a live base-game enemy raises "target: only your own enemies (this mod's enemy lines)"; a stale or dead enemy
  gives nil (the handle rule of §3, as WASM's 0; follow-up 2026-12-06: it raised before); `absorb`,
  `strip_status` and `heals` on an enemy raise. A rule whose enemy is gone is dropped when the table makes room.
  `after_hit_seconds` on an enemy uses the hit stamps of `behaviour_enemy_hp`. Local, as every rule [unchecked: an
  enemy's hit is decided on every machine that runs the transaction, so each machine needs the rule; a mod makes it
  from a handler every machine runs]. WASM `damage_rule_ex(i32 target, i32 elements, i32 status, i32 op (0 strip only, 1 cancel,
  2 scale, 3 set, 4 absorb), f64 value, i32 strip, f64 seconds, i32 order, i32 heals, f64 after_hit_seconds (0 none)) -> i32`:
  another mod's live enemy traps, a stale handle gives 0; `damage_rule` is unchanged.
- **`layer`** on `hod.draw` and `hod.draw_quads`: `"far"` (list 0), `"bg"` (2), `"characters"` (3), `"front"` (5),
  `"front_pers"` (6). Unlike `list` (which only raises the body's own list), `layer` puts the draw exactly on that list,
  lower than the body's too, and its `depth` as given. One of `layer` and `list` (both raise); another name raises.
  The draw list keeps it as `DrawCmd.layer_abs` (the old pad byte); `copy_draw` gets the list with bit 0x100
  (`gc::kListAbsolute`). [guess: lists 0 and 2 drawn from the owner's draw land behind the tiles, as the game's own
  far/bg objects do.] WASM `draw_layer` and `draw_quads_layer` take `draw_placed`'s and `draw_quads_placed`'s arguments with the last
  one the layer's list (0, 2, 3, 5, 6; -1 none: the old rules); another number traps.
- **Dropped keys** (raise with the reason, no longer "not in this engine build"): `damage_rule` `flag` (also inside
  `when`): "is dropped (v0.47): make and withdraw the rule from your handlers"; `attack_rule` `weapon`: "is dropped
  (v0.47): make the rule on equip and withdraw it on unequip" (the `equip` event); `attack_rule` `swing_motions`: "is
  dropped (v0.47): a swing is a new weapon object".
- Files: `bh_rules.h` (`DO_ABSORB`, `DamageHeals`, `DamageRule.heals`), `bh_events.h` (`ev_damage_rules`' heal filter
  and absorb, `ev_hurt`'s enemy rules and `rule_absorb`, `ev_heal_rules`), `bh_rules_api.h` (the keys, stale enemy
  targets, `damage_rule_ex`), `features.h` (`behaviour_player_hurt`'s heal and absorb paths, `behaviour_enemy_hp`'s
  stamp, the draw's list bit), `nathan.h` (`own_collider`), `bh_drawlist.h`, `bh_art.h` (`kListAbsolute`),
  `bh_draw_api.h` (`layer`, the two imports), `bh_api.h`, `tools/hodlib/wasmcheck.py`.
- Tests: test_bh_rules (absorb after a scale, absorb stops the chain, a caller that can't heal gets a cancel; heals
  true / only / left out; the raising combinations; the dropped keys; WASM heal and absorb rules and the
  absorb-with-heals trap; a damage rule on the mod's own enemy, made in its `hurt` handler, cancels only that enemy's
  hits, and another mod's enemy and absorb / heals / strip on an enemy raise), test_bh_game (`layer` names, exact
  list, `layer` with `list` and a bad name raise).
- **Game check owed:** `{target = p, when = {elements = {"fire"}}, absorb = true}` against a penned enemy whose hit
  carries fire: HP rises by the hit's damage with a green number (second instance: the other player sees it too);
  `{target = p, heals = "only", scale = 2}` with an ally strike's heal; a `cancel` rule on a mod's own enemy;
  `hod.draw(..., {layer = "bg"})` behind and `{layer = "front"}` in front of the player and the tiles.
# v0.48: `hod.hurtbox` (replace / grow / touch) (hurtbox session, 2026-12-06; coordinator 14's API batch, `work/api_plans_1206/HURTBOX_PLAN.md`; built, not game-checked)

The audit's `hod.hurtbox{owner, box, on_touch}` (a new game collider registered as a hittable record) is **not**
built: when a proxy collider's records are in the lists relative to this frame's attacks is unknown (a resolve right
after a submit met nothing, 2026-12-04), and a registered hittable record gets the attackers' `vt+0x28` callbacks
inside the collision lock with handlers that may read it as an entity [guess]. Two smaller pieces are built instead.

## Phase 1: a player's real hurt box (`mode = "replace"` / `"grow"`)

- **What the game does [code, 8244A450 loc_8244AD30; TU2 image words checked]:** the player update 82447D40 calls the
  box builder 8244A450 every frame for every player on this machine, remote copies too. Box 0 is the current body
  frame's art box 0 plus the feet point (+0x8D4, +0x8D8), or, on a frame with no art box, the character's default box
  +0x980..+0x98C (ctrl entry 164, crouched while ctrl+308 == 1; `PLAYER_DEFAULT_HURTBOX.md`). It is registered at
  **8244ADF0** `bl 823C4C40` (returning to 8244ADF4) with a rect shape on the caller's stack (`addi r3,r1,480` at
  8244ADEC; kind 1, corners at shape+8..+20), flags `0x80000008 | +0xB38` (+0xB38: the invulnerability bits), r6 the
  player's own handle (+4). The record id goes to `*(+0x994)[0]`, which the player's own hurt query (8244B018 ->
  8244BF10) resolves: contact damage, enemy shots and stage objects all meet this box. Spiked Mail's record
  (0x80000084, 8244AE68) reuses the same stack shape, so it follows the box.
- **`hod.hurtbox{owner = p, box = {l, t, r, b} [, crouch = {l, t, r, b}] [, mode = "replace" | "grow"]} -> handle or nil`:**
  - `replace` (the default): box 0 is `box`, its sides in px from the feet point, y down (as the table in
    `PLAYER_DEFAULT_HURTBOX.md` §3; Soma's stock box is `{-4, -40, 4, -1}`), mirrored in x while p faces left (ctrl
    +0x250 == 1). `crouch` is used while p's posture ctrl+308 is 1 (the game's own rule), else `box`; it defaults to `box`.
  - `grow`: `box` (and `crouch`) are deltas added to the game's own box, art or default: `l += box[1]`, `t += box[2]`,
    `r += box[3]`, `b += box[4]`, mirrored in x while facing left (`l += -box[3]`, `r += -box[1]`), so animation-driven
    shapes keep working. A grow that would invert the box leaves the game's box that frame.
  - Checks: each side (or delta) finite and within +-512, and for `replace` `l < r`, `t < b`; else it raises
    `"hurtbox: box must be {l, t, r, b} with l < r, t < b, each within 512"`. `owner` any live player, a remote copy
    too (else `"hurtbox: owner must be a player"`); an unknown field or mode raises.
  - One box per player: the newest live handle of any mod wins; withdrawing it brings back the one before. At most 8 a
    player and 64 in all (nil past them). It lives until `hod.withdraw(h)` (no `hod.remove` exists: `withdraw` is the
    engine's undo for what a mod set; true once), the mod going off, its record going, or the stage's end (both stage
    events clear it); kept across the owner's death (no registration while dead anyway), dropped when another object
    takes the player's address.
  - nil off the stage (no player handle), past the limits, or when the call site is not the known code (below).
  - WASM `hurtbox(i32 p, i32 mode (0 replace, 1 grow), f64 l, t, r, b, f64 cl, ct, cr, cb) -> i32` handle (0 none);
    `cl` NaN: no crouch box; a bad player, mode or box traps. `withdraw(h)` as Lua's.
- **The hook:** one more row on the already hooked 823C4C40 (no new hooked function, `hubmasks.h` unchanged), order 6:
  after `attack_shape` (5), before the guard box (10), the collision lock (90) and the capture rows (95 `enemy_boxes` /
  targets, 96 the debug view), so the hitbox overlay and `enemy_boxes` see the modded box. It returns at once unless a
  box is live and the return address is 8244ADF4. Then it finds the player from r6 (`gc::entity_of`, player flag
  +8 & 2), asks the table (`bh::hurtbox_for`), reads the feet point, facing and posture, and writes the four floats at
  shape+8..+20, each axis in the game's own corner order (min/max kept where the game had them), then calls on. A
  shape that is not a rect (kind 1), an object that is not a player or a value that is not finite: untouched. No game
  call, no allocation, nothing written to the entity, the save or the network.
- **Call site check:** the first time it is needed (the row or a call), the guest words at 8244ADEC / 8244ADF0 must be
  `0x386101E0` (`addi r3,r1,480`) and `0x4BF79E51` (`bl 0x823C4C40`), as in the TU2 image; otherwise the row never
  writes, every call gives nil and the log says so once. The exe's code is in guest memory (the hub's guest check reads
  it the same way).
- **Installed only when** a loaded mod's Lua source names `hurtbox` or its WASM imports `hurtbox` (the per-name gating
  of `enemy_boxes` / `collision_boxes`); a reload that adds it is refused like the others ("hod.hurtbox"). The row needs
  no collision lock (it only rewrites the caller's own stack shape), so it does not turn the lock on.
- **Online:** each player's HP is decided on its own machine (PADM damage records), so a replaced box decides real
  damage only there and the damage stays consistent. On the other machines the remote copy's box 0 decides only
  cosmetic things (where an enemy shot vanishes on that screen); it follows the mod's box only if the mod sets it on
  every machine (a handler that runs everywhere, such as `stage_start`). No damage desync.
- **Mod's choice:** a box of 1 px (or one far from the body) makes the player nearly unhittable, as `invulnerable`
  does; the size checks only stop NaN, inf and inverted boxes.
- **Not built:** an extra damage-taking box beside box 0 ("add": the player's contact query resolves only the id at
  +0x994[0], so a second record would catch enemy shots but not body contact: use one bigger `replace` box), and boxes
  for enemies (a mod's enemy gets its box from its art; base-game enemies are never touched: the row matches only
  the player's return address 8244ADF4).
- Code: `bh_hurtbox.h` (table, `hurtbox_for`, `api_hurtbox`, `wapi_hurtbox`), `bh_api.h` (include, registration,
  import gating), `bh_rules_api.h` (`hod.withdraw` takes a box), `bh_game.h` (bridge `hurtbox_site`), `bh_loader.h` /
  `bh_reload.h` / `bh_events.h` (gating, clears), `features.h` (`behaviour_game_hurtbox_site`,
  `behaviour_hurtbox_shape`, the row), `tools/hodlib/wasmcheck.py` (`hurtbox` `i(iiFFFFFFFF)`), `hod_names.json`. New
  WASM import: `hurtbox`. Tests: the fields golden's `hurtbox_site` (16 checks: replace, mirror, crouch, grow with the
  game's corner order, other sites, non-rect, non-player, empty table, the site words); test_bh_game's
  `test_hurtbox_lua` / `test_hurtbox_wasm` (checks, precedence across mods, 8 a player, withdraw, mod off, stage end,
  the site refusal).
- **Game check owed** (custom test level: flat floor, walls, one penned zombie, one enemy that shoots; hitbox overlay
  on): Soma `replace {-12, -60, 12, -1}`: the overlay's box 0 is 24 x 59 and the zombie hurts where the stock 8 px box
  would not meet it; entity +0x980..+0x98C still -4, -40, 4, -1. `replace {-1, -3, 1, -1}`: shots fly over. A crouch
  box switches on holding down; turning left mirrors it. `grow {-8, 0, 8, 0}` on a jump frame: the art box 16 px wider.
  `hod.withdraw`: the stock box the same frame. Boot: `features: on`, the row listed. Optional online: the host's box
  decides the host's damage.

## Phase 2: touch boxes (`mode = "touch"`) and the `hurtbox_touch` event

- **`hod.hurtbox{owner = p, box = {l, t, r, b}, mode = "touch" [, team = "enemy" | "player"] [, ["repeat"] = s]} -> handle or nil`:**
  a box that only reports what touches it; nothing in the game changes (no record registered, no damage, no
  knockback). `box` is placed from p's `feet_x` / `feet_y` (as `hod.get` reads them; within a pixel of phase 1's feet
  point) and mirrored in x while p faces left. `team = "enemy"` (the default; a prop, a decoy, a target that
  answers to hits): the players' attacks touch it. `team = "player"` (a shield that sees what comes): enemy bodies,
  enemy attacks and shots, and hazards touch it. `repeat` (0-5 s, default 0.5): one source reports once in that time
  per box (16 sources remembered a box; 0: every frame it overlaps). `crouch` is refused, and `team` / `repeat` with
  another mode raise. Same box checks as `replace`. 16 touch boxes a mod, 64 in all (nil past them); `hod.withdraw(h)`,
  the mod going off and the stage's end end them as the other boxes. No call site check (it reads no game code).
- **The event:** `hod.on("hurtbox_touch", function(h, attacker, kind) ... end)`: the owning mod's handlers only, queued
  at the touch and run at the owner's drain (the end of the owner's update, the same frame). `h` the touch box (compare
  it with the handle `hod.hurtbox` returned), `attacker` the player or enemy behind the touching record (nil: a hazard,
  or nothing known), `kind` one of `"weapon"` (a player's main weapon), `"subweapon"`, `"strike"` (a mod's
  `hod.strike`), `"shot"` (an enemy shot), `"enemy"` (an enemy body or its attack), `"player"`, `"hazard"`, `"other"`.
  A box never reports its own owner's attacks. Deviation from the plan: no `on_touch = fn` field (handlers can only be
  registered at load or in `stage_start`; a closure per box would need a new per-handle callback store).
- **How:** each owner update (`ev_player_update`, before its drain; outside the collision lock) reads the last
  complete frame of the collision capture (`bh_colview.h`, the one `hod.collision_boxes` reads; a live touch box keeps
  it armed) and tests each record's bounds against the box (AABB). The capture rows (`colview.h`, 823C4C40 and
  823C5098 at order 96) now also keep each record's source and owner handles, the source's hit class
  (`behaviour_hit_class`, as `hit_filter`'s) and the attacker: a mod's strike collider names its owner player (+0x194,
  checked against its handle +0xA4); else the owner's object when it is a player or an enemy, else the source's.
  Team "enemy" takes records on the player side (flags 0x80000000) with a role bit 0x1 / 0x2 whose class is a player,
  sub-weapon or main weapon, and the strikes; team "player" takes the enemy side (0x40000000) with 0x1 / 0x2, and
  hazards (no side, 0x2, no source handle). [unchecked: a player's main weapon record is registered with the player as
  owner (r7); a remote player's attacks are registered on this machine too, so a touch box sees them.]
- **Installed only when** a loaded mod's Lua source names both `hurtbox` and `touch`, or its WASM imports
  `hurtbox_touch`: that turns on the capture rows (`g_wants_colview`, as `hod.debug.collision_boxes`; a reload that adds
  them is refused under that name). The capture costs a copy per registration and query while armed (the debug view's
  cost, `HITBOX_OVERLAY_DESIGN.md`).
- **Online:** local information: each machine sees the touches of its own collision lists (a remote copy's box sees
  what touches it on this screen). Nothing is sent.
- **WASM:** `hurtbox_touch(i32 p, f64 l, t, r, b, i32 team (0 enemy, 1 player), f64 repeat) -> i32` handle (0 none);
  a bad player, box, team or repeat traps. The event `hurtbox_touch(i32 h, i32 attacker, i32 kind)` (`v(iii)`), kind
  0-7 in the order above. New WASM import: `hurtbox_touch`; new event number: `EV_HURTBOX_TOUCH` (after `cast_fire`);
  the kinds are `kEmitStrings` 3-10.
- Code: `bh_hurtbox.h` (touch table, `hurtbox_touch_scan`, `api_hurtbox_touch`, `wapi_hurtbox_touch`), `bh_colview.h`
  (`Rec` src / own / who / cls / who_kind, `kClsStrike`), `colview.h` (`colview_attacker`), `bh_deferred.h` (the kind
  strings), `bh_lua.h` (the event), `bh_events.h` (`touch_deliver`, the scan call, WASM's kind numbers), `bh_api.h`
  (signature, import, gating), `bh_loader.h` (gating), `tools/hodlib/wasmcheck.py`. Tests: test_bh_game's
  `test_hurtbox_touch_lua` / `test_hurtbox_touch_wasm` (teams, kinds, attackers, the owner's own attack left out,
  repeat 0.5 and 0, 16 a mod, the checks, withdraw, mod off, stage end, WASM kinds and traps).
- **Game check owed** (the custom level above, overlay on): Soma with a touch box `{-30, -60, 30, 0}` team "player"
  logs "shot" with the enemy when a shot passes through it and "enemy" when the zombie walks in; a second player's whip
  logs "weapon" with that player on a team "enemy" box; Soma's own whip logs nothing.
# v0.49: `hod.last_stop` / `hod.clear_stop` (api-last-stop session, 2026-12-06; coordinator 15's round 2, `NOT_BUILT.md` row 14; Opus; built, not game-checked)

Brings back the v0.13/v0.16 calls that v0.45 dropped, in a simpler form: one record per mod (the latest stop), not one
per (owner, event). Amends v0.13 ("What a stop does"), v0.16 and the v0.45 "Dropped" note; those lines carry a note.

- **`hod.last_stop()` -> nil or `{why, handler, nth, ago, cpu_ms, count, recent}`**: the latest survivable time stop
  of this mod, kept until `hod.clear_stop()` (so every later entry sees it, not only the next one). `why` is always
  `"time"` (only Lua time stops 1-2 are survivable; every other stop fails the mod closed). `handler`: the stopped
  outermost entry's name, as `hod.debug.stats` names its row: the event (`"after_update"`), `"timer"`, or the global an
  engine call ran; `nth`: its number among the mod's handlers of that event (1 = the first `hod.on` for it), absent when
  not a `hod.on` handler. `ago`: seconds since the stop. `cpu_ms`: the stopped entry's CPU. `count`: stops since the
  last clear. `recent`: stops in the 10 s up to it (at 3 the mod fails closed, so 1 or 2). A stop in a nested same-mod
  entry carries up to the outer entry (v0.17) and is recorded once, under the outer entry's name.
- **`hod.clear_stop()` -> bool**: forgets the record (true when there was one). It doesn't reset the 3-in-10-s rule or
  `hod.debug.stats().overruns`.
- **Not kept from v0.16/v0.17:** the `(owner, event)` arguments and the list form (one record covers the use: "was I cut,
  and where"; the owner is the script's to note in `hod.vars`), and the list of handles made in the stopped call.
- **WASM: no twin.** A WASM time stop is fatal at the first one (v0.13: the module's stack pointer and heap can be left
  broken), so a WASM mod never runs after a stop and has nothing to read. `wasmcheck.py` `HOD_IMPORTS` is unchanged.
- **Engine:** proxy only, no game facts, no hook. `lm_call`'s survivable-stop path (`bh_lua.h`, beside
  `dstats.overruns++`) fills `LuaMod::last_stop` (handler label and rank from the entry's `hod.debug.stats` key, `now_ms()`,
  the entry's CPU); written and read only inside the mod's own entries (its lock). A reload makes a new `LuaMod`, so the
  record starts empty.
- **Risks:** no crash path (fixed buffers, the label copied, bounded); no game memory, no save writes, base-game enemies
  untouched. **Online:** local, like the guard itself: a stop measures this machine's CPU, so a script that changes
  synced state because of `last_stop` can diverge (it already did: the handler was cut here only). Author docs say: use
  it to repair local state and log.
- **Code:** `bh_lua.h` (`LuaMod::last_stop`, the record in `lm_call`, `lm_api_last_stop`, `lm_api_clear_stop`), `bh_api.h`
  (two `kFns` entries), `hod_names.json`. **Tests:** `test_bh_lua`'s `test_last_stop` (13 checks: nil before, the
  record's fields, kept on reread, clear true / false, a nested stop counted once under the outer name, a handler's
  event and number).
- **Game check owed** (custom test level): a mod whose `after_update` spins past 20 ms on a key press logs
  `hod.last_stop()` from its next `frame` handler (`handler = "after_update"`, `nth = 1`, `count = 1`), then
  `hod.clear_stop()` and the next read is nil; a second press within 10 s shows `recent = 2`, a third turns the mod off.

# v0.50: `menu_column {as_character}`, a host character's icon columns drawn as a base character's (menu_column session, 2026-12-06; `work/api_audit_1206/NOT_BUILT.md` row 15; Opus; built, not game-checked)

Builds the `menu_column` half of v0.3 A's card-icon pair (the `menu_slot_icon` half is the v0.28 `menu_icons` table).
Replaces the event form `menu_column(screen, column) -> {as_character = base}` with a declared key on the host
character's entry, as v0.2 F made menus tables: the answer is per character and never changes in a run.

- **What the column draw reads [code]:** the five icon columns (823E6958, 823EA810, 823ED418, 823F46A8, 823F47C8; r3
  the screen) loop over the display slots (8, or 15 for 823EA810) and, for slot 3 (Enchanted), draw only while one
  byte of their screen is non-zero (+216 for 823E6958 / 823ED418, +456 for 823EA810, +224 for 823F46A8 / 823F47C8).
  Every other slot is drawn for every character, its frame from 823E0410 (slot -> the button table at GameData+4120,
  not per character [code]; slot 3 -> frame 14, 65 dimmed). That byte is the column's only per-character read. The
  screens set it at their open to "the current character is Soma": 823EC468 writes +216 = (GameData+0xFC1 == 1)
  [code] (the others the same way, cardicon.h, game-checked with the card icon). Two screen draws (823E5950,
  823ECAE0) show the slot-3 name widget on the same byte [code, cardicon.h; game-seen with the card icon].
  So "the column of base character N" is: the Enchanted slot and its name for Soma (1), none for every other base.
- **API (the `.hodmod` host entry):** `"menu_column": {"as_character": n}`, n a base character's number 1-11 (12-15 are
  the host seats; refused). Only `as_character = 1` changes what is drawn (the Enchanted slot with Soma's icon and the
  name of the item equipped in that slot, [guess] blank for a host with nothing there); any other base draws as the
  host already does (kept for the spec's form and for future screens that read more of the character). No Lua or WASM
  call (nothing to change at run time), no `HOD_IMPORTS` / `hod_names.json` change. The Mod Loader checks the shape
  (`behaviourmod.py` `HOST_KEYS`, `MENU_COLUMN_BASES`) and writes the key to the characters data only when present.
- **Proxy:** `bh_character_api.h` `char_menu_column` (the entry's key -> `HostChar::menu_as`; another shape refuses the
  load; a reload re-reads it, 0 without the key), `bh_character.h` `char_menu_as(seat)` (0: no host character, no key,
  or its mod off / fallen), `features.h` `behaviour_menu_column` on the five columns and the two name draws (feature
  `behaviour`, order 5, the `menu-icons` rows' fingerprints): while the current character (GameData+0xFC1, read
  plainly as v0.37's `behaviour_equip_character`) is a host seat whose entry names the key, the byte is
  `(base == 1)` for the call only and put back after. Fast path: nothing unless some entry ever named the key
  (`g_menucol_any`). A `menu_icons` row (cardicon.h, order 50, inside this hook) still sets the byte for its character,
  so a row's icon wins over `as_character` 2-11.
- **Risks:** crash: the screen's byte is written only through `block_ok` (4 bytes) and restored; the hooks are the
  `menu-icons` rows' functions and fingerprints (game-proven). Online: menus are this machine's only; nothing is sent.
  Save: nothing written (the screen object only, for the call). Base characters: the hook does nothing unless the
  current character is 12-15 with a host entry naming the key; base-game enemies are never touched.
- **Beside `menu_draw` part 2 (v0.51):** part 2 hooks the six page draws (vtable +24: 823E7F18, 823E56C8, 823F3478,
  82432640, 824384D0, 823EC780), none of this section's addresses, so the two keep separate rows (merged 2026-12-06).
- **Tests (offline):** `test_bh_fields_golden` `menu_column_rows` (the byte per seat and base during the call and put
  back, the +216 / +456 / +224 columns, no screen, no game object, the fast path off); `test_charhost`
  `test_menu_column` (the key loads per seat, 7 refused shapes, mod off, base 11, a reload without the key);
  `tools/modloader/test_charhost_mods.py` (the Mod Loader's check and `host_keys`).
- **Game check owed (user's OK):** MC-1 a host (seat 13) with `as_character = 1` and no `menu_icons` row: the Enchanted
  slot (frame 14) and its name on each equipment screen (only the draws are wrapped: the screens' open and cursor
  code still see the native byte, so the slot may show but not be selectable [unchecked], as with `menu_icons`); MC-2 with a `menu_icons` row: that row's icon; MC-3
  `as_character = 2`: no Enchanted slot; MC-4 Soma, Alucard and a host without the key unchanged; MC-5 the mod off:
  native. (TEST_STATUS_INDEX row "Host `menu_column`".)

# v0.51: `menu_draw` part 2: the equipment / status screens and the Martial Arts page (menu_draw part 2 session, 2026-12-06; MENU_DRAW_PLAN RE steps (b) (c) (d); Opus; built, not game-checked)

Plan: `work/api_plans_1206/MENU_DRAW_PLAN.md` (part 2). Extends v0.42: `hod.menu_draw` now draws on every
`hod.menu_screens` screen, not only `"select"`.

**API (no new call, no new import).** `hod.menu_draw` / `hod.menu_draw_clear` as v0.42, with `screen` any of
`"select"`, `"equip"`, `"menu-823E6340"`, `"menu-823F4090"`, `"menu-82434480"`, `"menu-8243A600"`, `"martial"` (or
their codes 0-6). `"select-confirm"` still raises (an event). The "not in this engine build (only "select")" error
and the WASM trap for screens 1-6 are gone. Everything else (rows, names, options, ranges, 64 rows, load order,
`sprite_ready`, any mod, nothing sent) is v0.42's. The rows of a screen show while that page is on screen; a page
that is open but not shown (its draw's own test fails) draws none of them.

**Engine facts.**

- [code] The frame (82222C08): the UI manager's update 824172F8 (`*(0x8291D954)`, where the pages' vtable +12
  handlers run: the footer screens' refresh 823E4AB0 and the Martial Arts update 823EC8C8, so the `menu` event too),
  then **all 11 render lists cleared** (82472688 per list, 82222D4C-82222DA8), then the tasks' draws, the UI draw
  82417850 -> 82417CF8 (per page slot, UI manager +800 + 8i: vtable +20, the page's widgets +8 / +64, vtable +24),
  then the submit 82472C88 (82222EC8). So a sprite queued in the update (where the plan wanted to draw, from the
  footer / martial hooks) is freed by the clear before the submit: part 2 draws from the pages' **draw** instead.
- [data, TU2 image `work/re/default_image.bin`] The six pages' vtables all read [dtor, 823D9F48, 823D8B20, update
  +12, +16, +20, draw +24]:

  | Screen | Vtable | Update (+12) -> the footer / page code | Draw (+24) | Shown byte (page +156 data) |
  |---|---|---|---|---|
  | `equip` | 821E83E8 | 823E7F00 -> 823E8500 -> 823EA0C8 | 823E7F18 | +437 |
  | `menu-823E6340` | 821E839C | 823E55C0 -> 823E56E8 -> 823E6340 | 823E56C8 | +197 |
  | `menu-823F4090` | 821E84A8 | 823F3370 -> 823F3498 -> 823F4090 | 823F3478 | +205 |
  | `menu-82434480` | 821E90F8 | 824325D8 -> 82432928 -> 82434480 | 82432640 | +429 |
  | `menu-8243A600` | 821E9130 | 82438468 -> 82438A78 -> 8243A600 | 824384D0 | +429 |
  | `martial` | 821E8404 | 823EC678 -> 823EC8C8 | 823EC780 | +189 |

  Character Select's vtable 821E8750 has the same shape (its draw +24 is 824115A0 -> 82412880, v0.42's hook). Each
  draw starts `if (data[+N]) 823DA700(data[+0], data[+M])` (the page's layout, a list-10 quad: 8223C9E0 with r6 10)
  [code]; the three larger ones then draw their own sprites with 823D2648. None has a direct caller [code].
- [code] **The template** (the instance each row's draw copies): the lobby UI object `*(*(0x8291D950))` (made by
  823FFFE0 in 824802F8, freed by 82401228; ~30 lobby pages and the page factory 82417E48 call its setter 82401300)
  holds at +56 a sprite instance built by the sprite constructor 823D2280, whose render list +0x78 823FFFE0 sets to
  **10** (`stw 10,120(r30)`), the UI list (as 823DCD28). The proxy reads it in the hook each frame and uses it only
  while its list is 10. (823D2280 allocates 188 bytes for it; `kSpriteBytes` copies 192, as every template copy does:
  4 bytes read past it, into the proxy's own copy only.)
- [code] (d) The render list's append 82472478 refuses a packet when the list holds 4096 (no overrun); 64 rows are
  far below it.
- The proxy (`features.h` `behaviour_page_draw<screen>`, six new hub rows, order 5): the game's draw, then, when the
  page data's shown byte (the table) is set and the template is there, `behaviour_menu_draw` (v0.42's draw: snapshot,
  art keep and lookup on the template, one `copy_draw` per row with the template's list kept and its depth moved by
  the row's). Several pages drawn in one frame (a page turn) each draw their own screen's rows.
- No change for Character Select (its own template, v0.42). `hubmasks.h` regenerated (108 functions).

**Risks.** Draw-only, local: no save, no net, no base-game enemy touched. Crash: the template is read each frame and
checked (non-null, guest memory, list 10); a missing UI object or page data draws nothing. The three small draws
(823E56C8, 823F3478, 823EC780) are 0xD0-byte host functions whose prologue (mov / add / lea / xor / cmp, 19 bytes)
the hub's whitelist decodes; a hook the hub refused would show in the boot log. **[unchecked: G2]** that the rows
show on these pages (the draw phase is [code], the result not seen); **[unchecked: G1]** the coordinates (as v0.42);
**[unchecked: G3]** the resource manager in the lobby (as v0.42: when it is 0 nothing is drawn and one line is
logged).

**Tests.** test_bh_game (`test_bh_game_menudraw.inc`: rows on `equip`, `martial`, `menu-8243A600`, each on its own
screen, cleared per screen; WASM a row on screen 1). Golden `menu_draw_pages` (the lobby template and its list-10 /
null checks, the six shown bytes, a row drawn only while its page's byte is set, on a copy of the lobby template with
its list kept; another screen, an off-list template, no page data: nothing). Proxy build: clean.

**Game checks owed** (lobby; one ViGEm pad, no focus, `winshot.py`): G2 a marker row on `equip`, the five footer
screens as they are reached, and `martial` (open the Martial Arts page); the rows go when the page closes; a page
turn shows no row of the other page; with G1 / G3 as v0.42.

# v0.52: `assets.textures`, `hod.texture` and `draw_quads{source = {texture}}` (textures session, 2026-12-06; `work/api_audit_1206/NOT_BUILT.md` row 16; Opus; built, not game-checked)

Overrides §1's "a texture is a one-frame sprite" note, §5.7's "`source={sprite, frame}` only", the Mod Loader note
"`textures` is refused" (§ "Mod Loader side, 2026-11-30", `assets`) and v0.36's "Dropped: `assets.textures`". A mod
ships its own pictures (PNG) and draws quads with them; it no longer needs an art recipe or the Enemy Maker to make a
sprite first.

- **Why not a raw GPU texture:** the proxy draws every mod draw with the game's own sprite draw 823D2648 on a scratch
  copy of a body sprite instance, a resource found with the sprite lookup 823D2520 after the game's resource preload
  82486F58 loaded it into the stage's resource manager 8291D920 (`bh_art.h`) [code]. That draw samples 4-bit pages
  (`.csr`) through a palette bank (`.col`); the quad route moves the 4 vertices of the frame's first part (packet +424,
  `features.h` `behaviour_art_one`) [code]. A texture in any other format (RGBA, DXT) would need a draw of the proxy's
  own on the host's device: compiled render code, against the "copy the engine" and "no compiled mod code" rules. So a
  texture is converted, on the player's machine, into the one format the game's draw takes, and from there it is an
  ordinary mod sprite: loaded once per stage with the game's own preload, kept by the proxy's keep (`art_keep`, up to
  4 requests a stage), dropped by the game with the stage's resource manager at the stage's end, and drawn on whatever
  list `layer` / `list` / `depth` name (v0.47) [code; the from-scratch enemies' sprites, written by the same
  writers, are game-proven: TEST_STATUS_INDEX "An enemy made from scratch can be the stage's boss" PASS] [data].
- **The `.hodmod`:** `"assets": {"textures": [{"id": "glow", "png": "files/behaviour/glow.png"}], ...}`. 1-16
  textures; `id` as a sprite id (`^[a-z0-9][a-z0-9-]{0,39}$`, each once among the textures); `png` one of the mod's
  own files under `files/` (the mod's own art: the tools never put game art in a mod). Each picture: a PNG, 2-128
  pixels wide and high, even sizes (the game draws part sizes rounded up to even), alpha below 128 transparent, at most
  15 opaque colours: more are reduced (median cut, as the Enemy Maker's art; one note per texture at the check:
  "texture glow: 37 colours reduced to 15"). Refused with a message: a missing file, not a PNG, odd or too large
  sizes, more than 16.
- **What the Mod Loader makes (at each check, from the mod's files only; no game file is read):** one sprite per mod,
  written by the from-scratch writers (`hodlib/scratch/opdfile.py`, `csrcol.py`): `data/opd/skill/p_<stem>.opd`,
  `f_<stem>.csr` (texture k on page k: `f_<stem>.csr`, then `f_<stem><k>.csr` with k one hex digit 1-f, so every page name fits the opd's 15-byte field), `c_<stem>.col` (texture k's colours in
  palette row k, 5-bit channels as the shipped banks), stem `tx` + the first 6 hex digits of the sha1 of the mod's id
  (game-wide unique stems: `hodlib/scratch/stems.py`). Frame k = texture k: one part, the whole picture at page (0, 0),
  pivot at its top-left corner, no hitboxes, no animations. The files are new game files served by the proxy's
  redirects (the folder `data/opd/skill/` is the game's own); a mod that adds one the game or a mod above it already
  has is refused. The `assets` data file gets `"textures": {id: {"path": "data/opd/skill/p_<stem>.opd", "frame": k,
  "w": w, "h": h}}`.
- **The proxy:** at load, after the data files (`texture_config`, `bh_texture.h`): each `assets.textures` entry's path
  joins the mod's sprites (`hod.sprite`'s rules and default names; one sprite file for all of a mod's textures, so it
  uses one of its sprites). A shape the Mod Loader never writes, or no sprite left, refuses the load.
  - `hod.texture(id) -> sprite, frame`: any time; raises for an id that is not one of the mod's textures. The pair
    draws with `hod.draw`, `hod.frame_rect`, `hod.sprite_ready` and `hod.draw_quads{source = {sprite, frame}}`.
  - `hod.draw_quads{source = {texture = "glow"}, verts = ...}`: the same as `source = {hod.texture("glow")}`; u/v 0..1
    span the whole picture (the part is the whole picture, never cropped). Mixing `texture` with a sprite raises.
  - WASM: `texture(id ptr, len, frame ptr) -> i32` sprite (writes the i32 frame at frame ptr); an unknown id, a bad
    pointer: traps. Then `draw_quads(sprite, frame, ...)` as before.
- **Risks:** crash: none new in the engine (the texture is an ordinary sprite: the same lookup, keep and draw the
  game-proven `hod.sprite` path uses); a bad file is refused by the Mod Loader before it is served. Online: draws are
  local (§5.7); the texture files are made the same way on every machine from the same mod (deterministic writers), and
  a machine without the mod draws nothing. Save writes: none. Base-game enemies: never touched. Copyright: the
  textures are the mod's own files; nothing is read from the game.
- **Limits:** 16 textures a mod, 128x128 each, 15 colours each (one palette row), no partial alpha (the bank's
  per-colour transparency level is not used yet), one frame each (an animated texture is several textures). A bigger
  picture is several textures side by side.
- **Code:** `tools/hodlib/texture_art.py` (the converter), `behaviourmod.py` (`parse_assets` textures, `assets_data`),
  `hodmod.py` (`check`: the files, notes and the new-file checks), `modloader/hodmods.py` (a textures-only mod needs the
  redirects); proxy `behaviour/bh_texture.h` (`texture_config`, `api_texture`, `wapi_texture`, `texture_source`),
  `bh_mod.h` (`ModTex`), `bh_loader.h` (the load step), `bh_draw_api.h` (`source.texture`), `bh_api.h` (tables),
  `tools/hodlib/wasmcheck.py`, `hod_names.json`.
- **Tests (offline):** `tools/hodlib/test_texture_art.py` (the files read back with `opdfile.read`, `csrcol`; sizes,
  colours, alpha, refusals, the stem, determinism, the check's new files), `test_behaviourmod.py` (parse, data file),
  the engine's `test_bh_game` (`tools/hodproxy/tests/harness/test_bh_game_draw.inc` `test_texture`, run at the end of
  `test_draw`: the load step, `hod.texture`, `source = {texture}`, refusals, a bad data entry, WASM `texture` from
  `wasm_test/texture.c`; `build_game.cmd` needs its `texture.wasm` line).
- **Game check owed** (custom test level, flat floor, no enemies): a Lua mod with two textures (a 64x32 red-white
  stripe, a 16x16 green dot with transparent corners) draws the stripe as a quad above the player (`layer = "front"`)
  and the dot with `hod.draw` at the player's feet: both visible, the right colours, the dot's corners see-through,
  the stripe's u 0..0.5 quad shows only the red half; a stage restart draws them again; the proxy log has no "not
  loaded" line. The WASM twin draws the same.

# v0.53: Gunner feedback fixes (reserve 59, 2026-12-06; coordinator 15's brief, `docs/research/GUNNER_FEEDBACK_1206.md`; Opus; built, not game-checked)

An outside mod author's notes (a Lua character on the Simon host, 0.8.1) found the CPU time guard switching a mod off
for work that wasn't the script's. No new call; three rules change.

- **The game's sound calls are excluded from the CPU time guard** (amends v0.15-v0.17 "excluded calls"): `hod.sound`,
  `hod.stop_sound`, `hod.sound_playing` and `hod.music` (Lua and WASM) run inside a guard exclusion, CPU and wall
  time, as lock waits do (`bh_sound.h` `SoundExcl`, `bh_timeguard.h`). Why: a cue start does the game's work on the
  handler's thread (the cue looked up in every loaded bank under the sound loader's mutex, `behaviour_cue_known`, then
  the play 82239218); the author measured about 10 ms a start from a mod's own bank, so two in one `after_update`
  stopped the handler and the third stop in 10 s turned the mod off. The per-frame caps (16 cues, 4 music calls a mod)
  and the instruction cost (`kGameCallCost`) are unchanged. So that the exclusion can't hide a long frame, a mod's
  starts (`hod.sound`, `hod.music`) get 4 ms of the game's sound work a frame (every sound call's wall time counts
  toward it, `kSoundFrameMs`): past it a start makes no call and answers as when nothing played (`hod.sound` false and
  no handle, `hod.music` nil: ask again later), with one "limit" line a start. Start the rest next frame. The cost is
  measured around each call and reported at stage_end: `<mod>: sound calls this stage: n, average a ms, longest b ms,
  r starts refused (past 4 ms a frame)` (the number the game check reads).
- **A time stop's line says where the time went:** `<mod>: handler stopped by the CPU time guard (n of 3 within 10 s):
  <handler>[ #nth], script CPU <ms> ms, game sound calls <k> (<ms> ms, not counted)`; the handler label and rank are
  `hod.last_stop`'s. The Mod Loader shows the last start's stops (count, last handler, and "turned off" with its
  reason) next to the mod (`hodmods.py` `parse_stops` / `stops_note`, `loader.js` `stopsLine`).
- **Lines that say why a mod stopped always reach the log** (amends §5.11's caps): time stops, fatal stops, WASM traps
  and every "turned off for the rest of this start" line go through `mod_log_must`: inside the engine's 16 KB as
  before, past it from a reserve of their own (8 KB a start). The script's 64 KB never held them (engine lines have had
  their own cap since step 2). At each stage_end, when lines were dropped since the last such line: `<mod>: N log lines
  dropped this start (script log cap: a, engine log cap: b)`, outside every cap.
- **`hod.set_state` answers false in a hurt or death state:** while the player's current state (the template's
  `state` field) is one of the template's hurt states (Simon 26-30, `charhost_templates.h` `hurt`) or its death state,
  nothing is written (Lua and WASM). The game's own update of those states sends a new state straight back, so the
  script state was entered and left in one frame and the player floated on in the knock-back. Ask again after it ends
  (`state_exit`, or `hurt_react` to replace the reaction itself).
- **Code:** `bh_sound.h` (`SoundExcl`, `snd_guard`, the six calls), `bh_mod.h` (`mod_log_must`, `mod_log_dropped`, the
  counters), `bh_lua.h` (the stop line, the per-entry sound counters), `bh_wasm.h`, `bh_events.h` (stage_end),
  `bh_pure.h`, `bh_character_api.h` (`char_in_hurt`).
- **Tests (offline):** `test_bh_game_gunner.inc` (two 15 ms cue starts in one handler: no stop; the dropped-lines line;
  a must line past a full engine cap), `test_bh_lua` `test_last_stop` (the stop line), `test_bh_char` `test_hero`
  (set_state refused in 28 and death, taken after), `tools/modloader/test_stopsnote.py`.
- **Game check owed** (`C-proxy-gunner-feedback`, custom test level): a Lua mod with its own bank starts two cues in one
  `after_update` every frame for 30 s: no "CPU time guard" line; a host-character mod's `set_state` during the
  knock-back answers false and the player lands normally. Plus the proxy boot check of this build.

# v0.54: icon cells past 127: each icon sheet's own cells (reserve 59, 2026-12-06; coordinator 15, user decision "build all five"; `T-loader-icon-cells-past-127`; Opus; built, not game-checked)

The four base icon sheets (`data/gimmick/icon/icon00_<sheet>.dds`, 256 px wide, 16 cells a row) are not all 128
cells: `item` and `sub` are 128 px high (128 cells), `weapon` 256 (256 cells), `armor` 384 (384 cells). The base
armor sheet draws in cells 0-251 and the weapon sheet in 0-139 (checked 2026-12-06 with `item_icons.cell_is_empty` on
the Wrexxial install), so the game draws past cell 127, and a recipe that stops at 127 can't add an armour icon to
a free armor cell (252-383).

- **Rule:** a `rom-icon` icon's `cell` and an `item-icon-art` `cell` ... `cell8` take 0 to the named sheet's cells
  less 1: item and sub 0-127, weapon 0-255, armor 0-383 (`item_icons.SHEET_CELLS`). Past it the recipe is refused
  with each sheet's range in the message. At build the loader still checks the cell against the sheet it edits
  (`_cell_origin`), and the icon merge's "next free cell after it" runs to the sheet's real last cell, so a moved
  armour icon can land in 252-383 too.
- **Rows:** the icon word is a 16-bit field (soul and consumable rows at +52, `item_slots` `[52, "u16", ...]`; the
  armour and weapon rows' offsets differ: `guardset.dat` looks like +68, high byte 0 in the base rows, unconfirmed), so
  no row change; the game check settles the armour width. No proxy or script API change; nothing differs between Lua and WASM.
- **Code:** `tools/hodlib/item_icons.py` (`SHEET_CELLS`, `SHEET_CELLS_TEXT`, `parse`), `tools/hodlib/resrecipes.py`
  (`item-icon-art`).
- **Tests (offline):** `tools/hodlib/test_font_icons.py` (armor 383 / weapon 255 taken, armor 384 / weapon 256 /
  sub 128 refused, a drawing in armor cell 300 with the game's cells kept).
- **Game check owed** (`C-loader-icon-cells-past-127`): an armour row whose icon word names a new cell past 251,
  drawn by `item-icon-art` in the armor sheet: the equipment screen draws it.

# v0.55: stat getters `str`, `def`, `lck` (reserve 59, 2026-12-06; coordinator 15, user decision "build all five", split approved by coordinator 15: only these three; `T-api-stat-getters`; Opus; built, not game-checked)

**Only `str`, `def` and `lck` exist.** `con`, `mnd` and `mp_max` are not built: the game has no getter or field for
them on record, and nothing is guessed (`T-api-stat-getters-con-mnd-mp`). Reading `p.con`, `p.mnd` or `p.mp_max` is
nil, as any unknown player field. (v0.58: `mp_max` now exists, a plain read of the stats block. v0.60: `con` and `mnd`
now exist too, the component's two virtual parts summed by the bridge: see "v0.60".)

Player reads `p.str`, `p.def`, `p.lck` (`hod.get(p, "str")` ...; WASM `get(handle, "str", 3)`, the same names through
the same read): numbers, nil outside a game scope or when the read fails, as `p.int`.

- **What they are:** the game's own totals, called as `int` is (one game call each, outside the engine section):
  STR 82452658, physical DEF 82451AA8, LCK 822300F0 (r3 the player object, f1 out). Each is hooked by
  `behaviour_stat_total`, so the value has every live `hod.modifier` of that stat in it, and other features' hooks
  (Nathan's DSS STR and DEF, Arma Custos) too: the number the game's damage uses.
- **What the recomp shows (2026-12-06):** STR = the player component (+0x924) vt+780 + vt+708 when +0x930 is 1 (this
  machine's player), else the cached float +0x908; INT is the same with vt+784 / vt+712 / +0x90C; LCK = vt+796 +
  vt+724 (no +0x930 test); physical DEF reads vt+788 + vt+716 and builds the total from it.
- **Leads for con / mnd / mp_max (the RE check's start; con and mnd built in v0.60):** the component slots vt+788 / +716 (read by physical
  DEF) and vt+792 / +720 (read only by 82452198, magic DEF's counterpart) sit in the order str, int, con, mnd, lck,
  as the status summary's block (8245D9A0: 8245CE90's per-character table, 808-byte records, floats at +684 hp_max,
  mp_max, str, int, con, mnd, lck, plus the component's vt+852 bonuses). That order suggests CON and MND but was not
  seen in game; MP max has no lead past the per-character table (the MP gain 8244E3C8 clamps inside the component's
  vt+136).
- **Bridge:** `GF_STR_TOTAL`, `GF_DEF_TOTAL`, `GF_LCK_TOTAL` (the addresses; player objects only, +8 bit 2). Field
  codes 245-247 (`field_is_call`): not traced by `hod.trace` (as `int`), listed by `hod.debug.fields`.
- **Code:** `bh_game.h`, `bh_game_api.h` (`kPlayerFields`, `player_field_read`), `features.h`
  (`behaviour_game_call`), `bh_trace.h`; `tools/hodmodtest/runner.cpp` (the call names and mock values).
- **Tests (offline):** `test_bh_game` (the three reads, each through its own call; con / mnd nil), `test_bh_events`
  (43 debug fields), `test_bh_api` (str / lck not traced).
- **Game check owed** (`C-proxy-stat-getters`, custom test level): a Lua mod logs `p.str`, `p.def`, `p.lck`, `p.int`
  once a second; the status page shows the same STR, DEF, LCK with no modifiers; a `hod.modifier{stat = "str", add =
  5}` raises `p.str` by 5. Plus the proxy boot check.

# v0.56: `hod.ray_cell`, the first stopping cell along a line (reserve 59, 2026-12-06; coordinator 15, user decision "build all five"; `T-api-ray-cell`; Opus; built, not game-checked)

A batched wall query: one call walks the stage cells a segment crosses, in order, and answers the first that stops it.
Before this, a line-of-sight check took one `hod.cell` per step or a `hod.cells` rectangle per column.

- **Lua:** `hod.ray_cell(x0, y0, x1, y1 [, classes])` -> `cx, cy, code, hx, hy`, or `false` (nothing stops it), or
  nil (no stage). Stage pixels, finite, |v| <= 1e7 (else it raises). The walk starts in the cell holding (x0, y0) and
  goes cell by cell (16 px, grid traversal) to the cell holding (x1, y1). At an exact corner it takes the x neighbour
  first, then the y one, so a ray never slips between two diagonal cells. `cx, cy`: the stopping cell; `code`: its
  byte as `hod.cell` reads it (a script's `solid_box` cells and native overlay cells included; 0x03 off the map, so a
  ray leaving the map stops at its edge); `hx, hy`: where the segment enters that cell (the start itself when the
  start's cell stops it).
- **What stops it:** by default a non-slope code (< 0x40) with the wall / ceiling bit 0x02: full and half solid blocks
  (0x03, 0x07, 0x0B, 0x23, 0x33 ...) and off the map. Ledges and one-way platforms (0x01, 0x21, 0x31, 0x25, 0x35),
  water and slopes (0x40 and up) let it on. This is the code's 0x02 bit, not exactly what blocks a player: the upper
  half blocks 0x23 / 0x2B stop the ray, though a walking player passes through them (their top half stops the head).
  `classes`: a 256-byte string, as `hod.cell_runs`' (a byte per code):
  non-zero stops the ray. Any other value raises.
- **Limits:** at most 4096 cells a call (a longer segment answers `false` past them). Cost: 8 instructions + 1 per 8
  cells walked. A plain read, any handler, as `hod.cells`.
- **WASM:** `ray_cell(f64 x0, y0, x1, y1, classes*, use_classes, f64* out) -> i32` (`"i(FFFF*i*)"`): 1 a hit, out[5]
  = cx, cy, code, hx, hy; 0 none; -1 no stage. `use_classes` 0 (the default rule; `classes` is not read) or 1
  (`classes` is 256 bytes); a bad area, use_classes or memory range traps.
- **Code:** `bh_debugview.h` (`dv_ray`, a plain template the tests drive with a fake reader; `api_ray_cell`,
  `wapi_ray_cell`), `bh_api.h` (both tables), `tools/hodlib/wasmcheck.py`, `tools/hodlib/hod_names.json`.
- **Tests (offline):** `test_bh_game_debugview.inc` (Lua on the mock map: a terrain cell, an overlay cell from below,
  the default passing a ledge, a class table stopping on it, false, off the map, a bad table), `test_bh_parity`
  (WASM: the default, a class table, the corner rule, false, -1; `dv_ray` leftwards and from a stopping start).
- **Game check owed** (`C-proxy-ray-cell`, custom test level): a Lua mod draws a line from the player to a point 200
  px ahead each frame and logs `hod.ray_cell`'s answer: it names the first wall block in a flat test room, passes a
  one-way platform, and stops at a half block.

# v0.57: `hod.cpu_ms()`, a handler's own CPU clock, debug mode only (reserve 59, 2026-12-06; coordinator 15, user decision "build all five" with "debug-only is fine"; `T-api-cpu-ms`; Opus; built, not game-checked)

- **Lua:** `hod.cpu_ms()` -> the script CPU this handler entry has used so far (ms, a float): the clock the 20 ms
  time guard reads (thread cycles since the entry began, lock waits and the game's sound calls left out, v0.53). A
  nested entry (a handler the game runs inside another) has its own clock from its start. nil outside debug mode
  (the mod's debug mode: `debug 1` in behaviour.txt, the Mod Loader's Debug switch) and outside an entry (the main chunk at load counts as one).
- **WASM:** `cpu_ms() -> f64` (`"F()"`), NaN where Lua answers nil.
- **Why debug only:** a script that branched on its own speed would play differently on a slower PC, and online the
  machines would drift apart (each runs its own copy). As a profiling aid it needs nothing more: time a loop, log it,
  split the work before shipping. `hod.debug.stats()` keeps the per-handler totals.
- **Cost:** 8 instructions (Lua) / the get cost (WASM).
- **Code:** `bh_debugx.h` (`api_cpu_ms`, `wapi_cpu_ms`), `bh_api.h` (both tables), `tools/hodlib/wasmcheck.py`,
  `tools/hodlib/hod_names.json`.
- **Tests (offline):** `test_bh_events` (Lua in debug mode: a number >= 0 that grows across a loop, and in the main
  chunk; not debug: nil; WASM in debug mode: finite and growing).
- **Game check owed** (`C-proxy-cpu-ms`, custom test level, debug on): a Lua mod logs `hod.cpu_ms()` before and after
  a 200k-step loop in `after_update`: the difference is a few ms and close to `hod.debug.stats()`' row for it.

# v0.58: player field `mp_max` (reserve 59, 2026-12-06; coordinator 15; `T-api-stat-getters-con-mnd-mp` narrowed to con and mnd; Opus; built, not game-checked)

`p.mp_max` (`hod.get(p, "mp_max")`; WASM `get_num(p, name, len)` with "mp_max"): the player's max MP, a number; nil
(WASM NaN) when the player's stats block can't be read, as `hp_max`.

- **What it is:** stats +20 + stats +32 (stats = the player component +0x924's +88 pointer, the block `hp`, `hp_max`
  and `mp` read: +4 HP, +8 MP, +16/+28 max HP base/bonus, +20/+32 max MP base/bonus). A plain read, no game call.
- **Evidence (code, every playable module):** each character module's max-MP getter is `lwz r11,88(r3); lfs f0,32(r11);
  lfs f13,20(r11); fadds` (found in all 12 of Alucard, Simon, Soma, Charlotte, Jonathan, Axe Armor, Shanoa, Maria,
  Richter, Fuma, Julius, Yoko), next to the max-HP getter (+28 + +16) that `hp_max` already reads. The MP setter
  (Alucard `83016720`) clamps the new MP to the same sum before storing +8 (`RESEARCH_BEHAVIOUR_FACTS.md` Q4).
- **What it is not:** the status page's shown number when a mod changed it with `hod.menu_value("mp_max", ...)` (that
  changes the drawing only). Remote copies: the value their snapshot left in the block.
- **Field list:** the 29th player field (`hod.debug.fields`: after `box_bottom`, before `equip.0`).
- **Code:** `bh_game.h` (`PF_MP_MAX`), `bh_game_api.h` (`kPlayerFields`), `features.h` (`behaviour_game_field`),
  `tools/hodmodtest/runner.cpp` (default 50).
- **Tests (offline):** `test_bh_game` (`p.mp_max` reads the field), `test_bh_events` (44 fields, equip.0 at F[30]).
- **Game check owed** (`C-proxy-mp-max`, custom test level): a Lua mod logs `p.mp_max` for Soma at the start and after
  equipping an MP-raising armour; it equals the status page's MP max both times, and `p.mp` never goes past it.

# v0.59: remote mirror for script states (`mirror = true`, `hod.mirror`, `hod.mirrored`) (reserve 59, 2026-12-06; coordinator 15, the user approved the remote mirror; `T-api-remote-mirror`; Opus; M1 and M2 built, not game-checked; M3 waits on `C-online-remote-mirror-rate`)

**Why.** A host character's remote copy ran only `display`, once, at its enter: a script state looked right on the
owner's machine and frozen on the others (Gunner feedback item 11). What the game already gives a remote copy
(`charhost/REMOTE_COPY_RE.md`): its own module update every frame, the owner's state id and 8-bit arg, facing and
position through PAMA, HP/MP through its records, and hits that take HP only on the attacker's machine (`8224E700`). So
a mirror needs no input stream: the copy runs the state's own code without buttons and gets the few numbers PAMA
doesn't carry. Least bandwidth first: M1 sends nothing, M2 rides the existing state record.

**M1: `mirror = true` (built).** `hod.state{..., mirror = true}` (WASM: `"mirror": true` in `hod_state`'s options;
true or false, anything else refused at load). On a remote copy in that state:
- `update(p, dt)` runs every frame, where the owner's runs (the game's module update, `824470B8` → `82447D40`, runs
  on copies too; the engine's state update thunk now calls the script update there as well);
- `exit(p, next)` runs once when PAMA moves the copy out of the state;
- both as **replays**: the event is `display`'s, so `hod.is_replay()` is true and display's rules hold: draws, sounds
  and reads work; store writes, `hod.hurt_self` and `hod.mirror` are refused because it is a replay; the owner-only
  calls on p (`hod.set_state`, `hod.facing`, `hod.native_off`, velocity / `move.*` / owner field writes) answer false
  because p is not this machine's player, and `hod.strike` with p as owner makes nothing (an ally strike excepted, as
  before: it heals this machine's player). Scripts should still branch on `hod.is_replay()` for anything with effects
  of their own (for example `hod.net.send`, which a replay could otherwise send from every machine). The game's own
  sync still decides the copy's state, position, facing and HP.
- `enter` still never runs on a copy (`display(p, a, b)` stands in for it, as before). The copy's `dt` and time in
  state are its own: its update starts when PAMA's state arrives (about RTT/2 after the owner's).
- Without `mirror` nothing changes (display only, once). Cost: nothing on the wire; the copy pays its own CPU.

**M2: the mirror bytes (built).** Two bytes per player and script state, carried by the existing state record (slot,
motion, a, b; v0.23 C), now also mid-state:
- `hod.mirror(p, a [, b])` -> bool: p this machine's player, in one of the mod's `mirror` states, not a replay; a and
  b whole numbers 0-255 (b 0 when left out; else it raises). Keeps them and returns true; the engine sends them as a
  new state record for the same slot after the state's next update, when the record pacing allows (8 a second per
  character, shared with enters). The latest value wins; a value kept while paced out goes at the next free turn.
  false: another machine's player, not in a mirror state, or a replay. WASM `mirror(p, a, b) -> i32` (`"i(iii)"`;
  a or b outside 0-255 traps).
- `hod.mirrored(p)` -> a, b | nil: p in one of the mod's `mirror` states: on this machine's player, its last
  `hod.mirror` or enter's returned args; on a remote copy, the owner's last record (the enter's, then each change).
  nil before any, and for a player not in a mirror state. WASM `mirrored(p, out*) -> i32` (`"i(i*)"`): 1 and out[0],
  out[1] = a, b (i32); 0 none.
- The bytes start empty at each script-state enter (the owner, before `enter`; a copy, at PAMA's change). Enter's
  return values (or a `hod.mirror` inside `enter`, which wins) are the enter record's, as before. A record that comes
  after the copy's display ran no longer gets dropped for a mirror state: it updates `hod.mirrored`, and `display` does
  not run again.
- Bandwidth: none beyond the record budget that exists (8 records a second per character, 20 bytes each). Losses: a
  lost record leaves the copy on the older bytes until the next change.

**M3: a per-frame stream (built 2026-12-10, see "v0.68").** `C-online-remote-mirror-rate` passed (one record a frame
each way on two instances: loss ≤ 1 %, no reordering, no queue drops), so `mirror = "stream"` / `"buttons"` exist.

- **Code:** `bh_mod.h` (`ScriptStateDecl::mirror`), `bh_character_api.h` (the `mirror` option, Lua and WASM; the mirror
  table `CharMirror`; `api_mirror`, `api_mirrored`, `wapi_char_mirror`, `wapi_char_mirrored`), `bh_character.h`
  (`char_state` phases 5 / 6 for the copy's update and exit; the owner's record sends; `char_record_send` reports
  success; `char_state_mirror`), `charhost.h` (the copy's update thunk, its exit at the state change, an in-state
  record's bytes), `bh_api.h` (both tables), `tools/hodlib/wasmcheck.py`, `tools/hodlib/hod_names.json`.
- **Tests (offline):** `test_charhost` `test_mirror`: the owner's enter record (7/200), `hod.mirror` refused outside a
  mirror state, `hod.mirrored` on the owner, `hod.mirror(p, 9)` sent as a second record of the same slot and not again
  while unchanged; on a copy the update runs as a replay before the record (nil, `hod.mirror` false), then reads 7/200,
  then 9/0 from an in-state record without display running again, the exit runs once as a replay, and the copy sends
  nothing.
- **Game check owed** (`C-online-remote-mirror`, two instances or two PCs, folded into an autoplay run): a host
  character mod with a `mirror` state whose update draws a bar from `hod.mirrored(p)` and whose owner calls
  `hod.mirror` with a counter each half second: the remote copy's bar follows within about a second, its update logs
  each frame with `hod.is_replay()` true, its exit logs once, and enemy HP changes only from the owner's hits.

# v0.60: player reads `con` and `mnd` (2026-12-07; `T-api-stat-getters-con-mnd-mp`, con and mnd only; RE by Opus 2026-12-07; built, not game-checked)

`p.con`, `p.mnd` (`hod.get(p, "con")` ...; WASM `get_num(p, name, len)` with "con" / "mnd"): numbers, nil (WASM NaN)
outside a game scope or when the read fails, exactly as `p.str`, `p.def`, `p.lck` (v0.55).

- **What they are:** the player's CON and MND totals: base, equipment and timed effects (whatever the character's
  component answers). There is **no standalone getter** in the exe for either, so the bridge does what the physical DEF
  total 82451AA8 does inline (`lwz r11,788(r11); bctrl ... lwz r11,716(r11); bctrl; fadds`): CON = the player
  component (+0x924)'s vt+788 call + its vt+716 call; MND = vt+792 + vt+720. Each is a guest virtual call with r3 = the
  component and the answer in f1; the total is the single-precision sum. No +0x930 / cached-float branch (unlike STR
  and INT). The vtable is each character DLL's own, so both methods are read from it at call time and must lie in
  0x82000000..0x90000000 (as `GF_HAS_STATUS`'s vt+328); a null +0x924, a method outside that range or a call that
  can't run gives nil. One read is two game calls, outside the engine section, as `int`.
- **What they are not:** `hod.modifier` can't change them: there is no single function to hook, so `con` and `mnd`
  stay refused stats ("not in this engine build"). A mod's CON-like effect shows only through the DEF hook (physical
  DEF's total is built from vt+788 + vt+716, and `hod.modifier{stat = "def"}` changes that total), never in `p.con`.
  `hod.menu_value("con", ...)` changes the status page's drawing only.
- **Evidence and confidence:** physical DEF 82451AA8 reads vt+788 + vt+716, magic DEF's counterpart 82452198 reads
  vt+792 + vt+720; the status getters 823E4480 (CON) and 823E4530 (MND) and the slot order str 780/708, int 784/712,
  con 788/716, mnd 792/720, lck 796/724 (LCK confirmed by 822300F0 in v0.55) and the DEF constant 0x82103838 both
  DEF totals share fix CON and MND. Confidence high for both; **not yet game-checked**.
- **Bridge:** `GF_CON_TOTAL`, `GF_MND_TOTAL` (`features.h` `behaviour_game_call`, no `kFns` address: the two calls and
  the sum are done there; player objects only, +8 bit 2). Field codes 248 (con) and 249 (mnd), in `field_is_call`'s
  245-249 range: not traced by `hod.trace`, listed by `hod.debug.fields` as the 30th and 31st player fields (after
  `mp_max`, before `equip.0`).
- **Code:** `bh_game.h` (`GF_CON_TOTAL`, `GF_MND_TOTAL`), `bh_game_api.h` (`kFieldCon`, `kFieldMnd`, `kPlayerFields`,
  `player_field_read`), `features.h` (`behaviour_game_call`), `bh_trace.h` (the refusal text), `bh_rules_api.h` (a note
  by `kStatsLater`); `tools/hodmodtest/runner.cpp` (call names `con_total`, `mnd_total`; mock fields `con`, `mnd`,
  default 20).
- **Tests (offline):** `test_bh_game` (`p.con`, `hod.get(p, "mnd")` through their own calls), `test_bh_fields_golden`
  `con_mnd_bridge` (the slots, the component as r3, the sum; a bad method, no component, not a player, a failed call:
  false), `test_bh_events` (46 debug fields, `con` at F[30], equip.0 at F[32]), `test_bh_api` (con / mnd not traced).
- **Game check owed** (`C-proxy-con-mnd` in `TEST_STATUS_INDEX.md`; custom test level, folded into a
  Game-sense autoplay run): a Lua mod logs `p.con` and `p.mnd`
  for one character with no CON / MND equipment and again after equipping an item that raises each; both equal the
  status page's CON and MND each time. Plus the proxy boot check.

# v0.61: `hod.reset_attack(p)`, the game's attack reset without a state change (2026-12-07; coordinator 23, Nathan's landed air whip; built, not game-checked)

**Why.** Dana's Nathan ends an air whip that lands (the game turns it into the standing whip, state 23, in the landing
check, Simon rva 0x1D198) with `hod.set_state(p, 1)`. Stand's enter (0x16618) never touches the attack fields, so
attack_kind (ctrl+608) stays at the whip's 0, and the air states try the double jump (0x1CFB8) only while it is 6: the
next double jump was lost (game-test-results "Dana's Nathan v12 (seat 13)"). Ending in landing state 17 instead resets
it (17's enter 0x18018 calls 0x17EC0, which runs the state object's reset vt[4] 0x1CB18), but 17's enter also queues
the landing sound (0x1DA48) that the conversion already queued the update before: the thud plays twice. A script
needs the reset alone.

- **`hod.reset_attack(p)` -> bool** (WASM `reset_attack(p) -> i32`, `"i(i)"`): the mod's own host character, this
  machine's player, not fallen: writes attack_kind (ctrl+608) = 6, attack_phase (+612) = 3, attack_request (+604) = 6,
  in that order, exactly the stores of the module's attack reset, ctrl vtable entry 122 (Simon 0x14750; the state
  objects' reset vt[4] stores the same through obj+4). No state change, no sound, no other field. false for a remote
  copy, a fallen character or a failed write; raises (WASM traps) for a mod with no host character or a first argument
  that is not a player. Any handler, as `hod.facing`.
- **Every template:** ctrl vtable entry 122 is the same six words in all 12 templates' modules (`li r11,6; li r10,3;
  stw r11,608(r3); stw r10,612(r3); stw r11,604(r3); blr`); `gen_charhost.py` now refuses a template whose entry 122 is
  not that code over its own `attack_kind` / `attack_phase` / `attack_request` field offsets, and the engine takes the
  offsets from those fields (read-only to `hod.set`, unchanged).
- **What state 17's enter does that this leaves out** (0x17EC0 + 0x18018; none of it is the attack): ctrl+598 = 0 (the
  landing check 0x1D098 already zeroed it before the conversion), body+336..348 = 0.0 (the velocities), ctrl+780 = -1
  (the platform it dropped through), motion 35 and its timers (ctrl+7, +8, +12, +16, +24, +36, +40, +496, +500),
  air_mode (+308) = 0, and the thud. Stand's own enter sets its motion, timers and air_mode; the landed whip left the
  rest as a plain landing would.
- **Use:** `hod.set_state(p, 1); hod.reset_attack(p)` when a script ends a native attack early. Older proxies have no
  `hod.reset_attack`: `local reset_attack = rawget(hod, "reset_attack")` (no name-check warning on older Tools), and
  fall back to `hod.set_state(p, 17)` there.
- **Code:** `bh_character_api.h` (`char_reset_attack`, `api_reset_attack`, `wapi_char_reset_attack`), `bh_api.h` (both
  tables), `gen_charhost.py` (`RESET_ATTACK_ENTRY`, the code check), `tools/hodlib/wasmcheck.py`, `hod_names.json`.
- **Tests (offline):** `test_bh_char` (Lua: the three fields on this machine's player, false and untouched on a remote
  copy, `hod.reset_attack(nil)` raises; WASM: the three fields, a 0 player traps).
- **Game check owed** (`C-api-reset-attack`, folded into `work/hodsense_1206/kits/nathan_ndj.json` L3, run with this
  proxy): Nathan with the PR's main.lua lands an air whip, stands, keeps the next double jump, and the landing sound
  is queued in one update and heard once (L2, state 17: two).

# v0.62: `hod.rooms`, `hod.room_at`, the game's rooms as enemy AI reads them (2026-12-08; user request, the hitbox overlay's AI view; `T-overlay-ai-view` step 1; Opus; built, not game-checked)

**Why.** The user asked for the hitbox overlay to show how the AI reads the room (`docs/research/AI_VIEW_OVERLAY_DESIGN.md`).
The game's room of a point is the high byte of its stage grid word (`sub_823C3150`, the same byte the proxy's
`stage_room_rect` reads); enemy AI compares it with its targets' (Menace's target pick only takes players in his room).
Both calls only read it; nothing is re-derived.
- **`hod.rooms(x0, y0, x1, y1)` -> runs or nil:** the room bytes of the 16 px cells covering that area (clamped to the
  map; the cells read capped as `hod.cells`'), as row runs, a flat array `{cx, cy, n, room, ...}`: consecutive cells of
  one room merged, room 0 left out, at most 4096 runs (a larger answer is cut). nil: no stage map, or nothing of the
  area on it. Arguments as `hod.cells`.
- **`hod.room_at(x, y)` -> room, x0, y0, x1, y1 or nil:** the room byte at that stage point and its extent along that
  cell's row and column (stage pixels; `stage_room_rect`'s rule). nil: no stage map, off the map, or a cell with no
  room (0). Raises for a non-number or non-finite x / y, or one past 1e7.
- Lua only (no WASM import yet). Read anywhere a game read is allowed; no write; no capture to arm.
- **Code:** `bh_game.h` (`SOLID_ROOM`), `features.h` (`behaviour_game_cell` answers it), `bh_debugview.h` (`dv_room_runs`,
  `dv_room_at`: plain templates the tests drive with a fake reader; `api_rooms`, `api_room_at`), `bh_api.h`,
  `tools/hodlib/hod_names.json`.
- **Tests (offline):** `test_bh_game` (runs merge equal rooms along a row and leave room 0 out, stop at their max, a
  failed read is no room; `room_at` answers the room and its extent, 0 off the map or for no room, at the map's edge).
- **Use:** the built-in hitbox overlay's AI layer (key End): room borders, each enemy's room tinted, its target line
  and wall senses.
- **Game check owed** (`C-proxy-rooms`, folded into a Game-sense autoplay run with the overlay on): in a custom test level
  with two rooms, `hod.room_at` at each player's spot names the room the level writer gave it, and the overlay's
  borders lie on the rooms' edges in a capture.

# v0.63: `hod.ai_view`, what the proxy's own enemy code decided about the room (2026-12-08; user request, the hitbox overlay's AI view; `T-overlay-ai-view` step 2; Opus; built, not game-checked)

**Why.** The second of the four views the user chose: boss copies' mapped areas. A boss copy (Enemy Maker "its own
AI") runs the stock boss's code with the stock room's values moved into the copy's room for each wrapped call
(`RoomScope`, `hodproxy.cpp`); the overlay shows that room and the shapes the copy decides with.
- **`hod.ai_view()` -> array** (at most 64): one record per enemy the proxy's own code ran for in the last complete
  frame: `{x, y, who, handle, room = {x0, y0, x1, y1}, stock = {x0, y0, x1, y1}, shapes = {{label, kind = "rect" |
  "point" | "line", x0, y0, x1, y1}, ...}}` (at most 16 shapes; a point's x1, y1 are its x0, y0). `who` names the
  writer's class ("Menace", "Gergoth", "Brauner", "Dracula (2nd form)", "Dracula (3rd form)"); `handle` is the game's
  handle (object +4); `room` is the room the values were mapped into (for Gergoth's span table: his floor span's x),
  `stock` the stock room they were made for. Each call keeps the capture on for 0.5 s (as `hod.collision_boxes`); the
  first call after a pause is empty. Lua only.
- **Values:** each shape coordinate is the word's value as the wrapped call reads it (after the proxy's writes: e.g.
  Gergoth's attack window following his body x), or, for rects the proxy tests again itself (Menace's ledge and floor
  rects, his online upper-room rects, Brauner's intro rect), the proxy's own mapped value. Nothing is re-derived.
  Shapes: Menace FLOOR, LEDGE, UP-R, UP-L, CLAMP (rects), LEDGE PT, UP-R PT, UP-L PT (points); Gergoth ATTACK (rect),
  FALL, WALL L, WALL R (lines); Brauner INTRO (rect), CENTRE, PAINT, PERCH R, PERCH L (points); Dracula CENTRE (line:
  his room's centre x, which his pick, brain slide and walks aim at).
- **Cost:** nothing while no script asked (one atomic load per wrapped call); recording is a leaf lock and a copy of
  under 600 bytes.
- **Code:** `bh_aiview.h` (the table: `add`, `record`, `take`, double buffer as `bh_colview.h`), `bh_debugview.h`
  (`api_ai_view`), `bh_api.h`, `hodproxy.cpp` (`AiShapeSpec` / `kAiSpecs`, `RoomScope::ai_view`, `dra_ai_view`),
  `tools/hodlib/hod_names.json`.
- **Tests (offline):** `test_bh_game` (the table: shapes cut and refused, a frame's last record per enemy, flips, stale
  buffers, the 64 cap; the Lua call's fields; the overlay draws a recorded area and its shape).
- **Game check owed** (`C-proxy-ai-view`, folded into a Game-sense autoplay run with the overlay on): in a custom level
  with a Menace (or Brauner) copy away from its stock room, `hod.ai_view` names it with its own room, and a capture
  shows its area and shapes inside that room.

# v0.64: `hod.ai_view` gains the AI engine's senses (2026-12-08; user request, the hitbox overlay's AI view; `T-overlay-ai-view` step 3; Opus; built, not game-checked)

**Why.** The third view the user chose: what our AI engine's senses read for an Enemy Maker base clone with an AI
(`tools/enemyai/hodai_exe.h`), so a mod maker sees why it turned, chased or stopped.
- **`hod.ai_view()` records gain `src`:** `"room"` (the room code: boss copies, v0.63) or `"engine"` (the AI engine's
  think of a base clone). An engine record has `who` = the base class's name (`"zombie"` ...), no `room` / `stock`,
  and labelled shapes for what that think's senses read, nothing more: `TARGET` (point: +96 / +100, the game's
  nearest player, when set), `SIGHT` / `NO SIGHT` (line from its position to the target: the game's line test's answer,
  only when its program asked `sees_player` this think), `WALL` / `NO WALL` (point, per side asked: the last wall point
  the probe asked, else the fixed probe's point; the answer `wall_ahead` gave), `LEDGE` / `NO LEDGE` (point, per side
  asked: the floor line `kFloorX` ahead, or a flyer's probe point; the answer `ledge_ahead` gave), `PATROL` (line, 24 px
  along patrol's own side while it patrols). A probe or the sight ray the AI did not ask that think is not shown; the
  view never asks the game anything itself.
- **Engine:** `hodexe::Services::view` (a `Senses*`, set by the proxy only while a script asks): `think()` clears its
  `filled` and, when the AI stepped, fills it from the think's own answers (`ExeHost::senses`; the probe points noted
  by `wall()` while `wall_ahead` asks, `ExeHost::wpt` / `lpt`, `sight_c`). Nothing is noted without a view.
- **Cost:** nothing while no script asked (one atomic load per think); with one, a few stores per probe and one record.
- **Code:** `hodai_exe.h` (`Senses`, `Services::view`, `ExeHost::senses`, the taps), `hodproxy.cpp` (`bcx_ai_view`,
  the think call), `bh_aiview.h` (`Rec::src`), `bh_debugview.h` (`src`).
- **Tests (offline):** `tools/enemyai/senses_test.py` (probe points per side, the fixed probe, a flyer's ledge probe,
  sight clear and blocked, nothing noted without a view, `think()` filled only when the AI steps); `test_bh_game`
  (`src` per record; the overlay draws an engine record's probes, a NO answer fainter, and its sight ray).
- **Game check owed** (`C-proxy-ai-senses`, folded into a Game-sense autoplay run with the overlay on): in a custom
  level with a base clone that has an AI patrolling between walls, `hod.ai_view` gives its record with `src` "engine"
  and `WALL` / `NO WALL` points on the side it goes, and a capture shows them.

# v0.65: `hod.debug_feed`, shapes an outside tool writes for a script's overlay (2026-12-08; user request, the hitbox overlay's AI view; `T-overlay-ai-view` step 4; Opus; built, not game-checked)

**Why.** The fourth view the user chose: Game-sense's room read (its nav map) drawn in the game. Generic: any tool can
draw into a script's overlay through a text file; nothing in the proxy knows Game-sense.
- **`hod.debug_feed(name [, stamp [, max]])` -> shapes, stamp** (max 1-4096, default 4096: at most that many of the
  first shapes built, for a frame handler's budget; the overlay passes 1200 and Game-sense writes at most 1200 lines): the shapes in `<exe folder>\hodmods\debug\<name>.txt` (name:
  1-32 of `A-Z a-z 0-9 _ -`; any other raises), `{{kind = "rect" | "point" | "line", x0, y0, x1, y1, color =
  0xRRGGBB, label}, ...}` (at most 4096; `color` left out for "-"; a point's x1, y1 are its x0, y0), and the feed's
  stamp. Given the stamp of the shapes the script already holds, while the feed is the same: `false, stamp` (nothing
  built: a script keeps its table between frames). `nil`: no such file, or one over 512 KB. A stamp that is not an
  integer raises. Lua only.
- **File format** (one shape a line, at most 4096 lines read): `rect x0 y0 x1 y1 color label`, `point x y color label`,
  `line x0 y0 x1 y1 color label`; stage pixels (|v| <= 1e7); color `RRGGBB` or `-`; the label is the rest of the line
  (at most 23 printable ASCII bytes; others shown as `?`; may be empty); `#` starts a comment; a line that does not
  parse is skipped. A writer replaces the file whole (a temp file, then a rename).
- **Reading:** the file is looked at again at most once a second (its write time and size) and read again only when
  either changed; up to 4 feeds kept (the least recently asked goes). A leaf lock around a plain file read: no script
  runs under it, no guest memory, no game calls.
- **Game-sense's writer** (`tools/hodsense/hs_feed.py`; `hodsense play --overlay-feed`): every 2 s while a play runs,
  `<game copy>\hodmods\debug\gamesense.txt` from its nav map: each room's extent (rect "ROOM n"), each stand spot
  (point: plain, low ceiling, water, one-way floor colours) and each move the planner has worked out so far (line,
  coloured by kind: walk, jump, drop / fall, warp, break, dive, swim, slide); at most 1200 lines. Written only when
  the text changed. The overlay draws the feed after the enemies' senses and areas.
- **Code:** `bh_feed.h` (namespace `bhfeed`: `parse`, `name_ok`, `get`), `bh_debugview.h` (`api_debug_feed`),
  `bh_api.h`, `tools/hodlib/hod_names.json`; the overlay's `draw_feed` (`hitbox_overlay.lua`, colour `ai_feed`).
- **Tests (offline):** `test_bh_game` (the line format and bad lines, the 4096 cap, names, the file cache: no file, the
  once-a-second look, unchanged and changed files, a removed file, more feeds than slots; the Lua call, its stamp and
  errors; the overlay draws a feed's rect, point and line in their colours); `py -3 tools/hodsense/hs_feed.py`
  (selftest: the lines from a nav map, the 4096 cap, the whole-file write, the writer thread).
- **Game check owed** (`C-proxy-debug-feed`, folded into a Game-sense autoplay run with `--overlay-feed` and the
  overlay on): `gamesense.txt` appears in the copy's `hodmods\debug`, `hod.debug_feed("gamesense")` gives its shapes,
  and a capture shows the stand spots on the floors and the rooms' extents.

# v0.66: draws in screen space, `space = "screen"` (2026-12-08; user request, the hitbox overlay's legend; `T-overlay-readable`; Opus; built, not game-checked)

The user, watching the hitbox overlay: "the Legend flickers as the screen scrolls and looks awful". Cause: a mod's draws
are world pixels, queued in the player's update and drawn later in its owner draw. The legend was made world-space from
`hod.camera()` read in the update; the game draws the frame with the camera as it is in the owner draw (after the
update; a busy lock can also draw last frame's list), so the legend lagged the scroll by a varying amount and its
one-texel text landed between back buffer pixels, resampled differently each frame.

- **`hod.draw` and `hod.draw_quads` take `space`** = `"world"` (default) or `"screen"`. Screen: x / y, the quads' x / y,
  are pixels of this machine's view as a 1280x720 screen (0, 0 its top-left), and `hod.draw`'s `scale_x` / `scale_y`
  are texels per such pixel (1: one texel a pixel of a 1280-wide back buffer). The proxy's owner draw makes them world
  pixels with the camera of that moment (`features.h` `behaviour_screen_cam`: zoom +664, scroll +736 / +740, the back
  buffer's width / 1280 both ways, as `hod.debug`'s screen space), each point on a whole back buffer pixel; no camera
  then: the draw is left out. The game's shake offset applies as to every draw. Any other value raises.
- **WASM:** `draw*` flags bit 3 and `draw_quads*` flags bit 3: screen space.
- **The hitbox overlay** draws its legend this way (its backing and swatches as screen-space quads, its text in the
  debug art's second sprite, a bold outlined font, `p_dbg01.opd`); the world's boxes, cells and the AI view's labels
  stay world-space.
- **Tests:** harness `test_bh_game_draw.inc` (space marks draw and draw_quads, "world" does not, another value raises)
  and `test_bh_game_debugview.inc` (the overlay's legend screen-space on whole pixels, the world's draws not).
- **Game check owed** (`C-api-draw-screen`, folded into the overlay's Game-sense autoplay run, kit `overlay_readable`):
  while the view scrolls, burst frames show the legend at the same screen pixels every frame, its text sharp.

# v0.67: draws on exact back buffer pixels: `snap = true`, and screen space without the shake (2026-12-08; `T-overlay-flicker-light`; Opus; built, not game-checked)

The user, watching the hitbox overlay: "It's more of a judder than a flicker". A game run with every-frame bursts
(GTC 2, 2026-12-08 14:38) showed three causes: (1) the game's sprite draw takes whole world pixels (`copy_draw` rounds
x / y), and a world pixel is about two back buffer pixels, so a draw put on an exact back buffer pixel (space
"screen", v0.66) still landed up to one pixel off, differently each frame while the view scrolled (the legend's
glyphs shimmered); (2) small point-sampled text at a fractional point and scale (the AI view's labels, 1.2 back buffer
pixels a texel) widened and thinned its strokes on alternate frames; (3) in a camera shake the legend moved with the
world by up to 10 px while the game's HUD stayed put (the projection adds the shake, +744 / +748).

- **Screen space without the shake.** `space = "screen"` now takes the camera's shake offset (+744 / +748, back buffer
  pixels; a value over 4096 or not finite is taken as 0) off again, so a screen-space draw stays put in a shake, as
  the game's HUD (`features.h` `behaviour_screen_cam`, `behaviour_bb_to_world_x/y`).
- **`hod.draw`'s `snap = true`** (world space; true or false, anything else raises; not on `hod.draw_quads`, whose
  corners are already exact): the owner draw puts the draw's point on a whole back buffer pixel of the camera it
  draws with (the shake included) and its scale on a whole number of back buffer pixels a texel (at least one). A
  row of glyphs keeps its spacing by drawing each glyph at the row's start point with `pivot_x = -(texels along)`.
- **Both land exactly:** a screen-space or snapped `hod.draw` without angle or flip is drawn unscaled at the rounded
  world pixel and its packet's four vertices (the frame's rectangle, frame pixels, y up: the quads' route) are then
  scaled, shifted by the pivot and moved by what the rounding left. With an angle or flip the draw goes the old
  way (the point rounded to a world pixel).
  **Fix 2026-12-12 (B-api-screen-text-zoom):** the draw is now given the scale the frame lands at (and the vertices
  are written in its units, `bh_screenfit.h`), not 1: the game's sprite draw moves a frame's u / v by half a pixel of
  the size it expects (`c / (frame size * scale * zoom +664)`, 823D2648), so at scale 1 in a zoomed-out view (0.68)
  the move was 0.74 texel and the debug panel's 5x7 letters lost a row and a column. At zoom 1 nothing changes.
  Harness `test_bh_screenfit.cpp` (`build_screenfit.cmd`).
- **WASM:** `draw*` flags bit 4: snap.
- **The hitbox overlay** draws its in-world labels with `snap = true` (each glyph by `pivot_x`), its legend in screen
  space as before.
- **Tests:** harness `test_bh_game_draw.inc` (snap marks a world draw and keeps its pivot; a non-boolean raises;
  `hod.draw_quads` refuses it); the placement itself is the owner draw's (game check).
- **Game check owed** (`C-api-draw-snap`, folded into the overlay's Game-sense autoplay run, kit `overlay_flicker`):
  every-frame bursts while the view scrolls and in a shake: the legend's pixels identical in every frame; a label's
  glyphs keep their shape frame to frame and stay on their box.

# v0.68: the mirror stream, M3 (`mirror = "stream"` / `"buttons"`, `hod.stream`, `hod.streamed`) (Reserve 263, 2026-12-10; coordinator 29; `T-api-remote-mirror-stream`; Opus; built, not game-checked)

**Why.** M2's bytes go at most 8 a second, latest value wins: enough for a gauge, not for a copy that should follow
the owner frame by frame (a charge that builds while a button is held, an aim that sweeps). `C-online-remote-mirror-rate`
(2026-12-10, two instances, NETPROBE: one 20-byte record a frame each way for 60 s) showed the spawn-event channel
carries 60 records a second per player with no loss after the join, no reordering and no queue drops, so a per-frame
record is affordable.

**Declaring.** `hod.state{..., mirror = "stream"}` or `mirror = "buttons"` (WASM: `"mirror": "stream"` / `"buttons"` in
`hod_state`'s options; any other string, or another type than a boolean or one of these, is refused at load). Either
is a mirror state too: everything of M1 and M2 holds (the copy runs `update` and `exit` as replays, `hod.mirror` /
`hod.mirrored` work).

**The record.** While this machine's player is in such a state, after each of its updates the engine sends one record
(at most one per engine frame; the stage task's frame counter): on the state record's channel (kind 11 / sub 1),
r9 = 0, r10 = `0x0E02` (no mod message's or state record's: their r9 is a mod tag with bit 15; no held record's: its
r10 has bit 15; not the enemy record's `0x0E01`; no ASCII pair of the compiled ports), r4 = the 16-bit word, r7 = a
sequence number (u8), r8 = slot | mode << 4 (1 stream, 2 buttons), f1 = the mod tag's low 15 bits | the layout tag's
low 9 bits << 15. Not counted against the mod's `net` rate or the 8-a-second record pacing.
- `"stream"`: the word is the script's: **`hod.stream(p, v)`** -> bool (p this machine's player in one of the mod's
  `"stream"` states, not a replay; v a whole number 0-65535, else it raises). Nothing goes until the state's first
  `hod.stream`; from then on every frame carries the latest value (repeated while unchanged, so a lost record costs
  one frame). false: another machine's player, not in a `"stream"` state (a `"buttons"` state included), or a replay.
  WASM `stream(p, v) -> i32` (`"i(ii)"`; v outside 0-65535 traps).
- `"buttons"`: the word is the held buttons the game took this frame (the input block after the `input` handlers,
  `hod.input.suppress` and `hod.input.inject`; the game's 13 button bits). Sent from the state's first update.

**On a remote copy.** Records are queued per copy as they arrive and taken **one per copy update** (the copy runs at
the owner's cadence, about RTT/2 behind):
- a record whose sequence number is not newer than the last one (a duplicate or a late one) is dropped; a gap is a
  loss, and the copy keeps the last word for that frame (pressed and released 0);
- more than 4 waiting at an update (a burst after a stall): the copy drops down to the newest 2, so the delay stays a
  frame or two;
- records for another slot or mode than the copy's current state, and records older than 300 ms, are dropped when
  the copy takes its frame's record (a record that came ahead of PAMA's state change is kept for it);
- payloads are untrusted: a record from another mod or layout, or for a slot that is not one of the character's
  stream states in that mode, is ignored.
- **`hod.streamed(p)`** -> `"stream"`: v | nil; `"buttons"`: held, pressed, released | nil (pressed / released against
  the frame before). On this machine's player: its last `hod.stream`, or this frame's held buttons; on a copy: the
  record of its frame. nil before any, and for a player not in a stream state. The word starts empty at each enter
  (owner: before `enter`; copy: at PAMA's change). WASM `streamed(p, out*) -> i32` (`"i(i*)"`, out has room for 3
  i32): 0 none; 1 and out[0]; 2 and out[0..2].
- **`input` as replays (`"buttons"` only).** Before the copy's update replay, the character's own mod's `input`
  handlers run with (p, held, pressed, released) from the frame's record: Lua handlers by their filter, every WASM
  module's `input` handlers. They are replays: `hod.is_replay()` is true and display's refusals hold (store writes,
  `hod.hurt_self`, `hod.mirror`, `hod.stream`; the owner-only calls answer false for p); their answers
  (`buttons`, `consume`, `hod.answer`) are dropped, a copy has no buttons to change. Other mods' `input` handlers do not
  run for copies. No record yet in the state: no input replay. A busy mod lock skips that frame's replay.
- Bandwidth: one 20-byte record a frame per player in a stream state (the channel's packets hold 31). Cost on the copy:
  one queue step and, for `"buttons"`, one `input` dispatch a frame.

- **Code:** `bh_mod.h` (`ScriptStateDecl::stream`), `bh_character_api.h` (the option, Lua and WASM; the stream table
  `CharStream`, the local held table, `char_stream_push` / `char_stream_pop`; `api_stream`, `api_streamed`,
  `wapi_char_stream`, `wapi_char_streamed`), `bh_character.h` (`kStreamTag`, `char_stream_send` from `char_state`'s
  owner update, `char_stream_check`, `char_input_replay`, `char_stream_frame`), `charhost.h` (`charhost_stream_record`;
  the copy's update thunk takes the frame record first; the reset at the copy's enter), `features.h` (the spawn-event
  hook's dispatch; `behaviour_input` hands over the held buttons), `bh_lua.h` / `bh_wasm.h` / `bh_store_api.h` /
  `bh_game_api.h` (a `replay` flag: `hod.is_replay()` and the replay refusals also hold during an input replay),
  `bh_api.h` (both tables), `tools/hodlib/wasmcheck.py`, `tools/hodlib/hod_names.json`.
- **Tests (offline):** `test_charhost` `test_stream` (24 checks): the owner sends nothing before the first
  `hod.stream`, then one record a frame (1002..1006, slot | mode, the tag, sequence + 1); `"buttons"` sends the held
  buttons each frame and `hod.streamed` gives their edges on the owner, `hod.stream` refused there; a second update in
  the same engine frame sends nothing. On a copy: nil and `hod.stream` refused before a record; one record a frame,
  the oldest first; a quiet frame keeps the word; a duplicate and a late record dropped, a gap skipped; a burst of 6
  caught up to the newest 2; a forged mode, another mod's tag and another slot's record never reach the state; in the
  buttons state `input` runs as a replay before the update (32/32/0, held on 32/0/0, let go 0/0/32, quiet 0/0/0); the
  copy sends no stream record.
- **Game check owed** (`C-online-remote-mirror-stream`, two instances, folded into an autoplay run): a host character
  mod with a `"stream"` state whose owner calls `hod.stream(p, frame counter)` every update and a `"buttons"` state;
  the copy logs `hod.streamed(p)` each update and its `input` replays: the stream values arrive one per frame in
  order (few gaps, none reordered), the buttons copy's input replays log the owner's presses, and the owner's own
  input is unchanged.

# v0.69: `hod.mastery`, the mastery points this machine's save holds (2026-12-11; user request: "add the mastery read for scripts and Game-sense"; `T-api-mastery-read`; Opus; built, not game-checked)

**Why.** Scripts could award mastery (`hod.add_mastery`) and see each award (`mastery` event), but never read the
points: `work/simon_whip_1206/whip_tier_names.lua` had to estimate a sub-weapon's level from throws and counted awards
(a low estimate until the next throw). Game-sense kits could not check the points either.

- **What the game keeps [code + docs, SAVE_NUMBER_KEYED_FIELDS.md]:** 16 characters x 50 u32 words at the save model
  (game object 82933588 + 0x1018) + 0x98E x 4 (= save + 0x2638): character id c's word n at + (c - 1) x 200 + 4 x n,
  capped at 99999. The award 8245D008 turns (kind, index) into an item id and, through 823C8BE8 (id minus the kind's
  base) with the character's id (vt+576 = vtable entry 144, the id `p.character` reads), into word n = the skill's
  index within its item kind. Sub-weapons, glyphs, spirits and beasts share a character's 50 words (each character
  uses one of those kinds). Only the award writes them; they persist across stages and saves. `behaviour_mastery`
  (v0.7 gaps 2) and nathan.h E11 read the same words.
- **`hod.mastery(who, kind, index) -> points | nil`:** `who` is this machine's player (its character id) or a
  character number 1..16 (no player needed: the menus before a stage, as `hod.saved_equip`); `kind` a cast kind the
  game's mastery counts (`subweapon`, `glyph`, `spirit`, `beast`, or 2, 6, 7, 8; another raises, as `add_mastery`);
  `index` a whole number 0..65535 (else raises). nil: a remote player (its save is on its own machine), an unreadable
  or out-of-range character id, index 50 or more (no save word), or no game object yet. A plain read, any time, cost
  as `hod.owned`. It reads what the save model holds now: an award queued by `add_mastery` shows after the player's
  drain. The `kind` is checked but does not pick the word (the index does).
  WASM `mastery(p, character, kind, index) -> i32`: p a player handle (character ignored), or p 0 and character
  1..16; -1 nil; a kind without mastery, an index outside 0..65535, or p 0 with a bad character traps.
- **Not done:** another machine's player (its points never reach this one: PAMA sends no mastery); the level the
  game derives from the points (823CA6D8's thresholds 16, 64, 256, 1024, 4096, 16384, 32768, 99999 per skill kind
  table; scripts apply them, as `whip_tier_names.lua`).
- **Game-sense:** `read save` holds `"mastery": {character: [50 points]}` (characters with any point); the kit
  expression helper `mastery(save, char, index)` gives one word (0 for a character with none, None when the read had no
  mastery words); `hodsense.py save` lists them and `save --diff` shows each change (`hs_save.py`).
- **Code:** `bh_game.h` (`GameBridge::saved_mastery`), `features.h` (`behaviour_game_saved_mastery`, beside
  `behaviour_game_saved_equip`), `bh_strike.h` (`mastery_now`, `api_mastery`, `wapi_mastery`), `bh_api.h` (both
  tables), `tools/hodlib/wasmcheck.py`, `tools/hodlib/hod_names.json`; `tools/hodsense/hs_save.py`, `hs_run.py`.
- **Tests (offline):** `test_bh_game` `test_mastery_lua` / `test_mastery_wasm` (own player by its character id,
  character numbers 10 and 16, index 49; nil / -1 for index 50 and a remote player; bad kind, index and character
  raise or trap; nil without the bridge read); `hodsense.py save --selftest` (snapshot, show, diff, a short block)
  and the run selftest's `mastery` helper.
- **Game check owed** (`C-api-mastery-read`; custom test level, folded into a Game-sense autoplay run): a Lua mod logs
  `hod.mastery(p, "subweapon", i)` and `hod.mastery(<character>, "subweapon", i)` for Simon's sub-weapon at the start
  and after a few throws or `hod.add_mastery` awards; each equals the save word Game-sense reads
  (`mastery(save, 10, i)`) and rises by the `mastery` event's points. Plus the proxy boot check.

# v0.70: script hot reload (2026-12-12; user pick from the feature brainstorm, item 11: "edit a Lua mod while the game runs and see the change without restarting"; `T-api-hot-reload`; Opus; built, not game-checked)

**Why.** Reload exists since follow-up B part 5 (the "Reload without restarting" block in "Modder tools, as built",
`bh_reload.h`): the Mod log dialog's Reload writes the mod's scripts and data again and the engine swaps them in. Three
gaps kept it from being a hot-reload loop: a reload whose new scripts fail (a typo, an error in the top level) turned
the mod **off** until the next start; every reload lost all script globals; and a reload needed a click in the Mod
Loader after each save. This part closes them. Where it differs from part 5 or v0.20 F / v0.21 F, this part wins.

- **Trigger (unchanged path, one new caller).** The request still goes through the Mod Loader
  (`POST /api/hodmods/reload {id}`: the mod's `.hodmod` as it is now, scripts and data written again into
  `HOD_FEATURE_DATA\behaviour\<id>\`, a line in `behaviour\reload.txt`), so the start's options, rows and recipe
  outputs stay the Mod Loader's work and nothing new talks to the proxy. New caller: **`hodtools reload <mod id>`**
  (`tools/hodlib/hotreload.py`): asks the running Mod Loader (`--port`, default 8780) for one Reload and prints the
  engine's answer line from the live log (`/api/proxylog`). **`--watch PATH...`** keeps going: it looks at the files
  under each path every 0.5 s (size and write time; `.lua`, `.wasm`, `.json`, `.bin`, `.hodmod`) and asks for a Reload
  0.5 s after the last change, at most once a second. A file watch inside the proxy was not chosen: the proxy only sees
  the copies the Mod Loader writes, never the mod maker's sources, and a watch thread in the game process is risk for
  no gain. **Off for normal players:** the engine takes a request only for a mod whose Debug option is on (unchanged),
  and `hodtools reload` is a command-line dev tool; nothing watches anything unless a mod maker runs `--watch`.
- **Safe point (unchanged).** A request runs at the next stage start (the stage task's thread, before the store event
  and `stage_start`'s handlers) or, for `reload: "now"` mods, at the next global frame (the frame's worker under
  `g_global_lk`, no mod lock held: `ts()->held_mod` is checked and a reload never starts inside any mod's entry). The
  mod's own lock is held for the whole swap, so none of its handlers, timers or hooks runs meanwhile; a busy lock
  waits (100 ms at a stage start, then the next stage start; "now": the next frame). Never inside a handler.
  **A live loop needs `reload: "now"`:** a mod with the default `"stage"` changes at the next stage start only (a
  stage clear, a death or a chapter restart), so `--watch` shows nothing until then. `"now"` is refused (and falls back
  to the next stage start, said in the answer line) for a mod with base-module motions or host characters' state
  hooks. `hodtools reload` prints the mode the Mod Loader answered and the engine's line, fallback included. A "now"
  reload's pre-check and `on_unload` run on the frame's worker: a long `on_unload` (at most 200 ms) is a hitch.
- **What survives.** Unchanged: the mod's record (`Mod`, `LoadedMod`), its added rows, item rows, host seats,
  enemies, motion lines, sprites (textures included: their sprite ids were made at the start), the store in memory
  with every saved value (the new scripts get `store("loaded")` again), and every player, enemy and object in the game
  (the reload touches only the mod's own runtimes). **What the mod had applied to them does not survive** (next
  point: its modifiers, claims and handles go): a `"stage"` reload is followed by `stage_start` (and the stage's own events),
  so the new scripts apply them again as at any stage start; a `"now"` reload gets no events again, so the new
  scripts re-apply what they need from their top level or `on_reload` (`hod.players()` lists the players; handles from
  the old version are gone, and `on_unload` cannot carry them). That is the `"now"` contract of part 5 ("mods with no
  stage-scoped state"), unchanged. Script globals start again from the new top level, **unless the
  mod carries them over**:
  - **`on_unload()`** (optional global function of the *old* scripts): called once, before anything is torn down, at
    the load budgets (2,000,000 instructions, 200 ms CPU). Its one result is the state to carry: nil, booleans,
    numbers, strings and tables of those (nested, keys strings, numbers or booleans; at most 32 deep, 65,536 entries
    and 1 MB; metatables are not copied; a table met twice on one path is a cycle). A function, userdata or thread
    inside, a cycle or a cap: one line `reload <n>: on_unload: ...: old_state is nil`, and the reload goes on. An error
    or a budget stop inside `on_unload` is handled the same way (old_state nil; the reload goes on).
  - **`on_reload(old_state)`** (optional global function of the *new* scripts): called once after the new top level
    and `hod_init`, before the mod is on again, with a copy of what `on_unload` returned (nil when the old scripts had
    no `on_unload`, or it failed). Same budgets. An error in it fails the reload like an error in the top level (next
    point). It runs only on a reload, never at a start, so `if not state then ... end` patterns are not needed.
  - **WASM:** reloads by the same rules, but carries no state: a module's state is its linear memory, and carrying
    it needs an agreed byte format and an allocation in the new module that the ABI doesn't have (`hod_on_unload` /
    `hod_on_reload` exports would be the shape if a mod maker asks). A WASM mod keeps what must survive in its store
    (with `debug_store` while testing).
- **Leftovers (torn down, unchanged list, checked at 100 reloads).** Under the lock, before the new scripts load:
  every registered handler (the old Lua state and WASM runtimes are closed in place: their handler lists empty, the
  structs freed 3 s later, `Grave`), the fail-closed undo's part (stat and rule modifiers, claims, held rules), queued
  deferred actions, timers, handles, draws (this frame's and the debug draws), live sound cues (stopped at the next
  player update), menu rows and texts, weapon clips, anchors, hurtboxes, input masks, solid cells, `hod.shared` values,
  data and binary files, log caps and debug counters. What the new scripts make is theirs. Not torn down: textures and
  sprites (ids made at the start, part of the record).
- **Errors: the old version keeps running.** Two layers:
  1. **Pre-check, nothing touched.** Before the lock is taken, every new Lua script is compiled (parsed, not run, in a
     throwaway state), every JSON data file parsed, and every WASM module checked (`wasm_precheck` and wasm3's parse).
     A failure is a refusal: `reload <n>: refused: <file>: <error> (the running scripts stay)`; the old scripts never
     stopped. This catches typos, bad JSON and broken modules: most failed reloads.
  2. **Roll back.** A failure while the new version starts (an error or a budget stop in the top level, `hod_init`
     or `on_reload`; a game hook the start didn't install; a module that doesn't load) undoes what the new version
     made (its store changes too: each attempt runs inside one store transaction, v0.22 D, kept only when the
     version starts) and loads the **last good version** again from memory: the engine keeps, for each Debug mod, a copy of the
     scripts and JSON data of the last version that loaded (at the start, then after each reload that worked). The
     rolled-back version starts like a reload (top level, `hod_init`, then `on_reload(old_state)` with the same carried
     state) and the line is `reload <n>: failed: <why>: the last good version runs again`. Binary files and `.wasm.map`
     files are not kept (binary data is read as it is and cannot fail to parse; a rolled-back WASM module has no
     `file:line` in its tracebacks until the next reload). Only if the last good version fails too (it should not: it
     loaded before) is the mod off until it reloads again or a new start, as before.
  The copy is kept only for Debug mods (the only ones a reload takes) and only for scripts and data (at most the
  mod's 4 MB of data plus its scripts), outside the mod's 16 MB count.
  **On screen:** the result shows for 5 s on the engine's stop-overlay line (the bottom-left yellow line of
  `T-api-stop-overlay`, debug mode only): `<mod>: reload <n> done`, `... refused: <why>` or `... failed, old version
  runs: <why>`. The full line is in the log and the Mod log dialog, as before. A runtime error in a handler *after* a
  reload that worked is a normal stop (the existing rules: the stop overlay, `hod.last_stop`); the reload doesn't
  undo itself then.
- **Online: never.** Unchanged and checked on every machine: a request is refused while this machine plays online
  (`g_net_role` set, host or client): `reload <n>: refused: not while playing online (the running scripts stay)`.
  So a client that asks for a reload changes nothing and cannot desync a peer; the same holds for the host. Reload is
  offline (solo) only.
- **Code:** `bh_reload.h` (pre-check, carry, rollback, the note), `bh_loader.h` (`load_runtimes` reads through the
  last-good copy: `SrcSnap`, `src_read`), `bh_lua.h` (`lm_fail_closed` says "the reload is undone" while reloading),
  `tools/hodlib/hotreload.py`, `tools/hodtools.py` (`reload`).
- **Tests (offline):** `test_bh_events` `test_reload` (extended) and `test_hot_reload`: a change shows; a syntax error
  and bad JSON are refused with the old version running and its globals kept; a top-level error, an `on_reload` error
  and a new-hook need roll back to the last good version (on, old code, carried state); `on_unload` / `on_reload`
  carry nested tables, refuse functions and cycles; 100 reloads leave the handler count, timers, the mod's handles and
  memory count, and the graves bounded; the store's values and pointer unchanged; online refused. `hodtools reload`
  self-test (`py -3 -I tools/hodlib/hotreload.py --selftest`: request, answer, watch debounce against a fake Mod
  Loader).
- **Game check owed** (`C-api-hot-reload`; custom test level, folded into a Game-sense autoplay run): a Debug Lua mod
  that draws a counter; while the stage runs, `hodtools reload` with a changed colour (it shows), a syntax error (the
  old one keeps drawing, the overlay line shows), a top-level error (rolled back), and an `on_unload` / `on_reload`
  pair keeping the counter. Plus the proxy boot check before any release.
- **Review (one Sonnet round, 3 majors, applied above):** a "now" reload's lost modifiers and handles (the contract
  stated), store writes of a failed version (the transaction), and the live loop needing `"now"` (stated; the tool
  prints the mode).

# v0.71: the script debug panel, and `hod.watch` (2026-12-12; user request: "an in-game overlay showing a script's variables and events live, building on the existing AI overlay"; `T-api-debug-panel`; Reserve 273, Opus; built, not game-checked)

**Why.** A script author sees a script's state only through `hod.log` lines read after the run, or through
`hod.debug.watch` / `hod.debug.text` draws the script must make itself (and which stop when the script errors or is
turned off, the moment they matter most). `hod.debug.stats` counts each handler's cost but nothing shows it while
playing. The panel is the engine's own screen-space text block that shows one debug-mode mod at a time, live, whatever
state the script is in.

- **Who gets it (a dev option, off for normal players):** only mods whose Debug switch is on in the Mod Loader
  (behaviour.txt `debug 1`, spec v0.20; the switch is off by default and a normal player never turns it on). No Debug
  mod in this start: no panel and no key read. No new Mod Loader option: the per-mod Debug switch is the option (the
  panel needs no art: the proxy draws it with its own font, see Drawing).
- **Opening it:** a keyboard key while the game's window is in front, **CTRL + INSERT** (the recomp uses F2, F3, F4,
  F6, F7, F11 and the console key; the hitbox overlay's defaults are F1, F5, F8, F9 and END; F10 is the Windows menu
  key and F12 Steam's screenshot key), or on the pad **both stick clicks held together for 1 s** on one pad (every
  face button, bumper, trigger and BACK / START already acts in a stage; BACK opens the chat wheel on press). Known
  side effects of the pad hold: the right stick click's press steps the camera zoom once (press it to step on; kept
  on purpose, 2026-12-12: the game zooms on the press, before a hold can be told apart, and the panel reads at any zoom
  since B-api-screen-text-zoom),
  and a hitbox overlay set to its optional pad hold (`start = "*_pad"`, the left stick click held 1 s) toggles too.
  Each open steps: closed → the first Debug mod (load order) → the next → ... → closed. The engine reads the keys
  itself once per global frame (their held state with `GetAsyncKeyState`'s high bit, its own last state for the edge:
  it never takes `hod.key`'s tap bit, so a script polling the same keys can't steal the press), only while some mod of
  the start is in debug mode. The pad: each pad this copy reads (`padmap::reads`), both bits on the same pad.
- **What it shows** (the selected mod; at most 24 lines of at most 50 characters), in this order, so the parts that
  matter most come first if anything is cut:
  1. header: `<mod id> [lua|wasm|lua+wasm] <n>/<of> cpu <ms> ms on|OFF` (the mod's handlers' CPU in the last complete
     global frame, summed; OFF: the mod was turned off this start);
  2. the newest 6 lines of the mod's **log ring** (below), oldest first: `t=<frame> <text>`; errors red, stops and
     turn-offs yellow, reload lines cyan, other engine lines white;
  3. the newest 4 entries of its **event ring**, oldest first: `t=<frame> <event> x<n>`, grey;
  4. up to 5 handlers, costliest in the last complete frame first: `<event>[#n] <ms> ms max <ms> x<calls>` (the
     frame's sum of that handler's entries, its max single entry this start, its calls that frame). The numbers are
     `hod.debug.stats`' rows (`bh_dbgstats.h`, counted for every outermost entry, debug or not) plus a per-row
     per-frame sum;
  5. up to 8 watches, `name: value`, in the order first watched, from `hod.watch` and `hod.debug.watch` (below); a
     value not set in the last 60 frames shows dimmed.
  The debug font has no lower case: everything shows in capitals (the log keeps the real text).
- **The two rings** (per mod, kept for the start, each with its own small lock: pushes come from the mod's entries,
  from the pure-function pool and from paths outside the mod's lock, such as "its lock was busy"):
  - **log ring, 16 lines of 56 characters, debug mode only, always (panel open or not):** every engine line about the
    mod (`mod_log`: limits, "its lock was busy", reload results) and every line the engine must log
    (`mod_log_must`: a Lua error with its position, a WASM trap, a CPU time guard stop, "turned off for the rest of
    this start: ..."), cut to 56 characters (the full line is in the log). Kind by the text: "reload" first → reload,
    "stopped", "turned off" or "CPU time guard" → stop, "error", "trap" or a script position → error, else info. So
    the panel opened after an error still shows it, and events never push errors out. The hot reload's result lines
    (spec v0.70) arrive through `mod_log` / `mod_log_must` like any other: no call from the reload code is needed.
  - **event ring, 16 entries, only while the panel shows that mod:** each outermost handler entry's label (the
    event's name, "timer", "hod_init", ...) as `dstats_entry` records it; an entry with the same label as the newest
    one adds to its count instead (`update x120`).
- **`hod.watch(name, value) -> bool`:** keep `value` as the panel's row `name` for this mod (no draw). `name` a string
  of 1-23 bytes, else an error (rows shared with `hod.debug.watch`: 32 names a mod, in the order first watched; a
  33rd logs the limit once and returns false); `value` formatted as `hod.log` formats it (a number "%.6g" or an
  integer, a string, true, false, nil, `<table>`; no metamethod), cut to 48 characters. Any handler may call it
  (unlike `hod.debug.watch`, which draws and so needs a player's update). Returns true when kept; false (and no work
  past the name check) when the mod is not in debug mode or the panel is not showing this mod, so a script may call
  it every frame and ship with it. Cost: 8 instructions, plus 4 a character when kept. `hod.debug.watch` keeps its
  value in the same row too (it still draws its own column). WASM `watch(name ptr, len, text ptr, len) -> i32` (the
  script formats the text; 1 kept, 0 not; a name outside 1-23 bytes or a text over 4 KB traps first, then 0 when not
  shown).
- **Read-only browsing of globals: not built.** A Lua state's globals are a table walk that allocates and runs inside
  the mod's lock every frame the panel is open, values have no stable order or size, and a WASM module has no named
  globals at all (its state is linear memory): a costly Lua-only feature that would show mostly noise. `hod.watch`
  lets the script name the few values that matter, for both runtimes, at a fixed small cost.
- **Drawing (the proxy's own overlay layer, since B-api-screen-text-zoom, 2026-12-12):** the panel is not drawn with
  game sprites. Once a global frame, at the end of a player's update (the first player index to publish in that
  frame), the engine formats the panel from the selected mod's data (its records under a try of its lock, the rings
  under their own locks; a busy lock keeps last frame's panel) into a snapshot; it is shown while that mod is off too.
  The proxy (dxgi.dll) wraps `CreateDXGIFactory*`, patches the factory's swap chain calls and the D3D12 swap chain's
  `Present` / `Present1` (vtables in dxgi.dll's memory, never the exe), and just before each Present copies the panel
  into the back buffer on the swap chain's own queue (`ovl_d3d12.h`: a CPU image in an upload buffer, one
  `CopyTextureRegion`; no shaders). So it never goes through the game's zoomed sprite route, whose sampling dropped
  rows of the letters at zoom != 1 and at back buffers that are not 720 high ("LUA" read "LUN"). **Scale:** a whole
  number from the back buffer's real size, `max(1, min(round(h / 540), round(w / 960)))`: 720 high 1, 1080 2, 1440 3,
  2160 4; every letter pixel is a solid s x s square. Font: its own copy of the debug-font art's 5x7 letters
  (`ovl_raster.h`, the in-world labels' font the user accepted, 2026-12-08; lower case drawn as upper case), 6 px a
  letter, 10 px a line (times s), on an opaque near-black backing (0x101010: a copy can't blend). Place: top right,
  8 px (times s) from the right edge, from y = 64 / 720 of the height, the box's left part cut on a buffer too narrow.
  It stays still while the view scrolls or zooms (it is not in the world). No publish for 1 s (out of a stage, the
  game paused): not drawn. Back buffer formats: R8G8B8A8, B8G8R8A8 / X8 (UNORM or sRGB) and R10G10B10A2; another one
  (an HDR FP16 buffer): the panel is not shown and the proxy log says so once. The layer is on only when the start
  has behaviour mods (HOD_BEHAVIOUR set); `HOD_OVERLAY=0` turns it off. Its log lines: `overlay: on (...)`, `overlay:
  a D3D12 swap chain hooked (...)`. Cost with the panel closed: one call and one relaxed load per Present.
  It covers whatever the game drew there, including a Debug mod's fourth `hod.debug.watch` column (load order 4,
  8, ...).
- **Cost when closed:** a start with no Debug mod: one relaxed atomic load per global frame. With a Debug mod and the
  panel closed: the key read once a frame (two `GetAsyncKeyState`, one `XInputGetState` per read pad), and the
  log-ring push of an engine line about a Debug mod (rare). For every mod, Debug or not: a frame-number compare and an
  add in `dstats_entry` (the per-frame sum, beside the counters it already keeps), and one relaxed load (the event
  ring's flag). `hod.watch` returns false after its name check. No formatting, no mod lock, no draw.
- **Local only:** the panel, its rings and the watches never leave this machine (nothing is sent, nothing is read from
  a peer); online, each copy shows its own mods' panel with its own numbers.
- **Not done:** the hitbox overlay's bold outlined font (p_dbg01) for the panel (it is the overlay mod's own sprite,
  not the engine's debug art; the 5x7 font on a backing is used instead); a panel for mods without the Debug switch;
  choosing the keys in the Mod Loader.
- **Code:** `bh_panel.h` (new: the key step, the format, the engine lists, `hod.watch`), `bh_dbgstats.h` (the rings,
  the per-frame sum, the event hook, the watch values), `bh_mod.h` (`mod_log` / `mod_log_must` → the log ring),
  `bh_debugdraw.h` (`hod.debug.watch` keeps its value), `bh_events.h` (the key step at the global frame, the publish,
  the owner draw), `bh_api.h` (both tables), `tools/hodlib/wasmcheck.py`, `tools/hodlib/hod_names.json`.
- **Tests (offline, harness `test_bh_panel`):** `hod.watch` kept / refused (not debug, panel on another mod), rows
  shared with `hod.debug.watch`, the 33rd name, the name errors; WASM `watch` the same and its traps; the log ring (an
  error line, a time stop, kinds, 16-line wrap; events never evict it) and the event ring (coalescing, wrap, nothing
  while closed); the per-frame CPU sum; the key step (closed → Debug mods → closed, non-debug mods skipped, a held key
  steps once, the pad hold after 60 frames on one pad); the formatted lines; the queued draws (screen space, the
  letter cap, the backing, none without art, one owner); zero cost when closed (no ring entry, no format, no draw,
  watch false).
- **Game check owed** (`C-api-debug-panel`; custom test level, a Debug Lua mod and a Debug WASM mod, folded into a
  Game-sense autoplay run when testing opens again): CTRL+INSERT and the pad hold open, step and close the panel; it
  shows the handlers' CPU, `hod.watch` values changing live, the event ring, and a deliberate error (a Lua error after
  a few seconds) in red after the mod is off; the panel stays still while the view scrolls (the user's look); what the
  pad hold does in play besides. Plus the proxy boot check.

---

# v0.72: `hod.enemy_fill`, a flat-colour silhouette for any enemy (2026-12-13; 0.10.0 item C, Reserve 365)

From static RE of the Wrexxial generated code (`external/Harmony-of-Despair/generated/default`); not game-tested.

- **Engine facts.** The sprite draw `823D2648` (r3 the sprite, r8 the vertex colour 0xRRGGBBAA) reuses its cached
  packet (+160) while byte +164 is 0, but always ends in `823D1938(sprite, packet)`, which reads the u16 at sprite +92
  and stores that pixel shader into the packet (+76) at every draw: so a +92 changed for one draw takes effect even
  with a cached packet. Shaders (the design's RE): 0 default, 1 grayscale (the stone look), 2 negaposi, **3 constant
  colour** (the texture's alpha in the vertex colour: the heal / poison / curse flashes' 8222C8F8 / 8222D398 set +92 =
  3), 4 addspot, 5 optcam, 6 mask, 7 edge. An enemy's drawn parts are the two part vectors at enemy +264/+268 and
  +248/+252 (begin / end of part pointers); part +4 is its sprite (`8225C4A0`, the parts' vt+148, writes the shader at
  *(part +4) +92). Not checked here: that 3 is the constant-colour shader (no shader names in the repo; the design's
  RE is trusted).
- **Lua:** `hod.enemy_fill(e, colour, seconds) -> boolean`. e any enemy handle (`hod.nearest_enemy`,
  `hod.enemy_boxes`, events), colour an integer 0x000000-0xFFFFFF, seconds 0-3600 (the PC's clock, as strikes'; it
  runs on while the game is paused). colour nil, or 0 seconds: removed (true). The latest call for an enemy wins, from
  any mod. false: a stale enemy, or the mod already has 64 live fills (256 for all mods; the limit logged once per
  start). Errors: e not an enemy, colour not an integer in range, seconds missing or outside 0-3600.
  **WASM:** `enemy_fill(i32 enemy, i32 colour, f64 seconds) -> i32` 1 / 0 (colour < 0 removes; colour above 0xFFFFFF,
  seconds outside 0-3600 or a non-enemy handle trap).
- **Decisions.** Draw-only and this machine only: nothing in the game's state changes, nothing is sent (a mod that
  wants every machine to show it sends a `net:` message and calls `enemy_fill` there). A fill ends when its time is
  used, the enemy goes (its handle's generation), the stage starts or ends, the mod goes off, or its record is freed
  or reloaded. The game's alpha is kept (r8's low byte), so fades and the stone look's fade still fade. Shaders 5-7
  (not a body look) are left alone. A stoned enemy (shader 1) is filled too: the fill wins for its draws.
- **How (features.h).** At each local player's update (after the game's), `behaviour_fill_gather` lists every live
  fill's enemy parts' sprites (both vectors, at most 64 parts an enemy, 1024 sprites) sorted by address. The
  `823D2648` hook (installed at boot only when a mod's Lua source names `enemy_fill` or its WASM imports it: the
  game's hottest function) looks the sprite up (one relaxed load when no fill is live, else a binary search under a
  shared lock) and, for a hit, writes +92 = 3 and r8 = colour << 8 | the game's alpha, calls the game's draw, and puts
  +92 back. Nothing lasting is written.
- **Death pieces (B-api-enemy-fill-death, 2026-12-13, Reserve 475; static RE, game check owed).** GTC 12 saw a filled
  Skeleton (`ya_skl`) draw its death collapse in its normal colours (fill_stone run 19:56, LOOK FAIL). Cause: the
  enemy and its handle live on through the death (the handle goes only at the object's destroy, about 1.5 s later),
  but its death is drawn by another draw function. Its death start (vt+0x88 `8236DA80`) hides its body (+264 [0])
  and shows its death sprite (+248 [0]); state 5 then moves each **cell** of that sprite's frame apart and fades it
  (per-cell alpha through `82247F68`; the part's vt+0xA8 `8225C5C0` is the frame's cell count). The death start sets
  enemy +0x24C = 1 (`8236E0EC`), so the base enemy draw `82241BA0` (the Skeleton's vt+0x24 `82316718`) skips the
  parts' vt+0xC draws and calls the class's vt+0xA8 `822483F8`, a per-cell loop over the +248 parts that draws each
  cell through the part's vt+0x18 `8225BD48` (`82248648`) -> **`823D5008`**, the one-cell draw (r3
  sprite, r5 cell, r10 the vertex colour), never through `823D2648`. The animated part class's cell draws (vt+0xD4
  `8225CA18` -> `823D5A80` -> `823D5008`; vt+0xD8 `8225CB20` -> `823D6208` -> **`823D5BE8`**) end the same way. Both
  read +92 and end in `823D1938` as `823D2648` does. Fix: the same fill on those two (hooks "sprite cell draw (enemy_fill)"
  and "sprite cell draw 2 (enemy_fill)", installed with the frame draw's fill condition), the colour in r10 instead of
  r8. The death sprite is in the gathered set already (+248 vector), and each cell's own alpha is kept, so the
  pieces fly apart as a green silhouette that fades. What the death spawns as its own objects (the flames, the score
  number) is not the enemy and draws normally.
- **Limits.** A sprite freed and its address reused by another object within the same frame could draw filled for
  that frame (the set is a frame old). A part sprite past the 64th of an enemy is not filled. A part's vt+0x14 draw
  (`8225BC58` -> `823D46C8`, the colour from the caller's stack) is not hooked: an enemy drawn only that way is not
  filled (none seen so far).
- **Code:** `bh_fill.h` (new), `bh_api.h` (both tables, the WASM flag), `bh_loader.h` (the source flag, a freed mod's
  fills), `bh_reload.h` (WantSnap, a reloaded mod's fills), `bh_events.h` (the stage clears), `features.h`
  (`behaviour_fill_gather`, `behaviour_fill_of`, `behaviour_fill_draw`, `behaviour_draw_when`; since
  B-api-enemy-fill-death `behaviour_fill_cell_draw`, `behaviour_fill_cell_when`, `hubmasks.h`), `tools/hodlib/wasmcheck.py`,
  `tools/hodlib/hod_names.json`.
- **Tests (offline, harness `test_bh_castfire`):** set, the latest call's colour and time, every argument error, a
  player refused, nil / 0 s removal, the 64-per-mod limit and its log line, a filled enemy's colour still changes at
  the limit, a mod off, the stage's end, a stale enemy (false), a gone enemy dropped at the gather, a freed mod; the
  boot flag from Lua source and from a WASM import; WASM set / remove / traps (`wasm_test/fillstone.c`).
- **Game check owed** (`C-api-enemy-fill`; custom test level with two penned melee enemies, a Lua mod, folded into a
  Game-sense autoplay run): see v0.73's list. Plus the proxy boot check.

---

# v0.73: `hod.strike{..., status_seconds = s}`, a timed enemy stone (2026-12-13; 0.10.0 item D, Reserve 365)

From static RE of the Wrexxial generated code; not game-tested.

- **Engine facts.** The game never ends an enemy's stone by itself; it lasts until death. The take is in `82246DF0`
  (the enemy's damage, on the attacker's machine): with the attack's bit 0x8000 (kept by `82227B70` per the enemy's
  table, so stone-immune enemies and bosses refuse) and +544 == 0, it writes vy +176 = 0, +544 = 1, +560 |= 4 (the
  online send mask), then each +264-vector part whose vt+36 answers true gets +76 = 0 and vt+148(part, 1); each
  +248-vector part vt+148(part, 1). While +544 is set the base update `82241300` does nothing (no think, no gravity,
  pending online damage +576 not applied). Online, the receiver's `8224B5F0` ORs the bits into +580 and its own
  `82241300` stones its copy (bit 4, if +466 == 0 and +544 == 0). The stone ends only at the constructor, the kills
  and the cure-all `82257160`, whose stone part is: +544 = 0; each +264-vector part whose vt+36 is true: +76 = 1 and
  vt+148(part, 0); each +248-vector part whose vt+36 is true: vt+148(part, 0) (it then also clears poison
  +524/+528/+532, curse +536/+540 and the +548 effect). **Correction to the design:** it read the second loop as
  ungated; `sub_82257160` gates it by vt+36 too.
- **Lua:** a new `hod.strike` field `status_seconds` (0.1-3600). Only with `elements` carrying stone
  (`hod.elements.stone`); else an error, as are an ally strike, a value outside 0.1-3600 or not a number. Without it:
  the game's stone, unchanged. **WASM:** a new import `strike_ex(p, x, y, hw, hh, power, elements, repeat, key, life,
  regions, f64 status_seconds) -> i32` (`strike`'s arguments plus the field; 0 = none; `strike`'s own signature is
  kept for the mods built against it). A status outside 0 / 0.1-3600 or without the stone bit traps.
- **Decisions.** The proxy watches the take around `82246DF0` (`behaviour_enemy_hp`: +544 before and after the
  game's call, with or without an HP change): +544 went 0 -> 1 and the hit's collider is a mod's strike (its tag) with
  `status_seconds` (its mod on): a timer {enemy, its handle, net id, end, mod}. A timed strike that hits an enemy its
  timer already holds (still stoned) extends it to the later end; an enemy stoned some other way (a game weapon, a
  strike without the field) is left alone. At each local player's update the due timers end their stone with the
  stone part of `82257160` copied (the game's own vt+36 / vt+148 through the game's calls; poison, curse and the +548
  effect are not touched). A timer goes without ending anything when its enemy is gone (another object at its
  handle), dying (+466), no longer stoned (a cure, a kill), its mod is off, or the stage changed. At most 128 timers;
  a later take past that keeps the game's stone (logged once).
- **Online.** Every machine holds its own copy, stoned by the attacker's send mask, and no "stone ended" message
  exists. So the attacker's proxy sends a record {net id (+552), tenths of a second} on the spawn-event channel the
  enemy position records use (kind 11 / sub 1, r9 = 0, r10 = `0x0E04`: not the enemy record's 0x0E01, the stream's
  0x0E02 or the wide maps hint's 0x0E03; no mod message's or held record's), at most 4 per local player update, a
  queue of 64. Each receiver (`behaviour_cast`, from a remote copy only) arms a timer for that net id: it waits up to 3
  s for its own copy to be stoned (found in the entity table by net id), then ends it when due; a later record extends
  it. Offline nothing is sent. Net ids past 4095 are not sent (the attacker's own copy still ends).
- **Limits.** The PC's clock (time runs on while paused offline; online the game does not pause). A machine whose
  proxy is older than this keeps its copy stoned (until death). A game weapon's stone that lands in the same window on
  a receiver's copy is ended with the timed one. Each machine ends its copy on its own clock, so the ends may differ
  by the record's travel time. The end's writes run on the player update's thread beside the enemies' updates, as the
  boss rules' +544 writes do.
- **Code:** `bh_strike.h` (the field, `strike_ex`, `strike_status_of`), `bh_api.h` (the WASM table and flag),
  `enemystone.h` (new, game-free: the timers, the record, the send queue, the tick's decisions), `features.h`
  (`behaviour_stone_take`, `behaviour_stone_end`, `behaviour_stone_tick`, the take in `behaviour_enemy_hp`, the
  receive in `behaviour_cast`), `tools/hodlib/wasmcheck.py`.
- **Tests (offline):** harness `test_bh_castfire`: every field error, a made strike's status read back from its tag
  (2.5 s and its mod), a stale tag and a mod off give none, a plain stone strike has none; WASM `strike_ex` with 2.5 s,
  with 0, and its trap. `test_enemysync` (`enemystone.h`): the record's packing and refusals, arm / extend (never
  shorter) / end when due, every drop (dying, cured, another object, mod off, stage), a failed end tried again, a
  receiver's wait for its copy and its timeout, records extending, the send queue (one per net id, cap, other stages
  dropped) and the full table.
- **Game checks owed** (`C-api-enemy-fill`, `C-api-strike-status-seconds`; one custom test level with two penned
  melee-only enemies and a Lua mod, folded into a Game-sense autoplay run; a second instance for the online part):
  1. `hod.enemy_fill(e, 0xFF0000, 3)` on one enemy: it draws as a red silhouette that keeps its animation and shape;
     the other enemy draws normally; after 3 s it draws normally again (shots at 100%).
  2. The fill on an enemy in its hurt flash and while fading out at death: the alpha still fades.
  3. A fill colour change mid-way (a second call) and `hod.enemy_fill(e, nil)`: the colour changes / goes at once.
  4. `hod.strike{..., elements = hod.elements.stone, status_seconds = 2}` on a stone-able enemy: it turns grey and
     stops (memory: +544 = 1); after about 2 s it moves again with its normal colours (+544 = 0, its parts' sprites
     +92 = 0), and takes damage again.
  5. A second timed strike 1 s into the stone extends it (ends about 2 s after the second hit, not the first).
  6. The same strike without `status_seconds`: the enemy stays stone (the game's way) past 5 s.
  7. A stone-immune enemy (a boss): no stone, no timer (log has no "first timed enemy stone").
  8. The enemy killed while stoned: no error, no un-stone of whatever takes its address.
  9. Online (two instances): the attacker's timed stone ends on both machines within about 0.5 s of each other
     (each machine's +544 read), and the receiver's log shows nothing unusual; with the fill also sent by a `net:`
     message, both draw it.
  10. The proxy boot check (both hooks installed: "sprite frame draw" with a mod naming `enemy_fill`; since
      B-api-enemy-fill-death also "sprite cell draw (enemy_fill)" and "sprite cell draw 2 (enemy_fill)").

# v0.74: `hod.owns(e)`, the enemy's owner decides (2026-12-13; `T-api-owner-not-host`, Reserve 453, Opus)

**The change.** Scripts and the scripted-enemy record asked "am I the host?". Now they ask "do I own this enemy?".
On the HoD proxy the owner is always the session's host, so nothing changes there.

**OW-1 `hod.owns(e) -> boolean?`** (Lua; WASM `owns(i32 e) -> i32`, `"i(i)"`): true when this machine decides for
enemy `e`: offline (and before the online role is known) always; online on the HoD proxy (Wrexxial 0.6.0, no owner
table) on the session's host, as `hod.is_host()`. An enemy without a net id (never shared) is this
machine's. nil (WASM -1) when `e` is gone; a non-enemy argument raises (WASM traps). Any enemy, any time, no scope
needed.
- Use: make an enemy's choice where `hod.owns(e)` is true and send it with `hod.net`, as the game's type 10 / 15 do;
  every machine applies what it receives. `hod.is_host()` stays for choices that belong to the session, not to one
  enemy.
- Code: `bh_net.h` (`api_owns`, `wapi_owns`), `bh_game.h` (GameBridge `enemy_owned`, `game_enemy_owned`), `features.h`
  (`behaviour_game_enemy_owned`), `enemysync.h` (`esync::owns`, `g_owner_fn`). Tests:
  test_enemysync (owner, handoff), test_bh_castfire (`test_owns`).

**OW-2 The `instead` record follows the owner** ("Scripted enemies online" OE-4/OE-5 with "host" read as "owner").
After an `instead` enemy's script think, the machine that owns it notes its position and every other machine steers
its copy to the owner's record. On the proxy the owner is the host, so nothing changes there. The sender
runs on the host only.

**OW-3 Unchanged.** Offline play; the HoD proxy (every answer is the host's, as before); `hod.is_host()`; `hod.net`;
`beside` enemies (the template's own split).

# v0.75: the player field `body.anim`, the animation the body plays (2026-12-13; `T-sense-trace-anim`, Reserve 436, Opus)

**The change.** Which animation a player's body plays was only seen through the `anim` event, which fires when the
animation (or its drawn frame) changes. A test or a script that must know it on any update (`hod.trace`, a check
"is the move's own animation playing now?") had no read for it.

**BA-1 `hod.get(p, "body.anim")`, `p.body.anim`** (WASM `get_num(p, "body.anim")`; integer, nil when unreadable): the
animation (clip) p's body sprite plays now: the body sprite `*(player +0x2C)` +100 (u32), the same word the `anim`
event's `clip` comes from (features.h's update hook). A Character Builder move with its own art plays its animation by
its index after the body's own (Simon's body has 28: his first own animation is 28). Any player (remote copies too),
any time; a plain read. `p.body` (G1) now holds `{frame = n, anim = n}` (anim nil when unreadable; `p.body` itself is
still nil when the frame is). `hod.trace` takes it as a field like any other player field: one value per update.
- Code: `bh_game.h` (`PF_BODY_ANIM`), `bh_game_api.h` (field table, `p.body`), `features.h`
  (`behaviour_game_field`). Test: test_bh_game (`test_body_art`: hod.get and p.body.anim).
- Game check: folded into `C-charmods-move-art` (kit `work/gtc7/make_charmod_art.py`: the observer traces
  `body.anim`; A1 expects animation 28 on most updates of the slash run). A proxy without this field traces
  `body.anim=nil`.


---

## API index (machine-readable; the source of the editor autocomplete)

This index lists every name the engine's Lua `hod` table holds (`tools/hodlib/hod_names.json`), for a generator that
writes LuaLS / EmmyLua annotations. It follows the engine headers (`tools/hodproxy/behaviour/bh_*.h`) and the newest
amendments above; where they differ, the engine wins. Lines in ```hodapi blocks: `class`, `.field`, `alias`, `fn`,
`event`, `const` and `skip` (a name the spec mentions that the engine doesn't have). `-- text` is the hover text; a line
starting with two spaces continues it. Types are LuaLS syntax; `any` means the engine takes several shapes (the doc says
which). WASM names are not listed (§8.3 and the engine headers). Keep this index in step with `hod_names.json`: a name
added to the engine needs a `fn` or `const` line here, and a call the engine drops becomes a `skip` line.

```hodapi
# ---------------------------------------------------------------- handles and value types
class Handle  -- An engine object handle (opaque userdata). A stale handle reads nil and most calls answer false or nil.
alias Sprite = integer  -- A sprite value from hod.sprite, hod.texture or hod.body_sprite.
alias ElementMask = integer  -- Element and status bits (hod.elements), or 0.
alias Elements = integer|string[]  -- A mask of hod.elements bits, or a list of their names ({"fire", "holy"}).
alias CastKind = integer|"weapon"|"subweapon"|"soul"|"dark_magic"|"spell"|"glyph"|"spirit"|"beast"|"weapon_skill"|"martial_art"|"union"  -- A cast kind 1-11 or its hod.cast_kinds name.
alias ItemKind = integer|"money"|"hearts"|"weapon"|"armor"|"subweapon"|"soul"|"darkmagic"|"spell"|"glyph"|"spirit"|"beast"|"martial"|"consumable"|"special"  -- An item type 1-15 or its hod.item_kinds name.
alias Status = integer|"poison"|"curse"|"stone"  -- A status: a name, or 0 poison, 1 curse, 2 stone.
alias CastAnswer = "native"|"handled"|"refuse"  -- How a cast or item event ends: the game's own way, the script's, or refused.
alias LogLevel = "debug"|"info"|"warn"|"error"  -- "debug" lines are written only in debug mode.
alias DrawLayer = "far"|"bg"|"characters"|"front"|"front_pers"  -- An exact draw layer (not with list).
alias MenuScreenName = "select"|"equip"|"martial"|"menu-823E6340"|"menu-823F4090"|"menu-82434480"|"menu-8243A600"|"select-confirm"  -- A menu screen name (hod.menu_screens).
alias Box = {x0: number, y0: number, x1: number, y1: number}|{x: number, y: number, w: number, h: number}|number[]  -- A rectangle for hod.debug.box: corners, x/y/w/h, or a list {x, y, w, h}.

class Player : Handle  -- A player handle. Reading p.<field> is the same as hod.get(p, "<field>"); nil when it can't be read now.
.field index: integer  -- The player number.
.field character: integer?  -- The character id the game runs this player as (the select screen's number; a host seat's own id).
.field hp: number  -- Current HP.
.field hp_max: number  -- Max HP.
.field mp: number  -- Current MP.
.field mp_max: number  -- Max MP.
.field is_local: boolean  -- This machine's own player.
.field alive: boolean  -- The player is alive.
.field x: number  -- World x of the body box's centre (where the game draws cast art), not the feet.
.field y: number  -- World y of the body box's centre: about half the body's height above the feet.
.field feet_x: number  -- The middle of the body box's bottom edge, x (the Level Editor's frame).
.field feet_y: number  -- The middle of the body box's bottom edge, y: the point the player stands on.
.field box_left: number  -- The body box's left side in world pixels.
.field box_top: number  -- The body box's top in world pixels.
.field box_right: number  -- The body box's right side in world pixels.
.field box_bottom: number  -- The body box's bottom in world pixels (equals feet_y).
.field facing: integer  -- 1 facing right, -1 facing left.
.field scale_x: number  -- The body sprite's x scale.
.field scale_y: number  -- The body sprite's y scale.
.field guard: integer  -- The hand that is guarding: 0, 1, or -1 for none.
.field held: integer  -- This machine's player: its held game buttons (the input event's bits); 0 for other players.
.field int: number?  -- INT total with every modifier (a game call: nil outside a handler that runs game code).
.field atk: number?  -- ATK total with every modifier (a game call).
.field weapon_atk: number?  -- The equipped weapon's own ATK (a game call).
.field str: number?  -- STR total with every modifier.
.field def: number?  -- DEF total with every modifier.
.field lck: number?  -- LCK total with every modifier.
.field con: number?  -- CON total with equipment and timed effects (hod.modifier can't change it).
.field mnd: number?  -- MND total with equipment and timed effects (hod.modifier can't change it).
.field playtime: integer  -- The save's play time.
.field body: {frame: integer, anim: integer?}?  -- p.body.frame: the frame the game last drew the body with; nil right after an animation restart. p.body.anim (v0.75): the animation the body plays now (the anim event's clip).

class Enemy : Handle  -- An enemy handle (any enemy; calls that change one take only the mod's own enemies).
.field x: number  -- World x.
.field y: number  -- World y.
.field vx: number  -- Velocity x (px/s).
.field vy: number  -- Velocity y (px/s).
.field facing: integer  -- 1 right, -1 left.
.field hp: number  -- Current HP.
.field hp_max: number  -- Max HP.
.field alive: boolean  -- The enemy is alive.
.field target_x: number  -- x of the point its AI targets.
.field target_y: number  -- y of the point its AI targets.
.field death_ticks: integer  -- Ticks into its death sequence.
.field on_floor: integer  -- Non-zero while it stands on a floor.
.field wall_left: integer  -- Non-zero when a wall touches its left side.
.field wall_right: integer  -- Non-zero when a wall touches its right side.

class Shot : Handle  -- A shot handle. Fields read only on a shot of the mod's declared shot modules; the game's own shots read nil.
.field x: number  -- World x.
.field y: number  -- World y.
.field vx: number  -- Velocity x (px/s).
.field vy: number  -- Velocity y (px/s).
.field marker: integer  -- The marker the shot was made with (hod.enemy_shot's marker).
.field owner: Handle?  -- The player or enemy that owns it.
.field level: integer  -- The shot's level.
.field struck: integer  -- How many times it has struck.
.field ends: integer  -- Ends the template asked for while hod.shot_keep held it.

class Actor : Handle  -- An actor handle (a stage gimmick). No named fields.
class Rule : Handle  -- A handle from a rule, claim, modifier, hold or box call; give it to hod.withdraw.
class SoundHandle : Handle  -- A playing sound from hod.sound.
class Bytes  -- A read-only view of a `bins` file (hod.bytes).
class DataView  -- A read-only view of a `data` JSON file: v.key, v[1], #v, pairs(v). Writes raise.
class Vars  -- An object's own table (hod.vars): v.key, v.key = value; lives until the object is removed.

alias FieldName = "hp"|"hp_max"|"mp"|"mp_max"|"is_local"|"alive"|"index"|"x"|"y"|"feet_x"|"feet_y"|"box_left"|"box_top"|"box_right"|"box_bottom"|"facing"|"scale_x"|"scale_y"|"guard"|"held"|"int"|"atk"|"weapon_atk"|"str"|"def"|"lck"|"con"|"mnd"|"character"|"body.frame"|"body.anim"|"playtime"|"equip.0"|"equip.1"|"equip.2"|"equip.3"|"equip.4"|"equip.5"|"equip.6"|"equip.7"|"equip.8"|"equip.9"|"equip.10"|"equip.11"|"equip.12"|"equip.13"|"equip.14"|"velocity.x"|"velocity.y"|"grounded"|"crouching"|"seat"|"move.walk_speed"|"move.jump_velocity"|"move.gravity_scale"|"move.air_jumps_max"|"state"|"next_state"|"motion"|"vx"|"vy"|"target_x"|"target_y"|"death_ticks"|"on_floor"|"wall_left"|"wall_right"|"marker"|"owner"|"level"|"struck"|"ends"|string  -- A field name for hod.get / hod.set.
  Players: the Player fields and "equip.0"-"equip.14" (item id in that slot, 0 empty). A host character of this mod
  adds its template's fields (state, next_state, motion, ...), velocity.x/y, grounded, crouching, seat, move.*.
  Enemies and shots: their class fields, then the catalogued fields of their base and template. Unknown names raise.

# ---------------------------------------------------------------- option and answer tables
class OnOpts  -- The options of hod.on. Unknown keys raise.
.field order?: integer  -- Chain order, -1000000 to 1000000 (lower runs first; default 0).
.field filter?: EventFilter  -- Run only for matching events; a key the event doesn't read raises.
.field result?: CastAnswer  -- item_use / pickup: the answer when a run returns none (default "native"; non-native only at load).
.field miss?: CastAnswer  -- cast / item_use / pickup: the answer when the handler can't run (busy, error). Default: result. Load only.

class EventFilter  -- Filter keys; each event reads only some (see its event line).
.field player?: Player|true  -- A player handle, or true for every player's own frame / tick.
.field character?: string  -- The local name of one of this mod's host characters.
.field kind?: any  -- spawn/remove/death: "player"|"enemy"|"actor"|"shot"; cast events: a CastKind; item events: an ItemKind.
.field index?: integer  -- The skill or item index (0 or more).
.field how?: "button"|"pickup"  -- item_use only.
.field screen?: MenuScreenName  -- menu only.
.field enemy?: string  -- think / dying: the id of one of this mod's enemy lines.
.field shot?: string  -- shot_think: the id of one of this mod's shot lines.

class HurtAnswer  -- What a hurt handler may return.
.field amount?: number  -- The new damage (0 to 1e9).
.field cancel?: boolean  -- No hit at all (no reaction); ends the chain.
.field strip_status?: Elements  -- Status bits removed from the hit.
.field absorb?: boolean  -- The hit heals instead (only the answer of the mod that declared the target).

class InputAnswer  -- What an input handler may return.
.field consume?: boolean  -- The game sees no buttons this read.
.field buttons?: integer  -- The held word to use instead.
.field pressed?: integer  -- With buttons: the pressed word (default: the edge against the last held).
.field released?: integer  -- With buttons: the released word (default: the edge against the last held).

class AttackAnswer  -- What an attack handler may return.
.field add_elements?: Elements  -- Element or status bits added to the hit.
.field scale?: number  -- Damage x scale (0-1000; the result is at least 1).
.field cancel?: boolean  -- The hit deals nothing (a whip still breaks candles); ends the chain.

class DyingAnswer  -- What a dying handler may return.
.field sequence_ticks?: integer  -- The script runs its own death for this many ticks (0-1800), then the base death runs.
.field template?: "beside"|"instead"  -- "beside": the template's think also runs during the sequence.

class HurtReactAnswer  -- What a hurt_react handler may return (nil: the game's reaction).
.field state: string|integer  -- A script state's id or a native state number of the character.

class StateDef  -- hod.state's table (host characters, at load only). Unknown keys raise.
.field id: string  -- The script state's id (one of the character's "states").
.field enter?: fun(p: Player, from: any): any  -- Runs when the state starts; from is the state it came from.
.field update?: fun(p: Player, dt: number)  -- Runs each update while in the state.
.field exit?: fun(p: Player, to: any)  -- Runs when the state ends; to is the next state or nil.
.field display?: fun(p: Player, a: integer?, b: integer?)  -- Runs on remote copies (a replay: draw and sounds only).
.field motion_end?: fun(p: Player)  -- Runs when the state's motion ends.
.field motion?: string  -- One of the character's motion names, played on entry.
.field cancel?: table  -- Which inputs may cancel the state (see the spec's host-character sections).
.field air?: boolean  -- An airborne state.
.field character?: string  -- Which host character (left out: the mod's only one).
.field mirror?: boolean|"stream"|"buttons"  -- Send the state to remote copies; "stream" / "buttons" every frame (hod.stream).

class HurtRuleDef  -- hod.hurt_rule's table (host characters, at load only).
.field character?: string  -- Which host character.
.field kind?: integer|integer[]|"any"  -- The hurt kind(s) 1-13, or "any".
.field native?: integer  -- The native reaction state 26-30.
.field from?: string|integer  -- Only from this state (script id or native number).
.field state: string|integer  -- The state to go to instead.

class ClaimOpts  -- hod.claim_skill's table.
.field kind: CastKind  -- The cast kind.
.field index: integer  -- The skill index.
.field result?: CastAnswer  -- The answer while claimed.
.field mp_cost?: number  -- MP cost of the claimed cast.
.field player?: Player  -- Only this player (not with character).
.field order?: integer  -- Chain order.
.field character?: string  -- Only this host character of the mod (not with player, not on an added row).

class DamageRuleOpts  -- hod.damage_rule's table: one of cancel, scale, set or absorb.
.field target: Player|Enemy  -- A player, or one of the mod's own live enemies (cancel / scale / set only).
.field when?: {elements?: Elements, status?: Elements}  -- Only hits with these bits.
.field cancel?: boolean  -- The hit is dropped.
.field scale?: number  -- Damage x scale.
.field set?: number  -- Damage set to this.
.field absorb?: boolean  -- Players: the hit heals instead.
.field strip_status?: Elements  -- Status bits removed from the hit.
.field seconds?: number  -- The rule lasts this long.
.field order?: integer  -- Chain order.
.field after_hit_seconds?: number  -- Only within this long (1/60-60 s) after the target's last hit that took HP.
.field heals?: true|"only"  -- Players: also (or only) the heals that reach the damage hook.

class AttackRuleOpts  -- hod.attack_rule's table: add_elements or scale is needed.
.field player: Player  -- Whose native swings it covers.
.field add_elements?: Elements  -- Bits added to each covered hit.
.field scale?: number  -- Damage x scale (0-1000).
.field hits?: integer  -- Ends after this many covered swings.
.field seconds?: number  -- Ends after this long.
.field order?: integer  -- Chain order.

class ModifierOpts  -- hod.modifier's table.
.field stat: string  -- "mp_gain", "str", "int", "def", "lck", "atk", "mp_regen", "speed", "jump", "attack_speed", "backdash",
  "kick", "air_jumps", "can_kick", "air_backdash", "subweapon_cost", "gravity", or "ability.<name or 1-43>".
.field player?: Player  -- Only this player.
.field add?: number  -- Added after scale.
.field scale?: number  -- Multiplies the value.
.field source?: "hit"|"curse"|"item"|"hearts"|"other"  -- mp_gain only: which gains it changes.
.field weapon?: integer  -- atk only: just this weapon index (0-65535).
.field item?: integer  -- subweapon_cost only: just this item id.
.field at_least?: number  -- The value after this modifier is held at or above this.
.field at_most?: number  -- The value after this modifier is held at or below this.
.field round?: "none"|"floor"|"ceil"|"nearest"  -- Rounding after scale and add, before the limits.
.field seconds?: number  -- The modifier lasts this long.
.field order?: integer  -- Chain order.

class SetModifierOpts  -- hod.set_modifier's table.
.field add?: number  -- New add.
.field scale?: number  -- New scale.
.field at_least?: number|false  -- New lower limit; false clears it.
.field at_most?: number|false  -- New upper limit; false clears it.
.field round?: "none"|"floor"|"ceil"|"nearest"  -- New rounding.

class BodyOverrideOpts  -- hod.body_override's table (no table: cleared).
.field frame_map?: table<integer, integer>  -- {[from] = to}: body frames drawn as other frames.
.field palette?: integer  -- Palette row 0-255.
.field palette_of?: string  -- Use this loaded resource's palette table (with frame_map frames).
.field hide?: boolean  -- Do not draw the body.
.field tint?: integer|table  -- 0xRRGGBB, or {c1, ..., c8, period = seconds}: colours blended in turn.

class StrikeOpts  -- hod.strike's table. Unknown keys raise.
.field owner: Player  -- This machine's live player (strikes hit only on the caster's machine).
.field x: number  -- Centre x (world).
.field y: number  -- Centre y (world).
.field hw: number  -- Half width (1-4096 px).
.field hh: number  -- Half height (1-4096 px).
.field power: number  -- The damage the game takes (above 0, at most 1e6; an ally strike: below 0).
.field elements?: Elements  -- Element and status bits.
.field repeat?: number  -- The repeat-hit window (0-2 s, default 1). A Lua keyword: write ["repeat"] = s.
.field key?: integer  -- 0-127: strikes with one key share a target's repeat-hit window.
.field life?: number  -- 0.01-0.5 s (default 0.12).
.field regions?: boolean  -- Clip to the stage, one strike per collision region.
.field target?: Enemy  -- Re-centre on this enemy's nearest box each frame (not with regions).
.field min_y?: number  -- With target: the box's top is clipped at this y.
.field team?: "player"|"ally"  -- "ally" with power below 0: heals other players.
.field status_seconds?: number  -- 0.1-3600, elements with stone: an enemy this strike stones is turned back after it (every machine).

class HurtboxOpts  -- hod.hurtbox's table.
.field owner: Player  -- Whose box.
.field box: number[]  -- {l, t, r, b} in px from the feet point, y down (replace), or deltas (grow), or the touch box.
.field crouch?: number[]  -- {l, t, r, b} while crouched.
.field mode?: "replace"|"grow"|"touch"  -- Default "replace". "touch" only reports touches (the hurtbox_touch event).
.field team?: "enemy"|"player"  -- touch: who touches it (default "enemy": the players' attacks).
.field repeat?: number  -- touch: one source once in this time (0-5 s, default 0.5). Write ["repeat"] = s.

class CastSkillOpts  -- hod.cast_skill's table. Unknown keys raise.
.field player: Player  -- This machine's player, from its own update.
.field kind: CastKind  -- The cast kind ("martial_art" performs the character's own art and returns true).
.field index: integer  -- 0-0xFFFF.
.field level?: integer  -- 0-98, 0-based (default 0).
.field x?: number  -- Default p.x.
.field y?: number  -- Default p.y.
.field dir?: integer  -- 1 right or -1 left (default p.facing).

class DrawOpts  -- hod.draw's options. Unknown keys raise.
.field relative?: "after_body"|"before_body"|"world"  -- Draw after (default) or before the body.
.field blend?: "alpha"|"add"  -- Default "alpha".
.field scale_x?: number  -- 1/64..64.
.field scale_y?: number  -- 1/64..64.
.field angle?: number  -- Radians.
.field opacity?: number  -- 0..1.
.field flip?: boolean  -- Mirror the frame.
.field tint?: integer  -- 0xRRGGBB.
.field pivot_x?: number  -- Pivot x (texels).
.field pivot_y?: number  -- Pivot y (texels).
.field depth?: number  -- -1e6..1e6; never below the body's own depth.
.field list?: integer  -- Render list 0-6; raised only, never lowered (not with layer).
.field layer?: DrawLayer  -- An exact layer (not with list).
.field palette?: integer  -- Palette row 0-255.
.field palette_of?: string  -- Use this loaded resource's palette table.
.field space?: "world"|"screen"  -- "screen": pixels of a 1280x720 view, 0, 0 top-left.
.field snap?: boolean  -- World space: land on whole back-buffer pixels so small text doesn't shimmer.

class DrawQuadsOpts  -- hod.draw_quads's table.
.field source: table  -- {sprite, frame} or {texture = id}.
.field verts: table  -- {{x, y, u, v, color}, ...}: 4 corners a quad (top-left, top-right, bottom-right, bottom-left); u/v 0..1; color 0xAARRGGBB.
.field relative?: "after_body"|"before_body"|"world"  -- As hod.draw.
.field blend?: "alpha"|"add"  -- As hod.draw.
.field layer?: DrawLayer  -- As hod.draw.
.field depth?: number  -- As hod.draw.
.field list?: integer  -- As hod.draw.
.field palette?: integer  -- As hod.draw.
.field palette_of?: string  -- As hod.draw.
.field space?: "world"|"screen"  -- As hod.draw.

class MenuDrawOpts  -- hod.menu_draw's options.
.field screen: MenuScreenName  -- The menu screen ("select-confirm" raises).
.field name?: string  -- The row's key on that screen (default "1"; the same key replaces).
.field depth?: number  -- Relative to the menu's own sprites.
.field scale_x?: number  -- As hod.draw.
.field scale_y?: number  -- As hod.draw.
.field angle?: number  -- As hod.draw.
.field opacity?: number  -- As hod.draw.
.field flip?: boolean  -- As hod.draw.
.field tint?: integer  -- As hod.draw.
.field blend?: "alpha"|"add"  -- As hod.draw.
.field palette?: integer  -- As hod.draw.
.field pivot_x?: number  -- As hod.draw.
.field pivot_y?: number  -- As hod.draw.

class SpriteOpts  -- hod.sprite's options.
.field names?: string[]  -- 1-4 resource names the game may know the file by (31 bytes each).

class EnemySpriteOpts  -- hod.enemy_sprite's table: only the keys given change.
.field anim?: integer  -- Animation 0-0xFFFF (restarts it).
.field flip?: boolean  -- Mirrored.
.field shown?: boolean  -- Drawn.
.field palette?: integer  -- Palette 0-0xFFFF.

class ShotSpriteOpts  -- hod.shot_sprite's table: only the keys given change.
.field anim?: integer  -- Animation 0-0xFFFF (applied only when it differs).
.field flip?: boolean  -- Mirrored.
.field shown?: boolean  -- Drawn.
.field rotation?: number  -- Radians, -1000 to 1000.
.field scale_x?: number  -- 0..100.
.field scale_y?: number  -- 0..100.
.field hide_layers?: boolean  -- Hide the setup's extra layers.

class EnemyShotOpts  -- hod.enemy_shot's table.
.field id: integer  -- The shot id.
.field category?: integer  -- Default 11.
.field x?: number  -- Default: the enemy's x.
.field y?: number  -- Default: the enemy's y.
.field power?: number  -- Default 1.
.field attributes?: integer  -- Default 0x40000000.
.field marker?: integer  -- Default 0 (read back as the shot's marker).

class SpawnShotOpts  -- hod.spawn_shot's table. kind and id are needed.
.field kind: integer  -- The game's skill kind 0-11.
.field id: integer  -- 0-0xFFFF.
.field x?: number  -- Default s.x.
.field y?: number  -- Default s.y.
.field dir?: integer  -- Default s's direction, or 1.
.field level?: integer  -- Default s.level.

class ActorsOpts  -- hod.actors's table.
.field kind: "enemy"|"shot"|"actor"|"player"  -- Which objects ("actor" = gimmicks).
.field max?: integer  -- 1-96 (default 96).

class EnemyBoxesOpts  -- hod.enemy_boxes's table.
.field x: number  -- Centre x.
.field y: number  -- Centre y.
.field hw: number  -- Half width 0-4096.
.field hh: number  -- Half height 0-4096.
.field enemy?: Enemy  -- Only this enemy's boxes, wherever they are.

class EnemyBox  -- One of hod.enemy_boxes's results.
.field enemy: Enemy  -- Whose box.
.field x0: number  -- Bounds, world.
.field y0: number  -- Bounds, world.
.field x1: number  -- Bounds, world.
.field y1: number  -- Bounds, world.
.field kind: "rect"|"circle"|"quad"  -- The shape (the bounds enclose it).
.field guard: boolean  -- A hit there does no damage.
.field part: integer  -- 1-255, stable per body part this session.

class CollisionBox  -- One of hod.collision_boxes's results.
.field kind: "rect"|"circle"|"quad"  -- The shape.
.field x0: number  -- Bounds.
.field y0: number  -- Bounds.
.field x1: number  -- Bounds.
.field y1: number  -- Bounds.
.field cx: number  -- Centre x.
.field cy: number  -- Centre y.
.field r?: number  -- Circle radius.
.field quad?: number[]  -- A quad's 8 numbers.
.field flags: integer  -- The raw request word (0x2 attack, 0x8 hittable, 0x10 guard).
.field list: integer  -- The collision list.
.field query: boolean  -- True: an attacker's query.
.field owner: "player"|"enemy"|"other"  -- Whose shape.

class DebugDrawOpts  -- Options of the hod.debug draws.
.field space?: "world"|"screen"  -- Default "world".
.field fill?: integer  -- box: a see-through fill of this alpha (0-255).
.field width?: number  -- box / line: 1-16 px.
.field size?: number  -- point: 1-32 px.
.field color?: integer  -- text: 0xRRGGBB or 0xAARRGGBB.
.field scale?: number  -- text: 0.25-8.

class RecordOpts  -- hod.debug.record's table. Unknown keys raise.
.field player?: Player  -- Whose events (default: the event's player).
.field events?: string[]  -- Event names (all when left out).
.field ticks?: integer  -- p's next n updates (1-600, default 60; 0 ends it).

class TraceOpts  -- hod.trace's table.
.field player: Player  -- Any player, remote copies too.
.field fields?: string[]  -- Up to 16 field names.
.field state?: boolean  -- Also log the state.
.field next_state?: boolean  -- Also log next_state.
.field ticks?: integer  -- 1-600 (default 60; 0 ends it).

class HoldForOpts  -- hod.input.hold_for's table.
.field player: Player  -- This machine's player.
.field first: "jump"|integer  -- The press held back ("jump" = 0x10).
.field with: "down"|integer  -- The press it waits for ("down" = 0x8).
.field window?: integer  -- 1-3 reads.
.field when: {airborne?: boolean, states?: integer[]}  -- Required: airborne, or one of 1-8 states.

class StopRecord  -- hod.last_stop's result.
.field why: "time"  -- Why it stopped.
.field handler: string  -- The event, "timer", or the global the engine ran.
.field nth?: integer  -- Which hod.on handler of that event (absent for timers).
.field ago: number  -- Seconds since.
.field cpu_ms: number  -- The cut entry's CPU.
.field count: integer  -- Stops since the last clear.
.field recent: integer  -- Stops in the 10 s up to it.

# ---------------------------------------------------------------- core
const hod.api: integer = 1  -- The API version.
fn hod.on(event: string, fn: function, opts?: OnOpts)  -- Adds a handler (see the event lines). Only while the mod loads or in stage_start; 64 a mod.
fn hod.log(level: LogLevel, ...: any)  -- Writes the values to the mod's log at that level ("debug" only in debug mode).
fn hod.data(name: string) -> any  -- One of the mod's data files: a read-only view of the JSON (a plain value for a scalar). Unknown names raise.
fn hod.bytes(name: string) -> Bytes  -- One of the mod's `bins` files, read-only. Unknown names raise.
fn hod.vars(h: Handle) -> Vars  -- The object's own table (players, enemies, actors, shots); players keep it across death.
fn hod.after(s: number, fn: function) -> integer  -- Runs fn once after s seconds (1/60 s up to a year); returns the timer id.
fn hod.every(s: number, fn: function) -> integer  -- Runs fn every s seconds; returns the timer id.
fn hod.cancel(id: integer) -> boolean  -- Stops a timer; true when it was one of this mod's live timers.
fn hod.deferred(h?: Handle) -> boolean  -- Whether an action for h now waits for the owner's drain (false only inside a player's own update).
fn hod.rand() -> number  -- 0 up to 1 from the mod's own generator (not the same on other machines).
fn hod.rand_int(a: integer, b: integer) -> integer  -- A whole number from a to b, both included.
fn hod.lerp(a: number, b: number, t: number) -> number  -- a + (b - a) * t.
fn hod.clamp(x: number, lo: number, hi: number) -> number  -- x held between lo and hi (lo > hi raises).
fn hod.dist(x1: number, y1: number, x2: number, y2: number) -> number  -- The distance between two points.
fn hod.exists(h: Handle?) -> boolean  -- h is live and the game still has the object (nil is false).
fn hod.get(h: Handle, field: FieldName) -> any  -- Reads a named field (nil: not readable now). Unknown names raise.
fn hod.set(h: Player, field: FieldName, v: number) -> boolean  -- Writes a host character's field (this mod's own character, on its owner's machine only).
fn hod.players() -> Player[]  -- The stage's live players.
fn hod.actors(opts: ActorsOpts) -> Handle[]?  -- The live objects of a kind from the game's table (nil without a stage). Order differs between machines.
fn hod.is_host() -> boolean  -- False only on an online guest.
fn hod.owns(e: Enemy) -> boolean?  -- True when this machine decides for enemy e (offline; the host on the proxy); nil when e is gone.
fn hod.is_replay() -> boolean  -- True inside a display handler (a remote copy: draw and sounds only; the store is read-only).
fn hod.stage() -> string?  -- The stage's name, e.g. "stage31_99"; nil between stages.
fn hod.stage_size() -> number?, number?  -- The stage's width and height in pixels; nil without a stage.
fn hod.camera() -> number?, number?, number?, number?  -- This machine's view x0, y0, x1, y1 in stage pixels; nil when none.
fn hod.withdraw(h: Handle) -> boolean  -- Removes a rule, modifier, claim (an added row's claim goes back to its default) or hurtbox.
fn hod.last_stop() -> StopRecord?  -- The mod's latest handler cut by the 20 ms CPU guard, kept until hod.clear_stop().
fn hod.clear_stop() -> boolean  -- Forgets the last_stop record; true when there was one.
fn hod.cpu_ms() -> number?  -- Debug mode only: this handler entry's script CPU so far in ms; nil otherwise.
fn hod.watch(name: string, value: any) -> boolean  -- Keeps value as a row of the script debug panel (debug mode, while the panel shows the mod). Call it every frame.
fn hod.key(name: string) -> boolean  -- The key or pad button is held now ("F1", "A", "SPACE", "PAD_A", ...). Keys count only while the game's window is in front.
fn hod.trace(opts: TraceOpts) -> boolean  -- Logs the named fields of a player after each of its next updates. False: 16 traces already.

# ---------------------------------------------------------------- shared values and the store
fn hod.shared.get(key: string) -> any  -- A copy of a shared value (a new table for a table), or nil.
fn hod.shared.set(key: string, value: any)  -- Copies a value in (key 1-64 bytes); nil deletes it.
fn hod.store.ready() -> boolean  -- The mod's save store is loaded.
fn hod.store.get(key: string) -> any  -- A copy of the stored value, or nil.
fn hod.store.set(key: string, value: any) -> boolean, string?  -- Stores a copy (nil deletes): true, or false and the reason.
fn hod.store.keys() -> string[]  -- The keys, sorted.
fn hod.store.clear() -> boolean  -- Empties the store.
fn hod.store.version() -> integer  -- The store's data version.
fn hod.store.set_version(n: integer) -> boolean  -- Sets the data version (set it last when migrating).
fn hod.store.status() -> "ok"|"new"|"backup"|"lost"|"newer"|"debug"|"off"|"in_use"|"newer_mod"  -- The store's state.
fn hod.store.flush() -> boolean  -- Writes the store now: only in stage_end and menu handlers, at most once per 10 s.
fn hod.store.size() -> integer, integer  -- Bytes used and bytes allowed.
fn hod.store.writable() -> boolean  -- A write would be kept now.

# ---------------------------------------------------------------- network
fn hod.net.send(p: Player, name: string, value: integer) -> boolean  -- Sends value (0-65535) under name ([a-z0-9_-], 1-40) to every machine running the mod; from p's own update, 4 a second.
fn hod.net.on(name: string, fn: fun(sender: Player, value: integer))  -- Receives hod.net.send messages; at load or in stage_start. Values are untrusted.

# ---------------------------------------------------------------- characters
fn hod.heal(p: Player, hp: number) -> boolean  -- Heals through the game's recovery (green number, synced) at p's drain; this machine's live player only.
fn hod.drain_hp(p: Player, hp: number) -> boolean  -- Lowers HP at p's drain, never below 1: no number, no event, no death.
fn hod.hurt_self(p: Player, amount: number, opts?: {reaction?: boolean, lethal?: boolean, elements?: Elements, from?: "front"|"back"}) -> boolean  -- Hurts this machine's player through the game's damage path at its drain.
  The hurt and hit events see source == target. reaction defaults to true, lethal to false.
fn hod.spend_mp(p: Player, mp: number) -> boolean  -- Takes MP now, from p's own update; false when p has too little.
fn hod.restore_mp(p: Player, mp: number) -> boolean  -- Gives MP through the game's recovery at p's drain.
fn hod.add_mastery(p: Player, kind: CastKind, index: integer, points: integer) -> boolean  -- Awards 1-16 mastery points (subweapon, glyph, spirit, beast only).
fn hod.mastery(who: Player|integer, kind: CastKind, index: integer) -> integer?  -- Mastery points in this machine's save (who: its player or character 1-16).
fn hod.skill_power(p: Player, kind: CastKind, index: integer, level: integer) -> number?  -- The game's power formula for a skill at level (0-based); a heal is negative.
fn hod.equip(p: Player, slot: integer, item: integer) -> boolean  -- Puts item (0: the slot's default) into slot 0-14 at p's drain, with the game's checks.
fn hod.saved_equip(character: integer, slot: integer) -> integer?  -- The item in character 1-16's slot 0-14 in this machine's save (0 empty).
fn hod.owned(p: Player?, item_or_kind: integer|ItemKind, index?: integer) -> integer?  -- Copies owned in this machine's save, by item id or by (kind, index). p nil: this machine's save.
fn hod.modify_item(p: Player, item_or_kind: integer|ItemKind, index_or_change: integer, change?: integer) -> boolean  -- Gives (1-9) or takes (-1 to -9) copies of an item the mod declares, at p's drain.
  Forms: (p, item, change) or (p, kind, index, change). Permanent in the save.
fn hod.has_status(p: Player, status: Status) -> boolean?  -- p has the status now; nil outside a handler that runs game code.
fn hod.cure_status(p: Player, status: Status) -> boolean  -- Cures the status at p's drain (the Remedy's own call).
fn hod.add_status(p: Player, status: Status, seconds?: number|{seconds: number}) -> boolean  -- Gives the status at p's drain with the game's checks; seconds 1/60-3600 sets its timer.
fn hod.anchor(p: Player, x?: number, y?: number, seconds?: number) -> boolean  -- Holds this machine's player at (x, y) for up to 600 s; hod.anchor(p) releases.
fn hod.weapon_clip(p: Player, clip?: integer, weapon?: integer) -> boolean  -- While p's whip-kind weapon attacks, play animation clip of its sprite instead (nil or -1: native).
fn hod.clear_enemy_shots(p: Player, radius: number, dx?: number, dy?: number) -> boolean  -- At p's drain, removes enemy shots within radius (1-256 px) of p's position + (dx, dy).
fn hod.guard_box(p: Player) -> number?, number?, number?, number?  -- p's native held-guard rectangle l, t, r, b (world); nil when none.
fn hod.body_history(p: Player, n: integer) -> number?, number?, integer?, integer?  -- x, y, frame, facing of p n updates ago (0-47).
fn hod.body_override(p: Player, opts?: BodyOverrideOpts) -> boolean  -- Changes how p's body is drawn (frame map, palette, hide, tint); no opts clears it.
fn hod.hurtbox(opts: HurtboxOpts) -> Rule?  -- Replaces or grows p's real hurt box, or adds a touch-only box; withdraw to undo.

# host characters (a mod's own character; most calls raise for a mod without one)
fn hod.state(def: StateDef)  -- Declares a script state of a host character; at load only.
fn hod.set_state(p: Player, state: string|integer) -> boolean  -- Switches this machine's player to a script state (id) or native state number.
fn hod.hurt_rule(def: HurtRuleDef)  -- Adds a hurt reaction rule for a host character; at load only.
fn hod.character(p: Player) -> string?  -- The mod's local name for p's character, or nil.
fn hod.grounded(p: Player) -> boolean?  -- On the ground; nil when p is not one of the mod's host characters.
fn hod.native_off(p: Player, group: string, off: boolean) -> boolean  -- Turns a native move group off or on ("subweapon", "weapon_y", "whip", "action_53").
fn hod.play_motion(p: Player, name: string) -> boolean  -- Plays one of the character's motions on any copy of p.
fn hod.motion_map(p: Player, map?: table<integer, integer>) -> boolean  -- {[motion id] = anim}: which animation a native motion plays (at most 16; nil: all back).
fn hod.mute_native_voice(p: Player, on: boolean) -> boolean  -- Silences the character's native voice cues while on.
fn hod.facing(p: Player, dir: integer) -> boolean  -- Turns this machine's player: 1 right, -1 left.
fn hod.reset_attack(p: Player) -> boolean  -- The game's own attack reset (no state change); use with hod.set_state to end a native attack early.
fn hod.mirror(p: Player, a: integer, b?: integer) -> boolean  -- In a mirror state: two bytes (0-255) sent to the remote copies.
fn hod.mirrored(p: Player) -> integer?, integer?  -- In a mirror state: the two bytes last sent or received.
fn hod.stream(p: Player, v: integer) -> boolean  -- In a "stream" state: a word (0-65535) sent in every frame's record.
fn hod.streamed(p: Player) -> integer?, integer?, integer?  -- "stream": the word; "buttons": held, pressed, released. nil before any.

# ---------------------------------------------------------------- skills, rules and modifiers
fn hod.claim_skill(opts: ClaimOpts) -> Rule  -- Claims a skill row: casts of it answer the claim's result.
fn hod.cast_skill(opts: CastSkillOpts) -> Handle|boolean|nil  -- Makes the skill's object for p (no pose, no MP, no cast event); nil when the factory makes none.
fn hod.preload_shot(category: integer|CastKind, id: integer) -> boolean?  -- Asks the game to load a skill's resources this stage: true asked, false 16 asks already, nil not possible here.
fn hod.soul_orb(from: Enemy, to: Player, x: number, y: number) -> Handle?  -- The game's soul-steal orb (a look only: heal when hod.exists turns false).
fn hod.damage_rule(opts: DamageRuleOpts) -> Rule?  -- Changes hits on a target without a handler; nil when the table is full.
fn hod.attack_rule(opts: AttackRuleOpts) -> Rule?  -- Adds elements to or scales a player's native swings.
fn hod.modifier(opts: ModifierOpts) -> Rule?  -- A stat modifier the game applies whenever it reads the stat.
fn hod.set_modifier(h: Rule, opts: SetModifierOpts) -> boolean  -- Changes a modifier.
fn hod.rule_uses(h: Rule) -> integer?  -- Hits a damage rule changed or swings an attack rule covered; nil otherwise.

# ---------------------------------------------------------------- attacks and enemies
fn hod.strike(opts: StrikeOpts) -> Handle?  -- An attack area the game resolves as its own; nil outside a hook that runs game code.
fn hod.strike_touched(s: Handle) -> boolean  -- One of the strike's hits took HP from an enemy.
fn hod.enemy_fill(e: Enemy, colour: integer?, seconds: number?) -> boolean  -- Draws any enemy as a flat 0xRRGGBB silhouette for seconds (0-3600) on this machine; nil colour or 0 s removes it.
fn hod.nearest_enemy(x: number, y: number, r: number) -> Enemy?, number?, number?  -- The live enemy nearest (x, y) within r (at most 2000 px) and its position.
fn hod.enemy_boxes(opts: EnemyBoxesOpts) -> EnemyBox[]?  -- Up to 64 enemy hurt shapes from the last 100 ms that meet the area, nearest first.
fn hod.enemy_move(e: Enemy, vx: number, vy: number) -> boolean  -- Sets the velocity (px/s) of one of the mod's own enemies.
fn hod.enemy_path(e: Enemy, speed?: number, flying?: boolean) -> number?, number?, ("walk"|"wait"|"end")?  -- One frame along the level's patrol path: vx, vy and the step.
fn hod.enemy_kill(e: Enemy) -> boolean  -- The mod's own live enemy dies the game's way (drops, kill count).
fn hod.enemy_boss_start(e: Enemy) -> boolean  -- Starts the boss fight and its music for the mod's own enemy.
fn hod.enemy_shot(e: Enemy, opts: EnemyShotOpts) -> boolean  -- The mod's own enemy fires a shot.
fn hod.enemy_sprite(e: Enemy, opts: EnemySpriteOpts) -> boolean  -- Changes the mod's own enemy's sprite.
fn hod.shot_move(s: Shot, vx: number, vy: number) -> boolean  -- Sets the mod's own shot's velocity (px/s).
fn hod.shot_place(s: Shot, x: number, y: number) -> boolean  -- Moves the mod's own shot now.
fn hod.shot_end(s: Shot, how?: "die") -> boolean  -- Ends the mod's own shot at its next think ("die": the death spray).
fn hod.shot_keep(s: Shot, on: boolean) -> boolean  -- While on, the template's own "end now" is ignored (counted in s.ends).
fn hod.shot_mode(s: Shot, mode?: "beside"|"instead") -> boolean  -- The shot's think mode from its next think (nil: its line's).
fn hod.shot_sprite(s: Shot, opts: ShotSpriteOpts) -> boolean  -- Changes the mod's own shot's sprite.
fn hod.spawn_shot(s: Shot, opts: SpawnShotOpts) -> Shot?  -- A shot from the game's skill factory, owned by s's owner; only from s's shot_think.

# ---------------------------------------------------------------- terrain
fn hod.floor_push(x: number, y: number) -> integer?  -- The floor's push-out at (x, y) (below 0: the floor is that far up); nil outside a game hook.
fn hod.ceiling_push(x: number, y: number) -> integer?  -- The ceiling's push-out at (x, y) (non-zero: a ceiling there).
fn hod.wall(x: number, y: number) -> boolean?  -- The game's wall probes find a wall there; nil outside a game hook.
fn hod.cell(x: number, y: number) -> integer?, boolean?  -- The cell's attribute byte and whether a script cell is there; nil without a stage.
fn hod.cells(x0: number, y0: number, x1: number, y1: number) -> string?, integer?, integer?, integer?, integer?  -- The 16 px cells over an area: codes (one byte each, row-major), cx, cy, w, h.
fn hod.cell_runs(x0: number, y0: number, x1: number, y1: number, classes: string) -> integer[]?  -- Cells merged into row runs by a 256-byte class string: flat {cx, cy, n, code, ...}.
fn hod.cell_mask(x: number, y: number) -> string?, boolean?, integer[]?  -- A collision_shapes cell's kind, water and 16 row masks; nil for a stock cell.
fn hod.ray_cell(x0: number, y0: number, x1: number, y1: number, classes?: string) -> any  -- The first blocking cell along the segment: cx, cy, code, hx, hy; false none; nil no stage.
fn hod.rooms(x0: number, y0: number, x1: number, y1: number) -> integer[]?  -- Room bytes over the area as row runs: flat {cx, cy, n, room, ...}.
fn hod.room_at(x: number, y: number) -> integer?, number?, number?, number?, number?  -- The room byte at a point and its extent x0, y0, x1, y1.
fn hod.solid_box(owner: Handle?, x0: number, y0: number, x1: number, y1: number, ticks: integer, shape?: "full"|"bottom") -> integer  -- Makes the cells the box covers solid for ticks frames; the cells held.
fn hod.solid_clear(owner: Handle?, x0?: number, y0?: number, x1?: number, y1?: number) -> integer  -- Empties this mod's cells of that owner, all or in a box.

# ---------------------------------------------------------------- drawing
fn hod.sprite(path: string, opts?: SpriteOpts) -> Sprite  -- A sprite file by game path ("data/....opd"); while the mod loads only (999 a mod, 65536 in all; was 64 / 255 in 0.10.0; the game's file table must keep 128 records free, else not loaded: one log line).
fn hod.sprite_ready(sprite: Sprite) -> boolean  -- The sprite is loaded for this stage (or the shown menu).
fn hod.texture(id: string) -> Sprite, integer  -- One of the mod's assets.textures: its sprite and frame. Unknown ids raise.
fn hod.body_sprite(p: Player) -> Sprite?  -- A sprite value meaning p's own body sprite as drawn; nil for a stale p.
fn hod.frame_rect(sprite: Sprite, frame: integer) -> number?, number?, number?, number?  -- The frame's x, y, w, h in its own pixels; nil until the game drew it once.
fn hod.draw(sprite: Sprite, frame: integer, x: number, y: number, opts?: DrawOpts) -> boolean  -- Draws one frame this frame; only from a player's own update. False when the list is full.
fn hod.draw_quads(opts: DrawQuadsOpts) -> boolean  -- Draws textured quads (2048 vertices a frame).
fn hod.overlay.ready() -> boolean  -- The proxy's overlay layer is drawing (a D3D12 swap chain hooked); false: draw with hod.draw_quads instead. Lua only.
fn hod.overlay.quads(verts: table[], opts?: table) -> boolean  -- Quads on the overlay layer, 4 vertices a quad ({x, y, u, v, color} or {x, y, color}, 0xAARRGGBB); opts.space "world" or "screen". One frame.
fn hod.overlay.text(x: number, y: number, str: string, opts?: table) -> boolean  -- Text on the overlay layer (<=128 printable ASCII); opts color, size, style ("collision", "ai", "panel"), outline, space. One frame.
fn hod.overlay.text_width(str: string, opts?: table) -> number, number  -- Width and line height of a text in 1280x720 screen pixels for that size and style.

# ---------------------------------------------------------------- sound and music
fn hod.sound(cue: string, x: number, y: number) -> boolean, SoundHandle?  -- Plays a loaded bank's cue at (x, y); false over the 4 ms sound budget a frame.
fn hod.sound_bank(xsb: string, xwb: string) -> boolean  -- Queues a sound bank with every stage.
fn hod.stop_sound(h: SoundHandle) -> boolean  -- Stops a sound at once.
fn hod.sound_playing(h: SoundHandle) -> boolean?  -- The cue is still playing.
fn hod.music(cue: string) -> boolean?  -- Switches this machine's music: true switching or playing, false no such track, nil not now (ask later).
fn hod.music_now() -> string?  -- The cue playing.
fn hod.voice_language(tag: string, lang: "en"|"ja"|"game") -> boolean  -- While the mod loads only: voices with this tag ("*" every tag) play in that language.

# ---------------------------------------------------------------- menus
fn hod.menu_text(slot: string, text?: string) -> boolean  -- A retained text row, e.g. "martial.<art>" (16 bytes, "{attack}" allowed); nil withdraws.
fn hod.item_text(item: integer, text_id?: integer) -> boolean  -- The item's description as a game text id; nil withdraws.
fn hod.item_name(item: integer, name?: integer|string) -> boolean  -- The item's name: a game text id or 1-63 ASCII characters; nil the game's own.
fn hod.menu_footer(item: integer, lv?: integer, mp?: integer) -> boolean  -- The item's menu footer shows "LV." and MP numbers (0-99999); both nil withdraw.
fn hod.menu_value(name: string, value?: integer|{set?: integer, add?: integer}, character?: integer) -> boolean  -- A number shown on the status pages only ("str", "atk", "resist.fire", ...); nil withdraws.
fn hod.menu_draw(sprite: Sprite?, frame: integer|MenuDrawOpts, x?: number, y?: number, opts?: MenuDrawOpts) -> boolean  -- Draws a frame on a menu screen until withdrawn; (nil, {screen, name}) withdraws a row.
fn hod.menu_draw_clear(screen?: MenuScreenName) -> integer  -- Withdraws this mod's menu_draw rows (on one screen or all); the count.
fn hod.menu_palette(costume: integer, row?: integer, character?: string) -> boolean  -- The palette row (0-255) a host character's body uses in the menus in costume 0-7; nil the game's row.

# ---------------------------------------------------------------- input
fn hod.input.suppress(p: Player, buttons: integer, reads: integer) -> boolean  -- Hides these buttons from the game for p's next reads (0-3600); 0 releases.
fn hod.input.history(p: Player, n?: integer) -> {held: integer, pressed: integer}[]?  -- The last n (1-16) input reads of this machine's player, newest first.
fn hod.input.inject(p: Player, buttons: integer, reads: integer) -> boolean  -- Adds these buttons to p's next reads (0-3600); 0 ends it.
fn hod.input.hold_for(opts: HoldForOpts) -> Rule?  -- Holds back a press up to a window so it arrives together with a second one.
fn hod.input.release(handle: Rule) -> boolean  -- Ends a hold_for.

# ---------------------------------------------------------------- debug tools (calls marked debug do nothing unless the mod's Debug option is on)
fn hod.debug.on() -> boolean  -- The mod runs in debug mode.
fn hod.debug.dump(value: any, depth?: integer) -> string  -- A readable text of a value (tables to depth 0-4, default 2).
fn hod.debug.assert(cond: any, msg?: string)  -- Debug: when cond is false or nil, logs msg and a traceback and turns the mod off.
fn hod.debug.box(box_or_x: Box|number, ...: any) -> boolean  -- Debug: a rectangle outline this frame: (box [, color [, opts]]) or (x, y, w, h [, color [, opts]]).
fn hod.debug.line(x1: number, y1: number, x2: number, y2: number, color?: integer, opts?: DebugDrawOpts) -> boolean  -- Debug: a line this frame.
fn hod.debug.point(x: number, y: number, color?: integer, opts?: DebugDrawOpts) -> boolean  -- Debug: a small square this frame.
fn hod.debug.text(x: number, y: number, str: string, opts?: DebugDrawOpts) -> boolean  -- Debug: ASCII text (128 characters) this frame.
fn hod.debug.watch(name: string, value: any) -> boolean  -- Debug: "name: value" in an on-screen table this frame.
fn hod.debug.fields(h: Handle) -> {name: string, value: any, writable: boolean}[]  -- Every catalogue field of h's kind, its value now and whether hod.set may write it.
fn hod.debug.hooks(base?: string) -> any  -- A character module's checked functions {base, module, entries}; no argument: the list of bases.
fn hod.debug.stats() -> table  -- Handler costs, memory, limits and queue counts for this start.
fn hod.debug.mark(name: string) -> boolean  -- Debug: starts a measured span in this handler entry.
fn hod.debug.measure(name: string) -> integer?, number?  -- Debug: instructions and CPU ms since name's mark.
fn hod.debug.net(on?: boolean) -> boolean  -- Debug: log this mod's net sends and receives (default true).
fn hod.debug.record(opts: RecordOpts) -> boolean  -- Debug: records a player's events and reads into the log (for hodtools test --from-log).
fn hod.collision_boxes() -> CollisionBox[]  -- The collision shapes of the last complete frame (up to 1024); the first call after a pause is empty.
fn hod.ai_view() -> table[]  -- What the proxy's enemy code decided in the last complete frame, one record per enemy; the first call is empty.
fn hod.debug_feed(name: string, stamp?: integer, max?: integer) -> any, integer?  -- Shapes an outside tool wrote to hodmods/debug/<name>.txt and its stamp; false, stamp when unchanged; nil no file.

# ---------------------------------------------------------------- number tables
const hod.elements.slash: integer = 0x20  -- Slash element bit.
const hod.elements.strike: integer = 0x40  -- Strike element bit.
const hod.elements.pierce: integer = 0x80  -- Pierce element bit.
const hod.elements.fire: integer = 0x100  -- Fire element bit.
const hod.elements.ice: integer = 0x200  -- Ice element bit.
const hod.elements.lightning: integer = 0x400  -- Lightning element bit.
const hod.elements.holy: integer = 0x800  -- Holy element bit.
const hod.elements.dark: integer = 0x1000  -- Dark element bit.
const hod.elements.curse: integer = 0x2000  -- Curse status bit.
const hod.elements.poison: integer = 0x4000  -- Poison status bit.
const hod.elements.stone: integer = 0x8000  -- Stone status bit.
const hod.mp_sources.other: integer = 0  -- mp_gain source: anything else (regeneration).
const hod.mp_sources.hit: integer = 1  -- mp_gain source: a hit.
const hod.mp_sources.curse: integer = 2  -- mp_gain source: the curse status's drain (a negative amount).
const hod.mp_sources.item: integer = 3  -- mp_gain source: an item.
const hod.mp_sources.hearts: integer = 4  -- mp_gain source: hearts.
const hod.cast_kinds.weapon: integer = 1  -- Cast kind: weapon.
const hod.cast_kinds.subweapon: integer = 2  -- Cast kind: sub-weapon.
const hod.cast_kinds.soul: integer = 3  -- Cast kind: soul.
const hod.cast_kinds.dark_magic: integer = 4  -- Cast kind: dark magic.
const hod.cast_kinds.spell: integer = 5  -- Cast kind: spell.
const hod.cast_kinds.glyph: integer = 6  -- Cast kind: glyph.
const hod.cast_kinds.spirit: integer = 7  -- Cast kind: spirit.
const hod.cast_kinds.beast: integer = 8  -- Cast kind: beast.
const hod.cast_kinds.weapon_skill: integer = 9  -- Cast kind: weapon skill.
const hod.cast_kinds.martial_art: integer = 10  -- Cast kind: martial art (hod.cast_skill performs the character's own art).
const hod.cast_kinds.union: integer = 11  -- Cast kind: union.
const hod.item_kinds.money: integer = 1  -- Item type: money.
const hod.item_kinds.hearts: integer = 2  -- Item type: hearts.
const hod.item_kinds.weapon: integer = 3  -- Item type: weapon.
const hod.item_kinds.armor: integer = 4  -- Item type: armour.
const hod.item_kinds.subweapon: integer = 5  -- Item type: sub-weapon.
const hod.item_kinds.soul: integer = 6  -- Item type: soul.
const hod.item_kinds.darkmagic: integer = 7  -- Item type: dark magic.
const hod.item_kinds.spell: integer = 8  -- Item type: spell.
const hod.item_kinds.glyph: integer = 9  -- Item type: glyph.
const hod.item_kinds.spirit: integer = 10  -- Item type: spirit.
const hod.item_kinds.beast: integer = 11  -- Item type: beast.
const hod.item_kinds.martial: integer = 12  -- Item type: martial art.
const hod.item_kinds.consumable: integer = 13  -- Item type: consumable.
const hod.item_kinds.special: integer = 14  -- Item type: special.
# menu screen names with "-" are not Lua identifiers: the generator writes them as ["menu-823E6340"] keys
const hod.menu_screens.select: integer = 0  -- Menu screen: Character Select.
const hod.menu_screens.equip: integer = 1  -- Menu screen: the equipment screen.
const hod.menu_screens.menu-823E6340: integer = 2  -- Menu screen: a footer screen, named by its game function.
const hod.menu_screens.menu-823F4090: integer = 3  -- Menu screen: a footer screen, named by its game function.
const hod.menu_screens.menu-82434480: integer = 4  -- Menu screen: a footer screen, named by its game function.
const hod.menu_screens.menu-8243A600: integer = 5  -- Menu screen: a footer screen, named by its game function.
const hod.menu_screens.martial: integer = 6  -- Menu screen: the Martial Arts page.
const hod.menu_screens.select-confirm: integer = 7  -- Menu screen: Character Select's confirm (menu_draw refuses it).

# ---------------------------------------------------------------- events (hod.on(name, fn [, opts]))
event frame(p: Player?, dt: number)  -- Once a frame (global, p nil); with filter player = p or true, each player's own frame. Filter: player, character.
event tick(p: Player?, dt: number)  -- Once per 1/60 s of frame time (at most 4 a frame); per player with filter player. Filter: player, character.
event before_update(p: Player, dt: number)  -- Before a player's native update. Filter: player, character.
event after_update(p: Player, dt: number)  -- After a player's native update. Filter: player, character.
event stage_start()  -- A stage starts; hod.on may also be called here.
event stage_end()  -- A stage ends.
event spawn(h: Handle)  -- An object appears. Filter: kind ("player"|"enemy"|"actor"|"shot").
event remove(h: Handle)  -- An object is removed. Filter: kind.
event death(h: Handle)  -- An object dies. Filter: kind.
event revive(p: Player)  -- A player revives.
event input(p: Player, held: integer, pressed: integer, released: integer) -> InputAnswer?  -- This machine's player's buttons, before its native update. Filter: player, character.
event cast(p: Player, kind: integer, index: integer, level: integer) -> CastAnswer?  -- A skill, item, sub-weapon or art starts. Filter: kind, index. Option miss=.
event cast_preload(p: Player, kind: integer, index: integer) -> CastAnswer?  -- The game preloads a skill's resources ("native" or "handled"). Filter: kind, index.
event cast_fire(p: Player, kind: integer, index: integer, level: integer, x: number, y: number, dir: integer)  -- A handled cast reached the frame the game would make its object. Filter: kind, index.
event equip(p: Player, slot: integer, item: integer)  -- An equipment slot (0-14) changed. Filter: player, character.
event hurt(target: Player|Enemy, source: Handle?, amount: number, elements: integer, status: integer, by: Player?) -> HurtAnswer?  -- Before damage lands. by: the player behind the source. Filter: character.
event hit(attacker: Handle?, target: Handle, hp_lost: number, elements: integer, strike: Handle?)  -- After an attack lands; strike is the hod.strike that made it, if any.
event attack(p: Player, hit: Handle?) -> AttackAnswer?  -- A player's own native hit is built. Filter: player, character.
event mp_gain(p: Player, amount: number, source: integer) -> number?  -- MP is gained (hod.mp_sources); return the new amount.
event mastery(p: Player, kind: integer, index: integer, points: integer) -> number?  -- The game awards mastery; return the new points. Filter: player, character.
event subweapon_cost(p: Player, item: integer, cost: number) -> number?  -- The B-slot item's MP cost is read for a throw; return the new cost. Filter: player, character.
event anim(p: Player, clip: integer, frame: integer, motion: integer)  -- A player's body animation clip or drawn frame changed. Filter: player, character.
event draw_body(p: Player, frame: integer, palette: integer)  -- A player's body is about to be drawn (a notice; register at load only). Filter: player, character.
event menu(screen: integer, character: integer?)  -- A menu screen draws (hod.menu_screens code; character on the equipment screen). Filter: screen.
event store(reason: string)  -- The store is ready: "loaded", or "profile" after a profile change. Migrate here.
event think(e: Enemy, dt: number)  -- One of the mod's own enemies thinks (instead of or beside its base think). Filter: enemy.
event dying(e: Enemy) -> DyingAnswer?  -- One of the mod's own enemies starts dying (once). Filter: enemy.
event shot_think(s: Shot, dt: number)  -- One of the mod's own shots thinks. Filter: shot.
event character_spawn(p: Player)  -- A host player of the mod's character is made (stage start or join, local and remote). Filter: player, character.
event character_off(p: Player, reason: any)  -- Named by the engine but never sent (the whole mod goes off instead).
event state_enter(p: Player, state: string|integer)  -- A host character enters a state (script id or native number). Host characters only. Filter: player, character.
event state_exit(p: Player, state: string|integer)  -- A host character leaves a state. Host characters only. Filter: player, character.
event land(p: Player)  -- A host character's native landing. Filter: player, character.
event display(p: Player, state: string|integer, a: integer?, b: integer?)  -- A remote copy enters a script state (a replay: draw and sounds only). Filter: player, character.
event item_use(p: Player, kind: integer, index: integer, how: "button"|"pickup") -> CastAnswer?  -- A consumable is about to be used. Filter: kind, index, player, how. Options result=, miss=.
event pickup(p: Player, kind: integer, index: integer, x: number, y: number, src: Handle?) -> CastAnswer?  -- An item is about to be given (x, y: the player's position). Filter: kind, index, player. Options result=, miss=.
event hurt_react(p: Player, kind: integer, native: integer, from: integer) -> HurtReactAnswer?  -- A host character's native hurt reaction is chosen (Lua only). Filter: player, character.
event hurtbox_touch(h: Rule, attacker: Handle?, kind: string)  -- A touch-mode hod.hurtbox was touched: kind "weapon", "subweapon", "strike", "shot", "enemy", "player", "hazard" or "other".
# net:<name> is not registered with hod.on: use hod.net.on(name, fn(sender, value)).

# ---------------------------------------------------------------- named in the spec, not in the engine
skip hod.damage  -- Never built: all damage goes through colliders (hod.strike, hod.damage_rule).
skip hod.saved  -- Not built: use hod.saved_equip and hod.owned(nil, ...).
skip hod.save_slot  -- Never built: use hod.saved_equip.
skip hod.floor_below  -- Dropped in v0.45: a hod.cells column and hod.floor_push.
skip hod.time  -- Not in the engine (no clock a script can read; count frame or tick events).
skip hod.local_player  -- Not built: hod.players() and p.is_local.
skip hod.enemies  -- Not built: hod.actors{kind = "enemy"}, hod.nearest_enemy, hod.enemy_boxes.
skip hod.owner  -- Not built: a shot's owner field.
skip hod.shapes  -- Not built: hod.enemy_boxes, hod.collision_boxes.
skip hod.union_box  -- Not built.
skip hod.invulnerable  -- Not built: hod.damage_rule{cancel = true}.
skip hod.fire_subweapon  -- Not built: hod.cast_skill.
skip hod.with_override  -- Dropped in v0.45: modifiers and host template fields.
skip hod.override_during  -- Dropped in v0.45: modifiers and host template fields.
skip hod.martial_art  -- Not built: hod.cast_skill{kind = "martial_art"} and host-character states.
skip hod.buff  -- Not built: hod.modifier{seconds = n}.
skip hod.spawn_actor  -- Not built: declared enemies and shots, or hod.draw.
skip hod.remove  -- Not built: hod.shot_end, hod.enemy_kill.
skip hod.gravity  -- Not built: the gravity modifier or a host character's move.gravity_scale.
skip hod.ceiling  -- Built as hod.ceiling_push.
skip hod.is_water  -- Not built: hod.cell / hod.cell_mask.
skip hod.palette  -- Not built: palette options on hod.draw and hod.body_override.
skip hod.draw_layer  -- Not built: hod.enemy_sprite, hod.shot_sprite.
skip hod.voice_bank  -- Not a call: the character entry's voice_bank.
skip hod.enemy_tick  -- Refused by design: each mod owns only its own enemies (the think event).
skip hod.input.claim  -- Not built: the input event's consume / buttons answer.
skip hod.input.combo  -- Not built: hod.input.hold_for.
skip hod.icon  -- Not built.
skip hod.destroy_hazard  -- Not built.
skip hod.hazards  -- Not built.
skip hod.point_solid  -- Not built: hod.cell.
skip hod.state_rule  -- Not built: hod.hurt_rule and state events.
skip hod.shot_set  -- Not built: hod.shot_move, hod.shot_place, hod.shot_sprite.
skip hod.base_call  -- Not built.
skip hod.debug.show  -- Not built: the hod.debug draws and the debug panel.
skip hod.frame  -- Named in the spec's text; the engine has no such call (see hod.frame_rect).
skip hod.icon_fallback  -- Named in the spec's text; the engine has no such call.
skip hod.icon_info  -- Named in the spec's text; the engine has no such call.
skip hod.result  -- Named in the spec's text (a deferred spend_mp's result); the engine has no such call.

# ---------------------------------------------------------------- functions the script defines (hot reload, v0.70)
global on_unload() -> any  -- Optional. The OLD scripts' hook, called once before a reload tears them down. Return plain Lua data (no handles, functions or cycles) to carry it to on_reload. Lua only.
global on_reload(old_state?: any)  -- Optional. The NEW scripts' hook, called once after the new top level and before the mod is on again, with a copy of what on_unload returned (nil if none or it failed). Lua only.
```
