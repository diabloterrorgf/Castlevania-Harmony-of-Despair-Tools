# Simon template RE (character host H1, R1-R8), 2026-11-30

**Status:** R1-R8 answered from code for `dllSimon` (v0.6.0, Wrexxial). No game run. Every owed runtime check is in
§10. Soma (the second template) is not covered here. H2's template data should be built from §2-§4 (rvas) and §9.

Sources and method:
- Code: `recomps/wrexxial/HarmonyRecomp/generated/dllsimon/harmonyrecomp_recomp.0.cpp` (752 functions) and the
  exe's `generated/default/` (ranges 0x82440000-0x82490000 and 0x82470000-0x82480000 extracted, plus a whole-exe scan
  for ctrl state reads and setState calls, §5.3).
- Data: the flat image of `assets/dlc/2DFBA4...58/data/player/dllSimon.dll`, unpacked with `tools/bin/hodxex.exe`
  (0x80000 bytes; offset = address − 0x835A0000 = rva). `player_simon.def` (164 bytes) from the same folder.
- Cross-checked with Dana's Nathan overrides (`behaviour_api/INVENTORY_NATHAN.md` §1a, addresses − 0x120000) and the
  shared-layout facts in `CHARLOTTE_DIVE_KICK.md` / `DLC_99_AND_HODPATCH.md` §8.
- Tags: **[code]** read in the code; **[data]** read in the image or files; **[game]** seen in a game earlier (cited);
  **[inferred]** a reading that is not proven. Names of states are [inferred] unless the code makes them plain.

Terms: **ctrl** = the module's player object (Simon's: 844 bytes, made by the factory). **entity** = the exe's player
object; entity+2340 (0x924) holds the ctrl pointer. **body** = the object at ctrl+88 (stats and velocity; Dana's
"stats"). **state object** = the per-state object at ctrl+92+4·id. All rvas are from the image base 0x835A0000, so
they hold for every rebased clone.

## 1. Answers in short

| R | Answer |
|---|---|
| R1 | Simon's ctrl vtable is at rva 0x28E8 (288 entries) and overrides 21 entries of a base player vtable at rva 0x2DE8 (§2). Id function `li r3,10` (entries 143/144, rva 0x11150). The update is entry 3 → base update rva 0x11FC8. Motion-table copy entry 153 (rva 0x111B8, 268 × 8 bytes from rva 0x1DD0). Martial query 268, bank path 274, voice 276, sprite path 152. ctrl +572 state, +576 previous, +580 next, +588 next arg, +604 attack request, +608 attack kind, +556 control type (= entity+2352, 1 = local). A player's id = its ctrl's entry 144, for every player. |
| R2 | The stage body sprite path, the voice bank names and the damage voice cue are **module** strings (patchable, sizes in §3). Text ids, start items, id and module name are **def** fields. Movement constants are **module** data. The def's model field (`simon/p_simon`) has no traced reader (§3.2). |
| R3 | A table of 54 state-object pointers (ctrl+92, ids 0-53), dispatched by a virtual call: enter once, then update every frame. Ids 1-37 and 53 exist; **38-52 are empty** and the exe never tests them. setState ignores ids ≤ 0 and ≥ 54. A normal state change does **not** call the old state's exit. Several states share enter/update/exit functions (§4.3). Recommended slots: 37 + 38-52 = **16** (§4.4). |
| R4 | The exe starts Simon's specials, not the module: `82450860` (weapon buttons 0x20/0x40, 0x100 only with ctrl flag 512) and `82450C88` (subweapon button 0x80 + direction) call ctrl entry 112 (attack request). Kind 0 = whip (state 23-25, motion 187), kinds 2-5 = subweapon throw (motion 239). Turn-off without side effects: suppress the input bits before the exe reads them (§6). |
| R5 | Walk vx = ±(body+392 + body+388) × 0.01 + 1.0) × body+316 (base 90.0); jump vy = state-11 object +28 (−290.0); body+348 = ctrl+708 (313.6) at jump start; air jump = one flag ctrl+598 (double jump, state 12) with ctrl+724 ≠ 0 lifting the limit. All are per-player memory, so per-player writes are safe (§7). |
| R6 | Yes for the body: the exe builds the player's boxes from the current frame of the character's art (box 0 hurt, box 1 attack). The whip's boxes come from the weapon art's clip, not the body art (§8). |
| R7 | The exe writes a hurt kind (1-13) into ctrl+692 through entry 133. Each state update first calls `TryHurt` (rva 0x1C760), which maps the kind to state 26/27/28/29/30 through a 13-byte table at rva 0x2898 (patchable data), or to 31 (death) when body+308 is set (§9). |
| R8 | The exe calls the module update (ctrl entry 3) for every player from the entity update `82447D40`, with no local check. Input-driven changes inside the states are gated by ctrl+556 == 1, so a remote copy runs its current state's update but takes its state changes from PAMA (record +28: facing, 8-bit state id, 8-bit arg → setState). §10 owes a check that remote entities run `82447D40`. |

