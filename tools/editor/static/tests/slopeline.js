// The slope line tool (Collision layer, S): two clicks on cell corners, and the slope pieces that follow the line.
// Run on a freshly loaded editor page (needs the level suite_ch1, which tests/testlevel.js copies from Chapter 1):
//   await (await fetch('/static/tests/slopeline.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
// It changes the level only in memory and reloads it from disk at the end, unsaved; it puts the tool's options back.
(async () => {
  const LEVEL = await (await fetch('/static/tests/testlevel.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t));   // (Chapter 1, copied from this PC's game files)
  const out = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail)]);
  const sleep = async (ms) => { await new Promise((r) => setTimeout(r, ms)); if (S.project) drawNow(); };
  const open = async (name) => {
    S.dirty = false; S.edits = 0;
    const sel = $('sel-project'); sel.value = name; await openNamed(name);   // (awaited: the page may have opened it already)
    for (let k = 0; k < 100 && !(S.project && S.project.name === name && S.savedAs === name); k++) await sleep(100);
    await sleep(300);
  };
  const was = { ceil: $('sl-ceil').checked, water: $('sl-water').checked, fill: $('sl-fill').checked, oneway: $('sl-oneway').checked, player: $('sl-player').checked };
  const hexes = (r) => r.cells.map((c) => c[1] + ':' + c[2].toString(16)).join(' ');
  // The line a set of cells makes: its height at each cell's left and right edge (px), cell by cell from the left.
  // It must start at the start corner, end at the end corner and never jump.
  const unbroken = (r, ax, ay, bx, by, ceil) => {
    const line = r.cells.filter((c) => true).slice(0, r.cells.length);
    const byX = new Map();
    for (const [x, y, v] of line) if (!byX.has(x)) byX.set(x, [y, v]);   // (the line cell of each column comes first)
    let prev = null;
    const [lx, ly, rx, ry] = ax < bx ? [ax, ay, bx, by] : [bx, by, ax, ay];
    for (let x = lx; x < rx; x++) {
      const e = byX.get(x);
      if (!e) return `no cell in column ${x}`;
      const [y, v] = e, s = SLOPE[v];
      const yl = s ? y * CELL + s.yl : (ceil ? (y + 1) * CELL : y * CELL), yr = s ? y * CELL + s.yr : yl;
      if (s && s.ceil !== !!ceil) return `wrong side at ${x}`;
      if (prev === null && yl !== ly * CELL) return `starts at ${yl}, not ${ly * CELL}`;
      if (prev !== null && yl !== prev) return `jumps at column ${x}: ${prev} → ${yl}`;
      prev = yr;
    }
    if (prev !== ry * CELL) return `ends at ${prev}, not ${ry * CELL}`;
    return '';
  };
  try {
    document.querySelectorAll('dialog[open]').forEach((d) => d.close());
    await open(LEVEL);
    // pieces: the codes the game's stages use, left to right
    ok('piece codes: floors down over 1, 2, 4 cells', slopeCode(1, 0, false, false, false) === 0x41 && [0, 1].map((c) => slopeCode(2, c, false, false, false)).join() === '129,161' &&
       [0, 1, 2, 3].map((c) => slopeCode(4, c, false, false, false)).join() === [0xC1, 0xD1, 0xE1, 0xF1].join());
    ok('… up: 0x45, 0xA5 0x85, 0xF5 0xE5 0xD5 0xC5', slopeCode(1, 0, true, false, false) === 0x45 && [0, 1].map((c) => slopeCode(2, c, true, false, false)).join() === [0xA5, 0x85].join() &&
       [0, 1, 2, 3].map((c) => slopeCode(4, c, true, false, false)).join() === [0xF5, 0xE5, 0xD5, 0xC5].join());
    ok('… ceilings +2, water +8', slopeCode(1, 0, false, true, false) === 0x43 && slopeCode(2, 1, true, true, true) === 0x8F);
    ok('every piece code is a known slope with the right shape', [1, 2, 4].every((n) => [...Array(n).keys()].every((c) => [false, true].every((rise) => [false, true].every((ceil) => {
      const s = SLOPE[slopeCode(n, c, rise, ceil, false)]; return s && s.n === n && s.col === c && s.rise === rise && s.ceil === ceil;
    })))));

    // the lines
    let r = slopeLine(0, 0, 4, 4, {});
    ok('4 across, 4 down: four 45° pieces', hexes(r) === '0:41 1:41 2:41 3:41', hexes(r));
    r = slopeLine(0, 0, 4, 2, {});
    ok('4 across, 2 down: two 2-cell slopes', hexes(r) === '0:81 0:a1 1:81 1:a1', hexes(r));
    r = slopeLine(0, 0, 8, 2, {});
    ok('8 across, 2 down: two 4-cell slopes', hexes(r) === '0:c1 0:d1 0:e1 0:f1 1:c1 1:d1 1:e1 1:f1', hexes(r));
    r = slopeLine(0, 4, 4, 2, {});
    ok('going up: 0xA5 0x85 a row higher each time', hexes(r) === '3:a5 3:85 2:a5 2:85', hexes(r));
    const back = slopeLine(4, 2, 0, 4, {});
    ok('clicked right to left: the same cells, ending at the clicked corner', hexes(back) === hexes(r) && back.end.join() === '0,4');
    r = slopeLine(0, 0, 6, 2, {});
    ok('6 across, 2 down: a 4-cell and a 2-cell slope (1 in 3)', r.count[4] === 1 && r.count[2] === 1 && !r.count.flat, r.count);
    r = slopeLine(0, 0, 11, 4, {});
    ok('11 across, 4 down: 4-cell and 2-cell slopes, no flat bumps', !r.count.flat && r.count[4] + r.count[2] + r.count[1] === 4, r.count);
    r = slopeLine(0, 0, 7, 4, {});
    ok('7 across, 4 down: 45° and 2-cell slopes, no flats', !r.count.flat && !r.count[4] && r.count[2] === 3 && r.count[1] === 1, r.count);
    r = slopeLine(0, 0, 15, 4, {});
    ok('15 across, 4 down (no mix of pieces makes 15): one flat cell', r.count.flat === 1 && r.count[4] + r.count[2] + r.count[1] === 4, r.count);
    r = slopeLine(0, 0, 10, 1, {});
    ok('10 across, 1 down: one 4-cell slope and flat solid cells', r.count[4] === 1 && r.count.flat === 6 && r.cells.filter((c) => c[2] === 3).length === 6, r.count);
    r = slopeLine(0, 0, 3, 3, { ceil: true });
    ok('ceilings: 0x43 pieces', hexes(r) === '0:43 1:43 2:43', hexes(r));
    r = slopeLine(0, 0, 2, 5, {});
    ok('steeper than 45°: drawn at 45°, ending 3 rows short', r.steep && r.end.join() === '2,2' && hexes(r) === '0:41 1:41', hexes(r));
    r = slopeLine(0, 0, 8, 2, { water: true });
    ok('a water floor: 4-cell pieces too (tried in game), water codes, all in the collision list', r.count[4] === 2 && !r.count.flat &&
       r.cells.every((c) => SLOPE[c[2]].water && COLLISION.some((e) => e[0] === c[2])), hexes(r));
    r = slopeLine(0, 0, 8, 2, { water: true, ceil: true });
    ok('a water ceiling: no 4-cell pieces (untried in game), water codes', !r.count[4] && r.cells.filter((c) => c[2] !== 3).every((c) => SLOPE[c[2]].water && SLOPE[c[2]].ceil) && r.count[2] === 2 && r.count.flat === 4, r.count);
    r = slopeLine(0, 0, 4, 2, { fill: true });
    ok('fill to the low end: a solid wedge under the slope', r.cells.filter((c) => c[2] === 3).map((c) => c[0] + ',' + c[1]).sort().join(' ') === '0,1 1,1', hexes(r));
    r = slopeLine(0, 2, 4, 0, { ceil: true, fill: true });
    ok('… and over a ceiling, up to its high end', r.cells.filter((c) => c[2] === 3).map((c) => c[0] + ',' + c[1]).sort().join(' ') === '0,0 1,0', hexes(r));
    // one-way stairs: floor pieces only (no ceiling bit), nothing filled, flat cells jump-through ledges
    r = slopeLine(0, 0, 4, 4, { oneway: true, ceil: true, fill: true });
    ok('one-way stairs down: 45° floor pieces only, no fill', hexes(r) === '0:41 1:41 2:41 3:41', hexes(r));
    r = slopeLine(0, 4, 4, 0, { oneway: true });
    ok('… and up: 0x45', hexes(r) === '3:45 2:45 1:45 0:45', hexes(r));
    r = slopeLine(0, 0, 15, 2, { oneway: true });
    ok('… a gentle one-way line: its flat cells are 0x01, never solid', r.count.flat > 0 && r.cells.every((c) => c[2] === 0x01 || (SLOPE[c[2]] && !SLOPE[c[2]].ceil)), hexes(r));
    r = slopeLine(0, 0, 15, 2, { oneway: true, water: true });
    ok('… in water: flat cells 0x09', r.cells.filter((c) => !SLOPE[c[2]]).every((c) => c[2] === 0x09), hexes(r));
    ok('no one-way line has a code with the wall/ceiling bit', [[0, 0, 7, 3], [0, 3, 9, 0], [2, 2, 20, 5], [5, 0, 0, 5]].every(([a, b, c, d]) =>
      slopeLine(a, b, c, d, { oneway: true, fill: true }).cells.every((e) => !(e[2] & 2))));
    // every line is unbroken from corner to corner
    let bad = '';
    for (let n = 0; n < 400 && !bad; n++) {
      const ax = (Math.random() * 30) | 0, ay = (Math.random() * 20) | 0, bx = (Math.random() * 30) | 0, by = (Math.random() * 20) | 0;
      if (ax === bx) continue;
      for (const o of [{}, { ceil: true }, { water: true }, { ceil: true, water: true }, { oneway: true }, { oneway: true, water: true }]) {
        const q = slopeLine(ax, ay, bx, by, o);
        const why = unbroken(q, ax, ay, q.end[0], q.end[1], o.ceil);
        if (why) { bad = `${ax},${ay} → ${bx},${by} ${JSON.stringify(o)}: ${why}`; break; }
        if (!q.steep && q.end.join() !== bx + ',' + by) { bad = `${ax},${ay} → ${bx},${by}: ends at ${q.end}`; break; }
        const short = o.water && o.ceil;   // (a water ceiling: pieces over 1 or 2 cells only)
        const need = Math.max(0, q.W - (short ? 2 : 4) * q.H) || (!short && q.H && q.W === 4 * q.H - 1 ? 1 : 0);   // (4n - 1 cells: one flat)
        if (q.count.flat !== need) { bad = `${ax},${ay} → ${bx},${by} ${JSON.stringify(o)}: ${q.count.flat} flat cells`; break; }
        const odd = q.cells.find((c) => !COLLISION.some((e) => e[0] === c[2]));   // (only codes the collision list has)
        if (odd) { bad = `${ax},${ay} → ${bx},${by} ${JSON.stringify(o)}: code 0x${odd[2].toString(16)} is not in the collision list`; break; }
      }
    }
    ok('400 random lines (floor, ceiling, water) are unbroken from corner to corner, with only the flat cells they need', !bad, bad);

    // the tool
    setLayer('hit');
    const btn = document.querySelector('#toolbar [data-tool="slope"]');
    ok('the tool is in the toolbar on the Collision layer', btn && !btn.classList.contains('hidden'));
    setLayer('fg');
    document.body.dispatchEvent(new KeyboardEvent('keydown', { key: 's', code: 'KeyS', bubbles: true }));
    ok('S picks it (and the Collision layer)', S.tool === 'slope' && S.layer === 'hit');
    const p = S.project, W = p.width, at = (x, y) => y * W + x, X = 6, Y = 6;
    for (let y = Y; y < Y + 3; y++) for (let x = X; x < X + 5; x++) p.hit[at(x, y)] = (p.hit[at(x, y)] & 0xFF) | (7 << 8);   // (room 7 there: it must stay)
    const old = [...Array(4).keys()].map((k) => p.hit[at(X + k, Y)]);
    $('sl-floor').checked = true; $('sl-water').checked = false; $('sl-fill').checked = false;
    const u0 = S.undo.length;
    slopeClick({ x: X * CELL + 3, y: Y * CELL - 2 });   // (snaps to the corner X, Y)
    ok('a first click sets the start (the nearest corner)', S.slopeFrom && S.slopeFrom.join() === `${X},${Y}` && S.undo.length === u0);
    slopeClick({ x: (X + 4) * CELL - 1, y: (Y + 2) * CELL + 4 });
    ok('a second click draws the slope (one undo step)', [0xA1, 0x81].length && p.hit[at(X, Y)] % 256 === 0x81 && p.hit[at(X + 1, Y)] % 256 === 0xA1 && p.hit[at(X + 2, Y + 1)] % 256 === 0x81 && S.undo.length === u0 + 1,
       [p.hit[at(X, Y)] & 255, p.hit[at(X + 1, Y)] & 255]);
    ok('… keeping the room numbers', [[X, Y], [X + 1, Y], [X + 2, Y + 1], [X + 3, Y + 1]].every(([x, y]) => (p.hit[at(x, y)] >> 8) === 7));
    ok('… and goes on from its end', S.slopeFrom.join() === `${X + 4},${Y + 2}` && /Slope drawn/.test($('status').textContent), $('status').textContent);
    const uS = S.undo.length;
    slopeClick({ x: (X + 4) * CELL + 2, y: (Y + 2) * CELL - 3 });
    ok('a click on the start (a double-click) stops the line, keeping the message', !S.slopeFrom && S.undo.length === uS && /Slope drawn/.test($('status').textContent) && /Line ended/.test($('status').textContent), $('status').textContent);
    // a steep line ends short of the click: the double-click's second press stops it too
    S.slopeFrom = [X + 10, Y];
    slopeClick({ x: (X + 12) * CELL, y: (Y + 6) * CELL }, 1);
    const steepMsg = $('status').textContent, uD = S.undo.length;
    slopeClick({ x: (X + 12) * CELL, y: (Y + 6) * CELL }, 2);
    ok('double-click at the end of a steep line stops it, keeping its "rows short" message', !S.slopeFrom && S.undo.length === uD && /short/.test(steepMsg) && /short\).*Line ended/.test($('status').textContent), $('status').textContent);
    $('btn-undo').click(); await sleep(30);
    S.slopeFrom = [X + 10, Y];
    slopeClick({ x: (X + 12) * CELL, y: (Y + 6) * CELL }, 1);
    const uL = S.undo.length;
    slopeClick({ x: (X + 12) * CELL, y: (Y + 6) * CELL }, 1);
    ok('… a later single click there does not stop the line (straight down from its end: refused for width)', S.undo.length === uL && !!S.slopeFrom && /width/.test($('status').textContent), $('status').textContent);
    $('btn-undo').click(); await sleep(30);
    S.slopeFrom = [X + 4, Y + 2];
    slopeClick({ x: (X + 5) * CELL + 9, y: (Y + 2) * CELL }, 2);   // (zoomed out: the second press rounds to the next corner)
    ok('… and when zoomed out the second press may round to the next corner: it still stops', !S.slopeFrom && S.undo.length === uL - 1, S.undo.length + ' ' + uL);
    S.slopeFrom = [X + 4, Y + 2];
    document.body.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
    ok('Esc stops the line (the tool stays)', !S.slopeFrom && S.tool === 'slope');
    $('btn-undo').click(); await sleep(30);
    ok('undo takes the slope away', S.project.hit[at(X, Y)] === old[0]);
    // the Stairs (one-way) option: floor pieces, the cells under them left as they were even with fill on
    const extWas = p.collision_ext;
    delete p.collision_ext; renderCollisionList();
    ok('Stairs (one-way) is hidden with Extended collision off (Enhanced Level Editor Features)', $('sl-oneway-row').classList.contains('hidden'));
    $('sl-oneway').checked = true;
    ok('… and a checked Stairs radio does nothing then', !slopeOpts().oneway);
    p.collision_ext = true; renderCollisionList();
    ok('… shown with it on', !$('sl-oneway-row').classList.contains('hidden'));
    $('sl-oneway').checked = true; $('sl-fill').checked = true; delete p.oneway_stairs;
    const under = p.hit[at(X, Y + 1)], below = p.hit[at(X + 1, Y + 1)], uO = S.undo.length, old2 = p.hit[at(X, Y + 2)];
    S.slopeFrom = null;
    slopeClick({ x: X * CELL, y: (Y + 2) * CELL }); slopeClick({ x: (X + 2) * CELL, y: Y * CELL });
    ok('Stairs (one-way): 0x45 pieces going up, nothing filled under them', p.hit[at(X, Y + 1)] % 256 === 0x45 && p.hit[at(X + 1, Y)] % 256 === 0x45 &&
       p.hit[at(X + 1, Y + 1)] === below, [p.hit[at(X, Y + 1)] & 255, p.hit[at(X + 1, Y)] & 255, p.hit[at(X + 1, Y + 1)] & 255]);
    ok('… the level is marked as needing the game mod', p.oneway_stairs === true);
    S.slopeFrom = null;
    $('btn-undo').click(); await sleep(30);
    ok('… undo takes the stairs away (and the game mod need)', p.hit[at(X, Y + 1)] === under && S.undo.length === uO && !p.oneway_stairs);
    // Stairs (one-way, player only): Enhanced Level Editor Features' player-only shapes (docs/research/ONE_WAY_COLLISION.md §5)
    ok('Stairs (one-way, player only) is shown with Extended collision on (the mod lists the player-only shapes)',
       !$('sl-player-row').classList.contains('hidden') && !!shapeDef(slopePlayerKey(0x45)) && !!shapeDef(slopePlayerKey(0xfd)));
    ok('… and the player-only shapes are not listed under Shapes', !document.querySelector('#coll-list li[data-shape*="player-only"]'));
    $('sl-player').checked = true; $('sl-fill').checked = true;
    const room = p.hit[at(X, Y + 1)] >> 8, uP = S.undo.length, rowsP = (p.collision_shapes || []).length;
    S.slopeFrom = null;
    slopeClick({ x: X * CELL, y: (Y + 3) * CELL }); slopeClick({ x: (X + 4) * CELL, y: (Y + 1) * CELL });
    const keys = [0, 1, 2, 3].map((k) => shapeKeyOfCell(p, p.hit[at(X + k, Y + 2 - (k >> 1))]));
    ok('Stairs (player only) over 2 cells: each piece is its player-only shape, in the cells\' own room',
       keys.join() === [0xa5, 0x85, 0xa5, 0x85].map(slopePlayerKey).join() && [0, 1, 2, 3].every((k) => p.hit[at(X + k, Y + 2 - (k >> 1))] >> 8 === room), keys);
    ok('… two shape codes in the room, the level checks read the stock codes', (p.collision_shapes || []).length === rowsP + 2 &&
       shapeCheckCode(p, p.hit[at(X, Y + 2)]) === 0xa5 && shapeCheckCode(p, p.hit[at(X + 1, Y + 2)]) === 0x85, p.collision_shapes);
    ok('… no oneway_stairs mark (the shapes carry the game mod need)', !p.oneway_stairs);
    let drew = true;
    try { drawShapeCell(document.createElement('canvas').getContext('2d'), keys[0], 0, 0, 1); } catch (e) { drew = String(e); }
    ok('… drawn as the stock piece with a pink corner', drew === true && /ff4fd8/.test(shapeSwatch(keys[0])), drew);
    S.slopeFrom = null;
    $('btn-undo').click(); await sleep(30);
    ok('… undo takes them away', p.hit[at(X, Y + 2)] === old2 && S.undo.length === uP && (p.collision_shapes || []).length === rowsP);
    // a room with 16 custom shapes: nothing of the line is drawn, no undo step
    const fill16 = (p.collision_shapes || []).slice();
    const free = SHAPE_ALLOC.filter((c) => !fill16.some((r) => r.room === room && r.code === c));
    const saveHit = p.hit.slice();
    free.forEach((c, k) => { fill16.push({ room, code: c, mod: SHAPE_ELEF, shape: 'oneway-ceiling' }); p.hit[k] = (room << 8) | c; });
    p.collision_shapes = fill16;
    const before = p.hit.slice(), uF = S.undo.length;
    S.slopeFrom = null;
    slopeClick({ x: X * CELL, y: (Y + 3) * CELL }); slopeClick({ x: (X + 1) * CELL, y: (Y + 2) * CELL });
    if (onOpenHoD()) {   // (more than 16 shapes in a room: the ones past its codes are kept per cell)
      const c = at(X, Y + 2), drawn = shapeKeyOfCell(p, p.hit[c], c);
      ok('a full room: OpenHoD draws the player-only line all the same, one undo step', S.undo.length === uF + 1 && drawn && drawn !== `${SHAPE_ELEF}/oneway-ceiling` &&
         cellShapeLive(p, c) && !$('status').classList.contains('err'), [drawn, $('status').textContent]);
      delete p.collision_shape_cells;
    } else {
      ok('a full room: the player-only line is refused, nothing changed, no undo step', S.undo.length === uF && p.hit.every((v, i) => v === before[i]) &&
         $('status').classList.contains('err'), $('status').textContent);
    }
    p.hit = saveHit; p.collision_shapes = fill16.slice(0, rowsP); if (!p.collision_shapes.length) delete p.collision_shapes;
    S.slopeFrom = null;
    if (extWas) p.collision_ext = true; else delete p.collision_ext;
    renderCollisionList();
    $('sl-floor').checked = true; $('sl-fill').checked = false;
    S.locked.add('hit');
    slopeClick({ x: X * CELL, y: Y * CELL }); slopeClick({ x: (X + 2) * CELL, y: (Y + 2) * CELL });
    ok('a locked Collision layer is left alone', S.project.hit[at(X, Y)] === old[0] && /locked/.test($('status').textContent));
    S.locked.delete('hit'); S.slopeFrom = null;
    slopeClick({ x: X * CELL, y: Y * CELL }); slopeClick({ x: X * CELL, y: (Y + 3) * CELL });
    ok('straight up and down is refused (a slope needs width)', S.project.hit[at(X, Y)] === old[0] && $('status').classList.contains('err'));
    setTool('collision');
    ok('another tool forgets the start', !S.slopeFrom);
    // a line along the bottom edge has no cell inside the level: nothing changes
    setTool('slope');
    const u1 = S.undo.length;
    slopeClick({ x: 2 * CELL, y: S.project.height * CELL }); slopeClick({ x: 8 * CELL, y: S.project.height * CELL });
    ok('a line along the level\'s bottom edge: refused, no undo step', S.undo.length === u1 && $('status').classList.contains('err'), $('status').textContent);
    // undo and another level forget the start (it belongs to one level)
    S.slopeFrom = null;
    slopeClick({ x: X * CELL, y: Y * CELL }); slopeClick({ x: (X + 2) * CELL, y: (Y + 2) * CELL });
    ok('(a slope drawn, the line goes on)', !!S.slopeFrom);
    $('btn-undo').click(); await sleep(30);
    ok('undo forgets the start (it was the end of the slope undone), and says so', !S.slopeFrom && /next slope starts/.test($('status').textContent), $('status').textContent);
    slopeClick({ x: X * CELL, y: Y * CELL });
    await open(LEVEL);
    ok('opening a level forgets the start', !S.slopeFrom);
  } catch (err) {
    ok('exception', false, err.stack);
  } finally {
    $('sl-ceil').checked = was.ceil; $('sl-oneway').checked = was.oneway; $('sl-player').checked = was.player; $('sl-floor').checked = !was.ceil && !was.oneway && !was.player; $('sl-water').checked = was.water; $('sl-fill').checked = was.fill;
    S.locked.delete('hit');   // (a check that threw midway leaves nothing locked)
    S.slopeFrom = null; setLayer('fg'); setTool('stamp');
    S.dirty = false;
    await open(LEVEL);   // (throws the in-memory changes away)
    S.dirty = false;
  }
  return out;
})();
