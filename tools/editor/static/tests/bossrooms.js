// Boss rooms (Level settings > Boss rooms, project.boss_rooms; tools/hodlib/bossrooms.py, OpenHoD only): the dialog,
// picking the room by clicking a cell, doors and enemies from the room's placements, the settings, undo, saving,
// loading, the level check and the resize move. Run on a freshly loaded editor page:
//   await (await fetch('/static/tests/bossrooms.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
// Works on an unsaved throwaway level "bossrooms_test".
(async () => {
  const out = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail)]);
  const sleep = async (ms) => { await new Promise((r) => setTimeout(r, ms)); if (S.project) drawNow(); };
  const atPx = (x, y) => {
    const r = view.getBoundingClientRect(), d = window.devicePixelRatio || 1;
    return { clientX: r.left + (x - S.ox) * S.zoom / d, clientY: r.top + (y - S.oy) * S.zoom / d };
  };
  const clickMap = (x, y) => {
    view.dispatchEvent(new MouseEvent('mousedown', Object.assign({ bubbles: true, button: 0, buttons: 1 }, atPx(x, y))));
    window.dispatchEvent(new MouseEvent('mouseup', Object.assign({ bubbles: true, button: 0 }, atPx(x, y))));
  };
  const rooms = () => JSON.parse(JSON.stringify(S.project.boss_rooms || []));
  const card = (i) => $('br-list').querySelectorAll('.br-card')[i];
  const change = (el) => el.dispatchEvent(new Event('change', { bubbles: true }));
  for (let k = 0; k < 200 && !S.ready; k++) await sleep(100);
  const realConfirm = window.confirm;
  window.confirm = () => true;
  try {
    document.querySelectorAll('dialog[open]').forEach((d) => d.close());
    S.dirty = false;
    $('btn-new').click();
    $('n-name').value = 'bossrooms_test'; $('n-w').value = 120; $('n-h').value = 60;
    document.querySelector('#dlg-new button[value=ok]').click();
    await sleep(1200);
    setZoom(1, false); S.ox = 0; S.oy = 0; drawNow();
    const p = S.project;
    for (let y = 0; y < p.height; y++) for (let x = 0; x < p.width; x++) p.hit[y * p.width + x] = (((x < 20 ? 1 : x < 50 ? 2 : 0) << 8) | (p.hit[y * p.width + x] & 0xFF));
    const lay = p.normal;
    lay.gimmicks.push({ name: 'bossDoor', x: 25 * CELL, y: 10 * CELL, flags: 0, params: '0000000000000000' },
      { name: '+shutterV', x: 5 * CELL, y: 10 * CELL, flags: 0, params: '0000000000000000' },
      { name: 'eraseWall', x: 30 * CELL, y: 10 * CELL, flags: 0, params: '0000000000000000' });
    lay.enemies.push({ name: 'zombi', x: (30 * CELL) << 1, y: 20 * CELL, flags: 0, params: '0000000000000000' },
      { name: 'zombi', x: (35 * CELL) << 1, y: 20 * CELL, flags: 0, params: '0000000000000000', boss_need: true },
      { name: 'zombi', x: (5 * CELL) << 1, y: 20 * CELL, flags: 0, params: '0000000000000000' });
    ok('a new level has no boss rooms (and saves none)', !('boss_rooms' in S.project) && !('boss_rooms' in serializeProject()) && $('l-brooms-info').textContent === 'none');

    $('l-brooms-edit').click();
    ok('the dialog opens empty', $('dlg-brooms').open && /No boss rooms yet/.test($('br-list').textContent));
    $('br-add').click();
    ok('Add: the dialog closes for picking a cell', !$('dlg-brooms').open && S.brPick === 0);
    const undoN = S.undo.length;
    clickMap(70 * CELL + 8, 10 * CELL + 8);
    ok('a cell outside every room is refused', !S.project.boss_rooms && S.brPick === 0 && /outside every room/.test($('status').textContent));
    clickMap(28 * CELL + 8, 12 * CELL + 8);
    ok('a click picks the room: one entry, its door ticked, the dialog back', $('dlg-brooms').open && rooms().length === 1 && rooms()[0].room === 2 &&
       rooms()[0].end === 'clear' && rooms()[0].camera === true && rooms()[0].bar === true &&
       JSON.stringify(rooms()[0].doors) === JSON.stringify([{ x: 400, y: 160, name: 'bossDoor' }]) && S.undo.length === undoN + 1, rooms());
    const doorBoxes = card(0).querySelectorAll('.br-doors input');
    ok('both doors are listed (the room\'s own first), not the eraseWall', doorBoxes.length === 2 && doorBoxes[0].checked && !doorBoxes[1].checked, doorBoxes.length);
    const foes = card(0).querySelectorAll('.br-bind input');
    ok('the room\'s enemies: the must-be-beaten one is ticked and fixed', foes.length === 2 && !foes[0].checked && foes[1].checked && foes[1].disabled);
    foes[0].checked = true; change(foes[0]);
    ok('ticking an enemy binds it', JSON.stringify(rooms()[0].bind) === JSON.stringify([{ x: (30 * CELL) << 1, y: 320, name: 'zombi' }]), rooms()[0].bind);
    const end = card(0).querySelector('.br-end'); end.value = 'chest'; change(end);
    const cam = card(0).querySelector('.br-camera'); cam.checked = false; change(cam);
    const lab = card(0).querySelector('.br-label'); lab.value = '  The Keep\t'; change(lab);
    const diff = card(0).querySelector('.br-diff'); diff.value = 'n'; change(diff);
    ok('end, camera, label and difficulty are kept', rooms()[0].end === 'chest' && rooms()[0].camera === false && rooms()[0].label === 'The Keep' && rooms()[0].diff === 'n', rooms());
    const hold = () => card(0).querySelector('.br-survival_camera');
    ok('the camera is not held in Survival unless it is asked for', !hold().checked && !('survival_camera' in rooms()[0]));
    hold().click();
    ok('ticked: kept and saved, and the check says when the game is too old', rooms()[0].survival_camera === true && serializeProject().boss_rooms[0].survival_camera === true &&
      checkLevel().some((m) => /Hold the camera in Survival/.test(m.msg)) === !(S.index.target && S.index.target.survival_camera));
    hold().click();
    ok('unticked: the word is gone', !('survival_camera' in rooms()[0]));
    ok('the info line counts it', $('l-brooms-info').textContent === '1 room');
    ok('a level with boss rooms is format 15', levelFormatOf(S.project) === 15);
    ok('saved with the level', JSON.stringify(serializeProject().boss_rooms) === JSON.stringify(rooms()));
    const raw = JSON.parse(JSON.stringify(serializeProject()));
    raw.boss_rooms.push({ room: 2, diff: 'n' }, { room: 0 }, 'junk');
    raw.boss_rooms_game = [];
    sanitizeProject(raw);
    ok('loading leaves out bad entries and the install\'s copy', raw.boss_rooms.length === 1 && !('boss_rooms_game' in raw), raw.boss_rooms);
    const target = S.index.target;
    S.index.target = Object.assign({}, target, { boss_rooms: true });
    ok('nothing about other games where the game runs them', !checkLevel().some((w) => /Boss rooms run only/.test(w.msg)));
    S.index.target = Object.assign({}, target, { boss_rooms: false });
    const warns = checkLevel().filter((w) => /Boss room/.test(w.msg));
    ok('the check says OpenHoD only', warns.some((w) => w.sev === 'info' && /OpenHoD/.test(w.msg)), warns);
    S.index.target = target;

    // ---- warnings in the dialog
    const e2 = lay.enemies.splice(1, 1)[0];
    lay.enemies[0].y = 20 * CELL; S.project.boss_rooms[0].bind = [];
    renderBossRooms();
    ok('a room with nothing to fight is said', /never seals/.test(card(0).textContent), card(0).textContent);
    lay.enemies.splice(1, 0, e2);

    // ---- a second room, Escape, remove, undo
    $('br-add').click();
    document.body.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', code: 'Escape', bubbles: true }));
    ok('Escape cancels the pick and reopens the dialog', S.brPick === null && $('dlg-brooms').open && rooms().length === 1);
    $('br-add').click();
    clickMap(5 * CELL + 8, 30 * CELL + 8);
    ok('a second room gets its own door', rooms().length === 2 && rooms()[1].room === 1 && rooms()[1].doors[0].name === 'shutterV', rooms());
    $('br-add').click();
    clickMap(6 * CELL + 8, 30 * CELL + 8);
    ok('the same room twice is refused', rooms().length === 2 && /already a boss room/.test($('status').textContent));
    document.body.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', code: 'Escape', bubbles: true }));
    card(1).querySelector('.br-del').click();
    ok('Remove takes it away', rooms().length === 1);
    restore(S.undo, S.redo);
    ok('undo brings it back', rooms().length === 2);
    restore(S.redo, S.undo);
    ok('redo takes it away again', rooms().length === 1);

    // ---- one room, one entry per difficulty
    S.project.boss_rooms[0].diff = 'n';
    openBossRooms(); $('br-add').click();
    clickMap(28 * CELL + 8, 12 * CELL + 8);
    ok('a second entry of a Normal-only room is for Hard', rooms().length === 2 && rooms()[1].room === 2 && rooms()[1].diff === 'h', rooms());
    $('br-add').click(); clickMap(28 * CELL + 8, 12 * CELL + 8);
    ok('a third is refused', rooms().length === 2 && /already a boss room/.test($('status').textContent), rooms());
    document.body.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', code: 'Escape', bubbles: true }));
    card(1).querySelector('.br-del').click();

    // ---- a resize moves the marks with their placements
    $('dlg-brooms').close();
    S.project.boss_rooms[0].bind = [{ x: (30 * CELL) << 1, y: 320, name: 'zombi' }];
    setResizeAnchor(4); $('l-w').value = 140; $('l-h').value = 60; resizeLevel();
    const g = S.project.normal.gimmicks[0], en = S.project.normal.enemies[0];
    ok('a middle-anchor grow moves doors and enemies together', rooms()[0].doors[0].x === g.x && rooms()[0].doors[0].y === g.y &&
       rooms()[0].bind[0].x === en.x && g.x === 400 + 160, [rooms()[0], g, en]);
  } finally {
    window.confirm = realConfirm;
    S.dirty = false;
  }
  return out;
})();
