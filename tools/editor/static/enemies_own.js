'use strict';
// The Enemy Maker's tabs for an enemy made from scratch (kind "own": hodlib/scratch/ownedit.py; server ops own_import and
// own_pack in tools/editor/enemymaker.py). M4 step 2: the Art tab. Its pictures are PNG frames (several at once) or one
// sheet cut by a grid (cell size, count, margin, spacing, columns, with a live overlay). Each picture or non-empty cell
// becomes a frame (pivot: the middle under its lowest row; boxes come with the Frames tab). The packed view shows what
// the game gets: pages, palette rows, each frame packed or as drawn, and a warning (with before / after) where a part
// had more than 15 colours and was reduced. Stats, Bestiary and the action bar stay shared (enemies.js).
// M4 step 3: the Frames tab (each frame's pivot and boxes 0-3 dragged on a canvas: box 0 is the body, the others are kept
// for later; onion skin, zoom, arrow-key nudges, copy boxes to the next frames, checks) and the Animations tab (keys of
// [frame, 1/60 s], loop or play once, a preview at game speed, a check of the animations the AI plays).
// M4 step 4: the Behaviour tab (stand still / the built-in patrol with walker.Patrol's fields / my AI, which moves the
// page's AI editor (#ai-sec, enemies_ai.js) into the tab; gravity where the walker allows it; the collision box from
// box 0 with a half width, or by hand). Build, Test in game and Export are the shared action bar's (enemies.js).
// M4 step 5: "Start from…" (ownStart*, at the end): one part from an installed base-game or DLC enemy.
const OWN = { pack: null, packKey: '', wait: 0, frame: 0, view: 'packed', grid: null, seq: 0,
  tab: 'art', sel: 'pivot', zoom: 4, drag: null, fb: null, anim: 0, playing: true, t0: 0, pausedAt: 0, raf: 0, ai: { key: '', script: '', tok: 0 } };
const ownCur = () => (S.cur && S.cur.kind === 'own' ? S.cur : null);

// ---------------------------------------------------------------- showing the tabs
function scratchRender() {
  const e = ownCur();
  $('em-own').classList.toggle('hidden', !e);
  document.querySelector('.em-main').classList.toggle('own', !!e);
  obPlaceAi(!!e);   // (the AI editor: in the Behaviour tab for an enemy made from scratch, in the form for the others)
  if (!e) return;
  ownPics();
  ownPackSoon(true);
  ownTabShow(OWN.tab);
}
const _ownRenderForm = renderForm;
renderForm = async function () { await _ownRenderForm(); scratchRender(); };   // eslint-disable-line no-global-assign

// The pictures: a thumbnail per picture (with Remove), or the sheet with its grid.
function ownPics() {
  const own = ownCur().own, box = $('own-pics');
  const sheet = own.sheet;
  box.classList.toggle('sheet', !!sheet);
  $('own-regrid').classList.toggle('hidden', !sheet);
  if (sheet) {
    $('own-src-note').textContent = `(one sheet: ${sheet.count} cells of ${sheet.cell[0]}×${sheet.cell[1]}, ${own.frames.length} frame${own.frames.length === 1 ? '' : 's'})`;
    box.innerHTML = `<div class="own-pic sheet"><img src="/assets/${encodeURIComponent(sheet.image)}" alt=""><span class="nm">${esc(sheet.image)}</span>` +
      '<button type="button" class="ghost small" data-own-del-sheet="1" title="Remove the sheet and its frames">×</button></div>';
    return;
  }
  const imgs = own.images || [];
  $('own-src-note').textContent = imgs.length ? `(${imgs.length} picture${imgs.length === 1 ? '' : 's'}, ${own.frames.length} frame${own.frames.length === 1 ? '' : 's'})` : '(none yet)';
  box.innerHTML = imgs.map((n, i) => `<div class="own-pic" data-i="${i}"><img src="/assets/${encodeURIComponent(n)}" alt="" loading="lazy">` +
    `<span class="nm" title="${esc(n)}">${i}: ${esc(n)}</span><button type="button" class="ghost small" data-own-del="${i}" title="Remove this picture and its frame">×</button></div>`).join('') ||
    '<span class="muted small">Add PNG frames (one picture per frame, transparent background), or one sheet holding them all.</span>';
}

// ---------------------------------------------------------------- frames follow the pictures
// own.frames changes: old frame index -> new one (-1: gone); animation keys follow (keys of gone frames are dropped).
function ownSetFrames(own, frames, map) {
  own.frames = frames;
  for (const a of own.anims || []) a.keys = a.keys.filter((k) => map[k[0]] >= 0).map((k) => [map[k[0]], k[1]]);
  if (OWN.frame >= frames.length) OWN.frame = Math.max(0, frames.length - 1);
  if (own.anims && OWN.anim >= own.anims.length) OWN.anim = Math.max(0, own.anims.length - 1);
}
const frameName = (fileName) => String(fileName).replace(/\.png$/i, '').replace(/[^\x20-\x7e]/g, '_').slice(0, 15);
// A file name the server takes: letters, digits, space, - _ . and .png (it refuses anything else, paths too).
function ownFileName(n) {
  const stem = String(n).replace(/\.png$/i, '').replace(/[^A-Za-z0-9_\-. ]/g, '_').replace(/\.{2,}/g, '_').replace(/^[ .]+|[ .]+$/g, '');
  return (stem || 'frame').slice(0, 50) + '.png';
}
const isPng = (f) => /\.png$/i.test(f.name) || f.type === 'image/png';

async function ownAddFiles(files) {
  const e = ownCur(); if (!e || !files.length) return;
  const bad = files.filter((f) => !isPng(f));
  if (bad.length) { status(`Frames are PNG pictures: ${bad.map((f) => f.name).join(', ')} ${bad.length > 1 ? 'are' : 'is'} not`, true); return; }
  if (e.own.sheet && !confirm(`${e.name}'s frames come from a sheet. Use separate pictures instead? The sheet's ${e.own.frames.filter((fr) => 'src' in fr).length} frames are replaced.`)) return;
  const got = [], fails = [];
  for (const f of files) {   // (one at a time: each is checked and kept on the server)
    try { got.push([f, await post('/api/enemylib/own_import', { name: ownFileName(f.name), data: await readFile(f) })]); }
    catch (err) { fails.push(`${f.name}: ${err.message}`); }
    if (!S.cur || S.cur.id !== e.id) { status(`The pictures were not added to ${e.name}: another enemy was picked meanwhile`, true); return; }
  }
  if (got.length) {
    edit((x) => {
      const own = x.own;
      if (own.sheet) {   // (pictures replace the sheet: its frames go, game and ROM frames stay)
        const map = [], keep = [];
        own.frames.forEach((fr, i) => { if (!('src' in fr)) { map[i] = keep.length; keep.push(fr); } else map[i] = -1; });
        delete own.sheet; own.images = [];
        ownSetFrames(own, keep, map);
      }
      own.images = own.images || [];
      for (const [f, r] of got) {
        own.frames.push({ src: own.images.length, pivot: r.frames[0].pivot, name: frameName(f.name) });
        own.images.push(r.name);
      }
    });
    ownPics(); ownPackSoon(true);
  }
  status(got.length ? `Added ${got.length} frame${got.length === 1 ? '' : 's'}` + (fails.length ? `; not added: ${fails.join('; ')}` : '') : 'Not added: ' + fails.join('; '), fails.length > 0);
}
function ownRemovePicture(i) {
  edit((x) => {
    const own = x.own, map = [], keep = [];
    own.frames.forEach((fr, k) => {
      if (fr.src === i) { map[k] = -1; return; }
      map[k] = keep.length;
      keep.push(fr.src > i ? Object.assign({}, fr, { src: fr.src - 1 }) : fr);
    });
    own.images.splice(i, 1);
    ownSetFrames(own, keep, map);
  });
  ownPics(); ownPackSoon(true);
}
function ownRemoveSheet() {
  if (!confirm('Remove the sheet and its frames?')) return;
  edit((x) => {
    const own = x.own, map = [], keep = [];
    own.frames.forEach((fr, k) => { if (!('src' in fr)) { map[k] = keep.length; keep.push(fr); } else map[k] = -1; });
    delete own.sheet; own.images = [];
    ownSetFrames(own, keep, map);
  });
  ownPics(); ownPackSoon(true);
}
// A sheet cut by the grid: frames for its non-empty cells. A frame on a cell that is still there keeps its pivot,
// boxes and name; game and ROM frames stay.
function ownApplySheet(r) {
  edit((x) => {
    const own = x.own, old = own.sheet ? own.frames : [], bySrc = {};
    old.forEach((fr, k) => { if ('src' in fr && !(fr.src in bySrc)) bySrc[fr.src] = k; });
    const map = own.frames.map(() => -1), frames = [];
    for (const nf of r.frames) {
      const k = bySrc[nf.src];
      if (k !== undefined) { map[k] = frames.length; frames.push(old[k]); }
      else frames.push({ src: nf.src, pivot: nf.pivot, name: `cell ${nf.src}` });
    }
    own.frames.forEach((fr, k) => { if (!('src' in fr)) { map[k] = frames.length; frames.push(fr); } });
    delete own.images;
    own.sheet = r.sheet;
    ownSetFrames(own, frames, map);
  });
  ownPics(); ownPackSoon(true);
  status(`Sheet cut into ${r.frames.length} frame${r.frames.length === 1 ? '' : 's'}` + (r.empty.length ? ` (empty cells left out: ${r.empty.join(', ')})` : ''));
}
$('own-files').onchange = async () => { const fs = [...$('own-files').files]; $('own-files').value = ''; await ownAddFiles(fs); };
$('own-pics').addEventListener('click', (ev) => {
  const b = ev.target.closest('button'); if (!b) return;
  if (b.dataset.ownDel !== undefined) ownRemovePicture(+b.dataset.ownDel);
  else if (b.dataset.ownDelSheet) ownRemoveSheet();
});

// ---------------------------------------------------------------- the sheet's grid dialog
// The same cutting as ownedit.slice_sheet: columns = all that fit (or fewer), cells left to right, top to bottom.
function gridCells(W, H, g) {
  const fit = Math.max(0, Math.floor((W - g.mx + g.sx) / (g.cw + g.sx)));
  const cols = g.cols ? Math.min(g.cols, fit) : fit;
  const rows = Math.max(0, Math.floor((H - g.my + g.sy) / (g.ch + g.sy)));
  return { cols, rows, holds: cols * rows };
}
function gridRead() {
  const v = (id) => { const t = $(id).value.trim(); return t === '' ? null : Math.round(+t); };
  return { cw: v('g-cw'), ch: v('g-ch'), count: v('g-count'), mx: v('g-mx') || 0, my: v('g-my') || 0, sx: v('g-sx') || 0, sy: v('g-sy') || 0, cols: v('g-cols') };
}
// Which cells of the grid hold opaque pixels (alpha 128 or more, as the packer).
function gridEmpty(g, layout) {
  const G = OWN.grid, out = [];
  for (let i = 0; i < Math.min(g.count, layout.holds); i++) {
    const x = g.mx + (i % layout.cols) * (g.cw + g.sx), y = g.my + Math.floor(i / layout.cols) * (g.ch + g.sy);
    let any = false;
    for (let yy = y; yy < y + g.ch && !any; yy++) for (let xx = x; xx < x + g.cw; xx++) if (G.alpha[yy * G.w + xx] >= 128) { any = true; break; }
    if (!any) out.push(i);
  }
  return out;
}
function gridDraw() {
  const G = OWN.grid; if (!G) return;
  const g = gridRead(), cv = $('g-cv'), ctx = cv.getContext('2d');
  const ok = [g.cw, g.ch, g.count].every((n) => Number.isFinite(n) && n >= 1) && g.cw <= 4096 && g.ch <= 4096 && g.count <= 1024 &&
    [g.mx, g.my, g.sx, g.sy].every((n) => Number.isFinite(n) && n >= 0) && (g.cols === null || (Number.isFinite(g.cols) && g.cols >= 1));
  const k = Math.max(0.25, Math.min(4, Math.floor(Math.min(800 / G.w, 600 / G.h) * 4) / 4 || 0.25));
  cv.width = Math.round(G.w * k); cv.height = Math.round(G.h * k);
  ctx.imageSmoothingEnabled = false;
  ctx.drawImage(G.im, 0, 0, cv.width, cv.height);
  if (!ok) { $('g-note').textContent = 'Cell size and count are whole numbers from 1; margin and spacing from 0.'; $('g-note').className = 'small err'; $('g-ok').disabled = true; return null; }
  const L = gridCells(G.w, G.h, g), empty = gridEmpty(g, L);
  ctx.lineWidth = 1; ctx.font = '10px sans-serif';
  for (let i = 0; i < L.holds; i++) {
    const x = (g.mx + (i % L.cols) * (g.cw + g.sx)) * k, y = (g.my + Math.floor(i / L.cols) * (g.ch + g.sy)) * k;
    const used = i < g.count, blank = empty.includes(i);
    ctx.strokeStyle = !used ? 'rgba(160,160,160,.35)' : blank ? '#e8b84a' : '#4aa3ff';
    ctx.strokeRect(x + 0.5, y + 0.5, g.cw * k - 1, g.ch * k - 1);
    if (used && blank) { ctx.fillStyle = 'rgba(232,184,74,.18)'; ctx.fillRect(x, y, g.cw * k, g.ch * k); }
    if (used && g.cw * k >= 14) { ctx.fillStyle = blank ? '#e8b84a' : '#4aa3ff'; ctx.fillText(String(i), x + 2, y + 10); }
  }
  const short = L.holds < g.count;
  $('g-note').className = 'small' + (short || empty.length >= g.count ? ' err' : '');
  $('g-note').textContent = short ? `The sheet (${G.w}×${G.h}) holds ${L.holds} cells of ${g.cw}×${g.ch} with that margin and spacing, not ${g.count}.`
    : empty.length >= g.count ? 'Every cell is empty: check the cell size, margin and spacing.'
      : `${g.count - empty.length} frame${g.count - empty.length === 1 ? '' : 's'} (${L.cols} a row)` + (empty.length ? `; empty cells left out: ${empty.join(', ')}` : '') + '.';
  $('g-ok').disabled = short || empty.length >= g.count;
  return g;
}
async function gridOpen(src, name, data, sheet) {
  const im = new Image(), id = S.cur && S.cur.id;
  im.src = src;
  try { await im.decode(); } catch (err) { status('That sheet could not be read: ' + (err.message || err), true); return; }
  if (!S.cur || S.cur.id !== id) return;   // (another enemy picked meanwhile: its frames are not this sheet's)
  const c = document.createElement('canvas'); c.width = im.naturalWidth; c.height = im.naturalHeight;
  const cx = c.getContext('2d'); cx.drawImage(im, 0, 0);
  const px = cx.getImageData(0, 0, c.width, c.height).data, alpha = new Uint8Array(c.width * c.height);
  for (let i = 0; i < alpha.length; i++) alpha[i] = px[i * 4 + 3];
  OWN.grid = { im, w: c.width, h: c.height, alpha, name, data };
  const s = sheet || null;
  const cw = s ? s.cell[0] : (c.width % c.height === 0 ? c.height : c.width), ch = s ? s.cell[1] : c.height;
  for (const [id, v] of [['g-cw', cw], ['g-ch', ch], ['g-mx', s ? s.margin[0] : 0], ['g-my', s ? s.margin[1] : 0],
    ['g-sx', s ? s.spacing[0] : 0], ['g-sy', s ? s.spacing[1] : 0], ['g-cols', s && s.columns ? s.columns : '']]) $(id).value = v;
  if (s) $('g-count').value = s.count;
  else {   // (all cells up to the last one with pixels)
    const g = Object.assign(gridRead(), { count: 1024 }), L = gridCells(c.width, c.height, g), empty = new Set(gridEmpty(Object.assign({}, g, { count: L.holds }), L));
    let last = 0; for (let i = 0; i < L.holds; i++) if (!empty.has(i)) last = i;
    $('g-count').value = Math.max(1, Math.min(1024, last + 1));
  }
  $('own-grid-dlg').showModal();
  gridDraw();
}
for (const id of ['g-cw', 'g-ch', 'g-count', 'g-mx', 'g-my', 'g-sx', 'g-sy', 'g-cols']) $(id).addEventListener('input', gridDraw);
$('g-cancel').onclick = () => { $('own-grid-dlg').close(); OWN.grid = null; };
$('g-ok').onclick = async () => {
  const g = gridDraw(), G = OWN.grid; if (!g || !G) return;
  const body = { name: G.name, sheet: { cell: [g.cw, g.ch], count: g.count, margin: [g.mx, g.my], spacing: [g.sx, g.sy], columns: g.cols } };
  if (G.data) body.data = G.data;
  $('g-ok').disabled = true;
  try {
    const r = await post('/api/enemylib/own_import', body);
    $('own-grid-dlg').close(); OWN.grid = null;
    ownApplySheet(r);
  } catch (err) { $('g-note').textContent = err.message; $('g-note').className = 'small err'; } finally { $('g-ok').disabled = false; }
};
$('own-sheet-file').onchange = async () => {
  const f = $('own-sheet-file').files[0]; $('own-sheet-file').value = '';
  const e = ownCur(); if (!f || !e) return;
  if (!isPng(f)) { status(`A sheet is a PNG picture: ${f.name} is not`, true); return; }
  if ((e.own.images || []).length && !confirm(`${e.name}'s frames come from ${e.own.images.length} picture(s). Use a sheet instead? Their frames are replaced.`)) return;
  const data = await readFile(f);
  if (!S.cur || S.cur.id !== e.id) return;   // (another enemy picked meanwhile)
  await gridOpen(data, ownFileName(f.name), data, null);
};
$('own-regrid').onclick = () => { const e = ownCur(); if (e && e.own.sheet) gridOpen('/assets/' + encodeURIComponent(e.own.sheet.image), e.own.sheet.image, null, e.own.sheet); };

