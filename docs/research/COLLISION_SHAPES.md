# Extended collision: half and quarter blocks (spec)

Status (2026-11-22): the editor, packages, Mod Loader and the built-in game mod are built; the HoD proxy part is
built too (section 6, "Proxy part (built)"); all of it passed in game on Wrexxial v0.6.0 with proxy bd4ff976
(2026-11-22: the boot self-check, every block from each side, standing and landing, slope joints, patrolling
enemies; not tried: two players online). Committed 49430b2/be23f88 and 99812ac. Where it does not run
(another game build, or its boot self-check failing) the blocks act as plain codes (see "Without the proxy part").
Scope and reasons: [COLLISION_SHAPES_SCOPE.md](COLLISION_SHAPES_SCOPE.md). Exact behaviour of the game's checks, to
port: [COLLISION_PROBES_FLOOR.md](COLLISION_PROBES_FLOOR.md) (cell read `sub_823C31D8`, floor `sub_823C2D80`, ceiling
`sub_823C29C8`) and [COLLISION_PROBES_WALLS.md](COLLISION_PROBES_WALLS.md) (walls `sub_823C2468` / `sub_823C2720`).

## 1. The blocks

Cell codes no stage uses (all 33 library stages checked; on a plain cell the game reads 0x10 without 0x20 as
nothing, so 0x1x acts like 0x0x without the mod). Solid part in px of the 16×16 cell, x and y from the top left:

| Code | Name | Solid part (x0..x1, y0..y1, exclusive ends) |
|---|---|---|
| 0x11 | Half block, left | 0..8, 0..16 |
| 0x12 | Half block, right | 8..16, 0..16 |
| 0x13 | Quarter block, top left | 0..8, 0..8 |
| 0x14 | Quarter block, top right | 8..16, 0..8 |
| 0x15 | Quarter block, bottom left | 0..8, 8..16 |
| 0x16 | Quarter block, bottom right | 8..16, 8..16 |

Each is solid on its part: floor on its top edge, ceiling on its bottom edge, walls on its left and right edges, for
the points inside it. Dry only (no water, hazard or slope variants in v1). Source of truth for the editor:
`EXT_SHAPES` in tools/editor/static/editor.js; packages: `EXT_CODES` in tools/hodlib/build_package.py.

## 2. Who does what

- **Level editor** (built): Level settings → "Extended collision" (`collision_ext: true` in the level). Only then the
  Collision list shows the six blocks (group "Extended collision", drawn as their part of the cell). Turning it off
  with blocks painted asks, then makes them solid (0x03). The level check flags blocks in a level with the setting
  off; a build refuses that. Levels with blocks save as format 8 (version.LEVEL_FORMAT).
- **Packages** (built): a chapter with blocks says `"needs_hodmods": ["collision-shapes"]` in its manifest
  (build_package → server export → chapterpack.read_manifest, `NEEDABLE_HODMODS`).
- **Mod Loader** (built): such a chapter shows "needs the game mod Extended collision" (✓ on / ⚠ off). Start refuses
  while an installed chapter needs a game mod that is off. The built-in mod `collision-shapes.hodmod` (tools/
  make_hodmods.py `collision_shapes()`) names the feature `collision-shapes` (hodmod.FEATURES): no bytes of its own.
  When it is on, Start writes `hodmods\collision-shapes.keep`, calls `enemyproxy.sync`, and starts the game with
  **`HOD_COLLSHAPES=1`** in its environment; when it is off, Start removes the keep file. If this tools' proxy build
  is not next to the game after the sync, Start refuses when an installed chapter needs the mod, and otherwise starts
  with the feature off. A mod list that rebuilds a chapter from its installed files keeps `needs_hodmods` (and format
  8). Chapters are format 8 and share packs version 6, so older tools say they are newer.
- **Play** (built): for a level with blocks, `play_chapter --collision-shapes` writes the same keep file, syncs, and
  sets `HOD_COLLSHAPES=1` for that start.
