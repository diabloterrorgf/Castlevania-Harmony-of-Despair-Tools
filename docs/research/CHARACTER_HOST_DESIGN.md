# Character host: brand-new characters in Lua/WASM (S10 design, 2026-11-30)

Design only: nothing here is built. Piece S10 of `CHARACTER_SLOTS_DESIGN.md` §8 (needs S4 and S5, both done).
Decision CS-4 (user, 2026-11-30): mods never bring a player module. "Our mark-up's goal should be to be able to make a
brand new character in LUA/WASM." Inputs: `CHARACTER_SLOTS_DESIGN.md`, `ITEM_SLOTS_SPEC.md` §10c-§10d, the behaviour
spec v0.2-v0.21 (`behaviour_api/BEHAVIOUR_API_SPEC.md`) and the proposed v0.22 (`behaviour_api/MOD_SAVE_DATA_DESIGN.md`,
end), `behaviour_api/INVENTORY_NATHAN.md`, `NATHAN_PORT.md`, `ONLINE_SYNC_AND_DESYNC.md`, `CHARLOTTE_DIVE_KICK.md`,
`tools/hodlib/playermodule.py`, `docs/HODMOD_REFERENCE_FOR_AI.md` §9.1. Written with the user asleep: open questions
are decided with a reason (Opus) and listed in §11 as **CH-n** for the user to confirm. **[code]** = read in the
recompiled code before; **R-n** = reverse engineering still to do (§9); **H-n** = a game check still owed (§10).

## 0. Summary

- **The host is a plain clone of an official player module, one build per seat and template, with no C++ of ours
  inside.** All the character's own logic runs in the HoD proxy's existing behaviour engine, attached to the clone
  through catalogue entries (Charlotte's mechanism, v0.18-v0.21, plus two new kinds, `state_replace` and `command`). One engine, one place to fix,
  and the user's rule that the proxy is the only native code holds (§2, §3).
- **Templates, first `dllSimon`, then `dllSoma`** (CH-1). Simon's clone is proven in game (Nathan, seat 12), and Dana's
  code already names the functions a host needs. Soma's module is in every install (Simon's needs DLC 15), so it becomes
  the default for new mods once its catalogue is written (§1).
- **The native module keeps** what every character needs and that must stay in sync online: walking, jumping, falling,
  terrain, ladders and doors, hurt, knockback, death, revive, the body draw, the game's own snapshots. **Scripts
  decide** everything that makes the character itself: inputs, attacks, special moves, shots, sounds, voice, stat
  rules, menus (§3).
- **New character surface for the spec:** a `character` scope on events, script states multiplexed onto states the
  template reserves, movement fields, a motion table per character, an engine-sent state record so remote copies show
  the right state, and a fallback when a script fails: the character keeps playing as the bare host (§4, the proposed
  v0.23 text in §5).
- **A markup character mod** = the S2 `characters` entry + a package (def-clone of the template's def, art, menu art,
  text, voice) + a `behaviour` block whose `characters[]` entry links the UUID to its scripts. No `xex-clone`, no
  module, no code (§6).
- Build plan: nine pieces, H1 (RE) first (§9, §12).

## 1. Which official module to clone

A host has to give a script character the moves every character has, and let scripts replace the rest. Candidates
(image bases in v0.6.0, all 0x80000 bytes but Alucard 0x90000: `generated/<module>/*_init.h`):

| Template | Where | For | Against |
|---|---|---|---|
| **`dllSimon`** (0x835A0000, DLC 15) | DLC | Proven clone: Nathan runs on it at 0x836C0000 (rebase, id patch, vtable entries 86/143/144, motion table, sprite path, state 37 hooks, all **[game]**). Dana's 16 module overrides name every hook a host needs (`INVENTORY_NATHAN.md` §1a). The tools' only template today (`playermodule.py`: vtable at +0x28E8) | Needs Simon's DLC on the player's PC. Simon-shaped extras (whip, subweapon button) must be turned off for other characters |
| **`dllSoma`** (0x83090000) | base game | In every install. Equips the game's whole weapon table, so a character can use stock weapons. Shares the controller layout Soma, Jonathan and Charlotte use, already catalogued (v0.19 "shared layout": `air_jumps_used` ctrl+0x256, `in_water` +0x2D4, the Try functions) | Not cloned yet: every host fact needs R1-R6 first. Its soul buttons must be turned off |
| `dllJonathan`, `dllCharlotte` | base game | Same layout as Soma | Partner-call systems tied to a second character; no advantage over Soma |
| `dllAlucard`, `dllShanoa`, DLC characters | mixed | | Larger image (Alucard), glyph or partner systems, or a DLC needed: no gain |

**Recommendation (CH-1):** a host template is data (§3.3), so the list can grow. Build **Simon first**: it lowers the
RE risk, and its acceptance test is a real character already known in detail. Then **Soma**, the default for new mods
once it passes, because a third-party character should not need a DLC. A mod picks its template with `host`. When the
template's module isn't on the player's PC (no DLC 15), the mod is **incompatible** for that start, with the reason
("needs Simon's DLC (package 15) for its character host").

## 2. What a host build is

