// How it was made: paste into the browser console of the editor page (it uses the editor's own functions), then Save. Then
//   python examples/link_example_castle.py
// writes examples/Example Castle.json, which names the pieces of the game below (hodlib/gamepieces.py) and holds no copy of them.
// Example Castle: one of everything a player meets in game, built in the editor page (base game content only).
// The architecture is a 128 × 73-cell piece of chapter 4 (stage00_05) cut along real floors and ceilings, holding
// Brauner's room. That is more than the game's 1920 × 1080 view, so the camera never runs out of room.
(async () => {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const RX = 112, RY = 16, WW = 128, HH = 73;
  S.dirty = false; $('btn-new').click();
  $('n-name').value = 'Example Castle'; $('n-title').value = 'Example Castle';
  $('n-w').value = WW; $('n-h').value = HH;   // (no chapter or package: the mod loader numbers it on install)
  document.querySelector('#dlg-new button[value=ok]').click(); await sleep(1200);
  const p = S.project, W = p.width, H = p.height;
  const brush = (fg, bg, hit, rooms, ents, x0, y0, x1, y1) => {   // (each brush is used at once)
    $('src-fg').checked = fg; $('src-bg').checked = bg; $('src-hit').checked = hit; $('src-rooms').checked = rooms; $('src-enemies').checked = ents; $('src-gimmicks').checked = ents;
    S.src.sel = { x0, y0, x1, y1 }; makeBrush();
  };
  await loadSource('stage00_05'); $('src-stage').value = 'stage00_05';
  brush(true, true, true, true, false, RX, RY, RX + WW - 1, RY + HH - 1); applyBrushAt(0, 0);
  brush(false, false, false, false, true, 197, 28, 238, 39); stampEntities(197 - RX, 28 - RY);   // Brauner and his chest
  await loadSource('stage00_00'); $('src-stage').value = 'stage00_00';
  brush(true, false, true, false, false, 118, 144, 120, 145); applyBrushAt(82, 45);              // real floor spikes (art + collision)
  S.brush = null;
  snapshot();

  // ---- edits: close the map edge, drop rooms the edge cut to slivers, open the passages the cut-off layout needs
  const set = (x, y, coll, clearFg) => {
    const i = y * W + x;
    if (coll !== null) p.hit[i] = (p.hit[i] & 0xFF00) | coll;
    if (clearFg) p.fg[i] = 0;
  };
  const box = {};
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
    const r = p.hit[y * W + x] >> 8; if (!r) continue;
    const b = box[r] || (box[r] = [x, y, x, y]); b[0] = Math.min(b[0], x); b[1] = Math.min(b[1], y); b[2] = Math.max(b[2], x); b[3] = Math.max(b[3], y);
  }
  const slivers = new Set(Object.keys(box).filter((r) => box[r][2] - box[r][0] < 3 || box[r][3] - box[r][1] < 3).map(Number));
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
    const i = y * W + x;
    if (slivers.has(p.hit[i] >> 8)) p.hit[i] &= 0x00FF;
    if (x === 0 || y === 0 || x === W - 1 || y === H - 1) set(x, y, 3, false);
  }
  const open = (x0, x1, y0, y1) => { for (let x = x0; x <= x1; x++) for (let y = y0; y <= y1; y++) set(x, y, 0, true); };
  open(61, 63, 19, 22);     // hall (top of the lift) -> room 25
  open(84, 85, 19, 22);     // room 25 -> Brauner's room
  open(94, 95, 31, 34);     // middle rooms -> room 34
  open(94, 95, 38, 43);     // lower hall -> room 39 (the switch door)
  open(40, 42, 46, 48);     // a hole in the hall floor: down to the corridor below
  open(70, 72, 59, 60);     // corridor -> bottom band

  // ---- placement helpers (as the editor places things)
  const solid = (cx, cy) => cy < 0 || cy >= H || (p.hit[cy * W + cx] & 0xFF) !== 0;
  const floorAt = (cx, cy) => { let y = cy; while (y < H && !solid(cx, y)) y++; return y * 16; };
  const ceilAt = (cx, cy) => { let y = cy; while (y >= 0 && !solid(cx, y)) y--; return (y + 1) * 16; };
  const f32 = (v) => { fview.setFloat32(0, v); return fview.getUint32(0); };
  const tmpl = (kind, name) => {
    const list = kind === 'gimmick' ? S.index.gimmicks : kind === 'spawner' ? S.index.spawners : S.index.enemies;
    const it = list.find((x) => x.name === name);
    if (!it) throw new Error(`no ${kind} ${name}`);
    if (kind === 'gimmick') { const all = Object.values(it.templates); return all.find((t) => t.x || t.y) || all[0]; }
    return it.template;
  };
  // Shipped placements put walking enemies' points 24 px above the floor, low ones (bone pillars) on it.
  const enemy = (list, name, cx, py, { face = 0, cond = 0, flags } = {}) => {
    const t = clone(tmpl('enemy', name)); t.x = ((cx * 16 + 8) << 1) | face; t.y = py | (cond << 14);
    if (flags !== undefined) t.flags = flags;
    list.push(t); return t;
  };
  const gimmick = (name, px, py, words) => {
    const tp = tmpl('gimmick', name), t = clone(tp);
    delete t.stage; setDepth(t, 0);
    Object.assign(t, { x: px, y: py & 0xFFFF, flags: 0 });
    if (tp.x || tp.y) t.params = shiftItemPositions(t, t.x - tp.x, t.y - GY(tp.y), true, true);
    if (name === 'setItem') t.params = wordsHex([t.x, t.y, (13 << 16) | 0]);
    if (words) { const w = hexWords(t.params); for (const [k, v] of Object.entries(words)) w[+k] = v >>> 0; t.params = wordsHex(w); }
    p.normal.gimmicks.push(t); return t;
  };
  const link = (from, to) => { const g = p.normal.gimmicks; linkChild(g.indexOf(from), g.indexOf(to)); };
  const N = p.normal.enemies;
  const hall = floorAt(37, 32), balcony = floorAt(38, 17), lower = floorAt(72, 42), mid = floorAt(98, 30), top = floorAt(76, 17);
  const room39 = floorAt(112, 42), gallery = floorAt(50, 5), band2 = floorAt(60, 54), band3 = floorAt(110, 66);

  // ---- player starts (both difficulties): the hall floor, facing right
  const starts = Array.from({ length: 6 }, (_, i) => [(((34 + i) * 16 + 8) << 1) | 1, hall - 1]);
  p.normal.players = clone(starts); p.hard.players = clone(starts);

  // ---- the hall: a walker facing left, a spawner, a flyer, the lift, a magnet hook, a candle, a mirror
  enemy(N, 'axe_am', 52, hall - 24, { face: 0 });
  const sp = clone(tmpl('spawner', 'zombi'));
  Object.assign(sp, { x1: 44 * 16, x2: 50 * 16, y1: hall - 6, y2: hall });   // (spawner x: plain pixels)
  p.normal.spawners.push(sp);
  enemy(N, 'imp', 53, 30 * 16, { face: 0 });                               // flies
  gimmick('moveFloor', 59 * 16, hall - 8, { 0: 1, 1: 0, 2: 0, 3: 40, 4: 0, 5: 59 * 16, 6: hall - 8, 7: 59 * 16, 8: top - 8 });   // the lift
  gimmick('magnetHook', 46 * 16, 32 * 16).params = wordsHex([46 * 16, 32 * 16]);
  gimmick('candle', 42 * 16 + 8, balcony - 80, { 0: 0 });
  gimmick('warpMirror', 38 * 16, balcony, { 0: 110 * 16, 1: band3, 2: 2 });          // both ways, with the one at the bottom

  // ---- the lower hall: co-op / solo enemies, behaviour flags, a fire pillar, spikes, a pickup, a blade, the switch door
  gimmick('firePillar', 67 * 16 + 8, lower, { 0: 0, 1: 0, 2: 0, 3: 1, 4: f32(2), 5: f32(2) });   // burns on a cycle
  gimmick('guillotine', 69 * 16 + 8, ceilAt(69, 42) + 4);                              // swinging blade
  enemy(N, 'ya_skl', 71, lower - 24, { face: 1, cond: 1 });                           // co-op only
  enemy(N, 'axe_am', 75, lower - 24, { face: 1, cond: 2 });                           // solo only
  enemy(N, 'honeb', 79, lower - 1, { face: 0, flags: 3 });                            // three stacked skulls
  gimmick('setItem', 87 * 16, lower - 16);                                            // a pickup
  const sw = gimmick('switch', 90 * 16 + 8, lower - 1);
  const doorTop = ceilAt(94, 42), doorH = floorAt(94, 42) - doorTop;
  const door = gimmick('shutterV', 94 * 16, doorTop, { 0: 2, 1: -doorH, 2: f32(1) });  // 16×96
  link(sw, door);
  gimmick('treasureBox', 116 * 16 + 8, room39 - 1);                                   // behind it: a chest with loot

  // ---- the middle rooms: a floor plate that puts out a fire pillar, an eye; a candle before Brauner's room
  const plate = gimmick('footSwitch', 98 * 16 + 8, mid - 1, { 0: 0, 1: 1 });
  const fire = gimmick('firePillar', 106 * 16 + 8, mid, { 0: 0, 1: 0, 2: 1, 3: 1, 4: f32(2), 5: f32(1) });
  link(plate, fire);
  enemy(N, 'eye', 82, floorAt(82, 30) - 10, { face: 1 });
  gimmick('candle', 76 * 16 + 8, top - 80, { 0: 0 });

  // ---- the rest of the castle: the gallery on top, the corridor and the bottom band; the mirror back up
  enemy(N, 'axe_am', 50, gallery - 24, { face: 1 });
  gimmick('candle', 60 * 16 + 8, gallery - 80, { 0: 0 });
  enemy(N, 'ya_skl', 90, band2 - 24, { face: 0 });
  gimmick('warpMirror', 110 * 16, band3, { 0: 38 * 16, 1: balcony, 2: 2 });
  gimmick('candle', 105 * 16 + 8, band3 - 80, { 0: 0 });

  // ---- Hard: the same, plus a minotaur in room 39
  p.hard.enemies = clone(N); p.hard.spawners = clone(p.normal.spawners); p.hard.gimmicks = clone(p.normal.gimmicks);
  enemy(p.hard.enemies, 'minoHD', 108, room39 - 24, { face: 0 });

  // ---- level settings: titles, background, music, boss room
  const bossRoom = p.hit[(17 * W) + 100] >> 8;
  Object.assign(p, { title: 'Example Castle', far: 'stage00_05', bgm: 'BGM_EX_CASTLE', bgm_boss: 'BGM_2_B2', boss_room: bossRoom,
    titles: { de: 'Beispielschloss', fr: "Château d'exemple", es: 'Castillo de ejemplo', it: 'Castello di esempio', ja: 'サンプル城' } });
  S.chunks.clear(); S.roomsDirty = true; fillLevelTab(); loadFar(); renderScript(); showProps(); draw();
  return { hall, balcony, lower, mid, top, room39, gallery, band2, band3, doorH, bossRoom, slivers: [...slivers],
           enemies: N.length, gimmicks: p.normal.gimmicks.length, hardEnemies: p.hard.enemies.length };
})();
