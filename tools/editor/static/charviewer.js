// The Character Viewer (/characters, served by the Mod Loader through hodlib/charviewer.py). Read-only.
// The data model: docs/research/CHARACTER_VIEWER_DESIGN.md section 5. The animation clock: spriteanim.js.
'use strict';
const $ = id => document.getElementById(id);
const CV = window.CV = {list: [], key: '', D: null, img: null, clip: null, item: null, playing: true, seconds: 0,
  last: 0, lastKey: -1, lastPass: -1, audio: {}, played: [], W: {list: [], cur: null, D: null, img: null}};
// Weapon classes (the weapon table's record +4; docs/research/CHARACTER_VIEWER_DESIGN.md 9.1)
const WCLASS = {2: 'short sword', 4: 'sword', 5: 'sword', 6: 'rapier', 8: 'katana', 9: 'axe', 10: 'knuckles', 11: 'club',
  12: 'throwing', 14: 'shield', 15: 'staff', 16: 'book', 17: 'whip', 18: 'spear'};
function wclass(c) { return c === null || c === undefined ? 'utility' : (WCLASS[c] || 'class') + ' ' + c; }
const SWING_STATES = [23, 24, 25];   // the weapon attack states (stand, crouch, air) the exe's attack request enters

function esc(s) { return String(s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c])); }
async function getJSON(u) {
  const r = await fetch(u, {cache: 'no-store'});
  const j = await r.json().catch(() => ({error: 'bad answer (' + r.status + ')'}));
  if (!r.ok || j.error) throw new Error(j.error || r.statusText);
  return j;
}
// A "Save ..." link: the same-origin API address with a file name, so the browser saves it (null url = hidden).
function saveLink(id, url, name) {
  const a = $(id);
  a.classList.toggle('hidden', !url);
  if (url) { a.href = url; a.download = String(name).replace(/[^\w.-]+/g, '_'); } else a.removeAttribute('href');
}
function msg(t) { $('cv-msg').textContent = t || ''; $('cv-msg').classList.toggle('hidden', !t); }

// ---------------------------------------------------------------- loading
async function init() {
  try {
    const j = await getJSON('/api/charview/list');
    CV.list = j.characters;
    $('cv-fps').innerHTML = j.fps.map(f => '<option' + (f === 60 ? ' selected' : '') + '>' + f + '</option>').join('');
    const pick = $('cv-pick');
    const grp = (kind, label) => {
      const rows = CV.list.filter(c => c.kind === kind);
      if (!rows.length) return '';
      return '<optgroup label="' + label + '">' + rows.map(c => '<option value="' + esc(c.key) + '"' + (c.ok ? '' : ' disabled') +
        '>' + esc(c.name) + (c.kind === 'custom' ? ' (' + esc(c.mod.title) + ', on ' + esc(c.host) + ')' : '') +
        (c.ok ? '' : ' — ' + esc(c.why)) + '</option>').join('') + '</optgroup>';
    };
    pick.innerHTML = grp('base', 'Game characters') + grp('custom', 'Custom characters (installed mods)');
    const want = new URLSearchParams(location.search).get('key');
    const first = CV.list.find(c => c.key === want && c.ok) || CV.list.find(c => c.ok);
    if (first) { pick.value = first.key; await load(first.key); } else msg('No character can be shown: the game\'s files are not set up.');
  } catch (e) { msg('Could not list the characters: ' + e.message); }
}

async function load(key) {
  msg('');
  CV.key = key; CV.D = null; CV.clip = null;
  for (const id of ['cv-save-sheet', 'cv-save-data', 'cv-save-wsheet', 'cv-save-wdata']) saveLink(id, null);
  $('cv-list').innerHTML = '<div class="muted small" style="padding:8px">Reading the game\'s files…</div>';
  try {
    const D = await getJSON('/api/charview/data?key=' + encodeURIComponent(key));
    const img = new Image();
    await new Promise((ok, bad) => { img.onload = ok; img.onerror = () => bad(new Error('the sprite sheet did not load')); img.src = '/api/charview/sheet?key=' + encodeURIComponent(key); });
    if (CV.key !== key) return;
    CV.D = D; CV.img = img;
    saveLink('cv-save-sheet', '/api/charview/sheet?key=' + encodeURIComponent(key), key + '_sheet.png');
    saveLink('cv-save-data', '/api/charview/data?key=' + encodeURIComponent(key), key + '_frames.json');
    await loadWeapons(key);
    if (CV.key !== key) return;
    renderNotes(); renderBoards(); renderList();
    const first = $('cv-list').querySelector('.row');
    if (first) first.click();
  } catch (e) { if (CV.key === key) { msg(e.message); $('cv-list').innerHTML = ''; } }
}

