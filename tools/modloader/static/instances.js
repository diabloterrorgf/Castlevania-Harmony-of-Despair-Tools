// Several instances of the game on one PC (tools/modloader/instances.py; LOCAL_COOP.md section 5.6).
// Play is a split button: Play itself starts instance 1 as before; its down arrow opens "Start Instance 2" to "6".
// Settings > Instances: an output device for each of 1-6 ("Default": Windows' own), and one pad per instance.
// Uses loader.js's $, api, status, refresh.
(() => {
  const MAX = 6;
  const menu = $('play-menu'), more = $('btn-play-more');
  if (!menu || !more) return;
  menu.innerHTML = Array.from({ length: MAX - 1 }, (_, i) =>
    `<button type="button" role="menuitem" data-n="${i + 2}">Start Instance ${i + 2}</button>`).join('');
  const close = () => { menu.classList.add('hidden'); more.setAttribute('aria-expanded', 'false'); };
  more.onclick = (ev) => {
    ev.stopPropagation();
    const open = menu.classList.contains('hidden');
    menu.classList.toggle('hidden', !open);
    more.setAttribute('aria-expanded', String(open));
    if (open) { const b = menu.querySelector('button'); if (b) b.focus(); }
  };
  document.addEventListener('click', (ev) => { if (!menu.contains(ev.target)) close(); });
  document.addEventListener('keydown', (ev) => { if (ev.key === 'Escape' && !menu.classList.contains('hidden')) { close(); more.focus(); } });
  menu.onclick = async (ev) => {
    const b = ev.target.closest('button[data-n]');
    if (!b) return;
    close();
    const n = Number(b.dataset.n);
    more.disabled = true;
    try {
      const r = await api('/api/launch_instance', { n });
      status('Game: ' + r.result.msg);
    } catch (e) { status(e.message, true); }
    finally { more.disabled = false; if (typeof refresh === 'function') refresh(true).catch(() => {}); }
  };

  // ---- Settings > Instances
  const box = $('su-instances'), pads = $('su-own-pads'), msg = $('su-inst-msg');
  if (!box || !pads) return;
  let sets = null, devices = [];
  const esc2 = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  function render() {
    const opts = (cur) => ['<option value="">Default (Windows\' own output)</option>']
      .concat(devices.map((d) => `<option value="${esc2(d.id)}"${d.id === cur ? ' selected' : ''}>${esc2(d.name)}</option>`))
      .concat(cur && !devices.some((d) => d.id === cur) ? [`<option value="${esc2(cur)}" selected>(not connected now) ${esc2(cur)}</option>`] : [])
      .join('');
    box.innerHTML = Array.from({ length: MAX }, (_, i) => {
      const n = String(i + 1);
      return `<div class="row inst-row"><label for="su-dev-${n}">Instance ${n}${n === '1' ? ' (Play)' : ''}</label>` +
        `<select id="su-dev-${n}" data-n="${n}" title="Where instance ${n}'s sound plays">${opts(sets.devices[n] || '')}</select></div>`;
    }).join('');
    pads.checked = !!sets.own_pads;
  }
  async function load() {
    msg.textContent = '';
    try {
      const r = await api('/api/instances', {});
      sets = r.settings; devices = r.devices || [];
      render();
      if (!devices.length) msg.textContent = 'No output device was found in Windows\' list: each instance plays on the default one.';
    } catch (e) { box.innerHTML = ''; msg.textContent = e.message; }
  }
  let saving = Promise.resolve();   // (one after the other: of two quick changes the first one's save could arrive last)
  const save = () => (saving = saving.then(write));
  async function write() {
    if (!sets) return;
    box.querySelectorAll('select[data-n]').forEach((s) => { sets.devices[s.dataset.n] = s.value; });
    sets.own_pads = pads.checked;
    try {
      const r = await api('/api/instances/save', sets);
      sets = r.settings;
      msg.textContent = 'Saved: used from the next start of each instance.';
    } catch (e) { msg.textContent = e.message; }
  }
  box.onchange = save;
  pads.onchange = save;
  // Copy my saves (and mod saves) to instance n: replaces that instance's own, which are kept in its old-saves folder
  const copyBtn = $('btn-copy-saves'), copyN = $('su-copy-n'), copyMsg = $('su-copy-msg');
  if (copyBtn && copyN && copyMsg) {
    copyBtn.onclick = async () => {
      const n = Number(copyN.value);
      if (!confirm(`Replace instance ${n}'s saves and mod saves with a copy of yours? Its own are moved to its old-saves folder first.`)) return;
      copyBtn.disabled = true;
      copyMsg.textContent = '';
      try {
        const r = await api('/api/instances/copy_saves', { n });
        copyMsg.textContent = r.result.msg;
      } catch (e) { copyMsg.textContent = e.message; }
      finally { copyBtn.disabled = false; }
    };
  }
  $('btn-settings').addEventListener('click', load);
})();
