# Game-sense design plan: how to build an agent that reads, plays and tests a game

A game-agnostic plan, written from how Game-sense (`tools/hodsense`) was built for one game, to hand to another AI
session that has to build the same kind of tool for a different game. Everything marked **Example (HoD)** is from
the original game (a 2D action-platformer run as a recompiled PC process) and is there only to show what a concrete
answer looked like. Do not copy those numbers; find your game's own.

---------------------------------------------------------------------------------------------------

## 0. Start here (one page)

**What it is.** A command-line tool plus Python API that lets an AI agent test a game without a human: it reads the
game's state straight from process memory (positions, hit boxes, map cells, menus, HP, save data), drives the game
through a virtual gamepad, moves and fights on its own, plays a whole stage to its end, and runs "kit" files: JSON
test scripts whose expects are judged by reads, not by looking at screenshots. Each run writes PASS/FAIL with the
evidence.

**The 8 layers (bottom to top).**
1. **Access**: read (and in rare cases write) process memory; offline snapshot replay; window capture without focus.
2. **Input**: one virtual pad per test slot, served by a small daemon; the game reads it in the background.
3. **Sense**: typed field table -> sampled frames (players, enemies, boxes with roles, camera, map grid).
4. **State readers**: scene/loading, menus (learned cursors), save/inventory, status, hit timeline, sound.
5. **Navigation**: collision grid -> stand spots -> calibrated move primitives -> A* -> driver that replans.
6. **Actions**: strike, intercept, use item, open chest, hunt flyers; each ends in one PASS/FAIL line.
7. **Autoplay**: a generic goal loop (explore, find boss, fight, heal, recover) with learned danger and stall breakers.
8. **Runner**: kit files (setup, steps, expects), custom test levels, results recording, lock/no-focus rules.

**Build order in one line:** reads you can trust -> overlay to prove the reads -> pad input -> box roles -> menus/scene
-> minimal kit runner -> nav -> actions -> autoplay -> gimmicks -> fold every feature check into autoplay runs
(details and reasons in section 3).

**The 10 hard-won rules.**
1. **Read, never guess.** If a value is not read from memory, say so in the output (`source: guess`) and treat it as
   a failure risk. Guessed hurt boxes cost minutes of zero-damage swinging.
2. **Tag every fact** with where it came from (`[code]`, `[live]`, `[data]`, `[guess]`) and the run that confirmed it.
3. **Prove reads on a picture** (overlay of boxes/cells on a real capture) before building anything on them.
4. **Every module has an offline selftest and a simulator** behind the same interface as the live game.
5. **Never take window focus and never grab the full screen**; capture the game window only, input via a pad the game
   reads in the background.
6. **Instrument before you fix**: per-tick traces and key-moment shots. Hypotheses get disproved by traces.
7. **Learned data has caps and expiry**: one bad sample must not poison all later runs (cap reach, expire failed moves).
8. **Know which build you are testing**: log the hash of every injected/runtime file and refuse defaults that can
   silently test an old build.
9. **One test at a time under a lock**, own PIDs only, a fixed test copy of the game, never touch the real install.
10. **Feature checks ride the autoplay run** (hooks at events), not hand-scripted one-off walks.

**First-week milestone.** By day 5: `sense` prints every player/enemy with position, HP and boxes; `overlay` draws
them on a captured frame and they line up; the pad daemon makes the character walk to an x read back from memory;
`nav goto` crosses a flat test level with one jump; one kit file runs end to end and writes a PASS row.

**Ask the owner first** (full list in section 10): how the game runs (emulator/runtime/native), whether memory reads
are allowed, which virtual-pad driver is already installed (never install one yourself), focus rules, where test
copies may live, whether a level editor or save editor exists, the lock/holder protocol, and where results go.

---------------------------------------------------------------------------------------------------

## 1. Goals and the problem solved

**The problem.** Agents testing a game by hand judge screenshots and drive input with throwaway scripts. Positions,
collision, hits and menu state get guessed from pixels; results are not repeatable; each session reinvents the
driving; every check needs a human to look.

**Goals, in the order they arrived (each widened the last):**
1. **Sense**: read every player and enemy, their boxes, map cells and camera from memory, so a test never judges
   from pixels. An overlay draws the reads on a capture to verify them.
2. **State**: menus (which screen, cursor, go to an item by name), scene/loading state with `wait_until`, save and
   equipment by item name with diff, player status and drops, hit/damage timeline, multi-instance desync compare,
   sound meter. Goal: every kind of owed check has a machine read.
3. **Kit runner**: one JSON kit file = one full check, run end to end with no judgement calls: set up a test copy,
   install the test level and mods, launch, run steps, judge expects, record results, stop the game by its own PID.
4. **Navigation and actions**: move anywhere reachable, dodge, open chests, use items, attack, intercept a moving target.
5. **Autoplay**: `play --until clear` plays any stage to its end with a generic agent. Nothing in it is about one
   stage or one boss.
6. **Folded checks**: every feature check rides an autoplay run via hooks; the tool becomes the only way to test.
7. **Shareable**: kit files carry no PC paths; per-PC paths live in a local config not in version control.

