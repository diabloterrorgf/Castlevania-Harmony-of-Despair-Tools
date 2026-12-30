// Art & Sounds (/artbrowser): the Mod Loader's browser over the player's own games (hodlib/artbrowse.py).
// Sources -> game -> Sprites / Sounds / Icons -> preview -> a recipe snippet (copied, or added to a HoD Mods draft).
'use strict';
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const AB = { kinds: [], sources: [], source: null, games: [], game: null, cat: null, tab: 'sprites', item: null,
  sprite: null, picked: [], anim: null, bank: [], frag: null, timer: null, busy: 0 };
window.AB = AB;   // (the page's state, for the headless suite)

function msg(text, bad) {
  const m = $('ab-msg');
  m.textContent = text || '';
  m.classList.toggle('hidden', !text);
  m.style.background = bad === false ? '' : '';
}

async function api(path, body, raw) {
  AB.busy++;
  try {
    const r = await fetch(path, body === undefined ? {} : { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-HoD-Loader': '1' }, body: JSON.stringify(body) });
    if (raw && r.ok) return await r.blob();
    const j = await r.json().catch(() => ({ error: 'the server answered ' + r.status }));
    if (!r.ok || j.error) throw new Error(j.error || ('error ' + r.status));
    return j;
  } finally { AB.busy--; }
}

// ------------------------------------------------------------------ sources
async function loadKinds() {
  AB.kinds = (await api('/api/artbrowse/kinds')).kinds;
  $('ab-kind').innerHTML = AB.kinds.map((k) => `<option value="${esc(k.kind)}">${esc(k.label)}</option>`).join('');
  showKindGames();
}
function showKindGames() {
  const k = AB.kinds.find((x) => x.kind === $('ab-kind').value);
  $('ab-kindgames').textContent = k ? 'Reads: ' + k.games.join('; ') + (k.collection ? ' (also a Castlevania collection\'s game.exe on Steam)' : '') : '';
}
async function loadSources(keep) {
  AB.sources = (await api('/api/artbrowse/sources')).sources;
  $('ab-sources').innerHTML = AB.sources.length ? AB.sources.map((s) => `<div class="row${AB.source === s.id ? ' sel' : ''}" data-id="${esc(s.id)}" title="${esc(s.path)}">
      <span class="nm${s.missing ? ' bad' : ''}">${esc(s.label || s.path)}${s.missing ? ' (missing)' : ''}</span>
      <button type="button" class="x" data-rm="${esc(s.id)}" title="Remove it from Your games: no part of HoD Tools uses it any more (the file stays where it is)">×</button></div>`).join('')
    : '<div class="small muted">None yet: choose a kind and press Add….</div>';
  if (!keep && !AB.source && AB.sources.length) await pickSource(AB.sources[0].id);
}
async function addSource() {
  const kind = $('ab-kind').value;
  msg('');
  const r = await api('/api/browse', { kind: 'dump:' + kind });
  if (!r.path) return;
  try {
    const s = (await api('/api/artbrowse/add', { kind, path: r.path })).source;
    AB.source = null;
    await loadSources(true);
    await pickSource(s.id);
  } catch (e) { msg(e.message); }
}
async function removeSource(id) {
  await api('/api/artbrowse/remove', { id });
  if (AB.source === id) { AB.source = null; AB.cat = null; renderList(); showItem(null); }
  await loadSources();
}
async function pickSource(id) {
  AB.source = id;
  document.querySelectorAll('#ab-sources .row').forEach((r) => r.classList.toggle('sel', r.dataset.id === id));
  msg('');
  $('ab-game').innerHTML = '<option>Reading…</option>';
  try {
    AB.games = (await api('/api/artbrowse/games?source=' + encodeURIComponent(id))).games;
  } catch (e) { msg(e.message); AB.games = []; }
  $('ab-game').innerHTML = AB.games.length ? AB.games.map((g, i) => `<option value="${i}" title="${esc(g.label || '')}">${esc(g.name)} (${esc(g.code)})${g.member >= 0 ? ' · ' + esc(g.label || '') : ''}</option>`).join('')
    : '<option value="">No game the readers know</option>';
  if (AB.games.length) await pickGame(0); else { AB.cat = null; renderList(); }
}
async function pickGame(i) {
  AB.game = AB.games[i];
  AB.cat = null; AB.bank = []; renderList(); showItem(null);
  $('ab-notes').textContent = 'Listing…';
  try {
    AB.cat = await api(`/api/artbrowse/catalog?source=${encodeURIComponent(AB.source)}&member=${AB.game.member}&code=${encodeURIComponent(AB.game.code)}`);
  } catch (e) { msg(e.message); }
  $('ab-notes').textContent = AB.cat ? AB.cat.notes.join(' · ') : '';
  renderList();
}

// ------------------------------------------------------------------ the list
function setTab(t) {
  AB.tab = t;
  document.querySelectorAll('.ab-tabs button').forEach((b) => b.classList.toggle('on', b.dataset.tab === t));
  renderList();
}
function renderList() {
  const c = AB.cat;
  for (const t of ['sprites', 'sounds', 'icons']) $('n-' + t).textContent = c ? c[t].length : '';
  if (!c) { $('ab-list').innerHTML = ''; return; }
  const f = $('ab-filter').value.trim().toLowerCase();
  const items = c[AB.tab].filter((it) => !f || (it.label + ' ' + it.group).toLowerCase().includes(f));
  let html = '', grp = null, n = 0;
  for (const it of items) {
    if (n++ > 1500) { html += '<div class="grp">… more: filter to see them</div>'; break; }
    if (it.group !== grp) { grp = it.group; html += `<div class="grp" title="${esc(grp)}">${esc(grp)}</div>`; }
    const sel = AB.item && AB.item.tab === AB.tab && AB.item.id === it.id;
    const inBank = AB.tab === 'sounds' && AB.bank.some((b) => b.id === it.id);
    html += `<div class="row${sel ? ' sel' : ''}" data-i="${it.id}">${AB.tab === 'sounds' ? `<button type="button" class="pl" data-play="${it.id}" title="Play">▶</button>` : ''}
      <span class="nm">${esc(it.label)}${inBank ? ' ✓' : ''}</span><span class="tg">${it.from === 'recipe' ? 'recipe' : 'found'}</span></div>`;
  }
  $('ab-list').innerHTML = html || '<div class="small muted" style="padding:8px">Nothing here for this game.</div>';
}

// ------------------------------------------------------------------ an item
function showItem(it) {
  stopAnim();
  AB.item = it; AB.sprite = null; AB.picked = []; AB.frag = null;
  $('ab-empty').classList.toggle('hidden', !!it);
  $('ab-item').classList.toggle('hidden', !it);
  resetSnippet();
  if (!it) return;
  $('it-title').textContent = it.label;
  $('it-group').textContent = it.group + (it.from === 'recipe' ? ' (a known recipe names it)' : ' (found in your copy)');
  $('it-hint').textContent = it.hint || '';
  $('it-spec').value = JSON.stringify(it.spec, null, 1);
  $('pane-sprite').classList.toggle('hidden', it.tab !== 'sprites');
  $('pane-sound').classList.toggle('hidden', it.tab !== 'sounds');
  $('pane-icon').classList.toggle('hidden', it.tab !== 'icons');
  $('sn-namel').classList.toggle('hidden', it.tab === 'icons');
  $('sn-name').value = it.tab === 'sounds' ? 'VX_MYSOUNDS' : 'art';
  document.querySelectorAll('#ab-list .row').forEach((r) => r.classList.toggle('sel', +r.dataset.i === it.id));
  if (it.tab === 'sounds') { $('so-bank').checked = AB.bank.some((b) => b.id === it.id); renderBank(); }
  show();
}
function spec() {
  try { return JSON.parse($('it-spec').value); } catch (e) { throw new Error('the spec is not valid JSON: ' + e.message); }
}
async function show() {
  msg('');
  const it = AB.item;
  if (!it) return;
  try {
    if (it.tab === 'sprites') await showSprite(spec());
    else if (it.tab === 'sounds') await playSound(spec(), false);
    else await showIcon(spec());
  } catch (e) { msg(e.message); }
}
function where() { return { source: AB.source, member: AB.game.member, code: AB.game.code }; }

// sprites
async function showSprite(sp) {
  $('sp-frames').innerHTML = '<span class="muted small">Reading…</span>';
  const r = await api('/api/artbrowse/sprite', { ...where(), spec: sp });
  AB.sprite = r;
  $('it-spec').value = JSON.stringify(r.spec, null, 1);
  $('sp-pal').innerHTML = (r.per_frame_palette ? '<option value="">each frame its own</option>' : '') +
    Array.from({ length: Math.max(r.palettes, 1) }, (_, i) => `<option value="${i}">${i}</option>`).join('');
  const drawn = r.frames.filter((f) => f.w);
  $('sp-count').textContent = `${r.frames.length} frames (${drawn.length} drawn), ${r.palettes} palettes, ${r.anims.length} animations`;
  AB.picked = AB.item.frames ? AB.item.frames.filter((n) => r.frames.some((f) => f.n === n && f.w)) : [];
  $('sp-icon').classList.toggle('hidden', !(AB.cat && AB.cat.icon_from_frames));
  renderAnims();
  renderFrames();
  playPicked();
}
function frameUrl(n) {
  const pal = $('sp-pal').value;
  return `/api/artbrowse/frame?key=${AB.sprite.key}&n=${n}${pal === '' ? '' : '&pal=' + pal}`;
}
function renderFrames() {
  const z = +$('sp-zoom').value;
  $('sp-frames').innerHTML = AB.sprite.frames.map((f) => {
    const on = AB.picked.indexOf(f.n);
    return `<div class="fr${on >= 0 ? ' on' : ''}${f.w ? '' : ' empty'}" data-n="${f.n}" title="frame ${f.n}: ${f.w}x${f.h} at ${f.x},${f.y}">
      ${f.w ? `<img loading="lazy" src="${frameUrl(f.n)}" width="${f.w * z}" height="${f.h * z}" alt="">` : ''}
      <span>${f.n}${on >= 0 ? ' · #' + (on + 1) : ''}</span></div>`;
  }).join('');
}
function renderAnims() {
  $('sp-anims').innerHTML = AB.sprite.anims.length ? AB.sprite.anims.map((a, i) => a.length ?
    `<button type="button" data-anim="${i}" title="frames ${a.join(', ')}"${AB.anim === i ? ' class="on"' : ''}>anim ${i} (${a.length})</button>` : '').join('')
    : '<span class="muted">No animation table: pick frames and they play in the order picked.</span>';
}
function pickAnim(i) {
  AB.anim = i;
  AB.picked = AB.sprite.anims[i].filter((n, k, a) => a.indexOf(n) === k);
  renderAnims(); renderFrames(); playSeq(AB.sprite.anims[i]);
}
function toggleFrame(n) {
  AB.anim = null;
  const k = AB.picked.indexOf(n);
  if (k >= 0) AB.picked.splice(k, 1); else AB.picked.push(n);
  renderAnims(); renderFrames(); playPicked();
}
function stopAnim() { if (AB.timer) clearInterval(AB.timer); AB.timer = null; }
function playPicked() { playSeq(AB.picked.length ? AB.picked : AB.sprite.frames.filter((f) => f.w).slice(0, 1).map((f) => f.n)); }
function playSeq(seq) {
  stopAnim();
  const cv = $('sp-play'), ctx = cv.getContext('2d');
  const frames = seq.map((n) => AB.sprite.frames.find((f) => f.n === n)).filter((f) => f && f.w);
  if (!frames.length) { ctx.clearRect(0, 0, cv.width, cv.height); $('sp-playinfo').textContent = ''; return; }
  // (one box around every frame by its origin: the sprite stays put while it moves, as in the game)
  const x0 = Math.min(...frames.map((f) => f.x)), y0 = Math.min(...frames.map((f) => f.y));
  const x1 = Math.max(...frames.map((f) => f.x + f.w)), y1 = Math.max(...frames.map((f) => f.y + f.h));
  const z = Math.max(1, Math.min(4, Math.floor(156 / Math.max(x1 - x0, y1 - y0, 1))));
  const imgs = frames.map((f) => { const im = new Image(); im.src = frameUrl(f.n); return im; });
  ctx.imageSmoothingEnabled = false;
  let k = 0;
  const draw = () => {
    const f = frames[k % frames.length], im = imgs[k % frames.length];
    ctx.clearRect(0, 0, cv.width, cv.height);
    if (im.complete) ctx.drawImage(im, 2 + (f.x - x0) * z, 2 + (f.y - y0) * z, f.w * z, f.h * z);
    $('sp-playinfo').textContent = `frame ${f.n} (${(k % frames.length) + 1}/${frames.length})`;
    k++;
  };
  draw();
  AB.timer = setInterval(draw, 100);
}
async function iconFromFrame() {
  const n = AB.picked.length ? AB.picked[0] : (AB.sprite.frames.find((f) => f.w) || {}).n;
  if (n === undefined) return;
  const r = await api('/api/artbrowse/icon_of_frame', { ...where(), spec: AB.sprite.spec, n });
  const it = { tab: 'icons', id: -1, label: `${AB.item.label}, frame ${n}`, group: AB.item.group, from: AB.item.from, spec: r.spec };
  setTab('icons');
  showItem(it);
}

// sounds
async function playSound(sp, autoplay = true) {
  const blob = await api('/api/artbrowse/sound', { ...where(), spec: sp }, true);
  const a = $('so-audio');
  if (a.dataset.url) URL.revokeObjectURL(a.dataset.url);
  a.dataset.url = URL.createObjectURL(blob);
  a.src = a.dataset.url;
  AB.lastSound = blob.size;
  if (autoplay) a.play().catch(() => {});
}
function renderBank() {
  $('so-picked').innerHTML = AB.bank.length ? 'In the bank: ' + AB.bank.map((b) => esc(b.label)).join(', ') : '';
}

// icons
async function showIcon(sp) {
  const blob = await api('/api/artbrowse/icon', { ...where(), spec: sp }, true);
  const img = $('ic-img');
  if (img.dataset.url) URL.revokeObjectURL(img.dataset.url);
  img.dataset.url = URL.createObjectURL(blob);
  img.src = img.dataset.url;
}

// ------------------------------------------------------------------ the snippet
function resetSnippet() {
  AB.frag = null;
  $('sn-text').value = ''; $('sn-notes').textContent = ''; $('sn-res').textContent = '';
  $('sn-copy').disabled = true; $('sn-add').disabled = true;
}
async function makeSnippet() {
  resetSnippet();
  msg('');
  const it = AB.item;
  const req = { ...where() };
  try {
    if (it.tab === 'sprites') {
      if (!AB.sprite) throw new Error('press Show first');
      const frames = AB.picked.length ? AB.picked : AB.sprite.frames.filter((f) => f.w).map((f) => f.n);
      Object.assign(req, { what: 'sprite', spec: AB.sprite.spec, frames, palette: +($('sp-pal').value || 0), name: $('sn-name').value.trim() });
    } else if (it.tab === 'sounds') {
      const list = AB.bank.length ? AB.bank.map((b) => b.spec) : [spec()];
      Object.assign(req, { what: 'sound', sounds: list, name: $('sn-name').value.trim() });
    } else {
      Object.assign(req, { what: 'icon', spec: spec(), sheet: $('ic-sheet').value, cell: +$('ic-cell').value });
    }
    const r = await api('/api/artbrowse/snippet', req);
    AB.frag = r.fragment;
    $('sn-text').value = r.text;
    $('sn-notes').textContent = r.notes.join(' ');
    $('sn-copy').disabled = false;
    await loadDrafts();
  } catch (e) { msg(e.message); }
}
async function loadDrafts() {
  const d = (await api('/api/artbrowse/drafts')).drafts;
  AB.drafts = d;
  $('sn-draft').innerHTML = d.length ? d.map((x) => `<option value="${esc(x.id)}">${esc(x.title)}</option>`).join('')
    : '<option value="">No mod open on the HoD Mods page</option>';
  $('sn-add').disabled = !d.length || !AB.frag;
  showPackages();
}
function showPackages() {
  const d = (AB.drafts || []).find((x) => x.id === $('sn-draft').value);
  const pk = d ? d.packages : [];
  const needs = AB.frag && AB.frag.make;
  $('sn-pkg').classList.toggle('hidden', !(needs && pk.length > 1));
  $('sn-pkg').innerHTML = pk.map((p) => `<option value="${esc(p.id)}">${esc(p.title)}</option>`).join('');
}
async function addToDraft() {
  $('sn-res').textContent = '';
  try {
    const r = await api('/api/artbrowse/to_draft', { draft: $('sn-draft').value, fragment: AB.frag, package: $('sn-pkg').value || null });
    $('sn-res').innerHTML = r.ok ? '<span class="ok">Added; the mod checks out. Save it on the HoD Mods page.</span>'
      : `<span class="bad">Added, but the mod's check says: ${esc(r.error)}</span>`;
  } catch (e) { $('sn-res').innerHTML = `<span class="bad">${esc(e.message)}</span>`; }
}

// ------------------------------------------------------------------ events
$('ab-kind').addEventListener('change', showKindGames);
$('ab-addbtn').addEventListener('click', () => addSource().catch((e) => msg(e.message)));
$('ab-sources').addEventListener('click', (e) => {
  const rm = e.target.closest('[data-rm]');
  if (rm) { e.stopPropagation(); removeSource(rm.dataset.rm).catch((x) => msg(x.message)); return; }
  const row = e.target.closest('.row');
  if (row) pickSource(row.dataset.id).catch((x) => msg(x.message));
});
$('ab-game').addEventListener('change', () => { if ($('ab-game').value !== '') pickGame(+$('ab-game').value); });
document.querySelectorAll('.ab-tabs button').forEach((b) => b.addEventListener('click', () => setTab(b.dataset.tab)));
$('ab-filter').addEventListener('input', renderList);
$('ab-list').addEventListener('click', (e) => {
  const row = e.target.closest('.row');
  if (!row || !AB.cat) return;
  const it = AB.cat[AB.tab].find((x) => x.id === +row.dataset.i);
  if (!it) return;
  const item = { ...it, tab: AB.tab };
  if (e.target.closest('[data-play]')) { playSound(it.spec).catch((x) => msg(x.message)); if (!AB.item || AB.item.id !== it.id) showItem(item); return; }
  showItem(item);
});
$('it-show').addEventListener('click', () => { if (AB.item && AB.item.tab === 'sounds') playSound(spec()).catch((e) => msg(e.message)); else show(); });
$('sp-pal').addEventListener('change', () => { renderFrames(); if (AB.anim !== null && AB.anim !== undefined) playSeq(AB.sprite.anims[AB.anim]); else playPicked(); });
$('sp-zoom').addEventListener('change', renderFrames);
$('sp-frames').addEventListener('click', (e) => { const f = e.target.closest('.fr'); if (f) toggleFrame(+f.dataset.n); });
$('sp-anims').addEventListener('click', (e) => { const b = e.target.closest('[data-anim]'); if (b) pickAnim(+b.dataset.anim); });
$('sp-all').addEventListener('click', () => { AB.anim = null; AB.picked = AB.sprite.frames.filter((f) => f.w).map((f) => f.n); renderAnims(); renderFrames(); playPicked(); });
$('sp-none').addEventListener('click', () => { AB.anim = null; AB.picked = []; renderAnims(); renderFrames(); playPicked(); });
$('sp-icon').addEventListener('click', () => iconFromFrame().catch((e) => msg(e.message)));
$('so-play').addEventListener('click', () => playSound(spec()).catch((e) => msg(e.message)));
$('so-bank').addEventListener('change', () => {
  const it = AB.item;
  AB.bank = AB.bank.filter((b) => b.id !== it.id);
  if ($('so-bank').checked) { try { AB.bank.push({ id: it.id, label: it.label, spec: spec() }); } catch (e) { msg(e.message); $('so-bank').checked = false; } }
  renderBank(); renderList();
});
$('ic-sheet').addEventListener('change', resetSnippet);
$('sn-make').addEventListener('click', makeSnippet);
$('sn-copy').addEventListener('click', () => {
  const t = $('sn-text');
  (navigator.clipboard ? navigator.clipboard.writeText(t.value) : Promise.reject(new Error('no clipboard')))
    .then(() => { $('sn-res').textContent = 'Copied.'; })
    .catch(() => { t.select(); document.execCommand('copy'); $('sn-res').textContent = 'Copied.'; });
});
$('sn-draft').addEventListener('change', showPackages);
$('sn-add').addEventListener('click', addToDraft);

(async () => {
  try { await loadKinds(); await loadSources(); } catch (e) { msg(e.message); }
  AB.ready = true;
})();
