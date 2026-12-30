// Parts of the game a shared level lacks on this PC (editor.js missingProblems / missingFix, hodlib/gamepieces.py missing_pieces): the
// level check has a line for what isn't here and one for what is here but built over, and each line's button is about its own parts
// only; undo brings a note back; a resize moves the places; what the server says of a stage is never taken for anything else. Run on an editor page:
//   await (await fetch('/static/tests/missingparts.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
// Works on a new level and saves nothing.
(async () => {
  const out = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail)]);
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  for (let k = 0; k < 200 && !S.ready; k++) await sleep(100);
  const realConfirm = window.confirm;
  window.confirm = () => true;
  try {
    document.querySelectorAll('dialog[open]').forEach((d) => d.close());
    S.dirty = false; S.edits = 0;
    $('btn-new').click();
    $('n-name').value = 'zz_missingparts'; $('n-w').value = 130; $('n-h').value = 80;
    document.querySelector('#dlg-new button[value=ok]').click();
    for (let k = 0; k < 100 && !(S.project && S.project.name === 'zz_missingparts'); k++) await sleep(100);
    for (let k = 0; k < 100 && !/^New level/.test($('status').textContent); k++) await sleep(50);   // (its last word comes after the level is there)
    const p = S.project, piece = (stage, x, y) => ({ stage, rect: [5, 5, 30, 20], at: [x, y], layers: ['fg', 'bg'], under: true, value: 'a'.repeat(64) });
    p.missing_pieces = { size: [130, 80], pieces: [piece('stage00_10', 0, 0), piece('stage00_04', 60, 10), piece('stage00_10', 0, 40)] };
    S.missingState = { stage00_10: 'absent', stage00_04: 'built' };
    const lines = () => checkLevel().filter((it) => it.fix && (it.fix.kind === 'leaveEmpty' || it.fix.kind === 'fillParts'));
    const line = (kind, stage) => lines().find((it) => it.fix.kind === kind && it.fix.stages.includes(stage));
    ok('a line for the DLC that is not here, two for the one that is built over', lines().length === 3 && lines().every((it) => it.fix.stages.length === 1), lines().map((it) => it.fix));
    ok('they name the DLC', /Origins/.test(line('leaveEmpty', 'stage00_10').msg) && /Pyramid Map Pack/.test(line('fillParts', 'stage00_04').msg) && /Pyramid Map Pack/.test(line('leaveEmpty', 'stage00_04').msg));
    checkMend([line('leaveEmpty', 'stage00_04').fix]);
    ok('leaving the places of one empty keeps the other', missingStages(p).join() === 'stage00_10' && p.missing_pieces.pieces.length === 2 && p.missing_pieces.pieces.every((q) => q.value.length === 64), p.missing_pieces);
    ok('... which is still said', lines().length === 1 && /Origins/.test(lines()[0].msg) && levelFormatOf(p) === 23);
    $('btn-undo').onclick();
    ok('undo: both are back, as they were', missingStages(S.project).length === 2 && !!line('fillParts', 'stage00_04') && line('leaveEmpty', 'stage00_10').fix.stages.length === 1, lines().map((it) => it.fix));
    const realApi = api, asked = [];   // ("Fill in the rest": it asks for its own stages, and takes what comes back)
    try {
      api = async (u, o) => {
        const q = JSON.parse(o.body), l = q.level;
        asked.push([u, q.stages]);
        return { filled: 'the DLC Pyramid Map Pack', state: { stage00_10: 'absent', stage00_04: 'built' }, level: Object.assign({}, l, { missing_pieces: Object.assign({}, l.missing_pieces, { pieces: l.missing_pieces.pieces.filter((v) => !q.stages.includes(v.stage)) }) }) };
      };
      checkMend([line('fillParts', 'stage00_04').fix]);
      for (let k = 0; k < 50 && missingStages(p).length > 1; k++) await sleep(50);
    } finally { api = realApi; }
    ok('"Fill in the rest" asks for its own stages only', asked.length === 1 && asked[0][0] === '/api/level/refill' && asked[0][1].join() === 'stage00_04', asked);
    ok('... and the other DLC stays noted', missingStages(p).join() === 'stage00_10' && /Pyramid Map Pack are back/.test($('status').textContent), $('status').textContent);
    $('btn-undo').onclick();
    ok('... undo brings both back, redo one again', missingStages(p).length === 2 && ($('btn-redo').onclick(), missingStages(p).length === 1) && ($('btn-undo').onclick(), missingStages(p).length === 2));
    checkMend([line('leaveEmpty', 'stage00_10').fix]);
    ok('the other way round', missingStages(p).join() === 'stage00_04' && !!line('fillParts', 'stage00_04'));
    checkMend([line('leaveEmpty', 'stage00_04').fix]);
    ok('nothing left: the note is gone', p.missing_pieces === undefined && lines().length === 0 && levelFormatOf(p) < 23);
    $('btn-undo').onclick();
    S.missingState = { stage00_04: 'toString' };
    ok('a state that is none counts as not here', lines().length === 1 && lines()[0].fix.kind === 'leaveEmpty');
    S.resizeAnchor = 8; $('l-w').value = 140; $('l-h').value = 85; resizeLevel();
    ok('a resize moves the places along', p.missing_pieces.pieces[0].at.join() === '70,15' && p.missing_pieces.size.join() === '140,85', p.missing_pieces);
    delete p.missing_pieces; S.missingState = null;
    // single tiles and the far background of a stage that isn't here: no part names them
    p.tilesets.push('stage00_99'); const slot = p.tilesets.length, at = 3 * p.width + 7, far = p.far;
    p.fg[at] = ((slot << 24) | 5) >>> 0; p.bg[at + 1] = ((slot << 24) | 0x800000 | 6) >>> 0; p.hit[at] = 0x103;
    const said = () => checkLevel().filter((it) => /missing here/.test(it.msg));
    ok('single tiles of a stage that is not here: a line with its place and a button', said().length === 1 && /^2 single tiles from the game's own stage00_99 are/.test(said()[0].msg) &&
       said()[0].fix.kind === 'dropTiles' && said()[0].x === 7 * CELL && said()[0].y === 3 * CELL, said());
    p.far = 'stage00_99';
    ok('the far background too, as an error', said().length === 2 && said().some((it) => it.sev === 'error' && /^The far background is from the game's own stage00_99/.test(it.msg)), said());
    p.far_image = 'projects/assets/x.png';
    ok('... not with a picture of the level\'s own', said().length === 1);
    p.far_image = ''; p.far = far;
    S.locked.add('bg'); checkMend([said()[0].fix]); S.locked.delete('bg');
    ok('... nothing is taken out of a locked layer', p.fg[at] >>> 24 === slot && p.bg[at + 1] >>> 24 === slot);
    S.index.stages_here.push('stage00_99');
    ok('... a DLC that was taken out of the game, whose tiles are still here: no line', !said().length);
    S.index.stages_here.pop();
    checkMend([said()[0].fix]);
    ok('"Take them out": the cells are empty, the walls stay', !p.fg[at] && !p.bg[at + 1] && p.hit[at] === 0x103 && !said().length);
    $('btn-undo').onclick();
    ok('... undo brings them back', S.project.fg[at] >>> 24 === slot && said().length === 1);
  } catch (err) {
    ok('no exception', false, err.stack || String(err));
  } finally {
    window.confirm = realConfirm; S.missingState = null;
    S.dirty = false; S.edits = 0;
  }
  return out;
})();
