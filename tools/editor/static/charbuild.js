'use strict';
// Build a Character (docs/research/charhost/CHARACTER_PARTS_DESIGN.md): a parts file (hod-charparts/1) edited here,
// built into a host character .hodmod by the Mod Loader (tools/charhost/charbuild.py, /api/charbuild/*).
const $ = id => document.getElementById(id);
const CB = {frames: {}, chars: [], plan: null, uuids: null, portrait: null, views: {}, pv: {}};
const STAT_NAMES = {hp: 'HP', mp: 'MP', stat_0: 'stat 0', stat_1: 'stat 1', stat_2: 'stat 2', stat_3: 'stat 3', stat_4: 'stat 4'};
const MOVE_NAMES = {walk_speed: 'Walk speed', jump_velocity: 'Jump height', gravity_scale: 'Gravity', air_jumps_max: 'Air jumps'};

function esc(s) { return String(s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c])); }
function msg(t) { $('cv-msg').textContent = t || ''; $('cv-msg').classList.toggle('hidden', !t); }
async function getJSON(u) {
  const r = await fetch(u, {cache: 'no-store'});
  const j = await r.json().catch(() => ({error: 'bad answer (' + r.status + ')'}));
  if (!r.ok || j.error) throw new Error(j.error || r.statusText);
  return j;
}
async function post(u, body) {
  const r = await fetch(u, {method: 'POST', headers: {'Content-Type': 'application/json', 'X-HoD-Loader': '1'},
                            body: JSON.stringify(body)});
  const j = await r.json().catch(() => ({error: 'bad answer (' + r.status + ')'}));
  if (!r.ok || j.error) throw new Error(j.error || r.statusText);
  return j;
}
function opts(sel, list, value) {
  sel.innerHTML = list.map(([v, t, dis]) => '<option value="' + esc(v) + '"' + (dis ? ' disabled' : '') + '>' + esc(t) + '</option>').join('');
  if (value !== undefined) sel.value = value;
}
const frame = () => CB.frames[$('cb-frame').value];

// ------------------------------------------------------------------------------------------------ the parts
function parts() {
  const f = frame(), stats = {}, move = {}, off = [];
  for (const k of Object.keys(f.stats)) {
    const v = parseInt($('cb-st-' + k).value, 10);
    if (!isNaN(v) && v !== f.stats[k]) stats[k] = v;
  }
  for (const k of Object.keys(f.move)) {
    const v = parseFloat($('cb-mv-' + k).value);
    const d = f.move[k];
    if (d.kind === 'scale' ? v !== 1 : v !== d.native) move[k] = d.kind === 'scale' ? v : Math.round(v);
  }
  document.querySelectorAll('#cb-off input:checked').forEach(c => off.push(c.value));
  const pick = {};
  document.querySelectorAll('#cb-picks select').forEach(s => { if (s.dataset.auto !== s.value) pick[s.dataset.m] = parseInt(s.value, 10); });
  const p = {schema: 'hod-charparts/1', name: $('cb-name').value.trim(), seat: parseInt($('cb-seat').value, 10),
             frame: f.key, bio: $('cb-bio').value.trim(), stats, move, native_off: off,
             body: Object.assign({from: $('cb-body').value, pick}, CharCustom.art().length ? {art: CharCustom.art()} : {}), voice: $('cb-voice').value ? {from: $('cb-voice').value} : null};
  const w = {};
  if ($('cb-wname').value.trim()) w.name = $('cb-wname').value.trim();
  if ($('cb-wdesc').value.trim()) w.description = $('cb-wdesc').value.trim();
  if ($('cb-windex').value) w.index = parseInt($('cb-windex').value, 10);
  if (Object.keys(w).length) p.weapon = w;
  if (CB.uuids) p.uuids = CB.uuids;
  const mv = CharMoves.value().concat(CharCustom.value());
  if (mv.length) p.moves = mv;
  return p;
}

function num(v, d) {   // (a loaded parts file's value: a finite number or the default, never text)
  const n = Number(v);
  return (v !== null && v !== '' && v !== undefined && Number.isFinite(n)) ? n : d;
}

