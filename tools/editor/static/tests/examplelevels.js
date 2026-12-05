// The example levels (examples/levels, which the editor copies into projects/ once at its start: server.py
// add_example_levels; the package ships them, tools/make_package.py EXAMPLE_LEVELS) open in the editor and pass its
// level check. Group Switch Example (examples/build_group_switch_example.py): two zombies in group 1 open a door,
// one in group 2 turns on a mirror. Run on a freshly loaded editor page:
//   await (await fetch('/static/tests/examplelevels.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
// Nothing is saved.
(async () => {
  const out = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail)]);
  const sleep = async (ms) => { await new Promise((r) => setTimeout(r, ms)); if (S.project) drawNow(); };
  const NAME = 'Group Switch Example';
  for (let k = 0; k < 200 && !S.ready; k++) await sleep(100);
  const realConfirm = window.confirm;
  window.confirm = () => true;
  try {
    document.querySelectorAll('dialog[open]').forEach((d) => d.close());
    S.dirty = false; S.edits = 0;
    ok('listed in the level list', [...$('sel-project').options].some((o) => o.value === NAME));
    $('sel-project').value = NAME;
    await openNamed(NAME);
    for (let k = 0; k < 100 && !(S.project && S.project.name === NAME && S.savedAs === NAME); k++) await sleep(100);
    await sleep(300);
    ok('opens', S.project && S.project.name === NAME);
    for (const mode of ['normal', 'hard']) {
      const p = S.project[mode];
      const groups = p.enemies.map((e) => (e.gates || []).join(','));
      ok(`${mode}: zombies in groups 1, 1 and 2`, JSON.stringify(groups) === '["1","1","2"]', groups);
      const sw = p.gimmicks.filter((g) => g.name === 'enemySwitch').map((g) => [hexWords(g.params)[0], switchGroup(g)]);
      ok(`${mode}: two switches, send on, waiting for groups 1 and 2`, JSON.stringify(sw) === '[[1,1],[1,2]]', sw);
      const names = p.gimmicks.map((g) => g.name);
      ok(`${mode}: the door under switch 1, the mirror under switch 2`,
        JSON.stringify(names) === '["enemySwitch","+bossDoor","enemySwitch","+warpMirror"]', names);
      const mir = p.gimmicks.find((g) => g.name === '+warpMirror');
      ok(`${mode}: the mirror is "off until switched on"`, (hexWords(mir.params)[3] >>> 0) === 0x53574F4E);
    }
    const lc = checkLevel();
    const bad = lc.filter((m) => m.sev === 'error' || m.sev === 'warn').map((m) => m.msg);
    ok('level check: no errors or warnings', !bad.length, bad);
    ok('level check: it says the level needs Enhanced Level Editor Features',
      lc.some((m) => /Enemy switch groups.*Enhanced Level Editor Features/.test(m.msg)), lc.map((m) => m.msg));
    S.mode = 'normal';
    const si = S.project.normal.gimmicks.findIndex((g) => g.name === 'enemySwitch');
    S.sel = { kind: 'gimmick', i: si }; showProps();
    ok('switch 1 note counts its 2 enemies', /Waits for the 2 enemies of group 1/.test($('p-gnote').textContent), $('p-gnote').textContent);
  } catch (err) {
    ok('no exception', false, err.stack || String(err));
  } finally {
    window.confirm = realConfirm;
    S.dirty = false; S.edits = 0;
  }
  return out;
})();
