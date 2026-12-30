/* Enemy Maker, enemies made from scratch: controls for what only a script or the enemy's file could say before. What it shows
   when it dies (Animations), of what kinds its body and its attack box hurt (Frames), what else a projectile does and how much
   one enemy may make (Shots), whether it starts in the air (Behaviour), and the tab "Others and parts": enemies it lets go and
   more bodies of its own. Behind enemies_own.js, whose tabs and tables it uses; the data and its limits: hodlib/scratch/ownedit.py
   (validate). Nothing is written by looking: only a change writes, and what is as usual is left out, as the server does. */
'use strict';
const AB = { shot: null, hangs: {}, tok: 0, looped: new Map() };
const abKnows = (k) => !S.lib || !S.lib.abilities || S.lib.abilities[k] !== false;
const AB_NEEDS = 'needs a newer OpenHoD than the one set here: that one refuses the enemy';
const abNote = (id, ...keys) => { const off = keys.some((k) => !abKnows(k)); $(id).textContent = off ? `This ${AB_NEEDS}.` : ''; $(id).classList.toggle('hidden', !off); };
const abOpt = (v, cur, label, off) => `<option value="${esc(String(v))}"${String(v) === String(cur) ? ' selected' : ''}${off ? ' disabled' : ''}>${esc(label)}</option>`;
// A typed number: within its limits (said when it wasn't), to a thousandth. null: nothing that counts as one
function abNum(t, lo, hi, whole) {
  const raw = t.value.trim(), v = +raw;
  if (raw === '' || !Number.isFinite(v)) return null;
  const r = whole ? Math.round(v) : Math.round(v * 1000) / 1000, c = Math.max(lo, Math.min(hi, r));
  if (c !== r) status(`A ${whole ? 'whole ' : ''}number from ${lo} to ${hi}: set to ${c}`, true);
  return c;
}
const abAi = () => ((ownCur() || {}).own.move || {}).think === 'ai';
const abLua = () => { const ai = (ownCur() || {}).ai; return ai && ai.level === 'lua' ? String(ai.lua || '') : null; };
const abSays = (word) => { const lua = abLua(); return lua === null || lua.includes(`"${word}"`) || lua.includes(`'${word}'`); };   // (null: not a script, nothing to say)
const abMsgs = (id, msgs) => { $(id).innerHTML = msgs.length ? '<ul>' + ownMsgsHtml(msgs) + '</ul>' : ''; };
function abGo(ev) {   // (a check that names a picture or an animation leads there)
  const li = ev.target.closest('li'); if (!li) return;
  if (li.dataset.frame !== undefined) { OWN.frame = +li.dataset.frame; ownTabShow('frames'); }
  else if (li.dataset.anim !== undefined) { OWN.anim = +li.dataset.anim; oaRestart(); ownTabShow('anims'); }
}

// ---------------------------------------------------------------- who is drawn with which animation
const abParts = (own) => (Array.isArray(own.parts) ? own.parts : []);
const abLets = (own) => (Array.isArray(own.lets_go) ? own.lets_go : []);
const abPartHas = (p, i) => i >= p.anim && i < p.anim + (p.turned || 1);
// Why an animation can't be its death ('': it can). As ownedit.validate says it
function abNoDeath(own, i) {
  const pt = own.move && own.move.think === 'patrol' ? own.move.patrol || {} : {};
  return i === 0 ? 'how it stands' : osShots(own).some((s) => (s.anim ?? 0) === i) ? 'a projectile' : pt.idle === i || pt.walk === i ? 'its patrol'
    : abParts(own).some((p) => abPartHas(p, i)) ? 'one of its parts' : '';
}
// A part's animations when some are deleted or moved (map: old -> new, -1 gone): it follows them; the first one when it is gone
function abPartsFollow(own, map) {
  for (const p of abParts(own)) {
    const n = p.turned || 1, to = Array.from({ length: n }, (_, k) => map[p.anim + k]).filter((v) => v !== undefined && v >= 0);
    p.anim = to.length ? Math.min(...to) : 0;
    if (n > 1 && to.length < n) delete p.turned;   // (only a full circle of them: as ownedit.parts_follow)
  }
}
const _abRemap = oaRemap;
oaRemap = function (own, map) {   // eslint-disable-line no-global-assign
  const dead = own.death_anim; _abRemap(own, map); abPartsFollow(own, map);
  if (dead == null || own.death_anim != null) return;
  const id = (ownCur() || {}).id, had = AB.looped.get(id), a = map[dead] === 0 && own.anims[0];   // (its death became how it stands: it loops again)
  if (a && had && had.loop && had.name === a.name) a.loop = true;
  AB.looped.delete(id);
};
// An animation that would leave or enter the row of a part's turned pictures: why it isn't moved
function abNoMove(own, i, j) {
  const p = abParts(own).find((x) => (x.turned || 1) > 1 && abPartHas(x, i) !== abPartHas(x, j));
  return p ? `the ${p.turned} turned pictures of its part "${p.name}" stand in a row from animation ${p.anim} on` : '';
}