// ---------------------------------------------------------------- weapons (design 9.1)
async function loadWeapons(key) {
  const W = CV.W;
  W.list = []; W.cur = null; W.D = null; W.img = null;
  $('cv-wbar').classList.remove('hidden');   // (a host character: its package's row and the rows its overlays open)
  $('cv-wsprite').classList.add('hidden');
  let list = [];
  try { list = (await getJSON('/api/charview/weapons?key=' + encodeURIComponent(key))).weapons; } catch (e) { list = []; }
  if (CV.key !== key) return;   // (another character was picked meanwhile)
  W.list = list;
  $('cv-weapon').innerHTML = '<option value="">(none)</option>' + W.list.map((w, i) => '<option value="' + i + '"' +
    (w.art.some(a => a.ok) ? '' : ' disabled') + '>' + esc(w.name) + ' · ' + esc(wclass(w.class)) +
    (w.package ? ' · DLC ' + w.package : '') + (w.art.some(a => a.ok) ? '' : ' — no art') + '</option>').join('');
  $('cv-wnote').textContent = W.list.length ? '' : 'No weapon row lists this character.';
}

async function pickWeapon() {
  const W = CV.W, i = $('cv-weapon').value, key = CV.key;
  W.cur = i === '' ? null : W.list[+i]; W.D = null; W.img = null;
  saveLink('cv-save-wsheet', null); saveLink('cv-save-wdata', null);
  const sp = $('cv-wsprite');
  if (!W.cur) { sp.classList.add('hidden'); weaponNote(); renderStateSounds(); renderInfo(); draw(); return; }
  const arts = W.cur.art.map((a, n) => ({a, n})).filter(x => x.a.ok);
  sp.innerHTML = arts.map(x => '<option value="' + x.n + '">sprite ' + x.a.sprite + '</option>').join('');
  sp.classList.toggle('hidden', arts.length < 2);
  await loadWeaponSprite(key, W.cur, arts.length ? arts[0].n : 0);
}

async function loadWeaponSprite(key, w, n) {
  const W = CV.W;
  saveLink('cv-save-wsheet', null); saveLink('cv-save-wdata', null);
  try {
    const q = 'key=' + encodeURIComponent(key) + '&index=' + w.index + '&n=' + n;
    const d = await getJSON('/api/charview/weapon?' + q);
    const img = new Image();
    await new Promise((ok, bad) => { img.onload = ok; img.onerror = () => bad(new Error('the weapon sheet did not load')); img.src = '/api/charview/weaponsheet?' + q; });
    if (CV.key !== key || W.cur !== w) return;
    W.D = d; W.img = img;
    const base = key + '_weapon' + w.index + '_' + n;
    saveLink('cv-save-wsheet', '/api/charview/weaponsheet?' + q, base + '_sheet.png');
    saveLink('cv-save-wdata', '/api/charview/weapon?' + q, base + '_frames.json');
  } catch (e) { if (W.cur === w) msg('Weapon: ' + e.message); }
  weaponNote(); renderStateSounds(); renderInfo(); draw();
}

// The weapon's swing animation (its animation 0) for the current clip, or null: drawn on the attack states only.
function weaponClip() {
  const W = CV.W, c = CV.clip;
  if (!W.D || !c || !c.state || c.state.kind !== 'native' || !SWING_STATES.includes(c.state.id)) return null;
  const a = W.D.anims.find(x => x.index === 0 && x.keys.length) || W.D.anims.find(x => x.keys.length);
  return a ? {anim: a, ticks: a.keys.map(k => k[1])} : null;
}

function weaponNote() {
  const W = CV.W, w = W.cur;
  if (!w) { $('cv-wnote').textContent = W.list.length ? 'Pick a weapon to see it on the attack states 23-25.' : $('cv-wnote').textContent; return; }
  const a = W.D && W.D.sprite;
  $('cv-wnote').textContent = (a ? a.path + ' · ' : '') + 'swing sound ' + (w.se.cue || 'none') +
    (w.se.cue && !w.se.plays ? ' (muted for this weapon by the character\'s code)' : '') +
    ' · drawn from the swing\'s first key at the character\'s pivot (inferred: what starts the weapon\'s animation is not read)' +
    (w.note ? ' · ' + w.note : '');
}

// ---------------------------------------------------------------- the list (states / motions / animations)
function motionOf(id) { return CV.D.motions[id] && CV.D.motions[id].id === id ? CV.D.motions[id] : CV.D.motions.find(m => m.id === id); }
function animOf(i) { return i === null || i === undefined ? null : CV.D.anims[i] || null; }
function motionLabel(m) { return m.name ? m.name + ' (' + m.id + ')' : 'motion ' + m.id; }