Per seat 12-15 (seat 12 after 0.7.1, when the compiled Nathan's pin was dropped) and per template:
- **`xex-clone`** of the template's module, rebased to the seat's pool base (`playermodule.seat_constants`, S4), built on
  the player's PC by the clone kit, as Nathan's is. Konami's code is never shipped.
- **Byte patches the loader makes in the clone, all fixed-length and checked against the stock bytes:**
  - the id function `li r3,<seat>` (S4's `patch_id`, through the template's id vtable entries);
  - the body sprite path and the voice bank names, set to **per-seat names** (`chost13/p_body.opd`,
    `VX_CH13`...: R2 decides whether the def or the module is read for each, and the names' lengths fit the stock
    strings);
  - nothing else. The motion table and state hooks are written at run time by the engine (§3).
- **The library** `modules\harmonyrecomp_dlltest<seat>.dll` and its `module_functions.toml`, built by the clone kit
  with no `.nathan`-style section and no extra C++ (unlike Nathan's).
- **The cache key** is (seat, template, template module's sha, tools version). The character in the seat doesn't count,
  because the build holds nothing of it. One host build per seat serves every markup character. Changing the
  character on a seat needs no rebuild, only a new start.
- The mod's own files (art at the per-seat names, def, menu art, text, voice) come from **the mod's package**, built
  per seat as S3 already does for `def-clone` and menu art.

Why no host-side C++ (decided, Opus): Nathan's 16 module overrides fall into three groups.
1. Hooks the engine already has outside the module: the player update (8244FFF8 → `before_update`/`after_update`),
   stat getters (`hod.modifier`), the attack build (`hod.attack_rule`), MP gain, mastery and the draw (`body_override`).
2. Hooks on module functions. The voice callback fits an existing kind (`slot`: "return 0" is a stock function of
   the module). The other two do **not** fit today's kinds, so the proxy gets **two new catalogue kinds** (part of
   H5; H2's template data uses them):
   - **`state_replace`**: the engine replaces a reserved state's enter, update and exit functions outright (through
     `SetFunction` on the clone's own functions, which serve only that seat), instead of v0.19's `state` hook that runs
     beside the native code with no update. A function entry is a call boundary, so the guest context is in memory and
     the entry may set `context_current = true` (v0.21 B). Script-state handlers then run with the owner-update rules
     of v0.8 (strikes, velocity writes, sounds and `set_state` immediate), not the read-and-store-only rules of
     v0.21 B's state hooks. Like state hooks, they run only for the local owner's players.
   - **`command`**: a module query that fills a result (Nathan's martial-art query 836D4638 writes the art and type
     10) answered from a **declared table** (command → art index, type), lock-free, no script. It isn't `pure` (it
     writes its result) and v1 has no script answers on vtable slots (v0.19).
   - The `display` run on remote copies (§4.2) is a third new mechanism: the engine calls it from its state-record
     receiver in the remote player's update, not from a hook.
3. Two that needed code only because of Nathan's shape: the factory's bigger player object (8192 bytes) and the
   bank-path getter. The host replaces them with engine-side storage (`hod.vars`, no bigger object) and with the
   per-seat name patches above.

If R1 finds another hook that no catalogue kind can express, it also becomes a new catalogue kind in the proxy, not
code in the clone.

## 3. Native vs. script

### 3.1 The host keeps natively (unchanged template code)

- Movement: walk, run, crouch, jump, fall, landing, gravity, terrain push-out, slopes, water, ladders, doors, warps.
- Hurt and knockback, death, revive, the game's invulnerability frames, stone and other statuses.
- The body: the motion → animation table (the per-player copy at player+116, `vt+0x264`), the body draw, the body
  hurtbox from the art's frames.
- Online: the game's player records (PAMA state, action and flags `sub_824626F0`, PAAT, PADM, PASH, PARC; **[code]**,
  `ONLINE_SYNC_AND_DESYNC.md`). Every machine shows the character from the same ids.
- Equipment, stats from the def and the equipment, the status page and the save rows (moved by S6).
- What the template does on its other buttons, until a script turns it off (3.2).

### 3.2 Scripts decide (through the behaviour API)

- **Inputs:** which buttons do what (`hod.input.claim`, `suppress`, `inject`, `hold_for`). The template's own specials
  (Simon's subweapon button, Soma's soul buttons) are turned off by the character's data (`"native_off"`, §6.2). The
  loader turns it into input claims and `slot`/`pure` answers from the template's data, so a missing script never
  leaves them half on.
- **Attacks and special moves:** script states (§4.2) with `hod.strike`, `hod.spawn_shot`, the character's motions and
  velocity writes. Or the template's native weapon swing with `hod.attack_rule` and `hod.weapon_clip`.
- **Movement tuning:** walk speed, jump velocity, air jumps, gravity scale, through catalogue fields the template marks
  writable (R5), or declared once in data (§6.2 `"move"`).
- **Shots and summons:** `hod.spawn_shot` (shot clones from the mod's `shots` block), `hod.spawn_actor`.
- **Sounds and voice:** the voice bank is the per-seat bank (patched name, the mod's file). `hod.sound` covers other
  cues.
- **Stats and rules:** `hod.modifier`, `hod.damage_rule`, `hod.attack_rule`, `hod.buff`.
- **Items:** starting equipment and permission bits come from the def-clone (S3). Card or spell kinds are the mod's
  items (item slots). `hod.modify_item` takes only declared items.
- **Menus:** `menu`, `menu_value`, `menu_slot_icon`, `item_text` (status page, footer, martial-art page).
- **Progress:** the mod's store (v0.22), per profile.

### 3.3 A template is data, not engine code

`tools/charhost/templates/<template>.json` (shipped with HoD Tools, read-only, like the hook catalogue: mods can't add
templates). It holds the module's package and path (`dlc:15/data/player/dllSimon.dll`, `data/player/dllSoma.dll`), its
sha, the patch sites (id entries, name strings) and their stock bytes, the **script-state slots** (§4.2), its
`native_off` groups (buttons + answers), the def record to clone, and the catalogue entries (`base = "host:simon"`),
written as rvas from the image base, so one entry serves every seat. Fingerprints are by function hash, as v0.19 says.

## 4. The character surface (what the spec gains)

### 4.1 Identity and scope

- A **character** is a `behaviour.characters[]` entry (§6.2), named by the mod with an `id` (`^[a-z0-9-]{1,40}$`) and
  tied to a top-level `characters[]` UUID (S2). The loader writes `character <id> <seat> <template>` lines for the
  engine. A player handle is that character's when its id (GameData+0xFC1 for the local player, the player's id field
  for every player: R1) equals the seat.
- `hod.character(p)` → the calling mod's character id, or nil. Events take `filter = {character = "<id>"}`: the handler
  runs only for players that are the mod's own character, local and remote (remote with `hod.is_replay()`).
- **Scope (v0.12):** a mod's checks, slots, motions and state rules with a `character` row apply to its host seat's
  module only. Each seat has its own clone, so a `slot` answer reaches that one character and nobody else (unlike
  v0.21 D's warning for dllCharlotte).
- Fields and states stay named by template (`host:simon`), never by the mod or its character (§4 rule of v0.2).

### 4.2 Script states

A character needs its own states (a dash, a combo hit, a charge). The template's state table is in the clone's
read-only data and can't grow (the image size is fixed). So:
- The template reserves **K script-state slots**: base state ids whose native enter, update and exit the engine
  replaces for the host (catalogue `state` entries), picked by R3 from states the character never needs natively
  (Simon's martial-art state 37, which Nathan's Tackle already uses **[game]**; the subweapon throw states once
  `native_off` turns them off). The target is K ≥ 8 per template (CH-3).
- `hod.state{id = "dash", enter = fn, update = fn, exit = fn, motion = "dash", cancel = {...}}` registered at load
  takes the next free slot. Its number is fixed by the declaration order in the mod, so every machine with the mod
  maps "dash" to the same base state id. `hod.set_state(p, "dash")` requests it (deferred, v0.6 C), through the
  game's own next-state field (ctrl+580), so the game's own transition, hurt priority and PAMA sync apply.
- **Online:** PAMA carries the base state id. The engine on the owner's machine also sends, through the engine's own
  channel (v0.4: 88 payload bits), a **state record** `(slot, motion, 2 small args)` when a script state is entered.
  It is the engine's, not counted against the mod's `net` rate, but it shares the channel's pacing and losses (v0.4:
  ≤31 records a packet, whole packets dropped at 10 queued), so a fast combo can lose some. A remote copy runs the
  state's `display` handler (draw and sounds only, `hod.is_replay()` true) and shows its motion. Without the record
  (lost), the remote copy shows the motion from the slot's default `motion`.
- **Handlers:** `enter`, `update` and `exit` run through the `state_replace` kind (§2) inside the owner's update, so
  v0.8's owner-update rules apply (strikes, velocity writes, sounds immediate), not v0.21 B's state-hook limits.
- Leaving: the native hurt, death and landing transitions win over a script state (v0.7 E: "a hurt transition wins"),
  and `exit` runs.

### 4.3 Motions

- A character's motion table is **data**: `"motions": {"<name>": {"anim": n, "speed": s, "loop": bool}}` over the
  mod's own body art (`chostNN/p_body.opd`), plus the template's native actions remapped by number
  (`{"action": 45, "anim": 12}`, v0.18 C's form). It is written into each host player's own copy after creation
  (v0.21 D's timing) for this seat's players only, local and remote, so remote copies show the same poses.
- `hod.play_motion(p, "<name>")` takes the mod's names. `hod.motion_map` stays for per-frame remaps.
- R6 checks the body hurtbox and the weapon clip both come from the art's frames, so a new body gets its own boxes.

### 4.4 Events added or widened

| Event | When | Args → return | Declared form (v0.7 A) |
|---|---|---|---|
| `character_spawn` | a host player of this character is created at stage start or join (local and remote) | (p) | none (notification) |
| `character_off` | the character's scripts fail closed (§4.6) | (p, reason) | none; runs in the other scripts of the same mod |
| `state_enter` / `state_exit` | v0.18 C, widened to script states (`state = "dash"`) | (p, state) | as v0.21 |
| `land` | the native landing transition | (p) | none |
| `hurt_react` | the native hurt reaction is chosen | (p, kind, source) → `{state = "<script state>"}` or nil | `hod.hurt_rule{p, kind, state}`, lock-free |
| `display` | a remote copy enters a script state (the state record) | (p, state, args) | none |

`input`, `cast`, `attack`, `hurt`, `hit`, `death`, `revive`, `stage_start`, `stage_end`, `menu`, `draw_body` and
`before_update`/`after_update` are unchanged; they take the `character` filter.

### 4.5 Actions and fields added

- `hod.character(p)`, `hod.set_state(p, "<script state>")`, `hod.play_motion(p, "<name>")` (names, §4.2-4.3).
- `hod.native_off(p, group, bool)`: turns a template's `native_off` group back on or off at run time (owner only,
  immediate in the owner's update).
- `hod.facing(p, dir)` (owner, in its update), `hod.grounded(p)`.
- **Movement fields**, per template from R5, owner-writable inside the owner's update, range-checked:
  `move.walk_speed`, `move.jump_velocity`, `move.gravity_scale`, `move.air_jumps_max`. Read-only: `state`, `next_state`,
  `motion`, `frame`, `grounded`, `crouching`, `in_water`, `air_jumps_used`, `hurt_ticks`, `seat`.
- `velocity.x/y` (v0.3 A, ±3000 px/s) inside script states.
- Everything else is the existing API.

### 4.6 Failing closed

v0.2 §2 turns a failed mod off and undoes what it owns. A character can't be taken out of a running stage. So
**the character falls back to the bare host** (CH-2): the engine leaves its script states for the template's idle
state, withdraws its claims, rules and `native_off` answers (so the template's own buttons work again), and keeps its
motion table and art (they are data, not script). The player keeps playing with the template's native moves and the
mod's body. One log line and a one-time on-screen line say so ("<mod>: scripts stopped; playing on the host's own
moves"). The mod stays off for the rest of the start. A remote copy whose owner fell back shows the base states the
snapshots carry.

### 4.7 Budgets

- One character's scripts replace a whole module's per-frame logic. Nathan's update does 24 steps a frame
  (`INVENTORY_NATHAN.md` §1d). So the proposal is a **character owner class**: per handler as today (200,000 Lua
  instructions / 1e8 gas units), per owner per frame **2,000,000 Lua instructions / 8,000,000 gas (4e8 units, v0.21 H)** (twice v0.3 B),
  for the character's own player only (CH-4). The mod's other players (remote copies) get the normal owner budget:
  their handlers only display.
- Limits per character: script states = the template's K (more are refused at load, §5 C), motions 128; soft limits
  (v0.3 B) live strikes 32, shots 64, actors 32.
- To measure (M1): Nathan on the Simon host (H6, §12) with 4 players on one machine and 2 online, peak
  instructions per frame logged at `stage_end` (as the engine does).

## 5. Proposed spec addition (v0.23; **merged 2026-11-30** into BEHAVIOUR_API_SPEC.md as v0.23, which is now the
## contract: `behaviour.characters` is the Mod Loader's object form keyed by local name, see its part I)

> # v0.23 amendments: the character host (design: `docs/research/CHARACTER_HOST_DESIGN.md`)
>
> Follows v0.22 (mod save data, proposed). Replaces §10 and v0.3 D where they differ. User decision CS-4
> (2026-11-30): no mod brings a player module; a markup character runs on a built-in host.
>
> ## A. Hosts
> A **host** is a clone of an official player module (a **template**: `simon`, later `soma`), built per seat (12-15)
> on the player's PC, with the seat's id and per-seat art and voice names patched in and nothing else. Templates
> are HoD Tools data (`tools/charhost/templates/`), with their catalogue entries under `base = "host:<template>"`;
> mods can't add templates or entries. A mod whose template's module isn't installed is incompatible for that start.
>
> ## B. Characters
> `behaviour.characters[]`: `{"id", "character": "<uuid of a top-level characters entry>", "host": "<template>",
> "scripts": ["<script id>"...], "motions": "<data name>", "states": [...], "native_off": [...], "move": {...},
> "voice_bank": "<asset id>"}`. At most 4 per mod. A player is the character when its id equals the character's seat.
> `hod.character(p)` -> the id or nil; events take `filter = {character = id}`; a character's checks, slots, motions
> and rules reach only its seat's module.
>
> ## C. Script states
> Two catalogue kinds are added: `state_replace` (a reserved state's enter, update and exit replaced at a call
> boundary, `context_current = true`, local owner only; its handlers follow v0.8's owner-update rules, not v0.21 B)
> and `command` (a result-filling module query answered from a declared table, lock-free).
> Each template reserves K state slots (ids from its data). `hod.state{id, enter, update, exit, display, motion,
> cancel}` takes slots in declaration order at load (more than K: refused at load, mod off). `hod.set_state(p, id)`
> goes through the game's next state (deferred). Native hurt, death and landing win. The owner's engine sends a
> state record on the engine channel when a script state is entered; remote copies run `display` (draw and sound
> only) with `hod.is_replay()` true.
>
> ## D. Motions, movement and native groups
> `motions` data: names to animations of the character's body art, plus native action remaps (v0.18 C form), written
> into each host player's copy after creation, remote players included. Movement fields `move.*` (template data:
> range and writability) are owner-writable in the owner's update; `"move"` sets them once at spawn. `native_off`
> groups (template data: buttons, input claims, checks) turn the template's own specials off; `hod.native_off(p, g, b)`
> changes them at run time.
>
> ## E. Events
> `character_spawn(p)`, `character_off(p, reason)`, `land(p)`, `hurt_react(p, kind, source) -> {state}` (declared
> form `hod.hurt_rule`), `display(p, state, args)`; `state_enter`/`state_exit` take script states.
>
> ## F. Failing closed
> A character's mod failing closed leaves its script states for the template's idle state, withdraws its claims,
> rules and `native_off` answers, and keeps its motions and art: the player goes on as the bare host. `character_off`
> fires in the mod's other scripts if they still run. Logged, and shown once on screen.
>
> ## G. Budgets
> The character's own (local) player: per owner per frame 2,000,000 Lua instructions / 8,000,000 gas (4e8 units, v0.21 H); per handler
> unchanged. Remote copies: the normal owner budget. Numbers to confirm by measuring (M1).
>
> ## H. Online
> No restriction. The game's own player records carry the base state and action ids; the state record adds which
> script state. A machine without the mod shows what its own seat holds (CHARACTER_SLOTS §6, G4).

## 6. How a markup character mod is laid out

### 6.1 Files

```
ninja.hodmod                         the manifest (6.2)
files/behaviour/ninja.lua            the character's script (or .wasm)
files/behaviour/ninja_motions.json   motion names -> animations
files/art/p_body.opd                 the body art (the mod's own, made with the tools' opd recipes)
files/menu/*.png                     select portrait, status face, icons (menu-art recipe -> chara_SEL<NN>...)
files/sound/vx_ninja.xsb/.xwb        the voice bank
files/text/ninja.json                name, profile, move names (text-add)
```

### 6.2 Manifest

```json
{"uuid": "...", "id": "ninja", "needs": ["packages", "behaviour"],
 "characters": [{"uuid": "<character uuid>", "name": "Ninja", "seat": 13,
                 "package": "ninja", "def": "data/player/player_test13.def"}],
 "packages": [{"id": "ninja", "make": [
    {"path": "data/player/player_test13.def", "kind": "def-clone",
     "params": {"from": {"host": "simon"}, "seat": {"character": "<character uuid>", "as": "id"},
                "name_text": "...", "stats": {...}, "start_items": [...]}},
    {"path": "data/opd/player/chost/p_body.opd", "from": "files/art/p_body.opd", "seat_names": true},
    {"kind": "menu-art", "params": {"seat": {"character": "<character uuid>", "as": "index"}, "art": "files/menu/"}}]}],
 "behaviour": {"api": 1,
   "scripts": [{"id": "ninja", "lua": "files/behaviour/ninja.lua"}],
   "data": {"motions": "files/behaviour/ninja_motions.json"},
   "assets": {"sounds": [{"id": "voice", "bank": "data/sound/vx_ch.xsb"}]},
   "characters": [{"id": "ninja", "character": "<character uuid>", "host": "simon", "scripts": ["ninja"],
                   "motions": "motions", "voice_bank": "voice",
                   "native_off": ["subweapon"], "move": {"walk_speed": 1.1, "air_jumps_max": 1}}]}}
```

- The keys of S2's `characters` entry don't change. `def` names the package's `def-clone`, which now clones **the
  template's def record** (`"from": {"host": "<template>"}`) and gets the seat, `Test<seat>`, stats, start items and
  text from the mod (R2 lists the fields).
- `seat_names: true` (new, small) puts a carried file at the per-seat name (`chost13/p_body.opd`); the same for the
  voice bank. The loader checks the names match the host's patched strings.
- New rule for HODMOD_REFERENCE §9.1 and §12: a user mod **may** have a `characters` entry when its
  `behaviour.characters[]` names that UUID with a known `host`. It still may not carry a player module, an
  `xex-clone` or native code. A `characters` entry with neither a built-in module nor a host is refused.
- One mod, at most 4 characters (the seats).

## 7. Online

- **Same mod on both PCs:** the same seats (CHARACTER_SLOTS §3), so the same host clone and the same script-state
  slots. PAMA carries the base state and action; the state record adds the script state. The remote copy draws the
  same motions and runs `display` handlers. Hits: the game's own rules (the attacker's machine takes enemy HP,
  8224E700); `strike` and player shots run on replays too (v0.6 D).
- **A PC without the mod:** its seat holds another character or nobody. That's the open risk of CHARACTER_SLOTS §6
  (G4), unchanged: no online restriction (user rule). The Mod Loader's room view marks "plays a character you don't
  have" (S7).
- **A PC with an older or newer version of the mod:** the state slots can differ. The state record carries the mod's
  data version, and a mismatch makes remote copies show the default motion of the slot instead of running `display`
  (logged once).
- Script-side shared state goes through `hod.net` as today (≤11 bytes, best effort).

## 8. Saves and items

- The character's 290 save bytes move with its seat (S6). The mod's store (v0.22) holds script progress (unlocked
  moves, counters).
- Card, spell or weapon kinds are the mod's items (item slots: numbered per start, referenced by UUID). The def-clone's
  start items take item references once package recipes take them (ITEM_SLOTS §10c, "package recipes take no item
  references": a follow-up there).
- A martial art comes through the `martial` kind (ITEM_SLOTS §10d), registered with `hod.martial_art` to a script
  state.

## 9. Reverse engineering first (R-tasks)

All on Opus medium (the user's rule 2: RE). Sonnet may run the searches and dump the listings. Sources: the generated
code (`recomps/wrexxial/HarmonyRecomp/generated/dllsimon/`, `dllsoma/`, `default/` for the exe), Dana's Nathan code
(`external/CVHDmods/mods/nathan/`, the addresses rebased from 0x836C0000 to Simon's 0x835A0000), `CHARLOTTE_*.md`,
`ONLINE_SYNC_AND_DESYNC.md`. No game runs: anything that needs one becomes an H-check.

| R | Question | How |
|---|---|---|
| **R1** template map | For Simon (then Soma): the vtable (id entries 143/144, martial-art query 268, motion setter, voice callback, bank-path getter, update, the copy at `vt+0x264`), the player's id field for remote players, the controller offsets (state ctrl+572, next state +580, attack +608, local +556). Simon from Dana's addresses minus 0x120000 (836D16C8 → 835B16C8, inside Simon's code base 0x835B0000) | Dana's override list (`INVENTORY_NATHAN.md` §1a) rebased; confirm each in `generated/dllsimon` by its code. Soma: the same functions by vtable index, then by code shape (the v0.19 shared layout says the layout matches) |
| **R2** def vs. module | Which of the body sprite path, model folder, voice bank names, text ids, base stats, start items and weapon kind the game reads from the def (808-byte record) and which from the module | The def's consumers from the table built by `8245BFA8`; Axe Armor's record (`axe_pl/p_axe_pl`) and Nathan's def-clone fields; the module's string refs (Nathan patched `nathan/p_nathan.opd` in the module) |
| **R3** states | How a state id dispatches (a table or a switch), the count, what an id past the end does, which states the character never needs natively (candidates for the K slots), whether enter/update/exit are shared between states (v0.21 D: "enter functions are shared"; slots must filter by id) | The template's state functions from the update (Simon's state 37 enter/update/exit as the known case: 836D16C8/17A8/18B8 rebased); xrefs of ctrl+572 writes |
| **R4** native specials | The input bits and functions of Simon's subweapon throw and whip special (Soma: soul buttons B/RB/LB), and the checks or slots that turn each off with no side effects | The update's input reads; Nathan's input masking (`INVENTORY_NATHAN.md` §1d step 13, P12) |
| **R5** movement fields | Where walk speed, jump velocity, gravity and air-jump count are read, and whether writing them per player is safe (Nathan's speed scope: stats+388/+392 around 836DC9A0 and 836D7C50) | Readers of those fields in the template; the movement object +0x150/+0x158 |
| **R6** boxes | Whether the body hurtbox and weapon hit clips come from the art's frames (so new art brings its own boxes) | Nathan's WeaponClip (823D31C8, 823D4098) and the collision-shape research (`COLLISION_SHAPES.md`) |
| **R7** hurt reaction | Where the hurt reaction (knockback, stagger, launch) is chosen and the state it sets, for `hurt_react` | The incoming-damage path into the player (hub kIncomingDamage, `ONLINE_SYNC` PADM) and the template's hurt states |
| **R8** remote copies | Whether a remote player's module runs its update (with what input) or only applies PAMA records, so which script handlers run on replays | `82440108` and `sub_824626F0` (PAMA) into the player; the module update's local test (ctrl+556). **Answered 2026-12-06 from code** (`charhost/REMOTE_COPY_RE.md`): the per-frame update `824470B8` drains and replays the queued records (`82463A68` → `824626F0`, remote only), then runs `82447D40` and the module update for every player (skipped while +2380 ≥ 2, ride/hold, or +2932 == 1). Remote copies get no buttons (input builder local only; states gate input on ctrl+556 == 1), so `update` runs each frame and `enter`/`exit` run on PAMA's setState (char vt+344); input handlers don't. PAMA owns the state id, its 8-bit arg, facing and position; strikes take HP only where the attacker is local (`8224E700`). Live rate left: `C-online-remote-mirror-rate` |

## 10. Owed game checks (each needs the user's OK; on a copy, never `game_fresh_v060`)

- **H1** a bare host (Simon template, no scripts) on seat 13: select, stage, walk, jump, hurt, death, revive, the
  mod's body art and voice. This is G1 + G2 with the host.
- **H2** a script state (dash) and a strike: local, and seen from a second machine (state record, PAMA).
- **H3** `native_off`: the subweapon button does nothing, and comes back after a forced fail-closed.
- **H4** budgets: M1's measurement with 4 local players and 2 online.
- **H5** the Soma template, the same as H1-H3.

## 11. Choices (all settled by the user, 2026-11-30)

| # | Question | Decided | Why |
|---|---|---|---|
| CH-1 | Which official module is the host? | **Templates as data; Simon first, Soma second and then the default** | Simon is proven and its hooks are known; Soma is in every install, so third-party characters need no DLC |
| CH-2 | When a character's script fails mid-stage? | **Fall back to the bare host** (template's own moves, mod's art), logged and shown once | a character can't be removed from a stage; ending the stage punishes the player for a mod bug |
| CH-3 | How do new states exist? | **Multiplex onto K reserved template states** (target K ≥ 8), not a patched state table | the image can't grow; reusing states keeps the game's own transitions and PAMA sync; no native code |
| CH-4 | Script budget for a character | **2x the per-owner frame budget for the local character only** | one character replaces a module's per-frame work; measure (M1) before settling |
| CH-5 | Host-side native code? | **Settled (user): none, catalogue entries in the proxy only** | one engine; the user's "proxy is the only native code" rule; Nathan's code-only hooks have data or engine replacements (§2) |
| CH-6 | Nathan onto the host? | **Settled (user): as soon as possible.** Nathan is the host's first real character (H6): re-created on the Simon host beside the compiled port, then `nathan-dss` and his own module retire | the user's answer (recommended was "later"); his host is a per-seat build, so S9's base-relative rework of Dana's addresses is no longer needed |

## 12. Build plan (independent pieces)

Models per the user's rules (2026-11-28): RE, specs, native and shared helpers on Opus medium+; decided patterns, docs,
UI and test checklists on Sonnet. Each piece adds a CHANGELOG line (Unreleased); each code piece gets one Sonnet high
reviewer per round (max 3).

| Piece | What | Files | Needs | Model | Area |
|---|---|---|---|---|---|
| **H0 spec** (**done 2026-11-30**: merged as v0.23; B is the built object form) | merge §5 (v0.23) into the behaviour spec after the user's confirm of §11; one Sonnet review | `behaviour_api/BEHAVIOUR_API_SPEC.md` | v0.22 merged first | Opus (spec) | behaviour API owners |
| **H1 RE Simon** | R1-R8 for `dllSimon`; results in `docs/research/charhost/SIMON_TEMPLATE_RE.md` | doc only | — (can start now) | Opus medium (RE) | clone kit |
| **H2 template data** (**done 2026-11-30**, §12a) | `tools/charhost/templates/simon.json` + catalogue entries `host:simon`, from H1; a schema check and tests | `tools/charhost/` (new) | H1 | Opus (shared data the engine trusts) | clone kit |
| **H3 host build** (**done 2026-11-30**, §12b) | the `char-host` build per (seat, template): `xex-clone` + `patch_id` + name patches, cache key, `playerhost.status`/`ensure` for host seats; `enemyproxy` accepts a host module line for a third-party character | `tools/hodlib/playermodule.py`, `playerhost.py`, `enemyproxy.py`, `tools/charhost/build.py` | S4, S5, H2 | Opus (native build, address layout) | clone kit / Mod Loader |
| **H4 manifest and loader** (**done 2026-11-30**, §12c) | `behaviour.characters[]` parse and check, the user-mod rule (§6.2), `seat_names`, `def-clone` `from: {host}`, `character` lines in `behaviour.txt`; HODMOD_REFERENCE §9.1/§12 | `tools/hodlib/hodmod.py`, `recipes.py`, `tools/modloader/hodmods.py`, the reference doc | H0 (text), H2 (template names) | Sonnet (decided pattern), Opus for the user-mod rule's check | Mod Loader |
| **H5 engine surface** (**done 2026-11-30**, §12f; offline only) | the new catalogue kinds `state_replace` and `command` (§2), then v0.23 B-G in the proxy's engine: character scope, script-state slots, the state record, motions, `move.*`, `native_off`, events, fallback, budgets | `tools/hodproxy/behaviour/` | H0, H2 | Opus (native) | **HoD-proxy session** |
| **H6 Nathan on the host** (CH-6: first real character) | Nathan re-created in Lua on the Simon host, in steps: whip and Tackle (script state + `command` table), then the DSS (casts, modifiers, rules, shots, summons, draws, card swap, net); a tiny offline smoke script first for the runner; side by side with the compiled port, then `nathan-dss` and `dllTest12`'s own patches retire and S9 is dropped; one state also in WASM | `tools/hodproxy/behaviour/proof/proof-nathan-host/`, later `tools/make_hodmods.py` (`nathan.hodmod`) | H4, H5; his card and whip ids from item references (ITEM_SLOTS §10c) | Opus for the DSS logic and game semantics, Sonnet for porting decided tables | behaviour API + HoD-proxy session |
| **H7 UI** (**done 2026-11-30**, §12d, with the Start pieces H4 left open) | the character's host and its DLC need in the mod details; the fallback message in the loader's log view | `tools/modloader/static/loader.js`, `modloader.py` | H4 | Sonnet | Mod Loader |
| **H8 Soma template** | H1 + H2 for `dllSoma`, then H5 for it, checked with a small test character (Nathan stays on Simon) | as H1, H2 | H1-H6 passing | Opus (RE) | clone kit |

Order: H1 can start now (no dependency). H0 after the user's confirm. H2 after H1. H3 and H4 after H2, independent of
each other (different files). H5 after H0 and H2 (in the proxy session). H6 after H4 and H5. H7 last. H8 after the
Simon host passes H1-H3 in game. Nothing is playable until H3 + H4 + H5 + H6 are in and H1 (the game check) passes.
Nathan keeps his compiled port until H6 passes side by side in game; then it retires (CH-6).

### 12a. H2 as built (2026-11-30, Opus; the user asleep, so decided here)

`tools/charhost/templates/simon.json` (schema `hod-charhost-template/1`) and `tools/charhost/template.py`: `load`,
`validate` (the schema), `seat_patches(t, seat)` / `seat_names` (H3), `def_rows` / `check_def` (H4's def-clone
`from: {host}`), `catalogue(t)` (H5: rvas and offsets as numbers), `check_module` / `check_image` (every vtable word,
stock byte and fingerprint, in the stock module or a rebased seat clone). `test_template.py`: 114 checks, all passing
with the checkout's DLC 15 files. Every fact was re-read in the unpacked image and the recompiled module; H3 and H5
build from the JSON, not from H1's text. Decisions:
- **Fingerprints** are the engine's own `code_sig` (`tools/enemyai/hodai_engine.cpp`, enemyclone.TURN's): FNV-1a 64
  over the words, lis/addis immediates masked, so one entry holds in every seat's clone (tested on a seat-13 clone and
  against TURN's DLL_FuSimon signature). A function's length is its span to the next recompiled function.
- **One `state_replace` serves all 16 slots**: state 37's three functions are replaced; slots 38-52 get engine-made
  objects (32 bytes) with state 37's vtable, so they run the same replacement, which picks the script state by
  ctrl+572. Neither these nor state 53's or the martial query's functions have direct calls in the recompiled module
  (checked), so `SetFunction` reaches every call.
- **`hurt_react` answers are refused at load for `host:simon`** (and `hod.hurt_rule`): TryHurt is called directly from
  19 places, and the recompiler compiled its kind table (rva 0x2898) into a `switch`, so writing that table does
  nothing on this runtime (H1's check C6 is dropped). The native reaction states still fire `state_enter`.
- **ctrl+724 is `in_water`** (ctrl+0x2D4 of the shared layout), read-only, not H1's writable "air-jump limit off".
  `move.air_jumps_max` (0-3) is an engine counter over state 12's enters (take-off 11/15, reset on 17/18), check C9.
- **`move.*` are scales of the native value** (the manifest example's `walk_speed: 1.1`), 0.25-3.0, over body+316,
  the jump object +28 (first jump only) and ctrl+708 (gravity is inferred, C5). `frame` is absent in Simon's ctrl.
  **Game-measured since (C5, 2026-11-30, b1ba9af):** stock ctrl+708 is **580.0**, not H1's 313.6 (the constructor's
  value; init writes it later), and it is gravity (2x gave a lower, shorter jump): `jump_g` default 580.0, range
  145.0-1740.0, tagged game.
- **`native_off` `action_53`** sends state 53 on to state 1: a no-op state would leave the player stuck in it.
- **H1's def map was 4 bytes off** for the items (+0x50..+0x5C, not +0x54..+0x60); the def fields now also hold what
  Nathan's game-tested def-clone writes (+0x2C bits, +0x30 weapon, +0x34, +0x60, +0x64).
- **Owed runtime checks C1-C9** are in the template's `checks` (needs, steps, expected result). C2, C5, C7 and C8 run on
  a stock Simon on a game copy without H3/H5 and went to the game-test runner. C3, C4 and C9 wait for H3 + H5, and C1
  needs two machines. A check that fails changes the template, not the engine.
- **`answerable`** (v0.19) is recorded on every hook: true for `script_states`, `martial_query` and `voice_cue` (what
  scripts or declared data may answer), false for the tables, the native state hooks and `state_53` (engine-only).

### 12b. H3 as built (2026-11-30, Opus; the user asleep, so decided here)

`tools/charhost/build.py` (`template_module`, `clone`, `host_key`, a CLI) and the "character hosts" part of
`hodlib/playerhost.py` (`hosts_of_mod`, `ensure_host`, `pending_host`, `find_host`, `place_host`, `status`).
Tests: `tools/charhost/test_build.py`. A real seat-13 Simon host library built offline; the game check went to the
game-test runner (H1 of §10 without scripts). Decisions:
- **No new modules.txt line.** A host is listed with its seat's usual line; the HoD proxy already accepts seats
  12-15 (S5's mark). Which template a seat runs reaches the engine through H4's behaviour.txt `character` line.
- **The clone lives in the character's installed package**, made on the player's PC: `place_host` writes it as
  `data/player/dllTest<seat>.dll`, then the library and the description (with `host`, `template_sha256`,
  `host_key`), so enemyproxy lists it like any seat's module. A host package may not carry a module of its own.
- **Cache key** = template name, its module's sha, the seat, the template's patches and the tools' build code
  (build.py, template.py, playermodule.py, enemymodule.py). The clone is kept in the cache entry with its library, so
  a cached host needs neither the unpacker nor a builder; `status` asks for the template module only when nothing is
  cached or placed.
- **Every step is checked, never guessed:** the module's sha, the moved image against the template as stock, each
  patch's stock bytes, the patched image with the seat's bytes, and the id function answering the seat.
- **Seat 12 is allowed** for a host (its base 0x836C0000); a seat already given a player module this start is refused.

### 12c. H4 as built (2026-11-30, Opus; the user asleep, so decided here)

`hodlib/behaviourmod.py` (`parse_characters` host entries, `host_template`, `host_lines`, the `character` lines),
`hodlib/recipes.py` (def-clone `from: {"host"}`), `hodlib/modpackage.py` (`seat_names`), `hodlib/hodmod.py`
(`_host_records`, `host_characters`), `modloader/hodmods.py` (the user-mod rule, H3's `playerhost.status` for host
characters). Tests: `tools/modloader/test_charhost_mods.py`; `test_charslots(_ui).py` now seat their added mods'
characters on the host. Decisions:
- **Object form, as spec v0.23 I settled:** a host entry is `behaviour.characters.<local name>` with `"host"`; its keys
  are checked against the template (`states` ≤ the template's 16 slots, `native_off` its groups, `move` its fields and
  ranges, `air_jumps_max` whole) and the block (`scripts` its script ids, `motions` a data name, `voice_bank` a sound
  id). It is the mod's own character (no `tested`), ≤4 per mod, one entry per character.
- **The line** is `character <name> <seat> <template>` after the `row` lines (LOADER_CONTRACT §3), one per host entry;
  it is also v0.10's claim scoping. The entry's keys go into its `characters.json` entry (no extra lines). Agreed
  with the HoD proxy session (its reader) and H3 (no new modules.txt line; the seat's usual one).
- **Records:** a host character's def is a def-clone `from: {"host": <the same template>}`, and a def-clone from a
  host must belong to a host entry, so the game never loads `dllTest<seat>.dll` without a host behind it. The template
  gives the source path, sha, size and stock checks; `fields` sets the template's `clone: "mod"` fields by name; the
  `{seat}` fields (`chost<seat>/p_body`) and the seat's module name are set from `seat`. Without Simon's DLC the
  recipe fails with the template's own reason ("needs Simon's DLC (package 15) for its character host").
- **`seat_names: true`** is a package key: the package's own files at the template's placeholder names
  (`data/opd/player/chost/p_body.opd`, `data/sound/VX_CH.xsb/.xwb`, `VXJ_CH...`) are installed at the seat's names.
  It needs one host def-clone in the package (its seat) and at least one placeholder file.
- **The user-mod rule (§6.2)** is in `Mods.char_seats`, before seating: a mod that doesn't come with the tools has
  characters only on a host (else incompatible, no seat taken). A player module or `xex-clone` stays refused as before.
  Built-in mods keep characters with a player module (Nathan) or plain test characters.
- **Open (not H4):** a package's `seat` is still the one the mod was made with: writing each start's seat into the
  package's recipes (CHARACTER_SLOTS S1 hooks, "not yet") is needed before a host character can sit in another seat
  than its package's. The Start step's `playerhost.ensure_host` per host character (H3's API) is not wired into
  `modloader.py` yet (H7 or a later Mod Loader piece). (Both done in §12d.)

### 12d. Start and H7 as built (2026-11-30, Opus; the user asleep, so decided here)

`modloader.py` (`_start_seat`, `_host_seats`, `_character_hosts`; the package sync re-seats each package),
`hodlib/modpackage.py` (`reseat`), `hodlib/recipes.py` (`reseat`), `modloader/hodmods.py` (`hosts_for_page`,
`FALLBACK_RE`/`parse_fallback`/`fallback_note`), `modloader/static/loader.js` (`hostLines`, `fallbackLine`). Tests:
`tools/modloader/test_charhost_start.py`. Decisions:
- **Start places the host.** The package sync runs `_character_hosts` right after `_player_modules`: per host
  character of a mod that is on, `playerhost.ensure_host(<installed package>, <hosts_of_mod block with this start's
  seat>, exe, <content packages folder>)`. "ready" says nothing; "building" makes Start wait and go ahead when the
  build ends (`_PKG_BUILDING`, `_start_after_build`, as the player modules' builds); "failed", "needs-kit",
  "unusable" and a refused `hosts_of_mod` refuse the start with the reason. The cache key is H3's `host_key`
  (ensure_host's own). The level editor's Play runs the same sync, so it places the host too.
- **Per-start re-seating.** Before a package is assembled, `modpackage.reseat(spec, <this start's seat>)` (the seat
  from the scan's plan `seats`, by the `characters` entry naming the package) moves it to the start's seat: each
  def-clone's `seat` (a host def's seat-named fields, `chost<seat>/p_body`, follow: `recipes.reseat`, the same as
  parsing it for that seat), `nathan-menu-art`'s `seat`, the `seat_names` files at the new seat's names, and a def
  named `data/player/player_test<old seat>.def` renamed for the new seat (two characters' packages would otherwise
  carry the same record name; the game reads every `*.def` and sorts by id, so the name is free). The files change, so
  the package's content hash does and it is installed again; `place_host` drops the old seat's host. No package recipe
  takes "mask bits" from the seat today (character references in make params are still S1's "not yet"), so there
  is nothing more to move.
- **H7 details.** Each mod entry has `hosts`: per host character the template, the seat this start, the official
  DLC its module comes from (number and name) and the host's state (`placed`, `cached`, `building`, `unbuilt`,
  `no-dlc` with the reason, `unknown` without a Wrexxial game, `broken`); the details show them under the character
  lines. **The loader has no log view**, so the CH-2 fallback is shown where the last start's proxy notes and budget
  meter already are: the mod's details read hodproxy.log's first "<mod>: scripts stopped; playing on the host's own
  moves" line (spec v0.23 F; an optional "behaviour: " prefix and anything after it, a reason, accepted) and say
  that its character played on with the host's own moves. The line's exact form is the HoD proxy session's (H5): if
  it writes another, `FALLBACK_RE` follows it.

### 12e. H6 step 1 as written (2026-11-30, Opus; the user away, so decided here)

`tools/hodproxy/behaviour/proof/proof-nathan-host/` (H6's own folder): `main.lua` (the Tackle as script state 37 with
Dana's numbers, the base voice edges, Simon's voice muted), its data, `smoke/` (the smallest H5 check for the
game-test runner) and `offline/run.cmd` (the engine's own Lua and a mock: 45 checks pass). Offline only until H5.
Decisions and the spec questions Q1-Q10 sent to the HoD proxy session are in its `README.md`; the DSS steps in
`DSS_PLAN.md`. In short: **the whip stays native** (Simon's swing, his boxes and online sync; only the art and two
held-spin motions change), not a script state; **Tackle is the first script state** (Simon's command always asks for
37) and never pays MP itself (the row's cost is paid by the module's command starter); **Q1 is a major gap for H5:**
every Simon state update first calls TryHurt (rva 0x1C760) and the no-floor check (0x1C8B0), so a `state_replace`
update must run them, or a hit in a script state neither knocks back nor kills.
**User review 2026-11-30 (afternoon):** the native whip (H6-1) and the per-start re-seat (§12d) are kept as
decided.

### 12f. H2 + H3 for Soma as built (2026-11-30, Opus; the user away, so decided here)

`tools/charhost/templates/soma.json` (`host:soma`) from `charhost/SOMA_TEMPLATE_RE.md`, every fact re-read in the
plain `data/player_dll/dllSoma.dll` image (not the TU2 recompile, whose code addresses differ). Tests:
`tools/charhost/test_soma.py` (with seat clones 12-15 and the def-clone). Schema additions in `template.py` (Simon's
template is unchanged and still valid):
- **`id_stub` patch kind (the critical one).** Soma's entries 143/144 point at the shared `li r3,1; blr` (rva
  0x1CC10, 34 data references). The stub `li r3,<seat>; blr` goes into the zero gap at rva 0x21468 and the vtable
  words rva 0x308C/0x3090 are pointed at it (both checked by their stock words, base + 0x1CC10). The image check
  keeps the shared function's bytes and finds nothing else referring to the gap. `seat_patches(t, seat, image_base)`
  takes the base for those absolute words; `id_address_rva(t)` gives the id's place for build.py's last check.
- **The shared-id guard:** `playermodule.image_refs` (data words equal to an address, outside .text/.pdata) and
  `shared_id_refs` (those outside the player vtable's 288 entries: other objects' vtables). `patch_id` refuses an id
  function with any (Soma's plain clone: 29, its states' accept-attack slots); so does `check_image` for an
  `id_function` template. Other entries of the player vtable don't count: Jonathan's and Julius's entry 287 and
  Richter's 145 also point at their private id function (kept patchable, as before; what those entries are for is
  not traced). Every official player module here was checked: only Soma's is shared. A host clone with its stub
  already answers the seat, so `playermodule.build`'s `patch_id` leaves it as it is. The Mod Loader's host listing
  (`hodmods.py`) passes the exe to the reader too.
- **`string_prefix`**: the 78 `VX_SOM_` cue names (each listed by rva, from the 114-word table rva 0x2B48) renamed in
  place to `VX_C<seat>_` (same length), so no pointer moves. `seat_prefixes(t, seat)`; the mod's bank names its cues
  so. The banks: `\data\sound\VX_CH<seat>` (en, full at 19) and `VXJ_CH<seat>`.
- **Body sprite `data/opd/player/ch<seat>/p_body.opd`** (31, the room's limit) and the def's model folder
  `ch<seat>/p_body`, so a Soma character's files go at `ch<seat>`, Simon's at `chost<seat>` (each template's
  `seat_names`).
- **`def.cut`**: the def is record 0 (340 bytes, 50 collection ids) of the 6-record `player_default.def`; the clone
  keeps the bytes before rva 0x158 and writes count 1 (`recipes._host_def`; the template's stock checks may exceed the
  64 rows a mod may write).
- **`native_off` `clear_bits` + `required`**: `guardian` clears ctrl+528 bit 0x80 once after init (the moment the
  slot objects are made). It is `required` (behaviourmod adds it to every Soma character) because the script states
  replace state 39, the ground guardian pose. Bullet souls are `bullet` (pressed 0x80), weapons `weapon_x`/`weapon_y`.
  **New for H5:** the engine must apply `clear_bits` (Simon's groups never used it).
- **Script states**: slots 40-52 (13), engine-made 40-byte objects with state 39's vtable 0x3368; its three functions
  have no `bl`/`b` callers in the plain module. Hurt states 26, 27, 28, 30 (29 has no object; check S4). `hurt_react`
  refused as for Simon (TryHurt rva 0x1B088 has 21 direct callers).
- **Function lengths** are spans to the next function start known in the plain image (.pdata, every data word into
  the code, `bl` targets), trailing zero words dropped: several of Soma's state functions (the 5-word enter thunks of
  11, 12, 15, 17, 18) have no .pdata entry.
- **`jump_g` (ctrl+708) default 580.0**, not the RE doc's 313.6: Simon's was measured 580.0 in game and shown to be
  gravity (H2 C5); Soma's init calls entry 10 with 580.0, the likely writer. Soma's own value is check S1's.
- **Base-game module path**: `template.default_module` reads `assets/data/...` (no `game/` folder) and the Mod
  Loader's host reader (`playerhost._host_reader(content_dir, exe)`) takes `data/...` from the game data next to the
  exe; build.py's "another version" text says "the game" for package 0.
- Owed: S6 (a seat Soma host boots, the lobby shows the seat, 143/144 answer it, attacks still accepted) went to the
  game-test runner with S9/S11; S7/S8/S10 wait for H5.

### 12f. H5 as built (2026-11-30, HoD proxy session on Opus; the user away, so decided here)

The engine half is `tools/hodproxy/behaviour/bh_character_api.h` + `bh_character.h`, the guest half
`tools/hodproxy/charhost.h`, the templates `charhost_tmpl.h` + the generated `charhost_templates.h`
(`gen_charhost.py`, from this design's template JSON plus the constructor, TryHurt and no-floor fingerprints). The
decisions (H5-1..H5-11: `state_replace` as a per-seat vtable copy rather than SetFunction, templates checked by
fingerprint in each seat's clone, set_state as ctrl+580/+588 writes, exits run by the engine, state events from the
after-update, native_off on the input object, move scales, the 2x owner budget, the CH-2 line, the command word), what
is not built yet (named motions, the state record, `hod.facing`, `hod.is_replay`, WASM `hod_state`, `p.atk`,
`hod.mute_native_voice`) and the answers to H6's Q1-Q10 are in BEHAVIOUR_API_SPEC.md "v0.23: the proxy half, H5".
In short: **Q1 is built** (the update thunk runs TryHurt and the no-floor check first; on either it zeroes body+336..348,
calls vt[4] and skips the script); **Q2** is a host entry key `"commands": "<data name>"` (a Mod Loader change in
`behaviourmod.HOST_KEYS`). Owed: the boot check and the runner's first H5 check with H6's `smoke/` mod; then C3/C4/C9.

### 12g. Equipment as built (2026-11-30, Opus; the user away, so decided here)

**Why:** a host character couldn't attack (test13 on Simon, the Soma host S6). At stage start `sub_82459E30` keeps a
saved item only when its row mask has `1 << (id - 1)` (`sub_823C98B0`), and no game row has the seat bits 12-15, so
the per-stage equipment object was empty and the weapon buttons bailed before any request. Also every weapon row's
sprite slot for ids 12-16 (+0x54 + 4 x (id - 1)) is 0. Diagnosis: the coordinator's notes, "charhost_test13_no_attack
_diagnosis.md". Built: the templates' `equipment` block (`template.py` schema, `equipment()`), recipes' `table-row`
from a host (`_host_table_row`, re-made by `recipes.reseat`; `modpackage.reseat` calls it), `tools/charhost/
equipment.py` (the author's side), both test characters (`make_test_character.py --template simon|soma`). Tests:
`tools/charhost/test_equipment.py`. Decisions:
- **The weapon row is the package's own table** (one row, Nathan's pattern), not an `item_slots` item: the step needs an
  official package without a weapon table, Simon's has one (ITEM_SLOTS §10c), and items take no character references.
  Its index is the mod's (`first`, 145-499, never a pinned one); the item-slots step steps around an installed
  package's table. Two host mods choosing the same index aren't caught yet (open; items with character references
  would end it).
- **The row:** the template's starting weapon (Simon: weapon 143 / item 0xC2; Soma: weapon 5 / item 0x38) with its
  mask the seat's bit only (the template character can't take it), the template character's sprite ids also in the
  seat's slot (Simon `ff ac ab aa`, Soma `ff ff ff 08`) and its text indexes 0, so its name is index 0 of groups 0/1 in
  the **package's own text bank** (a weapon row's text indexes are its package's: DLC 3's rows use 0 and 1). The
  package therefore makes six banks (17 groups, as every official package's); Soma's name and description are the base
  game's (weapon 5's), Simon's the mod's own (his are in DLC 15's bank, which text-bank doesn't read).
- **The def** names it in the template's `def_fields` (Simon `weapon`; Soma `weapon` and `equip_1`, his second hand).
- **The other rows by bits:** `table-bits` overlays add the character's bit by reference (`{"character", "as": "bit"}`,
  resolved per start by `check(seats=)`) to every row with the template character's bit: Simon 0x200 on armour (base +
  DLC 2/3/4/7) and sub-weapons (base + DLC 2/4); Soma 0x1 on armour and souls (base + DLC 2/3/4/7). Each overlay
  pins the game's table and `expect_rows`; a DLC's only while installed. They compose with Nathan's D12 bits.
- **Soma's other weapons are not opened:** with only the bit they would equip with sprite slot 0 (no or wrong art).
  Open: a recipe that copies a row's sprite slot, or items with character references.
- **The packages exception** now also covers a package with a host def-clone (`hodmod`: overlays and features, never
  groups); the mod's `character` flag stays the player-module one, so an added mod with a host character may carry
  them (the user-mod rule gives added mods characters only on a host).
- `template.py` changed, so the host cache key does: every placed host is built again at the next Start.
- Owed in game (runner): test13 whips on X, its sub-weapon on B, the status page shows "Host Whip"; the Soma test
  character swings its starting weapon on X/Y; both after a re-seat to 14. A save row that already holds the
  template's own weapon (0xC2) from earlier runs keeps it: clear seat 13 first.
- **The open item, closed (2026-11-30, `HOST_CARDS_RE.md` §4 P1, commit 55e7afa):** `item_slots` items take
  `"characters": [ref, ...]` (1-4 `{"character", "tested", "name"}`, no `"as"`: always the bit), resolved
  per start by `itemslots.seat_bits` in `hodmods.scan` and by `hodmod.check(seats=)`; the seats' bits are ORed into
  the kind's mask after `set`. Kinds with no known mask are refused. The host Nathan's cards use it (game-checked by
  runner 5: host cards 1-2 PASS, 3-5 owed). Two host mods' clashing weapon indexes are §12h item 3.

### 12h. Soma's three gaps (2026-11-30, Opus; the user away, so decided here)

**1. host:soma's free motion ids** (RE in the plain `dllSoma.dll`; `charhost/SOMA_TEMPLATE_RE.md` §4.5). The motions
hook takes `"free"` (template.py: the motions table only, 1-64 distinct ids below its count; `check_image` checks each
stock word 0 is 0xFF; `T.free_motions(t)`). simon.json lists 193-235 (gen_charhost's old list), soma.json 45 ids: 194,
197, 198, 205-213, 216-221, 226-231, 235, 241-243, 250, 251, 253-267. Every ctrl+584 store in Soma's module is a
constant (2-74, 133-157, 233, 234, 236-239, 252), the weapon swing's pair (state 23/24/25 enters: group base +0/+1/+2,
recovery +4/+5, groups of six from 97 to 187-192, through vt[5] rva 0x1A910), a setState(1 or 8, arg) argument that
stand/crouch play as the motion (204, state 37's 161, the recovery motions), or entry 285's group base (73 + 6k, at
most 193) at rva 0x1BB84, which plays only when the stock entry has art (so never a stock-0xFF id: the proxy writes the
player's copy, not the stock table). 193 (entry 285's output) and 195/196 (its inputs) are left out. The exe has no
store to ctrl+584 and its overrides stop at 0x49. Residual: the exe's PAMA (`82463874`) may setState(1, arg) from
stage data (as for Simon). **Owed, the proxy half:** `gen_charhost.py` still keeps its own FREE_MOTIONS (soma `[]`):
it must read `T.free_motions(t)` and `charhost_templates.h` be regenerated (the proxy writer's, asked through the
coordinator). Until then the Mod Loader (`behaviourmod.host_motions`) accepts Soma names the proxy refuses at load.

**2. Soma's other weapons: opened, with his sprite ids.** Sound for the same reason the starting weapon's row is: the
game equips a row for the seat only with the seat's mask bit and draws it from the seat's sprite slot, and every one of
Soma's 85 rows (80 base, DLC 3: 1, DLC 4: 2, DLC 7: 2) has his ids at slot 1 and 0 at 12-16. Built: `table-bits` takes
an optional `"copy": {"from", "base", "index"}` (in each matching row the u32 at `from` also goes to `base` + 4 x index;
never onto the mask field or `from`; a target holding another nonzero value is refused, so two seats never overwrite
each other and a re-run changes nothing). The template's bits entries may say `"sprites": true` (weapon tables only);
`equipment.bits_overlays` then adds the copy with `index` a character reference (`as: index`), resolved per start
like `set`. Soma's block gains the four weaponset tables (14 bits tables). The package's own weapon row stays (the def
names it; harmless next to base weapon 5 now being open too). Owed in game (runner): the Soma test character picks
another Soma weapon (a DLC 4 one too) in the lobby and it swings with Soma's art at seat 13 and after a re-seat to 14.

**3. Two mods with one weapon index:** `itemslots.table_clashes` over the enabled mods' `declared_tables` (a host
package's weapon row, Nathan's whip rows, old-style table-rows) in the loader's order; `hodmods.scan` makes the lower
one incompatible with a reason naming the other and the index ("choose another index ... (its "first")"). A refused
mod's indexes are not taken. A mod above it that is off for another reason still counts (minor).

### 12i. H6 proper as built (2026-11-30, Opus; the user away, so decided here)

**Switched off until the release that ships the behaviour engine** (`make_hodmods.NATHAN_HOST_IN_MOD = False`; the
`--nathan-host` build has him): v6 needs "behaviour", and a mod that needs it is off as a whole, the compiled Nathan
too, on a proxy without the engine, so the shipped `nathan.hodmod` stays v5 (the compiled Nathan only); the tests
build v6 through the flag. Flip the switch at that release.
Nathan on the host is a second character of `nathan.hodmod` (v6), "Nathan Graves (host)", beside the compiled one
(pinned 12, kept until the user drops it): his own UUID and package "nathan-host" (seat 13 preferred), the proof
folder's script and data, and the host entry with `motions` and `commands` (the Mod Loader writes both into the
characters data entry; a null one is left out, as the proxy refuses it; `behaviourmod.check_motions` mirrors the
proxy's reader, free ids from the template's `free` list or the generator's). The package takes the compiled
package's body sprite and voice banks from the same runs at the host's placeholders (`"take"`, a new modpackage make
form; `seat_names` covers taken files) and the §12g equipment (weapon 0x95, Simon's whip row named Hunter Whip; the
bits overlays chained after Nathan's own on the same tables, so the mod stays "compatible"). Offline:
`proof-nathan-host/offline/engine.cmd` loads the folder the Mod Loader writes in the real engine (28 checks); the
real package assembly is in `test_nathan_mod.py`. Decisions H6-6..10 and what isn't on the host yet (his name, start
items): the proof README. **The DSS is blocked in game:** the host seat can't equip a card (DSS_PLAN §10 G8: item
rows take no character reference); the other missing calls are listed there. Owed: the game check.

**G8/G9 (2026-12-01, Opus):** G8 is done (§12g's closing note). G9: the host def-clone's `text_ids` (+0x08, +0x0C,
+0x10; `make_hodmods.NATHAN_HOST_TEXT_IDS`) put the host package's number in the name, biography and short name
ids, and his package's banks hold `NATHAN_NAME` at groups 6-8 (as the compiled package's). His start items are
the Hunter Whip and the Mercury + Salamander pair (P3); Card Swap (word 1) waits for G2 (the host seat needs its
own Card Swap row) and the 20-card collection list (+0x8C, the whip's scaling) for Lua.

### 12j. Host packages' own files and the seat-14 swing (2026-11-30, Opus; the user away, so decided here)

**Why:** runner 4 (coordinator notes `host_whip_art_diagnosis.md`, `host_nathan_body_diagnosis.md`): the Simon host's
whip swings with no chain, the host Nathan is invisible, and the Soma test character re-seated to 14 leaves state 23
after one frame. Built and decided:
- **Weapon art (§12g's missing half).** The game builds a DLC weapon's sprite path in `8246CA28`
  (`data/opd/weapon/` + `wp/p_wp%.2x.opd`, prefixed with the device of the package whose table holds the row, found by
  `8246D800` over the DLC tables' inclusive index ranges `first..first+count-1`, set in `8246D530`), and the weapon
  object (`8246E108`) reads the sprite ids at row+0x54+4 x (id-1) with id = ctrl entry 144 (the seat). So a host
  package's own row needs the art in that package. The templates' `equipment.weapon` gains `"art": {"folder", "files":
  {name: sha256}}` (`template._check_art`: every sprite id byte other than 0xFF has its p/f/c file; `weapon_art(t)`):
  Simon the nine `dlc:15/data/opd/weapon/wp/` p/f/c_wpaa-ac, Soma base p/f/c_wp08 (each .opd names exactly one page
  and one palette, no folder). `resrecipes` kind **`host-weapon-art`** `{"host": <template>}` (game-only, package
  folder `data/opd/weapon/wp/`) copies them byte for byte after the sha check; `equipment.package_make` adds the folder
  entry, so the test characters and the host Nathan's Hunter Whip get it. The names follow the sprite ids, not the
  seat, so a re-seat leaves them. The Mod Loader's clash check no longer refuses a package file that is a byte-for-byte
  copy of the game's or another (official) package's file (Soma's art is a base file, Simon's DLC 15's).
- **Body pages beside the body.** An .opd names its pages and palette without a folder and the game looks beside it;
  stock characters' sprites are preloaded by name, which is why test13's stand-in drew. modpackage: a folder make
  entry's `"take"` may name a folder of the run (`"data/opd/player/chost/": {..., "take": "data/opd/player/nathan/"}`):
  every output there by its own name, except those another entry of the package takes by name from the same run
  (`p_nathan.opd` -> `p_body.opd`). `seat_placeholders` gains `seat_folders(t)` (placeholder folders whose pattern
  names the seat: Simon `chost/`, Soma `ch/`); `_seat_maps` moves every carried or taken file in such a folder to the
  seat's folder (spec `seat_files`) and records folder takes in `seat_folders`; `reseat` recomputes both. The Nathan
  builder's `NATHAN_HOST_PAGES` takes `c_nath.col` and the 82 pages (`f_nathanNN`, `f_ndssN`) into `chost/` (64 make
  entries max: one folder entry, not 83). His motions.json gains Dana's crouch-enter remap (motion 20 -> anim 30).
  The proof README's H6-9 sentence ("pages stay in nathan/") is now wrong; it is the proxy folder's (not edited here).
- **Held rules (spec v0.29, the proxy side in fd43cd0):** `behaviourmod.HOST_KEYS` gains `"held"` (default `[]`),
  `check_held(v, t)` mirrors the proxy's `char_held_parse` (at most 4; state/release native, not a slot, not death, not
  equal, one rule per state; swing a motion id of the table; motion another id or a name, which `check_files` finds in
  the motions file; button a `suppress_pressed` group) and the characters data entry carries it. The host Nathan's
  `NATHAN_HOST_HELD`: `{23 -> 1, swing 187, whip_spin}` and `{24 -> 8, swing 188, whip_spin_crouch}`, button `whip`;
  motions.json's 191/192 remaps get `"loop": true`. `tackle.seconds` stays 1.083333.
- **The seat-14 swing: found in the game (2026-11-30, this session, copy game_s14, proxy speedfix af223413).** Both
  test mods on, the Soma test character at 14: state 23 enters (motion 145, attack busy set) and the motion-ended flag
  ctrl+4 rises the next frame, so it leaves; alone at 13 the same swing holds 1.1 s. Its stand loop (motion 2) repeats
  every 0.72 s, the Simon test character's period at 13, not Soma's 1.13 s: **the seat-14 player ran with seat 13's
  body sprite.** The game reuses a body sprite already loaded under the same file name, whatever its folder (the stock
  preload by name, `host_nathan_body_diagnosis.md`), and both bodies were `p_body.opd` (`chost13/`, `ch14/`); Simon's
  art has no animation for Soma's weapon motion 145, so the motion ended at once (B, motion 239, exists in both).
  Fix: the templates' body_sprite value is `data/opd/player/chost{seat}/p_ch{seat}.opd` (Soma `ch{seat}/p_ch{seat}.opd`,
  31 characters, his room's limit) with `"placeholder"` keeping the name mods carry (`chost/p_body.opd`, `ch/p_body.opd`;
  `template.py` validates it, `modpackage.seat_placeholders` uses it). The def's model folder was left unchanged (it is read: see the next point).
  Pages and palettes are shared by name the same way: a host's own art must not reuse another character's page names
  with other bytes (the stand-ins and Nathan's pages are byte-identical to the originals). The weapon art loaded fine
  at both seats (no failed opens). Logs: coordinator notes `s14_logs/`.
- **The seat-14 swing, second failure: the package drive (2026-12-01, Opus; diagnosis in the coordinator notes,
  `seat14_fail_diagnosis_2.md`).** With each seat's own body name nothing was served from the name cache any more,
  and the Soma host's body was opened as `D:\data\opd\player\ch14\p_ch14.opd`, not from its package (DLC15). The exe's
  body path builders (`824481B0`, `82448330`) and voice bank path (`824537B8`) put the player's package drive
  (player+2344's row) in front of the path only when ctrl vtable entry 147 answers non-zero; stock Soma, a base-game
  character, answers 0 (rva 0x1B468, `li r3,0; blr`), Simon 1. New template patch kind **`vtable_word`** `{entry,
  stock_rva, stock_code, new_rva, new_code, used_by}`: one vtable word moved from one constant answer to another
  already in the code (both `li r3,n; blr`, checked in the image as stock and after the patch; both words absolute,
  image base + rva). Soma's `package_files` points 147 at the shared `li r3,1; blr` (rva 0x1CC10, the one the id stub
  leaves alone); Simon needs none. The def's model folder (+0x7C), read by the character-select preload
  (`DLCnn:\data\opd\player\<+0x7C>.opd`), is now the body's per-seat path without `.opd` (`ch{seat}/p_ch{seat}`,
  `chost{seat}/p_ch{seat}`). The earlier "Soma alone at 13 passed" was the name cache serving its preloaded
  `p_body.opd`, not proof that its body loads from the package. Tests: `test_template.package_drive` (every template
  at seat 14: entry 147 -> `li r3,1; blr`), `test_soma` (the patch, its refusals, the clones' 33 users of the shared
  answer, the seat-14 def-clone's +0x7C), `test_host_files` (+0x7C + `.opd` = the body path at every seat).
- Tests: `tools/charhost/test_host_files.py` (schema, kind, folder take, seat folders, assembled at 13 and re-seated
  to 14: files and row bytes); `modloader/test_charhost_mods.py` checks the host Nathan's page take, seat folder and
  art entry. `template.py` changed, so every placed host is built again at the next Start.

### 12k. A host's own whip art on the chain and Magnes swing (2026-12-04, Opus; Dana's report on Rusty)

**Why:** a Julius host with its own whip (Rusty, `p_wpe0.opd`) swings her own whip on X, but Julius's chain shows on
the whip hold and the Magnes swing. **[code]** The X whip's art comes from the weapon row (`8246CA28`, §12j). The
chain's art comes from the module: Julius's ctrl entry 152 with r5 != 0 (rva 0x11298) answers rva 0x20B0
`data/opd/weapon/wp/p_wpa9.opd` and stores *r4 = 0 (`li r11,0` at rva 0x112D4). Only `82464FE8` asks for it
(`824481B0` with r4 = 1, the only such caller). It runs **once per player**, when the player is set up (`82445D78` ->
`82464070`), for the two whip components that `82464070` makes for ctrl+528 bits 0x40 (408 bytes, vtable
0x821E9408) and 0x200 (88 bytes, vtable 0x821E95C8). With *r4 = 0, `824481B0` reads the path from the base data and
puts no package device in front.

**Built:**
- **The patch kind `weapon_art`** in `template.py`. Fields: `rva`, `stock`, `room`, `value` (a path with
  `{sprite}`), `drive` {rva, stock, new}, `needs` {anims, frames}, `used_by`.
  - With the build value `package_weapon_art` (a sprite id), the path names `p_wp<id>.opd` and the drive word
    stores 1. The exe then puts the package's device in front, as it does for the body sprite.
  - Without the value, both stay stock.
  - The check takes fingerprints with the drive word at stock, and a template may have at most one `weapon_art`
    patch.
- **The value comes from `playerhost.package_weapon_art(t, folder, seat)`:**
  - it reads the seat's sprite word in the first row of the package's one weapon table (+0x54 + 4 x (seat - 1)) and
    takes its lowest byte other than 0xFF;
  - it only accepts the result when the package carries that `p_wpXX.opd` with at least `needs` animations and frames.
  - Julius's `needs` are {9, 2}. The components draw p_wpa9's 9 clips by index, and its frames 0/1 are the chain
    links, as Dana's notes on Rusty also say. A plain one-clip whip opd therefore keeps the stock path, and so does
    any art the build can't read.
  - `host_values(t, folder, seat)` passes the value to the build. It is part of the host's cache key, so a changed
    art rebuilds the host.
- **`julius.json` patch `whip_art`:** `0x20B0`, room 30, drive `39600000` -> `39600001`. A Julius host with the
  template's own whip also gets the value (its package carries the copied `p_wpa9.opd`), which loads the same art from
  the package. Stock Julius (seat 4) and every other seat are not touched: only a host seat's clone is patched.
- No proxy change. Tests: `tools/charhost/test_julius.py` (`weapon_art`, `package_art`, a real seat-13 clone with
  0xE0).
- **Owed (game):** a Julius host with its own whip shows its own art on the whip hold and the Magnes swing; a stock
  Julius in the same game still shows his chain.

### 12l. A Shanoa host's opened base Confodere has no art (2026-12-06, Opus; found by the Character Viewer; built the same day)

- **Built 2026-12-06 (Proxy follow-ups session, Opus):** the plan below as written. `recipes.py` table-bits `"skip"`
  (1-64 distinct row positions; a skipped row must exist and match, else refused as another table version);
  `template.py` checks it on a `bits` entry; `equipment.bits_overlays` passes it on; `charviewer.custom_weapons` leaves
  skipped rows out of the opened list; `shanoa.json` base weaponset `"skip": [15]`, `"rows": 3`. Tests: test_recipes
  (skip), test_equipment `test_shanoa_skip` (the game's table: rows 121, 133, 134 opened, 15 closed, its sprite slot
  untouched), test_charviewer (the viewer's opened rows). The test mod `charhost-shanoa13` rebuilt. Game check owed:
  `work/charviewer_1206/CHECKLIST.md` case 11.

- **The gap.** Shanoa's template opens her base `weaponset.dat` rows for the seat (`bits` with `"sprites": true`):
  rows 15 (Confodere), 121, 133 and 134 [data]. Only row 15 has sprites: Shanoa's slot holds 0xFFFFFF0B, which the
  `copy` puts in the seat's slot [data]. A host seat is not id 2 or 6, so `8246CA28` asks for `wp/p_wp0b.opd` [code].
  A base row lies in no DLC table's index range (`8246D800`), so that path is the base game's (§12j) [code]. The base
  game has only `p_rap0b.opd` (Shanoa's own name for it), not `p_wp0b.opd` [data]. The package's `host-weapon-art`
  copy `p_wp0b.opd` is not looked at for a base row: it serves only the package's own row (151 in the test mod).
  Her DLC 4 rows (137, 138) have no sprites [data], and Alucard's template opens no weapon table, so this is the only
  such row. So it is a packaging bug, not only a viewer one. What the game does with a missing weapon .opd (nothing
  drawn, a stall or a crash) is not known [guess]. With the `own_weapon` patches the seat's Confodere code also
  follows the package row, so base 15 on the seat matches none of those compares and takes the generic pair (73 with
  X, 79 with Y, as for any glyph without its own case) [code: the patch rvas, SHANOA_TEMPLATE_RE.md].
- **Plan (not built; it changes a recipe kind).** `table-bits` gains an optional `"skip": [row, ...]`: rows left alone
  even when the mask matches, and not counted in `expect_rows`. The template's `bits` entry carries it (shanoa.json's
  base weaponset: `"skip": [15]`, rows 3), `template._check` checks it, and `equipment.bits_overlays` passes it on.
  The seat keeps its Confodere through the package's own row (the def's weapon and equip_1). Rebuild the Shanoa test
  mods, then run `test_charhost*` / `test_recipes`. Not chosen: a copy of 0xFFFFFFFF (an invisible Confodere you can
  still equip), or carrying a base-path `p_wp0b.opd` (the loader never adds files to the install).
- **Owed (game), once built or as a check of the gap now:** a Shanoa host equips the base Confodere (15). Before the
  fix: note what happens (no art, stall or crash). After the fix: the seat can't equip it, and its own row 151 swings
  with `p_wp0b.opd`. Listed in `work/charviewer_1206/CHECKLIST.md` case 11.

## 13. Changes other files need (owners decide; not edited here)

- `BEHAVIOUR_API_SPEC.md`: §5 above as v0.23 (H0); §10 and v0.3 D are replaced by it.
- `CHARACTER_SLOTS_DESIGN.md` §4 and §8 S10: point here.
- `HODMOD_REFERENCE_FOR_AI.md` §9.1 and §12: a user mod may seat a markup character on a host (H4).
- `ITEM_SLOTS_SPEC.md` §10c: package recipes taking item references (for the def-clone's start items).
- `NATIVE_MODS_PLAN.md` kind A: the module is the built-in host (CS-4).
