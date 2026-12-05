# Character Viewer: design (2026-12-03)

The user: "Add a Character Viewer tab to ML. Show all the states a player can be and their animations. Idle,
different attacks, etc. Allow sound. Show hit and hurt boxes. Option for different game framerates. Let it work for
custom characters too based on their lua/wasm. This will eventually be built into a character maker."

Decided on Opus (coordinator 11's reserve session, the user asleep). Tags as in the RE docs: **[code]** read in code
or files, **[inferred]** reasoned, not traced, **[game]** checked in a running game.

## 1. What the viewer shows

For one character at a time:

- **States**: every state id the character's player module has (54 per module), named as the RE docs name them
  ("stand", "backdash", "jump kick" ...) or "state N"; for a custom character also its script states (`hod.state`
  ids, the mod's own names).
- **Per state, its motions** (the motion ids the state writes to ctrl+584) and **per motion, its animation**: the
  frames, each frame's time in 1/60 s ticks, the loop, the pivot.
- **Boxes per frame**: the body art's own boxes. Box 0 is the **hurt box** (the exe's `8244A450` builds the player's
  boxes every frame: box 0 with attribute 0x8 = hurt; box 1 = attack, live as a body attack while ctrl+608 >= 2;
  SIMON_TEMPLATE_RE.md §8, SOMA_TEMPLATE_RE.md §8) **[code]**. Boxes 2+ are shown as "other".
- **Sounds**: the voice cues a state's enter plays (from the RE docs' state tables) and, for custom characters, the
  `hod.sound` calls of the state's handlers; the character's whole voice bank and the player sound effects as a sound
  board to audition. Mute toggle.
- **Frame rate**: play the animation as the game shows it at 30, 60, 90, 120 or 144 frames a second.
- Besides the states, **every motion with art** and **every animation** of the body art, so nothing the art holds
  is hidden behind a state the RE has not named.

## 2. Where the data comes from (base characters)

Nothing from the game goes into the repo or the package. The tools read the player's own install at run time
(`library.GAME_DATA`, DLC characters from their content package folders, `customenemies.package_folders`). The repo
carries only facts: state ids, names, motion ids and voice ids, written by us from the RE.

| What | Source | Read by |
|---|---|---|
| The 12 characters, module path, motion table place, sprite folder | `tools/charhost/templates/<name>.json` (`module.path`, the `motions` table hook: rva, 268 x 8 bytes) and `hodlib/aiscenarios.CHARACTERS` (sprite folder and opd) | `charviewer.characters()` |
| Body art: frames, parts, boxes, animations, key times | `data/opd/player/<folder>/<opd>` (`hodlib/sprites.Opd`; key times in 1/60 s) **[code]** | `sprites.Sprite`, `sprites.sheet` |
| Motion id -> animation | the module's motion table: 268 entries of 8 bytes, word 0 = animation index in the body opd (0xFF = no art: keep the current one), word 1 = 2 the motion loops, 0 it plays once (BEHAVIOUR_API_SPEC H5-12, v0.29 H5-14/H5-15 amended) **[code]** | `charviewer.motion_table()` (module unpacked with `tools/bin/hodxex.exe` through `xexclone.unpack_bytes`, in memory only) |
| State -> motions, names, voices | `tools/hodlib/charviewer_states.json` (ours: the RE docs' §4.3 tables, `charhost/*_TEMPLATE_RE.md`) **[code]** for motions, names partly **[inferred]** | `charviewer.states()` |
| Voice id -> cue name | the module's voice table (ctrl entry 276: 114 words pointing at cue-name strings; Soma rva 0x2B48, Alucard 0x2AC8) **[code]** | `charviewer.voice_table()` |
| Voice bank | the module's own bank path string (`\data\sound\VX_SOMA`; entry 274), the bank in the install or the DLC package | `charviewer.voice_bank()` |
| Sound effects | `data/sound/SE_Presets.xsb` (`hodlib/gamesounds`), the `SE_PL_` group | `gamesounds.catalog()` |

**Gaps (honest, shown in the page):**

- A state whose motion the RE didn't read (written through a shared helper: "—" in the docs) lists no motion; the
  viewer still shows its name and "motion not known", and the "All motions" list covers its art.
- The weapon swings (states 23-25) pick a motion pair per weapon class; the viewer lists every pair the RE gives.
  The **weapon's own art and its hit clips** (Soma's weapon table, Simon's whip) are separate sprites; v1 shows the
  body art and its boxes only. Weapon art is a Character Maker step (section 7).
- **Sound frames.** Voices are queued by the state's enter (frame 0) [code: the voice ids in the RE tables]; sound
  effects are queued by module code through ctrl entries 277/278 (ATTACK_SPEED_RE.md: per-frame triggers not traced).
  The opd's animation keys carry no sound field (the 17 bytes after frame and time are constant in every player
  file, checked 2026-12-03) **[code]**. So base characters show a state's voices at frame 0 and no SE timing; the
  sound board plays any cue by hand. In-game timing check queued with the runner (section 8).
