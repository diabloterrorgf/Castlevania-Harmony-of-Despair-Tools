// Music zones: the Music zones layer (key 9) draws, moves, resizes and deletes zones on whole cells, with undo, the lock,
// each zone's track, saving and loading, and the level check. Run on a freshly loaded editor page:
//   await (await fetch('/static/tests/musiczones.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
// Works on an unsaved throwaway level "musiczones_test".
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
  const dragPx = (x0, y0, x1, y1) => { mouse('mousedown', x0, y0, {}, view); mouse('mousemove', (x0 + x1) / 2, (y0 + y1) / 2); mouse('mousemove', x1, y1); mouse('mouseup', x1, y1); };
  const cell = (c) => c * CELL + CELL / 2;
  const key = (k, code) => document.body.dispatchEvent(new KeyboardEvent('keydown', { key: k, code: code || k, bubbles: true }));
  const zones = () => JSON.parse(JSON.stringify(S.project.music_zones || []));
  for (let k = 0; k < 200 && !S.ready; k++) await sleep(100);
  const realConfirm = window.confirm;
  window.confirm = () => true;
  try {
    document.querySelectorAll('dialog[open]').forEach((d) => d.close());
    S.dirty = false;
    $('btn-new').click();
    $('n-name').value = 'musiczones_test'; $('n-w').value = 120; $('n-h').value = 60;
    document.querySelector('#dlg-new button[value=ok]').click();
    await sleep(1200);
    setZoom(1, false); S.ox = 0; S.oy = 0; drawNow();
    ok('a new level has no zones (and saves none)', !('music_zones' in S.project) && !('music_zones' in serializeProject()));

    // ---- the layer: key 9, its tool, its palette
    key('9', 'Digit9'); await sleep(50);
    ok('key 9: the Music zones layer with the Music zone tool', S.layer === 'music' && S.tool === 'zone' && $('tool-name').textContent === 'Music zone');
    ok('its palette shows, with the tracks', !document.querySelector('.pal[data-pal="music"]').classList.contains('hidden') &&
       $('mz-track').options.length > 5, $('mz-track').options.length);
    ok('only its own tools and Pan show', [...document.querySelectorAll('#toolbar [data-tool]:not(.hidden)')].map((b) => b.dataset.tool).sort().join() === 'pan,zone');
    const T1 = [...$('mz-track').options].map((o) => o.value).find((v) => /^BGM_1_B1$/.test(v)) || $('mz-track').options[1].value;
    const T2 = [...$('mz-track').options].map((o) => o.value).find((v) => v !== T1 && /^BGM_/.test(v));
    $('mz-track').value = T1;

    // ---- draw: whole cells, either way
    dragPx(cell(10), cell(10), cell(14), cell(12));
    ok('dragging draws a zone on whole cells with the chosen track', JSON.stringify(zones()) === JSON.stringify([{ x: 160, y: 160, w: 80, h: 48, cue: T1 }]), zones());
    ok('the new zone is selected, listed and counted', S.mzSel === 0 && $('mz-list').querySelectorAll('li[data-i]').length === 1 &&
       $('mz-list').querySelector('[data-cue="0"]').value === T1 && $('cnt-music').textContent === '1');
    $('mz-track').value = T2;
    dragPx(cell(40), cell(30), cell(36), cell(28));
    ok('dragging up and left works too', JSON.stringify(zones()[1]) === JSON.stringify({ x: 576, y: 448, w: 80, h: 48, cue: T2 }), zones()[1]);
    const undoN = S.undo.length;
    mouse('mousedown', cell(11), cell(11), {}, view); mouse('mouseup', cell(11), cell(11));
    ok('a click on a zone selects it without an undo step', S.mzSel === 0 && S.undo.length === undoN);

    // ---- move, resize, undo
    dragPx(cell(11), cell(11), cell(21), cell(13));
    ok('dragging a zone moves it by whole cells', zones()[0].x === 320 && zones()[0].y === 192 && zones()[0].w === 80, zones()[0]);
    ok('one undo step for the move', S.undo.length === undoN + 1);
    restore(S.undo, S.redo);
    ok('undo puts it back', zones()[0].x === 160 && zones()[0].y === 160, zones()[0]);
    restore(S.redo, S.undo);
    ok('redo moves it again', zones()[0].x === 320, zones()[0]);
    S.mzSel = 0;
    dragPx(320 + 80, 192 + 48, 320 + 200, 192 + 100);
    ok('dragging the corner resizes it', zones()[0].w === 208 && zones()[0].h === 96, zones()[0]);
    dragPx(320 + 208, 192 + 96, 100, 100);
    ok('it never gets smaller than one cell', zones()[0].w === CELL && zones()[0].h === CELL, zones()[0]);
    restore(S.undo, S.redo);
    dragPx(cell(37), cell(29), cell(200), cell(200));
    ok('a move stops at the edge of the level', zones()[1].x + zones()[1].w === S.project.width * CELL && zones()[1].y + zones()[1].h === S.project.height * CELL, [zones()[1], S.project.width, S.project.height]);

    // ---- each zone's track
    const sel = $('mz-list').querySelector('[data-cue="0"]');
    sel.value = T2; sel.dispatchEvent(new Event('change', { bubbles: true }));
    ok('a zone\'s own track can be changed', zones()[0].cue === T2);
    restore(S.undo, S.redo);
    ok('and changed back with undo', zones()[0].cue === T1);

    // ---- the lock
    const lock = document.querySelector('.lock[data-lock="music"]');
    lock.checked = true; lock.dispatchEvent(new Event('change'));
    const before = JSON.stringify(zones());
    dragPx(cell(60), cell(5), cell(65), cell(8));
    S.mzSel = 0; key('Delete');
    ok('locked: no drawing, no deleting', JSON.stringify(zones()) === before && /locked/.test($('status').textContent));
    lock.checked = false; lock.dispatchEvent(new Event('change'));

    // ---- overlap order, the check, save and load
    $('mz-track').value = 'ZZ_NOT_A_TRACK_9';
    if ($('mz-track').value !== 'ZZ_NOT_A_TRACK_9') {   // (a missing track, as a level from another PC has)
      S.project.music_zones.push({ x: 0, y: 0, w: 32, h: 32, cue: 'ZZ_NOT_A_TRACK_9' });
      renderZoneList();
    }
    $('mz-track').value = T1;
    ok('a missing track is kept, marked', $('mz-list').querySelector('[data-cue="2"]').value === 'ZZ_NOT_A_TRACK_9' &&
       /missing/.test($('mz-list').querySelector('[data-cue="2"]').selectedOptions[0].textContent));
    S.project.music_zones.push({ x: 1900, y: 0, w: 64, h: 64, cue: T1 });
    const warns = checkLevel().filter((w) => /Music zone/.test(w.msg || w.text || JSON.stringify(w)));
    ok('the check names a missing track and a zone past the edge', warns.length === 2, warns);
    S.project.music_zones.pop();
    const saved = serializeProject();
    ok('saved with the level', JSON.stringify(saved.music_zones) === JSON.stringify(zones()));
    const raw = JSON.parse(JSON.stringify(saved));
    raw.music_zones.push({ x: 1.5, y: 0, w: 16, h: 16, cue: T1 }, { x: 0, y: 0, w: 16, h: 16, cue: 'bad cue' }, 'junk');
    const dropped = sanitizeProject(raw);
    ok('loading leaves out bad zones', raw.music_zones.length === 3 && dropped >= 3, { n: raw.music_zones.length, dropped });

    // ---- the cap comes from the server (hodlib/toolcaps.py: 64 on the Wrex route, more on an OpenHoD build)
    ok('the cap is the server\'s', CAPS.music_zones === ((S.index.caps || {}).music_zones ?? Infinity) && CAPS.music_zones === (onOpenHoD() ? Infinity : 64), String(CAPS.music_zones));   // (null: no cap)
    const capWas = CAPS.music_zones;
    try {
      CAPS.music_zones = 70;
      const big = { music_zones: Array.from({ length: 80 }, (_, k) => ({ x: k * 16, y: 0, w: 16, h: 16, cue: T1 })) };
      sanitizeProject(big);
      ok('loading keeps more zones than the cap', big.music_zones.length === 80, big.music_zones.length);
      CAPS.music_zones = 64;
      const big2 = { music_zones: Array.from({ length: 80 }, (_, k) => ({ x: k * 16, y: 0, w: 16, h: 16, cue: T1 })) };
      sanitizeProject(big2);
      ok('loading never cuts them, whatever the cap', big2.music_zones.length === 80, big2.music_zones.length);
    } finally { CAPS.music_zones = capWas; }

    // ---- delete with the key, Escape, B
    S.mzSel = 2; key('Delete');
    ok('Delete removes the selected zone', zones().length === 2 && S.mzSel === null);
    S.mzSel = 1; key('Escape');
    ok('Escape clears the selection', S.mzSel === null);
    key('Delete'); key('Delete');
    ok('Delete with nothing selected removes nothing', zones().length === 2);
    $('mz-list').querySelector('[data-del="0"]').click();
    $('mz-list').querySelector('[data-del="0"]').click();
    ok('the list\'s delete buttons; with none left the level saves no zones', !('music_zones' in S.project) && $('cnt-music').textContent === '');
    restore(S.undo, S.redo);
    ok('undo brings the last one back', zones().length === 1);
    setTool('pan'); key('b', 'KeyB');
    ok('B picks the Music zone tool here', S.tool === 'zone');
    key('1', 'Digit1');
    ok('the zones still draw on other layers', S.layer === 'far' && layerVisible('music'));

    // ---- resizing the level moves the zones with it (middle anchor), clips them and drops those cut away
    const W0 = S.project.width, H0 = S.project.height;
    S.project.music_zones = [{ x: 160, y: 160, w: 80, h: 48, cue: T1 }];
    setResizeAnchor(4); $('l-w').value = W0 + 30; $('l-h').value = H0; resizeLevel();
    ok('a middle-anchor grow moves the zones with the level', JSON.stringify(zones()) === JSON.stringify([{ x: 400, y: 160, w: 80, h: 48, cue: T1 }]), zones());
    restore(S.undo, S.redo);
    ok('undo puts the zones back with the size', S.project.width === W0 && JSON.stringify(zones()) === JSON.stringify([{ x: 160, y: 160, w: 80, h: 48, cue: T1 }]), zones());
    restore(S.redo, S.undo);
    const SW = (W0 + 30) * CELL;
    S.project.music_zones = [{ x: 320, y: 160, w: 80, h: 48, cue: T1 }, { x: 0, y: 0, w: 32, h: 32, cue: T2 },
      { x: 160, y: 0, w: 320, h: 32, cue: T1 }, { x: SW - 320, y: 64, w: 320, h: 32, cue: T2 }];
    S.mzSel = 1;
    setResizeAnchor(4); $('l-w').value = W0; $('l-h').value = H0; resizeLevel();
    ok('a middle-anchor shrink moves, clips and drops zones', JSON.stringify(zones()) === JSON.stringify([{ x: 80, y: 160, w: 80, h: 48, cue: T1 },
      { x: 0, y: 0, w: 240, h: 32, cue: T1 }, { x: W0 * CELL - 80, y: 64, w: 80, h: 32, cue: T2 }]), zones());
    ok('the cut zone is named in the status and the selection cleared', /1 music zone was cut away/.test($('status').textContent) && S.mzSel === null, $('status').textContent);
  } finally {
    window.confirm = realConfirm;
    S.dirty = false;
  }
  return out;
})();