- **HoD proxy** (to build, Enemy Maker session):
  1. `enemyproxy.sync` places the proxy while `hodmods\collision-shapes.keep` exists (like `fastplay.keep`), and never
     tidies that file away.
  2. At boot, only when `HOD_COLLSHAPES=1`: find the host functions of `sub_823C31D8`, `sub_823C2D80`,
     `sub_823C29C8`, `sub_823C2468`, `sub_823C2720` (the dispatcher's `GetFunction`, as fast Play does), and detour
     their entries (a 14-byte absolute jump) to the proxy's own versions. The dispatcher's `SetFunction` is not
     enough: these are reached by direct calls (FAST_PLAY.md §1.1).
  3. The proxy's versions are full ports of the game's (no trampoline), plus the six blocks:
     - the four probes read cells through the port of the cell read, which returns the real byte;
     - the detoured cell read (everyone else: about 95 exe functions, enemy edge checks, items, shots, the water
       test) answers **per point** for codes 0x11-0x16 (never the raw code, so the hazard bit stays hidden): 0x00
       outside the block's columns, 0x03 within a half's columns, 0x03 in rows 0-7 of a top quarter's columns and 0x00
       in the open rows under it (any T column: from the row under its last body row), except to the player's walk
       check (lr 82455F74), which gets 0x03 there too when its body's top row (r27 there) is at or above that last
       body row (the walk samples rows from the body's top 16 px apart,
       so a sample in rows 8-15 stands for the rows above it, and a top quarter answering only in rows 0-7 was walked
       through; a body whose top is under the quarter reads air and walks on beneath it. Until 2026-12-08 every
       caller got 0x03 there, so the 8 px under a floating top quarter read solid to enemies, items, shots and the
       water test: B-editor-floating-quarter, fixed),
       0x33 (the stock bottom half) in rows 8-15 of a bottom quarter's columns and 0x00 above; the game's byte for
       every other code. Standing on a top quarter still uses its real top (the floor probe). (The first build answered 0x03 for
       the whole cell, and the player's own ground and step checks, which read cells this way, then stood on the top
       of bottom quarters and stopped at the cell edge moving left into left-part shapes: found in game 2026-11-22);
     - moving platforms (`sub_823C3F30`) come first, exactly as in the game.
  4. **Boot self-check** before the detours go in: run the game's own functions and the ports on a scratch map for
     every code 0x00-0xFF × every in-cell position (and the platform path off), compare results and out-pointers; any
     difference → log it, install nothing, the feature stays off. Existing collision is then provably unchanged.
  5. Log one line (`collshapes: on` / `off (why)`) in hodproxy.log; the Mod Loader may show it later.

## 3. The new blocks in the probes (px, xx = x & 15, yy = y & 15; "inside" = inside the solid part)

- **Walls** (COLLISION_PROBES_WALLS.md §8): 2468 (push right) returns `x1 − xx` when inside, 2720 (push left)
  `x0 − 1 − xx`; 0 when outside; never ±16. Callers sample body points 16 px apart (why 0x23 is walked through), so
  each wall sample also tests the rows 4 and 8 px ABOVE it (never below: a row below the feet pushed landings),
  read from whichever cell they fall in; those extra rows count only where they land in a 0x11-0x16 cell's solid
  part (x inside), so stock codes are unchanged (the boot self-check proves it). (Earlier builds tested ±4 inside
  the sample's own cell, then ±4 across cells: top quarters on the floor row were walked through, then the +4 row
  under the feet pushed landings; found in game 2026-11-22.) The player's own walk also reads cells (see the cell
  read in section 2), which is what stops it at a top quarter on the floor row.
