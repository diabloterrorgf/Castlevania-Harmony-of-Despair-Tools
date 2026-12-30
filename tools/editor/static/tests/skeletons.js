// Level settings, "Skeletons fight on" (tools/hodlib/skeletons.py): "skeletons_go_on": true in the level, or not there. It
// survives undo / redo, save, reopen and a share pack; the level check names a game that can't do it.
// Run on a freshly loaded editor page (its level suite_ch1 is made by tests/testlevel.js):
//   await (await fetch('/static/tests/skeletons.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
// It saves zz_skeletons and imports its share pack (projects/zz_skeletons*.json: the runner deletes them), and reopens
// suite_ch1 at the end.
(async () => {
  const LEVEL = await (await fetch('/static/tests/testlevel.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t));
  const NAME = 'zz_skeletons';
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
  const onDisk = async (name) => (await fetch('/api/project?name=' + encodeURIComponent(name), { cache: 'no-store' })).json();
  for (let k = 0; k < 200 && !S.ready; k++) await sleep(100);
  const realConfirm = window.confirm, target = S.index.target, box = $('l-skeletons');
  window.confirm = () => true;
  try {
    document.querySelectorAll('dialog[open]').forEach((d) => d.close());
    await open(LEVEL);
    const json = JSON.parse(JSON.stringify(serializeProject()));
    json.name = NAME; delete json.id; delete json.uuid; delete json.former_names; delete json.skeletons_go_on;
    await openProject(json, null); await sleep(100);
    const has = () => S.project.skeletons_go_on, format = levelFormatOf(S.project);
    ok('a level has it off, with no key', !box.checked && !('skeletons_go_on' in S.project) && format < 19, format);
    tick(box, true);
    ok('ticked', has() === true && levelFormatOf(S.project) === 19 && serializeProject().skeletons_go_on === true);
    $('btn-undo').click();
    ok('undo', !has() && !box.checked);
    $('btn-redo').click();
    ok('redo', has() === true && box.checked);
    const note = () => checkLevel().map((m) => m.msg).filter((m) => /Skeletons fight on/.test(m));
    S.index.target = Object.assign({}, target, { skeletons: false });
    ok('level check: a game that can\'t', note().length === 1 && /newer OpenHoD/.test(note()[0]), note());
    S.index.target = Object.assign({}, target, { skeletons: true });
    ok('... nothing on one that can', note().length === 0, note());
    S.index.target = target;
    ok('the server says whether the game can', typeof target.skeletons === 'boolean', target);
    created.push(`projects/${NAME}.json`, `projects/${NAME}.json.bak`);
    await save();
    const disk = await onDisk(NAME);
    ok('saved', disk.skeletons_go_on === true && disk.format === 19, disk.format);
    await open(LEVEL);
    ok('another level: off', !box.checked);
    await open(NAME);
    ok('reopened', has() === true && box.checked);
    const ex = await api('/api/share/export', { method: 'POST', body: JSON.stringify({ name: NAME }) });
    const zip = await (await fetch(ex.url)).blob();
    const data = await new Promise((res) => { const r = new FileReader(); r.onload = () => res(r.result); r.readAsDataURL(zip); });
    const im = await api('/api/share/import', { method: 'POST', body: JSON.stringify({ data }) });
    created.push(`projects/${im.result.project}.json`);
    ok('a share pack keeps it', im.result.project !== NAME && (await onDisk(im.result.project)).skeletons_go_on === true, im.result.project);
    tick(box, false);
    ok('unticked: the key is gone', !('skeletons_go_on' in S.project) && levelFormatOf(S.project) === format);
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
