// A library enemy made from scratch keeps its own projectiles in a level (runner 11's bug: ceFromLib dropped own.shots,
// so its AI's shoot failed to export with "no projectiles yet"). ceFromLib on own_level_shape.json's library enemy makes
// that file's level entry (the one hodlib/enemylib.to_level makes: own_level_shape.py checks the Python side), and the
// level file keeps own.shots through serializeProject and sanitizeProject (a reopen); damaged names are dropped.
// Run on an editor page:
//   await (await fetch('/static/tests/ownshotslevel.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
// Writes nothing: the level's custom enemies are put back as they were.
(async () => {
  const out = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail)]);
  const sorted = (v) => (Array.isArray(v) ? v.map(sorted) : v && typeof v === 'object'
    ? Object.fromEntries(Object.keys(v).sort().map((k) => [k, sorted(v[k])])) : v);
  const same = (a, b) => JSON.stringify(sorted(a)) === JSON.stringify(sorted(b));
  const LEVEL = await (await fetch('/static/tests/testlevel.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t));
  for (let k = 0; k < 200 && !S.ready; k++) await new Promise((r) => setTimeout(r, 100));
  if (!(S.project && S.project.name === LEVEL)) {   // (the suite level, made by testlevel.js; nothing is saved to it)
    S.dirty = false; S.edits = 0;
    const sel = $('sel-project'); sel.value = LEVEL; await openNamed(LEVEL);   // (awaited: the page may have opened it already)
    for (let k = 0; k < 100 && !(S.project && S.project.name === LEVEL && S.savedAs === LEVEL); k++) await new Promise((r) => setTimeout(r, 100));
  }
  const fx = await (await fetch('/static/tests/own_level_shape.json', { cache: 'no-store' })).json();
  const saved = S.project && JSON.parse(JSON.stringify(S.project.custom_enemies || []));
  try {
    const c = ceFromLib(fx.library);
    const { id, ...rest } = c;
    ok('ceFromLib: the level entry to_level makes (own_level_shape.json)', same(rest, fx.level), { js: rest, py: fx.level });
    ok('ceFromLib: its own projectiles\' names kept', same(c.own.shots, ['spit', 'big rock']), c.own);
    const kept = ceFromLib(fx.library, { id: 'zzkeep1' });
    ok('ceFromLib on an update keeps the level\'s id and the shots', kept.id === 'zzkeep1' && same(kept.own.shots, c.own.shots));
    const none = ceFromLib(Object.assign({}, fx.library, { own: Object.assign({}, fx.library.own, { shots: [] }) }));
    ok('no projectiles: no shots key (as to_level)', !('shots' in none.own), none.own);
    // the level file: saved and reopened
    S.project.custom_enemies = saved.concat([Object.assign(c, { id: 'zzshp1' })]);
    const sp = serializeProject();
    const se = (sp.custom_enemies || []).find((x) => x.id === 'zzshp1');
    ok('saved: own.shots in the level file', se && se.own && same(se.own.shots, ['spit', 'big rock']), se);
    const back = JSON.parse(JSON.stringify(sp));
    sanitizeProject(back);
    const be = (back.custom_enemies || []).find((x) => x.id === 'zzshp1');
    ok('reopened (sanitizeProject): own.shots kept', be && be.own && same(be.own.shots, ['spit', 'big rock']), be);
    // (from a file, whole: pictures, frames and script, hodlib/scriptenemies.py)
    const whole = JSON.parse(JSON.stringify(sp)), def = { v: 1, own: { v: 1, name: c.own.name, images: ['a.png'], frames: [{ src: 0 }] }, lua: '-- x\nlocal e = hod.enemy("x")\n' };
    whole.custom_enemies.find((x) => x.id === 'zzshp1').own.def = def;
    sanitizeProject(whole);
    ok('an enemy with its whole description keeps it, letter for letter', same(whole.custom_enemies.find((x) => x.id === 'zzshp1').own.def, def));
    ok('such a level says that older editors are too old', levelFormatOf(whole) === 17 && levelFormatOf(back) < 17, levelFormatOf(whole));
    for (const [bad, what] of [[['Bad!'], 'a name outside a-z, 0-9 and spaces'], [['spit', 'spit'], 'a name twice'],
                               [Array.from({ length: 9 }, (_, i) => 's' + i), 'nine shots'], ['spit', 'not a list']]) {
      const crafted = JSON.parse(JSON.stringify(sp));
      crafted.custom_enemies.find((x) => x.id === 'zzshp1').own.shots = bad;
      sanitizeProject(crafted);
      const ce = crafted.custom_enemies.find((x) => x.id === 'zzshp1');
      ok('reopened with damaged shots (' + what + '): the enemy kept, without shots', ce && ce.own && !('shots' in ce.own), ce && ce.own);
    }
    ok('ceOwnShots: library objects and level names give the same names',
       same(ceOwnShots([{ name: 'spit' }, 'big rock']), ['spit', 'big rock']) && ceOwnShots([]) === null && ceOwnShots(null) === null);
  } catch (e) {
    ok('no exception', false, e.stack || String(e));
  } finally {
    if (S.project) { S.project.custom_enemies = saved; S.dirty = false; }
  }
  return out;
})();
