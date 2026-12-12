# Field catalogue for the behaviour API (generic game fields only)

Goal: scripts name fields; the engine maps names to offsets. No offset ever reaches a script.
Everything here is v0.6.0 guest memory (PowerPC, big-endian; the engine does the byte swap). Offsets are hex unless written
"dec"; Dana's code mixes both (`player+88` is dec 88 = 0x58; `enemy+152` is dec 152 = 0x98). Floats are f32.

Source tags (all under work/cvhdmods_dl/x/CVHDmods-main/mods unless noted):
R = glyphs/src/refectio.cpp, A = glyphs/src/arma_custos.cpp, S = shield-rod/src/shield_rod.cpp,
F = familiars/src/alucard_familiar.cpp, N* = nathan/src (nd = nathan_dss.cpp, ndd = nathan_dss_damage.cpp,
nc = nathan_dss_combinations.h, np = nathan_projectiles_guest.h, nu = nathan_uranus_guest.h, ng = nathan_dss_guest.h,
npr = nathan_progress_guest.h, na = nathan_audio_guest.h, nt = nathan_tackle_guest.h, ncs = nathan_card_swap_guest.h),
H = core/runtime/hod_guest.h, HR = core/runtime/hurt_record_guest.h, PW/SB/CB = catacombs/src modules.
Line numbers marked "~" come from the inventories (not re-read); the rest I re-read in source.
Our ports: tools/hodproxy/*.h (P:glyphs.h, shieldrod.h, familiars.h, nathan.h), tools/nathanmodule/src (NM).

Script access column: **R** = read-only for scripts. **R/W** = scripts may set it (named, range-checked).
**act** = scripts may NOT write it; a generic action does (see section 11). "Dana" column: r = reads, w = writes.

Terms. "owner" = the player ENTITY (the object found by handle in the entity manager). "player" = the player
CONTROLLER/component, a second object that owner+0x924 points to (holds stats, input, facing). Dana's code calls the entity
`owner` and the controller `player`; I keep that split because both are needed.

---------------------------------------------------------------------------
## 0. Handles and object resolution (engine-side, scripts only see handles)

| Name | Type | Path | Script | Meaning / caveat |
|---|---|---|---|---|
| entity.handle | u32 handle | entity+0x04 | R | Generation handle. Low 16 bits = table index; valid when `table[(h&0xFFFF)*16] == h`. Scripts hold handles, never pointers; the engine resolves each use (H:12-23; S:90, R:72). A handle can go stale between frames: every API call must tolerate "entity gone". |
| entity.kind | flags | entity+0x08 | R | bit 0x02 player, bit 0x04 enemy, bit 0x10 hazard/projectile-like. Dana also excludes 0x1A ("busy/special") when scanning for enemies (F ~89, S:1299). Expose as `is_player`, `is_enemy`, `is_hazard` booleans, not raw flags. |
| entity.alive_flag | u8 | entity+0x17 | R | Enemies: dead/ignore byte (F:276, 651, 1004). Hazards: writing 1 deletes them (nc:328). Colliders: kill byte (S:1099). Expose `enemy.dead` (R); deleting = action. |

---------------------------------------------------------------------------
## 1. Player entity ("owner")

| Name | Type | Offset | Dana | Units / meaning | Used by | Caveat |
|---|---|---|---|---|---|---|
| player.controller | ptr (hidden) | entity+0x924 | r | Controller object; only valid if entity.kind&2 | R:83, A~70, S:172, F~89, nd (Owner), P glyphs.h:103 | Engine-internal; scripts never see it. |
| player.is_local | bool | entity+0x930 == 1 | r | 1 = this machine's player; other values = a remote copy ("online") | R:85, S:390, F:539, nd:2, ndd | Gate for every authority-bearing action (heal, MP, damage). Engine should apply it automatically; keep a readable `player.is_local`. |
| player.index | u32 | entity+0x938 | r | Net player number 0..5 | S:548, 654, F ~1303 | Log/ally lookup only; prefer `players[]`. |
| player.position.x | f32 | entity+0x8EC | r | World px, **body centre** (not feet) | S:276, R:312, F ~620, A | Recomputed every frame by the shared owner update (S:274). Y grows downward. |
| player.position.y | f32 | entity+0x8F0 | r | same | S:277, R:519 | |
| player.feet.x / .y | f32 | entity+0x8D4 / +0x8D8 | r (Nathan) | World px, Nathan's reference point (about 26 px below the centre in his shots: `y-26`) | nc:55, 77, 128, np:152, 201, nu | Two position pairs exist. Pick ONE as the API (`position` = body centre, `feet` = +0x8D4); do not mix them. Not verified: the exact y difference per character. |
| player.body_sprite | ptr (hidden) | entity+0x2C | r | The body sprite instance, copied by FX code | R:450, S:1003, F ~1562, ndd:105 | Never exposed. Gives `player.scale.x/.y` = body+0x28/+0x2C (R:314, F) and `player.mirrored` = body+0x1C. |
| player.equipment | ptr to 15 x u32 | entity+0x9C8 | r | Array of item ids by slot | A~218, S:395, 870, 901, F ~1274, nd | See section 4. |
| player.character | enum | controller vtable (+0 of controller) | r | Alucard = vtable 0x83002DA0; Nathan = his own rebased vtable | S:896, F ~947, nd | Expose `player.character` as an enum (alucard, shanoa, nathan, ...). Vtable constants are per v0.6.0 build. |
| player.is_alive (derived) | bool | stats.hp > 0 | r | | R:92 (also tests stats+308), A:82, S:198, F:94 | **Do not use stats+308**: Dana's own comment says it is not death (A:78, P nathan.h:460). |

Do NOT expose: owner+0xA64 (remote guard slot), owner+0x9CC (item lists).

---------------------------------------------------------------------------
## 2. Player controller (the "player" component)

| Name | Type | Offset | Dana | Units / meaning | Used by | Caveat |
|---|---|---|---|---|---|---|
| player.facing_left | bool | ctrl+0x250 == 1 | r | 1 = left, 0 = right. `facing` = +1/-1 for scripts | A:84-89, S:411, 510, F:954, nc FacingSign | **The only correct source.** The body sprite's mirror (+0x1C) lags a frame (R:366 comments, P glyphs.h:362). Some code tests `!= 0`, some `== 1`: treat nonzero as left (S:411) and confirm no value 2 occurs. |
| player.stats | ptr (hidden) | ctrl+0x58 (dec 88) | r | Stats block (section 3) | R:88, S:197, F:93, nd | |
| input.block | ptr (hidden) | ctrl+0x2C0 | r | Input block; word 0 = held buttons (section 5) | S:398, 897, F ~947 | Nathan reaches input differently: ctrl+0x60 -> +12 (+0 held, +4 pressed) (nd:172, npr:20). Same data, pick one. |
| player.guard_slot | i32 | ctrl+0x2F0 | r | Weapon slot of the shield being held, -1 none | S:393-395, 910 | Alucard only; only valid while guarding. |
| player.state_id | u32 | ctrl+572 dec (0x23C) | r | Native state machine id: 1..9 ground, 11..16 air, 23..25 attack, 37 command (Nathan) | nd:189, na:42, nc:211, npr:48 | Ids come from Simon's module (Nathan's base); Alucard/Shanoa ids unverified. Offer `player.state_id` read-only and let each character package define names. |
| player.motion_id | u32 | ctrl+584 dec (0x248) | r | Current motion/animation id | na:42, npr:48 | Same caveat. |
| player.motion_request | u32 | ctrl+0x248 | **w** (tackle) | Request a motion | nt:89 | Write via `play_motion()`, not a field. Note +584 dec = 0x248: same slot read as motion_id and written as request (nt:89) - confirm, not tested. |
| player.frame_dt | f32 s | ctrl+564 dec (0x234) | r | Last frame's delta, seconds | nd:176, npr:49, na:65 | Nathan clamps to (0, 0.1], else 1/60. Dana's other mods use f1 (frame seconds) of the player-update hook, clamp 0.25 (R:475). Expose one `time.dt` (see section 10). |
| player.pose_flags | u8 x2 | ctrl+7, +8 | w | Cast pose switch | nd:221, nt:89 | Internal; action only (`pose("cast")`). |
| player.pending_move | u32 | ctrl+0x134 | w (cleared) | Movement scratch | nt:83 | Internal; do not expose. |

---------------------------------------------------------------------------
## 3. Stats block (controller +0x58 -> stats)

| Name | Type | Offset | Dana | Units / meaning | Used by | Caveat |
|---|---|---|---|---|---|---|
| player.hp | f32 | stats+0x04 | r, **w** | Current HP | r: R:92, A:82, S:198, F:94. w: R:430, S:975, F:1456 | Dana writes it directly (clamped). Script: R only; change via `heal(n)` / `damage_self(n)`. |
| player.max_hp | f32 | stats+0x10 + stats+0x1C | r | **Sum** of two floats: base +0x10 and bonus +0x1C | R:427, A:276, S:973, F:1398, 1453 | Always read both and add. |
| player.mp | f32 | stats+0x08 | r, **w** | Current MP | r: S:558, F:935. w: S:570, 877, F:940 | Script: R only; `spend_mp(n)`, `restore_mp(n)`. |
| player.max_mp | f32 | not found in Dana's code | - | | | Needed (clamp for restore). Find the offset (likely near +0x0C or +0x14/+0x18); do not guess. |
| player.mp_regen | f32 /s | stats+0x2C | r, w (init) | Natural MP regeneration per second | nd:154 | A modifier, not a field: `mp_regen_bonus`. |
| player.speed_bonus | f32 % | stats+388 dec (0x184) | r, w (scoped) | Boots speed percent | nc:296-309 | Dana raises it only around two native calls then restores (DssSpeedScope, nd:282-286); a script should get `speed_modifier` with a duration, not the field. |
| player.speed_penalty | f32 % | stats+392 dec (0x188) | r, w (scoped) | Speed penalty percent | nc:296-309 | same |
| player.dead_flag | u32 | stats+308 dec (0x134) | r (R only) | Nonzero in some non-dying states | R:92 | **Not a death flag.** Do not expose. |
| player.attack / strength / intelligence / luck / defense | f32 | **no field**: computed by getter functions | - | Totals are functions: STR 82452658 (and 836D3670 for Nathan), INT 824526D0, weapon ATK 824519C8, physical DEF 82451AA8, LCK 836D3790 | A:415, S:1230-1244, 1331, nd:291-311 | There is no stat storage to write. Scripts declare `stat_bonus` records (add or multiply, optional condition); the engine chains them into the getters. Reading `player.int_total` etc. = calling the getter. |
| player.mastery_points | table | save model + 0x98E*4 + (char*50+n)*4 | r, w via game fn | Subweapon / glyph mastery | npr, R:497 | Awarded through game function 8245D008 (applies Master Ring); never write the table: writes go through `add_mastery(kind, index)`. Read by `hod.mastery(who, kind, index)` (spec v0.69; char here is the character id - 1). |
| player.status_active(n) | bool | controller vtable+328 query (status 0..2 = poison / curse / stone) | r | | F:1386 | A method call, not a field: `player.has_status("poison")`. Cure = `cure_status()` (F:1472 via 8244DCA0). |

---------------------------------------------------------------------------
## 4. Equipment, cards, inventory

| Name | Type | Path | Dana | Meaning | Used by | Caveat |
|---|---|---|---|---|---|---|
| equipment[slot] | u32 item id | owner+0x9C8 -> array, slot*4, 15 slots | r (w: card swap) | Item id in each slot | A:218-232, S:395-410, F~1274, nd, ncs | **Slot meaning is per character.** Alucard: 0/1 = X/Y weapons, 13 = Enchanted (familiar card). Nathan: 0 whip, 1 Y (Card Swap), 8..11 B variants, 12 action card, 13 attribute card (nd). Shanoa: weapons 0/1, glyphs later. Expose named slots per character, plus `equipment_any(item)`. |
| item.is_equipped(id) | bool | scan 15 slots | r | | A:218, S:929 | Convenience built-in. |
| item.copies_owned(id) | u32 0..9 | game->+0x1018 (save) + 0x3E8 + id, high nibble | r | Cards owned | F:424, ng:188, ncs:23 | Low bits = "acquired" flags. ids < 0x208B. |
| item.grant(id) | action | same byte, plus game fn 82459868 | w (nt:48, ncs) | | | **act** only (`modify_item`). |
| item.row(id).category | u32 | game fns 823C8BE8 (id->row), 8246C700 (row->category) | r | category 14 = shield | S:203-204 | Call, not field. Item id ranges (weapons 0x33..0x226; glyph item = 0x80D + glyph idx, A:220) belong in the item catalogue (data), not here. |
| equip_slot_class(id) / usable_by(char, id) | call | 823C96C8 / 823C98B0 | r | Card swap eligibility | ncs:32-34 | Not generic; skip unless card-swap becomes an API. |

---------------------------------------------------------------------------
## 5. Input

| Name | Type | Path | Dana | Meaning | Used by | Caveat |
|---|---|---|---|---|---|---|
| input.held | u32 mask | controller+0x2C0 -> word 0 | r | Currently held pad bits | S:398, 897, F:950, nd | Only meaningful for the LOCAL player; remote copies' input is not their pad (S:896 gates on local). |
| input.pressed (derived) | u32 mask | `held & ~prev_held`, kept by the engine | r | Rising edge | S:898-900, F:950 | Dana computes it per mod. Nathan's block also has +4 pressed (nd:172). Engine should own edge state per player. |

Pad bits (same in F:906 and S, N): LEFT 0x01, RIGHT 0x02, UP 0x04, DOWN 0x08, B 0x10, ATTACK_X 0x20, ATTACK_Y 0x40, RB/personal-skill 0x100 (Nathan, nd). F treats attack = 0x20|0x40 together. Expose names `left right up down jump(?) attack_x attack_y skill`; 0x10 = B is Nathan's label only, name unconfirmed for Alucard.
Writes: Nathan masks bits out of the native input before calling the original update (nd:226-228) = input.suppress(mask). **act**.

---------------------------------------------------------------------------
## 6. Enemy entity (exe object, entity.kind & 4)

All offsets decimal in ENEMY_AI.md 4.1; hex given here. "v0.6.0 verified" = ENEMY_AI.md or the Nathan port notes.

| Name | Type | Offset | Dana | Units / meaning | Used by | Caveat |
|---|---|---|---|---|---|---|
| enemy.position.x / .y | f32 | enemy+0x58 / +0x5C (dec 88/92) | r (wrongly +0x40) | World px, feet | ENEMY_AI.md 4.1; P nathan.h:441-447, NM nathan_dss_guest.h:89-96 | **Dana read +0x40/+0x44 for enemies; on v0.6.0 that holds 0** (it is the PLAYER position slot). Use +0x58/+0x5C; +0x50/+0x54 = spawn point, +0x60/+0x64 = target (nearest player) position. Fallback to +0x40 only if +0x58 is exactly 0,0. |
| enemy.hp | f32 | enemy+0x98 (dec 152) | r | Current HP | S:1308 (EnemyHp), F:2032-2038 | Never written by Dana; damage goes through attacks. Compare before/after to detect real damage. |
| enemy.max_hp | f32 | enemy+0x9C (dec 156) | r (docs) | | ENEMY_AI.md 4.1 | Not used by Dana. |
| enemy.hp_percent | derived | hp / max_hp | - | | | |
| enemy.dead | u8 | enemy+0x17 | r | Dead/ignore byte | F:276, 651, 1004 | Also exe +466 (0x1D2) "dying" per ENEMY_AI.md; use +0x17 for "skip this target", +466 for "dying". |
| enemy.velocity.x / .y | f32 px/s | enemy+0x80 / +0x84 (dec 128/132) | docs | Integrated by the exe | ENEMY_AI.md 4.1 | Not used by Dana. |
| enemy.facing | f32 | enemy+0x78 (dec 120) | docs | > 0 = right | ENEMY_AI.md 4.1 | |
| enemy.record | ptr (hidden) | enemy+0xC0 | r, w (PW) | EnemyParam row; name at row+0x50 | F ~127, PW:205 | Writing it (small worm: own row copy) removes drops/souls/Compendium: expose option `drops=false` at spawn, never a field. |
| enemy.is_airborne / on_floor | u8 | enemy+0x126 (dec 294) | docs | Set when no feet point touches floor | ENEMY_AI.md 4.1 | |
| enemy.hurtboxes | list | engine hurt table (HR: header 16 B, 512 entries x 48 B: handle, time ms, region, kind 1 rect/2 circle/3 quad, centre x,y, l,t,r,b) | r | Live enemy hurt shapes, fresh <= 100 ms | F:1903-1949 (writer), HR, S:1295 (ring of 512), nc:15 | **Engine primitive, not a field**: `enemies.nearby(x, y, w, h)` / `nearest_enemy(r)`. Built from a shape-registration observer (823C4C40); polling the collision lists from the player update is unsafe (other threads rebuild them, HR comment). Box flags: 0x8 can be hit, 0x1 body, 0x10 guard geometry, 0x2 an attack (H:34). |

Enemy DLL-side object (Catacombs clones only; not for generic mods). Same base object in every DLC module (Bat, Legion...):

| Name | Offset | Dana | Meaning | Used by | Caveat |
|---|---|---|---|---|---|
| actor.target.x / .y | +0x9C / +0xA0 (dec 156/160) | r | Nearest player position | PW, SB, CB | matches ENEMY_AI.md 1.2 |
| actor.position.x / .y | +0xA4 / +0xA8 (dec 164/168) | r | Own position, feet | PW, SB, CB | The exe moves it from velocity |
| actor.velocity.x / .y | +0xAC / +0xB0 (dec 172/176) | **w** | px/s, exe integrates | PW, SB, CB (`vx = (target-cur)/dt` for puppets, CB:1099-1102) | Scripts: `actor.velocity` R/W is acceptable for an actor the script itself owns (clone enemies, scripted projectiles); a "move_to(x,y)" action covers the puppet case. |
| actor.facing | +0xBC (dec 188) | - | exe facing sign | ENEMY_AI.md 1.2 | |
| actor.hp / max_hp | +0x1E8 / +0x1EC (dec 488/492) | - | | ENEMY_AI.md 1.4 | Dana's PW:245 writes +0x98/+0x9C (exe object). |
| actor.attack_power | +0x1F0 (dec 496) | r | Pulled from the record | PW, SB (shot power = attack*0.6 etc.) | |
| actor.gravity_enabled | +0x229 (dec 553) | w | ENEMY_AI.md names it "gravity on"; Dana's SB:376 calls it "collision off on death" | SB:376 | Conflict in naming: verify before exposing. Expose `gravity(on)` action, not the field. |
| actor.floor_contact | +0x258; walls +0x260/+0x264 | r | Contact flags | PW | Dana's own offsets, not in ENEMY_AI.md; treat as unverified. |

---------------------------------------------------------------------------
## 7. Generic actor / projectile / attack collider (a short-lived native "hit")

Dana's one damage primitive: an 832-byte native collider (heap 828F57A4, alloc 825FC4B0, init 82481D60 (obj, 0, owner handle, 12),
vtable copy of 0x90 B from 0x821EA0F0 to hit+512 with 4 patched function slots, submit 82484180). Script-facing form: an
`attack` action with these named arguments; the offsets below are what the ENGINE writes.

| Name (attack arg) | Type | Offset | Dana | Units / meaning | Used by | Caveat |
|---|---|---|---|---|---|---|
| attack.x / .y | f32 | hit+0x2C / +0x30 | w | Centre, world px | S:344-352, F:486-507, nu:111 | |
| attack.rect (l,t,r,b) | 4 x i32 | hit+0x1A0..+0x1AC | w | World px rectangle | S, F, nu, nd:550 | Integer px. Large areas must be clipped to the map and split per map REGION or enemies in other regions are never hit (S:443-469). Engine should do this. |
| attack.damage | f32 | hit+0x110 | w | Final damage, engine applies defences | S, F, nu | Negative = ally heal (nu:203). Formula is a script expression (`magic_power`). |
| attack.repeat_window | f32 s | hit+0x114 | w | Seconds between repeat hits on one target | S, F, nd:550 | |
| attack.repeat_key | u8 | hit+0x9F | w | Separates repeat-hit histories | S, F | |
| attack.element | bitmask | hit+0xB0 low bits (|2|0x40 base) | w | Element bits | S, F:499, nc | **Conflicting tables, verify before naming:** F: fire 0x100, ice 0x200, lightning 0x400. S: fire 0x100, thunder 0x400, dark 0x1000, medusa 0x8000. Nathan (kMercuryElements): fire 0x100, ice 0x200, stone 0x400, curse 0x800, poison 0x2000, lightning 0x1000?, dark 0x8000. 0x400 is lightning for F and S, stone for N; 0x1000 is dark for S, lightning for N. Use the stage/game data (element enum in the game's tables) as the authority. |
| attack.team | u32 | hit+0xB0 high bits | w | 0x40000000 own team, 0x80000000 pvp | nu, ndd:580 (mask 15 when game mode ==2, else 12) | Engine decides from game mode. |
| attack.owner | handle | hit+0xA4 | w | Credit, kill credit, drops stay native | S, F, nu | Set from the caster; script passes `owner = self`. |
| attack.request_id | u32 | hit+0xAC | w | Request id for the collision resolver | F, S | Internal. |
| attack.tag / generation / age / status | u32 | hit+0x190 / 0x184 / 0x188 / 0x18C | w | Mod's tag ('SRKN', 'FMLG'), spell instance, ticks, submitted/resolved bits | S, F, nd | **Engine-internal lifecycle** (prepare/attack hooks 824823A0 / 824827F0). Not exposed. |
| attack.last_target | handle | hit+0x198 | r/w | Last enemy touched | S:1303 | Engine internal. |
| attack.velocity | f32 x2 | hit+0x44 / +0x48 | w (0) | Collider velocity, normally 0 | S | |
| attack.hit_contact | callback | `82484918` contact; 2nd probe 823C4E00 (flag 0x40000000 = probe only) | r | "Did it touch an enemy" | S:1149-1154, nd | Exposed as an event `on_hit(target)` plus `target.hp` loss, not as a field. |

Scripted projectile ("pool" in Nathan, "puppet" in Catacombs): not a native object; position, velocity, age, life, power, element, art id are the script's own variables. Fields Nathan stores (np.h:55): kind, x, y, vx, vy, age, life, next_hit, period, power, angle, element, half_size, art, timing, flags (die-on-hit, was-hit, face-left). These are script state, not engine fields. Catacombs puppets use shot-request records (position, category 0xB / id, variant, power, attributes, owner) and pass the engine an owner-owned row; skip as fields.

---------------------------------------------------------------------------
## 8. Sprite object (draw parameters; scripts name them, engine writes them)

Dana copies the owner's 192-byte body sprite instance, swaps the resource, sets these, calls the one draw primitive 823D2648
(sprite, frame, x, y, flip, tint, 0). Resource lookup by FNV-1 name hash through 823D2520. Layer = "after the owner draw",
cannot be chosen (R:262, S:1031). Draw parameters as a single `draw_sprite` action:

| Param | Type | Offset on the copy | Used by | Caveat |
|---|---|---|---|---|
| resource | name -> hash | copy+12 (via 823D2520) | R:187, A:143, S:1003, F, nd:224 | Name must belong to a loaded package. |
| frame | i32 | arg r4 | all | |
| x, y | i32 world->screen px | args r5, r6 | all | Engine converts world to screen incl. zoom (PlaceAt in nd). |
| mirrored (flip) | bool | copy+0x1C; arg r7 (2 = mirror) | R:366, S:1010 | Two mechanisms; engine picks. |
| scale.x / .y | f32 | copy+0x28 / +0x2C | R:314, nd:263, 339 | Negative = flipped; Dana uses abs() of the body's scale. |
| rotation | f32 radians | copy+0x38 (euler z) | S:510 (+56 dec), F ~1562 | |
| opacity | f32 0..1 | copy+0x50; or vertex alpha in r8 low byte | R:237-251, A, F | |
| blend | additive/alpha | copy+0x8C or +140 dec (0x8C) | R, S, F | |
| tint | RGBA | arg r8 | R, S | |
| palette | u8 | copy+0x55 (and +0x54) | nd, F | Costume palette 7 -> per-character palette (nd:204). |
| depth | f32 | copy+0x60 -> packet +0x19C | nd:407-414 | Sorts only inside one render list (+0x78). Card Swap uses list 6, depth 60000. |
| pivot / offsets | i16 | copy+116/118 dec, +48/52/56 dec | R, S | S uses table pivot minus origin. |
| vertex rewrite | per vertex x,y,color,uv | queued packet +424 -> 40-byte vertices | R (smoke), S (PSX quads), F (sword trail) | **Not a field:** needs `draw_quad(corners, uv, colors)` primitive. |

Enemy/actor sprites (Catacombs): per-layer `frame` (+0x00), `apply` (+0x1C), `shown` (+0x29), `mirror` (+0x30: 0 left, 2 right), scale (+0x38/+0x3C), palette (+0x5C u16), 0x84-byte layers. Expose `sprite.layer[n].frame/visible/mirror/scale/palette`; engine writes.

---------------------------------------------------------------------------
## 9. Stage / map

| Name | Type | Path | Dana | Meaning | Used by | Caveat |
|---|---|---|---|---|---|---|
| stage.loaded | bool | [0x8291D918] != 0 | r | A stage collision manager exists | S:290, 318, 444, nc | Guard for all terrain queries (a null stage crashed). |
| stage.width / height | px | [mgr]+16 -> map; map+4 / map+6 are **u16 tile counts**, x16 = px | r | Map size, tiles 16 px | S:445-449 | Region split uses +20 (region grid, u16/tile, high byte = region). |
| stage.tile_attr(x, y) | u8 | tile attribute byte | r | bit 0x01 floor, 0x02 solid wall, top bits slope shape; 0x08 = water | S:282-284 comment, nc | Prefer the query functions below, not raw bytes. Per memory game-collision-bits.md for the full list. |
| stage.floor_push(x, y) | i32 px (<= 0) | call 823C2D80(x,y,0,0) | r | Pixels the point must move UP to leave floor; 0 = not in floor | S:299, SB:63, CB:79, np | **Pass r5 = r6 = 0** (leftover registers crashed 823C29C8, CBO:91). Floor includes one-way platforms when flag 0. |
| stage.ceiling_push(x, y) | i32 | 823C29C8 | r | | SB, CB | same |
| stage.wall_at(x, y) / wall_push | i32 | 823C2468 / 823C2720 | r | Sideways push-out | S:301, SB | |
| stage.solid_at(x, y) | bool | 823C2340 | r | Attribute bit 0x08 **only** (NOT a floor test) | np:285, S:288-289 comment | Do not use it as a general "solid". |
| stage.players | handle[6] | [0x8291D968]+0x14 -> 6 handles | r | Player list | S:643-651 | Null entries and non-player entities are skipped. |
| stage.id / resources_epoch | opaque | [0x8291D920] (resource manager), [0x8291D9C4] (registry) | r | Changes with each stage load | R:203, A:158, 185 | Engine-internal: used only to re-trigger resource preload. |

---------------------------------------------------------------------------
## 10. Global game state

| Name | Type | Path | Dana | Meaning | Used by | Caveat |
|---|---|---|---|---|---|---|
| game | ptr (hidden) | call 82223348(0) | r | Singleton: save model at +0x1018, game mode at +0xFB8 | S:1143, F:421, nd:579, ncs:19 | Mode value 2 selects the PvP team mask (ndd:580); other values unnamed. |
| game.mode | u32 | game+0xFB8 | r | Single / co-op / PvP selector (2 = PvP?) | ndd:580 | Name unverified; expose only `game.is_pvp` once confirmed. |
| game.playtime | f32/u32 s | save + 0x2474 + char*4 (Nathan: char 12) | r | Per-character play time | npr:5 (kNathanTimeOffset) | Base of the offset (game or save) is not stated. Unverified. |
| time.dt | f32 s | f1 of the player-update hook; or ctrl+564 dec | r | Frame delta | R:475, A, S (uses frames), nd:176 | **Clamp at the engine: (0, 0.25]** (Dana) vs (0, 0.1] (Nathan). One `time.dt` and one `time.tick` (60 Hz fixed step with accumulator capped at 4; SB:405, CB:1079) cover everything. |
| time.tick_rate | const | 60 (game) / 59.7275 (CotM tables, nd) | - | | nd | Table conversions belong in the data, not the API. |
| rand | f32 | host RNG (own xorshift/LCG per mod) | - | | R:151, F:405, PW, nd (xorshift32 seeded per player) | Offer `random()` and `random_seeded(player)` for replay-safe effects. |
| audio.queue_epoch | opaque | [0x82930B10] | r | Changes when the native audio queue reloads | S:244, F:1410 | Engine-internal; for "sound bank still loaded?" |
| heap | ptr | [0x828F57A4] | r | Game heap for collider allocation | S:337, F:469, nu:105 | Engine-internal. |
| local_player | handle | call 8245CCE8(0) | r | This machine's player | S:1173, A:293, ndd:103 | Expose `players.local`. |
| network.is_replay (derived) | bool | engine flag during replayed casts | - | Spend/heal/save suppressed | nd (ReplayScope), S:1256-1262 | Engine sets; script never writes. |

---------------------------------------------------------------------------
## 11. Fields Dana WRITES that scripts must NOT write directly

| Dana write (offset, file:line) | Why not | Generic action instead |
|---|---|---|
| stats+4 HP, direct store, clamped (R:430, S:975, F:1456) | Bypasses popup, online record, death checks; F also uses native recover 8244E268 | `heal(amount, popup=true)`; `damage_self(amount)` (nc: Jupiter+Black Dog drains 1%/s); local-only handled by engine |
| stats+8 MP (S:570, 877, F:940) | Hearts/MP use their own recover convention (8244E3C8 with f1=1, r5=0, r6=1) | `spend_mp(n)` (checks enough, refuses with the standard cue), `restore_mp(n)` |
| stats+0x2C MP regen (nd:154) | Permanent engine state; hard to undo | `modifier: mp_regen_bonus` with an owner (removed with the mod) |
| stats+388 / +392 speed (nc:296-309) | Dana raises and restores around native calls (RAII) | `modifier: speed_percent` with duration/condition |
| STR/INT/ATK/DEF/LCK return values (A:415, S:1230-1331, nd:291-311) | They are function results, no field | `stat_bonus` records (add / mul, only-bonus-part, condition) |
| status-screen out block +0x10/+0x14/+0x18/+0x1C/+0x20/+0x3C/+0x44/+0x4C (A:299, S:1165-1200) | Menu display of the same bonuses | Engine derives it from `stat_bonus` (inverse ATK formula is the engine's job, A:306) |
| launcher+0x9C "already fired" (R:443) | Per-cast engine bookkeeping | Engine only; `cast` callbacks fire once |
| owner+0x8D4 / 0x8D8 position pin (nd AnchorSummon :24) | Moves the player entity directly | `anchor(on/off)` or `move_to(x,y)` action |
| ctrl+0x248 motion request, +7/+8 pose flags, +0x134, velocity fields +0x150/+0x158 (nt:83-89) | Corrupts the state machine | `play_motion(id)` / custom-state API owned by the character package |
| input block bits masked before native update (nd:226-228) | Affects native input | `input.suppress(mask)` scoped to the frame |
| entity+0x17 on hazards (nc:328) | Deletes the object | `remove(entity)` limited to hazards in range |
| enemy +0xC0 record pointer (PW:205) | Drops/souls/Compendium off | spawn option `drops=false` |
| actor +0xAC/+0xB0 velocity, +0x229 and terrain mask/floats (PW:563 GiveGravity, SB, CB) | Raw physics of a DLL object | `set_velocity`, `gravity(on)`, `walls(on)`, `move_to` for scripted actors; **allowed directly only on actors the script owns** |
| equipment[slot] and save inventory byte (ncs EquipCard, GrantOwned; nt:48) | Save corruption risk, replicates wrongly online | `equip(slot, item)`, `modify_item(item)` (engine copies to the save model) |
| collider fields (everything in section 7) | Native object lifecycle, tags, generations | `attack{...}` action only |
| sprite copy fields (section 8) and packet vertices | Renderer internals | `draw_sprite{...}`, `draw_quad{...}` |
| mastery table (npr:34, 261-306) and 8245D008 use | Needs Master Ring factor | `add_mastery(kind, index)`; read: `hod.mastery` (v0.69) |
| sound queue / bank load (82239218, 82590680/878, CB cue vector +0xFC) | Thread/queue state | `play_sound(cue, at)` + bank declared in package |
| Net announce 8244CA98 with hand-built stack (S:524-534, F:929, nd:27) | Needs a guest stack frame | Automatic: tag a cast `sync` and the engine announces/replays |
| heap / allocations (825FC4B0, SystemHeapAlloc, module allocator 8BF31564) | Memory ownership | Engine only |

---------------------------------------------------------------------------
## 12. Open items (verify before shipping the catalogue)

1. `player.max_mp`: no offset found in Dana's code. Needed.
2. Element bit table conflicts (section 7); one canonical enum from game data.
3. player.state_id / motion_id offsets are decimal 572 / 584 from Nathan (Simon's module); Alucard and Shanoa may differ.
4. `owner +0x8D4` vs `+0x8EC`: confirm the vertical difference and which is feet / centre for each character.
5. +0x229 "gravity on" vs "collision off on death" (ENEMY_AI.md vs SB:376).
6. `game.playtime` base address and `game.mode` values.
7. Everything marked "docs" in section 6 comes from ENEMY_AI.md, not from Dana, and is already used by our enemy engine; the enemy position caveat (+0x58, not +0x40) is verified in game on v0.6.0 (P nathan.h:441, NM nathan_dss_guest.h:89).
