// Custom enemies survive a save and a reopen: one made from a base-game enemy, a clone with its AI, colours and enemy
// library link, and a plain variant; the level format each kind is saved as (hodlib/version.py LEVEL_FORMAT).
// Run on a freshly loaded editor page (its level suite_ch1 is made by tests/testlevel.js):
//   await (await fetch('/static/tests/cereopen.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
// It saves one level, zz_ce_reopen (projects/zz_ce_reopen.json: the runner deletes it), and reopens suite_ch1 at the end.
(async () => {
  const LEVEL = await (await fetch('/static/tests/testlevel.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t));
  const NAME = 'zz_ce_reopen';
  const out = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail)]);
  const sleep = async (ms) => { await new Promise((r) => setTimeout(r, ms)); if (S.project) drawNow(); };
  const open = async (name) => {
    S.dirty = false; S.edits = 0;
    const sel = $('sel-project'); sel.value = name; await openNamed(name);   // (awaited: the page may have opened it already)
    for (let k = 0; k < 100 && !(S.project && S.project.name === name && S.savedAs === name); k++) await sleep(100);
    await sleep(300);
  };
  const disk = async () => (await fetch('/api/project?name=' + encodeURIComponent(NAME), { cache: 'no-store' })).json();
  for (let k = 0; k < 200 && !S.ready; k++) await sleep(100);
  const realConfirm = window.confirm;
  window.confirm = () => true;
  const bases = S.index.custom_enemy_bases;
  const bg = { id: 'bgz', base: 'zombi', name: 'Base Zombie', desc: 'from the base game', bestiary: true, hp: 77, attack: 9, resist: [10, 0, 0, 0, 0, 0, 0, 0, 0, 0, -10] };
  const cl = { id: 'cl1', base: 'DLL_FCzombi', name: 'Clone Zombie', desc: '', bestiary: true, hp: 300, library: { id: 'zzlib01', version: 4 },
               clone: { name: 'DLL_ZqXwv', image_base: '0x86000000' }, art: { hue: 40, sat: 120, colors: { '0:3': '#ff0000' }, pages: { 'zombi_00.csr': 'zz_page.png' } },
               ai: { mode: 'replace', kind: 'rules', rules: [{ when: [{ k: 'player_within', v: 250 }], then: [{ k: 'walk_toward' }] }] } };
  const va = { id: 'va1', base: 'DLL_FCbat', name: 'Pink Bat', desc: 'a variant', bestiary: false, hp: 40, common: 0, portrait: 'zz_bat.png' };
  const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
  const keeps = (list) => {
    const g = (id) => (list || []).find((c) => c.id === id) || {};
    return [g('bgz').base === 'zombi' && g('bgz').hp === 77 && same(g('bgz').resist, bg.resist) && g('bgz').desc === bg.desc,
            g('cl1').base === 'DLL_FCzombi' && same(g('cl1').clone, cl.clone) && same(g('cl1').ai, cl.ai) && same(g('cl1').art, cl.art) && same(g('cl1').library, cl.library) && g('cl1').hp === 300,
            g('va1').base === 'DLL_FCbat' && g('va1').hp === 40 && g('va1').bestiary === false && g('va1').portrait === 'zz_bat.png' && !g('va1').clone];
  };
  try {
    document.querySelectorAll('dialog[open]').forEach((d) => d.close());
    await open(LEVEL);
    ok('(the index lists the base-game bases)', bases.some((b) => b.name === 'zombi' && b.basegame));
    // a new level (not suite_ch1 renamed: openProject without a file) with the three kinds, placed
    const json = JSON.parse(JSON.stringify(serializeProject()));
    json.name = NAME; delete json.id; delete json.uuid; delete json.former_names;   // (its own identity: a shared uuid makes later suites' pages ask "Is this a copy?")
    json.custom_enemies = [bg, cl, va].map((c) => JSON.parse(JSON.stringify(c)));
    json.normal.enemies = json.normal.enemies.concat(['@bgz', '@cl1', '@va1'].map((n, i) => ({ name: n, x: 600 + 60 * i, y: 700, flags: 0, params: '0000000000000000' })));
    json.hard = JSON.parse(JSON.stringify(json.normal));
    await openProject(json, null); await sleep(100);
    ok('opened: all three kept', keeps(S.project.custom_enemies).every(Boolean), keeps(S.project.custom_enemies));
    await save();
    let d = await disk();
    ok('saved: all three on disk', keeps(d.custom_enemies).every(Boolean), keeps(d.custom_enemies));
    ok('saved as level format 5 (clone, library and base-game enemies)', d.format === 5 && S.index.level_format === 23, [d.format, S.index.level_format]);
    // reopen from disk (Open)
    await open(LEVEL); await open(NAME);
    ok('reopened: the base-game enemy is kept', keeps(S.project.custom_enemies)[0], S.project.custom_enemies);
    ok('reopened: the clone keeps clone, ai, art and library', keeps(S.project.custom_enemies)[1], S.project.custom_enemies.find((c) => c.id === 'cl1'));
    ok('reopened: the plain variant is kept', keeps(S.project.custom_enemies)[2], S.project.custom_enemies.find((c) => c.id === 'va1'));
    ok('reopened: the placed ones still resolve, and the check has no "type the level does not have"', ['@bgz', '@cl1', '@va1'].every((n) => customOf(n)) &&
       !checkLevel().some((it) => /custom enemy type the level does not have/.test(it.msg)), checkLevel().filter((it) => /custom enemy/.test(it.msg)).map((it) => it.msg));
    ok('reopened: no older/newer-editor note', !S.compatNotes.some((n) => !n.spawnerX), S.compatNotes.map((n) => n.msg));
    // saved again after the reopen (Play, Install and Share save first): still all three
    await save();
    d = await disk();
    ok('saved again: all three still on disk, format 5', keeps(d.custom_enemies).every(Boolean) && d.format === 5, [keeps(d.custom_enemies), d.format]);
    // before the index has arrived: the shapes the server accepts are kept
    S.index.custom_enemy_bases = undefined;
    const early = JSON.parse(JSON.stringify(d));
    early.custom_enemies.push({ id: 'bg2', base: 'armc02' }, { id: 'bad1', base: 'not a base' }, { id: 'bad2', base: 'toolongname' });
    sanitizeProject(early);
    ok('without the index list: base-game and DLC bases kept, impossible names dropped', keeps(early.custom_enemies).every(Boolean) &&
       early.custom_enemies.some((c) => c.base === 'armc02') && !early.custom_enemies.some((c) => /^bad/.test(c.id)), early.custom_enemies.map((c) => c.base));
    S.index.custom_enemy_bases = bases;
    const late = JSON.parse(JSON.stringify(d));
    late.custom_enemies.push({ id: 'bg3', base: 'evil' }, { id: 'bad3', base: 'zzzz' });
    sanitizeProject(late);
    ok('with the index list: its base-game names kept, an unknown short name dropped', late.custom_enemies.some((c) => c.base === 'evil') &&
       !late.custom_enemies.some((c) => c.id === 'bad3') && keeps(late.custom_enemies).every(Boolean), late.custom_enemies.map((c) => c.base));
    const num = { width: 10, height: 10, normal: { players: [], enemies: [], spawners: [], gimmicks: [] },
                  custom_enemies: [Object.assign(JSON.parse(JSON.stringify(cl)), { clone: { name: 'DLL_ZqXwv', image_base: 0x86000000 } })] };
    sanitizeProject(num);
    ok('a clone whose guest address is a number (the server takes one) is kept, as text', num.custom_enemies[0].clone && num.custom_enemies[0].clone.image_base === '0x86000000',
       num.custom_enemies[0].clone);
    // the format each kind is saved as
    const sp = { spawners: [{ name: 'zombi', x1: 0, y1: 0, x2: 10, y2: 10 }] };
    ok('format: plain variants 3, with spawners 4', levelFormatOf({ custom_enemies: [va] }) === 3 && levelFormatOf({ custom_enemies: [va], normal: sp }) === 4);
    ok('format: a clone, a library enemy or a base-game one 5 (also with spawners)', levelFormatOf({ custom_enemies: [va, cl] }) === 5 &&
       levelFormatOf({ custom_enemies: [{ id: 'l', base: 'DLL_FCbat', library: { id: 'x', version: 1 } }] }) === 5 &&
       levelFormatOf({ custom_enemies: [bg], normal: sp }) === 5 && levelFormatOf({}) === 2);
    ok('format 6: a base-game one with its own AI or colours or a gravity (made from scratch: 7)', levelFormatOf({ custom_enemies: [va, Object.assign({}, bg, { ai: cl.ai })] }) === 6 &&
       levelFormatOf({ custom_enemies: [Object.assign({}, bg, { art: cl.art })] }) === 6 && levelFormatOf({ custom_enemies: [Object.assign({}, cl, { gravity: 0.5 })] }) === 6 &&
       levelFormatOf({ custom_enemies: [{ id: 'o', base: 'own' }] }) === 7 &&   /* (made from scratch: 7, 0.2.0 drops it) */ levelFormatOf({ custom_enemies: [cl] }) === 5 && S.index.level_format === 23);
    const free = Object.assign({}, cl, { clone: { name: cl.clone.name } });   /* (made for OpenHoD: no guest address) */
    ok('format 16: a clone that names no guest address; with one it stays 5', cl.clone.image_base !== undefined && levelFormatOf({ custom_enemies: [free] }) === 16 &&
       levelFormatOf({ custom_enemies: [cl] }) === 5);
    ok('format 7: a wall using an own wall picture (pictures no wall uses do not count)', levelFormatOf({ own_walls: { ewall: [{ image: 'a.png' }], bwall: [] } }) === 2 &&
       levelFormatOf({ normal: { gimmicks: [{ name: 'eraseWall', params: wordsHex([0xFFFFFFFF, 0]) }] } }) === 7 &&
       levelFormatOf({ normal: { gimmicks: [{ name: 'eraseWall', params: wordsHex([3, 0]) }] } }) === 2);
    ok('a level from a newer editor (format 99) keeps its number and gets the newer-editor note', savedFormat({ format: 99, custom_enemies: [va] }) === 99 &&
       levelCompatNotes({ format: 99, normal: {} }).some((n) => /newer level editor/.test(n.msg)));
    // a variant-only level saves as 3 (no spawners)
    S.project.custom_enemies = [JSON.parse(JSON.stringify(va))];
    for (const m of ['normal', 'hard']) { S.project[m].spawners = []; S.project[m].enemies = S.project[m].enemies.filter((e) => e.name[0] !== '@' || e.name === '@va1'); }
    await save();
    d = await disk();
    ok('a level with only a plain variant (no spawners) is saved as format 3', d.format === 3 && d.custom_enemies.length === 1, d.format);
  } catch (e) {
    ok('no exception', false, e.stack || String(e));
  } finally {
    S.index.custom_enemy_bases = bases;
    window.confirm = realConfirm;
    document.querySelectorAll('dialog[open]').forEach((d) => d.close());
    await open(LEVEL);
    S.dirty = false;
  }
  return out;
})();
