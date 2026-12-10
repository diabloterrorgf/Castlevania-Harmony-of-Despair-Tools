// Boss AI areas (Enemies > "Boss AI areas" in the Layers list): the spots and areas the AI of Menace, Gergoth, Brauner
// and Dracula decides with, drawn where the game will have them for each one placed in the level (user 2026-12-08).
//
// Every number here is the HoD proxy's (tools/hodproxy/hodproxy.cpp, "Boss copies: their stock fight room's fixed x / y
// values made relative to the copy's own room"): the stock room of each RoomTable (g_rt_last, g_rt_fafni, g_rt_brau,
// g_rt_dra2/3), the stock value, axis and anchor of each RoomWord (kLastW, kFafniW, kBrauW) and the labelled shapes of the
// AI view (kLastAi, kFafniAi, kBrauAi, dra_ai_view), which the Hitbox overlay draws in game from hod.ai_view (spec
// v0.63-0.64). The mapping is RoomScope's (constructor and map()):
//   - room: copy_room / stage_room_rect: the run of cells with the room byte of the cell at the boss's position, along
//     its row (x) and its column (y); tried at y, y + 32, y - 32. Brauner keeps the room he is first found in
//     (copy_home): in the editor, the room at his placed point.
//   - x anchors xl..xr = the room's x extent; for Gergoth (a span table, sl/sr set) his free floor span when
//     stage_x_span finds one: the rows 8, 24, 40 and 56 px above his feet, between the nearest walls (collision byte
//     bit 0x02 below 0x40) or room ends, the tightest wins, at least 64 px; stock anchors then the stock span 3088-3536.
//   - a value v: x 'L' xl + (v - kl), 'R' xr - (kr - v), 'C' centre + (v - stock centre); y 'T' / 'B' / 'C' the same
//     from the room's top / bottom / centre.
//   - a shape coordinate: w >= 0 the table word w (its own axis and anchor), w == -2 the room edge (left / top for the
//     first point, right / bottom for the second), w == -1 the stock value v mapped by the spec's anchors (ax, ay).
// Only Enemy Maker copies are mapped (the proxy's copies' wrappers); a stock boss, or a copy found in no room, keeps
// its stock values: drawn at its own stage's coordinates and labelled so.
// What the editor can't know: where a boss stands once the fight runs (it uses his placed point; a Menace or Gergoth
// copy that falls to a floor in the same room gives the same room), and Gergoth's ATTACK window, which in game follows
// his body x for the calls that can start an attack (RoomScope `decide`): drawn here where his walks read it.
const BOSS_AI = {
  // Menace: stage00_02 room 16 (x 560-3152, y 656-1984); words from the left edge and the bottom (his floor)
  last: {
    who: 'Menace', room: [560, 656, 3152, 1984], ax: 'L', ay: 'B',
    words: [[1050, 'x', 'L'], [2350, 'x', 'L'], [2650, 'x', 'L'], [1875, 'x', 'L'], [1170, 'x', 'L'], [1050, 'x', 'L'],
      [1020, 'x', 'L'], [1360, 'y', 'B'], [2410, 'x', 'L'], [430, 'y', 'B'], [1540, 'x', 'L'], [415, 'y', 'B'],
      [570, 'x', 'L'], [1800, 'y', 'B'], [2930, 'x', 'L'], [1987, 'y', 'B'], [1937, 'y', 'B']],
    shapes: [['FLOOR', 'rect', [12, 13, 14, -1], [0, 0, 0, 2000]], ['LEDGE', 'rect', [-1, -1, -1, -1], [550, 1250, 900, 1800]],
      ['UP-R', 'rect', [-1, -1, -1, -1], [2189, 270, 2625, 450]], ['UP-L', 'rect', [-1, -1, -1, -1], [1460, 270, 1615, 450]],
      ['CLAMP', 'rect', [0, -2, 2, -2]], ['LEDGE PT', 'point', [5, 7, 5, 7]],
      ['UP-R PT', 'point', [8, 9, 8, 9]], ['UP-L PT', 'point', [10, 11, 10, 11]]],
  },
  // Gergoth: stage00_00 room 4 (x 3056-3568, y 64-400), floor span 3088-3536; anchors from the centre
  fafni: {
    who: 'Gergoth', room: [3056, 64, 3568, 400], span: [3088, 3536], ax: 'C', ay: 'C',
    words: [[3280, 'x', 'C'], [3360, 'x', 'C'], [3320, 'x', 'C'], [3100, 'x', 'L'], [3530, 'x', 'R'], [3320, 'x', 'C']],
    shapes: [['ATTACK', 'rect', [0, -2, 1, -2]], ['FALL', 'line', [2, -2, 2, -2]],
      ['WALL L', 'line', [3, -2, 3, -2]], ['WALL R', 'line', [4, -2, 4, -2]]],
  },
  // Brauner: stage00_05 room 26 (x 3152-3824, y 448-640); from the left edge and the bottom; his first room kept
  brau: {
    who: 'Brauner', room: [3152, 448, 3824, 640], home: true, ax: 'L', ay: 'B',
    words: [[594, 'y', 'B'], [464, 'y', 'B'], [3568, 'x', 'L'], [544, 'y', 'B'], [3488.5, 'x', 'L'], [544, 'y', 'B'],
      [3696, 'x', 'L'], [550, 'y', 'B'], [3281, 'x', 'L'], [550, 'y', 'B']],
    shapes: [['INTRO', 'rect', [-1, -1, -1, -1], [3169, 464, 3808, 624]], ['CENTRE', 'point', [4, 5, 4, 5]],
      ['PAINT', 'point', [2, 3, 2, 3]], ['PERCH R', 'point', [6, 7, 6, 7]], ['PERCH L', 'point', [8, 9, 8, 9]]],
  },
  // Dracula: stage00_08 room 2 (x 64-576, y 208-512); no words: his 2nd / 3rd forms aim at the room's centre x
  // (dra_ai_view: the CENTRE line; drapick.h, dra3walk.h)
  x1dr00: { who: 'Dracula', room: [64, 208, 576, 512], centre: true },
};
const BOSS_AI_COLOR = { area: '#40ff40', shape: '#ff60ff' };   // (the Hitbox overlay's ai_area / ai_shape)

