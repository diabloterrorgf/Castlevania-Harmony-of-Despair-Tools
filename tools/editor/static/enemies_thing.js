/* Enemy Maker: "Object to throw or break" (hodlib/things.py): an enemy made from scratch with own.object, on one page: its
   picture, its breaking pictures, what throwing and breaking it does. No script. Behind enemies_own.js, whose tabs and pictures
   it uses. */
'use strict';
const thingCur = () => { const e = ownCur(); return e && e.own.object ? e : null; };
const THING_HIDDEN = ['behaviour', 'shots', 'more'];   // (tabs a thing has no use for)
const TH_NUM = { hit: [0, 9999, 'hit'], size: [8, 512, 'blast'], enemies: [0, 9999, 'blast'], players: [0, 9999, 'blast'] };
const TH_BLAST = { size: 60, enemies: 80, players: 40, deadly: false };

function thingShow() {
  const e = ownCur(), t = !!thingCur();
  $('em-own').classList.toggle('thing', t);
  $('own-tabs').querySelector('[data-tab="thing"]').classList.toggle('hidden', !t);
  for (const k of THING_HIDDEN) $('own-tabs').querySelector(`[data-tab="${k}"]`).classList.toggle('hidden', t);
  $('own-start').classList.toggle('hidden', t);
  for (const el of document.querySelectorAll('[data-enemy-only]')) el.classList.toggle('hidden', t);
  if (!e) return;
  if (t) {
    $('f-kind').textContent = 'object';
    $('f-base').textContent = 'an object to throw or break';
    $('f-boss-sec').classList.add('hidden');
  }
}
const _thingRender = scratchRender;
scratchRender = function () {   // eslint-disable-line no-global-assign
  const e = ownCur(), id = e && e.id;
  if (id !== OWN.thingId) { OWN.thingId = id; if (thingCur()) OWN.tab = 'thing'; else if (OWN.tab === 'thing') OWN.tab = 'art'; }
  _thingRender(); thingShow();
};
const _thingTab = ownTabShow;
ownTabShow = function (tab) {   // eslint-disable-line no-global-assign
  if (thingCur() && THING_HIDDEN.includes(tab)) tab = 'thing';
  const mine = tab === 'thing' && !!thingCur();
  _thingTab(mine ? 'art' : tab);
  if (mine) {
    OWN.tab = 'thing';
    $('own-art').classList.add('hidden');
    for (const b of $('own-tabs').querySelectorAll('button[data-tab]')) b.classList.toggle('on', b.dataset.tab === 'thing');
  }
  $('own-thing').classList.toggle('hidden', !mine);
  if (mine) thRender();
};

