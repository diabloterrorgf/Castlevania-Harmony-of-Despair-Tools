'use strict';
// The Enemy Maker's AI editor (after enemies.js; server side: hodlib/enemyai.py through /api/enemylib/ai).
// Three ways to write a cloned enemy's behaviour, all saved on the enemy as ai = {mode, level, rules | graph | script}:
//   rules  - "When <condition> -> <actions>" (every N s, N % chance), checked top to bottom every frame
//   graph  - a state machine: states with entry actions, actions each frame, timed actions and arrows to other states
//   script - HoD Script (the rules and the state machine are turned into it; "Edit as script" switches to it)
//   timeline - lanes of blocks on a time scale, in phases (enemies_timeline.js; hodlib/enemytimeline.py)
const AI = { presets: [], ref: null, wait: 0, trace: null, raf: 0, t0: 0, tok: 0 };

const CONDS = [
  ['always', 'always'], ['player_distance', 'distance to the nearest player'], ['home_distance', 'distance from its start'],
  ['player_dx', 'player is to the right by'], ['player_dy', 'player is below by'], ['hp_percent', 'its HP (%)'],
  ['time_in_state', 'seconds in this state'], ['on_ground', 'on the ground (1/0)'], ['wall_ahead', 'wall ahead (1/0)'],
  ['ledge_ahead', 'ledge ahead (1/0)'], ['anim_done', 'animation ended (1/0)'], ['facing_player', 'faces a player (1/0)'],
  ['players', 'players alive'],
];
const ACTS = [
  ['move', 'move'], ['face', 'face'], ['turn', 'turn around'], ['jump', 'jump (height px)'], ['gravity', 'gravity'],
  ['walls', 'walls'], ['leash', 'stay within (px of its start)'], ['attack', 'attack (animation)'], ['anim', 'play animation'],
  ['shoot', 'shoot'], ['wait', 'wait (s)'],
];   // (no spawn: enemies can't call enemies in the game; minions are shots, e.g. "fly swarm")
const MOVES_UI = [['stop', 'stop'], ['toward', 'walk toward player'], ['away', 'walk away from player'], ['forward', 'walk forward'],
  ['patrol', 'patrol (turns at walls)'], ['home', 'go back to its start'], ['fly', 'fly toward player'], ['hover', 'hover in place'],
  ['path', 'follow its patrol path (speed 0: its own)']];   // (the Level Editor's Paths layer; base-game copies only)
const OPS_UI = ['<', '<=', '>', '>=', '==', '!='];

const cur = () => S.cur;
function aiOf() { const e = cur(); if (!e.ai) e.ai = { mode: 'original' }; return e.ai; }
// (an AI of its own: a clone runs it in its module, an enemy made from a base-game class in the HoD proxy)
const isClone = () => cur() && (cur().kind === 'clone' || cur().kind === 'basegame');
// (made from scratch with "My AI": its AI is compiled into its own module (hodlib/scratch/aicomp.py: "only my AI", no
// projectiles); the editor sits in its Behaviour tab, enemies_own.js)
const isOwnAi = () => !!(cur() && cur().kind === 'own' && ((cur().own || {}).move || {}).think === 'ai');
const aiOn = () => (isClone() && !(bgInfo() || {}).data_only) || isOwnAi();   // (base-game bosses: data only)
// The preview's key for the enemy's pictures: its base and colours, or (made from scratch) its own section.
const simKey = (e) => (e.kind === 'own' ? 'own|' + JSON.stringify(e.own) : e.base + '|' + JSON.stringify(e.art || {}));
const bgInfo = () => (cur() && cur().kind === 'basegame' && (S.lib.basegame || []).find((b) => b.name === cur().base)) || null;

// ---------------------------------------------------------------- rendering
function aiRender() {
  const e = cur();
  if (!e) return;
  $('ai-sec').classList.toggle('hidden', !aiOn());
  if (!aiOn()) return;
  const ai = aiOf();
  // ("only my AI" on a base-game class: only where its animations and attack box are known; ENEMY_DLLS.md 7.5)
  const bg = bgInfo(), noReplace = !!bg && !bg.replace;
  const rep = $('ai-mode').querySelector('option[value="replace"]');
  rep.disabled = noReplace;
  rep.textContent = noReplace ? 'Only my AI (not for this base-game enemy yet)' : 'Only my AI';
  // (made from scratch: "only my AI" is its one mode; the others greyed out, with aicomp's own words)
  const scratch = e.kind === 'own', ref = AI.ownRefusals || {};
  const orig = $('ai-mode').querySelector('option[value="original"]'), ext = $('ai-mode').querySelector('option[value="extend"]');
  orig.disabled = scratch; ext.disabled = scratch;
  orig.textContent = scratch ? 'Its base\'s own AI (it has no base)' : 'Its base\'s own AI';
  ext.textContent = scratch ? 'Its base\'s AI plus mine (no base AI to run beside)' : 'Its base\'s AI plus mine';
  ext.title = scratch ? ref.extend || '' : '';
  orig.title = scratch ? 'An enemy made from scratch has no base enemy: pick Stand still or Patrol above for its built-in behaviour' : '';
  $('ai-mode').value = ai.mode || 'original';
  const own = ai.mode && ai.mode !== 'original';
  $('ai-tabs').classList.toggle('hidden', !own);
  $('ai-preset').classList.toggle('hidden', !own);
  $('ai-to-script').classList.toggle('hidden', !own || ai.level === 'script');
  for (const b of $('ai-tabs').querySelectorAll('button')) b.classList.toggle('on', b.dataset.level === ai.level);
  $('ai-note').textContent = !own ? `It moves and attacks exactly like ${baseName(e.base)}. Pick "plus mine" to add actions to that, or "only mine" to write its AI yourself.`
    : ai.mode === 'extend' ? `${baseName(e.base)}'s own AI runs, and yours runs beside it each frame: good for extra attacks (shoot) on a timer. Movement settings of yours win over its own.`
      : `Only your AI runs: ${baseName(e.base)}'s code still draws it, takes hits and dies, but you decide where it goes and what it does.`;
  if (scratch) {
    $('ai-note').textContent = ai.mode === 'replace' ? 'Your AI is compiled into its own module (Build modules): it decides where it goes and which of its animations plays; ' +
      'its module draws it, takes hits and dies. "anim N" and "attack N" play its animation N (a one-shot ends with anim_done, then holds its last frame). ' +
      (aiOwnShots().length ? `shoot "NAME" speed S angle A fires one of its own projectiles (${aiOwnShots().join(', ')}: its Shots tab).`
        : 'Shooting is greyed out: ' + (ref.shoot || 'no projectiles yet')) : 'Pick "Only my AI": an enemy made from scratch has no base AI.';
    aiOwnShotList();
  }
  if (bg) $('ai-note').textContent += ' The HoD proxy runs it in the game (no module, nothing to build).' +
    (bg.collides === false ? ` ${baseName(e.base)} has no collision of its own: walls, gravity and jump do nothing on it.` : '') +
    // (hodai_exe.h own_block: beside its own AI, target-relative facing never turns it back at its own wall / ledge
    // turns, only on the classes the engine watches for them (bg.own_turns: enemyai.BASE_GAME_OWN_TURN, the proxy's
    // kOwnTurn); boosk and ent: no_turn, the AI's direction only. hodlib/enemyai.basegame_warnings / turn_warnings)
    (ai.mode === 'extend' && bg.own_turns ? ` Facing the player and chasing never turn it back toward a wall or ledge its own AI has just turned away from, so it does not follow a player down off a ledge it turned at.` : '') +
    // (hodai_exe.h own_anim_busy: beside its own AI, the AI's anim / attack N are ignored where its own AI waits on its
    // animation, the proxy's kOwnWait per class; bg.own_wait: enemyai.OWN_WAITS "wait"; bg.own_freeze: one such wait is
    // on a key or frame of its own animation, "freezes": another animation would freeze it there, elsewhere cut the
    // short; bg.own_cycle: states that move on only at an animation's end, "cycle"; hodai_exe.h anim: in both modes
    // the animation is asked with force 0, so one already playing goes on to its end (a finished one-shot plays
    // again), while "attack (animation)" is still forced; that note only when the user has an AI of their own, both
    // "plus mine" and "only my AI", not with "Its base's AI")
    (ai.mode === 'extend' && bg.own_wait ? ` While its own AI waits on one of its animations (also when its own AI started that state), your "play animation" and "attack (animation)" are ignored (another animation would ${bg.own_freeze ? 'freeze it there or cut it short' : 'cut it short'}).` : '') +
    (ai.mode === 'extend' && bg.own_cycle ? ` In the states where its own AI moves on only at the end of one of its animations they are ignored too (there, switching animations, or "attack (animation)" again and again, would keep it in that state for good).` : '') +
    (own ? ` "Play animation" of the animation it is already playing does nothing until that run ends (it is not started over; a finished one-shot plays again), so right after "attack (animation)" N, "play animation" N does not make N loop until it is said again after that run.` : '') +
    (own && (e.base === 'boosk' || e.base === 'ent') ? ` Its picture never turns: face and turn change only which way its AI moves, shoots and looks${e.base === 'ent' ? ' (it can visibly walk backwards)' : ''}.` : '');
  for (const l of ['rules', 'graph', 'script', 'timeline']) $('ai-' + l).classList.toggle('hidden', !own || ai.level !== l);
  if (own && ai.level === 'rules') renderRules();
  if (own && ai.level === 'graph') renderGraph();
  if (own && ai.level === 'script') { if ($('ai-text').value !== (ai.script || '')) $('ai-text').value = ai.script || ''; }
  if (typeof tlRender === 'function') tlRender(own);   // (the Timeline tab; also its read-only view of a script)
  ownRender();
  aiCheckSoon(true);
}

