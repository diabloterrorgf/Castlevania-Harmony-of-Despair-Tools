// The Music tab (/music): a new pack, its title saved, a library track added, reordered and taken out, deleted.
// Run on a freshly loaded /music page:
//   await (await fetch('/static/tests/musictab.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
// Makes a throwaway pack "musictab_test" and deletes it again. Needs at least one track in the music library for the
// library steps (they are skipped otherwise).
(async () => {
  const out = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail)]);
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  // the page saves by itself a moment after an edit: wait for that save's answer, however long it takes
  const saved = async () => { for (let k = 0; k < 600 && (M.saveTimer || M.inflight || M.dirtyId); k++) await sleep(50); };
  const realConfirm = window.confirm;
  window.confirm = () => true;
  let made = null;
  const mine = [];   // (library tracks made here: removed again)
  try {
    for (let k = 0; k < 100 && !M.state; k++) await sleep(50);
    ok('page loaded', !!M.state, Object.keys(M.state || {}));
    ok('encoder state shown', $('mu-enc').textContent.length > 10);
    $('mp-new').click();
    for (let k = 0; k < 100 && !(M.cur && M.cur.title === 'My music pack' && !M.state.drafts.some((d) => d.id === made)); k++) await sleep(50);
    made = M.cur && M.cur.id;
    ok('new pack made and opened', !!made && !$('mp-form').classList.contains('hidden'));
    $('mp-title').value = 'musictab_test';
    $('mp-title').dispatchEvent(new Event('input'));
    await saved();
    let st = await (await fetch('/api/musicpacks')).json();
    ok('title saved', st.drafts.some((d) => d.id === made && d.title === 'musictab_test'));
    ok('export needs a track', $('mp-export').disabled);
    const lib = st.library.filter((t) => t.cue);
    if (lib.length) {
      $('mp-lib').value = lib[0].cue;
      $('mp-lib-add').click();
      for (let k = 0; k < 100 && !(M.cur && M.cur.tracks.length && $('mp-tracks').querySelector('tr[data-i]')); k++) await sleep(50);   // (the row is drawn after the add's reload)
      ok('library track added', M.cur.tracks.length === 1 && M.cur.tracks[0].cue === lib[0].cue);
      ok('listed in the table', $('mp-tracks').querySelectorAll('tr[data-i]').length === 1);
      ok('library option now disabled', $('mp-lib').querySelector(`option[value="${lib[0].cue}"]`).disabled);
      const inp = $('mp-tracks').querySelector('input[data-k=title]');
      inp.value = 'Renamed in test';
      inp.dispatchEvent(new Event('input', { bubbles: true }));
      await saved();
      st = await (await fetch('/api/musicpacks')).json();
      const d = st.drafts.find((x) => x.id === made);
      ok('track title saved', d && d.tracks[0].title === 'Renamed in test', d && d.tracks);
      ok('export allowed with a track', !$('mp-export').disabled);
      $('mp-tracks').querySelector('button[data-act=rm]').click();
      await saved();
      st = await (await fetch('/api/musicpacks')).json();
      ok('track taken out', st.drafts.find((x) => x.id === made).tracks.length === 0);
    } else {
      ok('library steps skipped (the music library is empty)', true);
    }
    // importing: the title follows the picked file until it is typed; a replaced or removed library track
    const wav = (name, secs, step) => {
      const n = Math.round(22050 * secs), v = new DataView(new ArrayBuffer(44 + 2 * n));
      [...'RIFF'].forEach((c, i) => v.setUint8(i, c.charCodeAt(0))); v.setUint32(4, 36 + 2 * n, true);
      [...'WAVEfmt '].forEach((c, i) => v.setUint8(8 + i, c.charCodeAt(0))); v.setUint32(16, 16, true);
      v.setUint16(20, 1, true); v.setUint16(22, 1, true); v.setUint32(24, 22050, true); v.setUint32(28, 44100, true);
      v.setUint16(32, 2, true); v.setUint16(34, 16, true); [...'data'].forEach((c, i) => v.setUint8(36 + i, c.charCodeAt(0)));
      v.setUint32(40, 2 * n, true);
      for (let i = 0; i < n; i++) v.setInt16(44 + 2 * i, 9000 * Math.sin(i / step), true);
      return new File([v.buffer], name, { type: 'audio/wav' });
    };
    const pick = (f) => { const dt = new DataTransfer(); dt.items.add(f); $('mu-file').files = dt.files; $('mu-file').dispatchEvent(new Event('change')); };
    const importNow = async () => {
      for (let k = 0; k < 100 && M.loopEd.loading; k++) await sleep(50);
      $('mu-msg').textContent = '';
      $('mu-import').click();
      for (let k = 0; k < 300 && !/^(Imported|Encoded|Import failed)/.test($('mu-msg').textContent); k++) await sleep(50);
      return $('mu-msg').textContent;
    };
    $('mu-title').value = '';
    pick(wav('wrong_song.wav', 1, 9)); pick(wav('right_song.wav', 1, 9));
    ok('another file picked: its own title', $('mu-title').value === 'right song', $('mu-title').value);
    $('mu-title').value = 'zz musictab import';
    pick(wav('third.wav', 3, 9));
    ok('a typed title stays', $('mu-title').value === 'zz musictab import', $('mu-title').value);
    $('mu-xma').checked = false; renderEncoder();
    const msg1 = await importNow(), row = () => M.cur.tracks.find((t) => mine.includes(t.cue));
    if (M.cur.tracks.length) mine.push(M.cur.tracks[M.cur.tracks.length - 1].cue);
    ok('imported into the pack', mine.length === 1 && Math.round(row().seconds) === 3, msg1);
    // a Japanese title of its own: saved, shown again, kept when the other title changes; other languages keep theirs too
    const typed = async (k, text) => {
      const el = $('mp-tracks').querySelector(`tr[data-i="${M.cur.tracks.indexOf(row())}"] input[data-k=${k}]`);
      el.value = text;
      el.dispatchEvent(new Event('input', { bubbles: true }));
      await saved();
      return (await (await fetch('/api/musicpacks')).json()).drafts.find((x) => x.id === made).tracks.find((t) => mine.includes(t.cue));
    };
    let tk = await typed('ja', '月下の夜想曲');
    ok('the Japanese title saved', tk.titles.ja === '月下の夜想曲' && tk.title === row().title, tk);
    row().titles = { ...row().titles, de: 'Nachtmusik', fr: row().title, en: 'Old name' };
    tk = await typed('title', 'Renamed again');
    ok('a new title keeps the languages\' own ones', tk.title === 'Renamed again' && JSON.stringify(Object.entries(tk.titles).sort()) === JSON.stringify([['de', 'Nachtmusik'], ['ja', '月下の夜想曲']]), tk);
    const rowEl = () => $('mp-tracks').querySelector(`tr[data-i="${M.cur.tracks.indexOf(row())}"]`);
    ok('a title without a field is shown', /DE: Nachtmusik/.test(rowEl().querySelector('.own').textContent), rowEl().textContent);
    for (const step of ['Nachtmusi', 'Nachtmusik', '月下の夜想曲', '月下の夜想曲 2']) {   // (key by key, past the other languages' titles)
      const el = rowEl().querySelector('input[data-k=title]');
      el.value = step; el.dispatchEvent(new Event('input', { bubbles: true }));
    }
    ok('a title typed past another language\'s keeps that one', row().titles.de === 'Nachtmusik' && row().titles.ja === '月下の夜想曲', row());
    rowEl().querySelector('button[data-act=untitle]').click(); await saved();
    ok('and can be taken out', !('de' in row().titles) && !/DE:/.test(rowEl().textContent), row());
    renderEdit();
    ok('and the field shows it again', $('mp-tracks').querySelector(`tr[data-i="${M.cur.tracks.indexOf(row())}"] input[data-k=ja]`).value === '月下の夜想曲');
    tk = await typed('ja', ' ');
    ok('an empty Japanese title goes', !('ja' in tk.titles), tk);
    await typed('title', 'zz musictab import');
    const edit = { loop: true, loop_start_s: 1, loop_end_s: 2.5, gain_db: 3 };
    row().edit = { ...edit }; markDirty(); await save();
    $('mu-title').value = 'zz musictab import'; pick(wav('third.wav', 3, 9));
    const msg2 = await importNow();
    ok('the same audio again: the edit stays, and it is said', !!row().edit && /same audio/.test(msg2), msg2);
    $('mu-title').value = 'zz musictab import'; pick(wav('other.wav', 2, 30));
    const msg3 = await importNow();
    ok('other audio: a fresh row, no edit, and it is said', Math.round(row().seconds) === 2 && !row().edit && /are gone/.test(msg3), { msg3, row: row() });
    // replaced elsewhere (the Level Editor's import) while this page has the older sound
    const elsewhere = async (secs, step) => {
      const r = await fetch('/api/music/import', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(
        { filename: 'x.wav', title: 'zz musictab import', data: await fileData(wav('x.wav', secs, step)), overwrite: true }) });
      return (await r.json()).track;
    };
    const onDisk = async () => (await (await fetch('/api/musicpacks')).json()).drafts.find((x) => x.id === made).tracks.find((t) => mine.includes(t.cue));
    const setGain = async (db) => {
      await openTrack(mine[0]);
      for (let k = 0; k < 150 && !M.tpReady; k++) await sleep(50);
      M.tpq('.mp-tp-gain-n').value = String(db); M.tpq('.mp-tp-gain-n').dispatchEvent(new Event('change'));
    };
    await elsewhere(4, 17);
    await setGain(4);
    M.tpq('.mp-tp-save').click(); await save();
    ok('an edit set on the new sound is kept', (row().edit || {}).gain_db === 4 && ((await onDisk()).edit || {}).gain_db === 4, { row: row(), disk: await onDisk() });
    openTrack(null);
    await elsewhere(5, 23);
    $('mp-title').value = 'musictab_test 1'; $('mp-title').dispatchEvent(new Event('input'));
    await save();
    ok('a save tells the page the old edit is gone', !row().edit && Math.round(row().seconds) === 5 && /was imported again/.test($('mp-warn').textContent) &&
      /as imported/.test($('mp-tracks').querySelector(`tr[data-i="${M.cur.tracks.indexOf(row())}"] td.lv`).textContent), { row: row(), warn: $('mp-warn').textContent });
    await setGain(2);
    M.tpq('.mp-tp-save').click(); await save();
    ok('and the next edit is kept, the warning gone', ((await onDisk()).edit || {}).gain_db === 2 && !/was imported again/.test($('mp-warn').textContent), await onDisk());
    // the open panel shows the older sound: what it saves is not taken for the new one
    await elsewhere(6, 31);
    M.tpq('.mp-tp-gain-n').value = '5'; M.tpq('.mp-tp-gain-n').dispatchEvent(new Event('change'));
    M.tpq('.mp-tp-save').click(); await save();
    ok('an edit from a panel with the older sound is dropped, the panel closed', !row().edit && !(await onDisk()).edit && !M.openCue && /was imported again/.test($('mp-warn').textContent), { row: row(), open: M.openCue });
    await fetch('/api/music/remove', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ cue: mine[0] }) });
    await load();
    ok('removed from the library: marked missing', !!$('mp-tracks').querySelector('.mp-missing') && /no longer in your music library/.test($('mp-warn').textContent));
    $('mp-title').value = 'musictab_test 2'; $('mp-title').dispatchEvent(new Event('input'));
    ok('and the pack can still be saved', (await save()) === true && M.lastError == null, M.lastError);
    $('mp-export').click();
    for (let k = 0; k < 100 && !/failed/.test($('mp-export-msg').textContent); k++) await sleep(50);
    ok('its export says what is missing', /no longer in your music library/.test($('mp-export-msg').textContent), $('mp-export-msg').textContent);
    M.cur.tracks = M.cur.tracks.filter((t) => !mine.includes(t.cue)); markDirty(); await save();
    // a save that fails (a forged track) must not freeze the page: delete and New still show
    M.cur.tracks.push({ cue: 'BGM_FAKE_99', title: 'fake', source: 'carried' });
    markDirty();
    const okSave = await save();
    ok('a failing save reports failure', okSave === false && !!M.dirtyId);
    M.cur.tracks = M.cur.tracks.filter((t) => t.cue !== 'BGM_FAKE_99');
    $('mp-delete').click();
    for (let k = 0; k < 100 && M.cur; k++) await sleep(50);
    st = await (await fetch('/api/musicpacks')).json();
    ok('pack deleted', !st.drafts.some((d) => d.id === made));
    ok('the list no longer shows it', !$('mp-drafts').querySelector(`li[data-id="${made}"]`));
    const before = M.state.drafts.length;
    $('mp-new').click();
    for (let k = 0; k < 100 && M.state.drafts.length === before; k++) await sleep(50);
    const extra = M.cur && M.cur.id;
    ok('New still shows its pack after a failed save', !!extra && M.state.drafts.some((d) => d.id === extra));
    if (extra) { await api('/api/musicpacks/delete', { id: extra }); M.cur = null; await load(); }
    made = null;
    // the import box's preview: loop points, the import gain, the master volume, the Chapter 1 reference
    const pcmLib = (M.state.library || []).find((t) => t.codec !== 'XMA');
    if (pcmLib) {
      const blob = await (await fetch(`/music/${encodeURIComponent(pcmLib.cue)}.wav`)).blob();
      const dt = new DataTransfer(); dt.items.add(new File([blob], 'preview test.wav', { type: 'audio/wav' }));
      $('mu-file').files = dt.files; $('mu-file').dispatchEvent(new Event('change'));
      for (let k = 0; k < 100 && !M.loopEd.stats(); k++) await sleep(50);
      ok('a picked file shows its waveform and loudness', !!M.loopEd.stats() && !$('mu-loopedit').classList.contains('hidden'));
      ok('the whole track loops by default (nothing sent)', M.loopEd.loop().loop_start === null && M.loopEd.loop().loop_end === null);
      const ls = $('mu-loopedit').querySelector('.le-ls'), le2 = $('mu-loopedit').querySelector('.le-le');
      ls.value = '1'; ls.dispatchEvent(new Event('change')); le2.value = '3'; le2.dispatchEvent(new Event('change'));
      ok('typed loop points are what the import sends', M.loopEd.loop().loop_start === 1 && M.loopEd.loop().loop_end === 3, M.loopEd.loop());
      $('mu-loopedit').querySelector('.le-whole').click();
      ls.value = '1'; ls.dispatchEvent(new Event('change'));
      ok('only the start moved: the end goes as "the end of the track"', M.loopEd.loop().loop_start === 1 && M.loopEd.loop().loop_end === null, M.loopEd.loop());
      // ■ keeps the place it stopped at ("here" uses it); a reload of the same music (another SoundFont) keeps the loop
      M.loopEd.play(0); await sleep(700); M.loopEd.stop();
      ok('■ keeps where the music stopped', M.loopEd.pos() > 0.3, M.loopEd.pos());
      ls.value = '1'; ls.dispatchEvent(new Event('change')); le2.value = '2.5'; le2.dispatchEvent(new Event('change'));
      await M.loopEd.load($('mu-file').files[0], () => fileData($('mu-file').files[0]), { keepLoop: true });
      ok('reloading the same music keeps its loop', M.loopEd.loop().loop_start === 1 && M.loopEd.loop().loop_end === 2.5, M.loopEd.loop());
      le2.value = '0.5'; le2.dispatchEvent(new Event('change'));
      ok('the loop end stays after its start', M.loopEd.loop().loop_end > M.loopEd.loop().loop_start, M.loopEd.loop());
      $('mu-gain').value = '6'; $('mu-gain').dispatchEvent(new Event('input'));
      ok('the gain slider and its number agree', $('mu-gain-n').value === '6' && M.loopEd.gainDb === 6);
      ok('the loudness line counts the gain', /at \+6 dB/.test($('mu-loud').textContent), $('mu-loud').textContent);
      $('mu-loop').checked = false; $('mu-loop').dispatchEvent(new Event('change'));
      ok('no loop: no loop points sent', M.loopEd.loop().loop === false && M.loopEd.loop().loop_start === null);
      $('mu-loop').checked = true; $('mu-loop').dispatchEvent(new Event('change'));
      $('mu-gain-n').value = '0'; $('mu-gain-n').dispatchEvent(new Event('change'));
      $('mu-file').value = ''; $('mu-file').dispatchEvent(new Event('change'));
      ok('clearing the file hides the preview', $('mu-loopedit').classList.contains('hidden'));
    }
    if (pcmLib) {   // the footer player keeps playing what it was asked to (it stops the previews, not itself)
      $('mp-audio').src = `/music/${encodeURIComponent(pcmLib.cue)}.wav?v=${Date.now()}`;
      await $('mp-audio').play().catch(() => {});
      await sleep(400);
      ok('a track preview keeps playing', !$('mp-audio').paused);
      $('mp-audio').pause();
    }
    // a track's loop and volume after import: the panel under its row (on a pack that has a track with a preview)
    const host = (M.state.drafts || []).find((d) => d.tracks.some((t) => t.preview));
    if (host) {
      await load(host.id);
      const ti = M.cur.tracks.findIndex((t) => t.preview), keepEdit = M.cur.tracks[ti].edit;
      $('mp-tracks').querySelector(`tr[data-i="${ti}"] button[data-act="edit"]`).click();
      for (let k = 0; k < 150 && !(M.tpEd && M.tpEd.stats()); k++) await sleep(100);
      ok('a track opens its loop editor under its row', !!document.querySelector('tr.mp-ed-row') && !!M.tpEd.stats());
      M.tpq('.mp-tp-gain-n').value = '4.5'; M.tpq('.mp-tp-gain-n').dispatchEvent(new Event('change'));
      M.tpq('.mp-tp-save').click(); await saved();
      ok('its edit is kept and shown in the row', (M.cur.tracks[ti].edit || {}).gain_db === 4.5 &&
        /\+4\.5 dB/.test($('mp-tracks').querySelector(`tr[data-i="${ti}"] td.lv`).textContent));
      M.tpq('.mp-tp-reset').click(); M.tpq('.mp-tp-save').click(); await saved();
      ok('"As imported" takes the edit away', !M.cur.tracks[ti].edit);
      // a track with no preview (no ffmpeg): changing only its gain keeps its own loop points
      const tr = M.cur.tracks[ti], keepPrev = tr.preview;
      tr.preview = false;
      await openTrack(tr.cue);
      for (let k = 0; k < 50 && !M.tpReady; k++) await sleep(100);
      M.tpq('.mp-tp-gain-n').value = '2'; M.tpq('.mp-tp-gain-n').dispatchEvent(new Event('change'));
      M.tpq('.mp-tp-save').click(); await saved();
      const ne = tr.edit || {};
      ok('no preview: a gain change keeps the track\'s loop', ne.gain_db === 2 && Math.abs((ne.loop_start_s || 0) - M.tpInfo.loop_start_s) < 0.003 &&
        (ne.loop_end_s == null ? !M.tpInfo.loop || Math.abs(M.tpInfo.loop_end_s - M.tpInfo.seconds) < 0.01 : Math.abs(ne.loop_end_s - M.tpInfo.loop_end_s) < 0.003), { ne, info: M.tpInfo });
      tr.preview = keepPrev; delete tr.edit;
      if (keepEdit) tr.edit = keepEdit;
      markDirty(); await save();
      await openTrack(tr.cue); for (let k = 0; k < 150 && !M.tpReady; k++) await sleep(100);
      M.tpq('.mp-tp-close').click(); await sleep(200);
      ok('Close folds the panel away', !document.querySelector('tr.mp-ed-row'));
    }
    const keepMaster = $('mp-master').value;
    $('mp-master').value = '30'; $('mp-master').dispatchEvent(new Event('input'));
    ok('the master volume sets the players', Math.abs(LoopEditor.master() - 0.3) < 1e-6 && Math.abs($('mp-audio').volume - 0.3) < 1e-6);
    $('mp-master').value = keepMaster; $('mp-master').dispatchEvent(new Event('input'));
    if ((M.state.reference || []).length) {
      const ref = await M.ref.measure();
      ok('the Chapter 1 reference decodes and is measured', !!ref && isFinite(ref.rms), ref);
    }
  } catch (e) {
    ok('no exception', false, String(e && e.stack || e));
  } finally {
    for (const cue of mine) await fetch('/api/music/remove', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ cue }) });
    if (made) await fetch('/api/musicpacks/delete', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id: made }) });
    window.confirm = realConfirm;
  }
  const bad = out.filter((x) => !x[1]);
  return `musictab: ${out.length - bad.length}/${out.length}` + (bad.length ? '\n' + bad.map((x) => `FAIL ${x[0]}: ${x[2]}`).join('\n') : '');
})();