// The picture of a frame, by the picture it is cut from (null: from a sheet, a game or a ROM: the Art tab shows it)
function thPic(own, i) {
  const f = (own.frames || [])[i];
  return f && 'src' in f && !own.sheet && (own.images || [])[f.src] ? '/assets/' + encodeURIComponent(own.images[f.src]) : null;
}
function thRender() {
  const e = thingCur(); if (!e) return;
  const own = e.own, o = own.object, b = o.blast, stand = (own.anims || [])[0], broken = o.break == null ? null : own.anims[o.break];
  const pic = stand && stand.keys.length ? thPic(own, stand.keys[0][0]) : null;
  $('th-pic').innerHTML = pic ? `<img src="${pic}" alt="">` : `<span class="muted small">${stand ? 'its picture is in the Art tab' : 'no picture yet'}</span>`;
  const pics = broken ? broken.keys.map((k) => thPic(own, k[0])).filter(Boolean) : [];
  $('th-break').innerHTML = pics.map((p) => `<img src="${p}" alt="">`).join('');
  $('th-break-note').textContent = broken ? `${broken.keys.length} breaking picture${broken.keys.length === 1 ? '' : 's'}, shown once` : 'No breaking pictures: it is simply gone.';
  $('th-break-clear').disabled = !broken;
  $('th-lift').checked = o.lift; $('th-breaks').checked = o.breaks; $('th-blast').checked = !!b;
  $('th-gravity').checked = !!(own.move || {}).gravity;
  $('th-blast-box').classList.toggle('hidden', !b);
  $('th-throw').classList.toggle('hidden', !o.lift);
  for (const [k, [, , where]] of Object.entries(TH_NUM)) {
    const inp = $('th-' + k);
    if (document.activeElement !== inp) { inp.value = where === 'blast' ? (b || TH_BLAST)[k] : o[k]; inp.classList.remove('err'); }
  }
  $('th-deadly').checked = !!(b && b.deadly);
  for (const ev of ['hurt', 'death']) if (!$('th-snd-' + ev).contains(document.activeElement)) $('th-snd-' + ev).innerHTML = osndPick(`data-ev="${ev}"`, (own.sound_on || {})[ev]);
  const msgs = [];
  if (!stand || !stand.keys.length) msgs.push('It needs a picture.');
  else if (!((own.frames[stand.keys[0][0]] || {}).boxes || []).length) msgs.push('Its picture has no box: nobody can hit it or pick it up. Draw box 0 in the Frames tab.');
  if (!S.lib.things) msgs.push('This game doesn\'t know objects yet: it needs a newer OpenHoD.');
  $('th-msgs').innerHTML = msgs.length ? '<ul>' + ownMsgsHtml(msgs.map((text) => ({ level: 'warn', text }))) + '</ul>' : '';
}
const thEdit = (fn) => { edit((x) => { x.own.object = Object.assign({}, x.own.object); fn(x.own.object, x.own, x); }); thRender(); };
for (const k of ['lift', 'breaks']) $('th-' + k).addEventListener('change', (ev) => thEdit((o) => { o[k] = ev.target.checked; }));
$('th-gravity').addEventListener('change', (ev) => thEdit((o, own) => {
  own.move = Object.assign({ think: 'idle', box: null }, own.move || {}, { gravity: ev.target.checked });
  if (own.move.gravity && own.move.box == null) own.move.box = 'auto';
}));
$('th-blast').addEventListener('change', (ev) => thEdit((o) => {
  if (o.blast) OWN.thingBlast = o.blast;   // (off and on again: its numbers as they were)
  o.blast = ev.target.checked ? Object.assign({}, TH_BLAST, OWN.thingBlast || {}) : null;
}));
$('th-deadly').addEventListener('change', (ev) => thEdit((o) => { if (o.blast) o.blast = Object.assign({}, o.blast, { deadly: ev.target.checked }); }));
for (const [k, [lo, hi, where]] of Object.entries(TH_NUM)) $('th-' + k).addEventListener('input', (ev) => {
  const v = Math.round(+ev.target.value), ok = ev.target.value.trim() !== '' && Number.isFinite(v) && v >= lo && v <= hi;
  ev.target.classList.toggle('err', !ok);
  if (!ok) { status(`A whole number from ${lo} to ${hi}`, true); return; }
  thEdit((o) => { if (where === 'blast') { if (o.blast) o.blast = Object.assign({}, o.blast, { [k]: v }); } else o[k] = v; });
});
$('th-snd').addEventListener('change', (ev) => {
  const t = ev.target, k = t.dataset.ev; if (!k) return;
  if (t.dataset.sk === 'sel') t.parentElement.querySelector('input[data-sk="num"]').hidden = t.value !== 'game';
  const v = osndRead(t);
  thEdit((o, own) => {
    const so = Object.assign({}, own.sound_on || {});
    if (v === null) delete so[k]; else so[k] = v;
    if (Object.keys(so).length) own.sound_on = so; else delete own.sound_on;
  });
});