**Design principles that held throughout.**
- Reads only. The one memory write in the original tool ends a stage through the game's own time-up path, because a
  plain test level has no other end. Every other effect goes through the pad, like a player.
- Every command ends with exactly one `PASS ...` or `FAIL ...` line and exit code 0/1 (autoplay: 0 met, 1 fail,
  2 gave up within limits). Agents parse that, never free text.
- Everything works offline from a saved memory snapshot or a simulator, so most bugs are found without the game.

---------------------------------------------------------------------------------------------------

## 2. Architecture layers

All Python with `ctypes` only (no installs) in the original; any language with process-memory access works. One
CLI (`tool.py <cmd>`) plus an importable API; each domain module is a "part" with its own `--selftest`, registered
in one table in the main file.

### 2.1 Memory access through the emulator or runtime
- `Live`: reads the game process (Windows `ReadProcessMemory`; Linux `process_vm_readv` or `/proc/pid/mem`).
  If the game runs in an emulator or recompiled runtime, find the mapping from guest address to host address once.
  **Example (HoD):** guest address G lives at host base + G (a fixed 4 GiB base); big-endian guest, so every typed
  read byte-swaps.
- `Image`: the same read API over a saved snapshot file (`--save FILE`, `--snapshot FILE`), so every parser runs
  offline and a bug report can carry the exact memory that caused it.
- `Recorder`: saves the blocks a command read, for replay.
- A **field table**: `name -> (base, offset, type, source tag)`. Every address in the tool lives in one table with a
  tag; nothing is a bare magic number in logic code. A `offsets` command prints it.
- Writes: a separate, explicit `write` used by named steps only, never by sense code.
- Reads of lists the game rebuilds each frame can land mid-rebuild: read 3 times and keep the best (most complete)
  read. **Example (HoD):** the collision lists are cleared and re-registered every frame.

### 2.2 Input via a virtual pad
- A **pad daemon**: one virtual controller per test slot, plugged once, serving a tiny line protocol over localhost
  TCP (`set A,R` / `reset` / `stick F` / `quit`). One thread per connection; release all buttons when a connection
  ends (a held connection once locked out every later client).
- The game must read the pad **in the background**, so no focus is needed. Check this on day 1.
- **Menu presses get dropped** when they come faster than about 1 s apart (measured, game-specific): a cross-process
  stamp file enforces the gap, and every menu press is followed by a re-read and at most one retry.
- Before each test case the runner sends a real request to the daemon and restarts it if it does not answer.
- The pad library may need a different Python environment than the rest (it lives in user site-packages). Never
  `pip install` it on the host: the package can launch a driver installer. Use what is installed; if it is missing,
  print a message for the owner.

### 2.3 Sense: frames
- `Mem` (typed reads) -> `Sense` (samples the entity table and box lists into a **frame**: players, enemies, boxes
  with roles, camera) -> `Grid` (collision cells from memory or from a level file) -> `Camera` (world to screen px)
  -> `overlay()` draws cells and boxes on a window capture.
- Box **roles**: hurt box (can be hit), attack box (deals damage), guard, contact damage (a hurt box that also hurts
  on touch). Each box records its **source**: `list` (registered by the game), `default` (a known fixed box),
  `guess` (made up from feet position). Downstream logic must know which it got.
- A `census` command prints every distinct (owner, side, flags, shape) seen, to confirm roles for each new enemy/move.
- Hits: with no damage-event hook, a sampled timeline (>= 60 Hz) attributes damage to "whose attack box overlapped
  the victim's hurt box this sample or the one before", else "no attack box seen".

### 2.4 Scene and state readers
- **Scene**: presence/mode byte (title, menu, stage, lobby...), stage clock, loading flag, message box open.
  `wait COND --timeout S` polls until true.
- **Menus**: find the active page object and its cursor word; learned per page handler (section 5); `goto`/`select`
  by name walk a learned graph and re-read after every press. Menus that are not part of the main menu system (pause
  menu, chat wheel) are found by heap scans for their object type and cached (and the cache re-validated: a stale
  cache was a review MAJOR).
- **Save/inventory**: equipped items and owned counts by item name (from a name catalogue), with a before/after diff.
- **Status**: HP, MP, i-frames, invulnerability, drops on the floor, pickups.
- **Hits timeline**: hit, heal, hurt, kill, spawn, death, respawn, sound events with times.
- **Multi-instance**: per-process reads, players matched by number, enemies by network id; desync compare.
- **Sound**: per-process audio peak meter; optional loopback capture matched against the cue's own waveform.
- **Limits**: walk the game's own free lists to report object/file handle exhaustion without writing.

### 2.5 Navigation map from collision data
- `Model`: movement constants per character, calibrated live (walk speed, gravity, jump rise with short and full
  hold, air jumps, slide, backdash, crouch height, swim).
- `NavMap`: stand spots (cells with floor under and room above) -> edges = move primitives (walk, short jump, full
  jump, air jump, drop, slide, hop, dive, swim, ride a lift, warp, break a wall) checked by simulating the arc
  against the grid with margins -> A*.
