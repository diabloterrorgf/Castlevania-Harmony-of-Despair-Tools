# Custom enemies as scripts, without compiled code (plan)

**Status (2026-12-23):** steps 1 and 2 built and tested offline on fork branches, no game started. Row `T-em-script-enemies`. For OpenHoD only. Read at tools main 3af9a822 and fork sdk-newest
e750b4a5. Next: steps 3 and 4 (section 7).

**Status 2026-12-23:** steps 1 and 2 built and tested offline on branches (`script-enemy-shell`, `script-enemy-calls`), not landed; step 4 in work. **Where building it showed the plan wrong,
the text below is corrected in place and marked [built]:** the body is C++ and no module (5.1), a script belongs to its enemy kind and is no mod (5.2), the caps are guards an
author can raise (4.2), `me:every` and numbers (4.1), and what must not change while the old way lives (4.6).

**User, 2026-12-22:** "Block it, like our LUA/WASM for mods, custom enemies should use this way too. We only needed to use .dll for support for real xbox HW which we
dropped." And: "Our AI scripting language should also be in WASM (and/or LUA) in the editor. Easy to understand and read".

Marks: **[code]** read in source, **[test]** passed (which one is named), **[prove]** must be shown in the step named, **[decided]** a choice made here. Fork paths
are under `src/hod/`; `bh/` = `behaviour/proxy/hodproxy/behaviour/`.

## 1. Short answer
- **The thinking can be a script today; the body can't.** A Lua or WASM `think` already runs a custom enemy in OpenHoD. But the object it moves always comes from a
  compiled module: a copy of one of the game's DLC enemies, or our own Xbox code.
- **So the main missing piece is one body that belongs to OpenHoD** (the "shell"): one enemy class, built once with the game, filled from data (pictures, boxes,
  animations, sounds). Every script enemy uses it. No enemy file holds code for the processor.
- **The second piece is a readable set of enemy calls.** Scripts have few today. The old AI language has about 30 senses and 35 actions, and their game code exists in
  C++ for copied enemies. It is put behind Lua and WASM, and carried over to the new body, instead of being thought out again.
- **It is urgent for players:** since aa298ea8 shared files bring no libraries, and OpenHoD's can only be built in our development checkout (`enemymodule.py` "Its
  development checkout only") [code]. So a player's PC can't run such a shared enemy at all.

## 2. What exists
### 2.1 Proven

| Claim | Proof |
|---|---|
| Lua and WASM get each frame of a mod's enemy (`think`), beside or instead of its own code | `bh_events.h` `ev_enemy_think` [code]; C-fork-enemy-by-module PASS (Lua), WASM: runner 26, 2026-12-03 PASS (HoD proxy) |
| Such an enemy can move, die, change its animation, fire shots, start a boss fight, follow a patrol path | `bh_game_api.h` `enemy_move`, `enemy_kill`, `enemy_sprite`, `enemy_shot`, `enemy_boss_start`, `enemy_path` [code] |
| Format 2 mods bring enemies and shots with names only | Offline `test_mods2_enemies.py` passes (run 2026-12-22) [test]; C-fork-mod2-enemies PARTIAL: the solo part passed, online owed |
| A script can create a declared enemy during a stage | C-fork-spawn-enemy PASS, its Compendium kill counted |
| A level can carry its own Lua | C-fork-level-scripts PASS. But it may not declare enemies: `bh_loader.h` refuses `enemy` lines beside `chapter` [code] |
| A copy of a **base-game** enemy runs its own AI with **no module** | `behaviour/bh_clonesai.h` [code]; C-fork-f5-clone-ai PASS. Its AI is bytecode, so data |
| Several enemies can share one official DLC module, each with its own record and colours | `dlcvar.h` [code]; C-fork-dlc-variant-names, C-fork-oh-enemies-w1 PASS |
| Positions of `instead` enemies agree online | `enemysync.h` [code]; C-online-scripted-enemy-sync PASS (proxy); C-fork-enemy-by-module, two games PASS |

### 2.2 Where compiled code is still needed, and why
| Place | Why |
|---|---|
| Body of an enemy made from scratch (`scratch/guestlib.py`) | The game's stand-in (`sub_82250B78`) loads a module and asks its object 231 of 309 table entries: position, parts, boxes, sounds. Nothing in OpenHoD answers these without a module |
| Its AI (`scratch/aicomp.py`, `ailib.py`) | The script is turned into PowerPC and built into the module |
| Its own shots (`scratch/shotlib.py`) | The game's shot list is filled from files named `dllshot...`, each a module |
| Copies of DLC enemies (`enemyclone.py`, `enemymodule.py`, `hodai_engine.cpp`) | The copied module has our AI engine compiled in |
| Enemies and shots of format 2 mods (`mod2enemies.py`) | Each is a copied module too; only R. Vampire Bat and Legion can be copied. `enemy_sprite` and `enemy_shot` answer only for a known "template" (`features.h`) |

## 3. What an enemy made from scratch can do, against the script way
"Script today" = Lua on a copied Bat or Legion in OpenHoD, the only script enemies there are. Tools = Enemy Maker and builders.

