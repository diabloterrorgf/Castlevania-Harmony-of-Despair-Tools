// The Art & Sounds page (artbrowser.html / artbrowser.js; server side hodlib/artbrowse.py). Run on /artbrowser by
// tools/modloader/test_artbrowser_page.py in headless Edge, with a synthetic DxLib game folder as the first source and
// a "bare" HoD Mods draft open. It changes nothing but that draft.
(async () => {
  const out = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail)]);
  const wait = async (f, ms = 20000) => { const t = Date.now(); while (Date.now() - t < ms) { try { if (f()) return true; } catch (e) { /* not yet */ } await new Promise((r) => setTimeout(r, 50)); } return false; };
  const $ = (id) => document.getElementById(id);
  const rows = () => [...document.querySelectorAll('#ab-list .row')];
  const row = (text) => rows().find((r) => r.querySelector('.nm').textContent.startsWith(text));
  const pixels = () => { const c = $('sp-play'), d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; let n = 0; for (let i = 3; i < d.length; i += 4) if (d[i]) n++; return n; };
  try {
    ok('the page is ready', await wait(() => AB.ready));
    ok('kinds: the readers\' source kinds', [...$('ab-kind').options].map((o) => o.value).includes('dxlib-game') && $('ab-kindgames').textContent.startsWith('Reads:'));
    ok('the sources are listed, the first picked', await wait(() => document.querySelectorAll('#ab-sources .row').length >= 1 && AB.source), AB.sources);
    ok('its games: every DxLib game the readers know', await wait(() => $('ab-game').options.length === 2), [...$('ab-game').options].map((o) => o.textContent));
    ok('the catalog is listed', await wait(() => AB.cat && rows().length > 0), $('ab-notes').textContent);
    ok('tab counts', +$('n-sprites').textContent >= 2 && +$('n-sounds').textContent >= 1, [$('n-sprites').textContent, $('n-sounds').textContent]);
    ok('recipe and found items are told apart', rows().some((r) => r.querySelector('.tg').textContent === 'recipe') && rows().some((r) => r.querySelector('.tg').textContent === 'found'));

    // a found sheet: frames, pick, play, snippet
    $('ab-filter').value = 'sheet'; $('ab-filter').dispatchEvent(new Event('input'));
    ok('the filter', rows().length === 1, rows().length);
    row('sheet.bmp').click();
    ok('the sheet opens (cell from its size)', await wait(() => AB.sprite && AB.sprite.frames.length === 1), $('ab-msg').textContent);
    const sp = JSON.parse($('it-spec').value);
    ok('the spec shows the cell filled in', JSON.stringify(sp.cell) === '[32,16]', sp);
    sp.cell = [16, 16];
    $('it-spec').value = JSON.stringify(sp);
    $('it-show').click();
    ok('an edited spec: two frames', await wait(() => AB.sprite && AB.sprite.frames.length === 2 && document.querySelectorAll('#sp-frames .fr').length === 2));
    ok('the frames load as pictures (each its drawn size)', await wait(() => [...document.querySelectorAll('#sp-frames .fr')].every((d) => { const i = d.querySelector('img'), f = AB.sprite.frames.find((x) => x.n === +d.dataset.n); return i && i.complete && i.naturalWidth === f.w && f.w > 0; })),
      AB.sprite && AB.sprite.frames);
    document.querySelector('#sp-frames .fr[data-n="1"]').click();
    document.querySelector('#sp-frames .fr[data-n="0"]').click();
    ok('frames picked in order', JSON.stringify(AB.picked) === '[1,0]' && document.querySelector('#sp-frames .fr[data-n="1"] span').textContent.includes('#1'), AB.picked);
    ok('the picked frames play', await wait(() => pixels() > 50), pixels());
    $('sn-name').value = 'sht';
    $('sn-make').click();
    ok('a sprite snippet', await wait(() => $('sn-text').value.includes('"rom-sprite"')), $('ab-msg').textContent);
    const frag = JSON.parse($('sn-text').value);
    ok('its make entry and frames', frag.make['data/sht/p_sht.opd'] && frag.make['data/sht/p_sht.opd'].params.sprites[0].frames.map((f) => f.frame).join() === '1,0', Object.keys(frag.make || {}));
    ok('copy is on; the open draft is offered', !$('sn-copy').disabled && await wait(() => $('sn-draft').options.length >= 1 && !$('sn-add').disabled));
    $('sn-add').click();
    ok('a sprite into a mod with no package: told why', await wait(() => /no package/.test($('sn-res').textContent)), $('sn-res').textContent);

    // an icon from a frame, into the draft
    $('sp-icon').click();
    ok('icon from frame: the Icons tab with its spec', await wait(() => AB.tab === 'icons' && AB.item && JSON.parse($('it-spec').value).rect.join() === '16,0,16,16'), $('it-spec').value);
    ok('the icon is drawn', await wait(() => $('ic-img').complete && $('ic-img').naturalWidth === 16));
    $('ic-cell').value = '101';
    $('sn-make').click();
    ok('an icon snippet: an overlay', await wait(() => $('sn-text').value.includes('"rom-icon"') && JSON.parse($('sn-text').value).overlay), $('ab-msg').textContent);
    $('sn-add').click();
    ok('the icon added to the draft', await wait(() => /Added/.test($('sn-res').textContent)), $('sn-res').textContent);

    // sounds
    $('ab-filter').value = ''; $('ab-filter').dispatchEvent(new Event('input'));
    document.querySelector('.ab-tabs [data-tab="sounds"]').click();
    ok('the Sounds tab', AB.tab === 'sounds' && !!row('bell.wav'));
    AB.lastSound = 0;
    row('bell.wav').querySelector('[data-play]').click();
    ok('▶ plays the sound (a WAV made on the fly)', await wait(() => AB.lastSound > 1000 && $('so-audio').src.startsWith('blob:')), AB.lastSound);
    ok('…and opens it', AB.item && AB.item.label === 'bell.wav' && !$('pane-sound').classList.contains('hidden'));
    $('so-bank').checked = true; $('so-bank').dispatchEvent(new Event('change'));
    ok('ticked into the bank', AB.bank.length === 1 && $('so-picked').textContent.includes('bell.wav'));
    $('sn-name').value = 'VX_BELL';
    $('sn-make').click();
    ok('a sound snippet: the bank', await wait(() => $('sn-text').value.includes('"rom-sound"') && $('sn-text').value.includes('VX_BELL')), $('ab-msg').textContent);

    // errors are shown, not thrown
    document.querySelector('.ab-tabs [data-tab="sprites"]').click();
    row('sheet.bmp').click();
    await wait(() => AB.sprite);
    $('it-spec').value = '{"format": "ooe-sprite"}';
    $('it-show').click();
    ok('a bad spec: the reader\'s words', await wait(() => !$('ab-msg').classList.contains('hidden') && /format/.test($('ab-msg').textContent)), $('ab-msg').textContent);
  } catch (e) {
    ok('no exception', false, String(e && e.stack || e));
  }
  return out;
})();
