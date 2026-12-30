// On an OpenHoD game no text of the editor names what only another game has: the HoD proxy, dxgi.dll, the older PC build, or the
// game mods that OpenHoD does by itself. Run on a freshly loaded editor page:
//   await (await fetch('/static/tests/openhodwords.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
// It opens dialogs and changes a level only in memory; nothing is saved.
(async () => {
  const out = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail)]);
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  for (let k = 0; k < 200 && !S.ready; k++) await sleep(100);
  const BAD = /\bproxy\b|dxgi|the older PC build|Dojutsu|Enhanced Level Editor|Bigger sound|Gamepad on message|game mod Music zones|Custom time limit game mod|other than OpenHoD|another game they need|needs the game mod\)/i;
  const seen = new Map();
  const look = (where) => {
    const add = (t) => { t = (t || '').replace(/\s+/g, ' ').trim(); if (t && BAD.test(t) && !seen.has(t)) seen.set(t, where); };
    const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    while (w.nextNode()) if (!/^(SCRIPT|STYLE)$/.test(w.currentNode.parentNode.nodeName) && !w.currentNode.parentNode.closest('[data-other-game].hidden')) add(w.currentNode.nodeValue);
    for (const el of document.querySelectorAll('*')) for (const a of ['title', 'placeholder', 'aria-label', 'label', 'data-tip', 'alt']) add(el.getAttribute(a));
  };
  const was = { target: S.index.target, max: S.index.max_stages, limits: S.index.custom_enemy_limits, mods: S.index.game_mods, confirm: window.confirm, level: S.project };
  try {
    window.confirm = () => true;
    S.index.target = Object.assign({}, S.index.target, { openhod: true, boss_rooms: true });
    S.index.game_mods = Object.assign({}, S.index.game_mods, { 'collision-shapes': Object.assign({}, (S.index.game_mods || {})['collision-shapes'], { built_in: true }) });
    await openProject(newProject({ name: 'zz_words', title: 'Words', width: 500, height: 96 }));
    look('start');
    const p = S.project, pl = place();
    COLLISION.forEach((c, i) => { const v = typeof c === 'object' ? (Array.isArray(c) ? c[0] : c.code) : c; if (typeof v === 'number') p.hit[40 * p.width + 20 + i] = 0x100 | v; });
    p.custom_time_limit = true; p.time_limit_minutes = 12;
    pl.players = [[xWord(100, 1), yWord(500, 0)]];
    const names = (S.index.enemies || []).map((e) => e.name || e).filter((n) => typeof n === 'string');
    names.forEach((n, i) => pl.enemies.push({ name: n, x: xWord(200 + i * 40, 1), y: yWord(500, 0), flags: 0, params: '0'.repeat(16) }));
    const gims = (S.index.gimmicks || []).map((g) => g.name || g).filter((n) => typeof n === 'string');
    gims.forEach((n, i) => pl.gimmicks.push({ name: n, x: 200 + i * 40, y: 700, flags: 0, params: '0'.repeat(64) }));
    const said = [];
    const texts = (r) => (r || []).forEach((m) => { const t = typeof m === 'string' ? m : m.msg; if (BAD.test(t)) seen.set(t, 'level check'); else said.push(t); });
    // one custom enemy of each base, placed: the level check's words about copies
    p.custom_enemies = S.index.custom_enemy_bases.slice(0, 90).map((b, i) => ({ id: 'w' + i, name: 'W' + i, base: b.name, ai: {} }));
    p.custom_enemies.forEach((c, i) => pl.enemies.push({ name: '@' + c.id, x: xWord(200 + i * 40, 1), y: yWord(600, 0), flags: 0, params: '0'.repeat(16) }));
    texts(validate());
    texts(checkLevel());
    ok('enemies and gimmicks tried', names.length > 40 && gims.length > 10, { enemies: names.length, gimmicks: gims.length });
    for (const [kind, list] of [['enemy', pl.enemies], ['gimmick', pl.gimmicks]]) {
      for (let i = 0; i < list.length; i++) {
        S.sel = { kind, i };
        try { showProps(); } catch (e) { ok(`properties of ${kind} ${list[i].name}`, false, e.message); break; }
        look(`${kind} ${list[i].name}`);
      }
    }
    S.sel = null;
    for (const c of p.custom_enemies) { try { ceOpen(c.id); } catch (e) { ok('custom enemy ' + c.base, false, e.message); break; } look('custom enemy ' + c.base); texts([bossNote('@' + c.id)]); }
    for (const id of ['ce-mini', 'ce-fixed']) for (const o of [...$(id).options]) { $(id).value = o.value; $(id).dispatchEvent(new Event('change')); look(`${id} ${o.value}`); }
    document.querySelectorAll('dialog[open]').forEach((d) => d.close());
    for (const row of COLLISION) texts([collTip(row[0])]);
    for (const b of document.querySelectorAll('[data-layer]')) { b.click(); await sleep(20); look('layer ' + b.dataset.layer); }
    look('end');
    ok('no text names what only another game has', !seen.size, `${seen.size} texts`);
    for (const [t, w] of seen) { const at = t.search(BAD); ok(`[${w}]`, false, t.slice(Math.max(0, at - 110), at + 150)); }

    // ---- what no longer holds on OpenHoD: the console's list of 32, DLC bosses past cell 409 online
    S.index.max_stages = 0; updateLevelInfo();
    ok('no end of the chapter list where the game has none', /chapters in the game now/.test($('l-info').textContent) && !/ of \d+ chapter/.test($('l-info').textContent), $('l-info').textContent);
    S.index.max_stages = 99; updateLevelInfo();
    ok('its number where it has one', / of 99 chapter-list slots/.test($('l-info').textContent), $('l-info').textContent);
    ok('a level 500 cells wide with DLC bosses: no warning about online positions', !validate().some((t) => /409|wrong positions/.test(t)), validate().filter((t) => /409/.test(t)));

    const plain = names.find((n) => !/^DLL_/.test(n) && !BOSSES.has(n) && !(S.index.boss_byte_classes || []).includes(n));
    ok('a Stage boss of any base-game class gets the boss HP', plain && bossByteApplies(plain) && !bossByteApplies('DLL_FCskl'), plain);
    S.index.custom_enemy_limits = Object.assign({}, S.index.custom_enemy_limits, { kill_count_packages: null }); ceOpen('w0');
    ok('no package is said to lose its kill counts', !/never defeated|package/.test($('ce-limits').textContent), $('ce-limits').textContent);
    $('dlg-enemies').close();

    // ---- another game: its texts are there again
    S.index.target.openhod = false; hostWordsPage();
    const shown = (el) => !el.closest('.hidden');
    const need = [...document.querySelectorAll('[data-other-game]')];
    ok('another game: what needs a game mod is said', need.length >= 3 && need.every((el) => !el.classList.contains('hidden')) &&
      /Enhanced Level Editor/.test($('l-timelimit').closest('.pair').title) && /cell 409/.test(validate().join()), need.length);
    ok('another game: the proxy\'s own list of boss classes', !bossByteApplies(plain));
    S.index.target.openhod = true; hostWordsPage();
    ok('and gone again on OpenHoD', need.every((el) => !shown(el)) && !BAD.test($('l-timelimit').closest('.pair').title));
  } catch (e) { ok('exception', false, e.stack); }
  finally { S.index.target = was.target; S.index.max_stages = was.max; S.index.custom_enemy_limits = was.limits; S.index.game_mods = was.mods; window.confirm = was.confirm; }
  return out;
})();