// ---------------------------------------------------------------- the packed view
function ownPackSoon(now) { clearTimeout(OWN.wait); OWN.wait = setTimeout(ownPack, now ? 0 : 250); }
async function ownPack() {
  const e = ownCur(); if (!e) return;
  const key = JSON.stringify(e.own), seq = ++OWN.seq;
  if (key === OWN.packKey && OWN.pack) { ownPackRender(); return; }
  $('own-pack-note').textContent = e.own.frames.length ? '(packing…)' : '';
  try {
    const r = await post('/api/enemylib/own_pack', { enemy: { name: e.name, own: e.own } });
    if (seq !== OWN.seq || ownCur() !== e) return;
    OWN.pack = r; OWN.packKey = key;
  } catch (err) {
    if (seq !== OWN.seq) return;
    OWN.pack = null; OWN.packKey = '';
    $('own-pack-note').textContent = '(not packed: ' + err.message + ')';
    status('Packing: ' + err.message, true);
  }
  ownPackRender();
  if (OWN.tab !== 'art') ownTabRender();   // (the Frames and Animations tabs draw the packed pictures too)
}
function ownPackRender() {
  const p = OWN.pack, e = ownCur(); if (!e) return;
  if (!p || !p.frames.length) {
    if (p) $('own-pack-note').textContent = '(no frames yet)';
    for (const id of ['own-pages', 'own-rows']) $(id).innerHTML = '';
    $('own-frame').innerHTML = ''; $('own-warn').classList.add('hidden'); $('own-ba').classList.add('hidden');
    const cv = $('own-cv'); cv.getContext('2d').clearRect(0, 0, cv.width, cv.height);
    return;
  }
  const nr = Object.keys(p.rows).length;
  $('own-pack-note').textContent = `(${p.frames.length} frame${p.frames.length === 1 ? '' : 's'}: ${p.parts} parts, ${p.unique} kept once, on ${p.pages.length} page${p.pages.length === 1 ? '' : 's'}, ${nr} palette row${nr === 1 ? '' : 's'})`;
  // colour loss
  $('own-warn').classList.toggle('hidden', !p.warnings.length);
  const lostFrames = [...new Set(p.reduced.map((r) => r.frame))];
  $('own-warn').innerHTML = p.warnings.length ? `<b>Colours reduced.</b> A part of a frame holds 15 colours at most (plus transparent); these had more, ` +
    'so their colours were reduced automatically. Pick one to compare before and after; fewer colours in your picture keep it exact.' +
    '<ul>' + p.warnings.map((w, i) => `<li data-frame="${lostFrames[i]}">${esc(w)}</li>`).join('') + '</ul>' : '';
  $('own-frame').innerHTML = p.frames.map((f, i) => `<option value="${i}">${i}: ${esc((e.own.frames[i] && e.own.frames[i].name) || f.name)}${f.lost.length ? ' (colours reduced)' : ''}</option>`).join('');
  OWN.frame = Math.min(OWN.frame, p.frames.length - 1);
  $('own-frame').value = String(OWN.frame);
  $('own-pages').innerHTML = p.pages.map((src, i) => `<div class="em-page"><img src="${src}" alt=""><div class="small">page ${i} · f_${esc(e.own.stem)}${i ? i : ''}.csr</div></div>`).join('');
  $('own-rows').innerHTML = Object.entries(p.rows).map(([row, cols]) => `<div class="row"><b>${row}</b>` +
    cols.map((c, i) => i ? `<span class="own-row-sw" style="background:${esc(c)}" title="${esc(c)}"></span>` : '<span class="clear" title="Transparent"></span>').join('') + '</div>').join('');
  ownFrameDraw();
}
const ownImg = {};
function loadImg(src) {
  if (ownImg[src]) return ownImg[src];
  const im = new Image(); im.src = src;
  ownImg[src] = im.decode().then(() => im);
  const keys = Object.keys(ownImg); if (keys.length > 600) delete ownImg[keys[0]];
  return ownImg[src];
}
// The chosen frame, packed or as drawn, around its pivot (both views on the same spot); reduced parts outlined.
async function ownFrameDraw() {
  const p = OWN.pack; if (!p || !p.frames.length) return;
  const i = OWN.frame, f = p.frames[i], seq = OWN.seq;
  const [pk, og] = await Promise.all([loadImg(f.packed), loadImg(f.original)]);
  if (seq !== OWN.seq || OWN.pack !== p || OWN.frame !== i) return;
  const x0 = Math.min(f.packed_at[0], f.original_at[0]), y0 = Math.min(f.packed_at[1], f.original_at[1]);
  const x1 = Math.max(f.packed_at[0] + pk.naturalWidth, f.original_at[0] + og.naturalWidth, 1), y1 = Math.max(f.packed_at[1] + pk.naturalHeight, f.original_at[1] + og.naturalHeight, 1);
  const w = x1 - x0, h = y1 - y0, k = Math.max(1, Math.min(6, Math.floor(Math.min(380 / w, 240 / h))));
  const cv = $('own-cv'), ctx = cv.getContext('2d');
  cv.width = w * k + 20; cv.height = h * k + 20;
  ctx.imageSmoothingEnabled = false;
  const im = OWN.view === 'original' ? og : pk, at = OWN.view === 'original' ? f.original_at : f.packed_at;
  ctx.drawImage(im, 10 + (at[0] - x0) * k, 10 + (at[1] - y0) * k, im.naturalWidth * k, im.naturalHeight * k);
  ctx.strokeStyle = '#e8b84a';
  for (const l of f.lost) ctx.strokeRect(10 + (l.rect[0] - x0) * k + 0.5, 10 + (l.rect[1] - y0) * k + 0.5, l.rect[2] * k - 1, l.rect[3] * k - 1);
  ctx.strokeStyle = '#e5566d';   // (the pivot: where the game places the enemy)
  const px = 10 - x0 * k, py = 10 - y0 * k;
  ctx.beginPath(); ctx.moveTo(px - 4, py + 0.5); ctx.lineTo(px + 5, py + 0.5); ctx.moveTo(px + 0.5, py - 4); ctx.lineTo(px + 0.5, py + 5); ctx.stroke();
  // before / after, when its colours were reduced
  $('own-ba').classList.toggle('hidden', !f.lost.length);
  if (f.lost.length) {
    for (const [id, src, sat] of [['own-before', og, f.original_at], ['own-after', pk, f.packed_at]]) {
      const c = $(id), cx = c.getContext('2d');
      c.width = w * k; c.height = h * k;
      cx.imageSmoothingEnabled = false;
      cx.drawImage(src, (sat[0] - x0) * k, (sat[1] - y0) * k, src.naturalWidth * k, src.naturalHeight * k);
      cx.strokeStyle = '#e8b84a';
      for (const l of f.lost) cx.strokeRect((l.rect[0] - x0) * k + 0.5, (l.rect[1] - y0) * k + 0.5, l.rect[2] * k - 1, l.rect[3] * k - 1);
    }
  }
}
$('own-frame').onchange = () => { OWN.frame = +$('own-frame').value || 0; ownFrameDraw(); };
$('own-view').addEventListener('click', (ev) => {
  const b = ev.target.closest('button[data-v]'); if (!b) return;
  OWN.view = b.dataset.v;
  for (const x of $('own-view').querySelectorAll('button')) x.classList.toggle('on', x === b);
  ownFrameDraw();
});
$('own-warn').addEventListener('click', (ev) => {
  const li = ev.target.closest('li[data-frame]'); if (!li) return;
  OWN.frame = +li.dataset.frame; $('own-frame').value = li.dataset.frame; ownFrameDraw();
});

// ---------------------------------------------------------------- the tabs
function ownTabShow(tab) {
  OWN.tab = ['art', 'frames', 'anims', 'behaviour', 'shots', 'more'].includes(tab) ? tab : 'art';
  for (const b of $('own-tabs').querySelectorAll('button[data-tab]')) b.classList.toggle('on', b.dataset.tab === OWN.tab);
  for (const t of ['art', 'frames', 'anims', 'behaviour', 'shots', 'more']) $('own-' + t).classList.toggle('hidden', t !== OWN.tab);
  if (OWN.tab === 'art') ownPackSoon(true);   // (pivots may have moved: the packed view follows)
  ownTabRender();
}
function ownTabRender() {
  if (!ownCur()) return;
  if (OWN.tab === 'frames') ofRender();
  else if (OWN.tab === 'anims') oaRender();
  else if (OWN.tab === 'behaviour') obRender();
  else if (OWN.tab === 'shots') osRender();
  else if (OWN.tab === 'more') abRender();   // (enemies_abilities.js)
  cancelAnimationFrame(OWN.raf);
  if (OWN.tab === 'anims') OWN.raf = requestAnimationFrame(oaTick);
}
$('own-tabs').addEventListener('click', (ev) => {
  const b = ev.target.closest('button[data-tab]'); if (!b || b.disabled) return;
  ownTabShow(b.dataset.tab);
});
const ownPlural = (n, w) => `${n} ${w}${n === 1 ? '' : w.endsWith('x') ? 'es' : 's'}`;
// A packed-view picture as an Image once it has loaded (null before; `then` runs when it arrives).
const ownIm = {};
function ownImSync(src, then) {
  if (ownIm[src]) return ownIm[src];
  loadImg(src).then((im) => {
    ownIm[src] = im;
    const keys = Object.keys(ownIm); if (keys.length > 600) delete ownIm[keys[0]];
    if (then) then(im);
  }).catch(() => {});
  return null;
}

// ---------------------------------------------------------------- a frame's pivot and boxes
// Picture coordinates; boxes [x0, y0, x1, y1] (x1 / y1 past the last pixel, as ownedit). A game frame without its own
// pivot or boxes uses its base frame's (from the packed view, which reports what the build uses).
function ofPivot(i) {
  const f = ownCur().own.frames[i], p = OWN.pack && OWN.pack.frames[i];
  return (f && f.pivot) || (p && p.pivot) || [0, 0];
}
function ofBoxes(i) {
  const f = ownCur().own.frames[i], p = OWN.pack && OWN.pack.frames[i];
  return (f && f.boxes) || (f && 'game' in f && p && p.boxes) || [];
}
// The frame's own copies, made before a change (a game frame's defaults become its own).
function ofOwn(fr, i) {
  if (!fr.pivot) fr.pivot = ofPivot(i).slice();
  if (!fr.boxes) fr.boxes = ofBoxes(i).map((b) => b.slice());
  return fr;
}
const ofClamp = (v) => Math.max(-4096, Math.min(4096, Math.round(v)));
const OF_ROLE = ['body', 'kept for later', 'kept for later', 'kept for later'];
// M5: box 1 is the attack box when the enemy says so (own.attack_box): it hurts players and can't be hit
const ofRole = (k, own) => (k === 1 && own && own.attack_box ? 'attack' : OF_ROLE[k]);
const ofKind = (k, own) => (k === 0 ? 'body' : ofRole(k, own) === 'attack' ? 'attack' : 'later');

