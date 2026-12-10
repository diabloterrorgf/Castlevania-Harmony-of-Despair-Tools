# Shot module contract: the exe and a DLC shot DLL (`dll/shot/dllshot*.dll`)

Static reading, 2026-11-30. Nothing here was checked in the game. Tags: **[seen]** read in code, **[guess]** inferred.
Machine-readable slot table: `docs/research/shot_contract.json` (all 356 slots, with exe call sites, the library body
of each slot in dllshotFCbone and dllshotRegionHuman, and what a minimal module does). Earlier facts this builds on:
`ENEMY_AI.md` §2 (the 60-byte ShotReq, the drain, the registry), `tools/cotmmodule/src/cotm_puppet_shot.h`.

Sources: the exe image through `tools/ppc.py` and capstone (a scanner over every `lwz rX,0x180(..)` → `lwz vt,0(rX)` →
`lwz fn,OFF(vt)`, plus reading the wrapper functions). Two shot DLLs unpacked with `xexclone.unpack_bytes`:
dllshotFCbone (image base 0x83A80000, vtable 0x83A81DD0, base-class vtable 0x83A82378) and dllshotRegionHuman (base
0x83880000, vtable 0x83881D88 / base 0x83882330).

## 1. Summary

- **Vtable: 356 slots, 0x590 bytes** [seen: both DLLs' vtables and their base-class vtables are 356 entries,
  followed by strings]. The exe calls **210** of them [seen: scanner]. The highest one the exe calls is s354 (vt+0x588).
  s355 (vt+0x58C) is the deleting destructor; only the module's own s0 calls it.
- The design matches the enemy contract. The exe wrapper keeps the real state: position, velocity, attack fields and
  the sprites. Around every hook it **pushes** its state into the module through setters, calls the hook, then
  **pulls** the state back through getters. Each push or pull is gated by `ShouldSync(phase, mask)` (s333).
- **The exe moves the shot, draws it, submits its attack boxes from the current opd frame, runs up to 4 map probes,
  and removes it.** The module decides everything else: when to stop, when to die, and how it reacts to a hit or a
  wall [seen].
- **The exe reads no field of the module object directly.** It only reads through pointers that slots return: the
  vectors from s240, s246, s260..s263, s279..s285 and s300 [seen].
