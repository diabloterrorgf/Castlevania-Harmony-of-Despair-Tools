'use strict';
// The Enemy Maker's Timeline tab (after enemies_ai.js; server: hodlib/enemytimeline.py through enemyai.to_script, and
// /api/enemylib/ai_timeline to read a script back). docs/research/EM_TIMELINE_EDITOR_PLAN.md is the design.
// ai = {mode, level: "timeline", timeline: {phases: [{name, when?, lanes: [{name, blocks: [block], end}]}]}}: each lane
// is a row of blocks played left to right (a block's width is its time), then its end (start over, go to a lane, pick
// one at random); later phases start by their condition, between blocks. The timeline is turned into HoD Script on the
// server like the Rules and State machine tabs, so the AI check, the preview and the game run that script unchanged.
const TL = { phase: 0, sel: null, zoom: 60, drag: null, ro: null, now: '', map: null, mapFor: '', owner: null, graph: false, gpos: {} };

const TL_KINDS = [
  ['move', 'Move', 'Walk, fly or stand: for a time, until something, or as a setting that stays'],
  ['wait', 'Wait', 'Do nothing new for a time (or a random time)'],
  ['windup', 'Wind-up', 'Play an animation before an attack'],
  ['attack', 'Attack', 'An attack animation (its hit boxes hurt), with shots, sounds or a voice at times in it'],
  ['cooldown', 'Cooldown', 'Stand still for a time after an attack'],
  ['jump', 'Jump', 'Jump, and wait for the landing'],
  ['face', 'Face', 'Turn to the player, away, left or right'],
  ['turn', 'Turn', 'Turn around'],
  ['shoot', 'Shoot', 'Fire a projectile'],
  ['sound', 'Sound', 'Play a sound (the game\'s, by number, or its own, by name)'],
  ['voice', 'Voice', 'Say one of the game\'s voice lines (VX_ name)'],
  ['effect', 'Effect', 'Show a small particle effect'],
  ['say', 'Say', 'A speech bubble in the preview (a log line in the game)'],
  ['set', 'Setting', 'Gravity, walls, harmless, stay within, its own attack, its own state'],
  ['goto_if', 'If → lane', 'Go to another lane when a condition holds (else go on)'],
  ['goto_chance', 'Chance → lane', 'Go to another lane with some chance (else go on)'],
];
const TL_NAME = Object.fromEntries(TL_KINDS.map(([k, n]) => [k, n]));
const TL_EVENTS = [['shoot', 'shoot'], ['sound', 'sound'], ['voice', 'voice'], ['effect', 'effect'], ['say', 'say']];
const TL_SETS = [['walls', 'walls'], ['gravity', 'gravity'], ['harmless', 'harmless'], ['leash', 'stay within (px of its start)'],
  ['attack_own', 'its own attack (base-game enemies)'], ['own_state', 'its own state (some DLC bosses)']];
const TL_SNAP = 0.05, TL_MIN_W = 34;

const tlWho = () => (S.cur ? S.cur.id : null);   // (the enemy the tab's view state belongs to)
function tlEmpty() { return { phases: [{ name: 'phase1', lanes: [{ name: 'main', blocks: [], end: { to: 'loop' } }] }] }; }
function tlOf() {
  const ai = aiOf();
  if (!ai.timeline || typeof ai.timeline !== 'object' || !Array.isArray(ai.timeline.phases) || !ai.timeline.phases.length) ai.timeline = tlEmpty();
  for (const p of ai.timeline.phases) {
    if (!Array.isArray(p.lanes) || !p.lanes.length) p.lanes = [{ name: tlFreeName('lane'), blocks: [], end: { to: 'loop' } }];
    for (const l of p.lanes) { if (!Array.isArray(l.blocks)) l.blocks = []; l.blocks = l.blocks.filter((b) => b && typeof b === 'object'); }
  }
  if (TL.phase >= ai.timeline.phases.length) TL.phase = 0;
  return ai.timeline;
}
function tlLanes() { return (aiOf().timeline || tlEmpty()).phases.flatMap((p) => p.lanes || []); }
function tlFreeName(stem) {
  const used = new Set(tlLanes().map((l) => l.name).concat((aiOf().timeline || { phases: [] }).phases.map((p) => p.name)));
  let n = 2;
  while (used.has(stem + n)) n++;
  return stem + n;
}
function tlDefault(kind, lane) {
  const shot = Object.keys(AI.shots || {})[0] || 'fireball', own = typeof aiOwnShots === 'function' ? aiOwnShots() : [];
  return Object.assign({ kind }, {
    move: { mode: 'toward', speed: 1, seconds: 1 }, wait: { seconds: 1 }, windup: { anim: 1, seconds: 0.5, face: true },
    attack: { anim: 2, seconds: 1 }, cooldown: { seconds: 1 }, jump: { height: 48, land: true, max: 3 }, face: { to: 'player' },
    turn: {}, shoot: { name: (cur() && cur().kind === 'own' ? own[0] : shot) || shot, speed: 3, angle: 0 }, sound: { n: 1 },
    voice: { name: 'VX_PROS_ATK' }, effect: { n: 2 }, say: { text: 'hello' }, set: { what: 'walls', on: true },
    goto_if: { when: { what: 'player_distance', op: '<', value: 120 }, lane }, goto_chance: { percent: 50, lane },
  }[kind] || {});
}
// how long a block runs (its width): a fixed time, or the longest an "until" waits ("up to"); 0 for instant blocks
function tlDur(b) {
  const n = (v, d) => (Number.isFinite(+v) && v !== null && v !== '' ? +v : d);
  switch (b.kind) {
    case 'move': return b.until ? n(b.max, 5) : b.seconds != null ? n(b.seconds, 0) : 0;
    case 'wait': return b.to != null ? n(b.to, 1) : n(b.seconds, 1);
    case 'windup': case 'attack': return b.until_done ? n(b.max, 5) : n(b.seconds, 1);
    case 'cooldown': return n(b.seconds, 1);
    case 'jump': return b.land ? n(b.max, 5) : 0;
    default: return 0;
  }
}
const tlUpTo = (b) => !!((b.kind === 'move' && b.until) || ((b.kind === 'windup' || b.kind === 'attack') && b.until_done) ||
  (b.kind === 'jump' && b.land) || (b.kind === 'wait' && b.to != null));
const tlTimed = (b) => ['move', 'wait', 'windup', 'attack', 'cooldown'].includes(b.kind) || (b.kind === 'jump' && b.land);
const tlBase = (p, l, b) => `timeline.phases.${p}.lanes.${l}` + (b === undefined ? '' : `.blocks.${b}`);
const fmtS = (v) => (Math.round(v * 100) / 100).toString();