- `Nav` driver: execute one primitive, read the result, replan when off course; dodge, block, hop over threats.
- Moving platforms and switches are **ride moves** in a separate module; gimmick objects (warps, breakable walls,
  lifts) are found by object-type heap scans and stamped into the grid.

### 2.6 Act / fight / hunt
- `Actor`: walk to x, face, strike with a named move; reach per move learned from the player's own attack box.
- `Track` + `intercept`: predict target motion; choose ground, jump or dive strike to meet it.
- Item use, heal, chests, levers, two-player moves; each act command ends in PASS/FAIL.
- `hunt`: flying or high enemies: walk under, jump plan, reach hop, wake sleeping flyers from range, never chase one
  that flew past.

### 2.7 Autoplay (`play`)
- `Agent`: a goal loop over bounded actions: explore rooms, locate the boss area from evidence, travel, fight what is
  in the way or cheap to kill, heal when low, recover when stuck, fight the boss, report.
- `BossLearner` and enemy memory feed danger maps and target choice (section 5).
- `StallWatch` and budgets: stand-still dodges, retreat counts, per-target commit time, global minutes/deaths limits.
- `Hooks`: `--snap EVENT` (store a frame at an event) and `--at EVENT=COMMAND` (run a tool command between
  decisions, buttons released). Events: start, room[:N], boss, boss_dead, kill[:NAME], death, every:S, end.
- The same `Agent` runs against `LiveBody` (real game) and `SimBody` (room-level simulator).
- `--report FILE`: result, why, goal reasons, timeline, snaps, hook outputs, swing log, boxes seen.