- Motion chains inside the code (a walk start that the update turns into the walk loop) are not modelled: each
  motion plays its own animation.

## 3. Custom characters (host characters)

A custom character is a `.hodmod` whose `behaviour.characters` entry names a `host` template (v0.23 B, spec I.1:
an object keyed by local name). The viewer reads, statically and without running anything:

- **Host states**: the template's states from `charviewer_states.json` (the host module's own machine runs them).
- **Body art**: the mod's carried opd (the package recipe whose target is the host's per-seat body path, e.g.
  `data/opd/player/chost/p_body.opd`, `from: files/art/p_body.opd`); its pages and palette from the same carried
  folder, else the host's.
- **Motions**: the mod's `motions` data file: `{"<name>": {"anim": n, "speed": s, "loop": bool}}` named motions
  (they take the template's `free` motion ids in the file's order, spec H5-13/H5-14) and `{"<name>": {"action": id,
  "anim": n}}` remaps over the host's table. The viewer applies the remaps and adds the named motions. `loop` sets
  word 1 (a new motion without it plays once, a remap without it keeps the host's; v0.29) and `speed` scales the
  motion's clock (v0.26); the viewer plays both.
- **Script states**: the host entry's `"states"` list (spec v0.23 C: ids in the order they take the template's
  slots) is the list shown; a declared id the scripts don't define is shown "declared only". What each does is read
  from the scripts:
- **Lua**: `hod.state{id = "...", motion = "...", enter = f, update = f, exit = f, display = f}` table
  constructors, found by a small Lua scanner (strings, comments and nested braces handled; only literal `id` and
  `motion` values are read). The handler names lead to their `function name(...)` bodies, and the `hod.sound(...)`
  calls in them are listed (enter: "on enter"; update/display: "during"; a literal `hod.frame(p) == N` /
  `frame == N` guard on the same line gives the frame).
- **WASM**: `hod_state` takes its options as JSON (spec v0.23 C); the viewer scans the module's data
  segments for JSON objects with an `"id"` key and reads `id` and `motion`. Handlers are table indices, so a WASM
  state's sounds are not known statically.
- **Script boxes**: `hod.strike{box = {x, y, w, h}}` with a literal box inside a state's handler is listed as that
  state's script attack box (drawn dashed, from the pivot, facing right); computed boxes are counted but not drawn.

Everything the scanner can't read is listed as "not readable without running the game", never guessed.

## 4. Frame rate

Facts **[code]**: Wrexxial's runtime has a frame rate limit of 30/60/90/120/144/unlocked (F6 menu; F7 toggles 30/60,
README lines 25 and 115); "the game measures time itself, so a higher frame rate limit is smoother, not faster"
(README line 229); the game's frame time is in seconds and the state timer is a float (TIME_LIMIT.md, ATTACK_SPEED_RE
§3). Key times are in 1/60 s.

