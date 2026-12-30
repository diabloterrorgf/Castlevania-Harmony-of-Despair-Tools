// Custom collision shapes (spec v0.28 "level and menu kinds" §C; plan COMPILED_MODS_TO_LUA_PLAN.md §3.2, §8.5, §8.8).
// A shape belongs to a game mod (its .hodmod's behaviour.collision_shapes) and is known as "<mod uuid>/<shape id>". A
// cell holds a code 0x10-0x1F in its low byte and its room in the high byte; the level's table
// collision_shapes: [{room, code, mod, shape}] says which shape each (room, code) is. Codes are local to a room, so a
// room holds up to 16 different shapes. Levels made before tables (Extended collision, codes 0x11-0x16, no table) keep
// working: a code without a row in the table is Enhanced Level Editor Features' shape with that default_code (what
// the Mod Loader writes for them), and a level whose shapes are all such defaults saves no table at all.
// On an OpenHoD build (CAPS.cell_shapes) a room may hold more: the cells past its codes are per-cell shapes
// (OPENHOD_LIMITS.md §5.3): code 0x10 and an entry p.collision_shape_cells {cell index: "mod/shape"} (saved as
// [[index, mod, shape]], level format 13). A room with such cells gives 0x10 to no room shape (its codes are 0x11-0x1F),
// so a 0x10 cell there with no entry is a stray (plain 0x00). An entry counts only while its cell's code is 0x10.
// Loaded before editor.js; pure functions over a level (p) and the catalogue the server sends (index.collision_shapes).
'use strict';
const SHAPE_ELEF = '0269e513-dc78-5ec0-896b-21ec5404af07';   // (Enhanced Level Editor Features, mod id collision-shapes)
const SHAPE_ELEF_ID = 'collision-shapes';
const SHAPE_CODE_MIN = 0x10, SHAPE_CODE_MAX = 0x1F;   // (0x10 too: the scan of every game stage found none using it, K1a)
// (the order a room's shapes take codes: 0x11-0x1F, then 0x10; as hodlib/kinds.py ALLOC_CODES)
const SHAPE_ALLOC = [0x11, 0x12, 0x13, 0x14, 0x15, 0x16, 0x17, 0x18, 0x19, 0x1A, 0x1B, 0x1C, 0x1D, 0x1E, 0x1F, 0x10];
const SHAPE_PER_ROOM = SHAPE_ALLOC.length;
// Enhanced Level Editor Features' six (its default codes 0x11-0x16): what a legacy code means, and the catalogue's
// entries for that mod while its .hodmod does not list them yet. [code, id, name, x0, y0, x1, y1]
const SHAPE_LEGACY = [
  [0x11, 'half-left', 'Half block, left', 0, 0, 8, 16], [0x12, 'half-right', 'Half block, right', 8, 0, 16, 16],
  [0x13, 'quarter-top-left', 'Quarter block, top left', 0, 0, 8, 8], [0x14, 'quarter-top-right', 'Quarter block, top right', 8, 0, 16, 8],
  [0x15, 'quarter-bottom-left', 'Quarter block, bottom left', 0, 8, 8, 16], [0x16, 'quarter-bottom-right', 'Quarter block, bottom right', 8, 8, 16, 16],
];
const SHAPE_LEGACY_ID = Object.fromEntries(SHAPE_LEGACY.map((e) => [e[0], e[1]]));
const SHAPE_ID_RE = /^[a-z0-9][a-z0-9-]{0,39}$/;
const SHAPE_UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const SHAPE_KINDS = { solid: '#e05a40', platform: '#3a8bff', hazard: '#40e040', 'hazard-platform': '#b0e040',
  'oneway-wall-right': '#ff9a3c', 'oneway-wall-left': '#ff9a3c', 'oneway-ceiling': '#c070ff', 'player-only': '#ff4fd8',
  'oneway-floor': '#20c8b0' };
