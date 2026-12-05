// Levels' identity (docs/research/UUID_IDENTITY_DESIGN.md piece B2): a new level gets a uuid, custom enemies get
// v5(level uuid, "enemy/<id>"), Save as copy makes a level of its own (new uuid and id, forked_from) and leaves the
// original, a second file with one uuid asks "Is this a copy?" once (D3: yes forks, no is remembered), library links
// carry the library enemy's uuid and match by it, game mod enemies get {mod, enemy} references, and the Level settings
// show the short uuid (D4). Run on a freshly loaded editor page (its level suite_ch1 is made by tests/testlevel.js):
//   await (await fetch('/static/tests/identity.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
// It saves zz_id_a, zz_id_a_copy, zz_id_b, zz_id_c (projects/: the runner deletes them: the result's `created`) and reopens suite_ch1.
(async () => {
  const LEVEL = await (await fetch('/static/tests/testlevel.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t));
  const out = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail)]);
  const sleep = async (ms) => { await new Promise((r) => setTimeout(r, ms)); if (S.project) drawNow(); };
  const open = async (name) => {
    S.dirty = false; S.edits = 0;
    await refreshProjects();
    const sel = $('sel-project'); sel.value = name; await openNamed(name);   // (awaited: the page may have opened it already)
    for (let k = 0; k < 100 && !(S.project && S.project.name === name && S.savedAs === name); k++) await sleep(100);
    await sleep(300);
  };
  const disk = async (n) => (await fetch('/api/project?name=' + encodeURIComponent(n), { cache: 'no-store' })).json();
  const post = (n, body) => api('/api/project?name=' + encodeURIComponent(n), { method: 'POST', body: JSON.stringify(body) });
  const isV4 = (u) => uuidOf(u) === u && u[14] === '4';
  for (let k = 0; k < 200 && !S.ready; k++) await sleep(100);
  const realConfirm = window.confirm, realAsk = window.askName;
  window.confirm = () => true;
  try {
    document.querySelectorAll('dialog[open]').forEach((d) => d.close());
    await open(LEVEL);
    ok('(suite_ch1 opened and has a uuid now)', isV4(S.project.uuid) || !!uuidOf(S.project.uuid), S.project.uuid);
    // a new level with two custom enemies
    const json = JSON.parse(JSON.stringify(serializeProject()));
    Object.assign(json, { name: 'zz_id_a', title: 'Identity A' });
    delete json.id; delete json.uuid; delete json.former_names; delete json.forked_from; delete json.same_level_as;
    json.custom_enemies = [{ id: 'e1', base: 'DLL_FCbat', name: 'Bat A' }, { id: 'e2', base: 'DLL_FCbat', name: 'Bat B', library: { id: 'zzlibid', version: 2 } }];
    await openProject(json, null); await sleep(100);
    const A = S.project.uuid;
    ok('a level without a uuid gets a random (v4) one on open', isV4(A), A);
    ok('custom enemies get v5(level uuid, enemy/<id>)', S.project.custom_enemies.every((c) => c.uuid === uuidV5(A, 'enemy/' + c.id) && c.uuid[14] === '5'),
       S.project.custom_enemies.map((c) => c.uuid));
    ok('Level settings show the short uuid (D4)', $('l-uuid').textContent === A.slice(0, 8) && $('l-uuid').title.includes(A), $('l-uuid').textContent);
    await save();
    let d = await disk('zz_id_a');
    ok('saved: uuid and the enemies\' uuids on disk', d.uuid === A && d.custom_enemies.every((c) => c.uuid === uuidV5(A, 'enemy/' + c.id)), [d.uuid, d.custom_enemies]);
    ok('saved: no D3 ask for a level alone with its uuid', !d._uuid_shared);
    const bare = JSON.parse(JSON.stringify(d)); delete bare.uuid; bare.custom_enemies.forEach((x) => delete x.uuid);
    ok('saved: the format the level has without identity keys (5: a library link; they need no number)', d.format === 5 && levelFormatOf(bare) === 5 && S.index.level_format === 11, d.format);
    const idA = d.id;

    // library links: the library enemy's uuid, matched by it
    const L = uuidV4(), lib = { id: 'zzlibid', version: 2, uuid: L.toUpperCase(), name: 'Lib Bat', base: 'DLL_FCbat', kind: 'variant' };
    const c2 = ceFromLib(lib);
    ok('a library link carries the library enemy\'s uuid and name', c2.library.uuid === L && c2.library.name === 'Lib Bat', c2.library);
    ok('a link matches its library enemy by uuid, not by id', ceLibIs(c2, lib) && !ceLibIs(c2, Object.assign({}, lib, { uuid: uuidV4() })) &&
       ceLibIs(c2, Object.assign({}, lib, { id: 'renamed' })));
    ok('a link from before uuids still matches by id', ceLibIs({ library: { id: 'zzlibid' } }, lib) && !ceLibIs({ library: { id: 'other' } }, lib));
    const savedLib = CE.lib;
    CE.lib = { enemies: [lib] };
    identityFill(S.project);
    ok('a link without a uuid gets it from the library on save (by its id, once)', S.project.custom_enemies[1].library.uuid === L, S.project.custom_enemies[1].library);
    CE.lib = savedLib;

    // game mod enemies: {mod, enemy} references from the mod's listing
    const modBase = (S.index.custom_enemy_bases || []).find((b) => b.modenemy);
    if (modBase) {
      const p = { uuid: A, custom_enemies: [{ id: 'm1', base: modBase.name, name: 'x' }] };
      identityFill(p);
      ok('a game mod enemy gets {mod, enemy} references by uuid (the base stays)', uuidOf(p.custom_enemies[0].mod && p.custom_enemies[0].mod.uuid) &&
         uuidOf(p.custom_enemies[0].enemy && p.custom_enemies[0].enemy.uuid) && p.custom_enemies[0].base === modBase.name, p.custom_enemies[0]);
      const back = { custom_enemies: [JSON.parse(JSON.stringify(p.custom_enemies[0]))], normal: {}, width: 1, height: 1 };
      sanitizeProject(back);
      ok('... and the references survive a reopen (sanitize)', back.custom_enemies[0] && back.custom_enemies[0].mod && back.custom_enemies[0].mod.uuid === p.custom_enemies[0].mod.uuid,
         back.custom_enemies[0]);
    } else ok('(no game mod enemy listed here: mod references not checked)', true);

    // Save as copy
    window.askName = async () => 'zz_id_a_copy';
    await saveAsCopy(); await sleep(300);
    d = await disk('zz_id_a_copy');
    const orig = await disk('zz_id_a');
    ok('Save as copy: a new file with a new uuid and id', isV4(d.uuid) && d.uuid !== A && d.id && d.id !== idA, [d.uuid, d.id]);
    ok('Save as copy: forked_from names the original', d.forked_from && d.forked_from.uuid === A && d.forked_from.name === 'Identity A', d.forked_from);
    ok('Save as copy: its enemies follow the new uuid', d.custom_enemies.every((c) => c.uuid === uuidV5(d.uuid, 'enemy/' + c.id)));
    ok('Save as copy: the original file stays, unchanged identity', orig.uuid === A && orig.id === idA && orig.name === 'zz_id_a', [orig.uuid, orig.id]);
    ok('Save as copy: the editor now has the copy', S.project.name === 'zz_id_a_copy' && S.savedAs === 'zz_id_a_copy' && $('l-forked').textContent.includes('Identity A'));
    ok('Save as copy: neither file is asked about (two uuids)', !d._uuid_shared && !orig._uuid_shared);

    // D3: a second file with the original's uuid (as an Explorer copy that was saved, or a pack imported twice)
    await post('zz_id_b', Object.assign({}, orig, { name: 'zz_id_b', id: 'zzidb' + Date.now().toString(36) }));
    await post('zz_id_c', Object.assign({}, orig, { name: 'zz_id_c', id: 'zzidc' + Date.now().toString(36) }));
    let b = await disk('zz_id_b');
    ok('the server names the other files with that uuid', JSON.stringify(b._uuid_shared) === JSON.stringify(['zz_id_a', 'zz_id_c']), b._uuid_shared);
    await open('zz_id_b');
    ok('D3: opening it asks "Is this a copy?"', $('dlg-idcopy').open && /zz_id_a/.test($('idcopy-text').textContent), $('idcopy-text').textContent);
    $('idcopy-yes').click(); await sleep(100);
    ok('D3 yes: a new uuid and id, forked_from the other', !$('dlg-idcopy').open && isV4(S.project.uuid) && S.project.uuid !== A &&
       S.project.forked_from && S.project.forked_from.uuid === A && S.dirty);
    await save();
    b = await disk('zz_id_b');
    ok('D3 yes, saved: not asked again', !b._uuid_shared && b.uuid !== A, b._uuid_shared);
    await open('zz_id_c');
    ok('D3: the third file is asked about too', $('dlg-idcopy').open && /zz_id_a/.test($('idcopy-text').textContent));
    $('idcopy-no').click(); await sleep(100);
    ok('D3 no: same uuid kept, the other file remembered', S.project.uuid === A && (S.project.same_level_as || []).includes(A));   // (keyed by uuid since 2469cc8)
    await save();
    const c = await disk('zz_id_c'), a2 = await disk('zz_id_a');
    ok('D3 no, saved: neither file is asked about again', !c._uuid_shared && !a2._uuid_shared && c.uuid === A, [c._uuid_shared, a2._uuid_shared]);
    // a later save of the "same" level with the original's id must not be turned into a new identity by the id check
    await open('zz_id_c');
    S.project.id = idA; touch(); await save();
    const c3 = await disk('zz_id_c');
    ok('the same level in two files may share the id (the id check knows the answer)', c3.id === idA && c3.uuid === A, [c3.id, c3.uuid]);
    ok('no dialog left open', !$('dlg-idcopy').open);

    // Saving a level that is already saved asks about its UUID (the Save button and Ctrl+S; Play and autosave do not)
    await open('zz_id_c');
    const U0 = S.project.uuid, id0 = S.project.id;
    touch(); let sp = saveWithAsk(); await sleep(100);
    ok('Save of a saved level asks about the UUID', $('dlg-keepuuid').open && /zz_id_c/.test($('keepuuid-text').textContent));
    $('dlg-keepuuid').close(); await sp; await sleep(300);   // (Escape = keep)
    let k = await disk('zz_id_c');
    ok('Escape keeps the UUID and still saves', k.uuid === U0 && k.id === id0 && !$('dlg-keepuuid').open && !S.dirty, [k.uuid, S.dirty]);
    touch(); sp = saveWithAsk(); await sleep(100);
    $('keepuuid-keep').click(); await sp; await sleep(300);
    k = await disk('zz_id_c');
    ok('Keep: same uuid and id', k.uuid === U0 && k.id === id0 && !k.forked_from, k.forked_from);
    touch(); sp = saveWithAsk(); await sleep(100);
    $('keepuuid-new').click(); await sp; await sleep(300);
    k = await disk('zz_id_c');
    ok('New UUID: a new uuid and id, forked_from the old one, its enemies follow', isV4(k.uuid) && k.uuid !== U0 && k.id !== id0 &&
       k.forked_from && k.forked_from.uuid === U0 && (k.custom_enemies || []).every((c) => c.uuid === uuidV5(k.uuid, 'enemy/' + c.id)), [k.uuid, k.id, k.forked_from]);
    ok('New UUID: the editor has it and is saved', S.project.uuid === k.uuid && !S.dirty && S.savedAs === 'zz_id_c');
    ok('save() itself never asks (Play, autosave)', await (async () => { touch(); const q = save(); await sleep(50); const asked = $('dlg-keepuuid').open; await q; return !asked; })());
    const rb = new Set(Array.from({ length: 200 }, () => newId()));
    ok('local ids: random, keep their formats', rb.size === 200 && [...rb].every((x) => /^[0-9a-z]{16,}$/.test(x)) && /^p[0-9a-z]{7}$/.test('p' + randB36(7)));
  } catch (e) {
    ok('suite ran without an exception', false, e.stack || String(e));
  } finally {
    window.confirm = realConfirm; window.askName = realAsk;
    if ($('dlg-idcopy').open) $('dlg-idcopy').close();
    try { await open(LEVEL); } catch (e) { /* (left as it is) */ }
  }
  const failed = out.filter((r) => !r[1]);
  console.table(out);
  return { passed: out.length - failed.length, failed: failed.length, failures: failed,
    created: ['zz_id_a', 'zz_id_a_copy', 'zz_id_b', 'zz_id_c'] };   // (projects/<name>.json: the runner deletes them, run_suites.remove_created)
})();
