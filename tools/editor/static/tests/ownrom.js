// "From a ROM…" for enemies made from scratch (enemies_own.js ownRom*, server ops own_rom_* in tools/editor/enemymaker.py,
// hodlib/scratch/ownrom.py): the dialog lists the picker's tables, shows each enemy with its first frame drawn from this
// PC's store, Use replaces the art (ROM frames and animations, asked first), the Art tab names the ROM it needs, a sound
// of the ROM is listened to and added to its Sounds list (CotM: a song number; OoE: a stream by name), renamed keeping
// its source, counted in the bank estimate, packed (its ROM frames drawn), saved, and a level copy keeps it; using an
// enemy of the other ROM drops the first ROM's sounds. Needs both USA ROMs taken on this PC (Choose your copy…, or
// ownrom.take_table); without them the steps say so and pass as skipped. The enemy it makes is deleted at the end.
// Run on an editor page:
//   await (await fetch('/static/tests/ownrom.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
(async () => {
  const out = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail)]);
  const post = (p, b) => api(p, { method: 'POST', body: JSON.stringify(b) });
  const made = [];
  let frame = null;
  try {
    const games = (await post('/api/enemylib/own_rom_games', {})).tables || [];
    const ready = (id) => (games.find((t) => t.table === id) || {}).ready, count = (id) => (games.find((t) => t.table === id) || {}).enemies;
    ok('the picker lists Circle of the Moon and Order of Ecclesia', games.some((t) => t.table === 'cotm' && t.enemies === 132) &&
       games.some((t) => t.table === 'ooe' && t.enemies === 86), games);
    if (!ready('cotm') || !ready('ooe')) {
      ok('skipped: both ROMs must be taken on this PC first (Choose your copy…)', true, games.map((t) => t.table + ':' + t.ready).join(' '));
      return out;
    }
    frame = document.createElement('iframe');
    frame.style.cssText = 'position:fixed;left:-3000px;top:0;width:1500px;height:1000px';
    frame.src = '/enemies';
    document.body.appendChild(frame);
    const w = await new Promise((res, rej) => {
      const t0 = Date.now();
      const tick = () => { try { if (frame.contentWindow.ownRomOpen && frame.contentWindow.eval('S.lib && true')) return res(frame.contentWindow); } catch (e) { /* loading */ }
        if (Date.now() - t0 > 20000) rej(new Error('the Enemy Maker page did not load')); else setTimeout(tick, 100); };
      tick();
    });
    const d = w.document, $ = (id) => d.getElementById(id), PS = w.eval('S'), O = w.eval('OWN');
    const until = async (fn, ms = 20000) => { const t0 = Date.now(); while (Date.now() - t0 < ms) { try { if (fn()) return true; } catch (e) { /* not yet */ } await new Promise((r) => setTimeout(r, 100)); } return false; };
    let asked = '';
    w.confirm = (q) => { asked = q; return true; };
    const fire = (el, ev) => el.dispatchEvent(new w.Event(ev, { bubbles: true }));
    $('em-kind').value = 'own'; fire($('em-kind'), 'change');
    $('em-new').click();
    ok('a new enemy from scratch', await until(() => PS.cur && PS.cur.kind === 'own'), PS.cur && PS.cur.kind);
    made.push(PS.cur.id);
    ok('the Sounds list has no "From the ROM…" yet', $('f-snd-rom').classList.contains('hidden'));
    // the dialog: its tables, Circle of the Moon's enemies drawn
    $('own-rom-open').click();
    ok('From a ROM… opens the dialog with both tables', await until(() => $('own-rom-dlg').open && $('rom-table').options.length >= 2),
       [...$('rom-table').options].map((o) => o.value));
    $('rom-table').value = 'cotm'; fire($('rom-table'), 'change');
    ok('Circle of the Moon: every enemy of the list drawn', await until(() => $('rom-enemies').querySelectorAll('figure img').length === count('cotm')),
       $('rom-enemies').querySelectorAll('figure').length + ' figures, ' + $('rom-state').textContent);
    ok('its state says the copy is here', /here/.test($('rom-state').textContent), $('rom-state').textContent);
    ok('sounds: a song number, Add off until it uses this ROM', !$('rom-snd').classList.contains('hidden') &&
       !$('rom-snd-song-l').classList.contains('hidden') && $('rom-snd-add').disabled, $('rom-snd-note').textContent);
    // Use the Skeleton (asked first)
    $('rom-enemies').querySelector('button[data-use="skeleton"]').click();
    ok('Use asks first', await until(() => /Skeleton/.test(asked) && /replaces its frames and animations/.test(asked)), asked);
    ok('Use: ROM frames and animations', await until(() => PS.cur.own.rom && PS.cur.own.rom.table === 'cotm' &&
       PS.cur.own.frames.length > 0 && PS.cur.own.frames.every((f) => f.rom) && PS.cur.own.anims.length > 0),
       PS.cur.own.rom && { frames: PS.cur.own.frames.length, anims: PS.cur.own.anims.length });
    ok('the Art tab names the ROM it needs', !$('own-gameart').classList.contains('hidden') && /Circle of the Moon/.test($('own-gameart').textContent),
       $('own-gameart').textContent);
    ok('packed: its ROM frames drawn', await until(() => O.pack && O.pack.frames && O.pack.frames.length === PS.cur.own.frames.length),
       O.pack && O.pack.frames && O.pack.frames.length);
    ok('the Sounds list offers "From the ROM…" now', !$('f-snd-rom').classList.contains('hidden'));
    // a CotM sound: listen, add, rename, count
    ok('Add is on now', await until(() => !$('rom-snd-add').disabled), $('rom-snd-note').textContent);
    $('rom-snd-song').value = '355';
    const heard = await post('/api/enemylib/own_rom_listen', { table: 'cotm', pick: 355 });
    ok('listen: song 355 decodes to a WAV', /^data:audio\/wav;base64,/.test(heard.wav) && heard.wav.length > 1000, heard.wav && heard.wav.length);
    $('rom-snd-name').value = 'Roar';
    $('rom-snd-add').click();
    ok('the sound is added as {name, rom}', await until(() => (PS.cur.sounds || []).some((s) => s.name === 'Roar' && s.rom && s.rom.song === 355)), PS.cur.sounds);
    ok('the Sounds list shows it as a ROM sound with its length', await until(() => /ROM №355 · [0-9.]+ s/.test($('f-snd-list').textContent)), $('f-snd-list').textContent);
    const inp = $('f-snd-list').querySelector('li[data-i] input[type="text"]');
    inp.value = 'Growl'; fire(inp, 'change');
    ok('a rename keeps its ROM source', PS.cur.sounds[0].name === 'Growl' && PS.cur.sounds[0].rom && PS.cur.sounds[0].rom.song === 355, PS.cur.sounds);
    w.edit((x) => { x.own.sound_on = { hurt: 'Growl' }; });
    // saved: the library keeps the ROM block, frames and the ROM sound
    $('rom-close').click();
    $('em-save').click();
    ok('saved', await until(() => !PS.dirty), $('status').textContent);
    const lib = (await api('/api/enemylib')).enemies.find((e) => e.id === made[0]);
    ok('saved with its ROM block, ROM frames and ROM sound', lib && lib.own.rom && lib.own.rom.table === 'cotm' && lib.own.frames.every((f) => f.rom) &&
       lib.sounds && lib.sounds[0].rom && lib.sounds[0].rom.song === 355, lib && { rom: !!lib.own.rom, sounds: lib.sounds });
    // the level editor (this page): a level's copy keeps the ROM sound, also through opening the level again
    const lc = ceFromLib(lib);
    ok('a level copy keeps the ROM sound', lc.sounds && lc.sounds[0].rom && lc.sounds[0].rom.song === 355, lc.sounds);
    const lv = { width: 10, height: 10, normal: { players: [], enemies: [], spawners: [], gimmicks: [] }, custom_enemies: [Object.assign({ id: 'zr1' }, lc)] };
    sanitizeProject(lv);
    ok('opening the level keeps it', lv.custom_enemies[0] && JSON.stringify(lv.custom_enemies[0].sounds) === JSON.stringify(lc.sounds), lv.custom_enemies[0] && lv.custom_enemies[0].sounds);
    // the other ROM: an OoE stream by name; then the CotM sound leaves
    await w.ownRomOpen(true);
    $('rom-table').value = 'ooe'; fire($('rom-table'), 'change');
    ok('Order of Ecclesia: every enemy of the list drawn', await until(() => $('rom-enemies').querySelectorAll('figure img').length === count('ooe')),
       $('rom-enemies').querySelectorAll('figure').length);
    ok('its sounds are streams by name', await until(() => !$('rom-snd-strm').classList.contains('hidden') && $('rom-snd-strm').options.length > 100),
       $('rom-snd-strm').options.length);
    $('rom-enemies').querySelector('button[data-use="bat"]').click();
    ok('Use Bat: the table is OoE, the CotM sound left its Sounds list', await until(() => PS.cur.own.rom.table === 'ooe' &&
       !(PS.cur.sounds || []).some((s) => s.name === 'Growl')), { table: PS.cur.own.rom.table, sounds: PS.cur.sounds, status: $('status').textContent });
    ok('the status says which sounds left', /left its Sounds list: Growl/.test($('status').textContent), $('status').textContent);
    await until(() => !$('rom-snd-add').disabled);
    $('rom-snd-strm').value = 'STRM_EN_ZONBIE_V01'; $('rom-snd-name').value = 'Moan';
    $('rom-snd-add').click();
    ok('an OoE stream added: its block takes the sdat', await until(() => (PS.cur.sounds || []).some((s) => s.name === 'Moan' && s.rom.strm === 'STRM_EN_ZONBIE_V01') &&
       PS.cur.own.rom.resources.files.some((f) => f.get.path === 'data/sound_data.sdat')), PS.cur.sounds);
    ok('its length is counted', await until(() => /ROM STRM_EN_ZONBIE_V01 · [0-9.]+ s/.test($('f-snd-list').textContent)), $('f-snd-list').textContent);
    $('rom-close').click();
  } catch (e) {
    ok('no exception', false, e.stack || String(e));
  } finally {
    if (frame) frame.remove();
    for (const id of made) await post('/api/enemylib/delete', { id }).catch(() => {});
  }
  ok('cleaned up', !(await api('/api/enemylib')).enemies.some((e) => made.includes(e.id)));
  return out;
})();
