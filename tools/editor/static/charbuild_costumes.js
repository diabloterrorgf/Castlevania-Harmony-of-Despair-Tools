'use strict';
// Build a Character: the Costumes section (T-charmods-costumes): the parts file's "costumes" {"0"-"7": {"1"-"15":
// "rrggbb"}}, the character's own colours for the game's 8 costumes (rows 0-7 of the body's palette); only the colours
// that differ from the body's own are kept (tools/hodlib/hostparts.py check_costumes, with_costumes).
// More colours and sprites (T-charmods-builder-looks): the parts file's "looks" [{"uuid", "name", "base" 0-7, "colors"
// {"1"-"15": "rrggbb"}, "frames" {"0012.png": base64 PNG}, "mosaic" 2-8}], each one more entry in the game's colour picker
// (docs/research/OPENHOD_LOOKS.md; charbuild.py _check_looks). Figures 9 and on are the looks; a look's colours are kept
// where they differ from the costume it stands in for.
//   CharCostumes.mount({body: () => key, source: () => ({body, rom, path}), bodyName: () => name}); .refresh() (the
//   body, or the ROM it is drawn from, may have changed);
//   .value() -> {costumes?, looks?}; .set(a loaded parts file's costumes, its looks)
// The body's own colours and its stand picture (palette indices, recoloured here) come from /api/charbuild/costumes.
window.CharCostumes = (function () {
  // (kept: the colours and looks given to each body in this session: a colour's number means another part on another body)
  const C = {opt: null, sel: 0, own: {}, kept: {}, views: {}, v: null, key: null, looks: []};
  const $ = id => document.getElementById(id);
  const N = 8, HEX = /^[0-9a-f]{6}$/, FRAME = /^[0-9]{1,5}(_-?[0-9]{1,4}_-?[0-9]{1,4})?\.png$/i;
  // (the game keeps 5 bits per channel: the colour as it will look)
  const five = h => [0, 2, 4].map(k => { const v = Math.floor((parseInt(h.substr(k, 2), 16) * 31 + 127) / 255); return ((v << 3) | (v >> 2)).toString(16).padStart(2, '0'); }).join('');
  const base = (c, i) => C.v ? C.v.rows[c][i] : '000000';
  const look = c => c >= N ? C.looks[c - N] : null;
  const costume = (c, i) => (C.own[c] && C.own[c][i]) || base(c, i);
  const colour = (c, i) => { const k = look(c); return k ? k.colors[i] || costume(k.base, i) : costume(c, i); };
  const uuid = () => (crypto.randomUUID ? crypto.randomUUID() : 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, ch => {
    const r = Math.random() * 16 | 0; return (ch === 'x' ? r : (r & 3) | 8).toString(16); }));

  function put(c, i, hex) {   // (a colour equal to the one it starts from is not kept)
    hex = five(hex.toLowerCase());
    const k = look(c);
    if (k) { if (hex === costume(k.base, i)) delete k.colors[i]; else k.colors[i] = hex; return; }
    if (hex === base(c, i)) { if (C.own[c]) { delete C.own[c][i]; if (!Object.keys(C.own[c]).length) delete C.own[c]; } } else (C.own[c] = C.own[c] || {})[i] = hex;
  }
  function info(t) { $('cb-cs-info').textContent = t || ''; }
  const nFrames = k => Object.keys(k.frames).length;

  function figure(cv, c) {
    const v = C.v, g = cv.getContext('2d');
    cv.width = v.w; cv.height = v.h;
    const im = g.createImageData(v.w, v.h), tab = [null];
    for (let i = 1; i < 16; i++) tab.push(colour(c, i));
    v.fixed.forEach(h => tab.push(h));
    const rgb = tab.map(h => h && [0, 2, 4].map(k => parseInt(h.substr(k, 2), 16)));
    for (let k = 0; k < v.px.length; k++) {
      const q = rgb[v.px[k]];
      if (q) { im.data[4 * k] = q[0]; im.data[4 * k + 1] = q[1]; im.data[4 * k + 2] = q[2]; im.data[4 * k + 3] = 255; }
    }
    g.putImageData(im, 0, 0);
  }
  function caption(c) {
    const k = look(c);
    if (!k) return String(c + 1);
    const more = [nFrames(k) ? nFrames(k) + ' pic' : '', k.mosaic ? 'mosaic' : ''].filter(Boolean).join(', ');
    return (k.name || '?') + (more ? ' (' + more + ')' : '');
  }
  function editor() {   // (the picked look's own fields)
    const k = look(C.sel);
    $('cb-lk-edit').classList.toggle('hidden', !k);
    if (!k) return;
    if (!$('cb-lk-base').options.length) $('cb-lk-base').innerHTML = Array.from({length: N}, (_x, c) => '<option value="' + c + '">colour ' + (c + 1) + '</option>').join('');
    if (!$('cb-lk-mosaic').options.length) $('cb-lk-mosaic').innerHTML = '<option value="">none</option>' + [2, 3, 4, 5, 6, 7, 8].map(n => '<option value="' + n + '">' + n + ' px</option>').join('');
    if (document.activeElement !== $('cb-lk-name')) $('cb-lk-name').value = k.name;
    $('cb-lk-base').value = k.base;
    $('cb-lk-mosaic').value = k.mosaic || '';
    $('cb-lk-nopics').disabled = !nFrames(k);
  }
  function draw() {
    const on = !!C.v;
    ['cb-cs-from', 'cb-cs-copy', 'cb-cs-reset', 'cb-cs-export', 'cb-cs-import', 'cb-lk-add'].forEach(id => { $(id).disabled = !on; });
    if (!on) { $('cb-cs-figs').innerHTML = $('cb-cs-cols').innerHTML = ''; $('cb-lk-edit').classList.add('hidden'); return; }
    if (C.sel >= N + C.looks.length) C.sel = 0;
    const figs = $('cb-cs-figs'), count = N + C.looks.length;
    if (figs.children.length !== count) {
      figs.innerHTML = Array.from({length: count}, (_x, c) => '<figure data-cs="' + c + '"' + (c >= N ? ' class="look"' : '') + '><canvas></canvas><figcaption></figcaption></figure>').join('');
      [...figs.children].forEach((f, c) => {
        f.onclick = e => {   // (a click on the figure picks its colour too)
          const cv = f.firstChild, r = cv.getBoundingClientRect();
          const x = Math.floor((e.clientX - r.left) * cv.width / r.width), y = Math.floor((e.clientY - r.top) * cv.height / r.height);
          const i = e.target === cv && x >= 0 && y >= 0 && x < cv.width && y < cv.height ? C.v.px[y * cv.width + x] : 0;
          C.sel = c;
          draw();
          if (i > 0 && i < 16) $('cb-cs-c' + i).focus();
          const what = c >= N ? 'look ' + caption(c) : 'costume ' + (c + 1);
          info(i > 15 ? 'that colour is the same in every costume (an effect)' : i ? what + ', colour ' + i : '');
        };
      });
    }
    [...figs.children].forEach((f, c) => {
      figure(f.firstChild, c);
      f.lastChild.textContent = caption(c);
      f.title = c >= N ? 'Stands in as colour ' + (look(c).base + 1) + ' for a player without this mod' : '';
      f.classList.toggle('sel', c === C.sel);
      f.classList.toggle('own', c >= N ? !!Object.keys(look(c).colors).length : !!C.own[c]);
    });
    const k = look(C.sel), mine = i => k ? !!k.colors[i] : !!(C.own[C.sel] && C.own[C.sel][i]);
    const what = k ? 'Look ' + k.name : 'Costume ' + (C.sel + 1);
    $('cb-cs-cols').innerHTML = Array.from({length: 15}, (_x, n) => '<input type="color" id="cb-cs-c' + (n + 1) + '" title="' + esc(what) +
      ', colour ' + (n + 1) + '" value="#' + colour(C.sel, n + 1) + '"' + (mine(n + 1) ? ' class="own"' : '') + '>').join('');
    for (let i = 1; i < 16; i++) $('cb-cs-c' + i).onchange = e => { put(C.sel, i, e.target.value.slice(1)); draw(); };
    if (!$('cb-cs-from').options.length) $('cb-cs-from').innerHTML = Array.from({length: N}, (_x, c) => '<option value="' + c + '">costume ' + (c + 1) + '</option>').join('');
    $('cb-cs-reset').textContent = k ? 'Reset colours' : 'Reset costume';
    editor();
  }
  const esc = s => String(s).replace(/[&<>"]/g, ch => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[ch]));

  async function refresh() {
    const key = C.opt.body(), src = C.opt.source(), at = JSON.stringify(src);   // (at: the body as drawn now)
    if (C.key && C.key !== key) {   // (looks too: their colour numbers and frame numbers are that body's)
      C.kept[C.key] = {own: C.own, looks: C.looks};
      const k = C.kept[key] || {};
      C.own = k.own || {}; C.looks = k.looks || []; C.sel = 0; C.v = null; draw();
    }
    C.key = key;
    C.at = at;
    if (!C.views[at]) C.views[at] = (async () => {
      const r = await fetch('/api/charbuild/costumes', {method: 'POST', headers: {'Content-Type': 'application/json', 'X-HoD-Loader': '1'},
                                                         body: at});
      const j = await r.json().catch(() => ({error: 'bad answer (' + r.status + ')'}));
      if (!r.ok || j.error) throw new Error(j.error || r.statusText);
      j.px = Uint8Array.from(atob(j.px), ch => ch.charCodeAt(0));
      return j;
    })();
    let v = null, err = '';
    try { v = await C.views[at]; } catch (e) { delete C.views[at]; err = e.message; }
    if (C.at !== at) return;   // (another body was picked meanwhile)
    C.v = v;
    draw();
    info(err ? 'the colours need the game: ' + err : '');
  }

  // a 16 x 8 picture: one row per costume, one pixel per colour (colour 0, transparent, is not read); 16 x 1: the picked
  // costume or look
  function fromPixels(w, h, d) {
    if (w !== 16 || (h !== N && h !== 1)) { info('a palette picture is 16 x 8 pixels (or 16 x 1 for the picked costume), not ' + w + ' x ' + h); return false; }
    for (let r = 0; r < h; r++) for (let i = 1; i < 16; i++) {
      const o = (r * 16 + i) * 4;
      if (d[o + 3] < 128) continue;   // (a clear pixel: that colour stays as it is)
      put(h === 1 ? C.sel : r, i, [d[o], d[o + 1], d[o + 2]].map(x => x.toString(16).padStart(2, '0')).join(''));
    }
    draw();
    info(h === 1 ? 'colours read into ' + (C.sel >= N ? 'look ' + caption(C.sel) : 'costume ' + (C.sel + 1)) : 'all 8 costumes read');
    return true;
  }
  function strip() {
    const cv = document.createElement('canvas');
    cv.width = 16; cv.height = N;
    const g = cv.getContext('2d');
    for (let c = 0; c < N; c++) for (let i = 1; i < 16; i++) { g.fillStyle = '#' + colour(c, i); g.fillRect(i, c, 1, 1); }
    return cv;
  }
  async function open(file) {
    try {
      const bm = await createImageBitmap(file, {colorSpaceConversion: 'none'});
      const cv = document.createElement('canvas');
      cv.width = bm.width; cv.height = bm.height;
      const g = cv.getContext('2d');
      g.drawImage(bm, 0, 0);
      return fromPixels(bm.width, bm.height, g.getImageData(0, 0, bm.width, bm.height).data);
    } catch (e) { info('not a picture that can be read'); return false; }
  }
  const b64 = buf => { let s = ''; const u = new Uint8Array(buf); for (let i = 0; i < u.length; i += 0x8000) s += String.fromCharCode.apply(null, u.subarray(i, i + 0x8000)); return btoa(s); };
  async function pictures(list) {   // (a look's sprite pictures: by frame number; the build checks their sizes on the body)
    const k = look(C.sel);
    if (!k) return;
    const bad = [], got = {};
    for (const f of list) {
      if (!FRAME.test(f.name)) { bad.push(f.name); continue; }
      const raw = await f.arrayBuffer();
      if (new Uint8Array(raw, 0, Math.min(8, raw.byteLength)).join() !== '137,80,78,71,13,10,26,10') { bad.push(f.name); continue; }
      const num = n => parseInt(n, 10);   // (one picture per frame: a later one of a frame takes the other's place)
      for (const o of Object.keys(k.frames)) if (num(o) === num(f.name)) delete k.frames[o];
      for (const o of Object.keys(got)) if (num(o) === num(f.name)) delete got[o];
      got[f.name.toLowerCase()] = k.frames[f.name.toLowerCase()] = b64(raw);
    }
    draw();
    info(Object.keys(got).length + ' picture(s) added to ' + k.name + (bad.length ? '; not read (a PNG named by its frame, 0012.png): ' + bad.slice(0, 4).join(', ') : ''));
  }

  function loadLooks(v) {
    C.looks = [];
    if (!Array.isArray(v)) return;
    for (const k of v) {
      if (!k || typeof k !== 'object') continue;
      const colors = {}, frames = {};
      if (k.colors && typeof k.colors === 'object') for (let i = 1; i < 16; i++) {
        const h = k.colors[i];
        if (typeof h === 'string' && HEX.test(h.toLowerCase())) colors[i] = h.toLowerCase();
      }
      if (k.frames && typeof k.frames === 'object' && !Array.isArray(k.frames))
        for (const [n, b] of Object.entries(k.frames)) if (FRAME.test(n) && typeof b === 'string') frames[n] = b;
      C.looks.push({uuid: typeof k.uuid === 'string' ? k.uuid : uuid(), name: typeof k.name === 'string' ? k.name : 'Look',
                    base: Number.isInteger(k.base) && k.base >= 0 && k.base < N ? k.base : 0, colors, frames,
                    mosaic: Number.isInteger(k.mosaic) && k.mosaic >= 2 && k.mosaic <= 8 ? k.mosaic : null});
    }
  }
  // a second character made from these choices: each look gets an identity of its own (one shared with the first
  // character's look would be left out of the game); -> what puts the old ones back
  function newIds() {
    const all = C.looks.concat(...Object.values(C.kept).map(b => b.looks)), was = all.map(k => [k, k.uuid]);   // (another body's too)
    for (const k of all) k.uuid = uuid();
    return () => { for (const [k, u] of was) k.uuid = u; };
  }
  function looksValue() {   // (a look with nothing of its own keeps all 15 colours: the build needs something to make)
    return C.looks.map(k => {
      const e = {uuid: k.uuid, name: k.name, base: k.base}, colors = Object.assign({}, k.colors);
      if (C.v && !Object.keys(colors).length && !nFrames(k) && !k.mosaic) for (let i = 1; i < 16; i++) colors[i] = costume(k.base, i);
      if (Object.keys(colors).length) e.colors = colors;
      if (nFrames(k)) e.frames = Object.assign({}, k.frames);
      if (k.mosaic) e.mosaic = k.mosaic;
      return e;
    });
  }

  return {
    newIds,
    mount(opt) {
      C.opt = opt;
      $('cb-cs-copy').onclick = () => {
        const from = +$('cb-cs-from').value;
        for (let i = 1; i < 16; i++) put(C.sel, i, costume(from, i));
        draw();
      };
      $('cb-cs-reset').onclick = () => { const k = look(C.sel); if (k) k.colors = {}; else delete C.own[C.sel]; draw(); };
      $('cb-cs-export').onclick = () => {
        const a = document.createElement('a');
        a.href = strip().toDataURL('image/png');
        a.download = C.key.replace(':', '_') + '_costumes.png';
        a.click();
      };
      $('cb-cs-import').onclick = () => $('cb-cs-file').click();
      $('cb-cs-file').onchange = e => { if (e.target.files[0]) open(e.target.files[0]); e.target.value = ''; };
      $('cb-lk-add').onclick = () => {   // (starts from the picked figure: a costume, or a copy of a look's colours)
        const from = look(C.sel), b = from ? from.base : C.sel;
        const colors = {};
        if (from) Object.assign(colors, from.colors);
        C.looks.push({uuid: uuid(), name: 'Colour ' + (N + C.looks.length + 1), base: b, colors, frames: {}, mosaic: null});
        C.sel = N + C.looks.length - 1;
        draw();
        info('a new look, standing in as colour ' + (b + 1) + ': change its colours above, or give it pictures');
        $('cb-lk-name').focus();
        $('cb-lk-name').select();
      };
      $('cb-lk-name').oninput = e => { const k = look(C.sel); if (k) { k.name = e.target.value; const f = $('cb-cs-figs').children[C.sel]; if (f) f.lastChild.textContent = caption(C.sel); } };
      $('cb-lk-base').onchange = e => {   // (its own colours stay; the rest follow the new costume)
        const k = look(C.sel);
        if (k) { k.base = +e.target.value; for (const i of Object.keys(k.colors)) if (k.colors[i] === costume(k.base, +i)) delete k.colors[i]; draw(); }
      };
      $('cb-lk-mosaic').onchange = e => { const k = look(C.sel); if (k) { k.mosaic = e.target.value ? +e.target.value : null; draw(); } };
      $('cb-lk-pics').onclick = () => $('cb-lk-file').click();
      $('cb-lk-file').onchange = e => { const l = [...e.target.files]; e.target.value = ''; if (l.length) pictures(l); };
      $('cb-lk-nopics').onclick = () => { const k = look(C.sel); if (k) { k.frames = {}; draw(); } };
      $('cb-lk-del').onclick = () => {
        const k = look(C.sel);
        if (!k || !confirm('Remove the look ' + k.name + '? A player who picked it gets the colour it stands in for.')) return;
        C.looks.splice(C.sel - N, 1);
        C.sel = Math.min(C.sel, N + C.looks.length - 1);
        if (C.sel < N) C.sel = 0;
        draw();
      };
      draw();
    },
    refresh, open, strip, fromPixels,
    value() {
      const out = {};
      if (Object.keys(C.own).length) out.costumes = JSON.parse(JSON.stringify(C.own));
      if (C.looks.length) out.looks = looksValue();
      return out;
    },
    set(v, looks) {
      C.own = {}; C.kept = {}; C.key = C.at = null; C.sel = 0;   // (the file's colours belong to the body it names: the next refresh)
      if (v && typeof v === 'object' && !Array.isArray(v))
        for (let c = 0; c < N; c++) for (let i = 1; i < 16; i++) {
          const h = v[c] && typeof v[c] === 'object' ? v[c][i] : null;
          if (typeof h === 'string' && HEX.test(h.toLowerCase())) (C.own[c] = C.own[c] || {})[i] = h.toLowerCase();
        }
      loadLooks(looks);
      draw();
    },
  };
})();