// One-way kinds (hodlib/kinds.py KINDS_ONEWAY, docs/research/ONE_WAY_COLLISION.md): the side that stops bodies, drawn
// as a bar on the body's face: a wall that stops bodies going right faces left, and so on
// (the one-way floor, ONE_WAY_COLLISION.md §7: its top face; you jump up through it and can't drop down through it)
const SHAPE_ONEWAY_FACE = { 'oneway-wall-right': 'left', 'oneway-wall-left': 'right', 'oneway-ceiling': 'bottom', 'oneway-floor': 'top' };
function shapeFaceBars(d) {   // [[x, y, w, h]] in px of the cell: the blocking face of each body rect, 3 px thick
  const f = SHAPE_ONEWAY_FACE[d.kind];
  return d.rects.map(([x, y, w, h]) => f === 'left' ? [x, y, Math.min(3, w), h] : f === 'right' ? [x + w - Math.min(3, w), y, Math.min(3, w), h]
    : f === 'top' ? [x, y, w, Math.min(3, h)] : [x, y + h - Math.min(3, h), w, Math.min(3, h)]);
}
const SHAPE_MISSING = '#ff1744';
const shapeKey = (mod, id) => `${mod}/${id}`;
const shapeKeySplit = (k) => { const i = k.indexOf('/'); return [k.slice(0, i), k.slice(i + 1)]; };
const isShapeCode = (c) => c >= SHAPE_CODE_MIN && c <= SHAPE_CODE_MAX;

// ---------------------------------------------------------------- catalogue
// SHAPES: key -> {key, mod: {uuid, id, title, on, builtin}, id, name, kind, water, default_code, body: Uint8Array(256),
// rects: [[x, y, w, h]] (the body as rectangles, for drawing), tops: [[x, y, w]] (platform tops)}
let SHAPES = new Map(), SHAPE_MODS = [];
function shapeBody(s) {
  const body = new Uint8Array(256);
  if (Array.isArray(s.mask) && s.mask.length === 16) {
    for (let y = 0; y < 16; y++) for (let x = 0; x < 16; x++) body[y * 16 + x] = String(s.mask[y] || '')[x] === '#' ? 1 : 0;
  } else if (Array.isArray(s.rects)) {
    for (const r of s.rects.slice(0, 16)) {
      if (!Array.isArray(r) || r.length !== 4) continue;
      const [x0, y0, x1, y1] = r.map((v) => Math.max(0, Math.min(16, v | 0)));
      for (let y = y0; y < y1; y++) for (let x = x0; x < x1; x++) body[y * 16 + x] = 1;
    }
  }
  return body;
}
function shapeRects(body) {   // row runs merged downwards where the same run goes on
  const out = [], open = new Map();
  for (let y = 0; y <= 16; y++) {
    const runs = [];
    if (y < 16) for (let x = 0; x < 16; x++) if (body[y * 16 + x]) { let e = x; while (e < 16 && body[y * 16 + e]) e++; runs.push([x, e]); x = e; }
    const seen = new Set();
    for (const [a, b] of runs) { const k = a * 32 + b; seen.add(k); if (!open.has(k)) open.set(k, [a, y, b - a, 0]); open.get(k)[3]++; }
    for (const [k, r] of [...open]) if (!seen.has(k)) { out.push(r); open.delete(k); }
  }
  return out;
}
function shapeTops(body) {   // body pixels with open space (or the cell's edge) above
  const out = [];
  for (let y = 0; y < 16; y++) for (let x = 0; x < 16; x++) {
    if (!body[y * 16 + x] || (y && body[(y - 1) * 16 + x])) continue;
    let e = x; while (e < 16 && body[y * 16 + e] && !(y && body[(y - 1) * 16 + e])) e++;
    out.push([x, y, e - x]); x = e - 1;
  }
  return out;
}
// The catalogue from the server: [{uuid, id, title, on, builtin, shapes: [{id, name, kind, water, mask | rects,
// default_code}]}]. Enhanced Level Editor Features' six are added when its file does not list them yet.
function shapesSetCatalogue(list) {
  SHAPES = new Map(); SHAPE_MODS = [];
  const mods = Array.isArray(list) ? list.slice() : [];
  let elef = mods.find((m) => m && m.uuid === SHAPE_ELEF);
  if (!elef) { elef = { uuid: SHAPE_ELEF, id: SHAPE_ELEF_ID, title: 'Enhanced Level Editor Features', on: true, builtin: true, shapes: [] }; mods.unshift(elef); }
  if (!Array.isArray(elef.shapes) || !elef.shapes.length) {
    elef = Object.assign({}, elef, { shapes: SHAPE_LEGACY.map(([c, id, name, x0, y0, x1, y1]) => ({ id, name, kind: 'solid', rects: [[x0, y0, x1, y1]], default_code: c })) });
    mods[mods.findIndex((m) => m && m.uuid === SHAPE_ELEF)] = elef;
  }
  for (const m of mods) {
    if (!m || !SHAPE_UUID_RE.test(String(m.uuid || '')) || !Array.isArray(m.shapes) || !m.shapes.length) continue;
    const mod = { uuid: m.uuid, id: String(m.id || ''), title: m.built_in ? 'OpenHoD' : String(m.title || m.id || m.uuid).slice(0, 80), built_in: !!m.built_in, on: m.on !== false, builtin: !!m.builtin };
    const shapes = [];
    for (const s of m.shapes) {
      if (!s || !SHAPE_ID_RE.test(String(s.id || '')) || !SHAPE_KINDS[s.kind]) continue;
      // (pure: a cell_height function makes the body at the start, which the editor can't run: a hatched placeholder)
      const pure = typeof s.pure === 'string' && SHAPE_ID_RE.test(s.pure) ? s.pure : '';
      // (player-only: no body, a stock one-way floor code the player reads and enemies don't; kinds.py KIND_PLAYER)
      const alias = s.kind === 'player-only' && Number.isInteger(s.alias) && s.alias > 0 && s.alias < 256 && (s.alias & 3) === 1 ? s.alias : 0;
      if (s.kind === 'player-only' && !alias) continue;
      const body = pure || alias ? new Uint8Array(256).fill(1) : shapeBody(s);
      if (!body.some((v) => v)) continue;
      const nm = String(s.name || s.id).slice(0, 60) + (pure ? ` (made by ${pure})` : '');
      const e = { key: shapeKey(mod.uuid, s.id), mod, id: s.id, name: nm, kind: s.kind, water: !!s.water, pure, alias,
                  default_code: isShapeCode(s.default_code | 0) ? s.default_code | 0 : 0, body, rects: shapeRects(body), tops: shapeTops(body) };
      if (SHAPES.has(e.key)) continue;
      SHAPES.set(e.key, e); shapes.push(e);
    }
    if (shapes.length) SHAPE_MODS.push({ mod, shapes });
  }
}
shapesSetCatalogue([]);
// (the editor's index carries the catalogue; it is read again whenever the index is)
let SHAPES_FOR = null;
function shapesSync() {
  const ix = typeof S !== 'undefined' && S ? S.index : null;
  if (ix && ix !== SHAPES_FOR) { SHAPES_FOR = ix; shapesSetCatalogue(ix.collision_shapes); }
  return SHAPE_MODS;
}
const shapeDef = (key) => { shapesSync(); return SHAPES.get(key) || null; };
const shapeLegacyKey = (code) => (SHAPE_LEGACY_ID[code] ? shapeKey(SHAPE_ELEF, SHAPE_LEGACY_ID[code]) : null);
// What a missing shape is called: its id and the mod's UUID (the level only knows those)
function shapeLabel(key) {
  const d = shapeDef(key);
  if (d) return `${d.name} (${d.mod.title})`;
  const [m, id] = shapeKeySplit(key);
  return `${id} (mod ${m.slice(0, 8)}…, not installed)`;
}