function items() {
  const D = CV.D, mode = $('cv-mode').value, f = $('cv-filter').value.trim().toLowerCase();
  let out = [];
  if (mode === 'states') {
    out = D.states.map(s => ({kind: 'state', id: s.id, name: s.name || 'state ' + s.id, state: s,
      tag: s.kind === 'script' ? 'script' : (s.tag === 'inferred' ? 'inferred' : ''),
      motions: s.motions.map(motionOf).filter(Boolean)}));
  } else if (mode === 'motions') {
    out = D.motions.filter(m => m.anim !== null && animOf(m.anim)).map(m => ({kind: 'motion', id: m.id,
      name: (m.name || animOf(m.anim).name || '') + ' → anim ' + m.anim, motions: [m], tag: m.source !== 'module' ? m.source : ''}));
  } else {
    out = D.anims.filter(a => a.keys.length).map(a => ({kind: 'anim', id: a.index, name: a.name || '(no name)', anim: a, tag: a.keys.length + ' keys'}));
  }
  return f ? out.filter(it => (it.id + ' ' + it.name).toLowerCase().includes(f)) : out;
}

function renderList() {
  const box = $('cv-list');
  if (!CV.D) return;
  box.innerHTML = '';
  for (const it of items()) {
    const row = document.createElement('div');
    row.className = 'row'; row.setAttribute('role', 'option');
    row.innerHTML = '<span class="id">' + esc(it.id) + '</span><span class="nm">' + esc(it.name) + '</span>' +
      (it.tag ? '<span class="tg">' + esc(it.tag) + '</span>' : '');
    row.dataset.id = it.id;
    row.onclick = () => select(it, row);
    box.appendChild(row);
    if (it.kind === 'state') {
      const mots = document.createElement('div');
      mots.className = 'mots';
      if (!it.motions.length) mots.innerHTML = '<span class="chip none" title="The RE did not read which motion this state plays: try All motions">motion not known</span>';
      for (const m of it.motions) {
        const c = document.createElement('span');
        const has = m.anim !== null && animOf(m.anim) && animOf(m.anim).keys.length;
        c.className = 'chip' + (has ? '' : ' none');
        c.textContent = motionLabel(m) + (has ? '' : ' · no art');
        c.title = has ? 'animation ' + m.anim + ' (' + (animOf(m.anim).name || 'no name') + ')' : 'this motion id has no animation in the art';
        if (has) c.onclick = ev => { ev.stopPropagation(); select(it, row, m); };
        mots.appendChild(c);
      }
      box.appendChild(mots);
    }
  }
}

function select(it, row, motion) {
  document.querySelectorAll('#cv-list .row.sel').forEach(r => r.classList.remove('sel'));
  document.querySelectorAll('#cv-list .chip.sel').forEach(r => r.classList.remove('sel'));
  if (row) row.classList.add('sel');
  CV.item = it;
  let anim = null, m = motion || null;
  if (it.kind === 'anim') anim = it.anim;
  else {
    m = m || it.motions.find(x => x.anim !== null && animOf(x.anim) && animOf(x.anim).keys.length) || null;
    anim = m ? animOf(m.anim) : null;
  }
  if (m && row && row.nextSibling && row.nextSibling.classList.contains('mots')) {
    const i = it.motions.indexOf(m);
    const chip = row.nextSibling.children[i];
    if (chip) chip.classList.add('sel');
  }
  CV.clip = anim && anim.keys.length ? {anim: anim, motion: m, ticks: anim.keys.map(k => k[1]), state: it.state || null,
    rate: m && m.speed > 0 ? m.speed : 1} : null;
  // a motion loops or plays once as its table entry says (word 1: 2 loops); a bare animation loops
  $('cv-loop').checked = m ? m.loop !== false : true;
  restart();
  renderStateSounds(); renderInfo(); renderKeys();
}

// ---------------------------------------------------------------- the player
function restart() { CV.seconds = 0; CV.lastKey = -1; CV.lastPass = -1; CV.last = performance.now(); draw(); }
function fps() { return +$('cv-fps').value || 60; }
function sample() {
  const c = CV.clip;
  if (!c) return null;
  const s = animSampleAt(c.ticks, CV.seconds, fps(), $('cv-loop').checked, c.rate);
  const total = c.ticks.reduce((a, b) => a + b, 0) || 1;
  s.pass = $('cv-loop').checked ? Math.floor(s.tick / total) : 0;   // (a clip played once has one pass)
  return s;
}