// The Frames tab's checks (shown under the canvas; clicking one picks its frame). level: warn | info.
function ownFrameMsgs(e) {
  const own = e.own, out = [], used = new Set(), later = [];
  for (const a of own.anims || []) for (const k of a.keys) used.add(k[0]);
  own.frames.forEach((f, i) => {
    const bx = ofBoxes(i), [px, py] = ofPivot(i), p = OWN.pack && OWN.pack.frames[i];
    if (!bx.length) out.push({ frame: i, level: 'warn', text: `frame ${i}: box 0 (body) is missing: players can't hit it there and it doesn't hurt on touch` });
    bx.forEach((b, k) => {
      if (b[2] <= b[0] || b[3] <= b[1]) out.push({ frame: i, level: 'warn', text: `frame ${i}: box ${k} (${ofRole(k, own)}) has no size` });
      if (k && ofKind(k, own) === 'later') later.push(i);
    });
    // M5 game test 2026-11-30: a player's hurt box is only 8 px wide, and an AI attacks a player already standing
    // against its body, so an attack box that only starts at the body's edge never reaches anyone
    if (own.attack_box && bx.length > 1 && Math.min(bx[0][2], bx[1][2]) - Math.max(bx[0][0], bx[1][0]) < 8)
      out.push({ frame: i, level: 'warn', text: `frame ${i}: the attack box (box 1) overlaps the body box by less than 8 px: a player standing against the enemy is not in it, so it rarely hurts anyone (let it reach into the front of the body)` });
    if (p && p.size) {
      const dx = Math.max(0, -px, px - p.size[0]), dy = Math.max(0, -py, py - p.size[1]);
      if (dx > 32 || dy > 32) out.push({ frame: i, level: 'warn', text: `frame ${i}: the pivot is ${Math.max(dx, dy)} px outside its picture: the game draws the picture that far from where the enemy stands` });
    }
  });
  if (later.length) {
    const fs = [...new Set(later)];
    out.push({ frame: fs[0], level: 'info', text: `${fs.length === 1 ? 'frame ' + fs[0] + ' has' : 'frames ' + fs.join(', ') + ' have'} boxes ${own.attack_box ? '2-3' : '1-3'}: kept for later (the game uses ${own.attack_box ? 'boxes 0 and 1' : 'box 0'} only)` });
  }
  if (own.attack_box && own.frames.length && !own.frames.some((_, i) => ofBoxes(i).length > 1)) out.push({ level: 'info', text: 'the attack box is on but no frame has a box 1 yet: add one to the frames it attacks with' });
  if (own.touch === false && !own.attack_box && !(own.shots || []).length && !(own.parts || []).some((p) => p.hurts !== false)) out.push({ level: 'warn', text: "its body doesn't hurt on touch and it has no attack box: it can't hurt anyone (turn the attack box on, or give it shots or a part that hurts)" });
  const mv = own.move || {};
  if (mv.box === 'auto' && own.anims && own.anims[0] && own.anims[0].keys.length) {
    const f0 = own.anims[0].keys[0][0];
    if (f0 < own.frames.length && !ofBoxes(f0).length) out.push({ frame: f0, level: 'warn', text: `the collision box comes from box 0 of animation 0's first frame (frame ${f0}), which has none: draw one, or set the collision box by hand` });
  }
  const unused = own.frames.map((_, i) => i).filter((i) => !used.has(i));
  if (unused.length && (own.anims || []).length) out.push({ frame: unused[0], level: 'info', text: `${unused.length === 1 ? 'frame ' + unused[0] + ' is' : 'frames ' + unused.join(', ') + ' are'} in no animation` });
  return out;
}
function ownMsgsHtml(msgs) {
  return msgs.map((m) => `<li class="${m.level}"${m.frame !== undefined ? ` data-frame="${m.frame}"` : ''}${m.anim !== undefined ? ` data-anim="${m.anim}"` : ''}>${esc(m.text)}</li>`).join('');
}
const ofFrameName = (f, i) => `${i}: ${esc(f.name || ('game ' + (f.game ?? '')))}`;

// ---------------------------------------------------------------- the Frames tab
function ofRender() {
  const e = ownCur(); if (!e) return;
  const own = e.own, n = own.frames.length, p = OWN.pack;
  OWN.frame = Math.max(0, Math.min(OWN.frame, n - 1));
  $('of-note').textContent = n ? '' : '(no frames yet: add pictures in the Art tab)';
  $('of-zoom').value = String(OWN.zoom);
  $('of-zoom-v').textContent = OWN.zoom + '×';
  $('of-list').innerHTML = own.frames.map((f, i) => {
    const pf = p && p.frames[i], nobody = !ofBoxes(i).length;
    return `<button type="button" class="of-th${i === OWN.frame ? ' on' : ''}" data-i="${i}" title="${nobody ? 'No box 0 (body) yet' : 'Frame ' + i}">` +
      (pf ? `<img src="${esc(pf.original)}" alt="">` : '<span class="of-noimg"></span>') +
      `<span class="nm">${ofFrameName(f, i)}</span>${nobody ? '<span class="of-dot" title="No box 0 (body)"></span>' : ''}</button>`;
  }).join('');
  const boxes = n ? ofBoxes(OWN.frame) : [];
  if (typeof OWN.sel === 'number' && OWN.sel >= boxes.length) OWN.sel = boxes.length ? boxes.length - 1 : 'pivot';
  $('of-items').innerHTML = !n ? '' : `<span class="em-tabs"><button type="button" data-sel="pivot" class="${OWN.sel === 'pivot' ? 'on' : ''}">Pivot</button>` +
    boxes.map((b, k) => `<button type="button" data-sel="${k}" class="${OWN.sel === k ? 'on' : ''} ${ofKind(k, own)}">Box ${k} (${ofRole(k, own)})</button>`).join('') + '</span>';
  $('of-attack').checked = !!own.attack_box;
  $('of-touch').checked = own.touch !== false;
  ofCoords();
  $('of-addbox').disabled = !n || boxes.length >= 4;
  $('of-delbox').disabled = typeof OWN.sel !== 'number';
  $('of-copy').disabled = $('of-copy-n').disabled = !n || OWN.frame >= n - 1;
  $('of-copy-n').max = String(Math.max(1, n - 1 - OWN.frame));
  const msgs = ownFrameMsgs(e);
  $('of-msgs').innerHTML = msgs.length ? '<ul>' + ownMsgsHtml(msgs) + '</ul>' : (n ? '<span class="ok small">Every frame has its body box.</span>' : '');
  if (!OWN.drag) OWN.fb = null;
  ofDraw();
}
function ofCoords() {
  const e = ownCur(), n = e.own.frames.length; if (!n) { $('of-coords').innerHTML = ''; return; }
  const num = (k, v) => `<input type="number" data-k="${k}" value="${v}" min="-4096" max="4096" step="1">`;
  if (OWN.sel === 'pivot') {
    const [x, y] = ofPivot(OWN.frame);
    $('of-coords').innerHTML = `Pivot x ${num(0, x)} y ${num(1, y)} <span class="muted">(where the game stands it: its feet)</span>`;
  } else {
    const b = ofBoxes(OWN.frame)[OWN.sel]; if (!b) { $('of-coords').innerHTML = ''; return; }
    $('of-coords').innerHTML = `Box ${OWN.sel}: left ${num(0, b[0])} top ${num(1, b[1])} right ${num(2, b[2])} bottom ${num(3, b[3])} <span class="muted">(${b[2] - b[0]}×${b[3] - b[1]})</span>`;
  }
}
$('of-coords').addEventListener('change', (ev) => {
  const inp = ev.target.closest('input[data-k]'); if (!inp) return;
  const v = Math.round(+inp.value); if (!Number.isFinite(v)) { ofCoords(); return; }
  const k = +inp.dataset.k, i = OWN.frame;
  edit((x) => {
    const fr = ofOwn(x.own.frames[i], i);
    if (OWN.sel === 'pivot') fr.pivot[k] = ofClamp(v);
    else {
      const b = fr.boxes[OWN.sel]; b[k] = ofClamp(v);
      if (b[2] < b[0]) [b[0], b[2]] = [b[2], b[0]];
      if (b[3] < b[1]) [b[1], b[3]] = [b[3], b[1]];
    }
  });
  ofRender();
});
// The view: the picture's area, its pivot and boxes, with room around them (kept still while dragging).
function ofBounds(i) {
  const p = OWN.pack && OWN.pack.frames[i], [px, py] = ofPivot(i);
  let x0 = Math.min(0, px), y0 = Math.min(0, py), x1 = Math.max(p && p.size ? p.size[0] : 32, px), y1 = Math.max(p && p.size ? p.size[1] : 32, py);
  for (const b of ofBoxes(i)) { x0 = Math.min(x0, b[0]); y0 = Math.min(y0, b[1]); x1 = Math.max(x1, b[2]); y1 = Math.max(y1, b[3]); }
  return [x0 - 12, y0 - 12, x1 + 12, y1 + 12];
}
function ofDraw() {
  const e = ownCur(); if (!e || OWN.tab !== 'frames') return;
  const cv = $('of-cv'), ctx = cv.getContext('2d'), i = OWN.frame, n = e.own.frames.length;
  if (!n) { cv.width = 200; cv.height = 80; ctx.clearRect(0, 0, cv.width, cv.height); return; }
  const fb = OWN.fb || (OWN.fb = ofBounds(i)), z = OWN.zoom, p = OWN.pack;
  const W = (fb[2] - fb[0]) * z, H = (fb[3] - fb[1]) * z;
  const pf = p && p.frames[i], prev = $('of-onion').checked && i > 0 && p && p.frames[i - 1];
  const cur = pf ? ownImSync(pf.original, () => ofDraw()) : null, pre = prev ? ownImSync(prev.original, () => ofDraw()) : null;
  if (cv.width !== W || cv.height !== H) { cv.width = W; cv.height = H; }
  ctx.imageSmoothingEnabled = false;
  ctx.clearRect(0, 0, W, H);
  const sx = (x) => (x - fb[0]) * z, sy = (y) => (y - fb[1]) * z;
  const [px, py] = ofPivot(i);
  if (pre) {   // (the previous frame on the same pivot, faint)
    const [qx, qy] = ofPivot(i - 1);
    ctx.globalAlpha = 0.3;
    ctx.drawImage(pre, sx(prev.src_at[0] - qx + px), sy(prev.src_at[1] - qy + py), pre.naturalWidth * z, pre.naturalHeight * z);
    ctx.globalAlpha = 1;
  }
  if (pf && pf.size) { ctx.strokeStyle = 'rgba(160,160,160,.5)'; ctx.setLineDash([3, 3]); ctx.strokeRect(sx(0) + 0.5, sy(0) + 0.5, pf.size[0] * z - 1, pf.size[1] * z - 1); ctx.setLineDash([]); }
  if (cur) ctx.drawImage(cur, sx(pf.src_at[0]), sy(pf.src_at[1]), cur.naturalWidth * z, cur.naturalHeight * z);
  const own = ownCur().own;
  ofBoxes(i).forEach((b, k) => {
    const kind = ofKind(k, own), on = OWN.sel === k, c = kind === 'body' ? '#e5566d' : kind === 'attack' ? '#ff9f1a' : '#4aa3ff';
    ctx.fillStyle = kind === 'body' ? 'rgba(229,86,109,.16)' : kind === 'attack' ? 'rgba(255,159,26,.18)' : 'rgba(74,163,255,.12)';
    ctx.fillRect(sx(b[0]), sy(b[1]), (b[2] - b[0]) * z, (b[3] - b[1]) * z);
    ctx.strokeStyle = c; ctx.lineWidth = on ? 2 : 1; ctx.setLineDash(kind === 'later' ? [4, 3] : []);
    ctx.strokeRect(sx(b[0]) + 0.5, sy(b[1]) + 0.5, Math.max(0, (b[2] - b[0]) * z - 1), Math.max(0, (b[3] - b[1]) * z - 1));
    ctx.setLineDash([]); ctx.lineWidth = 1;
    ctx.fillStyle = c; ctx.font = '10px sans-serif'; ctx.fillText(String(k), sx(b[0]) + 2, sy(b[1]) + 10);
    if (on) for (const [hx, hy] of [[b[0], b[1]], [b[2], b[1]], [b[0], b[3]], [b[2], b[3]]]) ctx.fillRect(sx(hx) - 3, sy(hy) - 3, 6, 6);
  });
  const cx = sx(px), cy = sy(py), r = Math.max(6, z * 3);
  ctx.strokeStyle = OWN.sel === 'pivot' ? '#ffd23f' : '#e5566d'; ctx.lineWidth = OWN.sel === 'pivot' ? 2 : 1;
  ctx.beginPath(); ctx.moveTo(cx - r, cy); ctx.lineTo(cx + r, cy); ctx.moveTo(cx, cy - r); ctx.lineTo(cx, cy + r); ctx.stroke();
  ctx.lineWidth = 1;
}
// Canvas pixels of a picture point in the current view (tests drag with these).
function ofToCanvas(x, y) { const fb = OWN.fb || ofBounds(OWN.frame), z = OWN.zoom; return [(x - fb[0]) * z, (y - fb[1]) * z]; }
// What a press on the canvas grabs: the pivot, a corner of the picked box (resize), or a box (move; the picked one
// first, else the smallest under the pointer).
function ofHit(mx, my) {
  const i = OWN.frame, fb = OWN.fb || ofBounds(i), z = OWN.zoom;
  const sx = (x) => (x - fb[0]) * z, sy = (y) => (y - fb[1]) * z;
  const [px, py] = ofPivot(i), boxes = ofBoxes(i);
  if (Math.abs(mx - sx(px)) <= 6 && Math.abs(my - sy(py)) <= 6) return { what: 'pivot' };
  if (typeof OWN.sel === 'number' && boxes[OWN.sel]) {
    const b = boxes[OWN.sel];
    for (const [cx, cy] of [[0, 1], [2, 1], [0, 3], [2, 3]]) if (Math.abs(mx - sx(b[cx])) <= 6 && Math.abs(my - sy(b[cy])) <= 6) return { what: OWN.sel, corner: [cx, cy] };
  }
  const x = fb[0] + mx / z, y = fb[1] + my / z;
  const inside = boxes.map((b, k) => [b, k]).filter(([b]) => x >= b[0] && x <= b[2] && y >= b[1] && y <= b[3]);
  if (!inside.length) return null;
  const sel = inside.find(([, k]) => k === OWN.sel);
  if (sel) return { what: sel[1] };
  const area = (b) => (b[2] - b[0]) * (b[3] - b[1]);
  inside.sort((a, b) => area(a[0]) - area(b[0]));
  return { what: inside[0][1] };
}
function ofMouse(ev) { const r = $('of-cv').getBoundingClientRect(), k = $('of-cv').width / (r.width || 1); return [(ev.clientX - r.left) * k, (ev.clientY - r.top) * k]; }
$('of-cv').addEventListener('pointerdown', (ev) => {
  const e = ownCur(); if (!e || !e.own.frames.length) return;
  $('of-cv').focus();
  const [mx, my] = ofMouse(ev), h = ofHit(mx, my); if (!h) return;
  const i = OWN.frame;
  OWN.sel = h.what;
  OWN.fb = OWN.fb || ofBounds(i);
  OWN.drag = { h, mx, my, pivot: ofPivot(i).slice(), boxes: ofBoxes(i).map((b) => b.slice()), moved: false };
  try { $('of-cv').setPointerCapture(ev.pointerId); } catch (err) { /* (a synthetic event has no pointer to capture) */ }
  ofRender();
  ev.preventDefault();
});
$('of-cv').addEventListener('pointermove', (ev) => {
  const d = OWN.drag; if (!d) return;
  const [mx, my] = ofMouse(ev), z = OWN.zoom;
  const dx = Math.round((mx - d.mx) / z), dy = Math.round((my - d.my) / z), i = OWN.frame;
  if (!dx && !dy && !d.moved) return;
  d.moved = true;
  const fr = ofOwn(ownCur().own.frames[i], i);
  if (d.h.what === 'pivot') fr.pivot = [ofClamp(d.pivot[0] + dx), ofClamp(d.pivot[1] + dy)];
  else {
    const b = d.boxes[d.h.what].slice();
    if (d.h.corner) {
      const [cx, cy] = d.h.corner;
      b[cx] = ofClamp(b[cx] + dx); b[cy] = ofClamp(b[cy] + dy);
      if (b[2] < b[0]) [b[0], b[2]] = [b[2], b[0]];
      if (b[3] < b[1]) [b[1], b[3]] = [b[3], b[1]];
    } else for (let k = 0; k < 4; k++) b[k] = ofClamp(b[k] + (k % 2 ? dy : dx));
    fr.boxes[d.h.what] = b;
  }
  setDirty(true);
  ofCoords(); ofDraw();
});
function ofDragEnd() { if (!OWN.drag) return; const moved = OWN.drag.moved; OWN.drag = null; OWN.fb = null; if (moved) ofRender(); }
$('of-cv').addEventListener('pointerup', ofDragEnd);
$('of-cv').addEventListener('pointercancel', ofDragEnd);
// Arrow keys move the picked item by 1 px (Shift: 8) while the Frames tab shows and no field has the keys.
function ofNudge(dx, dy) {
  const e = ownCur(); if (!e || !e.own.frames.length) return false;
  const i = OWN.frame;
  edit((x) => {
    const fr = ofOwn(x.own.frames[i], i);
    if (OWN.sel === 'pivot') fr.pivot = [ofClamp(fr.pivot[0] + dx), ofClamp(fr.pivot[1] + dy)];
    else if (fr.boxes[OWN.sel]) fr.boxes[OWN.sel] = fr.boxes[OWN.sel].map((v, k) => ofClamp(v + (k % 2 ? dy : dx)));
  });
  ofRender();
  return true;
}
document.addEventListener('keydown', (ev) => {
  if (OWN.tab !== 'frames' || !ownCur() || $('em-own').classList.contains('hidden') || document.querySelector('dialog[open]')) return;
  const t = ev.target;
  if (t && t !== $('of-cv') && (/^(SELECT|TEXTAREA)$/.test(t.tagName) || (t.tagName === 'INPUT' && !/^(checkbox|range|button)$/.test(t.type)))) return;
  const step = ev.shiftKey ? 8 : 1;
  const d = { ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step] }[ev.key];
  if (d && ofNudge(d[0], d[1])) ev.preventDefault();
});
$('of-list').addEventListener('click', (ev) => {
  const b = ev.target.closest('button[data-i]'); if (!b) return;
  OWN.frame = +b.dataset.i; ofRender();
});
$('of-items').addEventListener('click', (ev) => {
  const b = ev.target.closest('button[data-sel]'); if (!b) return;
  OWN.sel = b.dataset.sel === 'pivot' ? 'pivot' : +b.dataset.sel; ofRender();
});
$('of-zoom').addEventListener('input', () => { OWN.zoom = Math.max(1, Math.min(8, Math.round(+$('of-zoom').value) || 4)); ofRender(); });
$('of-onion').addEventListener('change', () => ofDraw());
// A new box: box 0 around the picture's opaque area, the others smaller, on the pivot.
async function ofAddBox() {
  const e = ownCur(), i = OWN.frame; if (!e || !e.own.frames.length || ofBoxes(i).length >= 4) return;
  const p = OWN.pack && OWN.pack.frames[i];
  let b = null;
  if (!ofBoxes(i).length && p) {
    try { const im = await loadImg(p.original); b = [p.src_at[0], p.src_at[1], p.src_at[0] + im.naturalWidth, p.src_at[1] + im.naturalHeight]; } catch (err) { b = null; }
  }
  if (ownCur() !== e || OWN.frame !== i || ofBoxes(i).length >= 4) return;
  edit((x) => {
    const fr = ofOwn(x.own.frames[i], i), [px, py] = fr.pivot;
    fr.boxes.push(fr.boxes.length ? [px - 8, py - 16, px + 8, py] : b || [px - 8, py - 24, px + 8, py]);
    OWN.sel = fr.boxes.length - 1;
  });
  ofRender();
}
$('of-addbox').onclick = ofAddBox;
// M5: the attack box and touch damage (written only when not the default: ownedit.validate)
$('of-attack').onchange = () => {
  const on = $('of-attack').checked;
  edit((x) => { if (on) x.own.attack_box = true; else delete x.own.attack_box; });
  ofRender();
};
$('of-touch').onchange = () => {
  const on = $('of-touch').checked;
  edit((x) => { if (on) delete x.own.touch; else x.own.touch = false; });
  ofRender();
};
$('of-delbox').onclick = () => {
  const e = ownCur(), i = OWN.frame; if (!e || typeof OWN.sel !== 'number') return;
  const k = OWN.sel;
  if (k === 0 && ofBoxes(i).length > 1 && !confirm('Remove box 0 (the body)? Box 1 becomes box 0, the body.')) return;
  edit((x) => { ofOwn(x.own.frames[i], i).boxes.splice(k, 1); });
  OWN.sel = ofBoxes(i).length ? Math.min(k, ofBoxes(i).length - 1) : 'pivot';
  ofRender();
};
// This frame's boxes to the next n frames (their own boxes are replaced). -> how many frames got them.
function ofCopyNext(n) {
  const e = ownCur(), i = OWN.frame; if (!e) return 0;
  const last = Math.min(e.own.frames.length - 1, i + n), src = ofBoxes(i).map((b) => b.slice());
  if (last <= i) return 0;
  edit((x) => { for (let j = i + 1; j <= last; j++) { ofOwn(x.own.frames[j], j); x.own.frames[j].boxes = src.map((b) => b.slice()); } });
  status(`Copied ${ownPlural(src.length, 'box')} to frame${last > i + 1 ? `s ${i + 1}-${last}` : ' ' + last}`);
  ofRender();
  return last - i;
}
$('of-copy').onclick = () => ofCopyNext(Math.max(1, Math.round(+$('of-copy-n').value) || 1));
$('of-msgs').addEventListener('click', (ev) => {
  const li = ev.target.closest('li[data-frame]'); if (!li) return;
  OWN.frame = +li.dataset.frame; ofRender();
});

