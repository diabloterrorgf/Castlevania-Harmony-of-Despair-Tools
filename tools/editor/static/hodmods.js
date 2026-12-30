'use strict';
// The HoD Mods tab: a read-only look inside a .hodmod. Everything is fetched with GET (the API never writes), except
// "Open file…", which sends the chosen file's bytes to be held in memory.
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s == null ? '' : s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const S = { vsrc: '', extSel: false, ext: null, src: '', origin: '', files: [], sel: '', selDir: false, mods: [], dirty: false, defaultDir: '' };
// Opened from the Mod Loader's 🔍 button (?ro=1) the tab only reads; opened itself it edits a draft: a copy in memory that
// "Save as…" writes to a new .hodmod (the mod it came from is never changed).
const RO = new URLSearchParams(location.search).get('ro') === '1';
async function post(path, body) {
  const r = await fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-HoD-Loader': '1' }, body: JSON.stringify(body || {}) });
  const j = await r.json().catch(() => ({ error: 'unreadable answer' }));
  if (j.error) throw new Error(j.error);
  return j;
}
function say(text, cls) {
  const m = $('hv-msg');
  m.textContent = text || '';
  m.className = 'hv-msg' + (text ? ' ' + (cls || '') : ' hidden');
}
function setDirty(v) { S.dirty = v; $('hv-dirty').textContent = v ? '● unsaved changes' : ''; }
const isDraft = () => S.src.startsWith('d:');
const draftId = () => S.src.slice(2);

function size(n) { return n < 1024 ? n + ' B' : n < 1048576 ? (n / 1024).toFixed(1) + ' KiB' : (n / 1048576).toFixed(1) + ' MiB'; }
async function api(path) {
  const r = await fetch(path, { cache: 'no-store' });
  const j = await r.json().catch(() => ({ error: 'unreadable answer' }));
  if (j.error) throw new Error(j.error);
  return j;
}
const q = (o) => Object.entries(o).map(([k, v]) => k + '=' + encodeURIComponent(v)).join('&');

