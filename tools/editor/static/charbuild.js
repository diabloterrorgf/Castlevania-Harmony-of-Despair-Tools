'use strict';
// Build a Character (docs/research/charhost/CHARACTER_PARTS_DESIGN.md): a parts file (hod-charparts/1) edited here,
// built into a host character .hodmod by the Mod Loader (tools/charhost/charbuild.py, /api/charbuild/*).
const $ = id => document.getElementById(id);
const CB = {frames: {}, chars: [], plan: null, uuids: null, portrait: null, pic: null, hudIcon: null, views: {}, pv: {}, romBodies: [], roms: {}};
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
// the body: one of the 12 ("soma"), or a DS ROM's character ("rom:soma-dos") drawn on the same character's HoD body
const romBody = () => { const v = $('cb-body').value; return v.startsWith('rom:') ? CB.romBodies.find(b => 'rom:' + b.id === v) || null : null; };
const bodyKey = () => { const b = romBody(); return b ? b.twin : $('cb-body').value; };
const romPath = () => { const b = romBody(); return b && CB.roms[b.game] || null; };   // (chosen in this session; never in the parts)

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
  const pick = picks();
  const p = {schema: 'hod-charparts/1', name: $('cb-name').value.trim(),
             frame: f.key, bio: $('cb-bio').value.trim(), stats, move, native_off: off,
             body: Object.assign({from: bodyKey(), pick}, romBody() ? {rom: romBody().id} : {}, CharCustom.art().length ? {art: CharCustom.art()} : {}, CharCustom.artFeet() ? {art_feet: true} : {}), voice: CharVoice.value()};
  const w = {};
  if ($('cb-wname').value.trim()) w.name = $('cb-wname').value.trim();
  if ($('cb-wdesc').value.trim()) w.description = $('cb-wdesc').value.trim();
  if (Object.keys(w).length) p.weapon = w;
  if (CB.uuids) p.uuids = CB.uuids;
  const sets = parseInt($('cb-sets').value, 10);   // (skill sets; extra slot groups only from a loaded parts file)
  if ((sets > 1 && sets <= 16) || (CB.slotGroups && CB.slotGroups.length))
    p.slots = Object.assign({sets: sets > 1 && sets <= 16 ? sets : 1}, CB.slotGroups && CB.slotGroups.length ? {groups: CB.slotGroups} : {});
  const mv = CharMoves.value().concat(CharCustom.value());
  if (mv.length) p.moves = mv;
  const me = CharMech.value();
  if (me.length) p.mechanics = me;
  Object.assign(p, CharFields.value(), CharCostumes.value());
  return p;
}

function picks() {   // (the Looks part's own choices: {motion: animation})
  if (!CB.plan) return Object.assign({}, CB.waiting && CB.waiting.pick);   // (no list to read: the game isn't chosen, or it is on its way)
  const pick = {};
  document.querySelectorAll('#cb-picks select').forEach(s => { if (s.dataset.auto !== s.value) pick[s.dataset.m] = parseInt(s.value, 10); });
  return pick;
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
    '<label title="Buttons: ' + esc(g.buttons.join(', ') || '-') + (g.required ? ' (always off on this frame)' : g.only_openhod ? ' (works in OpenHoD; always off elsewhere)' : '') + '"><input type="checkbox" value="' +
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
  if (keep && keep.voice !== undefined) CharVoice.set(keep.voice); else CharVoice.frameChanged();
}