// The exe's default body box (docs/research/PLAYER_DEFAULT_HURTBOX.md): used in game for a frame without its own hurt box.
// Crouched for the host's states listed as crouched; script states and bare motions/animations are shown standing.
function defaultBox(c) {
  const db = CV.D && CV.D.character.default_box;
  if (!db) return null;
  const st = c.state, known = !!(st && st.kind === 'native' && db.crouch_states);
  const crouch = known && db.crouch_states.includes(st.id);
  return {box: crouch ? db.crouch : db.stand, posture: crouch ? 'crouched' : 'standing', assumed: !known};
}

function clipBounds(c) {
  let x0 = -16, y0 = -48, x1 = 16, y1 = 8;
  const d = defaultBox(c);
  if (d) { x0 = Math.min(x0, d.box.x); y0 = Math.min(y0, d.box.y); x1 = Math.max(x1, d.box.x + d.box.w); y1 = Math.max(y1, d.box.y + d.box.h); }
  for (const k of c.anim.keys) {
    const f = CV.D.frames[k[0]];
    x0 = Math.min(x0, f.ox); y0 = Math.min(y0, f.oy); x1 = Math.max(x1, f.ox + f.w); y1 = Math.max(y1, f.oy + f.h);
    for (const b of f.boxes) { x0 = Math.min(x0, b.x); y0 = Math.min(y0, b.y); x1 = Math.max(x1, b.x + b.w); y1 = Math.max(y1, b.y + b.h); }
  }
  const wc = weaponClip();
  if (wc) for (const k of wc.anim.keys) {
    const f = CV.W.D.frames[k[0]];
    x0 = Math.min(x0, f.ox); y0 = Math.min(y0, f.oy); x1 = Math.max(x1, f.ox + f.w); y1 = Math.max(y1, f.oy + f.h);
    for (const b of f.boxes) { x0 = Math.min(x0, b.x); y0 = Math.min(y0, b.y); x1 = Math.max(x1, b.x + b.w); y1 = Math.max(y1, b.y + b.h); }
  }
  return {x0, y0, x1, y1};
}

function draw() {
  const cv = $('cv-canvas'), g = cv.getContext('2d'), z = +$('cv-zoom').value;
  const c = CV.clip;
  if (!c) { g.clearRect(0, 0, cv.width, cv.height); $('cv-readout').textContent = CV.D ? 'No animation for this entry.' : ''; return; }
  const bb = clipBounds(c);
  const w = Math.max(200, (bb.x1 - bb.x0) * z + 40), h = Math.max(160, (bb.y1 - bb.y0) * z + 40);
  if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; }
  g.clearRect(0, 0, w, h);
  g.imageSmoothingEnabled = false;
  const px = 20 - bb.x0 * z, py = 20 - bb.y0 * z;
  const s = sample();
  const key = c.anim.keys[s.key], f = CV.D.frames[key[0]];
  g.drawImage(CV.img, f.x, f.y, f.w, f.h, px + f.ox * z, py + f.oy * z, f.w * z, f.h * z);
  const css = getComputedStyle(document.documentElement);
  const on = {hurt: $('cv-b-hurt').checked, attack: $('cv-b-attack').checked, other: $('cv-b-other').checked,
    weapon: $('cv-b-weapon').checked};
  // the weapon: its own clock from the clip's start, at the player's position and facing (exe 824699B8 draws it there)
  const wc = weaponClip();
  let wf = null, ws = null;
  if (wc) {
    ws = animSampleAt(wc.ticks, CV.seconds, fps(), $('cv-loop').checked, 1);
    wf = CV.W.D.frames[wc.anim.keys[ws.key][0]];
    g.drawImage(CV.W.img, wf.x, wf.y, wf.w, wf.h, px + wf.ox * z, py + wf.oy * z, wf.w * z, wf.h * z);
  }
  g.lineWidth = 1;
  for (const b of f.boxes) {
    if (!on[b.role]) continue;
    g.strokeStyle = css.getPropertyValue('--' + b.role).trim();
    g.fillStyle = g.strokeStyle + '22';
    g.fillRect(px + b.x * z, py + b.y * z, b.w * z, b.h * z);
    g.strokeRect(px + b.x * z + .5, py + b.y * z + .5, b.w * z - 1, b.h * z - 1);
  }
  if (wf) for (const b of wf.boxes) {
    if (!on[b.role]) continue;
    g.strokeStyle = css.getPropertyValue('--' + b.role).trim();
    g.fillStyle = g.strokeStyle + '22';
    g.fillRect(px + b.x * z, py + b.y * z, b.w * z, b.h * z);
    g.strokeRect(px + b.x * z + .5, py + b.y * z + .5, b.w * z - 1, b.h * z - 1);
  }
  const hasHurt = f.boxes.some(b => b.role === 'hurt'), dflt = hasHurt ? null : defaultBox(c);
  if (dflt && on.hurt) {
    const b = dflt.box;
    g.setLineDash([3, 2]);
    g.strokeStyle = css.getPropertyValue('--hurt').trim();
    g.strokeRect(px + b.x * z + .5, py + b.y * z + .5, b.w * z - 1, b.h * z - 1);
    g.setLineDash([]);
  }
  if ($('cv-b-script').checked && c.state && c.state.boxes) {
    g.setLineDash([4, 3]);
    g.strokeStyle = css.getPropertyValue('--script').trim();
    for (const b of c.state.boxes) g.strokeRect(px + b.x * z + .5, py + b.y * z + .5, b.w * z - 1, b.h * z - 1);
    g.setLineDash([]);
  }
  if ($('cv-pivot').checked) {
    g.strokeStyle = css.getPropertyValue('--attack').trim();
    g.beginPath(); g.moveTo(px - 5, py + .5); g.lineTo(px + 6, py + .5); g.moveTo(px + .5, py - 5); g.lineTo(px + .5, py + 6); g.stroke();
  }
  const opd = f.opd;
  $('cv-readout').textContent = 'Key ' + (s.key + 1) + '/' + c.anim.keys.length + ' · art frame ' + opd + ' · ' + key[1] +
    ' tick' + (key[1] === 1 ? '' : 's') + ' (' + (key[1] * 1000 / 60).toFixed(1) + ' ms) · clock ' + s.tick.toFixed(2) +
    ' ticks · shown frame ' + s.shown + ' at ' + fps() + ' fps · boxes: ' +
    (f.boxes.map(b => b.role + ' ' + b.x + ',' + b.y + ' ' + b.w + 'x' + b.h).concat(hasHurt ? [] : [dflt ?
      'hurt (default, ' + dflt.posture + (dflt.assumed ? ' assumed' : '') + ') ' + dflt.box.x + ',' + dflt.box.y + ' ' +
      dflt.box.w + 'x' + dflt.box.h + ': default body box (exe entity+0x980, ctrl entry 164)' :
      'no hurt box in the art; the default body box is unknown for this character']).join('; ') +
    (wf ? ' · weapon key ' + (ws.key + 1) + '/' + wc.anim.keys.length + ', art frame ' + wf.opd +
      (wf.boxes.length ? ', hit clip ' + wf.boxes.filter(b => b.role === 'weapon').map(b => b.x + ',' + b.y + ' ' + b.w + 'x' + b.h).join(' ') : ', no hit clip') : ''));
  document.querySelectorAll('#cv-keys span').forEach((e, i) => e.classList.toggle('cur', i === s.key));
  sounds(s);
  CV.lastKey = s.key; CV.lastPass = s.pass;
}

