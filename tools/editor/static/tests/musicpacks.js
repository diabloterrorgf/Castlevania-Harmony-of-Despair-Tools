// Music packs in the level editor: installed packs' tracks in the music lists, and the level check knows them.
// Run on a freshly loaded editor page (the level editor):
//   await (await fetch('/static/tests/musicpacks.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
// Uses a made-up installed pack (S.index.music_packs) and an unsaved throwaway level "musicpack_test".
(async () => {
  const out = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail)]);
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  for (let k = 0; k < 200 && !S.ready; k++) await sleep(100);
  const realConfirm = window.confirm, keepPacks = S.index.music_packs;
  window.confirm = () => true;
  try {
    document.querySelectorAll('dialog[open]').forEach((d) => d.close());
    S.dirty = false;
    $('btn-new').click();
    $('n-name').value = 'musicpack_test';
    document.querySelector('#dlg-new button[value=ok]').click();
    await sleep(1200);
    S.index.music_packs = [
      { cue: 'BGM_MP99_01', title: 'Test Song One', pack_id: 'abcdef012345', pack_title: 'Test Pack', package: 60 },
      { cue: 'BGM_MP99_02', title: 'Test Song Two', pack_id: 'abcdef012345', pack_title: 'Test Pack', package: 60 },
    ];
    fillMusicSelects();
    const grp = [...$('l-bgm').querySelectorAll('optgroup')].map((g) => g.label);
    ok('a group per music pack', grp.includes('Music pack: Test Pack'), grp);
    ok('its tracks are listed', !!$('l-bgm').querySelector('option[value="BGM_MP99_02"]'));
    ok('boss music list too', !!$('l-bgm-boss').querySelector('option[value="BGM_MP99_01"]'));
    S.project.bgm = 'BGM_MP99_01';
    fillMusicSelects();
    ok('a pack track can be the stage music', $('l-bgm').value === 'BGM_MP99_01', $('l-bgm').value);
    const warns = checkLevel().filter((w) => /Music cue/.test(w.msg || w.text || JSON.stringify(w)));
    ok('the level check does not call it missing', warns.length === 0, warns);
    S.index.music_packs = [];
    fillMusicSelects();
    ok('without the pack it shows as missing', /missing/.test($('l-bgm').selectedOptions[0].textContent), $('l-bgm').selectedOptions[0].textContent);
    S.project.bgm = 'BGM_007';   // (the menus' music: not in the game's table, so no stage plays it)
    const menu = checkLevel().filter((x) => /BGM_007/.test(x.msg || x.text || JSON.stringify(x)));
    ok('the list leaves the menus\' music out, and the check says that no level can play it',
      !S.index.music.some((m) => /^BGM_0/.test(m)) && menu.length === 1 && /no level can play it/.test(JSON.stringify(menu)), menu);
    S.project.bgm = 'BGM_1_1';
    S.index.music_packs = ['constructor', 'toString', '__proto__'].map((k, i) =>
      ({ cue: 'BGM_MP98_0' + i, title: 'T' + i, pack_id: 'abcdef01234' + i, pack_title: k, package: 57 + i }));
    let threw = '';
    try { fillMusicSelects(); } catch (e) { threw = String(e); }
    const g2 = [...$('l-bgm').querySelectorAll('optgroup')].map((g) => g.label);
    ok('packs titled like Object members ("constructor") still list', !threw && g2.includes('Music pack: constructor') && g2.includes('Music pack: __proto__'), threw || g2);
    S.index.music_packs = [];
    // the music import's title follows the picked file until it is typed
    const pick = (name) => { const dt = new DataTransfer(); dt.items.add(new File(['x'], name)); $('mu-file').files = dt.files; $('mu-file').onchange(); };
    $('mu-title').value = '';
    pick('wrong_song.mp3'); pick('right_song.mp3');
    ok('another music file picked: its own title', $('mu-title').value === 'right song', $('mu-title').value);
    $('mu-title').value = 'Typed';
    pick('third.mp3');
    ok('a typed music title stays', $('mu-title').value === 'Typed', $('mu-title').value);
    $('mu-title').value = ''; $('mu-file').value = '';
    const r = await (await fetch('/api/music')).json();
    ok('/api/music lists installed packs', Array.isArray(r.packs), Object.keys(r));
  } catch (e) {
    ok('no exception', false, String(e && e.stack || e));
  } finally {
    S.index.music_packs = keepPacks;
    if (S.project) { S.project.bgm = 'BGM_1_1'; fillMusicSelects(); }
    S.dirty = false;
    window.confirm = realConfirm;
  }
  const bad = out.filter((x) => !x[1]);
  return `musicpacks: ${out.length - bad.length}/${out.length}` + (bad.length ? '\n' + bad.map((x) => `FAIL ${x[0]}: ${x[2]}`).join('\n') : '');
})();