// ---------------------------------------------------------------- Animations: what it shows when it dies
const _abAnims = oaRender;
oaRender = function () {   // eslint-disable-line no-global-assign
  _abAnims();
  const e = ownCur(); if (!e) return;
  const own = e.own, dead = own.death_anim, thing = !!own.object;
  $('oa-death-row').classList.toggle('hidden', thing); $('oa-death-help').classList.toggle('hidden', thing);
  if (thing) { abMsgs('oa-death-msgs', []); $('oa-death-old').classList.add('hidden'); return; }
  $('oa-death').innerHTML = abOpt('', dead ?? '', 'nothing: it is gone at once') + (own.anims || []).map((a, i) => {
    const why = i === dead ? '' : abNoDeath(own, i);
    return abOpt(i, dead ?? '', `${i}: ${a.name || 'anim' + i}${why ? ` (${why})` : ''}`, !!why);
  }).join('');
  $('oa-death-show').disabled = dead == null;
  if (dead != null && OWN.anim === dead) $('oa-loop').disabled = true;   // (it has to end)
  const msgs = [], a = dead == null ? null : own.anims[dead];
  if (a) {
    if (own.boss) msgs.push({ level: 'info', text: 'a boss doesn\'t show it: it is gone at once. It is kept for when it is no boss' });
    if (!a.keys.length) msgs.push({ level: 'warn', anim: dead, text: `its death animation (${dead}) has no keys yet` });
    const lua = abLua();
    if (lua !== null && abSays(luaAnims(own.anims)[dead])) msgs.push({ level: 'warn', anim: dead, text: `its script seems to play its death animation ("${luaAnims(own.anims)[dead]}") too: it never loops, so give its death one of its own` });
  } else if ((own.anims || []).length < 2) msgs.push({ level: 'info', text: 'for a death to show, add an animation of its own for it' });
  abMsgs('oa-death-msgs', msgs);
  abNote('oa-death-old', ...(dead == null || own.boss ? [] : ['death']));
};
$('oa-death').addEventListener('change', () => {
  const v = $('oa-death').value; let back = '';
  edit((x) => {
    const own = x.own, a = own.anims[own.death_anim], had = AB.looped.get(x.id);   // (the one before: it loops again if it did before it was its death)
    if (a && had && had.name === a.name) { if (had.loop) { a.loop = true; back = `. Animation ${own.death_anim} loops again`; } }
    else if (a) back = `. Animation ${own.death_anim} still plays once: tick Loop there if it should go on`;
    AB.looped.delete(x.id);
    if (v === '') delete own.death_anim;
    else { const d = own.anims[+v]; AB.looped.set(x.id, { name: d.name, loop: !!d.loop }); own.death_anim = +v; d.loop = false; }
  });
  if (v !== '') { OWN.anim = +v; oaRestart(); }
  oaRender();
  status((v === '' ? 'It is gone at once when it dies' : `Animation ${v} is shown once when it dies, then it is gone`) + back);
});
$('oa-death-show').onclick = () => { const k = (ownCur() || {}).own.death_anim; if (k == null) return; OWN.anim = k; OWN.playing = true; oaRestart(); oaRender(); };
$('oa-death-msgs').addEventListener('click', abGo);

// ---------------------------------------------------------------- of what kinds it hurts
const AB_ELEMENTS = ['slash', 'strike', 'pierce', 'fire', 'ice', 'lightning', 'holy', 'dark', 'curse', 'poison', 'stone'];
const AB_STAYS = { poison: 'poison: takes hold with every hit, 3 HP a second for 30 seconds', curse: 'curse: takes hold with every hit, for 10 seconds', stone: 'stone: with every hit, until the player breaks free' };
const abElements = (on, attrs) => AB_ELEMENTS.map((n) => `<label title="${esc(AB_STAYS[n] || n)}"><input type="checkbox" ${attrs} data-el="${n}"${on.includes(n) ? ' checked' : ''}> ${n}</label>`).join('');
const abPicked = (host) => AB_ELEMENTS.filter((n) => { const c = host.querySelector(`[data-el="${n}"]`); return c && c.checked; });
const _abFrames = ofRender;
ofRender = function () {   // eslint-disable-line no-global-assign
  _abFrames();
  const e = ownCur(); if (!e) return;
  const own = e.own;
  $('of-kinds').classList.toggle('hidden', !!own.object);
  for (const k of ['touch_element', 'attack_element']) {
    const host = $('of-' + k);
    if (!host.contains(document.activeElement)) host.innerHTML = abElements(own[k] || [], `data-of="${k}"`);
  }
  abNote('of-kinds-old', ...(own.touch_element || own.attack_element ? ['element'] : []));
};
$('of-kinds').addEventListener('change', (ev) => {
  const k = ev.target.dataset.of; if (!k) return;
  const v = abPicked($('of-' + k));
  edit((x) => { if (v.length) x.own[k] = v; else delete x.own[k]; });
  abNote('of-kinds-old', ...(ownCur().own.touch_element || ownCur().own.attack_element ? ['element'] : []));
});

// ---------------------------------------------------------------- Shots: what else a projectile does
// [key, the least, the most, what it is without, its words, what they mean]; a chase's are in "chase"
const AB_SHOT = [['slower', 0, 36000, 0, 'Slows down (px/s each second)', 'How much of its speed it loses each second, down to standing still. 0: none'],
  ['harmless', 0, 3600, 0, 'Hurts nobody at first (s)', 'For so many seconds touching it does nothing to a player, for a flame that has to grow first']];
const AB_CHASE = [['after', 0, 3600, 0, 'Starts after (s)', 'It flies as fired until then'], ['speed', 1, 600, 120, 'Speed (px/s)', 'How fast it comes after the player'],
  ['faster', 0, 36000, 0, 'Gets faster (px/s each second)', 'From standing up to its speed. 0: at its full speed at once'],
  ['turn', 0, 36000, 0, 'Turns (degrees a second)', 'How sharply it follows. 0: straight to where the player was'],
  ['turn_for', 0, 3600, 0, 'Turns for (s)', 'After so many seconds it flies straight on. 0: it always turns'],
  ['aside', -180, 180, 0, 'Starts aside (degrees)', 'How far beside the way to the player it sets off, for a curve']];