function tick(now) {
  requestAnimationFrame(tick);
  const dt = Math.min(0.25, (now - CV.last) / 1000);
  CV.last = now;
  if (!CV.playing || !CV.clip) return;
  const before = sample();
  CV.seconds += dt * (+$('cv-speed').value || 1);
  const after = sample();
  if (after && before && (after.shown !== before.shown)) draw();
}

function step(n) {
  CV.playing = false; $('cv-play').textContent = 'Play';
  CV.seconds = Math.max(0, (Math.floor(CV.seconds * fps() + 1e-9) + n) / fps());
  if (n < 0) { CV.lastKey = -1; CV.lastPass = -1; }
  draw();
}

function renderKeys() {
  const c = CV.clip, box = $('cv-keys');
  box.innerHTML = '';
  if (!c) return;
  const skipped = new Set(animSkippedKeys(c.ticks, fps(), c.rate));
  const total = c.ticks.reduce((a, b) => a + b, 0);
  c.anim.keys.forEach((k, i) => {
    const e = document.createElement('span');
    e.style.flex = String(k[1]);
    e.textContent = k[1];
    const f = CV.D.frames[k[0]];
    if (skipped.has(i)) e.classList.add('skip');
    if (f.boxes.some(b => b.role === 'attack')) e.classList.add('hasbox');
    e.title = 'key ' + (i + 1) + ': art frame ' + f.opd + ', ' + k[1] + '/60 s' + (skipped.has(i) ? ' — never drawn at ' + fps() + ' fps' : '') +
      (f.boxes.some(b => b.role === 'attack') ? ' — has an attack box' : '');
    e.onclick = () => { CV.playing = false; $('cv-play').textContent = 'Play'; CV.seconds = Math.ceil(c.ticks.slice(0, i).reduce((a, b) => a + b, 0) / 60 / c.rate * fps() - 1e-9) / fps(); CV.lastKey = i; draw(); };
    box.appendChild(e);
  });
  box.title = total + ' ticks = ' + (total / 60).toFixed(2) + ' s; grey keys are never drawn at ' + fps() + ' fps';
}

