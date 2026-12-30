// "Counts as" (T-tools-shared-enemy-uuid): a level's custom enemy can be the same enemy as one of another level ("same_as":
// {uuid, name}), so OpenHoD counts both together. The choice lists the other saved levels' enemies, the enemy takes that one's
// uuid (also in the level script), it is kept by a save and a reopen, one level can't hold one enemy twice, and a level without
// it is saved as before. Run on a freshly loaded editor page (its level suite_ch1 is made by tests/testlevel.js):
//   await (await fetch('/static/tests/sameenemy.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
// It saves zz_same_a and zz_same_b (projects/: the runner deletes them: the result's `created`) and reopens suite_ch1.
(async () => {
  const LEVEL = await (await fetch('/static/tests/testlevel.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t));
  const out = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail === undefined ? null : detail)]);
  const sleep = async (ms) => { await new Promise((r) => setTimeout(r, ms)); if (S.project) drawNow(); };
  const until = async (f) => { for (let k = 0; k < 100 && !f(); k++) await sleep(100); return !!f(); };
  const open = async (name) => {
    S.dirty = false; S.edits = 0;
    await refreshProjects();
    const sel = $('sel-project'); sel.value = name; await openNamed(name);
    await until(() => S.project && S.project.name === name && S.savedAs === name);
    await sleep(300);
  };
  const disk = async (n) => (await fetch('/api/project?name=' + encodeURIComponent(n), { cache: 'no-store' })).json();
  const pick = (v) => { $('ce-same').value = v; $('ce-same').dispatchEvent(new Event('change', { bubbles: true })); };
  const errors = () => ceCheck(S.project).filter((x) => /Counts as|counts as/.test(x.msg));
  for (let k = 0; k < 200 && !S.ready; k++) await sleep(100);
  const realConfirm = window.confirm;
  window.confirm = () => true;
  try {
    document.querySelectorAll('dialog[open]').forEach((d) => d.close());
    await open(LEVEL);
    const base = JSON.parse(JSON.stringify(serializeProject()));
    for (const k of ['id', 'uuid', 'former_names', 'forked_from', 'same_level_as', 'level_script']) delete base[k];
    const make = async (name, enemies) => {
      const j = Object.assign(JSON.parse(JSON.stringify(base)), { name, title: name, custom_enemies: enemies });
      await openProject(j, null); await sleep(100); await save();
      return S.project.uuid;
    };
    const A = await make('zz_same_a', [{ id: 'e1', base: 'DLL_FCbat', name: 'Cave Bat' }, { id: 'e2', base: 'DLL_FCbat', name: 'Tower Bat' }]);
    const plain = await disk('zz_same_a');
    ok('a level without it: no key, its format as before', plain.format < 18 && plain.custom_enemies.every((c) => !('same_as' in c)), plain.format);
    const batA = uuidV5(A, 'enemy/e1'), towerA = uuidV5(A, 'enemy/e2');
    const B = await make('zz_same_b', [{ id: 'b1', base: 'DLL_FCbat', name: 'Cave Bat' }, { id: 'b2', base: 'DLL_FCbat', name: 'Other Bat' }]);
    const own = uuidV5(B, 'enemy/b1');
    S.project.level_script = `--@spawn ${own.toUpperCase()}\n-- ${own}\n`;

    ceOpen('b1');
    ok('the list has the other level\'s enemies', await until(() => [...$('ce-same').options].some((o) => o.value === batA)), [...$('ce-same').options].map((o) => o.textContent));
    ok('it starts as an enemy of its own, none of this level in the list', $('ce-same').value === '' && ![...$('ce-same').options].some((o) => o.value === own || / in zz_same_b/.test(o.textContent)));
    const near = $('ce-same').querySelector('optgroup');
    ok('the one with the same name and base stands under "likely"', near && /likely/.test(near.label) && near.querySelector('option').value === batA, near && near.label);
    pick(batA);
    const b1 = () => S.project.custom_enemies.find((c) => c.id === 'b1');
    ok('chosen: same_as and its uuid', b1().same_as && b1().same_as.uuid === batA && b1().same_as.name === 'Cave Bat' && b1().uuid === batA, b1());
    ok('the level script names it by the new uuid', S.project.level_script === `--@spawn ${batA}\n-- ${batA}\n`, S.project.level_script);
    ok('said below it', !$('ce-same-note').classList.contains('hidden'));
    ok('one name: nothing to say in the check', errors().length === 0, errors());
    // the other enemy of the level can't be the same one
    CE.sel = 'b2'; ceRenderForm();
    ok('taken for this level\'s other enemies', [...$('ce-same').options].find((o) => o.value === batA).disabled);
    pick(towerA);
    ok('another name than the other level\'s: a warning', errors().length === 1 && errors()[0].sev === 'warn' && /Tower Bat/.test(errors()[0].msg), errors());
    S.project.custom_enemies.find((c) => c.id === 'b2').same_as = { uuid: batA, name: 'Cave Bat' };
    ok('one enemy twice in a level: an error', errors().some((x) => x.sev === 'error' && /one enemy to the game/.test(x.msg)), errors());
    ceSameRender(); pick('');
    ok('back to an enemy of its own', !('same_as' in S.project.custom_enemies[1]) && S.project.custom_enemies[1].uuid === uuidV5(B, 'enemy/b2'), S.project.custom_enemies[1]);
    CE.sel = 'b1'; ceRenderForm();
    $('ce-dup').onclick();
    ok('a duplicate is an enemy of its own', ceCur().id !== 'b1' && !('same_as' in ceCur()), ceCur());
    S.project.custom_enemies = S.project.custom_enemies.filter((c) => c.id !== ceCur().id); CE.sel = 'b1';
    const upd = ceFromLib({ id: 'zzlib', version: 1, base: 'DLL_FCbat', kind: 'variant', name: 'Cave Bat' }, b1());
    ok('an update from the library keeps it', upd.same_as && upd.same_as.uuid === batA, upd);
    $('dlg-enemies').close();

    await save();
    const d = await disk('zz_same_b'), db = d.custom_enemies.find((c) => c.id === 'b1');
    ok('saved: the choice, the uuid and format 18', db.same_as && db.same_as.uuid === batA && db.uuid === batA && d.format === 18, [db, d.format]);
    await open('zz_same_a'); await open('zz_same_b');
    ok('reopened: kept', b1().same_as && b1().same_as.uuid === batA && b1().uuid === batA, b1());
    ok('reopened: no newer-editor note', !S.compatNotes.some((n) => /newer level editor/.test(n.msg)), S.compatNotes.map((n) => n.msg));
    // the first level's own enemy, which level B counts with, is made the same as another: said, and the list still knows it
    await open('zz_same_a');
    ceOpen('e1');
    await until(() => [...$('ce-same').options].some((o) => /zz_same_b/.test(o.textContent)));
    ok('an enemy that is this one already is not offered', ![...$('ce-same').options].some((o) => o.value === batA), [...$('ce-same').options].map((o) => o.textContent));
    pick(uuidV5(B, 'enemy/b2'));
    ok('levels that still count as it are named', /zz_same_b/.test($('status').textContent), $('status').textContent);
    $('btn-undo').onclick(); await sleep(50);
    ok('undo takes it back', !S.project.custom_enemies.some((c) => c.same_as), S.project.custom_enemies);
    $('dlg-enemies').close();
    // damaged, and a level that is not here
    const back = { custom_enemies: [{ id: 'x1', base: 'DLL_FCbat', name: 'X', same_as: { uuid: 'nope' } }, { id: 'x2', base: 'DLL_FCbat', name: 'Y', same_as: { uuid: own.toUpperCase(), name: 'Z' } }], normal: {}, width: 1, height: 1 };
    sanitizeProject(back);
    ok('a damaged one goes, a good one is kept', !('same_as' in back.custom_enemies[0]) && back.custom_enemies[1].same_as.uuid === own, back.custom_enemies);
  } catch (e) {
    ok('suite ran without an exception', false, e.stack || String(e));
  } finally {
    window.confirm = realConfirm;
    document.querySelectorAll('dialog[open]').forEach((d) => d.close());
    try { await open(LEVEL); } catch (e) { /* (left as it is) */ }
  }
  const failed = out.filter((r) => !r[1]);
  console.table(out);
  return { passed: out.length - failed.length, failed: failed.length, failures: failed, created: ['zz_same_a', 'zz_same_b'] };
})();
