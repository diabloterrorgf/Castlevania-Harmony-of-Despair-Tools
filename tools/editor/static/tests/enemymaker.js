// The Enemy Maker's server side (tools/editor/enemymaker.py, hodlib/enemylib.py, hodlib/spritepages.py): making,
// checking and saving enemies, colours, a repainted page's round trip, the preview, export/import and the test room.
// Building modules is not run (about 40 s and a recomp build tree): the Enemy Maker's Build button and an in-game test
// cover it. Run on an editor page (needs the Origins DLC):
//   await (await fetch('/static/tests/enemymaker.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
// Then the page in a hidden frame: what is typed or picked while a save or an upload runs, and numbers past their limits.
// It makes enemies in the library and deletes them at the end.
(async () => {
  const out = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail)]);
  const post = (p, b) => api(p, { method: 'POST', body: JSON.stringify(b) });
  const fails = async (p, b, re) => { try { await post(p, b); return false; } catch (e) { return re.test(e.message) ? true : e.message; } };
  const made = [];
  let frame = null;
  try {
    const st = await api('/api/enemylib');
    ok('state: bases, elements, recomp profiles', st.bases.length === 40 && st.elements.length === 11 && !st.profiles.harmonyrecomp, Object.keys(st));

    // a variant
    const nv = (await post('/api/enemylib/new', { base: 'DLL_FCzombi', kind: 'variant' })).enemy;
    ok('new variant: the base\'s values, no clone, not saved yet', nv.kind === 'variant' && !nv.clone && nv.hp >= 1 && nv.resist.length === 11 &&
       !(await api('/api/enemylib')).enemies.some((e) => e.id === nv.id), nv);
    const sv = (await post('/api/enemylib/save', { enemy: Object.assign(nv, { name: 'T Variant', hp: 321, art: { hue: 90, colors: { '0:3': '#ff0000' } } }) })).enemy;
    made.push(sv.id);
    ok('save: version 1, values kept', sv.version === 1 && sv.hp === 321 && sv.art.hue === 90 && sv.art.colors['0:3'] === '#ff0000', sv);
    const sv2 = (await post('/api/enemylib/save', { enemy: Object.assign({}, sv, { hp: 322 }) })).enemy;
    ok('save again: version 2', sv2.version === 2 && sv2.hp === 322);
    ok('bad HP is refused', await fails('/api/enemylib/save', { enemy: Object.assign({}, sv, { hp: 0 }) }, /hp must be/));
    ok('a resistance past 100 is refused', await fails('/api/enemylib/save', { enemy: Object.assign({}, sv, { resist: [500, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0] }) }, /resistances/));
    ok('an item the game lacks is refused', await fails('/api/enemylib/save', { enemy: Object.assign({}, sv, { common: 0x7F0001 }) }, /not an item/));
    ok('a page path outside the assets is refused', await fails('/api/enemylib/save', { enemy: Object.assign({}, sv, { art: { pages: { 'f_FCzombi.csr': '../x.png' } } }) }, /bad repainted page/));
    ok('a bad id is refused', await fails('/api/enemylib/save', { enemy: Object.assign({}, sv, { id: '../evil' }) }, /no id|bad enemy id/));

    // a clone
    const nc = (await post('/api/enemylib/new', { base: 'DLL_FCbat', kind: 'clone' })).enemy;
    ok('new clone: game name from its id within the base\'s limit, a free guest address (OpenHoD: none, the game picks it)', nc.kind === 'clone' && nc.clone.name === 'DLL_' + nc.id.toUpperCase() &&
       nc.clone.name.length <= st.name_limit.DLL_FCbat && (onOpenHoD() ? !('image_base' in nc.clone) : /^0x(8[67][0-9A-F]|89F|8A[0-9A-F]|8B[0-9A-E])00000$/.test(nc.clone.image_base)), nc.clone);
    const sc = (await post('/api/enemylib/save', { enemy: Object.assign(nc, { name: 'T Clone' }) })).enemy;
    made.push(sc.id);
    const nc2 = (await post('/api/enemylib/new', { base: 'DLL_FCbat', kind: 'clone' })).enemy.clone;
    ok('another clone gets another name, and another address where it has one', nc2.name !== sc.clone.name && (onOpenHoD() || nc2.image_base !== sc.clone.image_base), nc2);
    ok('a clone keeps its base', await fails('/api/enemylib/save', { enemy: Object.assign({}, sc, { base: 'DLL_FCzombi' }) }, /keeps its base/));
    ok('a clone keeps its game name', await fails('/api/enemylib/save', { enemy: Object.assign({}, sc, { clone: { name: 'DLL_ZZZZZ', image_base: sc.clone.image_base } }) }, /follows its id/));
    ok('a clone has no modules yet', ((await api('/api/enemylib')).enemies.find((e) => e.id === sc.id).modules || []).length === 0);

    // art: palette rows, pages, animations; the preview
    const art = await post('/api/enemylib/art', { base: 'DLL_FCzombi' });
    ok('art: palette rows, one page as an indexed PNG, animations', Object.keys(art.rows).length > 0 && art.pages.length >= 1 &&
       /^data:image\/png;base64,/.test(art.pages[0].image) && art.pages[0].w > 0 && Array.isArray(art.anims), { rows: Object.keys(art.rows), pages: art.pages.map((p) => p.file) });
    const pv = await post('/api/enemylib/sprite', { base: 'DLL_FCzombi', art: { hue: 120 }, anim: -1 });
    ok('preview: every frame, durations and hitboxes per frame', pv.frames >= 2 && pv.durations.length === pv.frames && pv.hitboxes.length === pv.frames && pv.w > 0, [pv.frames, pv.w, pv.h]);

    // a repainted page: the same picture back is taken; changed indices show in the preview; wrong pictures are refused
    const page = art.pages[0];
    const png = await (await fetch(page.image)).blob();
    const asData = (blob) => new Promise((res) => { const r = new FileReader(); r.onload = () => res(r.result); r.readAsDataURL(blob); });
    const same = await post('/api/enemylib/page', { base: 'DLL_FCzombi', csr: page.file, image: await asData(png) });
    ok('the downloaded page uploads back as it is', /^page_.*\.png$/.test(same.name), same);
    const cv = document.createElement('canvas'); cv.width = page.w; cv.height = page.h;
    const im = new Image(); im.src = page.image; await im.decode();
    cv.getContext('2d').drawImage(im, 0, 0);
    const rgb = await new Promise((res) => cv.toBlob(res, 'image/png'));   // (a canvas PNG is RGBA: not indexed any more)
    ok('a page saved as full colour is refused (indices lost)', await fails('/api/enemylib/page', { base: 'DLL_FCzombi', csr: page.file, image: await asData(rgb) }, /not indexed/));
    const small = document.createElement('canvas'); small.width = 8; small.height = 8;
    ok('a page of another size is refused', await fails('/api/enemylib/page', { base: 'DLL_FCzombi', csr: page.file, image: small.toDataURL() }, /not indexed|this page is/));
    ok('a page the base does not have is refused', await fails('/api/enemylib/page', { base: 'DLL_FCzombi', csr: 'f_nothere.csr', image: await asData(png) }, /has no page/));
    const pv2 = await post('/api/enemylib/sprite', { base: 'DLL_FCzombi', art: { pages: { [page.file]: same.name } }, anim: -1 });
    const pv0 = await post('/api/enemylib/sprite', { base: 'DLL_FCzombi', art: {}, anim: -1 });
    ok('the preview with the same page back looks the same', pv2.image_data === pv0.image_data);

    // export and import
    const ex = await post('/api/enemylib/export', { id: sv.id });
    const blob = await (await fetch(ex.url)).blob();
    ok('export: a .hodenemy download', /\.hodenemy$/.test(decodeURIComponent(ex.url)) && blob.size > 100, ex);
    const im1 = await post('/api/enemylib/import', { data: await asData(blob) });
    made.push(im1.id);
    ok('import of a variant whose id is taken: a new id, same values', im1.id !== sv.id && im1.notes.some((n) => /new id/.test(n)) &&
       (await api('/api/enemylib')).enemies.find((e) => e.id === im1.id).hp === 322, im1);
    ok('a damaged file is refused', await fails('/api/enemylib/import', { data: 'data:application/zip;base64,' + btoa('not a zip') }, /not an enemy file/));
    const exc = await post('/api/enemylib/export', { id: sc.id });
    const imc = await post('/api/enemylib/import', { data: await asData(await (await fetch(exc.url)).blob()) });
    ok('importing the same clone again keeps the library copy (same content: nothing written)', imc.id === sc.id && imc.notes.some((n) => /already in your library \(same content\)/.test(n)), imc);

    // the test room
    const ar = (await post('/api/enemylib/arena', { id: sv.id })).project;
    ok('test room: Play\'s copy, bigger than a zoomed-out screen, the enemy twice on the floor near the players',
       ar.id === '__playtest__' && ar.width >= 100 && ar.height >= 50 && ar.normal.enemies.length === 2 && ar.normal.enemies.every((e) => e.name === '@e1') &&
       ar.custom_enemies[0].library.id === sv.id && ar.enemy_art.DLL_FCzombi.hue === 90 && ar.normal.players.length === 6 &&
       ar.normal.enemies[0].x - ar.normal.players[0][0] < 1000, { w: ar.width, h: ar.height, en: ar.normal.enemies });
    const arc = (await post('/api/enemylib/arena', { id: sc.id })).project;
    ok('test room of a clone: its own name and address, no folder colours', arc.custom_enemies[0].clone.name === sc.clone.name && !arc.enemy_art);

    // AI: presets, checking, the simulation, saving with a clone, refused on a variant
    const pr = await post('/api/enemylib/ai_presets', {});
    ok('AI presets and the reference lists', pr.presets.length >= 6 && pr.sensors.includes('distance(player)') && pr.actions.move, pr.presets.map((p) => p.id));
    const chaser = pr.presets.find((p) => p.id === 'chaser').ai;
    const ck = await post('/api/enemylib/ai', { ai: Object.assign({ mode: 'replace' }, chaser), player_x: 400, seconds: 4 });
    ok('a preset compiles and runs in the simulation (it walks toward the player)', !ck.error_text && ck.bytes > 0 && ck.trace.length > 10 &&
       Math.abs(ck.trace[ck.trace.length - 1][1] - 400) < Math.abs(ck.trace[0][1] - 400), [ck.error_text, ck.trace && ck.trace.slice(-1)]);
    const bad = await post('/api/enemylib/ai', { ai: { mode: 'replace', level: 'script', script: 'state a:\n    move sideways 2\n' } });
    ok('a script error comes back with its line', bad.error_text && bad.line === 2, bad);
    const rules = { mode: 'extend', level: 'rules', rules: { setup: [], rules: [{ when: { what: 'player_distance', op: '<', value: 300 }, every: 2, chance: 50, do: [{ do: 'shoot', name: 'fly swarm', speed: 3, angle: 0 }] }] } };
    const rk = await post('/api/enemylib/ai', { ai: rules });
    ok('rules become a script', !rk.error_text && /every 2:/.test(rk.script) && /shoot "fly swarm" speed 3 angle 0/.test(rk.script), rk.script);
    const rsp = await post('/api/enemylib/ai', { ai: { mode: 'extend', level: 'rules', rules: { setup: [], rules: [{ when: { what: 'always' }, do: [{ do: 'spawn', name: 'DLL_FCbat', dx: 0, dy: 0 }] }] } } });
    ok('spawn is refused: minions are shots', /fly swarm/.test(rsp.error_text || ''), rsp.error_text);
    const pre = await post('/api/enemylib/ai_presets', {});
    ok('the page gets no spawn action; the summoner preset shoots flies', !('spawn' in pre.actions) && pre.presets.some((x) => x.id === 'summoner' && /fly swarm/.test(JSON.stringify(x.ai))), Object.keys(pre.actions));
    const sca = (await post('/api/enemylib/save', { enemy: Object.assign({}, sc, { ai: rules }) })).enemy;
    ok('a clone saves its AI', sca.ai && sca.ai.mode === 'extend' && sca.ai.rules.rules.length === 1 && !sca.ai_error, sca.ai);
    const scd = (await post('/api/enemylib/save', { enemy: Object.assign({}, sca, { ai: { mode: 'replace', level: 'script', script: 'state a:\n    goto nowhere\n' } }) })).enemy;
    ok('a draft AI with a problem is kept, with its error', scd.ai.script.includes('nowhere') && /no state/.test(scd.ai_error || ''), scd.ai_error);
    ok('a variant cannot have AI of its own', await fails('/api/enemylib/save', { enemy: Object.assign({}, sv2, { ai: rules }) }, /only enemies with their own module/));
    const arai = (await post('/api/enemylib/arena', { id: sc.id })).project;
    ok('a draft AI stays in the library: the test room uses the base\'s AI', !arai.custom_enemies[0].ai, arai.custom_enemies[0].ai);
    await post('/api/enemylib/save', { enemy: Object.assign({}, scd, { ai: { mode: 'replace', level: 'script', script: 'state a:\n    move toward player 1\n' } }) });
    const arai2 = (await post('/api/enemylib/arena', { id: sc.id })).project;
    ok('the test room carries the clone\'s working AI', arai2.custom_enemies[0].ai && arai2.custom_enemies[0].ai.mode === 'replace', arai2.custom_enemies[0].ai);

    const bs = await (await fetch('/api/enemylib/build_status')).json();   // (raw: api() throws on the error of an earlier failed build)
    ok('build status answers', typeof bs.running === 'boolean' && Array.isArray(bs.log));
    ok('only clones build modules', await fails('/api/enemylib/build', { id: sv.id }, /only cloned enemies/));

    // leftover builds (Clean up builds; nothing real is removed: only names that are not there)
    const lo = await post('/api/enemylib/leftovers', {});
    ok('leftovers: a list and the addresses in use', Array.isArray(lo.builds) && lo.slots_matter === !onOpenHoD() && (onOpenHoD() || lo.slots_used >= 1 && lo.slots_used <= 64), lo);
    const rb = await post('/api/enemylib/remove_builds', { names: ['DLL_NOPE1'] });
    ok('remove_builds: a name that is not there is kept, said why', !rb.removed.length && rb.kept.DLL_NOPE1 === 'no such build', rb);
    ok('remove_builds: names must be a list', await fails('/api/enemylib/remove_builds', { names: 'DLL_NOPE1' }, /must be a list/));
    const scDel = await post('/api/enemylib/delete', { id: sc.id });
    made.splice(made.indexOf(sc.id), 1);
    ok('deleting a clone without a build offers nothing to remove', scDel.ok && !scDel.build, scDel);

    // ---- the page: it stays usable while it saves
    const mk = async (name) => { const n = (await post('/api/enemylib/new', { base: 'DLL_FCzombi', kind: 'variant' })).enemy;
      const e = (await post('/api/enemylib/save', { enemy: Object.assign(n, { name, attack: 20 }) })).enemy; made.push(e.id); return e; };
    const A = await mk('T Alpha'), B = await mk('T Beta');
    frame = document.createElement('iframe');
    frame.style.cssText = 'position:fixed;left:-3000px;top:0;width:1000px;height:900px';
    frame.src = '/enemies';
    document.body.appendChild(frame);
    const w = await new Promise((res, rej) => {
      const t0 = Date.now();
      const tick = () => { try { if (frame.contentWindow.renderForm && frame.contentWindow.eval('S.lib && true')) return res(frame.contentWindow); } catch (e) { /* loading */ }
        if (Date.now() - t0 > 20000) rej(new Error('the Enemy Maker page did not load')); else setTimeout(tick, 100); };
      tick();
    });
    const d = w.document, E = (id) => d.getElementById(id), PS = w.eval('S'), wait = (ms) => new Promise((r) => setTimeout(r, ms));
    w.confirm = () => true;
    const type = (el, v) => { el.value = v; el.dispatchEvent(new w.Event('input', { bubbles: true })); };
    const leave = (el) => el.dispatchEvent(new w.Event('change', { bubbles: true }));
    const disk = async (id) => (await api('/api/enemylib')).enemies.find((e) => e.id === id);
    const real = w.fetch.bind(w);
    let slow = '', full = false;
    w.fetch = async (u, o) => { if (slow && String(u) === slow) await wait(500);
      return full && String(u) === '/api/enemylib/save' ? new w.Response('{"error": "disk full"}', { status: 400 }) : real(u, o); };
    try {
      await w.select(A.id);
      type(E('f-desc'), 'first');
      slow = '/api/enemylib';
      let p = w.save();
      await wait(250); type(E('f-desc'), 'first and second');
      await p;
      ok('typed while it saves: kept in the page and still unsaved', PS.cur.desc === 'first and second' && PS.dirty === true && (await disk(A.id)).desc === 'first', [PS.cur.desc, PS.dirty]);
      await w.save();
      ok('... and the next save writes it', (await disk(A.id)).desc === 'first and second' && PS.dirty === false);
      type(E('f-desc'), 'third');
      p = w.save();
      await wait(250); await w.select(B.id);
      await p;
      ok('another enemy picked while it saves: the form and the page stay on it', E('f-name').value === 'T Beta' && PS.cur.id === B.id && PS.dirty === false, [E('f-name').value, PS.cur.name]);
      type(E('f-name'), 'T Beta two');
      await w.save();
      ok('... so its new name goes to it, not to the one saved before', (await disk(A.id)).name === 'T Alpha' && (await disk(B.id)).name === 'T Beta two' && (await disk(A.id)).desc === 'third');
      // left and picked again before its save ends (B-em-save-return-old-values)
      await w.select(A.id);
      type(E('f-desc'), 'fourth');
      slow = '/api/enemylib/save';
      p = w.save();
      await wait(150); await w.select(B.id); await w.select(A.id);
      ok('picked again while its save runs: the form has the values being saved', E('f-desc').value === 'fourth' && PS.dirty === false, E('f-desc').value);
      type(E('f-name'), 'T Alpha two');
      await p; await w.save();
      ok('... and the next save does not bring the older ones back', (await disk(A.id)).desc === 'fourth' && (await disk(A.id)).name === 'T Alpha two', await disk(A.id));
      type(E('f-desc'), 'fifth');
      full = true;
      p = w.save().then(() => '', (err) => err.message);
      await wait(150); await w.select(B.id); await w.select(A.id);
      const why = await p;
      full = false;
      ok('... and when that save fails they are unsaved changes', /disk full/.test(why) && PS.cur.desc === 'fifth' && PS.dirty === true, [why, PS.cur.desc, PS.dirty]);
      await w.save();
      slow = '';

      // pictures chosen for one enemy, another picked while they upload
      const give = (el, file) => { const dt = new w.DataTransfer(); dt.items.add(file); el.files = dt.files; };
      const dot = await new Promise((res) => small.toBlob(res, 'image/png'));
      await w.select(A.id);
      give(E('f-portrait-file'), new w.File([dot], 'zz_enemymaker_dot.png', { type: 'image/png' }));
      slow = '/api/asset';
      p = E('f-portrait-file').onchange();
      await wait(150); await w.select(B.id); await p;
      ok('a bestiary picture for the enemy left meanwhile is not given to the next', !PS.cur.portrait && !PS.dirty && /not added/.test(E('status').textContent), [PS.cur.portrait, E('status').textContent]);
      await w.select(A.id);
      for (let k = 0; k < 100 && !d.querySelector('#a-pages input[type=file]'); k++) await wait(100);
      const up = d.querySelector('#a-pages input[type=file]');
      give(up, new w.File([png], 'page.png', { type: 'image/png' }));
      slow = '/api/enemylib/page';
      leave(up);
      await wait(150); await w.select(B.id); await wait(1200);
      ok('a repainted page neither', !((PS.cur.art || {}).pages) && !PS.dirty && /not used/.test(E('status').textContent), [PS.cur.art, E('status').textContent]);
      slow = '';

      // a number past its limits: the nearest one, shown and kept
      const atk = d.querySelector('#f-stats input[data-k="attack"]'), chance = d.querySelector('.em-drops input[data-c="soul_chance"]'), res = d.querySelector('#f-resist input[data-i="2"]');
      for (const v of ['1', '12', '120', '1200', '12000']) type(atk, v);
      leave(atk);
      ok('Attack 12000: 9999, shown and kept', atk.value === '9999' && PS.cur.attack === 9999, [atk.value, PS.cur.attack]);
      for (const v of ['2', '25', '250']) type(chance, v);
      leave(chance);
      ok('a chance of 250 %: 100', chance.value === '100' && PS.cur.soul_chance === 1000, [chance.value, PS.cur.soul_chance]);
      for (const v of ['-1', '-15', '-150']) type(res, v);
      leave(res);
      ok('a resistance of -150: -100', res.value === '-100' && PS.cur.resist[2] === -100 && res.className === 'weak', [res.value, PS.cur.resist]);
      const hp = d.querySelector('#f-stats input[data-k="hp"]'), was = PS.cur.hp;
      type(hp, ''); leave(hp);
      ok('an emptied HP box shows the HP it has', hp.value === String(was) && PS.cur.hp === was, [hp.value, PS.cur.hp]);
      type(chance, '12.5'); leave(chance);
      ok('a value within its limits stays as typed', chance.value === '12.5' && PS.cur.soul_chance === 125, [chance.value, PS.cur.soul_chance]);
    } finally { PS.dirty = false; }
  } catch (e) {
    ok('no exception', false, e.stack || String(e));
  } finally {
    if (frame) frame.remove();
    for (const id of made) await post('/api/enemylib/delete', { id }).catch(() => {});
  }
  ok('cleaned up', !(await api('/api/enemylib')).enemies.some((e) => made.includes(e.id)));
  return out;
})();
