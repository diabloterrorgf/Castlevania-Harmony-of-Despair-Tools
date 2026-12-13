# Enemy Maker: timeline behaviour editor (plan)

**Status 2026-12-12:** enemies (§1-§11) built, row `T-em-timeline-editor`; characters (§12) piece 1 built, row
`T-charmods-behaviour-graph`. Was: plan, row `T-em-timeline-editor` (`docs/start_here/TASKS.md`). User pick 2026-12-12 (brainstorm
feature 5): "Behaviour editor with a timeline: lay out an enemy's attack pattern as blocks (wind-up, attack, cooldown,
move) on a timeline and preview it, instead of writing scripts."

## 1. What it is, and the one rule

A fourth way to write an AI on the Enemy Maker's AI page, beside **Rules**, **State machine** and **Script**: a
**Timeline** tab. The enemy's behaviour is a few horizontal **lanes** (attack patterns) of **blocks** played left to
right; a block's width is its time. Lanes are grouped in **phases** (phase 2 starts when, say, HP is below 50 %).

**The one rule: the timeline is only another way to write HoD Script.** It is saved as `ai = {mode, level:
"timeline", timeline: {...}}` and turned into a script by `hodlib/enemytimeline.py` (`timeline_to_script`), which
`enemyai.to_script` calls, exactly as it calls `rules_to_script` and `graph_to_script` today. Everything after that is
unchanged: `enemyai.check` / `compile_script`, the bytecode (`FORMAT` not bumped), the DLC module engine
(`hodai_engine.cpp`), the base-game engine run by the proxy (`hodai_exe.h`), from-scratch modules
(`scratch/aicomp.py`), builds, exports, packs and the Level Editor. No new opcode, sensor, action or runtime file.
Every block below uses only statements and actions that exist (`AI_SCRIPT_REFERENCE.md` A.2-A.6), so every warning
and refusal the AI check gives today (per base, per mode) applies to timeline AIs unchanged.

## 2. Data model

```json
{"mode": "replace", "level": "timeline", "timeline": {
  "phases": [
    {"name": "calm", "lanes": [
      {"name": "stalk", "blocks": [ {"kind": "move", "mode": "toward", "speed": 1.2, "until": {"what": "player_distance", "op": "<", "value": 120}, "max": 4},
                                     {"kind": "goto_if", "when": {"what": "player_distance", "op": "<", "value": 120}, "lane": "slash"} ],
       "end": {"to": "loop"}},
      {"name": "slash", "blocks": [ {"kind": "windup", "anim": 2, "seconds": 0.4, "face": true},
                                     {"kind": "attack", "anim": 3, "until_done": true, "max": 2, "events": [{"at": 0.2, "do": "sound", "n": 98}]},
                                     {"kind": "cooldown", "seconds": 0.8} ],
       "end": {"to": "random", "choices": [{"lane": "stalk", "weight": 70}, {"lane": "slash", "weight": 30}]}}]},
    {"name": "rage", "when": {"what": "hp_percent", "op": "<", "value": 50}, "lanes": [ ... ]}]}}
```

- **phases**: 1 to 8, in order. The first has no `when`; each later one has a condition (the Rules tab's conditions,
  `enemyai._cond_text`: distance, HP %, seconds in state, on ground, ...). Names: identifiers (as state names).
