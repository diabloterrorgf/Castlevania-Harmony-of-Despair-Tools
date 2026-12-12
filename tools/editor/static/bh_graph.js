'use strict';
// The behaviour graph view (docs/research/EM_TIMELINE_EDITOR_PLAN.md §12.1, §12.4): nodes and arrows in an SVG, shared
// by the Character Builder (a custom move's nodes; arrows = inputs and cancels, dashed = "when it ends") and the Enemy
// Maker's Timeline tab (lanes as nodes; arrows = goto blocks and lane ends). It holds no data of its own: every draw
// asks the host for the nodes and arrows, and every gesture is a callback.
//   const g = BhGraph.mount(el, {
//     nodes: () => [{id, label, sub?, start?: true (the "*" node), bad?: true}],
//     edges: () => [{id, from, to, label?, dashed?: true, bad?: true}],
//     pos: id => [x, y] or null (null: laid out by depth), setPos: (id, x, y) => {},   (dragging a node)
//     connect: (from, to) => {},        (a drag from a node's port onto another node, or onto itself)
//     select: sel => {}, selected: () => {node: id} | {edge: id} | null,
//     readonly: false})
//   g.draw()   (the host's data changed)
window.BhGraph = (function () {
  const NS = 'http://www.w3.org/2000/svg', W = 132, H = 40, SW = 54, GAP_X = 70, GAP_Y = 22, MAXPOS = 5000;   // (MAXPOS: the server's layout limit)
  const esc = s => String(s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));

  function layout(nodes, edges, pos) {   // {id: [x, y]}: the host's places, else columns by depth from the start nodes
    const out = {}, depth = {}, todo = nodes.filter(n => n.start).map(n => n.id);
    todo.forEach(id => { depth[id] = 0; });
    for (let i = 0; i < todo.length; i++)
      for (const e of edges) if (e.from === todo[i] && depth[e.to] === undefined) { depth[e.to] = depth[todo[i]] + 1; todo.push(e.to); }
    const rows = {};
    for (const n of nodes) {
      const p = pos(n.id);
      if (p && Number.isFinite(p[0]) && Number.isFinite(p[1])) { out[n.id] = [p[0], p[1]]; continue; }
      const d = depth[n.id] === undefined ? (Math.max(0, ...Object.values(depth)) + 1) : depth[n.id];
      rows[d] = (rows[d] || 0) + 1;
      out[n.id] = [20 + d * (W + GAP_X), 16 + (rows[d] - 1) * (H + GAP_Y)];
    }
    return out;
  }
  function size(n) { return n.start ? [SW, H] : [W, H]; }
  function port(n, p) { const [w, h] = size(n); return [p[0] + w, p[1] + h / 2]; }

  function mount(el, opt) {
    const G = {el, opt, drag: null, at: {}};
    el.classList.add('bh-graph');
    el.innerHTML = '';
    const svg = document.createElementNS(NS, 'svg');
    svg.setAttribute('class', 'bh-graph-svg');
    el.appendChild(svg);
    G.svg = svg;

    function pt(ev) { const r = svg.getBoundingClientRect(); return [ev.clientX - r.left, ev.clientY - r.top]; }
    function nodeAt(x, y) {
      for (const n of G.nodes || []) {
        const p = G.at[n.id], [w, h] = size(n);
        if (p && x >= p[0] - 4 && x <= p[0] + w + 4 && y >= p[1] - 4 && y <= p[1] + h + 4) return n;
      }
      return null;
    }

    function arrow(a, b, e, i, pair) {   // the path of one arrow and the place of its label
      const na = G.byId[a], nb = G.byId[b], pa = G.at[a], pb = G.at[b];
      const [wa, ha] = size(na), [wb, hb] = size(nb);
      if (a === b) {   // (a loop over the node's top)
        const x = pa[0] + wa * 0.65, y = pa[1], k = 26 + 12 * i;
        return {d: `M${x - 18},${y} C${x - 30},${y - k} ${x + 30},${y - k} ${x + 18},${y}`, lx: x, ly: y - k * 0.75};
      }
      const ax = pa[0] + wa, ay = pa[1] + ha / 2, bx = pb[0], by = pb[1] + hb / 2;
      const back = bx < ax + 10;
      const bend = (pair ? 18 : 0) + 14 * i;
      if (back) {   // (an arrow going left: below both nodes)
        const y = Math.max(pa[1] + ha, pb[1] + hb) + 18 + bend;
        const sx = pa[0] + wa / 2, ex = pb[0] + wb / 2;
        return {d: `M${sx},${pa[1] + ha} C${sx},${y} ${ex},${y} ${ex},${pb[1] + hb}`, lx: (sx + ex) / 2, ly: y - 4};
      }
      const mx = (ax + bx) / 2, my = (ay + by) / 2 - bend;
      return {d: `M${ax},${ay} Q${mx},${my - bend} ${bx},${by}`, lx: mx, ly: my - bend / 2 - 4};
    }

    function draw() {
      const nodes = G.nodes = opt.nodes(), edges = opt.edges(), sel = (opt.selected && opt.selected()) || {};
      G.byId = Object.fromEntries(nodes.map(n => [n.id, n]));
      G.at = layout(nodes, edges, opt.pos || (() => null));
      let maxX = 200, maxY = 80;
      for (const n of nodes) { const p = G.at[n.id], [w, h] = size(n); maxX = Math.max(maxX, p[0] + w + 40); maxY = Math.max(maxY, p[1] + h + 60); }
      svg.setAttribute('width', maxX);
      svg.setAttribute('height', maxY);
      let s = '<defs><marker id="bh-arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">' +
        '<path d="M0,0 L10,5 L0,10 z" class="bh-arrowhead"/></marker></defs>';
      const count = {};
      for (const e of edges) {
        if (!G.byId[e.from] || !G.byId[e.to]) continue;
        const k = e.from + '\u0000' + e.to, i = count[k] = (count[k] === undefined ? 0 : count[k] + 1);
        const pair = edges.some(o => o.from === e.to && o.to === e.from && e.from !== e.to);
        const a = arrow(e.from, e.to, e, i, pair);
        const on = sel.edge !== undefined && sel.edge === e.id;
        s += `<g class="bh-edge${on ? ' sel' : ''}${e.dashed ? ' dashed' : ''}${e.bad ? ' bad' : ''}" data-edge="${esc(e.id)}">` +
          `<path d="${a.d}" class="bh-hit"/><path d="${a.d}" class="bh-line" marker-end="url(#bh-arr)"/>` +
          (e.label ? `<text x="${a.lx}" y="${a.ly}" class="bh-elabel">${esc(e.label)}</text>` : '') + '</g>';
      }
      for (const n of nodes) {
        const p = G.at[n.id], [w, h] = size(n), on = sel.node !== undefined && sel.node === n.id;
        const [px, py] = port(n, p);
        s += `<g class="bh-node${n.start ? ' start' : ''}${on ? ' sel' : ''}${n.bad ? ' bad' : ''}" data-node="${esc(n.id)}" transform="translate(${p[0]},${p[1]})">` +
          `<rect width="${w}" height="${h}" rx="${n.start ? h / 2 : 7}"/>` +
          `<text x="${w / 2}" y="${n.sub ? 16 : h / 2 + 4}" class="bh-nlabel">${esc(n.label)}</text>` +
          (n.sub ? `<text x="${w / 2}" y="31" class="bh-nsub">${esc(n.sub)}</text>` : '') + '</g>' +
          (opt.readonly ? '' : `<circle cx="${px}" cy="${py}" r="6" class="bh-port" data-port="${esc(n.id)}"><title>Drag to another node to add an arrow</title></circle>`);
      }
      if (G.drag && G.drag.mode === 'link' && G.drag.to) {
        const [x0, y0] = port(G.byId[G.drag.id], G.at[G.drag.id]);
        s += `<path d="M${x0},${y0} L${G.drag.to[0]},${G.drag.to[1]}" class="bh-ghost" marker-end="url(#bh-arr)"/>`;
      }
      svg.innerHTML = s;
    }

    svg.addEventListener('pointerdown', ev => {
      if (ev.button > 0) return;
      const t = ev.target, pd = t.closest('[data-port]'), nd = t.closest('[data-node]'), ed = t.closest('[data-edge]');
      const [x, y] = pt(ev);
      if (pd && !opt.readonly) {
        G.drag = {mode: 'link', id: pd.dataset.port, to: [x, y], x0: x, y0: y, moved: false};
      } else if (nd) {
        const id = nd.dataset.node, p = G.at[id];
        G.drag = {mode: 'move', id, dx: x - p[0], dy: y - p[1], x0: x, y0: y, moved: false};
      } else if (ed) {
        opt.select && opt.select({edge: ed.dataset.edge});
        return draw();
      } else {
        opt.select && opt.select(null);
        return draw();
      }
      ev.preventDefault();
      try { svg.setPointerCapture(ev.pointerId); } catch (e) { /* (a synthetic pointer) */ }
    });
    svg.addEventListener('pointermove', ev => {
      const d = G.drag;
      if (!d) return;
      const [x, y] = pt(ev);
      if (Math.abs(x - d.x0) + Math.abs(y - d.y0) > 3) d.moved = true;
      if (d.mode === 'link') { if (d.moved) { d.to = [x, y]; draw(); } return; }
      if (!d.moved || opt.readonly) return;
      G.at[d.id] = [Math.max(0, Math.min(MAXPOS, Math.round(x - d.dx))), Math.max(0, Math.min(MAXPOS, Math.round(y - d.dy)))];
      const g = svg.querySelector(`[data-node="${CSS.escape(d.id)}"]`);
      if (g) g.setAttribute('transform', `translate(${G.at[d.id][0]},${G.at[d.id][1]})`);
    });
    svg.addEventListener('pointerup', ev => {
      const d = G.drag;
      G.drag = null;
      if (!d) return;
      const [x, y] = pt(ev);
      if (d.mode === 'link') {
        if (!d.moved) { opt.select && opt.select({node: d.id}); return draw(); }   // (a plain click on the port: no self arrow)
        const n = nodeAt(x, y);
        if (n && !n.start && opt.connect) opt.connect(d.id, n.id);
        return draw();
      }
      if (d.moved && !opt.readonly) { opt.setPos && opt.setPos(d.id, G.at[d.id][0], G.at[d.id][1]); return draw(); }
      opt.select && opt.select({node: d.id});
      draw();
    });
    svg.addEventListener('pointercancel', () => { G.drag = null; draw(); });
    G.draw = draw;
    draw();
    return {draw, _G: G};
  }

  // (the styles, once: plain CSS variables of the page, so both pages' themes apply)
  if (!document.getElementById('bh-graph-css')) {
    const st = document.createElement('style');
    st.id = 'bh-graph-css';
    st.textContent = `.bh-graph{overflow:auto;border:1px solid var(--border,#555);border-radius:6px;background:var(--bg,#111);max-height:360px;min-height:120px}
.bh-graph-svg{display:block;user-select:none;touch-action:none}
.bh-node rect{fill:var(--panel,#222);stroke:var(--border,#666);stroke-width:1.5}
.bh-node.start rect{fill:var(--acc,#58a);stroke:var(--acc,#58a)} .bh-node.start .bh-nlabel{fill:var(--bg,#111)}
.bh-node.sel rect{stroke:var(--acc,#6af);stroke-width:3} .bh-node.bad rect{stroke:var(--attack,#e55)}
.bh-node{cursor:grab} .bh-nlabel{fill:var(--fg,#eee);font:600 12px sans-serif;text-anchor:middle;pointer-events:none}
.bh-nsub{fill:var(--muted,#999);font:10px sans-serif;text-anchor:middle;pointer-events:none}
.bh-port{fill:var(--bg,#111);stroke:var(--acc,#6af);stroke-width:2;cursor:crosshair}
.bh-edge .bh-line{fill:none;stroke:var(--muted,#999);stroke-width:1.6} .bh-edge.dashed .bh-line{stroke-dasharray:5 4}
.bh-edge .bh-hit{fill:none;stroke:transparent;stroke-width:12;cursor:pointer}
.bh-edge.sel .bh-line{stroke:var(--acc,#6af);stroke-width:2.6} .bh-edge.bad .bh-line{stroke:var(--attack,#e55)}
.bh-arrowhead{fill:var(--muted,#999)} .bh-elabel{fill:var(--fg,#eee);font:11px sans-serif;text-anchor:middle;paint-order:stroke;stroke:var(--bg,#111);stroke-width:3px;pointer-events:none}
.bh-ghost{fill:none;stroke:var(--acc,#6af);stroke-width:2;stroke-dasharray:4 3}`;
    document.head.appendChild(st);
  }
  return {mount};
})();