### 2.8 Steps/kits runner, test levels, results
- `Setup`: build a test copy of the game at one fixed path, install the test level and mods, start and stop it,
  remove it (only if it carries the tool's ownership marker); logs copied out before removal.
- `Runner`: validate kit, run steps, substitute variables, judge expects, record results (section 6).
- `levelkit`: from a level file, generate a starting kit with one case per placed object, in walking order.

### 2.9 Results recording
- `results.json` in the run folder first; then one appended section in the shared results markdown (append only new
  bytes, keep the file's line endings); then in-place update of the matching rows in a status index (located by
  table header, old evidence kept after the new). ERROR (setup broke) is never written into the index.

### 2.10 Lock, holder, no-focus
- The runner refuses to launch without `--lock-ok` and never takes the lock itself. A shared lock file names the
  current holder; `--holder TEXT` must match 12+ characters of that line. Unset lock file = single user, `--lock-ok`
  alone.
- No focus, no full-screen capture, stop by own PID, one test at a time (section 8).

---------------------------------------------------------------------------------------------------

## 3. Build order and why

| Step | Build | Why it comes here |
|------|-------|-------------------|
| 1 | Memory access + field table + `sense` + snapshot save/replay | Everything else consumes positions and boxes. Wrong reads poison every layer above. |
| 2 | Window capture + `overlay` | The only honest proof that positions, boxes, camera and cells are right. Do it before trusting any read. |
| 3 | Pad daemon + `walk`/`face`/`strike`/`press` | Closes the loop: act, then read the effect. Calibrate jump here. |
| 4 | `census`, box roles, hit timeline | Box roles are usually guessed wrong first time; fix them before nav and combat use them. |
| 5 | Scene, menus, save, status | Lets a run start a stage, wait for loading, check results by item name. Needed by kits. |
| 6 | Kit runner (minimal) | Turns checks into files early; every later part gets a live kit immediately. |
| 7 | Navigation | Actions and autoplay need movement. Calibrate per character, simulate offline. |
| 8 | Actions (strike, intercept, items, chests) | Needs movement and trustworthy boxes. |
| 9 | Autoplay | Needs nav + act + learned stores. First live run will show which world gimmicks are unmodeled. |
| 10 | Gimmicks (lifts, switches, warps), hunting, learned hurt areas | Driven by autoplay failures on real stages. |
| 11 | Folded kits (hooks) | Once autoplay can reach the end, every feature check rides it. |

**Example (HoD) pace:** the whole stack (15 parts, about 65 commits) was built in about 33 hours by parallel
sessions, each part followed by a reviewer, with live runs between. Parts 1-4 first; the first live run confirmed
the reads with three corrections, which justified building nothing on reads before that run.

---------------------------------------------------------------------------------------------------

## 4. Data needed from a game and how to find it

### 4.1 What you need (checklist)
- **Entity list**: where live objects are, how to tell player/enemy/projectile/item apart, a stable id per object.
- **Per player**: feet x/y, velocity, facing, state/action word, HP/MP (current, max), i-frame/invulnerability,
  local vs remote flag, player number.
- **Per enemy**: x/y, velocity, facing, HP, kind name, dead/dying flags, boss flag, network id.
- **Boxes**: where hurt/attack/guard boxes are registered, their shape and role flags, owner pointer.
- **Map**: grid header (width, height, cell size), cell array, per-cell collision code meanings (floor, ceiling,
  half blocks, slopes, one-way, hazard, water, ledge), room id per cell if the game has rooms.
- **Camera**: world-to-screen transform and back-buffer size (for overlays).
- **Scene**: mode byte, loading flag, stage index, stage clock and limit, result word, message box open.
- **Menus**: active page object, page type, cursor word, row count.
- **Save model**: equipped slots, inventory counts, gold, item id -> name catalogue.
- **Gimmicks**: object types for lifts, switches, warps, breakable walls, chests, floor items.
- **Boss AI words** (later): the state/mode word each boss's think function switches on.

### 4.2 Discovery procedure
Use a method hierarchy, cheapest and surest first, and tag each fact with the method:
1. **Static reading** of the code (decompiler, disassembler, or a recompiled source if one exists): find the entity
   manager, the box registration function, the map loader. Read the struct offsets from the code that uses them.
   **Example (HoD):** cursor words were found by scanning ~100 page-update functions for the same load pattern.
2. **Reuse** offsets from existing mod tools, trainers or the project's own patches, but re-confirm them.
3. **Live memory diff**: change one thing in game (move right, press Down, take a hit) and diff memory snapshots;
   the word that moved by the expected amount is the field. Automate this as a "learn" command.
4. **Live confirm**: the overlay lines up; the value changes the expected way across a scripted action.

Concrete recipes:
- **Position**: stand still, snapshot; walk right one second, snapshot; search floats/ints that grew by roughly walk
  speed; jump and check the y candidate moves and returns. Then find what points to that object (pointer scan) up
  to a global; that global is your entity list root.
- **Type flags**: compare objects you know are player/enemy/item; look for a flags word with a consistent bit.
- **Boxes**: find the function that tests overlaps; the lists it walks are your box lists. Expect them to be rebuilt
  every frame. Print a census, then attack in front of an enemy and see which record appears only during the swing.
  **Example (HoD):** attack box was first assumed to be flag 0x2; live it was "0x1 without 0x8". Until that fix every
  hit read as "no attack box seen".
- **Map cells**: find the stage object; look for a header with two small ints whose product equals a nearby array
  length; draw the array as an image and compare with the level. Then map each code by standing on it or reading the
  collision code. Off-map reads need a defined default.
  **Example (HoD):** 16 px cells, u16 per cell, low byte collision code, high byte room id; an overlay array wins
  when non-zero; two codes first read as hazards were ledges.
- **Camera**: find two floats that change as the screen scrolls; verify with an overlay at several scroll positions.
- **Menus**: press Down then Up on a page; the page-data word that stepped by one is the cursor. Pause menus and
  wheels may be separate heap objects: diff a heap-object snapshot taken with the menu closed vs open.
- **Save**: change equipment in a menu, diff the save block; match ids to a catalogue extracted from game data.
- **Gimmicks**: find one instance via its position, read its type/vtable word, then heap-scan for that word.
- **Quirks of your tools**: editor files may store coordinates in other units. **Example (HoD):** the level
  editor's placed x was 2x the game x; a test enemy spawned outside its pen until found.

### 4.3 Record facts
One table (in code) and one notes file: name, address/offset, type, tag, date and run that confirmed it, and a
"corrected" note when a fact changed. Never write a fact into a shareable guide before it is live-confirmed.

---------------------------------------------------------------------------------------------------

## 5. How learning works

All learned data persists as JSON in a `data/` folder next to the tool and is used on the next run. Pattern:
**record, then avoid**. Every store has a default before learning, a cap, and a way to forget.

- **Menu graph**: `ui learn` finds a page's cursor word (Down/Up diff); `ui explore` follows each row with confirm,
  records new pages, row counts and edges, comes back with cancel (answers message boxes with cancel, stops at rows
  that start gameplay). `goto` walks the graph, re-reads after each press, retries a dropped press once, falls back
  to a known page with up to N cancels when lost.
- **Movement calibration** per character: measured walk speed, jump rise (short and full hold), air time, gravity,
  air jump, slide, crouch height, backdash, swim. Stored per character, used by the nav model and simulator.
- **Move reach** per character and move: the player's own attack box seen during a swing, relative to the feet; keep
  the widest, **cap at 2x the move's default** (one wrongly taken box once made the character stand short for 65
  swings). After 4 no-overlap zero-damage swings, step closer by a fixed amount per miss, keeping a gap to the
  target's hurt edge.
- **Move startup** per move (frames before the attack box appears), learned on every swing.
- **Stage memory** keyed by stage name + hash of the grid: boss area and its evidence, rooms visited, travel time per
  room link, blocked links, death spots, runs/clears.
- **Enemy memory** per kind name: contact damage (% max HP), damage dealt per swing, time to kill, kill count.
  Defaults before learning (e.g. contact 8% max HP, 10 HP per swing). The combat policy uses them: kill when in the
  way and cheap, or chasing and close; otherwise avoid or ignore.
- **Boss learning**: each tick, bin the boss-side attack boxes and contact hurt boxes on a grid relative to the boss,
  mirrored to its facing, with time since it last stood still; each hit taken adds weight where the player stood.
  Moving dangers (projectiles) are tracked by source object and projected ahead (0.3/0.6/1.0 s). Strike spot =
  within reach of the boss hurt box, lowest learned danger; retreat when danger is high; heal first when one mean
  boss hit would kill.
- **Hazards**: hazard cells from the grid; air arcs keep a margin from hurting cells; spots next to hazards get no
  air moves; an air move must still land safely with take-off and release jittered by a few px.
