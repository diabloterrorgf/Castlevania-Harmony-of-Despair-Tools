// In-page suite for "Make your own move" in Build a Character (/charbuild; charbuild_custom.js, bh_graph.js,
// bh_tracks.js), run by tools/modloader/test_charbuild_page.py after tests/charbuild.js on a fresh page. Adds a move,
// connects nodes in the graph, drags spans on the tracks, sees the Mod Loader's check and Lua, picks an animation,
// previews, and keeps everything through the parts file (save and reload). The build call is caught (nothing added).
(async () => {
  const out = [], wait = ms => new Promise(r => setTimeout(r, ms));
  const ok = (name, cond, info) => out.push([name, !!cond, info === undefined ? '' : String(info)]);
  const until = async (f, ms = 20000) => { for (let t = 0; t < ms; t += 100) { if (f()) return true; await wait(100); } return false; };
  const P = (el, type, x, y, extra) => el.dispatchEvent(new PointerEvent(type, Object.assign({bubbles: true, cancelable: true,
    clientX: x, clientY: y, button: 0, pointerId: 1, pointerType: 'mouse'}, extra || {})));
  const mid = el => { const r = el.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; };
  const box = $('cb-custom'), M = CharCustom._M;
  const res = () => M.result;
  const checked = () => until(() => M.result && !M.result.pending);
  const click = sel => box.querySelector(sel).click();
  const svg = () => box.querySelector('.bh-graph-svg');
  const nodeEl = id => box.querySelector('.bh-node[data-node="' + id + '"]');
  const fire = (el, v) => { el.value = v; el.dispatchEvent(new Event('change', {bubbles: true})); };
  try {
    await until(() => CB.plan && $('cb-moves-lib').textContent.includes('script slots'));
    ok('the panel is on the page with its New move button', !!box.querySelector('[data-cc-new]'));
    const slots0 = +(/(\d+) of \d+ script slots/.exec($('cb-moves-lib').textContent) || [])[1];
    click('[data-cc-new]');
    ok('New move: one custom entry', CharCustom.value().length === 1 && CharCustom.value()[0].custom.id === 'move1',
       JSON.stringify(CharCustom.value()).slice(0, 200));
    ok('the slot meter counts its node', new RegExp((slots0 + 1) + ' of \\d+ script slots').test($('cb-moves-lib').textContent),
       $('cb-moves-lib').textContent.slice(0, 60));
    ok('the Mod Loader checks it: OK, one state', await until(() => res() && res().states === 1), JSON.stringify(res()).slice(0, 300));
    ok('the Lua it makes is shown', box.querySelector('.cc-lua') && box.querySelector('.cc-lua').textContent.includes('"cm-move1-1-attack"'));
    ok('the graph: the start node, the node and the arrow', nodeEl('*') && nodeEl('attack') &&
       box.querySelector('.bh-edge[data-edge="e0"]'));

    // a second node, connected from the first by dragging from its port: a cancel arrow with a window
    click('[data-cc-addnode]');
    ok('Add node: node1', M.list[0].model.nodes.length === 2 && M.list[0].model.nodes[1].name === 'node1');
    const port = box.querySelector('.bh-port[data-port="attack"]');
    const [px, py] = mid(port), [tx, ty] = mid(nodeEl('node1'));
    P(port, 'pointerdown', px, py);
    P(svg(), 'pointermove', (px + tx) / 2, (py + ty) / 2);
    P(svg(), 'pointerup', tx, ty);
    const e1 = M.list[0].model.edges[1];
    ok('dragging from a port onto a node adds a cancel arrow', e1 && e1.from === 'attack' && e1.to === 'node1' &&
       Array.isArray(e1.window) && e1.window[0] + e1.window[1] <= 0.5 + 1e-9, JSON.stringify(e1));
    ok('the arrow\'s inspector shows its window', !!box.querySelector('[data-ef="wat"]') && !!box.querySelector('[data-ef="button"]'));
    ok('the check takes both nodes', await until(() => res() && res().states === 2), JSON.stringify(res()).slice(0, 300));
    const p2 = box.querySelector('.bh-port[data-port="attack"]'), [qx, qy] = mid(p2), nE = M.list[0].model.edges.length;
    P(p2, 'pointerdown', qx, qy);
    P(svg(), 'pointermove', qx + 1, qy);
    P(svg(), 'pointerup', qx + 1, qy);
    ok('a plain click on a port adds no arrow (no self arrow)', M.list[0].model.edges.length === nE,
       JSON.stringify(M.list[0].model.edges));

    // a refusal shown where it is: an air start into a ground node
    const hit0 = box.querySelector('.bh-edge[data-edge="e0"] .bh-hit');
    P(hit0, 'pointerdown', ...mid(hit0));
    await wait(50);
    let where = box.querySelector('[data-ef="where"]');
    ok('clicking the start arrow opens its inspector', !!where);
    if (where) fire(where, 'air');
    ok('an air start into a ground node: refused, the node marked', await until(() => res() && res().error &&
       res().error.includes('air node')) && await until(() => nodeEl('attack').classList.contains('bad')), JSON.stringify(res()));
    where = box.querySelector('[data-ef="where"]');
    fire(where, 'ground');
    ok('back to ground: OK again', await until(() => res() && res().states === 2));

    // the tracks: pick the node, drag the hit span, resize it, add an invulnerable span by double-click
    const [ax, ay] = mid(nodeEl('attack'));
    P(nodeEl('attack'), 'pointerdown', ax, ay);
    P(svg(), 'pointerup', ax, ay);
    ok('clicking a node: its inspector and tracks', !!box.querySelector('[data-nf="length"]') &&
       box.querySelector('[data-cc-tracks-title]').textContent.includes('attack'));
    const node = M.list[0].model.nodes[0], hit = node.tracks.hit[0], z = CharCustom._M.tracks._T.z;
    let sp = box.querySelector('.bh-span.k-hit');
    let [sx, sy] = mid(sp);
    P(sp, 'pointerdown', sx, sy);
    P(box.querySelector('.bh-tracks'), 'pointermove', sx + 0.1 * z + 2, sy);
    P(box.querySelector('.bh-tracks'), 'pointerup', sx + 0.1 * z + 2, sy);
    ok('dragging a span moves it on the 0.05 s grid', Math.abs(hit.at - 0.25) < 1e-9 && hit.len === 0.15, JSON.stringify(hit));
    ok('the span inspector shows it', box.querySelector('[data-cc-span] [data-f="ahead"]') !== null);
    sp = box.querySelector('.bh-span.k-hit');
    const grip = sp.querySelector('.bh-grip.r'), gr = grip.getBoundingClientRect();
    P(grip, 'pointerdown', gr.left + 2, gr.top + 4);
    P(box.querySelector('.bh-tracks'), 'pointermove', gr.left + 2 + 0.1 * z, gr.top + 4);
    P(box.querySelector('.bh-tracks'), 'pointerup', gr.left + 2 + 0.1 * z, gr.top + 4);
    ok('dragging its end resizes it', Math.abs(hit.len - 0.25) < 1e-9 && Math.abs(hit.at - 0.25) < 1e-9, JSON.stringify(hit));
    P(box.querySelector('.bh-tracks'), 'pointermove', 0, 0);
    sp = box.querySelector('.bh-span.k-hit');
    [sx, sy] = mid(sp);
    P(sp, 'pointerdown', sx, sy);
    P(box.querySelector('.bh-tracks'), 'pointermove', sx + 2 * z, sy);
    P(box.querySelector('.bh-tracks'), 'pointerup', sx + 2 * z, sy);
    ok('a span stays inside its node', hit.at + hit.len <= node.length + 1e-9, JSON.stringify(hit));
    const lane = box.querySelector('.bh-lane[data-key="invuln"]'), lr = lane.getBoundingClientRect();
    lane.dispatchEvent(new MouseEvent('dblclick', {bubbles: true, clientX: lr.left + 0.02 * z, clientY: lr.top + 5}));
    ok('double-clicking an empty place adds a span there', node.tracks.invuln.length === 1 && node.tracks.invuln[0].at === 0,
       JSON.stringify(node.tracks.invuln));
    ok('the check still passes', await until(() => res() && res().states === 2), JSON.stringify(res()).slice(0, 300));

    // animations and the preview
    const pick = box.querySelector('select[data-cc-anim="attack"]');
    ok('the animation picker lists the body\'s animations', pick && pick.options.length === CB.plan.anims.length + 1,
       pick && pick.options.length);
    fire(pick, '3');
    ok('an animation pick shows in value()', CharCustom.value()[0].anims && CharCustom.value()[0].anims.attack === 3,
       JSON.stringify(CharCustom.value()[0].anims));
    const ruler = box.querySelector('.bh-lane[data-ruler]'), rr = ruler.getBoundingClientRect();
    P(ruler, 'pointerdown', rr.left + 0.3 * z, rr.top + 4);
    P(box.querySelector('.bh-tracks'), 'pointerup', rr.left + 0.3 * z, rr.top + 4);
    ok('clicking the ruler moves the playhead', Math.abs(M.t - 0.3) < 1e-9, M.t);
    P(box.querySelector('.bh-lane[data-ruler]'), 'pointerdown', rr.left + 0.1 * z, rr.top + 4);
    P(box.querySelector('.bh-tracks'), 'pointermove', rr.left + 0.2 * z, rr.top + 4);
    const tMid = M.t;
    P(box.querySelector('.bh-tracks'), 'pointerup', rr.left + 0.2 * z, rr.top + 4);
    ok('dragging along the ruler scrubs the playhead with the pointer', Math.abs(tMid - 0.2) < 1e-9, tMid);
    await until(() => CB.bodyView && CB.bodyView.img.complete);
    CharCustom._M.tracks.draw();
    const cv = box.querySelector('[data-cc-cv]'), d = cv.getContext('2d').getImageData(0, 0, cv.width, cv.height).data;
    let red = 0, any = 0;
    for (let i = 0; i < d.length; i += 4) { if (d[i + 3] > 0) any++; if (d[i] > 180 && d[i + 1] < 120 && d[i + 3] > 0) red++; }
    ok('the preview draws the body and the hit box at that time', any > 200 && red > 20, any + ' / ' + red);

    // a movement span: it stops at its end (unless "keep going after"), and the preview slides the body by it
    const mlane = box.querySelector('.bh-lane[data-key="move"]'), mr = mlane.getBoundingClientRect();
    mlane.dispatchEvent(new MouseEvent('dblclick', {bubbles: true, clientX: mr.left + 0.02 * z, clientY: mr.top + 5}));
    const mspan = node.tracks.move[0];
    ok('double-clicking the Movement lane adds a vx 120 span at 0', mspan && mspan.at === 0 && mspan.vx === 120 && mspan.len === 0.2,
       JSON.stringify(node.tracks.move));
    const keep = box.querySelector('[data-cc-span] [data-f="keep"]');
    ok('its inspector has "keep going after"', !!keep && !keep.checked);
    ok('the Lua stops its speed at its end', await until(() => res() && res().lua && res().lua.includes('t > 0.2 + 1e-6 then M.vx(p, 0) end')),
       JSON.stringify(res()).slice(0, 300));
    const atT = t => { M.t = t; CharCustom.refresh(); return M.pos; };
    ok('the preview: at 0 the body is where the node starts', atT(0).x === 0);
    { const was = CB.plan.floor, at = () => (atT(0), M.pivot.floor - M.pivot.y);   // (Alucard's frame has its position 25 px over the floor)
      CB.plan.floor = 0; const low = at(); CB.plan.floor = 25; const high = at(); CB.plan.floor = was;
      ok('the preview: a frame with its position in the body has the pivot over the floor line', low === 0 && Math.abs(high - 25 * M.pivot.z) < 1e-6, low + ' / ' + high); }
    const m1 = atT(0.1).x, m2 = atT(0.2).x, m3 = atT(0.45).x;
    ok('it slides 120 px/s while the span runs, then stops', Math.abs(m1 - 12) < 0.01 && Math.abs(m2 - 24) < 0.01 && Math.abs(m3 - 24) < 0.01,
       [m1, m2, m3].join(' '));
    keep.checked = true; keep.dispatchEvent(new Event('change', {bubbles: true}));
    ok('"keep going after": no stop in the Lua, and the preview keeps sliding', mspan.keep === true && atT(0.45).x > 50 &&
       await until(() => res() && res().lua && !res().lua.includes('M.vx(p, 0)')), JSON.stringify(mspan) + ' ' + M.pos.x);
    ok('the zoom keeps the whole path on the canvas', M.pos.z <= 1.5 && M.pos.z > 0.2, M.pos.z);
    keep.checked = false; keep.dispatchEvent(new Event('change', {bubbles: true}));
    ok('unticked: the stop is back', mspan.keep === undefined && await until(() => res() && res().lua && res().lua.includes('M.vx(p, 0)')));

    // an animation whose own frames carry an attack box: a warning beside it and its box (orange) in the preview
    const sk = Object.keys(CB.plan.strikes || {});
    ok('the plan lists the body\'s animations that strike by themselves', sk.length > 0, JSON.stringify(CB.plan.strikes));
    if (sk.length) {
      fire(box.querySelector('select[data-cc-anim="attack"]'), sk[0]);
      ok('picking one: "hits by itself" beside it', !!box.querySelector('[data-cc-strikes="attack"]'));
      let seen = 0;
      for (let t = 0; t <= node.length + 1e-9 && !seen; t += 1 / 60) { atT(t); seen = M.ownBoxes; }
      ok('the preview draws its own attack box at some time', seen > 0, seen);
      fire(box.querySelector('select[data-cc-anim="attack"]'), '0');
      ok('animation 0 (stand): no warning', !box.querySelector('[data-cc-strikes]'));
      fire(box.querySelector('select[data-cc-anim="attack"]'), '3');
    }
    node.tracks.move.length = 0;
    M.t = 0.2;
    CharCustom.refresh();

    // a node's fields, a rename that follows its arrows, and the end arrow
    fire(box.querySelector('[data-nf="name"]'), 'Slash');
    ok('renaming a node renames its arrows', M.list[0].model.edges[0].to === 'Slash' && M.list[0].model.edges[1].from === 'Slash');
    fire(box.querySelector('[data-nf="end"]'), 'node1');
    ok('"when it ends" into node1: a dashed arrow', !!box.querySelector('.bh-edge.dashed[data-edge="end:Slash"]'));
    ok('the check: OK, state ids lower case', await until(() => res() && res().lua && res().lua.includes('"cm-move1-1-slash"')),
       JSON.stringify(res()).slice(0, 300));

    // moving a node keeps its place; the parts file keeps it all
    const [nx, ny] = mid(nodeEl('node1'));
    P(nodeEl('node1'), 'pointerdown', nx, ny);
    P(svg(), 'pointermove', nx + 40, ny + 30);
    P(svg(), 'pointerup', nx + 40, ny + 30);
    ok('dragging a node keeps its place in the layout', Array.isArray(M.list[0].layout.node1), JSON.stringify(M.list[0].layout));
    const p = parts();
    ok('the parts\' moves carry the custom entry', p.moves && p.moves.some(m => m.custom && m.custom.id === 'move1' &&
       m.custom.layout && m.anims.attack === 3), JSON.stringify(p.moves).slice(0, 300));
    const chk = await post('/api/charbuild/check', {parts: p});
    const cm = chk.parts && chk.parts.moves && chk.parts.moves.find(m => m.custom);
    ok('the server takes the parts with it', cm && cm.custom.model.nodes.length === 2 && cm.custom.layout.node1,
       JSON.stringify(chk).slice(0, 300));
    const saved = JSON.stringify(CharCustom.value());
    CharCustom.set([]);
    ok('cleared', CharCustom.value().length === 0 && !box.querySelector('.bh-node'));
    CharCustom.set(JSON.parse(JSON.stringify(p.moves)));
    ok('save and reload keep it', JSON.stringify(CharCustom.value()) === saved, JSON.stringify(CharCustom.value()).slice(0, 300));
    ok('the reloaded move checks OK', await until(() => res() && res().states === 2));

    // own animations (T-charmods-move-art): a PNG strip made here, imported, picked, previewed, kept by the parts file
    const sc = document.createElement('canvas');
    sc.width = 96; sc.height = 32;
    const sg = sc.getContext('2d');
    [[0, 255, 0], [0, 200, 255], [255, 0, 255]].forEach(([r, g, b], k) => { sg.fillStyle = 'rgb(' + r + ',' + g + ',' + b + ')'; sg.fillRect(k * 32 + 8, 4 + k * 2, 16, 26 - k * 2); });
    const blob = await new Promise(r => sc.toBlob(r, 'image/png'));
    const fin = box.querySelector('[data-cc-art-file]');
    ok('the Own animations box has its Add animation input', !!fin);
    const dt = new DataTransfer();
    dt.items.add(new File([blob], 'my strip.png', {type: 'image/png'}));
    fin.files = dt.files;
    fin.dispatchEvent(new Event('change', {bubbles: true}));
    ok('Add animation: a PNG strip of 3 square frames, pivot at the bottom centre, 6 ticks each',
       await until(() => CharCustom.art().length === 1) && JSON.stringify(CharCustom.art().map(a => [a.name, a.fw, a.pivot, a.ticks])) ===
       JSON.stringify([['my_strip', 32, [16, 31], [6, 6, 6]]]), JSON.stringify(CharCustom.art().map(a => [a.name, a.fw, a.pivot, a.ticks])));
    let ap = box.querySelector('select[data-cc-anim="attack"]');
    ok('the animation picker lists it after the body\'s', ap && ap.options.length === CB.plan.anims.length + 2 &&
       ap.options[ap.options.length - 1].value === 'art:my_strip', ap && ap.options.length);
    fire(ap, 'art:my_strip');
    ok('picked: value() keeps "art:my_strip"', CharCustom.value()[0].anims.attack === 'art:my_strip', JSON.stringify(CharCustom.value()[0].anims));
    ok('the Mod Loader\'s check takes it', await until(() => res() && res().states === 2), JSON.stringify(res()).slice(0, 300));
    const green = () => {
      const dd = box.querySelector('[data-cc-cv]').getContext('2d').getImageData(0, 0, 240, 180).data;
      let n = 0;
      for (let i = 0; i < dd.length; i += 4) if (dd[i] < 40 && dd[i + 1] > 220 && dd[i + 2] < 40 && dd[i + 3] > 0) n++;
      return n;
    };
    atT(0);
    ok('the preview draws its first frame (green) at the feet', green() > 50 && M.artDrawn && M.artDrawn.frame === 0, green());
    atT(0.15);
    ok('and its second frame after 6 ticks', M.artDrawn && M.artDrawn.frame === 1 && green() === 0, JSON.stringify(M.artDrawn));
    const tin = box.querySelector('[data-cc-art-row="0"] [data-af="ticks"]');
    fire(tin, '4,5,6');
    ok('ticks per frame', JSON.stringify(CharCustom.art()[0].ticks) === '[4,5,6]', JSON.stringify(CharCustom.art()[0].ticks));
    fire(box.querySelector('[data-cc-art-row="0"] [data-af="name"]'), 'strip');
    ok('renaming it renames the move\'s pick', CharCustom.art()[0].name === 'strip' && CharCustom.value()[0].anims.attack === 'art:strip');
    const pa = parts();
    ok('the parts\' body.art carries it', pa.body.art && pa.body.art.length === 1 && pa.body.art[0].png.length > 50);
    const ca = await post('/api/charbuild/check', {parts: pa});
    ok('the server takes the parts with it', ca.parts && ca.parts.body.art && ca.parts.body.art[0].name === 'strip' &&
       JSON.stringify(ca.parts.body.art[0].ticks) === '[4,5,6]', JSON.stringify(ca).slice(0, 300));
    // the pivots at the feet (B-tools-own-animation-height): new ones are; an older parts file's stand at the frame's position
    { const was = CB.plan.floor, offer = () => box.querySelector('[data-cc-art-high]'), D = () => M.artDrawn.y;
      CB.plan.floor = 25; CharCustom.refresh(); atT(0);
      ok('a new own animation carries the mark and stands on the floor on every frame', pa.body.art_feet === true && !offer() &&
         Math.abs(D() - M.pivot.floor) < 1e-6 && !M.pale, D() + ' / ' + M.pivot.floor);
      ok('the server keeps the mark', ca.parts.body.art_feet === true);
      CharCustom.setArt(JSON.parse(JSON.stringify(pa.body.art)));
      await until(() => M.art[0] && M.art[0].w === 96); CharCustom.refresh(); atT(0);
      ok('an older file on Alucard\'s frame: drawn 25 px over the floor, and pale on it, with the offer', offer() && offer().textContent.includes('25 px') && M.pale &&
         Math.abs(M.pivot.floor - D() - 25 * M.pivot.z) < 1e-6 && !CharCustom.artFeet() && !parts().body.art_feet, D() + ' / ' + M.pivot.floor);
      CB.plan.floor = 0; CharCustom.refresh(); atT(0);
      ok('on a frame with its position at the feet: no offer', !offer() && !M.pale);
      CB.plan.floor = 25; CharCustom.refresh();
      box.querySelector('[data-cc-art-feet]').click(); atT(0);
      ok('Put them on the floor: the mark set, the offer gone', CharCustom.artFeet() && parts().body.art_feet === true && !offer() && !M.pale &&
         Math.abs(D() - M.pivot.floor) < 1e-6);
      CB.plan.floor = was; CharCustom.refresh(); }
    const savedArt = JSON.stringify(CharCustom.art()), savedMv = JSON.stringify(CharCustom.value());
    CharCustom.setArt([]); CharCustom.set([]);
    ok('cleared: no own animations', CharCustom.art().length === 0);
    CharCustom.setArt(JSON.parse(JSON.stringify(pa.body.art)));
    CharCustom.set(JSON.parse(JSON.stringify(pa.moves)));
    ok('save and reload keep the animation and the pick', await until(() => JSON.stringify(CharCustom.art()) === savedArt &&
       JSON.stringify(CharCustom.value()) === savedMv && CharCustom._M.art[0].w === 96), JSON.stringify(CharCustom.art()).slice(0, 200));
    box.querySelector('[data-cc-art-row="0"] [data-cc-art-del]').click();
    ok('Delete: the animation and the move\'s pick of it go', CharCustom.art().length === 0 && (CharCustom.value()[0].anims || {}).attack === undefined,
       JSON.stringify(CharCustom.value()[0].anims));
    CharCustom.setArt(JSON.parse(JSON.stringify(pa.body.art)));
    CharCustom.set(JSON.parse(JSON.stringify(pa.moves)));

    // the build sends it (caught)
    const real = window.fetch;
    let sent = null;
    window.fetch = async (u, o) => {
      if (String(u).includes('/api/charbuild/make')) {
        sent = JSON.parse(o.body);
        return new Response(JSON.stringify({ok: true, id: 'charparts-x', title: 'X', bytes: 5000, notes: [],
                                            parts: Object.assign({}, sent.parts, {uuids: ['a', 'b', 'c']})}), {status: 200});
      }
      return real(u, o);
    };
    await build();
    window.fetch = real;
    ok('Build sends the custom move', sent && sent.parts.moves.some(m => m.custom && m.custom.id === 'move1'));
    ok('and the own animation', sent && sent.parts.body.art && sent.parts.body.art[0].name === 'strip' &&
       sent.parts.moves.some(m => m.custom && m.anims && m.anims.attack === 'art:strip'));

    // a parts file's text never reaches the page as markup
    CharCustom.set([{custom: {id: 'evil', name: '<img id="cc-evil" src=x>', model: {nodes: [{name: '<b id="cc-evil2">', length: 0.3,
      tracks: {anim: [{at: 0, len: 0.3, motion: '"><i id="cc-evil3">'}]}}], edges: []}}}]);
    await wait(100);
    ok('a parts file\'s names are not markup', !document.getElementById('cc-evil') && !document.getElementById('cc-evil2') &&
       !document.getElementById('cc-evil3'));
    ok('and its check is refused cleanly', await until(() => res() && res().error), JSON.stringify(res()));
    {
      // nor do a library move's settings: only a value its control can hold is taken
      const lib = CharMoves._M.cat.find(h => Object.values(h.params).some(d => d.kind !== 'bool'));
      const key = Object.keys(lib.params).find(k => lib.params[k].kind !== 'bool'), d = lib.params[key];
      CharMoves.set([{id: lib.id, params: {[key]: '"><img id="cm-evil" src=x>'}}]);
      ok('a parts file\'s setting is not markup', !document.getElementById('cm-evil') && CharMoves._M.cfg[lib.id].params[key] === undefined);
      CharMoves.set([{id: lib.id, params: {[key]: d.max}}]);
      ok('a good setting is kept', CharMoves._M.cfg[lib.id].params[key] === d.max);
      CharMoves.set([]);
    }
    click('[data-cc-del]');
    ok('Delete move: none left', CharCustom.value().length === 0);
    ok('no page errors', !(window.__errs || []).length, JSON.stringify(window.__errs || []));
  } catch (e) {
    ok('the suite ran', false, e && e.stack || e);
  }
  return out;
})();
