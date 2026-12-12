'use strict';
// Build a Character: "Make your own move" (docs/research/EM_TIMELINE_EDITOR_PLAN.md §12). A move is a graph of nodes
// (each one script state) and arrows (inputs from "*" = standing, walking or jumping, and cancel windows from a node),
// and each node is a timeline of tracks (animation, hit box, movement, invulnerable, events). The model is
// hodlib/bhmodel.py's; the Mod Loader checks and compiles it (/api/charbuild/custom_check -> hodlib/charmoves.py) and
// the parts file's "moves" list carries it as {"custom": {"id", "name", "model", "layout"}, "anims": {motion: anim}}.
//   CharCustom.mount(el, {anims: () => [body animation names], change: () => {}, drawAnim: (canvas, anim, t) => bool})
//   CharCustom.value() -> the custom entries; CharCustom.set(entries); CharCustom.states() (script slots they take);
//   CharCustom.refresh() (the body changed)
window.CharCustom = (function () {
  const BUTTONS = ['x', 'y', 'b', 'jump', 'rb', 'backdash'], DIRS = ['forward', 'back', 'up', 'down'];
  const WHERE = ['ground', 'air', 'any'], EVENTS = ['sound', 'voice', 'reset_attack'];
  const BTN = {x: 'X', y: 'Y', b: 'B', jump: 'Jump', rb: 'RB', backdash: 'Backdash'};
  const ROWS = [{key: 'anim', label: 'Animation'}, {key: 'hit', label: 'Hit box'}, {key: 'move', label: 'Movement'},
                {key: 'invuln', label: 'Invulnerable'}];
  const NAME_RE = /^[A-Za-z_][A-Za-z0-9_]{0,23}$/, ID_RE = /^[a-z][a-z0-9_]{0,19}$/, CUE_RE = /^[A-Za-z0-9_]{1,48}$/;
  const RESERVED = ['idle', 'fall'];
  const M = {el: null, opt: null, list: [], cur: 0, sel: null, t: 0, result: null, timer: null, playing: false, seq: 0};
  const esc = s => String(s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
  const fmt = v => (Math.round(v * 1000) / 1000).toString();
  const snap = v => Math.round(Math.round(v / 0.05) * 0.05 * 1000) / 1000;
  const q = s => M.el.querySelector(s);
  const clone = o => JSON.parse(JSON.stringify(o));

  function cur() { return M.list[M.cur] || null; }
  function model() { const c = cur(); return c ? c.model : null; }
  function nodeOf(name) { const m = model(); return m ? m.nodes.find(n => n.name === name) : null; }
  function selNode() {   // (the node whose tracks show: the selected node, a selected arrow's source, or the first)
    const m = model();
    if (!m || !m.nodes.length) return null;
    if (M.sel && M.sel.node) return nodeOf(M.sel.node) || m.nodes[0];
    if (M.sel && M.sel.edge !== undefined) { const e = m.edges[M.sel.edge]; if (e && e.from !== '*') return nodeOf(e.from); }
    return M.trackNode && nodeOf(M.trackNode) || m.nodes[0];
  }

  function inspNode() {   // (the node the node inspector edits: the selected one, or the one whose span is selected)
    const s = M.sel || {};
    return s.node || s.end ? nodeOf(s.node || s.end) : s.key ? selNode() : null;
  }
  function fixNode(n) {   // (a loaded node: every track a list, so the views can draw it)
    n.tracks = (n.tracks && typeof n.tracks === 'object' && !Array.isArray(n.tracks)) ? n.tracks : {};
    for (const k of ['anim', 'hit', 'move', 'invuln', 'events']) if (!Array.isArray(n.tracks[k])) n.tracks[k] = [];
    if (!n.end || typeof n.end !== 'object') n.end = {to: 'idle'};
    if (typeof n.length !== 'number') n.length = 0.5;
    return n;
  }
  function freeName(stem, taken) { for (let i = 1; ; i++) { const n = stem + i; if (!taken.includes(n)) return n; } }
  function newMove() {
    const ids = M.list.map(c => c.id), id = freeName('move', ids);
    return {id, name: 'Move ' + id.slice(4), anims: {}, layout: {}, model: {nodes: [fixNode({name: 'attack', length: 0.5, tracks: {
      anim: [{at: 0, len: 0.5, motion: 'attack'}], hit: [{at: 0.15, len: 0.15, ahead: 24, up: 0, hw: 16, hh: 16, power: 1}]}})],
      edges: [{from: '*', to: 'attack', on: {button: 'y', dir: 'forward'}}]}};
  }

  // ---------------------------------------------------------------------------------------------- the parts file
  function value() {
    return M.list.map(c => {
      const used = new Set(c.model.nodes.flatMap(n => n.tracks.anim.map(s => s.motion)));
      const anims = Object.fromEntries(Object.entries(c.anims || {}).filter(([k, v]) => used.has(k) && Number.isInteger(v)));
      const layout = Object.fromEntries(Object.entries(c.layout || {}).filter(([k]) => k === '*' || c.model.nodes.some(n => n.name === k)));
      const out = {custom: {id: c.id, name: c.name, model: clone(c.model)}};
      if (Object.keys(layout).length) out.custom.layout = layout;
      if (Object.keys(anims).length) out.anims = anims;
      return out;
    });
  }
  function set(list) {
    M.list = [];
    for (const e of list || []) {
      const c = e && e.custom;
      if (!c || typeof c !== 'object' || !c.model || !Array.isArray(c.model.nodes)) continue;
      const m = clone(c.model);
      m.nodes = m.nodes.filter(n => n && typeof n === 'object').map(fixNode);
      m.edges = Array.isArray(m.edges) ? m.edges.filter(x => x && typeof x === 'object') : [];
      M.list.push({id: String(c.id || freeName('move', M.list.map(x => x.id))), name: String(c.name || c.id || 'Move'), model: m,
                   anims: (e.anims && typeof e.anims === 'object' && !Array.isArray(e.anims)) ? clone(e.anims) : {},
                   layout: (c.layout && typeof c.layout === 'object' && !Array.isArray(c.layout)) ? clone(c.layout) : {}});
    }
    M.cur = 0; M.sel = null; M.t = 0; M.result = null;
    drawAll();
    schedule();
  }
  function states() { return M.list.reduce((s, c) => s + c.model.nodes.length, 0); }

  // ---------------------------------------------------------------------------------------------- the graph's data
  function inputText(on) {
    if (!on) return '?';
    const d = on.dir ? {forward: '→', back: '←', up: '↑', down: '↓'}[on.dir] + '+' : '';
    return (on.hold ? 'hold ' : '') + d + (BTN[on.button] || on.button) + (on.hold ? ' ' + on.hold + ' s' : '') +
      (on.where && on.where !== 'ground' ? ' (' + on.where + ')' : '');
  }
  function gNodes() {
    const m = model(), bad = M.result && M.result.bad || {};
    if (!m) return [];
    return [{id: '*', label: '*', start: true}].concat(m.nodes.map(n => ({id: n.name, label: n.name, bad: bad.node === n.name,
      sub: fmt(n.length) + ' s' + (n.mp ? ', ' + n.mp + ' MP' : '') + (n.air ? ', air' : '') + (n.end.to === 'idle' ? '' : '')})));
  }
  function gEdges() {
    const m = model(), bad = M.result && M.result.bad || {};
    if (!m) return [];
    const out = m.edges.map((e, i) => ({id: 'e' + i, from: e.from, to: e.to, label: inputText(e.on), bad: bad.edge === i + 1}));
    m.nodes.forEach(n => { if (n.end.to !== 'idle') out.push({id: 'end:' + n.name, from: n.name, to: n.end.to, label: 'ends', dashed: true}); });
    return out;
  }
  function gSelected() {
    if (!M.sel) return null;
    if (M.sel.node) return {node: M.sel.node};
    if (M.sel.edge !== undefined) return {edge: 'e' + M.sel.edge};
    if (M.sel.end) return {edge: 'end:' + M.sel.end};
    return null;
  }
  function gSelect(s) {
    if (!s) M.sel = null;
    else if (s.node) { M.sel = s.node === '*' ? null : {node: s.node}; if (s.node !== '*') M.trackNode = s.node; }
    else if (s.edge.startsWith('end:')) { M.sel = {end: s.edge.slice(4)}; M.trackNode = M.sel.end; }
    else M.sel = {edge: +s.edge.slice(1)};
    drawInspector(); drawTracks(); drawSpan(); drawPreview();
  }
  function gConnect(from, to) {
    const m = model();
    if (m.edges.length >= 32) return status('At most 32 arrows in one move', true);
    const e = {from, to, on: {button: 'x'}};
    if (from !== '*') { const n = nodeOf(from), at = snap(Math.max(0, n.length - 0.2)); e.window = [at, snap(Math.min(0.2, n.length - at))]; }
    m.edges.push(e);
    M.sel = {edge: m.edges.length - 1};
    changed(true);
  }

  // ---------------------------------------------------------------------------------------------- the tracks' data
  function spanText(key, s) {
    if (key === 'anim') return s.motion;
    if (key === 'hit') return 'hit x' + (s.power === undefined ? 1 : s.power);
    if (key === 'move') return [s.vx !== undefined && s.vx !== null ? 'vx ' + s.vx : '', s.vy !== undefined && s.vy !== null ? 'vy ' + s.vy : '']
      .filter(Boolean).join(' ') + (s.once ? ' once' : '');
    if (key === 'invuln') return 'invulnerable';
    if (key === 'events') return s.do === 'reset_attack' ? 'reset attack' : s.do + ' ' + (s.cue || '?');
    return '';
  }
  function windows() {
    const n = selNode(), m = model();
    if (!n) return [];
    return m.edges.map((e, i) => ({e, i})).filter(x => x.e.from === n.name && Array.isArray(x.e.window)).map(x => ({
      ref: x.i, at: +x.e.window[0], len: +x.e.window[1], label: '→ ' + x.e.to + ' on ' + inputText(x.e.on)}));
  }
  function newSpan(key, at, len) {
    const n = selNode();
    if (!n) return null;
    if (key === 'events') {
      if (n.tracks.events.length >= 16) return null;
      const e = {at, do: 'sound', cue: 'SE_SWING'};
      n.tracks.events.push(e);
      return e;
    }
    if (n.tracks[key].length >= 16) return null;
    const s = {at, len};
    if (key === 'anim') s.motion = (n.tracks.anim[0] && n.tracks.anim[0].motion) || 'attack';
    if (key === 'hit') Object.assign(s, {ahead: 24, up: 0, hw: 16, hh: 16, power: 1});
    if (key === 'move') s.vx = 120;
    n.tracks[key].push(s);
    return s;
  }

  // ---------------------------------------------------------------------------------------------- drawing
  function status(t, bad) { const s = q('[data-cc-status]'); if (s) { s.textContent = t || ''; s.className = 'small ' + (bad ? 'bad' : 'muted'); } }
  function drawAll() {
    if (!M.el) return;
    const c = cur();
    q('[data-cc-bar]').innerHTML = '<select data-cc-pick>' + M.list.map((x, i) => '<option value="' + i + '"' + (i === M.cur ? ' selected' : '') +
      '>' + esc(x.name) + '</option>').join('') + (M.list.length ? '' : '<option>(none yet)</option>') + '</select>' +
      '<button type="button" data-cc-new>New move</button>' +
      (c ? '<label>Name <input type="text" data-cc-name maxlength="40" value="' + esc(c.name) + '"></label>' +
       '<label title="a-z, 0-9 and _ (up to 20, a letter first): the move\'s id in the mod">Id <input type="text" data-cc-id maxlength="20" size="12" value="' +
       esc(c.id) + '"></label><button type="button" data-cc-addnode>Add node</button><button type="button" data-cc-del>Delete move</button>' : '') +
      '<span data-cc-status class="small muted"></span>';
    q('[data-cc-body]').classList.toggle('hidden', !c);
    M.graph.draw();
    if (!c) return;
    drawInspector(); drawTracks(); drawSpan(); drawAnims(); drawResult(); drawPreview();
  }
  function opts(list, v, none) {
    return (none !== undefined ? '<option value=""' + (v === null || v === undefined || v === '' ? ' selected' : '') + '>' + esc(none) + '</option>' : '') +
      list.map(x => { const [k, t] = Array.isArray(x) ? x : [x, x]; return '<option value="' + esc(k) + '"' + (k === v ? ' selected' : '') + '>' + esc(t) + '</option>'; }).join('');
  }
  function numIn(f, v, step, min, max, title) {
    return '<input type="number" data-f="' + f + '" step="' + step + '" min="' + min + '" max="' + max + '" value="' + esc(v === undefined || v === null ? '' : v) +
      '"' + (title ? ' title="' + esc(title) + '"' : '') + '>';
  }
  function drawInspector() {
    const el = q('[data-cc-insp]'), m = model();
    if (!m) return;
    let h = '';
    const s = M.sel || {};
    if (s.node || s.end || s.key) {
      const n = inspNode();
      if (n) h = '<div class="cb-row small"><b>Node</b><label>Name <input type="text" data-nf="name" maxlength="24" size="12" value="' + esc(n.name) + '"></label>' +
        '<label>Length (s) ' + numIn('length', n.length, 0.05, 0.05, 10).replace('data-f', 'data-nf') + '</label>' +
        '<label title="MP spent when it starts; refused below it">MP ' + numIn('mp', n.mp || 0, 1, 0, 999).replace('data-f', 'data-nf') + '</label>' +
        '<label title="Seconds before it can start again">Cooldown ' + numIn('cooldown', n.cooldown || 0, 0.05, 0, 60).replace('data-f', 'data-nf') + '</label>' +
        '<label title="An air move: the game keeps its gravity and does not land it into idle. Needed when it can start in the air"><input type="checkbox" data-nf="air"' +
        (n.air ? ' checked' : '') + '> air</label>' +
        '<label>When it ends <select data-nf="end">' + opts([['idle', 'idle (or fall in the air)']].concat(m.nodes.filter(x => x !== n).map(x => [x.name, x.name])), n.end.to) + '</select></label>' +
        '<button type="button" data-cc-delnode>Delete node</button></div>';
    } else if (s.edge !== undefined && m.edges[s.edge]) {
      const e = m.edges[s.edge], on = e.on || (e.on = {button: 'x'});
      h = '<div class="cb-row small"><b>Arrow ' + esc(e.from === '*' ? '*' : e.from) + ' → ' + esc(e.to) + '</b>' +
        '<label>Button <select data-ef="button">' + opts(BUTTONS.map(b => [b, BTN[b]]), on.button) + '</select></label>' +
        '<label>Direction <select data-ef="dir">' + opts(DIRS, on.dir || '', 'none') + '</select></label>' +
        '<label title="Fires once the button has been held this long (no direction)">Hold (s) ' + numIn('hold', on.hold || 0, 0.05, 0, 3).replace('data-f', 'data-ef') + '</label>' +
        (e.from === '*' ? '<label>Where <select data-ef="where">' + opts(WHERE, on.where || 'ground') + '</select></label>' :
          '<label title="The cancel window: the arrow fires only while ' + esc(e.from) + '\'s time is inside it">Window ' +
          numIn('wat', e.window ? e.window[0] : 0, 0.05, 0, 10).replace('data-f', 'data-ef') + ' s for ' +
          numIn('wlen', e.window ? e.window[1] : 0.2, 0.05, 0.05, 10).replace('data-f', 'data-ef') + ' s</label>') +
        '<button type="button" data-cc-deledge>Delete arrow</button></div>';
    } else {
      h = '<div class="muted small">Click a node or an arrow to edit it. Drag from a node\'s round port onto a node to add an arrow ' +
        '(from * = an input that starts the move from standing, walking or jumping; from a node = a cancel into the next node). ' +
        'Dashed arrows are "when it ends".</div>';
    }
    el.innerHTML = h;
  }
  function drawTracks() {
    const n = selNode();
    q('[data-cc-tracks-title]').textContent = n ? 'Tracks of ' + n.name + ' (' + fmt(n.length) + ' s): drag spans, drag their ends, double-click an empty place to add' : '';
    M.tracks.draw();
  }
  function drawSpan() {
    const el = q('[data-cc-span]'), s = M.sel || {};
    if (!s.key) { el.innerHTML = ''; return; }
    if (s.key === 'windows') { el.innerHTML = ''; return; }
    const x = s.item;
    let h = '<div class="cb-row small"><b>' + esc({anim: 'Animation', hit: 'Hit box', move: 'Movement', invuln: 'Invulnerable', events: 'Event'}[s.key]) + '</b>' +
      '<label>At (s) ' + numIn('at', x.at, 0.05, 0, 10) + '</label>' + (s.key === 'events' ? '' : '<label>Length (s) ' + numIn('len', x.len, 0.05, 0.05, 10) + '</label>');
    if (s.key === 'anim') h += '<label title="A name for this animation: pick which of the body\'s animations it shows below">Motion name <input type="text" data-f="motion" maxlength="24" size="12" value="' + esc(x.motion || '') + '"></label>';
    if (s.key === 'hit') h += '<label title="px ahead of the body\'s middle">Ahead ' + numIn('ahead', x.ahead, 1, -400, 400) + '</label><label title="px above the body\'s middle">Up ' +
      numIn('up', x.up, 1, -400, 400) + '</label><label title="half width (px)">Half w ' + numIn('hw', x.hw, 1, 1, 400) + '</label><label title="half height (px)">Half h ' +
      numIn('hh', x.hh, 1, 1, 400) + '</label><label title="times the weapon\'s attack">Power ' + numIn('power', x.power, 0.1, 0.1, 10) + '</label>';
    if (s.key === 'move') h += '<label title="px/s forward (by the facing at the start)">vx ' + numIn('vx', x.vx, 10, -3000, 3000) + '</label><label title="px/s, negative is up">vy ' +
      numIn('vy', x.vy, 10, -3000, 3000) + '</label><label title="Set once at the span\'s start (an impulse) instead of every frame"><input type="checkbox" data-f="once"' + (x.once ? ' checked' : '') + '> once</label>';
    if (s.key === 'events') h += '<label>Do <select data-f="do">' + opts(EVENTS.map(e => [e, {sound: 'a sound', voice: 'a voice line', reset_attack: 'end a native attack'}[e]]), x.do) + '</select></label>' +
      (x.do === 'reset_attack' ? '' : '<label title="The cue name (letters, digits and _). A cue the bank lacks is silent in game">Cue <input type="text" data-f="cue" maxlength="48" size="14" value="' + esc(x.cue || '') + '"></label>');
    h += '<button type="button" data-cc-delspan>Delete</button></div>';
    el.innerHTML = h;
  }
  function drawAnims() {
    const el = q('[data-cc-anims]'), c = cur(), anims = (M.opt.anims && M.opt.anims()) || [];
    const names = [...new Set(c.model.nodes.flatMap(n => n.tracks.anim.map(s => s.motion)))];
    el.innerHTML = names.length ? '<span class="muted">Animations:</span> ' + names.map(k => '<label>' + esc(k) + ' <select data-cc-anim="' + esc(k) + '">' +
      opts(anims.map((a, i) => [String(i), i + ' ' + a]), c.anims[k] === undefined ? '' : String(c.anims[k]), '(pick one: animation 0 until then)') + '</select></label>').join(' ') : '';
  }
  function drawResult() {
    const el = q('[data-cc-result]'), r = M.result;
    if (!r) { el.innerHTML = '<span class="muted">checking…</span>'; return; }
    if (r.error) { el.innerHTML = '<span class="bad">' + esc(r.error) + '</span>'; return; }
    el.innerHTML = '<span class="ok">OK: ' + r.states + ' script state' + (r.states === 1 ? '' : 's') + ', motions ' + esc(Object.keys(r.motions).join(', ') || 'none') +
      '</span> <details><summary class="small muted">the Lua it makes</summary><pre class="cc-lua">' + esc(r.lua) + '</pre></details>';
  }

  // the preview: the body's animation at the playhead with the hit boxes, invulnerable windows and movement on it
  function activeAt(list, t, first) {   // (as the compiled move: a span runs for at < t <= at + len; t = 0 is the first frame)
    return list.filter(s => first && s.at === 0 && t === 0 || (t > s.at && t <= s.at + s.len + 1e-6));
  }
  function drawPreview() {
    const cv = q('[data-cc-cv]'), n = selNode(), c = cur();
    if (!cv || !n) return;
    const g = cv.getContext('2d');
    g.clearRect(0, 0, cv.width, cv.height);
    const t = Math.min(M.t, n.length);
    const a = n.tracks.anim.filter(s => s.at <= t + 1e-9).sort((x, y) => y.at - x.at)[0];
    const ai = a ? c.anims[a.motion] : undefined;
    const drew = a && ai !== undefined && M.opt.drawAnim ? M.opt.drawAnim(cv, ai, t - a.at) : false;
    const z = 1.5, fx = cv.width / 2 - 30, fy = cv.height * 0.8, my = fy - 24 * z;   // (the body's middle taken as 24 px over the feet)
    g.strokeStyle = 'rgba(200,200,200,.5)';
    g.strokeRect(fx - 8 * z, my - 24 * z, 16 * z, 48 * z);
    if (!drew) { g.fillStyle = 'rgba(200,200,200,.6)'; g.font = '11px sans-serif'; g.fillText(a ? (ai === undefined ? 'pick an animation for ' + a.motion : '…') : 'no animation', 6, 14); }
    for (const s of activeAt(n.tracks.hit, t)) {
      g.fillStyle = 'rgba(230,80,80,.35)'; g.strokeStyle = '#e55';
      const x = fx + (s.ahead || 0) * z, y = my - (s.up || 0) * z, w = (s.hw || 16) * z, h = (s.hh || 16) * z;
      g.fillRect(x - w, y - h, 2 * w, 2 * h); g.strokeRect(x - w, y - h, 2 * w, 2 * h);
    }
    if (activeAt(n.tracks.invuln, t).length) { g.strokeStyle = '#db4'; g.lineWidth = 3; g.strokeRect(2, 2, cv.width - 4, cv.height - 4); g.lineWidth = 1; }
    const mv = n.tracks.move.filter(s => s.once ? (t >= s.at && t <= s.at + 0.05) : (t > s.at && t <= s.at + s.len + 1e-6));
    if (mv.length) { g.fillStyle = '#59d'; g.font = '11px sans-serif'; g.fillText(mv.map(s => spanText('move', s)).join(', '), 6, cv.height - 6); }
    const ti = q('[data-cc-t]');
    if (ti) ti.textContent = fmt(t) + ' s';
  }
  function play() {
    M.playing = !M.playing;
    q('[data-cc-play]').textContent = M.playing ? 'Stop' : 'Play';
    if (!M.playing) return;
    let last = performance.now();
    const gen = M.playGen = (M.playGen || 0) + 1;   // (Stop then Play within a frame: only the newest loop runs)
    const step = now => {
      if (!M.playing || gen !== M.playGen) return;
      const n = selNode();
      if (!n) { M.playing = false; const b = q('[data-cc-play]'); if (b) b.textContent = 'Play'; return; }
      M.t += (now - last) / 1000; last = now;
      if (M.t > n.length) M.t = 0;
      drawPreview();
      const m = q('.bh-now');
      if (m) M.tracks.draw();
      requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }

  // ---------------------------------------------------------------------------------------------- the check
  function schedule() {
    clearTimeout(M.timer);
    if (!cur()) { M.result = null; return; }
    M.timer = setTimeout(check, 300);
  }
  async function check() {
    const c = cur();
    if (!c) return;
    const seq = ++M.seq, entry = value()[M.cur];
    let r;
    try {
      const res = await fetch('/api/charbuild/custom_check', {method: 'POST', headers: {'Content-Type': 'application/json', 'X-HoD-Loader': '1'},
                                                              body: JSON.stringify(entry)});
      r = await res.json().catch(() => ({error: 'bad answer (' + res.status + ')'}));
    } catch (e) { r = {error: e.message}; }
    if (seq !== M.seq) return;   // (a newer check is on its way)
    if (r.error) {
      const nm = /node (\w+)/.exec(r.error), ed = /edge (\d+)/.exec(r.error);
      r.bad = {node: nm ? nm[1] : null, edge: ed ? +ed[1] : null};
    }
    M.result = r;
    drawResult();
    M.graph.draw();
    status(r.error ? 'not ready' : 'ready', !!r.error);
  }
  // (o: what else to redraw. The inspectors are redrawn only when asked: never under a field being typed in)
  function changed(o) {
    o = o === true ? {insp: true, span: true, anims: true} : (o || {});
    M.result = null;
    M.graph.draw();
    if (o.insp) drawInspector();
    if (o.span) drawSpan();
    if (o.anims) drawAnims();
    drawTracks(); drawPreview(); drawResult();
    schedule();
    if (M.opt.change) M.opt.change();
  }

  // ---------------------------------------------------------------------------------------------- editing
  function rename(n, to) {
    const m = model(), c = cur(), from = n.name;
    if (!NAME_RE.test(to) || RESERVED.includes(to.toLowerCase()) || m.nodes.some(x => x !== n && x.name === to))
      return status('A node name: letters, digits and _ (up to 24, not a digit first, not idle / fall, not used twice)', true), false;
    n.name = to;
    m.edges.forEach(e => { if (e.from === from) e.from = to; if (e.to === from) e.to = to; });
    m.nodes.forEach(x => { if (x.end.to === from) x.end.to = to; });
    if (c.layout[from]) { c.layout[to] = c.layout[from]; delete c.layout[from]; }
    if (M.sel && M.sel.node === from) M.sel.node = to;
    if (M.sel && M.sel.end === from) M.sel.end = to;
    if (M.trackNode === from) M.trackNode = to;
    return true;
  }
  function deleteNode(n) {
    const m = model(), c = cur();
    if (m.nodes.length <= 1) return status('A move keeps at least one node', true);
    m.nodes = m.nodes.filter(x => x !== n);
    m.edges = m.edges.filter(e => e.from !== n.name && e.to !== n.name);
    m.nodes.forEach(x => { if (x.end.to === n.name) x.end = {to: 'idle'}; });
    delete c.layout[n.name];
    M.sel = null; M.trackNode = null;
    changed(true);
  }
  function onInput(ev) {
    const t = ev.target, d = t.dataset, m = model(), c = cur();
    if (d.ccPick !== undefined) { M.cur = +t.value; M.sel = null; M.t = 0; M.result = null; M.trackNode = null; drawAll(); return schedule(); }
    if (d.ccName !== undefined) { c.name = t.value.slice(0, 40); q('[data-cc-pick] option[value="' + M.cur + '"]').textContent = c.name; return changed(); }
    if (d.ccId !== undefined) {
      const v = t.value.trim();
      if (!ID_RE.test(v) || M.list.some(x => x !== c && x.id === v)) return status('An id: a-z, 0-9 and _ (up to 20, a letter first), one per move', true);
      c.id = v; return changed();
    }
    if (d.ccAnim !== undefined) { if (t.value === '') delete c.anims[d.ccAnim]; else c.anims[d.ccAnim] = parseInt(t.value, 10); return changed(); }
    if (d.nf) {
      const n = inspNode();
      if (!n) return;
      if (d.nf === 'name') { if (ev.type !== 'change') return; if (rename(n, t.value.trim())) changed(true); else t.value = n.name; return; }
      if (d.nf === 'air') n.air = t.checked;
      else if (d.nf === 'end') n.end = {to: t.value};
      else if (t.value !== '' && Number.isFinite(+t.value)) n[d.nf] = d.nf === 'mp' ? parseInt(t.value, 10) : +t.value;
      return changed({insp: ev.type === 'change' && t.tagName === 'SELECT', anims: d.nf === 'end'});
    }
    if (d.ef) {
      const e = m.edges[M.sel.edge];
      if (!e) return;
      if (d.ef === 'button') e.on.button = t.value;
      else if (d.ef === 'dir') { if (t.value) e.on.dir = t.value; else delete e.on.dir; }
      else if (d.ef === 'where') e.on.where = t.value;
      else if (d.ef === 'hold') { if (t.value !== '' && Number.isFinite(+t.value)) { if (+t.value) e.on.hold = +t.value; else delete e.on.hold; } }
      else if (d.ef === 'wat' || d.ef === 'wlen') { if (t.value !== '' && Number.isFinite(+t.value)) { e.window = e.window || [0, 0.2]; e.window[d.ef === 'wat' ? 0 : 1] = +t.value; } }
      return changed({insp: ev.type === 'change' && t.tagName === 'SELECT'});
    }
    if (d.f && M.sel && M.sel.item) {
      const x = M.sel.item;
      if (d.f === 'once') x.once = t.checked;
      else if (d.f === 'motion' || d.f === 'cue') x[d.f] = t.value.trim();
      else if (d.f === 'do') { x.do = t.value; if (x.do === 'reset_attack') delete x.cue; else if (!x.cue) x.cue = 'SE_SWING'; drawSpan(); }
      else if (t.value === '') { if (d.f === 'vx' || d.f === 'vy') delete x[d.f]; }
      else if (Number.isFinite(+t.value)) x[d.f] = +t.value;
      return changed({anims: d.f === 'motion' && ev.type === 'change'});
    }
  }
  function onClick(ev) {
    const t = ev.target, d = t.dataset || {}, m = model(), c = cur();
    if (d.ccNew !== undefined) {
      if (M.list.length >= 8) return status('At most 8 moves of your own', true);
      M.list.push(newMove()); M.cur = M.list.length - 1; M.sel = null; M.trackNode = null; M.t = 0;
      drawAll(); schedule(); if (M.opt.change) M.opt.change(); return;
    }
    if (d.ccDel !== undefined) {
      M.list.splice(M.cur, 1); M.cur = Math.max(0, M.cur - 1); M.sel = null; M.trackNode = null; M.result = null;
      drawAll(); schedule(); if (M.opt.change) M.opt.change(); return;
    }
    if (d.ccAddnode !== undefined) {
      if (m.nodes.length >= 12) return status('At most 12 nodes in one move', true);
      const name = freeName('node', m.nodes.map(n => n.name));
      m.nodes.push(fixNode({name, length: 0.4, tracks: {anim: [{at: 0, len: 0.4, motion: (m.nodes[0].tracks.anim[0] || {}).motion || 'attack'}]}}));
      M.sel = {node: name}; M.trackNode = name;
      return changed(true);
    }
    if (d.ccDelnode !== undefined) { const n = inspNode(); return n && deleteNode(n); }
    if (d.ccDeledge !== undefined) { m.edges.splice(M.sel.edge, 1); M.sel = null; return changed(true); }
    if (d.ccDelspan !== undefined) {
      const n = selNode(), k = M.sel.key;
      const list = k === 'events' ? n.tracks.events : n.tracks[k];
      const i = list.indexOf(M.sel.item);
      if (i >= 0) list.splice(i, 1);
      M.sel = null;
      return changed(true);
    }
    if (d.ccPlay !== undefined) return play();
  }

  function refresh() { if (M.el && cur()) { drawAnims(); drawPreview(); } }

  function mount(el, opt) {
    M.el = el;
    M.opt = opt || {};
    el.innerHTML = '<div class="cb-row small" data-cc-bar></div><div data-cc-body class="hidden">' +
      '<div class="cc-graph" data-cc-graph></div><div data-cc-insp class="cc-insp"></div>' +
      '<div class="small muted" data-cc-tracks-title style="margin-top:6px"></div><div data-cc-tracks></div><div data-cc-span></div>' +
      '<div class="cb-row small" data-cc-anims></div>' +
      '<div class="cb-row small"><canvas data-cc-cv width="240" height="180" class="cc-cv"></canvas><div><button type="button" data-cc-play>Play</button> ' +
      '<span data-cc-t class="small"></span><div class="muted small">Click or drag the ruler to look at a moment.<br>The hit box is drawn from the<br>body\'s middle (about 24 px over the feet).</div></div></div>' +
      '<div class="small" data-cc-result></div></div>';
    if (!document.getElementById('cc-css')) {
      const st = document.createElement('style');
      st.id = 'cc-css';
      st.textContent = '.cc-cv{background:var(--stage,#000);border:1px solid var(--border,#555);image-rendering:pixelated}.cc-insp{margin:6px 0}' +
        '.cc-lua{max-height:260px;overflow:auto;font-size:11px;background:var(--bg,#111);padding:6px;border:1px solid var(--border,#555)}';
      document.head.appendChild(st);
    }
    M.graph = BhGraph.mount(q('[data-cc-graph]'), {nodes: gNodes, edges: gEdges, selected: gSelected, select: gSelect, connect: gConnect,
      pos: id => { const c = cur(), p = c && c.layout[id]; return Array.isArray(p) && p.length === 2 ? p : null; },
      setPos: (id, x, y) => { cur().layout[id] = [x, y]; if (M.opt.change) M.opt.change(); }});
    M.tracks = BhTracks.mount(q('[data-cc-tracks]'), {node: selNode, rows: ROWS, windows, newSpan, text: spanText,
      setWindow: (i, at, len) => { model().edges[i].window = [at, len]; },
      select: s => { M.sel = s.key === 'windows' ? {edge: s.item} : s; drawInspector(); drawSpan(); M.graph.draw(); },
      selected: () => M.sel && M.sel.key ? M.sel : (M.sel && M.sel.edge !== undefined ? {key: 'windows', item: M.sel.edge} : null),
      change: () => changed({span: true}), time: t => { M.t = t; drawPreview(); }, now: () => M.t});
    el.addEventListener('change', onInput);
    el.addEventListener('input', ev => { if (ev.target.type !== 'checkbox' && ev.target.tagName !== 'SELECT') onInput(ev); });
    el.addEventListener('click', onClick);
    drawAll();
  }

  return {mount, value, set, states, refresh, check, _M: M};
})();