const abHas = (s) => ['slower', 'harmless', 'keeps_ahead', 'chase', 'struck', 'element', 'ends_with_enemy'].filter((k) => s[k] !== undefined && s[k] !== false).length;
const _abShots = osRender;
osRender = function () {   // eslint-disable-line no-global-assign
  const e = ownCur(); if (!e) return;
  const at = document.activeElement, was = at && $('own-shots').contains(at) && at.dataset ? [at.dataset.i, at.dataset.k, at.dataset.m, at.dataset.el].map((v) => v ?? '').join('/') : '';
  _abShots();
  const own = e.own, shots = osShots(own);
  if (AB.shot === null || AB.who !== e.id || AB.shot >= shots.length) { AB.shot = null; AB.who = e.id; }
  [...$('os-list').querySelectorAll('tr')].forEach((tr, r) => {
    if (!r) { tr.lastElementChild.insertAdjacentHTML('beforebegin', '<th title="Slowing down, waiting, coming after the player, fire, poison and more">More</th>'); return; }
    const i = r - 1, n = abHas(shots[i]);
    tr.lastElementChild.insertAdjacentHTML('beforebegin', `<td><button type="button" class="small${AB.shot === i ? ' on' : ''}" data-more="${i}" title="Slowing down, waiting, coming after the player, fire, poison and more">More${n ? ` (${n})` : ''}…</button></td>`);
    if (shots[i].chase) { const g = tr.querySelector('[data-k="gravity"]'); if (g) { g.disabled = true; g.title = 'It comes after the player, so it can\'t fall as well'; } }
  });
  abShotMore(own, shots[AB.shot]);
  abLimits(own);
  if (was) {   // (what had the cursor has it again)
    const again = [...$('own-shots').querySelectorAll('input, select')].find((x) => [x.dataset.i, x.dataset.k, x.dataset.m, x.dataset.el].map((v) => v ?? '').join('/') === was);
    if (again) again.focus();
  }
};
function abShotMore(own, s) {
  $('os-more').classList.toggle('hidden', !s);
  const msgs = [];
  osShots(own).forEach((x) => {
    const life = x.life ?? 3, c = x.chase;
    if (own.death_anim != null && (x.anim ?? 0) === own.death_anim) msgs.push({ level: 'warn', anim: x.anim, text: `projectile "${x.name}" is drawn with its death animation: its death needs one of its own` });
    if ((x.harmless || 0) >= life) msgs.push({ level: 'warn', text: `projectile "${x.name}" never hurts: the time in which it hurts nobody is as long as it lasts (${life} s)` });
    if (c && (c.after || 0) >= life) msgs.push({ level: 'warn', text: `projectile "${x.name}" ends (after ${life} s) before it comes after the player` });
    if (abLua() !== null && abAi() && !abSays(x.name)) msgs.push({ level: 'info', text: `its script never fires "${x.name}"` });
  });
  abMsgs('os-more-msgs', msgs);
  const all = osShots(own), any = (f) => all.some(f), old = [];
  if (any((x) => x.gravity || (x.power ?? 1) !== 1 || x.slower || x.harmless || x.chase) || /:\s*shoot_later\b/.test(abLua() || '')) old.push('falls');
  if (any((x) => x.keeps_ahead !== undefined)) old.push('brakes');
  if (any((x) => x.struck !== undefined && x.struck !== (x.hit || 'end'))) old.push('struck');
  if (any((x) => x.ends_with_enemy)) old.push('shot_ends');
  if (any((x) => x.element)) old.push('element');
  abNote('os-old', ...old);
  if (!s) return;
  const num = ([k, lo, hi, usual, words, title], from, group) => `<label title="${esc(title)}">${esc(words)} <input type="number" data-m="${group}${k}" min="${lo}" max="${hi}" step="any" value="${esc(String(from[k] ?? usual))}"></label>`;
  $('os-more').innerHTML = `<div class="em-h">Projectile "${esc(s.name || '')}": more</div>` +
    `<div class="em-grid ab-grid">${AB_SHOT.map((d) => num(d, s, '')).join('')}` +
    `<label title="It brakes evenly: so much of its speed ahead is left after each second. 100: it doesn't brake. 30: a flame that soon stands. Up and down only Falls moves it then">Brakes: speed left each second (%) <input type="number" data-m="keeps" min="0" max="100" step="any" value="${Math.round((s.keeps_ahead ?? 1) * 1e8) / 1e6}"></label>` +
    `<label title="What happens to it when a player hits it with a weapon">When a weapon hits it <select data-m="struck">${abOpt('', s.struck ?? '', 'the same as when it hits a player')}${abOpt('end', s.struck ?? '', 'it disappears')}${abOpt('pass', s.struck ?? '', 'it flies on')}</select></label></div>` +
    `<div class="em-row"><label title="Also one that still waits. For orbs that hunt for long. Off: it flies on"><input type="checkbox" data-m="ends_with_enemy"${s.ends_with_enemy ? ' checked' : ''}> It is gone when the enemy is beaten</label></div>` +
    `<div class="em-row"><label title="It flies towards the player, also while they move"><input type="checkbox" data-m="chase"${s.chase ? ' checked' : ''}${s.gravity && !s.chase ? ' disabled' : ''}> It comes after the player</label>` +
    `<span class="muted small">${s.gravity && !s.chase ? 'Not together with Falls: set that to 0 first.' : s.chase && s.keeps_ahead !== undefined ? 'It brakes only until then.' : ''}</span></div>` +
    (s.chase ? `<div class="em-grid ab-grid">${AB_CHASE.map((d) => num(d, s.chase, 'chase.')).join('')}</div>` : '') +
    `<div class="em-row small ab-kinds" data-kinds="shot"><b>It hurts by</b> ${abElements(s.element || ['slash'], 'data-m="element"')}</div>` +
    '<p class="muted small">Slash is the usual. What the player wears against a kind makes it weaker. <b>Poison, curse and stone take hold with every hit</b>: give them to few projectiles.</p>' +
    '<div class="em-row"><button type="button" class="small" data-ex="wait" title="Puts a state into its script in which this projectile hangs in the air for a second and then flies off">Waiting: example for its script</button>' +
    '<span class="muted small">Whether one waits in the air first is said where it is fired: <code>me:shoot_later</code> in its script.</span></div>';
}
$('os-list').addEventListener('click', (ev) => {
  const b = ev.target.closest('button[data-more]'); if (!b) return;
  const i = +b.dataset.more;
  AB.shot = AB.shot === i ? null : i; AB.who = ownCur().id; osRender();
});
$('os-list').addEventListener('click', (ev) => {   // (one is removed: the open one stays the same one)
  const b = ev.target.closest('button[data-del]'); if (!b || AB.shot === null) return;
  const i = +b.dataset.del;
  AB.shot = i === AB.shot ? null : i < AB.shot ? AB.shot - 1 : AB.shot;
}, true);
$('os-more').addEventListener('change', (ev) => {
  const t = ev.target, m = t.dataset.m; if (!m || AB.shot === null) return;
  const usual = (o, k, v, was) => { if (v === was) delete o[k]; else o[k] = v; };
  edit((x) => {
    const s = osShots(x.own)[AB.shot]; if (!s) return;
    const def = (list, k) => list.find((d) => d[0] === k);
    if (m === 'keeps') { const v = abNum(t, 0, 100); usual(s, 'keeps_ahead', Math.round((v ?? 100) * 1e4) / 1e6, 1); }
    else if (m === 'struck') { if (t.value) s.struck = t.value; else delete s.struck; }
    else if (m === 'ends_with_enemy') { if (t.checked) s.ends_with_enemy = true; else delete s.ends_with_enemy; }
    else if (m === 'chase') { if (t.checked) s.chase = { after: 0.5, speed: 120, turn: 180 }; else delete s.chase; }
    else if (m === 'element') { const v = abPicked($('os-more').querySelector('[data-kinds]')); if (v.length === 1 && v[0] === 'slash') delete s.element; else s.element = v; }
    else if (m.startsWith('chase.')) { const [k, lo, hi, was] = def(AB_CHASE, m.slice(6)), v = abNum(t, lo, hi) ?? was; s.chase = Object.assign({}, s.chase); if (k === 'speed') s.chase.speed = v; else usual(s.chase, k, v, was); }
    else { const [k, lo, hi, was] = def(AB_SHOT, m); usual(s, k, abNum(t, lo, hi) ?? was, was); }
  });
  osRender();
});
$('os-more').addEventListener('click', (ev) => { if (ev.target.closest('[data-ex="wait"]')) abExample('wait', osShots(ownCur().own)[AB.shot]); });
$('os-more-msgs').addEventListener('click', abGo);

