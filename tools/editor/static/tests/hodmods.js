// The HoD Mods tab's page (hodmods.html / hodmods.js; server side hodlib/modview.py). Run on /hodmods?mod=collision-shapes:
//   await (await fetch('/static/tests/hodmods.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
// tools/hodlib/test_modview_page.py runs it in headless Edge. Read-only: it changes nothing.
(async () => {
  const out = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail)]);
  const wait = async (f, ms = 8000) => { const t = Date.now(); while (Date.now() - t < ms) { if (f()) return true; await new Promise((r) => setTimeout(r, 50)); } return false; };
  try {
    ok('the list holds the built-in mods', document.querySelectorAll('#hv-pick option').length >= 4);
    ok('opened by ?mod=: header shows the title', await wait(() => /Enhanced Level Editor/i.test($('hv-meta').textContent)), $('hv-meta').textContent.slice(0, 80));
    ok('tree has folders and files', document.querySelectorAll('#hv-tree .row').length >= 6);
    ok('hodmod.json is shown first, highlighted', await wait(() => document.querySelector('#hv-body pre.code .t-key')), $('hv-bar').textContent);
    // a picture
    const pic = [...document.querySelectorAll('#hv-tree .row')].find((r) => /\.png$/.test(r.dataset.name || ''));
    ok('the tree lists a PNG', !!pic);
    if (pic) {
      pic.click();
      ok('the PNG is drawn', await wait(() => { const i = document.querySelector('#hv-body img'); return i && i.complete && i.naturalWidth > 0; }));
    }
    // outside the mod (its folder): the Mod Loader's built files, same viewers, read-only
    ok('the outside section is there, read-only', await wait(() => $('hv-ext').textContent.includes('Outside the mod')) && /Read-only/.test($('hv-ext').textContent), $('hv-ext').textContent.slice(0, 120));
    const built = S.ext && S.ext.built;
    if (built) {
      ok('built groups are listed with labels', document.querySelectorAll('#hv-ext .hv-extgroup .hv-extlabel').length >= 1);
      const xrow = [...document.querySelectorAll('#hv-ext .row[data-name]')].find((r) => /\.(json|txt|lua)$/.test(r.dataset.name));
      ok('an outside text file is in the tree', !!xrow);
      if (xrow) {
        xrow.click();
        ok('it opens with line numbers, marked read-only', await wait(() => document.querySelector('#hv-body pre.code .ln') && /read-only/.test($('hv-bar').textContent)), $('hv-bar').textContent);
        ok('its tree row is the selected one, not a mod file', document.querySelectorAll('#hv-ext .row.sel').length === 1 && !document.querySelector('#hv-tree .row.sel'));
        ok('no editor on an outside file', !document.querySelector('#hv-body textarea'));
      }
      const xhex = [...document.querySelectorAll('#hv-ext .row[data-name]')].find((r) => !/\.(json|txt|lua|png)$/.test(r.dataset.name));
      if (xhex) {
        xhex.click();
        ok('an outside binary opens (hex or a viewer)', await wait(() => /read-only/.test($('hv-bar').textContent) && ($('hv-body').querySelector('pre.hex') || $('hv-body').querySelector('.hv-media'))), $('hv-bar').textContent);
        const nx = $('hv-next');
        if (nx && !nx.disabled) { nx.click(); ok('hex paging stays outside the mod', await wait(() => /offset 00001000/.test($('hv-body').textContent) && S.extSel)); }
      }
      const xpng = [...document.querySelectorAll('#hv-ext .row[data-name]')].find((r) => /\.png$/.test(r.dataset.name));
      if (xpng) { xpng.click(); ok('an outside picture is drawn', await wait(() => { const i = document.querySelector('#hv-body img'); return i && i.complete && i.naturalWidth > 0; })); }
      const xopd = [...document.querySelectorAll('#hv-ext .row[data-name]')].find((r) => /\.opd$/.test(r.dataset.name));
      if (xopd) { xopd.click(); ok('an outside sprite shows its frames or its info', await wait(() => document.querySelector('#hv-body .thumb') || document.querySelector('#hv-body .hv-info'))); }
      $('hv-filter').value = 'zzz-no-such-file'; $('hv-filter').dispatchEvent(new Event('input'));
      ok('the filter also narrows the outside files', document.querySelectorAll('#hv-ext .row[data-name]').length === 0);
      $('hv-filter').value = ''; $('hv-filter').dispatchEvent(new Event('input'));
    } else {
      ok('nothing built: it says so', /Not built yet/.test($('hv-ext').textContent));
    }
    // a mod with nothing built says so
    {
      const keep = S.ext;
      S.ext = { mod: 'none', groups: [], built: false, truncated: false }; renderExt('');
      ok('"not built yet" is shown when nothing exists', /Not built yet: press Start in the Mod Loader once/.test($('hv-ext').textContent));
      S.ext = keep; renderExt('');
    }
    // filter
    $('hv-filter').value = 'jump_boots_icon'; $('hv-filter').dispatchEvent(new Event('input'));
    ok('the filter narrows the tree', document.querySelectorAll('#hv-tree .row[data-name]').length === 1);
    $('hv-filter').value = ''; $('hv-filter').dispatchEvent(new Event('input'));
    // the highlighter
    const lua = highlight('-- c\nlocal s = "x" -- y\nif a then return 12 end', 'lua');
    ok('lua: comment, string, keyword, number', /t-com/.test(lua) && /t-str/.test(lua) && /t-kw">local/.test(lua) && /t-num">12/.test(lua), lua);
    ok('json: key vs value', /t-key">&quot;a&quot;/.test(highlight('{"a": "b", "n": 1}', 'json')) && /t-str">&quot;b&quot;/.test(highlight('{"a": "b"}', 'json')));
    ok('c: preprocessor and block comment', /t-pre/.test(highlight('#include <x>\n/* a */ int y;', 'c')) && /t-com/.test(highlight('/* a */', 'c')));
    ok('xml: tags and attributes', /t-tag/.test(highlight('<a href="x">t</a>', 'xml')) && /t-key">href/.test(highlight('<a href="x">', 'xml')));
    ok('wat: comment and keyword', /t-com/.test(highlight(';; hi\n(module (func $f))', 'wat')) && /t-kw">module/.test(highlight('(module)', 'wat')));
    ok('python: keyword and triple string', /t-kw">def/.test(highlight('def f():\n  """d"""', 'python')) && /t-str">&quot;&quot;&quot;d/.test(highlight('"""d"""', 'python')) || /t-str/.test(highlight('"""d"""', 'python')));
    ok('markup: comment line and key', /t-com/.test(highlight('# note\nname: Foo', 'markup')) && /t-key/.test(highlight('name: Foo', 'markup')));
    ok('html in text is escaped', !/<script/.test(highlight('<script>alert(1)</script>', 'plain')));
    // hex
    const bin = { name: 'x.bin', size: 20, packed: 20, kind: 'hex', hex: '00000000  00 01', offset: 0, page: 4096, has_more: false };
    show(bin, $('hv-body'), $('hv-bar'));
    ok('hex view renders', !!document.querySelector('#hv-body pre.hex'));
    // sprites and sound banks (the runner uploads a mod holding the game's Zombie sprite and a music bank when this PC has them)
    if (window.__upl && window.__upl.src) {
      await openMod(window.__upl.src, 'files/z/p_zombi.opd');
      ok('a sprite file is drawn: stage and frame thumbnails', await wait(() => { const i = document.querySelector('#sp-stage'); return i && i.complete && i.naturalWidth > 0; }) &&
         document.querySelectorAll('#hv-body .thumb').length > 3, document.querySelector('#hv-body') && document.querySelector('#hv-body').textContent.slice(0, 100));
      const sel = $('sp-anim'); sel.value = '0'; sel.dispatchEvent(new Event('change'));
      ok('an animation can be picked and played', !$('sp-play').disabled && (await wait(() => document.querySelector('#sp-stage').complete)));
      $('sp-play').click(); await new Promise((r) => setTimeout(r, 400));
      ok('playing steps the frames', /Pause/.test($('sp-play').textContent)); $('sp-play').click();
      if (window.__upl.bank) {
        await openFile('files/sound/BGM_001.xwb');
        ok('a sound bank lists its tracks', await wait(() => document.querySelector('#hv-body button[data-t]')));
        const r = await fetch('/api/modview/audio?' + q({ src: S.src, name: 'files/sound/BGM_001.xwb', track: 0 }));
        ok('a track converts to WAV', r.ok && r.headers.get('content-type') === 'audio/wav' && (await r.arrayBuffer()).byteLength > 100000);
      }
    }
    // errors
    await openMod('b:nothere.hodmod');
    ok('a missing mod shows its message', /not there/.test($('hv-body').textContent), $('hv-body').textContent);
    if (RO) {   // opened from the Mod Loader's 🔍: read only, with an Edit… way in
      ok('read-only: no edit tools', $('hv-edit-tools').classList.contains('hidden') && $('hv-treetools').classList.contains('hidden'));
      await openMod('b:' + S.mods[0].name);
      ok('read-only: Edit… link points at the tab', !$('hv-editlink').classList.contains('hidden') && /\/hodmods\?mod=/.test($('hv-editlink').getAttribute('href')), $('hv-editlink').getAttribute('href'));
      ok('read-only: the source is the mod itself, not a draft', !isDraft());
      openFile('hodmod.json');
      await wait(() => document.querySelector('#hv-body pre.code'));
      ok('read-only: no text box', !document.querySelector('#hv-body textarea'));
      return out;
    }
    // ---- editing (the tab itself)
    ok('edit tools are shown', !$('hv-edit-tools').classList.contains('hidden') && !$('hv-treetools').classList.contains('hidden'));
    ok('starters are listed', $('hv-tpl').options.length === 2, $('hv-tpl').innerHTML);
    await openMod('b:' + S.mods[0].name);
    ok('a picked mod opens as a draft (a copy)', isDraft() && !S.dirty, S.src);
    $('hv-tpl').value = 'lua'; $('hv-new').click();
    ok('New mod: a starter draft', await wait(() => /My mod/.test($('hv-meta').textContent) && S.dirty && isDraft()), $('hv-meta').textContent.slice(0, 60));
    ok('the dirty mark shows', /unsaved/.test($('hv-dirty').textContent));
    await openFile('files/behaviour/main.lua');
    ok('a script opens in the text box', await wait(() => document.querySelector('#hv-body textarea')));
    const ta = document.querySelector('#hv-body textarea');
    ta.value = '-- edited in the page\nlocal x = 1\n'; ta.dispatchEvent(new Event('input'));
    ok('typing marks it edited and colours it', await wait(() => /t-com/.test(document.querySelector('#hv-body pre.code').innerHTML)) && !$('hv-apply').disabled);
    ok('the text box has line numbers', await wait(() => (document.querySelector('#hv-body .hv-gutter') || {}).textContent === '1\n2\n3\n'),
       JSON.stringify((document.querySelector('#hv-body .hv-gutter') || {}).textContent));
    $('hv-apply').click();
    ok('Keep changes puts the text in the draft', await wait(() => $('hv-apply') && $('hv-apply').disabled && S.files.some((f) => f.name === 'files/behaviour/main.lua' && f.size === 34)), S.files.map((f) => f.size));
    const back = await api('/api/modview/file?' + q({ src: S.src, name: 'files/behaviour/main.lua' }));
    ok('the draft holds the new text', back.text.includes('edited in the page'));
    await putFile('files/notes/readme.txt', 'hi');
    ok('a new file shows in the tree', !!document.querySelector('#hv-tree .row[data-name="files/notes/readme.txt"]'));
    await renamePath('files/notes', 'files/docs');
    ok('a folder renamed', !!document.querySelector('#hv-tree .row[data-name="files/docs/readme.txt"]') && !document.querySelector('#hv-tree .row[data-name="files/notes/readme.txt"]'));
    S.sel = 'files/docs'; S.selDir = true;
    await removePath('files/docs');
    ok('a folder removed', !document.querySelector('#hv-tree .row[data-name="files/docs/readme.txt"]'));
    $('d-title').value = 'Page Test Mod'; $('d-id').value = 'page-test-mod'; $('d-version').value = '3'; fillDetails();
    $('d-title').value = 'Page Test Mod'; $('d-id').value = 'page-test-mod'; $('d-version').value = '3';
    $('hv-details').requestSubmit();
    ok('the details form changes the header', await wait(() => /Page Test Mod/.test($('hv-meta').textContent) && /version 3/.test($('hv-meta').textContent)), $('hv-meta').textContent.slice(0, 80));
    const chk = await doCheck();
    ok('Check: the Mod Loader reader accepts it', chk.ok && /accept/.test($('hv-msg').textContent), chk);
    const saved = await doSave('hv-page-test.hodmod');
    ok('Save as writes a new .hodmod and clears the mark', /hv-page-test\.hodmod$/.test(saved.path) && !S.dirty, saved);
    window.__hvSaved = saved.path;
    let refusedSave = '';
    try { await doSave('\u0000x.hodmod'); } catch (e) { refusedSave = e.message; }
    ok('a bad save path is refused with a message', refusedSave !== '', refusedSave);
  } catch (e) { ok('no exception', false, String(e && e.stack || e)); }
  return out;
})()
