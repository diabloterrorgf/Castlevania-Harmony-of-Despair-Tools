# The CotM enemies as behaviour mods: gap list and engine plan (HoD proxy, 2026-11-30)

Spec §11 step 4 (§9 "Enemies"): Poison Worm, Skeleton Bomber and Cerberus re-made as scripts + data, side by side with
the compiled overrides in `tools/cotmmodule/src` (the Catacombs port of Dana's modules). Design by the HoD proxy
session (Opus) from the port's sources, `docs/research/CATACOMBS_PORT.md` §2.3-2.5, `INVENTORY_FAMILIARS_CATACOMBS.md`
§2-§6 and `docs/research/ENEMY_AI.md` (DLC stand-ins). Static facts with file:line refs: the session notes'
`COTM_BEHAVIOUR_FACTS.md` (not kept in the repo).

## 1. How a behaviour enemy is reached

A CotM enemy is a clone of a DLC module (Bat for the worm and the bomber, Legion for Cerberus) at a fixed clone slot
(0x86000000-0x87F00000, 1 MB each; the CotM ones are pinned to 0x87600000-0x87F00000). The game makes an **exe
stand-in** for it (constructor `82250B78`), which loads the module, calls its factory and keeps the module object at
`stand-in + 62424`. Every per-frame call into the module goes through the module object's vtable (`obj+0`, 309 slots):
s7 think (from the stand-in's `82252E88`, f1 = dt), s31 damaged (`822544C0`, r4 = attacker id or -1), s32 died
(`82254578`, after the kill count `82247990`), s2 init, s3 activate, s103 the bank name.

**Hook (no module code touched, no hodproxy.cpp change):** a hub row "behaviour" on `82250B78`, after the original:
when the new module object's vtable lies in a slot a behaviour mod declared, the object's `obj+0` is pointed at a copy
of that vtable (one per declared enemy, in a hub block) whose s7 is the hub thunk `behaviour/enemy_think`. This is
how the base clones (`bcx`) and the strikes already work. The thunk runs the mod's `think` handlers and calls the
original s7 (by its guest address, through the dispatcher) beside or not at all ("instead"). While the stand-in is
dying (`+466`) or the module asked to die (`obj+64`) the original always runs (the template's death).
The stand-in's own think wrapper `82252E88` is not a hook point: it also does the push/pull sync (0x5DB0 host bytes).

## 2. What the three enemies need, and what the engine has

| Need (port source) | Engine today | Part |
| --- | --- | --- |
| Own think per frame, instead of / beside the template's (all three) | none | **A** |
| Position, velocity, facing, HP, the target player's position (all) | player fields only | **A** |
| Set the velocity (all: the exe pulls module +0xAC/+0xB0 and moves the stand-in) | none | **A** |
| Kill itself (module +64 = 1: the exe's kill path, drops and Compendium) | none | **A** |
| Random, math, timers, per-enemy state | Lua, `hod.vars(e)`, timers | have |
| Floor / wall probes (bomber, Cerberus) | `hod.floor_push`, `hod.wall` (need a game scope: the think gives one) | have |
| Ceiling probe 823C29C8 (Cerberus, orb spells) | none | C |
| Sounds by cue + bank (Cerberus: 7 cues) | `hod.sound`, `hod.sound_bank` | have |
| Hit reaction: absorb (Bat: clear +0x44D2), wake on hit (Cerberus s31 after) | `hurt`/`hit` see the stand-in (inferred) | **B** |
| Custom death for n ticks, then the template's death (worm 60, bomber 32, Cerberus 450) | `death` at the kill count only | **B** |
| Fire enemy shots: a 60-byte request on module +0x1C8 (category, id, x, y, power, attributes, marker, owner) | none | **C** |
| Preload the shot modules (requests on the first s1 call, drained once by the stand-in constructor) | none | **C** (open question 3) |
| Puppet shots: the owner writes each shot's position/frame/flip/rotation/scale every frame (bomb, beam, orbs, bolts, debris) | none | **D** (shot think on shot modules, the same vtable-copy route on `8248DB90`'s module object) |
| Sprite control: animation, frame, flip, shown, palette, scale, rotation (Bat: the sprite request +0x2B8; Legion: 31 layers via +0x2C8) | none | **E** (per template, named in the manifest) |
| Poison touch (+0x1DC \|= 0x4000 at setup), floor-walker preset, collision off at death (+0x229), Legion's hidden layers and corpse mask, the bank name (s103: a thunk in the copy) | none | **F** (named options, never raw pokes) |
| Souls and the Lightning Orb spell (player-side shot modules) | none | **D2** (user 2026-11-30: no native code stays) |

## 3. Engine parts

**A. Enemy think and fields (batch 1).**
- Manifest line `enemy <id> <slot hex> beside|instead` (≤16 per mod; slot 0x86000000..0x87F00000, 1 MB aligned; a slot
  another mod declared refuses the mod). The Mod Loader writes it from the mod's enemy list (the clone's slot).
- `hod.on("think", fn(e, dt), {filter = {enemy = "<id>"}})`: Lua; only the declaring mod's handlers run; no filter = all
  of the mod's enemies; an id the mod didn't declare raises. Runs on the enemy's update worker, in a game scope, with
  the handler budget charged to the global owner. A busy mod lock skips that frame's think (counted; never queued).
- `hod.get(e, f)` for enemy handles: `x`, `y`, `vx`, `vy`, `facing` (±1), `hp`, `hp_max`, `alive`, `target_x`,
  `target_y` (the stand-in: +88/+92, +128/+132, +120, +152/+156, +466, +96/+100).
- `hod.enemy_move(e, vx, vy)` (px/s, module +0xAC/+0xB0) and `hod.enemy_kill(e)` (module +64 = 1): only on the
  calling mod's own enemies, only while alive.
- WASM: later (with B).

**B. Hit and death control** (built 2026-11-30, offline only). `hurt` answers `{absorb = true}` on the declaring
mod's own enemies: the proxy marks the object and clears the template's hit flag (Bat +0x44D2, the byte its s31 sets)
before its next think, so the order of the hurt hook and s31 doesn't matter (no s31 thunk). A new event `dying(e)`
-> `{sequence_ticks = n}` (0..1800), not `death`: `death` stays the queued after-the-fact notice for every enemy, and
the answer is needed inline, from the declaring mod only. It runs at the first think after dying starts (stand-in
+466 or module +64); for n think frames the template's think doesn't run and the mod's `think` handlers do
(`e.death_ticks` n..1; `hod.enemy_move` allowed), then the template's death. Lua only (WASM later, with part A's).

**C. Enemy shots** (built 2026-11-30, offline only). `hod.enemy_shot(e, {id, category = 11, x, y, power = 1,
attributes = 0x40000000, marker = 0})`: one 60-byte request appended to module +0x1C8, grown with the allocator and
free the game writes into the template's module globals (`kEnemyTemplates[].alloc_at`: Bat +0x314A4, Legion +0x31564,
from the clone's base; so the enemy needs `option template`), filled as the port's `FillShot` (registry path, +0x30 =
0). Allowed only from that enemy's own `think` / `dying` handlers (the worker's `thinking` mark), because the exe drains
the list from the same update and nothing else may write it meanwhile. `preload <enemy id> <category> <shot id>` lines
(≤4 per enemy). `hod.ceiling_push(x, y)` (823C29C8, GF_CEILING_PUSH, needs a stage).

