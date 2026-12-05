# Enemy patrol paths: research (2026-12-04)

Research only, nothing built. The user's request (2026-12-04): "research if we can enhance level editor feature the
ability to set custom patrol paths for all enemies, they move to those paths until they encounter the player. I rather
not have to rebuild every enemy, something that can extend any enemy's "basic" movement along those paths."

## Summary and recommendation

- **The game has no shared enemy movement.** Every class (43 base-game, about 40 DLC modules) runs its own state
  machine and its own "notice the player" test, and writes its own velocity. No common idle state, no "walk toward"
  helper and no aggro flag exist. The only shared pieces are the exe's nearest-player target, the room query, the
  step, collision, and a few probes (section 1).
- **The rule, as the user clarified it (2026-12-04, via the coordinator):** "never permanently modify them outside of
  our specific scenarios, like custom chapters. If someone loads a default chapter, the enemy should always play like
  normal." So hooks on stock enemies' movement are allowed, but only in custom chapters that opt in, with zero effect
  in default chapters.
- **Recommended: option B, a gated generic engine kind `enemy_paths`.** It steers the stock enemy itself, with no
  clones. While the enemy's own class is in an idle state, the engine sets the enemy's velocity toward its next path
  point just before the game's own integrate and collide (`sub_82241F10` / `sub_82243EA8`). The game's own physics
  then moves it, and the class's own turn code faces it. The moment the class's own wake test moves it out of idle,
  the engine stops writing and the enemy fights exactly as normal. It is one generic, data-driven table in the HoD proxy, like
  `boss_rules` and the collision shapes. It knows no enemy beyond a read-only per-class "idle states" table. Walkers
  and flyers are covered. Bosses, minibosses, stationary types and hidden-start types are refused.
- **Why native and not Lua:** a hook that runs for every enemy every frame should be one compare when the enemy has no
  path. A Lua call per enemy per frame costs more, and the Behaviour API refuses scripts on stock enemies today. The
  path data comes from the level, so no mod-specific code is involved (section 4).
- **Default chapters stay vanilla** through four independent gates (section 4.1). In short: no rows means no detour
  is installed. Rows exist only for custom chapters' stages. Only handles recorded at spawn from a matching row are
  ever touched. Only that frame's velocity and facing are written, and nothing is patched.
- **A free subset already exists:** the game's own spawner "patrol box" (D1). Enemies made by a spawner stay inside
  its area, but only 4 classes obey it, and it's a box, not a path.
- **Fallback, if hooks on stock enemies are ever unwanted:** D3, auto-generated patrol clones (section 3).

## 1. How base-game enemies decide to move (question 1)

Sources: `ENEMY_AI.md` sections 2-4 and the per-class notes in `docs/research/ai_copies/` (a Sonnet skim of all
of them; [seen] means read in code by earlier sessions, unless marked).

**Shared by every enemy (the exe's base class):**
- **Target:** the enemy manager `sub_8224BB40` picks the nearest player per enemy every frame (Euclidean distance;
  no alive test seen). It stores the handle at +44 through vt+72 = `sub_8223FB70`. `sub_822438F0` writes the target's
  position to exe +96/+100 (DLC stand-in to DLL +156/+160; target room +544, own room +545, home room +543).
- **Movement:** velocity exe +128/+132 (px/s). The step `sub_82241F10` (cap about 8 px a frame; frank has its own) and
  collision and gravity `sub_82243EA8` (wall hit +277, airborne +294, gravity on +285, collision on +293).
- **Probes many classes call:** ledge `sub_8224E7C0`, wall `sub_8224EAF8`, box in front `sub_8224F0F8`, box around
  the player `sub_8224EEB8`, room id at a point `sub_823C3150`, cell line `sub_823C37D0`. Face helpers:
  `sub_82242A88` (toward a point) and `sub_82242960` (by velocity).

**Per class (nothing shared):** each class has its own state field and its own idle and wake states. The wake tests
take common shapes but are per-class code:
- **Same room + box:** DLL `+545 == +544` with |dx| < N, |dy| < M. For example FCskl 0x88512430 (176/96), FCzombi
  0x88411B68 (128/64), FCwhitedra 0x88612240 (208/176). Exe: `sub_823C3150` on both points plus a distance
  (snip0 384, troop 250, imp 256 by default) or a `sub_8224EEB8` box (cyupa, eye, harpy).
- **Plain distance:** ya_skl < 160 (lost beyond 256); majo 320; evil < 480 every 1 s with a cell-line sight test.
- **In front:** axe_am `sub_8224F0F8(200, -100, 224, flip)`; halfh, syoku, fu_sg.
- **Room only:** the DLC bosses FuDokugan, FcDracula, PsBeel and Ryukotsu; base-game asyu and wdrag.
- **No player test:** the zombie (rises on a timer), FCaltair, Legion; FCmedusa is always on.
- **A hit wakes:** ya_skl, FCskl, PsBeel, Legion. Lost again after 5 s: FCaxe, FClance, FCnomi, FCskl, FCredskl.

**What they do while idle:** most stand (state 0 with vx = 0 in the DLC pattern; ya_skl, cyupa). A few walk or
patrol between walls and ledges: axe_am (turn timer), halfh (240 px/s), buer, succ (35 px/s), Higuruma (rolls).
A few wander: eye, fm68, fu_he (pulled back past 100 px from spawn), spec00 (576 px tether). Others hide or perch:
zombi and matan0 underground, armc02 and FCbat hang, FCcrow and FCghost.

**Is there an aggro flag to read?** Not a shared one. "Noticed" means a class-specific state number, at a
class-specific field. A generic "has it noticed the player" check needs a small per-class table (state field
offset + idle state values), read only, taken from the `ai_copies` notes. Template data like
`tools/enemyhost/templates/` would hold it. Without the table, a generic sensor can only copy the common shape
(same room, distance, line of sight). That shape won't match each class's own range.

## 2. The game's own patrol box (D1, found during this research)

[seen in the generated code] Enemies made by a **spawner** (set file spawner records, 0x28 bytes: x1, y1, x2, y2, …)
get the spawner's area as a "patrol box":
- The stage's spawner loop is `sub_82594D80` (records at set +8, count at +26; the solo/co-op bits 0x4000/0x8000).
  For each record it calls the spawn `sub_8224C8B8(name, min, max, …)`. That calls `sub_82249AA0(obj, min, max)`,
  which sets exe **+62340 (0xF384) = 1** and the box **+62344/+62348 (min x, y), +62352/+62356 (max x, y)**. The base
  constructor `sub_8223FBB0` clears it.
- Readers: the base-game **zombie** think `sub_8236E9E0` (with +0xF384 set it calls `sub_8224FB40` on the box). The DLC
  stand-in's activation `sub_822524A8` passes the box to the module through s82 (vt+328) into DLL +17504..+17520,
  and **FCzombi**, **FCmeduhead** and **FCfishman** use it. No other class reads it.
- Use: the editor already places spawners (level format 4). A zombie, Medusa Head or Fishman spawner keeps its
  enemies inside the area with no code at all. It's rule-safe but narrow (4 classes, a box, enemies made by the
  spawner rather than placed). Worth a line in the user guide, not a path feature.