// ---------------------------------------------------------------- the Animations tab
// Where an animation is `ms` into it at game speed (60 ticks a second): its key, frame and tick, and whether a
// non-looping one has ended (it then holds its last frame and the AI's anim_done is true). animFrameAt: spriteanim.js.
function ownAnimState(a, ms) {
  const lens = a.keys.map((k) => k[1]), total = lens.reduce((x, y) => x + y, 0);
  const tick = Math.floor(Math.max(0, ms) * 60 / 1000 + 1e-9);
  if (!lens.length) return { key: -1, frame: -1, tick, total, done: false };
  const key = animFrameAt(lens, tick, a.loop);
  return { key, frame: a.keys[key][0], tick: a.loop ? tick % (total || 1) : Math.min(tick, total), total, done: !a.loop && tick >= total };
}
// Which animation numbers the AI plays (`anim N` / `attack N` with a number), from its HoD Script (the server writes
// the script of rules or a state machine).
function ownAiAnims(script) {
  const out = [];
  String(script || '').split('\n').forEach((line, i) => {
    const m = /^\s*(anim|attack)\s+(\d+)\s*(#.*)?$/.exec(line);
    if (m) out.push({ n: +m[2], line: i + 1, what: m[1] });
  });
  return out;
}
async function oaAiScript(e) {
  const ai = e.ai;
  if (!ai || !ai.mode || ai.mode === 'original') return '';
  if (ai.level === 'lua') return '';   // (its script names animations, and its own check says when one is missing)
  if (ai.level === 'script') return ai.script || '';
  const key = JSON.stringify(ai);
  if (OWN.ai.key === key) return OWN.ai.script;
  const tok = ++OWN.ai.tok;
  try {
    const r = await post('/api/enemylib/ai', { ai, seconds: 1, base: '' });
    if (tok === OWN.ai.tok) { OWN.ai.key = key; OWN.ai.script = r.script || ''; }
  } catch (err) { if (tok === OWN.ai.tok) { OWN.ai.key = key; OWN.ai.script = ''; } }
  return OWN.ai.script;
}
function ownAnimMsgs(e, script) {
  const own = e.own, anims = own.anims || [], out = [], n = anims.length;
  if (!n) out.push({ level: 'warn', text: 'it needs at least one animation: animation 0 is what it plays first' });
  anims.forEach((a, i) => { if (!a.keys.length) out.push({ anim: i, level: 'warn', text: `animation ${i} (${a.name}): no keys yet` }); });
  if (n && !anims[0].loop) out.push({ anim: 0, level: 'info', text: 'animation 0 plays once: standing still, it stops on its last frame' });
  const seen = new Set();
  for (const u of ownAiAnims(script)) {
    if (u.n < n || seen.has(u.n)) continue;
    seen.add(u.n);
    out.push({ level: 'warn', text: `the AI plays animation ${u.n} ("${u.what} ${u.n}", line ${u.line} of its script), which doesn't exist: ${n ? `there ${n === 1 ? 'is 1' : 'are ' + n} (0-${n - 1})` : 'there are none'}` });
  }
  const pt = own.move && own.move.think === 'patrol' && own.move.patrol;
  if (pt) for (const k of ['idle', 'walk']) if ((pt[k] || 0) >= n) out.push({ level: 'warn', text: `the patrol's ${k} animation is ${pt[k] || 0}, which doesn't exist` });
  return out;
}
// A patrol's idle / walk numbers follow when animations are deleted or moved (map: old -> new, -1 gone -> 0).
function oaRemap(own, map) {
  // (M5) its shots follow their animations; one whose animation is deleted falls back to animation 0
  for (const sh of Array.isArray(own.shots) ? own.shots : []) if (typeof sh.anim === 'number') sh.anim = sh.anim < map.length ? Math.max(0, map[sh.anim]) : 0;
  if (own.object && own.object.break != null) {   // (a thing's breaking pictures; its first animation is how it stands)
    const to = own.object.break < map.length ? map[own.object.break] : -1;
    own.object = Object.assign({}, own.object, { break: to > 0 ? to : null });
  }
  if (own.death_anim != null) {   // (what it shows when it dies: never its first animation)
    const to = own.death_anim < map.length ? map[own.death_anim] : -1;
    if (to > 0) own.death_anim = to; else delete own.death_anim;
  }
  const pt = own.move && own.move.patrol; if (!pt) return;
  for (const k of ['idle', 'walk']) if (typeof pt[k] === 'number' && pt[k] < map.length) pt[k] = Math.max(0, map[pt[k]]);
}
function oaRender() {
  const e = ownCur(); if (!e) return;
  const own = e.own; own.anims = own.anims || [];
  const anims = own.anims, nf = own.frames.length;
  OWN.anim = Math.max(0, Math.min(OWN.anim, anims.length - 1));
  $('oa-list').innerHTML = anims.map((a, i) => `<li data-anim="${i}" class="${i === OWN.anim ? 'on' : ''}"><b>${i}</b> ${esc(a.name)} ` +
    `<span class="muted">${ownPlural(a.keys.length, 'key')}, ${a.loop ? 'loops' : 'once'}${i === 0 ? ', plays first' : own.death_anim === i ? ', its death' : ''}</span></li>`).join('') ||
    '<li class="muted">No animations yet.</li>';
  const a = anims[OWN.anim];
  for (const id of ['oa-name', 'oa-loop', 'oa-addkey', 'oa-del', 'oa-up', 'oa-down', 'oa-play', 'oa-restart']) $(id).disabled = !a;
  $('oa-add').disabled = anims.length >= 64;
  if (a) {
    $('oa-up').disabled = OWN.anim === 0; $('oa-down').disabled = OWN.anim >= anims.length - 1;
    $('oa-addkey').disabled = !nf || a.keys.length >= 255;
    if (document.activeElement !== $('oa-name')) $('oa-name').value = a.name;
    $('oa-loop').checked = !!a.loop;
    const total = a.keys.reduce((x, k) => x + k[1], 0);
    $('oa-total').textContent = `${total}/60 s = ${(total / 60).toFixed(2)} s${a.loop ? ', then again' : ', then it holds its last frame'}`;
    const opts = own.frames.map((f, i) => `<option value="${i}">${ofFrameName(f, i)}</option>`).join('');
    $('oa-keys').innerHTML = a.keys.map((k, j) => `<tr data-k="${j}"><td>${j}</td><td><select data-f="${j}">${opts}</select></td>` +
      `<td><input type="number" data-d="${j}" min="1" max="65535" step="1" value="${k[1]}"> <span class="muted">${Math.round(k[1] * 1000 / 60)} ms</span></td>` +
      `<td><button type="button" class="ghost small" data-ku="${j}" title="Earlier"${j ? '' : ' disabled'}>▲</button><button type="button" class="ghost small" data-kd="${j}" title="Later"${j < a.keys.length - 1 ? '' : ' disabled'}>▼</button>` +
      `<button type="button" class="ghost small" data-kx="${j}" title="Remove this key">×</button></td></tr>`).join('') ||
      `<tr><td colspan="4" class="muted">${nf ? 'No keys yet: Add key.' : 'No frames yet: add pictures in the Art tab.'}</td></tr>`;
    a.keys.forEach((k, j) => { const s = $('oa-keys').querySelector(`select[data-f="${j}"]`); if (s) s.value = String(k[0]); });
  } else { $('oa-name').value = ''; $('oa-total').textContent = ''; $('oa-keys').innerHTML = ''; }
  $('oa-play').textContent = OWN.playing ? 'Pause' : 'Play';
  oaMsgs(e);
}
async function oaMsgs(e) {
  const draw = (script) => {
    const msgs = ownAnimMsgs(e, script);
    $('oa-msgs').innerHTML = msgs.length ? '<ul>' + ownMsgsHtml(msgs) + '</ul>' : '';
  };
  const ai = e.ai;
  if (!ai || !ai.mode || ai.mode === 'original') { draw(''); return; }   // (drawn at once when nothing is asked)
  if (ai.level === 'lua') { draw(''); return; }
  if (ai.level === 'script') { draw(ai.script || ''); return; }
  if (OWN.ai.key === JSON.stringify(ai)) { draw(OWN.ai.script); return; }
  draw('');
  const s = await oaAiScript(e);
  if (ownCur() === e && OWN.tab === 'anims') draw(s);
}
function oaEdit(fn, restart) { const i = OWN.anim; edit((x) => fn(x.own.anims[i], x.own)); if (restart) oaRestart(); oaRender(); }
function oaRestart() { OWN.t0 = performance.now(); OWN.pausedAt = 0; }
// The preview: the packed frames (what the game draws) on the pivot, at 60 ticks a second.
function oaTick(t) {
  if (OWN.tab !== 'anims' || !ownCur()) return;
  OWN.raf = requestAnimationFrame(oaTick);
  oaDraw(t);
}
function oaDraw(t) {
  const e = ownCur(), cv = $('oa-cv'), ctx = cv.getContext('2d'), p = OWN.pack;
  const a = e && (e.own.anims || [])[OWN.anim];
  if (!a || !a.keys.length) { ctx.clearRect(0, 0, cv.width, cv.height); $('oa-at').textContent = ''; cv.dataset.frame = ''; return null; }
  const ms = OWN.playing ? (t ?? performance.now()) - OWN.t0 : OWN.pausedAt;
  const st = ownAnimState(a, ms);
  $('oa-at').textContent = `key ${st.key} · frame ${st.frame} · tick ${st.tick}/${st.total}` + (st.done ? ' · ended (anim_done)' : '');
  cv.dataset.frame = String(st.frame); cv.dataset.key = String(st.key); cv.dataset.done = st.done ? '1' : '';
  const pfs = a.keys.map((k) => p && p.frames[k[0]]).filter(Boolean);
  if (!pfs.length) { ctx.clearRect(0, 0, cv.width, cv.height); return st; }
  let x0 = 0, y0 = 0, x1 = 1, y1 = 1;
  for (const f of pfs) {
    const im = ownImSync(f.packed), w = im ? im.naturalWidth : 1, h = im ? im.naturalHeight : 1;
    x0 = Math.min(x0, f.packed_at[0]); y0 = Math.min(y0, f.packed_at[1]); x1 = Math.max(x1, f.packed_at[0] + w); y1 = Math.max(y1, f.packed_at[1] + h);
  }
  const w = x1 - x0, h = y1 - y0, k = Math.max(1, Math.min(4, Math.floor(Math.min(300 / w, 220 / h))));
  if (cv.width !== w * k + 20 || cv.height !== h * k + 20) { cv.width = w * k + 20; cv.height = h * k + 20; }
  ctx.imageSmoothingEnabled = false;
  ctx.clearRect(0, 0, cv.width, cv.height);
  const f = p.frames[st.frame], im = f && ownImSync(f.packed);
  if (im) ctx.drawImage(im, 10 + (f.packed_at[0] - x0) * k, 10 + (f.packed_at[1] - y0) * k, im.naturalWidth * k, im.naturalHeight * k);
  if ($('oa-box').checked) {
    const [px, py] = ofPivot(st.frame), b = ofBoxes(st.frame)[0];
    if (b) { ctx.strokeStyle = '#e5566d'; ctx.strokeRect(10 + (b[0] - px - x0) * k + 0.5, 10 + (b[1] - py - y0) * k + 0.5, (b[2] - b[0]) * k - 1, (b[3] - b[1]) * k - 1); }
  }
  ctx.strokeStyle = '#e5566d';
  const cx = 10 - x0 * k, cy = 10 - y0 * k;
  ctx.beginPath(); ctx.moveTo(cx - 4, cy + 0.5); ctx.lineTo(cx + 5, cy + 0.5); ctx.moveTo(cx + 0.5, cy - 4); ctx.lineTo(cx + 0.5, cy + 5); ctx.stroke();
  return st;
}
$('oa-list').addEventListener('click', (ev) => {
  const li = ev.target.closest('li[data-anim]'); if (!li) return;
  OWN.anim = +li.dataset.anim; oaRestart(); oaRender();
});
$('oa-add').onclick = () => {
  const e = ownCur(); if (!e) return;
  edit((x) => {
    const an = x.own.anims = x.own.anims || [], nf = x.own.frames.length;
    an.push({ name: 'anim' + an.length, keys: nf ? [[Math.min(OWN.frame, nf - 1), 8]] : [], loop: true });
    OWN.anim = an.length - 1;
  });
  oaRestart(); oaRender();
  status(`Animation ${OWN.anim} added: an AI plays it with "anim ${OWN.anim}"`);
};
$('oa-del').onclick = () => {
  const e = ownCur(), i = OWN.anim, a = e && e.own.anims[i]; if (!a) return;
  const n = e.own.anims.length;
  if (!confirm(`Delete animation ${i} (${a.name})?` + (i < n - 1 ? ` Animations ${i + 1}-${n - 1} move down by one: the AI's anim numbers are not changed (its shots and patrol follow).` : '') + (osShots(ownCur().own).some((s) => s.anim === i) ? ' A projectile drawn with it moves to animation 0.' : '') + (abParts(e.own).some((p) => abPartHas(p, i)) ? ' One of its parts is drawn with it.' : '') + (e.own.death_anim === i ? ' It is what the enemy shows when it dies: without it the enemy is gone at once.' : ''))) return;
  edit((x) => { x.own.anims.splice(i, 1); oaRemap(x.own, Array.from({ length: n }, (_, k) => (k < i ? k : k === i ? -1 : k - 1))); });
  OWN.anim = Math.max(0, Math.min(i, n - 2)); oaRestart(); oaRender();
};
function oaMove(d) {
  const e = ownCur(), i = OWN.anim, j = i + d; if (!e || j < 0 || j >= e.own.anims.length) return;
  const n = e.own.anims.length, k = e.own.death_anim;
  if (k != null && (i === k && !j || j === k && !i)) { status(`Not moved: animation ${k} is what the enemy shows when it dies, and the first one is how it stands`, true); return; }
  const no = abNoMove(e.own, i, j); if (no) { status(`Not moved: ${no}`, true); return; }
  edit((x) => { const an = x.own.anims; [an[i], an[j]] = [an[j], an[i]]; oaRemap(x.own, Array.from({ length: n }, (_, k) => (k === i ? j : k === j ? i : k))); });
  OWN.anim = j; oaRender();
  status(`Animation ${i} is now ${j}: the AI's anim numbers are not changed`);
}
$('oa-up').onclick = () => oaMove(-1);
$('oa-down').onclick = () => oaMove(1);
$('oa-name').addEventListener('input', () => {
  const v = $('oa-name').value.replace(/[^\x20-\x7e]/g, '').slice(0, 15);
  oaEdit((a) => { a.name = v; });
});
$('oa-loop').addEventListener('change', () => { const v = $('oa-loop').checked; oaEdit((a) => { a.loop = v; }, true); });
$('oa-addkey').onclick = () => {
  const nf = ownCur().own.frames.length; if (!nf) return;
  oaEdit((a) => { const last = a.keys[a.keys.length - 1]; a.keys.push(last ? [(last[0] + 1) % nf, last[1]] : [Math.min(OWN.frame, nf - 1), 8]); }, true);
};
$('oa-keys').addEventListener('change', (ev) => {
  const t = ev.target;
  if (t.dataset.f !== undefined) { const j = +t.dataset.f, v = +t.value; oaEdit((a) => { a.keys[j][0] = v; }); }
  else if (t.dataset.d !== undefined) {
    const j = +t.dataset.d, v = Math.round(+t.value);
    if (!Number.isFinite(v) || v < 1 || v > 65535) { status('A key shows for 1 to 65535 sixtieths of a second', true); oaRender(); return; }
    oaEdit((a) => { a.keys[j][1] = v; }, true);
  }
});
$('oa-keys').addEventListener('click', (ev) => {
  const b = ev.target.closest('button'); if (!b) return;
  if (b.dataset.kx !== undefined) { const j = +b.dataset.kx; oaEdit((a) => { a.keys.splice(j, 1); }, true); }
  else if (b.dataset.ku !== undefined) { const j = +b.dataset.ku; oaEdit((a) => { [a.keys[j - 1], a.keys[j]] = [a.keys[j], a.keys[j - 1]]; }, true); }
  else if (b.dataset.kd !== undefined) { const j = +b.dataset.kd; oaEdit((a) => { [a.keys[j + 1], a.keys[j]] = [a.keys[j], a.keys[j + 1]]; }, true); }
});
$('oa-play').onclick = () => {
  if (OWN.playing) { OWN.pausedAt = performance.now() - OWN.t0; OWN.playing = false; }
  else { OWN.t0 = performance.now() - OWN.pausedAt; OWN.playing = true; }
  $('oa-play').textContent = OWN.playing ? 'Pause' : 'Play';
};
$('oa-restart').onclick = () => { oaRestart(); if (!OWN.playing) oaDraw(); };
$('oa-box').addEventListener('change', () => { if (!OWN.playing) oaDraw(); });
$('oa-msgs').addEventListener('click', (ev) => {
  const li = ev.target.closest('li[data-anim]'); if (!li) return;
  OWN.anim = +li.dataset.anim; oaRestart(); oaRender();
});

// ---------------------------------------------------------------- the Behaviour tab
// own.move = {think: idle | patrol | ai, gravity, box: null | "auto" | [l, t, r, b], half, patrol} (ownedit.validate: a
// patrol or an AI needs gravity on and a collision box; gravity needs a box). "My AI" is the enemy's `ai`, compiled by
// aicomp ("only my AI", no projectiles yet), edited in the page's AI editor, which moves into this tab for it.
const OB_PATROL = { speed: 40, ledges: 'turn', pause_chance: 3, pauses: [0.5, 0.8, 1.1, 1.4], idle: 0, walk: 1, cooldown: 0.2 };   // (walker.Patrol's defaults)
// The animation a new patrol walks with: the first after animation 0 that isn't its death (the save refuses that one), else 0
const obWalkOf = (own) => Math.max(0, (own.anims || []).findIndex((a, i) => i > 0 && i !== own.death_anim));
const OB_WALKER_HALF = 10;   // (walker.WALKER_HALF_MAX: a wider walker can take the top of a 45° slope for a ledge)
const OB_AI_HOME = { parent: $('ai-sec').parentNode, next: $('ai-sec').nextElementSibling };
const OB_NOTE = {
  idle: 'It stays where it is placed and plays animation 0 (round and round, or once and then holds its last frame). Players hit its box 0 and are hurt by touching it.',
  patrol: 'The built-in walker: it walks at its speed, turns back at walls (and at ledges, or walks off them), and pauses now and then, playing its standing and walking animations. ' +
    'Draw its frames facing left: the game mirrors them when it walks right. Players hit its box 0 and are hurt by touching it.',
  ai: 'Your AI runs it: rules, a state machine, a timeline or a script in Lua, always with "Only my AI" (there is no base AI to run beside). ' +
    'It stands on floors with gravity; A script plays its animations by their names. Draw its frames facing left. Players hit its box 0 and are hurt by touching it.',
};
// The AI editor's place: here for an enemy made from scratch, in the form for the others (enemies_ai.js shows or hides it).
function obPlaceAi(own) {
  const sec = $('ai-sec'), host = own ? $('ob-ai-host') : OB_AI_HOME.parent;
  if (sec.parentNode === host) return;
  if (own) host.appendChild(sec); else host.insertBefore(sec, OB_AI_HOME.next);
}
const obMoveOf = (own) => own.move || { think: 'idle', gravity: false, box: null };
// "From box 0": box 0 of animation 0's first frame from the pivot, as walker.box_from_hitbox makes the collision box
// (symmetric, half width = the author's or box 0's, at most 25; top and bottom 1 px lower). null without that box.
function obAutoBox(own) {
  const a = (own.anims || [])[0], f = a && a.keys.length ? a.keys[0][0] : -1;
  if (f < 0 || f >= own.frames.length) return null;
  const b = ofBoxes(f)[0]; if (!b) return null;
  const [px, py] = ofPivot(f), x0 = b[0] - px, y0 = b[1] - py, x1 = b[2] - px, y1 = b[3] - py, mv = obMoveOf(own);
  const hw = Math.min(mv.half == null ? Math.max(-x0, x1, 1) : mv.half, 25);
  return [-hw, y0 + 1, hw, y1 + 1];
}
const obClampBox = (b) => b.map((v) => Math.max(-255, Math.min(255, Math.round(v))));
// ---------------------------------------------------------------- the Shots tab (M5: its own projectiles)
const OS_MAX = 64, OS_NAME = /^[a-z0-9][a-z0-9 ]{0,14}$/;
function osShots(own) { return Array.isArray(own.shots) ? own.shots : []; }
function osRender() {
  const e = ownCur(); if (!e) return;
  const own = e.own, shots = osShots(own), anims = own.anims || [];
  $('os-note').textContent = shots.length ? `(${shots.length} of ${OS_MAX})` : '(none yet)';
  $('os-add').disabled = shots.length >= OS_MAX || !anims.length;
  $('os-add').title = anims.length ? 'A new projectile, drawn with animation 0' : 'Make an animation first (the Animations tab)';
  const opt = (v, cur, label) => `<option value="${esc(String(v))}"${String(v) === String(cur) ? ' selected' : ''}>${esc(label)}</option>`;
  const num = (i, k, v, a) => `<input type="number" data-i="${i}" data-k="${k}" value="${esc(String(v))}" ${a}>`;
  // (only for a game that knows them; also where an enemy has them already, so they can be seen and taken out)
  const falls = S.lib.shot_fall || shots.some((s) => s.gravity || (s.power ?? 1) !== 1);
  $('os-list').innerHTML = !shots.length ? '' : '<tr><th>Name</th><th>Animation</th><th title="Where it starts: px ahead of where the enemy faces, and down">Start (ahead, down)</th>' +
    '<th title="Seconds until it ends by itself">Lasts (s)</th>' + (falls ? '<th title="How much faster it falls each second, in px a second: 0 flies straight, 400 is a thrown bone. Needs an OpenHoD that knows it">Falls</th><th title="Its attack, times the enemy\'s own: 1 the same, 0.5 half. Needs an OpenHoD that knows it">Strength</th>' : '') + '<th title="At a wall">Walls</th><th title="When it hits a player">On a hit</th><th title="Played when it is fired: one of the enemy\'s own sounds or a game sound by number">Sound</th><th></th></tr>' +
    shots.map((s, i) => `<tr><td><input type="text" data-i="${i}" data-k="name" value="${esc(s.name || '')}" size="14" maxlength="15"></td>` +
      `<td><select data-i="${i}" data-k="anim">${anims.map((a, k) => opt(k, s.anim ?? 0, `${k}: ${a.name || 'anim' + k}`)).join('')}</select></td>` +
      `<td>${num(i, 'at0', (s.at || [0, 0])[0], 'min="-256" max="256" step="1" style="width:4.5em"')} ${num(i, 'at1', (s.at || [0, 0])[1], 'min="-256" max="256" step="1" style="width:4.5em"')}</td>` +
      `<td>${num(i, 'life', s.life ?? 3, 'min="0.1" max="30" step="0.1" style="width:4.5em"')}</td>` +
      (falls ? `<td>${num(i, 'gravity', s.gravity ?? 0, 'min="-36000" max="36000" step="any" style="width:5em"')}</td>` +
        `<td>${num(i, 'power', s.power ?? 1, 'min="0" max="1000" step="any" style="width:4.5em"')}</td>` : '') +
      `<td><select data-i="${i}" data-k="walls">${opt('end', s.walls || 'end', 'ends')}${opt('pass', s.walls || 'end', 'flies through')}</select></td>` +
      `<td><select data-i="${i}" data-k="hit">${opt('end', s.hit || 'end', 'ends')}${opt('pass', s.hit || 'end', 'flies on')}</select></td>` +
      `<td class="osnd">${osndPick(`data-i="${i}" data-k="sound"`, s.sound)}</td>` +
      `<td><button type="button" class="ghost tiny" data-del="${i}" title="Remove">×</button></td></tr>`).join('');
  const msgs = [];
  shots.forEach((s, i) => {
    if (!OS_NAME.test(s.name || '')) msgs.push({ level: 'warn', text: `projectile ${i}: its name is 1-15 lower-case letters, digits or spaces` });
    else if (shots.findIndex((x) => x.name === s.name) !== i) msgs.push({ level: 'warn', text: `two projectiles are called "${s.name}"` });
    if (!(Number.isInteger(s.anim ?? 0) && (s.anim ?? 0) < anims.length)) msgs.push({ level: 'warn', text: `projectile "${s.name}": its animation ${s.anim} doesn't exist: pick another` });
    const a = anims[s.anim ?? 0];
    if (a && !a.keys.some((k) => ofBoxes(k[0]).length)) msgs.push({ level: 'warn', anim: s.anim ?? 0, text: `projectile "${s.name}": no frame of its animation has a box 0, so it hurts no one` });
    const sm = osndMsg(s.sound, e.sounds); if (sm) msgs.push({ level: 'warn', text: `projectile "${s.name}": ${sm}` });
  });
  if (shots.length && (own.move || {}).think !== 'ai') msgs.push({ level: 'info', text: 'only an AI fires them: pick "My AI" in the Behaviour tab and use shoot there' });
  $('os-msgs').innerHTML = msgs.length ? '<ul>' + ownMsgsHtml(msgs) + '</ul>' : '';
}
$('os-add').onclick = () => {
  const e = ownCur(); if (!e) return;
  const taken = new Set(osShots(e.own).map((s) => s.name));
  let n = 1; while (taken.has('shot ' + n)) n++;
  edit((x) => { x.own.shots = osShots(x.own).concat([{ name: 'shot ' + n, anim: 0, at: [12, -16], life: 3, walls: 'end', hit: 'end' }]); });
  osRender();
};
$('os-list').addEventListener('change', (ev) => {
  const t = ev.target, i = +t.dataset.i, k = t.dataset.k; if (!k || Number.isNaN(i)) return;
  edit((x) => {
    const s = osShots(x.own)[i]; if (!s) return;
    if (k === 'sound') { const v = osndRead(t); if (v === null) delete s.sound; else s.sound = v; }
    else if (k === 'name') s.name = t.value.trim().toLowerCase();
    else if (k === 'anim') s.anim = +t.value;
    else if (k === 'at0' || k === 'at1') { s.at = (s.at || [0, 0]).slice(); s.at[k === 'at0' ? 0 : 1] = Math.max(-256, Math.min(256, Math.round(+t.value || 0))); }
    else if (k === 'life') s.life = Math.max(0.1, Math.min(30, +t.value || 3));
    else if (k === 'gravity') { const v = Math.max(-36000, Math.min(36000, +t.value || 0)); if (v) s.gravity = v; else delete s.gravity; }
    else if (k === 'power') { const v = t.value.trim() === '' || Number.isNaN(+t.value) ? 1 : Math.max(0, Math.min(1000, +t.value)); if (v !== 1) s.power = v; else delete s.power; }
    else s[k] = t.value;
  });
  osRender();
});
$('os-list').addEventListener('click', (ev) => {
  const b = ev.target.closest('button[data-del]'); if (!b) return;
  const i = +b.dataset.del;
  edit((x) => { x.own.shots = osShots(x.own).filter((_, k) => k !== i); if (!x.own.shots.length) delete x.own.shots; });
  osRender();
});
$('os-msgs').addEventListener('click', (ev) => {
  const li = ev.target.closest('li[data-anim]'); if (!li) return;
  OWN.anim = +li.dataset.anim; oaRestart(); ownTabShow('anims');
});

// ---------------------------------------------------------------- own sounds: picks (hurt, death, each shot)
// A pick is one of its own sounds by name (its Sounds list, enemies.js) or a game sound by number (0-65535, as the
// script's `sound N`): own.sound_on {hurt, death} and a shot's "sound" (hodlib/scratch/ownedit.py, soundlib.py).
const OSND_EVENTS = ['hurt', 'death'];
function osndPick(attrs, cur) {
  const names = ((ownCur() || {}).sounds || []).map((x) => x.name);
  const game = typeof cur === 'number', val = cur == null ? '' : game ? 'game' : 'own:' + cur;
  const opts = [['', 'none']].concat(names.map((n) => ['own:' + n, '♪ ' + n]));
  if (typeof cur === 'string' && !names.some((n) => n.toLowerCase() === cur.toLowerCase())) opts.push(['own:' + cur, `♪ ${cur} (missing)`]);
  opts.push(['game', 'game sound №']);
  const sel = opts.map(([v, l]) => `<option value="${esc(v)}"${v === val || (val.startsWith('own:') && v.toLowerCase() === val.toLowerCase() && !opts.some(([w]) => w === val)) ? ' selected' : ''}>${esc(l)}</option>`).join('');
  return `<select ${attrs} data-sk="sel">${sel}</select> <input type="number" ${attrs} data-sk="num" min="0" max="65535" step="1" ` +
    `value="${game ? cur : ''}" placeholder="N" style="width:5.5em"${game ? '' : ' hidden'} title="The game sound's number (the AI tab's Sounds… list)">`;
}
function osndRead(t) {   // (the pick of the select / number pair t belongs to: null none, a name, or a number)
  const box = t.parentElement, sel = box.querySelector('select[data-sk="sel"]'), num = box.querySelector('input[data-sk="num"]');
  const v = sel.value;
  if (!v) return null;
  if (v.startsWith('own:')) return v.slice(4);
  const n = Math.round(+num.value);
  return num.value !== '' && Number.isFinite(n) ? Math.max(0, Math.min(65535, n)) : 0;
}
function osndMsg(ref, sounds) {
  if (ref == null) return '';
  if (typeof ref === 'number') return Number.isInteger(ref) && ref >= 0 && ref <= 65535 ? '' : 'a game sound is a number from 0 to 65535';
  return (sounds || []).some((x) => x.name.toLowerCase() === String(ref).toLowerCase()) ? '' : `its sound "${ref}" is not in its Sounds list (add it, or pick another)`;
}
function obSndRender() {
  const e = ownCur(); if (!e) return;
  const so = e.own.sound_on || {}, msgs = [];
  for (const ev of OSND_EVENTS) {
    const host = $('ob-snd-' + ev);
    if (!host.contains(document.activeElement)) host.innerHTML = osndPick(`data-ev="${ev}"`, so[ev]);
    const m = osndMsg(so[ev], e.sounds); if (m) msgs.push({ level: 'warn', text: (ev === 'hurt' ? 'when hit: ' : 'on death: ') + m });
  }
  $('ob-snd-msgs').innerHTML = msgs.length ? '<ul>' + ownMsgsHtml(msgs) + '</ul>' : '';
}
$('ob-snd').addEventListener('change', (ev) => {
  const t = ev.target, k = t.dataset.ev; if (!k) return;
  const num = t.parentElement.querySelector('input[data-sk="num"]');
  if (t.dataset.sk === 'sel') num.hidden = t.value !== 'game';
  const v = osndRead(t);
  edit((x) => {
    const so = Object.assign({}, x.own.sound_on || {});
    if (v === null) delete so[k]; else so[k] = v;
    if (Object.keys(so).length) x.own.sound_on = so; else delete x.own.sound_on;
  });
  obSndRender();
});
// (enemies.js: the Sounds list changed or a sound was renamed)
function ownSoundsChanged() {
  const e = ownCur(); if (!e) return;
  obSndRender();
  if (OWN.tab === 'shots') osRender();
}
function ownSoundRenamed(own, from, to) {
  const same = (r) => typeof r === 'string' && r.toLowerCase() === String(from).toLowerCase();
  if (own.sound_on) for (const k of OSND_EVENTS) if (same(own.sound_on[k])) own.sound_on[k] = to;
  for (const sh of Array.isArray(own.shots) ? own.shots : []) if (same(sh.sound)) sh.sound = to;
}

function obRender() {
  const e = ownCur(); if (!e) return;
  obSndRender();
  const own = e.own, mv = obMoveOf(own), t = mv.think || 'idle', walker = t !== 'idle';
  for (const r of document.querySelectorAll('input[name="ob-think"]')) r.checked = r.value === t;
  $('ob-note').textContent = OB_NOTE[t] || '';
  $('ob-gravity').checked = !!mv.gravity;
  $('ob-gravity').disabled = walker;
  $('ob-gravity-note').textContent = walker ? 'always on for a patrol or an AI: the walker stands on floors' :
    mv.gravity ? 'it falls onto the floor below where it is placed' : 'off: it stays exactly where it is placed, in the air too';
  const kind = mv.box == null ? 'none' : mv.box === 'auto' ? 'auto' : 'hand';
  $('ob-box').value = kind;
  $('ob-box').querySelector('option[value="none"]').disabled = !!mv.gravity;
  $('ob-half-l').classList.toggle('hidden', kind !== 'auto');
  if (document.activeElement !== $('ob-half')) { $('ob-half').value = mv.half == null ? '' : mv.half; $('ob-half').classList.remove('err'); }
  $('ob-hand').classList.toggle('hidden', kind !== 'hand');
  if (kind === 'hand') for (const inp of $('ob-hand').querySelectorAll('input[data-b]')) if (document.activeElement !== inp) { inp.value = mv.box[+inp.dataset.b]; inp.classList.remove('err'); }
  const box = kind === 'auto' ? obAutoBox(own) : kind === 'hand' ? mv.box : null;
  $('ob-box-note').textContent = kind === 'none' ? 'No collision box: nothing stands it on floors or stops it at walls (fine for one that stands still where it is placed).'
    : !box ? 'From box 0 of animation 0\'s first frame, which has no box 0 yet: draw it in the Frames tab, or set the collision box by hand.'
      : `Collision box: left ${box[0]}, top ${box[1]}, right ${box[2]}, bottom ${box[3]} from the pivot (${box[2] - box[0]}×${box[3] - box[1]} px)` +
        (kind === 'auto' ? ', from box 0 of animation 0\'s first frame' : '') + '. It stands it on floors and stops it at walls; what players hit and what hurts them is box 0.' +
        (walker && Math.max(-box[0], box[2]) > OB_WALKER_HALF ? ` More than ${OB_WALKER_HALF} px a side: a walker crossing 45° slopes can take a slope's top for a ledge there; keep the half width at ${OB_WALKER_HALF} or less for such slopes (box 0 can stay wider).` : '');
  $('ob-patrol').classList.toggle('hidden', t !== 'patrol');
  if (t === 'patrol') obPatrolRender(own, Object.assign({}, OB_PATROL, mv.patrol || {}));
  $('ob-ai-host').classList.toggle('hidden', t !== 'ai');
  obMsgs(e);
}
function obPatrolRender(own, p) {
  const opts = (own.anims || []).map((a, i) => `<option value="${i}">${i}: ${esc(a.name)}</option>`).join('') || '<option value="0">0 (no animations yet)</option>';
  for (const [id, k] of [['ob-p-idle', 'idle'], ['ob-p-walk', 'walk']]) {
    $(id).innerHTML = opts;
    if (![...$(id).options].some((o) => +o.value === p[k])) $(id).insertAdjacentHTML('beforeend', `<option value="${esc(String(p[k]))}">${esc(String(p[k]))} (doesn't exist)</option>`);
    $(id).value = String(p[k]);
  }
  for (const [id, v] of [['ob-p-speed', p.speed], ['ob-p-chance', p.pause_chance], ['ob-p-pauses', p.pauses.join(', ')], ['ob-p-cool', p.cooldown]]) {
    if (document.activeElement !== $(id)) { $(id).value = v; $(id).classList.remove('err'); }
  }
  $('ob-p-ledges').value = p.ledges;
}
// The tab's checks (clicking one with a frame or animation opens that tab on it).
function obMsgs(e) {
  const own = e.own, mv = obMoveOf(own), t = mv.think || 'idle', out = [], anims = own.anims || [];
  if (!anims.length || !anims[0].keys.length) out.push({ level: 'warn', anim: 0, text: 'it needs animation 0 with a key first (Animations tab): that is what it plays' });
  if (mv.box === 'auto' && anims[0] && anims[0].keys.length && !obAutoBox(own)) {
    out.push({ level: 'warn', frame: anims[0].keys[0][0], text: `the collision box comes from box 0 of animation 0's first frame (frame ${anims[0].keys[0][0]}), which has none: draw one, or set the collision box by hand` });
  }
  const nobody = own.frames.map((_, i) => i).filter((i) => !ofBoxes(i).length);
  if (nobody.length) out.push({ level: 'warn', frame: nobody[0], text: `${nobody.length === 1 ? 'frame ' + nobody[0] + ' has' : ownPlural(nobody.length, 'frame') + ' have'} no box 0 (body): players can't hit it there and it doesn't hurt on touch` });
  if (t === 'patrol') {
    const p = Object.assign({}, OB_PATROL, mv.patrol || {});
    for (const k of ['idle', 'walk']) if (p[k] >= anims.length) out.push({ level: 'warn', text: `the patrol's ${k === 'idle' ? 'standing' : 'walking'} animation is ${p[k]}, which doesn't exist (there ${anims.length === 1 ? 'is 1' : 'are ' + anims.length})` });
    if (anims.length && p.idle === p.walk) out.push({ level: 'info', text: 'standing and walking play the same animation' });
    for (const k of ['idle', 'walk']) if (anims[p[k]] && !anims[p[k]].loop) out.push({ level: 'info', anim: p[k], text: `the patrol's ${k === 'idle' ? 'standing' : 'walking'} animation (${p[k]}) plays once in the Animations tab, but the patrol always loops it` });
  }
  if (t === 'ai') {
    const once = anims.map((a, i) => (a.loop ? -1 : i)).filter((i) => i >= 0);
    if (once.length) out.push({ level: 'info', anim: once[0], text: `${once.length === 1 ? 'animation ' + once[0] + ' plays' : 'animations ' + once.join(', ') + ' play'} once: it holds its last frame, and the AI can wait for its end` });
    // (where the game runs it from its script, the script may fire the game's own shots)
    const no = !S.lib.script_enemies && (typeof AI !== 'undefined' && AI.ownRefusals && AI.ownRefusals.shoot) || '';
    if (no) out.push({ level: 'info', text: no });
  }
  $('ob-msgs').innerHTML = out.length ? '<ul>' + ownMsgsHtml(out) + '</ul>' : '';
}
function obSetThink(t) {
  const e = ownCur(); if (!e || !['idle', 'patrol', 'ai'].includes(t)) return;
  edit((x) => {
    const mv = x.own.move = Object.assign({ think: 'idle', gravity: false, box: null }, x.own.move || {});
    mv.think = t;
    if (t !== 'idle') { mv.gravity = true; if (mv.box == null) mv.box = 'auto'; }
    if (t === 'patrol' && !mv.patrol) mv.patrol = Object.assign({}, OB_PATROL, { pauses: OB_PATROL.pauses.slice(), walk: obWalkOf(x.own) });
    // ("only my AI": the one mode an enemy made from scratch has; a new AI starts as rules)
    if (t === 'ai' && (!x.ai || x.ai.mode !== 'replace')) x.ai = Object.assign({ level: 'rules', rules: { setup: [], rules: [] } }, x.ai || {}, { mode: 'replace' });
  });
  obRender();
  if (typeof aiRender === 'function') aiRender();
  status(t === 'idle' ? 'It stands still' : t === 'patrol' ? 'It patrols (the built-in walker): set its speed, ledges and pauses below' : 'It runs your AI: write it below (rules, a state machine or a script)');
}
$('ob-think').addEventListener('change', (ev) => { if (ev.target.name === 'ob-think' && ev.target.checked) obSetThink(ev.target.value); });
$('ob-gravity').addEventListener('change', () => {
  const v = $('ob-gravity').checked;
  edit((x) => { const mv = x.own.move = Object.assign({ think: 'idle', gravity: false, box: null }, x.own.move || {}); mv.gravity = v; if (v && mv.box == null) mv.box = 'auto'; });
  obRender();
});
$('ob-box').addEventListener('change', () => {
  const v = $('ob-box').value;
  edit((x) => {
    const mv = x.own.move = Object.assign({ think: 'idle', gravity: false, box: null }, x.own.move || {});
    if (v === 'none' && mv.gravity) return;   // (gravity needs a box: the menu has it disabled then)
    mv.box = v === 'none' ? null : v === 'auto' ? 'auto' : Array.isArray(mv.box) ? mv.box : obClampBox(obAutoBox(x.own) || [-8, -26, 8, 1]);
  });
  obRender();
});
$('ob-half').addEventListener('input', () => {
  const raw = $('ob-half').value.trim(), v = Math.round(+raw);
  const ok = raw === '' || (Number.isFinite(v) && v >= 1 && v <= 25);
  $('ob-half').classList.toggle('err', !ok);
  if (!ok) { status('The half width is 1 to 25 px (empty: box 0\'s own)', true); return; }
  edit((x) => { x.own.move.half = raw === '' ? null : v; });
  obRender();
});
$('ob-hand').addEventListener('change', () => {
  const ins = [...$('ob-hand').querySelectorAll('input[data-b]')], b = ins.map((i) => Math.round(+i.value));
  const ok = b.every((v) => Number.isFinite(v) && v > -256 && v < 256) && b[0] < b[2] && b[1] < b[3];
  for (const i of ins) i.classList.toggle('err', !ok);
  if (!ok) { status('The collision box: left < right and top < bottom, each within 255 px of the pivot', true); return; }
  edit((x) => { x.own.move.box = b; });
  obRender();
});
function obPatrolRead() {
  const num = (id) => { const s = $(id).value.trim(); return s === '' ? NaN : +s; };
  const p = { speed: num('ob-p-speed'), ledges: $('ob-p-ledges').value, pause_chance: num('ob-p-chance'),
    pauses: $('ob-p-pauses').value.split(/[,;\s]+/).filter(Boolean).map(Number), idle: Math.max(0, +$('ob-p-idle').value || 0),
    walk: Math.max(0, +$('ob-p-walk').value || 0), cooldown: num('ob-p-cool') };
  const bad = [];   // (walker.Patrol's own limits)
  if (!(p.speed >= 1 && p.speed <= 479)) bad.push(['ob-p-speed', 'speed: 1 to 479 px a second (the game moves an enemy at most about 8 px a frame)']);
  if (!(Number.isInteger(p.pause_chance) && p.pause_chance >= 0 && p.pause_chance <= 1000)) bad.push(['ob-p-chance', 'pause chance: a whole number from 0 to 1000 per mille']);
  if (!p.pauses.length || p.pauses.length > 8 || !p.pauses.every((v) => Number.isFinite(v) && v > 0 && v <= 30)) bad.push(['ob-p-pauses', 'pauses: 1 to 8 durations, each above 0 and up to 30 s']);
  if (!(p.cooldown >= 0 && p.cooldown <= 5)) bad.push(['ob-p-cool', 'turn cooldown: 0 to 5 s']);
  return { p, bad };
}
$('ob-patrol').addEventListener('change', (ev) => {
  if (!ev.target.closest('input, select')) return;
  const { p, bad } = obPatrolRead();
  for (const id of ['ob-p-speed', 'ob-p-chance', 'ob-p-pauses', 'ob-p-cool']) $(id).classList.toggle('err', bad.some(([b]) => b === id));
  if (bad.length) { status('Patrol: ' + bad.map(([, w]) => w).join('; '), true); return; }
  edit((x) => { x.own.move.patrol = p; });
  obRender();
});
$('ob-p-reset').onclick = () => {
  const e = ownCur(); if (!e) return;
  edit((x) => { x.own.move.patrol = Object.assign({}, OB_PATROL, { pauses: OB_PATROL.pauses.slice(), walk: obWalkOf(x.own) }); });
  obRender();
};
$('ob-msgs').addEventListener('click', (ev) => {
  const li = ev.target.closest('li'); if (!li) return;
  if (li.dataset.frame !== undefined) { OWN.frame = +li.dataset.frame; ownTabShow('frames'); }
  else if (li.dataset.anim !== undefined) { OWN.anim = +li.dataset.anim; oaRestart(); ownTabShow('anims'); }
});

// ---------------------------------------------------------------- "Start from…" (M4 step 5)
// One part of the enemy filled from an installed base-game or DLC enemy (/api/enemylib/own_start, hodlib/scratch/
// ownstart.py): the open tab's (Art, Frames and boxes, Animations, or the AI on Behaviour) or its stats. Asked first;
// only that part is replaced. Art from a base keeps a reference to its pictures, which each PC's game files draw (user
// decision 2): the Art tab says which base game or DLC it needs.
const OWN_START_PIECE = { art: ['art', 'Art'], frames: ['frames', 'Frames and boxes'], anims: ['anims', 'Animations'], behaviour: ['ai', 'AI'] };
function ownStartBaseInfo(base) {
  const lib = S.lib || {};
  return (lib.bases || []).find((b) => b.name === base) || (lib.basegame || []).find((b) => b.name === base) || null;
}
// "the base game" / "the DLC Origins (package 4)", as ownstart.needs_text
function ownStartNeeds(base) {
  const b = ownStartBaseInfo(base);
  if (!b || b.basegame || isBg(base)) return 'the base game';
  return `the DLC ${b.dlc || 'package ' + b.package} (package ${b.package})`;
}
function ownStartFill() {
  const sel = $('own-start-base'), keep = sel.value, lib = S.lib || {};
  const groups = {};
  for (const b of (lib.bases || []).concat(lib.basegame || [])) {
    if (!b.installed) continue;
    const g = b.basegame ? 'Base game' : (b.dlc || 'DLC');
    (groups[g] = groups[g] || []).push(b);
  }
  sel.innerHTML = Object.entries(groups).map(([g, list]) => `<optgroup label="${esc(g)}">` + list.slice().sort((a, b) => baseName(a.name).localeCompare(baseName(b.name)))
    .map((b) => `<option value="${esc(b.name)}">${esc(baseName(b.name))}${b.boss ? ' (boss)' : ''}</option>`).join('') + '</optgroup>').join('');
  if (keep && [...sel.options].some((o) => o.value === keep)) sel.value = keep;
}
function ownStartRender() {
  const e = ownCur(); if (!e) return;
  if (!$('own-start-base').options.length) ownStartFill();
  const p = OWN_START_PIECE[OWN.tab] || OWN_START_PIECE.art;
  $('own-start-go').textContent = `${p[1]} from it…`;
  $('own-start-go').dataset.piece = p[0];
  const f = e.own.from, game = f && f.game_art && (e.own.frames || []).some((x) => 'game' in x);
  $('own-gameart').classList.toggle('hidden', !game);
  $('own-gameart').textContent = game ? `Uses ${baseName(f.base)}'s pictures from your game (needs ${ownStartNeeds(f.base)} installed). ` +
    'They are never shared: a level, chapter or share pack records the need, and each player\'s own game files draw them.' : '';
}
async function ownStartGo(piece) {
  const e = ownCur(), base = $('own-start-base').value;
  if (!e || !base) { status('Pick an installed enemy to start from', true); return; }
  const what = { art: 'its art (pictures and frames)', frames: 'its frames\' pivots and boxes', anims: 'its animations', ai: 'its AI (and how it moves: "my AI")', stats: 'its stats, drops and resistances' }[piece];
  if (!confirm(`Start ${what.replace(/^its /, e.name + '\'s ')} from ${baseName(base)}? This replaces ${what}; everything else stays as it is.` +
    (piece === 'art' ? ` Its frames will be ${baseName(base)}'s, drawn from your game's files: it then needs ${ownStartNeeds(base)} installed wherever it is built or installed.` : ''))) return;
  let r;
  try { r = await post('/api/enemylib/own_start', { base, piece, enemy: { name: e.name, own: e.own, ai: e.ai } }); }
  catch (err) { status('Start from: ' + err.message, true); return; }
  if (ownCur() !== e) return;
  edit((x) => {
    if (r.own) x.own = r.own;
    if (r.ai) x.ai = r.ai;
    if (r.stats) Object.assign(x, r.stats);
  });
  if (piece === 'stats' || piece === 'ai') await renderForm();
  else { ownPics(); ownPackSoon(true); ownTabRender(); ownStartRender(); }
  status(`Started from ${baseName(base)}: ${r.note}` + (r.problem ? ` (its AI needs a change before it builds: ${r.problem})` : ''), !!r.problem);
}
$('own-start-go').onclick = () => ownStartGo($('own-start-go').dataset.piece || 'art');
$('own-start-stats').onclick = () => ownStartGo('stats');
const _ownStartTabShow = ownTabShow;
ownTabShow = function (tab) { _ownStartTabShow(tab); ownStartRender(); };   // eslint-disable-line no-func-assign

// ---------------------------------------------------------------- "From a ROM…" (2026-12-05)
// An enemy of a GBA or DS game from the picker's tables (hodlib/rom_enemies, server ops own_rom_*): the player's ROM is
// taken once into this PC's store (the system's file dialog), each enemy is shown with its first frame drawn from it,
// and Use replaces its art (frames and animations) with that enemy's, drawn from each player's own copy, never shared
// (asked first, like Start from…). Sounds: one of the ROM's sounds (OoE: its STRM_EN_* streams by name; CotM: an m4a
// song number) listened to and added to its Sounds list as {name, rom}.
// Import makes a new enemy of the library, with its behaviour (hodlib/enemyimport.py; op own_rom_import): only for those whose
// behaviour is written. The window opens from the top of the page too, without an enemy: then there is no Use.
const OWN_ROM = { tables: [], table: '', sounds: null, tok: 0, importing: false };
function ownRomTable() { return OWN_ROM.tables.find((t) => t.table === OWN_ROM.table) || null; }
async function ownRomOpen(soundsFirst) {
  const e = ownCur();
  try { OWN_ROM.tables = (await post('/api/enemylib/own_rom_games', {})).tables || []; }
  catch (err) { status('From a ROM: ' + err.message, true); return; }
  const mine = e && e.own.rom && e.own.rom.table;
  if (mine && OWN_ROM.tables.some((t) => t.table === mine)) OWN_ROM.table = mine;
  else if (!OWN_ROM.tables.some((t) => t.table === OWN_ROM.table)) OWN_ROM.table = (OWN_ROM.tables.find((t) => t.imports) || OWN_ROM.tables.find((t) => !t.error) || {}).table || '';
  $('rom-table').innerHTML = OWN_ROM.tables.map((t) => `<option value="${esc(t.table)}"${t.error ? ' disabled' : ''}>${esc(t.error ? t.table + ' (damaged: ' + t.error + ')' : t.label + ' · ' + t.enemies + ' enemies')}</option>`).join('');
  $('rom-table').value = OWN_ROM.table;
  if (!$('own-rom-dlg').open) $('own-rom-dlg').showModal();
  await ownRomShow();
  if (soundsFirst) $('rom-snd').scrollIntoView({ block: 'nearest' });
}
async function ownRomShow() {
  const t = ownRomTable(), tok = ++OWN_ROM.tok;
  let why = '';
  $('rom-enemies').innerHTML = '';
  $('rom-snd').classList.add('hidden');
  if (!t) { $('rom-state').textContent = 'No ROM tables found'; return; }
  if (!t.ready && t.linked && !t.tried) {   // (linked in Settings > Your games: taken without asking, once)
    t.tried = true;
    $('rom-state').classList.remove('err');
    $('rom-state').textContent = `Reading your linked copy, ${t.linked}…`;
    try { t.ready = !!(await post('/api/enemylib/own_rom_take', { table: t.table, linked: true })).ready; }
    catch (err) { why = `Your linked copy, ${t.linked}, can't be used: ${err.message} `; }
    if (tok !== OWN_ROM.tok) return;
  }
  $('rom-state').textContent = t.ready ? 'Your copy is here' : why + 'Choose your copy of the game first';
  $('rom-state').classList.toggle('err', !t.ready);
  $('rom-take').textContent = t.ready ? 'Choose another…' : 'Choose your copy…';
  let r;
  try { r = await post('/api/enemylib/own_rom_enemies', { table: t.table }); }
  catch (err) { if (tok === OWN_ROM.tok) $('rom-state').textContent = err.message; return; }
  if (tok !== OWN_ROM.tok) return;
  const cur = ownCur(), can = r.enemies.some((x) => x.behaviour);
  $('rom-strength-l').classList.toggle('hidden', !can);
  r.enemies.sort((a, b) => (b.behaviour ? 1 : 0) - (a.behaviour ? 1 : 0));   // (the ready ones first, else as in the game)
  $('rom-enemies').innerHTML = (cur || can ? '' : '<p class="small rom-hint">This game\'s enemies bring their looks only. To use them, close this window, open an enemy made from scratch, and press From a ROM… there.</p>') +
    r.enemies.map((x) => `<figure data-id="${esc(x.id)}" title="${esc(x.name + ': ' + x.frames + ' frames, ' + x.anims + ' animations' + (x.error ? ' · ' + x.error : ''))}">` +
    (x.picture ? `<img src="${x.picture}" alt="">` : `<div class="none muted small">${x.error ? 'can\'t draw' : 'no picture yet'}</div>`) +
    `<figcaption>${esc(x.name)}</figcaption><div class="rom-kind small ${x.behaviour ? 'ok' : 'muted'}">${x.behaviour ? 'Ready' : 'Looks only'}</div>` +
    (x.behaviour ? `<button type="button" class="small primary" data-import="${esc(x.id)}"${r.ready && !OWN_ROM.importing ? '' : ' disabled'} title="A new enemy in your list, with its behaviour">Import</button>` : '') +
    (cur ? `<button type="button" class="ghost small" data-use="${esc(x.id)}"${r.ready ? '' : ' disabled'} title="Only its pictures and animations, for ${esc(cur.name)}">Use</button>` : '') + '</figure>').join('');
  await ownRomSounds();
}
async function ownRomSounds() {
  const e = ownCur(), t = ownRomTable();
  const mine = e && e.own.rom && e.own.rom.table === (t && t.table);
  $('rom-snd').classList.toggle('hidden', !t || !e);
  if (!t || !e) return;
  let s;
  try { s = OWN_ROM.sounds = await post('/api/enemylib/own_rom_sounds', { table: t.table }); }
  catch (err) { $('rom-snd-note').textContent = err.message; return; }
  const strm = s.format === 'sdat-strm' || s.format === 'j2me-midi';
  $('rom-snd-strm').classList.toggle('hidden', !strm);
  $('rom-snd-song-l').classList.toggle('hidden', s.format !== 'm4a-song');
  if (strm) $('rom-snd-strm').innerHTML = (s.strm || []).map((n) => `<option>${esc(n)}</option>`).join('');
  else $('rom-snd-song').max = String(Math.max(0, (s.songs || 1) - 1));
  for (const b of ['rom-snd-listen', 'rom-snd-add']) $(b).disabled = !s.ready || !s.format;
  $('rom-snd-add').disabled = $('rom-snd-add').disabled || !mine;
  $('rom-snd-note').textContent = !s.format ? 'The tools list no sounds of this game' :
    !s.ready ? 'Choose your copy of the game to listen' :
    !mine ? 'Use one of this ROM\'s enemies first: its sounds come from the ROM its art comes from' :
    s.format === 'j2me-midi' ? `${(s.strm || []).length} MIDI tunes and effects of the game, by their numbers in the .jar` :
    strm ? `${(s.strm || []).length} enemy voices and sounds of the game, by their names in the game's files` :
    `Song numbers 0 to ${(s.songs || 1) - 1}: the game's music and its sound effects share them`;
}
function ownRomPick() {
  const s = OWN_ROM.sounds || {};
  if (s.format === 'sdat-strm' || s.format === 'j2me-midi') return $('rom-snd-strm').value;
  const n = Math.round(+$('rom-snd-song').value);
  return $('rom-snd-song').value === '' || !Number.isFinite(n) ? null : n;
}
async function ownRomImport(id, name) {
  if (OWN_ROM.importing || (S.dirty && !confirm(`${S.cur.name} has unsaved changes. Leave them?`))) return;
  OWN_ROM.importing = true;
  const edits = S.edits;
  const bar = $('rom-import-bar'), text = $('rom-import-text');
  bar.removeAttribute('value');
  text.textContent = `Importing ${name}: reading it from your copy, up to a minute the first time…`;
  $('rom-import').classList.remove('hidden');
  $('rom-import-stop').disabled = false;
  for (const b of $('rom-enemies').querySelectorAll('button[data-import]')) b.disabled = true;
  const look = setInterval(async () => {
    try { const s = await post('/api/enemylib/own_rom_import_state', {}); if (s.steps) { bar.max = s.steps; bar.value = s.done; } } catch (err) { /* the import itself says it */ }
  }, 700);
  let made = false;
  try {
    const r = await post('/api/enemylib/own_rom_import', { table: OWN_ROM.table, id, strength: $('rom-strength').value });
    if (r.stopped) { status(`${name} was not imported`); return; }
    made = true;
    await loadLib();
    if (S.edits === edits) S.dirty = false;                 // (what was typed since is asked about, as with any other enemy)
    await select(r.enemy.id);
    $('own-rom-dlg').close();
    status(`${r.enemy.name} is in your list, with its behaviour.` + (r.old_game ? ' To play it you need a newer OpenHoD.' : '') +
      (r.left_out.length ? ` Not brought along: ${r.left_out.join('; ')}.` : ''));
  } catch (err) { status(made ? `${name} is in your list, but it can't be opened: ${err.message}` : `${name} could not be imported: ${err.message}`, true); $('rom-state').textContent = err.message; $('rom-state').classList.add('err'); }
  finally {
    clearInterval(look);
    OWN_ROM.importing = false;
    $('rom-import').classList.add('hidden');
    for (const b of $('rom-enemies').querySelectorAll('button[data-import]')) b.disabled = !(ownRomTable() || {}).ready;
  }
}
$('rom-import-stop').onclick = () => { $('rom-import-stop').disabled = true; post('/api/enemylib/own_rom_import_state', { stop: true }).catch(() => {}); };
$('rom-enemies').addEventListener('click', (ev) => {
  const b = ev.target.closest('button[data-import]');
  if (b) ownRomImport(b.dataset.import, b.closest('figure').querySelector('figcaption').textContent);
});
$('em-rom').onclick = () => ownRomOpen(false);
$('own-rom-open').onclick = () => ownRomOpen(false);
$('f-snd-rom').onclick = () => ownRomOpen(true);
$('rom-close').onclick = () => $('own-rom-dlg').close();
$('rom-table').onchange = () => { OWN_ROM.table = $('rom-table').value; ownRomShow(); };
$('rom-take').onclick = async () => {
  const t = ownRomTable(), e = ownCur(); if (!t) return;
  $('rom-state').textContent = 'Reading your copy…';
  let r;
  try { r = await post('/api/enemylib/own_rom_take', { table: t.table, enemy: e ? { name: e.name, own: e.own } : null }); }
  catch (err) { $('rom-state').textContent = err.message; $('rom-state').classList.add('err'); return; }
  if (r.cancelled) { await ownRomShow(); return; }
  t.ready = !!r.ready;
  status(r.ready ? `Your ${t.label} is ready on this PC` : `Your ${t.label} could not be taken`, !r.ready);
  await ownRomShow();
};
$('rom-enemies').addEventListener('click', async (ev) => {
  const b = ev.target.closest('button[data-use]'), e = ownCur(), t = ownRomTable();
  if (!b || !e || !t) return;
  const name = b.closest('figure').querySelector('figcaption').textContent;
  if (!confirm(`Use ${name} from your ${t.label} as ${e.name}'s art? This replaces its frames and animations (its pictures stay in its Art list but are no longer used); everything else stays as it is. ` +
    'Its frames are drawn from each player\'s own copy of the game: building or installing it then needs that ROM on the PC.')) return;
  let r;
  try { r = await post('/api/enemylib/own_rom_use', { table: t.table, id: b.dataset.use, enemy: { name: e.name, own: e.own, sounds: e.sounds } }); }
  catch (err) { status('From a ROM: ' + err.message, true); return; }
  if (ownCur() !== e) return;
  edit((x) => { x.own = r.own; if (r.sounds.length) x.sounds = r.sounds; else delete x.sounds; });
  if ((r.dropped || []).length && typeof aiCheckSoon === 'function') aiCheckSoon(true);
  OWN.frame = 0; OWN.anim = 0;
  ownPics(); ownPackSoon(true); ownTabRender(); ownStartRender();
  if (typeof renderSounds === 'function') renderSounds();
  status(r.note);
  await ownRomSounds();
});
$('rom-snd-listen').onclick = async () => {
  const t = ownRomTable(), pick = ownRomPick(); if (!t || pick === null) return;
  try {
    const r = await post('/api/enemylib/own_rom_listen', { table: t.table, pick });
    const a = $('rom-snd-audio'); a.src = r.wav;
    await a.play();
  } catch (err) { status('Listen: ' + err.message, true); }
};
$('rom-snd-add').onclick = async () => {
  const t = ownRomTable(), e = ownCur(), pick = ownRomPick(); if (!t || !e || pick === null) return;
  const name = $('rom-snd-name').value.trim() || (typeof pick === 'number' ? 'Song ' + pick : pick.replace(/^STRM_EN_/, '').slice(0, 24));
  if (!SND_NAME_RE.test(name)) { status('A sound name is 1 to 24 letters, digits, spaces, _ or -', true); return; }
  if ((e.sounds || []).length >= SND_MAX && !(e.sounds || []).some((s) => s.name.toLowerCase() === name.toLowerCase())) { status(`At most ${SND_MAX} sounds of its own`, true); return; }
  if ((e.sounds || []).some((s) => s.name.toLowerCase() === name.toLowerCase()) && !confirm(`${e.name} has a sound "${name}" already: replace it?`)) return;
  let r;
  try { r = await post('/api/enemylib/own_rom_sound', { table: t.table, pick, name, enemy: { name: e.name, own: e.own, sounds: e.sounds } }); }
  catch (err) { status('From the ROM: ' + err.message, true); return; }
  if (ownCur() !== e) return;
  edit((x) => { x.own = r.own; x.sounds = r.sounds; });
  if (typeof renderSounds === 'function') renderSounds();
  status(`Sound "${name}" added from your ${t.label}. Play it in the script with: sound "${name}"`);
};
// (the Art tab says which ROM its frames need; the Sounds list offers the ROM's sounds once it has one)
const _ownRomStartRender = ownStartRender;
ownStartRender = function () {   // eslint-disable-line no-func-assign
  _ownRomStartRender();
  const e = ownCur(); if (!e) return;
  const r = e.own.rom, rom = r && (e.own.frames || []).some((x) => 'rom' in x);
  if (rom) {
    const label = ((r.resources || {}).sources || [{}])[0].label || r.game;
    $('own-gameart').classList.remove('hidden');
    $('own-gameart').textContent = `Uses frames from your ${label}. They are never shared: a level, chapter or share pack records the need, and each player chooses their own copy (in the Mod Loader).`;
  }
};
