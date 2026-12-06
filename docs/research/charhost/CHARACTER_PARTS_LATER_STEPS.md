# Build a template: later steps (plan, 2026-12-05)

**Status:** plan only, nothing built. Follows `CHARACTER_PARTS_DESIGN.md` (v1: frame + stats + move + body + voice,
§7 "Not in v1"). Three later steps, L1-L3, plus how they fit the v2 idea (moves dispatched into another character's
module, researched by the template session). Inputs: the 12 templates (`tools/charhost/templates/*.json`), the
`*_TEMPLATE_RE.md` files, `CHARACTER_HOST_DESIGN.md` §12g-§12k, `ITEM_SLOTS_SPEC.md` §3, the behaviour spec (C, D,
G7/G7b, `cast_fire`, Equipment moves 1-3, DSS `weapon_clip`), commits 9f30696, 38d7478, dce38b8, f9eec8d, f17c690.
Tags: **[code]** read in the modules or the exe by earlier RE, **[data]** read in the Wrexxial v0.6.0 files for
this plan, **[inferred]**, **[RE]** still to read (address or table given).

## 0. In short, and what to build first

| Step | What the modder picks | How | Ready to build? |
|---|---|---|---|
| **L1 weapons** | another character's weapon rows on the frame (the X/Y swing) | `table-bits` on the donor's rows (seat bit + sprite copy), only for weapon classes the frame's swing handles; the body art must have the frame's swing motions for that class | **L1a (same class) yes**; L1b (other classes) after RE-W1/W2 |
| **L2 sub-weapons, glyphs, souls** | another character's B-button skills on the frame's B button | **L2a** same cast kind: `table-bits` / `item_slots` characters (native); **L2b** other kinds: the frame's own B cast "handled" by a bridge script that fires the donor's skill object with `hod.cast_skill` | L2a yes; L2b after RE-S1/S2 and one game check |
| **L3 script moves** | moves from a library (dive kick variants, slide, dashes, backdashes, specials) | Lua script states in the frame's free slots (`hod.state`), triggered by an input rule, built on the behaviour API | yes for 6 moves; the rest wait on the API gaps in §4.5 |

**Build first: L3 (the script-move library), then L2a, then L1a.** L3 uses only built calls (script states, motions,
velocity, strikes, `hurt` cancel), works on every frame with free slots (9-16), needs no RE, and gives the most
visible new parts; its moves also become the fallback for L1b/L2b when native code doesn't fit. L2a and L1a are small:
they reuse `table-bits` (§12g/§12h) and `item_slots` `characters` (9f30696) and only add a builder UI and a
compatibility table. L1b and L2b wait on the RE in §1.5 and §2.6.

## 1. L1: another character's weapon on a frame

### 1.1 What decides it **[code] [data]**

- **The swing is the frame's code.** X/Y (pressed 0x20/0x40) make an attack request, the exe enters states 23-25, and
  the frame's enters pick the motion pair **by the row's weapon class** (u32 at row +0x08). Soma's enters use the
  byte table at rva 0x2DA0 (classes 2-18, groups of six motion ids 97-192) **[code]**; Alucard's pick "by weapon type
  and some weapon indexes (75, 106, 107...)" via vt[5] **[code]**; Julius's 23-25 ask entry 261 for the stick
  direction only for class 17 **[code]**; Richter's entry 261 answers 0 **[code]**.
- **Weapon classes in the game files [data]** (base `weaponset.dat` 135 rows + DLC 3/4/7/15/16; row +0x08 class,
  +0x38 mask):

  | Class | Rows | Who (mask) | Note |
  |---|---|---|---|
  | 0 | 1 | Soma + Alucard + Shanoa (0x23) | |
  | 1 | 1 | Alucard | |
  | 2, 4-8, 10, 11 | 3-37 each | Soma (0x1), Alucard (0x2), both (0x3) | the shared sword/spear/axe/... classes |
  | 9, 12, 18 | 6, 6, 9 | Soma only | |
  | 14 | 13 | Alucard only | shields (guard, `8246C700`) |
  | 15 | 1 | Yoko (row 113, staff, no art) | |
  | 16 | 1 | Charlotte (row 122, book) | |
  | 17 | 3 | Jonathan/Julius/Richter row 123 (0x1C), Simon row 143 (0x200), Getsu row 144 (0x400) | the whip class; Getsu's katana is class 17 too |
  | 19 | 5 | Shanoa (0x20) | weapon glyphs |
  | 20 | 3 | Maria (0x100), one Soma, one Alucard | |

  No class 3 or 13 in these files (DLC 2's Shield Rod row was not in this install's packages).