**D. Shot think** (built 2026-11-30, offline only). `shot <id> <slot> beside|instead` lines (sharing the enemies'
table, slot space and counts). A hub row after the shot constructor `8248DB90` (r3 the exe wrapper, module object at
+0x180) gives a declared shot's module object a vtable copy (the enemies' block, at its declaration's place) whose s9
update (+36) is the thunk `behaviour/shot_think`: the template's update beside (first) or not at all, then the mod's
`shot_think(s, dt)` handlers (`{shot = id}` filter). Fields `x y vx vy` (+0x5C..+0x68), `marker` (+0x21C), `owner`
(the wrapper's +0xA4 handle resolved to an enemy); `hod.shot_move`, `hod.shot_end` (option `template legion_body`
only: velocity 0, +0x324 = 4, its update; after that only its update runs). "life" is template-specific and left out.
The shots the skill factory makes (82487EF8 -> 8248E1C8: the souls and the Lightning Orb spell pieces) are not
reached by D's hook: part D2.

**D2. Player-side shots: souls and the Lightning Orb** (user, 2026-11-30: nothing may stay in the compiled CotM port,
`tools/cotmmodule/src`; everything not in the base game is made in Lua or WASM). To build:
- the same vtable copy after the skill factory's registry constructor 8248E1C8 (verify first: that it is the path the
  soul and spell shots take, its r3 and where it keeps the module object; ENEMY_AI.md "req+48 != 0"), so `shot` lines
  cover these modules too;