- **Learned hurt areas**: hits with no enemy or attack-box source, repeated (e.g. 3 within a small box within 90 s),
  become a learned hurt box every plan avoids. This catches hazards the grid does not show.
- **Move-failure memory**: an air move that lands elsewhere twice is left out of plans for 90 s, dearer on each miss,
  kept across map rebuilds.
- **Optional hand notes** per boss (avoid/prefer ranges) read if present, never required.
- **Traces for learning bugs**: per-tick real x/y/state next to the planned arc (`--trace-air`), a fight log per swing
  with the boss's boxes, key-moment screenshots (big hit, stuck, death, boss first seen, boss dead) with a cap.

**Limits to design around:** if a death ends the run (no respawn), a learner gets one fight per run. Fix it in the
test level: a weakened clone of the boss (lower HP/damage) so learning can happen.

---------------------------------------------------------------------------------------------------

## 6. Kit, step, expect and result structure

### 6.1 Kit file
JSON, no PC paths. Relative paths start at the kit's folder; player-owned files are named `"$source:NAME"`
and resolved from a per-PC config (`tool.local.json`: games dir, lock file, results file, status index, runs dir,
sources). Kit files are generated by small scripts (regexes escaped by code): edit the script, rerun, `--check`.

```json
{
  "kit": "nav_basics",
  "title": "Navigation basics on a flat test level",
  "status_rows": {"C-nav-goto": ["N1", "N2"]},
  "setup": {
    "copy": "game_test",
    "proxy": "ask",
    "level": {"json": "levels/nav_flat.json", "id": "zznav"},
    "mods": [],
    "start": {"fast": true, "character": 0}
  },
  "launches": [
    {"id": "L1", "title": "one launch, two cases", "cases": [
      {"id": "N1", "title": "walk to the right wall",
       "steps": [
         {"wait": "stage", "timeout": 90},
         {"hs": "nav goto --xy 600 736 --timeout 20"},
         {"read": "frame", "as": "f"}
       ],
       "expect": [
         {"expr": "abs(f['players'][0]['x'] - 600) <= 8", "what": "player stands at x 600"}
       ]},
      {"id": "N2", "title": "jump onto the step",
       "steps": [{"hs": "nav goto --xy 248 640 --timeout 20"}],
       "expect": [{"log": "game", "re": "error|exception", "absent": true, "since": "case"}]}
    ]}
  ]
}
```

Case fields: `id`, `title`, `steps`, `expect`, `skip_if`, `needs` (`user|two-pc|eyes|build|learn`), `note`.
Launch fields can override `setup`; `reuse: true` keeps the previous launch's copy and restarts only the game.

### 6.2 Step verbs (one verb per step)
- `hs "<any tool command>"` (must PASS), `press`, `pad "U+X:120,_:40"` (timed pad script), `hold`, `sleep`,
  `wait COND`, `read KIND` (status, save, scene, ui, frame, mem, file, text...), `watch` (sample over time, with
  optional concurrent pad/tool command), `hits`, `meter`, `mark` (a named point for log `since`), `shot`,
  `end_stage`, `run argv`, two-instance variants.
- `"as": "x"` stores the result; `"$x.key"` substitutes it into later steps.

### 6.3 Expects
- Log (the source name `injected` is this plan's generic name for the log of the code you inject into the game; HoD's kit format calls it `proxy`, and also has `box_proxy|box_game`): `{"log": "game|injected|path:REL", "text"|"re": ..., "min", "max", "absent", "since": MARK|launch|case}`.
- Expression: `{"expr": "<python over vars>", "what": "...", "show": "<expr into evidence>"}` with a helper library
  (`approx`, `has_seq`, `snap`, `bosses`, `hooks_ran`, `play_ok`, `owned`, `equipped`...).
- Eyes: `{"eyes": "...", "shot": NAME}` = LOOK. Never judged by the tool; it only marks that a human must look.

### 6.4 Results
`PASS`, `FAIL` (evidence names the failing step or expect and the value read), `SKIP`, `LOOK` (all reads passed, a
picture needs a look), `NEEDS` (needs user/two-PC/build), `ERROR` (setup broke; never written into the status index).
Status row = PASS when all its cases pass, FAIL on any FAIL, else PARTIAL.

### 6.5 Runner modes
`run KIT --lock-ok --holder TEXT [--launch L1] [--cases N1] [--proxy FILE] [--attach]`; offline `--plan` (print
setup and steps), `--check` (validate files, every hook event, every referenced file), `--coverage` (how many cases
are judged by reads, logs, eyes, user).

### 6.6 Folded example (feature check riding autoplay)
```json
{"id": "B2", "title": "boss fight logs the phase change",
 "steps": [
   {"wait": "stage"},
   {"hs": "play --until clear --minutes 6 --deaths 3 --snap boss --snap boss_dead --at \"boss=overlay b2_boss --scale 0.5\"", "as": "r"}
 ],
 "expect": [
   {"expr": "play_ok(r)", "what": "autoplay met its goal"},
   {"expr": "len(bosses(snap(r, 'boss'))) == 1", "what": "one boss seen at the boss event"},
   {"log": "injected", "re": "phase 2 start", "since": "case"}
 ]}
```
Rules: put the feature on the play level, on the route; read it at hooks, never in a separate walk; at most ~40
hook commands per run, run between decisions with buttons released, never nested `play`/`run`; inputs autoplay
will not make = one bounded command in a hook or a short step between two play steps; menu-only features go in a
`reuse` launch after a played one.