function sel(opts, v, attrs) {
  return `<select ${attrs || ''}>` + opts.map(([k, t]) => `<option value="${esc(k)}"${k === v ? ' selected' : ''}>${esc(t)}</option>`).join('') + '</select>';
}
function numIn(v, attrs, step) { return `<input type="number" step="${step || 'any'}" value="${esc(v ?? 0)}" ${attrs}>`; }

function condHTML(c, path) {
  c = c || { what: 'always' };
  const always = c.what === 'always';
  return sel(CONDS, c.what, `data-path="${path}.what"`) + (always ? '' :
    sel(OPS_UI.map((o) => [o, o]), c.op || '<', `data-path="${path}.op"`) + numIn(c.value ?? 0, `data-path="${path}.value"`));
}
function actHTML(a, path, states) {
  const k = a.do;
  let p = '';
  if (k === 'move') {
    p = sel(MOVES_UI, a.mode || 'stop', `data-path="${path}.mode"`) + (a.mode && a.mode !== 'stop' && a.mode !== 'hover' ? ' speed ' + numIn(a.speed ?? (a.mode === 'path' ? 0 : 1), `data-path="${path}.speed"`, 0.1) : '');
  } else if (k === 'face') p = sel([['player', 'the player'], ['left', 'left'], ['right', 'right'], ['away', 'away from the player']], a.to || 'player', `data-path="${path}.to"`);
  else if (k === 'gravity' || k === 'walls') p = sel([['1', 'on'], ['0', 'off']], a.on === false ? '0' : '1', `data-path="${path}.on" data-bool="1"`);
  else if (['jump', 'leash', 'attack', 'anim', 'wait'].includes(k)) p = numIn(a.value ?? 0, `data-path="${path}.value"`, k === 'wait' ? 0.1 : 1);
  else if (k === 'shoot') p = `<input list="${cur() && cur().kind === 'own' ? 'ai-own-shots' : 'ai-shots'}" placeholder="projectile" value="${esc(a.name || '')}" data-path="${path}.name" size="12"> speed ` +
    numIn(a.speed ?? 3, `data-path="${path}.speed"`, 0.1) + ' angle ' + numIn(a.angle ?? 0, `data-path="${path}.angle"`, 5);
  else if (k === 'spawn') p = `<input list="ai-enemies" placeholder="enemy" value="${esc(a.name || '')}" data-path="${path}.name" size="14"> at ` +
    numIn(a.dx ?? 0, `data-path="${path}.dx"`) + ',' + numIn(a.dy ?? 0, `data-path="${path}.dy"`);
  else if (k === 'goto') p = sel((states || []).map((s) => [s, s]), a.state, `data-path="${path}.state"`);
  else if (k === 'attack_own') p = numIn(a.n ?? 1, `data-path="${path}.n" min="1" max="4"`, 1);
  let kinds = states ? ACTS.concat([['goto', 'go to state']]) : ACTS;
  // (its own attack, its real projectile: enemies made from base-game enemies only; enemyai.ATTACK_OWN, the AI check
  // says which have one)
  if ((cur() && cur().kind === 'basegame') || k === 'attack_own') kinds = kinds.concat([['attack_own', 'its own attack (number)']]);
  if (k === 'spawn') kinds = kinds.concat([['spawn', 'spawn enemy (not in the game: pick shoot)']]);   // (an older AI: shown, and the check says why)
  let kindSel = sel(kinds, k, `data-path="${path}.do" data-kind="1"`);
  if (cur() && cur().kind === 'own' && !aiOwnShots().length) {   // (made from scratch, no projectiles of its own yet: greyed out)
    const why = (AI.ownRefusals || {}).shoot || 'no projectiles yet';
    kindSel = kindSel.replace('<option value="shoot"', `<option disabled title="${esc(why)}" value="shoot"`);
  }
  return `<span class="ai-act">${kindSel} ${p}<button type="button" class="ghost tiny" data-del="${path}" title="Remove">×</button></span>`;
}
// (M5) an enemy made from scratch shoots only its own projectiles (its Shots tab): their names
function aiOwnShots() {
  const e = cur();
  return e && e.kind === 'own' && e.own && Array.isArray(e.own.shots) ? e.own.shots.map((s) => s.name) : [];
}
function aiOwnShotList() {
  if (!document.getElementById('ai-own-shots')) document.body.insertAdjacentHTML('beforeend', '<datalist id="ai-own-shots"></datalist>');
  $('ai-own-shots').innerHTML = aiOwnShots().map((k) => `<option value="${esc(k)}">`).join('');
}
function actsHTML(list, path, states) {
  return (list || []).map((a, i) => actHTML(a, `${path}.${i}`, states)).join(' ') +
    ` <button type="button" class="ghost tiny" data-add="${path}">+ action</button>`;
}

function renderRules() {
  if (!aiOf().rules || typeof aiOf().rules !== 'object' || Array.isArray(aiOf().rules)) aiOf().rules = { setup: [], rules: [] };   // (a damaged draft)
  const r = aiOf().rules;
  if (!Array.isArray(r.setup)) r.setup = [];   // (a damaged draft from a file: shown empty, not a broken page)
  if (!Array.isArray(r.rules)) r.rules = [];
  r.rules = r.rules.filter((x) => x && typeof x === 'object');
  r.setup = r.setup.filter((x) => x && typeof x === 'object');
  for (const x of r.rules) if (!Array.isArray(x.do)) x.do = [];
  for (const x of r.rules) x.do = x.do.filter((a) => a && typeof a === 'object');
  $('ai-rules').innerHTML = `<div class="ai-rule"><div class="row"><b>At the start</b> ${actsHTML(r.setup, 'rules.setup')}</div></div>` +
    (r.rules || []).map((x, i) => `<div class="ai-rule"><div class="row"><b>When</b> ${condHTML(x.when, `rules.rules.${i}.when`)}
      <span class="muted">every</span> ${numIn(x.every ?? 0, `data-path="rules.rules.${i}.every"`, 0.5)} <span class="muted">s (0: each frame),</span>
      ${numIn(x.chance ?? 100, `data-path="rules.rules.${i}.chance"`, 5)} <span class="muted">% chance</span>
      <span class="grow"></span><button type="button" class="ghost tiny" data-up="rules.rules.${i}" title="Move up">↑</button>
      <button type="button" class="ghost tiny" data-del="rules.rules.${i}" title="Remove this rule">×</button></div>
      <div class="row"><b>do</b> ${actsHTML(x.do, `rules.rules.${i}.do`)}</div></div>`).join('') +
    '<button type="button" class="ghost small" data-addrule="1">+ rule</button>';
}

function renderGraph() {
  if (!aiOf().graph || typeof aiOf().graph !== 'object' || Array.isArray(aiOf().graph)) aiOf().graph = { states: [{ name: 'start' }] };   // (a damaged draft)
  const g = aiOf().graph;
  if (!Array.isArray(g.states) || !g.states.length) g.states = [{ name: 'start' }];   // (a damaged draft: shown, not broken)
  g.states = g.states.filter((s) => s && typeof s === 'object');
  if (!g.states.length) g.states = [{ name: 'start' }];
  for (const s of g.states) for (const k of ['enter', 'do', 'every', 'to']) {
    if (s[k] !== undefined && !Array.isArray(s[k])) s[k] = [];
    if (s[k]) s[k] = s[k].filter((a) => a && typeof a === 'object');
  }
  for (const s of g.states) for (const ev of s.every || []) ev.do = Array.isArray(ev.do) ? ev.do.filter((a) => a && typeof a === 'object') : [];
  const names = g.states.map((s) => s.name);
  $('ai-graph').innerHTML = diagramSVG(g) + g.states.map((s, i) => `<div class="ai-state"><h5>${i === 0 ? '▶ ' : ''}State
      <input value="${esc(s.name)}" data-rename="${i}" size="12" title="Its name (letters, digits, _)">
      ${i === 0 ? '<span class="muted small">(it starts here)</span>' : `<button type="button" class="ghost tiny" data-first="${i}" title="Start here">start here</button>`}
      <span class="grow"></span><button type="button" class="ghost tiny" data-del="graph.states.${i}" title="Remove this state">×</button></h5>
      <div class="row"><b>on entering</b> ${actsHTML(s.enter, `graph.states.${i}.enter`, names)}</div>
      <div class="row"><b>each frame</b> ${actsHTML(s.do, `graph.states.${i}.do`, names)}</div>
      ${(s.every || []).map((ev, j) => `<div class="row"><b>every</b> ${numIn(ev.seconds ?? 1, `data-path="graph.states.${i}.every.${j}.seconds"`, 0.5)} s,
        ${numIn(ev.chance ?? 100, `data-path="graph.states.${i}.every.${j}.chance"`, 5)} % <b>do</b> ${actsHTML(ev.do, `graph.states.${i}.every.${j}.do`, names)}
        <button type="button" class="ghost tiny" data-del="graph.states.${i}.every.${j}">×</button></div>`).join('')}
      <div class="row"><button type="button" class="ghost tiny" data-addevery="${i}">+ timed actions</button></div>
      ${(s.to || []).map((t, j) => `<div class="row"><b>go to</b> ${sel(names.map((n) => [n, n]), t.state, `data-path="graph.states.${i}.to.${j}.state"`)}
        <b>when</b> ${condHTML(t.when, `graph.states.${i}.to.${j}.when`)}
        <button type="button" class="ghost tiny" data-del="graph.states.${i}.to.${j}">×</button></div>`).join('')}
      <div class="row"><button type="button" class="ghost tiny" data-addto="${i}">+ arrow to another state</button></div></div>`).join('') +
    '<button type="button" class="ghost small" data-addstate="1">+ state</button>';
}
// The states as boxes in a row and their arrows (a picture of the state machine).
function diagramSVG(g) {
  const n = g.states.length, W = 560, H = 160, bw = 96, bh = 30, gap = n > 1 ? (W - 20 - bw) / (n - 1) : 0;
  const pos = g.states.map((s, i) => [10 + i * gap, i % 2 ? 100 : 30]);
  const idx = Object.fromEntries(g.states.map((s, i) => [s.name, i]));
  let arrows = '';
  g.states.forEach((s, i) => (s.to || []).forEach((t) => {
    const j = idx[t.state];
    if (j === undefined) return;
    const [x1, y1] = pos[i], [x2, y2] = pos[j];
    const a = [x1 + bw / 2, y1 + bh / 2], b = [x2 + bw / 2, y2 + bh / 2];
    arrows += i === j ? `<path d="M${x1 + bw - 10},${y1} c20,-24 30,8 6,${bh / 2}" class="arr"/>`
      : `<line x1="${a[0]}" y1="${a[1]}" x2="${b[0] + (a[0] < b[0] ? -bw / 2 : bw / 2) * 0.9}" y2="${b[1]}" class="arr"/>`;
  }));
  return `<svg class="ai-diagram" viewBox="0 0 ${W} ${H}"><defs><marker id="ah" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">
    <path d="M0,0 L8,4 L0,8z" fill="currentColor"/></marker></defs><style>.arr{stroke:currentColor;fill:none;marker-end:url(#ah);opacity:.7}
    .bx{fill:var(--surface);stroke:var(--border)}.bx.first{stroke:var(--accent)}.tx{fill:var(--text);font:11px sans-serif}</style>${arrows}` +
    g.states.map((s, i) => `<rect class="bx${i ? '' : ' first'}" x="${pos[i][0]}" y="${pos[i][1]}" width="${bw}" height="${bh}" rx="5"/>` +
      `<text class="tx" x="${pos[i][0] + 8}" y="${pos[i][1] + 19}">${esc(s.name).slice(0, 14)}</text>`).join('') + '</svg>';
}

