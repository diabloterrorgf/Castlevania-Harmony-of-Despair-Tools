// Rooms past 255 (T-le-room-id-reuse, docs/research/OPENHOD_ROOM_IDS.md section 2): the editor keeps its own room numbers
// (collision layer cells are u32: room << 8 | code); a level with a room above 255 saves "hit32" and is level format 12,
// one with 255 or fewer saves the u16 "hit" exactly as before. Run on a freshly loaded editor page (needs the level
// suite_ch1, which tests/testlevel.js copies from Chapter 1):
//   await (await fetch('/static/tests/roomids.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
// It changes the level only in memory and reloads it from disk at the end, unsaved.
(async () => {
  const LEVEL = await (await fetch('/static/tests/testlevel.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t));
  const out = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail)]);
  const sleep = async (ms) => { await new Promise((r) => setTimeout(r, ms)); if (S.project) drawNow(); };
  const open = async (name) => {
    S.dirty = false; S.edits = 0;
    const sel = $('sel-project'); sel.value = name; await openNamed(name);   // (awaited: the page may have opened it already)
    for (let k = 0; k < 100 && !(S.project && S.project.name === name && S.savedAs === name); k++) await sleep(100);
    await sleep(300);
  };
  const b64 = (s) => { const t = atob(s), u = new Uint8Array(t.length); for (let i = 0; i < t.length; i++) u[i] = t.charCodeAt(i); return u; };
  const same = (a, b) => a.length === b.length && a.every((v, i) => v === b[i]);
  const keepBrush = S.brush;
  for (let k = 0; k < 200 && !S.ready; k++) await sleep(100);
  try {
    document.querySelectorAll('dialog[open]').forEach((d) => d.close());
    await open(LEVEL);
    let p = S.project;
    const n = p.width * p.height;
    ok('the collision layer holds u32 cells', p.hit instanceof Uint32Array && p.hit.length === n);
    const rooms0 = new Set(Array.from(p.hit, (v) => v >> 8)); rooms0.delete(0);
    ok('chapter 1 has 255 rooms or fewer (its rooms: ' + rooms0.size + ')', Math.max(...rooms0) <= 255);

    // ≤ 255 rooms: the save is the u16 "hit", the cells as before; format as before (not 12)
    let o = serializeProject();
    ok('255 or fewer: saves "hit" (u16), no "hit32"', typeof o.hit === 'string' && o.hit32 === undefined, Object.keys(o).filter((k) => /hit/.test(k)));
    const u16 = new Uint16Array(b64(o.hit).buffer);
    ok('… its cells are the layer unchanged (byte for byte)', u16.length === n && Array.from(u16).every((v, i) => v === p.hit[i]));
    ok('… and the level is not format 12', levelFormatOf(p) < 12 && o.format < 12, o.format);

    // load it back through the real path
    const back = hitFromSave(JSON.parse(JSON.stringify(o)), n);
    ok('a u16 save loads into the u32 layer', back instanceof Uint32Array && same(back, p.hit));

    // paint 300 rooms of their own with the "fresh room" piece (the way a game room is placed)
    const W = p.width, H = p.height;
    for (let i = 0; i < n; i++) p.hit[i] = 0;
    snapshot();
    const mk = () => ({ w: 1, h: 1, fg: new Uint32Array(1), bg: new Uint32Array(1), hit: Uint32Array.of(3), useFg: false, useBg: false, useHit: true, useRooms: true, freshRoom: true, ents: null, source: null, from: 'room' });
    const cells = [];
    for (let k = 0; k < 300; k++) {
      const x = 2 + (k % 100) * 2, y = 2 + Math.floor(k / 100) * 2;
      if (x < W && y < H) { cells.push([x, y]); S.brush = mk(); applyBrushAt(x, y); }
    }
    const rooms1 = new Set(Array.from(p.hit, (v) => v >> 8)); rooms1.delete(0);
    ok('300 fresh rooms get 300 numbers (no 255 stop)', rooms1.size === cells.length && cells.length === 300 && Math.max(...rooms1) === 300, [rooms1.size, Math.max(...rooms1)]);
    ok('their collision stays', cells.every(([x, y]) => (p.hit[y * W + x] & 0xFF) === 3));
    renderRoomList();
    ok('the room list offers + New room (301)', /New room \(301\)/.test($('room-list').textContent));
    ok('Level info and checks still run', (updateLevelInfo(), true));

    // save: u32 "hit32", format 12; reload gives the same cells
    o = serializeProject();
    ok('a room above 255: saves "hit32" and no "hit"', typeof o.hit32 === 'string' && o.hit === undefined);
    ok('… as level format 12', o.format === 12 && levelFormatOf(p) === 12, o.format);
    const wide = new Uint32Array(b64(o.hit32).buffer);
    ok('… with all 300 room numbers', wide.length === n && same(wide, p.hit));
    const back2 = hitFromSave(JSON.parse(JSON.stringify(o)), n);
    ok('… and it loads back unchanged', back2 instanceof Uint32Array && same(back2, p.hit));
    ok('the area / brush save keeps wide cells too', (() => { const bj = brushToJson({ w: 2, h: 1, fg: new Uint32Array(2), bg: new Uint32Array(2), hit: Uint32Array.of(300 << 8 | 3, 7 << 8), useFg: false, useBg: false, useHit: true, useRooms: true, tilesets: [], ents: null });
      const r = brushFromJson(JSON.parse(JSON.stringify(bj))); return bj.hit32 && r.hit[0] === (300 << 8 | 3) && r.hit[1] === 7 << 8; })());

    // undo takes the rooms back
    $('btn-undo').click(); await sleep(30);
    p = S.project;
    ok('undo keeps a u32 layer', p.hit instanceof Uint32Array);

    // boss rooms above 255
    p.hit[5 * W + 5] = (300 << 8) | 3;
    $('l-boss').value = '300'; $('l-boss-more').value = '299, 301, 70000';
    applyLevel();
    ok('boss room 300 and more boss rooms 299, 301 are kept (70000 is not a room)', p.boss_room === 300 && JSON.stringify(p.boss_rooms_more) === '[299,301]', [p.boss_room, p.boss_rooms_more]);

    // the pause map takes wide cells
    const r = await api('/api/minimap', { method: 'POST', body: JSON.stringify({ width: W, height: H, ...hitToSave(p.hit, {}), boss_room: 300, boss_rooms_more: [] }) });
    ok('the server draws the pause map of a level with a room above 255 (room 300 has a box)', r && r.rooms && r.rooms['300'], r && Object.keys(r.rooms || {}).length);

    // collision shapes in a room above 255 get a code and a table row
    const key = shapeKey('11111111-1111-5111-8111-111111111111', 'testshape');   // (a mod's shape: its row is saved)
    for (let i = 0; i < n; i++) p.hit[i] = 0;
    p.hit[5 * W + 5] = (300 << 8) | 3;
    p.collision_shapes = undefined;
    const code = shapeAlloc(p, 300, key);
    ok('a shape in room 300 gets its code (' + code + ') and a table row for room 300', code > 0 && (p.collision_shapes || []).some((x) => x.room === 300 && x.code === code));
    p.hit[5 * W + 5] = (300 << 8) | code;
    ok('shapeKeyOfCell reads it back', shapeKeyOfCell(p, p.hit[5 * W + 5]) === key);
    const sv = serializeProject();
    ok('the save keeps the table row of room 300', (sv.collision_shapes || []).some((x) => x.room === 300));
    ok('a clean table keeps room 300', (shapesClean(sv.collision_shapes) || []).some((x) => x.room === 300));
  } catch (err) {
    ok('exception', false, err.stack);
  } finally {
    S.brush = keepBrush;
    S.dirty = false;
    await open(LEVEL);   // (throws the in-memory changes away)
    S.dirty = false;
  }
  return out;
})();
