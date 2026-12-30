// Tiles and backgrounds from the player's own ROMs (editor.js importRom / romGames / romPreview, server /api/romtiles*,
// /api/tileset/import_rom, hodlib/romtiles.py): the Import dialog's "Your own GBA / DS ROM" lists the games and their
// rooms, previews a layer, imports it as a tileset that keeps the recipe (never shared as a picture) and makes it the
// brush; the brush paints the ROM's tiles; "as the parallax background" sets the level's far_rom; a level using them is
// format 11. Needs a ROM the tools know (Pick ROM, or POST /api/romtiles/source): without one, only the dialog's
// game list is checked. The test level is never saved. Run on an editor page:
//   await (await fetch('/static/tests/romtiles.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
(async () => {
  const out = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail)]);
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const until = async (f, ms = 15000) => { for (let t = 0; t < ms && !f(); t += 50) await sleep(50); return f(); };
  const NAME = 'zz_romtiles_test';
  const confirmWas = window.confirm;
  window.confirm = () => true;
  try {
    {   // (always the suites' test level, never the player's own)
      const LEVEL = await (await fetch('/static/tests/testlevel.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t));
      S.dirty = false; S.edits = 0;
      $('sel-project').value = LEVEL; await openNamed(LEVEL);
      await until(() => S.project && S.project.name === LEVEL, 20000);
      if (!S.project || S.project.name !== LEVEL) throw new Error('the test level did not open');
    }
    $('dlg-import').showModal();
    $('t-src').value = 'rom'; $('t-src').dispatchEvent(new Event('change'));
    ok('choosing "Your own GBA / DS ROM" shows the ROM fields and hides the picture ones',
       !$('rt-game').closest('.t-src-rom').classList.contains('hidden') && $('t-file').classList.contains('hidden'));
    await until(() => $('rt-game').options.length > 0);
    const codes = [...$('rt-game').options].map((o) => o.value);
    ok('the games: Dawn of Sorrow, Aria of Sorrow, Order of Ecclesia and Circle of the Moon', ['ACVE', 'A2CE', 'YR9E', 'AAME'].every((c) => codes.includes(c)), codes);
    const have = RT.games.filter((g) => g.have);
    if (!have.length) {
      ok('(no ROM known to the tools: the rest is skipped)', true);
      return out;
    }
    for (const g of have) {
      $('rt-game').value = g.game;
      await romRooms();
      ok(`${g.short}: its rooms are listed`, RT.rooms.length > 250 && $('rt-room').options.length === RT.rooms.length, RT.rooms.length);
      // a room with a wide layer
      const i = RT.rooms.findIndex((m) => m.layers.some((l) => l.w >= 512));
      $('rt-room').value = String(i); romLayers();
      const lay = RT.rooms[i].layers.find((l) => l.w >= 512);
      $('rt-layer').value = String(lay.layer); $('rt-part').value = 'layer'; $('rt-scale').value = '1';
      await romPreview();
      await until(() => $('rt-preview').complete && $('rt-preview').naturalWidth > 0);
      ok(`${g.short}: the layer's preview is drawn`, $('rt-preview').naturalWidth > 0 && /px/.test($('rt-info').textContent), $('rt-info').textContent);
      if (g !== have[0]) continue;
      $('t-name').value = NAME; $('t-name').dataset.auto = '0';
      const r = romRecipe();
      const done = await importRom();
      ok(`${g.short}: Import makes a tileset`, done === true);
      const meta = await api('/api/tileset?name=' + NAME);
      ok('… whose tileset.json keeps the recipe with a sha256', meta.rom && meta.rom.game === g.game && meta.rom.sector === r.sector &&
         meta.rom.room === r.room && meta.rom.layer === r.layer && /^[0-9a-f]{64}$/.test(meta.rom.sha256), meta.rom);
      const row = (S.customTilesets || []).find((c) => c.name === NAME);
      ok('… listed as made from the ROM', row && row.rom && !row.missing, row);
      ok('… and the layer as laid out is the brush', S.brush && S.brush.w === lay.w / 16 && S.brush.h === lay.h / 16 && S.brush.source === 'custom:' + NAME,
         S.brush && [S.brush.w, S.brush.h]);
      const ts = S.project.tilesets.indexOf('custom:' + NAME) + 1;
      snapshot(); applyBrushAt(0, 0); draw();
      const fg = S.project.fg, cells = [];
      for (let k = 0; k < fg.length; k++) if ((fg[k] >>> 24) === ts) cells.push(k);
      ok('stamping it paints the ROM tiles into the level', cells.length > 20, cells.length);
      ok('the level is format 11 now', levelFormatOf(S.project) === 11);
      $('rt-part').value = 'far';
      ok('"as the parallax background" sets far_rom', await importRom() && S.project.far_rom && S.project.far_rom.game === g.game &&
         /^[0-9a-f]{64}$/.test(S.project.far_rom.sha256), S.project.far_rom);
      await until(() => S.far && S.far.src && S.far.src.includes('/api/romtiles/picture'));
      ok('… and the editor shows it', S.far && S.far.naturalWidth === lay.w, S.far && S.far.naturalWidth);
      const saved = serializeProject();
      ok('saved, the level keeps far_rom and the ROM tileset key', saved.far_rom && saved.tilesets.includes('custom:' + NAME));
      $('l-far-rom-clear').click();
      ok('Clear in Level settings drops it', !S.project.far_rom && $('l-far-rom').textContent === '(none)');
    }
    // what the server says about a tileset that is gone or another one (tilesets.rom_troubles): shown, and in the check
    const said = 'The tileset zz is not on this PC. The level itself is kept as it is';
    await openProject(Object.assign(serializeProject(), { _rom_notes: [said] }));
    ok('a tileset that is not there is said on opening', $('status').textContent.includes(said) && S.compatNotes.some((n) => n.msg === said && n.sev === 'warn'), $('status').textContent);
    ok('… and is not kept in the level', !('_rom_notes' in S.project));
    // a level that uses a tileset which is gone, from before levels noted their pictures: an import never takes its name
    {
      S.project.tilesets.push('custom:' + NAME + '_lost'); delete S.project.rom_tilesets;
      $('rt-part').value = 'tiles'; $('t-name').value = NAME + '_lost';
      const keys = S.project.tilesets.length;
      ok('an import does not take the name of a tileset the level lost', await importRom() && S.project.tilesets.slice(keys).join() === 'custom:' + NAME + '_lost_2',
         S.project.tilesets.slice(keys));
    }
    // a damaged recipe is refused by the server
    const bad = await fetch('/api/romtiles/recipe', { method: 'POST', headers: { 'Content-Type': 'application/json' },
                                                      body: JSON.stringify({ recipe: { game: 'ACVE', sector: 99, room: 0, layer: 0 } }) });
    ok('a recipe out of range is refused (400)', bad.status === 400);
  } catch (e) {
    ok('no exception', false, e.stack || String(e));
  } finally {
    window.confirm = confirmWas;
    try { $('dlg-import').close(); } catch (e) { /* closed */ }
    S.dirty = false; S.edits = 0;
    out.push(['created files (delete after the test)', true, `tilesets/${NAME},tilesets/${NAME}_lost_2`]);
  }
  return out;
})();