- **The art is the row's**, per seat: the exe takes the sprite byte from the row's word for the player's id
  (`8246CA28`), +0x54 + 4 x (id - 1), and names `wp/p_wp%.2x.opd` (Shanoa id 6: `p_rap`, Alucard id 2 with
  class 14: `ar/`) **[code]**. A host seat's slot is 0 in every game row, so a donor row needs its sprite copied into
  the seat's slot: `table-bits` `"copy"` already does this (§12h, built for Soma's 85 rows) **[code]**.
- **The weapon object plays animation 0 or 1 of its sprite during the attack** (the DSS `weapon_clip` hook: 823D31C8
  picture, 823D4098 hit clips, under 824699B8) **[code]**. So any row's art with the swing's clips fits the generic
  swing. The frame's own extra parts draw more: Julius's whip components need p_wpa9's 9 clips and 2 chain frames
  (§12k), Jonathan's whip 187, Alucard's shield guard (class 14, component 11).
- **Hit boxes and power follow the row and its art** (the .col beside the .opd; attack, element and stats in the row)
  **[code]**. Nothing to remap.

### 1.2 What is possible

- **L1a, same class, works with what is built [inferred from the above]:**
  - The whip class 17 among the five whip frames: Simon's Vampire Killer row (143) on a Jonathan, Julius or Richter
    frame; Jonathan's row 123 on the Simon frame; Getsu's row 144 on a whip frame and the reverse. The swing code is
    the frame's (Julius keeps his stick directions, Richter has none), the art the donor row's. Julius frame: only
    donor art with ≥9 clips / 2 frames, else the module's chain stays (the `weapon_art` patch, §12k).
  - Soma ↔ Alucard rows in the shared classes 0, 2, 4-8, 10, 11, 20: both frames already handle them (rows with mask
    0x3 exist in each). Soma's rows on an Alucard frame and the reverse: the seat bit and the sprite copy from the
    donor's slot (Soma slot 1, Alucard slot 2).
- **L1b, other classes, needs RE first (§1.5):** a class the frame's swing has no branch for (a book on a whip frame,
  a whip on Soma's frame, a shield on Soma's frame). What the code does with an unknown class decides it: a default
  branch (then it swings with the default motion pair and the donor's art), a crash, or nothing. Until RE-W1 is read,
  the builder refuses these.
- **Not possible natively:** Shanoa's weapon glyphs (class 19) on another frame. Shanoa's X/Y cast glyph objects
  through the launcher [inferred from her template's `weapon_x`/`weapon_y` groups and cast kind 1 "the factory makes
  objects for some weapon indices only"]; other frames' swings don't cast. Route: L2b's bridge (a script claims X
  and fires `hod.cast_skill{kind = "weapon"}`), listed under L2.
- **Fallback for any class: a scripted swing** (an L3 move): claim the X press, a script state plays a donor motion
  from the body art, draws the donor weapon sprite with `hod.draw` per frame and hits with `hod.strike` at the row's
  power (`hod.skill_power` / `p.atk`). This costs a script slot and loses the game's weapon object (its hit clips,
  enchant, attack speed), so only for a class the frame can't swing.

### 1.3 Parts list (what the builder offers per frame)

Built from the templates and the weapon tables at build time, not hand-written:
- the frame's own row (v1);
- every row of each class in the frame's **accepted classes** (§1.5's table; until it is read: the frame's own
  class, plus the Soma/Alucard shared list above for those two frames), grouped by donor character;
- per row: the donor's sprite id in the donor's slot, whether the art file is in the player's game (base or an
  installed DLC), its clip count against the frame's `needs` (Julius 9/2), and whether the chosen body has the frame's
  motions for that class (Soma: the class's six-id group; others: 23-25's motion ids).

### 1.4 Format, recipe, UI, tests

- **Parts file** (`hod-charparts/1` grows; old files stay valid):
  `"weapons": {"start": {"table": "data/player/weaponset.dat", "row": 47}, "open": [{"from": "alucard",
  "classes": [4, 5]}, {"rows": [{"table": "dlc:15/data/item/weaponset_dlc15.dat", "row": 0}]}]}`.
  `start`: the def's starting weapon (the package's own row is copied from it, as §12g copies the frame's);
  `open`: donor rows the seat may equip (by donor + classes, or single rows).