- **lanes**: each lane is one HoD Script state named after the lane (so `_ident` rules: letters, digits, `_`, not a
  built-in word; unique over the whole timeline; at most 32 lanes, the language's state limit). The first lane of the
  first phase is where the enemy starts; a phase's first lane is where that phase starts.
- **blocks**: played in order, each `{"kind", ...params, "label"?}`; `label` is an optional short name shown on the
  block (letters, digits, space, `_ - . , ! ?`, at most 40).
- **end** of a lane, after its last block: `{"to": "loop"}` (start the lane over), `{"to": "lane", "lane": NAME}`, or
  `{"to": "random", "choices": [{"lane", "weight"}, ...]}` (2-6 choices, weights > 0).

## 3. Blocks and the script each makes

Times are seconds. "until" blocks wait for a condition but never longer than their `max` (default 5 s, at most
60 s), so an enemy can't hang in a block; `tl_t` and `tl_r` are the timeline's two variables (the language allows 32).
`WAIT(b)` below is `wait S` for a block with `seconds`, or, for one with `until` (or `until_done`):

```
    tl_t = time_in_state + MAX
    while not (COND) and time_in_state < tl_t:
        wait 0
```
(`time_in_state` keeps counting while a lane starts over, so the deadline is always relative; `wait 0` is "until the
next frame", A.2.) `until_done` is `COND = anim_done`, after a `wait 0` so the new animation has started.

| Block (kind) | Fields | Script | Fits |
|---|---|---|---|
| Move (`move`) | `mode` (stop, toward, away, forward, patrol, home, fly, hover, path), `speed`, then `seconds` or `until`+`max` or neither | `move MODE SPEED` (`enemyai.action_text`), then WAIT. With neither it is a setting (zero width) that stays in force for the blocks after it, as in the language | cleanly |
| Wait (`wait`) | `seconds`, optional `to` (a random time between the two) | `wait S` or `wait random(S, TO)` | cleanly |
| Wind-up (`windup`) | `anim`, `seconds` or `until_done`+`max`, `face` (face the player first) | `face player` (if `face`), `anim N`, WAIT | cleanly; on base-game copies beside their own AI the AI check's notes on `anim` apply |
| Attack (`attack`) | `anim`, `seconds` or `until_done`+`max`, `face`, `events`: `[{at, do: shoot / sound / voice / effect / say, ...}]` | `face player`, `attack N`, then each event in time order: `wait (at - previous at)` and its line (`shoot "NAME" speed S angle A [from X, Y]`, `sound N` / `sound "NAME"`, `voice "VX_..."`, `effect N`, `say "TEXT"`), then the rest of WAIT (a fixed time: what is left after the last event; `until_done`: the until loop) | cleanly. Event times must lie inside a fixed-time attack (refused otherwise) |
| Cooldown (`cooldown`) | `seconds`, `stop` (default on) | `move stop` (if `stop`), `wait S` | cleanly |
| Face (`face`) | `to` (player, away, left, right) | `face TO` | cleanly (zero width) |
| Turn (`turn`) | - | `turn` | cleanly (zero width) |
| Jump (`jump`) | `height`, `land` (wait for the landing), `max` | `jump H`; with `land`: `wait 0` and WAIT with `COND = on_ground` | cleanly; base and gravity limits are the AI check's (A.5 `jump`) |
| Shoot / sound / voice / effect / say (`shoot`, `sound`, `voice`, `effect`, `say`) | as the attack events | the one line | cleanly (zero width) |
| Setting (`set`) | one Rules-tab action: gravity, walls, leash, harmless on/off, attack own N, own state N | `enemyai.action_text` (plus `harmless on/off`, `own state N`) | cleanly (zero width; `own state` waits by itself in the engine, shown with its `max` as a guess) |
| If, go to (`goto_if`) | `when` (a condition), `lane` | `if COND:` / `    goto LANE` | cleanly: a condition checked between blocks |
| Chance, go to (`goto_chance`) | `percent`, `lane` | `if chance(P):` / `    goto LANE` | cleanly |

Conditions are the Rules tab's (`_cond_text`), so "distance to the player", "HP below X", "seconds in this state", "on
the ground", "wall ahead" ... all work in `goto_if`, in `until` and as phase conditions. A random branch with more than
two ways is the lane end `random`:

```
    tl_r = random(0, TOTAL)
    if tl_r < W1:
        goto A
    elif tl_r < W1 + W2:
        goto B
    else:
        goto C
```

**Not in the timeline (stays Script-only, opens read-only, section 6):** `while`/`every` written by hand, variables
other than `tl_t`/`tl_r`, expressions as block values (a block's numbers are plain numbers), `hitbox` (it must be said
every frame it hurts: a per-frame loop, not a block), `velocity`, `offset`/`opacity`/`rotate`/`scale`/`show`/`hide`,
`teleport`, `heal`, `form`. These can be added later as blocks where a plain shape fits; v1 keeps the list above.

## 4. Lanes, loops and phases

- **Loops:** a lane whose end is `loop` starts over (the state reaches its end and starts again from its top, A.1). A
  lane with no timed block at all runs every frame: that is the "watch" lane (move toward the player, `goto_if` close
  enough). Instant shoot blocks in such a lane fire every frame: the existing shot warning (`shot_warnings`) says so.
- **Phases switch between blocks.** Every lane of phase k checks the conditions of the later phases, latest first,
  before each of its blocks and before its end:
  ```
      if hp_percent < 25:
          goto final_start      # (phase 3's first lane)
      if hp_percent < 50:
          goto rage_start       # (phase 2's first lane)
  ```
  So a phase starts at the end of the block that is running (a boss finishes its swing, then turns), never in the
  middle of an attack, and a phase is never left for an earlier one. Lanes of the last phase check nothing. That
  costs a few lines per block; the size limits (20000 characters, 61440 bytes) are checked by the compiler as today,
  and the tab shows the size the AI check reports.
- A phase's "on entering" blocks are the start of its first lane, whose end can go to another lane so they run once.
- **Lanes go only to lanes of their own phase** (`goto_if`, `goto_chance`, the lane end): the compiler refuses a
  reference into another phase, so a phase is left only by its checks and never for an earlier one (review 2026-12-12).
- A phase condition can't be "seconds in this state" or "always" (refused): `time_in_state` starts again at every lane.
- An `until` block checks the phase conditions only when it ends: its `max` (at most 60 s) is also the longest a phase
  switch can wait. The tab says so beside `max`.

## 5. The script it makes (canonical form)

`timeline_to_script` writes one fixed shape, with marker comments the round trip reads back:

```
# timeline 1
# phase calm
state stalk:
    # block move
    move toward player 1.2
    tl_t = time_in_state + 4
    while not (distance(player) < 120) and time_in_state < tl_t:
        wait 0
    # block goto_if
    if distance(player) < 120:
        goto slash
# phase rage when hp_percent < 50
state rage_lane:
    ...
```

- `# timeline 1` (the format), `# phase NAME [when COND]` before a phase's first lane, `# block KIND[: LABEL]` before
  each block's lines; the phase checks and the lane end follow fixed patterns. Numbers through `enemyai._num` (no
  exponents), names through `enemyai._q` / `_ident`.
- The compiler also returns a **block map**: for each block its (phase, lane, index) and its first and last script
  line, for the preview's playhead (section 7) and for an error on a line (shown on its block).

## 6. Round trip with scripts

- **Timeline → script:** "Edit as script" works as for Rules and State machine: the made script goes into `ai.script`,
  `level` becomes `script`, and `ai.timeline` is kept beside it (as `_check` keeps the other forms today).
- **Script → timeline:** `script_to_timeline(script)` reads the canonical form back (the markers say where each block
  starts and which kind it is; the lines give its values). It then **proves itself**: it compiles what it read with
  `timeline_to_script` and compares that with the script (line by line, trailing spaces and blank lines ignored).
  - Equal: the timeline opens editable with the script's values. So a script made by the timeline, with numbers,
    names or conditions changed by hand within the shapes above, comes back losslessly; a timeline made, saved, opened
    as script and back is identical.
  - Not equal, or not in the canonical form at all (a hand-written script, a Rules or State machine AI shown as
    script, a marker removed, a line added): the Timeline tab opens **read-only** and `ai.level` stays `"script"`, so
    the script the user wrote is what is checked, built and run (never the stale timeline beside it). `level` becomes
    `"timeline"` only when the read-back proved equal, or after the user confirms "rebuild from the timeline you had". It shows the last timeline kept
    (`ai.timeline`, if any) greyed out, or nothing, and a note: "This script has lines the timeline can't show (line N:
    `...`). Edit it as a script, or rebuild from the timeline you had (your script edits are dropped)." Never silently
    lossy: nothing the user wrote is dropped without that question.
