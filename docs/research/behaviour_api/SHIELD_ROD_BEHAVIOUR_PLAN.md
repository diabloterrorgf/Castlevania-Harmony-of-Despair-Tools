# Shield Rod as a behaviour mod: gap list and engine plan (HoD proxy, 2026-11-29 night)

Spec §11 step 3: the Shield Rod re-created from scripts + data alone, side by side with the compiled `shield-rod`
feature (`tools/hodproxy/shieldrod.h`, Dana's logic). This file lists what the mod needs that the engine lacks, the
engine parts that fill each gap, and the build order. Design by the HoD proxy session (Opus), from shieldrod.h and the
engine as of `b880e66`.

## 1. What the Shield Rod does, by primitive (shieldrod.h), and what the engine has

| Shield Rod needs | shieldrod.h | Engine today | Gap |
| --- | --- | --- | --- |
| Per-frame driver per player | 82450658 after the guard | `after_update` (p, dt) | none |
| Held buttons, new presses (X 0x20, Y 0x40) | input block +0 | `input` event (local only) | a `held` field to read in `after_update` |
| Which hand guards (remote copies) | player +0x2F0 | - | `guard` field |
| Hand items (rod, shield) | *(+0x9C8) +0/+4 | `hod.get(p, "equip.0")` | none (shield items come from the data, not the category call) |
| MP check and spend | stats +8 write | `p.mp` read only | `hod.spend_mp` |
| Leech MP gain (hearts) | 8244E3C8 | - | `hod.restore_mp` |
| Leech HP | 8244E268 | `hod.heal` | none |
| Buffs ATK / DEF / INT | getter hooks | `hod.modifier` atk/def/int | none |
| Rod +5 ATK only for the rod's weapon | 824519C8 r4 == rod weapon | atk modifier for every weapon | `weapon=` filter |
| Fire/thunder/dark resistance (x0.5) | 8244BF10 f1 | `hurt` → `{amount=}` with element bits | none |
| Invulnerability 96 frames | 8244BF10 r3 = -1 | `hurt` → `{cancel=true}` | none |
| Buff sharing to players near the caster | the 6 player handles at 0x8291D968 +0x14 | handles only via events | `hod.players()` |
| Magic power P + (P/64+.25) x INT | INT getter 824526D0 | - | `int` field (the game's total, modifiers included) |
| Spell timelines (13 spells x 2 facings: ticks, quads, children, events, sounds, art pivots) | shield-rod.dat (binary, made by the Mod Loader's recipe from the disc) | `hod.data` JSON ≤ 4 MB | binary data views (`hod.bytes`) |
| Sounds by cue at a position | 82239218 (cue name, x, y) | - | `hod.sound` |
| Its own SE bank per stage | 82590680 + 82590878 | - | `hod.sound_bank` |
| Draw a frame with the art's pivot shift | sprite +116/+118 = pivot - origin | `hod.draw` (pivot "not in this build") | `pivot_x`/`pivot_y` options |
| PSX quads (pixel uv, colour per vertex, additive) | vertex rewrite | `hod.draw_quads` (uv 0..1 of the frame, AARRGGBB) | none (the mod maps uv and colours) |
| Shield sprites P_ARSH%02X (loaded by the game with the shield) | lookup by name hash | `hod.sprite(path)` (preloaded with the stage) | none expected; check in game that a weapon OPD loads through the skill preload |
| Attack areas (power, element, repeat window, repeat key, region split) | collider alloc/init/submit + thunks | - | `hod.strike` |
| "The Axe Knight touched an enemy" | resolve in the attack thunk | - | `hod.strike_touched` |
| Leech: a strike of its own took HP | 82246DF0 | `hit` event (attacker = the collider object) | `hit` reports the strike's owner and the strike |
| Axe Knight terrain | 823C2D80 floor push, 823C2468/823C2720 walls, stage size | - | `hod.floor_push`, `hod.wall`, `hod.stage_size` |
| Alucard Shield contact area | the guard rectangle at 823C4C40 (caller 8244B5B4) | - | `hod.guard_box` |
| Medusa homing | enemy shape centres at 823C4C40 (≤ 250 ms) | - | `hod.nearest_enemy` |
| Online: announce, replay without MP | 8244CA98 kind 11 / sub 1, r4 item, r9/r10 tags | cast hook skips kind 11/sub 1 | `hod.net.send` / `hod.net.on` |
| Status screen numbers (rod +5, buffs, resistances %) | 8245D9A0 | str only | left out (minor: menus only) |

## 2. Engine parts

Each part: its own header or section, tests in `tools/hodproxy/tests/harness` (suites in `run_all.ps1`), Lua first, WASM
imports where cheap (noted). Addresses: Wrexxial v0.6.0, the same the compiled feature uses (fingerprinted).

**A. Fields and plain calls** (`bh_game.h` / `bh_game_api.h` / `features.h` bridge):
- fields `guard` (player +0x924 -> +0x2F0, i32, -1 none), `held` (this machine's player: input block +0 held mask;
  0 otherwise), `int` (the INT total by the game's getter 824526D0, modifiers included: a game call, nil outside a
  scope);
- `hod.players()` -> the live player handles (the 6 entity handles at *(0x8291D968) +0x14 -> objects -> the engine's
  player handles, `obj_find`; players the engine hasn't seen are left out);
- `hod.spend_mp(p, mp)` -> bool: this machine's live player with MP ≥ mp, inside p's own scope (its update or a
  handler for p): MP -= mp now (stats +8, the bridge's one field write; the game has no MP spend for this, as
  Dana's);
- `hod.restore_mp(p, mp)` -> bool: deferred like heal, the hearts gain 8244E3C8 (r3 player, r4 0, r5 0, r6 1, f1);
- `hod.floor_push(x, y)` -> integer (823C2D80, ints; < 0 = the floor is that far above), `hod.wall(x, y)` -> bool
  (823C2468 or 823C2720), `hod.stage_size()` -> w, h (stage manager 0x8291D918 +16 -> map u16 +4/+6 x 16): game
  calls in a scope; nil/false outside one or without a stage.

**B. Binary data** (`bh_data.h`, loader): manifest line `bin <name>` -> `<name>.bin`, ≤ 32 MB per mod in all (kept
outside the Lua heap, counted apart from the 16 MB); `hod.bytes(name)` -> a read-only view: `v:len()`,
`v:unpack(fmt, off)` (little-endian; `b B h H i I f` = i8 u8 i16 u16 i32 u32 f32, `x` skips a byte; ≤ 32 values; off
0-based; out of range raises). WASM: `bytes_len(name, n) -> i32` (-1 unknown) and `bytes_read(name, n, off, dst,
len) -> i32` (bytes copied).

**C. Sound** (`features.h` + a small engine table): `hod.sound_bank(xsb, xwb)` (load only; ≤ 4 per mod; game paths
under `data/sound/`) queued once per audio queue (a stage) from a player's update, as shieldrod.h's ensure_sounds;
`hod.sound(cue, x, y)` -> bool: 82239218 now (inside a scope), false when the cue isn't loaded; cue `[A-Za-z0-9_]`
≤ 63 chars; ≤ 16 per frame per mod.

**D. `weapon=` on atk modifiers:** the getter's r4 (global weapon index) must equal it (`ev_modifiers`' weapon
argument, -1 today).

**E. Draw pivot:** `pivot_x`, `pivot_y` (frame pixels, i16) on `hod.draw`, written at the scratch sprite +116/+118
(zero today). WASM's draw keeps its signature (pivot later).

**F. Net** (`bh_events.h` + the cast hook): `hod.net.send(p, name, value)` -> bool (p this machine's live player, in
its scope; value 0-65535; ≤ 4 per second per player per mod): the game's own spawn event 8244CA98 (r3 p, r4 value,
r5 11, r6 1, r9 = 16-bit hash of the mod id, r10 = 16-bit hash of name, both forced non-zero and never Dana's
"SR"/"OD" pair). Every machine's cast hook sees kind 11 / sub 1 (the sender's own call too): `hod.net.on(name,
fn(sender, value))` handlers of the mod with that id hash run (queued like a plain event). Payloads are untrusted.
Not testable on one machine beyond the sender's own delivery.

**G. Strikes** (new `bh_strike.h` + features.h): `hod.strike{owner = p, x, y, hw, hh, power, elements = bits,
repeat = s (0-2, default 1: the game's repeat-hit window +0x114), key = 0-3 (+0x9F 0xFC-0xFF: strikes with one key
share the target's immunity), life = s (default 0.12, ≤ 0.5), regions = bool (clip to the stage and make one per
collision region, as area_hit)}` -> handle or nil; ≤ 32 live per mod. The collider as shieldrod.h's `hit()` (the
game's alloc 825FC4B0, init 82481D60, own vtable copy with thunks "behaviour"/"strike_prepare" and
"strike_attack", submit 82484180), tagged "BHSK" at +0x190 with a global strike slot + generation at +0x184. A
collider is live while its slot's generation matches, its mod is on and its owner is alive. `hod.strike_touched(h)`
-> bool (its attack resolve met an enemy hurt record). The `hit` event gets a 5th argument, the strike handle, and
attacker = the strike's owner when the attack was a strike. Power is the damage the game takes (the mod applies
its formula: the magic rule needs `p.int`). Needs the collision guard (hubcore's lock): implied when behaviour mods
use strikes (hodproxy.cpp `hub_implied`, the coordinator's OK first).

**H. Guard box and enemies** (features.h, hooks on 823C4C40 only when a mod asked at load): `hod.guard_box(p)` -> l,
t, r, b (world) or nil (the held shield's guard rectangle at its registration, caller 8244B5B4, flags 0x80000010,
vtable 0x821E10C0, kept per player with the facing it was seen at and mirrored after a turn, as held_shield_bounds);
`hod.nearest_enemy(x, y, r)` -> h, x, y or nil (enemy shape centres from each shape's own getter, seen ≤ 250 ms,
inside the collision lock at order 95; r ≤ 2000).

**I. The mod** `tools/hodproxy/behaviour/proof/proof-shield-rod/`: `behaviour.txt` (`api 1`, `lua main`, `bin
spells`, `data settings`), `main.lua` (shieldrod.h's logic: combo, cast, MP, buffs + notices, sharing, timelines,
children, Axe Knight, Medusa, leech, sounds, draws, net replay), `settings.json` (the compiled feature's
shield-rod.txt values). `spells.bin` = the Mod Loader's `shield-rod.dat` (the same recipe output: never shipped).

## 3. Build order and checks

1. A, D, E (small; one review batch), with tests.
2. B, C (data views, sound), with tests.
3. F, G, H (net, strikes, guard box, enemies), with tests.
4. I: the mod, its offline checks (a fake bridge run of its tick loop in `test_bh_api` style), then the game test
   beside the compiled feature (`bh_proof.py` extended: Alucard, the rod + a shield, mode compiled vs lua).

Each batch: suites (`run_all.ps1`), `check_proxy.ps1`, one Sonnet high review (MAJOR/CRITICAL only, 2 clean rounds,
≤ 3). Game test only with the user's OK, via the test lock.

## 4. Open questions to settle in game

- The sprite +56 rotation unit (glyphs.h passes small values; shieldrod.h passes degrees, t.rotation x 360/4096).
  The mod passes what the compiled feature writes, so both draw alike.
- Whether `hod.sprite("data/opd/weapon/ar/p_arsh04.opd")` (the skill preload by game path) loads a weapon OPD the
  game already holds, or the draws must find the shield's own resource by name.
- Whether the spawn-event hook sees the sender's own 8244CA98 call (shieldrod.h's `!local` check says yes).