// ---------------------------------------------------------------- the level's table
// A table read from a file, cleaned: rows {room 0-65535, code 0x10-0x1F, mod uuid, shape id}, (room, code) once each.
function shapesClean(v) {
  if (!Array.isArray(v)) return undefined;
  const out = [], seen = new Set();
  for (const r of v.slice(0, 65536 * SHAPE_PER_ROOM)) {
    if (!r || typeof r !== 'object') continue;
    const room = r.room, code = r.code, mod = String(r.mod || '').toLowerCase(), shape = String(r.shape || '');
    if (!Number.isInteger(room) || room < 0 || room > 65535 || !Number.isInteger(code) || !isShapeCode(code)) continue;
    if (!SHAPE_UUID_RE.test(mod) || !SHAPE_ID_RE.test(shape) || seen.has(room * 256 + code)) continue;
    seen.add(room * 256 + code);
    out.push({ room, code, mod, shape });
  }
  return out.length ? out : undefined;
}
// The shape a cell's (room, code) is: the table's row, else Enhanced Level Editor Features' default code; null when
// the code is no custom shape.
function shapeKeyAt(p, room, code) {
  if (!isShapeCode(code)) return null;
  for (const r of p.collision_shapes || []) if (r.room === room && r.code === code) return shapeKey(r.mod, r.shape);
  return shapeLegacyKey(code);
}
// ---------------------------------------------------------------- per-cell shapes (OpenHoD)
const CELL_SHAPE_CODE = 0x10;
const shapeCellsOn = () => typeof CAPS !== 'undefined' && !!CAPS.cell_shapes;
// The shape of cell i (its value v): its per-cell entry when v's code is 0x10 and it has one, else its room's row.
// Without i (a brush's or another level's values) only the room table answers.
function shapeKeyOfCell(p, v, i) {
  if ((v & 0xFF) === CELL_SHAPE_CODE && i !== undefined && i !== null && p.collision_shape_cells) {
    const k = p.collision_shape_cells[i];
    if (k) return k;
  }
  return shapeKeyAt(p, v >> 8, v & 0xFF);
}
const cellShapeLive = (p, i) => !!(p.collision_shape_cells && p.collision_shape_cells[i] && (p.hit[i] & 0xFF) === CELL_SHAPE_CODE);
function cellShapeDrop(p, i) { if (p.collision_shape_cells) delete p.collision_shape_cells[i]; }
function cellShapeSet(p, i, room, key) {
  if (!p.collision_shape_cells) p.collision_shape_cells = {};
  p.collision_shape_cells[i] = key;
  p.hit[i] = (room << 8) | CELL_SHAPE_CODE;
}
// Entries whose cell no longer holds 0x10 (painted over) go; none left: no field
function cellShapesPurge(p) {
  const m = p.collision_shape_cells;
  if (!m) return;
  for (const k of Object.keys(m)) if (!(+k < p.hit.length) || (p.hit[+k] & 0xFF) !== CELL_SHAPE_CODE || !m[k]) delete m[k];
  if (!Object.keys(m).length) delete p.collision_shape_cells;
}
function roomHasCellShapes(p, room) {
  const m = p.collision_shape_cells;
  if (!m) return false;
  for (const k of Object.keys(m)) { const v = p.hit[+k]; if (v !== undefined && (v >> 8) === room && (v & 0xFF) === CELL_SHAPE_CODE) return true; }
  return false;
}
// A full room's 0x10 row becomes per-cell shapes (its cells get entries, the row goes): 0x10 is the marker from now on
function shapeRoomToCells(p, room) {
  const rows = p.collision_shapes || [], r = rows.find((e) => e.room === room && e.code === CELL_SHAPE_CODE);
  if (!r) return;
  const key = shapeKey(r.mod, r.shape), v0 = (room << 8) | CELL_SHAPE_CODE;
  if (!p.collision_shape_cells) p.collision_shape_cells = {};
  for (let j = 0; j < p.hit.length; j++) if (p.hit[j] === v0) p.collision_shape_cells[j] = key;   // (stale entries there: overwritten)
  p.collision_shapes = rows.filter((e) => e !== r);
  if (!p.collision_shapes.length) delete p.collision_shapes;
}
// The level's entries for its file: [[index, mod, shape]] by index, or null
function cellShapesForSave(p) {
  const m = p && p.collision_shape_cells;
  if (!m) return null;
  const out = [];
  for (const k of Object.keys(m)) {
    const i = +k;
    if (Number.isInteger(i) && i >= 0 && i < p.hit.length && (p.hit[i] & 0xFF) === CELL_SHAPE_CODE && m[k]) { const [mod, shape] = shapeKeySplit(m[k]); out.push([i, mod, shape]); }
  }
  return out.length ? out.sort((a, b) => a[0] - b[0]) : null;
}
// A file's list, cleaned, as the in-memory map (n: the level's cells); undefined for none
function cellShapesClean(v, n) {
  if (!Array.isArray(v)) return undefined;
  const out = {};
  let any = false;
  for (const r of v.slice(0, n)) {
    if (!Array.isArray(r) || r.length !== 3) continue;
    const i = r[0], mod = String(r[1] || '').toLowerCase(), shape = String(r[2] || '');
    if (!Number.isInteger(i) || i < 0 || i >= n || !SHAPE_UUID_RE.test(mod) || !SHAPE_ID_RE.test(shape) || out[i]) continue;
    out[i] = shapeKey(mod, shape); any = true;
  }
  return any ? out : undefined;
}
// Which codes cells of a room use (bits by code): what the room's own cells hold (per-cell shapes take none)
function shapeRoomCodes(p, room) {
  const used = new Set(), m = p.collision_shape_cells;
  for (let i = 0; i < p.hit.length; i++) {
    const v = p.hit[i];
    if ((v >> 8) !== room || !isShapeCode(v & 0xFF)) continue;
    if ((v & 0xFF) === CELL_SHAPE_CODE && m && m[i]) continue;
    used.add(v & 0xFF);
  }
  return used;
}
// The code shape `key` has in `room`: the one it has there already, else a free one (its default code if free, else
// the first in SHAPE_ALLOC), recorded in the table. -1 when the room has 16 other shapes already.
function shapeAlloc(p, room, key) {
  const rows = p.collision_shapes || [];
  for (const r of rows) if (r.room === room && shapeKey(r.mod, r.shape) === key) return r.code;
  const d = shapeDef(key), [mod, shape] = shapeKeySplit(key);
  const pref = d ? d.default_code : (mod === SHAPE_ELEF ? +Object.keys(SHAPE_LEGACY_ID).find((c) => SHAPE_LEGACY_ID[c] === shape) || 0 : 0);
  const cellRoom = roomHasCellShapes(p, room);   // (0x10 is its per-cell marker: no room shape gets it)
  for (let pass = 0; pass < 2; pass++) {
    const used = shapeRoomCodes(p, room), taken = new Set(rows.filter((r) => r.room === room).map((r) => r.code));
    // (a legacy cell's code with no row means that default shape: the same shape may share it, no other)
    if (pref && used.has(pref) && !taken.has(pref) && shapeLegacyKey(pref) === key) return pref;
    const free = (c) => !used.has(c) && !taken.has(c) && !(cellRoom && c === CELL_SHAPE_CODE);
    let code = pref && free(pref) ? pref : 0;
    for (const c of SHAPE_ALLOC) if (!code && free(c)) code = c;
    if (code === CELL_SHAPE_CODE) cellShapesPurge(p);   // (no stale entry may come back on a cell of this row)
    if (code) {
      if (!p.collision_shapes) p.collision_shapes = [];
      p.collision_shapes.push({ room, code, mod, shape });
      return code;
    }
    // full: drop the room's rows no cell uses any more (painted over since), then try once more
    const before = rows.length;
    p.collision_shapes = rows.filter((r) => r.room !== room || used.has(r.code));
    if (p.collision_shapes.length === before) break;
    return shapeAlloc(p, room, key);
  }
  return -1;
}
// A plain code going into a room: a stray 0x10 or 0x17-0x1F (no shape: the game reads 0x1N as 0x0N) that the room
// gives to a shape becomes that plain 0x0N, so it never turns into the shape.
function shapePlainCode(p, room, code) {
  if (!isShapeCode(code)) return code;
  if (code === CELL_SHAPE_CODE && roomHasCellShapes(p, room)) return 0x00;   // (the room's per-cell marker)
  for (const r of p.collision_shapes || []) if (r.room === room && r.code === code) return code & 0x0F;
  return code;
}
// Put shape `key` into cell i in room `room`: the room's code for it, else (a full room, OpenHoD) a per-cell shape.
// false: the room is full (Wrex), and the cell is as it was.
function shapePut(p, i, room, key) {
  const code = shapeAlloc(p, room, key);
  if (code >= 0) { cellShapeDrop(p, i); p.hit[i] = (room << 8) | code; return true; }
  if (!shapeCellsOn()) return false;
  shapeRoomToCells(p, room);
  cellShapeSet(p, i, room, key);
  return true;
}
// Move cell i into another room, keeping its shape (its code is the new room's code for it). false: that room is full.
function shapeMoveCell(p, i, room) {
  const v = p.hit[i], key = shapeKeyOfCell(p, v, i);
  if (!key) { cellShapeDrop(p, i); p.hit[i] = (room << 8) | shapePlainCode(p, room, v & 0xFF); return true; }
  if ((v >> 8) === room) return true;
  return shapePut(p, i, room, key);
}
// Put shape `key` into cell i (its room stays). false: the room is full.
function shapeSetCell(p, i, key) {
  if (shapeKeyOfCell(p, p.hit[i], i) === key) return true;
  return shapePut(p, i, p.hit[i] >> 8, key);
}
// Give every cell a new room at once (Auto rooms: rooms[i] is cell i's new room). The table is made again from the
// cells' shapes. Returns the rooms that would get more than 16 shapes (then nothing changes), else [] (done). On an
// OpenHoD build such a room keeps its 15 most-used shapes as codes and the rest become per-cell shapes.
function shapesRenumberRooms(p, rooms) {
  const keys = new Array(p.hit.length), per = new Map();
  for (let i = 0; i < p.hit.length; i++) {
    const v = p.hit[i], k = isShapeCode(v & 0xFF) ? shapeKeyOfCell(p, v, i) : null;
    keys[i] = k;
    if (!k) continue;
    if (!per.has(rooms[i])) per.set(rooms[i], new Map());
    const m = per.get(rooms[i]);
    m.set(k, (m.get(k) || 0) + 1);
  }
  const over = [...per].filter(([, m]) => m.size > SHAPE_PER_ROOM).map(([r]) => r).sort((a, b) => a - b);
  if (over.length && !shapeCellsOn()) return over;
  const table = [], cellRooms = new Set(over), code = new Map();   // (room -> Map key -> code, 0: a per-cell shape)
  for (const [room, m] of per) {
    const cr = cellRooms.has(room), alloc = cr ? SHAPE_ALLOC.filter((c) => c !== CELL_SHAPE_CODE) : SHAPE_ALLOC;
    const ks = [...m.keys()].sort((a, b) => m.get(b) - m.get(a)), keep = ks.slice(0, alloc.length);   // (most-used first)
    const taken = new Set(), later = [], got = new Map();
    for (const k of keep) {   // (default codes first, then the lowest free code)
      const d = shapeDef(k), [mod, shape] = shapeKeySplit(k);
      const pref = d ? d.default_code : mod === SHAPE_ELEF ? +Object.keys(SHAPE_LEGACY_ID).find((c) => SHAPE_LEGACY_ID[c] === shape) || 0 : 0;
      if (pref && alloc.includes(pref) && !taken.has(pref)) { taken.add(pref); got.set(k, pref); } else later.push(k);
    }
    for (const k of later) { const c = alloc.find((x) => !taken.has(x)); taken.add(c); got.set(k, c); }
    for (const k of ks.slice(alloc.length)) got.set(k, 0);
    for (const [k, c] of got) if (c) { const [mod, shape] = shapeKeySplit(k); table.push({ room, code: c, mod, shape }); }
    code.set(room, got);
  }
  if (table.length) p.collision_shapes = table; else delete p.collision_shapes;
  const rowAt = new Set(table.map((r) => r.room * 256 + r.code)), cells = {};
  let anyCell = false;
  for (let i = 0; i < p.hit.length; i++) {
    const room = rooms[i], k = keys[i];
    if (k) {
      const c = code.get(room).get(k);
      if (c) p.hit[i] = (room << 8) | c; else { p.hit[i] = (room << 8) | CELL_SHAPE_CODE; cells[i] = k; anyCell = true; }
      continue;
    }
    let c = p.hit[i] & 0xFF;   // (a stray 0x1N: plain where the new room gives that code to a shape, 0x00 for its marker)
    if (isShapeCode(c) && (rowAt.has(room * 256 + c) || (c === CELL_SHAPE_CODE && cellRooms.has(room)))) c = c === CELL_SHAPE_CODE ? 0 : c & 0x0F;
    p.hit[i] = (room << 8) | c;
  }
  if (anyCell) p.collision_shape_cells = cells; else delete p.collision_shape_cells;
  return [];
}
// The table a save writes: a row for each (room, code) cells use. null when there is no custom shape, or when every
// shape is Enhanced Level Editor Features' at its default code (a level as before tables: no table, nothing changes).
function shapesForSave(p) { return shapeRowsDone(shapeRowsFrom(p, new Map(), 0, ((p && p.hit) || []).length)); }
// (in two parts, so a crash draft can go through a large level a piece at a time: the rows cells from..to-1 add, the table)
function shapeRowsFrom(p, rows, from, to) {
  const hit = p && p.hit, m = p && p.collision_shape_cells;
  for (let i = from; i < to; i++) {
    const v = hit[i], c = v & 0xFF;
    if (!isShapeCode(c) || (c === CELL_SHAPE_CODE && m && m[i])) continue;   // (a per-cell shape: cellShapesForSave)
    const k = (v >> 8) * 256 + c;
    if (rows.has(k)) continue;
    const key = shapeKeyAt(p, v >> 8, c);
    if (key) { const [mod, shape] = shapeKeySplit(key); rows.set(k, { room: v >> 8, code: c, mod, shape }); }
  }
  return rows;
}
function shapeRowsDone(rows) {
  const out = [...rows.entries()].sort((a, b) => a[0] - b[0]).map((e) => e[1]);
  if (out.every((r) => r.mod === SHAPE_ELEF && SHAPE_LEGACY_ID[r.code] === r.shape)) return null;
  return out;
}
// Cells holding a custom shape, by shape: Map key -> {n, rooms: Set}
function shapesUsed(p) {
  const out = new Map(), hit = (p && p.hit) || [];
  for (let i = 0; i < hit.length; i++) {
    const v = hit[i], key = isShapeCode(v & 0xFF) ? shapeKeyOfCell(p, v, i) : null;
    if (!key) continue;
    const e = out.get(key) || { n: 0, rooms: new Set() };
    e.n++; e.rooms.add(v >> 8); out.set(key, e);
  }
  return out;
}
// The game mods the level's shapes need: [{uuid, id, title, missing: [shape ids]}] (id '' for a mod not installed)
function shapeMods(p) {
  const out = new Map();
  for (const key of shapesUsed(p).keys()) {
    const [mod, shape] = shapeKeySplit(key), d = shapeDef(key);
    const e = out.get(mod) || { uuid: mod, id: d ? d.mod.id : '', title: d ? d.mod.title : '', on: d ? d.mod.on : false, missing: [], shapes: [] };
    if (d) { e.id = d.mod.id; e.title = d.mod.title; e.on = d.mod.on; e.shapes.push(shape); } else e.missing.push(shape);
    out.set(mod, e);
  }
  return [...out.values()];
}
// How the editor's own checks (level check, reach preview, floor and ceiling snapping) read a cell: a custom shape as
// the plain code they already know that is most like it. Enhanced Level Editor Features' six as their default codes
// (whatever code the room gave them); another solid shape as one of those blocks by where its body lies (top and
// bottom: 0x11, top only: 0x13, bottom only: 0x15), a platform as 0x21 (body from row 0) or 0x31, a hazard as 0x04,
// a hazard you stand on as 0x05; a shape whose mod is missing as empty. Plain cells as they are. Returns the low byte.
function shapeCheckCode(p, v, i) {
  const c = v & 0xFF;
  if (!isShapeCode(c)) return c;
  const key = shapeKeyOfCell(p, v, i);
  if (!key) return c;
  const d = shapeDef(key);
  if (!d) return 0;
  if (d.check === undefined) {
    const [mod, id] = shapeKeySplit(key), legacy = mod === SHAPE_ELEF ? SHAPE_LEGACY.find((e) => e[1] === id) : null;
    let top = false, bottom = false;
    for (let x = 0; x < 16; x++) { if (d.body[x]) top = true; if (d.body[15 * 16 + x]) bottom = true; }
    d.check = d.alias ? d.alias : legacy ? legacy[0] : d.kind === 'oneway-floor' ? (top && bottom ? 0x01 : top ? 0x21 : 0x31) :
      SHAPE_ONEWAY_FACE[d.kind] ? 0x00 : d.kind === 'hazard' ? 0x04 : d.kind === 'hazard-platform' ? 0x05 :
      d.kind === 'platform' ? (top ? 0x21 : 0x31) : top && bottom ? 0x11 : top ? 0x13 : 0x15;
  }
  return d.check;
}
const shapeCheckCell = (p, v, i) => (v & ~0xFF) | shapeCheckCode(p, v, i);
// Brush cells: the shape each one carries (null: a plain code). A brush from this or another level carries keys
// (b.shapes); one saved before shapes (or from tiles) has only codes: 0x11-0x16 are the default shapes.
function brushShapeKey(b, j) {
  if (b.shapes) return b.shapes[j] || null;
  return shapeLegacyKey(b.hit[j] & 0xFF);
}
function brushShapesOf(p, hit, idx) {   // keys for cells copied from level p (hit: their values; idx: their cell indices)
  let any = false;
  const out = Array.from(hit, (v, j) => { const k = isShapeCode(v & 0xFF) ? shapeKeyOfCell(p, v, idx ? idx[j] : undefined) : null; if (k) any = true; return k; });
  return any ? out : null;
}

