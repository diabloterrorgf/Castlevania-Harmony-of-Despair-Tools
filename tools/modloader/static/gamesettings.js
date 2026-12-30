// The OpenHoD fork's Game settings page (tools/modloader/gamesettings.py; docs/research/OPENHOD_LAUNCHER_SPEC.md 2.1).
// Settings > Game settings...: every setting of harmonyrecomp.toml the launcher owns, grouped. A blank value takes the
// line out of the file (the game's own default). Read-only while the game runs, except the settings an OpenHoD game
// started from here (game API 6) takes live. Uses loader.js's $, api.
(() => {
  const dlg = $('dlg-gamesettings'), box = $('su-fork');
  if (!dlg || !box) return;
  let view = null;
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  // (locked: the game runs; on the API route (view.live) only the settings it reads as it starts stay locked)
  const locked = (it) => !!view.running && !(view.live && !it.restart);
  const ctl = (it) => {
    const id = 'gs-' + it.key, dis = locked(it) ? ' disabled' : '';
    const v = it.set ? it.value : '';
    if (it.type === 'bool') {
      const sel = it.set ? String(!!it.value) : '';
      return `<select id="${id}" data-key="${it.key}" data-type="bool"${dis}><option value="">Default${it.default === null || it.default === undefined ? '' : ' (' + (it.default ? 'on' : 'off') + ')'}</option><option value="true"${sel === 'true' ? ' selected' : ''}>On</option><option value="false"${sel === 'false' ? ' selected' : ''}>Off</option></select>`;
    }
    if (it.type === 'choice') {
      return `<select id="${id}" data-key="${it.key}" data-type="choice"${dis}><option value="">Default${it.default === null || it.default === undefined ? '' : ' (' + esc(it.default) + ')'}</option>` +
        it.choices.map(([val, lab]) => `<option value="${esc(val)}"${it.set && String(it.value) === String(val) ? ' selected' : ''}>${esc(lab)}</option>`).join('') + '</select>';
    }
    const ty = it.type === 'text' ? 'text' : 'number', step = it.type === 'float' ? ' step="any"' : '';
    const mm = (it.min !== undefined ? ` min="${it.min}"` : '') + (it.max !== undefined ? ` max="${it.max}"` : '');
    return `<input id="${id}" data-key="${it.key}" data-type="${it.type}" type="${ty}"${step}${mm}${dis} value="${esc(v)}" placeholder="${it.default === null || it.default === undefined ? 'default' : esc(it.default)}">`;
  };
  function render() {
    $('gs-file').textContent = `Saved in ${view.file}${view.exists ? '' : ' (not there yet: made when you save)'}. Saves are read from ${view.save_folder}.${view.save_why === 'notwritable' ? ` Nothing can be written in ${view.save_wanted}, so they can\'t be beside the game: put OpenHoD in a folder you can write in, not in Program Files.` : ''}${view.save_in_game ? ' That is inside the game\'s folder: if you delete the game\'s folder, your saves go with it. Back them up first.' : ''}`;
    $('gs-run').classList.toggle('hidden', !view.running || !!view.live);
    $('gs-live').classList.toggle('hidden', !view.live);
    const ex = view.last_exit;
    $('gs-exit').classList.toggle('hidden', !ex);
    if (ex) {
      // (after a crash: the report's summary, one item a line: hodlib/forkcrash.py crash_text)
      $('gs-exit').style.whiteSpace = ex.crash_text ? 'pre-wrap' : '';
      $('gs-exit').textContent = (ex.code === 0 ? 'The last game (' + ex.label + ') closed normally.' : 'The last game (' + ex.label + ') ended with exit code ' + ex.code + '.') + (ex.crash_text ? '\n' + ex.crash_text + '\n' : '') + (ex.tail ? ' Log end: ' + ex.tail.slice(-600) : '');
    }
    $('gs-groups').innerHTML = view.groups.map((g, i) => `<details${i === 0 ? ' open' : ''}><summary>${esc(g.title)}</summary>` +
      g.items.map((it) => `<div class="gs-row" data-row="${it.key}"><label for="gs-${it.key}">${esc(it.label)}${it.restart ? ' <span class="muted small">(next start)</span>' : ''}</label>${ctl(it)}${it.note ? `<span class="note muted small">${esc(it.note)}</span>` : ''}</div>`).join('') + '</details>').join('');
    for (const el of $('gs-groups').querySelectorAll('[data-key]')) el.dataset.init = el.value;   // (what each control showed)
    $('gs-save').disabled = !!view.running && !view.live;
    $('gs-backup').disabled = !!view.running;
    grey();
  }
  function grey() {   // (FSR sharpness applies only with the FSR 1 filter)
    const f = $('gs-gpu.xenos.present_filter'), sh = $('gs-gpu.xenos.present_sharpness');
    if (!f || !sh) return;
    const on = f.value === 'fsr1';
    sh.closest('.gs-row').classList.toggle('off', !on);
    const it = view.groups.flatMap((g) => g.items).find((x) => x.key === 'gpu.xenos.present_sharpness');
    sh.disabled = !on || (it ? locked(it) : !!view.running);
  }
  $('gs-groups').onchange = grey;
  const collect = () => {
    const out = {};
    for (const el of $('gs-groups').querySelectorAll('[data-key]')) {
      const key = el.dataset.key, t = el.dataset.type;
      const item = view.groups.flatMap((g) => g.items).find((x) => x.key === key);
      if (el.disabled && !locked(item)) continue;   // (greyed by its dependency: left as it is)
      if (el.value === el.dataset.init) continue;   // (untouched: a file value the control can't show stays as it is)
      let val = el.value.trim();
      if (val === '') val = null;
      else if (t === 'bool') val = val === 'true';
      else if (t === 'int' || t === 'float') val = Number(val);
      else if (t === 'choice') { const c = view.groups.flatMap((g) => g.items).find((x) => x.key === key).choices.find((x) => String(x[0]) === val); val = c ? c[0] : val; }
      const was = view.groups.flatMap((g) => g.items).find((x) => x.key === key);
      if ((was.set ? was.value : null) !== val) out[key] = val;
    }
    return out;
  };
  async function load() {
    view = await api('/api/gamesettings', {});
    if (view.fork) render();
    return view;
  }
  $('btn-game-settings').onclick = async () => {
    $('gs-msg').textContent = '';
    try { await load(); if (view.fork) dlg.showModal(); } catch (e) { $('su-msg').textContent = e.message; }
  };
  $('gs-close').onclick = () => dlg.close();
  $('gs-save').onclick = async () => {
    const values = collect(), msg = $('gs-msg');
    if (!Object.keys(values).length) { msg.textContent = 'nothing changed'; return; }
    let copy = false;
    const loc = values['harmony.save_location'];
    if (loc !== undefined) copy = confirm('Copy your existing saves to the new save folder too? (OK: copy them; Cancel: leave them where they are)');
    msg.textContent = 'saving…';
    try {
      const r = await api('/api/gamesettings/save', { values, copy_saves: copy });
      view = r; render();
      msg.textContent = 'saved' + (r.note ? ': ' + r.note : '') + (r.live ? '.' : '. It applies from the next start.');
    } catch (e) { msg.textContent = e.message; }
  };
  $('gs-backup').onclick = async () => {
    $('gs-msg').textContent = 'copying…';
    try { $('gs-msg').textContent = (await api('/api/gamesettings/saves', { action: 'backup' })).msg; } catch (e) { $('gs-msg').textContent = e.message; }
  };
  // The Settings dialog shows the entry only for a fork copy.
  new MutationObserver(() => {
    if (!$('dlg-setup').open) return;
    api('/api/gamesettings', {}).then((v) => box.classList.toggle('hidden', !v.fork)).catch(() => box.classList.add('hidden'));
  }).observe($('dlg-setup'), { attributes: true, attributeFilter: ['open'] });
})();
