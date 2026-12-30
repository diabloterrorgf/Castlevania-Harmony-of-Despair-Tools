// Enemy-switch groups and switched mirrors (docs/research/ENEMY_GATES.md): an enemySwitch's "Waits for" writes word 1
// = 0x4547xxxx, an enemy's "Opens switch groups" writes its gates, the notes and the level check say what is missing,
// and a warpMirror's Behaviour "off until switched on" writes "SWON" and wants a switch that sends on.
// Run on a freshly loaded editor page (needs the level suite_ch1, Chapter 1 copied whole by tests/testlevel.js):
//   await (await fetch('/static/tests/gates.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
// Nothing is saved: the test adds objects to the open level and reloads it at the end.
(async () => {
  const LEVEL = await (await fetch('/static/tests/testlevel.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t));
  const out = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail)]);
  const sleep = async (ms) => { await new Promise((r) => setTimeout(r, ms)); if (S.project) drawNow(); };
  const open = async (name) => {
    S.dirty = false; S.edits = 0;
    const sel = $('sel-project'); sel.value = name; await openNamed(name);   // (awaited: the page may have opened it already)
    for (let k = 0; k < 100 && !(S.project && S.project.name === name && S.savedAs === name); k++) await sleep(100);
    await sleep(300);
  };
  const hex = (words) => words.map((w) => (w >>> 0).toString(16).padStart(8, '0')).join('');
  const change = (el, v) => { el.value = v; el.dispatchEvent(new Event('change', { bubbles: true })); };
  const checks = () => checkLevel().map((m) => m.msg);
  for (let k = 0; k < 200 && !S.ready; k++) await sleep(100);
  const realConfirm = window.confirm;
  window.confirm = () => true;
  try {
    document.querySelectorAll('dialog[open]').forEach((d) => d.close());
    await open(LEVEL);
    ok('Chapter 1 copy opened', S.project && S.project.name === LEVEL);
    S.mode = 'normal';
    // an enemy in group 4
    setLayer('enemies');
    const en = place().enemies;
    en.push({ name: 'zombie', x: 2400, y: 900, mid: '00'.repeat(10), flags: 0 });
    const e = en[en.length - 1];
    S.sel = { kind: 'enemy', i: en.length - 1 }; showProps();
    change($('br-gates'), '4, 4, 300, x 9');
    // (OpenHoD takes group numbers of 16 bits, the old build up to 255)
    const kept = onOpenHoD() ? [4, 300, 9] : [4, 9];
    ok(`Opens switch groups: ${kept.join(', ')} kept, each once`, JSON.stringify(e.gates) === JSON.stringify(kept), e.gates);
    showProps();
    ok('... shown back', $('br-gates').value === kept.join(', '), $('br-gates').value);
    change($('br-gates'), '4, 65535, 65536, 0, 9');
    ok('... 0 and a number past the game\'s last one are left out', JSON.stringify(e.gates) === (onOpenHoD() ? '[4,65535,9]' : '[4,9]'), e.gates);
    showProps(); change($('br-gates'), '4, 9');
    let lc = checks();
    ok('level check: group 4 has no switch', lc.some((m) => /Switch group 4 .*no enemy switch waits/.test(m)), lc.filter((m) => /group/i.test(m)));
    // its switch, a door under it
    setLayer('gimmicks');
    const g = place().gimmicks;
    g.push({ name: 'enemySwitch', x: 1200, y: 900, params: hex([1]), mid: '00'.repeat(10), flags: 0 });
    g.push({ name: '+bossDoor', x: 1300, y: 900, params: hex([0, 1]), mid: '00'.repeat(10), flags: 0 });
    const si = g.length - 2, sw = g[si];
    S.sel = { kind: 'gimmick', i: si }; showProps();
    const wsel = () => $('p-gfields').querySelector('select[data-w="1"]');
    ok('enemySwitch has Waits for', !!wsel() && Number(wsel().value) === 0, wsel() && wsel().value);
    change(wsel(), String(0x45470004));
    let ws = hexWords(sw.params || '');
    ok('Waits for group 4 writes word 1 = EG 0004 and keeps word 0', (ws[1] >>> 0) === 0x45470004 && ws[0] === 1 && switchGroup(sw) === 4, ws);
    ok('... its note counts the group', /Waits for the 1 enemy of group 4/.test($('p-gnote').textContent), $('p-gnote').textContent);
    lc = checks();
    ok('level check: no group warning now', !lc.some((m) => /Switch group 4 .*no enemy switch|waits for group 4/.test(m)), lc.filter((m) => /group/i.test(m)));
    ok('level check: the mod note, but where it is part of the game', elefBuiltIn() !== lc.some((m) => /Enemy switch groups.*Enhanced Level Editor Features/.test(m)));
    change(wsel(), String(0x45470007));
    ok('a group with no enemies: the note warns', /No enemy here is in group 7/.test($('p-gnote').textContent), $('p-gnote').textContent);
    ok('... and the level check', checks().some((m) => /waits for group 7, but no enemy is in it/.test(m)));
    // a switched mirror under the switch
    g.splice(si + 1, 1, { name: '+warpMirror', x: 1300, y: 900, params: hex([1500, 900, 1]), mid: '00'.repeat(10), flags: 0 });
    const mi = si + 1, mir = g[mi];
    S.sel = { kind: 'gimmick', i: mi }; showProps();
    const msel = () => $('p-gfields').querySelector('select[data-w="3"]');
    change(msel(), String(0x53574F4E));
    ok('Behaviour switched on writes SWON', (hexWords(mir.params || '')[3] >>> 0) === 0x53574F4E);
    ok('... a switch sending on: no warning', !/⚠/.test($('p-gnote').textContent), $('p-gnote').textContent);
    sw.params = hex([0, 0x45470004]);   // (the switch sends a trigger)
    showProps();
    ok('... a switch sending a trigger: the note warns', /set it to send on/.test($('p-gnote').textContent), $('p-gnote').textContent);
    g.splice(si, 1);   // (the mirror alone at the top level: nothing above it)
    mir.name = 'warpMirror';
    S.sel = { kind: 'gimmick', i: si }; showProps();
    ok('... alone it never appears', /never appears/.test($('p-gnote').textContent), $('p-gnote').textContent);
  } catch (err) {
    ok('no exception', false, err.stack || String(err));
  } finally {
    window.confirm = realConfirm;
    S.dirty = false; S.edits = 0;
    await open(LEVEL);
  }
  return out;
})();
