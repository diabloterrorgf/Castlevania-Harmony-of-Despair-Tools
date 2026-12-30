// Custom enemies: the dialog, the catalog, placing, the level check and undo (hodlib/customenemies.py does the rest).
// Run on a freshly loaded editor page (needs the Origins and One Who is Many DLC; its level suite_ch1 is made by tests/testlevel.js):
//   await (await fetch('/static/tests/customenemies.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
// It changes the level only in memory and reloads it from disk at the end, unsaved.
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
  const fire = (el, type, value) => { if (value !== undefined) el.value = value; el.dispatchEvent(new Event(type, { bubbles: true })); };
  const msgs = (re) => checkLevel().filter((it) => re.test(it.msg));
  for (let k = 0; k < 200 && !S.ready; k++) await sleep(100);
  const realConfirm = window.confirm;
  window.confirm = () => true;
  try {
    document.querySelectorAll('dialog[open]').forEach((d) => d.close());
    await open(LEVEL);
    await sleep(500);
    const lim = ceLimits();
    ok('the index lists the DLC enemies a custom one can borrow', (S.index.custom_enemy_bases || []).filter((b) => !b.basegame && !b.modenemy).length === 40 &&
       S.index.custom_enemy_bases.some((b) => b.name === 'DLL_FCzombi' && b.installed && b.values.hp > 0), (S.index.custom_enemy_bases || []).length);
    ok('and the 50 base-game ones (7 bosses among them) (they need the HoD proxy)', S.index.custom_enemy_bases.filter((b) => b.basegame && b.proxy).length === 50 &&
       S.index.custom_enemy_bases.some((b) => b.name === 'zombi' && b.basegame && b.installed && b.values.hp > 0));
    ok('limits: 10 per level (99 when the tools are set to OpenHoD), 5 per base (none on the newest OpenHoD), packages 9, 10, 17-99',
       (lim.per_level === 10 || lim.per_level === 99) && (lim.per_base === 5 || (lim.per_level === 99 && lim.per_base === Infinity)) && lim.packages.length === 85 &&
       lim.packages.slice().sort((a, b) => a - b).slice(0, 7).join() === '9,10,17,18,19,20,21' && lim.packages_text === '9, 10 and 17-99' && (lim.kill_count_packages === 20 || (lim.kill_count_packages === null && lim.per_level === 99)));

    // a new one from R. Zombie: the original's values
    ceOpen();
    ok('the dialog opens with the base list', $('dlg-enemies').open && $('ce-base').options.length === 90 + S.index.custom_enemy_bases.filter((b) => b.modenemy).length &&
       [...$('ce-base').querySelectorAll('optgroup')].some((g) => /^Base game( \(needs the HoD proxy\)| \(not installed\)|$)/.test(g.label)));
    const u0 = S.undo.length;
    $('ce-base').value = 'DLL_FCzombi'; $('ce-add').click(); await sleep(50);
    let c = ceList()[0];
    const zb = ceBaseInfo('DLL_FCzombi').values, cid = c && c.id;
    const fresh = () => (c = ceList().find((x) => x.id === cid) || c);   // (undo puts copies in place)
    ok('New: a custom enemy with the original\'s values', ceList().length === 1 && c.base === 'DLL_FCzombi' && c.hp === zb.hp && c.attack === zb.attack &&
       c.resist.join() === zb.resist.join() && c.bestiary === true, c);
    ok('New: one undo step', S.undo.length === u0 + 1);
    ok('the catalog shows it under "Your enemies"', [...$('cat-custom').querySelectorAll('li')].some((li) => li.dataset.name === '@' + c.id));
    ok('the form shows it', !$('ce-form').classList.contains('hidden') && $('ce-name').value === c.name && +$('ce-hp').value === c.hp);
    $('ce-add').click(); await sleep(20);   // (another, then undo takes it away)
    ok('undo takes a new one away', ceList().length === 2 && (restore(S.undo, S.redo), ceList().length === 1));
    fresh();
    ceOpen(c.id);

    // fields
    fire($('ce-name'), 'input', 'Pink Zombie'); fire($('ce-name'), 'change');
    ok('name', c.name === 'Pink Zombie' && enemyName('@' + c.id) === 'Pink Zombie');
    const u1 = S.undo.length;
    fire($('ce-hp'), 'input', '5'); fire($('ce-hp'), 'input', '55'); fire($('ce-hp'), 'input', '555'); fire($('ce-hp'), 'change');
    ok('HP: typing is one undo step', c.hp === 555 && S.undo.length === u1 + 1, [c.hp, S.undo.length - u1]);
    fire($('ce-hp'), 'input', '0'); fire($('ce-hp'), 'change');
    ok('HP 0 is not taken (the field goes back)', c.hp === 555 && $('ce-hp').value === '555');
    const potion = S.index.items.find((it) => it.kind === 'consumable');
    fire($('ce-common'), 'change', String(potion.id >>> 0));
    fire($('ce-common-chance'), 'input', '12.5'); fire($('ce-common-chance'), 'change');
    ok('drops: item and chance (per mille)', c.common === potion.id >>> 0 && c.common_chance === 125, [c.common, c.common_chance]);
    const soul = S.index.items.find((it) => it.kind === 'soul');
    ok('the soul list holds souls only', [...$('ce-soul').options].slice(1).every((o) => S.index.items.find((it) => it.id >>> 0 === +o.value).kind === 'soul') && !!soul);
    fire($('ce-r3'), 'input', '-75'); fire($('ce-r3'), 'change');
    ok('resistance (fire) and its weak colour', c.resist[3] === -75 && $('ce-r3').className === 'weak');
    $('ce-bestiary').checked = false; fire($('ce-bestiary'), 'change');
    ok('bestiary off', c.bestiary === false);
    $('ce-bestiary').checked = true; fire($('ce-bestiary'), 'change');

    // colours: shared by the sprite files
    fire($('ce-hue'), 'input', '120'); fire($('ce-hue'), 'change');
    ok('hue: stored for the sprite folder', (S.project.enemy_art || {}).DLL_FCzombi && S.project.enemy_art.DLL_FCzombi.hue === 120);
    for (let k = 0; k < 200 && !CE.sprites[ceKey('DLL_FCzombi')]; k++) await sleep(100);
    const m = enemySprite('@' + c.id);
    ok('the recoloured sprite comes from the server', !!(CE.sprites[ceKey('DLL_FCzombi')] && m && m.im && m.frames >= 1), Object.keys(CE.sprites));
    for (let k = 0; k < 40 && !$('ce-swatches').querySelector('input.sw'); k++) await sleep(100);
    const sw = $('ce-swatches').querySelector('input.sw');
    ok('swatches: the colours the sprite uses', !!sw);
    if (sw) {
      sw.value = '#ff00ff'; fire(sw, 'change');
      ok('a colour set by hand', S.project.enemy_art.DLL_FCzombi.colors[sw.dataset.k] === '#ff00ff');
      const sw2 = $('ce-swatches').querySelector(`input.sw[data-k="${sw.dataset.k}"]`);
      sw2.dispatchEvent(new MouseEvent('contextmenu', { bubbles: true, cancelable: true }));
      ok('right-click undoes it', !(S.project.enemy_art.DLL_FCzombi.colors || {})[sw.dataset.k]);
    }

    // place it
    $('dlg-enemies').close(); await sleep(50);
    setLayer('enemies');
    $('cat-custom').querySelector('li').click();
    ok('picking it from the catalog', S.pick && S.pick.name === '@' + c.id);
    const L = S.project.normal.enemies, ps = S.project.normal.players[0], n0 = L.length;
    L.push(Object.assign(clone(S.pick.template), { x: ((ps[0] >> 1) + 200) << 1, y: ps[1] & 0x3FFF }));
    S.sel = { kind: 'enemy', i: L.length - 1 }; showProps();
    ok('the inspector names it and offers Edit', /Pink Zombie/.test($('props-kind').textContent) && !!$('p-ce-edit'));
    ok('it costs object memory like its base', enemyBytes(baseOf('@' + c.id), 0) === enemyBytes('DLL_FCzombi', 0));
    ok('level check: the install note, no unknown-enemy warning', msgs(/installs into package/).length === 1 && !msgs(/not a known enemy/).length);
    L.push({ x: ((ps[0] >> 1) + 260) << 1, y: ps[1] & 0x3FFF, name: 'DLL_FCzombi', flags: 0, params: '0000000000000000' });
    const own = ceOwnColours('DLL_FCzombi');   // (OpenHoD with dlc-variant-names: the variant has sprite names of its own)
    ok('level check: original + recoloured custom share sprite files (warned, but where the variant has its own)', msgs(/share sprite files/).length === (own ? 0 : 1));
    S.project.enemy_art = {};
    ok('…not when the colours are the original\'s', !msgs(/share sprite files/).length);
    L.length = n0 + 1;
    L.push({ x: 100, y: 100, name: '@nothere', flags: 0, params: '0000000000000000' });
    ok('level check: a placed custom enemy the level lacks is an error', msgs(/custom enemy type the level does not have/).some((x) => x.sev === 'error'));
    L.length = n0 + 1;

    // bosses: a custom Legion and Beelzebub clash like the originals
    S.project.custom_enemies.push(Object.assign(ceFromBase('DLL_Region'), { id: 'zzlegion' }));
    L.push({ x: 2000, y: 600, name: '@zzlegion', flags: 0, params: '0000000000000000' }, { x: 2400, y: 600, name: 'DLL_PsBeel', flags: 0, params: '0000000000000000' });
    ok('a custom DLC boss counts for the boss clash', stageLimits(S.project).some((s) => /DLL_Region and DLL_PsBeel/.test(s)));
    L.length = n0 + 1;
    S.project.custom_enemies = S.project.custom_enemies.filter((x) => x.id !== 'zzlegion');

    // the object list can turn a type into a custom one
    const zi = S.project.normal.enemies.findIndex((e) => e.name === 'zombi');
    if (zi >= 0) {
      const before = S.project.normal.enemies.filter((e) => e.name === 'zombi').length;
      ok('object list: replace zombi with the custom type', olReplace('enemy:zombi', '@' + c.id) &&
         S.project.normal.enemies.filter((e) => e.name === '@' + c.id).length >= before + 1);
      restore(S.undo, S.redo);
      fresh();
    }

    // limits
    ceOpen(c.id);
    for (let k = 0; k < 6; k++) { $('ce-base').value = 'DLL_FCzombi'; $('ce-add').click(); }
    const most = ceLimits();   // (OpenHoD: no limit per base, more a level)
    ok('at most 5 of one base (OpenHoD: no limit)', ceList().filter((x) => x.base === 'DLL_FCzombi').length === Math.min(7, most.per_base));
    for (const b of ['DLL_FCbat', 'DLL_FCskl', 'DLL_FCcrow', 'DLL_FCghost', 'DLL_FCmummy', 'DLL_FCnomi']) { $('ce-base').value = b; $('ce-add').click(); }
    if (most.per_level > 10) ok('more than 10 in a level (OpenHoD)', ceList().length === Math.min(7, most.per_base) + 6 && !$('ce-add').disabled, String(ceList().length));
    else ok('at most 10 in a level', ceList().length === 10 && $('ce-add').disabled);

    // shared colours: Black Knight and Axe-Man draw from one set of sprite files
    S.project.custom_enemies = [c];
    ceRenderList();   // (New is enabled again)
    $('ce-base').value = 'DLL_FClance'; $('ce-add').click();
    $('ce-base').value = 'DLL_FCaxe'; $('ce-add').click();
    const kn = ceList().find((x) => x.base === 'DLL_FClance'), ax = ceList().find((x) => x.base === 'DLL_FCaxe');
    ok('two bases with one sprite folder share the colours', ceFolder(kn.base) === ceFolder(ax.base));
    CE.sel = ax.id; ceRenderForm(); await sleep(50);
    ok('…and the dialog says so', new RegExp('Shared with ' + kn.name).test($('ce-art-note').textContent), $('ce-art-note').textContent);

    // the base can change, keeping the stats
    const hp = ceCur().hp;   // (the Axe-Man, shown in the form)
    const L2 = S.project.normal.enemies, n2 = L2.length;
    L2.push({ x: 300, y: 600, name: '@' + ceCur().id, flags: 77, params: '1111111111111111' });
    const answers = [true, false];   // go on; do not take the new base's stats
    window.confirm = () => answers.shift();
    $('ce-base-now').value = 'DLL_FCskl'; fire($('ce-base-now'), 'change');
    window.confirm = () => true;
    const sklT = S.index.enemies.find((x) => x.name === 'DLL_FCskl').template;
    ok('another base, own stats kept (Cancel on the second question)', ceCur().base === 'DLL_FCskl' && ceCur().hp === hp);
    ok('…and the placed copies take the new base\'s usual flags and parameters', L2[n2].flags === sklT.flags && L2[n2].params === sklT.params, L2[n2]);
    L2.length = n2;
    window.confirm = () => false;
    $('ce-base-now').value = 'DLL_FCbat'; fire($('ce-base-now'), 'change');
    window.confirm = () => true;
    ok('Cancel on the first question backs out', ceCur().base === 'DLL_FCskl');

    // delete takes the placed ones away
    CE.sel = c.id; ceRenderForm();
    $('ce-del').click(); await sleep(20);
    ok('delete: gone with its placed copies', !customOf('@' + c.id) && !S.project.normal.enemies.some((e) => e.name === '@' + c.id));
    restore(S.undo, S.redo);
    fresh();
    ok('…and undo brings both back', !!customOf('@' + c.id) && S.project.normal.enemies.some((e) => e.name === '@' + c.id));

    // saved with the level
    const sp = serializeProject();
    ok('saved: custom enemies and colours go into the level file', Array.isArray(sp.custom_enemies) && sp.custom_enemies.some((x) => x.id === c.id));
    // reopening the saved file keeps the placed custom enemies (the name check lets "@id" through)
    const back = JSON.parse(JSON.stringify(sp)), dropped = sanitizeProject(back);
    ok('reopened: nothing left out, placed custom enemies kept', dropped === 0 && back.normal.enemies.some((e) => e.name === '@' + c.id) &&
       back.custom_enemies.some((x) => x.id === c.id && x.name === c.name), dropped);
    const crafted = { width: 10, height: 10, normal: { players: [], enemies: [], spawners: [], gimmicks: [] },
      custom_enemies: [{ id: 'ok1', base: 'DLL_FCbat', name: '<b>x</b>', hp: 'lots', resist: [1, 2] }, { id: '../x', base: 'DLL_FCbat' }, 'junk'],
      enemy_art: { DLL_FCbat: { hue: 'abc', sat: 50, colors: { '1:2': 'red', '1:3': '#00ff00' } }, '../x': { hue: 5 } } };
    sanitizeProject(crafted);
    ok('a crafted file: bad custom enemies left out; bad stats and resistances left unset (the base values apply)', crafted.custom_enemies.length === 1 &&
       crafted.custom_enemies[0].hp === undefined && crafted.custom_enemies[0].resist === undefined &&
       JSON.stringify(crafted.enemy_art) === '{"DLL_FCbat":{"sat":50,"colors":{"1:3":"#00ff00"}}}', crafted);
    // undo of a new one: the catalog follows
    ceOpen(); $('ce-base').value = 'DLL_FCbat'; $('ce-add').click();
    const newId = CE.sel;
    $('dlg-enemies').close();
    ok('the catalog lists the new one', !!$('cat-custom').querySelector(`li[data-name="@${newId}"]`));
    restore(S.undo, S.redo);
    ok('…and not after undo', !customOf('@' + newId) && !$('cat-custom').querySelector(`li[data-name="@${newId}"]`));
    // a spawner with a custom enemy the level lacks
    S.project.normal.spawners.push({ x1: 200, y1: 600, x2: 400, y2: 600, name: '@gone', params: '0402000000000000', tail: '0000000000000000' });
    ok('level check: a spawner of a missing custom enemy is an error', msgs(/A spawner.*custom enemy type the level does not have/).some((x) => x.sev === 'error'));
    S.project.normal.spawners.pop();
    // placed like the base: the shipped stages' flags (Legion always uses 0x25025)
    S.project.custom_enemies.push(Object.assign(ceFromBase('DLL_Region'), { id: 'zzleg2' }), Object.assign(ceFromBase('DLL_FuHbsr'), { id: 'zzhb' }));
    const legEntry = customEntries().find((x) => x.name === '@zzleg2');
    ok('a custom Legion is placed with Legion\'s flags', legEntry.template.flags === 0x25025 && Object.keys(legEntry.flag_variants).length > 0, legEntry.template);
    ok('the bestiary flag starts as the base\'s (fire pillars are not in it)', ceList().find((x) => x.id === 'zzhb').bestiary === false &&
       ceList().find((x) => x.id === 'zzleg2').bestiary === true);
    S.project.custom_enemies = S.project.custom_enemies.filter((x) => !x.id.startsWith('zz'));
    const crafted2 = { width: 10, height: 10, normal: { players: [], enemies: [], spawners: [], gimmicks: [] }, custom_enemies: [{ id: 'r1', base: 'DLL_FCbat', resist: [500, -500, 0, 0, 0, 0, 0, 0, 0, 0, 0] }] };
    sanitizeProject(crafted2);
    ok('resistances are kept to -100..100', crafted2.custom_enemies[0].resist[0] === 100 && crafted2.custom_enemies[0].resist[1] === -100);
    // swatch colours: the 5-bit value shown comes back as itself
    ceHls.top = 31;   // (5-bit steps, whatever bank was shown last)
    ok('swatch colours round trip 5 bits', [...Array(32).keys()].every((v) => Math.round(ce5(ceHex([v, v, v]))[0] * 31) === v));
    $('dlg-enemies').close();
  } catch (e) {
    ok('no exception', false, e.stack || String(e));
  } finally {
    window.confirm = realConfirm;
    document.querySelectorAll('dialog[open]').forEach((d) => d.close());
    await open(LEVEL);   // (throws the in-memory changes away)
    S.dirty = false;
  }
  return out;
})();
