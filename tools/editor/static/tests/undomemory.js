// Undo steps that keep only what changed, and the limit on drawn map pieces (B-le-large-level-memory). Random edits through
// the editor's own functions; a full copy of the level is kept beside every undo step, and after each undo and redo the
// level must equal it. Pieces: what is shown from kept pieces must equal a fresh drawing. Run on a freshly loaded editor
// page (needs the level suite_ch1, which tests/testlevel.js copies from Chapter 1):
//   await (await fetch('/static/tests/undomemory.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
// Nothing is saved. window.UNDO_SEED: another seed than 1.
(async () => {
  const LEVEL = await (await fetch('/static/tests/testlevel.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t));
  const out = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail)]);
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const open = async (name) => {
    S.dirty = false; S.edits = 0;
    $('sel-project').value = name; await openNamed(name);
    for (let k = 0; k < 100 && !(S.project && S.project.name === name && S.savedAs === name); k++) await sleep(100);
    await sleep(300);
  };
  let seed = window.UNDO_SEED || 1;
  const rnd = (n) => { seed = (Math.imul(seed, 1103515245) + 12345) >>> 0; return Math.floor(seed / 4294967296 * n); };
  const eq = (a, b) => { if (a.length !== b.length) return false; for (let i = 0; i < a.length; i++) if (a[i] !== b[i]) return false; return true; };
  const full = () => { const p = S.project; return { w: p.width, h: p.height, fg: p.fg.slice(), bg: p.bg.slice(), hit: p.hit.slice(), room: S.roomValue,
    text: JSON.stringify([p.normal, p.hard, p.survival || null, p.survival_hard || null, p.prefabs || [], settingsOf(p)]) }; };
  const diff = (m) => { const n = full(); return ['w', 'h', 'room', 'text'].filter((k) => n[k] !== m[k]).concat(['fg', 'bg', 'hit'].filter((k) => !eq(n[k], m[k]) || !(S.project[k] instanceof Uint32Array))); };
  const sprites = drawEntities;   // (they move: left out of the pictures that are compared)
  const shot = () => { drawEntities = () => {}; try { drawNow(); } finally { drawEntities = sprites; } return vctx.getImageData(0, 0, view.width, view.height).data; };   // eslint-disable-line no-global-assign
  const asFresh = () => { drawNow(); const a = shot();   // (drawn once before: an overlay's text may settle; kept pieces stay kept)
    S.chunks.clear(); return eq(a, shot()); };
  const at = (x, y, z) => { S.zoom = z; S.ox = x * CELL; S.oy = y * CELL; };

  // The old way, beside the editor's: a full copy at every snapshot() and restore(), whoever calls them.
  const real = { snapshot, restore }, U = [], R = [], wrong = [];
  let action = '', checks = 0;
  snapshot = function () { real.snapshot(); U.push(full()); if (U.length > 60) U.shift(); R.length = 0; };   // eslint-disable-line no-global-assign
  restore = function (from, to) {   // eslint-disable-line no-global-assign
    const undo = from === S.undo, mf = undo ? U : R, mt = undo ? R : U;
    if (!from.length) { real.restore(from, to); return; }
    mt.push(full());
    real.restore(from, to);
    const d = diff(mf.pop()); checks++;
    if (d.length && wrong.length < 5) wrong.push(`${undo ? 'undo' : 'redo'} ${checks} after ${action}: ${d}`);
  };
  const undo = () => restore(S.undo, S.redo), redo = () => restore(S.redo, S.undo);
  const keepBrush = S.brush, keepConfirm = window.confirm;
  for (let k = 0; k < 200 && !S.ready; k++) await sleep(100);
  try {
    window.confirm = () => true;
    document.querySelectorAll('dialog[open]').forEach((d) => d.close());
    await open(LEVEL);
    for (const l of ['bg', 'fg', 'hit', 'rooms']) S.locked.delete(l);
    const cell = () => [rnd(S.project.width), rnd(S.project.height)];
    const area = () => { const [x, y] = cell(); S.area = { x0: x, y0: y, x1: Math.min(S.project.width - 1, x + rnd(45)), y1: Math.min(S.project.height - 1, y + rnd(45)) }; };
    const parts = () => { for (const l of ['fg', 'bg', 'hit', 'rooms', 'objects']) { const b = $('area-' + l); if (b) b.checked = rnd(4) > 0; } };
    const ACTS = {
      paint() { S.layer = ['fg', 'bg', 'hit'][rnd(3)]; snapshot(); for (let k = 0; k < 12; k++) paintCell(rnd(2) ? 'erase' : 'collision', ...cell()); },
      room() { S.layer = 'rooms'; S.roomValue = 1 + rnd(300); snapshot(); const [x, y] = cell(); for (let k = 0; k < 6; k++) if (x + k < S.project.width) paintCell('room', x + k, y); },
      copypaste() { area(); parts(); areaCopy(false); if (!S.clipboard) return; areaPaste(); if (!S.brush) return; snapshot(); const [x, y] = cell(); applyBrushAt(x, y); stampEntities(x, y); },
      cut() { area(); areaCopy(true); },
      swap() { area(); areaSwapLayers(); },
      remove() { area(); areaDelete(); },
      resize() { S.resizeAnchor = rnd(9); $('l-w').value = Math.max(MIN_W, S.project.width + rnd(81) - 40); $('l-h').value = Math.max(MIN_H, S.project.height + rnd(61) - 30); resizeLevel(); },
      sameWidth() { S.resizeAnchor = rnd(9); $('l-w').value = S.project.width; $('l-h').value = S.project.height + 1 + rnd(20); resizeLevel(); },
      rooms() { autoRooms(); },
      object() { snapshot(); const l = place().enemies; if (l.length && rnd(2)) l.splice(rnd(l.length), 1); else l.push(Object.assign({}, l[0] || { name: 'zombi', flags: 0, params: '0'.repeat(16) }, { x: rnd(4000) << 1, y: rnd(2000) })); },
      settings() { snapshot(); S.project.title = 'T' + rnd(1000); S.project.time_limit_minutes = rnd(60); if (rnd(2)) delete S.project.bgm_boss; else S.project.bgm_boss = 'BGM_' + rnd(9); },
      survival() { snapshot(); if (S.project.survival) { delete S.project.survival; delete S.project.survival_hard; } else { S.project.survival = clone(S.project.normal); S.project.survival_hard = clone(S.project.hard); } },
      prefab() { snapshot(); (S.project.prefabs = S.project.prefabs || []).push({ id: newId(), key: 'stage00_00', prefab: 'x', layer: 'fg', x: rnd(50), y: rnd(50), w: 1, h: 1, tiles: [rnd(99)] }); },
      fill() { snapshot(); S.project[['fg', 'bg'][rnd(2)]].fill(rnd(2) ? 0 : (1 << 24) | rnd(500)); S.chunks.clear(); },
      refused() { snapshot(); S.undo.pop(); U.pop(); },   // (as a slope line a full room refuses)
      nothing() { snapshot(); },
    };
    const names = Object.keys(ACTS), ran = {};
    const where = []; let stale = 0, pictures = 0;
    for (let k = 0; k < 400; k++) {
      const r = rnd(10);
      if (r < 2) { for (let n = 1 + rnd(6); n--;) undo(); } else if (r < 3) { for (let n = 1 + rnd(6); n--;) redo(); }
      else { action = names[k % names.length]; const u = S.undo.length; ACTS[action](); if (S.undo.length !== u || u === 60) ran[action] = (ran[action] || 0) + 1; }
      if (S.undo.length !== U.length || S.redo.length !== R.length) { wrong.push(`${action}: ${S.undo.length}/${S.redo.length} steps, the copies ${U.length}/${R.length}`); break; }
      if (k % 10 === 0) { at(rnd(60), rnd(40), [1, 0.4, 0.15][rnd(3)]); pictures++; if (!asFresh()) { stale++; where.push(`${action || 'start'} at ${S.zoom}`); } }
    }
    ok('random edits: every undo and redo gives the level a full copy gives', !wrong.length && checks > 100, wrong.length ? wrong : checks + ' compared');
    ok('… every kind of action took part', names.filter((n) => n !== 'refused').every((n) => ran[n]), ran);
        ok('… the map shows the level (kept pieces like new ones)', !stale, `${stale} of ${pictures} differ ${where.join('; ')}`);
    for (let k = 0; k < 80; k++) ACTS[names[k % 12]]();
    const end = full(); wrong.length = 0;
    let n = 0, oldest = null;
    while (S.undo.length) { undo(); n++; }
    oldest = full();
    while (S.redo.length) redo();
    ok('60 steps at most; undo all, redo all: each step right, the end as before', !wrong.length && n === 60 && !diff(end).length, wrong.concat(n + ' steps', diff(end)));
    while (S.undo.length) undo();
    ok('… and undo all again gives the same start', !diff(oldest).length && !wrong.length, diff(oldest));
    undo(); ok('undo with nothing left changes nothing', !diff(oldest).length);

    // What a step holds: one painted cell is one block, not a copy
    U.length = R.length = 0; S.undo = []; S.redo = []; S.histLast = null;
    const p = S.project;
    for (let k = 0; k < 5; k++) { snapshot(); p.fg[p.width * 5 + 5] = (1 << 24) | (k + 1); }
    ok('a step that changed one cell holds one block', S.undo.slice(1, 4).every((s) => s.bytes < 4096 + 200 + s.fg.length * 8 + 1), S.undo.map((s) => s.bytes));
    ok('… and shares the rest with its neighbour', S.undo[1].bg === S.undo[2].bg && S.undo[1].normal === S.undo[2].normal && S.undo[1].fg.filter((b, i) => b !== S.undo[2].fg[i]).length === 1);

    // A large level: the byte limit drops the oldest steps; the nearest stays and is right
    await openProject(newProject({ name: 'undo_memory', title: 'x', width: 2048, height: 2048 }));
    U.length = R.length = 0;
    const q = S.project, noise = Uint32Array.from(q.fg, () => rnd(1 << 20));
    const paint = (k) => { for (let i = 0; i < noise.length; i++) { q.fg[i] = noise[i] + k; q.bg[i] = noise[i] ^ k; } };
    const held = () => [S.undo, S.redo].flat().reduce((a, s) => a + s.bytes, 0);
    let top = 0;
    snapshot = real.snapshot; restore = real.restore;   // eslint-disable-line no-global-assign
    for (let k = 1; k <= 15; k++) { snapshot(); paint(k); top = Math.max(top, held()); }
    const left = S.undo.length, want = q.fg.slice();
    ok('a level repainted whole 15 times: the oldest steps go at the byte limit', left > 5 && left < 15 && top <= UNDO_BYTES, `${left} steps, ${(top / 1048576).toFixed(0)} MB`);
    let good = true;
    for (let k = 14; S.undo.length; k--) { restore(S.undo, S.redo); top = Math.max(top, held()); const i = 12345 * k; good = good && q.fg[i] === noise[i] + k && q.bg[i] === (noise[i] ^ k) >>> 0; }
    const ahead = S.redo.length;
    while (S.redo.length) { restore(S.redo, S.undo); top = Math.max(top, held()); }
    ok('… the steps left undo and redo right, within the limit', good && top <= UNDO_BYTES && ahead >= left - 1, `${ahead} ahead of ${left}, ${(top / 1048576).toFixed(0)} MB`);
    ok('… the last state is back', ahead < left || eq(q.fg, want));

    // Drawn pieces of a large level
    S.undo = []; S.redo = []; S.histLast = null;
    q.fg.fill(0); q.bg.fill(0);
    q.tilesets = ['stage00_00']; await ensureAtlas('stage00_00');
    for (let y = 0; y < 2048; y++) for (let x = 0; x < 2048; x++) { if ((x ^ y) & 4) q.fg[y * 2048 + x] = (1 << 24) | (4900 + (x * 7 + y) % 60); if ((x + y) & 8) q.bg[y * 2048 + x] = ((1 << 24) | 0x800000 | (14700 + x % 60)) >>> 0; }
    S.chunks.clear();
    let over = 0, bad = [];
    const look = (x, y, z, what) => { at(x, y, z); drawNow(); over = Math.max(over, S.chunks.size); if (!asFresh()) bad.push(what); };
    for (let k = 0; k < 120; k++) { at((k * 97) % 1900, (k * 61) % 1900, 1); drawNow(); over = Math.max(over, S.chunks.size); }
    const a = (at(300, 300, 1), shot());
    for (let k = 0; k < 120; k++) { at((k * 97) % 1900, 900 + (k * 13) % 900, 0.5); drawNow(); }
    ok('a place scrolled away from looks the same on return', (at(300, 300, 1), eq(a, shot())));
    for (const z of [0.05, 0.08, 0.12, 0.2, 0.35, 0.6, 1, 2]) for (const [x, y] of [[0, 0], [513, 700], [1500, 1700]]) look(x, y, z, `${z} at ${x},${y}`);
    ok('pieces: never more than the limit, at every zoom', over > 100 && over <= PIECES_MAX, over);
    ok('… and as a new drawing', !bad.length, bad);
    bad = [];
    const mean = (c, x, y, n) => {   // a cell's colour and cover in a piece, weighted by cover
      const d = c.getContext('2d').getImageData(x * n, y * n, n, n).data, m = [0, 0, 0, 0];
      for (let i = 0; i < d.length; i += 4) { for (let j = 0; j < 3; j++) m[j] += d[i + j] * d[i + 3]; m[3] += d[i + 3]; }
      return [0, 1, 2].map((j) => (m[3] ? m[j] / m[3] : 0)).concat(m[3] / (n * n));
    };
    let solid = 0;
    for (let k = 1; k <= DETAIL_MAX; k++) for (let t = 0; t < 60; t++) for (const layer of ['fg', 'bg']) {
      const x = rnd(2048), y = rnd(2048), n = CHUNK << k;
      const A = mean(smallPiece(layer, k, Math.floor(x / n), Math.floor(y / n)), x % n, y % n, CELL >> k), B = mean(chunkCanvas(layer, Math.floor(x / CHUNK), Math.floor(y / CHUNK)), x % CHUNK, y % CHUNK, CELL);
      if (B[3] > 8) solid++;
      if (Math.abs(A[3] - B[3]) > 6 || (B[3] > 8 && [0, 1, 2].some((j) => Math.abs(A[j] - B[j]) > 8))) bad.push(`${layer} ${x},${y} detail ${k}: ${A.map(Math.round)} for ${B.map(Math.round)}`);
    }
    ok('a cell in the smaller pictures has its tile\'s colour', !bad.length && solid > 100, bad.length ? bad.slice(0, 4) : solid + ' cells with a tile');
    bad = [];
    for (const z of [0.05, 0.1, 0.2]) {   // edits with smaller pictures on the map
      at(400, 400, z); drawNow();   // (the edits lie inside the view at each zoom)
      const d = viewDetail(400, 400, Math.min(2047, 400 + view.width / z / CELL), Math.min(2047, 400 + view.height / z / CELL));
      for (let k = 0; k < 8; k++) {
        const x = 410 + rnd(200), y = 410 + rnd(120), before = shot();
        snapshot(); for (let v = y; v < y + 40; v++) for (let u = x; u < x + 40; u++) q.fg[v * 2048 + u] = k % 2 ? 0 : (1 << 24) | 4930;
        invalidate(x, y, x + 39, y + 39);
        if (eq(before, shot())) bad.push(`edit ${k} not shown at ${z}`);
        if (!asFresh()) bad.push(`edit ${k} at ${z}, detail ${d}`);
        if (k % 3 === 2) { restore(S.undo, S.redo); if (!asFresh()) bad.push(`undo ${k} at ${z}`); }
      }
      if (z === 0.05 && !d) bad.push('no smaller pictures at 0.05');
    }
    ok('edits and undo show in the smaller pictures too', !bad.length, bad);
  } catch (err) {
    ok('exception', false, err.stack);
  } finally {
    snapshot = real.snapshot; restore = real.restore;   // eslint-disable-line no-global-assign
    window.confirm = keepConfirm;
    S.brush = keepBrush; S.area = null; S.dirty = false;
    await open(LEVEL);   // (throws the in-memory changes away)
    S.dirty = false;
  }
  return out;
})();
