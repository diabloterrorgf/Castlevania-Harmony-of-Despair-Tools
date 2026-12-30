# Character mechanics from several templates: design (T-charmods-mix-mechanics, 2026-12-15)

**Status (2026-12-15, option 1 built, steps 1-5):** engine, fork and Character Builder are written and tested offline; not
reviewed, nothing run in the game (C-charmods-mix-mechanics). §4.2 and §4.3 say what was built. Option 2 (casts) is planned in
[CAST_ROUTER_PLAN.md](CAST_ROUTER_PLAN.md), not started. The rest of this paragraph is the state before step 4: the group data (§4.1) is in the templates, checked against the modules' code by
`tools/charhost/test_groups.py`; nothing in the game uses it yet. Checked against fork `sdk-newest` e0e4d26 (API 17, protocol 6;
charhost-ports, cankick-port and chars-online are in it) and the research items answered (§6). The user picked option 1
(whole groups as borrowed moves), then option 2 (casts routed by the equipped item). Next: step 4, the engine part
(§4.2), once the uncommitted `tools/hodproxy` files have landed. OpenHoD only.

**What the research changed:** no new donor loader is needed (§2.1); capability bits must be answered in source before
the player is built, not set after init (§4.2.2); casts stay in states 23-25 and are handed to a donor object there,
instead of being remapped to other states (§4.2.4); Richter's item crash can't be borrowed (§4.1).

**Evidence.** Tags: **[code]** read in code, **[doc]** from an RE note, **[inferred]** not traced.
- `file:line` without a commit = fork `sdk-newest` e0e4d26. `charhost.h` = `src/hod/behaviour/proxy/hodproxy/charhost.h`
  there; it is the same as HEAD's `tools/hodproxy/charhost.h`. Facts from uncommitted files say so.
- `8xxxxxxx` = exe function, read in the fork's generated code (`generated/default`, not in git, title update 2). Exe
  tables were read in `work/re/default_image.bin`, which has them at the addresses that code uses.
- `rva` = the plain player module (the image whose sha is in `tools/charhost/templates/<t>.json`). The six base modules'
  official images run title update 2's code at other rvas; vtables keep theirs (charhost.h:650-664).
- `ctrl+N` is decimal. "Entry N" = word N of the ctrl vtable.

Goal: a custom character takes whole mechanic groups from several templates (e.g. Soma's souls + Shanoa's glyphs).

## 1. How each mechanic is driven

**A. Exe code gated by a capability bit in ctrl+528.** Every exe check calls **entry 265** (`(ctrl+528 & r4) != 0`, the same
5 instructions in all 12 modules) [code]; a search found no direct read of ctrl+528 in the exe. Each module's init (entry 1) `ori`s
its own bits in.

| Bit | What it does [code] | Set by |
|---|---|---|
| 0x1 | martial / command query (`824495E8`, `82446AD8`) | Simon, Soma, Maria, Richter, Jonathan, Julius, Alucard |
| 0x2 | a fade on entity+108 (`82452F48`) | Soma, Alucard |
| 0x4 | Magnes target search (`8244FEE8`); **components 5 and 14** | Shanoa |
| 0x10 | a vector at entity+2724, made at creation (`82445D78`), null-checked by its users; **components 8 and 9** | Charlotte |
| 0x20 | **components 3 and 4** | Alucard |
| 0x40 | **component 10** | Jonathan, Richter, Julius |
| 0x80 | guardian soul path (`8244FFF8` → `824501D0`) | Soma |
| 0x100 | shield guard (`82450658`); **component 11** | Alucard |
| 0x200 | 0x100 as a third weapon button (`82450860`), swing points (`824527F0`); **component 13** | Julius |

A "component" is an effect object on the player. `82464070` builds them once, inside the player's creation `82445D78`,
right after the module's init. States switch them on by number through a queue at ctrl+384. A number that was never built
is skipped without an error (`82464870` searches the list) [code]. Components 1, 2, 6, 7 and 12 are
always built.

