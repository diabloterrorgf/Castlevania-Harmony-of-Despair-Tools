// Enemies from the enemy library (the Enemy Maker, /enemies) in the level editor's Custom enemies dialog: adding a
// cloned enemy and a variant, what a clone may not do, the level check, keeping the fields through load and save, and
// "Update from library". Run on a freshly loaded editor page (needs the Origins DLC and at
// least one cloned enemy in the library with a built module; its level suite_ch1 is made by tests/testlevel.js):
//   await (await fetch('/static/tests/enemylib.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
// It makes one variant in the library and deletes it at the end; the level is changed only in memory and reloaded.
(async () => {
  const LEVEL = await (await fetch('/static/tests/testlevel.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t));   // (Chapter 1, copied from this PC's game files)
  const out = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail)]);
  const sleep = async (ms) => { await new Promise((r) => setTimeout(r, ms)); if (S.project) drawNow(); };
  const open = async (name) => {
    S.dirty = false; S.edits = 0;
    const sel = $('sel-project'); sel.value = name; await openNamed(name);   // (awaited: the page may have opened it already)
    for (let k = 0; k < 100 && !(S.project && S.project.name === name && S.savedAs === name); k++) await sleep(100);
    await sleep(300);
  };
  const post = (p, b) => api(p, { method: 'POST', body: JSON.stringify(b) });
  for (let k = 0; k < 200 && !S.ready; k++) await sleep(100);
  const realConfirm = window.confirm;
  window.confirm = () => true;
  let variant = null;
  try {
    document.querySelectorAll('dialog[open]').forEach((d) => d.close());
    await open(LEVEL);
    S.project.custom_enemies = [];   // (in memory only)
    // a variant in the library, with colours of its own
    const nv = await post('/api/enemylib/new', { base: 'DLL_FCskl', kind: 'variant' });
    variant = (await post('/api/enemylib/save', { enemy: Object.assign(nv.enemy, { name: 'Lib Skeleton', hp: 12, art: { hue: 60 } }) })).enemy;
    ceOpen();
    for (let k = 0; k < 50 && !(CE.lib && CE.lib.enemies.some((e) => e.id === variant.id)); k++) await sleep(100);
    const clone = (CE.lib.enemies || []).find((e) => e.kind === 'clone' && (e.modules || []).length);
    ok('the dialog lists the library (a clone with modules, the new variant)', !!clone && [...$('ce-lib').options].some((o) => o.value === variant.id), CE.lib && CE.lib.enemies.length);
    if (!clone) throw new Error('make a cloned enemy and build its module in the Enemy Maker first');

    // the clone
    const u0 = S.undo.length;
    $('ce-lib').value = clone.id; $('ce-lib-add').click(); await sleep(50);
    let c = ceList().find((x) => x.clone);
    ok('Add: a level copy of the clone (its game name, address, look and library link)', !!c && c.clone.name === clone.clone.name &&
       c.clone.image_base === clone.clone.image_base && c.library.id === clone.id && c.library.version === clone.version &&
       c.hp === clone.hp && JSON.stringify(c.art || null) === JSON.stringify(clone.art || null), c);
    ok('Add: one undo step', S.undo.length === u0 + 1);
    ok('a clone\'s colours are its own: the colour section is hidden, "moves like" locked', $('ce-art-sec').classList.contains('hidden') && $('ce-base-now').disabled);
    ok('the form says where it came from', !$('ce-lib-note').classList.contains('hidden') && /Own module/.test($('ce-lib-text').textContent) && $('ce-lib-update').classList.contains('hidden'));
    const n1 = ceList().length;
    $('ce-lib-add').click(); await sleep(20);
    ok('the same clone cannot be added twice', ceList().length === n1);
    CE.sel = c.id; $('ce-dup').click(); await sleep(20);
    ok('a clone cannot be duplicated', ceList().length === n1);
    ok('clones do not count against the 5 variants per base', cePerBase(c.base) === 0);
    ok('its look key is its own, not its base folder\'s', ceLookKey(c).startsWith('clone:' + c.id) && ceLookKey(c) !== ceKey(c.base));

    // the variant: its colours go to the base's sprite folder in the level
    $('ce-lib').value = variant.id; $('ce-lib-add').click(); await sleep(50);
    const v = ceList().find((x) => x.library && x.library.id === variant.id);
    ok('Add (variant): a copy with no clone, the colours on the sprite folder', !!v && !v.clone && v.hp === 12 &&
       S.project.enemy_art && S.project.enemy_art.DLL_FCskl && S.project.enemy_art.DLL_FCskl.hue === 60, [v, S.project.enemy_art]);
    ok('the variant counts against its base', cePerBase('DLL_FCskl') === 1);

    // placed: the level check
    S.project.normal.enemies.push({ x: 600, y: 600, name: '@' + c.id, flags: 0, params: '0000000000000000' });
    const msgs = checkLevel().map((m) => m.msg);
    ok('level check: own-module info, no module error', msgs.some((m) => /own-module enemy|copy of a DLC enemy: players need that DLC/.test(m)) && !msgs.some((m) => /no built module/.test(m)), msgs.filter((m) => /module/.test(m)));
    const placed = enemySprite('@' + c.id);
    ok('placed clone draws (its own look or the base until loaded)', placed !== undefined);

    // load and save keep the new fields
    const saved = JSON.parse(JSON.stringify(serializeProject()));
    sanitizeProject(saved);
    const back = saved.custom_enemies.find((x) => x.id === c.id);
    ok('save and load keep clone, art and library', back && back.clone && back.clone.name === c.clone.name && back.library.id === clone.id &&
       JSON.stringify(back.art || null) === JSON.stringify(c.art || null), back);
    const crafted = { width: 10, height: 10, normal: { players: [], enemies: [], spawners: [], gimmicks: [] },
      custom_enemies: [{ id: 'k1', base: 'DLL_FCbat', clone: { name: 'DLL_bad name', image_base: '0x86000000' }, library: { id: 'Bad Id!' } }],
      enemy_art: { DLL_FCbat: { hue: 10, pages: { 'f_FCbat.csr': 'page.png', '../x.csr': 'a.png', 'f_ok.csr': '../evil.png' } } } };
    sanitizeProject(crafted);
    ok('a damaged clone, library link or page is dropped', !crafted.custom_enemies[0].clone && !crafted.custom_enemies[0].library &&
       JSON.stringify(crafted.enemy_art.DLL_FCbat.pages) === JSON.stringify({ 'f_FCbat.csr': 'page.png' }), crafted);

    // update from library
    c = ceList().find((x) => x.id === c.id);
    c.library.version = 0; c.hp = 1;
    CE.sel = c.id;   // (the variant added last is the one shown)
    ceRenderForm();
    ok('a newer library version shows "Update from library"', !$('ce-lib-update').classList.contains('hidden') && /newer version/.test($('ce-lib-text').textContent));
    const u2 = S.undo.length;
    $('ce-lib-update').click(); await sleep(50);
    const cu = ceList().find((x) => x.id === c.id);
    ok('Update: the library\'s values and version, same id, one undo step', cu.hp === clone.hp && cu.library.version === clone.version && S.undo.length === u2 + 1, cu);
    ok('Update keeps it placed', S.project.normal.enemies.some((e) => e.name === '@' + cu.id));
    $('dlg-enemies').close();
  } catch (e) {
    ok('no exception', false, e.stack || String(e));
  } finally {
    window.confirm = realConfirm;
    if (variant) await post('/api/enemylib/delete', { id: variant.id }).catch(() => {});
    document.querySelectorAll('dialog[open]').forEach((d) => d.close());
    await open(LEVEL);   // (throws the in-memory changes away)
    S.dirty = false;
  }
  return out;
})();
