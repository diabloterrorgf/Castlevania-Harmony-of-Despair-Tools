// The OpenHoD character select order page (docs/research/OPENHOD_UUID_CONTENT.md 4a.7): Settings > Character order...
// Every installed character (the base game's, then the mods') with Up/Down; each press stores the whole order through
// /api/charorder ({order: [uuid]}); Reset stores [] (the game's own order). Uses loader.js's $, api.
(() => {
  const dlg = $('dlg-charorder'), list = $('co-list');
  if (!dlg || !list) return;
  let view = null, rows = [];   // rows: [{uuid, name, official, gone}] in the order shown
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  // The shown order: the stored uuids first (one no longer installed is kept, marked), then the rest as listed.
  function build() {
    const by = new Map(view.characters.map((c) => [c.uuid, c]));
    rows = view.order.map((u) => by.get(u) || { uuid: u, name: u, official: false, gone: true });
    for (const c of view.characters) if (!view.order.includes(c.uuid)) rows.push(c);
  }
  function render() {
    list.innerHTML = rows.map((r, i) => `<li data-uuid="${esc(r.uuid)}"><span class="co-name">${esc(r.name)}</span>` +
      `${r.gone ? ' <span class="muted small">(not installed)</span>' : r.official ? '' : ' <span class="muted small">(mod)</span>'} ` +
      `<button type="button" class="ghost co-up"${i === 0 ? ' disabled' : ''} title="Move up">Up</button>` +
      `<button type="button" class="ghost co-down"${i === rows.length - 1 ? ' disabled' : ''} title="Move down">Down</button></li>`).join('');
  }
  async function store(order, said) {
    $('co-msg').textContent = 'saving…';
    try {
      view = await api('/api/charorder', { order });
      build(); render();
      $('co-msg').textContent = said + ' It applies from the next start.';
    } catch (e) { $('co-msg').textContent = e.message; }
  }
  list.onclick = (ev) => {
    const b = ev.target.closest('button'), li = ev.target.closest('li');
    if (!b || !li || b.disabled) return;
    const i = rows.findIndex((r) => r.uuid === li.dataset.uuid), j = b.classList.contains('co-up') ? i - 1 : i + 1;
    if (i < 0 || j < 0 || j >= rows.length) return;
    [rows[i], rows[j]] = [rows[j], rows[i]];
    store(rows.map((r) => r.uuid), 'Saved.');
  };
  $('co-reset').onclick = () => store([], 'Reset to the game\'s own order.');
  $('co-close').onclick = () => dlg.close();
  $('btn-char-order').onclick = async () => {
    $('co-msg').textContent = '';
    try { view = await api('/api/charorder', {}); build(); render(); dlg.showModal(); } catch (e) { $('su-msg').textContent = e.message; }
  };
})();