function tlText(b) {   // a block's short caption
  const c = (x) => (x && x.what ? (CONDS.find((k) => k[0] === x.what) || [, x.what])[1] + (x.what === 'always' ? '' : ` ${x.op || '<'} ${x.value ?? 0}`) : '');
  switch (b.kind) {
    case 'move': return (MOVES_UI.find((m) => m[0] === b.mode) || [, b.mode])[1] + (b.until ? ` until ${c(b.until)}` : b.seconds == null ? ' (stays on)' : '');
    case 'wait': return b.to != null ? `wait ${fmtS(+b.seconds || 0)}-${fmtS(+b.to)} s` : `wait ${fmtS(+b.seconds || 0)} s`;
    case 'windup': return `wind-up: anim ${b.anim ?? 1}` + (b.until_done ? ' to its end' : '');
    case 'attack': return `attack ${b.anim ?? 1}` + ((b.events || []).length ? ` + ${b.events.map((e) => e.do).join(', ')}` : '') + (b.until_done ? ' to its end' : '');
    case 'cooldown': return `cooldown ${fmtS(+b.seconds || 0)} s`;
    case 'jump': return `jump ${b.height ?? 48}` + (b.land ? ', land' : '');
    case 'face': return `face ${b.to || 'player'}`;
    case 'shoot': return `shoot ${b.name || ''}`;
    case 'sound': return `sound ${b.name || b.n || 0}`;
    case 'voice': return `voice ${b.name || ''}`;
    case 'effect': return `effect ${b.n ?? 0}`;
    case 'say': return `say "${b.text || ''}"`;
    case 'set': return `${b.what || ''} ${['gravity', 'walls', 'harmless'].includes(b.what) ? (b.on === false ? 'off' : 'on') : b.value ?? b.n ?? ''}`;
    case 'goto_if': return `if ${c(b.when)} → ${b.lane || '?'}`;
    case 'goto_chance': return `${b.percent ?? 50} % → ${b.lane || '?'}`;
    default: return b.kind || '?';
  }
}