## 2. R1: the template map

### 2.1 Objects and construction

- **Factory** rva 0x10000 (`sub_835B0000`): stores the allocator and free functions it is given (r3, r4) at
  rva 0x31330 / 0x31334, allocates 844 bytes, calls the base constructor rva 0x11948, then sets the vtable to
  rva 0x28E8. **[code]** (Dana's override 836D0000 = the same function; Nathan's 8192-byte object.)
- **Base constructor** rva 0x11948: sets the base vtable rva 0x2DE8 and clears the ctrl fields; initial state +572 = 1,
  +576 = 1, +604 = +608 = 6 ("no attack"). **[code]**
- **Init** (entry 1, rva 0x100F8, Dana's "level/life init"): calls the base init rva 0x11C58, then for each state id
  frees the old object (rva 0x11230, through the free function) and allocates a new one (20-56 bytes through the
  allocator), runs the state-object constructor rva 0x1C6F8 and sets its vtable. At the end: ctrl+344 = 9,
  ctrl+348 = 0, ctrl+528 |= 1, ctrl+332/336 = the addresses rva 0x2644 / 0x2648 (parameter block + 2416 / + 2420), body+316 = 90.0,
  body+44 = 1.0. **[code]** The exe calls entry 1 only from the player creation `82445D78`. **[code]**
- **Teardown** (entry 5, rva 0x11100): the base teardown rva 0x12148, then frees all 54 state slots
  (rva 0x11230 for ids 0-53). **[code]**

### 2.2 Simon's vtable (rva 0x28E8) against the base (rva 0x2DE8)

Both tables have 288 entries (the state-object vtables follow at rva 0x2D68). Simon changes these 21 entries **[data]**;
every other entry is the base's (unused base entries are the pure-virtual stub rva 0x1E7F8):

| # | +off | Simon (rva) | Role | How found |
|---|---|---|---|---|
| 0 | 0x000 | 0x100D8 | delete (calls entry 282 with 1) | [code] |
| 1 | 0x004 | 0x100F8 | init: makes the state objects (§2.1) | [code]; Dana's 836D00F8 |
| 3 | 0x00C | 0x110F8 | update: `b` base update rva 0x11FC8 | [code]; Dana's 836D1FC8 hooks the base update |
| 5 | 0x014 | 0x11100 | teardown | [code] |
| 95 | 0x17C | 0x11320 | `r4 == 25` (a state-25 query; exe `82451CB0`) | [code] |
| 143, 144 | 0x23C, 0x240 | 0x11150 | character id `li r3,10; blr` | [code]; `playermodule.ID_VTABLE_RVA` |
| 145, 146 | 0x244, 0x248 | 0x19DA0 | return 0 | [code] |
| 147 | 0x24C | 0x18F98 | return 1 (read by entry 152) | [code] |
| 151 | 0x25C | 0x111A8 | writes 1.0 to *r4 | [code] |
| 152 | 0x260 | 0x11160 | **sprite path**: *r4 = entry 147, returns rva 0x1CA4 `data/opd/player/simon/p_simon.opd` | [code]; exe `824481B0`, `82448330` |
| 153 | 0x264 | 0x111B8 | **motion table copy**: 268 × 8 bytes from rva 0x1DD0 to r4 (entity+116) | [code]; exe `82445D78`; Dana's 836D11B8 |
| 154 | 0x268 | 0x11208 | r4 0 → 15, 1 → 7, else 0 (exe `8244A1C0`; role not traced) | [code] |
| 164 | 0x290 | 0x112A8 | four floats out (colour or box; role not traced) | [code] |
| 235 | 0x3AC | 0x11158 | return 3 (base 1; exe `8244D4E8`) | [code] |
| 261 | 0x414 | 0x11330 | `r5 == 17 && ctrl+308 == 1` | [code] |
| 274 | 0x448 | 0x11358 | **bank path**: r4 ≠ 0 → rva 0x1C8C `\data\sound\VXJ_CIMON`, else rva 0x1C74 `\data\sound\VX_CIMON` | [code]; exe `824537B8`; Dana's 836D1358 |
| 275 | 0x44C | 0x19DA0 | return 0 | [code] |
| 276 | 0x450 | 0x11378 | **voice cue by index** 0-113 from the table at rva 0x2650 (only 6-11 are set: rva 0x1C68 `VX_CIM_DAM`) | [code], [data]; exe `82453960`; Dana's 836D1378 |
| 284 | 0x470 | 0x111F0 | address of stock motion-table entry r4 (rva 0x1DD0 + 8·r4) | [code] |

Base entries the host uses (same in Simon's table) **[code]**:

| # | +off | rva | Role |
|---|---|---|---|
| 2 | 0x008 | 0x11E48 | calls the current state's exit (one of the few exit paths, §4.2) |
| 6 | 0x018 | 0x12268 | ctrl+556 = r4 (control type; exe `82479998`, `8247B9D0` pass entity+2352) |
| 86 | 0x158 | 0x14690 | **setState(id, arg)**: ignores id ≤ 0 or ≥ 54, else ctrl+580 = id, +588 = arg. Exe callers `82449328` (32), `82453680` (8), `824626F0` (PAMA: 1, 31, received id), `82463EF8` (1 or 8) |
| 98 | 0x188 | 0x12DE0 | exit the current state if entered (exe `824476B8`) |
| 112 | 0x1C0 | 0x12EE8 | **attack request** (§6) |
| 133 | 0x214 | 0x13110 | ctrl+692 = r4 (hurt kind, §9); skipped while +696 is set unless state is 32 |
| 240 / 241 / 242 | 0x3C0 / 0x3C4 / 0x3C8 | 0x13F98 / 0x13FA0 / 0x13FA8 | return ctrl+572 (state) / +580 (next) / +576 (previous) |
| 243 / 244 | 0x3CC / 0x3D0 | 0x13FB0 / 0x13FB8 | return ctrl+612 / +608 (attack kind) |
| 250 | 0x3E8 | 0x14200 | "attack busy": ctrl+597, or ctrl+484 > 0, or +608 in 2..5 |
| 264 / 265 | 0x420 / 0x424 | 0x14668 / 0x14670 | return ctrl+528 / test ctrl+528 & r4 (capability flags; Simon: 1) |
| 268 | 0x430 | 0x14638 | **martial query**: *r6 = ctrl+348 ? table[r4] : −1, *r5 = ctrl+344 (Simon: −1, 9) |
| 271 | 0x43C | 0x14688 | returns the input object (+0 held, +4 pressed) |

### 2.3 The ctrl fields the host needs

| ctrl+ | What | How found |
|---|---|---|
| 88 | body pointer (stats, velocity) | [code] state objects copy it to +8 |
| 92 + 4·id | state object of id 0-53 | [code] update and init |
| 308 | air/ground mode (2 air, 3 kick; 0/1 ground) | [code]; CHARLOTTE §1.3 |
| 528 | capability flags (Simon 1; exe asks 128 in `8244FFF8`, 512 in `82450860`) | [code] |
| 556 | control type (= entity+2352, 1 local) | [code] §2.2 entry 6 |
| 560 | "entered" byte (0 → the update calls enter first) | [code] |
| 564 / 568 | dt / time in state | [code] |
| 572 / 576 / 580 / 588 | state / previous / next / next arg | [code] |
| 592 | facing | [code] walk, turn |
| 597, 484 | attack locks (busy byte, lock timer) | [code] entry 250 |
| 598 | air jump used (v0.19 `air_jumps_used` ctrl+0x256) | [code] |
| 604 / 608 / 612 | attack request (6 none) / current kind / attack phase | [code] |
| 504 + 4·k | cooldown per attack kind k (0-5), counted down each frame | [code] base update |
| 640 | attack counter (+1 per accepted request) | [code] |
| 692 / 696 / 700 | hurt kind / hurt lock / hurt timer (entry 135 returns +700) | [code] |
| 708 | jump-start value copied to body+348 (313.6) | [code] |
| 724 | air-jump limit off when ≠ 0 (exe entry 0x2EA8 writes it) | [code] |

Entity fields used here: +116 motion table copy, +2340 ctrl, +2352 control type (1 local), +2364/+2372 replay or
AI input (used instead of the input object when +2364 ≠ 0), +2476 last attack kind. **[code]**

## 3. R2: def or module

### 3.1 The table

| Item | Read from | Where | Room for a per-seat name | Tag |
|---|---|---|---|---|
| Stage body sprite | module | rva 0x1CA4 `data/opd/player/simon/p_simon.opd` (33 chars), returned by entry 152 | 43 chars + NUL (next data at rva 0x1CD0). `data/opd/player/chost13/p_body.opd` = 34 fits | [code]; Nathan's patched path shows his body [game, NATHAN_PORT D11] |
| Voice bank (en) | module | rva 0x1C74 `\data\sound\VX_CIMON` (20) | 23 chars + NUL. `\data\sound\VX_CH13` = 19 fits | [code] |
| Voice bank (ja) | module | rva 0x1C8C `\data\sound\VXJ_CIMON` (21) | 23 chars + NUL. `\data\sound\VXJ_CH13` = 20 fits | [code] |
| Damage voice cue | module | rva 0x1C68 `VX_CIM_DAM` (10), voice indexes 6-11 | 11 chars + NUL. `VX_CH13_DAM` = 11 fits exactly | [code], [data] |
| Other voices | module table rva 0x2650: indexes 0-5 and 12-113 are null (no cue) | — | — | [data] |
| Motion → animation table | module rva 0x1DD0, 268 × 8 bytes, copied per player (entity+116) | patch in data, or written at run time (spec v0.21 `motions`) | — | [code] |
| Movement constants | module parameter block rva 0x1CD4 (§7.1) | — | — | [code] |
| Id | both: module `li r3,10` (entries 143/144), def +0x04 = 10. They must agree (`playermodule.py`) | — | — | [code] |
| Module name | def +0x6C `Simon` → `dllSimon.dll` | — | — | [game, Nathan's `Test12`] |
| Text ids (name, title, bio) | def +0x08 / +0x0C / +0x10 = 0x3C06/07/08 << 16 (package 15) | — | — | [data]; Nathan moved them [game] |
| HP / MP, stat bytes | def +0x20: 0x012C, 0x0064 (300, 100); +0x26.. 07 07 05 04 04 | — | — | [data]; meaning [inferred] |
| Start items, collection | def +0x54..+0x60 (0x614, 0x610, 0x612, 0x611), list at +0x8C (mode 2, 5 ids 0x60F-0x614) | — | — | [data]; Nathan's def-clone sets +0x60 and +0x8C [game] |
| Model folder | def +0x7C `simon/p_simon` (13 chars, field 16 bytes) | — | — | [data]; reader not traced, §3.2 |

(Def offsets are file offsets: the file is a u32 count, then 160-byte records; `CHARACTER_SLOTS_DESIGN` uses the same
numbering, id at +0x04.)

### 3.2 Open in R2

- **The def's model folder** (+0x7C). Nathan's def kept `simon/p_simon` while his stage body came from the module
  string [game], so the stage body does not use it. Its reader (menus, the lobby or online) was not traced.
  **Recommendation (decided here):** the def-clone sets it to the per-seat folder `chost13/p_body` (14 chars, fits),
  so whichever reader it has finds the mod's art. Owed check C2 (§10).
- **The voice cue names beyond `VX_CIM_DAM`**: the table has no other names, so Simon's module plays no other voice
  by index. Other voices the game plays for Simon, if any, are not in the module (not traced in the exe).

## 4. R3: states

### 4.1 Dispatch

- The base update (rva 0x11FC8) every frame: counts down ctrl+484 and the six cooldowns; if ctrl+580 ≠ 0 it calls
  the internal state change rva 0x146B0 and clears +580; then `obj = ctrl[92 + 4·state]`; if obj is not null: if
  +560 == 0 → obj.vt[0] (enter) and +560 = 1; then obj.vt[1] (update). Then +604 = 6 (the request is used only this
  frame), body.vt[3](dt) (physics), and ctrl entry 163. **[code]**
- The internal change rva 0x146B0 (ids 1-53 only): +576 = old, +572 = new, +560 = 0, and resets the per-state
  timers and flags (+568, +488, +492, +700, +796, +599, +637, +45, +696, +644 = 6, +648; +44 unless the new id is 32).
  **It does not call the old state's exit.** **[code]**
- **Count: 54** (ids 0-53). setState (entry 86) and the internal change both reject id ≤ 0 or ≥ 54 with no write;
  the PAMA state field is 8 bits but goes through entry 86, so a bad id is dropped. An id inside 1-53 with a null
  object stays in that state with nothing running (no enter, no update; physics and attack requests still run, and
  requests are refused because the null state cannot accept them, entry 112). **[code]**

### 4.2 The state object

20 bytes or more: +0 vtable, +4 ctrl, +8 body, +12 input object, +16 float (some states are bigger, e.g. the jump's
52 bytes with its constants). Its vtable has five entries **[code]**:

| vt | Role |
|---|---|
| 0 | enter (once, from the update) |
| 1 | update (every frame) |
| 2 | exit. Called only from: `TryHurt` (rva 0x1C760) before a hurt/death change, ctrl entries 2 and 98 (the exe's `824476B8`), and rva 0x17E90, 0x19750, 0x1D098. Not on a normal change |
| 3 | accepts an attack request (rva 0x18F98 = 1, 0x19DA0 = 0) |
| 4 | reset the attack fields (rva 0x1CB18: +608 = 6, +612 = 3, +604 = 6; rva 0x1BF70 for 23-25) |

### 4.3 The states

`acc` = vt[3]. `exe` = the exe tests or sets this id by number (§5.3). Motion = the motion id the enter writes to
ctrl+584. Names are [inferred] from inputs, motions and the shared layout.

| Id | Enter / update / exit (rva) | acc | Motion | Reached from | Name [inferred] | exe |
|---|---|---|---|---|---|---|
| 1 | 0x16618 / 0x16760 / 0x16920 | 1 | 2 | default, many | stand | sets |
| 2 | 0x16DA0 / 0x16E28 / 0x16FE8* | 1 | 9 | stand + L/R | walk | tests |
| 3 | 0x17018 / 0x170A0 / 0x203E8* | 1 | 12 | | | tests |
| 4 | 0x171C0 / 0x17260 / 0x17968* | 1 | 13 | walk | | tests |
| 5 | 0x169D8 / 0x16AA0 / 0x16BC8 | 1 | 17 | stand, other facing | turn | tests |
| 6 | 0x18710 / 0x18848 / 0x18A90 | 1 | 42 | pressed 0x200 (`TryBackdash` rva 0x1D018) | backdash | tests |
| 7 | 0x17378 / 0x17400 / 0x17548 | 1 | 20 | held Down (rva 0x1CE00) | crouch | — |
| 8 | 0x17578 / 0x176A8 / 0x177D0 | 1 | 21 | exe `82453680`, `82463EF8` | | sets, tests |
| 9 | 0x17888 / 0x17950 / 0x17968* | 1 | 22 | crouch | stand up | — |
| 10 | 0x18AE0 / 0x18C38 / 0x18D90 | 0 | 24 | 19, 20 | | tests |
| 11 | 0x19130 / 0x19280 / 0x19750* | 1 | 28/31 | pressed 0x10 (rva 0x1CD98) | jump | — |
| 12 | 0x19550 / 0x19628 / 0x19750* | 1 | 32 | `TryDoubleJump` rva 0x1CFB8 | double jump | — |
| 13 | 0x193D8 / 0x193F0 / 0x19750* | 1 | | 12 | | — |
| 14 | 0x19778 / 0x197C0 / 0x19750* | 1 | | 11 | | — |
| 15 | 0x17BF8 / 0x17C50 / 0x17E90* | 1 | | no floor (rva 0x1C8B0, 0x1D558) | fall | — |
| 16 | 0x17DB0 / 0x17E00 / 0x17E90* | 1 | | | | — |
| 17, 18 | 0x18018, 0x18178 / 0x180D8* / 0x17968* | 1 | 35, 37 | | landing | tests |
| 19, 20 | 0x18238, 0x184F0 / 0x18350, 0x18608 / 0x18468* | 1, 0 | 38, 39 | fall, 22 | | tests |
| 21 | 0x16F38 / 0x16FE0 / 0x16FE8* | 1 | 11 | | | tests |
| 22 | 0x198A8 / 0x19AC0 / 0x203E8* | 0 | 45/46 | `TryJumpKick` rva 0x1CF00 (after a double jump, held Down, entry 150 = 1) | jump kick | — |
| 23 | 0x113A8 / 0x11468 / 0x11488 | 1 | 187 whip, 239 subweapon | stand / walk with +604 ≠ 6 | attack (ground) | tests |
| 24 | 0x11490 / 0x115D0 / 0x115E8 | 1 | | crouch attack, held Down (rva 0x1D3F0) | attack (crouch) | — |
| 25 | 0x115F0 / 0x116A8 / 0x116C0 | 1 | | air | attack (air) | — |
| 26-29 | 0x19DA8, 0x19F40, 0x1A0C8, 0x1A218 / 0x19ED8, 0x1A060, 0x1A188, 0x1A2E0 / 0x203E8* | 0 | 54, 55, 56, 253 | `TryHurt` (§9) | hurt reactions | 26, 28 tested |
| 30 | 0x1A380 / 0x1A4F0 / 0x203E8* | 0 | 65 | `TryHurt` (kinds 11-12 while +700 > 0) | hurt (launch) | tests |
| 31 | 0x1A888 / 0x1AB40 / 0x1ABE0 | 0 | 70 | `TryHurt` with body+308 set; PAMA | death | sets, tests |
| 32 | 0x1AC28 / 0x1AD28 / 0x203E8* | 0 | 252 | exe `82449328` | revive or petrify [inferred] | sets, tests |
| 33 | 0x1AF10 / 0x1AFB8 / 0x203E8* | 1 | 6 | held Up (rva 0x1D360) | door / up | tests |
| 34, 35, 36 | 0x1B078, 0x1B2C8, 0x1B390 / 0x1B1B0, 0x1B2F0, 0x1B550 / 0x203E8*, 0x203E8*, 0x1B890 | 0 | 236, —, 237 | rva 0x1D728 | a three-part action | tests |
| 37 | 0x116C8 / 0x117A8 / 0x118B8 | 0 | 187 | (none found in Simon's code) | spare special; Nathan's Tackle **[game]** | tests only with id 4 |
| 38-52 | **empty** (no object) | | | | | — |
| 53 | 0x1BA78 / 0x1BB58 / 0x1BCD8 | 0 | 73 | pressed 0x20 or 0x40 with entry 42 (rva 0x1D4D8) | | — |

`*` = shared function. **Shared enter/update/exit [code]:** exit 0x16FE8 (2, 21); exit 0x203E8 = `blr` (3, 22,
26-30, 32-35); exit 0x17968 (4, 9, 17, 18); exit 0x19750 (11-14); exit 0x17E90 (15, 16); exit 0x18468 (19, 20);
update 0x180D8 (17, 18). Every enter is unique. State 37's three functions are used by state 37 only (their only data
reference is its vtable at rva 0x2DB0). **[data]**

### 4.4 Script-state slots (recommendation, decided here)

- **K = 16: ids 37 and 38-52.** Reasons: the exe never tests 38-52 and tests 37 only when the character id is 4
  (`82447D40`), never true for a seat 12-15 host **[code]**; nothing in Simon's own code enters 37 or 38-52 **[code]**;
  setState accepts all of them; Nathan already runs a script-like state on 37 **[game]**.
- **How:** `state_replace` replaces state 37's three functions (rva 0x116C8 / 0x117A8 / 0x118B8) in the seat's clone;
  the replacement reads ctrl+572 to pick the script state. For 38-52 the engine gives each slot its own state object
  right after entry 1 (init) returns in `82445D78`: allocate through the clone's own allocator (the pointer stored
  at rva 0x31330, the same one init uses, so teardown entry 5 frees it through rva 0x31334), ≥ 28 bytes (state 37's
  own size: its enter writes +20 and +24), fields
  +4 ctrl, +8 ctrl+88, +12 the input object (entry 271), +16 0.0, and vtable = state 37's (rva 0x2DB0: acc 0, reset
  rva 0x1CB18). Init is called once per player, but the engine still allocates only into a null slot.
- **Exit is the engine's job.** A normal change never calls exit (§4.1), so the engine runs a script state's `exit`
  when it sees ctrl+572 leave the slot (in its after-update), and the replaced vt[2] only when the game itself calls
  it (hurt, death, entry 98).
- **Script states refuse native attacks** (acc 0). A script that wants the whip swing sets a native state (23).
- **Rejected:** reusing native states 7, 9, 13-16, 24, 25, 53 (also untested by the exe): their functions are shared
  (exit 0x19750, 0x17E90) or the character needs them (crouch, fall, attacks).

## 5. Facts behind R3/R8 from the exe

### 5.1 The entity update `82447D40`

Calls ctrl entry 163 (state of something, 2 or 3 checked), then ctrl entry 3 (the module update) with no local or
remote test, then compares the state with 23, 6, 37 (with id 4), 26/28/36, 28 (previous), 19 (next) to start hit
effects through `8244D438` and others. **[code]** Its callers were not traced (§10 C1).

### 5.2 PAMA (`824626F0`)

The record's word +28: bit 31 → facing (ctrl entry 15), bits 30-23 → state id, bits 22-15 → arg. With position
(entry 14) applied, if the received id ≠ the current state the receiver calls setState(id, arg) (entry 86); for ids
outside 26-28 it also clears the hurt kind (entry 133 with 0). The record +4 is written into the hurt kind (entry 133)
in another record path. **[code]**

### 5.3 Whole-exe scan (ctrl through entity+2340; state, next and previous reads compared with a constant; setState)

Ids the exe knows by number: 1, 2, 3, 4, 5, 6, 8, 10, 17, 18, 19, 20, 21, 23, 26, 28, 30, 31, 32, 33, 34, 35, 36, 37
(id 4 only). Sets: 1, 8, 31, 32 and PAMA's received id. Functions: `82447D40`, `82449328`, `82449450`, `8244A450`,
`8244DCA0`, `8244E268`, `8244F410`, `82453680`, `82458D18`, `824626F0`, `82463EF8`, `82466710`. **[code]** The scan
sees calls through the entity's ctrl pointer only; a direct read of ctrl+572 by the exe, or a ctrl pointer kept
elsewhere, would be missed **[limit]**.

## 6. R4: native specials and how to turn them off

### 6.1 The path

1. **Local input** (exe, only for the local player: `8244FFF8` runs `824501D0` when entity+2352 == 1) **[code]**:
   - `82450860`: for each pressed button in {0x20 → kind 0 / equipment slot 0, 0x40 → kind 1 / slot 1, and 0x100 →
     kind 0 / slot 0 only when ctrl+528 & 512} it finds the equipped item (entity+2504), checks it, and calls
     **ctrl entry 112 (attack request)**. On success entity+2476 = kind. **[code]** (Simon's ctrl+528 is 1, so the
     0x100 entry is off.)
   - `82450C88`: pressed **0x80** with the held direction picks a subweapon variant, checks the heart cost
     (`823CA298` against ctrl entry 36) and calls entry 112. **[code]**
2. **Entry 112** (rva 0x12EE8): refuses when +604 ≠ 6, when entry 250 says busy, when cooldown +504+4·kind > 0,
   when entry 283 refuses, or when the current (and the next) state's acc is 0. Else +604 = kind, +612 = 0,
   +640 += 1 and the parameters into +312..+328. **[code]**
3. **The states** see +604 ≠ 6 (stand, walk, turn, backdash, crouch …) → setState 23 / 24 / 25 with +608 = kind.
   State 23's enter: kind 0 → motion 187 (the whip swing; Dana's swing start rva 0x1BEF8 is vt[5] of 23-25); kinds 2-5
   → the subweapon throw (rva 0x1CCA0, motion 239); kind 1 → motion 0. **[code]** Kind 1's item meaning [inferred].

Other native button uses inside the module's states (all gated by ctrl+556 == 1) **[code]**: pressed 0x10 jump
(rva 0x1CD98), pressed 0x200 backdash (rva 0x1D018), pressed 0x20 or 0x40 → state 53 (rva 0x1D4D8), held Down crouch
(rva 0x1CE00) and jump kick (rva 0x1CF00), held Up → 33 (rva 0x1D360), held L/R walk.

### 6.2 `native_off` groups for the template (recommendation)

| Group | Off by | Side effects |
|---|---|---|
| `subweapon` | input suppress of pressed **0x80** for the seat's player before the exe's input step | none in the module: no request is made [code] |
| `weapon_y` | suppress pressed **0x40** | none [code] |
| `whip` | suppress pressed **0x20** (the character then has no native attack) | none [code] |
| `action_53` | state 53 is entered on pressed 0x20 or 0x40 when ctrl entry 42 agrees (rva 0x1D4D8), so the two suppresses above also stop it. To keep the buttons but drop 53, `state_replace` its unique functions with no-ops | state 53 then does nothing |

A `slot` answer on entry 112 would also stop them, but it stops every attack kind at once, so the input route is the
primary one. The suppress must act before `824501D0` reads the input object (entry 271) **[code]**; where the
engine's `hod.input.suppress` acts in that order is H5's to confirm.

## 7. R5: movement fields

### 7.1 The parameter block (rva 0x1CD4, floats) **[data]**

Selected: +48/+56 24.0, +64 78.4, +84 260.0, +88 450.0, +100 −300.0 (Soma's kick values, CHARLOTTE §2), +132 630.0,
+184 627.2, +196 480.0, +200 313.6, +220 **90.0** (walk base), +224 580.0, +248 1.0. The jump state's object takes
+20 0.45, +24 0.05, **+28 −290.0** (rva 0x1D48), +32 −8.0, +36 −203.0, +40 −50.0, +44 630.0 at its constructor
rva 0x18E30. **[code]**

### 7.2 Readers

| Field | Read where | Per player? | Tag |
|---|---|---|---|
| Walk speed: body+336 (vx) = ±((body+392 + body+388) × 0.01 + 1.0) × body+316 | rva 0x1C9A0 (walk), and state 15's update rva 0x17C50 reads the same boots fields (Dana's speed scope) | yes: body is per player; body+316 is set by init (90.0) | [code] |
| Jump: body+340 (vy) = jump object +28 (−290.0); body+348 = ctrl+708 (313.6, from the constructor) | jump enter rva 0x19130 | yes: the jump object and ctrl are per player | [code]; 313.6 as gravity [inferred] |
| Air jumps: one, flag ctrl+598; ctrl+724 ≠ 0 lifts the limit | `TryDoubleJump` rva 0x1CFB8, `TryJumpKick` rva 0x1CF00 | yes | [code] |
| Gravity and terrain | body.vt[3](dt) from the base update; inside the exe's body code | — | [code] call; contents not traced |

**Safety:** all of these are fields of per-player objects, not module globals, so a write for one player reaches
that player only. Writes belong in the owner's update (before the module update for speed: the walk reads them every
frame; on jump enter for vy). The parameter block is module data and per seat (each seat has its own clone), but a
write there changes every later read, so the catalogue should prefer the per-player fields. **[code]**