- **Factory (export 1)** `(r3 = allocate, r4 = free)` [seen, bone 0x83A918F0]:
  - stores both pointers in module globals;
  - `obj = allocate(0x340)`, then the base constructor (0x83A923D0), then its own vtable and fields from +0x318;
  - returns obj, or 0.
  - Base class = +0x000..+0x317 [guess: bone's own fields start at +0x318].
- **One shot = two objects:**
  - the exe wrapper: 460 bytes (0x1CC) on heap+0x2C, vtable 0x821EA188;
  - the module object at wrapper+0x180.

## 2. Lifecycle (exe side)

| When | Exe code | Module slots called (in order) |
| --- | --- | --- |
| Boot, registry scan | `sub_82486B28` | export 1, **s24 GetInfo(&info)**, s0 destroy |
| Preload (`sub_8248A690` → `sub_8248D998`) | registry entry +0x1A4 module | export 1, **s1** count, **s2(i,&kind)** → path, s0 |
| Full ctor `sub_8248DB90(shot, owner, &req)` | after XexLoadImage + export 1 | s310; [s305 own handle if s310]; services s304/s303/s302 (rand 0x825C0958/08C8/0818), s276/277/278 (0x823C2300/2148/2178); s87(req+28), s88(req+32), s89(req+40 flags), s90(req+36 power), s91(req+44); s312(mode==2); s350(owner is player); **s3 Init**; **s300** queue → `sub_8248A690` each, then cleared |
| Simple ctor `sub_8248E1C8` | ShotReq+48 ≠ 0, or sub-shots | same, without s87. Flags/power come from the player's spell functions (owner is a player: 82533088/82533878/82533C60) or else from the registry info +8/+12/+16 |
| Wrapper s2 (vt+8), once | `sub_8248EC38` | push(9), **s4 Setup**, s120, pull(9), +0xC0 list (s240, s26); then per part: s211/s239 count, s203/s224 prefix flag, s202/s232 resource index → **s25 path**, s181/s213 anim, s196/s226, s185 loop … → exe sprites; s209/s210 anim change |
| Wrapper s4 (vt+16), every frame (corrected in §7 Q1) | `sub_82482128` | first call (+0x148 = 0) only: wrapper s24 `8248F878` → part pushes, **s5 Activate**, part restarts (s184/s144, s215/s164), pulls, no boxes; every later call: if wrapper+0xC0: wrapper s30 (box submit) |
| Each frame A: wrapper s5 (vt+20, dt) | `sub_8248FAF8` | s20/s22 notifications (wrapper +0x165/+0x164); part restarts; owner follow (s31, s343/344, s347/348, s34, s36, s37); **s300 sub-shot queue** → spawned with owner = this shot's owner; s126 ? exe frame `824822B8` (→ wrapper s25: s339/s340, **s8**) : **s7**; pull(6) |
| Each frame B: move, wrapper s7 (vt+0x1C) | `sub_824823A0` → wrapper s26 `82490310` | exe: **pos += vel·dt**; then push(1) and part pushes; s33/s38; **probes** s251..s254 → s72..s78 offsets → map query → s247..s250 results; **s9 Update(dt)**; pull(1); s337 speed clamp; s246 terrain box; request drains; **s112 killed?** → wrapper +0x17 = 1 |
| Terrain contact (was read as "attack connected": see the correction below the table): wrapper s27 (vt+0x6C, r4 = flags) | `sub_82490B28` | s105/s106 (hit side values from flag bits 0xC0/0x02/0x04), s80+s244 → hit point → s70; push(7); **s14 OnAttackHit(flags)**; pull(7) |
| Contact kinds: wrapper s31..s34 (vt+0x7C..0x88) | `82490FC0`.. `82491140` | push(8), **s16 / s17 / s18 / s19**, pull(8) (guard / hit a body (a player) / struck / struck past its HP: the correction below the table) |
| Struck by an attack: wrapper s12 (vt+0x30) | `sub_82490CF0` | s352 (+0x2D5 gate, default 0), s354/s353 → 8224FDD0 test; push(8); s335; s24 (kill stats); s127 ? exe default `82484918` : **s15 OnStruck(&rec)**; pull(8) |
| Hitbox submit: wrapper s30 (vt+0x78) | `8248FAC0` → `824844B8`, `824932B0` | none for the boxes; s272..s275 drains |
| Draw: wrapper s9 (vt+0x24) | `sub_824911C0` | s129 visible; per part s219/s221/s223, s190/s192/s194 → s12/s13 callbacks; s11, s128 → s27/s28/s29, s10 |
| Release: wrapper s3 (vt+0xC) | `sub_8248F758` | cleanup 82493D50 (s279..s283), s310, **s6 OnRelease**, **s0 Destroy**; wrapper +0x180 = 0 |
| Wrapper dtor | `sub_8248E760` | s310, s0, then XexUnloadImage of wrapper+0x178 |

**Correction (traced 2026-11-30, after the M5 game test showed that a hit never reached s14):**
- **Wrapper s27 → s14 is the terrain contact, not the player hit.** Its callers are `sub_82482AC0`, which is called
  from the move step `sub_824823A0` (and `sub_824C89C8`). The move step reads the collision cell at the shot
  (`823C31D8`) and runs the floor / wall push-outs (`823C2D80` / `823C2720`). When one of them reports something, it
  calls `82482AC0(wrapper, cell bits)`. That function skips the call when wrapper +0x15E is set and a room check
  fails, or when wrapper +0x160 = 0 and the bits have 0x10/0x20 but no 0xC0 bit. Otherwise it calls wrapper s27 → s14.
- **Wrapper s12 is "a contact" (r4 = kind, r5 = a pair of records {+0, +4}), not only "struck".** With +0x1F4 = 1
  (the default), the exe's handler `82484918` routes it:
  - kind 2 (our attack area connected; with a player owner and an enemy target this is also where s12 counts kill
    stats): if the other record (+4) has bit 0x10 (a guard) → wrapper s31 → **s16**; if it has 0x08 (a body: a
    player) → wrapper s32 → **s17**. In both cases our record also needs a bit of 0x07.
  - kind 1 (another's attack hit our record): if the attacker's record has 0x10 → s31 → s16. Otherwise the shot's
    HP (wrapper +76, max +80) takes the damage, then → wrapper s33 → **s18** while +76 ≥ 0, or wrapper s34 →
    **s19** below 0.
- So **a shot that hits a player gets s17**. Bone's s17 is a nop, so its bones fly on through a player. An own shot
  that "ends on a hit" must end in s17. That is the fix in shotlib.py, `CONTACT_ENDS` [seen in code; the game check
  is owed].
- **s17 also fires on the shooter's own body** (game test 2026-11-30: a "hits end" spit had +0x1F0 = 1 at the mouth
  from its first sample). Our attack record is submitted with +16 = the shot's handle and +20 = its owner (wrapper
  +0xA4, set by the ctor from the spawner: the stand-in's handle). The enemy's body record (0x40000008) comes from
  `sub_82256B88` with +16 = +20 = the stand-in's handle. `82484918` does not compare owners. **The exe's filter is in
  wrapper s12:** when **s352 (+0x2D5)** is set, it first calls `sub_8224FDD0(kind, pair, owner = wrapper +0xA4,
  s353 (+0x2D6), s354 (+0x2D7))` and drops the contact when that returns 0 [seen]:
  - the record it looks at is pair+4 for kind 2, pair+0 otherwise; a guard (0x10) always passes;
  - kind 1 (pair+0 = the attacker): its +20 = our owner → dropped. If s354, the attacker has a bit of 0x07 and its
    object (handle +16 in the object table, entry +4 → object +8 flags) has 0x02 / 0x08 / 0x20 → passes. Otherwise
    it passes only for a 0x18 record with s353 = 0;
  - kind 2 (pair+4 = what our attack touched): its +20 = our owner → dropped. A body or guard (0x18) passes when
    s353 = 0; otherwise it needs a bit of 0x07, s354 and the object flags as above.
  - Object +8 flag 0x02 is a player (s12's kill stats count a hit only when the owner's object has 0x02 and the
    target's 0x04 or 0x40) [inferred from that test].
  So an own shot sets **+0x2D5 = 1, +0x2D6 = 0, +0x2D7 = 1** in its factory (shotlib `CONTACT_FILTER_U8`): its own
  shooter's body and attacks are ignored, players' bodies still reach s17 and their attacks still strike it. Bone and
  Human leave all three 0 (no filter), which is harmless only because their s17 does nothing [seen in code; the game
  check is owed].
  **Game check 2026-11-30 18:48:** with the filter, the spit flies and ends at a player (game-test-results.md). But a
  control without it, with the spit spawned at the shooter's body centre, flies too: in game the shooter's own body
  does not reach s17 (the collision world seems not to pair an enemy's attack with an enemy body). Runner 3's spit
  died at the mouth because the mouth was against a wall ("walls end"). So the filter is a safeguard, not a fix.

[seen] for the bodies. [guess] for which manager calls wrapper s5 / s7 / s30 / s9 each frame, and in what order.

## 3. Sync

- `s333 ShouldSync(r4 = phase, r5 = mask)` returns `(m & mask) != 0` [seen, bone 0x83A94088]. The mask `m` per phase:

  | phase | mask |
  | --- | --- |
  | 0 | +0x2DC |
  | 1 | +0x2E0 |
  | 2 | +0x2EC |
  | 3 | +0x2F0 |
  | 4, 5 | never |
  | 6 | +0x2D8 |
  | 7 | +0x2E4 |
  | 8 | +0x2E8 |
  | 9 | always |

  The base constructor sets all seven masks to −1. Bone's Setup clears +0x2D8 and +0x2DC.
- **Push bits (wrapper → module), `82491D08`:**

  | bit | slot | module field | from wrapper |
  | --- | --- | --- | --- |
  | 0x2 | s45 | +0x6C | +0x34 |
  | 0x2 | s43 | vel +0x64 | +0x44 |
  | 0x2 | s41 | pos +0x5C | +0x2C |
  | 0x2 | s100 | +0x219 | +0x106 |
  | 0x2 | s107 | +0x244 | +0x10C |
  | 0x4 | s255 | dir +0x21C | +0x170 |
  | 0x8 | s91 | +0x200 | +0x114 |
  | 0x8 | s103 | +0x208 | +0xC0 |
  | 0x8 | s89 | flags +0x1F8 | +0xB0 |
  | 0x8 | s90 | power +0x1FC | +0x110 |
  | 0x8 | s92..s95 | +0x204..+0x207 | +0x9E, +0x159, +0x15A, +0xC1 |
  | 0x8 | s97/s98/s99 | +0x210/+0x214/+0x218 | +0x150/+0x154/+0x158 |
  | 0x8 | s104 | +0x209 | +0x9F |
  | 0x10 | s111 | +0x20D | +0x15F |
  | 0x40 | s82 | rect +0xAC | — |
  | 0x40 | s84 | +0xBC | +0xB4 |

  Part pushes: list 1 (0x80, s139) and list 2 (0x400, s140).
- **Pull bits (module → wrapper), `824920E0`:**

  | bit | slots | module → wrapper |
  | --- | --- | --- |
  | 0x4000 | s56, s52, s54, s125 | +0x6C → +0x34; pos → +0x2C; vel → +0x44; +0x219 → +0x106 |
  | 0x10000 | s130 | +0x208 → +0xC0 |
  | 0x10000 | s113, s115, s116 | flags → +0xB0; power → +0x110; second value → +0x114 |
  | 0x10000 | s114, s121..s123 | → +0x9E, +0x159, +0x15A, +0xC1 |
  | 0x10000 | s132, s134/s135, s117/s118, s124, s131 | → +0x104, +0x15B/+0x15C, (a call), +0x158, +0x9F |
  | 0x20000 | s136/s137 | → +0x15E/+0x15F |
  | — | s83/s85 | rect; +0xBC → +0xB4 |

  Part pulls: list 1 (0x100000, `824924B0`) and list 2 (0x800000, `824929E8`). [all seen]

## 4. Module object fields the contract uses (base class, offsets hex) [seen unless marked]

| Off | Type | Default | Meaning (slots) |
| --- | --- | --- | --- |
| +0x00 | ptr | vtable | |
| +0x48/+0x4C | f32×2 | 0 | owner position when following (s34) |
| +0x58 | u8 | 0 | follow-owner flag (s30/s31) [guess] |
| +0x5C/+0x60 | f32×2 | 0 | **position** (s39..s42 set, s52/s53 get) |
| +0x64/+0x68 | f32×2 | 0 | **velocity px/s** (s43/s44, s54/s55) |
| +0x6C/+0x70 | f32×2 | 0 | ↔ wrapper +0x34/+0x38. Bone writes vel·dt here [meaning guess] |
| +0x84..+0xA0 | f32×2 ×4 | 0 | probe 0..3 offsets from the position (s62..s69 set, s72..s78 get) |
| +0xA4/+0xA8 | f32×2 | 0 | hit point (s70 set by the exe on a hit, s80) |
| +0xC0, +0x104..+0x134, +0x144..+0x1A4, +0x1B8/+0x1CC/+0x1E0 | vectors | empty | request queues the exe drains (effects, sounds, sprites from s25 paths) [kinds guess] |
| +0xD4..+0x100 | struct | +0x100 = 0 | terrain query box (s246): +0x2C request byte, rect +0x1C..+0x28, results +0..+0x18 |
| +0x1F0 | u8 | 0 | **killed** (s86 sets 1, s112 reads) |
| +0x1F1/+0x1F2 | u8 | 0 | notifications from the exe (s20/s22) |
| +0x1F3 / +0x1F4 / +0x1F5 | u8 | 1 / 1 / 1 | exe frame helper (s126) / exe handles being struck (s127) / visible (s129) |
| +0x1F8 / +0x1FC / +0x200 | u32 / f32 / f32 | 0 | attack flags / power / second value (s89..s91, s113/s115/s116) |
| +0x204..+0x207 | u8 | 0 | → wrapper +0x9E (side?) / +0x159 (list-2 boxes even when hidden) / +0x15A (box getter argument) / +0xC1 (rotated boxes) |
| +0x208 | u8 | **0** | **attack on** (s103 / s130 → wrapper +0xC0) |
| +0x209..+0x20D | u8 | 0,1,1,0,0 | → wrapper +0x9F, +0x15B, +0x15C, +0x15E, +0x15F |
| +0x219 | u8 | 0 | exe gravity (→ wrapper +0x106; `824822B8` accelerates +0x48) |
| +0x21C | u32 | 0 | **ShotReq+24 direction** (s255; bone: ≠ 0 = facing left) |
| +0x224 | f32 | 0 | > 0 at init: wrapper timer `82486198` [guess] |
| +0x228 / +0x22C | u32 | 0 | hit side values from the exe (s105 / s106) |
| +0x230..+0x233 | u8 | 0 | probe 0..3 enable (s251..s254) |
| +0x234..+0x240 | s32 | 0 | probe results (s247..s250): floor push-out 823C2D80, ceiling 823C29C8, walls 823C2468 / 823C2720 |
| +0x248..+0x250, +0x28C..+0x298 | ptr | 0 / −1 | exe services (store; first non-null wins) |
| +0x254 / +0x264 | vector | empty | part lists 1 / 2 (0x84-byte parts; begin at +4) |
| +0x274 | vector | empty | sub-shot queue (60-byte ShotReqs, s300) |
| +0x284 / +0x288 | u32 | 0 | ShotReq+32 argument / ShotReq+28 handle-out pointer |
| +0x2D5..+0x2D7 | u8 | 0 | can be struck by attacks (s352..s354) |
| +0x2D8..+0x2F0 | u32 ×7 | −1 | sync masks |
| +0x2F5 | u8 | **1** | speed clamp: wrapper s26 limits \|vel\| to 600 px/s (speed² > 360000) |
| +0x314 / +0x315 | u8 | 0 | owner is a player (s350) / net-synced (s310) |

**Part (0x84 bytes)**, from the default part constructor (bone 0x83A922C0) and the exe's use [seen]:

| Off | Default | Meaning |
| --- | --- | --- |
| +0x00 | 0 | animation number |
| +0x0C | −1 | |
| +0x10 | 1.0 | animation speed |
| +0x18 | 3 | |
| +0x1C | 0 | restart request (exe restarts with +0x00, loop +0x2B, start time +0x54, then clears it) |
| +0x1E / +0x1F | 0 | draw-callback flags |
| +0x28 | 0 | animation finished (written by the exe) |
| +0x29 | 1 | visible |
| +0x2A | 1 | path is package-relative |
| +0x2B | 0 | loop mode |
| +0x2C | 1 | |
| +0x30 | 0 | flip (2 = mirrored in the puppet code) |
| +0x38 / +0x3C | 1.0 | scale |
| +0x40 / +0x44 | 0 | offset |
| +0x50 | 0 | rotation |
| +0x58 | 0 | resource index → s25 |
| +0x5E / +0x60 / +0x64 / +0x65 | 0 | animation change mailbox (anim u16, time, value, pending) |

## 5. Drawing, hit box, movement, end

- **Drawing.** The module adds parts in s4 with `s179 AddPart1(anim, loop, res)`. It grows the vector with the stored
  allocate pointer. After the pull, the exe makes one sprite per part [seen]:
  - path = (part+0x2A ? the registry entry's package prefix `entry+0x154` = "<package name>:" : "") + s25(part+0x58);
  - `82483720(wrapper, path, anim)`, then `8225CEC0(sprite, anim, loop, 0.0, 1, 1)`.
  - Bone: `data/enemy/DLL_FCskl/p_FCskl.opd` (index 0) and `data/enemy/DLL_FCcommon/p_FCcommon.opd` (index 1).
  - Every frame, the part pulls copy offset, scale, rotation, flip, visibility and speed to the sprite. The part
    pushes copy the frame state back.
  - The sprite follows the wrapper position, and the exe draws it in wrapper s9.
- **Hit box.** No module slot registers a box [seen]. In wrapper s30, `824844B8` walks every sprite:
  - list 1: each visible sprite;
  - list 2: each visible sprite, or every sprite when wrapper +0x159 is set.
  - It submits **every box of the current opd frame** as an attack area. `wrapper+0xC1` chooses the rotated-quad
    form (wrapper vt+0x70, `824843C8`); otherwise it uses rects (vt+0x74, `82484180`).
  - The area record gets the room at the position, power (int) wrapper +0x110, f1 = +0x114, attribute flags +0xB0,
    owner +0xA4, own handle +4, +0x9F, and a velocity pointer (+0x44). It goes to `823C4C40`; the id is kept at +0xAC.
  - Boxes are submitted only while the attack is on: wrapper +0xC0 ← module +0x208, gated at least in wrapper s4.
    [guess: the per-frame caller checks the same byte.]
  - Which boxes of a frame count as attack boxes depends on the sprite getters (vt+0x84 / +0xE4) [guess: the opd's
    attack boxes].
- **Movement.** The exe integrates `pos += vel·dt` in `824823A0` before it calls wrapper s26 [seen].
  - It clamps speed to 600 px/s while module +0x2F5 = 1 (the default).
  - It adds gravity only when +0x219 is set.
  - The module only sets the velocity (+0x64/+0x68). To stop, it zeroes the velocity.
- **Walls.** The exe only reports [seen]:
  - For each probe enabled at +0x230..+0x233, it queries the map at position + offset (+0x84..+0xA0) before s9.
  - It stores the result at +0x234..+0x240: 0 = nothing; otherwise a push-out in px. The wall probes return a
    side-dependent value [see `ENEMY_AI.md` and the probe notes].
  - The module decides in s9. Optionally, s246's box asks for a terrain sweep.
- **Players.** (Wrong, see the correction under §2: a player hit is wrapper s12 kind 2 → s32 → **s17**; s14 is the
  terrain contact.) When the area hits, the exe calls wrapper s27 → **s14(flags)** [seen].
  - Bone stops itself, turns its attack off with s103(0), and dies later.
  - Contact kinds s16..s19 come through wrapper s31..s34. Bone treats s16 and s18 like s14.
- **End.**
  1. The module calls **s86** (vt+0x158), which sets +0x1F0 = 1.
  2. At the end of the same wrapper s26, s112 → `wrapper+0x17 = 1`, the generic "remove me" byte. The constructors
     also set it on failure.
  3. The manager then releases the shot: wrapper s3 → s6, s0. [guess: the manager's removal step was not read.]
  - The exe also sets +0x17 when wrapper vt+0x58 set +0x164. That is an external kill; the module gets s22 first.
  - **Lifetime belongs to the module.** Bone keeps a timer at +0x320: after 10 s it stops, then reaches s86. No exe
    timer was found for DLC shots.

## 6. Minimal behaviour set (a straight shot from its own opd, ends after N s, on a wall or on a hit)

**Real code (8 slots plus the factory):**

1. **Export 1 factory:**
   - store allocate/free;
   - allocate ≥ 0x318 + own fields (0x340 is safe);
   - run the base-state constructor: the defaults of §4. The vectors stay empty, but their words must exist. Masks
     −1, +0x1F3..+0x1F5 = 1, +0x2F5 = 1, +0x20A/+0x20B = 1, +0x298/+0x2B4/+0x2C8 = −1.
2. **s0** = `if (this) s355(this, 1)`. **s355** frees the part vectors through the stored free, then frees the object
   when flags & 1.
3. **s24 GetInfo(&info)**: +0 type, +4 id (a unique pair), +8 attribute flags, +12 power, +16 second value, +20 u8
   (0 = no stats id), +24 u32, +28 pointer to a Shift-JIS name.
4. **s1** = return 1. **s2(i, &kind)** = `i == 0 ? (*kind = 3, s25(0)) : (*kind = 0, 0)`. **s25(i)** =
   `i == 0 ? "data/enemy/<ours>/<ours>.opd" : 0`. The path is relative to our package drive (kind 3 and part+0x2A = 1).
5. **s4 Setup:**
   - AddPart1(anim, loop = 1, res = 0) through s179's logic, with a part constructed to the §4 defaults;
   - s103(1) (+0x208 = 1, attack on);
   - optionally probes: +0x232/+0x233 = 1 with offsets (±half width, 0) at +0x94..+0xA0 for the two wall probes;
   - the timer field = 0.
   - Velocity, power and flags are already set by the ctor (s41/s43, s89..s91).
6. **s9 Update(dt):**
   - timer += dt;
   - if timer ≥ N, or a probe result ≠ 0 (+0x23C / +0x240, plus +0x234 for the floor), call s86 (+0x1F0 = 1);
   - optionally flip part+0x30 from +0x21C.
7. **s17** (our attack hit a body: a player) = s103(0), then s86, for a shot that ends on a hit. Also s16 (a guard)
   and s18 (struck). **s14** is the terrain contact: end there only for a shot that ends at walls (correction under §2).

**Library one-liners** (get/set/addr, each exactly as in `shot_contract.json` `library_body`): every other exe-called
slot. That means s20/s22, s30..s38, s39..s85 (pairs), s86..s137 (setters/getters), s139/s140 (part state push),
s141..s239 (part field set/get by index), s240/s246/s260..s263/s279..s285/s300 (return the vector or struct
address), s244..s255, s276..s278 and s302..s305 (store), s310..s354, s333 (ShouldSync as above).

**Trivial `blr` / `return 0`:** s3, s5, s6, s7, s8, s10..s13, s15, s19, s26 (return 0). Not s17: it is the hit
on a player, and a shot that ends on a hit must end there (item 7). Also every slot the exe
never calls (`"exe_calls": false` in the json: 146 slots, e.g. s21, s23, s30, s32, s35, s46..s50, s138,
s141..s143), unless our own code uses them.

**Keep:**

- +0x1F3 = 1 (the exe frame helper runs, s7 is not used);
- +0x1F4 = 1 and +0x2D5 = 0 (not hittable);
  (an own shot that ends on a hit needs +0x2D5 = 1, +0x2D7 = 1 instead: the owner filter under §2's correction);
- +0x2F5: 1 clamps to 600 px/s. Set it to 0 for faster shots [guess: unchecked].

## 7. Open questions (settle in game or by more reading)

Questions 1-3 and 5-7 were answered by static reading on 2026-12-07 (below, with addresses); only 4 stays open.

1. **Answered: the generic object manager, in this order each frame** [seen]. The scheduler setup `825C2280` chains
   the channels in order (+0x18 → +0x1C → +0x20 → +0x24 → +0x28 → +0x2C → +0x30, at 0x825C2560..0x825C2620). The
   manager ctor `825BDFE0` registers its handlers (0x825BE138..0x825BE1EC), and the base object ctor `825BD588` gives
   every object two sub-handlers (+0x1C vtable 0x821F4930, +0x24 vtable 0x821F4938):
   - **channel +0x20, `825BF680`** (skipped when dt ≤ the 0x8210378C threshold): first vt+8 (wrapper s2 → module
     s4 Setup) on each object whose +0x14 is still 0, then `825BEF78` = **wrapper vt+0x10 (s4) on all**, then
     `825BF068` = **wrapper vt+0x14 (s5 → module s7/s8) on all**;
   - **channel +0x24, `825BD7D0`** per object: **wrapper vt+0x1C (s7: move, probes, module s9)**, then vt+0x20 (a nop
     for shots);
   - **channel +0x2C, `825BD850`**: **wrapper vt+0x24 (s9, draw)**;
   - **channel +0x30, `825BF7C8` → `825BEB60`**: the reaper (question 7).
   - Every pass skips an object with +0x17 or +0x16 set. The bits of object +0xC gate them: 0x1 vt+0x10, 0x2 vt+0x14,
     0x4 vt+0x1C, 0x8 vt+0x24 (draw also needs +0x15 ≠ 0).
   - **The box submit (wrapper s30, vt+0x78) is not a pass of its own.** Wrapper vt+0x10 (`82482128`) runs **every
     frame**, not only on the first one as the §2 table says. On its first call (+0x148 = 0) it runs `82484DE0`,
     sets +0x148, calls wrapper s24 (module **s5** Activate) and reads the room id into +0x15F, and it submits no
     boxes. On every later call it resets the area id +0xAC = −1 and calls **vt+0x78 only when +0xC0 ≠ 0**
     (0x8248227C). So **yes, the per-frame submit checks +0xC0**. The boxes go in before this frame's vt+0x14 and
     vt+0x1C, so they use last frame's position and frame, and a shot's boxes start on its second frame.
   - The pass at `825BEF78` also sets +0x17 on every object when the stage manager `[0x8291D9C8]` is null or its
     +0xDC is 0 [seen; meaning of +0xDC guess: "stage running"]. That is a stage-wide teardown, not a room change.
2. **Answered, the notices part:** there is **no generic owner-death or room-change notice** [seen]. Neither notice is
   broadcast:
   - **Wrapper vt+0x58** (`8248D988`) sets +0x164. The next wrapper s5 calls module **s22** (0x8248FB74), then the end
     of wrapper s26 sets +0x17 = remove (0x82490AF8..0x82490B10). This is a **hard kill**.
   - **Wrapper vt+0x5C** (`8248D978`) sets +0x165. Each later wrapper s5 calls module **s20** (0x8248FB54) and
     nothing else, so the shot lives on and the module decides. This is a **soft notice**.
   - Both bytes latch (only the ctors clear them, 0x8248E084/E08C), so s20 / s22 repeat every frame afterwards.
   - They are sent only by handle, through `82487E90` (vt+0x58) and `82487E28` (vt+0x5C), from code that kept the
     shot's handle itself:
     - the player's destructor `82445C68` → `82446620` kills its tracked shots (+0xA08 ×4, +0xA80, +0xA84);
     - the player's held items and guardian souls (`824501D0` / `824504F0`) and its shot queue (`8244CE88`);
     - the destructors or updates of a few base enemy classes (`822DF2A8`, `822E3C48`, `822E6120`, `825296A8`,
       `8254A740`, `82577BD8`).
   - The DLC enemy stand-in (`8225xxxx`) is not among the callers. **A mod enemy's shot is not told when its
     shooter dies or a room changes**, so its lifetime must come from the module itself (a timer, a wall, a hit). The
     rest of question 2 is answered by the correction under §2 (s14 flags = the cell bits passed to `82482AC0`).
3. **Answered: there is no attack-box type; every box of the current cell counts** [seen for the list-2 getters;
   list 1 is inferred]. Part list 1 is wrapper +0xD4 and list 2 is +0xC4 (`824924B0` / `824929E8`). For list 2,
   `824844B8` uses the sprite vtable 0x821E1408 (set by `8223FA60`):
   - the count is vt+0x88 `8225C488` → `8225B9F0`, which returns u16 cell+0x27 of the sprite's current cell
     (sprite+4 = opd, +8 = cell);
   - the rect getter is vt+0x84 `8225C398`, which reads box i from opd+0x48[cell] + i·8 (x, y s16; w, h u16). The
     record has no kind field, so every box the opd frame has becomes an attack area.
   - **Space:** with wrapper +0x15A = 0 (the default), `823D34E0` returns the rect relative to the cell's anchor
     (cell +0x21/+0x23) and the sprite offset (+0x74/+0x76). Then the wrapper's rect submit `82484180` adds the wrapper
     position (+0x2C/+0x30). With +0x15A ≠ 0, `823D3700` also adds the sprite's own position (vt+0x3C).
   - **Mirroring: yes.** The low byte of sprite+0x30 (copied from part+0x30 by the part pulls) is passed in.
     **Bit 0x02 mirrors x** (x0 = anchor + offset − x − w) and **bit 0x01 mirrors y**. So part+0x30 = 2 mirrors the
     boxes with the picture.
   - List 1 (+0xD4) uses the parallel getters vt+0xE8 / vt+0xE0 (and vt+0xE4 [guess]), with the cell from
     `823D4098`; they were not read.
4. The exact package prefix text (`entry+0x154` = package name + ":") in front of `data/...`. Does our package path
   resolve for kind 3?
5. **Answered** [seen for the walls; the floor and ceiling signs are taken from `FIELD_CATALOGUE.md` and
   `COMPILED_MODS_TO_LUA_PLAN.md` §8.2, not re-read]. Wrapper s26 runs probe k only when s251+k is set (vt+0x3EC..
   0x3F8). It queries at the int of pos + offset (s72/s74/s76/s78 = vt+0x120/0x128/0x130/0x138), passes r5 = r6 = 0,
   and stores the result through s247..s250 (vt+0x3DC..0x3E8). With no stage map (`[0x8291D918]` null) it stores the
   initial value instead.
   - **probe 0 → +0x234**: floor `823C2D80`, ≤ 0 = px to move up, 0 = not in floor;
   - **probe 1 → +0x238**: ceiling `823C29C8`, a push-out downwards;
   - **probe 2 → +0x23C**: left wall `823C2468` (a wall at the point, push to the right). It returns **16 − (x & 15)**,
     1..16 [seen];
   - **probe 3 → +0x240**: right wall `823C2720` (push to the left). It returns **−1 − (x & 15)**, −1..−16 [seen].
   - Both wall probes first ask the solid-object layer (`823C3F30` kind 2: moving platforms and the like) and return
     its float push-out when one is there.
   - **A wall 0 means "no wall-bit cell at that exact point"**, with three cases worth knowing:
     - a cell without bit 0x02 gives 0;
     - a half-block wall cell gives 0 when its half does not cover the point's row (y & 15 above or below 8);
     - **a slope cell (bits 0xC0) always gives 0**, because the exe passes flag r6 = 0 and the slope rule runs only
       with the flag.
   - A point inside a full wall never gives 0: the smallest magnitude is 1. So a shot that ends at walls should test
     `+0x23C != 0 || +0x240 != 0`, and use the floor probe for slopes.
6. **Answered** [seen]:
   - **Info +20 (u8) / +24 (u32) = a learnable spell.** When the registry entry's copy (+0x19C) is set, the full ctor
     writes wrapper +0x118 = entry +0x1A0 + 0x745 (0x8248E090..0x8248E0A4). That is a learningset item id (type 8,
     global 0x745 + n; `LUCK.md` "shot +280", `ITEM_SLOTS_SPEC.md`), which Charlotte can learn by absorbing the
     shot. The exe's own shots set it the same way (e.g. 0x746 at 0x8248BE3C). For a shot with no spell, write +20 = 0.
   - **Nobody writes the handle through ShotReq+28.** The full ctor only passes req+28 to s87 (0x8248DF54/5C, module
     +0x288). The simple ctor never reads it. The spawners `82252A68` (the stand-in) and wrapper s5's sub-shot path
     (0x824900CC) do not store the new handle there. In the dllshotCerbs recompile, +0x288 is written only by s87 and
     zeroed by the base ctor `sub_87A12440`, and never read. So the "handle back" exists only if a module writes
     `*(+0x288) = own handle` itself. The own handle is wrapper+4, which the module gets only through s305 when s310
     (net-synced) is set.
7. **Answered: yes, the sprites are hidden in the same frame, and the wrapper never frees the module's parts**
   [seen]. +0x17 is set at the end of wrapper s26, on channel +0x24.
   - The draw handler `825BD850` (channel +0x2C, after +0x24) skips an object with +0x17 (0x825BD85C), so wrapper s9
     does not run that frame. The exe draws the sprites only from wrapper s9, which calls each sprite's vt+0x40 with
     the wrapper position after the module's s129 visible check.
   - In the same frame the reaper on channel +0x30 (`825BEB60`) calls **wrapper vt+0xC** (s3 release, `8248F758`) on
     every +0x17 object, then each one's deleting destructor vt+0 (r4 = 1).
   - Release order:
     1. `82493D50` empties the module's request vectors s279..s283 (vt+0x45C..0x46C);
     2. s310 → `825C0668` (net unregister) when it is set;
     3. **s6**, then **s0**, then wrapper +0x180 = 0;
     4. the wrapper's +0x184 records are freed (`825B5760`);
     5. `82483410` deletes the exe's own sprites (wrapper +0xD4 and +0xC4 lists).
   - The module's part vectors (+0x254/+0x264) are never touched by the exe. s0/s355 must free them.
   - The wrapper destructor `8248E760` calls s0 only when +0x180 ≠ 0, so after a release s0 is not called twice.
     Nothing calls the module after s0.
