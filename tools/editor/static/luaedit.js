'use strict';
// The code editor for Lua on the pages: an enemy's script (enemies_script.js) and a level's script (editor.js). It dresses a
// plain <textarea>, which stays the owner of the text: colours and line numbers behind it, problems at their lines, words to
// pick while typing, a line of help about the call under the cursor. No library.
//   const ed = LuaEdit(textarea, { kind: 'enemy' | 'level', names: () => ({ anims, shots, sounds, settings }) });
//   ed.words(w)            what /api/enemylib/script_words answered: the calls and what they do
//   ed.problems([{ line, level: 'error' | 'warning' | 'game', text }])
//   ed.go(line)            puts the cursor there      ed.refresh()   after the text was set from outside
//   ed.setText(text)      the whole text anew, as one step of Ctrl+Z
//   ed.insertLine(text)    a line of its own under the cursor's, indented as it is there
(() => {
  const KEYWORDS = new Set(('and break do else elseif end false for function goto if in local nil not or repeat return then true until while').split(' '));
  const TYPES = { n: 'number', b: 'true or false', t: '"player" or "home"', p: '"player"', f: 'side', A: 'animation', H: 'shot', S: 'sound', V: 'voice', s: 'text', X: 'setting' };
  const FIRST = { speed: '60', seconds: '1', height: '48', percent: '50', pixels: '200', degrees: '90', size: '1', from: '1', to: '3', number: '1', x: '0', y: '0',
    left: '0', top: '-20', right: '30', bottom: '0', box: '1', effect: '2', angle: '20' };   // (what a call begins with when it is picked)
  const esc = (t) => String(t).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const TOKEN = /(--\[(=*)\[[\s\S]*?(?:\]\2\]|$)|--[^\n]*)|("(?:\\[\s\S]|[^"\\\n])*"?|'(?:\\[\s\S]|[^'\\\n])*'?|\[(=*)\[[\s\S]*?(?:\]\4\]|$))|(\b(?:0[xX][0-9a-fA-F.]+|\d+\.?\d*(?:[eE][+-]?\d+)?)|\.\d+)|([A-Za-z_]\w*)|(\n)|([^\w\s"'-]+|-|[^\S\n]+)/g;

  function paint(text, calls, hod) {
    if (text.length > 150000) return esc(text);
    let out = '', before = '';
    text.replace(TOKEN, (m, com, _1, str, _2, num, word, nl) => {
      let cls = '';
      if (com) cls = 'c';
      else if (str) cls = 's';
      else if (num) cls = 'n';
      else if (word) {
        const call = /:\s*$/.test(before), dot = /\.\s*$/.test(before) && !/\.\.\s*$/.test(before);
        cls = KEYWORDS.has(word) && !dot ? 'k' : call ? (calls && calls[word] ? 'f' : 'u') : dot && /\bhod\.\s*$/.test(before) ? (hod && hod[word] ? 'f' : 'u') : !dot && (word === 'me' || word === 'hod') ? 'm' : '';
      }
      out += cls ? `<i class="${cls}">${esc(m)}</i>` : esc(m);
      before = nl ? '' : com ? before : (before + m).slice(-24);
      return m;
    });
    return out;
  }

  window.LuaEdit = function LuaEdit(area, opts) {
    opts = opts || {};
    const box = document.createElement('div');
    box.className = 'le';
    box.innerHTML = '<div class="le-view"><div class="le-nums" aria-hidden="true"><div></div></div><div class="le-text"><pre class="le-paint" aria-hidden="true"><code></code></pre></div>' +
      '<ul class="le-pick hidden" role="listbox"></ul></div><div class="le-help" aria-live="polite"></div>';
    area.parentNode.insertBefore(box, area);
    const view = box.querySelector('.le-view'), nums = box.querySelector('.le-nums'), numsIn = nums.firstChild, stack = box.querySelector('.le-text'), code = box.querySelector('code'),
      paintBox = box.querySelector('.le-paint'), pick = box.querySelector('.le-pick'), help = box.querySelector('.le-help');
    stack.appendChild(area);
    area.classList.add('le-area');
    area.setAttribute('wrap', 'off'); area.setAttribute('spellcheck', 'false'); area.setAttribute('autocapitalize', 'off'); area.setAttribute('autocomplete', 'off');
    let W = { calls: null, hod: null, shots: [], sounds: [], events: null }, probs = [], items = [], at = 0, from = 0, metrics = null, lastText = null;
    const names = () => (opts.names ? opts.names() : {}) || {};
    const readOnly = () => area.readOnly;

    function size() {   // (a letter's width and a line's height, once they can be measured)
      if (!metrics && area.offsetWidth) {
        const s = document.createElement('span');
        s.textContent = '0'.repeat(50); s.style.cssText = 'position:absolute;visibility:hidden;white-space:pre';
        paintBox.appendChild(s);
        const cs = getComputedStyle(area);
        metrics = { w: s.getBoundingClientRect().width / 50, h: parseFloat(cs.lineHeight) || 18, l: parseFloat(cs.paddingLeft) || 0, t: parseFloat(cs.paddingTop) || 0 };
        s.remove();
      }
      return metrics || { w: 7.2, h: 18, l: 6, t: 4 };
    }
    function drawNums() {
      const n = area.value.split('\n').length, by = new Map();
      for (const p of probs) if (p.line > 0) { const o = by.get(p.line); if (!o || rank(p) > rank(o)) by.set(p.line, p); }
      let h = '', marks = '';
      const s = size();
      for (let i = 1; i <= n; i++) {
        const p = by.get(i);
        h += p ? `<b class="${p.level}" title="${esc(p.text)}">${i}</b>` : `<span>${i}</span>`;
        if (p) marks += `<div class="le-mark ${p.level}" style="top:${s.t + (i - 1) * s.h}px;height:${s.h}px"></div>`;
      }
      numsIn.innerHTML = h;
      paintBox.querySelectorAll('.le-mark').forEach((m) => m.remove());
      paintBox.insertAdjacentHTML('afterbegin', marks);
    }
    const rank = (p) => ({ error: 3, game: 2, warning: 1 }[p.level] || 0);
    function draw() {
      if (area.value !== lastText) { lastText = area.value; code.innerHTML = paint(area.value, W.calls, W.hod) + '\n'; }
      drawNums();
      scroll();
    }
    function scroll() {
      paintBox.style.transform = `translate(${-area.scrollLeft}px, ${-area.scrollTop}px)`;
      numsIn.style.transform = `translateY(${-area.scrollTop}px)`;
    }

    // ---- where the cursor is
    function caret() {
      const v = area.value, p = area.selectionStart, ls = v.lastIndexOf('\n', p - 1) + 1;
      return { v, p, ls, line: v.slice(0, p).split('\n').length, before: v.slice(ls, p), after: v.slice(p, v.indexOf('\n', p) < 0 ? v.length : v.indexOf('\n', p)) };
    }
    // the call whose brackets the cursor stands in: { name, arg (its place), table: inside its {..}, field }
    function callAt(before) {
      let depth = 0, args = 0, curly = 0;
      const t = before.replace(/"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'/g, (m) => '"' + '_'.repeat(Math.max(0, m.length - 2)) + '"');
      let open = /["']/.test(t.replace(/"_*"/g, ''));   // (a text that is not closed: the cursor is in it)
      for (let i = t.length - 1; i >= 0; i--) {
        const c = t[i];
        if (c === ')' || c === '}') depth++;
        else if (c === '{') { if (depth) depth--; else { curly = i + 1; args = 0; } }
        else if (c === '(') {
          if (depth) { depth--; continue; }
          const m = /(?:\bme:|\bhod\.)([\w.]+)\s*$/.exec(t.slice(0, i));
          if (!m) return null;
          const field = curly ? (/(\w+)\s*=\s*[^,{]*$/.exec(before.slice(curly)) || [])[1] : '';
          return { name: m[1], me: /me:[\w.]+\s*$/.test(t.slice(0, i)), arg: args, table: !!curly, field, open };
        } else if (c === ',' && !depth) args++;
      }
      return null;
    }
    const callsIn = () => W.calls || {};
    function states() { const out = []; area.value.replace(/\bstates\.(\w+)\s*=|\bfunction\s+\w+\.states\.(\w+)|\bstates\["([^"]+)"\]\s*=/g, (m, a, b, c) => { const n = a || b || c; if (!out.includes(n)) out.push(n); return m; }); return out; }
    function values() { const out = []; area.value.replace(/\bme\.(\w+)/g, (m, a) => { if (!callsIn()[a] && !out.includes(a)) out.push(a); return m; });
      const v = /\.values\s*=\s*\{([^}]*)\}/.exec(area.value); if (v) v[1].replace(/(\w+)\s*=/g, (m, a) => { if (!out.includes(a)) out.push(a); return m; }); return out; }
    function helpers() { const out = []; area.value.replace(/\blocal function (\w+)|\blocal ([\w ,]+)=/g, (m, a, b) => { for (const n of (a || b).split(',')) { const k = n.trim(); if (k && !out.includes(k)) out.push(k); } return m; }); return out; }

    // the words a text may be, by the type of its place in the call
    function wordsOf(type) {
      const n = names();
      return { t: ['player', 'home'], p: ['player'], f: ['player', 'away', 'left', 'right'], A: n.anims || [], H: (n.shots || []).concat(W.shots || []), S: (n.sounds || []).concat(W.sounds || []),
        V: (W.sounds || []).filter((s) => s.startsWith('VX_')), X: n.settings || [] }[type] || [];
    }
    function typeAt(c) {
      const d = callsIn()[c.name];
      if (!c.me || !d) return '';
      const list = c.table ? d.options : d.args;
      const a = c.table ? list.find((x) => x.split(':')[0] === c.field) : list[c.arg];
      return a ? a.split(':')[1][0] : '';
    }
    // a call as it is put in when picked: its values filled with something that works; the first one is selected
    function filled(name) {
      const d = callsIn()[name];
      if (!d) return { text: name + '()', sel: null };
      const args = d.args.filter((a) => !a.endsWith('?')).map((a) => {
        const [n, t] = a.split(':');
        if (t[0] === 'n') return FIRST[n] || '1';
        if (t[0] === 'b') return 'true';
        if (t[0] === 's') return '"!"';
        return JSON.stringify(wordsOf(t[0])[t[0] === 'S' && !(names().sounds || []).length ? 10 : 0] || '');
      });
      const open = name + '(';
      return { text: open + args.join(', ') + ')', sel: args.length ? [open.length, open.length + args[0].length] : null };
    }
    const starts = [
      ['if', 'if ... then', 'When something is true, do something', (i) => `if me:distance("player") < 100 then\n${i}  \n${i}end`],
      ['every', 'if me:every(2) then', 'Do something every 2 seconds', (i) => `if me:every(2) then\n${i}  \n${i}end`],
      ['return', 'return "state"', 'Go to another state', () => `return ${JSON.stringify(states()[0] || 'name')}`],
      ['local', 'local name = ...', 'Remember something until this line of thought ends', () => 'local name = 0'],
    ];
    function find() {   // -> { items: [{ label, hint, put, sel }], from }
      const c = caret(), b = c.before, C = callsIn();
      if (readOnly() || /--/.test(b.replace(/"(?:\\.|[^"\\])*"/g, ''))) return null;
      const like = (list, q) => { const s = q.toLowerCase(); return list.filter((x) => x.toLowerCase().includes(s)).sort((x, y) => (y.toLowerCase().startsWith(s) - x.toLowerCase().startsWith(s)) || 0); };
      let m;
      if ((m = /\bme:(\w*)$/.exec(b)) && W.calls) {
        const list = like(Object.keys(C), m[1]).concat(m[1].length > 2 ? Object.keys(C).filter((k) => !k.includes(m[1].toLowerCase()) && C[k].text.toLowerCase().includes(m[1].toLowerCase())) : []);
        const has = /^\s*\(/.test(c.after);
        return { from: c.p - m[1].length, items: list.map((k) => Object.assign({ label: k, hint: C[k].text }, has ? { put: k } : ((f) => ({ put: f.text, sel: f.sel }))(filled(k)))) };
      }
      if ((m = /\bhod\.(\w*)$/.exec(b)) && W.hod) return { from: c.p - m[1].length, items: like(Object.keys(W.hod), m[1]).map((k) => ({ label: k, hint: W.hod[k].text, put: k })) };
      if ((m = /\bme\.(\w*)$/.exec(b)) && W.calls) return { from: c.p - m[1].length, items: like(values(), m[1]).filter((k) => k !== m[1]).map((k) => ({ label: k, hint: 'a value of its own', put: k })) };
      const shut = /^["']/.test(c.after) ? '' : '"';
      if ((m = /\breturn\s+"(\w*)$/.exec(b)) && W.calls) return { from: c.p - m[1].length, items: like(states(), m[1]).map((k) => ({ label: k, hint: 'go to this state', put: k + shut, over: !shut })) };
      if ((m = /"([^"]*)$/.exec(b))) {
        const k = callAt(b);
        if (k && k.open) {
          if (!k.me && k.name === 'on' && k.arg === 0 && W.events) return { from: c.p - m[1].length, items: like(Object.keys(W.events), m[1]).map((e) => ({ label: e, hint: `function(${W.events[e]})`, put: e + shut, over: !shut })) };
          const list = wordsOf(typeAt(k));
          if (list.length) return { from: c.p - m[1].length, items: like(list, m[1]).slice(0, 200).map((e) => ({ label: e, hint: '', put: e + shut, over: !shut })) };
        }
        return null;
      }
      if ((m = /(?:^|[^\w.:"'])([A-Za-z_]\w*)$/.exec(b)) && m[1].length > 1) {
        const q = m[1], ind = (/^\s*/.exec(b) || [''])[0], out = [];
        if (W.calls && b.trim() === q) for (const [k, label, hint, make] of starts) if (k.startsWith(q)) out.push({ label, hint, put: make(ind) });
        for (const k of like(helpers(), q)) if (k !== q) out.push({ label: k, hint: 'a name of this script', put: k });
        return out.length ? { from: c.p - q.length, items: out } : null;
      }
      return null;
    }
    function open(force) {
      const f = document.activeElement === area && find();
      if (!f || !f.items.length || (!force && f.items.length === 1 && f.items[0].put === area.value.slice(f.from, area.selectionStart))) return close();
      items = f.items.slice(0, 200); from = f.from; at = 0;
      const s = size(), c = caret(), col = area.value.slice(c.ls, from).replace(/\t/g, '  ').length;
      pick.innerHTML = items.map((x, i) => `<li role="option" data-i="${i}"${i ? '' : ' class="on"'}><code>${esc(x.label)}</code><span>${esc(x.hint || '')}</span></li>`).join('');
      pick.classList.remove('hidden');
      const x = nums.offsetWidth + s.l + col * s.w - area.scrollLeft, y = s.t + c.line * s.h - area.scrollTop, low = view.getBoundingClientRect().top + y + 200 > window.innerHeight && y > 220;
      pick.style.left = Math.max(0, Math.min(x, view.clientWidth - 260)) + 'px';
      pick.style.top = low ? '' : y + 2 + 'px';
      pick.style.bottom = low ? view.clientHeight - y + s.h + 2 + 'px' : '';
    }
    function close() { items = []; pick.classList.add('hidden'); }
    const isOpen = () => items.length > 0;
    function mark(i) { at = (i + items.length) % items.length; pick.querySelectorAll('li').forEach((l, k) => l.classList.toggle('on', k === at)); pick.children[at].scrollIntoView({ block: 'nearest' }); }

    // ---- writing (through the browser's own undo)
    function put(a, b, text, sel) {
      area.focus();
      area.setSelectionRange(a, b);
      let done = false;
      try { done = document.execCommand(text ? 'insertText' : 'delete', false, text); } catch (e) { done = false; }
      if (!done) { area.setRangeText(text, a, b, 'end'); area.dispatchEvent(new Event('input', { bubbles: true })); }
      if (sel) area.setSelectionRange(a + sel[0], a + sel[1]);
      helpNow();
    }
    function take(i) {
      const x = items[i], end = area.selectionStart + (x.over ? 1 : 0);
      close();
      let sel = x.sel;
      const gap = x.put.indexOf('\n');   // (a piece of several lines: the cursor goes into the empty one)
      if (!sel && gap >= 0) { const e = x.put.indexOf('\n', gap + 1); sel = [e, e]; }
      put(from, end, x.put + (x.over ? '"' : ''), sel);
      if (x.sel && /^"/.test(x.put.slice(x.sel[0]))) area.setSelectionRange(from + x.sel[0] + 1, from + x.sel[1] - 1);
    }
    function lines(fn) {   // changes the lines of the selection
      const v = area.value, a = v.lastIndexOf('\n', area.selectionStart - 1) + 1, e0 = area.selectionEnd > area.selectionStart && v[area.selectionEnd - 1] === '\n' ? area.selectionEnd - 1 : area.selectionEnd;
      const e = v.indexOf('\n', e0) < 0 ? v.length : v.indexOf('\n', e0), was = v.slice(a, e), now = was.split('\n').map(fn).join('\n');
      if (now !== was) put(a, e, now, [0, now.length]);
    }
    const bare = (t) => t.replace(/--[^\n]*/g, '').replace(/"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'/g, '""');
    function missingEnd() { const w = bare(area.value).match(/\b(?:function|then|do|repeat|end|until|elseif)\b/g) || []; let n = 0; for (const k of w) n += k === 'end' || k === 'until' || k === 'elseif' ? -1 : 1; return n > 0; }
    area.addEventListener('keydown', (ev) => {
      if (ev.isComposing || readOnly()) return;
      if (isOpen()) {
        if (ev.key === 'ArrowDown' || ev.key === 'ArrowUp') { ev.preventDefault(); return mark(at + (ev.key === 'ArrowDown' ? 1 : -1)); }
        if (ev.key === 'Enter' || ev.key === 'Tab') { ev.preventDefault(); return take(at); }
        if (ev.key === 'Escape') { ev.preventDefault(); ev.stopPropagation(); return close(); }
      }
      if (ev.key === ' ' && ev.ctrlKey) { ev.preventDefault(); return open(true); }
      if (ev.key === '/' && (ev.ctrlKey || ev.metaKey)) { ev.preventDefault(); const all = (l) => /^\s*--/.test(l) || !l.trim(); const v = area.value.slice(area.value.lastIndexOf('\n', area.selectionStart - 1) + 1, area.selectionEnd); const off = v.split('\n').every(all);
        return lines((l) => (off ? l.replace(/^(\s*)-- ?/, '$1') : l.trim() ? l.replace(/^(\s*)/, '$1-- ') : l)); }
      if (ev.key === 'Tab' && !ev.ctrlKey && !ev.altKey) {
        ev.preventDefault();
        if (ev.shiftKey) return lines((l) => l.replace(/^ {1,2}|^\t/, ''));
        if (area.value.slice(area.selectionStart, area.selectionEnd).includes('\n')) return lines((l) => (l ? '  ' + l : l));
        return put(area.selectionStart, area.selectionEnd, '  ');
      }
      if (ev.key === 'Enter' && !ev.ctrlKey && !ev.altKey) {
        const c = caret(), ind = /^[ \t]*/.exec(c.before)[0], b = bare(c.before).trimEnd();
        const opens = /(?:\bthen|\bdo|\belse|\brepeat|\{|\bfunction\b[^()]*\([^()]*\))$/.test(b);
        if (!ind && !opens) return;
        ev.preventDefault();
        const shut = opens && !c.after.trim() && !/(?:\belse|\{|\brepeat)$/.test(b) && missingEnd() ? `\n${ind}end` : '';
        const text = '\n' + ind + (opens ? '  ' : '');
        put(area.selectionStart, area.selectionEnd, text + shut, [text.length, text.length]);
      }
    });
    area.addEventListener('keyup', (ev) => {   // (`end`, `else` and `until` step back out of their block)
      if (readOnly() || !/^[a-z]$/.test(ev.key)) return;
      const c = caret(), m = /^( {2,})(end|else|elseif|until)$/.exec(c.before);
      if (!m || c.after.trim()) return;
      const prev = area.value.slice(0, c.ls).split('\n').reverse().find((l) => l.trim());
      if (prev && /^ */.exec(prev)[0].length === m[1].length && !/(?:\bthen|\bdo|\belse|\brepeat|\{|\))\s*(?:--.*)?$/.test(prev)) put(c.ls, c.ls + 2, '', null), area.setSelectionRange(c.p - 2, c.p - 2);
    });
    let typed = false;
    area.addEventListener('beforeinput', (ev) => { typed = ev.inputType === 'insertText' || ev.inputType === 'deleteContentBackward'; });
    area.addEventListener('input', () => { draw(); if (typed) open(false); else close(); typed = false; helpNow(); });
    area.addEventListener('scroll', () => { scroll(); close(); });
    area.addEventListener('blur', () => setTimeout(close, 150));
    area.addEventListener('click', () => { close(); helpNow(); });
    document.addEventListener('selectionchange', () => { if (document.activeElement === area) helpNow(); });
    pick.addEventListener('mousedown', (ev) => { ev.preventDefault(); const l = ev.target.closest('li'); if (l) take(+l.dataset.i); });
    nums.addEventListener('click', (ev) => { const b = ev.target.closest('b, span'); if (b) go(+b.textContent); });
    if (window.ResizeObserver) new ResizeObserver(() => { metrics = null; draw(); }).observe(area);

    function setText(text) {   // (the whole text changed by a button: Ctrl+Z takes it back)
      const at = area.selectionStart, y = area.scrollTop;
      put(0, area.value.length, text);
      area.setSelectionRange(Math.min(at, text.length), Math.min(at, text.length));
      area.scrollTop = y;
      close(); draw();
    }
    function helpNow() {
      const c = caret(), here = probs.find((p) => p.line === c.line);
      let h = '';
      if (here) h = `<b class="${here.level}">Line ${here.line}</b> ${esc(here.text)}`;
      else {
        const word = (/[\w.:]*$/.exec(c.before) || [''])[0] + (/^\w*/.exec(c.after) || [''])[0], m = /\b(?:me:(\w+)|hod\.(\w[\w.]*))$/.exec(word), k = m ? { name: m[1] || m[2], me: !!m[1] } : callAt(c.before);
        const d = k && (k.me ? callsIn()[k.name] : (W.hod || {})[k.name]);
        if (d) h = `<code>${esc(k.me ? sig(k.name, d) : d.sig)}</code> ${esc(d.text)}`;
      }
      help.innerHTML = h || (readOnly() ? '' : '<span class="muted">' + (W.calls ? 'Write me: and a list opens with all it can do. Ctrl+Space opens it again.' : 'Write hod. and a list opens with all a level can do.') + '</span>');
    }
    function sig(name, d) {
      const p = (a) => { const [n, t] = a.split(':'); return n + (t.endsWith('?') ? '?' : ''); };
      return `me:${name}(${d.args.map(p).concat(d.options.length ? ['{' + d.options.map((o) => o.split(':')[0]).join(', ') + '}?'] : []).join(', ')})`;
    }
    function go(line) {
      const ls = area.value.split('\n'), n = Math.min(Math.max(1, line), ls.length);
      let p = 0;
      for (let i = 0; i < n - 1; i++) p += ls[i].length + 1;
      area.focus();
      area.setSelectionRange(p, p + ls[n - 1].length);
      const s = size();
      area.scrollTop = Math.max(0, (n - 1) * s.h - area.clientHeight / 2);
      area.scrollLeft = 0;
      helpNow();
    }
    function insertLine(text) {
      if (readOnly()) return;
      const c = caret(), le = c.p + c.after.length, blank = !(c.before + c.after).trim(), b = bare(c.before + c.after).trimEnd();
      const ind = /^[ \t]*/.exec(c.before + c.after)[0] + (/(?:\bthen|\bdo|\belse|\{|\bfunction\b[^()]*\([^()]*\))$/.test(b) ? '  ' : '');
      const t = text.split('\n').map((l) => (l ? ind + l : l)).join('\n');
      if (blank) put(c.ls, le, t); else put(le, le, '\n' + t);
    }
    draw(); helpNow();
    return { box, area, go, insertLine, setText, filled, sig, refresh: () => { close(); draw(); helpNow(); }, focus: () => area.focus(),
      words(w) { W = Object.assign({ shots: [], sounds: [], events: null, calls: null, hod: null }, w); lastText = null; draw(); helpNow(); },
      problems(list) { probs = (list || []).slice(); drawNums(); helpNow(); }, open: () => open(true), items: () => items };
  };
})();