| Ability | Script today | What must be built |
|---|---|---|
| Own pictures, palette, frames | works, only on a copied module | Shell reads its sprite path from data. The tools' art builder (`ownedit.make_art`) stays |
| Animations, loop or once | worse: starts one; no "has ended", no own loop flag | Shell: loop flag per animation. Calls `me:play`, `me:animation_done` |
| Body box (gets hit, hurts on touch) | works, from the sprite file | Shell: the two flags from data |
| Separate attack box | missing | Shell: second invisible part, as today's (`ghost`). Call `me:attack` |
| States, waits, timers | worse: each author writes them; the engine has no coroutines (`lua/PATCHES.md`) | Section 4 |
| Senses (wall or ledge ahead, home, sees player, was hit) | worse: position, speed, HP, target, floor and wall contact, `hod.wall`, `hod.ray_cell`, the `hit` event; no ledge, home or room | The host behind `me:` (4.2) |
| Moving, jumping, turning, leash | worse: a speed only | The same host (`hodai_game.h` holds the jump and probe rules) |
| Gravity, collision on or off | worse: fixed lines at a few moments (`field`), not while thinking | `me:gravity`, `me:walls` |
| Own shots | works only with a copied shot module | Shell for shots, one entry per enemy, id from its UUID (`ownkind.shot_id`) |
| Own sounds, on hit, death, shot | works by `hod.sound` and a bank; the automatic ones are missing | Shell: hit and death sounds from data. `me:sound("name")` |
| Drops | works (the enemy's record; mods also by name) | nothing |
| Boss setting | works on a copy (format 2 `boss`, `boss_start`) | Shell: boss flag, start, music end and stage clear from data, as `guestlib` `BOSS_EVENTS` |
| Compendium entry, text, portrait, kill count | works: all from the record and the UUID, not the module [code] | nothing |
| Patrol paths | works: `hod.enemy_path` [code] | `me:follow_path` |
| Hide, fade, spin, scale, offset, teleport, heal, effects, flying by speed | missing; the old AI has them for copies only, not for enemies made from scratch (`aicomp.py` `NO_FORMAT2`) | The host. New for these enemies |
| Being grabbed, "Can be grabbed" switch | works: C-fork-enemy-grab, -switch PASS | Check again on the shell |
| Online, both players see the same | worse: position agrees, choices don't (`hod.rand` differs per PC) | Shared random seed and the owner's state, section 6 |
| Joining again during a stage | same as today: the game sends no world state (`ONLINE_SYNC_AND_DESYNC.md` 1.4) | The owner's state message covers script enemies |
| Save records | works: kills are saved by UUID; no module name is saved | nothing |

## 4. The AI language becomes Lua
### 4.1 How it reads

The existing AI of "Snort", the boar in `tools/hodlib/scratch/m3.py` (three of its ten states, unchanged):

```
state notice:
    move stop
    face player
    anim 2
    say "!"
    wait 0.5
    goto chase
state chase:
    anim 3
    goto run
state run:
    move toward player 1.6
    if distance(player) < 30:
        goto bite
    if distance(player) > 260 or abs(dx(home)) > 320 or abs(dy(player)) > 64:
        goto rest
    if wall_ahead or ledge_ahead:
        goto rest
```

The same in Lua:

```lua
local boar = hod.enemy("snort")
local RUN_SPEED  = 96                                    -- pixels a second
local BITE_REACH, SIGHT_LOST, TERRITORY, SAME_FLOOR = 30, 260, 320, 64   -- pixels

local function player_got_away(me)
  return me:distance("player") > SIGHT_LOST or math.abs(me:dx("home")) > TERRITORY
      or math.abs(me:dy("player")) > SAME_FLOOR
end

boar.states.notice = function(me)
  me:stop()
  me:face("player")
  me:play("alert")
  me:say("!")
  me:wait(0.5)
  return "chase"
end

boar.states.chase = {
  on_enter = function(me) me:play("run") end,
  each_frame = function(me)
    me:walk_toward("player", RUN_SPEED)
    if me:distance("player") < BITE_REACH then return "bite" end
    if player_got_away(me) or me:wall_ahead() or me:ledge_ahead() then return "rest" end
  end,
}
```

Rules of the form **[decided]**:
- A state is a function, or a table with `on_enter` and `each_frame`. `return "name"` changes the state. The first is `boar.first = "patrol"`.
- A state starts over from its top each frame unless a `me:wait` holds it, and a new state starts on the next frame. That is today's rule exactly, so old scripts
  convert without a change in timing. `on_enter` takes its own frame, like the old pair of states.
- Animations, sounds and shots go by the names the author gave them; game sounds by the game's name (`SE_EN_ZOMBI_COME`; the table is in `gamesounds.py`). DLC and
  base-game sprites have only animation numbers: the tools get a name table, first filled from the 85 presets' comments, else `animation_4`, which the author can
  rename.
- Speeds in pixels a second, as `hod.enemy_move`. Times in seconds.
- **[built] Numbers.** The old language kept every written number as a 32-bit float, Lua as a 64-bit one, so `time_in_state > 1.2` could come a frame off. Rule: **in an
  enemy's script Lua reads a written number as a 32-bit float** (a switch in the engine's own Lua, on for enemy scripts only). What is computed stays 64-bit in both. So
  comparisons, waits and `every` keep their frame, and nothing special stands in the script. Not covered: `tonumber` of a text; WASM authors choose their own types.
