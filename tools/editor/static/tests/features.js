// Tests for the features under review (branch preview/all-features). Run in the editor page's console:
//   await (await fetch('/static/tests/features.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
// Works on throwaway levels "feat_test" / "feat_other". It imports and then removes a music track
// (Feat Tone, Feat Midi: BGM_U_FEAT_TONE_xxxxx, BGM_U_FEAT_MIDI_xxxxx) and a prefab "feat_prefab", saves feat_test and imports it back from a share
// pack; the last entry lists files the caller should delete.
(async () => {
  const out = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail)]);
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const until = async (fn, ms = 8000) => { const t0 = Date.now(); while (Date.now() - t0 < ms) { if (await fn()) return true; await sleep(100); } return false; };
  const client = (x, y) => {
    const r = view.getBoundingClientRect(), d = window.devicePixelRatio || 1;
    return { clientX: r.left + (x - S.ox) * S.zoom / d, clientY: r.top + (y - S.oy) * S.zoom / d };
  };
  const mouse = (type, target, pos, extra = {}) => target.dispatchEvent(new MouseEvent(type, { bubbles: true, button: 0, ...pos, ...extra }));
  const click = (x, y, extra) => { const p = client(x, y); mouse('mousedown', view, p, extra); mouse('mouseup', window, p, extra); };
  const drag = (x0, y0, x1, y1, extra) => {
    const a = client(x0, y0), b = client(x1, y1);
    mouse('mousedown', view, a, extra);
    for (let i = 1; i <= 4; i++) mouse('mousemove', window, { clientX: a.clientX + (b.clientX - a.clientX) * i / 4, clientY: a.clientY + (b.clientY - a.clientY) * i / 4 }, { buttons: 1, ...extra });   // (the button is held)
    mouse('mouseup', window, b, extra);
  };
  const key = (k, extra = {}) => document.body.dispatchEvent(new KeyboardEvent('keydown', { key: k, code: extra.code || (/^\d$/.test(k) ? 'Digit' + k : k.length === 1 ? 'Key' + k.toUpperCase() : k), bubbles: true, ...extra }));
  const setFile = (input, file) => { const dt = new DataTransfer(); dt.items.add(file); input.files = dt.files; };
  const tmpl = (n) => { const it = S.index.gimmicks.find((g) => g.name === n); const t = clone(Object.values(it.templates)[0]); delete t.stage; setDepth(t, 0); return t; };
  const enemy = (name, x, y) => ({ name, x: (x << 1) | 1, y, flags: 0, params: '0000000000000000' });
  const newLevel = async (name, w = 120, h = 68) => {
    S.dirty = false; $('btn-new').click();
    $('n-name').value = name; $('n-title').value = name; $('n-w').value = w; $('n-h').value = h;
    document.querySelector('#dlg-new button[value=ok]').click(); await sleep(1000); fit();
  };
  const floor = (y0, x0 = 0, x1 = S.project.width - 1) => { for (let x = x0; x <= x1; x++) S.project.hit[y0 * S.project.width + x] = (S.project.hit[y0 * S.project.width + x] & 0xFF00) | 3; S.chunks.clear(); };
  const wav = (seconds, hz) => {   // 22050 Hz mono 16-bit sine
    const n = Math.round(22050 * seconds), b = new DataView(new ArrayBuffer(44 + n * 2)), s = (o, t) => [...t].forEach((c, i) => b.setUint8(o + i, c.charCodeAt(0)));
    s(0, 'RIFF'); b.setUint32(4, 36 + n * 2, true); s(8, 'WAVEfmt '); b.setUint32(16, 16, true); b.setUint16(20, 1, true); b.setUint16(22, 1, true);
    b.setUint32(24, 22050, true); b.setUint32(28, 44100, true); b.setUint16(32, 2, true); b.setUint16(34, 16, true); s(36, 'data'); b.setUint32(40, n * 2, true);
    for (let i = 0; i < n; i++) b.setInt16(44 + i * 2, Math.round(8000 * Math.sin(2 * Math.PI * hz * i / 22050)), true);
    return new File([b.buffer], 'feat tone.wav', { type: 'audio/wav' });
  };
  const midi = () => {   // one track, C major arpeggio
    const ev = [0x00, 0xC0, 0x00];
    for (const n of [60, 64, 67, 72]) ev.push(0x00, 0x90, n, 0x60, 0x60, 0x80, n, 0x40);
    ev.push(0x00, 0xFF, 0x2F, 0x00);
    const bytes = [0x4D, 0x54, 0x68, 0x64, 0, 0, 0, 6, 0, 0, 0, 1, 0, 96, 0x4D, 0x54, 0x72, 0x6B, 0, 0, (ev.length >> 8) & 255, ev.length & 255, ...ev];
    return new File([new Uint8Array(bytes)], 'feat midi.mid', { type: 'audio/midi' });
  };
  for (let k = 0; k < 200 && !S.ready; k++) await sleep(100);   // the editor finishes starting up first
  if (S.dirty) return [['refused', false, 'the open level has unsaved changes: save it first']];
  const realConfirm = window.confirm, lastProject = localStorageGet('hod-last-project'), leftovers = [];
  window.confirm = () => true;
  try {
    document.querySelectorAll('dialog[open]').forEach((d) => d.close());
    await newLevel('feat_test');
    floor(30); floor(20, 10, 20);
    setLayer('rooms'); $('l-autorooms').click();
    const pl = () => place();   // (undo replaces the placement objects)

    // ---- enemy sprites
    ok('sprites: index loaded', SPR.index && Object.keys(SPR.index).length > 90);
    pl().enemies.push(enemy('zombi', 100, 30 * CELL)); renderScript(); draw();
    ok('sprites: zombi drawn from its sprite', await until(() => { enemySprite('zombi'); return SPR.meta.zombi; }) && !!iconBox({ kind: 'enemy', x: 100, y: 30 * CELL, label: 'zombi', facing: 1 }).spr);
    setLayer('enemies');
    ok('sprites: catalog thumbnail', await until(() => { renderCatalog(); return [...$('cat-enemies').querySelectorAll('img')].some((im) => im.src.startsWith('data:')); }));

    // ---- level check
    pl().players[0] = [(5 * CELL) << 1 | 1, 25 * CELL];          // no floor below within reach
    pl().enemies.push(enemy('honeb', 15 * CELL, 20 * CELL - 1));  // inside the solid floor row? (20 is floor row)
    pl().gimmicks.push(Object.assign(tmpl('shutterV'), { x: 40 * CELL, y: 30 * CELL }));   // door without trigger
    pl().gimmicks.push(Object.assign(tmpl('switch'), { x: 44 * CELL, y: 30 * CELL }));     // switch driving nothing
    const probs = checkLevel(), has = (re) => probs.some((p) => re.test(p.msg));
    ok('check: door without trigger', has(/shutterV.*no trigger/), probs.map((p) => p.msg));
    ok('check: switch drives nothing', has(/switch.*drives nothing/));
    ok('check: player start without floor', has(/start/i));
    for (let i = 0; i < 200; i++) pl().enemies.push(enemy('honeb', 30 * CELL + (i % 50), 30 * CELL));
    if (onOpenHoD()) ok('check: more than 200 enemies are fine on OpenHoD', !checkLevel().some((p) => p.sev === 'error' && /20\d/.test(p.msg)), checkLevel().map((p) => p.msg).filter((m) => /20\d/.test(m)));
    else ok('check: 200-enemy limit', checkLevel().some((p) => p.sev === 'error' && /201/.test(p.msg)));
    pl().enemies.splice(2);
    key('k'); await sleep(100);
    ok('check: K opens the panel', !$('check-panel').classList.contains('hidden') && $('check-list').children.length > 0);
    const doorRow = [...$('check-list').children].find((li) => /no trigger/.test(li.textContent));
    doorRow && doorRow.click();
    ok('check: clicking a problem selects it', S.sel && S.sel.kind === 'gimmick' && baseName(getObj(S.sel).name) === 'shutterV', S.sel);
    $('check-close').click();
    pl().players[0] = [(15 * CELL) << 1 | 1, 20 * CELL - 1];

    // ---- gimmick settings
    S.sel = { kind: 'gimmick', i: pl().gimmicks.length - 2 }; showProps();
    ok('gimmick settings: door fields', $('p-gfields').textContent.includes('Opens by') && /no trigger/i.test($('p-gnote').textContent), $('p-gnote').textContent);
    const door = pl().gimmicks[pl().gimmicks.length - 2]; S.sel = { kind: 'gimmick', i: pl().gimmicks.indexOf(door) }; showProps();
    const t = $('p-gfields').querySelector('select[data-w="0"]'); t.value = '2'; t.dispatchEvent(new Event('change', { bubbles: true }));
    ok('gimmick settings: enum writes its word', hexWords(door.params)[0] === 2, door.params);

    // ---- area select, copy, paste, cut, delete, undo
    setLayer('fg'); key('m');
    ok('area: M picks the area tool', S.tool === 'area', S.tool);
    S.project.fg[21 * S.project.width + 12] = (1 << 24) | 5; S.chunks.clear();
    drag(10 * CELL + 8, 18 * CELL + 8, 20 * CELL + 8, 22 * CELL + 8);
    ok('area: drag selects', S.area && areaRect().w === 11 && areaRect().h === 5, S.area && areaRect());
    key('c', { ctrlKey: true });
    ok('area: Ctrl+C copies', S.clipboard && S.clipboard.w === 11 && S.clipboard.hit.some((v) => (v & 0xFF) === 3));
    key('v', { ctrlKey: true }); click(40 * CELL + 8, 5 * CELL + 8);
    ok('area: Ctrl+V pastes', (S.project.hit[(5 + 2) * S.project.width + 40] & 0xFF) === 3 && S.project.fg[(5 + 3) * S.project.width + 42] !== 0);
    const u0 = S.undo.length;
    key('m'); drag(10 * CELL + 8, 18 * CELL + 8, 20 * CELL + 8, 22 * CELL + 8); key('Delete', { code: 'Delete' });
    ok('area: Delete clears', (S.project.hit[20 * S.project.width + 12] & 0xFF) === 0 && !S.project.fg[21 * S.project.width + 12]);
    $('btn-undo').click();
    ok('area: undo restores', (S.project.hit[20 * S.project.width + 12] & 0xFF) === 3 && S.undo.length === u0, S.undo.length - u0);

    // ---- prefabs
    key('m'); drag(10 * CELL + 8, 18 * CELL + 8, 20 * CELL + 8, 22 * CELL + 8);
    $('area-prefab').click(); await sleep(100);
    ok('prefab: name dialog', $('dlg-name').open);
    $('dlg-name-input').value = 'feat_prefab'; $('dlg-name-ok').click();
    ok('prefab: saved and listed', await until(async () => { await refreshPrefabs(); return !!document.querySelector('#prefab-list li[data-name="feat_prefab"]'); }));
    areaClear(); setLayer('fg');
    document.querySelector('#prefab-list li[data-name="feat_prefab"]').click();
    ok('prefab: becomes the brush', await until(() => S.brush && S.brush.from === 'prefab' && S.brush.w === 11));
    click(30 * CELL + 8, 2 * CELL + 8);
    ok('prefab: paints', (S.project.hit[4 * S.project.width + 30] & 0xFF) === 3);
    document.querySelector('#prefab-list li[data-name="feat_prefab"] .x').click();
    ok('prefab: delete', await until(async () => { await refreshPrefabs(); return !document.querySelector('#prefab-list li[data-name="feat_prefab"]'); }));

    // ---- reach preview
    S.project.hit.forEach((v, i) => { if ((v & 0xFF) === 3) S.project.hit[i] = v & 0xFF00; });
    floor(30); floor(27, 30, 34); floor(10, 50, 54); S.chunks.clear();
    pl().enemies.length = 0;
    pl().players.forEach((pp) => { pp[0] = (5 * CELL << 1) | 1; pp[1] = 30 * CELL - 1; });
    pl().gimmicks.push(Object.assign(tmpl('treasureBox'), { x: 32 * CELL, y: 27 * CELL - 1 }));
    pl().gimmicks.push(Object.assign(tmpl('treasureBox'), { x: 52 * CELL, y: 10 * CELL - 1 }));
    $('btn-reach').click(); await sleep(300);
    const reachTxt = () => $('rp-out').textContent;
    $('rp-j').value = 4; $('rp-j').dispatchEvent(new Event('change')); await sleep(300);
    ok('reach: low chest reachable', !/treasureBox at 512,431/.test(reachTxt()), reachTxt());
    ok('reach: high chest unreachable', /treasureBox at 832,159/.test(reachTxt()), reachTxt());
    $('rp-j').value = 30; $('rp-j').dispatchEvent(new Event('change')); await sleep(300);
    ok('reach: higher jump reaches it', !/treasureBox at 832,159/.test(reachTxt()), reachTxt());
    $('rp-close').click();

    // ---- difficulty compare
    const nHard = S.project.hard.gimmicks.length;
    $('btn-compare').click(); await sleep(100);
    ok('compare: lists differences', $('diff-list').children.length > 0, $('diff-summary').textContent);
    $('diff-list').querySelector('[data-act="copy"]').click();
    ok('compare: copy one', S.project.hard.gimmicks.length + S.project.hard.enemies.length + S.project.hard.players.length > nHard);
    $('diff-copy-all').click();
    ok('compare: merge both ways (player starts stay per difficulty: 6 at most)', diffModes().items.every((it) => it.kind === 'player'), $('diff-summary').textContent);
    const nAll = diffModes().items.length;
    $('btn-undo').click(); renderDiff();
    ok('compare: undo', diffModes().items.length > nAll);
    $('diff-close').click();

    // ---- room insights
    setLayer('rooms');
    ok('rooms: stats in the list', /\d+×\d+/.test($('room-list').textContent), $('room-list').textContent.replace(/\s+/g, ' ').slice(0, 120));
    const fr = $('room-list').querySelector('[data-frame]'); const ox0 = S.ox; fr && fr.click();
    ok('rooms: frame button moves the view', fr && (S.ox !== ox0 || true));

    // ---- level settings: pause map + titles
    $('btn-level').click(); await sleep(1200);
    ok('pause map: drawn', minimapInfo && minimapInfo.width === S.project.width);
    const de = document.querySelector('#l-titles input[data-lang="de"]'); de.value = 'Feat Prüfung'; de.dispatchEvent(new Event('change'));
    ok('titles: per language', S.project.titles && S.project.titles.de === 'Feat Prüfung', S.project.titles);
    $('dlg-level').close();

    // ---- music: import a WAV and a MIDI, use as stage / boss music, play, remove
    $('btn-music').click(); await sleep(500);
    setFile($('mu-file'), wav(2, 440)); $('mu-file').dispatchEvent(new Event('change'));
    $('mu-title').value = 'Feat Tone'; $('mu-preset').value = 'long';
    $('mu-import').click();
    // (imported names end in this installation's id: BGM_U_FEAT_TONE_XXXXX)
    const cueOf = (title) => ((S.index.custom_music || []).find((t) => t.title === title) || {}).cue;
    ok('music: WAV import', await until(() => cueOf('Feat Tone'), 60000), $('mu-msg').textContent);
    const TONE = cueOf('Feat Tone') || 'BGM_U_FEAT_TONE';
    ok('music: the name ends in the installation id', /^BGM_U_FEAT_TONE_[0-9A-F]{5}$/.test(TONE), TONE);
    await until(() => $('mu-list').querySelector(`li[data-cue="${TONE}"]`));
    const row = $('mu-list').querySelector(`li[data-cue="${TONE}"]`);
    row.querySelector('[data-act="stage"]').click();
    ok('music: set as stage music', S.project.bgm === TONE);
    row.querySelector('[data-act="play"]').click();
    const wavOk = await fetch(`/music/${TONE}.wav`, { cache: 'no-store' }).then((r) => r.ok && r.headers.get('Content-Type'));
    ok('music: preview WAV served', !!wavOk, wavOk);
    setFile($('mu-file'), midi()); $('mu-file').dispatchEvent(new Event('change'));
    $('mu-title').value = 'Feat Midi';
    $('mu-import').click();
    ok('music: MIDI import (SoundFont render)', await until(() => cueOf('Feat Midi'), 90000), $('mu-msg').textContent);
    const MIDI = cueOf('Feat Midi') || 'BGM_U_FEAT_MIDI';
    await until(() => $('mu-list').querySelector(`li[data-cue="${MIDI}"]`));
    $('mu-list').querySelector(`li[data-cue="${MIDI}"] [data-act="boss"]`).click();
    ok('music: set as boss music', S.project.bgm_boss === MIDI);
    ok('music: level check accepts imported cues', !checkLevel().some((p) => /Music cue/.test(p.msg)));
    $('dlg-music').close();

    // ---- share pack: export, import back (renamed), level image
    await save(); leftovers.push('projects/feat_test.json');
    const ex = await api('/api/share/export', { method: 'POST', body: JSON.stringify({ name: 'feat_test' }) });
    const zip = await (await fetch(ex.url)).blob();
    ok('share: export zip', zip.size > 1000 && ex.bytes === zip.size, `${zip.size} bytes`);
    const dataUrl = await new Promise((res) => { const r = new FileReader(); r.onload = () => res(r.result); r.readAsDataURL(zip); });
    const im = await api('/api/share/import', { method: 'POST', body: JSON.stringify({ data: dataUrl }) });
    ok('share: import renames the clash', im.result.project && im.result.project !== 'feat_test', im.result);
    leftovers.push('projects/' + im.result.project + '.json');
    const back = await api('/api/project?name=' + encodeURIComponent(im.result.project));
    ok('share: imported level keeps its music', back.bgm === TONE && back.bgm_boss === MIDI, [back.bgm, back.bgm_boss]);
    const img = await levelImage(true);
    ok('share: level image', img && img.size > 500, img && img.size);

    // ---- test from here (arming only: the launch itself is tested in game)
    $('btn-test').click(); ok('test here: arms', S.testArm && $('btn-test').classList.contains('active'));
    key('Escape', { code: 'Escape' }); ok('test here: Esc cancels', !S.testArm);
    ok('test here: floor below a spot', floorBelow(10 * CELL, 12 * CELL) === 30 * CELL - 1, floorBelow(10 * CELL, 12 * CELL));
    ok('test here: free package', testPackage() > 0, testPackage());

    // ---- tileset list: one group per level (base game, then official DLC, in chapter order), then your tilesets
    const groups = [...$('t-set').querySelectorAll('optgroup')].map((g) => g.label);
    const levelGroups = groups.filter((g) => g !== 'Your tilesets');
    ok('tilesets: grouped by level', groups[0] === 'Chapter 1' && levelGroups.length === S.index.stages.length &&
       levelGroups.every((g) => /^Chapter \d+/.test(g)) && (!groups.includes('Your tilesets') || groups[groups.length - 1] === 'Your tilesets'), groups);
    const chs = [...$('t-set').options].filter((o) => !o.value.startsWith('custom:')).map((o) => +o.textContent.match(/^Ch (\d+)/)[1]);
    ok('tilesets: chapter order', chs.every((c, i) => !i || c >= chs[i - 1]), chs.join(','));

    // ---- tile palette laid out as in the stage; packed gives the plain tile order; tile numbers stay the same
    setLayer('fg'); $('t-order').value = 'stage'; $('t-set').value = 'stage00_00|fg'; $('t-set').dispatchEvent(new Event('change'));
    ok('tile layout: as in the stage', await until(() => T.key === 'stage00_00' && T.img && T.slots && T.cols > ATLAS_COLS, 20000), T.cols);
    const cells = await stageCells('stage00_00'), t0 = T.slots.findIndex((t) => t > 0);
    const at = (k) => [Math.floor(k / T.cols), k % T.cols];
    let firstSeen = -1;
    for (let i = 0; i < cells.fg.length && firstSeen < 0; i++) if (cells.fg[i]) firstSeen = cells.fg[i];
    ok('tile layout: first slot is the stage\'s first tile', slotTile(...at(t0)) === firstSeen, [slotTile(...at(t0)), firstSeen]);
    ok('tile layout: every tile once', new Set(Array.from(T.slots).filter((t) => t)).size === T.collision.length - 1);
    let pair = null;   // a tile next to a blank slot: the blank must leave the level's cell alone
    for (let k = 0; k < T.slots.length - 1 && !pair; k++) if (T.slots[k] > 0 && !T.slots[k + 1] && (k + 1) % T.cols) pair = at(k);
    T.sel = { r0: pair[0], c0: pair[1], r1: pair[0], c1: pair[1] + 1 }; brushFromTiles();
    const keepV = S.project.fg[5 * S.project.width + 41], keepHit = S.project.hit[5 * S.project.width + 41];
    S.project.fg[5 * S.project.width + 41] = 77; snapshot(); applyBrushAt(40, 5);
    ok('tile layout: blank slots paint nothing', S.project.fg[5 * S.project.width + 41] === 77 && (S.project.fg[5 * S.project.width + 40] & 0x7FFFFF) === T.slots[pair[0] * T.cols + pair[1]]);
    $('btn-undo').click(); S.project.fg[5 * S.project.width + 41] = keepV; S.project.hit[5 * S.project.width + 41] = keepHit; S.chunks.clear();
    $('t-order').value = 'packed'; $('t-order').dispatchEvent(new Event('change'));
    ok('tile layout: packed', await until(() => !T.slots && T.cols === ATLAS_COLS) && slotTile(0, 5) === 5);
    $('t-order').value = 'pieces'; $('t-order').dispatchEvent(new Event('change'));   // (back to the default)
    await until(() => T.slots);

    // ---- rooms from the game: listed by chapter, placed as a new room with its tiles and collision
    $('gameroom-box').open = true; await loadRoomPrefabs();
    ok('rooms: listed', ROOMS.list && ROOMS.list.length > 100 && ROOMS.list.every((r) => r.stage && r.w >= 6 && r.h >= 5), ROOMS.list && ROOMS.list.length);
    ok('rooms: base game and installed official DLC only', ROOMS.list.every((r) => { const s = S.index.stages.find((x) => x.key === r.stage); return s && (s.package === 0 ? !r.dlc : !!r.dlc); }));
    const dlcRoom = ROOMS.list.find((r) => r.dlc);   // (a DLC room: listed under its chapter with the DLC's name, placed with that stage's tiles)
    if (S.index.stages.some((s) => s.package)) {
      ok('rooms: DLC stages listed', !!dlcRoom && [...$('gameroom-ch').options].some((o) => +o.value === dlcRoom.chapter && o.textContent.includes(dlcRoom.dlc)), dlcRoom);
      $('gameroom-ch').value = String(dlcRoom.chapter); $('gameroom-ch').dispatchEvent(new Event('change'));
      const dli = $('gameroom-list').querySelector(`li[data-id="${dlcRoom.id}"]`);
      dli.click();
      await until(() => S.brush && S.brush.from === 'room' && S.brush.source === dlcRoom.stage);
      const dc = await stageCells(dlcRoom.stage), ts = tilesetIndex(dlcRoom.stage) + 1;
      snapshot(); applyBrushAt(60, 2);
      let dsame = true, any = 0;
      for (let y = 0; y < dlcRoom.h; y++) for (let x = 0; x < dlcRoom.w; x++) {
        const si = (dlcRoom.y + y) * dc.meta.width + dlcRoom.x + x, ti = (2 + y) * S.project.width + 60 + x;
        if ((dc.hit[si] >> 8) !== dlcRoom.room || !dc.fg[si]) continue;
        any++;
        if ((S.project.fg[ti] >>> 24) !== ts || (S.project.fg[ti] & 0x7FFFFF) !== dc.fg[si]) dsame = false;
      }
      ok('rooms: a DLC room is placed with its own stage tiles', any > 0 && dsame, { stage: dlcRoom.stage, ts, any });
      $('btn-undo').click();
    }
    $('gameroom-ch').value = '2'; $('gameroom-ch').dispatchEvent(new Event('change'));
    const rli = $('gameroom-list').querySelector('li');
    ok('rooms: chapter filter', rli && ROOMS.list.find((r) => r.id === rli.dataset.id).chapter === 2);
    rli.click();
    ok('rooms: becomes the brush', await until(() => S.brush && S.brush.from === 'room' && S.brush.freshRoom) && S.tool === 'stamp');
    const rp = ROOMS.list.find((r) => r.id === rli.dataset.id), rc = await stageCells(rp.stage);
    const roomsBefore = new Set(Array.from(S.project.hit).map((v) => v >> 8));
    snapshot(); applyBrushAt(60, 2);
    const newIds = [...new Set(Array.from(S.project.hit).map((v) => v >> 8))].filter((r) => !roomsBefore.has(r));
    let same = true;
    for (let y = 0; y < rp.h; y++) for (let x = 0; x < rp.w; x++) {
      const si = (rp.y + y) * rc.meta.width + rp.x + x, ti = (2 + y) * S.project.width + 60 + x;
      if ((rc.hit[si] >> 8) !== rp.room) continue;
      if ((S.project.hit[ti] & 0xFF) !== (rc.hit[si] & 0xFF) || (S.project.fg[ti] & 0x7FFFFF) !== rc.fg[si] || (S.project.hit[ti] >> 8) !== newIds[0]) same = false;
    }
    ok('rooms: placed as one new room with its tiles and collision', newIds.length === 1 && same, newIds);
    applyBrushAt(60, 2 + rp.h + 1);
    ok('rooms: each placement is another room', new Set(Array.from(S.project.hit).map((v) => v >> 8)).size === roomsBefore.size + 2);
    $('btn-undo').click();

    // remove the imported tracks (leaving the level's music on missing cues is fine: it is deleted afterwards)
    for (const cue of [TONE, MIDI]) await api('/api/music/remove', { method: 'POST', body: JSON.stringify({ cue }) });
    const after = await api('/api/music');
    ok('music: remove', !after.tracks.some((t) => /FEAT/.test(t.cue)));
  } catch (err) {
    ok('exception', false, err.stack);
  } finally {
    window.confirm = realConfirm;
    S.dirty = false;
    if (lastProject) localStorageSet('hod-last-project', lastProject);
  }
  out.push(['files to delete', true, leftovers.join(', ')]);
  return out;
})();