### 6.7 Case-mod pattern
For a test mod with many cases picked by one button and run by another: press "run" only after the mod's log shows
the wanted pick, so a dropped press never runs the wrong case.

---------------------------------------------------------------------------------------------------

## 7. Failure modes met and fixes

Each line: symptom -> cause -> fix. Expect most of these in some form.

### Runtime and environment
- **Old build tested silently** -> the setup defaulted to a checked-in injected runtime file, so a run tested an old
  build; those results had to be thrown away. -> Kits say `proxy: "ask"` (the file must be passed on the command
  line); every launch logs the file's hash and the game PID into the run info; result rows quote the hash.
- **Wrong Python / pad library** -> the pad library lived in user site-packages, while the tool ran isolated (`-I`).
  -> The daemon runs without `-I`, everything else with; a missing library prints "install it yourself" instead of
  installing. Never pip-install a package that bundles a driver: it launched a system driver installer once.
- **Pad daemon refused connections** -> one held connection blocked the single-threaded server. -> Thread per
  connection, release on close, probe before every case, restart if dead.
- **Holder text** -> the runner checks the session's own lock line; runs refused with a vague holder. -> `--holder`
  must be 12+ characters of the actual lock line; error message says so.
- **Test copy left behind / logs lost** -> file locks on removal. -> Retry removal on lock errors, copy logs out
  first, require an ownership marker before clearing a leftover copy; never remove through a link/junction.
- **Copy ignore pattern dropped a needed asset** -> a glob meant for the tool's own folders matched a game file and
  stages crashed. -> Copy with no ignore patterns; link big asset folders instead.
- **Firewall prompt on every launch** -> a new path each run. -> One fixed test-copy path.
- **Partial commits** -> reviewed changes committed with missing hunks broke HEAD. -> A commit helper that commits
  only named files/hunks from a fresh index, and a syntax check of HEAD.

### Reads
- **Box role guessed wrong** (attack flag) -> every hit "no attack box seen". -> Census + live confirmation.
- **Mid-frame list rebuild** -> empty or half box lists. -> Best of 3 reads.
- **Pause menu is not a menu page** -> separate heap object. -> Heap scan, cached, cache re-validated.
- **Editor coordinates in different units** (2x). -> Convert on load, write it in the fact table.
- **Clone enemies with suffixed names** ("name.200") split learned data. -> Map clone ids to base names.
- **Two map codes read as hazards were ledges** -> fixed in the code table with a correction note.

### Menus and input
- **Confirm opens an extra picker** (e.g. a colour picker on character select). -> Press again, wait for the page
  to switch.
- **Cursor resets after leaving a stage** -> always pick explicitly, never assume the remembered row.
- **Dead rows block walks; a row that starts gameplay** -> explore checks the cursor still answers; such rows end
  exploration.
- **Online menus disabled in config** -> a kit setup key to enable them.
- **Dropped presses** under ~1 s spacing -> cross-process press spacing + re-read + one retry.
- **Item use did nothing** -> needed idle state first, the combo held through the HUD's appear time, never while
  hurt; a stat rise counts only past natural regen.

### Navigation
- **Closed breakable wall's cells are solid** -> no route. -> Open those cells and add a "break" move.
- **Jumps start during landing states / slide needs a crouch frame** -> wait out landing states; add the frame.
- **Same short jump into spikes 12 times** -> move-failure memory (two misses = left out for 90 s).
- **Margin refusal**: planner refused every climb with less than 3 px apex clearance (added to stop wobbly climbs into
  spikes), which refused the only route; autoplay gave up. -> When the short hold reaches nothing, plan the full-hold
  jump (more rise). Lesson: every safety margin needs a fallback, and a test that the only route stays plannable.
- **Moving floors and switches** -> ride moves; lever used at its button prompt (attacks did nothing); exiting past a
  platform's end rode back.
- **Knocked onto spikes** -> air arcs keep a margin from hurting cells; `goto` steps off unknown spots first.

### Combat and autoplay
- **Engage mid-air**: the "engage an enemy" interrupt aborted jumps after 1-21 ticks, so enemies cut every climb.
  The first hypothesis (take-off drift) was disproved by a per-tick trace (execution matched the plan within
  0-10 px). -> No engage interrupt during an air move.
- **Guessed hurt boxes**: a flying boss had no registered hurt box; the tool guessed one at its feet; 3 minutes of
  "attack box seen, no overlap", 0 damage. -> After 2 guess misses, replan with an air hunt (walk under, jump plan,
  reach hop); strike spots that drew a miss are left out.
- **Flying enemies that stay high** -> autoplay gave up with enemies alive. -> `hunt` with tries and a time budget.
- **Thrashing between targets**: avoided 23 ranged throws, 0 kills in 130 s. -> Commit to one target until dead, out
  of reach, or budget (20 s / 8 misses).
