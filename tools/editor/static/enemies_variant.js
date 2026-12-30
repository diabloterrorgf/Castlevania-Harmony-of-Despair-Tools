'use strict';
// Make variant (T-em-quick-variants): a new library enemy from an existing one in one step, with its own name, colours
// (hue, saturation, light, a tint, palette-row swaps; previewed live) and stats (× multiplies, = sets), keeping the
// source's moves, AI, animations and sounds. Server: POST /api/enemylib/variant (hodlib/enemylib.make_variant; dry:
// the values it would get, nothing saved). Uses enemies.js's S, $, post, esc, status, baseName, isBg, bgCaps, loadLib,
// select, save, cloneBlocked, loadIndex, groupItems and spriteanim.js's animFrameAt.
const V = { src: null, base: null, kind: null, from: null, art: {}, named: false, sprite: null, t0: 0, key: '', wait: 0, dry: 0, seq: 0, last: null, size: null };
const V_STATS = [['hp', 'HP'], ['attack', 'Attack'], ['defense', 'Defence'], ['defense2', 'Magic defence'], ['points', 'Points']];
const V_CHANCES = [['common_chance', 'Common chance'], ['rare_chance', 'Rare chance'], ['soul_chance', 'Soul chance']];

function varSourceName() {
  if (!V.src) return '';
  if (V.src.startsWith('id:')) { const e = S.lib.enemies.find((x) => x.id === V.src.slice(3)); return e ? e.name : ''; }
  return baseName(V.src.slice(5)).replace(/^R\. /, '');
}
function varLocked() { return BG_BASE_STATS.includes(V.base); }
function varIsDlcBase() { return !!V.src && V.src.startsWith('base:') && !isBg(V.base); }

async function varOpen() {
  if (S.dirty && S.cur) {   // (the variant is made from the library's copy: keep the edits in it first)
    try { await save(); } catch (err) { status(`Save ${S.cur.name} first: ${err.message}`, true); return; }
  }
  const mine = S.lib.enemies.filter((e) => !e.error && e.kind !== 'own');
  const games = [...$('em-base').querySelectorAll('optgroup')].map((g) => `<optgroup label="${esc(g.label)}">` +
    [...g.querySelectorAll('option')].map((o) => `<option value="base:${esc(o.value)}"${o.disabled ? ' disabled' : ''}>${esc(o.textContent)}</option>`).join('') + '</optgroup>').join('');
  $('var-src').innerHTML = (mine.length ? '<optgroup label="Your enemies">' + mine.map((e) =>
    `<option value="id:${esc(e.id)}">${esc(e.name)} (${e.kind === 'clone' ? 'own module' : e.kind === 'basegame' ? 'base game' : 'variant'} of ${esc(baseName(e.base))})</option>`).join('') + '</optgroup>' : '') + games;
  const pick = S.cur && S.cur.kind !== 'own' && !S.cur.error ? 'id:' + S.cur.id : 'base:' + $('em-base').value;
  $('var-src').value = [...$('var-src').options].some((o) => o.value === pick && !o.disabled) ? pick :
    ([...$('var-src').options].find((o) => !o.disabled) || {}).value || '';
  V.named = false;
  $('var-msg').textContent = '';
  $('var-dlg').showModal();
  await varSource();
}