- **[built] `on_enter` is its own small state:** `me:time_in_state()` and `me:every` start over when it is done. That is the old pair `x` / `x__loop` exactly.
- **[built] Start values:** `boar.values = {angry = false, shots_left = 3}` names the enemy's own values and what they start as (numbers, yes / no, texts). The old language's unset
  values were 0; Lua's are nil.
- An enemy's own values are `me.name`; `me` is one enemy, so two of a kind don't share them.

### 4.2 What the script engine needs
- **One host for Lua and WASM.** `hodai_vm.h` defines the interface (`struct Host`: senses, moves, jump, attack, shoot, `ext`), so each action keeps calling the game's
  own functions. Two C++ hosts exist: `hodai_exe.h` for base-game copies (in the fork) and `hodai_engine.cpp` for DLC copies (3,618 lines, compiled into each copied
  module, **not in the fork**).
- **The shell's host is a port of `hodai_engine.cpp`**, with the settings it gets at build time (`HODAI_*`) turned into data. `ailib.py`, today's code for enemies made from
  scratch, knows only the old basic words, so it is just a reference. DLC copies use the same port later (5.5).
- **Calls:** `stop, walk_toward, walk_away, walk_forward, go_home, patrol, fly_toward, hover, follow_path, velocity, leash, face, turn, jump, gravity, walls, play,
  attack, attack_box, shoot, sound, voice, effect, teleport, heal, harmless, show, hide, opacity, rotate, scale, offset, say, wait, every, chance, random`, plus the
  senses of `AI_SCRIPT_REFERENCE.md` A.4, and `own_attack`, `own_state`, `form` for copies.
- **`me:wait` without a coroutine library.** The engine runs a state in a Lua thread it owns, and only `me:wait` pauses it. Scripts get no `coroutine` table, so the
  safety rule stays. The instruction count and the 20 ms guard must follow the thread **[prove, step 2]**.
- **`me:every(3)`** is due at once when a state is entered, as today. **[built]** It has one timer per line of the file, so two on one line would share it: the check refuses that.
- **[built] The caps are guards:** 3 shots a frame and 8 a second for each enemy, and those for sounds and effects, kept by the `me:` calls. They are defaults; the enemy's data
  (`script.limits`) can raise each one.