// How much one enemy may make (without: as hodproxy/behaviour/bh_enemyscript.h EnemyGuards)
const AB_LIMITS = { shots: ['Projectiles', 3, 8], sounds: ['Sounds', 2, 8], effects: ['Effects', 2, 8], attack_boxes: ['Attack boxes', 8, 480] };
function abLimits(own) {
  const lim = own.limits || {};
  $('os-limits').innerHTML = '<tr><th></th><th>in one frame</th><th>in a second</th></tr>' + Object.entries(AB_LIMITS).map(([k, [words, a, b]]) =>
    `<tr><td>${words}</td>` + [['a_frame', a], ['a_second', b]].map(([w, was]) =>
      `<td><input type="number" data-k="${k}_${w}" min="0" max="10000" step="1" value="${lim[`${k}_${w}`] ?? ''}" placeholder="${was}"></td>`).join('') + '</tr>').join('');
  const f = lim.shots_a_frame ?? 3, s = lim.shots_a_second ?? 8;
  $('os-limits-note').textContent = f > s ? 'More in one frame than in a second: the number for a second counts.' : s > 60 ? 'So many live at once that the game may get slow: let them end soon.' : '';
}
$('os-limits').addEventListener('change', (ev) => {
  const t = ev.target, k = t.dataset.k; if (!k) return;
  const v = abNum(t, 0, 10000, true);
  edit((x) => {
    const lim = Object.assign({}, x.own.limits || {});
    if (v === null) delete lim[k]; else lim[k] = v;
    if (Object.keys(lim).length) x.own.limits = lim; else delete x.own.limits;
  });
  osRender();
});

