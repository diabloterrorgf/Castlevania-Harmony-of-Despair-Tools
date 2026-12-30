// The end-to-end flow of an enemy made from scratch (M4 step 4: enemies_own.js's Behaviour tab, enemies_ai.js for
// "My AI", the shared action bar in enemies.js; server: enemymaker.py's `ai` with base "own", arena / preview_in_game /
// build for own enemies; the level editor's library picker in editor.js). In a hidden frame of the Enemy Maker: a new own
// enemy with three PNG frames, box 0 and three animations (one plays once), then the Behaviour tab (stand still, gravity
// and the collision box from box 0 / by hand, the patrol's fields and their limits, "My AI" with the AI editor moved into
// the tab, extend and shooting greyed out with aicomp's words), the AI check and preview with its own sprites and box,
// Save, "Start from…" (M4 step 5: each tab's piece and the stats from the base game's zombie when it is installed, asked
// first, only that part replaced, the game-art note), and Build / Test in game refused or failing the right way (no real build here; a kit or compiler message opens
// the kit dialog). Then, when the library has the game-test enemy "M4 Spikelet" (built by the M4 step 4 setup), the
// level editor: the level projects/zz_test_m4_ui.json keeps it, the check is clean, and the library picker adds it. The
// enemy this makes is deleted at the end; its test pictures go to projects/assets as zz_ownflow_* (reused each run). Run
// on a freshly loaded editor page:
//   await (await fetch('/static/tests/ownflow.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
(async () => {
  const out = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail)]);
  const post = (p, b) => api(p, { method: 'POST', body: JSON.stringify(b) });
  const fails = async (p, b, re) => { try { await post(p, b); return false; } catch (e) { return re.test(e.message) ? true : e.message; } };
  const made = [];
  let frame = null;
  const canvas = (w, h, draw) => { const c = document.createElement('canvas'); c.width = w; c.height = h; draw(c.getContext('2d'), c); return c; };
  const pic = (color, x, w) => canvas(24, 32, (c) => { c.fillStyle = color; c.fillRect(x, 4, w, 27); c.fillStyle = '#ffffff'; c.fillRect(x + 2, 8, 3, 3); });
  const asFile = (c, name) => new Promise((res) => c.toBlob((b) => res(new File([b], name, { type: 'image/png' })), 'image/png'));
  const J = (v) => JSON.stringify(v);
  const $id = (id) => document.getElementById(id);   // (the level editor's page; $ below is the Enemy Maker frame's)
  const sleepTop = (ms) => new Promise((r) => setTimeout(r, ms));
  const realConfirm = window.confirm;
  try {
    frame = document.createElement('iframe');
    frame.style.cssText = 'position:fixed;left:-3000px;top:0;width:1600px;height:1000px';
    frame.src = '/enemies';
    document.body.appendChild(frame);
    const w = await new Promise((res, rej) => {
      const t0 = Date.now();
      const tick = () => { try { if (frame.contentWindow.obRender && frame.contentWindow.eval('S.lib && AI.ownRefusals && true')) return res(frame.contentWindow); } catch (e) { /* loading */ }
        if (Date.now() - t0 > 20000) rej(new Error('the Enemy Maker page did not load')); else setTimeout(tick, 100); };
      tick();
    });
    const d = w.document, $ = (id) => d.getElementById(id), PS = w.eval('S'), O = w.eval('OWN'), AIx = w.eval('AI');
    const vis = (id) => !$(id).classList.contains('hidden') && !$(id).closest('.hidden');
    const until = async (fn, ms = 15000) => { const t0 = Date.now(); while (Date.now() - t0 < ms) { try { if (fn()) return true; } catch (e) { /* not yet */ } await sleepTop(100); } return false; };
    const fire = (el, type, value) => { if (value !== undefined) el.value = value; el.dispatchEvent(new w.Event(type, { bubbles: true })); };
    const msgs = (id) => [...$(id).querySelectorAll('li')].map((li) => li.textContent);
    w.confirm = () => true;
    const mv = () => PS.cur.own.move;
    ok('the page has aicomp\'s refusals (extend, shoot)', /no AI of its own to run beside/.test(AIx.ownRefusals.extend || '') && /no projectiles yet/.test(AIx.ownRefusals.shoot || ''), AIx.ownRefusals);

    // ---- a new enemy with three frames, box 0, three animations
    $('em-kind').value = 'own'; $('em-kind').dispatchEvent(new w.Event('change'));
    $('em-new').click();
    ok('a new enemy from scratch', await until(() => PS.cur && PS.cur.kind === 'own' && vis('em-own')), PS.cur && PS.cur.kind);
    made.push(PS.cur.id);
    ok('the action bar: Build modules and Test in game shown; not built yet', vis('em-build') && vis('em-test') && (w.eval('S.lib.script_enemies') ? /Nothing to build: the game runs it from its script/ : /Not built yet: press Build modules/).test($('em-modules').textContent), $('em-modules').textContent);
    ok('the AI editor is not shown while it stands still', !vis('ai-sec'));
    await w.ownAddFiles([await asFile(pic('#a040c0', 4, 16), 'zz_ownflow_f0.png'), await asFile(pic('#40a0c0', 4, 16), 'zz_ownflow_f1.png'),
      await asFile(pic('#c0a040', 2, 20), 'zz_ownflow_f2.png')]);
    ok('three frames, packed', await until(() => PS.cur.own.frames.length === 3 && O.pack && O.pack.frames.length === 3), $('status').textContent);
    w.eval(`edit((x) => { x.own.frames.forEach((f, i) => { f.pivot = [12, 31]; f.boxes = [i === 2 ? [2, 4, 22, 31] : [4, 4, 20, 31]]; });
      x.own.anims = [{ name: 'idle', keys: [[0, 30]], loop: true }, { name: 'walk', keys: [[0, 10], [1, 10]], loop: true }, { name: 'bite', keys: [[1, 6], [2, 12]], loop: false }]; });`);

    // ---- Behaviour: stand still, gravity, the collision box
    $('own-tabs').querySelector('[data-tab="behaviour"]').click();
    ok('Behaviour tab shows (the other tabs hidden)', vis('own-behaviour') && !vis('own-art') && !vis('own-anims') && O.tab === 'behaviour');
    ok('stand still is picked; gravity off and free; no collision box', d.querySelector('input[name="ob-think"][value="idle"]').checked && !$('ob-gravity').checked &&
      !$('ob-gravity').disabled && $('ob-box').value === 'none' && !vis('ob-half-l') && !vis('ob-hand') && !vis('ob-patrol') && !vis('ob-ai-host'));
    ok('its note says box 0 hurts on touch', /hurt by touching it/.test($('ob-note').textContent), $('ob-note').textContent);
    $('ob-gravity').checked = true; fire($('ob-gravity'), 'change');
    ok('gravity on: the collision box comes from box 0 ("none" greyed out)', mv().gravity === true && mv().box === 'auto' && $('ob-box').value === 'auto' &&
      $('ob-box').querySelector('option[value="none"]').disabled && vis('ob-half-l') && PS.dirty, mv());
    ok('the box shown is walker.box_from_hitbox of box 0 of animation 0\'s first frame (half 8, top 1 px lower)', /left -8, top -26, right 8, bottom 1 from the pivot \(16×27 px\)/.test($('ob-box-note').textContent), $('ob-box-note').textContent);
    fire($('ob-half'), 'input', '12');
    ok('a half width of 12: the box widens, with the 45° slope hint for walkers only (not while it stands still)', mv().half === 12 && /left -12, top -26, right 12/.test($('ob-box-note').textContent) &&
      !/45° slopes/.test($('ob-box-note').textContent), $('ob-box-note').textContent);
    fire($('ob-half'), 'input', '30');
    ok('a half width of 30 is refused (1-25)', mv().half === 12 && $('ob-half').classList.contains('err') && /1 to 25 px/.test($('status').textContent));
    fire($('ob-half'), 'input', '');
    ok('empty: box 0\'s own half width', mv().half === null && /left -8, top -26, right 8/.test($('ob-box-note').textContent));
    fire($('ob-box'), 'change', 'hand');
    ok('set by hand: starts from the box 0 box, its fields shown', J(mv().box) === '[-8,-26,8,1]' && vis('ob-hand') && !vis('ob-half-l') &&
      +$('ob-hand').querySelector('input[data-b="1"]').value === -26, mv().box);
    const hb = [...$('ob-hand').querySelectorAll('input[data-b]')];
    hb[0].value = '9'; fire(hb[0], 'change');
    ok('left past right is refused, the box unchanged', J(mv().box) === '[-8,-26,8,1]' && hb[0].classList.contains('err') && /left < right/.test($('status').textContent));
    hb[0].value = '-10'; hb[2].value = '10'; hb[1].value = '-30'; fire(hb[2], 'change');
    ok('a box by hand is kept', J(mv().box) === '[-10,-30,10,1]' && /left -10, top -30, right 10, bottom 1/.test($('ob-box-note').textContent), mv().box);
    fire($('ob-box'), 'change', 'auto');
    ok('back to "from box 0"', mv().box === 'auto');
    $('ob-gravity').checked = false; fire($('ob-gravity'), 'change');
    fire($('ob-box'), 'change', 'none');
    ok('gravity off again: "none" can be picked', mv().gravity === false && mv().box === null && !$('ob-box').querySelector('option[value="none"]').disabled);

    // ---- the patrol
    const think = (v) => { const r = d.querySelector(`input[name="ob-think"][value="${v}"]`); r.checked = true; fire(r, 'change'); };
    think('patrol');
    ok('patrol: gravity on and locked, a box from box 0, the walker\'s defaults', mv().think === 'patrol' && mv().gravity === true && $('ob-gravity').disabled && mv().box === 'auto' &&
      J(mv().patrol) === J({ speed: 40, ledges: 'turn', pause_chance: 3, pauses: [0.5, 0.8, 1.1, 1.4], idle: 0, walk: 1, cooldown: 0.2 }) && vis('ob-patrol'), mv());
    ok('its fields show them (animations by name)', +$('ob-p-speed').value === 40 && $('ob-p-pauses').value === '0.5, 0.8, 1.1, 1.4' && $('ob-p-walk').value === '1' &&
      $('ob-p-walk').options.length === 3 && /1: walk/.test($('ob-p-walk').selectedOptions[0].textContent) && $('ob-p-ledges').value === 'turn' && +$('ob-p-cool').value === 0.2);
    ok('hints on the fields (px a second, per mille, seconds)', /px a second/.test($('ob-p-speed').parentNode.title) && /per mille/.test($('ob-p-chance').parentNode.title) && /30 s/.test($('ob-p-pauses').parentNode.title));
    fire($('ob-p-speed'), 'change', '600');
    ok('speed 600 is refused (walker.Patrol: 1-479)', mv().patrol.speed === 40 && $('ob-p-speed').classList.contains('err') && /1 to 479/.test($('status').textContent));
    fire($('ob-p-speed'), 'change', '60');
    fire($('ob-p-pauses'), 'change', '0.5, 40');
    ok('a pause of 40 s is refused', J(mv().patrol.pauses) === '[0.5,0.8,1.1,1.4]' && $('ob-p-pauses').classList.contains('err'));
    fire($('ob-p-pauses'), 'change', '1, 2');
    fire($('ob-p-ledges'), 'change', 'walk off');
    fire($('ob-p-idle'), 'change', '2');
    ok('valid fields are kept', mv().patrol.speed === 60 && J(mv().patrol.pauses) === '[1,2]' && mv().patrol.ledges === 'walk off' && mv().patrol.idle === 2, mv().patrol);
    ok('a checked hint: the standing animation plays once but the patrol loops it', msgs('ob-msgs').some((m) => /standing animation \(2\) plays once/.test(m)), msgs('ob-msgs'));
    fire($('ob-half'), 'input', '14');
    ok('a walker over 10 px a side gets the slope hint', /45° slopes/.test($('ob-box-note').textContent));
    fire($('ob-half'), 'input', '8');
    $('ob-p-reset').click();
    ok('Defaults puts the walker\'s values back', mv().patrol.speed === 40 && mv().patrol.idle === 0 && mv().patrol.walk === 1);

    // ---- My AI: the AI editor moves into the tab
    think('ai');
    ok('My AI: the AI editor is in the Behaviour tab and shown, "Only my AI"', $('ai-sec').parentNode === $('ob-ai-host') && vis('ai-sec') && PS.cur.ai.mode === 'replace' &&
      $('ai-mode').value === 'replace' && PS.cur.ai.level === 'rules', PS.cur.ai);
    const ext = $('ai-mode').querySelector('option[value="extend"]'), orig = $('ai-mode').querySelector('option[value="original"]');
    ok('extend and "its base\'s AI" are greyed out, extend with aicomp\'s own words', ext.disabled && orig.disabled && ext.title === AIx.ownRefusals.extend && /no base/.test(orig.textContent));
    const byScript = !!w.eval('S.lib.script_enemies');   // (this game runs it from its script)
    ok('no "its own AI" panel (no base)', !vis('ai-own'));
    w.eval(`edit((x) => { x.ai.rules = { setup: [], rules: [{ when: { what: 'player_distance', op: '<', value: 80 }, do: [{ do: 'attack', value: 2 }], every: 0, chance: 100 }] }; }); aiRender();`);
    for (const on of [false, true]) {   // (a game that builds it into a module, and one that runs its script: there the game's own shots work without any of its own)
      w.eval(`S.lib.script_enemies = ${on}; edit((x) => { x.ai.rules.rules[0].do = [{ do: 'attack', value: 2 }]; }); aiRender();`);
      const how = on ? 'runs its script: ' : 'needs a module: ', note = $('ai-note').textContent;
      ok(how + 'the note says how it runs and what it can shoot', on ? /Shoot with "bone" fires one of the game's own shots/.test(note) && !/greyed out|no projectiles yet/.test(note)
        : /compiled into its own module/.test(note) && note.includes(AIx.ownRefusals.shoot), note);
      const kindSel = $('ai-rules').querySelector('select[data-kind]'), shootOpt = kindSel && kindSel.querySelector('option[value="shoot"]');
      ok(how + (on ? 'the action list has shoot' : 'the action list has shoot greyed out with aicomp\'s words'), shootOpt && (on ? !shootOpt.disabled : shootOpt.disabled && shootOpt.title === AIx.ownRefusals.shoot), shootOpt && shootOpt.outerHTML);
      w.eval(`edit((x) => { x.ai.rules.rules[0].do = [{ do: 'shoot', name: 'bone', speed: 3, angle: 0 }]; }); aiRender();`);
      const inp = $('ai-rules').querySelector('input[data-path$=".name"]'), want = on ? 'ai-shots' : 'ai-own-shots';
      ok(how + 'the shots it offers', inp && inp.getAttribute('list') === want && w.tlEventFields({ do: 'shoot' }, 'x').includes(`list="${want}"`), inp && inp.outerHTML);
    }
    w.eval(`S.lib.script_enemies = ${J(byScript)}; edit((x) => { x.ai.rules.rules[0].do = [{ do: 'attack', value: 2 }]; }); aiRender();`);
    ok('the AI checks OK (rules)', await until(() => /^OK: /.test($('ai-status').textContent)), $('ai-status').textContent);
    ok('the preview uses its own collision box', await until(() => AIx.sim && J(AIx.sim.box) === '[-8,-26,8,1]'), AIx.sim && AIx.sim.box);
    ok('the preview\'s picture is its own packed frames (3) and animations', await until(() => { const s = AIx.enemySheets[w.eval('simKey(S.cur)')]; return s && !s.error && s.frames.length === 3 && s.anims['2'] && s.anims['2'].loop === false && s.im; }),
      Object.keys(AIx.enemySheets));
    ok('and it is drawn as a sprite (not an outline)', await until(() => AIx.drawn && AIx.drawn.enemy === 'sprite'), AIx.drawn);
    // a script that shoots: refused by aicomp, with its words
    w.eval(`edit((x) => { x.ai = { mode: 'replace', level: 'script', script: 'state a:\\n    shoot "fireball" speed 3\\n    wait 1\\n' }; }); aiRender();`);
    if (w.eval('S.lib.script_enemies')) {   // (this game runs its script itself)
      ok('a script that shoots: the game can run it, and "Preview in game" does not wait for it', await until(() => /All right.*the game can run it/.test($('lua-list').textContent)) && w.luaBlocked() === '', [$('lua-list').textContent, w.luaBlocked()]);
    } else ok('a script that shoots: the list says the game can\'t run that line yet', await until(() => /Preview only, line \d+.*no projectiles yet/.test($('lua-list').textContent)), $('lua-list').textContent);
    const sc = 'state start:\n    anim 2\n    goto watch\nstate watch:\n    if anim_done:\n        goto rest\nstate rest:\n    anim 0\n    wait 1\n    goto start\n';
    w.eval(`edit((x) => { x.ai = { mode: 'replace', level: 'script', script: ${J(sc)} }; }); aiRender();`);
    ok('an anim_done script checks OK (the converter joins start and watch: 2 states)', await until(() => /^OK: 2 states/.test($('ai-status').textContent)), $('ai-status').textContent);
    ok('the Behaviour checks say animation 2 plays once (anim_done)', (w.obRender(), msgs('ob-msgs').some((m) => /animation 2 plays once: .*wait for its end/.test(m))), msgs('ob-msgs'));

    // ---- the server's ai op for own enemies
    const own = JSON.parse(J(PS.cur.own)), body = { ai: PS.cur.ai, base: 'own', seconds: 3, own: { name: PS.cur.name, own }, scenario: 'flat', distance: 200, character: 0 };
    const r = await post('/api/enemylib/ai', body);
    const rows = (r.trace || []).filter((x) => x[5]);
    ok('ai op (base "own"): its box, its animation lengths, a trace', !r.error_text && J(r.box) === '[-8,-26,8,1]' && J(r.anim_lengths) === J({ 0: 30, 1: 20, 2: 18 }) && rows.length > 10, [r.error_text, r.box, r.anim_lengths]);
    const a2 = rows.filter((x) => x[5].anim === 2), a0 = rows.filter((x) => x[5].anim === 0);
    ok('the one-shot plays without looping, then anim_done moves the AI on (animation 0, state rest)', a2.length && a2.every((x) => !x[5].loop) && a0.length && a0[0][0] >= 0.29 && a0[0][3] === 2,
      [a2.slice(0, 2), a0.slice(0, 2)]);
    const r2 = await post('/api/enemylib/ai', Object.assign({}, body, { ai: { mode: 'extend', level: 'script', script: sc } }));
    ok('ai op: extend refused with aicomp\'s words', r2.error_text === AIx.ownRefusals.extend, r2.error_text);
    const sh = await post('/api/enemylib/ai', { sheets: true, base: 'own', own: { name: PS.cur.name, own }, character: 0 });
    ok('ai sheets (base "own"): its frames with box 0 from the pivot, its animations, and the character', sh.enemy && sh.enemy.frames.length === 3 && J(sh.enemy.frames[0][6]) === '[[-8,-27,16,27]]' &&
      sh.enemy.anims['1'].keys.length === 2 && !!sh.player, sh.enemy && sh.enemy.frames[0]);
    const r3 = await post('/api/enemylib/ai', Object.assign({}, body, { own: { name: 'x', own: Object.assign({}, own, { frames: [] }) } }));
    ok('ai op: an own section with no frames still checks the AI (no preview)', !r3.error_text && r3.states.length === 3 && !r3.room, r3.error_text);

    // ---- Save
    $('em-save').click();
    ok('Save keeps the behaviour and the AI', await until(() => !PS.dirty), $('status').textContent);
    const lib = (await api('/api/enemylib')).enemies.find((e) => e.id === made[0]);
    ok('saved: My AI, gravity, box from box 0 (half 8), the script', lib && lib.own.move.think === 'ai' && lib.own.move.gravity === true && lib.own.move.box === 'auto' &&
      lib.own.move.half === 8 && lib.ai.mode === 'replace' && lib.ai.script === sc && !lib.ai_error, lib && [lib.own.move, lib.ai_error]);
    ok('the library says: not built yet', lib.build && !lib.build.built && lib.build.stale, lib.build);
    ok('switching tabs and back keeps the AI editor in the tab', ($('own-tabs').querySelector('[data-tab="art"]').click(), !vis('ai-sec')) &&
      ($('own-tabs').querySelector('[data-tab="behaviour"]').click(), vis('ai-sec') && $('ai-sec').parentNode === $('ob-ai-host')));

    // ---- "Start from…" (M4 step 5): one part from an installed base, after a yes; only that part changes
    const zb = [...$('own-start-base').options].find((o) => o.value === 'zombi');
    if (!zb) ok('(the base game\'s zombie is not installed here: Start from… steps skipped)', true);
    else {
      $('own-start-base').value = 'zombi';
      const snap = () => J({ own: PS.cur.own, ai: PS.cur.ai, hp: PS.cur.hp });
      const tab = (t) => $('own-tabs').querySelector(`[data-tab="${t}"]`).click();
      tab('art');
      ok('Start from: the button follows the tab (Art)', vis('own-start') && $('own-start-go').textContent === 'Art from it…' && $('own-start-go').dataset.piece === 'art', $('own-start-go').textContent);
      let asked = '';
      w.confirm = (q) => { asked = q; return false; };
      const s0 = snap();
      await w.ownStartGo('art');
      ok('Start from asks first; No changes nothing', /replaces its art/.test(asked) && /needs the base game installed/.test(asked) && snap() === s0, asked);
      w.confirm = () => true;
      const before = JSON.parse(s0);
      await w.ownStartGo('stats');
      const zst = (await post('/api/enemylib/own_start', { base: 'zombi', piece: 'stats', enemy: { name: 'x', own: PS.cur.own } })).stats;
      ok('Stats from it: its record\'s values, its art and AI untouched', PS.cur.hp === zst.hp && J(PS.cur.resist) === J(zst.resist) && J(PS.cur.own) === J(before.own) && J(PS.cur.ai) === J(before.ai) && +$('f-stats').querySelector('[data-k="hp"]').value === zst.hp, [PS.cur.hp, zst.hp]);
      await w.ownStartGo('art');
      const o1 = PS.cur.own;
      ok('Art from it: every frame a game frame of the zombie, the reference kept (game_art), no pictures', o1.frames.length > 0 && o1.frames.every((f) => 'game' in f) && o1.from.base === 'zombi' && o1.from.game_art === true &&
        J(o1.images) === '[]' && J(o1.move) === J(before.own.move) && J(PS.cur.ai) === J(before.ai), o1.from);
      ok('the Art tab says it uses the zombie\'s pictures and needs the base game', vis('own-gameart') && /pictures from your game \(needs the base game installed\)/.test($('own-gameart').textContent), $('own-gameart').textContent);
      ok('the packed view draws the game frames', await until(() => O.pack && O.pack.frames.length === o1.frames.length), $('own-pack-note').textContent);
      tab('anims');
      ok('Animations tab: "Animations from it…"', $('own-start-go').textContent === 'Animations from it…');
      const fr1 = J(PS.cur.own.frames);
      await w.ownStartGo('anims');
      ok('Animations from it: the zombie\'s animations on its frames, the frames untouched', PS.cur.own.anims.length > 0 && PS.cur.own.anims.every((a) => a.keys.every((k) => k[0] < PS.cur.own.frames.length)) && J(PS.cur.own.frames) === fr1, PS.cur.own.anims.map((a) => a.name));
      tab('frames');
      w.eval('edit((x) => { x.own.frames[0].boxes = [[0, 0, 4, 4]]; })');
      const an1 = J(PS.cur.own.anims);
      await w.ownStartGo('frames');
      ok('Frames and boxes from it: a game frame back to its base frame\'s boxes, animations untouched', !('boxes' in PS.cur.own.frames[0]) && J(PS.cur.own.anims) === an1, PS.cur.own.frames[0]);
      tab('behaviour');
      ok('Behaviour tab: "AI from it…"', $('own-start-go').textContent === 'AI from it…');
      const orig = await post('/api/enemylib/ai_original', { base: 'zombi' });
      const fr2 = J(PS.cur.own.frames), an2 = J(PS.cur.own.anims);
      await w.ownStartGo('ai');
      ok('AI from it: the zombie\'s own AI as only my AI, my AI chosen; frames and animations untouched', PS.cur.ai.mode === 'replace' && PS.cur.ai.script === orig.script && PS.cur.own.move.think === 'ai' &&
        J(PS.cur.own.frames) === fr2 && J(PS.cur.own.anims) === an2 && vis('ai-sec'), PS.cur.ai.mode);
      ok('server: a piece it doesn\'t know is refused', await fails('/api/enemylib/own_start', { base: 'zombi', piece: 'eyes', enemy: { name: 'x', own: PS.cur.own } }, /the piece is/));
      ok('server: frames from a base with no frames yet is refused', await fails('/api/enemylib/own_start', { base: 'zombi', piece: 'frames', enemy: { name: 'x', own: Object.assign({}, PS.cur.own, { frames: [], anims: [], from: undefined, images: [] }) } }, /no frames yet/));
      // (back to the saved enemy for the steps below)
      await w.loadLib(); PS.dirty = false; await w.select(made[0]);
    }

    // ---- Test in game / Preview in game / Build: refused or failing the right way (no game, no real build here)
    // (where the game runs its script it IS ready: Test and Preview in game would really install a room, so they are never pressed then)
    if (byScript) ok('nothing to build: the page says it is ready', w.ownReady(PS.cur) === '', w.ownReady(PS.cur));
    let arenaCalls = 0;
    const realApi = w.api;
    w.api = (p, o) => { if (/\/api\/enemylib\/arena|\/api\/export|\/api\/play/.test(p)) arenaCalls++; return realApi(p, o); };
    if (!byScript) $('em-test').click();
    if (!byScript) ok('Test in game, not built: "Build it first", nothing installed', await until(() => /Build it first/.test($('status').textContent)) && arenaCalls === 0, $('status').textContent);
    w.api = realApi;
    if (!byScript) ok('server: arena refuses it too', await fails('/api/enemylib/arena', { id: made[0] }, /build it first/));
    if (!byScript) ok('server: Preview in game refuses it too', await fails('/api/enemylib/preview_in_game', { id: made[0], layout: 'flat', distance: 200, facing: 'toward' }, /build it first/));
    if (!byScript) ok('the page\'s readiness check agrees', /Build it first/.test(w.ownReady(PS.cur)));
    // a build that starts on the server and fails there: no frames (a copy of this enemy without pictures)
    const bare = (await post('/api/enemylib/new', { base: 'own', kind: 'own' })).enemy;
    bare.name = 'zz ownflow bare';
    const sb = (await post('/api/enemylib/save', { enemy: bare })).enemy;
    made.push(sb.id);
    await w.loadLib(); await w.select(sb.id);
    $('em-build').click();
    ok('Build modules starts (log shown) and reports the server\'s refusal: no frames yet', await until(() => /Build failed: .*has no frames yet/.test($('status').textContent), 20000) && vis('em-log'), $('status').textContent);
    ok('the build button is free again', await until(() => !$('em-build').disabled));
    // a build's answer, stubbed in the page
    const realFetch = w.fetch;
    let statusAnswer = null;   // (the page reads build_status with fetch, starts the build with api)
    w.fetch = (u, o) => (u === '/api/enemylib/build_status' ? Promise.resolve({ json: () => Promise.resolve(statusAnswer) }) : realFetch(u, o));
    w.api = (p, o) => (p === '/api/enemylib/build' ? Promise.resolve({ ok: true }) : realApi(p, o));
    statusAnswer = { running: false, seconds: 1, log: ['x'], error: null, result: { built: ['dojutsu'], skipped: { hodfork: 'its compiler is missing' } } };
    $('em-build').click();
    ok('a game it was not built for is named, with why', await until(() => /not built: hodfork .*compiler is missing/.test($('status').textContent), 8000), $('status').textContent);
    statusAnswer = { running: false, seconds: 1, log: [], error: null, result: { built: ['dojutsu', 'hodfork'], skipped: {} } };
    await until(() => !$('em-build').disabled);
    w.status('');
    $('em-build').click();
    ok('a clean build says for which', await until(() => /Modules built for dojutsu, hodfork/.test($('status').textContent), 8000), $('status').textContent);
    w.api = realApi; w.fetch = realFetch;

    // ---- the game-test enemy (built by the setup), and the level editor
    const all = (await api('/api/enemylib')).enemies;
    const sp = all.find((e) => e.kind === 'own' && e.name === 'M4 Spikelet');
    if (!sp) ok('(the game-test enemy "M4 Spikelet" is not in the library: the level-editor steps are skipped)', true);
    else {
      ok('M4 Spikelet: built for both recomps, current', sp.build.built && !sp.build.stale && J(sp.build.modules.slice().sort()) === '["dojutsu","harmonyrecomp"]', sp.build);
      await w.loadLib(); await w.select(sp.id);
      ok('its page: "Built for" both, ready for Test in game (not pressed here)', /Built for: .*Dojutsu.*the older PC build|Built for: .*the older PC build.*Dojutsu/.test($('em-modules').textContent) && w.ownReady(PS.cur) === '', $('em-modules').textContent);
      const ms = await post('/api/enemylib/own_sprite', { name: sp.own.name });
      ok('own_sprite: its animation 0 for the level editor\'s map', ms.frames >= 1 && ms.w > 0 && ms.h > 0 && /^data:image\/png;base64,/.test(ms.image_data) && ms.durations.length === ms.frames, [ms.frames, ms.w, ms.h]);
      ok('own_sprite: a name with no build or library enemy is refused', await fails('/api/enemylib/own_sprite', { name: 'DLL_ZZZZQ' }, /no built pictures/));
      const pv = await post('/api/enemylib/arena', { id: sp.id });
      const ce = pv.project.custom_enemies[0];
      ok('arena (Test in game\'s room, nothing installed here): base "own", its name and address, its AI', ce.base === 'own' && ce.own.name === sp.own.name && ce.ai && ce.ai.mode === 'replace', ce);
      // the level editor (this page)
      for (let k = 0; k < 200 && !S.ready; k++) await sleepTop(100);
      window.confirm = () => true;
      document.querySelectorAll('dialog[open]').forEach((x) => x.close());
      S.dirty = false; S.edits = 0;
      const sel = $id('sel-project');
      if (![...sel.options].some((o) => o.value === 'zz_test_m4_ui')) ok('(projects/zz_test_m4_ui.json is not listed: level steps skipped)', true);
      else {
        sel.value = 'zz_test_m4_ui'; await openNamed('zz_test_m4_ui');   // (awaited: the page may have opened it already)
        for (let k = 0; k < 100 && !(S.project && S.project.name === 'zz_test_m4_ui' && S.savedAs === 'zz_test_m4_ui'); k++) await sleepTop(100);
        await sleepTop(500);
        const c = ceList()[0];
        ok('the level keeps its enemy made from scratch (base "own", its section and AI)', c && c.base === 'own' && c.own && c.own.name === sp.own.name && c.ai && c.ai.mode === 'replace', c);
        ok('the map draws its own sprite (animation 0), not a blank', await until(() => { const m = enemySprite('@' + c.id); return m && m.im && m.frames >= 1; }, 15000), CE_OWN_SPR.failed);
        ok('two placed in each mode (one penned, one free); labelled "made from scratch"', ceCountPlaced(c.id) === 4 && /made from scratch/.test(enemyLabel('@' + c.id)), [ceCountPlaced(c.id), enemyLabel('@' + c.id), (S.project.normal.enemies || []).map((e) => e.name)]);
        await ceLoadLib();
        const bad = checkLevel().filter((it) => it.sev === 'error' && /Spikelet|own|scratch|cannot be used as a base/.test(it.msg));
        ok('the level check: no error for it, the proxy note', !bad.length && checkLevel().some((it) => /M4 Spikelet is made from scratch: players need (the HoD proxy|OpenHoD)/.test(it.msg)), bad.map((x) => x.msg));
        ceOpen(c.id);
        ok('the dialog: its note, no colours section, its base menu locked', /Made from scratch \(DLL_/.test($id('ce-lib-text').textContent) && $id('ce-art-sec').classList.contains('hidden') && $id('ce-base-now').disabled);
        ok('the library picker lists it as made from scratch', [...$id('ce-lib').options].some((o) => o.value === sp.id && /made from scratch/.test(o.textContent)));
        $id('ce-lib').value = sp.id; $id('ce-lib-add').click();
        ok('adding it again is refused: in this level already', /in this level already/.test($id('status').textContent) && ceList().length === 1, $id('status').textContent);
        S.project.custom_enemies = []; ceRenderList();
        $id('ce-lib').value = sp.id; $id('ce-lib-add').click();
        const n = ceList()[0];
        ok('the picker adds it as to_level does: base "own", name and address, its AI, the library link', n && n.base === 'own' && J(n.own) === J({ name: sp.own.name, image_base: sp.own.image_base }) &&
          n.ai && n.ai.script === sp.ai.script && n.library.id === sp.id && n.gravity === undefined, n);
        $id('dlg-enemies').close();
        S.dirty = false; S.edits = 0;
        sel.value = 'zz_test_m4_ui'; await openNamed('zz_test_m4_ui');   // (reloaded from disk: nothing saved)
        await sleepTop(800);
      }
    }
  } catch (e) {
    ok('no exception', false, e.stack || String(e));
  } finally {
    window.confirm = realConfirm;
    if (frame) frame.remove();
    for (const id of made) await post('/api/enemylib/delete', { id }).catch(() => {});
  }
  ok('cleaned up', !(await api('/api/enemylib')).enemies.some((e) => made.includes(e.id)));
  return out;
})();