// ---------------------------------------------------------------- rendering
function tlRender(own) {
  const ai = aiOf(), box = $('ai-timeline');
  if (TL.owner !== tlWho()) { TL.owner = tlWho(); TL.ro = null; TL.sel = null; TL.phase = 0; TL.drag = null; TL.gpos = {}; }   // (another enemy: its own view)
  if (TL.ro && (ai.level !== 'script' || TL.ro.script !== ai.script)) TL.ro = null;   // (the read-only view belongs to the script it was made for)
  const ro = own && ai.level === 'script' && TL.ro;   // (a script the timeline can't show: read-only view, script stays in force)
  const show = own && (ai.level === 'timeline' || !!ro);
  box.classList.toggle('hidden', !show);
  if (ro) { $('ai-script').classList.add('hidden'); for (const b of $('ai-tabs').querySelectorAll('button')) b.classList.toggle('on', b.dataset.level === 'timeline'); }
  if (!show) { box.innerHTML = ''; return; }   // (nothing of another enemy's view left behind)
  const tl = ro ? (ai.timeline && Array.isArray(ai.timeline.phases) ? ai.timeline : null) : tlOf();
  const p = tl ? Math.min(TL.phase, tl.phases.length - 1) : 0, ph = tl && tl.phases[p];
  let h = '';
  if (ro) {
    h += `<div class="tl-ro"><p>${esc(TL.ro.note)}</p><div class="em-row"><button type="button" class="small" data-act="ro-script">Edit it as a script</button>` +
      (tl ? '<button type="button" class="ghost small" data-act="ro-back" title="Drop the script changes and show the timeline you had">Go back to the timeline you had</button>' : '') +
      '</div></div>';
    if (!tl) { box.innerHTML = h; return; }
  }
  h += `<div class="tl-wrap${ro ? ' tl-readonly' : ''}">`;
  h += '<div class="em-row tl-bar"><span class="em-tabs tl-phases">' + tl.phases.map((x, i) =>
    `<button type="button" data-act="phase" data-i="${i}" class="${i === p ? 'on' : ''}" title="${i ? 'Starts when its condition holds (checked between blocks)' : 'Where it starts'}">${esc(x.name || 'phase')}</button>`).join('') +
    '</span><button type="button" class="ghost tiny" data-act="add-phase" title="A later phase: it starts when its condition holds, at the end of the block that is running">+ phase</button>' +
    `<button type="button" class="ghost tiny${TL.graph ? ' on' : ''}" data-act="graph" title="Show the lanes as a graph: arrows are the If / Chance blocks (solid) and the lane ends (dashed). Drag from a lane's round port onto a lane to add an If → lane block">Graph</button>` +
    '<span class="grow"></span><span class="muted small" id="tl-now"></span>' +
    '<button type="button" class="ghost tiny" data-act="zoom-out" title="Zoom out">−</button><button type="button" class="ghost tiny" data-act="zoom-in" title="Zoom in">+</button></div>';
  h += `<div class="em-row small tl-phase">Phase <input value="${esc(ph.name || '')}" data-pname="${p}" size="10" title="Its name (letters, digits, _)">` +
    (p ? ` starts when ${tlCond(ph.when, `timeline.phases.${p}.when`, true)} <span class="muted">(checked between blocks: the block running ends first)</span>` +
      ` <button type="button" class="ghost tiny" data-act="del-phase" title="Remove this phase and its lanes">×</button>` : ' <span class="muted">(it starts here)</span>') + '</div>';
  h += '<div class="tl-palette">' + TL_KINDS.map(([k, n, t]) => `<span class="tl-chip k-${k}" data-kind="${k}" title="${esc(t)}: drag it onto a lane, or click it to add it at the end of the chosen lane">${esc(n)}</span>`).join('') + '</div>';
  if (TL.graph) h += '<div id="tl-graph"></div>';
  h += `<div class="tl-lanes" id="tl-lanes">${tlLanesHTML(tl, p)}</div>`;
  h += '<div class="em-row"><button type="button" class="ghost small" data-act="add-lane" title="Another attack pattern in this phase (its own row)">+ lane</button>' +
    '<span class="muted small">Drag blocks along a lane or onto another one; drag a block\'s right edge to change its time (Shift: no snapping); Delete removes the chosen block.</span></div>';
  h += `<div class="tl-insp" id="tl-insp">${tlInspHTML(tl, p)}</div></div>`;
  box.innerHTML = h;
  if (TL.graph && window.BhGraph) tlGraph(tl, p, !!ro);
  tlMarkNow(true);
}
// The graph view of a phase (bh_graph.js; plan §12.1): lanes as nodes, the If / Chance blocks as arrows (solid) and
// the lane ends as dashed arrows. No data of its own: an arrow is its block (clicking it picks the block), and a drag
// from a lane's port onto a lane adds an If → lane block at the lane's end. Node places live only in this view.
function tlGraph(tl, p, ro) {
  const lanes = tl.phases[p].lanes, at = (name) => lanes.findIndex((l) => l.name === name);
  const condText = (c) => c ? `${c.what || '?'} ${c.op || ''} ${c.value ?? ''}`.trim() : '?';
  TL.gview = BhGraph.mount($('tl-graph'), {
    readonly: ro,
    nodes: () => [{ id: '*', label: p ? 'phase' : 'start', start: true }].concat(lanes.map((l, j) => ({ id: 'l' + j, label: l.name || '?',
      sub: (l.blocks || []).length + ' block' + ((l.blocks || []).length === 1 ? '' : 's') }))),
    edges: () => {
      const out = [{ id: 'start', from: '*', to: 'l0', dashed: true }];
      lanes.forEach((l, j) => {
        (l.blocks || []).forEach((b, k) => {
          const t = at(b.lane);
          if ((b.kind === 'goto_if' || b.kind === 'goto_chance') && t >= 0)
            out.push({ id: `b:${j}:${k}`, from: 'l' + j, to: 'l' + t, label: b.kind === 'goto_if' ? 'if ' + condText(b.when) : (b.percent ?? '?') + '%' });
        });
        const e = l.end && typeof l.end === 'object' ? l.end : { to: 'loop' };
        if (e.to === 'lane' && at(e.lane) >= 0) out.push({ id: `end:${j}`, from: 'l' + j, to: 'l' + at(e.lane), dashed: true, label: 'then' });
        else if (e.to === 'random') (e.choices || []).forEach((c, i) => { if (at(c.lane) >= 0) out.push({ id: `end:${j}:${i}`, from: 'l' + j, to: 'l' + at(c.lane), dashed: true, label: 'w ' + (c.weight ?? 1) }); });
        else if (e.to !== 'lane') out.push({ id: `end:${j}`, from: 'l' + j, to: 'l' + j, dashed: true, label: 'start over' });
      });
      return out;
    },
    pos: (id) => TL.gpos[p + ':' + id] || null,
    setPos: (id, x, y) => { TL.gpos[p + ':' + id] = [x, y]; },
    selected: () => (TL.sel && TL.sel.p === p ? { edge: `b:${TL.sel.l}:${TL.sel.b}` } : null),
    select: (s) => {
      if (ro) return;   // (read-only: no block is picked, as in the lanes)
      if (s && s.edge && s.edge.startsWith('b:')) { const [, l, b] = s.edge.split(':').map(Number); TL.sel = { p, l, b }; }
      else TL.sel = null;
      tlRender(true);
    },
    connect: (from, to) => {
      if (ro || from === '*') return;
      const l = lanes[+from.slice(1)], t = lanes[+to.slice(1)];
      if (!l || !t) return;
      l.blocks = l.blocks || [];
      if (l.blocks.length >= 64) return status('A lane holds at most 64 blocks', true);
      l.blocks.push(tlDefault('goto_if', t.name));
      TL.sel = { p, l: +from.slice(1), b: l.blocks.length - 1 };
      tlChanged(true);
    },
  });
}
function tlLanesHTML(tl, p) {
  const ph = tl.phases[p], lanes = ph.lanes, z = TL.zoom;
  const longest = Math.max(8, ...lanes.map((l) => (l.blocks || []).reduce((s, b) => s + tlDur(b), 0) + 2));
  let ruler = '<div class="tl-row tl-ruler-row"><div class="tl-head"></div><div class="tl-ruler" style="width:' + Math.ceil(longest * z) + 'px">';
  const step = z >= 90 ? 0.5 : z >= 30 ? 1 : 2;
  for (let s = 0; s <= longest; s += step) ruler += `<span style="left:${s * z}px">${fmtS(s)} s</span>`;
  ruler += '</div></div>';
  return ruler + lanes.map((l, j) => {
    const blocks = (l.blocks || []).map((b, k) => {
      const w = Math.max(TL_MIN_W, tlDur(b) * z), on = TL.sel && TL.sel.p === p && TL.sel.l === j && TL.sel.b === k;
      return `<div class="tl-block k-${esc(b.kind)}${on ? ' sel' : ''}${tlUpTo(b) ? ' upto' : ''}${tlTimed(b) ? '' : ' instant'}" data-l="${j}" data-b="${k}" style="width:${w}px" ` +
        `title="${esc((TL_NAME[b.kind] || b.kind) + ': ' + tlText(b) + (tlTimed(b) ? `, ${tlUpTo(b) ? 'up to ' : ''}${fmtS(tlDur(b))} s` : ''))}">` +
        `<span class="tl-k">${esc(b.label || TL_NAME[b.kind] || b.kind)}</span><span class="tl-t">${esc(tlText(b))}</span>` +
        (tlTimed(b) ? '<span class="tl-grip" title="Drag to change its time"></span>' : '') + '</div>';
    }).join('');
    return `<div class="tl-row" data-l="${j}"><div class="tl-head">${j === 0 ? '▶ ' : ''}<input value="${esc(l.name || '')}" data-lname="${j}" size="9" title="The lane's name (letters, digits, _)">` +
      (lanes.length > 1 ? `<button type="button" class="ghost tiny" data-act="del-lane" data-l="${j}" title="Remove this lane">×</button>` : '') + '</div>' +
      `<div class="tl-track" data-l="${j}">${blocks}<div class="tl-end">${tlEndHTML(l, j, p, lanes)}</div></div></div>`;
  }).join('');
}
function tlEndHTML(l, j, p, lanes) {
  const e = l.end && typeof l.end === 'object' ? l.end : { to: 'loop' }, base = tlBase(p, j) + '.end', names = lanes.map((x) => [x.name, x.name]);
  let h = sel([['loop', 'then start over'], ['lane', 'then go to'], ['random', 'then pick at random']], e.to || 'loop', `data-end="${j}" title="What it does after its last block"`);
  if (e.to === 'lane') h += sel(names, e.lane, `data-path="${base}.lane"`);
  if (e.to === 'random') {
    h += (e.choices || []).map((c, i) => `<span class="tl-way">${sel(names, c.lane, `data-path="${base}.choices.${i}.lane"`)}` +
      numIn(c.weight ?? 1, `data-path="${base}.choices.${i}.weight" min="0" title="Its weight (how often, against the others)" class="tl-n"`, 1) +
      ((e.choices || []).length > 2 ? `<button type="button" class="ghost tiny" data-act="del-way" data-l="${j}" data-i="${i}">×</button>` : '') + '</span>').join('') +
      ((e.choices || []).length < 6 ? `<button type="button" class="ghost tiny" data-act="add-way" data-l="${j}">+ way</button>` : '');
  }
  return h;
}
// a condition: the Rules tab's list (phases: not "always" or "seconds in this state", which start again at every lane)
function tlCond(c, path, phase) {
  c = c || { what: 'player_distance', op: '<', value: 120 };
  const list = phase ? CONDS.filter(([k]) => k !== 'always' && k !== 'time_in_state') : CONDS;
  return sel(list, c.what, `data-path="${path}.what"`) + (c.what === 'always' ? '' :
    sel(OPS_UI.map((o) => [o, o]), c.op || '<', `data-path="${path}.op"`) + numIn(c.value ?? 0, `data-path="${path}.value" class="tl-n"`));
}
const tlNum = (v, path, step, extra) => numIn(v ?? 0, `data-path="${path}" class="tl-n" ${extra || ''}`, step);
const tlChk = (v, path, label, title) => `<label title="${esc(title || '')}"><input type="checkbox" data-path="${path}" data-check="1"${v ? ' checked' : ''}> ${esc(label)}</label>`;
function tlEventFields(e, path) {   // an instant action's fields (a block of its own or an attack's timed action)
  const d = e.kind || e.do;
  if (d === 'shoot') {
    const list = cur() && cur().kind === 'own' ? 'ai-own-shots' : 'ai-shots';
    return `<input list="${list}" value="${esc(e.name || '')}" data-path="${path}.name" size="12" placeholder="projectile"> speed ${tlNum(e.speed ?? 3, path + '.speed', 0.1)} angle ${tlNum(e.angle ?? 0, path + '.angle', 5)}` +
      ` from <input type="number" step="1" value="${esc(e.from ? e.from[0] : '')}" data-path="${path}.from.0" data-pair="${path}.from" class="tl-n" placeholder="ahead" title="Where it starts: px ahead (empty: its body's front)">` +
      `<input type="number" step="1" value="${esc(e.from ? e.from[1] : '')}" data-path="${path}.from.1" data-pair="${path}.from" class="tl-n" placeholder="down" title="px below its position (negative: above)">`;
  }
  if (d === 'sound') return `game sound ${tlNum(e.n ?? 0, path + '.n', 1, 'min="0"')} or its own <input value="${esc(e.name || '')}" data-path="${path}.name" data-opt="1" size="10" placeholder="(its own name)" title="One of its own sounds, by its name in its Sounds list (empty: the game's sound number)">`;
  if (d === 'voice') return `<input value="${esc(e.name || '')}" data-path="${path}.name" size="16" placeholder="VX_..." title="A game voice line, by its VX_ name (e.g. VX_PROS_ATK)">`;
  if (d === 'effect') return `effect ${tlNum(e.n ?? 0, path + '.n', 1, 'min="0"')} at <input type="number" step="1" value="${esc(e.pos ? e.pos[0] : '')}" data-path="${path}.pos.0" data-pair="${path}.pos" class="tl-n" placeholder="ahead">` +
    `<input type="number" step="1" value="${esc(e.pos ? e.pos[1] : '')}" data-path="${path}.pos.1" data-pair="${path}.pos" class="tl-n" placeholder="down">`;
  if (d === 'say') return `<input value="${esc(e.text || '')}" data-path="${path}.text" size="24" maxlength="63">`;
  return '';
}
function tlInspHTML(tl, p) {
  const s = TL.sel;
  const lane = s && s.p === p && tl.phases[p].lanes[s.l], b = lane && lane.blocks[s.b];
  if (!b) return '<p class="muted small">Click a block to change it.</p>';
  const path = tlBase(p, s.l, s.b), names = tl.phases[p].lanes.map((x) => [x.name, x.name]);
  let f = '';
  const timing = (opts, cur) => sel(opts, cur, `data-timing="${path}"`);
  switch (b.kind) {
    case 'move':
      f += sel(MOVES_UI, b.mode || 'toward', `data-path="${path}.mode"`) + (b.mode && b.mode !== 'stop' ? ' speed ' + tlNum(b.speed ?? (b.mode === 'path' ? 0 : 1), path + '.speed', 0.1, 'min="0"') : '') +
        ' ' + timing([['set', 'as a setting (stays on)'], ['for', 'for'], ['until', 'until']], b.until ? 'until' : b.seconds != null ? 'for' : 'set');
      if (b.until) f += ' ' + tlCond(b.until, path + '.until') + ', at most ' + tlNum(b.max ?? 5, path + '.max', 0.5, 'min="0.05" max="60"') + ' s';
      else if (b.seconds != null) f += ' ' + tlNum(b.seconds, path + '.seconds', 0.1, 'min="0"') + ' s';
      break;
    case 'wait':
      f += tlNum(b.seconds ?? 1, path + '.seconds', 0.1, 'min="0"') + ' s, or a random time up to ' +
        `<input type="number" step="0.1" min="0" value="${esc(b.to ?? '')}" data-path="${path}.to" data-opt="1" class="tl-n" placeholder="(fixed)"> s`;
      break;
    case 'windup': case 'attack':
      f += `animation ${tlNum(b.anim ?? 1, path + '.anim', 1, 'min="0"')} ` + tlChk(b.face, path + '.face', 'face the player first') + ' ' +
        timing([['for', 'for'], ['done', 'until its animation ends']], b.until_done ? 'done' : 'for');
      f += b.until_done ? ', at most ' + tlNum(b.max ?? 5, path + '.max', 0.5, 'min="0.05" max="60"') + ' s' : ' ' + tlNum(b.seconds ?? 1, path + '.seconds', 0.1, 'min="0"') + ' s';
      if (b.kind === 'attack') {
        f += '<div class="tl-events"><b>At times in it</b> ' + (b.events || []).map((e, i) => `<div class="tl-ev">at ${tlNum(e.at ?? 0, `${path}.events.${i}.at`, 0.05, 'min="0"')} s ` +
          sel(TL_EVENTS, e.do || 'sound', `data-evkind="${path}.events.${i}"`) + ' ' + tlEventFields(e, `${path}.events.${i}`) +
          ` <button type="button" class="ghost tiny" data-act="del-ev" data-i="${i}" title="Remove">×</button></div>`).join('') +
          '<button type="button" class="ghost tiny" data-act="add-ev" title="A shot, sound, voice or effect at a time in this attack">+ at a time</button></div>';
      }
      break;
    case 'cooldown':
      f += tlNum(b.seconds ?? 1, path + '.seconds', 0.1, 'min="0"') + ' s ' + tlChk(b.stop !== false, path + '.stop', 'stand still', 'move stop first');
      break;
    case 'face': f += sel([['player', 'the player'], ['away', 'away from the player'], ['left', 'left'], ['right', 'right']], b.to || 'player', `data-path="${path}.to"`); break;
    case 'jump':
      f += tlNum(b.height ?? 48, path + '.height', 8, 'min="0" max="1700"') + ' px ' + tlChk(b.land, path + '.land', 'wait for the landing') +
        (b.land ? ', at most ' + tlNum(b.max ?? 5, path + '.max', 0.5, 'min="0.05" max="60"') + ' s' : '');
      break;
    case 'shoot': case 'sound': case 'voice': case 'effect': case 'say': f += tlEventFields(b, path); break;
    case 'set':
      f += sel(TL_SETS, b.what || 'walls', `data-path="${path}.what"`) + ' ';
      if (['gravity', 'walls', 'harmless'].includes(b.what || 'walls')) f += sel([['1', 'on'], ['0', 'off']], b.on === false ? '0' : '1', `data-path="${path}.on" data-bool="1"`);
      else if (b.what === 'leash') f += tlNum(b.value ?? 200, path + '.value', 16, 'min="0"') + ' px';
      else if (b.what === 'attack_own') f += tlNum(b.n ?? 1, path + '.n', 1, 'min="1" max="4"');
      else f += tlNum(b.n ?? 1, path + '.n', 1, 'min="0"') + ` column <input type="number" step="1" min="0" value="${esc(b.column ?? '')}" data-path="${path}.column" data-opt="1" class="tl-n" placeholder="(its own)">`;
      break;
    case 'goto_if': f += 'when ' + tlCond(b.when, path + '.when') + ' go to ' + sel(names, b.lane, `data-path="${path}.lane"`); break;
    case 'goto_chance': f += tlNum(b.percent ?? 50, path + '.percent', 5, 'min="0" max="100"') + ' % chance: go to ' + sel(names, b.lane, `data-path="${path}.lane"`); break;
    default: break;
  }
  const notes = { move: b.until ? ' Phase conditions are checked when it ends, so "at most" is also the longest a phase change waits.' : '',
    windup: ' Animation numbers are its base\'s (the Look preview lists them).', attack: ' On DLC copies its touch box hurts for 0.6 s; on base-game copies the frames\' own hit boxes do.' };
  return `<div class="em-row small"><b>${esc(TL_NAME[b.kind] || b.kind)}</b> ${f}</div>` +
    `<div class="em-row small">Label <input value="${esc(b.label || '')}" data-path="${path}.label" data-opt="1" size="16" maxlength="40" placeholder="(its kind)">` +
    `<span class="grow"></span><button type="button" class="ghost tiny" data-act="del-block" title="Remove this block (Delete)">Remove block</button></div>` +
    (notes[b.kind] ? `<p class="muted small">${esc(notes[b.kind].trim())}</p>` : '');
}
function tlRerenderLanes() {   // (while typing a number: the blocks' widths and captions, focus kept in the inspector)
  const tl = aiOf().timeline;
  if (tl && $('tl-lanes')) $('tl-lanes').innerHTML = tlLanesHTML(tl, TL.phase);
  if (TL.graph && TL.gview && $('tl-graph')) TL.gview.draw();   // (an If's condition or a lane end changed: its arrow's label)
  tlMarkNow(true);
}