// ---------------------------------------------------------------- the tab "Others and parts"
const AB_NAME = /^[a-z][a-z0-9_]{0,39}$/;
const abSlug = (t, or) => { const s = String(t || '').toLowerCase().normalize('NFKD').replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, ''); return (/^[a-z]/.test(s) ? s : s ? 'a_' + s : or).slice(0, 36); };
const abFree = (name, rows) => { let n = name; for (let i = 2; rows.some((r) => r.name === n); i++) n = `${name}_${i}`; return n; };
const abUuid = (u) => String(u || '').toLowerCase();
// Whether the game never lets an enemy of the library go: a boss or an object (scriptenemies.never_let_go)
function abNever(e) {
  if (e.own && e.own.object) return true;
  const [h, base] = bossOf(e), never = ((S.lib.let_go || {}).never || []);
  if (e.kind === 'basegame' && never.includes(e.base)) return true;
  return typeof h.boss === 'boolean' ? h.boss : base || BOSS_BASES.includes(e.base);
}
const abLibRows = () => (S.lib.enemies || []).filter((e) => !e.error && e.uuid);
function abWho(ref) {   // -> { title, bad } of a row's "enemy"
  const g = ((S.lib.let_go || {}).game || []).find((x) => x.enemy === ref || abUuid(x.uuid) === abUuid(ref));
  if (g) return { title: g.title, value: g.enemy };
  const e = abLibRows().find((x) => abUuid(x.uuid) === abUuid(ref)), me = ownCur();
  if (me && abUuid(me.uuid) === abUuid(ref)) return { title: 'itself', bad: '' };
  if (e) return { title: e.name, bad: abNever(e) ? 'is a boss or an object: the game doesn\'t let such a one go' : '' };
  if (String(ref).startsWith('game:')) return { title: String(ref).slice(11), bad: 'is a boss: the game doesn\'t let such a one go' };
  return { title: 'not in your library', bad: 'is neither in your library nor in the game: nothing comes, unless the level or its mod has it' };
}
function abWhoOptions(cur) {
  const me = ownCur(), game = (S.lib.let_go || {}).game || [], mine = abLibRows().filter((e) => e.id !== me.id && !abNever(e)), w = abWho(cur);
  const val = w.value || cur, known = game.some((g) => g.enemy === val) || mine.some((e) => abUuid(e.uuid) === abUuid(cur));
  const opt = (v, t, on) => `<option value="${esc(v)}"${on ? ' selected' : ''}>${esc(t)}</option>`;
  const group = (label, rows) => (rows.length ? `<optgroup label="${label}">${rows.join('')}</optgroup>` : '');
  return (known ? '' : opt(cur, w.title, true)) +
    group('Your enemies', mine.map((e) => opt(e.uuid, e.name + (e.art && !['own', 'clone', 'basegame'].includes(e.kind) ? ' (has colours: put it into the level too)' : ''), abUuid(e.uuid) === abUuid(cur)))) +
    group('The game\'s', game.filter((g) => !g.dlc).map((g) => opt(g.enemy, g.title, g.enemy === val))) + group('From a DLC', game.filter((g) => g.dlc).map((g) => opt(g.enemy, g.title, g.enemy === val)));
}
// A table's rows from this HTML. With the same rows as before only what differs is changed, so the field one is in (and the next one,
// on its way there by Tab or a click) stays
function abPut(table, html) {
  const want = document.createElement('table'); want.innerHTML = html;
  const cells = (t) => [...t.querySelectorAll('tr, th, td, input, select, button')], a = cells(table), b = cells(want);
  if (a.length !== b.length || a.some((x, i) => x.tagName !== b[i].tagName || x.className !== b[i].className)) { table.innerHTML = html; return; }
  a.forEach((x, i) => {
    const y = b[i];
    for (const at of y.attributes) if (x.getAttribute(at.name) !== at.value) x.setAttribute(at.name, at.value);
    if (x.classList.contains('ab-pic') || x.tagName === 'SELECT') { if (x.innerHTML !== y.innerHTML) x.innerHTML = y.innerHTML; }
    if ((x.tagName === 'INPUT' || x.tagName === 'SELECT') && x.value !== y.value) x.value = y.value;
    if (x.type === 'checkbox') x.checked = y.checked;
  });
}
function abRender() {
  const e = ownCur(); if (!e) return;
  const own = e.own, lets = abLets(own), parts = abParts(own), anims = own.anims || [], msgs = [], pmsgs = [], lua = abLua();
  abPut($('ab-lets'), !lets.length ? '' : '<tr><th title="What its script calls it">Name</th><th>Enemy</th><th title="Where it comes: px ahead of where the enemy faces, and below its feet">Start (ahead, down)</th>' +
    '<th title="So many of them live at a time; no more come until one is beaten">At once</th><th title="It dies when this enemy does, and then drops nothing. Off: it lives on">Dies with it</th><th></th></tr>' +
    lets.map((r, i) => `<tr><td><input type="text" data-i="${i}" data-k="name" value="${esc(r.name || '')}" size="12" maxlength="40"></td><td><select data-i="${i}" data-k="enemy">${abWhoOptions(r.enemy)}</select></td>` +
      `<td>${[0, 1].map((k) => `<input type="number" data-i="${i}" data-k="at${k}" value="${(r.at || [0, 0])[k]}" min="-512" max="512" step="1">`).join(' ')}</td>` +
      `<td><input type="number" data-i="${i}" data-k="at_once" value="${r.at_once}" min="1" max="1000" step="1"></td><td><input type="checkbox" data-i="${i}" data-k="ends"${r.ends_with_parent ? ' checked' : ''}></td>` +
      `<td><button type="button" class="small" data-ex="${i}" title="Puts a state into its script that lets this one go">Example</button> <button type="button" class="ghost tiny" data-del="${i}" title="Remove">×</button></td></tr>`).join(''));
  lets.forEach((r, i) => {
    const w = abWho(r.enemy);
    if (!AB_NAME.test(r.name || '')) msgs.push({ level: 'warn', text: `enemy ${i + 1} that it lets go: its name is small letters, digits and _, and starts with a letter` });
    else if (lets.findIndex((x) => x.name === r.name) !== i) msgs.push({ level: 'warn', text: `two enemies it lets go are called "${r.name}"` });
    if (w.bad) msgs.push({ level: 'warn', text: `"${r.name}" (${w.title}) ${w.bad}` });
    if (abAi() && lua !== null && !abSays(r.name)) msgs.push({ level: 'info', text: `its script never lets "${r.name}" go: me:let_go("${r.name}")` });
  });
  const pic = (i) => { const a = anims[i], f = a && a.keys.length ? a.keys[0][0] : -1, p = OWN.pack && OWN.pack.frames[f]; return p && p.packed ? `<img src="${esc(p.packed)}" alt="">` : ''; };
  abPut($('ab-parts'), !parts.length ? '' : '<tr><th></th><th title="What its script calls it">Name</th><th title="So many of them: each is a picture of the game\'s while the enemy lives">How many</th><th title="What it is drawn with. Box 0 of its pictures is the part\'s box">Animation</th>' +
    '<th title="1: one picture. More: this animation and the next ones are the same picture turned clockwise all around, each with its own box (the game turns pictures, not boxes)">Turned pictures</th><th>HP</th>' +
    '<th title="Touching it hurts, with the enemy\'s attack">Hurts</th><th title="Players\' weapons can hit it; it breaks without HP">Can be hit</th><th></th></tr>' +
    parts.map((p, i) => `<tr><td class="ab-pic">${pic(p.anim)}</td><td><input type="text" data-i="${i}" data-k="name" value="${esc(p.name || '')}" size="12" maxlength="40"></td>` +
      `<td><input type="number" data-i="${i}" data-k="count" value="${p.count}" min="1" max="32767" step="1"></td><td><select data-i="${i}" data-k="anim">${anims.map((a, k) => abOpt(k, p.anim, `${k}: ${a.name || 'anim' + k}${k === own.death_anim ? ' (its death)' : ''}`, k === own.death_anim && k !== p.anim)).join('')}</select></td>` +
      `<td><input type="number" data-i="${i}" data-k="turned" value="${p.turned || 1}" min="1" max="${Math.max(1, Math.min(360, anims.length - p.anim))}" step="1"></td><td><input type="number" data-i="${i}" data-k="hp" value="${p.hp}" min="0.001" max="1000000" step="any"></td>` +
      `<td><input type="checkbox" data-i="${i}" data-k="hurts"${p.hurts === false ? '' : ' checked'}></td><td><input type="checkbox" data-i="${i}" data-k="hittable"${p.hittable === false ? '' : ' checked'}></td>` +
      `<td><button type="button" class="small" data-box="${i}" title="Its first picture in the Frames tab: box 0 there is its box">Box…</button> ` +
      `<select data-ex="${i}" title="Puts a state into its script that shows and moves it"><option value="">Example…</option><option value="circle">they circle it</option><option value="front">held towards the player</option></select> ` +
      `<button type="button" class="ghost tiny" data-del="${i}" title="Remove">×</button></td></tr>`).join(''));
  let count = 0;
  parts.forEach((p, i) => {
    count += p.count || 0;
    if (!AB_NAME.test(p.name || '')) pmsgs.push({ level: 'warn', text: `part ${i + 1}: its name is small letters, digits and _, and starts with a letter` });
    else if (parts.findIndex((x) => x.name === p.name) !== i) pmsgs.push({ level: 'warn', text: `two of its parts are called "${p.name}"` });
    const n = p.turned || 1;
    if (anims.length && p.anim + n > anims.length) pmsgs.push({ level: 'warn', text: `part "${p.name}": it has not so many animations for its turns` });
    if (own.death_anim != null && abPartHas(p, own.death_anim)) pmsgs.push({ level: 'warn', anim: own.death_anim, text: `part "${p.name}" is drawn with its death animation: its death needs one of its own` });
    const none = Array.from({ length: n }, (_, k) => anims[p.anim + k]).filter(Boolean).flatMap((a) => a.keys.map((k) => k[0])).find((f) => !ofBoxes(f).length);
    if (none !== undefined) pmsgs.push({ level: 'warn', frame: none, text: `part "${p.name}": frame ${none} has no box 0: there it hurts nobody and can't be hit` });
    if (abAi() && lua !== null && !abSays(p.name)) pmsgs.push({ level: 'info', text: `its script never shows "${p.name}": a part isn't there until me:part_show` });
  });
  if (parts.length && !anims.length) pmsgs.push({ level: 'warn', text: 'its parts have nothing to be drawn with: the enemy has no animation. Add one in the Animations tab, or remove its parts: it can\'t be saved like this' });
  if (count > 1000) pmsgs.push({ level: 'warn', text: `${count} parts: online, keep them below about 1000, or each PC decides alone where they are` });
  if ((lets.length || parts.length) && !abAi()) (lets.length ? msgs : pmsgs).push({ level: 'info', text: 'only a script does something with them: pick "My AI" in the Behaviour tab' });
  else if ((lets.length || parts.length) && lua === null) (lets.length ? msgs : pmsgs).push({ level: 'info', text: 'only a script does something with them: the page Script in the Behaviour tab' });
  $('ab-part-add').disabled = !anims.length;
  abMsgs('ab-lets-msgs', msgs); abMsgs('ab-parts-msgs', pmsgs);
  abNote('ab-lets-old', ...(lets.length ? ['lets_go'] : []), ...(lets.some((r) => r.ends_with_parent) ? ['lets_go_ends'] : []));
  abNote('ab-parts-old', ...(parts.length ? ['parts'] : []));
}
const abList = (own, k) => { own[k] = (Array.isArray(own[k]) ? own[k] : []).slice(); return own[k]; };
$('ab-let-add').onclick = () => {
  const me = ownCur(), first = ((S.lib.let_go || {}).game || []).find((g) => g.enemy === 'game:enemy/bat') || ((S.lib.let_go || {}).game || [])[0]; if (!me) return;
  const mine = abLibRows().find((e) => e.id !== me.id && !abNever(e)), pick = first ? { enemy: first.enemy, title: first.title } : mine ? { enemy: mine.uuid, title: mine.name } : null;
  if (!pick) { status('There is no enemy it could let go yet', true); return; }
  edit((x) => { const l = abList(x.own, 'lets_go'); l.push({ name: abFree(abSlug(pick.title, 'other'), l), enemy: pick.enemy, at: [16, -24], at_once: 1 }); });
  abRender();
};
$('ab-lets').addEventListener('change', (ev) => {
  const t = ev.target, i = +t.dataset.i, k = t.dataset.k; if (!k) return;
  edit((x) => {
    const l = abList(x.own, 'lets_go'), r = l[i] = Object.assign({}, l[i]);
    if (k === 'name') r.name = t.value.trim().toLowerCase();
    else if (k === 'enemy') {
      const auto = abSlug(abWho(r.enemy).title, 'other'), was = r.enemy;   // (a name nobody chose goes along)
      r.enemy = t.value;
      if (was !== r.enemy && new RegExp(`^${auto}(_\\d+)?$`).test(r.name) && !abSaysNow(r.name)) r.name = abFree(abSlug(abWho(r.enemy).title, 'other'), l.filter((_, n) => n !== i));
    } else if (k === 'at0' || k === 'at1') { r.at = (r.at || [0, 0]).slice(); r.at[+k[2]] = abNum(t, -512, 512, true) ?? 0; }
    else if (k === 'at_once') r.at_once = abNum(t, 1, 1000, true) ?? 1;
    else if (k === 'ends') { if (t.checked) r.ends_with_parent = true; else delete r.ends_with_parent; }
  });
  abRender();
});
const abSaysNow = (word) => abLua() !== null && abSays(word);
const abDrop = (k, i) => { edit((x) => { x.own[k] = x.own[k].filter((_, n) => n !== i); if (!x.own[k].length) delete x.own[k]; }); abRender(); };
$('ab-lets').addEventListener('click', (ev) => {
  const b = ev.target.closest('button'); if (!b) return;
  if (b.dataset.del !== undefined) abDrop('lets_go', +b.dataset.del);
  else if (b.dataset.ex !== undefined) abExample('let_go', abLets(ownCur().own)[+b.dataset.ex]);
});
$('ab-part-add').onclick = () => {
  const e = ownCur(); if (!e || !e.own.anims.length) return;
  edit((x) => {
    const l = abList(x.own, 'parts'), n = x.own.anims.length;
    l.push({ name: abFree('part', l), count: 1, anim: n - 1 === x.own.death_anim ? n - 2 : n - 1, hp: 10 });   // (its death is never the first one)
  });
  abRender();
};
$('ab-parts').addEventListener('change', (ev) => {
  const t = ev.target, i = +t.dataset.i, k = t.dataset.k;
  if (t.dataset.ex !== undefined) { const v = t.value; t.value = ''; if (v) abExample(v, abParts(ownCur().own)[+t.dataset.ex]); return; }
  if (!k) return;
  edit((x) => {
    const l = abList(x.own, 'parts'), p = l[i] = Object.assign({}, l[i]), n = x.own.anims.length;
    if (k === 'name') p.name = t.value.trim().toLowerCase();
    else if (k === 'count') p.count = abNum(t, 1, 32767, true) ?? 1;
    else if (k === 'anim') { p.anim = +t.value; if ((p.turned || 1) > n - p.anim) { if (n - p.anim > 1) p.turned = n - p.anim; else delete p.turned; } }
    else if (k === 'turned') { const v = abNum(t, 1, Math.max(1, Math.min(360, n - p.anim)), true) ?? 1; if (v > 1) p.turned = v; else delete p.turned; }
    else if (k === 'hp') p.hp = abNum(t, 0.001, 1e6) ?? 1;
    else if (t.checked) delete p[k]; else p[k] = false;
  });
  abRender();
});
$('ab-parts').addEventListener('click', (ev) => {
  const b = ev.target.closest('button'); if (!b) return;
  if (b.dataset.del !== undefined) abDrop('parts', +b.dataset.del);
  else if (b.dataset.box !== undefined) {
    const own = ownCur().own, a = own.anims[abParts(own)[+b.dataset.box].anim];
    if (!a || !a.keys.length) { status('Its animation has no picture yet', true); return; }
    OWN.frame = a.keys[0][0]; OWN.sel = 0; ownTabShow('frames');
  }
});
for (const id of ['ab-lets-msgs', 'ab-parts-msgs']) $(id).addEventListener('click', abGo);