// The picked source: its values (a game enemy's from a dry run), its colours, kind and the dialog's fields.
async function varSource() {
  V.src = $('var-src').value || null;
  V.from = null; V.last = null; V.sprite = null; V.key = ''; V.size = null;
  if (!V.src) return;
  const seq = ++V.seq;
  let from;
  if (V.src.startsWith('id:')) from = S.lib.enemies.find((x) => x.id === V.src.slice(3));
  else {
    try {
      from = (await post('/api/enemylib/variant', { source: { base: V.src.slice(5) }, spec: { name: 'x' }, dry: true })).enemy;
    } catch (err) { varMsg(err.message, true); return; }
  }
  if (seq !== V.seq || !from) return;
  V.from = from; V.base = from.base; V.kind = from.kind;
  if (!V.named) $('var-name').value = `${varSourceName()} variant`.slice(0, 40);
  const a = from.art || {};
  V.art = { colors: a.colors, pages: a.pages };   // (kept as the source's; the dialog sets the rest)
  $('var-hue').value = +a.hue || 0; $('var-sat').value = a.sat ?? 100; $('var-light').value = a.light ?? 100;
  $('var-tint-on').checked = !!a.tint; $('var-tint').value = a.tint || '#ff0000'; $('var-tint-amt').value = a.tint_amount ?? 50;
  V.swap = Object.assign({}, a.swap || {});
  $('var-size').value = String(+a.scale || 1); $('var-size-note').textContent = '';
  $('var-kind-l').classList.toggle('hidden', !varIsDlcBase());
  // (a DLC base: an own module by default, the one kind whose colours show in every game and are its own in a level; a
  //  variant only when modules can't be built here)
  $('var-kind').value = varIsDlcBase() && !cloneBlocked() ? 'clone' : 'variant';
  varKindNote();
  await varFields();
  await varArtInfo(seq);
  varChanged();
}

// Why a DLC variant can't have colours in the game the tools are set to, or '' (customenemies.variant_colours_refused).
function varColoursWhy() { return (S.lib.variant_colours_refused || {})[V.base] || ''; }

function varKindNote() {
  const b = baseName(V.base);
  const kind = varIsDlcBase() ? $('var-kind').value : V.kind;
  const caps = isBg(V.base) ? bgCaps(V.base) : null;
  $('var-kind-note').textContent = kind === 'clone' ? `An own module: it gets its own game name, so its colours are its own; press Build modules once it is made.${cloneBlocked() ? ' ' + cloneBlocked() + '.' : ''}`
    : kind === 'basegame' ? `A copy of ${b}: no module, ${hostWords('the HoD proxy')} runs it.${caps && !caps.sprites ? ` ${b} has no colours of its own yet, so it looks like its base.` : ''}`
    : varColoursWhy() ? `A variant: no module, and no colours of its own: ${varColoursWhy()}. Pick "an own module" to change its colours.`
    : `A variant: no module to build. All variants of ${b} in one level share their colours, and its shots keep the official ones (pick "an own module" for colours of its own).`;
  const noArt = (!!caps && !caps.sprites) || (kind === 'variant' && !!varColoursWhy());   // (make_variant refuses them)
  for (const id of ['var-hue', 'var-sat', 'var-light', 'var-tint-on', 'var-tint', 'var-tint-amt']) $(id).disabled = noArt;
  for (const sel of document.querySelectorAll('#var-swaps select[data-swap]')) sel.disabled = noArt;
  $('var-art-note').textContent = kind === 'variant' ? (noArt ? '(an own module only: a variant draws with the official sprites)' : '')
    : noArt ? '(not available for this enemy)' : '';
  varSizeState();
}

// The Size select (art.scale, T-em-variant-scale): an own module of a base whose body box comes from its sprite only;
// the server's dry run says why not (size.why) and the page count before and after (size.pages).
function varSizeWhy() {
  const kind = varIsDlcBase() ? $('var-kind').value : V.kind;
  if (kind === 'variant' && !isBg(V.base)) return 'A variant runs the official module: make it as an own module (clone) to change its size';
  if (S.lib.scale_refused && S.lib.scale_refused[V.base]) return S.lib.scale_refused[V.base];
  if (!V.size) return 'checking…';
  return V.size.why || '';
}
function varSizeState() {
  const why = varSizeWhy(), sel = $('var-size');
  sel.disabled = !!why;
  sel.title = why ? why[0].toUpperCase() + why.slice(1) : 'Its own size, rewritten at install';
  const p = V.size && !why && V.size.pages;
  $('var-size-note').textContent = why && why !== 'checking…' ? '(not for this enemy)' : p ? `pages: ${p[0]} → ${p[1]}` :
    V.size && V.size.error && +sel.value !== 1 ? `(${V.size.error})` : '';
}
function varSizeNow() { return $('var-size').disabled ? (+(V.from && V.from.art && V.from.art.scale) || 1) : +$('var-size').value || 1; }

