// A Stage boss's "Camera intro" box (docs/research/MULTI_BOSS.md §5): shown for a Stage boss only, on unless the
// placement says "boss_intro": false. Off survives undo / redo, duplicate, area copy and paste, the other difficulty, save,
// reopen and a share pack; unticking Stage boss takes it away; the level check names a game that can't do it.
// Run on a freshly loaded editor page (its level suite_ch1 is made by tests/testlevel.js):
//   await (await fetch('/static/tests/bossintro.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
// It saves zz_boss_intro and imports its share pack (projects/zz_boss_intro*.json: the runner deletes them), and reopens
// suite_ch1 at the end.
(async () => {
  const LEVEL = await (await fetch('/static/tests/testlevel.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t));
  const NAME = 'zz_boss_intro';
  const out = [], created = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail)]);
  const sleep = async (ms) => { await new Promise((r) => setTimeout(r, ms)); if (S.project) drawNow(); };
  const open = async (name) => {
    S.dirty = false; S.edits = 0;
    const sel = $('sel-project'); sel.value = name; await openNamed(name);
    for (let k = 0; k < 100 && !(S.project && S.project.name === name && S.savedAs === name); k++) await sleep(100);
    await sleep(300);
  };
  const tick = (el, v) => { el.checked = v; el.dispatchEvent(new Event('change', { bubbles: true })); };
  const shown = () => [...document.querySelectorAll('.br-intro-row')].every((el) => !el.classList.contains('hidden'));
  const pick = (i) => { S.sel = { kind: 'enemy', i }; showProps(); };
  const at = (list, x) => (list || []).find((e) => e.name === 'ya_skl' && e.x === x);
  for (let k = 0; k < 200 && !S.ready; k++) await sleep(100);
  const realConfirm = window.confirm, target = S.index.target;
  window.confirm = () => true;
  try {
    document.querySelectorAll('dialog[open]').forEach((d) => d.close());
    await open(LEVEL);
    const json = JSON.parse(JSON.stringify(serializeProject()));
    json.name = NAME; delete json.id; delete json.uuid; delete json.former_names;
    json.normal.enemies = [1600, 2400].map((x) => ({ name: 'ya_skl', x, y: 900, flags: 0, params: '0000000000000000', mid: '00'.repeat(10) }));
    json.hard = JSON.parse(JSON.stringify(json.normal)); json.hard.enemies = [];
    await openProject(json, null); await sleep(100);
    S.mode = 'normal'; setLayer('enemies');
    const en = () => S.project.normal.enemies;
    pick(0);
    ok('no Stage boss: no Camera intro box', !!$('br-intro') && !shown());
    tick($('br-boss'), true);
    ok('a Stage boss: the box shows, ticked, and the placement has no key for it', shown() && $('br-intro').checked && !('boss_intro' in en()[0]), en()[0]);
    ok('... with its Target tag ticked', $('br-tag').checked);
    tick($('br-intro'), false);
    ok('unticked: boss_intro false, still a Stage boss', en()[0].boss_intro === false && en()[0].boss === true, en()[0]);
    ok('... no Target tag, still must be beaten, both locked', !$('br-tag').checked && $('br-need').checked && $('br-tag').disabled && $('br-need').disabled);
    $('btn-undo').click(); pick(0);
    ok('undo ticks it again', $('br-intro').checked && !('boss_intro' in en()[0]));
    $('btn-redo').click(); pick(0);
    ok('redo takes it off again', !$('br-intro').checked && en()[0].boss_intro === false);
    pick(1); tick($('br-boss'), true);
    ok('the other Stage boss keeps his own setting', $('br-intro').checked && en()[0].boss_intro === false);
    // the level check: only on a game that can't do it
    const note = () => checkLevel().map((m) => m.msg).filter((m) => /Camera intro off/.test(m));
    S.index.target = Object.assign({}, target, { boss_intro_off: false, name: 'Some Game' });
    ok('level check: names a game that still shows him', note().length === 1 && /^A Stage boss has .*Some Game the camera still visits him/.test(note()[0]), note());
    S.index.target = Object.assign({}, target, { boss_intro_off: true });
    ok('... nothing on a build that can do it', note().length === 0, note());
    S.index.target = target;
    ok('the server says whether the game can', typeof target.boss_intro_off === 'boolean', target);
    // copies
    pick(0); duplicateSel();
    ok('a duplicate keeps it', en().length === 3 && en()[2].boss === true && en()[2].boss_intro === false, en()[2]);
    const ents = copyObjects(S.project.normal, 0, 0, S.project.width, S.project.height, S.project.width * CELL, S.project.height * CELL);
    ok('an area copy keeps it', ents.enemies.filter((e) => e.boss_intro === false).length === 2 && ents.enemies.length === 3, ents.enemies);
    copyToMode('enemy', en()[0], 'hard');
    ok('copied to Hard: kept', S.project.hard.enemies.length === 1 && S.project.hard.enemies[0].boss_intro === false);
    // save, reopen, share pack
    created.push(`projects/${NAME}.json`, `projects/${NAME}.json.bak`);
    await save();
    const disk = await (await fetch('/api/project?name=' + NAME, { cache: 'no-store' })).json();
    ok('saved', at(disk.normal.enemies, 1600).boss_intro === false && !('boss_intro' in at(disk.normal.enemies, 2400)), disk.normal.enemies);
    await open(LEVEL); await open(NAME);
    ok('reopened', at(S.project.normal.enemies, 1600).boss_intro === false && S.project.hard.enemies[0].boss_intro === false);
    const ex = await api('/api/share/export', { method: 'POST', body: JSON.stringify({ name: NAME }) });
    const zip = await (await fetch(ex.url)).blob();
    const data = await new Promise((res) => { const r = new FileReader(); r.onload = () => res(r.result); r.readAsDataURL(zip); });
    const im = await api('/api/share/import', { method: 'POST', body: JSON.stringify({ data }) });
    created.push(`projects/${im.result.project}.json`);
    const back = await (await fetch('/api/project?name=' + encodeURIComponent(im.result.project), { cache: 'no-store' })).json();
    ok('a share pack keeps it', im.result.project !== NAME && at(back.normal.enemies, 1600).boss_intro === false && !('boss_intro' in at(back.normal.enemies, 2400)), im.result.project);
    // no Stage boss any more
    S.mode = 'normal'; setLayer('enemies'); pick(0); tick($('br-boss'), false);
    ok('unticking Stage boss takes the key away', !('boss_intro' in en()[0]) && !('boss' in en()[0]) && !shown(), en()[0]);
  } catch (err) {
    ok('no exception', false, err.stack || String(err));
  } finally {
    S.index.target = target;
    window.confirm = realConfirm;
    S.dirty = false; S.edits = 0;
    await open(LEVEL);
  }
  out.push(['created files (delete after the test)', true, created.join(', ')]);
  return out;
})();