// ---------------------------------------------------------------- the highlighter (small, local, no libraries)
const KW = {
  lua: 'and break do else elseif end false for function goto if in local nil not or repeat return then true until while self',
  c: 'auto break case char const continue default do double else enum extern float for goto if inline int long register return short signed sizeof static struct switch typedef union unsigned void volatile while bool true false NULL uint8_t uint16_t uint32_t uint64_t int8_t int16_t int32_t int64_t size_t class namespace template public private new delete nullptr',
  python: 'False None True and as assert async await break class continue def del elif else except finally for from global if import in is lambda nonlocal not or pass raise return try while with yield self',
  js: 'async await break case catch class const continue default delete do else export extends false finally for function if import in instanceof let new null return super switch this throw true try typeof undefined var void while yield',
  wat: 'module func param result local global memory table data elem type import export start call call_indirect block loop if else end br br_if br_table return unreachable nop drop select i32 i64 f32 f64 mut',
  json: 'true false null',
  markup: 'true false yes no on off none null',
};
const SETS = {};
for (const k in KW) SETS[k] = new Set(KW[k].split(' '));
const RULES = {
  lua: [['com', /--\[(=*)\[[\s\S]*?\]\1\]|--[^\n]*/y], ['str', /\[(=*)\[[\s\S]*?\]\1\]|"(?:\\[\s\S]|[^"\\\n])*"|'(?:\\[\s\S]|[^'\\\n])*'/y], ['num', /0[xX][0-9a-fA-F]+|\d+\.?\d*(?:[eE][+-]?\d+)?/y], ['id', /[A-Za-z_]\w*/y]],
  c: [['com', /\/\*[\s\S]*?\*\/|\/\/[^\n]*/y], ['pre', /^[ \t]*#[^\n]*/my], ['str', /"(?:\\[\s\S]|[^"\\\n])*"|'(?:\\[\s\S]|[^'\\\n])*'/y], ['num', /0[xX][0-9a-fA-F]+[uUlL]*|\d+\.?\d*(?:[eE][+-]?\d+)?[fFuUlL]*/y], ['id', /[A-Za-z_]\w*/y]],
  python: [['com', /#[^\n]*/y], ['str', /"""[\s\S]*?"""|'''[\s\S]*?'''|"(?:\\[\s\S]|[^"\\\n])*"|'(?:\\[\s\S]|[^'\\\n])*'/y], ['num', /0[xX][0-9a-fA-F]+|\d+\.?\d*(?:[eE][+-]?\d+)?/y], ['id', /[A-Za-z_]\w*/y]],
  js: [['com', /\/\*[\s\S]*?\*\/|\/\/[^\n]*/y], ['str', /`(?:\\[\s\S]|[^`\\])*`|"(?:\\[\s\S]|[^"\\\n])*"|'(?:\\[\s\S]|[^'\\\n])*'/y], ['num', /0[xX][0-9a-fA-F]+|\d+\.?\d*(?:[eE][+-]?\d+)?/y], ['id', /[A-Za-z_$][\w$]*/y]],
  wat: [['com', /\(;[\s\S]*?;\)|;;[^\n]*/y], ['str', /"(?:\\[\s\S]|[^"\\\n])*"/y], ['key', /\$[\w.$!#%&'*+\-/:<=>?@\\^`|~]+/y], ['num', /[-+]?(?:0[xX][0-9a-fA-F_.pP+-]+|\d[\d_]*\.?\d*(?:[eE][+-]?\d+)?)/y], ['id', /[A-Za-z_][\w.]*/y]],
  json: [['key', /"(?:\\[\s\S]|[^"\\\n])*"(?=\s*:)/y], ['str', /"(?:\\[\s\S]|[^"\\\n])*"/y], ['num', /-?\d+\.?\d*(?:[eE][+-]?\d+)?/y], ['id', /[A-Za-z_]\w*/y]],
  xml: [['com', /<!--[\s\S]*?-->/y], ['pre', /<[!?][^>]*>/y], ['tag', /<\/?[A-Za-z][\w:.-]*|\/?>/y], ['key', /[A-Za-z_:][\w:.-]*(?=\s*=)/y], ['str', /"[^"]*"|'[^']*'/y]],
  // the .hodmod markup and plain notes: comment lines, key: value / key = value, quoted text, numbers
  markup: [['com', /(?:^[ \t]*)(?:#|\/\/|;)[^\n]*/my], ['key', /^[ \t]*[A-Za-z_][\w. -]{0,40}?(?=\s*[:=])/my], ['str', /"(?:\\[\s\S]|[^"\\\n])*"/y], ['num', /-?0[xX][0-9a-fA-F]+|-?\d+\.?\d*/y], ['id', /[A-Za-z_]\w*/y]],
  plain: [],
};
function highlight(text, lang) {
  const rules = RULES[lang] || [];
  if (!rules.length || text.length > 400000) return esc(text);
  const kws = SETS[lang], out = [];
  let i = 0, plainFrom = 0;
  const flush = (to) => { if (to > plainFrom) out.push(esc(text.slice(plainFrom, to))); };
  while (i < text.length) {
    let hit = null;
    for (const [cls, re] of rules) {
      re.lastIndex = i;
      const m = re.exec(text);
      if (m && m.index === i && m[0].length) { hit = [cls, m[0]]; break; }
    }
    if (!hit) { i++; continue; }
    let [cls, s] = hit;
    if (cls === 'id') { if (kws && kws.has(s)) cls = 'kw'; else { i += s.length; continue; } }
    flush(i);
    out.push('<span class="t-' + cls + '">' + esc(s) + '</span>');
    i += s.length; plainFrom = i;
  }
  flush(text.length);
  return out.join('');
}
function codeHtml(text, lang) {
  const lines = highlight(text, lang).split('\n');
  return lines.map((l, n) => '<span class="ln">' + (n + 1) + '</span>' + l).join('\n');
}

// ---------------------------------------------------------------- the file tree
function buildTree(files, strip) {
  const root = { kids: new Map(), size: 0, n: 0 };
  for (const f of files) {
    let node = root;
    const parts = (strip ? f.name.slice(strip.length) : f.name).split('/');
    node.size += f.size; node.n++;
    parts.forEach((p, i) => {
      if (!node.kids.has(p)) node.kids.set(p, { name: p, kids: new Map(), size: 0, n: 0 });
      node = node.kids.get(p);
      node.size += f.size; node.n++;
      if (i === parts.length - 1) node.file = f;
    });
  }
  return root;
}
function renderTree(filter) {
  treeInto($('hv-tree'), S.files, filter, false, '');
  renderExt(filter);
}
// One tree of files into a container. prefix: the folder the names start with (the outside groups: "res"); ext: files
// outside the .hodmod, shown with the same viewers and never edited.
function treeInto(hold, files, filter, ext, prefix) {
  const root = buildTree(files, prefix ? prefix + '/' : ''), f = (filter || '').toLowerCase();
  hold.innerHTML = '';
  const walk = (node, into, path) => {
    const items = [...node.kids.values()].sort((a, b) => (!!a.file - !!b.file) || a.name.localeCompare(b.name));
    for (const k of items) {
      const full = path ? path + '/' + k.name : k.name;
      if (k.file) {
        if (f && !full.toLowerCase().includes(f)) continue;
        const row = document.createElement('div');
        row.className = 'row' + (S.sel === full && S.extSel === ext ? ' sel' : '');
        row.dataset.name = full; row.setAttribute('role', 'treeitem');
        row.innerHTML = '<span>' + icon(full) + '</span><span class="nm" title="' + esc(full) + '">' + esc(k.name) + '</span><span class="sz">' + size(k.file.size) + '</span>';
        row.onclick = () => { S.selDir = false; openFile(full, 0, ext); };
        into.appendChild(row);
      } else {
        const wrap = document.createElement('div');
        const row = document.createElement('div');
        row.className = 'row dir' + (S.sel === full && S.selDir && S.extSel === ext ? ' sel' : ''); row.dataset.dir = full; row.setAttribute('role', 'treeitem');
        row.innerHTML = '<span>📁</span><span class="nm">' + esc(k.name) + '</span><span class="sz">' + k.n + ' file' + (k.n === 1 ? '' : 's') + ' · ' + size(k.size) + '</span>';
        const kids = document.createElement('div'); kids.className = 'kids';
        walk(k, kids, full);
        if (f && !kids.children.length) continue;
        row.onclick = () => {
          kids.classList.toggle('hidden');
          S.sel = full; S.selDir = true; S.extSel = ext;
          document.querySelectorAll('#hv-tree .row.sel, #hv-ext .row.sel').forEach((r) => r.classList.remove('sel'));
          row.classList.add('sel');
        };
        wrap.append(row, kids); into.appendChild(wrap);
      }
    }
  };
  walk(root, hold, prefix);
  if (!hold.children.length && !ext) hold.innerHTML = '<div class="muted small" style="padding:8px">No files.</div>';
}
// "Outside the mod": what the Mod Loader built for this mod (resources, feature data, the package in the game), read-only.
function modKey() { const m = S.meta || {}; return m.uuid || m.id || ''; }
function renderExt(filter) {
  const hold = $('hv-ext'), d = S.ext;
  hold.innerHTML = '';
  if (!d) return;
  const head = document.createElement('div');
  head.className = 'hv-exthead';
  head.innerHTML = '<b>Outside the mod (its folder)</b><div class="muted small">Made by the Mod Loader at Start; rebuilt from the mod and your game files. Read-only, also here in the editor.</div>';
  hold.appendChild(head);
  if (!d.built) {
    hold.insertAdjacentHTML('beforeend', '<div class="muted small" id="hv-extnone" style="padding:6px 8px">Not built yet: press Start in the Mod Loader once.</div>');
    return;
  }
  for (const g of d.groups) {
    if (!g.files.length) continue;
    const box = document.createElement('div');
    box.className = 'hv-extgroup';
    box.innerHTML = '<div class="hv-extlabel" title="' + esc(g.note) + '">📦 ' + esc(g.label) + ' <span class="muted small">' + g.files.length + ' file' + (g.files.length === 1 ? '' : 's') + ' · ' + size(g.bytes) + '</span></div>';
    const kids = document.createElement('div');
    box.appendChild(kids);
    treeInto(kids, g.files, filter, true, g.key);
    if (!filter || kids.children.length) hold.appendChild(box);
  }
  if (d.truncated) hold.insertAdjacentHTML('beforeend', '<div class="muted small" style="padding:6px 8px">Only the first files are listed.</div>');
}
async function loadExt() {
  S.ext = null;
  const key = modKey(), src = S.src;
  if (key) {
    let d = null;
    try { d = await api('/api/modview/external?' + q({ mod: key })); } catch (e) { d = null; }
    if (src !== S.src || key !== modKey()) return;   // (another mod was opened meanwhile)
    S.ext = d;
  }
  renderExt($('hv-filter').value);
}
function icon(n) {
  const e = n.slice(n.lastIndexOf('.')).toLowerCase();
  if (['.png', '.jpg', '.jpeg', '.gif', '.bmp', '.webp', '.dds'].includes(e)) return '🖼';
  if (['.wav', '.ogg', '.mp3', '.xma', '.xwb', '.wma', '.flac', '.mid'].includes(e)) return '🔊';
  if (['.opd'].includes(e)) return '🖼';
  if (['.lua', '.c', '.h', '.cpp', '.wat', '.py', '.js'].includes(e)) return '📜';
  if (['.json', '.txt', '.md', '.xml', '.html', '.cfg', '.ini', '.def'].includes(e)) return '📄';
  return '▫';
}

// ---------------------------------------------------------------- one file
// Typed text goes into the draft before anything leaves its file or uses the draft ("Keep changes" pressed or not).
async function flushText() {
  if (S.flush) await S.flush();
}
async function openFile(name, offset, ext) {
  try { await flushText(); } catch (e) {   // (a hodmod.json with a mistake is not taken)
    if (!confirm('The text you edited could not be kept: ' + e.message + '\n\nLeave the file and lose that text?')) return;
    S.flush = null;
  }
  S.sel = name; S.selDir = false; S.extSel = !!ext;
  S.vsrc = ext ? 'x:' + modKey() : S.src;
  document.querySelectorAll('#hv-tree .row.sel, #hv-ext .row.sel').forEach((r) => r.classList.remove('sel'));
  document.querySelectorAll(ext ? '#hv-ext .row' : '#hv-tree .row').forEach((r) => { if (r.dataset.name === name) r.classList.add('sel'); });
  const body = $('hv-body'), bar = $('hv-bar');
  bar.textContent = name + ' …';
  body.innerHTML = '';
  try {
    const v = await api('/api/modview/file?' + q({ src: S.vsrc, name, offset: offset || 0 }));
    if (S.sel !== name || S.extSel !== !!ext) return;
    bar.innerHTML = '<b>' + esc(name) + '</b><span>' + size(v.size) + (v.packed !== v.size ? ' (' + size(v.packed) + ' packed)' : '') + '</span><span>' + esc(v.kind) + '</span>' + (ext ? '<span class="muted">made by the Mod Loader · read-only</span>' : '');
    show(v, body, bar);
  } catch (e) { bar.textContent = name; body.innerHTML = '<div class="err">' + esc(e.message) + '</div>'; }
}
function show(v, body, bar) {
  S.flush = null;
  clearTimeout(S.timer);
  const raw = '/api/modview/raw?' + q({ src: S.vsrc, name: v.name });
  if (v.kind === 'text') {
    if (v.truncated) bar.insertAdjacentHTML('beforeend', '<span class="muted">first ' + size(v.text.length) + ' shown</span>');
    bar.insertAdjacentHTML('beforeend', '<span>' + esc(v.lang) + '</span>');
    if (!RO && !S.extSel && isDraft() && v.editable) { editText(v, body, bar); return; }
    body.innerHTML = '<pre class="code">' + codeHtml(v.text, v.lang) + '</pre>';
  } else if (v.kind === 'image' || v.kind === 'dds') {
    const url = v.kind === 'dds' ? '/api/modview/image?' + q({ src: S.vsrc, name: v.name }) : raw;
    body.innerHTML = '<div class="hv-media"><img alt="' + esc(v.name) + '" src="' + url + '"><div class="muted small" id="hv-dim"></div>' +
      '<label class="small"><input type="checkbox" id="hv-smooth"> smooth scaling</label></div>';
    const img = body.querySelector('img');
    img.onload = () => { $('hv-dim').textContent = img.naturalWidth + ' × ' + img.naturalHeight + ' pixels'; };
    img.onerror = () => { body.innerHTML = '<div class="err">This picture can\'t be drawn here.</div>'; };
    $('hv-smooth').onchange = (e) => img.classList.toggle('fit', e.target.checked);
  } else if (v.kind === 'audio' || v.kind === 'audio-convert') {
    const url = v.kind === 'audio' ? raw : '/api/modview/audio?' + q({ src: S.vsrc, name: v.name });
    body.innerHTML = '<div class="hv-media"><audio controls preload="none" src="' + url + '"></audio><div class="muted small" id="hv-aerr">' +
      (v.kind === 'audio-convert' ? 'A game sound format: converted to WAV with ffmpeg when you press play.' : '') + '</div></div>' + hexBlock(v);
    body.querySelector('audio').onerror = async () => {
      let m = 'This sound can\'t be played.';
      try { const r = await fetch(url); if (!r.ok) m = (await r.json()).error || m; } catch (e) { /* keep the text */ }
      $('hv-aerr').textContent = m;
    };
    wireHex(v);
  } else if (v.kind === 'opd' && v.sprite && v.sprite.frames) {
    showSprite(v, body);
  } else if (v.kind === 'wavebank' && v.tracks) {
    showBank(v, body);
  } else {
    let head = '';
    if (v.note) head += '<div class="muted small" style="padding:10px 16px">' + esc(v.note) + '</div>';
    if (v.info) head += '<dl class="hv-info">' + Object.entries(v.info).map(([k, x]) => '<dt>' + esc(k) + '</dt><dd>' + esc(typeof x === 'object' ? JSON.stringify(x) : x) + '</dd>').join('') + '</dl>';
    body.innerHTML = head + hexBlock(v);
    wireHex(v);
  }
}
// A sprite file (.opd): its frames drawn from the mod's own pages and palette (the game's, where the mod has none).
function showSprite(v, body) {
  const sp = v.sprite, url = (frame, anim) => '/api/modview/opdframe?' + q(Object.assign({ src: S.vsrc, name: v.name, frame }, anim == null ? {} : { anim }));
  const shown = Math.min(sp.frames, 96);
  const note = sp.missing.length ? '<div class="muted small">Not found in the mod or in the game: ' + sp.missing.map(esc).join(', ') + '. Those parts are not drawn.</div>' : '';
  body.innerHTML = '<div class="hv-media"><div class="hv-spr-bar small">' +
    '<select id="sp-anim" aria-label="Animation"><option value="">All frames</option>' + sp.anims.map((a, i) => '<option value="' + i + '">' + esc(a.name || ('animation ' + i)) + ' (' + a.keys.length + ')</option>').join('') + '</select>' +
    ' <button type="button" id="sp-play" disabled>▶ Play</button> <label>Zoom <select id="sp-zoom">' + [1, 2, 3, 4, 6, 8].map((z) => '<option' + (z === 3 ? ' selected' : '') + '>' + z + '</option>').join('') + '</select></label>' +
    ' <span id="sp-info" class="muted"></span></div>' +
    '<div class="hv-stage"><img id="sp-stage" alt="sprite frame"></div>' + note +
    '<div class="hv-thumbs">' + Array.from({ length: shown }, (_, i) => '<button type="button" class="thumb" data-f="' + i + '" title="Frame ' + i + '"><img loading="lazy" alt="frame ' + i + '" src="' + url(i) + '"><span>' + i + '</span></button>').join('') + '</div>' +
    (sp.frames > shown ? '<div class="muted small">The first ' + shown + ' of ' + sp.frames + ' frames are shown.</div>' : '') + '</div>' +
    '<dl class="hv-info">' + Object.entries(v.info || {}).map(([k, x]) => '<dt>' + esc(k) + '</dt><dd>' + esc(typeof x === 'object' ? JSON.stringify(x) : x) + '</dd>').join('') + '</dl>' + hexBlock(v);
  const stage = $('sp-stage'), zoom = () => Number($('sp-zoom').value) || 3;
  const fit = () => { if (stage.naturalWidth) { stage.style.width = stage.naturalWidth * zoom() + 'px'; } };
  stage.onload = () => { fit(); $('sp-info').textContent = stage.naturalWidth + ' × ' + stage.naturalHeight + ' px'; };
  const showFrame = (f, anim) => { stage.src = url(f, anim); };
  $('sp-zoom').onchange = fit;
  body.querySelectorAll('.thumb').forEach((b) => { b.onclick = () => { stopPlay(); showFrame(Number(b.dataset.f)); }; });
  let playing = false;
  const stopPlay = () => { playing = false; clearTimeout(S.timer); $('sp-play').textContent = '▶ Play'; };
  const step = (a, i) => {
    if (!playing) return;
    const k = sp.anims[a].keys[i % sp.anims[a].keys.length];
    showFrame(k[0], a);
    S.timer = setTimeout(() => step(a, i + 1), Math.max(30, (k[1] || 6) * 1000 / 60));
  };
  $('sp-anim').onchange = () => {
    stopPlay();
    const a = $('sp-anim').value;
    $('sp-play').disabled = a === '';
    if (a !== '' && sp.anims[a].keys.length) showFrame(sp.anims[a].keys[0][0], Number(a));
  };
  $('sp-play').onclick = () => {
    if (playing) { stopPlay(); return; }
    const a = Number($('sp-anim').value);
    playing = true; $('sp-play').textContent = '⏸ Pause'; step(a, 0);
  };
  if (sp.frames) showFrame(0);
}
// A wave bank (.xwb): a list of its tracks, each played by converting that one entry (XMA through ffmpeg) when asked.
function showBank(v, body) {
  const rows = v.tracks.map((t) => '<tr><td>' + t.index + '</td><td>' + esc(t.format) + '</td><td>' + t.seconds + ' s' + (t.loops ? ' ↻' : '') + '</td><td>' + size(t.bytes) +
    '</td><td><button type="button" data-t="' + t.index + '">▶ Play</button></td></tr>').join('');
  body.innerHTML = '<div class="hv-media"><div class="muted small">A sound bank: ' + v.tracks.length + ' track' + (v.tracks.length === 1 ? '' : 's') +
    '. Playing converts one track to WAV with ffmpeg.</div><audio id="bk-audio" controls></audio><div class="muted small" id="hv-aerr"></div>' +
    '<table class="hv-table"><tr><th>#</th><th>Format</th><th>Length</th><th>Size</th><th></th></tr>' + rows + '</table></div>' + hexBlock(v);
  const au = $('bk-audio');
  au.onerror = async () => {
    let m = 'This track can\'t be played.';
    try { const r = await fetch(au.src); if (!r.ok) m = (await r.json()).error || m; } catch (e) { /* keep the text */ }
    $('hv-aerr').textContent = m;
  };
  body.querySelectorAll('button[data-t]').forEach((b) => {
    b.onclick = () => { $('hv-aerr').textContent = ''; au.src = '/api/modview/audio?' + q({ src: S.vsrc, name: v.name, track: b.dataset.t }); au.play().catch(() => {}); };
  });
  wireHex(v);
}
function hexBlock(v) {
  if (!v.hex && v.hex !== '') return '';
  return '<div class="hv-bar small"><button id="hv-prev"' + (v.offset ? '' : ' disabled') + '>◀ Previous</button><span>offset ' + v.offset.toString(16).padStart(8, '0') + ' of ' + v.size.toString(16) + '</span>' +
    '<button id="hv-next"' + (v.has_more ? '' : ' disabled') + '>Next ▶</button></div><pre class="hex">' + esc(v.hex) + '</pre>';
}
function wireHex(v) {
  const p = $('hv-prev'), n = $('hv-next');
  if (p) p.onclick = () => openFile(v.name, Math.max(0, v.offset - v.page), S.extSel);
  if (n) n.onclick = () => openFile(v.name, v.offset + v.page, S.extSel);
}

// ---------------------------------------------------------------- one mod
function metaHtml(m, bytes, nfiles) {
  if (!m.valid) return '<div class="name">Not a game mod</div><div class="muted wide">This zip has no readable hodmod.json (its files are listed anyway).</div>';
  const row = (k, v) => v ? '<div><span class="muted">' + k + ':</span> ' + v + '</div>' : '';
  return '<div class="name">' + esc(m.title || m.id) + ' <span class="muted small">' + esc(m.id) + (m.version !== '' ? ' · version ' + esc(m.version) : '') + '</span></div>' +
    row('Author', esc(m.author)) + row('Format', esc(m.format)) + row('Online', esc(m.online)) +
    row('Size', nfiles + ' files, ' + size(bytes)) + row('UUID', esc(m.uuid)) +
    (m.made_with ? row('Made with', esc(m.made_with.tool + ' ' + (m.made_with.version || ''))) : '') +
    (m.summary ? '<div class="wide">' + esc(m.summary) + '</div>' : '') +
    (m.warning ? '<div class="wide warn">⚠ ' + esc(m.warning) + '</div>' : '') +
    (m.kinds.length ? '<div class="wide"><span class="muted">Kinds (what it needs):</span> ' + m.kinds.map((k) => '<span class="tag">' + esc(k) + '</span>').join('') + '</div>' : '') +
    (m.changes.length ? '<div class="wide"><span class="muted">Changes:</span> ' + m.changes.map((k) => '<span class="tag">' + esc(k) + '</span>').join('') + '</div>' : '');
}
async function openMod(src, file, fresh) {
  if (S.dirty && !confirm('This draft has changes that are not saved. Open another mod and lose them?')) return false;
  say('');
  if (isDraft() && !RO) post('/api/modview/edit/discard', { id: draftId() }).catch(() => {});
  S.origin = src;
  if (!RO && !src.startsWith('d:')) {   // (the tab edits a copy: the mod itself is never changed)
    try { src = (await post('/api/modview/edit/open', { src })).src; } catch (e) { $('hv-body').innerHTML = '<div class="err">' + esc(e.message) + '</div>'; return false; }
  }
  S.src = src; setDirty(!!fresh); S.flush = null;
  $('hv-editlink').classList.toggle('hidden', !RO);
  if (RO) {   // (by the mod's UUID, its identity, when the list knows it; else by its source)
    const m = (S.mods || []).find((x) => x.src === S.origin);
    $('hv-editlink').href = '/hodmods?mod=' + encodeURIComponent((m && m.uuid) || S.origin);
  }
  await loadMod(file);
  return true;
}
async function loadMod(file) {
  S.sel = ''; S.selDir = false; S.extSel = false; S.ext = null;
  $('hv-body').innerHTML = ''; $('hv-bar').textContent = 'Reading…';
  try {
    const d = await api('/api/modview/mod?' + q({ src: S.src }));
    S.files = d.files; S.meta = d.meta;
    $('hv-meta').innerHTML = metaHtml(d.meta, d.bytes, d.files.length);
    $('hv-meta').classList.remove('hidden');
    $('hv-filter').value = '';
    renderTree('');
    loadExt();
    $('hv-bar').textContent = 'Pick a file on the left.';
    const first = file && d.files.some((f) => f.name === file) ? file : (d.files.some((f) => f.name === 'hodmod.json') ? 'hodmod.json' : '');
    if (first) openFile(first);
  } catch (e) {
    S.files = []; renderTree('');
    $('hv-meta').classList.add('hidden');
    $('hv-bar').textContent = '';
    $('hv-body').innerHTML = '<div class="err">' + esc(e.message) + '</div>';
  }
}

// ---------------------------------------------------------------- editing (the draft; never the mod it came from)
async function refresh() {   // the draft's file list and header again, the open file left as it is
  const d = await api('/api/modview/mod?' + q({ src: S.src }));
  S.files = d.files; S.meta = d.meta;
  $('hv-meta').innerHTML = metaHtml(d.meta, d.bytes, d.files.length);
  $('hv-meta').classList.remove('hidden');
  renderTree($('hv-filter').value);
}
async function edited(openName) {   // after a change: the list again, the draft marked, a file opened
  setDirty(true);
  await refresh();
  if (openName) openFile(openName);
}
async function putFile(name, text, base64) {
  const r = await post('/api/modview/edit/put', base64 != null ? { id: draftId(), name, data: base64 } : { id: draftId(), name, text });
  await edited(null);
  return r;
}
const onScreen = () => ($('hv-bar').querySelector('b') || {}).textContent || '';   // (the open file: a folder may be what is picked, S.sel)
async function removePath(path) {
  const inside = (n) => n === path || n.startsWith(path + '/'), open = onScreen();
  await post('/api/modview/edit/delete', { id: draftId(), name: path });
  if (inside(S.sel) || inside(open)) {
    if (open && !inside(open)) { S.sel = open; S.selDir = false; }   // (that file stays, with what was typed in it)
    else { S.flush = null; S.sel = ''; $('hv-body').innerHTML = ''; $('hv-bar').textContent = 'Removed from the draft.'; }
  }
  await edited(null);
}
async function renamePath(from, to) {
  await flushText();
  const open = onScreen();
  await post('/api/modview/edit/rename', { id: draftId(), from, to });
  const moved = S.sel === from ? to : S.sel.startsWith(from + '/') ? to + S.sel.slice(from.length) : '';
  S.sel = moved;
  // (the open file under its new name: what is typed next must not go to the old one)
  await edited(open === from || open.startsWith(from + '/') ? to + open.slice(from.length) : null);
}
function toBase64(buf) {
  let bin = '';
  for (let i = 0; i < buf.length; i += 32768) bin += String.fromCharCode.apply(null, buf.subarray(i, i + 32768));
  return btoa(bin);
}
const folderOfSel = () => S.sel && !S.extSel ? (S.selDir ? S.sel : S.sel.includes('/') ? S.sel.slice(0, S.sel.lastIndexOf('/')) : '') : '';
const guard = (fn) => async (...a) => { try { await fn(...a); } catch (e) { say(e.message, 'bad'); } };

function editText(v, body, bar) {
  body.innerHTML = '<div class="hv-edit"><div class="hv-gutter" aria-hidden="true"></div><pre class="code" aria-hidden="true"></pre>' +
    '<textarea spellcheck="false" aria-label="' + esc(v.name) + '"></textarea></div>';
  const ta = body.querySelector('textarea'), pre = body.querySelector('pre'), gut = body.querySelector('.hv-gutter');
  ta.value = v.text;
  let timer = 0, changed = false, shown = 0;
  const numbers = () => {   // (line numbers beside the text, as the read-only view's; redrawn only when the count changes)
    const n = ta.value.split('\n').length;
    if (n !== shown) { shown = n; gut.textContent = Array.from({ length: n }, (_, i) => i + 1).join('\n') + '\n'; }
    gut.scrollTop = ta.scrollTop;
  };
  const paint = () => { pre.innerHTML = highlight(ta.value, v.lang) + '\n'; pre.scrollTop = ta.scrollTop; pre.scrollLeft = ta.scrollLeft; numbers(); };
  const btn = document.createElement('button');
  btn.type = 'button'; btn.id = 'hv-apply'; btn.textContent = 'Keep changes'; btn.disabled = true;
  btn.title = 'Put the edited text in the draft (Ctrl+S). Nothing is written to a file until Save as…';
  bar.appendChild(btn);
  const keep = async () => {
    if (!changed) return;
    const text = ta.value;
    await putFile(v.name, text);
    if (ta.value !== text) return;   // (typed on meanwhile)
    changed = false; btn.disabled = true; bar.querySelector('.edmark')?.remove();
  };
  S.flush = keep;
  const apply = guard(async () => { if (changed) { await keep(); say(''); } });
  btn.onclick = apply;
  ta.addEventListener('input', () => {
    clearTimeout(timer); timer = setTimeout(paint, 60);
    if (!changed) { changed = true; setDirty(true); btn.disabled = false; bar.insertAdjacentHTML('beforeend', '<span class="edmark muted">● edited</span>'); }
  });
  ta.addEventListener('scroll', () => { pre.scrollTop = ta.scrollTop; pre.scrollLeft = ta.scrollLeft; gut.scrollTop = ta.scrollTop; });
  ta.addEventListener('keydown', (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') { e.preventDefault(); apply(); }
    else if (e.key === 'Tab' && !e.shiftKey) {
      e.preventDefault();
      const s = ta.selectionStart;
      ta.setRangeText('  ', s, ta.selectionEnd, 'end');
      ta.dispatchEvent(new Event('input'));
    }
  });
  paint();
}

function fillDetails() {
  const m = S.meta || {};
  $('d-title').value = m.title || ''; $('d-id').value = m.id || ''; $('d-version').value = m.version === '' ? 1 : m.version;
  $('d-author').value = m.author || ''; $('d-summary').value = m.summary || '';
}

async function doCheck() {
  await flushText();
  const r = await post('/api/modview/edit/check', { id: draftId() });
  say(r.ok ? 'The Mod Loader would accept this mod' + (r.warnings.length ? '.\n• ' + r.warnings.join('\n• ') : '.') : 'The Mod Loader would refuse this mod:\n' + r.error, r.ok ? 'good' : 'bad');
  return r;
}
async function doSave(path) {
  if (path == null) {
    path = prompt('Save the mod as a .hodmod file. A name alone goes in:\n' + S.defaultDir + '\nA file you replace is kept as a backup. The tools\' own mods folder and the Mod Loader\'s added mods are never written.',
      (S.meta && S.meta.id ? S.meta.id : 'my-mod') + '.hodmod');
    if (path == null) return null;
  }
  await flushText();
  const r = await post('/api/modview/edit/save', { id: draftId(), path });
  setDirty(false);
  say('Saved ' + r.path + ' (' + size(r.bytes) + ')' + (r.backup ? '\nThe file it replaced is kept as ' + r.backup : '') +
    (r.warnings.length ? '\n• ' + r.warnings.join('\n• ') : '') + '\nTo play with it: Mod Loader → Mods → Add…', 'good');
  return r;
}

function wireEditing() {
  const tools = [$('hv-edit-tools'), $('hv-treetools')];
  if (RO) { tools.forEach((t) => t.classList.add('hidden')); return; }
  $('hv-new').onclick = guard(async () => {
    if (S.dirty && !confirm('This draft has changes that are not saved. Start a new mod and lose them?')) return;
    S.dirty = false;
    const d = await post('/api/modview/edit/new', { template: $('hv-tpl').value });
    S.dirty = false;
    await openMod(d.src, 'hodmod.json', true);
  });
  $('hv-check').onclick = guard(async () => { if (!isDraft()) { say('Open a mod first.'); return; } await doCheck(); });
  $('hv-save').onclick = guard(async () => { if (!isDraft()) { say('Open a mod first.'); return; } await doSave(); });
  $('t-file').onclick = guard(async () => {
    if (!isDraft()) return;
    if (S.extSel) S.sel = '';   // (a file outside the mod is no place in the draft)
    const f = folderOfSel(), name = prompt('Name of the new file' + (f ? ' (in ' + f + ')' : '') + ':', (f ? f + '/' : 'files/behaviour/') + 'new.lua');
    if (!name) return;
    await putFile(name, '');
    S.selDir = false; S.sel = name;
    openFile(name);
  });
  $('t-add').onchange = guard(async (e) => {
    const list = [...e.target.files];
    e.target.value = '';
    if (!isDraft() || !list.length) return;
    const f = folderOfSel() || 'files';   // (folderOfSel is '' for an outside selection)
    await flushText();   // (typed text goes in first: the added file may be the open one, newer)
    for (const file of list) {
      const buf = new Uint8Array(await file.arrayBuffer());
      await post('/api/modview/edit/put', { id: draftId(), name: f + '/' + file.name, data: toBase64(buf) });
    }
    await edited(f + '/' + list[list.length - 1].name);
  });
  $('t-rename').onclick = guard(async () => {
    if (!isDraft() || !S.sel || S.extSel) { say(S.extSel ? 'Files outside the mod are read-only.' : 'Pick a file or folder first.'); return; }
    const to = prompt('New name or place for ' + S.sel + ':', S.sel);
    if (to && to !== S.sel) await renamePath(S.sel, to);
  });
  $('t-del').onclick = guard(async () => {
    if (!isDraft() || !S.sel || S.extSel) { say(S.extSel ? 'Files outside the mod are read-only.' : 'Pick a file or folder first.'); return; }
    if (confirm('Remove ' + S.sel + (S.selDir ? ' and everything in it' : '') + ' from the draft? (The mod it came from stays as it is.)')) await removePath(S.sel);
  });
  $('hv-meta').addEventListener('dblclick', () => { if (isDraft()) { fillDetails(); $('hv-details').classList.toggle('hidden'); } });
  $('hv-details').onsubmit = guard(async (e) => {
    e.preventDefault();
    await flushText();
    await post('/api/modview/edit/meta', { id: draftId(), title: $('d-title').value, mod_id: $('d-id').value.trim(), version: $('d-version').value, author: $('d-author').value, summary: $('d-summary').value });
    await edited(onScreen() === 'hodmod.json' ? 'hodmod.json' : null);
    $('hv-details').classList.add('hidden');
  });
  $('d-cancel').onclick = () => $('hv-details').classList.add('hidden');
  window.addEventListener('beforeunload', (e) => { if (S.dirty) { e.preventDefault(); e.returnValue = ''; } });
  api('/api/modview/templates').then((t) => {
    S.defaultDir = t.default_dir;
    $('hv-tpl').innerHTML = t.templates.map((x) => '<option value="' + esc(x.id) + '" title="' + esc(x.summary) + '">' + esc(x.title) + '</option>').join('');
  }).catch(() => {});
}

async function init() {
  fetch('/api/index', { cache: 'no-store' }).then((r) => { if (!r.ok) throw 0; }).catch(() => { $('hv-home').textContent = 'Mod Loader'; });
  $('hv-home').textContent = 'Level editor';
  wireEditing();
  try {
    S.mods = (await api('/api/modview/list')).mods;
  } catch (e) { S.mods = []; }
  const sel = $('hv-pick');
  for (const m of S.mods) {
    const o = document.createElement('option');
    o.value = m.src; o.textContent = (m.title || m.name) + (m.version !== '' ? ' (v' + m.version + ')' : '') + (m.where === 'built in' ? '' : ' — added');
    sel.appendChild(o);
  }
  sel.onchange = () => { if (sel.value) openMod(sel.value); };
  $('hv-filter').oninput = (e) => renderTree(e.target.value);
  $('hv-file').onchange = async (e) => {
    const f = e.target.files[0];
    e.target.value = '';
    if (!f) return;
    $('hv-bar').textContent = 'Reading ' + f.name + '…';
    try {
      const buf = new Uint8Array(await f.arrayBuffer());
      let bin = '';
      for (let i = 0; i < buf.length; i += 32768) bin += String.fromCharCode.apply(null, buf.subarray(i, i + 32768));
      const r = await fetch('/api/modview/upload', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-HoD-Loader': '1' }, body: JSON.stringify({ name: f.name, data: btoa(bin) }) });
      const j = await r.json();
      if (j.error) throw new Error(j.error);
      const o = document.createElement('option');
      o.value = j.src; o.textContent = j.name + ' (opened file)';
      sel.appendChild(o); sel.value = j.src;
      openMod(j.src);
    } catch (err) { $('hv-body').innerHTML = '<div class="err">' + esc(err.message) + '</div>'; }
  };
  const p = new URLSearchParams(location.search), want = p.get('mod');
  if (want) {
    const u = want.replace(/[{}]/g, '').toLowerCase();   // (?mod=<uuid> is the normal link; src, id or file name still work)
    const hit = S.mods.find((m) => (m.uuid && m.uuid.toLowerCase() === u)) ||
                S.mods.find((m) => m.src === want || m.id === want || m.name === want);
    const src = hit ? hit.src : want;
    if (hit) sel.value = hit.src;
    openMod(src, p.get('file') || '');
  }
}
init();
