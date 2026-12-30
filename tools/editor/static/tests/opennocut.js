// Opening a level never cuts it (B-le-open-cuts-level): a level made for a game that takes more (OpenHoD) is opened with
// the older game's limits, saved, and read back from disk: every chest pool, pool item, own wall picture, music zone,
// boss room and path point is still there, and the level check says what the game doesn't take. Run on a freshly loaded
// editor page (its level suite_ch1 is made by tests/testlevel.js):
//   await (await fetch('/static/tests/opennocut.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
// It saves zz_nocut (projects/: the runner deletes it: the result's `created`) and reopens suite_ch1.
(async () => {
  const LEVEL = await (await fetch('/static/tests/testlevel.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t));
  const NAME = 'zz_nocut', out = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail)]);
  const sleep = async (ms) => { await new Promise((r) => setTimeout(r, ms)); if (S.project) drawNow(); };
  const open = async (name) => {
    S.dirty = false; S.edits = 0;
    await refreshProjects();
    $('sel-project').value = name; await openNamed(name);
    for (let k = 0; k < 100 && !(S.project && S.project.name === name && S.savedAs === name); k++) await sleep(100);
    await sleep(300);
  };
  const disk = async (n) => (await fetch('/api/project?name=' + encodeURIComponent(n), { cache: 'no-store' })).json();
  for (let k = 0; k < 200 && !S.ready; k++) await sleep(100);
  const realConfirm = window.confirm, capsWas = Object.assign({}, CAPS);
  window.confirm = () => true;
  const seq = (n, f) => Array.from({ length: n }, (_, k) => f(k));
  const counts = (p) => ({ pools: (p.chest_pools || []).length, items: ((p.chest_pools || [{ items: [] }])[0].items || []).length,
    linked: p.normal.gimmicks.filter((g) => g.pool).length, ewall: ((p.own_walls || {}).ewall || []).length, bwall: ((p.own_walls || {}).bwall || []).length,
    zones: (p.music_zones || []).length, rooms: (p.boss_rooms || []).length, paths: (p.normal.paths || []).length,
    points: ((p.normal.paths || [{ points: [] }])[0].points || []).length });
  try {
    document.querySelectorAll('dialog[open]').forEach((d) => d.close());
    await open(LEVEL);
    const json = JSON.parse(JSON.stringify(serializeProject()));
    for (const k of ['id', 'uuid', 'former_names', 'forked_from', 'same_level_as']) delete json[k];
    json.name = NAME; json.title = 'No cut';
    json.chest_pools = seq(500, (k) => ({ id: 'p' + k, name: 'Pool ' + k, items: seq(k ? 1 : 300, (i) => 65536 + i) }));
    const chests = json.normal.gimmicks.filter((g) => baseName(g.name) === 'treasureBox').slice(0, 2);
    [0, 499].forEach((n, i) => { chests[i].pool = 'p' + n; chests[i].params = cpWords(chests[i], json.chest_pools[n]); });
    json.own_walls = { ewall: seq(90, (k) => ({ image: `e${k}.png` })), bwall: seq(80, (k) => ({ image: `b${k}.png` })) };
    json.music_zones = seq(200, (k) => ({ x: k * 16, y: 0, w: 16, h: 16, cue: 'BGM_1_A1' }));
    json.boss_rooms = seq(300, (k) => ({ room: k + 1, end: 'clear', camera: true, bar: true, doors: [], bind: [] }));
    json.normal.paths = seq(100, (k) => ({ id: k + 1, points: seq(k ? 2 : 40, (i) => [100 + i * 8, 100]), mode: 'loop', speed: 60, pause: 0, resume: true }));
    const want = counts(json);
    await api('/api/project?name=' + NAME + '&overwrite=1', { method: 'POST', body: JSON.stringify(json) });
    ok('the test level is on disk whole', JSON.stringify(counts(await disk(NAME))) === JSON.stringify(want), want);

    Object.assign(CAPS, { music_zones: 64, chest_pools: 100, chest_pool_items: 100, patrol_paths: 64, patrol_links: 512, own_wall_pictures: 32, path_points: 32, boss_rooms: 256 });   // (the older game's)
    await open(NAME);
    ok('opened for the older game: nothing is cut', JSON.stringify(counts(S.project)) === JSON.stringify(want), counts(S.project));
    ok('opening says nothing was left out', !/left out/.test($('status').textContent), $('status').textContent);
    touch(); await save();
    const d = await disk(NAME);
    ok('saved: everything is still in the file', JSON.stringify(counts(d)) === JSON.stringify(want), counts(d));
    for (const k of ['chest_pools', 'own_walls', 'music_zones']) ok(`saved: ${k} unchanged`, JSON.stringify(d[k]) === JSON.stringify(json[k]));
    const msgs = checkLevel().map((m) => m.msg), has = (re) => msgs.some((m) => re.test(m));
    ok('level check: too many chest pools', has(/500 level pools.* 100/), msgs.filter((m) => /pool/.test(m)).slice(0, 4));
    ok('level check: too many items in a pool', has(/Pool 0.*300 items.* 100/));
    ok('level check: too many own pictures', has(/90 own pictures.* 32/) && has(/80 own pictures.* 32/));
    ok('level check: too many music zones', has(/200 music zones.* 64/));
    ok('level check: too many patrol paths', has(/100 patrol paths.* 64/));
    ok('level check: too many points on a path', has(/40 points.* 32/));
    ok('the index names the target game, and every limit message does too', !!S.index.target && !!S.index.target.name &&
      msgs.filter((m) => /: at most \d+ on /.test(m)).length >= 7 && msgs.filter((m) => /: at most \d+ on /.test(m)).every((m) => m.includes(' on ' + S.index.target.name)), S.index.target);
    ok('level check: too many boss rooms', has(/300 boss rooms.* 256/));

    Object.assign(CAPS, { music_zones: 1024, chest_pools: 1000, chest_pool_items: 1000, patrol_paths: 1024, patrol_links: 4096, own_wall_pictures: 100 });
    const hi = checkLevel().map((m) => m.msg);
    ok('for a game that takes them, the check says nothing about them', !hi.some((m) => /500 level pools|300 items|90 own pictures|200 music zones|100 patrol paths/.test(m)));
    ok('an OpenHoD build before level-tables: 32 points and 256 boss rooms still', hi.some((m) => /40 points.* 32/.test(m)) && hi.some((m) => /300 boss rooms.* 256/.test(m)));
    setCaps({ music_zones: null, patrol_paths: null, patrol_links: null, path_points: null, boss_rooms: null, gate_id: 65535 });
    ok('level-tables (null from the server: no cap): the check says nothing about them', CAPS.boss_rooms === Infinity && !checkLevel().some((m) => /40 points|300 boss rooms|200 music zones|100 patrol paths/.test(m.msg)));
  } catch (e) {
    ok('suite ran without an exception', false, e.stack || String(e));
  } finally {
    Object.assign(CAPS, capsWas);
    window.confirm = realConfirm;
    S.dirty = false;
    try { await open(LEVEL); } catch (e) { /* (left as it is) */ }
  }
  const failed = out.filter((r) => !r[1]);
  return { passed: out.length - failed.length, failed: failed.length, failures: failed, created: [NAME] };
})();
