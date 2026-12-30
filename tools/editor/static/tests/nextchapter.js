// Level settings, "Next chapter" (tools/hodlib/nextchapter.py): "next_chapter": {uuid, name} in the level, or not there. It
// survives undo / redo, save, reopen and a share pack; the level check names a game that can't do it.
// Run on a freshly loaded editor page (its level suite_ch1 is made by tests/testlevel.js):
//   await (await fetch('/static/tests/nextchapter.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
// It saves zz_nextchapter and imports its share pack (projects/zz_nextchapter*.json: the runner deletes them), and reopens
// suite_ch1 at the end.
(async () => {
  const LEVEL = await (await fetch('/static/tests/testlevel.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t));
  const NAME = 'zz_nextchapter';
  const out = [], created = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail)]);
  const sleep = async (ms) => { await new Promise((r) => setTimeout(r, ms)); if (S.project) drawNow(); };
  const open = async (name) => {
    S.dirty = false; S.edits = 0;
    const sel = $('sel-project'); sel.value = name; await openNamed(name);
    for (let k = 0; k < 100 && !(S.project && S.project.name === name && S.savedAs === name); k++) await sleep(100);
    await sleep(300);
  };
  const pick = (el, v) => { el.value = v; el.dispatchEvent(new Event('change', { bubbles: true })); };
  const onDisk = async (name) => (await fetch('/api/project?name=' + encodeURIComponent(name), { cache: 'no-store' })).json();
  for (let k = 0; k < 200 && !S.ready; k++) await sleep(100);
  const realConfirm = window.confirm, target = S.index.target, box = $('l-next');
  window.confirm = () => true;
  try {
    document.querySelectorAll('dialog[open]').forEach((d) => d.close());
    await open(LEVEL);
    const json = JSON.parse(JSON.stringify(serializeProject()));
    json.name = NAME; delete json.id; delete json.uuid; delete json.former_names; delete json.next_chapter;
    await openProject(json, null); await sleep(100);
    const has = () => (S.project.next_chapter || {}).uuid, format = levelFormatOf(S.project);
    const settle = async () => { for (let k = 0; k < 50 && !(S.nextChapters || []).length; k++) await sleep(100); };
    await settle();
    const three = (S.nextChapters || []).find((c) => c.title === 'Chapter 3');
    ok('the list: none, official chapters and the saved levels', box.options[0].value === '' && !!three && S.nextChapters.some((c) => c.title === LEVEL), S.nextChapters);
    ok('a level has none, with no key', box.value === '' && !('next_chapter' in S.project) && format < 20, format);
    pick(box, three.uuid);
    ok('chosen: by uuid, with a name', has() === three.uuid && S.project.next_chapter.name === 'Chapter 3' && levelFormatOf(S.project) === 20 && serializeProject().next_chapter.uuid === three.uuid);
    $('btn-undo').click();
    ok('undo', !has() && box.value === '');
    $('btn-redo').click();
    ok('redo', has() === three.uuid && box.value === three.uuid);
    const note = () => checkLevel().map((m) => m.msg).filter((m) => /Next chapter/.test(m));
    S.index.target = Object.assign({}, target, { next_chapter: false });
    ok('level check: a game that can\'t', note().length === 1 && /newer OpenHoD/.test(note()[0]), note());
    S.index.target = Object.assign({}, target, { next_chapter: true });
    ok('... nothing on one that can', note().length === 0, note());
    S.index.target = target;
    ok('the server says whether the game can', typeof target.next_chapter === 'boolean', target);
    created.push(`projects/${NAME}.json`, `projects/${NAME}.json.bak`);
    await save();
    const disk = await onDisk(NAME);
    ok('saved', disk.next_chapter.uuid === three.uuid && disk.format === 20, disk.format);
    await open(LEVEL);
    ok('another level: none', box.value === '');
    await open(NAME); await sleep(300);
    ok('reopened', has() === three.uuid && box.value === three.uuid);
    ok('it can lead into itself', !!S.project.uuid && [...box.options].some((o) => o.value === S.project.uuid && /This level again/.test(o.textContent)));
    const ex = await api('/api/share/export', { method: 'POST', body: JSON.stringify({ name: NAME }) });
    const zip = await (await fetch(ex.url)).blob();
    const data = await new Promise((res) => { const r = new FileReader(); r.onload = () => res(r.result); r.readAsDataURL(zip); });
    const im = await api('/api/share/import', { method: 'POST', body: JSON.stringify({ data }) });
    created.push(`projects/${im.result.project}.json`);
    ok('a share pack keeps it', im.result.project !== NAME && (await onDisk(im.result.project)).next_chapter.uuid === three.uuid, im.result.project);
    S.project.next_chapter = { uuid: '11111111-2222-4333-8444-555555555555', name: 'Elsewhere' }; drawNextChapters();
    ok('a chapter this PC hasn\'t got keeps its name', /Elsewhere \(not on this PC\)/.test(box.selectedOptions[0].textContent), box.selectedOptions[0].textContent);
    ok('junk is dropped', nextChapterOf({ next_chapter: 35 }) === null && nextChapterOf({ next_chapter: { uuid: '35' } }) === null && nextChapterOf({}) === null);
    pick(box, S.project.uuid);
    const was = S.project.uuid;
    snapshot();
    newLevelUuid(S.project);
    ok('a copy that leads into itself: into the copy, not the original', S.project.uuid !== was && has() === S.project.uuid);
    ok('... in its undo steps too', ![...S.undo, S.histLast].some((s) => s && s.settings && (JSON.parse(s.settings).next_chapter || {}).uuid === was));
    pick(box, three.uuid);
    newLevelUuid(S.project);
    ok('... another chapter stays', has() === three.uuid);
    pick(box, '');
    ok('none: the key is gone', !('next_chapter' in S.project) && levelFormatOf(S.project) === format);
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