function fillFrame(keep) {
  const f = frame();
  $('cb-frame-info').textContent = f.slots + ' free slots for scripted moves' + (f.plays_voices ? '' : ', no voices') +
    (f.equipment ? '' : ', no weapon');
  $('cb-off').innerHTML = '<span class="muted">Turn off:</span> ' + f.native_off.map(g =>
    '<label title="Buttons: ' + esc(g.buttons.join(', ') || '-') + (g.required ? ' (always off on this frame)' : '') + '"><input type="checkbox" value="' +
    esc(g.group) + '"' + (g.required ? ' disabled' : '') + ((keep && keep.native_off || []).includes(g.group) ? ' checked' : '') + '> ' + esc(g.group) + '</label>').join(' ');
  $('cb-stats').innerHTML = Object.keys(f.stats).map(k => '<label>' + STAT_NAMES[k] + ' <input type="number" id="cb-st-' + k +
    '" min="0" max="' + (k === 'hp' || k === 'mp' ? 9999 : 255) + '" value="' + num(keep && keep.stats && keep.stats[k], f.stats[k]) + '"></label>').join('');
  $('cb-move').innerHTML = Object.entries(f.move).map(([k, d]) => {
    const scale = d.kind === 'scale', v = num(keep && keep.move && keep.move[k], scale ? 1 : d.native);
    return '<div class="cb-row"><label style="min-width:9em">' + (MOVE_NAMES[k] || k) + '</label><input type="range" id="cb-mv-' + k +
      '" min="' + d.range[0] + '" max="' + d.range[1] + '" step="' + (scale ? 0.05 : 1) + '" value="' + v +
      '"><span id="cb-mvv-' + k + '" class="small">' + v + (scale ? 'x' : '') + '</span></div>';
  }).join('');
  Object.keys(f.move).forEach(k => $('cb-mv-' + k).oninput = e => {
    $('cb-mvv-' + k).textContent = e.target.value + (f.move[k].kind === 'scale' ? 'x' : '');
  });
  $('cb-weapon-part').classList.toggle('hidden', !f.equipment);
  const voiced = CB.chars.filter(c => c.voiced);
  opts($('cb-voice'), f.plays_voices ? voiced.map(c => [c.key, c.name]).concat([['', "the frame's own"]]) : [['', 'none (this frame plays no voices)']],
       f.plays_voices ? ((keep && keep.voice !== undefined) ? (keep.voice ? keep.voice.from : '') : (CB.frames[f.key].voiced ? f.key : voiced[0].key)) : '');
  $('cb-voice').disabled = !f.plays_voices;
}

async function replan(keepPick) {
  const f = frame(), donor = $('cb-body').value;
  $('cb-body-info').textContent = 'reading the art…';
  try {
    CB.plan = await post('/api/charbuild/plan', {frame: f.key, donor, pick: {}});
  } catch (e) {
    CB.plan = null;
    $('cb-body-info').textContent = '';
    $('cb-body-moves').classList.add('hidden');
    CharMoves.refresh();
    return msg(e.message);
  }
  msg('');
  const rows = CB.plan.remaps, alt = rows.filter(r => r[2] !== 'same');
  $('cb-body-info').textContent = donor === f.key ? 'the frame\'s own art' :
    (rows.length - alt.length) + ' of ' + CB.plan.frame_motions + ' motions have their own animation in this body' +
    (CB.plan.dropped.length ? '; ' + CB.plan.dropped.length + ' keep the frame\'s (at most 128)' : '');
  const anims = CB.plan.anims.map((n, i) => [i, i + ' ' + n]);
  $('cb-picks').innerHTML = alt.map(([m, a]) => '<tr data-m="' + m + '"><td>' + m + '</td><td class="muted" id="cb-own-' + m + '"></td><td><select data-m="' + m +
    '" data-auto="' + a + '">' + anims.map(([v, t]) => '<option value="' + v + '">' + esc(t) + '</option>').join('') + '</select></td></tr>').join('');
  document.querySelectorAll('#cb-picks select').forEach(s => {
    s.value = (keepPick && keepPick[s.dataset.m] !== undefined) ? keepPick[s.dataset.m] : s.dataset.auto;
    s.onchange = () => { $('cb-pv-motion').value = s.dataset.m; preview(); };
  });
  document.querySelectorAll('#cb-picks tr').forEach(tr => tr.onclick = () => { $('cb-pv-motion').value = tr.dataset.m; preview(); });
  $('cb-body-moves').classList.toggle('hidden', !alt.length);
  opts($('cb-pv-motion'), (rows.length ? rows.map(r => r[0]) : Object.keys(await motionsOf(f.key)).map(Number)).map(m => [m, 'motion ' + m]), $('cb-pv-motion').value || 0);
  if (!$('cb-pv-motion').value && $('cb-pv-motion').options.length) $('cb-pv-motion').selectedIndex = 0;
  CharMoves.refresh();   // (the body's animation names for the moves' pickers)
  await preview();
  CharCustom.refresh();   // (after preview(): it reads the new body's art and attack boxes)
}