// ---------------------------------------------------------------- editing (one handler for every control)
function getPath(path) { return path.split('.').reduce((o, k) => (o == null ? o : o[k]), aiOf()); }
function setPath(path, v) {
  const ks = path.split('.'), last = ks.pop();
  const o = ks.reduce((x, k) => x[k], aiOf());
  o[last] = v;
}
function changed(rerender) { edit(() => {}); sndNoAi(); if (rerender) aiRender(); else aiCheckSoon(); }
function onField(ev) {
  const t = ev.target, path = t.dataset.path;
  if (!path) return;
  let v = t.value;
  if (t.type === 'number') { v = +t.value; if (!Number.isFinite(v)) return; }
  if (t.dataset.bool) v = t.value === '1';
  if (t.dataset.kind) {   // (another action kind: fresh parameters)
    const fresh = v === 'move' ? { mode: 'toward', speed: 1 } : v === 'face' ? { to: 'player' }
      : v === 'goto' ? { state: ((aiOf().graph || {}).states || [])[0]?.name || '' } : v === 'attack_own' ? { n: 1 } : {};   // (what the drop-downs show)
    setPath(path.replace(/\.do$/, ''), Object.assign({ do: v }, fresh));
    // a rule that now shoots and runs each frame (every 0, a new rule's default) gets every 1 s: the engine fires at
    // most 8 shots a second, and one a frame would be a stream (the field can still be set back to 0)
    const rule = (v === 'shoot' || v === 'attack_own') && path.match(/^(rules\.rules\.\d+)\.do\.\d+\.do$/);
    if (rule) { const r = getPath(rule[1]); if (r && !(+r.every > 0)) r.every = 1; }
    return changed(true);
  }
  setPath(path, v);
  const structural = /\.what$|\.mode$|\.state$/.test(path);
  changed(structural);
}
for (const id of ['ai-rules', 'ai-graph']) {
  $(id).addEventListener('change', onField);
  $(id).addEventListener('input', (ev) => { if (ev.target.type === 'number' || ev.target.list) onField(ev); });
  $(id).addEventListener('click', (ev) => {
    const b = ev.target.closest('button');
    if (!b) return;
    const ai = aiOf(), d = b.dataset;
    if (d.add) { const list = getPath(d.add) || []; list.push({ do: 'move', mode: 'toward', speed: 1 }); setPath(d.add, list); }
    else if (d.del) { const ks = d.del.split('.'), i = +ks.pop(), list = getPath(ks.join('.')); list.splice(i, 1); }
    else if (d.up) { const ks = d.up.split('.'), i = +ks.pop(), list = getPath(ks.join('.')); if (i > 0) [list[i - 1], list[i]] = [list[i], list[i - 1]]; }
    else if (d.addrule) ai.rules.rules.push({ when: { what: 'player_distance', op: '<', value: 200 }, do: [{ do: 'move', mode: 'toward', speed: 1 }], every: 0, chance: 100 });
    else if (d.addstate) { let n = 1; while (ai.graph.states.some((s) => s.name === 'state' + n)) n++; ai.graph.states.push({ name: 'state' + n }); }
    else if (d.addevery) { const s = ai.graph.states[+d.addevery]; (s.every = s.every || []).push({ seconds: 2, chance: 100, do: [{ do: 'face', to: 'player' }] }); }
    else if (d.addto) { const s = ai.graph.states[+d.addto]; (s.to = s.to || []).push({ when: { what: 'player_distance', op: '<', value: 200 }, state: s.name }); }
    else if (d.first) { const i = +d.first; ai.graph.states.unshift(ai.graph.states.splice(i, 1)[0]); }
    else return;
    changed(true);
  });
}
$('ai-graph').addEventListener('change', (ev) => {   // renaming a state renames the arrows and gotos to it
  const t = ev.target;
  if (t.dataset.rename === undefined) return;
  const g = aiOf().graph, s = g.states[+t.dataset.rename], old = s.name, nu = t.value.trim();
  if (!/^[A-Za-z_][A-Za-z0-9_]{0,30}$/.test(nu) || (AI.reserved || []).includes(nu) || g.states.some((x) => x !== s && x.name === nu)) {
    status('State names: letters, digits and _, each once, and not a command or sensor name (move, hp, distance…)', true); t.value = old; return;
  }
  s.name = nu;
  for (const x of g.states) {
    for (const tr of x.to || []) if (tr.state === old) tr.state = nu;
    for (const list of [x.enter, x.do].concat((x.every || []).map((e) => e.do))) for (const a of list || []) if (a.do === 'goto' && a.state === old) a.state = nu;
  }
  changed(true);
});
$('ai-text').addEventListener('input', () => { aiOf().script = $('ai-text').value; changed(false); });
$('ai-text').addEventListener('keydown', (ev) => {   // Tab indents (4 spaces), as the language counts indents
  if (ev.key !== 'Tab') return;
  ev.preventDefault();
  const t = ev.target, s = t.selectionStart;
  t.setRangeText('    ', s, t.selectionEnd, 'end');
  aiOf().script = t.value; changed(false);
});
$('ai-mode').onchange = () => {
  const ai = aiOf();
  ai.mode = $('ai-mode').value;
  if (ai.mode !== 'original' && !ai.level) { ai.level = 'rules'; ai.rules = ai.rules || { setup: [], rules: [] }; }
  changed(true);
};
$('ai-tabs').addEventListener('click', async (ev) => {
  const b = ev.target.closest('button[data-level]');
  if (!b) return;
  const ai = aiOf(), to = b.dataset.level;
  if (to === ai.level) return;
  if (to === 'script' && ai.level !== 'script') return toScript();
  if (to === 'timeline') return tlOpen();   // (a script is read back when the timeline can show all of it: enemies_timeline.js)
  if (ai.level === 'script' && (ai.script || '').trim() && !confirm('Your script is not turned back into rules or states: they stay as they were before. Switch anyway? (The script is kept too.)')) return;
  ai.level = to;
  if (to === 'rules') ai.rules = ai.rules || { setup: [], rules: [] };
  if (to === 'graph') ai.graph = ai.graph || { states: [{ name: 'start' }] };
  changed(true);
});
async function toScript() {
  const ai = aiOf();
  try {
    const r = await post('/api/enemylib/ai', { ai: Object.assign({}, ai, { mode: 'replace' }) });
    if (!r.script) { status('Fix the problem first: ' + (r.error_text || 'nothing to turn into a script'), true); return; }
    if ((ai.script || '').trim() && ai.script !== r.script && !confirm('Replace the script you have with this one made from your ' + (ai.level === 'graph' ? 'state machine' : ai.level === 'timeline' ? 'timeline' : 'rules') + '?')) return;
    ai.script = r.script; ai.level = 'script';
    changed(true);
  } catch (err) { status('Could not make the script: ' + err.message, true); }
}
$('ai-to-script').onclick = toScript;
// (an AI of its own that "Start from…" or "Copy to my AI" would replace: asked first. Anything but the empty default
// counts: rules with only start actions, a one-state machine with actions, and the parts kept from another level, e.g.
// a script kept while the rules are shown; both replace the whole AI, so every part is named.)
const ownFilled = (v) => (Array.isArray(v) ? v.length > 0 : v && typeof v === 'object' ? Object.keys(v).length > 0
  : typeof v === 'string' ? !!v.trim() : v !== undefined && v !== null);
