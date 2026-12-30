// Enemies made from scratch: the controls for what only a script or the file could say before (enemies_abilities.js): the death
// animation, the kinds its body and attack box hurt by, what else a projectile does, how much one enemy may make, whether it
// hangs in the air, enemies it lets go, parts, and the ready states for its script. Each control is set as a person sets it;
// saved, loaded again, saved unchanged (the same bytes), checked, run in the preview, put into a level. In a hidden frame; what it
// makes is deleted at the end; its pictures go to projects/assets as zz_ownab_*.
//   await (await fetch('/static/tests/ownabilities.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
(async () => {
  const out = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail)]);
  const post = (p, b) => api(p, { method: 'POST', body: JSON.stringify(b) });
  const made = [];
  let frame = null;
  const pic = (color, w, h) => { const c = document.createElement('canvas'); c.width = w; c.height = h; const x = c.getContext('2d'); x.fillStyle = color; x.fillRect(2, 2, w - 4, h - 4); return c; };
  const asFile = (c, name) => new Promise((res) => c.toBlob((b) => res(new File([b], name, { type: 'image/png' })), 'image/png'));
  try {
    // others for the list: an ordinary one, a boss, and an object
    const other = async (name, more) => { const e = (await post('/api/enemylib/new', { base: 'own', kind: 'own' })).enemy; Object.assign(e.own, more); const s = (await post('/api/enemylib/save', { enemy: Object.assign(e, { name }) })).enemy; made.push(s.id); return s; };
    const owl = await other('ZZ Owl', {}), boss = await other('ZZ Boss', { boss: true });
    frame = document.createElement('iframe');
    frame.style.cssText = 'position:fixed;left:-3000px;top:0;width:1500px;height:1200px';
    frame.src = '/enemies';
    document.body.appendChild(frame);
    const w = await new Promise((res, rej) => {
      const t0 = Date.now();
      const tick = () => { try { if (frame.contentWindow.abRender && frame.contentWindow.eval('S.lib && !!LUA.ed && AI.presets.length')) return res(frame.contentWindow); } catch (e) { /* loading */ }
        if (Date.now() - t0 > 20000) rej(new Error('the Enemy Maker page did not load')); else setTimeout(tick, 100); };
      tick();
    });
    const d = w.document, $ = (id) => d.getElementById(id), PS = w.eval('S'), O = w.eval('OWN');
    const until = async (fn, ms = 15000) => { const t0 = Date.now(); while (Date.now() - t0 < ms) { try { if (fn()) return true; } catch (e) { /* not yet */ } await new Promise((r) => setTimeout(r, 80)); } return false; };
    w.confirm = () => true;
    const fire = (el, ev) => el.dispatchEvent(new w.Event(ev, { bubbles: true }));
    const set = (el, v) => { if (el.type === 'checkbox') el.checked = v; else el.value = String(v); fire(el, 'change'); };
    const own = () => PS.cur.own, said = (id) => $(id).textContent, tab = (t) => $('own-tabs').querySelector(`[data-tab="${t}"]`).click();
    $('em-kind').value = 'own'; fire($('em-kind'), 'change');
    $('em-new').click();
    ok('a new enemy from scratch', await until(() => PS.cur && PS.cur.kind === 'own' && !made.includes(PS.cur.id)));
    made.push(PS.cur.id);
    const id = PS.cur.id;
    ok('its tabs are drawn', await until(() => !$('em-own').classList.contains('hidden'), 60000));   // (the first /api/index takes a while)
    const files = [];
    for (const [i, c] of ['#c03030', '#30a030', '#3030c0', '#c0c030', '#808080', '#a040a0'].entries()) files.push(await asFile(pic(c, 24, 32), `zz_ownab_f${i}.png`));
    await w.ownAddFiles(files);
    ok('six frames, packed', await until(() => own().frames.length === 6 && O.pack && O.pack.frames.length === 6));
    w.edit((x) => {
      x.own.frames.forEach((f) => { f.pivot = [12, 30]; f.boxes = [[4, 2, 20, 30]]; });
      x.own.anims = ['idle', 'orb', 'sword', 'sword2', 'fall', 'spare'].map((name, i) => ({ name, keys: [[i, 8]], loop: true }));
      x.own.move = { think: 'ai', gravity: true, box: 'auto', half: 8 };
      x.ai = { mode: 'replace', level: 'rules', rules: { setup: [], rules: [] } };
    });
    const plain = JSON.stringify(PS.cur);
    for (const t of ['art', 'frames', 'anims', 'behaviour', 'shots', 'more']) tab(t);
    ok('looking through all the tabs writes nothing', JSON.stringify(PS.cur) === plain);

    // ---- death
    tab('anims');
    const deaths = () => [...$('oa-death').options].map((o) => [o.value, o.disabled]);
    ok('its death: nothing, or any animation but the first', deaths().length === 7 && deaths()[1][1] && !deaths()[2][1] && $('oa-death').value === '', deaths());
    set($('oa-death'), 4);
    ok('picked: written, plays once, shown in the preview', own().death_anim === 4 && own().anims[4].loop === false && O.anim === 4 && $('oa-loop').disabled && /its death/.test($('oa-list').textContent), own().death_anim);
    set($('oa-death'), '');
    ok('nothing: the key is gone', !('death_anim' in own()));
    set($('oa-death'), 4);

    // ---- kinds
    tab('frames');
    const kind = (k, n) => $('of-' + k).querySelector(`[data-el="${n}"]`);
    set(kind('touch_element', 'poison'), true); set(kind('touch_element', 'fire'), true); set(kind('attack_element', 'ice'), true);
    ok('its body: fire and poison, in the game\'s order; its attack box: ice', JSON.stringify([own().touch_element, own().attack_element]) === '[["fire","poison"],["ice"]]', [own().touch_element, own().attack_element]);
    set(kind('attack_element', 'ice'), false);
    ok('none: the key is gone', !('attack_element' in own()));
    set(kind('attack_element', 'dark'), true);

    // ---- shots
    tab('shots');
    $('os-add').click(); $('os-add').click(); $('os-add').click();
    const more = (i) => $('os-list').querySelector(`button[data-more="${i}"]`), m = (k) => $('os-more').querySelector(`[data-m="${k}"]`), row = (i, k) => $('os-list').querySelector(`[data-i="${i}"][data-k="${k}"]`);
    [0, 1, 2].forEach((i) => set(row(i, 'anim'), 1));
    set(row(0, 'name'), 'orb'); set(row(1, 'name'), 'flame'); set(row(2, 'name'), 'spark');
    ok('More is closed at first', $('os-more').classList.contains('hidden') && !!more(0));
    const before = JSON.stringify(own().shots[0]);
    more(0).click();
    ok('opened: its fields, nothing written', !$('os-more').classList.contains('hidden') && JSON.stringify(own().shots[0]) === before && /"orb"/.test(said('os-more')));
    set(m('chase'), true);
    ok('it comes after the player, with numbers that work', JSON.stringify(own().shots[0].chase) === '{"after":0.5,"speed":120,"turn":180}' && row(0, 'gravity') ? row(0, 'gravity').disabled : true, own().shots[0]);
    for (const [k, v] of [['after', 1], ['speed', 150], ['faster', 300], ['turn', 90], ['turn_for', 2], ['aside', 45]]) set(m('chase.' + k), v);
    ok('its chase, each number', JSON.stringify(own().shots[0].chase) === '{"after":1,"speed":150,"turn":90,"faster":300,"turn_for":2,"aside":45}', own().shots[0].chase);
    set(m('chase.speed'), 9999);
    ok('too fast: the most it can be, and said', own().shots[0].chase.speed === 600 && /from 1 to 600/.test(said('status')), said('status'));
    set(m('chase.speed'), 150); set(m('chase.aside'), 0);
    ok('a number as usual isn\'t written', !('aside' in own().shots[0].chase));
    set(m('ends_with_enemy'), true); set(m('struck'), 'pass');
    more(1).click();
    for (const [k, v] of [['slower', 40], ['harmless', 0.4], ['keeps', 30]]) set(m(k), v);
    set($('os-more').querySelector('[data-kinds] [data-el="slash"]'), false); set($('os-more').querySelector('[data-kinds] [data-el="fire"]'), true);
    ok('the flame: slows, harmless first, brakes to 0.3, burns', own().shots[1].slower === 40 && own().shots[1].harmless === 0.4 && own().shots[1].keeps_ahead === 0.3 && JSON.stringify(own().shots[1].element) === '["fire"]', own().shots[1]);
    ok('the orb is as it was', own().shots[0].ends_with_enemy === true && own().shots[0].struck === 'pass' && !('slower' in own().shots[0]));
    ok('its button counts them', /\(4\)/.test(more(1).textContent), more(1).textContent);
    set(m('harmless'), 5);
    ok('harmless for longer than it lasts: said', /never hurts/.test(said('os-more-msgs')), said('os-more-msgs'));
    set(m('harmless'), 0);
    ok('0: the key is gone', !('harmless' in own().shots[1]));
    more(2).click();
    set($('os-more').querySelector('[data-kinds] [data-el="slash"]'), false);
    ok('no kind at all is written as none', JSON.stringify(own().shots[2].element) === '[]');
    set($('os-more').querySelector('[data-kinds] [data-el="slash"]'), true);
    ok('slash alone is the usual: the key is gone', !('element' in own().shots[2]));
    if (row(2, 'gravity')) { set(row(2, 'gravity'), 100); ok('one that falls can\'t chase', m('chase').disabled); set(row(2, 'gravity'), 0); }
    more(1).click();
    $('os-list').querySelector('button[data-del="0"]').click();
    ok('one removed: the open one stays the same', own().shots.length === 2 && /"flame"/.test(said('os-more')), said('os-more').slice(0, 60));
    $('os-add').click(); set(row(2, 'name'), 'hunter'); set(row(2, 'anim'), 1); more(2).click(); set(m('chase'), true);

    // ---- how many
    const lim = (k) => $('os-limits').querySelector(`[data-k="${k}"]`);
    set(lim('shots_a_frame'), 12); set(lim('shots_a_second'), 60); set(lim('effects_a_second'), 20);
    ok('how many at most', JSON.stringify(own().limits) === '{"shots_a_frame":12,"shots_a_second":60,"effects_a_second":20}', own().limits);
    set(lim('effects_a_second'), '');
    ok('empty: as usual', !('effects_a_second' in own().limits));

    // ---- enemies it lets go
    tab('more');
    $('ab-let-add').click(); $('ab-let-add').click();
    const let_ = (i, k) => $('ab-lets').querySelector(`[data-i="${i}"][data-k="${k}"]`), values = [...let_(0, 'enemy').options].map((o) => o.value);
    ok('two, each with a name of its own', own().lets_go.length === 2 && own().lets_go[0].name !== own().lets_go[1].name, own().lets_go);
    ok('the list: its own enemies and the game\'s, no boss, not itself', values.includes(owl.uuid) && !values.includes(boss.uuid) && !values.includes(PS.cur.uuid) && values.includes('game:enemy/fleaman') && values.includes('game:enemy/r-raven') &&
      !['death', 'dracula', 'menace', 'legion', 'beelzebub', 'bone-pillar', 'r-the-count'].some((n) => values.includes('game:enemy/' + n)), values.length);
    set(let_(0, 'enemy'), owl.uuid);
    ok('an unnamed one takes the enemy\'s name', own().lets_go[0].enemy === owl.uuid && own().lets_go[0].name === 'zz_owl', own().lets_go[0]);
    set(let_(0, 'name'), 'owl'); set(let_(0, 'at0'), 12); set(let_(0, 'at1'), -40); set(let_(0, 'at_once'), 2); set(let_(0, 'ends'), true);
    ok('its fields', JSON.stringify(own().lets_go[0]) === JSON.stringify({ name: 'owl', enemy: owl.uuid, at: [12, -40], at_once: 2, ends_with_parent: true }), own().lets_go[0]);
    set(let_(1, 'enemy'), 'game:enemy/fleaman');
    ok('one of the game\'s', own().lets_go[1].enemy === 'game:enemy/fleaman' && own().lets_go[1].name === 'fleaman', own().lets_go[1]);
    const keep = own().lets_go[1].enemy;
    w.edit((x) => { x.own.lets_go[1].enemy = '0a1b2c3d-1111-4222-8333-444455556666'; }); w.abRender();
    ok('one that is nowhere: said, and still there', /neither in your library nor in the game/.test(said('ab-lets-msgs')) && let_(1, 'enemy').value === '0a1b2c3d-1111-4222-8333-444455556666', said('ab-lets-msgs'));
    w.edit((x) => { x.own.lets_go[1].enemy = keep; }); w.abRender();

    // ---- parts
    $('ab-part-add').click();
    const part = (i, k) => $('ab-parts').querySelector(`[data-i="${i}"][data-k="${k}"]`);
    ok('a part, drawn with the last animation, its picture shown', own().parts.length === 1 && own().parts[0].anim === 5 && !!$('ab-parts').querySelector('.ab-pic img'), own().parts);
    ok('its death can\'t be picked for one', [...part(0, 'anim').options].find((o) => o.value === '4').disabled);
    set(part(0, 'name'), 'Sword'); set(part(0, 'count'), 4); set(part(0, 'anim'), 2); set(part(0, 'turned'), 2); set(part(0, 'hp'), 12.5); set(part(0, 'hittable'), false);
    ok('its fields', JSON.stringify(own().parts[0]) === JSON.stringify({ name: 'sword', count: 4, anim: 2, hp: 12.5, turned: 2, hittable: false }), own().parts[0]);
    set(part(0, 'hittable'), true); set(part(0, 'hurts'), false);
    ok('ticked again: the key is gone', !('hittable' in own().parts[0]) && own().parts[0].hurts === false);
    set(part(0, 'hurts'), true);
    $('ab-parts').querySelector('[data-box="0"]').click();
    ok('Box… leads to its picture', O.tab === 'frames' && O.frame === 2);
    // its animations move: the part follows, its turned pictures stay in a row
    tab('anims'); O.anim = 1; w.oaRender(); $('oa-down').click();
    ok('an animation can\'t move into its turned pictures', own().anims[1].name === 'orb' && /Not moved/.test(said('status')), said('status'));
    w.oaRender(); O.anim = 5; w.oaRender(); $('oa-del').click();
    ok('one behind them deleted: nothing else changes', own().parts[0].anim === 2 && own().parts[0].turned === 2 && own().death_anim === 4);
    const was = JSON.stringify(own());
    O.anim = 3; w.oaRender(); $('oa-del').click();
    ok('one of the two deleted: one is left, its death follows', own().parts[0].anim === 2 && !('turned' in own().parts[0]) && own().death_anim === 3, [own().parts[0], own().death_anim]);
    w.edit((x) => { x.own = JSON.parse(was); });

    { const o = { parts: [{ anim: 1, turned: 3 }] }; w.eval('abPartsFollow')(o, [0, 1, -1, 2]);
      ok('one of three turned pictures gone: no false circle of two', o.parts[0].anim === 1 && !('turned' in o.parts[0]), o);
      const o2 = { parts: [{ anim: 1, turned: 3 }] }; w.eval('abPartsFollow')(o2, [0, 2, 1, 3]);
      ok('two of them change places: still three', o2.parts[0].anim === 1 && o2.parts[0].turned === 3, o2); }

    // what it was before it was its death comes back
    { const was3 = JSON.stringify(own()), loops = (i) => own().anims[i].loop; tab('anims');
      w.edit((x) => { x.own.anims[1].loop = true; x.own.anims[2].loop = true; delete x.own.parts; delete x.own.shots; delete x.own.death_anim; }); w.oaRender();
      set($('oa-death'), '1'); set($('oa-death'), '2');
      ok('another death: the first one loops again', loops(1) === true && loops(2) === false && /Animation 1 loops again/.test(said('status')), said('status'));
      set($('oa-death'), ''); ok('no death: that one too', loops(2) === true && !('death_anim' in own()));
      w.edit((x) => { x.own.anims[1].loop = false; }); set($('oa-death'), '1'); set($('oa-death'), '');
      ok('one that never looped stays so', loops(1) === false);
      w.edit((x) => { x.own.anims[1].loop = true; }); set($('oa-death'), '1'); O.anim = 0; w.oaRender(); $('oa-del').click();
      ok('its death becomes how it stands: it loops', loops(0) === true && !('death_anim' in own()));
      w.edit((x) => { x.own = JSON.parse(was3); }); }
    // the field one is in stays, in both tables
    { tab('more'); const doc = $('ab-parts').ownerDocument;
      for (const [box, k, v] of [['ab-parts', 'hp', own().parts[0].hp + 1], ['ab-parts', 'anim', own().parts[0].anim], ['ab-lets', 'at0', 20]]) {
        const f = $(box).querySelector(`[data-k="${k}"]`), next = $(box).querySelector('[data-del]'); f.focus(); set(f, v);
        ok(`${box} ${k}: the focus stays, and the field after it is the same one`, doc.activeElement === f && f.isConnected && next.isConnected && String(f.value) === String(v), [doc.activeElement && doc.activeElement.outerHTML.slice(0, 120), f.value]);
      }
      const was4 = JSON.stringify(own()); w.edit((x) => { x.own.anims = []; delete x.own.death_anim; }); w.abRender();
      ok('a part and no animation: said what is missing', /has no animation\. Add one in the Animations tab/.test(said('ab-parts-msgs')) && !/not so many/.test(said('ab-parts-msgs')), said('ab-parts-msgs'));
      w.edit((x) => { x.own = JSON.parse(was4); }); w.abRender(); }

    // ---- ready states for its script, one after the other
    const good = async (what) => ok(what, await until(() => /^OK/.test(said('ai-status')) && w.eval('AI.trace && AI.trace.length > 5')), [said('ai-status'), said('lua-list')]);
    tab('shots'); more(2).click(); if ($('os-more').classList.contains('hidden')) more(2).click();
    $('os-more').querySelector('[data-ex="wait"]').click();
    ok('waiting: a script is written, and the tab opens', await until(() => PS.cur.ai.level === 'lua' && /me:shoot_later\("hunter", 1/.test(PS.cur.ai.lua) && O.tab === 'behaviour'), PS.cur.ai);
    await good('it runs');
    tab('more'); $('ab-lets').querySelector('[data-ex="0"]').click();
    ok('letting go: added behind it, and it goes back to the first state', await until(() => /me:let_go\("owl"\)/.test(PS.cur.ai.lua) && (PS.cur.ai.lua.match(/return "wait_shot"/g) || []).length === 2), PS.cur.ai.lua);
    await good('it runs too');
    for (const k of ['circle', 'front']) { tab('more'); set($('ab-parts').querySelector('[data-ex="0"]'), k); await until(() => O.tab === 'behaviour'); }
    ok('both of a part', /me:part_move\("sword", i, x, y, turn\)/.test(PS.cur.ai.lua) && /side \* /.test(PS.cur.ai.lua), PS.cur.ai.lua);
    await good('all four states: no mistake');
    ok('it stands on the floor', await until(() => /starts on the floor/.test(said('ob-hangs-note'))), said('ob-hangs-note'));
    $('ob-hangs').click();
    ok('and hangs in the air after one press', await until(() => /hangs in the air/.test(said('ob-hangs-note')) && $('ob-hangs').disabled) && /on_enter = function\(me\)\n    me:gravity\(false\)/.test(PS.cur.ai.lua), PS.cur.ai.lua.slice(0, 400));
    await good('it still runs');
    // every state on its own (as the first one): the preview's run has no mistake in it
    const lua = PS.cur.ai.lua, names = [...lua.matchAll(/enemy\.states\.(\w+) =/g)].map((x) => x[1]);
    for (const n of names) {
      const r = await post('/api/enemylib/ai_script', w.luaReq(Object.assign({ lua: lua.replace(/enemy\.first = "\w+"/, `enemy.first = "${n}"`), seconds: 8 }, w.simWorld())));
      ok(`the state ${n} runs`, !r.problems.some((p) => p.level === 'error') && r.stopped == null && r.trace.length > 10, [r.problems, r.stopped, r.log, r.no_preview]);
    }
    // a script that ends with return, one with a table of states, and one that isn't an enemy's
    const st = (l) => w.eval('abWithState')(l, 'x', 'note', (go) => '  -- ' + go);
    ok('before the last return', /x = \{\n  -- return "a"\n\}\n\nreturn e\n$/.test(st('local e = hod.enemy("q")\ne.states.a = function(me) end\nreturn e\n').lua), st('local e = hod.enemy("q")\ne.states.a = function(me) end\nreturn e\n').lua);
    // every shape of script stays one the game loads: checked and run, not only looked at
    const runs = async (l) => { const q = await post('/api/enemylib/ai_script', w.luaReq(Object.assign({ lua: l, seconds: 3 }, w.simWorld()))); return { good: !q.problems.some((p) => p.level === 'error') && q.stopped == null && q.trace.length > 5, q: [q.problems, q.stopped, q.no_preview] }; };
    const H = 'local e = hod.enemy("q")\n', W = 'function(me) me:wait(1) end';
    for (const [n, l] of [['one state', `${H}e.states.a = ${W}\n`], ['one state and return', `${H}e.states.a = ${W}\nreturn e\n`], ['an indented return', `${H}e.states.a = ${W}\n  return e\n`],
      ['a comment behind the return', `${H}e.states.a = ${W}\nreturn e  -- the end; done\n`],
      ['a block comment at the end', `${H}e.states.a = ${W}\n--[[\nreturn to this later\n]]\n`], ['a table of states', `${H}e.states = { a = ${W} }\n`], ['a name in brackets', `${H}e.states["a"] = ${W}\n`], ['the word end in what it returns', `${H}e.states.a = ${W}\nreturn e, "the end; done"\n`], ['no state yet', H], ['an empty list of states', `${H}e.states = {}\n`],
      ['a long comment at the end', `${H}e.states.a = ${W}\n--[==[\nreturn to this ]] later\n]==]\n`], ['a comment that ends before the return', `${H}e.states.a = ${W}\n--[[ the end\n]] return e\n`], ['a long comment behind the return', `${H}e.states.a = ${W}\nreturn e\n--[=[ x\n]=]\n`], ['two states', `${H}e.first = "b"\ne.states.a = ${W}\ne.states.b = ${W}\n`]]) {
      const g = st(l), out2 = w.eval('abWithState')(l, 'x', 'note', (go) => `  each_frame = function(me)\n    if me:time_in_state() > 1 then ${go} end\n  end,`).lua, q = await runs(out2);
      ok(`a state added to a script with ${n}: it runs`, !g.why && q.good, [out2, q.q]);
    }
    ok('states under another name: said', /in a way this button/.test(st(`${H}local s = e.states\ns.a = ${W}\n`).why || ''));
    ok('a first state it can\'t read: said', /in a way this button/.test(st(`${H}local n = "a"\ne.first = n\ne.states.a = ${W}\n`).why || ''));
    const air = w.eval('abHangText');
    for (const [n, l] of [['code behind the function', `${H}e.states.a = function(me) me:sound("bark")\n  me:wait(1)\nend\n`], ['the same in on_enter', `${H}e.states.a = {\n  on_enter = function(me) me:sound("bark") end,\n}\n`]]) {
      const t2 = air(l); ok(`in the air, ${n}: none of it is lost`, /\n\s*me:sound\("bark"\)/.test(t2) && (await post('/api/enemylib/script_hangs', { own: own(), lua: t2 })).hangs === true, t2);
    }
    // an AI made on another page: what the note says is asked too
    { const was2 = JSON.stringify(PS.cur.ai);
      w.edit((x) => { x.ai = { mode: 'replace', level: 'script', script: 'state a:\n  wait 1' }; }); w.aiRender(); w.obRender();
      ok('an AI that isn\'t Lua: it starts on the floor', await until(() => /starts on the floor/.test(said('ob-hangs-note')) && !$('ob-hangs').disabled), said('ob-hangs-note'));
      w.edit((x) => { x.ai = { mode: 'replace', level: 'script', script: 'state a:\n  gravity off\n  wait 1' }; }); w.aiRender();
      ok('an AI that isn\'t Lua and turns gravity off: it hangs', await until(() => /hangs in the air/.test(said('ob-hangs-note')) && $('ob-hangs').disabled), said('ob-hangs-note'));
      const shots2 = JSON.stringify(own().shots), old = { level: 'script', script: 'state a:\n  shoot "fireball"\n  wait 1' }, asks = () => { w.TMP_AI = old; return w.eval('luaOf(TMP_AI)'); };
      const q1 = await asks(); w.edit((x) => { x.own.shots[0].name = 'fireball'; }); const q2 = await asks();
      ok('an old AI is asked about again when a projectile gets its name', !q1.lua && !!q2.lua, [q1, q2]);
      w.edit((x) => { x.own.shots = JSON.parse(shots2); });
      w.edit((x) => { x.ai = JSON.parse(was2); }); w.aiRender(); w.obRender(); }
    ok('no line to add to: said', /no line like/.test(st('foo()').why || ''));

    // ---- a game without them
    const has = PS.lib.abilities; PS.lib.abilities = Object.fromEntries(Object.keys(has).map((k) => [k, false]));
    for (const [t, i] of [['anims', 'oa-death-old'], ['frames', 'of-kinds-old'], ['shots', 'os-old'], ['more', 'ab-lets-old'], ['more', 'ab-parts-old']]) { tab(t); ok(`${i}: says it needs a newer OpenHoD`, /newer OpenHoD/.test(said(i)) && !$(i).classList.contains('hidden')); }
    PS.lib.abilities = Object.fromEntries(Object.keys(has).map((k) => [k, true]));
    for (const [t, i] of [['anims', 'oa-death-old'], ['shots', 'os-old'], ['more', 'ab-parts-old']]) { tab(t); ok(`${i}: nothing said for one that knows them`, $(i).classList.contains('hidden')); }
    PS.lib.abilities = has;

    // ---- saved, loaded, saved unchanged
    $('em-save').click();
    ok('saved', await until(() => !PS.dirty), said('status'));
    const file = async () => (await api('/api/enemylib')).enemies.find((e) => e.id === id), one = await file();
    ok('all of it is in the file', one.own.death_anim === 4 && one.own.shots.length === 3 && one.own.shots[2].chase.speed === 120 && one.own.parts[0].turned === 2 && one.own.lets_go[0].ends_with_parent === true && one.own.limits.shots_a_frame === 12 &&
      one.own.touch_element.join() === 'fire,poison' && one.own.attack_element.join() === 'dark', one.own);
    await w.select(owl.id); await w.select(id);
    ok('opened again: the controls show it', (tab('anims'), $('oa-death').value === '4') && (tab('frames'), kind('touch_element', 'poison').checked) && (tab('more'), part(0, 'turned').value === '2' && let_(0, 'enemy').value === owl.uuid) &&
      (tab('shots'), more(0).click(), m('keeps').value === '30'));
    for (const t of ['art', 'frames', 'anims', 'behaviour', 'shots', 'more']) tab(t);
    ok('and nothing is changed by that', !PS.dirty);
    await post('/api/enemylib/save', { enemy: JSON.parse(JSON.stringify(PS.cur)) });
    const two = await file();
    ok('saved unchanged: the same description', JSON.stringify(two.own) === JSON.stringify(one.own) && JSON.stringify(two.ai) === JSON.stringify(one.ai));
    ok('its list has no mistake left', !/warn/.test($('ab-parts-msgs').innerHTML + $('ab-lets-msgs').innerHTML + $('oa-death-msgs').innerHTML), [said('ab-parts-msgs'), said('ab-lets-msgs'), said('oa-death-msgs')]);
    // an object has none of it
    ok('for an object they are away', w.eval('THING_HIDDEN').includes('more'));
  } catch (e) {
    ok('no exception', false, e.stack || String(e));
  } finally {
    if (frame) frame.remove();
    for (const id of made) await post('/api/enemylib/delete', { id }).catch(() => {});
  }
  ok('cleaned up', !(await api('/api/enemylib')).enemies.some((e) => made.includes(e.id)));
  return out;
})();
