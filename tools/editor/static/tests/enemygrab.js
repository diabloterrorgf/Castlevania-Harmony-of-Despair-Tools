// Enemy grab switches (docs/research/OPENHOD_ENEMY_GRAB.md section 3, hodlib/enemygrab.py): the Enemy Maker's "Can be grabbed"
// (default / yes / no, kept by the library as "can_grab", carried into a level's copy) and the Level Editor's per-placement
// "Can be grabbed" ("grab" on the placement; the build writes the rows). Run on a freshly loaded editor page (needs the level
// suite_ch1, Chapter 1 copied whole by tests/testlevel.js):
//   await (await fetch('/static/tests/enemygrab.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
// It makes an enemy in the library and deletes it at the end; the open level's edits are not saved.
(async () => {
  const LEVEL = await (await fetch('/static/tests/testlevel.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t));
  const out = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail)]);
  const post = (p, b) => api(p, { method: 'POST', body: JSON.stringify(b) });
  const sleep = async (ms) => { await new Promise((r) => setTimeout(r, ms)); if (S.project) drawNow(); };
  const open = async (name) => {
    S.dirty = false; S.edits = 0;
    const sel = $('sel-project'); sel.value = name; await openNamed(name);
    for (let k = 0; k < 100 && !(S.project && S.project.name === name && S.savedAs === name); k++) await sleep(100);
    await sleep(300);
  };
  const change = (el, v) => { el.value = v; el.dispatchEvent(new Event('change', { bubbles: true })); };
  for (let k = 0; k < 200 && !S.ready; k++) await sleep(100);
  const made = [];
  let frame = null;
  const realConfirm = window.confirm;
  window.confirm = () => true;
  try {
    // ---- the library
    const ne = (await post('/api/enemylib/new', { base: 'DLL_FCzombi', kind: 'variant' })).enemy;
    ok('a new enemy has no can_grab (default)', ne.can_grab === undefined, ne);
    const se = (await post('/api/enemylib/save', { enemy: Object.assign(ne, { name: 'T Grab', can_grab: 'no' }) })).enemy;
    made.push(se.id);
    ok('save: can_grab "no" kept', se.can_grab === 'no', se.can_grab);
    const room = (await post('/api/enemylib/arena', { id: se.id })).project;
    ok('the test room\'s level copy carries it', room.custom_enemies[0].can_grab === 'no', room.custom_enemies[0]);
    const se2 = (await post('/api/enemylib/save', { enemy: Object.assign({}, se, { can_grab: 'yes' }) })).enemy;
    ok('save: "yes" kept', se2.can_grab === 'yes', se2.can_grab);
    const se3 = (await post('/api/enemylib/save', { enemy: Object.assign({}, se2, { can_grab: 'default' }) })).enemy;
    ok('save: "default" is no key', se3.can_grab === undefined, se3.can_grab);
    let refused = false;
    try { await post('/api/enemylib/save', { enemy: Object.assign({}, se3, { can_grab: 'maybe' }) }); } catch (e) { refused = /Can be grabbed must be/.test(e.message) || e.message; }
    ok('save: junk refused', refused === true, refused);

    // ---- the field on the Enemy Maker page
    frame = document.createElement('iframe');
    frame.style.cssText = 'position:fixed;left:-3000px;top:0;width:1000px;height:900px';
    frame.src = '/enemies';
    document.body.appendChild(frame);
    const w = await new Promise((res2, rej) => {
      const t0 = Date.now();
      const tick = () => { try { if (frame.contentWindow.renderForm && frame.contentWindow.eval('S.lib && S.lib.basegame')) return res2(frame.contentWindow); } catch (e) { /* loading */ }
        if (Date.now() - t0 > 20000) rej(new Error('the Enemy Maker page did not load')); else setTimeout(tick, 100); };
      tick();
    });
    const d = w.document, E = (id) => d.getElementById(id), PS = w.eval('S');
    try {
      PS.cur = JSON.parse(JSON.stringify(se3)); PS.dirty = false; await w.renderForm();
      const lbl = [...d.querySelectorAll('#em-form label')].some((l) => /Can be grabbed/.test(l.textContent));
      ok('the field is labelled "Can be grabbed" with Default / Yes / No', lbl && [...E('f-grab').options].map((o) => o.textContent).join() === 'Default,Yes,No');
      ok('default shows Default', E('f-grab').value === '');
      change(E('f-grab'), 'no');
      ok('No: the enemy keeps can_grab "no" and is unsaved', PS.cur.can_grab === 'no' && PS.dirty === true, PS.cur.can_grab);
      change(E('f-grab'), 'yes');
      ok('Yes: "yes"', PS.cur.can_grab === 'yes');
      PS.dirty = false; await w.renderForm();
      ok('shown back as Yes after a redraw', E('f-grab').value === 'yes', E('f-grab').value);
      change(E('f-grab'), '');
      ok('Default: the key goes', !('can_grab' in PS.cur));
    } finally {
      try { PS.cur = null; PS.dirty = false; } catch (e) { /* gone */ }
    }

    // ---- the placement field in the Level Editor
    document.querySelectorAll('dialog[open]').forEach((dlg) => dlg.close());
    await open(LEVEL);
    ok('Chapter 1 copy opened', S.project && S.project.name === LEVEL);
    // the library's setting in a level's copy: added, updated, and through save and load
    const lib = (await post('/api/enemylib/save', { enemy: Object.assign({}, se3, { can_grab: 'no' }) })).enemy;
    const lc = ceFromLib(lib, null);
    ok('added from the library: the level\'s copy keeps "no"', lc.can_grab === 'no', lc.can_grab);
    ok('... "yes" too', ceFromLib(Object.assign({}, lib, { can_grab: 'yes' }), null).can_grab === 'yes');
    ok('an enemy without the setting: no key', !('can_grab' in ceFromLib(se3, null)));
    const pj = JSON.parse(JSON.stringify(serializeProject()));
    pj.custom_enemies = [Object.assign({}, lc, { id: 'g1' }), Object.assign({}, lc, { id: 'g2', can_grab: 'maybe' }), Object.assign({}, ceFromLib(se3, null), { id: 'g3' })];
    sanitizeProject(pj);
    ok('a level opened again: "no" stays, junk and no key stay the default', pj.custom_enemies[0].can_grab === 'no' && !('can_grab' in pj.custom_enemies[1]) && !('can_grab' in pj.custom_enemies[2]), pj.custom_enemies);
    S.mode = 'normal';
    setLayer('enemies');
    const en = place().enemies;
    en.push({ name: 'zombie', x: 2400, y: 900, mid: '00'.repeat(10), flags: 0 });
    const e = en[en.length - 1];
    S.sel = { kind: 'enemy', i: en.length - 1 }; showProps();
    ok('the placement panel shows Can be grabbed (Default) for an enemy', !$('p-grab').classList.contains('hidden') && $('pg-grab').value === '' &&
      [...$('pg-grab').options].map((o) => o.textContent).join() === 'Default,Yes,No' && /Can be grabbed/.test($('p-grab').textContent));
    change($('pg-grab'), 'no');
    ok('No: the placement keeps grab "no"', e.grab === 'no', e.grab);
    showProps();
    ok('... shown back', $('pg-grab').value === 'no');
    change($('pg-grab'), 'yes');
    ok('Yes: "yes"', e.grab === 'yes', e.grab);
    change($('pg-grab'), '');
    ok('Default: the key goes', !('grab' in e));
    S.sel = { kind: 'gimmick', i: 0 }; showProps();
    ok('hidden for anything but an enemy', $('p-grab').classList.contains('hidden'));
  } catch (err) {
    ok('no exception', false, err.stack || String(err));
  } finally {
    if (frame) frame.remove();
    window.confirm = realConfirm;
    for (const id of made) await post('/api/enemylib/delete', { id }).catch(() => {});
    S.dirty = false; S.edits = 0;
    await open(LEVEL);
  }
  return out;
})();
