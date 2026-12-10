// Boss notes for Menace, Brauner and Dracula copies (T-editor-boss-room-notes): a copy made in the Enemy Maker gets the
// room-size note (BOSS_COPY_NEEDS) instead of the stock coordinates, the stock boss keeps them, and the level check
// warns once per boss kind when a copy's room (along its own row and column) is smaller than BOSS_COPY_ROOM. Run on a
// freshly loaded editor page; made-up project and enemies, restored after:
//   await (await fetch('/static/tests/bosscopyroom.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
(async () => {
  const out = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail)]);
  for (let k = 0; k < 200 && !S.ready; k++) await new Promise((r) => setTimeout(r, 100));
  const keepProject = S.project, keepCustom = customOf;
  try {
    const all = () => true;
    // a level W x H cells with one room (number 3) of rw x rh cells at cell (2, 2)
    const level = (W, H, rw, rh) => {
      const hit = new Array(W * H).fill(0);
      for (let y = 2; y < 2 + rh; y++) for (let x = 2; x < 2 + rw; x++) hit[y * W + x] = 3 << 8;
      return { width: W, height: H, hit };
    };
    const kinds = { '@me': 'last', '@br': 'brau', '@dr': 'x1dr00', '@gg': 'fafni' };
    customOf = (n) => (kinds[n] ? { id: n.slice(1), base: kinds[n] } : null);
    // an enemy at cell (4, 4) of the room: x in level units is px * 2, y is the feet (px, cell row 4 + 8)
    const q = (...names) => ({ enemies: names.map((name) => ({ name, x: (4 * CELL + 8) * 2, y: 4 * CELL + 8 })), gimmicks: [], spawners: [], players: [] });
    const rn = (notes) => notes.filter((t) => /maps his own stage's spots onto the room he stands in/.test(t));
    // notes
    ok('Menace copy: size note', /2592 x 1328/.test(bossNote('@me')) && !/x 560-3152/.test(bossNote('@me')), bossNote('@me'));
    ok('Brauner copy: size note', /672 x 192/.test(bossNote('@br')) && !/3152-3824/.test(bossNote('@br')), bossNote('@br'));
    ok('Dracula copy: size note', /512 px across/.test(bossNote('@dr')) && !/x 64-576/.test(bossNote('@dr')), bossNote('@dr'));
    ok('stock Menace keeps the stock coordinates', /x 560-3152/.test(bossNote('last')) && !/For now/.test(bossNote('last')), bossNote('last'));
    ok('stock Brauner keeps the stock coordinates', /x 3152-3824, y 448-640/.test(bossNote('brau')) && !/For now/.test(bossNote('brau')));
    ok('stock Dracula keeps the stock coordinates', /x 64-576/.test(bossNote('x1dr00')) && !/For now/.test(bossNote('x1dr00')));
    // level check: big enough rooms, no note
    S.project = level(200, 100, 2592 / CELL, 1328 / CELL);
    ok('Menace copy in a 2592 x 1328 room: no note', rn(bossStageNotes(q('@me'), all, 'Normal')).length === 0);
    S.project = level(60, 20, 672 / CELL, 192 / CELL);
    ok('Brauner copy in a 672 x 192 room: no note', rn(bossStageNotes(q('@br'), all, 'Normal')).length === 0);
    S.project = level(60, 20, 512 / CELL, 6);
    ok('Dracula copy in a 512 x 96 room: no note (no height need)', rn(bossStageNotes(q('@dr'), all, 'Normal')).length === 0);
    // too small
    S.project = level(200, 100, 2000 / CELL, 1328 / CELL);
    let w = rn(bossStageNotes(q('@me'), all, 'Normal'));
    ok('Menace copy in a 2000 x 1328 room: one note with both sizes', w.length === 1 && /is 2000 x 1328 px/.test(w[0]) && /2592 x 1328 px/.test(w[0]), w);
    S.project = level(200, 100, 2592 / CELL, 992 / CELL);
    ok('Menace copy in a 2592 x 992 room: a note', rn(bossStageNotes(q('@me'), all, 'Normal')).length === 1);
    S.project = level(60, 20, 608 / CELL, 192 / CELL);
    w = rn(bossStageNotes(q('@br', '@br'), all, 'Normal'));
    ok('two Brauner copies in a 608 px room: one note', w.length === 1 && /672 x 192 px/.test(w[0]), w);
    S.project = level(60, 20, 480 / CELL, 6);
    w = rn(bossStageNotes(q('@dr'), all, 'Hard'));
    ok('Dracula copy in a 480 px room: a note naming 512 px across', w.length === 1 && /512 px across/.test(w[0]) && /^Hard mode/.test(w[0]), w);
    // Menace's floor below MENACE_FLOOR_MAX: a floor note (room big enough), else the size note only
    const fl = (notes) => notes.filter((t) => /floor target band still ends at y 2000/.test(t));
    S.project = level(200, 160, 2592 / CELL, 1328 / CELL);
    let n = bossStageNotes(q('@me'), all, 'Normal');
    ok('Menace copy, floor at y 1360: no floor note', fl(n).length === 0 && rn(n).length === 0, n);
    S.project = level(200, 160, 2592 / CELL, 2400 / CELL);   // (cells 2..151: floor at y 2432)
    n = bossStageNotes(q('@me'), all, 'Normal');
    ok('Menace copy, floor at y 2432: one floor note naming it', fl(n).length === 1 && /floor at y 2432/.test(fl(n)[0]) && rn(n).length === 0, n);
    ok('the Menace copy note names the floor limit', bossNote('@me').includes('y ' + MENACE_FLOOR_MAX));
    ok('the Brauner copy note says only the bottom-left area is his arena', /bottom-left/.test(bossNote('@br')));
    S.project = level(200, 100, 2000 / CELL, 1328 / CELL);
    ok('a stock Menace in a small room: no copy note', rn(bossStageNotes(q('last'), all, 'Normal')).length === 0);
    ok('a Gergoth copy: no copy-room note', rn(bossStageNotes(q('@gg'), all, 'Normal')).length === 0);
    S.project = level(60, 20, 480 / CELL, 6);
    S.project.hit.fill(0);
    ok('a copy outside every room: no copy-room note', rn(bossStageNotes(q('@dr'), all, 'Normal')).length === 0);
    // Ryukotsuki clones (T-em-ryukotsu-form3-face-rule): placed outside 63-81 % across his room -> one side note
    const keepKinds = customOf;
    customOf = (nm) => (nm === '@ry' ? { id: 'ry', base: 'DLL_Ryukotsu', clone: true } : keepKinds(nm));
    const side = (notes) => notes.filter((t) => /faces left in form 3/.test(t));
    const ry = (px) => ({ enemies: [{ name: '@ry', x: px * 2, y: 4 * CELL + 8 }], gimmicks: [], spawners: [], players: [] });
    S.project = level(60, 20, 624 / CELL, 6);   // (room x 2 * CELL .. 2 * CELL + 624)
    const x0 = 2 * CELL;
    ok('Ryukotsuki clone at 74 % across: no side note', side(bossStageNotes(ry(x0 + 464), all, 'Normal')).length === 0);
    n = side(bossStageNotes(ry(x0 + 150), all, 'Normal'));
    ok('Ryukotsuki clone in the left part: one side note with the x range', n.length === 1 && new RegExp(`x ${x0 + 391}-${x0 + 506} px`).test(n[0]), n);
    ok('Ryukotsuki clone right of the step band: a side note', side(bossStageNotes(ry(x0 + 560), all, 'Normal')).length === 1);
  } catch (err) {
    ok('exception', false, err.stack);
  } finally { S.project = keepProject; customOf = keepCustom; }
  return out;
})();
