// The Level Editor side of the Catacombs port (docs/research/CATACOMBS_PORT.md section 9): game mod enemies in the
// palette (L2), a game mod boss, one per stage (L3), a game mod's items in chests (L5), snap to ceiling and replace on
// both difficulties (L8). Run on a freshly loaded editor page:
//   await (await fetch('/static/tests/catacombs.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
// Works on an unsaved throwaway level "ct_test" (nothing is written). The game mod's enemies and items are made up here
// (as the server lists them once the mod's build made its kit): no mod has to be on.
(async () => {
  const out = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail)]);
  const sleep = async (ms) => { await new Promise((r) => setTimeout(r, ms)); if (S.project) drawNow(); };
  for (let k = 0; k < 200 && !S.ready; k++) await sleep(100);
  const realConfirm = window.confirm, saved = { bases: S.index.custom_enemy_bases, mods: S.index.game_mods, items: S.index.items };
  window.confirm = () => true;
  try {
    document.querySelectorAll('dialog[open]').forEach((d) => d.close());
    S.dirty = false;
    $('btn-new').click();
    $('n-name').value = 'ct_test'; $('n-w').value = 120; $('n-h').value = 68;
    document.querySelector('#dlg-new button[value=ok]').click();
    await sleep(1200);
    fit();
    const W = S.project.width;
    for (let y = 0; y < 68; y++) for (let x = 0; x < W; x++) S.project.hit[y * W + x] = (1 << 8) | (y <= 2 || y >= 60 ? 0x03 : 0);   // room 1, ceiling rows 0-2, floor
    for (let x = 60; x < W; x++) for (let y = 0; y < 68; y++) S.project.hit[y * W + x] = (2 << 8) | (S.project.hit[y * W + x] & 0xFF);   // room 2 on the right
    const WORM = 'mod:cotm-enemies/DLL_PWorm', CERB = 'mod:cotm-enemies/DLL_Cerbs';
    const mk = (name, title, boss, extra = {}) => Object.assign({ name, mod: 'cotm-enemies', title, dlc: 'Game mod: CotM enemies', package: 0, art: name, boss,
      installed: true, ready: true, why: null, values: { hp: boss ? 1200 : 22, attack: boss ? 20 : 4 }, picture: false, template: boss ? 'DLL_Region' : 'DLL_FCbat',
      desc: title + ' from CotM', modenemy: true }, extra);
    // (the server's own mod enemies replaced, not added to: a real cotm-enemies kit on this PC would list them twice)
    S.index.custom_enemy_bases = saved.bases.filter((b) => !b.modenemy).concat([mk(WORM, 'Poison Worm', false), mk(CERB, 'Cerberus', true)]);
    S.index.game_mods = Object.assign({}, saved.mods, { 'cotm-enemies': { title: 'CotM enemies', on: true } });
    setLayer('enemies'); renderCatalog(); await sleep(50);

    // L2: the palette
    const modRows = () => [...$('cat-mod').querySelectorAll('li')];
    ok('From game mods lists the mod enemies', modRows().length === 2 && !$('cat-mod-label').classList.contains('hidden') &&
       modRows().some((li) => li.textContent.includes('Poison Worm') && li.textContent.includes('CotM enemies')), modRows().map((l) => l.textContent));
    ok('the boss says so', modRows().some((li) => li.textContent.includes('Cerberus') && li.textContent.includes('boss')));
    // an enemy of a game mod a player added: listed with its own tag
    const ADDED = 'mod:my-mod/DLL_Abcde';
    const MU = '11111111-2222-5333-8444-555555555555', EU = '22222222-3333-5444-8555-666666666666';
    S.index.custom_enemy_bases.push(mk(ADDED, 'Abcde', false, { mod: 'my-mod', added: true, mod_uuid: MU, enemy_uuid: EU, mod_title: 'My mod', dlc: 'Game mod: My mod' }));
    renderCatalog(); await sleep(30);
    const addedRow = modRows().find((li) => li.textContent.includes('Abcde'));
    ok('an enemy of an added game mod is listed, tagged "added game mod"', addedRow && /added game mod/.test(addedRow.textContent) && modRows().length === 3, modRows().map((l) => l.textContent));
    ok('a built-in one keeps its plain tag', modRows().filter((li) => /added game mod/.test(li.textContent)).length === 1);
    {   // picked: a custom enemy of the level from it, named by the mod's and the enemy's UUIDs when saved (examples/mod_enemies)
      addedRow.click(); await sleep(30);
      const a = ceList().find((c) => c.base === ADDED);
      ok('picking the added mod\'s enemy makes a custom enemy of the level from it', a && a.name === 'Abcde', a);
      const lv = JSON.parse(JSON.stringify(S.project));
      identityFill(lv);
      const c = (lv.custom_enemies || []).find((x) => x.base === ADDED);
      ok('saved, it names the added mod and its enemy by UUID', c && c.mod && c.mod.uuid === MU && c.mod.name === 'My mod' && c.enemy && c.enemy.uuid === EU, c);
      if (a) S.project.custom_enemies = S.project.custom_enemies.filter((x) => x !== a);
      $('dlg-enemies').open && $('dlg-enemies').close();
    }
    S.index.custom_enemy_bases = S.index.custom_enemy_bases.filter((b) => b.name !== ADDED);
    renderCatalog(); await sleep(30);
    modRows().find((li) => li.textContent.includes('Poison Worm')).click(); await sleep(30);
    const worm = ceList().find((c) => c.base === WORM);
    ok('picking one makes a custom enemy of the level from it', worm && worm.name === 'Poison Worm' && worm.hp === 22 && worm.desc === 'Poison Worm from CotM' &&
       S.pick && S.pick.name === '@' + worm.id && S.tool === 'enemy', [worm, S.pick]);
    modRows().find((li) => li.textContent.includes('Poison Worm')).click(); await sleep(30);
    ok('picking it again reuses that one', ceList().filter((c) => c.base === WORM).length === 1);
    ok('names: its own, from the game mod', enemyName('@' + worm.id) === 'Poison Worm' && enemyLabel('@' + worm.id).includes('game mod CotM enemies') &&
       enemyName(WORM) === 'Poison Worm', enemyLabel('@' + worm.id));
    ok('placed like a custom enemy: "Your enemies" lists it', [...$('cat-custom').querySelectorAll('li')].some((li) => li.dataset.name === '@' + worm.id));
    ok('the picture: none in its kit, so no picture URL', portraitSrc('@' + worm.id) === null);
    S.index.custom_enemy_bases.find((b) => b.name === WORM).picture = true;
    ok('… and with one, the kit\'s picture, cropped to its art', portraitSrc('@' + worm.id) === '/api/mod_enemy/picture?thumb=1&base=' + encodeURIComponent(WORM));
    {   // a level whose mod enemy has no name of its own (or its base id as name): the mod's title for it
      const lv = Object.assign(JSON.parse(JSON.stringify(S.project)), { custom_enemies: [{ id: 'nm1', base: WORM, name: '' }, { id: 'nm2', base: WORM, name: WORM }, { id: 'nm3', base: WORM, name: 'Wormy' }] });
      sanitizeProject(lv);
      ok('a nameless mod enemy is named with its title', lv.custom_enemies.map((c) => c.name).join('|') === 'Poison Worm|Poison Worm|Wormy', lv.custom_enemies);
    }
    const E = (name, x, y, cond = 0) => ({ name, x: x << 1, y: y | (cond << 14), flags: 0, params: '0000000000000000' });
    S.project.normal.enemies.push(E('@' + worm.id, 300, 200));
    S.project.hard.enemies.push(E('@' + worm.id, 300, 200, 1));
    let ce = ceCheck(S.project);
    ok('the check says the level needs the mod', ce.some((m) => m.sev === 'info' && /comes from the game mod CotM enemies: the level needs that mod/.test(m.msg)), ce);
    S.index.custom_enemy_bases.find((b) => b.name === WORM).installed = false;
    ce = ceCheck(S.project);
    ok('its kit missing while placed: an error', ce.some((m) => m.sev === 'error' && /not made on this PC/.test(m.msg)), ce);
    S.index.custom_enemy_bases.find((b) => b.name === WORM).installed = true;
    S.index.custom_enemy_bases.find((b) => b.name === WORM).ready = false;
    S.index.custom_enemy_bases.find((b) => b.name === WORM).why = 'its module has no host library built on this PC yet';
    ce = ceCheck(S.project);
    ok('not ready: a warning with the reason', ce.some((m) => m.sev === 'warn' && /host library/.test(m.msg)), ce);
    S.index.custom_enemy_bases.find((b) => b.name === WORM).ready = true;
    ceOpen(worm.id); await sleep(30);
    ok('its settings: from the game mod, no colours, no other base', /From the game mod CotM enemies/.test($('ce-lib-text').textContent) &&
       $('ce-art-sec').classList.contains('hidden') && $('ce-base-now').disabled);
    ok('the base list offers it under the mod', [...$('ce-base').querySelectorAll('optgroup')].some((g) => /Game mod: CotM enemies/.test(g.label) &&
       [...g.children].some((o) => o.value === CERB && /\(boss\)/.test(o.textContent))));
    $('dlg-enemies').close(); await sleep(30);

    // L3: a game mod boss, one per stage
    modRows().find((li) => li.textContent.includes('Cerberus')).click(); await sleep(30);
    const cerb = ceList().find((c) => c.base === CERB);
    ok('a boss from the mod is a boss', cerb && isBossName('@' + cerb.id) && !isBossName('@' + worm.id) && isBossName('DLL_Region'));
    S.project.normal.enemies.push(E('@' + cerb.id, 1500, 900));
    S.project.boss_room = 0;
    let st = roomStats();
    ok('the room list counts it as the room\'s boss', st.get(2) && st.get(2).bosses.includes('@' + cerb.id), st.get(2));
    let chk = checkLevel();
    ok('outside the boss room: said, with the room to set', chk.some((m) => m.sev === 'warn' && /Cerberus is the stage's boss .* room 2, and the boss room is not set: set Boss room to 2/.test(m.msg)),
       chk.filter((m) => /boss/.test(m.msg)).map((m) => m.msg));
    S.project.boss_room = 2;
    chk = checkLevel();
    ok('in the boss room: nothing said', !chk.some((m) => /stage's boss \(game mod/.test(m.msg)));
    ok('one game mod boss: no stage limit', !stageLimits(S.project).some((t) => /bosses from game mods/.test(t)));
    S.project.normal.enemies.push(E('@' + cerb.id, 1600, 900));
    ok('two: a stage has one such boss', stageLimits(S.project).some((t) => /normal mode places 2 bosses from game mods \(Cerberus\): a stage has one such boss/.test(t)),
       stageLimits(S.project));
    S.project.normal.enemies.pop();

    // L5: a game mod's items in chests
    S.index.items = saved.items.filter((i) => !i.mod).concat([{ type: 6, index: 117, id: (6 << 16) | 117, kind: 'soul', name: 'Cerberus Soul', package: 0, mod: 'cotm-enemies', mod_title: 'CotM enemies' }]);
    S.project.normal.gimmicks.push({ name: 'treasureBox', x: 400, y: 900, flags: 0, params: '00000004000000000000000000000000' + '00060075000009c4' });
    S.sel = { kind: 'gimmick', i: S.project.normal.gimmicks.length - 1 }; setLayer('gimmicks'); showProps(); await sleep(30);
    const sel = $('p-loot').querySelector('.loot-item');
    ok('the chest lists the mod\'s soul by name', sel && sel.value === String((6 << 16) | 117) && /Cerberus Soul \(CotM enemies\)/.test(sel.selectedOptions[0].textContent),
       sel && sel.selectedOptions[0].textContent);
    S.index.items = saved.items.filter((i) => !i.mod);   // (the mod off: none of its items, also a real kit's)
    showProps(); await sleep(30);
    const sel2 = $('p-loot').querySelector('.loot-item');
    ok('mod off: "Unknown item" as before', sel2 && /Unknown item 0x60075/.test(sel2.selectedOptions[0].textContent), sel2 && sel2.selectedOptions[0].textContent);
    S.project.normal.gimmicks.pop(); S.sel = null; setLayer('enemies');

    // L8: snap to ceiling
    S.mode = 'normal'; $('sel-mode').value = 'normal';
    const wi = S.project.normal.enemies.findIndex((e) => e.name === '@' + worm.id);
    S.sel = { kind: 'enemy', i: wi }; showProps(); await sleep(30);
    ok('the Snap row shows for enemies', !$('p-snap').classList.contains('hidden'));
    const undo0 = S.undo.length;
    $('p-snap-ceil').click(); await sleep(30);
    const wn = S.project.normal.enemies[wi], wh = S.project.hard.enemies.find((e) => e.name === '@' + worm.id);
    ok('moves to the ceiling\'s underside (y 48)', (wn.y & 0x3FFF) === 48 && (wn.x >> 1) === 300, wn);
    ok('its counterpart on Hard moves along and keeps co-op', (wh.y & 0x3FFF) === 48 && (wh.y >> 14) === 1, wh);
    ok('one undo step', S.undo.length === undo0 + 1);
    $('p-snap-ceil').click(); await sleep(30);
    ok('again: already there, no step', S.undo.length === undo0 + 1);
    S.project.hit[3 * W + (300 >> 4)] = (1 << 8) | 0x23;   // (a top half block under the ceiling: its underside is 8 px into the cell)
    wn.y = 200; S.project.hard.enemies.splice(S.project.hard.enemies.indexOf(wh), 1); showProps();
    $('p-snap-ceil').click(); await sleep(30);
    ok('a top half block: its underside (y 56)', (wn.y & 0x3FFF) === 56, wn.y);
    for (let y = 0; y <= 3; y++) S.project.hit[y * W + (300 >> 4)] = 1 << 8;
    wn.y = 200; showProps();
    $('p-snap-ceil').click(); await sleep(30);
    ok('no ceiling above: nothing moves', (wn.y & 0x3FFF) === 200);
    S.sel = null; showProps();

    // L8: replace every X with Y on both difficulties
    const sk = S.index.enemies.find((e) => e.name === 'YA_SK7') ? 'YA_SK7' : S.index.enemies[0].name;
    S.project.normal.enemies.push(E(sk, 500, 900), E(sk, 520, 900));
    S.project.hard.enemies.push(E(sk, 500, 900), E(sk, 540, 900, 1));
    objListShow(true); await sleep(50);
    const grp = () => [...$('obj-list').querySelectorAll('li.ol-group')].find((li) => li.dataset.group === 'enemy:' + sk);
    grp().querySelector('[data-act=replace]').click(); await sleep(30);
    ok('the replace row offers Normal and Hard', !!$('ol-both'));
    $('ol-both').checked = true; $('ol-both').dispatchEvent(new Event('change', { bubbles: true }));
    $('ol-to').value = '@' + worm.id;
    const undo1 = S.undo.length;
    $('obj-list').querySelector('[data-act=replace-go]').click(); await sleep(30);
    const left = ['normal', 'hard'].map((m) => S.project[m].enemies.filter((e) => e.name === sk).length);
    const now = ['normal', 'hard'].map((m) => S.project[m].enemies.filter((e) => e.name === '@' + worm.id).length);
    ok('every one on both difficulties changed', left[0] === 0 && left[1] === 0 && now[0] === 3 && now[1] === 2, [left, now]);
    ok('places and co-op kept', S.project.hard.enemies.some((e) => e.name === '@' + worm.id && (e.x >> 1) === 540 && (e.y >> 14) === 1));
    ok('one undo step for both', S.undo.length === undo1 + 1);
    restore(S.undo, S.redo); await sleep(30);
    ok('undo brings both back', S.project.normal.enemies.filter((e) => e.name === sk).length === 2 && S.project.hard.enemies.filter((e) => e.name === sk).length === 2);
    objListShow(true); await sleep(30);
    grp().querySelector('[data-act=replace]').click(); await sleep(30);
    ok('the choice is remembered', $('ol-both').checked);
    $('ol-both').checked = false; $('ol-both').dispatchEvent(new Event('change', { bubbles: true }));
    $('ol-to').value = '@' + worm.id;
    $('obj-list').querySelector('[data-act=replace-go]').click(); await sleep(30);
    ok('without it: this difficulty only (as before)', S.project.normal.enemies.filter((e) => e.name === sk).length === 0 &&
       S.project.hard.enemies.filter((e) => e.name === sk).length === 2);
    objListShow(false);
  } catch (e) { ok('exception', false, e.stack); }
  finally {
    window.confirm = realConfirm; S.dirty = false;
    S.index.custom_enemy_bases = saved.bases; S.index.game_mods = saved.mods; S.index.items = saved.items;
  }
  return out;
})();
