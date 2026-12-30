// Placements in a level over 512 cells a side, and the level size limits. Run on a freshly loaded editor page:
//   await (await fetch('/static/tests/widewords.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
// The words' values are hodlib/stage.py's (x_word, y_word, g_word; tools/hodlib/test_wideplace.py holds that side).
// It changes levels only in memory and saves nothing.
(async () => {
  const LEVEL = await (await fetch('/static/tests/testlevel.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t));
  const out = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail)]);
  const eq = (step, got, want) => ok(step, JSON.stringify(got) === JSON.stringify(want), { got, want });
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  for (let k = 0; k < 200 && !S.ready; k++) await sleep(100);
  const keepCaps = Object.assign({}, CAPS), keepConfirm = window.confirm;
  try {
    window.confirm = () => true;
    document.querySelectorAll('dialog[open]').forEach((d) => d.close());

    // ---- the words (pixel, word), as stage.py makes them
    eq('x words', [[0, 0], [100, 1], [16383, 1], [16384, 0], [16384, 1], [32767, 1], [32768, 0], [65535, 1], [-32, 0]].map(([p, f]) => xWord(p, f)),
      [0, 201, 32767, 0x28000, 0x28001, 0x2FFFF, 0x30000, 0x3FFFF, 0xFFC0]);
    eq('y words', [[0, 0], [8191, 0x4000], [8192, 0], [8192, 0x8000], [16384, 0], [65535, 0xC000], [-32, 0x4000]].map(([p, g]) => yWord(p, g)),
      [0, 0x5FFF, 0x10000, 0x18000, 0x20000, 0x7DFFF, 0x7FE0]);
    eq('gimmick words', [0, 32767, 32768, 65535, -32].map(gWord), [0, 0x7FFF, 0x18000, 0x1FFFF, 0xFFE0]);
    const edge = [];
    for (const p of [0, 1, 8191, 8192, 16383, 16384, 32767, 32768, 40000, 65535]) {
      for (const f of [0, 1]) if (xPx(xWord(p, f)) !== p || (xWord(p, f) & 1) !== f) edge.push(['x', p, f]);
      for (const g of [0, 0x4000, 0x8000, 0xC000]) if (Y(yWord(p, g)) !== p || YC(yWord(p, g)) !== g) edge.push(['y', p, g]);
      if (GY(gWord(p)) !== p) edge.push(['g', p]);
    }
    for (const p of [-1, -32, -512]) if (xPx(xWord(p, 1)) !== p || Y(yWord(p, 0x4000)) !== p || GY(gWord(p)) !== p) edge.push(['neg', p]);
    eq('every word reads back as its pixel, facing and session bits', edge, []);
    eq('other session bits keep the place', [yGate(yWord(20000, 0x4000), 0x8000), yGate(yWord(20000, 0x4000), 0)], [yWord(20000, 0x8000), yWord(20000, 0)]);

    // ---- the size limits
    Object.assign(CAPS, { level_side: 512, level_cells: 512 * 512 });
    ok('an older game: 512 a side', !sizeOver(512, 512) && /512 cells a side/.test(sizeOver(513, 68)) && /newer OpenHoD/.test(sizeOver(513, 68)), sizeOver(513, 68));
    Object.assign(CAPS, { level_side: 4095, level_cells: 2048 * 2048 });
    ok('OpenHoD with wide placements: 4095 a side, 2048 x 2048 in all', !sizeOver(2048, 2048) && !sizeOver(4095, 1024) && sizeOver(4096, 68) &&
      /4,194,304/.test(sizeOver(2049, 2048)), sizeOver(2049, 2048));
    await openProject(newProject({ name: 'zz_wide', title: 'Wide', width: 160, height: 96 }));
    $('l-w').value = 2049; $('l-h').value = 2048; $('l-w').dispatchEvent(new Event('input'));
    ok('the number stands beside the fields, red when too large', $('l-size').textContent.startsWith('4,196,352 of 4,194,304 cells') && $('l-size').style.color, $('l-size').textContent);
    const undo0 = S.undo.length;
    resizeLevel();
    ok('too large: not resized, no undo step, and said', S.project.width === 160 && S.undo.length === undo0 && /Not resized/.test($('status').textContent), $('status').textContent);
    $('btn-new').click(); $('n-from').value = ''; newFromChanged(); $('n-w').value = 4095; $('n-h').value = 4095;
    document.querySelector('#dlg-new button[value=ok]').click(); await sleep(300);
    ok('New level: a size too large keeps the dialog open', $('dlg-new').open && S.project.width === 160 && $('n-size').style.color, $('n-size').textContent);
    $('dlg-new').close(); $('n-w').value = 160; $('n-h').value = 96;

    // ---- a level of 1100 x 2200 cells: 17600 x 35200 px
    setResizeAnchor(0); $('l-w').value = 1100; $('l-h').value = 2200; resizeLevel();
    const p = S.project, pl = place(), W = p.width * CELL, H = p.height * CELL;
    eq('resized past 512 cells', [p.width, p.height, p.fg.length], [1100, 2200, 1100 * 2200]);
    for (const l of ['enemies', 'gimmicks']) S.locked.delete(l);
    pl.players = [[xWord(100, 1), yWord(500, 0)]];
    pl.enemies = [{ name: 'zombi', x: xWord(100, 1), y: yWord(500, 0x4000), flags: 0, params: '0'.repeat(16) }];
    pl.spawners = [{ name: 'zombi', x1: 100, y1: 500, x2: 200, y2: 600, params: '0'.repeat(16), tail: '0'.repeat(16) }];
    pl.gimmicks = [{ name: 'magnetHook', x: 100, y: 500, flags: 0, params: wordsHex([120, 480]) }];
    const at = (k, i = 0) => posOf(getObj({ kind: k, i }), k);
    moveObj({ kind: 'player', i: 0 }, 17000, 34000); moveObj({ kind: 'enemy', i: 0 }, 17000, 34000);
    moveObj({ kind: 'spawner', i: 0 }, 17000, 34000); moveObj({ kind: 'gimmick', i: 0 }, 17000, 34000);
    eq('moved far: where each one stands', [at('player'), at('enemy'), at('spawner'), at('gimmick')],
      [{ x: 17000, y: 34000 }, { x: 17000, y: 34000 }, { x: 17000, y: 34000, x2: 17100, y2: 34100 }, { x: 17000, y: 34000 }]);
    eq('… facing, session and hook point go along', [pl.players[0][0] & 1, pl.enemies[0].x & 1, YC(pl.enemies[0].y), hexWords(pl.gimmicks[0].params)], [1, 1, 0x4000, [17020, 33980]]);
    eq('… the words the builder reads', [pl.enemies[0].x, pl.enemies[0].y, pl.gimmicks[0].y], [34001 + 0x20000, 0x40000 | 0x4000 | (34000 & 0x1FFF), 34000 + 0x10000]);
    ok('the map finds them there', (() => { const h = hitTest({ x: 17000, y: 33990 }); return !!h; })());
    const list = entities();
    ok('the map draws them there, co-op mark kept', list.every((e) => e.x === 17000 && e.y === 34000) && list.find((e) => e.kind === 'enemy').cond === 1, list.map((e) => [e.kind, e.x, e.y, e.cond]));

    // the inspector: a field at a time
    S.sel = { kind: 'enemy', i: 0 }; setLayer('enemies'); S.sel = { kind: 'enemy', i: 0 }; showProps();
    eq('the inspector shows plain pixels', [$('p-x').value, $('p-y').value], ['17000', '34000']);
    $('p-x').value = 16900; $('p-y').value = 35000; applyProps();
    eq('… and writes them', [at('enemy'), YC(place().enemies[0].y)], [{ x: 16900, y: 35000 }, 0x4000]);
    document.querySelector('#p-cond button[data-cond="2"]').click();
    eq('solo only: the place stays', [at('enemy'), YC(place().enemies[0].y)], [{ x: 16900, y: 35000 }, 0x8000]);
    document.querySelector('#p-facing button[data-face="0"]').click();
    eq('facing left: the place stays', [at('enemy'), place().enemies[0].x & 1], [{ x: 16900, y: 35000 }, 0]);
    duplicateOne('enemy', place().enemies[0]); duplicateOne('gimmick', place().gimmicks[0]); duplicateOne('spawner', place().spawners[0]);
    eq('duplicates stand 32 px to the right', [at('enemy', 1).x, at('gimmick', 1), at('spawner', 1).x], [16932, { x: 17032, y: 34000 }, 17032]);
    eq('its counterpart and rooms are read at the place', [survivalStarts(place().players)[0].map((v, i) => (i ? Y(v) : xPx(v)))], [[17000, 34000]]);

    // copy a far area and stamp it back near the start, then far again
    const c = copyObjects(place(), 1050, 2100, 50, 100, p.width, p.height), n0 = place().enemies.length;
    eq('copied relative to the corner', [xPx(c.enemies[0].x), Y(c.enemies[0].y), c.spawners[0].x1, Y(c.spawners[0].y1), GY(c.gimmicks[0].x), GY(c.gimmicks[0].y)],
      [16900 - 16800, 35000 - 33600, 17000 - 16800, 34000 - 33600, 200, 400]);
    ok('… as the game\'s own 16-bit words', c.enemies.every((e) => e.x <= 0xFFFF && e.y <= 0xFFFF) && c.gimmicks.every((g) => g.x <= 0xFFFF && g.y <= 0xFFFF));
    const brush = S.brush;
    S.brush = { w: 50, h: 100, ents: c };
    stampEntities(10, 10); stampEntities(1040, 2090);
    S.brush = brush;
    eq('stamped near', [at('enemy', n0), at('spawner', 2), at('gimmick', 2)], [{ x: 260, y: 1560 }, { x: 360, y: 560, x2: 460, y2: 660 }, { x: 360, y: 560 }]);
    eq('stamped far', [at('enemy', n0 + 2), YC(place().enemies[n0 + 2].y), at('spawner', 4), at('gimmick', 4), hexWords(place().gimmicks[4].params)],
      [{ x: 16740, y: 34840 }, 0x8000, { x: 16840, y: 33840, x2: 16940, y2: 33940 }, { x: 16840, y: 33840 }, [16860, 33820]]);

    // a saved area over 512 cells a side, with a far object: saved, read back, removed
    const NAME = 'zz widewords area', area = { w: 600, h: 1500, fg: new Uint32Array(600 * 1500), bg: new Uint32Array(600 * 1500), hit: new Uint32Array(600 * 1500).fill(3),
      useFg: true, useBg: true, useHit: true, useRooms: false, tilesets: [], ents: copyObjects(place(), 500, 700, 600, 1500, p.width, p.height) };
    const send = (b) => api('/api/prefab', { method: 'POST', body: JSON.stringify({ name: NAME, brush: b, objects: 1, thumb: prefabThumb(area), overwrite: true }) }).then(() => 'saved', (e) => e.message);
    const sent = await send(brushToJson(area));
    try {
      const back = sent === 'saved' ? brushFromJson((await (await fetch('/prefabs/' + encodeURIComponent(NAME) + '.json', { cache: 'no-store' })).json()).brush) : null;
      ok('an area of 600 x 1500 cells is saved and comes back whole', back && back.w === 600 && back.h === 1500 && back.hit.length === 900000 && back.hit[899999] === 3 &&
        back.ents.enemies.length > 0 && JSON.stringify(back.ents.enemies) === JSON.stringify(area.ents.enemies), sent);
      ok('… one over 4095 cells a side is refused with the limit', /4095/.test(await send(Object.assign(brushToJson(area), { w: 4096 }))));
    } finally { await api('/api/prefab/remove', { method: 'POST', body: JSON.stringify({ name: NAME }) }).catch(() => {}); }

    // boss rooms: a door and a boss past 32767 px
    p.hit.fill((7 << 8) >>> 0);
    place().gimmicks = [{ name: 'bossDoor', x: gWord(17000), y: gWord(34000), flags: 0, params: wordsHex([0, 0]) }];
    place().enemies = [{ name: 'zombi', x: xWord(17100, 1), y: yWord(34000, 0), flags: 0, params: '0'.repeat(16), boss: true }];
    const d = brDoorsIn(p, 7), e7 = brEnemiesIn(p, 7), m0 = p.normal;
    ok('a far door and boss are found in their room', d.length === 1 && d[0].room === 7 && e7.length === 1, { d, e7 });
    p.boss_rooms = cleanBossRooms([{ room: 7, end: 'clear', doors: d, bind: e7 }]);
    eq('… and kept with their words', [p.boss_rooms[0].doors[0], p.boss_rooms[0].bind[0]],
      [{ x: m0.gimmicks[0].x, y: m0.gimmicks[0].y, name: 'bossDoor' }, { x: m0.enemies[0].x, y: m0.enemies[0].y, name: 'zombi' }]);

    // resize: everything moves with the level, boss rooms too
    setResizeAnchor(8); $('l-w').value = 1110; $('l-h').value = 2240; resizeLevel();
    const q = S.project;
    eq('grown to the left and top: all 160 / 640 px further', [at('player'), at('enemy'), at('gimmick')], [{ x: 17160, y: 34640 }, { x: 17260, y: 34640 }, { x: 17160, y: 34640 }]);
    ok('… and the boss room still knows them', q.boss_rooms[0].doors[0].x === q.normal.gimmicks[0].x && q.boss_rooms[0].doors[0].y === q.normal.gimmicks[0].y &&
      q.boss_rooms[0].bind[0].x === q.normal.enemies[0].x && q.boss_rooms[0].bind[0].y === q.normal.enemies[0].y, q.boss_rooms);
    const saved = JSON.parse(JSON.stringify({ normal: q.normal, hard: q.hard, width: q.width, height: q.height, boss_rooms: q.boss_rooms,
      music_zones: [{ x: 17000, y: 34000, w: 400, h: 300, cue: 'BGM_1_1' }, { x: 65400, y: 0, w: 200, h: 10, cue: 'BGM_1_1' }] }));
    sanitizeProject(saved);
    eq('a saved level keeps the words', [saved.normal.enemies[0].y, saved.normal.gimmicks[0].y], [q.normal.enemies[0].y, q.normal.gimmicks[0].y]);
    eq('… and a far music zone, not one past 65536 px', saved.music_zones, [{ x: 17000, y: 34000, w: 400, h: 300, cue: 'BGM_1_1' }]);
    q.far_image = 'projects/assets/x.png';
    ok('the level check: a far picture of its own is fine in a level this large', !validate().some((t) => /far background/.test(t)));
    {   // drawn as the build makes it: 1920 x 1080, this one's 960 px of width twice, over the whole map
      const far = S.far, pic = document.createElement('canvas'), c = document.createElement('canvas'), g = c.getContext('2d'), was = [q.far_image, q.far_fit];
      pic.width = 8; pic.height = 9; pic.getContext('2d').fillStyle = '#f00'; pic.getContext('2d').fillRect(0, 0, 4, 9);
      c.width = 400; c.height = 100;
      S.far = pic; q.far_image = 'x.png'; q.far_fit = 'tile'; g.imageSmoothingEnabled = false;
      drawFar(g, q, 400, 100);
      eq('… and the map shows it so', [50, 150, 250, 350].map((x) => g.getImageData(x, 50, 1, 1).data[0]), [255, 0, 255, 0]);
      S.far = far; [q.far_image, q.far_fit] = was;
    }
    delete q.far_image;
    CAPS.level_side = 512; CAPS.level_cells = 512 * 512;
    ok('the level check: too large for an older game', validate().some((t) => /512 cells a side.*refuse/.test(t)), validate());
    setResizeAnchor(0); $('l-w').value = 160; $('l-h').value = 96; resizeLevel();
    eq('shrunk to the top left: pulled inside, plain words again', [at('player'), S.project.normal.enemies[0].x <= 0xFFFF, S.project.normal.gimmicks[0].y], [{ x: 2559, y: 1535 }, true, 1535]);

    // ---- a level of at most 512 cells: the game's own words, untouched by a move to the same place, a copy and a stamp
    const load = async () => (await (await fetch('/api/project?name=' + LEVEL)).json());
    await openProject(await load(), { name: LEVEL, id: null });
    const before = JSON.stringify(S.project.normal), wrong = [];
    for (const k of ['player', 'enemy', 'spawner', 'gimmick']) listOf(k).forEach((o, i) => {
      const a = posOf(o, k);
      if (a.x >= 0 && a.y >= 0 && (o.x || o.y || k !== 'gimmick') && a.x < S.project.width * CELL && a.y < S.project.height * CELL) moveObj({ kind: k, i }, a.x, a.y);
    });
    if (JSON.stringify(S.project.normal) !== before) wrong.push('move');
    const cc = copyObjects(S.project.normal, 0, 0, S.project.width, S.project.height, S.project.width, S.project.height);
    cc.enemies.forEach((e, i) => { const o = S.project.normal.enemies.find((v) => v.x === e.x && v.y === e.y && v.name === e.name); if (!o) wrong.push('copy ' + i); });
    eq('Chapter 1: every word the same after a move to its own place and a whole copy', wrong, []);
  } catch (er) {
    ok('no exception', false, String(er && er.stack || er).slice(0, 600));
  } finally {
    Object.assign(CAPS, keepCaps);
    S.dirty = false; S.edits = 0; S.sel = null;
    window.confirm = keepConfirm;
  }
  return out;
})();
