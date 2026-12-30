// "Its own AI" on the Enemy Maker's AI page (enemies_ai.js ownRender / ownCopy; server: enemymaker.py ai_original,
// hodlib/aioriginals.py). The server op first (read-only: kinds of bases, an unknown name, every file's answer has its
// fields), then the panel on the Enemy Maker page in a hidden frame with made-up files from a stand-in api: title,
// fidelity badge, summary, states, the "plus mine" line, the read-only view with what the script can't say, "Copy to
// my AI" (asked before replacing, the "plus mine" question: switch / copy anyway / cancel, no switch where "only my AI"
// isn't there), the AI check running on the copy, and a base with no file. Nothing is saved. Run on an editor page:
//   await (await fetch('/static/tests/ownai.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
(async () => {
  const out = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail)]);
  const post = (p, b) => api(p, { method: 'POST', body: JSON.stringify(b) });
  let frame = null;
  try {
    // ---- the server op
    const z = await post('/api/enemylib/ai_original', { base: 'zombi' });
    ok('op: a base-game class is kind "basegame", found says whether it has a file', z.kind === 'basegame' && typeof z.found === 'boolean' && z.title === 'Zombie', z);
    const dz = await post('/api/enemylib/ai_original', { base: 'DLL_FCzombi' });
    ok('op: a DLC base is kind "dlc"', dz.kind === 'dlc' && typeof dz.found === 'boolean', dz);
    const bad = await post('/api/enemylib/ai_original', { base: '../../paths' });
    ok('op: a name that is no base: not found, no kind (never a path)', bad.found === false && bad.kind === null, bad);
    const none = await post('/api/enemylib/ai_original', {});
    ok('op: no base: not found', none.found === false, none);
    const lib = await api('/api/enemylib');
    const bases = lib.bases.map((b) => b.name).concat((lib.basegame || []).map((b) => b.name));
    const answers = await Promise.all(bases.map((b) => post('/api/enemylib/ai_original', { base: b })));
    const found = answers.filter((a) => a.found);
    const shape = (a) => typeof a.title === 'string' && a.title && Array.isArray(a.summary) && Array.isArray(a.states) && typeof a.script === 'string' &&
      ['close', 'partial', 'rough'].includes(a.fidelity) && Array.isArray(a.not_expressible) && ['basegame', 'dlc'].includes(a.kind);
    ok(`op: every base answers; the ${found.length} with a file have every field`, answers.length === bases.length && found.every(shape),
      found.filter((a) => !shape(a)).map((a) => a.base));
    ok('op: no file of a base is damaged or half-written', !answers.some((a) => a.error), answers.filter((a) => a.error).map((a) => a.base + ': ' + a.error));

    // ---- the panel (made-up files; the AI check itself goes to the server)
    frame = document.createElement('iframe');
    frame.style.cssText = 'position:fixed;left:-3000px;top:0;width:1000px;height:900px';
    frame.src = '/enemies';
    document.body.appendChild(frame);
    const w = await new Promise((res, rej) => {
      const t0 = Date.now();
      const tick = () => { try { if (frame.contentWindow.ownRender && frame.contentWindow.eval('S.lib && AI.presets.length')) return res(frame.contentWindow); } catch (e) { /* loading */ }
        if (Date.now() - t0 > 20000) rej(new Error('the Enemy Maker page did not load')); else setTimeout(tick, 100); };
      tick();
    });
    const d = w.document, $ = (id) => d.getElementById(id), PS = w.eval('S');
    const vis = (id) => !$(id).classList.contains('hidden');
    const SCRIPT = 'state walk:\n    move patrol 1\n    if distance(player) < 100:\n        goto attack\nstate attack:\n    attack 1\n    wait 1\n    goto walk\n';
    const FAKE = {
      DLL_FCzombi: { found: true, kind: 'dlc', base: 'DLL_FCzombi', title: 'R. Zombie', summary: ['Walks along the floor.', 'Turns at walls.', 'Swipes when <close>.'],
        states: [{ name: 'walk', what: 'walks; turns at walls' }, { name: 'attack', what: 'one swipe' }], script: SCRIPT, fidelity: 'partial',
        not_expressible: ['its rise out of the ground'] },
      majo: { found: true, kind: 'basegame', base: 'majo', title: 'Witch', summary: ['a', 'b', 'c'], states: [{ name: 'walk', what: 'x' }], script: SCRIPT, fidelity: 'rough', not_expressible: [] },
    };
    const realApi = w.api, realConfirm = w.confirm, asked = [];
    w.api = async (path, opts) => {
      if (path === '/api/enemylib/ai_original') { const b = JSON.parse(opts.body).base; return FAKE[b] || { found: false, kind: 'dlc', base: b, title: '' }; }
      return realApi(path, opts);
    };
    w.confirm = (q) => { asked.push(q); return true; };
    const pick = async (e) => { w.eval('AI.own = {}; AI.ownMode = null'); PS.cur = e; w.aiRender(); await w.ownRender(); };
    const ai = () => w.eval('S.cur.ai');
    const until = async (f, ms = 10000) => { const t = Date.now(); while (!f() && Date.now() - t < ms) await new Promise((r) => setTimeout(r, 80)); return f(); };
    try {
      ok('the page state is reachable', !!PS && !!PS.lib);
      // a clone of a DLC base with a file, its base's own AI
      await pick({ id: 'zz_t', name: 'T', kind: 'clone', base: 'DLL_FCzombi', clone: { name: 'DLL_ZZ_T', image_base: '0x86000000' }, ai: { mode: 'original' } });
      ok('panel: shown with the title, a "partial copy" badge, 3 bullets, 2 states', vis('ai-own') && /Its own AI: R\. Zombie/.test($('ai-own-title').textContent)
        && $('ai-own-fid').textContent === 'partial copy' && $('ai-own-fid').classList.contains('partial') && $('ai-own-summary').children.length === 3
        && $('ai-own-states').children.length === 2, [$('ai-own-title').textContent, $('ai-own-fid').textContent]);
      ok('panel: text is escaped', /<close>/.test($('ai-own-summary').textContent) && !$('ai-own-summary').querySelector('close'));
      ok('panel ("its base\'s AI"): Show and Copy there, no "beside" line, states closed', vis('ai-own-show') && vis('ai-own-copy') && !vis('ai-own-beside')
        && !$('ai-own').classList.contains('beside') && !$('ai-own-states-box').open && !vis('ai-own-missing'));
      // the read-only view
      ok('the original AI is hidden until asked', !vis('ai-own-view') && $('ai-own-show').textContent === 'Show original AI');
      $('ai-own-show').click();
      ok('Show original AI: the script, read-only, in the code view; what it can\'t say under it', vis('ai-own-view') && $('ai-own-text').readOnly
        && $('ai-own-text').value === SCRIPT && /rise out of the ground/.test($('ai-own-ne').textContent) && $('ai-own-show').textContent === 'Hide original AI',
        $('ai-own-ne').textContent);
      ok('the code view looks like the AI editor\'s (same font)', w.getComputedStyle($('ai-own-text')).fontFamily === w.getComputedStyle($('ai-text')).fontFamily);
      $('ai-own-show').click();
      ok('Hide original AI hides it again', !vis('ai-own-view'));
      // "plus mine"
      PS.cur.ai = { mode: 'extend', level: 'rules', rules: { setup: [], rules: [] } }; w.aiRender(); await w.ownRender();
      ok('"plus mine": the panel stands out, "runs beside this one each frame", states open', vis('ai-own-beside') && /beside this one each frame/.test($('ai-own-beside').textContent)
        && $('ai-own').classList.contains('beside') && $('ai-own-states-box').open);
      // copy from "its base's AI": runs alone (replace), nothing to replace: no question
      PS.cur.ai = { mode: 'original' }; w.aiRender(); await w.ownRender();
      asked.length = 0;
      await w.ownCopy();
      ok('Copy from "its base\'s AI": the script as its own AI, "only my AI", nothing asked', ai().mode === 'replace' && ai().level === 'script' && ai().script === SCRIPT
        && !asked.length && PS.dirty && vis('ai-script') && await until(() => /hod\.enemy\(/.test($('ai-text').value)), ai());
      const t0 = Date.now();
      while (!/^OK|^Problem/.test($('ai-status').textContent) && Date.now() - t0 < 10000) await new Promise((r) => setTimeout(r, 100));
      ok('after the copy the AI check runs on it (OK, 2 states)', /^OK: 2 states/.test($('ai-status').textContent), $('ai-status').textContent);
      ok('the status names the copy and the left-out list', /Copied R\. Zombie's own AI/.test($('status').textContent) && /Show original AI/.test($('status').textContent), $('status').textContent);
      // copy over an AI of its own: asked first; No keeps it
      PS.cur.ai = { mode: 'replace', level: 'script', script: 'state mine:\n    move stop\n' }; w.aiRender(); await w.ownRender();
      w.confirm = (q) => { asked.push(q); return false; };
      asked.length = 0;
      await w.ownCopy();
      ok('Copy over its own script: asked first (as Start from…); No keeps it', asked.length === 1 && /replaces the script you have/.test(asked[0]) && /mine/.test(ai().script), asked);
      w.confirm = (q) => { asked.push(q); return true; };
      await w.ownCopy();
      ok('Yes replaces it', ai().script === SCRIPT && ai().mode === 'replace');
      // anything but the empty default is asked about, every part named (a kept script, start actions, a one-state machine)
      const askedFor = async (a) => {
        PS.cur.ai = a; w.aiRender(); await w.ownRender();
        w.confirm = (q) => { asked.push(q); return false; };
        asked.length = 0;
        await w.ownCopy();
        w.confirm = (q) => { asked.push(q); return true; };
        return { q: asked[0] || '', kept: JSON.stringify(ai()) === JSON.stringify(a) };
      };
      let q = await askedFor({ mode: 'replace', level: 'rules', rules: { setup: [], rules: [] }, script: 'state mine:\n    move stop\n' });
      ok('Copy over empty rules with a script kept from before: asked, the kept script named; No keeps both', /the script you have \(kept from before, not shown now\)/.test(q.q) && q.kept, q);
      q = await askedFor({ mode: 'replace', level: 'rules', rules: { setup: [], rules: [{ when: { what: 'hp', op: '<', value: 5 }, do: [] }] }, graph: { states: [{ name: 'a' }, { name: 'b' }] } });
      ok('Copy over rules and a state machine kept from before: both named', /the rules you have and the state machine kept from before/.test(q.q) && q.kept, q);
      q = await askedFor({ mode: 'replace', level: 'rules', rules: { setup: [{ do: 'move', mode: 'patrol', speed: 1 }], rules: [] } });
      ok('Copy over rules with only start actions: asked', /replaces the rules you have/.test(q.q) && q.kept, q);
      q = await askedFor({ mode: 'replace', level: 'graph', graph: { states: [{ name: 'start', do: [{ do: 'move', mode: 'patrol', speed: 1 }] }] } });
      ok('Copy over a one-state machine with actions: asked', /replaces the state machine you have/.test(q.q) && q.kept, q);
      q = await askedFor({ mode: 'replace', level: 'graph', graph: { states: [{ name: 'start' }] }, rules: { setup: [], rules: [] } });
      ok('the empty default (one empty state, empty rules): nothing asked', !q.q && ai().script === SCRIPT, q);
      ok('"Start from…" uses the same check', w.hasOwnAI({ rules: { setup: [{ do: 'face', to: 'player' }], rules: [] } })
        && w.hasOwnAI({ graph: { states: [{ name: 's', enter: [{ do: 'anim', n: 1 }] }] } }) && !w.hasOwnAI({ graph: { states: [{ name: 'start' }] } }));
      // from "its base's AI": the status says the mode changed and that the copy is an approximation
      PS.cur.ai = { mode: 'original' }; w.aiRender(); await w.ownRender();
      await w.ownCopy();
      ok('Copy from "its base\'s AI": the status says the mode is now "Only my AI" and the copy is an approximation',
        /mode is now "Only my AI"/.test($('status').textContent) && /approximation/.test($('status').textContent), $('status').textContent);
      // badge tooltips: "close" with a list does not claim everything; "rough" says more
      ok('badge tooltips: close with a list says "see what it can\'t do"; rough has its own warning; close without one says it does it',
        /see what it can't do/.test(w.ownFidTitle({ fidelity: 'close', not_expressible: ['x'] })) && !/does what its real code does/.test(w.ownFidTitle({ fidelity: 'close', not_expressible: ['x'] }))
        && /only the outline/.test(w.ownFidTitle({ fidelity: 'rough', not_expressible: [] })) && /does what its real code does/.test(w.ownFidTitle({ fidelity: 'close', not_expressible: [] })));
      // "plus mine": the question
      const extendAnd = async (button) => {
        PS.cur.ai = { mode: 'extend', level: 'rules', rules: { setup: [], rules: [] } }; w.aiRender(); await w.ownRender();
        const p = w.ownCopy();
        await new Promise((r) => setTimeout(r, 50));
        const open = $('ai-own-dlg').open, text = $('ai-own-dlg-text').textContent, replaceShown = vis('ai-own-dlg-replace');
        d.querySelector(`#ai-own-dlg button[value="${button}"]`).click();
        await p;
        return { open, text, replaceShown, ai: ai() };
      };
      let r = await extendAnd('cancel');
      ok('Copy in "plus mine": asks first (its movement replaced, the attacks twice, its own movement attacks may stop), offers the switch; Cancel copies nothing',
        r.open && /every attack happens twice/.test(r.text) && /replaces .*'s own/.test(r.text) && /can also stop/.test(r.text) && !/two walks/.test(r.text) && r.replaceShown
        && r.ai.mode === 'extend' && r.ai.level === 'rules', r);
      r = await extendAnd('replace');
      ok('"Switch to Only my AI and copy": mode replace, the script', r.ai.mode === 'replace' && r.ai.script === SCRIPT && !$('ai-own-dlg').open, r.ai);
      r = await extendAnd('copy');
      ok('"Copy anyway": stays "plus mine" with the script, the status says only the attacks double and to cut it down', r.ai.mode === 'extend' && r.ai.script === SCRIPT && /Cut the copy down/.test($('status').textContent)
        && /every attack happens twice/.test($('status').textContent), [r.ai, $('status').textContent]);
      // a base-game class without "only my AI" (Witch): no switch offered
      const bg = (PS.lib.basegame || []).find((b) => b.name === 'majo');
      await pick({ id: 'zz_t2', name: 'T2', kind: 'basegame', base: 'majo', ai: { mode: 'extend', level: 'rules', rules: { setup: [], rules: [] } } });
      ok('base-game panel: "rough copy", "Its own AI: Witch"', $('ai-own-fid').textContent === 'rough copy' && /Witch/.test($('ai-own-title').textContent)
        && /says everything/.test($('ai-own-ne').textContent));
      if (bg && !bg.replace) {
        const p = w.ownCopy();
        await new Promise((res) => setTimeout(res, 50));
        const shown = vis('ai-own-dlg-replace'), text = $('ai-own-dlg-text').textContent;
        d.querySelector('#ai-own-dlg button[value="cancel"]').click();
        await p;
        ok('where "only my AI" isn\'t there: no switch offered, says why', !shown && /isn't there for Witch/.test(text), text);
        PS.cur.ai = { mode: 'original' }; w.aiRender(); await w.ownRender();
        const p2 = w.ownCopy();
        await new Promise((res) => setTimeout(res, 50));
        const open2 = $('ai-own-dlg').open;
        d.querySelector('#ai-own-dlg button[value="copy"]').click();
        await p2;
        ok('from "its base\'s AI" there, the copy can only go beside it: asked, then "plus mine"', open2 && ai().mode === 'extend' && ai().script === SCRIPT, ai());
      } else ok('Witch has "only my AI" now: the no-switch case not checked', true);
      // no file
      await pick({ id: 'zz_t3', name: 'T3', kind: 'clone', base: 'DLL_FCbat', clone: { name: 'DLL_ZZ_T3', image_base: '0x86100000' }, ai: { mode: 'extend', level: 'rules', rules: { setup: [], rules: [] } } });
      ok('no file: the panel says the summary isn\'t written yet; no buttons, no list, no "beside" line', vis('ai-own') && vis('ai-own-missing')
        && /isn't written yet/.test($('ai-own-missing').textContent) && !vis('ai-own-show') && !vis('ai-own-copy') && !vis('ai-own-summary')
        && !vis('ai-own-states-box') && !vis('ai-own-beside') && !vis('ai-own-view') && $('ai-own-fid').classList.contains('hidden'), $('ai-own-missing').textContent);
      await w.ownCopy();
      ok('no file: Copy does nothing', ai().level === 'rules');
      // a damaged file is said to be damaged (not "isn't written yet"), and is asked again; so is a failed request
      FAKE.DLL_FCbat = { found: false, kind: 'dlc', base: 'DLL_FCbat', title: '', error: 'dlc_DLL_FCbat.json can\'t be read: bad JSON' };
      w.eval('AI.own = {}'); await w.ownRender();
      ok('a damaged file: "is damaged" with the reason', /is damaged/.test($('ai-own-missing').textContent) && /bad JSON/.test($('ai-own-missing').textContent)
        && !/isn't written yet/.test($('ai-own-missing').textContent), $('ai-own-missing').textContent);
      await new Promise((r) => setTimeout(r, 0));
      ok('a damaged file\'s answer is not kept (asked again next time)', !w.eval('"DLL_FCbat" in AI.own'));
      delete FAKE.DLL_FCbat;
      const apiNow = w.api;
      w.api = async (path, opts) => { if (path === '/api/enemylib/ai_original') throw new Error('offline'); return apiNow(path, opts); };
      w.eval('AI.own = {}'); await w.ownRender();
      await new Promise((r) => setTimeout(r, 0));
      ok('a failed request: said so, and not kept for the page\'s life', /Could not ask/.test($('ai-own-missing').textContent) && !w.eval('"DLL_FCbat" in AI.own'), $('ai-own-missing').textContent);
      w.api = apiNow;
      // a base-game copy before the base-game list has loaded: never "only my AI"
      const keepBg = PS.lib.basegame;
      await pick({ id: 'zz_t6', name: 'T6', kind: 'basegame', base: 'majo', ai: { mode: 'original' } });
      PS.lib.basegame = undefined;
      const p6 = w.ownCopy();
      await new Promise((res) => setTimeout(res, 50));
      const open6 = $('ai-own-dlg').open, sw6 = vis('ai-own-dlg-replace');
      d.querySelector('#ai-own-dlg button[value="copy"]').click();
      await p6;
      PS.lib.basegame = keepBg;
      ok('base-game list not loaded: the copy goes beside its AI (asked, no switch), never "only my AI"', open6 && !sw6 && ai().mode === 'extend', ai());
      // ---- the room preview (enemies_ai.js simLoop; server: enemymaker.py ai_room_preview / ai_sheets, hodlib/aiscenarios)
      const SIMS = 'state start:\n    anim 1\n    goto walk\nstate walk:\n    move toward player 2\n    if distance(player) < 60:\n        goto hit\nstate hit:\n    move stop\n    attack 2\n    shoot "fireball" speed 3\n    wait 1\n    goto start\n';
      const sim = (b) => post('/api/enemylib/ai', Object.assign({ ai: { mode: 'replace', level: 'script', script: SIMS }, base: 'DLL_FCaxe', seconds: 4 }, b));
      const ids = ['flat', 'above', 'below', 'slope45_up', 'slope45_down', 'slope2_up', 'slope2_down', 'pit', 'wall', 'ledge'];
      const rooms = await Promise.all(ids.map((s) => sim({ scenario: s, distance: 200, character: 0 })));
      ok('preview op: every layout gives its room (cells, both floors) and a trace with detail rows', rooms.every((r, i) => r.room && r.room.id === ids[i]
        && r.room.cells.length === r.room.rows && r.trace.length > 20 && r.trace.every((t) => t.length === 6 && 'anim' in t[5] && 'face' in t[5])),
        rooms.map((r) => r.room && r.room.id));
      const above = rooms[1], below = rooms[2];
      ok('preview op: above / below put the enemy higher / lower than the player', above.room.enemy.floor < above.room.player.floor && below.room.enemy.floor > below.room.player.floor,
        [above.room.enemy, above.room.player]);
      const rows = rooms[0].trace, attackRow = rows.find((t) => t[4].some((e) => e[0] === 'attack'));
      ok('preview op: each row says the animation playing (anim 1 walking, attack 2 when it swings) and its real length',
        rows[2][5].anim === 1 && attackRow && attackRow[5].anim === 2 && rooms[0].anim_lengths['1'] > 0, [rows[2][5], attackRow && attackRow[5]]);
      const soma = rooms[0], maria = await sim({ scenario: 'flat', distance: 200, character: 8 });
      ok('preview op: Maria\'s body is 32 px (Soma 40) and she stands with her centre lower', maria.character.name === 'Maria' && maria.character.height === 32
        && soma.character.height === 40 && maria.player_pos[1] > soma.player_pos[1], [maria.character, maria.player_pos, soma.player_pos]);
      const unknown = await sim({ scenario: 'nowhere', distance: 'x', character: 99 });
      ok('preview op: an unknown layout, distance or character falls back (flat, 240 px, Soma)', unknown.room.id === 'flat' && unknown.room.distance === 240
        && unknown.character.id === 0, [unknown.room.id, unknown.room.distance, unknown.character.id]);
      const sh = await post('/api/enemylib/ai', { sheets: true, base: 'DLL_FCaxe', art: {}, character: 8 });
      ok('sheets op: the enemy\'s animations (frames with pivots and hitboxes, keys with durations) and a picture',
        !sh.enemy.error && sh.enemy.frames.length > 0 && sh.enemy.anims['1'] && sh.enemy.anims['1'].keys.every((k) => k[1] > 0) && /^data:image\/png/.test(sh.enemy.image), sh.enemy.error);
      ok('sheets op: the character\'s idle and walk, or why not (its pack missing)', sh.player.error ? /pack|missing/.test(sh.player.error) : sh.player.frames.length > 0 && sh.player.anims[String(sh.character.idle)], sh.player.error);
      const noSprite = await post('/api/enemylib/ai', { sheets: true, base: 'ent', art: {}, character: 0 });
      ok('sheets op: a base with no sprite here says so (the page draws an outline)', !!noSprite.enemy.error, noSprite.enemy);
      // the page: the shared character picker drives it; sprites drawn; fallbacks drawn as outlines
      ok('page: the character picker (#ai-char) and the layout, distance and facing pickers are there', !!$('ai-char') && !!$('ai-layout') && !!$('ai-distance') && !!$('ai-facing'));
      await pick({ id: 'zz_t5', name: 'T5', kind: 'clone', base: 'DLL_FCaxe', clone: { name: 'DLL_ZZ_T5', image_base: '0x86200000' }, ai: { mode: 'replace', level: 'script', script: SIMS } });
      if (![...$('ai-char').options].some((o) => o.value === '8')) $('ai-char').insertAdjacentHTML('beforeend', '<option value="8">Maria</option>');
      $('ai-char').value = '8'; $('ai-char').dispatchEvent(new Event('change'));
      const waitFor = async (f, ms = 15000) => { const t0 = Date.now(); while (!f() && Date.now() - t0 < ms) await new Promise((r) => setTimeout(r, 100)); return f(); };
      await waitFor(() => w.eval('AI.sim && AI.sim.character && AI.sim.character.id === 8 && !!AI.playerSheets["8"] && !!AI.enemySheets["DLL_FCaxe|{}"]'));
      ok('page: picking Maria runs the preview with her (the check sends the character)', w.eval('AI.sim.character.name') === 'Maria', w.eval('AI.sim && AI.sim.character'));
      const pixels = () => { const c = $('ai-sim'), g = c.getContext('2d').getImageData(0, 0, c.width, c.height).data, seen = new Set(); let lit = 0;
        for (let i = 0; i < g.length; i += 16) { if (g[i + 3]) { lit++; seen.add((g[i] << 16) | (g[i + 1] << 8) | g[i + 2]); } } return { lit, colours: seen.size }; };
      await new Promise((r) => setTimeout(r, 300));
      const drawn = w.eval('AI.drawn'), px1 = pixels();
      ok('page: the canvas is drawn (not blank): the room, the enemy\'s sprite' + (w.eval('AI.playerSheets["8"].error') ? '' : ' and Maria\'s'),
        px1.lit > 1000 && px1.colours > 30 && drawn.enemy === 'sprite' && (drawn.player === 'sprite' || !!w.eval('AI.playerSheets["8"].error')), [px1, drawn]);
      ok('page: the note names the layout and Maria\'s 32 px body', /Same level|platform|slope|pit|wall|ledge/.test($('ai-sim-note').textContent) && /Maria: a 32 px tall body/.test($('ai-sim-note').textContent), $('ai-sim-note').textContent);
      const keepE = w.eval('AI.enemySheets["DLL_FCaxe|{}"]'), keepP = w.eval('AI.playerSheets["8"]');
      w.eval('AI.enemySheets["DLL_FCaxe|{}"] = { error: "test" }; AI.playerSheets["8"] = { error: "test: not installed" }; simNote()');
      await new Promise((r) => setTimeout(r, 300));
      const fb = w.eval('AI.drawn'), px2 = pixels();
      ok('page: without sprites both are drawn as outlines of their bodies, and the note says so', fb.enemy === 'outline' && fb.player === 'outline' && px2.lit > 1000
        && /isn't in your game files/.test($('ai-sim-note').textContent) && /outline of its body box/.test($('ai-sim-note').textContent), [fb, $('ai-sim-note').textContent]);
      PS.ai_keep = [keepE, keepP]; w.eval('AI.enemySheets["DLL_FCaxe|{}"] = S.ai_keep[0]; AI.playerSheets["8"] = S.ai_keep[1]; delete S.ai_keep');
      let asks = 0;
      const realApi2 = w.api;
      w.api = async (path, opts) => { if (path === '/api/enemylib/ai' && /"sheets":true/.test(opts.body)) asks++; return realApi2(path, opts); };
      w.aiCheckSoon(true);
      await new Promise((r) => setTimeout(r, 1500));
      w.api = realApi2;
      ok('page: sheets are cached (no second sheets request for the same enemy and character)', asks === 0, asks);
      // ---- round 56: the names; the force-0 note in both modes; the preview note for anim-only "plus mine" scripts
      ok('r56 names: sakyu is the Succubus, succ is Yorick', w.eval('baseName("sakyu")') === 'Succubus' && w.eval('baseName("succ")') === 'Yorick',
        [w.eval('baseName("sakyu")'), w.eval('baseName("succ")')]);
      const ANIMS = 'state a:\n    every 0.5:\n        anim 0\n';
      await pick({ id: 'zz_t7', name: 'T7', kind: 'basegame', base: 'axe_am', ai: { mode: 'replace', level: 'script', script: ANIMS } });
      const n7r = $('ai-note').textContent;
      PS.cur.ai.mode = 'extend'; w.aiRender();
      const n7e = $('ai-note').textContent;
      ok('r56 page: the "already playing" note in both modes, with the attack N / anim N line; the new wait and cycle wording',
        /does nothing until that run ends/.test(n7r) && /does nothing until that run ends/.test(n7e) && /does not make N loop until it is said again/.test(n7e)
        && !/never starts again/.test(n7e + n7r) && !/in its attacks/.test(n7e) && /While its own AI waits on one of its animations \(also when its own AI started that state\)/.test(n7e)
        && /would keep it in that state for good/.test(n7e) && !/cut that attack short/.test(n7e), [n7r, n7e]);
      const simOk = w.eval('!!(AI.sim && AI.sim.room)');
      if (simOk) {
        w.eval('simNote()');
        const s7 = $('ai-sim-note').textContent;
        PS.cur.ai = { mode: 'extend', level: 'script', script: 'state a:\n    move forward 1\n' }; w.eval('simNote()');
        const s7b = $('ai-sim-note').textContent;
        await pick({ id: 'zz_t8', name: 'T8', kind: 'basegame', base: 'zombi', ai: { mode: 'extend', level: 'script', script: ANIMS } });
        w.eval('simNote()');
        const s8 = $('ai-sim-note').textContent;
        ok('r56 preview note: an anim-only "plus mine" script on a class with waits / cycle states (Axe Knight) says the game ignores some; not without animations, not on the Zombie',
          /the game ignores some of them/.test(s7) && !/the game ignores some of them/.test(s7b) && !/the game ignores some of them/.test(s8), [s7, s7b, s8]);
      } else ok('r56 preview note: no preview room yet, not checked', true);
      // a variant: no AI section at all
      await pick({ id: 'zz_t4', name: 'T4', kind: 'variant', base: 'DLL_FCzombi', ai: { mode: 'original' } });
      ok('a variant (no AI of its own): no panel', !vis('ai-sec') && !vis('ai-own'));
    } finally {
      w.api = realApi; w.confirm = realConfirm;
      try { PS.cur = null; PS.dirty = false; } catch (e) { /* gone */ }
    }
  } catch (e) {
    ok('ran to the end', false, e.stack || e.message);
  } finally {
    if (frame) frame.remove();
  }
  return out;
})();
