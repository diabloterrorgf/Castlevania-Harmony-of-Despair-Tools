// Boss AI areas (bossareas.js, Enemies > "Boss AI areas"): the boxes drawn for Menace (and Gergoth, Brauner, Dracula)
// sit where the HoD proxy maps them (hodproxy.cpp RoomScope, kLastW / kLastAi ...), and the view toggles on and off.
// Expected numbers are worked out by hand from the proxy's rule `room edge + (stock value - stock room edge)` (anchor
// L / B for Menace and Brauner, centre / span for Gergoth). Run on a freshly loaded editor page; made-up project and
// enemies, restored after:
//   await (await fetch('/static/tests/bossareas.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
(async () => {
  const out = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail)]);
  for (let k = 0; k < 200 && !S.ready; k++) await new Promise((r) => setTimeout(r, 100));
  const keepProject = S.project, keepCustom = customOf, keepMode = S.mode, keepZ = S.zoom, keepOx = S.ox, keepOy = S.oy;
  const tog = $('show-bossai'), keepTog = tog && tog.checked, keepLs = localStorageGet('hod-boss-ai-areas');
  const keepEn = $('show-enemies').checked;
  try {
    const kinds = { '@me': 'last', '@br': 'brau', '@dr': 'x1dr00', '@gg': 'fafni' };
    customOf = (n) => (kinds[n] ? { id: n.slice(1), base: kinds[n] } : null);
    // a level W x H cells with room 5 over cells [x0, x1) x [y0, y1)
    const level = (W, H, x0, x1, y0, y1) => {
      const p = newProject({ name: '__bossareas__', width: W, height: H });
      for (let y = y0; y < y1; y++) for (let x = x0; x < x1; x++) p.hit[y * W + x] = 5 << 8;
      return p;
    };
    const near = (a, b) => Math.abs(a - b) < 1e-3;
    const box = (s) => [s.x0, s.y0, s.x1, s.y1];
    const same = (a, b) => a.length === b.length && a.every((v, i) => near(v, b[i]));
    const shape = (a, l) => a.shapes.find((q) => q.label === l);
    const check = (a, l, want) => { const q = shape(a, l); ok(`${a.who} ${l} at ${want.join(', ')}`, q && same(box(q), want), q && box(q)); };

    // 1. A Menace copy in room x 800-3392, y 400-1728 (cells 50-211, 25-107): xl 800, floor rb 1728
    let p = level(240, 120, 50, 212, 25, 108);
    let a = bossAiAreas('@me', 1600, 1712, p);
    ok('Menace copy: mapped into his room', a && a.mapped && same(a.room, [800, 400, 3392, 1728]) && same(a.stock, [560, 656, 3152, 1984]), a);
    check(a, 'FLOOR', [800 + 10, 1728 - 184, 800 + 2370, 1728 + 16]);       // 570 / 1800 / 2930 words, 2000 mapped
    check(a, 'LEDGE', [800 - 10, 1728 - 734, 800 + 340, 1728 - 184]);       // 550,1250-900,1800
    check(a, 'UP-R', [800 + 1629, 1728 - 1714, 800 + 2065, 1728 - 1534]);   // 2189,270-2625,450
    check(a, 'UP-L', [800 + 900, 1728 - 1714, 800 + 1055, 1728 - 1534]);    // 1460,270-1615,450
    check(a, 'CLAMP', [800 + 490, 400, 800 + 2090, 1728]);                  // words 1050 / 2650, room top / bottom
    check(a, 'LEDGE PT', [800 + 490, 1728 - 624, 800 + 490, 1728 - 624]);   // 1050, 1360
    check(a, 'UP-R PT', [800 + 1850, 1728 - 1554, 800 + 1850, 1728 - 1554]); // 2410, 430
    check(a, 'UP-L PT', [800 + 980, 1728 - 1569, 800 + 980, 1728 - 1569]);  // 1540, 415
    ok('Menace: 8 shapes, as kLastAi', a.shapes.length === 8);

    // 2. A copy in a room at the stock place and size gets the stock values; a stock Menace keeps them anywhere
    const stockBoxes = { FLOOR: [570, 1800, 2930, 2000], LEDGE: [550, 1250, 900, 1800], 'UP-R': [2189, 270, 2625, 450],
      'UP-L': [1460, 270, 1615, 450], CLAMP: [1050, 656, 2650, 1984], 'LEDGE PT': [1050, 1360, 1050, 1360] };
    const p2 = level(240, 130, 35, 197, 41, 124);
    a = bossAiAreas('@me', 1600, 1970, p2);
    ok('Menace copy in the stock room: mapped, room = stock', a.mapped && same(a.room, [560, 656, 3152, 1984]), a.room);
    ok('... every box at its stock value', Object.entries(stockBoxes).every(([l, w]) => same(box(shape(a, l)), w)));
    a = bossAiAreas('last', 1600, 1712, p);
    ok('stock Menace: not mapped, stock values', !a.mapped && !a.copy && Object.entries(stockBoxes).every(([l, w]) => same(box(shape(a, l)), w)), a);
    a = bossAiAreas('@me', 10, 10, p);
    ok('Menace copy in no room: stock values', a && !a.mapped && a.copy && same(box(shape(a, 'FLOOR')), stockBoxes.FLOOR));
    a = bossAiAreas('@me', 1600, 400 - 20, p);   // (20 px above the room: found at y + 32, as copy_room)
    ok('Menace copy just above his room: found at y + 32', a.mapped && same(a.room, [800, 400, 3392, 1728]), a.room);

    // 3. Gergoth copy: room x 1600-2112, y 64-400, no walls: span = room; centre 1856 against the stock span's 3312
    let pg = level(160, 30, 100, 132, 4, 25);
    a = bossAiAreas('@gg', 1800, 384, pg);
    ok('Gergoth copy: span anchors', a.mapped && same(a.room, [1600, 64, 2112, 400]) && same(a.stock, [3088, 64, 3536, 400]), a);
    check(a, 'ATTACK', [1856 - 32, 64, 1856 + 48, 400]);   // 3280 / 3360 from the centre
    check(a, 'WALL L', [1600 + 12, 64, 1600 + 12, 400]);   // 3100 'L'
    check(a, 'WALL R', [2112 - 6, 64, 2112 - 6, 400]);     // 3530 'R'
    for (let y = 4; y < 25; y++) pg.hit[y * 160 + 120] |= 0x02;   // a wall column at x 1920-1936: span 1600-1920
    a = bossAiAreas('@gg', 1800, 384, pg);
    ok('Gergoth copy: a wall cuts his span', same([a.room[0], a.room[2]], [1600, 1920]), a.room);
    check(a, 'ATTACK', [1760 - 32, 64, 1760 + 48, 400]);

    // 4. Brauner copy: room x 160-832, y 160-352 (bottom-left anchors)
    a = bossAiAreas('@br', 400, 336, level(80, 30, 10, 52, 10, 22));
    check(a, 'INTRO', [160 + 17, 352 - 176, 160 + 656, 352 - 16]);
    check(a, 'CENTRE', [160 + 336.5, 352 - 96, 160 + 336.5, 352 - 96]);
    // 5. Dracula copy: the room's centre line
    a = bossAiAreas('@dr', 400, 336, level(80, 30, 10, 52, 10, 22));
    check(a, 'CENTRE', [496, 160, 496, 352]);
    ok('other enemies: none', bossAiAreas('zombie', 400, 336, p) === null);

    // 6. The view: drawn with the toggle on, nothing with it off or with the Enemies layer hidden; remembered
    ok('the toggle is in the Layers list', !!tog && !!tog.closest('#layers'));
    S.project = p; S.mode = 'normal'; S.zoom = 0.25; S.ox = 0; S.oy = 0;
    p.normal.enemies.push({ name: '@me', x: 1600 * 2, y: 1712 });
    const texts = [];
    const keepFill = vctx.fillText;
    vctx.fillText = function (t, ...r) { texts.push(String(t)); return keepFill.call(this, t, ...r); };
    const drawn = () => { texts.length = 0; drawNow(); return texts.filter((t) => /AREA \(|^(FLOOR|LEDGE|CLAMP|UP-[LR])/.test(t)); };
    try {
      tog.checked = true; tog.dispatchEvent(new Event('change'));
      let d = drawn();
      ok('on: area and boxes drawn', d.includes('MENACE AREA (STOCK 560-3152)') && ['FLOOR', 'LEDGE', 'CLAMP', 'LEDGE PT'].every((l) => d.includes(l)), d);
      ok('on: remembered', localStorageGet('hod-boss-ai-areas') === '1');
      tog.checked = false; tog.dispatchEvent(new Event('change'));
      d = drawn();
      ok('off: nothing drawn', d.length === 0, d);
      ok('off: remembered', localStorageGet('hod-boss-ai-areas') === '0');
      tog.checked = true;
      $('show-enemies').checked = false;
      ok('Enemies layer hidden: nothing drawn', drawn().length === 0);
      $('show-enemies').checked = true;
      p.normal.enemies.length = 0;
      ok('no boss: nothing drawn', drawn().length === 0);
    } finally { vctx.fillText = keepFill; }
  } catch (err) {
    ok('exception', false, err.stack);
  } finally {
    S.project = keepProject; customOf = keepCustom; S.mode = keepMode; S.zoom = keepZ; S.ox = keepOx; S.oy = keepOy;
    if (tog) tog.checked = keepTog;
    $('show-enemies').checked = keepEn;
    if (keepLs === null) { try { localStorage.removeItem('hod-boss-ai-areas'); } catch (e) { /* */ } } else localStorageSet('hod-boss-ai-areas', keepLs);
    drawNow();
  }
  return out;
})();