// A weapon swing's picks ([{motion, recovery?, then?}], several = one of) as text.
function picksText(ps) {
  const one = p => 'motion ' + p.motion + (p.recovery ? ' (recovery ' + p.recovery + ')' : '') +
    (p.then ? ', then runs ' + p.then + ' (not read)' : '');
  return ps.length > 1 ? 'one of ' + ps.map(one).join(' / ') + ' (picked on something the scan does not read)' : one(ps[0]);
}

// What an attack state (23-25) starts for a weapon swing: the equipped weapon's own pick in bold (the server's
// weapons list has it), the classes this character's weapons use grouped by pick, and the weapon indexes the code
// tests by number.
function swingInfo(s) {
  const wm = s.weapon_motions, w = CV.W.cur, sid = String(s.id), out = [];
  if (w && w.swing && w.swing[sid] && w.swing[sid].length)
    out.push('<b>' + esc(w.name) + (w.swing_left ? ' (right hand, X)' : '') + ': ' + esc(picksText(w.swing[sid])) + '.</b>');
  if (w && w.swing_left && w.swing_left[sid] && w.swing_left[sid].length)
    out.push('<b>' + esc(w.name) + ' (left hand, Y): ' + esc(picksText(w.swing_left[sid])) + '.</b>');
  out.push(swingRule(wm, wm.left ? 'Weapon swing, right hand (X), from the state\'s code: ' : 'Weapon swing (from the state\'s code): '));
  if (wm.left) out.push(swingRule(wm.left, 'Left hand (Y): '));
  return out.join('<br>');
}

// One hand's rule ({class, index}) as text: the classes this character's weapons use, grouped by pick, then the
// weapon indexes the code tests by number.
function swingRule(wm, label) {
  const out = [];
  const used = new Set(CV.W.list.map(x => x.class));
  const groups = {};
  for (const c of Object.keys(wm.class)) {
    if (used.size && !used.has(+c)) continue;
    const k = JSON.stringify(wm.class[c]);
    (groups[k] = groups[k] || []).push(+c);
  }
  const gs = Object.entries(groups);
  if (gs.length === 1) out.push(label + esc(picksText(JSON.parse(gs[0][0]))) + (used.size ? ' for its weapons\' classes' : ' for every weapon class') + '.');
  else if (gs.length) out.push(label + gs.map(([k, cs]) => esc(cs.map(wclass).join(', ')) + ' → ' + esc(picksText(JSON.parse(k)))).join('; ') + '.');
  // (an index case counts when one of this character's weapons has that index and one of its classes)
  // (code_index: a host character's weapon as the module's index compares see it, server custom_weapons)
  const ci = y => (y.code_index === undefined ? y.index : y.code_index);
  const mine = (i, cs) => !CV.W.list.length || CV.W.list.some(y => ci(y) === +i && cs.includes(y.class));
  const byw = Object.keys(wm.index).map(i => [i, wm.index[i].filter(([cs]) => mine(i, cs))]).filter(([, cases]) => cases.length);
  if (byw.length) {
    const name = i => { const x = CV.W.list.find(y => ci(y) === +i); return x ? x.name + ' (' + x.index + ')' : 'weapon ' + i; };
    out.push('By weapon: ' + byw.map(([i, cases]) => esc(name(i)) + ' → ' + cases.map(([, ps]) => esc(picksText(ps))).join('; ')).join('; ') + '.');
  }
  return out.join('<br>');
}

function renderInfo() {
  const c = CV.clip, it = CV.item, D = CV.D;
  const bits = [];
  if (it && it.state) {
    const s = it.state;
    bits.push((s.kind === 'script' ? 'Script state "' + esc(s.id) + '"' + (s.slot ? ' (base state ' + s.slot + ')' : '') : 'State ' + s.id) +
      (s.name && s.kind !== 'script' ? ' — ' + esc(s.name) : '') + (s.host ? ' (the host\'s)' : ''));
    if (s.note) bits.push(esc(s.note));
    if (s.scanned && s.scanned.length) bits.push('Motions ' + s.scanned.join(', ') + ' read from the state\'s code.');
    if (s.motion_names && s.motion_names.length) bits.push('Motions named in the script: ' + s.motion_names.map(esc).join(', '));
    if (s.computed_boxes) bits.push(s.computed_boxes + ' strike box(es) computed in the script (not drawn).');
    if (s.weapon_motions) bits.push(swingInfo(s));
  }
  if (c) bits.push('Animation ' + c.anim.index + (c.anim.name ? ' "' + esc(c.anim.name) + '"' : '') + ': ' + c.anim.keys.length +
    ' keys, ' + c.anim.ticks + ' ticks (' + (c.anim.ticks / 60).toFixed(2) + ' s)' + (c.motion ? ', motion ' + c.motion.id +
    (c.motion.source !== 'module' ? ' (' + c.motion.source + ' by the mod)' : '') + (c.motion.loop ? ', loops' : ', plays once') +
    (c.rate !== 1 ? ', speed ' + c.rate + 'x' : '') : ''));
  if (D && D.character.names_inferred) bits.push('State names are inferred by the RE; motions and boxes are read from the files.');
  $('cv-info').innerHTML = bits.join('<br>');
}