// ---------------------------------------------------------------- ready states for its script
// A script with its comments (and [[long texts]]) blanked out, every other sign where it was
const abBare = (lua) => lua.replace(/--\[(=*)\[[\s\S]*?\]\1\]|--.*|"(?:\\[\s\S]|[^"\\\n])*"|'(?:\\[\s\S]|[^'\\\n])*'|\[(=*)\[[\s\S]*?\]\2\]/g, (c) => (/^["']/.test(c) ? c : c.replace(/[^\n]/g, ' ')));
// A state added to a script (a new script when there is none yet): body(first) -> its lines, first: the state it goes on to.
// -> { lua, name } or { why }
function abWithState(lua, want, note, body) {
  const code = abBare(lua), m = /\blocal\s+([A-Za-z_]\w*)\s*=\s*hod\.enemy\b/.exec(code);
  if (code.trim() && !m) return { why: 'Its script has no line like local enemy = hod.enemy("…") to add a state to' };
  const v = m ? m[1] : 'enemy';
  let name = want; for (let i = 2; new RegExp(`\\b${name}\\b`).test(code); i++) name = `${want}_${i}`;
  const said = m && new RegExp(`\\b${v}\\.first\\s*=`).test(code), one = (re) => (new RegExp(re).exec(code) || [])[1];
  const first = !m ? name : one(`\\b${v}\\.first\\s*=\\s*["'](\\w+)["']`) || (said ? '' : one(`\\b${v}\\.states\\.(\\w+)\\s*=`) || one(`\\b${v}\\.states\\[\\s*["'](\\w+)["']\\s*\\]\\s*=`) || one(`\\b${v}\\.states\\s*=\\s*\\{\\s*(?:\\[\\s*["'])?(\\w+)`) || (new RegExp(`\\b${v}\\.states\\b(?!\\s*=\\s*\\{\\s*\\})`).test(code) ? '' : name));
  if (!first) return { why: 'Its script names its states in a way this button doesn\'t know: add the state yourself' };
  const state = (m && !said ? `${v}.first = "${first}"   -- needed with two states or more\n\n` : '') + `-- ${note}\n${v}.states.${name} = {\n${body(`return "${first}"`, name)}\n}\n`;
  if (!m) return { name, lua: (lua.trim() ? lua.trimEnd() + '\n\n' : '') + `local enemy = hod.enemy("${luaSlug()}")\n\nenemy.first = "${name}"\n\n${state}` };
  const end = /\n[ \t]*(return\b(?:(?!\bend\b)[^;])*;?\s*)$/.exec(code.replace(/"(?:\\[\s\S]|[^"\\\n])*"|'(?:\\[\s\S]|[^'\\\n])*'/g, (c) => '"'.repeat(c.length))), at = end && end.index + end[0].length - end[1].length;   // (a script that hands its enemy back at its end: before that)
  return { name, lua: end ? `${lua.slice(0, at).trimEnd()}\n\n${state}\n${lua.slice(at)}` : `${lua.trimEnd()}\n\n${state}` };
}
const AB_EXAMPLES = {
  wait: (s) => ['wait_shot', `"${s.name}" hangs in the air over it for a second, then flies off`, (go) =>
    `  on_enter = function(me)\n    me:stop()\n    me:face("player")\n    me:shoot_later("${s.name}", 1, {speed = 180, y = -40})   -- 1: seconds it waits\n  end,\n` +
    `  each_frame = function(me)\n    if me:time_in_state() > 3 then ${go} end\n  end,`],
  let_go: (r) => ['let_one_go', `Lets "${r.name}" go`, (go) =>
    `  on_enter = function(me)\n    me:stop()\n    me:face("player")\n    me:let_go("${r.name}")             -- nothing comes while ${r.at_once === 1 ? 'one of them lives' : `${r.at_once} of them live`}\n  end,\n` +
    `  each_frame = function(me)\n    if me:time_in_state() > 4 then ${go} end\n  end,`],
  circle: (p) => ['circle_' + p.name, `${p.count > 1 ? 'Its parts' : 'Its part'} "${p.name}" ${p.count > 1 ? 'circle' : 'circles'} it`, (go) =>
    `  on_enter = function(me)\n    me:stop()\n    for i = 1, ${p.count} do\n      me:part_mend("${p.name}", i)          -- whole again\n      me:part_show("${p.name}", i, true)\n    end\n  end,\n` +
    `  each_frame = function(me)\n    for i = 1, ${p.count} do\n      local turn = (me:time_in_state() * 120 + i * ${Math.round(360 / p.count * 1000) / 1000}) % 360   -- 120 degrees a second\n` +
    `      local x, y = 60 * math.cos(math.rad(turn)), 60 * math.sin(math.rad(turn)) - 24\n      me:part_move("${p.name}", i, x, y${(p.turned || 1) > 1 ? ', turn' : ''})   -- 60 pixels away; 24: around its middle\n    end\n` +
    `    if me:time_in_state() > 6 then ${go} end\n  end,`],
  front: (p) => ['hold_' + p.name, `It holds "${p.name}" between itself and the player`, (go) =>
    `  on_enter = function(me)\n    me:stop()\n    for i = 1, ${p.count} do\n      me:part_mend("${p.name}", i)          -- whole again\n      me:part_show("${p.name}", i, true)\n    end\n  end,\n` +
    `  each_frame = function(me)\n    me:face("player")\n    local side = me:dx("player") < 0 and -1 or 1\n    for i = 1, ${p.count} do\n      me:part_move("${p.name}", i, side * (${p.count > 1 ? '14 + i * 10' : '24'}), -20)   -- pixels to that side, and up\n    end\n` +
    `    if me:time_in_state() > 6 then ${go} end\n  end,`],
};
// A script kept behind another page would be written over: asked first
const abKeeps = (ai) => !!ai && ai.level !== 'lua' && !!(ai.lua || '').trim() && !confirm('This enemy still has a Lua script, kept from before. Write over it?');
// Its script as Lua, to add to: { lua } or { why }
async function abScript() {
  const e = ownCur(), ai = e.ai || {};
  if (!abAi()) return { why: 'Pick "My AI" in the Behaviour tab first: only a script does this' };
  if (ai.level === 'lua') return { lua: ai.lua || '' };
  if (ai.level === 'script') {
    if (!(ai.script || '').trim()) return { lua: '' };
    const r = await luaOf(ai);
    return r.lua ? { lua: r.lua } : { why: 'Its script has a mistake: mend it in the Behaviour tab first' };
  }
  const r = ai.rules || {};
  if ((!ai.level || ai.level === 'rules') && !(r.setup || []).length && !(r.rules || []).length) return { lua: '' };
  return { why: `Its AI is made on the page ${PAGE_NAMES[ai.level] || 'Rules'}: open the page Script in the Behaviour tab first, which writes it out` };
}
async function abExample(which, row) {
  const e = ownCur(), said = JSON.stringify(e.ai || null);
  if (!row || !row.name) return;
  if (which === 'wait' ? !OS_NAME.test(row.name) : !AB_NAME.test(row.name)) { status('Give it a proper name first', true); return; }
  const had = await abScript();
  if (ownCur() !== e || JSON.stringify(e.ai || null) !== said) return;
  if (had.why) { status(had.why, true); return; }
  const r = abWithState(had.lua, ...AB_EXAMPLES[which](row));
  if (r.why) { status(r.why, true); return; }
  if (abKeeps(e.ai)) return;
  luaSet(r.lua);
  ownTabShow('behaviour');
  status(had.lua.trim() ? `The state "${r.name}" stands at the end of its script: another state goes there with return "${r.name}"` : `A script with the state "${r.name}" is written: change it as you like`);
}