- **Package:** `start` → the existing `table-row` from a host (§12g) pointed at the chosen row, with the seat bit and
  the seat's sprite slot set from the donor's slot; `open` → `table-bits` overlays with the seat bit by reference and
  `"copy": {"from": donor slot, "base": 0x54, "index": seat}` (the §12h form; a target already nonzero is refused, so
  two seats never clash). No new recipe kind. The def's `weapon` field (and `equip_1` on Soma/Shanoa frames) names
  the package row.
- **Art:** the row's art is the game's (base or DLC); if the donor's art is in a DLC the player lacks, the row is
  greyed. A Julius frame with a whip donor: the existing `host-weapon-art` + `weapon_art` patch path (§12k).
- **Body motions:** the builder adds the frame's swing motion ids for the chosen classes to the body remap list (v1
  §3's stand-ins): with Alucard's body on a Soma frame, Soma's group for class 4 (97-102) maps to Alucard's own
  sword animations by the same class.
- **UI (builder page, "Weapon" panel):** start weapon dropdown (rows of the accepted classes, grouped by donor,
  greyed with a reason when art or DLC is missing); a "may equip" checklist by donor and class; a warning line
  for each motion the body lacks ("Alucard's body has no animation for whip motion 187: stand-in 12").
- **Tests (offline):** `test_charbuild.py`: a parts file with a Simon frame + Jonathan's row 123 builds a package
  whose row has the seat bit and Jonathan's sprite 0x75 in the seat slot; Soma frame + Alucard class 4 adds overlays
  on the right tables with `copy`; an unaccepted class is refused with the class named; a missing DLC greys the row;
  re-seat moves the bit and the slot.
- **Game checks (owed when built):** W-1 Simon frame with Jonathan's whip: X swings Simon's whip motion with
  Jonathan's art and hits a penned enemy; W-2 Soma frame with Alucard's body and an Alucard-only class-4 row: the
  swing plays Alucard's sword animation, the weapon art draws; W-3 an `open` row picked in the lobby equips and swings;
  W-4 Julius frame with Getsu's row: the chain parts stay Julius's unless the art has 9 clips (log line), X still
  swings.

### 1.5 Open RE (L1b)