Catalogue proposal (`host:simon`, owner-writable, range-checked): `walk_scale` = body+316 (default 90.0),
`jump_vy` = jump state object +28 (default −290.0), `jump_g` = ctrl+708 (default 313.6), `air_jump_free` = ctrl+724
(byte). The air-jump **count** is a flag in this template (1 air jump); more than one needs a script (reset +598 in
the after-update).

## 8. R6: boxes

- **Body:** the exe builds the player's boxes every frame in `8244A450`: box 0 of the current frame of the body art is
  the hurtbox (attribute 0x8), box 1 the attack box; while ctrl+608 ≥ 2 box 1 is a body attack. **[code,
  CHARLOTTE §1.4]** The frame comes from the motion table (entity+116) and the art named by entry 152, so **new body
  art brings its own boxes.** Simon's whip (kind 0, +608 = 0) does not make box 1 a body attack. **[code]**
- **Whip:** its hit boxes are clips of the weapon's own art (`data/opd/weapon/wp/p_wpaa-ac.opd` + `c_wpa*.col`), picked
  by the clip index the exe passes to `823D31C8` / `823D4098` (Dana's WeaponClip remaps it) **[game, Nathan]**. A host
  character that keeps the native whip keeps Simon's whip boxes; one that strikes from script uses `hod.strike`.

## 9. R7: hurt reaction

- **Kind in:** the exe writes a hurt kind into ctrl+692 through entry 133: the incoming-damage handler `8244BF10`
  (from the hit data), `8244B018` (13), `8244DCA0` (11 or 12, by direction), PAMA. **[code]**
- **Chosen in the module:** every state's update first calls `TryHurt` rva **0x1C760** (also listed by Dana as a
  slide-interrupt check, 836DC760) **[code]**:
  - body+308 set → exit the current state, setState(31) (death);
  - else kind ≠ 0 and ctrl+700 > 0 (entry 135) → kinds 11-12 only: exit, setState(30); other kinds wait;
  - else kind ≠ 0 → exit, then **the byte table at rva 0x2898** (kinds 1-13, a jump offset from rva 0x1C820):
    kinds 1-2 → **26**, 3-4 → **27**, 5-10 → **28**, 11-12 → **30**, 13 → **29**; a kind > 13 → 26. **[code], [data]**