- the souls' and spell's needs from the port (cotm_orb_spell.h, pworm_soul.cpp, sbomb_soul.cpp, cerbs_soul.cpp,
  cerbs_spell.cpp): what the shot struck (wrapper +0xB8/+0xBC), the caster (wrapper +0xA4), the soul's level
  (+0x204), the end by its own timer (+0x320 past +0x32C), the "end now" slot 16 swallowed for a live bomb (a thunk in
  the copy), and spawning the Cerberus bolt pieces as caster-owned shots through 82487EF8 (`hod.spawn_shot`, owner =
  the caster);
- then the soul and spell scripts in part G, and the compiled port removed from the CotM package.

*Built 2026-11-30 (HoD proxy, Opus; offline only):* verified in the recompiled code that `8248E1C8` is called only by
the factory, r3 is the wrapper and the module object is stored at +0x180 (+384), as in `8248DB90`; a hub row after it
runs the same copy step (`behaviour_shot_made`). New: shot template `option <shot> template zombie_soul` (update
+0x11D38, "end now" s16 +0x12038); fields `s.owner` (an enemy, or a player the engine has seen this stage), `s.level`
(+0x204), `s.struck` (a stamp of wrapper +0xB8/+0xBC that changes on each new contact), `s.dir` (+0x324) and `s.ends`
(zombie_soul); `hod.shot_place(s, x, y)`; `hod.shot_keep(s, on)` (zombie_soul: the copy's s16 is the thunk
`shot_end_now`, which swallows and counts the call while on); `hod.shot_end` also ends zombie_soul (velocity 0, +0x320
past +0x32C at each think, then its update); `hod.spawn_shot(s, {kind, id, x, y, dir, level})` (82487EF8 with s's
owner handle, only from s's own `shot_think`; while it runs, a shot whose update the factory calls runs no handlers,
and an instead shot's template waits, as the compiled pieces wait for their link). Lua only (no WASM imports yet).
Tests: `tools/hodproxy/tests/harness/test_bh_game_enemy_cd.inc` (game suite 464). Game checks owed: that the factory's shots
reach the hook (log "shot ... gets the shot think thunk" on a cast), that s16 is what a hit calls, `s.owner` on a
player's cast (the handle's object is the player update's), and that a spawned piece hits as the caster's.

**E. Sprites of an enemy.** `hod.enemy_anim(e, n)`, frame, flip, shown, palette, scale, rotation, per template.

*Built 2026-11-30 (HoD proxy, Opus; offline only), with the proof's gaps (proof-cotm-enemies/README.md):*
`hod.enemy_sprite(e, {anim, flip, shown, palette})` (template bat: the sprite +0x2B8; legion: layer 0 of +0x2C8; anim
as the templates' own request: +0x00, +0x54 0, +0x2B 1, +0x28 0, +0x1C 1, +0x10 1.0) and `hod.shot_sprite(s, {anim,
flip, shown, rotation, scale_x, scale_y, hide_layers})` (legion_body, zombie_soul: the body sprite +0x258, anim only
when it differs; hide_layers: the extra layers +0x268..+0x26C, at most 8). The Bat's sprite sync (+0x40 to +0xC4)
after an instead think and in a death sequence. `hod.enemy_boss_start(e)` (stand-in +62 = 1, alive only). The dying
answer's `template = "beside"`: the template's think runs each sequence frame before the mod's (and stays wrapped
the same way on every dying frame after the sequence), with `no_corpses`
(before and after), `hide_layers` (after) and the new option `own_shots_only` (bat/legion: the module's requests cut
to the enemy's preload lines' (category, id) after the template's think). Enemy fields `on_floor`, `wall_left`,
`wall_right` (module +0x258/+0x260/+0x264, signed); shot fields `state` (legion_body +0x324, zombie_soul +0x318),
`wall_left`, `wall_right` (+0x23C/+0x240); `hod.shot_end(s, "die")` (legion_body state 2); `hod.shot_mode(s,
"beside"|"instead"|nil)` per shot from its next think. Tests: `tools/hodproxy/tests/harness/test_bh_game_enemy_e.inc` (game
suite 486). Game checks: the cotm-enemies side-by-side list (the coordinator's notes).

**F. Named options** (built 2026-11-30, offline only): `option <enemy id> <name> [value]` lines: `template
bat|legion` (checked against the clone's s7 offset: Bat +0x117E8, Legion +0x12548), `poison_touch`, `floor_walker
[sensor]` (bat), `no_collision_dying`, `hide_layers a-b` (legion), `no_corpses` (legion), `bank <name>`. Thunks in the
same copy only where needed: s2 +8 (poison, floor walker; applied again at the first think in case the constructor
calls s2 before the copy is given), s3 +12 (layers; also at the first think), s32 +128 (corpse mask before and after),
s103 +412 (the bank name, a string after the copies in the same hub block). The Mod Loader writes the lines (part G).

**G. The three mods** (Lua, with their souls and the Lightning Orb from D2; no compiled port left) + clones without extra sources (Mod Loader / cotmkit side), offline tests, then the game
test beside the compiled modules (user's OK).

*Mod Loader side, first piece (built 2026-11-30, offline only):* the behaviour block's `"enemies"`: `[{"id", "slot",
"think": "instead"|"beside", "base": "bat"|"legion", "options": {poison_touch, floor_walker (true or 0-64 px),
no_collision_dying, hide_layers "a-b", no_corpses, bank}}]` (≤16), checked as `bh_loader.h`/`bh_enemies.h` at
ceaec0e check them (`behaviourmod.parse_enemies`), written by the start build as `enemy <id> <slot> beside|instead`
and its `option` lines after the rows; a clone slot declared by two mods, or over 48 enemies in all, refuses the start
as a row clash does (`enemy_clashes`, `hodmods.behaviour_mods`). Decisions (Opus, the user away): the slot is written
in the block (the clone's image base: the CotM clones are pinned, so it is known when the mod is made; deriving it
from the mod's enemy kit would tie the start to a built kit), and the template is `base` as the spec names it; the
spec's other enemy keys (stats, drops, soul, sprites, preload_shots, script, touch...) are refused until they are
built. Not yet: the three Lua mods; the game test. *Second piece (2026-11-30):* parts C + D's lines: an enemy's
`"preload_shots": [{"category", "id"}]` (≤4) as `preload` lines, and the block's `"shots": [{"id", "slot", "think",
"base": "legion_body"}]` as `shot` lines (sharing the 16/48 counts and slots).
*Third piece (late 2026-11-30, offline only; Opus):* option `own_shots_only` (base bat or legion) and shot base
`zombie_soul`; the souls and the Lightning Orb as `souls.lua` in the proof folder (shot lines `pworm-soul` beside,
`cerbs-soul`, `cerbs-orb`, `sbomb-soul` instead; Cerberus's orbs and bolts are spell shots (8, 26) again, following
his rows); L1: with `cotmkit.SCRIPTED` on, all ten modules are plain clones and Cerberus's leaves out its slot-103
word (moduleclone `"scripted_drop"`). Proof offline: 66 checks. Still owed: the side-by-side game checks, then
SCRIPTED on and `tools/cotmmodule` out of the package.

## 4. Build order and checks

1. A (this batch), with tests (`tools/hodproxy/tests/harness`), a dev-proxy build and `check_proxy.ps1`.
2. B + F; 3. C + D; 4. E; 5. G. Each batch: suites, check_proxy, one Sonnet high review (MAJOR/CRITICAL only, 2 clean
   rounds, ≤3). Game tests only with the user's OK, via the test lock.

### Decisions taken for C + D (HoD proxy, Opus, 2026-11-30; the user was away)

- **Preloads (question 3): a later preload path.** The stand-in hook calls the game's own per-request preload
  `8248A690(category, id)` right after the constructor, on the same worker, for each new object of the enemy, instead
  of an s1 thunk installed at the factory's return (that would need a hook inside module loading). Why: same function
  and arguments the constructor's drain uses, no module code touched, nothing to race. Risk: if a preload must happen
  before something later in the constructor; the drain is the constructor's last step for requests (ENEMY_AI.md
  §2.2), so none is expected.
- **Preload lines name their enemy** (`preload <enemy id> <category> <id>`, not the plan's `preload <category> <id>`),
  so they run when that enemy is made, as the template's own preloads do.
- **enemy_shot only from the enemy's own think / dying.** A request written from another worker could race the
  exe's drain and the list's regrowth (a freed list being read). The port only ever writes it there.
- **The touch attributes are a number**, as the request carries it (the plan listed `attributes`); named flags can
  come later. Default harmless.
- **Shots share the enemy table** (one copy slot per declaration, the same 64 KB block), so no new block or limits.

## 5. Open questions to settle in game

1. `82250B78`'s r3 is the stand-in and the module object is at `+62424` after it returns (ENEMY_AI.md says so).
2. The stand-in's think wrapper reads `obj+0` at each call (a virtual call), so the copy takes effect from the next
   frame.
3. Preloads: the constructor drains the module's requests once after s1, inside the constructor, before our hook
   runs: part C needs either an s1 thunk installed earlier (the factory's return) or a later preload path.
4. Whether the exe pulls the module's velocity every frame for the Bat and Legion templates when their own think
   doesn't run ("instead").
5. Whether a module unloaded between stages and reloaded at the same slot keeps the vtable's words (the copy is
   checked against them at each constructor and rebuilt on a difference).
6. (B) Whether the enemy hurt hook (82246DF0 / 8245F478) sees a DLC stand-in, so `absorb` reaches it; and whether a
   held death (the template's think waiting n frames with +466 set) keeps the stand-in alive that long (spawned
   enemies are deleted when +284 and +466 are set: placed ones are the test case).
7. (F) Whether s103 is read only after the constructor (the bank option is given then), and whether s2 runs inside
   the constructor (then poison/floor walker start at the first think, one frame later than the compiled port's).
8. (C) Whether a preload asked after the constructor (8248A690 from the stand-in hook) loads the art in time for the
   first shot, and whether a request appended from the think (s7, from 82252E88) is fired by the same frame's drain
   (82252A68) or the next one.
9. (D) Whether the shot wrapper's +8 flags hold 0x38 bits at the constructor's end, whether the exe calls s9 through
   obj+0 each frame (the copy takes effect), and whether an `instead` shot is still moved by +0x64/+0x68.