**B. The shared skill button `82450C88`** [code]: pressed 0x80 + direction picks equipment word 8-11 (kind 2-5), checks
the MP cost, calls **entry 112**, and on success writes entity+2736 / +2728 and pays the MP. States 23-25 then play the
cast and queue the shot.

**C. Module-only "Try" functions**, called from the module's own state updates (table in §4.1) [code].

Two data checks apply on top [doc]: the item row's character mask and the def's equipment-row mask.

### 1.1 R1: how a template takes a cast request

**Entry 112 is the same code in all 12 modules** (86 instructions, only addresses and float constants differ) [code].
It takes r4 kind, r5 index within the item's type, **r6 the item's shot class**, r7 the weapon type. It refuses when a
request is pending (ctrl+604 ≠ 6), entry 250 is busy, the kind's cooldown runs, entry 283 says no, or the current or next
state doesn't accept attacks. It **never looks at the class**. On success: ctrl+604 = kind, +312 = index, **+316 = shot
class**, +320 = weapon type, +324 / +328 = r8 / r9.

The exe takes the class from a table by item type (`0x821D48E0`): weapon 1, subweapon 2, soul 3, dark magic 4, spell 5,
glyph 6, spirit 7, beast 8 [code].

**The states ignore ctrl+316.** Each template's state 23 / 25 queues the shot with its own fixed class. So another
template's item is accepted, its MP is paid, and the index is looked up in the **host's** family: a wrong shot, or none.

| Template | Class | State 23 (ground), kinds 2-5 | State 25 (air), kinds 2-5 | Entry 283 (may it start) |
|---|---|---|---|---|
| **Soma** | 3 (queue 0x1B5F8) | 0x115C8: index 0x1C / 0x22: shot at the enter, motion 223. Others: motion 239, shot from the update (0x11898) once ctrl+568 ≥ a module constant (rva 0x310B4) | 0x11F88: the same, motion 223 / 240 | always yes |
| **Shanoa** | 6 (0x1ABE8) | 0x11668: shot at the enter, motion 73 | 0x11B68: the same, motion 75 | always yes |
| **Charlotte** | 5 (0x1AF28) | 0x116A0: shot at the enter (index 9 with another argument), component 9, motion 239 | 0x11920: the same, motion 240. Index 1, 3, 0x11: reset, no cast | 0x113F8: in the air not 1, 3, 0x11 |
| **Alucard** | 4 (0x1CA90) | 0x11B08: motion 8 and shot at the enter. Index 2: motion 239, shot from the update (0x11EE8) with component 4: class 4, or class 3 index 3 if the button is still held | 0x12728: only index 1 and 3 cast; others reset | 0x11A78: in the air **only** 1 and 3 |
| **Maria** | 8 (0x1A7D8) | 0x114D8: shot at the enter, motion 239 (index 4: 222) | 0x117F8: the same, motion 240. Index 4: reset | 0x113F0: in the air not 4 |

Also read: Yoko queues class 7; Simon, Richter, Jonathan, Julius and Fuma class 2. Jonathan's entry 283 (0x11500)
refuses weapon type 1 in the air. Entry 283 of every other template always says yes. "In the air" = ctrl+308 (entry 163)
is neither 0 nor 1.

More facts the router needs [code]:
- **State 24 (crouch) never casts.** In all 12 modules its enter, for kinds 2-5, writes ctrl+572 = 23 and calls the
  enter of the object in **slot 23**.
- **Some air states run slot 25's object directly**, without setState: Soma 38, Shanoa 37 / 38, Julius 41.
- **A cast has no attack record:** `82450C88` writes +2736 and +2728, never +2476 (`82450860` does, for weapons).
- **Remote copies get the class too:** the replay `824626F0` calls entry 115 (ctrl+604, +312, +316, +320, +324) with
  values it works out from that copy's equipment.
