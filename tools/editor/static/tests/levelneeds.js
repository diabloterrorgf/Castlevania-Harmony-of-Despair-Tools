// Level check: a from-scratch enemy that draws the game's own pictures warns that players need the base game / DLC.
//   await (await fetch('/static/tests/levelneeds.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
// Stubs the library and the placement count; nothing is written.
(async () => {
  const out = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail)]);
  for (let k = 0; k < 200 && !S.ready; k++) await new Promise((r) => setTimeout(r, 100));
  const saved = { lib: CE.lib, count: ceCountPlaced, bases: S.index.custom_enemy_bases };
  try {
    const bases = S.index.custom_enemy_bases.filter((b) => b.basegame), dlc = S.index.custom_enemy_bases.find((b) => !b.basegame);
    ok('bases to test with', bases.length && dlc);
    const level = (base, uuid) => ({ custom_enemies: [{ id: 'q1', name: 'Own Q', own: { name: 'DLL_Q', image_base: '0x82000000' }, library: { id: 'l1', uuid } }] });
    const lib = (base, game) => ({ modules: { DLL_Q: ['harmonyrecomp', 'dojutsu'] }, game_profile: 'harmonyrecomp',
      enemies: [{ id: 'l1', uuid, build: { modules: ['harmonyrecomp', 'dojutsu'] }, own: { name: 'DLL_Q', from: { base, game_art: true }, frames: [game ? { game: 0 } : { file: 'a.png' }] } }] });
    const uuid = '11111111-2222-4333-8444-555555555555';
    window.ceCountPlaced = () => 1;
    CE.lib = lib(bases[0].name, true);
    let r = ceCheck(level(bases[0].name, uuid));
    ok('base game art: a warning naming the base game', r.some((m) => m.sev === 'warn' && /needs? the base game installed/.test(m.msg)) || r.some((m) => m.sev === 'error' && /needs? the base game installed/.test(m.msg)), r);
    if (bases[0].installed) ok('installed: warn, not error', r.some((m) => m.sev === 'warn' && /every player who installs/.test(m.msg)) && !r.some((m) => m.sev === 'error' && /pictures from the game/.test(m.msg)), r);
    if (dlc) {
      CE.lib = lib(dlc.name, true);
      r = ceCheck(level(dlc.name, uuid));
      ok('DLC art: the warning names the DLC', r.some((m) => /need the DLC|needs the DLC/.test(m.msg) && /pictures from the game/.test(m.msg)), r);
    }
    CE.lib = lib(bases[0].name, false);
    r = ceCheck(level(bases[0].name, uuid));
    ok('own pictures: no such warning', !r.some((m) => /pictures from the game/.test(m.msg)), r);
    const b0 = S.index.custom_enemy_bases.find((b) => b.name === bases[0].name), was = b0.installed;
    b0.installed = false; CE.lib = lib(bases[0].name, true);
    r = ceCheck(level(bases[0].name, uuid));
    ok('not installed here: an error', r.some((m) => m.sev === 'error' && /pictures from the game/.test(m.msg)), r);
    b0.installed = was;
  } catch (e) { ok('exception', false, e.stack); }
  finally { CE.lib = saved.lib; window.ceCountPlaced = saved.count; }
  return out;
})();
