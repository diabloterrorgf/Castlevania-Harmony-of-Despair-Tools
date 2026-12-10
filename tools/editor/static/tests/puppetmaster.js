// Puppet Master in the level check (docs/research/ai_copies/puppet.md): iron maidens report only to the stage's boss,
// he picks among those with Boss uses it on and does not move to them above 3/4 health, and his fight (and his taking
// damage) starts only once a player stands in the room at his own point. Part 1 runs bossNote / bossStageNotes on a
// made-up project (restored after); part 2 runs checkLevel on test_level_bosses, changed in memory only and reloaded
// from disk at the end, unsaved:
//   await (await fetch('/static/tests/puppetmaster.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
(async () => {
  const LEVEL = 'test_level_bosses';
  const out = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail)]);
  const sleep = async (ms) => { await new Promise((r) => setTimeout(r, ms)); if (S.project) drawNow(); };
  for (let k = 0; k < 200 && !S.ready; k++) await sleep(100);
  const keepProject = S.project, keepCustom = customOf;
  // ---- part 1: notes on a made-up project
  try {
    const all = () => true, solo = (bits) => (bits & 0xC000) !== 0x4000, coop = (bits) => (bits & 0xC000) !== 0x8000;
    // 60 x 30 cells: room 3 = cells x 2..41, y 2..21 (px x 32-672, y 32-352); room 5 = cells x 44..57 (px x 704-928)
    const hit = new Array(60 * 30).fill(0);
    for (let y = 2; y < 22; y++) { for (let x = 2; x < 42; x++) hit[y * 60 + x] = 3 << 8; for (let x = 44; x < 58; x++) hit[y * 60 + x] = 5 << 8; }
    S.project = { width: 60, height: 30, hit };
    const kinds = { '@pm': { id: 'pm', base: 'puppet', name: 'T PM copy', boss: false }, '@pb': { id: 'pb', base: 'puppet', name: 'T PM boss copy' } };
    customOf = (n) => kinds[n] || null;
    const PX = 352, PY = 268;   // (his point: 84 px above a floor at y 352, as Chapter 2 places him)
    const pm = (name = 'puppet', x = PX, extra = {}) => Object.assign({ name, x: x * 2, y: PY }, extra);
    const im = (x, y, on, flags = 0) => ({ name: 'ironMaiden', x, y, params: '00000000' + (on ? '00000001' : '00000000'), flags });
    const q = (enemies, gimmicks = []) => ({ enemies, gimmicks, spawners: [], players: [] });
    const pn = (notes) => notes.filter((t) => /Puppet Master|PM copy|PM boss copy/.test(t) && /iron maiden/.test(t));
    const pair = [im(PX - 100, PY + 60, true), im(PX + 100, PY + 60, true)];   // (Chapter 2's layout)
    // notes in the inspector
    ok('stock note: names Boss uses it, 100 px and the room rule; the old PushBox-cover text is gone',
       /Boss uses it/.test(bossNote('puppet')) && /100 px to each side/.test(bossNote('puppet')) && /room at his own point/.test(bossNote('puppet')) &&
       !/seem to give cover/.test(bossNote('puppet')), bossNote('puppet'));
    ok('a boss copy gets the stock note', bossNote('@pb') === bossNote('puppet'), bossNote('@pb'));
    ok('a mini-boss copy: no iron maidens, no placing advice', bossNote('@pm').includes(PUPPET_MINI_NOTE) && /mini-boss/.test(bossNote('@pm')) &&
       !/put two/.test(bossNote('@pm')), bossNote('@pm'));
    ok('the ironMaiden Boss uses it tip names the Puppet Master and the reach', GIMMICK_SPECS.ironMaiden.some((f) => f.w === 1 && /Puppet Master/.test(f.tip) &&
       new RegExp(`${PUPPET_MAIDEN_REACH} px`).test(f.tip)));
    // level check
    let n = pn(bossStageNotes(q([pm()]), all, 'Normal'));
    ok('no iron maiden: one note', n.length === 1 && /has no iron maiden with Boss uses it on/.test(n[0]) && /^Normal mode:/.test(n[0]), n);
    n = pn(bossStageNotes(q([pm()], [im(PX - 100, PY + 60, false)]), all, 'Normal'));
    ok('only one with Boss uses it off (in his room): still the no-maiden note', n.length === 1 && /has no iron maiden/.test(n[0]), n);
    n = pn(bossStageNotes(q([pm()], [im(800, PY + 60, false)]), all, 'Normal'));
    ok('only one with Boss uses it off, in room 5: the no-maiden note only', n.length === 1 && /has no iron maiden/.test(n[0]), n);
    n = pn(bossStageNotes(q([pm()], pair), all, 'Normal'));
    ok('Chapter 2 layout (two at 100 px, on): no note', n.length === 0, n);
    n = pn(bossStageNotes(q([pm('@pb')], pair), all, 'Hard'));
    ok('a boss copy in the Chapter 2 layout: no note', n.length === 0, n);
    n = pn(bossStageNotes(q([pm()], [pair[0], im(PX + 300, PY + 60, true)]), all, 'Normal'));
    ok('one at 306 px: a reach note naming it', n.length === 1 && new RegExp(`more than ${PUPPET_MAIDEN_REACH} px`).test(n[0]) && /1 of .* 2 iron maidens/.test(n[0]) &&
       new RegExp(`x ${PX + 300}, y ${PY + 60}`).test(n[0]), n);
    n = pn(bossStageNotes(q([pm()], [...pair, im(800, PY + 60, false)]), all, 'Normal'));
    ok('one with Boss uses it off in room 5: no note (whether a far one reports is not known; Chapter 2 has eight)', n.length === 0, n);
    n = pn(bossStageNotes(q([pm()], [...pair, im(PX + 60, PY + 60, false)]), all, 'Normal'));
    ok('one with Boss uses it off in his own room: no note', n.length === 0, n);
    n = pn(bossStageNotes(q([pm('@pm')], pair), all, 'Normal'));
    ok('a mini-boss copy, even beside iron maidens: a not-the-boss note', n.length === 1 && /is not the stage's boss \(a mini-boss\)/.test(n[0]) && /T PM copy/.test(n[0]), n);
    n = pn(bossStageNotes(q([pm('@pm', PX, { boss: true })], pair), all, 'Normal'));
    ok('a mini-boss copy ticked Stage boss holds the slot: no note', n.length === 0, n);
    n = pn(bossStageNotes(q([pm(), pm('puppet', PX + 200)], pair), all, 'Normal'));
    ok('two stock ones: only the second gets a note', n.length === 1 && new RegExp(`x ${PX + 200}, y ${PY}`).test(n[0]) && /the first boss in the list is/.test(n[0]), n);
    n = pn(bossStageNotes(q([{ name: 'x1dr00', x: 200 * 2, y: PY }, pm()], pair), all, 'Normal'));
    ok('after Dracula in the list: a not-the-boss note naming Dracula', n.length === 1 && /not the stage's boss \(the first boss in the list is Dracula/.test(n[0]), n);
    // solo / co-op: a co-op-only pair is none in solo
    const coopPair = pair.map((g) => Object.assign({}, g, { flags: 0x4000 }));
    n = pn(bossStageNotes(q([pm()], coopPair), solo, 'Normal'));
    ok('a co-op-only pair, solo: the no-maiden note marked (solo)', n.length === 1 && /^Normal mode \(solo\):/.test(n[0]) && /has no iron maiden/.test(n[0]), n);
    n = pn(bossStageNotes(q([pm()], coopPair), coop, 'Normal'));
    ok('a co-op-only pair, co-op: no note', n.length === 0, n);
    ok('no note without a Puppet Master', pn(bossStageNotes(q([{ name: 'asyu', x: PX * 2, y: PY }]), all, 'Normal')).length === 0);
  } catch (err) {
    ok('part 1 exception', false, err.stack);
  } finally { S.project = keepProject; customOf = keepCustom; }
  // ---- part 2: checkLevel's room-at-his-point error on a real level
  const open = async (name) => {
    S.dirty = false; S.edits = 0;
    const sel = $('sel-project'); sel.value = name; await openNamed(name);
    for (let k = 0; k < 100 && !(S.project && S.project.name === name && S.savedAs === name); k++) await sleep(100);
    await sleep(300);
  };
  const realConfirm = window.confirm;
  window.confirm = () => true;
  try {
    document.querySelectorAll('dialog[open]').forEach((d) => d.close());
    await open(LEVEL);
    const p = S.project;
    ok('the level is open', p && p.name === LEVEL);
    // a spot in a room, in the air 80 px above where the level's bosses stand (y 735)
    let x = 0, y = 655, ci = -1;
    for (let px = 38 * CELL; px < p.width * CELL - 64 && ci < 0; px += CELL) {
      const i = Math.floor(y / CELL) * p.width + Math.floor(px / CELL);
      if ((p.hit[i] >> 8) && !SOLID.has(p.hit[i] & 0xFF)) { x = px + 8; ci = i; }
    }
    ok('found a spot in a room', ci >= 0, [x, y]);
    p.normal.enemies.push({ name: 'puppet', x: x * 2, y, flags: 0, params: '0000000000000000' });
    const roomMsgs = () => checkLevel().filter((m) => /outside every room at his own point/.test(m.msg) && m.mode === 'normal');
    ok('in a room: no room error', roomMsgs().length === 0, roomMsgs().map((m) => m.msg));
    p.hit[ci] = p.hit[ci] & 0xFF;   // (the cell at his point in no room)
    const m = roomMsgs();
    ok('his point in no room: one error naming the point', m.length === 1 && m[0].sev === 'error' && new RegExp(`x ${x}, y ${y}`).test(m[0].msg) &&
       /can't beat him/.test(m[0].msg), m.map((z) => [z.sev, z.msg]));
    // (the level's first boss is an Astarte: iron maidens would report to her, not to him)
    const bn = checkLevel().filter((z) => /Puppet Master at x \d+, y 655 is not the stage's boss/.test(z.msg));
    ok('the level check also says he is not the stage\'s boss (one line for solo and co-op)', bn.length === 1 && /first boss in the list is Astarte\)/.test(bn[0].msg) &&
       !/\((solo|co-op)\)/.test(bn[0].msg), bn.map((z) => z.msg));
  } catch (e) {
    ok('part 2 exception', false, String(e && e.stack || e));
  } finally {
    window.confirm = realConfirm;
    S.dirty = false;
    try { await open(LEVEL); } catch (e) { /* reload best effort */ }
  }
  return out;
})();
