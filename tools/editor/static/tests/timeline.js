// The Enemy Maker's Timeline tab (enemies_timeline.js; server: hodlib/enemytimeline.py through enemyai.to_script and
// /api/enemylib/ai_timeline). The server ops first (a timeline AI checks to a script with its pc_lines; a made script
// reads back; a hand-written one is read-only), then the tab on the Enemy Maker page in a hidden frame, on a clone made
// for the test (deleted at the end): the tab shows for "only my AI"; palette chip click and drag add blocks; a block
// drag reorders and moves to another lane; a grip drag changes its time; the inspector edits a block (move speed and
// "until" condition, an attack's timed sound); phases add / rename; a lane rename updates the lanes going to it; the
// random end's weights; the AI check runs (OK); the playhead marks a block while the preview plays; Edit as script and
// back is lossless; a hand-edited script opens read-only, the level stays "script"; save and reload keeps the timeline.
// Run on an editor page:
//   await (await fetch('/static/tests/timeline.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
(async () => {
  const out = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail)]);
  const post = (p, b) => api(p, { method: 'POST', body: JSON.stringify(b) });
  const canon = (v) => JSON.stringify(v, (k, x) => (x && typeof x === 'object' && !Array.isArray(x) ? Object.fromEntries(Object.keys(x).sort().map((kk) => [kk, x[kk]])) : x));
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const made = [];
  let frame = null;
  try {
    // ---- the server ops
    const TL0 = { phases: [{ name: 'calm', lanes: [
      { name: 'stalk', blocks: [{ kind: 'move', mode: 'toward', speed: 1.2, until: { what: 'player_distance', op: '<', value: 120 }, max: 4 },
        { kind: 'goto_if', when: { what: 'player_distance', op: '<', value: 120 }, lane: 'slash' }], end: { to: 'loop' } },
      { name: 'slash', blocks: [{ kind: 'windup', anim: 2, seconds: 0.4, face: true }, { kind: 'attack', anim: 3, seconds: 1, events: [{ at: 0.2, do: 'sound', n: 98 }] },
        { kind: 'cooldown', seconds: 0.8 }], end: { to: 'random', choices: [{ lane: 'stalk', weight: 70 }, { lane: 'slash', weight: 30 }] } }] },
    { name: 'rage', when: { what: 'hp_percent', op: '<', value: 50 }, lanes: [{ name: 'fury', blocks: [{ kind: 'attack', anim: 3, seconds: 0.6 }], end: { to: 'loop' } }] }] };
    const r0 = await post('/api/enemylib/ai', { ai: { mode: 'replace', level: 'timeline', timeline: TL0 }, base: 'DLL_FCaxe', seconds: 4, scenario: 'flat', distance: 200, character: 0 });
    ok('op: a timeline AI checks OK and gives its script, pc_lines and a trace', !r0.error_text && /^# timeline 1/.test(r0.script || '') && Array.isArray(r0.pc_lines) && r0.pc_lines.length > 5
      && Array.isArray(r0.trace) && r0.trace.length > 10, [r0.error_text, (r0.script || '').slice(0, 40)]);
    ok('op: trace rows carry the pc', r0.trace && r0.trace.some((t) => t[5] && typeof t[5].pc === 'number'));
    const rb = await post('/api/enemylib/ai_timeline', { script: r0.script });
    ok('op: the made script reads back to the same timeline', rb.timeline && canon(rb.timeline) === canon(TL0), rb);
    const hand = r0.script.replace('    # block cooldown', '    say "hi"\n    # block cooldown');
    const rh = await post('/api/enemylib/ai_timeline', { script: hand });
    ok('op: an extra line by hand: read-only, with its line', !rh.timeline && /say/.test(rh.readonly || '') && rh.line > 1, rh);
    const bad = await post('/api/enemylib/ai', { ai: { mode: 'replace', level: 'timeline', timeline: { phases: [{ name: 'a', lanes: [{ name: 'x', blocks: [{ kind: 'goto_if', when: { what: 'hp', op: '<', value: 1 }, lane: 'nowhere' }], end: { to: 'loop' } }] }] } } });
    ok('op: a lane going nowhere: an error naming its lane and block', /^lane x, block 1/.test(bad.error_text || ''), bad.error_text);

    // ---- a clone to work on
    const nc = (await post('/api/enemylib/new', { base: 'DLL_FCaxe', kind: 'clone' })).enemy;
    const sc = (await post('/api/enemylib/save', { enemy: Object.assign(nc, { name: 'T Timeline', ai: { mode: 'replace', level: 'rules', rules: { setup: [], rules: [] } } }) })).enemy;
    made.push(sc.id);

    // ---- the tab
    frame = document.createElement('iframe');
    frame.style.cssText = 'position:fixed;left:-3000px;top:0;width:1200px;height:1400px';
    frame.src = '/enemies';
    document.body.appendChild(frame);
    const w = await new Promise((res, rej) => {
      const t0 = Date.now();
      const tick = () => { try { if (frame.contentWindow.tlRender && frame.contentWindow.eval('S.lib && AI.presets.length')) return res(frame.contentWindow); } catch (e) { /* loading */ }
        if (Date.now() - t0 > 20000) rej(new Error('the Enemy Maker page did not load')); else setTimeout(tick, 100); };
      tick();
    });
    const d = w.document, $ = (id) => d.getElementById(id), q = (s) => d.querySelector(s), qa = (s) => [...d.querySelectorAll(s)];
    const vis = (id) => !$(id).classList.contains('hidden');
    const realConfirm = w.confirm;
    w.confirm = () => true;
    const ai = () => w.eval('S.cur.ai'), tl = () => ai().timeline, PS = w.eval('S');
    const lane = (j, p = 0) => tl().phases[p].lanes[j];
    const kinds = (j, p = 0) => lane(j, p).blocks.map((b) => b.kind).join(',');
    const waitFor = async (f, ms = 15000) => { const t0 = Date.now(); while (!f() && Date.now() - t0 < ms) await sleep(100); return f(); };
    const pe = (el, type, x, y, extra) => el.dispatchEvent(new w.PointerEvent(type, Object.assign({ bubbles: true, cancelable: true, clientX: x, clientY: y, button: 0, pointerId: 1, isPrimary: true }, extra || {})));
    const mid = (el) => { const r = el.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; };
    const click = (el) => { const [x, y] = mid(el); pe(el, 'pointerdown', x, y); pe(d, 'pointerup', x, y); };
    const drag = (el, x1, y1, extra) => { const [x, y] = mid(el); pe(el, 'pointerdown', x, y); pe(d, 'pointermove', x + 6, y, extra); pe(d, 'pointermove', x1, y1, extra); pe(d, 'pointerup', x1, y1, extra); };
    const blockEl = (l, b) => q(`#ai-timeline .tl-block[data-l="${l}"][data-b="${b}"]`);
    const chip = (k) => q(`#ai-timeline .tl-chip[data-kind="${k}"]`);
    const setVal = (el, v, evName = 'change') => { el.value = v; el.dispatchEvent(new w.Event(evName, { bubbles: true })); };
    try {
      await w.select(sc.id);
      ok('the clone is shown with "only my AI", rules', vis('ai-sec') && ai().mode === 'replace' && ai().level === 'rules', ai());
      q('#ai-tabs button[data-level="timeline"]').click();
      await waitFor(() => ai().level === 'timeline');
      ok('Timeline tab: level "timeline", the tab shown (rules hidden), one phase with one empty lane', ai().level === 'timeline' && vis('ai-timeline') && !vis('ai-rules')
        && tl().phases.length === 1 && tl().phases[0].lanes.length === 1 && !lane(0).blocks.length && qa('#ai-timeline .tl-chip').length === 16, tl());

      // palette: a click adds at the end of the chosen lane
      for (const k of ['move', 'windup', 'attack', 'cooldown']) click(chip(k));
      ok('chip clicks add blocks at the lane\'s end, in order', kinds(0) === 'move,windup,attack,cooldown' && qa('#ai-timeline .tl-block').length === 4, kinds(0));
      ok('the last added block is the chosen one (the inspector shows it)', w.eval('TL.sel && TL.sel.b') === 3 && /Cooldown/.test($('tl-insp').textContent), $('tl-insp').textContent);
      // a chip dragged between blocks 1 and 2
      const b2 = blockEl(0, 2).getBoundingClientRect();
      drag(chip('wait'), b2.left + 3, b2.top + b2.height / 2);
      ok('a chip dragged onto a lane goes in where it is dropped', kinds(0) === 'move,windup,wait,attack,cooldown', kinds(0));
      // a block dragged to the end of its lane
      const last = blockEl(0, 4).getBoundingClientRect();
      drag(blockEl(0, 2), last.right + 20, last.top + last.height / 2);
      ok('a block dragged along its lane moves there', kinds(0) === 'move,windup,attack,cooldown,wait', kinds(0));
      // a second lane, and a block dragged onto it
      q('#ai-timeline button[data-act="add-lane"]').click();
      ok('+ lane adds a named empty lane', tl().phases[0].lanes.length === 2 && lane(1).name === 'lane2' && !lane(1).blocks.length, tl().phases[0].lanes.map((l) => l.name));
      const tr1 = q('#ai-timeline .tl-track[data-l="1"]').getBoundingClientRect();
      drag(blockEl(0, 4), tr1.left + 10, tr1.top + tr1.height / 2);
      ok('a block dragged onto another lane moves there', kinds(0) === 'move,windup,attack,cooldown' && kinds(1) === 'wait', [kinds(0), kinds(1)]);
      // a grip drag: the cooldown's time, snapped to 0.05 s
      const z = w.eval('TL.zoom'), before = lane(0).blocks[3].seconds;
      const grip = blockEl(0, 3).querySelector('.tl-grip');
      ok('a timed block has a grip; an instant one would not', !!grip);
      const [gx, gy] = mid(grip);
      pe(grip, 'pointerdown', gx, gy); pe(d, 'pointermove', gx + 10, gy); pe(d, 'pointermove', gx + z * 0.52, gy); pe(d, 'pointerup', gx + z * 0.52, gy);
      ok('dragging the grip changes its time (snapped to 0.05 s)', Math.abs(lane(0).blocks[3].seconds - (before + 0.5)) < 1e-6, [before, lane(0).blocks[3].seconds]);
      const w0 = blockEl(0, 3).getBoundingClientRect().width;
      ok('its width follows its time', Math.abs(w0 - (before + 0.5) * z) < 2, [w0, (before + 0.5) * z]);

      // the inspector: the move block
      click(blockEl(0, 0));
      ok('a click on a block chooses it (inspector: Move)', w.eval('TL.sel && TL.sel.l === 0 && TL.sel.b === 0') && /Move/.test($('tl-insp').textContent) && blockEl(0, 0).classList.contains('sel'));
      const sp = q('#tl-insp input[data-path$=".blocks.0.speed"]');
      setVal(sp, '2.5', 'input');
      ok('typing a speed sets it (focus kept: the inspector is not redrawn)', lane(0).blocks[0].speed === 2.5 && d.contains(sp), lane(0).blocks[0]);
      setVal(q('#tl-insp select[data-timing]'), 'until');
      ok('timing "until": a condition and its "at most"', lane(0).blocks[0].until && lane(0).blocks[0].max === 5 && lane(0).blocks[0].seconds === undefined
        && !!q('#tl-insp select[data-path$=".until.what"]'), lane(0).blocks[0]);
      setVal(q('#tl-insp select[data-path$=".until.what"]'), 'hp_percent');
      setVal(q('#tl-insp input[data-path$=".until.value"]'), '40');
      ok('its condition is edited', lane(0).blocks[0].until.what === 'hp_percent' && lane(0).blocks[0].until.value === 40, lane(0).blocks[0].until);
      ok('an "until" block is drawn as "up to" its at most', blockEl(0, 0).classList.contains('upto'));
      // the attack's timed sound
      click(blockEl(0, 2));
      q('#tl-insp button[data-act="add-ev"]').click();
      ok('+ at a time: a sound at 0.2 s in the attack', (lane(0).blocks[2].events || []).length === 1 && lane(0).blocks[2].events[0].do === 'sound' && lane(0).blocks[2].events[0].at === 0.2,
        lane(0).blocks[2]);
      setVal(q('#tl-insp input[data-path$=".events.0.n"]'), '98', 'input');
      setVal(q('#tl-insp select[data-evkind]'), 'shoot');
      ok('the event changed to a shot keeps its time, takes a shot\'s fields', lane(0).blocks[2].events[0].do === 'shoot' && lane(0).blocks[2].events[0].at === 0.2
        && 'speed' in lane(0).blocks[2].events[0] && !('n' in lane(0).blocks[2].events[0]), lane(0).blocks[2].events[0]);
      setVal(q('#tl-insp select[data-evkind]'), 'sound');
      setVal(q('#tl-insp input[data-path$=".events.0.n"]'), '98', 'input');
      ok('back to a sound, number 98', lane(0).blocks[2].events[0].n === 98, lane(0).blocks[2].events[0]);
      // Delete removes the chosen block (not while typing in a field)
      click(chip('say'));
      const n0 = lane(0).blocks.length;
      d.activeElement && d.activeElement.blur && d.activeElement.blur();
      d.dispatchEvent(new w.KeyboardEvent('keydown', { key: 'Delete', bubbles: true }));
      ok('Delete removes the chosen block', lane(0).blocks.length === n0 - 1 && !lane(0).blocks.some((b) => b.kind === 'say'), kinds(0));
      click(blockEl(0, 0));
      const n1 = lane(0).blocks.length;
      $('ai-sec').style.display = 'none';
      d.dispatchEvent(new w.KeyboardEvent('keydown', { key: 'Delete', bubbles: true }));
      $('ai-sec').style.display = '';
      ok('Delete does nothing while the tab is off screen (another pane shown)', lane(0).blocks.length === n1, kinds(0));

      // lane ends, rename, random weights
      const endSel = (j) => q(`#ai-timeline select[data-end="${j}"]`);
      setVal(endSel(0), 'lane');
      setVal(q('#ai-timeline select[data-path="timeline.phases.0.lanes.0.end.lane"]'), 'lane2');
      ok('lane end "go to" another lane', lane(0).end.to === 'lane' && lane(0).end.lane === 'lane2', lane(0).end);
      setVal(endSel(1), 'random');
      ok('lane end "pick at random": two ways', lane(1).end.to === 'random' && lane(1).end.choices.length === 2, lane(1).end);
      const wIn = q('#ai-timeline input[data-path="timeline.phases.0.lanes.1.end.choices.0.weight"]');
      wIn.focus();
      setVal(wIn, '7', 'input');
      ok('typing a weight keeps the field (and its focus): the lanes are not redrawn', d.contains(wIn) && d.activeElement === wIn && lane(1).end.choices[0].weight === 7);
      setVal(wIn, '70', 'input');
      ok('a way\'s weight is edited', lane(1).end.choices[0].weight === 70, lane(1).end);
      q('#ai-timeline button[data-act="add-way"][data-l="1"]').click();
      ok('+ way adds a third', lane(1).end.choices.length === 3);
      const ln = q('#ai-timeline input[data-lname="1"]');
      setVal(ln, 'retreat');
      ok('renaming a lane renames the lanes going to it', lane(1).name === 'retreat' && lane(0).end.lane === 'retreat' && lane(1).end.choices.some((c) => c.lane === 'retreat'),
        [lane(0).end, lane(1).end]);
      setVal(q('#ai-timeline input[data-lname="1"]'), 'move');
      ok('a lane name that is a command is refused (kept as it was)', lane(1).name === 'retreat' && /Lane names/.test($('status').textContent), $('status').textContent);
      setVal(q('#ai-timeline input[data-lname="1"]'), lane(0).name);
      ok('a lane name used twice is refused', lane(1).name === 'retreat');

      // phases
      q('#ai-timeline button[data-act="add-phase"]').click();
      ok('+ phase: a second phase (HP below 50 %), shown, with its own lane', tl().phases.length === 2 && tl().phases[1].when.what === 'hp_percent' && tl().phases[1].when.value === 50
        && w.eval('TL.phase') === 1 && tl().phases[1].lanes.length === 1, tl().phases[1]);
      setVal(q('#ai-timeline input[data-pname="1"]'), 'rage');
      ok('a phase is renamed', tl().phases[1].name === 'rage');
      ok('a later phase\'s condition offers no "always" / "seconds in this state"', !q('#ai-timeline select[data-path="timeline.phases.1.when.what"] option[value="always"]')
        && !q('#ai-timeline select[data-path="timeline.phases.1.when.what"] option[value="time_in_state"]'));
      click(chip('attack'));
      ok('a chip click in phase 2 adds to its lane', kinds(0, 1) === 'attack', kinds(0, 1));
      q('#ai-timeline .tl-phases button[data-i="0"]').click();
      ok('the phase tabs switch the lanes shown', w.eval('TL.phase') === 0 && qa('#ai-timeline .tl-track').length === 2);

      // the Graph view (plan §12.1): lanes as nodes, lane ends dashed, If blocks solid; a port drag adds an If block
      q('#ai-timeline button[data-act="graph"]').click();
      const gsvg = () => q('#tl-graph svg'), gnode = (id) => q(`#tl-graph [data-node="${id}"]`), gedge = (id) => q(`#tl-graph .bh-edge[data-edge="${id}"]`);
      ok('Graph: the start and one node per lane', w.eval('TL.graph') && gnode('*') && gnode('l0') && gnode('l1') && !gnode('l2'),
        q('#tl-graph') && q('#tl-graph').innerHTML.slice(0, 300));
      ok('Graph: the start arrow, lane 1\'s end "go to retreat" and the random ends are dashed arrows', gedge('start') && gedge('end:0')
        && gedge('end:0').classList.contains('dashed') && gedge('end:1:0'), qa('#tl-graph .bh-edge').map((e) => e.dataset.edge));
      const nb1 = lane(1).blocks.length, gport = q('#tl-graph .bh-port[data-port="l1"]'), [gpx, gpy] = mid(gport);
      pe(gport, 'pointerdown', gpx, gpy); pe(gsvg(), 'pointerup', gpx, gpy);
      ok('Graph: a plain click on a port adds nothing', lane(1).blocks.length === nb1, kinds(1));
      const [hx, hy] = mid(gnode('l0'));
      pe(q('#tl-graph .bh-port[data-port="l1"]'), 'pointerdown', gpx, gpy);
      pe(gsvg(), 'pointermove', (gpx + hx) / 2, (gpy + hy) / 2);
      pe(gsvg(), 'pointerup', hx, hy);
      const gb = lane(1).blocks[nb1];
      ok('Graph: dragging lane 2\'s port onto lane 1 adds an If → lane 1 block at its end, chosen', lane(1).blocks.length === nb1 + 1 && gb.kind === 'goto_if'
        && gb.lane === lane(0).name && w.eval('TL.sel && TL.sel.l === 1 && TL.sel.b') === nb1, [kinds(1), gb]);
      ok('Graph: its solid arrow is drawn', gedge(`b:1:${nb1}`) && !gedge(`b:1:${nb1}`).classList.contains('dashed'));
      w.eval('TL.sel = null; tlRender(true)');   // (nothing chosen: the arrow's click must choose it)
      const ghit = gedge(`b:1:${nb1}`).querySelector('.bh-hit');
      pe(ghit, 'pointerdown', ...mid(ghit));
      ok('Graph: clicking an If arrow chooses its block (inspector: If)', w.eval('TL.sel && TL.sel.l === 1 && TL.sel.b') === nb1 && /If/.test($('tl-insp').textContent),
        [w.eval('JSON.stringify(TL.sel)'), $('tl-insp').textContent.slice(0, 80)]);
      d.activeElement && d.activeElement.blur && d.activeElement.blur();
      d.dispatchEvent(new w.KeyboardEvent('keydown', { key: 'Delete', bubbles: true }));
      ok('Graph: Delete removes it, its arrow goes', lane(1).blocks.length === nb1 && !gedge(`b:1:${nb1}`), kinds(1));
      q('#ai-timeline button[data-act="graph"]').click();
      ok('Graph off: the view goes', !w.eval('TL.graph') && !q('#tl-graph'));

      // the AI check
      await waitFor(() => /^OK|^Problem/.test($('ai-status').textContent) && w.eval('!!(AI.last && AI.last.script)') && /^# timeline 1/.test(w.eval('AI.last.script')));
      ok('the AI check runs on the timeline: OK, a script made', /^OK/.test($('ai-status').textContent) && /^# timeline 1/.test(w.eval('AI.last.script')) && w.eval('AI.last.pc_lines.length') > 5,
        [$('ai-status').textContent, w.eval('AI.last && AI.last.error_text')]);
      // the playhead
      const seen = await waitFor(() => { w.tlMarkNow(false); return !!q('#ai-timeline .tl-block.now'); }, 8000);
      ok('the playhead marks the block the preview is running', seen && /preview \d/.test($('tl-now').textContent), $('tl-now').textContent);
      // an error is shown on its block
      const keep = JSON.stringify(tl());
      lane(0).blocks.push({ kind: 'goto_if', when: { what: 'hp', op: '<', value: 1 }, lane: 'nowhere' });
      w.changed(true);
      await waitFor(() => /^Problem/.test($('ai-status').textContent) || !!q('#ai-timeline .tl-block.err'));
      ok('an error on a block is marked on that block', !!q('#ai-timeline .tl-block.err') && +q('#ai-timeline .tl-block.err').dataset.b === lane(0).blocks.length - 1,
        $('ai-status').textContent);
      lane(0).blocks.pop(); w.changed(true);
      await waitFor(() => /^OK/.test($('ai-status').textContent));
      ok('fixed: OK again, no block marked', /^OK/.test($('ai-status').textContent) && !q('#ai-timeline .tl-block.err') && JSON.stringify(tl()) === keep);

      // Edit as script, and back: lossless
      const tlBefore = canon(tl());
      $('ai-to-script').click();
      await waitFor(() => ai().level === 'script');
      ok('Edit as script: level "script", the made script shown, the timeline kept beside it', ai().level === 'script' && /^# timeline 1/.test(ai().script) && vis('ai-script')
        && !vis('ai-timeline') && canon(tl()) === tlBefore);
      const sNum = ai().script.replace(/cooldown|wait 1\.[0-9]+/, (m) => m);   // (unchanged: read back as is)
      ai().script = sNum.replace(/attack 2\n/, 'attack 4\n');
      q('#ai-tabs button[data-level="timeline"]').click();
      await waitFor(() => ai().level === 'timeline');
      ok('back to Timeline: read back (an animation number changed by hand comes back), level "timeline"', ai().level === 'timeline' && lane(0).blocks[2].anim === 4
        && canon(Object.assign(JSON.parse(tlBefore).phases[0].lanes[0].blocks[2], { anim: 4 })) === canon(lane(0).blocks[2]), lane(0).blocks[2]);
      lane(0).blocks[2].anim = 2;
      const tlNow = canon(tl());
      ok('otherwise identical', tlNow === tlBefore, [tlNow.length, tlBefore.length]);
      // a hand-edited script: read-only, the level stays "script"
      $('ai-to-script').click();
      await waitFor(() => ai().level === 'script');
      ai().script = ai().script.replace('    # block cooldown', '    say "mine"\n    # block cooldown');
      const handScript = ai().script;
      q('#ai-tabs button[data-level="timeline"]').click();
      await waitFor(() => !!q('#ai-timeline .tl-ro'));
      ok('a hand-edited script: the Timeline tab read-only with the note and its line; level stays "script", the script kept', ai().level === 'script' && ai().script === handScript
        && vis('ai-timeline') && !vis('ai-script') && /say/.test(q('#ai-timeline .tl-ro').textContent) && !!q('#ai-timeline .tl-readonly'), q('#ai-timeline .tl-ro') && q('#ai-timeline .tl-ro').textContent);
      const nb = lane(0).blocks.length;
      click(chip('wait'));
      ok('read-only: a chip click changes nothing', lane(0).blocks.length === nb && ai().level === 'script');
      q('#ai-timeline button[data-act="ro-script"]').click();
      ok('"Edit it as a script" shows the script again', vis('ai-script') && !vis('ai-timeline') && ai().level === 'script');
      q('#ai-tabs button[data-level="timeline"]').click();
      await waitFor(() => !!q('#ai-timeline .tl-ro'));
      const keepScript = ai().script;
      ai().script = 'state b:\n    move stop\n'; w.aiRender();
      ok('the read-only view goes when the script it was made for is replaced (Start from…, Copy)', !w.eval('TL.ro') && vis('ai-script') && !q('#ai-timeline .tl-ro'));
      ai().script = keepScript;
      q('#ai-tabs button[data-level="timeline"]').click();
      await waitFor(() => !!q('#ai-timeline .tl-ro'));
      const mine = PS.cur, other = JSON.parse(JSON.stringify(mine));
      other.id = 'zz_tl_other'; other.ai = { mode: 'replace', level: 'script', script: 'state a:\n    move stop\n', timeline: JSON.parse(tlBefore) };
      PS.cur = other; w.aiRender();
      ok('another enemy picked while the read-only view shows: its own script is shown, no note, no "go back"', !w.eval('TL.ro') && vis('ai-script') && !vis('ai-timeline')
        && !q('#ai-timeline .tl-ro') && $('ai-text').value === other.ai.script, [w.eval('!!TL.ro'), vis('ai-script'), vis('ai-timeline'), !!q('#ai-timeline .tl-ro'), $('ai-text').value]);
      PS.cur = mine; w.aiRender();
      q('#ai-tabs button[data-level="timeline"]').click();
      await waitFor(() => !!q('#ai-timeline .tl-ro'));
      q('#ai-timeline button[data-act="ro-back"]').click();
      await waitFor(() => ai().level === 'timeline' && vis('ai-timeline') && !q('#ai-timeline .tl-ro'));
      ok('"Go back to the timeline you had": level "timeline", editable', ai().level === 'timeline' && !q('#ai-timeline .tl-ro') && canon(tl()) === tlBefore);

      // save and reload
      await waitFor(() => /^OK/.test($('ai-status').textContent));
      await w.save();
      await w.loadLib();
      await w.select(sc.id);
      ok('saved and reloaded: level "timeline", the same timeline', ai().level === 'timeline' && canon(tl()) === tlBefore && vis('ai-timeline'),
        [ai().level, canon(tl()), tlBefore]);
      const lib = await api('/api/enemylib');
      const saved = lib.enemies.find((e) => e.id === sc.id);
      ok('the library file keeps it', saved && saved.ai.level === 'timeline' && canon(saved.ai.timeline) === tlBefore);
    } finally {
      w.confirm = realConfirm;
      try { w.eval('S.cur = null; S.dirty = false; TL.ro = null'); } catch (e) { /* gone */ }
    }
  } catch (e) {
    ok('ran to the end', false, e.stack || e.message);
  } finally {
    if (frame) frame.remove();
    for (const id of made) await post('/api/enemylib/delete', { id }).catch(() => {});
  }
  return out;
})();