- **The exe tests for state 23** (`82447D40`), and PAMA sends the state id.
- **The cast voice is the host's:** the states ask entry 279 (class, index). Soma's answers class 3 only, Alucard's 4
  only, Shanoa's 6 and 1. Another class gives 0: silent.

## 2. What OpenHoD has for hosting another template's code

- **Shared template images** [code]: one `dllh<template>.dll` image per template sits in a player slot and serves all its
  characters (`src/hod/chars/modules_game.cpp`: the load hook at line 389, `Install`).
- **Answers per character** [code]: `Install` puts host answers on the functions of entries 143, 144, 152, 274 and 276
  (`modules.h:55`). `Host::RunOf(ctrl)` (`modules.h:147`) gives the character. It also works while the player is being
  built: the constructor hook marks it pending (`modules_game.cpp:431`), then binds it.
- **Numbers per character** [code]: `openhod_ids.json` `host_values` takes any name with a number
  (`src/hod/ids/registry.cpp:174-184`). Today they are loaded only for the two ported templates (`InstallPorts`,
  `modules_game.cpp:277`).
- **Engine hooks are source routes** (charhost-ports, landed) [code]: `src/hod/behaviour/bh_charports.h` answers the
  function a vtable word holds, only for the engine's own ctrls and objects; no vtable word is written. Script-slot and
  borrow objects keep the module's own vtable and are known by a claim list (512 entries; 1024 routes).
- **Source ports inside a module** (cankick-port, landed) [code]: a strong `sub_X` in the module's own target replaces
  the generated function and asks the exe for an answer (`src/hod/chars/gen_cankick_ports.py`, `src/hod/chars/cankick/`).
  Earlier ports: Fuma entry 261 and 23-25, Shanoa 23-25 (`gen_charmod_ports.py`). No Try* function is ported.
- **chars-online** (landed) sends the character id as a u32 (`src/hod/net/char_tail.h`). It carries nothing about
  mechanics; both PCs need the same mod.
- **Extra slot groups** (moveslots-groups, landed): extra "souls: guardian" style slots rotate through equipment words 0,
  6, 12 and 13 (`src/hod/chars/groups.h`). Skill words 8-11 use skill sets.
- **The engine still reaches only seats 12-15** [code]: `charhost_before` (charhost.h:1049). "Fork characters unlimited
  -table" replaces that with seats by run id (`bh::seat_ok`, `seat_ix`). This is in **uncommitted** `tools/hodproxy` files
  and the unmerged fork branch `chars-table` (e725914).

### 2.1 Does `borrow` work on OpenHoD today?

**By the code, yes; it has never been seen in the game.** The first version of this note said no, which was wrong:
- `donor_load` (charhost.h:665) loads the donor's **official** module through the game's character table and checks it at
  its official base, also when a template image of the same character is loaded in a player slot: they are two images.
- The official bases end at 0x836B0000 (Fuma, 0x83630000 + 0x80000). The player slots start at 0x836C0000 and the clone
  slots at 0x86000000 (`src/hod/slots.cpp:18`, `slots.h:27`). Nothing overlaps.
- All 12 official modules have recompiled code (`generated/dll*`), and title update 2's code is handled
  (`donor_ctor_rva`, charhost.h:660).
- `borrow_one` (charhost.h:721) has its OpenHoD branch: the object keeps the donor's vtable, is claimed, and its enter /
  exit are routed.

Limits that stay: the player needs the donor's DLC; the module stays loaded for the session; 4 borrows per character
(`bh_mod.h:108`); a state that uses the ctrl past 840 bytes is refused on another template (charhost.h:729-734).
The first OpenHoD kit with a borrow (C-fork-charhost-ports, CP1) failed before reaching it (B-fork-seatless-standin, fixed
in the tools); its rerun is owed.

## 3. The hard parts, after the research

1. **Casts.** The request is class-blind and the states are class-fixed (§1.1), so something must choose the donor. The
   choice is simple: ctrl+316 holds the class on every copy.
2. **Donor states on the host's ctrl.** All 12 ctrls share one base layout below ctrl+840: their
   constructors store the same 124 offsets [code]. What differs is the tail (§6 R3) and the host's own entries.
