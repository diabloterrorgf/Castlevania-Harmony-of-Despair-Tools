# Hitbox overlay: design (2026-12-03, Opus)

The user asked: "a mod to draw hitboxes, hurtboxes, collision in different colors ... keyboard keys to turn the display
on and off. This will ship next version." This is the design; the code follows it.

## 1. Shape

- **The mod** is a built-in Mod Loader game mod, `hitbox-overlay` ("Hitbox overlay"), a Lua behaviour mod like
  `music-zones`: on/off in the loader, its keys as loader options, its colours and layer list in its own data file
  (`overlay.json`). Everything the player sees is decided in its Lua and data.
- **The proxy part is generic** (the "no mod-specific code in the proxy" rule): a debug-view facility any mod or tool
  can use, all in new files. Nothing in it knows about hitboxes as a feature, colours, keys or a legend.
- **The art** is made by a new generic resource recipe kind, `debug-font-art`: one small sprite with a white block
  (frame 0) and a 5x7 font (frames 32-126, the ASCII code). Vertex colours tint it, so any mod gets flat colour quads
  and short text with the existing `hod.draw_quads` / `hod.draw`. It is written from the player's own game file (the
  game's effect sprite container, as the OoE glyph art), so no game bytes ship.

Why not a Present hook or the recomp's ImGui: the proxy has no D3D hook today, the recomp's renderer is not ours to
patch (no exe changes), and the game has no untextured primitive draw (searched: 823D2648 is the one draw primitive).
Copying the engine's own sprite draw with vertex colours is what `hod.draw_quads` already does.

## 2. Proxy: the debug view (Lua)

New engine header `behaviour/bh_debugview.h` (Lua calls), plain-data header `behaviour/bh_colview.h` (the capture
table), hook header `colview.h` (two hook rows and the shape-mask bridge, included by `features.h`). Hooks are
installed only when a loaded mod's Lua names `collision_boxes` (as `enemy_boxes` today).

- `hod.key(name) -> bool`: the key is held now (or, for a keyboard key, was tapped since the last read: a tap shorter
  than a frame still counts once), and the game's window is in front (the foreground window belongs to
  this process); false otherwise. Names: `F1`-`F24`, `A`-`Z`, `0`-`9`, `NUM0`-`NUM9`, `SHIFT`, `CTRL`, `ALT`, `SPACE`,
  `TAB`, `ENTER`, `ESC`, `BACKSPACE`, `INSERT`, `DELETE`, `HOME`, `END`, `PAGEUP`, `PAGEDOWN`, `UP`, `DOWN`, `LEFT`,
  `RIGHT`, and pad buttons `PAD_A`, `PAD_B`, `PAD_X`, `PAD_Y`, `PAD_LB`, `PAD_RB`, `PAD_LS`, `PAD_RS` (stick clicks),
  `PAD_BACK`, `PAD_START`, `PAD_UP`/`DOWN`/`LEFT`/`RIGHT` (any XInput pad, read with `XInputGetState`; xinput1_4 loaded
  on the first pad name). An unknown name raises. Edge detection is the script's (it keeps last frame's value).
  GetAsyncKeyState + one GetForegroundWindow a call: no hook, no window procedure.
- `hod.collision_boxes() -> array`: every collision shape the game registered (823C4C40) or queried with (823C5098)
  in the last complete frame, ≤1024: `{kind = "rect"|"circle"|"quad", x0, y0, x1, y1 (bounds), cx, cy, r (circle),
  quad = {x1, y1, x2, y2, x3, y3, x4, y4} (quad), flags, list, query (true: an attacker's query), owner = "player" |
  "enemy" | "other"}` in stage pixels (y down, as `p.x`/`p.y`). Read from the game's live requests, never re-derived.
  `flags` is the raw request word (WASM_LOADTIME_COMPILE §15.2: 0x1 body, 0x2 attack, 0x8 hittable, 0x10 guard, bits
  30-31 the side); the census that names every kind is still owed, so the roles are the script's choice.
  A player's box 0 changed by `hod.hurtbox` (spec "v0.48: `hod.hurtbox`") shows as modded: its row (823C4C40
  order 6) rewrites the shape before the capture rows (95 / 96) read it.
  **Cost:** the two hook rows run inside the collision lock and do one atomic load when nobody asked; a call arms the
  capture for 0.5 s (a script that stops asking stops the copying). Armed: bounds read from the shape (no game call),
  one record append under a leaf SRW lock. Two buffers flip on the engine's frame mark (`g_frame_no`).
- `hod.cells(x0, y0, x1, y1) -> codes, cx, cy, w, h`: the stage cells covering that area (16 px, clamped to the map,
  ≤16384 cells), `codes` a string of one byte per cell, row-major, the cell read's code (the overlay byte layer over
  the grid's low byte, as `hod.cell`). nil when there is no stage map.