// ------------------------------------------------------------------------------------------------ preview
async function view(key) {   // the Character Viewer's data and sheet of a base character
  if (!CB.views[key]) {
    CB.views[key] = (async () => {
      const d = await getJSON('/api/charview/data?key=' + encodeURIComponent(key));
      const img = new Image();
      img.src = '/api/charview/sheet?key=' + encodeURIComponent(key);
      await img.decode().catch(() => null);
      return {d, img};
    })();
  }
  return CB.views[key];
}
async function motionsOf(key) {
  const v = await view(key).catch(() => null), out = {};
  if (v) for (const m of v.d.motions || []) if (m.anim !== null && m.anim !== undefined) out[m.id] = m.anim;
  return out;
}
async function preview() {
  const f = frame(), donor = $('cb-body').value, m = parseInt($('cb-pv-motion').value, 10);
  document.querySelectorAll('#cb-picks tr').forEach(tr => tr.classList.toggle('sel', +tr.dataset.m === m));
  const own = await motionsOf(f.key);
  const pick = document.querySelector('#cb-picks select[data-m="' + m + '"]');
  let anim = null;
  if (donor === f.key) anim = own[m];
  else if (pick) anim = parseInt(pick.value, 10);
  else if (CB.plan) { const r = CB.plan.remaps.find(r => r[0] === m); anim = r ? r[1] : null; }
  const fv = await view(f.key).catch(() => null), bv = await view(donor).catch(() => null);
  CB.bodyView = bv;   // (the move editor's preview draws the body's animations from it)
  CB.pv = {frame: fv && own[m] !== undefined ? {v: fv, a: fv.d.anims[own[m]]} : null,
           body: bv && anim !== null && anim !== undefined ? {v: bv, a: bv.d.anims[anim]} : null, t0: performance.now()};
  $('cb-pv-frame-cap').textContent = f.name + "'s own" + (CB.pv.frame ? ': ' + CB.pv.frame.a.name : ' (none)');
  $('cb-pv-body-cap').textContent = 'yours' + (CB.pv.body ? ': ' + CB.pv.body.a.name : ' (none)');
  document.querySelectorAll('#cb-picks td[id^="cb-own-"]').forEach(td => {
    const mm = +td.id.slice(7); td.textContent = own[mm] !== undefined && fv && fv.d.anims[own[mm]] ? fv.d.anims[own[mm]].name : '';
  });
}
function drawOne(cv, p, t, o) {   // o: {x, y, z} the pivot on the canvas and the zoom (the move editor's; it clears)
  const g = cv.getContext('2d');
  if (!o) g.clearRect(0, 0, cv.width, cv.height);
  if (!p || !p.a || !p.a.keys.length) return null;
  const keys = p.a.keys, total = keys.reduce((s, k) => s + Math.max(1, k[1]), 0);
  let at = Math.floor(t * 60) % total, k = 0;
  while (at >= Math.max(1, keys[k][1])) { at -= Math.max(1, keys[k][1]); k++; }
  const fr = p.v.d.frames[keys[k][0]];
  if (!fr || !p.v.img.complete) return null;
  g.imageSmoothingEnabled = false;
  const z = o ? o.z : 1.5, x0 = o ? o.x : cv.width / 2, y0 = o ? o.y : cv.height * 0.8;
  g.drawImage(p.v.img, fr.x, fr.y, fr.w, fr.h, x0 + fr.ox * z, y0 + fr.oy * z, fr.w * z, fr.h * z);
  return fr;
}
// the move editor's preview: the body's animation `anim` at t seconds, its pivot at o {x, y, z}; the frame drawn (its
// boxes from the pivot: {role, x, y, w, h}) or false when not drawn
function drawAnim(cv, anim, t, o) {
  const v = CB.bodyView, a = v && v.d.anims[anim];
  if (!a || !a.keys.length || !v.img.complete) return false;
  return drawOne(cv, {v, a}, t, o) || false;
}
// how many keys of the body's animation `anim` carry an attack box of their own (the plan's "strikes": 0 when none)
function animStrikes(anim) { return CB.plan && CB.plan.strikes ? CB.plan.strikes[String(anim)] || 0 : 0; }
function tick(now) {
  const t = (now - (CB.pv.t0 || now)) / 1000;
  drawOne($('cb-pv-frame'), CB.pv.frame, t);
  drawOne($('cb-pv-body'), CB.pv.body, t);
  requestAnimationFrame(tick);
}