3. **Donor state numbers.** Donor code asks for its own follow-up states through setState, which borrow remaps. One case
   does not: **Charlotte's 39 writes ctrl+572 = 37 directly when she lands** (rva 0x123AC). On another host that is the
   host's own state 37.
4. **The attack record** only matters for borrowed weapon swings (kinds 0/1). Casts and Try* states don't have one
   natively (§6 R7).

## 4. Design

### 4.1 Data: groups in the templates (step 3: built)

Each `tools/charhost/templates/<t>.json` can have a top-level `"groups"` list. One entry:

```json
{"group": "charge", "title": "Spell charge", "caps": "0x10",
 "states": [{"state": 37, "motions": [258]}, {"state": 38, "motions": [259]},
            {"state": 39, "motions": [260, 258], "remap": {"37": "@37"}}],
 "trigger": {"kind": "press", "button": "0x100", "cost_item": [15, 1], "ground": "@37", "crouch": "@38", "air": "@39",
             "from": {"ground": [1, 2, ...], "crouch": [7, 8], "air": [11, ...]}, "ready_unchecked": ["crouch"]},
 "conflicts": ["guardian"], "tag": "code", "note": "..."}
```

**Corrected while building it (2026-12-15, read in the modules' code) [code]:**
- `charge`: states 37 and 38 ask for no own state, so only 39 has a remap, 37 (the written 37 of §3 item 3). The first
  example gave all three states three remaps.
- `dark_magic` needs bit **0x20**: index 2's shot switches on component 4. Without the bit the shot leaves without it.
- `dark_magic` motions: 23 plays 8 or 239; 25 plays none of its own. 223 belongs to a weapon swing (index 0x73).

| Field | Meaning |
|---|---|
| `states` | donor states to borrow, each with `motions` (motion ids it plays, for the Builder) and `remap`. `"@37"` = the host slot that got donor state 37. Only donor states 37-52 are remapped: the others are the same in every module |
| `with` | other groups of this template its remaps lead into. If the character doesn't have them, those remaps are left out |
| `caps` | ctrl+528 bits the group needs on the host (§4.2.2) |
| `trigger` | how it starts: `press`, `magnet`, `guardian` or `none` (below). A group has either this or `casts` |
| `casts` | `{"class": n, "ground": 23, "air": 25, "air_rule": {"only": [...]} or {"not": [...]}}`: the donor's cast (option 2). These two states are never entered by number and take no slot. Also `plays` (the motion per state and item index, with the shot's time) and `not_on` (frames that cast the class themselves): CAST_ROUTER_PLAN.md 8.1 |
| `rows` | equipment words the group needs |
| `conflicts` | groups that can't be on the same character |
| `tag`, `check`, `note` | as in `native_off` |

Compared with the first version: `ctrl_tail` is gone (the generated `charhost_borrow.h` already has each state's `tail`;
the test refuses a group with one), and so is `attack` (no group here needs it).

**The groups:**