// ---------------------------------------------------------------- editing
function tlChanged(full) { changed(!!full); if (!full) tlRerenderLanes(); }
function tlSetField(t) {
  const path = t.dataset.path;
  let v = t.value;
  if (t.dataset.check) v = t.checked;
  else if (t.dataset.bool) v = t.value === '1';
  else if (t.type === 'number') {
    if (t.value === '' && (t.dataset.opt || t.dataset.pair)) v = undefined;
    else { v = +t.value; if (!Number.isFinite(v)) return false; }
  } else if (t.dataset.opt && v === '') v = undefined;
  if (t.dataset.pair) {   // (an optional pair: both numbers, or neither)
    const ks = t.dataset.pair.split('.'), last = ks.pop(), o = ks.reduce((x, k) => x[k], aiOf());
    const pair = Array.isArray(o[last]) ? o[last].slice() : [0, 0];
    pair[+path.split('.').pop()] = v === undefined ? null : v;
    if (pair.every((x) => x === null || x === undefined)) delete o[last]; else o[last] = pair.map((x) => (x === null || x === undefined ? 0 : x));
    return true;
  }
  if (v === undefined) { const ks = path.split('.'), last = ks.pop(), o = ks.reduce((x, k) => x[k], aiOf()); delete o[last]; return true; }
  setPath(path, v);
  return true;
}
function tlOnInput(ev) {
  const t = ev.target;
  if (!t.dataset.path || TL.ro) return;
  if (t.type === 'number' || (t.tagName === 'INPUT' && t.type === 'text') || t.list) {
    if (!tlSetField(t)) return;
    if (t.closest('#tl-lanes')) changed(false);   // (a lane end's weight: the lanes stay, so the field keeps its focus)
    else tlChanged(false);
  }
}
function tlOnChange(ev) {
  const t = ev.target, ai = aiOf();
  if (TL.ro) return;
  if (t.dataset.lname !== undefined) return tlRenameLane(t);
  if (t.dataset.pname !== undefined) return tlRenamePhase(t);
  if (t.dataset.end !== undefined) {
    const l = tlOf().phases[TL.phase].lanes[+t.dataset.end], names = tlOf().phases[TL.phase].lanes.map((x) => x.name);
    l.end = t.value === 'lane' ? { to: 'lane', lane: names[0] } : t.value === 'random' ? { to: 'random', choices: [{ lane: names[0], weight: 1 }, { lane: names[names.length > 1 ? 1 : 0], weight: 1 }] } : { to: 'loop' };
    return tlChanged(true);
  }
  if (t.dataset.timing) {
    const b = getPath(t.dataset.timing);
    if (b.kind === 'move') {
      delete b.until; delete b.seconds;
      if (t.value === 'for') b.seconds = 1;
      if (t.value === 'until') { b.until = { what: 'player_distance', op: '<', value: 120 }; b.max = b.max ?? 5; } else delete b.max;
    } else if (t.value === 'done') { b.until_done = true; b.max = b.max ?? Math.max(1, +b.seconds || 1); delete b.seconds; } else { delete b.until_done; b.seconds = Math.min(+b.max || 1, 60); delete b.max; }
    return tlChanged(true);
  }
  if (t.dataset.evkind) { const e = getPath(t.dataset.evkind); for (const k of Object.keys(e)) if (k !== 'at') delete e[k]; Object.assign(e, { do: t.value }, tlEventDefault(t.value)); return tlChanged(true); }
  if (!t.dataset.path) return;
  if (!tlSetField(t)) return;
  if (/\.what$/.test(t.dataset.path) && /\.blocks\.\d+\.what$/.test(t.dataset.path)) {   // (another setting: fresh values)
    const b = getPath(t.dataset.path.replace(/\.what$/, '')), w = b.what;
    for (const k of ['on', 'value', 'n', 'column']) delete b[k];
    Object.assign(b, ['gravity', 'walls', 'harmless'].includes(w) ? { on: true } : w === 'leash' ? { value: 200 } : { n: 1 });
  }
  if (/\.mode$/.test(t.dataset.path)) { const b = getPath(t.dataset.path.replace(/\.mode$/, '')); if (b.mode === 'stop') delete b.speed; else if (b.speed == null) b.speed = b.mode === 'path' ? 0 : 1; }
  void ai;
  tlChanged(true);
}
function tlEventDefault(d) { const x = tlDefault(d); delete x.kind; return x; }
function tlRenameLane(t) {
  const tl = tlOf(), ph = tl.phases[TL.phase], l = ph.lanes[+t.dataset.lname], old = l.name, nu = t.value.trim();
  if (!/^[A-Za-z_][A-Za-z0-9_]{0,30}$/.test(nu) || (AI.reserved || []).includes(nu) || ['tl_t', 'tl_r'].includes(nu) || tlLanes().some((x) => x !== l && x.name === nu)) {
    status('Lane names: letters, digits and _, each once, and not a command or sensor name (move, hp, distance…)', true); t.value = old; return;
  }
  l.name = nu;
  for (const x of ph.lanes) {   // (lanes go only to lanes of their own phase)
    for (const b of x.blocks || []) if ((b.kind === 'goto_if' || b.kind === 'goto_chance') && b.lane === old) b.lane = nu;
    const e = x.end || {};
    if (e.lane === old) e.lane = nu;
    for (const c of e.choices || []) if (c.lane === old) c.lane = nu;
  }
  tlChanged(true);
}
function tlRenamePhase(t) {
  const tl = tlOf(), ph = tl.phases[+t.dataset.pname], nu = t.value.trim();
  if (!/^[A-Za-z_][A-Za-z0-9_]{0,30}$/.test(nu) || tl.phases.some((x) => x !== ph && x.name === nu)) { status('Phase names: letters, digits and _, each once', true); t.value = ph.name; return; }
  ph.name = nu; tlChanged(true);
}
function tlAct(b) {
  const a = b.dataset.act, ai = aiOf();
  if (a === 'ro-script') { TL.ro = null; return aiRender(); }
  if (a === 'ro-back') {
    if (!confirm('Show the timeline you had again and use it? Your changes to the script are dropped (the script is kept beside it until "Edit as script" replaces it).')) return;
    TL.ro = null; ai.level = 'timeline'; return changed(true);
  }
  if (a === 'graph') { TL.graph = !TL.graph; return tlRender(true); }
  if (TL.ro) return;
  const tl = tlOf(), ph = tl.phases[TL.phase];
  if (a === 'phase') { TL.phase = +b.dataset.i; TL.sel = null; return tlRender(true); }
  if (a === 'zoom-in' || a === 'zoom-out') { TL.zoom = Math.min(400, Math.max(10, TL.zoom * (a === 'zoom-in' ? 1.5 : 1 / 1.5))); return tlRerenderLanes(); }
  if (a === 'add-phase') {
    if (tl.phases.length >= 8) return status('At most 8 phases', true);
    const prev = tl.phases[tl.phases.length - 1].when, v = prev && prev.what === 'hp_percent' ? Math.max(1, Math.round((+prev.value || 50) / 2)) : 50;
    tl.phases.push({ name: tlFreeName('phase'), when: { what: 'hp_percent', op: '<', value: v }, lanes: [{ name: tlFreeName('lane'), blocks: [], end: { to: 'loop' } }] });
    TL.phase = tl.phases.length - 1; TL.sel = null;
  } else if (a === 'del-phase') {
    if (!confirm(`Remove phase ${ph.name} and its ${ph.lanes.length} lane${ph.lanes.length > 1 ? 's' : ''}?`)) return;
    tl.phases.splice(TL.phase, 1); TL.phase = Math.max(0, TL.phase - 1); TL.sel = null;
  } else if (a === 'add-lane') {
    if (tlLanes().length >= 32) return status('At most 32 lanes (the AI\'s state limit)', true);
    ph.lanes.push({ name: tlFreeName('lane'), blocks: [], end: { to: 'loop' } });
  } else if (a === 'del-lane') {
    const j = +b.dataset.l, gone = ph.lanes[j];
    const used = ph.lanes.some((x, i) => i !== j && ((x.blocks || []).some((y) => y.lane === gone.name) || (x.end || {}).lane === gone.name || ((x.end || {}).choices || []).some((c) => c.lane === gone.name)));
    if (!confirm(`Remove lane ${gone.name} and its ${gone.blocks.length} block${gone.blocks.length === 1 ? '' : 's'}?` + (used ? ' Other lanes go to it: change them after.' : ''))) return;
    ph.lanes.splice(j, 1); TL.sel = null;
  } else if (a === 'del-block') { tlDelSel(); return; }
  else if (a === 'add-ev' || a === 'del-ev') {
    const blk = ph.lanes[TL.sel.l].blocks[TL.sel.b];
    blk.events = blk.events || [];
    if (a === 'add-ev') {
      if (blk.events.length >= 8) return status('At most 8 timed actions in an attack', true);
      const at = blk.until_done ? 0 : Math.round(Math.min(+blk.seconds || 0, 0.2) * 100) / 100;
      blk.events.push(Object.assign({ at, do: 'sound' }, tlEventDefault('sound')));
    } else blk.events.splice(+b.dataset.i, 1);
    if (!blk.events.length) delete blk.events;
  } else if (a === 'add-way' || a === 'del-way') {
    const e = ph.lanes[+b.dataset.l].end;
    if (a === 'add-way') e.choices.push({ lane: ph.lanes[0].name, weight: 1 }); else e.choices.splice(+b.dataset.i, 1);
  } else return;
  tlChanged(true);
}
function tlDelSel() {
  const s = TL.sel, tl = aiOf().timeline;
  if (!s || !tl || TL.ro) return;
  const lane = tl.phases[s.p] && tl.phases[s.p].lanes[s.l];
  if (!lane || !lane.blocks[s.b]) return;
  lane.blocks.splice(s.b, 1);
  TL.sel = null;
  tlChanged(true);
}

