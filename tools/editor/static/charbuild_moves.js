'use strict';
// Build a Character: the Moves panel (tools/charhost/movelib.py, docs/research/charhost/CHARACTER_PARTS_LATER_STEPS.md
// §3). Scripted moves from the library, each with its trigger, settings and animations; the parts file's "moves" list.
//   CharMoves.mount(el, {frame: () => frame key, anims: () => [body animation names], change: () => {}})
//   CharMoves.value() -> the "moves" list; CharMoves.set(list) (a loaded parts file); CharMoves.refresh() (frame or body
//   changed: the slot meter and the animation lists); CharMoves.room() -> the script slots and borrowed moves still free
// Native moves from another character (tools/charhost/nativemoves.py, spec v0.31 "borrow"): the "Native move from another
// character" picker (donor, move, input) adds {"native": {"from", "state"}, "trigger"} entries; each takes one slot.
window.CharMoves = (function () {
  const M = {el: null, opt: null, cat: [], triggers: {}, slots: {}, on: {}, order: [], cfg: {}, nat: [], natives: [],
             pick: {}};
  const MAX_NATIVES = 8;   // (the proxy's borrows per character)
  const esc = s => String(s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));

  // (the picks in the order they were picked or loaded: the runner declares their states in this order)
  function chosen() { return M.order.map(id => M.cat.find(h => h.id === id)).filter(h => h && M.on[h.id]); }
  function usedSlots() {   // (with the moves of your own: opt.extra())
    return chosen().reduce((n, h) => n + h.states, 0) + M.natives.length + ((M.opt && M.opt.extra) ? M.opt.extra() : 0);
  }
  // (opt.borrowed(): the states of other characters the Mechanics section takes, under the same limit)
  function borrowCap() { return MAX_NATIVES - ((M.opt && M.opt.borrowed) ? M.opt.borrowed() : 0); }
  function room() { return {slots: freeSlots() - usedSlots(), borrows: borrowCap() - M.natives.length}; }
  function freeSlots() { return M.slots[M.opt.frame()] || 0; }
  function trig(h) { return (M.cfg[h.id] && M.cfg[h.id].trigger) || h.trigger; }
  function natOf(n) { return M.nat.find(e => e.from === n.from && e.state === n.state); }
  function natKey(n) { return n.from + ':' + n.state; }
  function takenTriggers() {   // {trigger: who} over the library picks and the native moves
    const t = {};
    chosen().forEach(h => { t[trig(h)] = h.id; });
    M.natives.forEach(n => { t[n.trigger] = natKey(n); });
    return t;
  }

  function value() {
    return chosen().map(h => {
      const c = M.cfg[h.id] || {}, out = {id: h.id};
      const params = {};
      Object.keys(h.params).forEach(k => {
        if (c.params && c.params[k] !== undefined && c.params[k] !== h.params[k].default) params[k] = c.params[k];
      });
      if (Object.keys(params).length) out.params = params;
      if (trig(h) !== h.trigger) out.trigger = trig(h);
      const anims = {};
      Object.keys(h.motions).forEach(k => { if (c.anims && c.anims[k] !== undefined) anims[k] = c.anims[k]; });
      if (Object.keys(anims).length) out.anims = anims;
      return out;
    }).concat(M.natives.map(n => {
      const out = {native: {from: n.from, state: n.state}, trigger: n.trigger};
      if (n.anims && Object.keys(n.anims).length) out.anims = Object.assign({}, n.anims);
      return out;
    }));
  }

  function set(list) {
    M.on = {};
    M.order = [];
    M.cfg = {};
    M.natives = [];
    (list || []).forEach(m => {
      if (m && m.native && typeof m.native === 'object') {   // (a native move in the list the page offers, each once)
        const e = natOf(m.native);
        if (e && !M.natives.some(n => natKey(n) === natKey(e)) && M.natives.length < MAX_NATIVES)
          M.natives.push({from: e.from, state: e.state, trigger: e.triggers.includes(m.trigger) ? m.trigger : e.trigger,
                          anims: (m.anims && typeof m.anims === 'object' && !Array.isArray(m.anims)) ?
                            Object.fromEntries(Object.entries(m.anims).filter(([k, v]) => e.motions.includes(+k) &&
                              Number.isInteger(v))) : {}});
        return;
      }
      if (!m || !M.cat.some(h => h.id === m.id) || M.on[m.id]) return;
      M.on[m.id] = true;
      M.order.push(m.id);
      M.cfg[m.id] = {params: goodParams(M.cat.find(h => h.id === m.id), m.params), trigger: m.trigger, anims: Object.assign({}, m.anims || {})};
    });
    draw();
  }

  // The settings of a parts file (other people's files too) that a move has, each a value its control can hold.
  function goodParams(h, params) {
    const out = {};
    Object.entries(h.params || {}).forEach(([k, d]) => {
      const v = params && typeof params === 'object' && Object.hasOwn(params, k) ? params[k] : undefined;
      if (d.kind === 'bool' ? typeof v === 'boolean' : typeof v === 'number' && v >= d.min && v <= d.max) out[k] = v;
    });
    return out;
  }

  function paramInput(h, k, d, v) {
    const id = 'cm-' + h.id + '-' + k;
    if (d.kind === 'bool')
      return '<label title="' + esc(d.label) + '"><input type="checkbox" id="' + id + '" data-m="' + h.id + '" data-p="' + k +
        '"' + (v ? ' checked' : '') + '> ' + esc(d.label) + '</label>';
    const step = d.whole ? 1 : (d.max - d.min) / 100;
    return '<label title="' + esc(d.label) + '">' + esc(d.label) + ' <input type="range" id="' + id + '" data-m="' + h.id +
      '" data-p="' + k + '" min="' + d.min + '" max="' + d.max + '" step="' + step + '" value="' + esc(v) + '"><span class="small" id="' +
      id + '-v">' + (d.whole ? esc(v) : (+v).toFixed(2)) + '</span></label>';
  }

  function draw() {
    if (!M.el) return;
    const used = usedSlots(), free = freeSlots(), anims = (M.opt.anims && M.opt.anims()) || [];
    const taken = takenTriggers();
    let html = '<div class="cb-row small"><b class="' + (used > free ? 'bad' : 'ok') + '">' + used + ' of ' + free +
      ' script slots</b><span class="muted">Each move with a pose takes one of the frame\'s free state slots.</span></div>';
    for (const h of M.cat) {
      const on = !!M.on[h.id], c = M.cfg[h.id] || {};
      const full = !on && h.states > 0 && used + h.states > free;
      const clash = !on && h.triggers.every(t => taken[t]);
      const why = full ? 'no free slot left on this frame' : clash ? 'its triggers are all taken by other moves' : '';
      html += '<div class="cb-part" style="margin:6px 0;padding:6px 10px"><div class="cb-row"><label><input type="checkbox" data-on="' +
        h.id + '"' + (on ? ' checked' : '') + (why ? ' disabled' : '') + '> <b>' + esc(h.name) + '</b></label>' +
        '<span class="muted small">' + esc(h.summary) + (why ? ' (' + esc(why) + ')' : '') + '</span></div>';
      if (on) {
        html += '<div class="cb-row small"><label>Trigger <select data-trig="' + h.id + '">' + h.triggers.map(t =>
          '<option value="' + t + '"' + (t === trig(h) ? ' selected' : '') + (taken[t] && taken[t] !== h.id ? ' disabled' : '') +
          '>' + esc(M.triggers[t] || t) + (taken[t] && taken[t] !== h.id ? ' (taken)' : '') + '</option>').join('') + '</select></label></div>';
        html += '<div class="cb-row small">' + Object.entries(h.params).map(([k, d]) =>
          paramInput(h, k, d, c.params && c.params[k] !== undefined ? c.params[k] : d.default)).join('') + '</div>';
        html += '<div class="cb-row small">' + Object.entries(h.motions).map(([k, d]) =>
          '<label>' + esc(d.label || k) + ' <select data-anim="' + h.id + '" data-k="' + k + '"><option value="">auto (the body\'s motion ' +
          d.fallback.join(' / ') + ')</option>' + anims.map((n, i) => '<option value="' + i + '"' +
          (c.anims && c.anims[k] === i ? ' selected' : '') + '>' + i + ' ' + esc(n) + '</option>').join('') +
          '</select></label>').join('') + '</div>';
      }
      html += '</div>';
    }
    html += drawNatives(used, free, taken, anims);
    M.el.innerHTML = html;
  }

  // The "Native move from another character" picker and the native moves picked
  function drawNatives(used, free, taken, anims) {
    if (!M.nat.length) return '';
    const donors = [...new Set(M.nat.map(e => e.from))];
    if (!donors.includes(M.pick.from)) M.pick.from = donors[0];
    const moves = M.nat.filter(e => e.from === M.pick.from);
    if (!moves.some(e => e.state === M.pick.state)) M.pick.state = moves[0].state;
    const e = natOf(M.pick);
    const freeTrig = e.triggers.filter(t => !taken[t]);
    if (!freeTrig.includes(M.pick.trigger)) M.pick.trigger = freeTrig.includes(e.trigger) ? e.trigger : freeTrig[0];
    const cap = Math.min(borrowCap(), free);
    const why = M.natives.some(n => natKey(n) === natKey(e)) ? 'already picked' :
      used + 1 > free ? 'no free slot left on this frame' : M.natives.length >= cap ? 'at most ' + cap + ' native moves' :
      !freeTrig.length ? 'its inputs are all taken by other moves' : '';
    const name = s => (M.opt.names && M.opt.names()[s]) || s;
    let html = '<div class="cb-part" style="margin:6px 0;padding:6px 10px"><div class="cb-row"><b>Native move from another ' +
      'character</b><span class="muted small">That character\'s own game code for the move, run on this frame (it needs ' +
      'their module installed). Each takes one slot.</span></div>' +
      '<div class="cb-row small"><label>Character <select data-nat-from>' + donors.map(d => '<option value="' + esc(d) + '"' +
      (d === M.pick.from ? ' selected' : '') + '>' + esc(name(d)) + '</option>').join('') + '</select></label>' +
      '<label>Move <select data-nat-state>' + moves.map(m => '<option value="' + m.state + '"' + (m.state === M.pick.state ?
      ' selected' : '') + '>' + esc(m.label) + (m.tested ? '' : ' (not tested in game yet)') + '</option>').join('') +
      '</select></label><label>Input <select data-nat-trig>' + e.triggers.map(t => '<option value="' + t + '"' +
      (t === M.pick.trigger ? ' selected' : '') + (taken[t] ? ' disabled' : '') + '>' + esc(M.triggers[t] || t) +
      (taken[t] ? ' (taken)' : '') + '</option>').join('') + '</select></label>' +
      '<button type="button" data-nat-add' + (why ? ' disabled title="' + esc(why) + '"' : '') + '>Add</button>' +
      (why ? '<span class="muted">(' + esc(why) + ')</span>' : '') + '</div>' +
      '<div class="muted small">' + esc(e.note) + '</div>';
    M.natives.forEach((n, i) => {
      const d = natOf(n);
      html += '<div class="cb-row small" data-nat-row="' + i + '"><b>' + esc(d.label) + '</b><span class="' +
        (d.tested ? 'ok' : 'muted') + '">' + (d.tested ? 'tested in game' : 'not tested in game yet') + '</span>' +
        '<label>Input <select data-nat-retrig="' + i + '">' + d.triggers.map(t => '<option value="' + t + '"' +
        (t === n.trigger ? ' selected' : '') + (taken[t] && taken[t] !== natKey(n) ? ' disabled' : '') + '>' +
        esc(M.triggers[t] || t) + (taken[t] && taken[t] !== natKey(n) ? ' (taken)' : '') + '</option>').join('') +
        '</select></label>' + d.motions.map(mo => '<label>motion ' + mo + ' <select data-nat-anim="' + i + '" data-k="' +
        mo + '"><option value="">auto (the body\'s motion ' + mo + ')</option>' + anims.map((a, j) => '<option value="' + j +
        '"' + (n.anims && n.anims[mo] === j ? ' selected' : '') + '>' + j + ' ' + esc(a) + '</option>').join('') +
        '</select></label>').join('') + '<button type="button" data-nat-del="' + i + '">Remove</button></div>';
    });
    return html + '</div>';
  }

  // The frame or body changed (the page calls this once its new plan is in): picks past the body's animations go back
  // to auto, as their selects show. (Not in set(): a loaded file's picks are for the file's body, whose plan comes later.)
  function refresh() {
    const anims = (M.opt && M.opt.anims && M.opt.anims()) || [];
    if (anims.length) {
      Object.values(M.cfg).forEach(c => Object.keys(c.anims || {}).forEach(k => { if (c.anims[k] >= anims.length) delete c.anims[k]; }));
      M.natives.forEach(n => Object.keys(n.anims || {}).forEach(k => { if (n.anims[k] >= anims.length) delete n.anims[k]; }));
    }
    draw();
  }

  function cfg(id) { return M.cfg[id] || (M.cfg[id] = {params: {}, anims: {}}); }
  function changed() { if (M.opt.change) M.opt.change(); }

  function onNative(t) {   // (the native picker's controls: true when the event was one of them)
    const d = t.dataset;
    if (d.natFrom !== undefined) { M.pick = {from: t.value}; draw(); return true; }
    if (d.natState !== undefined) { M.pick.state = parseInt(t.value, 10); M.pick.trigger = undefined; draw(); return true; }
    if (d.natTrig !== undefined) { M.pick.trigger = t.value; return true; }
    if (d.natRetrig !== undefined) { M.natives[+d.natRetrig].trigger = t.value; draw(); changed(); return true; }
    if (d.natAnim !== undefined) {
      const n = M.natives[+d.natAnim];
      if (t.value === '') delete n.anims[d.k]; else n.anims[d.k] = parseInt(t.value, 10);
      changed();
      return true;
    }
    return false;
  }
  function onClick(e) {
    const t = e.target, d = t.dataset || {};
    if (d.natAdd !== undefined && !t.disabled) {
      const x = natOf(M.pick);
      if (!x || !M.pick.trigger) return;
      M.natives.push({from: x.from, state: x.state, trigger: M.pick.trigger, anims: {}});
      draw();
      changed();
    } else if (d.natDel !== undefined) {
      M.natives.splice(+d.natDel, 1);
      draw();
      changed();
    }
  }

  function onEvent(e) {
    const t = e.target;
    if (onNative(t)) return;
    if (t.dataset.on) {
      M.on[t.dataset.on] = t.checked;
      M.order = M.order.filter(id => id !== t.dataset.on);
      if (t.checked) {
        // (its trigger taken by a picked move: switch to the first free one, as the builder refuses two on one)
        const h = M.cat.find(x => x.id === t.dataset.on);
        const taken = Object.keys(takenTriggers());
        if (taken.includes(trig(h))) {
          const free = h.triggers.find(x => !taken.includes(x));
          if (free) cfg(h.id).trigger = free;
        }
        M.order.push(t.dataset.on);
      }
      draw();
      return changed();
    }
    if (t.dataset.trig) {
      cfg(t.dataset.trig).trigger = t.value;
      draw();
      return changed();
    }
    if (t.dataset.anim) {
      const c = cfg(t.dataset.anim);
      if (t.value === '') delete c.anims[t.dataset.k];
      else c.anims[t.dataset.k] = parseInt(t.value, 10);
      return changed();
    }
    if (t.dataset.p) {
      const h = M.cat.find(x => x.id === t.dataset.m), d = h.params[t.dataset.p];
      const v = d.kind === 'bool' ? t.checked : d.whole ? parseInt(t.value, 10) : parseFloat(t.value);
      cfg(h.id).params[t.dataset.p] = v;
      const out = document.getElementById(t.id + '-v');
      if (out) out.textContent = d.whole ? v : (+v).toFixed(2);
      return changed();
    }
  }

  async function mount(el, opt) {
    M.el = el;
    M.opt = opt || {};
    el.addEventListener('change', onEvent);
    el.addEventListener('input', e => { if (e.target.type === 'range') onEvent(e); });
    el.addEventListener('click', onClick);
    try {
      const r = await fetch('/api/charbuild/moves', {cache: 'no-store'});
      if (!r.ok) throw new Error('moves: ' + r.status);
      const j = await r.json();
      M.cat = j.moves;
      M.triggers = j.triggers;
      M.slots = j.slots;
      M.nat = j.natives || [];
    } catch (e) {
      el.textContent = 'The move library is not available: ' + e.message;
      return;
    }
    draw();
  }

  return {mount, value, set, refresh, room, _M: M};
})();