Model **[inferred]** (whether motion playback adds the frame time or counts frames is not traced): at F frames a
second the animation clock advances 60/F ticks per shown frame and the frame shown is the key the clock is in. At 30
a 1-tick key can fall between two shown frames and never be seen; the viewer marks such keys "skipped at 30". At 90+
keys show for a fractional number of frames. The choice list is 30, 60, 90, 120, 144 (the runtime's own values); a
"ticks" read-out always gives the 1/60 s timing. In-game check queued (section 8).

## 5. Data model (`hod-charview/1`, one JSON per character, what the page gets)

```json
{"schema": "hod-charview/1",
 "character": {"key": "soma" | "mod:<src>:<local name>", "name", "kind": "base" | "custom", "host": "soma",
               "mod": null | {"src", "id", "local"}, "art": "data/opd/player/soma/p_soma.opd",
               "names_inferred": true},
 "fps": [30, 60, 90, 120, 144],
 "frames": [{"x", "y", "w", "h", "ox", "oy", "opd": art frame index,
             "boxes": [{"role": "hurt"|"attack"|"other", "x", "y", "w", "h"}]}],
 "anims": [{"index", "name", "keys": [[frame, ticks]], "ticks"}],
 "motions": [{"id", "anim": n | null, "flag", "loop", "speed", "source": "module"|"remap"|"named", "name"?}],
 "states": [{"id", "name", "kind": "native"|"script", "motions": [ids], "voices": [{"id", "cue"}],
             "sounds": [{"bank", "cue", "when": "enter"|"during"|key index}],
             "boxes": [{"x", "y", "w", "h", "role": "script", "when"}], "tag", "note",
             "scanned"?: [motion ids read from the enter code], "host"?: true (a custom character's host state),
             "slot"?: base state id (script state), "motion_names"?: [names], "computed_boxes"?: n}],
 "voice_bank": {"name": "VX_SOMA", "cues": ["..."]} | null,
 "voices": {"<voice id>": "<cue>"},
 "se": ["SE_PL_..."],
 "mod_banks": ["<sound asset id>"] (custom only),
 "notes": ["what could not be read"]}
```

Routes (`hodlib/charviewer.py`): `GET /characters` (the page; also `/charviewer.js`, `/charviewer.css`,
`/spriteanim.js`), `/api/charview/list` (`{characters: [{key, name, kind, host, mod: {src, id, title}, ok, why}],
fps}`), `/api/charview/data?key=`, `/api/charview/sheet?key=`, `/api/charview/sound?key=&bank=&cue=` (bank `@voice`:
the module's voice bank, a custom character's host's; `@se`: SE_Presets; else a mod's sound asset id).

The sprite sheet is a separate PNG (`/api/charview/sheet`), frames indexed as in `frames`. Audio is WAV made from the
player's own banks with ffmpeg, kept in memory only (a small cache in the server process).

**For the Character Maker:** this model is the editing model. A custom character's `motions` data file, its body
art's frames/boxes (`opd.py` recipes already add frames, boxes and animations) and the `hod.state` list are exactly
what a maker writes; base characters are read-only templates the maker starts from ("copy Soma's stand into my
character"). Script states' handlers are Lua the maker generates; the viewer's scanner reads back what it wrote.

## 6. Page and code

- **Page:** the Mod Loader has no tabs; its other page, HoD Mods, is a separate page served through `hodlib/modview`
  from `tools/editor/static`. The Character Viewer follows it: `/characters` (`hodlib/charviewer.py`:
  `handle_get` / `handle_post`, wired into `modloader.py` like `modview`), `tools/editor/static/charviewer.{html,js,
  css}`, a **Characters** button in the loader's header.
- **Layout:** character picker (12 base + installed custom characters) | state list (filter: states / all motions /
  all animations) | the player: canvas, play/pause, step back/forward, speed (0.25x-2x), frame rate, zoom, toggles
  (hurt, attack, other, script boxes, pivot), mute, frame read-out (key, frame, ticks, boxes) | sounds (state's
  sounds, voice bank board).
- **Shared code:** the sprite sheet maker moves from `editor/enemymaker._sheet_of` to `hodlib/sprites.sheet` (the
  Enemy Maker calls it); the animation clock (`animFrameAt`, enemies.js) moves to `tools/editor/static/spriteanim.js`
  with the frame-rate sampling added, loaded by the Enemy Maker page and the viewer.
- **Python:** `hodlib/charviewer.py` (characters, data model, module tables, Lua/WASM scanners, sounds).

## 7. Not in v1 (Character Maker steps)

Weapon art, hit clips, per-state code sounds and more motion reads are in section 9 (2026-12-05). Still open: motion
chains in code, editing.

## 8. In-game checks (runner 26, 2026-12-03; results in `game-test-results.md`)

- **CV-G1 ids: pass.** Soma's states and motions match the viewer: stand 1/2, walk 2/9, backdash 6/42, jump 11/28,
  and also 19/38, 8/21, 27/55, 28/56 and 24/146. New from the game: state 9 ("stand up") plays motion 22. These ids are
  now in `charviewer_states.json` (9, 27 and 28 tagged `game`; 24's 146 in its note). In the entity, +0x38 holds the motion id (always the same as
  ctrl+584), and the high half of +0x3C is the frame id, which is the viewer's `opd` field.
- **CV-G1 timing: pass.** At 60 fps the game's key changes are within about one tick of the viewer's. At 30 fps the
  clock steps by 2 ticks, so a 1-tick key on an odd tick is never drawn and one on an even tick is, as modelled.
  Backdash: the game leaves state 6 at ticks 25-27, so the rest of the 37-tick animation never plays (this is in the
  state's note).
- **CV-G1 boxes: partial; the source is now known.** The jump frames' box 0 matches the game's hurtbox. While
  standing, the game draws a hurtbox even though the stand frames have no box (counted offline from the art, 365 of
  the 415 frames Soma's animations use have none). RE of `8244A450` (`docs/research/PLAYER_DEFAULT_HURTBOX.md`): for any
  box a frame lacks, the exe uses the character's default body box (entity+0x980..0x98C from ctrl entry 164; standing,
  or crouched when ctrl+308 == 1). It is not the previous frame's box. The viewer reads it from `charviewer_states.json`
  `default_box`, draws it dashed, and the readout names it. Crouched applies to the host's listed crouch states (Soma
  7, 8, 24). Script states, bare motions and animations are shown standing ("assumed"). All 12 boxes are read.
  Still owed in game: the default box's size (Soma standing 8x39, crouched 8x15), the enemy-shot test and body attack
  boxes.
- **CV-G2 voices: partial.** A loud burst came on 8 of 9 attacks, but the stage music makes it impossible to tell
  voice from swing or to place it on the first frame. Entries 277/278 are code, not data, so there is no per-state
  voice-id log.
- **CV-G3: skipped.** The test13 package has no script states.

## 9. Weapons, code sounds and more motions (2026-12-05, read from the code)

Facts are [code] unless marked. The module facts come from `tools/charhost/scan_charview.py` (a dev tool; needs
capstone and the unpacked module images), which writes them into `charviewer_states.json` as `"scan"` blocks. The
viewer only reads that file and the game's data files at run time.

### 9.1 Weapons

- **Weapon table** `WEPN`: base `data/player/weaponset.dat`, DLC `data/item/weaponset_dlcNN.dat` (first index from the
  header, as `hodlib/items` reads it). Records are 150 bytes from file offset 0x14 (exe `8246D8E8`). Fields the exe
  reads: +0x04 u32 class (`8246C700`; 2 short sword, 4/5 sword, 6 rapier, 8 katana, 9 axe, 10 knuckles, 11 club,
  12 throwing, 14 shield, 15 staff, 16 book, 17 whip, 18 spear; 7, 19, 20 not named), +0x2E u16 swing SE id
  (`8246C9C0`), +0x34 u32 character bits (bit id-1), +0x3C name text index, +0x50 + 4 x (id-1) the character's
  sprite word (low byte first, 0xFF = none, up to 4; `8246E108`).
- **Weapon art path** (`8246CA28`): Alucard (id 2) `data/opd/weapon/ar/P_ARSH%02X.OPD` for class 14, else
  `P_ARSW%02X.OPD`; Shanoa (id 6) `wp/p_rap%02x.opd`; everyone else `wp/p_wp%02x.opd`. DLC rows read the art from
  their own package.
- **Drawing:** the weapon is its own component (draw `824699B8`, update `82469598`, hit query `82469D18`). It draws at
  the player's position (`82448730`) and facing, so the viewer draws it at the body's pivot. Its sprite runs at rate
  1.0; animation 0 is the swing. The hit test uses **box 0** of the weapon's current frame (`823D34E0` with box index
  0); other boxes are not hit clips (shown as "other").
- **Start of the swing [game]:** what sets the weapon's animation to 0 at the start of the attack was not found
  (the state machine in `82469598` is not fully read). The viewer starts the weapon's clock with the body clip of
  states 23-25, and the game agrees (2026-12-05, `game-test-results.md`): Soma's axe (motion 145, frames 128-140)
  shows on the body's first attack frame and changes on the same frames as the body.
- **Swing sound:** the exe's `82450FA8` plays the row's +0x2E SE when an attack starts, but only if ctrl entry 263
  (vt+1052, asked with the weapon index) says yes. The scan runs entry 263 on every index: Soma mutes weapons 17, 67,
  69, 71, 72 and 76; Alucard mutes 7, 17, 34, 57, 110, 120 and 121; Shanoa mutes 121, 133 and 134; Yoko, Maria and
  Axe Armor play none; the others play all. Some Alucard rows name odd cues (Muramasa's +0x2E is 63,
  SE_EN_HARPIE_4WAY). The viewer shows what the row says.
- **Motions by weapon class:** only Soma's attack states 23-25 switch on the class (ctrl+0x140) through a byte table and
  a jump table. The scan reads every case, and these match the RE doc. Alucard's pairing is not a class switch (it
  goes by sub-kind and weapon index, ALUCARD_TEMPLATE_RE.md), so it is not shown.