// ---------------------------------------------------------------- dragging (pointer events: palette chips, blocks, edges)
function tlTarget(x, y, skip) {   // the lane under (x, y) and the place in it: {l, i}, by the tracks' boxes
  for (const tr of document.querySelectorAll('#ai-timeline .tl-track')) {
    const r = tr.getBoundingClientRect();
    if (y < r.top - 6 || y > r.bottom + 6 || x < r.left - 40 || x > r.right + 400) continue;
    const l = +tr.dataset.l;
    let i = 0;
    for (const el of tr.querySelectorAll('.tl-block')) {
      if (skip && +el.dataset.l === skip.l && +el.dataset.b === skip.b) continue;
      const q = el.getBoundingClientRect();
      if (x > q.left + q.width / 2) i++;
    }
    return { l, i, el: tr };
  }
  return null;
}
function tlDropMark(t) {
  let m = document.getElementById('tl-drop');
  if (!t) { if (m) m.remove(); return; }
  if (!m) { m = document.createElement('div'); m.id = 'tl-drop'; m.className = 'tl-drop'; }
  const blocks = [...t.el.querySelectorAll('.tl-block')].filter((el) => !(TL.drag && TL.drag.from && +el.dataset.l === TL.drag.from.l && +el.dataset.b === TL.drag.from.b));
  const tr = t.el.getBoundingClientRect(), at = blocks[t.i] ? blocks[t.i].getBoundingClientRect().left : blocks.length ? blocks[blocks.length - 1].getBoundingClientRect().right : tr.left + 4;
  m.style.left = (at - tr.left + t.el.scrollLeft - 2) + 'px';
  t.el.appendChild(m);
}
function tlDown(ev) {
  if (TL.ro || ev.button > 0) return;
  const grip = ev.target.closest('.tl-grip'), blk = ev.target.closest('.tl-block'), chip = ev.target.closest('.tl-chip');
  if (!grip && !blk && !chip) return;
  ev.preventDefault();
  const d = TL.drag = { mode: grip ? 'size' : chip ? 'add' : 'move', x0: ev.clientX, y0: ev.clientY, moved: false };
  if (chip) d.kind = chip.dataset.kind;
  if (blk) {
    d.from = { l: +blk.dataset.l, b: +blk.dataset.b };
    const b = tlOf().phases[TL.phase].lanes[d.from.l].blocks[d.from.b];
    d.field = tlUpTo(b) ? (b.kind === 'wait' ? 'to' : 'max') : 'seconds';
    d.v0 = tlDur(b);
    if (blk) blk.classList.add('dragging');
  }
  document.addEventListener('pointermove', tlMove);
  document.addEventListener('pointerup', tlUp);
}
function tlMove(ev) {
  const d = TL.drag;
  if (!d) return;
  if (Math.abs(ev.clientX - d.x0) + Math.abs(ev.clientY - d.y0) > 4) d.moved = true;
  if (!d.moved) return;
  if (d.mode === 'size') {
    const b = tlOf().phases[TL.phase].lanes[d.from.l].blocks[d.from.b];
    let v = Math.max(0, d.v0 + (ev.clientX - d.x0) / TL.zoom);
    if (!ev.shiftKey) v = Math.round(v / TL_SNAP) * TL_SNAP;
    v = Math.round(v * 1000) / 1000;
    if (d.field === 'max') v = Math.min(60, Math.max(TL_SNAP, v));
    if (d.field === 'to') v = Math.max(v, (+b.seconds || 0) + TL_SNAP);
    if (b.kind === 'move' && !b.until && b.seconds == null) d.field = 'seconds';
    b[d.field] = Math.round(v * 1000) / 1000;
    d.sized = true;
    tlRerenderLanes();
    $('tl-now').textContent = `${TL_NAME[b.kind]}: ${tlUpTo(b) ? 'up to ' : ''}${fmtS(tlDur(b))} s`;
    return;
  }
  d.to = tlTarget(ev.clientX, ev.clientY, d.from);
  tlDropMark(d.to);
}
function tlUp(ev) {
  document.removeEventListener('pointermove', tlMove);
  document.removeEventListener('pointerup', tlUp);
  const d = TL.drag;
  TL.drag = null;
  tlDropMark(null);
  if (!d) return;
  const ph = tlOf().phases[TL.phase];
  if (d.mode === 'size') { if (d.sized) return tlChanged(true); TL.sel = { p: TL.phase, l: d.from.l, b: d.from.b }; return tlRender(true); }
  if (!d.moved) {
    if (d.mode === 'move') { TL.sel = { p: TL.phase, l: d.from.l, b: d.from.b }; return tlRender(true); }
    const l = TL.sel && TL.sel.p === TL.phase && ph.lanes[TL.sel.l] ? TL.sel.l : 0;   // (a click on a chip: at the end of the chosen lane)
    return tlInsert(d.kind, l, ph.lanes[l].blocks.length);
  }
  const t = d.to || tlTarget(ev.clientX, ev.clientY, d.from);
  if (!t) { if (d.mode === 'move') tlRender(true); return; }
  if (d.mode === 'add') return tlInsert(d.kind, t.l, t.i);
  const b = ph.lanes[d.from.l].blocks.splice(d.from.b, 1)[0];
  ph.lanes[t.l].blocks.splice(t.i, 0, b);
  TL.sel = { p: TL.phase, l: t.l, b: t.i };
  tlChanged(true);
}
function tlInsert(kind, l, i) {
  const ph = tlOf().phases[TL.phase];
  if (ph.lanes[l].blocks.length >= 64) return status('A lane holds at most 64 blocks', true);
  ph.lanes[l].blocks.splice(i, 0, tlDefault(kind, ph.lanes[l].name));
  TL.sel = { p: TL.phase, l, b: i };
  tlChanged(true);
}