async function replan(keepPick) {
  const f = frame(), donor = bodyKey(), key = f.key + ' ' + donor, seq = CB.seq = (CB.seq || 0) + 1;
  const late = () => seq !== CB.seq;   // (another frame or body was picked meanwhile: that one's answer counts)
  if (!keepPick && CB.waiting && CB.waiting.key === key) keepPick = CB.waiting.pick;
  CB.waiting = {key, pick: Object.assign({}, keepPick)};   // (kept until its list is there, so Save never loses them)
  CB.plan = null;
  $('cb-picks').innerHTML = '';
  romInfo();
  $('cb-body-info').textContent = 'reading the art…';
  CharCostumes.refresh();
  let plan;
  try {
    plan = await post('/api/charbuild/plan', {frame: f.key, donor, pick: {}});
    if (late()) return;
  } catch (e) {
    if (late()) return;
    $('cb-body-info').textContent = '';
    $('cb-body-moves').classList.add('hidden');
    CharMoves.refresh();
    CharMech.refresh();
    return msg(e.message);
  }
  msg('');
  CB.plan = plan;
  const rows = CB.plan.remaps, alt = rows.filter(r => r[2] !== 'same');
  $('cb-body-info').textContent = donor === f.key ? (romBody() ? 'the frame\'s own animations' : 'the frame\'s own art') :
    (rows.length - alt.length) + ' of ' + CB.plan.frame_motions + ' motions have their own animation in this body' +
    (CB.plan.dropped.length ? '; ' + CB.plan.dropped.length + ' keep the frame\'s' : '');
  const anims = CB.plan.anims.map((n, i) => [i, i + ' ' + n]);
  $('cb-picks').innerHTML = alt.map(([m, a]) => '<tr data-m="' + m + '"><td>' + m + '</td><td class="muted" id="cb-own-' + m + '"></td><td><select data-m="' + m +
    '" data-auto="' + a + '">' + anims.map(([v, t]) => '<option value="' + v + '">' + esc(t) + '</option>').join('') + '</select></td></tr>').join('');
  document.querySelectorAll('#cb-picks select').forEach(s => {
    s.value = (keepPick && keepPick[s.dataset.m] !== undefined) ? keepPick[s.dataset.m] : s.dataset.auto;
    s.onchange = () => { $('cb-pv-motion').value = s.dataset.m; preview(); };
  });
  document.querySelectorAll('#cb-picks tr').forEach(tr => tr.onclick = () => { $('cb-pv-motion').value = tr.dataset.m; preview(); });
  CB.waiting = null;
  $('cb-body-moves').classList.toggle('hidden', !alt.length);
  const ids = rows.length ? rows.map(r => r[0]) : Object.keys(await motionsOf(f.key)).map(Number);
  if (late()) return;
  opts($('cb-pv-motion'), ids.map(m => [m, 'motion ' + m]), $('cb-pv-motion').value || 0);
  if (!$('cb-pv-motion').value && $('cb-pv-motion').options.length) $('cb-pv-motion').selectedIndex = 0;
  CharMoves.refresh();   // (the body's animation names for the moves' pickers)
  CharMech.refresh();
  await preview();
  if (late()) return;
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
// ------------------------------------------------------------------------------------------------ a body from a DS ROM
function romInfo(t) {
  const b = romBody(), p = romPath();
  $('cb-rom').classList.toggle('hidden', !b);
  if (b) $('cb-rom-info').textContent = t || (p ? 'your ' + b.game + ' ROM: ' + p :
    'drawn from your own ' + b.game + ' ROM; until you choose it, the pictures here show the game\'s own ' + b.name);
}
async function romPick() {
  const b = romBody();
  if (!b) return;
  try {
    const {path} = await post('/api/browse', {kind: 'dump:nds-rom'});
    if (path) await romChosen(path);
  } catch (e) { romInfo(e.message); }
}
async function romChosen(path) {
  const b = romBody(), r = await post('/api/charbuild/rom', {path});
  if (!b) return;
  if (!r.characters.includes(b.id)) return romInfo('that is ' + r.game + ': ' + b.name + ' needs ' + b.game);
  CB.roms[b.game] = path;
  await replan(picks());
}
async function romView(b, path) {   // (the twin's data with the ROM's pictures: the same animation numbers)
  const k = 'rom:' + b.id + ':' + path;
  if (!CB.views[k]) {
    CB.views[k] = (async () => {
      const base = await view(b.twin), r = await post('/api/charbuild/rom_view', {path, character: b.id}), img = new Image();
      img.src = 'data:image/png;base64,' + r.sheet;
      await img.decode();
      return {d: Object.assign({}, base.d, r.d), img};
    })();
    CB.views[k].catch(() => { delete CB.views[k]; });   // (tried again next time)
  }
  return CB.views[k];
}
function bodyView() {
  const b = romBody(), p = romPath();
  return b && p ? romView(b, p).catch(e => { romInfo(e.message); return view(b.twin); }) : view(bodyKey());
}

async function motionsOf(key) {
  const v = await view(key).catch(() => null), out = {};
  if (v) for (const m of v.d.motions || []) if (m.anim !== null && m.anim !== undefined) out[m.id] = m.anim;
  return out;
}
async function preview() {
  const f = frame(), donor = bodyKey(), m = parseInt($('cb-pv-motion').value, 10);
  document.querySelectorAll('#cb-picks tr').forEach(tr => tr.classList.toggle('sel', +tr.dataset.m === m));
  const own = await motionsOf(f.key), late = () => f !== frame() || donor !== bodyKey();
  if (late()) return;
  const pick = document.querySelector('#cb-picks select[data-m="' + m + '"]');
  let anim = null;
  if (donor === f.key) anim = own[m];
  else if (pick) anim = parseInt(pick.value, 10);
  else if (CB.plan) { const r = CB.plan.remaps.find(r => r[0] === m); anim = r ? r[1] : null; }
  const fv = await view(f.key).catch(() => null), bv = await bodyView().catch(() => null);
  if (late()) return;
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
  const up = (CB.plan && CB.plan.up) || 0;   // (the build draws a body from another height that much higher)
  const fr = drawOne(cv, {v, a}, t, Object.assign({}, o, {y: o.y - up * o.z}));
  return fr ? {boxes: (fr.boxes || []).map(b => Object.assign({}, b, {y: b.y - up}))} : false;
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
async function build(renamed) {
  const b = $('cb-build');
  if (CB.portrait && !CB.hudIcon) {
    $('cb-notes').innerHTML = '<li class="bad">Portrait: drag a square over the head in your picture first. The game shows that part beside the life bar.</li>';
    return;
  }
  b.disabled = true;
  $('cb-notes').innerHTML = '<li class="muted">Building…</li>';
  try {
    const j = await post('/api/charbuild/make', {parts: parts(), portrait: CB.portrait, hud_icon: CB.portrait ? CB.hudIcon : null, rom: romPath(),
                                                      renamed: renamed === true});
    if (j.renamed !== undefined) return askRenamed(j.renamed);
    CB.uuids = j.parts.uuids;
    $('cb-notes').innerHTML = '<li class="ok">Added to the Mod Loader: <b>' + esc(j.title) + '</b> (' + esc(j.id) + ', ' +
      Math.round(j.bytes / 1024) + ' KB). ' + (romBody() ? 'Its files are being taken from your ROM. ' : '') + 'Turn it on in the Mod Loader\'s Mods list (◀, then Install) and start the game there.</li>' +
      j.notes.map(n => '<li class="muted">' + esc(n) + '</li>').join('');
  } catch (e) {
    $('cb-notes').innerHTML = '<li class="bad">' + esc(e.message) + '</li>';
  } finally {
    b.disabled = false;
  }
}
// the Mod Loader has this character under another name: the same one with a new name, or one more?
function askRenamed(old) {
  $('cb-notes').innerHTML = '<li class="bad">This character is in the Mod Loader as <b>' + esc(old) + '</b>. Is it the same one with a new name, or another one?</li>' +
    '<li><button type="button" id="cb-rename">Rename it (its save data stays)</button> <button type="button" id="cb-another">Make a new character</button></li>';
  $('cb-rename').onclick = () => build(true);
  $('cb-another').onclick = async () => {   // (an identity of its own; the first one's again when nothing was built)
    const was = CB.uuids, looksBack = CharCostumes.newIds();
    CB.uuids = null;
    await build();
    if (!CB.uuids) { CB.uuids = was; looksBack(); }
  };
}
function save() {
  const p = parts();
  if (CB.portrait) { p.portrait = CB.portrait; if (CB.hudIcon) p.hud_icon = CB.hudIcon; }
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
  $('cb-name').value = p.name || ''; $('cb-bio').value = p.bio || '';
  $('cb-frame').value = p.frame;
  const w = p.weapon || {};
  $('cb-wname').value = w.name || ''; $('cb-wdesc').value = w.description || '';
  CB.uuids = Array.isArray(p.uuids) && p.uuids.every(u => typeof u === 'string') ? p.uuids : null;
  const sl = p.slots && typeof p.slots === 'object' ? p.slots : {};
  $('cb-sets').value = Number.isInteger(sl.sets) && sl.sets >= 1 && sl.sets <= 16 ? sl.sets : 1;
  CB.slotGroups = Array.isArray(sl.groups) ? sl.groups : null;   // (kept as loaded: the build checks them)
  if (!Array.isArray(p.native_off) || !p.native_off.every(g => typeof g === 'string')) p.native_off = [];
  if (!p.body || typeof p.body !== 'object') p.body = {};
  if (typeof p.body.pick !== 'object' || Array.isArray(p.body.pick)) p.body.pick = undefined;
  fillFrame(p);
  CharMech.set(p.mechanics);
  CharMoves.set(Array.isArray(p.moves) ? p.moves : []);
  CharFields.set(p);
  CharCostumes.set(p.costumes, p.looks);
  CharCustom.setArt(Array.isArray(p.body.art) ? p.body.art : [], p.body.art_feet === true);   // (before the moves: their "art:<name>" picks)
  CharCustom.set(Array.isArray(p.moves) ? p.moves.filter(m => m && m.custom) : []);
  $('cb-body').value = (p.body.rom && CB.romBodies.some(b => b.id === p.body.rom)) ? 'rom:' + p.body.rom : p.body.from || p.frame;
  const pic = loadPortrait(p);
  msg('');
  await replan(p.body && p.body.pick);
  await pic;
}
async function loadPortrait(p) {   // (never the portrait of the character that was open before)
  const n = CB.loads = (CB.loads || 0) + 1;
  $('cb-portrait').value = '';
  setPortrait(null, null, 'the placeholder figure (this parts file has no portrait; older versions did not save it)');
  if (typeof p.portrait !== 'string' || !p.portrait) return;
  try {
    const b = Uint8Array.from(atob(p.portrait), c => c.charCodeAt(0));
    const bm = await createImageBitmap(new Blob([b], {type: 'image/png'}));
    if (n !== CB.loads) return;   // (another parts file was opened meanwhile)
    setPortrait(p.portrait, bm, 'from the parts file (' + Math.round(b.length / 1024) + ' KB)');
  } catch (e) { return n === CB.loads && setPortrait(null, null, 'the parts file\'s portrait can\'t be read: the placeholder figure is used'); }
  const h = p.hud_icon;
  if (Array.isArray(h) && h.length === 4 && h.every(v => typeof v === 'number' && v >= 0 && v <= 1) && h[0] < h[2] && h[1] < h[3]) { CB.hudIcon = h; drawHead(); }
}

// ------------------------------------------------------------------------------------------------ the head in the portrait
// CB.pic: the chosen picture, decoded; CB.hudIcon: [left, top, right, bottom] of it (0 to 1), a square in pixels, or null
function setPortrait(b64, pic, text) {
  CB.portrait = b64; CB.pic = pic; CB.hudIcon = null;
  $('cb-portrait-info').textContent = text;
  $('cb-head').classList.toggle('hidden', !pic);
  if (pic) {
    const k = Math.min(260 / pic.width, 320 / pic.height), c = $('cb-head-pic');
    c.width = Math.max(1, Math.round(pic.width * k)); c.height = Math.max(1, Math.round(pic.height * k));
  }
  drawHead();
}
function drawHead() {
  const c = $('cb-head-pic'), g = c.getContext('2d'), f = $('cb-head-face'), h = f.getContext('2d'), p = CB.pic, b = CB.hudIcon;
  g.clearRect(0, 0, c.width, c.height);
  h.clearRect(0, 0, f.width, f.height);
  $('cb-head-info').textContent = b ? 'This is the head the game shows. Drag again to change it.' : 'No head marked yet.';
  if (!p) return;
  g.drawImage(p, 0, 0, c.width, c.height);
  if (!b) return;
  const x = b[0] * c.width, y = b[1] * c.height, w = (b[2] - b[0]) * c.width, t = (b[3] - b[1]) * c.height;
  g.lineWidth = 3; g.strokeStyle = '#000'; g.strokeRect(x, y, w, t);
  g.lineWidth = 1; g.strokeStyle = '#ffe65a'; g.strokeRect(x, y, w, t);
  h.drawImage(p, b[0] * p.width, b[1] * p.height, (b[2] - b[0]) * p.width, (b[3] - b[1]) * p.height, 0, 0, f.width, f.height);
}
// the square dragged from (x0, y0) to (x1, y1) on the canvas, kept inside the picture; under 8 pixels it is only a click
function headBox(x0, y0, x1, y1) {
  const c = $('cb-head-pic'), sx = x1 < x0 ? -1 : 1, sy = y1 < y0 ? -1 : 1;
  const n = Math.min(Math.max(Math.abs(x1 - x0), Math.abs(y1 - y0)), sx < 0 ? x0 : c.width - x0, sy < 0 ? y0 : c.height - y0);
  if (n < 8) return null;
  const l = Math.min(x0, x0 + sx * n), t = Math.min(y0, y0 + sy * n), part = v => Math.min(1, Math.max(0, Math.round(v * 10000) / 10000));
  return [part(l / c.width), part(t / c.height), part((l + n) / c.width), part((t + n) / c.height)];
}
function mountHead() {
  const c = $('cb-head-pic');
  let from = null;
  const at = e => { const r = c.getBoundingClientRect(), s = c.clientLeft;
                    return [Math.min(c.width, Math.max(0, e.clientX - r.left - s)), Math.min(c.height, Math.max(0, e.clientY - r.top - s))]; };
  c.onpointerdown = e => { from = at(e); try { c.setPointerCapture(e.pointerId); } catch (x) { /* (a made-up event of the suite) */ } e.preventDefault(); };
  c.onpointermove = e => { const b = from && headBox(...from, ...at(e)); if (b) { CB.hudIcon = b; drawHead(); } };
  c.onpointerup = c.onpointercancel = () => { from = null; };
}

async function init() {
  try {
    const j = await getJSON('/api/charbuild/frames');
    j.frames.forEach(f => CB.frames[f.key] = f);
    CB.chars = j.characters;
    CB.romBodies = j.rom_bodies || [];
    Object.assign(CB.roms, j.linked_roms || {});   // (linked in Settings > Your games: used without asking)
  } catch (e) { return msg(e.message); }
  opts($('cb-frame'), Object.values(CB.frames).map(f => [f.key, f.name]), 'jonathan');
  opts($('cb-body'), CB.chars.map(c => [c.key, c.name]));
  $('cb-body').insertAdjacentHTML('beforeend', '<optgroup label="From your own DS ROM">' + CB.romBodies.map(b =>
    '<option value="rom:' + esc(b.id) + '">' + esc(b.name + ' (' + b.game + ')') + '</option>').join('') + '</optgroup>');
  $('cb-body').value = 'jonathan';
  $('cb-rom-pick').onclick = romPick;
  opts($('cb-stats-from'), CB.chars.map(c => [c.key, c.name]), 'jonathan');
  CharVoice.mount({frame: () => frame(), chars: () => CB.chars, change: () => CharCustom.refresh()});
  fillFrame(null);
  CharCustom.mount($('cb-custom'), {voices: () => CharVoice.extras(), anims: () => (CB.plan ? CB.plan.anims : []), change: () => { CharMoves.refresh(); CharMech.refresh(); }, drawAnim, animStrikes, floor: () => (CB.plan && CB.plan.floor) || 0});
  await CharMoves.mount($('cb-moves-lib'), {frame: () => frame().key, anims: () => (CB.plan ? CB.plan.anims : []),
                                         extra: () => CharCustom.states() + CharMech.slots(), borrowed: () => CharMech.slots(),
                                         change: () => CharMech.refresh(),
                                         names: () => Object.fromEntries(CB.chars.map(c => [c.key, c.name]))});
  CharMech.mount($('cb-mech'), {frame: () => frame(), anims: () => (CB.plan ? CB.plan.anims : []), room: () => CharMoves.room(),
                                offBox: g => document.querySelector('#cb-off input[value="' + g + '"]'),
                                change: () => CharMoves.refresh()});
  CharFields.mount({frame: () => frame()});
  CharCostumes.mount({body: () => $('cb-body').value, source: () => ({body: bodyKey(), rom: romPath() ? romBody().id : null, path: romPath()}),
                      bodyName: () => (romBody() || CB.frames[bodyKey()] || {}).name || ''});
  $('cb-frame').onchange = () => { fillFrame(null); CharMech.refresh(); CharMoves.refresh(); CharFields.refresh(); replan(); };
  $('cb-body').onchange = () => replan();
  $('cb-pv-motion').onchange = preview;
  $('cb-stats-copy').onclick = () => {
    const s = CB.frames[$('cb-stats-from').value].stats;
    Object.keys(frame().stats).forEach(k => { if (s[k] !== undefined) $('cb-st-' + k).value = s[k]; });
  };
  $('cb-build').onclick = () => build();
  $('cb-save').onclick = save;
  $('cb-load').onclick = () => $('cb-file').click();
  $('cb-file').onchange = e => { if (e.target.files[0]) load(e.target.files[0]); e.target.value = ''; };
  $('cb-portrait').onchange = async e => {
    const f = e.target.files[0];
    if (!f) return;
    const b = new Uint8Array(await f.arrayBuffer());
    let s = '';
    for (let i = 0; i < b.length; i += 0x8000) s += String.fromCharCode.apply(null, b.subarray(i, i + 0x8000));
    let pic;
    try { pic = await createImageBitmap(f); } catch (x) { e.target.value = ''; return setPortrait(null, null, f.name + ' can\'t be read as a picture: the placeholder figure is used'); }
    setPortrait(btoa(s), pic, f.name + ' (' + Math.round(b.length / 1024) + ' KB)');
  };
  mountHead();
  $('cb-portrait-clear').onclick = () => { $('cb-portrait').value = ''; setPortrait(null, null, 'the placeholder figure'); };
  requestAnimationFrame(tick);
  await replan();
}
init();