// ---------------------------------------------------------------- drawing
// One shape cell at (X, Y): its body in its kind's colour, platform tops as a line, water on open pixels, hazards
// hatched; a shape whose mod is not installed as a red cell with a cross.
function drawShapeCell(ctx, key, X, Y, z) {
  const d = shapeDef(key);
  if (!d) {
    ctx.fillStyle = SHAPE_MISSING; ctx.fillRect(X, Y, 16, 16);
    ctx.strokeStyle = '#fff'; ctx.lineWidth = Math.max(1, 1.5 / (z || 1));
    ctx.beginPath(); ctx.moveTo(X + 3, Y + 3); ctx.lineTo(X + 13, Y + 13); ctx.moveTo(X + 13, Y + 3); ctx.lineTo(X + 3, Y + 13); ctx.stroke();
    return;
  }
  if (d.alias) {   // (player-only: the code it stands for, with a pink corner)
    if (typeof drawStockCell === 'function') drawStockCell(ctx, d.alias, X, Y);
    ctx.fillStyle = SHAPE_KINDS['player-only']; ctx.fillRect(X, Y, 4, 4);
    return;
  }
  if (d.pure) {   // (made by a cell_height function at the start: the kind's colour, faint, cross-hatched)
    ctx.fillStyle = SHAPE_KINDS[d.kind]; ctx.globalAlpha *= 0.35; ctx.fillRect(X, Y, 16, 16); ctx.globalAlpha /= 0.35;
    ctx.strokeStyle = SHAPE_KINDS[d.kind]; ctx.lineWidth = 1;
    ctx.save(); ctx.beginPath(); ctx.rect(X, Y, 16, 16); ctx.clip(); ctx.beginPath();
    for (let k = -16; k < 16; k += 4) { ctx.moveTo(X + k, Y + 16); ctx.lineTo(X + k + 16, Y); ctx.moveTo(X + k, Y); ctx.lineTo(X + k + 16, Y + 16); }
    ctx.stroke(); ctx.restore();
    return;
  }
  if (d.water) {
    ctx.fillStyle = '#5ec8ff';
    for (let y = 0; y < 16; y++) for (let x = 0; x < 16; x++) if (!d.body[y * 16 + x]) { let e = x; while (e < 16 && !d.body[y * 16 + e]) e++; ctx.fillRect(X + x, Y + y, e - x, 1); x = e; }
  }
  const col = SHAPE_KINDS[d.kind];
  const platform = d.kind === 'platform' || d.kind === 'hazard-platform';
  ctx.fillStyle = col;
  if (SHAPE_ONEWAY_FACE[d.kind]) {   // (one-way: the body faint, its blocking face solid)
    ctx.globalAlpha *= 0.3;
    for (const [x, y, w, h] of d.rects) ctx.fillRect(X + x, Y + y, w, h);
    ctx.globalAlpha /= 0.3;
    for (const [x, y, w, h] of shapeFaceBars(d)) ctx.fillRect(X + x, Y + y, w, h);
    return;
  }
  if (platform) ctx.globalAlpha *= 0.45;
  for (const [x, y, w, h] of d.rects) ctx.fillRect(X + x, Y + y, w, h);
  if (platform) {
    ctx.globalAlpha /= 0.45;
    for (const [x, y, w] of d.tops) ctx.fillRect(X + x, Y + y, w, 2);
  }
  if (d.kind === 'hazard' || d.kind === 'hazard-platform') {
    ctx.strokeStyle = d.water ? '#1a6fd0' : '#103010'; ctx.lineWidth = 1;   // (water + hazard, OpenHoD only: blue hatching)
    ctx.save(); ctx.beginPath();
    for (const [x, y, w, h] of d.rects) ctx.rect(X + x, Y + y, w, h);
    ctx.clip(); ctx.beginPath();
    for (let k = -16; k < 16; k += 4) { ctx.moveTo(X + k, Y + 16); ctx.lineTo(X + k + 16, Y); }
    ctx.stroke(); ctx.restore();
  }
}
// The picker's swatch: the shape in a 14 px square
function shapeSwatch(key) {
  const d = shapeDef(key);
  if (!d) return `<svg class="sw" viewBox="0 0 16 16" width="14" height="14"><rect width="16" height="16" fill="${SHAPE_MISSING}"/></svg>`;
  const col = SHAPE_KINDS[d.kind], plat = d.kind === 'platform' || d.kind === 'hazard-platform';
  if (d.alias) return `<svg class="sw" viewBox="0 0 16 16" width="14" height="14"><rect y="8" width="16" height="8" fill="#888"/><rect width="5" height="5" fill="${col}"/></svg>`;
  if (d.pure) return `<svg class="sw" viewBox="0 0 16 16" width="14" height="14"><rect width="16" height="16" fill="${col}" opacity=".35"/>` +
    `<path d="M0 16L16 0M0 8L8 0M8 16L16 8M0 0L16 16M0 8L8 16M8 0L16 8" stroke="${col}" stroke-width="1.2"/></svg>`;
  if (SHAPE_ONEWAY_FACE[d.kind]) return `<svg class="sw" viewBox="0 0 16 16" width="14" height="14">` +
    d.rects.map(([x, y, w, h]) => `<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${col}" opacity=".3"/>`).join('') +
    shapeFaceBars(d).map(([x, y, w, h]) => `<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${col}"/>`).join('') + '</svg>';
  return `<svg class="sw" viewBox="0 0 16 16" width="14" height="14">` +
    (d.water ? '<rect width="16" height="16" fill="#5ec8ff"/>' : '') +
    d.rects.map(([x, y, w, h]) => `<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${col}"${plat ? ' opacity=".45"' : ''}/>`).join('') +
    (plat ? d.tops.map(([x, y, w]) => `<rect x="${x}" y="${y}" width="${w}" height="2" fill="${col}"/>`).join('') : '') +
    (d.water && d.kind === 'hazard' ? '<path d="M0 16L16 0M0 8L8 0M8 16L16 8" stroke="#1a6fd0" stroke-width="1.2"/>' : '') +
    '<rect x=".75" y=".75" width="14.5" height="14.5" fill="none" stroke="#fff" stroke-opacity=".35" stroke-width="1.5"/></svg>';
}
