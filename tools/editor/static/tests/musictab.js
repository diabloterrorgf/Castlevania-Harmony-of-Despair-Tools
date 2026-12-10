// The Music tab (/music): a new pack, its title saved, a library track added, reordered and taken out, deleted.
// Run on a freshly loaded /music page:
//   await (await fetch('/static/tests/musictab.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
// Makes a throwaway pack "musictab_test" and deletes it again. Needs at least one track in the music library for the
// library steps (they are skipped otherwise).
(async () => {
  const out = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail)]);
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const realConfirm = window.confirm;
  window.confirm = () => true;
  let made = null;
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
    await sleep(900);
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
      await sleep(900);
      st = await (await fetch('/api/musicpacks')).json();
      const d = st.drafts.find((x) => x.id === made);
      ok('track title saved', d && d.tracks[0].title === 'Renamed in test', d && d.tracks);
      ok('export allowed with a track', !$('mp-export').disabled);
      $('mp-tracks').querySelector('button[data-act=rm]').click();
      await sleep(800);
      st = await (await fetch('/api/musicpacks')).json();
      ok('track taken out', st.drafts.find((x) => x.id === made).tracks.length === 0);
    } else {
      ok('library steps skipped (the music library is empty)', true);
    }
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
      M.tpq('.mp-tp-save').click(); await sleep(600);
      ok('its edit is kept and shown in the row', (M.cur.tracks[ti].edit || {}).gain_db === 4.5 &&
        /\+4\.5 dB/.test($('mp-tracks').querySelector(`tr[data-i="${ti}"] td.lv`).textContent));
      M.tpq('.mp-tp-reset').click(); M.tpq('.mp-tp-save').click(); await sleep(600);
      ok('"As imported" takes the edit away', !M.cur.tracks[ti].edit);
      // a track with no preview (no ffmpeg): changing only its gain keeps its own loop points
      const tr = M.cur.tracks[ti], keepPrev = tr.preview;
      tr.preview = false;
      await openTrack(tr.cue);
      for (let k = 0; k < 50 && !M.tpReady; k++) await sleep(100);
      M.tpq('.mp-tp-gain-n').value = '2'; M.tpq('.mp-tp-gain-n').dispatchEvent(new Event('change'));
      M.tpq('.mp-tp-save').click(); await sleep(600);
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
    if (made) await fetch('/api/musicpacks/delete', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id: made }) });
    window.confirm = realConfirm;
  }
  const bad = out.filter((x) => !x[1]);
  return `musictab: ${out.length - bad.length}/${out.length}` + (bad.length ? '\n' + bad.map((x) => `FAIL ${x[0]}: ${x[2]}`).join('\n') : '');
})();