- **For `hurt_react`:** the reaction is (kind → state). A per-seat table patch (13 bytes, offsets 0x58 / 0x60 / 0x68 /
  0x70 / 0x00) changes which native reaction a kind gives; a script reaction would need its state among the slots
  and a `state_replace` of `TryHurt`, which is called from almost every state (not recommended for v1). Knockback
  velocity and stagger timing live in states 26-30 (not traced). **[code]**
- **Later (2026-12-06, spec v0.44 `hurt_react`):** the 13-byte table is unused at runtime (the recompiled TryHurt is a
  `switch`), so a table patch does nothing. Every path, death included, ends in one call: setState through ctrl vtable
  entry 86 (`lwz r11,344(r11)` at TryHurt+0x4C, `bctrl` at +0x54), returning to **TryHurt+0x58** in all 12 templates.
  The engine redirects the reaction there (its setState thunk, by that return address). **[code]**

## 10. Owed checks (for H-checks; none blocks H2's data)

No runtime check tonight changes H2's template data, so the test runner was not asked for one (decided here). These go
with the design's §10 checks:

- **C1 (R8):** remote players run the module update. On a 2-machine session (or a replay), log ctrl+572 and
  ctrl+568 (time in state) of the remote Simon each frame: +568 rising every frame = his update runs; also confirm
  that `82447D40` runs for his entity.