- `hod.cell_runs(x0, y0, x1, y1, classes) -> runs` or nil: the same cells merged natively into row runs, so a script
  never loops over cells. `classes` is a 256-byte string (the script's class of each code; 0 = leave out; 128-255 =
  never merged, one run per cell, e.g. slopes whose geometry depends on the code). `runs` is a flat array `{cx, cy, n,
  code, ...}` (≤4096 runs; run n cells long from cell cx, cy; code its first cell's), cut at 4096 runs. The cells read
  are capped as `hod.cells`'.
- `hod.cell_mask(x, y) -> kind, water, rows` or nil: for a `collision_shapes` cell (codes 0x11-0x16 in a room with a
  shape), its kind (`solid`, `platform`, `hazard`, `hazard-platform`), water, and 16 row masks (bit x = body pixel at
  column x), from the stage's published shape table (`collshapes.h` `Shape::mode`, 1 on a body pixel; read only). nil for a stock cell.

Not in this build: WASM imports for these (a tool's calls; can follow the same rules). The owner-draw path, draw
limits (512 draws, 2048 quad vertices a frame per mod and player) and draw order are `hod.draw_quads`' own.

## 3. The mod

`tools/modloader/builtin/hitbox-overlay/hitbox_overlay.lua` + `overlay.json` (colours, opacities, which cell codes
are which class) + the `debug-font-art` overlay (`data/opd/skill/dbg/p_dbg00.opd`, `f_dbg00.csr`, `c_dbg00.col`).

- **Layers:** attacks (hitboxes), hurt (hurtboxes, guard boxes, other bodies), collision cells. Each toggles; a master
  key shows/hides everything with the legend.
- **Classes and default colours** (ARGB, fills ~30% with a solid outline): player attack orange `FF8000`, enemy attack
  red `FF2020`, hurtbox green `30FF60`, guard yellow `FFE040`, other body grey `C0C0C0`; cells: solid blue `3070FF`,
  one-way floor cyan `40E0FF`, ceiling only violet `A060FF`, half block light blue `80A8FF`, slope teal `20C0A0`,
  hazard magenta `FF30C0`, water deep blue `2040C0` (fill only), mod shape white `FFFFFF` (its real pixel rows).
  Classification (from COLLISION_SHAPES / game-collision-bits): slope = `c & 0xC0` (the game's formula, height
  `((c>>4)&3)*4 + (x' >> ((c>>6)-1))`, mirrored on 0x04; ceiling slope on 0x02); otherwise hazard = 0x04 without 0x08,
  water = 0x08, half = 0x20 (top) / 0x30 (bottom), solid = 0x03 or 0xFF, one-way = 0x01 without 0x02, ceiling = 0x02.
- **Roles of a box:** `query` or flags 0x2 -> attack (player or enemy by owner); 0x10 -> guard; 0x8 -> hurt; else
  body. Boxes are drawn first (outline + fill), then cells (`hod.cell_runs` with the mod's 256-byte class table, built
  once at load), then the legend; when the quad budget (512 quads a frame) runs out the cells are cut, never the boxes.
  **Lua budget** (200,000 instructions a handler): no per-cell Lua loop (the proxy merges); per frame about 30
  instructions per box, 20 per run and 10 per legend letter, so a busy screen (100 boxes, 400 runs, 200 letters) stays
  near 15k. The capture shows the last complete frame (one frame behind the sprites).
- **Legend:** top-left of the view, scaled with the camera so it keeps its screen size: a swatch and a name per shown
  class, plus the key hints. Text from the font frames.
- **Drawing:** in the first local player's `after_update` (`p.is_local`, lowest `p.index`), list 6, depth 1e6 (over
  the foreground tiles, layer 5). Nothing is drawn, read or armed while the overlay is off. While that player has no
  owner draw (a load, a transition) the overlay is not drawn.
- **Keys (defaults, options in the loader):** F8 everything on/off, F5 hitboxes, F9 hurtboxes, F1 collision, End the AI view
  (AI_VIEW_OVERLAY_DESIGN.md; its key option offers End, Page Down, Delete, Home, Page Up, Insert or none). Taken by
  the recomp: F2 FPS, F3 debug overlay, F4 settings, F6 menu, F7 30/60, F11 fullscreen, the console key left of 1 (backtick / ^); keyboard play
  uses W A S D, arrows, Space, Shift, R, E, Q, F, Escape, Tab (README "Controls"). F10 is avoided (Windows menu key),
  F12 too (Steam screenshot). Each key option offers F1, F5, F8, F9, Insert, Home, Page Up or no key (8 choices, the loader's cap).
  **Pad:** holding the left stick click for one second (60 frames) toggles everything; an option, **off by default**.
  (Was both stick clicks: runner 26, 2026-12-03, found the right stick click is the game's camera zoom.) XInput pads
  only.
- **Look options (user, 2026-12-03):** `colors` standard / contrast / colorblind / pastel (sets in `overlay.json`
  `schemes`; `colors` there overrides single colours), `line` 1 / 2 / 3 / 5 px, `fill` outline + light fill / outline only /
  outline + faint fill / strong fill without outline (boxes; cells keep their fill). To stay within 8 options the pad
  hold and "shown at start" share one `start` option (shown, hidden, shown + pad hold, hidden + pad hold).
- **Options reach the script** through a new computed data id `options` (`hodmod.BEHAVIOUR_COMPUTED`): the mod's chosen
  option values as JSON, generic for any behaviour mod.
- **Off cost:** one `after_update` handler that reads 4-6 keys (GetAsyncKeyState) and returns.

## 4. Checks owed

Offline: the capture table and key names (C++ suite), the recipe (writes, reads back, font frames), the built-in mod
(make_hodmods, options data), the mod's classification against the collision vectors. In game (runner, user's OK):
boot check; each layer on/off by its key and by the pad combo; hitboxes on a whip swing, a sub-weapon, an enemy's melee
and shot; hurtboxes on players and enemies; a guard box with a shield; collision on a stage with slopes, water, hazards
and a `collision_shapes` mod; frame time with it off and on (the FPS counter, F2).