// Pictures: one for how it stands, any number for how it breaks. Those they replace go, when nothing else shows them.
function thDropFrames(own, was) {
  const shown = new Set((own.anims || []).flatMap((a) => a.keys.map((k) => k[0])));
  const gone = was.filter((i) => !shown.has(i));
  if (!gone.length) return;
  const map = [], keep = [];
  own.frames.forEach((f, i) => { if (gone.includes(i)) map[i] = -1; else { map[i] = keep.length; keep.push(f); } });
  ownSetFrames(own, keep, map);
  if (own.sheet) return;
  const used = [...new Set(own.frames.filter((f) => 'src' in f).map((f) => f.src))].sort((x, y) => x - y);
  own.images = used.map((i) => own.images[i]);
  own.frames = own.frames.map((f) => ('src' in f ? Object.assign({}, f, { src: used.indexOf(f.src) }) : f));
}
const thImage = (f) => new Promise((ok, no) => { const u = URL.createObjectURL(f), im = new Image(); im.onload = () => { URL.revokeObjectURL(u); ok(im); }; im.onerror = no; im.src = u; });
// The box around what can be seen of a picture (as the Frames tab's Add box), from the middle of its lower edge
async function thBox(file) {
  const im = await thImage(file), c = document.createElement('canvas');
  c.width = im.naturalWidth; c.height = im.naturalHeight;
  const g = c.getContext('2d'); g.drawImage(im, 0, 0);
  const d = g.getImageData(0, 0, c.width, c.height).data;
  let l = c.width, t = c.height, r = 0, b = 0;
  for (let y = 0; y < c.height; y++) for (let x = 0; x < c.width; x++) if (d[(y * c.width + x) * 4 + 3] > 127) { l = Math.min(l, x); r = Math.max(r, x + 1); t = Math.min(t, y); b = Math.max(b, y + 1); }
  return r > l ? { box: [l, t, r, b], pivot: [Math.round((l + r) / 2), b] } : { box: null, pivot: [Math.round(c.width / 2), c.height] };
}
async function thPictures(files, breaking) {
  const e = thingCur(); if (!e || !files.length) return;
  if (!files.every(isPng)) { status('Pictures are PNG files with a transparent background', true); return; }
  if (e.own.sheet) { status('Its pictures come from a sheet: change them in the Art, Frames and Animations tabs', true); return; }
  files.sort((a, b) => a.name.localeCompare(b.name, undefined, { numeric: true }));
  const got = [];
  try { for (const f of files) got.push([f, await post('/api/enemylib/own_import', { name: ownFileName(f.name), data: await readFile(f) }), await thBox(f)]); }
  catch (err) { status('Not added: ' + err.message, true); return; }
  if (!S.cur || S.cur.id !== e.id) { status(`The pictures were not added to ${e.name}: another one was picked meanwhile`, true); return; }
  thEdit((o, own) => {
    own.images = own.images || []; own.frames = own.frames || []; own.anims = own.anims || [];
    const at = own.frames.length;
    for (const [f, r, b] of got) {
      // (a breaking picture is laid over the middle of the thing)
      const stand = own.anims[0] && own.anims[0].keys.length ? own.frames[own.anims[0].keys[0][0]] : null, h = stand && stand.boxes && stand.boxes[0] ? stand.boxes[0][3] - stand.boxes[0][1] : 0;
      const w = r.frames[0].w || r.frames[0].width, ph = r.frames[0].h || r.frames[0].height;
      const pivot = breaking ? (w && ph ? [Math.round(w / 2), Math.round((ph + h) / 2)] : b.pivot) : b.pivot;
      own.frames.push(Object.assign({ src: own.images.length, pivot, name: frameName(f.name) }, !breaking && b.box ? { boxes: [b.box] } : {}));
      own.images.push(r.name);
    }
    const keys = got.map((_, i) => [at + i, breaking ? 4 : 60]);
    let was;
    if (breaking) {
      if (o.break == null) { if (!own.anims.length) own.anims.push({ name: 'stand', keys: [], loop: true }); o.break = own.anims.length; own.anims.push({ name: 'break', keys: [], loop: false }); }
      was = own.anims[o.break].keys.map((k) => k[0]); own.anims[o.break].keys = keys;
    } else {
      if (!own.anims.length) own.anims.push({ name: 'stand', keys: [], loop: true });
      was = own.anims[0].keys.map((k) => k[0]); own.anims[0].keys = got.length > 1 ? keys.map((k) => [k[0], 8]) : keys;
    }
    thDropFrames(own, was);
  });
  ownPics();
  status(breaking ? `${got.length} breaking picture${got.length === 1 ? '' : 's'}: how long each shows is in the Animations tab` : 'Its picture. Its box, what can be hit and picked up, goes around it; change it in the Frames tab');
}
for (const [id, breaking] of [['th-pic-file', false], ['th-break-file', true]]) $(id).addEventListener('change', (ev) => { const fs = [...ev.target.files]; ev.target.value = ''; thPictures(fs, breaking); });
$('th-break-clear').addEventListener('click', () => thEdit((o, own) => {
  const i = o.break; if (i == null) return;
  const was = own.anims[i].keys.map((k) => k[0]);
  own.anims.splice(i, 1); o.break = null;
  thDropFrames(own, was);
}));
if (typeof S !== 'undefined' && S.cur) scratchRender();