- **RE-W1, class → swing branch per module.** For each of the 12 modules, the state 23/24/25 enters: which classes
  they branch on and what an unknown class does (default branch, motion 0xFF, or a bad jump). Known: Soma rva 0x2DA0
  table; Alucard vt[5] by type (motions 0x79/0x7D, 0xA3/0xA7, 0xD7, 0xDF). To read: the other ten modules' 23-25
  enters (rvas from each RE file's state table) and the exe's attack request at `82450C88` for kinds 0/1 (does the
  exe refuse a class before the module sees it?). Output: a `swing_classes` list per template JSON.
- **RE-W2, weapon object frames.** Does the weapon object's frame follow the body's animation frame (so a donor
  weapon with fewer frames than the frame's body swing freezes or wraps) or run its own clip length? Read 824699B8
  (the weapon's frame step) and its caller. Decides whether the builder checks frame counts.
- **RE-W3, extra weapon parts per frame.** Besides Julius's entry 152 and Alucard's class-14 guard: does any other
  frame's module load or draw a second weapon part (Charlotte's book pages, Maria's animals, Getsu's sheath)? Search
  each module for entry 152 answers with r5 != 0 and for components made at setup (`82464070`'s bits, ctrl+528).

## 2. L2: other characters' sub-weapons, glyphs, souls

### 2.1 What decides it **[code] [data]**

- **Every frame has a B-button cast**, all through the exe's `82450C88` from pressed 0x80 (+ direction), attack
  request kinds 2-5 → states 23-25 **[code]** (each template's 0x80 `native_off` group; Soma's second, after `guardian`). What it casts differs:
  sub-weapon throw (Simon, Jonathan, Julius, Richter, Maria, Getsu, Axe Armor), dark magic (Alucard), spell
  (Charlotte, Yoko), back glyph (Shanoa, cast kind 6), bullet soul (Soma).
- **Which rows a seat may equip** are table masks: sub-weapon +0x22 (9f30696), soul +0x0C, glyph/spell/dark magic/
  spirit/beast +0x2E **[code]**, opened per seat by `table-bits` (by reference) or `item_slots` `characters`.
- **The cast path for a mod:** a cast answered "handled" (`hod.claim_skill` or a `cast` handler) keeps the pose and
  MP, skips the native object, and gives `cast_fire(player, kind, index, level, x, y, dir)` at the throw frame **[code,
  game-tested R9-1..R9-6]**. `hod.cast_skill{player, kind, index, level, x, y, dir}` makes **any kind's** skill object
  through the game's factory 82487EF8 with no pose and no MP **[code, built G7]**; kinds by the G7b table (2
  subweapon, 3 soul, 4 dark magic, 5 spell, 6 glyph, 7 spirit, 8 beast, 1 weapon). It returns nil "when the skill's
  resources are not loaded on this stage".
- **Equip screen:** the def's +0x2C equipment-row mask decides which equipment words the screen shows (HOST_CARDS_RE
  G-c) **[code]**; which word each item kind uses per frame is not written down (RE-S3).

### 2.2 What is possible

- **L2a, same cast kind (native, no script):** sub-weapons among the seven throw frames (Simon's, Richter's, Maria's,
  Jonathan's base and DLC rows: the same SWPN table, already opened by bits per template), spells between Charlotte and
  Yoko only if they share a table (they don't: Charlotte `learningset`, Yoko `spiritset`, so no), glyphs only on the
  Shanoa frame, souls only on the Soma frame. In practice L2a = **the sub-weapon set**: a Getsu or Axe Armor frame
  that throws Simon's sub-weapons, a Maria frame with Richter's set. Each donor's rows: `table-bits` overlay with the
  seat bit on mask +0x22 (the offset the Nathan mod uses), or `item_slots` `characters` for a mod's own rows. The
  throw pose is the frame's (motion 239/240/222); the object, its art and its sounds are the game's.
- **L2b, another kind on the frame's B button (bridge script):** Shanoa's back glyphs, Soma's bullet souls, Alucard's
  dark magic, Charlotte's spells on a throw frame (or the reverse). Two parts:
  1. **Carrier rows** of the frame's own kind, one per donor skill, made by `item_slots` with the donor's name and
     description text and an icon (a mod's own rows, mask = the seat by `characters`). The player equips "Fireball
     (glyph)" in the frame's sub-weapon slot.
  2. **The bridge** (a shipped Lua part, `parts/bridge_cast.lua` + a data table carrier row → {kind, index, mp}):
     `hod.claim_skill{kind = frame kind, index = carrier row}` makes the cast "handled"; at `cast_fire` it calls
     `hod.cast_skill{player = p, kind = donor kind, index = donor index, level, x, y, dir}`; MP: the carrier row's own
     cost (set to the donor's), so no refund dance. Mastery: `hod.add_mastery` on the donor kind if the game counts it
     (subweapon, glyph, spirit, beast), else none.
  - **Online:** `cast_fire` comes on every machine, but `hod.cast_skill` works only in the owner's own update (nil for
    a remote p), and a handled cast makes no native object anywhere. So the donor object exists on the caster's
    machine only; other machines see the throw pose and nothing else. Until RE-S4 says how native skill objects reach
    remote machines (each machine's replay makes them through the launcher, which the native cast path suggests
    [inferred]), L2b is **owner-only**: the bridge fires where `p.is_local`, and remote copies draw a stand-in from the
    donor's art in `cast_fire` with `hod.draw` (no hits). The fix, if RE-S4 confirms replay: let `cast_skill` run for
    a remote copy inside its own `cast_fire` (the replay's frame), hits still owner-only, as native objects.
  - **Pose:** the frame's throw motion (239 etc.); the builder can remap it to a donor animation from the chosen body
    (Shanoa's cast pose on Shanoa's body) through the v1 motions file.
  - **Not for:** skills that need the donor's module states or ctrl fields: Soma's guardian and enchanted souls
    (state 39, ctrl+528 0x80 on his module), Shanoa's Magnes and glyph unions, Maria's beasts (states 38/39),
    Charlotte's charged spells (her `spell_charge` group), Alucard's mist. These are module states, not skill objects:
    a v2 question (§4) or an L3 script move.
- **Weapon glyphs (class 19) on another frame** go through the same bridge on the X button: claim the attack (an
  `input` claim on 0x20 with the frame's X group off: `whip` on Simon, Jonathan, Julius, Richter; `weapon_x` on the
  others), and `hod.cast_skill{kind = "weapon", index}` (G7b: "objects for
  some weapon indices only": RE-S1 lists which).

### 2.3 Parts list

- per frame: its B kind (from the template's 0x80 `native_off` group: `subweapon`, `spells`, `spell`, `glyphs`,
  `bullet`; Soma's is his second group); the donor sets of the same table (L2a) and the bridge list (L2b): every factory index of each other kind
  that RE-S1 marks "object only" (no module state), with its name from the game's text bank;
- per skill: the donor's MP cost and level range (the row), the art and sound resource names (RE-S2), whether a DLC
  is needed.

### 2.4 Format, recipe, UI

- **Parts file:** `"skills": {"same": [{"from": "richter"}], "bridge": [{"kind": "glyph", "index": 2, "mp": 20,
  "name_from": "shanoa"}], "x_bridge": null}`.
- **Package / mod:** `same` → `table-bits` overlays on the donor's rows (mask offset by kind, §2.1); `bridge` →
  `item_slots` items of the frame's kind with `characters` = the seat (9f30696; sub-weapon, soul, glyph, spell masks
  are all known), the bridge script and its `bridge.json` data (carrier item id → donor kind/index/mp), and a
  `claim_skill` per carrier (the loader already pre-claims mod rows "refuse" until the script loads). The text comes
  from the game's own bank at build time on the player's PC (a `text-bank` recipe reading the donor's name/description
  ids), never shipped.
- **UI ("Sub-weapon" panel):** the frame's B kind shown; "same kind" donor checkboxes; a "from other characters"
  list with a kind filter, each line greyed with its reason (needs a module state, DLC missing, RE pending).
- **Tests (offline):** bridge script on the behaviour mocks: a carrier cast answered "handled", `cast_fire` → one
  `cast_skill` with the donor kind/index/level/point/dir, nothing on a cut cast; the package's item_slots rows carry
  the seat mask and the bridge table; `same` overlays on the right tables and offsets.
- **Game checks (owed when built):** S-1 Getsu frame with Simon's sub-weapon set: equip in the lobby, throw, hit a
  penned enemy; S-2 Simon frame with a carrier for one of Shanoa's back glyphs: the throw pose, the glyph object at the
  hand, hits, MP spent once; S-3 the same on a stage where no Shanoa is present (resources, RE-S2); S-4 a Soma bullet
  soul on a whip frame; S-5 online (two machines): before RE-S4's fix the remote machine sees the pose and the stand-in drawing, hits on the owner only; after it, both see the object.

### 2.5 Owner and order

L2a first (data only). L2b's bridge script is shipped Lua in the tools (`tools/charhost/parts/`), not compiled, so
it obeys the no-compiled-mod-code rule; the builder copies it into each mod.

### 2.6 Open RE (L2b)

- **RE-S1, which factory indexes are "object only".** For each kind (soul 0-0x33, glyph 0-3 in the factory, spell
  0-0x16, dark magic 0-4, spirit 0-2, beast 0-4, weapon), whether the factory's object reads the caster's module
  state or ctrl fields beyond the base player (a soul that sets ctrl+528 bits, a glyph that waits for a union, Heal
  that reads Charlotte's charge). Read the factory 82487EF8's per-kind constructors (the byte table 0x821DF3A0 → the
  per-kind jump) and the objects' first update. Output: a `bridge_ok` table in the tools.
- **RE-S2, skill resources per stage.** `hod.cast_skill` returns nil when the skill's resources aren't loaded. Who
  loads them: the stage start's per-player equipment preload (`sub_82459E30` keeps saved items; trace what it loads
  per equipped skill) or the cast itself? If it is per equipped row, a carrier row of another kind won't load the
  donor's art: the bridge then needs a preload call (a new `hod.preload_skill(kind, index)` over the same loader, or
  `hod.preload_shot`, which is spec only and not built yet, if the skill objects are shots in its catalogue). Check at the same time whether
  a second player who *is* the donor character loads them anyway (it would make S-2 pass only in co-op).
- **RE-S4, skill objects online.** Does a remote player's replayed cast make the native object on each machine
  (the launcher 8244CA98 runs in the replay, as `cast_fire` reaching remote copies shows), and who resolves its hits
  there? Read the replay path into 8244CA98 and the skill object's hit owner check. Decides whether the engine may
  allow `hod.cast_skill` for a remote copy inside `cast_fire`.
- **RE-S3, equip screen words per kind.** Which def +0x2C word shows which item kind (sub-weapon, soul, glyph, spell)
  per frame, so carrier rows of the frame's kind appear in its own slot (Simon: words 2-11, 14).

## 3. L3: moves written as scripts (a library)

**Status (2026-12-05): first batch built.** The seven moves (dash_tackle, slide, backdash_triple, dodge_roll, uppercut,
ground_pound, counter), the runner, `movelib.py` and the Moves panel are in `tools/charhost/moves/` (README there).
Tests: `test_movelib.py` and `moves/offline/engine.cmd` (the real Lua engine). Counter uses a time window after the
`hurt` event, because `hurt_react` is refused on hosts.

### 3.1 What the engine gives a script move today **[code, built]**

- **Script states:** `hod.state{id, enter, update, exit, display, motion, cancel}` takes one of the frame's free
  slots (Jonathan 9, Richter 10, Julius 11, Alucard/Charlotte/Soma 13, Shanoa/Maria 14, Simon/Getsu/Axe Armor/Yoko 16)
  **[data: templates' `states.slots`]**; `hod.set_state` enters it through the game's next-state field (hurt, death
  and landing still win); online, a state record plays `display` on remote copies. **Host frames only**: a base-game
  character has no script states (equipment moves there are the modifiers below).
- **Movement inside a script state:** `velocity.x/y` (±3000 px/s) writable in the owner's update; `move.*` fields;
  `hod.facing`, `hod.grounded`; terrain `hod.wall`, `hod.floor_push`, `hod.ceiling_push` (`hod.floor_below` is spec only, not built: moves use `floor_push`).
- **Look:** `motions` data (named motions over the body art, speed, loop) and `hod.play_motion`; `hod.motion_map`
  (per-frame remaps); `hod.body_history` (after-images); `hod.draw`.
- **Hits:** `hod.strike` (box, power, `key`/`repeat`, follow), the `hit` event, `p.atk` (the weapon's attack value).
- **Defence:** `hurt` answer `{cancel = true}` (i-frames by script), `hurt_react` → a script state.
- **Input:** the `input` event (held / pressed / released, `consume`), `held` rules (data), `commands` (the martial
  query table, data), `native_off` groups.
- **Cost:** `hod.spend_mp` → bool, `hod.restore_mp`.
- **Native-move modifiers (any character, also stock):** `air_jumps` (0-3), `backdash` (percent), `kick` (dive kick
  vx/vy scale), `can_kick` (Charlotte/Yoko kick), `air_backdash` (one per landing), `jump`, `speed`; the Down + Jump
  rule with air jumps left (Equipment moves 3).
- **Worked examples:** the Nathan host's Tackle (`proof-nathan-host/main.lua`: a dash with a following strike,
  wall stop, brake), `held_spin` (data-only hold), `equip_moves`, `thrown_subweapon` (cast_fire actor).

### 3.2 The library (first set)

Each move is one Lua file + a JSON header in `tools/charhost/moves/<id>/` (`move.lua`, `move.json`), loaded as a
module by a small runner the builder adds to the mod. A move declares what it needs; the builder checks it against
the frame and body.

| Move | Kind | Trigger (default) | Built from | Ready? |
|---|---|---|---|---|
| `dash_tackle` | script state | double-tap forward | the Tackle (proof-nathan-host), generalised: speed, length, power scale | **yes** |
| `slide` | script state | Down + Jump on the ground (`input` claim, consume) | vx burst + brake, low-profile body motion (its art's boxes make it low), optional strike | **yes** (the hurt box follows the art: needs a crouch-height animation in the body) |
| `backdash_triple` | modifier + count | the native backdash | `backdash` modifier + a counter in `after_update`; a 4th within the window refused by `input consume` (only Richter's template has a `backdash` group) | **yes** |
| `dodge_roll` | script state | RB / a free button | vx, `hurt {cancel}` for N frames, roll motion | **yes** |
| `uppercut` | script state | Up + X (input claim; that press `consume`d, so the frame's X group stays on) | vy up, a following strike, `play_motion` | **yes** |
| `ground_pound` | script state | Down + X in the air | vy down fast, a strike on landing (the `land` event) | **yes** |
| `dive_kick_angle` | script state | Down + Jump in the air (after the native gate) | a kick at a chosen angle and bounce, for frames that want a different kick from the native one | after G-1 |
| `wall_jump` | script state | Jump against a wall in the air | `hod.wall`, vy/vx | after G-1 |
| `glide` | script state | hold Jump in the air | vy capped | after G-1 |
| `charge_shot` | script state + shot | hold X, release | charge timer, `hod.cast_skill` (any skill object) or `hod.spawn_shot` | after G-3 |
| `counter` | script state | X right after a hurt | `hurt_react` → state, a strike | **yes** |
| `air_dash` | script state | Forward + RB in the air | vx, vy 0 for N frames | after G-1 |

The seven "yes" moves are the first batch; the ones marked "after G-x" wait on the gaps below.

### 3.3 How a move plugs in

- **Header (`move.json`):** `{"id", "name", "kind": "state"|"modifier", "trigger": {...}, "params": {name: {default,
  min, max}}, "motions": [names the move plays, each with a fallback native id], "slots": n, "groups_off": [the
  frame's native_off groups it needs, e.g. "backdash"], "frames": "any"|[list], "air": bool}`. `groups_off` names roles, not group names: `"x"`, `"y"`, `"b"`,
  `"backdash"`; the builder resolves each from the frame's `native_off` (X is `whip` on Simon, Jonathan, Julius and
  Richter, `weapon_x` elsewhere; only Richter has `backdash`), and a role the frame lacks falls back to `consume`.
- **Parts file:** `"moves": [{"id": "slide", "params": {"speed": 1.4}, "trigger": "down+jump", "motion": {"slide":
  34}}]`. `motion` maps the move's names to animations of the chosen body (the builder suggests the closest by
  native id; same picker as v1's stand-ins).
- **Mod:** the runner `parts/moves_runner.lua` requires each chosen move's file, passes its params, and registers its
  state(s) and its input rule; the move's `motions` go into the motions data file (≤128 with the body remaps; the
  builder counts). Slots: the sum of the moves' `slots` ≤ the frame's K, checked in the builder (the proxy also
  refuses more than K at load).
- **Triggers** are one shared input dispatcher in the runner (so two moves never claim the same press); a clash is
  refused in the builder.

### 3.4 UI, tests, game checks

- **UI ("Moves" panel):** the library as cards (name, trigger, a short loop of the body's chosen motion via the
  Character Viewer's preview), a slot meter ("7 of 9 slots"), per-move params as sliders inside their ranges, the
  trigger dropdown, the motion picker; moves the frame can't take are greyed with the reason.
- **Tests (offline):** each move on the behaviour mocks (`tools/hodproxy/tests/harness`, the host-character mock used by
  `test_bh_char`): the trigger enters the state, the velocity/strike sequence over N updates, exit restores idle, hurt
  wins, online `display` path; the runner's clash check; the builder's slot and motion counts; the WASM parity check is
  not needed (moves ship as Lua; a WASM move later uses the same imports).
- **Game checks (owed when built):** M-1 each first-batch move on the Simon frame (16 slots) and the Jonathan frame
  (9) in chapter 1, penned enemies for the hitting ones, fast frame sequences for movement; M-2 slide under a low
  gap (the body's box); M-3 dodge roll through a projectile (no damage, one log line per cancel); M-4 two players with
  the same mod online (state records).

### 3.5 API gaps (what the later moves need)

- **G-1, air control inside a script state [RE + game check].** Does the native gravity and air drift still run while
  a script state replaces an air state's update (state 16's update is gone, so is its gravity step)? If not, every air
  move must integrate gravity itself (fine but each re-implements it) and landing (the `land` event exists, but does
  the native landing transition fire from a script state?). Read: the base class's air update (state 14/16's update
  in Jonathan's module, rva from JONATHAN_TEMPLATE_RE §4) for the gravity step and the landing check. Then either
  document "script air states integrate their own gravity" or add `hod.state{physics = "air"}` (the engine runs the
  native air step before `update`).
- **G-2, `hod.invulnerable(h, seconds)`** is in the spec (§5.x) but not built (no hit in tools/hodproxy). The
  `hurt {cancel}` answer covers damage; the native flash and knockback skip are not covered. Low priority.
- **G-3, held-button release timing for charge moves.** `input` gives `released`; a charge move also needs the held
  time across a state change (script keeps it in `hod.vars`: fine). No engine gap; listed so the move is written
  that way.
- **G-4, `hod.input.combo`** (spec §I) is not built: moves with a two-button trigger that the native code also reads
  (Down + Jump) rely on `consume` order instead. Fine for script states; a gap only if a move wants to *delay* the
  native read.
- **G-5, script states on stock characters.** Not offered (no slots; base-game characters stay vanilla outside custom
  chapters). The builder makes host characters only, so this is not a gap for L3.
- **G-6, attack speed and enchant on scripted strikes.** `hod.strike` power is the script's; the game's weapon
  modifiers (attack speed, element enchant) don't apply. A move that should scale with the weapon uses `p.atk` and the
  `attack_speed` modifier's value (readable as a stat?) [to check in bh_rules_api.h].

## 4. v2: moves from another character's module (fit with the template session's research)

**Status (2026-12-05):** the v2 probe is in `CHARACTER_PARTS_DESIGN.md` §9 (65a9097): in the game, Simon's state 23
ran on a Soma frame from engine slot 45 for about 0.33 s with no crash, Simon's module loaded mid-stage by the game's
own loader (it needs ctrl+0x260 set). Picture, damage, remap, unload and online are not tested yet.

The template session is researching whether the proxy can dispatch a state to another loaded module (e.g. Shanoa's
Magnes state on a Simon frame). How these plans fit, whatever that research finds:
- **One list in the parts file:** `"moves"` entries are either `{"id": <library move>}` (L3) or, in v2,
  `{"native": {"from": "shanoa", "state": 37}}`. Both use the frame's free slots, both use the same slot meter and
  motion picker. A v2 move that the research can't make safe stays out; an L3 script version can stand in.
- **What v2 would add to L1/L2:** the frame-bound items above (Soma's guardian souls, Shanoa's Magnes and unions,
  Maria's beasts, Charlotte's charged spells, Alucard's mist, a class the frame's swing can't handle) are all module
  states. If v2 can borrow a donor state, they move from "not for" to "v2"; if not, they stay L3-scripted
  approximations.
- **What v2 can't change:** a borrowed state still reads its own module's ctrl fields and vtable entries
  (284/288 shared, 4 not; the donor's ctrl layout beyond the base); the item masks and art paths are still per row
  and seat (L1/L2's data parts apply unchanged). So L1a, L2a and L3 are needed whatever v2 finds.
- **Coordination:** the template session owns `CHARACTER_PARTS_DESIGN.md` and v2; this file owns L1-L3. A v2 result
  goes into that file's own section; this file's §4 then points at it.

## 5. Owed RE, by who should read it

| Id | What | Where to read | Blocks |
|---|---|---|---|
| RE-W1 | weapon class → swing branch, unknown-class behaviour, per module | each module's state 23-25 enters; exe 82450C88 kinds 0/1 | L1b |
| RE-W2 | weapon object frame step vs body frame | 824699B8 and its caller | L1 frame-count check |
| RE-W3 | extra weapon parts per module | entry 152 answers r5 != 0; 82464070's components | L1 per-frame `needs` |
| RE-S1 | factory objects that read module state | 82487EF8, table 0x821DF3A0, per-kind constructors | L2b list |
| RE-S2 | who loads a skill's resources on a stage | sub_82459E30's per-item loads; the cast path | L2b on stages without the donor |
| RE-S4 | skill objects on remote machines (replay) | the replay path into 8244CA98; the object's hit owner | L2b online |
| RE-S3 | equip screen word per item kind per frame | def +0x2C (HOST_CARDS_RE G-c) users | L2b carrier rows shown |
| G-1 | gravity/landing inside a script air state | base air update (state 14/16) | L3 air moves |

All are Opus RE (engine semantics); the inventories around them (listing rows, names, art files per donor) are
Sonnet work.

## 6. Build order

1. **L3 first batch** (`dash_tackle`, `slide`, `backdash_triple`, `dodge_roll`, `uppercut`, `ground_pound`,
   `counter`): the move folder format, the runner, the builder's Moves panel, mock tests. No RE.
2. **L2a** (same-kind sub-weapon sets) and **L1a** (same-class weapons, Soma ↔ Alucard shared classes): parts file
   keys, overlays, builder panels, tests. No RE.
3. RE-W1..W3, RE-S1..S3, G-1 (one Opus RE session; Sonnet helpers for the per-module inventories).
4. **L2b** bridge (after RE-S1/S2), **L1b** (after RE-W1), L3's air moves (after G-1).
5. v2 entries in `moves` when the template session's research says which donor states are safe.

Game checks per step as listed (CP-1/CP-2 from v1 first, since every later check sits on a working v1 build).
