// Quick enemy variants (T-em-quick-variants: hodlib/enemylib.make_variant, POST /api/enemylib/variant, the Enemy
// Maker's "Make variant…" dialog in enemies_variant.js, the tint and palette-row swap colours in
// hodlib/customenemies.recolor_col). Server: a variant of a DLC base (stats only: its colours are refused,
// B-em-dlc-variant-colours), an own module of a DLC base with colours, of a base-game class, of a library variant and
// of a clone (its own game name and guest address), multipliers and exact values, the dry run, the refusals and the
// preview drawing the tint. Page: the dialog in a hidden frame of the Enemy Maker (source
// picked, the kind choice for a DLC base, × / = rows answered by the dry run, the live preview, Make). Level editor:
// the variant is listed in the Custom enemies dialog and added with its stats and colours. Needs the Origins DLC.
// It makes enemies in the library and deletes them at the end; the level is changed only in memory and reloaded. Run on
// a freshly loaded editor page:
//   await (await fetch('/static/tests/quickvariants.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
(async () => {
  const LEVEL = await (await fetch('/static/tests/testlevel.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t));
  const out = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail)]);
  const post = (p, b) => api(p, { method: 'POST', body: JSON.stringify(b) });
  const fails = async (p, b, re) => { try { await post(p, b); return false; } catch (e) { return re.test(e.message) ? true : e.message; } };
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const $id = (id) => document.getElementById(id);   // (the level editor's page; $ below is the Enemy Maker frame's)
  const made = [];
  const V = (source, spec, dry) => post('/api/enemylib/variant', { source, spec, dry }).then((r) => r.enemy);
  let frame = null;
  const realConfirm = window.confirm;
  try {
    // ---- server
    const n0 = (await api('/api/enemylib')).enemies.length;
    const base = await V({ base: 'DLL_FCskl' }, { name: 'x' }, true);
    ok('dry run of a DLC base: the base\'s values, a variant, nothing saved', base.kind === 'variant' && base.base === 'DLL_FCskl' && base.hp >= 1 &&
       (await api('/api/enemylib')).enemies.length === n0, base);
    const own = !(await api('/api/enemylib')).variant_colours_refused.DLL_FCskl;   // (an OpenHoD build with dlc-variant-names)
    const tintReq = { source: { base: 'DLL_FCskl' }, spec: { name: 'x', kind: 'variant', art: { tint: '#ff0000' } } };
    if (own) ok('a variant of a DLC base with colours: taken by this OpenHoD build', ((await post('/api/enemylib/variant', { ...tintReq, dry: true })).enemy.art || {}).tint === '#ff0000');
    else ok('a variant of a DLC base with colours: refused (it draws with the official sprites)', await fails('/api/enemylib/variant', tintReq, /own module/));
    ok('a variant of Beelzebub with colours: refused in every game', await fails('/api/enemylib/variant', { source: { base: 'DLL_PsBeel' }, spec: { name: 'x', kind: 'variant', art: { tint: '#ff0000' } } }, /names no sprite file|is not installed/));
    const strong = await V({ base: 'DLL_FCskl' }, { name: 'T QV Strong Skeleton', stats: { hp: { mul: 2 } } });
    made.push(strong.id);
    ok('a variant of a DLC base: saved with its name and stats', strong.version === 1 && strong.kind === 'variant' && strong.hp === Math.min(999999, base.hp * 2) && !strong.art, strong);
    const red = await V({ base: 'DLL_FCskl' }, { name: 'T QV Red Skeleton', kind: 'clone', art: { tint: '#ff0000', tint_amount: 70 },
      stats: { hp: { mul: 2 }, attack: { set: 33 } }, resist: { fire: { set: -100 } } });
    made.push(red.id);
    ok('an own module of a DLC base: saved with its name, colours and stats', red.version === 1 && red.kind === 'clone' && red.hp === Math.min(999999, base.hp * 2) &&
       red.attack === 33 && red.resist[3] === -100 && red.art.tint === '#ff0000' && red.art.tint_amount === 70 && !red.forked_from, red);
    const red2 = await V({ id: red.id }, { name: 'T QV Weak Red', stats: { hp: { mul: 0.5 } }, art: { swap: { 0: 1 } } });
    made.push(red2.id);
    ok('a variant of that clone: forked from it, its colours kept and added to', red2.kind === 'clone' && red2.hp === Math.round(red.hp * 0.5) &&
       red2.art.tint === '#ff0000' && red2.art.swap['0'] === 1 && red2.forked_from && red2.forked_from.uuid === red.uuid && red2.forked_from.name === red.name, red2);
    const st = await api('/api/enemylib');
    const zombi = (st.basegame || []).find((b) => b.name === 'zombi' && b.installed !== false);
    if (zombi) {
      const z = await V({ base: 'zombi' }, { name: 'T QV Zombie', kind: 'clone', art: { hue: 120 }, stats: { points: { set: 7 } } });
      made.push(z.id);
      ok('a base-game class: a base-game copy whatever kind is asked', z.kind === 'basegame' && z.base === 'zombi' && z.points === 7 && z.art.hue === 120, z);
    }
    const bat = await V({ base: 'DLL_FCbat' }, { name: 'T QV Bat', kind: 'clone', stats: { defense: { mul: 3 } } });
    made.push(bat.id);
    const anywhere = !(await api('/api/enemylib')).free_slot;   // (OpenHoD: a module runs at any address, so it gets none)
    ok('a DLC base as an own module: a clone with its game name and a guest address (OpenHoD: none)', bat.kind === 'clone' && bat.clone.name === 'DLL_' + bat.id.toUpperCase() && (anywhere ? !bat.clone.image_base : /^0x[0-9A-F]{8}$/.test(bat.clone.image_base)), bat);
    const bat2 = await V({ id: bat.id }, { name: 'T QV Bat 2' });
    made.push(bat2.id);
    ok('a variant of a clone: a clone with its own name and address', bat2.kind === 'clone' && bat2.clone.name === 'DLL_' + bat2.id.toUpperCase() &&
       (anywhere || bat2.clone.image_base !== bat.clone.image_base) && bat2.defense === bat.defense, [bat.clone, bat2.clone]);
    ok('no name: refused', await fails('/api/enemylib/variant', { source: { id: red.id }, spec: { name: ' ' } }, /name/));
    ok('from scratch: refused', await fails('/api/enemylib/variant', { source: { base: 'own' }, spec: { name: 'x' } }, /no quick variants/));
    ok('an item multiplied: refused', await fails('/api/enemylib/variant', { source: { id: red.id }, spec: { name: 'x', stats: { common: { mul: 2 } } } }, /item/));
    ok('a bad tint: refused', await fails('/api/enemylib/variant', { source: { id: red.id }, spec: { name: 'x', art: { tint: 'red' } } }, /colour/));
    if ((st.basegame || []).some((b) => b.name === 'x1dr00'))
      ok('Dracula keeps his stats', await fails('/api/enemylib/variant', { source: { base: 'x1dr00' }, spec: { name: 'x', stats: { hp: { mul: 2 } } } }, /base's own stats/));
    ok('nothing saved by the refusals', (await api('/api/enemylib')).enemies.length === n0 + made.length);
    const plain = await post('/api/enemylib/sprite', { base: 'DLL_FCskl', art: {}, anim: 0 });
    const tinted = await post('/api/enemylib/sprite', { base: 'DLL_FCskl', art: { tint: '#ff0000', tint_amount: 70 }, anim: 0 });
    const swapped = await post('/api/enemylib/sprite', { base: 'DLL_FCskl', art: { swap: { 0: 1 } }, anim: 0 });
    ok('the preview draws the tint', plain.image_data !== tinted.image_data && plain.frames === tinted.frames);
    ok('the preview takes a row swap (same frames)', swapped.frames === plain.frames, swapped.frames);
    // (Size, art.scale: T-em-variant-scale; the dry run says whether it can have one and the page count)
    const big = await post('/api/enemylib/variant', { source: { base: 'DLL_FCzombi' }, spec: { name: 'x', kind: 'clone', art: { scale: 2 } }, dry: true });
    ok('size: an own module of a zombie at 200 %: allowed, with its page count', big.enemy.art && big.enemy.art.scale === 2 && big.size && !big.size.why &&
       Array.isArray(big.size.pages) && big.size.pages[1] >= big.size.pages[0], big.size);
    ok('size: a variant (no module) gets the clone message', await fails('/api/enemylib/variant', { source: { base: 'DLL_FCzombi' }, spec: { name: 'x', kind: 'variant', art: { scale: 2 } } }, /own module/));
    ok('size: Slogra refused', await fails('/api/enemylib/variant', { source: { base: 'DLL_PSberrigan' }, spec: { name: 'x', kind: 'clone', art: { scale: 2 } }, dry: true }, /Slogra/));
    ok('size: a value not offered refused', await fails('/api/enemylib/variant', { source: { base: 'DLL_FCzombi' }, spec: { name: 'x', kind: 'clone', art: { scale: 1.7 } }, dry: true }, /size/));
    const skl = await post('/api/enemylib/variant', { source: { base: 'DLL_FCskl' }, spec: { name: 'x', kind: 'clone' }, dry: true });
    ok('size: the dry run says why a skeleton can\'t have one', skl.size && /not read/.test(skl.size.why || ''), skl.size);
    ok('size: the library lists the sizes and the refused bases', (await api('/api/enemylib')).scales.includes(3) && !!(await api('/api/enemylib')).scale_refused.DLL_PSberrigan);

    // ---- the dialog
    frame = document.createElement('iframe');
    frame.style.cssText = 'position:fixed;left:-3000px;top:0;width:1400px;height:1000px';
    frame.src = '/enemies';
    document.body.appendChild(frame);
    const w = await new Promise((res, rej) => {
      const t0 = Date.now();
      const tick = () => { try { if (frame.contentWindow.varOpen && frame.contentWindow.eval('S.lib && S.lib.basegame')) return res(frame.contentWindow); } catch (e) { /* loading */ }
        if (Date.now() - t0 > 20000) rej(new Error('the Enemy Maker page did not load')); else setTimeout(tick, 100); };
      tick();
    });
    const d = w.document, $ = (id) => d.getElementById(id), PS = w.eval('S'), PV = w.eval('V');
    const until = async (f, ms = 8000) => { const t0 = Date.now(); while (!f() && Date.now() - t0 < ms) await sleep(50); return f(); };
    await w.select(red.id);
    $('em-variant').click();
    await until(() => PV.from && PV.src === 'id:' + red.id);
    ok('Make variant…: opens on the enemy shown, named after it, no kind choice (a library variant)', $('var-dlg').open && $('var-src').value === 'id:' + red.id &&
       $('var-name').value === 'T QV Red Skeleton variant' && $('var-kind-l').classList.contains('hidden') && $('var-tint-on').checked, [$('var-src').value, $('var-name').value]);
    await until(() => PV.sprite);
    ok('the live preview is drawn in its colours', !!PV.sprite && PV.key.includes('#ff0000'));
    ok('Size: off for a skeleton\'s own module (its box code is not read yet), the reason as its tooltip', $('var-size').disabled && /not read/.test($('var-size').title), $('var-size').title);
    if ([...$('var-src').options].some((o) => o.value === 'base:DLL_FCzombi' && !o.disabled) && !w.cloneBlocked()) {
      $('var-src').value = 'base:DLL_FCzombi'; $('var-src').dispatchEvent(new w.Event('change', { bubbles: true }));
      await until(() => PV.from && PV.src === 'base:DLL_FCzombi' && PV.size && !$('var-size').disabled);
      ok('Size: on for an own module of a zombie', $('var-kind').value === 'clone' && !$('var-size').disabled, [$('var-kind').value, $('var-size').title]);
      $('var-size').value = '2'; $('var-size').dispatchEvent(new w.Event('change', { bubbles: true }));
      await until(() => PV.size && PV.size.pages && PV.last && PV.last.art && PV.last.art.scale === 2);
      ok('Size: sent as art.scale, the page count shown, the preview drawn at 200 %', PV.last && PV.last.art && PV.last.art.scale === 2 &&
         /pages: \d+ → \d+/.test($('var-size-note').textContent) && w.varSizeNow() === 2, [$('var-size-note').textContent, PV.size]);
      $('var-kind').value = 'variant'; $('var-kind').dispatchEvent(new w.Event('change', { bubbles: true }));
      ok('Size: off for a variant (no module), the clone reason as its tooltip', $('var-size').disabled && /own module/.test($('var-size').title), $('var-size').title);
    }
    $('var-src').value = 'base:DLL_FCskl'; $('var-src').dispatchEvent(new w.Event('change', { bubbles: true }));
    await until(() => PV.from && PV.src === 'base:DLL_FCskl');
    const blocked = !!w.cloneBlocked();   // (no recomp to build modules here: a variant, without colours)
    ok('a DLC base: the kind choice shows, an own module by default (when modules can be built)', !$('var-kind-l').classList.contains('hidden') &&
       $('var-kind').value === (blocked ? 'variant' : 'clone') && $('var-name').value === 'Skeleton variant' && !$('var-tint-on').checked, [$('var-kind').value, $('var-name').value]);
    $('var-kind').value = 'variant'; $('var-kind').dispatchEvent(new w.Event('change', { bubbles: true }));
    if (own) ok('as a variant: the note says its colours are shared, the colours are on', /share their colours/.test($('var-kind-note').textContent) &&
       !$('var-tint-on').disabled && !$('var-hue').disabled, $('var-kind-note').textContent);
    else ok('as a variant: the note says it has no colours of its own, the colours are off', /official DLC/.test($('var-kind-note').textContent) &&
       $('var-tint-on').disabled && $('var-hue').disabled, $('var-kind-note').textContent);
    $('var-kind').value = 'clone'; $('var-kind').dispatchEvent(new w.Event('change', { bubbles: true }));
    ok('as an own module: the note says to build it, the colours are on', /Build modules/.test($('var-kind-note').textContent) && !$('var-tint-on').disabled);
    if (blocked) { $('var-kind').value = 'variant'; $('var-kind').dispatchEvent(new w.Event('change', { bubbles: true })); }
    $('var-name').value = 'T QV Dialog Skeleton'; $('var-name').dispatchEvent(new w.Event('input', { bubbles: true }));
    const hpIn = d.querySelector('input[data-v="hp"]');
    hpIn.value = '3'; hpIn.dispatchEvent(new w.Event('input', { bubbles: true }));
    const op = d.querySelector('select[data-op="points"]');
    op.value = 'set'; op.dispatchEvent(new w.Event('change', { bubbles: true }));
    const ptIn = d.querySelector('input[data-v="points"]');
    ptIn.value = '1234'; ptIn.dispatchEvent(new w.Event('input', { bubbles: true }));
    $('var-tint-on').checked = true; $('var-tint').value = '#0000ff'; $('var-tint-on').dispatchEvent(new w.Event('input', { bubbles: true }));
    const fire = d.querySelector('#var-resist input[data-i="3"]');
    fire.value = '50'; fire.dispatchEvent(new w.Event('change', { bubbles: true }));
    await until(() => PV.last && PV.last.hp === Math.min(999999, base.hp * 3) && PV.last.points === 1234);
    ok('the rows answer with the values it would get', PV.last && PV.last.hp === Math.min(999999, base.hp * 3) &&
       d.querySelector('.res[data-res="hp"]').textContent === `${base.hp} → ${PV.last.hp}` && /→ 1234/.test(d.querySelector('.res[data-res="points"]').textContent),
       [d.querySelector('.res[data-res="hp"]').textContent, d.querySelector('.res[data-res="points"]').textContent]);
    if (!blocked) {
      await until(() => PV.key.includes('#0000ff'));
      ok('the preview follows the tint', PV.key.includes('#0000ff'));
    }
    const before = PS.lib.enemies.length;
    $('var-make').click();
    await until(() => !$('var-dlg').open && PS.cur && PS.cur.name === 'T QV Dialog Skeleton');
    const mk = PS.cur;
    if (mk && mk.name === 'T QV Dialog Skeleton') made.push(mk.id);
    ok('Make it: saved, listed and shown', !$('var-dlg').open && mk && mk.name === 'T QV Dialog Skeleton' && PS.lib.enemies.length === before + 1 &&
       mk.hp === PV.last.hp && mk.points === 1234 && mk.resist[3] === 50 && (blocked ? mk.kind === 'variant' && (own ? mk.art.tint === '#0000ff' : !mk.art) : mk.kind === 'clone' && mk.art.tint === '#0000ff'), mk);
    ok('its look: the Colours tab shows its own hue/tint data', d.querySelector('#em-list li.active') && /T QV Dialog Skeleton/.test(d.querySelector('#em-list li.active').textContent));
    frame.remove(); frame = null;

    // ---- the level editor: listed and placed like any library enemy
    window.confirm = () => true;
    document.querySelectorAll('dialog[open]').forEach((x) => x.close());
    S.dirty = false; S.edits = 0;
    $id('sel-project').value = LEVEL; await openNamed(LEVEL);
    for (let k = 0; k < 100 && !(S.project && S.project.name === LEVEL); k++) await sleep(100);
    S.project.custom_enemies = [];   // (in memory only)
    ceOpen();
    for (let k = 0; k < 50 && !(CE.lib && CE.lib.enemies.some((e) => e.id === strong.id)); k++) await sleep(100);
    ok('the Custom enemies dialog lists the variants', [...$id('ce-lib').options].some((o) => o.value === strong.id) && [...$id('ce-lib').options].some((o) => o.value === bat2.id));
    $id('ce-lib').value = strong.id; $id('ce-lib-add').click(); await sleep(50);   // (an unbuilt own module can't be added yet)
    const lv = ceList().find((x) => x.library && x.library.id === strong.id);
    ok('Add: the level copy has its stats, and no colours on the base\'s folder', !!lv && lv.hp === strong.hp &&
       !(S.project.enemy_art || {}).DLL_FCskl, [lv, S.project.enemy_art]);
    S.project.normal.enemies.push({ x: 600, y: 600, name: '@' + lv.id, flags: 0, params: '0000000000000000' });
    const msgs = checkLevel().filter((m) => m.sev === 'error').map((m) => m.msg);
    ok('placed: the level check has no error about it', !msgs.some((m) => m.includes(lv.name)), msgs);
    $id('dlg-enemies').close();
  } catch (e) {
    ok('ran to the end', false, e.stack || e.message);
  } finally {
    window.confirm = realConfirm;
    if (frame) frame.remove();
    for (const id of made) await post('/api/enemylib/delete', { id }).catch(() => {});
    document.querySelectorAll('dialog[open]').forEach((x) => x.close());
    try { await openNamed(LEVEL); } catch (e) { /* the level is reloaded next run */ }
    S.dirty = false;
  }
  return out;
})();