async function varFields() {
  const f = V.from, locked = varLocked();
  $('var-stats').innerHTML = V_STATS.map(([k, label]) => varRow(k, label, f[k] || 0, '')).join('');
  const ix = await loadIndex();
  const items = '<option value="">keep</option><option value="0">nothing</option>' + Object.entries(groupItems(ix.items)).map(([kind, list]) =>
    `<optgroup label="${esc(kind)}">` + list.map((it) => `<option value="${it.id >>> 0}">${esc(it.name)}</option>`).join('') + '</optgroup>').join('');
  const souls = '<option value="">keep</option><option value="0">nothing</option>' + ix.items.filter((it) => it.kind === 'soul').map((it) => `<option value="${it.id >>> 0}">${esc(it.name)}</option>`).join('');
  const name = (id) => (ix.items.find((it) => (it.id >>> 0) === (id >>> 0)) || {}).name || (id ? '0x' + (id >>> 0).toString(16) : 'nothing');
  $('var-drops').innerHTML = ['common', 'rare', 'soul'].map((k) => `<span>${k[0].toUpperCase() + k.slice(1)}</span><span></span>` +
    `<select data-drop="${k}" title="Now: ${esc(name(f[k] || 0))}">${k === 'soul' ? souls : items}</select><span class="res" data-res="${k}">${esc(name(f[k] || 0))}</span>`).join('') +
    V_CHANCES.map(([k, label]) => varRow(k, label + ' %', (f[k] || 0) / 10, '%')).join('');
  const r = f.resist || new Array(11).fill(0);
  $('var-resist').innerHTML = S.lib.elements.map((n, i) => `<label>${esc(n)}<input type="number" min="-100" max="100" step="5" data-i="${i}" value="${r[i] | 0}" class="${r[i] < 0 ? 'weak' : r[i] > 0 ? 'strong' : ''}"></label>`).join('');
  for (const el of document.querySelectorAll('#var-stats input, #var-stats select, #var-drops input, #var-drops select, #var-resist input')) el.disabled = locked;
  $('var-locked').hidden = !locked;
  $('var-locked').textContent = locked ? `A copy of ${baseName(V.base)} fights with his own stats, drops and resistances: only its name and look change.` : '';
}
function varRow(k, label, now, unit) {
  return `<span>${esc(label)}</span><select data-op="${k}"><option value="mul">×</option><option value="set">=</option></select>` +
    `<input type="number" data-v="${k}" value="1" step="any" min="0"><span class="res" data-res="${k}" title="Now: ${now}${unit}">${now}${unit}</span>`;
}

// Its palette rows (as the Colours tab's swatches) for the swaps; the art info is cached per base in S.art.
async function varArtInfo(seq) {
  const caps = isBg(V.base) ? bgCaps(V.base) : null;
  if (caps && !caps.sprites) { $('var-swaps').innerHTML = '<span class="muted">None for this enemy</span>'; return; }
  if (!S.art[V.base]) {
    try { S.art[V.base] = await post('/api/enemylib/art', { base: V.base }); } catch (err) { $('var-swaps').textContent = err.message; return; }
  }
  if (seq !== V.seq) return;
  const rows = Object.keys(S.art[V.base].rows || {});
  const strip = (r) => `<span class="rowsw">${(S.art[V.base].rows[r] || []).slice(1).map((c) => `<i style="background:${esc(c)}"></i>`).join('')}</span>`;
  $('var-swaps').innerHTML = rows.length < 2 ? '<span class="muted">It has one palette row</span>' : rows.map((r) =>
    `<label>${strip(r)} row ${esc(r)} as <select data-swap="${esc(r)}"><option value="">itself</option>` +
    rows.filter((x) => x !== r).map((x) => `<option value="${esc(x)}"${String(V.swap[r]) === x ? ' selected' : ''}>row ${esc(x)}</option>`).join('') + '</select></label>').join('');
  varKindNote();   // (the new row selects take the kind's enabled state)
}

