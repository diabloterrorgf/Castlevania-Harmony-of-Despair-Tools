// The level check's two floor warnings and the Auto rooms that avoid the first: a floor in another room than the space above it
// (the enemy on it never notices the players: T-le-warn-floor-other-room), a Zombie's floor one block thick (it sinks when it
// walks to the right: T-le-warn-thin-floor-zombie). None of the game's own chapters may get either. Run on a freshly loaded
// editor page (needs the player's game files, like every suite that names tests/testlevel.js):
//   await (await fetch('/static/tests/floorrooms.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
// It changes levels only in memory and reloads the first one from disk at the end, unsaved.
(async () => {
  const LEVEL = await (await fetch('/static/tests/testlevel.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t));
  const out = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail)]);
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  for (let k = 0; k < 200 && !S.ready; k++) await sleep(100);
  const ROOM = /another room number than the space above/, THIN = /only one block thick/;
  const found = (re) => checkLevel().filter((it) => re.test(it.msg));
  const same = (a, b) => JSON.stringify(a) === JSON.stringify(b), W = 48, H = 36;
  // 48 x 36 cells: air, and a floor `thick` rows deep from row `row`; everything in room 2 (the floor in `floorRoom`)
  const make = async (row, thick, floorRoom = 2, code = 3) => {
    const p = newProject({ name: 'floorrooms_test', title: 'Floor rooms', width: W, height: H });
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
      const solid = y >= row && y < row + thick;
      p.hit[y * W + x] = ((y >= row ? floorRoom : 2) << 8) | (solid ? code : 0);
    }
    S.dirty = false; S.locked.clear();
    await openProject(p, null);
    for (const m of ['normal', 'hard']) Object.assign(S.project[m], { enemies: [], spawners: [], gimmicks: [] });
    return S.project;
  };
  const put = (name, x, y) => S.project.normal.enemies.push({ name, x: x << 1, y, flags: 0, params: '0000000000000000' });
  const room = (x, y) => S.project.hit[y * W + x] >> 8, code = (x, y) => S.project.hit[y * W + x] & 0xFF;
  const click = (re) => {
    const hid = $('check-panel').classList.contains('hidden');
    $('check-panel').classList.remove('hidden'); renderCheck();
    const li = [...document.querySelectorAll('#check-list li')].find((l) => re.test(l.textContent)), b = li && li.querySelector('.chk-fix');
    if (b) b.click();
    if (hid) $('check-panel').classList.add('hidden');
    return !!b;
  };
  try {
    document.querySelectorAll('dialog[open]').forEach((d) => d.close());

    // 1. every chapter of the game: no alarm, though the rules looked at its enemies
    let asked = 0, zombies = 0, stages = 0;
    const alarms = [];
    for (const st of S.index.stages) {
      S.dirty = false;
      await openProject(await stageCopy(st.key, 'floorrooms_stage', st.key), null);
      stages++;
      for (const m of placeModes(S.project)) {
        for (const e of S.project[m].enemies) {
          const f = floorCell(xPx(e.x), Y(e.y));
          if (f && asksRoom(e.name)) asked++;
          if (f && zombieWalk(e.name)) zombies++;
        }
        zombies += S.project[m].spawners.filter((s) => zombieWalk(s.name)).length;
        asked += S.project[m].spawners.filter((s) => asksRoom(s.name)).length;
      }
      for (const it of checkLevel()) if (ROOM.test(it.msg) || THIN.test(it.msg)) alarms.push(`${st.key} ${it.msg.slice(0, 60)} @${it.x},${it.y} ${it.mode}`);
    }
    ok(`the game's ${stages} chapters: no alarm`, stages > 10 && !alarms.length, alarms.slice(0, 60));
    ok('… and the rules did look at enemies there', asked > 20 && zombies > 5, { asked, zombies });

    // 2. a floor in another room
    await make(20, 4, 3);
    put('DLL_FCskl', 200, 319); put('matan0', 300, 319); put('disk00', 350, 319); put('zombi', 400, 319); put('imp', 500, 250); put('axe_am', 600, 319); put('DLL_PSberrigan', 640, 319);
    let r = found(ROOM);
    ok('floor in another room: R. Skeleton and Moldy Corpse; not Disc Armor, the Zombie, the Imp, the Axe Knight or Slogra (their own point is not at the feet, or they never ask)', r.length === 2 && /^DLL_FCskl/.test(r[0].msg) && /^matan0/.test(r[1].msg), r.map((x) => x.msg));
    ok('a warning, at the enemy, not a question before Install', r.every((x) => x.sev === 'warn' && x.sel.kind === 'enemy' && x.y === 319) && !validate().some((t) => ROOM.test(t)));
    ok('it has the button', click(ROOM));
    ok('one click: the whole floor row is in the room above it, the rows under it are not', Array.from({ length: W }, (_, x) => x).every((x) => room(x, 20) === 2 && room(x, 21) === 3 && code(x, 20) === 3));
    ok('… and the warning is gone', !found(ROOM).length, found(ROOM).map((x) => x.msg));
    restore(S.undo, S.redo);
    ok('Ctrl+Z takes it back', room(12, 20) === 3 && found(ROOM).length === 2);
    S.locked.add('rooms');
    checkMend([found(ROOM)[0].fix]);
    ok('a locked Rooms layer stays as it is', room(12, 20) === 3 && /locked/.test($('status').textContent), $('status').textContent);
    S.locked.clear();
    await make(20, 4, 2); put('DLL_FCskl', 200, 319);
    ok('floor in the same room: nothing', !found(ROOM).length);
    await make(20, 4, 3); put('DLL_FCnomi', 200, 319); put('DLL_FCnomi', 300, 250); S.project.normal.enemies[1].flags = 1;
    ok('a Hunchback on the floor: yes; one that rides an eagle: no', same(found(ROOM).map((x) => x.sel.i), [0]));
    // the cut one row above the floor: the enemy's feet and the player's middle still differ
    await make(20, 4, 3); for (let x = 0; x < W; x++) S.project.hit[19 * W + x] = 3 << 8;
    put('DLL_FCskl', 200, 319);
    ok('the rooms cut one row above the floor: warned', found(ROOM).length === 1);
    click(ROOM);
    ok('… mended: that row and the floor', room(12, 19) === 2 && room(12, 20) === 2 && !found(ROOM).length);
    await make(20, 4, 3);
    S.project.normal.spawners.push({ name: 'DLL_FCskl', x1: 160, x2: 320, y1: 300, y2: 319, params: '0903010000000000', tail: '0000000000000000' });
    ok('a spawner is warned about too', found(ROOM).length === 1 && found(ROOM)[0].sel.kind === 'spawner');
    ok('… and mended', click(ROOM) && !found(ROOM).length);

    await make(20, 4, 3);
    S.project.custom_enemies = [{ id: 'fr3', name: 'Copy', base: 'DLL_FCskl', ai: { mode: 'original' } }, { id: 'fr4', name: 'Own AI', base: 'DLL_FCskl', ai: { mode: 'replace', level: 'script', script: 'state a:\n    stop\n' } },
      { id: 'fr5', name: 'Own AI that asks', base: 'DLL_FCskl', ai: { mode: 'replace', level: 'script', script: 'state a:\n    if room(player) == room:\n        stop\n' } }];
    put('@fr3', 200, 319); put('@fr4', 300, 319); put('@fr5', 400, 319);
    ok('copies: with the enemy\'s own AI, or an AI that asks for the player\'s room', same(found(ROOM).map((x) => x.sel.i), [0, 2]), found(ROOM).map((x) => x.msg));

    // 3. Auto rooms: a floor at every height against the 12-row cut
    const bad = [];
    for (let row = 5; row < 30; row++) for (const c of [0x03, 0x21, 0x33]) {
      await make(row, 1, 2, c);
      for (let i = 0; i < W * H; i++) S.project.fg[i] = 1;   // (every screen has content)
      put('DLL_FCskl', 200, row * 16 - 1);
      autoRooms();
      if (found(ROOM).length || !room(12, row)) bad.push([row, c]);
    }
    ok('Auto rooms: no floor ends up in another room than who stands on it (rows 5 to 29, three kinds of floor)', !bad.length, bad);
    await make(24, 3, 2);
    for (let i = 0; i < W * H; i++) S.project.fg[i] = 1;
    autoRooms();
    ok('… the floor on a cut goes to the screen above, the blocks under it stay below', room(5, 24) === room(5, 23) && room(5, 25) !== room(5, 24) && room(5, 25) === room(5, 30), [room(5, 23), room(5, 24), room(5, 25)]);
    ok('… and the rooms are still one per screen', new Set(Array.from(S.project.hit, (v) => v >> 8)).size === 9);

    // 4. a Zombie's floor
    await make(20, 1);
    put('zombi', 200, 319); put('ya_skl', 300, 319);
    r = found(THIN);
    ok('one block thick: the Zombie is warned about, no other', r.length === 1 && /^zombi/.test(r[0].msg) && r[0].sev === 'warn', r.map((x) => x.msg));
    for (let x = 0; x < W; x++) S.project.fg[20 * W + x] = 7;
    ok('it has the button', click(THIN));
    ok('one click: a second row under it, in the same room and with the same tiles', code(12, 21) === 3 && code(13, 21) === 3 && room(13, 21) === 2 && S.project.fg[21 * W + 13] === 7 && code(13, 22) === 0);
    ok('… and the warning is gone', !found(THIN).length);
    restore(S.undo, S.redo);
    ok('Ctrl+Z takes it back', code(13, 21) === 0 && found(THIN).length === 1);
    await make(20, 2); put('zombi', 200, 319);
    ok('two blocks: nothing', !found(THIN).length);
    await make(20, 1); for (let x = 0; x < W; x++) S.project.hit[22 * W + x] |= 3;
    put('zombi', 200, 319);
    ok('a block two rows under the floor counts for the Zombie as well', !found(THIN).length);
    const low = [];
    for (const c of [0x03, 0x01, 0x21, 0x33]) {
      await make(20, 1); for (let x = 0; x < W; x++) S.project.hit[24 * W + x] |= c;
      put('zombi', 200, 319);
      if (found(THIN).length !== 1 || found(THIN)[0].fix) low.push(c);
    }
    ok('a low passage under the floor (over blocks, ledges, half blocks): warned, but no button that would close it', !low.length, low);
    await make(20, 1, 2, 0x21); put('zombi', 200, 319); click(THIN);
    ok('a one-way floor gets a one-way row', code(13, 21) === 0x21 && !found(THIN).length, code(13, 21));
    await make(20, 1);
    S.project.normal.spawners.push({ name: 'zombi', x1: 160, x2: 320, y1: 319, y2: 319, params: '0903010000000000', tail: '0000000000000000' });
    ok('a Zombie spawner is warned about too, and mended', found(THIN).length === 1 && click(THIN) && !found(THIN).length);
    await make(20, 1); for (let x = 0; x < W; x++) if (x < 10 || x > 20) S.project.hit[20 * W + x] = 2 << 8;
    S.project.normal.spawners.push({ name: 'zombi', x1: 160, x2: 335, y1: 319, y2: 319, params: '0903010000000000', tail: '0000000000000000' });
    ok('… also one over a whole platform, up to its edge', found(THIN).length === 1 && click(THIN) && !found(THIN).length && [10, 15, 20].every((x) => code(x, 21) === 3) && code(21, 21) === 0);
    await make(20, 1);
    S.project.custom_enemies = [{ id: 'fr1', name: 'My zombie', base: 'zombi', ai: { mode: 'original' } }, { id: 'fr2', name: 'My walker', base: 'zombi', ai: { mode: 'replace', level: 'script', script: 'state a:\n    stop\n' } }];
    put('@fr1', 200, 319); put('@fr2', 300, 319);
    r = found(THIN);
    ok('a copy with the Zombie\'s own walk: yes; one whose AI is all its own: no', r.length === 1 && r[0].sel.i === 0, r.map((x) => x.msg));
  } catch (err) {
    ok('exception', false, err.stack);
  } finally {
    S.locked.clear(); S.dirty = false; S.undo = []; S.redo = []; S.histLast = null;
    await openNamed(LEVEL);
    S.dirty = false;
  }
  return out;
})();
