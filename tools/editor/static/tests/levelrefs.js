// A level's references by UUID (docs/research/UUID_IDENTITY_DESIGN.md piece C5, ITEM_SLOTS_SPEC.md §10b): on open the
// server rewrites an item-slot item's words to the number this PC's Mod Loader gives it (and the item map with them), a
// save makes the item map again (new words of slot items get their UUIDs) and the editor keeps it, legacy needs_hodmods
// ids become needs_mods UUIDs (D5), a game mod enemy's base follows its {mod, enemy} UUIDs, and the pickers' slot items
// carry their UUIDs. Run on a freshly loaded editor page (its level suite_ch1 is made by tests/testlevel.js):
//   await (await fetch('/static/tests/levelrefs.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
// It saves zz_lr_a and zz_lr_b (projects/: the runner deletes them: the result's `created`) and reopens suite_ch1.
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
  const hex8 = (v) => (v >>> 0).toString(16).padStart(8, '0');
  const chest = (...items) => ({ name: 'treasureBox', x: 96, y: 96, params: hex8(0) + hex8(0) + hex8(0) + hex8(0) + items.map((v) => hex8(v) + hex8(500)).join('') + hex8(0) });
  const wordsOf = (g) => [4, 6, 8].map((k) => parseInt(String(g.params).slice(k * 8, k * 8 + 8), 16)).filter((v) => Number.isFinite(v));
  const REF = 'baba0f77-e5ec-4b96-bbc5-0a0252485b81', SECOND = 'dc63a87a-cf30-4920-bee4-ded3f0825280';   // (the Jump Boots, the Speed Boots: builtinmods.PLACES;
  // another format 2 mod's item has no number here before a start gave it one)
  const TYPE = 13;   // (consumables)
  const TIME_LIMIT = 'time-limit';   // (Custom time limit until 2026-12-06: now part of Enhanced Level Editor Features)
  const ELEF = '0269e513-dc78-5ec0-896b-21ec5404af07';
  for (let k = 0; k < 200 && !S.ready; k++) await sleep(100);
  const realConfirm = window.confirm;
  window.confirm = () => true;
  try {
    document.querySelectorAll('dialog[open]').forEach((d) => d.close());
    await open(LEVEL);
    const base = JSON.parse(JSON.stringify(serializeProject()));
    delete base.id; delete base.uuid; delete base.former_names; delete base.forked_from; delete base.same_level_as;
    // a level saved on a PC where the Jump Boots were consumable 77: its word and map say 77
    const a = JSON.parse(JSON.stringify(base));
    Object.assign(a, { name: 'zz_lr_a', title: 'Level refs A', uuid: uuidV4(), id: newId(), needs_hodmods: [TIME_LIMIT],
                       item_slots: { [REF]: { kind: 'consumable', index: 77, name: 'Jump Boots' } } });
    a.normal = Object.assign({}, a.normal, { gimmicks: [...((a.normal || {}).gimmicks || []), chest(TYPE << 16 | 77)] });
    const saved = await post('zz_lr_a', a);
    ok('a save keeps a word the map has (its numbering), and answers with the map', saved.item_slots && saved.item_slots[REF] &&
       saved.item_slots[REF].index === 77, saved);
    const d = await disk('zz_lr_a');
    const n = d.item_slots && d.item_slots[REF] ? d.item_slots[REF].index : -1;
    const ch = d.normal.gimmicks[d.normal.gimmicks.length - 1];
    ok('open: the Jump Boots\' word is rewritten to this PC\'s number, with the map', n >= 0 && n !== 77 && wordsOf(ch)[0] === (TYPE << 16 | n), [n, ch.params]);
    ok('open: legacy needs_hodmods ids become needs_mods UUIDs (D5)', !d.needs_hodmods && Array.isArray(d.needs_mods) &&
       d.needs_mods.length === 1 && d.needs_mods[0].uuid === ELEF && /Enhanced Level Editor/.test(d.needs_mods[0].name), [d.needs_hodmods, d.needs_mods]);

    // in the editor: a new chest with the Speed Boots' number now (no map entry yet); a save gives it its UUID, and the
    // editor keeps the map the server made
    await open('zz_lr_a');
    ok('the editor opened the rewritten level', S.project.item_slots && S.project.item_slots[REF] && S.project.item_slots[REF].index === n,
       S.project.item_slots);
    const secondNow = (n === 4999) ? 4998 : null;   // (their places before a start gave them numbers)
    if (secondNow !== null) {
      S.project.normal.gimmicks.push(chest(TYPE << 16 | secondNow));
      touch(); await save(); await sleep(200);
      const d2 = await disk('zz_lr_a');
      ok('save: a new slot item\'s word gets its UUID in the map', d2.item_slots && d2.item_slots[SECOND] && d2.item_slots[SECOND].index === 4998 &&
         d2.item_slots[REF] && d2.item_slots[REF].index === 4999, d2.item_slots);
      ok('save: the editor keeps the server\'s map', S.project.item_slots && S.project.item_slots[SECOND] && S.project.item_slots[SECOND].index === 4998,
         S.project.item_slots);
      S.project.normal.gimmicks = S.project.normal.gimmicks.filter((g) => !(baseName(g.name) === 'treasureBox' && wordsOf(g).includes(TYPE << 16 | 4998)));
      touch(); await save(); await sleep(200);
      const d3 = await disk('zz_lr_a');
      ok('save: an item the level no longer gives leaves the map', d3.item_slots && !d3.item_slots[SECOND] && d3.item_slots[REF], d3.item_slots);
    } else {
      ok('(this PC numbers the Jump Boots at ' + n + ', not 4999: the Speed Boots steps are skipped)', true);
    }

    // a game mod enemy whose base names an old mod id: its UUIDs decide (when a mod enemy's kit is on this PC)
    const me = ((S.index && S.index.custom_enemy_bases) || []).find((b) => b.modenemy && uuidOf(b.mod_uuid) && uuidOf(b.enemy_uuid));
    if (me) {
      const b = JSON.parse(JSON.stringify(base));
      const module = me.name.split('/')[1];
      Object.assign(b, { name: 'zz_lr_b', title: 'Level refs B', uuid: uuidV4(), id: newId(),
                         custom_enemies: [{ id: 'm1', base: 'mod:zz-old-id/' + module, name: 'Mod one',
                                            mod: { uuid: me.mod_uuid, name: me.mod_title || 'mod' }, enemy: { uuid: me.enemy_uuid, name: me.title } }] });
      await post('zz_lr_b', b);
      const e = await disk('zz_lr_b');
      ok('open: a mod enemy\'s base follows its UUIDs (the mod\'s id here)', e.custom_enemies && e.custom_enemies[0].base === me.name,
         [e.custom_enemies && e.custom_enemies[0].base, me.name]);
    } else {
      ok('(no game mod enemy kit on this PC: the mod enemy step is skipped)', true);
    }
    const slot = (S.index.items || []).filter((it) => it.slot);
    ok('pickers: item-slot items carry their UUID and mod (' + slot.length + ' here)', slot.every((it) => uuidOf(it.uuid) && uuidOf(it.mod_uuid) && it.mod_title));
  } catch (e) {
    ok('suite ran without an exception', false, e.stack || String(e));
  } finally {
    window.confirm = realConfirm;
    try { await open(LEVEL); } catch (e) { /* (left as it is) */ }
  }
  const failed = out.filter((r) => !r[1]);
  console.table(out);
  return { passed: out.length - failed.length, failed: failed.length, failures: failed,
    created: ['zz_lr_a', 'zz_lr_b'] };   // (projects/<name>.json: the runner deletes them, run_suites.remove_created)
})();