## 3. Ways to steer any enemy along a path (question 2)

### A. Write a target position or facing into the enemy

- **How:** after `sub_822438F0`, overwrite +96/+100 (DLL +156/+160) with the next waypoint, or flip the facing.
- **Feasibility: poor.** The classes use the target only *after* they wake, and to aim attacks. While idle most
  of them stand still whatever the target says. A target placed nearby makes their wake test pass, so they attack
  thin air. The facing only matters to the few idle walkers, and their turn timers overwrite it.
- **Bosses:** no; their wake tests are room-based and scripted.
- **Risks:** attacks at nothing; clients compute their own targets (online, the host's AI commands win).
- **Rule (clarified):** allowed when gated, but not chosen: it doesn't work (attacks at nothing).

### B. Move the enemy with the game's own step while its class is idle (copy-the-engine)

- **How:** after the class's think, while the per-class table says it's in an idle state, set velocity +128/+132
  toward the next waypoint (the game's `sub_82241F10` / `sub_82243EA8` then step it and collide it, as for any
  enemy). Face it with the class's own turn (the Enemy Maker's `kTurn` table already lists every class's turn code).
  Stop writing as soon as the class leaves idle: its own wake test is the aggro check, so no copy of it is needed.
- **Feasibility: good for walkers and flyers whose idle state doesn't set its own velocity each frame.** Engine facts
  needed: each class's state field and idle values (a new table), its turn code (have it), its walk animation (per
  class, have most in `ENEMY_AI.md` 4.5 / templates), the step cap (have it).
- **Bosses and minibosses:** exclude them (room-scripted entrances, arena AI; asyu, evil, grasha, x1dr00, wdrag, frank,
  dula00, minoHD, pros, sakyu, the DLC bosses). Also exclude stationary classes (amala, fu_sg, boosk, syoku, FuHbsr,
  FCbonep, snip0), the hidden starters (zombi, matan0: they would walk underground) and the Fuma trio.
- **Risks:** idle animations: a standing class slides in its stand pose unless its walk animation is played. Idle
  walkers fight the path with their turn timers. Walkers fall off ledges between waypoints, so use the game's ledge
  and wall probes and turn or wait. Something stuck needs a no-progress timeout. Online: AI decisions are the host's
  (type 15 commands with a packed position, `ONLINE_SYNC_AND_DESYNC.md`). A path run on every machine stays close
  because it is deterministic, and the host's next command snaps it. Where enemy think runs online is still an open
  question (spec §9 note).
- **Rule (clarified):** allowed when gated to custom chapters (section 4.1). **Recommended.**

### C. A path object the enemy walks toward, like a decoy player

- **How:** put a fake handle in the manager's player list (session +20, `u32[6]`), or rewrite the chosen target.
- **Feasibility: poor.** The target is also what they attack: with the decoy in range their wake tests fire, and they
  go into attack states against it. With it out of range they stand still. Nothing in the classes walks to a far
  target while idle. Six player slots also limit it, and the camera, the HUD and online code read the same list.
- **Rule (clarified):** allowed when gated, but not chosen: it doesn't work.

### D. Other ways

