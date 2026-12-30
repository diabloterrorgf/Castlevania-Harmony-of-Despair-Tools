// Extended collision (half and quarter blocks, Level settings). Run on a freshly loaded editor page (needs the level
// suite_ch1, which tests/testlevel.js copies from Chapter 1):
//   await (await fetch('/static/tests/collext.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
// It changes the level only in memory and reloads it from disk at the end, unsaved.
(async () => {
  const LEVEL = await (await fetch('/static/tests/testlevel.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t));
  const out = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail)]);
  const sleep = async (ms) => { await new Promise((r) => setTimeout(r, ms)); if (S.project) drawNow(); };
  const open = async (name) => {
    S.dirty = false; S.edits = 0;
    const sel = $('sel-project'); sel.value = name; await openNamed(name);   // (awaited: the page may have opened it already)
    for (let k = 0; k < 100 && !(S.project && S.project.name === name && S.savedAs === name); k++) await sleep(100);
    await sleep(300);
  };
  const realConfirm = window.confirm;
  for (let k = 0; k < 200 && !S.ready; k++) await sleep(100);
  try {
    document.querySelectorAll('dialog[open]').forEach((d) => d.close());
    await open(LEVEL);
    const p = S.project, rows = () => document.querySelectorAll(`#coll-list li[data-shape^="${SHAPE_ELEF}/"]:not([data-shape*="/oneway-"]):not([data-shape*="/water-hazard"])`).length;   // (Shapes: Enhanced Level Editor Features)
    renderCollisionList();
    ok('off by default, yet the six are under Shapes (painting one turns the setting on)', !p.collision_ext && rows() === 6, rows());
    ok('… with the four one-way shapes (walls both ways, ceiling, floor: Enhanced Level Editor Features v9)', ['oneway-wall-right', 'oneway-wall-left', 'oneway-ceiling', 'oneway-floor'].every((id) => document.querySelector(`#coll-list li[data-shape="${SHAPE_ELEF}/${id}"]`)));
    ok('… and the two water + hazard shapes (OpenHoD only: Enhanced Level Editor Features v12), water and hazard',
       ['water-hazard', 'water-hazard-bottom'].every((id) => { const d = shapeDef(shapeKey(SHAPE_ELEF, id));
         return document.querySelector(`#coll-list li[data-shape="${SHAPE_ELEF}/${id}"]`) && d && d.kind === 'hazard' && d.water; }));
    ok('the shapes are drawn as their part of the cell', COLL_BOX[0x11].x1 === 8 && COLL_BOX[0x12].x0 === 8 && COLL_BOX[0x14].y1 === 8 && COLL_BOX[0x15].y0 === 8 && COLL_BOX[0x03] === null,
       [COLL_BOX[0x11], COLL_BOX[0x14]]);
    ok('older drawings keep their full width', COLL_BOX[0x33] && COLL_BOX[0x33].x0 === 0 && COLL_BOX[0x33].x1 === CELL);

    $('btn-level').click(); await sleep(150);
    ok('the setting shows unticked', $('l-collext').checked === false);
    $('l-collext').checked = true; $('l-collext').dispatchEvent(new Event('change')); await sleep(50);
    ok('on: the level says so and the six blocks are listed', p.collision_ext === true && rows() === 6, rows());
    ok('their names and group', collName(0x11) === 'Half block, left' && collName(0x16) === 'Quarter block, bottom right');

    // paint a few
    const solid = []; for (let i = 0; i < p.hit.length && solid.length < 3; i++) if ((p.hit[i] & 0xFF) === 0x03) solid.push(i);
    const room = p.hit[solid[0]] & 0xFF00;
    snapshot();
    p.hit[solid[0]] = room | 0x11; p.hit[solid[1]] = (p.hit[solid[1]] & 0xFF00) | 0x14; p.hit[solid[2]] = (p.hit[solid[2]] & 0xFF00) | 0x16;
    ok('a level with blocks saves as format 8', levelFormatOf(p) === 8 && serializeProject().format === 8);
    ok('no check warning while the setting is on', !validate().some((t) => /half or quarter blocks/.test(t)));
    S.collShape = `${SHAPE_ELEF}/half-left`;

    // off, cancelled
    window.confirm = () => false;
    $('l-collext').checked = false; $('l-collext').dispatchEvent(new Event('change')); await sleep(50);
    ok('off, cancelled: nothing changes', p.collision_ext === true && $('l-collext').checked && (p.hit[solid[0]] & 0xFF) === 0x11);
    // off, confirmed
    let asked = '';
    window.confirm = (m) => { asked = m; return true; };
    $('l-collext').checked = false; $('l-collext').dispatchEvent(new Event('change')); await sleep(50);
    ok('off: it asked, naming the 3 cells', /3 cells/.test(asked), asked);
    ok('… the blocks became solid, rooms kept', solid.every((i) => (p.hit[i] & 0xFF) === 0x03) && (p.hit[solid[0]] & 0xFF00) === room);
    ok('… the setting is gone, the list still offers them, the brush is no shape', !('collision_ext' in p) && rows() === 6 && !S.collShape);
    ok('… back to format below 8', levelFormatOf(p) < 8);

    // undo brings both back
    restore(S.undo, S.redo); await sleep(50);
    ok('undo: the Collision list shows the blocks again', rows() === 6, rows());
    restore(S.redo, S.undo); await sleep(50);
    ok('redo: off again, the brush is no shape', !S.project.collision_ext && !S.collShape);
    restore(S.undo, S.redo); await sleep(50);
    ok('undo: the setting and the blocks come back', S.project.collision_ext === true && (S.project.hit[solid[0]] & 0xFF) === 0x11, [S.project.collision_ext, S.project.hit[solid[0]] & 0xFF]);

    // blocks with the setting off: the check says so
    delete S.project.collision_ext;
    ok('blocks with the setting off: the check says so', validate().some((t) => /half or quarter blocks.*Extended collision is off/.test(t)));
    // a level file with collision_ext not true
    const j = JSON.parse(JSON.stringify(serializeProject()));
    j.collision_ext = 'yes';
    ok('a damaged setting in a file is dropped', (() => { const s = JSON.parse(JSON.stringify(j)); sanitizeProject(s); return !('collision_ext' in s); })());
  } catch (e) {
    ok('no exception', false, String(e && e.stack || e));
  } finally {
    window.confirm = realConfirm;
    document.querySelectorAll('dialog[open]').forEach((d) => d.close());
    await open(LEVEL);
  }
  const failed = out.filter((r) => !r[1]);
  console.table(out);
  return `collext: ${out.length - failed.length}/${out.length} passed` + (failed.length ? '\n' + failed.map((r) => `FAIL ${r[0]}: ${r[2]}`).join('\n') : '');
})();