| Template: group | States (motions) | Caps | Trigger / casts | Notes |
|---|---|---|---|---|
| soma: `souls` | 23, 25 (239, 240, 223) | – | class 3, no air rule | |
| soma: `guardian` | 38 (34), 39 (233, 234) | 0x80 | `guardian`; rows 12 | without the states, guardians still work: only souls 36, 47 and 67 need a pose (67 since title update 2) |
| shanoa: `glyphs` | 23, 25 (73, 75) | – | class 6, no air rule | remap 37 → `@37` when `magnes` is taken too (`with`). Without bit 0x4 the request for 37 never happens |
| shanoa: `magnes` | 37 (250), 38 (250, 32) | 0x4 | `magnet` → `@37` | remap 37, 38 |
| charlotte: `spells` | 23, 25 (239, 240) | 0x10 | class 5, air not 1, 3, 0x11 | the cap is for component 9, which the cast switches on |
| charlotte: `charge` | 37 (258), 38 (259), 39 (258, 260) | 0x10 | `press` 0x100, cost item (15, 1) | remap 37 on 39 only, needs the port in §4.2.5; conflicts with `guardian` |
| alucard: `dark_magic` | 23, 25 (8, 239) | 0x20 | class 4, air only 1, 3 | the bit is for component 4 (index 2) |
| alucard: `mist` | 37 (258), 38 (258, 34) | 0x20 | `press` 0x100, cost item (15, 0), entry 142 must also say yes | remap 38 |
| alucard: `shield` | – | 0x100 | `none` | |
| maria: `skills` | 23, 25 (239, 240, 222) | – | class 8, air not 4 | |
| maria: `beasts` | 38 (234), 39 (235) | – | `press` 0x100 | remap 38, 39; cost and beast open (R8, R9) |
| jonathan: `mp_skill` | 41 (234), 42 (235) | – | `press` 0x100 | remap 41, 42; open as above |
| julius: `whip_alt` | – | 0x200 | `none`, button 0x100 | the cheapest first test of a cap |

**Not offered: Richter's item crash.** State 38 uses ctrl+842 (`tail` 0x34A), so borrow refuses it on every other
template. It would need a source port (option 3).

