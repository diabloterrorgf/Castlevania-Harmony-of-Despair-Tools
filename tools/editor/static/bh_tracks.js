'use strict';
// One behaviour node's tracks on a seconds ruler (docs/research/EM_TIMELINE_EDITOR_PLAN.md §12.1): the Character
// Builder's move editor. Rows of spans (drag to move, drag an edge to resize, double-click an empty place to add, 0.05 s
// snap, no overlap in a row), a row of the cancel windows of the arrows leaving this node, and a row of instant events.
// It edits the host's node object in place and tells the host; selection is by object, so sorting keeps it.
//   const t = BhTracks.mount(el, {
//     node: () => the model node ({length, tracks: {anim, hit, move, invuln, events}}) or null,
//     rows: [{key, label}],                     (span rows, in order; "events" and "windows" are the special rows)
//     windows: () => [{ref, at, len, label}],   setWindow: (ref, at, len) => {},
//     newSpan: (key, at, len) => span or null,  (the host's defaults; null refuses)
//     text: (key, span) => caption,
//     select: sel => {}, selected: () => ({key, item}) | null,
//     change: () => {},  time: t => {}, now: () => t})
//   t.draw()
window.BhTracks = (function () {
  const SNAP = 0.05, LABEL_W = 92;
  const snap = v => Math.round(Math.round(v / SNAP) * SNAP * 1000) / 1000;
  const esc = s => String(s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
  const fmt = v => (Math.round(v * 100) / 100).toString();

  function mount(el, opt) {
    const T = {el, opt, drag: null, z: 300};
    el.classList.add('bh-tracks');

    function rowItems(key) {   // [{item, at, len}] of a row, sorted
      const n = opt.node();
      if (!n) return [];
      if (key === 'windows') return opt.windows().map(w => ({item: w.ref, at: w.at, len: w.len, label: w.label}));
      if (key === 'events') return (n.tracks.events || []).map(e => ({item: e, at: e.at, len: 0}));
      const a = n.tracks[key] || (n.tracks[key] = []);
      a.sort((x, y) => x.at - y.at);
      return a.map(s => ({item: s, at: s.at, len: s.len}));
    }

    function draw() {
      const n = opt.node();
      if (!n) { el.innerHTML = '<div class="muted small">Pick a node in the graph to see its tracks.</div>'; return; }
      const L = +n.length || 1;
      T.z = Math.max(140, Math.min(600, (Math.max(el.clientWidth, 500) - LABEL_W - 30) / L));
      const W = Math.ceil(L * T.z), sel = (opt.selected && opt.selected()) || {}, now = opt.now ? opt.now() : 0;
      let ticks = '';
      const step = T.z >= 300 ? 0.1 : 0.25;
      for (let t = 0; t <= L + 1e-9; t = Math.round((t + step) * 1000) / 1000)
        ticks += `<span class="bh-tick${Math.abs(t * 2 - Math.round(t * 2)) < 1e-6 ? ' major' : ''}" style="left:${t * T.z}px">${Math.abs(t * 2 - Math.round(t * 2)) < 1e-6 ? fmt(t) + ' s' : ''}</span>`;
      let h = `<div class="bh-row bh-ruler"><div class="bh-label small muted">seconds</div><div class="bh-lane" data-ruler style="width:${W}px">${ticks}</div></div>`;
      for (const r of opt.rows.concat([{key: 'windows', label: 'Cancel windows'}, {key: 'events', label: 'Events'}])) {
        h += `<div class="bh-row"><div class="bh-label small" title="${esc(r.title || '')}">${esc(r.label)}</div><div class="bh-lane" data-key="${r.key}" style="width:${W}px">`;
        rowItems(r.key).forEach((x, i) => {
          const on = sel.key === r.key && sel.item === x.item;
          const cap = r.key === 'windows' ? x.label : opt.text(r.key, x.item);
          if (r.key === 'events')
            h += `<div class="bh-ev${on ? ' sel' : ''}" data-key="events" data-i="${i}" style="left:${x.at * T.z - 7}px" title="${esc(cap)} at ${fmt(x.at)} s"><span>${esc(cap)}</span></div>`;
          else
            h += `<div class="bh-span k-${r.key}${on ? ' sel' : ''}" data-key="${r.key}" data-i="${i}" style="left:${x.at * T.z}px;width:${Math.max(4, x.len * T.z - 1)}px" title="${esc(cap)}: ${fmt(x.at)} to ${fmt(x.at + x.len)} s">` +
              `<i class="bh-grip l"></i><span>${esc(cap)}</span><i class="bh-grip r"></i></div>`;
        });
        h += '</div></div>';
      }
      h += `<div class="bh-now" style="left:${LABEL_W + now * T.z}px"></div>`;
      el.innerHTML = h;
    }

    function laneT(ev, lane) { const r = lane.getBoundingClientRect(); return (ev.clientX - r.left) / T.z; }

    el.addEventListener('pointerdown', ev => {
      if (ev.button > 0) return;
      const sp = ev.target.closest('.bh-span, .bh-ev'), lane = ev.target.closest('.bh-lane');
      if (lane && lane.dataset.ruler !== undefined) {
        const t = Math.max(0, Math.min(+opt.node().length, laneT(ev, lane)));
        opt.time && opt.time(snap(t));
        T.drag = {mode: 'scrub'};
        try { el.setPointerCapture(ev.pointerId); } catch (e) { /* (a synthetic pointer) */ }
        return draw();
      }
      if (!sp) return;
      const key = sp.dataset.key, x = rowItems(key)[+sp.dataset.i];
      const g = ev.target.closest('.bh-grip');
      T.drag = {mode: g ? (g.classList.contains('l') ? 'left' : 'right') : 'move', key, x, x0: ev.clientX, at0: x.at, len0: x.len,
                moved: false};
      ev.preventDefault();
      try { el.setPointerCapture(ev.pointerId); } catch (e) { /* (a synthetic pointer) */ }
    });
    el.addEventListener('pointermove', ev => {
      const d = T.drag;
      if (!d) return;
      if (d.mode === 'scrub') {
        const ruler = el.querySelector('[data-ruler]');   // (draw() replaced the lane pressed on: measure the live one)
        if (!ruler) return;
        opt.time && opt.time(snap(Math.max(0, Math.min(+opt.node().length, laneT(ev, ruler)))));
        const m = el.querySelector('.bh-now');
        if (m) m.style.left = (LABEL_W + opt.now() * T.z) + 'px';
        return;
      }
      if (Math.abs(ev.clientX - d.x0) > 3) d.moved = true;
      if (!d.moved) return;
      const L = +opt.node().length, dt = (ev.clientX - d.x0) / T.z;
      const others = rowItems(d.key).filter(o => o.item !== d.x.item);
      let lo = 0, hi = L;   // (the free room around it in its row)
      if (d.key !== 'events' && d.key !== 'windows')
        for (const o of others) {
          if (o.at + o.len <= d.at0 + 1e-9) lo = Math.max(lo, o.at + o.len);
          else if (o.at >= d.at0 + d.len0 - 1e-9) hi = Math.min(hi, o.at);
        }
      let at = d.at0, len = d.len0;
      if (d.mode === 'move') at = Math.max(lo, Math.min(hi - len, snap(d.at0 + dt)));
      else if (d.mode === 'right') len = Math.max(SNAP, Math.min(hi - at, snap(d.len0 + dt)));
      else { at = Math.max(lo, Math.min(d.at0 + d.len0 - SNAP, snap(d.at0 + dt))); len = snap(d.at0 + d.len0 - at); }
      at = snap(at); len = snap(len);
      if (d.key !== 'events' && d.key !== 'windows') {   // (a neighbour ending off the grid: never overlap it)
        if (at < lo - 1e-9) { if (d.mode === 'left') len = Math.round((len - (lo - at)) * 1000) / 1000; at = lo; }
        if (at + len > hi + 1e-9) { if (d.mode === 'move') at = Math.round((hi - len) * 1000) / 1000; else len = Math.round((hi - at) * 1000) / 1000; }
      }
      if (d.key === 'windows') opt.setWindow(d.x.item, at, len);
      else { d.x.item.at = at; if (d.key !== 'events') d.x.item.len = len; }
      d.changed = true;
      draw();
    });
    function endDrag() {
      const d = T.drag;
      T.drag = null;
      if (!d || d.mode === 'scrub') return;
      if (d.changed) opt.change();
      opt.select && opt.select({key: d.key, item: d.x.item});
      draw();
    }
    el.addEventListener('pointerup', endDrag);
    el.addEventListener('pointercancel', endDrag);
    el.addEventListener('dblclick', ev => {
      const lane = ev.target.closest('.bh-lane');
      if (!lane || !lane.dataset.key || lane.dataset.key === 'windows' || ev.target.closest('.bh-span, .bh-ev')) return;
      const key = lane.dataset.key, L = +opt.node().length, at = snap(Math.max(0, Math.min(L - SNAP, laneT(ev, lane))));
      let room = L - at;
      if (key !== 'events') {
        for (const o of rowItems(key)) {
          if (at >= o.at - 1e-9 && at < o.at + o.len - 1e-9) return;   // (inside a span)
          if (o.at > at) room = Math.min(room, o.at - at);
        }
      }
      const s = opt.newSpan(key, at, snap(Math.max(SNAP, Math.min(0.2, room))));
      if (!s) return;
      opt.select && opt.select({key, item: s});
      opt.change();
      draw();
    });
    T.draw = draw;
    draw();
    return {draw, _T: T};
  }

  if (!document.getElementById('bh-tracks-css')) {
    const st = document.createElement('style');
    st.id = 'bh-tracks-css';
    st.textContent = `.bh-tracks{position:relative;overflow-x:auto;border:1px solid var(--border,#555);border-radius:6px;padding:4px 0;background:var(--bg,#111);user-select:none;touch-action:none}
.bh-row{display:flex;align-items:stretch;min-height:24px;border-bottom:1px solid var(--border,#333)} .bh-row:last-of-type{border-bottom:0}
.bh-label{width:${LABEL_W}px;flex:none;padding:3px 6px;box-sizing:border-box}
.bh-lane{position:relative;flex:none;min-height:24px;background:repeating-linear-gradient(90deg,transparent 0 14px,rgba(128,128,128,.07) 14px 15px)}
.bh-ruler .bh-lane{cursor:col-resize;background:none} .bh-tick{position:absolute;top:0;height:100%;border-left:1px solid var(--border,#444);font-size:10px;color:var(--muted,#999);padding-left:2px}
.bh-tick.major{border-left-color:var(--muted,#888)}
.bh-span{position:absolute;top:2px;bottom:2px;border-radius:4px;background:var(--panel,#333);border:1px solid var(--muted,#888);font-size:11px;overflow:hidden;white-space:nowrap;cursor:grab;display:flex;align-items:center}
.bh-span span{padding:0 7px;overflow:hidden;text-overflow:ellipsis;pointer-events:none}
.bh-span.k-hit{background:rgba(230,80,80,.35);border-color:#e55} .bh-span.k-move{background:rgba(80,160,230,.3);border-color:#59d}
.bh-span.k-invuln{background:rgba(230,200,80,.3);border-color:#db4} .bh-span.k-windows{background:rgba(140,220,140,.25);border-color:#6c6}
.bh-span.k-anim{background:rgba(170,130,230,.3);border-color:#a8e}
.bh-span.sel,.bh-ev.sel{outline:2px solid var(--acc,#6af);outline-offset:1px}
.bh-grip{position:absolute;top:0;bottom:0;width:6px;cursor:ew-resize} .bh-grip.l{left:0} .bh-grip.r{right:0}
.bh-ev{position:absolute;top:4px;width:14px;height:14px;transform:rotate(45deg);background:var(--acc,#6af);cursor:grab}
.bh-ev span{position:absolute;left:14px;top:-6px;transform:rotate(-45deg);font-size:10px;white-space:nowrap;pointer-events:none;color:var(--fg,#eee)}
.bh-now{position:absolute;top:0;bottom:0;width:0;border-left:2px solid var(--attack,#e55);pointer-events:none}`;
    document.head.appendChild(st);
  }
  return {mount};
})();
