// Stage boss (docs/research/ANY_ENEMY_BOSS.md §5 E1/E2): an enemy's "Stage boss" box writes "boss": true and shows Target
// tag and Must be beaten ticked and locked, with a note when the class gets no boss byte (bossbyte.h); the level check warns about a Stage boss placed only in co-op or solo, a
// level with no boss music of its own, two Stage bosses where one plays its own music, and Stage bosses in a Survival
// layer.
// Run on a freshly loaded editor page (needs the level suite_ch1, Chapter 1 copied whole by tests/testlevel.js):
//   await (await fetch('/static/tests/stageboss.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
// Nothing is saved: the test adds objects to the open level and reloads it at the end.
(async () => {
  const LEVEL = await (await fetch('/static/tests/testlevel.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t));
  const out = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail)]);
  const sleep = async (ms) => { await new Promise((r) => setTimeout(r, ms)); if (S.project) drawNow(); };
  const open = async (name) => {
    S.dirty = false; S.edits = 0;
    const sel = $('sel-project'); sel.value = name; await openNamed(name);
    for (let k = 0; k < 100 && !(S.project && S.project.name === name && S.savedAs === name); k++) await sleep(100);
    await sleep(300);
  };
  const tick = (el, v) => { el.checked = v; el.dispatchEvent(new Event('change', { bubbles: true })); };
  const checks = () => checkLevel().map((m) => m.msg);
  for (let k = 0; k < 200 && !S.ready; k++) await sleep(100);
  const realConfirm = window.confirm;
  window.confirm = () => true;
  try {
    document.querySelectorAll('dialog[open]').forEach((d) => d.close());
    await open(LEVEL);
    ok('Chapter 1 copy opened', S.project && S.project.name === LEVEL);
    S.mode = 'normal';
    setLayer('enemies');
    const en = place().enemies;
    en.push({ name: 'ya_skl', x: 2400, y: 900, mid: '00'.repeat(10), flags: 0 });
    const i = en.length - 1, e = en[i];
    S.sel = { kind: 'enemy', i }; showProps();
    ok('the Stage boss box is there, unticked', !!$('br-boss') && !$('br-boss').checked && !$('br-tag').disabled);
    tick($('br-boss'), true);
    ok('Stage boss writes boss: true', e.boss === true && !e.boss_tag && !e.boss_need, e);
    ok('... Target tag and Must be beaten shown ticked and locked', $('br-tag').checked && $('br-need').checked &&
       $('br-tag').disabled && $('br-need').disabled);
    // the boss byte only for the boss-byte list (tools/hodproxy/bossbyte.h, served as boss_byte_classes)
    ok('the server lists the boss-byte classes', Array.isArray(S.index.boss_byte_classes) &&
       S.index.boss_byte_classes.includes('dula00') && !S.index.boss_byte_classes.includes('ya_skl'), S.index.boss_byte_classes);
    ok('on OpenHoD a Skeleton Stage boss gets the boss HP, no note', !onOpenHoD() || $('br-boss-note').classList.contains('hidden'));
    const target = S.index.target;
    S.index.target = Object.assign({}, target, { openhod: false }); showProps();
    ok('another game, a Skeleton Stage boss: the note says the boss byte does not apply', !$('br-boss-note').classList.contains('hidden') &&
       /boss byte doesn't apply/.test($('br-boss-note').textContent), $('br-boss-note').textContent);
    e.name = 'dula00'; showProps();
    ok('... a Dullahan: no note', $('br-boss-note').classList.contains('hidden'));
    S.index.target = target;
    e.name = 'death'; showProps();
    ok('... an exe boss: no note', $('br-boss-note').classList.contains('hidden'));
    // DLL_FCbat vanishes for good out of its home room (KNOWN_BUGS B-boss-selfvanish-handle-alive): a note and a level warning,
    // unless the level has one room only
    e.name = 'DLL_FCbat'; showProps();
    ok('a bat Stage boss: the note says it vanishes out of its room', /vanishes for good/.test($('br-boss-note').textContent), $('br-boss-note').textContent);
    ok('... and the level check warns', checks().some((m) => /vanishes for good when it leaves its start room/.test(m)));
    const hit0 = S.project.hit, hit1 = hit0.slice(); for (let k = 0; k < hit1.length; k++) hit1[k] = (hit1[k] & 0xFF) | (1 << 8);
    S.project.hit = hit1; showProps();
    ok('... a one-room level: no vanish note, no warning', !/vanishes for good/.test($('br-boss-note').textContent) && !checks().some((m) => /vanishes for good/.test(m)));
    S.project.hit = hit0;
    e.name = 'ya_skl'; showProps();
    let lc = checks();
    ok('level check: the mod note names Stage bosses, but where it is part of the game', elefBuiltIn() !== lc.some((m) => /Stage bosses.*Enhanced Level Editor Features/.test(m)), lc);
    const bgm = S.project.bgm_boss;
    S.project.bgm_boss = '';
    ok('level check: no boss music of its own', checks().some((m) => /Stage boss but no boss music/.test(m)));
    S.project.bgm_boss = S.project.bgm;
    ok('... also the stage\'s own track', checks().some((m) => /Stage boss but no boss music/.test(m)));
    S.project.bgm_boss = bgm || 'BGM_1_B1';
    ok('... a boss track: no warning', !checks().some((m) => /Stage boss but no boss music/.test(m)));
    e.y = (e.y & 0x3FFF) | 0x4000;   // (co-op only)
    ok('level check: a co-op-only Stage boss is an error', checkLevel().some((m) => m.sev === 'error' && /must be beaten but is placed only in co-op.*Stage boss/.test(m.msg)));
    e.y &= 0x3FFF;
    // a second Stage boss with music of its own (a stock boss): its death fades the music
    en.push({ name: 'death', x: 3000, y: 900, mid: '00'.repeat(10), flags: 0, boss: true });
    ok('ownBossMusic: a stock boss yes, a stock Skeleton no', ownBossMusic('death') && !ownBossMusic('ya_skl'));
    lc = checks();
    ok('level check: two Stage bosses, one with its own music', lc.some((m) => /2 Stage bosses and .* boss music of its own/.test(m)), lc.filter((m) => /Stage boss/.test(m)));
    en.pop();
    ok('... one Stage boss: no such warning', !checks().some((m) => /Stage bosses and/.test(m)));
    tick($('br-boss'), false);
    ok('unticking takes the key away and unlocks the boxes', !('boss' in e) && !$('br-tag').disabled && !$('br-tag').checked);
  } catch (err) {
    ok('no exception', false, err.stack || String(err));
  } finally {
    window.confirm = realConfirm;
    S.dirty = false; S.edits = 0;
    await open(LEVEL);
  }
  return out;
})();