- **Floor** (push ≤ 0, y += result): for a point inside, the push to the row above the part's top: `y0 − 1 − yy`
  (the game's full cell gives `−1 − yy`); then the game's upward climb goes on as for other cells (stop past −16).
  A point in the cell but outside the part (in x, or below/above it) is free there, as an empty cell.
- **Ceiling** (push ≥ 0): mirror: `y1 − yy` when inside; outside the part free.
- The quarter split is at 8 (rows 0..7 / 8..15), the same in all checks.
- They are solid like 0x03: never one-way, so the floor probe's drop-through (passthrough) never lets a player through them.

## 4. Without the proxy part

The game alone reads 0x11 like 0x01 (floor-only ledge), 0x12 like 0x02 (walls and ceiling, no floor), 0x13 like
0x03 (solid), 0x14 like 0x04 (hazard), 0x15 like 0x05, 0x16 like 0x06. So a level must not be played without it:
the Mod Loader refuses to start, and the HoD proxy's self-check keeps the old behaviour if its ports differ.

## 5. Tests to run once the proxy part exists (Wrexxial v0.6.0)

Player into each block from the left, right, above (landing) and below (jumping), standing on each, walking off;
a block next to a slope; an enemy with a box walking onto a half block; two players online; the boot self-check log
line; the base game's Chapter 1 with the mod on (nothing changes).

## 6. Proxy part (built)

Built 2026-11-22 (Enemy Maker session); offline checks pass, and it passed in game on Wrexxial v0.6.0 with proxy
bd4ff976 (the boot with and without `HOD_COLLSHAPES=1`, and section 5 except two players online). Code: `tools/hodproxy/collshapes.h` (ports, self-check, the
jump), `tools/hodproxy/hodproxy.cpp` ("extended collision": the build check and the boot), `tools/hodlib/enemyproxy.py`
(the keep file). Names as in section 2: codes 0x11-0x16, `HOD_COLLSHAPES=1`, `hodmods\collision-shapes.keep`.

- **Keeping the proxy:** `enemyproxy.sync` places and keeps the proxy while `hodmods\collision-shapes.keep` exists,
  best effort like `fastplay.keep` (Play and the Mod Loader check afterwards that it is in place and say so);
  `fastplay.off` does not apply to it; sync never removes the file.
- **When:** only with `HOD_COLLSHAPES=1` in the game's environment, at the exe's first module registration (the
  moment the proxy installs its other hooks: no guest thread runs yet, the game's image is not loaded yet). Never in
  DllMain. Without the variable nothing of this runs and nothing is logged.
- **Build check (fail closed):** the dispatcher's `GetFunction` gives the host function of each guest address; the
  five functions and the three the ports call (`sub_823C3F30` object lookup, `sub_823C44D0` circle, `sub_823C4708`
  quad) must lie in the exe and match Wrexxial v0.6.0's bytes exactly (size and FNV-1a 64 over the whole function:
  the source build and the setup-style build have identical bytes there, and no base relocation falls inside them).
  Any other build: `collshapes: off (sub_... is not the one of Wrexxial v0.6.0 ...)`.
- **Ports:** full ports written from the recompiled code, instruction by instruction (64-bit register arithmetic
  where the game has it, the flush-mode sequence and SSE operations of the object paths, the same stack frame for the
  calls into the game's functions). They change only r3 (and around their calls r3-r8, r1 and lr, put back as the
  game does); non-volatile registers, r0, r2, the FPRs and the vector registers are never touched.
- **Registers callers rely on** (read from all 564 call sites of the five in the recompiled code): the Xbox compiler
  keeps values in registers a callee leaves alone. After the cell read, 11 sites read r4 / r5; after all five, sites
  read f1-f11. No site reads r6-r12, r0, cr0 / cr6, xer.ca, or (after a probe) f0, f12, f13 before writing them. The
  ports touch a subset of what the game's functions touch, so all of this holds; the self-check compares it.
- **Self-check before any detour:** the game's functions and the ports (extension off) run side by side on scratch
  guest memory of the proxy's own (a 4 GB reservation; the game's memory is not used): 1,596,036 comparisons (every
  code x every in-cell position x passthrough / slopes, the walk's next cell for every code, room bytes, the override
  layer, edges, the int32 limits, no stage), comparing r3 (64 bits), the out word, r0, r1, r2, lr, r12, r13-r31, the
  FPRs (for the probes all but f0, f12, f13, their object-path scratch), r4 / r5 for the cell read, and the flush mode.
  About 260 ms offline. Moving platforms are off in it (no object list): their paths are compared offline only (the
  harness below). Any difference or fault: `collshapes: off (the self-check failed: <where>)`.
- **Detour:** a 14-byte absolute jump (`jmp qword [rip+0]` + address) over each of the five entries, all or none
  (each page the jumps touch made writable once and given its own old protection back, as an entry may span two
  pages; then FlushInstructionCache). No trampoline: the ports never call the originals, whose first bytes never run
  again. Log: `collshapes: on (self-check: N comparisons equal in T ms; ...; K of the 5 jumps span two pages)` (in
  v0.6.0 none does: the five exe entries are at page offsets 0x250 to 0xA50; the harness's entry across a page
  boundary is on a test page of its own, not in the exe).
- **Offline harness:** `python tools/hodproxy/test_collshapes.py` compiles the game's own recompiled functions (35:
  the five and all they call) from the local checkout with the game's flags, then runs the boot self-check, the same
  with the extension on (maps without the six codes), the object paths with the game's image loaded (box, circle,
  circle at 8 mod 16, quad, one-way, disabled, unknown shape, two rooms: 194,688 comparisons each way), the six
  blocks against a model of section 3, and the jump. It also prints the build check values.