function renderNotes() {
  const D = CV.D;
  const lines = ['<b>' + esc(D.character.name) + '</b> · art: ' + esc(D.character.art || '')];
  if (D.character.kind === 'custom') lines.push('Custom character on host ' + esc(D.character.host) + ' (mod ' + esc(D.character.mod.id || D.character.mod.src) + ')');
  for (const n of D.notes || []) lines.push(esc(n));
  lines.push('Box 0 = hurt box, box 1 = attack box (the game\'s rule for player art).' + (D.character.kind === 'base' ?
    ' Weapon swings draw the weapon\'s own art: pick a weapon above the stage.' : ' Weapon swings draw the weapon\'s own art (shown for the 12 game characters).'));
  $('cv-notes').innerHTML = lines.join('<br>');
}

// ---------------------------------------------------------------- sounds
function soundURL(bank, cue) { return '/api/charview/sound?key=' + encodeURIComponent(CV.key) + '&bank=' + encodeURIComponent(bank) + '&cue=' + encodeURIComponent(cue); }
function playSound(bank, cue) {
  CV.played.push(bank + ':' + cue);
  if ($('cv-mute').checked) return;
  const u = soundURL(bank, cue);
  let a = CV.audio[u];
  if (!a) {
    a = CV.audio[u] = new Audio(u);
    a.onerror = () => { msg('That sound could not be played: ' + cue + ' (ffmpeg missing or the bank not installed?)'); };
  }
  try { a.currentTime = 0; } catch (e) { /* not loaded yet */ }
  const p = a.play();
  if (p && p.catch) p.catch(() => {});
}

// [1, 2, 3, 7] -> "1-3, 7" (a sound's params can run to hundreds).
function ranges(ns) {
  const out = [];
  for (let i = 0; i < ns.length; i++) {
    let j = i;
    while (j + 1 < ns.length && ns[j + 1] === ns[j] + 1) j++;
    out.push(j > i ? ns[i] + '-' + ns[j] : String(ns[i]));
    i = j;
  }
  return out.join(', ');
}

// A state's sounds: [{bank, cue, when, what, group?, auto}]. Entries of one group are the choices of one sound the
// code picks at random (or by the attack's soul / spell id: "by", or with a chance); playback plays one choice.
function stateSounds() {
  const s = CV.clip && CV.clip.state;
  if (!s) return [];
  const out = [], seen = new Set();
  for (const v of s.voices || []) if (v.cue) { out.push({bank: '@voice', cue: v.cue, when: 'enter', what: 'voice ' + v.id, auto: true}); seen.add('@voice:' + v.cue); }
  for (const x of s.sounds || []) out.push({bank: x.bank, cue: String(x.cue), when: x.when, what: 'hod.sound', auto: true});
  (s.code_sounds || []).forEach((x, gi) => {
    const many = x.choices.length > 1;
    const how = [x.kind === 'se' ? 'sound effect' : 'voice', 'from the code'];
    if (x.pick) how.push('1 of ' + x.choices.length + ' at random');
    else if (x.by) how.push('by ' + x.by);
    if (x.chance) how.push(x.chance + '% chance');
    if (x.computed) { out.push({bank: x.bank, cue: '', when: x.when, what: x.kind + ' picked by ' + x.computed, group: gi, auto: false, none: true}); return; }
    for (const c of x.choices) {
      if (!c.cue || (!many && seen.has(x.bank + ':' + c.cue))) continue;
      out.push({bank: x.bank, cue: c.cue, when: x.when, what: how.join(', ') + (c.params ? ' (' + ranges(c.params) + ')' : c.note ? ' (' + c.note + ')' : ''),
        group: many ? gi : undefined, auto: !x.by, chance: x.chance || 100});
    }
  });
  const w = CV.W.cur;
  if (w && w.se.cue && w.se.plays && weaponClip()) out.push({bank: '@se', cue: w.se.cue, when: 'enter', what: 'weapon swing (' + w.name + ')', auto: true});
  return out;
}