- **Host characters:** their weapon rows live in their package (`host-weapon-art`). The viewer lists weapons for the
  12 game characters only.

### 9.2 Sounds from the code

- **Per frame: none.** No module guards a sound on the art frame (ctrl+0x1C, the current cell). In all 12 modules
  the sounds start in a state's enter or swing code ("on enter"), or in its update under conditions the scan does not
  read ("during the state"). So the viewer lists no key-timed sounds for the game characters, and says so.
- **The path:** each frame the exe reads ctrl entry 277 (`lwz r3,0x320(r3)`, the voice field). A nonzero value goes
  to `82453960`, which plays voice id → entry 276 cue (one voice at a time). Entry 278 pops SE ids from the vector at
  ctrl+0x32C, and `82453918` → `82250AD8` plays each one.
- **Module helpers** (same in all 12): `set_voice`, `chance_voice` (rand/8 % 100 < 30, so 30%) and `push_se`. The
  scan follows each state's enter, update and swing words two calls deep, and records each helper call's id. An id can
  be a constant, a stack list picked by `rand % n` ("1 of n at random"), a table by the attack's soul or spell id
  (ctrl+0x138, through entry 279), an answer function (entry 287 answers 3 for the jump kick), or "computed" (not
  read: states 34/36, and entry 279 in Jonathan, Charlotte and Shanoa). Exit code is skipped: its sounds belong to
  the state it leaves for.
- **Totals:** 116 constant SEs, 54 constant voices, 58 random lists, 18 by-param tables, 35 computed.
- **Page:** "on enter" sounds play at the start of each pass. A random list plays one of its choices, a chance sound
  plays at its chance, and by-param and "during" sounds play only from their buttons.

### 9.3 More state → motion reads

The scan finds the state vtables (enter, update, exit, acc, reset, and the swing for 23-25) from each state's init
(lis/addi → stw 0(obj), also inside constructors). It reads 37-43 states per module (Soma's 39 match the RE doc), and
collects the motion request constants (ctrl+0x248) from enter code and from callees used by 3 states or fewer. Against
the RE docs it agrees on 165 states. On 37 states it misses motions that are set through jump tables or shared
helpers; the doc's ids stay for those. It adds motions to 245 states. The page lists the scanned ones as "read from the
state's code".