- Switching from Rules / State machine to Timeline starts an empty timeline (one phase, one lane) unless the AI has a
  timeline already; nothing is converted automatically (as switching between those two works today).
- The server op: `POST /api/enemylib/ai` with `timeline_from_script: SCRIPT` answers `{timeline}` or
  `{readonly: NOTE, line}` (enemymaker.py, a few lines; the work is in `enemytimeline.py`).

## 7. Preview

- **The existing preview, unchanged:** the AI page's room preview (enemies_ai.js `aiCheck` / `simLoop`: the
  sprite, the character, the room, shots, speech bubbles) and "Preview in game" (enemies_preview.js) run on whatever
  `enemyai.check` makes, so they work for a timeline AI with no change.
- **A playhead on the timeline:** the preview trace gets the VM's program counter: `compile_script`'s meta gains
  `lines` (code offset → script line, recorded as each statement is emitted; the bytecode is unchanged) and
  `enemyai.simulate(detail=True)` adds `"pc"` to each row's detail (Python preview only; the C++ engines don't change).
  The `ai` op returns `pc_lines` and the block map for a timeline AI, and the Timeline tab marks the block running at the
  preview's time (state from the row, line from `pc`, block from the map), with a cursor moving along the lane.
- **Seconds ruler:** the lanes are drawn on a time scale (px per second, zoomable); an "until" block is drawn at its
  `max` width with a dashed end ("up to"); zero-width blocks are narrow chips.