// The spec sent to the server (only what differs from the source).
function varSpec() {
  const spec = { name: $('var-name').value.trim() };
  if (varIsDlcBase()) spec.kind = $('var-kind').value;
  const hue = +$('var-hue').value, sat = +$('var-sat').value, light = +$('var-light').value;
  const tint = $('var-tint-on').checked;
  const swap = {};
  for (const s of document.querySelectorAll('#var-swaps select[data-swap]')) if (s.value !== '') swap[s.dataset.swap] = +s.value;
  if (!$('var-hue').disabled)   // (colours it can't have are not sent: the source's stay as they are)
    spec.art = { hue: hue || null, sat: sat === 100 ? null : sat, light: light === 100 ? null : light,
      tint: tint ? $('var-tint').value : null, tint_amount: tint ? +$('var-tint-amt').value : null, swap: Object.keys(swap).length ? swap : null };
  if (!$('var-size').disabled) { spec.art = spec.art || {}; spec.art.scale = +$('var-size').value === 1 ? null : +$('var-size').value; }
  if (varLocked()) return spec;
  const stats = {};
  for (const [k] of V_STATS.concat(V_CHANCES)) {
    const op = document.querySelector(`select[data-op="${k}"]`).value, v = +document.querySelector(`input[data-v="${k}"]`).value;
    if (!Number.isFinite(v)) continue;
    if (op === 'mul' && v === 1) continue;
    stats[k] = { [op]: op === 'set' && k.endsWith('_chance') ? Math.round(v * 10) : v };
  }
  for (const s of document.querySelectorAll('#var-drops select[data-drop]')) if (s.value !== '') stats[s.dataset.drop] = { set: +s.value };
  if (Object.keys(stats).length) spec.stats = stats;
  const now = V.from.resist || new Array(11).fill(0);
  const res = [...document.querySelectorAll('#var-resist input')].map((el) => +el.value);
  if (res.some((v, i) => v !== (now[i] | 0))) spec.resist = res;
  return spec;
}
function varMsg(text, err) { $('var-msg').textContent = text; $('var-msg').classList.toggle('err', !!err); }

// Something changed: the preview (its colours) and the values it would get (a dry run), each a little later.
function varChanged() {
  $('var-hue-v').textContent = `${$('var-hue').value}°`; $('var-sat-v').textContent = `${$('var-sat').value}%`;
  $('var-light-v').textContent = `${$('var-light').value}%`; $('var-tint-amt-v').textContent = `${$('var-tint-amt').value}%`;
  clearTimeout(V.wait); V.wait = setTimeout(varPreview, 200);
  clearTimeout(V.dry); V.dry = setTimeout(varDry, 250);
}
async function varDry() {
  if (!V.from) return;
  const seq = V.seq, spec = varSpec();
  if (!spec.name) { varMsg('Give it a name', true); return; }
  try {
    const r = await post('/api/enemylib/variant', { source: varSourceRef(), spec, dry: true }), e = r.enemy;
    if (seq !== V.seq) return;
    V.last = e;
    V.size = r.size || { why: null, pages: null };
    varSizeState();
    for (const [k] of V_STATS.concat(V_CHANCES)) {
      const el = document.querySelector(`.res[data-res="${k}"]`), was = V.from[k] || 0, now = e[k] || 0, ch = k.endsWith('_chance');
      el.textContent = was === now ? `${ch ? was / 10 : was}${ch ? '%' : ''}` : `${ch ? was / 10 : was} → ${ch ? now / 10 : now}${ch ? '%' : ''}`;
      el.className = 'res' + (now > was ? ' up' : now < was ? ' down' : '');
    }
    varMsg(`${e.name}: ${e.kind === 'clone' ? 'an own module (build it after)' : e.kind === 'basegame' ? 'a base-game copy' : 'a variant'} of ${baseName(e.base)}`);
  } catch (err) { if (seq === V.seq) varMsg(err.message, true); }
}
function varSourceRef() { return V.src.startsWith('id:') ? { id: V.src.slice(3) } : { base: V.src.slice(5) }; }