**D1. The spawner patrol box** (section 2): rule-safe, no code, 4 classes, a box only.

**D2. Enemy-only fence cells.** A new collision code that the generic collision engine (the proxy's
collision-shapes detours of the cell read and the probes, Wrexxial v0.6.0) answers as a wall for enemy movement
(`sub_82243EA8` on an enemy object, the exe map services 0x8225B080 / 0x8225B0C8 / 0x8225B150 the DLC modules use) and
as empty for players. Classes that already patrol between walls and ledges stay between the fences. Limits:
- It's a fence, not a path, and does nothing for enemies that stand while idle.
- It also stops a chasing enemy at the fence (maybe wanted).
- The callers must be told apart reliably. The one-way-collision work shows how risky the probe split is (see
  `ONE_WAY_COLLISION.md`).
- Rule (clarified): allowed (custom levels only), but it's a fence, not a path.

**D3. Auto-generated patrol clones (fallback).** The B mechanism, applied only to clones:
- In the editor, the person links a placed enemy to a path. At build time the editor makes one clone of that type
  per level ("Skeleton (Patrol)"), using the existing clone kinds: Enemy Maker *base-game copies* for the 43 exe
  classes (run by the proxy, copied vtable per clone object) and Behaviour API mod enemies for DLC module classes.
  The base runs its own AI with **think "beside"**; the generic patrol script walks the path while the base is idle,
  then stops writing velocity. Every placement of that type with a path uses the one clone; each finds its own path
  by placement.
- Nothing is rebuilt by hand. The clone is data plus one shared script.
- **Feasibility:** good. The beside mode exists in both engines: Enemy Maker mode 1 for every class
  (`AI_SCRIPT_REFERENCE.md` A.8), and Behaviour API `think: "beside"` with `hod.enemy_move(e, vx, vy)` for DLC
  templates (bat, legion today). The gaps are in section 4.
- **Bosses:** same exclusions as B. The editor greys out "Patrol path" for bosses, minibosses, stationary and
  hidden-start types, and the Fuma trio.
- **Costs of using clones (all known from the Enemy Maker):**
  - The clone loads its own sprite set (unique sprite names, `customenemies.rename_copy_sprites`): more memory per
    type per stage.
  - Custom enemies need package slots (9, 10, 17-99), and above package 20 there is no kill count
    (`ENEMY_DLLS.md` "Kill counts").
  - Whether a clone's kills count for the stock enemy's Compendium entry is not checked.
  - Every player needs the same chapter (online risk R1, already true of any chapter with clones).
- **Risks:** as B (slide animation, idle turn timers, ledges, stuck, online drift). They're all contained in clones,
  and the base's own wake test still decides when the fight starts.
- **Rule:** fine under either reading. It's now the fallback, because B needs no clones and none of their costs.

## 4. The recommended design: engine kind `enemy_paths` (option B, gated)

A generic, data-driven kind in the HoD proxy, built the same way as `boss_rules` (`MULTI_BOSS.md` §5). The proxy
session owns it. It holds no enemy-, class- or mod-specific code apart from read-only template data.

**The table** (`HOD_FEATURE_DATA\kinds\enemy_paths.txt`, "kinds 1"). The Mod Loader writes it from the installed
custom chapters only:
- `path <stage> <x> <y> <name> <id>` (with `:n` / `:h` for one difficulty) links a placement (name, x px, y px, as
  the spawn gets them) to a path;
- `pts <stage> <id> <mode loop|pingpong|once> <speed px/s> <pause s> x y x y ...` gives the points.

**The hooks** (all wrap the game's own functions; data writes only):
1. **Spawn `0x8224C478`** (the hook `boss_rules` already uses): after the game's spawn returns, a placement matching
   a row of the running stage is recorded as (handle, object, path, waypoint index). Each row is recorded once per
   stage. The set is cleared at stage start and stage end.
2. **Before the move** (`sub_82241F10`, the integrate, exe vt+116, run every frame by the base update `sub_82241300`
   for every exe class and every DLC stand-in, frank excepted; and `sub_82243EA8`, collide and gravity, while +293
   is set; whichever runs first in the frame, once per object per frame): for a recorded, still-valid object whose
   class is in an idle state, set +128 (and +132 for a flyer) toward the waypoint at the path speed (at most the
   step cap). Face it with the class's own turn code (the `kTurn` table from `hodai_exe.h`). Play its walk animation
   through the game's `sub_8225CEC0` when the class idles standing. Advance the waypoint when the enemy is within
   4 px (x only for walkers); turn back at a wall or ledge the game's own probes report (`sub_8224EAF8` /
   `sub_8224E7C0`). After 2 s without progress, go to the next point. The order between the think, the collision
   and the integrate is not traced (`ENEMY_AI.md` 2 §3.3), so writing at the first of the two is the safe choice;
   check it in game.
3. **Hand-back:** once the class leaves its idle states (its own wake test fired, or it was hit), the engine writes
   nothing for that object. It's optionally re-armed when the class returns to idle (`"return": true`: it walks to
   the nearest path point). The fight itself is 100% the class's own.

