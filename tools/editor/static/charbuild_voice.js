'use strict';
// Build a Character: the Voice section (T-charmods-voice): the parts file's "voice" {"from", "lines", "own", "select",
// "extra"} (tools/charhost/charvoice.py): a whole voice from one character, single lines from others or silent, own
// recordings, the voice on Character Select, and extra lines for the character's own moves ("own:<NAME>" cues). A line may
// say who hears it (a source's "heard": "near" or "everywhere"; none: as usual for that line, hostparts.near_line).
//   CharVoice.mount({frame: () => frame, chars: () => [{key, name, voiced}], change: () => {}});
//   .refresh() (the frame may have changed); .value() -> the parts' voice or null; .set(a loaded parts file's voice);
//   .extras() -> the extra lines' names
// The lines to pick from come from /api/charbuild/voice (the player's own game files).
window.CharVoice = (function () {
  // (rows: lines [{line, src}], extra [{name, src}]; src: {from, line}, {own} or null)
  const V = {opt: null, from: undefined, lines: [], own: [], select: null, extra: [], views: {}, v: null, key: null, err: ''};
  const $ = id => document.getElementById(id);
  const esc = s => String(s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
  const RATE = 32000, SECONDS = 8, TOTAL = 60, MAX = 32;
  const LINE = /^[A-Z][A-Z0-9_]{0,15}$/, OWN = /^[a-z][a-z0-9_]{0,23}$/, TAKEN = /^(SELECT|(ATK|DAM|OUT)\d+)$/;
  const WORDS = [['ATK', 'Attack'], ['DAM', 'Hurt'], ['OUT', 'Death'], ['RECOVER', 'Recover'], ['PROVOC', 'Taunt'],
    ['CONDITION', 'Low health'], ['FINISH', 'Finish'], ['WAZA', 'Skill'], ['START_WAZA', 'Team skill, start'],
    ['ANSWER_WAZA', 'Team skill, answer'], ['WARP', 'Warp'], ['REVIV_FROM', 'Revived by'], ['REVIV_TO', 'Revives'],
    ['REVIVE_FROM', 'Revived by'], ['REVIVE_TO', 'Revives'], ['CHAT_', 'Chat'], ['SONG', 'Song'], ['SELECT', 'Character Select']];
  function label(n) {
    const w = WORDS.find(([k]) => n.startsWith(k) && /^\d*$/.test(n.slice(k.length)));
    return w ? w[1] + (n.slice(w[0].length) ? ' ' + parseInt(n.slice(w[0].length), 10) : '') + ' (' + n + ')' : n;
  }
  const opts = (list, v) => list.map(([k, t]) => '<option value="' + esc(k) + '"' + (k === v ? ' selected' : '') + '>' + esc(t) + '</option>').join('');
  const voiced = () => V.opt.chars().filter(c => c.voiced);
  const plays = () => !!V.opt.frame().plays_voices;
  const asks = n => !V.v || V.v.lines.includes(n);
  const info = t => { $('cb-voice-msg').textContent = t || ''; };
  const changed = () => { draw(); if (V.opt.change) V.opt.change(); };

  // a source's two pickers; none: the empty choice's words (null: there is none)
  function source(s, at, none) {
    const who = s ? (s.own ? 'own:' + s.own : s.from) : '';
    const list = (none === null ? [] : [['', none]]).concat(voiced().map(c => [c.key, c.name]), V.own.map(o => ['own:' + o.name, 'recording: ' + o.name]));
    const lines = s && s.from ? ((V.v && V.v.donors[s.from]) || [s.line]) : [];
    return '<select data-vo="' + at + '" data-f="who">' + opts(list, who) + '</select>' + (s && s.from ? ' <select data-vo="' + at + '" data-f="line">' +
      opts((lines.includes(s.line) ? lines : [s.line].concat(lines)).map(n => [n, label(n)]), s.line) + '</select>' : '');
  }
  // who hears a line: the tick shows what counts now. everybody: the usual without a choice (null: not known without the game)
  const usual = at => at.startsWith('extra.') ? false : V.v ? V.v.everybody.includes(V.lines[+at.slice(6)].line) : null;
  function hears(at, s) {
    if (!s) return '';
    const all = usual(at), on = s.heard ? s.heard === 'everywhere' : !!all;
    return '<label title="Off: it gets quieter with the distance, as the game\'s own voices do. On: every player hears it at full volume, wherever they are on the map.">' +
      '<input type="checkbox" data-vo="' + at + '" data-f="far"' + (on ? ' checked' : '') + (all === null ? ' disabled' : '') + '> Heard everywhere</label>' +
      (s.heard || all === null ? '' : ' <span class="muted">(' + (on ? 'as usual' : 'fades, as usual') + ')</span>');
  }
  function src(at) { return at === 'select' ? V.select : V[at.split('.')[0]][+at.split('.')[1]].src; }
  function setSrc(at, s) { if (at === 'select') V.select = s; else V[at.split('.')[0]][+at.split('.')[1]].src = s; }
  function firstLine(from, want) {   // (the same line of the new character when it has one, else its first)
    const l = (V.v && V.v.donors[from]) || [];
    return l.includes(want) ? want : l[0] || want;
  }

  function draw() {
    const f = V.opt.frame(), list = voiced().map(c => [c.key, c.name]);
    $('cb-voice').innerHTML = opts(plays() ? list.concat([['', "the frame's own"]]) : [['', 'none']].concat(list), V.from || '');
    $('cb-voice-info').textContent = plays() ? '' : f.name + ' has no voices of its own: the character\'s script speaks when it attacks, is hurt or dies';
    const free = V.v ? V.v.lines.filter(n => !V.lines.some(r => r.line === n)) : [];
    $('cb-vo-lines').innerHTML = V.lines.map((r, i) => '<tr><td' + (asks(r.line) ? '' : ' class="bad" title="This frame never plays this line: it is left out"') + '>' + esc(label(r.line)) +
      (asks(r.line) ? '' : ' (not on this frame)') + '</td><td>' + source(r.src, 'lines.' + i, 'silent') + '</td><td>' + hears('lines.' + i, r.src) + '</td><td><button type="button" data-vo-del="lines.' + i + '">Remove</button></td></tr>').join('');
    $('cb-vo-line').innerHTML = opts(free.map(n => [n, label(n)]));
    $('cb-vo-add').disabled = !free.length;
    $('cb-vo-own').innerHTML = V.own.map((o, i) => '<li>' + esc(o.name) + ' <span class="muted">' + o.secs.toFixed(1) + ' s</span> <button type="button" data-vo-play="' + i +
      '">Play</button> <button type="button" data-vo-del="own.' + i + '">Remove</button></li>').join('');
    $('cb-vo-select').innerHTML = source(V.select, 'select', plays() ? 'silent (as now)' : 'silent');
    $('cb-vo-extra').innerHTML = V.extra.map((r, i) => '<tr><td>' + esc(r.name) + '</td><td>' + source(r.src, 'extra.' + i, null) +
      '</td><td>' + hears('extra.' + i, r.src) + '</td><td><button type="button" data-vo-del="extra.' + i + '">Remove</button></td></tr>').join('');
  }

  function onChange(e) {
    const at = e.target.dataset.vo;
    if (!at) return;
    const s = src(at), v = e.target.value, heard = s && s.heard ? {heard: s.heard} : {};   // (another source keeps the choice)
    if (e.target.dataset.f === 'far') {   // (back to the usual: no key)
      const n = Object.assign({}, s), on = e.target.checked;
      delete n.heard;
      setSrc(at, on === usual(at) ? n : Object.assign(n, {heard: on ? 'everywhere' : 'near'}));
    } else if (e.target.dataset.f === 'line') setSrc(at, Object.assign({}, s, {line: v}));
    else if (!v) setSrc(at, null);
    else if (v.startsWith('own:')) setSrc(at, Object.assign({own: v.slice(4)}, heard));
    else {
      const want = s && s.line ? s.line : at === 'select' ? 'SELECT' : at.startsWith('lines.') ? V.lines[+at.slice(6)].line : 'ATK1';
      setSrc(at, Object.assign({from: v, line: firstLine(v, want)}, heard));
    }
    changed();
  }
  function onClick(e) {
    const d = e.target.dataset || {};
    if (d.voDel) {
      const [k, i] = d.voDel.split('.');
      if (k === 'own') {
        const n = V.own[+i].name, used = [V.select].concat(V.lines.map(r => r.src), V.extra.map(r => r.src)).some(s => s && s.own === n);
        if (used) return info('the recording ' + n + ' is used by a line: pick something else there first');
      }
      V[k].splice(+i, 1);
      info('');
      changed();
    } else if (d.voPlay !== undefined) {
      new Audio('data:audio/wav;base64,' + V.own[+d.voPlay].wav).play().catch(() => info('this browser can\'t play it'));
    }
  }
  function addLine() {
    const n = $('cb-vo-line').value;
    if (!n || V.lines.some(r => r.line === n)) return;
    const from = V.from || (V.opt.frame().voiced ? V.opt.frame().key : voiced()[0].key);
    V.lines.push({line: n, src: {from, line: firstLine(from, n)}});
    changed();
  }
  function addExtra() {
    const n = $('cb-vo-name').value.trim().toUpperCase();
    if (!LINE.test(n) || TAKEN.test(n)) return info('an extra line\'s name: capital letters, digits and _, up to 16 (not SELECT, ATK1, DAM1, OUT1, ...)');
    if (V.extra.some(r => r.name === n)) return info('there is a line ' + n + ' already');
    const from = V.from || voiced()[0].key;
    V.extra.push({name: n, src: V.own.length ? {own: V.own[V.own.length - 1].name} : {from, line: firstLine(from, 'ATK1')}});
    $('cb-vo-name').value = '';
    info('');
    changed();
  }

  // ---------------------------------------------------------------------------------------------- recordings
  function wav(samples) {   // (mono 16-bit at 32 kHz: what the bank holds; base64)
    const b = new Uint8Array(44 + samples.length * 2), d = new DataView(b.buffer);
    const text = (at, s) => { for (let i = 0; i < s.length; i++) b[at + i] = s.charCodeAt(i); };
    text(0, 'RIFF'); d.setUint32(4, b.length - 8, true); text(8, 'WAVEfmt '); d.setUint32(16, 16, true);
    d.setUint16(20, 1, true); d.setUint16(22, 1, true); d.setUint32(24, RATE, true); d.setUint32(28, RATE * 2, true);
    d.setUint16(32, 2, true); d.setUint16(34, 16, true); text(36, 'data'); d.setUint32(40, samples.length * 2, true);
    samples.forEach((x, i) => d.setInt16(44 + 2 * i, Math.round(Math.max(-1, Math.min(1, x)) * 32767), true));
    let s = '';
    for (let i = 0; i < b.length; i += 0x8000) s += String.fromCharCode.apply(null, b.subarray(i, i + 0x8000));
    return btoa(s);
  }
  function seconds(b64) {   // (a loaded WAV's length from its header; 0 when it can't be read: the build checks it)
    try {
      const s = atob(b64), u32 = at => (s.charCodeAt(at) | s.charCodeAt(at + 1) << 8 | s.charCodeAt(at + 2) << 16 | s.charCodeAt(at + 3) << 24) >>> 0;
      return s.startsWith('RIFF') && s.substr(8, 4) === 'WAVE' ? (s.length - 44) / (u32(28) || 1) : 0;
    } catch (e) { return 0; }
  }
  async function addOwn(file) {   // (any sound file the browser reads, made into a small WAV here)
    if (V.own.length >= MAX) { info('at most ' + MAX + ' recordings'); return false; }
    let pcm;
    try {
      const got = await new OfflineAudioContext(1, 1, RATE).decodeAudioData(await file.arrayBuffer());
      if (got.duration > SECONDS) { info(file.name + ' is longer than ' + SECONDS + ' seconds'); return false; }
      if (V.own.reduce((t, o) => t + o.secs, 0) + got.duration > TOTAL) { info('recordings: at most ' + TOTAL + ' seconds in all'); return false; }
      const ctx = new OfflineAudioContext(1, Math.max(1, Math.min(SECONDS * RATE, Math.ceil(got.duration * RATE))), RATE), n = ctx.createBufferSource();
      n.buffer = got;   // (mixed to one channel)
      n.connect(ctx.destination);
      n.start();
      pcm = (await ctx.startRendering()).getChannelData(0);
    } catch (e) { info(file.name + ' is not a sound file that can be read'); return false; }
    const stem = (file.name.replace(/\.[^.]*$/, '').toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^[^a-z]+|_+$/g, '') || 'voice').slice(0, 20);
    let name = stem;
    for (let i = 2; V.own.some(o => o.name === name); i++) name = stem + '_' + i;
    V.own.push({name, wav: wav(pcm), secs: pcm.length / RATE});
    info('');
    changed();
    return true;
  }

  async function refresh() {
    const key = V.opt.frame().key;
    if (V.key !== key) { V.key = key; V.v = null; }
    draw();
    if (!V.views[key]) V.views[key] = (async () => {
      const r = await fetch('/api/charbuild/voice', {method: 'POST', headers: {'Content-Type': 'application/json', 'X-HoD-Loader': '1'},
                                                      body: JSON.stringify({frame: key})});
      const j = await r.json().catch(() => ({error: 'bad answer (' + r.status + ')'}));
      if (!r.ok || j.error) throw new Error(j.error || r.statusText);
      return j;
    })();
    let v = null, err = '';
    try { v = await V.views[key]; } catch (e) { delete V.views[key]; err = e.message; }
    if (V.key !== key) return;   // (another frame was picked meanwhile)
    V.v = v;
    draw();
    info(err ? 'the lines need the game: ' + err : v.missing.length ? 'not in your game: the voices of ' + v.missing.map(k => (V.opt.chars().find(c => c.key === k) || {name: k}).name).join(', ') : '');
  }

  function clean(s) {   // (a loaded source, or undefined when it is none)
    if (s === null) return null;
    if (!s || typeof s !== 'object') return undefined;
    const heard = ['near', 'everywhere'].includes(s.heard) ? {heard: s.heard} : {};   // (who hears it, as the parts file says)
    if (typeof s.own === 'string') return V.own.some(o => o.name === s.own) ? Object.assign({own: s.own}, heard) : undefined;
    return voiced().some(c => c.key === s.from) && LINE.test(String(s.line)) ? Object.assign({from: s.from, line: String(s.line)}, heard) : undefined;
  }
  const rows = o => (o && typeof o === 'object' && !Array.isArray(o) ? Object.entries(o) : []).filter(([k]) => LINE.test(k));

  return {
    mount(opt) {
      V.opt = opt;
      $('cb-voice').onchange = e => { V.from = e.target.value || null; changed(); };
      $('cb-voice-part').addEventListener('change', onChange);
      $('cb-voice-part').addEventListener('click', onClick);
      $('cb-vo-add').onclick = addLine;
      $('cb-vo-xadd').onclick = addExtra;
      $('cb-vo-open').onclick = () => $('cb-vo-file').click();
      $('cb-vo-file').onchange = async e => { const l = [...e.target.files]; e.target.value = ''; for (const f of l) if (!await addOwn(f)) break; };
    },
    refresh, addOwn, label,
    extras() { return V.extra.map(r => r.name); },
    // the frame changed: its own voice again (a frame without voices: none); the lines stay
    frameChanged() { V.from = plays() ? (V.opt.frame().voiced ? V.opt.frame().key : voiced()[0].key) : null; return refresh(); },
    value() {
      const out = {}, lines = V.lines.filter(r => asks(r.line));
      if (V.from) out.from = V.from;
      if (lines.length) out.lines = Object.fromEntries(lines.map(r => [r.line, r.src]));
      if (V.own.length) out.own = V.own.map(o => ({name: o.name, wav: o.wav}));
      if (V.select) out.select = V.select;
      if (V.extra.length) out.extra = Object.fromEntries(V.extra.map(r => [r.name, r.src]));
      return Object.keys(out).length ? JSON.parse(JSON.stringify(out)) : null;
    },
    set(v) {
      v = v && typeof v === 'object' && !Array.isArray(v) ? v : {};
      V.from = voiced().some(c => c.key === v.from) ? v.from : null;
      V.own = [];
      for (const o of Array.isArray(v.own) ? v.own : [])
        if (o && OWN.test(String(o.name)) && typeof o.wav === 'string' && V.own.length < MAX && !V.own.some(x => x.name === o.name)) V.own.push({name: o.name, wav: o.wav, secs: seconds(o.wav)});
      V.lines = rows(v.lines).map(([line, s]) => ({line, src: clean(s)})).filter(r => r.src !== undefined);
      V.extra = rows(v.extra).filter(([k]) => !TAKEN.test(k)).map(([name, s]) => ({name, src: clean(s)})).filter(r => r.src);
      V.select = clean(v.select) || null;
      return refresh();
    },
  };
})();
