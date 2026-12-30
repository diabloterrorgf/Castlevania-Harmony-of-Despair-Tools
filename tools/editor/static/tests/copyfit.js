// What a copy or a move takes along: the positions inside a gimmick's own words (ceiling traps' zones, diffusionFloor's
// boxes) on a resize and a paste, an enemy's patrol path and a wall's own picture where the copy lands (another level, the
// other difficulty), the name after Save as copy and an undo, and the boss room when Auto rooms numbers the rooms again.
// Run on a freshly loaded editor page:
//   await (await fetch('/static/tests/copyfit.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
// Works on throwaway new levels (no game files, not suite_ch1); two are saved: copyfit_test and copyfit_test_copy, named in
// the result's last row, which tools/run_suites.py deletes.
(async () => {
  const out = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail)]);
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
  const part = async (name, fn) => { try { await fn(); } catch (err) { ok(name + ': exception', false, err.stack); } };
  for (let k = 0; k < 200 && !S.ready; k++) await sleep(100);
  const keep = { confirm: window.confirm, askName, one: $('area-one').checked, last: null };
  try { keep.last = localStorage.getItem('hod-last-project'); } catch (e) { /* private mode */ }
  const setMode = (m) => { const sel = $('sel-mode'); if (S.mode !== m) { sel.value = m; sel.onchange({ target: sel }); } };   // (Normal / Hard)
  const make = async (name, width = 160, height = 80) => {
    S.dirty = false; if (S.project) setMode('normal');
    await openProject(newProject({ name, title: name, width, height }));
  };
  const gim = (name, x, y, words) => {
    const g = { name: '', x: gWord(x), y: gWord(y), flags: 0, params: wordsHex(words) };
    setFullName(g, name); S.project[S.mode].gimmicks.push(g); return g;
  };
  const enemy = (x, y, path) => {
    const e = { name: 'ya_skl', x: xWord(x, 0), y: yWord(y, 0), params: '0'.repeat(16), flags: 0 };
    if (path !== undefined) e.path = path;
    S.project[S.mode].enemies.push(e); return e;
  };
  const route = (id, x, speed = 60) => ({ id, points: [[x, 400], [x + 100, 400]], mode: 'pingpong', speed, pause: 0.5, resume: true });
  const words = (g) => [...hexWords(g.params)];
  // copy the cells x0..x1, y0..y1 with their objects; paste them with the top left corner at cx, cy
  const copy = (x0, y0, x1, y1) => { S.area = { x0, y0, x1, y1 }; $('area-one').checked = false; $('area-objs').checked = true; return areaCopy(false); };
  const paste = (cx, cy) => { areaPaste(); snapshot(); stampEntities(cx, cy); };

  try {
    window.confirm = () => true;
    document.querySelectorAll('dialog[open]').forEach((d) => d.close());
    for (const l of ['bg', 'fg', 'hit', 'rooms']) S.locked.delete(l);

    await part('zones', async () => {
      // name, x, y, words; `at`: where the words hold positions (x, y pairs start there)
      const TRAPS = ['ceilingGuillotine', 'ceilingEgypt', 'ceilingPocky'].map((n, i) => ({ n, x: 800 + 32 * i, y: 320, w: [2, 736, 320, 864, 480], at: [1, 3] }));
      const ALL = TRAPS.concat([
        { n: 'ceilingGuillotine', x: 832, y: 352, w: [1, 736, 320, 864, 480], at: [] },   // (another mode: no zone)
        { n: 'diffusionFloor', x: 400, y: 480, w: [0, 336, 416, 464, 496, 1, 480, 400, 560, 448], at: [1, 3, 6, 8] },   // (two boxes)
        { n: 'magnetHook', x: 600, y: 300, w: [600, 300], at: [0] }]);
      const moved = (o, dx, dy) => { const w = o.w.slice(); for (const i of o.at) { w[i] += dx; w[i + 1] += dy; } return [o.x + dx, o.y + dy, w]; };
      const now = (g) => [GY(g.x), GY(g.y), words(g)];
      await make('copyfit_zones', 128, 68);
      for (const o of ALL) gim(o.n, o.x, o.y, o.w);
      const list = () => S.project.normal.gimmicks;
      setResizeAnchor(8); $('l-w').value = 168; $('l-h').value = 88; resizeLevel();   // 40 x 20 cells more at the left and top
      ALL.forEach((o, i) => ok(`resize: ${o.n} (${o.w[0]}) and its positions move together`, same(now(list()[i]), moved(o, 640, 320)), [now(list()[i]), moved(o, 640, 320)]));
      restore(S.undo, S.redo);
      ok('resize undone: all as before', ALL.every((o, i) => same(now(list()[i]), moved(o, 0, 0))));
      copy(20, 15, 60, 35); paste(60, 25);   // 40 cells to the right, 10 down
      const got = list().slice(ALL.length);
      ok('paste: every gimmick is there', got.length === ALL.length, got.length);
      ALL.forEach((o, i) => ok(`paste: ${o.n} (${o.w[0]}) and its positions move together`, got[i] && same(now(got[i]), moved(o, 640, 160)), [got[i] && now(got[i]), moved(o, 640, 160)]));
      ok('paste: the originals stay', ALL.every((o, i) => same(now(list()[i]), moved(o, 0, 0))));
    });

    await part('paths', async () => {
      await make('copyfit_a');
      S.project.normal.paths = [route(1, 300)]; enemy(320, 400, 1);
      copy(15, 15, 30, 30); paste(45, 15);
      let es = S.project.normal.enemies;
      ok('paste in the same layer: the enemy keeps its path', es.length === 2 && es[1].path === 1 && xPx(es[1].x) === 800, es);
      ok('no enemy keeps a note of where it came from', es.every((e) => !('copy_of' in e)), es);
      await make('copyfit_b');
      S.project.normal.paths = [route(1, 1500)]; paste(15, 15);
      es = S.project.normal.enemies;
      ok('paste into a level whose path 1 is another one: no path', es.length === 1 && !('path' in es[0]) && !('copy_of' in es[0]), es);
      ok('… and the status says so', /patrol path/.test($('status').textContent), $('status').textContent);
      await make('copyfit_c'); paste(15, 15);
      es = S.project.normal.enemies;
      ok('paste into a level without paths: no path', es.length === 1 && !('path' in es[0]), es);
      await make('copyfit_d');
      S.project.normal.paths = [route(1, 1500), route(2, 300, 90), route(7, 300)]; paste(15, 15);
      es = S.project.normal.enemies;
      ok('paste into a level with that very path under another number: takes it', es.length === 1 && es[0].path === 7, es);

      const onHard = async (name, hardPaths) => {
        await make(name);
        S.project.normal.paths = [route(1, 300)]; if (hardPaths) S.project.hard.paths = hardPaths;
        enemy(320, 400, 1); S.sel = { kind: 'enemy', i: 0 }; showProps(); $('p-other-act').onclick();
        return S.project.hard.enemies;
      };
      es = await onHard('copyfit_h1', [route(1, 1500)]);
      ok('Add on Hard, whose path 1 is another one: no path', es.length === 1 && !('path' in es[0]) && !('copy_of' in es[0]), es);
      ok('… the enemy on Normal keeps its own', S.project.normal.enemies[0].path === 1);
      es = await onHard('copyfit_h2', null);
      ok('Add on Hard without paths: no path', es.length === 1 && !('path' in es[0]), es);
      es = await onHard('copyfit_h3', [route(1, 1500), route(4, 300)]);
      ok('Add on Hard, which has that very path: takes it', es.length === 1 && es[0].path === 4, es);
      const typed = async (name, hardPaths) => {   // (a name typed beside "On Hard" puts the enemy there too)
        await make(name);
        S.project.normal.paths = [route(1, 300)]; S.project.hard.paths = hardPaths;
        enemy(320, 400, 1); S.sel = { kind: 'enemy', i: 0 }; showProps();
        $('p-other-name').value = 'ghost'; $('p-other-name').dispatchEvent(new Event('change'));
        return S.project.hard.enemies;
      };
      es = await typed('copyfit_h5', [route(1, 1500)]);
      ok('a name typed beside On Hard, whose path 1 is another one: that enemy, no path', es.length === 1 && es[0].name === 'ghost' && !('path' in es[0]) && !('copy_of' in es[0]), es);
      ok('… the enemy on Normal keeps its own', S.project.normal.enemies[0].path === 1 && !('copy_of' in S.project.normal.enemies[0]), S.project.normal.enemies);
      es = await typed('copyfit_h6', [route(1, 1500), route(4, 300)]);
      ok('a name typed there, Hard has that very path: takes it', es.length === 1 && es[0].path === 4, es);
      await make('copyfit_h4');
      S.project.normal.paths = [route(1, 300)]; S.project.hard.paths = [route(1, 1500)]; enemy(320, 400, 1);
      copy(15, 15, 30, 30); setMode('hard'); paste(15, 15);
      es = S.project.hard.enemies;
      ok('copied on Normal, pasted on Hard: no path', es.length === 1 && !('path' in es[0]), es);
      setMode('normal');
    });

    await part('no level open', async () => {   // (New from a stage as the first thing on the page)
      await make('copyfit_none');
      const src = { enemies: [enemy(320, 400, 1)], spawners: [], gimmicks: [gim('attackBreakWall', 336, 400, [0xFFFFFFFF, 0, 0, 0])], paths: [route(1, 300)] };
      const p = S.project;
      let got = null;
      S.project = null;
      try { got = copyObjects(src, 0, 0, p.width, p.height, p.width, p.height); } finally { S.project = p; }
      ok('objects of a stage copied with no level open: all there', got.enemies.length === 1 && got.gimmicks.length === 1 && xPx(got.enemies[0].x) === 320 && GY(got.gimmicks[0].x) === 336, got);
      ok('… without a note of where they came from', !('copy_of' in got.enemies[0]) && !('copy_of' in got.gimmicks[0]), got);
    });

    await part('wall pictures', async () => {
      const ONE = { image: 'one.png' }, OTHER = { image: 'other.png' }, OWN = 0xFFFFFFFF;
      const wall = () => gim('attackBreakWall', 320, 400, [OWN, 0, 0, 0]);
      const start = async (name, own) => { await make(name); if (own) S.project.own_walls = own; };
      const shows = (g) => { const w = words(g); return w[0] === OWN ? S.project.own_walls.bwall[w[1]] : null; };
      const list = () => S.project.normal.gimmicks;
      await start('copyfit_w1', { ewall: [], bwall: [ONE] }); wall();
      copy(15, 15, 30, 30); paste(45, 15);
      ok('a wall pasted in its own level uses the same picture', list().length === 2 && same(words(list()[1]), [OWN, 0, 0, 0]) && S.project.own_walls.bwall.length === 1, list());
      await start('copyfit_w2', { ewall: [], bwall: [OTHER] }); paste(15, 15);
      ok('pasted in a level with another picture there: brings its own', list().length === 1 && same(shows(list()[0]), ONE) && same(S.project.own_walls.bwall, [OTHER, ONE]), [list(), S.project.own_walls]);
      ok('… and holds no note of where it came from', !('copy_of' in list()[0]), list());
      paste(45, 15);
      ok('… pasted again: the picture is there once', list().length === 2 && same(shows(list()[1]), ONE) && S.project.own_walls.bwall.length === 2, S.project.own_walls);
      restore(S.undo, S.redo); restore(S.undo, S.redo);
      ok('… undone: no wall, and its picture gone again', !list().length && same((S.project.own_walls || {}).bwall, [OTHER]), S.project.own_walls);
      await start('copyfit_w3', null); paste(15, 15);
      ok('pasted in a level without own pictures: brings it too', list().length === 1 && same(shows(list()[0]), ONE), [list(), S.project.own_walls]);
      const full = Array.from({ length: CAPS.own_wall_pictures }, (_, i) => ({ image: `p${i}.png` }));
      await start('copyfit_w4', { ewall: [], bwall: full }); paste(15, 15);
      ok('pasted in a level that holds no more pictures: a plain wall, never another\'s picture', list().length === 1 && words(list()[0])[0] === 0 && S.project.own_walls.bwall.length === full.length, list());
    });

    await part('Save as copy', async () => {
      await make('copyfit_test');
      S.project.title = 'Original'; S.dirty = true; await save();
      snapshot(); S.project.title = 'Edited'; touch();
      askName = async () => 'copyfit_test_copy';   // eslint-disable-line no-global-assign
      await saveAsCopy();
      ok('Save as copy: this is the copy', S.project.name === 'copyfit_test_copy' && S.savedAs === 'copyfit_test_copy', [S.project.name, S.savedAs, $('status').textContent]);
      restore(S.undo, S.redo);
      ok('undo of an edit made before it: the edit is undone, the name stays the copy\'s', S.project.name === 'copyfit_test_copy' && S.project.title === 'Original', [S.project.name, S.project.title]);
      ok('… in the name field too', $('l-name').value === 'copyfit_test_copy', $('l-name').value);
      restore(S.redo, S.undo);
      ok('redo: the same', S.project.name === 'copyfit_test_copy' && S.project.title === 'Edited', [S.project.name, S.project.title]);
      restore(S.undo, S.redo);
      const id = S.project.id; S.dirty = true; await save();
      const file = async (n) => { const r = await fetch('/api/project?name=' + n); return r.ok ? r.json() : {}; };
      const a = await file('copyfit_test'), b = await file('copyfit_test_copy');
      ok('saved then: the original\'s file is still the original', a.title === 'Original' && a.id && a.id !== id && !a.forked_from, [a.title, a.id, a.forked_from]);
      ok('… and the copy\'s is the copy', b.id === id && !!b.forked_from && b.name === 'copyfit_test_copy', [b.id, b.name]);
      askName = keep.askName;   // eslint-disable-line no-global-assign
    });

    await part('Auto rooms', async () => {
      await make('copyfit_rooms', 160, 68);
      const p = S.project, W = p.width, H = p.height;
      const roomAt = (x, y) => p.hit[y * W + x] >> 8;
      const paint = () => { for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) p.hit[y * W + x] = ((x >= 80 ? 1 : 7) << 8) | 3; };   // left half room 7, right half room 1
      paint();
      p.boss_room = 1; p.boss_rooms_more = [7]; p.boss_rooms = cleanBossRooms([{ room: 1, doors: [], bind: [] }]);
      autoRooms();
      const right = new Set(), left = new Set();
      for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) (x >= 80 ? right : left).add(roomAt(x, y));
      ok('(the rooms were numbered again)', right.size > 1 && !right.has(1), [[...left], [...right]]);
      ok('the boss room is on the cells it was on', right.has(p.boss_room), [p.boss_room, [...right]]);
      ok('… so is the other boss room', (p.boss_rooms_more || []).length === 1 && left.has(p.boss_rooms_more[0]), [p.boss_rooms_more, [...left]]);
      ok('… and the one with settings of its own', (p.boss_rooms || []).length === 1 && right.has(p.boss_rooms[0].room), p.boss_rooms);
      ok('the status says to check them', /boss room/.test($('status').textContent), $('status').textContent);
      const once = JSON.stringify([p.boss_room, p.boss_rooms_more, p.boss_rooms]);
      autoRooms();
      ok('pressed again: nothing moves', once === JSON.stringify([p.boss_room, p.boss_rooms_more, p.boss_rooms]));
      restore(S.undo, S.redo); restore(S.undo, S.redo);
      ok('undone: the rooms and the boss rooms as before', S.project.boss_room === 1 && same(S.project.boss_rooms_more, [7]) && S.project.hit[10 * W + 100] >> 8 === 1, [S.project.boss_room, S.project.boss_rooms_more]);
    });
  } catch (err) {
    ok('exception', false, err.stack);
  } finally {
    window.confirm = keep.confirm; askName = keep.askName;   // eslint-disable-line no-global-assign
    $('area-one').checked = keep.one;
    S.clipboard = null; S.brush = null; S.area = null; S.dirty = false; S.undo = []; S.redo = []; S.histLast = null;
    try { if (keep.last === null) localStorage.removeItem('hod-last-project'); else localStorage.setItem('hod-last-project', keep.last); } catch (e) { /* private mode */ }
  }
  out.push(['created files (delete after the test)', true, 'copyfit_test.json, copyfit_test_copy.json']);
  return out;
})();
