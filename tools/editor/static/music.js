// The Music tab: music pack drafts (projects/musicpacks), converting older packs, exporting .hodmusic files.
// Server side: tools/editor/musicmaker.py and tools/hodlib/musicpack.py.
'use strict';
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const PRESET_NAMES = { max: 'Best (48 kHz stereo, as the game plays)', hq: 'CD quality (44 kHz stereo)', standard: 'Standard (22 kHz stereo)', long: 'Long (22 kHz mono)', xlong: 'Extra long (16 kHz mono)' };
// (dirtyId / dirtyPack: the pack with edits not saved yet, and the page's copy of it)
const M = { state: null, cur: null, saveTimer: null, saving: null, dirtyId: null, dirtyPack: null };

async function api(path, body) {
  const opts = body === undefined ? {} : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
  const r = await fetch(path, opts);
  const j = await r.json().catch(() => ({ error: 'HTTP ' + r.status }));
  if (!r.ok || j.error) { const e = new Error(j.message || j.error || 'HTTP ' + r.status); e.code = j.error; throw e; }
  return j;
}
function status(t, err = false) { $('mp-status').textContent = t; $('mp-status').classList.toggle('err', err); }
const fileData = (f) => new Promise((res, rej) => { const r = new FileReader(); r.onload = () => res(r.result); r.onerror = () => rej(r.error); r.readAsDataURL(f); });
const mmss = (s) => { s = Math.round(+s || 0); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`; };

async function load(selectId) {
  await save();   // (an edit typed a moment ago, or a save on its way, lands before the server's copy replaces the page's)
  const edits = M.edits;
  M.state = await api('/api/musicpacks');
  const ds = M.state.drafts;
  $('mp-count').textContent = ds.length ? `(${ds.length})` : '';
  const want = selectId !== undefined ? selectId : (M.cur ? M.cur.id : undefined);
  const server = want === undefined ? null : ds.find((d) => d.id === want) || null;
  if (server && M.cur && M.cur.id === want && (M.dirtyId === want || M.edits !== edits)) {
    // (edits not saved yet, or typed while this loaded: the page keeps its copy; the server's warnings come along)
    M.cur.warnings = server.warnings;
    const i = ds.indexOf(server);
    if (i >= 0) ds[i] = M.cur;
  } else {
    M.cur = server;
  }
  renderList();
  renderEdit();
  renderEncoder();
  renderXact();
  renderFfmpeg();
  if (!M.ref) M.ref = new RefPlayer($('mu-ref'), M.state.reference || [], { onStats: () => { updateLoud(); tpLoud(); } });
  const cj = M.state.convert;
  if (cj && cj.state === 'running' && !M.convPolling) {   // (a conversion started before this page loaded: follow it)
    converting(true);
    pollConvert(cj.name || 'the pack', cj).then(() => load()).catch((e) => status(e.message, true))
      .finally(() => { converting(false); M.progressHide = setTimeout(() => progress(null), 1500); });
  }
  if (M.state.xact && M.state.xact.job && M.state.xact.job.state === 'running' && !M.xactPoll) pollXact().catch(() => {});
  if (M.state.ffmpeg && M.state.ffmpeg.job && M.state.ffmpeg.job.state === 'running' && !M.ffPoll) pollFfmpeg().catch(() => {});
}
function renderList() {
  $('mp-drafts').innerHTML = M.state.drafts.map((d) => `<li data-id="${d.id}" class="${M.cur && M.cur.id === d.id ? 'active' : ''}">` +
    `${esc(d.title)}<span class="sub">${d.tracks.length} track${d.tracks.length === 1 ? '' : 's'}${d.converted_from ? ' · converted' : ''}</span></li>`).join('') ||
    '<li class="muted small">No packs yet.</li>';
  // (an exported pack made before uuids: still loads, legacy; its warning under it, user 2026-12-06 "Warn for now")
  $('mp-exports').innerHTML = M.state.exports.map((x) => `<li><a href="${esc(x.url)}" title="Download (${(x.bytes / 1e6).toFixed(1)} MB)">${esc(x.file)}</a>` +
    (x.no_uuid ? `<span class="no-uuid">⚠ ${esc(x.no_uuid)}</span>` : '') + '</li>').join('') ||
    '<li class="muted">None yet.</li>';
  const have = new Set(M.cur ? M.cur.tracks.map((t) => t.cue.toLowerCase()) : []);
  const picked = $('mp-lib').value;
  $('mp-lib').innerHTML = M.state.library.length
    ? M.state.library.map((t) => `<option value="${esc(t.cue)}" ${have.has(t.cue.toLowerCase()) ? 'disabled' : ''}>${esc(t.title)} (${mmss(t.seconds)})</option>`).join('')
    : '<option value="">Your music library is empty</option>';
  if (picked && [...$('mp-lib').options].some((o) => o.value === picked)) $('mp-lib').value = picked;
}
function codecTag(t) {
  const c = String(t.codec || '?').toUpperCase();
  return c.startsWith('XMA') ? '<span class="tag xma" title="Compressed like the game\'s own music">XMA</span>'
    : c === 'PCM' ? `<span class="tag pcm" title="Uncompressed: down-sampled to fit, may sound muffled">PCM${t.rate ? ' ' + Math.round(t.rate / 1000) + ' kHz' : ''}</span>`
    : `<span class="tag">${esc(c)}</span>`;
}
function heapTag(t) {   // more than the stock game's sound memory holds: needs the Bigger sound and object memory game mod
  if (t.needs_heap === 16 || t.needs_heap === undefined) return '';
  return t.needs_heap ? ` <span class="tag pcm" title="${(t.bytes / 1e6).toFixed(1)} MB: needs the Bigger sound and object memory game mod (Mod Loader) at ${t.needs_heap} MiB or more">needs ${t.needs_heap} MiB</span>`
    : ' <span class="tag" style="color:var(--danger);border-color:var(--danger)" title="Too large even with the Bigger sound and object memory game mod">too large</span>';
}
function renderEdit() {
  const d = M.cur;
  if (d && M.shown !== d.id) { M.shown = d.id; if (document.activeElement && document.activeElement.blur) document.activeElement.blur(); }
  if (M.openCue && (!d || M.openPack !== d.id)) closeTrackPanel();   // (the panel belongs to the pack it was opened in)
  $('mp-empty').classList.toggle('hidden', !!d);
  $('mp-form').classList.toggle('hidden', !d);
  if (!d) return;
  for (const [id, k] of [['mp-title', 'title'], ['mp-author', 'author'], ['mp-summary', 'summary']]) {
    if (document.activeElement !== $(id)) $(id).value = d[k] || '';
  }
  // (identity: details only, short form with a Copy button; the name is display text, the uuid is the key)
  $('mp-from').innerHTML = (d.converted_from ? `Converted from ${esc(d.converted_from)} · ` : '') +
    (d.uuid ? `Identity <code title="${esc(d.uuid)}">${esc(d.uuid.slice(0, 8))}</code> <button type="button" class="small" id="mp-uuid-copy">Copy</button>` : '') +
    (d.forked_from ? ` · copied from ${esc(d.forked_from.name || d.forked_from.uuid.slice(0, 8))}` : '');
  const cp = $('mp-uuid-copy');
  if (cp) cp.onclick = async () => {
    try { await navigator.clipboard.writeText(d.uuid); status('Identity copied: ' + d.uuid); } catch (err) { status('Could not copy: ' + d.uuid, true); }
  };
  $('mp-tracks').innerHTML = d.tracks.map((t, i) => `<tr data-i="${i}"><td class="n">${i + 1}</td>` +
    `<td><input data-k="title" value="${esc(t.title)}" maxlength="80">` +
    `<input data-k="ja" class="ja" lang="ja" value="${esc(jaTitle(t))}" maxlength="80" placeholder="Japanese title (optional)" title="Shown when the game runs in Japanese; without one the title above is shown"><div class="own muted small">${ownTitles(t)}</div></td><td class="cue">${esc(t.cue)}</td>` +
    `<td>${mmss(t.seconds)}</td><td>${codecTag(t)}${heapTag(t)} <span class="muted small">${t.source === 'library' ? (t.missing ? '<b class="mp-missing" title="No longer in your music library: import it again or take it out">missing</b>' : 'library') : t.source === 'rom' ? 'from ' + esc((d.rom || {}).name || 'a game') : 'came with the pack'}</span></td>` +
    `<td class="lv">${editSummary(t)} <button data-act="edit" class="small" title="Loop points and volume of this track in the pack (listen and test the loop)">${M.openCue === t.cue ? 'Close ▴' : 'Edit ▾'}</button></td>` +
    `<td class="acts"><button data-act="play" title="Listen" ${t.preview ? '' : 'disabled'}>▶</button>` +
    `<button data-act="up" title="Earlier" ${i ? '' : 'disabled'}>▲</button><button data-act="down" title="Later" ${i < d.tracks.length - 1 ? '' : 'disabled'}>▼</button>` +
    `<button data-act="rm" title="Take out of the pack">✕</button></td></tr>`).join('') ||
    '<tr><td colspan="7" class="muted small">No tracks yet: add some below.</td></tr>';
  placeTrackPanel();
  $('mp-warn').innerHTML = (d.warnings || []).map((w) => `<div>⚠ ${esc(w)}</div>`).join('');
  $('mp-export').disabled = !d.tracks.length;
  renderGame();
}
// ---------------------------------------------------------------- a game's tracks (soundtrack packs: hodlib/rommusic.py)
function renderGame() {
  const d = M.cur, roms = (M.state && M.state.roms) || [];
  const game = d && d.tracks.some((t) => t.source === 'rom'), own = d && d.tracks.some((t) => t.source !== 'rom');
  if (M.ownLocked !== !!game) {   // (only when it changes: the import box's own states stay otherwise)
    M.ownLocked = !!game;
    $('mp-own-box').classList.toggle('disabled-box', !!game);
    for (const el of $('mp-own-box').querySelectorAll('button,input,select')) el.disabled = !!game;
    if (!game) { renderEncoder(); renderXact(); renderFfmpeg(); }
  }
  $('mg-add').disabled = !!own;
  if (own) $('mg-msg').textContent = 'This pack holds your own tracks: a game\'s tracks go in a pack of their own (New pack).';
  const want = $('mg-known').value;
  $('mg-known').innerHTML = '<option value="">Games you chose before…</option>' +
    roms.map((r) => `<option value="${esc(r.path)}">${esc(r.name)}</option>`).join('');
  if ([...$('mg-known').options].some((o) => o.value === want)) $('mg-known').value = want;
  if (game && d.rom && !$('mg-path').value) {
    const r = roms.find((x) => x.code === d.rom.code);
    if (r) $('mg-path').value = r.path;
  }
}
async function openGame(path) {
  if (!path) return;
  $('mg-msg').textContent = 'Opening ' + path + '…';
  try {
    const r = await api('/api/musicpacks/rom_open', { path });
    M.game = r;
    $('mg-path').value = r.path;
    $('mg-game').textContent = r.name;
    $('mg-item').innerHTML = r.items.map((x, i) => `<option value="${i}">${esc(x.label)}</option>`).join('');
    $('mg-pick').classList.remove('hidden');
    $('mg-msg').textContent = `${r.items.length} to choose from. Listen, give it a title, then Add to pack (it is made here as each player's tools will make it: a few seconds).`;
    M.state.roms = (M.state.roms || []).filter((x) => x.code !== r.code).concat([{ code: r.code, name: r.name, path: r.path }]);
    renderGame();
  } catch (e) { $('mg-msg').textContent = e.message; }
}
$('mg-known').onchange = () => { if ($('mg-known').value) openGame($('mg-known').value); };
$('mg-open').onclick = () => openGame($('mg-path').value.trim());
$('mg-browse').onclick = async () => {
  try {
    const r = await api('/api/musicpacks/rom_browse', { initial: $('mg-path').value.trim() });
    if (r.path) openGame(r.path);
  } catch (e) { $('mg-msg').textContent = e.message; }
};
$('mg-listen').onclick = async () => {
  const x = M.game && M.game.items[+$('mg-item').value];
  if (!x) return;
  $('mg-msg').textContent = 'Making 30 seconds of it…';
  try {
    const r = await fetch('/api/musicpacks/rom_listen', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ path: M.game.path, source: x.source }) });
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || 'HTTP ' + r.status);
    const a = $('mp-audio');
    if (M.listenUrl) URL.revokeObjectURL(M.listenUrl);
    M.listenUrl = URL.createObjectURL(await r.blob());
    a.src = M.listenUrl; a.play().catch(() => {});
    $('mg-msg').textContent = 'Playing the first 30 seconds of ' + x.label;
  } catch (e) { $('mg-msg').textContent = e.message; }
};
$('mg-add').onclick = async () => {
  const x = M.game && M.game.items[+$('mg-item').value];
  if (!x || !M.cur) return;
  if (!(await save())) return;
  const [rate, channels] = $('mg-q').value.split(',').map(Number);
  $('mg-msg').textContent = `Making ${x.label} (its loop found and made seamless)…`; $('mg-add').disabled = true;
  try {
    const r = await api('/api/musicpacks/rom_add', { id: M.cur.id, path: M.game.path, source: x.source,
      title: $('mg-title').value.trim() || x.label.replace(/ \(.*$/, ''), loop: $('mg-loop').value, rate, channels });
    const t = r.draft.tracks[r.draft.tracks.length - 1];
    await load(r.draft.id);
    $('mg-title').value = '';
    $('mg-msg').textContent = `Added ${t.title}: ${mmss(t.seconds)}, ${t.loop ? 'loops' : 'plays once'}, ${(t.bytes / 1e6).toFixed(1)} MB in the game's sound memory`;
  } catch (e) { $('mg-msg').textContent = 'Not added: ' + e.message; } finally { renderGame(); }
};
// ---------------------------------------------------------------- a track's loop and volume, after import
function trackUrl(t) {   // its preview: the library's WAV (or MP3 of an XMA track), or the pack's own preview
  return t.source === 'library' ? `/music/${encodeURIComponent(t.cue)}.wav?v=${Date.now()}`
    : `/musicpack-preview/${M.cur.id}/${encodeURIComponent(t.cue)}.wav?v=${Date.now()}`;   // (the server sends the MP3 of an XMA track)
}
function editSummary(t) {
  const e = t.edit;
  if (!e) return '<span class="muted">as imported</span>';
  const loop = !e.loop ? 'no loop' : `loop ${e.loop_start_s == null ? '0:00' : mmss2(e.loop_start_s)}–${e.loop_end_s == null ? 'end' : mmss2(e.loop_end_s)}`;
  return `<span class="edited">${loop}${e.gain_db ? ` · ${e.gain_db > 0 ? '+' : ''}${e.gain_db} dB` : ''}</span>`;
}
const mmss2 = (s) => `${Math.floor(s / 60)}:${(s % 60).toFixed(1).padStart(4, '0')}`;
function trackPanel() {   // one panel, moved under whichever track is open
  if (M.tp) return M.tp;
  const el = document.createElement('div');
  el.innerHTML = `<div class="mp-tp-head small"><b class="mp-tp-title"></b><span class="mp-tp-info muted"></span>
      <label><input type="checkbox" class="mp-tp-loop" checked> loops</label></div>
    <div class="mp-tp-ed"></div>
    <div class="mp-tp-bar small">
      <label title="Louder or quieter in the game (the track's in-game volume: the audio itself is not changed)">Gain
        <input type="range" class="mp-tp-gain" min="-12" max="24" step="0.5" value="0">
        <input type="number" class="mp-tp-gain-n mu-num" min="-40" max="24" step="0.5" value="0"> dB</label>
      <span class="mp-tp-loud"></span><button class="mp-tp-match small" title="Set the gain so this track is about as loud in the game as the reference">Match the reference</button>
      <span class="grow"></span>
      <button class="mp-tp-reset small" title="Back to the loop and volume it was imported with">As imported</button>
      <button class="mp-tp-save small primary" title="Keep this loop and volume in the pack (used when it is exported)">Save</button>
      <button class="mp-tp-close small">Close</button>
    </div>`;
  const q = (c) => el.querySelector(c);
  M.tpEd = new LoopEditor(q('.mp-tp-ed'), { onChange: () => { if (M.tpReady) M.tpDirty = true; tpLoud(); } });
  q('.mp-tp-loop').addEventListener('change', () => { M.tpDirty = true; M.tpEd.setLooping(q('.mp-tp-loop').checked); });
  const gain = (db, from) => {
    db = Math.round(Math.max(-40, Math.min(M.tpInfo ? M.tpInfo.max_gain_db + (M.tpGain0 || 0) : 24, db)) * 2) / 2;
    q('.mp-tp-gain-n').value = db; if (from !== 'r') q('.mp-tp-gain').value = Math.max(-12, Math.min(24, db));
    if (M.tpReady && db !== M.tpGain) M.tpDirty = true;
    M.tpGain = db; M.tpEd.setGain(db + (M.tpCueRel || 0)); tpLoud();
  };
  M.tpSetGain = gain;
  q('.mp-tp-gain').addEventListener('input', () => gain(+q('.mp-tp-gain').value, 'r'));
  q('.mp-tp-gain-n').addEventListener('change', () => gain(parseFloat(q('.mp-tp-gain-n').value) || 0));
  q('.mp-tp-match').onclick = async () => {
    try {
      const st = M.tpEd.stats();
      if (!st) { status('Nothing to measure: this track has no preview loaded', true); return; }
      const ref = await M.ref.measure();
      if (!ref) { status('No reference: the game\'s own music is not found here', true); return; }
      gain(ref.rms - st.rms - (M.tpCueRel || 0));
    }
    catch (er) { status('No reference: ' + er.message, true); }
  };
  q('.mp-tp-close').onclick = () => openTrack(null);
  q('.mp-tp-reset').onclick = () => {
    const i = M.tpInfo; if (!i) return;
    M.tpAsImported = true;   // (Save without audio then takes the imported loop)
    M.tpDirty = true;
    q('.mp-tp-loop').checked = i.loop; M.tpEd.setLooping(i.loop);
    M.tpEd.anchor(); M.tpEd.ls = i.loop ? i.loop_start_s : 0; M.tpEd.le = i.loop ? Math.min(i.loop_end_s, M.tpEd.dur() || i.loop_end_s) : M.tpEd.dur();
    M.tpEd.changed(); gain(0);
  };
  q('.mp-tp-save').onclick = () => saveTrackEdit();
  el.className = 'mp-trackpanel';
  M.tp = el; M.tpq = q;
  return el;
}
function placeTrackPanel() {   // (after each redraw of the table: the panel goes back under its track)
  if (!M.openCue || !M.cur) return;
  const i = M.cur.tracks.findIndex((t) => t.cue === M.openCue);
  if (i < 0) { closeTrackPanel(); return; }
  const row = $('mp-tracks').querySelector(`tr[data-i="${i}"]`);
  const ed = document.createElement('tr'); ed.className = 'mp-ed-row';
  const td = document.createElement('td'); td.colSpan = 7; td.appendChild(trackPanel()); ed.appendChild(td);
  row.after(ed);
}
function closeTrackPanel() {
  M.tpTok = (M.tpTok || 0) + 1;   // (a load still running for it is not wanted any more)
  M.openCue = null; M.openPack = null; M.tpInfo = null; M.tpReady = false; M.tpDirty = false; M.tpAsImported = false;
  if (M.tpEd) M.tpEd.clear();
}
function panelLeaveOk() {   // (unsaved changes in a track's panel: asked before they go)
  return !(M.openCue && M.tpDirty) || confirm('The loop and volume changes of the open track are not saved (Save keeps them).\n\nGo on without them?');
}
async function openTrack(cue) {
  if (M.openCue && M.openCue !== cue && !panelLeaveOk()) return;   // (another track, or closing: unsaved changes asked about)
  closeTrackPanel();   // (nothing of the track open before stays: its loop could otherwise be saved into this one)
  const tok = M.tpTok;
  M.openCue = cue; M.openPack = cue && M.cur ? M.cur.id : null;
  renderEdit();
  if (!cue) return;
  let t = M.cur.tracks.find((x) => x.cue === cue);
  const q = M.tpq;
  q('.mp-tp-title').textContent = t.title;
  q('.mp-tp-info').textContent = 'reading…';
  try {
    const info = await api(`/api/musicpacks/track?id=${encodeURIComponent(M.cur.id)}&cue=${encodeURIComponent(cue)}`);
    if (tok !== M.tpTok) return;
    M.tpInfo = info;
    t = M.cur.tracks.find((x) => x.cue === cue) || t;   // (a reload meanwhile made new rows)
    if (t.source === 'library' && info.audio != null && info.audio !== t.audio) {   // (imported again since this page read it)
      if (t.edit) { t.edit_dropped = true; status(`${t.title} was imported again with other audio: its loop and volume in this pack were for the old one and are gone`, true); }
      delete t.edit;
      t.audio = info.audio; t.seconds = info.seconds; t.loop = info.loop;
      renderEdit();
    }
    const base = ((M.state.reference || [])[0] || {}).cue_db;
    M.tpCueRel = base == null ? 0 : info.cue_db - base;   // (its own in-game volume against the imports' / Chapter 1's)
    const e = t.edit;
    const loop = e ? e.loop : info.loop;
    q('.mp-tp-loop').checked = loop; M.tpEd.setLooping(loop);
    q('.mp-tp-info').textContent = `${info.codec} ${Math.round(info.rate / 100) / 10} kHz, ${mmss2(info.seconds)}` +
      (info.grid > 1 ? ' · XMA: loop points go to the nearest 128 samples (2.7 ms)' : '') +
      ` · in-game volume ${info.cue_db.toFixed(1)} dB`;
    M.tpGain0 = 0;
    M.tpSetGain(e ? e.gain_db || 0 : 0);
    if (!t.preview) {   // (no audio to show: its gain and the loops tick can still be set; its loop stays as it is)
      M.tpEd.clear(); M.tpEd.el.classList.remove('hidden');
      M.tpEd.msg('No preview to listen to (ffmpeg makes it: Get ffmpeg… in the import box). Its volume and whether it loops can be set; its loop points stay as they are.', true);
      M.tpReady = true; M.tpDirty = false;
      return;
    }
    const resp = await fetch(trackUrl(t));
    if (!resp.ok) throw new Error('its preview could not be loaded');
    const blob = await resp.blob();
    if (tok !== M.tpTok) return;
    const start = e ? (e.loop_start_s == null ? 0 : e.loop_start_s) : info.loop_start_s;
    const end = e ? e.loop_end_s : (info.loop ? info.loop_end_s : null);
    const file = new File([blob], t.cue + '.wav');
    await M.tpEd.load(file, () => fileData(file), { initLoop: { start, end } });
    if (tok !== M.tpTok) return;
    M.tpReady = true; M.tpDirty = false;
  } catch (er) {
    if (tok !== M.tpTok) return;
    q('.mp-tp-info').textContent = er.message;
    M.tpReady = !!M.tpInfo;   // (no audio: as for a track without a preview, its loop points stay)
  }
}
function tpLoud() {   // this track's loudness as heard in the game (its gain and in-game volume) beside the reference
  if (!M.tpq || !M.tpEd) return;
  const st = M.tpEd.stats(), ref = M.ref ? M.ref.current() : null, q = M.tpq;
  if (!st) { q('.mp-tp-loud').textContent = ''; return; }
  const rms = st.rms + (M.tpGain || 0) + (M.tpCueRel || 0);
  q('.mp-tp-loud').textContent = `In the game about ${rms.toFixed(1)} dB RMS` +
    (ref ? `; ${ref.label}: ${ref.rms.toFixed(1)} dB` : '');
}
function saveTrackEdit() {
  const t = M.cur && M.cur.tracks.find((x) => x.cue === M.openCue), info = M.tpInfo;
  if (!t || !info) return;
  if (!M.tpReady || M.tpEd.loading) { status('The track is still loading: wait for it', true); return; }
  let lp = M.tpEd.loop();
  if (!M.tpEd.buf) {   // (no audio was shown: the loop points stay what they are, only the loops tick and the gain change)
    const imported = { loop_start_s: info.loop_start_s, loop_end_s: info.loop ? info.loop_end_s : null };
    const k = M.tpAsImported || !t.edit ? imported : t.edit;
    lp = { loop: M.tpq('.mp-tp-loop').checked, loop_start: k.loop_start_s, loop_end: k.loop_end_s };
  }
  if (!lp.loop && M.tpEd.buf) {   // (loops off: the loop points shown are kept, for when loops is ticked again)
    const atEnd = M.tpEd.le > M.tpEd.dur() - 0.001;
    lp = { loop: false, loop_start: M.tpEd.ls < 0.001 ? null : +M.tpEd.ls.toFixed(6), loop_end: atEnd ? null : +M.tpEd.le.toFixed(6) };
  }
  const e = { loop: lp.loop, loop_start_s: lp.loop_start, loop_end_s: lp.loop_end, gain_db: M.tpGain || 0 };
  const same = e.loop === info.loop && !e.gain_db && (!e.loop || !info.loop || (Math.abs((e.loop_start_s || 0) - info.loop_start_s) < 0.003 &&
    Math.abs((e.loop_end_s == null ? info.seconds : e.loop_end_s) - info.loop_end_s) < 0.003));
  if (same) delete t.edit; else t.edit = e;
  t.edit_dropped = false;   // (set again, or left as imported: nothing more to say about the old edit)
  M.tpDirty = false;
  markDirty(); save();
  renderEdit();
  status(same ? `${t.title}: as imported` : `${t.title}: loop and volume saved (used when the pack is exported)`);
}
function markDirty() {   // (only the open pack is ever edited; leaveOk() makes sure no other pack is left unsaved)
  if (!M.cur) return;
  M.dirtyId = M.cur.id;
  M.dirtyPack = M.cur;
  M.edits = (M.edits || 0) + 1;
}
// A track's titles: `title` is what every language shows that has none of its own in `titles`.
const sameTitle = (a, b) => (a || '').trim() === (b || '').trim();
function jaTitle(t) { const ja = (t.titles || {}).ja || ''; return sameTitle(ja, t.title) ? '' : ja; }
function setJaTitle(t, text) {
  t.titles = { ...(t.titles || {}) };
  if (text.trim()) t.titles.ja = text; else delete t.titles.ja;
}
// (a language with a title of its own keeps it; English and the ones that showed the old title follow. `was`: the titles
// before this edit began, not before this keystroke: a title may read like another language's for a moment)
function setTitle(t, text, was) {
  t.titles = Object.fromEntries(Object.entries(was.titles).filter(([lang, own]) => lang !== 'en' && !sameTitle(own, was.title)));
  t.title = text;
}
// The titles of the languages that have no field: shown, so that nothing in the game differs from what the page says.
function ownTitles(t) {
  return Object.entries(t.titles || {}).filter(([lang, own]) => lang !== 'ja' && own && !sameTitle(own, t.title)).map(([lang, own]) =>
    `<span>${esc(lang.toUpperCase())}: ${esc(own)} <button data-act="untitle" data-lang="${esc(lang)}" class="small" title="Take this title out: the game shows the title above in this language too">✕</button></span>`).join(' ');
}
function scheduleSave() {
  clearTimeout(M.saveTimer);
  markDirty();
  M.saveTimer = setTimeout(() => save(), 400);
}
function saveBody(d) {
  return { id: d.id, draft: { title: d.title, author: d.author, summary: d.summary,
    tracks: d.tracks.map((t) => ({ cue: t.cue, title: t.title, titles: t.titles, source: t.source, audio: t.audio, edit: t.edit || null, edit_dropped: t.edit_dropped })) } };
}
// The save's reply: a track imported again meanwhile (in the Level Editor, say) is another sound, and what was set for
// the old one is gone. The page's copy follows, or every later save would send the old one again. -> what to say
function takeReplaced(sent, draft) {
  const gone = [];
  let reopen = false;
  for (const n of draft.tracks) {
    const s = sent.draft.tracks.find((x) => x.cue === n.cue), i = M.cur.tracks.findIndex((x) => x.cue === n.cue), t = M.cur.tracks[i];
    if (!s || !t || n.source !== 'library' || t.audio !== s.audio || n.audio === s.audio) continue;
    if (t.edit) gone.push(t.title);
    for (const k of ['audio', 'seconds', 'rate', 'channels', 'codec', 'loop', 'bytes', 'needs_heap', 'preview', 'missing', 'edit_dropped']) t[k] = n[k];
    delete t.edit;
    if (M.openCue === t.cue) { reopen = true; continue; }   // (its panel shows the old sound)
    const lv = $('mp-tracks').querySelector(`tr[data-i="${i}"] td.lv`);   // (only this cell: a title may be being typed)
    if (lv) lv.firstElementChild.outerHTML = editSummary(t);
  }
  if (reopen) { closeTrackPanel(); renderEdit(); }
  return gone.length ? `Saved, but ${gone.join(', ')} was imported again with other audio: its loop and volume in this pack were for the old one and are gone` : '';
}
async function save(closing) {   // -> true when nothing is left unsaved
  clearTimeout(M.saveTimer);
  M.saveTimer = null;
  if (closing) {   // (the page is closing: a request the browser finishes on its own)
    if (M.dirtyId && M.dirtyPack) fetch('/api/musicpacks/save', { method: 'POST', keepalive: true,
      headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(saveBody(M.dirtyPack)) }).catch(() => {});
    return true;
  }
  for (let tries = 0; tries < 4; tries++) {
    while (M.inflight) await M.inflight;   // (one save request at a time; then look again: it may have failed)
    const d = M.dirtyPack;
    if (!M.dirtyId || !d) return true;
    M.dirtyId = null;
    M.dirtyPack = null;
    let ok = true, gone = '';
    const sent = saveBody(d);
    M.inflight = api('/api/musicpacks/save', sent).then((r) => {
      if (M.cur && M.cur.id === r.draft.id) {
        gone = takeReplaced(sent, r.draft);
        M.cur.warnings = r.draft.warnings;
        renderList();
        $('mp-warn').innerHTML = (r.draft.warnings || []).map((w) => `<div>⚠ ${esc(w)}</div>`).join('');
      }
      M.lastError = null;
      status(gone || 'Saved', !!gone);
    }, (e) => {
      if (/no longer exists/.test(e.message)) { status('That pack no longer exists (deleted?): its changes are gone', true); return; }
      if (!M.dirtyId) { M.dirtyId = d.id; M.dirtyPack = d; }   // (kept: tried again with the next save)
      M.lastError = e.message;
      status('Not saved: ' + e.message, true);
      ok = false;
    }).finally(() => { M.inflight = null; });
    await M.inflight;
    if (!ok) return false;
  }
  if (M.dirtyId && !M.saveTimer) M.saveTimer = setTimeout(() => save(), 400);   // (still typing: saved shortly)
  return true;
}
async function leaveOk() {   // before the page leaves the open pack (another pack, a new one, a conversion)
  if (!panelLeaveOk()) return false;
  const dropPanel = () => { if (M.openCue) { closeTrackPanel(); renderEdit(); } };   // (chosen to go on without them)
  if (await save()) { dropPanel(); return true; }
  const name = (M.dirtyPack && M.dirtyPack.title) || 'this pack';
  if (!confirm(`The changes to "${name}" could not be saved (${M.lastError || 'see the bottom line'}).\n\nGo on and lose them?`)) return false;
  dropPanel();
  M.dirtyId = null; M.dirtyPack = null;
  M.cur = null;   // (the next load() takes the server's copy: the lost edits are not shown as if saved)
  renderList(); renderEdit();
  return true;
}

$('mp-drafts').addEventListener('click', async (e) => {
  const li = e.target.closest('li[data-id]');
  if (li && M.cur && li.dataset.id === M.cur.id) return;   // (already open)
  if (!li) return;
  if (!(await leaveOk())) return;
  try { await load(li.dataset.id); } catch (e) { status(e.message, true); }
});
$('mp-new').onclick = async () => {
  if (!(await leaveOk())) return;
  try { const r = await api('/api/musicpacks/new', { title: 'My music pack' }); await load(r.draft.id); $('mp-title').select(); }
  catch (e) { status(e.message, true); load().catch(() => {}); }
};
for (const [id, k] of [['mp-title', 'title'], ['mp-author', 'author'], ['mp-summary', 'summary']]) {
  $(id).addEventListener('input', () => { if (M.cur) { M.cur[k] = $(id).value; scheduleSave(); } });
}
$('mp-tracks').addEventListener('input', (e) => {
  const tr = e.target.closest('tr[data-i]');
  if (!tr || !M.cur) return;
  const t = M.cur.tracks[+tr.dataset.i];
  if (e.target.dataset.k === 'ja') setJaTitle(t, e.target.value);
  else {
    if (!M.titleWas || M.titleWas.t !== t) M.titleWas = { t, title: t.title, titles: { ...(t.titles || {}) } };
    setTitle(t, e.target.value, M.titleWas);
    tr.querySelector('.own').innerHTML = ownTitles(t);
  }
  scheduleSave();
});
$('mp-tracks').addEventListener('focusout', () => { M.titleWas = null; });   // (the next edit begins anew)
$('mp-tracks').addEventListener('click', async (e) => {
  const b = e.target.closest('button[data-act]'), tr = e.target.closest('tr[data-i]');
  if (!b || !tr || !M.cur) return;
  const i = +tr.dataset.i, ts = M.cur.tracks, t = ts[i];
  if (b.dataset.act === 'play') {
    $('mp-audio').src = trackUrl(t);
    $('mp-audio').play().catch(() => {});
    return;
  }
  if (b.dataset.act === 'untitle') { M.titleWas = null; t.titles = { ...t.titles }; delete t.titles[b.dataset.lang]; }
  if (b.dataset.act === 'edit') { await openTrack(M.openCue === t.cue ? null : t.cue); return; }
  if (b.dataset.act === 'up' && i > 0) [ts[i - 1], ts[i]] = [ts[i], ts[i - 1]];
  if (b.dataset.act === 'down' && i < ts.length - 1) [ts[i + 1], ts[i]] = [ts[i], ts[i + 1]];
  if (b.dataset.act === 'rm') {
    if (t.source === 'carried' && !confirm(`Take ${t.title} out? It came with a converted pack: to get it back, convert that pack again.`)) return;
    ts.splice(i, 1);
  }
  renderEdit(); renderList();
  markDirty();   // (an order change or a removal: saved straight away)
  await save();
});
$('mp-delete').onclick = async () => {
  const gone = M.cur;
  if (!gone || !confirm(`Delete the pack ${gone.title}? Exported .hodmusic files stay.`)) return;
  clearTimeout(M.saveTimer);
  M.saveTimer = null;
  while (M.inflight) await M.inflight;
  const pending = M.dirtyId === gone.id ? [M.dirtyId, M.dirtyPack] : null;
  if (pending) { M.dirtyId = null; M.dirtyPack = null; }   // (its edits go with it)
  try { await api('/api/musicpacks/delete', { id: gone.id }); }
  catch (e) { if (pending && !M.dirtyId) { [M.dirtyId, M.dirtyPack] = pending; M.saveTimer = setTimeout(() => save(), 400); } status(e.message, true); return; }
  if (M.cur === gone) { M.cur = null; if (M.openPack === gone.id) closeTrackPanel(); }   // (another pack picked meanwhile stays open)
  try { await load(); status('Deleted'); } catch (e) { status(e.message, true); }
};
$('mp-lib-add').onclick = async () => {
  const cue = $('mp-lib').value;
  if (!M.cur || !cue) return;
  const id = M.cur.id;   // (the pack it was asked for, even if another opens during the save)
  await save();
  try {
    const r = await api('/api/musicpacks/add_library', { id, cue });
    const t = r.draft.tracks.find((x) => x.cue === cue);
    if (M.cur && M.cur.id === r.draft.id && t && !M.cur.tracks.some((x) => x.cue === cue)) { M.cur.tracks.push(t); markDirty(); }
    await load(); status(`Added ${cue}`);
  }
  catch (e) { status(e.message, true); }
};
// The progress bar of a conversion: reading the file here, uploading it, then the editor's steps (one per track)
function progress(text, frac) {   // frac: 0..1, or null for "working" (no count known)
  clearTimeout(M.progressHide);
  if (text === null) { $('mp-progress').classList.add('hidden'); return; }
  $('mp-progress').classList.remove('hidden');
  $('mp-progress-text').textContent = text;
  $('mp-bar-fill').parentElement.classList.toggle('busy', frac === null);
  if (frac !== null) $('mp-bar-fill').style.width = Math.round(Math.max(0, Math.min(1, frac)) * 100) + '%';
}
function converting(on) { for (const id of ['mp-convert', 'mp-convert-dir']) { $(id).disabled = on; $(id).parentElement.classList.toggle('disabled', on); } }
function postWithProgress(path, body, label) {   // (fetch can't tell how far an upload is: XMLHttpRequest can)
  return new Promise((res, rej) => {
    const x = new XMLHttpRequest();
    x.open('POST', path);
    x.setRequestHeader('Content-Type', 'application/json');
    x.upload.onprogress = (e) => { if (e.lengthComputable) progress(`${label}: sending it to the editor (${Math.round(100 * e.loaded / e.total)}%)`, 0.1 + 0.4 * e.loaded / e.total); };
    x.onload = () => {
      let j = {};
      try { j = JSON.parse(x.responseText); } catch (e) { j = { error: 'HTTP ' + x.status }; }
      if (x.status >= 400 || j.error) rej(new Error(j.message || j.error || 'HTTP ' + x.status)); else res(j);
    };
    x.onerror = () => rej(new Error('the editor did not answer'));
    x.send(JSON.stringify(body));
  });
}
async function pollConvert(label, j) {   // -> the finished job (the editor's steps: reading the pack, each track)
  M.convPolling = true;
  try {
    while (j.state === 'running') {
      progress(`${label}: ${j.step}`, j.total ? 0.5 + 0.5 * j.done / j.total : null);
      await new Promise((ok) => setTimeout(ok, 400));
      j = (await api('/api/musicpacks/convert_job', {})).job;
    }
  } finally { M.convPolling = false; }
  if (j.state === 'error') throw new Error(j.error);
  if (j.state !== 'done' || !j.draft) throw new Error('the conversion stopped (was the editor restarted?)');
  progress(`${label}: done`, 1);
  return j;
}
async function convert(body, label) {
  if (!body.id && !(await leaveOk())) { progress(null); return; }   // (a new pack opens when it is done)
  status(`Converting ${label}…`);
  converting(true);
  try {
    const r = await postWithProgress('/api/musicpacks/convert', body, label);
    const j = await pollConvert(label, r.job);
    if ((M.openCue && M.tpDirty) || !(await leaveOk())) {   // (changes open in a track's panel are not thrown away)
      status(`Converted ${label}: it is in the pack list`); await load(); return;
    }
    await load(j.draft.id);
    status(`Converted ${label}: ${j.draft.tracks.length} tracks`);
  } catch (e) { status(`${label}: ${e.message}`, true); }
  finally { converting(false); M.progressHide = setTimeout(() => progress(null), 1500); }
}
async function readFiles(fs, label) {   // the picked file(s) as data: URLs, with the bar showing how far
  const total = fs.reduce((a, f) => a + f.size, 0) || 1;
  let done = 0;
  const out = [];
  for (const f of fs) {
    out.push(await new Promise((res, rej) => {
      const r = new FileReader();
      r.onprogress = (e) => progress(`${label}: reading the file (${Math.round(100 * (done + e.loaded) / total)}%)`, 0.1 * (done + e.loaded) / total);
      r.onload = () => { done += f.size; res(r.result); };
      r.onerror = () => rej(r.error);
      r.readAsDataURL(f);
    }));
  }
  return out;
}
$('mp-convert').onchange = async () => {
  const f = $('mp-convert').files[0];
  $('mp-convert').value = '';
  if (!f) return;
  if (f.size > 200 << 20) { status('That file is too large for a music pack', true); return; }
  progress(`${f.name}: reading the file`, 0);
  converting(true);   // (from the start: a second pick while this reads would only be refused)
  try { await convert({ filename: f.name, data: (await readFiles([f], f.name))[0] }, f.name); }
  catch (e) { status(`${f.name}: ${e.message}`, true); progress(null); }
  finally { converting(false); }
};
$('mp-convert-dir').onchange = async () => {
  const fs = [...$('mp-convert-dir').files];
  $('mp-convert-dir').value = '';
  if (!fs.length) return;
  const total = fs.reduce((a, f) => a + f.size, 0);
  if (total > 200 << 20) { status('That folder is too large for a music pack', true); return; }
  const name = (fs[0].webkitRelativePath || fs[0].name).split('/')[0];
  progress(`${name}: reading the folder`, 0);
  converting(true);
  try {
    const datas = await readFiles(fs, name);
    await convert({ name, files: fs.map((f, i) => ({ path: f.webkitRelativePath || f.name, data: datas[i] })) }, name);
  } catch (e) { status(`${name}: ${e.message}`, true); progress(null); }
  finally { converting(false); }
};
M.loopEd = new LoopEditor($('mu-loopedit'), { onChange: () => updateLoud() });
M.loopEd.setLooping($('mu-loop').checked);
$('mu-loop').addEventListener('change', () => M.loopEd.setLooping($('mu-loop').checked));
// Volume: the import's gain (heard in the preview, sent with the import) and the tab's master volume (listening only)
function gainDb() { const v = parseFloat($('mu-gain-n').value); return isFinite(v) ? Math.round(Math.max(-40, Math.min(40, v)) * 2) / 2 : 0; }
function setGain(db, from) {
  db = Math.round(Math.max(-40, Math.min(40, db)) * 2) / 2;
  $('mu-gain-n').value = db;   // (the box shows what is used)
  if (from !== 'r') $('mu-gain').value = Math.max(-12, Math.min(24, db));
  M.loopEd.setGain(db); updateLoud();
}
$('mu-gain').addEventListener('input', () => setGain(+$('mu-gain').value, 'r'));
$('mu-gain-n').addEventListener('change', () => setGain(gainDb(), 'n'));
$('mp-master').value = Math.round(LoopEditor.master() * 100);
$('mp-audio').volume = LoopEditor.master();
$('mp-audio').addEventListener('volumechange', () => {   // (the player's own volume control moves the master too)
  const v = $('mp-audio').volume;
  if (Math.abs(v - LoopEditor.master()) > 0.005) { LoopEditor.setMaster(v); $('mp-master').value = Math.round(v * 100); }
});
$('mp-master').addEventListener('input', () => { LoopEditor.setMaster(+$('mp-master').value / 100); $('mp-audio').volume = +$('mp-master').value / 100; });
$('mp-audio').addEventListener('play', () => LoopEditor.stopOthers($('mp-audio')));   // (stops the previews, keeps itself)
function updateLoud() {   // the picked file's loudness (with the gain) beside the game's own music, as heard in the game
  const st = M.loopEd.stats(), ref = M.ref ? M.ref.current() : null, g = gainDb();
  if (!st) { $('mu-loud').innerHTML = ''; return; }
  const rms = st.rms + g, peak = st.peak + g;
  let h = `<span>This track${g ? ` at ${g > 0 ? '+' : ''}${g} dB` : ''}: <b>${rms.toFixed(1)} dB</b> RMS, peak ${peak.toFixed(1)} dB.</span>`;
  if (ref) {
    const d = ref.rms - rms;
    h += ` <span>${esc(ref.label)} in the game: <b>${ref.rms.toFixed(1)} dB</b> RMS (${Math.abs(d) < 0.5 ? 'about the same' : `${Math.abs(d).toFixed(1)} dB ${d > 0 ? 'louder' : 'quieter'}`}).</span>`;
  }
  if (M.ref && M.ref.refs.length) h += ` <button id="mu-match" class="small" title="Set the gain so this track is about as loud as the reference (RMS over the whole track)">Match the reference</button>`;
  if (peak > 0.05) h += ` <span class="le-warn">Peaks go ${peak.toFixed(1)} dB over full scale: they will be clipped (lower the gain, or accept some clipping).</span>`;
  $('mu-loud').innerHTML = h;
}
$('mu-loud').addEventListener('click', async (e) => {
  if (e.target.id !== 'mu-match') return;
  try {
    const ref = await M.ref.measure(), st = M.loopEd.stats();
    if (ref && st) setGain(ref.rms - st.rms);
  } catch (er) { status('No reference: ' + er.message, true); }
});
api('/api/soundfonts').then((r) => {   // (MIDI files: as the level editor's import offers)
  const sfs = (r.soundfonts || []).filter((f) => f.installed);
  $('mu-sf').innerHTML = sfs.map((f) => `<option value="${esc(f.file)}">${esc(f.name)}</option>`).join('') +
    '<option value="synth">Built-in synth (no SoundFont)</option>';
  const f = $('mu-file').files[0];
  if (f && /\.midi?$/i.test(f.name)) previewFile(f, true);   // (picked before the list came: rendered as it will import)
}).catch(() => { $('mu-sf').innerHTML = '<option value="synth">Built-in synth</option>'; });
function previewFile(f, keepLoop) {   // (a MIDI file is rendered with the sound its import will use)
  const midi = /\.midi?$/i.test(f.name);
  M.loopEd.load(f, () => fileData(f), { soundfont: midi ? $('mu-sf').value : null, keepLoop: !!keepLoop })
    .catch((e) => status('No preview: ' + e.message, true)).finally(() => updateLoud());
}
$('mu-sf').addEventListener('change', () => { const f = $('mu-file').files[0]; if (f && /\.midi?$/i.test(f.name)) previewFile(f, true); });   // (same notes: the loop set stays)
$('mu-file').onchange = () => {
  const f = $('mu-file').files[0];
  if (f && (!$('mu-title').value || $('mu-title').value === M.autoTitle)) {   // (a title typed by hand stays)
    M.autoTitle = $('mu-title').value = f.name.replace(/\.[^.]+$/, '').replace(/[_-]+/g, ' ');
  }
  $('mu-sf').classList.toggle('hidden', !(f && /\.midi?$/i.test(f.name)));
  if (!f) { M.loopEd.clear(); updateLoud(); return; }
  if (f.size > 40 << 20) { M.loopEd.clear(); updateLoud(); $('mu-msg').textContent = 'Files up to 40 MB'; return; }
  previewFile(f);
};
function renderFfmpeg() {   // ffmpeg decodes MP3, OGG, FLAC, ... for imports (hodlib/ffmpegtools.py)
  const x = (M.state && M.state.ffmpeg) || { found: false }, j = x.job || {};
  if (j.state === 'running') {
    $('mu-ffmpeg').innerHTML = `<span>Getting ffmpeg: ${esc(j.step)}${j.total ? ` (${Math.round(100 * j.done / j.total)}%)` : ''}…</span>`;
    return;
  }
  $('mu-ffmpeg').innerHTML = x.found
    ? `<span class="muted">ffmpeg (MP3, OGG, FLAC… imports): ${esc(x.path)}</span>
       ${x.how === 'set' ? '<button id="mu-ff-forget" class="small">Forget</button>' : ''}`
    : `<span class="muted">ffmpeg, which reads MP3, OGG, FLAC, M4A and other files, is not set up (WAV and MIDI work without it).</span>
       <button id="mu-ff-get" class="small" title="Download ffmpeg ${esc((x.plan || {}).version || '')} (gyan.dev's essentials build, ${Math.round(((x.plan || {}).size || 0) / 1e6)} MB) from GitHub and unpack only ffmpeg.exe into the tools' folder; nothing is installed into Windows">Get ffmpeg…</button>
       <span class="muted">or give ffmpeg.exe (or its folder):</span>
       <input id="mu-ff-path" size="34" placeholder="C:\\...\\ffmpeg\\bin\\ffmpeg.exe" value="${esc(x.set || '')}">
       <button id="mu-ff-set" class="small">Use it</button>`;
  if (j.state === 'error' && !x.found) $('mu-ffmpeg').insertAdjacentHTML('beforeend', `<div class="mp-warn">Getting ffmpeg failed: ${esc(j.error)}</div>`);
}
async function pollFfmpeg() {
  const r = await api('/api/musicpacks/ffmpeg_job', {});
  M.state.ffmpeg = Object.assign({}, r.ffmpeg, { job: r.job, plan: (M.state.ffmpeg || {}).plan });
  renderFfmpeg();
  clearTimeout(M.ffPoll); M.ffPoll = null;
  if (r.job.state === 'running') M.ffPoll = setTimeout(() => { M.ffPoll = null; pollFfmpeg().catch(() => {}); }, 1000);
  else if (r.job.state === 'done') status('ffmpeg is ready: MP3, OGG, FLAC and other files can be imported');
}
$('mu-ffmpeg').addEventListener('click', async (e) => {
  if (!e.target.closest('button')) return;   // (a click in the path box must not redraw it)
  try {
    const x = M.state.ffmpeg || {};
    if (e.target.id === 'mu-ff-get') {
      const p = x.plan || {};
      if (!confirm(`Download ffmpeg from GitHub?\n\n${p.file} (${(p.size / 1e6).toFixed(0)} MB), ffmpeg ${p.version} by gyan.dev, from github.com/GyanD/codexffmpeg\n\n` +
        (p.steps || []).map((s) => '• ' + s).join('\n'))) return;
      await api('/api/musicpacks/ffmpeg_get', { agreed: true });
      await pollFfmpeg();
    }
    if (e.target.id === 'mu-ff-set' || e.target.id === 'mu-ff-forget') {
      const r = await api('/api/musicpacks/ffmpeg_path', { path: e.target.id === 'mu-ff-set' ? $('mu-ff-path').value : '' });
      M.state.ffmpeg = Object.assign({}, x, r.ffmpeg); renderFfmpeg();
    }
  } catch (er) { status(er.message, true); }
});
function renderEncoder() {
  const enc = (M.state && M.state.encoder) || { found: false };
  $('mu-xma-l').classList.toggle('hidden', !enc.found);
  const xma = enc.found && $('mu-xma').checked;
  $('mu-preset').classList.toggle('hidden', xma);
  $('mu-enc').innerHTML = enc.kind === 'xact'
    ? '<span class="muted">Imports with XMA ticked are encoded by XACT (XNA Game Studio 4.0): 48 kHz stereo, like the game\'s own music.</span>'
    : enc.found
    ? `<span class="muted">XMA encoder: ${esc(enc.path)}</span> <button id="mu-enc-forget" class="small">Forget</button>`
    : `<span class="muted">No XMA encoder yet: imports are uncompressed (PCM). Get XACT below (free, from Microsoft), or give the path of
       xma2encode.exe from Microsoft's Xbox 360 SDK:</span>
       <input id="mu-enc-path" placeholder="C:\\...\\xma2encode.exe" size="40"> <button id="mu-enc-set" class="small">Use it</button>`;
}
$('mu-enc').addEventListener('click', async (e) => {
  if (!e.target.closest('button')) return;   // (a click in the path box must not redraw it)
  try {
    if (e.target.id === 'mu-enc-set') { M.state.encoder = (await api('/api/musicpacks/encoder', { path: $('mu-enc-path').value })).encoder; }
    if (e.target.id === 'mu-enc-forget') { M.state.encoder = (await api('/api/musicpacks/encoder', { path: '' })).encoder; }
    renderEncoder();
  } catch (er) { $('mu-msg').textContent = er.message; }
});
$('mu-xma').onchange = renderEncoder;
function renderXact() {   // Microsoft's XACT (XNA Game Studio 4.0): found, set by hand, or fetched (hodlib/xnatools.py)
  const x = (M.state && M.state.xact) || { found: false }, j = x.job || {};
  if (j.state === 'running') {
    $('mx-xact').innerHTML = `<span>Getting XACT: ${esc(j.step)}${j.total ? ` (${Math.round(100 * j.done / j.total)}%)` : ''}…</span>`;
    return;
  }
  $('mx-xact').innerHTML = x.found
    ? `<span class="muted">XACT (XNA Game Studio 4.0): ${esc(x.folder)}</span>
       <button id="mx-xact-open" class="small" ${x.gui ? '' : 'disabled'} title="XACT's own window: build a track for Xbox 360 with an XMA compression preset, then import its .xwb below">Open XACT</button>
       ${x.how === 'set' ? '<button id="mx-xact-forget" class="small">Forget</button>' : ''}`
    : `<span class="muted">XACT, Microsoft's tool that makes XMA tracks, is not set up.</span>
       <button id="mx-xact-get" class="small" title="Download XNA Game Studio 4.0 Refresh from Microsoft (41 MB) and unpack only XACT into the tools' folder; nothing is installed into Windows">Get XACT from Microsoft…</button>
       <span class="muted">or give the folder that has XactBld3.exe:</span>
       <input id="mx-xact-path" size="34" placeholder="C:\\...\\XNA Game Studio\\v4.0\\Tools" value="${esc(x.set || '')}">
       <button id="mx-xact-set" class="small">Use it</button>`;
  if (j.state === 'error' && !x.found) $('mx-xact').insertAdjacentHTML('beforeend', `<div class="mp-warn">Getting XACT failed: ${esc(j.error)}</div>`);
}
async function pollXact() {
  const r = await api('/api/musicpacks/xact_job', {});
  M.state.xact = Object.assign({}, r.xact, { job: r.job, plan: (M.state.xact || {}).plan });
  if (r.encoder) M.state.encoder = r.encoder;
  renderXact(); renderEncoder();
  clearTimeout(M.xactPoll); M.xactPoll = null;
  if (r.job.state === 'running') M.xactPoll = setTimeout(() => { M.xactPoll = null; pollXact().catch(() => {}); }, 1000);
  else if (r.job.state === 'done') status('XACT is ready: Open XACT to build XMA tracks');
}
$('mx-xact').addEventListener('click', async (e) => {
  try {
    const x = M.state.xact || {};
    if (e.target.id === 'mx-xact-get') {
      const p = x.plan || {};
      if (!confirm(`Download from Microsoft?\n\n${p.file} (${(p.size / 1e6).toFixed(1)} MB), XNA Game Studio 4.0 Refresh, from download.microsoft.com\n\n` +
        (p.steps || []).map((s) => '• ' + s).join('\n'))) return;
      await api('/api/musicpacks/xact_get', { agreed: true });
      await pollXact();
    }
    if (e.target.id === 'mx-xact-set' || e.target.id === 'mx-xact-forget') {
      const r = await api('/api/musicpacks/xact_path', { path: e.target.id === 'mx-xact-set' ? $('mx-xact-path').value : '' });
      M.state.xact = Object.assign({}, x, r.xact); M.state.encoder = r.encoder; renderXact(); renderEncoder();
    }
    if (e.target.id === 'mx-xact-open') { await api('/api/musicpacks/xact_open', {}); status('XACT is opening (its own window)'); }
  } catch (er) { status(er.message, true); }
});
async function importTo(path, body, label) {   // a library import, then the track goes into this pack
  const id = body.id;   // (the pack it was started on, whichever is open when it ends)
  let r;
  try { r = await api(path, body); } catch (er) {
    if (er.code !== 'exists' || !confirm('A track with this title is already in your library. Replace it?')) throw er;
    r = await api(path, Object.assign(body, { overwrite: true }));
  }
  if (!r.draft && !r.warning) {   // (a PCM import: the library route doesn't add to the pack itself)
    r.draft = (await api('/api/musicpacks/add_library', { id, cue: r.track.cue }).catch((e) => {
      if (!/already in this pack/.test(e.message)) r.warning = 'it is in your music library, but could not go into this pack (' + e.message + ')';
      return { draft: null };
    })).draft;
  }
  // The server put the track into the pack: the page's copy takes it too before any pending edit is saved
  // (a save sends the whole track list, which would drop it).
  if (r.draft && M.cur && M.cur.id === r.draft.id) {   // (only the imported track, never one removed meanwhile)
    const t = r.draft.tracks.find((x) => x.cue.toLowerCase() === r.track.cue.toLowerCase());
    if (t && !M.cur.tracks.some((x) => x.cue.toLowerCase() === t.cue.toLowerCase())) { M.cur.tracks.push(t); markDirty(); }
  }
  const same = (t) => t.cue.toLowerCase() === r.track.cue.toLowerCase();
  const before = M.cur && M.cur.id === id && M.cur.tracks.find(same), edited = !!(before && before.edit);
  if (M.openCue && same({ cue: M.openCue })) closeTrackPanel();   // (it shows the track that was replaced)
  await save();
  await load(M.cur ? M.cur.id : id);
  if (edited) {   // (its loop and volume edit in this pack: said, as it goes over the loop just set in the import box)
    const now = M.cur && M.cur.id === id && M.cur.tracks.find(same);
    const say = now && now.edit ? 'the same audio, so the loop and volume set for it in this pack stay (Edit changes them)'
      : 'the loop and volume set in this pack were for the old audio and are gone';
    r.warning = (r.warning ? r.warning + '; ' : '') + say;
  }
  $('mu-msg').textContent = `${label} ${r.track.title}: ${mmss(r.track.seconds)}` + (r.track.warning ? ' — ' + r.track.warning : '') +
    (r.warning ? ' — ' + r.warning : '');
}
$('mu-import').onclick = async () => {
  const f = $('mu-file').files[0];
  if (!M.cur) return;
  if (!f) { $('mu-msg').textContent = 'Choose a file first'; return; }
  if (f.size > 40 << 20) { $('mu-msg').textContent = 'Files up to 40 MB'; return; }
  if (M.loopEd.loading) { $('mu-msg').textContent = 'The preview is still loading: wait for it (its loop points are what gets imported)'; return; }
  await save();
  const xma = M.state.encoder && M.state.encoder.found && $('mu-xma').checked;
  const lp = M.loopEd.loop();   // (the loop points set in the preview; null: the whole track)
  const body = { id: M.cur.id, filename: f.name, title: $('mu-title').value.trim(), preset: $('mu-preset').value,
    loop: $('mu-loop').checked, loop_start: lp.loop_start, loop_end: lp.loop_end, volume_db: gainDb(),
    soundfont: /\.midi?$/i.test(f.name) ? $('mu-sf').value : null };
  $('mu-msg').textContent = xma ? 'Encoding to XMA…' : 'Converting…'; $('mu-import').disabled = true;
  try {
    body.data = await fileData(f);
    await importTo(xma ? '/api/musicpacks/encode' : '/api/music/import', body, xma ? 'Encoded (XMA)' : 'Imported (PCM)');
    if ($('mu-file').files[0] === f) {   // (a file picked while this imported stays)
      $('mu-file').value = ''; $('mu-title').value = ''; M.loopEd.clear(); updateLoud(); $('mu-sf').classList.add('hidden');
    }
  } catch (er) { $('mu-msg').textContent = 'Import failed: ' + er.message; } finally { $('mu-import').disabled = false; }
};
$('mx-file').onchange = async () => {
  const f = $('mx-file').files[0];
  $('mx-file').value = '';
  if (!f || !M.cur) return;
  if (f.size > 64 << 20) { $('mu-msg').textContent = 'That file is too large for a music track'; return; }
  await save();
  $('mu-msg').textContent = `Importing ${f.name}…`;
  try {
    await importTo('/api/musicpacks/import_xma', { id: M.cur.id, filename: f.name, title: $('mx-title').value.trim(),
      loop: $('mx-loop').checked, data: await fileData(f) }, 'Imported (XMA)');
    $('mx-title').value = '';
  } catch (er) { $('mu-msg').textContent = `${f.name}: ${er.message}`; }
};
$('mp-export').onclick = async () => {
  if (!M.cur) return;
  if (!(await save())) { $('mp-export-msg').textContent = 'Not exported: the latest changes could not be saved (see the bottom line).'; return; }
  $('mp-export-msg').textContent = 'Exporting…';
  try {
    const r = await api('/api/musicpacks/export', { id: M.cur.id });
    $('mp-export-msg').innerHTML = `Wrote <a href="${esc(r.url)}">${esc(r.file)}</a> (${r.tracks} tracks, ${r.bytes < 1e5 ? (r.bytes / 1e3).toFixed(1) + ' KB: what to take from the game, no audio' : (r.bytes / 1e6).toFixed(1) + ' MB'}): ` +
      'add it to the Mod Loader (Music packs → Add…) to install it. Installed already? The game keeps the old copy ' +
      'until you click Update beside the pack in the Mod Loader.';
    await load();
  } catch (e) { $('mp-export-msg').textContent = 'Export failed: ' + e.message; }
};
window.addEventListener('pagehide', () => { if (M.dirtyId) save(true); });
window.addEventListener('beforeunload', (e) => { if (M.dirtyId || M.inflight || (M.openCue && M.tpDirty)) { e.preventDefault(); e.returnValue = ''; } });

(async function init() {
  try {
    const r = await api('/api/music');
    $('mu-preset').innerHTML = Object.entries(PRESET_NAMES).map(([k, n]) =>
      `<option value="${k}" ${k === 'standard' ? 'selected' : ''}>${n} — up to ~${r.presets[k]} s</option>`).join('');
    await load();
    if (!M.cur && M.state.drafts.length) { M.cur = M.state.drafts[0]; renderList(); renderEdit(); }
  } catch (e) { status(e.message, true); }
})();
