// OpenHoD made on this PC from the player's own Xbox 360 files (tools/modloader/pc_make.py; docs/research/WINDOWS_BUILD_ON_PC_PLAN.md 5).
// The top part of Install or update OpenHoD. A run goes on when the page is closed; opened again, the page shows how far it is.
(() => {
  const dlg = $('dlg-forkinstall'), box = $('mg');
  if (!dlg || !box) return;
  const msg = (t) => { $('mg-msg').textContent = t; };
  const lines = (list) => { $('mg-lines').replaceChildren(...list.map((t) => { const li = document.createElement('li'); li.textContent = t; return li; })); };
  const ask = (body) => api('/api/makegame', body);
  const updating = () => $('mg-what').value === 'update';
  const asked = () => ({ folder: $('mg-files').value.trim(), dest: $('mg-dest').value.trim(), update: updating(), save_location: $('mg-save-loc').value });
  let timer = 0, running = false, fresh = true, used = false, offered = '';
  // Settings (open under this dialog) still held the game used before: its Save put that one back in use. (forkinstall.js does the same.)
  function renew() {
    if (!used || dlg.open) return;
    used = false;
    if ($('dlg-setup').open) { $('dlg-setup').close(); openSetup(); }
  }
  function shown() {
    const fork = !$('fi-update').classList.contains('hidden');   // (forkinstall.js: the game in use is an OpenHoD copy)
    $('mg-what').options[1].disabled = !fork;
    if (!fork) $('mg-what').value = 'new';
    ['mg-dest-row', 'mg-save-row'].forEach((id) => $(id).classList.toggle('hidden', updating()));
    ['mg-what', 'mg-files', 'mg-dest', 'mg-save-loc', 'mg-look', 'mg-remove'].forEach((id) => { $(id).disabled = running; });
    if (running) $('mg-go').disabled = true;
    $('mg-go').textContent = updating() ? 'Update OpenHoD' : 'Make OpenHoD';
    $('mg-stop').classList.toggle('hidden', !running);
    $('mg-run').classList.toggle('hidden', !running);
  }
  // Opened with an OpenHoD in use that wasn't there before: updating it is chosen beforehand (a new copy is the rarer wish).
  function offer() {
    const exe = ((L.state || {}).config || {}).exe || '';
    if (running || !exe || exe === offered || !$('fi-update').dataset.whole) return;
    offered = exe;
    $('mg-what').value = 'update';
    shown();
  }
  function changed() { $('mg-go').disabled = true; lines([]); msg(''); shown(); }
  // How it goes: asked once a second while it runs.
  async function follow() {
    clearTimeout(timer);
    let s;
    try { s = await ask({}); } catch (e) { msg(e.message); timer = setTimeout(follow, 3000); return; }
    const was = running;
    running = s.running;
    $('mg-bar').value = Math.round(1000 * s.done / s.whole);
    $('mg-step').textContent = s.what;
    shown();
    if (running) { timer = setTimeout(follow, 1000); return; }
    const told = fresh && (s.failed || s.result);   // (this page didn't see how the last run ended)
    fresh = false;
    if (!was && !told) return;
    if (s.stopped) { msg('Stopped. What is made stays: go on when you like.'); $('mg-go').disabled = false; }
    else if (s.failed) { msg(s.failed); $('mg-go').disabled = !was; }
    else if (s.result) { lines(s.result.notes); msg(s.result.text + ' ' + s.result.exe); const made = was && !!s.result.new; try { await refresh(); used = made; } catch (e) { msg(e.message); } renew(); }
    size();
  }
  // Saves that are there already are asked about before a new copy is made: they are in it before the game or a mod writes there,
  // and the page may be closed meanwhile. (askOldSaves: forkinstall.js)
  const oldSaves = async () => (updating() ? '' : askOldSaves(await api('/api/forkinstall', {}), $('mg-save-loc').value));
  async function size() {
    try {
      const s = await ask({ size: true });
      box.classList.toggle('hidden', !s.here);
      $('mg-kept').classList.toggle('hidden', !s.size);
      $('mg-size').textContent = s.size ? `${Math.ceil(s.size / 1048576)} MB. They make updates fast; OpenHoD plays without them.` : '';
    } catch (e) { msg(e.message); }
  }
  $('mg-look').onclick = async () => {
    $('mg-go').disabled = true;
    lines([]);
    msg('Looking at your files…');
    try {
      const r = await ask({ action: 'look', ...asked() });
      msg(r.text);
      lines(r.lines);
      $('mg-go').disabled = !r.ready;
    } catch (e) { msg(e.message); }
  };
  $('mg-go').onclick = async () => {
    msg('');
    lines([]);
    $('mg-go').disabled = true;   // (a second press while it asks)
    try { const old_saves = await oldSaves(); if (old_saves === null) { msg('Nothing was begun.'); $('mg-go').disabled = false; return; } await ask({ action: 'make', ...asked(), old_saves }); running = true; await follow(); } catch (e) { msg(e.message); $('mg-go').disabled = running; }
  };
  $('mg-stop').onclick = async () => { msg('Stopping…'); try { await ask({ action: 'stop' }); } catch (e) { msg(e.message); } };
  $('mg-remove').onclick = async () => {
    if (!confirm('Delete the kept parts? OpenHoD plays on. The next update needs your Xbox 360 files again and makes everything anew.')) return;
    msg('Deleting…');
    try { await ask({ action: 'remove' }); changed(); await size(); msg('The kept parts are deleted.'); } catch (e) { msg(e.message); }
  };
  ['mg-what', 'mg-files', 'mg-dest'].forEach((id) => { $(id).onchange = changed; });
  box.querySelectorAll('[data-mg]').forEach((b) => { b.onclick = async () => {
    const at = $(b.dataset.mg);
    try { const { path } = await api('/api/browse', { kind: b.dataset.kind, initial: at.value.trim() }); if (path) { at.value = path; changed(); } } catch (e) { msg(e.message); }
  }; });
  new MutationObserver(() => { if (dlg.open) { shown(); size(); follow().then(offer); } else renew(); }).observe(dlg, { attributes: true, attributeFilter: ['open'] });
})();