// Plays a state's sounds as the game would start them: "enter" at the start of each pass, a number on that key; one
// choice of a group, at random; "during" sounds (the state's update plays them on conditions not read) are listed only.
function sounds(s) {
  const list = stateSounds().filter(x => x.auto && x.cue);
  if (!list.length || !CV.playing) return;
  const newPass = s.pass !== CV.lastPass, newKey = s.key !== CV.lastKey || newPass;
  const groups = {};
  for (const x of list) {
    if (x.group !== undefined) { (groups[x.group] = groups[x.group] || []).push(x); continue; }
    if (x.when === 'enter' && newPass && s.key === 0) { if (!x.chance || x.chance >= 100 || Math.random() * 100 < x.chance) playSound(x.bank, x.cue); }
    else if (typeof x.when === 'number' && newKey && s.key === x.when) playSound(x.bank, x.cue);
  }
  for (const g of Object.values(groups)) {
    const x = g[Math.floor(Math.random() * g.length)];
    if (x.when === 'enter' && newPass && s.key === 0 && (x.chance >= 100 || Math.random() * 100 < x.chance)) playSound(x.bank, x.cue);
  }
}

function renderStateSounds() {
  const list = stateSounds(), box = $('cv-state-sounds');
  if (!CV.clip || !CV.clip.state) { box.innerHTML = '<span class="muted">Pick a state to hear its sounds.</span>'; return; }
  const when = x => typeof x.when === 'number' ? 'key ' + (x.when + 1) : x.when === 'enter' ? 'on enter' : 'during the state';
  box.innerHTML = list.length ? list.map((x, i) => x.none ? '<div class="snd-group muted">' + esc(x.what) + ', ' + when(x) + ' (not read)</div>' :
    '<button class="snd" data-i="' + i + '">▶ ' + esc(x.cue) + ' <span class="muted">(' + esc(x.what) + ', ' + when(x) + ')</span></button>').join('') +
    (CV.D.character.kind === 'base' ? '<div class="snd-group muted">The game characters\' code starts sounds when a state starts or while it runs, never on an art frame.</div>' : '')
    : '<span class="muted">No sound known for this state.</span>';
  box.querySelectorAll('.snd').forEach(b => { b.onclick = () => { const x = list[+b.dataset.i]; playSound(x.bank, x.cue); }; });
}

function renderBoards() {
  const D = CV.D;
  const fill = (boxId, filterId, bank, names) => {
    const f = $(filterId).value.trim().toLowerCase();
    const rows = names.filter(n => !f || n.toLowerCase().includes(f)).slice(0, 400);
    $(boxId).innerHTML = rows.length ? rows.map(n => '<button class="snd" data-cue="' + esc(n) + '">▶ ' + esc(n) + '</button>').join('') : '<span class="muted">None.</span>';
    $(boxId).querySelectorAll('.snd').forEach(b => { b.onclick = () => playSound(bank, b.dataset.cue); });
  };
  const voice = D.voice_bank ? D.voice_bank.cues : [];
  fill('cv-voice', 'cv-vfilter', '@voice', voice);
  fill('cv-se', 'cv-sfilter', '@se', D.se || []);
  $('cv-board-voice').classList.toggle('hidden', !voice.length);
  $('cv-vfilter').oninput = () => fill('cv-voice', 'cv-vfilter', '@voice', voice);
  $('cv-sfilter').oninput = () => fill('cv-se', 'cv-sfilter', '@se', D.se || []);
}

// ---------------------------------------------------------------- wiring
$('cv-pick').onchange = () => load($('cv-pick').value);
$('cv-mode').onchange = () => { if (!CV.D) return; renderList(); const r = $('cv-list').querySelector('.row'); if (r) r.click(); };
$('cv-filter').oninput = renderList;
$('cv-play').onclick = () => { CV.playing = !CV.playing; $('cv-play').textContent = CV.playing ? 'Pause' : 'Play'; CV.last = performance.now(); };
$('cv-back').onclick = () => step(-1);
$('cv-fwd').onclick = () => step(1);
$('cv-restart').onclick = restart;
$('cv-fps').onchange = () => { renderKeys(); draw(); };
['cv-zoom', 'cv-b-hurt', 'cv-b-attack', 'cv-b-other', 'cv-b-script', 'cv-b-weapon', 'cv-pivot', 'cv-loop'].forEach(id => { $(id).onchange = draw; });
$('cv-weapon').onchange = pickWeapon;
$('cv-wsprite').onchange = () => { if (CV.W.cur) loadWeaponSprite(CV.key, CV.W.cur, +$('cv-wsprite').value); };
document.addEventListener('keydown', e => {
  if (e.target.tagName === 'INPUT' || e.target.tagName === 'SELECT') return;
  if (e.key === ' ') { e.preventDefault(); $('cv-play').click(); } else if (e.key === ',') step(-1); else if (e.key === '.') step(1);
});
requestAnimationFrame(tick);
init();
