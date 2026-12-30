// The Script tab of the Enemy Maker (enemies_script.js, luaedit.js) and the Level Editor's level script: on an enemy made for the
// test in a hidden frame (deleted at the end). An empty script offers examples; one runs in the preview at once; mistakes stand at
// their lines and in a list that leads there; "preview only" where the game can't; words to pick while typing, with something
// that works between the brackets; the list of all calls; the picture of the states; the pages without code show their Lua, open
// a script when they can and name the line when not; an AI from before is shown in Lua and only changed when its text is;
// saved, loaded again. Then the level script: colours, a mistake at its line, an example, saved in the level.
//   await (await fetch('/static/tests/luascript.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
(async () => {
  const out = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail)]);
  const post = (p, b) => api(p, { method: 'POST', body: JSON.stringify(b) });
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const made = [];
  let frame = null;
  try {
    const nc = (await post('/api/enemylib/new', { base: 'DLL_FCaxe', kind: 'clone' })).enemy;
    const sc = (await post('/api/enemylib/save', { enemy: Object.assign(nc, { name: 'T Lua boar', ai: { mode: 'replace', level: 'rules', rules: { setup: [], rules: [
      { when: { what: 'player_distance', op: '<', value: 200 }, every: 0, chance: 100, do: [{ do: 'move', mode: 'toward', speed: 1.6 }] }] } } }) })).enemy;
    made.push(sc.id);
    frame = document.createElement('iframe');
    frame.style.cssText = 'position:fixed;left:-3000px;top:0;width:1300px;height:1500px';
    frame.src = '/enemies';
    document.body.appendChild(frame);
    const w = await new Promise((res, rej) => {
      const t0 = Date.now();
      const tick = () => { try { if (frame.contentWindow.LuaEdit && frame.contentWindow.eval('S.lib && AI.presets.length && !!LUA.ed')) return res(frame.contentWindow); } catch (e) { /* loading */ }
        if (Date.now() - t0 > 20000) rej(new Error('the Enemy Maker page did not load')); else setTimeout(tick, 100); };
      tick();
    });
    const d = w.document, $ = (id) => d.getElementById(id), q = (s) => d.querySelector(s), qa = (s) => [...d.querySelectorAll(s)], vis = (id) => !$(id).classList.contains('hidden');
    const ai = () => w.eval('S.cur.ai'), L = w.eval('LUA'), PS = w.eval('S');
    const until = async (f, ms = 15000) => { const t0 = Date.now(); while (!f() && Date.now() - t0 < ms) await sleep(80); return f(); };
    const tab = (l) => q(`#ai-tabs button[data-level="${l}"]`).click();
    const text = $('ai-text'), list = () => $('lua-list').textContent, st = () => $('ai-status').textContent;
    const type = (t) => { text.value = t; text.dispatchEvent(new w.Event('input', { bubbles: true })); L.ed.refresh(); };
    const at = (t, more) => { text.focus(); text.value = t; text.setSelectionRange(t.length, t.length); text.dispatchEvent(new w.Event('input', { bubbles: true })); L.ed.open(); return more; };
    const picks = () => qa('.lua-main .le-pick li code').map((x) => x.textContent);
    const asked = [], real = w.confirm;
    w.confirm = (m) => { asked.push(m); return true; };
    try {
      await w.select(sc.id);
      // ---- a page without code shows its Lua
      $('ai-as-lua').open = true;
      ok('Rules: "The same in Lua" shows what the page makes', await until(() => /me:walk_toward\("player", 96\)/.test($('ai-lua-text').value)) && $('ai-lua-text').readOnly && !vis('ai-script'), $('ai-lua-text').value);
      ok('with colours and line numbers', await until(() => qa('#ai-as-lua .le-paint .f').some((x) => x.textContent === 'walk_toward')) && qa('#ai-as-lua .le-nums span').length > 5);
      tab('lua');
      await until(() => ai().level === 'lua');
      ok('Script: the rules written out, the rules kept beside it', ai().level === 'lua' && /hod\.enemy\("t_lua_boar"\)/.test(ai().lua) && ai().rules.rules.length === 1 && text.value === ai().lua, ai());
      ok('it runs at once: OK, and the game can run it', await until(() => /^OK: 1 state/.test(st())) && await until(() => /All right.*the game can run it/.test(list())), [st(), list()]);
      ok('the preview plays it', w.eval('AI.trace && AI.trace.length > 20 && AI.trace[0][3] === "main"'), w.eval('AI.trace && AI.trace[0]'));
      const guide = new DOMParser().parseFromString(await (await fetch($('lua-guide').getAttribute('href'))).text(), 'text/html');
      const gone = [...guide.querySelectorAll('nav a, main a[href^="#"]')].filter((x) => !guide.getElementById(x.getAttribute('href').slice(1))).map((x) => x.textContent);
      ok('"Guide" leads to the guide: its steps, its pictures, every call, no link into nothing', guide.querySelectorAll('.lua button').length > 20 && [...guide.querySelectorAll('table')].some((x) => /me:walk_toward/.test(x.textContent)) && !gone.length
        && (await Promise.all([...guide.querySelectorAll('img')].map(async (i) => (await fetch('/static/' + i.getAttribute('src'))).ok))).every((x) => x), gone);
      // ---- the preview: beside the script in a wide window, below it in a narrow one; enemy and player in it from the start
      const boxes = () => [q('.ai-write').getBoundingClientRect(), $('ai-sim').getBoundingClientRect()];
      const seen = () => { const c = $('ai-sim'), dr = w.eval('AI.drawn'), r = w.eval('AI.trace[0]'), px = w.eval('AI.sim.room.player.x'), inX = (x) => x - dr.camX > 8 && x - dr.camX < c.width - 8;
        return { ok: inX(r[1]) && inX(px) && r[2] - dr.camY > 20 && r[2] - dr.camY < c.height, w: c.width, h: c.height, enemy: r[1] - dr.camX, player: px - dr.camX, y: r[2] - dr.camY }; };
      const wide = frame.style.width;
      for (const [wd, beside] of [['1920px', true], ['1536px', true], ['1000px', false], [wide, false]]) {
        frame.style.width = wd; await sleep(200); $('ai-run').click(); await sleep(200);
        const [l, r] = boxes(), s = seen();
        ok(`${wd} wide: the preview is ${beside ? 'beside' : 'below'} the script, with the enemy and the player in it`, (beside ? r.left >= l.right && Math.abs(r.top - l.top) < 40 : r.top >= l.bottom && Math.abs(r.left - l.left) < 4) && r.width >= 300 && s.ok, [l, r, s]);
      }
      frame.style.width = '1920px';
      const kept = JSON.stringify(ai());
      for (const l of ['rules', 'graph', 'timeline', 'lua']) { tab(l); await sleep(300); const [a, b] = boxes();
        ok(`${l}: beside it too, and nothing sticks out`, b.left >= a.right && q('.ai-write').scrollWidth <= q('.ai-write').clientWidth + 1, [a, b, q('.ai-write').scrollWidth, q('.ai-write').clientWidth]); }
      frame.style.width = wide;
      PS.cur.ai = JSON.parse(kept); w.aiRender();   // (the pages changed it on the way)
      await until(() => ai().level === 'lua' && /^OK/.test(st()));
      type(ai().lua.replace('< 200', '< 150'));
      tab('rules');
      ok('back to Rules: the number changed in the script is in the page', await until(() => ai().level === 'rules') && ai().rules.rules[0].when.value === 150, ai());
      tab('lua');
      await until(() => ai().level === 'lua');
      type(ai().lua.replace('  end\nend', '  end\n  me:opacity(50)   -- a ghost\nend'));
      const ghost = ai().lua;
      tab('rules');
      ok('a line Rules has no box for: named, nothing changed', await until(() => vis('ai-cant')) && /The Rules page can't show line \d+ \(`me:opacity\(50\)/.test($('ai-cant').textContent) && ai().level === 'lua' && ai().lua === ghost, $('ai-cant').textContent);
      q('#ai-cant button[data-act="back"]').click();
      await until(() => vis('ai-script') && text.selectionEnd > text.selectionStart);
      ok('"Back to the script" goes to that line', /me:opacity/.test(text.value.slice(text.selectionStart, text.selectionEnd)), text.value.slice(text.selectionStart, text.selectionEnd));

      // ---- mistakes
      type('local e = hod.enemy("x")\n\nfunction e.states.go(me)\n  me:wlak_forward(60)\n  me:play("nothing_like_it")\nend\n');
      ok('mistakes: said in the status, listed with their lines and what was meant', await until(() => /^Problem: 2 mistakes/.test(st())) && /line 4.*did you mean me:walk_forward\?/.test(list()) && /line 5.*no animation/.test(list()), [st(), list()]);
      ok('their lines are marked in the editor', qa('.lua-main .le-nums b.error').map((x) => x.textContent).join() === '4,5' && qa('.lua-main .le-mark.error').length === 2);
      ok('the preview waits', w.eval('AI.trace') === null);
      q('#lua-list li[data-line="4"]').click();
      ok('a click on a mistake goes to its line, and the help line repeats it', text.value.slice(text.selectionStart, text.selectionEnd) === '  me:wlak_forward(60)' && /Line 4/.test(q('.lua-main .le-help').textContent), q('.lua-main .le-help').textContent);
      type('local e = hod.enemy("x")\nfunction e.states.go(me)\n  me:wait(0.5)\n  local t = nil\n  t.x = 1\nend\n');
      ok('a mistake only the run finds, with its line', await until(() => /line 5.*after 0\.5\d* s it stopped: attempt to index a nil value/.test(list())), list());
      type('local e = hod.enemy("x")\nfunction e.states.go(me)\n  me:patrol(30)\n  me:say("hp " .. me:hp())\n  me:wait(1)\nend\n');
      ok('what only the preview can run: said with the line, no mistake', await until(() => /^OK/.test(st()) && /Preview only, line 4/.test(list())) && qa('.lua-main .le-nums b.game').length === 1 && w.eval('AI.trace.length > 10'), [st(), list()]);
      ok('"Preview in game" waits then, and says why', $('ai-preview-game').disabled && /line 4/.test($('ai-preview-game').title), $('ai-preview-game').title);

      // ---- words while typing
      const head = 'local e = hod.enemy("x")\ne.values = {angry = false}\nfunction e.states.walk(me)\nend\nfunction e.states.bite(me)\n  ';
      at(head + 'me:wal');
      ok('me: opens the list of calls', picks().includes('walk_toward') && picks().includes('wall_ahead') && picks()[0].startsWith('wal'), picks());
      text.dispatchEvent(new w.KeyboardEvent('keydown', { key: 'ArrowDown', bubbles: true, cancelable: true }));
      const second = q('.lua-main .le-pick li.on code').textContent;
      text.dispatchEvent(new w.KeyboardEvent('keydown', { key: 'Enter', bubbles: true, cancelable: true }));
      ok('Enter puts the picked one in, with something that works between its brackets', new RegExp(`me:${second}\\(`).test(text.value) && !/me:wal$/.test(text.value) && !vis2(), [second, text.value.slice(-40)]);
      function vis2() { return !q('.lua-main .le-pick').classList.contains('hidden'); }
      at(head + 'me:jump_hi');
      ok('nothing fits: no list', !vis2(), picks());
      at(head + 'return "');
      ok('return ": the states', picks().join() === 'walk,bite', picks());
      at(head + 'me:shoot("bo');
      ok('a shot\'s name', picks().includes('bone') && picks().every((x) => /bo/i.test(x)), picks());
      at(head + 'me:face("');
      ok('a side', picks().join() === 'player,away,left,right', picks());
      at(head + 'me.an');
      ok('its own values', picks().join() === 'angry', picks());
      at(head + '-- me:wal');
      ok('not in a comment', !vis2());
      at(head + 'me:shoot("bone", {speed = 60, ');
      ok('the help line explains the call the cursor is in', /me:shoot\(shot, \{speed, angle, x, y\}\?\)/.test(q('.lua-main .le-help').textContent) && /Fires a shot/.test(q('.lua-main .le-help').textContent), q('.lua-main .le-help').textContent);
      at('local e = hod.enemy("x")\nfunction e.states.walk(me)');
      text.dispatchEvent(new w.KeyboardEvent('keydown', { key: 'Escape', bubbles: true, cancelable: true }));
      text.dispatchEvent(new w.KeyboardEvent('keydown', { key: 'Enter', bubbles: true, cancelable: true }));
      ok('Enter behind a function: indented, its end written', /\(me\)\n  \nend$/.test(text.value) && text.selectionStart === text.value.length - 4, text.value);

      // ---- what can I write?
      $('lua-what').click();
      ok('"What can I write?": every call, explained', await until(() => qa('#lua-ref-list .lua-call').length > 60) && /Walks to the player/.test($('lua-ref-list').textContent), qa('#lua-ref-list .lua-call').length);
      $('lua-find').value = 'jump'; $('lua-find').dispatchEvent(new w.Event('input'));
      ok('searched', qa('#lua-ref-list .lua-call').length < 6 && qa('#lua-ref-list .lua-call code').some((x) => /^me:jump\(height\)/.test(x.textContent)), $('lua-ref-list').textContent);
      q('#lua-ref-list button[data-call="jump"]').click();
      ok('its + writes it under the cursor, indented', /\n  me:jump\(48\)\nend$/.test(text.value), text.value);
      $('lua-what').click();

      // ---- examples and the picture
      asked.length = 0;
      const n = [...$('lua-example').options].length;
      $('lua-example').value = '3_chaser'; $('lua-example').dispatchEvent(new w.Event('change'));
      ok('an example replaces the script, asked first; it takes the enemy\'s name', n === 7 && asked.length === 1 && /hod\.enemy\("t_lua_boar"\)/.test(ai().lua) && /states\.notice/.test(ai().lua), [n, asked]);
      ok('it runs, and the game can run it', await until(() => /^OK: 3 states/.test(st())) && await until(() => /All right/.test(list())), [st(), list()]);
      const area = L.ed.area || text;
      ok('more lines than fit: the numbers end where the text field ends', Math.abs(q('.lua-main .le-nums').getBoundingClientRect().bottom - area.getBoundingClientRect().bottom) < 2 && text.value.split('\n').length > 21,
        [q('.lua-main .le-nums').getBoundingClientRect().bottom, area.getBoundingClientRect().bottom]);
      $('lua-pic').click();
      ok('the picture of its states: 3 boxes, 3 arrows', await until(() => qa('#lua-map g[data-line]').length === 3) && qa('#lua-map .arr').length === 3 && q('#lua-map .bx.first'), $('lua-map').innerHTML.slice(0, 300));
      q('#lua-map g[data-line]').dispatchEvent(new w.MouseEvent('click', { bubbles: true }));
      ok('a box leads to its lines', /states\.patrol/.test(text.value.slice(text.selectionStart, text.selectionEnd)));
      tab('graph');
      ok('State machine can\'t show it: the line and the picture', await until(() => vis('ai-cant')) && /State machine page can't show line/.test($('ai-cant').textContent) && qa('#ai-cant g[data-line]').length === 3, $('ai-cant').textContent);
      tab('lua');
      ok('the Script tab brings it back', vis('ai-script') && !vis('ai-cant'));

      // ---- saved and loaded
      const mine = ai().lua;
      await w.save(); await w.loadLib(); await w.select(sc.id);
      const lib = (await api('/api/enemylib')).enemies.find((e) => e.id === sc.id);
      ok('saved: Lua, no error', lib.ai.level === 'lua' && lib.ai.lua === mine && !lib.ai_error && ai().lua === mine, [lib.ai_error, lib.ai.level]);
      type(mine.replace('me:say("!")', 'me:say("!" .. me:hp())'));
      await w.save(); await w.loadLib(); await w.select(sc.id);
      const lib2 = (await api('/api/enemylib')).enemies.find((e) => e.id === sc.id);
      ok('a script the game can\'t run yet is saved as a draft, with the reason', /me:hp\(\)\)/.test(lib2.ai.lua) && /can't run this line yet/.test(lib2.ai_error || ''), lib2.ai_error);

      // ---- an AI from before
      const old = '# my boar\nstate walk:\n    move patrol 1   # slowly\n    if distance(player) < 100:\n        goto bite\nstate bite:\n    attack 2\n    wait 1\n    goto walk\n';
      PS.cur.ai = { mode: 'replace', level: 'script', script: old }; PS.dirty = false; w.aiRender();
      ok('an AI from before is shown in Lua, with its comments', await until(() => /-- my boar/.test(text.value) && /me:patrol\(60\).*-- slowly/.test(text.value)), text.value);
      ok('and is unchanged', ai().level === 'script' && ai().script === old && !PS.dirty);
      ok('it runs', await until(() => /^OK: 2 states/.test(st())), st());
      // a page that can't show it, then what that page had before: the old text is kept
      PS.cur.ai = { mode: 'replace', level: 'script', script: old, rules: JSON.parse(JSON.stringify(sc.ai.rules)) }; w.aiRender();
      await until(() => /patrol/.test(text.value));
      tab('rules');
      await until(() => vis('ai-cant'));
      q('#ai-cant button[data-act="old"]').click();
      ok('"Show the rules you had instead": the hand-written old script is kept', ai().level === 'rules' && ai().rules.rules.length === 1 && ai().converted_from === old, ai());
      PS.cur.ai = { mode: 'replace', level: 'script', script: old }; w.aiRender();
      await until(() => /patrol/.test(text.value));
      type(text.value.replace('60', '90'));
      ok('its text changed: Lua from now on, the old text kept', ai().level === 'lua' && /patrol\(90\)/.test(ai().lua) && ai().converted_from === old && !('script' in ai()), ai());
      PS.cur.ai = { mode: 'replace', level: 'script', script: 'state a:\n    jmp 5\n' }; w.aiRender();
      ok('an old draft with a mistake: shown as it is, said why', await until(() => vis('lua-banner') && /old language, and it has a mistake/.test($('lua-banner').textContent)) && text.value === 'state a:\n    jmp 5\n', $('lua-banner').textContent);
      $('lua-anew').click();
      ok('"start anew in Lua": a first state, the old text as a comment', await until(() => ai().level === 'lua') && /--   \s*jmp 5/.test(ai().lua) && /enemy\.states\.start/.test(ai().lua) && await until(() => /^OK: 1 state/.test(st())), [ai().lua, st()]);
      PS.cur.ai = { mode: 'replace', level: 'lua', lua: '' }; w.aiRender();
      ok('an empty script: what a state is, and to pick an example', await until(() => /^Nothing here yet/.test(st())) && vis('lua-empty') && $('lua-list').textContent === '', st());
    } finally {
      w.confirm = real;
      try { w.eval('S.cur = null; S.dirty = false'); } catch (e) { /* gone */ }
    }

    // ---- the level script
    if (typeof S !== 'undefined' && S.project) {
      const had = S.project.level_script, t = document.getElementById('l-script-text'), box = document.getElementById('l-script-list');
      const wait = async (f, ms = 8000) => { const t0 = Date.now(); while (!f() && Date.now() - t0 < ms) await sleep(80); return f(); };
      try {
        S.project.level_script = 'hod.on("room_changed", function(p, room)\n  hod.hael(p, 5)\nend)\n';
        document.getElementById('l-script-edit').click();
        ok('level script: opens in the editor, its lines numbered', t.closest('.le') && await wait(() => document.querySelectorAll('#dlg-script .le-nums b, #dlg-script .le-nums span').length === 4));
        ok('level script: a name spelt wrong, at its line', await wait(() => /line 2.*did you mean hod\.heal\?/.test(box.textContent)), box.textContent);
        ok('level script: known calls have their colour', await wait(() => [...document.querySelectorAll('#dlg-script .le-paint .f')].some((x) => x.textContent === 'on')));
        const sel = document.getElementById('l-script-example'), realC = window.confirm;
        window.confirm = () => true;
        sel.value = '2_boss_ends_stage'; sel.dispatchEvent(new Event('change'));
        window.confirm = realC;
        ok('level script: an example, nothing wrong with it', /boss_defeated/.test(t.value) && await wait(() => /All right/.test(box.textContent)), box.textContent);
        document.getElementById('l-script-apply').click();
        ok('level script: Apply keeps it in the level', /boss_defeated/.test(S.project.level_script || '') && !document.getElementById('dlg-script').open);
      } finally { if (had === undefined) delete S.project.level_script; else S.project.level_script = had; fillLevelScript(); }
    }
  } catch (e) {
    ok('ran to the end', false, e.stack || e.message);
  } finally {
    if (frame) frame.remove();
    for (const id of made) await post('/api/enemylib/delete', { id }).catch(() => {});
  }
  return out;
})();