function ownParts(ai) {
  const parts = [], r = ai.rules, g = ai.graph;
  const st = g && typeof g === 'object' && Array.isArray(g.states) ? g.states : [];
  if (r && typeof r === 'object' && (ownFilled(r.rules) || ownFilled(r.setup))) parts.push('rules');
  if (st.length > 1 || st.some((s) => s && typeof s === 'object' && Object.keys(s).some((k) => k !== 'name' && ownFilled(s[k])))) parts.push('state machine');
  if (typeof ai.script === 'string' && ai.script.trim()) parts.push('script');
  const tl = ai.timeline;   // (the Timeline tab: any block in any lane)
  if (tl && typeof tl === 'object' && Array.isArray(tl.phases) && tl.phases.some((p) => p && Array.isArray(p.lanes) && p.lanes.some((l) => l && Array.isArray(l.blocks) && l.blocks.length))) parts.push('timeline');
  return parts;
}
function hasOwnAI(ai) { return ownParts(ai).length > 0; }
// "the script you have", "the rules you have and the script kept from before (not shown now)"
function ownWord(ai) {
  const parts = ownParts(ai), shown = ai.level === 'script' ? 'script' : ai.level === 'graph' ? 'state machine' : ai.level === 'timeline' ? 'timeline' : 'rules';
  const kept = parts.filter((p) => p !== shown), and = (l) => (l.length > 1 ? l.slice(0, -1).join(', ') + ' and ' + l[l.length - 1] : l[0]);
  if (!kept.length) return `the ${shown} you have`;
  if (!parts.includes(shown)) return `the ${and(kept)} you have (kept from before, not shown now)`;
  return `the ${shown} you have and the ${and(kept)} kept from before (not shown now)`;
}
$('ai-preset').onchange = () => {
  const p = AI.presets.find((x) => x.id === $('ai-preset').value);
  $('ai-preset').value = '';
  if (!p) return;
  const ai = aiOf();
  const label = p.group === 'basic' || !p.name ? p.title : p.name;
  if (hasOwnAI(ai) && !confirm(`Start from "${label}"? This replaces ${ownWord(ai)}.`)) return;
  const keep = ai.mode === 'original' ? 'replace' : ai.mode;
  cur().ai = Object.assign({ mode: keep }, JSON.parse(JSON.stringify(p.ai)));
  changed(true);
  // (an imitation of an official enemy: what it does, and a word when this enemy's base is not the one it was made for)
  const other = p.base && cur().base !== p.base && cur().kind !== 'own' ?` It was made for ${baseName(p.base)}; on ${baseName(cur().base)} it may need other speeds or ranges.` : '';
  status(`Started from "${label}"` + (p.group === 'basic' ? '' : `: ${p.title}.${other}`) +
    (/"shoot","name":""/.test(JSON.stringify(p.ai)) ? ': pick what it shoots' : ''));
};

// ---------------------------------------------------------------- "Its own AI" (the base's AI written down)
// hodlib/aioriginals.py through /api/enemylib/ai_original: a summary, its states and its AI in HoD Script, read-only
// (shown, never run: the base's own code is what runs in "its base's AI" and "plus mine"). "Copy to my AI" puts the
// script in the enemy's own AI as "Start from…" does.
const FIDELITY = { close: 'close copy', partial: 'partial copy', rough: 'rough copy' };
AI.own = {};          // base -> the server's answer (a promise; kept only when it is a good answer)
AI.ownMode = null;    // (the base and mode the panel was last laid out for: its states list opens with "plus mine")
function ownFetch(base) {
  if (!AI.own[base]) {
    const p = post('/api/enemylib/ai_original', { base }).catch((err) => ({ found: false, failed: true, error: err.message }));
    AI.own[base] = p;
    // (a failed request or a damaged file is asked again next time, not kept for the page's life)
    p.then((d) => { if ((!d || d.failed || d.error) && AI.own[base] === p) delete AI.own[base]; });
  }
  return AI.own[base];
}
// The badge's tooltip: what "close", "partial" and "rough" promise
function ownFidTitle(d) {
  const left = d.not_expressible.length;
  if (d.fidelity === 'close') return left ? 'Close; see what it can\'t do (listed under "Show original AI").'
    : 'Close: the script does what its real code does.';
  if (d.fidelity === 'rough') return 'Rough: only the outline of what its real code does. Much of it is left out or only imitated '
    + '(listed under "Show original AI"), so the copy can move and attack quite differently from the real enemy.';
  return 'Partial: the script does part of what its real code does; what it leaves out is listed under "Show original AI".';
}
async function ownRender() {
  const e = cur();
  if (!e || !isClone()) { $('ai-own').classList.add('hidden'); return; }   // (made from scratch: no base, no "its own AI")
  const base = e.base, d = await ownFetch(base);
  if (!cur() || cur().base !== base || !isClone()) return;   // (another enemy picked meanwhile)
  const ai = aiOf(), extend = ai.mode === 'extend', found = !!d.found;
  $('ai-own').classList.remove('hidden');
  $('ai-own').classList.toggle('beside', extend && found);
  $('ai-own').dataset.base = base;
  $('ai-own-title').textContent = 'Its own AI: ' + (d.title || baseName(base));
  $('ai-own-fid').className = 'tag fid ' + (found ? d.fidelity : 'hidden');
  $('ai-own-fid').textContent = found ? FIDELITY[d.fidelity] || d.fidelity : '';
  $('ai-own-fid').title = found ? ownFidTitle(d) : '';
  for (const id of ['ai-own-show', 'ai-own-copy', 'ai-own-summary', 'ai-own-states-box']) $(id).classList.toggle('hidden', !found);
  $('ai-own-beside').classList.toggle('hidden', !(extend && found));
  $('ai-own-missing').classList.toggle('hidden', found);
  $('ai-own-missing').textContent = found ? ''
    : d.failed ? `Could not ask for ${baseName(base)}'s own AI (${d.error}). It is asked again when you come back to this enemy.`
      : d.error ? `The file of ${baseName(base)}'s own AI is damaged: ${d.error}`
        : `The summary of ${baseName(base)}'s own AI isn't written yet.`;
  if (!found) { $('ai-own-view').classList.add('hidden'); return; }
  $('ai-own-summary').innerHTML = d.summary.map((x) => `<li>${esc(x)}</li>`).join('');
  $('ai-own-states').innerHTML = d.states.map((x) => `<li><b>${esc(x.name)}</b>: ${esc(x.what)}</li>`).join('');
  const key = base + '|' + ai.mode;
  if (AI.ownMode !== key) { AI.ownMode = key; $('ai-own-states-box').open = extend; }
  if ($('ai-own-text').value !== d.script) {
    $('ai-own-text').value = d.script;
    $('ai-own-text').rows = Math.min(24, Math.max(6, d.script.split('\n').length));
  }
  $('ai-own-ne').innerHTML = d.not_expressible.length ? '<span class="muted">What its real code does that the script can\'t say:</span><ul>' +
    d.not_expressible.map((x) => `<li>${esc(x)}</li>`).join('') + '</ul>' : '<span class="muted">The script says everything its real code does.</span>';
  $('ai-own-show').textContent = $('ai-own-view').classList.contains('hidden') ? 'Show original AI' : 'Hide original AI';
}
$('ai-own-show').onclick = () => {
  $('ai-own-view').classList.toggle('hidden');
  $('ai-own-show').textContent = $('ai-own-view').classList.contains('hidden') ? 'Show original AI' : 'Hide original AI';
};
// What a copy does beside its own AI ("plus mine"): our `move` takes the movement over, the attacks double
const ownBesideWords = (title) => `once the copy says "move", that movement replaces ${title}'s own (it doesn't walk twice), `
  + `but every attack happens twice: its own and the copy's. The copy's "move" can also stop ${title}'s own attacks that come `
  + 'from its movement (a dash, a charge, a swoop).';
// "plus mine": its own AI already runs beside the copy. -> 'replace', 'copy' or 'cancel'
function ownAskBeside(title, canReplace) {
  const dlg = $('ai-own-dlg');
  $('ai-own-dlg-text').textContent = `With "Its base's AI plus mine", ${title}'s own AI already runs and a copy would run beside it: ` + ownBesideWords(title) + ' ' +
    (canReplace ? 'Switch to "Only my AI" to run only the copy (and change it as you like), or copy anyway to start from it and cut it down to what you add.'
      : `"Only my AI" isn't there for ${title} yet: copy anyway to start from it and cut it down to what you add.`);
  $('ai-own-dlg-replace').classList.toggle('hidden', !canReplace);
  return new Promise((res) => {
    dlg.returnValue = '';
    dlg.addEventListener('close', () => res(dlg.returnValue || 'cancel'), { once: true });
    dlg.showModal();
  });
}
async function ownCopy() {
  const e = cur();
  if (!e || !isClone()) return;
  const d = await ownFetch(e.base);
  if (!d.found || cur() !== e) return;
  // ("only my AI" on a base-game class only where the list says so: not before the list has loaded)
  const ai = aiOf(), bg = bgInfo(), canReplace = e.kind === 'basegame' ? !!(bg && bg.replace) : true, title = d.title || baseName(e.base);
  const was = ai.mode || 'original';
  // (from "its base's own AI" the copy runs alone, as "Start from…" does, where "only my AI" is there)
  let mode = was === 'original' ? (canReplace ? 'replace' : 'extend') : ai.mode;
  if (mode === 'extend') {
    const how = await ownAskBeside(title, canReplace);
    if (how === 'cancel' || cur() !== e) return;
    if (how === 'replace') mode = 'replace';
  }
  if (hasOwnAI(ai) && !confirm(`Copy ${title}'s own AI to yours? This replaces ${ownWord(ai)}.`)) return;
  e.ai = { mode, level: 'script', script: d.script };
  changed(true);
  const modeName = mode === 'replace' ? 'Only my AI' : 'Its base\'s AI plus mine';
  status(`Copied ${title}'s own AI to yours (${FIDELITY[d.fidelity] || d.fidelity}: an approximation of its real AI, not the real code)` +
    (was !== mode ? `; the mode is now "${modeName}"` : '') +
    (mode === 'extend' ? `, beside its own AI: ${ownBesideWords(title)} Cut the copy down to what you add.` : '.') +
    (d.not_expressible.length ? ' Some of what its real code does isn\'t in it: see the list under "Show original AI".' : ''));
}
$('ai-own-copy').onclick = ownCopy;