- **Behaviour of the blocks, as section 3** (the ports with the extension on): the floor and ceiling probes push to
  the row past the part and go on walking as for other cells; the walls test the point's row and the rows 4 and 8 px
  above it (never below: a body's lowest point standing on a block must not reach into it), each read from whichever
  cell it falls in (an extra row counts only in one of the six codes' solid
  part, so stock cells are unchanged; callers sample 16 px apart, so an 8-row quarter is never missed): a quarter
  blocks body points up to 4 px beyond its own rows, halves their whole height; floor and ceiling see only the part.
  (The first build kept the extra rows inside the point's own cell, so a top quarter on the floor row was walked
  through: fixed 2026-11-22.) Every other caller of the cell read gets a stock stand-in for the point it asks
  about, never the raw code (so the hazard bit 0x04 of 0x14-0x16 never reaches them): 0x00 outside the part's
  columns; in them 0x03 for halves and for a top quarter's rows 0..7 (its rows 8..15: 0x00, and 0x03 only to the
  walk check when its body reaches the quarter, §2 3), 0x33 in a bottom quarter's rows 8..15 and 0x00 above it. (A top quarter answered as 0x23 in its rows only was walked through: the player's walk reads cells
  at its feet rows, rows 8 and 15 of the floor-row cell, as the trace showed; the floor probe still gives standing
  on its top.) Changed 2026-11-22 after the in-game test: a fixed 0x03
  made the player's own ground and step checks (callers that classify the cell, e.g. sub_82454AA8 / sub_82456150)
  stand players on a bottom quarter's cell top and stop them at a left-part shape's cell edge when moving left.
  HOD_COLLSHAPES_TRACE=1 (with HOD_COLLSHAPES=1) logs the first 3000 meetings with the six codes, with the caller.
