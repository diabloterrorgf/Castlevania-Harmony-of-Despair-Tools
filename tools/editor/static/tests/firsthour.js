// A new player's first hour in the Level Editor (2026-12-22). In the editor page's console:
//   await (await fetch('/static/tests/firsthour.js')).text().then((t) => (0, eval)(t))
// Play, Test here, Install and Save without a level say what to do; the question before Play names Play and stays
// short; the four buttons stay in sight in HoD Tools' own window width. Nothing is saved, installed or started.
(async () => {
  const out = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, detail]);
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  for (let k = 0; k < 200 && !S.ready; k++) await sleep(100);
  if (S.dirty) return [['refused', false, 'the open level has unsaved changes: save it first']];
  const was = S.project, realConfirm = window.confirm, bar = $('top'), realValidate = validate, width = bar.style.width;
  const modeWas = S.mode, panelHid = $('check-panel').classList.contains('hidden');
  try {
    document.querySelectorAll('dialog[open]').forEach((d) => d.close());
    S.project = null;
    for (const id of ['btn-play', 'btn-test', 'btn-export', 'btn-save']) {
      status(''); $(id).click(); await sleep(50);
      ok(`${id} without a level says what to do`, /No level is open: make one with New/.test($('status').textContent), $('status').textContent);
    }
    S.project = newProject({ name: 'first_hour_test', title: 'First hour', width: 120, height: 68 });
    validate = () => Array.from({ length: 26 }, (_, i) => 'problem ' + i);
    let asked = '';
    window.confirm = (m) => { asked = m; return false; };
    $('btn-play').click(); await sleep(100);
    ok('Play asks "Play anyway?"', asked.startsWith('Play anyway?'), asked.slice(0, 80));
    ok('a long list is cut, with the count of the rest', asked.split('\n- ').length === 14 && /and 14 more/.test(asked), asked.split('\n- ').length);
    await exportLevelOnce(false);
    ok('Install asks "Install anyway?"', asked.startsWith('Install anyway?'), asked.slice(0, 80));
    for (const w of [1360, 1000]) {
      bar.style.width = w + 'px'; bar.scrollLeft = 0; await sleep(50);
      const b = bar.getBoundingClientRect(), p = $('btn-play-opts').getBoundingClientRect(), s = $('btn-save').getBoundingClientRect();
      ok(`${w} px wide: Save to Play are in sight without scrolling`, p.right <= b.left + w + 1 && s.left >= b.left, `${s.left}-${p.right} of ${b.left + w}`);
    }
    // Play on Normal doesn't ask about Hard; Play on Hard and Install do
    const kept = localStorageGet('hod-play-options');
    try {
      validate = () => ['hard mode has only 0 objects (this mode has 1)', 'Hard enemies are no stronger than Normal ones'];
      const asks = (what, d) => { asked = ''; confirmProblems(what, d); return asked; };
      ok('Play on Normal: no question about Hard', asks('Play', 'normal') === '', asked);
      ok('Play on Hard asks it', /hard mode has only/.test(asks('Play', 'hard')));
      ok('Install asks it', /hard mode has only/.test(asks('Install')));
      validate = () => ['normal mode has only 0 objects (this mode has 1)'];
      ok('Play on Normal with an empty Normal asks', /normal mode/.test(asks('Play', 'normal')));
      localStorage.setItem('hod-play-options', JSON.stringify({ difficulty: 'hard' }));
      validate = () => ['hard mode has only 0 objects (this mode has 1)']; asked = '';
      $('btn-play').click(); await sleep(100);
      ok('the Play button uses the difficulty picked for Play', asked.startsWith('Play anyway?'), asked);
    } finally { if (kept === null) localStorage.removeItem('hod-play-options'); else localStorage.setItem('hod-play-options', kept); validate = realValidate; }
    // the level check: one line per cause, its places behind it
    const p = S.project, start = () => [[96, 800], [128, 800], [160, 800], [192, 800], [224, 800], [256, 800]].map(([x, y]) => [x << 1, y, 0]);
    p.normal.players = start(); p.hard.players = start();
    p.normal.enemies = ['zombi', 'ya_skl'].map((name, i) => ({ name, x: (1000 + 40 * i) << 1, y: 800, flags: 0 }));
    p.normal.gimmicks = []; p.hard.enemies = []; p.hard.gimmicks = [];
    S.mode = 'normal'; $('check-panel').classList.remove('hidden'); checkOpen.clear(); renderCheck();
    const rows = () => [...$('check-list').children], row = (re) => rows().find((li) => re.test(li.textContent));
    const r1 = row(/^\s*A player start is outside every room/);
    ok('12 player starts outside every room: one line with the count', r1 && /12 places/.test(r1.textContent) && rows().filter((li) => /outside every room \(no camera\)/.test(li.textContent)).length === 1, rows().map((li) => li.textContent.trim()).join(' | ').slice(0, 400));
    ok('two different enemies: one line', /An enemy is outside every room.*2 places/s.test((row(/An enemy is outside/) || {}).textContent || ''));
    ok('the counts are the lines', $('check-summary').textContent.includes(`${rows().filter((li) => li.querySelector('.sev.warn')).length} warnings`), $('check-summary').textContent);
    r1.click();
    const places = rows().filter((li) => li.classList.contains('place'));
    ok('a click shows its places, Normal and Hard', places.length === 12 && /Player start 1 · Normal/.test(places[0].textContent) && /Player start 6 · Hard/.test(places[11].textContent), places.map((li) => li.textContent.trim()).join(' | ').slice(0, 300));
    ok('… and goes to the first', S.sel && S.sel.kind === 'player' && S.sel.i === 0 && S.mode === 'normal');
    places[11].click();
    ok('a place goes to that place', S.sel && S.sel.i === 5 && S.mode === 'hard', JSON.stringify(S.sel) + S.mode);
    row(/^\s*A player start is outside every room/).click();
    ok('a second click hides them', !rows().some((li) => li.classList.contains('place')));
    p.normal.enemies.pop(); renderCheck();
    ok('a problem at one place keeps its own words', /zombi is outside every room/.test((row(/zombi is outside/) || {}).textContent || ''));
  } finally { S.mode = modeWas; $('sel-mode').value = modeWas; S.sel = null; checkOpen.clear(); $('check-panel').classList.toggle('hidden', panelHid); validate = realValidate; window.confirm = realConfirm; bar.style.width = width; S.project = was; S.dirty = false; status(''); draw(); }
  return out;
})()