// ---------------------------------------------------------------- checking and the simulation preview
function aiCheckSoon(now) { clearTimeout(AI.wait); AI.wait = setTimeout(aiCheck, now ? 0 : 350); }
async function aiCheck() {
  if (!aiOn()) return;
  const ai = aiOf(), tok = ++AI.tok;
  if (!ai.mode || ai.mode === 'original') { $('ai-status').textContent = ''; AI.trace = null; return; }
  try {
    // (gravity: its own, so the preview's jumps and falls are the game's: hodlib/customenemies.effective_gravity;
    // made from scratch: aicomp's check and its own frames, animations and collision box, from its own section)
    const scratch = S.cur && S.cur.kind === 'own' ? { own: { name: S.cur.name, own: S.cur.own } } : {};
    const r = await post('/api/enemylib/ai', Object.assign({ ai, seconds: 10, base: (S.cur && S.cur.base) || '', sounds: (S.cur && S.cur.sounds) || [], gravity: S.cur && typeof S.cur.gravity === 'number' ? S.cur.gravity : null }, scratch, simWorld()));
    simSheets();   // (the pictures: once per enemy and colours, once per character)
    if (tok !== AI.tok) return;
    AI.last = r;   // (the Timeline tab reads its script and pc_lines: the preview's playhead, errors on blocks)
    $('ai-status').style.color = '';
    if (r.error_text) {
      $('ai-status').textContent = 'Problem: ' + r.error_text; $('ai-status').className = 'small err';
      AI.trace = null;
      if (ai.level === 'script' && r.line) markLine(r.line);
    } else {
      // (what compiles but the engine cuts: shots over its caps; for the rules and the state machine the lines are the
      // generated script's, so they are left out)
      const warn = shotWarnings(r.script || '').concat(r.move_warnings || [])
        .map((w) => (ai.level === 'script' ? w : w.replace(/^line \d+: /, '')))
        .concat(r.basegame_warnings || []);
      $('ai-status').textContent = `OK: ${r.states.length} state${r.states.length > 1 ? 's' : ''}, ${r.code_bytes ?? r.bytes} bytes of code of 61440.` +
        (warn.length ? ' Warning: ' + warn.join(' Warning: ') : '');
      $('ai-status').className = 'small ok';
      $('ai-status').style.color = warn.length ? '#e8b84a' : '';
      AI.trace = r.trace; AI.t0 = performance.now();
      AI.sim = { room: r.room, character: r.character, box: r.box, playerPos: r.player_pos, states: r.states || [], bg: null };
      simNote();
    }
    if (typeof tlMarkError === 'function') tlMarkError();
  } catch (err) { $('ai-status').textContent = err.message; $('ai-status').className = 'small err'; $('ai-status').style.color = ''; }
}
// Shoots the engine's caps would cut (at most 3 shots a frame and 8 a second per enemy; the rest are dropped): the same
// scan of the script as hodlib/enemyai.shot_warnings (keep both the same). Warnings only: the AI is still saved.
function shotWarnings(script) {
  const out = new Map(), stack = [];
  let st = null;
  const loopW = (ln) => `line ${ln}: shoot inside a 'while' loop with no wait: the game fires at most 3 shots a frame and 8 a second for an enemy and drops the rest; put a wait in the loop`;
  const frameW = (ln) => `line ${ln}: shoot each frame (a rule or timed actions with every 0, or each-frame actions): the game fires at most 8 shots a second for an enemy and drops the rest; give it an every of 1 s or more`;
  const close = (b) => { if (b.kind === 'while' && b.shoots.length && !b.wait && !out.has(b.shoots[0])) out.set(b.shoots[0], loopW(b.shoots[0])); };
  const endState = () => {
    while (stack.length) close(stack.pop());
    if (st && !st.wait && !st.goto) for (const [ln, chain] of st.frame) if (!chain.some((b) => b.direct) && !out.has(ln)) out.set(ln, frameW(ln));
  };
  String(script).replace(/\t/g, '    ').split('\n').forEach((raw, i) => {
    const body = raw.split('#')[0].replace(/\s+$/, ''), ln = i + 1;
    if (!body.trim()) return;
    const ind = body.length - body.replace(/^ +/, '').length, text = body.trim();
    const word = (text.match(/^[A-Za-z_]\w*/) || [''])[0];
    if (ind === 0 && word === 'state') { endState(); st = { wait: false, goto: false, frame: [] }; return; }
    if (!st) return;
    while (stack.length && stack[stack.length - 1].indent >= ind) close(stack.pop());
    if (text.endsWith(':') && ['if', 'elif', 'else', 'while', 'every'].includes(word)) {
      const n = word === 'every' ? text.match(/^every\s*(-?)\s*(\d+\.\d*|\.\d+|\d+)\s*:$/) : null;
      stack.push({ indent: ind, kind: word, zero: !!n && (n[1] === '-' || parseFloat(n[2]) === 0), wait: false, direct: false, shoots: [] });
    } else if (word === 'wait') {
      if (stack.length) stack[stack.length - 1].direct = true;   // (waits on this path only)
      else st.wait = true;                                       // (the state's top level: every path waits)
      for (const b of stack) b.wait = true;
    } else if (word === 'goto' && !stack.length) {
      st.goto = true;
    } else if (word === 'shoot') {
      const whiles = stack.filter((b) => b.kind === 'while');
      for (const b of whiles) b.shoots.push(ln);
      if (!whiles.length && !stack.some((b) => b.kind === 'every' && !b.zero)) st.frame.push([ln, stack.slice()]);
    }
  });
  endState();
  return [...out.keys()].sort((a, b) => a - b).map((k) => out.get(k));
}
function markLine(n) {
  const t = $('ai-text'), lines = t.value.split('\n');
  if (document.activeElement === t) return;   // (not while typing)
  let s = 0;
  for (let i = 0; i < n - 1 && i < lines.length; i++) s += lines[i].length + 1;
  t.setSelectionRange(s, s + (lines[n - 1] || '').length);
}
// ---- the preview: the AI in a test room (hodlib/aiscenarios.py), drawn as the game would show it: the enemy's own
// sprite animations (the ones the trace says play, with their real durations, mirrored by its facing), the chosen
// character standing with its idle animation, the room's tiles, shots and what it says. The character, layout,
// distance and facing pickers are the "Preview in game" row's (enemies_preview.js): one set for both previews.
const SIM_CHARS = [[0, 'Soma'], [1, 'Alucard'], [2, 'Jonathan'], [6, 'Charlotte'], [5, 'Shanoa'], [3, 'Julius'], [7, 'Yoko'],
  [4, 'Richter'], [8, 'Maria'], [9, 'Simon'], [10, 'Getsu Fuma']];
