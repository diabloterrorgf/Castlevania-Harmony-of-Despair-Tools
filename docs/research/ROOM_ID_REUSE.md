# Room id reuse: levels over 255 rooms (2026-12-13)

The game's room id is 8 bits (255 rooms). The Level Editor keeps its own room numbers and, at export, gives rooms game
ids 1..255, reusing an id only where the game can't tell two rooms apart. Built in `tools/hodlib/roomids.py` (T-le-room-id-reuse);
checked in the game by C-le-room-id-reuse. The rules come from a study of the 442 room-id readers in the v0.6.0 image.

## 1. Decision (the user's "C for now", 2026-12-13)

**The game's room id stays 8 bits. This is a documented bound.** A u16 room layer can't be ported
cleanly. The id is 8 bits in the map format, in the module ABI, in object structs and in the code that uses it:

- **Map format:** the hit2 header has a room count and one u8 neighbour list per room (`tools/hodlib/stage.py`).
  Stage setup `823C1DB8` builds one room object per id from them [code].
- **Collision handles:** `823C4C40` (151 call sites) returns a u32 handle with the room in bits 22-29. Seven
  decoders read that field back [code].
- **DLC module ABI:** DLC enemies hold their rooms as **bytes** +543/+544/+545 that the exe fills (`82254F80`,
  `82250B78`). Widening them changes the DLC modules' struct layout [code + doc].
- **48 stores into byte fields** of enemies, shots and gimmicks. Many of the 442 call sites also truncate the result
  to 8 bits (`clrlwi ...,24`) inside large AI functions [code].

So the tools keep the game's 8-bit id and work around it.

**The user-facing limit goes away in the tools: rooms reuse ids.** The editor keeps its own room numbers, with no
limit. When it exports a level, it gives each room a game id from 1..255 and reuses an id only where the game can't
tell those rooms apart (rules R1-R5 below). This works because the engine study found that every use of the id is
local except the "player in my room" tests, and the rules give those rooms ids of their own.

- A level whose highest room number is 255 or less exports exactly as today: room n keeps id n, with the same
  serialisation. Nothing changes for existing levels.
- No new game code: the level loads on stock Wrexxial 0.6.0 and on the proxy alike.

**The rules** (from the study):
- **R1:** rooms that touch get different ids.
- **R2:** rooms that share an id are at least 640 px (40 cells) apart, measured between their bounding boxes. The
  largest gate found is 384 px.
- **R3:** every boss room has an id of its own: the level's boss room and extra boss rooms, and any room holding a
  boss enemy (exe or DLC).
- **R4:** a room holding an enemySwitch, an enemy group or a spawner has an id of its own.
- **R5:** a room holding an enemy with an ungated room test has an id of its own. For a custom AI the rule is conservative, because
  the editor can't see whether a script calls `room()`.
- **Budget:** the rooms with ids of their own, plus the shared ids, must fit in 1..255. If they don't, export stops and
  names the rooms with ids of their own. A level only hits this with more than about 200 boss, switch or R5 rooms.

## 2. Build plan (row `T-le-room-id-reuse`, Level Editor; Sonnet can apply it once this plan is reviewed)

**Built 2026-12-13 (`T-le-room-id-reuse`, Level Editor).** `hodlib/roomids.py` (assign, R3-R5 special rooms, R1/R2 conflicts, shape-code merge, `to_game`) and `build_package.apply_room_ids`; identity path = old bytes (45 projects byte-identical). Two deviations from the plan above: **(1)** there is no separate `rooms` layer: the editor's `p.hit` is a Uint32Array (`room << 8 | code`, room 1..65535), saved as u16 `hit` while every room <= 255 and as u32 `hit32` with level format 12 (`LEVEL_FORMAT 12`, `SHARE_PACK_VERSION 10`) otherwise, so the 47 `>> 8` readers keep working; **(2)** the assignment exists in Python only (no JS port, so no shared vector file) and the editor has no early budget warning: the export error names the rooms with ids of their own. Game check: kit `work/room_ids_1213/kits/room_ids.json` (C-le-room-id-reuse).

1. **Project format:** the room number moves out of the high byte of `hit` into a `rooms` layer (u16 per cell; a
   project version bump; old projects are migrated from `hit >> 8`). Every reader of the room through `hit >> 8` /
   `hit & 0xFF00` moves to the layer, found by grep. There are 47 `>> 8` uses in `editor.js` (the caps at ~1736 with
   its `Uint8Array(256)`, ~5254, ~6874, the `boss_rooms_more` filter at ~4829, overlays such as ~1649), plus
   `bossareas.js`, `shapes.js`, `hodlib/build_package.py`, `chapterpack.py`, `room_prefabs.py`, `library.py`,
   `clone_stage_package.py`, `extract_library.py` and `hodsense/hs_stage.py`. Tools that read exported hit2 files
   keep reading the game byte.
2. **Export assignment** (one function in the export path, with Python and JS kept equal by a shared vector file):
   - if the highest room number is 255 or less, room n gets id n, with no renumbering;
   - otherwise, build a graph with an edge between rooms that break R1/R2;
   - give the R3-R5 rooms unique ids first. The enemy classes come from one list in the build: the exe bosses, the DLC
     bosses with the +544 == +545 boss start, the R5 enemies by editor kind, and "custom AI" meaning any enemy whose
     behaviour is a script or module of the level's own;
   - colour the rest greedily (largest first) with the remaining ids;
   - fail with a clear message when the budget is exceeded.
3. **Data keyed by room:** `boss_room`, `boss_rooms_more`, the collision-shape rows (`shapes.js`, "codes per room")
   and music zones, if any key on rooms, stay in editor numbers in the project and are translated at export.
   Collision-shape codes are allocated per editor room at paint time (`shapeAlloc`, editor.js ~1764) and sit in the
   cell's low byte. When rooms share a game id, export merges their shape sets, renumbers the codes in that id's 15 and
   rewrites those cells' low bytes. A room whose merge would pass 15 codes gets an id of its own.
4. **The game byte today:** the exported `Hit2.cells` carry the game id in the high byte (stage.py line 27). On the
   identity path export calls the same serialisation as today, unchanged. Only a level over 255 rebuilds the hit2
   neighbour lists from game ids (`serialize(recompute_rooms=True)`). The pause-map builder (`build_package.minimap_image`) and the boss-room fixes use the export's map,
   written beside the level as `room_ids.json` (editor room → game id). Game-sense `hs_nav` and the proxy's per-room
   tables read the game byte and work on game ids as they are.
5. **Scripts:** `hod.room_at` / `hod.rooms` return game ids, and the docs say that two rooms may share one. Giving
   scripts the editor's room number would take a room-map chunk read by the proxy. It is not needed (R5
   covers custom AI) and has no row.
6. **Tests:**
   - unit tests of the assignment: identity at 255 or fewer, each rule, the budget error, a 300-room Auto rooms level;
   - an export round-trip;
   - byte identity: existing levels (a base-game chapter and an editor test level) export byte-identical to today.
7. **Game check (kit written, not run):** a 300-room Auto rooms level on Wrexxial 0.6.0, played by Game-sense
   autoplay, folded into the next editor kit. It checks:
   - the level loads;
   - a troop and an imp in two rooms that share an id, 700 px apart, stay asleep while the player is in the other
     room;
   - the boss room's fight starts only on entry.

**Before building** (open items from the study):
- `82495AB8`: what the object is;
- the per-shape test inside `823C5098`;
- the shot fields with no reader found;
- how the stand-in picks its target.

Each is expected to be local or covered by R3-R5. The first build step reads the first two.

---