**Trigger kinds** (what the donor's own code checks [code]):
- **`press`** (Charlotte 0x1B8A8, Maria 0x1B148, Jonathan 0x1CB98, Alucard 0x1D428): ctrl+556 = 1; entries 42 and 39 say
  no; ctrl+692 = 0; ctrl+596 ≠ 0; MP (entry 36) ≥ ctrl+764; **pressed 0x100** (input+4). Then the current state's reset
  (its vtable word 4), setState, MP −= ctrl+764 (entry 37).

  | Donor | Called from the updates of states (target) |
  |---|---|
  | Charlotte | 1-6, 9, 17, 18, 21 (37); 7, 8 (38, without the ctrl+596 check); 11-16 (39) |
  | Maria | 1-9, 17-21 (38); 11-16 (39) |
  | Jonathan | 1-9, 17-21 (41); 11-16 (42) |
  | Alucard | 1-22 (37) |

  In the data these lists are `"from"`, per place (`ground`, `crouch`, `air`, or `any` for Alucard's single target).
  `"ready_unchecked"` names the places without the ctrl+596 check, `"entry_yes"` a ctrl entry that must also say yes
  (Alucard 142). No `cost_item` = not known (R9).
- **`magnet`** (Shanoa 0x114D0, from 1-29, 33 and 38): entries 42, 39 and 241 = 0; **held 0x100** (input+0); magnet point
  ctrl+536 / +540 ≥ 0 and within 64 px of the anchor (entry 164). Then entry 138(ctrl+532) and setState 37. Component 14
  is on while the button is held, off otherwise. State 38 in that list is the donor's own (its host slot); 23-25 are
  `glyphs`' own calls.
- **`guardian`** (Soma 0x12F98, from 1-9, 11-18, 21): ctrl+556 = 1; entry 42 no; ctrl+596 ≠ 0; ctrl+756 = 6; held 0x100;
  MP ≥ max(ctrl+764 × ctrl+564, 1). Soul ctrl+760 = 36 on the ground → 39, 47 in the air → 38. The reset is skipped for 47. In the data: `"souls"`, each with `soul`, `place`, `to`, `reset`.

A character's def lists `"mechanics": [{"from": "soma", "group": "guardian"}, {"from": "shanoa", "group": "glyphs"}, …]`.
Host groups it doesn't want stay in `native_off`.

**Soma as the host:** her `guardian` native_off group is `"required"` because script states used to replace state 39's
functions. On OpenHoD the script thunks run only for claimed objects in 40-52 (charhost.h:280-290), so state 39's own
object keeps its code. **Done 2026-12-25 (T-charmods-soma-guardian):** `"free_in_openhod": true` beside the flag in `soma.json`. In OpenHoD
the group is on unless the character lists it in `native_off`; a mechanic on RB of another character turns it off by itself
(`behaviourmod._host`, so mods made earlier keep their button). Elsewhere it stays off (`charhost_tmpl.h` `always_off`).

**Where it is:** the templates; `template.py` (schema check, `groups()`, and `place_groups()`, which gives a character's
borrows their slots and remaps or says why its groups don't fit); `tools/hodproxy/gen_charhost_groups.py`, which writes
`tools/hodproxy/charhost_groups.h`. Nothing includes the header before step 4, which must also add it to the list in
`tools/recompfork/sync_behaviour.py`.

`place_groups()` compares the picked groups with each other only. What the host itself has on a button, or its own
guardians, is for the Builder (§4.3).

**Offline tests** (`tools/charhost/test_groups.py`; the module reading is `groupcode.py`; each also runs on broken copies):
1. Every group state exists in `charhost_borrow.h` with no `why`; a state with a `tail` is refused.
2. Each remap's source is a state the donor's code asks for, and each target is a state of the same or a named group.
3. Read from the module images: the class each state 23 / 25 queues, entry 283's rule, the Try* caller lists and entry
   112's sameness match the JSON; so do the motions, the remaps, the button, the cost item, the souls, the init's
   capability bits and the bits the states' components need. Skip with a message when the module isn't installed.
4. Caps are known bits; `cost_item` is a type and index; conflicts name real groups.
5. Slots: every pair of groups on every host either fits or is refused with a reason.
6. The generated header matches the JSON (as `gen_charhost.py`'s check does).

Free script slots per host: Simon, Yoko, Fuma, Axe Armor 16; Maria, Shanoa 14; Soma, Charlotte, Alucard 13; Julius 11;
Richter 10; Jonathan 9. Soma with glyphs and Magnes needs 4.

### 4.2 Engine (step 4; `tools/hodproxy` first, after the uncommitted files land)

1. **Groups become borrows** through the existing `borrow_setup`. Raise `kMaxCharBorrows` from 4 to 8. No donor-image API
   is needed (§2.1).
2. **Capability bits are answered in source, not written.**
   - **Today:** the only code that changes them is `native_off`'s `clear_bits`, a write to ctrl+528 at the player's first
     update (charhost.h:1161-1162).
   - **Why that is too late for a group:** components and entity+2724 are built during creation, before that update.
   - **How:** in `modules_game.cpp`, add entries 264 (the whole word) and 265 to the answered entries. In every module
     each has a function no other entry uses. The answer runs the original, then applies the character's values:
     `(ctrl+528 | caps_set) & ~caps_clear`. `RunOf(ctrl)` already works at that moment, and it covers remote copies.
   - **Values, as built:** no `host_values`. The engine works both words out itself (`charhost_mech.h` `charhost_caps`):
     the caps of the character's `mechanics` groups, and the `clear_bits` of its `native_off` groups. A bit in both stays on.
   - `native_off`'s `clear_bits` go through the same answer on OpenHoD. Nothing is written.
   - **Entry 266 too (found in step 5) [code]:** 265 says a player *has* a mechanic, 266 (same bits) that it is *at work now*,
     by the state. Only the module that owns a mechanic ever says yes. The exe asks it at 12 places, so without an answer
     the shield guard never starts (`82450708`, bit 0x100), the charge's effect is switched off every frame (component 8,
     `82466AE8`, 0x10), the mist isn't drawn (component 3, `82468008`, 0x20), and Magnes' effects don't show (`82467A48` 0x4,
     `82467D30` 0x8). The fork answers it for a character's groups by the donor's own rule (`src/hod/chars/mech/active.h`;
     rvas Alucard 0x11570, Charlotte 0x11650, Shanoa 0x11410). In six modules entry 266 is a "return 0" function other
     entries share, so the answer is given only to those 12 return addresses.
   - Entry 142, which the mist asks, is the same code in all 12 modules.
3. **Triggers:** one engine check per `trigger`, before the host state's update. It enters the slot through setState and
   pays MP through entry 37. The cost comes from the game's `823CA298(type, index)`. A state that reads ctrl+764
   (Charlotte 37-39) gets it through the game's setter, entry 139. A host with bit 0x80 rewrites ctrl+756..768 every frame
   (`824501D0`): that is the `charge` / `guardian` conflict.
4. **Cast hand-off (option 2).** Replaced by [CAST_ROUTER_PLAN.md](CAST_ROUTER_PLAN.md), which corrects this item and §1.1 (state 25 is never
   entered, no script slots, Alucard reads the class) and answers R2. The first idea: keep states 23-25 and swap the object that does the work:
   - Build the donor's 23 and 25 objects with `borrow_one` in two script slots. They are never entered as states; being in
     slots, the game's teardown frees them.
   - Route the **host's** state 23 and 25 enter / update / exit functions (`bh_charports.h`), only for the host ctrl's own
     slot-23 / 25 objects.
   - At the enter: if ctrl+608 is 2-5 and ctrl+316 is a donor's class, call the donor object's enter and remember the donor
     for this ctrl. Update and exit go to the remembered donor. Don't decide again there: the reset sets ctrl+608 to 6.
   - While a donor is active, its remaps apply (Shanoa 23 / 25 → 37).
   - This covers the crouch hand-over, the air states that call slot 25's object, remote copies and the exe's test for 23.
     Remapping 23 / 25 in setState (the first plan) misses the direct calls.
   - **Air rule:** route entry 112 (its function is unique in each module). For a donor's class, apply the donor's
     `air_rule` first. If the host's own entry 283 would refuse by its own index list (Charlotte, Alucard, Maria, Jonathan
     hosts), answer yes for that call.
5. **Charlotte's landing:** port 39's update (`sub_831C2350` in `generated/dllcharlotte`) as can_kick was, with the written
   37 taken from the exe's answer (the host slot of `@37`). The other groups need no port.
6. **Equipment:** unlock words through the character's def and UUID equip lists (`src/hod/chars/equip.h`: `"kinds"` allows
   all souls, glyphs and so on), never by writing the def mask in memory.

