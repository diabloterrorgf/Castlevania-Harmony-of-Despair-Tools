# Build a template: characters from parts (design, 2026-12-05)

**Status 2026-12-05:** v1 built and tested offline: `tools/charhost/charbuild.py` (parts → .hodmod, the page's routes),
`tools/hodlib/hostparts.py` (the recipe kinds `host-body-art`, `host-voice-bank` in `resrecipes`), the page
`/charbuild` (`tools/editor/static/charbuild.{html,js}`, linked from the Characters page; Mod Loader POST
`/api/charbuild/*`). Tests: `tools/charhost/test_charbuild.py` (all 12 frames assembled, seat 13 and re-seat 14),
`tools/modloader/test_charbuild_page.py` (headless Edge, `run_suites` `py:test_charbuild_page`). CP-1 and CP-2 PASS in the game
(2026-12-05, §8; voices not heard). Mixing moves (v2): a probe borrowed Simon's attack state onto a Soma
frame in the game; it works with conditions, see §9.
**v2 built 2026-12-05 (game check 1 PASS: Simon's whip enters, swings and hits on a Soma frame):** the proxy's `"borrow"` host key (spec v0.31) and the
builder's native-move picker (`tools/charhost/nativemoves.py`); Simon's whip first, three more untested.

The user's idea: "a 'Build a template' based on all the
parts characters have", so a modder makes a custom character by picking parts from the 12 base characters instead of
starting from one fixed host template. Inputs: `CHARACTER_HOST_DESIGN.md` (§2-§3, §12g-§12k), the twelve
`*_TEMPLATE_RE.md`, `tools/charhost/templates/*.json`, `tools/hodproxy/charhost_templates.h`, the behaviour spec
v0.23/v0.29 (H5-12..H5-17, named motions), `CHARACTER_VIEWER_DESIGN.md`. Tags: **[code]** read in the modules or the
exe, **[data]** read in the player's files (Wrexxial v0.6.0 install, 2026-12-05), **[inferred]**.

## 1. Answers in short

1. **A host template is one character's module, and it can't be split.** Everything a character *does* (which states
   exist, how X swings, the sub-weapon throw, souls / glyphs / spells / commands / MP skills, the hurt table, the
   number of script slots) is code in that module, wired by its init and its 288-word vtable. The proxy only patches
   fixed-length bytes (id, names, one vtable word) and hooks named functions; it can't move a function from one
   module into another, and a mod can't bring code (CS-4). So the "moveset" is picked as one piece: **the frame**.
   (v1. Since then, §9 showed that a single state of another module can be put into a frame's slot without moving
   code: a v2 step, with conditions.)
2. **Everything else a character *is* lives in data, and that mixes freely:** stats (the def record), movement tuning
   (the engine's `move` fields), the **body art with its hurt boxes**, the **voices**, the name, portrait and menu
   art. These go through the package (recipes run on the player's PC) and the host entry's data files, with no code.
3. **So "Build a template" builds a character, not a template file.** Templates stay read-only data shipped with the
   tools (design §3.3: mods can't add templates). The builder's output is a normal host character mod (`.hodmod`:
   `characters`, one package, a `behaviour` host entry), the same shape as `make_test_character.py`'s, except that
   it carries **recipes, never the game's files**, so it can be shared.

## 2. What a "part" is in the host engine today

| Part | Where it lives | Mixable across characters? |
|---|---|---|
| Native states: walk, run, crouch, jump, double jump, backdash, slide, ladders, hurt, death, revive | base class code (284 of 288 vtable words match between modules **[code]**, Jonathan RE §2), but *which* states a character has and which Try* each update calls is the module's init and vtable | **No** (the frame) |
| X attack (whip / sword / fists / ...), its swing states 23-25 and motions | module (state 23's kind 0; Soma's weapon types; Jonathan's whip 187) | **No** (the frame) |
| Sub-weapon throw (pressed 0x80, motion 239/240/222) | exe 82450C88 + module states | only frames whose template has a `subweapon` group: Simon, Maria, Julius, Jonathan, Richter, Getsu, Axe Armor |
| Specials: souls, glyphs, spells, commands 37-40, MP skills, beasts, Alucard's spells | module code (`native_off` groups name them) | **No** (the frame); turn off with `native_off` |
| Hurt reaction | module TryHurt + 13-byte table | **No** |
| Script slots (K free states for Lua/WASM moves) | module states the template reserves | per frame (9-16) |
| Stats: HP, MP, stat bytes, text ids | def record (`def-clone`, fields `"clone": "mod"`) | **Yes** |
| Movement: walk speed, jump velocity, gravity, air jumps | engine `move` (scales of body+316, jump+28, ctrl+708; the engine's air-jump counter) | **Yes**, as numbers. All 12 stock values are the same (90.0, −290.0, 580.0, one air jump **[code]**, templates' `fields`/`move`), so "Alucard's walk" = "Jonathan's walk": the part is a scale, not a donor |
| Body art (+ its hurt and attack boxes) | the body .opd, its pages and palette at the frame's placeholder (`chost/p_body.opd`, seat_names), the def's model folder | **Yes**: §3 |
| Motion → animation table | module table (268 × 8 bytes), the proxy's named-motions remaps write each player's copy (H5-12..15) | **Yes** (the remaps): §3 |
| Voices | the frame's patched bank `VX_CH{seat}` and cue prefix `VX_C{seat}_` (Simon: one cue `VX_CH{seat}_DAM`) | **Yes**: §4 |
| Weapon row and weapon art | the frame's equipment row + `host-weapon-art` | v1 keeps the frame's own. Another character's weapon only where the swing code fits the row's class and the art has the clips the frame draws (§7) |
| Sub-weapon / soul / glyph *set* (which rows the seat's bit opens) | table-bits overlays (`equipment.bits_overlays`) | later (§7): another character's rows on a frame with the same kind of button |
| Name, bio, short name, portrait, select and status art | def text ids (+0x08/+0x0C/+0x10: the package banks' groups 6 full name, 7 biography, 8 short name, which the game draws as the player's label at the top left in menus and stages; the templates' "title_text"/"bio_text" names are the biography and the short name), text banks, `character-menu-art` | **Yes** |
| Scripted moves (Lua/WASM script states) | the mod's scripts, the engine | **Yes** on any frame with free slots: a library of script parts is a later step (§7) |

## 3. Body art from another character **[code] [data]**

- **Motion ids are one vocabulary across the 12 modules.** Each module's table has 268 entries (motion id → animation
  index in its own body .opd, 0xFF = none). The ids the base class writes mean the same action in every module: ids
  0, 2, 6, 9, 11, 12, 17, 20-22, 24, 28, 31, 32, 34, 35, 38-40, 42, 45, 46, 50, 54-56, 64, 65, 70, 236-238 and 252 have an
  animation in **all 12** tables **[data]**. Used ids per module: Simon 52, Soma 134, Maria 73, Charlotte 80, Shanoa
  104, Julius 69, Jonathan 79, Alucard 104, Yoko 84, Richter 75, Getsu 53, Axe Armor 48.
- **So a body from character D on frame F** = D's body .opd, pages and palette copied (byte for byte, on the player's
  PC) to F's placeholder folder, plus a `motions` data file of remaps `{"action": m, "anim": D[m]}` for every motion
  id m that F's table uses. Ids F uses and D lacks (F's own attacks and specials, e.g. Jonathan's whip 187 on
  Alucard's art) get **a stand-in**: D's animation for the closest id D has in the same id group (the base rule's
  groups, `75-196`), else D's stand (id 0). The builder shows these, and the modder picks any of D's animations.
- **Risk [inferred]:** the exe's animation lookup (`8244A250`) has fixed overrides for some motion ids below 0x4A (spec
  H5-12). If one of them picks an animation index without the table, that motion shows the donor's animation at that
  index, not the remap. CP-1 looks for it.
- **Limit:** at most 128 entries in a motions file (bh_mod.h kMaxCharMotions). Only the Soma frame uses more (134):
  the remaps whose id D has come first, then stand-ins by id; the rest keep F's index (shown as "not remapped").
- **Same art on its own frame** = no remaps (the frame's own stock table).
- **Names:** the copies keep their own page and palette names (byte-identical copies may share names with the stock
  character, design §12j), and the body itself goes to the seat's own `p_ch{seat}.opd` (the name cache, §12j).
- **Hurt boxes** come from the art's frames (`PLAYER_DEFAULT_HURTBOX.md` for frames without one), so they follow the art.
- New recipe kind **`host-body-art`** `{"from": <character>}` (game-only, like `host-weapon-art`): reads the donor's
  body path from its template (`body_sprite.stock`, `module.path`'s package for DLC characters), checks the module's
  sha (the version the motion data was made from), copies the .opd and every page and palette it names into the
  package's placeholder folder. Its outputs are the placeholder body (`chost/p_body.opd` or `ch/p_body.opd`, the
  frame's) and the page names, which `seat_names` then moves to the seat's folder.

## 4. Voices from another character **[code] [data]**

- The frame's module asks for cues by index through its own voice table, names patched from `VX_<ABC>_<suffix>` to
  `VX_C{seat}_<suffix>` (§12 patch `voice_cues`), in the bank `\data\sound\VX_CH{seat}` (en) / `VXJ_CH{seat}` (ja).
- The ten voiced characters' suffixes are one set (ATK1-4, DAM1-4, OUT1-2, RECOVER, PROVOC, CONDITION, FINISH1-2,
  ETC1-n, WAZA01-n, START/ANSWER_WAZA, CHAT_01-09, partner names, REVIV(E)_FROM/TO, SELECT...) **[data]**; Simon's
  module names one cue (DAM); Getsu and Axe Armor have no banks.
- New recipe kind **`host-voice-bank`** `{"from": <character>, "host": <frame>, "seat": n}`: the donor's two banks
  (en, ja) read from the player's game, each cue `VX_<ABC>_<suffix>` renamed to the frame's cue name for that suffix
  (Simon frame: `VX_CH{seat}_DAM` ← the donor's DAM1), every other cue kept; the sound bank's wave bank name and the
  wave bank's own name set to the seat's bank name (`VX_CH13`). Same-length or longer names are fine: the sound bank
  is written again (`xact.write_soundbank`), the wave bank only gets its name. Seat-aware: `modpackage.reseat`
  passes the new seat (the `"seat"` param), so cues follow a re-seat. Outputs at the frame's placeholder names
  (`data/sound/VX_CH.xsb/.xwb`, `VXJ_CH.*`), moved by `seat_names`.
- A suffix the donor lacks plays nothing (as a stock bank without that cue).

## 5. The parts file (`hod-charparts/1`), for the builder and the sibling tools

One JSON the builder page edits and the server turns into a mod; the Character Viewer can show it, and the one-click
ROM character (Reserve 8) can fill `body` / `voice` from a ROM recipe instead of a base character later.

```json
{"schema": "hod-charparts/1",
 "name": "Vlad", "seat": 13,
 "frame": "jonathan",
 "stats": {"hp": 320, "mp": 120},
 "move": {"walk_speed": 1.2, "jump_velocity": 1.1, "gravity_scale": 1.0, "air_jumps_max": 2},
 "body": {"from": "alucard", "pick": {"187": 12}},
 "voice": {"from": "alucard"},
 "native_off": ["mp_skill"]}
```

- `frame`: one of the templates the proxy knows (`charhost_templates.h`), and whose module the player has.
- `stats`: any of the frame's def fields marked `"clone": "mod"` (HP, MP, stat bytes); the page offers each base
  character's values as presets (the templates' `def.fields` stock values).
- `move`: the frame's `move` keys inside their ranges.
- `body.from` / `voice.from`: one of the 12 (voice: the ten with banks). Left out: the frame's own (the stock art is
  then copied with no remaps; the stock bank gets the cue rename).
- `body.pick`: the modder's choices for the stand-ins, `{motion id: donor animation index}`.
- `native_off`: the frame's groups.

## 6. Output

`tools/charhost/charbuild.py` turns a parts file into a `.hodmod` (manifest + a tiny Lua script + the motions data +
a placeholder portrait), checked by `hodmod.build_patch`; the Mod Loader adds it like a dropped file. The package:
`def-clone` from the frame with the stats, the frame's weapon row (`equipment.package_make`), `character-menu-art`,
`host-body-art`, `host-voice-bank`; `seat_names` on. The behaviour host entry: `host`, `scripts`, `motions`, `move`,
`native_off`. Nothing of the game is in the file.

## 7. Not in v1 (needs more RE or a game check first)

- **Another character's weapon row** on a frame: the swing state reads the row's class and the art must have the
  clips that frame draws (Julius's chain needs p_wpa9's 9 clips, §12k). Next step: a table of row class → frames
  whose state 23 accepts it, read in each module.
- **Another character's sub-weapon / soul / glyph set**: table-bits overlays for the donor's rows on frames with the
  same button kind; the def's sub-weapon list (mode, count, ids) is per frame.
- **Script-part library**: ready Lua script states (dive kick, a dash, a projectile) that any frame with free slots
  can take; each needs its motion names in the chosen art.
- **Mixing two characters' art in one body** (e.g. Alucard's body with Jonathan's attack animations): one .opd per
  body, so this needs an .opd merge (opd.append) and new page names.
- **Plans for these (L1 weapons, L2 sub-weapons / souls / glyphs, L3 script moves) are in
  `CHARACTER_PARTS_LATER_STEPS.md`; moves from another character's module (v2) are in §9 here.**

## 8. Owed game checks

- **CP-1** a mixed character in chapter 1 (frame Jonathan, Alucard's body and voice, changed HP/MP and walk): the body
  draws Alucard in stand, walk, jump, fall, crouch, hurt; the whip motion shows the stand-in; voices play on attack
  and damage; HP/MP show the set values.
  **PASS 2026-12-05** (game copy, seat 13, chapter 1, HEAD proxy with pad-message-box on): HP 320 / MP 120 shown and
  in memory; the pad timeline ran stand, walk, jump, crouch, X (state 23), down+X, air X, the sub-weapon (26) and a
  hurt (28; HP went from 320 to 283 over the run) with no crash; the close-up shows Alucard's body on the Jonathan frame. Not checked: the
  voices (no sound capture; the bank file was redirected, 8 files) and the whip stand-in frame by frame.
- CP-2 the same at seat 14 (re-seat moves body and voice names).
  **PASS 2026-12-05 (re-seat, at seat 12):** with two seat-13 builds on, the Mod Loader moved Vlad to seat 12;
  its files came out with seat-12 names (`p_ch12.opd` with Alucard's textures, `VX_CH12`, `player_test12.def`,
  `dllTest12`), and it played chapter 1 with HP 320 / MP 120 and every move, no crash. Not seen: its body on
  screen, the voices, seat 14 itself.

## 9. Mixing moves (v2): another character's state on a frame (2026-12-05)

The user asked: "Why not, we can hook whatever right?" §1 point 1 said the moveset can't be mixed. **That is too
strong. A single move from another character's module can run on a frame: a probe ran one (Simon's whip state on a Soma
frame, about 0.33 s) in the game.** It is not
free: each borrowed move needs its own fields and its own table entry, and online needs more. What the template
session's v1 says still holds for v1: the builder picks one frame and doesn't borrow moves yet.

### 9.1 What was found **[code]**

All 12 player modules share one base class. Their ctrl is 840-848 bytes with the same layout, their ctrl vtable has
288 entries of which 13-24 are their own, and they have the same 54 state slots at ctrl+0x5C. setState is the same
code (entry 86, writes ctrl+580/588), and so is the dispatch that picks a slot's object (vtable words 0-2 enter /
update / exit, +4 the ctrl). So the slot table *is* the dispatch: putting B's state object in one of A's slots makes A
run B's code for that state. No new hook is needed.

What a borrowed state still depends on, by a scan of every state's handlers in all 12 modules (depth 3):
- **Ctrl fields B's own code sets.** Simon's state 23 enter reads ctrl+0x260, the attack kind, not a whip level (0: whip swing, motion 187; 1-5: motion
  239 plus a weapon call, 2-5 being sub-weapon throws; 6: not attacking, does nothing). Simon's whip level isn't stored:
  `8244D4E8` recomputes it from his summed sub-weapon mastery levels (`work/simon_whip_1206/FINDINGS.md`). Soma's ctrl holds 6 there, so the borrowed swing did nothing until the
  field was set (§9.2). Each borrowed state needs a list of such fields and values.
- **The ctrl tail past 840 bytes:** Jonathan, Julius and Richter 23-25 use 0x348; Richter 37-39 use 0x349/0x34A. A
  frame with an 840-byte ctrl needs a bigger one (the frame clone's factory size).
- **Entries B calls on the ctrl that A has its own code for**, such as the voice picker (279) and the character id
  (144/287). These run A's code: B's attack plays A's voice cue, and id checks take A's path.
- **Transitions to B's own state ids:** Jonathan 23-25 → 43, Julius → 39/40, Richter → 42, Shanoa → 37, Maria
  38 ↔ 39, and 23 → 23 combos. On A these land in A's states, so they need a remap while in a borrowed slot. The
  frame clone's setState is already hooked per seat (held rules), so the remap can live there.
- **Resources B's init loads:** weapon art, weapon rows, shot classes, sounds. These were not probed: Simon's
  attack kinds 1-5 (sub-weapon throws) make a weapon object, the plain whip swing doesn't.
- **Motions:** B's motion ids must exist in A's motion table and art. charbuild's remap already handles this for
  bodies.
- **No private vtable entries and no ctrl tail use** (the scan doesn't count ordinary ctrl fields or resources, so
  these still need checking): Simon 23-27, Yoko 23, Axe Armor 23, Charlotte 23. Simon 23 still needs ctrl+0x260.

### 9.2 The probe (game, 2026-12-05, a scratch proxy build, not committed)

On seat 13 (Soma frame, Simon body), after the engine's slot set-up, the probe did the following through the game's
own functions:
1. It took Simon's module path from the character table record (id 10, `DLC00:\data\player\dllSimon.dll`) and loaded
   it mid-stage with the game's loader (`826565F0`, XexLoadImage). This is the same call the stage start uses for
   the party and the game uses for enemy DLLs.
2. It ran export 1 (the module's factory, with the game's allocate / free) to set Simon's allocator words.
3. It allocated a Simon state object, ran Simon's state-23 constructor on **Soma's** ctrl, set Simon's state vtable,
   and stored the object in one of Soma's slots.

Results:
- Load, factory and constructor all ran (log: handle `3011C000`, export `828CCA1C`, allocator word set, object built).
- **Slot 29** (empty on Soma before the probe): back to idle in the same update. That run had ctrl+0x260 = 6, so
  Simon's enter did nothing (as in slot 45 below): **slot 29 is not really tested**, and the low free ids are open.
- **Slot 45** (one of the engine's script slots, 40-52): the state is entered. With ctrl+0x260 = 6 (Soma's value),
  Simon's enter does nothing and the state ends at once. **With ctrl+0x260 = 0, the borrowed whip state ran for about
  0.33 s and went back to idle by itself, with no crash.**
- Not seen: the picture (the screenshot crop missed the player), the hit box and damage, and online.

### 9.3 What works and what doesn't

| Question | Answer |
|---|---|
| Can the proxy dispatch a state to another module? | **Yes:** the donor's object goes in a slot. Engine script slot 45 worked; the frame's free low ids are untested (§9.2). |
| Can several modules be loaded for one player? | **Yes:** the game's loader loads a module nobody plays mid-stage, and its factory sets its allocator. Unloading it at stage end is still to do: by the code, stage end only unloads the party's modules (not tested). |
| What does the game do with a module that isn't picked? | Nothing: its code runs only through the borrowed slot. |
| Does it run cleanly? | The enter and update ran with the field set, and the state ended by itself. Expected but not tested: the picture, the hit box and damage, transitions to other states (remap), and the unload. Calls to the donor's own ctrl vtable code (voices, id checks) run A's version, by the code. |
| Online | Not tried. PAMA carries the owner's state; if the guest's copy enters the same slot id from it (to be checked), the guest needs the same mod, the donor's module (a DLC character needs that DLC), and the same set-up on remote copies. |
| Rules | Generic engine only (character id, state id and field values are data); calls the game's own loader, factory and constructor; no exe changes; nothing mod-specific in the proxy. |

### 9.4 Cost

1. **Engine** (charhost.h, one Opus session): a host entry key such as `"borrow": [{"from": "simon", "state": 23,
   "slot": 45}]`. It needs to:
   - load each donor at set-up and keep a stage refcount;
   - unload donors at stage end (find the game's unload call);
   - build the donor objects in the engine's slots;
   - set the donor's field values on enter and restore them on exit;
   - remap the donor's own transitions;
   - grow the ctrl for tail users.

   Spec and API version bump; the builder's `"moves"` list takes `{"native": {...}}` (CHARACTER_PARTS_LATER_STEPS.md §4).
2. **A table per donor state** (RE, Opus): the fields its code reads that its own init set, its motions, transitions
   and resources. It should be cheaper for the states with no private entries (§9.1, fields still to scan) and harder for
   souls, glyphs and spells (Soma, Shanoa, Maria, Charlotte), whose init loads data and shot classes.
3. **Game checks:** each move offline, then one online pair. Moves that fail stay as L3 script stand-ins.

Estimate: one engine session and one review, plus about half a session of RE per donor character for its attack
states. The souls, glyphs and spells are open-ended until their resources are read.

### 9.5 Why borrowed weapon attacks did no damage (RE, 2026-12-05) **[code + GT logs]**

GT-1b: Charlotte's and Axe Armor's 23 entered and played but dealt no damage; Simon's whip "worked". The timelines
(work/game_testing/results/GT-1b, GT-1a/drv) show otherwise: **every** borrowed 23, Simon's too, stays in its slot only
4-6 frames, and Simon's whip hit once in 6 tries (v2_l12) and 0 in 8 (v2_l10), the first hit after a plain X. The
donor didn't matter: Charlotte 23, Axe Armor 23 and Simon 23 run the same base attack code (enter reads ctrl+0x260,
6 none / 0 weapon; vt5 sets the motion ctrl+0x248; the update calls ctrl+0x60, the idle state's input and cancel
update, unless the lock ctrl+0x255 is set; phase ctrl+0x264 1, 2, then 3 at the reset).

The game's own attack doesn't start in the state. TryAttack (82450860), once the ctrl took the attack (entry 112),
writes the player's **attack record**: +2476 = kind, the attack direction 82451610, +2736 = kind, +2728 = 1, +2496 = 0
(or +1 in a combo). The rest of the game runs from that record:

- the player update (824470B8, local player) sets the ctrl's lock (entry 113, ctrl+0x255) only while +2476 is not 6,
  so with no record the state's update reads the input and cancels the swing at once (the 4-6 frames);
- the weapon swing (82450FA8) runs only while +2476 < 2: at phase 1 it renews the swing's hit record (+2480-2492, the
  key 8246C098 dedupes hits by) and builds the weapon object from the equipment (+2504); at phase 3 it sets +2476 = 6;
- the box builder (8244A450) takes the weapon path's damage from the weapon item at +2504[kind != 0].

A state entered by `hod.set_state` skips TryAttack, so +2476 stays 6: no lock (the swing is cut), no swing driver (the
hit record is the last real attack's, so the target's repeat immunity eats the hit). Remote copies take +2476 from the
owner's PAMA record (824626F0); the hurt path (8244E488) and the return to idle (82447D40, next 1 with +2476 0) put
it back to 6.

**Fix (spec v0.31 `"attack"`, built, not game-checked):** an optional borrow key `"attack": 0 | 1`; the enter thunk
does TryAttack's record writes and the direction call on this machine's player before the donor's enter (the order the
game uses: record first, then the state change). Generic: no per-character code, the game's own swing, lock and hit
code then run. nativemoves.py sets `"attack": 0` on its four 23 entries. Side effect: the swing is the host's equipped
weapon (its damage, and the weapon object may draw); the donor's own weapon art is still not loaded (§9.3). Game check:
spec v0.31 B8.