**The per-class idle table** (read-only template data, generated from the `ai_copies` notes and checked against each
class's code like `kTurn`): the state field offset (exe object, or the DLC module object's state for stand-ins), its
idle values, whether its idle state writes velocity itself, and the walk animation index. A class that isn't in the
table, or whose code check fails at boot, gets no paths, and the editor greys it out. That table is the only
per-class work, and it's data.

**Writes, all to the recorded object only:** velocity +128/+132 for that frame, the facing through the class's own
turn, and an animation through the game's call. Nothing is patched: no code bytes, no vtable edits, no class data.

### 4.1 How default chapters stay vanilla

Four independent gates. Any one of them alone keeps a default chapter untouched:
1. **No rows, no detours.** The proxy installs the `enemy_paths` detours only when the hub feature is on (Enhanced
   Level Editor Features enabled) **and** the table holds at least one valid row. Otherwise the game's functions are
   never wrapped, so the code is never reached.
2. **Rows only name custom stages.** The Mod Loader writes rows only from installed `.hodchapter` packages, under
   their own stage names. The proxy also drops, at load, any row whose stage is one of the game's stock stages (its
   stage table), with a log line. A default chapter's stage never matches a row.
3. **Only recorded handles.** At the spawn hook, a placement is recorded only when it matches a row of the stage
   that is running. In a default chapter the record set stays empty. The detour body then checks the empty set
   (one load and one compare) and tail-calls the game's function with its arguments untouched.
4. **Nothing persists.** The engine writes only that frame's velocity, facing and animation of recorded objects. The
   record set is cleared at every stage start and end, and handles are checked against the handle table and a
   generation number before each use. A default chapter played after a custom one in the same session finds the set
   empty (gate 3).

Online: the rows come with the chapter, and a default chapter has none on any machine. In a custom chapter every
player needs the chapter (as today); a machine without the proxy feature sees the host's own AI commands only. The
question of where enemy think runs online is answered in §6.1 (it runs on every machine; the path does too).

### 4.2 Fallback D3 (clones), only if hooks on stock enemies are ever unwanted

The same engine, applied to Enemy Maker base-game copies and Behaviour API mod enemies with `think: "beside"`
(`hod.enemy_move`). It needs Behaviour API templates for every DLC class and a "base-game copy" declaration kind.
The costs are in section 3, D3.

## 5. The editor side (question 4)

- **Data (level JSON, per mode `normal` / `hard`):**
  - `paths: [{id, name, points: [[x, y], ...], mode: "loop" | "pingpong" | "once", speed: px/s, pause: s}]`;
  - a placement gets `"path": id` and `"patrol": {"return": bool}`.

  It needs a new level format (the next after 9 in `levelFormatOf`), so older editors refuse it rather than drop
  paths.
- **Drawing:** a "Paths" tool like the spawner area tool. Click to add points, drag to move them, and show the line
  with direction arrows. Link a path by picking it in the enemy's settings, or drag from the enemy to the path.
  Walker paths snap points to the floor below.
- **Checks (level check):**
  - A walker's path must follow continuous floor between points. Use the parity oracles
    `gamegrid.py` / `gamestep.py` ("would fall", "steeper than 45°", "wall in the way").
  - A flyer's path must not cross solid cells.
  - The first point should be near the placement.
  - Paths are refused on bosses, minibosses, stationary and hidden-start types, classes missing from the idle
    table, spawner enemies and the Fuma trio.
- **Build:** `build_package.py` writes the rows into the `.hodchapter`, and `chapterpack.NEEDABLE_HODMODS` lists
  Enhanced Level Editor Features, so the loader asks for it. The Mod Loader writes `kinds\enemy_paths.txt` from the
  installed chapters, like `boss_rules`. The hub feature `enemy-paths` is switched on by Enhanced Level Editor
  Features (`collision-shapes`). The mod ships no code: the logic is a generic engine kind, as with `boss_rules`.
- **Spawner enemies** aren't placements, so they get no paths (only the native box, D1).

## 6. Open points to check before building

- **Online:** answered 2026-12-05 in §6.1: enemy think runs on every machine, so the path does too; nothing
  corrects the walk for most path classes.
- **The frame order** of think, collide and integrate (above), so the path velocity is collided in the same frame.
- **Per class:** idle states that write their own velocity every frame (axe_am, halfh, buer, succ, eye, fu_he,
  spec00). The engine's write comes after the think, so it wins, but check that their turn timers don't fight the
  path.
- **Game tests owed, once built:**
  - a skeleton and an axe knight walk a three-point path and turn to fight on sight;
  - a bat flies a loop;
  - a walker path over a ledge is refused by the check;
  - a stuck walker skips to the next point;
  - **a default chapter played with the feature on behaves exactly as stock** (no detour in the log, enemies
    unchanged).

### 6.1 Online: where enemy AI runs, and what it means for paths (answered 2026-12-05)

Static reading of v0.6.0 (the generated code and `work/re/default_image.bin`; Opus). The full reading, with the class
table and the addresses, is in `ONLINE_SYNC_AND_DESYNC.md` §1.6.

