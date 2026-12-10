// Level check: a copy of R. The Count (OA Dracula) in a room wider than DRACULA_ROOM_MAX gets one warning
// (T-editor-dracula-small-room). Run on a freshly loaded editor page; made-up project and enemies, restored after:
//   await (await fetch('/static/tests/draculaarea.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
(async () => {
  const out = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail)]);
  for (let k = 0; k < 200 && !S.ready; k++) await new Promise((r) => setTimeout(r, 100));
  const keepProject = S.project, keepCustom = customOf;
  try {
    const all = () => true;
    const W = 80, H = 20;   // cells (16 px): the room is the first W2 columns of rows 5-15, room number 3
    const level = (roomCells) => {
      const hit = new Array(W * H).fill(0);
      for (let y = 5; y < 15; y++) for (let x = 2; x < 2 + roomCells; x++) hit[y * W + x] = 3 << 8;
      return hit;
    };
    S.project = { width: W, height: H, hit: level(30) };   // 480 px
    customOf = (n) => (n === '@oa' ? { id: 'oa', base: 'DLL_FcDracula', clone: true } : n === '@own' ? { id: 'own', base: 'DLL_FcDracula' } : null);
    const q = (name) => ({ enemies: [{ name, x: 600, y: 160 + 8 }], gimmicks: [], spawners: [], players: [] });
    const dr = (notes) => notes.filter((t) => /copies wander far/.test(t));
    ok('480 px room: no note', dr(bossStageNotes(q('@oa'), all, 'Normal')).length === 0);
    S.project.hit = level(50);   // 800 px
    const w = dr(bossStageNotes(q('@oa'), all, 'Normal'));
    ok('800 px room: one note naming the width', w.length === 1 && /is 800 px wide/.test(w[0]) && new RegExp(DRACULA_ROOM_MAX + ' px wide').test(w[0]), w);
    ok('a stock R. The Count (not a clone): no note', dr(bossStageNotes(q('DLL_FcDracula'), all, 'Normal')).length === 0);
    ok('a non-clone variant: no note', dr(bossStageNotes(q('@own'), all, 'Normal')).length === 0);
    ok('inspector note names the limit', BOSS_NEEDS.DLL_FcDracula.includes(String(DRACULA_ROOM_MAX)));
  } catch (err) {
    ok('exception', false, err.stack);
  } finally { S.project = keepProject; customOf = keepCustom; }
  return out;
})();