### 4.3 Builder and tools (step 5)

**Built for option 1** (`tools/charhost/mechanics.py`, `charbuild_mechanics.js`, `test_mechanics.py`): the parts key
`"mechanics": [{"from", "group", "anims"}]`. It writes the host entry's `mechanics` and `borrow`, the motions, the equipment
and `needs_features: ["char-mechanics"]`. A build without that feature ignores `mechanics` without a word, so the Mod Loader
keeps such a mod off there. Souls, glyphs and spells (groups with `casts`) are not offered and are refused until option 2.

| Frames | Offered |
|---|---|
| Simon, Yoko, Getsu, Axe Armor | all eight: magnes, charge, mist, shield, guardian, beasts, mp_skill, whip_alt |
| Soma | all but his own guardian |
| Shanoa | all but her own magnes |
| Maria, Charlotte, Julius, Jonathan, Richter | all but guardian, whip_alt and their own |
| Alucard | magnes, charge, beasts, mp_skill |

- One group on RB (0x100: all but shield), with the frame's own RB action in `native_off`; a scripted or native move on RB
  beside it is refused. The shield guard can go with any of them.
- **guardian and whip_alt** are run by the exe from the *pressed* word (`824501D0`, `82450860`), which `native_off` clears
  for the frame's own RB action: refused on those frames. Shanoa's is turned off by a capability bit, so she can take both.
  For the same reason the mist can't be ended early by RB there.
- **guardian's souls:** row types 5, 9 and 14, plus 36 Final Guard (type 13), 47 Medusa Head and 67 R. Medusa (type 10). §6 R4 says types
  10 and 13 start nothing, but those three souls are the ones whose pose is the group's own states 39 and 38 (67 since title update 2). The menu row of
  word 12 shows by the def's `permission_bits` bit 12 alone; `menu_column` is about word 13.