- **Reach over-learning** -> one bad box, 65 zero-damage swings. -> Cap at 2x default + step closer after misses.
- **Boss stall**: stand spot behind a live attack box; dodged "stop" 11 times. -> StallWatch (3 stand-still dodges =
  spot on hold), path danger cost, HP-aware striking, forced strike after N retreats.
- **Unexplained hits at one spot** -> learned hurt areas.
- **Plain test level never ends** (dormant boss, no exit). -> An `end_stage` step through the game's own time-up path.
- **Boss AI depends on room position** -> the test room must keep the real boss room's coordinates.
- **Death ends the run** -> weak boss clone in the test level so learning gets several tries.
- **Still open in the original** (plan for them): weak-point-only bosses, stage-wide forces (rooms that push or pull
  the player), stage-end chests.

---------------------------------------------------------------------------------------------------

## 8. Testing discipline

- **Offline selftests per module** (`tool.py --selftest nav|menu|run|all`), each with a simulator:
  synthetic memory image for sense; simulated pad; simulated menus that drop presses; grid physics simulator for
  nav (synthetic + real level files); synthetic walker/jumper/flyer for intercept; a room-level world for autoplay
  (enemies, boss pattern, clock, death); a simulated backend for the runner that writes into temp copies of the shared
  result files and validates every kit in the repo.
- **One interface, two bodies**: `SimBody` and `LiveBody` implement the same calls, so the agent's logic is tested
  offline (~50 checks for autoplay: stall model, path danger, boss learner lowering hits on a second fight, limits
  give up with a report, kit steps validate).
- **Snapshot replay**: a saved memory snapshot reproduces `sense` output exactly; attach snapshots to bug reports.
- **Reviews**: one reviewer on each change's diff; repeat until two clean rounds in a row, max 3; only MAJOR/CRITICAL
  findings count. A deeper reviewer only before an actual release. Docs get one review round.
- **Live runs**: only with the owner's OK, under the test lock, on a custom test level, through kits. Each live run is
  recorded once (results section + status row); the run folder keeps results.json, run log, game logs, shots. Fixes
  are made offline afterwards and the rerun is queued explicitly ("built offline, live rerun owed").
- **Facts need live confirmation** before docs claim them; constants in code carry a comment naming the run that set
  them.
- **Evidence first**: add the trace/shot/log that would show the cause, run, then change code.
- **Coverage**: measure how many cases are machine-judged (the original reached ~89%, ~72% with no eyes at all).
  Only checks that truly need human senses, static code reads, or a package build stay out of kits.
- **Task rows**: each tool task has an id, a "done when" test and an evidence pointer.

---------------------------------------------------------------------------------------------------

## 9. Step-by-step build plan for a new game

### Milestones
- **M0 Access and safety** (day 1): owner answers (section 10); confirm the game reads a virtual pad in the
  background; find how to read its memory; fixed test copy; lock file; local config; no installs.
- **M1 Sense**: entity list, player and enemy fields, field table with tags, `sense` and `--snapshot` replay,
  selftest on a synthetic image.
- **M2 Proof**: window capture without focus, camera transform, `overlay` lines up on 3 screens; `census` of boxes;
  roles confirmed live.
- **M3 Input**: pad daemon, `walk --to-x`, `face`, `strike`, `press` with spacing; jump calibration.
- **M4 State**: scene/loading + `wait`, menus (learn + goto), save/inventory by name, status, hits timeline.
- **M5 Runner v1**: kit format, validator, `--plan/--check`, setup/launch/stop by PID, results.json + shared
  results + status rows; one live kit PASS.
- **M6 Test levels**: a generator for plain test levels (walls, flat floor, chosen enemies), installed by the runner.
  If the game has no level editor, pick a quiet real area and teleport-free routes; note it as a limit.
- **M7 Nav**: grid read + code table, model calibration, stand spots + primitives + A*, driver with replan, grid
  simulator selftest; live nav kit.
- **M8 Act**: reach learning with cap, strike/intercept, item use, chests, hunt; live act kit.
- **M9 Autoplay**: Agent goal loop, enemy/boss memory, StallWatch, budgets, hooks, report; room-level simulator; live
  play on a test level, then on one real stage.
- **M10 Gimmicks and hazards**: lifts, switches, warps, breakable walls, learned hurt areas, failure memory, traces.
- **M11 Folding**: convert owed checks into folded kits; coverage report.
- **M12 Share**: guide with only live-confirmed facts, kits with no PC paths, packaged tool.

### Minimal first week, day by day
- **Day 1**: owner checklist answered. Launch the game in a test copy; attach a reader; find the player x/y by memory
  diff; print it live at 10 Hz while the owner or a pad script walks. Confirm a virtual pad moves the character while
  another window has focus. Write the field table with tags. Start the lock file and local config.
- **Day 2**: entity list root by pointer scan; enumerate players and enemies with type flags; HP. `sense` command,
  `--save`/`--snapshot`, selftest with a synthetic image. Window capture without focus.
