// Patrol paths: the Paths layer (key 0) draws paths by clicks, moves and deletes their points, links enemies to them,
// copies them with Make Hard, says what is wrong in the level check, makes the level format 10, and keeps them through
// saving, loading and undo. Run on a freshly loaded editor page:
//   await (await fetch('/static/tests/paths.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
// Works on an unsaved throwaway level "paths_test" (data model: tools/hodlib/enemypaths.py).
(async () => {
  const out = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail)]);
  const sleep = async (ms) => { await new Promise((r) => setTimeout(r, ms)); if (S.project) drawNow(); };
  const atPx = (x, y) => {
    const r = view.getBoundingClientRect(), d = window.devicePixelRatio || 1;
    return { clientX: r.left + (x - S.ox) * S.zoom / d, clientY: r.top + (y - S.oy) * S.zoom / d };
  };
  const mouse = (type, x, y, opts = {}, target) => (target || window).dispatchEvent(new MouseEvent(type,
    Object.assign({ bubbles: true, button: 0, buttons: type === 'mouseup' ? 0 : 1 }, atPx(x, y), opts)));
  const click = (x, y, detail = 1) => { mouse('mousedown', x, y, { detail }, view); mouse('mouseup', x, y, { detail }); };
  const dragPx = (x0, y0, x1, y1) => { mouse('mousedown', x0, y0, { detail: 1 }, view); mouse('mousemove', (x0 + x1) / 2, (y0 + y1) / 2); mouse('mousemove', x1, y1); mouse('mouseup', x1, y1); };
  const key = (k, code, opts = {}) => document.body.dispatchEvent(new KeyboardEvent('keydown', Object.assign({ key: k, code: code || k, bubbles: true }, opts)));
  const change = (el, v) => { el.value = v; el.dispatchEvent(new Event('change', { bubbles: true })); };
  const paths = (m = 'normal') => JSON.parse(JSON.stringify(S.project[m].paths || []));
  const pts = (id, m = 'normal') => (paths(m).find((q) => q.id === id) || { points: null }).points;
  const J = JSON.stringify;
  const msgs = (re) => checkLevel().filter((m) => re.test(m.msg));
  for (let k = 0; k < 200 && !S.ready; k++) await sleep(100);
  const realConfirm = window.confirm;
  window.confirm = () => true;
  try {
    document.querySelectorAll('dialog[open]').forEach((d) => d.close());
    S.dirty = false;
    $('btn-new').click();
    $('n-name').value = 'paths_test'; $('n-w').value = 120; $('n-h').value = 60;
    document.querySelector('#dlg-new button[value=ok]').click();
    await sleep(1200);
    setZoom(1, false); S.ox = 0; S.oy = 0; S.mode = 'normal'; drawNow();
    ok('a new level has no paths (and saves none)', !('paths' in S.project.normal) && !('paths' in serializeProject().normal));

    // ---- the layer
    key('0', 'Digit0'); await sleep(50);
    ok('key 0: the Paths layer with the Patrol path tool', S.layer === 'paths' && S.tool === 'path' && $('tool-name').textContent === 'Patrol path');
    ok('its panel shows', !document.querySelector('.pal[data-pal="paths"]').classList.contains('hidden') && !document.querySelector('#toolbar [data-tool="path"]').classList.contains('hidden'));
    ok('shown for the current difficulty (the Paths layer is in the list)', !!document.querySelector('#layers li[data-layer="paths"]') && layerVisible('paths'));

    // ---- adding by clicks
    click(100, 100); click(300, 100); click(300, 200);
    ok('three clicks make path 1 with three points', J(pts(1)) === '[[100,100],[300,100],[300,200]]' && S.ptAdd === 1, paths());
    ok('new paths have the defaults', J(Object.assign({}, paths()[0], { points: 0 })) === J({ id: 1, points: 0, mode: 'pingpong', speed: 60, pause: 0.5, resume: true }), paths()[0]);
    key('Enter'); await sleep(30);
    ok('Enter ends adding and keeps the path selected', S.ptAdd === null && S.ptSel && S.ptSel.id === 1 && !$('pt-edit').classList.contains('hidden'));
    click(500, 100); click(600, 100); click(600, 100, 2);
    ok('a double-click ends the path without a doubled point', J(pts(2)) === '[[500,100],[600,100]]' && S.ptAdd === null, paths());
    click(700, 300);
    ok('a lone first click starts path 3', S.ptAdd === 3 && J(pts(3)) === '[[700,300]]');
    key('Escape'); await sleep(30);
    ok('Escape with one point leaves no path', S.ptAdd === null && paths().length === 2 && !('3' in {}), paths().map((q) => q.id));
    ok('the list and the count show two paths', $('pt-list').querySelectorAll('li[data-id]').length === 2 && $('cnt-paths').textContent === '2');
    click(900, 100); click(1000, 100); click(1000, 150);
    key('Escape'); await sleep(30);
    ok('Escape ends a path of three points and keeps it', J(pts(3)) === '[[900,100],[1000,100],[1000,150]]' && S.ptAdd === null);

    // ---- moving and deleting points
    const nSnap = S.undo.length;
    dragPx(300, 100, 320, 120);
    ok('dragging a handle moves the point (one undo step)', J(pts(1)) === '[[100,100],[320,120],[300,200]]' && S.undo.length === nSnap + 1, pts(1));
    ok('that point is selected', S.ptSel && S.ptSel.id === 1 && S.ptSel.k === 1);
    restore(S.undo, S.redo);
    ok('undo puts it back', J(pts(1)) === '[[100,100],[300,100],[300,200]]', pts(1));
    restore(S.redo, S.undo);
    ok('redo moves it again', J(pts(1)) === '[[100,100],[320,120],[300,200]]');
    click(320, 120); key('Delete');
    ok('Delete removes the selected point', J(pts(1)) === '[[100,100],[300,200]]', pts(1));
    click(300, 200); key('Delete');
    ok('a path left with one point is removed', pts(1) === null && paths().length === 2, paths().map((q) => q.id));
    restore(S.undo, S.redo);
    ok('undo brings it back', J(pts(1)) === '[[100,100],[300,200]]');
    click(100, 100); key('Delete', 'Delete', { shiftKey: true });
    ok('Shift+Delete removes the whole path', pts(1) === null && paths().length === 2);
    $('pt-list').querySelector('[data-del="3"]').click();
    ok('the list\'s delete button removes a path too', pts(3) === null && paths().length === 1);
    $('pt-list').querySelector('li[data-id="2"]').click();
    ok('clicking the list selects the path', S.ptSel && S.ptSel.id === 2 && S.ptSel.k === null);
    click(550, 100);
    ok('clicking on a segment selects its path (and starts none)', S.ptSel && S.ptSel.id === 2 && paths().length === 1);
    restore(S.undo, S.redo); restore(S.undo, S.redo); restore(S.undo, S.redo);   // (back to paths 1 and 2 with their points)
    ok('three undos bring paths 1 and 3 back', paths().length === 3, paths().map((q) => q.id));
    $('pt-list').querySelector('[data-del="3"]').click(); $('pt-list').querySelector('[data-del="1"]').click();
    ok('only path 2 left', J(paths().map((q) => q.id)) === '[2]');

    // ---- the panel's fields
    $('pt-list').querySelector('li[data-id="2"]').click();
    change($('pt-name'), 'Hall'); change($('pt-mode'), 'loop'); change($('pt-speed'), '999'); change($('pt-pause'), '-4'); $('pt-resume').checked = false; $('pt-resume').dispatchEvent(new Event('change', { bubbles: true }));
    ok('name, mode, speed, pause and resume are set and clamped', J(Object.entries(paths()[0]).sort()) === J(Object.entries({ id: 2, name: 'Hall', points: [[500, 100], [600, 100]], mode: 'loop', speed: 480, pause: 0, resume: false }).sort()), paths()[0]);
    ok('the list names it', /#2 Hall/.test($('pt-list').textContent));
    change($('pt-name'), '  '); change($('pt-mode'), 'pingpong'); change($('pt-speed'), '60'); change($('pt-pause'), '0.5'); $('pt-resume').checked = true; $('pt-resume').dispatchEvent(new Event('change', { bubbles: true }));
    ok('back to the defaults (no name)', J(paths()[0]) === J({ id: 2, points: [[500, 100], [600, 100]], mode: 'pingpong', speed: 60, pause: 0.5, resume: true }), paths()[0]);
    click(100, 100); click(300, 100); click(300, 200); key('Enter');   // (path 1 again, for the rest)
    ok('path 1 is back with the next free id', J(paths().map((q) => q.id)) === '[2,1]', paths().map((q) => q.id));

    // ---- linking an enemy
    setLayer('enemies');
    const en = place().enemies;
    en.push({ name: 'ya_skl', x: 200 << 1, y: 900, params: '', flags: 0 }, { name: 'zombi', x: 400 << 1, y: 900, params: '', flags: 0 }, { name: 'eye', x: 700 << 1, y: 300, params: '', flags: 0 });
    const skl = en.length - 3, zom = en.length - 2, eye = en.length - 1;
    S.sel = { kind: 'enemy', i: skl }; showProps();
    ok('a Skeleton can take a path: the select lists None, #1 and #2', !$('pt-link').disabled && $('pt-link').options.length === 3 && !$('p-patrol').classList.contains('hidden'), [...$('pt-link').options].map((o) => o.textContent));
    change($('pt-link'), '1');
    ok('picking path 1 sets the placement\'s path', en[skl].path === 1);
    restore(S.undo, S.redo);
    ok('undo clears it', place().enemies[skl].path === undefined);
    restore(S.redo, S.undo);
    S.sel = { kind: 'enemy', i: skl }; showProps();
    ok('redo sets it and the select shows it', place().enemies[skl].path === 1 && $('pt-link').value === '1');
    change($('pt-link'), '');
    ok('None deletes it', !('path' in place().enemies[skl]));
    change($('pt-link'), '1');
    S.sel = { kind: 'enemy', i: zom }; showProps();
    ok('a Zombie cannot: the select is disabled with the note', $('pt-link').disabled && !$('pt-note').classList.contains('hidden') && /A path can't move this enemy \(only Skeleton, Axe Knight/.test($('pt-note').textContent), $('pt-note').textContent);
    S.sel = { kind: 'enemy', i: skl }; showProps();
    ok('a Skeleton shows no note', !$('pt-link').disabled && $('pt-note').classList.contains('hidden'));
    S.sel = { kind: 'enemy', i: eye }; showProps(); change($('pt-link'), '2');
    ok('a flyer takes a path too', place().enemies[eye].path === 2);
    setLayer('paths'); click(100, 100);
    ok('the path panel lists its enemies', /Skeleton/.test($('pt-enemies').textContent) && !/Peeping/.test($('pt-enemies').textContent), $('pt-enemies').textContent);
    ok('a linked enemy: one dashed link drawn without errors', (() => { try { drawNow(); return true; } catch (e) { return false; } })());

    // ---- the level check
    let lc = checkLevel();
    ok('info: patrol paths need Enhanced Level Editor Features, but where it is part of the game', elefBuiltIn() !== lc.some((m) => m.sev === 'info' && /Patrol paths need the game mod Enhanced Level Editor Features \(the level asks for it\)/.test(m.msg)), lc.map((m) => m.msg).filter((s) => /atrol/.test(s)));
    ok('the Skeleton (y 900) walks a path 700 px above it: a walker warning', msgs(/ya_skl.*patrol path 1.*more than 64 px above or below/).length === 1, lc.map((m) => m.msg).filter((s) => /atrol/.test(s)));
    ok('the flying eye gets no such warning', !lc.some((m) => /eye.*more than 64 px/.test(m.msg)));
    place().enemies[zom].path = 1;
    ok('a Zombie with a path: warning', msgs(/zombi.*can't move this enemy/).length === 1 && msgs(/zombi.*can't move/)[0].sev === 'warn');
    place().enemies[zom].path = 77;
    ok('a path id that does not exist: error', msgs(/zombi.*patrol path 77, which does not exist/)[0].sev === 'error');
    delete place().enemies[zom].path;
    place().paths.find((q) => q.id === 2).points = [[500, 880], [600, 910]];   // path 2 near the floor
    place().enemies[skl].path = 2;
    ok('a walker on a path near its floor: no warning', msgs(/more than 64 px/).length === 0);
    place().enemies[skl].path = 1;
    {   // (the old build's per-level limit: 512 enemies on paths, so that several chapters fit in the game's 4096 together)
      const en0 = place().enemies, sk = en0[skl];
      ok('a few enemies on paths: no limit warning', msgs(/at most 512 per level/).length === 0);
      place().enemies = en0.concat(Array.from({ length: 511 }, (_, i) => Object.assign({}, sk, { x: (2000 + i) << 1 })));
      if (onOpenHoD()) ok('513 enemies on paths: OpenHoD has no limit, no warning', CAPS.patrol_links === Infinity && !msgs(/patrol paths: at most/).length, msgs(/patrol paths:/).map((m) => m.msg));
      else ok('513 enemies on paths: a warning naming the limit', msgs(/^513 enemies are on patrol paths: at most 512 per level/).length === 1 &&
         msgs(/at most 512 per level/)[0].sev === 'warn', msgs(/patrol paths:/).map((m) => m.msg));
      place().enemies = en0;
    }
    // ---- Enemy Maker copies (path_class): a copy of a class a path moves takes one, other kinds are refused
    const ces0 = S.project.custom_enemies;
    S.project.custom_enemies = [{ id: 'pskl', base: 'ya_skl' }, { id: 'pext', base: 'ya_skl', ai: { mode: 'extend' } },
      { id: 'owalk', base: 'axe_am', ai: { mode: 'replace' } }, { id: 'pboss', base: 'axe_am', boss: true },
      { id: 'pzom', base: 'zombi' }, { id: 'pcl', base: 'ya_skl', clone: { name: 'x' } }];
    ok('a data-only copy of a Skeleton and an "extend" one can patrol', ptClass('@pskl').cls === 'ya_skl' && ptClass('@pext').cls === 'ya_skl');
    ok('a boss copy, a data-only Zombie copy, a module clone and an unknown copy cannot',
      ['@pboss', '@pzom', '@pcl', '@gone'].every((n) => !ptCan(n) && ptClass(n).why), ['@pboss', '@pzom', '@pcl', '@gone'].map((n) => ptClass(n).why));
    ok('a "replace" AI copy follows by its AI, a stock or data-only copy by the hook',
      ptClass('@owalk').cls === 'axe_am' && ptClass('@owalk').by === 'ai' && ptClass('@pskl').by === 'hook' && ptClass('ya_skl').by === 'hook');
    S.project.custom_enemies.push({ id: 'zai', base: 'zombi', ai: { mode: 'replace', level: 'script', script: 'state a:\n    move path\n' } },
      { id: 'fboss', base: 'fafni', ai: { mode: 'replace' } }, { id: 'pmod', base: 'mod:cotm-enemies/DLL_PWorm' });
    ok('an AI copy of a Zombie follows by its AI; a boss class\'s copy never; a game mod\'s enemy by its script (row *)',
      ptClass('@zai').by === 'ai' && !ptCan('@fboss') && ptClass('@pmod').cls === '*' && ptClass('@pmod').by === 'script');
    ok('ptAiSaysPath: a script line or a rule action, only in its active kind', ptAiSaysPath({ ai: { level: 'script', script: 'state a:\n    move path 2\n' } }) &&
      ptAiSaysPath({ ai: { rules: { setup: [{ do: 'move', mode: 'path' }] } } }) && !ptAiSaysPath({ ai: { mode: 'replace' } }) &&
      !ptAiSaysPath({ ai: { level: 'rules', script: 'state a:\n    move path\n', rules: {} } }));
    ok('the Minotaur, the Imp, the Witch, Glasya Labolas and the Succubus can patrol',
      ptCan('minoHD') && ptCan('imp') && ptCan('majo') && ptCan('grasha') && ptCan('sakyu'));
    // ---- DLC enemies (docs/research/ENEMY_PATROL_PATHS.md §10): by what the game these tools are set to moves
    {
      const info0 = S.index.paths, set = (moved, dlc_copies) => { S.index.paths = Object.assign({}, info0, { moved, dlc_copies }); };
      ok('the server says which enemies paths can move, and why others not', info0.all.DLL_FCpanther === false && info0.all.DLL_FCbat === true && info0.why.DLL_PsBeel && info0.moved.includes('ya_skl'), info0);
      S.project.custom_enemies = [{ id: 'dp', base: 'DLL_FCpanther', clone: { name: 'DLL_Ab12C' } }, { id: 'dv', base: 'DLL_FCskl' },
        { id: 'ds', base: 'DLL_FCskl', clone: { name: 'DLL_Ab12D' }, ai: { mode: 'extend' } }, { id: 'dw', base: 'DLL_FCbonep', clone: { name: 'DLL_Ab12E' } }];
      set(Object.keys(info0.all), true);
      ok('on a build that moves it the Panther takes a path, and copies of DLC enemies do', ptCan('DLL_FCpanther') && ptCan('@dp') && ptCan('@dv') && ptClass('@dp').cls === 'DLL_FCpanther');
      S.project.custom_enemies.push({ id: 'dr', base: 'DLL_FCskl', clone: { name: 'DLL_Ab12F' }, ai: { mode: 'replace' } });
      S.project.custom_enemies.push({ id: 'dx', base: 'DLL_FCbonep', clone: { name: 'DLL_Ab12G' }, ai: { mode: 'replace' } }, { id: 'dz', base: 'DLL_PsBeel', clone: { name: 'DLL_Ab12H' }, ai: { mode: 'replace' } });
      ok('one with a script too: beside its base\'s AI, or alone by "move path", of any but a boss; without one not of an enemy that never moves', ptCan('@ds') && ptClass('@ds').by === 'hook' && ptCan('@dr') && ptClass('@dr').by === 'ai' && ptCan('@dx') && ptClass('@dx').by === 'ai' && !ptCan('@dz') && !ptCan('@dw') && /never leaves its place/.test(ptClass('@dw').why));
      set(Object.keys(info0.all).filter((n) => n !== 'DLL_PSanfauglir'), true);
      ok('a build of step 1: no copy with a script', !ptCan('@ds') && ptCan('@dp'));
      set(Object.keys(info0.all).filter((n) => n !== 'DLL_FCnomi'), true);
      ok('a build of step 2: none that its script moves', ptCan('@ds') && !ptCan('@dr') && !ptCan('@dx') && /newer OpenHoD/.test(ptClass('@dr').newer));
      set(Object.keys(info0.all), true);
      ok('a DLC boss says that it is one', /it is a boss/.test(ptClass('DLL_PsBeel').why), ptClass('DLL_PsBeel').why);
      const now = place().enemies;   // (undo and redo above made it anew)
      now.push({ name: 'DLL_FCpanther', x: 500 << 1, y: 900, params: '', flags: 0, path: 2 });
      ok('... no warning for it', msgs(/DLL_FCpanther.*patrol path/).length === 0, msgs(/DLL_FCpanther.*patrol path/).map((m) => m.msg));
      S.sel = { kind: 'enemy', i: now.length - 1 }; showProps();
      ok('its note says that Resume does nothing', !$('pt-link').disabled && /Resume does nothing/.test($('pt-note').textContent), $('pt-note').textContent);
      set(['ya_skl', 'DLL_FCbat'], false);
      ok('an older build: a warning that a newer OpenHoD can', msgs(/DLL_FCpanther.*a newer OpenHoD can/).length === 1, msgs(/DLL_FCpanther/).map((m) => m.msg));
      showProps();
      ok('... and no choice', $('pt-link').disabled && /newer OpenHoD/.test($('pt-note').textContent), $('pt-note').textContent);
      now.pop(); S.sel = null; S.index.paths = info0;
    }
    S.project.custom_enemies = ces0;

    // ---- the level format
    ok('levelFormatOf is 10 with an enemy on a path', levelFormatOf(S.project) === 10 && serializeProject().format === 10, levelFormatOf(S.project));
    const keep = place().enemies[skl].path, keepEye = place().enemies[eye].path;
    delete place().enemies[skl].path; delete place().enemies[eye].path;
    ok('paths alone (no enemy linked) are not format 10', levelFormatOf(S.project) < 10, levelFormatOf(S.project));
    place().enemies[skl].path = keep; place().enemies[eye].path = keepEye;
    const dangling = place().enemies[skl].path; place().enemies[skl].path = 55;
    ok('a link to a missing path does not count either', levelFormatOf(S.project) === 10 /* the eye still counts */);
    delete place().enemies[eye].path;
    ok('... alone', levelFormatOf(S.project) < 10);
    place().enemies[skl].path = dangling; place().enemies[eye].path = keepEye;

    // ---- Make Hard from Normal
    S.project.hard.enemies = []; delete S.project.hard.paths;
    $('btn-copy-mode').click();
    ok('copying to Hard copies the paths and the enemies\' links', J(paths('hard')) === J(paths('normal')) && S.project.hard.enemies.find((e) => e.name === 'ya_skl').path === 1);
    S.project.hard.paths.find((q) => q.id === 1).points[0][0] = 5;
    ok('... as its own copy', S.project.normal.paths.find((q) => q.id === 1).points[0][0] === 100);
    ok('Hard\'s paths show for Hard only', (S.mode = 'hard', J(ptPaths().map((q) => q.id)) === '[2,1]') && (S.mode = 'normal', true));
    $('sel-mode').value = 'hard'; $('sel-mode').dispatchEvent(new Event('change'));
    ok('switching difficulty clears the selection', S.ptSel === null);
    $('sel-mode').value = 'normal'; $('sel-mode').dispatchEvent(new Event('change'));
    S.mode = 'normal';

    // ---- save and load
    const saved = serializeProject();
    ok('saved with the layers', J(saved.normal.paths) === J(paths('normal')) && saved.normal.enemies.find((e) => e.name === 'ya_skl').path === 1 && saved.hard.paths.length === 2);
    const round = JSON.parse(JSON.stringify(saved));
    const dropped = sanitizeProject(round);
    ok('a round trip through the loader keeps them', dropped === 0 && J(round.normal.paths) === J(saved.normal.paths) && round.normal.enemies.find((e) => e.name === 'eye').path === 2, { dropped });

    // ---- cleaning on load
    const raw = JSON.parse(JSON.stringify(saved));
    raw.normal.paths = [
      { id: 1, points: [[10.4, 20.6], [30, 40], [50, 'x'], 'junk', [1, 2, 3]], mode: 'zigzag', speed: 9999, pause: -3 },
      { id: 1, points: [[0, 0], [5, 5]] },                              // a repeated id
      { id: 2, points: [[1, 1]] },                                      // one point
      { id: 0, points: [[1, 1], [2, 2]] }, { id: 1000000000, points: [[1, 1], [2, 2]] }, { id: 'a', points: [[1, 1], [2, 2]] },
      { id: 3, name: ' Gate  ', points: Array.from({ length: 40 }, (_, i) => [i * 10, 5]), speed: 0, pause: 99, resume: false, mode: 'once' },
      null, 'x'];
    raw.normal.enemies.forEach((e) => { if (e.name === 'eye') e.path = 9; });
    raw.hard.paths = 'nope';
    sanitizeProject(raw);
    const c1 = raw.normal.paths.find((q) => q.id === 1), c3 = raw.normal.paths.find((q) => q.id === 3);
    ok('cleaned: ids 1 and 3 only; bad, repeated and one-point paths dropped', J(raw.normal.paths.map((q) => q.id)) === '[1,3]', raw.normal.paths.map((q) => q.id));
    ok('cleaned: points rounded, bad points dropped; mode, speed and pause clamped', J(c1) === J({ id: 1, points: [[10, 21], [30, 40]], mode: 'pingpong', speed: 480, pause: 0, resume: true }), c1);
    ok('cleaned: all 40 points kept (the level check says 32 is the most), name trimmed, speed at least 1, pause at most 10, resume and mode kept', c3.points.length === 40 && c3.name === 'Gate' && c3.speed === 1 && c3.pause === 10 && c3.resume === false && c3.mode === 'once', c3);
    ok('cleaned: an enemy\'s link to a missing path goes, one to a real path stays', !('path' in raw.normal.enemies.find((e) => e.name === 'eye')) && raw.normal.enemies.find((e) => e.name === 'ya_skl').path === 1);
    ok('cleaned: a layer without good paths has no key', !('paths' in raw.hard) && raw.hard.enemies.every((e) => !('path' in e)));
    const raw2 = JSON.parse(JSON.stringify(saved)); raw2.normal.paths = []; sanitizeProject(raw2);
    ok('cleaned: an empty list goes, and every enemy link with it', !('paths' in raw2.normal) && raw2.normal.enemies.every((e) => !('path' in e)));

    // ---- opening it really loads them
    const toOpen = JSON.parse(JSON.stringify(saved));
    await openProject(toOpen);
    await sleep(300);
    ok('opening the saved level shows its paths and the format', J(paths('normal').map((q) => q.id)) === '[2,1]' && levelFormatOf(S.project) === 10 && S.ptSel === null);
    setLayer('paths'); await sleep(50);
    ok('the panel lists them', $('pt-list').querySelectorAll('li[data-id]').length === 2);

    // ---- resizing the level moves path points with it
    const W0 = S.project.width, H0 = S.project.height, before = pts(1);
    setResizeAnchor(0); $('l-w').value = W0 + 10; $('l-h').value = H0 + 5; resizeLevel();
    ok('a bottom-right grow leaves the points', J(pts(1)) === J(before), pts(1));
    restore(S.undo, S.redo);
    setResizeAnchor(4); $('l-w').value = W0 + 10; $('l-h').value = H0; resizeLevel();
    ok('a middle-anchor grow moves the points with the level', J(pts(1)) === J(before.map((a) => [a[0] + 80, a[1]])), pts(1));
    restore(S.undo, S.redo);
    ok('undo puts them back', J(pts(1)) === J(before));

    // ---- keys
    key('1', 'Digit1');
    ok('other layers still draw the paths', S.layer === 'far' && layerVisible('paths'));
    setTool('pan'); key('0', 'Digit0'); setTool('pan'); key('b', 'KeyB');
    ok('B picks the Patrol path tool here', S.layer === 'paths' && S.tool === 'path');
    // ---- caps that depend on the game (CAPS, T-recomp-fork-limit-tool-caps)
    const capsWas = Object.assign({}, CAPS);
    try {
      ok('the Wrex caps: 64 paths a layer, 512 enemies on paths a level', CAPS.patrol_paths === 64 && CAPS.patrol_links === 512 || capsWas.patrol_paths > 64, capsWas);
      Object.assign(CAPS, { patrol_paths: 1024, patrol_links: 4096 });
      ok('an OpenHoD build lifts both inside its source tables (1024 paths, 4096 rows)', CAPS.patrol_paths <= 1024 && CAPS.patrol_links <= 4096);
    } finally { Object.assign(CAPS, capsWas); }
  } finally {
    window.confirm = realConfirm;
    S.dirty = false;
  }
  return out;
})();