**Where enemy AI runs.**
- **Every machine runs every enemy's think.** The base think wrapper (vt+0x1C `822417E0`) calls the class's think
  (vt+0x70) every frame while the enemy is active (+0x117) and not stoned (+0x220), then its collision
  (`82243EA8`). Neither it, nor the base update (vt+0x14 `82241300`), nor the enemy manager (`8224BB40`) tests for
  online or host.
- **The AI's view of the players is shared and late online.** The manager's nearest-player pick and the target write
  `822438F0` (+96/+100) read each player from the session's position history at session time − 0.5 s (`82440B70`,
  clock `82440F20`). The local player goes through its own history the same way (a branch of its own in `82440B70`).
  So each machine's AI sees the same player positions at the same moment, and the copies decide alike.
- **35 of the 56 exe classes have no host check and send nothing** (the 9 bosses use type 10, 12 classes type 15). Their whole AI runs on each machine on its own:
  wake test, idle walk, attacks. Nothing sends their position. Only HP deltas (type 3), deaths (type 9) and respawns
  (type 16) are shared. Of the path classes, ya_skl, axe_am, minoHD, grasha, sf_bor, eye, harpy, fu_he and majo are
  in this group.
- **12 exe classes split host and guest with type 15:** YA_SK7, succ, imp, pros, maze, sakyu, final, dula00, frank,
  frdm, thdm and sedm. Each one's think still runs everywhere, but its decision points (rolls, wake, attack choice) run
  only on the host. The host sends the net id, an action and a packed point. On a guest, the class's receiver (vt+0x80
  through the manager's type-15 handler `8224B838`) sets the state and keeps the point as a target. For succ,
  `82359910` puts the point in +0xF4F8 and the state in +0xF3A4. It is not a per-frame position write. Bosses use
  type 10 instead.
- **DLC enemies:** every module's think runs everywhere, and the module is told whether this machine hosts (s86). The
  stand-in's type-15 receiver (vt+0x80 `82254720`) forwards to the module's s83, and `82254750` sends what the module
  queues. Which modules use this is per module, not read here.