// The room rect at (x, y) as stage_room_rect: [l, t, r, b] px, or null (outside the level or room 0)
function bossAiRoomRect(p, x, y) {
  if (!(x >= 0 && y >= 0)) return null;
  const cx = Math.floor(x / CELL), cy = Math.floor(y / CELL);
  if (cx >= p.width || cy >= p.height) return null;
  const room = (i, j) => p.hit[j * p.width + i] >> 8, rm = room(cx, cy);
  if (!rm) return null;
  let a = cx, c = cx, u = cy, d = cy;
  while (a > 0 && room(a - 1, cy) === rm) a--;
  while (c < p.width - 1 && room(c + 1, cy) === rm) c++;
  while (u > 0 && room(cx, u - 1) === rm) u--;
  while (d < p.height - 1 && room(cx, d + 1) === rm) d++;
  return [a * CELL, u * CELL, (c + 1) * CELL, (d + 1) * CELL];
}
// Gergoth's free floor span (stage_x_span): [l, r] or null
function bossAiSpan(p, x, y, rl, rr) {
  if (!(x >= 0 && y >= 0)) return null;
  const cx = Math.floor(x / CELL);
  if (cx >= p.width) return null;
  const room = (i, j) => p.hit[j * p.width + i] >> 8;
  const wall = (i, j) => { const k = p.hit[j * p.width + i] & 0xFF; return (k & 0x02) && k < 0x40; };
  let bl = rl, br = rr, any = false;
  for (let up = 8; up <= 56; up += 16) {
    const cy = Math.floor((y - up) / CELL);
    if (y - up < 0 || cy >= p.height || wall(cx, cy)) continue;
    const rm = room(cx, cy);
    let a = cx, c = cx;
    while (a > 0 && room(a - 1, cy) === rm && !wall(a - 1, cy)) a--;
    while (c < p.width - 1 && room(c + 1, cy) === rm && !wall(c + 1, cy)) c++;
    bl = Math.max(bl, a * CELL);
    br = Math.min(br, (c + 1) * CELL);
    any = true;
  }
  return !any || br - bl < 64 ? null : [bl, br];
}
// The areas of one placed enemy (name, x px, y px), or null for an enemy these don't cover:
//   { who, copy, mapped, room: [l, t, r, b] (x: the anchors), stock: [l, t, r, b], shapes: [{ label, kind, x0, y0, x1, y1 }] }
function bossAiAreas(name, x, y, p = S.project) {
  const base = baseOf(name), spec = BOSS_AI[base];
  if (!spec || !p) return null;
  const copy = !!customOf(name), [sl, st, sr, sb] = spec.room;
  let rc = null;
  if (copy && !(x === 0 && y === 0)) rc = bossAiRoomRect(p, x, y) || bossAiRoomRect(p, x, y + 32) || bossAiRoomRect(p, x, y - 32);
  const mapped = !!rc;
  let kl = sl, kr = sr, xl, xr, rt, rb;
  if (mapped) {
    [xl, rt, xr, rb] = rc;
    if (spec.span) { const s = bossAiSpan(p, x, y, rc[0], rc[2]); if (s) { [xl, xr] = s; [kl, kr] = spec.span; } }
  } else {   // (stock values: the stock anchors map every value onto itself)
    [xl, rt, xr, rb] = spec.room;
    if (spec.span) { [xl, xr] = spec.span; [kl, kr] = spec.span; }
  }
  const map = (v, axis, anchor) => {
    if (axis === 'x') return anchor === 'L' ? xl + (v - kl) : anchor === 'R' ? xr - (kr - v) : (xl + xr) / 2 + (v - (kl + kr) / 2);
    return anchor === 'T' ? rt + (v - st) : anchor === 'B' ? rb - (sb - v) : (rt + rb) / 2 + (v - (st + sb) / 2);
  };
  const shapes = [];
  if (spec.centre) {
    const l = mapped ? rc[0] : sl, r = mapped ? rc[2] : sr;
    shapes.push({ label: 'CENTRE', kind: 'line', x0: (l + r) / 2, y0: rt, x1: (l + r) / 2, y1: rb });
    return { who: spec.who, copy, mapped, room: mapped ? rc : spec.room.slice(), stock: spec.room.slice(), shapes };
  }
  for (const [label, kind, w, v = [0, 0, 0, 0]] of spec.shapes) {
    const c = [0, 1, 2, 3].map((k) => {
      const isX = (k & 1) === 0, wi = w[k];
      if (wi >= 0) { const [wv, axis, anchor] = spec.words[wi]; return map(wv, axis, anchor); }
      if (wi === -2) return isX ? (k === 0 ? xl : xr) : (k === 1 ? rt : rb);
      return map(v[k], isX ? 'x' : 'y', isX ? spec.ax : spec.ay);
    });
    shapes.push({ label, kind, x0: c[0], y0: c[1], x1: kind === 'point' ? c[0] : c[2], y1: kind === 'point' ? c[1] : c[3] });
  }
  return { who: spec.who, copy, mapped, room: [xl, rt, xr, rb], stock: [kl, st, kr, sb], shapes };
}
// Every covered boss of the difficulty being edited (one entry each; stock ones and copies)
function bossAiAll() {
  if (!S.project) return [];
  const out = [];
  place().enemies.forEach((e, i) => {
    const a = bossAiAreas(e.name, e.x >> 1, e.y & 0x3FFF);
    if (a) out.push(Object.assign(a, { i, name: e.name }));
  });
  return out;
}
function drawBossAreas(ctx, z) {
  const el = $('show-bossai');
  if (!el || !el.checked || !layerVisible('enemies') || !S.project) return;
  const all = bossAiAll();
  if (!all.length) return;
  ctx.save();
  ctx.lineWidth = 1.5 / z;
  ctx.font = `${10 / z}px sans-serif`;
  const seen = new Set();   // (two copies in one room: the area and its shapes once)
  for (const a of all) {
    const key = a.who + a.room.join(',') + a.mapped;
    if (seen.has(key)) continue;
    seen.add(key);
    const [l, t, r, b] = a.room;
    ctx.strokeStyle = BOSS_AI_COLOR.area; ctx.fillStyle = BOSS_AI_COLOR.area;
    ctx.setLineDash([8 / z, 4 / z]);
    ctx.strokeRect(l, t, r - l, b - t);
    ctx.setLineDash([]);
    const how = a.mapped ? `(STOCK ${a.stock[0]}-${a.stock[2]})` : a.copy ? '(NO ROOM: STOCK VALUES)' : '(STOCK BOSS: STOCK VALUES)';
    ctx.fillText(`${a.who.toUpperCase()} AREA ${how}`, l + 4 / z, b - 4 / z);
    ctx.strokeStyle = BOSS_AI_COLOR.shape; ctx.fillStyle = BOSS_AI_COLOR.shape;
    for (const q of a.shapes) {
      if (q.kind === 'rect') {
        ctx.strokeRect(q.x0, q.y0, q.x1 - q.x0, q.y1 - q.y0);
        ctx.fillText(q.label, q.x0 + 2 / z, q.y0 + 11 / z);
      } else if (q.kind === 'point') {
        const s = 6 / z;
        ctx.beginPath(); ctx.moveTo(q.x0 - s, q.y0); ctx.lineTo(q.x0 + s, q.y0); ctx.moveTo(q.x0, q.y0 - s); ctx.lineTo(q.x0, q.y0 + s); ctx.stroke();
        ctx.fillText(q.label, q.x0 + 7 / z, q.y0 - 4 / z);
      } else {
        ctx.beginPath(); ctx.moveTo(q.x0, q.y0); ctx.lineTo(q.x1, q.y1); ctx.stroke();
        ctx.fillText(q.label, q.x0 + 3 / z, q.y0 + 22 / z);
      }
    }
  }
  ctx.restore();
}
// The layer row's toggle, remembered in this browser (on by default)
(() => {
  const el = $('show-bossai');
  if (!el) return;
  el.checked = localStorageGet('hod-boss-ai-areas') !== '0';
  el.addEventListener('change', () => { localStorageSet('hod-boss-ai-areas', el.checked ? '1' : '0'); draw(); });
})();
