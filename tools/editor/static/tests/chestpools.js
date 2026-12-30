// Chest pools: the game's pools shown in the chest panel, level pools (a list kept in the level that linked chests get as
// their own items), undo, delete, the level check and the file check. Run on a freshly loaded editor page (needs the
// level suite_ch1, which tests/testlevel.js copies from Chapter 1 and which has chests):
//   await (await fetch('/static/tests/chestpools.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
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
  const pl = () => place();   // (undo replaces the placement objects)
  const pairs = (o) => { const w = hexWords(o.params || ''); const p = []; for (let i = 4; i + 1 < w.length; i += 2) p.push([w[i], w[i + 1]]); return p; };
  for (let k = 0; k < 200 && !S.ready; k++) await sleep(100);
  const realConfirm = window.confirm;
  window.confirm = () => true;
  try {
    document.querySelectorAll('dialog[open]').forEach((d) => d.close());
    await open(LEVEL);
    const pools = S.index.item_pools || {};
    ok('the index lists the game pools', Object.keys(pools).length >= 40 && (pools['40'] || []).length >= 5 && (pools['0'] || []).length >= 10, Object.keys(pools).length);
    const gi = pl().gimmicks.findIndex((g) => baseName(g.name) === 'treasureBox');
    let chest = pl().gimmicks[gi];
    const own = pairs(chest);
    S.sel = { kind: 'gimmick', i: gi }; showProps();
    ok('chest panel: pools are pickers with the game pools', $('loot-pool1').tagName === 'SELECT' && $('loot-pool1').options.length === Object.keys(pools).length + 1 + ((hexWords(chest.params)[2] | 0) >= 0 && !pools[String(hexWords(chest.params)[2] | 0)] ? 1 : 0));
    const u0 = S.undo.length;
    fire($('loot-pool1'), 'change', '40');
    chest = pl().gimmicks[gi];
    ok('choosing Pool 1 writes word 2', (hexWords(chest.params)[2] | 0) === 40 && S.undo.length === u0 + 1, chest.params.slice(0, 32));
    ok('the pool\'s items are listed under it', /Potion/.test($('loot-poolinfo').textContent), $('loot-poolinfo').textContent);
    ok('the chest keeps its own items', JSON.stringify(pairs(chest)) === JSON.stringify(own));

    // a level pool from the game's pool 40, and the chest linked to it
    cpOpen();
    ok('the Level pools dialog opens, empty', $('dlg-pools').open && !cpList().length);
    $('cp-add').click();
    let lp = cpList()[0];
    ok('New makes a pool', cpList().length === 1 && lp.items.length === 0 && /^[a-z0-9]{2,12}$/.test(lp.id), lp);
    fire($('cp-game'), 'change', '40');
    lp = cpList()[0];
    ok('Add a game pool adds its items', lp.items.length === pools['40'].length && lp.items.every((id) => pools['40'].includes(id)), lp.items.length);
    fire($('cp-name'), 'change', 'Healing');
    ok('rename', cpList()[0].name === 'Healing' && $('cp-list').textContent.includes('Healing'));
    $('dlg-pools').close();
    S.sel = { kind: 'gimmick', i: gi }; showProps();
    ok('the chest panel offers the level pool', [...$('loot-src').options].some((x) => x.value === lp.id));
    fire($('loot-src'), 'change', lp.id);
    chest = pl().gimmicks[gi];
    let pp = pairs(chest);
    ok('linking puts the pool\'s items in the chest, shares adding up to 1000', chest.pool === lp.id && pp.length === lp.items.length &&
       pp.every(([id], k) => id === lp.items[k]) && pp.reduce((a, [, w]) => a + w, 0) === 1000, pp);
    ok('style, mirror and game pools stay', (hexWords(chest.params)[2] | 0) === 40);
    ok('linked rows are read only', [...$('p-loot').querySelectorAll('.loot-item')].every((s) => s.disabled) && !$('loot-add'));
    ok('the pool counts its chest', cpUses(lp.id) === 1);

    // editing the pool changes the chest; undo brings both back
    cpOpen(lp.id);
    const uEdit = S.undo.length;
    $('cp-main').querySelector('.cp-rm').click();
    chest = pl().gimmicks[gi]; pp = pairs(chest);
    ok('removing an item updates the linked chest', pp.length === pools['40'].length - 1 && pp.reduce((a, [, w]) => a + w, 0) === 1000 && S.undo.length === uEdit + 1, pp.length);
    $('btn-undo').click(); await sleep(50);
    chest = pl().gimmicks[gi];
    ok('undo brings the item back in pool and chest', cpList()[0].items.length === pools['40'].length && pairs(chest).length === pools['40'].length);
    ok('the open dialog follows undo', $('cp-main').querySelectorAll('tr[data-k]').length === pools['40'].length);
    $('cp-main').querySelector('#cp-additem').click();
    chest = pl().gimmicks[gi];
    ok('Add item: one more for the chest too', pairs(chest).length === pools['40'].length + 1);

    // the level check: an empty pool
    $('cp-clear').click();
    ok('level check: a chest on an empty pool', checkLevel().some((p) => /level pool Healing, which has no items/.test(p.msg)));
    $('btn-undo').click(); await sleep(50);

    // delete the pool: the chest keeps its items
    cpOpen(lp.id);
    const before = pairs(pl().gimmicks[gi]);
    $('cp-del').click();
    chest = pl().gimmicks[gi];
    ok('delete: the pool goes, the chest keeps its items unlinked', !cpList().length && chest.pool === undefined && JSON.stringify(pairs(chest)) === JSON.stringify(before));
    $('btn-undo').click(); await sleep(50);
    ok('undo of delete: pool and link back', cpList().length === 1 && pl().gimmicks[gi].pool === lp.id);
    $('dlg-pools').close();

    // unlink from the panel: items stay
    S.sel = { kind: 'gimmick', i: gi }; showProps();
    fire($('loot-src'), 'change', '');
    chest = pl().gimmicks[gi];
    ok('"this chest\'s own list": unlinked, items stay and are editable', chest.pool === undefined && pairs(chest).length === cpList()[0].items.length &&
       [...$('p-loot').querySelectorAll('.loot-item')].every((s) => !s.disabled) && !!$('loot-add'));

    // the file check (a level from disk, a share pack, a .hodchapter)
    const j = { width: 4, height: 4, normal: { gimmicks: [
      { name: 'treasureBox', x: 0, y: 0, params: cpWords({ params: '' }, { items: [1, 2, 0, 4294967295] }).toUpperCase(), pool: 'good1' }, { name: 'treasureBox', x: 0, y: 0, params: '00', pool: 'missing' },
      { name: 'setItem', x: 0, y: 0, params: '00', pool: 'good1' }, { name: 'treasureBox', x: 0, y: 0, params: '00', pool: { a: 1 } },
      { name: 'treasureBox', x: 0, y: 0, params: '0000000000000000ffffffffffffffff000d000000000064', pool: 'good1' }] },
      chest_pools: [{ id: 'good1', name: '<b>x</b>', items: [1, '2', 'x', -1] }, { id: 'bad id!', items: [] }, { id: 'good1', items: [] }, 'nope'] };
    sanitizeProject(j);
    ok('file check: pools typed, bad and duplicate ids left out', j.chest_pools.length === 1 && j.chest_pools[0].id === 'good1' &&
       j.chest_pools[0].items.join() === [1, 2, 0, 4294967295].join(), j.chest_pools);
    ok('file check: links only from chests to pools the level has, holding that pool\'s items', j.normal.gimmicks[0].pool === 'good1' && j.normal.gimmicks.slice(1).every((g) => g.pool === undefined));

    // a pasted linked chest takes this level's pool; Apply raw on a linked chest unlinks it
    cpOpen(); $('cp-add').click(); const lp2 = cpList()[cpList().length - 1]; fire($('cp-game'), 'change', '39'); $('dlg-pools').close();
    const src = clone(pl().gimmicks[gi]); src.pool = lp2.id; src.params = '0000000000000000ffffffffffffffff000d000000000064';
    const keepBrush = S.brush;
    S.brush = { w: 1, h: 1, ents: { enemies: [], spawners: [], gimmicks: [Object.assign(src, { x: 2 * CELL, y: 2 * CELL })] } };
    snapshot(); stampEntities(1, 1); S.brush = keepBrush;
    const pasted = pl().gimmicks[pl().gimmicks.length - 1];
    ok('paste: a linked chest takes this level\'s pool items', pasted.pool === lp2.id && pairs(pasted).length === cpList().find((c) => c.id === lp2.id).items.length && pairs(pasted)[0][1] === 1000, pairs(pasted));
    S.sel = { kind: 'gimmick', i: pl().gimmicks.length - 1 }; showProps();
    $('p-params').value = '00000000 00000000 ffffffff ffffffff 000d0000 00000064';
    $('p-apply').click();
    const raw = pl().gimmicks[pl().gimmicks.length - 1];
    ok('Apply raw on a linked chest: the hand-made items win, the link goes', raw.pool === undefined && pairs(raw).length === 1 && pairs(raw)[0][1] === 100, raw);

    // ---- the caps come from the server (hodlib/toolcaps.py; /api/index caps)
    ok('the caps are the server\'s', CAPS.chest_pools === (S.index.caps || {}).chest_pools && CAPS.chest_pool_items === (S.index.caps || {}).chest_pool_items, CAPS);
    const capsWas = Object.assign({}, CAPS);
    try {
      const mk = (n, m) => ({ chest_pools: Array.from({ length: n }, (_, k) => ({ id: 'p' + k, name: 'P' + k, items: Array.from({ length: m }, (_, i) => 65536 + i) })) });
      Object.assign(CAPS, { chest_pools: 150, chest_pool_items: 130 });
      const hi = mk(120, 120); sanitizeProject(hi);
      ok('higher caps keep more pools and items', hi.chest_pools.length === 120 && hi.chest_pools[0].items.length === 120, [hi.chest_pools.length, hi.chest_pools[0].items.length]);
      Object.assign(CAPS, { chest_pools: 100, chest_pool_items: 100 });
      const lo = mk(120, 120); sanitizeProject(lo);
      ok('opening never cuts them, whatever the caps (opennocut.js)', lo.chest_pools.length === 120 && lo.chest_pools[0].items.length === 120, [lo.chest_pools.length, lo.chest_pools[0].items.length]);
    } finally { Object.assign(CAPS, capsWas); }
  } catch (err) {
    ok('exception', false, err.stack);
  } finally {
    window.confirm = realConfirm;
    document.querySelectorAll('dialog[open]').forEach((d) => d.close());
    S.dirty = false;
    await open(LEVEL);   // (throws the in-memory changes away)
    S.dirty = false;
  }
  return out;
})();