**What it means for paths.**
- **The path runs on every machine, not only the host.** The hooks run in each machine's proxy from its own kind
  file, which the Mod Loader writes from that machine's installed chapter. Owed 277's old expectation ("only the host
  drives them") was wrong and is corrected.
- **The two copies walk in step.** They share the path, the start point and the speed (px/s times the frame's dt),
  and the wake test reads the shared, late player positions, so both copies leave the path at about the same moment.
- **Drift, which nothing corrects for the 9 path classes without type 15.** Stock wandering enemies (halfh, fm68, eye and
  others) drift the same way today.
  1. The spawn and start differ by up to a frame or a room load (the start countdown, type 6).
  2. Pauses and the stuck rule counted frames until 2026-12-05 (a machine that dropped frames paused longer in real
     time). They now count seconds of the game's own frame time (fixed below), so this drift is gone.
  3. A hit counts only on the attacker's machine. Type 3 carries the damage and a hit-flag byte (`8224B6FC`).
     Whether that flag wakes the other copy wasn't read.
  4. Stone from a hit freezes the copy only on the attacker's machine. +0x220 skips the think and the update.
- **What the host's commands correct.** For those 9 path classes: nothing; a death (type 9) still ends the enemy everywhere.
  For succ, imp and sakyu, the guest's copy leaves its idle state when the host's command arrives, and the command's
  point re-aims it. That is read for succ (its think's decision points are host-gated, `82356B90`); imp and sakyu
  follow the same pattern (INFERRED). The idle walk itself is never corrected.
- **Scripted enemies on a path** (`hod.enemy_path` in an `instead` think): the script runs on every machine. On a
  guest, the host's position record (spec "Scripted enemies online", OE-5) replaces the velocity, so the guest
  follows the host's place on the path. This is the only path case that is corrected.
- **Enemy Maker AI copies** (`move path`, extend copies) run their AI on every machine. They read the shared target
  (+96/+100) and seed their random numbers from the handle (the same on every machine when the spawn order is the
  same: INFERRED). Nothing corrects them, as with those 9 path classes.
- **A guest without the feature** (Enhanced Level Editor Features off) sees its copies stand while the host's walk.
  The mod-mismatch notice (`ONLINE_SYNC_AND_DESYNC.md` (3)) shows the difference.

**Fixes before the two-player tests.** Nothing blocks them.
- **Done 2026-12-05 (`enemypaths.h`):** path pauses, the 2 s stuck rule and Glasya Labolas's 3 s lost rule count
  seconds. Each frame the integrate hook stores the dt the game's integrate 0x82241F10 moves the enemy by (its f1:
  pos += vel * f1; read at ctx+0x158; a value that can't be a frame's falls back to 1/60) on the enemy's record, and
  `step` / `path_step` (`move path`, `hod.enemy_path`) count by it. No clock of the hook's own. The file's pause
  field stays 60ths of a second (the editor's seconds x 60). Harness: a 1 s pause lasts 1 s at 30, 60 and 120 fps;
  game: 0.5 s pauses measured 0.48-0.53 s.
- Done here: owed 277 now says what to expect.

## 7. Built (2026-12-04): classes, minibosses and bosses, flyers, Enemy Maker copies, DLC enemies

Option B is built as designed (§4): the engine kind `enemy_paths` (tools/hodproxy/enemypaths.h, hub feature
`enemy-paths`), the tools' data (tools/hodlib/enemypaths.py), the editor's Paths layer and the Mod Loader's kind file.
The user widened it the same day: minibosses and bosses where it is safe, flying enemies on 2D paths, Enemy Maker
copies, and stairs. Static reading only for the facts below (scratchpad notes patrol_bosses_re.md,
patrol_flyers_re.md, patrol_clones_re.md in the coordinator's notes folder); the game checks are in
game-test-results.md.

**Correction to §1:** the integrate's owner list. frank's own integrate 0x82316CC8 is also vt+116 of **puppet** and
**asyu**, so the hook never runs for those three; every other exe class uses 0x82241F10.

**Classes a path moves** (kClasses / CLASSES / editor PATH_CLASSES, kept in step by test_enemypaths.py):

| Class | Kind | Idle (state field) | Notes |
|---|---|---|---|
| ya_skl Skeleton | walker | +0xF3A4 = 0 | walk 0, stand 2 |
| axe_am Axe Knight | walker | 1 | its own walk |
| succ Yorick | walker | 1 | |
| minoHD Minotaur | walker, miniboss | 1 (0 lasts one frame) | wake: 200 px box or a hit; walk 0, stand 1 |
| sf_bor Ghost, eye Peeping Eye, harpy, fu_he Ectoplasm | flyers | as before | fu_he not turned |
| imp Imp | flyer | +0xF3B0 = 1, 2 | place with Idle 0 (1, 2 start faded out) |
| majo Witch | flyer | 0 | wakes within 320 px |
| DLL_FCbat R. Vampire Bat | DLC flyer | module +17600 = 0 | part 0 animation 1 flying, 0 hanging |
| DLL_FCbigbat R. Phantom Bat | DLC flyer | 0 | never turns; Giant form (+17660) left alone |
| DLL_FCcrow R. Raven | DLC flyer | 0 | animation 1 / 0 |
| DLL_FCmeduhead R. Medusa Head | refused (§8) | each crossing's appear puts it back at its patrol box's edge: a path can't hold it |
| DLL_PSgaibon Gaibon | DLC flyer | 0, 1 | turned by parts + side float +17616 (its own turn function not called) |
| DLL_FuKetsugan Peepilliary | DLC flyer | 1 | never turns |

Flyers follow x and y (no gravity snap: their class has none); walkers follow x on their floor (the game's own
collision, so stairs and slopes are walked as the class walks them).

**DLC enemies:** every module enemy is the exe stand-in (vtable 0x821E1960, vt+116 the shared integrate), its module
object at +62424; the class is the placed name the spawn gets (exact, so DLC variants and clones with names of their
own are never taken), its state the module's u32 +17600. The velocity is the stand-in's +128/+132 as for exe enemies
(pulled from and pushed to the module around its think). Turning writes every part's flip (+696 parts, +48) with the
base's flip convention (enemyclone.FLIP) and its side float; walk/stand animations go to part 0 as the library's
SetAnim stores them. Refused: DLL_FCghost (idle is invisible and harmless), DLL_FuHisyouka (idle on the ground with
gravity), the ones whose whole life is one state with shots or dives (Altair, Ukobach, Hannya: left for later).

**Minibosses and bosses** (verdict and reason):

| Class | Verdict | Reason |
|---|---|---|
| minoHD | built | a distinct idle state, its own wake test, the face helper |
| grasha, sakyu | built (§8) | grasha: a second idle flag, hops by its lunge, resumes after 3 s unseen; sakyu: a function-pointer state, its own flip, "No disguise" only |
| evil, pros | refused (§8) | evil: collision at its feet only; pros: her turn is her own multi-sprite function |
| dula00 | refused | scripted entrance; wake not decoded |
| final | refused | no idle before the fight (acts on a timer) |
| ent | refused | a 3D model: no sprite animation to play |
| wdrag | refused | never leaves its spot |
| frdm, thdm, sedm | refused | hidden until they fade in; the state is a code pointer |
| frank | refused | its own integrate (a second detour later) |
| fafni, puppet, last, brau, death, asyu, x1dr00 | refused | the boss slot, intro and arena logic depend on where they stand; puppet and asyu have their own integrate; Gergoth needs his tower |

A placement whose boss byte +0xEC is set (a copy made a boss) is never recorded (proxy) and is refused by the level
check: a pathed boss could leave its room and break its intro and music.

**Enemy Maker copies:** a copy of a class above is placed as `@<id>` and installed as `<class>.<pp><k>`; its row in
the kind file is `<class>.*` (matched by prefix at the same spot, and the object's vtable must be the class's own or
the copy vtable hodproxy.cpp made for it, `g_bcx.copy`). Data-only copies and copies with settings run the class's own
think, so the idle states hold. An `extend` AI keeps the class's think until its first move: from that move on
(hodproxy.cpp bcx_think -> `g_ep_ai_moved`) the path lets go of it for good. A `replace` AI, module clones (DLC bases),
enemies made from scratch and game mods' scripted enemies are refused with a reason (level check and editor note);
their way in is a path target the AI reads (`move path`, `hod.enemy_path(e)`): built in §8.

## 8. Phase 2 (2026-12-04): paths an AI or a script follows, two more bosses

**AI-only records.** The spawn hook also records placements it never steers: an Enemy Maker copy whose AI replaces
its class's (`<class>.*`, mode "replace"), a copy with an AI ("replace" or "extend") of any base-game enemy that has
no class row (any non-boss `BASE_GAME` class, row `<class>.*`), and a game mod's scripted enemy (row `*`: any name at
the spot, since its installed name is a per-package variant). Such a record (`Rec.ai`) is skipped by the integrate
hook; its path moves only when asked, one frame per call, through `path_step(base, obj, speed, fly, &vx, &vy)`
(enemypaths.h; 1 moving, 0 pausing, 2 a "once" path ended, -1 no record), handed out as `g_ep_path_step`.

- **Enemy Maker AI:** `move path [SPEED]` (format 2, EXT 44 `path_move`; the exe engine's move mode 9, hodai_exe.h)
  takes the step each frame, capped by the AI's step cap, turns the enemy toward it and stops at its own wall test.
  `has_path` (EXT 9) is 1 when the placement has a path. SPEED px a frame, 0 or left out: the path's own. The
  compiler refuses `move path` on a DLC base (its AI runs in its module: `enemyai.path_errors`). The level check
  warns about a pathed AI copy whose AI never says `move path`.
- **Scripts:** `hod.enemy_path(e [, speed [, flying]]) -> vx, vy, "walk"|"wait"|"end"` or nil (Lua), WASM
  `enemy_path(e, speed, flying, dst) -> 1/0/2/-1` with two f64 at dst. Only the mod's own live enemies; the script
  passes the velocity to `hod.enemy_move`. Each call is one frame of the path (pauses count calls): call it once a
  think. Without the proxy's path file (or offline harnesses) it answers nil.
  Game-tested 2026-12-05 (owed 302, PASS): a Lua Bat clone walked a pingpong path at 60 px/s with 1.0 s pauses,
  a WASM one (flying) went round a box path with 0.5 s pauses, one with no path got nil and stood still
  (patrol_check/make_path302_mod.py, mkpath302.py).

**"Extend" copies: the path does not come back by itself.** An extend copy keeps the class's own think, so the hook
walks it while the class is idle, until its AI first moves it (`g_ep_ai_moved`); from then on its AI owns it. When
the AI goes quiet again the hook does not take it back: an AI that has gone quiet is not the same as an idle enemy (a
held `move` keeps going with no rule firing, a rule may be about to fire on a timer, and the class's idle flag can
read idle while the AI's own state is mid-plan), so an automatic return would fight the AI over the velocity. The AI
hands it back itself with `move path` (for example `if has_path: move path` in its calm state). Decided on Opus.

**Glasya Labolas (grasha): built; hops and resumes since 2026-12-05.** Idle while in state 1 (its idle and also its fight hub)
**and** its alert byte +0xF3F4 reads 0 (`flag_off`: the idle's first test sets it when its sight test 0x82322610 sees a
player: a box of dx -200..180, dy -100..80 and two ray checks). It has no walk animation, so the hook writes no velocity
(`hop_state`): at its idle animation's loop end (sprite 0's +74 reads 0, as its idle checks) it turns it toward the point
with the face helper, or, facing it, asks its room-ahead test 0x82322E38(obj, 1) and writes state 4 and step +0xF3D0 = 0,
exactly as its idle starts its lunge (animation 13 x 6 loops, then the hop 14 at 90 px/s; its side +0xF3E0 is read from
the sprite's flip at each think's start). A point counts as reached within 0.6 of a measured hop; three hops without
progress or refused for room: the next point. **Resume:** while it is awake and the path's Resume is on, the hook calls
its sight test each frame; after 3 s in a row unseen (summed dt) it clears +0xF3F4 between its moves (state 1), so it is
idle again and back on its path; its idle sets the flag again on sight (the flag has no other effect in its code).

**Succubus (sakyu): built, "No disguise" only.** Its state +0xF3A8 is a function pointer: idle is 0x823489B0
(`fn_idle`). It turns by sprite 0's flip (+260 sprites; flip 2 right, 0 left: `flips_a`, written as the vt+0x70 leaf
0x8225C258 stores it at sprite+0x30) and +0xF3CC is set to the same flip (`xs_off`: her handler 0x82348600 compares the two to notice a turn). A disguised Succubus never
reaches that idle function before it reveals itself, so it just waits as before; the editor note says so.
Why a disguised one can't walk a path (read 2026-12-05): her disguise handler 0x82348600 plays animation 8, turns her to
face a player on her level every frame (vt+0x70 flip) and starts animation 9 (0x823487D0) when she turns; her change
plays 10 and 11, then the mover 0x82348B10, the first code that writes her velocity (with animation 1). No disguised
state moves or has a walking picture, so a path could only slide a standing woman who keeps turning to the player.

**Refused:**
- **evil:** its collision is tested only at its feet, so a path could carry its body through a wall or ceiling.
- **pros:** her turn moves several sprites and their offsets through her own function (0x82346618); writing only the
  flip would split her picture.
- **DLL_FCmeduhead (R. Medusa Head), taken out after the game check:** about 3 s in, its appear state put it at
  the left edge of its patrol box (the whole room in the test level) and it crossed from there, whatever the path
  said; a path that only works inside an invisible box isn't usable.
- Unchanged: dula00, final, ent, wdrag, the three demons, frank and the true bosses (§7 table).

### 8.1 Moving pictures: the slide check (2026-12-05, game)

The user saw path enemies slide in a still picture. Every class a path moves was played in view at once
(`patrol_check/mkview.py fly` / `walk`, the player standing at x 60, full-size frames every ~60 ms cut per enemy,
memory rows with each sprite's animation and, for DLC enemies, part 0's animation +0 and speed +16):

| Enemy | Picture while the path moves it | Verdict |
|---|---|---|
| ya_skl, axe_am, succ, minoHD, @copies (data-only, gravity) | their walk (0), stand at the points | moves |
| sakyu ("No disguise") | her one floating animation (1), wings beating | moves |
| grasha | its own lunge (13, 14) since 2026-12-05 | moves |
| DLL_FCbat, DLL_FCcrow | flight 1 (the hook plays it), hang / perch 0 at the points | moves |
| DLL_FCbigbat, DLL_PSgaibon, DLL_FuKetsugan | their own idle loop (flapping, bobbing) | moves |
| harpy, sf_bor, fu_he, majo | their own idle loop (flapping, drifting, pulsing, broom flame) | moves |
| eye | its own wander picture, a nearly still eyeball, as when it wanders by itself | as stock |
| imp | faded out, as in its own idle | as stock |
| Enemy Maker copy with `move path` (extend after handing back, replace) | its stand (2) | **slid: fixed** |
| a game mod's scripted enemy (`hod.enemy_path`) | whatever its script last chose | **slid: script's job** |

- **`move path` fixed:** `enemypaths.h` `path_anim(b, obj, k)` (hodai_exe.h `Services::path_anim`, asked by move 9)
  answers the class's walk animation when it moves and its first sprite shows the stand, the stand when it waits
  and the sprite shows the walk; -1 otherwise (any other animation, a class with no row, DLC and hop classes, an
  extend copy whose own think is not idle). The AI plays it through its own `anim` (own_anim_busy kept). Owed 303
  re-run: the extend copy walks back with animation 0; the replace copy walks with 0 (it slid in 2 before).
- **Scripted enemies: no API change (decided on Opus).** Only the mod knows which of its animations is a walk, and
  `hod.enemy_path` already says when it starts walking ("walk" / 1) or waits ("wait" / 0, "end" / 2). The script
  sets the picture with `hod.enemy_sprite(e, {anim = n})` (WASM `enemy_sprite(e, 1, n, 0, 0, 0)`) when that state
  changes (the request writes the layer's speed 1.0 and time 0). Game: the test mod's Bat-template enemies slid in
  the hang picture with the 302 scripts; with one call on a state change they flap (`path302/lpath.lua`, `wpath.c`).
- **Warnings:** no class a path moves slides now, so the editor's level check has nothing to warn about. A class
  that can't be given a moving picture is refused instead (R. Medusa Head, evil, pros; a disguised Succubus waits).

## 9. The tables' size (2026-12-04, release review MAJOR 2)

- One kind file holds the paths of every custom chapter of a Start, the editor's Play copy included. The proxy's
  tables (`enemypaths.h` kMaxPaths / kMaxRows) and the loader (`enemypaths.py` MAX_PATHS / MAX_ROWS) now hold **1024
  paths and 4096 placements** (was 64 / 256: about 32 Normal paths in all once Hard's copies counted). About 320 KB +
  270 KB of zeroed tables, filled once at boot; a spawn still compares x, y first.
- **Hard shares Normal's rows:** a level whose Hard layer has no enemies writes its links once, for both difficulties
  (no "layer"), and the kind file has one `path` row (no `:n` / `:h`) on Normal's path; a placement linked in both
  layers to equal paths is shared the same way. Only a Hard layer with its own different paths takes `+5000` ids.
- **What doesn't fit is left out whole and named:** `text()` puts the Play copy's stage first, then the others by
  name; a stage that doesn't fit whole is skipped (its enemies stand as placed; a later smaller one may still go in).
  The Mod Loader's start notes name its chapter, and the file gets `drop <stage> <paths> <placements>`, which the
  proxy writes to hodproxy.log.
- **Level check:** more than 512 enemies on paths in one level (`LEVEL_ROWS`, the editor's `PT_LINKS_MAX`) warns;
  the editor keeps its 64 paths per layer.
- Game check 2026-12-04 05:25-05:30 (`patrol_check/mkcap.py`): 70 Skeletons on 70 paths, no Hard layer. The proxy
  logged `enemy_paths on (70 placements on 70 paths)` (the old code wrote 140 rows and dropped past 64 paths), and all
  70 went back and forth on Normal and on Hard. Note: the build plays Normal's placements on Hard only when the level
  has **no** Hard layer (`build_package` `placed.get("hard") or normal`); a Hard layer with no enemies is a Hard with no
  enemies, for which `_layer` still writes Normal's links (shared now, so they cost no room and match nothing).