// The live preview: its first animation drawn by the server with the colours the variant would have.
async function varPreview() {
  if (!V.from || $('var-dlg').open === false) return;
  const caps = isBg(V.base) ? bgCaps(V.base) : null;
  if (caps && !caps.sprites) { V.sprite = null; return; }
  const a = Object.assign({}, V.art);
  for (const [k, v] of Object.entries(varSpec().art || {})) if (v !== null) a[k] = v;
  for (const k of Object.keys(a)) if (a[k] === undefined) delete a[k];
  const body = { base: V.base, art: a, anim: 0 }, key = JSON.stringify(body);
  if (key === V.key) return;
  V.key = key;
  try {
    const m = await post('/api/enemylib/sprite', body);
    if (V.key !== key) return;
    const im = new Image();
    im.onload = () => { m.im = im; V.sprite = m; V.t0 = performance.now(); };
    im.src = m.image_data;
  } catch (err) { V.key = ''; varMsg('Preview: ' + err.message, true); }
}
function varDraw(t) {
  requestAnimationFrame(varDraw);
  const m = V.sprite, cv = $('var-pv');
  if (!m || !m.im || !$('var-dlg').open) return;
  const ctx = cv.getContext('2d');
  // (its size drawn on top of the zoom 100 % gets, so sizes compare; nearest neighbour as the install's resample)
  const scale = Math.max(1, Math.min(4, Math.floor(Math.min(180 / m.w, 140 / m.h)))) * varSizeNow();
  const w = Math.round(m.w * scale), h = Math.round(m.h * scale);
  if (cv.width !== w + 20 || cv.height !== h + 20) { cv.width = w + 20; cv.height = h + 20; }
  const f = animFrameAt(m.durations, t - V.t0, true, m.frames);
  ctx.imageSmoothingEnabled = false;
  ctx.clearRect(0, 0, cv.width, cv.height);
  ctx.drawImage(m.im, f * m.w, 0, m.w, m.h, 10, 10, w, h);
}
requestAnimationFrame(varDraw);

async function varMake() {
  if (!V.from || $('var-make').disabled) return;   // (no source loaded; or a Make still running: never two variants)
  const spec = varSpec();
  if (!spec.name) { varMsg('Give it a name', true); return; }
  const clone = (varIsDlcBase() ? $('var-kind').value : V.kind) === 'clone';
  if (clone && cloneBlocked()) { varMsg(cloneBlocked(), true); return; }
  $('var-make').disabled = true;
  try {
    const e = (await post('/api/enemylib/variant', { source: varSourceRef(), spec })).enemy;
    $('var-dlg').close();
    S.dirty = false;
    await loadLib();
    await select(e.id);
    status(`${e.name} made from ${varSourceName() || baseName(e.base)}` + (clone ? ': press Build modules to build its module' : ''));
  } catch (err) { varMsg('Not made: ' + err.message, true); } finally { $('var-make').disabled = false; }
}

$('em-variant').onclick = () => varOpen();
$('var-src').onchange = () => varSource();
$('var-kind').onchange = () => { varKindNote(); varChanged(); };
$('var-name').oninput = () => { V.named = true; varChanged(); };
$('var-dlg').addEventListener('input', (ev) => { if (ev.target.id !== 'var-name') varChanged(); });
$('var-dlg').addEventListener('change', (ev) => {
  const t = ev.target;
  if (t.matches('#var-resist input')) t.className = +t.value < 0 ? 'weak' : +t.value > 0 ? 'strong' : '';
  if (t.matches('select[data-op]')) {   // (× starts at 1, = at the value now)
    const k = t.dataset.op, inp = document.querySelector(`input[data-v="${k}"]`);
    inp.value = t.value === 'mul' ? 1 : k.endsWith('_chance') ? (V.from[k] || 0) / 10 : V.from[k] || 0;
  }
  if (t.id !== 'var-src' && t.id !== 'var-kind') varChanged();
});
$('var-cancel').onclick = () => $('var-dlg').close();
$('var-make').onclick = () => varMake();