- **Day 3**: camera transform; `overlay` drawing feet points and boxes; find the box lists; `census`; confirm roles by
  swinging next to an enemy (expect to correct a guess). Best-of-3 reads.
- **Day 4**: pad daemon with one thread per connection; `walk --to-x X` reading position back; `strike`; press
  spacing; jump calibration (rise, air time, gravity) saved to `data/nav.json`. Scene byte + `wait stage`.
- **Day 5**: map grid read and drawn in the overlay; code table started; a plain test level made; minimal runner:
  one kit (wait stage, walk to x, read frame, expect x within 8 px) that launches the test copy under the lock, runs,
  writes results.json and a results section, stops the game by PID. Review the week's diff.
- **Days 6-7 (stretch)**: menus learn/goto for the path from title to the test stage; `nav goto` with walk + one jump
  over the grid simulator, then live.

---------------------------------------------------------------------------------------------------

## 10. Checklist: what to ask the user / game owner

**Access**
- How does the game run: native build, emulator, static recompilation, VM? Version, and where the install is.
- Are memory reads allowed? Any anti-cheat? Is one memory write (e.g. ending a stage) acceptable, and which?
- Is there decompiled/recompiled code, a symbol map, existing trainers, mods or notes with offsets?
- Can the tool inject anything (a proxy/runtime file) or must it be read-only? If injected files exist, how are their
  builds versioned?

**Safety on this PC**
- Never install drivers or system installers; which virtual-pad driver is already installed; which Python/runtime
  has the pad library. Which package installs are allowed at all.
- Window focus: may the tool ever bring the game to front? (Default: never.) Full-screen captures: never.
- Stop processes only by own PID; which servers may be started without asking.
- Where may test copies live (one fixed path); never write into the real install.
- Does each launch need the owner's OK in chat? Is there a shared test lock, its file and holder-line format?
- Firewall or UAC prompts expected on first launch?

**Testing setup**
- Is there a level editor or a way to make custom test levels? Rules for test levels (plain floor, only needed enemies).
- Save data: where it lives, may the tool patch a test save, which character/start state to use.
- Is there an in-game equipment or status screen during play, or must those be read from memory?
- Single-player death behaviour (respawn or run over)? Can bosses be weakened in a test level?
- Online/multi-instance needs: second PC, sandbox VM, or two local instances?
- Which mods must always be on (e.g. something that makes message boxes answerable by pad) and which off.

**Process**
- Where results go (results file, status index, row ids), and the rule for editing shared files (append only).
- Commit rules (helper tool, partial commits), review rules, task-tracking ids.
- Which checks truly need the owner (by ear, own files) and must stay out of kits.
- Model/effort and session rules for helper agents, if the owner has them.

---------------------------------------------------------------------------------------------------

## 11. Pitfalls, and what to reuse vs rewrite

### Pitfalls
- Building nav or combat on reads that were never overlaid on a real frame.
- Treating a guessed value like a read one; not exposing `source` in outputs.
- Learned stores with no cap or expiry; one outlier sample poisons every later run.
- Safety margins with no fallback; they refuse the only route.
- Interrupts that can fire mid-action (mid-air, mid-menu-transition).
- Fixing from a hypothesis instead of a trace.
- Hand-scripting feature checks instead of folding them into autoplay; they rot and are not repeatable.
- Testing an old runtime build because a default path pointed at it; not logging file hashes.
- Taking focus or grabbing the whole screen; capturing the owner's private windows.
- Killing processes by image name (can kill the owner's own game).
- Rewriting shared result files instead of appending; committing more than your own lines.
- Testing in noisy real stages when a plain test level would make the read unambiguous.
- Pinning everything to one stage or boss; the agent must stay generic, stage knowledge goes into learned data.
- Assuming the press reached the game; always re-read after an input that should change state.

### Reuse (pattern level, any game)
- Field table with provenance tags; `Live`/`Image` access with snapshot replay; frame abstraction with box roles and
  sources; overlay as proof.
- Pad daemon protocol, press spacing, re-read-after-press.
- Grid -> stand spots -> move primitives -> A* -> replanning driver; calibration per character; grid simulator.
- Learned JSON stores with defaults, caps and expiry; boss danger bins; learned hurt areas; failure memory.
- Goal-loop agent with budgets, stall breakers, target commitment; Sim/Live body interface.
- Kit format, step verbs, expect types, result kinds, results recording, `--plan/--check/--coverage`.
- Hooks (`--snap`, `--at`) so features ride autoplay.
- Lock/holder check, fixed test copy with ownership marker, stop by PID, no focus.
- Trace and key-moment shot instrumentation.

### Rewrite (game-specific)
- Every address, offset, flag meaning, collision code, camera transform, menu structure, save model.
- Movement primitives and constants (ladders, ledge grabs, wall jumps if the game has them; the original had none).
- Box role rules and shapes; hit attribution if the game has a usable damage event.
- Gimmick object classes, boss AI words, item-use input combos, timing gaps.
- Platform-specific capture and audio, and the pad backend (pick what the PC already has).
- If the game is 3D or not grid-based: replace the cell grid with a navmesh or sampled height field read from the
  game's collision data, keep the rest of the planner shape (spots, primitives, verify, replan).