// ------------------------------------------------------------------------------------------------ build, files
async function build() {
  const b = $('cb-build');
  b.disabled = true;
  $('cb-notes').innerHTML = '<li class="muted">Building…</li>';
  try {
    const j = await post('/api/charbuild/make', {parts: parts(), portrait: CB.portrait});
    CB.uuids = j.parts.uuids;
    $('cb-notes').innerHTML = '<li class="ok">Added to the Mod Loader: <b>' + esc(j.title) + '</b> (' + esc(j.id) + ', ' +
      Math.round(j.bytes / 1024) + ' KB). Turn it on in the Mod Loader\'s game mods and start.</li>' +
      j.notes.map(n => '<li class="muted">' + esc(n) + '</li>').join('');
  } catch (e) {
    $('cb-notes').innerHTML = '<li class="bad">' + esc(e.message) + '</li>';
  } finally {
    b.disabled = false;
  }
}
function save() {
  const p = parts();
  if (!p.uuids) { p.uuids = [crypto.randomUUID(), crypto.randomUUID(), crypto.randomUUID()]; CB.uuids = p.uuids; }
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([JSON.stringify(p, null, 1)], {type: 'application/json'}));
  a.download = (p.name || 'character').replace(/[^A-Za-z0-9_-]+/g, '_') + '.charparts.json';
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
async function load(file) {
  let p;
  try { p = JSON.parse(await file.text()); } catch (e) { return msg('not a parts file: ' + e.message); }
  if (!p || p.schema !== 'hod-charparts/1' || !CB.frames[p.frame]) return msg('not a parts file (hod-charparts/1)');
  $('cb-name').value = p.name || ''; $('cb-bio').value = p.bio || ''; $('cb-seat').value = p.seat || 13;
  $('cb-frame').value = p.frame;
  const w = p.weapon || {};
  $('cb-wname').value = w.name || ''; $('cb-wdesc').value = w.description || ''; $('cb-windex').value = w.index || '';
  CB.uuids = Array.isArray(p.uuids) && p.uuids.every(u => typeof u === 'string') ? p.uuids : null;
  if (!Array.isArray(p.native_off) || !p.native_off.every(g => typeof g === 'string')) p.native_off = [];
  if (!p.body || typeof p.body !== 'object') p.body = {};
  if (typeof p.body.pick !== 'object' || Array.isArray(p.body.pick)) p.body.pick = undefined;
  fillFrame(p);
  CharMoves.set(Array.isArray(p.moves) ? p.moves : []);
  CharCustom.setArt(Array.isArray(p.body.art) ? p.body.art : []);   // (before the moves: their "art:<name>" picks)
  CharCustom.set(Array.isArray(p.moves) ? p.moves.filter(m => m && m.custom) : []);
  $('cb-body').value = (p.body && p.body.from) || p.frame;
  msg('');
  await replan(p.body && p.body.pick);
}

async function init() {
  try {
    const j = await getJSON('/api/charbuild/frames');
    j.frames.forEach(f => CB.frames[f.key] = f);
    CB.chars = j.characters;
  } catch (e) { return msg(e.message); }
  opts($('cb-frame'), Object.values(CB.frames).map(f => [f.key, f.name]), 'jonathan');
  opts($('cb-body'), CB.chars.map(c => [c.key, c.name]), 'jonathan');
  opts($('cb-stats-from'), CB.chars.map(c => [c.key, c.name]), 'jonathan');
  fillFrame(null);
  CharCustom.mount($('cb-custom'), {anims: () => (CB.plan ? CB.plan.anims : []), change: () => CharMoves.refresh(), drawAnim, animStrikes});
  await CharMoves.mount($('cb-moves-lib'), {frame: () => frame().key, anims: () => (CB.plan ? CB.plan.anims : []),
                                         extra: () => CharCustom.states(),
                                         names: () => Object.fromEntries(CB.chars.map(c => [c.key, c.name]))});
  $('cb-frame').onchange = () => { fillFrame(null); CharMoves.refresh(); replan(); };
  $('cb-body').onchange = () => replan();
  $('cb-pv-motion').onchange = preview;
  $('cb-stats-copy').onclick = () => {
    const s = CB.frames[$('cb-stats-from').value].stats;
    Object.keys(frame().stats).forEach(k => { if (s[k] !== undefined) $('cb-st-' + k).value = s[k]; });
  };
  $('cb-build').onclick = build;
  $('cb-save').onclick = save;
  $('cb-load').onclick = () => $('cb-file').click();
  $('cb-file').onchange = e => { if (e.target.files[0]) load(e.target.files[0]); e.target.value = ''; };
  $('cb-portrait').onchange = async e => {
    const f = e.target.files[0];
    if (!f) return;
    const b = new Uint8Array(await f.arrayBuffer());
    let s = '';
    for (let i = 0; i < b.length; i += 0x8000) s += String.fromCharCode.apply(null, b.subarray(i, i + 0x8000));
    CB.portrait = btoa(s);
    $('cb-portrait-info').textContent = f.name + ' (' + Math.round(b.length / 1024) + ' KB)';
  };
  $('cb-portrait-clear').onclick = () => { CB.portrait = null; $('cb-portrait').value = ''; $('cb-portrait-info').textContent = 'the placeholder figure'; };
  requestAnimationFrame(tick);
  await replan();
}
init();