- **C2 (R2):** what reads the def's model folder +0x7C: on a game copy, a def with +0x7C `simon/p_nobody` and the
  stock module; walk the menus, the lobby and a stage, and note what breaks.
- **C3 (R3):** a script slot. Simon on a copy: setState(40) through entry 86 with an engine-made state object there;
  expect the enter/update to run and +572 = 40; then a hurt: `TryHurt` calls the object's exit (state 37's vt[2]).
- **C4 (R4):** suppress 0x80: no subweapon throw, the whip still swings; suppress 0x40 / 0x20 likewise.
- **C5 (R5):** body+316 = 180.0 doubles the walk; jump object +28 = −400.0 raises the jump.
- **C6 (R7):** patch byte kind 5 → 0x70: a hit that gave state 28 gives 26.

## 11. Facts for H2's template file (summary)

`dllSimon` image base 0x835A0000, code base 0x835B0000, image 0x80000. Rvas: ctrl vtable 0x28E8 (id entries 143/144 →
0x11150 `li r3,10`), base vtable 0x2DE8, factory 0x10000, init 0x100F8, update 0x11FC8, setState 0x14690, attack
request 0x12EE8, TryHurt 0x1C760, hurt table 0x2898 (13 bytes), sprite path 0x1CA4 (≤ 43 chars), banks 0x1C74 /
0x1C8C (≤ 23 chars), damage cue 0x1C68 (≤ 11 chars), voice table 0x2650 (114 words), motion table 0x1DD0 (268 × 8),
parameter block 0x1CD4, allocator words 0x31330 / 0x31334, state 37 vtable 0x2DB0 (enter 0x116C8, update 0x117A8,
exit 0x118B8), slots 37 + 38-52, native_off input bits 0x80 / 0x40 / 0x20.