- **WASM** gets the same calls as imports (the project's rule: every call in both). It has no `wait`: such an author keeps their own state number. WASM is for people
  who bring a compiled script; the editor shows only its name, size and exports.

### 4.3 The pages: Rules, State machine, Timeline
- They stay, and write Lua instead of the old language: `rules_to_script`, `graph_to_script`, `timeline_to_script` get Lua versions.
- They keep saving their own data (as now), so they never depend on reading Lua.
- **Reading Lua back.** Timeline already does this for its own shape (`read_back`: read it, write it again, compare). The same rule for all three: Lua opens in a
  visual page only if writing it again gives the same script. `luaast.py` reads the code; it drops comments, so the marker comments are read beside it.
- **Hand-written Lua** outside that shape stays in the Script tab. The State machine page still draws its states and arrows, read only: they are plain in the tree
  (`states.X`, `return "Y"`).

### 4.4 Converting what exists
- The converter reads the old script with its own parser (`enemyai.parse`), so it knows what each line means. It writes `RUN_SPEED`-style names for numbers where the
  comment or use gives one; else the number stays, with its unit as a comment.
- **Proof:** the 85 presets (7,360 lines of code, all read by the parser today [test]) and the author's own scripts run in the old preview machine (`enemyai.Vm`) and
  in Lua, same seed, same simulated room. Every call must match, frame by frame.
- On this PC the 140 project files hold 60 AI scripts (28 "only mine", 32 "beside") [test: counted].
- Old and new differ in small rules the converter must write out: 0 counts as false, dividing by 0 gives 0, an unset value is 0.
- **Can't be converted by itself:** a `while` with no `wait` that relies on being cut after 2,000 steps (18 `while` lines in the presets; each is checked), scripts
  that don't compile today (drafts), and `spawn` (always refused; now `hod.spawn_enemy`). These keep the old text as a comment, with the line named.
- The old text is kept in the enemy's file (`ai.converted_from`) until the last step.

**[built, step 4]** `hodlib/enemylua.py` converts, `tools/enemyrun` (`hodenemy_run.exe`, `hodlib/enemyrun.py`) proves and previews.
- **Proof** (`test_enemylua.py`): the 85 presets, the Enemy Maker's starting points, Snort and the AIs in tests, docs and kits (150 texts), 300 random scripts, and on this PC the author's 60
  AIs (45 different texts). Old and new run in one made-up world that jumps about (not in a simulated room: this reaches states a room seldom does), also started from each state
  with random values. Same calls, random numbers, states and kept values in every frame.
- **Float and double:** no comparison comes a frame off. The engine rule of 4.1 (written numbers are 32-bit) does it, and a frame counts as exactly 1/60 s when the game's step is about that.
  A speed that no written number of pixels a second gives exactly stays as `3.33 * 60`.
- **What the converter writes:** `boar.values` for values that live on, `local` for the others, yes / no values as true / false, `x` / `x__loop` as `on_enter` / `each_frame`, every comment.
  `placement(N)` is `me:setting("Ledges")`: a copy's settings come with its data, each with the expression over the base's own fields. New: `me:players()`.
- **Not the same, and named by a note:** a loop without a wait (its rounds all run in one frame; the old engine cut it after 2,000 steps: only two tests of that cut do), lines behind a
  `goto`, a move's speed below 0 (it always counted without its sign; a shot's keeps it and flies
  backwards), numbers that grow without an end (past 2^53 Lua's whole numbers count on exactly and wrap, or the script stops), an angle of 180 that can be -180.
- Speeds get no names such as `RUN_SPEED`: the number stands in the call and the file's head says the unit. Animation names: `hodlib/ai_animations.json` (60 bases, 272 names).
- The presets in Lua: `hodlib/ai_originals/lua/`, made again by `python -m hodlib.enemylua --originals`; the old texts stay the source until step 12.

### 4.5 Help while writing
- **Today** the AI page and the level script are plain text boxes; the level script has no check at all [code: `editor.js` `l-script-text`].
- **One small code editor** for both: colours, line numbers, errors at the line, and completion. The words come from `luals/index.json` (made from the API spec,
  checked by a test), plus this enemy's own animations, sounds, shots and states.
- **Checks, in order:** the engine's own Lua reader (`luacheck.py`), then names from the tree: unknown state, animation, sound or shot, a misspelt call ("`me:jmp`:
  did you mean `me:jump`?"), a value never set, a state nothing leads to.
- The base-specific warnings of `enemyai.py` (shot limits, attack rules, enemies that never turn) work on the old tree. They move to a neutral list of calls, so old
  and new scripts share one set of rules.
- **Preview:** a small program with the engine's own Lua asks the existing Python room (`SimHost`) for each sense and action. So the preview runs what the game runs.
- **In the game**, an error names the enemy, state, line and reason in the Mod Loader's log, once per kind.

**[built, step 5] The pages.** The Script tab is Lua (`static/enemies_script.js`) in one small editor of our own (`static/luaedit.js`), which the level script has too: colours, line
numbers, problems at their lines and in a list that leads there, words to pick while typing, a line of help for the call under the cursor. Beside it: examples
(`hodlib/enemy_examples`, `level_examples`), "What can I write?" with a button that writes each call, a picture of the states, the preview at every change.
- **Rules, State machine, Timeline** keep their own data and show "The same in Lua". A script opens in one of them when writing it again gives the same text letter for letter
  (`hodlib/enemypages.py`); else the page names the line and nothing is changed. State machine then shows the states as a picture.
- **An enemy changed in Lua still plays in today's game:** `hodlib/enemyback.py` turns the script back into the old language for the build, proven frame by frame like the converter
  (`test_enemyback.py`: 450 scripts there and back). What that can't say (texts put together, tables, `math.random`, the newer words on an enemy made from scratch) is marked "Preview only" with
  its line; such an enemy is saved as a draft and can't be built or played until then. This goes with the old way in step 12.
- **An AI from before** opens as Lua and stays as it was until its text is changed; its old text is then kept in `converted_from`.
- Saved as `ai = {"level": "lua", "lua", "anims", "converted_from"}`. Tools from before this don't know the kind: they refuse such an enemy's file.

**[built, step 4]** One entry for all checks: `hodlib/enemychecks.py` (engine's reader, `luaenemy.py`'s names and states, the bases' rules, which old scripts and Lua now share). The Enemy Maker's
server has it as op `ai_script` (problems, and the run in the preview's room by the game's own engine), the converter as `ai_convert`; `hodtools enemy-script check | convert | run` is
the same on the command line. The pages use them in step 5.

### 4.6 Where else the old language lives
| Place | What happens |
|---|---|
| 85 presets (`ai_originals/`), `aioriginals.py`, templates of "Start from..." | converted, checked by 4.4's proof, stored as Lua |
| DLC copies and base-game copies | sections 5.4 and 5.5 |
| Checks at export and install: `customenemies.py`, `enemylib.py`, `enemypaths.py` (looks for `move path`), `enemysounds.py` | read the neutral list of calls |
| Base-game copies' file `baseclones.txt` (`enemyproxy.py`) | carries the Lua in place of bytecode [built, 5.4] |
| Debug view of an enemy's senses (`bh_aiview.h`) | fed by the host, so it keeps working; it also shows the state's name |
| `AI_SCRIPT_REFERENCE.md`, `ai_reference/`, guide PDF | made from the new calls (`docs_ai_reference.py`) |
| Level scripts | Lua already: only the editor and check of 4.5 |
| Boss rules, boss rooms, spawners | data rows, no language: nothing to do [code] |

**[built] `hodai_vm.h`, `hodai_game.h`, `hodai_sound.h` and `hodai_engine.cpp` must stay byte for byte as they are until step 12:** their text is part of the version every
built enemy module carries (`enemymodule.py`), so any edit, even a comment, makes every player's built enemies out of date. New code goes beside them.

## 5. From the Enemy Maker to the game
### 5.1 The shell **[decided; changed by step 1, 2026-12-23]**
**Built as C++ in OpenHoD (way B), not as a compiled library (way A).** Fork branch `script-enemy-shell`, `src/hod/scriptenemy/`. Offline only so far.

**[built] Way B was taken, not A:** the body is OpenHoD's own C++ (`src/hod/scriptenemy/`), no module and no Xbox code. The game's 309-entry table is filled with OpenHoD's
functions; about 270 are plain field reads and writes, generated and compared with the official library's code. So there is no module path that kinds share, nothing to
load and nothing to build. Steps 3, 6 and 10 add to this C++ body; read "module" in the table and list below as history. The header between body and script is `brain.h`.

| Way | For | Against |
|---|---|---|
| A. Our own enemy library, built into OpenHoD once | The code exists and passed in the game | A file, an address and a load for something that is only data; its per-enemy constants must become data |
| **B. Written in C++** | No file, load, address or shared path; one table for all kinds | All behaviour must be proven again |
| C. Borrow an official DLC enemy's module | Least work | Needs that DLC on every PC, and brings its boxes and habits |

- **Why B after all:** what spoke against it is met by a test: 297 of the 309 entries give the same results as the official library's recompiled code
  (`test_scriptenemy_slots.cpp`); the entries an enemy answers itself run under the game's own code (`test_scriptenemy_game.cpp`).
- **How:** a copy of the constructor `sub_82250B78` with one edit asks `scriptenemy::Make` first. The object's functions are one table of thunks for all kinds. The
  stand-in's module handle stays 0, so nothing is unloaded.
- **Which enemy is it?** The package's `openhod_enemies.json` names each kind by UUID; the ids registry says which record that is. Two records of one name are told
  apart by their package.
- **A kill by script does not call the enemy's "died" entry** (slot 32): the game sees the flag +64 and runs its kill (`sub_82247990`). The body does its own death part.
- **"Has a target" is the target point, not the handle:** the game keeps the handle of a player who is gone and gives the point 0, 0 (`sub_822438F0`).
- **Its body must be listed** (+17432 = 1), as the official enemies checked do (`sub_82254240`, `sub_82256AB0`); the game switches it off at death, a reset must switch it on.
- Sprite names come from the UUID: the game keeps sprites by bare file name, and equal names already mixed up three mod enemies (C-editor-thirdparty-enemy-mods, TE1).

Counts that exist only in the old builder go: 8 kinds of shot, 32 states, 32 values. Memory is the only bound.

### 5.2 What a script enemy is, and who carries it
**[built, step 7, 2026-12-23, offline only]** `tools/hodlib/scriptenemies.py`; tests `test_scriptenemies.py`.
- **A level's enemy** holds the description in `"own": {"def": {"v": 1, "own": ..., "lua": ...}}`. The library fills it in when a level is built or shared, so levels from before need no change.
- **An install draws the sprites itself** from the author's pictures (and the player's own game or ROM). So a file holds no sprite files either, and they always fit the description.
- **Sprite and sound files are named by the content:** two enemies, or two versions of one, never share a name.
- **On the author's PC** a build that is current still runs in private installs (`customenemies._stage_own`), until step 12. A file for others never has it.
- **The game says `script-enemies`** in its stamp. Without it an install is refused in plain words.
- **WebAssembly:** only in mods. The Enemy Maker makes Lua.
- **A mod** names the exported file: `"body": "own", "file": "files/snort.hodenemy"`. One reader (`read_pack`) and one install (`finalize_one`) serve levels and mods.
- **`python -m hodlib.scriptenemies PROJECTS COPY`** makes a copy of a library with every AI in Lua, compared with the old one frame by frame. The library itself is only read.

What was planned:
- **An enemy's file:** its description (the `own` section with frames, boxes, animations, shots), pictures, portrait, sounds, `ai.lua` or `ai.wasm`, UUID and
  version. All of it exists in a `.hodenemy` except the script file. The XEX and libraries go.
- **A level or chapter** holds the whole description of each script enemy it uses. Today it holds a short part and leans on the build (`enemylib._own_entry`); this
  is the main work here, shared with T-loader-no-guest-code-in-files.
- **A mod** (format 2) lists it under `enemies` with `"body": "own"` in place of `copy_of`. One reader for mods and levels.
- **In the game [built]:** a script belongs to its enemy **kind** and is not a mod. OpenHoD reads the kinds from the package's `openhod_enemies.json`; the brain
  (`bh_enemybrain.h`) loads a kind's script when the game first makes one, with its own Lua state and lock, outside the list of mods.
  So one broken enemy stops alone, and two levels may hold two versions of one enemy.
- **The set players must share online** counts the description and script, not a build. That ends "same bytes on two PCs".
- **A failed script:** the enemy dies its normal death, so no door stays shut (the API spec's rule for mod enemies).

### 5.3 Existing enemies made from scratch
- On opening, the Enemy Maker converts each one (script by 4.4), keeps the old file beside it, and shows what changed.
- Built-in "stand still" and "patrol" become two short Lua scripts.
- **Can't be converted:** an enemy that exists only as a finished build with no description, such as our first three test enemies (Gloop, Fungo, Snort), or one that
  came inside someone else's level. It stays listed, can't be placed or built, and says: "Made for the old way. Ask its author for a new export." Its art stays
  viewable.

### 5.4 Copies of base-game enemies **[decided: move, language only]**
They need no module today and lose nothing: same host, Lua in place of bytecode. Base-game enemies themselves are never touched; the hook acts only on listed copies
(`cai_wrap`).

**[built, step 9, 2026-12-23, branch script-enemy-basecopies; not in a game yet: C-em-script-base-copies]**
- **One line of the engine has a second way:** `hodai_exe.h` steps the bytecode or a script (`hodexe::Script`). Senses, moves, turns, holds and the base's own attacks are the same code for both.
- **The clone line of `baseclones.txt` carries the script itself** (`lua:<hex of JSON>`: text, names, settings, limits; `src/hod/behaviour/bh_clonescript.h`), not a file's name: one file, written whole, nothing to
  go missing. The feature `base-copies-lua` says that a build reads it.
- **AIs from before** are converted when the game starts, from the installed level's recipe (`hodlib/clonescript.py`). No file is changed. One with a loop without a wait stays bytecode.
- **What only Lua can say** (tables, texts put together, `math`) works for these copies now, without the way back through the old language. A game without the feature refuses such a level with the line.
- **A script that breaks** leaves the enemy to its base's own AI, and what it had changed goes back.
- **Proof** (`test_clonescript.py`, `tools/enemyrun/copies.h`): the copy's whole engine in a made-up game, twice: every call of the game, all of the object's memory, random numbers and clock, after every
  frame. 54 cases (the presets of 43 base-game enemies, beside their own AI and instead of it), and 91 with the author's own on this PC. The only thing let through: one step of a 32-bit float on a speed that the
  script works out, and on the place that follows from it.
- **Online** as before: each PC runs its copy with the same seed. The owner's states (step 8) are not used for copies yet.

### 5.5 Copies of DLC enemies **[built, step 10, 2026-12-23, offline only; branch script-enemy-dlccopies; not in a game yet: C-em-script-dlc-copies]**
- **How:** the copy uses the **official module the player's game already has**, as recoloured variants do, and OpenHoD gives only that object its own `think`. It
  must be found by its record, not its module, or the official enemy would get the script too.
- **Gained:** no building, no copied game code anywhere, and every DLC enemy can be copied by mods, not only two.
- **What a copied module gives today and needs a new home:** the boss flag (`clone_fixes`, patched in the image), gravity and sound settings (`write_gravity`,
  `write_sounds`), own size, and per-enemy facts for turning, effects, part breaking and wide levels (`TURN`, `PUSH_EFFECT`, `PART_BREAK`, `WIDE_POINTS`). The facts
  become data; the patches become answers for that one object.
- **What could be lost:** a copy whose module keeps data shared by all its enemies (found by a check of each of the 40 copyable modules) **[prove, step 10]**. Such a
  base stays "stats and colours only" until solved.
- **Read for step 10 (2026-12-23) [code, not run]: none of the 40 modules keeps data that changes during play for all its enemies.** `work/script_enemies_1223/module_globals.py` follows constant
  addresses through the generated code of each module. What is written in a module's own image, besides the C runtime's own:
  - two words by the function that makes an enemy: the game's service tables, the same for each (all 40);
  - constants worked out once when the module loads (Giant Bat, Dracula, Decapiclops, Ryukibi, Fauglir, Berrigan, Beelzebub) or at a function's first call (Merman, Decapiclops, Gaibon);
  - tables whose address is handed on in Simon, Ryukotsuki and Gaibon: only read.
  So an official enemy and its copy can run on one module. **Not covered:** writes through addresses the scan can't follow (made at run time), and what enemies share on the game's side
  (partners: `HODAI_PARTNER`, the Fuma trio). A game check with an official enemy beside its copy stays part of step 10.
- **The two open points, closed by reading (2026-12-23) [code, not run]:**
  - Addresses made at run time: every use of an address of a module's own image is accounted for in all 40 (`work/script_enemies_1223/module_addresses.py`), and the
    pointers in their data into writable memory are the C runtime's, the same in all 40 (`module_data_words.py`). An enemy's own code has no other way to that memory.
  - The Fuma trio and R. Hunchback's partner: found by name. A copy gets a name of its own, so official ones never pick it up, as with today's copies. **They can share.**
  - Ryukotsuki: today's copies change room values inside their module's image while they think. On the shared image a lock keeps the official one from thinking meanwhile.
  - **What can't share: two different ones of The Count, Beelzebub, Legion and Ryukotsuki in one stage.** Their modules are built for one address (0x8BF00000). A copy of
    one beside another stays on today's way (a module of its own).
    **Lifted 2026-12-24 (build feature `big-bosses-together`, offline only, not in a game yet: C-em-big-bosses-together):** the four modules' libraries can run at another
    address (the SDK's codegen key `movable`, `rex::ppc::PPCMovableImage`). The first one loaded lies at its own base as ever, the next one is moved. Which places move: the
    halves of its own addresses in `lis` / `addis` and in its data, found by the code generator with the rule `enemyclone.clone` has used for copies since 0.5. Official ones,
    variants and copies alike. The copies' engine asks `Mem::here` for an address of its module.
- **Where it is:** `tools/enemyai/hodai_dlc.h`, `tools/hodlib/dlccopies.py`, OpenHoD `src/hod/scriptenemy/dlccopy.*`.
- **Proof [offline, 2026-12-23]:** `tools/hodlib/test_dlccopies.py` (`dlcproof.py`, `tools/enemyrun/dlc_run.cpp`) runs the old engine, as it was built into a copy's module, beside the
  new one for all 40 enemies: the 40 presets in both modes, without an AI, with gravity, sounds, boss setting and size, random scripts, and the author's own AIs. The same calls and the same
  memory after every frame; a number a script worked out may be a millionth apart. The made-up game has one thread and no second player: those stay for the game check.
- **Two known differences to the old engine, both in how sounds are counted (at most 8 a second):** an own sound asked for before its bank is loaded counts now, and a sound without a
  valid number (`sound -1`) no longer does.
- **Without the official DLC** the copy is left out of the stage, and the log says which DLC it needs. The level's other enemies are there.

### 5.6 Shots of mods **[built, step 11, 2026-12-23, offline only; branch script-enemy-modshots]**
- **What they are:** a format 2 mod's `shots` behave like Legion's body (`legion-body`) or the R. Zombie soul (`zombie-soul`). Both behaviours are C++ in OpenHoD now (`src/hod/scriptenemy/modshots.cpp`),
  on the shot object of step 6. No copied library, no build, no DLC 02 or 04 for a shot.
- **Data:** `openhod_shots.json` in the mods' shared package (`mod2enemies.shots_doc`): UUID, id, name, base, kind of item, flags, sprite. The name (`dllshot...dll`) comes from the UUID; no such file
  exists, items and scripts only ask by it.
- **How the game finds one:** `sub_82486AB0` answers a place past the end of its list of shot libraries. The game goes on, finds nothing there, and its two constructors (`sub_8248DB90`, `sub_8248E1C8`)
  take the object and the entry from OpenHoD. The list is never written.
- **Scripts** go on unchanged: the fields lie where the libraries have them, and the script engine finds the shot's line by the host's word (`bh::g_own_shot`).
- **Owner, damage, mastery, drops, online:** as before. An enemy's shot is that enemy's, a skill's the player's who cast it. Nothing is sent for a shot: every PC makes its own.
- **Needs** build feature `mod-shots`. **Format 1** mods keep their copied libraries until step 12.
- **Not a library any more either:** enemies with `copy_of` (step 10), on a build with `dlc-copies`.
- **Proof:** `tests/test_modshots.cpp`: 3,000 random lives beside both official libraries, 750,000 calls, every word the same.

## 6. Speed, limits, online
**Measured:**
- 64 base-game copies: 16.66 ms a frame, 60 fps (C-fork-enemy-speed ES2). 70 modules, copies of one R. Zombie under different names, ran in one stage (C-fork-enemy-any-address; no frame time).
- A 358-line Lua overlay costs about 0.2 ms a frame, offline (`WASM_LOADTIME_COMPILE.md`). WASM's compiled tier was 8 to 15 times faster than its interpreter on pure
  maths, but slower on many game calls (0.6x). An enemy AI is mostly game calls: Lua is fine.
- **Not measured:** one enemy's Lua think. Step 2 measures it offline, step 3 in the game: 1, 64 and 200 enemies. Goal: 200 under 1 ms a frame.

**Limits that stay as safety** (`bh_budget.h`): 200,000 Lua steps a call, 1,000,000 a script and frame, 2,000,000 for all scripts, 16 MB a script. A guess of 500
steps a think gives 100,000 for 200 enemies. Past the shared limit thinks are skipped. Past its own limit a script is **turned off**, which would kill every enemy of
that kind (5.2); 200 of one kind get about 5,000 steps each. **[decided]** For enemy thinks the rest of that frame is skipped and logged; only a script that does it again
and again is turned off. The preview shows the steps used and warns early.

**A real problem [code]:** thinks run on several threads and each mod has one lock. A think that can't get it in 2 ms is skipped for that frame (`ev_lock`). With
many enemies in one script this gives stutter that differs between PCs. One script per kind (5.2) lowers it; step 2 must also make a think wait its turn instead of
being dropped.

**Online [decided]:**
- `me:chance` and `me:random` use the enemy's own seed (its handle and the host's stage seed), as today's AI does (`SeedSwitch`; C-em-ai-seed-online PASS).
  `hod.rand` stays unshared.
- **The enemy's owner decides its state.** When it changes, the owner sends the state's number, start time and seed; others follow. This also brings a player who
  joins again into step. Positions already follow the owner. Each PC still runs the state, so shots and hits reach its own player.
- Scripts never see addresses, slots or numbers that differ between PCs.

**Online [built, 2026-12-23, branch script-enemy-online, protocol 24; not in a game yet: C-em-script-enemy-online]:** how it works on the wire: ONLINE_SYNC_AND_DESYNC.md 1.8.
- A state that begins on the owner's PC goes to the others with the script's values (numbers, yes / no, texts), the random number, how it moves and how it looks. The others
  wait for it (0.75 s at most) and never choose a state themselves. What came late is taken off their next waits.
- Each PC still runs the state: its shots, sounds and attack boxes are its own and hit its own player.
- A new owner tells the state the enemy is in, and nobody starts that state again. A PC that comes to an enemy late gets its state; one that joins again would too
  (offline proof only: as far as we know a running stage takes no joiner).
- **Not sent:** a table in `me.name`, and a WebAssembly module's own memory (its state number and random number are).
- **One chapter, one set code [built]:** the author's own install has the same files as a friend's from the exported chapter (`_stage_own`). The old build is used only by a game
  without script enemies.

## 7. Steps
S = a small change, M = one session, L = several. Each step ends with tests and one review. Game checks go to the Pre-game test coordinator.

| # | Step | Size, risk | Offline proof | Game check |
|---|---|---|---|---|
| **1** | **Shell:** script enemies with own art that stand, walk by today's `hod.enemy_move`, are hit, die, are counted; declared by UUID | L, high | `scratch` self-tests on the shell with data blocks; two kinds, one module; official modules unchanged | Two kinds in a plain level: own art, HP down, death counted, second stage start |
| 2 | **States and `me:` calls** for Lua and WASM on a stand-in host: `wait`, `every`, seed, caps, budget and lock rules | L, medium | Engine tests; Lua and WASM give the same calls; speed bench | none |
| 3 | **The shell's host:** port of `hodai_engine.cpp` | L, high | Its actions on the simulated object against today's modules | Wall, ledge, jump, flying; 64 and 200 enemies: frame time |
| 4 | **Converter, checks, preview runner**; the 85 presets | L, medium | 4.4: same calls frame by frame | none (runs in 5's) |
| 5 | **AI page in Lua:** code editor with completion, Rules, State machine, Timeline; the level script gets the editor too | L, medium | Page suites; write, read, write again gives the same text | One AI from each page, played |
| 6 | **Attack box, own shots, own sounds, boss** on the shell | L, high (the game's shot list) | `selftest_m5`, `_snd`, `_boss` cases on the shell | The own-shots, sounds and boss checks again |
| 7 | **Files:** levels, chapters, format 2, conversion of the library, old XEX refused | M, medium | A chapter made here installs from the file alone; hostile files; no code in any export | Merges with C-loader-shared-enemies-built-here |
| 8 | **Online:** the owner's state, joining again **[built 2026-12-23, lands after C-em-script-enemy-files has passed]** | M, medium | Harness with two sides, lost and late messages: done | Two games: same states, a rejoin |
| 9 | **Base-game copies** to Lua **[built 2026-12-23, 5.4]** | M, low | Presets' trace against the bytecode | C-fork-f5-clone-ai again |
| 10 | **DLC copies** on the official modules; format 2 `copy_of` for every DLC enemy | L, high | A check of all 40 modules for shared data; official enemy beside its copy | Copies beside originals, a boss copy **[built 2026-12-23; 5.5]** |
| 11 | **Format 2 shots** on the shell's shot: enemy shots, and the ones mods' skills and souls fire (`zombie-soul`), which are copied modules too | L, high | `test_mods2_enemies.py` without any shot module **[built 2026-12-23; 5.6]** | C-fork-mod-shots |
| 12 | **Remove the old way:** language, bytecode, PowerPC writer, module builder for enemies, build pages | M, low | No tool or export names them; full test run | none |

- Steps 1 and 2 can run at the same time. 4 needs 2. 9 can come right after 4: it gives readable Lua to enemies that already need no module.
- **Smallest useful first step: step 1 with a single standing enemy.** It answers the one open question that could change this plan: can one built-in body serve many
  enemies? It is also the first custom enemy that nobody had to build. Players get it once files can carry it (step 7).
- Until step 6 is done, enemies with own shots stay on the old way on the author's PC.

**Found on the way:** `python -m hodlib.scratch.selftest` gives 43 passed, 6 skipped, 4 failed on this PC today (`m4package`, `m4review`, `m4share`, `m5shoot`: "no
free guest address left"). Look at them before step 1 uses these tests as proof.

## 8. Questions for the user
1. **When does the old way stop?** Enemies from other people's files can be blocked right now. On your own PC, the old build is the only way to see your enemies
   until the new one can do the same. *Recommendation:* block other people's compiled enemies at once, keep building your own until step 7 is done, then remove it.
2. **Old shared levels.** A level someone shared earlier may hold only the finished enemy, without the pictures and settings needed to make it again. It can't be
   converted. *Recommendation:* refuse it with a clear message that asks for a new export, rather than keep a back door for old files.

Everything else is decided above.