// ---------------------------------------------------------------- Behaviour: whether it starts in the air
const _abBehaviour = obRender;
obRender = function () { _abBehaviour(); abHangs(); };   // eslint-disable-line no-global-assign
const abHangsSay = (own, lua) => post('/api/enemylib/script_hangs', { own, lua });
// Its AI as the Lua the game gets, whatever page it was made on ('': none yet, undefined: it can't be read)
async function abAsLua(ai) {
  const level = ai.level || 'rules', r = ai.rules || {};
  if (level === 'lua') return ai.lua || '';
  if (level === 'script' ? !(ai.script || '').trim() : level === 'rules' && !(r.setup || []).length && !(r.rules || []).length) return '';
  const got = await luaOf(Object.assign({}, ai, { level }));
  return got.lua || undefined;
}
async function abHangs() {
  const e = ownCur(), row = $('ob-hangs-row'); if (!e) return;
  row.classList.toggle('hidden', !abAi());
  if (!abAi()) return;
  const ai = e.ai || {}, said = JSON.stringify(ai), lua = await abAsLua(ai);
  if (ownCur() !== e || JSON.stringify(e.ai || {}) !== said || !abAi()) return;
  const key = JSON.stringify([lua, e.own.rom && [e.own.rom.table, e.own.rom.enemy]]);
  const note = $('ob-hangs-note'), floor = 'It starts on the floor under where a level puts it.';
  if (lua === undefined) { note.textContent = ''; $('ob-hangs').disabled = false; return; }   // (its AI has a mistake: nothing known)
  if (!lua.trim()) { note.textContent = floor; $('ob-hangs').disabled = false; return; }
  if (AB.hangs.key !== key) {
    const tok = ++AB.tok;
    let r; try { r = await abHangsSay(e.own, lua); } catch (err) { return; }
    if (tok !== AB.tok || ownCur() !== e || JSON.stringify(e.ai || {}) !== said) return;
    AB.hangs = { key, on: !!r.hangs };
  }
  note.textContent = AB.hangs.on ? `It hangs in the air where a level puts it: its ${ai.level === 'lua' ? 'first state says so (me:gravity(false))' : 'AI turns gravity off at its start'}.` : floor;
  $('ob-hangs').disabled = AB.hangs.on;
}
// The first state's code with me:gravity(false) at its top; null: not found
function abHangText(lua) {
  const v = (/\blocal\s+([A-Za-z_]\w*)\s*=\s*hod\.enemy\b/.exec(lua) || [])[1]; if (!v) return null;
  const first = (new RegExp(`\\b${v}\\.first\\s*=\\s*["'](\\w+)["']`).exec(lua) || new RegExp(`\\b${v}\\.states\\.(\\w+)\\s*=`).exec(lua) || [])[1]; if (!first) return null;
  const at = new RegExp(`\\b${v}\\.states\\.${first}\\s*=\\s*(function\\s*\\(\\s*(\\w+)\\s*\\)|\\{)`).exec(lua); if (!at) return null;
  const from = at.index + at[0].length, say = (me, ind, rest = '') => `\n${ind}${me}:gravity(false)   -- it hangs in the air where a level puts it` + (/^[ \t]*(\r?\n|$)/.test(rest) ? rest : `\n${ind}${rest.trimStart()}`);
  if (at[2]) return lua.slice(0, from) + say(at[2], '  ', lua.slice(from));
  const next = lua.slice(from).search(new RegExp(`\\b${v}\\.states\\.\\w+\\s*=`)), here = next < 0 ? lua.slice(from) : lua.slice(from, from + next);
  const on = /\bon_enter\s*=\s*function\s*\(\s*(\w+)\s*\)/.exec(here);
  if (on) { const k = from + on.index + on[0].length; return lua.slice(0, k) + say(on[1], '    ', lua.slice(k)); }
  return lua.slice(0, from) + '\n  on_enter = function(me)' + say('me', '    ', '\n') + '  end,' + lua.slice(from);
}
$('ob-hangs').onclick = async () => {
  const e = ownCur(); if (!e) return;
  const had = await abScript(), said = JSON.stringify(e.ai || null);
  if (ownCur() !== e) return;
  if (had.why) { status(had.why, true); return; }
  const text = had.lua.trim() ? abHangText(had.lua) : abWithState('', 'hang', 'It hangs in the air and looks at the player', () => '  on_enter = function(me)\n    me:gravity(false)                   -- it does not fall\n    me:hover()\n  end,\n  each_frame = function(me)\n    me:face("player")\n  end,').lua;
  const r = text ? await abHangsSay(e.own, text).catch(() => null) : null;
  if (ownCur() !== e || JSON.stringify(e.ai || null) !== said) return;
  if (!r || !r.hangs) { status('Write me:gravity(false) yourself, as the first line of its first state: its script is built in a way this button doesn\'t know', true); return; }
  if (abKeeps(e.ai)) return;
  luaSet(text); obRender();
  status('It hangs in the air where a level puts it');
};
// (its AI changed, on whatever page)
function abHangsSoon() { clearTimeout(AB.soon); AB.soon = setTimeout(() => { if (OWN.tab === 'behaviour' && ownCur()) abHangs(); }, 400); }
const _abAiRender = aiRender, _abCheckSoon = aiCheckSoon;
aiRender = function () { const r = _abAiRender(); abHangsSoon(); return r; };   // eslint-disable-line no-global-assign
aiCheckSoon = function (...a) { const r = _abCheckSoon(...a); abHangsSoon(); return r; };   // eslint-disable-line no-global-assign