## 8. The tab (UI)

New file `tools/editor/static/enemies_timeline.js` (+ its CSS in `enemies_timeline.css`), loaded after
enemies_ai.js; it renders into `#ai-timeline` when `ai.level === 'timeline'`.

- **Phase bar:** phases as tabs (+ phase, rename, its condition, remove); the shown phase's lanes below.
- **Lanes:** a row per lane: its name (rename renames every reference, as State machine renaming does), the blocks,
  and its end (loop / go to lane / random with weights) at the right. "+ lane".
- **Palette:** block kinds as chips above the lanes; drag one onto a lane (or click it: added at the lane's end).
- **Dragging** (pointer events, so headless tests can drive them): drag a block along its lane or onto another lane
  to move it; drag its right edge to change its time (snaps to 0.05 s; Shift: free); Delete key or × removes it.
- **Inspector:** clicking a block shows its fields below the lanes (the Rules tab's controls reused: `condHTML`,
  move and face selects, the shot list, the Sounds… picker); changes redraw the block at once.
- **The AI check** (status line, warnings, preview) runs as for the other tabs on each change (`changed()`); an error
  on a script line is shown on the block that made that line.
- Undo: the Enemy Maker's own undo (`edit()`), as the other tabs.

## 9. Files

- New: `tools/hodlib/enemytimeline.py` (compiler, reader, block map), `tools/hodlib/test_enemytimeline.py`,
  `tools/editor/static/enemies_timeline.js`, `enemies_timeline.css`, `tools/editor/static/tests/timeline.js`.
- Small edits: `hodlib/enemyai.py` (`LEVELS` + "timeline", `to_script`, `_check`'s message, meta `lines`, simulate
  `pc`); `hodlib/enemylib.py` (the two kept-keys tuples); `editor/enemymaker.py` (op `ai`: `pc_lines`, block map,
  `timeline_from_script`); `editor/static/enemies.html` (tab button, `#ai-timeline`, script and style tags);
  `editor/static/enemies_ai.js`: the level panes list in `aiRender` (line ~91), the tab switch and its confirm texts
  (~293-314, incl. `toScript`'s "made from your ..."), `ownParts` / `ownWord` (~321-337), `simPlaysAnims` (~607: a
  timeline plays animations when it has a windup or attack block); `editor/static/editor.js` `ptAiSaysPath` (~6340:
  a timeline says `move path` when a move block has mode "path"). `hodlib/enemyai.strip_spawn` needs nothing (no spawn
  block). `_check` caps the form's JSON at 40000 characters: a timeline is far below that at its 32 lanes x 64 blocks
  only with short blocks, so the tab shows the size error as it comes.
  enemies.html / enemies_ai.js / enemymaker.py are shared with the em-variants session: agreed order by message,
  re-read before each edit.
- Docs: `AI_SCRIPT_REFERENCE.md` is generated (`tools/docs_ai_reference.py`): a section A.11b "The Timeline tab" there;
  CHANGELOG Unreleased; ENEMY_MAKER_START_HERE.md pointer.

## 10. Tests (offline)

- `python -m hodlib.test_enemytimeline` (from `tools/`): every block kind → its exact lines; lane ends (loop, lane,
  random weights); phase checks (order, last phase checks nothing); each made script compiles with
  `enemyai.compile_script` and runs in `enemyai.simulate` (e.g. the attack's sound event fires at its time, a phase
  switch happens at a block end, a random end visits both lanes over many seeds); refusals (bad names, duplicate
  lanes, unknown lane, event outside its attack, too many lanes, `max` out of range); the round trip (made → read →
  identical; a number changed by hand → read back; a hand-written script / removed marker / extra line → read-only
  with the right line); the block map's lines; `enemyai.check` accepts `level: "timeline"`; the preview trace's
  `pc` maps to the right block.
- `tools/editor/static/tests/timeline.js` (headless Edge, `run_suites.py timeline`): the tab shows for "only my AI";
  palette drag adds a block; drag reorders and moves between lanes; edge drag changes the time; the inspector edits a
  block (move speed, attack event, condition); phases add/rename; lane rename updates references; random end weights;
  the AI check runs (status OK, script made); the playhead marks a block while the preview plays; Edit as script →
  back to Timeline is lossless; a hand-edited script opens read-only with the note; save and reload keeps the timeline.
- The existing suites that touch the AI page (enemymaker, ownai, enemylib, customenemies) and `vm_test.py` still pass.

## 11. Game check

The engines run the same scripts as before, so no new engine behaviour needs a game test. One owed check, `C-em-timeline`
(TEST_STATUS_INDEX.md), folded into a Game-sense autoplay run when game testing allows it: a clone with a two-phase
timeline (wind-up, attack with a sound event, cooldown, random end; phase 2 under 50 % HP) behaves as the preview
showed (the phase switch after a hit takes it under half).

## 12. Playable characters too: one block model, two views, two compilers (T-charmods-behaviour-graph)

User 2026-12-12: "but not just enemies, make timeline/graph behaviors for playable characters too". Sections 1-11 are
the enemy side and stay as built. This section adds characters and the shared parts.

### 12.1 The two views

- **Timeline: one move's frames.** Rows (tracks) on a seconds ruler, as the enemy lanes: the move's animation segments,
  hit box windows, movement, cancel windows and instant events, so wind-up, active and recovery are visible as the
  spans where the hit box track is empty, full, empty. For an enemy the existing lanes are this view (one lane = one
  pattern played in order); for a character it is one move.
- **Graph: the logic between moves.** Nodes and arrows. A node is a lane (enemy) or a move (character); an arrow is a
  transition with its condition: an input (button, direction + button, hold), a condition (distance, HP, on the
  ground ...), a chance, or "when it ends". For an enemy the arrows are exactly the lanes' `goto_if`, `goto_chance`
  and lane ends already in the timeline, so the enemy graph is a second view of the same data, not new data: dragging
  an arrow from lane A to lane B adds a `goto_if` block at A's end (condition chosen in the inspector), and an arrow's
  inspector edits that block. (The State machine tab stays as it is: it is a different, older format with rules on
  states, and nothing is converted between it and the timeline.)

### 12.2 The shared model (`tools/hodlib/bhmodel.py`, used by both compilers)

```json
{"nodes": [{"name": "slash", "tracks": [{"kind": "anim", "spans": [{"at": 0, "len": 0.3, "motion": "windup"}, ...]},
                                         {"kind": "hit", "spans": [{"at": 0.3, "len": 0.15, "box": [24, 8, 20, 12], "power": 1.0}]},
                                         {"kind": "move", "spans": [{"at": 0, "len": 0.2, "vx": 120}]},
                                         {"kind": "cancel", "spans": [{"at": 0.35, "len": 0.2, "to": "slash2"}]},
                                         {"kind": "events", "at_times": [{"at": 0, "do": "mp", "n": 5}, {"at": 0.3, "do": "sound", "cue": "..."}]}],
            "length": 0.6, "end": {"to": "idle"}}],
 "edges": [{"from": "*", "to": "slash", "on": {"input": "x", "dir": "forward", "where": "ground"}}]}
```

- **What is shared:** names (identifiers, unique), the seconds grid (snap 0.05 s, lengths 0.05-10 s), spans on tracks
  (start, length, inside the node's length, no overlap within a track), the condition and input vocabulary, edges and
  their checks (no edge to a missing node, at most N per node), and the JSON size cap. `bhmodel.check(model, target)`
  normalises and refuses with "node X, track Y, span N: why", as enemytimeline's "lane X, block N: why".
- **What is per target:** the block kinds each compiler takes (`bhmodel.KINDS[target]`): enemies keep the sequential
  blocks of section 3 (their language plays blocks one after another, so an enemy node is a lane of blocks, compiled
  by `enemytimeline.py` unchanged); characters use tracks of spans (a script state runs every frame, so parallel
  tracks map directly to "is t inside this span" tests in `update`).
- `enemytimeline.py` keeps its own compiler and read-back; it takes the shared name and number helpers from
  `bhmodel.py` once both exist (a move of code, no change in output: its 132 tests must stay green).

### 12.3 Characters compile to the move library (Lua), not a new runtime

The Character Builder (`tools/charhost/charbuild.py`, page `charbuild.html` on the Mod Loader) already makes host
characters with scripted moves: `tools/charhost/moves/runner.lua` declares each move's script states, runs one input
dispatcher with triggers, and gives each move helpers (`M.vx`, `M.vy`, `M.hit` = `hod.strike`, `M.motion`, `M.landed`);
`movelib.make` writes the mod's `moves.lua` and `moves.json`. A graph-made move is one more entry in that list:

```json
"moves": [{"custom": {"name": "slash", "model": { ...12.2, the nodes of this move and their edges... }}, "anims": {"windup": 12, "swing": 13}}]
```

`hodlib/charmoves.py` compiles it into a move part of the same shape as `moves/<id>/move.lua`
(`return function(M) ... return {states, input, hurt} end`), so `movelib.lua` puts it where `--@@MOVES@@` is like any
library move. One script state per node (the frame's free slots count it, as today) and one named motion per anim
name (the frame's free motion ids count them; `movelib.make` refuses past them). **It brings no runner trigger:** the
runner calls each move's `input` hook on every read before the library triggers, so the move's own hook tests all its
edges there (entry edges from "*" in the game's ground or air states, cancel edges from its own node inside their
window), with its own one-or-two-reads-early buffer for direction + button (the runner's applies only below state 26),
"forward" / "back" by the facing, the backdash bit 0x200 itself, and enters the target with `hod.set_state`, returning
the read with that button taken out. `movelib.check` refuses a custom entry input that a library move in the list
uses (`TRIGGER_INPUTS`: the custom hook would take it first), and two edges from one place on one input.
Blocks and the calls they use (all already in HODMOD_REFERENCE_FOR_AI.md §10.3 / BEHAVIOUR_API_SPEC.md):

| Block | Lua it makes | API |
|---|---|---|
| Input trigger: button (X, Y, B, Jump, RB, backdash), direction + button (forward, back, up, down; the runner's one-or-two-reads-early rule), hold (a button held N s, fires once per hold), where (ground, air, any) | the move's own `trigger = {consume, dir, test}`; hold: an `input` hook that keeps the press time in `hod.vars(p)` | `hod.on("input")` words (runner); `held` / `pressed` bits |
| Enter the move / play an animation | the node's state `{id, motion}`; an anim span after the first: `hod.play_motion(p, name)` at its start | `hod.state{motion}`, `hod.play_motion`; the motions file maps names to the body's animations (`anims`, as library moves) |
| Hit box window | each frame inside the span: `M.hit(p, dir, {ahead, up, hw, hh, power = M.power(p, scale), repeat})` | `hod.strike` |
| Movement | inside the span: `M.vx(p, facing * vx)` / `M.vy(p, vy)` each frame (or once at its start: "impulse"); a held span sets the speed it set back to 0 on the first frame after it (on the node's last frame when it runs to the node's end) unless it is `keep` or a held span setting that speed starts right at its end (T-charmods-custom-move-span-stop, 2026-12-13) | `hod.set(p, "velocity.x/y")` |
| Cancel window into another move | inside the span the target move's trigger also fires from this move's state (its test reads `hod.vars(p).cm = {node, t}`) | runner dispatcher, `hod.set_state` |
| MP cost | the trigger's test refuses below the cost (`p.mp`); the state's `enter` spends it | `hod.get(p, "mp")`, `hod.spend_mp` |
| Cooldown | the trigger refuses until `v.t` passes the time the move set at its enter | `hod.vars`, the runner's clock |
| Sound / voice | `hod.sound(cue, p.x, p.y)` at its time | `hod.sound` (cue of a bank the mod declares: the character's voice bank from the builder, or a sound asset) |
| Native-move reset | `hod.reset_attack(p)` at its time (a move that ends a native attack early) | `hod.reset_attack` |
| Invulnerable window | the move's `hurt` answers `{cancel = true}` while t is inside the span | `hurt` answer (runner chains it) |
| End | `hod.set_state(p, M.IDLE)` on the ground, `M.FALL` in the air, or the next node | `hod.set_state`, `M.landed` |

Runner edits (review 2026-12-12): `M.hit` takes `o.key` (strikes with one key share a target's repeat window, so
the compiler gives each hit span its own key 1-127; library moves keep 0), and `hod.state` passes `mirror`. Custom
nodes are declared with `mirror = true`: a remote copy then runs `update` as a replay (sounds and `hod.play_motion`
play there too; owner-only calls answer false), starting the node's clock in `update` because `enter` runs only on
the owner. A node may be an `air` state (`hod.state`'s `air`). Calls only newer proxies have (`hod.reset_attack`,
`hod.is_replay`) are taken with `rawget` and skipped when missing. A hold edge's button is kept from the game from its
first press while it charges (a tap of it then does nothing natively).

**API gaps (not faked; the block is left out or limited until the API has them):**
- **Seconds, not frames (v1 choice, not an API gap):** spans are in seconds on the state's `update` clock. The API
  can do more, left for later: `p.body.frame` and the host fields `motion` / `frame` (spec v0.21) give the frame
  drawn, so "on frame N" spans and cancel windows *out of* a native attack by its frames are possible; the state key
  `motion_end(p)` (spec) can end a node when its animation ends instead of after a set length. A motion's `speed` is
  accepted but not applied (spec), so a node's length is set by hand to its animation's.
- **Charge release:** firing on release (the input event's `released` word) is possible; v1 fires when the hold time
  is reached.
- **Voice cue names:** the builder renames the donor's cues (`host-voice-bank`); the page lists the cue names it knows
  for the chosen voice; a cue the bank doesn't have is silent in game (the compiler can't check the bank offline).
- **Online:** hit boxes and velocity act on the owner's machine (hits count only on the attacker's); with `mirror`
  the copies show the later motions and play the sounds. `mirror` is not yet checked in the game: part of
  `C-charmods-behaviour-graph`.

### 12.4 Where the character editor lives: the Character Builder

In the Character Builder's Moves panel ("Make your own move" beside the library list), not the Enemy Maker and not
the Character Viewer. Why: the builder already owns everything a move needs (the frame and its free slots and motion
ids, the chosen body's animation list for the anim track, the trigger rules, the moves list it writes into the mod);
the Enemy Maker edits enemies, whose AI is a different language and engine; the Character Viewer only shows the
game's own characters (read-only, no mod is made there). The shared parts are their own files: `hodlib/bhmodel.py`
(model and checks), `hodlib/charmoves.py` (character compiler), `enemytimeline.py` (enemy compiler, existing), and
one browser module `tools/editor/static/bh_graph.js` (the graph view: nodes, arrows, drag to connect, an inspector
callback) mounted by both the Enemy Maker's Timeline tab (lanes as nodes) and the Character Builder (moves as nodes);
the character track timeline is `tools/editor/static/bh_tracks.js`.

### 12.5 Build order (each piece offline-proven, one Sonnet high review each, then committed)

1. Done 2026-12-12: `bhmodel.py` + `charmoves.py` + the runner's two edits, `movelib.check` / `make` / `lua` take
   `custom` entries, and `tools/hodlib/test_charmoves.py` (55): every block's Lua lines; refusals; movelib's slots,
   motions and input clashes; the compiled move run in the engine's own Lua (`moves/offline/lua_run.c`, as
   `test_nativemoves.py`; skipped with a note without the checkout's clang) with a mock game: the input starts it, MP
   is spent, each hit box strikes only inside its window with its own key, the cancel goes to the next node, a hold
   fires once and hides its button while charging, the invulnerable window cancels hits, cooldowns, the D-pad-late
   read, a replay copy, the move ends in idle.
2. (merged into 1.)
3. Done 2026-12-12: `bh_tracks.js` + `bh_graph.js` in the Character Builder (each new JS file gets its own route, as
   `charbuild_moves.js` in `movelib.handle_get`), a `/api/charbuild/custom_check` op (the model checked and compiled,
   the Lua shown), and a headless suite `tests/charmoves.js` (add a move, drag spans, connect moves, the check runs,
   save and reload keep it).
4. Done 2026-12-12: `bh_graph.js` in the Enemy Maker's Timeline tab (lanes as nodes, arrows as goto blocks), and the
   timeline suite extended (62).
5. Game check (row added 2026-12-12, owed): `C-charmods-behaviour-graph` (TEST_STATUS_INDEX.md), folded into a Game-sense autoplay run of a host
   character with a two-move graph (input, hit box window, cancel, MP cost) when game testing allows; no launch now.
6. Done 2026-12-13 (offline): a held Movement span stops its speed at its end (`keep` opts out: "keep going after");
   the preview slides the body frame by frame as the compiled move does (with about 600 px/s² of gravity while no held
   span sets vy; a guess, ENEMY_AI.md "Gravity" is the enemies') and zooms to keep the node's path on the canvas; an
   animation whose own frames carry an attack box (the opd's box 1; `charbuild.body_info` -> the plan's `strikes`) gets
   a "hits by itself" warning, its box drawn orange in the preview, and a Build note (Simon's 7, 8, 9). Game check:
   `C-charmods-custom-move-span-stop`.
7. Done 2026-12-13 (offline): own animations (T-charmods-move-art, `docs/research/charhost/CUSTOM_MOVE_ART_DESIGN.md`):
   the parts file's `body.art` (PNG strips), a move's animation `"art:<name>"` (resolved at build to after the donor
   body's animations), the mod carries the PNGs and `move_art.json`, and `host-body-art` merges them into the player's
   copy of the body (`hodlib/moveart.py`: new pages `f_mv<H>NN.csr`, palette `c_mv<H>.col` in the body's free rows,
   frames with the stand frame's hurt box). Page: the Own animations box, the picker and the preview. Tests:
   `test_moveart.py`, `test_charbuild.py` (a Simon with two own animations assembled), page suite charmoves.js 67/67.
   Game check: `C-charmods-move-art` (kit `work/gtc7/make_charmod_art.py`, with the span-stop checks folded in).
