// Gimmick settings checked against the game's code (switches, traps, decorations, candles, chests) and the field
// kinds they use: boxes, colours, lists, records, flag bits, mode-only fields, padding with the game's defaults.
// Run on a freshly loaded editor page (needs the level suite_ch1, Chapter 1 copied whole by tests/testlevel.js):
//   await (await fetch('/static/tests/gimfields.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
// Nothing is saved (apart from tests/testlevel.js making its level the first time): the test adds gimmicks to the open level and reloads it at the end.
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
  const hex = (words) => words.map((w) => (w >>> 0).toString(16).padStart(8, '0')).join('');
  const f32 = (f) => floatWord(f);
  const add = (name, words, x = 1200, y = 900) => {   // a new top-level gimmick, selected
    const list = place().gimmicks;
    list.push({ name, x, y, params: hex(words), mid: '00'.repeat(10), flags: 0 });
    S.sel = { kind: 'gimmick', i: list.length - 1 }; showProps();
    return list[list.length - 1];
  };
  const words = (o) => hexWords(o.params || '');
  const field = (sel) => $('p-gfields').querySelector(sel);
  const labels = () => [...$('p-gfields').querySelectorAll('label.fl')].map((l) => l.textContent);
  const change = (el, v) => { if (el.type === 'checkbox') el.checked = v; else el.value = v; el.dispatchEvent(new Event('change', { bubbles: true })); };
  const click = (el) => el.dispatchEvent(new MouseEvent('click', { bubbles: true }));
  for (let k = 0; k < 200 && !S.ready; k++) await sleep(100);
  const realConfirm = window.confirm;
  window.confirm = () => true;
  try {
    document.querySelectorAll('dialog[open]').forEach((d) => d.close());
    await open(LEVEL);
    ok('Chapter 1 copy opened', S.project && S.project.name === LEVEL);
    S.mode = 'normal'; setLayer('gimmicks');

    // ---- every spec renders, empty and with each shipped template
    const errs = [];
    for (const name of Object.keys(GIMMICK_SPECS)) {
      const cat = S.index.gimmicks.find((g) => g.name === name);
      const temps = cat ? Object.values(cat.templates || {}).slice(0, 4) : [];
      for (const params of ['', ...temps.map((t) => t.params || t)]) {
        try { add(name, hexWords(typeof params === 'string' ? params : '')); if (!$('p-gfields').children.length) errs.push(name + ': no controls'); } catch (e) { errs.push(name + ': ' + e.message); }
        place().gimmicks.pop();
      }
    }
    ok('every gimmick spec renders (empty and shipped settings)', !errs.length, errs.slice(0, 5));

    // ---- switch: the first word is the handle (code: lever frame with / without it)
    add('switch', [1, 0, 0, 20, 28]);
    ok('switch: Handle checkbox', labels()[0] === 'Handle' && field('input[data-w="0"][data-k="bool"]').checked);
    place().gimmicks.pop();

    // ---- ceiling trap: Timer only on a timer, Zone (a box) only for the zone mode
    let o = add('ceilingPocky', [1, f32(2)]);
    ok('ceiling trap: timer mode shows Timer, not Zone', labels().includes('Timer') && !labels().includes('Zone'), labels());
    change(field('select[data-w="0"]'), 2);
    ok('ceiling trap: zone mode shows Zone, not Timer', labels().includes('Zone') && !labels().includes('Timer'), labels());
    click(field('button[data-pickrect="1"]'));
    pickPositionAt({ x: 100, y: 200 }); pickPositionAt({ x: 50, y: 300 });
    ok('ceiling trap: Pick takes two corners (ordered)', words(o).slice(1, 5).join() === '50,200,100,300', words(o));
    change(field('select[data-w="0"]'), 0);
    ok('ceiling trap: no trigger warning in trigger mode', /never drops/.test($('p-gnote').textContent));
    place().gimmicks.pop();

    // ---- viscera: colours keep their alpha; min 1 where the code divides
    o = add('viscera', [16, 1, 1400, 32, 8, 4, 0xFF0000FF, 0x000000FF, f32(5), f32(10)]);
    change(field('input[data-k="rgb"][data-w="6"]'), '#112233');
    ok('viscera: colour sets R,G,B and keeps alpha', words(o)[6] === 0x112233FF, words(o)[6].toString(16));
    change(field('input[data-k="alpha"][data-w="7"]'), 128);
    ok('viscera: alpha sets the low byte', words(o)[7] === 0x00000080, words(o)[7].toString(16));
    change(field('input[data-w="0"]'), 0);
    ok('viscera: texture repeat 0 is kept and reported (the game divides by it)', words(o)[0] === 0 && checkLevel().some((m) => m.sev === 'error' && /Texture repeat is 0/.test(m.msg)), words(o)[0]);
    place().gimmicks.pop();

    // ---- diffusionFloor: 5-word records (clutter, box)
    o = add('diffusionFloor', [], 0, 0);
    click(field('button[data-add="0"]'));
    ok('diffusionFloor: Add box makes one 5-word record', words(o).length === 5, words(o));
    click(field('button[data-add="0"]'));
    ok('diffusionFloor: a second box copies the first', words(o).length === 10 && words(o).slice(5).join() === words(o).slice(0, 5).join());
    change(field('select[data-w="5"]'), 1);
    ok('diffusionFloor: each box has its own clutter', words(o)[5] === 1 && words(o)[0] === 0);
    click(field('button[data-del="0"]'));
    ok('diffusionFloor: removing a box removes its 5 words', words(o).length === 5 && words(o)[0] === 1, words(o));
    place().gimmicks.pop();

    // ---- rotateNeedle: up to 4 spokes
    o = add('rotateNeedle', [0, f32(4), 0]);
    for (let k = 0; k < 4; k++) { const b = field('button[data-add="2"]'); if (b) click(b); }
    ok('rotateNeedle: spokes stop at 4', words(o).length === 6 && !field('button[data-add="2"]'), words(o));
    place().gimmicks.pop();

    // ---- attackBreakWall: layer and depth need the box words; added words take the game's defaults
    o = add('attackBreakWall', [0, 3, 0]);
    change(field('select[data-w="7"]'), 0);
    ok('attackBreakWall: setting the layer fills the box and depth', words(o).length === 9 && words(o)[7] === 0 && wordFloat(words(o)[8]) === 20000, words(o));
    ok('attackBreakWall: an empty box says the picture size is used', /picture size/.test($('p-gfields').textContent));
    change(field('input[data-w="5"]'), 32); change(field('input[data-w="6"]'), 48);
    ok('attackBreakWall: a real box hides the warning', !/Not a box/.test($('p-gfields').textContent));
    place().gimmicks.pop();

    // ---- candleDlc: flag bits; always 10 words
    o = add('candleDlc', [2, 0, 2, 4, 9, 0, 1, 0, f32(20000), 2]);
    change(field('input[data-k="bit"][data-w="9"][data-bit="1"]'), true);
    ok('candleDlc: Mirrored sets bit 1 and keeps bit 2', words(o)[9] === 3, words(o)[9]);
    change(field('input[data-k="bit"][data-w="9"][data-bit="2"]'), false);
    ok('candleDlc: clearing a bit keeps the others', words(o)[9] === 1, words(o)[9]);
    place().gimmicks.pop();
    o = add('candleDlc', []);
    change(field('input[data-w="0"]'), 3);
    ok('candleDlc: any setting fills all 10 words (depth 20000)', words(o).length === 10 && wordFloat(words(o)[8]) === 20000, words(o));
    place().gimmicks.pop();

    // ---- searchSwitch: the prize is read only with all 7 words
    o = add('searchSwitch', [32, 32, 0, 0]);
    const it = S.index.items.find((x) => x.id);
    change(field('select[data-k="item"][data-w="4"]'), String(it.id));
    ok('searchSwitch: picking a prize fills the item spot words', words(o).length === 7 && words(o)[4] === it.id, words(o));
    ok('searchSwitch: the item spot starts at the zone, not at 0,0', words(o)[5] === (o.x | 0) && words(o)[6] === GY(o.y), words(o));
    place().gimmicks.pop();

    // ---- piano and other notes
    add('piano', [0x000e0001]);
    ok('piano: prize field and hard-wired note', labels()[0] === 'Prize' && /Chapter 2's piano/.test($('p-gnote').textContent));
    place().gimmicks.pop();
    add('attackSwitch', [56]);
    ok('attackSwitch: note that it sends a trigger to what it is linked under', /linked under/.test($('p-gnote').textContent));
    place().gimmicks.pop();

    // ---- warp frames work only under a light (it places them); a second frame only with two warp frames
    add('warpFrame', [0, 0, 500, 400, 30]);
    ok('warpFrame: without a light it warns', /only linked under a light/.test($('p-gnote').textContent));
    place().gimmicks.pop();
    {
      const L = place().gimmicks, n0 = L.length;
      L.push({ name: 'light', x: 900, y: 900, params: hex([0, 0, 0]), mid: '00'.repeat(10), flags: 0 },
             { name: '+warpFrame', x: 0, y: 0, params: hex([0, 0, 500, 400, 30]), mid: '00'.repeat(10), flags: 0 },
             { name: '+warpFrame', x: 0, y: 0, params: hex([0, 1, 600, 400, 30]), mid: '00'.repeat(10), flags: 0 });
      const first = triggerNotes(L, n0 + 1).join(' '), second = triggerNotes(L, n0 + 2).join(' ');
      L[n0].params = hex([1, floatWord(30), 0]);
      const secondTwo = triggerNotes(L, n0 + 2).join(' ');
      L.length = n0;
      ok('warpFrame: under a one-frame light, the first is fine and the second is never reached', !/never reaches it|only linked under a light/.test(first) && /never reaches it/.test(second), [first, second]);
      ok('warpFrame: with two warp frames the second is reached', !/never reaches it/.test(secondTwo), secondTwo);
    }

    // ---- values read as the game does (n or more acts as 0)
    ok('footSwitch: any nonzero mode sends on/off', TRIG_SENDS.footSwitch([2])[0] === 522 && TRIG_SENDS.footSwitch([0])[0] === 521);
    ok('enemySwitch: 3 or more acts as 0 (a trigger)', TRIG_SENDS.enemySwitch([5])[0] === 521 && TRIG_SENDS.enemySwitch([1])[0] === 522);
    ok('inRange: unsigned clamp', inRange(5, 4) === 0 && inRange(-1, 3) === 0 && inRange(2, 3) === 2);
    add('light', [0, floatWord(30), 1]);
    ok('light: tilt and start hidden with one frame', !labels().includes('Beam tilt') && !labels().includes('Starts'), labels());
    change(field('select[data-w="0"]'), 1);
    ok('light: tilt and start shown with two frames', labels().includes('Beam tilt') && labels().includes('Starts'), labels());
    place().gimmicks.pop();
    // ---- moving floor routes the game cannot follow (round 8)
    const mf = (loop, speed, pts) => moveFloorRouteProblem([0, loop, 0, speed, 0, ...pts.flatMap(([x, y]) => [x & 0xFFFF, y & 0xFFFF])]);
    ok('moveFloor: no points, loop, speed > 0 is a problem; loop, speed < 0 is fine', !!mf(1, 100, []) && !mf(1, -100, []));
    ok('moveFloor: no points, back and forth, speed < 0 is a problem; speed > 0 is fine', !!mf(0, -100, []) && !mf(0, 100, []));
    ok('moveFloor: one point with a loop freezes; two different points are fine', !!mf(1, 100, [[10, 10]]) && !mf(1, 100, [[10, 10], [50, 10]]));
    ok('moveFloor: points all on one spot freeze; speed 0 never warns', !!mf(0, 100, [[10, 10], [10, 10]]) && !mf(1, 0, []));
    // ---- ceiling traps: picking a mode adds the words the game reads for it (round 8)
    o = add('ceilingEgypt', [0]);
    change(field('select[data-w="0"]'), 1);
    ok('ceiling trap: timer mode makes 2 words', words(o).length === 2 && words(o)[0] === 1, words(o));
    change(field('select[data-w="0"]'), 2);
    ok('ceiling trap: zone mode makes 5 words, the zone around the trap', words(o).length === 5 && words(o)[1] === ((o.x | 0) - 64) >>> 0 && words(o)[3] === (o.x | 0) + 64, words(o));
    place().gimmicks.pop();
    o = add('cellController', [1, 2, 2]);
    change(field('input[data-w="1"]'), -1);
    ok('cellController: columns never go negative', words(o)[1] === 0, words(o));
    place().gimmicks.pop();
    // ---- round 9: counts never negative; the level check reports what the game would misread
    o = add('cloud', [0, 4]);
    change(field('input[data-w="1"]'), -1);
    ok('cloud: the count never goes negative', words(o)[1] === 0, words(o));
    o.params = hex([0, 0xFFFFFFFF]);
    ok('level check: a negative count is an error', checkLevel().some((m) => m.sev === 'error' && /Clouds is -1/.test(m.msg)));
    place().gimmicks.pop();
    add('moveFloor', [0, 0]);
    ok('level check: a moving floor with too few words is an error', checkLevel().some((m) => m.sev === 'error' && /moveFloor.*only 2 setting word/.test(m.msg)));
    place().gimmicks.pop();
    ok('hammer: only on/off drops it', TRIG_ACCEPTS.hammer.length === 1 && TRIG_ACCEPTS.hammer[0] === 522);
    ok('new levels are format 2 (3 only with custom enemies; no older-editor notes)', newProject({ name: 'x', title: 'x', width: 120, height: 68 }).format === 2 &&
       levelCompatNotes({ format: 2, normal: { gimmicks: [] } }).length === 0 && savedFormat({ format: 2, custom_enemies: [{ id: 'a' }] }) === 3 && savedFormat({ format: levelFormat() + 1 }) === levelFormat() + 1);   // (a newer editor's number is kept)

    // ---- treasure chest: style list, mirror, two pools, chance out of 1000
    o = add('treasureBox', [6, 0, 0x21, 8, (1 << 16) | 3, 250]);
    ok('chest: pools shown (word 2 and word 3)', $('loot-pool1').value === '33' && $('loot-id').value === '8');
    ok('chest: style 6 is the mimic', $('loot-style').selectedOptions[0].textContent.startsWith('mimic'));
    ok('chest: chance shown out of 1000', $('p-loot').querySelector('tr[data-k="0"]').children[2].textContent === '25%');
    change($('loot-mirror'), true);
    ok('chest: mirror is word 1, pools kept', words(o)[1] === 1 && words(o)[2] === 0x21 && words(o)[3] === 8, words(o));
    place().gimmicks.pop();

    // ---- candle previews: mount and style pick a row of the game's style table
    const ix = GSPR.index || {}, cfile = (w0, w1) => gimmickSpriteFile('candle', hex([w0, w1]));
    ok('candle pictures: one per mount and style', ix.candle && ix.candle.words && Object.keys(ix.candle.variants).length === 51, ix.candle && Object.keys(ix.candle.variants).length);
    ok('candle pictures: floor style 15 is its own look', cfile(2, 15) === 'candle@2,15.json', cfile(2, 15));
    ok('candle pictures: a mount of 3 or more counts as free', cfile(5, 2) === 'candle@0,2.json', cfile(5, 2));
    ok('candle pictures: a style past its mount\'s end counts as 0', cfile(1, 9) === 'candle@1,0.json', cfile(1, 9));
    ok('switch pictures: handle and stub differ', ix.switch && ix.switch.variants['0'] !== ix.switch.variants['1']);
    // ---- hidden and breakable walls: word 0 the picture pack (0 base game, N = DLC N), word 1 the picture
    const wfile = (n, w0, w1) => gimmickSpriteFile(n, hex([w0, w1]));
    ok('eraseWall picture: the base game\'s for pack 0 (also for a picture it does not have)', wfile('eraseWall', 0, 0) === 'eraseWall@0,0.json' &&
       wfile('eraseWall', 0, 3) === 'eraseWall@0,0.json' && gimmickSpriteFile('eraseWall') === 'eraseWall@0,0.json', [wfile('eraseWall', 0, 0), wfile('eraseWall', 0, 3)]);
    ok('a DLC picture pack nobody has (pack 30): no picture, never the base game\'s', wfile('eraseWall', 30, 0) === null && wfile('attackBreakWall', 30, 1) === null);
    if (ix.eraseWall && ix.eraseWall.variants && ix.eraseWall.variants['3,0']) {   // (Lord of Flies installed: its pictures)
      ok('eraseWall picture: a DLC pack\'s own picture (Lord of Flies 3, picture 2)', wfile('eraseWall', 3, 2) === 'eraseWall@3,2.json', wfile('eraseWall', 3, 2));
      ok('attackBreakWall picture: a DLC pack\'s own (3, 4), a picture number that DLC does not have: no picture (the plain badge)', wfile('attackBreakWall', 3, 4) === 'attackBreakWall@3,4.json' &&
         wfile('attackBreakWall', 3, 40) === null, [wfile('attackBreakWall', 3, 4), wfile('attackBreakWall', 3, 40)]);
    } else ok('(Lord of Flies not installed: its wall pictures are not tried)', true);
    {   // Wall pictures (Layers, under Gimmicks): off and on again, remembered; not a layer of its own
      const cb = $('show-wallpics'), was = cb.checked, li = cb.closest('li');
      cb.checked = false; cb.dispatchEvent(new Event('change'));
      const off = localStorageGet('hod-wall-pictures');
      cb.checked = true; cb.dispatchEvent(new Event('change'));
      ok('Wall pictures: the switch is remembered, and its row is a part of Gimmicks (never the active layer by itself)',
         off === '0' && localStorageGet('hod-wall-pictures') === '1' && li.dataset.layer === 'gimmicks' && li.classList.contains('sub'), [off, li.className]);
      cb.checked = was; cb.dispatchEvent(new Event('change'));
    }
    ok('attackBreakWall picture: base game pictures by word 1', wfile('attackBreakWall', 0, 7) === 'attackBreakWall@0,7.json', wfile('attackBreakWall', 0, 7));

    // ---- the map shows the settings: mirrored chests, cell grids, glows
    ok('map: a chest with word 1 set is mirrored', gimmickFlip({ name: 'treasureBox', params: hex([1, 1, 0, 0]) }) && !gimmickFlip({ name: 'treasureBox', params: hex([1, 0, 0, 0]) }));
    ok('map: gearobj mirrors only for exactly 1', gimmickFlip({ name: 'gearobj', params: hex([2, 1]) }) && !gimmickFlip({ name: 'gearobj', params: hex([2, 2]) }));
    ok('map: cell corner rounds to the nearest 16 (8 rounds down)', snap16(1208) === 1200 && snap16(1209) === 1216 && snap16(1200) === 1200);
    for (let k = 0; k < 160 && !gimmickSprite('cellController', hex([1, 3, 2])); k++) await sleep(50);   // (its picture loaded first)
    o = add('cellController', [1, 3, 2], 1203, 905);
    const ci = place().gimmicks.indexOf(o), cb = iconBox({ kind: 'gimmick', i: ci, label: 'cellController', x: o.x, y: o.y });
    ok('map: a cell grid covers columns × rows of its cell size', cb.cells && cb.w === 3 * 64 && cb.h === 2 * 64 && cb.x === 1200 && cb.y === 912, [ci, cb.x, cb.y, cb.w, cb.h]);
    place().gimmicks.splice(ci, 1);
    const cm = await fetch('/library/sprites/gimmicks/candle@0,4.json').then((r) => r.json());
    ok('map: candles carry their glows from the game table', Array.isArray(cm.glows) && cm.glows.length >= 1 && cm.glow_r === 20, cm.glows);

    // ---- levels say which editor saved them; older ones get notes
    const ser = serializeProject();
    ok('levels: saved with the format and editor version', ser.format === savedFormat(S.project) && ser.format >= 2 && ser.saved_with && ser.saved_with.version === S.index.version, [ser.format, ser.saved_with]);
    const oldNotes = levelCompatNotes({ format: 1, package: 20, chapter: 12, normal: { gimmicks: [{ name: 'treasureBox', x: 10, y: 20, params: hex([1, 0, 0, 0, (13 << 16) | 2, 30]) }, { name: 'switch', x: 0, y: 0, params: '' }] } });
    ok('levels: an older level lists what changed (numbers, chest loot, renamed settings)', oldNotes.length === 3 && oldNotes.some((n) => n.sev === 'warn' && /out of 1000/.test(n.msg)) && oldNotes.some((n) => /0\.0\.1/.test(n.msg)), oldNotes.map((n) => n.msg.slice(0, 40)));
    const newNotes = levelCompatNotes({ format: 99, saved_with: { tool: 'HoD Level Editor', version: '9.9' }, normal: { gimmicks: [] } });
    ok('levels: a level from a newer editor gets a warning', newNotes.length === 1 && newNotes[0].sev === 'warn' && /newer/.test(newNotes[0].msg) && /9\.9/.test(newNotes[0].msg));
    ok('levels: a current level has no notes', levelCompatNotes({ format: S.index.level_format, normal: { gimmicks: [] } }).length === 0);

    // ---- round 11: a new mode keeps the words the game always reads; only the ceiling traps start afresh
    o = add('shutterV', [0, (-96) >>> 0, f32(0.5)]);
    change(field('select[data-w="0"]'), 1);
    ok('shutterV: changing Type keeps Opens by and Move time', words(o).length >= 3 && (words(o)[1] | 0) === -96 && words(o)[2] === f32(0.5), words(o));
    change(field('select[data-w="0"]'), 3);
    ok('shutterV: the picture-only type adds Height and keeps the rest', words(o).length === 4 && (words(o)[1] | 0) === -96 && words(o)[2] === f32(0.5), words(o));
    place().gimmicks.pop();
    o = add('snow', [1, 200, 320, 240]);
    change(field('select[data-w="0"]'), 0);
    ok('snow: whole screen keeps Flakes', words(o).length >= 2 && words(o)[1] === 200, words(o));
    change(field('select[data-w="0"]'), 1);
    ok('snow: a box keeps Flakes', words(o).length === 4 && words(o)[1] === 200, words(o));
    place().gimmicks.pop();
    o = add('snow', [0]);
    change(field('input[data-w="1"]'), 50);
    ok('snow: a short block grows to the words the game always reads', words(o).length >= 2 && words(o)[1] === 50, words(o));
    place().gimmicks.pop();
    o = add('light', [1, f32(30), 1]);
    change(field('select[data-w="0"]'), 0); change(field('select[data-w="0"]'), 1);
    ok('light: one frame and back keeps the tilt', words(o)[1] === f32(30) && words(o)[2] === 1, words(o));
    place().gimmicks.pop();
    o = add('ceilingEgypt', [2, 1, 2, 3, 4]);
    change(field('select[data-w="0"]'), 1);
    ok('ceiling trap: another mode still starts its words afresh', words(o).length === 2 && words(o)[1] === 0, words(o));
    place().gimmicks.pop();
    {
      const mid = '00'.repeat(10), L = place().gimmicks, n0 = L.length, lv = () => checkLevel();
      L.push({ name: 'viscera', x: 1200, y: 900, params: hex([0, 1, 1200, 32, 2, 12, 0xffffffff, 0x333333ff, f32(10), f32(7)]), mid, flags: 0 });
      ok('level check: viscera Texture repeat 0 is an error (the game divides by it)', lv().some((m) => m.sev === 'error' && /viscera.*Texture repeat is 0/.test(m.msg)));
      ok('level check: viscera with all 10 words is not short', !lv().some((m) => /viscera.*setting word/.test(m.msg)));
      L.length = n0;
      L.push({ name: 'viscera', x: 1200, y: 900, params: hex([-2 >>> 0, 1, 1200, 32, 2, 12, 0xffffffff, 0x333333ff, f32(10), f32(7)]), mid, flags: 0 });
      ok('level check: a negative Texture repeat is not an error', !lv().some((m) => /Texture repeat/.test(m.msg)));
      L.length = n0;
      L.push({ name: 'guillotine', x: 1200, y: 900, params: hex([0, 64]), mid, flags: 0 });
      ok('level check: fewer words than the game always reads is an error', lv().some((m) => m.sev === 'error' && /guillotine.*only 2 setting word.*always reads 5/.test(m.msg)));
      L.length = n0;
      L.push({ name: 'gear0', x: 1200, y: 900, params: hex([1, 0]), mid, flags: 0 });
      ok('level check: a gear turn time of 0 is warned', lv().some((m) => m.sev === 'warn' && /gear0.*Turn time is 0/.test(m.msg)));
      L.length = n0;
      L.push({ name: 'opdObject', x: 1200, y: 900, params: hex([0, 0, 0, 0, f32(12000), 0, 0, f32(1), 0]), mid, flags: 0 });
      ok('level check: the far layer is noted as not scrolling', lv().some((m) => /far layer, which does not scroll/.test(m.msg)));
      L.length = n0;
      L.push({ name: 'switch', x: 900, y: 900, params: hex([1, 0, 0, 20, 28]), mid, flags: 0x4000 },
             { name: '+shutterV', x: 950, y: 900, params: hex([1, (-96) >>> 0, f32(0.5), 0]), mid, flags: 0 });
      ok('level check: a gimmick that loads where its parent does not is warned', lv().some((m) => /shutterV.*loads in solo play but its parent switch does not/.test(m.msg)));
      L.length = n0;
      L.push({ name: 'switch', x: 900, y: 900, params: hex([1, 0, 0, 20, 28]), mid, flags: 0 },
             { name: '++shutterV', x: 950, y: 900, params: hex([1, (-96) >>> 0, f32(0.5), 0]), mid, flags: 0 });
      ok('level check: a gimmick that skips a link level finds no parent', lv().some((m) => /shutterV.*finds no parent/.test(m.msg)));
      L.length = n0;
      L.push({ name: 'switch', x: 900, y: 900, params: hex([1, 0, 0, 20, 28]), mid, flags: 0 },
             { name: '+eraseWall', x: 950, y: 900, params: hex([0, 0]), mid, flags: 0 },
             { name: '++attackSwitch', x: 950, y: 880, params: hex([48, 0]), mid, flags: 0 });
      S.sel = { kind: 'gimmick', i: n0 + 1 }; showProps();
      ok('eraseWall: an attackSwitch child opens it, so no "never respond" under a switch', !/never respond/.test($('p-gnote').textContent), $('p-gnote').textContent);
      L.length = n0;
      L.push({ name: 'drawBridge', x: 900, y: 900, params: '', mid, flags: 0 }, { name: '+attackSwitch', x: 950, y: 880, params: hex([48, 0]), mid, flags: 0 });
      ok('level check: a drawBridge with an attackSwitch child has a trigger', !lv().some((m) => /drawBridge.*has no trigger/.test(m.msg)));
      L.length = n0;
      // round 13: links as the game makes them, words read for a mode, padding defaults
      L.push({ name: 'switch', x: 900, y: 900, params: hex([1, 0, 0, 20, 28]), mid, flags: 0 }, { name: '+light', x: 900, y: 900, params: hex([0, 0, 0]), mid, flags: 0 },
             { name: '++moveFloor', x: 900, y: 900, params: hex([0, 0, 0, 0, 0]), mid, flags: 0 }, { name: '+shutterV', x: 900, y: 900, params: hex([1, 0, 0, 0]), mid, flags: 0 },
             { name: '+++eraseWall', x: 900, y: 900, params: hex([0, 0]), mid, flags: 0 });
      ok('links: a gimmick links under the nearest earlier one exactly one level up (as the game does)', parentIndex(L, n0 + 4) === n0 + 2 && parentIndex(L, n0 + 3) === n0, [parentIndex(L, n0 + 4), parentIndex(L, n0 + 3)]);
      L.length = n0;
      L.push({ name: 'switch', x: 900, y: 900, params: hex([1, 0, 0, 20, 28]), mid, flags: 0 }, { name: '+shutterV', x: 900, y: 900, params: hex([1, 0, 0, 0]), mid, flags: 0 },
             { name: 'cellController', x: 900, y: 900, params: hex([0, 2, 2]), mid, flags: 0 }, { name: '++eraseWall', x: 900, y: 900, params: hex([0, 0]), mid, flags: 0 });
      ok("links: a level-2 gimmick after a cellController links under its blocks (warned)", parentIndex(L, n0 + 3) === n0 + 2 && lv().some((m) => /eraseWall.*last block of the cellController/.test(m.msg)));
      L.length = n0;
      L.push({ name: 'cellController', x: 900, y: 900, params: hex([0, 0, 2]), mid, flags: 0 }, { name: '++eraseWall', x: 900, y: 900, params: hex([0, 0]), mid, flags: 0 });
      ok('links: a cellController without columns makes no blocks, so nothing links under them', parentIndex(L, n0 + 1) === -1 && !lv().some((m) => /last block/.test(m.msg)));
      L.length = n0;
      L.push({ name: 'light', x: 900, y: 900, params: hex([1, f32(30), 0]), mid, flags: 0 }, { name: '+cellController', x: 900, y: 900, params: hex([0, 2, 2]), mid, flags: 0 },
             { name: '+warpFrame', x: 900, y: 900, params: hex([0, 0, 1500, 800, 30]), mid, flags: 0 });
      S.sel = { kind: 'gimmick', i: n0 + 2 }; showProps();
      ok("links: a cellController's blocks take the light's frame places", childSlot(L, n0, n0 + 2) === 5 && /never reaches it/.test($('p-gnote').textContent), [childSlot(L, n0, n0 + 2), $('p-gnote').textContent]);
      L.length = n0;
      L.push({ name: 'switch', x: 900, y: 900, params: hex([1, 0, 0, 20, 28]), mid, flags: 0 }, { name: '+light', x: 900, y: 900, params: hex([0, 0, 0]), mid, flags: 0 },
             { name: '++eraseWall', x: 900, y: 900, params: hex([0, 0]), mid, flags: 0 }, { name: '+shutterV', x: 900, y: 900, params: hex([1, 0, 0, 0]), mid, flags: 0 },
             { name: '+++attackSwitch', x: 900, y: 900, params: hex([48, 0]), mid, flags: 0 });
      ok('links: an attackSwitch the game links under a wall is found past a shallower gimmick', hasHitSwitch(L, n0 + 2) && childrenOf(L, n0 + 2).includes(n0 + 4));
      L.length = n0;
      S.sel = null; showProps();
      L.push({ name: 'warpFrame', x: 900, y: 900, params: hex([0, 0, 1500]), mid, flags: 0 });
      ok('level check: a warp frame with 3 words is an error (the game reads 5)', lv().some((m) => m.sev === 'error' && /warpFrame.*only 3 setting word.*always reads 5/.test(m.msg)));
      L.length = n0;
      L.push({ name: 'ceilingPocky', x: 900, y: 900, params: hex([2, 0]), mid, flags: 0 });
      ok('level check: a zone-mode ceiling trap with 2 words is an error (the game reads 5)', lv().some((m) => m.sev === 'error' && /ceilingPocky.*only 2 setting word.*the game reads 5/.test(m.msg)));
      L.length = n0;
      L.push({ name: 'viscera', x: 1200, y: 900, params: hex([8, 1, 1200, 32, 2, 0, 0xffffffff, 0x333333ff, f32(10), f32(7)]), mid, flags: 0 });
      ok('level check: viscera ripple detail 0 only warns (it draws nothing)', !lv().some((m) => m.sev === 'error' && /viscera/.test(m.msg)) && lv().some((m) => m.sev === 'warn' && /Ripple detail is 0/.test(m.msg)));
      L.length = n0;
      S.sel = null; showProps();
    }
    o = add('switch', [1, 0, 0, 0]);
    change(field('input[data-w="3"]'), 24);
    ok('switch: a reach half-width adds Reach height (the game reads it then)', words(o).length === 5 && words(o)[3] === 24, words(o));
    place().gimmicks.pop();
    o = add('opdObject', [0, 0, 0, 2]);
    change(field('input[data-w="1"]'), 1);
    ok('opdObject: padding starts Scale at 1', words(o).length === 9 && words(o)[7] === f32(1), words(o));
    place().gimmicks.pop();
    o = add('gear0', [1]);
    change(field('select[data-w="0"]'), 2);
    ok('gear0: padding starts Turn time at 8 s, not 0', words(o).length === 2 && words(o)[1] === f32(8), words(o));
    place().gimmicks.pop();

    // ---- enemy slots count mimics (style 6), not boss chests (style 4)
    const mimics = (style) => {   // enough chests to pass the enemy list limit, so the count is reported
      const list = place().gimmicks, n0 = list.length;
      for (let k = 0; k < ENEMY_LIST_MAX + 5; k++) list.push({ name: 'treasureBox', x: 1200, y: 900, params: hex([style, 0, 0, 0]), mid: '00'.repeat(10), flags: 0 });
      const t = stageLimits(S.project).join(' ');
      list.length = n0;
      return +((t.match(/(\d+) mimics/) || [])[1] || 0);
    };
    const was = { max: S.index.enemy_list_max, room: S.index.enemy_room_mib, grows: S.index.object_memory_grows,
                  agreed: S.index.enemy_count_agreed };
    S.index.enemy_list_max = ENEMY_LIST_MAX; S.index.enemy_room_mib = 0; S.index.enemy_count_agreed = false;   // (whatever game the tools are set to)
    const six = mimics(6), four = mimics(4);
    // ---- an OpenHoD build that makes enemies while there is room: the count matters online only, the memory mod never
    const crowd = (n) => {
      const en = place().enemies, n0 = en.length;
      for (let k = 0; k < n; k++) en.push({ name: 'zombie', x: 1200, y: 640, flags: 0, params: '' });
      const t = stageLimits(S.project).filter((s) => /enemy slots|object memory|its objects/.test(s));
      en.length = n0;
      return t;
    };
    S.index.object_memory_grows = false;
    const old = crowd(600);
    ok('600 enemies, the limit holds: solo and co-op are told', old.some((s) => /mode needs \d+ enemy slots.* keeps 201 and silently/.test(s)), old);
    S.index.enemy_list_max = 501; S.index.enemy_room_mib = 1008; S.index.object_memory_grows = true;
    const now = crowd(600);
    ok('made by room: only online has the limit', now.length > 0 && now.every((s) => /\(co-op\) needs .* online .* keeps 501/.test(s)), now);
    ok('made by room: the online limit is an error as before', now.every((s) => /drops the rest/.test(s)), now);
    ok('made by room: 300 enemies are no matter', crowd(300).length === 0, crowd(300));
    S.index.enemy_count_agreed = true;
    ok('the PCs settle the number online: 600 enemies are no matter there either', crowd(600).length === 0, crowd(600));
    const many = crowd(30000);
    ok('made by room: more than the memory ever holds is said', many.some((s) => /mode: its objects need about \d+ MiB, more than the 1008 MiB/.test(s)), many);
    S.index.enemy_list_max = was.max; S.index.enemy_room_mib = was.room; S.index.object_memory_grows = was.grows; S.index.enemy_count_agreed = was.agreed;
    ok('enemy slots: style 6 chests count as mimics, style 4 (boss chest) does not', six >= ENEMY_LIST_MAX + 5 && four < ENEMY_LIST_MAX, [six, four]);

    // ---- DLC bosses built for one address: Origins' Dracula clashes with Legion; two Draculas are fine
    const clash = (a, b) => {
      const en = place().enemies, n0 = en.length;
      en.push({ name: a, x: 1200, y: 640, flags: 0, params: '' }, { name: b, x: 1300, y: 640, flags: 0, params: '' });
      const t = stageLimits(S.project).join(' ');
      en.length = n0;
      return /same address/.test(t);
    };
    const lib = CE.lib;
    CE.lib = { ...(lib || {}), big_bosses: false };
    ok('DLC bosses: Dracula and Legion clash, two Draculas do not', clash('DLL_FcDracula', 'DLL_Region') && !clash('DLL_FcDracula', 'DLL_FcDracula'));
    CE.lib = { ...(lib || {}), big_bosses: true };
    ok('DLC bosses: together on a game that moves the second', !clash('DLL_FcDracula', 'DLL_Region'));
    CE.lib = lib;
  } catch (e) {
    ok('no exception', false, e.stack || String(e));
  } finally {
    window.confirm = realConfirm;
    S.dirty = false; S.edits = 0;
    await open(LEVEL);
  }
  return JSON.stringify(out);
})();