- **Direct readers of the cell array (audit, 2026-11-22):** all generated code (the exe and the DLC modules) was
  searched for loads through the stage pointer `0x8291D918` to its cell array (+20) or override layer (+24), and for
  functions handed the stage pointer. Readers: `sub_823C31D8` (the cell read, ported), `sub_823C3150` (room lookup:
  the high byte only), `sub_823C2230` (reads the override layer only, which the game's gimmicks write at run time
  through `sub_823C21A8`; level cells never go there), `sub_823C1DB8` (stage setup: sets the pointers) and
  `sub_823C1FF0` (frees the layer). Functions handed the stage pointer: the room lookup, the cell read, the object
  lookup `sub_823C3F30` / `sub_823C3D40` / `sub_823C5098`, the teardown `sub_823C1FF0`, and three that never touch +20 /
  +24 (`sub_823916C0`, `sub_82448730`, `sub_825FC588`). No code reads the raw
  low byte of the main cells besides the cell read, so no change of codes is needed. Not covered: code reaching the
  map file another way (the loader's list) without the stage pointer; none was seen.
- **Risks:** two players online not tried; code that tests cells through the cell read instead of
  the four probes sees the point stand-in above (a stock code), not the shape; the object paths' default branch (an unknown shape type) is ported but
  not reached by the harness (the game's point test never finds such an object); a future Wrexxial build turns it off
  until the values in `kCsFuncs` are updated and the self-check passes on it.

## 7. K10: free heights (collision_shapes v2)

Status (2026-12-03, Opus, reserve session for coordinator 11): RE of the cell-classifying callers done (below,
[code] = read in `external/Harmony-of-Despair/generated/default`, Wrexxial v0.6.0's recompiled exe); v2 designed and
its loader side built (`tools/hodlib/kinds.py`, `tools/modloader`; tests `tools/modloader/test_kinds_v2.py`). The proxy
side is a brief for the proxy writer (`k10_collshapes_v2_proxy_brief.md`, coordinator 11's notes folder). Game checks
owed: §7.4. Plan row K10 (`behaviour_api/COMPILED_MODS_TO_LUA_PLAN.md`); `cell_height` (WASM_LOADTIME_COMPILE.md
§15.3) can bake into a v2 body once the proxy carries `hodkinds 2`.

### 7.1 What the callers that classify cells really read [code]

- **`sub_82454AA8(this, f1 x, f2 y, r6 out obj)`, the ground class under a point.** `xi, yi = floor(x), floor(y)`;
  `c = cell read (xi, yi)`; `step = floor probe (xi, yi, &obj, 0)`; `cls = (c & 1) ? sub_82454C78(c, step) : 0`.
  `cls == 1` with `|step| < 2` and no object re-reads the cell at `y + step` and turns `cls` into 4 when that cell's
  class is 4 (never: with `r4 = 0`, `82454C78` gives 0 for slopes and halves, so the branch is dead). `cls == 0`:
  when `step == 0` the probe is asked again at `y + 1` (0 again: class 0); otherwise `sub_82454D68(this, x, y, obj)`,
  the moving-platform class (reads the **object's** code at `obj+4`, never a cell; 0 with no object), masked by a
  vcall comparing the owner. `*r6 = obj`. **The surface height always comes from the floor probe** (ported, exact for
  any body); the cell code gives only the **kind** of ground.
- **`sub_82454C78(r3 code, r4 step)`, the class table.** `(c & 0xC4) == 0 && (c & 0x20)` (half cells 0x21/0x23/0x31/
  0x33...): `step == 0` → 0, else `c & 2` → 1 (solid; 2 for a water ceiling-only 0x0A-like code: `c & 8` without
  `c & 1`), else 2. Slope (`c & 0xC0`): `step == 0` → 0, else `c & 4 ? 4 : 3`. Non-slope hazard (`c & 4`, no `c & 8`):
  `5 + ((c >> 4) & 3)` (5-8). Anything else: `c & 2` → 1 (2 for `c & 8` without `c & 1`), else 2. So: **0 none,
  1 solid ground, 2 one-way ground, 3/4 slope by direction, 5-8 hazard pieces.** Bits 0x20/0x30 never change a class
  except through `step == 0`.
- **`sub_82456150(this, f1 x, f2 y)`, may the body pass this point sideways.** `step = floor probe (x, y, &obj, 0)`;
  `step == 0` → 1 (pass). Else `cls = (cell & 1) ? 82454C78(cell, step) : 0`: 0, 2, 3, 4, 7, 8 → pass; 1, 5, 6 →
  block; then a moving platform's `82454D68` class can turn it to block (1, 5, 6). Height-free as well.
- **`sub_82455AD0(this, f1 x, f2 y, f3 dx, r6 side)`, the walk/step check** (the caller behind 82455F74, the trace of
  2026-11-22). Column `X = floor(x ± edge + dx)` (edges `+2432` / `+2440`), rows `Ytop = floor(y + this[2436])`,
  `Ybot = floor(y + this[2444])`. On the ground (vcall 652 gives 0 or 1) the **floor probe** at `(X, Ybot)` gives the
  step: `-step > |dx| + 2` → 1 (too tall: blocked); a step shifts `Ytop`/`Ybot` (and marks a slope class 3/4); with
  no step a probe at `Ybot + |dx|` looks for a step down. Then the **cell read** samples the column at `Ytop`,
  `Ytop + 16`, ... and always `Ybot`: a non-slope code with 0x01 and 0x02 → 1 (blocked), 0x01 alone → class 2, a floor
  slope → 3/4, a ceiling slope asks the ceiling probe (non-zero → blocked). No floor bit → nothing. Then moving
  platforms (`sub_823C37D0` / `sub_823C3300`). Returns 0 / 1 / 2 / 3 / 4. **This is the one caller that reads
  geometry from stand-ins**: samples 16 px apart, so a body thinner than 16 rows can fall between two samples (why a
  top quarter answers 0x03 in all 16 rows, §6), and a stand-in that says solid where the cell is open blocks early.
- **Enemy edge and wall checks** (ENEMY_AI.md, `sub_82243EA8`, the floor service `sub_8225B150`, `sub_82240348`): they
  ask the floor and ceiling probes (exact for any body); the base-game enemies' own checks that use the cell read
  were not all identified (the ~95 readers), see §7.4 G7.

**Conclusion.** No caller found needs a stand-in whose *surface* is the shape's: the height comes from the probes,
and the stand-in gives the kind of ground (solid, one-way, slope, hazard) plus coarse geometry for the walk check's
16-px samples. So v2 needs **no new hook**: the probes already answer any body (`collshapes.h` run tables), and
the stand-ins can stay stock codes, chosen from the column **seen by halves**, provided the code readers' view stays
close to the probes'.

**Correction (K10-G2 FAIL, 2026-12-03, Opus):** the ground class *does* read the stand-in at the surface. 82454AA8
reads the cell at the feet row (the player's y is the surface row: probe -1 there) and calls 82454C78 only with the
floor bit; a non-half code with 0x02 (0x03) is class 1 **whatever the probe says**, a half code (0x20) is class 0 on
probe 0 and ground otherwise. So a quantised F over a row-4 floor (0x03 in rows 0-3) held Soma at row 0 (y 720, exact
724), and a quantised B over a row-5 floor (0x00 in rows 5-7) gave no ground until row 8's 0x33 (729.3, exact 725).
The walk check (82455AD0 at 82455F74) ignores the half bits (0x01 with 0x02 blocks) and, after the probe's step,
samples the row above the surface: so the rows above a surface must be air for it, and 0x33 there would block a walk
along the floor. Fixed by the stand-in rule in §7.2.

### 7.2 The v2 rule (decided, Opus)

- **Bodies:** any `mask` / `rects`, several runs per column, free tops and bottoms, kinds as in v1.
- **Quantised profile** per column: a half (rows 0-7, rows 8-15) counts as body when **4 or more** of its 8 rows are.
  The v1 profile (E/F/T/B) of the result picks the stand-ins from the unchanged §8.4 table, per pixel, with two
  exceptions (the G2 correction, §7.1): **open rows above the column's first body row take the empty code** (0x00 /
  water 0x08: no ground and no wall above a surface), and **body rows whose half reads empty take the other half's
  code** (a row-5 floor's rows 5-7: 0x33 / 0x31 / 0x3B / 0x39, half codes, so the probe decides the ground). For v1
  bodies neither applies, so v1 tables and the shared vector file are byte-identical.
- **Allowed** when, in every column, every body row lies within **4 rows** of a quantised row and every quantised row
  within 4 rows of a body row (both empty or both not); quantised profiles change only at column 8 (v1's horizontal
  rule; 1-px columns stay with v1b); hazard-platform seen as B is refused (as v1). So callers that classify cells see
  each surface within 4 px of where the probes put it (floor at rows 1-4: seen at row 0; rows 5-7: seen at row 8;
  9-12: row 8). Why 4: the walk check already accepts steps up to `|dx| + 2`, the wall probes' extra rows are 4 px
  apart, and v1 accepted 8 rows (the top quarter's column) in game.
- **Files:** `collision_shapes.txt` starts `kinds 2` when a start uses a v2 body, else `kinds 1` (older proxies keep
  running v1-only starts). The Mod Loader refuses a start with a v2 body unless the proxy carries `hodkinds 2`
  ("update the HoD proxy"). Vectors: `tools/hodlib/tests/collision_shape_vectors_v2.json` (37 bodies x kinds x water,
  207 rows; `python -m hodlib.kinds vectors` writes both files).
- **Editor:** no change: the catalogue sends masks, shapes.js draws any body, and the server's validation is
  kinds.py's.

### 7.3 What stays approximate

Hazard kinds hurt where the stand-in says hazard (from the body's top down; below it, the quantised area: up to 4 px
more or less than the body); under a body seen as T, the open rows read the empty code to every caller but the walk check, which
reads the T code there only while its body reaches the column's last body row (as v1's top quarter, §2 3; 2026-12-08); water inside a column seen as T or F reads as the solid water code (as v1). The air above a
free top (at most 4 rows: tops at rows 1-4) is where one walk-check sample (16 px apart) can miss a floating solid
body; the exact wall probes still see it (G4's extra point). Open rows between two runs of one column keep the
quantised code (a gap of at most 8 rows inside one cell: no player fits there; a short enemy might read ground in it).

### 7.4 Game checks owed (after the proxy builds `hodkinds 2`; runner, Wrexxial v0.6.0)

- **K10-G1** boot: `collshapes: on` with the self-check line; a v1-only start unchanged (kind file `kinds 1`).
- **K10-G2** a solid floor with its top at row 4 and one at row 5 (seen F / B): walk at it from flat ground (expect a
  wall: steps over `|dx| + 2`), jump onto it, stand (memory read: feet y = top - 1; the object's y float at +92, as `sub_82240348` reads it), walk off
  both sides, no 4-px hop or sink.
- **K10-G3** a body hanging down to row 11 (seen F): the head stops at row 12; walking under it at floor level.
- **K10-G4** a floating 4-row ledge, rows 2-5 (seen T): stand on it, jump through from below (platform kind), walk
  under it.
- **K10-G5** a penned patrolling enemy (memory `pen-enemies-for-kill-tests`) on a row-5 floor: turns at its edges,
  no fall-through.
- **K10-G6** hazard from row 4 (seen F): where it starts to hurt (expect up to 4 px above the body).
- **K10-G7** `HOD_COLLSHAPES_TRACE=1` on the G2 level: the callers that meet the v2 codes (the census of the cell
  read's other users; any beyond 82454AA8 / 82456150 / 82455AD0 that misbehave get their own RE).
