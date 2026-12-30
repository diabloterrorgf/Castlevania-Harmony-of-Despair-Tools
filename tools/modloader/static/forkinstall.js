// OpenHoD install, setup and update (tools/modloader/forkinstall.py; docs/research/OPENHOD_LAUNCHER_SPEC.md 4a).
// Settings > Install or update OpenHoD...: copy a local fork build plus the player's own game files into a new folder,
// or take a newer local build over the current copy (backed up first, can be rolled back). Uses loader.js's $, api.
// The question about the saves that are there already, before a new copy is made or installed (now: /api/forkinstall's answer).
// -> the folder to copy, '' for none, null: the player wants to change something first.
function askOldSaves(now, place) {
  const found = now.old_saves || [];
  if (place === 'documents' && now.documents_used) {   // (never copied over what is in Documents)
    const left = found.find((x) => x.saves && !x.documents);
    return left && !confirm(`The Documents folder of the game holds files already, so the new OpenHoD uses what is there. Your saves in ${left.path} stay where they are and are not copied. To take them along, press Cancel and choose "Beside the game" for the saves. (OK: go on without them)`) ? null : '';
  }
  const one = found.find((x, i) => confirm(`There are ${x.saves ? 'saves' : 'DLC or levels'} of the game in ${x.path}. Copy ${x.saves ? 'them, with the DLC and levels there,' : 'them'} to the new OpenHoD? The old ones stay as they are. (OK: copy; Cancel: ${found[i + 1] ? 'not these' : 'start without them'})`));
  return one ? one.path : '';
}
(() => {
  const dlg = $('dlg-forkinstall');
  if (!dlg) return;
  let view = null;
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const msg = (t) => { $('fi-msg').textContent = t; };
  const opts = (list, f) => list.map((x) => `<option value="${esc(f(x).v)}">${esc(f(x).t)}</option>`).join('');
  // Where the copy goes (hodlib/buildtarget.py targets): this PC, or a copy for another system, whose builds are listed
  // by its own target. The server refuses a build for another system too, also one typed as a folder.
  const target = () => (view.targets || []).find((t) => t.id === $('fi-target').value) || null;
  function renderTarget() {
    const t = target();
    const b = (view.builds || []).filter((x) => !t || x.platform === t.platform);
    $('fi-target-note').textContent = t ? [t.version ? `newest build: ${t.version}` : '', t.why].filter(Boolean).join('. ') : '';
    $('fi-go').disabled = !!view.running || (!!t && !t.ready);
    $('fi-build').innerHTML = b.length ? opts(b, (x) => ({ v: x.folder, t: `${x.version || '?'} - ${x.folder}` })) : '<option value="">(none found: use Browse…)</option>';
  }
  // A found folder: in its box already (a list with one entry can't be picked: choosing it changes nothing).
  function prefill(id, list) { if (!$(id).value.trim() && list.length) $(id).value = list[0]; }
  let dlcOffered = '';   // (the DLC folders put in their box before: an empty box is then the player's choice, B-loader-openhod-install-dlc-refilled)
  function render() {
    const was = $('fi-target').value;
    $('fi-target').innerHTML = opts(view.targets || [], (x) => ({ v: x.id, t: x.name }));
    if ((view.targets || []).some((x) => x.id === was)) $('fi-target').value = was;
    renderTarget();
    $('fi-gd-list').innerHTML = opts(view.game_data || [], (x) => ({ v: x, t: x }));
    $('fi-gd-list').classList.toggle('hidden', (view.game_data || []).length < 2);   // (one found: it is in the box)
    prefill('fi-gd', view.game_data || []);
    const dlc = (view.dlc_dirs || []).join('; ');
    if (dlc && dlc !== dlcOffered) { prefill('fi-dlc', [dlc]); dlcOffered = dlc; }
    $('fi-saves-list').innerHTML = '<option value="">(don\'t copy)</option>' + opts((view.old_saves || []), (x) => ({ v: x.path, t: `${x.path} (${x.why})` }));
    $('fi-saves-list').value = (view.old_saves || []).some((x) => x.path === val('fi-saves')) ? val('fi-saves') : '';
    $('fi-old-exe').value = view.old_exe || '';
    $('fi-update').classList.toggle('hidden', !view.fork);
    $('fi-update').dataset.whole = view.update ? '1' : '';   // (makegame.js: not for a copy that only Roll back can help)
    if (view.fork) {
      const u = view.update || {};
      $('fi-state').textContent = `Installed: ${u.installed ? u.installed.version : '?'}. ` + (u.newest ? `Newer local build: ${u.newest.version} (${u.newest.folder}).` : 'To update, choose the folder of the newer version, unzipped. Your saves, mods and settings stay.');
      if (view.error) $('fi-state').textContent = view.error;
      $('fi-apply').dataset.build = u.newest ? u.newest.folder : '';
      $('fi-apply').disabled = !!view.running;
      const bk = view.backups || [];
      $('fi-rollback').disabled = !bk.length || view.running;
      $('fi-rollback').textContent = bk.length ? `Roll back to ${bk[0].from_version || 'the last backup'}` : 'Roll back';
    }
    renderSaves();
  }
  // Save format (hodlib/saveconvert.py; FORK_HEAP_AND_CHAPTERS_DESIGN 2.5): a dry run first, then Convert.
  let pending = null;
  const KIND = { stock: 'stock', openhod: 'OpenHoD', unreadable: 'unreadable' };
  function renderSaves() {
    const sv = view.saves || [];
    $('fi-saveconv').classList.toggle('hidden', !view.fork);
    pending = null;
    $('fi-savepreview').classList.add('hidden');
    $('fi-saveconfirm').classList.remove('hidden');
    $('fi-savecancel').textContent = 'Cancel';
    if (!sv.length) { $('fi-savelist').innerHTML = '<p class="small">No saves found.</p>'; return; }
    $('fi-savelist').innerHTML = sv.map((s, i) => `<div class="row small">${esc(s.xuid)} &middot; ${esc(s.modified)} &middot; ${esc(KIND[s.kind] || s.kind)}${s.note ? ' (' + esc(s.note) + ')' : ''} `
      + `<button type="button" class="ghost" data-i="${i}" data-mode="to-stock"${view.running || s.kind !== 'openhod' ? ' disabled' : ''}>To stock</button>`
      + `<button type="button" class="ghost" data-i="${i}" data-mode="to-openhod"${view.running || s.kind !== 'stock' ? ' disabled' : ''}>To OpenHoD</button></div>`).join('');
    $('fi-savelist').querySelectorAll('button').forEach((b) => { b.onclick = () => previewSave(view.saves[+b.dataset.i], b.dataset.mode); });
  }
  async function previewSave(s, mode) {
    msg('');
    try {
      const r = await api('/api/forkinstall/saveconvert', { path: s.path, mode, dry: true });
      pending = { path: s.path, mode };
      $('fi-savereport').textContent = r.report.join('\n');
      $('fi-saveconfirm').classList.remove('hidden');   // (a report shown after an earlier Convert hid it)
      $('fi-savecancel').textContent = 'Cancel';
      $('fi-savepreview').classList.remove('hidden');
      msg('Nothing is written yet. Convert, or cancel.');
    } catch (e) { pending = null; $('fi-savepreview').classList.add('hidden'); msg(e.message); }
  }
  $('fi-savecancel').onclick = () => { pending = null; $('fi-savepreview').classList.add('hidden'); msg(''); };
  $('fi-saveconfirm').onclick = async () => {
    if (!pending) return;
    const p = pending;
    msg('converting…');
    try {
      const r = await api('/api/forkinstall/saveconvert', { path: p.path, mode: p.mode, dry: false });
      await load();
      $('fi-savereport').textContent = r.report.join('\n');
      $('fi-savepreview').classList.remove('hidden');
      $('fi-saveconfirm').classList.add('hidden');
      $('fi-savecancel').textContent = 'Close report';
      msg('Converted.');
    } catch (e) { msg(e.message); }
  };
  async function load() { view = await api('/api/forkinstall', {}); render(); }
  const val = (id) => $(id).value.trim();
  const say = (t) => { $('su-msg').textContent = t; $('oh-msg').textContent = t; };   // (the window this opens over: Settings or Set up OpenHoD)
  $('btn-fork-install').onclick = async () => { msg(''); say('Looking for builds and your game files…'); try { await load(); say(''); dlg.showModal(); } catch (e) { say(e.message); } };
  // Settings (open under this dialog) still held the game used before: its Save put that one back in use.
  let installed = false;
  dlg.addEventListener('close', async () => {
    if (!installed) return;
    installed = false;
    try { await refresh(); if ($('dlg-openhod').open) $('dlg-openhod').close(); if ($('dlg-setup').open) { $('dlg-setup').close(); openSetup(); } } catch (e) { say(e.message); }
  });
  $('fi-close').onclick = () => dlg.close();
  $('fi-go').onclick = async () => {
    const dlc = val('fi-dlc').split(/\r?\n|;/).map((x) => x.trim()).filter(Boolean);
    // Saves were found and none are chosen: asked, or a new OpenHoD would look as if they were lost.
    let saves = val('fi-saves');
    try {
      if (!saves) saves = askOldSaves(await api('/api/forkinstall', {}), $('fi-save-loc').value);
      if (saves === null) { msg('Nothing was installed.'); return; }
      msg('copying (this takes a while)…');
      const r = await api('/api/forkinstall/install', {
        target: $('fi-target').value, build: val('fi-build-text') || val('fi-build'), dest: val('fi-dest'), game_data: val('fi-gd'), update_data: val('fi-upd'),
        dlc_dirs: dlc, save_location: $('fi-save-loc').value, old_saves: saves, old_exe: val('fi-old-exe'), use: true });
      installed = true;
      $('fi-saves').value = '';   // (the next copy is asked anew: the saves go on in this one)
      msg('Installed to ' + r.dest + '. ' + r.notes.join('; ') + '. The Mod Loader now uses this copy.');
      await load();
    } catch (e) { msg(e.message); }
  };
  $('fi-apply').onclick = async () => {
    const picked = val('fi-new'), build = picked || $('fi-apply').dataset.build;
    if (!build) { msg('Choose the folder of the newer OpenHoD first.'); return; }
    msg('looking at it…');
    try {
      const c = await api('/api/forkinstall/update', { build, check: true });
      if ((picked || c.order !== 'newer') && !confirm(c.order === 'newer' ? `Update OpenHoD from ${c.from_version} to ${c.to_version}?${c.from_version === c.to_version ? ' (It is a newer build of the same version.)' : ''}`
        : `Both are version ${c.to_version}, and nothing says which of the two is newer. Put this one in anyway?`)) { msg('Nothing was changed.'); return; }
      msg('updating…');
      const r = await api('/api/forkinstall/update', { build, sure: true });
      $('fi-new').value = '';
      msg(`Updated ${r.from_version} to ${r.to_version}. Roll back brings the old version back (kept in ${r.backup}).${(r.taken || []).map((t) => ' ' + t[0].toUpperCase() + t.slice(1) + '.').join('')}${r.note ? ' Note: ' + r.note + '.' : ''}`);
      await load();
    } catch (e) { msg(e.message); }
  };
  $('fi-rollback').onclick = async () => {
    msg('rolling back…');
    try { const r = await api('/api/forkinstall/update', { action: 'rollback' }); msg('Rolled back to ' + r.version + (r.note ? '. Note: ' + r.note : '')); await load(); } catch (e) { msg(e.message); }
  };
  dlg.querySelectorAll('[data-fi]').forEach((b) => { b.onclick = async () => {
    const box = $(b.dataset.fi), many = b.dataset.kind === 'fork-dlc';
    try {
      const { path } = await api('/api/browse', { kind: b.dataset.kind, initial: many ? '' : box.value.trim() });
      if (!path) return;
      const had = many ? box.value.split(';').map((x) => x.trim()).filter(Boolean) : [];
      box.value = [...had.filter((x) => x.toLowerCase() !== path.toLowerCase()), path].join('; ');
    } catch (e) { msg(e.message); }
  }; });
  $('fi-target').onchange = () => { $('fi-build-text').value = ''; renderTarget(); };
  $('fi-build').onchange = () => { $('fi-build-text').value = ''; };
  $('fi-gd-list').onchange = () => { $('fi-gd').value = $('fi-gd-list').value; };
  $('fi-saves-list').onchange = () => { $('fi-saves').value = $('fi-saves-list').value; };
})();
