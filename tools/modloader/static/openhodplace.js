// The first window: which OpenHoD the tools work with (hodlib/openhodplace.py, modloader.py setup_view and setup_save).
// Without one it asks for exactly two things: install OpenHoD, or say where it is; one found on this PC is offered with one
// click. Settings > Change opens it too, with Cancel. Uses loader.js's $, api, esc, L, refresh, status.
let ohLater = false;   // (Microsoft's part put off: the choices are shown without it)
let ohChange = false;   // (opened from Settings, with a game in use)
function openOpenHoD(change) {
  const s = (L.state && L.state.setup) || {};
  ohChange = !!change;
  $('oh-title').textContent = ohChange ? 'Use another OpenHoD' : 'Set up OpenHoD';
  $('oh-cancel').classList.toggle('hidden', !ohChange);
  $('oh-path').value = ''; $('oh-root').value = ''; $('oh-msg').textContent = '';
  $('oh-pick').classList.add('hidden'); $('oh-root-row').classList.add('hidden');
  ohRender(ohChange ? {} : s);
  ohRuntime();
  if (!$('dlg-openhod').open) $('dlg-openhod').showModal();
}
// First of all what Windows itself lacks (msruntime.js). Later goes on without it: Make OpenHoD and Start say it again.
function ohRuntime() {
  const need = !ohChange && !ohLater && L.state && L.state.runtime;
  if (need && !$('oh-runtime').classList.contains('hidden')) return;   // (shown already: it looks by itself)
  ['oh-runtime', 'oh-later'].forEach((id) => $(id).classList.toggle('hidden', !need));
  $('oh-rest').classList.toggle('hidden', !!need);
  if (need) msRuntime.show($('oh-runtime'), need, () => { L.state.runtime = ''; ohRuntime(); refresh().catch(() => {}); });
  else { $('oh-runtime').msTurn = null; $('oh-runtime').replaceChildren(); }
}
$('oh-later').onclick = () => { ohLater = true; ohRuntime(); };
function ohRender(s) {
  $('oh-why').textContent = s.why || '';
  $('oh-why').classList.toggle('hidden', !s.why);
  const found = s.found || [];
  $('oh-found').classList.toggle('hidden', !found.length);
  $('oh-looking').classList.toggle('hidden', !s.looking || !!found.length);
  clearTimeout(ohRender.again);   // (the search goes on: asked again, a window that is open stops the page's own looks)
  if (s.looking) ohRender.again = setTimeout(() => { if ($('dlg-openhod').open && !ohChange) refresh().catch(() => ohRender(s)); }, 1000);
  const seen = JSON.stringify(found);
  if (seen !== $('oh-found').dataset.seen) {   // (the same ones: their buttons stay as they are)
    $('oh-found').dataset.seen = seen;
    $('oh-found').innerHTML = found.length ? `<p class="small">Found on this PC:</p>` + found.map((f, i) =>
      `<div class="oh-choice"><button type="button" class="primary" data-oh="${i}">Use this OpenHoD</button>` +
      `<span class="small">${esc(f.folder)}${f.version ? ` <span class="muted">(${esc(f.version)})</span>` : ''}</span></div>`).join('') : '';
    $('oh-found').querySelectorAll('[data-oh]').forEach((b) => { b.onclick = () => ohUse(found[+b.dataset.oh].exe); });
  }
  $('oh-install').classList.toggle('primary', !found.length);   // (one main button)
  $('oh-install').classList.toggle('ghost', !!found.length);
  $('oh-have').textContent = found.length ? 'Choose another folder' : 'I already have OpenHoD';
  $('oh-have-note').textContent = found.length ? 'Your OpenHoD is somewhere else.' : 'Choose the folder it is in.';
}
// After each look at the server: opens by itself when no OpenHoD is set up, closes when there is one.
function ohSync() {
  const open = $('dlg-openhod').open;
  if (!L.state.configured) {
    if (!open) openOpenHoD(false);
    else if (!ohChange && ((L.state.setup || {}).looking || JSON.stringify(L.state.setup) !== ohSync.seen)) ohRender(L.state.setup || {});   // (looking: asked again)
  } else if (open && !ohChange) $('dlg-openhod').close();
  ohSync.seen = JSON.stringify(L.state.setup);
}
async function ohUse(exe, root) {
  $('oh-msg').textContent = '';
  try {
    const r = await api('/api/setup/save', root ? { exe, content_root: root } : { exe });
    if (r.need_root) {   // (rare: its settings name a drive that isn't there)
      $('oh-path').value = r.exe; $('oh-pick').classList.remove('hidden'); $('oh-root-row').classList.remove('hidden'); $('oh-root').focus();
      return;
    }
    $('dlg-openhod').close();
    if ($('dlg-setup').open) $('dlg-setup').close();
    let copied = '';
    if (r.other_saves && confirm(`There are saves of the game in ${r.other_saves}, and this OpenHoD has none yet. Copy them, with the DLC and levels there, to this OpenHoD? The old ones stay as they are. (OK: copy; Cancel: start without them)`)) {
      status('copying your saves…');
      try { copied = '; your saves were copied to ' + (await api('/api/setup/copysaves', { from: r.other_saves })).folder; }
      catch (e) { copied = '; your saves were not copied: ' + e.message; }
    }
    status('HoD Tools now works with the OpenHoD in ' + r.folder + (r.note ? ` (${r.note})` : '') + copied);
    await refresh();
  } catch (e) { $('oh-msg').textContent = e.message; }
}
async function ohBrowse(kind, box, then) {
  try {
    const { path } = await api('/api/browse', { kind, initial: $(box).value.trim() });
    if (path) { $(box).value = path; if (then) then(); }
  } catch (e) { $('oh-msg').textContent = e.message; }
}
const ohPicked = () => ohUse($('oh-path').value.trim(), $('oh-root-row').classList.contains('hidden') ? '' : $('oh-root').value.trim());
$('oh-have').onclick = () => { $('oh-pick').classList.remove('hidden'); $('oh-path').focus(); };
$('oh-folder').onclick = () => ohBrowse('openhod-folder', 'oh-path', ohPicked);
$('oh-program').onclick = () => ohBrowse('exe', 'oh-path', ohPicked);
$('oh-root-browse').onclick = () => ohBrowse('folder', 'oh-root');
$('oh-path').addEventListener('input', () => { $('oh-root-row').classList.add('hidden'); });   // (another copy: asked anew)
$('oh-path').addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); ohPicked(); } });
$('oh-root').addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); ohPicked(); } });
$('oh-use').onclick = ohPicked;
$('oh-install').onclick = () => $('btn-fork-install').onclick();
$('oh-cancel').onclick = () => $('dlg-openhod').close();
$('su-change').onclick = () => openOpenHoD(true);
if (L.state) ohSync();   // (the server answered before this file was read)
