// "From another game…" (enemies_own.js ownRomImport, server op own_rom_import, hodlib/enemyimport.py): the window opens without
// an enemy, says which enemies are Ready, imports one with its behaviour (reading it from this PC's copy), shows how far it is, can
// be stopped, and leaves the looks-only ones to Use. Needs the Circle of the Moon ROM taken on this PC, or linked in Settings, Your games
// (then the window takes it by itself); else the steps are skipped. Start the server with HOD_IMPORT_ALL=1: without it only the enemies
// seen in the game are Ready.
// The enemies it makes are deleted at the end. Run on an editor page:
//   await (await fetch('/static/tests/romimport.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
(async () => {
  const out = [], made = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail)]);
  const post = async (p, b) => (await fetch(p, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(b) })).json();
  let frame = null;
  try {
    const games = (await post('/api/enemylib/own_rom_games', {})).tables || [];
    const cotm = games.find((t) => t.table === 'cotm') || {};
    if (!cotm.ready && !cotm.linked) {
      ok('skipped: the Circle of the Moon ROM must be taken or linked on this PC first', true);
      return out;
    }
    frame = document.createElement('iframe');
    frame.style.cssText = 'position:fixed;left:-3000px;top:0;width:1500px;height:1000px';
    frame.src = '/enemies';
    document.body.appendChild(frame);
    const until = async (fn, ms = 20000) => { const t0 = Date.now(); while (Date.now() - t0 < ms) { try { if (fn()) return true; } catch (e) { /* not yet */ } await new Promise((r) => setTimeout(r, 100)); } return false; };
    await until(() => frame.contentWindow.ownRomOpen && frame.contentWindow.eval('S.lib && true'));
    const w = frame.contentWindow, $ = (id) => w.document.getElementById(id), PS = w.eval('S');
    w.confirm = () => true;
    const before = new Set(PS.lib.enemies.map((e) => e.id));
    const fresh = () => PS.lib.enemies.filter((e) => !before.has(e.id) && !made.includes(e.id));
    const figs = () => [...$('rom-enemies').querySelectorAll('figure')];
    const fig = (id) => $('rom-enemies').querySelector(`figure[data-id="${id}"]`);
    PS.cur = null;
    $('em-rom').click();
    ok('the button beside New enemy is there: there is something to import', !$('em-rom').classList.contains('hidden'));
    ok('the button beside New enemy opens the window, without an enemy open', await until(() => $('own-rom-dlg').open));
    ok('it opens on a game with enemies to import', $('rom-table').value === 'cotm', $('rom-table').value);
    $('rom-table').value = 'cotm'; $('rom-table').dispatchEvent(new w.Event('change'));
    ok('its enemies are drawn', await until(() => figs().length > 100 && figs().every((f) => f.querySelector('img'))), String(figs().length));
    if (!cotm.ready) {
      const now = ((await post('/api/enemylib/own_rom_games', {})).tables || []).find((t) => t.table === 'cotm') || {};
      ok('a linked copy is taken by itself, without a dialog', now.ready && /^Your copy is here$/.test($('rom-state').textContent), $('rom-state').textContent);
    }
    const ready = figs().filter((f) => f.querySelector('[data-import]'));
    ok('the ready ones come first and say so; the others say Looks only', ready.length > 0 && figs().slice(0, ready.length).every((f) => ready.includes(f)) &&
       ready.every((f) => /^Ready$/.test(f.querySelector('.rom-kind').textContent)) && figs().slice(ready.length).every((f) => /^Looks only$/.test(f.querySelector('.rom-kind').textContent)), `${ready.length} of ${figs().length}`);
    ok('no Use and no sounds without an enemy to put them on', !$('rom-enemies').querySelector('[data-use]') && $('rom-snd').classList.contains('hidden'));
    // stopped
    fig('skeleton_spear').querySelector('[data-import]').click();
    const shown = await until(() => !$('rom-import').classList.contains('hidden') && /Skeleton Spear/.test($('rom-import-text').textContent), 3000);
    const others = [...$('rom-enemies').querySelectorAll('[data-import]')].every((b) => b.disabled);
    ok('while it reads: the name, a bar, and no second import', shown && others, $('rom-import-text').textContent);
    $('rom-import-stop').click();
    ok('Stop ends it', await until(() => $('rom-import').classList.contains('hidden'), 90000), $('status').textContent);
    await w.eval('loadLib()');
    const stopped = /was not imported/.test($('status').textContent);
    ok('a stopped one leaves nothing in the list (one already read before is done at once)', stopped ? fresh().length === 0 : fresh().length === 1, $('status').textContent);
    made.push(...fresh().map((e) => e.id));
    // imported
    if (!$('own-rom-dlg').open) { PS.cur = null; $('em-rom').click(); await until(() => fig('will_o_the_wisp') && !fig('will_o_the_wisp').querySelector('[data-import]').disabled); }
    fig('will_o_the_wisp').querySelector('[data-import]').click();
    ok('Import makes a new enemy and opens it', await until(() => PS.cur && /^Will o' the Wisp/.test(PS.cur.name) && !$('own-rom-dlg').open, 120000), $('status').textContent);
    made.push(...fresh().map((e) => e.id));
    const e = PS.cur || {};
    ok('with pictures, animations and its script', e.own && e.own.frames.length > 0 && e.own.anims.length > 0 && e.ai && /hod\.enemy/.test(e.ai.lua || ''), e.ai && e.ai.level);
    ok('the status says what was not brought along', /Not brought along: .*what it drops/.test($('status').textContent), $('status').textContent);
    // what is typed while another one is imported is not thrown away
    $('em-rom').click();
    await until(() => fig('skeleton_soldier') && !fig('skeleton_soldier').querySelector('[data-import]').disabled);
    const asked = [], typed = PS.cur && PS.cur.name;
    w.confirm = (q) => { asked.push(q); return false; };
    fig('skeleton_soldier').querySelector('[data-import]').click();
    w.eval('setDirty(true)');
    await until(() => $('rom-import').classList.contains('hidden') && fresh().length, 120000);
    ok('unsaved changes made during an import: asked, and kept', asked.length === 1 && /unsaved changes/.test(asked[0]) && PS.dirty && PS.cur.name === typed, JSON.stringify(asked));
    made.push(...fresh().map((e) => e.id));
    w.confirm = () => true;
    w.eval('setDirty(false)');
    // with an enemy open, Use is there too
    $('em-rom').click();
    ok('with one open: Use beside Import', await until(() => fig('medusa_head') && fig('medusa_head').querySelector('[data-use]') && fig('skeleton').querySelector('[data-use]') && fig('skeleton').querySelector('[data-import]')));
    $('rom-close').click();
  } catch (err) { ok('no error', false, String(err && err.stack || err)); }
  finally {
    for (const id of made) { try { await post('/api/enemylib/delete', { id }); } catch (e) { /* gone */ } }
    if (frame) frame.remove();
  }
  return out;
})()