// ---------------------------------------------------------------- the switch to the tab, and back from a script
async function tlOpen() {
  const ai = aiOf(), who = tlWho();
  if (ai.level === 'script' && (ai.script || '').trim()) {   // (read back: only when nothing in the script would be lost)
    let r;
    const script = ai.script;
    try { r = await post('/api/enemylib/ai_timeline', { script }); } catch (err) { r = { readonly: 'The script could not be read: ' + err.message }; }
    if (tlWho() !== who || aiOf() !== ai || ai.script !== script || ai.level !== 'script') return;   // (another enemy picked, or the script changed meanwhile)
    TL.owner = who;
    if (r.timeline) { ai.timeline = r.timeline; ai.level = 'timeline'; TL.ro = null; TL.phase = 0; TL.sel = null; return changed(true); }
    TL.ro = { note: r.readonly || r.error || 'This script can\'t be shown as a timeline.', line: r.line || 0, script };
    return aiRender();
  }
  ai.level = 'timeline'; TL.ro = null; TL.sel = null; tlOf();
  changed(true);
}

// ---------------------------------------------------------------- the preview's playhead: the block running now
// (the server's trace rows carry the AI's pc, the reply its pc -> line table; the script's "# block" / "# end" markers
// say which lines each block made, in timeline order)
function tlMapOf(script) {
  if (TL.mapFor === script) return TL.map;
  const map = [];
  let p = -1, l = -1, k = 0, open = null;
  String(script || '').split('\n').forEach((raw, i) => {
    const t = raw.trim(), ln = i + 1;
    if (/^# phase /.test(t)) { p++; l = -1; if (open) open.last = ln - 1; open = null; return; }
    if (/^state \w+:/.test(t)) { l++; k = 0; if (open) open.last = ln - 1; open = null; return; }
    const m = t.match(/^# (block|end)\b/);
    if (m) { if (open) open.last = ln - 1; open = { p, l, b: m[1] === 'end' ? 'end' : k++, first: ln, last: ln }; map.push(open); }
    else if (open) open.last = ln;
  });
  TL.map = map; TL.mapFor = script;
  return map;
}
function tlLineOf(lines, pc) { let best = 0; for (const [off, ln] of lines || []) { if (off < pc) best = ln; else break; } return best; }
function tlMarkNow(force) {
  const ai = S.cur && S.cur.ai, r = AI.last;
  let key = '';
  if (ai && ai.level === 'timeline' && !TL.ro && AI.trace && AI.trace.length && r && r.pc_lines && r.script) {
    const tr = AI.trace, end = tr[tr.length - 1][0], t = ((performance.now() - AI.t0) / 1000) % (end + 1);
    const row = simAt(tr, t).row, pc = row[5] && row[5].pc;
    if (pc != null) {
      const ln = tlLineOf(r.pc_lines, pc), e = tlMapOf(r.script).find((x) => x.first <= ln && ln <= x.last);
      if (e && e.b !== 'end') key = `${e.p}.${e.l}.${e.b}`;
      const el = $('tl-now');
      if (el && !(TL.drag && TL.drag.mode === 'size')) el.textContent = `preview ${fmtS(Math.min(t, end))} s`;
    }
  }
  if (key === TL.now && !force) return;
  TL.now = key;
  for (const el of document.querySelectorAll('#ai-timeline .tl-block.now')) el.classList.remove('now');
  const [p, l, b] = key.split('.');
  if (key && +p === TL.phase) { const el = document.querySelector(`#ai-timeline .tl-block[data-l="${l}"][data-b="${b}"]`); if (el) el.classList.add('now'); }
  if (key && +p !== TL.phase) { const el = document.querySelector(`#ai-timeline .tl-phases button[data-i="${p}"]`); if (el) el.classList.add('now'); }
  for (const el of document.querySelectorAll('#ai-timeline .tl-phases button')) el.classList.toggle('now', !!key && +p === +el.dataset.i && +p !== TL.phase);
}
function tlTick() { requestAnimationFrame(tlTick); if (!$('ai-timeline').classList.contains('hidden')) tlMarkNow(false); }
requestAnimationFrame(tlTick);
// an error on a line of the made script, or a timeline error naming its lane and block: that block marked
function tlMarkError() {
  for (const el of document.querySelectorAll('#ai-timeline .tl-block.err')) el.classList.remove('err');
  const r = AI.last, ai = S.cur && S.cur.ai;
  if (!r || !r.error_text || !ai || ai.level !== 'timeline' || !ai.timeline) return;
  let at = null;
  const m = r.error_text.match(/^lane (\w+), block (\d+)/);
  if (m) {
    ai.timeline.phases.forEach((p, i) => p.lanes.forEach((l, j) => { if (l.name === m[1]) at = { p: i, l: j, b: +m[2] - 1 }; }));
  } else if (r.line && r.script) {
    const e = tlMapOf(r.script).find((x) => x.first <= r.line && r.line <= x.last);
    if (e && e.b !== 'end') at = { p: e.p, l: e.l, b: e.b };
  }
  if (at && at.p === TL.phase) { const el = document.querySelector(`#ai-timeline .tl-block[data-l="${at.l}"][data-b="${at.b}"]`); if (el) el.classList.add('err'); }
}

// ---------------------------------------------------------------- wiring
(function tlWire() {
  const box = $('ai-timeline');
  box.addEventListener('input', tlOnInput);
  box.addEventListener('change', tlOnChange);
  box.addEventListener('click', (ev) => { const b = ev.target.closest('button[data-act]'); if (b) tlAct(b); });
  box.addEventListener('pointerdown', tlDown);
  document.addEventListener('keydown', (ev) => {
    if (ev.key !== 'Delete' || !TL.sel || !S.cur || TL.owner !== tlWho() || $('ai-timeline').classList.contains('hidden') || !$('ai-timeline').offsetParent) return;   // (only while the tab is on screen)
    if (/^(INPUT|SELECT|TEXTAREA)$/.test((document.activeElement || {}).tagName || '')) return;
    ev.preventDefault();
    tlDelSel();
  });
  // (another tab clicked while a script is shown read-only here: back to that tab's own view)
  $('ai-tabs').addEventListener('click', (ev) => {
    const b = ev.target.closest('button[data-level]');
    if (b && b.dataset.level !== 'timeline' && TL.ro) { TL.ro = null; if (aiOf().level === b.dataset.level) { ev.stopImmediatePropagation(); aiRender(); } }
  }, true);
})();