- **shield:** the game has no picture for a shield on another id than Alucard's (`ar/P_ARSH`; the weapon row's other sprite
  words are 0xFFFFFFFF), so the guard works without one. Hand 1 is freed and the 13 shields allowed.
- Option 2 must also say that foreign casts have no voice.

## 5. Options (the user picked 1, then 2, on 2026-12-15)

| Option | Covers |
|---|---|
| **1. Groups as borrows** (§4.2 items 1-3, 5, 6) | guardian, Magnes, charge, mist, shield, whip_alt; beasts and MP skill as far as R8 allows. **Not item crash** |
| **2. Cast hand-off** (item 4) | souls, glyphs, spells, dark magic, Maria's skills on one character |
| 3. Full source ports per group | only for a group that proves too tied to its module (item crash) |

First game test for option 1: `whip_alt` (a cap alone), then Magnes on a Soma host (cap, trigger and two states).

## 6. Research items

- **R1 (cast requests): answered**, §1.1.
- **R2 (donor resources): partly answered.** The shot launch `8244CE88` → `8244CA98` → `8246C4B0` → `824881C8` →
  `82487EF8` picks the shot by class and index only. It checks no template, character or capability bit [code].
  **Open:** whether a shot's art and sounds are loaded when no player of its template is in the stage. Settled by a kit: a
  Soma host casts a glyph, with a LOOK.
- **R3 (ctrl size): answered.** 840 bytes: Soma, Maria, Charlotte, Shanoa, Alucard, Axe Armor, Yoko. 844: Simon, Julius,
  Jonathan, Richter. 848: Fuma (`charhost_borrow.h`). Of all the groups' states only Richter's 38 uses the tail.
- **R4 (guardian poses): answered**, the `guardian` trigger in §4.1. `824501D0` starts a guardian only for soul types 5, 9
  and 14; types 10 and 13 also go to word 12 but start nothing there.
- **R5 (soul type → equipment word): answered, the two notes agree.** `8246EC70` maps the soul row's type: 5, 9, 10, 13,
  14 → word 12; 3, 4, 6, 7, 8, 11, 12 → word 13; others → word 8. OPENHOD_MOVE_SLOTS.md's "1 → 12, 2 → 13" is about that
  function's result, not the row's type.
- **R6 (seats 12-15): settled by another task.** chars-table gives every run id a seat (§2, uncommitted). Build step 4 on
  it.
- **R7 (attack record): answered, not needed.** Casts never have one, and the Try* functions only reset, call setState and
  pay MP. `"attack"` stays for borrowed weapon swings.
- **R8 (open): what Maria's 38 / 39 and Jonathan's 41 / 42 produce.** These states queue no shot and no component that I
  could find. On a foreign host they may be a pose only. Settled by tracing who reads the state in the exe, or by a kit
  that lists new objects during a stock Maria's summon.
- **R9 (open): the cost in ctrl+764.** `82445D78` writes it once, at creation: the MP cost of the item (type, index) that
  entry 140 returns. Charlotte's init sets (15, 1) and Alucard's (15, 0). Maria, Richter and Jonathan never set it, so the
  code gives them cost 0. Settled by reading ctrl+764 on stock players.
- **R10 (open): exe code that tests a character id.** Found one: `82447D40` clears the attack record for id 4 (Julius) in
  state 37. Not swept for the groups' states. Settled by an offline sweep of entry 144's callers.
- **R11 (open): bits 0x40 and 0x200 on a foreign host.** Their components load art through the host's entry 152
  (`82464FE8` → `824481B0`). What a host without whip art gets isn't known. Settled by the `whip_alt` kit.
- **Online (open):** remote copies get the class, index and state id (§1.1), and the caps answer runs there too. Magnes and
  the `press` states on remote copies need an online check in the kit.

## 7. Done when (from the row)

A Builder character with two templates' groups uses both in a stage, and borrow is game-checked on OpenHoD (a kit for the
Game test coordinator: custom level, direct play, folded into autoplay).