AI.enemySheets = {}; AI.playerSheets = {};   // (cached pictures: by base and colours, by character)
const simVal = (id, def) => { const el = document.getElementById(id); return el && el.value !== '' ? el.value : def; };
function simChar() { const v = parseInt(simVal('ai-char', ''), 10); return Number.isFinite(v) ? v : SIM_CHARS[0][0]; }
function simWorld() {
  const d = parseInt(simVal('ai-distance', '240'), 10), facing = simVal('ai-facing', 'toward');
  return { scenario: simVal('ai-layout', 'flat'), distance: Number.isFinite(d) ? d : 240, character: simChar(),
    face: facing === 'away' ? 1 : 0 };   // (the player starts on the left: "away" faces right)
}
for (const id of ['ai-char', 'ai-layout', 'ai-distance', 'ai-facing']) {
  const el = document.getElementById(id);
  if (el) { el.addEventListener('change', () => aiCheckSoon()); el.addEventListener('input', () => aiCheckSoon()); }
  // (enemies_preview.js fills the menus and restores the last choices without a change event: run again then)
  if (el && el.tagName === 'SELECT') new MutationObserver(() => aiCheckSoon()).observe(el, { childList: true });
}
function simImage(src) {
  return new Promise((res) => { const im = new Image(); im.onload = () => res(im); im.onerror = () => res(null); im.src = src; });
}
async function simSheets() {
  const e = S.cur; if (!e) return;
  const ekey = simKey(e), pkey = String(simChar());
  if (AI.enemySheets[ekey] && AI.playerSheets[pkey]) return;
  if (AI.sheetBusy === ekey + '/' + pkey) return;
  AI.sheetBusy = ekey + '/' + pkey;
  try {
    const r = await post('/api/enemylib/ai', Object.assign({ sheets: true, base: e.base, art: e.art || {}, character: simChar() },
      e.kind === 'own' ? { own: { name: e.name, own: e.own } } : {}));   // (made from scratch: its own packed frames)
    for (const [who, key, store] of [['enemy', ekey, AI.enemySheets], ['player', pkey, AI.playerSheets]]) {
      if (store[key]) continue;
      const sh = r[who] || { error: 'no picture' };
      if (!sh.error) sh.im = await simImage(sh.image);
      if (!sh.error && !sh.im) sh.error = 'the picture could not be read';
      store[key] = sh;
    }
  } catch (err) {
    AI.enemySheets[ekey] = AI.enemySheets[ekey] || { error: err.message };
    AI.playerSheets[pkey] = AI.playerSheets[pkey] || { error: err.message };
  } finally { AI.sheetBusy = ''; simNote(); }
}
function simNote() {
  const sim = AI.sim, e = S.cur; if (!sim || !sim.room || !e) return;
  const ch = sim.character, es = AI.enemySheets[simKey(e)], ps = AI.playerSheets[String(ch.id)];
  const bits = [`${sim.room.name}, ${sim.room.distance} px apart.`,
    `${ch.name}: a ${ch.height} px tall body (its box from the game's player code); the enemy aims at its middle, ${ch.centre} px above the feet.`];
  if (ps && ps.error) bits.push(`${ch.name}'s sprite isn't in your game files (${ps.error}): drawn as an outline of that body.`);
  if (es && es.error) bits.push('No sprite to draw this enemy with: drawn as an outline of its body box.');
  bits.push('The game\'s close view (640 px across). One player standing still: a first look, not the game.');
  const ai = e.ai || {};
  if (e.kind === 'basegame' && ai.mode === 'extend' && /attack(?:\s+|_)own/.test(JSON.stringify(ai))) {
    bits.push('Beside its own AI, the preview does not run the enemy\'s own AI: it starts `attack own` whenever your AI says it, '
      + 'while the game starts it only from the states its own code starts that attack from (and refuses it in the others).');
    // (enemyai.attack_own_preview "waits": by frames only where ATTACK_OWN knows them, wait_frames: the Merman)
    const bg = bgInfo();
    if (bg && bg.own_wait) bits.push('Where its own attack waits on its animations, the preview ignores your "play animation" and "attack (animation)" through the whole attack (the Merman: only in its wind-up and recovery), while the game still plays them in the parts of an attack that wait on a timer (Malachi\'s and the Sniper\'s).');
  } else if (e.kind === 'basegame' && ai.mode === 'extend') {
    // (no attack own, but animations: the game ignores them where its own AI waits on its animation or moves on only
    // at a cycle's end, enemyai.OWN_WAITS "wait" / "cycle"; the preview, which does not run its own AI, plays them all)
    const bg = bgInfo();
    if (bg && (bg.own_wait || bg.own_cycle) && simPlaysAnims(ai)) bits.push('Beside its own AI, the preview does not run the enemy\'s own AI and plays every "play animation" and "attack (animation)", while the game ignores some of them: those said while its own AI waits on one of its animations or moves on only at an animation\'s end.');
  }
  $('ai-sim-note').textContent = bits.join(' ');
}
// whether an AI plays animations of its own: "play animation" / "attack (animation)" in rules or graph, `anim` /
// `attack N` (not `attack own`) in a script; the level the AI uses
function simPlaysAnims(ai) {
  if (ai.level === 'script') return /^\s*(?:anim\s|attack\s+(?!own\b))/m.test(ai.script || '');
  if (ai.level === 'timeline') return /"kind":"(?:windup|attack)"/.test(JSON.stringify(ai.timeline || null));
  return /"do":"(?:anim|attack)"/.test(JSON.stringify(ai.level === 'graph' ? ai.graph || null : ai.rules || null));
}
$('ai-run').onclick = () => { AI.t0 = performance.now(); };
// the frame of an animation `at` seconds in (looped: round and round; else held on its last frame)
function simFrame(sh, anim, at, loop) {
  const a = sh && sh.anims && sh.anims[String(anim)];
  if (!a || !a.keys.length) return null;
  const total = a.keys.reduce((s, k) => s + k[1], 0) || 1;
  let ms = Math.max(0, at * 1000);
  if (loop) ms %= total; else if (ms >= total) return a.keys[a.keys.length - 1][0];
  for (const [f, d] of a.keys) { if (ms < d) return f; ms -= d; }
  return a.keys[a.keys.length - 1][0];
}
// the enemy's art faces left as drawn, except the two base-game enemies whose pictures face right (hodproxy.cpp kTurn:
// halfh's and syoku's flip 0 is their right side): mirrored when it faces the other way than its art
const SIM_ART_RIGHT = new Set(['halfh', 'syoku']);
function simMirror(e, face) { return e && SIM_ART_RIGHT.has(e.base) ? face < 0 : face > 0; }
function simDraw(ctx, sh, f, x, y, mirror) {   // a sheet frame with its pivot at (x, y)
  const fr = sh.frames[f]; if (!fr) return false;
  const [sx, sy, w, h, ox, oy] = fr;
  ctx.save();
  ctx.translate(Math.round(x), Math.round(y));
  if (mirror) ctx.scale(-1, 1);
  ctx.drawImage(sh.im, sx, sy, w, h, ox, oy, w, h);
  ctx.restore();
  return true;
}
function simOutline(ctx, box, x, y, fill, stroke) {
  const [l, t, r, b] = box;
  ctx.fillStyle = fill; ctx.strokeStyle = stroke; ctx.lineWidth = 1;
  ctx.beginPath();
  if (ctx.roundRect) ctx.roundRect(x + l, y + t, r - l, b - t, 3); else ctx.rect(x + l, y + t, r - l, b - t);
  ctx.fill(); ctx.stroke();
}
// The room as tiles, drawn once per run into its own canvas
function simRoom(room) {
  const c = document.createElement('canvas'), C = room.cell;
  c.width = room.cols * C; c.height = room.rows * C;
  const g = c.getContext('2d');
  const sky = g.createLinearGradient(0, 0, 0, c.height);
  sky.addColorStop(0, '#141826'); sky.addColorStop(1, '#232838');
  g.fillStyle = sky; g.fillRect(0, 0, c.width, c.height);
  g.fillStyle = 'rgba(255,255,255,0.025)';   // (a far wall of arches, for depth)
  for (let x = 0; x < c.width; x += 96) { g.fillRect(x + 20, 40, 56, c.height); }
  const code = (cx, cy) => (cx < 0 || cy < 0 || cx >= room.cols || cy >= room.rows ? 3 : room.cells[cy][cx]);
  for (let cy = 0; cy < room.rows; cy++) {
    for (let cx = 0; cx < room.cols; cx++) {
      const a = room.cells[cy][cx], x = cx * C, y = cy * C;
      if (!a) continue;
      if (a & 0xC0) {   // a floor slope: the game's surface row for each x (sub_823C2D80's formula)
        g.fillStyle = '#5b4a3a';
        g.beginPath(); g.moveTo(x, y + C);
        for (let i = 0; i <= C; i++) {
          const xi = Math.min(i, 15), lx = (a & 4) ? 15 - xi : xi;
          g.lineTo(x + i, y + (lx >> ((a >> 6) - 1)) + ((a >> 2) & 0xC));
        }
        g.lineTo(x + C, y + C); g.closePath(); g.fill();
        g.strokeStyle = '#b89a6a'; g.beginPath();
        for (let i = 0; i <= C; i++) {
          const xi = Math.min(i, 15), lx = (a & 4) ? 15 - xi : xi, yy = y + (lx >> ((a >> 6) - 1)) + ((a >> 2) & 0xC);
          if (i) g.lineTo(x + i, yy + 0.5); else g.moveTo(x, yy + 0.5);
        }
        g.stroke();
        continue;
      }
      // a block: stone with bricks; its top lit where it is open above (a floor), its sides darker
      g.fillStyle = (cx + cy) % 2 ? '#4f4033' : '#54453a';
      g.fillRect(x, y, C, C);
      g.fillStyle = 'rgba(0,0,0,0.25)';
      g.fillRect(x, y + 7, C, 1); g.fillRect(x + ((cy % 2) ? 4 : 11), y, 1, 7); g.fillRect(x + ((cy % 2) ? 11 : 4), y + 8, 1, 8);
      const open = (v) => !v || (v & 0xC0);
      if (open(code(cx, cy - 1)) && !code(cx, cy - 1)) { g.fillStyle = '#b89a6a'; g.fillRect(x, y, C, 2); g.fillStyle = '#7d6a52'; g.fillRect(x, y + 2, C, 2); }
      if (!code(cx - 1, cy)) { g.fillStyle = 'rgba(0,0,0,0.35)'; g.fillRect(x, y, 2, C); }
      if (!code(cx + 1, cy)) { g.fillStyle = 'rgba(255,255,255,0.08)'; g.fillRect(x + C - 2, y, 2, C); }
    }
  }
  return c;
}
// where the trace is at time t: the row before and the one after, the position between them
function simAt(tr, t) {
  let k = 0;
  while (k < tr.length - 1 && tr[k + 1][0] <= t) k++;
  const a = tr[k], b = tr[Math.min(k + 1, tr.length - 1)];
  const u = b[0] > a[0] ? Math.min(1, Math.max(0, (t - a[0]) / (b[0] - a[0]))) : 0;
  // (a jump of more than 40 px between two rows is a teleport, not a move: no sliding)
  const far = Math.abs(b[1] - a[1]) > 40 || Math.abs(b[2] - a[2]) > 40;
  return { k, x: far ? a[1] : a[1] + (b[1] - a[1]) * u, y: far ? a[2] : a[2] + (b[2] - a[2]) * u, row: a };
}
function simLoop(now) {
  requestAnimationFrame(simLoop);
  const cv = $('ai-sim'), ctx = cv.getContext('2d'), tr = AI.trace, sim = AI.sim;
  ctx.clearRect(0, 0, cv.width, cv.height);
  if (!tr || !tr.length || !sim || !sim.room || $('ai-sec').classList.contains('hidden')) return;
  const room = sim.room, e = S.cur;
  if (!sim.bg) sim.bg = simRoom(room);
  const end = tr[tr.length - 1][0], t = ((now - AI.t0) / 1000) % (end + 1);
  const at = simAt(tr, t), d = at.row[5] || { anim: -1, at: 0, face: -1, touch: 0 };
  const W = cv.width, H = cv.height, px = room.player.x, ppos = sim.playerPos ? sim.playerPos[0] : room.player.floor - 1;
  // the camera: the game's close view, on both when they fit, else on the enemy; kept inside the room
  const span = Math.abs(at.x - px);
  let camX = span < W - 96 ? (at.x + px) / 2 - W / 2 : at.x - W / 2;
  camX = Math.max(0, Math.min(room.cols * room.cell - W, camX));
  const camY = Math.max(0, Math.min(room.rows * room.cell - H, Math.min(at.y, room.player.floor) - H * 0.55));
  ctx.imageSmoothingEnabled = false;
  ctx.save();
  ctx.translate(-Math.round(camX), -Math.round(camY));
  ctx.drawImage(sim.bg, 0, 0);
  // the player: its idle animation, facing the enemy, its pivot where the game puts it on that floor
  const ch = sim.character, ps = AI.playerSheets[String(ch.id)];
  const pf = ps && !ps.error ? simFrame(ps, ch.idle, t, true) : null;
  const pDrawn = pf != null && simDraw(ctx, ps, pf, px, ppos, at.x < px);
  if (!pDrawn) simOutline(ctx, ch.box, px, ppos, 'rgba(95,211,138,0.35)', '#5fd38a');
  // the enemy: the animation playing, so long in (between rows: the row's time plus the time since)
  const es = e && AI.enemySheets[simKey(e)];
  let drawn = false;
  if (es && !es.error && d.anim >= 0 && es.anims[String(d.anim)]) {
    const f = simFrame(es, d.anim, d.at + (t - at.row[0]), !!d.loop);
    drawn = f != null && simDraw(ctx, es, f, at.x, at.y, simMirror(e, d.face));   // (simMirror: as its art faces)
    // an attack's frame boxes touching the player's body: a hit
    if (drawn && AI.lastAttack(tr, at.k) === d.anim) {
      const [pl, pt, pr, pb] = ch.box;
      for (const [hx, hy, hw, hh] of es.frames[f][6] || []) {
        const x0 = simMirror(e, d.face) ? at.x - hx - hw : at.x + hx, y0 = at.y + hy;
        if (x0 <= px + pr && px + pl <= x0 + hw && y0 <= ppos + pb && ppos + pt <= y0 + hh) {
          ctx.strokeStyle = '#ff5a6e'; ctx.lineWidth = 1; ctx.strokeRect(x0 + 0.5, y0 + 0.5, hw, hh);
          ctx.fillStyle = '#ff5a6e'; ctx.font = 'bold 11px sans-serif'; ctx.fillText('hit', px - 7, ppos + pt - 6);
        }
      }
    }
  }
  if (!drawn && es && !es.error && Object.keys(es.anims).length) {   // (nothing played yet: its first animation)
    const f = simFrame(es, Object.keys(es.anims)[0], t, true);
    drawn = f != null && simDraw(ctx, es, f, at.x, at.y, simMirror(e, d.face));
  }
  if (!drawn) simOutline(ctx, sim.box || [-8, -26, 8, 1], at.x, at.y, 'rgba(229,86,109,0.35)', '#e5566d');
  AI.drawn = { enemy: drawn ? 'sprite' : 'outline', player: pDrawn ? 'sprite' : 'outline', anim: d.anim, camX, camY };   // (for the tests)
  if (d.touch) {   // (its body touching the player's)
    const [l, tp, r, b] = sim.box || [-8, -26, 8, 1];
    ctx.strokeStyle = 'rgba(255,90,110,0.8)'; ctx.setLineDash([3, 2]); ctx.strokeRect(at.x + l + 0.5, at.y + tp + 0.5, r - l, b - tp); ctx.setLineDash([]);
  }
  // shots: a glowing marker from where it fired, along its speed and angle, for 1.5 s
  const box = sim.box || [-8, -26, 8, 1];
  for (let j = 0; j <= at.k; j++) {
    const row = tr[j], age = t - row[0];
    if (age < 0 || age > 1.5) continue;
    for (const ev of row[4] || []) {
      if (ev[0] !== 'shoot') continue;
      const face = (row[5] && row[5].face) || -1, ang = (ev[3] || 0) * Math.PI / 180, sp = (ev[2] || 0) * 60 * age;
      const frm = Array.isArray(ev[4]) ? ev[4] : null;   // (`shoot ... from X, Y`: px ahead, px down of its position)
      const x = row[1] + face * (frm ? frm[0] : (box[2] - box[0]) / 2) + face * Math.cos(ang) * sp,
        y = row[2] + (frm ? frm[1] : (box[1] + box[3]) / 2) - Math.sin(ang) * sp;
      const glow = ctx.createRadialGradient(x, y, 0, x, y, 7);
      glow.addColorStop(0, 'rgba(255,214,120,1)'); glow.addColorStop(1, 'rgba(255,140,40,0)');
      ctx.fillStyle = glow; ctx.beginPath(); ctx.arc(x, y, 7, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = 'rgba(255,214,120,0.8)'; ctx.font = '9px sans-serif'; ctx.fillText(ev[1], x + 6, y - 6);
    }
  }
  // `attack own`: the game's own projectile, which the preview can't run: a ghost marker from the frame its own code
  // makes it (the event's release, in frames), straight ahead for 1 s, labelled so (enemyai.SimHost.attack_own). It
  // leaves from where the enemy stood at the release, the way it faced then (beside its own AI a class whose own
  // attack turns it to the player first is turned so in the preview too: ATTACK_OWN's face)
  AI.ownGhost = null;   // (for the tests: the last one drawn)
  for (let j = 0; j <= at.k; j++) {
    const row = tr[j];
    for (const ev of row[4] || []) {
      if (ev[0] !== 'attack_own') continue;
      const rel = row[0] + (ev[2] || 0) / 60, age = t - rel;
      if (age < 0 || age > 1) continue;
      let r = j;   // (the trace's row at the release)
      while (r + 1 < tr.length && tr[r + 1][0] <= rel + 1e-6) r++;
      const rr = tr[r], face = (rr[5] && rr[5].face) || (row[5] && row[5].face) || -1;
      const x = rr[1] + face * ((box[2] - box[0]) / 2 + 90 * age), y = rr[2] + (box[1] + box[3]) / 2;
      ctx.globalAlpha = 0.75 * (1 - age);
      ctx.strokeStyle = '#c9b8ff'; ctx.setLineDash([2, 2]); ctx.lineWidth = 1;
      ctx.beginPath(); ctx.arc(x, y, 6, 0, Math.PI * 2); ctx.stroke(); ctx.setLineDash([]);
      ctx.fillStyle = '#c9b8ff'; ctx.font = '9px sans-serif';
      ctx.fillText(`${ev[3] || 'its projectile'} (the game's own)`, x + 8, y - 8);
      ctx.fillText('the real path only shows in the game', x + 8, y + 2);
      ctx.globalAlpha = 1;
      AI.ownGhost = { n: ev[1], name: ev[3], x, y, face };
    }
  }
  // what it says: a speech bubble over it for 1.5 s; animations and attacks as small fading words
  const head = at.y + box[1] - 8;
  let line = 0;
  for (let j = Math.max(0, at.k - 40); j <= at.k; j++) {
    for (const ev of tr[j][4] || []) {
      const age = t - tr[j][0];
      if (ev[0] === 'say' && age < 1.5) {
        ctx.font = '11px sans-serif';
        const w = ctx.measureText(ev[1]).width + 10, bx = at.x - w / 2, by = head - 20 - 18 * line++;
        ctx.globalAlpha = Math.min(1, (1.5 - age) * 3);
        ctx.fillStyle = 'rgba(240,236,224,0.95)'; ctx.strokeStyle = '#2a2e38';
        ctx.beginPath(); if (ctx.roundRect) ctx.roundRect(bx, by, w, 16, 5); else ctx.rect(bx, by, w, 16); ctx.fill(); ctx.stroke();
        ctx.fillStyle = '#1b1e25'; ctx.fillText(ev[1], bx + 5, by + 12);
        ctx.globalAlpha = 1;
      } else if ((ev[0] === 'anim' || ev[0] === 'attack') && age < 0.8 &&
        !(j && tr[j - 1][5] && tr[j - 1][5].anim === ev[1] && tr[j - 1][4].some((p) => p[0] === ev[0]))) {   // (said again each frame: once)
        ctx.globalAlpha = 1 - age / 0.8; ctx.fillStyle = ev[0] === 'attack' ? '#ff9aa6' : '#9fb4d8'; ctx.font = '9px sans-serif';
        ctx.fillText(`${ev[0]} ${ev[1]}`, at.x + box[2] + 4, head + 10 + 10 * (line++ % 3));
        ctx.globalAlpha = 1;
      }
    }
  }
  ctx.restore();
  // the label: time and state, on a dark band in the page's colours
  const st = at.row[3], name = typeof sim.states[st] === 'string' ? sim.states[st] : (sim.states[st] && sim.states[st].name) || `state ${st}`;
  const label = `${t.toFixed(1)} s · ${name}` + (d.anim >= 0 ? ` · animation ${d.anim}` : '');
  ctx.font = '12px sans-serif';
  ctx.fillStyle = 'rgba(15,17,22,0.75)'; ctx.fillRect(6, 6, ctx.measureText(label).width + 14, 20);
  ctx.fillStyle = '#d9dee7'; ctx.fillText(label, 13, 20);
}
// the last attack started at or before row k (-1: none since the last anim)
AI.lastAttack = function (tr, k) {
  for (let j = k; j >= 0; j--) {
    for (const ev of (tr[j][4] || []).slice().reverse()) {
      if (ev[0] === 'attack') return ev[1];
      if (ev[0] === 'anim') return -1;
    }
  }
  return -1;
};
requestAnimationFrame(simLoop);

// ---------------------------------------------------------------- start
(async () => {
  try {
    const r = await post('/api/enemylib/ai_presets', {});
    AI.presets = r.presets;
    AI.shots = r.shots || {};
    AI.reserved = r.reserved || [];
    AI.ownRefusals = r.own_refusals || {};   // (made from scratch: aicomp's words for what it can't do yet)
    if (S.cur && S.cur.kind === 'own') aiRender();
    // grouped: the basic behaviours, then AIs that imitate official enemies and bosses (named with the base they fit)
    const groups = [['basic', 'Basic'], ['enemy', 'Like official enemies'], ['boss', 'Like official bosses']];
    const opt = (p) => `<option value="${esc(p.id)}" title="${esc(p.title)}">${esc(p.group === 'basic' ? p.title : p.name || p.title)}</option>`;
    $('ai-preset').innerHTML = '<option value="">Start from…</option>' + groups.map(([g, label]) => {
      const list = r.presets.filter((p) => (p.group || 'basic') === g);
      return list.length ? `<optgroup label="${esc(label)}">${list.map(opt).join('')}</optgroup>` : '';
    }).join('') + r.presets.filter((p) => !groups.some(([g]) => g === (p.group || 'basic'))).map(opt).join('');
    $('ai-ref').textContent = 'Sensors: ' + r.sensors.join(', ') + '\nFunctions: ' + Object.keys(r.functions).map((f) => `${f}(${r.functions[f] > 1 ? 'a, b' : 'x'})`).join(', ') +
      '\nProjectiles (shoot "name"): ' + Object.entries(AI.shots).map(([k, v]) => `${k} (${v})`).join(', ') +
      '\nMinions: enemies can\'t call other enemies in the game; shoot "fly swarm" (Beelzebub\'s flies) or "legion body" (Legion\'s bodies), as the bosses do (the players need that DLC).' +
      '\n\nCommands:\n' + Object.entries(r.actions).map(([k, v]) => `  ${k} ${v}`).join('\n') +
      '\n\nBlocks: state NAME:  if/elif/else  while  every SECONDS:  wait SECONDS  goto STATE  stop  NAME = value' +
      '\nIndent the lines inside a block (4 spaces; Tab does it). # starts a comment.' +
      '\n\nWith "only my AI" the enemy falls and walks unless the AI says "gravity off" (then "move" goes up and down too). Bases with nothing to stand on (bats, ghosts, R. Medusa, R. Grim Reaper, R. The Count…) fly and pass through walls (patrol still turns there) until the AI says "walls on". Then walls, floors and ceilings stop them, and "gravity on" and "jump" work for them too. With "only my AI", R. Fish Man and the Fish Head are the same. The preview shows which one this is.';
  } catch (err) { /* the AI editor stays without presets */ }
  if (!document.getElementById('ai-shots')) {
    document.body.insertAdjacentHTML('beforeend', '<datalist id="ai-shots"></datalist><datalist id="ai-enemies"></datalist>');
  }
  $('ai-shots').innerHTML = Object.keys(AI.shots || {}).map((k) => `<option value="${esc(k)}">`).join('');
  try {
    const ix = await loadIndex();
    $('ai-enemies').innerHTML = (ix.enemies || []).map((e) => `<option value="${esc(e.name)}">`).join('');
  } catch (err) { /* names typed by hand then */ }
})();
// enemies.js renders the form; the AI part follows it.
const _renderForm = renderForm;
renderForm = async function () { await _renderForm(); aiRender(); };   // eslint-disable-line no-global-assign

// ---------------------------------------------------------------- the sound picker (`sound N`)
// The game's own sound effects by number and name (hodlib/gamesounds.py: the game's table of sound names and its
// SE_Presets sound bank), each with a play button (an MP3 the tools make once from the player's own game files). Insert
// puts `sound N   # NAME` on a new line under the script's cursor, with that line's indentation.
const SND = { list: null, audio: null, playing: -1 };
const SND_GROUPS = { enemy: 'Enemies', boss: 'Bosses', gimmick: 'Stage objects', player: 'Players', voice: 'Voices',
  system: 'Menus and system', other: 'Other' };
function sndInsert(n, name) {
  const t = $('ai-text');
  const v = t.value, at = t.selectionEnd || 0;
  const ls = at > 0 ? v.lastIndexOf('\n', at - 1) + 1 : 0, le = v.indexOf('\n', at) < 0 ? v.length : v.indexOf('\n', at);
  const line = v.slice(ls, le), ind = (line.match(/^\s*/) || [''])[0];
  // (under a line ending in ':' the new line goes one level deeper; on an empty line it takes its place)
  const deeper = /:\s*(#.*)?$/.test(line) ? '    ' : '';
  const text = `${ind}${deeper}sound ${n}   # ${name}`;
  const blank = !line.trim();
  t.value = blank ? v.slice(0, ls) + text + v.slice(le) : v.slice(0, le) + '\n' + text + v.slice(le);
  const end = (blank ? ls : le + 1) + text.length;
  t.focus();
  t.setSelectionRange(end, end);
  t.dispatchEvent(new Event('input'));
}
function sndPlay(n, btn) {
  if (!SND.audio) SND.audio = new Audio();
  const a = SND.audio;
  document.querySelectorAll('#snd-list button.snd-play').forEach((b) => { b.textContent = '▶'; });
  if (SND.playing === n && !a.paused) { a.pause(); SND.playing = -1; return; }
  SND.playing = n;
  a.src = `/api/enemylib/sound/${n}.mp3`;
  btn.textContent = '■';
  a.onended = () => { btn.textContent = '▶'; SND.playing = -1; };
  a.onerror = () => { btn.textContent = '✕'; btn.title = "This sound couldn't be played (its game files or ffmpeg missing)"; SND.playing = -1; };
  a.play().catch(() => { btn.textContent = '✕'; });
}
function sndRender() {
  const q = ($('snd-q').value || '').trim().toLowerCase(), g = $('snd-group').value;
  const list = (SND.list || []).filter((s) => (!g || s.group === g) &&
    (!q || s.name.toLowerCase().includes(q) || String(s.id) === q));
  $('snd-count').textContent = `${list.length} of ${(SND.list || []).length}`;
  $('snd-list').innerHTML = list.slice(0, 600).map((s) => `<li><button type="button" class="ghost small snd-play" data-n="${s.id}" ` +
    `title="Play it">▶</button> <code>${s.id}</code> <span>${esc(s.name)}</span> <span class="muted small">${esc(SND_GROUPS[s.group] || '')}</span>` +
    `<span class="grow"></span><button type="button" class="ghost small snd-ins" data-n="${s.id}" data-name="${esc(s.name)}" ` +
    `title="Put sound ${s.id} into the script under the cursor">Insert</button></li>`).join('');
}
async function sndOpen() {
  if (!$('snd-dlg')) {
    document.body.insertAdjacentHTML('beforeend', `<dialog id="snd-dlg" class="em-kitdlg">
  <form method="dialog">
    <h3>The game's sounds</h3>
    <p class="small muted">Sound effects of the game itself, by the number <code>sound N</code> plays. ▶ plays one here; Insert puts it into the script. They play in the game at the enemy's position.</p>
    <div class="em-row"><input type="search" id="snd-q" placeholder="Search a name or number (INP = Imp, ZOMBI, HARPIE...)" style="flex:1">
      <select id="snd-group"><option value="">All</option>${Object.entries(SND_GROUPS).map(([k, v]) => `<option value="${k}">${v}</option>`).join('')}</select>
      <span id="snd-count" class="small muted"></span></div>
    <ul id="snd-list" class="snd-list small"></ul>
    <menu><span class="grow"></span><button value="close">Close</button></menu>
  </form>
</dialog>`);
    const css = document.createElement('style');
    css.textContent = '#snd-list{list-style:none;margin:6px 0;padding:0;max-height:52vh;overflow:auto;min-width:min(640px,80vw)}' +
      '#snd-list li{display:flex;align-items:center;gap:6px;padding:1px 0}#snd-list code{min-width:3.2em;text-align:right}';
    document.head.appendChild(css);
    $('snd-q').addEventListener('input', sndRender);
    $('snd-group').addEventListener('change', sndRender);
    $('snd-list').addEventListener('click', (ev) => {
      const b = ev.target.closest('button');
      if (!b) return;
      if (b.classList.contains('snd-play')) sndPlay(Number(b.dataset.n), b);
      if (b.classList.contains('snd-ins')) { sndInsert(Number(b.dataset.n), b.dataset.name); $('snd-dlg').close(); }
    });
    $('snd-dlg').addEventListener('close', () => { if (SND.audio) SND.audio.pause(); });
  }
  if (!SND.list) {
    $('snd-list').innerHTML = '<li class="muted">Reading the game\'s sound bank…</li>';
    try { SND.list = (await post('/api/enemylib/sounds', {})).sounds || []; } catch (err) { SND.list = []; }
    if (!SND.list.length) $('snd-list').innerHTML = "<li class=\"muted\">The game's sound files weren't found (data/sound/SE_Presets.xsb of the game in use).</li>";
  }
  if (SND.list.length) sndRender();
  $('snd-dlg').showModal();
  $('snd-q').focus();
}
(function sndButton() {
  const ref = $('ai-ref') && $('ai-ref').closest('details');
  if (!ref || $('ai-sounds')) return;
  ref.insertAdjacentHTML('beforebegin', '<div class="em-row small"><button type="button" id="ai-sounds" class="ghost small" ' +
    'title="The game\'s own sound effects: listen and put one into the script (sound N)">Sounds…</button></div>');
  $('ai-sounds').onclick = sndOpen;
})();
