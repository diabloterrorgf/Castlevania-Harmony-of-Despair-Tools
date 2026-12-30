// HoD Map Editor — browser UI. Talks to tools/editor/server.py.
//
// Level model (same as tools/hodlib/build_package.py):
//   fg, bg : Uint32Array per 16 px cell, 0 = empty, else (tileset+1) << 24 | (bg atlas ? 0x800000 : 0) | tile
//   hit    : Uint32Array per cell, room << 8 | collision (room 1-65535: levels past 255 rooms reuse game ids at export, hodlib/roomids.py)
//   normal / hard : placements in the game's units (enemy/player X in half pixels; spawner X and gimmicks in pixels)
'use strict';

const CELL = 16, SCREEN_W = 16, SCREEN_H = 12, ATLAS_COLS = 64, CHUNK = 32;
// The game's camera shows 1920×1080 level pixels centred on the players and stays inside the level (measured in game).
// In a level narrower or shorter than that it cannot: it lands on one edge or the other depending on which side of the
// view's middle the players are, so where they stand about 960 px from the left / 540 px from the top the picture
// jumps between both edges every frame. CAMERA_BAND is how close to that line counts.
const VIEW_W = 1920, VIEW_H = 1080, CAMERA_BAND = 24;
// So a level is never smaller than the view (tested in game: 120×68 stays still, 119×67 already jumps).
const MIN_W = Math.ceil(VIEW_W / CELL), MIN_H = Math.ceil(VIEW_H / CELL);   // 120 × 68 cells
const WRAP_CELLS = 409;   // online positions wrap at 6553.6 px (u16 tenths): a level up to 409 cells (6544 px) stays under it (validate)
// The player's HUD (portrait, HP and MP bars) covers the top-left of the picture: about 360×120 of the game's 1280×720
// frame, so 540×180 level pixels at the view's 1.5 scale (measured on grabbed frames). Where the camera rests against the
// level's top-left corner, that corner of the level is always under it; the shipped stages keep it empty.
const HUD_W = 544, HUD_H = 192;   // (rounded up to whole cells: 34 × 12)
const $ = (id) => document.getElementById(id);

// Slopes (collision codes with bits 0xC0), read off every slope cell's neighbours in the shipped stages (base and DLC):
//   0x40        a slope over 1 cell (45°)
//   0x80 / 0xA0 a slope over 2 cells: 0x8_ is the cell where its line is in the top half, 0xA_ the bottom half
//   0xC0 … 0xF0 a slope over 4 cells: top quarter … bottom quarter (only a few cells, in base stages 00_01, 00_02, 00_05)
//   + 0x02 ceiling (solid above the line; otherwise floor, solid below), + 0x04 the line rises to the right (otherwise
//   it falls to the right), + 0x08 the open part is water. All slope codes are odd.
// So a floor going down to the right over 2 cells is 0x81 then 0xA1 (left to right); going up, 0xA5 then 0x85.
function slopeShape(c) {
  if (!(c & 0xC0) || !(c & 1)) return null;
  const n = (c & 0xC0) === 0x40 ? 1 : (c & 0xC0) === 0x80 ? 2 : 4;
  if ((n === 1 && (c & 0x30)) || (n === 2 && (c & 0x10))) return null;   // (0x51, 0x91…: codes no stage uses)
  const i = n === 1 ? 0 : n === 2 ? (c >> 5) & 1 : (c >> 4) & 3;   // (piece, from the top)
  const rise = !!(c & 4), a = CELL * i / n, b = CELL * (i + 1) / n;
  return { n, rise, ceil: !!(c & 2), water: !!(c & 8), col: rise ? n - 1 - i : i,   // (col: cell of the slope, from the left)
           yl: rise ? b : a, yr: rise ? a : b };   // (the line's height at the cell's left and right edge, px)
}
const slopeGlyph = (s) => (s.ceil ? (s.rise ? '◤' : '◥') : (s.rise ? '◢' : '◣'));
function slopeName(c) {
  const s = slopeShape(c);
  const part = s.n === 1 ? '45°' : s.n === 2 ? `2 cells · ${s.col ? 'right' : 'left'}` : `4 cells · ${s.col + 1} of 4`;
  return `${s.ceil ? 'Ceiling' : 'Floor'} ${slopeGlyph(s)} ${part}${s.water ? ' · water' : ''}`;
}
function slopeHelp(c) {
  const s = slopeShape(c), deg = { 1: 45, 2: 27, 4: 14 }[s.n];
  return `${s.ceil ? 'Ceiling' : 'Floor'} slope going ${s.rise ? 'up' : 'down'} to the right, ${deg}°` +
    (s.n > 1 ? `, over ${s.n} cells: this is cell ${s.col + 1} of ${s.n} from the left (left to right: ` +
      [...Array(s.n).keys()].map((k) => '0x' + hex(c & 0x0F | (s.n === 2 ? 0x80 | (s.rise ? s.n - 1 - k : k) << 5 : 0xC0 | (s.rise ? s.n - 1 - k : k) << 4))).join(', ') + ')' : '') +
    (s.water ? '; its open part is water' : '') +
    (s.ceil ? '' : '. With nothing solid under it, it is one-way, like stairs: you jump up through it from below and walk under it');
}
function slopeEdges(s, X, Y) {   // the solid part of a slope cell at (X, Y), as polygon points
  return s.ceil ? [[X, Y], [X + CELL, Y], [X + CELL, Y + s.yr], [X, Y + s.yl]]
                : [[X, Y + s.yl], [X + CELL, Y + s.yr], [X + CELL, Y + CELL], [X, Y + CELL]];
}
function slopeOpen(s, X, Y) {   // ... and its open part
  return s.ceil ? [[X, Y + s.yl], [X + CELL, Y + s.yr], [X + CELL, Y + CELL], [X, Y + CELL]]
                : [[X, Y], [X + CELL, Y], [X + CELL, Y + s.yr], [X, Y + s.yl]];
}
const SLOPE = [];
for (let c = 0; c < 256; c++) SLOPE[c] = slopeShape(c);

// Collision values (low byte of a hit2 cell): [value, name, colour, group]. All are seen in the shipped stages except
// the water slopes 0x8B/0xAB, listed so every 2-cell water slope has both cells, the 4-cell water floor slopes
// (C9..CD) and the last group (all of them tried in game, 2026-11-15).
// What the bits do, read in the game's code (sub_823C31D8 reads a cell; floor probe 823C2D80, ceiling 823C29C8, walls
// 823C2468/823C2720, water 823C2340, player hazard 8244BB88): 0x01 floor, 0x02 ceiling and walls, 0x08 water (a whole
// non-slope cell; water cells never hurt), 0x04 hazard on a non-slope (piece (c >> 4) & 3 of 0 or 1); on a non-slope
// without 0x04, 0x20 makes the cell its top half and 0x30 its bottom half (0x21: a platform with its top at the cell's
// top, caught in the top 8 px only, so you jump up through it; 0x31 the same 8 px lower). 0x25/0x35: 0x04 cancels the
// half, so they are full-cell ledges like 0x01 (and some enemy code treats them as hazards: 8255AC80, 82375510).
// The last group: codes no stage uses that the code treats in a way of their own. All of them were tried in game
// (2026-11-15, Dojutsu, by walking and jumping a player into each and reading its position every frame), and the names
// and help (the 5th field, shown as the row's tooltip) say what happened. The 0x23/0x2B top halves are odd: you stand
// on top, but you walk through them from the side (the player's wall probes miss a top half) and they stop your head
// like a full cell. 0x05 hurts only when the body goes into it, so standing on it is safe; 0x07 is solid, so the body
// never gets in and it never hurts. Inside 0x29, 0x09 and 0x2B you are in water (you walk at water speed, 45 px/s, as in
// 0x08; dry: about 90), inside 0x39 at 60; standing on 0x3B or on a water slope you are not. A player who stops inside a
// stack of top halves (3 tall) is stuck. The 4-cell water floor slopes and 0x8B/0xAB were tried too: they work like the
// plain ones (the 4-cell water ceilings were not, so they are not listed and the slope line doesn't use them).
const UNUSED_GROUP = "Not used by the game's stages (tried in game)";
// Extended collision (docs/research/COLLISION_SHAPES.md): codes 0x11-0x16, which no stage uses (on a plain cell the
// game reads 0x10 without 0x20 as nothing), are half and quarter blocks when the Enhanced Level Editor Features game mod runs
// (the HoD proxy's own floor, wall and ceiling checks). A level offers them only with its setting on (collision_ext),
// and such a level needs that game mod. [code, name, solid part: x0, y0, x1, y1 in px of the 16 px cell]
const EXT_GROUP = 'Extended collision (half and quarter blocks)';
const TL_MIN = 3, TL_MAX = 99, TL_DEFAULT = 30, TL_SHORT = 10;   // (Custom time limit, minutes: hodlib/stagetime.py)
const EXT_SHAPES = [
  [0x11, 'Half block, left', 0, 0, 8, 16], [0x12, 'Half block, right', 8, 0, 16, 16],
  [0x13, 'Quarter block, top left', 0, 0, 8, 8], [0x14, 'Quarter block, top right', 8, 0, 16, 8],
  [0x15, 'Quarter block, bottom left', 0, 8, 8, 16], [0x16, 'Quarter block, bottom right', 8, 8, 16, 16],
];
const EXT_CODE = new Set(EXT_SHAPES.map((e) => e[0]));
const isExt = (c) => EXT_CODE.has(c & 0xFF);
const COLL_TOP_HALF = 'Tried in game: you stand on top of it, but you walk straight through it from the side, and it stops your head like a full block. A player who stops inside a stack of them (3 tall) is stuck: they can\'t walk or jump out';
const COLL_BOTTOM_HALF = 'Tried in game: you stand on it, 8 px below the cell\'s top; it is a wall you have to jump onto, and a ceiling';
const COLL_IN_WATER = 'Inside it you are in water (you move as slowly as in 0x08)';
const COLLISION = [
  [0x00, 'Empty', null],
  [0x03, 'Solid', '#e04040'],
  [0x04, 'Hazard (spikes)', '#40e040'],
  [0x08, 'Water (swim)', '#5ec8ff'],   // players and mermen swim in it; its look comes from the tiles (work/re: IsWaterAt)
  [0x01, 'Ledge 0x01 (stand on top)', '#ffffff'],   // (players stand on it: tested in game; the stages use it for walkways and ledges)
  [0x21, 'Platform (jump through, top half)', '#3a8bff'],
  [0x25, 'Ledge 0x25 (stand on top)', '#40e0e0'],
  [0x31, 'Platform (jump through, bottom half)', '#2fb0d0'],
  [0x35, 'Ledge 0x35 (stand on top)', '#e040e0'],
  ...[[0x41, '#ff8a20'], [0x45, '#a0ff80'], [0x43, '#ffb060'], [0x47, '#80ffc0']].map(([v, c]) => [v, slopeName(v), c, 'Slopes over 1 cell (45°)']),
  ...[[0x81, '#d07a30'], [0xA1, '#b06a20'], [0xA5, '#80c060'], [0x85, '#90d070'],
      [0x83, '#d09a50'], [0xA3, '#b08a40'], [0xA7, '#60c090'], [0x87, '#70d0a0']].map(([v, c]) => [v, slopeName(v), c, 'Slopes over 2 cells (left cell first)']),
  ...[0xC1, 0xD1, 0xE1, 0xF1, 0xF5, 0xE5, 0xD5, 0xC5, 0xC3, 0xD3, 0xE3, 0xF3, 0xF7, 0xE7, 0xD7, 0xC7]
    .map((v) => [v, slopeName(v), ['#c07028', '#a86020', '#905018', '#784010', '#609838', '#78b048', '#90c058', '#a8d068'][((v >> 4) & 3) + (v & 4 ? 4 : 0)], 'Slopes over 4 cells (left cell first)']),
  ...[0x49, 0x4D, 0x4B, 0x4F, 0x89, 0xA9, 0xAD, 0x8D, 0x8B, 0xAB, 0xAF, 0x8F, 0xC9, 0xD9, 0xE9, 0xF9, 0xFD, 0xED, 0xDD, 0xCD]
    .map((v) => [v, slopeName(v), null, 'Slopes with water in the open part']),
  ...[[0x23, 'Half block, top (you walk through it)', '#c83838', COLL_TOP_HALF],
      [0x33, 'Half block, bottom', '#a82c2c', COLL_BOTTOM_HALF],
      [0x2B, 'Half block, top · water (you walk through it)', '#c83838', `${COLL_TOP_HALF}. ${COLL_IN_WATER}`],
      [0x3B, 'Half block, bottom · water', '#a82c2c', `${COLL_BOTTOM_HALF}. Standing on it, you are not in its water`],
      [0x29, 'Platform (jump through, top half) · water', '#3a8bff', `Works like 0x21 in game: you jump up through it and land on top. ${COLL_IN_WATER}`],
      [0x39, 'Platform (jump through, bottom half) · water', '#2fb0d0', 'Works like 0x31 in game: you jump up through it and land 8 px below the cell\'s top'],
      [0x09, 'Ledge 0x09 · water', '#ffffff', `Works like 0x01 in game: you stand on top and jump up through it. ${COLL_IN_WATER}`],
      [0x05, 'Hazard, safe on top', '#b0e040', 'Tried in game: standing or walking on it never hurts; going into it does (walking into its side, even one in the air, or jumping up into it)'],
      [0x07, 'Solid 0x07 (never hurts)', '#e0a040', 'Tried in game: a solid block like 0x03; its hazard bit never hurts']]
    .map(([v, n, c, h]) => [v, n, c, UNUSED_GROUP, h]),
  ...EXT_SHAPES.map(([v, n]) => [v, n, '#e05a40', EXT_GROUP, `${n}: solid on its part of the cell (you stand on it, it is a wall and a ceiling there). ` +
    'Turn Extended collision on in Level settings (in a game other than OpenHoD it also needs the game mod Enhanced Level Editor Features)']),
];
// Help shown in a row's tooltip (the 5th field of a COLLISION entry).
const COLL_HELP = Object.fromEntries(COLLISION.filter((e) => e[4]).map((e) => [e[0], e[4]]));
// How a non-slope cell is drawn when it is not one full cell of its colour: the rows (px) of its solid or floor part
// (part: it has a floor or ceiling bit), and whether the rest is water. null: one full cell, as before.
function collBox(c) {
  const ext = EXT_SHAPES.find((e) => e[0] === c);
  if (ext) return { x0: ext[2], y0: ext[3], x1: ext[4], y1: ext[5], water: false, part: true };
  if (SLOPE[c] || (c & 0xC0)) return null;
  const water = !!(c & 8) && c !== 0x08, b = c & ~8, part = !!(b & 3);
  let y0 = 0, y1 = CELL;
  if ((b & 0x20) && !(b & 4)) [y0, y1] = b & 0x10 ? [CELL / 2, CELL] : [0, CELL / 2];
  else if (water && part && !(b & 2)) y1 = CELL / 4;   // (a floor-only ledge in water: a strip on top, so the water shows)
  if (!part && !water) return null;   // (0x20, 0x30…: no floor or ceiling bit, drawn as before)
  if (part && y0 === 0 && y1 === CELL) return null;   // (a full solid cell: water inside it doesn't show, 0x0B)
  return { x0: 0, x1: CELL, y0, y1, water, part };
}
const COLL_BOX = Array.from({ length: 256 }, (_, c) => collBox(c));   // (worked out once: the map draws many cells)
function fillCollCell(ctx, c, X, Y) {   // one non-slope collision cell, colour already set
  const k = COLL_BOX[c];
  if (!k) { ctx.fillRect(X, Y, CELL, CELL); return; }
  if (k.part) ctx.fillRect(X + k.x0, Y + k.y0, k.x1 - k.x0, k.y1 - k.y0);
  if (!k.water) return;
  const col = ctx.fillStyle;   // (water only outside the part, so the part keeps its own colour at any opacity)
  ctx.fillStyle = COLL_COLOR[0x08];
  if (!k.part) ctx.fillRect(X, Y, CELL, CELL);
  else { if (k.y0 > 0) ctx.fillRect(X, Y, CELL, k.y0); if (k.y1 < CELL) ctx.fillRect(X, Y + k.y1, CELL, CELL - k.y1); }
  ctx.fillStyle = col;
}
// Where feet go on a floor cell, below its top (px): 8 on the bottom-half floors (0x31, 0x33, 0x39, 0x3B), else 0.
const floorDrop = (c) => (COLL_BOX[c] && COLL_BOX[c].part ? COLL_BOX[c].y0 : 0);
const COLL_COLOR = {};
for (const e of COLLISION) COLL_COLOR[e[0]] = e[2] || (SLOPE[e[0]] && COLL_COLOR[e[0] & ~8]) || e[2];
for (let c = 0; c < 256; c++) if (SLOPE[c] && !COLL_COLOR[c]) COLL_COLOR[c] = COLL_COLOR[c & ~8] || COLL_COLOR[0x40 | (c & 7)];
// Names players give the collision types (double-click one in the list); kept in this browser only.
let collNames = {};
try { collNames = JSON.parse(localStorage.getItem('hod-coll-names') || '{}'); } catch (e) { collNames = {}; }
if (!collNames || typeof collNames !== 'object' || Array.isArray(collNames)) collNames = {};   // (a damaged store)
const COLL_DEFAULT = Object.fromEntries(COLLISION.map((e) => [e[0], e[1]]));
// The rarely used groups start folded (click a group's heading); which groups are open is kept in this browser.
const COLL_FOLDS = new Set(['Slopes over 4 cells (left cell first)', 'Slopes with water in the open part', UNUSED_GROUP]);
// A row's tooltip: its help, a slope's shape, the built-in name when renamed.
const collTip = (v, custom) => (COLL_HELP[v] ? hostWords(COLL_HELP[v]) + '. ' : '') + (SLOPE[v] ? slopeHelp(v) + '. ' : '') +
  (custom ? `Built-in name: ${COLL_DEFAULT[v]}. ` : '') + 'Double-click to rename';
let collOpen = [];
try { collOpen = JSON.parse(localStorage.getItem('hod-coll-open') || '[]'); } catch (e) { collOpen = []; }
if (!Array.isArray(collOpen)) collOpen = [];   // (a damaged store)
collOpen = new Set(collOpen.filter((g) => COLL_FOLDS.has(g)));
function collName(v) {
  const own = collNames[v];
  return typeof own === 'string' && own.trim() ? own : COLL_DEFAULT[v] || (SLOPE[v] ? slopeName(v) : `Collision 0x${hex(v)}`);
}

const S = {
  index: null, project: null, mode: 'normal', tool: 'stamp', lastPaint: 'stamp',
  zoom: 1, ox: 0, oy: 0, sel: null, linkFrom: null,
  collValue: 0x03, roomValue: 1, brush: null, pick: null,
  atlases: {}, chunks: new Map(), far: null, undo: [], redo: [], histLast: null, dirty: false,
  src: { key: null, meta: null, fg: null, bg: null, hit: null, img: null, zoom: 0.25, ox: 0, oy: 0, sel: null },
};

// ---------------------------------------------------------------- utilities
function status(msg, isError) {
  msg = hostWords(msg);
  const el = $('status');
  el.textContent = msg;
  el.title = msg;
  el.classList.toggle('err', !!isError);
}
async function api(path, opts) {
  opts = opts || {};
  if (opts.body) opts.headers = Object.assign({ 'Content-Type': 'application/json' }, opts.headers || {});
  // A GET that never reached the server (a connection refused or dropped for a moment, e.g. while the PC is busy) is
  // tried twice more: at start-up one such failure left the editor dead ("Startup failed: Failed to fetch").
  const get = !opts.method || String(opts.method).toUpperCase() === 'GET';
  let r;
  for (let k = 0; ; k++) {
    try { r = await fetch(path, opts); break; }
    catch (e) {
      if (!get || k >= 2 || e.name === 'AbortError') throw e;
      await new Promise((res) => setTimeout(res, 400 * (k + 1)));
    }
  }
  const j = await r.json().catch(() => ({ error: 'HTTP ' + r.status }));
  if (j.error) msRuntime.saw(j.message || j.error);
  if (!r.ok || j.error) throw Object.assign(new Error(j.message || j.error || 'HTTP ' + r.status), { code: j.error });
  return j;
}
function b64FromTyped(arr) {
  const u8 = new Uint8Array(arr.buffer, arr.byteOffset, arr.byteLength);
  let s = '';
  for (let i = 0; i < u8.length; i += 0x8000) s += String.fromCharCode.apply(null, u8.subarray(i, i + 0x8000));
  return btoa(s);
}
// The collision layer on disk: u16 cells (room << 8 | code) while every room number is 255 or less, else u32 "hit32"
// (a level with a higher room number is level format 12; the export gives the game its 1-255 ids, hodlib/roomids.py).
function hitIsWide(hit) { if (!hit) return false; for (let i = 0; i < hit.length; i++) if (hit[i] > 0xFFFF) return true; return false; }
function hitToSave(hit, out) {
  delete out.hit; delete out.hit32;
  if (hitIsWide(hit)) out.hit32 = b64FromTyped(hit); else out.hit = b64FromTyped(Uint16Array.from(hit));
  return out;
}
function hitFromSave(json, n) {
  if (json.hit32) return typedFromB64(json.hit32, Uint32Array, n);
  const v = typedFromB64(json.hit, Uint16Array, n);
  return v instanceof Uint32Array ? v : Uint32Array.from(v);
}
function typedFromB64(b64, Type, n) {
  if (!b64) return new Type(n);
  if (ArrayBuffer.isView(b64)) return b64;   // a new project already holds typed arrays
  const s = atob(b64), u8 = new Uint8Array(s.length);
  for (let i = 0; i < s.length; i++) u8[i] = s.charCodeAt(i);
  return new Type(u8.buffer);
}
function loadImage(url) {
  return new Promise((res, rej) => { const im = new Image(); im.onload = () => res(im); im.onerror = rej; im.src = url; });
}
function clone(o) { return JSON.parse(JSON.stringify(o)); }
function hex(n, w = 2) { return n.toString(16).toUpperCase().padStart(w, '0'); }
function pkgName(n) {
  if (!n) return 'Base game';
  return ((S.index.package_names || {})[String(n)] || S.index.packages_used[String(n)] || ('pkg ' + n)).replace(/\.pkg$/, '').replace(/_/g, ' ');
}
function place() { return S.project[S.mode]; }
// The Survival layer (hodlib/survivalarena.py, docs/research/SURVIVAL_STAGES.md 3-4): a level's optional placements
// "survival" and "survival_hard", built as the package's survival_set.dat and survival_set_hard.dat. With them the
// installed chapter can be chosen in the game's Survival mode (docs/research/SURVIVAL_CHAPTERS.md). Edited like a difficulty:
// pick Survival or Survival (Hard) next to Normal/Hard. Every list of a level's placements counts them (placeModes).
const SURVIVAL_MODES = ['survival', 'survival_hard'], PLACE_MODES = ['normal', 'hard', ...SURVIVAL_MODES];
const SURVIVAL_STARTS = 6;   // (the lobby takes 6 players; the game's own files place 6)
const OFFICIAL_SURVIVAL_SIZE = [270, 152];   // (Chapter 1's map, which the game's own Survival placements are made for)
const isSurvivalMode = (m) => SURVIVAL_MODES.includes(m);
function placeModes(p) { return PLACE_MODES.filter((m) => p && p[m] && typeof p[m] === 'object'); }
function modeWord(m) { return { normal: 'Normal', hard: 'Hard', survival: 'Survival', survival_hard: 'Survival (Hard)' }[m] || m; }
function modeTag(m) { return m === 'normal' ? '' : m === 'hard' ? ' (hard)' : ` (${modeWord(m)})`; }
function pairMode(m) { return { normal: 'hard', hard: 'normal', survival: 'survival_hard', survival_hard: 'survival' }[m] || 'normal'; }
function depthOf(name) { return name.length - name.replace(/^\++/, '').length; }
function baseName(name) { return name.replace(/^\++/, ''); }

// ---------------------------------------------------------------- tilesets
async function ensureAtlas(key, reload = false) {
  if (S.atlases[key] && !reload) return S.atlases[key];
  const a = { fg: null, bg: null, ready: false };
  S.atlases[key] = a;
  try {
    if (key.startsWith('custom:')) {
      // A custom tileset has a single atlas used for whichever layer its tiles are painted on.
      a.fg = a.bg = await loadImage(`/tilesets/${key.slice(7)}/tiles.png?v=${Date.now()}`);
    } else {
      [a.fg, a.bg] = await Promise.all([loadImage(`/library/${key}/tiles_fg.png`), loadImage(`/library/${key}/tiles_bg.png`)]);
    }
  } catch (e) {
    if (S.atlases[key] === a) { a.failed = Date.now(); a.ready = false; }   // retried by drawTile after a pause
    throw e;
  }
  a.ready = true;
  S.chunks.clear();
  draw();
  return a;
}
function tilesetIndex(key) {
  let i = S.project.tilesets.indexOf(key);
  if (i < 0) { S.project.tilesets.push(key); i = S.project.tilesets.length - 1; ensureAtlas(key).catch(() => {}); }
  return i;
}
// The tileset's pictures, or null while they load (a missing one is asked for; a failed one again after a pause).
function readyAtlas(key) {
  const a = S.atlases[key];
  if (!a) { if (key) ensureAtlas(key).catch(() => {}); return null; }
  if (a.failed) { if (Date.now() - a.failed > 10000) { a.failed = 0; ensureAtlas(key, true).catch(() => {}); } return null; }
  return a.ready ? a : null;
}
function drawTile(ctx, v, dx, dy, size, tilesets) {
  if (!v) return;
  const ts = (v >>> 24) - 1, isBg = (v & 0x800000) !== 0, tile = v & 0x7FFFFF;
  const a = readyAtlas((tilesets || S.project.tilesets)[ts]);
  if (!a) return;
  const im = isBg ? a.bg : a.fg;
  ctx.drawImage(im, (tile % ATLAS_COLS) * CELL, Math.floor(tile / ATLAS_COLS) * CELL, CELL, CELL, dx, dy, size, size);
}

// ---------------------------------------------------------------- project
function newProject(o) {
  const n = o.width * o.height;
  const floorY = (o.height - 2) * CELL;
  const players = [];
  for (let i = 0; i < 6; i++) players.push([(48 + 16 * i) * 2, floorY - 1]);
  const pl = { players, player_floats: '', spawners: [], enemies: [], gimmicks: [] };
  return {
    name: o.name, title: o.title,   // (no package, chapter or stage: the mod loader numbers a level when installing it)
    spawner_x: 'px',
    width: o.width, height: o.height, tilesets: [],
    fg: new Uint32Array(n), bg: new Uint32Array(n), hit: new Uint32Array(n),
    far: 'stage00_00', far_image: '', bgm: 'BGM_1_1', bgm_boss: 'BGM_1_B1', area: 0, flag34: 0, boss_room: 0,
    normal: pl, hard: clone(pl), id: newId(), uuid: uuidV4(), created_with: madeWith(), format: 2,   // (3 once it has custom enemies, 4 with spawners, 5 with clones and the like: levelFormatOf)
  };
}
// base-36 text of n random characters from the OS CSPRNG (crypto.getRandomValues; never Math.random)
function randB36(n) {
  const b = crypto.getRandomValues(new Uint8Array(n)); let s = '';
  for (const x of b) s += (x % 36).toString(36);   // (the modulo bias is irrelevant for a local id)
  return s;
}
function newId() { return Date.now().toString(36) + randB36(8); }
// ---- identity (docs/research/UUID_IDENTITY_DESIGN.md; the same rules as hodlib/identity.py). A level's uuid says what it
// is, on every PC: the key code goes by. Its name and title are display text; its id stays for its installs here.
const NS_HOD = 'e3aba805-1edb-410a-894d-fca76d81b2ad';   // (fixed for ever: identity.NS_HOD)
// A UUID as identity.parse accepts it (36 chars with hyphens, optional braces, RFC 4122 variant, version 1-8):
// its canonical text (lower case), or '' when it isn't one.
function uuidOf(v) {
  if (typeof v !== 'string') return '';
  let t = v.trim();
  if (t.startsWith('{') && t.endsWith('}')) t = t.slice(1, -1);
  t = t.toLowerCase();
  return /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/.test(t) ? t : '';
}
function uuidHex(b) { const h = [...b].map((x) => x.toString(16).padStart(2, '0')).join(''); return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20, 32)}`; }
function uuidV4() {   // a new thing, or a copy (identity.mint)
  const b = crypto.getRandomValues(new Uint8Array(16));
  b[6] = (b[6] & 0x0f) | 0x40; b[8] = (b[8] & 0x3f) | 0x80;
  return uuidHex(b);
}
function sha1(bytes) {   // (SHA-1 for UUIDv5 only, synchronous: crypto.subtle is async and missing outside secure pages)
  const ml = bytes.length, n = (((ml + 8) >> 6) + 1) << 6, m = new Uint8Array(n), dv = new DataView(m.buffer), w = new Uint32Array(80);
  m.set(bytes); m[ml] = 0x80;
  dv.setUint32(n - 8, Math.floor(ml / 0x20000000)); dv.setUint32(n - 4, (ml * 8) >>> 0);
  const h = [0x67452301, 0xEFCDAB89, 0x98BADCFE, 0x10325476, 0xC3D2E1F0];
  for (let o = 0; o < n; o += 64) {
    for (let i = 0; i < 16; i++) w[i] = dv.getUint32(o + i * 4);
    for (let i = 16; i < 80; i++) { const x = w[i - 3] ^ w[i - 8] ^ w[i - 14] ^ w[i - 16]; w[i] = (x << 1) | (x >>> 31); }
    let [a, b, c, d, e] = h;
    for (let i = 0; i < 80; i++) {
      const f = i < 20 ? (b & c) | (~b & d) : i < 40 || i >= 60 ? b ^ c ^ d : (b & c) | (b & d) | (c & d);
      const k = i < 20 ? 0x5A827999 : i < 40 ? 0x6ED9EBA1 : i < 60 ? 0x8F1BBCDC : 0xCA62C1D6;
      const t = (((a << 5) | (a >>> 27)) + f + e + k + w[i]) >>> 0;
      e = d; d = c; c = ((b << 30) | (b >>> 2)) >>> 0; b = a; a = t;
    }
    h[0] = (h[0] + a) >>> 0; h[1] = (h[1] + b) >>> 0; h[2] = (h[2] + c) >>> 0; h[3] = (h[3] + d) >>> 0; h[4] = (h[4] + e) >>> 0;
  }
  const out = new Uint8Array(20), ov = new DataView(out.buffer);
  h.forEach((v, i) => ov.setUint32(i * 4, v));
  return out;
}
function uuidV5(parent, name) {   // name-based, under a parent uuid (identity._v5 with "/"-joined parts)
  const ns = (uuidOf(parent) || NS_HOD).replace(/-/g, ''), nb = new TextEncoder().encode(name);
  const buf = new Uint8Array(16 + nb.length);
  for (let i = 0; i < 16; i++) buf[i] = parseInt(ns.substr(i * 2, 2), 16);
  buf.set(nb, 16);
  const b = sha1(buf).slice(0, 16);
  b[6] = (b[6] & 0x0f) | 0x50; b[8] = (b[8] & 0x3f) | 0x80;
  return uuidHex(b);
}
// A custom enemy's uuid: v5(level uuid, "enemy/<local id>") (identity.migrate_level_enemy). Always this, worked out
// again at each open and save: a copy of the level (new uuid) gives its enemies new ones, and an older editor that
// drops the key on save (it rebuilds custom enemies from the keys it knows) loses nothing.
// The exception: one its author called the same as an enemy of another level ("same_as": {uuid, name}) has that one's.
const ceUuidOf = (levelUuid, id) => uuidV5(levelUuid, 'enemy/' + id);
const ceSameAs = (c) => refOf(c && c.same_as);   // (identity.same_as)
const ceUuid = (levelUuid, c) => (ceSameAs(c) || { uuid: ceUuidOf(levelUuid, c.id) }).uuid;   // (identity.level_enemy_uuid)
// {uuid, name} reference (identity.ref / read_ref): the reference cleaned, or null.
function refOf(v, max = 80) { const u = v && typeof v === 'object' ? uuidOf(v.uuid) : ''; return u ? { uuid: u, name: String(typeof v.name === 'string' ? v.name : '').slice(0, max) } : null; }
// Fill in what the level's identity keys need (open, save): its uuid, each custom enemy's, a library link's uuid (from
// the library on this PC, matched by its id once), and a game mod enemy's {mod, enemy} references (from the mod's
// listing here; the base "mod:<mod id>/<enemy>" stays beside them for older editors).
function identityFill(p) {
  p.uuid = uuidOf(p.uuid) || uuidV4();
  const bases = new Map(((S.index && S.index.custom_enemy_bases) || []).map((b) => [b.name, b]));
  for (const c of p.custom_enemies || []) {
    const was = uuidOf(c.uuid);
    c.uuid = ceUuid(p.uuid, c);
    if (was && was !== c.uuid) scriptUuid(p, was, c.uuid);   // (a copy of the level: its script means the copy's enemy)
    if (c.library && !c.library.uuid && CE.lib) {
      const e = (CE.lib.enemies || []).find((x) => x.id === c.library.id && !x.error && uuidOf(x.uuid));
      if (e) Object.assign(c.library, { uuid: uuidOf(e.uuid), name: String(e.name || '').slice(0, 80) });
    }
    const b = ceIsMod(c.base) && bases.get(c.base);
    if (b && uuidOf(b.mod_uuid) && uuidOf(b.enemy_uuid)) {
      c.mod = { uuid: uuidOf(b.mod_uuid), name: String(b.mod_title || b.mod || '').slice(0, 80) };
      c.enemy = { uuid: uuidOf(b.enemy_uuid), name: String(b.title || c.base).slice(0, 80) };
    }
  }
}
// Which editor wrote a level: {tool, version}; a saved level also says its format (hodlib/version.py LEVEL_FORMAT).
// (p: the level being saved; saved_with.spawner_x says its spawners are in doubt no more: see levelCompatNotes)
function madeWith(p) {
  const m = { tool: 'HoD Level Editor', version: (S.index && S.index.version) || '' };
  if (p && p.spawner_x === 'px') m.spawner_x = 'px';
  return m;
}
function levelFormat() { return (S.index && S.index.level_format) || 9; }
const hasSpawners = (p) => PLACE_MODES.some((m) => (((p || {})[m] || {}).spawners || []).length);
// Custom enemies an editor from before them would change on save (0.0.4-ALPHA keeps plain variants only): a clone (its
// own module, AI and look), one from the enemy library, or one made from a base-game enemy (a base without a DLL_
// name: hodlib/customenemies.py BASE_GAME). Keep in step with hodlib/sharepack.py's _new_enemy_kinds.
const ceNewKinds = (p) => ((p || {}).custom_enemies || []).some((c) => c && (c.clone || c.library || (typeof c.base === 'string' && !/^DLL_/.test(c.base))));
// Custom enemies 0.1.1-ALPHA's editor would strip on save (it keeps ai and art on clones only and never keeps gravity):
// one made from a base-game enemy with an AI or colours of its own, one with a gravity, or one made from scratch
// (base "own"). Keep in step with hodlib/sharepack.py's _newer_enemy_kinds.
const ceNewerKinds = (p) => ((p || {}).custom_enemies || []).some((c) => c && (c.base === 'own' || (c.gravity !== undefined && c.gravity !== null && c.gravity !== 1) ||
  (typeof c.base === 'string' && !/^DLL_/.test(c.base) && !!(c.ai || c.art))));
// The format a level is saved as: 6 with the kinds above, 5 when it has such custom enemies, 4 when it has spawners (older editors read their
// x as pixels × 2), 3 when it has other custom enemies (older editors would drop them), else 2.
// A custom enemy made from scratch (base "own"): format 7 too, since 0.2.0-ALPHA's editor (format 6) drops it on load.
// Keep in step with hodlib/sharepack.py's _own_enemies.
const ceOwnUsed = (p) => ((p || {}).custom_enemies || []).some((c) => c && c.base === 'own');
// Cells with a custom collision shape (Extended collision's half and quarter blocks, or any mod's shape: shapes.js)
function extCells(p) { let n = 0; for (const e of shapesUsed(p).values()) n += e.n; return n; }
// 9: a level with a shape table (a shape other than Enhanced Level Editor Features' six at their default codes)
// 10: an enemy placement linked to a patrol path ("path" on the enemy, "paths" on its layer: an older editor drops both)
// Tiles or a parallax background from the player's own ROMs (format 11, sharepack._rom_used)
const romUsed = (p) => !!(p && (p.far_rom || (p.tilesets || []).some((k) => k.startsWith('custom:') &&
  (S.customTilesets || []).some((c) => c.name === k.slice(7) && c.rom))));
// 16: an enemy with a module of its own that names no guest address (made for OpenHoD): an older editor drops it on load.
// Keep in step with hodlib/sharepack.py's _addressless_enemies.
const ceAddressless = (p) => ((p || {}).custom_enemies || []).some((c) => [c && c.clone, c && c.base === 'own' && c.own].some((m) => m && typeof m === 'object' && (m.image_base === undefined || m.image_base === null)));
// 17: an enemy made from scratch with its whole description and script ("own": {"def"}: hodlib/scriptenemies.py): an older
// editor would drop them on save. Keep in step with hodlib/sharepack.py's _level_format.
const ceScripted = (p) => ((p || {}).custom_enemies || []).some((c) => c && c.base === 'own' && c.own && c.own.def && typeof c.own.def === 'object');
// 18: an enemy that is the same as another level's ("same_as"): an older editor would drop that on save. Keep in step with
// hodlib/sharepack.py's _same_enemies.
const ceSameUsed = (p) => ((p || {}).custom_enemies || []).some((c) => ceSameAs(c));
// (things to pick up, throw and break, hodlib/things.py used: the level's setting, or an enemy that is one)
const ceThing = (c) => !!(c && c.own && (c.own.thing === true || (c.own.def && c.own.def.own && c.own.def.own.object)));
const thingsUsed = (p) => p.pick_up_things === true || ((p || {}).custom_enemies || []).some(ceThing);
function levelFormatOf(p) { return p.missing_pieces ? 23 : thingsUsed(p) ? 22 : nextChapterOf(p) ? 20 : p.skeletons_go_on === true ? 19 : ceSameUsed(p) ? 18 : ceScripted(p) ? 17 : ceAddressless(p) ? 16 : bossRoomsOf(p).length ? 15 : levelScriptOf(p).trim() ? 14 : cellShapesForSave(p) ? 13 : hitIsWide(p.hit) ? 12 : romUsed(p) ? 11 : ptUsed(p) ? 10 : shapesForSave(p) ? 9 : extCells(p) ? 8 : ownWallsUsed(p) || ceOwnUsed(p) ? 7 : ceNewerKinds(p) ? 6 : ceNewKinds(p) ? 5 : hasSpawners(p) ? 4 : (p.custom_enemies && p.custom_enemies.length) ? 3 : 2; }
// What a save writes: this editor's own number for what the level holds, or a newer editor's number (it keeps what it
// did not understand).
function savedFormat(p) { return (p.format | 0) > levelFormat() ? p.format | 0 : levelFormatOf(p); }
function serializeProject(asDraft = false, rows = null) {   // (rows: the shape rows found already, for a level without its three layers)
  const p = S.project;
  identityFill(p);
  const out = Object.assign({}, p);
  if (!rows) hitToSave(p.hit, Object.assign(out, { fg: b64FromTyped(p.fg), bg: b64FromTyped(p.bg) }));
  else for (const k of ['fg', 'bg', 'hit', 'hit32']) delete out[k];
  if (!out.far_image) delete out.far_image;
  if (!out.far_rom) delete out.far_rom;
  // (the shape table: one row per (room, code) cells use; none for a level without shapes or with only the six
  // default ones, which then saves as before)
  const cs = rows ? shapeRowsDone(rows) : shapesForSave(p);
  if (cs) out.collision_shapes = cs; else delete out.collision_shapes;
  const cc = cellShapesForSave(p);   // (OpenHoD's per-cell shapes, more than 16 in a room: [[index, mod, shape]])
  if (cc) out.collision_shape_cells = cc; else delete out.collision_shape_cells;
  // (a level from a newer editor keeps its higher format number: this editor kept what it did not understand)
  out.format = asDraft ? (p.format | 0) || 1 : savedFormat(p);   // (a draft is not a save)
  // (spawner_x 'px': spawner x in plain pixels as the game reads it, and nothing in doubt: see levelCompatNotes; a level
  // with the older-editor spawner note keeps it until the player presses "Spawners checked")
  out.saved_with = madeWith(out);
  // (the object memory it needs from the Bigger sound and object memory game mod: its chapter says so; worked out anew
  // at each save, so a level that no longer needs it drops the field)
  const om = levelObjectMib(p);
  if (om) out.object_memory_mib = om; else delete out.object_memory_mib;
  return out;
}
// What changed for a level saved by an older editor, or a warning for one from a newer editor. [{sev, msg}], shown
// when it opens and in the level check. Keep in step with LEVEL_FORMAT's notes in hodlib/version.py.
function levelCompatNotes(json) {
  const out = [], fmt = json.format | 0 || 1, by = json.saved_with && json.saved_with.version ? ` (saved with version ${json.saved_with.version})` : '';
  if (fmt > levelFormat()) {
    out.push({ sev: 'warn', msg: `This level comes from a newer level editor${by}: it opens, but whatever that version added may not show here. ` +
                                 'Update the tools before changing it, or save a copy.' });
    return out;
  }
  // Earlier editors showed a spawner's area at half its x (they took x1/x2 for pixels × 2, like an enemy's x). The
  // file values were never changed, so spawners copied from the game's stages were right all along; areas drawn or
  // moved with such an editor were saved at twice the x they were shown at, and the game put them there.
  // The mark (spawner_x 'px') means nothing is in doubt: a level opened without this note, or one whose spawners the
  // player marked as checked. A save puts it in saved_with too; editors from 0.0.3-ALPHA on rewrite saved_with whole
  // (but keep the top-level key they do not know), so a level such an editor saved since loses it. (0.0.1 and 0.0.2
  // copied saved_with as it was: a level edited there after this editor keeps the mark; a rare case left as it is.)
  // A level never saved (a new one, a stage copy) has only the top-level mark.
  const spawners = PLACE_MODES.reduce((n, m) => n + (((json[m] || {}).spawners || []).length), 0);
  const trusted = json.saved_with ? json.saved_with.spawner_x === 'px' : json.spawner_x === 'px';
  if (!trusted && spawners) {
    out.push({ sev: 'warn', spawnerX: true, msg: `Spawner areas are now shown where the game puts them (earlier editors drew them at half their x, too far ` +
                                 `left). A level copied whole from a game stage kept its spawners where the game has them, unless it was later resized ` +
                                 `at its left edge (also with the middle anchor). A spawner you drew, moved, duplicated or pasted with an earlier editor (also from Copy from stage to ` +
                                 `another place) was saved at another x than it showed, mostly at twice its x: it now shows where the game has been ` +
                                 `spawning its enemies. Check the spawners (${spawners} in this level, Normal and Hard), move those that are off, ` +
                                 `then press “Spawners checked” here.` });
  }
  if (fmt < 2) {
    if (json.package !== undefined || json.chapter !== undefined) {
      out.push({ sev: 'info', msg: 'Made with 0.0.1-ALPHA: its own package and chapter numbers are not used any more; the Mod Loader gives it free numbers when you install it.' });
    }
    const chests = [];
    for (const mode of PLACE_MODES) for (const g of (json[mode] && json[mode].gimmicks) || []) {
      if (String(g.name).replace(/^\++/, '') === 'treasureBox' && String(g.params || '').length > 32) chests.push(`${GY(g.x)},${GY(g.y)}${modeTag(mode)}`);
    }
    if (chests.length) {
      out.push({ sev: 'warn', msg: `Chest loot: each item's number is its chance out of 1000, as the game reads it (earlier versions showed it as a share of the total). ` +
                                   `Check the loot of ${chests.length} chest${chests.length > 1 ? 's' : ''}: ${chests.slice(0, 6).join('; ')}${chests.length > 6 ? '…' : ''}.` });
    }
    const renamed = new Set();
    for (const mode of PLACE_MODES) for (const g of (json[mode] && json[mode].gimmicks) || []) {
      const n = String(fullName(g)).replace(/^\++/, '');
      if (['switch', 'ceilingEgypt', 'ceilingGuillotine', 'ceilingPocky', 'firePillar', 'light', 'warpFrame', 'cellController', 'searchSwitch', 'balance',
           'ironMaiden', 'eraseWall', 'attackBreakWall', 'footSwitch', 'footBreakFloor', 'chandelier', 'cloud'].includes(n)) renamed.add(n);
    }
    if (renamed.size) {
      out.push({ sev: 'info', msg: `Some gimmick settings now have the names the game's code gives them (${[...renamed].join(', ')}): ` +
                                   'the values in this level are unchanged and work as before.' });
    }
  }
  return out;
}
// A level file comes from disk, a share pack or a .hodchapter: give every field the editor shows the type it should
// have (a crafted file could otherwise put markup into the page), and leave out objects with impossible names.
// It never cuts a list to what the game takes (B-le-open-cuts-level: saving then lost the rest): capNotes, in the level
// check, says what is too many.
// Returns how many objects were left out.
const OBJ_NAME_RE = /^(\+{0,8}[A-Za-z0-9_.\-]{1,40}|@[A-Za-z0-9]{1,12})$/;   // (@id: one of the level's custom enemies)
// Caps that depend on the game build (tools/hodlib/toolcaps.py; /api/index "caps"): the Wrex / proxy numbers until the
// server says the game is an OpenHoD build, whose caps are higher (T-recomp-fork-limit-tool-caps).
const CAPS = { music_zones: 64, chest_pools: 100, chest_pool_items: 100, patrol_paths: 64, patrol_links: 512, own_wall_pictures: 32,
  path_points: 32, gate_id: 255, all_path_links: 4096, boss_rooms: 256, level_side: 512, level_cells: 512 * 512 };
// (the server's null: the game has no such limit)
const setCaps = (caps) => { for (const [k, v] of Object.entries(caps || {})) CAPS[k] = v === null ? Infinity : v; };
// (level pools: items in one, pools in a level; see "chest pools"; the music zones' cap is CAPS.music_zones)
// The game the level is built for (/api/index "target"), named in every message about one of its limits.
const targetGame = () => (S.index && S.index.target && S.index.target.name) || 'this game';
// Whether Enhanced Level Editor Features is part of the game the tools are set to (hodlib/builtinmods.py): then no level
// "needs the game mod", and the texts leave it out. elefNeed(text): the text, '' there.
const elefBuiltIn = () => !!((((S.index || {}).game_mods || {})['collision-shapes']) || {}).built_in;
const elefNeed = (text) => (elefBuiltIn() ? '' : text);
const onOpenHoD = () => !!(S.index && S.index.target && S.index.target.openhod);
hostIsOpenHoD = onOpenHoD;   // (hostwords.js)
// An enemy made from scratch's own projectiles' names for the level (as hodlib/enemylib._own_entry and
// hodlib/scratch/ownkind.clean: 1-8 different names, SHOT_NAME_RE; the library's {name, ...} or the level's names),
// or null for none or damaged ones (the server refuses those: the level then keeps none).
function ceOwnShots(sh) {
  if (!Array.isArray(sh) || !sh.length || sh.length > 8) return null;
  const names = sh.map((s) => (s && typeof s === 'object' ? s.name : s));
  if (!names.every((n) => typeof n === 'string' && /^[a-z0-9][a-z0-9 ]{0,14}$/.test(n)) || new Set(names).size !== names.length) return null;
  return names;
}
function sanitizeProject(json) {
  const int = (v, d = 0) => (Number.isFinite(+v) ? Math.trunc(+v) : d) | 0;
  const uint = (v) => (Number.isFinite(+v) ? Math.trunc(+v) : 0) >>> 0;   // (enemy flags use all 32 bits)
  const hex = (v) => String(v == null ? '' : v).replace(/[^0-9a-fA-F]/g, '');
  let dropped = 0;
  json.width = Math.max(1, Math.min(4096, int(json.width, 1)));
  json.height = Math.max(1, Math.min(4096, int(json.height, 1)));
  for (const k of ['area', 'boss_room', 'flag34']) if (json[k] !== undefined) json[k] = int(json[k]);
  for (const k of ['name', 'title', 'bgm', 'bgm_boss', 'far', 'far_fit', 'far_image', 'id']) if (json[k] != null && typeof json[k] !== 'string') json[k] = String(json[k]);
  json.format = Math.max(0, Math.min(999, int(json.format, 1)));   // (no format: a level from before it was written, 1)
  // Identity: uuid canonical (a damaged one: openProject gives it a new one and says so); forked_from a reference;
  // same_level_as the level uuids the player called the same level as this file (D3; older ones hold file names), short strings.
  if (json.uuid !== undefined && !uuidOf(json.uuid)) { json._uuid_damaged = true; delete json.uuid; }
  else if (json.uuid !== undefined) json.uuid = uuidOf(json.uuid);
  const ff = refOf(json.forked_from); if (ff) json.forked_from = ff; else delete json.forked_from;
  if (json.music_zones !== undefined) {   // (music zones: tools/hodlib/musiczones.py clean_zones; a bad one is left out)
    const raw = Array.isArray(json.music_zones) ? json.music_zones : [];
    const zs = raw.filter((z) => z && typeof z === 'object' && ['x', 'y', 'w', 'h'].every((k) => Number.isInteger(z[k])) &&
      z.x >= 0 && z.y >= 0 && z.w > 0 && z.h > 0 && z.x + z.w <= 0x10000 && z.y + z.h <= 0x10000 &&   // (musiczones.MAX_PX)
      typeof z.cue === 'string' && /^[A-Za-z0-9_]{1,31}$/.test(z.cue)).map((z) => ({ x: z.x, y: z.y, w: z.w, h: z.h, cue: z.cue }));
    dropped += raw.length - zs.length;
    if (zs.length) json.music_zones = zs; else delete json.music_zones;
  }
  if (Array.isArray(json.same_level_as)) json.same_level_as = [...new Set(json.same_level_as.filter((n) => typeof n === 'string' && n).map((n) => n.slice(0, 64).toLowerCase()))].slice(0, 16);
  else delete json.same_level_as;
  if (json.collision_ext !== true) delete json.collision_ext;   // (Extended collision: on, or not there)
  if (json.oneway_stairs !== true || !json.collision_ext) delete json.oneway_stairs;   // (drawn with the Stairs option: needs the game mod)
  const cs = shapesClean(json.collision_shapes);   // (custom collision shapes: shapes.js)
  if (cs) json.collision_shapes = cs; else delete json.collision_shapes;
  const cc = cellShapesClean(json.collision_shape_cells, (json.width | 0) * (json.height | 0));   // (per-cell shapes: in memory {index: key})
  if (cc) json.collision_shape_cells = cc; else delete json.collision_shape_cells;
  if (!(Number.isInteger(json.object_memory_mib) && json.object_memory_mib > 0)) delete json.object_memory_mib;   // (worked out again at each save)
  // (Custom time limit: on, or not there; the minutes kept as a whole number, the level check says when out of range)
  if (json.custom_time_limit !== true) delete json.custom_time_limit;
  if (nextChapterOf(json)) json.next_chapter = nextChapterOf(json); else delete json.next_chapter;   // (hodlib/nextchapter.py: {uuid, name}, or not there)
  if (json.skeletons_go_on !== true) delete json.skeletons_go_on;   // (hodlib/skeletons.py: on, or not there)
  if (json.pick_up_things !== true) delete json.pick_up_things;   // (hodlib/things.py: the same)
  if (json.boss_rooms !== undefined) {   // (boss rooms: tools/hodlib/bossrooms.py clean_entries; a bad one is left out)
    const br = cleanBossRooms(json.boss_rooms);
    if (br.length) json.boss_rooms = br; else delete json.boss_rooms;
  }
  delete json.boss_rooms_game;   // (worked out by the install)
  if (typeof json.level_script !== 'string' || !json.level_script.trim()) delete json.level_script;   // (OpenHoD level script: text, or not there)
  if (json.time_limit_minutes !== undefined) json.time_limit_minutes = Math.max(0, Math.min(999, int(json.time_limit_minutes, TL_DEFAULT)));
  for (const k of ['created_with', 'saved_with']) {   // {tool, version}: short strings, or gone
    const s = json[k];
    if (s && typeof s === 'object') {
      json[k] = { tool: String(s.tool || '').slice(0, 40), version: String(s.version || '').slice(0, 24) };
      if (s.spawner_x === 'px') json[k].spawner_x = 'px';
    }
    else delete json[k];
  }
  json.tilesets = (Array.isArray(json.tilesets) ? json.tilesets : [])
    .map((k) => (typeof k === 'string' && /^(stage\w{1,16}|custom:[\w.\- ]{1,64})$/.test(k) ? k : 'invalid'));
  const named = (o) => (o && typeof o === 'object' && typeof o.name === 'string' && OBJ_NAME_RE.test(o.name)) || (dropped++, false);
  const hexes = (o, ks) => { for (const k of ks) if (o[k] !== undefined) o[k] = hex(o[k]); return o; };
  if (!json.normal || typeof json.normal !== 'object') json.normal = { players: [], enemies: [], spawners: [], gimmicks: [] };
  if (json.hard !== undefined && (!json.hard || typeof json.hard !== 'object')) delete json.hard;   // (then a copy of Normal)
  for (const m of SURVIVAL_MODES) if (json[m] !== undefined && (!json[m] || typeof json[m] !== 'object')) delete json[m];
  if (!json.survival) delete json.survival_hard;   // (a Survival (Hard) alone is no layer: openProject fills in the pair)
  for (const mode of PLACE_MODES) {
    const m = json[mode];
    if (!m || typeof m !== 'object') continue;
    const arr = (k) => (Array.isArray(m[k]) ? m[k] : []);
    m.players = arr('players').filter(Array.isArray).map((pp) => [int(pp[0]), int(pp[1])]);
    m.enemies = arr('enemies').filter(named).map((o) => hexes(Object.assign(o, { x: int(o.x), y: int(o.y), flags: uint(o.flags) }), ['params']));
    m.spawners = arr('spawners').filter(named).map((o) => hexes(Object.assign(o, { x1: int(o.x1), y1: int(o.y1), x2: int(o.x2), y2: int(o.y2) }), ['params', 'tail']));
    m.gimmicks = arr('gimmicks').filter(named).map((o) => hexes(Object.assign(o, { x: int(o.x), y: int(o.y), flags: uint(o.flags) }), ['params', 'mid']));
    ptClean(m);   // (patrol paths and the enemies' links to them)
  }
  // Custom enemies and their colours (hodlib/customenemies.py checks them again when building).
  const ceSeen = new Set();
  // Bases: a DLC enemy (DLL_…) or a base-game one (zombi, armc02…), as the server lists them (custom_enemy_bases);
  // before the list is here, the names hodlib/customenemies.check_project can accept (its BASES and BASE_GAME).
  const ceBases = new Set(((S.index && S.index.custom_enemy_bases) || []).map((b) => b.name));
  // (a clone or an enemy made from scratch without an image_base: made for OpenHoD, customenemies.clone_base)
  const ceNoBase = (m) => m.image_base === undefined || m.image_base === null;
  // (made from scratch: base "own" with its game name and guest address, hodlib/scratch/ownkind.py; its build is in the
  // module store)
  const ceOwnOk = (c) => c.base === 'own' && c.own && typeof c.own === 'object' && /^DLL_[A-Za-z0-9]{5}$/.test(String(c.own.name)) && (ceNoBase(c.own) || /^0x[0-9A-Fa-f]{1,8}$/.test(String(c.own.image_base)));
  const ceBaseOk = (b) => typeof b === 'string' && b !== 'own' && (/^DLL_\w{1,16}$/.test(b) || (ceBases.size ? ceBases.has(b) : /^[A-Za-z0-9_]{1,6}$/.test(b)));
  json.custom_enemies = (Array.isArray(json.custom_enemies) ? json.custom_enemies : []).filter((c) => c && typeof c === 'object' &&
    typeof c.id === 'string' && /^[A-Za-z0-9]{1,12}$/.test(c.id) && !ceSeen.has(c.id.toLowerCase()) && ceSeen.add(c.id.toLowerCase()) && (ceBaseOk(c.base) || ceOwnOk(c)))
    .map((c) => {
      // (a game mod enemy without a name of its own, or named with its base id: the mod's title for it)
      const o = { id: c.id, base: c.base, name: String((ceIsMod(c.base) && (!c.name || c.name === c.base) ? enemyName(c.base) : c.name) || c.base).slice(0, 40), desc: String(c.desc || '').slice(0, 120), bestiary: c.bestiary !== false };
      for (const k of ['hp', 'attack', 'defense', 'defense2', 'points', 'common', 'rare', 'soul', 'soul_chance', 'common_chance', 'rare_chance']) {
        if (c[k] !== undefined && c[k] !== null && Number.isFinite(+c[k]) && +c[k] >= 0) o[k] = Math.trunc(+c[k]);
      }
      if (Array.isArray(c.resist) && c.resist.length === 11) o.resist = c.resist.map((v) => Math.max(-100, Math.min(100, int(v))));   // (else the base's)
      if (typeof c.portrait === 'string' && /^[A-Za-z0-9_\- .]{1,64}\.(png|jpg|jpeg)$/i.test(c.portrait)) o.portrait = c.portrait;
      const same = ceSameAs(c); if (same) o.same_as = same;   // (the same enemy as another level's)
      if (c.can_grab === 'yes' || c.can_grab === 'no') o.can_grab = c.can_grab;   // (the Enemy Maker's "Can be grabbed"; no key: the default)
      // its own gravity (the Enemy Maker's; hodlib/customenemies.clean_gravity checks it again: a module or a base-game one only)
      if (typeof c.gravity === 'number' && Number.isFinite(c.gravity) && c.gravity >= 0.25 && c.gravity <= 3 && c.gravity !== 1) o.gravity = Math.round(c.gravity * 100) / 100;
      // From the enemy library (the Enemy Maker); a clone has a module of its own and its own look.
      if (c.library && typeof c.library === 'object' && /^[a-z0-9]{1,16}$/.test(String(c.library.id))) {
        o.library = { id: String(c.library.id), version: int(c.library.version) };
        const lr = refOf(c.library); if (lr) Object.assign(o.library, lr);   // (its uuid: what code matches it by)
      }
      if (ceIsMod(c.base)) {   // (a game mod enemy by uuid: {mod, enemy} references; the base stays for older editors)
        const mr = refOf(c.mod), er = refOf(c.enemy);
        if (mr && er) { o.mod = mr; o.enemy = er; }
      }
      // its own sounds (clones, base-game copies, made from scratch: hodlib/enemysounds.clean_sounds checks them again)
      if (Array.isArray(c.sounds) && c.sounds.length && c.sounds.length <= 16) {
        // (2026-12-05: an enemy made from scratch may have {name, rom}: a sound of the player's ROM, ownrom.py)
        const romSnd = (x) => c.own && x.rom && typeof x.rom === 'object' && !Array.isArray(x.rom) && typeof x.rom.format === 'string' &&
          JSON.stringify(x.rom).length <= 2048;
        const sn = c.sounds.filter((x) => x && typeof x === 'object' && /^[A-Za-z0-9_][A-Za-z0-9_ \-]{0,23}$/.test(String(x.name)) &&
          (romSnd(x) || /^[A-Za-z0-9_\-]{1,60}\.wav$/.test(String(x.file))))
          .map((x) => Object.assign(romSnd(x) ? { name: String(x.name), rom: JSON.parse(JSON.stringify(x.rom)) } : { name: String(x.name), file: String(x.file) },
            x.heard === 'everywhere' ? { heard: 'everywhere' } : {}));   // (no key: it fades with the distance)
        if (sn.length === c.sounds.length) o.sounds = sn;
      }
      const ib = c.clone && typeof c.clone === 'object' && Number.isInteger(c.clone.image_base) && c.clone.image_base > 0 && c.clone.image_base <= 0xFFFFFFFF
        ? '0x' + c.clone.image_base.toString(16).toUpperCase().padStart(8, '0') : String(c.clone && c.clone.image_base);   // (the server takes a number too)
      if (ceOwnOk(c)) {   // made from scratch: its name and address; its AI only "only my AI" (aicomp checks it when building)
        o.own = { name: String(c.own.name) };
        if (!ceNoBase(c.own)) o.own.image_base = String(c.own.image_base);
        const sh = ceOwnShots(c.own.shots);   // (its own projectiles' names: hodlib/scratch/ownkind.clean checks them again)
        if (sh) o.own.shots = sh;
        if (c.own.thing === true) o.own.thing = true;   // (a thing to pick up, throw and break: hodlib/things.py)
        if (c.own.boss === true) o.own.boss = true;   // (a boss: built into its module; ownkind.stage checks the build)
        // (the whole enemy as data and script, from a file: kept as it is, hodlib/scriptenemies.clean checks it when building)
        if (c.own.def && typeof c.own.def === 'object' && !Array.isArray(c.own.def)) o.own.def = JSON.parse(JSON.stringify(c.own.def));
        delete o.gravity;
        if (c.ai && typeof c.ai === 'object' && c.ai.mode === 'replace') {
          try { const t = JSON.stringify(c.ai); if (t.length < 200000) o.ai = JSON.parse(t); } catch (e) { /* dropped */ }
        }
      } else if (c.clone &&typeof c.clone === 'object' && /^DLL_[A-Za-z0-9]{5}$/.test(String(c.clone.name)) && (String(c.clone.name).slice(4).match(/[A-Za-z]/g) || []).length >= 3 && !['dll_fcaxe', 'dll_fcbat', 'dll_fcskl'].includes(String(c.clone.name).toLowerCase()) && (ceNoBase(c.clone) || /^0x[0-9A-Fa-f]{1,8}$/.test(ib))) {
        o.clone = { name: String(c.clone.name) };
        if (!ceNoBase(c.clone)) o.clone.image_base = ib;
        if (typeof c.clone.boss === 'boolean') o.clone.boss = c.clone.boss;   // (the stage's boss or not, unlike its base)
        const a = cleanEnemyArt(c.art);
        if (a) o.art = a;
        // its AI (made in the Enemy Maker; hodlib/enemyai.check checks it when building): plain data, size-limited
        if (c.ai && typeof c.ai === 'object' && ['extend', 'replace'].includes(c.ai.mode)) {
          // (the limit fits what hodlib/enemyai.check keeps: the active form and the kept ones)
          try { const t = JSON.stringify(c.ai); if (t.length < 200000) o.ai = JSON.parse(t); } catch (e) { /* dropped */ }
        }
      } else if (!/^DLL_/.test(c.base)) {   // a base-game enemy from the Enemy Maker: its AI and colours (run by the HoD proxy)
        const a = cleanEnemyArt(c.art);
        if (a) o.art = a;
        if (typeof c.boss === 'boolean' && !ceIsMod(c.base)) o.boss = c.boss;   // (the stage's boss or not, unlike its base: the proxy's "poke")
        if (c.base === 'fafni' && c.floor_break === false) o.floor_break = false;   // (Gergoth's fall done from the start)
        if (c.ai && typeof c.ai === 'object' && ['extend', 'replace'].includes(c.ai.mode)) {
          try { const t = JSON.stringify(c.ai); if (t.length < 200000) o.ai = JSON.parse(t); } catch (e) { /* dropped */ }
        }
      }
      return o;
    });
  if (!json.custom_enemies.length) delete json.custom_enemies;
  // Level pools (item lists chests are linked to: see "chest pools") and the links; a link to no pool goes.
  const cpSeen = new Set();
  json.chest_pools = (Array.isArray(json.chest_pools) ? json.chest_pools : []).filter((c) => c && typeof c === 'object' &&
    typeof c.id === 'string' && /^[A-Za-z0-9]{1,12}$/.test(c.id) && !cpSeen.has(c.id) && cpSeen.add(c.id))
    .map((c) => ({ id: c.id, name: String(c.name || c.id).slice(0, 40), items: (Array.isArray(c.items) ? c.items : []).map(uint) }));
  cpSeen.clear(); for (const c of json.chest_pools) cpSeen.add(c.id);
  for (const mode of PLACE_MODES) {
    for (const g of (json[mode] && json[mode].gimmicks) || []) {
      if (g.pool !== undefined && !(typeof g.pool === 'string' && cpSeen.has(g.pool) && baseName(g.name) === 'treasureBox')) delete g.pool;
    }
  }
  for (const mode of PLACE_MODES) {
    for (const g of (json[mode] && json[mode].gimmicks) || []) {
      const lp = g.pool && json.chest_pools.find((c) => c.id === g.pool);
      if (lp && cpWords(g, lp) !== String(g.params || '').toLowerCase()) delete g.pool;   // (its own items win; they reach the game)
    }
  }
  if (!json.chest_pools.length) delete json.chest_pools;
  // The level's own wall pictures (hodlib/ownwalls.py checks them again when building): file names and paintings.
  if (json.own_walls && typeof json.own_walls === 'object') {
    const ow = {};
    for (const kind of ['ewall', 'bwall']) {
      ow[kind] = (Array.isArray(json.own_walls[kind]) ? json.own_walls[kind] : []).map((e) => {
        if (!e || typeof e !== 'object' || typeof e.image !== 'string' || !/^[A-Za-z0-9_\- .]{1,64}\.(png|jpg|jpeg)$/i.test(e.image)) return {};
        const out = { image: e.image }, c = e.cells;
        if (e.stages && typeof e.stages === 'object' && !Array.isArray(e.stages)) {   // (the maker's stages, while it waits for its tiles: ownwalls.py)
          const st = Object.entries(e.stages).filter(([k, v]) => /^stage\d\d_\d\d$/.test(k) && /^[0-9a-f]{64}$/.test(v)).slice(0, 64);
          if (st.length) out.stages = Object.fromEntries(st);
        }
        if (c && typeof c === 'object' && Number.isInteger(c.w) && Number.isInteger(c.h) && c.w >= 1 && c.h >= 1 && c.w <= 64 && c.h <= 64 &&
            typeof c.bg === 'string' && typeof c.fg === 'string' && c.bg.length < 30000 && c.fg.length < 30000) {
          out.cells = { w: c.w, h: c.h, bg: c.bg, fg: c.fg };
          if (Array.isArray(c.ts)) out.cells.ts = c.ts.slice(0, 255).map((k) => (typeof k === 'string' && /^(stage\w{1,16}|custom:[\w.\- ]{1,64})$/.test(k) ? k : ''));
        }
        return out;
      });
    }
    json.own_walls = ow;
    if (!ow.ewall.length && !ow.bwall.length) delete json.own_walls;
  } else delete json.own_walls;
  const art = {};
  for (const [folder, a] of Object.entries(json.enemy_art && typeof json.enemy_art === 'object' ? json.enemy_art : {})) {
    if (!/^DLL_\w{1,24}$/.test(folder)) continue;
    const o = cleanEnemyArt(a);
    if (o) art[folder] = o;
  }
  if (Object.keys(art).length) json.enemy_art = art; else delete json.enemy_art;
  json.prefabs = (Array.isArray(json.prefabs) ? json.prefabs : []).filter((i) => i && typeof i === 'object').map((i) => Object.assign(i, {
    key: String(i.key || ''), prefab: String(i.prefab || ''), id: String(i.id || newId()), version: int(i.version, 1),
    layer: i.layer === 'bg' ? 'bg' : 'fg', x: int(i.x), y: int(i.y), w: Math.max(1, int(i.w, 1)), h: Math.max(1, int(i.h, 1)),
    tiles: (Array.isArray(i.tiles) ? i.tiles : []).map((t) => int(t)) }));
  return dropped;
}
async function openProject(json, file = null) {   // file: {name, id} of the saved file it comes from
  const dropped = sanitizeProject(json);
  S.compatNotes = levelCompatNotes(json);   // (what changed since the editor that saved it; shown below and in the check)
  if (!S.compatNotes.some((n) => n.spawnerX)) json.spawner_x = 'px'; else delete json.spawner_x;   // (drafts and saves say pixels once nothing is in doubt)
  // (what still loads without a uuid, legacy: the server's warnings, levelrefs.no_uuid_notes; in the check until a save
  // writes the UUIDs, user 2026-12-06 "Warn for now")
  S.missingState = json._missing_state && typeof json._missing_state === 'object' ? json._missing_state : null;   // (what the server knows of parts it lacks)
  for (const k of Object.keys(OWNPIC)) if (!OWNPIC[k]) delete OWNPIC[k];   // (one that couldn't be loaded may be there now)
  S.undrawnWalls = Array.isArray(json._undrawn_walls) ? json._undrawn_walls.filter((v) => typeof v === 'string') : [];
  S.partsBack = typeof json._parts_back === 'string' ? json._parts_back : '';
  for (const k of ['_missing_state', '_undrawn_walls', '_parts_back']) delete json[k];
  const noUuid = [json._rom_notes, json._no_uuid].flatMap((l) => (Array.isArray(l) ? l : [])).filter((n) => typeof n === 'string' && n).slice(0, 8);
  delete json._no_uuid; delete json._rom_notes;   // (_rom_notes: tilesets that are gone or are others now, tilesets.rom_troubles)
  S.compatNotes.push(...noUuid.map((msg) => ({ sev: 'warn', noUuid: true, msg })));
  const n = json.width * json.height;
  json.fg = typedFromB64(json.fg, Uint32Array, n);
  json.bg = typedFromB64(json.bg, Uint32Array, n);
  json.hit = hitFromSave(json, n); delete json.hit32;
  if (!json.hard) json.hard = Object.assign(clone(json.normal), { player_floats: '' });   // (Hard's own strength: the default)
  if (json.survival && !json.survival_hard) json.survival_hard = Object.assign(clone(json.survival), { player_floats: '' });   // (as the build)
  if (isSurvivalMode(S.mode) && !json[S.mode]) { S.mode = 'normal'; $('sel-mode').value = 'normal'; }
  json.prefabs = Array.isArray(json.prefabs) ? json.prefabs : [];   // placed tileset prefabs (editor-only, see tpInstances)
  if (!json.id) json.former_names = [...new Set([...(json.former_names || []), json.name])];   // its install has no id: match by name
  if (json._id_shared) json.former_names = [];   // a copy: the original's old installs stay the original's
  if (!json.id || json._id_shared) json.id = newId();   // older projects / a file copied in Explorer: an id of its own
  delete json._id_shared;
  // Identity (UUID_IDENTITY_DESIGN 9.2): a level without a uuid gets a random one (saved with it); one whose uuid
  // another saved level file has too is asked about once it is open (D3, idAskCopy).
  const uuidDamaged = !!json._uuid_damaged, sharedWith = (Array.isArray(json._uuid_shared) ? json._uuid_shared : []).filter((n) => typeof n === 'string' && n).slice(0, 8);
  delete json._uuid_damaged; delete json._uuid_shared;
  identityFill(json);
  if (json.bgm_boss === undefined) json.bgm_boss = 'BGM_1_B1';   // the builder's default before "keep stage music" existed
  for (const k of ['bgm', 'bgm_boss']) {   // the example theme's old shared name -> this installation's own (renamed at the first start)
    const own = json[k] === 'BGM_EX_CASTLE' && ((S.index && S.index.custom_music) || []).find((t) => /^BGM_U_EX_CASTLE_[0-9A-F]{5}$/.test(t.cue));
    if (own) json[k] = own.cue;
  }
  if ($('dlg-wallpaint').open) { WP.picking = null; WP.dirty = false; view.style.cursor = ''; $('dlg-wallpaint').close(); }   // (it paints a wall of the level before)
  S.project = json;
  S.sel = null; S.undo = []; S.redo = []; S.histLast = null; S.chunks.clear(); S.far = null; S.brush = null; S.dirty = false; S.tpSel = null; S.tpEdits = null;
  collExtFollow();
  S.multi = []; S.recent = []; renderRecent();   // (recent brushes point at this level's tileset slots)
  S.savedAs = file ? file.name : null; S.savedId = file ? file.id : null; S.savedStamp = (file && file.stamp) || '';   // known before anything loads (a save may come)
  S.saveNote = '';
  S.linkFrom = null; S.slopeFrom = null; S.roomsDirty = true;   // (a slope line's start belongs to one level)
  S.area = null; if ($('area-bar')) $('area-bar').classList.add('hidden');   // selections belong to one level
  S.reach = null; if ($('reach-panel')) $('reach-panel').classList.add('hidden');   // the overlay belongs to one level
  $('brush-info').textContent = 'No brush';
  // A missing atlas (deleted custom tileset, uninstalled DLC) must not block opening the level.
  const missing = [];
  await Promise.all(json.tilesets.map((k) => ensureAtlas(k).catch(() => { missing.push(k); })));
  if (missing.length) status('Missing tilesets: ' + missing.join(', '), true);
  loadFar();
  fillLevelTab(); renderScript(); showProps(); fit();
  if (S.layer === 'rooms') renderRoomList();
  S.mzSel = null; renderZoneList();
  S.ptSel = null; S.ptAdd = null; renderPathPanel();
  ceAfterChange();
  const others = S.compatNotes.filter((n) => !n.spawnerX && !n.noUuid), spx = S.compatNotes.some((n) => n.spawnerX);
  const older = (others.length ? ` — ${others.some((n) => n.sev === 'warn') || spx ? '⚠ ' : ''}saved by ${(json.format | 0) > levelFormat() ? 'a newer' : 'an older'} editor: Check level lists what changed`
    : spx ? ' — ⚠ its spawners are not marked as checked yet: Check level tells how' : '') +
    (noUuid.length ? ' — ⚠ ' + noUuid.join(' — ⚠ ') : '');
  status((dropped ? `Opened ${json.name}: ${dropped} object(s) with damaged data were left out` : `Opened ${json.name}`) + older, !!dropped || S.compatNotes.some((n) => n.sev === 'warn'));
  tpAfterOpen().catch(() => {});   // placed prefabs whose definition was edited or deleted since
  if (uuidDamaged) { touch(); status(`Opened ${json.name}: its identity (uuid) was damaged, so it got a new one: save to keep it`, true); }
  if (sharedWith.length && S.project === json) idAskCopy(json, sharedWith);
}
// D3 (UUID_IDENTITY_DESIGN 12): another saved level file has this level's uuid (a copy made in Explorer, or a pack
// imported twice). Only the player knows whether it is a copy: asked once (the answer is saved with the level).
function idAskCopy(p, others) {
  const dlg = $('dlg-idcopy');
  $('idcopy-text').textContent = `“${p.name}” has the same identity as ${others.length === 1 ? 'the saved level' : 'the saved levels'} ` +
    `${others.map((n) => `“${n}”`).join(', ')}. Is this level a copy of ${others.length === 1 ? 'it' : 'them'}?`;
  const done = (copy) => {
    dlg.close();
    if (S.project !== p) return;   // (another level was opened meanwhile)
    if (copy) {   // a level of its own: new uuid (its enemies' follow), new id (the other keeps the old installs)
      p.forked_from = { uuid: p.uuid, name: others[0].slice(0, 80) };
      newLevelUuid(p); p.id = newId(); p.former_names = []; delete p.same_level_as;
      identityFill(p);
      status(`${p.name} now has its own identity (a copy of ${others[0]}): save to keep it`);
    } else {   // one level in two files: never asked again for these files
      p.same_level_as = [...new Set([...(p.same_level_as || []), p.uuid])].slice(0, 16);   // (keyed by uuid, not by file names: a rename keeps the answer)
      status(`${p.name} stays the same level as ${others.join(', ')}: save to keep it`);
    }
    touch(); fillLevelTab();
  };
  $('idcopy-yes').onclick = (e) => { e.preventDefault(); done(true); };
  $('idcopy-no').onclick = (e) => { e.preventDefault(); done(false); };
  dlg.showModal();
}
// Save as copy: the level under another name as a level of its own (new uuid and id, forked_from the original); the
// original's file stays as it was last saved.
async function saveAsCopy() {
  const p = S.project;
  if (!p) return;
  const name = cleanName(await askName('Save as copy', 'Name of the copy', p.name + '_copy') || '');
  if (!name || S.project !== p) return;
  if (name.toLowerCase() === p.name.toLowerCase() || (S.projectNames || []).some((n) => n.toLowerCase() === name.toLowerCase())) {
    status(`A saved level named “${name}” already exists: pick another name for the copy`, true); return;
  }
  identityFill(p);
  const oldDraft = draftKey(p);   // (the original's kept changes go into the copy: its draft must not be offered back)
  p.forked_from = { uuid: p.uuid, name: String(p.title || p.name).replace(/\n/g, ' ').slice(0, 80) };
  newLevelUuid(p); p.id = newId(); p.former_names = []; delete p.same_level_as;
  p.name = name;
  for (const s of new Set([...S.undo, ...S.redo, S.histLast])) {   // (an undo step holds the name: the copy keeps its own)
    if (s && s.settings) s.settings = JSON.stringify(Object.assign(JSON.parse(s.settings), { name }));
  }
  identityFill(p);
  S.savedAs = null; S.savedId = null; S.savedStamp = '';   // (a new file: the original is not renamed)
  for (const k of new Set([oldDraft, S.draftOf])) if (k && k !== draftKey(p) && !(S.draftOffer && S.draftOffer.key === k)) draftDrop(k);
  S.draftOf = null;
  touch(); fillLevelTab(); updateCounts();
  try { await save(); status(`Saved a copy as ${name}: this is the copy, the original keeps its last save`); }
  catch (e) { status(`The copy ${name} is not saved yet (${e.message}): press Save`, true); }
}
// Save (the button and Ctrl+S): a level that is already saved on disk asks once per press whether it keeps its UUID
// (the same level, updated: the default, also for Escape) or gets a new one (a different level from now on; forked_from
// records the old one, as Save as copy does). Play, Install, Share and autosave call save() directly and never ask.
function askKeepUuid(p) {
  return new Promise((resolve) => {
    const dlg = $('dlg-keepuuid');
    $('keepuuid-text').textContent = `“${p.name}” is already saved. Is this the same level, updated, or should it get a new UUID and count as a different level from now on?`;
    let answer = true;
    const done = (keep) => { answer = keep; dlg.close(); };
    $('keepuuid-keep').onclick = (e) => { e.preventDefault(); done(true); };
    $('keepuuid-new').onclick = (e) => { e.preventDefault(); done(false); };
    dlg.addEventListener('close', () => resolve(answer), { once: true });   // (Escape: keeps it)
    dlg.showModal();
    $('keepuuid-keep').focus();
  });
}
async function saveWithAsk() {
  const p = S.project;
  if (!p || $('dlg-keepuuid').open) return;
  if (S.savedAs && !(await askKeepUuid(p))) {
    if (S.project !== p) { status('Not saved: another level was opened meanwhile', true); return; }
    identityFill(p);
    const oldDraft = draftKey(p);
    p.forked_from = { uuid: p.uuid, name: String(p.title || p.name).replace(/\n/g, ' ').slice(0, 80) };
    newLevelUuid(p); p.id = newId(); p.former_names = []; delete p.same_level_as;
    identityFill(p);   // (its enemies' uuids follow)
    for (const k of new Set([oldDraft, S.draftOf])) if (k && k !== draftKey(p) && !(S.draftOffer && S.draftOffer.key === k)) draftDrop(k);
    S.draftOf = null;
    touch(); fillLevelTab(); updateCounts();
    await save();
    status(`Saved ${p.name} with a new UUID: it counts as a different level from now on`);
    return;
  }
  await save();
}
async function loadFar() {
  const farKey = (q) => (q.far_rom ? JSON.stringify(q.far_rom) : q.far_image || q.far);
  const p = S.project, want = farKey(p), token = (S.farToken || 0) + 1;
  S.farToken = token;
  let im = null;
  try {
    im = p.far_rom ? await loadImage(romPictureUrl(p.far_rom)) :   // (a ROM layer: drawn by this PC's own ROM)
      p.far_image ? await loadImage('/assets/' + p.far_image.split('/').pop()) : await loadImage(`/library/${p.far}/far.png`);
  } catch (e) { im = null; if (p.far_rom) status('The ROM parallax background: pick your ROM (Import, Your own GBA / DS ROM)', true); }
  if (S.farToken !== token || S.project !== p || farKey(p) !== want) return;   // superseded
  S.far = im;
  draw();
}

// ---------------------------------------------------------------- undo
const SETTINGS = ['name', 'title', 'titles', 'package', 'chapter', 'stage', 'far', 'far_image', 'far_rom', 'far_fit', 'bgm', 'bgm_boss', 'area', 'flag34', 'boss_room', 'boss_rooms_more',
                  'custom_enemies', 'enemy_art', 'chest_pools', 'own_walls', 'collision_ext', 'oneway_stairs', 'collision_shapes', 'collision_shape_cells', 'custom_time_limit', 'time_limit_minutes', 'skeletons_go_on', 'pick_up_things', 'next_chapter',
                  'music_zones', 'level_script', 'boss_rooms', 'missing_pieces'];
// The Survival layer in an undo step: both blocks as JSON, or null without a layer.
function survivalOf(p) { return p.survival ? JSON.stringify({ survival: p.survival, survival_hard: p.survival_hard }) : null; }
function setSurvival(p, js) {
  for (const m of SURVIVAL_MODES) delete p[m];
  if (js) Object.assign(p, JSON.parse(js));
  if (isSurvivalMode(S.mode) && !p[S.mode]) { S.mode = 'normal'; $('sel-mode').value = 'normal'; }
  fillSurvival();
}
function settingsOf(p) { const o = {}; for (const k of SETTINGS) o[k] = p[k] === undefined ? null : p[k]; return JSON.stringify(o); }
// A step keeps the whole level, but shares what did not change with the step next to it: each layer is a list of blocks
// of 32 x 32 cells (a number: every cell holds it; else a Uint32Array, never written again), and the texts are shared
// strings. What changed is found by comparing the level with the step it last equalled (S.histLast), so no edit has to
// say what it touched. At most UNDO_STEPS steps and UNDO_BYTES of changes; past that the oldest go, but the nearest stays.
const UNDO_STEPS = 60, UNDO_BYTES = 384 * 1048576, HIST_LAYERS = ['fg', 'bg', 'hit'], HIST_TEXTS = ['normal', 'hard', 'settings', 'prefabs', 'survival'];
const histCount = (w, h) => Math.ceil(w / CHUNK) * Math.ceil(h / CHUNK);
function histLayer(arr, w, h, was) { return histPart(arr, w, h, was, was ? null : new Array(histCount(w, h)), 0, histCount(w, h)) || was; }
// Blocks from..to-1. `was`: the blocks of a step of the same size, or null. `out`: the list so far, null while nothing differs from `was`.
function histPart(arr, w, h, was, out, from, to) {
  const across = Math.ceil(w / CHUNK);
  for (let k = from; k < to; k++) {
    const x0 = (k % across) * CHUNK, y0 = Math.floor(k / across) * CHUNK, bw = Math.min(CHUNK, w - x0), bh = Math.min(CHUNK, h - y0);
    const first = y0 * w + x0;
    if (was) {
      const b = was[k], one = typeof b === 'number';
      let same = true;
      for (let y = 0, i = first, j = 0; y < bh && same; y++, i += w) {
        if (one) { for (let x = 0; x < bw; x++) if (arr[i + x] !== b) { same = false; break; } }
        else for (let x = 0; x < bw; x++, j++) if (arr[i + x] !== b[j]) { same = false; break; }
      }
      if (same) continue;
      if (!out) out = was.slice();
    }
    const v = arr[first];
    let one = true;
    for (let y = 0, i = first; y < bh && one; y++, i += w) for (let x = 0; x < bw; x++) if (arr[i + x] !== v) { one = false; break; }
    if (one) { out[k] = v; continue; }
    const b = new Uint32Array(bw * bh);
    for (let y = 0, i = first, j = 0; y < bh; y++, i += w) for (let x = 0; x < bw; x++) b[j++] = arr[i + x];
    out[k] = b;
  }
  return out;
}
function histWrite(arr, w, h, b, k) {   // block k of a layer back into the level
  const across = Math.ceil(w / CHUNK), x0 = (k % across) * CHUNK, y0 = Math.floor(k / across) * CHUNK, bw = Math.min(CHUNK, w - x0), bh = Math.min(CHUNK, h - y0);
  for (let y = 0, i = y0 * w + x0, j = 0; y < bh; y++, i += w) {
    if (typeof b === 'number') arr.fill(b, i, i + bw);
    else for (let x = 0; x < bw; x++) arr[i + x] = b[j++];
  }
}
function histTake() {   // the level as it is now, as a step
  const p = S.project, last = S.histLast, fits = last && last.w === p.width && last.h === p.height;
  const s = { w: p.width, h: p.height, roomValue: S.roomValue, bytes: 0, normal: JSON.stringify(p.normal), hard: JSON.stringify(p.hard),
              settings: settingsOf(p), prefabs: JSON.stringify(p.prefabs || []), survival: survivalOf(p) };
  if (last) for (const k of HIST_TEXTS) if (s[k] === last[k]) s[k] = last[k];   // (one string in memory)
  for (const k of HIST_LAYERS) s[k] = histLayer(p[k], s.w, s.h, fits ? last[k] : null);
  S.histLast = s;
  return s;
}
function histBytes(a, b) {   // what step a holds that its neighbour b does not
  let n = 0;
  for (const k of HIST_TEXTS) if (a[k] && a[k] !== b[k]) n += a[k].length;
  for (const k of HIST_LAYERS) {
    if (a[k] === b[k]) continue;
    const near = a.w === b.w && a.h === b.h ? b[k] : [];
    n += a[k].length * 8;   // (its own list of blocks)
    for (let i = 0; i < a[k].length; i++) if (a[k][i] !== near[i] && typeof a[k][i] !== 'number') n += a[k][i].byteLength + 200;   // (200: the array object)
  }
  return n;
}
function histTrim() {
  if (S.undo.length > UNDO_STEPS) S.undo.shift();
  let n = 0;
  for (const l of [S.undo, S.redo]) for (const s of l) n += s.bytes;
  for (const l of [S.undo, S.redo]) while (n > UNDO_BYTES && l.length > 1) n -= l.shift().bytes;
}
// An edit inside an undo step that is already open (loot rows, nudges, drags): the level needs saving again.
function touch() { S.dirty = true; S.edits = (S.edits || 0) + 1; $('btn-save').classList.add('dirty'); }
function snapshot() {
  const p = S.project;
  cellShapesPurge(p);   // (per-cell entries whose cell was painted over go before the step is kept)
  S.roomsUsed = null;   // room numbers in use, counted again by the next room piece
  S.lootSnapFor = null;   // commitLoot sets it again right after its own snapshot
  S.nudging = false; S.nudgeStart = null;   // an arrow-key nudge sets these again right after
  S.multi = [];   // (a multi-selection does not outlive another edit: its indices could move; its own edits set it again)
  const s = histTake(), before = S.undo[S.undo.length - 1];
  if (before) before.bytes = histBytes(before, s);
  S.undo.push(s);
  S.redo = [];
  histTrim();
  S.dirty = true; S.edits = (S.edits || 0) + 1; $('btn-save').classList.add('dirty');
}
function restore(from, to) {
  const p = S.project, s = from.pop();
  if (!s) return;
  S.roomsUsed = null;
  S.reach = null; if ($('reach-panel')) $('reach-panel').classList.add('hidden');   // (worked out for the other state)
  S.nudging = false; clearTimeout(S.nudgeEnd);
  const now = histTake();
  now.bytes = histBytes(now, s);
  to.push(now);
  if (s.roomValue !== undefined) S.roomValue = s.roomValue;   // (a room piece may have moved the room tool's "+ New room")
  // p.tilesets is append-only: brushes and cells keep referring to the same indices.
  if (s.w !== p.width || s.h !== p.height) {
    Object.assign(p, { width: s.w, height: s.h });
    for (const k of HIST_LAYERS) { p[k] = new Uint32Array(s.w * s.h); s[k].forEach((b, i) => histWrite(p[k], s.w, s.h, b, i)); }
    S.chunks.clear();
  } else {   // only the blocks that differ (and only their map pieces are drawn again)
    const across = Math.ceil(s.w / CHUNK);
    for (const k of HIST_LAYERS) {
      if (s[k] === now[k]) continue;
      for (let i = 0; i < s[k].length; i++) {
        if (s[k][i] === now[k][i]) continue;
        histWrite(p[k], s.w, s.h, s[k][i], i);
        const x = (i % across) * CHUNK, y = Math.floor(i / across) * CHUNK;
        if (k !== 'hit') invalidate(x, y, x, y);
      }
    }
  }
  S.histLast = s;
  histTrim();
  Object.assign(p, { normal: JSON.parse(s.normal), hard: JSON.parse(s.hard), prefabs: JSON.parse(s.prefabs || '[]') });
  setSurvival(p, s.survival);
  S.tpSel = null; S.tpEdits = null;
  // null marks a setting the project did not have at that point.
  for (const [k, v] of Object.entries(JSON.parse(s.settings))) { if (v === null) delete p[k]; else p[k] = v; }
  const hadSlope = !!S.slopeFrom;
  S.multi = []; S.sel = null; S.linkFrom = null; S.slopeFrom = null; S.dirty = true; S.edits = (S.edits || 0) + 1; S.roomsDirty = true;
  if (hadSlope) status('Slope line: click the cell corner where the next slope starts');   // (the line's start went with the undo)
  if (S.area) { S.area = null; renderAreaBar(); }   // the level may have changed size
  fillLevelTab(); loadFar(); renderScript(); showProps(); collExtFollow(); draw();
  if (S.layer === 'rooms') renderRoomList();
  renderZoneList(); renderPathPanel();
  ceAfterChange();
  if ($('dlg-pools').open) cpRender();
}

// ---------------------------------------------------------------- rendering
const view = $('view'), vctx = view.getContext('2d');
function resize() {
  const r = view.getBoundingClientRect(), d = window.devicePixelRatio || 1;
  view.width = Math.round(r.width * d); view.height = Math.round(r.height * d);
  placeAreaBar();   // (a narrower map may put the area bar over the tray)
  draw();
}
function toLevel(ev) {
  const r = view.getBoundingClientRect(), d = window.devicePixelRatio || 1;
  return { x: S.ox + (ev.clientX - r.left) * d / S.zoom, y: S.oy + (ev.clientY - r.top) * d / S.zoom };
}
// The drawn map pieces (S.chunks): canvases of 512 x 512 pixels, 1 MB each, at most PIECES_MAX; the one not shown for the
// longest time makes room for a new one. A view that needs more than VIEW_PIECES (a large level, zoomed out) is drawn from
// smaller pictures: detail k = 1-4 shows 2^k x 2^k as many cells a piece, at 8, 4, 2 or 1 pixels a cell.
const VIEW_PIECES = 512, PIECES_MAX = VIEW_PIECES + 128, DETAIL_MAX = 4;   // (512: a whole level of 512 x 512 cells, both
// layers, in full detail; the spare ones keep a scrolled view from dropping pieces it is about to draw)
function pieceUse(key) {
  const c = S.chunks.get(key);
  if (c) { S.chunks.delete(key); S.chunks.set(key, c); }   // (the Map's order: the longest unused first)
  return c;
}
function pieceNew(key) {
  let c = null;
  while (S.chunks.size >= PIECES_MAX) { const [old, oc] = S.chunks.entries().next().value; S.chunks.delete(old); c = oc; }
  if (c) { c.stale = null; c.getContext('2d').clearRect(0, 0, c.width, c.height); }
  else { c = document.createElement('canvas'); c.width = c.height = CHUNK * CELL; }
  S.chunks.set(key, c);
  return c;
}
function chunkCanvas(layer, cx, cy) {
  const key = `${layer}:${cx}:${cy}`;
  let c = pieceUse(key);
  if (c) return c;
  const p = S.project, arr = layer === 'fg' ? p.fg : p.bg;
  c = pieceNew(key);
  const ctx = c.getContext('2d');
  for (let y = 0; y < CHUNK; y++) {
    const gy = cy * CHUNK + y;
    if (gy >= p.height) break;
    for (let x = 0; x < CHUNK; x++) {
      const gx = cx * CHUNK + x;
      if (gx >= p.width) break;
      drawTile(ctx, arr[gy * p.width + gx], x * CELL, y * CELL, CELL);
    }
  }
  return c;
}
// A tileset picture at detail k: each tile CELL >> k pixels wide, the mean of its pixels (tiles never mix).
function smallTiles(a, isBg, k) {
  const im = isBg ? a.bg : a.fg, kept = a.small || (a.small = new Map());
  let l = kept.get(im);
  if (!l) {
    const c = document.createElement('canvas');
    c.width = ATLAS_COLS * CELL; c.height = Math.ceil(im.height / CELL) * CELL;
    const x = c.getContext('2d', { willReadFrequently: true });
    x.drawImage(im, 0, 0);
    let src = x.getImageData(0, 0, c.width, c.height).data, w = c.width, h = c.height;
    l = [null];
    for (let d = 1; d <= DETAIL_MAX; d++) {
      const W = w >> 1, H = h >> 1, out = new Uint8ClampedArray(W * H * 4);
      for (let y = 0, o = 0; y < H; y++) for (let x = 0; x < W; x++, o += 4) {
        const i = (y * 2 * w + x * 2) * 4, j = i + w * 4, v0 = src[i + 3], v1 = src[i + 7], v2 = src[j + 3], v3 = src[j + 7], al = v0 + v1 + v2 + v3;
        if (!al) continue;
        for (let q = 0; q < 3; q++) out[o + q] = (src[i + q] * v0 + src[i + 4 + q] * v1 + src[j + q] * v2 + src[j + 4 + q] * v3) / al;
        out[o + 3] = al / 4;
      }
      l.push(new Uint32Array(out.buffer)); src = out; w = W; h = H;
    }
    kept.set(im, l);
  }
  return l[k];
}
function smallPiece(layer, k, cx, cy) {
  const key = `${layer}/${k}:${cx}:${cy}`, p = S.project;
  let c = pieceUse(key);
  if (c && !c.stale) return c;
  const span = CHUNK << k, t = CELL >> k, x0 = cx * span, y0 = cy * span;
  // (after an edit only the part around it, `stale`: cells x0, y0, x1, y1)
  const part = c ? c.stale : [x0, y0, x0 + span, y0 + span];
  if (!c) { c = pieceNew(key); S.smallPieces = true; }
  c.stale = null;
  const w = (part[2] - part[0]) * t, h = (part[3] - part[1]) * t, whole = w === CHUNK * CELL && h === w;
  const img = whole && S.smallImage || new ImageData(w, h), to = new Uint32Array(img.data.buffer);
  if (whole) { if (S.smallImage) to.fill(0); else S.smallImage = img; }   // (one picture for every whole piece: 1 MB each otherwise)
  const arr = layer === 'fg' ? p.fg : p.bg, sets = new Map(), row = ATLAS_COLS * t;
  for (let gy = part[1]; gy < Math.min(part[3], p.height); gy++) for (let gx = part[0]; gx < Math.min(part[2], p.width); gx++) {
    const v = arr[gy * p.width + gx];
    if (!v) continue;
    const set = v >>> 23;
    let px = sets.get(set);
    if (px === undefined) {
      const a = readyAtlas(p.tilesets[(v >>> 24) - 1]);
      px = a ? smallTiles(a, (v & 0x800000) !== 0, k) : null;
      sets.set(set, px);
    }
    if (!px) continue;
    const tile = v & 0x7FFFFF, o = ((gy - part[1]) * w + gx - part[0]) * t, i = (Math.floor(tile / ATLAS_COLS) * row + tile % ATLAS_COLS) * t;
    for (let y = 0; y < t; y++) for (let x = 0; x < t; x++) to[o + y * w + x] = px[i + y * row + x];
  }
  c.getContext('2d').putImageData(img, (part[0] - x0) * t, (part[1] - y0) * t);
  return c;
}
// The detail for a view of these cells: 0 (full) unless that needs more pieces than are kept.
function viewDetail(x0, y0, x1, y1) {
  for (let k = 0; ; k++) {
    const n = CHUNK << k, pieces = (Math.floor(x1 / n) - Math.floor(x0 / n) + 1) * (Math.floor(y1 / n) - Math.floor(y0 / n) + 1) * 2;
    if (pieces <= VIEW_PIECES || k === DETAIL_MAX) return k;
  }
}
function invalidate(x0, y0, x1, y1) {
  const a = Math.floor(x0 / CHUNK), b = Math.floor(y0 / CHUNK), c = Math.floor(x1 / CHUNK), d = Math.floor(y1 / CHUNK);
  for (let cy = b; cy <= d; cy++)
    for (let cx = a; cx <= c; cx++) {
      S.chunks.delete(`fg:${cx}:${cy}`); S.chunks.delete(`bg:${cx}:${cy}`);
    }
  if (!S.smallPieces) return;   // (none drawn since the page opened)
  for (let k = 1; k <= DETAIL_MAX; k++) for (let py = b >> k; py <= d >> k; py++) for (let px = a >> k; px <= c >> k; px++) for (const layer of ['fg', 'bg']) {
    const q = S.chunks.get(`${layer}/${k}:${px}:${py}`);
    if (!q) continue;
    const u = [Math.max(a, px << k) * CHUNK, Math.max(b, py << k) * CHUNK, (Math.min(c, ((px + 1) << k) - 1) + 1) * CHUNK, (Math.min(d, ((py + 1) << k) - 1) + 1) * CHUNK], o = q.stale;
    q.stale = o ? [Math.min(o[0], u[0]), Math.min(o[1], u[1]), Math.max(o[2], u[2]), Math.max(o[3], u[3])] : u;
  }
}
function cameraBands(p) {   // [{axis, at}] lines where the camera jumps (none in a level at least as big as the view)
  const out = [];
  if (p.height * CELL < VIEW_H) out.push({ axis: 'y', at: VIEW_H / 2 });
  if (p.width * CELL < VIEW_W) out.push({ axis: 'x', at: VIEW_W / 2 });
  return out;
}
function fillPoly(ctx, pts) {
  ctx.beginPath(); ctx.moveTo(pts[0][0], pts[0][1]);
  for (let k = 1; k < pts.length; k++) ctx.lineTo(pts[k][0], pts[k][1]);
  ctx.closePath(); ctx.fill();
}
function drawCameraBands(ctx, z, W, H) {
  // the corner the player's HUD always covers (see HUD_W)
  ctx.strokeStyle = 'rgba(255,200,80,.45)'; ctx.lineWidth = 1 / z; ctx.setLineDash([6 / z, 4 / z]);
  ctx.strokeRect(0, 0, Math.min(W, HUD_W), Math.min(H, HUD_H)); ctx.setLineDash([]);
  ctx.fillStyle = 'rgba(255,200,80,.6)'; ctx.font = `${Math.max(9, 11 / z)}px sans-serif`;
  ctx.fillText('player HUD covers this corner', 4 / z, Math.min(H, HUD_H) - 4 / z);
  for (const b of cameraBands(S.project)) {
    ctx.fillStyle = 'rgba(255,70,70,.22)';
    if (b.axis === 'y') ctx.fillRect(0, b.at - CAMERA_BAND, W, 2 * CAMERA_BAND); else ctx.fillRect(b.at - CAMERA_BAND, 0, 2 * CAMERA_BAND, H);
    ctx.fillStyle = '#ff8080'; ctx.font = `${Math.max(10, 12 / z)}px sans-serif`;
    const t = 'camera jumps here (level smaller than the 1920×1080 view)';
    if (b.axis === 'y') ctx.fillText(t, 4 / z, b.at - CAMERA_BAND - 4 / z); else ctx.fillText(t, b.at + CAMERA_BAND + 4 / z, 14 / z);
  }
}
function roomColor(id) {
  const h = (id * 137.508) % 360;
  return `hsla(${h},70%,55%,0.28)`;
}
let drawPending = false;
function draw() {
  if (drawPending) return;
  drawPending = true;
  requestAnimationFrame(() => { drawPending = false; drawNow(); });
}
function drawNow() {
  tpSync();
  const ctx = vctx, p = S.project;
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  ctx.fillStyle = '#0b0a0d';
  ctx.fillRect(0, 0, view.width, view.height);
  if (!p) return;
  const z = S.zoom;
  ctx.setTransform(z, 0, 0, z, -S.ox * z, -S.oy * z);
  ctx.imageSmoothingEnabled = false;
  const W = p.width * CELL, H = p.height * CELL;
  ctx.fillStyle = '#000';
  ctx.fillRect(0, 0, W, H);
  if ($('show-far').checked && S.far) drawFar(ctx, p, W, H);
  const vx0 = Math.max(0, Math.floor(S.ox / CELL)), vy0 = Math.max(0, Math.floor(S.oy / CELL));
  const vx1 = Math.min(p.width - 1, Math.floor((S.ox + view.width / z) / CELL));
  const vy1 = Math.min(p.height - 1, Math.floor((S.oy + view.height / z) / CELL));
  const detail = viewDetail(vx0, vy0, vx1, vy1), span = CHUNK << detail;
  for (const layer of ['bg', 'fg']) {
    if (!$('show-' + layer).checked) continue;
    ctx.globalAlpha = S.opacity[layer];
    for (let cy = Math.floor(vy0 / span); cy <= Math.floor(vy1 / span); cy++)
      for (let cx = Math.floor(vx0 / span); cx <= Math.floor(vx1 / span); cx++) {
        if (detail) ctx.drawImage(smallPiece(layer, detail, cx, cy), cx * span * CELL, cy * span * CELL, span * CELL, span * CELL);
        else ctx.drawImage(chunkCanvas(layer, cx, cy), cx * CHUNK * CELL, cy * CHUNK * CELL);
      }
    ctx.globalAlpha = 1;
  }
  if ($('show-rooms').checked) {
    for (let y = vy0; y <= vy1; y++) for (let x = vx0; x <= vx1; x++) {
      const r = p.hit[y * p.width + x] >> 8;
      if (!r) continue;
      ctx.fillStyle = roomColor(r);
      ctx.fillRect(x * CELL, y * CELL, CELL, CELL);
    }
    ctx.strokeStyle = '#fff8'; ctx.lineWidth = 2 / z;
    ctx.beginPath();
    for (let y = vy0; y <= vy1; y++) for (let x = vx0; x <= vx1; x++) {
      const r = p.hit[y * p.width + x] >> 8;
      if (x + 1 < p.width && (p.hit[y * p.width + x + 1] >> 8) !== r) { ctx.moveTo((x + 1) * CELL, y * CELL); ctx.lineTo((x + 1) * CELL, (y + 1) * CELL); }
      if (y + 1 < p.height && (p.hit[(y + 1) * p.width + x] >> 8) !== r) { ctx.moveTo(x * CELL, (y + 1) * CELL); ctx.lineTo((x + 1) * CELL, (y + 1) * CELL); }
    }
    ctx.stroke();
    if (z >= 0.5) {
      ctx.fillStyle = '#fff'; ctx.font = `${12 / z}px sans-serif`;
      const seen = new Set();
      for (let y = vy0; y <= vy1; y++) for (let x = vx0; x <= vx1; x++) {
        const r = p.hit[y * p.width + x] >> 8;
        if (r && !seen.has(r)) { seen.add(r); ctx.fillText('room ' + r, x * CELL + 3 / z, y * CELL + 13 / z); }
      }
    }
  }
  if ($('show-hit').checked) {
    ctx.globalAlpha = S.opacity.hit;
    for (let y = vy0; y <= vy1; y++) for (let x = vx0; x <= vx1; x++) {
      const hv = p.hit[y * p.width + x], c = hv & 0xFF;
      if (!c) continue;
      const sk = isShapeCode(c) && shapeKeyOfCell(p, hv, y * p.width + x);   // (a custom shape: drawn from its body, red when its mod is missing)
      if (sk) { drawShapeCell(ctx, sk, x * CELL, y * CELL, z); continue; }
      ctx.fillStyle = COLL_COLOR[c] || '#fff';
      const s = SLOPE[c];
      if (!s) { fillCollCell(ctx, c, x * CELL, y * CELL); continue; }
      fillPoly(ctx, slopeEdges(s, x * CELL, y * CELL));   // (slopes as their shape, so a wrong piece shows as a step)
      if (s.water) { ctx.fillStyle = COLL_COLOR[0x08]; fillPoly(ctx, slopeOpen(s, x * CELL, y * CELL)); }
    }
    ctx.globalAlpha = 1;
  }
  if (S.grid) {
    if (z >= 1.5) {   // cell grid when zoomed in
      ctx.strokeStyle = 'rgba(255,255,255,.06)'; ctx.lineWidth = 1 / z;
      ctx.beginPath();
      for (let x = vx0; x <= vx1 + 1; x++) { ctx.moveTo(x * CELL, vy0 * CELL); ctx.lineTo(x * CELL, (vy1 + 1) * CELL); }
      for (let y = vy0; y <= vy1 + 1; y++) { ctx.moveTo(vx0 * CELL, y * CELL); ctx.lineTo((vx1 + 1) * CELL, y * CELL); }
      ctx.stroke();
    }
    ctx.strokeStyle = 'rgba(76,201,176,.35)'; ctx.lineWidth = 1 / z;
    ctx.beginPath();
    for (let x = 0; x <= p.width; x += SCREEN_W) { ctx.moveTo(x * CELL, 0); ctx.lineTo(x * CELL, H); }
    for (let y = 0; y <= p.height; y += SCREEN_H) { ctx.moveTo(0, y * CELL); ctx.lineTo(W, y * CELL); }
    ctx.stroke();
  }
  ctx.strokeStyle = '#353b48'; ctx.lineWidth = 2 / z; ctx.strokeRect(0, 0, W, H);
  drawCameraBands(ctx, z, W, H);
  drawReach(ctx, z);
  drawCompare(ctx, z);
  drawZones(ctx, z);
  drawMissing(ctx, z);
  drawPaths(ctx, z);
  if (typeof drawBossAreas === 'function') drawBossAreas(ctx, z);   // (bossareas.js: Enemies > Boss AI areas)
  drawEntities(ctx, z);
  drawGimmickGuides(ctx, z);
  drawPrefabInstances(ctx, z);
  drawCursor(ctx, z);
  updateCounts();
}
function entities() {
  // Flat list of everything placeable for the current difficulty, with level-pixel bounds.
  const pl = place(), out = [];
  pl.players.forEach((pp, i) => out.push({ kind: 'player', i, x: xPx(pp[0]), y: Y(pp[1]), label: 'P' + (i + 1) }));
  // (a spawner's x1/x2 are plain pixels, unlike an enemy's x: the stages hold odd values, and Origins' fishman areas only
  // cover its water read that way; earlier editors halved them)
  pl.spawners.forEach((s, i) => out.push({ kind: 'spawner', i, x: s.x1, y: Y(s.y1), x2: s.x2, y2: Y(s.y2), label: s.name, cond: (s.y1 >> 14) & 3 }));
  pl.enemies.forEach((e, i) => out.push({ kind: 'enemy', i, x: xPx(e.x), y: Y(e.y), label: e.name, facing: e.x & 1, cond: (e.y >> 14) & 3 }));
  pl.gimmicks.forEach((g, i) => out.push({ kind: 'gimmick', i, x: GY(g.x), y: GY(g.y), label: baseName(fullName(g)), cond: ((g.flags || 0) >> 14) & 3, tray: inTray(g) }));
  return out.filter((e) => kindVisible(e.kind));
}
const KIND_COLOR = { player: '#5fd38a', spawner: '#f0965a', enemy: '#e5566d', gimmick: '#e8b84a' };
const SPRITE_H = 64;   // world px an enemy portrait is drawn at (feet on the spawn point)
const GIMMICK_GROUPS = [
  ['SW', '#ff9f40', 'switch footSwitch enemySwitch searchSwitch attackSwitch menuSwitch light cellController'],
  ['DR', '#4f9dff', 'shutterV shutterH bossDoor eraseWall drawBridge sluice sluiceWater attackBreakWall'],
  ['WP', '#c070ff', 'warpMirror warpFrame'],
  ['IT', '#ffd84f', 'treasureBox setItem candle candleDlc opdObject'],
  ['PL', '#5fd35f', 'moveFloor moveFloor2 elevator turnFloor footBreakFloor diffusionFloor cloud balance magnetHook furiko gear0 gearobj fafniFloor rotateNeedle clockHand chandelier piano bell'],
  ['HZ', '#ff5050', 'firePillar guillotine ceilingGuillotine ceilingPocky ceilingEgypt hammer ironMaiden Rock lightningWeather SearchLight viscera'],
];
function gimmickStyle(name) {
  const n = baseName(name);
  for (const [glyph, color, names] of GIMMICK_GROUPS) if (names.split(' ').includes(n)) return { glyph, color };
  return { glyph: n.slice(0, 2).toUpperCase(), color: '#b0a8b8' };
}
const sprites = {};
function sprite(name) {
  name = baseOf(name);   // (a custom enemy: its base's portrait)
  const src = portraitSrc(name);
  if (!src) return null;
  if (!sprites[name]) { sprites[name] = new Image(); sprites[name].onload = () => { draw(); clearTimeout(SPR.catalogTimer); SPR.catalogTimer = setTimeout(renderCatalog, 100); }; sprites[name].src = src; }
  return sprites[name].complete && sprites[name].naturalWidth ? sprites[name] : null;
}
// The picture an enemy type is shown with when it has no sprite: the library's portrait, or (an enemy from a game mod)
// the Compendium picture its mod's build made on this PC. A custom enemy: its base's.
function portraitSrc(name) {
  const base = baseOf(name);
  if (ceIsMod(base)) { const b = ceBaseInfo(base); return b && b.picture ? '/api/mod_enemy/picture?thumb=1&base=' + encodeURIComponent(base) : null; }   // (cropped to its art)
  const file = S.index && S.index.portraits && S.index.portraits[base];
  return file ? '/library/portraits/' + file : null;
}
// In-game enemy sprites (library/sprites, from tools/extract_sprites.py): an idle-loop strip per enemy, drawn
// at 1 world px per sprite px with meta.origin on the spawn point; the portrait is the fallback.
const SPR = { index: null, meta: {}, thumbs: {}, timer: 0, catalogTimer: 0 };
function loadSpriteIndex() {
  fetch('/library/sprites/index.json').then((r) => (r.ok ? r.json() : {})).catch(() => ({}))
    .then((ix) => { SPR.index = ix; draw(); if (S.index) renderCatalog(); });
}
function enemySprite(name) {
  if (typeof name === 'string' && name[0] === '@') { const c = customOf(name); return c ? (c.own ? ceOwnSprite(c) : ceSprite(c.base, c)) : null; }
  if (ceIsMod(name)) return modSprite(name);
  const ix = SPR.index;
  if (!ix || !ix[name]) return null;
  if (!(name in SPR.meta)) {
    SPR.meta[name] = null;   // loading
    fetch('/library/sprites/' + ix[name]).then((r) => r.json()).then((m) => {
      const im = new Image();
      im.onload = () => {
        m.im = im; m.total = m.durations.reduce((a, b) => a + b, 0);
        SPR.meta[name] = m; draw();
        clearTimeout(SPR.catalogTimer); SPR.catalogTimer = setTimeout(renderCatalog, 100);
      };
      im.src = '/library/sprites/' + m.image + (m.v ? '?v=' + m.v : '');   // (v changes with the picture: no stale cached copy)
    }).catch(() => {});
  }
  return SPR.meta[name];
}
// A game mod enemy's sprite, drawn by the server from its kit's sprite files (/api/mod_enemy/sprite), once per base
// while its kit is listed (custom_enemy_bases "installed"); without one (no kit, or it can't be drawn) its picture is
// used, cropped to its art.
function modSprite(base) {
  const b = ceBaseInfo(base);
  if (!b || !b.installed) return null;
  const key = 'mod|' + base;
  if (!(key in SPR.meta)) {
    SPR.meta[key] = null;   // loading (or none)
    fetch('/api/mod_enemy/sprite?base=' + encodeURIComponent(base)).then((r) => (r.ok ? r.json() : null)).then((m) => {
      if (!m || !m.image_data) return;
      const im = new Image();
      im.onload = () => {
        m.im = im; m.total = m.durations.reduce((a, c) => a + c, 0);
        SPR.meta[key] = m; draw();
        clearTimeout(SPR.catalogTimer); SPR.catalogTimer = setTimeout(renderCatalog, 100);
      };
      im.src = m.image_data;
    }).catch(() => {});
  }
  return SPR.meta[key];
}
function spriteFrame(m, now) {
  if (m.frames < 2 || !m.total) return 0;
  let t = now % m.total, f = 0;
  while (t >= m.durations[f]) t -= m.durations[f++];
  return f;
}
// Data URL of a sprite's first frame for list thumbnails (null until loaded).
function spriteThumb(name) {
  const cu = customOf(name), edited = cu && ceArtEdited(ceLook(cu));
  const tk = cu ? (edited ? ceLookKey(cu) : cu.base) : name;   // (a custom enemy: by its look)
  if (tk in SPR.thumbs) return SPR.thumbs[tk];
  const m = enemySprite(name);
  if (!m || !m.im || (edited && !CE.sprites[ceLookKey(cu)])) return null;
  const c = document.createElement('canvas');
  c.width = m.w; c.height = m.h;
  c.getContext('2d').drawImage(m.im, 0, 0, m.w, m.h, 0, 0, m.w, m.h);
  return (SPR.thumbs[tk] = c.toDataURL());
}
// Gimmick pictures (library/sprites/gimmicks, from tools/extract_gimmick_sprites.py): one per type, or one per look
// where a parameter word picks it (chest style, moving-floor look, candle style, wall picture…). Static frames.
const GSPR = { index: null, meta: {}, thumbs: {} };
function loadGimmickSprites() {
  fetch('/library/sprites/gimmicks/index.json').then((r) => (r.ok ? r.json() : {})).catch(() => ({}))
    .then((ix) => { GSPR.index = ix; draw(); if (S.index) renderCatalog(); });
}
function gimmickSpriteFile(name, params) {   // the picture file for this type and settings
  const e = GSPR.index && GSPR.index[name];
  if (!e) return null;
  if ((name === 'attackBreakWall' || name === 'eraseWall') && params !== undefined) {   // word 0: the picture pack (a DLC's, or 0)
    const pack = hexWords(params || '')[0] | 0;   // (a DLC not installed, or a library from before DLC packs: no picture)
    if (pack !== 0 && !(e.words && e.variants && Object.keys(e.variants).some((k) => k.startsWith(pack + ',')))) return null;
    if (pack !== 0 && e.words && e.variants && !e.variants[pack + ',' + (hexWords(params || '')[1] | 0)]) return null;   // (that DLC has no such picture)
  }
  if (!e.variants || params === undefined) return e.file;
  if (e.words) {   // two words pick the look (candle: mount, style), as the game reads them
    const w = hexWords(params || ''), v = e.words.map((k, j) => { const x = w[k] | 0; return e.max[j] !== null && (x < 0 || x > e.max[j]) ? 0 : x; });
    return e.variants[v.join(',')] || e.variants[[...v.slice(0, -1), 0].join(',')] || e.file;
  }
  return e.variants[String(hexWords(params || '')[e.word] | 0)] || e.file;
}
function gimmickSprite(name, params) {
  const own = ownWallUse(name, params);   // (the level's own wall picture)
  if (own) return ownWallSprite(own.kind, own.n);
  const file = gimmickSpriteFile(name, params);
  if (!file) return null;
  if (!(file in GSPR.meta)) {
    GSPR.meta[file] = null;   // loading
    fetch('/library/sprites/gimmicks/' + file).then((r) => r.json()).then((m) => {
      const im = new Image();
      im.onload = () => { m.im = im; m.total = 0; GSPR.meta[file] = m; draw(); clearTimeout(SPR.catalogTimer); SPR.catalogTimer = setTimeout(renderCatalog, 100); };
      im.src = '/library/sprites/gimmicks/' + m.image + (m.v ? '?v=' + m.v : '');
    }).catch(() => {});
  }
  const m = GSPR.meta[file];
  return m && m.im ? m : null;
}
function gimmickThumb(name, params) {   // data URL of a type's picture (its look for these params), at most 40 px
  const m = gimmickSprite(name, params);
  if (!m) return null;
  if (m.image in GSPR.thumbs) return GSPR.thumbs[m.image];
  const s = Math.min(1, 40 / Math.max(m.w, m.h)), c = document.createElement('canvas');
  c.width = Math.max(1, Math.round(m.w * s)); c.height = Math.max(1, Math.round(m.h * s));
  c.getContext('2d').drawImage(m.im, 0, 0, m.w, m.h, 0, 0, c.width, c.height);
  return (GSPR.thumbs[m.image] = c.toDataURL());
}
// Moving floor route: its points are the platform's top-centre; back and forth with a negative speed starts at the
// last point (docs/research/WATER_ARMC02_LEDGES.md).
function moveFloorPath(o) {
  const w = hexWords(o.params || ''), pts = [];
  for (let k = 5; k + 1 < w.length; k += 2) pts.push([(w[k] << 16) >> 16, (w[k + 1] << 16) >> 16]);
  const loop = (w[1] | 0) !== 0, speed = w[3] | 0;
  return { pts, loop, speed, start: pts.length && speed < 0 && !loop ? pts.length - 1 : 0 };
}
// A moving floor route the game cannot follow (next point 8239CA60, move loop 8239C2D0): with no points it reads an
// empty list (loop with speed > 0, back and forth with speed < 0); with one point a loop (or back and forth with
// speed < 0) never ends or reads past it; points all on one spot make every leg 0 long and the move loop never ends.
function moveFloorRouteProblem(w) {
  const speed = w[3] | 0, loop = (w[1] | 0) !== 0;
  if (!speed) return '';
  const pts = [];
  for (let k = 5; k + 1 < w.length; k += 2) pts.push(`${(w[k] << 16) >> 16},${(w[k + 1] << 16) >> 16}`);
  if (!pts.length && ((loop && speed > 0) || (!loop && speed < 0))) return 'No path points, and with this path and speed the game reads an empty route (likely a crash): add points, or set the speed to 0.';
  if (pts.length === 1 && loop) return 'One path point with a loop: the game never finishes the move (it freezes): add a second point.';
  if (pts.length === 1 && speed < 0) return 'One path point, going back with a negative speed: the game reads past the route (a garbage spot or a crash): add a second point.';
  if (pts.length > 1 && new Set(pts).size === 1) return 'All path points are the same spot: every move is 0 long and the game never finishes it (it freezes).';
  return '';
}
// Where a gimmick shows and acts. Stage-wide ones (placed at 0,0) act elsewhere: a moving floor on its route, the
// lift, drawbridge and Chapter 1's sluice at places built into the game.
const ELEVATOR_SHAFTS = [{ x: 2616, top: 224, bottom: 1744, start: 224 }, { x: 3256, top: 1200, bottom: 1728, start: 1728 }];
function gimmickPos(o) {
  const n = baseName(fullName(o));
  if (n === 'moveFloor' || n === 'moveFloor2') {
    const p = moveFloorPath(o);
    if (p.pts.length) return { x: p.pts[p.start][0], y: p.pts[p.start][1] };
  }
  if (!o.x && !o.y) {
    if (n === 'elevator') { const s = ELEVATOR_SHAFTS[(hexWords(o.params || '')[0] | 0) === 1 ? 1 : 0]; return { x: s.x, y: s.start }; }
    if (n === 'drawBridge') return { x: 1383, y: 1192 };
    if (n === 'sluice') return { x: 1360, y: 1568 };
    if (n === 'sluiceWater') return { x: (SLUICE_POOLS[0].x0 + SLUICE_POOLS[0].x1) / 2, y: SLUICE_POOLS[0].y1 };
  }
  return { x: GY(o.x), y: GY(o.y) };
}
// The game rounds some spots to the nearest 16 px (8 rounds down), e.g. a cell grid's corner.
// A setting read as the game does: n or more (or negative, as it compares unsigned) acts as 0.
function inRange(v, n) { return (v >>> 0) < n ? v >>> 0 : 0; }
function snap16(v) { const r = v % 16; return r <= 8 ? v - r : v - r + 16; }   // (the game's remainder: negative below 0)
// Pictures the game draws mirrored from a setting: a chest's word 1, gearobj's word 1 (only exactly 1).
function gimmickFlip(o) {
  const n = baseName(fullName(o)), w = hexWords(o.params || '');
  return n === 'treasureBox' ? (w[1] | 0) !== 0 : n === 'gearobj' ? (w[1] | 0) === 1 : false;
}
// Screen-independent icon box (world px) for drawing and picking.
function iconBox(e) {
  if (e.kind === 'enemy' || e.kind === 'spawner') {
    const cx = e.kind === 'spawner' ? (e.x + e.x2) / 2 : e.x, by = e.kind === 'spawner' ? Math.max(e.y, e.y2) : e.y;
    const spr = enemySprite(e.label);
    if (spr) {
      // Set-file facing: x bit 0 set = facing right; the art faces spr.faces when drawn unmirrored.
      const flip = (e.facing === 1) !== (spr.faces === 'right');
      const ox = flip ? spr.w - spr.origin[0] : spr.origin[0];
      return { x: Math.round(cx) - ox, y: by - spr.origin[1], w: spr.w, h: spr.h, im: null, spr, flip };
    }
    const im = sprite(e.label);
    const h = SPRITE_H, w = im ? h * im.naturalWidth / im.naturalHeight : 40;
    return { x: cx - w / 2, y: by - h, w, h, im };
  }
  if (e.kind === 'player') { const im = sprite('_player'); return { x: e.x - 14, y: e.y - 36, w: 28, h: 36, im }; }
  if (e.kind === 'gimmick') {
    const o = place().gimmicks[e.i], at = o ? gimmickPos(o) : { x: e.x, y: e.y }, spr = o && gimmickSprite(e.label, o.params);
    if (spr) {
      const w = hexWords(o.params || '');
      if (e.label === 'cellController') {   // its grid of blocks, from its spot rounded to 16 px (init 82388330)
        const s = [32, 64, 128][(w[0] >>> 0) % 3], x0 = snap16(at.x), y0 = snap16(at.y), cols = Math.max(0, w[1] | 0), rows = Math.max(0, w[2] | 0);
        return { x: x0, y: y0, w: Math.max(16, cols * s), h: Math.max(16, rows * s), im: null, spr, flip: false, at, cells: { x0, y0, s, cols, rows } };
      }
      if (e.label === 'rotateNeedle') return { x: at.x - 80, y: at.y - 80, w: 160, h: 160, im: null, spr, flip: false, at, needle: w };
      const flip = gimmickFlip(o);
      let ox = flip ? spr.w - spr.origin[0] : spr.origin[0], ax = Math.round(at.x), ay = Math.round(at.y);
      if (e.label === 'attackBreakWall') { ax = at.x - at.x % 16; ay = at.y - at.y % 16; }   // (drawn at its spot rounded down to 16 px)
      if (e.label === 'bossDoor') ox = 0;   // (the door spans x .. x + 16)
      const y = e.label === 'bossDoor' && (w[0] | 0) === 1 ? ay : ay - spr.origin[1];   // (on the ceiling: hangs from its spot)
      const alpha = (e.label === 'treasureBox' && (w[0] | 0) === 4) || (e.label === 'footBreakFloor' && inRange(w[0], 3) !== (w[0] >>> 0)) ||
                    e.label === 'attackSwitch' || e.label === 'searchSwitch' ? 0.45   // (boss chest appears later; a floor set to none; invisible in game)
                    : e.label === 'eraseWall' ? 0.6 : 1;   // (a hidden wall's picture covers the room behind it: both stay visible)
      return { x: ax - ox, y, w: spr.w, h: spr.h, im: null, spr, flip, at, alpha };
    }
    return { x: at.x - 12, y: at.y - 12, w: 24, h: 24, im: null, at };
  }
  return { x: e.x - 12, y: e.y - 12, w: 24, h: 24, im: null };
}
// Routes and reach of the gimmicks that move (moving floors, the lift, the sluice's water), under the pictures.
// Returns their labels, which drawEntities writes last so no picture covers them.
// Walls whose picture is made to look like the stage around them get a dashed outline on the map: hidden walls (blue,
// also drawn see-through) and breakable walls (orange).
const WALL_OUTLINE = { eraseWall: '#4f9dff', attackBreakWall: '#ff9f43' };
// ---- A level's own pictures for hidden and breakable walls (hodlib/ownwalls.py). project.own_walls = {ewall: [...],
// bwall: [...]}, entry N = {image: file in projects/assets, cells: {w, h, bg, fg} (the painting it was made from)};
// a wall whose picture pack (word 0) is -1 uses the level's own picture number word 1. Building the level writes them
// into its package as the game's ewall/bwall<package>_<NN>.dds and points the walls there.
const WALL_KIND = { eraseWall: 'ewall', attackBreakWall: 'bwall' };
const OWN_WALL_CELLS = 64;   // (pictures per kind; cells per side: 1024 px, ownwalls.MAX_SIDE)
function ownWalls(kind) { const o = (S.project && S.project.own_walls) || {}; return Array.isArray(o[kind]) ? o[kind] : []; }
function ownWallUse(name, params) {   // {kind, n} when this wall uses the level's own picture n
  const kind = WALL_KIND[baseName(name || '')];
  if (!kind || params === undefined) return null;
  const w = hexWords(params || '');
  return (w[0] | 0) === -1 ? { kind, n: w[1] | 0 } : null;
}
const OWNPIC = {};
function ownWallSprite(kind, n) {
  const e = ownWalls(kind)[n];
  if (!e || !e.image) return null;
  const key = e.image;
  if (!(key in OWNPIC)) {
    OWNPIC[key] = null;   // loading
    const im = new Image();
    im.onload = () => { OWNPIC[key] = { im, w: im.width, h: im.height, origin: [0, 0], frames: 1, durations: [0], total: 0, image: 'own:' + key }; draw(); };
    im.onerror = () => status(`The level's own wall picture ${key} can't be loaded (is it still in projects/assets?): a painted one is see-through in the game, Play and Install stop at another`, true);
    im.src = '/assets/' + encodeURIComponent(key);
  }
  return OWNPIC[key];
}
function ownWallsUsed(p) {   // (a wall using one: pictures no wall uses don't make the level newer, ownwalls.used)
  return PLACE_MODES.some((m) => (((p || {})[m] || {}).gimmicks || []).some((g) => ownWallUse(g.name, g.params)));
}

function drawGimmickPaths(ctx, z) {
  const g = place().gimmicks, labels = [], label = (text, x, y, force) => labels.push({ text, x, y, force, color: '#bfefff' });
  const arrow = (x0, y0, x1, y1, col) => {
    const a = Math.atan2(y1 - y0, x1 - x0), L = 7 / z, mx = (x0 + x1) / 2, my = (y0 + y1) / 2;
    ctx.fillStyle = col; ctx.beginPath(); ctx.moveTo(mx + L * Math.cos(a), my + L * Math.sin(a));
    ctx.lineTo(mx - L * Math.cos(a - 0.5), my - L * Math.sin(a - 0.5)); ctx.lineTo(mx - L * Math.cos(a + 0.5), my - L * Math.sin(a + 0.5));
    ctx.closePath(); ctx.fill();
  };
  g.forEach((o, i) => {
    const n = baseName(fullName(o)), sel = S.sel && S.sel.kind === 'gimmick' && S.sel.i === i;
    if (n === 'moveFloor' || n === 'moveFloor2') {
      const path = moveFloorPath(o), pts = path.pts;
      if (pts.length < 2) return;
      const spr = gimmickSprite(n, o.params), col = sel ? '#ffffff' : 'rgba(110,215,255,.9)';
      if (spr) {
        ctx.globalAlpha = sel ? 0.55 : 0.3;
        pts.forEach(([x, y], k) => { if (k !== path.start) ctx.drawImage(spr.im, 0, 0, spr.w, spr.h, x - spr.origin[0], y - spr.origin[1], spr.w, spr.h); });
        ctx.globalAlpha = 1;
      }
      const mid = (spr ? spr.h : 16) / 2, seq = path.loop ? [...pts, pts[0]] : pts;
      ctx.strokeStyle = col; ctx.lineWidth = (sel ? 2 : 1.5) / z; ctx.setLineDash([6 / z, 4 / z]);
      ctx.beginPath(); seq.forEach(([x, y], k) => (k ? ctx.lineTo(x, y + mid) : ctx.moveTo(x, y + mid))); ctx.stroke(); ctx.setLineDash([]);
      let len = 0;
      for (let k = 1; k < seq.length; k++) {
        const [x0, y0] = seq[k - 1], [x1, y1] = seq[k];
        len += Math.hypot(x1 - x0, y1 - y0);
        if (Math.hypot(x1 - x0, y1 - y0) * z > 28) {
          arrow(x0, y0 + mid, x1, y1 + mid, col);
          if (!path.loop) arrow(x1, y1 + mid, x0, y0 + mid, col);   // back and forth: both ways
        }
      }
      const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1]), dx = Math.max(...xs) - Math.min(...xs), dy = Math.max(...ys) - Math.min(...ys);
      const what = pts.length === 2 && !path.loop ? (dy === 0 ? `↔ ${dx} px` : dx === 0 ? `↕ ${dy} px` : `${Math.round(len)} px`) : `${path.loop ? 'loop ' : ''}${Math.round(len)} px`;
      const secs = path.speed ? ` · ${(len / Math.abs(path.speed)).toFixed(1)} s${path.loop ? ' round' : ' each way'}` : ' · still';
      if (z >= 0.3 || sel) label(what + secs, Math.min(...xs) + (spr ? spr.w / 2 : 16) + 4 / z, Math.min(...ys) - 4 / z, sel);
    } else if (n === 'elevator' && !o.x && !o.y) {
      const s = ELEVATOR_SHAFTS[(hexWords(o.params || '')[0] | 0) === 1 ? 1 : 0], spr = gimmickSprite(n, o.params);
      ctx.strokeStyle = sel ? '#ffffff' : 'rgba(110,215,255,.9)'; ctx.lineWidth = 1.5 / z; ctx.setLineDash([6 / z, 4 / z]);
      ctx.beginPath(); ctx.moveTo(s.x, s.top); ctx.lineTo(s.x, s.bottom); ctx.stroke(); ctx.setLineDash([]);
      const other = s.start === s.top ? s.bottom : s.top;
      if (spr) { ctx.globalAlpha = 0.3; ctx.drawImage(spr.im, 0, 0, spr.w, spr.h, s.x - spr.origin[0], other - spr.origin[1], spr.w, spr.h); ctx.globalAlpha = 1; }
      if (z >= 0.3 || sel) label(`lift ↕ ${s.bottom - s.top} px (on: down, off: up)`, s.x + 52, (s.top + s.bottom) / 2, sel);
    } else if (n === 'sluiceWater' && !o.x && !o.y) {
      const [a, b] = SLUICE_POOLS;
      ctx.fillStyle = 'rgba(70,150,255,.22)'; ctx.fillRect(a.x0, a.y0, a.x1 - a.x0, a.y1 - a.y0);
      ctx.strokeStyle = sel ? '#ffffff' : 'rgba(110,190,255,.9)'; ctx.lineWidth = 1.5 / z;
      ctx.strokeRect(a.x0, a.y0, a.x1 - a.x0, a.y1 - a.y0);
      ctx.setLineDash([6 / z, 4 / z]); ctx.strokeRect(b.x0, b.y0, b.x1 - b.x0, b.y1 - b.y0); ctx.setLineDash([]);
      if (z >= 0.3 || sel) { label('water (full)', a.x0 + 4 / z, a.y0 + 14 / z, sel); label('fills when the sluice opens', b.x0 + 4 / z, b.y0 + 14 / z, sel); }
    }
    drawSettingGuides(ctx, z, o, n, sel, label);
  });
  return labels;
}
// What a gimmick's settings point at, always on the map (faint; bright when selected): warp destinations, mirror
// pairs, prize spots, light beams, clutter boxes, trap zones, a wall's own hit box, a DLC candle's glow.
function drawSettingGuides(ctx, z, o, n, sel, label) {
  const w = hexWords(o.params || ''), at = gimmickPos(o), here = !!(o.x || o.y);
  const col = sel ? '#ffffff' : 'rgba(200,170,255,.75)';
  const dash = (on) => ctx.setLineDash(on ? [6 / z, 4 / z] : []);
  const marker = (x, y) => { ctx.beginPath(); ctx.arc(x, y, 7 / z, 0, Math.PI * 2); ctx.stroke(); ctx.beginPath(); ctx.moveTo(x - 4 / z, y); ctx.lineTo(x + 4 / z, y); ctx.moveTo(x, y - 4 / z); ctx.lineTo(x, y + 4 / z); ctx.stroke(); };
  const link = (x, y, text) => {
    ctx.strokeStyle = col; ctx.lineWidth = (sel ? 2 : 1.25) / z;
    if (here) { dash(true); ctx.beginPath(); ctx.moveTo(at.x, at.y); ctx.lineTo(x, y); ctx.stroke(); dash(false); }
    marker(x, y);
    if (z >= 0.3 || sel) label(text, x + 9 / z, y - 6 / z, sel);
  };
  const rect = (x1, y1, x2, y2, text, fill) => {
    const x = Math.min(x1, x2), y = Math.min(y1, y2), bw = Math.abs(x2 - x1), bh = Math.abs(y2 - y1);
    if (fill) { ctx.fillStyle = fill; ctx.fillRect(x, y, bw, bh); }
    ctx.strokeStyle = col; ctx.lineWidth = (sel ? 2 : 1.25) / z; dash(true); ctx.strokeRect(x, y, bw, bh); dash(false);
    if (text && (z >= 0.3 || sel)) label(text, x + 4 / z, y + 13 / z, sel);
  };
  if (n === 'warpFrame' && w.length >= 4) link(w[2] | 0, w[3] | 0, 'warp to');
  else if (n === 'warpMirror' && w.length >= 2 && inRange(w[2], 3)) link(w[0] | 0, w[1] | 0, inRange(w[2], 3) === 2 ? 'mirror ⇄' : 'mirror →');
  else if (n === 'searchSwitch' && w.length >= 7 && w[4]) link(w[5] | 0, w[6] | 0, 'prize');
  else if (n === 'light' && here) {   // the beam: straight up, or tilted either side (its warp frames sit on it)
    const tilt = (w[0] | 0) ? wordFloat(w[1] || 0) : 0, L = 140;
    ctx.strokeStyle = sel ? 'rgba(255,240,170,.95)' : 'rgba(255,240,170,.5)'; ctx.lineWidth = (sel ? 2 : 1.25) / z; dash(true);
    for (const s of tilt ? [-1, 1] : [0]) {
      const a = (s * tilt * Math.PI) / 180;
      ctx.beginPath(); ctx.moveTo(at.x, at.y); ctx.lineTo(at.x + Math.sin(a) * L, at.y - Math.cos(a) * L); ctx.stroke();
    }
    dash(false);
  } else if (n === 'diffusionFloor') {
    for (let k = 0; k + 5 <= w.length; k += 5) rect(w[k + 1] | 0, w[k + 2] | 0, w[k + 3] | 0, w[k + 4] | 0, ['papers', 'gems', 'breads', 'candies'][Math.min(3, w[k] >>> 0)], 'rgba(200,170,255,.08)');
  } else if (['ceilingEgypt', 'ceilingGuillotine', 'ceilingPocky'].includes(n) && (w[0] | 0) === 2 && w.length >= 5) {
    rect(w[1] | 0, w[2] | 0, w[3] | 0, w[4] | 0, 'drops when a player is here', 'rgba(255,90,90,.08)');
  } else if (n === 'snow' && (w[0] | 0) === 1 && w.length >= 4) {
    rect(at.x, at.y, at.x + (w[2] | 0), at.y + (w[3] | 0), 'snow', 'rgba(255,255,255,.06)');
  } else if (n === 'attackBreakWall' && w.length >= 7 && (w[3] | 0) < (w[5] | 0) && (w[4] | 0) < (w[6] | 0)) {
    const bx = at.x - at.x % 16, by = at.y - at.y % 16;
    rect(bx + (w[3] | 0), by + (w[4] | 0), bx + (w[5] | 0), by + (w[6] | 0), sel ? 'hit box' : '');
  } else if (n === 'candleDlc' && (w[5] | 0) > 0) drawGlows(ctx, [[at.x, at.y]], w[5] | 0);
}
// A cellController's blocks: one cell picture centred in each slot of its grid (as the game places them).
function drawCellGrid(ctx, m, c) {
  const n = Math.min(c.cols * c.rows, 4000);   // (a huge grid: the first rows, enough to see it)
  for (let k = 0; k < n; k++) {
    const cx = c.x0 + (k % c.cols) * c.s + c.s / 2, cy = c.y0 + Math.floor(k / c.cols) * c.s + c.s / 2;
    ctx.drawImage(m.im, 0, 0, m.w, m.h, cx - c.s / 2, cy - c.s / 2, c.s, c.s);   // (each cell fills its slot, as the game's cell table sizes it)
  }
  if (!n) { ctx.globalAlpha = 0.5; ctx.drawImage(m.im, 0, 0, m.w, m.h, c.x0, c.y0, m.w, m.h); ctx.globalAlpha = 1; }   // (no rows or columns yet)
}
// rotateNeedle: each spoke (word 2 on, up to 4; type 3 is an empty slot) turned around the hub, spread evenly from
// the start angle (word 0, degrees).
function drawNeedleSpokes(ctx, hub, at, w) {
  const n = Math.min(4, Math.max(0, w.length - 2)), start = wordFloat(w[0] || 0);
  if (!n) { ctx.globalAlpha = 0.4; ctx.drawImage(hub.im, 0, 0, hub.w, hub.h, at.x - hub.origin[0], at.y - hub.origin[1], hub.w, hub.h); ctx.globalAlpha = 1; return; }   // (no blades: nothing in the game)
  for (let i = 0; i < n; i++) {
    const t = w[2 + i] | 0;
    const sp = gimmickSprite('rotateNeedle.spoke', wordsHex([0, 0, t])) || hub;   // (type 3: the game draws its stub)
    ctx.save(); ctx.translate(at.x, at.y); ctx.rotate(((start + (i * 360) / n) * Math.PI) / 180);
    ctx.drawImage(sp.im, 0, 0, sp.w, sp.h, -sp.origin[0], -sp.origin[1], sp.w, sp.h);
    ctx.restore();
  }
}
// Candle glows: the game's light texture, centred on each spot, r = its half-size (px), added as light. The game tints
// it with vertex colour 0xFFB440xx (R 255, G 180, B 64; the low byte, opacity, flickers: candle draw 82381C10).
let glowTinted = null;
function drawGlows(ctx, spots, r) {
  const g = gimmickSprite('candle.glow');
  if (!g || !r) return;
  if (!glowTinted || glowTinted.src !== g.im) {   // (the white texture once multiplied by the glow colour)
    const c = document.createElement('canvas'); c.width = g.w; c.height = g.h;
    const x = c.getContext('2d');
    x.drawImage(g.im, 0, 0, g.w, g.h, 0, 0, g.w, g.h);
    x.globalCompositeOperation = 'multiply'; x.fillStyle = 'rgb(255,180,64)'; x.fillRect(0, 0, g.w, g.h);
    x.globalCompositeOperation = 'destination-in'; x.drawImage(g.im, 0, 0, g.w, g.h, 0, 0, g.w, g.h);
    glowTinted = { src: g.im, c };
  }
  ctx.save(); ctx.globalCompositeOperation = 'lighter'; ctx.globalAlpha = 0.85;
  for (const [x, y] of spots) ctx.drawImage(glowTinted.c, 0, 0, g.w, g.h, x - r, y - r, 2 * r, 2 * r);
  ctx.restore();
}
// Labels go on last, over every picture. One that would overlap a label already written is left out (hover or select
// its object to see it), so a row of the same enemy shows one name instead of a smear. Order: the selected / hovered
// object's, then routes, then the rest.
function drawLabels(ctx, z, items) {
  ctx.font = `${11 / z}px sans-serif`; ctx.lineWidth = 3 / z; ctx.strokeStyle = '#000';
  const put = [], h = 11 / z, pad = 2 / z;
  for (const l of [...items.filter((l) => l.force), ...items.filter((l) => !l.force)]) {
    const w = ctx.measureText(l.text).width, r = [l.x - pad, l.y - h + pad, l.x + w + pad, l.y + 3 / z];
    if (!l.force && put.some((q) => r[0] < q[2] && r[2] > q[0] && r[1] < q[3] && r[3] > q[1])) continue;
    put.push(r);
    ctx.fillStyle = l.color || '#fff';
    ctx.strokeText(l.text, l.x, l.y); ctx.fillText(l.text, l.x, l.y);
  }
}
function drawEntities(ctx, z) {
  const ents = entities(), r = Math.max(5, 7 / z);
  let pathLabels = [];
  if (layerVisible('gimmicks')) {
    pathLabels = drawGimmickPaths(ctx, z);
    ctx.lineWidth = 1.5 / z;
    const g = place().gimmicks;
    g.forEach((o, i) => {
      const pi = depthOf(o.name) ? parentIndex(g, i) : -1;   // (where the game links it)
      if (pi >= 0 && !inTray(g[pi]) && !inTray(o)) {
        const pp = gimmickPos(g[pi]), cp = gimmickPos(o);   // (stage-wide ones: where they act, not 0,0)
        ctx.lineWidth = 1.5 / z;
        ctx.strokeStyle = 'rgba(232,184,74,.8)'; ctx.setLineDash([4 / z, 3 / z]);
        ctx.beginPath(); ctx.moveTo(pp.x, pp.y); ctx.lineTo(cp.x, cp.y); ctx.stroke(); ctx.setLineDash([]);
        const a = Math.atan2(cp.y - pp.y, cp.x - pp.x), L = 10 / z;
        ctx.beginPath(); ctx.moveTo(cp.x, cp.y);
        ctx.lineTo(cp.x - L * Math.cos(a - 0.4), cp.y - L * Math.sin(a - 0.4));
        ctx.lineTo(cp.x - L * Math.cos(a + 0.4), cp.y - L * Math.sin(a + 0.4));
        ctx.closePath(); ctx.fillStyle = '#e8b84a'; ctx.fill();
      }
    });
  }
  // Gimmicks drawn with their pictures show their name only when selected or under the mouse (no label clutter).
  // Enemies show their common name, with the internal one too from 75 % zoom (or when selected or under the mouse).
  const hov = hover && !drag ? hitTest(hover) : null;
  const named = (e, sel) => sel || (hov && hov.kind === e.kind && hov.i === e.i);
  const now = performance.now(), vw = view.width / z, vh = view.height / z;
  const offView = ctx.canvas !== view;   // drawing into another canvas (whole-level picture): draw every sprite
  const labels = pathLabels, label = (e, box, selected) => {   // (only for objects in or near the view)
    if (!offView && !(box.x + box.w + 260 / z > S.ox && box.x < S.ox + vw && box.y + box.h + 20 / z > S.oy && box.y - 20 / z < S.oy + vh)) return;
    const force = !!named(e, selected), en = e.kind === 'enemy' || e.kind === 'spawner';
    const text = !en ? e.label : force || z >= 0.75 ? enemyLabel(e.label) : enemyName(e.label) || e.label;
    labels.push({ text, x: box.x + box.w + 2 / z, y: box.y + 10 / z, force });
  };
  ctx.font = `${11 / z}px sans-serif`;
  let nextTick = Infinity;   // ms until the next idle-animation frame change among the visible sprites
  for (const e of ents) {
    if (e.tray) continue;   // (listed in the stage-wide tray)
    const selected = (S.sel && S.sel.kind === e.kind && S.sel.i === e.i) || multiHas(e);
    const box = iconBox(e);
    if (box.spr) {
      const m = box.spr;
      const onScreen = offView || (box.x < S.ox + vw && box.x + box.w > S.ox && box.y < S.oy + vh && box.y + box.h > S.oy);
      const f = spriteFrame(m, now);
      if (onScreen && !offView && m.frames > 1) {
        let t = now % m.total;
        for (let i = 0; i <= f; i++) t -= m.durations[i];
        nextTick = Math.min(nextTick, -t);
      }
      if (e.kind === 'spawner') {
        ctx.fillStyle = KIND_COLOR.spawner + '33';
        ctx.strokeStyle = selected ? '#fff' : KIND_COLOR.spawner;
        ctx.lineWidth = (selected ? 3 : 1.5) / z;
        ctx.fillRect(e.x, e.y, e.x2 - e.x, Math.max(e.y2 - e.y, 4));
        ctx.strokeRect(e.x, e.y, e.x2 - e.x, Math.max(e.y2 - e.y, 4));
      }
      if (onScreen) {
        if (box.cells) drawCellGrid(ctx, m, box.cells);
        else if (box.needle) drawNeedleSpokes(ctx, m, box.at, box.needle);
        else if (!(e.kind === 'gimmick' && WALL_OUTLINE[e.label] && !$('show-wallpics').checked)) {   // (Wall pictures hidden: outline only)
          ctx.save();
          ctx.globalAlpha = e.kind === 'spawner' ? 0.6 : box.alpha || 1;
          ctx.translate(box.flip ? box.x + box.w : box.x, box.y);
          if (box.flip) ctx.scale(-1, 1);
          ctx.drawImage(m.im, f * m.w, 0, m.w, m.h, 0, 0, m.w, m.h);
          ctx.restore();
        }
        if (m.glows) drawGlows(ctx, m.glows.map(([gx, gy]) => [box.flip ? box.x + box.w - gx : box.x + gx, box.y + gy]), m.glow_r);
        if (e.kind === 'gimmick' && WALL_OUTLINE[e.label] && !selected) {   // (their pictures blend into the stage: where they are)
          ctx.save(); ctx.strokeStyle = WALL_OUTLINE[e.label]; ctx.lineWidth = 1.5 / z; ctx.setLineDash([6 / z, 4 / z]);
          ctx.strokeRect(box.x, box.y, box.w, box.h); ctx.restore();
          labels.push({ text: e.label === 'eraseWall' ? 'hidden wall' : 'breakable', x: box.x, y: box.y - 3 / z, force: false, color: WALL_OUTLINE[e.label] });
        }
        const hiddenWarp = e.kind === 'gimmick' && e.label === 'warpMirror' && warpHidden(place().gimmicks[e.i] || {});
        if (hiddenWarp) {   // (drawn here, not in the game)
          ctx.save(); ctx.strokeStyle = '#c070ff'; ctx.lineWidth = 1.5 / z; ctx.setLineDash([6 / z, 4 / z]);
          ctx.strokeRect(box.x, box.y, box.w, box.h); ctx.restore();
          labels.push({ text: hiddenWarp, x: box.x, y: box.y - 3 / z, force: false, color: '#c070ff' });
        }
        if (e.kind === 'gimmick' && e.label === 'treasureBox') {
          const st = hexWords((place().gimmicks[e.i] || {}).params || '')[0] | 0;
          if (st === 6 || st === 4) labels.push({ text: st === 6 ? 'mimic' : 'boss chest', x: box.x, y: box.y - 3 / z, force: false, color: st === 6 ? '#ff8a80' : '#ffd84f' });
        }
      }
      if (selected) { ctx.lineWidth = 1 / z; ctx.strokeStyle = '#fff'; ctx.strokeRect(box.x, box.y, box.w, box.h); }
      if (e.kind === 'gimmick' ? named(e, selected) : (z >= 0.35 || selected)) label(e, box, selected);
      continue;
    }
    ctx.lineWidth = (selected ? 3 : 1.5) / z;
    if (e.kind === 'spawner') {
      ctx.fillStyle = KIND_COLOR.spawner + '33';
      ctx.strokeStyle = selected ? '#fff' : KIND_COLOR.spawner;
      ctx.fillRect(e.x, e.y, e.x2 - e.x, Math.max(e.y2 - e.y, 4));
      ctx.strokeRect(e.x, e.y, e.x2 - e.x, Math.max(e.y2 - e.y, 4));
    }
    if (box.im) {
      ctx.globalAlpha = e.kind === 'spawner' ? 0.6 : 1;
      ctx.drawImage(box.im, box.x, box.y, box.w, box.h);
      ctx.globalAlpha = 1;
      if (selected) { ctx.strokeStyle = '#fff'; ctx.strokeRect(box.x, box.y, box.w, box.h); }
    } else if (e.kind === 'gimmick') {
      const st = gimmickStyle(e.label);
      ctx.fillStyle = st.color + 'cc';
      ctx.strokeStyle = selected ? '#fff' : '#000';
      ctx.fillRect(box.x, box.y, box.w, box.h);
      ctx.strokeRect(box.x, box.y, box.w, box.h);
      ctx.fillStyle = '#000';
      ctx.font = 'bold 11px sans-serif';
      ctx.textAlign = 'center';
      ctx.fillText(st.glyph, box.x + 12, box.y + 16);
      ctx.textAlign = 'left';
      ctx.font = `${11 / z}px sans-serif`;
    } else {
      ctx.fillStyle = KIND_COLOR[e.kind] + '88';
      ctx.strokeStyle = selected ? '#fff' : KIND_COLOR[e.kind];
      ctx.fillRect(box.x, box.y, box.w, box.h);
      ctx.strokeRect(box.x, box.y, box.w, box.h);
    }
    if (e.kind === 'gimmick' ? named(e, selected) || z >= 1 : (z >= 0.35 || selected)) label(e, box, selected);
  }
  drawRouteHandles(ctx, z); drawPlacementPreview(ctx, z); drawBoxSelect(ctx, z);
  drawLabels(ctx, z, labels);
  if (!offView) syncTray();
  // Idle animations: one timer for the next frame change of any visible sprite (none when nothing animates).
  if (!offView) {
    clearTimeout(SPR.timer);
    // (a view with thousands of enemies takes 100 ms a draw: its idle animations then wait 4 times as long as a draw takes,
    // else they alone keep the page busy; any edit, scroll or mouse move still draws at once)
    if (nextTick < Infinity) SPR.timer = setTimeout(draw, Math.max(16, nextTick + 1, 4 * (performance.now() - now)));
  }
  // setItem pickups sit at absolute positions in its params: show each one, tied to its object.
  for (const [gi, g] of layerVisible('gimmicks') ? place().gimmicks.entries() : []) {
    if (baseName(g.name) !== 'setItem') continue;
    const w = hexWords(g.params || ''), sel = S.sel && S.sel.kind === 'gimmick' && S.sel.i === gi;
    for (let i = 0; i + 2 < w.length; i += 3) {
      const x = w[i] | 0, y = w[i + 1] | 0;
      ctx.strokeStyle = sel ? '#fff' : '#c9a24a88'; ctx.lineWidth = 1 / z;
      ctx.beginPath(); ctx.moveTo(GY(g.x), GY(g.y)); ctx.lineTo(x, y); ctx.stroke();
      ctx.fillStyle = '#c9a24a'; ctx.strokeStyle = '#000';
      ctx.beginPath(); ctx.moveTo(x, y - 5); ctx.lineTo(x + 5, y); ctx.lineTo(x, y + 5); ctx.lineTo(x - 5, y); ctx.closePath();
      ctx.fill(); ctx.stroke();
    }
  }
  // Dracula wakes when a player is in his room and within 192 px horizontally (form 1 intro check).
  const sel = S.sel && getObj(S.sel);
  if (sel && S.sel.kind === 'enemy' && baseOf(sel.name) === 'x1dr00') {   // (his copies too)
    const p = S.project, x = xPx(sel.x), y = Y(sel.y), cx = Math.floor(x / CELL), cy = Math.floor(y / CELL);
    const room = inBounds(cx, cy) ? p.hit[cy * p.width + cx] >> 8 : 0;
    ctx.fillStyle = 'rgba(229,86,109,.16)';
    for (let yy = 0; yy < p.height; yy++) for (let xx = Math.max(0, Math.floor((x - 192) / CELL)); xx <= Math.min(p.width - 1, Math.floor((x + 192) / CELL)); xx++) {
      if ((p.hit[yy * p.width + xx] >> 8) === room) ctx.fillRect(xx * CELL, yy * CELL, CELL, CELL);
    }
    ctx.strokeStyle = 'rgba(229,86,109,.7)'; ctx.lineWidth = 1 / z; ctx.setLineDash([4 / z, 3 / z]);
    ctx.strokeRect(x - 192, 0, 384, p.height * CELL); ctx.setLineDash([]);
  }
  drawBossRooms(ctx, z);
  if (S.linkFrom !== null) {
    const g = place().gimmicks[S.linkFrom];
    if (g) { ctx.strokeStyle = '#fff'; ctx.lineWidth = 3 / z; ctx.beginPath(); ctx.arc(GY(g.x), GY(g.y), r * 1.8, 0, Math.PI * 2); ctx.stroke(); }
  }
}
let hover = null;
function drawCursor(ctx, z) {
  if (!hover) return;
  const cx = Math.floor(hover.x / CELL), cy = Math.floor(hover.y / CELL);
  if (drag && drag.rect) {
    const x0 = Math.min(drag.rect.x0, cx), y0 = Math.min(drag.rect.y0, cy);
    const x1 = Math.max(drag.rect.x0, cx), y1 = Math.max(drag.rect.y0, cy);
    ctx.strokeStyle = '#4fd1ff'; ctx.lineWidth = 2 / z;
    ctx.strokeRect(x0 * CELL, y0 * CELL, (x1 - x0 + 1) * CELL, (y1 - y0 + 1) * CELL);
    return;
  }
  drawArea(ctx, z);
  if (S.tool === 'slope') {
    const p = S.project, hx = Math.max(0, Math.min(p.width, Math.round(hover.x / CELL))), hy = Math.max(0, Math.min(p.height, Math.round(hover.y / CELL)));
    let endPt = [hx, hy];
    if (S.slopeFrom && S.hoverOnMap === false) endPt = null;   // (the pointer is over a panel: no line to it)
    if (S.slopeFrom && endPt && hx !== S.slopeFrom[0]) {
      const r = slopeLine(S.slopeFrom[0], S.slopeFrom[1], hx, hy, slopeOpts());
      endPt = r.end;   // (a line steeper than 45° ends short of the pointer)
      ctx.globalAlpha = 0.75;
      for (const [x, y, v] of r.cells) {
        if (!inBounds(x, y)) continue;   // (not written either)
        const s = SLOPE[v];
        ctx.fillStyle = COLL_COLOR[v] || '#e04040';
        if (s) fillPoly(ctx, slopeEdges(s, x * CELL, y * CELL)); else fillCollCell(ctx, v, x * CELL, y * CELL);
        if (s && s.water) { ctx.fillStyle = COLL_COLOR[0x08]; fillPoly(ctx, slopeOpen(s, x * CELL, y * CELL)); }
      }
      ctx.globalAlpha = 1;
      ctx.strokeStyle = '#fff'; ctx.lineWidth = 1.5 / z; ctx.setLineDash([4 / z, 3 / z]);
      ctx.beginPath(); ctx.moveTo(S.slopeFrom[0] * CELL, S.slopeFrom[1] * CELL); ctx.lineTo(endPt[0] * CELL, endPt[1] * CELL); ctx.stroke(); ctx.setLineDash([]);
    }
    ctx.fillStyle = '#4fd1ff';
    for (const [x, y] of S.slopeFrom ? [S.slopeFrom, endPt].filter(Boolean) : [[hx, hy]]) { ctx.beginPath(); ctx.arc(x * CELL, y * CELL, 4 / z, 0, Math.PI * 2); ctx.fill(); }
    return;
  }
  if (S.tool === 'stamp' && S.brush) {
    const b = S.brush, into = paintInto();
    ctx.globalAlpha = 0.6;
    for (let y = 0; y < b.h; y++) for (let x = 0; x < b.w; x++) {
      const i = y * b.w + x;
      if (into) { const v = (b.useFg && b.fg[i]) || (b.useBg && b.bg[i]); if (v) drawTile(ctx, v, (cx + x) * CELL, (cy + y) * CELL, CELL); continue; }
      if (b.useBg) drawTile(ctx, b.bg[i], (cx + x) * CELL, (cy + y) * CELL, CELL);
      if (b.useFg) drawTile(ctx, b.fg[i], (cx + x) * CELL, (cy + y) * CELL, CELL);
    }
    ctx.globalAlpha = 1;
    ctx.strokeStyle = '#4fd1ff'; ctx.lineWidth = 1.5 / z;
    ctx.strokeRect(cx * CELL, cy * CELL, b.w * CELL, b.h * CELL);
  } else if (['erase', 'collision', 'room', 'rect'].includes(S.tool)) {
    ctx.strokeStyle = '#4fd1ff'; ctx.lineWidth = 1.5 / z;
    ctx.strokeRect(cx * CELL, cy * CELL, CELL, CELL);
  }
}

// ---------------------------------------------------------------- painting
const ROOM_MAX = 65535;   // the editor's room numbers; the export gives the game ids 1-255 (hodlib/roomids.py)
function inBounds(x, y) { return x >= 0 && y >= 0 && x < S.project.width && y < S.project.height; }
// Brush cells carry a tileset slot in their top byte; re-resolve it from the brush's source key so a
// brush made in another project (or before an undo) never points at the wrong tileset.
function rebase(v, ts) { return v ? (((ts << 24) | (v & 0xFFFFFF)) >>> 0) : 0; }
// "Paint into this layer": every brush's tiles go into the active tile layer, whichever layer they were taken from
// (a two-layer brush puts its foreground tile where it has one, else its background tile). null: each to its own.
function paintInto() { return $('t-into').checked && (S.layer === 'fg' || S.layer === 'bg') ? S.layer : null; }
function applyBrushAt(cx, cy, clip) {
  const b = S.brush, p = S.project;
  if (!b) return;
  const into = (b.useFg || b.useBg) ? paintInto() : null;
  const ts = b.source ? tilesetIndex(b.source) + 1 : 0;
  // Area brushes carry their project's tileset keys: map each slot to this project's slot.
  const slots = b.tilesets ? b.tilesets.map((k) => tilesetIndex(k) + 1) : null;
  const cell = (v) => (!v ? 0 : slots ? rebase(v, slots[(v >>> 24) - 1]) : ts ? rebase(v, ts) : v);
  // A room from the game becomes a new room each time it is placed: the smallest room number not in use.
  // The numbers in use are counted once per action (snapshot() forgets them), not for every stamp of a fill.
  let room = 0;
  if (b.freshRoom && b.useRooms && S.locked.has('rooms')) status('The Rooms layer is locked: the room was placed without a room number of its own', true);
  else if (b.freshRoom && b.useRooms) {
    if (!S.roomsUsed) { S.roomsUsed = new Uint8Array(ROOM_MAX + 1); for (const v of p.hit) S.roomsUsed[v >> 8] = 1; }
    for (let r = 1; r <= ROOM_MAX && !room; r++) if (!S.roomsUsed[r]) room = r;
    if (room) S.roomsUsed[room] = 1;
    else status(`All ${ROOM_MAX} room numbers are in use: the room was placed without a room number`, true);
    if (room && S.roomValue === room) {   // the room tool's "+ New room" was this number: offer the next free one
      S.roomValue = 0;
      for (let r = 1; r <= ROOM_MAX && !S.roomValue; r++) if (!S.roomsUsed[r]) S.roomValue = r;
    }
  }
  const rooms = b.useRooms && !S.locked.has('rooms') && (!b.freshRoom || room);
  let full = -1, shaped = false;
  for (let y = 0; y < b.h; y++) for (let x = 0; x < b.w; x++) {
    const gx = cx + x, gy = cy + y;
    if (!inBounds(gx, gy) || (clip && (gx > clip.x1 || gy > clip.y1))) continue;
    const i = gy * p.width + gx, j = y * b.w + x;
    if (b.mask && !b.mask[j]) continue;   // outside an odd-shaped room: leave the level as it is
    if (into) { if (!S.locked.has(into)) p[into][i] = cell((b.useFg && b.fg[j]) || (b.useBg && b.bg[j]) || 0); }
    else {
      if (b.useFg && !S.locked.has('fg')) p.fg[i] = cell(b.fg[j]);
      if (b.useBg && !S.locked.has('bg')) p.bg[i] = cell(b.bg[j]);
    }
    // Collision and room: a custom shape takes its code in the cell's (new) room; a room that has 16 other shapes
    // already keeps that cell's collision and room as they were.
    const useHit = b.useHit && !S.locked.has('hit');
    if (!useHit && !rooms) continue;
    const newRoom = rooms ? (b.freshRoom ? room : b.hit[j] >> 8) : p.hit[i] >> 8;
    const key = useHit ? brushShapeKey(b, j) : shapeKeyOfCell(p, p.hit[i], i);
    if (key) {
      if (!shapePut(p, i, newRoom, key)) { full = newRoom; continue; }   // (a full room on OpenHoD: a per-cell shape)
      if (useHit) shaped = true;
    } else { cellShapeDrop(p, i); p.hit[i] = (newRoom << 8) | shapePlainCode(p, newRoom, useHit ? b.hit[j] & 0xFF : p.hit[i] & 0xFF); }   // (a stray 0x1N stays plain)
  }
  if (full >= 0) shapeRoomFull(full);
  if (shaped && !p.collision_ext) { p.collision_ext = true; collExtFollow(); }
  if (rooms) S.roomsDirty = true;
  invalidate(cx, cy, cx + b.w, cy + b.h);
  if (b.prefab && (!into || into === b.prefab.layer)) tpRecord(cx, cy, clip);   // a whole tileset prefab: one piece from now on
  // (painted onto the other layer it is plain tiles: a piece belongs to its own layer)
}
// Placement words <-> pixels, the only place that knows their form (the same as hodlib/stage.py's x_px, x_word, y_px,
// y_word, g_px, g_word). Up to 0xFFFF a word is the game's own: a player's or an enemy's x = pixel << 1 | facing, y =
// pixels with a sign in bit 13 and the co-op/solo bits (0xC000), a gimmick's x / y = signed 16-bit pixels. Past what that
// holds (x 16383, y 8191, a gimmick's 32767: levels over 512 cells a side) the word goes on above 16 bits. A spawner's
// x1 / x2 are plain pixels (its y1 / y2 are y words), patrol points and music zones too.
const S16 = (v) => (v << 16) >> 16, wideWord = (v) => v > 0xFFFF;
const xPx = (v) => (wideWord(v) ? (v >> 1) & 0xFFFF : S16(v) >> 1);
const xWord = (px, face) => { const w = px * 2 + (face & 1); return px > 0x3FFF ? w + 0x20000 : w & 0xFFFF; };
const Y = (v) => (wideWord(v) ? (v & 0x1FFF) | ((v >> 16) << 13) : (v & 0x1FFF) - (v & 0x2000)), YC = (v) => v & 0xC000;
const yWord = (px, gate) => (px > 0x1FFF ? (px & 0x1FFF) | ((px >> 13) << 16) : px & 0x3FFF) | YC(gate);
const yGate = (v, bits) => (v & ~0xC000) | bits;   // (the word with other co-op/solo bits)
const GY = (v) => (wideWord(v) ? v & 0xFFFF : S16(v));   // a gimmick's x or y: no gate bits (falling rocks use -32)
const gWord = (px) => (px > 0x7FFF ? px + 0x10000 : px & 0xFFFF);
const markWord = (v) => (v < 0 ? v & 0xFFFF : v);   // (a word as boss rooms keep it: hodlib/bossrooms.py _marks)
// A copied enemy's patrol path and a copied wall's own picture are numbers of the list they were copied from. copyMarks
// notes what each number was; copyFits puts the copy on the same thing where it lands: that path when the list there has
// it, else none; that picture, brought along when the level doesn't have it.
function copyMarks(c, src, mode) {
  const p = S.project;
  if (!p) return c;   // (New: a copy of a stage, with no level open)
  const from = `${p.uuid || p.id}/${mode}`, use = ownWallUse(c.name, c.params);
  if (c.path !== undefined) {
    const q = (Array.isArray(src.paths) ? src.paths : []).find((r) => r.id === c.path);
    c.copy_of = { from, path: q ? JSON.stringify([q.points, q.mode, q.speed, q.pause, q.resume]) : '' };
  } else if (use && ownWalls(use.kind)[use.n]) c.copy_of = { from, picture: clone(ownWalls(use.kind)[use.n]) };
  return c;
}
function copyFits(c, dest, mode) {   // -> 'path' or 'picture' when the copy lost it, else ''
  const p = S.project, m = c.copy_of, use = ownWallUse(c.name, c.params), here = `${p.uuid || p.id}/${mode}`;
  delete c.copy_of;
  if (c.path !== undefined) {
    const qs = Array.isArray(dest.paths) ? dest.paths : [];
    if (m && m.from === here && qs.some((q) => q.id === c.path)) return '';
    const q = m && m.path && qs.find((r) => JSON.stringify([r.points, r.mode, r.speed, r.pause, r.resume]) === m.path);
    if (q) { c.path = q.id; return ''; }
    delete c.path;
    return 'path';
  }
  if (!use || !m || !m.picture || m.from.split('/')[0] === here.split('/')[0]) return '';
  const js = JSON.stringify(m.picture), w = hexWords(c.params);
  let n = ownWalls(use.kind).findIndex((e) => JSON.stringify(e) === js);
  if (n < 0 && ownWalls(use.kind).length < CAPS.own_wall_pictures) {
    p.own_walls = Object.assign({ ewall: [], bwall: [] }, p.own_walls);
    n = ownWalls(use.kind).length;
    p.own_walls[use.kind] = ownWalls(use.kind).concat([clone(m.picture)]);
  }
  w[0] = n < 0 ? 0 : 0xFFFFFFFF; w[1] = Math.max(0, n);
  c.params = wordsHex(w);
  return n < 0 ? 'picture' : '';
}
function stampEntities(cx, cy, clip) {
  const b = S.brush;
  if (!b || !b.ents) return;
  const ox = cx * CELL, oy = cy * CELL, pl = place(), p = S.project;
  const okE = !S.locked.has('enemies'), okG = !S.locked.has('gimmicks');
  // Objects that would land outside the level (or the fill rectangle) are skipped (positions are unsigned).
  const xMax = clip ? (clip.x1 + 1) * CELL : p.width * CELL, yMax = clip ? (clip.y1 + 1) * CELL : p.height * CELL;
  const inLevel = (x, y) => x >= 0 && y >= 0 && x < Math.min(xMax, p.width * CELL) && y < Math.min(yMax, p.height * CELL);
  const known = (o) => o.name[0] !== '@' || !!customOf(o.name);   // (from another level: its custom enemies are not here)
  let offPath = 0;
  const unknown = (okE ? b.ents.enemies.concat(b.ents.spawners) : []).filter((o) => !known(o)).length;
  if (unknown) status(`${unknown} custom enem${unknown > 1 ? 'ies' : 'y'} from another level left out (make them in Custom enemies here)`, true);
  for (const e of okE ? b.ents.enemies.filter(known) : []) {
    if (!inLevel(xPx(e.x) + ox, Y(e.y) + oy)) continue;
    const c = Object.assign(clone(e), { x: xWord(xPx(e.x) + ox, e.x), y: yWord(Y(e.y) + oy, e.y) });
    if (copyFits(c, pl, S.mode)) offPath++;
    pl.enemies.push(c);
  }
  if (offPath) status(`${offPath} enem${offPath > 1 ? 'ies' : 'y'} came without the patrol path (it is not on this layer of this level)`);
  for (const s of okE ? b.ents.spawners.filter(known) : []) {
    if (inLevel(s.x1 + ox, Y(s.y1) + oy) && inLevel(s.x2 + ox, Y(s.y2) + oy)) {
      pl.spawners.push(Object.assign(clone(s), { x1: s.x1 + ox, x2: s.x2 + ox, y1: yWord(Y(s.y1) + oy, s.y1), y2: yWord(Y(s.y2) + oy, s.y2) }));
    }
  }
  let skipDepth = -1, skippedWide = 0;
  for (const g of okG ? b.ents.gimmicks : []) {
    // Objects placed at the stage origin (moving floors, item lists) use absolute coordinates in their params.
    const d = depthOf(g.name);
    if (skipDepth >= 0 && d > skipDepth) continue;   // children of a skipped trigger go with it
    skipDepth = -1;
    // Their params can't follow a shifted stamp (only setItem's pickups are understood): keep them only at 0,0.
    if (g.absolute && baseName(g.name) !== 'setItem' && (ox || oy)) { skippedWide++; skipDepth = d; continue; }
    const c = clone(g);
    delete c.absolute;
    if (!g.absolute) {
      c.x = gWord(GY(g.x) + ox); c.y = gWord(GY(g.y) + oy);
      if (!c.x && !c.y) c.x = 1;   // (0,0 is for stage-wide objects)
      if (!inLevel(GY(c.x), Math.max(0, GY(c.y)))) { skipDepth = d; continue; }   // (falling rocks start above the top)
    }
    if (g.absolute && baseName(c.name) === 'setItem') {
      const w = hexWords(shiftItemPositions(c, ox, oy, false)), keep = [];
      for (let k = 0; k + 2 < w.length; k += 3) if (inLevel(w[k] | 0, w[k + 1] | 0)) keep.push(w[k], w[k + 1], w[k + 2]);
      if (!keep.length) continue;
      c.params = wordsHex(keep);
    } else c.params = shiftItemPositions(c, ox, oy, true, true);
    if (copyFits(c, pl, S.mode)) status('A wall came without its own picture: this level holds no more of them', true);
    pl.gimmicks.push(c);
  }
  if (skippedWide) status(`${skippedWide} stage-wide object(s) (moving floors and the like) were left out: they only fit when the copy is placed at the top-left corner`, true);
  if (okG) cpRestamp();   // (a chest copied from elsewhere: this level's pool decides its items, or its link goes)
  renderScript();
}
// setItem params are (x, y, item) triples in absolute pixels: keep them with the object when it moves.
// Absolute level positions inside gimmick params (x, y word pairs): { start word, step between pairs, end word,
// drag = also follows the object when only it is moved (its own path / item), not just when a group is shifted }.
// warp destinations stay put when you drag the warp itself, but move along when copied with their surroundings.
function paramPositions(g, w) {
  switch (baseName(fullName(g))) {   // (the whole name: ceilingGuillotine is longer than the 16 letters g.name holds)
    case 'setItem': return { start: 0, step: 3, end: w.length - 2, drag: true };          // (x, y, item) triples
    case 'moveFloor': case 'moveFloor2': return { start: 5, step: 2, end: w.length - 1, drag: true };   // path points
    case 'magnetHook': return { start: 0, step: 2, end: w.length - 1, drag: true };                    // hook points
    case 'searchSwitch': return { start: 5, step: 2, end: Math.min(6, w.length - 1), drag: true };     // item spot
    case 'warpMirror': return { start: 0, step: 2, end: Math.min(1, w.length - 1), drag: false };      // mirror B
    case 'warpFrame': return { start: 2, step: 2, end: Math.min(3, w.length - 1), drag: false };       // destination
    case 'ceilingEgypt': case 'ceilingGuillotine': case 'ceilingPocky':   // the zone that drops it (mode 2: two corners)
      return w[0] === 2 ? { start: 1, step: 2, end: Math.min(4, w.length - 1), drag: false } : null;
    case 'diffusionFloor': return { start: 1, step: 2, end: w.length - 1, drag: false, record: 5 };    // (kind, x1, y1, x2, y2) boxes
    default: return null;
  }
}
function shiftItemPositions(g, dx, dy, clamp = true, force = false, drag = false) {
  const w = hexWords(g.params || ''), pos = paramPositions(g, w), p = S.project;
  if (!pos || (drag && !pos.drag) || (!dx && !dy && !force)) return g.params;
  const cl = (v, hi) => (clamp ? Math.max(0, Math.min(hi, v)) : v);
  // Brushes keep these positions relative to their corner (may be negative); placed objects are clamped.
  for (let i = pos.start; i < pos.end; i += pos.step) {
    if (pos.record && i % pos.record === 0) i++;   // (the next record's own first word)
    if (i >= pos.end) break;
    w[i] = cl((w[i] | 0) + dx, p.width * CELL - 1); w[i + 1] = cl((w[i + 1] | 0) + dy, p.height * CELL - 1);
  }
  return wordsHex(w);
}
function paintCell(tool, x, y) {
  const p = S.project;
  if (!inBounds(x, y)) return;
  const i = y * p.width + x;
  if (tool === 'erase') {
    if (S.locked.has(S.layer)) return;
    if (S.layer === 'fg') p.fg[i] = 0;
    else if (S.layer === 'bg') p.bg[i] = 0;
    else if (S.layer === 'hit') { cellShapeDrop(p, i); p.hit[i] &= ~0xFF; }
    else if (S.layer === 'rooms' && !shapeMoveCell(p, i, 0)) return shapeRoomFull(0);   // (a shape keeps its shape in room 0)
  } else if (tool === 'collision') {
    if (S.locked.has('hit')) return;
    if (S.collShape) {   // a custom shape: the code it has in this cell's room (a new one when it has none there)
      if (!shapeSetCell(p, i, S.collShape)) return shapeRoomFull(p.hit[i] >> 8);
      if (!p.collision_ext) { p.collision_ext = true; collExtFollow(); }   // (the setting follows: kept for older levels)
    } else { const v = shapePlainCode(p, p.hit[i] >> 8, S.collValue); cellShapeDrop(p, i); p.hit[i] = (p.hit[i] & ~0xFF) | v; }
  } else if (tool === 'room') {
    if (S.locked.has('rooms')) return;
    if (!shapeMoveCell(p, i, S.roomValue)) return shapeRoomFull(S.roomValue);
  }
  invalidate(x, y, x, y);
}
// A room has 16 custom shapes already: the cell is left as it was
function shapeRoomFull(room) {
  status(`Room ${room} already has ${SHAPE_PER_ROOM} different custom shapes (codes 0x${hex(SHAPE_CODE_MIN)}-0x${hex(SHAPE_CODE_MAX)}): ` +
         'a cell there can only take one of those. Use one of them, clear cells of a shape the room no longer needs, or split the room ' +
         '(an OpenHoD build takes more shapes in a room: set the tools to OpenHoD in the Mod Loader)', true);
}
// ---------------------------------------------------------------- slope line
// The slope code of piece `col` (from the left) of a slope over n cells.
function slopeCode(n, col, rise, ceil, water) {
  const i = rise ? n - 1 - col : col;   // (piece, from the top)
  return (n === 1 ? 0x40 : n === 2 ? 0x80 | (i << 5) : 0xC0 | (i << 4)) | 1 | (ceil ? 2 : 0) | (rise ? 4 : 0) | (water ? 8 : 0);
}
// The cells of a slope line between two cell corners: pieces over 1, 2 or 4 cells (each one row higher or lower than
// the last, so the line never breaks), and flat solid cells only where the line is gentler than the 4-cell slope (on a
// water ceiling, the 2-cell one) or no mix of pieces fits the width (4n - 1 cells: one flat). Each
// step takes the piece whose far end lands closest to the straight line, as long as the rest can still reach the end
// corner. Steeper than 45° is drawn at 45° (the slopes go no steeper), ending higher or lower than clicked.
function slopeLine(ax, ay, bx, by, opt) {
  const W = Math.abs(bx - ax), steep = Math.abs(by - ay) > W;   // (a is the start: a too steep line keeps it)
  if (steep) by = ay + Math.sign(by - ay) * W;
  const end = [bx, by];
  if (bx < ax) [ax, ay, bx, by] = [bx, by, ax, ay];
  const rise = by < ay, H = Math.abs(by - ay), oneway = !!opt.oneway, ceil = !oneway && !!opt.ceil, water = !!opt.water;
  const flatCode = oneway ? (water ? 0x09 : 0x01) : 0x03;   // (one-way: a ledge you jump up through, like the slope pieces)
  // (water ceilings: pieces over 1 or 2 cells only; the 4-cell water floor slopes were tried in game, the ceilings not)
  const lens = water && ceil ? [2, 1] : [4, 2, 1];
  const cells = [], count = { 1: 0, 2: 0, 4: 0, flat: 0 };
  // Can w cells hold h pieces and at most fl flat cells? n pieces of 1, 2 or 4 cells make any width from n to 4n but
  // 4n - 1 (of 1 or 2 cells, water ceilings: n to 2n).
  const pieces = (s, n) => (n ? s >= n && s <= lens[0] * n && !(lens[0] === 4 && s === 4 * n - 1) : s === 0);
  const fits = (w, h, fl) => { for (let x = 0; x <= fl && x <= w; x++) if (pieces(w - x, h)) return true; return false; };
  // Flat cells only where the slopes cannot be that gentle (a flat step in a slope is a bump), as few as it takes.
  let flats = Math.max(0, W - lens[0] * H);
  while (!fits(W, H, flats)) flats++;
  let u = 0, k = 0, f = 0, b = ay;   // cells done, pieces done, flat cells done, the line's height (a row boundary)
  while (u < W) {
    let best = null;
    const tryPiece = (L) => {   // L = 0: a flat cell
      const du = Math.max(L, 1), dk = L ? 1 : 0, df = L ? 0 : 1;
      if (u + du > W || k + dk > H || f + df > flats) return;
      if (!fits(W - u - du, H - k - dk, flats - f - df)) return;   // (the rest must still reach the end)
      const dev = Math.abs(k + dk - H * (u + du) / W);
      if (!best || dev < best.dev - 1e-9) best = { L, dev };
    };
    for (const L of lens) tryPiece(L);
    tryPiece(0);
    if (!best) break;   // (never: the start always has a way to the end)
    const L = best.L;
    if (!L) { cells.push([ax + u, ceil ? b - 1 : b, flatCode]); u++; f++; count.flat++; continue; }
    const row = rise ? b - 1 : b;
    for (let c = 0; c < L; c++) cells.push([ax + u + c, row, slopeCode(L, c, rise, ceil, water)]);
    u += L; k++; count[L]++; b += rise ? -1 : 1;
  }
  // Optional: the cells between the line and its low end (floor) / high end (ceiling) made solid
  if (opt.fill && !oneway && cells.length) {
    const rows = cells.map((c) => c[1]), lo = Math.max(...rows), hi = Math.min(...rows);
    for (const [x, y] of cells.slice()) {
      if (!ceil) for (let yy = y + 1; yy <= lo; yy++) cells.push([x, yy, 0x03]);
      else for (let yy = hi; yy < y; yy++) cells.push([x, yy, 0x03]);
    }
  }
  return { cells, count, steep, end, W, H };
}
function slopeOpts() {   // (one-way stairs: a floor line, never filled, its flat cells jump-through ledges; Enhanced Level Editor Features only)
  const ext = !!(S.project && S.project.collision_ext);
  const player = !!(ext && $('sl-player') && $('sl-player').checked && slopePlayerShapes());   // (enemies ignore them: shapes)
  const oneway = player || !!(ext && $('sl-oneway') && $('sl-oneway').checked);
  return { ceil: $('sl-ceil').checked, water: $('sl-water').checked, fill: !oneway && $('sl-fill').checked, oneway, player };
}
// Player-only stairs (docs/research/ONE_WAY_COLLISION.md §5): each piece is Enhanced Level Editor Features' shape
// player-only-<code> (kinds.py ELEF_SHAPES), which the HoD proxy gives the player as that code and enemies as air
const slopePlayerKey = (code) => shapeKey(SHAPE_ELEF, 'player-only-' + code.toString(16).padStart(2, '0'));
const slopePlayerShapes = () => !!shapeDef(slopePlayerKey(0x41));   // (the installed mod has them: version 9 on)
function slopeSay(r) {
  const c = r.count, parts = [];
  if (c[1]) parts.push(`${c[1]} at 45°`);
  if (c[2]) parts.push(`${c[2]} over 2 cells`);
  if (c[4]) parts.push(`${c[4]} over 4 cells`);
  if (c.flat) parts.push(`${c.flat} flat`);
  return parts.join(', ') || 'nothing';
}
// A click of the slope line tool: the first sets the start corner, each next one draws to it and goes on from there.
function slopeClick(pt, clicks = 1) {   // (clicks: the mouse event's detail, 2 for the second press of a double-click)
  const p = S.project, x = Math.max(0, Math.min(p.width, Math.round(pt.x / CELL))), y = Math.max(0, Math.min(p.height, Math.round(pt.y / CELL)));
  if (S.locked.has('hit')) { status('The Collision layer is locked: unlock it to draw slopes', true); return; }
  if (!S.slopeFrom) { S.slopeFrom = [x, y]; S.slopeLast = null; status('Click where the slope should end (double-click or Esc stops)'); draw(); return; }
  const [ax, ay] = S.slopeFrom;
  // A double-click (its second press: also when zoomed out, where the two presses may round to neighbouring corners,
  // and after a steep line that ended short of the click) or a click on the start: stop, keeping the last message.
  if (clicks >= 2 || (x === ax && y === ay)) {
    const last = S.slopeLast;
    S.slopeFrom = S.slopeLast = null;
    status(last ? `${last.text}. Line ended: click where the next slope starts` : 'Slope line: click the cell corner where the slope starts', !!(last && last.err));
    draw(); return;
  }
  if (x === ax) { status('A slope needs some width: click to the left or right of the start', true); return; }
  const opts = slopeOpts(), r = slopeLine(ax, ay, x, y, opts);
  const inside = r.cells.filter(([cx, cy]) => inBounds(cx, cy));
  if (!inside.length) { status('That line lies along the edge of the level: no cell of it is inside', true); return; }
  snapshot();
  let x0 = Infinity, y0 = Infinity, x1 = -1, y1 = -1;
  const hitWas = opts.player ? p.hit.slice() : null, tableWas = opts.player ? JSON.stringify(p.collision_shapes || null) : null;
  const cellsWas = opts.player ? JSON.stringify(p.collision_shape_cells || null) : null;
  for (const [cx, cy, v] of inside) {
    const i = cy * p.width + cx;
    if (opts.player) {   // (a room with 16 custom shapes already: nothing of the line is drawn)
      if (!shapeSetCell(p, i, slopePlayerKey(v))) {
        p.hit = hitWas; p.collision_shapes = JSON.parse(tableWas) || undefined;
        if (!p.collision_shapes) delete p.collision_shapes;
        p.collision_shape_cells = JSON.parse(cellsWas) || undefined;
        if (!p.collision_shape_cells) delete p.collision_shape_cells;
        S.undo.pop();
        shapeRoomFull(p.hit[i] >> 8);
        return;
      }
    } else { cellShapeDrop(p, i); p.hit[i] = (p.hit[i] & ~0xFF) | v; }
    if (opts.oneway && !opts.player) p.oneway_stairs = true;   // (the level then needs Enhanced Level Editor Features: build_package)
    x0 = Math.min(x0, cx); y0 = Math.min(y0, cy); x1 = Math.max(x1, cx); y1 = Math.max(y1, cy);
  }
  if (x1 >= 0) invalidate(x0, y0, x1, y1);
  touch();
  // go on from the end of what was drawn (the clicked corner, or where a too steep line ended)
  S.slopeFrom = r.end;
  S.slopeLast = { text: `Slope drawn: ${slopeSay(r)}${r.steep ? ' (steeper than 45°: drawn at 45°, so it ends ' + (Math.abs(y - ay) - r.H) + ' row(s) short)' : ''}`, err: r.steep };
  status(S.slopeLast.text + '. Click the next corner to go on from its end; double-click or Esc stops', r.steep);
  draw();
}
// A plain code's picture at (X, Y), as the Collision layer draws it (player-only shapes draw as the code they stand for)
function drawStockCell(ctx, c, X, Y) {
  ctx.fillStyle = COLL_COLOR[c] || '#fff';
  const s = SLOPE[c];
  if (!s) { fillCollCell(ctx, c, X, Y); return; }
  fillPoly(ctx, slopeEdges(s, X, Y));
  if (s.water) { ctx.fillStyle = COLL_COLOR[0x08]; fillPoly(ctx, slopeOpen(s, X, Y)); }
}
function fillRect(tool, x0, y0, x1, y1) {
  if (tool === 'stamp') {
    const b = S.brush, clip = { x0, y0, x1, y1 };
    if (!b) return;
    for (let y = y0; y <= y1; y += b.h) for (let x = x0; x <= x1; x += b.w) { applyBrushAt(x, y, clip); stampEntities(x, y, clip); }
    return;
  }
  for (let y = y0; y <= y1; y++) for (let x = x0; x <= x1; x++) paintCell(tool, x, y);
}

// ---------------------------------------------------------------- picking objects
function hitTest(pt) {
  const pad = Math.max(2, 4 / S.zoom);
  const ents = entities().filter((e) => kindEditable(e.kind) && !e.tray).reverse();
  for (const e of ents) {
    const b = iconBox(e);
    if (pt.x >= b.x - pad && pt.x <= b.x + b.w + pad && pt.y >= b.y - pad && pt.y <= b.y + b.h + pad) return e;
    if (e.kind === 'spawner' && pt.x >= e.x && pt.x <= e.x2 && pt.y >= e.y - pad && pt.y <= Math.max(e.y2, e.y + 4) + pad) return e;
  }
  return null;
}
const LISTS = { player: 'players', spawner: 'spawners', enemy: 'enemies', gimmick: 'gimmicks' };
function listOf(kind) { return place()[LISTS[kind]]; }
function getObj(sel) {
  if (!sel) return null;
  return listOf(sel.kind)[sel.i];
}
function moveObj(sel, nx, ny) {
  const o = getObj(sel), p = S.project;
  // Keep objects inside the level.
  nx = Math.max(0, Math.min(p.width * CELL - 1, Math.round(nx)));
  ny = Math.max(sel.kind === 'gimmick' ? Math.min(0, GY(o.y)) : 0, Math.min(p.height * CELL - 1, Math.round(ny)));   // (rocks: -32)
  if (sel.kind === 'player') { o[0] = xWord(nx, o[0]); o[1] = yWord(ny, o[1]); }
  else if (sel.kind === 'enemy') { o.x = xWord(nx, o.x); o.y = yWord(ny, o.y); }
  else if (sel.kind === 'gimmick') {
    // A stage-wide object (at 0,0) keeps whole-stage positions in its settings: it stays at the origin.
    if (!o.x && !o.y) { status('A stage-wide object stays at 0,0: edit the positions in its settings', true); return; }
    if (!nx && !ny) nx = 1;   // 0,0 means stage-wide to the editor: keep normal objects off it
    o.params = shiftItemPositions(o, nx - GY(o.x), ny - GY(o.y), true, false, true);
    o.x = gWord(nx); o.y = gWord(ny);
  } else if (sel.kind === 'spawner') {
    const w = o.x2 - o.x1, h = Y(o.y2) - Y(o.y1);
    nx = Math.max(0, Math.min(nx, p.width * CELL - 1 - w)); ny = Math.max(0, Math.min(ny, p.height * CELL - 1 - h));
    o.x1 = nx; o.x2 = nx + w; o.y1 = yWord(ny, o.y1); o.y2 = yWord(ny + h, o.y2);
  }
}
function deleteSelected() {
  if (multiOn()) { deleteMulti(); return; }
  if (!S.sel || S.sel.kind === 'player') return;
  snapshot();
  const pl = place();
  if (S.sel.kind === 'gimmick') {
    // Removing a trigger also removes the objects it drives.
    const [a, b] = subtree(pl.gimmicks, S.sel.i);
    pl.gimmicks.splice(a, b - a);
  } else listOf(S.sel.kind).splice(S.sel.i, 1);
  S.sel = null; S.linkFrom = null;
  renderScript(); showProps(); draw();
}

// ---------------------------------------------------------------- mouse
let drag = null;
view.addEventListener('contextmenu', (e) => e.preventDefault());
view.addEventListener('wheel', (e) => {
  e.preventDefault();
  if (!S.project) return;
  const before = toLevel(e);
  setZoom(S.zoom * (e.deltaY < 0 ? 1.2 : 1 / 1.2), false);
  const after = toLevel(e);
  S.ox += before.x - after.x; S.oy += before.y - after.y;
  draw();
}, { passive: false });
view.addEventListener('mousedown', (e) => {
  if (!S.project) return;
  if (document.activeElement && document.activeElement !== document.body && document.activeElement.blur) document.activeElement.blur();   // fires 'change' first
  const pt = toLevel(e), cx = Math.floor(pt.x / CELL), cy = Math.floor(pt.y / CELL);
  if (S.testArm && e.button === 0) { S.testArm = false; $('btn-test').classList.remove('active'); testFromHere(pt); return; }
  if (S.brPick != null && e.button === 0 && brPickAt(pt)) return;
  if (WP.picking && e.button === 0 && wpPickAt(pt)) return;   // (the wall picture painter's "Copy from map")
  if (S.pickPos && e.button === 0 && pickPositionAt(pt)) return;
  if (e.button === 2 || e.button === 1 || S.tool === 'pan' || spaceDown) {
    drag = { pan: true, sx: e.clientX, sy: e.clientY, ox: S.ox, oy: S.oy };
    return;
  }
  // Eyedropper: the Pick tool, or Alt-click while painting on a tile layer (the painting tool stays).
  if (['bg', 'fg'].includes(S.layer) && (S.tool === 'pick' || (e.altKey && ['stamp', 'rect', 'erase'].includes(S.tool)))) {
    pickTileAt(cx, cy, S.tool !== 'pick');
    return;
  }
  if (S.tool === 'slope') { slopeClick(pt, e.detail); return; }
  if (S.tool === 'zone') { zoneDown(pt, e); return; }
  if (S.tool === 'path') { pathDown(pt, e); return; }
  if (S.tool === 'area') {
    const ax = Math.max(0, Math.min(S.project.width - 1, cx)), ay = Math.max(0, Math.min(S.project.height - 1, cy));
    S.area = { x0: ax, y0: ay, x1: ax, y1: ay };
    drag = { area: true };
    renderAreaBar(); draw();
    return;
  }
  const tool = S.tool === 'rect' ? S.lastPaint : S.tool;
  if (['stamp', 'erase', 'collision', 'room'].includes(tool)) {
    if (tool === 'stamp' && !S.brush) { status('Pick tiles on the left, or use Copy from stage…, first', true); return; }
    const target = { erase: S.layer, collision: 'hit', room: 'rooms' }[tool];
    if (target && S.locked.has(target)) { status('That layer is locked', true); return; }
    snapshot();
    if (e.shiftKey || S.tool === 'rect') { drag = { rect: { x0: cx, y0: cy }, tool }; return; }
    if (tool === 'stamp') {
      applyBrushAt(cx, cy); stampEntities(cx, cy); noteRecentBrush(S.brush);
    } else paintCell(tool, cx, cy);
    drag = { paint: true, tool, last: `${cx},${cy}`, x0: cx, y0: cy, stamped: new Set([`${cx},${cy}`]), view: viewKey() };
    draw();
    return;
  }
  if (tool === 'enemy' || tool === 'gimmick') {
    if (S.locked.has(tool === 'enemy' ? 'enemies' : 'gimmicks')) { status('That layer is locked', true); return; }
    if (!S.pick || S.pick.kind !== tool && !(tool === 'enemy' && S.pick.kind === 'spawner')) {
      status('Pick an ' + tool + ' from the list on the left first', true); return;
    }
    if (!inBounds(cx, cy)) { status('Place objects inside the level', true); return; }
    snapshot();
    const t = clone(S.pick.template), pl = place();
    if (S.pick.kind === 'spawner') {
      const w = t.x2 - t.x1, h = Y(t.y2) - Y(t.y1), p = S.project;
      const x = Math.max(0, Math.min(Math.round(pt.x), p.width * CELL - 1 - w)), y = Math.max(0, Math.min(Math.round(pt.y), p.height * CELL - 1 - h));
      Object.assign(t, { x1: x, y1: yWord(y, 0), x2: x + w, y2: yWord(y + h, 0) });
      pl.spawners.push(t); S.sel = { kind: 'spawner', i: pl.spawners.length - 1 };
    } else if (tool === 'enemy') {
      const px = Math.min(S.project.width * CELL - 1, Math.round(pt.x));
      const py = snapY('enemy', t.name, px, Math.min(S.project.height * CELL - 1, Math.round(pt.y)), e.altKey);   // feet on the floor (Alt: as clicked)
      Object.assign(t, { x: xWord(px, t.x), y: yWord(py, 0) });   // keeps the template's facing
      if (fixedBossForm(customOf(t.name))) { t.boss_tag = true; t.boss_need = true; }   // (the trio's boss rule: each one must be beaten)
      pl.enemies.push(t); S.sel = { kind: 'enemy', i: pl.enemies.length - 1 };
    } else {
      delete t.stage;
      setDepth(t, 0);
      const px = Math.min(S.project.width * CELL - 1, Math.round(pt.x));
      const py = snapY('gimmick', t.name, px, Math.min(S.project.height * CELL - 1, Math.round(pt.y)), e.altKey);   // (chests and boxes: on the floor)
      Object.assign(t, { x: gWord(px || (py ? 0 : 1)), y: gWord(py), flags: 0 });   // (0,0 is for stage-wide objects; spawns in every session)
      // Hook points, partner mirrors, warp targets, item spots: the template's are in its own stage's coordinates.
      const tp = S.pick.template;
      if (tp.x || tp.y) t.params = shiftItemPositions(t, GY(t.x) - GY(tp.x), GY(t.y) - GY(tp.y), true, true);
      // The template's pickups belong to another stage: start with one pickup here instead.
      if (t.name === 'setItem') t.params = wordsHex([GY(t.x), GY(t.y), (13 << 16) | 0]);
      else if (!S.pick.template.x && !S.pick.template.y) {
        // Only ever shipped at the stage origin: its params hold absolute positions from another stage.
        Object.assign(t, { x: 0, y: 0 });
        status(`${fullName(t)} works in whole-stage coordinates; it was placed at the origin with ${S.pick.template.stage}'s settings. ` +
               'Use Copy from stage to bring it with its surroundings, or edit its parameters.', true);
      }
      pl.gimmicks.push(t); S.sel = { kind: 'gimmick', i: pl.gimmicks.length - 1 };
      renderScript();
    }
    showProps(); draw();
    return;
  }
  if (tool === 'link') {
    const h = hitTest(pt);
    if (!h || h.kind !== 'gimmick') { status('Link: click a gimmick (switch first, then the door/target)', true); return; }
    if (S.linkFrom === null) { S.linkFrom = h.i; status(`Link: trigger "${baseName(fullName(place().gimmicks[h.i]))}" — now click its target`); }
    else { linkChild(S.linkFrom, h.i); S.linkFrom = null; }
    draw();
    return;
  }
  if (S.tool === 'select' && ['bg', 'fg'].includes(S.layer)) {   // placed prefabs of this tile layer
    const inst = tpAt(cx, cy, S.layer);
    S.tpSel = inst ? inst.id : null; S.sel = null;
    if (inst) tpPhysics(inst.key, inst.layer).catch(() => {});   // (moving it needs them: which collision is its own)
    if (inst) drag = { tpmove: true, id: inst.id, ox: cx - inst.x, oy: cy - inst.y, snapped: false };
    else status('Select: click a placed prefab on this layer (tiles are selected with Select area, M)');
    showProps(); draw();
    return;
  }
  if (S.tool === 'select' && e.button === 0) {   // a selected moving floor's stops and "+" handles
    const rh = routeHandleAt(pt);
    if (rh) { routeMouseDown(rh, e); return; }
  }
  // select / player
  const h = hitTest(pt);
  if (S.tool === 'player' && h && h.kind !== 'player') { S.sel = null; S.multi = []; showProps(); draw(); return; }
  if (e.shiftKey && S.tool === 'select') {   // several objects: Shift-click adds or removes one, Shift-drag adds a box
    if (h) toggleMulti(h); else drag = { box: { x0: pt.x, y0: pt.y, x1: pt.x, y1: pt.y } };
    draw();
    return;
  }
  if (h && multiHas(h)) {   // drag one of several: they all move
    S.sel = { kind: h.kind, i: h.i };
    drag = { move: true, multi: S.multi.map((s) => ({ ...s })), px: pt.x, py: pt.y, snapped: false,
             starts: S.multi.map((s) => ({ s: { ...s }, o: clone(getObj(s)), at: posXY(s) })) };
    showProps(); draw();
    return;
  }
  S.multi = [];
  S.sel = h ? { kind: h.kind, i: h.i } : null;
  showProps(); draw();
  if (h) drag = { move: true, dx: pt.x - h.x, dy: pt.y - h.y, snapped: false, start: clone(getObj(S.sel)) };
});
window.addEventListener('mousemove', (e) => {
  if (!S.project) return;
  const pt = toLevel(e);
  hover = pt; S.altDown = e.altKey; S.hoverOnMap = e.target === view;   // (Alt: place without landing on the floor; the preview shows it)
  const cx = Math.floor(pt.x / CELL), cy = Math.floor(pt.y / CELL);
  let info = `cell ${cx},${cy}  px ${Math.round(pt.x)},${Math.round(pt.y)}  screen ${Math.floor(cx / SCREEN_W)},${Math.floor(cy / SCREEN_H)}`;
  if (inBounds(cx, cy)) {
    const v = S.project.hit[cy * S.project.width + cx];
    const sk = shapeKeyOfCell(S.project, v, cy * S.project.width + cx);   // (a custom shape: its name and mod, or that its mod is missing)
    info += `  room ${v >> 8}  coll 0x${hex(v & 0xFF)}${sk ? ` (shape ${shapeLabel(sk)}${cellShapeLive(S.project, cy * S.project.width + cx) ? ', per cell' : ''})` : v & 0xFF ? ` (${collName(v & 0xFF)})` : ''}`;
    const tv_ = ['bg', 'fg'].includes(S.layer) ? S.project[S.layer][cy * S.project.width + cx] : 0;
    if (tv_) info += `  tile ${tv_ & 0x7FFFFF}`;
  }
  $('cursor-info').textContent = info;
  if (drag && !drag.pan && !(e.buttons & 1)) drag = null;   // the button came up where we did not see it (e.g. Alt-Tab)
  if (drag && drag.pan) {
    const d = window.devicePixelRatio || 1;
    S.ox = drag.ox - (e.clientX - drag.sx) * d / S.zoom; S.oy = drag.oy - (e.clientY - drag.sy) * d / S.zoom;
  } else if (drag && drag.zone) {
    zoneDrag(pt);
  } else if (drag && drag.pathPt) {
    pathDrag(pt);
  } else if (drag && drag.area && S.area) {
    S.area.x1 = Math.max(0, Math.min(S.project.width - 1, cx)); S.area.y1 = Math.max(0, Math.min(S.project.height - 1, cy));
    renderAreaBar();
  } else if (drag && drag.paint) {
    const k = `${cx},${cy}`;
    if (k !== drag.last) {
      // Every cell between the last event and this one (a fast mouse skips cells, more so zoomed out).
      // (Not when the view moved since: the cell under the cursor jumped without the mouse going there.)
      const vk = viewKey(), [lx, ly] = vk === drag.view ? drag.last.split(',').map(Number) : [cx, cy];
      const n = Math.max(Math.abs(cx - lx), Math.abs(cy - ly));
      drag.last = k; drag.view = vk;
      for (let s = n ? 1 : 0; s <= n; s++) {
        const px = n ? Math.round(lx + (cx - lx) * s / n) : cx, py = n ? Math.round(ly + (cy - ly) * s / n) : cy;
        if (drag.tool === 'stamp') {
          // A drag tiles the brush edge to edge: only stamp on whole brush steps from the first click.
          const b = S.brush, mod = (a, m) => ((a % m) + m) % m;
          if (mod(px - drag.x0, b.w) === 0 && mod(py - drag.y0, b.h) === 0) {
            const key = `${px},${py}`;   // objects only once per spot in a drag (going back over a cell would stack copies)
            if (!b.freshRoom || !drag.stamped.has(key)) applyBrushAt(px, py);   // (a room piece would take another number)
            if (!drag.stamped.has(key)) { drag.stamped.add(key); stampEntities(px, py); }
          }
        } else paintCell(drag.tool, px, py);
      }
      touch();
    }
  } else if (drag && drag.route) {   // a moving floor's stop
    if (!drag.snapped) { snapshot(); drag.snapped = true; }
    const p = S.project, x = Math.max(0, Math.min(p.width * CELL - 1, Math.round(pt.x))), y = Math.max(0, Math.min(p.height * CELL - 1, Math.round(pt.y)));
    const gx = e.shiftKey ? Math.round(x / 8) * 8 : x, gy = e.shiftKey ? Math.round(y / 8) * 8 : y;   // Shift: 8 px steps
    setRouteWords(drag.ref, (w) => { w[drag.k] = gx; w[drag.k + 1] = gy; });
    touch();
    $('cursor-info').textContent += `  stop ${(drag.k - 5) / 2 + 1} at ${gx},${gy}`;
  } else if (drag && drag.box) {
    drag.box.x1 = pt.x; drag.box.y1 = pt.y;
  } else if (drag && drag.move && drag.multi) {   // several objects: each moves by the drag from where it started
    if (!drag.snapped) { snapshot(); drag.snapped = true; }
    S.multi = drag.multi.map((s) => ({ ...s }));
    const dx = Math.round(pt.x - drag.px), dy = Math.round(pt.y - drag.py);
    for (const st of drag.starts) {
      const o = getObj(st.s);
      if (st.s.kind === 'player') { o[0] = st.o[0]; o[1] = st.o[1]; } else Object.assign(o, clone(st.o));
      moveObj(st.s, st.at.x + dx, st.at.y + dy);
    }
    touch();
  } else if (drag && drag.tpmove) {
    const p = S.project, inst = (p.prefabs || []).find((i) => i.id === drag.id);
    const nx = inst && Math.max(0, Math.min(p.width - inst.w, cx - drag.ox)), ny = inst && Math.max(0, Math.min(p.height - inst.h, cy - drag.oy));
    if (inst && (nx !== inst.x || ny !== inst.y)) {
      if (S.locked.has(inst.layer)) { if (!drag.warned) { status('That layer is locked', true); drag.warned = true; } }
      else {
        if (!drag.snapped) {   // lifted once: what is under it stays as it was while it passes over
          snapshot(); drag.snapped = true;
          drag.held = tpLift(inst);
          drag.base = { grid: (inst.layer === 'bg' ? p.bg : p.fg).slice(), hit: p.hit.slice() };
        } else {   // put back what the last position covered
          const grid = inst.layer === 'bg' ? p.bg : p.fg;
          for (let y = inst.y; y < inst.y + inst.h; y++) for (let x = inst.x; x < inst.x + inst.w; x++) {
            const i = y * p.width + x; grid[i] = drag.base.grid[i]; p.hit[i] = drag.base.hit[i];
          }
          invalidate(inst.x, inst.y, inst.x + inst.w, inst.y + inst.h);
        }
        tpDrop(inst, drag.held, nx, ny); touch();
        $('cursor-info').textContent += `  prefab at ${nx},${ny}`;
      }
    }
  } else if (drag && drag.move && S.sel) {
    if (S.sel.kind === 'gimmick' && !drag.start.x && !drag.start.y) {   // stage-wide: never moves
      if (!drag.warned) { status('A stage-wide object stays at 0,0: edit the positions in its settings', true); drag.warned = true; }
    } else {
      if (!drag.snapped) { snapshot(); drag.snapped = true; }   // only a real move becomes an undo step
      const o = getObj(S.sel);
      if (S.sel.kind === 'gimmick') Object.assign(o, { x: drag.start.x, y: drag.start.y, params: drag.start.params });
      const nx = pt.x - drag.dx, o2 = getObj(S.sel), nm = S.sel.kind === 'gimmick' ? fullName(o2) : o2.name;
      moveObj(S.sel, nx, snapY(S.sel.kind, nm, nx, pt.y - drag.dy, e.altKey)); touch();   // (feet on the floor; Alt: free)
      showPosition();
    }
  }
  draw();
});
function viewKey() { return `${S.ox},${S.oy},${S.zoom},${view.width},${view.height}`; }
window.addEventListener('mouseup', (e) => {
  if (drag && drag.rect && S.project) {
    const pt = toLevel(e), cx = Math.floor(pt.x / CELL), cy = Math.floor(pt.y / CELL);
    fillRect(drag.tool, Math.min(drag.rect.x0, cx), Math.min(drag.rect.y0, cy), Math.max(drag.rect.x0, cx), Math.max(drag.rect.y0, cy));
    touch();
  }
  if (drag && drag.move && drag.snapped) showProps();   // params (setItem positions) changed with the move
  if (drag && drag.route && drag.snapped) showProps();   // (the inspector's point fields)
  if (drag && drag.box && S.project) finishBox(drag.box);
  if (drag && (drag.paint || drag.rect)) { S.roomsDirty = true; if (S.layer === 'rooms') renderRoomList(); }
  if (drag && drag.tpmove) S.tpEdits = null;   // pieces it was dropped onto are loose tiles now
  if (drag && drag.zone) renderZoneList();
  if (drag && drag.pathPt) { renderPathPanel(); showProps(); }
  drag = null;
  draw();
});

// ---------------------------------------------------------------- zoom / tools
function setZoom(z, redraw = true) {
  S.zoom = Math.min(8, Math.max(0.05, z));
  $('zoom-label').textContent = Math.round(S.zoom * 100) + '%';
  if (redraw) draw();
}
function fit() {
  const p = S.project;
  if (!p) return;
  const z = Math.min(view.width / (p.width * CELL), view.height / (p.height * CELL)) * 0.95;
  setZoom(z, false);
  S.ox = (p.width * CELL - view.width / S.zoom) / 2; S.oy = (p.height * CELL - view.height / S.zoom) / 2;
  draw();
}
function setTool(t) {
  S.tool = t;
  if (['stamp', 'erase', 'collision', 'room'].includes(t)) S.lastPaint = t;
  if (t !== 'link') S.linkFrom = null;
  if (t !== 'slope') S.slopeFrom = null;
  if (t === 'slope') { $('show-hit').checked = true; status(S.slopeFrom ? 'Click where the slope should end (double-click or Esc stops)' : 'Slope line: click the cell corner where the slope starts'); }
  document.querySelectorAll('[data-tool]').forEach((b) => b.classList.toggle('active', b.dataset.tool === t));
  if (t === 'collision') $('show-hit').checked = true;
  if (t === 'room') $('show-rooms').checked = true;
  if (t === 'link') status('Link: click a trigger gimmick, then the gimmick it should drive');
  if (t === 'pick') status('Pick tile: click a tile on the map to paint with it (Alt-click does the same while painting)');
  view.style.cursor = t === 'pick' ? 'crosshair' : '';
  $('tool-name').textContent = TOOL_NAME[t] || '';
  draw();
}
// ---------------------------------------------------------------- source tab (brush picker)
const sv = $('src-view'), sctx = sv.getContext('2d');
async function loadSource(key) {
  const s = S.src;
  s.key = key; s.sel = null; s.img = null; s.meta = null; s.fg = s.bg = s.hit = null;   // no brush from the old stage meanwhile
  status('Loading ' + key + '…');
  let meta, buf, fgIm, bgIm;
  try {
    [meta, buf, fgIm, bgIm] = await Promise.all([
    fetch(`/library/${key}/stage.json`).then((r) => r.json()),
    fetch(`/library/${key}/cells.bin`).then((r) => r.arrayBuffer()),
    loadImage(`/library/${key}/fg.png`), loadImage(`/library/${key}/bg.png`),
    ]);
  } catch (e) { status(`Could not load ${key}: ${e.message}`, true); return; }
  if (s.key !== key) return;   // another stage was picked meanwhile
  const n = meta.width * meta.height;
  s.meta = meta;
  s.fg = new Uint32Array(buf, 0, n); s.bg = new Uint32Array(buf, 4 * n, n); s.hit = new Uint16Array(buf, 8 * n, n);
  const c = document.createElement('canvas');
  c.width = meta.width * CELL; c.height = meta.height * CELL;
  const cx = c.getContext('2d');
  cx.fillStyle = '#000'; cx.fillRect(0, 0, c.width, c.height);
  cx.drawImage(bgIm, 0, 0); cx.drawImage(fgIm, 0, 0);
  s.img = c;
  s.zoom = 0; s.ox = 0; s.oy = 0;   // fitted by drawSource once the dialog has a size
  ensureAtlas(key).catch(() => {});
  status(`${key} — ${pkgName(meta.package)}, chapter ${meta.def.chapter}`);
  drawSource();
}
function drawSource() {
  const s = S.src, d = window.devicePixelRatio || 1;
  sv.width = Math.round(sv.clientWidth * d); sv.height = Math.round(sv.clientHeight * d);
  sctx.setTransform(1, 0, 0, 1, 0, 0);
  sctx.fillStyle = '#000'; sctx.fillRect(0, 0, sv.width, sv.height);
  if (!s.img || !sv.width) return;
  if (!(s.zoom > 0) || !Number.isFinite(s.ox) || !Number.isFinite(s.oy)) {
    s.zoom = sv.width / s.img.width; s.ox = 0; s.oy = 0;
  }
  sctx.setTransform(s.zoom, 0, 0, s.zoom, -s.ox * s.zoom, -s.oy * s.zoom);
  sctx.imageSmoothingEnabled = s.zoom < 1;
  sctx.drawImage(s.img, 0, 0);
  if (s.sel) {
    const r = s.sel;
    sctx.strokeStyle = '#4fd1ff'; sctx.lineWidth = 2 / s.zoom;
    sctx.strokeRect(Math.min(r.x0, r.x1) * CELL, Math.min(r.y0, r.y1) * CELL,
                    (Math.abs(r.x1 - r.x0) + 1) * CELL, (Math.abs(r.y1 - r.y0) + 1) * CELL);
  }
}
function srcPoint(e) {
  const r = sv.getBoundingClientRect(), d = window.devicePixelRatio || 1, s = S.src;
  return { x: s.ox + (e.clientX - r.left) * d / s.zoom, y: s.oy + (e.clientY - r.top) * d / s.zoom };
}
let sdrag = null;
sv.addEventListener('contextmenu', (e) => e.preventDefault());
sv.addEventListener('wheel', (e) => {
  e.preventDefault();
  const s = S.src, before = srcPoint(e);
  s.zoom = Math.min(4, Math.max(0.03, s.zoom * (e.deltaY < 0 ? 1.25 : 0.8)));
  const after = srcPoint(e);
  s.ox += before.x - after.x; s.oy += before.y - after.y;
  drawSource();
}, { passive: false });
sv.addEventListener('mousedown', (e) => {
  const s = S.src;
  if (!s.meta) return;
  if (e.button !== 0) { sdrag = { pan: true, sx: e.clientX, sy: e.clientY, ox: s.ox, oy: s.oy }; return; }
  const p = srcPoint(e);
  const cx = Math.max(0, Math.min(s.meta.width - 1, Math.floor(p.x / CELL)));
  const cy = Math.max(0, Math.min(s.meta.height - 1, Math.floor(p.y / CELL)));
  s.sel = { x0: cx, y0: cy, x1: cx, y1: cy };
  sdrag = { sel: true };
  drawSource();
});
window.addEventListener('mousemove', (e) => {
  if (!sdrag) return;
  const s = S.src;
  if (sdrag.pan) {
    const d = window.devicePixelRatio || 1;
    s.ox = sdrag.ox - (e.clientX - sdrag.sx) * d / s.zoom; s.oy = sdrag.oy - (e.clientY - sdrag.sy) * d / s.zoom;
  } else {
    const p = srcPoint(e);
    s.sel.x1 = Math.max(0, Math.min(s.meta.width - 1, Math.floor(p.x / CELL)));
    s.sel.y1 = Math.max(0, Math.min(s.meta.height - 1, Math.floor(p.y / CELL)));
  }
  drawSource();
});
window.addEventListener('mouseup', () => {
  if (sdrag && sdrag.sel && S.src.sel) {
    makeBrush();
    // The brush is ready: back to the map with a tile layer active.
    if ($('dlg-source').open) $('dlg-source').close();
    if (!['bg', 'fg', 'hit', 'rooms'].includes(S.layer)) setLayer('fg');
    setTool('stamp');
  }
  sdrag = null;
});
// Objects inside a cell rectangle of a placement list, with positions relative to its corner. Origin objects
// (setItem lists, stage-wide movers) keep absolute coordinates; only their pickups inside the rectangle are kept.
function copyObjects(src, x0, y0, w, h, stageW, stageH) {
  const px0 = x0 * CELL, py0 = y0 * CELL, px1 = (x0 + w) * CELL, py1 = (y0 + h) * CELL;
  const inside = (x, y) => x >= px0 && x < px1 && y >= py0 && y < py1;
  const ents = {
    enemies: src.enemies.filter((e) => inside(xPx(e.x), Y(e.y))).map((e) => copyMarks(Object.assign(clone(e), { x: xWord(xPx(e.x) - px0, e.x), y: yWord(Y(e.y) - py0, e.y) }), src, S.mode)),
    spawners: src.spawners.filter((e) => inside(e.x1, Y(e.y1))).map((e) => Object.assign(clone(e), {
      x1: e.x1 - px0, x2: e.x2 - px0, y1: yWord(Y(e.y1) - py0, e.y1), y2: yWord(Math.max(0, Y(e.y2) - py0), e.y2) })),
    gimmicks: src.gimmicks.map((g, i) => [g, i]).filter(([g]) => inside(GY(g.x), Math.max(0, GY(g.y))) || (!g.x && !g.y)).map(([g, i]) => {
      const c = clone(g);
      c.srcIndex = i;
      if (!g.x && !g.y) {                                      // origin objects keep absolute coordinates
        c.absolute = true;
        if (baseName(c.name) === 'setItem') {                // only the pickups inside the selection
          const wv = hexWords(c.params || ''), keep = [];
          for (let k = 0; k + 2 < wv.length; k += 3) if (inside(wv[k] | 0, wv[k + 1] | 0)) keep.push(wv[k], wv[k + 1], wv[k + 2]);
          c.params = wordsHex(keep);
          c.params = shiftItemPositions(c, -px0, -py0, false);   // relative, like the brush tiles
          if (!keep.length) c.drop = true;
        } else if (!(px0 === 0 && py0 === 0 && px1 >= stageW * CELL && py1 >= stageH * CELL)) {
          c.drop = true;                                      // stage-wide objects come only with a whole-stage copy
        }
        return c;
      }
      c.params = shiftItemPositions(c, -px0, -py0, false);
      return copyMarks(Object.assign(c, { x: gWord(GY(g.x) - px0), y: gWord(GY(g.y) - py0) }), src, S.mode);
    }),
  };
  ents.gimmicks = ents.gimmicks.filter((g) => !g.drop);
  // A copied child whose own trigger was left behind would attach to whatever precedes it; make it a root.
  const parentOf = (i) => {
    const d = depthOf(src.gimmicks[i].name);
    for (let j = i - 1; j >= 0; j--) if (depthOf(src.gimmicks[j].name) < d) return j;
    return -1;
  };
  const copied = new Set(ents.gimmicks.map((g) => g.srcIndex));
  const shift = new Map(), rootOf = new Map();
  // Re-rooted subtrees go to the end, so siblings after them still follow their real trigger.
  for (const g of ents.gimmicks) {
    const i = g.srcIndex, d = depthOf(g.name), par = d ? parentOf(i) : -1;
    let cut = 0;
    if (d && !copied.has(par)) { cut = d; rootOf.set(i, i); }
    else if (d) { cut = shift.get(par) || 0; rootOf.set(i, rootOf.get(par)); }
    shift.set(i, cut);
    setDepth(g, d - cut);
    g.reroot = rootOf.get(i);
  }
  ents.gimmicks = ents.gimmicks.filter((g) => g.reroot === undefined)
    .concat(ents.gimmicks.filter((g) => g.reroot !== undefined).sort((a, c) => a.reroot - c.reroot || a.srcIndex - c.srcIndex));
  for (const g of ents.gimmicks) { delete g.srcIndex; delete g.reroot; }
  return ents;
}
function makeBrush() {
  const s = S.src, r = s.sel;
  if (!S.project || !r || !s.meta) return;
  const x0 = Math.min(r.x0, r.x1), y0 = Math.min(r.y0, r.y1), w = Math.abs(r.x1 - r.x0) + 1, h = Math.abs(r.y1 - r.y0) + 1;
  const ts = tilesetIndex(s.key) + 1, n = w * h;
  const b = { w, h, fg: new Uint32Array(n), bg: new Uint32Array(n), hit: new Uint32Array(n),
              useFg: $('src-fg').checked, useBg: $('src-bg').checked, useHit: $('src-hit').checked, useRooms: $('src-rooms').checked,
              ents: null, source: s.key, from: 'source' };
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    const si = (y0 + y) * s.meta.width + (x0 + x), bi = y * w + x;
    const f = s.fg[si], g = s.bg[si];
    b.fg[bi] = f ? ((ts << 24) | f) >>> 0 : 0;
    b.bg[bi] = g ? ((ts << 24) | 0x800000 | g) >>> 0 : 0;
    b.hit[bi] = s.hit[si];
  }
  const wantE = $('src-enemies').checked, wantG = $('src-gimmicks').checked;   // (spawner areas go with the enemies)
  if (wantE || wantG) {
    const all = copyObjects(s.meta[S.mode] || s.meta.normal, x0, y0, w, h, s.meta.width, s.meta.height);
    b.ents = { enemies: wantE ? all.enemies : [], spawners: wantE ? all.spawners : [], gimmicks: wantG ? all.gimmicks : [] };
  }
  S.brush = b; clearPickedPieces();
  const ne = b.ents ? b.ents.enemies.length + b.ents.spawners.length : 0, ng = b.ents ? b.ents.gimmicks.length : 0;
  $('brush-info').textContent = `Brush: ${w}×${h} cells from ${s.key}` + (ne ? `, ${ne} enemies` : '') + (ng ? `, ${ng} gimmicks` : '');
  if (['bg', 'fg', 'hit', 'rooms'].includes(S.layer)) setTool('stamp');
}

// ---------------------------------------------------------------- tiles tab (tileset browser, physics, import)
// Physics choices offered for tiles (hit2 collision byte). Breakable walls are gimmicks (attackBreakWall).
const TILE_PHYSICS = [
  [0x00, 'Empty (pass through)'], [0x03, 'Solid (walls, floors)'], [0x21, 'Platform (jump through, top half)'],
  [0x04, 'Hazard (spikes)'], [0x08, 'Water (swim)'],
  ...[0x41, 0x45, 0x43, 0x47, 0x81, 0xA1, 0xA5, 0x85, 0x83, 0xA3, 0xA7, 0x87].map((v) => [v, slopeName(v)]),
];
const physLabel = (v, l) => (typeof collNames[v] === 'string' && collNames[v].trim() ? collNames[v] : l);   // (a name given in the collision list wins)
const tv = $('t-view'), tctx = tv.getContext('2d');
const T = { key: null, layer: 'fg', img: null, collision: [], dirty: false, sel: null, zoom: 1, oy: 0, slots: null, cols: ATLAS_COLS };
// The library's tile numbers are in no visual order (they are sorted by their pixels). "As in the stage" lays the
// palette out like the stage's own layer instead: each tile where it first appears, repeats left blank, so walls,
// windows and doors look like themselves and a drag picks them up whole.
// Only the palette changes: tile numbers (and so every saved level and the tile physics) stay the same.
// Palette layouts (T.mode):
//   pieces the "stage" layout cut into the pieces that touch (a wall, a window, a ledge, a statue), each kept as it
//          looks on the stage, packed close together; single stray tiles last, the near-black ones (dark fill that
//          differs only by a few pixel values) shown once. Every other tile is still in the sheet ("Packed").
//   stage  each tile once, where the stage first shows it. Every stage row is kept (also rows with nothing new), so a
//          piece copied from here lands in line with the stage: dropping empty rows shifted copies up (Chapter 1's
//          background has two empty rows at the top, which put copied background art 32 px too high).
//   all    the stage exactly, every placement (repeats included) with each cell's own collision: copies come out whole.
//   used   every tile once, the ones the stage uses most (plain walls, floor ledges) first, few to a row.
//   packed tileset order (no slots: the atlas as it is).
//   mine   the player's own arrangement ("My layout"), kept per tileset by the server (an imported tileset keeps it in
//          its tileset.json, so share packs carry it): tiles moved around with Move tiles, columns of their choice.
async function tileLayout(key, layer, count, img = null, collision = null, order = $('t-order').value, fresh = false) {
  if (order === 'mine') return mineLayout(key, layer, count, img, collision, fresh);
  if (key.startsWith('custom:') || order === 'packed') return { slots: null, cols: ATLAS_COLS, mode: 'packed' };
  const c = await stageCells(key), W = c.meta.width, H = c.meta.height, n = W * H, grid = layer === 'bg' ? c.bg : c.fg;
  const uses = new Uint32Array(count), first = new Int32Array(count).fill(-1);
  for (let i = 0; i < n; i++) {
    const t = grid[i] & 0x7FFFFF;
    if (t && t < count) { uses[t]++; if (first[t] < 0) first[t] = i; }
  }
  const rest = [];   // tiles the stage never shows (none in the shipped stages), at the end
  for (let t = 1; t < count; t++) if (first[t] < 0) rest.push(t);
  const withRest = (slots, cols) => {
    if (!rest.length) return slots;
    const out = new Uint32Array(slots.length + Math.ceil(rest.length / cols) * cols);
    out.set(slots); out.set(rest, slots.length);
    return out;
  };
  if (order === 'used') {
    const cols = Math.max(4, Math.floor((tv.clientWidth || 200) / (CELL * 1.5)));
    const list = [];
    for (let t = 1; t < count; t++) if (first[t] >= 0) list.push(t);
    list.sort((a, b) => uses[b] - uses[a] || first[a] - first[b]);
    const slots = new Uint32Array(Math.ceil(list.length / cols) * cols);
    slots.set(list);
    return { slots: withRest(slots, cols), cols, mode: 'used', uses };
  }
  const slots = new Uint32Array(n);
  if (order === 'all') {
    for (let i = 0; i < n; i++) { const t = grid[i] & 0x7FFFFF; slots[i] = t && t < count ? t : 0; }
    return { slots: withRest(slots, W), cols: W, mode: 'all', uses, hit: c.hit, cells: n };
  }
  for (let t = 1; t < count; t++) if (first[t] >= 0) slots[first[t]] = t;
  if (order === 'pieces') return piecesLayout(slots, W, H, rest, img, uses, collision);
  return { slots: withRest(slots, W), cols: W, mode: 'stage', uses };
}
// "My layout": the saved arrangement, or (nothing saved, or `fresh` after Reset) a start: an imported tileset as its
// picture was imported (the server works that out), a library tileset from what the palette shows now (or Pieces).
// Every tile of the set is in it once: missing ones (Pieces shows near-black tiles once) go in rows at the end.
async function mineLayout(key, layer, count, img, collision, fresh) {
  await flushLayoutSave();   // (a change just saved is what the server gives back)
  const custom = key.startsWith('custom:');
  const r = await api('/api/tileset-layout?' + (custom ? 'name=' + encodeURIComponent(key.slice(7)) : `key=${encodeURIComponent(key)}&layer=${layer}`));
  let cols, slots;
  if (r.layout && ((!fresh && r.saved) || custom)) { cols = r.layout.cols; slots = r.layout.slots; }
  else {
    const cur = !fresh && T.key === key && T.layer === layer && T.img && T.mode !== 'mine' ? { slots: T.slots, cols: T.cols }
      : await tileLayout(key, layer, count, img, collision, custom ? 'packed' : 'pieces');
    cols = cur.cols; slots = cur.slots || Array.from({ length: count }, (_, t) => t);
  }
  const have = new Uint8Array(count), keep = new Uint32Array(Math.ceil(slots.length / cols) * cols);
  for (let i = 0; i < slots.length; i++) { const t = slots[i]; if (t > 0 && t < count && !have[t]) { have[t] = 1; keep[i] = t; } }
  const rest = [];
  for (let t = 1; t < count; t++) if (!have[t]) rest.push(t);
  let out = keep;
  if (rest.length) { out = new Uint32Array(keep.length + Math.ceil(rest.length / cols) * cols); out.set(keep); out.set(rest, keep.length); }
  return { slots: out, cols, mode: 'mine' };
}
// Move tiles: the block `from` goes to the top-left cell `to`; the tiles it lands on go into the cells it left (so no
// tile is ever lost or doubled). The layout grows downwards when the block is dropped below its end.
function moveTiles(from, to) {
  const w = from.c1 - from.c0 + 1, h = from.r1 - from.r0 + 1, cols = T.cols;
  if (to.r0 === from.r0 && to.c0 === from.c0) return false;
  const s = new Uint32Array(Math.max(tileRows(), to.r0 + h, from.r1 + 1) * cols);   // (a selection may reach past the end)
  s.set(T.slots);
  const src = [], tgt = [];
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) { src.push((from.r0 + y) * cols + from.c0 + x); tgt.push((to.r0 + y) * cols + to.c0 + x); }
  const inSrc = new Set(src), inTgt = new Set(tgt), moving = src.map((k) => s[k]);
  const displaced = tgt.filter((k) => !inSrc.has(k)).map((k) => s[k]);
  src.filter((k) => !inTgt.has(k)).forEach((k, i) => { s[k] = displaced[i]; });
  tgt.forEach((k, i) => { s[k] = moving[i]; });
  T.slots = s;
  return true;
}
// Saving "My layout": right after each change (a move, a column change: one click each), one save after another so
// they reach the server in order; reading a layout (mineLayout) and Reset wait for the saves still on their way.
function scheduleLayoutSave() {
  if (!T.img || T.mode !== 'mine' || !T.slots) return flushLayoutSave();   // (a tileset still loading: nothing of it)
  const key = T.key, layer = T.layer, layout = { cols: T.cols, slots: Array.from(T.slots) };
  T.layoutChain = flushLayoutSave().then(() => saveLayout(key, layer, layout));
  return T.layoutChain;
}
function flushLayoutSave() { return T.layoutChain || Promise.resolve(); }
async function saveLayout(key, layer, layout) {
  const body = key.startsWith('custom:') ? { name: key.slice(7), layout } : { library: key, layer, layout };
  try {
    await api('/api/tileset/layout', { method: 'POST', body: JSON.stringify(body) });
    return true;
  } catch (e) { status((layout ? 'Could not save your tile layout: ' : 'Could not forget your tile layout: ') + e.message, true); return false; }
}
// "Pieces": the stage layout's tiles (each once, where first shown) grouped into what touches (8 neighbours), within
// 24-cell squares so a long frame or wall becomes several pieces; each piece keeps its shape; packed in shelves.
const PIECE_CHUNK = 24, PIECE_COLS = 48;
function piecesCols() { return Math.max(8, Math.floor((tv.clientWidth || PIECE_COLS * CELL) / CELL)); }
function piecesLayout(slots, W, H, rest, img, uses, collision) {
  const dark = img ? darkTiles(img) : null, seen = new Uint8Array(W * H), pieces = [], loose = [];
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
    const i0 = y * W + x;
    if (!slots[i0] || seen[i0]) continue;
    const cells = [], stack = [i0]; seen[i0] = 1;
    let bx0 = x, by0 = y, bx1 = x, by1 = y;
    while (stack.length) {   // (8 neighbours: diagonal touches belong to the same piece)
      const i = stack.pop(), px = i % W, py = (i - px) / W;
      cells.push(i); bx0 = Math.min(bx0, px); bx1 = Math.max(bx1, px); by0 = Math.min(by0, py); by1 = Math.max(by1, py);
      for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) {
        const nx = px + dx, ny = py + dy;
        if (nx < 0 || ny < 0 || nx >= W || ny >= H) continue;
        const j = ny * W + nx;
        if (slots[j] && !seen[j]) { seen[j] = 1; stack.push(j); }
      }
    }
    if (cells.length < 2) { loose.push(slots[cells[0]]); continue; }   // (a single stray tile: listed at the end)
    if (bx1 - bx0 < PIECE_CHUNK && by1 - by0 < PIECE_CHUNK) { pieces.push(pieceOf(cells, W)); continue; }
    const parts = new Map();   // a large piece (a whole background picture): blocks of 24 x 24 from its own corner
    for (const i of cells) {
      const px = i % W, py = (i - px) / W, key = Math.floor((px - bx0) / PIECE_CHUNK) * 65536 + Math.floor((py - by0) / PIECE_CHUNK);
      if (!parts.has(key)) parts.set(key, []);
      parts.get(key).push(i);
    }
    for (const part of parts.values()) pieces.push(pieceOf(part, W));
  }
  // Tallest first (then in stage order), left to right in shelves with a one-cell gap.
  pieces.sort((a, b) => b.h - a.h || b.w - a.w || a.order - b.order);
  const cols = Math.max(piecesCols(), ...pieces.map((p) => p.w + 1));   // (as wide as the panel; wider only for a wider piece)
  const place = [];
  let sx = 0, sy = 0, shelfH = 0;
  for (const p of pieces) {
    if (sx + p.w > cols) { sx = 0; sy += shelfH + 1; shelfH = 0; }
    place.push([p, sx, sy]); sx += p.w + 1; shelfH = Math.max(shelfH, p.h);
  }
  const looseTiles = [], darkRep = new Map();   // (one near-black tile stands for the others with the same collision)
  for (const t2 of [...loose, ...rest]) {
    if (dark && dark[t2]) { const c = collision ? collision[t2] | 0 : 0; if (darkRep.has(c)) continue; darkRep.set(c, t2); }
    looseTiles.push(t2);
  }
  const looseY = place.length ? sy + shelfH + 2 : 0;
  const rows = looseY + Math.ceil(looseTiles.length / cols);
  const out = new Uint32Array(Math.max(1, rows) * cols);
  for (const [p, px, py] of place) for (const i of p.cells) {
    const x = i % W, y = (i - x) / W;
    out[(py + y - p.y) * cols + px + x - p.x] = slots[i];
  }
  looseTiles.forEach((t2, k) => { out[looseY * cols + k] = t2; });
  return { slots: out, cols, mode: 'pieces', uses, pieces: place.length, darkRep, dark };
}
function pieceOf(cells, W) {
  let bx0 = Infinity, by0 = Infinity, bx1 = -1, by1 = -1;
  for (const i of cells) { const x = i % W, y = (i - x) / W; bx0 = Math.min(bx0, x); bx1 = Math.max(bx1, x); by0 = Math.min(by0, y); by1 = Math.max(by1, y); }
  return { x: bx0, y: by0, w: bx1 - bx0 + 1, h: by1 - by0 + 1, cells, order: by0 * W + bx0 };
}
// Tiles that are all but black (every pixel opaque and darker than 24 of 255): dark fill, not shapes to pick.
const DARK_TILES = new WeakMap();
function darkTiles(img) {
  if (DARK_TILES.has(img)) return DARK_TILES.get(img);
  const c = document.createElement('canvas'); c.width = img.naturalWidth || img.width; c.height = img.naturalHeight || img.height;
  const x = c.getContext('2d', { willReadFrequently: true }); x.drawImage(img, 0, 0);
  const d = x.getImageData(0, 0, c.width, c.height).data, cols = Math.floor(c.width / CELL), rows = Math.floor(c.height / CELL);
  const out = new Uint8Array(cols * rows);
  for (let t2 = 1; t2 < out.length; t2++) {
    const tx = (t2 % cols) * CELL, ty = Math.floor(t2 / cols) * CELL;
    let ok = 1;
    for (let yy = 0; yy < CELL && ok; yy++) for (let xx = 0; xx < CELL; xx++) {
      const o = ((ty + yy) * c.width + tx + xx) * 4;
      if (d[o + 3] < 255 || d[o] > 24 || d[o + 1] > 24 || d[o + 2] > 24) { ok = 0; break; }
    }
    out[t2] = ok;
  }
  DARK_TILES.set(img, out);
  return out;
}
// Pieces laid out again for a new panel width (not while a palette drag is going on): the view stays where it was.
async function relayPieces() {
  if (T.mode !== 'pieces' || piecesCols() === T.laidCols || !T.key || !T.img) return;
  if (tdrag) { clearTimeout(T.relayTimer); T.relayTimer = setTimeout(relayPieces, 300); return; }
  const token = T.token, ox = T.ox, oy = T.oy;
  const lay = await tileLayout(T.key, T.layer, T.collision.length, T.img, T.collision).catch(() => null);
  if (!lay || T.token !== token || T.mode !== 'pieces' || tdrag) return;
  setTileLayout(lay); T.sel = null; T.ox = ox; T.oy = oy; clampTileView(); drawTiles();
}
function setTileLayout(lay) {
  Object.assign(T, { slots: lay.slots, cols: lay.cols, mode: lay.slots ? lay.mode : 'packed', uses: lay.uses || null, darkRep: lay.darkRep || null, darkSet: lay.dark || null, laidW: tv.clientWidth, laidCols: lay.mode === 'pieces' ? piecesCols() : 0,
                     stageHit: lay.hit || null, stageCellCount: lay.cells || 0 });
  $('t-mine').classList.toggle('hidden', T.mode !== 'mine');
  if (T.mode === 'mine') $('t-cols').value = T.cols;
}
function tileOrderInfo() {
  return { pieces: ', in pieces as on the stage', stage: ', laid out as in the stage (each tile once)', all: ', the stage with every placement', used: ', most used first',
           mine: ', in your own layout (tick Move tiles, then drag a selected block to move it)' }[T.mode] || '';
}
// The tile at palette row r, column c: 0 = a blank slot, -1 = outside the palette.
function slotTile(r, c) {
  if (c < 0 || c >= T.cols || r < 0) return -1;
  const k = r * T.cols + c;
  if (T.slots) return k < T.slots.length ? T.slots[k] : -1;
  return k < T.collision.length ? k : -1;
}
function tileRows() { return Math.ceil((T.slots ? T.slots.length : T.collision.length) / T.cols); }
function scrollToFirstTile() {   // a stage's top-left corner is often empty
  const k = T.slots ? T.slots.findIndex((t) => t > 0) : 0;
  T.ox = k > 0 ? Math.max(0, (k % T.cols - 1) * CELL) : 0; T.oy = k > 0 ? Math.floor(k / T.cols) * CELL : 0;
}
// Stages grouped as the game's chapter list shows them: the base game, then the official DLC, each in chapter order.
function stageGroups(stages, option) {
  const sorted = [...stages].sort((a, b) => a.def.chapter - b.def.chapter || a.key.localeCompare(b.key));
  return [['Base game', sorted.filter((s) => !s.package)], ['Official DLC', sorted.filter((s) => s.package)]]
    .filter(([, list]) => list.length).map(([label, list]) => `<optgroup label="${label}">${list.map(option).join('')}</optgroup>`).join('');
}
function stageLabel(s) { return `Ch ${s.def.chapter}` + (s.package ? ` ${pkgName(s.package)}` : ''); }
function tilesetChoices() {
  const mine = [...(S.customTilesets || [])].sort((a, b) => a.name.localeCompare(b.name));
  // One group per level (base game, then the official DLC, in chapter order) with its foreground and background tiles.
  const levels = [...S.index.stages].sort((a, b) => (!!a.package - !!b.package) || a.def.chapter - b.def.chapter || a.key.localeCompare(b.key));
  $('t-set').innerHTML = levels.map((s) => `<optgroup label="${esc(tpLevelLabel(s.key))}">` +
      `<option value="${s.key}|fg">${esc(stageLabel(s))} · foreground (${s.tiles_fg} tiles)</option>` +
      `<option value="${s.key}|bg">${esc(stageLabel(s))} · background (${s.tiles_bg} tiles)</option></optgroup>`).join('') +
    (mine.length ? `<optgroup label="Your tilesets">${mine.map((c) => `<option value="custom:${esc(c.name)}|both">${esc(c.name)} (${c.tiles | 0} tiles${c.rom ? ', from your ' + esc((RT.games.find((g) => g.game === c.rom_game) || {}).short || 'ROM') + (c.missing ? ': needs your ROM' : '') : ''})</option>`).join('')}</optgroup>` : '');
}
async function refreshCustomTilesets() {
  const r = await api('/api/tilesets');
  S.customTilesets = r.tilesets;
  const keep = $('t-set').value;
  tilesetChoices();
  if (keep) $('t-set').value = keep;
}
async function loadTileset(value) {
  const [key, layer] = value.split('|');
  // An imported tileset has no stage: Packed and My layout only (the stage layouts come back with a library tileset)
  const custom = key.startsWith('custom:'), ord = $('t-order');
  for (const o of ord.options) if (!['packed', 'mine'].includes(o.value)) o.disabled = custom;
  if (custom && !['packed', 'mine'].includes(ord.value)) { T.libOrder = ord.value; ord.value = 'packed'; }
  else if (!custom && T.libOrder && ord.value === 'packed') ord.value = T.libOrder;
  if (!custom) T.libOrder = null;
  const token = (T.token || 0) + 1;
  Object.assign(T, { key, layer, img: null, sel: null, dirty: false, oy: 0, token });
  let collision, img;
  const romRow = key.startsWith('custom:') && (S.customTilesets || []).find((c) => c.name === key.slice(7) && c.rom);
  if (romRow && romRow.missing && confirm(`Tileset ${romRow.name} comes from ${romRow.rom}, which this PC hasn't drawn yet (its tiles show see-through). Draw it from your own ROM now? (Pick the ROM in Import, Your own GBA / DS ROM, first.)`)) {
    await rebuildRomTileset(romRow.name);
  }
  if (key.startsWith('custom:')) {
    const meta = await api('/api/tileset?name=' + encodeURIComponent(key.slice(7)));
    collision = meta.collision.slice();
    img = await loadImage(`/tilesets/${key.slice(7)}/tiles.png?v=${Date.now()}`);
  } else {
    const [meta, over] = await Promise.all([fetch(`/library/${key}/stage.json`).then((r) => r.json()), api('/api/library-physics?key=' + key)]);
    collision = meta['tile_collision_' + layer].slice();
    for (const [t, v] of Object.entries(over[layer] || {})) collision[+t] = v;
    img = await loadImage(`/library/${key}/tiles_${layer}.png`);
  }
  let order, lay;
  do {   // (the order may be switched while this loads)
    order = $('t-order').value;
    lay = await tileLayout(key, layer, collision.length, img, collision).catch(() => ({ slots: null, cols: ATLAS_COLS, failed: true }));
  } while (order !== $('t-order').value && T.token === token);
  if (T.token !== token) return;   // another tileset was picked meanwhile
  if (lay.failed && order !== 'packed') { $('t-order').value = 'packed'; status(order === 'mine' ? 'Could not load your layout of this tileset: showing the tiles packed' : 'Could not lay the tiles out as in the stage: showing them packed', true); }
  setTileLayout(lay);
  T.collision = collision; T.img = img;
  $('tp-from-tiles').disabled = true;
  if (TP.tab === 'prefabs' && TP.scope === 'set') tpRender();
  T.zoom = (T.slots && T.mode !== 'used' ? 1 : 1.5) * (window.devicePixelRatio || 1);   // the stage layouts are wide: show more of them
  scrollToFirstTile(); clampTileView();
  $('t-info').textContent = `${T.collision.length} tiles${tileOrderInfo()}. Drag to select · wheel scrolls · Shift+wheel or right-drag pans · Ctrl+wheel zooms.`;
  drawTiles();
}
function drawTiles() {
  const d = window.devicePixelRatio || 1;
  tv.width = Math.round(tv.clientWidth * d); tv.height = Math.round(tv.clientHeight * d);
  // Pieces fill the panel's width: laid out again (once it settles) when the panel got wider or narrower, or was hidden
  if (T.mode === 'pieces' && tv.clientWidth > 0 && piecesCols() !== T.laidCols) {
    clearTimeout(T.relayTimer);
    T.relayTimer = setTimeout(relayPieces, 300);
  }
  tctx.setTransform(1, 0, 0, 1, 0, 0);
  tctx.fillStyle = '#111'; tctx.fillRect(0, 0, tv.width, tv.height);
  if (!T.img) return;
  const z = T.zoom;
  tctx.setTransform(z, 0, 0, z, -(T.ox || 0) * z, -T.oy * z);
  tctx.imageSmoothingEnabled = false;
  const rows = tileRows();
  const r0 = Math.max(0, Math.floor(T.oy / CELL)), r1 = Math.min(rows, r0 + Math.ceil(tv.height / z / CELL) + 1);
  const c0 = Math.max(0, Math.floor((T.ox || 0) / CELL)), c1 = Math.min(T.cols, c0 + Math.ceil(tv.width / z / CELL) + 1);
  if (!T.slots) tctx.drawImage(T.img, 0, 0);
  else {
    for (let r = r0; r < r1; r++) for (let c = c0; c < c1; c++) {
      const t = slotTile(r, c);
      if (t > 0) tctx.drawImage(T.img, (t % ATLAS_COLS) * CELL, Math.floor(t / ATLAS_COLS) * CELL, CELL, CELL, c * CELL, r * CELL, CELL, CELL);
    }
  }
  for (let r = r0; r < r1; r++) for (let c = c0; c < c1; c++) {
    const t = slotTile(r, c), v = t > 0 ? T.collision[t] : 0;
    if (!v) continue;
    tctx.fillStyle = COLL_COLOR[v] || '#fff';
    tctx.beginPath(); tctx.moveTo(c * CELL, r * CELL); tctx.lineTo(c * CELL + 7, r * CELL); tctx.lineTo(c * CELL, r * CELL + 7); tctx.fill();
  }
  if (T.sel) {
    const s = normSel(T.sel);
    tctx.strokeStyle = '#4fd1ff'; tctx.lineWidth = 2 / z;
    tctx.strokeRect(s.c0 * CELL, s.r0 * CELL, (s.c1 - s.c0 + 1) * CELL, (s.r1 - s.r0 + 1) * CELL);
  }
  if (tdrag && tdrag.move) {   // (the block being moved, where it would land)
    const f = tdrag.from, to = tdrag.to, w = f.c1 - f.c0 + 1, h = f.r1 - f.r0 + 1;
    tctx.globalAlpha = 0.7;
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      const t = slotTile(f.r0 + y, f.c0 + x);
      tctx.fillStyle = '#111'; tctx.fillRect((to.c0 + x) * CELL, (to.r0 + y) * CELL, CELL, CELL);
      if (t > 0) tctx.drawImage(T.img, (t % ATLAS_COLS) * CELL, Math.floor(t / ATLAS_COLS) * CELL, CELL, CELL, (to.c0 + x) * CELL, (to.r0 + y) * CELL, CELL, CELL);
    }
    tctx.globalAlpha = 1;
    tctx.setLineDash([4 / z, 3 / z]); tctx.strokeStyle = '#ffd34f';
    tctx.strokeRect(to.c0 * CELL, to.r0 * CELL, w * CELL, h * CELL);
    tctx.setLineDash([]);
  }
}
function normSel(s) { return { c0: Math.min(s.c0, s.c1), c1: Math.max(s.c0, s.c1), r0: Math.min(s.r0, s.r1), r1: Math.max(s.r0, s.r1) }; }
function tilePoint(e) {
  const r = tv.getBoundingClientRect(), d = window.devicePixelRatio || 1;
  const x = (T.ox || 0) + (e.clientX - r.left) * d / T.zoom, y = T.oy + (e.clientY - r.top) * d / T.zoom;
  return { c: Math.max(0, Math.min(T.cols - 1, Math.floor(x / CELL))), r: Math.max(0, Math.floor(y / CELL)) };
}
function clampTileView() {
  T.oy = Math.max(0, Math.min(Math.max(0, tileRows() * CELL - tv.height / T.zoom), T.oy));
  T.ox = Math.max(0, Math.min(Math.max(0, T.cols * CELL - tv.width / T.zoom), T.ox || 0));
}
let tdrag = null;
tv.addEventListener('contextmenu', (e) => e.preventDefault());
tv.addEventListener('wheel', (e) => {
  e.preventDefault();
  if (e.ctrlKey) T.zoom = Math.min(8, Math.max(T.slots ? 0.5 : 0.25, T.zoom * (e.deltaY < 0 ? 1.25 : 0.8)));   // (the wide layout draws tile by tile)
  else {
    T.ox = (T.ox || 0) + (e.deltaX || (e.shiftKey ? e.deltaY : 0)) / T.zoom;   // Shift+wheel arrives as deltaX in most browsers
    if (!e.shiftKey) T.oy += e.deltaY / T.zoom;
  }
  clampTileView(); drawTiles();
}, { passive: false });
tv.addEventListener('mousedown', (e) => {
  if (!T.img) return;
  if (e.button !== 0) { tdrag = { pan: true, sx: e.clientX, sy: e.clientY, ox: T.ox || 0, oy: T.oy }; return; }
  const p = tilePoint(e);
  if (T.mode === 'mine' && $('t-move').checked && T.sel) {
    const s = normSel(T.sel);
    if (p.r >= s.r0 && p.r <= s.r1 && p.c >= s.c0 && p.c <= s.c1) {   // (on the selection: pick the block up)
      tdrag = { move: true, from: s, gr: p.r, gc: p.c, to: { r0: s.r0, c0: s.c0 } };
      drawTiles();
      return;
    }
  }
  T.sel = { c0: p.c, r0: p.r, c1: p.c, r1: p.r };
  tdrag = { sel: true }; drawTiles();
});
window.addEventListener('mousemove', (e) => {
  if (!tdrag) return;
  if (tdrag.pan) {
    const d = window.devicePixelRatio || 1;
    T.ox = tdrag.ox - (e.clientX - tdrag.sx) * d / T.zoom; T.oy = tdrag.oy - (e.clientY - tdrag.sy) * d / T.zoom;
    clampTileView();
  } else if (tdrag.move) {
    const p = tilePoint(e), f = tdrag.from, w = f.c1 - f.c0 + 1;
    tdrag.to = { c0: Math.max(0, Math.min(T.cols - w, f.c0 + p.c - tdrag.gc)), r0: Math.max(0, f.r0 + p.r - tdrag.gr) };
  } else {
    const p = tilePoint(e);
    if (!T.sel) return;   // (the palette was laid out again meanwhile)
    T.sel.c1 = p.c; T.sel.r1 = p.r;
  }
  drawTiles();
});
window.addEventListener('mouseup', () => {
  if (!tdrag) return;
  const d = tdrag;
  tdrag = null;
  if (d.move) {
    if (T.mode === 'mine' && T.slots && T.img && !T.resetting && moveTiles(d.from, d.to)) {
      const w = d.from.c1 - d.from.c0, h = d.from.r1 - d.from.r0;
      T.sel = { c0: d.to.c0, r0: d.to.r0, c1: d.to.c0 + w, r1: d.to.r0 + h };
      scheduleLayoutSave(); brushFromTiles();
      status('Tiles moved: your layout is kept for this tileset');
    }
    drawTiles();
    return;
  }
  if (d.sel) { brushFromTiles(); setTool('stamp'); }
});
function selectedTiles() {
  if (!T.sel) return [];
  const s = normSel(T.sel), out = [];
  for (let r = s.r0; r <= s.r1; r++) for (let c = s.c0; c <= s.c1; c++) {
    const t = slotTile(r, c);
    if (t > 0) out.push(t);
  }
  return out;
}
function brushFromTiles() {
  if (!S.project || !T.sel) return;
  const s = normSel(T.sel), w = s.c1 - s.c0 + 1, h = s.r1 - s.r0 + 1, n = w * h;
  const ts = tilesetIndex(T.key) + 1, toBg = S.layer === 'bg';   // paints into the active tile layer
  const bgBit = !T.key.startsWith('custom:') && T.layer === 'bg' ? 0x800000 : 0;
  const b = { w, h, fg: new Uint32Array(n), bg: new Uint32Array(n), hit: new Uint32Array(n),
              useFg: !toBg, useBg: toBg, useHit: $('t-phys').checked, useRooms: false, ents: null, source: T.key, from: 'tiles',
              mask: T.slots ? new Uint8Array(n) : null };   // blank slots of the stage layout leave the level as it is
  // "Every placement" is the stage cell for cell: each cell keeps the stage's own collision, and cells with collision but
  // no tile on this layer (invisible walls, floors drawn on the other layer) come along too.
  const exact = T.mode === 'all' && T.stageHit;
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    const r = s.r0 + y, c = s.c0 + x, t = slotTile(r, c), i = y * w + x, k = r * T.cols + c;
    const cellHit = exact && k < T.stageCellCount ? T.stageHit[k] & 0xFF : 0;
    if (b.mask) b.mask[i] = t > 0 || cellHit ? 1 : 0;
    const v = t > 0 ? ((ts << 24) | bgBit | t) >>> 0 : 0;
    if (toBg) b.bg[i] = v; else b.fg[i] = v;
    b.hit[i] = exact ? cellHit : t > 0 ? T.collision[t] : 0;
  }
  S.brush = b; T.selBrush = b;   // (the brush the palette selection made: a layer switch makes it again)
  clearPickedPieces();
  $('tp-from-tiles').disabled = T.key.startsWith('custom:') || !selectedTiles().length;
  const one = n === 1 && slotTile(s.r0, s.c0) > 0 && T.uses ? `, used ${T.uses[slotTile(s.r0, s.c0)]}× in the stage` : '';
  $('t-info').textContent = `${selectedTiles().length} tiles selected${one} → brush ${w}×${h} into the ${toBg ? 'background' : 'foreground'}`;
  $('brush-info').textContent = `Brush: ${w}×${h} tiles from ${T.key}`;
}
// ---------------------------------------------------------------- eyedropper (Pick tool, I, or Alt-click)
// The tile under the cursor on the active tile layer becomes a 1×1 brush (with that cell's collision), and the palette
// switches to its tileset and selects it, so you also see where it sits and how often the stage uses it.
function pickTileAt(cx, cy, keepTool) {
  const p = S.project;
  if (!p || !inBounds(cx, cy)) return;
  const layer = S.layer === 'bg' ? 'bg' : 'fg', i = cy * p.width + cx, v = p[layer][i];
  if (!v) { status(`No ${layer === 'bg' ? 'background' : 'foreground'} tile at ${cx},${cy} to pick`, true); return; }
  const b = { w: 1, h: 1, fg: new Uint32Array(1), bg: new Uint32Array(1), hit: new Uint32Array(1), useFg: layer === 'fg', useBg: layer === 'bg',
              useHit: $('t-phys').checked, useRooms: false, ents: null, source: null, tilesets: p.tilesets.slice(), from: 'pick' };
  b[layer][0] = v; b.hit[0] = p.hit[i] & 0xFF; b.shapes = brushShapesOf(p, [p.hit[i]], [i]);
  S.brush = b; clearPickedPieces();
  const key = p.tilesets[(v >>> 24) - 1] || '?', sheet = (v & 0x800000) ? 'bg' : 'fg', t = v & 0x7FFFFF;
  $('brush-info').textContent = `Brush: tile ${t} (${key}, ${sheet === 'bg' ? 'background' : 'foreground'} sheet)`;
  status(`Picked tile ${t} from ${cx},${cy}${b.hit[0] ? ` with collision 0x${hex(b.hit[0])} (${collName(b.hit[0])})` : ''}: paint with it (Alt-click picks another)`);
  if (!keepTool) setTool('stamp');
  showPickedInPalette(key.startsWith('custom:') ? `${key}|both` : `${key}|${sheet}`, t).catch(() => {});
}
async function showPickedInPalette(want, t) {
  if (`${T.key}|${T.layer}` !== want) {
    if (T.dirty || ![...$('t-set').options].some((o) => o.value === want)) return;   // (unsaved tile physics: leave the palette alone)
    $('t-set').value = want;
    await loadTileset(want);
  }
  if (!T.img) return;
  let k = T.slots ? T.slots.indexOf(t) : t;
  if (k < 0 && T.darkRep && T.darkSet && T.darkSet[t]) {   // (a near-black tile Pieces shows once: select the one standing for it)
    const rep = T.darkRep.get(T.collision[t] | 0);
    if (rep !== undefined) k = T.slots.indexOf(rep);
  }
  if (k < 0 || (!T.slots && k >= T.collision.length)) return;
  const c = k % T.cols, r = Math.floor(k / T.cols);
  T.sel = { c0: c, r0: r, c1: c, r1: r };
  T.ox = c * CELL - tv.width / T.zoom / 2; T.oy = r * CELL - tv.height / T.zoom / 2;
  clampTileView(); drawTiles();
  const shown = T.slots ? slotTile(r, c) : t;
  $('t-info').textContent = shown !== t ? `Tile ${t} picked from the map (near-black; Pieces shows tile ${shown} for it: physics set here change tile ${shown} only). Drag here for more tiles.`
    : `Tile ${t} picked from the map${T.uses ? `: used ${T.uses[t]}× in the stage` : ''}. Drag here for more tiles.`;
}
function renderPhysicsPalette() {
  $('t-physics').innerHTML = '';
  for (const [v, l] of TILE_PHYSICS) {
    const b = document.createElement('button'), label = physLabel(v, l);
    b.type = 'button';
    b.style.borderLeftColor = COLL_COLOR[v] || '#000';
    const span = document.createElement('span'); span.textContent = label; b.appendChild(span);   // (long names end in …)
    b.title = `Collision 0x${hex(v)} (${label})` + (SLOPE[v] ? ': ' + slopeHelp(v) : '');
    b.onclick = () => {
      const tiles = selectedTiles();
      if (!tiles.length) { status('Select tiles first (drag on the tileset)', true); return; }
      for (const t of tiles) if (t) T.collision[t] = v;
      T.dirty = true; T.edits = (T.edits || 0) + 1;
      drawTiles();
      if (S.brush && S.brush.from === 'tiles' && S.brush.source === T.key) brushFromTiles();
      status(`${tiles.length} tiles set to ${label} — Save physics to keep it`);
    };
    $('t-physics').appendChild(b);
  }
  const keep = $('t-default').value;
  $('t-default').innerHTML = TILE_PHYSICS.map(([v, l]) => `<option value="${v}">${esc(physLabel(v, l))}</option>`).join('');
  if (keep !== '') $('t-default').value = keep;
}
function saveTilePhysics() {   // one at a time: library overrides are read, changed and written whole
  T.saveQueue = (T.saveQueue || Promise.resolve()).catch(() => {}).then(saveTilePhysicsNow);
  return T.saveQueue;
}
async function saveTilePhysicsNow() {
  if (!T.key || !T.img) { status('The tileset is still loading', true); return; }
  const key = T.key, layer = T.layer, collision = T.collision.slice(), edits = T.edits;   // as they are now
  try {
    if (key.startsWith('custom:')) {
      await api('/api/tileset/physics', { method: 'POST', body: JSON.stringify({ name: key.slice(7), collision }) });
    } else {
      const meta = await fetch(`/library/${key}/stage.json`).then((r) => r.json());
      const base = meta['tile_collision_' + layer], cur = await api('/api/library-physics?key=' + key);
      const diff = {};
      collision.forEach((v, t) => { if (v !== base[t]) diff[t] = v; });
      cur[layer] = diff;
      await api('/api/tileset/physics', { method: 'POST', body: JSON.stringify(Object.assign({ library: key }, cur)) });
    }
    if (T.key === key && T.edits === edits) T.dirty = false;
    status('Tile physics saved');
  } catch (e) { status('Saving physics failed: ' + e.message, true); }
}
function readFile(input) {
  return new Promise((res, rej) => {
    const f = input.files && input.files[0];
    if (!f) { rej(new Error('choose a picture first')); return; }
    const r = new FileReader();
    r.onload = () => res({ name: f.name, data: r.result });
    r.onerror = () => rej(r.error);
    r.readAsDataURL(f);
  });
}
async function importPicture() {
  if (!S.project) { status('Create or open a level first', true); return; }
  try {
    const file = await readFile($('t-file'));
    let name = ($('t-name').value.trim() || file.name.replace(/\.[^.]+$/, '')).replace(/[^A-Za-z0-9_-]/g, '_').slice(0, 48);
    const fit = $('t-fit').checked, p = S.project;
    status('Importing ' + file.name + '…');
    // Never replace an existing tileset: levels painted with it would show different tiles. Use name_2, _3…
    let r = null, name2 = name;
    for (let n = 2; !r; n++) {
      try {
        r = await api('/api/tileset/import', { method: 'POST', body: JSON.stringify({
          name: name2, image: file.data, scale_to: fit ? [p.width * CELL, p.height * CELL] : null }) });
      } catch (e) {
        if (e.code !== 'exists' || n > 99) throw e;
        name2 = `${name.slice(0, 44)}_${n}`;
      }
    }
    if (name2 !== name) status(`A tileset named ${name} exists; saved this one as ${name2}`);
    return await useImportedTileset(r.tileset, name2, 'picture ' + file.name, fit);
  } catch (e) { status('Import failed: ' + e.message, true); return false; }
}
// A tileset just imported (a picture, or a ROM's room): its default physics, the palette shows it, and the whole picture
// becomes the brush (fit: painted as the level's background at once).
async function useImportedTileset(meta, name, what, fit) {
  {
    const key = 'custom:' + name, physics = +$('t-default').value;
    if (physics && !fit) {   // every non-empty tile gets the chosen default physics
      meta.collision = meta.collision.map((v, t) => (t ? physics : 0));
      await api('/api/tileset/physics', { method: 'POST', body: JSON.stringify({ name, collision: meta.collision }) });
    }
    await ensureAtlas(key, true);
    S.chunks.clear();
    await refreshCustomTilesets();
    $('t-set').value = key + '|both';
    if (!T.dirty || confirm('Tile physics changes on the open tileset are not saved. Open the imported tileset anyway?')) {
      await loadTileset(key + '|both');
    } else $('t-set').value = `${T.key}|${T.layer}`;   // keep the list showing the tileset that stays open
    const ts = tilesetIndex(key) + 1, c = meta.cells, n = c.w * c.h;
    const toBg = fit || $('t-layer').value === 'bg';
    const b = { w: c.w, h: c.h, fg: new Uint32Array(n), bg: new Uint32Array(n), hit: new Uint32Array(n),
                useFg: !toBg, useBg: toBg, useHit: !fit && $('t-phys').checked, useRooms: false, ents: null, source: key };
    c.ids.forEach((t, i) => {
      const v = t ? ((ts << 24) | t) >>> 0 : 0;
      if (toBg) b.bg[i] = v; else b.fg[i] = v;
      b.hit[i] = meta.collision[t] || 0;
    });
    S.brush = b; clearPickedPieces();
    if (fit) {
      snapshot(); applyBrushAt(0, 0); draw();
      status(`Imported ${what} as the level background (${meta.tiles} tiles)`);
    } else {
      setTool('stamp');
      status(`Imported ${what}: ${meta.tiles} tiles. Click on the map to place it (top-left corner).`);
    }
    $('brush-info').textContent = `Brush: ${c.w}×${c.h} from ${what}`;
    return true;
  }
}

// ---------------------------------------------------------------- tiles and backgrounds from the player's own ROMs
// (hodlib/romtiles.py GAMES). A tileset made this way keeps only its recipe in a share pack
// or chapter: each player's own ROM draws the tiles.
const RT = { games: [], rooms: [] };
function importSource() {
  const rom = $('t-src').value === 'rom';
  document.querySelectorAll('#dlg-import .t-src-file').forEach((e) => e.classList.toggle('hidden', rom));
  document.querySelectorAll('#dlg-import .t-src-rom').forEach((e) => e.classList.toggle('hidden', !rom));
  if (rom && !RT.games.length) romGames();
}
async function romGames(pick) {
  try {
    const r = await api('/api/romtiles');
    RT.games = r.games;
    const keep = pick || $('rt-game').value;
    $('rt-game').innerHTML = RT.games.map((g) => `<option value="${esc(g.game)}">${esc(g.name)}${g.have ? '' : ' (pick your ROM)'}</option>`).join('');
    if (keep && RT.games.some((g) => g.game === keep)) $('rt-game').value = keep;
    else { const have = RT.games.find((g) => g.have); if (have) $('rt-game').value = have.game; }
    await romRooms();
  } catch (e) { status('ROM tiles: ' + e.message, true); }
}
async function romPick() {
  try {
    status('Choose your ROM in the window that opened…');
    const r = await api('/api/romtiles/pick', { method: 'POST', body: '{}' });
    if (r.cancelled) { status('No ROM chosen'); return; }
    status('ROM found: ' + ((r.games.find((g) => g.game === r.game) || {}).name || r.game));
    await romGames(r.game);
  } catch (e) { status('That ROM: ' + e.message, true); }
}
async function romRooms() {
  const g = RT.games.find((x) => x.game === $('rt-game').value);
  RT.rooms = [];
  $('rt-room').innerHTML = ''; $('rt-layer').innerHTML = '';
  if (!g || !g.have) { $('rt-info').textContent = g ? `Pick your own ${g.name} ROM first.` : ''; $('rt-preview').removeAttribute('src'); return; }
  $('rt-info').textContent = 'Reading the rooms…';
  const r = await api('/api/romtiles/rooms?game=' + encodeURIComponent(g.game));
  RT.rooms = r.rooms;
  $('rt-room').innerHTML = RT.rooms.map((m, i) => {
    const big = m.layers.reduce((a, l) => (l.w * l.h > a.w * a.h ? l : a), m.layers[0]);
    return `<option value="${i}">Sector ${m.sector}, room ${m.room} (${big.w}×${big.h} px)</option>`;
  }).join('');
  romLayers();
}
function romLayers() {
  const m = RT.rooms[+$('rt-room').value];
  $('rt-layer').innerHTML = m ? m.layers.map((l) => `<option value="${l.layer}">Layer ${l.layer} (${l.w}×${l.h} px${l.scroll === 0 ? ', fixed: a backdrop' : ''})</option>`).join('') : '';
  romPreview();
}
function romRecipe() {
  const m = RT.rooms[+$('rt-room').value];
  if (!m) return null;
  const part = $('rt-part').value;
  return { game: $('rt-game').value, sector: m.sector, room: m.room, layer: +$('rt-layer').value,
           part: part === 'tiles' ? 'tiles' : 'layer', scale: +$('rt-scale').value };
}
function romPictureUrl(r, thumb) {
  return `/api/romtiles/picture?game=${encodeURIComponent(r.game)}&sector=${r.sector}&room=${r.room}&layer=${r.layer}&part=${r.part}&scale=${r.scale || 1}` +
    (r.sha256 ? '&sha256=' + encodeURIComponent(r.sha256) : '') + (thumb ? '&thumb=' + thumb : '');
}
async function romPreview() {
  const r = romRecipe();
  if (!r) { $('rt-preview').removeAttribute('src'); return; }
  const token = (RT.token || 0) + 1;
  RT.token = token;
  try {
    const res = await fetch(romPictureUrl(r, 512), { cache: 'no-store' });
    if (RT.token !== token) return;
    if (!res.ok) throw new Error((await res.json().catch(() => ({}))).error || res.statusText);
    const size = res.headers.get('X-Picture-Size') || '';
    $('rt-preview').src = URL.createObjectURL(await res.blob());
    $('rt-info').textContent = `${size.replace('x', '×')} px` + ($('rt-part').value === 'far' ? ': the level\'s parallax background' :
      $('rt-part').value === 'tiles' ? ': every block of the tileset' : ': the layer as the game lays it out');
    if (!$('t-name').value || $('t-name').dataset.auto === '1') {
      const g = RT.games.find((x) => x.game === r.game);
      $('t-name').value = `${(g ? g.short : r.game).replace(/[^A-Za-z]/g, '').toLowerCase().slice(0, 12)}_s${r.sector}_r${r.room}_l${r.layer}${r.part === 'tiles' ? '_tiles' : ''}`;
      $('t-name').dataset.auto = '1';
    }
  } catch (e) { if (RT.token === token) $('rt-info').textContent = 'Can\'t draw that layer: ' + e.message; }
}
async function importRom() {
  if (!S.project) { status('Create or open a level first', true); return false; }
  const r = romRecipe();
  if (!r) { status('Pick your ROM and a room first', true); return false; }
  const g = RT.games.find((x) => x.game === r.game) || {};
  const what = `${g.short || r.game} sector ${r.sector} room ${r.room} layer ${r.layer}`;
  try {
    if ($('rt-part').value === 'far') {   // the parallax background: only the recipe is kept (its sha256 from the import)
      status('Drawing ' + what + '…');
      const t = await api('/api/romtiles/recipe', { method: 'POST', body: JSON.stringify({ recipe: r }) });
      snapshot();
      S.project.far_rom = t.recipe;
      $('l-far-rom').textContent = what;
      await loadFar();
      status(`${what} is the level's parallax background now`);
      return true;
    }
    let name = ($('t-name').value.trim() || what).replace(/[^A-Za-z0-9_-]/g, '_').slice(0, 48);
    status('Importing ' + what + '…');
    let res = null, name2 = name;
    // (a tileset this level uses that is gone, and nobody knows which picture it was: its name isn't given to another one)
    const lost = (nm) => S.project.tilesets.includes('custom:' + nm) && !(S.project.rom_tilesets || {})['custom:' + nm];
    for (let n = 2; !res; n++) {
      if (lost(name2) && n < 99) { name2 = `${name.slice(0, 44)}_${n}`; continue; }
      try {
        res = await api('/api/tileset/import_rom', { method: 'POST', body: JSON.stringify({ name: name2, recipe: r }) });
      } catch (e) {
        if (e.code !== 'exists' || n > 99) throw e;
        name2 = `${name.slice(0, 44)}_${n}`;
      }
    }
    $('t-name').value = ''; $('t-name').dataset.auto = '1';
    return await useImportedTileset(res.tileset, name2, what, false);
  } catch (e) { status('Import failed: ' + e.message, true); return false; }
}
async function rebuildRomTileset(name) {
  try {
    await api('/api/tileset/rebuild', { method: 'POST', body: JSON.stringify({ name }) });
    await ensureAtlas('custom:' + name, true);
    S.chunks.clear();
    await refreshCustomTilesets();
    draw();
    status(`Tileset ${name} drawn from your ROM`);
  } catch (e) { status(`Tileset ${name}: ${e.message}`, true); }
}
async function uploadFarPicture() {
  try {
    const file = await readFile($('l-far-upload'));
    const m = file.name.match(/^(.*?)(\.[A-Za-z]+)?$/);
    const name = (m[1].replace(/[^A-Za-z0-9_.-]/g, '_').slice(0, 50) || 'picture') + (m[2] || '.png').toLowerCase();
    // The server keeps existing pictures (other levels may use them) and may store this one under a new name.
    const r = await api('/api/asset', { method: 'POST', body: JSON.stringify({ name, image: file.data }) });
    await refreshProjects();
    $('l-far-image').value = r.name;
    applyLevel();
    status(`Uploaded ${r.name} as the far background`);
  } catch (e) { status('Upload failed: ' + e.message, true); }
}

// ---------------------------------------------------------------- catalog
// Enemies a patrol path can move (/api/index "paths", hodlib/enemypaths.py): all {record name: flies; walkers follow the
// path's x only, on their floor}, moved: those the game these tools are set to moves, why: what keeps a DLC enemy from it
const pathInfo = () => (S.index && S.index.paths) || { all: {}, moved: [], why: {}, dlc_copies: false };
// Common names from the Castlevania Wiki's Harmony of Despair bestiary, matched to the internal names by the chapters
// each appears in (the stage data) and by look. Shown first, with the internal name beside it, and searchable.
const ENEMY_NAMES = {
  zombi: 'Zombie', armc02: 'Bat', ya_skl: 'Skeleton', sf_bor: 'Ghost', axe_am: 'Axe Knight', eye: 'Peeping Eye',
  amala: 'Amalaric Sniper', nirus: 'Fleaman', fm68: 'Merman', boosk: 'Spittle Bone', honeb: 'Bone Pillar', minoHD: 'Minotaur',
  sf_une: 'Une', syoku: 'Man-eating Plant', matan0: 'Moldy Corpse', ent: 'Treant', pros: 'Persephone', oferia: 'Frozen Shade',
  fu_he: 'Ectoplasm', imp: 'Imp', wdrag: 'White Dragon', maze: 'Aliorumnas', sakyu: 'Succubus', grasha: 'Glasya Labolas',
  cyupa: 'Cave Troll', medusa: 'Medusa Head', majo: 'Witch', succ: 'Yorick', frdm: 'Fire Demon', buer: 'Buer',
  snip0: 'Lerajie', troop: 'Gurkha Master', dula00: 'Dullahan', harpy: 'Harpy', fu_sg: 'Skeleton Gunman', disk00: 'Disc Armor',
  sedm: 'Sea Demon', halfh: 'Dead Warrior', YA_SK7: 'Nova Skeleton', evil: 'Malachi', thdm: 'Thunder Demon', spec00: 'Specter',
  final: 'Final Guard', frank: 'The Creature', mimi00: 'Mimic', mum: 'Mummy',
  fafni: 'Gergoth', puppet: 'Puppet Master', last: 'Menace', brau: 'Brauner', death: 'Death', x1dr00: 'Dracula', asyu: 'Astarte',
  DLL_PSfishh: 'Fish Head', DLL_PSkillerf: 'Killer Fish', DLL_PSukobach: 'Ukoback', DLL_Region: 'Legion',
  DLL_PSgaibon: 'Gaibon', DLL_PsBeel: 'Beelzebub', DLL_PSanfauglir: 'Warg', DLL_PSberrigan: 'Slogra',
  DLL_FCzombi: 'R. Zombie', DLL_FClance: 'R. Black Knight', DLL_FCaxe: 'R. Axe-Man', DLL_FCpanther: 'R. Black Leopard',
  DLL_FCghost: 'R. Ghost', DLL_FCbat: 'R. Vampire Bat', DLL_FCbonep: 'R. Dragon Cannon', DLL_FCcrow: 'R. Raven',
  DLL_FCredskl: 'R. Red Skeleton', DLL_FCskl: 'R. Skeleton', DLL_FCwhitedra: 'R. Skele-Dragon', DLL_FCmeduhead: 'R. Medusa',
  DLL_FCnomi: 'R. Hunchback', DLL_FCfishman: 'R. Fish Man', DLL_FCaltair: 'R. Eagle', DLL_FCbigbat: 'R. Phantom Bat',
  DLL_FCmedusa: 'R. Queen Medusa', DLL_FCmummy: 'R. Mummy Man', DLL_FCfranc: 'R. The Creature', DLL_FCdeath: 'R. Grim Reaper',
  DLL_FcDracula: 'R. The Count', DLL_FuFugubara: 'Kung Fugu', DLL_FuHisyouka: 'Flying Flower', DLL_FuHannya: "Pejora's Mask",
  DLL_FuKetsugan: 'Peepilliary', DLL_FuHiguruma: 'Gyropyre', DLL_FuDokugan: 'Decapiclops', DLL_FuKyokotsu: 'Oxocutioner',
  DLL_FuRyukibi: 'Chimyriad', DLL_FuSimon: 'Hellmont', DLL_Ryukotsu: 'Ryukotsuki',
};
// Extra notes on behaviour (tooltips), from the game code (docs/research/WATER_ARMC02_LEDGES.md).
const ENEMY_NOTE = {
  armc02: 'Hangs under the first ceiling above it and flies off when a player passes below',
  fm68: 'Swims in water (0x08 collision or a pool) and leaps out',
  zombi: 'Rises from the floor',
};
function enemyName(name) {
  if (typeof name === 'string' && name[0] === '@') { const c = customOf(name); return c ? c.name : 'missing custom enemy'; }
  if (ceIsMod(name)) { const b = ceBaseInfo(name); return b ? b.title : name.slice(name.indexOf('/') + 1); }
  return ENEMY_NAMES[name] || '';
}
function enemyLabel(name) {
  const cu = customOf(name);
  if (cu) return cu.own ? `${cu.name} (yours, made from scratch)` : ceIsMod(cu.base) ? `${cu.name} (from the game mod ${ceModTitle(cu.base)})`
    : `${cu.name} (yours, moves like ${ENEMY_NAMES[cu.base] || cu.base})`;
  if (name === 'own') return 'made from scratch';
  if (ceIsMod(name)) return `${enemyName(name)} (from the game mod ${ceModTitle(name)})`;
  const c = ENEMY_NAMES[name]; return c ? `${c} (${name})` : name;
}
// List rows: the common name with the internal one under it, small (the lists are too narrow for both on one line).
function nameHTML(name, kind) {
  const cu = kind !== 'gimmick' && customOf(name);
  if (cu) return `<span class="nm2"><span>${esc(cu.name)}</span><span class="muted small">${cu.own ? 'made from scratch' : ceIsMod(cu.base) ? 'from ' + esc(ceModTitle(cu.base)) : 'like ' + esc(ENEMY_NAMES[cu.base] || cu.base)}</span></span>`;
  if (kind !== 'gimmick' && ceIsMod(name)) return `<span class="nm2"><span>${esc(enemyName(name))}</span><span class="muted small">${esc(ceModTitle(name))}</span></span>`;
  const c = kind !== 'gimmick' && ENEMY_NAMES[name];
  return c ? `<span class="nm2"><span>${esc(c)}</span><span class="muted small">${esc(name)}</span></span>` : esc(name);
}
function renderCatalog() {
  const f = $('cat-filter').value.toLowerCase(), pk = $('cat-pkg').value;
  const keep = (it) => (!f || it.name.toLowerCase().includes(f) || enemyName(it.name).toLowerCase().includes(f) ||
                        (ENEMY_NOTE[it.name] || '').toLowerCase().includes(f)) && (pk === '' || it.packages.includes(+pk));
  const fill = (ul, items, kind) => {
    ul.innerHTML = '';
    const byName = (it) => (kind === 'gimmick' ? it.name : enemyName(it.name) || it.name);   // sorted by the name shown first
    for (const it of items.filter(keep).sort((a, b) => byName(a).localeCompare(byName(b), undefined, { sensitivity: 'base' }))) {
      const li = document.createElement('li');
      const pic = kind !== 'gimmick' && portraitSrc(it.name), thumb = kind !== 'gimmick' ? spriteThumb(it.name) : gimmickThumb(it.name);
      const icon = thumb ? `<img src="${thumb}" alt="">` : pic ? `<img src="${esc(pic)}" alt="">`
        : kind === 'gimmick' ? `<b class="gicon" style="background:${gimmickStyle(it.name).color}">${gimmickStyle(it.name).glyph}</b>` : '';
      const common = kind !== 'gimmick' && enemyName(it.name), note = kind !== 'gimmick' && ENEMY_NOTE[it.name];
      li.dataset.name = it.name;
      li.innerHTML = `<span class="item">${icon}${nameHTML(it.name, kind)}</span>` +
        `<span class="tag">${it.modenemy ? (it.modenemy.added ? 'added game mod' : 'game mod') + (it.modenemy.boss ? ', boss' : '') : it.custom ? 'yours' : it.packages.map(pkgName).join(', ')}</span>`;
      if (it.modenemy) {   // (an enemy from a game mod: placed as a custom enemy of the level, made on the first pick)
        if (!it.modenemy.installed) li.classList.add('muted');
        li.title = `${enemyLabel(it.name)}${it.modenemy.boss ? ', a boss (one per stage)' : ''}` +
          (it.modenemy.installed ? (it.modenemy.ready ? '' : `\n${it.modenemy.why || ''}`) : `\nNot usable: ${it.modenemy.why || 'its game mod is not made on this PC'}`) +
          '\nClick, then click on the map to place it (it becomes one of the level\'s custom enemies)\n' + it.name;
        li.onclick = () => modPick(it.modenemy);
        ul.appendChild(li);
        continue;
      }
      if (S.pick && S.pick.kind === kind && S.pick.name === it.name) li.classList.add('active');
      li.title = it.custom ? `${it.custom.name}: your enemy type, ${it.custom.own ? 'made from scratch' : ceIsMod(it.custom.base) ? `from the game mod ${ceModTitle(it.custom.base)} (${it.custom.base})` : 'moving like ' + enemyLabel(it.custom.base)} (double-click to edit it)`
        : (common ? `${common} (${it.name})\n` : '') + (note ? note + '\n' : '') + 'Used in: ' + it.stages.join(', ');
      if (it.custom) li.ondblclick = () => ceOpen(it.custom.id);
      li.onclick = () => {
        // Stage-origin objects (x = y = 0) keep absolute coordinates in their params: prefer a normal template.
        const all = kind === 'gimmick' ? Object.values(it.templates) : [it.template];
        const template = all.find((t) => t.x || t.y) || all[0];
        S.pick = { kind, name: it.name, template };
        setTool(kind === 'gimmick' ? 'gimmick' : 'enemy');
        // (a custom enemy by its own name, not its "@id")
        status(`Click on the map to place ${it.custom ? it.custom.name : it.name}` + (kind === 'gimmick' && it.parents.length ? ` (usually driven by: ${it.parents.join(', ')})` : ''));
        renderCatalog();
      };
      ul.appendChild(li);
    }
  };
  fill($('cat-custom'), customEntries(), 'enemy');
  const mods = modEntries();
  fill($('cat-mod'), mods, 'enemy');
  $('cat-mod-label').classList.toggle('hidden', !mods.length);
  fill($('cat-enemies'), S.index.enemies, 'enemy');
  fill($('cat-spawners'), S.index.spawners, 'spawner');
  fill($('cat-gimmicks'), S.index.gimmicks, 'gimmick');
}

// ---------------------------------------------------------------- custom enemies (hodlib/customenemies.py)
// A custom enemy is an enemy type of this level's own: a DLC enemy's code (it moves and attacks like that one) with
// its own name, stats, drops, colours and bestiary entry. Placed ones are named "@<id>"; the build gives them their
// names in the game. Colours belong to the sprite files, so custom enemies made from one base (or from two bases that
// share a sprite, like the R. Black Knight and Axe-Man) share them.
const CE = { sel: null, sprites: {}, rows: {}, catTimer: 0, snapFor: null, raf: 0, t0: 0, lib: null };
// A colour set as levels keep it (hodlib/customenemies.clean_art): hue, saturation, light, single colours, and the
// repainted sprite pages made in the Enemy Maker ({csr file: picture}). null when nothing is set.
function cleanEnemyArt(a) {
  if (!a || typeof a !== 'object') return null;
  const o = {};
  for (const [k, lo, hi] of [['hue', -360, 360], ['sat', 0, 300], ['light', 0, 300]]) if (a[k] !== undefined && Number.isFinite(+a[k])) o[k] = Math.max(lo, Math.min(hi, +a[k]));
  if (typeof a.tint === 'string' && /^#?[0-9a-fA-F]{6}$/.test(a.tint)) {   // (quick variants: a tint and palette-row swaps)
    o.tint = '#' + a.tint.replace('#', '').toLowerCase();
    if (a.tint_amount !== undefined && Number.isFinite(+a.tint_amount)) o.tint_amount = Math.max(0, Math.min(100, +a.tint_amount));
  }
  const swap = {};
  for (const [row, from] of Object.entries(a.swap && typeof a.swap === 'object' ? a.swap : {})) {
    if (/^\d{1,3}$/.test(row) && +row <= 255 && Number.isInteger(from) && from >= 0 && from < 256 && +row !== from) swap[String(+row)] = from;
  }
  if (Object.keys(swap).length) o.swap = swap;
  const cols = {};
  for (const [key, v] of Object.entries(a.colors && typeof a.colors === 'object' ? a.colors : {})) {
    if (/^\d{1,3}:\d{1,2}$/.test(key) && typeof v === 'string' && /^#?[0-9a-fA-F]{6}$/.test(v)) cols[key] = '#' + v.replace('#', '').toLowerCase();
  }
  if (Object.keys(cols).length) o.colors = cols;
  const pages = {};
  for (const [csr, pic] of Object.entries(a.pages && typeof a.pages === 'object' ? a.pages : {})) {
    if (/^[A-Za-z0-9_]{1,40}\.csr$/i.test(csr) && typeof pic === 'string' && /^[A-Za-z0-9_\- .]{1,64}\.png$/i.test(pic)) pages[csr] = pic;
  }
  if (Object.keys(pages).length) o.pages = pages;
  return Object.keys(o).length ? o : null;
}
// A custom enemy's look: the own colours of a clone or of a copy of a base-game enemy (its own sprite folder), else
// those of its base's sprite folder in this level.
function ceOwnLook(c) { return !!(c && (c.clone || ceIsBaseGame(c.base))); }
function ceLook(c) { return ceOwnLook(c) ? (c.art || {}) : ceArt(c ? c.base : ''); }
function ceLookKey(c) { return ceOwnLook(c) ? 'clone:' + c.id + '|' + JSON.stringify(c.art || {}) : ceKey(c.base); }
function ceList() { return (S.project && S.project.custom_enemies) || []; }
function customOf(name) { return typeof name === 'string' && name[0] === '@' ? ceList().find((c) => '@' + c.id === name) || null : null; }
function baseOf(name) { const c = customOf(name); return c ? c.base : name; }
function ceBaseInfo(base) { return ((S.index && S.index.custom_enemy_bases) || []).find((b) => b.name === base) || null; }
function ceFolder(base) { const b = ceBaseInfo(base); return b ? b.art : base; }
// A base-game enemy as base (hodlib/customenemies.py BASE_GAME): no module; colours and an AI of its own come from the
// Enemy Maker (run by the HoD proxy), and it appears in the game only with the HoD proxy next to it.
function ceIsBaseGame(base) { const b = ceBaseInfo(base); return !!(b && b.basegame); }
// An enemy from a game mod (hodlib/customenemies mod_enemies, CATACOMBS_PORT.md L2): base "mod:<mod id>/<module>". Its
// module, sprites, picture and sounds are the mod's (made on this PC by the Mod Loader when the mod is on); the level
// holds its name, stats and drops. The server lists the ones whose kit is here (custom_enemy_bases, modenemy set).
function ceIsMod(base) { return typeof base === 'string' && base.startsWith('mod:'); }
function ceModId(base) { return ceIsMod(base) ? base.slice(4, base.indexOf('/') > 4 ? base.indexOf('/') : undefined) : ''; }
function ceModTitle(base) { const id = ceModId(base), m = ((S.index && S.index.game_mods) || {})[id]; return (m && m.title) || id; }
// Bosses: the game's own (BOSSES), custom enemies made from them, and game mod enemies that are bosses (one per stage).
// A custom enemy's own boss setting (the Enemy Maker's "Counts as the stage's boss"): a clone's clone.boss, a base-game
// copy's boss; undefined = as its base.
function ceBossSet(c) {
  if (c && c.own) return c.own.boss === true;   // (made from scratch: a boss only when set)
  const v = c ? (c.clone ? c.clone.boss : c.boss) : undefined;
  return typeof v === 'boolean' ? v : undefined;
}
// Whether a placement's enemy starts boss music of its own (ANY_ENEMY_BOSS.md §2): a stock boss or a copy of one, a
// clone, DLC or game-mod boss, or one made from scratch with the boss setting. A base-game copy of a normal enemy made
// a boss in the Enemy Maker has none (the Stage boss row gives it the stage's).
function ownBossMusic(name) {
  if (!isBossName(name)) return false;
  const c = customOf(name), b = baseOf(name);
  return !(c && ceIsBaseGame(b) && !BOSSES.has(b));
}
const BIG_HP = 16777216;   // (hodlib/bossrules.py BIG_HP)
function isBossName(name) {
  const b = baseOf(name), set = ceBossSet(customOf(name));
  if (set !== undefined) return set;   // (made a boss, or a boss made a normal enemy, in the Enemy Maker)
  return BOSSES.has(b) || (ceIsMod(b) && !!(ceBaseInfo(b) || {}).boss);
}
// Palette entries for the game mods' enemies (placed through a custom enemy of the level: modPick).
function modEntries() {
  return ((S.index && S.index.custom_enemy_bases) || []).filter((b) => b.modenemy).map((b) => ({ name: b.name, modenemy: b, packages: [], stages: [],
    flag_variants: {}, template: { name: b.name, x: 0, y: 0, flags: 0, params: '0000000000000000' } }));
}
// The level's custom enemy made from a game mod's enemy: the first one, or a new one (null: said why not).
function modCustom(b) {
  if (!S.project) return null;
  if (!b.installed) { status(`${enemyName(b.name)}: ${b.why || 'its game mod is not made on this PC'} (turn the mod on in the Mod Loader's Game mods)`, true); return null; }
  let c = ceList().find((x) => x.base === b.name);
  if (!c) {
    const lim = ceLimits();
    if (ceList().length >= lim.per_level) { status(`A level can have ${lim.per_level} custom enemies (game mod enemies count too)`, true); return null; }
    snapshot();
    if (!S.project.custom_enemies) S.project.custom_enemies = [];
    c = ceFromBase(b.name);
    S.project.custom_enemies.push(c);
    touch();
  }
  return c;
}
// Picking a game mod enemy in the palette: ready to place.
function modPick(b) {
  const c = modCustom(b);
  if (!c) return;
  S.pick = { kind: 'enemy', name: '@' + c.id, template: { name: '@' + c.id, x: 0, y: 0, flags: 0, params: '0000000000000000' } };
  setTool('enemy');
  status(`Click on the map to place ${c.name} (from the game mod ${ceModTitle(b.name)})` + (b.boss ? ': a boss, one per stage' : '') + (b.ready ? '' : ` — ${b.why || 'not ready to install yet'}`));
  renderCatalog();
}
// Whether a recoloured variant of this base draws from sprite files of its own names in the game the tools are set to
// (OpenHoD, customenemies.variant_colours_refused): then nothing else that loads the official files changes its colours.
function ceOwnColours(base) { return (((S.index || {}).custom_enemy_limits || {}).own_colours || []).includes(base); }
function ceArt(base) { return ((S.project && S.project.enemy_art) || {})[ceFolder(base)] || {}; }
function ceArtEdited(a) {
  return !!(a && ((+a.hue || 0) || (a.sat !== undefined && +a.sat !== 100) || (a.light !== undefined && +a.light !== 100) || a.tint ||
    Object.keys(a.swap || {}).length || Object.keys(a.colors || {}).length || Object.keys(a.pages || {}).length));   // (repainted pages count too)
}
function ceKey(base) { return base + '|' + JSON.stringify(ceArt(base)); }
function ceLimits() {   // (per_base null from the server: no limit; JS takes any number for >= null)
  const lim = (S.index && S.index.custom_enemy_limits) || { per_level: 10, per_base: 5, packages: [9, 10, 17, 18, 19, 20], elements: [] };
  return lim.per_base === null ? { ...lim, per_base: Infinity } : lim;
}
// Catalog entries for the level's custom enemies (placed like the game's own types).
function customEntries() {   // (placed like its base: the shipped stages' flags, parameters and facing for it)
  return ceList().map((c) => {
    const b = S.index && S.index.enemies.find((x) => x.name === c.base);
    const t = b && b.template ? clone(b.template) : { x: 0, y: 0, flags: 0, params: '0000000000000000' };
    return { name: '@' + c.id, custom: c, packages: [], stages: [], flag_variants: (b && b.flag_variants) || {},
      template: Object.assign(t, { name: '@' + c.id }) };
  });
}
function enemyTypes() { return customEntries().concat(S.index ? S.index.enemies : []); }
// A custom enemy's sprite: its base's sprite in the level's colours, or a clone's own (drawn by the editor's server).
// `c`: the custom enemy (a clone's look is its own); without it, the base's folder colours.
function ceSprite(base, c) {
  const art = c ? ceLook(c) : ceArt(base);
  if (!ceArtEdited(art)) return enemySprite(base);
  const key = c ? ceLookKey(c) : ceKey(base), slot = ceOwnLook(c) ? 'clone:' + c.id : base;
  if (CE.sprites[key]) return CE.sprites[key];
  ceSpriteSoon(base, c);
  return (CE.last || {})[slot] || enemySprite(base);   // (the last look drawn, or the original's, until this one is)
}
// An enemy made from scratch (M4 step 5): its animation 0, drawn by the Enemy Maker's server from the library enemy's
// packed art or its built sprites (/api/enemylib/own_sprite); asked once per game name and level description (M4e:
// keyed by both), again 10 s after a failure, and re-checked every 5 s against the version the server returns (its
// library description and build), so a rebuild or an edit in the Enemy Maker redraws it.
const CE_OWN_SPR = { m: {}, busy: {}, failed: {}, checked: {} };
function ceOwnSprite(c) {
  const name = c && c.own && String(c.own.name);
  if (!name) return null;
  const key = name + '|' + JSON.stringify(c.own), have = CE_OWN_SPR.m[key];
  if (have && Date.now() - (CE_OWN_SPR.checked[key] || 0) < 5000) return have;
  if (!CE_OWN_SPR.busy[key] && !(CE_OWN_SPR.failed[key] && Date.now() - CE_OWN_SPR.failed[key] < 10000)) {
    CE_OWN_SPR.busy[key] = true;
    const fail = () => { CE_OWN_SPR.busy[key] = false; CE_OWN_SPR.failed[key] = Date.now(); };
    api('/api/enemylib/own_sprite', { method: 'POST', body: JSON.stringify(Object.assign({ name }, have ? { version: have.version } : {}, c.own.def ? { def: c.own.def } : {})) }).then((m) => {
      if (m.same) { CE_OWN_SPR.checked[key] = Date.now(); CE_OWN_SPR.busy[key] = false; return; }
      const im = new Image();
      im.onload = () => {
        m.im = im; m.total = m.durations.reduce((a, b) => a + b, 0);
        CE_OWN_SPR.m[key] = m; CE_OWN_SPR.checked[key] = Date.now(); CE_OWN_SPR.busy[key] = false;
        draw(); clearTimeout(CE.catTimer); CE.catTimer = setTimeout(() => { renderCatalog(); if ($('dlg-enemies').open) ceRenderList(); }, 60);
      };
      im.onerror = fail;
      im.src = m.image_data;
    }).catch(() => { if (have) { CE_OWN_SPR.m[key] = null; CE_OWN_SPR.checked[key] = 0; } fail(); });
  }
  return have || null;
}
// One request per look at a time, sent once the colours rest for a moment (a slider drag would ask for every step).
function ceSpriteSoon(base, c0) {
  const slot = ceOwnLook(c0) ? 'clone:' + c0.id : base;
  const cur = () => (ceOwnLook(c0) ? ceList().find((x) => x.id === c0.id) || c0 : null);
  const keyOf = () => (cur() ? ceLookKey(cur()) : ceKey(base)), artOf = () => (cur() ? ceLook(cur()) : ceArt(base));
  CE.wait = CE.wait || {}; CE.busy = CE.busy || {}; CE.last = CE.last || {}; CE.waitKey = CE.waitKey || {};
  if (CE.waitKey[slot] === keyOf() && CE.wait[slot]) return;   // (already waiting for these colours: every frame asks)
  clearTimeout(CE.wait[slot]);
  CE.waitKey[slot] = keyOf();
  CE.wait[slot] = setTimeout(() => {
    CE.wait[slot] = 0;
    const key = keyOf(), art = artOf();
    CE.failed = CE.failed || {};
    if (CE.sprites[key] || CE.busy[slot] || !ceArtEdited(art) || (CE.failed[key] && Date.now() - CE.failed[key] < 10000)) return;
    CE.busy[slot] = true;
    api('/api/custom_enemy/sprite', { method: 'POST', body: JSON.stringify({ base, art }) }).then((m) => {
      const im = new Image();
      im.onload = () => {
        m.im = im; m.total = m.durations.reduce((a, b) => a + b, 0);
        const keys = Object.keys(CE.sprites);
        if (keys.length > 40) delete CE.sprites[keys[0]];
        CE.sprites[key] = m; CE.last[slot] = m; CE.busy[slot] = false;
        if (keyOf() !== key) ceSpriteSoon(base, cur());   // (the colours moved on meanwhile)
        draw(); clearTimeout(CE.catTimer); CE.catTimer = setTimeout(() => { renderCatalog(); if ($('dlg-enemies').open) ceRenderList(); }, 60);
      };
      im.onerror = () => { CE.busy[slot] = false; CE.failed[key] = Date.now(); };
      im.src = m.image_data;
    }).catch(() => { CE.busy[slot] = false; CE.failed[key] = Date.now(); });   // (asked again 10 s later, or for other colours)
  }, 150);
}
function ceCountPlaced(id) {
  let n = 0;
  for (const m of PLACE_MODES) {
    const q = S.project[m] || {};
    n += (q.enemies || []).filter((e) => e.name === '@' + id).length + (q.spawners || []).filter((s) => s.name === '@' + id).length;
  }
  return n;
}
function ceNewId() {
  let id;
  do id = randB36(6); while (!/^[a-z]/.test(id) || ceList().some((c) => c.id === id));
  return id;
}
function ceFromBase(base) {
  const b = ceBaseInfo(base), v = (b && b.values) || {};
  const c = { id: ceNewId(), base, name: ceIsMod(base) ? (enemyName(base) || base).slice(0, 40) : 'My ' + (enemyName(base) || base).replace(/^R\. /, ''),
    desc: ceIsMod(base) ? String((b && b.desc) || '').slice(0, 120) : '', bestiary: v.bestiary !== false };   // (a game mod's: its own name and text)
  for (const k of ['hp', 'attack', 'defense', 'defense2', 'points', 'common', 'rare', 'soul', 'soul_chance', 'common_chance', 'rare_chance']) c[k] = v[k] || 0;
  if (!c.hp) c.hp = 1;
  c.resist = (v.resist || new Array(11).fill(0)).slice();
  return c;
}
// One undo step per control interaction (a slider drag, typing into a field).
function ceEdit(el, fn) {
  if (CE.snapFor !== el) { snapshot(); CE.snapFor = el; }
  if (!S.project.custom_enemies) S.project.custom_enemies = [];
  fn();
  touch();
}
function ceEditDone() { CE.snapFor = null; }
function ceCur() { return ceList().find((c) => c.id === CE.sel) || null; }

function ceOpen(id) {
  if (!S.project) return;
  const groups = {};
  for (const b of S.index.custom_enemy_bases || []) (groups[b.dlc] = groups[b.dlc] || []).push(b);
  const opts = Object.entries(groups).map(([dlc, list]) => `<optgroup label="${esc(dlc)}${list.some((b) => b.proxy) ? hostWords(' (needs the HoD proxy)') : ''}${list.some((b) => b.installed) ? '' : ' (not installed)'}">` +
    list.slice().sort((a, b) => (enemyName(a.name) || a.name).localeCompare(enemyName(b.name) || b.name)).map((b) =>
      `<option value="${esc(b.name)}"${b.installed ? '' : ' disabled'}>${esc(enemyName(b.name) || b.name)}${b.boss ? ' (boss)' : ''}</option>`).join('') + '</optgroup>').join('');
  $('ce-base').innerHTML = opts;
  $('ce-base-now').innerHTML = opts;
  const lim = ceLimits();
  $('ce-limits').textContent = `Up to ${lim.per_level} per level, ${lim.per_base === Infinity ? 'any number of them' : lim.per_base} made from the same enemy. They need the DLC they come from` +
    (lim.kill_count_packages === null ? '. ' : `, and the level goes into package ${lim.packages_text || lim.packages.slice().sort((a, b) => a - b).join(', ')} when installed (the mod loader picks one, ` +
    `${(lim.packages || []).filter((n) => n <= (lim.kill_count_packages || 20)).sort((a, b) => b - a).join(', ')} first; above ${lim.kill_count_packages || 20}, the Monster Compendium always lists them as never defeated, without a name or kill count). `) +
    hostWords('Base-game ones keep their original look and need the HoD proxy (dxgi.dll), which the editor and the Mod Loader put next to the game.');
  CE.sel = id || CE.sel;
  if (!ceCur()) CE.sel = ceList().length ? ceList()[0].id : null;
  ceRenderList(); ceRenderForm();
  ceLoadOthers();
  ceLoadLib().then(() => { if (CE.lib && CE.lib.dlc_copies) ceMiniRender(), ceFixedRender(); });   // (their notes: nothing to build)
  ceMiniRender();
  ceFixedRender();
  if (!$('dlg-enemies').open) $('dlg-enemies').showModal();
  cancelAnimationFrame(CE.raf); CE.t0 = performance.now(); CE.raf = requestAnimationFrame(cePreviewLoop);
}
$('dlg-enemies').addEventListener('close', () => { cancelAnimationFrame(CE.raf); ceEditDone(); renderCatalog(); showProps(); draw(); fillCeCount(); });
function fillCeCount() { if ($('l-ce-count')) $('l-ce-count').textContent = ceList().length ? `${ceList().length} in this level` : ''; }
$('ce-open').onclick = () => ceOpen();
$('btn-custom-enemies').onclick = () => ceOpen();
function ceRenderList() {
  const ul = $('ce-list');
  ul.innerHTML = ceList().map((c) => {
    const th = spriteThumb('@' + c.id), n = ceCountPlaced(c.id);
    const pic = !th && ceIsMod(c.base) && portraitSrc(c.base);
    return `<li data-id="${esc(c.id)}" class="${c.id === CE.sel ? 'active' : ''}" title="${esc(c.name)}: ${c.own ? 'made from scratch' : ceIsMod(c.base) ? 'from the game mod ' + esc(ceModTitle(c.base)) + ' (' + esc(c.base) + ')' : 'moves like ' + esc(enemyLabel(c.base))}">` +
      `<span class="item">${th ? `<img src="${th}" alt="">` : pic ? `<img src="${esc(pic)}" alt="">` : ''}<span class="nm2"><span>${esc(c.name)}</span><span class="muted small">${c.own ? 'made from scratch' : esc(enemyName(c.base) || c.base)}</span></span></span>` +
      `<span class="tag">${n ? n + ' placed' : 'not placed'}</span></li>`;
  }).join('') || '<li class="muted">None yet</li>';
  $('ce-count').textContent = ceList().length ? `${ceList().length} of ${ceLimits().per_level}` : '';
  $('ce-dup').disabled = $('ce-del').disabled = !ceCur();
  $('ce-add').disabled = ceList().length >= ceLimits().per_level;
}
$('ce-list').onclick = (e) => { const li = e.target.closest('li[data-id]'); if (li) { CE.sel = li.dataset.id; ceEditDone(); ceRenderList(); ceRenderForm(); } };
// (clones have names of their own: only variants count against a base's case-flipped names)
function cePerBase(base, except) { return ceIsBaseGame(baseOf(base)) || baseOf(base) === 'own' ? 0 : ceList().filter((c) => !c.clone && !c.own && c.base === baseOf(base) && c.id !== except).length; }
$('ce-add').onclick = () => {
  const base = $('ce-base').value, lim = ceLimits();
  if (!base) { status('Pick the enemy it moves like first', true); return; }
  if (ceList().length >= lim.per_level) { status(`A level can have ${lim.per_level} custom enemies`, true); return; }
  if (cePerBase(base) >= lim.per_base) { status(`A level can have ${lim.per_base} custom enemies made from ${enemyName(base) || base}`, true); return; }
  snapshot();
  if (!S.project.custom_enemies) S.project.custom_enemies = [];
  const c = ceFromBase(base);
  S.project.custom_enemies.push(c);
  CE.sel = c.id; ceEditDone();
  ceRenderList(); ceRenderForm(); renderCatalog();
  status(`${c.name} added: place it from "Your enemies" on the Enemies layer`);
};
// ---- the enemy library (the Enemy Maker, /enemies): a level keeps a copy and remembers its source and version
// (Back from the Enemy Maker, its own tab in HoD Tools or another browser tab, with the dialog still open: the list
// shows what was made or changed there meanwhile.)
document.addEventListener('visibilitychange', () => { if (!document.hidden && S.project) ceLoadLib().then(() => renderCheck()); });
async function ceLoadLib() {
  try { CE.lib = await api('/api/enemylib'); } catch (e) { CE.lib = null; }
  const list = (CE.lib && CE.lib.enemies || []).filter((e) => !e.error), picked = $('ce-lib').value;
  $('ce-lib').innerHTML = list.length ? list.map((e) => `<option value="${esc(e.id)}">${esc(e.name)} (${e.kind === 'own' ? 'made from scratch' : esc(enemyName(e.base) || e.base)}${e.kind === 'clone' ? ', own module' : e.kind === 'basegame' ? ', base game' : ''})</option>`).join('')
    : '<option value="">(none yet: make some in the Enemy Maker)</option>';
  if (picked && list.some((e) => e.id === picked)) $('ce-lib').value = picked;   // (drawn again: the pick stays)
  $('ce-lib-add').disabled = !list.length;
  if ($('dlg-enemies').open) ceRenderForm();
}
// Mini-bosses: a DLC boss's clone that is a normal enemy (the Enemy Maker's "Counts as the stage's boss" off: its
// module's boss-flag getter answers 0, hodlib/enemyclone.NOT_BOSS). Made in the library once, built, then added here.
// Base-game bosses (hodlib/customenemies.BASE_GAME_BOSSES): a data-only copy whose boss byte the HoD proxy clears;
// Gergoth's also keeps the floor (no tower needed). Astarte's record comes from the Pyramid Map Pack (customenemies.
// BASE_GAME_DLC); Dracula's forms keep his own stats and still play the boss music.
const MINI_BASE_GAME = ['fafni', 'puppet', 'last', 'brau', 'death', 'asyu', 'x1dr00'];
const MINI_NOT = [];
const ceBuildNote = () => (CE.lib && CE.lib.dlc_copies ? "Nothing to build: OpenHoD runs it on the official DLC. Players need that DLC." :
  'Its module is built on this PC, as in the Enemy Maker.');
function ceMiniRender() {
  const sel = $('ce-mini'), was = sel.value;
  const ins = new Set(((S.index && S.index.custom_enemy_bases) || []).filter((b) => b.installed !== false).map((b) => b.name));
  const off = (b) => ins.size && !ins.has(b);
  sel.innerHTML = SAME_SLOT_BOSSES.map((b) => `<option value="${esc(b)}"${off(b) ? ' disabled' : ''}>${esc(enemyName(b) || b)}${off(b) ? ' (its DLC is not installed)' : ''}</option>`).join('') +
    MINI_BASE_GAME.map((b) => `<option value="${esc(b)}"${off(b) ? ' disabled' : ''}>${esc(enemyName(b) || b)} (base game${b === 'fafni' ? ', keeps the floor' : ''})${off(b) ? (b === 'asyu' ? ' (needs the Pyramid Map Pack)' : ' (not found in the game data)') : ''}</option>`).join('') +
    MINI_NOT.map((b) => `<option value="${esc(b)}" disabled>${esc(enemyName(b) || b)} (base game: can't be copied)</option>`).join('');
  if (was && [...sel.options].some((o) => o.value === was && !o.disabled)) sel.value = was;
  const bg = MINI_BASE_GAME.includes(sel.value);
  $('ce-mini-note').textContent = hostWords('Fights like the boss, but beating it does not clear the stage, and a stage can have several. ' +
    (bg ? 'A base-game copy: the HoD proxy runs it (nothing to build); it fights with the boss\'s own AI and colours.' + (sel.value === 'fafni' ? ' Gergoth keeps the floor: no stomp through a tower, so any room works.' : '') +
      (sel.value === 'x1dr00' ? ' Dracula keeps his own stats and drops, and his forms still play the boss music.' : '') +
      (sel.value === 'asyu' ? ' Astarte\'s data comes from the Pyramid Map Pack: this PC and players installing the level need that DLC.' : '') +
      (sel.value === 'puppet' ? ' ' + PUPPET_MINI_NOTE : '')
      : ceBuildNote()));
}
$('ce-mini').onchange = () => ceMiniRender();
$('ce-mini-add').onclick = async () => {
  const base = $('ce-mini').value, btn = $('ce-mini-add');
  const bg = MINI_BASE_GAME.includes(base);
  if (!base || !(SAME_SLOT_BOSSES.includes(base) || bg)) return;
  btn.disabled = true;
  try {
    await ceLoadLib();
    const isMini = (x) => !x.error && x.base === base && (bg ? x.kind === 'basegame' && x.boss === false && (base !== 'fafni' || x.floor_break === false)
      : x.kind === 'clone' && x.clone && x.clone.boss === false);
    let e = ((CE.lib && CE.lib.enemies) || []).find(isMini);
    if (!e) {
      status(`Making ${enemyName(base)} (mini-boss) in your enemy library…`);
      const n = (await api('/api/enemylib/new', { method: 'POST', body: JSON.stringify({ base, kind: bg ? 'basegame' : 'clone' }) })).enemy;
      n.name = `${enemyName(base) || base} (mini-boss)`.slice(0, 40);
      if (bg) { n.boss = false; if (base === 'fafni') n.floor_break = false; }
      else n.clone = Object.assign({}, n.clone, { boss: false });
      e = (await api('/api/enemylib/save', { method: 'POST', body: JSON.stringify({ enemy: n }) })).enemy;
    }
    await ceBuildAdd(e, bg);
  } catch (err) { status('Mini-boss: ' + err.message, true); } finally { btn.disabled = false; }
};
// The enemies of a level from another PC: no file carries their libraries, so they are built here (hodlib/levelmodules.py).
// Before Play and Install: enemies an update of OpenHoD wants built again are named with the reason, and built on a yes.
// -> whether the level is ready.
async function ceReadyLevel() {
  const proj = S.project, name = proj.name;
  const ask = async () => (await api('/api/enemylib/level_needs', { method: 'POST', body: JSON.stringify({ project: serializeProject() }) })).needs;
  const need = await ask();
  if (!need || !need.again) return true;   // (whatever else is missing: Play and Install say it themselves)
  await save();   // (the build reads the saved level)
  await ceBuildLevel(name, need);
  if (S.project !== proj) return false;
  const left = await ask();
  return !left || !left.again;
}
async function ceBuildLevel(name, need) {
  const names = need.names.join(', ');
  if (need.cannot) { status(`${name}: ${need.cannot}`, true); return; }
  if (!confirm(`${name} has enemies that are built on your own PC: ${names}. ${need.again ? need.again + ' ' : ''}This takes a few minutes each. Build them now? (Until then the level can be edited, but not installed or played.)`)) return;
  await api('/api/enemylib/build', { method: 'POST', body: JSON.stringify({ level: name }) });
  for (;;) {
    await new Promise((r) => setTimeout(r, 1500));
    const st = await fetch('/api/enemylib/build_status', { cache: 'no-store' }).then((r) => r.json());
    status(`Building ${names}… ${st.seconds} s` + (st.log.length ? ` (${st.log[st.log.length - 1]})` : ''));
    if (st.running) continue;
    await ceLoadLib();
    if (st.error) status(`The enemies of ${name} could not be built: ${st.error}`, true);
    else status(`The enemies of ${name} are built: it can be installed and played`);
    return;
  }
}
// A library enemy into this level: its module built first when it is a clone that needs one and has no current one (the Mini-boss and
// Fixed Clone lists' "Make and add")
async function ceBuildAdd(e, bg) {
  if (!bg && !(CE.lib && CE.lib.dlc_copies && !e.own_build) && (!(e.modules || []).length || (e.modules_old_engine || []).length)) {
    await api('/api/enemylib/build', { method: 'POST', body: JSON.stringify({ id: e.id }) });
    for (;;) {
      await new Promise((r) => setTimeout(r, 1500));
      const st = await fetch('/api/enemylib/build_status', { cache: 'no-store' }).then((r) => r.json());
      status(`Building ${e.name}'s module… ${st.seconds} s`);
      if (st.running) continue;
      if (st.error || !(st.result && st.result.built && st.result.built.length)) {
        const sk = Object.entries((st.result && st.result.skipped) || {}).map(([p, w]) => p + ': ' + w).join('; ');
        throw new Error(`its module was not built (${st.error || sk || 'no recomp can build here'}): see the Enemy Maker's Build modules`);
      }
      break;
    }
  }
  await ceLoadLib();
  if (!ceList().some((c) => (bg ? ceLibIs(c, e) : c.clone && c.clone.name === e.clone.name))) { $('ce-lib').value = e.id; $('ce-lib-add').click(); }
  else status(`${e.name} is in this level already: place it from "Your enemies"`);
}
// Fixed Clones: Oxocutioner, Chimyriad and Decapiclops for any stage. The stock ones (and their variants) wait forever
// for their partners at the Fuma stage's own points; a clone runs its own AI with the engine's partner link
// (docs/research/ai_copies/FUMA_TRIO_LINK.md): alone, or with the other trio clones of the level. Boss form: the
// clone's "Counts as the stage's boss" on; each placement of it gets "Target tag" and "Must be beaten" (boss_tag /
// boss_need, the proxy's boss rules), so the stage clears when the last of them is beaten, in any order.
const FIXED_TAG = 'Fixed Clone';
const FIXED_DESC = 'Use this one outside the Fuma stage: the original and its variants wait there forever for partners and never act.';
function fixedName(base, boss) { return `${enemyName(base) || base} (${FIXED_TAG}${boss ? '' : ', mini-boss'})`; }
function fixedBossForm(c) {   // a level custom enemy that is a trio Fixed Clone in boss form
  return !!(c && FUMA_TRIO.includes(c.base) && c.clone && c.clone.boss === true && String(c.name || '').includes(`(${FIXED_TAG}`));
}
function ceFixedRender() {
  const sel = $('ce-fixed'), was = sel.value;
  const ins = new Set(((S.index && S.index.custom_enemy_bases) || []).filter((b) => b.installed !== false).map((b) => b.name));
  const off = (b) => ins.size && !ins.has(b);
  sel.innerHTML = FUMA_TRIO.flatMap((b) => [true, false].map((boss) => `<option value="${esc(b)}:${boss ? 'boss' : 'mini'}"${off(b) ? ' disabled' : ''}>` +
    `${esc(fixedName(b, boss))}${off(b) ? ' (needs Legend of Fuma)' : ''}</option>`)).join('');
  if (was && [...sel.options].some((o) => o.value === was && !o.disabled)) sel.value = was;
  const boss = sel.value.endsWith(':boss');
  $('ce-fixed-note').textContent = 'Use these outside the Fuma stage: the originals (and custom variants of them) wait forever for their partner ' +
    'bosses at the Fuma stage\'s own positions, so they never act. A Fixed Clone waits for a player in its room and needs no partners; with ' +
    'other Fixed Clones of the trio in the level it fights alongside them and absorbs a beaten partner\'s head (souls, pillars, the sweep). ' +
    (boss ? 'Boss form: boss music when a player enters its room. Each one you place gets "Target tag" and "Must be beaten", so the stage ' +
      'clears when the last of them is beaten, in any order (' + elefNeed('needs Enhanced Level Editor Features; ') + 'mini-bosses do not count).' : 'Mini-boss form: fights the same, takes no boss slot, and never clears the stage.') +
    ' ' + ceBuildNote();
}
$('ce-fixed').onchange = () => ceFixedRender();
$('ce-fixed-add').onclick = async () => {
  const [base, form] = $('ce-fixed').value.split(':'), btn = $('ce-fixed-add'), boss = form === 'boss';
  if (!FUMA_TRIO.includes(base)) return;
  btn.disabled = true;
  try {
    await ceLoadLib();
    // (a saved clone keeps "boss" only when unlike its base, and the trio are not bosses: no "boss" is the mini-boss form)
    const isFixed = (x) => !x.error && x.base === base && x.kind === 'clone' && x.clone && (x.clone.boss === true) === boss && String(x.name || '').includes(`(${FIXED_TAG}`);
    let e = ((CE.lib && CE.lib.enemies) || []).find(isFixed);
    if (!e) {
      status(`Making ${fixedName(base, boss)} in your enemy library…`);
      const n = (await api('/api/enemylib/new', { method: 'POST', body: JSON.stringify({ base, kind: 'clone' }) })).enemy;
      n.name = fixedName(base, boss).slice(0, 40);
      n.desc = FIXED_DESC;
      n.clone = Object.assign({}, n.clone, { boss });
      e = (await api('/api/enemylib/save', { method: 'POST', body: JSON.stringify({ enemy: n }) })).enemy;
    }
    await ceBuildAdd(e, false);
  } catch (err) { status('Fixed Clone: ' + err.message, true); } finally { btn.disabled = false; }
};
function ceLetsGo(e) {   // (the UUIDs of whom it lets go)
  const own = (ceIsMod(e.base) ? ceBaseInfo(e.base) : (e.own && e.own.def && e.own.def.own) || (e.own && ceLibOf(e) || {}).own) || {};
  return new Set((Array.isArray(own.lets_go) ? own.lets_go : []).map((r) => uuidOf((r || {}).enemy)).filter(Boolean));
}
// Those that the level doesn't have and the enemy library does -> Map(library enemy, the one that lets it go)
function ceLetGoFromLib(parents) {
  const by = new Map(), here = new Set(ceList().map(ceUuidIn));
  for (const e of parents)
    for (const u of ceLetsGo(e)) {
      const lib = here.has(u) ? null : ((CE.lib || {}).enemies || []).find((x) => !x.error && uuidOf(x.uuid) === u &&
        (['own', 'clone', 'basegame'].includes(x.kind) || !x.art));   // (another one with colours: the level's shared art, the build leaves it out)
      if (lib && !by.has(lib)) by.set(lib, e);
    }
  return by;
}
// A boss or a thing (scriptenemies.never_let_go): a level's enemy or the library's
function ceNeverLetGo(c) {
  if (c.own) return ceThing(c) || !!c.own.object || c.own.boss === true;
  if (ceIsBaseGame(c.base)) return BOSSES.has(c.base) || c.base === 'honeb' || c.boss === true;   // (its copies too, also with "boss" off)
  const set = ceBossSet(c);
  return set !== undefined ? set : BOSSES.has(c.base) || (ceIsMod(c.base) && !!(ceBaseInfo(c.base) || {}).boss);
}
function ceUuidIn(c) {
  return ceIsMod(c.base) ? uuidOf((ceBaseInfo(c.base) || c.enemy || {}).enemy_uuid) || uuidOf((c.enemy || {}).uuid) :
    uuidOf((c.library || {}).uuid) || uuidOf((ceLibOf(c) || {}).uuid);
}
// The level's own enemies that one of `parents` lets go: they go into the game without being placed (customenemies.placed_ids).
// An enemy's lets_go stands in its description: the one the level carries, else the library's, or its mod's. -> Map(enemy, the one
// that lets it go)
function ceLetGoBy(parents) {
  const by = new Map();
  for (const e of parents) {
    const names = ceLetsGo(e);
    for (const c of names.size ? ceList() : []) if (names.has(ceUuidIn(c)) && !by.has(c)) by.set(c, e);
  }
  return by;
}
function ceLibOf(c) { return c && c.library && CE.lib ? (CE.lib.enemies || []).find((e) => ceLibIs(c, e) && !e.error) || null : null; }
// A level enemy linked to this library enemy: by uuid (what it is) when both have one, else by its id (links from before uuids).
function ceLibIs(c, e) {
  if (!c || !c.library || !e) return false;
  const a = uuidOf(c.library.uuid), b = uuidOf(e.uuid);
  return a && b ? a === b : c.library.id === e.id;
}
// The level's copy of a library enemy (as hodlib/enemylib.to_level makes it), keeping `keep`'s id (and its AI when the
// library's AI is a draft that does not compile yet).
function ceFromLib(e, keep) {
  const c = { id: (keep && keep.id) || ceNewId(), base: e.base, name: e.name, desc: e.desc || '', bestiary: e.bestiary !== false, library: { id: e.id, version: e.version } };
  if (uuidOf(e.uuid)) Object.assign(c.library, { uuid: uuidOf(e.uuid), name: String(e.name || '').slice(0, 80) });   // (what it is: the link's key)
  for (const k of ['hp', 'attack', 'defense', 'defense2', 'points', 'common', 'rare', 'soul', 'soul_chance', 'common_chance', 'rare_chance']) if (e[k] !== undefined) c[k] = e[k];
  if (Array.isArray(e.resist)) c.resist = e.resist.slice();
  if (e.portrait) c.portrait = e.portrait;
  if (keep && ceSameAs(keep)) c.same_as = ceSameAs(keep);   // (what it counts as is the level's choice, not the library's)
  if (e.can_grab === 'yes' || e.can_grab === 'no') c.can_grab = e.can_grab;   // (its "Can be grabbed", as to_level; no key: the default)
  if (typeof e.gravity === 'number' && (e.kind === 'clone' || e.kind === 'basegame')) c.gravity = e.gravity;   // (its own gravity)
  if (Array.isArray(e.sounds) && e.sounds.length && ['own', 'clone', 'basegame'].includes(e.kind))   // (its own sounds, as to_level)
    c.sounds = e.sounds.map((x) => Object.assign(x.rom ? { name: x.name, rom: x.rom } : { name: x.name, file: x.file },
      x.heard === 'everywhere' ? { heard: 'everywhere' } : {}));   // (a ROM sound: its source)
  if (e.kind === 'own') {   // (made from scratch, as hodlib/enemylib.to_level: its name and address, its AI for "My AI")
    c.own = { name: e.own.name };
    if (e.own.image_base) c.own.image_base = e.own.image_base;
    const sh = ceOwnShots(e.own.shots);   // (its own projectiles' names, as enemylib._own_entry: its AI may shoot them)
    if (sh) c.own.shots = sh;
    if (e.own.object) c.own.thing = true;   // (a thing to pick up, throw and break, as there)
    if (e.own.boss === true) c.own.boss = true;   // (a boss, as enemylib._own_entry)
    const think = ((e.own || {}).move || {}).think;
    if (think === 'ai' && e.ai && e.ai.mode === 'replace' && !e.ai_error && !e.ai_script_only) c.ai = JSON.parse(JSON.stringify(e.ai));
    else if (think === 'ai' && e.ai_error && keep && keep.ai) c.ai = JSON.parse(JSON.stringify(keep.ai));
  }
  if (e.kind === 'clone' || e.kind === 'basegame') {   // (a base-game one: its colours are its own sprite folder too)
    if (e.kind === 'clone') c.clone = { name: e.clone.name };
    if (e.kind === 'clone' && e.clone.image_base) c.clone.image_base = e.clone.image_base;
    if (e.kind === 'clone' && typeof e.clone.boss === 'boolean') c.clone.boss = e.clone.boss;   // (the stage's boss or not, unlike its base)
    if (e.kind === 'basegame' && typeof e.boss === 'boolean') c.boss = e.boss;
    if (e.kind === 'basegame' && e.base === 'fafni' && e.floor_break === false) c.floor_break = false;
    if (e.art) c.art = JSON.parse(JSON.stringify(e.art));
    if (e.ai && e.ai.mode && e.ai.mode !== 'original' && !e.ai_error) c.ai = JSON.parse(JSON.stringify(e.ai));   // (a draft that does not compile stays in the Enemy Maker)
    else if (e.ai_error && keep && keep.ai) c.ai = JSON.parse(JSON.stringify(keep.ai));   // (an update keeps the level's working AI then)
  }
  return c;
}
// A variant's colours belong to its base's sprite folder in this level (shared with other variants of that base).
function ceLibArt(e) {
  if (e.kind === 'clone' || e.kind === 'basegame' || !e.art) return;
  const folder = ceFolder(e.base), cur = (S.project.enemy_art || {})[folder];
  if (ceArtEdited(cur) && JSON.stringify(cur) !== JSON.stringify(e.art) &&
      !confirm(`${e.name} brings its own colours for ${enemyName(e.base) || e.base}'s sprite files, which this level colours already (shared by every variant of it). Use ${e.name}'s?`)) return;
  if (!S.project.enemy_art) S.project.enemy_art = {};
  S.project.enemy_art[folder] = JSON.parse(JSON.stringify(e.art));
}
$('ce-lib-add').onclick = () => {
  const e = ((CE.lib && CE.lib.enemies) || []).find((x) => x.id === $('ce-lib').value), lim = ceLimits();
  if (!e) return;
  if (ceList().length >= lim.per_level) { status(`A level can have ${lim.per_level} custom enemies`, true); return; }
  if (e.kind === 'clone' && ceList().some((c) => c.clone && c.clone.name === e.clone.name)) { status(`${e.name} is in this level already`, true); return; }
  if (e.kind === 'own') {   // (made from scratch: one module, so once a level; Play and Install pack its current build)
    if (ceList().some((c) => c.own && c.own.name === e.own.name)) { status(`${e.name} is in this level already`, true); return; }
    const st = e.build || {}, script = CE.lib.script_enemies;   // (script: the game runs it from its script, nothing to build)
    if (!script && (!st.built || !(e.modules || []).length)) { status(`${e.name} is not built yet: press Build modules in the Enemy Maker first`, true); return; }
    if (!script && st.stale) { status(`${e.name}'s build is out of date (${st.why || 'changed since'}): Build modules again in the Enemy Maker first`, true); return; }
  }
  if (e.kind !== 'clone' && e.kind !== 'own' && cePerBase(e.base) >= lim.per_base) { status(`A level can have ${lim.per_base} variants made from ${enemyName(e.base) || e.base}`, true); return; }
  if (e.kind === 'clone' && !(CE.lib.dlc_copies && !e.own_build) && !(e.modules || []).length) { status(`${e.name} has no built module yet: build it in the Enemy Maker first`, true); return; }
  snapshot();
  if (!S.project.custom_enemies) S.project.custom_enemies = [];
  const c = ceFromLib(e);
  S.project.custom_enemies.push(c);
  ceLibArt(e);
  CE.sel = c.id; ceEditDone(); ceRenderList(); ceRenderForm(); renderCatalog(); draw();
  status(`${c.name} added from your enemy library: place it from "Your enemies" on the Enemies layer` +
    (e.ai_error ? ` (its AI is a draft that does not work yet: it uses its base's AI until you fix it in the Enemy Maker and update)` : ''));
};
$('ce-lib-update').onclick = () => {
  const c = ceCur(), e = ceLibOf(c);
  if (!c || !e) return;
  if (e.kind === 'clone' && c.clone && c.clone.name !== e.clone.name) { status('That library enemy is another module now: add it again instead', true); return; }
  if ((e.kind === 'own') !== !!c.own || (c.own && c.own.name !== e.own.name)) { status('That library enemy is another kind or module now: add it again instead', true); return; }
  if (!confirm(`Copy version ${e.version} of ${e.name} from your library into this level? Its stats, drops, look, AI and bestiary entry here are replaced.` +
      (e.ai_error ? ` (Its AI in the library is a draft that does not work yet: this level keeps its own AI.)` : ''))) return;
  snapshot();
  const fresh = ceFromLib(e, c);
  S.project.custom_enemies = ceList().map((x) => (x.id === c.id ? fresh : x));
  ceLibArt(e);
  ceEditDone(); ceRenderList(); ceRenderForm(); renderCatalog(); draw();
  status(`${fresh.name} updated from your enemy library (version ${e.version})`);
};
$('ce-dup').onclick = () => {
  const c = ceCur(), lim = ceLimits();
  if (!c) return;
  if (c.clone || c.own) { status(`${c.own ? 'An enemy made from scratch' : 'A cloned enemy'} is one module: a level holds it once (make another in the Enemy Maker)`, true); return; }
  if (ceList().length >= lim.per_level || cePerBase(c.base) >= lim.per_base) { status('No room for another one (see the limits below the list)', true); return; }
  snapshot();
  const d = Object.assign(JSON.parse(JSON.stringify(c)), { id: ceNewId(), name: (c.name + ' 2').slice(0, 40) });
  delete d.same_as;   // (one level can't hold one enemy twice)
  S.project.custom_enemies.push(d);
  CE.sel = d.id; ceEditDone(); ceRenderList(); ceRenderForm(); renderCatalog();
};
$('ce-del').onclick = () => {
  const c = ceCur();
  if (!c) return;
  const n = ceCountPlaced(c.id);
  if (!confirm(n ? `Delete ${c.name}? The ${n} placed in this level go too.` : `Delete ${c.name}?`)) return;
  snapshot();
  S.project.custom_enemies = ceList().filter((x) => x.id !== c.id);
  for (const m of PLACE_MODES) {
    const q = S.project[m];
    if (!q) continue;
    q.enemies = q.enemies.filter((e) => e.name !== '@' + c.id);
    q.spawners = q.spawners.filter((s) => s.name !== '@' + c.id);
  }
  if (S.pick && S.pick.name === '@' + c.id) S.pick = null;
  S.sel = null; CE.sel = null; ceEditDone();
  ceOpen();
  renderCatalog(); draw();
};
function ceRenderForm() {
  const c = ceCur();
  $('ce-empty').classList.toggle('hidden', !!c);
  $('ce-form').classList.toggle('hidden', !c);
  if (!c) return;
  const lib = ceLibOf(c);
  const bgame = ceIsBaseGame(c.base);
  const fromMod = ceIsMod(c.base);
  $('ce-lib-note').classList.toggle('hidden', !c.library && !c.clone && !bgame && !c.own && !fromMod);
  $('ce-lib-text').textContent = (fromMod ? `From the game mod ${ceModTitle(c.base)}: its code, pictures and sounds are the mod's, made on this PC by the Mod Loader when the mod is on; the level holds its name, text, stats and drops, and needs the mod (the game starts only with it on). ` : '') +
    (c.clone ? `Own module ${c.clone.name}: its look is its own, changed in the Enemy Maker. ` : '') +
    (c.own ? `Made from scratch (${c.own.name}): its pictures, animations and behaviour are its own, made in the Enemy Maker; its build there goes into the level's package. ` : '') +
    (bgame ? hostWords(c.ai || c.art ? `Made from a base-game enemy, with ${[c.ai && 'an AI', c.art && 'colours'].filter(Boolean).join(' and ')} of its own (made in the Enemy Maker; the HoD proxy runs them, no module), and it appears only with the HoD proxy next to the game. `
      : 'Made from a base-game enemy: it looks and moves exactly like it (no colours of its own), and it appears only with the HoD proxy next to the game. ') : '') +
    (c.library ? (lib ? (lib.version > c.library.version ? `Your library has a newer version (${lib.version}; this level has ${c.library.version}).` : `From your enemy library (version ${c.library.version}).`)
      : 'From an enemy library that is not here (stats and look are this level\'s copy).') : '');
  $('ce-lib-update').classList.toggle('hidden', !(lib && lib.version > c.library.version));
  $('ce-art-sec').classList.toggle('hidden', !!c.clone || bgame || !!c.own || fromMod);
  $('ce-base-now').disabled = !!c.clone || !!c.own || fromMod;
  $('ce-name').value = c.name || '';
  $('ce-desc').value = c.desc || '';
  $('ce-base-now').value = c.base;
  $('ce-bestiary').checked = c.bestiary !== false;
  ceSameRender();
  $('ce-portrait').innerHTML = `<option value="">the original's${bgame ? '' : ' (in your colours)'}</option>` + (c.portrait ? `<option value="${esc(c.portrait)}">${esc(c.portrait)}</option>` : '');
  $('ce-portrait').value = c.portrait || '';
  $('ce-pv-base-name').textContent = enemyName(c.base) || c.base;
  const bv = (ceBaseInfo(c.base) || {}).values || {};   // (a stat the level does not set is the base's)
  for (const el of document.querySelectorAll('#ce-form .ce-stats input[data-k]')) el.value = c[el.dataset.k] ?? bv[el.dataset.k] ?? 0;
  const items = '<option value="0">nothing</option>' + itemOptions();
  for (const k of ['common', 'rare']) { $('ce-' + k).innerHTML = items; setItemSelect($('ce-' + k), c[k] ?? bv[k] ?? 0); }
  const souls = (S.index.items || []).filter((it) => it.kind === 'soul');
  $('ce-soul').innerHTML = '<option value="0">nothing</option>' + souls.map((it) => `<option value="${it.id >>> 0}">${esc(it.name)}${itemSource(it)}</option>`).join('');
  setItemSelect($('ce-soul'), c.soul ?? bv.soul ?? 0);
  for (const k of ['common_chance', 'rare_chance', 'soul_chance']) $('ce-' + k.replace('_', '-')).value = (c[k] ?? bv[k] ?? 0) / 10;
  const el = ceLimits().elements.length ? ceLimits().elements : ['Slash', 'Strike', 'Pierce', 'Fire', 'Ice', 'Lightning', 'Holy', 'Dark', 'Curse', 'Stone', 'Poison'];
  const orig = bv.resist || [], r = c.resist || (orig.length === 11 ? orig : new Array(11).fill(0));
  $('ce-resist').innerHTML = el.map((n, i) => `<label for="ce-r${i}">${esc(n)}</label><input id="ce-r${i}" type="number" min="-100" max="100" step="5" data-i="${i}" value="${r[i] | 0}"` +
    ` class="${(r[i] | 0) < 0 ? 'weak' : (r[i] | 0) > 0 ? 'strong' : ''}" title="The original: ${orig[i] | 0}">`).join('');
  ceRenderArt();
}
// ---- fields
$('ce-name').oninput = () => ceEdit($('ce-name'), () => { ceCur().name = $('ce-name').value.slice(0, 40); });
$('ce-name').onchange = () => { ceEditDone(); ceRenderList(); renderCatalog(); };
$('ce-desc').oninput = () => ceEdit($('ce-desc'), () => { ceCur().desc = $('ce-desc').value.slice(0, 120); });
$('ce-desc').onchange = ceEditDone;
$('ce-bestiary').onchange = () => { ceEdit($('ce-bestiary'), () => { ceCur().bestiary = $('ce-bestiary').checked; }); ceEditDone(); };
// ---- "Counts as": an enemy of its own, or the same as one of another level (one kill count, one Compendium entry)
// CE.others: the other levels' custom enemies as their files have them (/api/level_enemies), read when the dialog opens.
async function ceLoadOthers() {
  const p = S.project, tok = CE.othersTok = (CE.othersTok || 0) + 1;
  let r = null;
  try { r = await api('/api/level_enemies?name=' + encodeURIComponent(S.savedAs || p.name || '') + '&uuid=' + encodeURIComponent(p.uuid || '')); } catch (e) { /* none offered */ }
  if (tok !== CE.othersTok || S.project !== p) return;
  CE.others = (r && r.levels) || [];
  if ($('dlg-enemies').open) ceSameRender();
}
const ceOthersFlat = () => (CE.others || []).flatMap((l) => l.enemies.map((e) => Object.assign({ level: l.level }, e)));
// The enemy a "same as" means, as its own level has it now (one that is itself "the same as" comes last), or null.
function ceOtherOf(uuid) { const l = ceOthersFlat().filter((e) => e.uuid === uuid); return l.find((e) => !e.same) || l[0] || null; }
function ceSameRender() {
  const c = ceCur(), sel = $('ce-same'), note = $('ce-same-note');
  if (!c) return;
  const same = ceSameAs(c), taken = new Set(ceList().filter((x) => x !== c).map((x) => ceUuid(S.project.uuid, x))), own = ceUuidOf(S.project.uuid, c.id);
  const all = ceOthersFlat().filter((e, i, l) => e.uuid !== own && l.findIndex((x) => x.uuid === e.uuid && x.level === e.level) === i);
  const lib = c.library && uuidOf(c.library.uuid), like = (e) => (lib && e.library === lib) || (e.base === c.base && e.name === c.name);
  const opt = (e) => `<option value="${esc(e.uuid)}" data-name="${esc(e.name)}"${taken.has(e.uuid) ? ' disabled' : ''}>${esc(e.name)} in ${esc(e.level)}${taken.has(e.uuid) ? ' (another enemy of this level is it already)' : ''}</option>`;
  const near = all.filter(like), far = all.filter((e) => !like(e));
  sel.innerHTML = '<option value="">an enemy of its own (this level only)</option>' +
    (same && !all.some((e) => e.uuid === same.uuid) ? `<option value="${esc(same.uuid)}" data-name="${esc(same.name)}">the same as ${esc(same.name || same.uuid.slice(0, 8))} (its level is not here)</option>` : '') +
    (near.length ? `<optgroup label="The same as (likely)">${near.map(opt).join('')}</optgroup>` : '') +
    (far.length ? `<optgroup label="The same as">${far.map(opt).join('')}</optgroup>` : '');
  sel.value = same ? same.uuid : '';
  note.classList.toggle('hidden', !same);
  note.textContent = same ? 'One kill count for both levels, once both are installed. Install this level again after a change here.' : '';
}
$('ce-same').onchange = () => {
  const c = ceCur(), sel = $('ce-same'), o = sel.selectedOptions[0];
  if (!c || !o) return;
  const own = ceUuidOf(S.project.uuid, c.id), before = ceUuid(S.project.uuid, c), to = uuidOf(sel.value);
  const follow = to ? ceOthersFlat().filter((e) => e.same && e.uuid === own) : [];   // (enemies elsewhere that are the same as this one)
  ceEdit(sel, () => {
    if (to) c.same_as = { uuid: to, name: String(o.dataset.name || '').slice(0, 80) }; else delete c.same_as;
    c.uuid = ceUuid(S.project.uuid, c);
    scriptUuid(S.project, before, c.uuid);
  });
  ceEditDone(); ceSameRender(); fillLevelScript();
  status(!to ? `${c.name} is an enemy of its own again` : `${c.name} counts as the same enemy as ${c.same_as.name}` +
    (follow.length ? `. ${[...new Set(follow.map((e) => e.level))].join(', ')} still ${follow.length === 1 ? 'has an enemy that counts' : 'have enemies that count'} as this one's old self: choose there too` : ''), !!follow.length);
};
$('ce-base-now').onchange = () => {
  const c = ceCur(), to = $('ce-base-now').value;
  if (!c || to === c.base) return;
  if (ceIsMod(to) || ceIsMod(c.base)) { status('An enemy from a game mod is its own kind: add it from the list (or the palette\'s From game mods) instead', true); $('ce-base-now').value = c.base; return; }
  if (cePerBase(to, c.id) >= ceLimits().per_base) { status(`A level can have ${ceLimits().per_base} custom enemies made from ${enemyName(to) || to}`, true); $('ce-base-now').value = c.base; return; }
  if (!confirm(`${c.name} will move and attack like ${enemyName(to) || to}. Go on?`)) { $('ce-base-now').value = c.base; return; }
  const take = confirm(`Take ${enemyName(to) || to}'s stats and drops instead of ${c.name}'s own? (Cancel keeps them)`);
  ceEdit($('ce-base-now'), () => {
    if (!take) c.base = to;
    else Object.assign(c, ceFromBase(to), { id: c.id, name: c.name, desc: c.desc, bestiary: c.bestiary, portrait: c.portrait });
    delete c.gravity;   // (its own gravity multiplied its old base's: set it again in the Enemy Maker)
    // (placed copies: the new base's usual flags and parameters; the old ones mean something else to its code)
    const b = S.index.enemies.find((x) => x.name === to), t = b && b.template;
    const sp = S.index.spawners.find((x) => x.name === to), st = sp && sp.template;
    for (const m of PLACE_MODES) {
      for (const e of ((S.project[m] || {}).enemies || [])) {
        if (e.name === '@' + c.id) { e.flags = t ? t.flags : 0; e.params = t ? t.params : '0000000000000000'; }
      }
      for (const s of ((S.project[m] || {}).spawners || [])) {   // (bytes 2-7: floor snap and the spawned enemies' flags)
        if (s.name === '@' + c.id && st) s.params = (s.params || '').slice(0, 4).padEnd(4, '0') + st.params.slice(4);
      }
    }
  });
  ceEditDone(); ceRenderList(); ceRenderForm(); renderCatalog(); draw();
};
$('ce-form').addEventListener('input', (e) => {
  const t = e.target, c = ceCur();
  if (!c) return;
  if (t.matches('.ce-stats input[data-k]')) {
    const v = Math.round(+t.value);
    if (Number.isFinite(v) && v >= +t.min && v <= +t.max) ceEdit(t, () => { c[t.dataset.k] = v; });
  } else if (t.matches('.ce-drops input[data-k]')) {
    const v = Math.round(+t.value * 10);
    if (Number.isFinite(v) && v >= 0 && v <= 1000) ceEdit(t, () => { c[t.dataset.k] = v; });
  } else if (t.matches('.ce-resist input')) {
    const v = Math.round(+t.value);
    if (Number.isFinite(v) && v >= -100 && v <= 100) {
      ceEdit(t, () => { const o = ((ceBaseInfo(c.base) || {}).values || {}).resist; c.resist = (c.resist || (o && o.length === 11 ? o : new Array(11).fill(0))).slice(); c.resist[+t.dataset.i] = v; });
      t.className = v < 0 ? 'weak' : v > 0 ? 'strong' : '';
    }
  }
});
$('ce-form').addEventListener('change', (e) => {
  const t = e.target, c = ceCur();
  if (!c) return;
  if (t.matches('.ce-drops select[data-k]')) ceEdit(t, () => { c[t.dataset.k] = (+t.value) >>> 0; });
  if (t.matches('input[type=number]')) {   // (out of range or empty: back to the value kept)
    const bv = (ceBaseInfo(c.base) || {}).values || {};   // (what the level does not set is the base's)
    if (t.dataset.k && !t.closest('.ce-drops')) t.value = c[t.dataset.k] ?? bv[t.dataset.k] ?? 0;
    else if (t.dataset.k) t.value = (c[t.dataset.k] ?? bv[t.dataset.k] ?? 0) / 10;
    else if (t.dataset.i !== undefined) t.value = (c.resist || bv.resist || [])[+t.dataset.i] | 0;
  }
  ceEditDone();
});
$('ce-reset-stats').onclick = () => {
  const c = ceCur();
  if (!c) return;
  const o = ceFromBase(c.base);
  ceEdit($('ce-reset-stats'), () => { for (const k of ['hp', 'attack', 'defense', 'defense2', 'points', 'common', 'rare', 'soul', 'soul_chance', 'common_chance', 'rare_chance', 'resist']) c[k] = o[k]; });
  ceEditDone(); ceRenderForm();
};
$('ce-portrait').onchange = () => { ceEdit($('ce-portrait'), () => { const c = ceCur(); if ($('ce-portrait').value) c.portrait = $('ce-portrait').value; else delete c.portrait; }); ceEditDone(); };
$('ce-portrait-file').onchange = async () => {
  const f = $('ce-portrait-file').files[0], c = ceCur();
  $('ce-portrait-file').value = '';
  if (!f || !c) return;
  try {
    const data = await new Promise((ok, bad) => { const r = new FileReader(); r.onload = () => ok(r.result); r.onerror = bad; r.readAsDataURL(f); });
    const name = (f.name.replace(/[^A-Za-z0-9_\-. ]/g, '_').replace(/\.(png|jpe?g)$/i, '') || 'enemy').slice(0, 50) + (/\.jpe?g$/i.test(f.name) ? '.jpg' : '.png');
    const r = await api('/api/asset', { method: 'POST', body: JSON.stringify({ name, image: data }) });
    ceEdit($('ce-portrait-file'), () => { c.portrait = r.name; });
    ceEditDone(); ceRenderForm();
    status(`Bestiary picture of ${c.name}: ${r.name} (fitted into the game's 384×272)`);
  } catch (e) { status('The picture could not be added: ' + e.message, true); }
};
// ---- colours (shared by everything drawn from the same sprite files)
function ceArtSet(fn) {
  const c = ceCur();
  if (!c) return;
  const folder = ceFolder(c.base);
  if (!S.project.enemy_art) S.project.enemy_art = {};
  const a = Object.assign({}, S.project.enemy_art[folder] || {});
  fn(a);
  if (a.colors && !Object.keys(a.colors).length) delete a.colors;
  if (!ceArtEdited(a)) delete S.project.enemy_art[folder]; else S.project.enemy_art[folder] = a;
}
for (const [id, k, def] of [['ce-hue', 'hue', 0], ['ce-sat', 'sat', 100], ['ce-light', 'light', 100]]) {
  $(id).oninput = () => { ceEdit($(id), () => ceArtSet((a) => { a[k] = +$(id).value; if (a[k] === def) delete a[k]; })); ceRenderArt(true); };
  $(id).onchange = () => { ceEditDone(); ceRenderArt(); draw(); };
}
$('ce-art-reset').onclick = () => {   // (colours only: repainted pages from the Enemy Maker stay)
  ceEdit($('ce-art-reset'), () => ceArtSet((a) => { for (const k of ['hue', 'sat', 'light', 'tint', 'tint_amount', 'swap', 'colors']) delete a[k]; })); ceEditDone(); ceRenderArt(); draw();
};
// The colours as the game will show them: the shift (hue, saturation, light, as in customenemies._hls_shift) and the
// tint, then the single colours set by hand. 5 bits per channel, like the palette files. (A row swap picks the source
// colour: ceSwapSrc.)
function ceToHls(r, g, b) {
  const mx = Math.max(r, g, b), mn = Math.min(r, g, b);
  let l = (mx + mn) / 2, s = 0, h = 0;
  if (mx !== mn) {
    const d = mx - mn;
    s = l <= 0.5 ? d / (mx + mn) : d / (2 - mx - mn);
    const rc = (mx - r) / d, gc = (mx - g) / d, bc = (mx - b) / d;
    h = r === mx ? bc - gc : g === mx ? 2 + rc - bc : 4 + gc - rc;
    h = h / 6 - Math.floor(h / 6);
  }
  return [h, l, s];
}
function ceFromHls(h, l, s) {
  if (s === 0) return [l, l, l];
  const m2 = l <= 0.5 ? l * (1 + s) : l + s - l * s, m1 = 2 * l - m2;
  const v = (hh) => { hh = hh - Math.floor(hh); return hh < 1 / 6 ? m1 + (m2 - m1) * hh * 6 : hh < 0.5 ? m2 : hh < 2 / 3 ? m1 + (m2 - m1) * (2 / 3 - hh) * 6 : m1; };
  return [v(h + 1 / 3), v(h), v(h - 1 / 3)];
}
// The colour a swatch starts from: its own, or the same colour of the row its row is swapped with (recolor_col).
function ceSwapSrc(info, a, row, i) {
  const from = (a.swap || {})[row];
  const src = from !== undefined && info.rows[from] && info.rows[from][i] !== undefined ? info.rows[from][i] : info.rows[row][i];
  return src;
}
function ceHls(rgb, a) {
  const hue = +a.hue || 0, sat = a.sat === undefined ? 100 : +a.sat, light = a.light === undefined ? 100 : +a.light;
  let [r, g, b] = rgb;
  if (hue || sat !== 100 || light !== 100) {
    const mx = Math.max(r, g, b), mn = Math.min(r, g, b);
    let l = (mx + mn) / 2, s = 0, h = 0;
    if (mx !== mn) {
      const d = mx - mn;
      s = l <= 0.5 ? d / (mx + mn) : d / (2 - mx - mn);
      const rc = (mx - r) / d, gc = (mx - g) / d, bc = (mx - b) / d;
      h = r === mx ? bc - gc : g === mx ? 2 + rc - bc : 4 + gc - rc;
      h = h / 6 - Math.floor(h / 6);   // (wraps like Python's %, as customenemies._hls_shift)
    }
    h = (h + hue / 360) - Math.floor(h + hue / 360); s = Math.min(1, Math.max(0, s * sat / 100)); l = Math.min(1, Math.max(0, l * light / 100));
    if (s === 0) { r = g = b = l; } else {
      const m2 = l <= 0.5 ? l * (1 + s) : l + s - l * s, m1 = 2 * l - m2;
      const v = (hh) => { hh = hh - Math.floor(hh); return hh < 1 / 6 ? m1 + (m2 - m1) * hh * 6 : hh < 0.5 ? m2 : hh < 2 / 3 ? m1 + (m2 - m1) * (2 / 3 - hh) * 6 : m1; };
      r = v(h + 1 / 3); g = v(h); b = v(h - 1 / 3);
    }
  }
  const amount = a.tint_amount === undefined ? 50 : +a.tint_amount;
  if (a.tint && amount > 0) {   // (each colour toward the tint's hue and saturation at its own lightness)
    const t = [1, 3, 5].map((o) => parseInt(a.tint.slice(o, o + 2), 16) / 255), [th, , ts] = ceToHls(...t);
    const k = Math.min(amount, 100) / 100, l = ceToHls(r, g, b)[1], tc = ceFromHls(th, l, ts);
    [r, g, b] = [r + (tc[0] - r) * k, g + (tc[1] - g) * k, b + (tc[2] - b) * k];
  }
  const top = ceHls.top || 31;
  return [r, g, b].map((x) => Math.min(top, Math.max(0, Math.floor(x * top + 0.5))));
}
function ceHex(c5) { const top = ceHls.top || 31; return '#' + c5.map((x) => Math.floor(x * 255 / top + 0.5).toString(16).padStart(2, '0')).join(''); }
function ce5(hex) { const top = ceHls.top || 31; return [1, 3, 5].map((o) => Math.floor(parseInt(hex.slice(o, o + 2), 16) * top / 255 + 0.5) / top); }   // ('#rrggbb' -> 0..1 in the bank's steps)
async function ceRenderArt(quick) {
  const c = ceCur();
  if (!c || c.own || ceIsBaseGame(c.base)) return;   // (no colours of its own; one made from scratch: its section is hidden, and there is no base to ask for)
  const a = ceArt(c.base), folder = ceFolder(c.base);
  $('ce-hue').value = +a.hue || 0; $('ce-hue-v').textContent = `${+a.hue || 0}°`;
  $('ce-sat').value = a.sat ?? 100; $('ce-sat-v').textContent = `${a.sat ?? 100}%`;
  $('ce-light').value = a.light ?? 100; $('ce-light-v').textContent = `${a.light ?? 100}%`;
  const sharing = ceList().filter((x) => x.id !== c.id && ceFolder(x.base) === folder).map((x) => x.name);
  const originals = new Set(PLACE_MODES.flatMap((m) => ((S.project[m] || {}).enemies || []).map((e) => e.name)).filter((n) => n[0] !== '@' && ceFolder(n) === folder));
  $('ce-art-note').textContent = (sharing.length ? `Shared with ${sharing.join(', ')} (one set of sprite files). ` : '') +
    (originals.size && ceArtEdited(a) && !ceOwnColours(c.base) ? `This level also places ${[...originals].map((n) => enemyName(n) || n).join(', ')}: in the game, whichever of them loads first decides the colours of both. ` : '') +
    'Click a colour to set it by hand; right-click it to undo that. ' + (ceOwnColours(c.base) ? '(Its shots keep the official colours.)' :
    '(The game keeps one copy of these sprites per stage: ' +
    'if something else loads them first, such as the original enemy or a soul a player brings, those colours are used.)');
  if (!CE.rows[c.base]) {
    $('ce-swatches').innerHTML = '<span class="muted small">Loading the colours…</span>';
    try { CE.rows[c.base] = await api('/api/custom_enemy/art', { method: 'POST', body: JSON.stringify({ base: c.base }) }); }
    catch (e) { $('ce-swatches').innerHTML = `<span class="muted small">${esc(e.message)}</span>`; return; }
    if (ceCur() !== c) return;
  }
  const info = CE.rows[c.base], set = a.colors || {};
  ceHls.top = info.steps || 31;   // (5-bit banks; one with 6-bit channels uses 63 steps)
  if (quick && $('ce-swatches').dataset.base === c.base) {   // (a slider moving: recolour the swatches in place)
    for (const el of $('ce-swatches').querySelectorAll('input.sw')) {
      const [row, i] = el.dataset.k.split(':').map(Number), rgb = ce5(ceSwapSrc(info, a, row, i));
      el.value = set[el.dataset.k] || ceHex(ceHls(rgb, a));
    }
    return;
  }
  $('ce-swatches').dataset.base = c.base;
  $('ce-swatches').innerHTML = Object.entries(info.rows).map(([row, cols]) => `<div class="row"><b title="Palette ${row} of ${esc(info.col)}">${row}</b>` +
    cols.map((src, i) => {
      if (!i) return '<span class="sw clear" title="Transparent"></span>';
      const k = `${row}:${i}`, rgb = ce5(ceSwapSrc(info, a, row, i));
      return `<input type="color" class="sw${set[k] ? ' set' : ''}" data-k="${k}" value="${esc(set[k] || ceHex(ceHls(rgb, a)))}" title="Palette ${row}, colour ${i} (originally ${src})${set[k] ? ': set by hand' : ''}">`;
    }).join('') + '</div>').join('') || '<span class="muted small">No colours found</span>';
}
$('ce-swatches').addEventListener('change', (e) => {
  const t = e.target;
  if (!t.matches('input.sw')) return;
  ceEdit(t, () => ceArtSet((a) => { a.colors = Object.assign({}, a.colors || {}, { [t.dataset.k]: t.value }); }));
  ceEditDone(); ceRenderArt(); draw();
});
$('ce-swatches').addEventListener('contextmenu', (e) => {
  const t = e.target;
  if (!t.matches('input.sw.set')) return;
  e.preventDefault();
  ceEdit(t, () => ceArtSet((a) => { a.colors = Object.assign({}, a.colors || {}); delete a.colors[t.dataset.k]; }));
  ceEditDone(); ceRenderArt(); draw();
});
// After undo, redo or opening a level: the catalog, the picked type and an open dialog follow the custom enemies.
function ceAfterChange() {
  if (S.pick && typeof S.pick.name === 'string' && S.pick.name[0] === '@' && !customOf(S.pick.name)) S.pick = null;
  if (S.index) renderCatalog();
  if ($('dlg-enemies').open) { if (!ceCur()) CE.sel = ceList().length ? ceList()[0].id : null; ceRenderList(); ceRenderForm(); }
  fillCeCount();
}
// Level check: what the game and the install need of the level's custom enemies.
function ceCheck(p) {
  const out = [], add = (sev, msg) => out.push({ sev, msg: hostWords(msg) }), lim = ceLimits(), list = p.custom_enemies || [];
  if (!list.length) return out;
  const called = new Set(lsKinds(levelScriptOf(p)).map(uuidOf).filter(Boolean));   // (the level's script calls it in: customenemies.script_spawned_ids)
  const placed = list.filter((c) => ceCountPlaced(c.id) || called.has(ceUuid(p.uuid, c))), letGo = ceLetGoBy(placed), direct = placed.slice();
  const reaches = (c) => ceCountPlaced(c.id) || (placed.includes(c) || letGo.has(c) ? 1 : 0);   // (what of it must be right for the level to be built)
  const pk = lim.packages_text || lim.packages.slice().sort((a, b) => a - b).join(', ');
  if (list.length > lim.per_level) add('error', `The level has ${list.length} custom enemies: a level's package holds ${lim.per_level}`);
  const per = {};
  for (const c of list) {
    if (ceIsBaseGame(c.base)) {   // (data only: the exe's own class, found through the HoD proxy)
      const hp = (!onOpenHoD() && S.index && S.index.hod_proxy) || {};   // (OpenHoD runs them itself)
      if (reaches(c) && hp.built === false) add('warn', `${c.name} is made from a base-game enemy, which needs the HoD proxy, and tools/bin/hodproxy/dxgi.dll is missing here: it will not appear in the game (build it with tools/hodproxy/build.cmd)`);
      else if (reaches(c) && hp.game === false) add('warn', `${c.name} is made from a base-game enemy, which needs the HoD proxy, and the game in use is not a build the proxy works with: it will not appear in the game`);
      add('info', `${c.name} is made from ${enemyName(c.base) || c.base} (base game): ${c.ai || c.art ? 'the HoD proxy runs its own ' + [c.ai && 'AI', c.art && 'colours'].filter(Boolean).join(' and ') + ', and it' : 'it looks and moves like it and'} appears only with the HoD proxy (dxgi.dll) next to the game, which the editor and the Mod Loader put there; online, both players need the proxy`);
    } else if (c.own) {   // (made from scratch: its build in the module store goes into the package, ownkind.stage)
      const lib = ceLibOf(c), st = (lib && lib.build) || null, mods = (CE.lib && CE.lib.modules && CE.lib.modules[c.own.name]) || [], game = CE.lib && CE.lib.game_profile;
      if (reaches(c) && CE.lib) {
        if (CE.lib.script_enemies || c.own.def) { /* (the game runs it from its script; the build says what one lacks) */ }
        else if (!mods.length) add('error', `${c.name} (made from scratch, ${c.own.name}) has no built module here: build it in the Enemy Maker (or import its .hodenemy, or the level again)`);
        else {
          if (st && st.stale) add('warn', `${c.name}'s build in the Enemy Maker is out of date (${st.why || 'changed since'}): Build modules there, or the level gets the last build`);
          if (game && !mods.includes(game)) add('error', `${c.name}'s module is not built for the game in use: build it in the Enemy Maker`);
        }
      }
      const gf = lib && lib.own && lib.own.from, gb = gf && gf.game_art && (lib.own.frames || []).some((x) => 'game' in x) ? ceBaseInfo(gf.base) : null;
      if (gb && reaches(c)) {   // (game pictures are never shared: each player's own game files draw them, ownkind.needs_message)
        const need = gb.basegame ? 'the base game' : `the DLC ${gb.dlc || 'package ' + gb.package} (package ${gb.package})`;
        if (!gb.installed) add('error', `${c.name} uses ${enemyName(gf.base) || gf.base}'s pictures from the game, which need ${need} installed, and it is not found here: the level cannot be built`);
        else add('warn', `${c.name} uses ${enemyName(gf.base) || gf.base}'s pictures from the game: every player who installs this level needs ${need} installed (the pictures are not shared; each player's game files draw them)`);
      }
      if (reaches(c)) add('info', `${c.name} is made from scratch: in a file for others it is its pictures and its script, and players need an OpenHoD that runs such enemies`);
      continue;
    } else if (ceIsMod(c.base)) {   // (a game mod's enemy: its kit on this PC, made by the mod's build)
      const b = ceBaseInfo(c.base), n = reaches(c), mt = ceModTitle(c.base);
      per[c.base] = (per[c.base] || 0) + 1;
      if (!b || !b.installed) {
        add(n ? 'error' : 'info', `${c.name} comes from the game mod ${mt}, which is not made on this PC${b && b.why ? ' (' + b.why + ')' : ''}: turn it on in the Mod Loader's Game mods` +
            (n ? ': the level cannot be built' : ' (not placed, so it does not stop the build)'));
      } else if (!b.ready && n) add('warn', `${c.name} (game mod ${mt}): ${b.why || 'not ready to install yet'}`);
      if (n) add('info', `${c.name} comes from the game mod ${mt}: the level needs that mod (the game starts only with it on)`);
      continue;
    } else if (!c.clone) per[c.base] = (per[c.base] || 0) + 1;
    else if (reaches(c)) {   // (its module: built in the Enemy Maker, carried by the level's package)
      const mods = (CE.lib && CE.lib.modules && CE.lib.modules[c.clone.name]) || [], game = CE.lib && CE.lib.game_profile;
      const own = `${c.name} is an own-module enemy: players need the HoD proxy (dxgi.dll), which the editor and the Mod Loader put next to the game, and every player builds its module on their own PC`;
      if (!CE.lib) add('info', own);
      else if (CE.lib.dlc_copies && !(CE.lib.enemies || []).some((x) => x.own_build && x.clone && x.clone.name === c.clone.name) && !(!CE.lib.big_bosses && SAME_SLOT_BOSSES.includes(c.base) &&
               new Set(list.map((x) => (/^mod:/.test(x.base || '') ? (ceBaseInfo(x.base) || {}).template : x.base)).filter((b) => SAME_SLOT_BOSSES.includes(b))).size > 1)) {   // (it runs on the official module)
        add('info', `${c.name} is a copy of a DLC enemy: players need that DLC, without it the enemy is left out of the level`);
      }
      else if (!mods.length) add('error', `${c.name} (own module ${c.clone.name}) has no built module here: build it in the Enemy Maker (or import the level again)`);
      else {
        if (game && !mods.includes(game)) add('error', `${c.name}'s module is not built for the game in use: build it in the Enemy Maker`);
        add('info', own);
      }
    }
    const b = ceBaseInfo(c.base);
    if (!b) add('error', `${c.name}: ${c.base} cannot be used as a base`);
    else if (!b.installed) {
      add(reaches(c) ? 'error' : 'info', `${c.name} moves like ${enemyName(c.base) || c.base}, ` + (b.basegame ? "whose record in the game's own data was not found here" : `from the ${b.dlc} DLC, which is not installed here`) +
          (reaches(c) ? ': the level cannot be built' : ' (not placed, so it does not stop the build)'));
    }
  }
  for (const c of list) {
    for (const k of ['common', 'rare', 'soul']) {
      if (c[k] && !(S.index.items || []).some((it) => it.id >>> 0 === c[k] >>> 0)) add('warn', `${c.name}: its ${k === 'soul' ? 'soul' : k + ' drop'} 0x${(c[k] >>> 0).toString(16)} is not an item of this game and its DLC`);
    }
    const b = ceBaseInfo(c.base);
    if (c.bestiary !== false && !c.portrait && b && b.installed && b.picture === false) add('info', `${c.name}: ${enemyName(c.base) || c.base} has no bestiary picture in the game, so it is not listed in the Monster Compendium`);
  }
  for (const [b, n] of Object.entries(per)) if (n > lim.per_base) add('error', `${n} custom enemies are made from ${enemyName(b) || b}: at most ${lim.per_base} per level`);
  const whose = new Map();   // (one level can't hold one enemy twice: customenemies.check_project refuses it too)
  for (const c of list) {
    const u = ceUuid(p.uuid, c), same = ceSameAs(c), twin = whose.get(u);
    if (twin) add('error', `${twin.name} and ${c.name} would be one enemy to the game: choose another "Counts as" for one of them (Custom enemies)`);
    else whose.set(u, c);
    if (!same) continue;
    const now = (ceOtherOf(u) || same).name || same.name;
    if (now && now.toLowerCase() !== String(c.name || '').toLowerCase()) add('warn', `${c.name} counts as the same enemy as ${now} of another level, but has another name: the game tells players of an "ID conflict". Give both one name`);
  }
  for (const [c, e] of letGo) {
    if (placed.includes(c)) continue;
    placed.push(c);
    if (ceNeverLetGo(c)) add('warn', `${c.name} is not placed, and ${e.name} is to let it go: the game lets no boss and no thing go, so it never comes`);
    else add('info', `${c.name} is not placed, but ${e.name} lets it go: it goes into the game too`);
  }
  for (const [c, e] of direct.length ? ceLetGoFromLib(direct) : []) {   // (scriptenemies.with_let_go adds them to the build)
    if (ceNeverLetGo(c)) { add('warn', `${c.name} of your enemy library is a boss or a thing, and ${e.name} is to let it go: the game lets no such one go, so it never comes`); continue; }
    const b = ceBaseInfo(c.base), needs = [b && b.dlc && !b.basegame && `the ${b.dlc} DLC`, c.own && c.own.rom && 'your own ROM'].filter(Boolean);
    add('info', `${c.name} of your enemy library comes along: ${e.name} lets it go` + (needs.length ? ` (it needs ${needs.join(' and ')})` : ''));
  }
  for (const c of list) if (!placed.includes(c)) add('info', `${c.name} (custom enemy) is not placed: only placed ones go into the game`);
  if (placed.length) {
    const dlcs = [...new Set(placed.filter((c) => !ceIsBaseGame(c.base) && !ceIsMod(c.base)).map((c) => (ceBaseInfo(c.base) || {}).dlc).filter(Boolean))];
    add('info', `Custom enemies: the level installs into package ${pk} only (the mod loader picks a free one)` + (dlcs.length ? `; players need ${dlcs.join(' and ')}` : ''));
  }
  for (const mode of PLACE_MODES) {   // (one set of sprite files per base in a stage: the first one loaded draws all)
    const q = p[mode] || {}, names = new Set((q.enemies || []).map((e) => e.name).concat((q.spawners || []).map((s) => s.name)));
    for (const folder of new Set(placed.filter((c) => !c.clone).map((c) => ceFolder(c.base)))) {   // (a clone has its own files)
      if (!ceArtEdited((p.enemy_art || {})[folder])) continue;
      const mine = placed.filter((c) => !c.clone && ceFolder(c.base) === folder && names.has('@' + c.id) && !ceOwnColours(c.base));
      const orig = [...names].filter((n) => n[0] !== '@' && ceBaseInfo(n) && ceFolder(n) === folder);
      if (mine.length && orig.length) {
        add('warn', `${mode === 'hard' ? 'Hard' : 'Normal'} mode places ${orig.map((n) => enemyName(n) || n).join(', ')} and ${mine.map((c) => c.name).join(', ')}, ` +
            "which share sprite files: the game draws them all in the colours of whichever loads first (yours or the original's)");
      }
    }
  }
  return out;
}
// The two previews: yours (in its colours) and the original, animated while the dialog is open.
function cePreviewLoop(now) {
  if (!$('dlg-enemies').open) return;
  const c = ceCur();
  for (const [id, name] of [['ce-pv', c ? '@' + c.id : null], ['ce-pv-base', c ? c.base : null]]) {
    const cv = $(id), x = cv.getContext('2d');
    x.clearRect(0, 0, cv.width, cv.height);
    const m = name && enemySprite(name);
    if (!m || !m.im) continue;
    const s = Math.max(1, Math.min(4, Math.floor(Math.min((cv.width - 8) / m.w, (cv.height - 8) / m.h)))) || 1;
    const f = spriteFrame(m, now - CE.t0);
    x.imageSmoothingEnabled = false;
    x.drawImage(m.im, f * m.w, 0, m.w, m.h, (cv.width - m.w * s) / 2, (cv.height - m.h * s) / 2, m.w * s, m.h * s);
  }
  CE.raf = requestAnimationFrame(cePreviewLoop);
}

// ---------------------------------------------------------------- properties
function words(hexs) {
  const out = [];
  for (let i = 0; i + 8 <= hexs.length; i += 8) {
    const v = parseInt(hexs.slice(i, i + 8), 16) >>> 0;
    const f = new DataView(new Uint32Array([v]).buffer).getFloat32(0, true);
    const fl = Number.isFinite(f) && Math.abs(f) > 1e-4 && Math.abs(f) < 1e7 && (v & 0x7F800000) ? `  (${+f.toFixed(3)}f)` : '';
    out.push(`[${i / 8}] 0x${hexs.slice(i, i + 8).toUpperCase()} = ${v | 0}${fl}`);
  }
  return out.join('\n');
}
// Enemy behavior is the enemy type's own code; a placement only picks a variant through its flags word.
// Offer the values the shipped stages use (with where), plus the current value if it is custom.
function fillFlagVariants(o) {
  $('p-flags').value = o.flags;
  const e = S.index.enemies.find((x) => x.name === baseOf(o.name)), vars = (e && e.flag_variants) || {};
  const keys = Object.keys(vars).sort((a, b) => +a - +b);
  if (!keys.includes(String(o.flags))) keys.push(String(o.flags));
  $('p-flag-variant').innerHTML = keys.map((k) => {
    const v = vars[k];
    const where = v ? `${v.count}× in ${v.stages.slice(0, 3).join(', ')}${v.stages.length > 3 ? '…' : ''}` : 'custom';
    return `<option value="${esc(k)}">0x${(+k >>> 0).toString(16)} — ${esc(where)}</option>`;
  }).join('');
  $('p-flag-variant').value = String(o.flags);
  $('p-flags-hint').textContent = keys.length > 1
    ? 'This enemy has variants: the game picks them from these flags (direction, count, pattern…).'
    : 'The shipped levels always use 0 for this enemy.';
}
$('p-flag-variant').onchange = () => { $('p-flags').value = $('p-flag-variant').value; applyProps(); };
// The inspector shows plain pixels; facing (x bit 0) and co-op/solo spawning (y bits 14/15; a gimmick's flags)
// have their own controls.
function posOf(o, k) {
  if (k === 'player') return { x: xPx(o[0]), y: Y(o[1]) };
  if (k === 'spawner') return { x: o.x1, y: Y(o.y1), x2: o.x2, y2: Y(o.y2) };
  if (k === 'enemy') return { x: xPx(o.x), y: Y(o.y) };
  return { x: GY(o.x), y: GY(o.y) };
}
function showPosition() {   // cheap refresh while dragging (showProps rebuilds the loot tables)
  const o = S.sel && getObj(S.sel);
  if (!o) return;
  const q = posOf(o, S.sel.kind);
  $('p-x').value = q.x; $('p-y').value = q.y;
  if (S.sel.kind === 'spawner') { $('p-x2').value = q.x2; $('p-y2').value = q.y2; }
  $('sel-info').textContent = `${S.sel.kind} #${S.sel.i} @ ${q.x},${q.y}`;
}
function showProps() {
  if (multiOn()) { showMultiProps(); return; }
  $('props').classList.remove('multi');
  const o = S.sel && getObj(S.sel);
  if (o !== S.lootSnapFor) S.lootSnapFor = null;
  inspectorOpen(!!o);
  if (!o) { $('sel-info').textContent = ''; return; }
  const k = S.sel.kind;
  const common = (k === 'enemy' || k === 'spawner') && enemyName(o.name);
  $('props-kind').innerHTML = (common ? `${esc(common)} <span class="muted small">${esc(o.name)}</span>`
    : esc(k === 'player' ? 'Player start ' + (S.sel.i + 1) : baseName(k === 'gimmick' ? fullName(o) : o.name))) +
    `<span class="id">${{ player: 'start', enemy: 'enemy', gimmick: 'gimmick', spawner: 'spawner' }[k]} #${S.sel.i}</span>`;
  $('p-name').disabled = k === 'player';
  $('p-name').value = k === 'player' ? 'player ' + (S.sel.i + 1) : k === 'gimmick' ? fullName(o) : o.name;
  showPosition();
  $('p-rect').classList.toggle('hidden', k !== 'spawner');
  $('p-flags-wrap').classList.toggle('hidden', k !== 'enemy');
  if (k === 'enemy') { fillFlagVariants(o); renderFlagFields(o); }
  const bn = k === 'enemy' ? bossNote(o.name) : '';
  $('p-boss').classList.toggle('hidden', !bn); $('p-boss').textContent = bn;
  showOther(o, k);
  const params = k === 'player' ? '' : o.params || '';
  $('p-params').value = params.replace(/(.{8})/g, '$1 ').trim();
  $('p-raw').classList.toggle('hidden', k === 'player');
  $('p-words').textContent = words(params);
  const names = k === 'gimmick' ? S.index.gimmicks : k === 'spawner' ? customEntries().concat(S.index.spawners) : enemyTypes();
  $('all-names').innerHTML = names.map((n) => `<option value="${esc(n.name)}"${k !== 'gimmick' && enemyName(n.name) ? ` label="${esc(enemyName(n.name))}"` : ''}>`).join('');
  renderInspectorExtras(o, k);
  if (k === 'gimmick') renderLoot(o);
  else if (k === 'enemy') renderDrops(o);
  else { $('p-loot').classList.add('hidden'); $('p-loot').innerHTML = ''; }
}
// ---------------------------------------------------------------- loot (treasure chests, placed items)
// treasureBox params: style, flag, kind, chest id, then (item, weight) pairs; item = type << 16 | index.
// setItem params: (x, y, item) triples. Weights are relative: chance = weight / sum.
let itemOptionsHtml = null, itemOptionsFor = null;   // (made again when the index is: a game mod turned on adds items)
// Where an item comes from, after its name: a DLC, or a game mod that is installed (hodlib/items.mod_items).
function itemSource(it) { return it.mod && (((S.index || {}).game_mods || {})[it.mod] || {}).built_in ? '' : it.mod ? ` (${esc(it.mod_title || it.mod)})` : it.package ? ' (DLC)' : ''; }   // (HTML)
function itemOptions() {
  if (itemOptionsHtml && itemOptionsFor === S.index.items) return itemOptionsHtml;
  itemOptionsFor = S.index.items;
  const groups = {};
  for (const it of S.index.items) (groups[it.kind] = groups[it.kind] || []).push(it);
  itemOptionsHtml = Object.entries(groups).map(([kind, list]) =>
    `<optgroup label="${esc(kind)}">` + list.map((it) => `<option value="${it.id >>> 0}">${esc(it.name)}${itemSource(it)}</option>`).join('') + '</optgroup>').join('');
  return itemOptionsHtml;
}
// An item missing from the catalog (e.g. from DLC not installed here) keeps its id instead of being replaced.
function setItemSelect(sel, id) {
  sel.value = String(id >>> 0);
  if (sel.value !== String(id >>> 0)) {
    sel.insertAdjacentHTML('afterbegin', `<option value="${id >>> 0}">Unknown item 0x${(id >>> 0).toString(16)}</option>`);
    sel.value = String(id >>> 0);
  }
}
function itemName(id) {
  const it = S.index.items.find((x) => x.id === id);
  return it ? `${it.name} (${it.kind})` : `item 0x${hex(id >>> 0, 8)}`;
}
function hexWords(h) {
  const w = [];
  for (let i = 0; i + 8 <= h.length; i += 8) w.push(parseInt(h.slice(i, i + 8), 16) >>> 0);
  return w;
}
function wordsHex(w) { return w.map((v) => (v >>> 0).toString(16).padStart(8, '0')).join(''); }
// Chest styles (treasureBox word 0; checked in its init 823A87A0): 4 and 6 behave differently.
const CHEST_STYLES = { 0: 'style 0', 1: 'style 1', 2: 'style 2', 3: 'style 3 (Water of Life when playing together)', 4: 'boss chest (appears when the boss is defeated)', 5: 'style 5', 6: 'mimic (an enemy)' };
// An item's chance when the chest opens: roll = rand(max(total × 10, 10000)), so out of 1000 until the total passes 1000.
function chestPct(chances, k) {
  const total = chances.reduce((a, b) => a + b, 0);
  const p = (100 * chances[k]) / Math.max(total, 1000);
  return `${+p.toFixed(1)}%`;
}
function renderLoot(o) {
  const box = $('p-loot'), name = baseName(o.name || '');
  const isChest = name === 'treasureBox', isSet = name === 'setItem';
  box.classList.toggle('hidden', !isChest && !isSet);
  if (!isChest && !isSet) { box.innerHTML = ''; return; }
  const w = hexWords(o.params || '');
  let rows = '';
  if (isChest) {
    while (w.length < 4) w.push(0);
    const pairs = [];
    for (let i = 4; i + 1 < w.length; i += 2) pairs.push([w[i], w[i + 1]]);
    const chances = pairs.map((p) => Math.min(100000, p[1] >>> 0));
    rows = pairs.map(([id], k) => `<tr data-k="${k}">
        <td><select class="loot-item">${itemOptions()}</select></td>
        <td><input class="loot-w" type="number" min="0" value="${chances[k]}" title="Chance out of 1000"></td>
        <td class="small">${chestPct(chances, k)}</td>
        <td><button type="button" class="loot-del" title="Remove">×</button></td></tr>`).join('');
    const styles = Object.entries(CHEST_STYLES).map(([v, t]) => `<option value="${v}"${+v === (w[0] | 0) ? ' selected' : ''}>${esc(t)}</option>`).join('') +
                   (CHEST_STYLES[w[0] | 0] === undefined ? `<option value="${w[0] | 0}" selected>${w[0] | 0} (not seen in the game)</option>` : '');
    const linked = o.pool ? cpFind(o.pool) : null;
    if (linked) rows = rows.replace(/<select class="loot-item">/g, '<select class="loot-item" disabled>').replace(/<input class="loot-w"/g, '<input class="loot-w" disabled')
      .replace(/<button type="button" class="loot-del" title="Remove">×<\/button>/g, '');
    const src = `<option value="">this chest's own list</option>` + cpList().map((c) => `<option value="${esc(c.id)}"${linked === c ? ' selected' : ''}>level pool: ${esc(c.name)}</option>`).join('');
    box.innerHTML = `<h4>Chest loot</h4>
      <div class="row small"><label>Style <select id="loot-style">${styles}</select></label>
      <label class="chk"><input id="loot-mirror" type="checkbox"${w[1] ? ' checked' : ''}> mirrored</label></div>
      <div class="row small"><label title="The game's pool: one of its items drops when none of the chest's own items comes up">Pool 1 <select id="loot-pool1">${gamePoolOptions(w[2] | 0)}</select></label>
      <label title="A second game pool, added to the first">Pool 2 <select id="loot-id">${gamePoolOptions(w[3] | 0)}</select></label></div>
      <p class="small muted" id="loot-poolinfo">${[w[2] | 0, w[3] | 0].map((n, k) => n < 0 ? '' : `Pool ${k + 1} (${n}): ${esc(gamePoolText(n, 12))}`).filter(Boolean).join('<br>') || 'No game pools.'}</p>
      <div class="row small"><label>Items from <select id="loot-src">${src}</select></label><button type="button" id="loot-pools">Level pools…</button></div>
      <table class="loot"><tr><th>Item</th><th>/ 1000</th><th></th><th></th></tr>${rows}</table>
      ${linked ? `<p class="hint">These are the items of the level pool <b>${esc(linked.name)}</b>: change them in Level pools…, or choose "this chest's own list" to edit them here.</p>` : '<button type="button" id="loot-add">Add item</button>'}
      <p class="hint">Each item has its own chance out of 1000 (luck raises equipment and spells; with luck, money, consumables and special items come up 2 or 4 times less often). Items the opening character can't use, and items at 0, are left out first. When none comes up, one item from the pools drops (with no pools, the first item; with no items, Treasure).</p>`;
    pairs.forEach(([id], k) => setItemSelect(box.querySelector(`tr[data-k="${k}"] .loot-item`), id));
  } else {
    const trip = [];
    for (let i = 0; i + 2 < w.length; i += 3) trip.push([w[i], w[i + 1], w[i + 2]]);
    rows = trip.map(([x, y, id], k) => `<tr data-k="${k}">
        <td><select class="loot-item">${itemOptions()}</select></td>
        <td><input class="set-x" type="number" value="${x}"></td><td><input class="set-y" type="number" value="${y}"></td>
        <td><button type="button" class="loot-del">×</button></td></tr>`).join('');
    box.innerHTML = `<h4>Placed items</h4><table class="loot"><tr><th>Item</th><th>X</th><th>Y</th><th></th></tr>${rows}</table>
      <button type="button" id="loot-add">Add item</button><p class="hint">Each row puts one pickup at X,Y (pixels).</p>`;
    trip.forEach(([, , id], k) => setItemSelect(box.querySelector(`tr[data-k="${k}"] .loot-item`), id));
  }
  box.oninput = box.onchange = (ev) => {
    if (ev.target.id === 'loot-src') { if (ev.type === 'change') cpLink(o, ev.target.value); return; }
    if (!ev.target.matches('input, select')) return;
    commitLoot(o, isChest, false, undefined, ev.type === 'input');
    if (ev.type === 'change' && (ev.target.id === 'loot-pool1' || ev.target.id === 'loot-id')) renderLoot(o);   // (the pools' items below them)
  };
  box.onclick = (ev) => {
    if (ev.target.classList.contains('loot-del')) { commitLoot(o, isChest, false, +ev.target.closest('tr').dataset.k); }
    if (ev.target.id === 'loot-add') commitLoot(o, isChest, true);
    if (ev.target.id === 'loot-pools') cpOpen(o.pool && cpFind(o.pool) ? o.pool : null);
  };
}
function commitLoot(o, isChest, add, removeIdx, typing = false) {
  if (S.lootSnapFor !== o) { snapshot(); S.lootSnapFor = o; }   // one undo step per object being edited
  touch();
  const box = $('p-loot'), rows = [...box.querySelectorAll('tr[data-k]')];
  let w;
  if (isChest) {
    const int = (id) => (Math.round(+$(id).value) | 0) >>> 0;
    w = [int('loot-style'), $('loot-mirror').checked ? 1 : 0, int('loot-pool1'), int('loot-id')];
    rows.forEach((tr, k) => {
      if (k === removeIdx) return;
      const wIn = tr.querySelector('.loot-w'), wt = Math.max(0, Math.min(100000, Math.round(+wIn.value) || 0));
      if (wIn.value !== String(wt) && !typing) wIn.value = wt;
      w.push(+tr.querySelector('.loot-item').value >>> 0, wt);
    });
    if (add) w.push((13 << 16) | 0, 10);
  } else {
    w = [];
    rows.forEach((tr, k) => {
      if (k === removeIdx) return;
      const cl = (v, hi) => Math.max(0, Math.min(hi, Math.round(+v) || 0));
      w.push(cl(tr.querySelector('.set-x').value, S.project.width * CELL - 1), cl(tr.querySelector('.set-y').value, S.project.height * CELL - 1),
             +tr.querySelector('.loot-item').value >>> 0);
    });
    if (add) w.push(Math.max(0, GY(o.x || 0)), Math.max(0, GY(o.y || 0)), (13 << 16) | 0);
  }
  o.params = wordsHex(w);
  $('p-params').value = o.params.replace(/(.{8})/g, '$1 ').trim();
  $('p-words').textContent = words(o.params);
  if (add || removeIdx !== undefined) renderLoot(o); else {
    // refresh chance column without rebuilding the selects
    const ws = rows.map((tr) => Math.max(0, Math.min(100000, Math.round(+(tr.querySelector('.loot-w') || { value: 0 }).value) || 0)));
    rows.forEach((tr, k) => { const c = tr.children[2]; if (isChest && c) c.textContent = chestPct(ws, k); });
  }
}

// ---------------------------------------------------------------- chest pools
// A chest's Pool 1 and 2 (treasureBox words 2 and 3) are the game's pools: each item record of seven item sets carries a
// pool number, the same in every stage (hodlib/items.pools; docs/research/CHEST_POOLS.md), so a level can't change
// them. A level pool is the editor's stand-in: an item list kept in the level (chest_pools) that linked chests (their
// "pool") get as their own items, each with an equal share of 1000, so one of them comes up about evenly (luck nudges
// equipment up and money and consumables down; items the opening character can't use are left out first, and the share
// they leave falls to the game pools). Only the chests' params reach the game: the pools and links are editor data.
const CP = { sel: null };
function cpList() { return (S.project && S.project.chest_pools) || []; }
function cpFind(id) { return cpList().find((c) => c.id === id) || null; }
function cpItemName(id) { const it = S.index.items.find((x) => x.id === (id >>> 0)); return it ? it.name : 'item 0x' + (id >>> 0).toString(16); }
function gamePoolText(n, most = 6) {
  const ids = ((S.index && S.index.item_pools) || {})[String(n)] || [];
  if (!ids.length) return 'no items (in the game and DLC installed here)';
  const names = ids.map(cpItemName);
  return names.slice(0, most).join(', ') + (names.length > most ? ` … (${names.length} items)` : '');
}
function gamePoolOptions(cur) {
  const pools = (S.index && S.index.item_pools) || {}, nums = Object.keys(pools).map(Number).sort((a, b) => a - b);
  let h = `<option value="-1"${cur < 0 ? ' selected' : ''}>none</option>`;
  for (const n of nums) h += `<option value="${n}"${n === cur ? ' selected' : ''}>${n}: ${esc(gamePoolText(n, 3))}</option>`;
  if (cur >= 0 && !nums.includes(cur)) h += `<option value="${cur}" selected>${cur}: no items here</option>`;
  else if (cur < -1) h += `<option value="${cur}" selected>${cur}: none</option>`;
  return h;
}
function cpShares(n) { const base = Math.floor(1000 / Math.max(1, n)), extra = 1000 - base * n; return Array.from({ length: n }, (_, k) => base + (k < extra ? 1 : 0)); }
function cpWords(o, pool) {   // the chest's params with the pool's items in place of its own (style, mirror and game pools stay)
  const w = hexWords(o.params || '').slice(0, 4);
  while (w.length < 4) w.push(w.length >= 2 ? 0xFFFFFFFF : 0);
  const shares = cpShares(pool.items.length);
  pool.items.forEach((id, k) => w.push(id >>> 0, shares[k]));
  return wordsHex(w);
}
function cpChests() {
  const out = [];
  for (const m of PLACE_MODES) for (const g of ((S.project && S.project[m]) || {}).gimmicks || []) if (g.pool && baseName(g.name || '') === 'treasureBox') out.push(g);
  return out;
}
function cpUses(id) { return cpChests().filter((g) => g.pool === id).length; }
function cpRestamp() {   // every linked chest takes its pool's items again; a link to a pool that is gone goes (its items stay)
  for (const g of cpChests()) { const p = cpFind(g.pool); if (p) g.params = cpWords(g, p); else delete g.pool; }
}
function cpShowParams(o) {
  if (S.sel && getObj(S.sel) === o && $('p-params')) { $('p-params').value = o.params.replace(/(.{8})/g, '$1 ').trim(); $('p-words').textContent = words(o.params); }
}
function cpLink(o, id) {   // "Items from": a level pool (its items replace the chest's) or the chest's own list (they stay)
  snapshot();
  const p = id ? cpFind(id) : null;
  if (p) { o.pool = p.id; o.params = cpWords(o, p); } else delete o.pool;
  cpShowParams(o); renderLoot(o); draw();
  status(p ? `Chest linked to the level pool ${p.name}` : "Chest keeps its items as its own list");
}
function cpNewId() { let id; do id = 'p' + randB36(7); while (!/^[a-z0-9]{2,12}$/.test(id) || cpFind(id)); return id; }
function cpOpen(sel) {
  CP.sel = sel || CP.sel;
  if (!cpFind(CP.sel)) CP.sel = cpList().length ? cpList()[0].id : null;
  cpRender();
  if (!$('dlg-pools').open) $('dlg-pools').showModal();
}
function cpRender() {
  const list = cpList();
  if (!cpFind(CP.sel)) CP.sel = list.length ? list[0].id : null;
  $('cp-list').innerHTML = list.map((c) => `<li data-id="${esc(c.id)}" class="${c.id === CP.sel ? 'active' : ''}" title="${esc(c.name)}">` +
    `<span class="item"><span class="nm2"><span>${esc(c.name)}</span><span class="muted small">${c.items.length} item(s)</span></span></span>` +
    `<span class="tag">${cpUses(c.id)} chest(s)</span></li>`).join('') || '<li class="muted small">No level pools yet</li>';
  const c = cpFind(CP.sel), main = $('cp-main');
  $('cp-dup').disabled = $('cp-del').disabled = !c;
  $('cp-add').disabled = list.length >= CAPS.chest_pools;
  if (!c) { main.innerHTML = '<p class="muted">Make a pool with New, then link chests to it: select a chest, and in its Chest loot choose the pool under "Items from".</p>'; return; }
  const shares = cpShares(c.items.length);
  main.innerHTML = `<h4>Name</h4><input id="cp-name" maxlength="40" value="${esc(c.name)}">
    <h4>Items <span class="muted small">${c.items.length} of ${CAPS.chest_pool_items}${c.items.length ? `; each one ${(100 / c.items.length).toFixed(1)}% when the chest opens` : ''}</span></h4>
    <table class="loot"><tr><th>Item</th><th>/ 1000</th><th></th></tr>${c.items.map((id, k) => `<tr data-k="${k}"><td><select class="cp-item">${itemOptions()}</select></td>` +
      `<td class="small">${shares[k]}</td><td><button type="button" class="cp-rm" title="Remove">×</button></td></tr>`).join('')}</table>
    <div class="row small"><button type="button" id="cp-additem"${c.items.length >= CAPS.chest_pool_items ? ' disabled' : ''}>Add item</button>
      <label title="Adds every item of one of the game's pools that this pool does not have yet">Add a game pool <select id="cp-game">${gamePoolOptions(-1)}</select></label>
      <button type="button" id="cp-clear"${c.items.length ? '' : ' disabled'}>Remove all</button></div>
    <p class="hint">${cpUses(c.id)} chest(s) use this pool; they get these items as their own, each with the same chance. Items the
      opening character can't use are left out first; the share they leave falls to the chest's game pools (Pool 1 and 2), or
      to its first item. Luck makes equipment and spells a little likelier, money and consumables less likely.</p>`;
  c.items.forEach((id, k) => setItemSelect(main.querySelector(`tr[data-k="${k}"] .cp-item`), id));
}
function cpEdit(fn) {   // one undo step per change; linked chests follow at once
  snapshot(); fn(); cpRestamp(); cpRender();
  const o = S.sel ? getObj(S.sel) : null;
  if (o && baseName(o.name || '') === 'treasureBox') { cpShowParams(o); renderLoot(o); }
  draw();
}
$('cp-list').addEventListener('click', (e) => { const li = e.target.closest('li[data-id]'); if (li) { CP.sel = li.dataset.id; cpRender(); } });
$('cp-add').onclick = () => {
  const name = 'Pool ' + (cpList().length + 1);
  cpEdit(() => { if (!S.project.chest_pools) S.project.chest_pools = []; const id = cpNewId(); S.project.chest_pools.push({ id, name, items: [] }); CP.sel = id; });
};
$('cp-dup').onclick = () => {
  const c = cpFind(CP.sel);
  if (c && cpList().length < CAPS.chest_pools) cpEdit(() => { const id = cpNewId(); S.project.chest_pools.push({ id, name: (c.name + ' copy').slice(0, 40), items: c.items.slice() }); CP.sel = id; });
};
$('cp-del').onclick = () => {
  const c = cpFind(CP.sel);
  if (!c) return;
  const n = cpUses(c.id);
  if (n && !confirm(`${n} chest(s) use the pool ${c.name}. Delete it anyway? Those chests keep its items as their own list.`)) return;
  cpEdit(() => { S.project.chest_pools = cpList().filter((x) => x.id !== c.id); if (!S.project.chest_pools.length) delete S.project.chest_pools; CP.sel = null; });
};
$('cp-main').addEventListener('change', (e) => {
  const c = cpFind(CP.sel);
  if (!c) return;
  if (e.target.id === 'cp-name') {
    const v = e.target.value.trim().slice(0, 40);
    if (v && v !== c.name) cpEdit(() => { cpFind(c.id).name = v; }); else e.target.value = c.name;
  } else if (e.target.classList.contains('cp-item')) {
    const k = +e.target.closest('tr').dataset.k, v = +e.target.value >>> 0;
    cpEdit(() => { cpFind(c.id).items[k] = v; });
  } else if (e.target.id === 'cp-game') {
    const n = +e.target.value;
    if (n < 0) return;
    const add = (((S.index && S.index.item_pools) || {})[String(n)] || []).filter((id) => !c.items.includes(id));
    if (!add.length) { status(`The pool already has every item of the game's pool ${n}`); e.target.value = '-1'; return; }
    const room = CAPS.chest_pool_items - c.items.length;
    if (room <= 0) { status(`The pool is full (${CAPS.chest_pool_items} items on ${targetGame()})`, true); e.target.value = '-1'; return; }
    cpEdit(() => { const p = cpFind(c.id); p.items.push(...add.slice(0, room)); });
    if (add.length > room) status(`${add.length - room} item(s) of the game's pool ${n} did not fit: a pool holds ${CAPS.chest_pool_items}`, true);
  }
});
$('cp-main').addEventListener('click', (e) => {
  const c = cpFind(CP.sel);
  if (!c) return;
  if (e.target.classList.contains('cp-rm')) { const k = +e.target.closest('tr').dataset.k; cpEdit(() => { cpFind(c.id).items.splice(k, 1); }); }
  if (e.target.id === 'cp-additem' && c.items.length < CAPS.chest_pool_items) cpEdit(() => { cpFind(c.id).items.push((13 << 16) | 0); });
  if (e.target.id === 'cp-clear') cpEdit(() => { cpFind(c.id).items = []; });
});

// ---------------------------------------------------------------- enemy drops (read only)
// Every enemy has one common and one rare drop (chances in 1/1000, rare rolled first). The game uses the same
// table in every stage, so the editor shows it for reference; chests and placed items are the per-level loot.
function renderDrops(o) {
  const box = $('p-loot'), name = o.name || '', cu = customOf(name), d = cu || (S.index.drops || {})[name];
  box.classList.remove('hidden');
  box.oninput = box.onchange = box.onclick = null;
  if (cu) {
    box.innerHTML = `<h4>Your enemy type</h4><p class="hint">${esc(cu.name)}: HP ${esc(Number(cu.hp) | 0)}, attack ${esc(Number(cu.attack) | 0)}; it moves and attacks like
      ${esc(enemyLabel(cu.base))}.</p><table class="loot"><tr><th></th><th>Item</th><th>Chance</th></tr>
      <tr><td>Common</td><td>${esc(itemName0(cu.common))}</td><td>${cu.common ? cu.common_chance / 10 + '%' : ''}</td></tr>
      <tr><td>Rare</td><td>${esc(itemName0(cu.rare))}</td><td>${cu.rare ? cu.rare_chance / 10 + '%' : ''}</td></tr></table>
      <button type="button" id="p-ce-edit" class="ghost">Edit ${esc(cu.name)}…</button>`;
    box.onclick = (e) => { if (e.target.id === 'p-ce-edit') ceOpen(cu.id); };
    return;
  }
  box.innerHTML = d
    ? `<h4>Drops</h4><table class="loot"><tr><th></th><th>Item</th><th>Chance</th></tr>
        <tr><td>Common</td><td>${esc(itemName0(d.common))}</td><td>${d.common ? d.common_chance / 10 + '%' : ''}</td></tr>
        <tr><td>Rare</td><td>${esc(itemName0(d.rare))}</td><td>${d.rare ? d.rare_chance / 10 + '%' : ''}</td></tr></table>
       <p class="hint">Set by the game for every level. For level-specific loot use a treasureBox or setItem gimmick.</p>`
    : `<h4>Drops</h4><p class="hint">${esc(name)} has no drop table in the game data.</p>`;
}
function itemName0(id) { return id ? itemName(id) : 'nothing'; }
function esc(t) { return String(t).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`); }

function applyProps(e) {
  const o = S.sel && getObj(S.sel);
  if (!o) return;
  const k = S.sel.kind, p = S.project;
  const raw = !!(e && e.target && e.target.id === 'p-apply');   // only "Apply raw" takes the params box
  const params = raw ? $('p-params').value.replace(/[^0-9a-fA-F]/g, '') : (k === 'player' ? '' : o.params || '');
  // Enemy and spawner records are fixed size in the set file; gimmick params are whole 4-byte words.
  if ((k === 'enemy' || k === 'spawner') && params.length !== 16) { status('Enemy and spawner parameters must be exactly 8 bytes (2 words)', true); return; }
  if (k === 'gimmick' && params.length % 8) { status('Gimmick parameters must be whole 4-byte words', true); return; }
  const ids = k === 'spawner' ? ['p-x', 'p-y', 'p-x2', 'p-y2'] : ['p-x', 'p-y'];
  const nums = ids.map((id) => +$(id).value), maxs = [p.width * CELL - 1, p.height * CELL - 1];
  const mins = [0, k === 'gimmick' ? -512 : 0];   // gimmicks may sit above the top (falling rocks: -32)
  // (a position left as it was is not checked: an older level's spawner may reach past the edge, and its name or
  // settings must still be editable; the level check tells about it)
  const was = posOf(o, k), cur = k === 'spawner' ? [was.x, was.y, was.x2, was.y2] : [was.x, was.y];
  if (nums.some((v, j) => !Number.isInteger(v) || (v !== cur[j] && (v < mins[j % 2] || v > maxs[j % 2])))) {
    status(`Positions are whole pixels inside the level (0..${maxs[0]}, 0..${maxs[1]})`, true); showPosition(); return;
  }
  let name = $('p-name').value.trim();
  if (k !== 'player') {
    if (k === 'gimmick') name = '+'.repeat(depthOf(o.name)) + baseName(name);
    if (!OBJ_NAME_RE.test(name)) { status('Names use letters, digits, _ . and - only (no spaces or other symbols)', true); return; }
    const most = k === 'gimmick' ? 25 : 16;
    if (name.length > most) { status(`Names are at most ${most} characters in the game files`, true); return; }
  }
  snapshot();
  const [nx, ny, nx2, ny2] = nums;
  if (k === 'player') { o[0] = xWord(nx, o[0]); o[1] = yWord(ny, o[1]); }
  else {
    if (k === 'gimmick') setFullName(o, name); else o.name = name;
    if (raw && o.pool && params.toLowerCase() !== String(o.params || '').toLowerCase()) delete o.pool;   // (raw params: no longer the pool's)
    o.params = params.toLowerCase();
    if (k === 'spawner') {   // corners in order: the game (and the drag code) expect x1 <= x2, y1 <= y2
      Object.assign(o, { x1: Math.min(nx, nx2), y1: yWord(Math.min(ny, ny2), o.y1), x2: Math.max(nx, nx2), y2: yWord(Math.max(ny, ny2), o.y2) });
    }
    else if (k === 'enemy') { o.x = xWord(nx, o.x); o.y = yWord(ny, o.y); o.flags = +$('p-flags').value >>> 0; }
    else if (!o.x && !o.y) {   // stage-wide: stays at the origin (see moveObj)
      if (nx || ny) status('A stage-wide object stays at 0,0: edit the positions in its settings', true);
    } else {
      const gx = !nx && !ny ? 1 : nx;   // (0,0 is for stage-wide objects)
      o.params = shiftItemPositions(o, gx - GY(o.x), ny - GY(o.y), true, false, true); o.x = gWord(gx); o.y = gWord(ny);
    }
  }
  renderScript(); showProps(); draw();
}
function duplicateOne(kind, o) {   // a copy 32 px to the right, added at the end of its list: returns its index
  const c = clone(o), maxX = S.project.width * CELL - 1, dx = 32;
  if (kind === 'spawner') {
    const sh = Math.max(0, Math.min(dx, maxX - c.x2)); c.x1 += sh; c.x2 += sh;
  } else if (kind === 'enemy') c.x = xWord(Math.min(maxX, xPx(c.x) + dx), c.x);
  else if (c.x || c.y) { const was = GY(c.x), nx = Math.min(maxX, was + dx); c.params = shiftItemPositions(c, nx - was, 0, true, false, true); c.x = gWord(nx); }
  // (stage-origin gimmicks stay at the origin: their params hold absolute positions)
  if (kind === 'gimmick') setDepth(c, 0);
  listOf(kind).push(c);
  return listOf(kind).length - 1;
}
function duplicateSel() {
  if (multiOn()) { duplicateMulti(); return; }
  const o = S.sel && getObj(S.sel);
  if (!o || S.sel.kind === 'player') return;
  snapshot();
  S.sel = { kind: S.sel.kind, i: duplicateOne(S.sel.kind, o) };
  renderScript(); showProps(); draw();
}

// ---------------------------------------------------------------- script (gimmick tree)
function subtree(list, i) {
  const d = depthOf(list[i].name);
  let j = i + 1;
  while (j < list.length && depthOf(list[j].name) > d) j++;
  return [i, j];
}
// A gimmick's class name is a 26-byte field in the set file: `name` holds the first 16 bytes and `mid` (hex) the
// other 10, which continue the name when it is longer ("ceilingGuillotine", "+lightningWeather").
function midText(g) {
  let t = '';
  const h = g.mid || '';
  for (let i = 0; i + 2 <= h.length; i += 2) { const c = parseInt(h.slice(i, i + 2), 16); if (!c) break; t += String.fromCharCode(c); }
  return t;
}
function fullName(g) { return g.name.length >= 16 ? g.name + midText(g) : g.name; }
function setFullName(g, s) {
  s = s.slice(0, 25);                         // the game reads up to a NUL inside the 26 bytes
  if (s.length >= 16 || g.name.length >= 16) {
    let h = '';
    for (const ch of s.slice(16)) h += ch.charCodeAt(0).toString(16).padStart(2, '0');
    g.mid = h.padEnd(20, '0');
  }
  g.name = s.slice(0, 16);
}
function setDepth(g, d) {
  // Names an older editor cut short get their full catalog name back (by the full name, else the 16-byte part).
  const names = S.index.gimmicks.map((x) => x.name), shortest = (b) => names.filter((n) => n.startsWith(b)).sort((a, c) => a.length - c.length)[0];
  let base = baseName(fullName(g));
  const full = g.name.length >= 15 ? shortest(base) || shortest(baseName(g.name)) : null;   // (old 16-byte cuts only)
  if (full) base = full;
  setFullName(g, '+'.repeat(Math.max(0, d)) + base);
}
function linkChild(from, to) {
  const list = place().gimmicks;
  if (from === to) return;
  const [ta, tb] = subtree(list, to);
  if (from >= ta && from < tb) { status('Cannot link an object to its own child', true); return; }
  snapshot();
  const moved = list.splice(ta, tb - ta);
  const fromIdx = from > ta ? from - (tb - ta) : from;
  const [, fb] = subtree(list, fromIdx);
  const delta = depthOf(list[fromIdx].name) + 1 - depthOf(moved[0].name);
  moved.forEach((g) => setDepth(g, depthOf(g.name) + delta));
  list.splice(fb, 0, ...moved);
  S.sel = { kind: 'gimmick', i: fb };
  status(`Linked: ${baseName(fullName(list[fromIdx]))} → ${baseName(fullName(moved[0]))}`);
  renderScript(); showProps(); draw();
}
function scriptMove(dir) {
  S.linkFrom = null;   // indices change below
  if (!S.sel || S.sel.kind !== 'gimmick') return;
  const list = place().gimmicks, i = S.sel.i, d = depthOf(list[i].name), [a, b] = subtree(list, i);
  if (dir === 'in') {
    if (i === 0 || depthOf(list[i - 1].name) + 1 < d + 1) return;
    snapshot();
    for (let k = a; k < b; k++) setDepth(list[k], depthOf(list[k].name) + 1);
  } else if (dir === 'out') {
    if (d === 0) return;
    // Move the subtree after the end of its parent's subtree first, so later siblings keep their parent.
    let par = i - 1;
    while (par >= 0 && depthOf(list[par].name) >= d) par--;
    const [, pend] = subtree(list, par);
    snapshot();
    const block = list.splice(a, b - a);
    const at = pend - block.length;
    block.forEach((g) => setDepth(g, depthOf(g.name) - 1));
    list.splice(at, 0, ...block);
    S.sel.i = at;
  } else {
    // swap with the previous / next sibling subtree at the same depth
    if (dir === 'up') {
      let p = i - 1;
      while (p >= 0 && depthOf(list[p].name) > d) p--;
      if (p < 0 || depthOf(list[p].name) !== d) return;
      snapshot();
      const block = list.splice(a, b - a);
      list.splice(p, 0, ...block);
      S.sel.i = p;
    } else {
      if (b >= list.length || depthOf(list[b].name) !== d) return;
      const [, nb] = subtree(list, b);
      snapshot();
      const block = list.splice(a, b - a);
      list.splice(nb - (b - a), 0, ...block);
      S.sel.i = nb - (b - a);
    }
  }
  renderScript(); showProps(); draw();
}
function renderScript() {
  const ul = $('script-tree');
  if (!S.project) return;
  ul.innerHTML = '';
  place().gimmicks.forEach((g, i) => {
    const li = document.createElement('li');
    const d = depthOf(g.name);
    li.innerHTML = `<span>${'&nbsp;&nbsp;&nbsp;'.repeat(d)}${d ? '└ ' : ''}${esc(baseName(fullName(g)))}</span><span class="tag">#${i} ${GY(g.x)},${GY(g.y)}</span>`;
    if (S.sel && S.sel.kind === 'gimmick' && S.sel.i === i) li.classList.add('active');
    li.onclick = () => {
      if (!kindEditable('gimmick')) { status('The Gimmicks layer is hidden or locked', true); return; }
      S.sel = { kind: 'gimmick', i };
      if (g.x || g.y) { S.ox = GY(g.x) - view.width / S.zoom / 2; S.oy = GY(g.y) - view.height / S.zoom / 2; }
      renderScript(); showProps(); draw();
    };
    ul.appendChild(li);
  });
}

// ---------------------------------------------------------------- level tab
function fillLevelTab() {
  fillCeCount(); fillSurvival();
  const p = S.project;
  $('l-name').value = p.name; $('l-title').value = p.title;
  // (D4: the level's uuid in its details, short, with Copy for the full one; what it is a copy of)
  $('l-uuid').textContent = p.uuid ? p.uuid.slice(0, 8) : '';
  $('l-uuid').title = p.uuid ? `This level's identity (uuid): ${p.uuid}` : '';
  $('l-forked').textContent = p.forked_from ? `copy of ${p.forked_from.name || p.forked_from.uuid.slice(0, 8)}` : '';
  $('l-forked').title = p.forked_from ? `Made as a copy of the level ${p.forked_from.uuid}` : '';
  $('l-area').value = p.area; $('l-boss').value = p.boss_room;
  $('l-boss-more').value = (p.boss_rooms_more || []).join(', ');
  $('l-w').value = p.width; $('l-h').value = p.height; showSizeNote('l'); $('l-far-fit').value = p.far_fit === 'cover' ? 'cover' : 'tile';
  $('l-far-rom').textContent = p.far_rom ? `${(RT.games.find((g) => g.game === p.far_rom.game) || {}).short || p.far_rom.game} sector ${p.far_rom.sector} room ${p.far_rom.room} layer ${p.far_rom.layer} (used before the picture and parallax above)` : '(none)';
  fillStrength();
  $('l-collext').checked = !!p.collision_ext;
  fillTimeLimit();
  fillLevelScript();
  fillBossRooms();
  for (const [id, val] of [['l-bgm', p.bgm], ['l-bgm-boss', p.bgm_boss || ''], ['l-far', p.far], ['l-far-image', (p.far_image || '').split('/').pop()]]) {
    $(id).querySelectorAll('option[data-missing]').forEach((o) => o.remove());
    $(id).value = val;
    if ($(id).value !== val) {   // not installed here (missing DLC, deleted picture…): keep it, marked
      $(id).insertAdjacentHTML('afterbegin', `<option value="${esc(val)}" data-missing>${esc(val)} (missing)</option>`);
      $(id).value = val;
    }
  }
  updateLevelInfo();
}
// An installed editor level is this one: same id, or (installs from before ids) one of this level's names.
function ownInstall(e, p) {
  if (e.id && p.id) return e.id === p.id;
  return [p.name, ...(p.former_names || [])].includes(e.name);
}
// Which other package (official DLC or another editor level) already uses this level's chapter number.
// Where this level is installed: through the mod loader (its pack carries the level's id), or (older installs)
// directly by the editor. [{chapter, package}]
function installsOf(p) {
  const out = (S.index.loader_chapters || []).filter((c) => p.id && c.editor_id === p.id).map((c) => ({ chapter: c.chapter, package: c.package }));
  for (const [num, e] of Object.entries(S.index.editor_packages || {})) {
    if (e.name !== TEST_NAME && ownInstall(e, p)) out.push({ chapter: e.chapter, package: +num });
  }
  return out;
}
function stageCount() {   // chapter-list entries in the game now (base game + DLC + installed levels)
  return S.index.stages.length + Object.keys(S.index.editor_packages || {}).length + (S.index.loader_chapters || []).length;
}
// How many the game's Select a Chapter holds; 0: no end (an OpenHoD build with "chapters-any"; hodlib/toolcaps.max_stages)
function maxStages() { return S.index.max_stages === undefined ? 32 : S.index.max_stages || 0; }
function updateLevelInfo() {
  hostWordsPage();
  const p = S.project, inst = installsOf(p);
  $('l-info').innerHTML = `${p.width | 0}×${p.height | 0} cells = ${p.width * CELL | 0}×${p.height * CELL | 0} px, ${p.tilesets.length | 0} tilesets.<br>` +
    (inst.length ? `Installed as ${inst.map((i) => `chapter ${i.chapter} (package ${i.package})`).join(', ')}.`
                 : 'Not installed: Install puts it in the first free chapter (the mod loader picks chapter and package).') +
    `<br>${stageCount()}${maxStages() ? ` of ${maxStages()} chapter-list slots used` : ' chapters in the game now'} (base game + DLC + installed levels; chapter ${TEST_CHAPTER} is Play's).`;
}
function applyLevel() {
  const p = S.project;
  snapshot();
  p.name = cleanName($('l-name').value) || p.name;
  p.title = $('l-title').value;
  p.bgm = $('l-bgm').value; p.bgm_boss = $('l-bgm-boss').value;
  p.far = $('l-far').value; p.far_image = $('l-far-image').value ? 'projects/assets/' + $('l-far-image').value : '';
  p.far_fit = $('l-far-fit').value;
  p.area = +$('l-area').value; p.boss_room = +$('l-boss').value;
  p.boss_rooms_more = [...new Set(($('l-boss-more').value.match(/\d+/g) || []).map(Number).filter((r) => r >= 1 && r <= ROOM_MAX))].slice(0, 32);
  if (!p.boss_rooms_more.length) delete p.boss_rooms_more;
  loadFar(); updateLevelInfo();
  status('Level settings applied');
}
// Enemy strength: the six floats after the player starts in each difficulty's set file ("player_floats", hex, big
// endian), which the game multiplies its enemies' stats by: HP, attack, defence of ordinary enemies, then of bosses
// (sub_82240538). Empty = the default (hodlib/build_package.py STRENGTH_DEFAULT: Normal x1, Hard like Chapter 1's).
const STRENGTH_DEFAULT = { normal: [1, 1, 1, 1, 1, 1], hard: [4, 4, 1, 2.75, 4, 2] };
function strengthOf(pl, mode) {
  const h = String((pl || {}).player_floats || '');
  if (/^[0-9a-fA-F]{48}$/.test(h)) {
    const dv = new DataView(new Uint8Array(h.match(/../g).map((x) => parseInt(x, 16))).buffer);
    const v = [0, 1, 2, 3, 4, 5].map((i) => dv.getFloat32(4 * i));
    if (v.every((x) => x > 0 && x <= 100)) return v;
  }
  return STRENGTH_DEFAULT[mode === 'hard' ? 'hard' : 'normal'].slice();
}
function strengthHex(v) {
  const dv = new DataView(new ArrayBuffer(24));
  v.forEach((x, i) => dv.setFloat32(4 * i, x));
  return [...new Uint8Array(dv.buffer)].map((b) => b.toString(16).padStart(2, '0')).join('');
}
const strengthText = (v) => v.map((x) => '×' + +x.toFixed(3)).join(' ');
function fillStrength() {
  for (const mode of ['normal', 'hard']) {
    const row = document.querySelector(`#l-str tr[data-mode="${mode}"]`), v = strengthOf(S.project[mode], mode);
    row.querySelectorAll('td').forEach((td) => td.remove());
    v.forEach((x, i) => row.insertAdjacentHTML('beforeend', `<td><input type="number" min="0.1" max="100" step="any" data-i="${i}" value="${+x.toFixed(3)}"></td>`));
  }
}
function setStrength(mode, v) { S.project[mode].player_floats = v ? strengthHex(v) : ''; }
$('l-str').addEventListener('change', (e) => {
  const inp = e.target.closest('input[data-i]'), row = inp && inp.closest('tr[data-mode]');
  if (!inp || !row || !S.project) return;
  const mode = row.dataset.mode, v = strengthOf(S.project[mode], mode), x = +inp.value;
  if (!(x >= 0.1 && x <= 100)) { status('Enemy strength is a multiplier from 0.1 to 100', true); fillStrength(); return; }
  snapshot();
  v[+inp.dataset.i] = x;
  setStrength(mode, v);
  status(`${mode === 'hard' ? 'Hard' : 'Normal'} enemy strength: ${strengthText(v)}`);
});
$('l-str-from').onchange = async (e) => {
  const key = e.target.value;
  e.target.value = '';
  if (!key || !S.project) return;
  try {
    const m = await fetch(`/library/${key}/stage.json`).then((r) => r.json());
    snapshot();
    for (const mode of ['normal', 'hard']) setStrength(mode, strengthOf(m[mode] || m.normal, mode));
    fillStrength();
    status(`Enemy strength from ${key}: Normal ${strengthText(strengthOf(S.project.normal, 'normal'))}, Hard ${strengthText(strengthOf(S.project.hard, 'hard'))}`);
  } catch (err) { status(`Could not read ${key}'s enemy strength: ${err.message || err}`, true); }
};
$('l-str-default').onclick = () => {
  if (!S.project) return;
  snapshot();
  setStrength('normal', null); setStrength('hard', null);
  fillStrength();
  status("Enemy strength back to the defaults (Normal ×1, Hard like Chapter 1's Hard)");
};
// The Collision list after the setting changed (painting a custom shape turns it on by itself; the list's Shapes are
// always shown).
function collExtFollow() {
  if ($('l-collext') && S.project) $('l-collext').checked = !!S.project.collision_ext;   // (Level settings shows it)
  if ($('coll-list')) renderCollisionList();
}
$('l-collext').onchange = (e) => {
  const p = S.project;
  if (!p) return;
  if (e.target.checked) {
    snapshot();
    p.collision_ext = true;
    status('Extended collision on: custom shapes (the half and quarter blocks among them) are under Shapes in the Collision list. A level that uses one needs its game mod');
  } else {
    const n = extCells(p);
    if (n && !confirm(`${n} cell${n === 1 ? '' : 's'} of this level use${n === 1 ? 's' : ''} custom shapes (half or quarter blocks, or a mod's shapes). Turn them into solid blocks and switch Extended collision off?`)) {
      e.target.checked = true; return;
    }
    snapshot();
    for (let i = 0; i < p.hit.length; i++) if (shapeKeyOfCell(p, p.hit[i], i)) p.hit[i] = (p.hit[i] & ~0xFF) | 0x03;   // (the room number stays)
    delete p.collision_ext; delete p.collision_shapes; delete p.collision_shape_cells; delete p.oneway_stairs;   // (drawn stairs stay: plain floor slopes)
    S.collShape = null;
    S.chunks.clear(); S.roomsDirty = true;
    status(n ? `Extended collision off: ${n} cell${n === 1 ? '' : 's'} became solid blocks` : 'Extended collision off');
  }
  renderCollisionList(); draw();
};
// Custom time limit (docs/research/TIME_LIMIT.md, hodlib/stagetime.py): the stage's countdown instead of the game's
// 30:00, in whole minutes TL_MIN-TL_MAX (the HUD shows at most 99:59). Enhanced Level Editor Features sets it as the
// stage starts, so the level then needs that mod (its chapter carries "time_limit" in seconds).
function timeLimitOf(p) { return p.time_limit_minutes === undefined ? TL_DEFAULT : p.time_limit_minutes; }
function fillTimeLimit() {
  const p = S.project;
  $('l-skeletons').checked = p.skeletons_go_on === true;
  fillNextChapter();
  $('l-things').checked = p.pick_up_things === true;
  $('l-timelimit').checked = !!p.custom_time_limit;
  $('l-timelimit-min').value = timeLimitOf(p);
  $('l-timelimit-min').disabled = !p.custom_time_limit;
}
$('l-timelimit').onchange = (e) => {
  const p = S.project;
  if (!p) return;
  snapshot();
  if (e.target.checked) {
    p.custom_time_limit = true;
    if (p.time_limit_minutes === undefined) p.time_limit_minutes = TL_DEFAULT;
    status(`Custom time limit on: ${timeLimitOf(p)}:00` + (timeLimitOf(p) === TL_DEFAULT ? ` (the game's own: set other minutes${elefNeed('; the level needs the Enhanced Level Editor Features game mod for it only then')})`
      : elefNeed('. The level now needs the Enhanced Level Editor Features game mod (Mod Loader > Game mods)')));
  } else {
    delete p.custom_time_limit;
    status("Custom time limit off: the stage has the game's own 30:00");
  }
  fillTimeLimit();
};
// Players can pick up things (hodlib/things.py). OpenHoD only.
const thingsRun = () => !!(S.index && S.index.target && S.index.target.things);
$('l-things').onchange = (e) => {
  const p = S.project;
  if (!p) return;
  snapshot();
  if (e.target.checked) p.pick_up_things = true; else delete p.pick_up_things;
  status(!e.target.checked ? 'Players can\'t pick up things' : 'Players can pick up things: RT beside one, RT again throws it' + (thingsRun() ? '' : `. ${targetGame()} can't do that: the level needs a newer OpenHoD`));
};
// Skeletons fight on (hodlib/skeletons.py): the stage goes on when every player is a skeleton. OpenHoD only.
const skeletonsRun = () => !!(S.index && S.index.target && S.index.target.skeletons);
$('l-skeletons').onchange = (e) => {
  const p = S.project;
  if (!p) return;
  snapshot();
  if (e.target.checked) p.skeletons_go_on = true; else delete p.skeletons_go_on;
  status(!e.target.checked ? 'Skeletons fight on is off: the stage ends when every player is dead or a skeleton'
    : 'The stage goes on when every player is a skeleton' + (skeletonsRun() ? '' : `. ${targetGame()} can't do that: the level needs a newer OpenHoD`));
};
// Next chapter (hodlib/nextchapter.py): the chapter that starts once this level is cleared, by its UUID; the name is for people. OpenHoD only.
function nextChapterOf(p) {
  const v = (p || {}).next_chapter, u = v && typeof v === 'object' && typeof v.uuid === 'string' ? v.uuid.toLowerCase() : '';
  return /^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/.test(u) && /[1-9a-f]/.test(u) ? { uuid: u, name: typeof v.name === 'string' ? v.name.slice(0, 80) : '' } : null;
}
// A level becomes one of its own (a copy): a new uuid, and "This level again" stays this level, also in the undo steps.
function newLevelUuid(p) {
  const old = (p.uuid || '').toLowerCase();
  p.uuid = uuidV4();
  const move = (q) => { const n = nextChapterOf(q); if (!old || !n || n.uuid !== old) return false; q.next_chapter = { uuid: p.uuid, name: n.name }; return true; };
  move(p);
  if (S.project !== p) return;
  for (const s of new Set([...S.undo, ...S.redo, S.histLast])) {
    if (!s || !s.settings) continue;
    const q = JSON.parse(s.settings);
    if (move(q)) s.settings = JSON.stringify(q);
  }
}
const nextChapterRuns = () => !!(S.index && S.index.target && S.index.target.next_chapter);
function drawNextChapters() {
  const p = S.project, now = nextChapterOf(p), list = S.nextChapters || [], groups = new Map();
  const mine = (p.uuid || '').toLowerCase();
  for (const c of list) if (c.uuid !== mine) groups.set(c.group, (groups.get(c.group) || []).concat(c));
  const opt = (u, title) => `<option value="${esc(u)}">${esc(title)}</option>`;
  let html = opt('', 'None (back to the menus)') + (mine ? opt(mine, 'This level again') : '');
  for (const [g, cs] of groups) html += `<optgroup label="${esc(g)}">${cs.map((c) => opt(c.uuid, c.title)).join('')}</optgroup>`;
  if (now && now.uuid !== mine && !list.some((c) => c.uuid === now.uuid)) html += opt(now.uuid, (now.name || now.uuid) + (S.nextChapters ? ' (not on this PC)' : ''));
  $('l-next').innerHTML = html;
  $('l-next').value = now ? now.uuid : '';
}
function fillNextChapter() {
  drawNextChapters();
  api('/api/next_chapters').then((r) => { S.nextChapters = r.chapters; if (S.project) drawNextChapters(); }).catch(() => {});   // (the list as it was)
}
$('l-next').onchange = (e) => {
  const p = S.project;
  if (!p) return;
  snapshot();
  const u = e.target.value, c = (S.nextChapters || []).find((x) => x.uuid === u), old = nextChapterOf(p);
  const name = c ? c.title : old && old.uuid === u ? old.name : p.name || '';
  if (u) p.next_chapter = { uuid: u, name }; else delete p.next_chapter;
  status(!u ? 'No next chapter: the menus open after this level'
    : `${name} starts when this level is cleared` + (nextChapterRuns() ? '' : `. ${targetGame()} can't do that: the menus open there. A newer OpenHoD does it`));
};
$('l-timelimit-min').onchange = (e) => {
  const p = S.project;
  if (!p) return;
  const v = +e.target.value;
  if (!(Number.isInteger(v) && v >= TL_MIN && v <= TL_MAX)) {
    status(`The time limit is a whole number of minutes from ${TL_MIN} to ${TL_MAX}`, true);
    fillTimeLimit(); return;
  }
  snapshot();
  p.time_limit_minutes = v;
  status(`Time limit: ${v}:00` + (v < TL_SHORT ? " (short: the game's own stages give 30 minutes)" : ''));
};
// Level script (docs/research/OPENHOD_LEVEL_SCRIPTS.md, hodlib/levelscript.py): Lua text OpenHoD runs while a stage of
// this level's chapter plays. "level_script" in the project, at most LS_MAX bytes; absent or blank means none.
const LS_MAX = 1 << 20;
function levelScriptOf(p) { return typeof p.level_script === 'string' ? p.level_script : ''; }
// (the level's script names a custom enemy by its uuid: --@spawn, hod.spawn_enemy)
function scriptUuid(p, before, after) {
  const t = levelScriptOf(p);
  if (t.toLowerCase().includes(before)) p.level_script = t.replace(new RegExp(before, 'gi'), after);
}
// Whether a script clears the stage (hod.clear_stage, called or handed on; not in a comment)
function scriptClears(t) {
  const code = t.replace(/(["'])(?:\\[\s\S]|(?!\1)[^\\\n])*\1|--\[(=*)\[[\s\S]*?\]\2\]|--[^\n]*|\[(=*)\[[\s\S]*?\]\3\]/g, (m) => (m.startsWith('--') || m[0] === '[' ? ' ' : m));
  return /\bhod\s*(?:\.\s*clear_stage\b|\[\s*(["'])clear_stage\1\s*\])/.test(code);
}
function scriptBytes(t) { return new TextEncoder().encode(t).length; }
function fillLevelScript() {
  const p = S.project;
  if (!p) return;
  const t = levelScriptOf(p), n = t.trim() ? t.split('\n').length : 0;
  $('l-script-info').textContent = n ? `${n} line${n === 1 ? '' : 's'}` : 'none';
  $('l-script-clear').disabled = !n;
}
function setLevelScript(text, what) {
  const p = S.project;
  if (!p) return false;
  if (text.includes('\0')) { status('The level script can not hold a NUL character', true); return false; }
  if (scriptBytes(text) > LS_MAX) { status(`The level script is over ${LS_MAX >> 10} KB`, true); return false; }
  if (text === levelScriptOf(p) || (!text.trim() && !levelScriptOf(p))) return true;
  snapshot();
  if (text.trim()) p.level_script = text; else delete p.level_script;
  fillLevelScript();
  status(text.trim() ? `Level script ${what}: ${$('l-script-info').textContent}` : 'Level script removed');
  return true;
}
$('l-script-edit').onclick = () => {
  if (!S.project) return;
  $('l-script-text').value = levelScriptOf(S.project);
  $('l-script-size').textContent = '';
  $('dlg-script').showModal();
  lsEditor();
};
// (the code editor, luaedit.js: made at the first opening; its words, examples and problems come from the server)
const LS = { ed: null, words: null, tok: 0, wait: 0 };
async function lsEditor() {
  if (!LS.ed) LS.ed = LuaEdit($('l-script-text'), { kind: 'level' });
  LS.ed.refresh();
  lsSpawnFill();
  lsCheck();
  if (!LS.words) {
    try { LS.words = await api('/api/enemylib/script_words', { method: 'POST', body: JSON.stringify({ kind: 'level' }) }); } catch (err) { return; }
    LS.ed.words(LS.words);
    $('l-script-example').innerHTML = '<option value="">Start from an example…</option>' + LS.words.examples.map((x) => `<option value="${esc(x.id)}" title="${esc(x.what)}">${esc(x.name)}</option>`).join('');
  }
}
$('l-script-example').onchange = () => {
  const x = LS.words.examples.find((e) => e.id === $('l-script-example').value), t = $('l-script-text');
  $('l-script-example').value = '';
  if (!x || (t.value.trim() && !confirm(`Start from "${x.name}"? This replaces the script in this window.`))) return;
  t.value = x.lua;
  LS.ed.refresh();
  t.dispatchEvent(new Event('input', { bubbles: true }));
};
async function lsCheck() {   // (what is wrong is said, never refused: the script is saved as it is)
  const lua = $('l-script-text').value, tok = ++LS.tok;
  let r;
  try { r = await api('/api/enemylib/level_script', { method: 'POST', body: JSON.stringify({ lua }) }); } catch (err) { return; }
  if (tok !== LS.tok) return;
  r.problems = r.problems.concat(lsSpawnProblems(lua), lsObjectProblems(lua)).sort((a, b) => a.line - b.line);
  LS.ed.problems(r.problems);
  $('l-script-list').innerHTML = r.problems.map((p) => `<li class="${p.level}" data-line="${p.line}"><b>${p.level === 'error' ? 'Mistake' : 'Look at this'}, line ${p.line}</b>${esc(p.text)}</li>`).join('') ||
    (lua.trim() ? '<li class="good"><b>All right</b>Nothing wrong with how it is written.</li>' : '');
}
$('l-script-list').addEventListener('click', (e) => { const l = e.target.closest('li[data-line]'); if (l) LS.ed.go(+l.dataset.line); });
$('l-script-text').oninput = () => {
  const b = scriptBytes($('l-script-text').value);
  $('l-script-size').textContent = b > LS_MAX ? `${(b / 1024) | 0} KB: over the ${LS_MAX >> 10} KB limit` : '';
  clearTimeout(LS.wait);
  if (LS.ed) { lsSpawnList(); LS.wait = setTimeout(lsCheck, 400); }
};
// ---- the enemies the script calls in: its `--@spawn <record name or uuid>` lines (hodlib/levelscript.py), as a list to pick from
const LS_SPAWN = /^[ \t]*--@spawn[ \t]+(\S+)[ \t]*$/;
// (never made while the stage runs, a copy of one neither: the game's own list, fork src/hod/spawn/spawn.cpp IsBossName)
const LS_NOT = new Set(['fafni', 'puppet', 'last', 'brau', 'death', 'asyu', 'x1dr00', 'honeb', 'DLL_FCmedusa']);
// (the game's own enemies: those the stages place, and those only their spawners make, as the Zombie)
const lsGame = () => [...new Set(((S.index.enemies || []).concat(S.index.spawners || [])).map((e) => e.name))];
const lsCanSpawn = (name) => !isBossName(name) && !LS_NOT.has(baseOf(name));
function lsKinds(lua) { return [...new Set(lua.split('\n').map((l) => (LS_SPAWN.exec(l.replace(/\r$/, '')) || [])[1]).filter(Boolean))]; }
// What a script calls an enemy -> its name in the palette ("@id" for the level's own), or '' when the editor knows none
function lsNameOf(kind) {
  const u = uuidOf(kind);
  if (u) { const c = ceList().find((x) => ceUuid(S.project.uuid, x) === u); return c ? '@' + c.id : ''; }
  return lsGame().includes(kind) ? kind : '';
}
const lsShown = (kind) => { const n = lsNameOf(kind); return n ? enemyName(n) || n : kind; };
function lsSpawnFill() {
  const by = (l) => l.sort((a, b) => a[1].localeCompare(b[1], undefined, { sensitivity: 'base' }));
  const own = by(ceList().filter((c) => lsCanSpawn('@' + c.id)).map((c) => ['@' + c.id, c.name]));
  const game = lsGame().filter(lsCanSpawn).map((n) => [n, enemyName(n) || n]);
  const mods = by(modEntries().filter((m) => m.modenemy.installed && !m.modenemy.boss && !ceList().some((c) => c.base === m.name)).map((m) => [m.name, `${enemyName(m.name)} (${ceModTitle(m.name)})`]));
  const group = (label, l) => (l.length ? `<optgroup label="${label}">${l.map(([v, t]) => `<option value="${esc(v)}">${esc(t)}</option>`).join('')}</optgroup>` : '');
  $('l-script-objects').innerHTML = [...scriptObjects(S.project)].map(([v, l]) => `<button type="button" class="chip" data-name="${esc(v)}" title="${esc(l.join(', '))}: ${esc(l.map((b) => SCRIPT_WORKS[b] || 'a script can do nothing with it').join(' '))}">${esc(v)}</button>`).join('') ||
    '<span class="muted">none has a name yet</span>';
  $('l-script-spawn-add').innerHTML = '<option value="">Add an enemy…</option>' + group("This level's own", own) + group("The game's", by(game.filter((e) => !e[0].startsWith('DLL_')))) +
    group('Downloaded content', by(game.filter((e) => e[0].startsWith('DLL_')))) + group('From game mods', mods);
  lsSpawnList();
}
function lsSpawnList() {
  const kinds = lsKinds($('l-script-text').value);
  $('l-script-spawn').innerHTML = kinds.map((k) => `<span class="chip" data-kind="${esc(k)}"><button type="button" data-act="call" class="ghost" title="Write the line that makes one, under the cursor">${esc(lsShown(k))}</button>` +
    `<button type="button" data-act="drop" class="ghost" title="Take it off the list" aria-label="Take ${esc(lsShown(k))} off the list">×</button></span>`).join('') || '<span class="muted">none</span>';
}
function lsSpawnAdd(name) {
  if (ceIsMod(name)) { const c = modCustom(ceBaseInfo(name)); if (!c) return; name = '@' + c.id; renderCatalog(); }
  const c = customOf(name), kind = c ? ceUuid(S.project.uuid, c) : name, ls = $('l-script-text').value.split('\n');
  if (lsKinds(ls.join('\n')).some((k) => k.toLowerCase() === kind.toLowerCase())) return;
  let at = ls.length - 1 - [...ls].reverse().findIndex((l) => LS_SPAWN.test(l));   // (under the last such line, else under the notes at the top)
  if (at >= ls.length) for (at = -1; at + 1 < ls.length && /^\s*--/.test(ls[at + 1]); ) at++;
  ls.splice(at + 1, 0, `--@spawn ${kind}`);
  LS.ed.setText(ls.join('\n'));
}
$('l-script-spawn-add').onchange = () => {
  const v = $('l-script-spawn-add').value;
  $('l-script-spawn-add').value = '';
  if (v) { lsSpawnAdd(v); lsSpawnFill(); }
};
$('l-script-spawn').onclick = (e) => {
  const b = e.target.closest('button[data-act]');
  if (!b) return;
  const k = b.closest('[data-kind]').dataset.kind;
  if (b.dataset.act === 'drop') { LS.ed.setText($('l-script-text').value.split('\n').filter((l) => (LS_SPAWN.exec(l) || [])[1] !== k).join('\n')); return; }
  const s = ((S.project.normal || {}).players || [])[0], x = s ? xPx(s[0]) + 96 : 800, y = s ? Y(s[1]) : 400;   // (beside the first player start)
  LS.ed.insertLine(`hod.spawn_enemy("${k}", ${x}, ${y})   -- ${lsShown(k).replace(/[^\x20-\x7e]/g, '?')} at x, y`);
};
$('l-script-objects').onclick = (e) => {
  const b = e.target.closest('button[data-name]');
  if (!b) return;
  const v = b.dataset.name, l = scriptObjects(S.project).get(v) || [], q = JSON.stringify(v);
  LS.ed.insertLine(l.length && l.every((x) => SCRIPT_READS.has(x)) ? `hod.on("switched", function(name, on)\n  if name == ${q} and on then\n    \n  end\nend)` : `hod.switch(${q}, true)`);
};
// The names of objects the script uses against the level's
function lsObjectProblems(lua) {
  const out = [], have = scriptObjects(S.project);
  lua.split('\n').forEach((l, i) => {
    if (/^\s*--/.test(l)) return;
    const say = (text) => out.push({ line: i + 1, level: 'warning', text });
    for (const m of l.matchAll(/\bhod\.(switch(?:ed)?)\s*\(\s*(["'])((?:(?!\2)[^\\\n])*)\2\s*(,\s*(?:true|false))?/g)) {
      const l2 = have.get(m[3]);
      if (!l2) say(`no object of this level is called "${m[3]}": give one that Name for the script in its settings`);
      else if (m[1] === 'switch' && !l2.some((b) => SCRIPT_WORKS[b] && !SCRIPT_READS.has(b))) say(`"${m[3]}" (${l2.join(', ')}) can't be worked by a script, only read`);
      else if (m[1] === 'switch' && /false/.test(m[4] || '') && l2.every((b) => b === 'eraseWall' || b.startsWith('ceiling'))) say(`"${m[3]}" (${l2.join(', ')}) can't be taken back: only true does something`);
    }
    const t = (S.index && S.index.target) || {};
    if (/\bhod\.switch(ed)?\b/.test(l) && !t.stage_orders) say(`${targetGame()} can't work doors, switches and lifts from a script: a newer OpenHoD does`);
    if (/\bend_survival\b/.test(l) && !t.survival_end) say(`${targetGame()} can't end a Survival round from a script: a newer OpenHoD does`);
    if (/\b(copy|clear|restore)_blocks\b/.test(l) && !t.stage_blocks) say(`${targetGame()} can't change blocks: a newer OpenHoD does`);
    if (/\bnext_chapter\b/.test(l) && !t.next_chapter) say(`${targetGame()} can't lead into another chapter: a newer OpenHoD does`);
    if (/\bskeletons_go_on\b/.test(l) && !t.skeletons) say(`${targetGame()} can't let the stage go on with skeletons: a newer OpenHoD does`);
  });
  return out;
}
// What the script asks for and the stage can't make: a name nothing has, a boss, one neither placed nor listed
function lsSpawnProblems(lua) {
  const out = [], kinds = new Set(lsKinds(lua).map((k) => k.toLowerCase())), placed = new Set();
  for (const m of placeModes(S.project)) for (const key of ['enemies', 'spawners']) for (const e of (S.project[m] || {})[key] || []) placed.add(e.name);
  lua.split('\n').forEach((l, i) => {
    const line = LS_SPAWN.exec(l.replace(/\r$/, '')), call = !/^\s*--/.test(l) && /\bhod\.spawn_enemy\s*\(\s*(["'])([^"']+)\1/.exec(l), k = line ? line[1] : call ? call[2] : '';
    if (!k || /\.[x\d]+$/.test(k)) return;   // (a copy's name in the game: not the editor's to know)
    const say = (text) => out.push({ line: i + 1, level: 'warning', text }), n = lsNameOf(k);
    if (!n && uuidOf(k)) say('the editor knows no enemy with this UUID: it comes only when a mod of the player has it');
    else if (!n) say(`the editor knows no enemy "${k}": pick one in the list above`);
    else if (!lsCanSpawn(n)) say(`${enemyName(n) || n} can't be called in while the stage runs: the game makes it only when the stage starts`);
    else if (call && !kinds.has(k.toLowerCase()) && !placed.has(n)) say(`${enemyName(n) || n} is neither placed in the level nor in the list above, so it won't come: add it there`);
  });
  return out;
}
$('l-script-apply').onclick = () => { if (setLevelScript($('l-script-text').value, 'saved')) $('dlg-script').close(); };
$('l-script-load').onclick = () => $('l-script-file').click();
$('l-script-file').onchange = async (e) => {
  const f = e.target.files[0];
  e.target.value = '';
  if (!f) return;
  if (f.size > LS_MAX) { status(`${f.name} is over ${LS_MAX >> 10} KB`, true); return; }
  try { setLevelScript(await f.text(), `loaded from ${f.name}`); } catch (err) { status(`Could not read ${f.name}`, true); }
};
$('l-script-clear').onclick = () => { setLevelScript('', ''); };
// ---------------------------------------------------------------- boss rooms
// Rooms that seal their doors (docs/research/OPENHOD_MODDING_GAPS.md §4a, tools/hodlib/bossrooms.py; OpenHoD only).
// project.boss_rooms: [{room, end, camera, bar, label?, diff?, survival_camera?, doors: [{x, y, name}], bind: [{x, y, name}]}]; x, y are
// the placement's record words. Boss and Must be beaten enemies in the room are bound by the game itself.
const BR_DOORS = new Set(['bossDoor', 'shutterV', 'shutterH']), BR_LABEL = 63;
function brInt(v) { return Number.isInteger(v); }
function brLabel(t) {
  let s = typeof t === 'string' ? t.replace(/[\x00-\x1f\x7f]/g, '').trim() : '';
  while (new TextEncoder().encode(s).length > BR_LABEL) s = Array.from(s).slice(0, -1).join('');
  return s.trim();
}
function brMarks(v, door) {
  const out = [], seen = new Set();
  for (const m of Array.isArray(v) ? v : []) {
    if (!m || !brInt(m.x) || !brInt(m.y) || typeof m.name !== 'string') continue;
    const name = door ? m.name.replace(/^\++/, '') : m.name[0] === '@' ? '*' : m.name;
    if (door ? !BR_DOORS.has(name) : !/^[\x21-\x7e]{1,16}$/.test(name)) continue;
    if (m.x < -32768 || m.x > (door ? 0x1FFFF : 0x3FFFF) || m.y < -32768 || m.y > (door ? 0x1FFFF : 0x7FFFF)) continue;   // (the words' ends: hodlib/stage.py)
    const x = markWord(m.x), y = markWord(m.y), k = `${x},${y},${name}`;
    if (!seen.has(k)) { seen.add(k); out.push({ x, y, name }); }
  }
  return out;
}
function cleanBossRooms(v) {
  const out = [], taken = new Map();
  for (const e of Array.isArray(v) ? v : []) {
    if (!e || typeof e !== 'object') continue;
    const room = e.room, end = e.end === undefined ? 'clear' : e.end, diff = e.diff || '';
    if (!brInt(room) || room < 1 || room > 65535 || !['clear', 'none', 'chest'].includes(end) || !['', 'n', 'h'].includes(diff)) continue;
    const have = taken.get(room) || new Set();
    if ((!diff && have.size) || have.has('') || have.has(diff)) continue;
    have.add(diff); taken.set(room, have);
    const item = { room, end, camera: e.camera !== false, bar: e.bar !== false, doors: brMarks(e.doors, true), bind: brMarks(e.bind, false) };
    const label = brLabel(e.label);
    if (label) item.label = label;
    if (diff) item.diff = diff;
    if (e.survival_camera === true) item.survival_camera = true;
    out.push(item);
  }
  return out;
}
function bossRoomsOf(p) { return Array.isArray(p && p.boss_rooms) ? p.boss_rooms : []; }
function brSet(list) { if (list.length) S.project.boss_rooms = list; else delete S.project.boss_rooms; }
function brRoomAt(px, py) {
  const p = S.project, cx = Math.floor(px / CELL), cy = Math.floor(py / CELL);
  return inBounds(cx, cy) ? p.hit[cy * p.width + cx] >> 8 : 0;
}
// the room's door placements (both layers; a linked "+" door counts) and its enemies, in this room
function brDoorsIn(p, room) {
  const out = [], seen = new Set();
  for (const m of placeModes(p)) for (const g of p[m].gimmicks || []) {
    const name = String(g.name || '').replace(/^\++/, '');
    if (!BR_DOORS.has(name)) continue;
    const x = markWord(g.x), y = markWord(g.y), k = `${x},${y},${name}`;
    if (!seen.has(k)) { seen.add(k); out.push({ x, y, name, room: brRoomAt(GY(g.x), GY(g.y)) }); }
  }
  return out.sort((a, b) => (a.room !== room) - (b.room !== room));
}
function brEnemiesIn(p, room) {
  const out = [], seen = new Set();
  for (const m of placeModes(p)) for (const e of p[m].enemies || []) {
    if (brRoomAt(xPx(e.x), Y(e.y) - 8) !== room) continue;
    const name = String(e.name || '')[0] === '@' ? '*' : String(e.name || '');
    const x = markWord(e.x), y = markWord(e.y), k = `${x},${y},${name}`;
    if (!seen.has(k)) { seen.add(k); out.push({ x, y, name, own: e.boss === true || e.boss_need === true, raw: e.name }); }
  }
  return out;
}
function brHasMark(list, m) { return list.some((v) => v.x === m.x && v.y === m.y && v.name === m.name); }
function brWhere(m, door) { return `${m.name} at ${door ? GY(m.x) : xPx(m.x)}, ${door ? GY(m.y) : Y(m.y)}`; }
function brWarnings(p, e) {
  const out = [], cells = p.hit.some((v) => (v >> 8) === e.room);
  if (!cells) return [`room ${e.room} has no cells in this level`];
  const doors = brDoorsIn(p, e.room);
  for (const d of e.doors) {
    const at = doors.find((v) => v.x === d.x && v.y === d.y && v.name === d.name);
    if (!at) out.push(`its door ${brWhere(d, true)} is no longer placed`);
    else if (at.room !== e.room) out.push(`its door ${brWhere(d, true)} is not in room ${e.room}`);
  }
  const foes = brEnemiesIn(p, e.room);
  for (const b of e.bind) if (!brHasMark(foes, b)) out.push(`its enemy ${brWhere(b)} is not in room ${e.room} (or no longer placed)`);
  if (!e.bind.some((b) => brHasMark(foes, b)) && !foes.some((f) => f.own)) out.push('nothing to fight: the room never seals');
  return out;
}
function fillBossRooms() {
  const p = S.project;
  if (!p) return;
  const n = bossRoomsOf(p).length;
  $('l-brooms-info').textContent = n ? `${n} room${n === 1 ? '' : 's'}` : 'none';
}
function brChanged() { fillBossRooms(); renderBossRooms(); draw(); }
function brEdit(i, fn) {
  const list = bossRoomsOf(S.project).map((e) => Object.assign({}, e));
  if (!list[i]) return;
  snapshot();
  fn(list[i]);
  brSet(cleanBossRooms(list));
  brChanged();
}
function renderBossRooms() {
  const p = S.project, box = $('br-list');
  if (!p || !$('dlg-brooms').open) return;
  const h = (tag, attrs = {}, text) => { const el = document.createElement(tag); for (const [k, v] of Object.entries(attrs)) el[k] = v; if (text !== undefined) el.textContent = text; return el; };
  box.textContent = '';
  bossRoomsOf(p).forEach((e, i) => {
    const card = h('fieldset', { className: 'br-card' }); card.dataset.i = i;
    card.append(h('legend', {}, `Room ${e.room}`));
    const row = h('div', { className: 'pair' }); row.style.flexWrap = 'wrap';
    const pick = h('button', { type: 'button', className: 'ghost br-pick' }, 'Pick cell…');
    pick.onclick = () => brStartPick(i);
    const end = h('select', { className: 'br-end', title: 'What happens when the room\'s enemies are beaten' });
    for (const [v, t] of [['clear', 'Clear the stage'], ['chest', 'Boss chest'], ['none', 'Nothing']]) end.append(new Option(t, v));
    end.value = e.end;
    end.onchange = () => brEdit(i, (x) => { x.end = end.value; });
    const diff = h('select', { className: 'br-diff', title: 'Which difficulty the room is for' });
    for (const [v, t] of [['', 'Normal and Hard'], ['n', 'Normal only'], ['h', 'Hard only']]) diff.append(new Option(t, v));
    diff.value = e.diff || '';
    diff.onchange = () => {
      const other = bossRoomsOf(p).some((x, j) => j !== i && x.room === e.room && (!x.diff || !diff.value || x.diff === diff.value));
      if (other) { status(`Room ${e.room} already has a boss room for that difficulty`, true); diff.value = e.diff || ''; return; }
      brEdit(i, (x) => { if (diff.value) x.diff = diff.value; else delete x.diff; });
    };
    const check = (key, text, title) => {
      const l = h('label', { className: 'chk', title }), c = h('input', { type: 'checkbox', checked: e[key] !== false, className: `br-${key}` });
      c.onchange = () => brEdit(i, (x) => { x[key] = c.checked; });
      l.append(c, ` ${text}`);
      return l;
    };
    const hold = h('label', { className: 'chk', title: 'Survival has no boss fights. With this the camera stays on this room there while you are in it: for a level that is one screen' });
    const holds = h('input', { type: 'checkbox', checked: e.survival_camera === true, className: 'br-survival_camera' });
    holds.onchange = () => brEdit(i, (x) => { if (holds.checked) x.survival_camera = true; else delete x.survival_camera; });
    hold.append(holds, ' Hold the camera in Survival');
    const label = h('input', { type: 'text', value: e.label || '', placeholder: 'HP bar label (optional)', className: 'br-label', title: 'A text key or the words themselves, up to 63 bytes' });
    label.onchange = () => brEdit(i, (x) => { x.label = brLabel(label.value); });
    const del = h('button', { type: 'button', className: 'ghost br-del' }, 'Remove');
    del.onclick = () => { snapshot(); brSet(bossRoomsOf(p).filter((_, j) => j !== i)); brChanged(); };
    row.append(pick, end, diff, check('camera', 'Lock the camera', 'The camera stays on this room while the fight runs'), hold,
      check('bar', 'HP bar', 'Shows the bound enemies\' HP at the top of the screen'), label, del);
    card.append(row);
    const marks = (title, all, key, fixed) => {
      const wrap = h('div', { className: `br-${key}` });
      wrap.append(h('div', { className: 'muted small' }, title));
      for (const m of all) {
        const l = h('label', { className: 'chk' }), own = fixed && m.own;
        const c = h('input', { type: 'checkbox', checked: own || brHasMark(e[key], m), disabled: own });
        c.onchange = () => brEdit(i, (x) => {
          x[key] = x[key].filter((v) => !(v.x === m.x && v.y === m.y && v.name === m.name));
          if (c.checked) x[key].push({ x: m.x, y: m.y, name: m.name });
        });
        l.append(c, ` ${key === 'doors' ? `${m.name} at ${GY(m.x)}, ${GY(m.y)}${m.room === e.room ? '' : ` (in room ${m.room})`}` : `${enemyLabel(m.raw)} at ${xPx(m.x)}, ${Y(m.y)}${own ? ' (boss / must be beaten)' : ''}`}`);
        wrap.append(l);
      }
      if (!all.length) wrap.append(h('div', { className: 'muted small' }, key === 'doors' ? 'No bossDoor or shutter placed.' : 'No enemy placed in this room.'));
      return wrap;
    };
    const doors = brDoorsIn(p, e.room);
    for (const d of e.doors) if (!brHasMark(doors, d)) doors.push(Object.assign({ room: 0 }, d));   // (a door that moved away: can still be unticked)
    card.append(marks('Doors it shuts', doors, 'doors', false), marks('Enemies to beat', brEnemiesIn(p, e.room), 'bind', true));
    for (const w of brWarnings(p, e)) card.append(h('div', { className: 'br-warn small' }, `⚠ ${w}`));
    box.append(card);
  });
  if (!bossRoomsOf(p).length) box.append(h('p', { className: 'muted small' }, 'No boss rooms yet.'));
}
// Pick a cell on the map for entry i (i = the list's length: a new one); Escape cancels.
function brStartPick(i) {
  if (!S.project) return;
  S.brPick = i;
  $('dlg-brooms').close();
  if ($('dlg-level').open) $('dlg-level').close();
  view.style.cursor = 'crosshair';
  status('Boss rooms: click a cell in the room (Escape cancels)');
  draw();
}
function brEndPick() {
  S.brPick = null;
  view.style.cursor = '';
  openBossRooms();
  draw();
}
function brPickAt(pt) {
  const room = brRoomAt(pt.x, pt.y), i = S.brPick;
  if (!room) { status('That cell is outside every room: click a cell inside one', true); return true; }
  const list = bossRoomsOf(S.project);
  const old = list[i];
  // (a new entry for a room that has one for a single difficulty is for the other difficulty)
  const have = list.filter((e, j) => j !== i && e.room === room);
  const other = !old && have.length === 1 && have[0].diff ? (have[0].diff === 'n' ? 'h' : 'n') : '';
  const mine = old ? old.diff : other;
  if (have.some((e) => !e.diff || !mine || e.diff === mine)) {
    status(`Room ${room} is already a boss room`, true);
    return true;
  }
  if (!old && list.length >= CAPS.boss_rooms) { status(`A level has at most ${CAPS.boss_rooms} boss rooms on ${targetGame()}`, true); brEndPick(); return true; }
  snapshot();
  const next = list.slice();
  if (old) next[i] = Object.assign({}, old, { room, doors: [], bind: [] });
  else next.push({ room, ...(other ? { diff: other } : {}), end: 'clear', camera: true, bar: true, doors: brDoorsIn(S.project, room).filter((d) => d.room === room).map((d) => ({ x: d.x, y: d.y, name: d.name })), bind: [] });
  brSet(cleanBossRooms(next));
  fillBossRooms();
  brEndPick();
  status(`Boss room: room ${room}`);
  return true;
}
function openBossRooms() {
  if (!S.project) return;
  if (!$('dlg-brooms').open) $('dlg-brooms').showModal();
  renderBossRooms();
}
$('l-brooms-edit').onclick = openBossRooms;
$('br-add').onclick = () => brStartPick(bossRoomsOf(S.project).length);
// The room under the pointer while picking, and the rooms that are already boss rooms, tinted on the map.
function drawBossRooms(ctx, z) {
  if (S.brPick == null) return;
  const p = S.project, done = new Set(bossRoomsOf(p).map((e) => e.room));
  const over = hover && S.hoverOnMap !== false ? brRoomAt(hover.x, hover.y) : 0;
  for (let y = 0; y < p.height; y++) for (let x = 0; x < p.width; x++) {
    const r = p.hit[y * p.width + x] >> 8;
    if (!r || (r !== over && !done.has(r))) continue;
    ctx.fillStyle = r === over ? 'rgba(255,190,40,.35)' : 'rgba(80,190,255,.22)';
    ctx.fillRect(x * CELL, y * CELL, CELL, CELL);
  }
}
$('btn-make-hard').onclick = () => {
  const p = S.project;
  if (!p) return;
  const n = p.normal, str = strengthText(strengthOf(p.hard, 'hard'));
  if (!confirm(`Replace the Hard layer with a copy of Normal: ${n.enemies.length} enemies, ${n.spawners.length} spawners, ` +
               `${n.gimmicks.length} gimmicks and the player starts?\n\nHard keeps its own enemy strength (${str}). ` +
               'Afterwards, select an enemy to change it on Hard only (On Hard in its settings).\n\nCtrl+Z undoes it.')) return;
  snapshot();
  const keep = p.hard.player_floats || '';
  p.hard = clone(n);
  p.hard.player_floats = keep;
  if (S.mode === 'hard') { S.sel = null; S.multi = []; }
  S.linkFrom = null; S.slopeFrom = null;
  renderScript(); showProps(); updateCounts(); draw();
  if (S.compare) renderDiff();
  ceAfterChange();
  status(`Hard is now a copy of Normal; its enemy strength stays ${str}`);
};
// ---------------------------------------------------------------- the Survival layer
// Starts for a Survival layer: the given ones without their solo/co-op gates (flags 0, as the game's own), repeated
// until there are SURVIVAL_STARTS (several players may share a spot; the game's stage00_02 repeats its own).
function survivalStarts(players) {
  const out = (players || []).slice(0, SURVIVAL_STARTS).map((pp) => [pp[0], yGate(pp[1], 0)]);
  for (let i = 0; out.length && out.length < SURVIVAL_STARTS; i++) out.push(out[i].slice());
  return out;
}
// Make the Survival layer. from: 'layout' (a copy of this level's Normal and Hard placements, with 6 starts and no
// boss or boss chest) or an object {survival, survival_hard} (the game's own files). -> whether it was made.
function survivalMake(from) {
  const p = S.project;
  if (!p) return false;
  const had = !!p.survival;
  if (from === 'layout') {
    if (!confirm((had ? 'Replace the Survival layer with ' : 'Make a Survival layer from ') + 'a copy of this level\'s Normal and Hard placements?\n\n' +
                 `Survival is the game's battle mode: up to ${SURVIVAL_STARTS} players fight on this map until the timer runs out or one is left. ` +
                 `The copy gets ${SURVIVAL_STARTS} player starts (from the level's own) and leaves out bosses and boss chests (opening one would end the stage). ` +
                 'Add survivalItem gimmicks for the pickups.\n\nOnce the chapter is installed, you can choose it in the game\'s Survival mode: in Host Lobby, or in Preparations. (On an older OpenHoD, the game mod Survival arena plays it in place of the game\'s own stage.) Ctrl+Z undoes it.')) return false;
  } else if (had && !confirm('Replace the Survival layer with the game\'s own Survival placements? Ctrl+Z undoes it.')) return false;
  snapshot();
  if (from === 'layout') {
    for (const [m, src] of [['survival', p.normal], ['survival_hard', p.hard || p.normal]]) {
      const q = clone(src);
      q.players = survivalStarts(q.players);
      q.enemies = q.enemies.filter((e) => !isBossName(e.name));
      q.gimmicks = q.gimmicks.filter((g) => !(baseName(fullName(g)) === 'treasureBox' && (hexWords(g.params || '')[0] | 0) === 4));
      p[m] = q;
    }
  } else {
    p.survival = from.survival; p.survival_hard = from.survival_hard;
  }
  S.sel = null; S.multi = []; S.linkFrom = null; S.slopeFrom = null;
  renderScript(); showProps(); updateCounts(); fillSurvival(); draw();
  if (S.compare) renderDiff();
  ceAfterChange();
  status(from === 'layout' ? `Survival layer made from the level's placements, with ${SURVIVAL_STARTS} player starts: pick Survival next to Normal/Hard to edit it`
    : 'Survival layer: the game\'s own Survival placements (Chapter 1\'s map)');
  return true;
}
async function survivalOfficial() {
  const p = S.project;
  if (!p) return;
  const [w, h] = OFFICIAL_SURVIVAL_SIZE;
  if ((p.width !== w || p.height !== h) && !confirm(`The game's own Survival placements are made for Chapter 1's map (${w}×${h} cells), and this level is ` +
      `${p.width}×${p.height}: its doors, lifts, items and starts may land in walls or outside the level. Use them anyway?`)) return;
  let r;
  try { r = await (await fetch('/api/survival/official')).json(); } catch (e) { r = { error: String(e) }; }
  if (!r || r.error || !r.survival) { status(r && r.error ? r.error : 'The game\'s Survival placements could not be read', true); return; }
  const dropped = sanitizeProject(Object.assign({ normal: { players: [], enemies: [], spawners: [], gimmicks: [] } }, r));   // (checked as a level's)
  if (survivalMake(r) && dropped) status(`Survival layer from the game's own files; ${dropped} object(s) with damaged data were left out`, true);
}
function survivalRemove() {
  const p = S.project;
  if (!p || !p.survival || !confirm('Remove the Survival layer (both Survival and Survival (Hard))? The level can then no longer be chosen in Survival. Ctrl+Z undoes it.')) return;
  snapshot();
  setSurvival(p, null);
  S.sel = null; S.multi = []; S.linkFrom = null;
  renderScript(); showProps(); updateCounts(); draw();
  if (S.compare) renderDiff();
  ceAfterChange();
  status('Survival layer removed');
}
// The Level settings row: what the layer holds, and its buttons.
function fillSurvival() {
  const p = S.project, note = $('l-surv-note');
  if (!note || !p) return;
  const on = !!p.survival;
  $('l-surv-remove').disabled = !on;
  $('l-surv-layout').textContent = on ? 'Copy the layout again…' : 'From the level\'s layout…';
  if (!on) { note.textContent = 'none: Survival plays the game\'s own stage'; return; }
  const items = (q) => q.gimmicks.filter((g) => baseName(fullName(g)) === 'survivalItem').length;
  note.textContent = SURVIVAL_MODES.map((m) => `${modeWord(m)}: ${p[m].players.length} starts, ${items(p[m])} survivalItem`).join(' · ');
}
// The level check's notes on the Survival layer (survivalarena.layer_problems says the same).
function survivalNotes(p) {
  const out = [];
  for (const m of SURVIVAL_MODES) {
    const q = p[m];
    if (!q) continue;
    if (q.players.length < SURVIVAL_STARTS) {
      out.push({ sev: 'warn', msg: `${modeWord(m)} has ${q.players.length} player start${q.players.length === 1 ? '' : 's'}: a Survival lobby holds ${SURVIVAL_STARTS} players, ` +
                 `so place ${SURVIVAL_STARTS} (they may share spots)`, at: { mode: m } });
    }
    q.enemies.forEach((e, i) => {
      if (e.boss === true || e.boss_tag || e.boss_need) out.push({ sev: 'warn', msg: hostWords(`${modeWord(m)}: ${enemyLabel(e.name)} has Stage boss, Target tag or Must be beaten: in Survival these do nothing (the HoD proxy keeps the boss rules off there)`),
                                                                 at: { x: xPx(e.x), y: Y(e.y), mode: m, sel: { kind: 'enemy', i } } });
      if (isBossName(e.name)) out.push({ sev: 'warn', msg: `${modeWord(m)} places a boss (${enemyLabel(e.name)}): Survival ends on its timer or when one player is left, and a beaten boss can end the stage`,
                                         at: { x: xPx(e.x), y: Y(e.y), mode: m, sel: { kind: 'enemy', i } } });
    });
    q.gimmicks.forEach((g, i) => {
      if (baseName(fullName(g)) === 'treasureBox' && (hexWords(g.params || '')[0] | 0) === 4) {
        out.push({ sev: 'warn', msg: `${modeWord(m)} has a boss chest (a treasureBox of style 4): opening it clears the stage, which ends Survival`,
                   at: { x: GY(g.x), y: GY(g.y), mode: m, sel: { kind: 'gimmick', i } } });
      }
    });
  }
  return out;
}
$('l-surv-layout').onclick = () => survivalMake('layout');
$('l-surv-official').onclick = () => survivalOfficial();
$('l-surv-remove').onclick = () => survivalRemove();
// ---------------------------------------------------------------- the same enemy on the other difficulty
// Each difficulty has its own enemies; one at the same place (and the same type, when there are several) on the other
// difficulty is taken as this enemy's counterpart. The inspector's On Hard / On Normal row changes its type there,
// adds it there or takes it out there.
const otherMode = () => pairMode(S.mode);
function counterpartOf(o) {
  const same = (e) => xPx(e.x) === xPx(o.x) && Y(e.y) === Y(o.y);
  const list = (S.project[otherMode()] || {}).enemies || [], here = place().enemies.filter(same);
  const at = list.map((e, i) => [e, i]).filter(([e]) => same(e));
  // the same type first; else one whose type has no partner here (enemies stacked on one spot, such as Chapter 11's
  // riding Fleamen, keep their own partners: a swapped one is the only type left unmatched)
  const hit = at.find(([e]) => e.name === o.name) || at.find(([e]) => !here.some((h) => h.name === e.name));
  return hit ? hit[1] : -1;
}
// Snap to ceiling (hanging enemies, CATACOMBS_PORT.md L8): the enemy's spot moves up (or down, inside a ceiling) to the
// underside of the first cell above it that is solid from below (a ceiling bit, or an Extended collision block); its
// counterpart on the other difficulty (same place) moves along. null: no ceiling above.
function ceilingAbove(px, py) {
  const p = S.project, cx = Math.floor(px / CELL);
  if (cx < 0 || cx >= p.width) return null;
  for (let cy = Math.min(p.height - 1, Math.floor((py - 1) / CELL)); cy >= 0; cy--) {
    const c = shapeCheckCode(p, p.hit[cy * p.width + cx], cy * p.width + cx), box = COLL_BOX[c];   // (a custom shape as the block it is most like)
    if (SLOPE[c] && !SLOPE[c].ceil) continue;   // (a floor slope is no ceiling)
    if ((c & 0x02) || EXT_CODES_SET.has(c)) return cy * CELL + (box && box.part ? box.y1 : CELL);
  }
  return null;
}
const EXT_CODES_SET = new Set([0x11, 0x12, 0x13, 0x14, 0x15, 0x16]);
function snapToCeiling() {
  const o = S.sel && S.sel.kind === 'enemy' && getObj(S.sel);
  if (!o) return;
  if (S.locked.has('enemies')) { status('That layer is locked', true); return; }
  const x = xPx(o.x), y = Y(o.y), to = ceilingAbove(x, y);
  if (to === null) { status('No ceiling above this enemy (up to the top of the level)', true); return; }
  const i = counterpartOf(o), other = i >= 0 ? S.project[otherMode()].enemies[i] : null;
  if (to === y) { status(`Already right under the ceiling (y ${y})`); return; }
  snapshot();
  o.y = yWord(to, o.y);
  if (other) other.y = yWord(to, other.y);
  status(`Moved to the ceiling's underside: y ${y} → ${to}` + (other ? ` (on ${modeWord(otherMode())} too)` : ''));
  showProps(); draw();
  if (S.compare) renderDiff();
}
$('p-snap-ceil').onclick = snapToCeiling;
function showOther(o, k) {
  const on = k === 'enemy';
  $('p-snap').classList.toggle('hidden', !on); $('p-snap-label').classList.toggle('hidden', !on);
  $('p-other').classList.toggle('hidden', !on); $('p-other-label').classList.toggle('hidden', !on);
  if (!on) return;
  const other = otherMode(), word = modeWord(other), i = counterpartOf(o);
  $('p-other-label').textContent = `On ${word}`;
  $('p-other-name').value = i >= 0 ? S.project[other].enemies[i].name : '';
  $('p-other-name').placeholder = `not on ${word}`;
  $('p-other-act').textContent = i >= 0 ? 'Remove' : 'Add';
  $('p-other-act').title = i >= 0 ? `Take this enemy out of ${word} (it stays here)` : `Put this enemy on ${word} too, at the same place (as the type typed beside, or this one's)`;
}
function otherName() {
  const name = $('p-other-name').value.trim();
  if (!OBJ_NAME_RE.test(name) || name[0] === '+') { status('Names use letters, digits, _ . and - only (no spaces or other symbols)', true); return null; }
  if (name.length > 16) { status('Names are at most 16 characters in the game files', true); return null; }
  return name;
}
$('p-other-name').addEventListener('change', () => {
  const o = S.sel && S.sel.kind === 'enemy' && getObj(S.sel);
  if (!o) return;
  const other = otherMode(), i = counterpartOf(o), list = S.project[other].enemies;
  if (!$('p-other-name').value.trim()) { showOther(o, 'enemy'); return; }   // (taking it out is the button's)
  const name = otherName();
  if (!name) { showOther(o, 'enemy'); return; }
  snapshot();
  if (i >= 0) list[i].name = name;
  else {
    const c = copyMarks(Object.assign(clone(o), { name }), place(), S.mode);
    copyFits(c, S.project[other], other);
    list.push(c);
  }
  status(`On ${modeWord(other)} this enemy is ${enemyName(name) || name}`);
  showProps(); updateCounts();
  if (S.compare) renderDiff();
  ceAfterChange();
});
$('p-other-act').onclick = () => {
  const o = S.sel && S.sel.kind === 'enemy' && getObj(S.sel);
  if (!o) return;
  const other = otherMode(), word = modeWord(other), i = counterpartOf(o), list = S.project[other].enemies;
  if (i >= 0) {
    snapshot();
    list.splice(i, 1);
    status(`Taken out of ${word}: this enemy is now on ${modeWord(S.mode)} only`);
  } else {
    const name = $('p-other-name').value.trim() ? otherName() : o.name;
    if (!name) return;
    snapshot();
    const c = copyMarks(Object.assign(clone(o), { name }), place(), S.mode), off = copyFits(c, S.project[other], other);
    list.push(c);
    status(`Added to ${word} as ${enemyName(name) || name}` + (off ? ` without its patrol path (${word} doesn't have that path)` : ''));
  }
  showProps(); updateCounts();
  if (S.compare) renderDiff();
  ceAfterChange();
};
// How large a level may be on the target game (CAPS.level_side a side, CAPS.level_cells in all), beside the New and
// Resize fields with what is typed there. sizeOver: why a size is too large, or ''.
const num3 = (n) => String(n).replace(/\B(?=(\d{3})+$)/g, ',');
function sizeOver(w, h) {
  if (Math.max(w, h) > CAPS.level_side) {
    return `a level on ${targetGame()} is at most ${num3(CAPS.level_side)} cells a side` +
      (CAPS.level_side <= 512 ? ' (a newer OpenHoD takes larger ones)' : '');
  }
  return w * h > CAPS.level_cells ? `a level has at most ${num3(CAPS.level_cells)} cells in all (${w}×${h} is ${num3(w * h)})` : '';
}
function showSizeNote(k) {   // k: 'l' (Level settings) or 'n' (New level)
  const w = Math.round(+$(k + '-w').value) || 0, h = Math.round(+$(k + '-h').value) || 0, over = w > 0 && h > 0 && sizeOver(w, h);
  for (const id of [k + '-w', k + '-h']) $(id).max = CAPS.level_side;
  $(k + '-size').textContent = `${num3(w * h)} of ${num3(CAPS.level_cells)} cells, at most ${num3(CAPS.level_side)} a side`;
  $(k + '-size').style.color = over ? 'var(--danger, #e5566d)' : '';
}
for (const k of ['l', 'n']) for (const f of ['-w', '-h']) $(k + f).addEventListener('input', () => showSizeNote(k));
function clampInt(v, lo, hi) { return Math.max(lo, Math.min(hi, Math.round(+v) || lo)); }
// Where Resize keeps the level: 0-8, rows of three from the top left (4 = the middle, chosen whenever the
// settings open). Growing adds the new space on the other sides; shrinking cuts from them.
S.resizeAnchor = 4;
function setResizeAnchor(a) {
  S.resizeAnchor = a;
  document.querySelectorAll('#l-anchor button').forEach((b) => b.classList.toggle('on', +b.dataset.a === a));
}
function resizeLevel() {
  const p = S.project, W = Math.max(MIN_W, Math.round(+$('l-w').value) || 0), H = Math.max(MIN_H, Math.round(+$('l-h').value) || 0);
  // (a level already larger than this game takes may still shrink, a step at a time)
  const over = sizeOver(W, H);
  if (over && (W > p.width || H > p.height || (W === p.width && H === p.height))) { status(`Not resized: ${over}`, true); return; }
  const raised = W > +$('l-w').value || H > +$('l-h').value;
  $('l-w').value = W; $('l-h').value = H; showSizeNote('l');
  if (W === p.width && H === p.height) { if (raised) status(`Levels are at least ${MIN_W}×${MIN_H} cells (the game's view)`, true); return; }
  snapshot();
  // The old level's top-left corner in the new one, in cells (negative where a shrink cuts that side).
  const ax = S.resizeAnchor % 3, ay = Math.floor(S.resizeAnchor / 3);
  const at = (a, size, old) => (a === 0 ? 0 : a === 1 ? Math.trunc((size - old) / 2) : size - old);   // (grow 3, shrink 3: back)
  const dx = at(ax, W, p.width), dy = at(ay, H, p.height);
  const n = W * H, fg = new Uint32Array(n), bg = new Uint32Array(n), hit = new Uint32Array(n);
  const cellsWas = p.collision_shape_cells, cells = {};   // (per-cell shapes move with their cells)
  for (let y = Math.max(0, dy); y < Math.min(H, p.height + dy); y++) for (let x = Math.max(0, dx); x < Math.min(W, p.width + dx); x++) {
    const i = y * W + x, j = (y - dy) * p.width + (x - dx);
    fg[i] = p.fg[j]; bg[i] = p.bg[j]; hit[i] = p.hit[j];
    if (cellsWas && cellsWas[j]) cells[i] = cellsWas[j];
  }
  Object.assign(p, { width: W, height: H, fg, bg, hit });
  missingShift(p, dx, dy, W, H);
  if (Object.keys(cells).length) p.collision_shape_cells = cells; else delete p.collision_shape_cells;
  tpShift(dx, dy);
  if (typeof areaClear === 'function') areaClear();   // a selection is in the old size's cells
  S.slopeFrom = null;   // (so is a slope line's start)
  S.reach = null; if ($('reach-panel')) $('reach-panel').classList.add('hidden');
  // Objects move with the level; any past the new edges are pulled back inside (the game stores unsigned positions).
  const ox = dx * CELL, oy = dy * CELL, mx = W * CELL - 1, my = H * CELL - 1;
  let pulled = 0;
  const c = (v, hi) => { const r = Math.max(0, Math.min(hi, v)); if (r !== v) pulled++; return r; };
  for (const pl of placeModes(p).map((m) => p[m])) {   // (the Survival layer's too)
    const cx2 = (v) => xWord(c(xPx(v) + ox, mx), v), cy = (v) => yWord(c(Y(v) + oy, my), v);
    const cx = (v) => c(v + ox, mx);   // (spawner x: plain pixels)
    pl.players.forEach((pp) => { pp[0] = cx2(pp[0]); pp[1] = cy(pp[1]); });
    pl.enemies.forEach((e) => { e.x = cx2(e.x); e.y = cy(e.y); });
    pl.spawners.forEach((sp) => { sp.x1 = cx(sp.x1); sp.x2 = cx(sp.x2); sp.y1 = cy(sp.y1); sp.y2 = cy(sp.y2); });
    pl.gimmicks.forEach((g) => {
      // A gimmick at 0,0 works for the whole stage: it stays there, only the positions in its settings move.
      if (!g.x && !g.y) { g.params = shiftItemPositions(g, ox, oy, true, true); return; }
      const y0 = GY(g.y), y1 = Math.max(Math.min(0, y0), Math.min(my, y0 + oy));   // (a falling rock may keep its start above the top)
      if (y1 !== y0 + oy) pulled++;
      g.x = gWord(c(GY(g.x) + ox, mx));
      g.y = gWord(y1);
      if (!g.x && !g.y) g.x = 1;   // (pulled into the corner: still a placed object, not a stage-wide one)
      g.params = shiftItemPositions(g, ox, oy, true, true);
    });
    (pl.paths || []).forEach((q) => q.points.forEach((a) => { a[0] = c(a[0] + ox, mx); a[1] = c(a[1] + oy, my); }));   // (patrol path points: plain pixels)
  }
  if (bossRoomsOf(p).length) {   // (boss rooms keep their doors and enemies by placement: the same move and pull-back)
    const cl = (v, hi) => Math.max(0, Math.min(hi, v));
    brSet(bossRoomsOf(p).map((e) => Object.assign({}, e, {
      doors: e.doors.map((d) => ({ name: d.name, x: gWord(cl(GY(d.x) + ox, mx)), y: gWord(Math.max(Math.min(0, GY(d.y)), Math.min(my, GY(d.y) + oy))) })),
      bind: e.bind.map((b) => ({ name: b.name, x: xWord(cl(xPx(b.x) + ox, mx), b.x), y: yWord(cl(Y(b.y) + oy, my), b.y) })),
    })));
    fillBossRooms();
  }
  // Music zones (stage pixels, whole cells) move too; a shrink clips them to the level and drops any left with no area.
  let zonesLost = 0;
  if (mzZones().length) {
    const SW = W * CELL, SH = H * CELL, kept = [];
    for (const z of mzZones()) {
      const x0 = Math.max(0, z.x + ox), y0 = Math.max(0, z.y + oy), x1 = Math.min(SW, z.x + z.w + ox), y1 = Math.min(SH, z.y + z.h + oy);
      if (x1 > x0 && y1 > y0) kept.push(Object.assign({}, z, { x: x0, y: y0, w: x1 - x0, h: y1 - y0 })); else zonesLost++;
    }
    mzSet(kept); S.mzSel = null; renderZoneList(); updateCounts();
  }
  let bossLost = false;   // a shrink may cut the boss room away
  if (p.boss_room && !p.hit.some((v) => (v >> 8) === p.boss_room)) { p.boss_room = 0; bossLost = true; }
  S.chunks.clear(); S.roomsDirty = true; updateLevelInfo(); renderScript(); showProps(); fit(); draw();
  if ($('dlg-level').open) drawMinimap();
  const where = ['top left', 'top', 'top right', 'left', 'middle', 'right', 'bottom left', 'bottom', 'bottom right'][S.resizeAnchor];
  status(`Level size ${W}×${H}, the level kept in the ${where}` + (raised ? ` (levels are at least ${MIN_W}×${MIN_H} cells: the game's view)` : '') +
         (pulled ? `. ${pulled} object positions were past the new edges and now sit on them` : '') +
         (zonesLost ? `. ${zonesLost} music zone${zonesLost > 1 ? 's were' : ' was'} cut away` : '') +
         (bossLost ? '. The boss room was cut away: pick a new one in the pause map' : ''), !!(pulled || zonesLost || bossLost));
}
// The settings that name rooms, before the cells get the room numbers nr: each goes to the new room with most of the old
// one's cells (a room with none is left out). -> whether anything changed
function roomsFollow(p, nr) {
  const named = [p.boss_room, ...(p.boss_rooms_more || []), ...bossRoomsOf(p).map((r) => r.room)].filter((r) => r > 0);
  if (!named.length) return false;
  const count = new Map(named.map((r) => [r, new Map()]));
  for (let i = 0; i < nr.length; i++) { const c = count.get(p.hit[i] >> 8); if (c && nr[i]) c.set(nr[i], (c.get(nr[i]) || 0) + 1); }
  const to = (r) => [...(count.get(r) || [])].sort((a, b) => b[1] - a[1] || a[0] - b[0]).map((e) => e[0])[0] || 0;
  const was = JSON.stringify([p.boss_room, p.boss_rooms_more, p.boss_rooms]);
  if (p.boss_room > 0) p.boss_room = to(p.boss_room);
  if (p.boss_rooms_more) { p.boss_rooms_more = [...new Set(p.boss_rooms_more.map(to).filter((r) => r))]; if (!p.boss_rooms_more.length) delete p.boss_rooms_more; }
  if (bossRoomsOf(p).length) brSet(bossRoomsOf(p).map((r) => Object.assign({}, r, { room: to(r.room) })).filter((r) => r.room));
  return was !== JSON.stringify([p.boss_room, p.boss_rooms_more, p.boss_rooms]);
}
// Rooms cut into screens (nr: every cell's new room): a floor whose cells came into the screen below goes to the room of
// the players who stand on it, or its enemies would never notice them (floorOtherRoom). From the top down.
function floorsFollowAir(p, nr) {
  const W = p.width, code = (x, y) => shapeCheckCode(p, p.hit[y * W + x], y * W + x);
  for (let y = 1; y < p.height; y++) for (let x = 0; x < W; x++) {
    const c = code(x, y);
    if (!STANDABLE(c)) continue;
    const m = midRow(y, c, CELL / 2, (yy) => code(x, yy)), r = m < 0 ? 0 : nr[m * W + x];
    if (r) for (let yy = m + 1; yy <= y; yy++) nr[yy * W + x] = r;
  }
}
function autoRooms() {
  if (!S.project) return;
  if (S.locked.has('rooms')) { status('The Rooms layer is locked', true); return; }
  S.roomsDirty = true;
  const p = S.project, sw = Math.ceil(p.width / SCREEN_W), sh = Math.ceil(p.height / SCREEN_H);
  // One room per screen that has anything painted; work it out first so a failure changes nothing.
  const rids = new Array(sw * sh).fill(0);
  let id = 0;
  for (let sy = 0; sy < sh; sy++) for (let sx = 0; sx < sw; sx++) {
    let used = false;
    for (let y = sy * SCREEN_H; y < Math.min(p.height, (sy + 1) * SCREEN_H) && !used; y++)
      for (let x = sx * SCREEN_W; x < Math.min(p.width, (sx + 1) * SCREEN_W); x++) {
        const i = y * p.width + x;
        if (p.fg[i] || p.bg[i] || (p.hit[i] & 0xFF)) { used = true; break; }
      }
    if (used) rids[sy * sw + sx] = ++id;
  }
  if (id > ROOM_MAX) { status(`Auto rooms needs ${id} rooms but a level holds ${ROOM_MAX}: paint larger rooms with the Room tool`, true); return; }
  const nr = new Uint16Array(p.hit.length);
  for (let y = 0; y < p.height; y++) for (let x = 0; x < p.width; x++) nr[y * p.width + x] = rids[Math.floor(y / SCREEN_H) * sw + Math.floor(x / SCREEN_W)];
  floorsFollowAir(p, nr);
  // (custom shapes take codes per room: a new room with more than 15 of them stops the whole change)
  const probe = { hit: p.hit.slice(), collision_shapes: p.collision_shapes ? p.collision_shapes.map((r) => Object.assign({}, r)) : undefined,
                  collision_shape_cells: p.collision_shape_cells ? Object.assign({}, p.collision_shape_cells) : undefined };
  const over = shapesRenumberRooms(probe, nr);
  if (over.length) {
    status(`Auto rooms changed nothing: room${over.length > 1 ? 's' : ''} ${over.join(', ')} would hold more than ${SHAPE_PER_ROOM} different custom shapes ` +
           `(each room has codes for ${SHAPE_PER_ROOM}). Paint the rooms with the Room tool instead, or use fewer shapes there`, true);
    return;
  }
  snapshot();
  const moved = roomsFollow(p, nr);
  p.hit = probe.hit;
  if (probe.collision_shapes) p.collision_shapes = probe.collision_shapes; else delete p.collision_shapes;
  if (probe.collision_shape_cells) p.collision_shape_cells = probe.collision_shape_cells; else delete p.collision_shape_cells;
  S.chunks.clear();
  $('show-rooms').checked = true;
  fillLevelTab();
  status(`Auto rooms: ${id} rooms` + (moved ? '. The boss room settings now name the new rooms that hold most of the old ones: check them' : ''), moved);
  draw();
}

// ---------------------------------------------------------------- save / export / play
function save() {   // one save at a time: each starts from what the previous one recorded
  const proj = S.project;
  const run = () => (S.project === proj ? saveNow() : undefined);   // (another level was opened meanwhile)
  S.saveQueue = (S.saveQueue || Promise.resolve()).catch(() => {}).then(run);
  return S.saveQueue;
}
async function saveNow() {
  if (!S.project) return;
  const proj = S.project, name = proj.name;
  // File names ignore case on Windows: "Castle" and "castle" are the same file.
  const clash = (S.projectNames || []).find((n) => n.toLowerCase() === name.toLowerCase());
  const own = S.savedAs && S.savedAs.toLowerCase() === name.toLowerCase();
  if (clash && !own && !confirm(`A saved level named "${clash}" already exists. Replace it with this one?`)) {
    throw new Error('not saved: rename the level in Level settings');
  }
  // A rename keeps the level's id (so its install stays its own): the server moves its file to the new name.
  // (also a case-only rename of this level: "castle" → "Castle" replaces its own file)
  const from = S.savedAs || '', fromId = S.savedAs ? S.savedId || '' : '', stamp = S.savedAs ? S.savedStamp || '' : '';   // read once: another level may open meanwhile
  const url = (overwrite) => '/api/project?name=' + encodeURIComponent(name) + '&from=' + encodeURIComponent(from) +
                             '&from_id=' + encodeURIComponent(fromId) + '&stamp=' + encodeURIComponent(stamp) + (overwrite ? '&overwrite=1' : '');
  if (S.savedAs && !own) proj.former_names = [...new Set([...(proj.former_names || []), S.savedAs])].slice(-8);
  let body = JSON.stringify(serializeProject()), newIdentity = false, newStamp = '';   // this level as it is now
  const edits = S.edits;
  // (the server makes the level's item map again, item-slot items by UUID as numbered now: C5; kept for the next save)
  const sent = async (overwrite) => { const r = await api(url(overwrite), { method: 'POST', body }); newStamp = (r && r.stamp) || ''; if (r && r.item_slots && typeof r.item_slots === 'object') { if (Object.keys(r.item_slots).length) proj.item_slots = r.item_slots; else delete proj.item_slots; } };
  const post = async (overwrite) => {
    try {
      await sent(overwrite);
    } catch (e) {   // another saved file already holds this id (a copy, or another tab): this level takes a new one
      if (e.code !== 'id_taken') throw e;
      proj.id = newId(); proj.former_names = [];   // a level of its own now: the other one keeps the old installs
      // (and an identity of its own: a copy of the other file's level)
      proj.forked_from = { uuid: uuidOf(proj.uuid) || uuidV4(), name: String(e.message || '').replace(/^id used by /, '').slice(0, 80) };
      newLevelUuid(proj); identityFill(proj);
      body = JSON.stringify(Object.assign(JSON.parse(body), { id: proj.id, former_names: [], uuid: proj.uuid, forked_from: proj.forked_from,
                                                              custom_enemies: proj.custom_enemies || [],
                                                              ...(proj.level_script ? { level_script: proj.level_script } : {}),
                                                              ...(nextChapterOf(proj) ? { next_chapter: proj.next_chapter } : {}) }));   // (it names them by uuid)
      newIdentity = true;
      await sent(overwrite);
    }
  };
  try {
    await post(clash && !own);
  } catch (e) {   // another tab saved a level with this name meanwhile: ask now
    if (e.code !== 'case-clash' && e.code !== 'exists' && e.code !== 'changed') throw e;
    await refreshProjects();
    if (S.project !== proj) throw new Error('not saved: another level was opened meanwhile');
    if (e.code === 'changed') {   // (this level's own file, saved in another tab since it was opened here)
      if (!confirm(`${e.message}. Replace that version with this one?`)) throw new Error('not saved: open the level again to see the other version, or save this one under another name');
    } else if (!confirm(`${e.message}. Replace it with this one?`)) throw new Error('not saved: rename the level in Level settings');
    await post(true);
  }
  if (S.project === proj) {
    if (S.edits === edits) { S.dirty = false; $('btn-save').classList.remove('dirty'); }   // edits made while saving still need a save
    if (!S.dirty) draftClear();
    S.savedAs = name; S.savedId = proj.id; S.savedStamp = newStamp;
    // (saved in this editor's format: the older-editor notes are done, except the spawner one, which stays until the
    // player says the spawners are checked: Play, Install and Share save first, so a save is no sign it was read)
    if ((proj.format | 0) <= levelFormat()) { proj.format = savedFormat(proj); S.compatNotes = S.compatNotes.filter((n) => n.spawnerX); }
    localStorageSet('hod-last-project', name);
    if (newIdentity) S.saveNote = 'another saved level had the same identity, so this one got its own (its installs ' +
                                  'from before belong to the other level)';
    status(S.saveNote ? `Saved ${name}: ${S.saveNote}` : 'Saved ' + name);
  }
  await refreshProjects();
  if (S.project === proj) $('sel-project').value = name;
}
// Limits the game itself enforces (read from its code). Per difficulty and per kind of session: objects gated
// to co-op (0x4000) or solo (0x8000) only load in that kind of session.
const ENEMY_LIST_MAX = 201;              // placed enemies + every spawner's pool + mimic chests; extras are dropped
// (an OpenHoD build keeps more on a mod chapter, the server's enemy_list_max: T-recomp-fork-enemy-list-max)
function enemyListMax() { return (S.index && S.index.enemy_list_max) || ENEMY_LIST_MAX; }
// An OpenHoD build that makes enemies while it has memory for them: the MiB a stage's objects can take at most, else 0.
// Online the limit above still holds on game API 25; from 26 on the PCs settle a number of their own (enemy_count_agreed)
function enemyRoomMib() { return (S.index && S.index.enemy_room_mib) || 0; }
// Layer textures: each side rounded up to 1024 px must stay within 8192×4096 px in all, or the game runs out of
// texture memory while loading (measured on 12 sizes: 512×256 and 320×320 cells load, 352×352 and 460×260 crash).
const TEX_PAD = 1024, TEX_MAX_PX = 8192 * 4096;
function texturePixels(w, h) { const pad = (cells) => Math.ceil(cells * CELL / TEX_PAD) * TEX_PAD; return pad(w) * pad(h); }
// Every enemy instance takes memory from one object heap; when it runs out the game crashes while loading.
// Costs were measured in game (static/enemy_costs.json); the tightest shipped stage leaves ~4 MB free.
// Projectiles, drops and boss attacks take from the same memory during play: the busiest shipped stage keeps
// ~4 MB free after loading, so warn once a level leaves less than that.
const OBJ_HEAP_HEADROOM = 3.5e6;   // (by this estimate the busiest shipped stage leaves 3.6 MB)
const BREAK_CELL_BYTES = 10332;   // each block of a cellController grid is an object of its own
// What bosses need from their stage (docs/research/BOSS_STAGE_DEPENDENCIES.md): the level check's notes for one
// difficulty's objects q (on: an object's gate bits load it). Stock bosses only, unless said; clones say their own.
const GERGOTH_LAND_Y = 1968;   // (fafni's fall ends only once his feet reach this y: hard-coded for Chapter 1's tower)
const RYUKOTSU_X = [3700, 4200];   // (Ryukotsuki's vanish spots and steps: hard-coded x, px)
const DRACULA_ROOM_MAX = 640;   // (R. The Count's copies, OA Dracula: seen straying far in a boss room, user 2026-12-06; Dracula's stock room is 512 wide, so a quarter more)
const RYUKOTSU_W = 624;   // (his stock room's width, x 3664-4288: his clones' x follow their own room, centre to centre)
// (form 3: he reforms where he is placed (+17704, 0x8BF11E20), is drawn facing left, turns his side when left of his
// stage's x 4055 and turns a step back when it would leave 3880-4170; his own stage places him at 4128. As shares of
// the room, as RoomXScope maps the words: the right part between the 4055 line and the band's right edge)
const RYUKOTSU_FORM3 = [(4055 - 3664) / 624, (4170 - 3664) / 624];
// Menace, Brauner and Dracula copies (Enemy Maker, run by the HoD proxy): their stage-tied x/y follow the room they
// stand in, measured along their own row and column (hodproxy.cpp RoomTable, BOSS_STAGE_DEPENDENCIES.md §6.2; game
// check C-proxy-boss-room-consts PASS 2026-12-07). The values are mapped from the stock room's edges, so a copy's room
// should be at least the stock size [w, h] (h 0: no height need; Dracula's are mapped from the centre).
const BOSS_COPY_ROOM = { last: [2592, 1328], brau: [672, 192], x1dr00: [512, 0] };
// Puppet Master, stock or a copy (docs/research/ai_copies/puppet.md): his iron-maiden attack uses the ironMaiden
// gimmicks that report to the stage's boss (the boss slot) every frame, picked at random among those with Boss uses it
// on (below 3/4 health those with it off first), and starts only with one of the dolls at his side within 110 px of the
// chosen one. Above 3/4 health he does not move (Chapter 2: maidens 100 px to each side of him, 60 px lower: 116 px).
const PUPPET_MAIDEN_REACH = 125;   // (px from his placed point to the maiden's point, measured by kit puppet_reach in game 2026-12-10: one maiden 110 px to his side and 59 px lower (125 px) got state 7 three times, at 120 / 130 / 140 / 150 / 200 / 250 / 300 px sideways (134 px and more away) none: it is his dolls' points that must be within 110 px of the maiden, never the player's distance; the exact limit lies between 125 and 134 px, 125 is the proven end [C-editor-puppet-maidens])
const PUPPET_MINI_NOTE = 'Iron maidens serve only the stage\'s boss, so a Puppet Master that is not the stage\'s boss never gets one: ' +
  'after his first iron-maiden try (3 picks in 5) he stops attacking.';
// The inspector's read-only note on a boss: its boss flags (bytes +61..+65 of the live enemy, written by its own code
// while the game runs: no level setting) and what it needs from its stage.
const BOSS_FLAGS_NOTE = 'Boss flags (set by its own code in game, not in the level): +61 "is a boss" (the first one the game creates is the boss of the stage), ' +
  '+62 boss start (boss music), +63 and +65 on defeat (the music fades, the stage clears, the boss chest appears).';
const BOSS_NEEDS = {
  fafni: 'Gergoth: needs his tower of fafniFloor gimmicks. Below 75% HP he stomps through them and falls, and he cannot be beaten before his fall ends on ground at y 1968 or lower (the Chapter 1 tower). ' +
    'He starts his attacks only while he walks across the middle of his room (x 3280-3360 in Chapter 1), and his charge stops near its walls (x 3100/3530); copies made in the Enemy Maker get these moved to their own room by the HoD proxy, the stock one keeps Chapter 1\'s x.',
  puppet: 'Puppet Master: any room, with iron maidens. His fight starts once a player stands in the room at his own point; until then hits do nothing to him. ' +
    'His iron-maiden attack (3 picks in 5) uses ironMaiden gimmicks with Boss uses it on: put two on the floor about 100 px to each side of him (Chapter 2 places him 84 px above the floor, between two at 100 px). ' +
    'Above 3/4 health he does not move to them, and without one in reach he stops attacking after his first try (read from the game\'s code, not yet seen in the game). Below 3/4 health he flies beside an iron maiden, those with Boss uses it off first; whether one in another room counts is not known, so keep iron maidens with it off in his room. ' +
    'A PushBox within 22 px of an iron maiden blocks it. At the stage start he shows his entrance close-up wherever he stands, then goes back to his spot; as a secret boss (Must be beaten, no Target tag) he waits until a player reaches his room.',
  last: 'Menace: needs a big room (his own is x 560-3152, y 656-1984, floor at y 1984). His AI uses fixed spots of his own stage: it picks moves by how close his body is to x 700-3000, keeps where he walks to x 1050-2650, aims at fixed points, and ignores players below y 1987. ' +
    'Elsewhere he picks wrong moves and walks off toward those x: put the stock Menace\'s room at those coordinates. His copies made in the Enemy Maker use their own room instead (below).',
  brau: 'Brauner: his fight starts only when the player he targets stands inside x 3169-3808, y 464-624 (his own stage\'s room x 3152-3824, y 448-640, less 16 px at each edge); anywhere else he never starts. ' +
    'Build the stock Brauner\'s room at x 3152-3824, y 448-640 with him and the players in it. His copies made in the Enemy Maker use their own room instead (below).',
  asyu: 'Astarte: any room. She waits as a picture and wakes, at any distance, the moment a player walks into the room of the floor she stands on. That floor must be in her own room: on a floor of another room (or of none) she never wakes and can\'t be hit.',
  death: 'Death: keeps within the map size; any room.',
  x1dr00: 'Dracula: He wakes when a player is in his room and within 192 px of him across (the shaded band when he is selected), then his first form starts its intro. ' +
    'His second and third forms use x 320, the middle of his own stage\'s room (x 64-576): the second picks some moves only near it, and the third\'s three big attacks first walk to x 320 and fire only within 8 px of it, so in a room elsewhere they never fire. ' +
    'Put the stock Dracula\'s room at x 64-576. His copies made in the Enemy Maker use their own room instead (below).',
  DLL_Region: 'Legion: any room it floats in, with every side of it in reach (it has 9 breakable corpse parts; its core opens when the front one breaks). Its clones with "only my AI" need modules built by these tools (before, their parts never fell and the core never opened).',
  DLL_PsBeel: 'Beelzebub: any room. Only one of Beelzebub, Legion, Ryukotsuki or R. The Count per stage, copies counted, unless the OpenHoD in use can move the second one: the level check says so.',
  DLL_FcDracula: 'R. The Count: measures his room by its floor and side walls, so it needs solid walls on both sides. His copies (such as OA Dracula) wander far from the player in a wide room: keep them in a small room, ' + DRACULA_ROOM_MAX + ' px wide at most (the room of Dracula himself is 512).',
  DLL_Ryukotsu: 'Ryukotsuki: vanishes to fixed spots, steps and drops his rocks only within x 3710-4180 (his own stage\'s room, x 3664-4288). The stock one and his variants need a room that covers it. ' +
    'His clones use the room they stand in instead (modules built since 2026-12-06): give them a room at least 624 px wide.',
};
// The same bosses' copies made in the Enemy Maker (the HoD proxy maps their stage-tied x/y to the room they stand in)
const BOSS_COPY_NEEDS = {
  last: `Menace (a copy): his walk limits, floor, aim points, attack bands and floor target band follow the room he stands in, measured from its left edge and its bottom (his floor: the room's bottom row of cells), so he fights in a room of at least ${BOSS_COPY_ROOM.last[0]} x ${BOSS_COPY_ROOM.last[1]} px (his own stage's room) anywhere in the level. ` +
    'Still at his own stage\'s x: two tests of whether he stands right of x 700, so left of it some move choices differ from his own stage. Online, his attack bands keep his own stage\'s x 700-3000 as well.',
  brau: `Brauner (a copy): his intro area, his arena's centre and his perches follow the room he is first found in, measured from its left edge and its bottom, so build that room ${BOSS_COPY_ROOM.brau[0]} x ${BOSS_COPY_ROOM.brau[1]} px (his own stage's fight room; a bigger one works, but only its bottom-left ${BOSS_COPY_ROOM.brau[0]} x ${BOSS_COPY_ROOM.brau[1]} px is his arena) with him and the players in it; his fight starts once the player he targets stands in that area, 16 px from its edges. ` +
    'His falling children still land at his own stage\'s height (y 624).',
  x1dr00: 'Dracula (a copy): he wakes when a player is in his room and within 192 px of him across (the shaded band when he is selected). ' +
    `His third form's three big attacks walk to the middle of the room he stands in and fire there; give him a room at least ${BOSS_COPY_ROOM.x1dr00[0]} px across (his own stage's room). ` +
    'His second form\'s move picks and his third form\'s slide between attacks go by the middle of that room too (online, the second form still picks as if near a side).',
};
// Oxocutioner, Chimyriad and Decapiclops (stock or as variants) only act in the Fuma DLC stage's own layout.
const FUMA_TRIO = ['DLL_FuKyokotsu', 'DLL_FuRyukibi', 'DLL_FuDokugan'];
const FUMA_TRIO_NOTE = (b) => `Fuma trio enemies only act in their own DLC stage layout; they will stand still here. Use "${enemyName(b) || b} (Fixed Clone)" instead (Custom enemies: Fixed Clone).`;
function bossNote(name) {
  const c = customOf(name), b = baseOf(name), set = ceBossSet(c);
  const keepsFloor = b === 'fafni' && c && c.floor_break === false;
  const need = keepsFloor ? 'Gergoth that keeps the floor: no stomp and no fall, so any room works (no tower needed).' : (c && BOSS_COPY_NEEDS[b]) || BOSS_NEEDS[b];
  // (a mini-boss Puppet Master never holds the boss slot, so no iron maiden reports to him: the placing advice is moot)
  const miniNeed = b === 'puppet' ? `${PUPPET_MINI_NOTE} His fight starts once a player stands in the room at his own point; until then hits do nothing to him.` : need;
  if (set === false && BOSSES.has(b)) return [`A mini-boss: fights like ${enemyLabel(b)}, but is a normal enemy to the game (beating it does not clear the stage).`, miniNeed].filter(Boolean).join(' ');
  if (!isBossName(name)) return '';
  if (set === true && !BOSSES.has(b)) return `Made a boss in the Enemy Maker: if it is the first boss the stage creates, it gets the boss intro, and beating it clears the stage. ` +
    (ceIsBaseGame(b) ? hostWords('Needs the HoD proxy.') : 'Needs its module built again after a change.');
  return [hostWords(need), BOSS_FLAGS_NOTE].filter(Boolean).join(' ');
}
function bossStageNotes(q, on, m) {
  const out = [], p = S.project, ens = q.enemies.filter((e) => on(e.y));
  const floors = q.gimmicks.filter((g) => on(g.flags || 0) && baseName(fullName(g)) === 'fafniFloor');
  const roomOf = (e) => { const cx = Math.floor(xPx(e.x) / CELL), cy = Math.floor((Y(e.y) - 8) / CELL); return inBounds(cx, cy) ? p.hit[cy * p.width + cx] >> 8 : 0; };
  const span = (r) => { let x0 = 1e9, x1 = -1; for (let i = 0; i < p.hit.length; i++) if ((p.hit[i] >> 8) === r) { const x = i % p.width; x0 = Math.min(x0, x); x1 = Math.max(x1, x); } return [x0 * CELL, (x1 + 1) * CELL]; };
  if (ens.some((e) => baseOf(e.name) === 'fafni' && (customOf(e.name) || {}).floor_break !== false)) {   // (a copy that keeps the floor: none)
    if (!floors.length) out.push(`${m} mode: Gergoth (fafni) has no fafniFloor under him. Below 75% HP he stomps to break the floor he stands on, and until he has fallen through it he can't drop below half HP: he can't be beaten (add his tower of fafniFloor, or use another boss)`);
    else if (p.height * CELL <= GERGOTH_LAND_Y) out.push(`${m} mode: Gergoth's fall through his fafniFloors ends only on ground at y ${GERGOTH_LAND_Y} or lower (Chapter 1's tower), but the level is ${p.height * CELL} px tall: he would stay falling, and can't be beaten`);
  }
  let ryuClone = false, ryuStock = false, ryuSide = false;   // (one note of each kind)
  for (const e of ens.filter((x) => baseOf(x.name) === 'DLL_Ryukotsu')) {
    const r = roomOf(e), [x0, x1] = r ? span(r) : [0, 0];
    // (a clone's engine moves his fixed x to the room he stands in, centre to centre: enemyclone.ROOM_X, measured
    // along his own row; the stock one and variants keep his stage's x)
    if ((customOf(e.name) || {}).clone) {
      if (!ryuClone && r && x1 - x0 < RYUKOTSU_W) { ryuClone = true; out.push(`${m} mode: ${enemyName(e.name)}'s room is ${x1 - x0} px wide: his vanish spots, steps and rocks span his own room's ${RYUKOTSU_W} px, so some may land outside it (make the room at least ${RYUKOTSU_W} px wide at his height)`); }
      const share = r && x1 > x0 ? (xPx(e.x) - x0) / (x1 - x0) : -1;
      if (!ryuSide && r && (share < RYUKOTSU_FORM3[0] || share > RYUKOTSU_FORM3[1])) {
        const a = Math.round(x0 + RYUKOTSU_FORM3[0] * (x1 - x0)), b = Math.round(x0 + RYUKOTSU_FORM3[1] * (x1 - x0));
        ryuSide = true; out.push(`${m} mode: Ryukotsuki faces left in form 3 and reforms where he is placed: place ${enemyName(e.name)} in the right part of his room, at x ${a}-${b} px (his own stage places him 74% across his room); elsewhere his form-3 steps drift toward a wall`);
      }
      continue;
    }
    if (!ryuStock && (!r || x0 > RYUKOTSU_X[0] || x1 < RYUKOTSU_X[1])) { ryuStock = true; out.push(`${m} mode: Ryukotsuki vanishes to and steps between fixed spots at x ${RYUKOTSU_X[0]}-${RYUKOTSU_X[1]} px (his own stage's): his room should cover them, or he reappears outside it`); }
  }
  // (Menace, Brauner and Dracula copies: the room along the copy's own row and column, as the proxy measures it
  // (stage_room_rect: the run of cells with its room byte); one note per boss kind)
  const copyRoomSeen = new Set();
  for (const e of ens.filter((x) => customOf(x.name) && BOSS_COPY_ROOM[baseOf(x.name)])) {
    const b = baseOf(e.name), [nw, nh] = BOSS_COPY_ROOM[b];
    const cx = Math.floor(xPx(e.x) / CELL), cy = Math.floor((Y(e.y) - 8) / CELL);
    if (copyRoomSeen.has(b) || !inBounds(cx, cy)) continue;
    const rm = (i, j) => p.hit[j * p.width + i] >> 8, r = rm(cx, cy);
    if (!r) continue;   // (outside every room: the room checks say so)
    let a = cx, c = cx, u = cy, d = cy;
    while (a > 0 && rm(a - 1, cy) === r) a--;
    while (c < p.width - 1 && rm(c + 1, cy) === r) c++;
    while (u > 0 && rm(cx, u - 1) === r) u--;
    while (d < p.height - 1 && rm(cx, d + 1) === r) d++;
    const w = (c - a + 1) * CELL, h = (d - u + 1) * CELL;
    if (w >= nw && h >= nh) continue;
    copyRoomSeen.add(b);
    out.push(`${m} mode: ${enemyName(e.name)}'s room is ${w} x ${h} px at his place: a copy of ${enemyLabel(b)} maps his own stage's spots onto the room he stands in, which needs ${nh ? `${nw} x ${nh} px` : `${nw} px across`} at least, so in a smaller room some of his moves aim outside it (make the room bigger)`);
  }
  let dracRoom = false;   // (one note: T-editor-dracula-small-room)
  for (const e of ens.filter((x) => baseOf(x.name) === 'DLL_FcDracula' && (customOf(x.name) || {}).clone)) {
    const r = roomOf(e), [x0, x1] = r ? span(r) : [0, 0];
    if (!dracRoom && r && x1 - x0 > DRACULA_ROOM_MAX) { dracRoom = true; out.push(`${m} mode: ${enemyName(e.name)}'s room is ${x1 - x0} px wide: R. The Count's copies wander far from the player in a big room, so keep it at most ${DRACULA_ROOM_MAX} px wide`); }
  }
  const dp = ens.findIndex((e) => baseOf(e.name) === 'DLL_FcDraPet'), dc = ens.findIndex((e) => baseOf(e.name) === 'DLL_FcDracula');
  if (dp >= 0 && dc >= 0 && dp < dc) out.push(`${m} mode: R. The Count's helper (DLL_FcDraPet) comes before him in the enemy list: it also counts as a boss, so it would become the stage's boss (put it after him)`);
  const bossList = ens.filter((e) => isBossName(e.name));
  // (the stage clear 0x825950B0 sends message 533 to the level's boss chest, a treasureBox of style 4; the stage ends
  // when it is opened [game, 2026-11-29: with no such chest the boss died and nothing came])
  const bossChests = q.gimmicks.filter((g) => on(g.flags || 0) && baseName(fullName(g)) === 'treasureBox' && (hexWords(g.params || '')[0] | 0) === 4);
  if (bossList.length && !bossChests.length)
    out.push(`${m} mode has a boss but no boss chest (a treasureBox of style 4): beating the boss makes that chest appear, and opening it clears the stage; without one the stage never ends`);
  // (the chest's setup 0x823A8B58 takes the gimmick manager's boss-chest slot +168 only while it is empty: the first
  // style-4 chest in the list is the boss chest; the stage clear's message 533 goes to it alone)
  if (bossChests.length > 1) out.push(`${m} mode has ${bossChests.length} boss chests (treasureBoxes of style 4, the first at x ${bossChests[0].x}, y ${bossChests[0].y}): the game uses only the first one in the list, so the others never appear and their contents are never given (keep one)`);
  if (bossList.length > 1) out.push(`${m} mode has ${bossList.length} bosses (${[...new Set(bossList.map((e) => enemyLabel(e.name)))].join(', ')}): only the first one the game creates (the first in the list) is the stage's boss, whose defeat clears the stage; for the others use mini-bosses (Custom enemies)`);
  // Puppet Master, stock or a copy (ai_copies/puppet.md [code]): every idle ironMaiden posts message 518 to the enemy in
  // the boss slot (823944B8), the first enemy created with the boss byte; he keeps the ones received since his last think
  // (822AE5E8, cleared in 822AE278) and picks at random among those with Boss uses it on, those with it off first below
  // 3/4 health (822B5A28). With none, the chooser 822AF728 keeps the iron-maiden pick and never rolls again: no attacks.
  const pms = ens.filter((e) => baseOf(e.name) === 'puppet');
  if (pms.length) {
    const sess = !on(0x4000) ? 'solo' : !on(0x8000) ? 'co-op' : '', mt = `${m} mode${sess ? ` (${sess})` : ''}`;   // (solo/co-op twins merge into one line)
    const slot = ens.find((e) => isBossName(e.name) || (e.boss === true && bossByteApplies(e.name)));
    const maidens = q.gimmicks.filter((g) => on(g.flags || 0) && baseName(fullName(g)) === 'ironMaiden');
    const usedBy = (g) => (hexWords(g.params || '')[1] | 0) !== 0;   // (w1: Boss uses it, +0xF4 = w1 != 0)
    const pmName = (e) => enemyName(e.name) || 'Puppet Master';
    for (const e of pms) {
      const ex = xPx(e.x), ey = Y(e.y);
      if (e !== slot) {
        const why = isBossName(e.name) || e.boss === true ? `the first boss in the list is ${slot ? enemyName(slot.name) || slot.name : 'another'}` : 'a mini-boss';
        out.push(`${mt}: ${pmName(e)} at x ${ex}, y ${ey} is not the stage's boss (${why}): iron maidens serve only the stage's boss, so he never gets one, and after his first iron-maiden try (3 picks in 5) he stops attacking`);
        continue;
      }
      const used = maidens.filter(usedBy);
      if (!used.length) {
        out.push(`${mt}: ${pmName(e)} has no iron maiden with Boss uses it on: his iron-maiden attack (3 picks in 5) finds none, and after his first try he stops attacking ` +
                 '(put two ironMaiden gimmicks, kind trap, Boss uses it on, on the floor about 100 px to each side of him, as in Chapter 2)');
      }
      const far = used.filter((g) => Math.hypot(GY(g.x) - ex, GY(g.y) - ey) > PUPPET_MAIDEN_REACH);
      if (far.length) {
        out.push(`${mt}: ${far.length} of ${pmName(e)}'s ${used.length} iron maidens with Boss uses it on stand more than ${PUPPET_MAIDEN_REACH} px from him (measured from his dolls' points to the maiden, not from the player; the first at x ${GY(far[0].x)}, y ${GY(far[0].y)}): ` +
                 `above 3/4 health he does not move to them, so when he picks one of those he stops attacking until he is below 3/4 health (keep them within ${PUPPET_MAIDEN_REACH} px of him: Chapter 2's stand 100 px to each side, 60 px lower)`);
      }
      // (no note for iron maidens with Boss uses it off in other rooms: below 3/4 health he would pick those first and fly
      // there, but whether a gimmick away from the camera still reports is not known, and Chapter 2 itself has eight such
      // maidens in other rooms: the inspector note and the iron maiden's tip give the advice instead; C-editor-puppet-maidens)
    }
  }
  return out;
}
// These boss modules are built for the same address: a stage can hold only one of them, but on a game that moves the second (CE.lib.big_bosses).
const SAME_SLOT_BOSSES = ['DLL_FcDracula', 'DLL_PsBeel', 'DLL_Region', 'DLL_Ryukotsu'];   // (all four DLLs are built for 0x8BF00000)
function enemyBytes(name, flags) {
  const c = S.enemyCost;
  if (!c) return 0;
  if (name === 'honeb') return c.honeb[0] + c.honeb[1] * Math.max(1, Math.min(15, (flags || 0) & 15));   // one column per segment
  return c.cost[name] || 100000;   // (unmeasured types: a little above the common ones)
}
// The objects of one difficulty in one kind of session (on: whether an object's gate bits let it load there), in bytes.
function objectBytes(q, on) {
  const ens = q.enemies.filter((e) => on(e.y)), sps = q.spawners;   // (a spawner's y bits are no gate: counted in both)
  const mimics = q.gimmicks.filter((g) => on(g.flags || 0) && baseName(fullName(g)) === 'treasureBox' && (hexWords(g.params || '')[0] | 0) === 6).length;
  return ens.reduce((n, e) => n + enemyBytes(baseOf(e.name), e.flags), 0) +
    sps.reduce((n, s) => n + (parseInt((s.params || '').slice(2, 4), 16) || 0) * enemyBytes(baseOf(s.name), parseInt((s.params || '').slice(8, 16), 16)), 0) +
    mimics * enemyBytes('mimi00', 0) + q.gimmicks.filter((g) => on(g.flags || 0)).reduce((n, g) => {
      const w = hexWords(g.params || '');
      const bn = baseName(fullName(g));   // (each snow flake takes 192 bytes, each cloud 176)
      return n + 512 + (bn === 'cellController' ? Math.max(0, w[1] | 0) * Math.max(0, w[2] | 0) * BREAK_CELL_BYTES : 0) +
             (bn === 'snow' ? Math.max(0, Math.min(10000, w[1] | 0)) * 192 : bn === 'cloud' ? Math.max(0, Math.min(256, w[1] | 0)) * 176 : 0);
    }, 0);
}
// Object memory with the Bigger sound and object memory game mod (its Object memory option, in the
// server's index: hodlib/objheap.py): the game's own 24 MiB leaves free_after_empty_stage; each MiB more is that much more.
const OBJ_STOCK_MIB = 24;
function objMem() { return (S.index && S.index.object_memory) || null; }
function objMemFree(mib) { return S.enemyCost.free_after_empty_stage + (mib - OBJ_STOCK_MIB) * 1048576; }
// The smallest size of the game mod that holds `bytes` with the headroom shipped stages keep, or 0 (none does).
function objMemSize(bytes) { return ((objMem() || {}).sizes || []).find((mib) => bytes <= objMemFree(mib) - OBJ_HEAP_HEADROOM) || 0; }
// The smallest size that holds `bytes` at all, or 0.
function objMemFits(bytes) { return ((objMem() || {}).sizes || []).find((mib) => bytes <= objMemFree(mib)) || 0; }
// The size a level that does not fit the game's own memory needs: with the headroom where a size gives it, else the
// smallest that holds it, else the largest.
function levelSizeFor(bytes) { const sz = (objMem() || {}).sizes || []; return objMemSize(bytes) || objMemFits(bytes) || sz[sz.length - 1] || 0; }
// The object memory the level needs (MiB, saved as object_memory_mib): 0 when its objects fit the game's own (even
// with less than the headroom: that is a warning only), else levelSizeFor its busiest difficulty and session.
function levelObjectMib(p) {
  const om = objMem();
  if (!S.enemyCost || !om || !(om.sizes || []).length) return 0;
  let need = 0;
  for (const m of placeModes(p)) {
    for (const skip of [0x4000, 0x8000]) {
      const bytes = objectBytes(p[m], (bits) => (bits & 0xC000) !== skip);
      if (bytes > S.enemyCost.free_after_empty_stage) need = Math.max(need, levelSizeFor(bytes));
    }
  }
  return need;
}
function stageLimits(p) {
  const out = [];
  for (const m of placeModes(p)) {
    const q = p[m];
    for (const [sess, skip] of [['solo', 0x4000], ['co-op', 0x8000]]) {
      const on = (bits) => (bits & 0xC000) !== skip;
      if (!q.players.some((pp) => on(pp[1]))) out.push(`${m} mode has no player start for ${sess} play: the game crashes when it loads (install will refuse)`);
      const enemies = q.enemies.filter((e) => on(e.y)).length;
      const pools = q.spawners.reduce((n, s) => n + (parseInt((s.params || '').slice(2, 4), 16) || 0), 0);
      const mimics = q.gimmicks.filter((g) => on(g.flags || 0) && baseName(fullName(g)) === 'treasureBox' && (hexWords(g.params || '')[0] | 0) === 6).length;
      const total = enemies + pools + mimics;
      if (S.enemyCost && enemyRoomMib() && objectBytes(q, on) > enemyRoomMib() * 1048576) {
        out.push(`${m} mode (${sess}): its objects need about ${Math.round(objectBytes(q, on) / 1048576)} MiB, more than the ${enemyRoomMib()} MiB ` +
                 `${targetGame()} can ever give them: it makes the bosses and the enemies the stage waits for, then others while there is room, and drops the rest`);
      }
      if (S.enemyCost && !(S.index && S.index.object_memory_grows)) {
        const bytes = objectBytes(q, on), free = S.enemyCost.free_after_empty_stage, mb = (v) => (v / 1e6).toFixed(1);
        if (bytes > free - OBJ_HEAP_HEADROOM) {
          const om = objMem() || { sizes: [], title: 'Bigger sound and object memory' }, sizes = om.sizes || [];
          const roomy = objMemSize(bytes), fits = objMemFits(bytes), top = sizes.length ? sizes[sizes.length - 1] : 0;
          const margin = `shipped stages keep at least ${mb(OBJ_HEAP_HEADROOM)} MB free for projectiles and drops during play`;
          if (bytes <= free) {   // (it loads: only the margin is short, so the mod is a suggestion, not a need)
            out.push(`${m} mode (${sess}): its objects use about ${mb(bytes)} of ${mb(free)} MB object memory; ${margin}` +
                     (roomy ? ` (the game mod ${om.title} with Object memory at ${roomy} MiB would give that room; the level does not require it)` : ''));
          } else if (fits) {
            out.push(`${m} mode (${sess}): its objects need about ${mb(bytes)} MB, and the game's own object memory holds ${mb(free)} MB: ` +
                     `the level needs the game mod ${om.title} with Object memory at ${levelSizeFor(bytes)} MiB or more (Mod Loader). Its chapter says so, ` +
                     'and players without it crash while loading' + (roomy ? '' : `; even at ${top} MiB less than ${mb(OBJ_HEAP_HEADROOM)} MB stays free (${margin})`));
          } else {
            out.push(`${m} mode (${sess}): its objects need about ${mb(bytes)} MB of object memory, more than the game has ` +
                     `(${mb(free)} MB${top ? `, ${mb(objMemFree(top))} MB with the game mod ${om.title} at ${top} MiB` : ''}): the game crashes while loading ` +
                     '(fewer enemies, or lighter types)');
          }
        }
      }
      // (a variant runs the stock module, and so does a copy where the game runs it there; else a clone has a module at a slot of its own)
      const stockSlot = (n) => { const c = customOf(n); return !(c && (c.own || (c.clone && !(CE.lib && CE.lib.dlc_copies && !((CE.lib.modules || {})[c.clone.name] || []).length)))) && SAME_SLOT_BOSSES.includes(baseOf(n)); };
      const bosses = new Set(q.enemies.filter((e) => on(e.y) && stockSlot(e.name)).map((e) => baseOf(e.name)));
      if (bosses.size > 1 && !(CE.lib && CE.lib.big_bosses)) out.push(`${m} mode has ${[...bosses].join(' and ')}: these DLC bosses load their code at the same address, so the game crashes (keep one; other bosses, and several of the same boss, are fine)`);
      // (a game mod's boss is the stage's boss: one placed per stage, CATACOMBS_PORT.md L3)
      const modBosses = q.enemies.filter((e) => on(e.y) && ceIsMod(baseOf(e.name)) && isBossName(e.name));
      if (modBosses.length > 1) out.push(`${m} mode places ${modBosses.length} bosses from game mods (${[...new Set(modBosses.map((e) => enemyName(e.name)))].join(', ')}): a stage has one such boss (keep one)`);
      out.push(...bossStageNotes(q, on, m));
      // (with room for all offline, the limit is left for online play on game API 25 only: the co-op session's placements)
      if (total > enemyListMax() && (!enemyRoomMib() || (sess === 'co-op' && !S.index.enemy_count_agreed))) {
        out.push(`${m} mode (${sess}) needs ${total} enemy slots (${enemies} placed + ${pools} spawner pool + ${mimics} mimics); ` +
                 (enemyRoomMib() ? `online ${targetGame()} keeps ${enemyListMax()}, room for the bosses included, and drops the rest (offline it makes as many as its memory holds)`
                   : `${targetGame()} keeps ${enemyListMax()} and silently drops the rest in file order, maybe the boss`));
      }
    }
  }
  if (texturePixels(p.width, p.height) > TEX_MAX_PX && !onOpenHoD()) {   // (OpenHoD draws a big level from its tiles: hodlib/tilemap.py)
    out.push(`the level is ${p.width}×${p.height} cells: its layers don't fit in the console's texture memory and the game crashes while loading ` +
             `(install will refuse on ${targetGame()}; e.g. 512×256, 256×512 or 320×320 cells fit). OpenHoD draws such a level from its tiles instead`);
  }
  // The same finding for solo and co-op play is one line.
  const twin = (t) => (t.includes(' (solo)') ? t.replace(' (solo)', ' (co-op)') : t.replace(' (co-op)', ' (solo)'));
  return [...new Set(out.map((t) => (twin(t) !== t && out.includes(twin(t)) ? t.replace(/ \((solo|co-op)\)/, '') : t)))];
}
// Parts of the game a shared level names that this PC didn't have when the level came (hodlib/gamepieces.py missing_pieces).
const STAGE_FROM = { stage00_04: 'the DLC Pyramid Map Pack', stage00_03: 'the DLC One Who is Many', stage00_09: 'the DLC Lord of Flies', stage00_10: 'the DLC Origins', stage00_11: 'the DLC Legend of Fuma' };
const stageFrom = (k) => STAGE_FROM[k] || `the game's own ${String(k).slice(0, 20)}`;
function missingStages(p) {   // the stages it lacks parts of
  const m = p && p.missing_pieces;
  return m && Array.isArray(m.pieces) ? [...new Set(m.pieces.filter((q) => q && typeof q.stage === 'string' && Array.isArray(q.rect) && Array.isArray(q.at)).map((q) => q.stage))] : [];
}
function levelLacks(p, stages = missingStages(p)) {
  const of = [...new Set(stages.map(stageFrom))];
  return of.length ? 'The parts of ' + of.slice(0, 5).join(' and ') + (of.length > 5 ? ` and ${of.length - 5} more` : '') : '';
}
// The game's stages this PC doesn't have, by what the level uses of them itself: single tiles ({stage: cells}) and the far background
// (gamepieces.py absent_tiles, absent_far).
const stageListed = (k) => (S.index.stages || []).some((s) => s.key === k);
function absentTiles(p) {   // {stage: {n, first: the first cell}}
  const gone = (p.tilesets || []).map((k) => (/^stage\d\d_\d\d$/.test(k) && !(S.index.stages_here || []).includes(k) ? k : '')), out = {};
  if (!gone.some(Boolean)) return out;
  for (const l of ['fg', 'bg']) {
    const a = p[l];
    for (let i = 0; i < a.length; i++) {
      const k = a[i] && gone[(a[i] >>> 24) - 1];
      if (k) { if (!out[k]) out[k] = { n: 0, first: i }; out[k].n++; }
    }
  }
  return out;
}
const absentFar = (p) => (!p.far_image && !p.far_rom && /^stage\d\d_\d\d$/.test(p.far || '') && !stageListed(p.far) ? p.far : '');
function missingProblems(p) {   // [{msg, fix}] for the level check
  const by = { absent: [], other: [], built: [] }, out = [];
  for (const k of missingStages(p)) { const st = Object.entries(S.missingState || {}).find(([q]) => q === k); by[st && ['other', 'built'].includes(st[1]) ? st[1] : 'absent'].push(k); }
  const leave = (stages) => ({ kind: 'leaveEmpty', spots: [], stages });   // (each line's button: only its own)
  if (by.absent.length) out.push({ msg: `${levelLacks(p, by.absent)} are missing here: their places are empty. They come back by themselves when the level is opened after the editor was started again with it`, fix: leave(by.absent) });
  if (by.other.length) out.push({ msg: `${levelLacks(p, by.other)} are missing here: this PC's copy isn't the one this level was made with, so their places are empty`, fix: leave(by.other) });
  if (by.built.length) out.push({ msg: `${levelLacks(p, by.built)} are missing here: they could come back now, but something of yours stands in their places`, fix: { kind: 'fillParts', spots: [], stages: by.built } },
    { msg: `To keep the level as it is now, without the parts of ${[...new Set(by.built.map(stageFrom))].join(' and ')}, leave their places as they are`, fix: leave(by.built) });
  for (const [k, t] of Object.entries(absentTiles(p))) {
    out.push({ msg: `${t.n} single tile${t.n === 1 ? '' : 's'} from ${stageFrom(k)} ${t.n === 1 ? 'is' : 'are'} missing here: nothing is seen there, in the game neither, until it's here`,
      fix: { kind: 'dropTiles', spots: [], stages: [k] }, at: { x: (t.first % p.width) * CELL, y: Math.floor(t.first / p.width) * CELL } });
  }
  if (absentFar(p)) out.push({ msg: `The far background is from ${stageFrom(p.far)}, which is missing here: Play and Install refuse the level until it's here, or until you pick another one (Level settings)`, sev: 'error' });
  const walls = PLACE_MODES.some((m) => p[m]) ? ['ewall', 'bwall'].flatMap((k) => ((p.own_walls || {})[k] || []).map((e, i) => (e && (S.undrawnWalls || []).includes(e.image) ? `${k === 'ewall' ? 'hidden' : 'breakable'} wall own ${i}` : '')).filter(Boolean)) : [];
  if (walls.length) out.push({ msg: `Wall pictures are missing here, for want of the tiles they are painted with: ${walls.slice(0, 6).join(', ')}${walls.length > 6 ? ` and ${walls.length - 6} more` : ''}. Those walls are see-through in the game until then` });
  return out;
}
async function missingFix(kind, stages) {
  const p = S.project;
  if (kind === 'leaveEmpty') {
    snapshot();
    const m = p.missing_pieces || {}, pieces = (Array.isArray(m.pieces) ? m.pieces : []).filter((q) => q && !stages.includes(q.stage));
    if (pieces.length) p.missing_pieces = Object.assign({}, m, { pieces });
    else delete p.missing_pieces;
    status('The empty places stay as they are: nothing is filled in there any more (Undo brings that back)');
  } else if (kind === 'dropTiles') {
    const slots = new Set(p.tilesets.map((k, i) => (stages.includes(k) ? i + 1 : 0)).filter(Boolean));
    const shut = ['fg', 'bg'].find((l) => S.locked.has(l) && p[l].some((v) => v && slots.has(v >>> 24)));
    if (shut) { status(`The ${shut === 'fg' ? 'Foreground' : 'Background'} layer is locked`, true); return; }
    snapshot();
    let n = 0;
    for (const l of ['fg', 'bg']) for (let i = 0; i < p[l].length; i++) if (p[l][i] && slots.has(p[l][i] >>> 24)) { p[l][i] = 0; n++; }
    S.chunks.clear();
    status(`${n} tile${n === 1 ? '' : 's'} taken out (Undo brings them back)`);
  } else {
    let r;
    const edits = S.edits;
    try { r = await api('/api/level/refill', { method: 'POST', body: JSON.stringify({ level: serializeProject(), stages }) }); } catch (e) { status('Not filled in: ' + e.message, true); return; }
    if (S.project !== p) return;
    if (S.edits !== edits) { status('The level was changed meanwhile: press the button again', true); return; }
    S.missingState = r.state || null;
    if (!r.filled) { renderCheck(); status('Nothing could be filled in', true); return; }
    snapshot();
    const n = p.width * p.height, l = r.level;
    p.fg = typedFromB64(l.fg, Uint32Array, n); p.bg = typedFromB64(l.bg, Uint32Array, n); p.hit = hitFromSave(l, n);
    Object.assign(p, { normal: l.normal || p.normal, hard: l.hard || p.hard });
    if (l.missing_pieces) p.missing_pieces = l.missing_pieces; else delete p.missing_pieces;
    S.sel = null; S.multi = []; S.chunks.clear(); S.roomsDirty = true;
    status(`The parts of ${r.filled} are back, around what stood there`);
  }
  showProps(); renderCheck(); draw();
}
function drawMissing(ctx, z) {   // the empty places of what the level lacks: hatched, with the name once in each area
  const m = S.project.missing_pieces;
  if (!levelLacks(S.project)) return;
  ctx.save();
  ctx.strokeStyle = ctx.fillStyle = '#ff9f43'; ctx.lineWidth = 2 / z; ctx.font = `${13 / z}px sans-serif`;
  const seen = new Set(), named = [];
  const pieces = m.pieces.filter((q) => q && Array.isArray(q.rect) && Array.isArray(q.at)).sort((a, b) => b.rect[2] * b.rect[3] - a.rect[2] * a.rect[3]);
  for (const q of pieces) {
    const [x, y] = q.at, w = q.rect[2], h = q.rect[3], key = [x, y, w, h].join();
    if (seen.has(key) || w * h < 12) continue;   // (the same place on another layer; crumbs)
    seen.add(key);
    ctx.globalAlpha = 0.12; ctx.fillRect(x * CELL, y * CELL, w * CELL, h * CELL);
    ctx.globalAlpha = 0.9; ctx.strokeRect(x * CELL, y * CELL, w * CELL, h * CELL);
    if (w * CELL * z < 160 || h * CELL * z < 24 || named.some(([nx, ny, nw, nh]) => x <= nx + nw + 2 && nx <= x + w + 2 && y <= ny + nh + 2 && ny <= y + h + 2)) continue;
    named.push([x, y, w, h]);   // (the largest piece of an area says it)
    ctx.fillText(`Empty: from ${stageFrom(q.stage)}, missing here`, x * CELL + 8 / z, (y + h / 2) * CELL);
  }
  ctx.restore();
}
function missingShift(p, dx, dy, W, H) {   // the level was resized: they move with it, cut to the new edges
  const m = p.missing_pieces;
  if (!m || !Array.isArray(m.pieces)) return;
  const pieces = [];
  for (const q of m.pieces) {
    if (!q || !Array.isArray(q.rect) || !Array.isArray(q.at)) continue;
    const x = q.at[0] + dx, y = q.at[1] + dy, x0 = Math.max(0, x), y0 = Math.max(0, y), x1 = Math.min(W, x + q.rect[2]), y1 = Math.min(H, y + q.rect[3]);
    if (x1 > x0 && y1 > y0) pieces.push(Object.assign({}, q, { rect: [q.rect[0] + x0 - x, q.rect[1] + y0 - y, x1 - x0, y1 - y0], at: [x0, y0] }));
  }
  if (pieces.length) p.missing_pieces = Object.assign({}, m, { size: [W, H], pieces }); else delete p.missing_pieces;
}
function validate() {
  const p = S.project, problems = [];
  problems.push(...missingProblems(p).map((q) => q.msg));
  if (!p.hit.some((v) => v >> 8)) problems.push('no rooms painted (Rooms layer → Auto rooms)');
  if (!p.hit.some((v) => (v & 0xFF) === 3)) problems.push('no solid collision');
  if (p.width < MIN_W || p.height < MIN_H) {
    problems.push(`the level is ${p.width}×${p.height} cells, under the minimum ${MIN_W}×${MIN_H} (the game's 1920×1080 view): the game shows it ` +
                  `in a corner of the screen with empty space around it, where the player's HUD (portrait and bars, top left) covers much of it, ` +
                  `and the picture jumps every frame while players stand about ${cameraBands(p).map((b) => `${b.at} px from the ${b.axis === 'y' ? 'top' : 'left'}`).join(' or ')} ` +
                  `(the red band on the map). Press Resize in Level settings to grow it; the added space can stay empty`);
  }
  const over = p.test_size === true && onOpenHoD() ? '' : sizeOver(p.width, p.height);   // (a marked test level: build_package.py)
  if (over) problems.push(`the level is ${p.width}×${p.height} cells, but ${over}: install will refuse it. Press Resize in Level settings to shrink it`);
  // Online, the game sends positions as tenths of a pixel in 16 bits, so past 6553.6 px (409.6 cells) they wrap
  // (B-online-wide-map-x-wrap, ONLINE_SYNC_AND_DESYNC.md §1.7). The HoD proxy's "wide-maps" fix, which Enhanced Level
  // Editor Features turns on (build_package.wide_level adds that need), unwraps players, the enemies' view of them and
  // the host's commands to the exe's bosses and enemies. The DLC bosses (R. Grim Reaper, Decapiclops, Phantom Bat,
  // Queen Medusa, Mummy Man, Hunchback, The Creature, Ryukotsuki) decode theirs in their own module code: the proxy's
  // late hub hooks cover the official modules (wmap::kModSites, tools/hodproxy/features.h) and Enemy Maker clones unwrap in
  // their own module (B-online-wide-map-host-points, enemyclone.WIDE_POINTS).
  if ((p.width > WRAP_CELLS || p.height > WRAP_CELLS) && !onOpenHoD()) {   // (OpenHoD sends 32-bit positions)
    const axis = p.width > WRAP_CELLS && p.height > WRAP_CELLS ? 'wide and tall' : p.width > WRAP_CELLS ? 'wide' : 'tall';
    problems.push(`the level is ${p.width}×${p.height} cells: online, positions past cell ${WRAP_CELLS} (${axis}) only work with the game mod Enhanced Level Editor Features ` +
                  'on (the level now needs it) and HoD Tools\' game proxy from this release or newer for every player; without them other players show up at the ' +
                  'wrong place and enemies and bosses there act on wrong positions. OpenHoD has no such limit');
  }
  const pl = place();
  for (const l of stageLimits(p)) problems.push(l);
  const other = pairMode(S.mode), count = (q) => q.enemies.length + q.spawners.length + q.gimmicks.length;
  const ext = extCells(p);
  if (ext && !p.collision_ext) problems.push(`${ext} cell${ext === 1 ? '' : 's'} use${ext === 1 ? 's' : ''} custom shapes (half or quarter blocks, or a mod's shapes), but Extended collision is off ` +
                                             'in Level settings: Install, Play and Export chapter package refuse it; turn the setting on (the level then needs the game mods whose shapes it uses) or paint other collision there');
  if (p.custom_time_limit) {
    const m = timeLimitOf(p);
    if (!(Number.isInteger(m) && m >= TL_MIN && m <= TL_MAX)) {
      problems.push(`the custom time limit is ${m} minutes: it must be a whole number from ${TL_MIN} to ${TL_MAX} (the game's clock shows at most 99:59), ` +
                    'so install will refuse it, as will Play and Export chapter package: set it in Level settings');
    } else if (m < TL_SHORT) {
      problems.push(`the custom time limit is only ${m} minute${m === 1 ? '' : 's'} (the game's own stages give 30): check that players can reach and beat the boss in time`);
    }
  }
  const sn = strengthOf(p.normal, 'normal'), sh = strengthOf(p.hard, 'hard');
  if (sh.every((x, i) => x <= sn[i])) problems.push(`Hard enemies are no stronger than Normal ones (enemy strength Normal ${strengthText(sn)}, ` +
                                                    `Hard ${strengthText(sh)}); the game's own stages use about ×4 on Hard: set it in Level settings`);
  if (p[other] && count(p[other]) < count(pl) / 2) problems.push(`${other} mode has only ${count(p[other])} objects (this mode has ${count(pl)}); use the copy-to-other-difficulty button next to Normal/Hard, or place them there too`);
  return problems;
}
// Custom collision shapes in the level check: a shape whose mod is not installed (red cells: building is refused), a
// mod switched off, and which mods the shapes need, with the shapes per room.
function shapeNotes(p) {
  const out = [], used = shapesUsed(p);
  if (!used.size) return out;
  for (const m of shapeMods(p)) {
    if (m.missing.length) {
      let at = {};
      for (let i = 0; i < p.hit.length; i++) {
        const k = shapeKeyOfCell(p, p.hit[i], i);
        if (k && shapeKeySplit(k)[0] === m.uuid && !shapeDef(k)) { at = { x: (i % p.width) * CELL + CELL / 2, y: Math.floor(i / p.width) * CELL + CELL / 2 }; break; }
      }
      out.push({ sev: 'error', at, msg: `${m.missing.length} custom shape${m.missing.length > 1 ? 's' : ''} (${m.missing.join(', ')}) come${m.missing.length > 1 ? '' : 's'} from ` +
        `${m.title ? 'the game mod ' + m.title : 'a game mod that is not installed here'} (mod ${m.uuid})${m.title ? ', which does not have ' + (m.missing.length > 1 ? 'them' : 'it') : ''}: ` +
        'the red cells. Install, Play and Export chapter package refuse the level until that mod is installed (Mod Loader) or the cells get other collision' });
    } else if (!m.on) {
      out.push({ sev: 'warn', msg: `The custom shapes from ${m.title} need that game mod, which is switched off in the Mod Loader: turn it on there before you Play or start the level` });
    }
  }
  const rooms = new Map();
  for (const [k, e] of used) for (const r of e.rooms) { if (!rooms.has(r)) rooms.set(r, []); rooms.get(r).push(k); }
  const mods = shapeMods(p).filter((m) => !(elefBuiltIn() && m.uuid === SHAPE_ELEF)).map((m) => m.title || m.uuid);
  const per = [...rooms].sort((a, b) => a[0] - b[0]).map(([r, ks]) => `room ${r}: ${ks.length} (${ks.map((k) => (shapeDef(k) || {}).name || shapeKeySplit(k)[1]).join(', ')})`);
  out.push({ sev: 'info', msg: (mods.length ? `Custom collision shapes need the game mod${mods.length > 1 ? 's' : ''} ${mods.join(', ')}; players need ${mods.length > 1 ? 'them' : 'it'} on to start the level. ` : '') +
    `Shapes per room${shapeCellsOn() ? '' : ` (at most ${SHAPE_PER_ROOM})`}: ${per.slice(0, 12).join('; ')}${per.length > 12 ? '; …' : ''}` });
  return out;
}
// ---------------------------------------------------------------- level check
// Problems that make a level misbehave in game. Each entry: { sev: error|warn|info, msg, x?, y?, mode?, sel? }.
// Solid: full cells with floor, ceiling and walls (0x07: solid with a hazard bit that never hurts, tried in game; not
// used by the stages).
const SOLID = new Set([0x03, 0x07]);
// Solid, the platforms 0x21/0x31 and ledges 0x25/0x35 (all lie in rows with air above and below in the stages), the
// ledge 0x01 (players stand on it: tested in game), the floor slopes (over 1, 2 or 4 cells, also in water; not the
// ceiling slopes) and the codes with a floor bit no stage uses (half blocks, water platforms and ledge, 0x05/0x07:
// players stood on all of them in game, 2026-11-15)
// (and the Extended collision blocks, 0x11-0x16: each has a top on its part of the cell; their walls count as none in
// the "inside a wall" checks, like the half blocks)
const FLOOR_CODES = new Set([0x01, 0x03, 0x21, 0x25, 0x31, 0x35, 0x05, 0x07, 0x09, 0x23, 0x33, 0x29, 0x39, 0x2B, 0x3B,
                             0x11, 0x12, 0x13, 0x14, 0x15, 0x16]);
const STANDABLE = (c) => FLOOR_CODES.has(c) || !!(SLOPE[c] && !SLOPE[c].ceil);
// The half blocks (8 px tall; a player is 3 cells tall). In game the bottom halves (0x33/0x3B) are walls, but players
// walk straight through the top halves (0x23/0x2B) and only bump their heads on them. The reach preview counts the
// bottom halves as walls and the top halves as ceilings only; the "inside a wall" checks count none of them (only 8 px
// of the cell is solid).
const HALF_BLOCKS = new Set([0x23, 0x33, 0x2B, 0x3B]);
const TOP_HALF_BLOCKS = new Set([0x23, 0x2B]);
const DOORS = new Set(['shutterV', 'shutterH', 'bossDoor', 'eraseWall', 'drawBridge']);
// Chapter 1's water (switch → sluice → sluiceWater) is built into the game code: two fixed pools, each registered as
// water only in the room at its centre (docs/research/WATER_ARMC02_LEDGES.md).
const SLUICE_POOLS = [{ name: 'upper pool', x0: 1104, y0: 1408, x1: 1392, y1: 1568 }, { name: 'lower pool', x0: 1296, y0: 1776, x1: 1712, y1: 1904 }];
const TRIGGERS = new Set(['switch', 'footSwitch', 'enemySwitch', 'searchSwitch', 'attackSwitch', 'light', 'attackBreakWall']);
function cellAt(px, py) {
  const p = S.project, cx = Math.floor(px / CELL), cy = Math.floor(py / CELL);
  return inBounds(cx, cy) ? shapeCheckCell(p, p.hit[cy * p.width + cx], cy * p.width + cx) : null;   // (a custom shape as the block it is most like)
}
// Lists longer than the game takes (or than the tools build for it): opening a level keeps them whole, so the check
// says it. [{sev, msg}]
function capNotes(p) {
  const out = [], over = (sev, n, cap, what, then) => { if (n > cap) out.push({ sev, msg: `${what(n)}: at most ${cap} on ${targetGame()}${then}` }); };
  const keep = ' (the level keeps them all)';
  const pools = p.chest_pools || [], ow = p.own_walls || {}, zones = (p.music_zones || []).length;
  over('warn', pools.length, CAPS.chest_pools, (n) => `${n} level pools`, keep);
  for (const c of pools) over('warn', c.items.length, CAPS.chest_pool_items, (n) => `Level pool ${c.name} has ${n} items`, keep);
  for (const [kind, what] of [['ewall', 'hidden walls'], ['bwall', 'breakable walls']]) {
    over('error', (ow[kind] || []).length, CAPS.own_wall_pictures, (n) => `${n} own pictures for ${what}`, '; a wall that uses one past that is refused when the level is built');
  }
  over('error', zones, CAPS.music_zones, (n) => `${n} music zones`, '; the level is refused when it is built');
  over('error', bossRoomsOf(p).length, CAPS.boss_rooms, (n) => `${n} boss rooms`, '; the rest are left out when the level is built');
  for (const mode of placeModes(p)) {
    const ps = ptPaths(mode);
    over('warn', ps.length, CAPS.patrol_paths, (n) => `${n} patrol paths${modeTag(mode)}`, ' in a layer');
    for (const q of ps) over('error', q.points.length, CAPS.path_points, (n) => `Patrol path ${ptLabel(q)}${modeTag(mode)} has ${n} points`, '; enemies on it stand still');
  }
  return out;
}
// ---- the floor under an enemy: its room, and a Zombie's floor one block thick
// The game takes an enemy's room at its feet, and who stands on a floor has them in the floor's first cell; a player's
// room is the one at the middle of the body, 20 px higher (0x823C3150 at both; test kit own_flights, 2026-12-25). So a floor
// with another room number than the air over it hides the player from every enemy whose AI asks for its own room.
const PLAYER_MID = 20;
// Only enemies that stand on a floor with their own point in its first row AND ask for a player in their room (the point: a
// collision box that ends at the point, hitbox bottom 0 in their sprite file, as the Zombie's and the b = 1 of
// tools/enemyai/hodai_dlc_bases.inc; the question: docs/research/ai_copies). Not here: Disc Armor (his box ends 1 px lower, so he stands
// 1 px higher, in the air's row) and Glasya Labolas (box not read): Chapters stage00_07 and stage00_02 stand them on such floors;
// those whose point is at the body's middle, as a player's (Axe Knight, whose start lifts him 24 px, Nova Skeleton, Yorick,
// Merman, Gurkha Master, Skeleton Gunman, Man-eating Plant, Slogra, Fish Head: the game's chapters stand Axe Knights on such floors), those
// that never ask (Zombie, Gyropyre, ...), The Creature (a clear line of sight wakes it too), and Astarte, Puppet Master and
// Dracula (their own rules, below).
const ROOM_AT_FEET = new Set(['matan0', 'snip0', 'DLL_FCaxe', 'DLL_FCbonep', 'DLL_FCfishman', 'DLL_FCfranc', 'DLL_FClance',
  'DLL_FCmummy', 'DLL_FCnomi', 'DLL_FCpanther', 'DLL_FCredskl', 'DLL_FCskl', 'DLL_FCzombi', 'DLL_FcDracula', 'DLL_FuFugubara', 'DLL_FuHisyouka',
  'DLL_FuKyokotsu', 'DLL_FuSimon', 'DLL_PSanfauglir', 'DLL_Ryukotsu']);
function asksRoom(name) {
  const c = customOf(name), ai = c && c.ai && typeof c.ai === 'object' ? c.ai : {};
  if (!(c && c.own) && !ROOM_AT_FEET.has(baseOf(name))) return false;
  if (!c || (!c.own && ai.mode !== 'replace')) return true;
  return ai.level === 'script' && /\broom\s*\(\s*player\s*\)/.test(String(ai.script || '').replace(/#.*$/gm, ''));   // (an AI all its own)
}
// (the Zombie and its copies that keep its walk)
function zombieWalk(name) { const c = customOf(name); return baseOf(name) === 'zombi' && !(c && (c.own || (c.ai && c.ai.mode === 'replace'))); }
function hitCode(cx, cy) { const p = S.project, i = cy * p.width + cx; return inBounds(cx, cy) ? shapeCheckCode(p, p.hit[i], i) : 0x03; }
// The row whose room is a player's who stands on floor cell (cx, cy) of code c, at x px inside the cell; -1: no room to stand there.
function midRow(cy, c, x, code) {
  const s = SLOPE[c], top = cy * CELL + (s ? s.yl + (s.yr - s.yl) * x / CELL : floorDrop(c)), m = Math.floor((top - PLAYER_MID) / CELL);
  for (let y = m; y < cy; y++) if (y < 0 || SOLID.has(code(y)) || (y === cy - 1 && STANDABLE(code(y)))) return -1;
  return m;
}
// The floor cell an enemy placed at (x, y) comes to stand on: {cx, cy}, or null.
function floorCell(x, y) {
  const cx = Math.floor(x / CELL), cy = Math.floor(y / CELL);
  if (!inBounds(cx, cy)) return null;
  const f = floorTopAt(x, y);
  return f === null ? null : { cx, cy: Math.floor((f + 1) / CELL) };
}
// The room a player on floor cell (cx, cy) is in when the floor's is another one; 0: they agree, or nobody can stand there.
function floorOtherRoom(cx, cy) {
  const p = S.project, c = hitCode(cx, cy);
  if (!inBounds(cx, cy) || !STANDABLE(c)) return 0;
  const m = midRow(cy, c, CELL / 2, (yy) => hitCode(cx, yy));
  if (m < 0) return 0;
  const r = p.hit[m * p.width + cx] >> 8;
  return r !== p.hit[cy * p.width + cx] >> 8 ? r : 0;
}
// A Zombie looks for the floor ahead 16 px to its side, and to the right in the two rows UNDER its floor (0x8236EEF0,
// docs/research/ai_copies/zombi.md): with nothing there it sinks after one frame. Any code with a floor or ceiling bit counts.
function thinFloorAt(cx, cy) {
  return inBounds(cx, cy + 2) && STANDABLE(hitCode(cx, cy)) && !(hitCode(cx, cy + 1) & 3) && !(hitCode(cx, cy + 2) & 3);
}
// (standing on column cx: the next one is the one looked at; an end of the floor or a wall there stops any walker)
function zombieStuck(cx, cy) { return inBounds(cx + 1, cy) && !SOLID.has(hitCode(cx + 1, cy - 1)) && thinFloorAt(cx + 1, cy); }
// The columns next to each other with cx in the middle for which test(column) holds, at most n to each side.
function floorRun(cx, n, test) {
  const out = test(cx) ? [cx] : [];
  if (out.length) for (const d of [-1, 1]) for (let x = cx + d; Math.abs(x - cx) <= n && test(x); x += d) out.push(x);
  return out;
}
// The cells that get a second row of floor for a Zombie: empty ones, with three free rows left under them (a player's
// height) and nothing placed in them.
function thickenCells(cx, cy) {
  const p = S.project;
  const taken = new Set();
  for (const m of placeModes(p)) {
    for (const e of p[m].enemies || []) taken.add(Math.floor(xPx(e.x) / CELL) + ',' + Math.floor(Y(e.y) / CELL));
    for (const g of p[m].gimmicks || []) taken.add(Math.floor(GY(g.x) / CELL) + ',' + Math.floor(GY(g.y) / CELL));
  }
  return floorRun(cx, 40, (x) => thinFloorAt(x, cy) && !SLOPE[hitCode(x, cy)] && (p.hit[(cy + 1) * p.width + x] & 0xFF) === 0 && !taken.has(x + ',' + (cy + 1)) &&
    [2, 3, 4].every((d) => !inBounds(x, cy + d) || !(SOLID.has(hitCode(x, cy + d)) || STANDABLE(hitCode(x, cy + d)))));
}
const FLOOR_ROOM_NOTE = ': the floor there has another room number than the space above it. The game takes an enemy\'s room from its feet and a player\'s from the body, so the enemy may never notice the players, and their hits may not count';
const THIN_FLOOR_NOTE = ': the floor there is only one block thick. Zombies can\'t walk to the right on it: they sink into the ground at once. Two blocks are enough';
// The level check's one-click mends: fix = {kind, spots: [{cx, cy}]}, the floor cells the problem is at.
const CHECK_FIXES = {
  leaveEmpty: { label: 'Leave them empty', title: 'Forget the parts of the game that are missing here: nothing is filled in there any more', run: missingFix },
  dropTiles: { label: 'Take them out', title: 'Empty the cells painted with tiles that are missing here; collision stays', run: missingFix },
  fillParts: { label: 'Fill in the rest', title: 'Bring them back in the cells that are still empty; what you built there stays', run: missingFix },
  floorRoom: { label: 'Fix the room', title: 'Give the floor there the room number of the space above it, as in the game\'s own chapters', layer: 'rooms' },
  thinFloor: { label: 'Make it thicker', title: 'Put a second row of blocks under the floor there, with the same tiles', layer: 'hit' },
};
function checkMend(fixes) {
  const p = S.project, what = CHECK_FIXES[fixes[0].kind];
  if (what.run) { what.run(fixes[0].kind, fixes.flatMap((f) => f.stages || [])); return; }
  if (S.locked.has(what.layer)) { status(`The ${what.layer === 'rooms' ? 'Rooms' : 'Collision'} layer is locked`, true); return; }
  snapshot();
  let n = 0, full = -1;
  for (const f of fixes) for (const { cx, cy } of f.spots) {
    if (f.kind === 'floorRoom') {
      for (const x of floorRun(cx, p.width, (q) => floorOtherRoom(q, cy) > 0)) {
        const room = floorOtherRoom(x, cy);
        for (let y = midRow(cy, hitCode(x, cy), CELL / 2, (yy) => hitCode(x, yy)) + 1; y <= cy; y++) {
          const i = y * p.width + x;
          if (p.hit[i] >> 8 === room) continue;
          if (shapeMoveCell(p, i, room)) n++; else full = room;
        }
      }
    } else for (const x of thickenCells(cx + 1, cy)) {
      const i = cy * p.width + x, j = i + p.width, c = hitCode(x, cy);
      cellShapeDrop(p, j);
      p.hit[j] = ((p.hit[S.locked.has('rooms') ? j : i] >> 8) << 8) | (c & 2 ? 0x03 : isShapeCode(p.hit[i] & 0xFF) ? 0x01 : c);   // (a one-way floor stays one)
      if (!p.fg[j] && !p.bg[j]) for (const l of ['fg', 'bg']) if (!S.locked.has(l)) p[l][j] = p[l][i];
      n++;
    }
  }
  S.chunks.clear(); S.roomsDirty = true;
  if (S.layer === 'rooms') renderRoomList();
  touch(); renderCheck(); draw();
  if (full >= 0) shapeRoomFull(full);
  else status(fixes[0].kind === 'floorRoom' ? `The floor has the room number of the space above it now (${n} cells). Ctrl+Z undoes it` : `The floor is two blocks thick now (${n} blocks added). Ctrl+Z undoes it`);
}
function checkLevel() {
  const p = S.project, out = [], add = (sev, msg, at = {}) => out.push(Object.assign({ sev, msg }, at));
  for (const n of S.compatNotes || []) add(n.sev, n.msg, n.spawnerX ? { spawnerX: true } : {});   // (saved by an older or newer editor)
  const gaps = missingProblems(p);
  const gapOf = (msg) => gaps.find((q) => q.msg === msg);
  for (const msg of validate()) if (gapOf(msg)) add(gapOf(msg).sev || 'warn', msg, Object.assign({}, gapOf(msg).at, gapOf(msg).fix ? { fix: gapOf(msg).fix } : {})); else add(/install will refuse|belongs to|drops the rest|crashes|under the minimum/.test(msg) ? 'error' : 'warn', msg);
  for (const m of ceCheck(p)) add(m.sev, m.msg);
  for (const m of capNotes(p)) add(m.sev, m.msg);
  for (const m of shapeNotes(p)) add(m.sev, m.msg, m.at || {});
  for (const n of survivalNotes(p)) add(n.sev, n.msg, n.at || {});
  // Boss rules (hodlib/bossrules.py problems(): the same rules) and Stage bosses (ANY_ENEMY_BOSS.md E2)
  {
    let needs = 0, stage = 0, introOff = 0;
    for (const mode of placeModes(p)) {
      const own = [];   // (this layer's Stage bosses with boss music of their own)
      let sbs = 0;
      (p[mode].enemies || []).forEach((e, i) => {
        const at = { x: xPx(e.x), y: Y(e.y), mode, sel: { kind: 'enemy', i } }, need = e.boss === true || e.boss_need;
        if (!e.boss && !e.boss_tag && !e.boss_need) return;
        needs += need ? 1 : 0;
        if (e.boss === true) { stage++; sbs++; if (!bossIntro(e)) introOff++; if (ownBossMusic(e.name)) own.push(enemyLabel(e.name)); }
        const gate = (e.y >>> 0) & 0xC000;   // 0x4000 co-op only, 0x8000 solo only, both = always
        if (need && (gate === 0x4000 || gate === 0x8000)) add('error', `${e.name}${modeTag(mode)} must be beaten but is placed only in ${gate === 0x4000 ? 'co-op' : 'solo'}: the stage would never clear in ${gate === 0x4000 ? 'solo' : 'co-op'}. Place it for both, or untick ${e.boss === true ? 'Stage boss' : 'Must be beaten'} (install will refuse it)`, at);
      });
      if (sbs > 1 && own.length) add('warn', `${modeWord(mode)} has ${sbs} Stage bosses and ${own.join(', ')} play${own.length === 1 ? 's' : ''} boss music of ${own.length === 1 ? 'its' : 'their'} own: when ${own.length === 1 ? 'it dies' : 'one dies'}, the music fades even while another boss lives`, { mode });
    }
    for (const c of ceList()) if (Number(c.hp) > BIG_HP) add('warn', `${c.name} has ${Number(c.hp)} HP: the game keeps HP as a float, which above 16,777,216 loses whole points (damage may not show, and other code may misread it)`);
    const chest = placeModes(p).some((m) => (p[m].gimmicks || []).some((g) => baseName(fullName(g)) === 'treasureBox' && (hexWords(g.params || '')[0] | 0) === 4));
    if (needs && !chest) add('warn', 'Enemies must be beaten to clear the stage, but the level has no boss chest (a treasureBox of style 4): nothing comes when they die');
    // (hod.clear_stage only sends the clear's message to that chest, as a beaten boss does; Survival has no clear)
    if (scriptClears(levelScriptOf(p))) for (const mode of placeModes(p).filter((m) => !isSurvivalMode(m))) {
      const chests = (p[mode].gimmicks || []).filter((g) => baseName(fullName(g)) === 'treasureBox' && (hexWords(g.params || '')[0] | 0) === 4);
      const no = [['solo', 0x4000], ['co-op', 0x8000]].filter(([, skip]) => !chests.some((g) => ((g.flags || 0) & 0xC000) !== skip)).map(([w]) => w);
      if (no.length) add('warn', `The level script clears the stage (hod.clear_stage), but ${modeWord(mode)} has no boss chest (a treasureBox of style 4)${no.length < 2 ? ` in ${no[0]} play` : ''}: the clear only makes that chest appear and opening it ends the stage, so without one the stage goes on until its time is up. Place one; a boss isn't needed`, { mode });
    }
    for (const mode of placeModes(p)) (p[mode].enemies || []).forEach((e, i) => {
      if (e.boss === true && selfVanishes(e.name) && !oneRoomLevel()) add('warn', `${enemyLabel(e.name)}${modeTag(mode)} is a Stage boss, but it vanishes for good when it leaves its start room and the stage would never clear: keep it in one room (every cell the same room number)`, { x: xPx(e.x), y: Y(e.y), mode, sel: { kind: 'enemy', i } });
    });
    if (stage && (!p.bgm_boss || p.bgm_boss === p.bgm)) add('warn', 'The level has a Stage boss but no boss music of its own (Boss music is empty or the stage\'s own): the music will not change when a player reaches the boss');
    if (introOff && !(S.index && S.index.target && S.index.target.boss_intro_off)) add('info', `${introOff === 1 ? 'A Stage boss has' : introOff + ' Stage bosses have'} Camera intro off, which needs an OpenHoD build that can do it: on ${targetGame()} the camera still visits ${introOff === 1 ? 'him' : 'them'} at the stage start`);
    if (!elefBuiltIn() && (needs || placeModes(p).some((m) => (p[m].enemies || []).some((e) => e.boss_tag)))) add('info', 'Stage bosses, boss tags and Must be beaten need the game mod Enhanced Level Editor Features (the level asks for it)');
  }
  if (nextChapterOf(p) && !nextChapterRuns()) add('warn', `Next chapter needs a newer OpenHoD: with ${targetGame()} the menus open after this level`);
  if (thingsUsed(p) && !thingsRun()) add('warn', `Things to pick up, throw or break need a newer OpenHoD: ${targetGame()} doesn't start with this level installed`);
  if (p.pick_up_things !== true && (p.custom_enemies || []).some(ceThing)) add('info', 'It has objects, but nobody can pick them up: tick "Players can pick up things" in Level settings if they should');
  if (p.skeletons_go_on === true && !skeletonsRun()) add('warn', `Skeletons fight on needs a newer OpenHoD: ${targetGame()} doesn't start with this level installed`);
  if (bossRoomsOf(p).length) {   // boss rooms (OpenHoD only)
    bossRoomsOf(p).forEach((e) => { for (const w of brWarnings(p, e)) add('warn', `Boss room ${e.room}: ${w}`); });
    if (!(S.index.target && S.index.target.boss_rooms)) add('info', 'Boss rooms run only on an OpenHoD build with boss rooms: on any other game their doors stay shut');
    if (bossRoomsOf(p).some((e) => e.survival_camera) && !(S.index.target && S.index.target.survival_camera)) add('info', `Hold the camera in Survival needs a newer OpenHoD: in ${targetGame()} the camera follows the player there`);
  }
  // Enemy-switch groups (ENEMY_GATES.md): each layer's switches and the enemies that list their group
  for (const mode of ['normal', 'hard'].filter((m) => p[m])) {
    const sw = new Set(), en = new Map();
    (p[mode].gimmicks || []).forEach((g) => { if (baseName(fullName(g)) === 'enemySwitch' && switchGroup(g)) sw.add(switchGroup(g)); });
    (p[mode].enemies || []).forEach((e, i) => {
      for (const g of Array.isArray(e.gates) ? e.gates : []) {
        if (!en.has(g)) en.set(g, []);
        en.get(g).push(i);
        const only = (e.y >>> 0) & 0xC000;
        if (only === 0x4000 || only === 0x8000) add('warn', `${e.name}${modeTag(mode)} is in switch group ${g} but placed only in ${only === 0x4000 ? 'co-op' : 'solo'}: in ${only === 0x4000 ? 'solo' : 'co-op'} the group never fires`, { x: xPx(e.x), y: Y(e.y), mode, sel: { kind: 'enemy', i } });
      }
    });
    for (const [g, list] of en) if (!sw.has(g)) add('warn', `Switch group ${g}${modeTag(mode)} has ${list.length} enem${list.length === 1 ? 'y' : 'ies'} but no enemy switch waits for it (set an enemySwitch's Waits for to group ${g})`, { mode, sel: { kind: 'enemy', i: list[0] } });
    for (const g of sw) if (!en.has(g)) add('warn', `An enemy switch${modeTag(mode)} waits for group ${g}, but no enemy is in it: in the game it watches the nearest enemy instead`);
    if ((sw.size || en.size) && !elefBuiltIn()) add('info', `Enemy switch groups${modeTag(mode)} need the game mod Enhanced Level Editor Features (the level asks for it)`);
  }
  // Patrol paths (hodlib/enemypaths.py): each placement's link, its class and, for a walker, how far the path strays
  {
    let linked = false, moved = 0;
    for (const mode of placeModes(p)) {
      const ids = new Set(ptPaths(mode).map((q) => q.id));
      (p[mode].enemies || []).forEach((e, i) => {
        if (e.path === undefined) return;
        const at = { x: xPx(e.x), y: Y(e.y), mode, sel: { kind: 'enemy', i } }, tag = modeTag(mode);
        if (!ids.has(e.path)) { add('error', `${e.name}${tag} is on patrol path ${e.path}, which does not exist`, at); return; }
        linked = true;
        const pc = ptClass(e.name);
        if (!pc.cls) { add('warn', `${e.name}${tag} has a patrol path, but ${pc.why}: it stands as the game places it`, at); return; }
        if (pc.newer) { add('warn', `${e.name}${tag} has a patrol path, but ${pc.newer}: it stands as the game places it`, at); return; }
        moved++;
        const q = ptPaths(mode).find((r) => r.id === e.path);
        if (pc.by === 'ai' && !ptAiSaysPath(customOf(e.name))) add('warn', `${e.name}${tag} has a patrol path, but its AI never says "move path": it won't follow it`, at);
        if (pathInfo().all[pc.cls] === false && q.points.some((a) => Math.abs(a[1] - Y(e.y)) > 64)) {
          add('warn', `${e.name}${tag}: patrol path ${e.path} has points more than 64 px above or below it; a walker follows the path's x only, on its floor`, at);
        }
      });
    }
    // (the game's tables hold 1024 paths and 4096 enemies on paths for every installed chapter together; the Mod Loader
    // leaves out a level that doesn't fit: hodlib/enemypaths.py LEVEL_ROWS)
    if (moved > CAPS.patrol_links) add('warn', `${moved} enemies are on patrol paths: at most ${CAPS.patrol_links} per level, so that several chapters fit in the ${CAPS.all_path_links} ${targetGame()} holds together; past that the Mod Loader may leave this level's paths out`);
    if (linked && !elefBuiltIn()) add('info', 'Patrol paths need the game mod Enhanced Level Editor Features (the level asks for it)');
  }
  for (const mode of placeModes(p)) {
    const pl = p[mode], tag = modeTag(mode);
    // Player starts: standing on something, inside a room, not inside a wall.
    pl.players.forEach((pp, i) => {
      const x = xPx(pp[0]), y = Y(pp[1]), here = cellAt(x, y - 1), at = { x, y, mode, sel: { kind: 'player', i } };
      if (here === null) { add('error', `Player start ${i + 1}${tag} is outside the level`, at); return; }
      if (SOLID.has(here & 0xFF)) add('error', `Player start ${i + 1}${tag} is inside a wall`, at);
      // (in game a player who stops inside a 3-tall stack of top half blocks can't walk or jump out: tried 2026-11-15)
      else if ([1, CELL + 1, 2 * CELL + 1].every((d) => { const c = cellAt(x, y - d); return c !== null && TOP_HALF_BLOCKS.has(c & 0xFF); })) {
        add('warn', `Player start ${i + 1}${tag} is inside a stack of top half blocks (0x23/0x2B): in game the player is stuck there`, at);
      }
      if (!(here >> 8)) add('warn', `Player start ${i + 1}${tag} is outside every room (no camera)`, at);
      for (const b of cameraBands(p)) {
        if (Math.abs((b.axis === 'y' ? y : x) - b.at) <= CAMERA_BAND) add('error', `Player start ${i + 1}${tag} is in the band where the camera jumps (the level is smaller than the game's view)`, at);
      }
      let ground = false;
      for (let dy = 0; dy <= 3 * CELL && !ground; dy += CELL) { const c = cellAt(x, y + dy); ground = c !== null && STANDABLE(c & 0xFF); }
      if (!ground) add('warn', `Player start ${i + 1}${tag} has no floor within 3 cells below`, at);
    });
    // The corner the player's HUD always covers (HUD_W): anything there can't be seen while the camera rests there.
    const underHud = (x, y) => x < HUD_W && y < HUD_H;
    pl.players.forEach((pp, i) => {
      const x = xPx(pp[0]), y = Y(pp[1]);
      if (underHud(x, y - 24)) add('warn', `Player start ${i + 1}${tag} is under the player's HUD (the level's top-left ${HUD_W}×${HUD_H} px: the camera rests there and the portrait and bars cover it)`, { x, y, mode, sel: { kind: 'player', i } });
    });
    pl.enemies.forEach((e, i) => {
      const x = xPx(e.x), y = Y(e.y);
      if (underHud(x, y - 8)) add('warn', `${e.name}${tag} is under the player's HUD (the level's top-left ${HUD_W}×${HUD_H} px): players can't see it there`, { x, y, mode, sel: { kind: 'enemy', i } });
    });
    pl.gimmicks.forEach((g, i) => {
      const x = GY(g.x), y = GY(g.y);
      if ((x || y) && y >= 0 && underHud(x, y)) add('warn', `${baseName(fullName(g))}${tag} is under the player's HUD (the level's top-left ${HUD_W}×${HUD_H} px): players can't see it there`, { x, y, mode, sel: { kind: 'gimmick', i } });
    });
    // Enemies: inside walls, outside rooms (the enemy-slot limit comes from validate()).
    pl.enemies.forEach((e, i) => {
      const x = xPx(e.x), y = Y(e.y), c = cellAt(x, y - 8), at = { x, y, mode, sel: { kind: 'enemy', i } };
      if (c === null) { add('error', `${e.name}${tag} is outside the level`, at); return; }
      if (!(c >> 8)) add('warn', `${e.name}${tag} is outside every room: it never notices players`, at);
      // (game memory read 2026-12-03: these three call findNamedAt for their partners at fixed points of the Fuma DLC stage, every frame, and never leave setup without them; a clone has its own AI)
      if (FUMA_TRIO.includes(baseOf(e.name)) && !(customOf(e.name) || {}).clone && !(customOf(e.name) || {}).own)
        add('warn', `${enemyLabel(e.name)}${tag}: ${FUMA_TRIO_NOTE(baseOf(e.name))}`, at);
      // Inside a wall: 16 px or more deep. (The game lifts an enemy that starts a little inside a floor, and Chapter 1
      // has such spots; armc02 bats hang right under ceilings by design.)
      if (e.name !== 'armc02' && SOLID.has(c & 0xFF)) {
        const above = cellAt(x, y - 24);
        if (above === null || SOLID.has(above & 0xFF)) add('warn', `${e.name}${tag} starts inside a wall`, at);
      }
      if (e.name.length > 16) add('error', `${e.name}${tag}: names are at most 16 characters`, at);
      if (e.name[0] === '@') { if (!customOf(e.name)) add('error', `An enemy${tag} uses a custom enemy type the level does not have (${e.name}): delete it or pick another type`, at); }
      else if (!(S.index.drops || {})[e.name] && !S.index.enemies.some((x) => x.name === e.name)) add('warn', `${e.name}${tag} is not a known enemy (typo or missing DLC?)`, at);
      const wb = baseOf(e.name);
      if (wb === 'x1dr00' && !(c >> 8)) add('error', `${enemyName(e.name)}${tag} is outside every room: he can never wake`, at);
      // Puppet Master (and his copies): his fight starts once a player stands in the room at his own point (vt+16
      // 0x822AD018 compares the rooms at his +0x58/+0x5C and at the player), and his damage handler 0x822AEEA8 refuses
      // hits until then (ai_copies/puppet.md)
      if (wb === 'puppet') {
        const pc = cellAt(x, y);
        if (pc !== null && !(pc >> 8)) add('error', `${enemyName(e.name) || 'Puppet Master'}${tag} is outside every room at his own point (x ${x}, y ${y}): his fight starts only when a player stands in the room there, and until then players' hits do nothing to him, so they can't beat him (paint a room there)`, at);
      }
      // Astarte (and her copies) wakes only when a player is in the room of the floor cell under her (her wake test
      // 0x82266250 reads the map's room at her ground point, game-tested 2026-11-29): a floor in another room (or in
      // none) and she never wakes, nor can she be hit. (Dracula reads his room 60 px above his floor and needs a player
      // within 192 px: no such floor rule for him)
      if (wb === 'asyu' && (c >> 8)) {
        let f = null;
        for (let dy = 0; dy <= 640 && f === null; dy += 8) {   // (the first cell she can stand on: platforms, ledges,
          const h = cellAt(x, y - 8 + dy);                       // slopes and half blocks too, as players do)
          if (h === null) break;
          if (STANDABLE(h & 0xFF)) f = h;
        }
        if (f !== null && (f >> 8) !== (c >> 8)) {
          add('error', `${enemyName(e.name)}${tag} stands in room ${c >> 8}, but the floor under her is in ${(f >> 8) ? 'room ' + (f >> 8) : 'no room'}: ` +
              `she wakes only when a player is in the room of that floor, so she never wakes and can't be hit. Put the floor under her in room ${c >> 8}`, at);
        }
      }
      const fl = asksRoom(e.name) || zombieWalk(e.name) ? floorCell(x, y) : null;
      // (a Hunchback of Mode "rides an eagle" hangs in the air under it: not standing here)
      if (fl && (c >> 8) && asksRoom(e.name) && !(baseOf(e.name) === 'DLL_FCnomi' && (e.flags & 1)) && floorOtherRoom(fl.cx, fl.cy)) {
        add('warn', `${e.name}${tag}${FLOOR_ROOM_NOTE}`, Object.assign({ fix: { kind: 'floorRoom', spots: [fl] } }, at));
      }
      if (fl && zombieWalk(e.name) && zombieStuck(fl.cx, fl.cy)) {
        add('warn', `${e.name}${tag}${THIN_FLOOR_NOTE}`, Object.assign(thickenCells(fl.cx + 1, fl.cy).length ? { fix: { kind: 'thinFloor', spots: [fl] } } : {}, at));
      }
      if (ceIsMod(baseOf(e.name)) && isBossName(e.name) && (c >> 8) && (c >> 8) !== p.boss_room) {
        add('warn', `${enemyName(e.name)}${tag} is the stage's boss (game mod ${ceModTitle(baseOf(e.name))}) but stands in room ${c >> 8}, and the boss room is ` +
            `${p.boss_room ? 'room ' + p.boss_room : 'not set'}: set Boss room to ${c >> 8} in Level settings (the pause map marks it)`, at);
      }
      if (e.name === 'armc02') {   // a bat: it climbs to the first cell solid from below (or the level's top edge) above its spot
        let up = -1;
        for (let dy = 0; dy <= 136 && up < 0; dy += 4) { const h = cellAt(x, y - dy); if (h === null || (h & 0x02)) up = dy; }
        if (up < 0) add('info', `armc02${tag} is a bat that hangs under the first ceiling above it; there is none within 136 px, so it climbs (maybe to the top of the level)`, at);
      }
    });
    pl.spawners.forEach((s, i) => {
      if (s.name[0] === '@' && !customOf(s.name)) add('error', `A spawner${tag} uses a custom enemy type the level does not have (${s.name}): delete it or pick another type`, { x: s.x1, y: Y(s.y1), mode, sel: { kind: 'spawner', i } });
      const at = { x: s.x1, y: Y(s.y1), mode, sel: { kind: 'spawner', i } };
      if ((s.y1 | s.y2) & 0xC000) add('error', `Spawner ${s.name}${tag} is set to co-op or solo only: the game spawns nothing from such a spawner. Select it and press Always in the inspector`, at);
      if (s.x2 < s.x1 || Y(s.y2) < Y(s.y1)) add('warn', `Spawner ${s.name}${tag} has a negative size`, at);
      else if (s.x2 >= p.width * CELL || Y(s.y2) >= p.height * CELL) {
        add('warn', `Spawner ${s.name}${tag} reaches past the level's ${s.x2 >= p.width * CELL ? 'right' : 'bottom'} edge` +
                    (S.compatNotes && S.compatNotes.some((n) => n.spawnerX) ? ' (placed with an earlier editor at twice its x? See the note about spawners)' : ''), at);
      }
      const lim = parseInt((s.params || '00').slice(0, 2), 16), alive = parseInt((s.params || '0000').slice(2, 4), 16);
      if (!alive) add('info', `Spawner ${s.name}${tag} allows 0 alive at once (spawns nothing?)`, at);
      // (its enemies come up anywhere between its sides: a floor in another room counts at any spot, a thin one when all of it is thin)
      if (asksRoom(s.name) || zombieWalk(s.name)) {
        const spots = [];
        for (let cx = Math.max(0, Math.floor(s.x1 / CELL)); cx <= Math.min(p.width - 1, Math.floor(s.x2 / CELL)); cx++) {
          const f = floorCell(cx * CELL + CELL / 2, Y(s.y2));
          if (f) spots.push(f);
        }
        const other = asksRoom(s.name) ? spots.filter((f) => floorOtherRoom(f.cx, f.cy)) : [];
        if (other.length) add('warn', `Spawner ${s.name}${tag}${FLOOR_ROOM_NOTE}`, Object.assign({ fix: { kind: 'floorRoom', spots: other } }, at));
        if (zombieWalk(s.name) && spots.every((f) => thinFloorAt(f.cx, f.cy)) && spots.some((f) => zombieStuck(f.cx, f.cy))) {
          const can = spots.filter((f) => zombieStuck(f.cx, f.cy) && thickenCells(f.cx + 1, f.cy).length);
          add('warn', `Spawner ${s.name}${tag}${THIN_FLOOR_NOTE}`, Object.assign(can.length ? { fix: { kind: 'thinFloor', spots: can } } : {}, at));
        }
      }
      if (lim && alive > lim) add('info', `Spawner ${s.name}${tag}: more alive at once than its total`, at);
    });
    // Gimmicks: doors without triggers, triggers without targets, pickups in walls.
    const g = pl.gimmicks;
    g.forEach((o, i) => {
      const n = baseName(fullName(o)), d = depthOf(o.name), x = GY(o.x), y = GY(o.y), at = { x, y, mode, sel: { kind: 'gimmick', i } };
      if (o.name.length > 16) add('error', `${n}${tag}: names are at most 16 characters`, at);
      const gw = hexWords(o.params || '');
      if ((n === 'moveFloor' || n === 'moveFloor2') && gw.length < 5) add('error', `${n}${tag} has only ${gw.length} setting word(s): the game needs 5 and would count garbage path points (a crash)`, at);
      if (n === 'treasureBox' && gw.length < 4) add('error', `${n}${tag} has only ${gw.length} setting word(s): the game needs 4 and would count garbage loot (a crash)`, at);
      if (n === 'treasureBox' && o.pool) {
        const lp = cpFind(o.pool);
        if (!lp) add('info', `${n}${tag} was linked to a level pool this level does not have (copied from another level?): it keeps its items as its own list`, at);
        else if (!lp.items.length) add('warn', `${n}${tag} uses the level pool ${lp.name}, which has no items: only its game pools can drop`, at);
      }
      if (n === 'treasureBox' && gw.length > 4) {
        const dlcItems = [];
        for (let w = 4; w + 1 < gw.length; w += 2) { const it = S.index.items.find((x) => x.id === gw[w]); if (it && it.package && gw[w + 1]) dlcItems.push(it.name); }
        if (dlcItems.length) add('info', `${n}${tag} holds DLC items (${[...new Set(dlcItems)].slice(0, 4).join(', ')}${dlcItems.length > 4 ? ', …' : ''}): players without that DLC can't get them (the game leaves them out)`, at);
      }
      const modeNeed = Math.max(0, ...(GIMMICK_SPECS[n] || []).filter((f) => f.padFor && f.w < gw.length).map((f) => f.padFor[gw[f.w] >>> 0] || (gw[f.w] ? f.padFor['*'] || 0 : 0)));
      if (modeNeed > gw.length && !(MIN_WORDS[n] > gw.length)) add('error', `${n}${tag} has only ${gw.length} setting word(s): with its settings the game reads ${modeNeed} and takes the rest from whatever follows (garbage values)`, at);
      if (MIN_WORDS[n] && gw.length < MIN_WORDS[n]) add('error', `${n}${tag} has only ${gw.length} setting word(s): the game always reads ${MIN_WORDS[n]} and takes the rest from whatever follows (garbage values)`, at);
      for (const f of (GIMMICK_SPECS[n] || [])) {   // (a divisor: 0 crashes, or gives an invalid angle)
        if (!f.nonzero || f.w >= gw.length || !fieldShown(f, gw) || (f.kind === 'float' ? wordFloat(gw[f.w]) !== 0 : (gw[f.w] | 0) !== 0)) continue;
        add(f.nonzero === 'crash' ? 'error' : 'warn', `${n}${tag}: ${f.label} is 0, and the game divides by it (${f.nonzero === 'crash' ? 'it crashes when it draws' : 'it breaks the angle'})`, at);
      }
      const past = n === 'furiko' && (gw[0] >>> 0) >= 5 ? 'Look' : n === 'gearobj' && (gw[0] | 0) > 25 ? 'Picture' : n === 'cellController' && (gw[0] >>> 0) >= 6 ? 'Cell type' : '';
      if (past) add('warn', `${n}${tag}: ${past} ${gw[0] | 0} reads past the game's table`, at);
      const lay = n === 'opdObject' ? 3 : n === 'attackBreakWall' && gw.length >= 9 ? 7 : -1;
      if (lay >= 0 && lay < gw.length && gw[lay] === 0) add('info', `${n}${tag} draws on the far layer, which does not scroll: in the game it stays at one place on the screen (the map shows it at its stage spot)`, at);
      if (d) {   // (the game links a gimmick under the nearest earlier one exactly one level up, among those that load in the session)
        const par = parentIndex(g, i);
        if (par < 0) add('warn', `${n}${tag} finds no parent: the game links a gimmick under the nearest earlier one exactly one link level up, and stops at a top-level one`, at);
        else if (underBlocks(g, i)) add('warn', `${n}${tag}: the game links it under the last block of the cellController before it (the blocks are level-1 gimmicks made right after it), and a block never sends a signal`, at);
        if (n === 'cellController' && d && cellBlocks(o)) {   // (its blocks are level-1 gimmicks: linked itself, they link under the nearest top-level gimmick before it)
          let top = -1; for (let j = i - 1; j >= 0 && top < 0; j--) if (!depthOf(g[j].name)) top = j;
          if (top >= 0) add('info', `${n}${tag}: its ${cellBlocks(o)} blocks link under ${baseName(fullName(g[top]))} (the game makes them as level-1 gimmicks): they take places among its children and ignore its signals`, at);
        }
        if (par >= 0) {
          const pg = (g[par].flags || 0) & 0xC000, cg = (o.flags || 0) & 0xC000;
          for (const [sess, skip] of [['solo', 0x4000], ['co-op', 0x8000]]) {
            if (cg !== skip && pg === skip) add('warn', `${n}${tag} loads in ${sess} play but its parent ${baseName(fullName(g[par]))} does not: there it links under another gimmick (or none)`, at);
          }
        }
      }
      if (n === 'rotateNeedle' && gw.length < 2) add('error', `${n}${tag} has only ${gw.length} setting word(s): the game needs 2 and would count garbage blades (a crash)`, at);
      if ((n === 'moveFloor' || n === 'moveFloor2') && gw.length >= 5 && moveFloorRuns(g, i)) { const bad = moveFloorRouteProblem(gw); if (bad) add('error', `${n}${tag}: ${bad}`, at); }
      for (const f of (GIMMICK_SPECS[n] || [])) {
        if (f.kind !== 'int' || f.min === undefined || f.w >= gw.length || (gw[f.w] | 0) >= f.min || !fieldShown(f, gw) || (f.nonzero && (gw[f.w] | 0) === 0)) continue;
        add(f.hang ? 'error' : 'warn', `${n}${tag}: ${f.label} is ${gw[f.w] | 0}, below ${f.min} (${f.hang ? 'the game counts it as a huge number and hangs while loading' : 'the game misreads it'})`, at);
      }
      { const ow = ownWallUse(fullName(g[i]), g[i].params);   // (the level's own wall picture: built into its package)
        if (ow && !(ownWalls(ow.kind)[ow.n] || {}).image) add('error', `${n}${tag} uses the level's own picture ${ow.n}, which the level does not have: Install and Play stop there (pick another under Own picture)`, at); }
      if (DOORS.has(n) && !hasSender(g, i) && !scriptMoves(o) && !((TRIG_ACCEPTS[n] || []).includes(521) && hasHitSwitch(g, i))) add('warn', `${n}${tag} has no trigger: it never opens (link ${n === 'eraseWall' ? 'a trigger such as a floor plate' : 'a switch'} to it)`, at);
      if (TRIGGERS.has(n) && n !== 'attackSwitch' && !childrenOf(g, i).length && !scriptMoves(o) && !scriptHearsIt(o)) add('info', `${n}${tag} drives nothing`, at);
      if (n === 'attackSwitch' && !d) add('info', `${n}${tag} drives nothing: it sends its trigger to the gimmick it is linked under`, at);
      if (n === 'setItem') {
        const w = hexWords(o.params || '');
        for (let k = 0; k + 2 < w.length; k += 3) {
          const c = cellAt(w[k] | 0, (w[k + 1] | 0) - 4), it = { x: w[k], y: w[k + 1], mode, sel: at.sel };
          if (c === null) add('warn', `A placed item${tag} is outside the level`, it);
          else if (SOLID.has(c & 0xFF)) add('warn', `A placed item${tag} is inside a wall`, it);
        }
      }
      if (!S.index.gimmicks.some((x) => x.name === n || x.name.startsWith(n))) add('warn', `${n}${tag} is not a known gimmick`, at);
      const w = hexWords(o.params || ''), roomAt = (px, py) => { const h = cellAt(px, py); return h === null ? -1 : h >> 8; };
      if (n === 'moveFloor') {   // its collider lives in the room where the path starts
        const pts = [];
        for (let k = 5; k + 1 < w.length; k += 2) pts.push([(w[k] << 16) >> 16, (w[k + 1] << 16) >> 16]);
        if (pts.length > 1 && new Set(pts.map(([px, py]) => roomAt(px, py + 1))).size > 1) {
          add('warn', `moveFloor${tag}: its path crosses rooms, and it can be stood on only in the room where it starts (moveFloor2 works across rooms)`, { x: pts[0][0], y: pts[0][1], mode, sel: at.sel });
        }
      }
      if (n === 'magnetHook') {   // all hooks are registered in the room of the gimmick's own x/y
        const home = roomAt(x, Math.max(0, y));
        let off = 0, cnt = 0;
        for (let k = 0; k + 1 < w.length; k += 2, cnt++) if (roomAt(w[k] | 0, w[k + 1] | 0) !== home) off++;
        if (off) add('warn', `magnetHook${tag}: ${off} of its ${cnt} hooks are in another room than the gimmick itself, so they can't be grabbed (move it into the hooks' room)`, at);
      }
    });
    const swi = g.findIndex((o) => baseName(fullName(o)) === 'sluiceWater');
    if (swi >= 0) {
      const sel = { kind: 'gimmick', i: swi };
      for (const pool of SLUICE_POOLS) {
        const cx = (pool.x0 + pool.x1) / 2, cy = (pool.y0 + pool.y1) / 2, mid = cellAt(cx, cy), at = { x: cx, y: cy, mode, sel };
        if (mid === null) { add('warn', `Chapter 1's water${tag}: the ${pool.name} lies outside the level`, at); continue; }
        const room = mid >> 8;
        let other = 0, total = 0;
        for (let py = pool.y0 + CELL / 2; py < pool.y1; py += CELL) for (let px = pool.x0 + CELL / 2; px < pool.x1; px += CELL, total++) {
          const h = cellAt(px, py);
          if (h === null || (h >> 8) !== room) other++;
        }
        if (!room) add('warn', `Chapter 1's water${tag}: the middle of the ${pool.name} is outside every room, so the pool is no water at all`, at);
        else if (other) add('warn', `Chapter 1's water${tag}: ${other} of the ${total} cells of the ${pool.name} are not in room ${room} (the room at its middle), so they are not water; give the whole pool that room`, at);
      }
      const sp = parentIndex(g, swi), at = { x: 1248, y: 1488, mode, sel };
      if (sp < 0 || baseName(fullName(g[sp])) !== 'sluice') add('warn', `Chapter 1's water${tag}: sluiceWater must hang under a sluice (switch → sluice → sluiceWater), or nothing drains it`, at);
      else {
        const tp = parentIndex(g, sp), tw = tp >= 0 ? hexWords(g[tp].params || '') : [];
        if (tp < 0) add('info', `Chapter 1's water${tag}: the sluice has no trigger, so the water never drains`, at);
        else if (baseName(fullName(g[tp])) === 'switch' && (tw[1] | 0) && (tw[2] | 0)) add('warn', `Chapter 1's water${tag}: its one-use switch starts on, so its only hit sends "off", which the sluice ignores`, at);
      }
    }
  }
  // Open edges: walkable cells on the level border let players leave the map.
  const open = { left: 0, right: 0, top: 0, bottom: 0 }, walk = (v) => (v >> 8) && !(v & 0xFF);
  const side = (v) => walk(v) || ((v >> 8) && TOP_HALF_BLOCKS.has(v & 0xFF));   // (players walk through top half blocks)
  // (a top half block counts on the left and right edges only where a player fits: 3 cells in a row that let them through)
  const sideOpen = (x, y) => walk(p.hit[y * p.width + x]) || (side(p.hit[y * p.width + x]) && [-2, -1, 0].some((d) =>
    [0, 1, 2].every((k) => y + d + k >= 0 && y + d + k < p.height && side(p.hit[(y + d + k) * p.width + x]))));
  for (let y = 0; y < p.height; y++) {
    if (sideOpen(0, y)) open.left++;
    if (sideOpen(p.width - 1, y)) open.right++;
  }
  for (let x = 0; x < p.width; x++) {
    if (walk(p.hit[x])) open.top++;
    if (walk(p.hit[(p.height - 1) * p.width + x])) open.bottom++;
  }
  for (const [side, n] of Object.entries(open)) if (n) add(side === 'bottom' ? 'warn' : 'info', `${n} open cells on the ${side} edge (players can leave the map there)`);
  // Top half blocks stacked into a wall: in game players walk straight through them from the side (tried 2026-11-15).
  // A column of 2 or more with open space (no floor or wall bits) beside it, in a gap a player fits through (with the
  // open cells above and below it, 3 cells or more); one entry per column run, the first 8 shown.
  const runs = [];
  const halfAt = (x, y) => y >= 0 && y < p.height && TOP_HALF_BLOCKS.has(shapeCheckCode(p, p.hit[y * p.width + x], y * p.width + x));
  const airAt = (x, y) => x >= 0 && x < p.width && y >= 0 && y < p.height && !(p.hit[y * p.width + x] & 3);
  for (let x = 0; x < p.width; x++) {
    for (let y = 0; y < p.height; y++) {
      if (!halfAt(x, y) || halfAt(x, y - 1)) continue;
      let n = 1;
      while (halfAt(x, y + n)) n++;
      let gap = n;
      for (let k = y - 1; airAt(x, k); k--) gap++;
      for (let k = y + n; airAt(x, k); k++) gap++;
      if (n >= 2 && gap >= 3 && [...Array(n).keys()].some((k) => airAt(x - 1, y + k) || airAt(x + 1, y + k))) runs.push({ x, y, n });
    }
  }
  for (const r of runs.slice(0, 8)) {
    add('warn', `${r.n} top half blocks (0x23/0x2B) stacked at cell ${r.x},${r.y} are no wall: in game players walk straight through them from the side${r.n >= 3 ? ', and a player who stops inside 3 of them is stuck' : ''} (use Solid or bottom half blocks)`,
      { x: r.x * CELL + CELL / 2, y: r.y * CELL + r.n * CELL / 2 });
  }
  if (runs.length > 8) add('warn', `… and ${runs.length - 8} more stacks of top half blocks used as walls`);
  const cues = new Set(S.index.music.concat((S.index.custom_music || []).map((t) => t.cue),
    (S.index.music_packs || []).map((t) => t.cue)));   // shipped + imported tracks + installed music packs
  const noCue = (c) => (/^BGM_0(0[1-9]|1[0-2])$/.test(c) ? "is the game's menu music and no level can play it: choose another (BGM_1_1 plays instead, for a boss the stage's music, in a zone nothing)" : 'is not installed');
  for (const k of ['bgm', 'bgm_boss']) if (p[k] && !cues.has(p[k])) add('warn', `Music cue ${p[k]} ${noCue(p[k])}`);
  for (const k of ['bgm', 'bgm_boss']) {   // a track too large for the stock game's sound memory (hodlib/music.py heap_note)
    const t = p[k] && (S.index.custom_music || []).find((x) => x.cue === p[k]);
    if (t && /game mod/.test(t.warning || '')) add('warn', `${k === 'bgm' ? 'Stage' : 'Boss'} music "${t.title}": ${t.warning}`);
    const big = p[k] && (S.index.music_big || {})[p[k]];   // (one of the game's own)
    if (big) add('warn', `${k === 'bgm' ? 'Stage' : 'Boss'} music ${p[k]}: ${big.note}`);
  }
  mzZones().forEach((q, i) => {   // music zones
    const at = { x: q.x + q.w / 2, y: q.y + q.h / 2 };
    if (!cues.has(q.cue)) add('warn', `Music zone ${i + 1}: track ${q.cue} ${noCue(q.cue)}`, at);
    if (q.x + q.w > p.width * CELL || q.y + q.h > p.height * CELL) add('warn', `Music zone ${i + 1} reaches past the edge of the level`, at);
  });
  for (const cue of new Set(mzZones().map((q) => q.cue))) {
    if (cue === p.bgm || cue === p.bgm_boss) continue;   // (warned about above)
    const t = (S.index.custom_music || []).find((x) => x.cue === cue);
    if (t && /game mod/.test(t.warning || '')) add('warn', `Music zone track "${t.title}": ${t.warning}`);
    const big = (S.index.music_big || {})[cue];
    if (big) add('warn', `Music zone track ${cue}: ${big.note}`);
  }
  const order = { error: 0, warn: 1, info: 2 };
  return out.sort((a, b) => order[a.sev] - order[b.sev]);
}
// One line per cause: the same problem at several places (six player starts without a floor, on Normal and Hard) is one
// row with its places behind it. -> [{sev, msg, items: [index in list]}] in the list's order; a problem that is not at an
// object of the level, or stands alone, keeps its own words.
function checkCauses(list) {
  const out = [], by = new Map();
  list.forEach((it, k) => {
    const [who, rest] = checkSubject(it), key = who && `${it.sev}|${it.sel.kind}|${rest}`;
    const g = key && by.get(key);
    if (g) { g.items.push(k); if (g.who !== who) g.who = { enemy: 'An enemy', gimmick: 'A gimmick', spawner: 'A spawner' }[it.sel.kind] || who; return; }
    const c = { sev: it.sev, msg: it.msg, who, rest, items: [k] };
    out.push(c);
    if (key) by.set(key, c);
  });
  for (const c of out) if (c.items.length > 1) c.msg = c.who + c.rest;
  return out;
}
// What a problem is about, and the rest of its words: ["A player start", " is outside every room (no camera)"].
function checkSubject(it) {
  const s = it.sel, pl = s && it.mode && S.project[it.mode];
  if (!pl) return ['', it.msg];
  const o = s.kind === 'enemy' ? (pl.enemies || [])[s.i] : s.kind === 'gimmick' ? (pl.gimmicks || [])[s.i] : s.kind === 'spawner' ? (pl.spawners || [])[s.i] : null;
  const names = s.kind === 'player' ? [`Player start ${s.i + 1}`] : !o ? [] : s.kind === 'spawner' ? [`Spawner ${o.name}`]
    : s.kind === 'gimmick' ? [baseName(fullName(o))] : [enemyLabel(o.name), enemyName(o.name), o.name];
  const tag = modeTag(it.mode), n = names.find((x) => x && it.msg.startsWith(x + tag));
  return n ? [s.kind === 'player' ? 'A player start' : n, it.msg.slice((n + tag).length)] : ['', it.msg];
}
function checkPlace(it) {   // a place in a cause's list: "Player start 3 · Hard"
  const s = it.sel, pl = S.project[it.mode], o = s.kind === 'enemy' ? pl.enemies[s.i] : s.kind === 'gimmick' ? pl.gimmicks[s.i] : s.kind === 'spawner' ? pl.spawners[s.i] : null;
  return `${s.kind === 'player' ? `Player start ${s.i + 1}` : s.kind === 'gimmick' ? baseName(fullName(o)) : enemyLabel(o.name)} · ${modeWord(it.mode)}`;
}
const checkOpen = new Set();   // (the causes whose places are shown, by their words)
function renderCheck() {
  if (!S.project || !S.index) return;
  const list = checkLevel(), causes = checkCauses(list), n = { error: 0, warn: 0, info: 0 };
  for (const c of causes) n[c.sev]++;
  $('check-count').textContent = n.error + n.warn || '';
  $('check-count').classList.toggle('warn', !n.error && !!n.warn);
  $('check-summary').textContent = `${n.error} errors · ${n.warn} warnings · ${n.info} notes`;
  if ($('check-panel').classList.contains('hidden')) return;
  const where = (it) => it.x !== undefined ? `<span class="where">${it.x},${it.y}</span>` : '';
  $('check-list').innerHTML = list.length ? causes.map((c, i) => {
    const it = list[c.items[0]], many = c.items.length > 1, open = many && checkOpen.has(c.sev + c.msg);
    return `<li data-k="${c.items[0]}"${many ? ` data-c="${i}" class="cause" title="Click to ${open ? 'hide' : 'show'} the places"` : ''}><span class="sev ${c.sev}"></span><span>${esc(c.msg)}</span>
      ${it.spawnerX ? '<button type="button" class="spx-ok" title="Mark this level\'s spawners as checked: the note goes away, and the next save keeps that">Spawners checked</button>' : ''}
      ${c.items.some((k) => list[k].fix) ? ((f) => `<button type="button" class="spx-ok chk-fix" data-fix="${i}" title="${esc(f.title)}">${esc(f.label)}</button>`)(CHECK_FIXES[c.items.map((k) => list[k].fix).find((f) => f).kind]) : ''}
      ${many ? `<span class="where">${c.items.length} places ${open ? '▾' : '▸'}</span>` : where(it)}</li>` +
      (open ? c.items.map((k) => `<li data-k="${k}" class="place"><span>${esc(checkPlace(list[k]))}</span>${where(list[k])}</li>`).join('') : '');
  }).join('')
    : '<li><span class="sev info"></span><span>No problems found.</span></li>';
  $('check-list').onclick = (e) => {
    const mend = e.target.closest('.chk-fix');
    if (mend) { checkMend(causes[+mend.dataset.fix].items.map((k) => list[k].fix).filter((f) => f)); return; }   // (every place of the line)
    if (e.target.closest('.spx-ok:not(.chk-fix)')) {   // the older-editor spawner note: the player has checked them
      S.project.spawner_x = 'px'; S.compatNotes = S.compatNotes.filter((n) => !n.spawnerX);
      touch(); status('Spawners marked as checked: save the level to keep that'); renderCheck(); draw();
      return;
    }
    const li = e.target.closest('li[data-k]');
    if (!li) return;
    if (li.dataset.c) {   // (a cause: its places open or close; opening also goes to the first one)
      const c = causes[+li.dataset.c], key = c.sev + c.msg, was = checkOpen.delete(key);
      if (!was) checkOpen.add(key);
      const at = $('check-list').scrollTop;
      renderCheck(); $('check-list').scrollTop = at;
      if (was) return;
    }
    const it = list[+li.dataset.k];
    S.multi = [];
    if (it.mode && it.mode !== S.mode) { S.mode = it.mode; $('sel-mode').value = it.mode; S.sel = null; S.linkFrom = null; renderScript(); }
    if (it.x !== undefined) { S.ox = it.x - view.width / S.zoom / 2; S.oy = it.y - view.height / S.zoom / 2; }
    if (it.sel && kindVisible(it.sel.kind)) { setLayer(KIND_LAYER[it.sel.kind]); S.sel = it.sel; }
    showProps(); draw();
  };
}
let exporting = null;
function exportLevel(checked) {   // one install at a time: a second click waits for (and reuses) the first
  if (playCopy.busy) { status('Play is starting the game: wait until the stage is up', true); return Promise.resolve(false); }
  if (!exporting) {
    $('btn-export').disabled = $('btn-play').disabled = true;
    exporting = exportLevelOnce(checked === true).finally(() => { exporting = null; $('btn-export').disabled = false; $('btn-play').disabled = !!playCopy.busy; });
  }
  return exporting;
}
// what: the button pressed ("Play anyway?"), so the question names what the player asked for. difficulty: Play's; on
// Normal it leaves out what is only about Hard (the level check still lists it).
function confirmProblems(what = 'Install', difficulty = '') {
  const problems = validate().filter((t) => difficulty !== 'normal' || !/^hard mode has only |^Hard enemies are no stronger /.test(t)), more = problems.length - 12;
  return !problems.length || confirm(what + ' anyway? The level check found:\n\n- ' + problems.slice(0, 12).join('\n- ') +
    (more > 0 ? `\n- and ${more} more (✓ in the top bar lists them all)` : ''));
}
async function exportLevelOnce(checked) {
  if (!S.project) return false;
  if (!checked && !confirmProblems()) return false;
  status('Installing…');
  const proj = S.project;
  try {
    await save();
    if (S.project !== proj) throw new Error('another level was opened meanwhile: install again');
    if (!await ceReadyLevel()) return false;
    if (S.project !== proj) throw new Error('another level was opened meanwhile: install again');
    // Through the mod loader, which picks the chapter (the one it had, or the first free one) and package number.
    const r = await api('/api/install', { method: 'POST', body: JSON.stringify(serializeProject()) });
    const warn = r.result.warnings || [];
    status(`Installed as chapter ${r.result.chapter} (package ${r.result.package}); the mod loader lists it` +
           ((r.result.needs_hodmods || []).some((h) => h === 'collision-shapes' || h === 'hidden-warp') && !elefBuiltIn() ? ' (it needs the Enhanced Level Editor Features game mod: turn it on in the Mod Loader\'s Mods list)' : '') +
           (r.result.removed.length ? `; removed its earlier install ${r.result.removed.join(', ')}` : '') +
           (warn.length ? '. ' + warn.join(' ') : '') + (S.saveNote ? '. Note: ' + S.saveNote : ''), warn.length > 0 || !!S.saveNote);
    S.index = await api('/api/index');
    updateLevelInfo();
    return true;
  } catch (e) { status('Install failed: ' + e.message, true); return false; }
}
let launching = false;
async function play() {
  if (!S.project) { status('No level is open: make one with New, or open one (Open…), first', true); return; }
  if (launching || exporting) return;
  if (!confirmProblems('Play', playOptions().difficulty)) return;   // asked before anything happens: "no" leaves a running game alone
  launching = true; $('btn-play').disabled = true;
  try {
    await save();   // may ask about replacing another level: answer before the game is closed
    if (!await ceReadyLevel()) return;
    await playCopy({}, 'the level');
  } catch (e) { status('Play failed: ' + e.message, true); } finally { launching = false; $('btn-play').disabled = !!exporting; }
}
async function refreshProjects() {
  const r = await api('/api/projects');
  const sel = $('sel-project');
  S.projectNames = r.projects; S.projectSaved = r.saved || {};
  if (S.draftOffer) draftText();   // (a save may have made the offered draft the older one)
  sel.innerHTML = '<option value="">Open…</option>' + r.projects.map((n) => `<option value="${esc(n)}">${esc(n)}</option>`).join('') +
    (r.unusable || []).map((n) => `<option disabled>${esc(n)} (rename the file: letters, digits, spaces, _ - ( ), up to 64)</option>`).join('');
  $('l-far-image').innerHTML = '<option value="">(none)</option>' + r.assets.map((n) => `<option value="${esc(n)}">${esc(n)}</option>`).join('');
  if (S.project) {
    const v = (S.project.far_image || '').split('/').pop();
    $('l-far-image').value = v;
    if ($('l-far-image').value !== v) {
      $('l-far-image').insertAdjacentHTML('afterbegin', `<option value="${esc(v)}" data-missing>${esc(v)} (missing)</option>`);
      $('l-far-image').value = v;
    }
  }
}

// ---------------------------------------------------------------- wiring
const NO_DLC = 'Play, Test here, Install and Export chapter need at least one official DLC installed in the game (any of them; ' +
  'they copy its package header): none was found. Building and saving levels works, and so does Export share pack.';
const noDlc = () => S.index.dlc_header_why || NO_DLC;   // (what the server says it needs: OpenHoD only wants its first start)
async function init() {
  const tok0 = S.openToken || 0;   // a level opened or created while starting up wins over the last one
  S.index = await api('/api/index');
  setCaps(S.index.caps);   // (an OpenHoD build's higher caps)
  if (S.index.target && S.index.target.note) status(S.index.target.note, true);   // (the Mod Loader is set to another game)
  // (a Play's save the editor put back at its start: its last Play ended without that, the editor having closed)
  api('/api/play/status?notes=1', { method: 'POST', body: '{}' })
    .then((st) => { if (st && st.save_notes && st.save_notes.length) status(st.save_notes.join(' · '), true); }).catch(() => {});
  if (S.index.version && document.querySelector('#top .logo')) document.querySelector('#top .logo').title = 'HoD Map Editor ' + S.index.version;
  if (S.index.dlc_header === false) for (const id of ['btn-play', 'btn-test', 'btn-export', 'btn-chapter-export']) if ($(id)) $(id).title = noDlc();
  loadSpriteIndex(); loadGimmickSprites();
  ceLoadLib();   // (the enemy library: the level check looks at its clones' modules)
  S.enemyCost = await fetch('/static/enemy_costs.json').then((r) => r.json()).catch(() => null);
  const stageOpt = (s) => `<option value="${s.key}">${esc(stageLabel(s))} (${s.key})</option>`;
  $('src-stage').innerHTML = stageGroups(S.index.stages, stageOpt);
  $('n-from').innerHTML = '<option value="">An empty level</option>' +
    stageGroups(S.index.stages, (s) => `<option value="${s.key}">A copy of ${esc(stageLabel(s))} (${s.key})</option>`);
  $('l-far').innerHTML = stageGroups(S.index.stages.filter((s) => s.has_far), stageOpt);
  $('l-str-from').innerHTML = '<option value="">Set both from a chapter…</option>' + stageGroups(S.index.stages, stageOpt);
  // Label each cue with the chapters that use it ("Ch 3 stage", "Ch 3 boss").
  const uses = {};
  for (const st of S.index.stages) {
    (uses[st.def.bgm] = uses[st.def.bgm] || []).push(`Ch ${st.def.chapter} stage`);
    (uses[st.def.bgm_boss] = uses[st.def.bgm_boss] || []).push(`Ch ${st.def.chapter} boss`);
  }
  S.musicUses = uses;
  fillMusicSelects();
  const pk = [...new Set(S.index.stages.map((s) => s.package))].sort((a, b) => a - b);
  $('cat-pkg').innerHTML = '<option value="">All packages</option>' + pk.map((n) => `<option value="${n}">${pkgName(n)}</option>`).join('');
  renderCatalog();
  renderPhysicsPalette();
  await refreshCustomTilesets();
  await refreshProjects();
  resize();
  loadSource($('src-stage').value);
  const last = localStorageGet('hod-last-project');
  if ((S.openToken || 0) !== tok0) { /* the user already opened or created a level */ }
  else if (last && [...$('sel-project').options].some((o) => o.value === last)) await openNamed(last);
  else {
    status('Create a level with New, or open a saved one');
    if (!localStorageGet('hod-seen-help')) { $('dlg-help').showModal(); localStorageSet('hod-seen-help', '1'); }
  }
  if (S.index.dlc_header === false) status(noDlc(), true);
  if (S.index.prunes_dlc) status('Note: ' + S.index.prune_note + '.', /can't be written/.test(S.index.prune_note));
  await draftList();
  draftOffer();
  S.ready = true;   // (the in-page tests wait for this)
}
function localStorageGet(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
function localStorageSet(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* private mode */ } }
function localStorageRemove(k) { try { localStorage.removeItem(k); } catch (e) { /* private mode */ } }
async function openNamed(name) {
  const token = (S.openToken || 0) + 1, edits0 = S.edits;
  let fileId = '', stamp = '';
  S.openToken = token;
  try {
    const r = await fetch('/api/project?name=' + encodeURIComponent(name));
    if (!r.ok) throw new Error((r.status === 400 && (await r.json().catch(() => ({}))).error) || 'HTTP ' + r.status);
    stamp = r.headers.get('X-Level-Stamp') || '';   // (the file as it is now: a save asks when it changed meanwhile)
    const json = await r.json();
    if (S.openToken !== token) return;   // another level was picked (or created) meanwhile
    if (S.edits !== edits0 && !confirmDiscard()) { $('sel-project').value = S.savedAs || ''; return; }   // edited while it was loading
    json.name = name;   // (a file copied in Explorer keeps the original's name inside: save to this file)
    fileId = json.id || '';   // the id in the file, before a copy gets a new one (a rename removes that file)
    await openProject(json, { name, id: fileId, stamp });
  } catch (e) {
    if (S.openToken === token) status(`Could not open ${name}: ${e.message}`, true);
    return;
  }
  if (S.openToken !== token) return;
  localStorageSet('hod-last-project', name);
  $('sel-project').value = name;
  if (S.partsBack) {   // (filled in from the player's game just now: to be saved)
    S.dirty = true; $('btn-save').classList.add('dirty');
    status(`${name}: the parts of ${S.partsBack} are here now and were filled in. Save the level to keep them`);
  } else if (levelLacks(S.project)) status(`${name}: ${levelLacks(S.project)} are missing here, their places are empty`, true);
}

// ---------------------------------------------------------------- music zones
// Places in the level where the music changes when a player walks in (tools/hodlib/musiczones.py; in the game, the
// built-in game mod Enhanced Level Editor Features, until 2026-12-06 "music-zones": docs/research/MUSIC_SWITCH.md). project.music_zones: [{x, y, w, h, cue}] in stage
// pixels, drawn on the Music zones layer (key 9) on whole 16 px cells. The last one listed counts where zones overlap.
S.mzSel = null;   // the selected zone's index on the Music zones layer
function mzZones() { return S.project && Array.isArray(S.project.music_zones) ? S.project.music_zones : []; }
function mzSet(list) { if (list.length) S.project.music_zones = list; else delete S.project.music_zones; }   // (none: the key goes)
function mzAt(pt) {
  const zs = mzZones();
  for (let i = zs.length - 1; i >= 0; i--) { const q = zs[i]; if (pt.x >= q.x && pt.x < q.x + q.w && pt.y >= q.y && pt.y < q.y + q.h) return i; }
  return -1;
}
function mzCorner(pt) {   // the zone whose bottom-right corner handle is under pt (the selected one first)
  const zs = mzZones(), r = 7 / S.zoom, near = (i) => zs[i] && Math.abs(pt.x - (zs[i].x + zs[i].w)) <= r && Math.abs(pt.y - (zs[i].y + zs[i].h)) <= r;
  if (S.mzSel != null && near(S.mzSel)) return S.mzSel;
  for (let i = zs.length - 1; i >= 0; i--) if (near(i)) return i;
  return -1;
}
function mzTitle(cue) {
  const t = ((S.index && S.index.custom_music) || []).find((x) => x.cue === cue) || ((S.index && S.index.music_packs) || []).find((x) => x.cue === cue);
  return t ? t.title : cue;
}
function zoneDown(pt, e) {
  if (e.button !== 0) return;
  if (S.locked.has('music')) { status('The Music zones layer is locked', true); return; }
  const p = S.project, zs = mzZones(), corner = mzCorner(pt), at = corner >= 0 ? -1 : mzAt(pt);
  if (corner >= 0 || at >= 0) {   // resize at the corner, or move (the undo step starts with the first real change)
    S.mzSel = corner >= 0 ? corner : at;
    const q = zs[S.mzSel];
    drag = corner >= 0 ? { zone: 'size', i: corner } : { zone: 'move', i: at, dx: pt.x - q.x, dy: pt.y - q.y };
    renderZoneList(); draw();
    return;
  }
  if (pt.x < 0 || pt.y < 0 || pt.x >= p.width * CELL || pt.y >= p.height * CELL) { status('Draw music zones inside the level', true); return; }
  if (zs.length >= CAPS.music_zones) { status(`A level has at most ${CAPS.music_zones} music zones on ${targetGame()}`, true); return; }
  const cue = $('mz-track').value;
  if (!cue) { status('Pick the track new zones play on the left first', true); return; }
  snapshot();
  const x = Math.floor(pt.x / CELL) * CELL, y = Math.floor(pt.y / CELL) * CELL, list = zs.slice();
  list.push({ x, y, w: CELL, h: CELL, cue });
  mzSet(list);
  S.mzSel = list.length - 1;
  drag = { zone: 'new', i: S.mzSel, x0: x, y0: y, snapped: true };
  renderZoneList(); draw();
}
function zoneDrag(pt) {
  const p = S.project, W = p.width * CELL, H = p.height * CELL, q = mzZones()[drag.i];
  if (!q) return;
  const snap = (v) => Math.round(v / CELL) * CELL, clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  let nz;
  if (drag.zone === 'move') nz = { x: clamp(snap(pt.x - drag.dx), 0, Math.max(0, W - q.w)), y: clamp(snap(pt.y - drag.dy), 0, Math.max(0, H - q.h)) };
  else if (drag.zone === 'size') nz = { w: Math.max(CELL, clamp(snap(pt.x), 0, W) - q.x), h: Math.max(CELL, clamp(snap(pt.y), 0, H) - q.y) };
  else {   // a new zone: from the cell it started in to the cell under the mouse, either way
    const cx = clamp(Math.floor(pt.x / CELL) * CELL, 0, W - CELL), cy = clamp(Math.floor(pt.y / CELL) * CELL, 0, H - CELL);
    nz = { x: Math.min(drag.x0, cx), y: Math.min(drag.y0, cy), w: Math.abs(cx - drag.x0) + CELL, h: Math.abs(cy - drag.y0) + CELL };
  }
  if (Object.keys(nz).every((k) => q[k] === nz[k])) return;
  if (!drag.snapped) { snapshot(); drag.snapped = true; } else touch();
  Object.assign(q, nz);
  status(`Music zone ${drag.i + 1}: ${q.w / CELL}×${q.h / CELL} cells at ${q.x},${q.y}`);
}
function mzDelete(i) {
  if (S.locked.has('music')) { status('The Music zones layer is locked', true); return; }
  if (!mzZones()[i]) return;
  snapshot();
  const list = mzZones().slice();
  list.splice(i, 1);
  mzSet(list);
  S.mzSel = null;
  renderZoneList(); draw();
  status(`Music zone ${i + 1} deleted`);
}
function drawZones(ctx, z) {
  const zs = mzZones();
  if (!zs.length || !layerVisible('music')) return;
  const on = S.layer === 'music';
  ctx.save();
  ctx.font = `${12 / z}px sans-serif`;
  zs.forEach((q, i) => {
    const sel = on && i === S.mzSel;
    ctx.fillStyle = sel ? 'rgba(76,201,224,.30)' : on ? 'rgba(76,201,224,.18)' : 'rgba(76,201,224,.10)';
    ctx.fillRect(q.x, q.y, q.w, q.h);
    ctx.strokeStyle = sel ? '#fff' : '#4cc9e0'; ctx.lineWidth = (sel ? 2 : 1.5) / z;
    ctx.setLineDash(on ? [] : [6 / z, 4 / z]);
    ctx.strokeRect(q.x, q.y, q.w, q.h);
    if (z >= 0.25) {
      ctx.save(); ctx.beginPath(); ctx.rect(q.x, q.y, q.w, q.h); ctx.clip();
      ctx.fillStyle = '#c8f4fb'; ctx.fillText(`♪ ${i + 1} ${mzTitle(q.cue)}`, q.x + 3 / z, q.y + 13 / z);
      ctx.restore();
    }
    if (on) { const r = (sel ? 5 : 3) / z; ctx.fillStyle = sel ? '#fff' : '#4cc9e0'; ctx.fillRect(q.x + q.w - r, q.y + q.h - r, 2 * r, 2 * r); }
  });
  ctx.restore();
}
function renderZoneList() {
  const ul = $('mz-list');
  if (!ul) return;
  const zs = mzZones();
  if (S.mzSel != null && !zs[S.mzSel]) S.mzSel = null;
  const opts = $('mz-track').innerHTML;
  ul.innerHTML = zs.length ? zs.map((q, i) => `<li data-i="${i}" class="${i === S.mzSel ? 'active' : ''}" style="flex-wrap:wrap">
      <span class="item">Zone ${i + 1}<span class="muted small" style="margin-left:6px">${Math.round(q.w / CELL)}×${Math.round(q.h / CELL)} cells</span></span>
      <button type="button" class="icon" data-frame="${i}" title="Show this zone"><svg class="ic sm"><use href="#i-fit"/></svg></button>
      <button type="button" class="icon danger" data-del="${i}" title="Delete this zone (Delete)"><svg class="ic sm"><use href="#i-trash"/></svg></button>
      <select data-cue="${i}" title="The track this zone plays" style="width:100%">${opts}</select></li>`).join('')
    : '<li class="muted small"><span class="item">No zones yet: drag on the map to draw one</span></li>';
  zs.forEach((q, i) => {
    const sel = ul.querySelector(`[data-cue="${i}"]`);
    sel.value = q.cue;
    if (sel.value !== q.cue) {   // a track not installed here: kept, marked
      sel.insertAdjacentHTML('afterbegin', `<option value="${esc(q.cue)}">${esc(q.cue)} (missing)</option>`);
      sel.value = q.cue;
    }
  });
  ul.onclick = (e) => {
    const d = e.target.closest('[data-del]'), f = e.target.closest('[data-frame]'), li = e.target.closest('li[data-i]');
    if (d) { mzDelete(+d.dataset.del); return; }
    if (!li || e.target.closest('select')) return;
    S.mzSel = +li.dataset.i;
    if (f) {   // frame the zone on the map
      const q = zs[S.mzSel];
      setZoom(Math.min(view.width / q.w, view.height / q.h) * 0.6, false);
      S.ox = q.x + q.w / 2 - view.width / S.zoom / 2; S.oy = q.y + q.h / 2 - view.height / S.zoom / 2;
    }
    renderZoneList(); draw();
  };
  ul.onchange = (e) => {
    const sel = e.target.closest('[data-cue]'), q = sel && mzZones()[+sel.dataset.cue];
    if (!q) return;
    if (S.locked.has('music')) { status('The Music zones layer is locked', true); renderZoneList(); return; }
    snapshot();
    q.cue = sel.value;
    S.mzSel = +sel.dataset.cue;
    renderZoneList(); draw();
  };
  $('cnt-music').textContent = zs.length || '';
}

// ---------------------------------------------------------------- patrol paths
// Paths placed enemies walk or fly (tools/hodlib/enemypaths.py; docs/research/ENEMY_PATROL_PATHS.md). Each placement layer
// (project.normal / project.hard) holds "paths": [{id from 1, name?, points [[x, y]...] (2 or more, plain stage pixels), mode
// loop|pingpong|once, speed px/s 1-480, pause s 0-10, resume}] (the key is left out when empty); an enemy placement
// holds "path": id (a path of the same layer). Drawn on the Paths layer (key 0) with the Patrol path tool.
const PT_ID_MAX = 999999999;   // (as hodlib/enemypaths.py MAX_ID; a path's points: CAPS.path_points)
S.ptSel = null;   // {id, k}: the selected path and its selected point (k null: the whole path)
S.ptAdd = null;   // id of the path new clicks add points to
// The class a path moves for a placement name (hodlib/enemypaths.py path_class and path_by): {cls, by} or {why}. by
// "hook": a stock class of pathInfo().all, or an Enemy Maker copy "@<id>" of one whose AI keeps the class's own (the HoD
// proxy moves it while the class is idle); "ai": a copy of any base-game enemy (not a boss) with an AI, which follows
// the path when its AI says `move path`; "script": a game mod's enemy ("mod:..."), whose script follows it with
// hod.enemy_path. Never an enemy made from scratch or a copy made a boss; a copy of a DLC enemy the same way (a
// boss's never). newer: what to say when these tools can, but the game they are set to can't
function ptClass(name) {
  const info = pathInfo(), has = (n) => Object.prototype.hasOwnProperty.call(info.all, n);
  const list = () => info.moved.map((n) => ENEMY_NAMES[n] || n).join(', ');
  const hook = (cls, ok) => (ok ? { cls, by: 'hook' } : { cls, by: 'hook', newer: `${targetGame()} can't move this enemy along a path (a newer OpenHoD can)` });
  if (has(name)) return hook(name, info.moved.includes(name));
  if (info.why[name]) return { why: `a path can't move this enemy: ${info.why[name]}` };
  if (typeof name !== 'string' || !name.startsWith('@')) return { why: `a path can't move this enemy (only ${list()}; Enemy Maker copies of them; copies of base-game enemies whose AI says "move path"; game mods' scripted enemies)` };
  const ce = ((S.project && S.project.custom_enemies) || []).find((c) => c && '@' + c.id === name);
  if (!ce) return { why: "its Enemy Maker enemy isn't in this level" };
  const base = String(ce.base || '');
  if (ce.boss === true || (ce.clone && ce.clone.boss === true)) return { why: "this Enemy Maker copy is made a boss: bosses don't follow paths" };
  if (base.startsWith('mod:')) return { cls: '*', by: 'script' };
  const mode = ce.ai && typeof ce.ai === 'object' ? ce.ai.mode || 'original' : 'original';
  if (base.startsWith('DLL_') && !ce.own) {
    const scripted = mode === 'replace' || mode === 'extend';
    if (!has(base) && (!scripted || !(info.scripts || []).includes(base))) return { why: `a path can't move this Enemy Maker copy: ${info.why[base] || 'it never leaves its place'}` };
    if (!has(base) || mode === 'replace') {   // (its script follows the path)
      return info.moved.includes('DLL_FCnomi') ? { cls: base, by: 'ai' } : { cls: base, by: 'ai', newer: `${targetGame()} can't move this enemy along a path (a newer OpenHoD can)` };
    }
    return hook(base, info.dlc_copies && info.moved.includes(base) && (mode === 'original' || info.moved.includes('DLL_PSanfauglir')));
  }
  if (ce.clone || ce.own) return { why: "a path can't move this Enemy Maker enemy: enemies made from scratch run their AI in their own module, which has no paths" };
  if (has(base) && mode !== 'replace') return { cls: base, by: 'hook' };
  if (ceIsBaseGame(base) && !MINI_BASE_GAME.includes(base) && (mode === 'replace' || mode === 'extend')) return { cls: base, by: 'ai' };
  return { why: `a path can't move this Enemy Maker copy: a copy of ${list()} follows a path by itself, a copy of another base-game enemy only with an AI that says "move path"` };
}
// Does an Enemy Maker enemy's AI say `move path` (a script line, or a rule-list / state-machine action)
function ptAiSaysPath(ce) {
  const ai = ce && ce.ai;
  if (!ai || typeof ai !== 'object') return false;
  const lv = ai.level || 'rules';   // (only its active kind counts, as enemyai.check reads it)
  if (lv === 'lua') return typeof ai.lua === 'string' && /\bme:follow_path\b/.test(ai.lua);
  if (lv === 'script') return typeof ai.script === 'string' && /^\s*move\s+path\b/m.test(ai.script);
  return /"mode":"path"/.test(JSON.stringify((lv === 'graph' ? ai.graph : lv === 'timeline' ? ai.timeline : ai.rules) || null));   // (timeline: a move block's mode "path")
}
const ptCan = (name) => { const c = ptClass(name); return !!c.cls && !c.newer; };
function ptPaths(m) { const l = S.project && S.project[m || S.mode]; return l && Array.isArray(l.paths) ? l.paths : []; }
function ptById(id, m) { return ptPaths(m).find((q) => q.id === id) || null; }
// Does the level have an enemy linked to a path of its own layer (what makes it format 10)
function ptUsed(p) {
  return placeModes(p).some((m) => { const l = p[m], ids = new Set((Array.isArray(l.paths) ? l.paths : []).map((q) => q && q.id)); return (l.enemies || []).some((e) => e.path !== undefined && ids.has(e.path)); });
}
// A layer from a file: every path made well-formed (as hodlib/enemypaths.clean_path), the enemies' links to paths that
// are not there dropped
function ptClean(m) {
  const num = (v) => typeof v === 'number' && Number.isFinite(v), seen = new Set(), out = [];
  for (const q of Array.isArray(m.paths) ? m.paths : []) {
    if (!q || typeof q !== 'object' || !Number.isInteger(q.id) || q.id < 1 || q.id > PT_ID_MAX || seen.has(q.id)) continue;
    const pts = (Array.isArray(q.points) ? q.points : []).filter((a) => Array.isArray(a) && a.length === 2 && num(a[0]) && num(a[1]))
      .map((a) => [Math.round(a[0]), Math.round(a[1])]).filter((a) => a[0] >= -4096 && a[0] <= 65535 && a[1] >= -4096 && a[1] <= 65535);
    if (pts.length < 2) continue;
    seen.add(q.id);
    const o = { id: q.id };
    if (typeof q.name === 'string' && q.name.trim()) o.name = q.name.trim().slice(0, 24);
    o.points = pts;
    o.mode = ['loop', 'pingpong', 'once'].includes(q.mode) ? q.mode : 'pingpong';
    o.speed = Math.min(480, Math.max(1, num(q.speed) ? Math.round(q.speed) : 60));
    o.pause = Math.min(10, Math.max(0, num(q.pause) ? q.pause : 0.5));
    o.resume = q.resume !== false;
    out.push(o);
  }
  if (out.length) m.paths = out; else delete m.paths;
  for (const e of m.enemies || []) if (e.path !== undefined && !seen.has(e.path)) delete e.path;
}
function ptLabel(q) { return `#${q.id}${q.name ? ' ' + q.name : ''}`; }
function ptNextId() { const ids = new Set(ptPaths().map((q) => q.id)); let i = 1; while (ids.has(i)) i++; return i; }
function ptSegs(q) {   // [[a, b]...]: the segments, and the closing one of a loop
  const s = []; for (let i = 1; i < q.points.length; i++) s.push([q.points[i - 1], q.points[i]]);
  if (q.mode === 'loop' && q.points.length > 2) s.push([q.points[q.points.length - 1], q.points[0]]);
  return s;
}
function ptNearest(q, x, y) {   // the point of the path closest to (x, y): {x, y, d}
  let best = null;
  for (const [a, b] of ptSegs(q)) {
    const dx = b[0] - a[0], dy = b[1] - a[1], l2 = dx * dx + dy * dy, t = l2 ? Math.max(0, Math.min(1, ((x - a[0]) * dx + (y - a[1]) * dy) / l2)) : 0;
    const px = a[0] + t * dx, py = a[1] + t * dy, d = Math.hypot(x - px, y - py);
    if (!best || d < best.d) best = { x: px, y: py, d };
  }
  return best;
}
function ptHandleAt(pt) {   // the point handle under pt (the selected path's first)
  const r = 8 / S.zoom, qs = ptPaths().slice().reverse(), sel = S.ptSel && ptById(S.ptSel.id);
  if (sel) qs.unshift(sel);
  for (const q of qs) for (let k = q.points.length - 1; k >= 0; k--) if (Math.abs(pt.x - q.points[k][0]) <= r && Math.abs(pt.y - q.points[k][1]) <= r) return { q, k };
  return null;
}
function ptSegAt(pt) { for (const q of ptPaths().slice().reverse()) { const n = ptNearest(q, pt.x, pt.y); if (n && n.d <= 6 / S.zoom) return q; } return null; }
function ptClamp(pt) { const p = S.project; return [Math.max(0, Math.min(p.width * CELL - 1, Math.round(pt.x))), Math.max(0, Math.min(p.height * CELL - 1, Math.round(pt.y)))]; }
function ptTidy() { const l = place(); if (l.paths && !l.paths.length) delete l.paths; }
function pathDown(pt, e) {
  if (e.button !== 0) return;
  if (S.locked.has('paths')) { status('The Paths layer is locked', true); return; }
  const p = S.project;
  if (e.detail >= 2 && S.ptAdd != null) { ptEndAdd(); return; }   // (a double-click ends it; its first click already added the point)
  let h = ptHandleAt(pt);
  if (h && S.ptAdd != null) { ptEndAdd(); h = ptHandleAt(pt); if (!h) return; }
  if (h) {   // select the point; moving it is one undo step from its first real move
    S.ptSel = { id: h.q.id, k: h.k };
    drag = { pathPt: true, id: h.q.id, k: h.k, snapped: false };
    renderPathPanel(); draw();
    return;
  }
  if (S.ptAdd != null) {
    const q = ptById(S.ptAdd);
    if (!q) { S.ptAdd = null; return; }
    if (q.points.length >= CAPS.path_points) { status(`A path has at most ${CAPS.path_points} points on ${targetGame()}`, true); return; }
    snapshot();
    q.points.push(ptClamp(pt));
    S.ptSel = { id: q.id, k: q.points.length - 1 };
    renderPathPanel(); draw();
    return;
  }
  const hit = ptSegAt(pt);
  if (hit) { S.ptSel = { id: hit.id, k: null }; renderPathPanel(); draw(); return; }
  if (pt.x < 0 || pt.y < 0 || pt.x >= p.width * CELL || pt.y >= p.height * CELL) { status('Draw paths inside the level', true); return; }
  if (ptPaths().length >= CAPS.patrol_paths) { status(`A layer has at most ${CAPS.patrol_paths} patrol paths on ${targetGame()}`, true); return; }
  snapshot();
  const q = { id: ptNextId(), points: [ptClamp(pt)], mode: 'pingpong', speed: 60, pause: 0.5, resume: true };
  const l = place(); if (!Array.isArray(l.paths)) l.paths = [];
  l.paths.push(q);
  S.ptAdd = q.id; S.ptSel = { id: q.id, k: 0 };
  status(`Patrol path ${q.id}: click to add points; Enter, a double-click or Esc finishes it`);
  renderPathPanel(); draw();
}
function pathDrag(pt) {
  const q = ptById(drag.id);
  if (!q || !q.points[drag.k]) return;
  const np = ptClamp(pt), a = q.points[drag.k];
  if (a[0] === np[0] && a[1] === np[1]) return;
  if (!drag.snapped) { snapshot(); drag.snapped = true; } else touch();
  q.points[drag.k] = np;
  status(`Path ${q.id} point ${drag.k + 1} at ${np[0]},${np[1]}`);
}
function ptEndAdd() {   // done adding: a path left with one point is no path
  const id = S.ptAdd, q = id != null && ptById(id);
  S.ptAdd = null;
  if (q && q.points.length < 2) { place().paths = ptPaths().filter((r) => r !== q); ptTidy(); if (S.ptSel && S.ptSel.id === id) S.ptSel = null; }
  else if (q) S.ptSel = { id, k: null };
  renderPathPanel(); draw();
}
function ptRemove(id) {   // a whole path, and its enemies' links
  const l = place();
  l.paths = ptPaths().filter((q) => q.id !== id); ptTidy();
  for (const e of l.enemies) if (e.path === id) delete e.path;
  if (S.ptAdd === id) S.ptAdd = null;
  if (S.ptSel && S.ptSel.id === id) S.ptSel = null;
}
function ptDelete(whole) {   // Delete: the selected point (a path left with one goes); Shift+Delete: the whole path
  if (S.locked.has('paths')) { status('The Paths layer is locked', true); return; }
  const sel = S.ptSel, q = sel && ptById(sel.id);
  if (!q) return;
  snapshot();
  if (whole || sel.k == null || q.points.length <= 2) { ptRemove(q.id); status(`Patrol path ${q.id} deleted`); }
  else { q.points.splice(sel.k, 1); S.ptSel = { id: q.id, k: Math.min(sel.k, q.points.length - 1) }; }
  renderPathPanel(); showProps(); draw();
}
function drawPaths(ctx, z) {
  if (!S.project || !layerVisible('paths')) return;
  const qs = ptPaths(), on = S.layer === 'paths';
  if (!qs.length) return;
  ctx.save();
  ctx.font = `${12 / z}px sans-serif`; ctx.lineJoin = 'round';
  for (const q of qs) {
    const sel = on && S.ptSel && S.ptSel.id === q.id, col = sel ? '#ffffff' : '#9be564', pts = q.points;
    ctx.globalAlpha = on ? 1 : 0.6;
    ctx.strokeStyle = col; ctx.lineWidth = (sel ? 2.5 : 1.5) / z; ctx.setLineDash([]);
    ctx.beginPath(); pts.forEach((a, i) => (i ? ctx.lineTo(a[0], a[1]) : ctx.moveTo(a[0], a[1]))); ctx.stroke();
    if (q.mode === 'loop' && pts.length > 2) {   // the way back to the start, dashed
      ctx.setLineDash([6 / z, 4 / z]); ctx.beginPath(); ctx.moveTo(pts[pts.length - 1][0], pts[pts.length - 1][1]); ctx.lineTo(pts[0][0], pts[0][1]); ctx.stroke(); ctx.setLineDash([]);
    }
    ctx.fillStyle = col;
    for (const [a, b] of ptSegs(q)) {   // direction arrows
      const dx = b[0] - a[0], dy = b[1] - a[1], len = Math.hypot(dx, dy);
      if (len * z < 28) continue;
      const mx = (a[0] + b[0]) / 2, my = (a[1] + b[1]) / 2, ux = dx / len, uy = dy / len, s = 5 / z;
      ctx.beginPath(); ctx.moveTo(mx + ux * s, my + uy * s); ctx.lineTo(mx - ux * s - uy * s * 0.8, my - uy * s + ux * s * 0.8); ctx.lineTo(mx - ux * s + uy * s * 0.8, my - uy * s - ux * s * 0.8); ctx.closePath(); ctx.fill();
    }
    pts.forEach((a, k) => {   // point handles
      const ps = sel && S.ptSel.k === k, r = (on ? (ps ? 6 : 4.5) : 3) / z;
      ctx.fillStyle = ps ? '#ffd84f' : k === 0 ? '#2f8f2f' : '#1d2a1d';
      ctx.strokeStyle = col; ctx.lineWidth = 1.5 / z;
      ctx.beginPath(); ctx.arc(a[0], a[1], r, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
    });
    if (z >= 0.25) {
      ctx.fillStyle = '#d6f7b5'; ctx.strokeStyle = 'rgba(0,0,0,.7)'; ctx.lineWidth = 3 / z;
      ctx.strokeText(ptLabel(q), pts[0][0] + 8 / z, pts[0][1] - 8 / z); ctx.fillText(ptLabel(q), pts[0][0] + 8 / z, pts[0][1] - 8 / z);
    }
  }
  // each linked enemy: a thin dashed line to the nearest point of its path
  if (layerVisible('enemies')) {
    ctx.globalAlpha = 0.75; ctx.strokeStyle = '#9be564'; ctx.lineWidth = 1 / z; ctx.setLineDash([3 / z, 3 / z]);
    for (const e of place().enemies) {
      const q = e.path !== undefined && qs.find((r) => r.id === e.path), n = q && ptNearest(q, xPx(e.x), Y(e.y));
      if (n) { ctx.beginPath(); ctx.moveTo(xPx(e.x), Y(e.y)); ctx.lineTo(n.x, n.y); ctx.stroke(); }
    }
  }
  ctx.restore();
}
function ptFillSelect(o) {   // the enemy settings' Patrol path choice
  const sel = $('pt-link'), can = ptCan(o.name), qs = ptPaths();
  sel.innerHTML = '<option value="">None</option>' + qs.map((q) => `<option value="${q.id}">${esc(ptLabel(q))}</option>`).join('');
  if (o.path !== undefined && !qs.some((q) => q.id === o.path)) sel.insertAdjacentHTML('beforeend', `<option value="${+o.path}">#${+o.path} (missing)</option>`);
  sel.value = o.path !== undefined ? String(o.path) : '';
  sel.disabled = !can;
  const note = $('pt-note'), pc = ptClass(o.name);
  const info = !can ? (pc.why || pc.newer).replace(/^./, (c) => c.toUpperCase())
    : pc.by === 'ai' ? 'Its own AI follows the path: give it "move path" (Enemy Maker, Behaviour); until then it acts as its AI says.'
    : pc.by === 'script' ? "Its game mod's script follows the path with hod.enemy_path, if the script does; else it acts as before."
    : pc.cls === 'sakyu' ? 'Only a Succubus placed with "No disguise" walks it; a disguised one waits as before (her disguise never moves in the game and has no walking picture).'
    : pc.cls === 'grasha' ? 'Glasya Labolas has no walk: it hops along it with its own lunge (at its own speed, not the path\'s). Once it has lost the player for 3 s it goes back to it (with Resume on).'
    : pc.cls === 'DLL_FCnomi' || pc.cls === 'DLL_FuHisyouka' ? 'It has no walk: it hops along the path, and the speed says how often. It lands on each point.'
      + (pc.cls === 'DLL_FCnomi' ? ' One placed in Igor mode or on an eagle follows none.' : '')
    : pc.cls === 'DLL_FCmedusa' ? 'She floats along the path until a player comes close. Then she stays awake for good: Resume does nothing for her.'
    : pc.cls === 'DLL_FCpanther' ? 'It runs along the path until it notices a player. Then it stays awake for good (Resume does nothing), and it runs off the way it faces.'
    : ['DLL_FCaltair', 'DLL_FuHiguruma', 'DLL_PSkillerf'].includes(pc.cls) ? 'It never notices a player: the path keeps it for life.' + (pc.cls === 'DLL_PSkillerf' ? ' It swims through the air as well, so keep the path in the water.' : '')
    : pc.cls === 'DLL_PSukobach' ? 'It follows the path for life and throws fire every second while a player is in its room.'
    : pc.cls === 'DLL_FCzombi' ? 'It rises when a player comes near and follows the path from then on, for life.'
    : pc.cls === 'DLL_FuHannya' ? 'Only one placed with Travel 0 follows it. It dives when a player is above or below it.'
    : ['DLL_FCmummy', 'DLL_FCfranc'].includes(pc.cls) ? 'It walks only while no player is in its room.'
    : ['DLL_FCbat', 'DLL_FCbigbat', 'DLL_FCcrow', 'DLL_PSgaibon'].includes(pc.cls) ? 'Once it has noticed a player it stays awake for good: Resume does nothing for it.' : '';
  note.classList.toggle('hidden', !info);
  note.textContent = info;
}
function renderPathPanel() {
  const ul = $('pt-list');
  if (!ul || !S.project) return;
  if (S.ptSel && !ptById(S.ptSel.id)) S.ptSel = null;
  if (S.ptAdd != null && !ptById(S.ptAdd)) S.ptAdd = null;
  if (S.ptSel && S.ptSel.k != null && !(ptById(S.ptSel.id).points[S.ptSel.k])) S.ptSel.k = null;
  const qs = ptPaths(), enemies = place().enemies;
  ul.innerHTML = qs.length ? qs.map((q) => `<li data-id="${q.id}" class="${S.ptSel && S.ptSel.id === q.id ? 'active' : ''}">
      <span class="item">${esc(ptLabel(q))}<span class="muted small" style="margin-left:6px">${q.points.length} points, ${{ loop: 'loop', pingpong: 'there and back', once: 'once' }[q.mode]}</span></span>
      <button type="button" class="icon" data-frame="${q.id}" title="Show this path"><svg class="ic sm"><use href="#i-fit"/></svg></button>
      <button type="button" class="icon danger" data-del="${q.id}" title="Delete this path (Shift+Delete)"><svg class="ic sm"><use href="#i-trash"/></svg></button></li>`).join('')
    : '<li class="muted small"><span class="item">No paths yet: click on the map to start one</span></li>';
  const q = S.ptSel && ptById(S.ptSel.id);
  $('pt-edit').classList.toggle('hidden', !q);
  if (q) {
    $('pt-name').value = q.name || ''; $('pt-mode').value = q.mode; $('pt-speed').value = q.speed; $('pt-pause').value = q.pause; $('pt-resume').checked = q.resume !== false;
    const linked = enemies.map((e, i) => ({ e, i })).filter((x) => x.e.path === q.id);
    $('pt-enemies').innerHTML = linked.length ? linked.map((x) => `<span class="chip" data-j="${x.i}">${esc(enemyName(x.e.name) || x.e.name)}<span class="id">#${x.i}</span></span>`).join('')
      : 'none: pick this path in an enemy\'s settings';
  }
  ul.onclick = (ev) => {
    const d = ev.target.closest('[data-del]'), f = ev.target.closest('[data-frame]'), li = ev.target.closest('li[data-id]');
    if (d) {
      if (S.locked.has('paths')) { status('The Paths layer is locked', true); return; }
      snapshot(); ptRemove(+d.dataset.del); renderPathPanel(); showProps(); draw(); return;
    }
    if (!li) return;
    if (S.ptAdd != null && S.ptAdd !== +li.dataset.id) ptEndAdd();
    S.ptSel = { id: +li.dataset.id, k: null };
    if (f) {
      const r = ptById(S.ptSel.id), xs = r.points.map((a) => a[0]), ys = r.points.map((a) => a[1]);
      const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
      setZoom(Math.min(view.width / Math.max(64, x1 - x0), view.height / Math.max(64, y1 - y0)) * 0.6, false);
      S.ox = (x0 + x1) / 2 - view.width / S.zoom / 2; S.oy = (y0 + y1) / 2 - view.height / S.zoom / 2;
    }
    renderPathPanel(); draw();
  };
  $('pt-enemies').onclick = (ev) => {
    const c = ev.target.closest('.chip');
    if (!c) return;
    const e = enemies[+c.dataset.j];
    if (!e) return;
    setLayer('enemies'); S.sel = { kind: 'enemy', i: +c.dataset.j };
    S.ox = xPx(e.x) - view.width / S.zoom / 2; S.oy = Y(e.y) - view.height / S.zoom / 2;
    showProps(); draw();
  };
  $('cnt-paths').textContent = qs.length || '';
}
// The panel's fields set the selected path (one undo step each)
[['pt-name', (q, el) => { const v = el.value.trim().slice(0, 24); if (v) q.name = v; else delete q.name; }],
 ['pt-mode', (q, el) => { q.mode = ['loop', 'pingpong', 'once'].includes(el.value) ? el.value : 'pingpong'; }],
 ['pt-speed', (q, el) => { q.speed = Math.min(480, Math.max(1, Math.round(+el.value) || 60)); }],
 ['pt-pause', (q, el) => { const v = +el.value; q.pause = Math.min(10, Math.max(0, Number.isFinite(v) && el.value !== '' ? Math.round(v * 10) / 10 : 0.5)); }],
 ['pt-resume', (q, el) => { q.resume = el.checked; }]].forEach(([id, fn]) => $(id).addEventListener('change', () => {
  const q = S.ptSel && ptById(S.ptSel.id);
  if (!q) return;
  if (S.locked.has('paths')) { status('The Paths layer is locked', true); renderPathPanel(); return; }
  snapshot(); fn(q, $(id)); renderPathPanel(); draw();
}));
$('pt-del').addEventListener('click', () => ptDelete(true));
$('pt-link').addEventListener('change', () => {   // an enemy's Patrol path
  const o = S.sel && S.sel.kind === 'enemy' && getObj(S.sel);
  if (!o || !ptCan(o.name)) return;
  const v = parseInt($('pt-link').value, 10);
  snapshot();
  if (v >= 1) o.path = v; else delete o.path;
  showProps(); renderPathPanel(); draw();
});

// ---------------------------------------------------------------- layers (LDtk-style: the active layer drives palette + tools)
const LAYERS = ['far', 'bg', 'fg', 'hit', 'rooms', 'enemies', 'gimmicks', 'players', 'music', 'paths'];   // keys 1-9 and 0, top to bottom
const LAYER_TOOL = { far: 'pan', bg: 'stamp', fg: 'stamp', hit: 'collision', rooms: 'room', enemies: 'select', gimmicks: 'select', players: 'player', music: 'zone', paths: 'path' };
const KIND_LAYER = { enemy: 'enemies', spawner: 'enemies', gimmick: 'gimmicks', player: 'players' };
const TOOL_NAME = { area: 'Select area', select: 'Select', stamp: 'Brush', pick: 'Pick tile', collision: 'Collision brush', slope: 'Slope line', room: 'Room brush', erase: 'Erase', rect: 'Rectangle',
                    enemy: 'Place enemy', gimmick: 'Place gimmick', link: 'Link', player: 'Move starts', pan: 'Pan', zone: 'Music zone', path: 'Patrol path' };
S.layer = 'fg';
S.locked = new Set();
S.opacity = { bg: 1, fg: 1, hit: 0.5 };
S.gview = 'types';
function layerVisible(l) { const el = $('show-' + l); return !el || el.checked; }
function kindVisible(kind) { return layerVisible(KIND_LAYER[kind]); }
function kindEditable(kind) { return kindVisible(kind) && !S.locked.has(KIND_LAYER[kind]); }
function setLayer(l) {
  if (S.tpSel && S.project && ((S.project.prefabs || []).find((i) => i.id === S.tpSel) || {}).layer !== l) S.tpSel = null;
  S.layer = l;
  renderAreaBar();   // (its "only this layer" names the layer)
  document.querySelectorAll('#layers li').forEach((li) => li.classList.toggle('active', li.dataset.layer === l && !li.classList.contains('sub')));
  document.querySelectorAll('#palette .pal').forEach((p) => p.classList.toggle('hidden', !p.dataset.pal.split(' ').includes(l)));
  document.querySelectorAll('[data-pal-only]').forEach((el) => el.classList.toggle('hidden', el.dataset.palOnly !== l ||
    (el.dataset.gpane && el.dataset.gpane !== S.gview)));
  document.querySelectorAll('#toolbar [data-tool]').forEach((b) => b.classList.toggle('hidden', !b.dataset.layers.split(' ').includes(l)));
  if (l === 'bg' || l === 'fg') {
    $('t-layer').value = l;
    if (!T.img) { if ($('t-set').value) loadTileset($('t-set').value).catch((er) => status('Could not load tileset: ' + er.message, true)); }
    else {
      drawTiles();
      if (T.sel && S.brush && S.brush === T.selBrush) brushFromTiles();   // (a recent brush is moved instead, below)
      else if (S.brush && S.brush.from === 'tiles' && S.brush.useFg !== (l === 'fg')) {   // move the brush to this layer
        const b = S.brush, src = b.useFg ? b.fg : b.bg;
        b.fg = l === 'fg' ? src : new Uint32Array(src.length); b.bg = l === 'bg' ? src : new Uint32Array(src.length);
        b.useFg = l === 'fg'; b.useBg = l === 'bg';
      }
    }
  }
  if (l === 'hit') { $('show-hit').checked = true; renderCollisionList(); }
  if (l === 'rooms') { $('show-rooms').checked = true; renderRoomList(); }
  if (l === 'music') { $('show-music').checked = true; renderZoneList(); }
  if (l === 'paths') { $('show-paths').checked = true; renderPathPanel(); }
  if (l !== 'paths' && S.ptAdd != null) ptEndAdd();   // (leaving the layer finishes a path in the making)
  if (l === 'gimmicks') renderScript();
  const paints = { bg: 'stamp', fg: 'stamp', hit: 'collision', rooms: 'room' };
  if (paints[l]) S.lastPaint = S.lastPaint === 'erase' ? 'erase' : paints[l];   // what Rect fills with here
  const keep = document.querySelector(`#toolbar [data-tool="${S.tool}"]:not(.hidden)`);
  const wrongBrush = paints[l] && ['stamp', 'collision', 'room'].includes(S.tool) && S.tool !== paints[l];
  if (!keep || wrongBrush) setTool(LAYER_TOOL[l]); else draw();
}
// A collision type's swatch: its colour, and for a slope the whole slope (faint) with this cell's part of it solid.
function collSwatch(v) {
  const s = SLOPE[v], col = COLL_COLOR[v] || '#000';
  const k = !s && COLL_BOX[v];
  if (k) return `<svg class="sw" viewBox="0 0 ${CELL} ${CELL}" width="14" height="14">` +
    (k.water ? `<rect width="${CELL}" height="${CELL}" fill="${COLL_COLOR[0x08]}"/>` : '') +
    (k.part ? `<rect x="${k.x0}" y="${k.y0}" width="${k.x1 - k.x0}" height="${k.y1 - k.y0}" fill="${col}"/>` : '') +
    `<rect x=".75" y=".75" width="${CELL - 1.5}" height="${CELL - 1.5}" fill="none" stroke="#fff" stroke-opacity=".35" stroke-width="1.5"/></svg>`;
  if (!s) return `<span class="sw" style="background:${col}"></span>`;
  const pts = (a) => a.map((q) => q.join(',')).join(' ');
  let faint = '', grid = '';
  for (let k = 0; k < s.n; k++) {
    const piece = SLOPE[[...Array(256).keys()].find((c) => SLOPE[c] && SLOPE[c].n === s.n && SLOPE[c].col === k && SLOPE[c].rise === s.rise && SLOPE[c].ceil === s.ceil && SLOPE[c].water === s.water)];
    if (s.water) faint += `<polygon points="${pts(slopeOpen(piece, k * CELL, 0))}" fill="${COLL_COLOR[0x08]}" opacity="${k === s.col ? 1 : 0.3}"/>`;
    faint += `<polygon points="${pts(slopeEdges(piece, k * CELL, 0))}" fill="${col}" opacity="${k === s.col ? 1 : 0.3}"/>`;
    if (k) grid += `<line x1="${k * CELL}" y1="0" x2="${k * CELL}" y2="${CELL}" stroke="#fff" stroke-opacity=".25" stroke-width="1"/>`;
  }
  return `<svg class="sw slope" viewBox="0 0 ${CELL * s.n} ${CELL}" width="${14 * s.n}" height="14" preserveAspectRatio="xMidYMid meet">` +
    `<rect x="${s.col * CELL}" y="0" width="${CELL}" height="${CELL}" fill="none" stroke="#fff" stroke-opacity=".6" stroke-width="1.5"/>${faint}${grid}</svg>`;
}
function renderCollisionList() {
  const ul = $('coll-list');
  // The Slope line's Stairs (one-way) option belongs to Enhanced Level Editor Features: shown with Extended collision on
  const ext = !!(S.project && S.project.collision_ext), row = $('sl-oneway-row'), prow = $('sl-player-row');
  if (row) row.classList.toggle('hidden', !ext);
  if (prow) prow.classList.toggle('hidden', !ext || !slopePlayerShapes());
  if (((!ext && $('sl-oneway') && $('sl-oneway').checked)) || ((!ext || !slopePlayerShapes()) && $('sl-player') && $('sl-player').checked)) $('sl-floor').checked = true;
  let html = '', group = null;
  COLLISION.forEach(([v, , , g], k) => {
    if (g === EXT_GROUP) return;   // (the half and quarter blocks are in Shapes below, as Enhanced Level Editor Features' shapes)
    if ((g || null) !== group) {
      group = g || null;
      if (group && COLL_FOLDS.has(group)) {
        const n = COLLISION.filter((e) => e[3] === group).length, open = collOpen.has(group);
        html += `<li class="grp fold" data-g="${esc(group)}" role="button" tabindex="-1" aria-expanded="${open}" title="Click to ${open ? 'fold' : 'show'} these ${n} types">` +
          `<span class="tw">${open ? '▾' : '▸'}</span> ${esc(group)} <span class="cnt">${n}</span></li>`;
      } else if (group) html += `<li class="grp">${esc(group)}</li>`;
    }
    const custom = typeof collNames[v] === 'string' && collNames[v].trim();
    const tip = collTip(v, custom);
    const hide = g && COLL_FOLDS.has(g) && !collOpen.has(g) && v !== S.collValue;   // (the type in use stays shown)
    html += `<li data-v="${v}" class="${v === S.collValue && !S.collShape ? 'active' : ''}${hide ? ' folded' : ''}" title="${esc(tip)}">
    <span class="item">${collSwatch(v)}<span class="nm">${esc(collName(v))}</span></span>
    <span class="key">${k < 9 ? '⇧' + (k + 1) : ''} 0x${hex(v)}</span></li>`;
  });
  // Custom collision shapes (shapes.js): the enabled and installed game mods' shapes, by mod. Each cell gets the code
  // the shape has in its room; the mod becomes one the level needs.
  for (const { mod, shapes: all } of shapesSync()) {
    const shapes = all.filter((d) => !d.alias);   // (player-only stairs: drawn with the Slope line, not listed)
    if (!shapes.length) continue;
    html += `<li class="grp" title="${esc(mod.built_in ? "OpenHoD's own shapes" : `Shapes from the game mod ${mod.title}${mod.on ? '' : ' (switched off in the Mod Loader: a level that uses them needs it on)'}`)}">` +
            `Shapes: ${esc(mod.title)}${mod.on ? '' : ' (off)'}</li>`;
    for (const d of shapes) {
      const tip = `${d.name}: ${{ solid: 'solid on its body (you stand on it; a wall and a ceiling there)', platform: 'a platform on its body (you stand on its tops and can drop or jump through)',
        hazard: 'its body hurts', 'hazard-platform': 'you stand on its tops; going into it from the side or below hurts' }[d.kind]}${d.water ? '; water in the rest of the cell' : ''}. ` +
        `${mod.built_in ? '' : `From ${mod.title}: the level needs that game mod. `}Up to ${SHAPE_PER_ROOM} different shapes per room`;
      html += `<li data-shape="${esc(d.key)}" class="${S.collShape === d.key ? 'active' : ''}" title="${esc(tip)}">` +
              `<span class="item">${shapeSwatch(d.key)}<span class="nm">${esc(d.name)}</span></span><span class="key">${esc(d.kind)}</span></li>`;
    }
  }
  ul.innerHTML = html;
  // Fold or show a group (only its rows change: no rebuild, so a rename in progress elsewhere keeps its box)
  const toggle = (h) => {
    const g = h.dataset.g, open = !collOpen.has(g);
    if (open) collOpen.add(g); else collOpen.delete(g);
    try { localStorage.setItem('hod-coll-open', JSON.stringify([...collOpen])); } catch (er) { /* private mode */ }
    const n = COLLISION.filter((e) => e[3] === g).length;
    h.setAttribute('aria-expanded', String(open)); h.title = `Click to ${open ? 'fold' : 'show'} these ${n} types`;
    h.querySelector('.tw').textContent = open ? '▾' : '▸';
    for (const e of COLLISION) {
      if (e[3] !== g) continue;
      const li = ul.querySelector(`li[data-v="${e[0]}"]`);
      if (!li) continue;
      if (!open && li.querySelector('.coll-rename')) li.querySelector('.coll-rename').blur();   // (keeps the name typed so far)
      li.classList.toggle('folded', !open && !li.classList.contains('active'));
    }
  };
  ul.onmousedown = (e) => { if (e.target.closest('li.grp.fold')) e.preventDefault(); };   // (a click does not take the focus: Space stays the map's pan)
  ul.onkeydown = (e) => {
    const h = e.target.closest('li.grp.fold');
    if (h && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); e.stopPropagation(); if (!e.repeat) toggle(h); }   // (Space is not the map's pan here)
  };
  ul.onclick = (e) => {
    const h = e.target.closest('li.grp.fold');
    if (h) { toggle(h); return; }
    const li = e.target.closest('li[data-v], li[data-shape]');
    if (!li || e.target.closest('input')) return;
    if (li.dataset.shape) S.collShape = li.dataset.shape;
    else { S.collValue = +li.dataset.v; S.collShape = null; }
    setTool('collision');
    ul.querySelectorAll('li.active').forEach((x) => {
      if (x === li) return;   // (a click on the type in use keeps it shown)
      x.classList.remove('active');
      const g = (COLLISION.find((c) => c[0] === +x.dataset.v) || [])[3];
      if (g && COLL_FOLDS.has(g) && !collOpen.has(g)) x.classList.add('folded');   // (a type left shown in a folded group)
    });
    li.classList.add('active');   // (no rebuild: a double-click must find its row)
  };
  ul.ondblclick = (e) => { const li = e.target.closest('li[data-v]'); if (li && !e.target.closest('input')) renameCollision(li); };
}
// Names other tabs stored show in this list too (only the names change: rows keep their elements)
function renderCollisionNames() {
  document.querySelectorAll('#coll-list li[data-v]').forEach((li) => {
    const v = +li.dataset.v, nm = li.querySelector('.nm'), custom = typeof collNames[v] === 'string' && collNames[v].trim();
    if (nm) nm.textContent = collName(v);
    li.title = collTip(v, custom);
  });
}
// Rename a collision type in place: Enter keeps it, Esc cancels, an empty name brings back the built-in one.
function renameCollision(li) {
  const v = +li.dataset.v, nm = li.querySelector('.nm');
  const inp = document.createElement('input');
  inp.type = 'text'; inp.className = 'coll-rename'; inp.maxLength = 60; inp.value = collName(v);
  inp.placeholder = COLL_DEFAULT[v];
  nm.replaceWith(inp); inp.focus(); inp.select();
  let done = false;
  const finish = (keep) => {
    if (done) return; done = true;
    const name = inp.value.trim(), was = typeof collNames[v] === 'string' && collNames[v].trim() ? collNames[v] : '';
    const now = !name || name === COLL_DEFAULT[v] ? '' : name;
    keep = keep && now !== was;   // (unchanged: nothing to store or say)
    if (keep) {
      // (another tab may have renamed other types since this page loaded: start from what is stored)
      let stored = {};
      try { stored = JSON.parse(localStorage.getItem('hod-coll-names') || '{}'); } catch (er) { stored = Object.assign({}, collNames); }   // (storage blocked: keep this page's names)
      if (!stored || typeof stored !== 'object' || Array.isArray(stored)) stored = {};
      collNames = stored;
      if (!now) delete collNames[v]; else collNames[v] = now;
      try { localStorage.setItem('hod-coll-names', JSON.stringify(collNames)); } catch (er) { /* private mode */ }
      status(now ? `Collision 0x${hex(v)} is now called “${now}” (in this browser)` : `Collision 0x${hex(v)} has its built-in name again`);
    }
    // (only this row changes: rebuilding the list here would swallow a click on another row that took the focus)
    const span = document.createElement('span'); span.className = 'nm'; span.textContent = collName(v);
    inp.replaceWith(span);
    const custom = typeof collNames[v] === 'string' && collNames[v].trim();
    li.title = collTip(v, custom);
    if (keep) { renderCollisionNames(); renderPhysicsPalette(); }
  };
  inp.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') { e.preventDefault(); finish(true); }
    else if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); finish(false); }
  });
  inp.addEventListener('blur', () => finish(true));
}
// Bosses (class flag at enemy+236 in base code; DLC ones by their packs' final enemies).
// (the enemies whose own code sets the boss byte; R. Grim Reaper DLL_FCdeath and the other R. bosses of Chapter 10 do
// not: only R. The Count is that stage's boss, docs/research/BOSS_STAGE_DEPENDENCIES.md)
const BOSSES = new Set(['x1dr00', 'asyu', 'brau', 'fafni', 'last', 'puppet', 'death', 'DLL_FcDracula',
                        'DLL_PsBeel', 'DLL_Region', 'DLL_Ryukotsu']);
// Per-room facts: size, bounding box, what is inside, and whether it connects to a room with a player start.
function roomStats() {
  const p = S.project, W = p.width, rooms = new Map(), get = (r) => {
    if (!rooms.has(r)) rooms.set(r, { cells: 0, x0: 1e9, y0: 1e9, x1: -1, y1: -1, enemies: 0, bosses: [], spawners: 0, players: 0, adj: new Set() });
    return rooms.get(r);
  };
  for (let y = 0; y < p.height; y++) for (let x = 0; x < W; x++) {
    const r = p.hit[y * W + x] >> 8;
    if (!r) continue;
    const s = get(r);
    s.cells++; s.x0 = Math.min(s.x0, x); s.y0 = Math.min(s.y0, y); s.x1 = Math.max(s.x1, x); s.y1 = Math.max(s.y1, y);
    if (x + 1 < W) { const q = p.hit[y * W + x + 1] >> 8; if (q && q !== r) { s.adj.add(q); get(q).adj.add(r); } }
    if (y + 1 < p.height) { const q = p.hit[(y + 1) * W + x] >> 8; if (q && q !== r) { s.adj.add(q); get(q).adj.add(r); } }
  }
  const roomAt = (px, py) => { const cx = Math.floor(px / CELL), cy = Math.floor(py / CELL); return inBounds(cx, cy) ? p.hit[cy * W + cx] >> 8 : 0; };
  const pl = place();
  for (const e of pl.enemies) { const r = roomAt(xPx(e.x), Y(e.y) - 8); if (r) { const s = get(r); s.enemies++; if (isBossName(e.name)) s.bosses.push(e.name); } }
  for (const s of pl.spawners) { const r = roomAt(s.x1, Y(s.y1)); if (r) get(r).spawners++; }
  const starts = new Set();
  for (const pp of pl.players) { const r = roomAt(xPx(pp[0]), Y(pp[1]) - 1); if (r) { get(r).players++; starts.add(r); } }
  const seen = new Set(starts), queue = [...starts];
  while (queue.length) for (const q of rooms.get(queue.pop()).adj) if (!seen.has(q)) { seen.add(q); queue.push(q); }
  for (const [r, s] of rooms) s.connected = seen.has(r);
  return rooms;
}
function renderRoomList() {
  const ul = $('room-list');
  if (!S.project) { ul.innerHTML = ''; return; }
  const st = roomStats(), ids = [...st.keys()].sort((a, b) => a - b);
  let next = 1; while (st.has(next) && next <= ROOM_MAX) next++;   // room numbers are 1..65535 (the export gives the game its ids)
  ul.innerHTML = ids.map((r) => {
    const s = st.get(r), facts = [`${s.x1 - s.x0 + 1}×${s.y1 - s.y0 + 1}`];
    if (s.players) facts.push(`${s.players} start${s.players > 1 ? 's' : ''}`);
    if (s.enemies) facts.push(`${s.enemies} enem${s.enemies > 1 ? 'ies' : 'y'}`);
    if (s.spawners) facts.push(`${s.spawners} spawner${s.spawners > 1 ? 's' : ''}`);
    const warn = !s.connected ? ' — not connected to a start' : '';
    return `<li data-r="${r}" class="${r === S.roomValue ? 'active' : ''}" title="${esc(s.bosses.join(', '))}">
      <span class="item"><span class="sw" style="background:${roomColor(r).replace('0.28', '1')};width:14px;height:14px;border-radius:2px;display:inline-block"></span>
      Room ${r}${s.bosses.length ? ' ☠' + s.bosses.length : ''}<span class="muted small" style="margin-left:6px">${facts.join(' · ')}${warn}</span></span>
      <button type="button" class="icon" data-frame="${r}" title="Show this room"><svg class="ic sm"><use href="#i-fit"/></svg></button></li>`;
  }).join('') +
    (next <= ROOM_MAX ? `<li data-r="${next}" class="${next === S.roomValue ? 'active' : ''}"><span class="item">+ New room (${next})</span></li>` : '') +
    `<li data-r="0" class="${S.roomValue === 0 ? 'active' : ''}"><span class="item">Outside (0)</span></li>`;
  ul.onclick = (e) => {
    const f = e.target.closest('[data-frame]');
    if (f) {   // frame the room on the map
      const s = st.get(+f.dataset.frame), w = (s.x1 - s.x0 + 1) * CELL, h = (s.y1 - s.y0 + 1) * CELL;
      setZoom(Math.min(view.width / w, view.height / h) * 0.9, false);
      S.ox = s.x0 * CELL + w / 2 - view.width / S.zoom / 2; S.oy = s.y0 * CELL + h / 2 - view.height / S.zoom / 2;
      draw(); return;
    }
    const li = e.target.closest('li');
    if (li) { S.roomValue = +li.dataset.r; setTool('room'); renderRoomList(); }
  };
}
function updateCounts() {
  if (!S.project) return;
  clearTimeout(S.checkTimer);   // keep the problem count fresh, a moment after edits stop
  S.checkTimer = setTimeout(renderCheck, 800);
  const pl = place();
  $('cnt-enemies').textContent = pl.enemies.length + pl.spawners.length || '';
  $('cnt-gimmicks').textContent = pl.gimmicks.length || '';
  $('cnt-players').textContent = pl.players.length || '';
  $('cnt-music').textContent = mzZones().length || '';
  $('cnt-paths').textContent = ptPaths().length || '';
  if (S.roomsDirty !== false) {   // recount rooms only after room edits
    const r = new Set(), hit = S.project.hit;
    for (let i = 0, was = 0; i < hit.length; i++) { const v = hit[i] >> 8; if (v !== was) { was = v; if (v) r.add(v); } }   // (cells of a room lie together)
    $('cnt-rooms').textContent = r.size || ''; S.roomsDirty = false;
  }
  $('btn-save').classList.toggle('dirty', !!S.dirty);
  if (S.olist) objListRefresh();
  const inst = installsOf(S.project);   // (levels have no chapter of their own: the one they are installed as)
  $('level-title').textContent = (S.project.title || S.project.name || '').replace(/\n/g, ' ') + (inst.length ? `  ·  Ch ${inst[0].chapter}` : '');
}
document.querySelectorAll('#layers li').forEach((li) => li.addEventListener('click', (e) => {
  if (e.target.closest('.tog') || e.target.closest('.op')) return;
  setLayer(li.dataset.layer);
}));
document.querySelectorAll('#layers .lock').forEach((cb) => cb.addEventListener('change', () => {
  if (cb.checked) S.locked.add(cb.dataset.lock); else S.locked.delete(cb.dataset.lock);
  cb.closest('li').classList.toggle('locked', cb.checked);
  if (S.sel && S.locked.has(KIND_LAYER[S.sel.kind])) { S.sel = null; showProps(); }
  multiTrim();
  draw();
}));
// Opacity: drag the percentage left/right.
document.querySelectorAll('#layers .op').forEach((el) => {
  const l = el.dataset.op;
  el.textContent = Math.round(S.opacity[l] * 100) + '%';
  el.addEventListener('mousedown', (e) => {
    e.preventDefault();
    const x0 = e.clientX, v0 = S.opacity[l];
    const move = (ev) => {
      S.opacity[l] = Math.max(0.05, Math.min(1, v0 + (ev.clientX - x0) / 150));
      el.textContent = Math.round(S.opacity[l] * 100) + '%';
      draw();
    };
    const up = () => { window.removeEventListener('mousemove', move); window.removeEventListener('mouseup', up); };
    window.addEventListener('mousemove', move); window.addEventListener('mouseup', up);
  });
});
document.querySelectorAll('[data-gview]').forEach((b) => b.addEventListener('click', () => {
  S.gview = b.dataset.gview;
  document.querySelectorAll('[data-gview]').forEach((x) => x.classList.toggle('active', x === b));
  setLayer('gimmicks');
}));

// ---------------------------------------------------------------- enemy behaviour flags (decoded per enemy type)
// Field specs from static analysis of each enemy's code (work/re/notes_enemy_flags). kind: num | bool | enum.
// A guessed meaning says so in its label.
const FLAG_FIELDS = {
  honeb: [{ label: 'Heads', shift: 0, bits: 4, kind: 'num', min: 1, max: 15, hint: 'stacked skulls (0 counts as 1)' }],
  imp: [{ label: 'Idle', shift: 0, bits: 4, kind: 'enum', options: { 0: 'waits still', 1: 'hovers (bob)', 2: 'effect variant' } },
        { label: 'Sight', shift: 4, bits: 4, kind: 'num', min: 0, max: 15, hint: '×16 px, 0 = 256 px; only sees its own room' }],
  maze: [{ label: 'Special 1', shift: 0, bits: 4, kind: 'bool' }, { label: 'Special 2', shift: 4, bits: 4, kind: 'bool' },
         { label: 'Special 3', shift: 8, bits: 4, kind: 'bool', hint: 'one-shot special moves it may use' }],
  boosk: [{ label: 'Speed', shift: 0, bits: 4, kind: 'num', min: 0, max: 8, hint: '×60 (0 or 1 = 60)' },
          { label: 'Hang', shift: 4, bits: 4, kind: 'bool', text: 'from the ceiling above' },
          { label: 'Cling', shift: 8, bits: 4, kind: 'bool', text: 'to a wall on the right' },
          // (its vt+0x4C 822FA208 stores the nibble ×128 at +0xF3B0; when non-zero its think 822F7968 counts down a wait its
          // activation 822F7208 draws, RandInt(50, 100) × 0.1 s, then 822FCD58 swings its third sprite ±45° (π/4) at π/2 rad/s
          // for 2 s, pausing 5 s between swings; at each swing's start its vt+0x6C 822F7658 makes its shot (sub_8249A4C8 at
          // 0x822F7930), aimed by the swing, and 822FCD58 ends it; without the box it never spits; the code's "== 2" tests
          // of +0xF3B0 never match)
          { label: 'Spit', shift: 12, bits: 4, kind: 'bool', text: 'sweeps and spits every 7 s, the first time 5-10 s after it appears (without it, it never spits)' }],
  nirus: [{ label: 'Start', shift: 0, bits: 8, kind: 'enum', options: { 0: 'active on the ground', 1: 'dormant until a player is near', 2: 'drops to the floor, then walks' } }],
  eye: [{ label: 'Start', shift: 0, bits: 8, kind: 'enum', options: { 0: 'idle', 1: 'idle, drops when woken', 2: 'awake' } }],
  axe_am: [{ label: 'No shield', shift: 0, bits: 4, kind: 'bool', text: 'carries no shield: also lunges and charges' },   // (its vt sub_822F2870: +0xF3E8 shield; docs/research/ENEMY_AI.md)
           { label: 'Ledges', shift: 4, bits: 4, kind: 'bool', text: 'walks onto platforms (used on fafniFloor)' }],
  // (amala: vt+0x4C 822ED0B0 sets +0xF824 when the byte is 0; its sprite setup 822ED248 switches its body off, and its
  // think 822EE1F8 shows it in states 2-3 (its appearance: animation 3, effect 0x59): at once, or with the byte set only
  // once vt+0xB0 82358150 finds a player in its room within 400 px across and up or down)
  amala: [{ label: 'Hidden', shift: 0, bits: 8, kind: 'bool', text: 'stays hidden until a player in its room is within 400 px, then appears' }],
  disk00: [{ label: 'Pattern', shift: 0, bits: 1, kind: 'bool', text: 'alternate attack timing' }],
  // (pros: vt+0x4C 82342E58 sets +0x12809, which picks her animations "s wait" / "s walk" (s = soujiki, vacuum cleaner) over
  // "wait"; sakyu: vt+0x4C 823485E0 sets +0xF3A5, so 82347758 starts her on "fly" instead of anim 8, a woman in a red dress
  // who turns into the succubus once hit (anims 10, then 11, with the "start" frames))
  pros: [{ label: 'Vacuum', shift: 0, bits: 4, kind: 'bool', text: 'starts vacuuming, with her vacuum cleaner' }],
  sakyu: [{ label: 'No disguise', shift: 0, bits: 8, kind: 'bool', text: 'starts in her winged form, not disguised as a woman' }],
  DLL_FCnomi: [{ label: 'Mode', shift: 0, bits: 8, kind: 'enum', options: { 0: 'normal', 1: 'rides an eagle (place on DLL_FCaltair)', 16: 'Igor mode' } }],
  DLL_FCbat: [{ label: 'Flight', shift: 0, bits: 1, kind: 'enum', options: { 0: 'sine bob', 1: 'straight dive' } }],
  DLL_FCbigbat: [{ label: 'Giant', shift: 0, bits: 1, kind: 'bool', text: 'double size' }],
  DLL_FCskl: [{ label: 'Ledges', shift: 0, bits: 1, kind: 'bool', text: 'turns around at ledges' }],
  DLL_PSfishh: [{ label: 'Stack', shift: 0, bits: 1, kind: 'bool', text: 'bottom head of a stack' }],
  DLL_PSukobach: [{ label: 'Start', shift: 0, bits: 1, kind: 'enum', options: { 0: 'moving up', 1: 'moving down' } }],
  DLL_FcGuillotine: [{ label: 'Motion', shift: 0, bits: 4, kind: 'num', min: 0, max: 2 },
                     { label: 'Speed', shift: 4, bits: 8, kind: 'num', min: 0, max: 255, hint: '×0.1, 0 = 1.0' }],
  DLL_FuHannya: [{ label: 'Travel', shift: 0, bits: 16, kind: 'num', min: 0, max: 255, hint: '×16 px downwards, 0 = walks' }],
  DLL_FuHbsr: [{ label: 'Size', shift: 0, bits: 4, kind: 'num', min: 0, max: 15, hint: '0 = random' },
               { label: 'Direction', shift: 4, bits: 4, kind: 'enum', options: { 0: 'up', 1: 'down', 2: 'right', 3: 'left' } },
               { label: 'Interval', shift: 8, bits: 8, kind: 'num', min: 0, max: 255, hint: '×0.1 s, 0 = default' },
               { label: 'Delay', shift: 16, bits: 8, kind: 'num', min: 0, max: 255, hint: '×0.1 s before the first' }],
  DLL_PsBeel: [{ label: 'Scale', shift: 0, bits: 4, kind: 'num', min: 0, max: 15, hint: '/16' },
               { label: 'Fly id', shift: 16, bits: 8, kind: 'num', min: 0, max: 255 },
               { label: 'Fly stats', shift: 24, bits: 8, kind: 'num', min: 0, max: 255, hint: '/16' }],
};
const FLAGS_IGNORED = new Set(['minoHD', 'troop']);
// Classes whose AI turns back (or stops) when the next step would leave their home room.
const ROOM_BOUND = new Set(['eye', 'fu_he', 'harpy', 'YA_SK7', 'amala', 'pros', 'nirus', 'zombi', 'sf_bor']);
function renderFlagFields(o) {
  const box = $('p-flagfields'), specs = FLAG_FIELDS[o.name];
  if (!specs) {
    box.innerHTML = FLAGS_IGNORED.has(o.name) ? '<span class="fl"></span><span class="muted small">This enemy ignores its flags.</span>' : '';
    return;
  }
  const f = o.flags >>> 0;
  box.innerHTML = specs.map((sp, k) => {
    const mask = sp.bits >= 32 ? 0xFFFFFFFF : ((1 << sp.bits) - 1), v = (f >>> sp.shift) & mask;
    let ctl;
    if (sp.kind === 'bool') ctl = `<label class="chk"><input type="checkbox" data-k="${k}" ${v ? 'checked' : ''}> ${esc(sp.text || 'on')}</label>`;
    else if (sp.kind === 'enum') {
      const opts = Object.entries(sp.options);
      if (!opts.some(([n]) => +n === v)) opts.push([v, 'value ' + v]);
      ctl = `<select data-k="${k}">${opts.map(([n, t]) => `<option value="${n}" ${+n === v ? 'selected' : ''}>${esc(t)}</option>`).join('')}</select>`;
    } else ctl = `<div class="pair"><input type="number" data-k="${k}" min="${sp.min || 0}" max="${sp.max}" value="${v}" style="max-width:64px"><span class="muted small">${esc(sp.hint || '')}</span></div>`;
    return `<label class="fl" title="bits ${sp.shift}–${sp.shift + sp.bits - 1}">${esc(sp.label)}</label>${ctl}`;
  }).join('');
  box.onchange = (e) => {
    const k = e.target.dataset.k;
    if (k === undefined) return;
    const sp = specs[+k], mask = sp.bits >= 32 ? 0xFFFFFFFF : ((1 << sp.bits) - 1);
    let v = sp.kind === 'bool' ? (e.target.checked ? 1 : 0) : Math.max(sp.min || 0, Math.min(sp.max ?? mask, Math.round(+e.target.value) || 0));
    v &= mask;
    snapshot();
    o.flags = ((o.flags >>> 0) & ~(mask << sp.shift) | (v << sp.shift)) >>> 0;
    fillFlagVariants(o); renderFlagFields(o); draw();
  };
}

// ---------------------------------------------------------------- inspector
const COND_BITS = [0, 0x4000, 0x8000];   // always / only in co-op sessions / only solo (y bits; a gimmick's flags)
function inspectorOpen(open) {
  const main = document.querySelector('main');
  if (main.classList.contains('no-inspector') === !open) return;
  // The canvas keeps its left edge, so the map stays put under the mouse.
  main.classList.toggle('no-inspector', !open);
  resize();
}
function yField(o, k) { return k === 'player' ? o[1] : k === 'spawner' ? o.y1 : o.y; }
function renderInspectorExtras(o, k) {
  // facing (enemies, players): x low bit
  const hasFace = k === 'enemy' || k === 'player';
  document.querySelectorAll('.face-f').forEach((el) => el.classList.toggle('hidden', !hasFace));
  $('p-facing').classList.toggle('hidden', !hasFace);
  if (hasFace) {
    const face = (k === 'player' ? o[0] : o.x) & 1;
    $('p-facing').querySelectorAll('button').forEach((b) => b.classList.toggle('on', +b.dataset.face === face));
  }
  // (spawners: the game spawns nothing from one whose y has the co-op/solo bits (tested in game; its own spawners never
  // use them), so the choice shows only to put one with those bits back to Always)
  const hasCond = k !== 'player' && (k !== 'spawner' || !!((o.y1 | o.y2) & 0xC000));
  document.querySelectorAll('.cond-f').forEach((el) => el.classList.toggle('hidden', !hasCond));
  $('p-cond').classList.toggle('hidden', !hasCond);
  if (hasCond) {
    const c = (k === 'gimmick' ? o.flags || 0 : k === 'spawner' ? o.y1 | o.y2 : yField(o, k)) & 0xC000, idx = Math.max(0, COND_BITS.indexOf(c));
    $('p-cond').querySelectorAll('button').forEach((b) => {
      b.classList.toggle('on', +b.dataset.cond === idx && !(k === 'spawner' && c));   // (a spawner with any bits: none lit)
      b.classList.toggle('hidden', k === 'spawner' && +b.dataset.cond !== 0);   // (spawners: back to Always only)
    });
  }
  document.querySelectorAll('.rect-f').forEach((el) => el.classList.toggle('hidden', k !== 'spawner'));
  // home room
  const p = S.project, px = k === 'player' ? xPx(o[0]) : k === 'spawner' ? o.x1 : k === 'enemy' ? xPx(o.x) : GY(o.x);
  const py = k === 'gimmick' ? GY(o.y) : Y(yField(o, k)), cx = Math.floor(px / CELL), cy = Math.floor(py / CELL);
  const room = inBounds(cx, cy) ? p.hit[cy * p.width + cx] >> 8 : 0;
  let txt = room ? `In room ${room}.` : 'Outside every room.';
  if (k === 'enemy') {
    txt += ' Notices players in this room only.';
    if (ROOM_BOUND.has(o.name)) txt += ' Turns back at the room edge.';
  }
  $('p-room').textContent = txt;
  // boss rules (hodlib/bossrules.py, MULTI_BOSS.md): this placement's Target tag at the start and "must be beaten"
  $('p-bossrules').classList.toggle('hidden', k !== 'enemy');
  if (k === 'enemy') {
    const sb = o.boss === true;   // (Stage boss: a boss row, which is a tag and a must-be-beaten row too)
    $('br-boss').checked = sb;
    const nb = sb && !bossByteApplies(o.name), sv = sb && selfVanishes(o.name) && !oneRoomLevel();
    $('br-boss-note').classList.toggle('hidden', !nb && !sv);
    $('br-boss-note').textContent = (nb ? `The boss byte doesn't apply to ${enemyLabel(o.name)}'s class: normal HP (tag, clear and music still apply).` : '') +
      (sv ? `${nb ? ' ' : ''}${enemyLabel(o.name)} vanishes for good when it leaves the room it started in, and the stage then never clears: keep it in one room (every cell the same room number).` : '');
    document.querySelectorAll('.br-intro-row').forEach((el) => el.classList.toggle('hidden', !sb));
    $('br-intro').checked = bossIntro(o);
    $('br-tag').checked = sb ? bossIntro(o) : o.boss_tag === true;
    $('br-need').checked = sb || o.boss_need === true;
    $('br-tag').disabled = sb;
    $('br-need').disabled = sb;
    $('br-gates').value = Array.isArray(o.gates) ? o.gates.join(', ') : '';
  }
  $('p-grab').classList.toggle('hidden', k !== 'enemy');   // (OpenHoD's enemy grab switch of this placement: hodlib/enemygrab.py)
  if (k === 'enemy') $('pg-grab').value = o.grab === 'yes' || o.grab === 'no' ? o.grab : '';
  $('p-patrol').classList.toggle('hidden', k !== 'enemy');
  if (k === 'enemy') ptFillSelect(o);
  // spawner params: total, at once, floor snap, child flags
  $('p-spawn').classList.toggle('hidden', k !== 'spawner');
  if (k === 'spawner') {
    const b = (o.params || '').padEnd(16, '0');
    $('sp-limit').value = parseInt(b.slice(0, 2), 16);
    $('sp-alive').value = parseInt(b.slice(2, 4), 16);
    $('sp-floor').checked = parseInt(b.slice(4, 6), 16) !== 0;
    $('sp-flags').value = parseInt(b.slice(8, 16), 16) >>> 0;
  }
  // what the level's script calls it (hodlib/levelscript.py project_objects)
  const works = k === 'gimmick' && SCRIPT_WORKS[baseName(fullName(o))];
  $('p-script-name').classList.toggle('hidden', !works && !(k === 'gimmick' && o.script_name));
  if (k === 'gimmick') {
    $('sn-name').value = o.script_name || '';
    $('sn-note').textContent = works || 'A script can do nothing with this one: the name does nothing.';
  }
  // links
  $('p-links').classList.toggle('hidden', k !== 'gimmick');
  if (k === 'gimmick') renderLinks(S.sel.i);
  if (k === 'gimmick') renderGimmickFields(S.sel.i); else $('p-gimmick').classList.add('hidden');
  // header icon
  const thumb = k === 'enemy' || k === 'spawner' ? spriteThumb(o.name) : k === 'gimmick' ? gimmickThumb(baseName(fullName(o)), o.params) : null;
  const im = k === 'enemy' || k === 'spawner' ? sprite(o.name) : null;
  $('props-icon').innerHTML = thumb || im ? `<img src="${thumb || im.src}" alt="">` : '';
}
function renderLinks(i) {
  const list = place().gimmicks, par = parentIndex(list, i), kids = childrenOf(list, i);   // (as the game links them)
  const chip = (j) => `<span class="chip" data-j="${j}">${esc(baseName(fullName(list[j])))}<span class="id">#${j}</span></span>`;
  $('p-links-body').innerHTML =
    `<span class="muted small">Triggered by</span>${par >= 0 ? chip(par) : '<span class="muted small">— (root)</span>'}` +
    `<span class="muted small">Targets</span>${kids.length ? kids.map(chip).join('') : '<span class="muted small">none — use the link tool (L)</span>'}`;
  $('p-links-body').onclick = (e) => {
    const c = e.target.closest('.chip');
    if (!c || !kindEditable('gimmick')) return;
    const g = list[+c.dataset.j];
    S.sel = { kind: 'gimmick', i: +c.dataset.j };
    S.ox = GY(g.x) - view.width / S.zoom / 2; S.oy = GY(g.y) - view.height / S.zoom / 2;
    showProps(); draw();
  };
}
$('p-facing').addEventListener('click', (e) => {
  const b = e.target.closest('button'), o = S.sel && getObj(S.sel);
  if (!b || !o) return;
  snapshot();
  if (S.sel.kind === 'player') o[0] = (o[0] & ~1) | +b.dataset.face; else o.x = (o.x & ~1) | +b.dataset.face;
  showProps(); draw();
});
$('p-cond').addEventListener('click', (e) => {
  const b = e.target.closest('button'), o = S.sel && getObj(S.sel);
  if (!b || !o) return;
  snapshot();
  const bits = COND_BITS[+b.dataset.cond];
  if (S.sel.kind === 'spawner') { o.y1 = yGate(o.y1, bits); o.y2 = yGate(o.y2, bits); }
  else if (S.sel.kind === 'gimmick') o.flags = bits;   // a gimmick's gate is in its record's length word, not y
  else o.y = yGate(o.y, bits);
  showProps(); draw();
});
['sp-limit', 'sp-alive', 'sp-floor', 'sp-flags'].forEach((id) => $(id).addEventListener('change', () => {
  const o = S.sel && S.sel.kind === 'spawner' && getObj(S.sel);
  if (!o) return;
  snapshot();
  const b = (n) => Math.max(0, Math.min(255, Math.round(+n) || 0)).toString(16).padStart(2, '0');
  const old = (o.params || '').padEnd(16, '0');   // keep byte 3 and a non-0/1 floor value as they were
  const floor = $('sp-floor').checked ? (parseInt(old.slice(4, 6), 16) ? old.slice(4, 6) : '01') : '00';
  o.params = b($('sp-limit').value) + b($('sp-alive').value) + floor + old.slice(6, 8) +
             ((Math.round(+$('sp-flags').value) || 0) >>> 0).toString(16).padStart(8, '0');
  showProps(); draw();
}));
// Boss rules: a placement's boss_tag / boss_need (kept only while true; the build turns them into the boss_rules rows)
[['br-tag', 'boss_tag'], ['br-need', 'boss_need']].forEach(([id, key]) => $(id).addEventListener('change', () => {
  const o = S.sel && S.sel.kind === 'enemy' && getObj(S.sel);
  if (!o) return;
  snapshot();
  if ($(id).checked) o[key] = true; else delete o[key];
  showProps(); draw();
}));
// Stage boss: a placement's "boss" (ANY_ENEMY_BOSS.md: the proxy's boss row: tag + must be beaten + boss music + boss
// scaling); kept only while true
// The boss byte (boss HP scaling and the boss slot) only for the classes on the boss-byte list (tools/hodproxy/bossbyte.h,
// served as boss_byte_classes) or a copy of one, and the bosses whose own code sets it (BOSSES, a game mod's boss, a
// custom enemy made a boss in its module): any other class keeps normal HP; its tag, clear and music still apply.
// DLL_FCbat and its clones: leaving the home room puts the bat into a vanish state (hidden, speed 0, never thinks again)
// while its object and HP stay, so as a Stage boss it can never be beaten (KNOWN_BUGS.md B-boss-selfvanish-handle-alive).
function selfVanishes(name) { return baseOf(name) === 'DLL_FCbat'; }
function oneRoomLevel() { const h = S.project && S.project.hit; if (!h || !h.length) return false; const r = h[0] >> 8; for (let i = 1; i < h.length; i++) if ((h[i] >> 8) !== r) return false; return true; }   // (every cell the same room number: the bat has nowhere to leave to)
function bossByteApplies(name) {
  const base = baseOf(name), c = customOf(name), list = (S.index && S.index.boss_byte_classes) || null;
  if (!list) return true;   // (an older server: no note)
  if (list.includes(base) || BOSSES.has(base)) return true;
  if (onOpenHoD() && !(c && (c.own || c.boss === false)) && !base.startsWith('DLL_') && !ceIsMod(base)) return true;   // (it scales any class of the base game, copies too: levelrules.cpp BeforeHpSetter)
  if (c && c.clone && c.clone.boss === true) return true;   // (its module's boss-flag getter)
  if (c && c.own && c.own.boss === true) return true;   // (made from scratch: built into its module)
  if (ceIsMod(base)) { const b = ceBaseInfo(base); return !!(b && b.boss); }
  return false;
}
$('br-boss').addEventListener('change', () => {
  const o = S.sel && S.sel.kind === 'enemy' && getObj(S.sel);
  if (!o) return;
  snapshot();
  if ($('br-boss').checked) o.boss = true; else { delete o.boss; delete o.boss_intro; }
  showProps(); draw();
});
// A Stage boss's camera intro: on unless the placement says "boss_intro": false (kept only then)
function bossIntro(e) { return e.boss_intro !== false; }
$('br-intro').addEventListener('change', () => {
  const o = S.sel && S.sel.kind === 'enemy' && getObj(S.sel);
  if (!o || o.boss !== true) return;
  snapshot();
  if ($('br-intro').checked) delete o.boss_intro; else o.boss_intro = false;
  showProps(); draw();
});
// Can be grabbed: the placement's "grab" ("yes" | "no"; default: the key goes), the build turns it into enemy_grab.txt rows
$('pg-grab').addEventListener('change', () => {
  const o = S.sel && S.sel.kind === 'enemy' && getObj(S.sel);
  if (!o) return;
  const v = $('pg-grab').value;
  snapshot();
  if (v === 'yes' || v === 'no') o.grab = v; else delete o.grab;
  showProps(); draw();
});
// Doors, switches, lifts: what a level's script may do with each (fork src/hod/stageorder/stageorder.cpp ClassOf), once it has a name
const SCRIPT_WORKS = Object.assign(Object.create(null), {
  bossDoor: 'on opens it, off shuts it.', shutterV: 'on moves it, off moves it back.', shutterH: 'on moves it, off moves it back.',
  moveFloor: 'on starts it, off stops it at the next point of its path.', moveFloor2: 'on starts it, off stops it at the next point of its path.',
  light: 'on lights it, off puts it out.', firePillar: 'on and off do what its own switch setting says.',
  ceilingEgypt: 'on lets it fall once.', ceilingGuillotine: 'on lets it fall once.', ceilingPocky: 'on lets it fall once.', eraseWall: 'on takes it away for good.',
  switch: 'The script can pull it, and hears when a player does.', footSwitch: 'The script hears when somebody steps on it or leaves.',
  searchSwitch: 'The script hears when it has been found.', enemySwitch: 'The script hears when its enemies are beaten.' });
const SCRIPT_HEARS = new Set(['switch', 'footSwitch', 'searchSwitch', 'enemySwitch']), SCRIPT_READS = new Set(['footSwitch', 'searchSwitch', 'enemySwitch']);
const scriptName = (v) => [...String(v || '').replace(/[\x00-\x1f\x7f\u2028\u2029]/g, ' ').trim()].slice(0, 40).join('').trim();   // (levelscript.object_name)
$('sn-name').addEventListener('change', () => {
  const o = S.sel && S.sel.kind === 'gimmick' && place().gimmicks[S.sel.i];
  if (!o) return;
  const v = scriptName($('sn-name').value);
  $('sn-name').value = v;
  if (v === (o.script_name || '')) return;
  snapshot();
  if (v) o.script_name = v; else delete o.script_name;
  status(v ? `The level's script calls it "${v}": hod.switch(${JSON.stringify(v)}, true)` : 'It has no name for the script now');
});
// Does the level's script work this one (it is named, and hod.switch is called with its name or with one the script makes up)? Does it listen to it?
const scriptCode = () => levelScriptOf(S.project).replace(/--.*/g, '');
function scriptMoves(o) {
  const v = scriptName(o.script_name), b = baseName(fullName(o));
  if (!v || !SCRIPT_WORKS[b] || SCRIPT_READS.has(b)) return false;
  return [...scriptCode().matchAll(/\bhod\.switch\s*\(\s*(?:"([^"]*)"\s*[,)]|'([^']*)'\s*[,)]|\S)/g)].some((m) => { const s = m[1] ?? m[2]; return s === undefined || s === v; });
}
function scriptHearsIt(o) {
  return !!scriptName(o.script_name) && SCRIPT_HEARS.has(baseName(fullName(o))) && /\bhod\.switched\b|["']switched["']/.test(scriptCode());
}
// The named objects of the level, over its layers: name -> [gimmick class]
function scriptObjects(p) {
  const out = new Map();
  for (const m of placeModes(p)) for (const g of p[m].gimmicks || []) {
    const v = scriptName(g.script_name), b = baseName(fullName(g));
    if (v) out.set(v, [...new Set([...(out.get(v) || []), b])]);
  }
  return out;
}
// Enemy-switch groups: the placement's "gates" (from 1, each once; none: the key goes)
$('br-gates').addEventListener('change', () => {
  const o = S.sel && S.sel.kind === 'enemy' && getObj(S.sel);
  if (!o) return;
  const v = [...new Set(($('br-gates').value.match(/\d+/g) || []).map(Number).filter((n) => n >= 1 && n <= CAPS.gate_id))];
  snapshot();
  if (v.length) o.gates = v; else delete o.gates;
  showProps(); draw();
});
// Position / type fields apply as you edit them (raw params keep an explicit Apply).
['p-name', 'p-x', 'p-y', 'p-x2', 'p-y2', 'p-flags'].forEach((id) => $(id).addEventListener('change', applyProps));

// ---------------------------------------------------------------- top bar, dialogs
document.querySelectorAll('[data-tool]').forEach((b) => b.addEventListener('click', () => setTool(b.dataset.tool)));
// (the remembered layout; a new key so everyone starts once on the new Pieces layout)
$('t-order').value = ['pieces', 'stage', 'all', 'used', 'packed', 'mine'].includes(localStorageGet('hod-tile-order2')) ? localStorageGet('hod-tile-order2') : 'pieces';
// "My layout": the number of columns (a narrower layout needs its right-hand columns empty), and Reset
$('t-cols').addEventListener('change', () => {
  if (T.mode !== 'mine' || !T.slots || !T.img || T.resetting) { $('t-cols').value = T.cols; return; }   // (another tileset loading)
  const old = T.cols, n = Math.max(4, Math.min(512, Math.round(+$('t-cols').value) || old)), rows = tileRows();
  $('t-cols').value = n;
  if (n === old) return;
  if (n < old) for (let r = 0; r < rows; r++) for (let c = n; c < old; c++) if (T.slots[r * old + c]) {
    status(`Column ${c + 1} still holds tiles: move them further left first (Move tiles), then make the layout narrower`, true);
    $('t-cols').value = old;
    return;
  }
  const s = new Uint32Array(rows * n);
  for (let r = 0; r < rows; r++) for (let c = 0; c < Math.min(n, old); c++) s[r * n + c] = T.slots[r * old + c];
  T.slots = s; T.cols = n; T.sel = null;
  clampTileView(); drawTiles(); scheduleLayoutSave();
  status(`Your layout now has ${n} columns`);
});
$('t-mine-reset').onclick = async () => {
  if (T.mode !== 'mine' || !T.key || !T.img) return;
  const custom = T.key.startsWith('custom:');
  if (!confirm(`Forget your layout of this tileset and start again from ${custom ? 'the picture as you imported it (tileset order for one that came in a share pack or is more than 512 tiles wide)' : "the stage's pieces"}?`)) return;
  const key = T.key, layer = T.layer, token = T.token;
  T.resetting = true;   // (no moves while it finishes: they would land behind the forgetting)
  try {
    const forgot = flushLayoutSave().then(() => saveLayout(key, layer, null));
    T.layoutChain = forgot;
    if (!(await forgot)) return;   // (not forgotten: the layout stays, and the status says why)
    var lay = await tileLayout(key, layer, T.collision.length, T.img, T.collision, 'mine', true).catch(() => null);
  } finally { T.resetting = false; }
  if (!lay || T.token !== token || $('t-order').value !== 'mine') return;
  setTileLayout(lay); T.sel = null; scrollToFirstTile(); clampTileView(); drawTiles();
  status('Your layout of this tileset is forgotten: this is a fresh start (move tiles to make it yours again)');
};
$('t-into').checked = localStorageGet('hod-paint-into') === '1';
$('t-into').addEventListener('change', () => {
  localStorageSet('hod-paint-into', $('t-into').checked ? '1' : '0');
  draw();
  status($('t-into').checked ? 'Brushes now paint all their tiles into the layer you are on (Foreground or Background)'
    : 'Brushes paint tiles back into their own layers (palette tiles still go into the layer you are on)');
});
$('t-order').addEventListener('change', async () => {   // only the layout changes: unsaved tile physics stay
  localStorageSet('hod-tile-order2', $('t-order').value);
  T.libOrder = null;   // (chosen now: an order remembered from a game tileset does not come back over it)
  if (!T.key || !T.img) return;
  const token = T.token, order = $('t-order').value;
  const lay = await tileLayout(T.key, T.layer, T.collision.length, T.img, T.collision).catch(() => ({ slots: null, cols: ATLAS_COLS, failed: true }));
  if (T.token !== token || $('t-order').value !== order) return;   // another tileset, layer or order meanwhile
  if (lay.failed) { $('t-order').value = 'packed'; status(order === 'mine' ? 'Could not load your layout of this tileset: showing the tiles packed' : 'Could not lay the tiles out as in the stage: showing them packed', true); }
  setTileLayout(lay); T.sel = null;
  const d = window.devicePixelRatio || 1;
  T.zoom = T.mode === 'used' || !T.slots ? Math.max(T.zoom, 1.5 * d) : Math.max(0.5 * d, Math.min(T.zoom, 1 * d));
  scrollToFirstTile(); clampTileView();
  $('t-info').textContent = `${T.collision.length} tiles${tileOrderInfo()}. Drag to select · wheel scrolls · Shift+wheel or right-drag pans · Ctrl+wheel zooms.`;
  drawTiles();
});
$('t-set').addEventListener('change', (e) => {
  if (T.dirty && !confirm('Tile physics changes are not saved. Switch tileset and lose them?')) {
    e.target.value = `${T.key}|${T.layer}`; return;
  }
  loadTileset(e.target.value).catch((er) => status('Could not load tileset: ' + er.message, true));
});
$('btn-help').onclick = () => $('dlg-help').showModal();
$('btn-check').onclick = () => { $('check-panel').classList.toggle('hidden'); renderCheck(); };
$('check-rerun').onclick = renderCheck;
$('check-close').onclick = () => $('check-panel').classList.add('hidden');
// Dialog ✕ buttons close their own dialog; forms never submit implicitly (Enter in a field must not close them).
document.querySelectorAll('dialog [data-close]').forEach((b) => b.addEventListener('click', () => b.closest('dialog').close()));
// (Listeners, not onsubmit="": the page policy, hodlib/webguard.py, runs no script inside the HTML.)
document.querySelectorAll('#props, #dlg-level form, #dlg-import form, #dlg-sf form, #dlg-source form, #dlg-idcopy form, #dlg-keepuuid form, #dlg-name form').forEach((f) =>
  f.addEventListener('submit', (e) => e.preventDefault()));
$('btn-level').onclick = () => { if (S.project) { fillLevelTab(); fillTitles(); setResizeAnchor(4); $('dlg-level').showModal(); drawMinimap(); } };
$('btn-source').onclick = () => {
  if (!S.project) { status('Open or create a level first', true); return; }
  $('dlg-source').showModal();
  drawSource();   // the dialog is laid out as soon as it opens
};
$('btn-import').onclick = () => $('dlg-import').showModal();
$('t-phys').addEventListener('change', () => { if (T.sel && S.brush && S.brush.from === 'tiles') brushFromTiles(); });
$('t-save').onclick = saveTilePhysics;
$('t-import').onclick = async () => { if (await ($('t-src').value === 'rom' ? importRom() : importPicture())) $('dlg-import').close(); };
$('t-src').onchange = importSource;
$('rt-game').onchange = () => romRooms().catch((e) => status('ROM tiles: ' + e.message, true));
$('rt-pick').onclick = romPick;
$('rt-room').onchange = romLayers;
for (const id of ['rt-layer', 'rt-part', 'rt-scale']) $(id).onchange = romPreview;
$('t-name').oninput = () => { $('t-name').dataset.auto = '0'; };
$('l-far-rom-clear').onclick = () => {
  if (!S.project || !S.project.far_rom) return;
  snapshot(); delete S.project.far_rom; $('l-far-rom').textContent = '(none)'; loadFar();
  status('The ROM parallax background is cleared');
};
$('l-far-upload').addEventListener('change', uploadFarPicture);
['show-far', 'show-bg', 'show-fg', 'show-hit', 'show-rooms', 'show-enemies', 'show-gimmicks', 'show-players', 'show-music'].forEach((id) => $(id).addEventListener('change', () => {
  if (S.sel && !kindVisible(S.sel.kind)) { S.sel = null; showProps(); }
  multiTrim();
  draw();
}));
// Wall pictures (under Gimmicks): the hidden and breakable walls' pictures on or off, remembered in this browser.
$('show-wallpics').checked = localStorageGet('hod-wall-pictures') !== '0';
$('show-wallpics').addEventListener('change', () => { localStorageSet('hod-wall-pictures', $('show-wallpics').checked ? '1' : '0'); draw(); });
['src-fg', 'src-bg', 'src-hit', 'src-rooms', 'src-enemies', 'src-gimmicks'].forEach((id) => $(id).addEventListener('change', makeBrush));
$('src-stage').addEventListener('change', (e) => loadSource(e.target.value));
$('cat-filter').addEventListener('input', renderCatalog);
$('cat-pkg').addEventListener('change', renderCatalog);
$('btn-zoom-in').onclick = () => setZoom(S.zoom * 1.25);
$('btn-zoom-out').onclick = () => setZoom(S.zoom / 1.25);
$('zoom-label').onclick = fit;
$('btn-fit').onclick = fit;
$('btn-grid').onclick = () => { S.grid = !S.grid; $('btn-grid').classList.toggle('active', S.grid); draw(); };
$('btn-undo').onclick = () => restore(S.undo, S.redo);
$('btn-redo').onclick = () => restore(S.redo, S.undo);
$('btn-save').onclick = () => !S.project ? status('No level is open: make one with New, or open one (Open…), first', true) : saveWithAsk().catch((e) => status('Save failed: ' + e.message, true));
$('btn-save-copy').onclick = () => saveAsCopy().catch((e) => status('Save as copy failed: ' + e.message, true));
$('l-uuid-copy').onclick = async () => {
  const u = S.project && S.project.uuid;
  if (!u) return;
  try { await navigator.clipboard.writeText(u); status('Copied the level\'s uuid: ' + u); }
  catch (e) { prompt('The level\'s uuid (copy it):', u); }
};
$('btn-export').onclick = () => { if (!S.project) status('No level is open: make one with New, or open one (Open…), first', true); else exportLevel(false); };   // (never pass the click event as "checked")
$('btn-play').onclick = play;
$('btn-play-opts').onclick = (e) => { e.stopPropagation(); openPlayOptions(); $('play-opts').classList.toggle('hidden'); };
$('play-opts').addEventListener('click', (e) => e.stopPropagation());
document.addEventListener('click', () => $('play-opts').classList.add('hidden'));
for (const id of ['po-character', 'po-difficulty']) $(id).addEventListener('change', savePlayOptions);
$('sel-mode').onchange = (e) => {
  e.target.blur();
  if (isSurvivalMode(e.target.value) && S.project && !S.project.survival) {
    if (!survivalMake('layout')) { e.target.value = S.mode; return; }
  }
  S.mode = e.target.value; S.sel = null; S.multi = []; S.linkFrom = null; S.ptSel = null; S.ptAdd = null; renderScript(); showProps(); renderPathPanel(); draw();
  if (S.compare) renderDiff();
};
$('btn-copy-mode').onclick = () => {
  if (!S.project) return;
  snapshot();
  const other = pairMode(S.mode), keep = (S.project[other] || {}).player_floats || '';
  S.project[other] = clone(place());
  S.project[other].player_floats = keep;   // (placements only: each difficulty keeps its own enemy strength)
  status(`Copied ${S.mode} placements to ${other} (its enemy strength stays)`);
};
$('sel-project').onchange = (e) => {
  e.target.blur();
  if (!e.target.value) return;
  if (!confirmDiscard()) { e.target.value = S.savedAs || ''; return; }
  openNamed(e.target.value);
};
function cleanName(v) { return v.trim().replace(/[^A-Za-z0-9_\-() ]/g, '_').replace(/ {2,}/g, ' ').slice(0, 64); }
function confirmDiscard() {
  if (!S.dirty) return true;
  if (!confirm('You have unsaved changes. Discard them?')) return false;
  for (const k of [S.draftOf, S.draftFrom]) if (k) draftDrop(k);   // (discarded: not offered back at the next start)
  S.draftOf = S.draftFrom = null;
  return true;
}
$('btn-new').onclick = () => {
  if (!confirmDiscard()) return;
  $('dlg-new').returnValue = '';
  newFromChanged();
  showSizeNote('n');
  $('dlg-new').showModal();
};
// New level from a copy of a game stage: its size comes with it (and its name and title are offered).
const NEW_NOTE = $('n-note').innerHTML;
function newFromChanged() {
  const key = $('n-from').value, st = key && S.index.stages.find((s) => s.key === key);
  $('n-w').disabled = $('n-h').disabled = !!st;
  if (st) {
    $('n-w').value = st.width; $('n-h').value = st.height;
    showSizeNote('n');
    $('n-name').value = cleanName(key + '_copy'); $('n-title').value = `${stageLabel(st)} (copy)`;
    $('n-note').textContent = `A copy of the whole stage: its size (${st.width}×${st.height} cells), tiles, collision and ` +
      'rooms, its enemies, spawners and gimmicks on Normal and Hard, its player starts, music and background. Change ' +
      'anything afterwards, as in any level.';
  } else {
    if ($('n-name').value.endsWith('_copy')) { $('n-name').value = 'my_level'; $('n-title').value = 'My Level'; }
    $('n-note').innerHTML = NEW_NOTE;
  }
}
$('n-from').addEventListener('change', newFromChanged);
// A level that is the game's stage `key` whole (everything "Copy from stage" can take, at once, on both difficulties).
async function stageCopy(key, name, title) {
  const c = await stageCells(key), m = c.meta, W = m.width, H = m.height, d = m.def || {};
  const p = newProject({ name, title, width: W, height: H });
  p.tilesets = [key];   // (tileset slot 1: cells are (1 << 24) | tile, background ones with 0x800000, as in a brush)
  for (let i = 0; i < W * H; i++) {
    const f = c.fg[i], g = c.bg[i];
    p.fg[i] = f ? ((1 << 24) | f) >>> 0 : 0;
    p.bg[i] = g ? ((1 << 24) | 0x800000 | g) >>> 0 : 0;
    p.hit[i] = c.hit[i];   // (collision, and the room number in the high byte)
  }
  for (const mode of ['normal', 'hard']) {
    const src = m[mode] || m.normal, all = copyObjects(src, 0, 0, W, H, W, H);
    p[mode] = {
      players: (src.players || p[mode].players).map((pp) => [pp[0], pp[1]]), player_floats: src.player_floats || '',
      enemies: all.enemies, spawners: all.spawners, gimmicks: all.gimmicks.map((g) => { delete g.absolute; return g; }),
    };
  }
  if (d.bgm) p.bgm = d.bgm;
  p.spawner_x = 'px';   // (the stage's own values: plain pixels)
  p.bgm_boss = d.bgm_boss || '';
  p.area = d.u30 | 0; p.flag34 = d.u34 | 0;
  if (m.has_far) p.far = key;   // (a stage without a scrolling background of its own keeps the default one)
  // The boss room (the pause map marks it): the room the stage's boss stands in, as the level check finds it.
  const boss = p.normal.enemies.find((e) => BOSSES.has(e.name));
  if (boss) {
    const cx = Math.floor(xPx(boss.x) / CELL), cy = Math.floor((Y(boss.y) - 8) / CELL);
    if (cx >= 0 && cy >= 0 && cx < W && cy < H) p.boss_room = p.hit[cy * W + cx] >> 8;
  }
  return p;
}
// Create acts on its own click: some embedded browsers never deliver the dialog's 'close' event.
document.querySelector('#dlg-new button[value=ok]').addEventListener('click', async (e) => {
  e.preventDefault();
  if (!$('n-name').value.trim()) { $('n-name').focus(); return; }
  const clamp = (v, lo) => Math.max(lo, Math.round(+v || lo)), from = $('n-from').value;
  const W = clamp($('n-w').value, MIN_W), H = clamp($('n-h').value, MIN_H);
  if (!from && sizeOver(W, H)) { showSizeNote('n'); status(`No new level made: ${sizeOver(W, H)}`, true); return; }   // (the dialog stays open, its size in red)
  $('dlg-new').close('ok');
  S.openToken = (S.openToken || 0) + 1;   // a level still opening must not replace this one
  const name = cleanName($('n-name').value) || 'my_level';
  if (from) {
    status(`Copying ${from}…`);
    const tok = S.openToken, edits = S.edits;
    let p;
    try { p = await stageCopy(from, name, $('n-title').value); } catch (er) { status(`Could not copy ${from}: ${er.message}`, true); return; }
    if (S.openToken !== tok) { status(`The copy of ${from} was dropped: another level was opened meanwhile`, true); return; }
    if (S.edits !== edits && !confirmDiscard()) { status(`The copy of ${from} was dropped`); return; }
    await openProject(p);
    S.dirty = true; $('btn-save').classList.add('dirty');   // (a copy not saved yet)
  } else {
    await openProject(newProject({ name, title: $('n-title').value, width: W, height: H }));
  }
  $('sel-project').value = '';
  setLayer('fg');
  status(from ? `New level: a copy of ${from}, with everything in it (save it to keep it)` : 'New level: pick tiles on the left, or Copy from stage…');
});
$('p-apply').onclick = applyProps;
$('p-dup').onclick = duplicateSel;
$('p-del').onclick = deleteSelected;
$('p-close').onclick = () => { S.sel = null; showProps(); draw(); };
$('p-params').addEventListener('input', () => { $('p-words').textContent = words($('p-params').value.replace(/[^0-9a-fA-F]/g, '')); });
$('s-up').onclick = () => scriptMove('up');
$('s-down').onclick = () => scriptMove('down');
$('s-in').onclick = () => scriptMove('in');
$('s-out').onclick = () => scriptMove('out');
// Level settings apply as soon as a field changes.
['l-name', 'l-title', 'l-bgm', 'l-bgm-boss', 'l-far', 'l-far-image', 'l-far-fit', 'l-area', 'l-boss', 'l-boss-more']
  .forEach((id) => $(id).addEventListener('change', () => { if (S.project) { applyLevel(); updateCounts(); } }));
$('l-resize').onclick = resizeLevel;
$('l-anchor').addEventListener('click', (e) => { const b = e.target.closest('button[data-a]'); if (b) setResizeAnchor(+b.dataset.a); });
// Before a level is shared: why it can't be, or a question about its copies of DLC enemies (hodlib/levelmodules.py). true: go on.
async function shareAsk() {
  const r = await api('/api/share/ask', { method: 'POST', body: JSON.stringify({ level: serializeProject() }) });
  if (r.refused) { status('Not exported: ' + r.refused, true); return false; }
  if (r.ask && !confirm(`${r.ask}.\n\nExport it anyway?`)) { status('Not exported'); return false; }
  return true;
}
$('btn-chapter-export').onclick = async () => {
  if (!S.project) return;
  try { if (!await shareAsk()) return; } catch (e) { status('Chapter export failed: ' + e.message, true); return; }
  const problems = validate().filter((t) => /crash|refuse|drops the rest|(are|is) missing here/.test(t));
  if (problems.length && !confirm('Export the chapter package anyway? The level check found:\n\n- ' + problems.join('\n- '))) return;
  status('Building the chapter package…');
  const proj = S.project;
  try {
    await save();   // (the package carries the saved level too, so the editor can open it again)
    if (S.project !== proj) throw new Error('another level was opened meanwhile: export again');
    const r = await api('/api/chapter/export', { method: 'POST', body: JSON.stringify(serializeProject()) });
    const a = document.createElement('a');
    a.href = r.url; a.download = ''; document.body.appendChild(a); a.click(); a.remove();
    const warn = r.warnings || [];
    status(`Chapter package ready (${(r.bytes / 1e6).toFixed(1)} MB): open it with the Mod Loader` +
           ((r.needs_hodmods || []).some((h) => h === 'collision-shapes' || h === 'hidden-warp') && !elefBuiltIn() ? ' (it needs the Enhanced Level Editor Features game mod)' : '') +
           (warn.length ? '. ' + warn.join(' ') : ''), warn.length > 0);
  } catch (e) { status('Chapter export failed: ' + e.message, true); }
};
$('l-autorooms').onclick = () => { autoRooms(); renderRoomList(); };
window.addEventListener('resize', () => { resize(); if ($('dlg-source').open) drawSource(); });

// ---------------------------------------------------------------- SoundFonts (download on request, audition)
let sfPoll = null;
async function refreshSoundfonts() {
  const r = await api('/api/soundfonts'), list = r.soundfonts;
  $('sf-list').innerHTML = list.map((f) => {
    const p = f.progress || {}, busy = p.state === 'downloading';
    const act = f.installed
      ? `<span class="ok small">✓ downloaded</span><button type="button" class="ghost" data-rm="${esc(f.file)}">Remove</button>`
      : busy ? `<span class="muted small">${Math.round(100 * (p.got || 0) / (p.total || 1))}%</span><span class="bar"><i style="width:${Math.round(100 * (p.got || 0) / (p.total || 1))}%"></i></span>`
      : `<button type="button" class="primary" data-dl="${esc(f.id)}">Download${f.size_mb ? ' · ' + f.size_mb + ' MB' : ''}</button>` +
        (p.state === 'error' ? `<span class="small" style="color:var(--danger)">${esc(p.error)}</span>` : '');
    return `<li><span class="meta"><b>${esc(f.name)}</b><span class="muted small">${esc(f.note || '')}</span>
      <span class="small">${esc(f.author || '')}${f.author ? ' · ' : ''}${esc(f.license || '')}</span>
      ${f.homepage ? `<a class="small" href="${esc(f.homepage)}" target="_blank" rel="noopener">source</a>` : ''}</span>
      <span class="act">${act}</span></li>`;
  }).join('');
  const have = list.filter((f) => f.installed), cur = $('sf-pick').value;
  $('sf-pick').innerHTML = have.length ? have.map((f) => `<option value="${esc(f.file)}">${esc(f.name)}</option>`).join('')
                                       : '<option value="">(download one first)</option>';
  if (have.some((f) => f.file === cur)) $('sf-pick').value = cur;
  $('sf-play').disabled = !have.length;
  const busy = list.some((f) => f.progress && f.progress.state === 'downloading');
  clearTimeout(sfPoll);
  if (busy && $('dlg-sf').open) sfPoll = setTimeout(refreshSoundfonts, 700);
}
$('btn-soundfonts').onclick = () => { $('dlg-sf').showModal(); refreshSoundfonts().catch((e) => status(e.message, true)); };
$('sf-list').addEventListener('click', async (e) => {
  const dl = e.target.closest('[data-dl]'), rm = e.target.closest('[data-rm]');
  try {
    if (dl) await api('/api/soundfont/download', { method: 'POST', body: JSON.stringify({ id: dl.dataset.dl }) });
    if (rm && confirm(`Remove ${rm.dataset.rm}? You can download it again later.`)) {
      await api('/api/soundfont/remove', { method: 'POST', body: JSON.stringify({ file: rm.dataset.rm }) });
    }
    refreshSoundfonts();
  } catch (er) { $('sf-msg').textContent = er.message; }
});
$('sf-tune').onchange = () => {
  const f = $('sf-tune').value === 'file';
  $('sf-file').classList.toggle('hidden', !f);
  document.querySelector('.sf-file-f').classList.toggle('hidden', !f);
};
$('sf-play').onclick = async () => {
  const sf = $('sf-pick').value;
  if (!sf) return;
  let midi = null;
  if ($('sf-tune').value === 'file') {
    if (!$('sf-file').files[0]) { $('sf-msg').textContent = 'Choose a MIDI file first'; return; }
    midi = (await readFile($('sf-file'))).data;
  }
  $('sf-msg').textContent = 'Rendering…'; $('sf-play').disabled = true;
  try {
    const r = await api('/api/soundfont/preview', { method: 'POST', body: JSON.stringify({ soundfont: sf, midi }) });
    $('sf-audio').src = r.url; $('sf-audio').play().catch(() => {});
    $('sf-msg').textContent = '';
  } catch (er) { $('sf-msg').textContent = er.message; } finally { $('sf-play').disabled = false; }
};

// ---------------------------------------------------------------- music (import your own tracks)
const PRESET_NAMES = { xma: 'Game quality (XMA, 48 kHz stereo)', max: 'Best (48 kHz stereo, as the game plays)', hq: 'CD quality (44 kHz stereo)', standard: 'Standard (22 kHz stereo)', long: 'Long (22 kHz mono)', xlong: 'Extra long (16 kHz mono)' };
function fillMusicSelects() {
  const uses = S.musicUses || {}, custom = S.index.custom_music || [];
  const inPack = new Set((S.index.music_packs || []).map((t) => t.cue.toLowerCase()));   // (listed once: under its music pack)
  const mine = custom.filter((t) => !inPack.has(t.cue.toLowerCase())).map((t) => `<option value="${esc(t.cue)}">♪ ${esc(t.title)} (${esc(t.seconds)}s)</option>`).join('');
  const game = S.index.music.filter((m) => !custom.some((t) => t.cue === m) && !inPack.has(m.toLowerCase()))
    .map((m) => `<option value="${m}">${m}${uses[m] ? ' — ' + [...new Set(uses[m])].join(', ') : ''}</option>`).join('');
  const groups = new Map();   // installed music packs (hodlib/musicpack.py): one group each (a Map: a pack may be titled "constructor")
  for (const t of S.index.music_packs || []) {
    const k = String(t.package ?? t.pack_id);
    if (!groups.has(k)) groups.set(k, []);
    groups.get(k).push(t);
  }
  const packs = [...groups.values()].map((ts) => `<optgroup label="Music pack: ${esc(ts[0].pack_title || ts[0].pack_id)}">` +
    ts.map((t) => `<option value="${esc(t.cue)}">♫ ${esc(t.title)}</option>`).join('') + '</optgroup>').join('');
  const all = (mine ? `<optgroup label="Your music">${mine}</optgroup>` : '') + packs + `<optgroup label="Game music">${game}</optgroup>`;
  const a = $('l-bgm').value, b = $('l-bgm-boss').value, mz = $('mz-track').value;
  $('mz-track').innerHTML = all;   // (music zones: the track new zones play; each zone's own select copies these)
  $('mz-track').value = mz;
  if ($('mz-track').value !== mz && S.project) $('mz-track').value = S.project.bgm;
  $('l-bgm').innerHTML = all;
  $('l-bgm-boss').innerHTML = '<option value="">Keep stage music (no boss music)</option>' + all;
  const want = S.project ? [S.project.bgm, S.project.bgm_boss || ''] : [a, b];
  [['l-bgm', want[0]], ['l-bgm-boss', want[1]]].forEach(([id, v]) => {
    $(id).value = v;
    if ($(id).value !== v) {   // a cue not installed here: keep it, marked, so a settings change can't blank it
      $(id).insertAdjacentHTML('afterbegin', `<option value="${esc(v)}">${esc(v)} (missing)</option>`);
      $(id).value = v;
    }
  });
  renderZoneList();
}
async function refreshMusic() {
  const r = await api('/api/music');
  S.index.custom_music = r.tracks; S.index.music_presets = r.presets; S.index.music_packs = r.packs || [];
  fillMusicSelects();
  // XMA, the game's own format (as the Music tab makes it, with its XACT or xma2encode): far smaller than PCM, so
  // long tracks fit the game's sound memory. The default whenever an encoder is set up.
  const xma = !!(r.encoder && r.encoder.found), was = $('mu-preset').value;
  $('mu-preset').innerHTML = `<option value="xma"${xma ? '' : ' disabled'}>${PRESET_NAMES.xma}${xma ? '' : ' — needs XACT (Music tab)'}</option>` +
    Object.entries(PRESET_NAMES).filter(([k]) => k !== 'xma').map(([k, n]) =>
      `<option value="${k}">${n}, uncompressed — up to ~${r.presets[k]} s</option>`).join('');
  // (the choice made stays, except when XACT has just been set up: then Game quality)
  $('mu-preset').value = was && (was !== 'xma' || xma) && !(xma && S.muHadXma === false) ? was : (xma ? 'xma' : 'standard');
  S.muHadXma = xma;
  $('mu-xma-hint').innerHTML = xma ? (r.ffmpeg ? '' : 'Previews of XMA tracks need ffmpeg: get it in the <a href="/music" target="_blank" rel="noopener">Music tab</a>.')
    : `Uncompressed tracks are large: most songs fit the game's sound memory only as XMA. Get XACT (Microsoft's free XNA Game Studio) in the <a href="/music" target="_blank" rel="noopener">Music tab</a>, then import here as Game quality.`;
  const sfs = (await api('/api/soundfonts')).soundfonts.filter((f) => f.installed);
  $('mu-sf').innerHTML = sfs.map((f) => `<option value="${esc(f.file)}">${esc(f.name)}</option>`).join('') +
    '<option value="synth">Built-in synth (no SoundFont)</option>';
  $('mu-list').innerHTML = r.tracks.length ? r.tracks.map((t) => `<li data-cue="${esc(t.cue)}"><span class="meta"><b>${esc(t.title)}</b>
      <span class="small muted">${esc(t.cue)} · ${esc(t.seconds)}s · ${esc(PRESET_NAMES[t.preset] || t.preset)}${t.loop ? ' · loops' : ''}${t.soundfont ? ' · ' + esc(t.soundfont) : ''}</span>
      ${t.warning ? `<span class="small" style="color:var(--l-gimmick)">${esc(t.warning)}</span>` : ''}</span>
      <span class="act"><span class="pair"><button type="button" class="ghost" data-act="play">▶ Play</button>
      <button type="button" class="ghost" data-act="stage">Stage music</button><button type="button" class="ghost" data-act="boss">Boss music</button>
      <button type="button" class="ghost" data-act="rm">Remove</button></span></span></li>`).join('')
    : '<li><span class="muted small">No tracks yet: import one below.</span></li>';
}
$('btn-music').onclick = () => { $('dlg-music').showModal(); refreshMusic().catch((e) => { $('mu-msg').textContent = e.message; }); };
$('mu-file').onchange = () => {
  const f = $('mu-file').files[0];
  if (f && (!$('mu-title').value || $('mu-title').value === S.muAutoTitle)) {   // (a title typed by hand stays)
    S.muAutoTitle = $('mu-title').value = f.name.replace(/\.[^.]+$/, '').replace(/[_-]+/g, ' ');
  }
  const midi = f && /\.midi?$/i.test(f.name);
  document.querySelectorAll('.mu-sf-f').forEach((el) => el.classList.toggle('hidden', !midi));
};
$('mu-list').addEventListener('click', async (e) => {
  const b = e.target.closest('[data-act]'), li = e.target.closest('li[data-cue]');
  if (!b || !li) return;
  const cue = li.dataset.cue;
  if (b.dataset.act === 'play') {   // (XMA tracks have an MP3 preview, made with ffmpeg; PCM ones a WAV)
    const t = (S.index.custom_music || []).find((x) => x.cue === cue);
    if (t && t.codec === 'XMA' && t.preview !== 'mp3') {   // (no ffmpeg when it was imported: nothing to play here)
      $('mu-msg').textContent = `${t.title} has no preview here: previewing XMA music needs ffmpeg (Music tab, Get ffmpeg). It still plays in the game.`;
      return;
    }
    $('mu-audio').src = `/music/${encodeURIComponent(cue)}.${t && t.preview === 'mp3' ? 'mp3' : 'wav'}?v=${Date.now()}`;
    $('mu-audio').play().catch(() => {});
  }
  if ((b.dataset.act === 'stage' || b.dataset.act === 'boss') && S.project) {
    snapshot();
    if (b.dataset.act === 'stage') S.project.bgm = cue; else S.project.bgm_boss = cue;
    fillLevelTab(); fillMusicSelects();
    $('mu-msg').textContent = `${cue} is now the ${b.dataset.act} music`;
  }
  if (b.dataset.act === 'rm' && confirm(`Remove ${cue} from your music library? Levels that use it must pick other music before they can be installed, and music packs made in the Music tab that use it can't be exported without it.`)) {
    try {
      await api('/api/music/remove', { method: 'POST', body: JSON.stringify({ cue }) });
      if (S.project && (S.project.bgm === cue || S.project.bgm_boss === cue)) {
        snapshot();
        if (S.project.bgm === cue) S.project.bgm = 'BGM_1_1';
        if (S.project.bgm_boss === cue) S.project.bgm_boss = 'BGM_1_B1';
        fillLevelTab();
      }
      $('mu-msg').textContent = `Removed ${cue}`;
    } catch (er) { $('mu-msg').textContent = 'Remove failed: ' + er.message; }
    refreshMusic();
  }
});
$('mu-import').onclick = async () => {
  const f = $('mu-file').files[0];
  if (!f) { $('mu-msg').textContent = 'Choose a file first'; return; }
  if (f.size > 40 << 20) { $('mu-msg').textContent = 'Files up to 40 MB'; return; }
  const num = (id) => ($(id).value === '' ? null : +$(id).value);
  const body = { filename: f.name, title: $('mu-title').value.trim(), preset: $('mu-preset').value, loop: $('mu-loop').checked,
                 loop_start: $('mu-loop').checked ? num('mu-ls') : null, loop_end: $('mu-loop').checked ? num('mu-le') : null,
                 volume_db: +$('mu-vol').value || 0, soundfont: /\.midi?$/i.test(f.name) ? $('mu-sf').value : null };
  $('mu-msg').textContent = body.preset === 'xma' ? 'Converting to XMA (this takes a moment)…' : 'Converting…'; $('mu-import').disabled = true;
  try {
    body.data = await new Promise((res, rej) => { const r = new FileReader(); r.onload = () => res(r.result); r.onerror = () => rej(r.error); r.readAsDataURL(f); });
    let r;
    try { r = await api('/api/music/import', { method: 'POST', body: JSON.stringify(body) }); } catch (er) {
      if (er.code !== 'exists' || !confirm('A track with this title already exists. Replace it?')) throw er;
      r = await api('/api/music/import', { method: 'POST', body: JSON.stringify(Object.assign(body, { overwrite: true })) });
    }
    $('mu-msg').textContent = `Imported ${r.track.title}: ${r.track.seconds}s` + (r.track.warning ? ' — ' + r.track.warning : '');
    await refreshMusic();
    if (r.track.codec === 'XMA' && r.track.preview !== 'mp3') {   // (no ffmpeg: Play would be silent, so say so)
      $('mu-msg').textContent += ' — no preview here: previewing XMA music needs ffmpeg (Music tab, Get ffmpeg). It still plays in the game.';
      return;
    }
    $('mu-audio').src = `/music/${encodeURIComponent(r.track.cue)}.${r.track.preview === 'mp3' ? 'mp3' : 'wav'}?v=${Date.now()}`;
  } catch (er) { $('mu-msg').textContent = 'Import failed: ' + er.message; } finally { $('mu-import').disabled = false; }
};
// ---------------------------------------------------------------- area selection (copy / cut / move / delete)
// The area tool selects cells of this level; copying keeps tiles, collision, rooms and objects together as a
// brush. Brushes remember tileset keys (not slots), so they paste into any project.
S.area = null;
S.clipboard = null;
function areaRect() {
  const a = S.area;
  return { x0: Math.min(a.x0, a.x1), y0: Math.min(a.y0, a.y1), w: Math.abs(a.x1 - a.x0) + 1, h: Math.abs(a.y1 - a.y0) + 1 };
}
function areaClear() { S.area = null; renderAreaBar(); }
function renderAreaBar() {
  $('area-bar').classList.toggle('hidden', !S.area);
  if (S.area) { const r = areaRect(); $('area-size').textContent = `${r.w}×${r.h} cells at ${r.x0},${r.y0}`; }
  // "Only this layer": the layer being edited instead of the ticked kinds (which then do not count)
  const one = $('area-one').checked;
  $('area-one-name').textContent = AREA_PARTS[S.layer] ? layerLabel(S.layer) : 'this layer';
  for (const id of ['area-tiles', 'area-phys', 'area-objs']) { $(id).disabled = one; $(id).closest('label').classList.toggle('off', one); }
  placeAreaBar();
}
// The bar goes below the Stage-wide tray where the two would overlap (it is drawn over the tray).
function placeAreaBar() {
  const bar = $('area-bar'), tray = $('tray');
  if (!bar || bar.classList.contains('hidden')) return;
  bar.style.top = '';
  if (!tray || tray.classList.contains('hidden')) return;
  const a = bar.getBoundingClientRect(), t = tray.getBoundingClientRect();
  if (a.left < t.right && a.right > t.left && a.top < t.bottom) bar.style.top = (tray.offsetTop + tray.offsetHeight + 6) + 'px';
}
// What area copy / cut / move / delete / Save area take: the ticked kinds, or only the layer being edited.
const AREA_PARTS = { bg: 'bg', fg: 'fg', hit: 'hit', rooms: 'rooms', enemies: 'enemies', gimmicks: 'gimmicks' };
function layerLabel(l) { const el = document.querySelector(`#layers li[data-layer="${l}"] .nm`); return el ? el.textContent : l; }
function areaParts() {
  if ($('area-one').checked) return new Set(AREA_PARTS[S.layer] ? [AREA_PARTS[S.layer]] : []);
  const s = new Set();
  if ($('area-tiles').checked) s.add('fg').add('bg');
  if ($('area-phys').checked) s.add('hit').add('rooms');
  if ($('area-objs').checked) s.add('enemies').add('gimmicks');
  return s;
}
// The parts a brush carries (in the same words)
function brushParts(b) {
  const s = new Set();
  if (b.useFg) s.add('fg');
  if (b.useBg) s.add('bg');
  if (b.useHit) s.add('hit');
  if (b.useRooms) s.add('rooms');
  if (b.ents && (b.ents.enemies.length || b.ents.spawners.length)) s.add('enemies');
  if (b.ents && b.ents.gimmicks.length) s.add('gimmicks');
  return s;
}
// A brush cut down to one part (the clipboard itself is left as it is)
function brushPart(b, part) {
  const c = Object.assign({}, b, { useFg: part === 'fg' && b.useFg, useBg: part === 'bg' && b.useBg, useHit: part === 'hit' && b.useHit,
                                   useRooms: part === 'rooms' && b.useRooms, ents: null });
  if (b.ents && (part === 'enemies' || part === 'gimmicks')) {
    c.ents = { enemies: part === 'enemies' ? b.ents.enemies : [], spawners: part === 'enemies' ? b.ents.spawners : [],
               gimmicks: part === 'gimmicks' ? b.ents.gimmicks : [] };
  }
  return c;
}
// Why an area action cannot go ahead ('' when it can): nothing to take; with "only this layer", the layer locked (for
// cut, move and delete) or none of its objects in the area (an empty copy would only lose the selection).
function areaWhyNot(changes) {
  const parts = areaParts();
  if (!$('area-one').checked) return parts.size ? '' : 'Tick tiles, collision + rooms or objects first';
  const part = [...parts][0];
  if (!part) return `Only this layer is ticked, and the ${layerLabel(S.layer)} layer has no cells to copy: pick a tiles, collision, rooms, enemies or gimmicks layer, or untick it`;
  if (changes && S.locked.has(part)) return `The ${layerLabel(part)} layer is locked: unlock it to cut, move or delete there`;
  if (part === 'enemies' || part === 'gimmicks') {
    const r = areaRect(), e = copyObjects(place(), r.x0, r.y0, r.w, r.h, S.project.width, S.project.height);
    if (part === 'enemies' ? !(e.enemies.length + e.spawners.length) : !e.gimmicks.length) {
      return `There are no ${part === 'enemies' ? 'enemies or spawner areas' : 'gimmicks'} in the area`;
    }
  }
  return '';
}
function drawArea(ctx, z) {
  if (!S.area) return;
  const r = areaRect();
  ctx.fillStyle = 'rgba(76,201,176,.10)';
  ctx.fillRect(r.x0 * CELL, r.y0 * CELL, r.w * CELL, r.h * CELL);
  ctx.strokeStyle = '#4cc9b0'; ctx.lineWidth = 1.5 / z; ctx.setLineDash([5 / z, 4 / z]);
  ctx.strokeRect(r.x0 * CELL, r.y0 * CELL, r.w * CELL, r.h * CELL); ctx.setLineDash([]);
}
function areaBrush() {
  const p = S.project, r = areaRect(), n = r.w * r.h, parts = areaParts();
  const b = { w: r.w, h: r.h, fg: new Uint32Array(n), bg: new Uint32Array(n), hit: new Uint32Array(n),
              useFg: parts.has('fg'), useBg: parts.has('bg'), useHit: parts.has('hit'), useRooms: parts.has('rooms'), ents: null, source: null,
              tilesets: p.tilesets.slice(), from: 'area' };
  const idx = new Array(n);
  for (let y = 0; y < r.h; y++) for (let x = 0; x < r.w; x++) {
    const i = (r.y0 + y) * p.width + r.x0 + x, j = y * r.w + x;
    b.fg[j] = p.fg[i]; b.bg[j] = p.bg[i]; b.hit[j] = p.hit[i]; idx[j] = i;
  }
  b.shapes = brushShapesOf(p, b.hit, idx);   // (custom shapes go by identity: a paste gives them codes in the rooms they land in)
  if (parts.has('enemies') || parts.has('gimmicks')) {
    b.ents = copyObjects(place(), r.x0, r.y0, r.w, r.h, p.width, p.height);
    if (!parts.has('enemies')) { b.ents.enemies = []; b.ents.spawners = []; }
    if (!parts.has('gimmicks')) b.ents.gimmicks = [];
  }
  return b;
}
// Clear the selected contents (tiles / physics / objects as ticked) without taking an undo step itself.
function areaWipe() {
  const p = S.project, r = areaRect(), parts = areaParts();
  let full = false;
  for (let y = r.y0; y < r.y0 + r.h; y++) for (let x = r.x0; x < r.x0 + r.w; x++) {
    const i = y * p.width + x;
    if (parts.has('fg') && !S.locked.has('fg')) p.fg[i] = 0;
    if (parts.has('bg') && !S.locked.has('bg')) p.bg[i] = 0;
    if (parts.has('hit') && !S.locked.has('hit')) p.hit[i] &= ~0xFF;
    if (parts.has('rooms') && !S.locked.has('rooms') && !shapeMoveCell(p, i, 0)) full = true;   // (a shape keeps its shape in room 0)
  }
  if (full) shapeRoomFull(0);
  if (parts.has('enemies') || parts.has('gimmicks')) {
    const pl = place(), px0 = r.x0 * CELL, py0 = r.y0 * CELL, px1 = (r.x0 + r.w) * CELL, py1 = (r.y0 + r.h) * CELL;
    const inside = (x, y) => x >= px0 && x < px1 && y >= py0 && y < py1;
    if (parts.has('enemies') && !S.locked.has('enemies')) {
      pl.enemies = pl.enemies.filter((e) => !inside(xPx(e.x), Y(e.y)));
      pl.spawners = pl.spawners.filter((e) => !inside(e.x1, Y(e.y1)));
    }
    if (parts.has('gimmicks') && !S.locked.has('gimmicks')) {
      // Only objects inside the area go. A kept object whose trigger went keeps its place under the nearest kept
      // ancestor (or becomes a root), so a door outside the area is never removed with a switch inside it.
      const keep = [], stack = [];   // stack: [orig depth, new depth or -1 if removed]
      for (const g of pl.gimmicks) {
        const d = depthOf(g.name);
        while (stack.length && stack[stack.length - 1][0] >= d) stack.pop();
        let parentNew = -1;
        for (let k = stack.length - 1; k >= 0; k--) if (stack[k][1] >= 0) { parentNew = stack[k][1]; break; }
        if ((g.x || g.y) && inside(GY(g.x), Math.max(0, GY(g.y)))) { stack.push([d, -1]); continue; }
        const nd = d ? parentNew + 1 : 0;
        if (nd !== d) setDepth(g, nd);
        stack.push([d, nd]);
        if (!(g.x || g.y) && baseName(g.name) === 'setItem') {
          const w = hexWords(g.params || ''), rest = [];
          for (let k = 0; k + 2 < w.length; k += 3) if (!inside(w[k] | 0, w[k + 1] | 0)) rest.push(w[k], w[k + 1], w[k + 2]);
          g.params = wordsHex(rest);
        }
        keep.push(g);
      }
      pl.gimmicks = keep;
    }
  }
  S.sel = null;
  invalidate(r.x0, r.y0, r.x0 + r.w, r.y0 + r.h);
  S.roomsDirty = true;
}
function areaCopy(cut) {
  if (!S.area) return false;
  const why = areaWhyNot(cut);
  if (why) { status(why, true); return false; }
  S.clipboard = areaBrush(); S.lastCopy = 'area';
  if (cut) { snapshot(); areaWipe(); renderScript(); showProps(); }
  const ec = S.clipboard.ents ? S.clipboard.ents.enemies.length + S.clipboard.ents.spawners.length + S.clipboard.ents.gimmicks.length : 0;
  const only = $('area-one').checked ? ` (${layerLabel(S.layer)} only)` : '';
  status(`${cut ? 'Cut' : 'Copied'} ${S.clipboard.w}×${S.clipboard.h} cells${ec ? `, ${ec} objects` : ''}${only} — Ctrl+V to paste`);
  draw();
  return true;
}
// Paste: with "only this layer" ticked, only the copied cells' part for the layer being edited goes down (a copy
// that holds one part only puts that part down, whatever the layer).
function areaPaste() {
  if (!S.clipboard) return;
  let b = S.clipboard, note = '';
  if ($('area-one').checked) {
    const has = brushParts(b), want = AREA_PARTS[S.layer];
    if (want && has.has(want)) { if (has.size > 1) { b = brushPart(b, want); note = ` (${layerLabel(S.layer)} only)`; } }
    else if (has.size === 1) { const only = [...has][0]; b = brushPart(b, only); note = ` (its ${layerLabel(only)})`; }
    else {
      const names = [...has].map(layerLabel).join(', ');
      status(has.size ? `The copied cells have no ${layerLabel(S.layer)} part (they hold ${names}): pick one of those layers, or untick “only this layer”`
        : 'The copied cells hold nothing to paste', true);
      return;
    }
  }
  S.brush = b; clearPickedPieces();
  $('brush-info').textContent = `Brush: ${S.brush.w}×${S.brush.h} cells from this level${note}`;
  const tileParts = ['fg', 'bg', 'hit', 'rooms'].filter((k) => brushParts(b).has(k));
  // Objects alone stay on the Enemies / Gimmicks layer (so the next copy or paste there is that layer again), with the
  // Brush shown there for them; anything with cells goes to the tile layer it carries (the Brush paints there).
  const stay = !tileParts.length && ['enemies', 'gimmicks'].includes(S.layer);   // (from another layer they go to the Foreground)
  const tiles = tileParts.filter((k) => k === 'fg' || k === 'bg');   // (collision + rooms alone: the Collision layer, where they show)
  if (!stay && !['bg', 'fg', 'hit', 'rooms'].includes(S.layer)) setLayer(tileParts.length === 1 ? tileParts[0] : tiles.length || !tileParts.length ? 'fg' : tileParts[0]);
  setTool('stamp');
  if (stay) document.querySelector('#toolbar [data-tool="stamp"]').classList.remove('hidden');   // (setLayer hides it again)
  status('Click where the top-left corner should go' + note);
}
function areaDelete() {
  if (!S.area) return;
  const why = areaWhyNot(true);
  if (why) { status(why, true); return; }
  snapshot(); areaWipe(); renderScript(); showProps(); draw();
  status('Deleted the selected contents' + ($('area-one').checked ? ` (${layerLabel(S.layer)} only)` : ''));
}
$('area-copy').onclick = () => areaCopy(false);
$('area-cut').onclick = () => areaCopy(true);
$('area-move').onclick = () => { if (areaCopy(true)) { areaClear(); areaPaste(); } };
// "Only this layer" is remembered in this browser
try { $('area-one').checked = localStorage.getItem('hod-area-one') === '1'; } catch (er) { /* storage blocked */ }
$('area-one').onchange = () => {
  try { localStorage.setItem('hod-area-one', $('area-one').checked ? '1' : '0'); } catch (er) { /* private mode */ }
  renderAreaBar();
};
renderAreaBar();
$('area-del').onclick = areaDelete;
// Painted tiles to the other layer: the area's foreground and background tiles change places (a cell keeps its own
// tile and tileset; only the layer it is drawn on changes, so the picture stays the same tile).
function areaSwapLayers() {
  if (!S.area) return;
  if (S.locked.has('fg') || S.locked.has('bg')) { status('Unlock the Foreground and Background layers to swap them', true); return; }
  const p = S.project, r = areaRect();
  let toBg = 0, toFg = 0;
  for (let y = r.y0; y < r.y0 + r.h; y++) for (let x = r.x0; x < r.x0 + r.w; x++) {
    const i = y * p.width + x;
    if (p.fg[i]) toBg++;
    if (p.bg[i]) toFg++;
  }
  if (!toBg && !toFg) { status('No tiles in the area to swap', true); return; }
  snapshot();
  for (let y = r.y0; y < r.y0 + r.h; y++) for (let x = r.x0; x < r.x0 + r.w; x++) {
    const i = y * p.width + x, f = p.fg[i];
    p.fg[i] = p.bg[i]; p.bg[i] = f;
  }
  // Placed tileset prefabs whose tiles moved stay as loose tiles (a placed prefab belongs to one layer's tile sheet);
  // said here, not as "painted over". The tiles themselves are all kept.
  let loosened = 0;
  if (p.prefabs && p.prefabs.length) {
    const before = p.prefabs.length;
    p.prefabs = p.prefabs.filter(tpIntact);
    loosened = before - p.prefabs.length;
    if (S.tpSel && !p.prefabs.some((i) => i.id === S.tpSel)) S.tpSel = null;
    S.tpEdits = S.edits;
  }
  S.chunks.clear(); S.dirty = true; showProps(); draw();
  status(`Swapped layers: ${toBg} tile(s) to the background, ${toFg} to the foreground` +
         (loosened ? `; ${loosened} placed prefab(s) in the area are loose tiles now (their tiles are kept)` : '') + ' (Ctrl+Z undoes)');
}
$('area-swap').onclick = areaSwapLayers;
$('area-close').onclick = () => { areaClear(); draw(); };


// ---------------------------------------------------------------- prefabs (saved areas, reusable in any level)
// A small name dialog (window.prompt does not exist in every host browser).
function askName(title, label, value) {
  return new Promise((resolve) => {
    $('dlg-name-title').textContent = title; $('dlg-name-label').textContent = label; $('dlg-name-input').value = value || '';
    const done = (v) => { $('dlg-name').close(); resolve(v); };
    $('dlg-name-ok').onclick = (e) => { e.preventDefault(); done($('dlg-name-input').value.trim()); };
    $('dlg-name-cancel').onclick = (e) => { e.preventDefault(); done(''); };
    $('dlg-name').showModal(); $('dlg-name-input').select();
  });
}
function clearPickedPieces(keep) {   // the highlighted saved prefab / game room is not the brush any more
  document.querySelectorAll('#prefab-list li.active, #gameroom-list li.active, #tp-list li.active').forEach((x) => { if (x !== keep) x.classList.remove('active'); });
}
function brushToJson(b) {
  return { w: b.w, h: b.h, fg: b64FromTyped(b.fg), bg: b64FromTyped(b.bg), ...hitToSave(b.hit, {}),
           useFg: b.useFg, useBg: b.useBg, useHit: b.useHit, useRooms: b.useRooms, tilesets: b.tilesets, ents: b.ents, spawner_x: 'px',
           ...(b.shapes ? { shapes: Array.from(b.shapes, (k) => k || null) } : {}) };   // (custom shapes by identity)
}
function brushFromJson(j) {
  const n = j.w * j.h;
  // An area saved by an earlier editor (no spawner_x) holds its spawners' x from the area's left edge at twice the
  // pixels that editor showed (it took spawner x for pixels × 2): halved, they land where it showed them. (Spawners it
  // took from a level copied whole from a game stage were right in game only where the area came from; that place
  // was not saved, so those can't be put back exactly: the caller asks to check them, see oldSpawners.)
  let oldSpawners = 0;
  if (j.spawner_x !== 'px' && j.ents && Array.isArray(j.ents.spawners) && j.ents.spawners.length) {
    oldSpawners = j.ents.spawners.length;
    j.ents = Object.assign({}, j.ents, { spawners: j.ents.spawners.map((s) => Object.assign({}, s, { x1: Math.round((s.x1 | 0) / 2), x2: Math.round((s.x2 | 0) / 2) })) });
    j.spawner_x = 'px';
  }
  return { oldSpawners, w: j.w, h: j.h, fg: typedFromB64(j.fg, Uint32Array, n), bg: typedFromB64(j.bg, Uint32Array, n), hit: hitFromSave(j, n),
           useFg: j.useFg, useBg: j.useBg, useHit: j.useHit, useRooms: j.useRooms, tilesets: j.tilesets, ents: j.ents, source: null, from: 'prefab',
           shapes: brushShapesFromJson(j.shapes, n) };
}
// A saved area's custom shapes ("<mod uuid>/<shape id>" per cell, or null), checked; null when it has none
function brushShapesFromJson(v, n) {
  if (!Array.isArray(v) || v.length !== n) return null;
  const ok = (k) => typeof k === 'string' && k.includes('/') && SHAPE_UUID_RE.test(shapeKeySplit(k)[0]) && SHAPE_ID_RE.test(shapeKeySplit(k)[1]);
  const out = v.map((k) => (ok(k) ? k : null));
  return out.some((k) => k) ? out : null;
}
// Thumbnail: the area as it looks on the map (background + foreground tiles), at most 256 px wide.
function prefabThumb(b) {
  const s = Math.min(4, 256 / (b.w * CELL), 192 / (b.h * CELL)), c = document.createElement('canvas');   // at most 256×192
  c.width = Math.max(1, Math.round(b.w * CELL * s)); c.height = Math.max(1, Math.round(b.h * CELL * s));
  const ctx = c.getContext('2d');
  ctx.imageSmoothingEnabled = false;
  ctx.fillStyle = '#000'; ctx.fillRect(0, 0, c.width, c.height);
  for (let y = 0; y < b.h; y++) for (let x = 0; x < b.w; x++) {
    const i = y * b.w + x;
    for (const v of [b.useBg ? b.bg[i] : 0, b.useFg ? b.fg[i] : 0]) {   // (only the tiles it carries)
      if (!v) continue;
      const key = b.tilesets[(v >>> 24) - 1], a = S.atlases[key];
      if (!a || !a.ready) continue;
      const tile = v & 0x7FFFFF, im = (v & 0x800000) ? a.bg : a.fg;
      ctx.drawImage(im, (tile % ATLAS_COLS) * CELL, Math.floor(tile / ATLAS_COLS) * CELL, CELL, CELL, x * CELL * s, y * CELL * s, CELL * s, CELL * s);
    }
  }
  return c.toDataURL('image/png');
}
async function refreshPrefabs() {
  const r = await api('/api/prefabs'), groups = new Map();
  for (const f of r.prefabs) { const g = f.level || ''; if (!groups.has(g)) groups.set(g, []); groups.get(g).push(f); }
  // Grouped by the level each was saved from (older ones, from before that was noted, last).
  const order = [...groups.keys()].sort((a, b) => (!a) - (!b) || a.localeCompare(b));
  $('prefab-list').innerHTML = order.map((g) => `<li class="grp">${esc(g || 'Other levels')}</li>` + groups.get(g).map((f) => `<li data-name="${esc(f.name)}" title="${esc(f.name)} — ${f.w}×${f.h} cells${f.objects ? ', ' + f.objects + ' objects' : ''}">
      <img src="${esc(f.thumb)}?v=${Date.now()}" alt=""><span class="nm">${esc(f.name)}</span><button type="button" class="x" title="Delete saved area">×</button></li>`).join('')).join('');
}
$('prefab-list').addEventListener('click', async (e) => {
  const li = e.target.closest('li[data-name]');
  if (!li) return;
  const name = li.dataset.name;
  if (e.target.classList.contains('x')) {
    if (confirm(`Delete the saved area “${name}”?`)) { await api('/api/prefab/remove', { method: 'POST', body: JSON.stringify({ name }) }); refreshPrefabs(); }
    return;
  }
  const j = await (await fetch(`/prefabs/${encodeURIComponent(name)}.json`, { cache: 'no-store' })).json();
  S.brush = brushFromJson(j.brush);
  await Promise.all(S.brush.tilesets.map((k) => ensureAtlas(k).catch(() => {})));
  document.querySelectorAll('#prefab-list li, #gameroom-list li').forEach((x) => x.classList.toggle('active', x === li));
  $('brush-info').textContent = `Brush: saved area “${name}” (${S.brush.w}×${S.brush.h})`;
  if (!['bg', 'fg', 'hit', 'rooms'].includes(S.layer)) setLayer('fg');
  setTool('stamp');
  if (S.brush.oldSpawners) {
    status(`Saved area “${name}” ready, saved by an earlier editor: its ${S.brush.oldSpawners} spawner area${S.brush.oldSpawners > 1 ? 's' : ''} ` +
           `will be placed where that editor showed ${S.brush.oldSpawners > 1 ? 'them' : 'it'}. Check ${S.brush.oldSpawners > 1 ? 'them' : 'it'} after painting (earlier editors drew ` +
           `spawners at half their x), and save the area again to keep ${S.brush.oldSpawners > 1 ? 'them' : 'it'} as ${S.brush.oldSpawners > 1 ? 'they are' : 'it is'} now`, true);
  } else status(`Saved area “${name}” ready: click the map to place it`);
});
// ---------------------------------------------------------------- tileset prefabs (named pieces of one tileset, placed as one object)
// Definitions live per game tileset on the server (prefabs/tilesets/<key>.json, hodlib/tile_prefabs.py). Placing one
// writes its tiles (with the tileset's own physics) into the level like any brush, and records an instance in
// p.prefabs = [{id, key, prefab, version, layer, x, y, w, h, tiles}]: the editor's own note that those cells are one
// piece. The game never sees it (the level's tiles are the level), so export, share packs and the loader are as before.
// An instance carries the tiles it was placed with: when its cells no longer show them (painted over, cut, undone
// elsewhere) it is let go and the tiles stay as loose tiles.
const TP = { defs: new Map(), phys: new Map(), physNow: new Map(), tab: 'tiles', scope: 'set', clip: null, sugg: null };
function tpLevelLabel(key) {
  const s = S.index && S.index.stages.find((x) => x.key === key);
  return s ? `Chapter ${s.def.chapter}` + (s.package ? ` · ${pkgName(s.package)}` : '') : key;
}
function tpLevelOrder(key) {   // base game, then the official DLC, each in chapter order (as the tileset list)
  const s = S.index && S.index.stages.find((x) => x.key === key);
  return s ? (s.package ? 1000 : 0) + s.def.chapter : 1e6;
}
async function tpDefs(key, reload = false) {
  if (!reload && TP.defs.has(key)) return TP.defs.get(key);
  const r = await api('/api/tileprefabs?key=' + encodeURIComponent(key));
  TP.defs.set(key, r.prefabs);
  return r.prefabs;
}
async function tpPhysics(key, layer) {   // the tileset's tile physics, as the Tiles tab shows them (with saved changes)
  const k = key + '|' + layer;
  if (!TP.phys.has(k)) {
    TP.phys.set(k, Promise.all([fetch(`/library/${key}/stage.json`).then((r) => r.json()), api('/api/library-physics?key=' + key)])
      .then(([meta, over]) => {
        const c = meta['tile_collision_' + layer].slice();
        for (const [t, v] of Object.entries(over[layer] || {})) c[+t] = v;
        TP.physNow.set(k, c);   // (for lifting pieces, which can't wait)
        return c;
      }).catch((e) => { TP.phys.delete(k); throw e; }));
  }
  return TP.phys.get(k);
}
const tpCell = (slot, layer, t) => (t ? ((slot << 24) | (layer === 'bg' ? 0x800000 : 0) | t) >>> 0 : 0);
async function tpBrush(key, pf) {
  const coll = await tpPhysics(key, pf.layer), n = pf.w * pf.h, bg = pf.layer === 'bg';
  const b = { w: pf.w, h: pf.h, fg: new Uint32Array(n), bg: new Uint32Array(n), hit: new Uint32Array(n), mask: new Uint8Array(n),
              useFg: !bg, useBg: bg, useHit: true, useRooms: false, ents: null, source: key, from: 'tileprefab',
              prefab: { key, id: pf.id, version: pf.version, layer: pf.layer, name: pf.name, w: pf.w, h: pf.h, tiles: pf.tiles.slice() } };
  for (let i = 0; i < n; i++) {
    const t = pf.tiles[i];
    b.mask[i] = t ? 1 : 0;   // empty cells of the piece leave the level as it is
    (bg ? b.bg : b.fg)[i] = tpCell(1, pf.layer, t);   // (slot 1 is re-based to this level's slot on stamping)
    b.hit[i] = t ? coll[t] || 0 : 0;
  }
  return b;
}
function tpThumb(key, pf) {
  const s = Math.min(4, 128 / (pf.w * CELL), 96 / (pf.h * CELL)), c = document.createElement('canvas');
  c.width = Math.max(1, Math.round(pf.w * CELL * s)); c.height = Math.max(1, Math.round(pf.h * CELL * s));
  const ctx = c.getContext('2d'), a = S.atlases[key];
  ctx.imageSmoothingEnabled = false;
  if (a && a.ready) {
    const im = pf.layer === 'bg' ? a.bg : a.fg;
    for (let y = 0; y < pf.h; y++) for (let x = 0; x < pf.w; x++) {
      const t = pf.tiles[y * pf.w + x];
      if (t) ctx.drawImage(im, (t % ATLAS_COLS) * CELL, Math.floor(t / ATLAS_COLS) * CELL, CELL, CELL, x * CELL * s, y * CELL * s, CELL * s, CELL * s);
    }
  }
  return c.toDataURL('image/png');
}

// ---- instances in the level
function tpInstances() { const p = S.project; if (!p.prefabs) p.prefabs = []; return p.prefabs; }
function tpIntact(inst) {   // do the level's cells still show the tiles this piece was placed with?
  const p = S.project, slot = p.tilesets.indexOf(inst.key) + 1, grid = inst.layer === 'bg' ? p.bg : p.fg;
  if (!slot || inst.x < 0 || inst.y < 0 || inst.x + inst.w > p.width || inst.y + inst.h > p.height) return false;
  for (let y = 0; y < inst.h; y++) for (let x = 0; x < inst.w; x++) {
    const t = inst.tiles[y * inst.w + x];
    if (t && grid[(inst.y + y) * p.width + inst.x + x] !== tpCell(slot, inst.layer, t)) return false;
  }
  return true;
}
// After every edit (snapshot()/touch() count them): pieces whose cells were painted over become loose tiles.
function tpSync() {
  const p = S.project;
  if (!p || !p.prefabs || !p.prefabs.length || S.tpEdits === S.edits || (drag && drag.tpmove)) return;
  S.tpEdits = S.edits;
  const before = p.prefabs.length;
  p.prefabs = p.prefabs.filter(tpIntact);
  if (S.tpSel && !p.prefabs.some((i) => i.id === S.tpSel)) S.tpSel = null;
  if (p.prefabs.length < before && !(drag && drag.paint)) status(`${before - p.prefabs.length} placed prefab(s) were painted over: their tiles are loose tiles now`);
}
// A prefab brush just stamped a whole copy at cx, cy: note it as one piece (a clipped or locked stamp is just tiles).
function tpRecord(cx, cy, clip) {
  const b = S.brush, pf = b.prefab, p = S.project;
  if (S.locked.has(pf.layer) || cx < 0 || cy < 0 || cx + pf.w > p.width || cy + pf.h > p.height) return;
  if (clip && (cx + pf.w - 1 > clip.x1 || cy + pf.h - 1 > clip.y1)) return;
  const list = tpInstances().filter((i) => !(i.x === cx && i.y === cy && i.layer === pf.layer && i.key === pf.key && i.prefab === pf.id));
  list.push({ id: newId(), key: pf.key, prefab: pf.id, version: pf.version, layer: pf.layer, x: cx, y: cy, w: pf.w, h: pf.h, tiles: pf.tiles.slice() });
  S.project.prefabs = list;
  S.tpEdits = null;   // checked again on the next draw (it may cover an older piece)
}
function tpAt(cx, cy, layer) {   // the topmost piece of this layer under a cell (latest placed wins)
  const list = S.project.prefabs || [];
  for (let k = list.length - 1; k >= 0; k--) {
    const i = list[k];
    if (i.layer === layer && cx >= i.x && cy >= i.y && cx < i.x + i.w && cy < i.y + i.h) return i;
  }
  return null;
}
// Does this cell's collision belong to the piece's tile there? Only if it is still that tile's physics (hand-painted
// collision is the level's own) and, for a background piece, no foreground tile sits on the cell (that one owns it).
// Without the tileset's physics loaded, a foreground piece owns its cells and a background piece none.
function tpOwnsCollision(inst, t, i) {
  const p = S.project, phys = TP.physNow.get(inst.key + '|' + inst.layer);
  if (S.locked.has('hit') || (inst.layer === 'bg' && p.fg[i])) return false;
  return phys ? (p.hit[i] & 0xFF) === (phys[t] || 0) : inst.layer === 'fg';
}
// Lift a piece out of the level: its tiles go, and its collision where the piece brought it (rooms stay).
// Returns what it held.
function tpLift(inst) {
  const p = S.project, grid = inst.layer === 'bg' ? p.bg : p.fg, held = [];
  for (let y = 0; y < inst.h; y++) for (let x = 0; x < inst.w; x++) {
    const gx = inst.x + x, gy = inst.y + y, t = inst.tiles[y * inst.w + x];
    if (!t || !inBounds(gx, gy)) { held.push(null); continue; }
    const i = gy * p.width + gx, owns = tpOwnsCollision(inst, t, i);
    held.push({ v: grid[i], coll: owns ? p.hit[i] & 0xFF : null });
    if (!S.locked.has(inst.layer)) grid[i] = 0;
    if (owns) p.hit[i] &= ~0xFF;
  }
  invalidate(inst.x, inst.y, inst.x + inst.w, inst.y + inst.h);
  return held;
}
function tpDrop(inst, held, nx, ny) {
  const p = S.project, grid = inst.layer === 'bg' ? p.bg : p.fg;
  for (let y = 0; y < inst.h; y++) for (let x = 0; x < inst.w; x++) {
    const c = held[y * inst.w + x], gx = nx + x, gy = ny + y;
    if (!c || !inBounds(gx, gy)) continue;
    const i = gy * p.width + gx;
    if (!S.locked.has(inst.layer)) grid[i] = c.v;
    if (c.coll !== null && !S.locked.has('hit') && (inst.layer === 'fg' || !p.fg[i])) p.hit[i] = (p.hit[i] & ~0xFF) | c.coll;
  }
  inst.x = nx; inst.y = ny;
  invalidate(nx, ny, nx + inst.w, ny + inst.h);
}
function tpDelete() {
  const inst = (S.project.prefabs || []).find((i) => i.id === S.tpSel);
  if (!inst || inst.layer !== S.layer) return false;   // (a piece of the other tile layer is not what is shown)
  if (S.locked.has(inst.layer)) { status('That layer is locked', true); return true; }
  snapshot();
  tpLift(inst);
  S.project.prefabs = S.project.prefabs.filter((i) => i !== inst);
  S.tpSel = null; S.tpEdits = null;
  status(`Deleted the placed prefab (its tiles, and the collision it brought, are gone)`);
  draw();
  return true;
}
async function tpCopy() {
  const inst = (S.project.prefabs || []).find((i) => i.id === S.tpSel);
  if (!inst || inst.layer !== S.layer) return false;
  const defs = await tpDefs(inst.key).catch(() => []);
  // The prefab as it is defined now (a copy of a deleted one: the tiles this piece shows).
  TP.clip = { key: inst.key, pf: defs.find((d) => d.id === inst.prefab) ||
              { id: inst.prefab, version: inst.version, layer: inst.layer, w: inst.w, h: inst.h, tiles: inst.tiles, name: 'copy' } };
  S.lastCopy = 'prefab';
  status(`Copied the prefab “${TP.clip.pf.name}” — Ctrl+V, then click where it goes`);
  return true;
}
async function tpPaste() {
  if (!TP.clip) return false;
  await tpPick(TP.clip.key, TP.clip.pf);
  return true;
}
function drawPrefabInstances(ctx, z) {
  if (!S.project || !S.project.prefabs || !['bg', 'fg'].includes(S.layer)) return;
  const showAll = S.tool === 'select';
  for (const i of S.project.prefabs) {
    if (i.layer !== S.layer) continue;
    const sel = i.id === S.tpSel;
    if (!sel && !showAll) continue;
    ctx.strokeStyle = sel ? '#ffd166' : 'rgba(255,209,102,.45)'; ctx.lineWidth = (sel ? 2 : 1) / z;
    ctx.setLineDash(sel ? [] : [4 / z, 3 / z]);
    ctx.strokeRect(i.x * CELL, i.y * CELL, i.w * CELL, i.h * CELL);
    ctx.setLineDash([]);
  }
}
// The level was resized with its old corner at dx, dy: the pieces go with their tiles.
function tpShift(dx, dy) { for (const i of S.project.prefabs || []) { i.x += dx; i.y += dy; } S.tpEdits = null; }

// Bring placed pieces in line with their definitions (a definition was edited or deleted since). Everything is fetched
// first and then changed in one go (`before` runs once, right before the first change: the undo snapshot). A piece is
// updated only when that changes nothing but the piece: its new cells must be empty on its layer, and collision changes
// only where it is still what the old tiles brought (and, under a background piece, no foreground tile owns it).
// Otherwise the piece is let go as loose tiles. Returns how many pieces were updated and let go.
async function tpFollowDefs(keys, before) {
  const p = S.project, got = new Map();
  for (const key of keys) {
    try { got.set(key, { defs: await tpDefs(key, true), phys: { fg: await tpPhysics(key, 'fg'), bg: await tpPhysics(key, 'bg') } }); }
    catch (e) { /* unknown now: leave its pieces as they are */ }
  }
  if (S.project !== p) return { updated: 0, freed: 0 };   // another level was opened meanwhile
  let updated = 0, freed = 0, started = false;
  const start = () => { if (!started) { started = true; if (before) before(); } };
  for (const inst of p.prefabs || []) {
    const g = got.get(inst.key);
    if (!g) continue;
    const d = g.defs.find((x) => x.id === inst.prefab);
    if (!d) { start(); inst.gone = true; freed++; continue; }   // its prefab was deleted: the tiles stay, loose
    if ((d.version || 1) === (inst.version || 1)) continue;
    if (S.locked.has(inst.layer)) continue;   // (it follows once the layer is unlocked and the level opened again)
    start();
    if (d.layer !== inst.layer || !tpIntact(inst) || !tpFits(inst, d)) { inst.gone = true; freed++; continue; }
    tpReplace(inst, d, g.phys[inst.layer]);
    updated++;
  }
  p.prefabs = (p.prefabs || []).filter((i) => !i.gone);
  S.tpEdits = null;
  return { updated, freed };
}
// Would the new definition, put where the piece is, cover only the piece's own cells or empty ones of its layer?
function tpFits(inst, d) {
  const p = S.project, grid = inst.layer === 'bg' ? p.bg : p.fg;
  if (inst.x + d.w > p.width || inst.y + d.h > p.height) return false;
  for (let y = 0; y < d.h; y++) for (let x = 0; x < d.w; x++) {
    if (!d.tiles[y * d.w + x]) continue;
    const own = x < inst.w && y < inst.h && inst.tiles[y * inst.w + x];
    if (!own && grid[(inst.y + y) * p.width + inst.x + x]) return false;
  }
  return true;
}
function tpReplace(inst, d, phys) {
  const p = S.project, grid = inst.layer === 'bg' ? p.bg : p.fg, slot = p.tilesets.indexOf(inst.key) + 1;
  const w = Math.max(inst.w, d.w), h = Math.max(inst.h, d.h);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    const was = x < inst.w && y < inst.h ? inst.tiles[y * inst.w + x] : 0, now = x < d.w && y < d.h ? d.tiles[y * d.w + x] : 0;
    if (was === now) continue;
    const i = (inst.y + y) * p.width + inst.x + x;
    grid[i] = tpCell(slot, inst.layer, now);
    if (!S.locked.has('hit') && (inst.layer === 'fg' || !p.fg[i]) && (p.hit[i] & 0xFF) === (was ? phys[was] || 0 : 0))
      p.hit[i] = (p.hit[i] & ~0xFF) | (now ? phys[now] || 0 : 0);
  }
  invalidate(inst.x, inst.y, inst.x + w, inst.y + h);
  Object.assign(inst, { version: d.version, w: d.w, h: d.h, tiles: d.tiles.slice() });
}
async function tpAfterOpen() {
  const p = S.project;
  if (!p.prefabs || !p.prefabs.length) return;
  const keys = [...new Set(p.prefabs.map((i) => i.key))];
  const r = await tpFollowDefs(keys, () => snapshot());   // (one undo step: Ctrl+Z puts the level back as it was saved)
  if (S.project !== p) return;
  if (r.updated || r.freed) {
    status(`${r.updated ? r.updated + ' placed prefab(s) follow their edited definitions' : ''}` +
           `${r.updated && r.freed ? '; ' : ''}${r.freed ? r.freed + ' are loose tiles now (prefab deleted, painted over, or no room for its new size)' : ''}` +
           ' — Ctrl+Z undoes it; save to keep it');
  }
  draw();
}

// ---- the Prefabs tab
function tpSetTab(tab) {
  TP.tab = tab;
  document.querySelectorAll('#t-tabs [data-ttab]').forEach((b) => b.classList.toggle('active', b.dataset.ttab === tab));
  document.querySelectorAll('.ttab-tiles').forEach((el) => el.classList.toggle('hidden', tab !== 'tiles'));
  document.querySelectorAll('.ttab-prefabs').forEach((el) => el.classList.toggle('hidden', tab !== 'prefabs'));
  if (tab === 'prefabs') tpRender(); else drawTiles();
}
document.querySelectorAll('#t-tabs [data-ttab]').forEach((b) => { b.onclick = () => tpSetTab(b.dataset.ttab); });
$('tp-scope').onchange = () => { TP.scope = $('tp-scope').value; tpRender(); };
function tpItem(key, pf) {
  return `<li data-key="${esc(key)}" data-id="${esc(pf.id)}" title="${esc(pf.name)} — ${pf.w}×${pf.h} cells, ${pf.layer === 'bg' ? 'background' : 'foreground'}">
    <img src="${tpThumb(key, pf)}" alt=""><span class="nm">${esc(pf.name)}</span>
    <span class="ed"><button type="button" data-act="rename" title="Rename">✎</button><button type="button" data-act="edit" title="Replace its tiles with the tiles selected on the Tiles tab or the area selected on the map">⟲</button></span>
    <button type="button" class="x" data-act="delete" title="Delete prefab">×</button></li>`;
}
async function tpRender() {
  const ul = $('tp-list'), token = (TP.token || 0) + 1;
  TP.token = token;
  let groups;   // [[label, key, prefabs]]
  try {
    if (TP.scope === 'all') {
      const r = await api('/api/tileprefabs/all');
      for (const [k, v] of Object.entries(r.tilesets)) TP.defs.set(k, v);
      groups = Object.entries(r.tilesets).sort((a, b) => tpLevelOrder(a[0]) - tpLevelOrder(b[0])).map(([k, v]) => [tpLevelLabel(k), k, v]);
    } else {
      if (!T.key || T.key.startsWith('custom:')) { ul.innerHTML = '<li class="grp">Prefabs are for the game\'s tilesets: pick one above.</li>'; return; }
      groups = [[tpLevelLabel(T.key), T.key, await tpDefs(T.key)]];
    }
  } catch (e) { ul.innerHTML = `<li class="grp">Could not load the prefabs: ${esc(e.message)}</li>`; return; }
  // (thumbnails draw from the atlas; the tile physics are fetched now so a click places at once)
  for (const [, k, defs] of groups) for (const l of new Set(defs.map((d) => d.layer))) tpPhysics(k, l).catch(() => {});
  await Promise.all(groups.map(([, k]) => ensureAtlas(k).catch(() => {})));
  if (TP.token !== token) return;
  const html = [];
  for (const [label, key, defs] of groups) {
    for (const layer of ['fg', 'bg']) {
      const list = defs.filter((d) => d.layer === layer).sort((a, b) => a.name.localeCompare(b.name));
      if (list.length) html.push(`<li class="grp">${esc(label)} · ${layer === 'bg' ? 'background' : 'foreground'}</li>`, ...list.map((d) => tpItem(key, d)));
    }
  }
  ul.innerHTML = html.length ? html.join('') : `<li class="grp">No prefabs ${TP.scope === 'all' ? 'yet' : 'for this level yet'}. Select tiles on the Tiles tab
    (or an area of the map) and save them as a prefab, or let Suggest… find the pieces this level repeats.</li>`;
  tpMarkActive();
}
function tpMarkActive() {
  const pf = S.brush && S.brush.prefab;
  document.querySelectorAll('#tp-list li[data-id]').forEach((li) => li.classList.toggle('active', !!pf && li.dataset.id === pf.id && li.dataset.key === pf.key));
}
async function tpPick(key, pf) {
  try {
    S.brush = await tpBrush(key, pf);
  } catch (e) { status('Could not read the tileset\'s physics: ' + e.message, true); return; }
  clearPickedPieces();
  tilesetIndex(key);
  if (S.layer !== pf.layer) setLayer(pf.layer);
  setTool('stamp');
  tpMarkActive();
  $('brush-info').textContent = `Brush: prefab “${pf.name}” (${pf.w}×${pf.h}, ${pf.layer === 'bg' ? 'background' : 'foreground'})`;
  status(`Prefab “${pf.name}”: click the map to place it whole`);
}
// The selection to make a prefab of: tiles selected on the Tiles tab, or the active tile layer inside the map area.
// -> {key, layer, w, h, tiles} trimmed to its tiles, or a reason it cannot be one.
function tpSelection(prefer) {
  const fromTiles = () => {
    if (!T.sel || !T.key) return { why: 'Select tiles on the Tiles tab first' };
    if (T.key.startsWith('custom:')) return { why: 'Prefabs are for the game\'s tilesets (not imported pictures)' };
    const s = normSel(T.sel), w = s.c1 - s.c0 + 1, h = s.r1 - s.r0 + 1, tiles = [];
    for (let r = s.r0; r <= s.r1; r++) for (let c = s.c0; c <= s.c1; c++) tiles.push(Math.max(0, slotTile(r, c)));
    return { key: T.key, layer: T.layer, w, h, tiles };
  };
  const fromArea = () => {
    if (!S.area) return { why: 'Select an area of the map first (M)' };
    if (!['bg', 'fg'].includes(S.layer)) return { why: 'Pick the Foreground or Background layer: a prefab is the tiles of one layer' };
    const p = S.project, r = areaRect(), grid = S.layer === 'bg' ? p.bg : p.fg, tiles = [];
    let slot = 0;
    for (let y = r.y0; y < r.y0 + r.h; y++) for (let x = r.x0; x < r.x0 + r.w; x++) {
      const v = grid[y * p.width + x];
      if (!v) { tiles.push(0); continue; }
      const s = v >>> 24, bgAtlas = (v & 0x800000) !== 0;
      if (slot && s !== slot) return { why: 'A prefab\'s tiles all come from one tileset: this area mixes tilesets' };
      if (bgAtlas !== (S.layer === 'bg')) return { why: `These tiles are ${bgAtlas ? 'background' : 'foreground'} tiles on the ${S.layer === 'bg' ? 'background' : 'foreground'} layer: a prefab keeps tiles on their own layer` };
      slot = s; tiles.push(v & 0x7FFFFF);
    }
    const key = slot ? p.tilesets[slot - 1] : null;
    if (!key) return { why: 'There are no tiles on this layer in the area' };
    if (key.startsWith('custom:')) return { why: 'Prefabs are for the game\'s tilesets (not imported pictures)' };
    return { key, layer: S.layer, w: r.w, h: r.h, tiles };
  };
  const sel = prefer === 'area' ? fromArea() : prefer === 'tiles' ? fromTiles() : (S.area ? fromArea() : fromTiles());
  if (sel.why) return sel;
  // Trim empty rows and columns at the edges (a drag a little too wide).
  let { w, h, tiles } = sel, x0 = 0, y0 = 0, x1 = w - 1, y1 = h - 1;
  const rowEmpty = (y) => { for (let x = x0; x <= x1; x++) if (tiles[y * w + x]) return false; return true; };
  const colEmpty = (x) => { for (let y = y0; y <= y1; y++) if (tiles[y * w + x]) return false; return true; };
  if (!tiles.some((t) => t)) return { why: 'The selection has no tiles' };
  while (rowEmpty(y0)) y0++;
  while (rowEmpty(y1)) y1--;
  while (colEmpty(x0)) x0++;
  while (colEmpty(x1)) x1--;
  const out = [];
  for (let y = y0; y <= y1; y++) for (let x = x0; x <= x1; x++) out.push(tiles[y * w + x]);
  if (x1 - x0 + 1 > 64 || y1 - y0 + 1 > 64) return { why: 'Prefabs are at most 64×64 cells' };
  return { key: sel.key, layer: sel.layer, w: x1 - x0 + 1, h: y1 - y0 + 1, tiles: out };
}
async function tpSave(key, prefab) {
  const r = await api('/api/tileprefab', { method: 'POST', body: JSON.stringify({ key, prefab }) });
  await tpDefs(key, true);
  return r.prefab;
}
async function tpCreate(prefer) {
  const sel = tpSelection(prefer);
  if (sel.why) { status(sel.why, true); return; }
  const name = await askName('Save as prefab', 'Prefab name', sel.w === 3 && sel.h === 1 ? 'Platform' : 'Piece');
  if (!name) return;
  try {
    const pf = await tpSave(sel.key, { name, layer: sel.layer, w: sel.w, h: sel.h, tiles: sel.tiles });
    status(`Saved the prefab “${pf.name}” (${pf.w}×${pf.h}) to ${tpLevelLabel(sel.key)}`);
    if (T.key !== sel.key || T.layer !== sel.layer) {
      const v = `${sel.key}|${sel.layer}`;
      if ([...$('t-set').options].some((o) => o.value === v)) { $('t-set').value = v; await loadTileset(v).catch(() => {}); }
    }
    tpSetTab('prefabs');
  } catch (e) { status('Saving the prefab failed: ' + e.message, true); }
}
$('tp-from-tiles').onclick = () => tpCreate('tiles');
$('area-tprefab').onclick = () => tpCreate('area');
$('tp-list').addEventListener('click', async (e) => {
  const li = e.target.closest('li[data-id]');
  if (!li) return;
  const key = li.dataset.key, defs = await tpDefs(key), pf = defs.find((d) => d.id === li.dataset.id), act = e.target.dataset.act;
  if (!pf) { tpRender(); return; }
  if (act === 'rename') {
    const name = await askName('Rename prefab', 'Prefab name', pf.name);
    if (!name || name === pf.name) return;
    try { await tpSave(key, Object.assign({}, pf, { name })); status(`Renamed to “${name}”`); tpRender(); } catch (er) { status('Renaming failed: ' + er.message, true); }
  } else if (act === 'edit') {
    const sel = tpSelection();
    if (sel.why) { status(`To change “${pf.name}”, select its new tiles first: on the Tiles tab, or an area of the map (M). ${sel.why}`, true); return; }
    if (sel.key !== key) { status(`Those tiles are from ${tpLevelLabel(sel.key)}: “${pf.name}” belongs to ${tpLevelLabel(key)}`, true); return; }
    const placed = (S.project && S.project.prefabs || []).filter((i) => i.key === key && i.prefab === pf.id).length;
    if (!confirm(`Replace the tiles of “${pf.name}” (${pf.w}×${pf.h}) with the ${sel.w}×${sel.h} selection?` +
                 (placed ? `\n\nThe ${placed} placed in this level change with it (one undo step); other levels follow when they are opened.` : ''))) return;
    try {
      const saved = await tpSave(key, Object.assign({}, pf, { layer: sel.layer, w: sel.w, h: sel.h, tiles: sel.tiles }));
      if (placed && S.project) {
        snapshot();
        const r = await tpFollowDefs([key]);
        status(`“${saved.name}” changed: ${r.updated} placed copies updated` + (r.freed ? `, ${r.freed} left as loose tiles (painted over, or no room for the new size)` : ''));
      } else status(`“${saved.name}” changed`);
      if (S.brush && S.brush.prefab && S.brush.prefab.id === pf.id) await tpPick(key, saved);
      tpRender(); draw();
    } catch (er) { status('Changing the prefab failed: ' + er.message, true); }
  } else if (act === 'delete') {
    const placed = (S.project && S.project.prefabs || []).filter((i) => i.key === key && i.prefab === pf.id);
    if (!confirm(`Delete the prefab “${pf.name}”?` + (placed.length ? `\n\nThe ${placed.length} placed in this level stay as loose tiles.` : ''))) return;
    try {
      await api('/api/tileprefab/remove', { method: 'POST', body: JSON.stringify({ key, id: pf.id }) });
      await tpDefs(key, true);
      if (placed.length) { snapshot(); S.project.prefabs = S.project.prefabs.filter((i) => !placed.includes(i)); }
      if (S.brush && S.brush.prefab && S.brush.prefab.id === pf.id) { S.brush = null; $('brush-info').textContent = 'No brush'; }
      status(`Deleted the prefab “${pf.name}”`);
      tpRender(); draw();
    } catch (er) { status('Deleting failed: ' + er.message, true); }
  } else await tpPick(key, pf);
});
// Suggestions: tile groups this level repeats (hodlib/tile_prefabs.suggest), shown with how often they occur.
$('tp-suggest').onclick = async () => {
  if (!T.key || T.key.startsWith('custom:')) { status('Pick one of the game\'s tilesets first', true); return; }
  const key = T.key, layer = T.layer;
  $('tp-sugg-box').classList.remove('hidden');
  $('tp-sugg').innerHTML = '<li class="grp">Looking through the level…</li>';
  try {
    const r = await api(`/api/tileprefabs/suggest?key=${encodeURIComponent(key)}&layer=${layer}`);
    await ensureAtlas(key).catch(() => {});
    TP.sugg = { key, layer, list: r.suggestions };
    $('tp-sugg').innerHTML = r.suggestions.length ? r.suggestions.map((sg, k) => {
      const pf = { layer, w: sg.w, h: sg.h, tiles: sg.tiles };
      return `<li data-k="${k}" class="${sg.exists ? 'done' : ''}" title="${sg.w}×${sg.h} cells, ${sg.count} times in this level (first at ${sg.at[0]},${sg.at[1]})${sg.exists ? ' — already a prefab' : ''}">
        <img src="${tpThumb(key, pf)}" alt=""><span class="cnt">×${sg.count}</span><span class="nm">${sg.w}×${sg.h}${sg.exists ? ' · saved' : ''}</span></li>`;
    }).join('') : '<li class="grp">Nothing repeats in this layer of the level.</li>';
  } catch (e) { $('tp-sugg').innerHTML = `<li class="grp">${esc(e.message)}</li>`; }
};
$('tp-sugg-close').onclick = () => $('tp-sugg-box').classList.add('hidden');
$('tp-sugg').addEventListener('click', async (e) => {
  const li = e.target.closest('li[data-k]');
  if (!li || !TP.sugg) return;
  const sg = TP.sugg.list[+li.dataset.k], { key, layer } = TP.sugg;
  const name = await askName('Keep as prefab', 'Prefab name', sg.w > 1 && sg.h === 1 ? `Ledge ${sg.w}` : sg.h > 1 && sg.w === 1 ? `Pillar ${sg.h}` : `Piece ${sg.w}×${sg.h}`);
  if (!name) return;
  try {
    const pf = await tpSave(key, { name, layer, w: sg.w, h: sg.h, tiles: sg.tiles });
    sg.exists = true; li.classList.add('done');
    status(`Saved the prefab “${pf.name}”`);
    tpRender();
  } catch (er) { status('Saving the prefab failed: ' + er.message, true); }
});
// ---------------------------------------------------------------- rooms from the game (ready pieces with collision)
// Every room of the base game's chapters and of the official DLC stages installed (listed by the server from the
// library: hodlib/room_prefabs.py; a DLC room's tiles come from that DLC: the level's package carries the drawn
// layers, so players don't need it, but whoever edits a shared copy of the level does). A piece
// is copied from its library stage like "Copy from stage", only the room's own cells, and is placed as a new room.
const ROOMS = { list: null, cells: {} };
function stageCells(key) {
  if (!ROOMS.cells[key]) {
    ROOMS.cells[key] = Promise.all([fetch(`/library/${key}/stage.json`).then((r) => r.json()), fetch(`/library/${key}/cells.bin?v=${ROOMS.stamp || ''}`).then((r) => r.arrayBuffer())])
      .then(([meta, buf]) => { const n = meta.width * meta.height; return { meta, fg: new Uint32Array(buf, 0, n), bg: new Uint32Array(buf, 4 * n, n), hit: new Uint16Array(buf, 8 * n, n) }; });
    ROOMS.cells[key].catch(() => { delete ROOMS.cells[key]; });
  }
  return ROOMS.cells[key];
}
async function loadRoomPrefabs() {
  if (ROOMS.list) return;
  status('Collecting the game\'s rooms…');
  let r;
  try { r = await api('/api/room_prefabs'); } catch (e) { status('Could not list the game\'s rooms: ' + e.message, true); return; }
  if (!r.rooms.length) { status('No rooms found in the library (is it built?)', true); return; }   // asked again next time
  ROOMS.list = r.rooms; ROOMS.stamp = r.stamp;
  const chapters = [...new Set(ROOMS.list.map((r) => r.chapter))].sort((a, b) => a - b);
  $('gameroom-ch').innerHTML = chapters.map((c) => {
    const of = ROOMS.list.filter((r) => r.chapter === c), dlc = of[0].dlc;
    return `<option value="${c}">Chapter ${c}${dlc ? ' · ' + esc(dlc) : ''} (${of.length} rooms)</option>`;
  }).join('');
  renderRoomPrefabs();
  status(`${ROOMS.list.length} rooms from the game, smallest first`);
}
function renderRoomPrefabs() {
  const ch = +$('gameroom-ch').value;
  $('gameroom-list').innerHTML = (ROOMS.list || []).filter((r) => r.chapter === ch).map((r) =>
    `<li data-id="${esc(r.id)}" title="Chapter ${r.chapter}${r.dlc ? ' (' + esc(r.dlc) + ' DLC)' : ''}, room ${r.room} (${esc(r.stage)}) — ${r.w}×${r.h} cells">` +
    `<img src="/library/room_prefabs/${encodeURIComponent(r.id)}.png?v=${ROOMS.stamp}" alt="" loading="lazy"><span class="nm">${r.w}×${r.h}</span></li>`).join('');
}
$('gameroom-box').addEventListener('toggle', () => { if ($('gameroom-box').open) loadRoomPrefabs(); });
$('gameroom-ch').addEventListener('change', renderRoomPrefabs);
$('gameroom-list').addEventListener('click', async (e) => {
  const li = e.target.closest('li[data-id]');
  if (!li || !S.project) return;
  const r = ROOMS.list.find((x) => x.id === li.dataset.id);
  let c;
  try { c = await stageCells(r.stage); } catch (er) { status(`Could not load ${r.stage}: ${er.message}`, true); return; }
  const ts = tilesetIndex(r.stage) + 1, n = r.w * r.h;
  const b = { w: r.w, h: r.h, fg: new Uint32Array(n), bg: new Uint32Array(n), hit: new Uint32Array(n), mask: new Uint8Array(n),
              useFg: true, useBg: true, useHit: true, useRooms: true, freshRoom: true, ents: null, source: r.stage, from: 'room' };
  const W = c.meta.width, H = c.meta.height, inRoom = (x, y) => x >= 0 && y >= 0 && x < W && y < H && (c.hit[y * W + x] >> 8) === r.room;
  for (let y = 0; y < r.h; y++) for (let x = 0; x < r.w; x++) {
    const sx = r.x + x, sy = r.y + y, si = sy * W + sx, bi = y * r.w + x;
    // The room's own cells, and walls that belong to no room but touch it (as hodlib/room_prefabs.py counts them).
    let mine = inRoom(sx, sy);
    if (!mine && !(c.hit[si] >> 8) && (c.hit[si] & 0xFF)) {
      for (let dy = -1; dy <= 1 && !mine; dy++) for (let dx = -1; dx <= 1 && !mine; dx++) mine = inRoom(sx + dx, sy + dy);
    }
    if (!mine) continue;   // another room's cell in the bounding box
    const f = c.fg[si], g = c.bg[si];
    b.mask[bi] = 1;
    b.fg[bi] = f ? ((ts << 24) | f) >>> 0 : 0;
    b.bg[bi] = g ? ((ts << 24) | 0x800000 | g) >>> 0 : 0;
    b.hit[bi] = (c.hit[si] & 0xFF) | 0x100;
  }
  S.brush = b;
  await ensureAtlas(r.stage).catch(() => {});
  document.querySelectorAll('#gameroom-list li, #prefab-list li').forEach((x) => x.classList.toggle('active', x === li));
  $('brush-info').textContent = `Brush: chapter ${r.chapter} room ${r.room} (${r.w}×${r.h})`;
  if (!['bg', 'fg', 'hit', 'rooms'].includes(S.layer)) setLayer('fg');
  setTool('stamp');
  status(`Room ready (${r.w}×${r.h} cells, tiles + collision): click the map to place it as a new room`);
});
$('area-prefab').onclick = async () => {
  if (!S.area) return;
  const why = areaWhyNot(false);
  if (why) { status(why, true); return; }
  const name = await askName('Save area', 'Name', 'my piece');
  if (!name || !S.area) return;
  const b = areaBrush(), objects = b.ents ? b.ents.enemies.length + b.ents.spawners.length + b.ents.gimmicks.length : 0;
  const body = { name, brush: brushToJson(b), objects, thumb: prefabThumb(b), level: S.project.title || S.project.name };
  try {
    try { await api('/api/prefab', { method: 'POST', body: JSON.stringify(body) }); } catch (er) {
      if (er.code !== 'exists' || !confirm(`A saved area named “${name}” exists. Replace it?`)) throw er;
      await api('/api/prefab', { method: 'POST', body: JSON.stringify(Object.assign(body, { overwrite: true })) });
    }
    status(`Saved the area “${name}” (under Saved areas)`);
    refreshPrefabs();
  } catch (er) { status('Saving the area failed: ' + er.message, true); }
};

// ---------------------------------------------------------------- share packs + level image
function downloadUrl(url, name) {
  const a = document.createElement('a');
  a.href = url; a.download = name || '';
  document.body.appendChild(a); a.click(); a.remove();
}
$('btn-pack-export').onclick = async () => {
  if (!S.project) return;
  try {
    if (!await shareAsk()) return;
    if (S.dirty || S.savedAs !== S.project.name) await save();
    const r = await api('/api/share/export', { method: 'POST', body: JSON.stringify({ name: S.project.name }) });
    downloadUrl(r.url, S.project.name + '.hodlevel.zip');
    const warn = r.warnings || [];   // (cloned enemies built with older AI rules: said, never refused)
    status(`Share pack ready (${(r.bytes / 1e6).toFixed(1)} MB): ${S.project.name}.hodlevel.zip` + (warn.length ? '. ' + warn.join(' ') : ''), warn.length > 0);
  } catch (e) { status('Share pack failed: ' + e.message, true); }
};
$('btn-pack-import').onclick = () => { if (confirmDiscard()) $('pack-file').click(); };
$('pack-file').onchange = async () => {
  const f = $('pack-file').files[0];
  $('pack-file').value = '';
  if (!f) return;
  status('Importing ' + f.name + '…');
  const edits = S.edits, proj = S.project;
  try {
    const data = await new Promise((res, rej) => { const r = new FileReader(); r.onload = () => res(r.result); r.onerror = () => rej(r.error); r.readAsDataURL(f); });
    const r = await api('/api/share/import', { method: 'POST', body: JSON.stringify({ data }) });
    await refreshProjects(); await refreshCustomTilesets();
    S.index = await api('/api/index');
    const empty = r.result.skipped.filter((s) => s.startsWith('the parts of '));   // (the level has empty places here: always said, and last)
    if ((S.edits !== edits || S.project !== proj) && !confirmDiscard()) {   // (edited while the pack was read)
      status(`Imported ${r.result.project}` + (empty.length ? ' without ' + empty.join('; ') : '') + ': open it from the level list', empty.length > 0); return;
    }
    await openNamed(r.result.project);
    const notes = (r.result.notes || []).concat(r.result.renamed, r.result.skipped.map((s) => 'skipped ' + s));   // (notes: a .hodchapter's game files unused)
    const noUuid = (r.result.no_uuid || []).map((n) => '⚠ ' + n);   // (a pack made before uuids: legacy, user 2026-12-06)
    status(`Imported ${r.result.project}` + (notes.length || noUuid.length ? ' — ' + noUuid.concat(notes).join('; ') : ''), noUuid.length > 0 || (r.result.code_left_out || []).length > 0);
    // (an enemy whose code was left out: the line above says it; nothing to build until it is out of the level)
    if (r.result.to_build && !(r.result.to_build.cannot && (r.result.code_left_out || []).length)) await ceBuildLevel(r.result.project, r.result.to_build);
    if (empty.length && !$('status').textContent.includes(empty[0])) status(`${$('status').textContent} — imported without ` + empty.join('; '), true);
  } catch (e) { status('Import failed: ' + e.message, true); }
};
// The far background over the whole map (W x H px), as build_package.far_from_image makes it: a picture of the level's own at
// far_size, then stretched like the game stretches it over the screen (a level over 512 cells a side: 1920 x 1080 for any size).
function drawFar(ctx, p, W, H) {
  if (!p.far_rom && !p.far_image) { ctx.drawImage(S.far, 0, 0, W, H); return; }
  const [w, h] = Math.max(p.width, p.height) > 512 ? [1920, 1080] : [W, H];
  ctx.save();
  ctx.scale(W / w, H / h);
  ctx.beginPath(); ctx.rect(0, 0, w, h); ctx.clip();
  if (p.far_fit !== 'cover') {
    const tw = Math.max(1, Math.round(S.far.width * h / S.far.height));
    for (let x = 0; x < w; x += tw) ctx.drawImage(S.far, x, 0, tw, h);
  } else {
    const s = Math.max(w / S.far.width, h / S.far.height), dw = S.far.width * s, dh = S.far.height * s;
    ctx.drawImage(S.far, (w - dw) / 2, (h - dh) / 2, dw, dh);
  }
  ctx.restore();
}
// The whole level as one picture: parallax, background, foreground and object markers at 1 px per pixel.
async function levelImage(withObjects = true) {
  const p = S.project, W = p.width * CELL, H = p.height * CELL, c = document.createElement('canvas');
  c.width = W; c.height = H;
  const ctx = c.getContext('2d');
  ctx.imageSmoothingEnabled = false;
  ctx.fillStyle = '#000'; ctx.fillRect(0, 0, W, H);
  await Promise.all(p.tilesets.map((k) => ensureAtlas(k).catch(() => {})));
  if (S.far && layerVisible('far')) drawFar(ctx, p, W, H);
  for (const layer of ['bg', 'fg']) {
    if (!layerVisible(layer)) continue;
    for (let cy = 0; cy * CHUNK < p.height; cy++) for (let cx = 0; cx * CHUNK < p.width; cx++)
      ctx.drawImage(chunkCanvas(layer, cx, cy), cx * CHUNK * CELL, cy * CHUNK * CELL);
  }
  if (withObjects) {
    const sel = S.sel; S.sel = null;
    drawEntities(ctx, 1);
    S.sel = sel;
  }
  return new Promise((res) => c.toBlob(res, 'image/png'));
}
$('btn-image').onclick = async () => {
  if (!S.project) return;
  status('Rendering the level image…');
  try {
    const blob = await levelImage(true), url = URL.createObjectURL(blob);
    downloadUrl(url, `${S.project.name}.png`);
    setTimeout(() => URL.revokeObjectURL(url), 30000);
    status(`Saved ${S.project.name}.png (${S.project.width * CELL}×${S.project.height * CELL})`);
  } catch (e) { status('Image failed: ' + e.message, true); }
};

// ---------------------------------------------------------------- pause-map preview + per-language titles
let minimapInfo = null;
async function drawMinimap() {
  if (!S.project) return;
  const p = S.project, token = (S.minimapToken || 0) + 1;
  S.minimapToken = token;
  try {
    const r = await api('/api/minimap', { method: 'POST', body: JSON.stringify({ width: p.width, height: p.height, ...hitToSave(p.hit, {}), boss_room: p.boss_room, boss_rooms_more: p.boss_rooms_more || [] }) });
    const im = await loadImage(r.png), c = $('l-minimap'), ctx = c.getContext('2d');
    if (S.minimapToken !== token || S.project !== p) return;   // a newer preview is on its way
    minimapInfo = Object.assign(r, { width: p.width, height: p.height });
    ctx.drawImage(im, 0, 0);
    if (p.boss_room && r.rooms[p.boss_room]) {   // the game draws its boss icon at the marker
      ctx.fillStyle = '#fff'; ctx.strokeStyle = '#000'; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.arc(r.marker[0], r.marker[1], 7, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
    }
  } catch (e) { status('Pause map preview failed: ' + e.message, true); }
}
$('l-minimap').addEventListener('click', (e) => {
  if (!minimapInfo || !S.project || minimapInfo.width !== S.project.width || minimapInfo.height !== S.project.height) return;
  const c = $('l-minimap'), r = c.getBoundingClientRect(), x = (e.clientX - r.left) * 511 / r.width, y = (e.clientY - r.top) * 399 / r.height;
  // Back to the level cell under the click: rooms can overlap on the map (L shapes), cells never do.
  const [ox, oy, scale] = minimapInfo.grid, cx = Math.floor((x - ox) / scale), cy = Math.floor((y - oy) / scale);
  const id = inBounds(cx, cy) ? S.project.hit[cy * S.project.width + cx] >> 8 : 0;
  if (!id) return;
  $('l-boss').value = id; applyLevel(); drawMinimap();
  status(`Room ${id} is the boss room on the pause map`);
});
$('l-boss').addEventListener('change', () => { if ($('dlg-level').open) drawMinimap(); });
$('l-boss-more').addEventListener('change', () => { if ($('dlg-level').open) drawMinimap(); });   // (after applyLevel: listed above)
function fillTitles() {
  const t = (S.project && S.project.titles) || {};
  document.querySelectorAll('#l-titles input[data-lang]').forEach((i) => { i.value = t[i.dataset.lang] || ''; i.placeholder = S.project ? S.project.title || '' : ''; });
}
document.querySelectorAll('#l-titles input[data-lang]').forEach((i) => i.addEventListener('change', () => {
  if (!S.project) return;
  snapshot();
  const t = Object.assign({}, S.project.titles || {});
  if (i.value.trim()) t[i.dataset.lang] = i.value; else delete t[i.dataset.lang];
  S.project.titles = t;
}));

// ---------------------------------------------------------------- reach preview (approximate)
// Where can a player get to from the starts by walking, falling and jumping? A cell-level search over standing
// spots: a player is `H` cells tall; solid (0x03, 0x07) and the bottom half blocks block, the top half blocks (0x23/0x2B)
// stop the head only, in a jump or a step up (in game you walk through them; a player who stops inside a 3-tall stack of them is stuck,
// which the preview doesn't model), platforms and ledges (0x01/0x21/0x25/0x31/0x35 and
// the water ones) hold you from above only,
// floor slopes count as floor (STANDABLE), and walking goes one cell up only where the floor goes on, no higher (stepUp:
// up a slope line, or off a slope's top onto a block level with it). Jump height / gap are settings because they differ per character and
// double jumps; the result is a guide, not the game's physics.
S.reach = null;
const REACH = { height: 3, jump: 4, gap: 5, double: false };
function reachSolid(c) { return SOLID.has(c) || (HALF_BLOCKS.has(c) && !TOP_HALF_BLOCKS.has(c)); }
function reachFloor(c) { return STANDABLE(c); }
// The floor's height (level px, down) under the standing spot (x, y) at its left (side -1) or right (side 1) edge. A
// player stands inside a floor slope's cell when there is solid under it (the slope is the floor) and on top of a slope
// cell when there is not (the cell under is); other floors by their top (a bottom half block 8 px down).
function floorEdge(coll, x, y, side) {
  const here = SLOPE[coll(x, y)];
  if (here && !here.ceil) return y * CELL + (side > 0 ? here.yr : here.yl);
  const c = coll(x, y + 1), s = SLOPE[c];
  return (y + 1) * CELL + (s && !s.ceil ? (side > 0 ? s.yr : s.yl) : floorDrop(c));
}
// Whether a walk from the standing spot (x, y) may go one cell up, to (x + dx, y - 1): only where the floor goes on
// without a step, i.e. the floor there, at the edge you come in by, is no higher than yours at the edge you leave by
// (up a slope line from piece to piece, off a slope's top onto a block or half block level with it). A full or half
// block higher than your floor is a wall you jump onto.
function stepUp(coll, x, y, dx) { return floorEdge(coll, x + dx, y - 1, -dx) >= floorEdge(coll, x, y, dx); }
function computeReach() {
  const p = S.project, W = p.width, Hh = p.height, coll = (x, y) => (x < 0 || y < 0 || x >= W || y >= Hh ? 0x03 : shapeCheckCode(p, p.hit[y * W + x], y * W + x));   // (custom shapes: shapes.js)
  const H = REACH.height, J = REACH.jump + (REACH.double ? REACH.jump - 1 : 0), G = REACH.gap + (REACH.double ? 2 : 0);
  const free = (x, y) => { for (let k = 0; k < H; k++) if (reachSolid(coll(x, y - k))) return false; return y - H + 1 >= 0 && x >= 0 && x < W; };
  const stand = (x, y) => free(x, y) && y + 1 < Hh && reachFloor(coll(x, y + 1)) && !reachSolid(coll(x, y));
  // Where a player falling from (x, y) lands, precomputed bottom-up per column (keeps big levels instant).
  const landAt = new Int32Array(W * Hh).fill(-1);
  for (let x = 0; x < W; x++) for (let y = Hh - 1; y >= 0; y--) {
    if (!free(x, y)) continue;
    landAt[y * W + x] = stand(x, y) ? y : (y + 1 < Hh ? landAt[(y + 1) * W + x] : -1);
  }
  const land = (x, y) => (x < 0 || x >= W || y < 0 || y >= Hh ? -1 : landAt[y * W + x]);
  const floorSlope = (c) => !!(SLOPE[c] && !SLOPE[c].ceil);
  // (a floor slope whose solid part, at the edge between columns cx and cx + dx (moving dx), overlaps an H-cell body with
  // its feet at h, in either column: a wall for any move across that edge, the same both ways; a piece whose line there
  // is at your feet or below, or which is only above your head, isn't)
  const slopeHits = (cx, h, dx) => {
    for (let r = Math.floor((h - H * CELL) / CELL); r <= Math.floor((h - 1) / CELL); r++) {
      for (const [c, side] of [[cx + dx, dx > 0 ? 'yl' : 'yr'], [cx, dx > 0 ? 'yr' : 'yl']]) {
        const s = SLOPE[coll(c, r)];
        if (!s || s.ceil) continue;
        const e = r * CELL + s[side];
        if (e < h && e < (r + 1) * CELL && (r + 1) * CELL > h - H * CELL) return true;
      }
    }
    return false;
  };
  // (an H-cell body with its feet at h (level px) in column cx: clear of every wall it overlaps; a bottom half block is
  // solid in its lower 8 px only)
  const bodyFits = (cx, h) => {
    const top = h - H * CELL;
    for (let r = Math.floor(top / CELL); r <= Math.floor((h - 1) / CELL); r++) {
      if (r < 0) return false;
      const c = coll(cx, r);
      if (reachSolid(c) && h > r * CELL + floorDrop(c)) return false;
    }
    return true;
  };
  // (a floor with walls (solid, a bottom half block) or a floor slope stops a walk where it starts higher than your
  // floor ends, as stepUp does; a platform, ledge or top half block (no wall bit) up to 8 px higher you walk onto (its
  // catch zone is its top 8 px), one higher you pass under or through at your own height: the walk-off branch below)
  const wallFloor = (x, y) => floorSlope(coll(x, y)) || floorSlope(coll(x, y + 1)) || reachSolid(coll(x, y + 1));
  const walkLevel = (x, y, dx) => floorEdge(coll, x + dx, y, -dx) >= floorEdge(coll, x, y, dx) - (wallFloor(x + dx, y) ? 0 : CELL / 2);
  const seen = new Uint8Array(W * Hh), air = new Uint8Array(W * Hh), queue = [];
  const mark = (x, y) => { for (let k = 0; k < H; k++) if (y - k >= 0) air[(y - k) * W + x] = 1; };
  const push = (x, y) => { if (y >= 0 && !seen[y * W + x]) { seen[y * W + x] = 1; mark(x, y); queue.push(x, y); } };
  for (const pp of place().players) {
    const fy = Y(pp[1]) - 1, x = Math.floor(xPx(pp[0]) / CELL);
    let y = Math.floor(fy / CELL);
    const c = coll(x, y);   // (feet on a bottom-half floor are inside its cell, in its open top half: stand on it)
    if (STANDABLE(c) && floorDrop(c) && fy - y * CELL < floorDrop(c)) y--;
    const l = land(x, Math.max(y, H - 1));
    if (l >= 0) push(x, l);
  }
  while (queue.length) {
    const y = queue.pop(), x = queue.pop();
    for (const dx of [-1, 1]) {
      // walk (onto a solid or bottom half block, or a slope's high side, starting higher than your floor ends, such as from
      // a bottom half block onto a full one beside it: a wall; a platform or ledge more than 8 px higher: you pass under it)
      // (every move crosses the edge between the two columns with the feet at your floor's height there, h0: the whole
      // body must fit at that height in both columns, also when the floor is partway down a cell, where it reaches one
      // row higher than a spot's own check)
      // (and no floor slope's solid part in the body's way there either: slopeHits, the same for every move)
      const h0 = floorEdge(coll, x, y, dx), edgeFits = bodyFits(x, h0) && bodyFits(x + dx, h0) && !slopeHits(x, h0, dx);
      const level = stand(x + dx, y), levelOk = level && walkLevel(x, y, dx), walked = levelOk && edgeFits;
      if (walked) push(x + dx, y);
      // step up where the floor goes on (stepUp: not up onto a higher block), also where a walk goes on under the next
      // piece (a slope line drawn without fill over ground): onto the cell under that piece, or, with nothing under it,
      // on top of it, a row higher. A top half block stops the head, as in a jump: the one it rises into, and one
      // already at head height (for a player 1 cell tall that cell is the step itself in the column stepped onto, so
      // not that one)
      let stepped = false;
      // (standing on top of a piece, your floor is already the top of the cell under you: the head doesn't rise into
      // the row above in the column you leave, so it needs no room there, and a top half block there doesn't stop it)
      const onTop = floorEdge(coll, x, y, dx) >= (y + 1) * CELL;
      if (stepUp(coll, x, y, dx) && ![x, x + dx].some((cx) => (!(onTop && cx === x) && TOP_HALF_BLOCKS.has(coll(cx, y - H))) ||
          ((H > 1 || cx === x) && TOP_HALF_BLOCKS.has(coll(cx, y - H + 1))))) {
        if (stand(x + dx, y - 1) && edgeFits) { push(x + dx, y - 1); stepped = true; }
        // (in the one you step into, stand checks it, and a top half block at its new head height stops it; and the
        // floor there no higher either: another floor slope right on top of the piece would be)
        else if (floorSlope(coll(x + dx, y - 1)) && stand(x + dx, y - 2) && edgeFits &&
          !TOP_HALF_BLOCKS.has(coll(x + dx, y - H - 1)) && floorEdge(coll, x + dx, y - 2, -dx) >= floorEdge(coll, x, y, dx)) {
          push(x + dx, y - 2); stepped = true;
        }
      }
      // step down where the floor goes on at the same height, one or two rows lower (the mirror of the steps up: off the
      // top of a piece onto the cell beside, or from on top of a piece into the next one): no room above your head at
      // the edge is needed, so a ceiling at exactly your height doesn't stop it
      let down = false;
      if (!walked && !stepped && edgeFits) {
        // (and no floor slope in the cells passed on the way down: its high side would be a wall)
        for (const k of [1, 2]) {
          if (floorSlope(coll(x + dx, y + k - 1)) || (k === 2 && floorSlope(coll(x + dx, y)))) break;
          if (stand(x + dx, y + k) && floorEdge(coll, x + dx, y + k, -dx) === h0) { push(x + dx, y + k); down = true; break; }
        }
      }
      // walk off a ledge, or pass under a platform, ledge or top half block whose top is too high to walk onto (no wall
      // bit: you go on at your own height through its cell, and fall from there)
      // (only where the body fits across the edge: a walk stopped by a block at head height goes nowhere)
      if (!walked && !stepped && !down && edgeFits) {
        // (the fall starts at your feet's height there: off the low end of a piece you stand on top of, a row lower; never
        // higher than your own row, which would make it a step up without the step's checks)
        let fy = !level ? Math.max(y, Math.floor((h0 - 1) / CELL)) : (!levelOk && !wallFloor(x + dx, y) ? y + 1 : -1);
        // (never through a floor slope there: with its line above your feet its high side is a wall, as for a walk or a
        // step down; with it lower, getting onto it is the step up's job, and where that is refused you stop at its foot)
        if (fy >= 0 && floorSlope(coll(x + dx, fy))) fy = -1;
        // (nor through the next piece one row up level with your feet (in the row your feet are in), nor into a floor
        // slope whose solid part there overlaps your body, such as a hand-painted piece a few px above your feet)
        if (fy >= 0 && (floorSlope(coll(x + dx, Math.floor((h0 - 1) / CELL))) || slopeHits(x, h0, dx))) fy = -1;
        if (fy >= 0 && free(x + dx, fy)) { const l = land(x + dx, fy); if (l >= 0) { push(x + dx, l); for (let yy = y; yy <= l; yy++) mark(x + dx, yy); } }
      }
    }
    // jump: rise straight up to the apex (head clearance), drift sideways at that height, then fall (with jump height
    // 0, no jump: its sideways drift would slide over the walls a walk stops at)
    if (J <= 0) continue;
    let top = y;
    // (a top half block stops the head: the one it rises into, and one already at head height)
    while (top > y - J && free(x, top - 1) && !TOP_HALF_BLOCKS.has(coll(x, top - H)) && !TOP_HALF_BLOCKS.has(coll(x, top - H + 1))) top--;
    // (the drift rows count from the cell's bottom, but your real floor is your floor's height at the edge you drift out by,
    // up to a cell higher inside a slope piece, or 8 px lower on a bottom half block: the body at each row is measured from
    // it, and must fit in the column you leave and in each one crossed)
    // (you can jump from anywhere on your floor in that cell: from the edge you drift out by, or from its highest point,
    // which reaches higher, so both are tried)
    const lifts = [...new Set([(y + 1) * CELL - floorEdge(coll, x, y, -1), (y + 1) * CELL - floorEdge(coll, x, y, 1)])];
    // (a jump from higher in the cell rises with its head a row higher too: a top half block there stops it, for that row
    // and every row above, as the rise above stops at one for a jump from the cell's bottom)
    // (at your own row too, for the higher of your two floor heights: going there is walking up your own piece, which
    // raises the head like a step up, stopped by a top half block at its new head height or the one already there)
    const lfStopped = new Set(), lowLift = Math.min(...lifts);
    for (let ay = y; ay >= top; ay--) {
      mark(x, ay);
      for (const lf of lifts) {
        const head = Math.floor(((ay + 1) * CELL - lf - H * CELL) / CELL), up = lf > lowLift;
        if ((ay < y || up) && (TOP_HALF_BLOCKS.has(coll(x, head)) || (up && TOP_HALF_BLOCKS.has(coll(x, y - H + 1))))) lfStopped.add(lf);
      }
      for (const dx of [-1, 1]) for (const lf of lifts) {
        if (lfStopped.has(lf)) continue;
        const feet = (ay + 1) * CELL - lf;
        // (and only above your own floor at the edge you drift out by: from a slope's low end, its high side is in the way
        // until the jump has risen over it)
        if (!bodyFits(x, feet) || feet > floorEdge(coll, x, y, dx)) continue;
        for (let k = 1; k <= G; k++) {
          const tx = x + dx * k;
          if (!free(tx, ay) || !bodyFits(tx, feet)) break;
          // (drifting into a floor slope's cell lands on the piece, never through it: on top of it, unless a top half block
          // stops the head there as it stops a step up; or, where its line starts at your feet on a filled piece, in its
          // cell, as a walk onto it would)
          // (only where its line at the edge you come in by is at your feet, (ay + 1) * CELL: its high side is a wall, and a
          // higher drift row carries you over it)
          // (the piece is looked for in the drift row and in the row your feet are really in, a row higher at a slope's
          // high edge or lower on a bottom half block)
          // (another floor slope whose solid part meets your body at this edge: a wall, also before landing on a piece)
          if (slopeHits(tx - dx, feet, dx)) break;
          const fr = Math.floor((feet - 1) / CELL);
          const sr = floorSlope(coll(tx, ay)) ? ay : (fr !== ay && floorSlope(coll(tx, fr)) ? fr : -1);
          if (sr >= 0) {
            // (on top: the floor there, also another floor slope stacked on the piece, at your feet or lower; in its cell:
            // the piece's own line there)
            // (a top half block stops the head rising onto it, as for the step up: the one it rises into and, for a body
            // taller than 1 cell, the one already at head height)
            if (floorEdge(coll, tx, sr - 1, -dx) >= feet && stand(tx, sr - 1) && !TOP_HALF_BLOCKS.has(coll(tx, sr - H)) &&
              !(H > 1 && TOP_HALF_BLOCKS.has(coll(tx, sr - H + 1)))) push(tx, sr - 1);
            else if (floorEdge(coll, tx, sr, -dx) >= feet && !floorSlope(coll(tx, sr - 1)) && stand(tx, sr) && bodyFits(tx, feet)) push(tx, sr);
            break;
          }
          mark(tx, ay);
          // (a landing whose floor is above your real feet, a platform or ledge on top of the cell under you when you
          // jumped from lower than the cell's bottom: not reached, you pass under it and fall on; up to 8 px above, a
          // floor with no wall bit still catches you, as for a walk)
          let l = land(tx, ay);
          if (l >= 0 && floorEdge(coll, tx, l, -dx) < feet - (wallFloor(tx, l) ? 0 : CELL / 2)) l = free(tx, l + 1) ? land(tx, l + 1) : -1;
          if (l >= 0) push(tx, l);
        }
      }
    }
  }
  return { air, seen };
}
function reachProblems(r) {
  const p = S.project, out = [], ok = (px, py) => {
    const x = Math.floor(px / CELL), y = Math.floor(py / CELL);
    for (let dy = -2; dy <= 1; dy++) for (let dx = -2; dx <= 2; dx++) {
      const xx = x + dx, yy = y + dy;
      if (xx >= 0 && yy >= 0 && xx < p.width && yy < p.height && r.air[yy * p.width + xx]) return true;
    }
    return false;
  };
  place().enemies.forEach((e) => { if (!ok(xPx(e.x), Y(e.y) - 8)) out.push(`${e.name} at ${xPx(e.x)},${Y(e.y)} looks unreachable`); });
  place().gimmicks.forEach((g) => {
    const n = baseName(g.name);
    if (n === 'setItem') {
      const w = hexWords(g.params || '');
      for (let k = 0; k + 2 < w.length; k += 3) if (!ok(w[k] | 0, (w[k + 1] | 0) - 4)) out.push(`placed item at ${w[k] | 0},${w[k + 1] | 0} looks unreachable`);
    } else if ((g.x || g.y) && /treasureBox|switch|footSwitch|searchSwitch|light|warp/i.test(n) && !ok(GY(g.x), GY(g.y) - 4)) {
      out.push(`${n} at ${GY(g.x)},${GY(g.y)} looks unreachable`);
    }
  });
  return out;
}
function drawReach(ctx, z) {
  if (!S.reach) return;
  const p = S.project;
  ctx.fillStyle = 'rgba(95,211,138,.22)';
  for (let y = 0; y < p.height; y++) for (let x = 0; x < p.width; x++) if (S.reach.air[y * p.width + x]) ctx.fillRect(x * CELL, y * CELL, CELL, CELL);
}
function runReach() {
  REACH.height = clampInt($('rp-h').value, 1, 8); REACH.jump = clampInt($('rp-j').value, 0, 20);
  REACH.gap = clampInt($('rp-g').value, 0, 30); REACH.double = $('rp-d').checked;
  S.reach = computeReach();
  const probs = reachProblems(S.reach);
  $('rp-out').innerHTML = probs.length ? probs.slice(0, 40).map((t) => `<li><span class="item">${esc(t)}</span></li>`).join('')
    : '<li><span class="item muted">Everything checked looks reachable.</span></li>';
  draw();
}
$('btn-reach').onclick = () => {
  const open = $('reach-panel').classList.toggle('hidden');
  if (!open) runReach(); else { S.reach = null; draw(); }
};
['rp-h', 'rp-j', 'rp-g', 'rp-d'].forEach((id) => $(id).addEventListener('change', runReach));
$('rp-close').onclick = () => { $('reach-panel').classList.add('hidden'); S.reach = null; draw(); };

// ---------------------------------------------------------------- difficulty compare (Normal vs Hard)
// Shows the other difficulty's objects as ghosts and lists what differs, with one-click copies.
// Objects match when kind, name, position, flags and params are all equal. Gimmicks are copied as roots
// (a copied child would attach to an unrelated trigger in the other list).
S.compare = false;
function objKey(kind, o) {
  if (kind === 'player') return `player:${o[0]}:${o[1]}`;
  if (kind === 'spawner') return `spawner:${o.name}:${o.x1}:${o.y1}:${o.x2}:${o.y2}:${o.params}`;
  if (kind === 'enemy') return `enemy:${o.name}:${o.x}:${o.y}:${o.flags}:${o.params}`;
  return `gimmick:${o.name}:${o.x}:${o.y}:${o.flags || 0}:${o.params}`;   // flags: its co-op/solo gate
}
function diffModes() {
  const p = S.project, a = p[S.mode], other = pairMode(S.mode), b = p[other], out = [];
  for (const [kind, list] of [['enemy', 'enemies'], ['spawner', 'spawners'], ['gimmick', 'gimmicks'], ['player', 'players']]) {
    const count = (arr) => { const m = new Map(); arr.forEach((o) => { const k = objKey(kind, o); m.set(k, (m.get(k) || 0) + 1); }); return m; };
    const ca = count(a[list]), cb = count(b[list]);
    a[list].forEach((o, i) => { const k = objKey(kind, o); if ((cb.get(k) || 0) > 0) cb.set(k, cb.get(k) - 1); else out.push({ side: 'here', kind, i, o }); });
    const ca2 = count(a[list]);
    b[list].forEach((o, i) => { const k = objKey(kind, o); if ((ca2.get(k) || 0) > 0) ca2.set(k, ca2.get(k) - 1); else out.push({ side: 'there', kind, i, o }); });
  }
  return { other, items: out };
}
function objLabel(kind, o) {
  const q = posOf(o, kind);
  return `${kind === 'player' ? 'player start' : baseName(o.name)} at ${q.x},${q.y}`;
}
function copyToMode(kind, o, mode) {
  const list = S.project[mode][LISTS[kind]], c = clone(o);
  if (kind === 'gimmick') setDepth(c, 0);
  if (kind === 'player') { if (list.length >= 6) return false; }
  if (kind === 'enemy') { const from = pairMode(mode); copyFits(copyMarks(c, S.project[from], from), S.project[mode], mode); }
  list.push(c);
  return true;
}
function renderDiff() {
  if (!S.project) return;
  const d = diffModes(), here = d.items.filter((x) => x.side === 'here'), there = d.items.filter((x) => x.side === 'there');
  $('diff-summary').textContent = d.items.length ? `${here.length} only in ${S.mode} · ${there.length} only in ${d.other}` : 'Both difficulties match';
  $('diff-list').innerHTML = d.items.map((it, k) => `<li data-k="${k}"><span class="item"><b class="sev ${it.side === 'here' ? 'here' : 'there'}"></b>${esc(objLabel(it.kind, it.o))}</span>
      <span class="act"><button type="button" class="ghost" data-act="go">Show</button>
      <button type="button" class="ghost" data-act="copy">${it.side === 'here' ? 'Copy to ' + d.other : 'Copy here'}</button></span></li>`).join('');
  $('diff-list').onclick = (e) => {
    const li = e.target.closest('li[data-k]'), b = e.target.closest('[data-act]');
    if (!li || !b) return;
    const it = d.items[+li.dataset.k], q = posOf(it.o, it.kind);
    if (b.dataset.act === 'go') {
      S.ox = q.x - view.width / S.zoom / 2; S.oy = q.y - view.height / S.zoom / 2;
      if (it.side === 'here' && kindVisible(it.kind)) { setLayer(KIND_LAYER[it.kind]); S.sel = { kind: it.kind, i: it.i }; showProps(); }
      draw();
    } else {
      snapshot();
      if (!copyToMode(it.kind, it.o, it.side === 'here' ? d.other : S.mode)) status('Six player starts at most', true);
      renderScript(); renderDiff(); draw();
    }
  };
  $('diff-copy-all').onclick = () => {
    snapshot();
    for (const it of there) copyToMode(it.kind, it.o, S.mode);
    for (const it of here) copyToMode(it.kind, it.o, d.other);
    status('Both difficulties now contain every object (their own differences kept)');
    renderScript(); renderDiff(); draw();
  };
}
// Ghosts: the other difficulty's objects that are missing here, drawn faintly with a dashed outline.
function drawCompare(ctx, z) {
  if (!S.compare || !S.project) return;
  const d = diffModes();
  ctx.save();
  ctx.setLineDash([4 / z, 3 / z]); ctx.lineWidth = 1.5 / z;
  for (const it of d.items) {
    if (it.side !== 'there') continue;
    const q = posOf(it.o, it.kind), w = it.kind === 'spawner' ? Math.max(8, q.x2 - q.x) : 16, h = it.kind === 'spawner' ? Math.max(8, q.y2 - q.y) : 32;
    ctx.strokeStyle = 'rgba(169,139,224,.9)'; ctx.fillStyle = 'rgba(169,139,224,.15)';
    const x0 = it.kind === 'spawner' ? q.x : q.x - w / 2, y0 = it.kind === 'spawner' ? q.y : q.y - h;
    ctx.fillRect(x0, y0, w, h); ctx.strokeRect(x0, y0, w, h);
    if (z >= 0.35) { ctx.fillStyle = 'rgba(169,139,224,1)'; ctx.font = `${10 / z}px sans-serif`; ctx.fillText(`${d.other}: ${it.kind === 'player' ? 'start' : baseName(it.o.name)}`, x0, y0 - 3 / z); }
  }
  ctx.restore();
}
$('btn-compare').onclick = () => {
  S.compare = !S.compare;
  $('btn-compare').classList.toggle('active', S.compare);
  $('diff-panel').classList.toggle('hidden', !S.compare);
  if (S.compare) renderDiff();
  draw();
};
$('diff-close').onclick = () => { if (S.compare) $('btn-compare').click(); };


// ---------------------------------------------------------------- play and test from here
// Play and Test here install a copy of the level ("__playtest__", its own package and stage name) as the last
// chapter, which is kept free for the editor, and start the game straight into it with the character and
// difficulty chosen next to Play. Test here also moves every player start to the clicked spot. The level's own
// install (Install) is never touched.
S.testArm = false;
const TEST_NAME = '__playtest__', TEST_CHAPTER = 32;
// The characters this game has, from the server: [{uuid, name, lobby}] (null: not asked yet). Play sends the UUID.
let playChars = null;
async function loadPlayCharacters() {   // (anew each time: a game mod may have gone on or off in the Mod Loader)
  try { playChars = (await api('/api/play/characters')).characters; } catch (e) { /* the last list; Play itself says what's wrong */ }
}
function storedPlayOptions() {
  try { return JSON.parse(localStorageGet('hod-play-options') || '{}') || {}; } catch (e) { return {}; }
}
// {character: {uuid, name} or null (the game's own choice from its save), gone: the name of a chosen one that isn't there, difficulty}
function playOptions() {
  const o = storedPlayOptions(), c = o.character;   // (a number: chosen before the list had UUIDs, the lobby's)
  const has = c !== null && c !== undefined, kept = typeof c === 'string' ? { uuid: c, name: o.name || c } : null;
  const found = !has ? null : playChars ? playChars.find((x) => (typeof c === 'number' ? x.lobby : x.uuid) === c) || null : kept;
  return { character: found, gone: has && !found ? (kept ? kept.name : 'The chosen character') : '',
           difficulty: o.difficulty === 'hard' ? 'hard' : 'normal' };
}
function fillPlayOptions() {
  const o = playOptions(), list = playChars || (o.character ? [o.character] : []);
  $('po-character').innerHTML = '<option value="">As last played</option>' +
    (o.gone ? `<option value="gone">${esc(o.gone)} (not in the game now)</option>` : '') +
    list.map((c) => `<option value="${esc(c.uuid)}">${esc(c.name)}</option>`).join('');
  $('po-character').value = o.character ? o.character.uuid : o.gone ? 'gone' : '';
  $('po-difficulty').value = o.difficulty;
}
async function openPlayOptions() {
  fillPlayOptions();
  const before = JSON.stringify(playChars);
  await loadPlayCharacters();
  if (JSON.stringify(playChars) !== before) fillPlayOptions();
}
function savePlayOptions(e) {
  const o = storedPlayOptions(), uuid = $('po-character').value;
  if (e && e.target === $('po-character')) {   // (another choice leaves a character alone that isn't there right now)
    const c = (playChars || []).find((x) => x.uuid === uuid);
    if (uuid && !c) return;
    o.character = c ? c.uuid : null; o.name = c ? c.name : '';
  }
  o.difficulty = $('po-difficulty').value;
  localStorageSet('hod-play-options', JSON.stringify(o));
}
async function playCopy(changes, what) {
  if (playCopy.busy || exporting) { status('Play is already starting the game', true); return; }
  const pkg = testPackage();
  if (!pkg) { status(`Package ${TEST_PACKAGE} is kept for Play, but ${pkgName(TEST_PACKAGE)} uses it: take that out in the mod loader`, true); return; }
  const test = Object.assign({}, serializeProject(), { name: TEST_NAME, id: TEST_NAME, former_names: [], package: pkg, chapter: TEST_CHAPTER,
                                                      stage: `stage${String(pkg).padStart(2, '0')}_99`,
                                                      title: (S.project.title || S.project.name) + ' (test)' }, changes);
  const ceOn = ceList().some((c) => ceCountPlaced(c.id));   // (the server puts such a level in a package that can hold enemy records)
  status(`Installing ${what} as chapter ${TEST_CHAPTER} (${ceOn ? 'in a package that can hold its custom enemies' : 'package ' + pkg})…`);
  $('btn-test').disabled = $('btn-play').disabled = true;
  playCopy.busy = true;
  try {
    await loadPlayCharacters();
    const o = playOptions(), who = o.character ? ', ' + o.character.name : '';
    // (replay=1: the server closes the running game first, unless it can show the level by restarting its stage)
    const r = await api('/api/export?replay=1', { method: 'POST', body: JSON.stringify(test) });
    S.index = await api('/api/index');
    const p = await api(`/api/play?stage=${encodeURIComponent(r.result.stage)}&difficulty=${o.difficulty}` +
                        (o.character ? `&character=${o.character.uuid}` : '') +
                        ((r.result.needs_hodmods || []).includes('collision-shapes') ? '&collision=1' : ''),   // (half and quarter blocks: the HoD proxy runs them)
                        { method: 'POST', body: '{}' });
    const pw = (p && p.warnings) || [];   // (Play's own say the build's sync error again, with more words: once)
    const warn = [...new Set([...(r.result.warnings || []).filter((w) => !pw.some((x) => x.includes(w))), ...pw])];
    const note = (S.saveNote ? ' Note: ' + S.saveNote : '') +
      (o.gone ? ` ${o.gone} is not in this game now (its character pack or game mod is missing, off or still being made): Play used the character last played.` : '') + (warn.length ? ' ' + warn.join(' ') : '');
    if (p && p.replay) status(`Restarting the stage with ${what} in the running game (${o.difficulty}${who}): switch to the game window.` + note, !!note);
    else status(`Starting ${what} as chapter ${TEST_CHAPTER} (${o.difficulty}${who}): the game opens straight into it${p && p.direct ? '.' : ' in about 11-13 s. Leave the game window alone until the stage loads.'}` + note, !!note);
    // Follow the run: the game is driven by a script on the server, which reports how it went.
    let done = false;
    for (let i = 0; i < 400 && !done; i++) {   // (until the script ends: it gives up by itself well before 10 minutes)
      await new Promise((r) => setTimeout(r, 1500));
      const st = await api('/api/play/status', { method: 'POST', body: '{}' }).catch(() => null);
      if (!st || st.running) continue;
      done = true;
      if (st.stopped) status('Play was stopped before the stage started');
      else if (st.code === 0) status(`In the game: ${what}, chapter ${TEST_CHAPTER} (${st.last.replace(/^started \S+ /, '')})` + note, !!note);
      else status(`Play could not start the stage: ${st.last || 'the script stopped'}`, true);
    }
    if (!done) status('Play is still trying to start the stage: see work/play_chapter.log', true);
  } finally { playCopy.busy = false; $('btn-test').disabled = $('btn-play').disabled = !!exporting; }
}
// The last package number is the editor's too (hodlib/chapterpack.py EDITOR_PACKAGE). 0 when something else has it.
const TEST_PACKAGE = 31;
function testPackage() {
  const ed = (S.index.editor_packages || {})[String(TEST_PACKAGE)], used = (S.index.packages_used || {})[String(TEST_PACKAGE)];
  return !used || (ed && ed.name === TEST_NAME) ? TEST_PACKAGE : 0;
}
function floorBelow(px, py) {
  const p = S.project, cx = Math.max(0, Math.min(p.width - 1, Math.floor(px / CELL)));
  for (let cy = Math.max(0, Math.floor(py / CELL)); cy < p.height; cy++) {
    const c = shapeCheckCode(p, p.hit[cy * p.width + cx], cy * p.width + cx);
    if (STANDABLE(c)) return cy * CELL + floorDrop(c) - 1;   // feet on its top (a bottom-half floor: 8 px lower)
  }
  return null;
}
async function testFromHere(pt) {
  const footY = floorBelow(pt.x, pt.y);
  if (footY === null) { status('No floor below that spot: click above something players can stand on', true); return; }
  const x0 = Math.round(pt.x), maxX = S.project.width * CELL - 1;
  const at = (pl) => Object.assign(clone(pl), { players: Array.from({ length: Math.max(1, pl.players.length) }, (_, i) =>
    [xWord(Math.max(0, Math.min(maxX, x0 + (i - 2) * 12)), 1), yWord(footY, 0)]) });
  try { if (!await ceReadyLevel()) return; await playCopy({ normal: at(S.project.normal), hard: at(S.project.hard) }, `the level from ${x0},${footY}`); }
  catch (e) { status('Test failed: ' + e.message, true); }
}
$('btn-test').onclick = () => {
  if (!S.project) { status('No level is open: make one with New, or open one (Open…), first', true); return; }
  S.testArm = !S.testArm;
  $('btn-test').classList.toggle('active', S.testArm);
  status(S.testArm ? 'Click the map where the players should start the test (Esc cancels)' : '');
};

// ---------------------------------------------------------------- gimmick settings (decoded parameter words)
// Read from the game's own init/update code (work/re/notes_gimmicks). Field kinds: int, float (an IEEE word), bool,
// enum, item (type << 16 | index), pos (absolute x, y at words w, w+1), points (x, y pairs from w to the end).
const MOVE_FLOOR = [   // (checked against the game code: docs/research/WATER_ARMC02_LEDGES.md)
  { w: 0, pad: 5, label: 'Look', kind: 'enum', options: { 0: 'gold tile 32×16', 1: 'grey stone ring 48×16', 2: 'teal bowl 32×16', 3: 'dark iron 48×16',
                                                   4: 'dark iron 48×16 (gear turns the other way)', 5: 'orange bar 32×8' }, tip: '6 or more looks like 0' },
  { w: 1, pad: 5, label: 'Path', kind: 'enum', options: { 0: 'back and forth', 1: 'loop to the first point' } },
  { w: 2, pad: 5, label: 'Jump-through', kind: 'bool', on: 'stand on top only', tip: 'Off: solid from every side' },
  { w: 3, pad: 5, label: 'Speed', kind: 'int', unit: 'px/s', tip: 'Negative: back and forth starts at the last point; a loop goes round backwards' },
  { w: 4, pad: 5, label: 'Trigger', kind: 'bool', on: 'waits for its trigger', tip: 'Starts still; a trigger starts/stops it, on/off runs on "on"' },
  { w: 5, label: 'Path points', kind: 'points', tip: 'The top-centre of the platform. Without points it stays at its x/y only with speed 0, back and forth with speed above 0, or a loop with speed below 0; use two or more different points' },
];
// The game's draw layers a gimmick can pick (named in its renderer: 0 SRN2D_STATICBG, 2 SRN2D_BG, 5 SRN2D_FRONT; players and
// enemies draw on 3, SRN2D_ORTHO2D). The far picture is on 0, the background tiles on 2, the foreground tiles on 5.
// Layer 0's view never follows the camera (only layers 2-6 get it, 82472740): a picture there stays put on the screen.
const DRAW_LAYER = { 0: 'far (fixed to the screen: does not scroll)', 2: 'background (behind characters)', 5: 'front (in front of characters; of the foreground tiles too above depth 15066)' };
const DRAW_LAYER3 = { 0: DRAW_LAYER[0], 1: DRAW_LAYER[2], 2: DRAW_LAYER[5] };   // (a setting of 0, 1, 2 picks layer 0, 2, 5)
const CEILING_TRAP = [   // (one init/update for all three: 8239CF58 / 8239D2B8)
  { w: 0, label: 'Drops when', kind: 'enum', options: { 0: 'its trigger fires', 1: 'on a timer', 2: 'a player enters a zone' }, padFor: { 1: 2, 2: 5 }, reset: true,
    tip: '3 or more acts as 0; a trigger also drops it in the other modes (of on/off, only "on" drops it)' },
  { w: 1, label: 'Timer', kind: 'float', unit: 's', when: { w: 0, eq: 1 }, pad: 2, tip: 'Wait before each drop (after a rise it also always waits 1 s more)' },
  { w: 1, label: 'Zone', kind: 'rect', when: { w: 0, eq: 2 }, pad: 5, here: true, tip: 'Stage pixels; a player inside drops it' },
];
// Words each init reads whatever the settings (without checking the block's size): fewer, and the game takes the rest
// from whatever follows the block. (moveFloor, treasureBox and rotateNeedle have checks of their own.)
const MIN_WORDS = { bossDoor: 2, firePillar: 6, guillotine: 5, furiko: 5, Rock: 3, balance: 2, gear0: 2, gearobj: 2, viscera: 10,
                    opdObject: 9, eraseWall: 2, shutterV: 3, shutterH: 2, snow: 2, cloud: 2, cellController: 3,
                    warpFrame: 5, warpMirror: 3, switch: 4, searchSwitch: 4, candleDlc: 10, candleRebirth: 3, survivalItem: 3,
                    attackBreakWall: 3, candle: 2, footSwitch: 2, menuSwitch: 2, ironMaiden: 2, light: 1, turnFloor: 1,
                    enemySwitch: 1, footBreakFloor: 1, chandelier: 1, attackSwitch: 1, hammer: 1, SearchLight: 1, elevator: 1,
                    ceilingEgypt: 1, ceilingGuillotine: 1, ceilingPocky: 1 };   // (a mode that needs more: its padFor)
const HIDDEN_WARP_MAGIC = 0x48494445;   // (warpMirror word 3 "HIDE": the HoD proxy's hidden-warp, build_package.HIDDEN_WARP_MAGIC)
const HIDDEN_WARP_AUTO = 0x4155544F, HIDDEN_WARP_DOOR = 0x444F4F52;   // ("AUTO", "DOOR": build_package's _AUTO, _DOOR)
const HIDDEN_WARP_SWON = 0x53574F4E;   // ("SWON": off until the gimmick it is linked under sends on; ENEMY_GATES.md)
const HIDDEN_WARP_LABELS = { [HIDDEN_WARP_MAGIC]: 'hidden mirror', [HIDDEN_WARP_AUTO]: 'auto warp', [HIDDEN_WARP_DOOR]: 'Enter door' };
// Enemy-switch groups (hodlib/bossrules.py, ENEMY_GATES.md): an enemySwitch's word 1 = GATE_MAGIC | group (16 bits; what the game takes: CAPS.gate_id) makes it
// wait until every enemy placement listing that group in its "gates" is beaten (the HoD proxy's boss-rules rows).
const GATE_MAGIC = 0x45470000, GATE_MAX = 65535, GATE_MENU = 20;
const switchGroup = (o) => { const v = hexWords(o.params || '')[1] >>> 0; return (v & 0xFFFF0000) >>> 0 === GATE_MAGIC && (v & 0xFFFF) >= 1 && (v & 0xFFFF) <= GATE_MAX ? v & 0xFFFF : 0; };
const GATE_OPTIONS = Object.fromEntries([[0, 'the nearest enemy in its room (the game\'s own)'],
  ...Array.from({ length: GATE_MENU }, (_, k) => [GATE_MAGIC + k + 1, `every enemy of group ${k + 1}`])]);
const warpHidden = (o) => baseName(fullName(o)) === 'warpMirror' && HIDDEN_WARP_LABELS[hexWords(o.params || '')[3] >>> 0];   // (its label, or undefined)
const GIMMICK_SPECS = {
  warpFrame: [
    { w: 1, label: 'Lit when its light is', kind: 'enum', options: { 0: 'off', 1: 'on' }, tip: 'Under one light: first frame off, second on. The light places the frame' },
    { w: 2, label: 'Destination', kind: 'pos', here: true, tip: 'Where the player appears (shipped warps: about 80 px above a floor)' },
    { w: 4, label: 'Prompt radius', kind: 'int', unit: 'px', tip: 'Sideways only: the player must also be within 64 px above the floor under the frame' }],
  light: [
    { w: 0, label: 'Warp frames', kind: 'enum', options: { 0: 'one (beam straight up)', 1: 'two (beam turns)' }, padFor: { '*': 3 }, tip: '2 or more turns, but only the first frame is told' },
    { w: 1, label: 'Beam tilt', kind: 'float', unit: '°', when: { w: 0, ne: 0 }, tip: 'Each frame sits this far from straight up' },
    { w: 2, label: 'Starts', kind: 'bool', on: 'on (beam on the second frame)', when: { w: 0, ne: 0 }, tip: 'Match its switch' }],
  warpMirror: [
    { w: 0, label: 'Partner mirror', kind: 'pos', here: true },
    { w: 2, label: 'Mode', kind: 'enum', options: { 0: 'inactive', 1: 'one way (enter here only)', 2: 'both ways' }, tip: '3 or more acts as 0' },
    { w: 3, label: 'Behaviour', kind: 'enum', options: { 0: 'normal: both mirrors drawn', [HIDDEN_WARP_MAGIC]: 'hidden: neither mirror drawn',
      [HIDDEN_WARP_AUTO]: 'hidden, automatic (teleport on entry)', [HIDDEN_WARP_DOOR]: 'hidden "Enter" door',
      [HIDDEN_WARP_SWON]: 'off until switched on (link it under a switch that sends on)' },
      tip: 'Hidden: the mirrors still warp (stand in one, RT at the prompt) but are not drawn: custom doors and teleporters. Automatic: warps as soon as the player stands in this end, no prompt, one way (only this end; set Mode to one way). "Enter" door: the prompt reads "Enter" instead of "Enter mirror". Off until switched on: neither mirror is drawn or usable until the gimmick it is linked under sends "on" (an enemy switch set to send on: the mirror appears when its enemies are beaten); "off" hides it again. In a game other than OpenHoD they need the game mod Enhanced Level Editor Features; without it they are normal mirrors' }],
  moveFloor: MOVE_FLOOR,
  moveFloor2: MOVE_FLOOR,
  turnFloor: [{ w: 0, label: 'Flip delay', kind: 'float', unit: 's', tip: 'Time after someone steps on it before it flips; 0 or less = 0.15 s' }],
  magnetHook: [{ w: 0, label: 'Hook points', kind: 'points' }],
  balance: [{ w: 0, label: 'Gear spacing', kind: 'int', unit: 'px', tip: 'The two gears sit half this either side' },
            { w: 1, label: 'Rope length', kind: 'int', unit: 'px', tip: 'The pans move up to this minus 32 (under 32: they stay still)' }],
  switch: [
    { w: 0, label: 'Handle', kind: 'bool', on: 'lever with its handle', def: 1, tip: 'Off: a stub without the handle (looks only)' },
    { w: 1, label: 'One use', kind: 'bool', on: 'locks after one flip' },
    { w: 2, label: 'Starts', kind: 'bool', on: 'on (lever right)' },
    { w: 3, label: 'Reach half-width', kind: 'int', unit: 'px', padFor: { '*': 5 }, tip: '0 here or in Reach height: players cannot flip it' },
    { w: 4, label: 'Reach height', kind: 'int', unit: 'px', tip: 'Up from the floor under it' }],
  footSwitch: [
    { w: 0, label: 'Sends', kind: 'enum', options: { 0: 'a trigger when stepped on', 1: 'on while held, off when released' }, tip: 'Other values act as 1' },
    { w: 1, label: 'Stays down', kind: 'bool', on: 'after one press' }],
  enemySwitch: [{ w: 0, label: 'When its enemy dies', kind: 'enum', options: { 0: 'send a trigger', 1: 'send on', 2: 'send off' },
                  tip: 'Watches the nearest enemy in its room (shipped: placed on a boss); with none there it fires after about 10 s. 3+ acts as 0' },
                { w: 1, label: 'Waits for', kind: 'enum', options: GATE_OPTIONS,
                  tip: 'A group: it fires once every enemy placed with that group (an enemy\'s "Opens switch groups") is beaten, in any order, wherever they are; nothing happens before that (no 10 s give-up). In a game other than OpenHoD it needs the game mod Enhanced Level Editor Features. Doors (bossDoor, shutters) and switched mirrors need "send on"; an eraseWall needs "send a trigger"' }],
  searchSwitch: [
    { w: 0, label: 'Zone width', kind: 'int', unit: 'px', min: 0, tip: 'Centred on it; 0 = 16 (negative: the zone ends up far away and never fires)' },
    { w: 1, label: 'Zone height', kind: 'int', unit: 'px', min: 0, tip: 'Centred on it; 0 = 16' },
    { w: 2, label: 'Needs', kind: 'enum', options: { 0: 'just being inside', 1: 'crouching (or a slide, a crouch attack)', 2: 'a slide', 3: 'holding Up',
                                                     4: 'a double jump', 5: 'a dive kick', 6: 'an attack (or a slide, a dive kick)' }, tip: '7 or more acts as 0. Works once' },
    { w: 3, label: 'Online sync', kind: 'bool', on: 'yes', tip: 'Also tells the other players online' },
    { w: 4, label: 'Gives', kind: 'item', pad: 7, tip: 'Dropped once, at the item spot (it starts at the zone)' },
    { w: 5, label: 'Item spot', kind: 'pos', pad: 7, here: true }],
  attackSwitch: [{ w: 0, label: 'Hit box', kind: 'int', unit: 'px', tip: 'Square, centred; 0 or more than 128 = 48 (a negative size acts as the same size without the minus, with no 128 cap). Sends a trigger to what it is linked under' }],
  menuSwitch: [{ w: 0, label: 'Half width', kind: 'int', unit: 'px', tip: '0 = 48; very small values make it unreachable' },
               { w: 1, label: 'Height', kind: 'int', unit: 'px', tip: 'Up from the floor; 0 = 80' }],
  cellController: [
    { w: 0, label: 'Cell type', kind: 'enum', options: { 0: '32 px, clear', 1: '64 px, clear', 2: '128 px, clear', 3: '32 px, solid', 4: '64 px, solid', 5: '128 px, solid' },
      tip: 'Clear cells shatter; solid ones are grey blocks. 6 or more reads past the game\'s table' },
    { w: 1, label: 'Columns', kind: 'int', min: 0, max: 255, hang: true, tip: 'To the right of its spot (snapped to 16 px). Never negative: the game would count down forever' },
    { w: 2, label: 'Rows', kind: 'int', min: 0, max: 255, hang: true, tip: 'Downwards' }],
  shutterV: [
    { w: 0, label: 'Type', kind: 'enum', options: { 0: '16×192', 1: '16×112', 2: '16×96', 3: 'picture only (no collision)' }, padFor: { 3: 4 }, tip: '4 or more acts as 0' },
    { w: 1, label: 'Opens by', kind: 'int', unit: 'px', tip: 'Vertical move when open (negative = up)' },
    { w: 2, label: 'Move time', kind: 'float', unit: 's', tip: '0 or less = 0.05 s' },
    { w: 3, label: 'Height', kind: 'int', unit: 'px', when: { w: 0, eq: 3 }, tip: 'Picture-only type; 0 or more than 192 = 192' }],
  shutterH: [{ w: 0, label: 'Opens by', kind: 'int', unit: 'px', tip: 'Horizontal move when open' }, { w: 1, label: 'Move time', kind: 'float', unit: 's', tip: '0 or less = 0.05 s' }],
  bossDoor: [
    { w: 0, label: 'Anchored to', kind: 'enum', options: { 0: 'floor (grows up)', 1: 'ceiling (grows down)' }, tip: '16×64, snaps to a floor or ceiling within 64 px; values other than 1 act as 0' },
    { w: 1, label: 'Re-close after', kind: 'float', unit: 's', tip: 'Wait after "off" before it shuts; "on" alone keeps it open' }],
  eraseWall: [{ w: 0, label: 'Picture pack', kind: 'int', min: -1, tip: '0 = base game; N = DLC package N (must be installed); -1 = this level\'s own picture (Own picture below)' },
              { w: 1, label: 'Picture', kind: 'int', tip: 'The base game has only picture 0' },
              { w: 0, label: 'Own picture', kind: 'ownpic', tip: 'A picture of the level\'s own: painted from tiles or uploaded; it goes into the level\'s package' }],
  attackBreakWall: [
    { w: 0, label: 'Picture pack', kind: 'int', min: -1, tip: '0 = base game; N = DLC package N (must be installed); -1 = this level\'s own picture (Own picture below)' },
    { w: 1, label: 'Picture', kind: 'int', tip: 'Base game 0-23' },
    { w: 0, label: 'Own picture', kind: 'ownpic', tip: 'A picture of the level\'s own: painted from tiles or uploaded; it goes into the level\'s package' },
    { w: 2, label: 'Drops', kind: 'item', tip: 'Appears in the middle of the wall when it breaks' },
    { w: 3, label: 'Hit box', kind: 'box', pad: 7, tip: 'From its spot snapped to 16 px; left/top must be less than right/bottom, otherwise the picture size' },
    { w: 7, label: 'Layer', kind: 'enum', options: DRAW_LAYER3, pad: 9, def: 2, tip: 'Without this word: front' },
    { w: 8, label: 'Depth', kind: 'float', pad: 9, def: 20000, tip: 'Draw order in its layer (default 20000); the background tiles are at 10000, the foreground tiles at about 15066; higher = in front' }],
  footBreakFloor: [{ w: 0, label: 'Model', kind: 'enum', options: { 0: 'rock A', 1: 'rock C', 2: 'rock B', 3: 'none (does nothing)' } }],
  candle: [
    { w: 0, label: 'Mount', kind: 'enum', options: { 0: 'free', 1: 'ceiling', 2: 'floor' }, tip: 'Ceiling and floor snap within 64 px. 3 or more = free' },
    { w: 1, label: 'Style', kind: 'int', tip: 'Free 0-13, ceiling 0-4, floor 0-31; past the end (or negative) = 0' },
    { w: 2, label: 'Drop', kind: 'bits', options: { 1: 'bigger money', 2: 'always Treasure', 4: 'no refill drops' }, tip: 'Optional word. With "always Treasure", a refill still drops first unless "no refill drops" is set too' }],
  candleDlc: [
    { w: 0, label: 'DLC', kind: 'int', pad: 10, tip: 'Package whose candle pictures it uses (0 = the base game; a DLC must be installed)' },
    { w: 1, label: 'File', kind: 'int', pad: 10, tip: 'Shipped DLCs only have file 0 (with DLC 0: the base game\'s candle sets 0-36; negative: the common candle)' },
    { w: 2, label: 'Mount', kind: 'enum', options: { 0: 'free', 1: 'ceiling', 2: 'floor' }, pad: 10 },
    { w: 3, label: 'Animation', kind: 'int', pad: 10 },
    { w: 4, label: 'Broken frame', kind: 'int', pad: 10, tip: '-1 = just fades out' },
    { w: 5, label: 'Glow size', kind: 'int', unit: 'px', pad: 10, tip: '0 = no glow' },
    { w: 6, label: 'Break sound', kind: 'enum', options: { 0: 'sound 0', 1: 'sound 1', 2: 'sound 2', 3: 'sound 3' }, pad: 10, tip: '4 or more = 0' },
    { w: 7, label: 'Layer', kind: 'enum', options: { 0: DRAW_LAYER[2], 1: DRAW_LAYER[5] }, pad: 10, tip: 'Any value other than 0 = front' },
    { w: 8, label: 'Depth', kind: 'float', pad: 10, def: 20000, tip: 'Draw order in its layer (shipped 20000); the background tiles are at 10000, the foreground tiles at about 15066; higher = in front' },
    { w: 9, label: 'Flags', kind: 'bits', options: { 1: 'mirrored', 2: 'hit-box flag', 4: 'bigger money', 8: 'always Treasure', 16: 'no refill drops' }, pad: 10,
      tip: 'With "always Treasure", a refill still drops first unless "no refill drops" is set too' }],
  candleRebirth: [
    { w: 0, label: 'Mount', kind: 'enum', options: { 0: 'free', 1: 'ceiling', 2: 'floor' }, tip: '3 or more = free' },
    { w: 1, label: 'Style', kind: 'int', tip: 'As candle' },
    { w: 2, label: 'Comes back', kind: 'int', unit: 'times', pad: 3, tip: '10 s after breaking; negative = forever' },
    { w: 3, label: 'Drops', kind: 'item', pad: 5, tip: 'Needs both the item and its chance; otherwise Treasure at 50%. A failed roll releases the game\'s "uy02" object instead' },
    { w: 4, label: 'Drop chance', kind: 'int', unit: '/ 1000', pad: 5 }],
  survivalItem: [
    { w: 0, label: 'Item', kind: 'item', pad: 3 },
    { w: 1, label: 'First after', kind: 'float', unit: 's', pad: 3, tip: '0 or less = at once' },
    { w: 2, label: 'Comes back after', kind: 'float', unit: 's', pad: 3, tip: '0 or less = only once' }],
  firePillar: [
    { w: 0, label: 'Direction', kind: 'enum', options: { 0: 'up', 1: 'down', 2: 'left', 3: 'right' }, tip: '4 or more acts as up' },
    { w: 1, label: 'Length', kind: 'int', unit: 'px', min: 0, max: 4096, hang: true, tip: '0 = up to the next wall (max 512)' },
    { w: 2, label: 'Mode', kind: 'enum', options: { 0: 'burns on a cycle (ignores triggers)', 1: 'trigger puts it out (flashes every off time)', 2: 'trigger lights it (blinks off every burn time)', 3: 'follows its trigger' },
      tip: 'A switch\'s "on" means the opposite of how it starts. 4 or more acts as 0' },
    { w: 3, label: 'Starts', kind: 'bool', on: 'lit' },
    { w: 4, label: 'Burn time', kind: 'float', unit: 's', tip: 'On a cycle: time lit (0 or less = 1 s). Lit by its trigger: it blinks off for a moment after each burn time (0 or less = 1 s). Following its trigger: the delay before going out' },
    { w: 5, label: 'Off time', kind: 'float', unit: 's', tip: 'On a cycle: time out (0 or less = 1 s). Put out by its trigger: it flashes on for a moment after each off time (0 or less = 1 s). Following its trigger: the delay before lighting' }],
  guillotine: [
    { w: 0, label: 'Ceiling', kind: 'bool', on: "don't snap to the ceiling", tip: 'Off: the pivot moves up to a ceiling within 64 px' },
    { w: 1, label: 'Chain length', kind: 'int', unit: 'px', min: 0, max: 4096, tip: '0 = 64' },
    { w: 2, label: 'Swing', kind: 'float', unit: '°', tip: 'Each side of straight down; 0 or negative = still' },
    { w: 3, label: 'Start phase', kind: 'float', tip: '-1 … 1, 0 = centre' },
    { w: 4, label: 'Period', kind: 'float', unit: 's', tip: '0 = still; negative swings the other way first' }],
  furiko: [
    { w: 0, label: 'Look', kind: 'enum', options: { 0: 'pendulum 0', 1: 'pendulum 1', 2: 'pendulum 2', 3: 'pendulum 3', 4: 'pendulum 4 (whooshes)' }, tip: '5 or more reads past the game\'s table' },
    { w: 1, label: 'Arm length', kind: 'int', unit: 'px', min: 0, max: 4096, tip: "0 = the look's own length (96, 160, 224, 288, 224). The map always shows the look's own length" },
    { w: 2, label: 'Swing', kind: 'float', unit: '°', tip: 'Each side of straight down; negative starts the other way' },
    { w: 3, label: 'Period', kind: 'float', unit: 's', nonzero: 'warn', def: 2.5, tip: 'One full swing. Never 0' },
    { w: 4, label: 'Start phase', kind: 'float', unit: 'rad', tip: '0 = centre' }],
  ceilingEgypt: CEILING_TRAP,
  ceilingGuillotine: CEILING_TRAP,
  ceilingPocky: CEILING_TRAP,
  Rock: [
    { w: 0, label: 'Rolls', kind: 'enum', options: { '-1': 'left', 1: 'right' },
      tip: 'Above 0 rolls right, 0 or below left. A bigger number only spins it faster (0: slides); every rock speeds up to 400 px/s in 1.5 s' },
    { w: 1, label: 'Every', kind: 'int', unit: '× 0.1 s', min: 1, def: 10, tip: '1 = every 0.1 s (0 or less: a rock every frame). New words start at 10 (shipped rocks use 10-30)' },
    { w: 2, label: 'Count', kind: 'int', tip: '0 = endless (a negative count never reaches 0 either)' }],
  rotateNeedle: [
    { w: 0, label: 'Start angle', kind: 'float', unit: '°' },
    { w: 1, label: 'Turn time', kind: 'float', unit: 's', tip: 'One full turn; negative turns the other way; 0 = still' },
    { w: 2, label: 'Spokes', kind: 'list', max: 4, item: { kind: 'enum', options: { 0: 'blade 0', 1: 'blade 1', 2: 'blade 2', 3: 'empty slot' } }, tip: 'Spread evenly around the hub (up to 4)' }],
  hammer: [{ w: 0, label: 'Crank hits', kind: 'int', tip: 'Hits on its attackSwitch to wind it back up; 0 = 1' }],
  ironMaiden: [
    { w: 0, label: 'Kind', kind: 'enum', options: { 0: 'trap (grabs players)', 1: 'no trap, on a stand (looks only)', 2: 'no trap' }, tip: 'The trap snaps to a floor up to 64 px below' },
    { w: 1, label: 'Boss uses it', kind: 'bool', on: 'yes', tip: `The Puppet Master (stock or a copy, while he is the stage's boss) picks iron maidens with this on for his iron-maiden attack and does not move to them above 3/4 health: keep them within about ${PUPPET_MAIDEN_REACH} px of him (tried in game: one 125 px away worked, 134 px and more did not; the distance is from his dolls to the maiden, not from the player; Chapter 2: 100 px to each side, 60 px lower). Below 3/4 health he prefers the ones with it off and flies beside one: keep those in his room. A PushBox within 22 px blocks an iron maiden` }],
  SearchLight: [{ w: 0, label: 'Turns', kind: 'enum', options: { '-1': 'clockwise', 1: 'counter-clockwise' },
                  tip: 'While its switch is on: 10° every 3 s, back and forth over 60°. The number multiplies each step (2 = 20°, 0 = it does not turn). Of two lights whose beams cross, one must be positive for the crossing to hit' }],
  chandelier: [{ w: 0, label: 'Look', kind: 'enum', options: { 0: 'look 0', 1: 'look 1' } }],
  gear0: [
    { w: 0, label: 'Gear', kind: 'enum', options: { 0: 'gear A (solid)', 1: 'gear A 2', 2: 'gear A 3', 3: 'gear A 4', 4: 'gear B (solid)', 5: 'gear B 2', 6: 'gear B 3', 7: 'gear B 4',
                                                    8: 'gear C', 9: 'gear C 2', 10: 'large gear (solid)' }, tip: 'Solid gears can be stood on. 11 or more acts as 1' },
    { w: 1, label: 'Turn time', kind: 'float', unit: 's', nonzero: 'warn', def: 8, tip: 'Seconds per full turn; negative turns the other way. Never 0' }],
  gearobj: [
    { w: 0, label: 'Picture', kind: 'int', min: 0, max: 25, tip: '0-3: small set, 4-25: large set' },
    { w: 1, label: 'Mirrored', kind: 'bool', on: 'flipped left-right', tip: 'Only the value 1 mirrors' }],
  cloud: [{ w: 0, label: 'Picture', kind: 'enum', options: { 0: 'cloud 0', 1: 'cloud 1', 2: 'cloud 2' }, tip: 'The three pictures are the same' },
          { w: 1, label: 'Clouds', kind: 'int', min: 0, max: 256, hang: true, tip: 'How many drift at once (0 = none)' }],
  snow: [
    { w: 0, label: 'Area', kind: 'enum', options: { 0: 'whole screen (follows the camera)', 1: 'a box from this spot' }, padFor: { 1: 4 }, tip: '2 or more acts as 0' },
    { w: 1, label: 'Flakes', kind: 'int', min: 0, max: 10000, hang: true, tip: 'How many flakes at once' },
    { w: 2, label: 'Box width', kind: 'int', unit: 'px', min: 0, when: { w: 0, eq: 1 }, tip: 'This spot is the top-left corner' },
    { w: 3, label: 'Box height', kind: 'int', unit: 'px', min: 0, when: { w: 0, eq: 1 } }],
  viscera: [
    { w: 0, label: 'Texture repeat', kind: 'int', def: 1, nonzero: 'crash', tip: 'Slices per texture copy; smaller = more copies. Never 0: the game divides by it' },
    { w: 1, label: 'Inner radius', kind: 'int', unit: 'px' },
    { w: 2, label: 'Outer radius', kind: 'int', unit: 'px' },
    { w: 3, label: 'Slices', kind: 'int', min: 1, def: 1, tip: 'Pieces around the circle' },
    { w: 4, label: 'Ripples', kind: 'int', min: 1, def: 1 },
    { w: 5, label: 'Ripple detail', kind: 'int', min: 1, def: 1, tip: 'Steps per ripple; keep slices × ripples × detail small (0 draws nothing)' },
    { w: 6, label: 'Inner colour', kind: 'rgba' },
    { w: 7, label: 'Outer colour', kind: 'rgba' },
    { w: 8, label: 'Scroll time', kind: 'float', unit: 's', tip: 'Bigger = slower; 0 = still; negative reverses' },
    { w: 9, label: 'Spin time', kind: 'float', unit: 's', tip: 'Seconds per half turn, more than 0.5 (smaller values wrap round: 0.5 does not turn); 0 = still' }],
  diffusionFloor: [{ w: 0, label: 'Clutter boxes', kind: 'records', stride: 5, item: 'Box', fields: [
    { o: 0, label: 'Clutter', kind: 'enum', options: { 0: 'papers', 1: 'gems', 2: 'breads', 3: 'candies' } },
    { o: 1, label: 'Area (stage pixels)', kind: 'rect' }] }],
  opdObject: [
    { w: 0, label: 'DLC', kind: 'int', tip: 'The picture file comes from this DLC; it must be installed' },
    { w: 1, label: 'File', kind: 'int' },
    { w: 2, label: 'Object', kind: 'int' },
    { w: 3, label: 'Layer', kind: 'enum', options: DRAW_LAYER3, def: 1, tip: 'Other values act as background' },
    { w: 4, label: 'Depth', kind: 'float', def: 20000, tip: 'Draw order in its layer (shipped 12000-30000); the background tiles are at 10000, the foreground tiles at about 15066; higher = in front. At 0 on the far layer it hides behind the far picture' },
    { w: 5, label: 'Start time', kind: 'float', unit: 's', tip: 'Offsets copies of the same animation' },
    { w: 6, label: 'Flip', kind: 'enum', options: { 0: 'none', 1: 'upside down', 2: 'left-right', 3: 'both' } },
    { w: 7, label: 'Scale', kind: 'float', def: 1, tip: '1 = normal size' },
    { w: 8, label: 'Rotation', kind: 'float', unit: 'rad' }],
  piano: [{ w: 0, label: 'Prize', kind: 'item', none: 'treasure (money)', tip: 'Dropped when the tune is played' }],
  elevator: [{ w: 0, label: 'Shaft', kind: 'enum', options: { 0: 'chapter 1 (x 2616, stops y 224 / 1744)', 1: 'chapter 5 (x 3256, stops y 1200 / 1728)' },
               tip: 'Two shafts built into the game (2 or more acts as 0). On sends it to the lower stop, off to the upper one' }],
};
// Trigger messages: 521 = a trigger (toggle), 522 = on/off. What each parent sends and each child reacts to.
const TRIG_SENDS = { switch: () => [522], footSwitch: (w) => [(w[0] | 0) !== 0 ? 522 : 521], enemySwitch: (w) => [inRange(w[0], 3) === 0 ? 521 : 522],
                     attackBreakWall: () => [521], searchSwitch: () => [521], light: () => [522] };
const TRIG_ACCEPTS = { shutterV: [522], shutterH: [522], bossDoor: [522], elevator: [522], warpFrame: [522], eraseWall: [521],
                       drawBridge: [521, 522], sluice: [521, 522], moveFloor: [521, 522], moveFloor2: [521, 522], light: [521, 522],
                       firePillar: [521, 522], ceilingEgypt: [521, 522], ceilingGuillotine: [521, 522], ceilingPocky: [521, 522],
                       switch: [521, 522], attackBreakWall: [], footBreakFloor: [], turnFloor: [], guillotine: [], chandelier: [],
                       SearchLight: [522], lightningWeather: [521], hammer: [522], treasureBox: [521] };
const TRIG_NAME = { 521: 'a trigger', 522: 'on/off' };
const fview = new DataView(new ArrayBuffer(4));
function wordFloat(u) { fview.setUint32(0, u >>> 0); return fview.getFloat32(0); }
function floatWord(f) { fview.setFloat32(0, f); return fview.getUint32(0); }
function gimmickSpec(o) { return GIMMICK_SPECS[baseName(fullName(o))] || null; }
// As the game links (82377770): the nearest earlier gimmick one level up; a top-level one ends the search. A cellController
// makes its blocks as level-1 gimmicks right after itself, so a level-2 gimmick reaching one links under its last block
// (given here as the cellController's index).
function parentIndex(list, i) {
  const d = depthOf(list[i].name);
  if (d) for (let j = i - 1; j >= 0; j--) {
    const dj = depthOf(list[j].name);
    if (dj === d - 1 || (d === 2 && cellBlocks(list[j]))) return j;
    if (dj === 0) return -1;
  }
  return -1;
}
// How many blocks a cellController makes (none unless it has both columns and rows; 82388330).
function cellBlocks(o) {
  const w = hexWords(o.params || '');
  return baseName(fullName(o)) === 'cellController' && (w[1] | 0) > 0 && (w[2] | 0) > 0 ? (w[1] | 0) * (w[2] | 0) : 0;
}
// Linked under a cellController's blocks (a level-2 gimmick after one): blocks never send a signal.
function underBlocks(list, i) {
  const p = parentIndex(list, i);
  return p >= 0 && depthOf(list[i].name) === 2 && baseName(fullName(list[p])) === 'cellController';
}
function hasSender(list, i) { return parentIndex(list, i) >= 0 && !underBlocks(list, i); }
// The game's children of a gimmick: they come after it, before the next top-level one.
function childrenOf(list, i) {
  const out = [];
  for (let j = i + 1; j < list.length && depthOf(list[j].name) > 0; j++) if (parentIndex(list, j) === i) out.push(j);
  return out;
}
// A child's place among its parent's children in the game: a linked cellController's blocks take places too (they
// are level-1 gimmicks made right after it, so they link under the top-level gimmick before it).
function childSlot(list, par, i) {
  let k = 0;
  for (let j = par + 1; j < i; j++) {
    if (parentIndex(list, j) === par) k++;
    if (!depthOf(list[par].name) && depthOf(list[j].name) >= 1) k += cellBlocks(list[j]);
  }
  return k;
}
// An attackSwitch linked directly under a gimmick sends that gimmick a trigger (521) when hit.
function hasHitSwitch(list, i) {
  return childrenOf(list, i).some((j) => baseName(fullName(list[j])) === 'attackSwitch');
}
// A moving floor that ever moves: no trigger wait, or something to start it (the move loop returns early otherwise).
function moveFloorRuns(list, i) {
  const w = hexWords(list[i].params || '');
  return (w[4] | 0) === 0 || hasSender(list, i) || hasHitSwitch(list, i) || scriptMoves(list[i]);
}
function triggerNotes(list, i) {
  const o = list[i], n = baseName(fullName(o)), w = hexWords(o.params || ''), par = parentIndex(list, i), out = [];
  const blk = underBlocks(list, i), src = par >= 0 && !blk;
  if (blk) {
    out.push("⚠ The game links it under the last block of the cellController before it (blocks are level-1 gimmicks made right after it), and a block never sends a signal.");
  } else if (par >= 0) {
    const pn = baseName(fullName(list[par])), send = TRIG_SENDS[pn] && TRIG_SENDS[pn](hexWords(list[par].params || '')), acc = TRIG_ACCEPTS[n];
    if (acc && !acc.length) out.push(`${n} ignores its trigger.`);
    else if (send && acc && !send.some((m) => acc.includes(m)) && !(acc.includes(521) && hasHitSwitch(list, i))) {   // (its attackSwitch child still opens it)
      out.push(`⚠ ${pn} sends ${send.map((m) => TRIG_NAME[m]).join('/')}, but ${n} only reacts to ${acc.map((m) => TRIG_NAME[m]).join('/')}: it will never respond.` +
               (pn === 'footSwitch' ? (acc.includes(522) ? ' Set the plate to send on/off.' : ' Set the plate to send a trigger.') : ''));
    }
  } else if (scriptMoves(o)) {
    // (nothing is missing: the level's script works it)
  } else if (['shutterV', 'shutterH', 'bossDoor'].includes(n)) {
    out.push('⚠ No trigger: link a switch to it, or it never opens.');
  } else if (n === 'eraseWall' && !hasHitSwitch(list, i)) {
    out.push('⚠ No trigger: link it under a floor plate set to send a trigger, a breakable wall, a search zone or an enemy switch set to send a trigger, or it never opens.');
  }
  if (n === 'warpFrame') {   // (only a light places a frame and makes it usable: message 518, sent once at its set-up)
    const lp = par >= 0 && baseName(fullName(list[par])) === 'light' ? list[par] : null;
    if (!lp) out.push('⚠ Works only linked under a light: the light places the frame and makes it usable (a switch can drive the light).');
    else {
      const k = childSlot(list, par, i), lw = hexWords(lp.params || '');
      if (k >= 2 || (k === 1 && (lw[0] | 0) !== 1)) out.push('⚠ Its light never reaches it: a light places its first frame, and a second one only with Warp frames set to two (the blocks of a cellController linked before it count as frames too).');
    }
  }
  if ((n === 'moveFloor' || n === 'moveFloor2') && (w[4] | 0) !== 0 && !src && !hasHitSwitch(list, i) && !scriptMoves(o)) out.push('⚠ Waits for a trigger but has none: it never moves.');
  if ((n === 'moveFloor' || n === 'moveFloor2') && moveFloorRuns(list, i)) { const bad = moveFloorRouteProblem(w); if (bad) out.push('⚠ ' + bad); }
  if (['ceilingEgypt', 'ceilingGuillotine', 'ceilingPocky'].includes(n) && !((w[0] | 0) === 1 || (w[0] | 0) === 2) && !src && !hasHitSwitch(list, i) && !scriptMoves(o)) out.push('⚠ Drops when its trigger fires, but it has none: it never drops.');
  if (n === 'firePillar' && par >= 0 && inRange(w[2], 4) === 0) out.push('Burns on a cycle: it ignores its trigger (pick another mode to use the switch).');
  if (n === 'attackSwitch' && par >= 0) {
    const pn = baseName(fullName(list[par])), acc = TRIG_ACCEPTS[pn];
    if (pn !== 'hammer' && acc && !acc.includes(521)) out.push(acc.length ? `⚠ Hitting it sends a trigger, but ${pn} only reacts to on/off: it will never respond.` : `⚠ Hitting it sends a trigger, but ${pn} ignores triggers: it will never respond.`);
  }
  if (par >= 0 && n !== 'warpFrame' && baseName(fullName(list[par])) === 'light') {   // (a light tells only its first child, and a second with two warp frames)
    const k = childSlot(list, par, i), lw = hexWords(list[par].params || '');
    if (k >= 2 || (k === 1 && (lw[0] | 0) !== 1)) out.push('⚠ Its light never tells it anything: a light reaches its first child, and a second one only with Warp frames set to two.');
  }
  if (n === 'attackSwitch' && par < 0) out.push('Hitting it sends a trigger to the gimmick it is linked under (shipped: a hammer, which it winds back up): link it under one.');
  if (n === 'SearchLight' && par < 0) out.push('Turns only while a switch keeps it on: link one to it.');
  if (['diffusionFloor', 'setItem'].includes(n)) out.push('Its own x/y are not used: the positions are in its settings.');
  if (n === 'moveFloor') out.push('Can be stood on only in the room where its path starts; moveFloor2 (same settings) works across rooms.');
  if (n === 'magnetHook') out.push('Its own x/y choose the room for all its hooks: keep it in the same room as the points.');
  if (['drawBridge', 'sluice', 'sluiceWater', 'elevator'].includes(n)) out.push(n === 'elevator' ? "Hard-wired to fixed shafts (option 0: Chapter 1's, option 1: Chapter 5's): it ignores where it is placed." : "Hard-wired to Chapter 1's positions: it ignores where it is placed.");
  if (n === 'piano') out.push("Hard-wired to Chapter 2's piano room (its prize drops at 2162, 1400): it ignores where it is placed.");
  if (n === 'sluiceWater') out.push("Chapter 1's two pools (x 1104–1392, y 1408–1568 full; x 1296–1712, y 1776–1904 empty): each pool is water only inside the room at its centre. For water anywhere else, paint Water (0x08) collision.");
  if (n === 'warpFrame' && par >= 0 && baseName(fullName(list[par])) === 'light') out.push('Its light places the frame (on the beam); x/y are not used.');
  if (n === 'warpMirror' && (w[3] >>> 0) === HIDDEN_WARP_SWON) {   // (a switched mirror: only "on" (522) turns it on)
    const send = src && TRIG_SENDS[baseName(fullName(list[par]))] && TRIG_SENDS[baseName(fullName(list[par]))](hexWords(list[par].params || ''));
    if (!src) out.push('⚠ Off until switched on, but nothing is linked above it: it never appears. Link it under a switch (an enemy switch set to send on).');
    else if (send && !send.includes(522)) out.push(`⚠ ${baseName(fullName(list[par]))} sends a trigger, but a switched mirror turns on only with on/off: set it to send on.`);
  }
  if (n === 'enemySwitch' && switchGroup(o)) {
    const g = switchGroup(o), k = (place().enemies || []).filter((e) => Array.isArray(e.gates) && e.gates.includes(g)).length;
    out.push(k ? `Waits for the ${k} enem${k === 1 ? 'y' : 'ies'} of group ${g} (here), then sends to what is linked under it.`
               : `⚠ No enemy here is in group ${g} (an enemy's "Opens switch groups"): in the game it watches the nearest enemy, as a plain enemy switch.`);
  }
  return out;
}
function renderGimmickFields(i) {
  const o = place().gimmicks[i], spec = gimmickSpec(o);
  const notes = triggerNotes(place().gimmicks, i);
  $('p-gimmick').classList.toggle('hidden', !spec && !notes.length);
  $('p-gnote').innerHTML = notes.map(esc).join('<br>');
  $('p-gfields').innerHTML = '';
  if (!spec) return;
  const w = hexWords(o.params || '');
  let html = '';
  for (const f of spec) {
    if (!fieldShown(f, w)) continue;
    html += `<label class="fl"${f.tip ? ` title="${esc(hostWords(f.tip))}"` : ''}>${esc(f.label)}</label>` + fieldHtml(f, f.w, w);
  }
  $('p-gfields').innerHTML = html;
  $('p-gfields').querySelectorAll('select[data-k="item"]').forEach((s) => setItemSelect(s, +s.dataset.v));
}
// A field shows only in the mode it belongs to: when: { w, eq } (eq a number or a list).
function fieldShown(f, w) {
  if (!f.when) return true;
  const v = w[f.when.w] | 0;
  if (f.when.ne !== undefined) return v !== f.when.ne;
  return Array.isArray(f.when.eq) ? f.when.eq.includes(v) : v === f.when.eq;
}
const gNum = (k, v, f = {}) => `<input type="number" data-w="${k}" data-k="int" value="${v | 0}"` +
  (f.min !== undefined ? ` min="${f.min}" data-min="${f.min}"` : '') + (f.max !== undefined ? ` max="${f.max}" data-max="${f.max}"` : '') + '>';
const gPick = (k, title = 'Click the map to set it') => `<button type="button" class="ghost" data-pick="${k}" title="${title}">Pick</button>`;
const gDel = (k, n, title) => `<button type="button" class="icon" data-del="${k}" data-n="${n}" title="${title}">×</button>`;
// One field's controls; k is the absolute word index (records and lists place their fields further on).
function fieldHtml(f, k, w) {
  const v = w[k] | 0, unit = f.unit ? `<span class="muted small">${esc(f.unit)}</span>` : '';
  switch (f.kind) {
    case 'enum':
      return `<select data-w="${k}" data-k="enum">` + Object.entries(f.options).map(([o, t]) => `<option value="${o}"${+o === v ? ' selected' : ''}>${esc(t)}</option>`).join('') +
             (f.options[v] === undefined ? `<option value="${v}" selected>${v} (not seen in the game)</option>` : '') + '</select>';
    case 'bool': return `<label class="chk"><input type="checkbox" data-w="${k}" data-k="bool"${v ? ' checked' : ''}> ${esc(f.on || 'yes')}</label>`;
    case 'float': return `<div class="pair"><input type="number" step="any" data-w="${k}" data-k="float" value="${+wordFloat(w[k] || 0).toFixed(4)}">${unit}</div>`;
    case 'item': return `<select data-w="${k}" data-k="item" data-v="${(w[k] || 0) >>> 0}"${f.pad ? ` data-pad="${f.pad}"` : ''}><option value="0">${esc(f.none || 'nothing')}</option>${itemOptions()}</select>`;
    case 'pos': return `<div class="pair">${gNum(k, w[k])}${gNum(k + 1, w[k + 1])}${gPick(k)}</div>`;
    case 'rect':   // x1, y1, x2, y2 in stage pixels
      return `<div class="pair"><span class="muted small">from</span>${gNum(k, w[k], { min: 0 })}${gNum(k + 1, w[k + 1], { min: 0 })}</div>` +
             `<div class="pair"><span class="muted small">to</span>${gNum(k + 2, w[k + 2], { min: 0 })}${gNum(k + 3, w[k + 3], { min: 0 })}` +
             `<button type="button" class="ghost" data-pickrect="${k}" title="Click two opposite corners on the map">Pick</button></div>`;
    case 'box': {   // left, top, right, bottom relative to the object's spot snapped to 16 px
      const ok = (w[k] | 0) < (w[k + 2] | 0) && (w[k + 1] | 0) < (w[k + 3] | 0);
      return '<div class="gbox">' + ['left', 'top', 'right', 'bottom'].map((s, j) => `<label><span class="muted small">${s}</span>${gNum(k + j, w[k + j])}</label>`).join('') +
             (k + 3 < w.length && !ok ? '<span class="muted small gnote">Not a box: the picture size is used</span>' : '') + '</div>';
    }
    case 'ownpic': {   // the level's own wall picture: pick one, paint a new one, edit it, upload one
      const o = S.sel && getObj(S.sel), kind = o ? WALL_KIND[baseName(fullName(o))] : '', list = ownWalls(kind);
      const cur = (w[0] | 0) === -1 ? (w[1] | 0) : -1;
      const opts = `<option value="-1"${cur < 0 ? ' selected' : ''}>none (the game's)</option>` +
        list.map((e, i) => `<option value="${i}"${cur === i ? ' selected' : ''}>own ${i}${e && e.image ? '' : ' (missing)'}</option>`).join('') +
        (cur >= list.length ? `<option value="${cur}" selected>own ${cur} (missing)</option>` : '');
      return `<div class="gownpic"><select data-ownpic="${esc(kind)}">${opts}</select>` +
        `<button type="button" class="ghost" data-ownpaint="new" title="Paint a new picture from tiles (or copy an area of the map)">Paint new…</button>` +
        (cur >= 0 && cur < list.length ? `<button type="button" class="ghost" data-ownpaint="${cur}" title="Paint this picture again">Edit…</button>` : '') +
        `<button type="button" class="ghost" data-ownupload="1" title="A PNG or JPG of your own (at most 1024 × 1024 px)">Upload…</button></div>`;
    }
    case 'bits':   // one checkbox per flag bit of the word
      return '<div class="gbits">' + Object.entries(f.options).map(([bit, t]) =>
        `<label class="chk"><input type="checkbox" data-w="${k}" data-k="bit" data-bit="${bit}"${(w[k] & +bit) ? ' checked' : ''}${f.pad ? ` data-pad="${f.pad}"` : ''}> ${esc(t)}</label>`).join('') + '</div>';
    case 'rgba': {   // one word R, G, B, A (high byte first)
      const u = (w[k] || 0) >>> 0, rgb = '#' + (u >>> 8).toString(16).padStart(6, '0');
      return `<div class="pair"><input type="color" data-w="${k}" data-k="rgb" value="${rgb}">` +
             `<input type="number" min="0" max="255" data-w="${k}" data-k="alpha" value="${u & 255}" title="Opacity (0-255)"><span class="muted small">alpha</span></div>`;
    }
    case 'points': {
      let rows = '';
      for (let j = k, n = 1; j + 1 < w.length; j += 2, n++) rows += `<div class="pair"><span class="muted small">${n}</span>${gNum(j, w[j])}${gNum(j + 1, w[j + 1])}${gPick(j)}${gDel(j, 2, 'Remove this point')}</div>`;
      return `<div class="gpoints">${rows}<button type="button" class="ghost" data-addpt="${k}">Add point</button></div>`;
    }
    case 'list': {   // one word per entry, from k to the end (at most f.max)
      let rows = '';
      const n = Math.min(f.max || 99, Math.max(0, w.length - k));
      for (let j = 0; j < n; j++) rows += `<div class="pair"><span class="muted small">${j + 1}</span>${fieldHtml(f.item, k + j, w)}${gDel(k + j, 1, 'Remove')}</div>`;
      return `<div class="gpoints">${rows}${n < (f.max || 99) ? `<button type="button" class="ghost" data-add="${k}" data-n="1">Add</button>` : ''}</div>`;
    }
    case 'records': {   // groups of f.stride words from k to the end, each with its own fields
      let rows = '';
      for (let r = k, n = 1; r + f.stride <= w.length; r += f.stride, n++) {
        rows += `<div class="grecord"><div class="pair"><b class="small">${esc(f.item || 'Entry')} ${n}</b>${gDel(r, f.stride, 'Remove')}</div>` +
                f.fields.map((ff) => `<span class="muted small">${esc(ff.label)}</span>${fieldHtml(ff, r + ff.o, w)}`).join('') + '</div>';
      }
      return `<div class="gpoints">${rows}<button type="button" class="ghost" data-add="${k}" data-n="${f.stride}">Add ${esc((f.item || 'entry').toLowerCase())}</button></div>`;
    }
    default: return `<div class="pair">${gNum(k, v, f)}${unit}</div>`;
  }
}
function setGimmickWords(o, fn) {
  snapshot();
  const w = hexWords(o.params || '');
  fn(w);
  o.params = wordsHex(w.map((v) => v >>> 0));
  showProps(); draw();
}
$('p-gfields').addEventListener('change', (e) => {
  const el = e.target, o = S.sel && S.sel.kind === 'gimmick' && getObj(S.sel);
  if (o && el.dataset.ownpic !== undefined) {   // the level's own picture n, or back to the game's (pack 0, picture 0)
    const n = +el.value;
    setGimmickWords(o, (w) => { padWords(o, w, Math.max(2, MIN_WORDS[baseName(fullName(o))] || 0)); if (n < 0) { w[0] = 0; w[1] = 0; } else { w[0] = 0xFFFFFFFF; w[1] = n; } });
    return;
  }
  if (!o || el.dataset.w === undefined) return;
  const k = +el.dataset.w, kind = el.dataset.k;
  if (kind !== 'bool' && el.value === '') { showProps(); return; }
  const old = (hexWords(o.params || '')[k] || 0) >>> 0;
  let v = kind === 'bool' ? (el.checked ? 1 : 0) : kind === 'float' ? floatWord(+el.value) : kind === 'int' ? Math.round(+el.value) | 0 : +el.value >>> 0;
  if (kind === 'int') v = Math.max(el.dataset.min !== undefined ? +el.dataset.min : -Infinity, Math.min(el.dataset.max !== undefined ? +el.dataset.max : Infinity, v));
  if (kind === 'rgb') v = ((parseInt(el.value.slice(1), 16) << 8) | (old & 255)) >>> 0;
  if (kind === 'alpha') v = ((old & 0xFFFFFF00) | Math.max(0, Math.min(255, Math.round(+el.value) || 0))) >>> 0;
  if (kind === 'bit') v = el.checked ? (old | +el.dataset.bit) >>> 0 : (old & ~+el.dataset.bit) >>> 0;
  const span = (s) => (s.kind === 'box' || s.kind === 'rect' ? 4 : s.kind === 'pos' ? 2 : 1);
  const fld = (gimmickSpec(o) || []).find((s) => s.pad && k >= s.w && k < s.w + span(s) && (!s.when || fieldShown(s, hexWords(o.params || ''))));
  const modeF = (gimmickSpec(o) || []).find((s) => s.w === k && s.padFor);   // (a mode whose words the game reads without checking)
  const modePad = modeF ? modeF.padFor[v] || (v ? modeF.padFor['*'] : 0) || 0 : 0;   // ('*': any value other than 0)
  const pad = Math.max(k + 1, +el.dataset.pad || 0, fld ? fld.pad : 0, modePad, MIN_WORDS[baseName(fullName(o))] || 0);   // (and the words the game always reads)   // (some words are read only when the whole block is there)
  // (up to the word, then the word itself, then the rest: a mode is set before the words it decides are added)
  setGimmickWords(o, (w) => {
    if (modeF && modeF.reset && (w[k] >>> 0) !== (v >>> 0) && w.length > k + 1) w.length = k + 1;   // (another mode whose words mean something else: start them afresh)
    padWords(o, w, k); w[k] = v; padWords(o, w, pad);
  });
});
// Words added to reach a field get the field's def (the game's own default, or a safe start such as Rock's 10), not 0.
function padWords(o, w, n) {
  const spec = gimmickSpec(o) || [];
  while (w.length < n) {
    const k = w.length, here = spec.find((s) => s.here && s.kind === 'pos' && (k === s.w || k === s.w + 1));
    if (here) { w.push(GY(k === here.w ? o.x : o.y)); continue; }   // (a spot the game reads: start at the gimmick, not at 0,0)
    const zone = spec.find((s) => s.here && s.kind === 'rect' && k >= s.w && k < s.w + 4 && fieldShown(s, w));
    if (zone) { const x = GY(o.x), y = GY(o.y); w.push([Math.max(0, x - 64), Math.max(0, y), x + 64, y + 160][k - zone.w]); continue; }   // (a zone under the trap)
    const f = spec.find((s) => s.w === k && s.def !== undefined);
    w.push(!f ? 0 : f.kind === 'float' ? floatWord(f.def) : f.def >>> 0);
  }
}
$('p-gfields').addEventListener('click', (e) => {
  const b = e.target.closest('button'), o = S.sel && S.sel.kind === 'gimmick' && getObj(S.sel);
  if (!b || !o) return;
  if (b.dataset.ownpaint !== undefined) { wpOpen(o, WALL_KIND[baseName(fullName(o))], b.dataset.ownpaint === 'new' ? null : +b.dataset.ownpaint); return; }
  if (b.dataset.ownupload !== undefined) { ownWallUpload(o, WALL_KIND[baseName(fullName(o))]); return; }
  if (b.dataset.pick !== undefined) {
    S.pickPos = { ref: o, w: +b.dataset.pick };
    view.style.cursor = 'crosshair';
    status('Click the map to set that position (Esc cancels)');
  } else if (b.dataset.pickrect !== undefined) {
    S.pickPos = { ref: o, w: +b.dataset.pickrect, rect: true };
    view.style.cursor = 'crosshair';
    status('Click one corner of the box, then the opposite corner (Esc cancels)');
  } else if (b.dataset.del !== undefined) {
    const k = +b.dataset.del, n = +b.dataset.n;
    setGimmickWords(o, (w) => w.splice(k, n));
  } else if (b.dataset.add !== undefined) {   // a new list entry / record: a copy of the last one (or zeros; boxes around the object)
    const start = +b.dataset.add, n = +b.dataset.n;
    setGimmickWords(o, (w) => {
      while (w.length < start) w.push(0);
      const have = w.length - start - ((w.length - start) % n);
      w.length = start + have;
      if (have >= n) w.push(...w.slice(w.length - n));
      else {
        const rec = new Array(n).fill(0), spec = gimmickSpec(o) || [], f = spec.find((s) => s.w === start && s.kind === 'records');
        const box = f && f.fields.find((ff) => ff.kind === 'rect');
        if (box) { const x = GY(o.x), y = GY(o.y); rec.splice(box.o, 4, Math.max(0, x - 64), Math.max(0, y - 64), x + 64, y + 16); }
        w.push(...rec);
      }
    });
  } else if (b.dataset.addpt !== undefined) {
    const start = +b.dataset.addpt;
    setGimmickWords(o, (w) => {
      while (w.length < start) w.push(0);
      const n = w.length - start;
      if (n >= 2) w.push(w[w.length - 2] + 32, w[w.length - 1]); else w.push(GY(o.x), GY(o.y));
    });
  }
});

// ---- Wall picture painter: a small non-modal canvas painted with the tile palette's brush (left click; right click
// erases one cell of the layer), or copied from an area of the map. Saved as a PNG in projects/assets and kept with
// its cells, so it can be painted again later.
const WP = { o: null, kind: '', idx: null, w: 8, h: 6, bg: null, fg: null, picking: null, down: 0 };
function wpOpen(o, kind, idx) {
  if ($('dlg-wallpaint').open && WP.dirty && !confirm('The wall picture being painted is not saved. Leave it and start this one?')) return;
  WP.dirty = false;
  const e = idx === null ? null : ownWalls(kind)[idx];
  const c = e && e.cells && typeof e.cells === 'object' ? e.cells : null;
  WP.o = o; WP.kind = kind; WP.idx = idx; WP.picking = null; WP.mode = S.mode;
  WP.w = c ? c.w : 8; WP.h = c ? c.h : 6;
  const n = WP.w * WP.h;
  let bg = null, fg = null;
  try { if (c) { bg = typedFromB64(c.bg, Uint32Array, n); fg = typedFromB64(c.fg, Uint32Array, n); } } catch (err) { bg = fg = null; }
  const damaged = c && (!bg || !fg || bg.length !== n || fg.length !== n);   // (cut short or edited by hand: start afresh)
  WP.bg = !c || damaged ? new Uint32Array(n) : bg;
  WP.fg = !c || damaged ? new Uint32Array(n) : fg;
  if (c && !damaged && Array.isArray(c.ts)) {   // (the tilesets it was painted with, by key: this level's slots for them now)
    const usedSlots = new Set();
    for (const a of [WP.bg, WP.fg]) for (let i = 0; i < n; i++) if (a[i]) usedSlots.add(a[i] >>> 24);
    if (c.ts.some((k, i) => typeof k === 'string' && k && usedSlots.has(i + 1) && !S.project.tilesets.includes(k))) snapshot();   // (a tileset it uses comes back into the level: undoable)
    const slot = c.ts.map((k, i) => (typeof k === 'string' && k && usedSlots.has(i + 1) ? tilesetIndex(k) + 1 : 0));
    for (const a of [WP.bg, WP.fg]) for (let i = 0; i < n; i++) { const s = slot[(a[i] >>> 24) - 1]; if (a[i] && s) a[i] = rebase(a[i], s); }
  }
  $('wp-title').textContent = (kind === 'ewall' ? 'Hidden wall' : 'Breakable wall') + ' picture ' + (idx === null ? '(new)' : 'own ' + idx);
  $('wp-w').value = WP.w; $('wp-h').value = WP.h;
  $('wp-note').textContent = e && e.image && !c ? 'This picture was uploaded: painting starts afresh and replaces it.'
    : damaged ? 'Its painting is damaged: painting starts afresh and replaces it.' : '';
  if (!$('dlg-wallpaint').open) $('dlg-wallpaint').show();
  wpDraw();
}
function wpResize(w, h) {
  w = Math.max(1, Math.min(OWN_WALL_CELLS, w | 0)); h = Math.max(1, Math.min(OWN_WALL_CELLS, h | 0));
  const bg = new Uint32Array(w * h), fg = new Uint32Array(w * h);
  for (let y = 0; y < Math.min(h, WP.h); y++) for (let x = 0; x < Math.min(w, WP.w); x++) { bg[y * w + x] = WP.bg[y * WP.w + x]; fg[y * w + x] = WP.fg[y * WP.w + x]; }
  Object.assign(WP, { w, h, bg, fg });
  $('wp-w').value = w; $('wp-h').value = h;
  wpDraw();
}
function wpScale() { return Math.max(1, Math.min(3, Math.floor(Math.min(560 / (WP.w * CELL), 400 / (WP.h * CELL))))) * CELL; }
function wpDraw() {
  const cv = $('wp-canvas'), s = wpScale();
  cv.width = WP.w * s; cv.height = WP.h * s;
  const ctx = cv.getContext('2d');
  ctx.imageSmoothingEnabled = false;
  for (let y = 0; y < WP.h; y++) for (let x = 0; x < WP.w; x++) {   // (a checker where it is empty: see-through in the game)
    ctx.fillStyle = (x + y) % 2 ? '#2a2a33' : '#33333d';
    ctx.fillRect(x * s, y * s, s, s);
  }
  for (const layer of ['bg', 'fg']) for (let i = 0; i < WP.w * WP.h; i++) drawTile(ctx, WP[layer][i], (i % WP.w) * s, Math.floor(i / WP.w) * s, s);
}
function wpCell(ev) {
  const cv = $('wp-canvas'), r = cv.getBoundingClientRect(), s = wpScale() * (r.width / cv.width);
  return [Math.floor((ev.clientX - r.left) / s), Math.floor((ev.clientY - r.top) / s)];
}
function wpPaint(cx, cy, erase) {
  const layer = $('wp-layer').value;
  if (erase) { if (cx >= 0 && cy >= 0 && cx < WP.w && cy < WP.h) { WP[layer][cy * WP.w + cx] = 0; WP.dirty = true; } wpDraw(); return; }
  const b = S.brush;
  if (!b) { status('Pick tiles in the tile palette first: they are the brush for the wall picture', true); return; }
  if ([b.source, ...(b.tilesets || [])].some((k) => k && !S.project.tilesets.includes(k))) snapshot();   // (its tileset joins the level: undoable)
  const ts = b.source ? tilesetIndex(b.source) + 1 : 0, slots = b.tilesets ? b.tilesets.map((k) => tilesetIndex(k) + 1) : null;
  const cell = (v) => (!v ? 0 : slots ? rebase(v, slots[(v >>> 24) - 1]) : ts ? rebase(v, ts) : v);
  WP.dirty = true;
  for (let y = 0; y < b.h; y++) for (let x = 0; x < b.w; x++) {
    const gx = cx + x, gy = cy + y, j = y * b.w + x;
    if (gx < 0 || gy < 0 || gx >= WP.w || gy >= WP.h || (b.mask && !b.mask[j])) continue;
    const at = gy * WP.w + gx;
    if (b.useFg && b.useBg) { WP.fg[at] = cell(b.fg[j]); WP.bg[at] = cell(b.bg[j]); continue; }   // (both layers: each into its own)
    const v = (b.useFg && b.fg && b.fg[j]) || (b.useBg && b.bg && b.bg[j]) || (!b.useFg && !b.useBg && ((b.fg && b.fg[j]) || (b.bg && b.bg[j]))) || 0;
    WP[layer][at] = cell(v);
  }
  wpDraw();
}
function wpPickAt(pt) {   // "Copy from map": two clicks on the map, opposite corners; the cells between become the picture
  if (!WP.picking) return false;
  const p = S.project, cx = Math.max(0, Math.min(p.width - 1, Math.floor(pt.x / CELL))), cy = Math.max(0, Math.min(p.height - 1, Math.floor(pt.y / CELL)));
  if (!WP.picking.first) { WP.picking.first = [cx, cy]; status('Now click the opposite corner of the area (Esc cancels)'); return true; }
  const [ax, ay] = WP.picking.first;
  WP.picking = null; view.style.cursor = '';
  const x0 = Math.min(ax, cx), y0 = Math.min(ay, cy), w = Math.min(OWN_WALL_CELLS, Math.abs(cx - ax) + 1), h = Math.min(OWN_WALL_CELLS, Math.abs(cy - ay) + 1);
  Object.assign(WP, { w, h, bg: new Uint32Array(w * h), fg: new Uint32Array(w * h) });
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) { const i = (y0 + y) * p.width + x0 + x; WP.bg[y * w + x] = p.bg[i]; WP.fg[y * w + x] = p.fg[i]; }
  $('wp-w').value = w; $('wp-h').value = h;
  WP.dirty = true;
  if (!$('dlg-wallpaint').open) $('dlg-wallpaint').show();
  wpDraw();
  status(`Copied ${w} × ${h} cells from the map into the wall picture: paint over it, then Save picture`);
  return true;
}
function sameWall(o, mode) {   // a wall again after an await: an undo or redo rebuilds the gimmicks, so by name and spot
  const g = place().gimmicks;
  if (!o || S.mode !== mode) return null;   // (never a copy of it on the other difficulty)
  if (g.includes(o)) return o;
  return g.find((x) => x.name === o.name && x.x === o.x && x.y === o.y) || null;
}
function wpWall() {   // the wall being painted for
  const same = sameWall(WP.o, WP.mode);
  if (same) WP.o = same;
  return same;
}
async function wpSave() {
  let o = wpWall();
  if (!o) { status('That wall is gone (deleted, or the other difficulty is shown): select it and press Save picture again (the painting stays here)', true); return; }
  if (!WP.bg.some(Boolean) && !WP.fg.some(Boolean)) { status('The picture is empty: paint some tiles first', true); return; }
  const keys = new Set();
  for (const layer of ['bg', 'fg']) for (const v of WP[layer]) if (v) keys.add(S.project.tilesets[(v >>> 24) - 1]);
  try { await Promise.all([...keys].filter(Boolean).map((k) => ensureAtlas(k))); } catch (e) { status('A tileset of the picture could not be loaded: ' + e.message, true); return; }
  const cv = document.createElement('canvas');
  cv.width = WP.w * CELL; cv.height = WP.h * CELL;
  const ctx = cv.getContext('2d');
  for (const layer of ['bg', 'fg']) for (let i = 0; i < WP.w * WP.h; i++) drawTile(ctx, WP[layer][i], (i % WP.w) * CELL, Math.floor(i / WP.w) * CELL, CELL);
  const list = ownWalls(WP.kind);
  let idx = WP.idx === null ? list.length : WP.idx;
  if (idx >= CAPS.own_wall_pictures) { status(`A level holds at most ${CAPS.own_wall_pictures} own pictures of each kind on ${targetGame()}`, true); return; }
  const stem = (S.project.name || 'level').replace(/[^A-Za-z0-9_-]/g, '_').slice(0, 40);
  let r;
  try { r = await api('/api/asset', { method: 'POST', body: JSON.stringify({ name: `${stem}_${WP.kind}${idx}.png`, image: cv.toDataURL('image/png') }) }); }
  catch (e) { status('Saving the picture failed: ' + e.message, true); return; }
  o = wpWall();   // (checked again: the upload took a moment)
  if (!o) { status('That wall is gone (deleted, or the other difficulty is shown): select it and press Save picture again (the painting stays here)', true); return; }
  idx = WP.idx === null ? ownWalls(WP.kind).length : Math.min(idx, ownWalls(WP.kind).length);   // (a picture added meanwhile keeps its number; never a hole)
  if (idx >= CAPS.own_wall_pictures) { status(`A level holds at most ${CAPS.own_wall_pictures} own pictures of each kind on ${targetGame()}`, true); return; }
  snapshot();
  const own = S.project.own_walls = Object.assign({ ewall: [], bwall: [] }, S.project.own_walls || {});
  own[WP.kind] = ownWalls(WP.kind).slice();
  own[WP.kind][idx] = { image: r.name, cells: { w: WP.w, h: WP.h, bg: b64FromTyped(WP.bg), fg: b64FromTyped(WP.fg), ts: S.project.tilesets.slice(0, 255) } };
  const w = hexWords(o.params || '');
  padWords(o, w, Math.max(2, MIN_WORDS[baseName(fullName(o))] || 0));
  w[0] = 0xFFFFFFFF; w[1] = idx;
  o.params = wordsHex(w);
  WP.idx = idx; WP.dirty = false;
  $('wp-title').textContent = (WP.kind === 'ewall' ? 'Hidden wall' : 'Breakable wall') + ' picture own ' + idx;
  showProps(); draw();
  status(`Saved as the level's own ${WP.kind === 'ewall' ? 'hidden' : 'breakable'} wall picture ${idx} (${WP.w * CELL} × ${WP.h * CELL} px)`);
}
async function ownWallUpload(o, kind) {
  const mode = S.mode;
  const inp = document.createElement('input');
  inp.type = 'file'; inp.accept = 'image/png,image/jpeg';
  inp.onchange = async () => {
    try {
      const file = await readFile(inp);
      const im = await loadImage(file.data);
      if (im.width > OWN_WALL_CELLS * CELL || im.height > OWN_WALL_CELLS * CELL) throw new Error(`the picture is ${im.width} × ${im.height} px: at most ${OWN_WALL_CELLS * CELL} × ${OWN_WALL_CELLS * CELL}`);
      if (ownWalls(kind).length >= CAPS.own_wall_pictures) throw new Error(`a level holds at most ${CAPS.own_wall_pictures} own pictures of each kind on ${targetGame()}`);
      const m = file.name.match(/^(.*?)(\.[A-Za-z]+)?$/);
      const name = (m[1].replace(/[^A-Za-z0-9_.-]/g, '_').slice(0, 50) || 'wall') + (m[2] || '.png').toLowerCase();
      const r = await api('/api/asset', { method: 'POST', body: JSON.stringify({ name, image: file.data }) });
      o = sameWall(o, mode);
      if (!o) throw new Error('that wall is gone (deleted, or the other difficulty is shown)');
      const list = ownWalls(kind), idx = list.length;   // (read after the upload: a picture saved meanwhile stays)
      if (idx >= CAPS.own_wall_pictures) throw new Error(`a level holds at most ${CAPS.own_wall_pictures} own pictures of each kind on ${targetGame()}`);
      snapshot();
      const own = S.project.own_walls = Object.assign({ ewall: [], bwall: [] }, S.project.own_walls || {});
      own[kind] = list.concat([{ image: r.name }]);
      const w = hexWords(o.params || '');
      padWords(o, w, Math.max(2, MIN_WORDS[baseName(fullName(o))] || 0));
      w[0] = 0xFFFFFFFF; w[1] = idx;
      o.params = wordsHex(w);
      showProps(); draw();
      const odd = im.width % 16 || im.height % 16;
      status(`Uploaded ${r.name} as the level's own ${kind === 'ewall' ? 'hidden' : 'breakable'} wall picture ${idx} (${im.width} × ${im.height} px)` +
             (odd ? ': in the game it is made a multiple of 16 px, see-through to the right and below' : ''));
    } catch (e) { status('Upload failed: ' + e.message, true); }
  };
  inp.click();
}
$('wp-close').onclick = () => {
  if (WP.dirty && !confirm('The wall picture being painted is not saved. Close it anyway?')) return;
  WP.picking = null; WP.dirty = false; view.style.cursor = ''; $('dlg-wallpaint').close();
};
$('wp-save').onclick = () => wpSave();
$('wp-clear').onclick = () => { WP.bg.fill(0); WP.fg.fill(0); wpDraw(); };
$('wp-w').addEventListener('change', () => wpResize(+$('wp-w').value, WP.h));
$('wp-h').addEventListener('change', () => wpResize(WP.w, +$('wp-h').value));
$('wp-from-map').onclick = () => { WP.picking = { first: null }; view.style.cursor = 'crosshair'; status('Copy from map: click one corner of the area on the map (Esc cancels)'); };
$('wp-canvas').addEventListener('contextmenu', (e) => e.preventDefault());
$('wp-canvas').addEventListener('mousedown', (e) => { WP.down = e.button === 2 ? 2 : 1; const [x, y] = wpCell(e); wpPaint(x, y, WP.down === 2); });
$('wp-canvas').addEventListener('mousemove', (e) => { if (!WP.down) return; const [x, y] = wpCell(e); wpPaint(x, y, WP.down === 2); });
window.addEventListener('mouseup', () => { WP.down = 0; });
// One map click for a "Pick" button: returns true when it used the click.
function pickPositionAt(pt) {
  const pp = S.pickPos;
  if (!pp) return false;
  S.pickPos = null; view.style.cursor = '';
  if (!place().gimmicks.includes(pp.ref)) return true;   // deleted or other difficulty meanwhile
  const p = S.project, x = Math.max(0, Math.min(p.width * CELL - 1, Math.round(pt.x))), y = Math.max(0, Math.min(p.height * CELL - 1, Math.round(pt.y)));
  if (pp.rect && !pp.first) {   // a box: the first click is one corner, the second the opposite one
    S.pickPos = { ...pp, first: [x, y] }; view.style.cursor = 'crosshair';
    status(`First corner ${x}, ${y}: now click the opposite corner (Esc cancels)`);
    return true;
  }
  if (pp.rect) {
    const [x0, y0] = pp.first;
    setGimmickWords(pp.ref, (w) => { padWords(pp.ref, w, Math.max(pp.w + 4, MIN_WORDS[baseName(fullName(pp.ref))] || 0)); w.splice(pp.w, 4, Math.min(x0, x), Math.min(y0, y), Math.max(x0, x), Math.max(y0, y)); });
    status(`Box ${Math.min(x0, x)},${Math.min(y0, y)} – ${Math.max(x0, x)},${Math.max(y0, y)}`);
    return true;
  }
  setGimmickWords(pp.ref, (w) => { padWords(pp.ref, w, Math.max(pp.w + 2, MIN_WORDS[baseName(fullName(pp.ref))] || 0)); w[pp.w] = x; w[pp.w + 1] = y; });
  status(`Set to ${x}, ${y}`);
  return true;
}
// Paths, targets and zones of gimmicks drawn on the map (all moving floors / hooks; more for the selected one).
function drawGimmickGuides(ctx, z) {
  if (!S.project || !layerVisible('gimmicks')) return;
  const list = place().gimmicks, sel = S.sel && S.sel.kind === 'gimmick' ? S.sel.i : -1;
  ctx.save();
  ctx.lineWidth = 1.5 / z;
  list.forEach((o, i) => {
    const n = baseName(fullName(o)), w = hexWords(o.params || ''), on = i === sel;
    const pts = [], first = n === 'magnetHook' ? 0 : n === 'moveFloor' || n === 'moveFloor2' ? 5 : -1;
    if (first >= 0) for (let k = first; k + 1 < w.length; k += 2) pts.push([w[k] | 0, w[k + 1] | 0]);
    if (pts.length) {
      ctx.strokeStyle = on ? '#4cc9b0' : 'rgba(76,201,176,.45)'; ctx.setLineDash(n === 'magnetHook' ? [3 / z, 3 / z] : []);
      ctx.beginPath(); pts.forEach(([x, y], k) => (k ? ctx.lineTo(x, y) : ctx.moveTo(x, y))); ctx.stroke(); ctx.setLineDash([]);
      ctx.fillStyle = ctx.strokeStyle;
      pts.forEach(([x, y]) => ctx.fillRect(x - 3 / z, y - 3 / z, 6 / z, 6 / z));
    }
    if (!on) return;
    const ox = GY(o.x), oy = GY(o.y), spec = gimmickSpec(o) || [];
    ctx.strokeStyle = '#e8b84a'; ctx.fillStyle = '#e8b84a'; ctx.font = `${11 / z}px sans-serif`;
    // (positions, zones and boxes of these are drawn for every one of them, by drawSettingGuides)
    const shown = ['warpFrame', 'warpMirror', 'searchSwitch', 'diffusionFloor', 'ceilingEgypt', 'ceilingGuillotine', 'ceilingPocky', 'snow', 'attackBreakWall'].includes(n);
    for (const f of spec.filter((s) => !shown && s.kind === 'pos' && fieldShown(s, w) && s.w + 1 < w.length)) {
      const x = w[f.w] | 0, y = w[f.w + 1] | 0;
      ctx.setLineDash([5 / z, 4 / z]); ctx.beginPath(); ctx.moveTo(ox, oy); ctx.lineTo(x, y); ctx.stroke(); ctx.setLineDash([]);
      ctx.beginPath(); ctx.arc(x, y, 6 / z, 0, Math.PI * 2); ctx.stroke();
      ctx.fillText(f.label, x + 8 / z, y - 6 / z);
    }
    const box = (k, label) => {   // x1, y1, x2, y2 at word k
      const x1 = w[k] | 0, y1 = w[k + 1] | 0, x2 = w[k + 2] | 0, y2 = w[k + 3] | 0;
      ctx.setLineDash([5 / z, 4 / z]); ctx.strokeRect(Math.min(x1, x2), Math.min(y1, y2), Math.abs(x2 - x1), Math.abs(y2 - y1)); ctx.setLineDash([]);
      ctx.fillText(label, Math.min(x1, x2) + 4 / z, Math.min(y1, y2) - 4 / z);
    };
    for (const f of spec.filter((s) => !shown && fieldShown(s, w))) {
      if (f.kind === 'rect' && f.w + 3 < w.length) box(f.w, f.label);
      if (f.kind === 'box' && f.w + 3 < w.length && (w[f.w] | 0) < (w[f.w + 2] | 0) && (w[f.w + 1] | 0) < (w[f.w + 3] | 0)) {   // relative to the spot snapped to 16 px
        const bx = ox - ox % 16, by = oy - oy % 16, l = w[f.w] | 0, t = w[f.w + 1] | 0;
        ctx.setLineDash([5 / z, 4 / z]); ctx.strokeRect(bx + l, by + t, (w[f.w + 2] | 0) - l, (w[f.w + 3] | 0) - t); ctx.setLineDash([]);
        ctx.fillText(f.label, bx + l + 4 / z, by + t - 4 / z);
      }
      if (f.kind === 'records') {
        const r = f.fields.find((ff) => ff.kind === 'rect');
        if (r) for (let k = f.w, n = 1; k + f.stride <= w.length; k += f.stride, n++) box(k + r.o, `${f.item || ''} ${n}`.trim());
      }
    }
    if (n === 'searchSwitch') {
      const zw = (w[0] | 0) || 16, zh = (w[1] | 0) || 16;
      ctx.strokeRect(ox - zw / 2, oy - zh / 2, zw, zh);
    }
    if (n === 'firePillar' && (w[1] | 0) > 0) {
      const d = [[0, -1], [0, 1], [-1, 0], [1, 0]][inRange(w[0], 4)], L = w[1] | 0;
      ctx.beginPath(); ctx.moveTo(ox, oy); ctx.lineTo(ox + d[0] * L, oy + d[1] * L); ctx.stroke();
    }
  });
  ctx.restore();
}

// ---------------------------------------------------------------- keyboard
let spaceDown = false;
window.addEventListener('keyup', (e) => { if (e.code === 'Space') spaceDown = false; });
window.addEventListener('keydown', (e) => {
  const k = e.key.toLowerCase();
  if (e.ctrlKey && k === 's') {
    e.preventDefault();
    if (document.activeElement && document.activeElement.blur) document.activeElement.blur();   // applies a pending field edit
    saveWithAsk().catch((er) => status('Save failed: ' + er.message, true));
    return;
  }
  if (document.querySelector('dialog[open]')) return;
  const typing = e.target.matches('textarea, select, input:not([type=checkbox]):not([type=radio]):not([type=range])');
  if (e.ctrlKey && (k === 'd' || k === 'f')) e.preventDefault();   // never the browser's bookmark / find
  if (typing) return;
  if (drag && ((e.ctrlKey && (k === 'z' || k === 'y' || k === 'd')) || ['Delete', 'Backspace'].includes(e.key) || e.key.startsWith('Arrow'))) {
    e.preventDefault(); return;   // (mid-drag the grids and objects are in use)
  }
  if (e.ctrlKey && k === 'z') { e.preventDefault(); restore(S.undo, S.redo); return; }
  if (e.ctrlKey && k === 'y') { e.preventDefault(); restore(S.redo, S.undo); return; }
  if (e.ctrlKey && k === 'd') { e.preventDefault(); duplicateSel(); return; }
  if (e.ctrlKey && k === 'c' && !S.area && S.tpSel && ['bg', 'fg'].includes(S.layer)) { e.preventDefault(); tpCopy(); return; }
  if (e.ctrlKey && (k === 'c' || k === 'x') && S.area) { e.preventDefault(); areaCopy(k === 'x'); return; }
  if (e.ctrlKey && k === 'v' && TP.clip && (S.lastCopy === 'prefab' || !S.clipboard)) { e.preventDefault(); tpPaste(); return; }
  if (e.ctrlKey && k === 'v' && S.clipboard) { e.preventDefault(); areaPaste(); return; }
  if (e.ctrlKey && k === 'f') { e.preventDefault(); if (!['enemies', 'gimmicks'].includes(S.layer)) setLayer('enemies'); $('cat-filter').focus(); return; }
  if (e.ctrlKey || e.altKey || e.metaKey) return;
  if (e.code === 'Space') { spaceDown = true; e.preventDefault(); return; }
  if (e.key === 'Tab') { e.preventDefault(); document.body.classList.toggle('compact'); resize(); return; }
  if ((e.key === 'Delete' || e.key === 'Backspace') && S.area && S.tool === 'area') { areaDelete(); return; }
  if ((e.key === 'Delete' || e.key === 'Backspace') && S.tpSel && ['bg', 'fg'].includes(S.layer) && tpDelete()) return;
  if ((e.key === 'Delete' || e.key === 'Backspace') && S.layer === 'paths') { ptDelete(e.shiftKey); return; }
  if ((e.key === 'Enter' || e.key === 'Escape') && S.layer === 'paths' && (S.ptAdd != null || e.key === 'Escape' && S.ptSel)) {
    if (S.ptAdd != null) ptEndAdd(); else { S.ptSel = null; renderPathPanel(); draw(); }
    return;
  }
  if ((e.key === 'Delete' || e.key === 'Backspace') && S.layer === 'music' && S.mzSel != null && mzZones()[S.mzSel]) { mzDelete(S.mzSel); return; }
  if (e.key === 'Delete' || e.key === 'Backspace') { deleteSelected(); return; }
  if (e.key === 'Escape' && S.brPick != null) { e.preventDefault(); brEndPick(); return; }
  if (e.key === 'Escape' && S.layer === 'music' && S.mzSel != null) { S.mzSel = null; renderZoneList(); draw(); return; }
  if (e.key === 'Escape' && S.slopeFrom) { S.slopeFrom = null; status('Slope line: click the cell corner where the next slope starts'); draw(); return; }
  if (e.key === 'Escape') { S.linkFrom = null; S.sel = null; S.multi = []; S.tpSel = null; areaClear(); S.testArm = false; $('btn-test').classList.remove('active'); S.pickPos = null; WP.picking = null; view.style.cursor = ''; showProps(); draw(); return; }
  if (e.key.startsWith('Arrow') && multiOn()) {   // several objects: all nudge (one undo step per run of presses)
    e.preventDefault();
    const step = e.shiftKey ? 16 : 1, sel = multiLive().map((s) => ({ ...s }));
    const dx = e.key === 'ArrowLeft' ? -step : e.key === 'ArrowRight' ? step : 0, dy = e.key === 'ArrowUp' ? -step : e.key === 'ArrowDown' ? step : 0;
    if (!S.nudging) snapshot();
    S.multi = sel; S.nudging = true;
    clearTimeout(S.nudgeEnd);
    S.nudgeEnd = setTimeout(() => { S.nudging = false; showProps(); }, 600);
    for (const s of sel) { const q = posXY(s); moveObj(s, q.x + dx, q.y + dy); }
    touch(); draw();
    return;
  }
  if (e.key.startsWith('Arrow') && S.sel) {
    e.preventDefault();
    const o = getObj(S.sel), step = e.shiftKey ? 16 : 1, kind = S.sel.kind;
    if (kind === 'gimmick' && !o.x && !o.y) { status('A stage-wide object stays at 0,0: edit the positions in its settings', true); return; }
    const x = kind === 'player' ? xPx(o[0]) : kind === 'spawner' ? o.x1 : kind === 'enemy' ? xPx(o.x) : GY(o.x);
    const y = kind === 'gimmick' ? GY(o.y) : Y(yField(o, kind));
    const dx = e.key === 'ArrowLeft' ? -step : e.key === 'ArrowRight' ? step : 0;
    const dy = e.key === 'ArrowUp' ? -step : e.key === 'ArrowDown' ? step : 0;
    if (!S.nudging || !S.nudgeStart || S.nudgeStart.ref !== o) {   // (the same object, not just the same index)
      if (!S.nudging) snapshot();
      S.nudging = true;
      S.nudgeStart = { ref: o, o: clone(o) };
    }
    clearTimeout(S.nudgeEnd);
    S.nudgeEnd = setTimeout(() => { S.nudging = false; S.nudgeStart = null; showProps(); }, 600);   // params/loot follow setItem moves
    if (kind === 'gimmick') Object.assign(o, clone(S.nudgeStart.o));   // shift pickups from their unclamped start
    moveObj(S.sel, x + dx, y + dy); touch(); showPosition(); draw();
    return;
  }
  if (e.shiftKey && /^Digit[1-9]$/.test(e.code)) {
    const c = COLLISION[+e.code.slice(5) - 1];
    if (c) { S.collValue = c[0]; S.collShape = null; setLayer('hit'); setTool('collision'); renderCollisionList(); }
    return;
  }
  if (/^Digit[0-9]$/.test(e.code)) { setLayer(LAYERS[(+e.code.slice(5) + 9) % 10]); return; }   // (0 is the tenth layer, Paths)
  const visible = (t) => !!document.querySelector(`#toolbar [data-tool="${t}"]:not(.hidden)`);
  const pick = (...ts) => { const t = ts.find(visible); if (t) setTool(t); };
  if (k === 'v') pick('select', 'player');
  else if (k === 'b') pick({ hit: 'collision', rooms: 'room', music: 'zone', paths: 'path' }[S.layer] || 'stamp', 'stamp');
  else if (k === 'e') pick('erase');
  else if (k === 'r') pick('rect');
  else if (k === 'i') pick('pick');
  else if (k === 'm') pick('area');
  else if (k === 's' && !e.ctrlKey && !e.metaKey) { if (S.layer !== 'hit') setLayer('hit'); setTool('slope'); }
  else if (k === 'a') pick('enemy', 'gimmick');
  else if (k === 'l') { if (S.layer !== 'gimmicks') setLayer('gimmicks'); setTool('link'); }
  else if (k === 'g') $('btn-grid').click();
  else if (k === 'f') { if (e.shiftKey) frameSelection(); else fit(); }
  else if (k === 'h') $('dlg-help').showModal();
  else if (k === 'k') $('btn-check').click();
  else if (k === 'o') objListShow(!(S.olist && ['enemies', 'gimmicks'].includes(S.layer)));   // (from another layer: show it)
});
// ---------------------------------------------------------------- objects in the level (O)
// The enemies/gimmicks palette can list what is placed instead of the catalog: grouped by type, click to find
// one on the map, replace or delete a whole type at once.
S.olist = false; S.olOpen = new Set(); S.olClosed = new Set(); S.olReplace = null; S.olReplaceText = '';
function olEntries() {
  const pl = place(), p = S.project, out = [];
  const room = (x, y) => { const cx = Math.floor(x / CELL), cy = Math.floor(y / CELL); return inBounds(cx, cy) ? p.hit[cy * p.width + cx] >> 8 : 0; };
  if (S.layer === 'enemies') {
    pl.enemies.forEach((e, i) => { const x = xPx(e.x), y = Y(e.y); out.push({ kind: 'enemy', i, name: e.name, x, y, room: room(x, y), cond: (e.y >> 14) & 3, face: e.x & 1 }); });
    pl.spawners.forEach((s, i) => {
      const x = s.x1, y = Y(s.y1), mx = (x + s.x2) >> 1, my = (y + Y(s.y2)) >> 1;   // (room: the area's middle)
      out.push({ kind: 'spawner', i, name: s.name, x, y, room: room(mx, my), cond: (s.y1 >> 14) & 3 });
    });
  } else {
    pl.gimmicks.forEach((g, i) => {
      const x = GY(g.x), y = GY(g.y), wide = !g.x && !g.y;
      out.push({ kind: 'gimmick', i, name: baseName(fullName(g)), x, y, room: wide ? -1 : room(x, y), cond: ((g.flags || 0) >> 14) & 3, depth: depthOf(g.name) });
    });
  }
  return out;
}
function objListSig() { return [S.layer, S.mode, $('cat-filter').value, S.olReplace, [...S.olOpen].join('|'), [...S.olClosed].join('|')].join('\n'); }
function objListRefresh() {
  if (!['enemies', 'gimmicks'].includes(S.layer)) return;
  if (S.olProject !== S.project) { S.olProject = S.project; S.olOpen.clear(); S.olClosed.clear(); S.olReplace = null; S.olSig = null; }
  if (objListSig() !== S.olSig) { clearTimeout(S.olTimer); renderObjList(); }
  else if (S.edits !== S.olEdits && !S.olTimer) S.olTimer = setTimeout(objListLater, 150);   // edits come in bursts (a drag)
  const key = S.sel ? S.sel.kind + ':' + S.sel.i : '';
  document.querySelectorAll('#obj-list li.ol-row').forEach((li) => li.classList.toggle('active', li.dataset.key === key));
}
function objListLater() {   // (not while a button on the list is held: the click would land on a rebuilt list)
  if (document.querySelector('#obj-list:active')) S.olTimer = setTimeout(objListLater, 150); else renderObjList();
}
function renderObjList() {
  clearTimeout(S.olTimer); S.olTimer = null;
  if (!S.project || !S.olist) return;
  S.olSig = objListSig(); S.olEdits = S.edits;
  const f = $('cat-filter').value.trim().toLowerCase(), all = olEntries();
  const shown = (kind, name) => (kind === 'gimmick' ? name : enemyName(name) || name);   // what a type is listed as
  const ents = all.filter((e) => !f || e.name.toLowerCase().includes(f) || (e.kind !== 'gimmick' && enemyName(e.name).toLowerCase().includes(f)));
  const groups = new Map();
  for (const e of ents) { const key = e.kind + ':' + e.name; if (!groups.has(key)) groups.set(key, []); groups.get(key).push(e); }
  const keys = [...groups.keys()].sort((a, b) => {
    const [ka, na] = [a.slice(0, a.indexOf(':')), a.slice(a.indexOf(':') + 1)], [kb, nb] = [b.slice(0, b.indexOf(':')), b.slice(b.indexOf(':') + 1)];
    return ka.localeCompare(kb) || shown(ka, na).localeCompare(shown(kb, nb));
  });
  if (S.olReplace && !all.some((e) => e.kind + ':' + e.name === S.olReplace)) S.olReplace = null;   // (that type is gone)
  const what = S.layer === 'enemies' ? 'enemies and spawners' : 'gimmicks';
  $('ol-sum').textContent = `${ents.length}${f ? ' of ' + all.length : ''} ${what}, ${keys.length} type${keys.length === 1 ? '' : 's'} ` +
    `(${modeWord(S.mode)})`;
  const open = (key) => S.olOpen.has(key) || (!S.olClosed.has(key) && (!!f || keys.length <= 3));
  const cond = (c) => (c === 1 ? ' · co-op' : c === 2 ? ' · solo' : '');
  const html = [];
  for (const key of keys) {
    const list = groups.get(key), { kind, name } = list[0];
    const pic = kind !== 'gimmick' && portraitSrc(name), thumb = kind === 'gimmick' ? gimmickThumb(name) : spriteThumb(name);
    const icon = thumb ? `<img src="${thumb}" alt="">` : pic ? `<img src="${esc(pic)}" alt="">`
      : kind === 'gimmick' ? `<b class="gicon" style="background:${gimmickStyle(name).color}">${esc(gimmickStyle(name).glyph)}</b>` : '';
    const cnt = `<span class="cnt">×${list.length}${kind === 'spawner' ? ' spawner' + (list.length === 1 ? '' : 's') : ''}</span>`;
    const common = kind !== 'gimmick' && enemyName(name);   // (the count goes on the second line, by the internal name)
    const title = common ? `<span class="nm2"><span>${esc(common)}</span><span class="muted small">${esc(name)}${cnt}</span></span>` : esc(name) + cnt;
    const acts = (kind !== 'gimmick' ? `<button type="button" class="icon" data-act="replace" title="Change every ${esc(name)} to another type…"><svg class="ic sm"><use href="#i-swap"/></svg></button>` : '') +
      `<button type="button" class="icon danger" data-act="delete" title="Delete every ${esc(name)}${kind === 'gimmick' ? ' (and what they drive)' : ''}"><svg class="ic sm"><use href="#i-trash"/></svg></button>`;
    html.push(`<li class="ol-group" data-group="${esc(key)}" title="${esc(kind === 'gimmick' ? name : enemyLabel(name))}"><span class="item">${open(key) ? '▾' : '▸'} ${icon}${title}</span><span class="acts">${acts}</span></li>`);
    if (S.olReplace === key) {
      html.push(`<li class="ol-replace" data-group="${esc(key)}"><input id="ol-to" list="ol-names" placeholder="new type" spellcheck="false" value="${esc(S.olReplaceText)}">` +
        `<button type="button" class="primary" data-act="replace-go">Replace</button><button type="button" class="ghost" data-act="replace-cancel">Cancel</button>` +
        `<label class="chk small" title="Every one on Normal and on Hard (one undo step)"><input id="ol-both" type="checkbox"${S.olBoth ? ' checked' : ''}> Normal and Hard</label></li>`);
    }
    if (!open(key)) continue;
    for (const e of list) {
      const where = e.room === -1 ? 'whole stage' : `${e.x}, ${e.y}` + (e.room ? ` · room ${e.room}` : '');
      const warn = e.room === 0 && e.kind === 'enemy' ? ' <span class="warn" title="Outside every room: an enemy here never notices players">· outside rooms</span>' : '';
      const face = e.kind === 'enemy' ? (e.face ? ' · ▶' : ' · ◀') : '';
      const depth = e.depth ? `<span title="Driven by the trigger above it in the script">${'›'.repeat(e.depth)} </span>` : '';
      html.push(`<li class="ol-row" data-key="${e.kind}:${e.i}" data-name="${esc(e.name)}"><span class="item">${depth}${where}${cond(e.cond)}${face}${warn}</span></li>`);
    }
  }
  $('obj-list').innerHTML = html.join('') || `<li class="muted">${f ? 'Nothing matches the search' : 'Nothing placed yet'}</li>`;
  if (S.olReplace) {
    const kind = S.olReplace.split(':')[0];
    $('ol-names').innerHTML = (kind === 'spawner' ? customEntries().concat(S.index.spawners) : enemyTypes()).map((it) => `<option value="${esc(it.name)}"${enemyName(it.name) ? ` label="${esc(enemyName(it.name))}"` : ''}>`).join('');
  }
  const key = S.sel ? S.sel.kind + ':' + S.sel.i : '';
  document.querySelectorAll('#obj-list li.ol-row').forEach((li) => li.classList.toggle('active', li.dataset.key === key));
}
function objListShow(on) {
  S.olist = on; S.olReplace = null;
  document.body.classList.toggle('olist', on);
  if (on && !['enemies', 'gimmicks'].includes(S.layer)) setLayer('enemies');
  S.olSig = null;
  if (on) renderObjList();
}
function olFocus(kind, i, name) {
  const layer = KIND_LAYER[kind], o0 = getObj({ kind, i });
  if (!o0 || (kind === 'gimmick' ? baseName(fullName(o0)) : o0.name) !== name) { renderObjList(); return; }   // (a row from before an edit)
  if (S.locked.has(layer)) { status('That layer is locked', true); return; }
  if ($('show-' + layer) && !$('show-' + layer).checked) $('show-' + layer).checked = true;   // (a hidden object cannot be selected)
  S.sel = { kind, i };
  if (S.tool !== 'select') setTool('select');
  showProps();   // (first: opening the inspector narrows the map)
  if (kind === 'gimmick') renderScript();
  const o = getObj(S.sel), pos = posOf(o, kind);
  if (kind !== 'gimmick' || o.x || o.y) { S.ox = pos.x - view.width / S.zoom / 2; S.oy = pos.y - view.height / S.zoom / 2; }
  draw();
}
function olReplace(key, to, both = false) {   // (both: on Normal and Hard, L8)
  const [kind, from] = [key.slice(0, key.indexOf(':')), key.slice(key.indexOf(':') + 1)];
  if (S.locked.has(KIND_LAYER[kind])) { status('That layer is locked', true); return false; }
  const it = (kind === 'spawner' ? customEntries().concat(S.index.spawners) : enemyTypes()).find((x) => x.name === to);
  if (!it) { status(`"${to}" is not a known ${kind === 'spawner' ? 'spawner' : 'enemy'} type`, true); return false; }
  const lists = both ? PLACE_MODES.map((m) => (S.project[m] || {})[LISTS[kind]] || []) : [listOf(kind)];
  const hit = [].concat(...lists.map((l) => l.filter((o) => o.name === from)));
  if (!hit.length || to === from) return true;
  snapshot();
  for (const o of hit) {
    o.name = to;
    // An enemy's flags and parameters mean something else for another type: it takes the new type's usual ones.
    // A spawner keeps its totals (bytes 0-1); floor snapping and the spawned enemies' flags come from the new type.
    if (kind === 'enemy') { o.flags = usualFlags(it); o.params = it.template.params; }
    else {
      const sp = it.custom ? S.index.spawners.find((x) => x.name === it.custom.base) : it, st = sp && sp.template;
      if (st) o.params = (o.params || '').slice(0, 4).padEnd(4, '0') + st.params.slice(4);   // (none for the base: kept)
    }
  }
  status(`Changed ${hit.length} ${from} to ${to}` + (both ? ' on Normal and Hard' : '') + (kind === 'enemy' ? ' (with its usual behaviour flags)' : ' (with its usual floor snapping and enemy flags)'));
  showProps(); draw(); updateCounts();
  if (S.compare) renderDiff();
  return true;
}
function usualFlags(it) {   // the flags value most shipped placements of this enemy use
  const v = Object.entries(it.flag_variants || {}).sort((a, b) => b[1].count - a[1].count)[0];
  return v ? +v[0] >>> 0 : it.template.flags || 0;
}
function olDelete(key) {
  const [kind, name] = [key.slice(0, key.indexOf(':')), key.slice(key.indexOf(':') + 1)];
  if (S.locked.has(KIND_LAYER[kind])) { status('That layer is locked', true); return; }
  const list = listOf(kind), rm = new Set();
  list.forEach((o, i) => {
    if ((kind === 'gimmick' ? baseName(fullName(o)) : o.name) !== name) return;
    const [a, b] = kind === 'gimmick' ? subtree(list, i) : [i, i + 1];   // a trigger takes what it drives along (as Delete does)
    for (let j = a; j < b; j++) rm.add(j);
  });
  const own = list.filter((o) => (kind === 'gimmick' ? baseName(fullName(o)) : o.name) === name).length, more = rm.size - own;
  if (!rm.size || !confirm(`Delete all ${own} ${name}${more ? ` and the ${more} object${more === 1 ? '' : 's'} they drive` : ''}?`)) return;
  snapshot();
  const keep = list.filter((_, i) => !rm.has(i));
  list.splice(0, list.length, ...keep);
  S.sel = null; S.linkFrom = null;
  status(`Deleted ${rm.size} object${rm.size === 1 ? '' : 's'}`);
  renderScript(); showProps(); renderObjList(); draw();
}
$('ol-toggle').addEventListener('click', () => objListShow(!S.olist));
$('cat-filter').addEventListener('input', () => { if (S.olist) renderObjList(); });
$('obj-list').addEventListener('click', (e) => {
  const li = e.target.closest('li'), act = e.target.closest('[data-act]');
  if (!li || !S.project) return;
  const key = li.dataset.group;
  if (act && act.dataset.act === 'replace') {
    S.olReplace = S.olReplace === key ? null : key; S.olReplaceText = ''; renderObjList();
    if ($('ol-to')) $('ol-to').focus();
    return;
  }
  if (act && act.dataset.act === 'replace-cancel') { S.olReplace = null; renderObjList(); return; }
  if (act && act.dataset.act === 'replace-go') { if (olReplace(key, $('ol-to').value.trim(), !!($('ol-both') && $('ol-both').checked))) { S.olReplace = null; renderObjList(); } return; }
  if (act && act.dataset.act === 'delete') { olDelete(key); return; }
  if (li.classList.contains('ol-group')) {
    const isOpen = li.querySelector('.item').textContent.startsWith('▾');
    if (isOpen) { S.olOpen.delete(key); S.olClosed.add(key); } else { S.olClosed.delete(key); S.olOpen.add(key); }
    renderObjList();
    return;
  }
  if (li.classList.contains('ol-row')) { const [kind, i] = li.dataset.key.split(':'); olFocus(kind, +i, li.dataset.name); }
});
$('obj-list').addEventListener('input', (e) => { if (e.target.id === 'ol-to') S.olReplaceText = e.target.value; });
$('obj-list').addEventListener('change', (e) => { if (e.target.id === 'ol-both') S.olBoth = e.target.checked; });   // (kept while the list redraws)
$('obj-list').addEventListener('keydown', (e) => {
  if (e.target.id !== 'ol-to') return;
  if (e.key === 'Enter') { e.preventDefault(); e.target.closest('li').querySelector('[data-act="replace-go"]').click(); }
  if (e.key === 'Escape') { S.olReplace = null; renderObjList(); }
});


// ================================================================ quality of life
// ---- moving-floor routes on the map: drag a stop, drag a "+" to add one, Alt-click a stop to remove it (Shift: 8 px)
const ROUTE_GIMMICKS = new Set(['moveFloor', 'moveFloor2']);
function routeOf() {   // the selected moving floor and its route
  const o = S.sel && !multiOn() && S.sel.kind === 'gimmick' && getObj(S.sel);
  if (!o || !ROUTE_GIMMICKS.has(baseName(fullName(o))) || !kindEditable('gimmick')) return null;
  return { o, path: moveFloorPath(o) };
}
function routeHandles() {   // [{x, y, k: the word of its x, add: a "+" that puts a new stop at k}] in level px
  const r = routeOf();
  if (!r || r.path.pts.length < 2) return [];
  const pts = r.path.pts, out = pts.map(([x, y], n) => ({ x, y, k: 5 + 2 * n }));
  const seq = r.path.loop ? [...pts, pts[0]] : pts;
  for (let n = 1; n < seq.length; n++) out.push({ x: (seq[n - 1][0] + seq[n][0]) / 2, y: (seq[n - 1][1] + seq[n][1]) / 2, k: 5 + 2 * n, add: true });
  return out;
}
function routeHandleAt(pt) {
  const r = 7 / S.zoom, hs = routeHandles(), near = (h) => Math.abs(pt.x - h.x) <= r && Math.abs(pt.y - h.y) <= r;
  return hs.find((h) => !h.add && near(h)) || hs.find((h) => h.add && near(h)) || null;
}
function setRouteWords(o, fn) {
  const w = hexWords(o.params || '');
  while (w.length < 5) w.push(0);
  fn(w);
  o.params = wordsHex(w.map((v) => v >>> 0));
}
function routeMouseDown(h, e) {
  const r = routeOf(), o = r.o;
  if (h.add) {
    snapshot();
    setRouteWords(o, (w) => w.splice(h.k, 0, Math.round(h.x) | 0, Math.round(h.y) | 0));
    drag = { route: true, ref: o, k: h.k, snapped: true };
    status('Added a stop: drag it where the platform should go (Alt-click a stop removes it)');
  } else if (e.altKey) {
    if (r.path.pts.length <= 2) { status('A moving floor needs two stops at least: remove the rest in the inspector to make it a still ledge', true); return; }
    snapshot();
    setRouteWords(o, (w) => w.splice(h.k, 2));
    showProps(); status('Removed the stop');
  } else drag = { route: true, ref: o, k: h.k, snapped: false };
  draw();
}
function drawRouteHandles(ctx, z) {
  const hs = routeHandles();
  if (!hs.length) return;
  ctx.save(); ctx.lineWidth = 1.5 / z;
  for (const h of hs) {
    if (h.add) {
      const s = 4.5 / z;
      ctx.fillStyle = 'rgba(16,24,32,.9)'; ctx.strokeStyle = '#bfefff';
      ctx.beginPath(); ctx.arc(h.x, h.y, s, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(h.x - s * 0.55, h.y); ctx.lineTo(h.x + s * 0.55, h.y); ctx.moveTo(h.x, h.y - s * 0.55); ctx.lineTo(h.x, h.y + s * 0.55); ctx.stroke();
    } else {
      const s = 5 / z;
      ctx.fillStyle = '#ffd166'; ctx.strokeStyle = '#000';
      ctx.fillRect(h.x - s, h.y - s, 2 * s, 2 * s); ctx.strokeRect(h.x - s, h.y - s, 2 * s, 2 * s);
    }
  }
  ctx.restore();
}

// ---- feet on the floor: walking enemies, chests and push boxes land on the floor under the cursor (Alt: as clicked)
const FLOOR_GIMMICKS = new Set(['treasureBox', 'PushBox']);
// The floor codes of the level check (STANDABLE): solid, the ledges, the platforms, the half blocks and the floor slopes.
function isFloorColl(c) { return STANDABLE(c); }
function floorTopAt(px, py) {   // where feet go on the floor at or under (px, py), at most 48 cells down; null if none
  // (1 px above the floor's top row, as most of the game's own walkers, chests and all its push boxes stand, and as
  // Test here's floorBelow puts players)
  const p = S.project, cx = Math.floor(px / CELL);
  if (!p || cx < 0 || cx >= p.width) return null;
  let cy = Math.max(0, Math.min(p.height - 1, Math.floor(py / CELL)));
  const at = (y) => isFloorColl(shapeCheckCode(p, p.hit[y * p.width + cx], y * p.width + cx));
  const feet = (y) => Math.max(0, y * CELL + floorDrop(shapeCheckCode(p, p.hit[y * p.width + cx], y * p.width + cx)) - 1);   // (a bottom-half floor: 8 px lower)
  if (at(cy)) {   // inside a floor: stand on its top (not more than 8 cells up: a solid column is no floor)
    for (let up = 0; up < 8 && cy > 0 && at(cy - 1); up++) cy--;
    return cy === 0 || at(cy - 1) ? null : feet(cy);   // (a solid run up to the top edge is the level's border)
  }
  for (let y = cy + 1; y < Math.min(p.height, cy + 49); y++) if (at(y)) return feet(y);
  return null;
}
function snapsToFloor(kind, name) {
  if (kind === 'enemy') { const m = enemySprite(name); return !!(m && m.ground); }   // (flyers and hangers stay put)
  return kind === 'gimmick' && FLOOR_GIMMICKS.has(baseName(name));
}
function snapY(kind, name, x, y, free) {
  if (free || !snapsToFloor(kind, name)) return y;
  const f = floorTopAt(x, y);
  return f === null ? y : f;
}

// ---- placement preview: the picked type follows the cursor, standing where it will land, before you click
function drawPlacementPreview(ctx, z) {
  if (!hover || drag || !S.pick || !S.project || !['enemy', 'gimmick'].includes(S.tool)) return;
  const kind = S.pick.kind, p = S.project, t = S.pick.template || {};
  if (!kindVisible(kind)) return;
  const x = Math.max(0, Math.min(p.width * CELL - 1, Math.round(hover.x))), y0 = Math.max(0, Math.min(p.height * CELL - 1, Math.round(hover.y)));
  ctx.save(); ctx.globalAlpha = 0.55;
  if (kind === 'spawner') {
    const w = t.x2 - t.x1, h = Math.max(4, Y(t.y2) - Y(t.y1));
    // (where placing puts it: pulled inside the level as a whole)
    const sx = Math.max(0, Math.min(x, p.width * CELL - 1 - w)), sy = Math.max(0, Math.min(y0, p.height * CELL - 1 - (Y(t.y2) - Y(t.y1))));
    ctx.fillStyle = KIND_COLOR.spawner + '44'; ctx.strokeStyle = KIND_COLOR.spawner; ctx.lineWidth = 1.5 / z;
    ctx.fillRect(sx, sy, w, h); ctx.strokeRect(sx, sy, w, h);
    ctx.restore();
    return;
  }
  const y = snapY(kind, S.pick.name, x, y0, S.altDown);
  if (kind === 'enemy') {
    const b = iconBox({ kind: 'enemy', i: -1, x, y, label: S.pick.name, facing: t.x & 1 });
    if (b.spr) {
      ctx.save(); ctx.translate(b.flip ? b.x + b.w : b.x, b.y); if (b.flip) ctx.scale(-1, 1);
      ctx.drawImage(b.spr.im, 0, 0, b.spr.w, b.spr.h, 0, 0, b.spr.w, b.spr.h); ctx.restore();
    } else if (b.im) ctx.drawImage(b.im, b.x, b.y, b.w, b.h);
  } else {
    const m = gimmickSprite(S.pick.name, t.params);
    if (m) ctx.drawImage(m.im, 0, 0, m.w, m.h, x - m.origin[0], y - m.origin[1], m.w, m.h);
    else { ctx.strokeStyle = '#fff'; ctx.lineWidth = 1.5 / z; ctx.strokeRect(x - 12, y - 12, 24, 24); }
  }
  if (y !== y0) {   // where it will land
    ctx.globalAlpha = 0.9; ctx.strokeStyle = '#ffd166'; ctx.lineWidth = 1.5 / z; ctx.setLineDash([3 / z, 3 / z]);
    ctx.beginPath(); ctx.moveTo(x, y0); ctx.lineTo(x, y); ctx.stroke(); ctx.setLineDash([]);
  }
  ctx.restore();
}

// ---- several objects at once: Shift-click adds or removes one, Shift-drag adds a box; drag one to move them all
S.multi = [];
function multiOn() { return S.multi.length > 1; }
function multiHas(e) { return S.multi.length > 1 && S.multi.some((s) => s.kind === e.kind && s.i === e.i); }
function multiOk(e) { return !(e.kind === 'gimmick' && isStageWide(place().gimmicks[e.i])); }   // (stage-wide ones stay alone)
function multiLive() { return S.multi.filter((s) => kindEditable(s.kind) && getObj(s)); }   // (what can still be edited)
function multiTrim() {   // a lock or a hidden layer takes its objects out of the selection
  if (!S.multi.length) return;
  S.multi = multiLive();
  if (S.multi.length < 2) { S.sel = S.multi[0] ? { ...S.multi[0] } : null; S.multi = []; }
  showProps();
}
function toggleMulti(h) {
  if (!multiOk(h)) { status('Stage-wide gimmicks work on the whole stage: they are selected on their own', true); return; }
  if (!S.multi.length && S.sel && multiOk(S.sel)) S.multi = [{ kind: S.sel.kind, i: S.sel.i }];
  const k = S.multi.findIndex((s) => s.kind === h.kind && s.i === h.i);
  if (k >= 0) S.multi.splice(k, 1); else S.multi.push({ kind: h.kind, i: h.i });
  S.sel = S.multi.length ? { ...S.multi[S.multi.length - 1] } : null;
  if (S.multi.length < 2) S.multi = [];
  showProps(); draw();
}
function boxSelect(b) {
  const x0 = Math.min(b.x0, b.x1), x1 = Math.max(b.x0, b.x1), y0 = Math.min(b.y0, b.y1), y1 = Math.max(b.y0, b.y1);
  return entities().filter((e) => kindEditable(e.kind) && !e.tray && multiOk(e)).filter((e) => {
    const r = iconBox(e);
    return r.x < x1 && r.x + r.w > x0 && r.y < y1 && r.y + r.h > y0;
  });
}
function finishBox(b) {
  const hits = boxSelect(b).map((e) => ({ kind: e.kind, i: e.i }));
  const all = S.multi.length ? S.multi.slice() : S.sel && getObj(S.sel) && multiOk(S.sel) ? [{ ...S.sel }] : [];
  for (const h of hits) if (!all.some((s) => s.kind === h.kind && s.i === h.i)) all.push(h);
  if (all.length > 1) { S.multi = all; S.sel = { ...all[all.length - 1] }; } else { S.multi = []; S.sel = all[0] || null; }
  showProps(); draw();
  if (S.multi.length) status(`${S.multi.length} selected: drag one to move them all; Del deletes, Ctrl+D duplicates`);
}
function drawBoxSelect(ctx, z) {
  if (!drag || !drag.box) return;
  const b = drag.box, x = Math.min(b.x0, b.x1), y = Math.min(b.y0, b.y1), w = Math.abs(b.x1 - b.x0), h = Math.abs(b.y1 - b.y0);
  ctx.save(); ctx.strokeStyle = '#ffd166'; ctx.fillStyle = 'rgba(255,209,102,.08)'; ctx.lineWidth = 1 / z; ctx.setLineDash([4 / z, 3 / z]);
  ctx.fillRect(x, y, w, h); ctx.strokeRect(x, y, w, h);
  ctx.restore();
}
function posXY(s) { const q = posOf(getObj(s), s.kind); return { x: q.x, y: q.y }; }
function deleteMulti() {
  const sel = multiLive().filter((s) => s.kind !== 'player');
  if (!sel.length) { status('Player starts are moved, not deleted', true); return; }
  snapshot();
  const pl = place(), merged = [];
  const ranges = sel.filter((s) => s.kind === 'gimmick').map((s) => subtree(pl.gimmicks, s.i)).sort((a, b) => a[0] - b[0]);
  for (const r of ranges) { const last = merged[merged.length - 1]; if (last && r[0] < last[1]) last[1] = Math.max(last[1], r[1]); else merged.push(r.slice()); }
  for (const [a, b] of merged.reverse()) pl.gimmicks.splice(a, b - a);   // (a trigger takes what it drives, as alone)
  for (const kind of ['enemy', 'spawner']) for (const i of sel.filter((s) => s.kind === kind).map((s) => s.i).sort((a, b) => b - a)) listOf(kind).splice(i, 1);
  S.multi = []; S.sel = null; S.linkFrom = null;
  renderScript(); showProps(); draw();
  status(`Deleted ${sel.length} objects`);
}
function duplicateMulti() {
  const sel = multiLive().filter((s) => s.kind !== 'player');
  if (!sel.length) return;
  const G = place().gimmicks, gsel = new Set(sel.filter((s) => s.kind === 'gimmick').map((s) => s.i));
  // Gimmicks go as blocks: a selected trigger with the selected gimmicks it drives stays linked in the copy (a driven
  // one is kept under it only when everything between them is copied too).
  const blocks = [], inBlock = new Set();
  for (const i of [...gsel].sort((a, b) => a - b)) {
    if (inBlock.has(i)) continue;
    const end = subtree(G, i)[1], d0 = depthOf(G[i].name), block = [{ o: G[i], d: 0 }];
    inBlock.add(i);
    for (let j = i + 1; j < end; j++) {
      if (gsel.has(j) && inBlock.has(parentIndex(G, j))) { block.push({ o: G[j], d: depthOf(G[j].name) - d0 }); inBlock.add(j); }
    }
    blocks.push(block);
  }
  const others = sel.filter((s) => s.kind !== 'gimmick').map((s) => ({ kind: s.kind, o: getObj(s) }));
  snapshot();
  const out = others.map(({ kind, o }) => ({ kind, i: duplicateOne(kind, o) }));
  for (const block of blocks) {
    for (const { o, d } of block) {
      const i = duplicateOne('gimmick', o);   // (32 px to the right, at the end of the list)
      if (d) setDepth(G[i], d);
      out.push({ kind: 'gimmick', i });
    }
  }
  S.multi = out.length > 1 ? out : []; S.sel = { ...out[out.length - 1] };
  renderScript(); showProps(); draw();
  if (blocks.some((b) => b.length > 1)) status('Duplicated: the links between the copied gimmicks are kept');
}
function showMultiProps() {
  inspectorOpen(true);
  $('props').classList.add('multi');
  const by = {}, word = { enemy: 'enemies', gimmick: 'gimmicks', spawner: 'spawner areas', player: 'player starts' };
  for (const s of S.multi) by[s.kind] = (by[s.kind] || 0) + 1;
  $('props-kind').innerHTML = `${S.multi.length} objects<span class="id">${esc(Object.entries(by).map(([k, n]) => `${n} ${word[k]}`).join(', '))}</span>`;
  $('props-icon').innerHTML = '';
  // (spawners take only Always: the game spawns nothing from one set to co-op or solo, see showProps)
  const face = S.multi.some((s) => s.kind === 'enemy' || s.kind === 'player'), cond = S.multi.some((s) => s.kind !== 'player');
  $('p-multi').innerHTML = '<div class="fields">' +
    (face ? '<label class="fl">Facing</label><div class="seg"><button type="button" data-mface="0">◀ Left</button><button type="button" data-mface="1">Right ▶</button></div>' : '') +
    (cond ? '<label class="fl">Spawns</label><div class="seg"><button type="button" data-mcond="0">Always</button>' +
      (S.multi.some((s) => s.kind === 'enemy' || s.kind === 'gimmick') ? '<button type="button" data-mcond="1">Co-op</button><button type="button" data-mcond="2">Solo</button>' : '') + '</div>' : '') +
    '</div><p class="muted small">Drag any of them to move them all; arrows nudge, Ctrl+D duplicates, Del deletes. ' +
    'Shift-click adds or removes one, Shift-drag adds a box; Esc deselects.</p>';
  $('sel-info').textContent = `${S.multi.length} objects selected`;
}
$('p-multi').addEventListener('click', (e) => {
  const b = e.target.closest('button');
  if (!b || !multiOn()) return;
  const sel = multiLive().map((s) => ({ ...s }));
  snapshot(); S.multi = sel;
  for (const s of sel) {
    const o = getObj(s);
    if (b.dataset.mface !== undefined) {
      if (s.kind === 'player') o[0] = (o[0] & ~1) | +b.dataset.mface; else if (s.kind === 'enemy') o.x = (o.x & ~1) | +b.dataset.mface;
    } else if (b.dataset.mcond !== undefined) {
      const bits = COND_BITS[+b.dataset.mcond];
      if (s.kind === 'spawner') { if (!bits) { o.y1 = yGate(o.y1, 0); o.y2 = yGate(o.y2, 0); } } else if (s.kind === 'gimmick') o.flags = bits;
      else if (s.kind === 'enemy') o.y = yGate(o.y, bits);
    }
  }
  showProps(); draw();
  const sp = b.dataset.mcond !== undefined && +b.dataset.mcond && sel.some((s) => s.kind === 'spawner');
  status(b.dataset.mface !== undefined ? 'Facing set for the selection'
         : 'Spawning set for the selection' + (sp ? ' (not for spawner areas: the game spawns nothing from one set to co-op or solo)' : ''));
});

// ---- drafts: an unsaved level is kept in this browser every minute (one per level) and offered back after a crash
const DRAFT_PREFIX = 'hod-draft:';
function draftKey(p) { return DRAFT_PREFIX + (p.id || p.name); }
function draftKeys() {
  const out = [];
  try { for (let k = 0; k < localStorage.length; k++) { const n = localStorage.key(k); if (n && (n.startsWith(DRAFT_PREFIX) || n === 'hod-draft')) out.push(n); } }
  catch (e) { /* storage blocked */ }
  return out;
}
function draftRead(key) { try { const d = JSON.parse(localStorageGet(key) || 'null'); return d && d.project ? Object.assign(d, { key }) : null; } catch (e) { return null; } }
// A level too large for that (the browser keeps 5 million characters, about 380,000 cells), or one it has no room left for,
// is kept by the editor's own server as a file (hodlib/drafts.py). S.serverDrafts: what the server has, key -> {key, name, id, time}.
S.serverDrafts = new Map(); S.draftJob = null; S.draftSent = null; S.draftMoving = null;
async function draftTick(closing = false) {   // true: the changes are kept
  if (!S.project) return false;
  const key = draftKey(S.project);
  if (!S.dirty) { if (S.draftOf === key) { draftDrop(key); S.draftOf = null; } return false; }
  if (S.draftOffer && S.draftOffer.key === key) return false;   // (it could not be moved aside: it waits for an answer, as it is)
  if (S.project.width * S.project.height * 13 <= 6e6) {
    try {
      localStorage.setItem(key, JSON.stringify({ v: 1, name: S.savedAs || S.project.name, id: S.project.id, time: Date.now(), project: serializeProject(true) }));
      S.draftOf = key;
      draftDropServer(key);   // (an older one, from when there was no room)
      return true;
    } catch (e) { /* storage full or blocked: the server's turn */ }
  }
  return closing || S.draftJob ? false : draftToServer(key);   // (a closing page can't send that much: the last minute's is what there is)
}
function draftTime() { return (S.draftClock = Math.max(Date.now(), (S.draftClock || 0) + 1)); }   // (never the same twice: the server tells old from new)
// The level's cells as an undo step's blocks (they are shared with the steps and never written again), taken in pieces of
// a few ms between which the page goes on. An edit meanwhile starts it over, so no half of one gets in; when edits never
// leave it the time, it is taken in one go. null: stopped.
const DRAFT_PART_MS = 8, DRAFT_TRIES = 20;
async function draftTake(job, pause) {
  const p = S.project, busy = () => !!drag && !drag.pan;
  for (let tries = 1; ; tries++) {
    const whole = tries > DRAFT_TRIES;
    if (!whole && busy()) { await new Promise((r) => setTimeout(r, 300)); if (job.stop.signal.aborted || S.project !== p) return null; continue; }
    const last = S.histLast, fits = last && last.w === p.width && last.h === p.height, edits = S.edits, s = { w: p.width, h: p.height, rows: new Map() };
    const blocks = histCount(s.w, s.h);
    let t = performance.now(), moved = false;
    const go = async (n, size, part) => {
      for (let i = 0; i < n && !moved; i += size) {
        part(i, Math.min(n, i + size));
        if (whole || performance.now() - t < DRAFT_PART_MS) continue;
        await pause(); t = performance.now();
        moved = job.stop.signal.aborted || S.project !== p || S.edits !== edits || busy();
      }
    };
    for (const k of HIST_LAYERS) {
      const was = fits ? last[k] : null;
      let out = was ? null : new Array(blocks);
      await go(blocks, 64, (a, b) => { out = histPart(p[k], s.w, s.h, was, out, a, b); });
      s[k] = out || was;
    }
    await go(s.w * s.h, 65536, (a, b) => shapeRowsFrom(p, s.rows, a, b));
    if (job.stop.signal.aborted || S.project !== p) return null;
    if (moved) { await new Promise((r) => setTimeout(r, 300)); if (job.stop.signal.aborted || S.project !== p) return null; continue; }
    if (S.histLast === last) S.histLast = Object.assign({}, last, { w: s.w, h: s.h, fg: s.fg, bg: s.bg, hit: s.hit });   // (the next undo step shares them)
    s.project = JSON.stringify(serializeProject(true, s.rows));   // (no pause since the last look: it fits the cells)
    s.name = S.savedAs || p.name; s.id = p.id; s.time = draftTime();
    return s;
  }
}
// Sends the level as it is now, in small steps between which the page goes on.
async function draftToServer(key) {
  const job = S.draftJob = { key, stop: new AbortController() };
  S.draftOf = key;
  const run = async () => {
    if (!S.project || draftKey(S.project) !== key) return false;   // (another level was opened meanwhile)
    const channel = new MessageChannel(), message = () => new Promise((r) => { channel.port1.onmessage = r; channel.port2.postMessage(0); });
    // (drawing and input go first; neither is slowed in a hidden tab, as a timer is)
    const pause = window.scheduler && scheduler.postTask ? () => scheduler.postTask(() => {}, { priority: 'background' }) : message;
    try { return await send(pause); } finally { channel.port1.close(); }
  };
  const send = async (pause) => {
    const s = await draftTake(job, pause), was = S.draftSent;
    if (!s) return false;
    const project = s.project;
    if (was && was.key === key && was.project === project && HIST_LAYERS.every((k) => was[k] === s[k])) return true;   // (kept already)
    const head = { key, name: s.name, id: s.id, time: s.time };
    const enc = new TextEncoder(), text = enc.encode(project), parts = [Uint32Array.of(s.w, s.h, text.length), text];
    for (const k of HIST_LAYERS) {   // per layer: [is a list, value] for each block, then the lists
      parts.push(Uint32Array.from({ length: s[k].length * 2 }, (_, i) => { const b = s[k][i >> 1], one = typeof b === 'number'; return i & 1 ? (one ? b : 0) : one ? 0 : 1; }));
      await pause();
      const lists = s[k].filter((b) => typeof b !== 'number');
      for (let i = 0; i < lists.length; i += 256) { parts.push(new Blob(lists.slice(i, i + 256))); await pause(); }   // (1 MB)
    }
    if (job.stop.signal.aborted) return false;
    const h = enc.encode(JSON.stringify(head));
    const r = await api('/api/draft', { method: 'POST', body: new Blob([Uint32Array.of(h.length), h, ...parts]), signal: job.stop.signal });
    if (!r.kept || job.stop.signal.aborted) return false;
    S.serverDrafts.set(key, head);
    S.draftSent = { key, project, fg: s.fg, bg: s.bg, hit: s.hit };
    localStorageRemove(key);   // (an older one, from when the level was smaller)
    S.draftWarned = false;
    return true;
  };
  job.done = (async () => {
    try { await S.draftMoving; return await run(); }
    catch (e) {
      if (!job.stop.signal.aborted && !S.draftWarned) {   // (said once, until it works again)
        S.draftWarned = true;
        status(`Unsaved changes to this level can't be kept for a crash right now (${e.message}): save it often`, true);
      }
      return false;
    } finally { if (S.draftJob === job) S.draftJob = null; }
  })();
  return job.done;
}
async function draftFetch(d) {   // a draft the server keeps, as the level openProject takes
  await S.draftMoving;
  const r = await fetch('/api/draft?key=' + encodeURIComponent(d.key), { cache: 'no-store' });
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || 'HTTP ' + r.status);
  const buf = await r.arrayBuffer(), u32 = (at, n) => new Uint32Array(buf.slice(at, at + n * 4));
  const [w, h, len] = u32(0, 3), project = JSON.parse(new TextDecoder().decode(new Uint8Array(buf, 12, len)));
  let at = 12 + len;
  for (const k of HIST_LAYERS) {
    const across = Math.ceil(w / CHUNK), n = across * Math.ceil(h / CHUNK), index = u32(at, n * 2), arr = project[k] = new Uint32Array(w * h);
    at += n * 8;
    for (let i = 0; i < n; i++) {
      if (!index[i * 2]) { histWrite(arr, w, h, index[i * 2 + 1], i); continue; }
      const cells = Math.min(CHUNK, w - (i % across) * CHUNK) * Math.min(CHUNK, h - Math.floor(i / across) * CHUNK);
      histWrite(arr, w, h, u32(at, cells), i); at += cells * 4;
    }
  }
  if (at !== buf.byteLength || project.width !== w || project.height !== h) throw new Error('the kept file is damaged');
  return project;
}
async function draftList() {
  try { S.serverDrafts = new Map((await api('/api/drafts')).drafts.map((d) => [d.key, d])); } catch (e) { /* none to offer */ }
}
function draftDropServer(k) {
  const job = S.draftJob && S.draftJob.key === k;
  if (job) S.draftJob.stop.abort();
  if (S.draftSent && S.draftSent.key === k) S.draftSent = null;
  if (!S.serverDrafts.delete(k) && !job) return;
  const body = JSON.stringify({ key: k, time: draftTime() });   // (one still on its way is older than this: the server lets it go)
  const send = () => api('/api/draft/drop', { method: 'POST', body, keepalive: true }).catch(() => {});
  if (S.draftMoving) S.draftMoving.then(send); else send();
}
function draftDrop(k) { localStorageRemove(k); draftDropServer(k); }
function draftClear() {   // saved: this level's drafts go, also one kept under an id it had before (an offered one stays: the bar decides)
  const offered = S.draftOffer && S.draftOffer.key;
  for (const k of new Set([S.project && draftKey(S.project), S.draftOf, S.draftFrom])) {
    if (!k || k === offered) continue;
    draftDrop(k);
    // (files of this level put aside after earlier crashes: only the newest still waits for an answer)
    const aside = [...S.serverDrafts.values()].filter((d) => d.key.startsWith(k + '@') && d.key !== offered).sort((a, b) => b.time - a.time);
    for (const d of aside.slice(offered && offered.startsWith(k + '@') ? 0 : 1)) draftDrop(d.key);
  }
  S.draftOf = S.draftFrom = null;
}
// The offered draft moves to a key of its own while it waits for an answer, so this session's drafts of that level
// are kept meanwhile under the level's key (after another crash both are offered, newest first).
function draftAside(d) {
  if (/@\d+$/.test(d.key)) return d;
  const key = (d.key.startsWith(DRAFT_PREFIX) ? d.key : DRAFT_PREFIX + 'old') + '@' + d.time;
  if (d.server) {
    const from = d.key, rename = (a, b) => { const m = S.serverDrafts.get(a); S.serverDrafts.delete(a); S.serverDrafts.set(b, Object.assign({}, m, { key: b })); d.key = b; };
    rename(from, key);
    const moving = S.draftMoving = api('/api/draft/move', { method: 'POST', body: JSON.stringify({ key: from, to: key }) })
      .catch(() => { if (S.serverDrafts.has(key)) rename(key, from); }).then(() => { if (S.draftMoving === moving) S.draftMoving = null; });
    return d;
  }
  const raw = localStorageGet(d.key);
  if (raw === null) return d;
  try { localStorage.setItem(key, raw); } catch (e) { return d; }   // (no room: it stays where it is)
  localStorageRemove(d.key);
  return Object.assign(d, { key });
}
function draftOffer() {
  const all = draftKeys().map(draftRead).filter(Boolean).concat([...S.serverDrafts.values()].map((d) => Object.assign({ server: true }, d))), now = Date.now();
  for (const d of all) if (now - d.time > 14 * 864e5) draftDrop(d.key);   // two weeks old: let it go
  const fresh = all.filter((d) => now - d.time <= 14 * 864e5 && d.key !== S.draftOf).sort((a, b) => b.time - a.time);
  S.draftOffer = fresh[0] ? draftAside(fresh[0]) : null; S.draftMore = Math.max(0, fresh.length - 1);
  $('draft-bar').classList.toggle('hidden', !fresh.length);
  draftText();
}
function draftNewer(d) {   // the level was saved after these changes were kept (here, or in another tab)
  const t = (S.projectSaved || {})[d.name];
  return !!t && t > d.time;
}
function draftText() {
  const d = S.draftOffer;
  if (!d) return;
  $('draft-text').textContent = `Unsaved changes to “${d.name}” from ${new Date(d.time).toLocaleString()} were kept when the editor closed` +
    (S.draftMore ? ` (and ${S.draftMore} more after this one).` : '.') + (draftNewer(d) ? ' The level was saved after that.' : '');
}
$('draft-restore').addEventListener('click', async () => {
  const d = S.draftOffer;
  if (!d) { $('draft-bar').classList.add('hidden'); return; }
  if (draftNewer(d) && !confirm(`“${d.name}” was saved after these changes were kept. Restore the older changes anyway? ` +
                                '(Saving them then replaces the newer level.)')) return;
  if (d.server && !d.project) {
    if (d.loading) return;
    d.loading = true;
    try { status(`Reading the kept changes to “${d.name}”…`); d.project = await draftFetch(d); }
    catch (e) { status(`The kept changes to “${d.name}” can't be read: ${e.message}`, true); return; }
    finally { d.loading = false; }
    if (S.draftOffer !== d) return;   // (discarded meanwhile)
  }
  if (S.dirty && !confirmDiscard()) return;
  $('draft-bar').classList.add('hidden');
  S.draftOffer = null;
  const known = [...$('sel-project').options].some((o) => o.value === d.name);
  try {   // (D3 for a draft too: another saved file may have this level's uuid)
    const dp = d.project;
    if (dp && typeof dp.uuid === 'string' && dp.uuid && !dp._uuid_shared) {
      const r = await api('/api/uuid_shared?name=' + encodeURIComponent(d.name) + '&uuid=' + encodeURIComponent(dp.uuid) +
                          '&same=' + encodeURIComponent(JSON.stringify(Array.isArray(dp.same_level_as) ? dp.same_level_as : [])));
      if (r && Array.isArray(r.shared) && r.shared.length) dp._uuid_shared = r.shared;
    }
  } catch (e) { /* the check is skipped: the level opens as before */ }
  await openProject(d.project, known ? { name: d.name, id: d.id } : null);
  if (known) $('sel-project').value = d.name;
  S.dirty = true; $('btn-save').classList.add('dirty');
  status(`Restored the unsaved changes to “${d.name}”: save to keep them`);
  S.draftFrom = d.key === draftKey(S.project) ? null : d.key;
  if (S.draftJob) await S.draftJob.done;
  if (S.draftFrom === d.key && await draftTick() && S.draftFrom === d.key) { draftDrop(d.key); S.draftFrom = null; }   // (kept again under the level's own key; until then the old one stays)
});
$('draft-discard').addEventListener('click', () => {
  if (S.draftOffer && !confirm(`Discard the kept changes to “${S.draftOffer.name}”? They can't be brought back.`)) return;
  if (S.draftOffer) draftDrop(S.draftOffer.key);
  S.draftOffer = null;
  status('Discarded the kept changes');
  draftOffer();   // (another level's, if any)
});
setInterval(() => draftTick(), 60000);
window.addEventListener('pagehide', () => { draftTick(true).catch(() => {}); });   // (closing keeps the last minute too)

// ---- recent brushes: the last ones you painted with, one click away
S.recent = [];
function brushLabel(b) {
  if (b.prefab) return `Prefab “${b.prefab.name || 'piece'}”`;
  const size = `${b.w}×${b.h}`;
  return b.from === 'source' ? `${size} copied from ${b.source}` : b.from === 'tiles' ? `${size} tiles from ${b.source}`
    : b.from === 'pick' ? 'Picked tile' : b.from === 'prefab' ? `Saved area ${size}` : `${size} brush`;
}
function brushThumb(b) {
  const c = document.createElement('canvas'), s = Math.min(36 / (b.w * CELL), 36 / (b.h * CELL), 1);
  c.width = Math.max(1, Math.round(b.w * CELL * s)); c.height = Math.max(1, Math.round(b.h * CELL * s));
  const ctx = c.getContext('2d'), ts = b.prefab ? [b.prefab.key] : b.tilesets || S.project.tilesets, size = CELL * s;
  ctx.imageSmoothingEnabled = false;
  for (const grid of [b.useBg ? b.bg : null, b.useFg ? b.fg : null]) {
    if (grid) for (let y = 0; y < b.h; y++) for (let x = 0; x < b.w; x++) drawTile(ctx, grid[y * b.w + x], x * size, y * size, size, ts);
  }
  return c;
}
function noteRecentBrush(b) {
  if (!b || !b.w) return;
  const i = S.recent.findIndex((r) => r.brush === b);
  if (i === 0) return;
  if (i > 0) S.recent.splice(i, 1);
  S.recent.unshift({ brush: b, label: brushLabel(b) });
  if (S.recent.length > 8) S.recent.length = 8;
  renderRecent();
}
function renderRecent() {
  const box = $('recent-brushes');
  if (!box) return;
  box.innerHTML = '';
  for (const r of S.recent) {
    const c = brushThumb(r.brush);
    c.title = r.label + ' (click to paint with it again)';
    if (r.brush === S.brush) c.classList.add('active');
    c.addEventListener('click', () => { S.brush = r.brush; setTool('stamp'); $('brush-info').textContent = 'Brush: ' + r.label; status('Brush: ' + r.label); renderRecent(); });
    box.appendChild(c);
  }
  box.classList.toggle('hidden', !S.recent.length);
}

// ---- stage-wide tray: gimmicks the game keeps at 0,0 with nowhere to draw them are listed here, not piled in a corner
function isStageWide(o) { return !!o && !o.x && !o.y; }
function inTray(o) { if (!isStageWide(o)) return false; const at = gimmickPos(o); return !at.x && !at.y; }
function syncTray() {
  const box = $('tray');
  if (!box) return;
  const items = S.project && layerVisible('gimmicks') ? place().gimmicks.map((g, i) => [g, i]).filter(([g]) => inTray(g)) : [];
  const sel = S.sel && S.sel.kind === 'gimmick' ? S.sel.i : -1;
  const thumbs = items.map(([g]) => gimmickThumb(baseName(fullName(g)), g.params));
  const key = items.map(([g, i], k) => `${i}:${g.name}:${thumbs[k] ? 1 : 0}`).join(',') + '|' + sel;
  if (key === S.trayKey) return;
  S.trayKey = key;
  box.classList.toggle('hidden', !items.length);
  setTimeout(placeAreaBar, 0);   // (after the tray has its new size)
  $('tray-items').innerHTML = items.map(([g, i], k) => {
    const n = baseName(fullName(g)), st = gimmickStyle(n);
    const icon = thumbs[k] ? `<img src="${thumbs[k]}" alt="">` : `<b class="gicon" style="background:${st.color}">${esc(st.glyph)}</b>`;
    return `<button type="button" data-i="${i}" class="${i === sel ? 'active' : ''}" title="${esc(n)} #${i}: works on the whole stage (it has no place of its own). Click to edit it.">${icon}${esc(n)}</button>`;
  }).join('');
}
$('tray-items').addEventListener('click', (e) => {
  const b = e.target.closest('button[data-i]');
  if (!b) return;
  S.multi = []; S.sel = { kind: 'gimmick', i: +b.dataset.i };
  if (S.layer !== 'gimmicks') setLayer('gimmicks');
  showProps(); draw();
});

// ---- panel widths: drag the edge of a side panel (double-click: back to the default), kept in this browser
(function panelGutters() {
  const main = document.querySelector('main'), lim = { l: [200, 520, 264], r: [260, 560, 300] }, v = { l: 264, r: 300 };
  const apply = () => { main.style.setProperty('--lw', v.l + 'px'); main.style.setProperty('--rw', v.r + 'px'); };
  try {
    const s = JSON.parse(localStorageGet('hod-panels') || '{}');
    for (const k of ['l', 'r']) if (+s[k]) v[k] = Math.max(lim[k][0], Math.min(lim[k][1], Math.round(+s[k])));
  } catch (e) { /* the defaults */ }
  apply();
  for (const k of ['l', 'r']) {
    const g = $('gutter-' + k);
    g.addEventListener('mousedown', (e) => {
      e.preventDefault();
      const x0 = e.clientX, w0 = v[k];
      g.classList.add('drag');
      const move = (ev) => { v[k] = Math.max(lim[k][0], Math.min(lim[k][1], Math.round(w0 + (k === 'l' ? 1 : -1) * (ev.clientX - x0)))); apply(); resize(); };
      const up = () => { window.removeEventListener('mousemove', move); window.removeEventListener('mouseup', up); g.classList.remove('drag'); localStorageSet('hod-panels', JSON.stringify(v)); };
      window.addEventListener('mousemove', move); window.addEventListener('mouseup', up);
    });
    g.addEventListener('dblclick', () => { v[k] = lim[k][2]; apply(); resize(); localStorageSet('hod-panels', JSON.stringify(v)); });
  }
})();

// ---- Shift+F: zoom to what is selected (several objects, one, an area or a placed prefab); F still fits the level
function frameSelection() {
  const p = S.project;
  if (!p) return;
  let b = null;
  const add = (x0, y0, x1, y1) => { b = b ? [Math.min(b[0], x0), Math.min(b[1], y0), Math.max(b[2], x1), Math.max(b[3], y1)] : [x0, y0, x1, y1]; };
  const ents = entities();
  const boxOf = (s) => {
    const e = ents.find((x) => x.kind === s.kind && x.i === s.i);
    if (!e || e.tray) return;
    const r = iconBox(e);
    add(r.x, r.y, r.x + r.w, r.y + r.h);
    if (e.kind === 'spawner') add(e.x, e.y, e.x2, e.y2);
    const o = getObj(s);
    if (s.kind === 'gimmick' && ROUTE_GIMMICKS.has(baseName(fullName(o)))) for (const [x, y] of moveFloorPath(o).pts) add(x - 24, y - 8, x + 24, y + 24);
  };
  if (multiOn()) S.multi.forEach(boxOf); else if (S.sel) boxOf(S.sel);
  if (!b && S.area) add(Math.min(S.area.x0, S.area.x1) * CELL, Math.min(S.area.y0, S.area.y1) * CELL, (Math.max(S.area.x0, S.area.x1) + 1) * CELL, (Math.max(S.area.y0, S.area.y1) + 1) * CELL);
  if (!b && S.tpSel) { const i = (p.prefabs || []).find((x) => x.id === S.tpSel); if (i) add(i.x * CELL, i.y * CELL, (i.x + i.w) * CELL, (i.y + i.h) * CELL); }
  if (!b) { fit(); status('Nothing is selected: showing the whole level'); return; }
  const w = Math.max(96, b[2] - b[0]), h = Math.max(96, b[3] - b[1]);
  setZoom(Math.min(4, view.width / (w * 1.5), view.height / (h * 1.5)), false);
  S.ox = (b[0] + b[2]) / 2 - view.width / S.zoom / 2; S.oy = (b[1] + b[3]) / 2 - view.height / S.zoom / 2;
  draw();
}

window.addEventListener('beforeunload', (e) => { if (S.dirty || T.dirty) { e.preventDefault(); e.returnValue = ''; } });

renderCollisionList();
init().then(() => { setLayer(S.layer); resize(); fit(); refreshPrefabs().catch(() => {}); }).catch((e) => status('Startup failed: ' + e.message, true));
