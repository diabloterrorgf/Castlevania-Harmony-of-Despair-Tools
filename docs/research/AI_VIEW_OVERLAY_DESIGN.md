# AI view overlay: design (2026-12-08, Opus)

The user asked (2026-12-08): "Add a thing to our debug draw that shows how AI reads the room/area overlayed ... with the
mod that show collision in game". Chosen (all four): room bounds per enemy, boss copies' mapped areas, our AI engine's
senses, Game-sense's room read. It is a new layer **AI** of the built-in `hitbox-overlay` mod
(`tools/modloader/builtin/hitbox-overlay/`), with its own key (option `key_ai`, default `END`: F10 is the Windows menu key) and legend rows, drawn
under the boxes and over the cells. Rules kept: the proxy part is generic (no mod-specific code), reads only what the
game or the proxy's own AI already decide (never re-derived), costs nothing while no script asks (armed 0.5 s per call,
as `hod.collision_boxes`).

## 1. What the AI reads [code]

- **Rooms.** The game's room of a point is the high byte of its stage cell word (`sub_823C3150`; the proxy's
  `stage_room_rect` reads the same byte). Enemy AI compares rooms: Menace's target pick only takes players whose room
  equals his (822AB0C0, `823C3150(session, x, y)`), and boss copies get their room's values from the room at their
  position (`copy_room`) or their kept home room (`copy_home`, Brauner).
- **Boss copies' areas.** For each wrapped call the proxy maps the stock room's values onto the copy's room
  (`RoomScope`: x from the room's left edge, y from its bottom; Gergoth's span table from his floor span). The values it
  gives back are rects and points: Menace's floor / ledge / rooms-above rects (`lastrects.h`), target clamp and points;
  Brauner's intro rect, arena centre and perches; Dracula's band centre and DRA3 walk point; Gergoth's attack window.
- **Our AI engine's senses** (`tools/enemyai/hodai_exe.h`): the target (+96/+100: the nearest player), the probes
  `wall_ahead` / `ledge_ahead` (their points per side and answers, `wall_c` / `floor_c`), the sight ray
  (`Services::sight`, `sub_8224E890`) and its answer, the patrol side.
- **Game-sense** (`tools/hodsense/hs_nav.py` `NavMap`): stand spots (nodes: x, y, room, low, water, one-way) and moves
  between them (walk / jump / drop / warp / break), built per movement model from the stage cells, outside the game.

## 2. Proxy (generic)

- `hod.rooms(x0, y0, x1, y1) -> runs` or nil: the stage cells' room bytes over that area as row runs `{cx, cy, n,
  room, ...}` (as `hod.cell_runs`, merged by equal room; room 0 left out; same caps). The mod draws each room's border
  where the byte changes and tints the rooms that hold an enemy.
- `hod.room_at(x, y) -> room, x0, y0, x1, y1` or nil: the room byte at a point and its extent along that cell row and
  column (`stage_room_rect`'s rule).
- `hod.ai_view() -> array` (<= 64 records, armed 0.5 s per call): one record per enemy the proxy's code ran for in the
  last complete frame: `{enemy = h, x, y, who = "<class name>", room = {x0, y0, x1, y1}, stock = {x0, y0, x1, y1} (boss
  copies: the stock room their values come from), shapes = {{label, kind = "rect" | "point" | "line", x0, y0, x1, y1},
  ...} (<= 16), senses = {target = {x, y}, wall = {{x, y, hit}, ...}, ledge = {{x, y, floor}, ...}, sight = {x0, y0,
  x1, y1, clear}} (AI-engine enemies)}`. Filled by the writers below into a double buffer flipped on the engine's frame
  mark, under a leaf SRW lock (as `bh_colview.h`), only while armed. Writers:
  - RoomScope users (bcx wrappers): room, stock room and the table's own named shapes (each table lists the rects and
    points it maps, with labels: e.g. Menace "LEDGE", "FLOOR", "UP-R", "UP-L", "CLAMP", "TARGET");
  - the AI engine's think (hodai_exe.h): target, probes, sight.
- `hod.debug_feed(name) -> array` or nil: shapes an outside tool wrote to `hodmods\debug\<name>.txt` (a line format:
  `rect x0 y0 x1 y1 color label`, `point x y color label`, `line x0 y0 x1 y1 color label`; <= 4096 lines, re-read when
  the file's time changes, at most once a second). Generic: any tool can draw into a script's overlay.

## 3. Game-sense

`hodsense` writes `<game copy>\hodmods\debug\gamesense.txt` when a NavMap is built or changes (stand spots as points
labelled by room, moves as lines coloured by kind, rooms' extents as rects), only when the kit or a flag asks
(`--overlay-feed`); nothing changes for runs without it.

## 4. The mod

New layer `ai` (key option `key_ai`, default `END`; option `ai` on / off at a stage's start; legend rows ROOM, ENEMY ROOM, STOCK ROOM, AI RECT, AI POINT,
TARGET, PROBE, SIGHT, GAME-SENSE). Colours in `overlay.json`'s schemes. Draw order: cells, then rooms' borders and the
AI shapes, then the boxes, then the legend. Labels in the debug font at small scale. Quad budget: the AI layer takes at
most 120 of the 500 quads; past it the rest is skipped for that frame.

## 5. Steps

1. `hod.rooms` / `hod.room_at` + the mod's room layer (enemy rooms from `hod.actors` positions).
2. `hod.ai_view` with the RoomScope writers (boss copies).
3. The AI engine's senses into `hod.ai_view`.
4. `hod.debug_feed` + Game-sense's feed.
Each: harness tests, one Sonnet high review, a boot check through Game-sense, a CHANGELOG line, a `C-` row for the
in-game look (a Game-sense run with the overlay on and a capture).
