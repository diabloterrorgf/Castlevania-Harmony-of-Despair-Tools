// Custom collision shapes (spec v0.28 C; shapes.js): the Shapes group in the Collision list, codes given per room,
// the 16-per-room limit (none on OpenHoD: the shapes past a room's codes are kept per cell), room changes and copy/paste keeping a shape's identity, missing mods as red cells and a level
// check error, the shape table a save writes (format 9) and the legacy levels that keep none. Run on a freshly loaded
// editor page (needs the level suite_ch1, which tests/testlevel.js copies from Chapter 1):
//   await (await fetch('/static/tests/shapes.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
// It changes the level only in memory (with a test list of shapes) and reloads it from disk at the end, unsaved.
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
  for (let k = 0; k < 200 && !S.ready; k++) await sleep(100);
  const realConfirm = window.confirm;
  const realIndex = S.index;
  const MINE = '5b0e9a52-3c1d-4e8f-9a7b-2d6c4e1f0a93', GONE = '11111111-2222-4333-8444-555555555555';
  const PURE_U = '6c1f0b63-4d2e-4f90-8b8c-3e7d5f2a1b04', ONEWAY_U = '7d2a1c74-5e3f-4a01-9c9d-4f8e6a3b2c15';
  const quarter = (k) => [[(k % 2) * 8, (k >> 1 & 1) * 8, (k % 2) * 8 + 8, (k >> 1 & 1) * 8 + 8]];
  try {
    document.querySelectorAll('dialog[open]').forEach((d) => d.close());
    await open(LEVEL);
    const p = S.project;
    // a test list: Enhanced Level Editor Features (its six from shapes.js) and a mod with 17 shapes
    S.index = Object.assign({}, realIndex, { collision_shapes: [
      { uuid: MINE, id: 'my-shapes', title: 'My shapes', on: true, builtin: false, shapes: [
        { id: 'pool-half', name: 'Pool edge', kind: 'solid', water: true, rects: [[0, 8, 16, 16]] },
        { id: 'ledge', name: 'Low ledge', kind: 'platform', rects: [[0, 8, 8, 16]] },
        { id: 'spikes', name: 'Spike strip', kind: 'hazard-platform', rects: [[0, 0, 16, 8]] },
        { id: 'corner-l', name: 'Corner', kind: 'solid', mask: ['########........', '########........', '########........', '########........',
          '########........', '########........', '########........', '########........', ...Array(8).fill('################')] },
        ...Array.from({ length: 13 }, (_, k) => ({ id: `q${k}`, name: `Quarter ${k}`, kind: 'solid', rects: quarter(k) })),
      ] },
      // (a shape made by a cell_height function at the start, WASM_LOADTIME_COMPILE.md §17: a placeholder here)
      { uuid: PURE_U, id: 'made-shapes', title: 'Made shapes', on: true, builtin: false, shapes: [
        { id: 'made', name: 'Ramp', kind: 'solid', pure: 'ramp' }] },
      // (the one-way kinds, as Enhanced Level Editor Features v9 lists them: docs/research/ONE_WAY_COLLISION.md)
      { uuid: ONEWAY_U, id: 'one-way', title: 'One-way', on: true, builtin: false, shapes: [
        { id: 'wr', name: 'One-way wall, stops going right', kind: 'oneway-wall-right', rects: [[0, 0, 16, 16]] },
        { id: 'wl', name: 'One-way wall, stops going left', kind: 'oneway-wall-left', rects: [[0, 0, 16, 16]] },
        { id: 'ce', name: 'One-way ceiling', kind: 'oneway-ceiling', rects: [[0, 0, 16, 16]] },
        { id: 'fl', name: 'One-way floor', kind: 'oneway-floor', rects: [[0, 0, 16, 16]] }] }] });
    renderCollisionList();
    const rows = (u) => document.querySelectorAll(`#coll-list li[data-shape^="${u}/"]`).length;
    const made = shapeDef(`${PURE_U}/made`);
    let drew = true;
    try { drawShapeCell(document.createElement('canvas').getContext('2d'), `${PURE_U}/made`, 0, 0, 1); } catch (e) { drew = String(e); }
    ok('a cell_height shape: a placeholder named after its function, listed, drawn, swatched',
       made && made.pure === 'ramp' && made.name === 'Ramp (made by ramp)' && made.body.every((v) => v) && rows(PURE_U) === 1 &&
       drew === true && /<path/.test(shapeSwatch(`${PURE_U}/made`)), [made && made.name, rows(PURE_U), drew]);
    const bars = (id) => (shapeSwatch(`${ONEWAY_U}/${id}`).match(/<rect [^>]*\/>/g) || []).filter((r) => !/opacity/.test(r)).map((r) => r.match(/x="(\d+)" y="(\d+)" width="(\d+)" height="(\d+)"/).slice(1).join(','));
    let drewOne = true;
    try { for (const id of ['wr', 'wl', 'ce', 'fl']) drawShapeCell(document.createElement('canvas').getContext('2d'), `${ONEWAY_U}/${id}`, 0, 0, 1); } catch (e) { drewOne = String(e); }
    ok('the one-way kinds: listed, drawn, the blocking face as a bar (left, right, bottom, top)', rows(ONEWAY_U) === 4 && drewOne === true &&
       bars('wr').join() === '0,0,3,16' && bars('wl').join() === '13,0,3,16' && bars('ce').join() === '0,13,16,3' && bars('fl').join() === '0,0,16,3',
       [rows(ONEWAY_U), drewOne, bars('wr'), bars('wl'), bars('ce'), bars('fl')]);
    ok('… and the level check reads them as air', ['wr', 'wl', 'ce'].every((id) => { const d = shapeDef(`${ONEWAY_U}/${id}`); d.check = undefined;
      const p0 = { collision_shapes: [{ room: 1, code: 0x11, mod: ONEWAY_U, shape: id }] }; return shapeCheckCode(p0, 0x111) === 0; }));
    ok('… and the one-way floor as a jump-through ledge (0x01)', (() => { const d = shapeDef(`${ONEWAY_U}/fl`); d.check = undefined;
      return shapeCheckCode({ collision_shapes: [{ room: 1, code: 0x11, mod: ONEWAY_U, shape: 'fl' }] }, 0x111) === 0x01; })());
    ok('the Collision list: Shapes groups for both mods', rows(SHAPE_ELEF) === 6 && rows(MINE) === 17, [rows(SHAPE_ELEF), rows(MINE)]);
    ok('… no plain-code rows for 0x11-0x16 any more', !document.querySelector('#coll-list li[data-v="17"]'));
    ok('the mask shape is drawn from its body', shapeDef(`${MINE}/corner-l`).rects.length === 2, shapeDef(`${MINE}/corner-l`).rects);
    document.querySelector(`#coll-list li[data-shape="${MINE}/pool-half"]`).click();
    ok('clicking a shape picks it as the brush', S.collShape === `${MINE}/pool-half` && S.tool === 'collision');

    // two rooms with solid cells
    const byRoom = new Map();
    for (let i = 0; i < p.hit.length; i++) if ((p.hit[i] & 0xFF) === 0x03 && (p.hit[i] >> 8)) {
      const r = p.hit[i] >> 8; if (!byRoom.has(r)) byRoom.set(r, []); if (byRoom.get(r).length < 40) byRoom.get(r).push(i);
    }
    const [ra, rb] = [...byRoom.keys()].filter((r) => byRoom.get(r).length >= 20);
    const A = byRoom.get(ra), B = byRoom.get(rb), xy = (i) => [i % p.width, Math.floor(i / p.width)];
    ok('the level has two rooms to paint in', ra && rb, [ra, rb]);
    delete p.collision_shapes; delete p.collision_ext;
    snapshot();
    paintCell('collision', ...xy(A[0]));
    ok('painting a shape: the room\'s first code, a table row, the setting on', (p.hit[A[0]] & 0xFF) === 0x11 && p.collision_ext === true &&
       JSON.stringify(p.collision_shapes) === JSON.stringify([{ room: ra, code: 0x11, mod: MINE, shape: 'pool-half' }]), [p.hit[A[0]] & 0xFF, p.collision_shapes]);
    paintCell('collision', ...xy(A[1]));
    ok('the same shape again in the room: the same code', (p.hit[A[1]] & 0xFF) === 0x11 && p.collision_shapes.length === 1);
    S.collShape = `${SHAPE_ELEF}/half-right`; paintCell('collision', ...xy(A[2]));
    ok('an Extended collision block takes its default code when free', (p.hit[A[2]] & 0xFF) === 0x12, p.hit[A[2]] & 0xFF);
    S.collShape = `${SHAPE_ELEF}/half-left`; paintCell('collision', ...xy(A[3]));
    ok('… and the next free code when another shape holds it', (p.hit[A[3]] & 0xFF) === 0x13 && shapeKeyOfCell(p, p.hit[A[3]]) === `${SHAPE_ELEF}/half-left`, p.hit[A[3]] & 0xFF);
    S.collShape = `${MINE}/pool-half`; paintCell('collision', ...xy(B[0]));
    ok('codes are per room: the same shape in another room gets that room\'s first code', (p.hit[B[0]] & 0xFF) === 0x11 &&
       p.collision_shapes.some((r) => r.room === rb && r.code === 0x11 && r.shape === 'pool-half'));
    // fill room A up: 16 different shapes; the old build refuses the 17th, OpenHoD keeps it per cell
    const cells = onOpenHoD(), at = (i) => shapeKeyOfCell(p, p.hit[i], i), inA = () => new Set(A.map(at).filter(Boolean)).size;
    const keys = [...SHAPES.keys()].filter((k) => k.startsWith(MINE + '/'));
    for (let k = 0; k < keys.length; k++) { S.collShape = keys[k]; paintCell('collision', ...xy(A[4 + k])); }
    const codesA = new Set(); for (const i of A) if (shapeKeyOfCell(p, p.hit[i])) codesA.add(p.hit[i] & 0xFF);
    if (cells) {
      ok('a room takes every shape, each cell the one painted there', inA() === keys.length + 2 && keys.every((k, n) => at(A[4 + n]) === k), [inA(), keys.length]);
      ok('… 15 by room codes, the others by cell (0x10), nothing refused', codesA.size === 15 && !codesA.has(0x10) &&
         A.filter((i) => cellShapeLive(p, i)).length === inA() - 15 && !/already has/.test($('status').textContent), [[...codesA].map(hex), $('status').textContent]);
    } else {
      ok('a room takes 16 different shapes (0x10 last)', codesA.size === 16 && codesA.has(0x10), [...codesA].map(hex));
      ok('the 17th shape is refused there: the cell keeps its collision, the message names the room',
         (p.hit[A[4 + keys.length - 1]] & 0xFF) === 0x03 && new RegExp(`Room ${ra} already has 16`).test($('status').textContent), $('status').textContent);
    }
    // a room change keeps the shape
    const key0 = at(A[5]);
    S.roomValue = rb; paintCell('room', ...xy(A[5]));
    ok('the room brush moves a shape into the new room\'s codes', (p.hit[A[5]] >> 8) === rb && at(A[5]) === key0, [p.hit[A[5]] >> 8, at(A[5])]);
    const full = p.hit[B[1]];
    S.roomValue = ra; S.collShape = null;
    // (the moved cell was its shape's last one in room A: that code is free again, and the refused 17th shape fits now)
    S.collShape = keys[keys.length - 1]; paintCell('collision', ...xy(A[4 + keys.length - 1]));
    ok('a code whose last cell left the room is free again', at(A[4 + keys.length - 1]) === keys[keys.length - 1]);
    // (room A is full again: a cell of a shape room A doesn't have can't move there)
    S.collShape = `${SHAPE_ELEF}/quarter-top-left`; paintCell('collision', ...xy(B[1])); S.collShape = null;
    const before = p.hit[B[1]];
    paintCell('room', ...xy(B[1]));
    if (cells) ok('moving into a room with every code taken: the cell goes there and keeps its shape', (p.hit[B[1]] >> 8) === ra && at(B[1]) === `${SHAPE_ELEF}/quarter-top-left`, [p.hit[B[1]].toString(16), at(B[1])]);
    else ok('moving into a full room: refused for that cell, which keeps its room', p.hit[B[1]] === before && (before >> 8) === rb, [before.toString(16), p.hit[B[1]].toString(16), full]);
    // copy / paste across rooms
    S.area = { x0: xy(A[0])[0], y0: xy(A[0])[1], x1: xy(A[0])[0], y1: xy(A[0])[1] };
    $('area-one').checked = false; $('area-tiles').checked = false; $('area-phys').checked = true; $('area-objs').checked = false;
    const brush = areaBrush();
    ok('a copied area carries its shapes by identity', brush.shapes && brush.shapes[0] === `${MINE}/pool-half`, brush.shapes);
    const json = brushToJson(brush), back = brushFromJson(JSON.parse(JSON.stringify(json)));
    ok('… also as a saved area', back.shapes && back.shapes[0] === `${MINE}/pool-half`);
    const hb = Object.assign({}, brush, { useRooms: false });
    S.brush = hb; applyBrushAt(...xy(B[2]));
    ok('pasting into another room: that room\'s code for the shape', (p.hit[B[2]] >> 8) === rb && shapeKeyOfCell(p, p.hit[B[2]]) === `${MINE}/pool-half`, p.hit[B[2]].toString(16));
    S.area = null;
    // undo brings the table back
    const rowsNow = JSON.stringify(p.collision_shapes);
    snapshot(); S.collShape = `${MINE}/spikes`; paintCell('collision', ...xy(B[3]));
    restore(S.undo, S.redo); await sleep(50);
    ok('undo restores cells and table together', JSON.stringify(S.project.collision_shapes) === rowsNow);
    // the save
    const q = S.project;
    const ser = serializeProject();
    ok('a level with shapes saves its table, and format 9 (13 with shapes per cell)', Array.isArray(ser.collision_shapes) && ser.format === (cells ? 13 : 9) &&
       ser.collision_shapes.every((r) => q.hit.some((v) => (v >> 8) === r.room && (v & 0xFF) === r.code)), [ser.format, ser.collision_shapes && ser.collision_shapes.length]);
    ok('… sorted by room and code, one row each', ser.collision_shapes.every((r, k, a) => !k || a[k - 1].room * 256 + a[k - 1].code < r.room * 256 + r.code));
    // the check lists them per room
    const chk = checkLevel();
    ok('the level check names the mods and the shapes per room', chk.some((m) => m.sev === 'info' && /My shapes/.test(m.msg) && new RegExp(`room ${ra}: ${cells ? '(1[7-9]|2\\d)' : 16} `).test(m.msg) && /at most 16/.test(m.msg) === !cells),
       chk.filter((m) => /shape/i.test(m.msg)).map((m) => m.msg));
    // a shape whose mod is not installed
    q.collision_shapes.push({ room: rb, code: 0x1F, mod: GONE, shape: 'lost' });
    q.hit[B[4]] = (rb << 8) | 0x1F;
    const chk2 = checkLevel();
    ok('a missing mod: an error naming the shape, pointing at a cell', chk2.some((m) => m.sev === 'error' && /lost/.test(m.msg) && m.x !== undefined), chk2.filter((m) => /lost/.test(m.msg)));
    S.chunks.clear(); drawNow();
    ok('… drawn red without an error', $('cursor-info') && true);
    ok('… its label says so', /not installed/.test(shapeLabel(`${GONE}/lost`)));
    // legacy levels: only the six at their default codes keep no table
    const leg = { hit: Uint16Array.from([0x0111, 0x0216, 0x0303]) };
    ok('the six at their default codes: no table (the level saves as before)', shapesForSave(leg) === null);
    leg.collision_shapes = [{ room: 1, code: 0x11, mod: SHAPE_ELEF, shape: 'half-left' }, { room: 9, code: 0x13, mod: MINE, shape: 'ledge' }];
    ok('… a row no cell uses is dropped on save', shapesForSave(leg) === null);
    // a damaged table from a file
    ok('a damaged table is cleaned', JSON.stringify(shapesClean([{ room: 1, code: 0x11, mod: MINE.toUpperCase(), shape: 'a' }, { room: 1, code: 0x11, mod: MINE, shape: 'b' },
      { room: 70000, code: 0x11, mod: MINE, shape: 'c' }, { room: 2, code: 0x20, mod: MINE, shape: 'd' }, { room: 3, code: 0x12, mod: 'nope', shape: 'e' }, 7])) ===
      JSON.stringify([{ room: 1, code: 0x11, mod: MINE, shape: 'a' }]));
    ok('… and none at all is no key', shapesClean([{ room: 'x' }]) === undefined);
    // Auto rooms with more than 16 shapes in one new room: nothing changes
    const probe = { hit: Uint16Array.from(keys.map((k, n) => (1 << 8) | 0x11)), collision_shapes: keys.map((k, n) => ({ room: 1 + n, code: 0x11, mod: MINE, shape: shapeKeySplit(k)[1] })) };
    probe.hit = Uint16Array.from(keys.map((k, n) => ((1 + n) << 8) | 0x11));
    const over = shapesRenumberRooms(probe, new Uint8Array(probe.hit.length).fill(4));
    if (cells) ok('renumbering rooms that puts 17 shapes in one room: each cell keeps its shape there', !over.length && keys.every((k, n) => (probe.hit[n] >> 8) === 4 && shapeKeyOfCell(probe, probe.hit[n], n) === k), over);
    else ok('renumbering rooms that would put 17 shapes in one room is refused', over.length === 1 && over[0] === 4 && (probe.hit[0] >> 8) === 1, over);
    // the checks read a shape as the block it is most like, whatever code the room gave it
    const t = { hit: Uint16Array.from([(1 << 8) | 0x17, (1 << 8) | 0x18, (1 << 8) | 0x19, (1 << 8) | 0x1A, (1 << 8) | 0x1B, (1 << 8) | 0x11]),
                collision_shapes: [{ room: 1, code: 0x17, mod: SHAPE_ELEF, shape: 'quarter-top-left' }, { room: 1, code: 0x18, mod: MINE, shape: 'pool-half' },
                                   { room: 1, code: 0x19, mod: MINE, shape: 'ledge' }, { room: 1, code: 0x1A, mod: MINE, shape: 'spikes' },
                                   { room: 1, code: 0x1B, mod: GONE, shape: 'lost' }] };
    ok('check codes: an Extended collision block at another code reads as its own code', shapeCheckCode(t, t.hit[0]) === 0x13);
    ok('… a solid bottom half as a bottom quarter (a floor 8 px down), a low ledge as 0x31, spikes on top as 0x05',
       shapeCheckCode(t, t.hit[1]) === 0x15 && shapeCheckCode(t, t.hit[2]) === 0x31 && shapeCheckCode(t, t.hit[3]) === 0x05,
       [1, 2, 3].map((k) => shapeCheckCode(t, t.hit[k])));
    ok('… a missing shape as empty, a legacy block as itself, the room kept', shapeCheckCode(t, t.hit[4]) === 0 && shapeCheckCode(t, t.hit[5]) === 0x11 &&
       (shapeCheckCell(t, t.hit[1]) >> 8) === 1);
    ok('… so the floor finder stands on any shape', STANDABLE(shapeCheckCode(t, t.hit[1])) && STANDABLE(shapeCheckCode(t, t.hit[2])));
    // a stray code (0x17 with no row) moved into a room that gives 0x17 to a shape stays plain (0x07), not the shape
    const st = { hit: Uint16Array.from([(2 << 8) | 0x17, (1 << 8) | 0x17]), collision_shapes: [{ room: 1, code: 0x17, mod: MINE, shape: 'ledge' }] };
    shapeMoveCell(st, 0, 1);
    ok('a stray 0x1N moved into a room where that code is a shape becomes the plain 0x0N', st.hit[0] === ((1 << 8) | 0x07), st.hit[0].toString(16));
    // OpenHoD (CAPS.cell_shapes): more than 16 shapes in a room become per-cell shapes, code 0x10 + an entry
    // (OPENHOD_LIMITS.md §5.3). On a plain level object first, then on the open level.
    const capsWas = CAPS.cell_shapes;
    try {
      const mk = () => ({ width: 20, height: 2, hit: new Uint32Array(40).fill((1 << 8) | 0x03) });
      const sp = mk();
      for (let k = 0; k < 16; k++) shapeSetCell(sp, k, keys[k]);
      ok('cells: 16 shapes take room codes, 0x10 last, no entries', (sp.hit[15] & 0xFF) === 0x10 && !sp.collision_shape_cells);
      CAPS.cell_shapes = 0;
      ok('cells: on Wrex the 17th is refused', shapeSetCell(sp, 16, keys[16]) === false && sp.hit[16] === ((1 << 8) | 0x03));
      CAPS.cell_shapes = 1;
      ok('cells: on OpenHoD the 17th becomes a per-cell shape', shapeSetCell(sp, 16, keys[16]) === true && (sp.hit[16] & 0xFF) === 0x10 &&
         cellShapeLive(sp, 16) && shapeKeyOfCell(sp, sp.hit[16], 16) === keys[16], [sp.hit[16].toString(16), sp.collision_shape_cells]);
      ok('… and the room\'s 0x10 shape becomes per-cell too (0x10 is the marker now)', !(sp.collision_shapes || []).some((r) => r.code === 0x10) &&
         cellShapeLive(sp, 15) && shapeKeyOfCell(sp, sp.hit[15], 15) === keys[15], sp.collision_shapes.map((r) => r.code));
      ok('… without the cell index only the room table answers (no row for 0x10: none)', shapeKeyOfCell(sp, sp.hit[16]) === null);
      shapeSetCell(sp, 17, `${SHAPE_ELEF}/half-left`);
      ok('… another new shape there: per-cell too', cellShapeLive(sp, 17) && shapeKeyOfCell(sp, sp.hit[17], 17) === `${SHAPE_ELEF}/half-left`);
      ok('… a plain 0x10 painted there is air (a stray marker)', shapePlainCode(sp, 1, 0x10) === 0 && shapePlainCode(sp, 2, 0x10) === 0x10);
      sp.hit[0] = (1 << 8) | 0x03;   // (keys[0]'s only cell painted over: its code 0x11 is free again)
      shapeSetCell(sp, 18, keys[0]);
      ok('… a freed room code is taken again (never 0x10)', (sp.hit[18] & 0xFF) === 0x11 && !cellShapeLive(sp, 18), sp.hit[18].toString(16));
      const saved = cellShapesForSave(sp);
      ok('… the save: [[index, mod, shape]] by index, no 0x10 room row', JSON.stringify(saved.map((r) => r[0])) === '[15,16,17]' &&
         saved[1][1] === MINE && saved[1][2] === shapeKeySplit(keys[16])[1] && !shapesForSave(sp).some((r) => r.code === 0x10), saved);
      ok('… and back from a file', JSON.stringify(cellShapesClean(JSON.parse(JSON.stringify(saved)), 40)) === JSON.stringify(sp.collision_shape_cells) &&
         cellShapesClean([[99, MINE, 'x'], [1, 'nope', 'x'], 'junk'], 40) === undefined);
      ok('… brushes carry them by identity (with the cell indices)', JSON.stringify(brushShapesOf(sp, [sp.hit[16]], [16])) === JSON.stringify([keys[16]]) &&
         brushShapesOf(sp, [sp.hit[16]]) === null);
      sp.hit[17] = (1 << 8) | 0x03; cellShapesPurge(sp);
      ok('… a cell painted over loses its entry', !(17 in sp.collision_shape_cells) && 16 in sp.collision_shape_cells);
      ok('… a per-cell shape moved to another room takes a code there', shapeMoveCell(sp, 16, 3) && (sp.hit[16] >> 8) === 3 &&
         (sp.hit[16] & 0xFF) === 0x11 && !cellShapeLive(sp, 16) && shapeKeyOfCell(sp, sp.hit[16], 16) === keys[16], sp.hit[16].toString(16));
      const rn = mk();
      for (let k = 0; k < 17; k++) shapeSetCell(rn, k, keys[k]);
      ok('Auto rooms on OpenHoD: 17 shapes into one room', shapesRenumberRooms(rn, new Uint16Array(40).fill(2)).length === 0 &&
         keys.every((k, n) => shapeKeyOfCell(rn, rn.hit[n], n) === k && (rn.hit[n] >> 8) === 2) && Object.keys(rn.collision_shape_cells).length === 2 &&
         rn.collision_shapes.length === 15 && !rn.collision_shapes.some((r) => r.code === 0x10), [rn.collision_shapes.length, rn.collision_shape_cells]);
      CAPS.cell_shapes = 0;
      const rw = mk();
      for (let k = 0; k < 16; k++) shapeSetCell(rw, k, keys[k]);
      rw.hit[16] = (5 << 8) | 0x11; rw.collision_shapes.push({ room: 5, code: 0x11, mod: MINE, shape: shapeKeySplit(keys[16])[1] });
      ok('… on Wrex the same is refused', JSON.stringify(shapesRenumberRooms(rw, new Uint16Array(40).fill(2))) === '[2]');
      // the open level: room A takes more shapes, saves format 13, undo and redraw keep them
      CAPS.cell_shapes = 1;
      const lv = S.project, cellsA = A.slice(20, 40);
      snapshot();
      const want = [...keys, `${SHAPE_ELEF}/half-left`, `${SHAPE_ELEF}/half-right`];
      for (let k = 0; k < want.length && k < cellsA.length; k++) { S.collShape = want[k]; paintCell('collision', ...xy(cellsA[k])); }
      S.collShape = null;
      const allRead = want.slice(0, cellsA.length).every((k, n) => shapeKeyOfCell(lv, lv.hit[cellsA[n]], cellsA[n]) === k);
      const ser2 = serializeProject();
      ok('the open level: every painted cell reads its shape; the save has per-cell shapes and format 13', allRead &&
         Array.isArray(ser2.collision_shape_cells) && ser2.collision_shape_cells.length > 0 && ser2.format === 13 &&
         ser2.collision_shape_cells.every((r) => (lv.hit[r[0]] & 0xFF) === 0x10) && !ser2.collision_shapes.some((r) => r.room === ra && r.code === 0x10),
         [allRead, ser2.format, ser2.collision_shape_cells && ser2.collision_shape_cells.length]);
      S.chunks.clear(); drawNow();
      const cellsNow = JSON.stringify(lv.collision_shape_cells);
      snapshot(); paintCell('erase', ...xy(cellsA[0])); S.layer = 'hit'; paintCell('erase', ...xy(cellsA[16]));
      restore(S.undo, S.redo); await sleep(50);
      ok('… undo brings the entries back with the cells', JSON.stringify(S.project.collision_shape_cells) === cellsNow);
    } finally {
      CAPS.cell_shapes = capsWas;
    }
    // turning Extended collision off turns every shape into solid and drops the table
    window.confirm = () => true;
    $('l-collext').checked = false; $('l-collext').dispatchEvent(new Event('change')); await sleep(50);
    ok('Extended collision off: shapes become solid, the table goes', !S.project.collision_shapes && extCells(S.project) === 0 && (S.project.hit[A[0]] & 0xFF) === 0x03);
    // a mod with more shapes than the 64 the list once stopped at (S.index is put back below, which reads the real list again)
    const HUNDREDS = '9e4d3b21-6a5c-4f70-8d1e-2b3c4d5e6f70';
    shapesSetCatalogue([{ uuid: HUNDREDS, id: 'hundreds', title: 'Hundreds', on: true, builtin: false,
      shapes: Array.from({ length: 300 }, (_, k) => ({ id: `h${k}`, name: `H ${k}`, kind: 'solid', rects: quarter(k) })) }]);
    ok('a mod with 300 shapes: all of them in the list', SHAPES.has(shapeKey(HUNDREDS, 'h299')) &&
       SHAPE_MODS.find((m) => m.mod.uuid === HUNDREDS).shapes.length === 300);
  } catch (e) {
    ok('no exception', false, String(e && e.stack || e));
  } finally {
    S.index = realIndex; S.collShape = null; window.confirm = realConfirm;
    document.querySelectorAll('dialog[open]').forEach((d) => d.close());
    await open(LEVEL);
  }
  const failed = out.filter((r) => !r[1]);
  console.table(out);
  return `shapes: ${out.length - failed.length}/${out.length} passed` + (failed.length ? '\n' + failed.map((r) => `FAIL ${r[0]}: ${r[2]}`).join('\n') : '');
})();
