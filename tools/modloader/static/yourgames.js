// Settings > Your games: the player's own copies of other games, linked once for every part of HoD Tools (hodlib/gamelibrary.py,
// modloader.py games_route), and the notice that says so once. Uses loader.js's $, api, esc, L, status, openSetup.
'use strict';
const YG = { view: null, timer: null, noticed: false, asked: '' };
const YG_USE = { Enemies: 'enemies', 'Art and sounds': 'art, sounds', Music: 'music', Characters: 'characters', 'Level tiles': 'level tiles' };
const ygWords = (a) => (a.length < 2 ? a.join('') : a.slice(0, -1).join(', ') + ' and ' + a[a.length - 1]);

function ygShow(games) {
  $('su-pane-games').classList.toggle('hidden', !games);
  $('su-pane-openhod').classList.toggle('hidden', games);
  $('dlg-setup').classList.toggle('wide', games);
  for (const [id, on] of [['su-tab-games', games], ['su-tab-openhod', !games]]) { $(id).classList.toggle('on', on); $(id).setAttribute('aria-selected', String(on)); }
  if (games) { ygSay(''); ygLoad(); }
}
$('su-tab-games').onclick = () => openSetup('games');
$('su-tab-openhod').onclick = () => openSetup();

function ygSay(t, bad) { $('yg-msg').textContent = t; $('yg-msg').classList.toggle('warn', !!bad); }
async function ygDo(path, body) {
  try {
    const r = await api('/api/games/' + path, body || {});
    if (r.groups) { YG.view = r; ygRender(); }
    return r;
  } catch (e) { ygSay(e.message, true); return null; }
}
async function ygLoad() {
  if (!YG.view) $('yg-list').innerHTML = '<p class="muted small">Looking at your linked games…</p>';
  const r = await ygDo('list');
  if (r && r.search && r.search.state === 'running') ygFollow();
}

function ygFile(f, g) {
  const b = `<button type="button" class="ghost" data-yg="remove" data-id="${esc(f.id)}" title="Forgets the link. The file stays where it is">Remove</button>`;
  if (f.missing) {
    return `<div class="yg-file"><span class="warn">Moved or deleted. It was at ${esc(f.path)}</span><span class="grow"></span>` +
      `<button type="button" class="ghost" data-yg="find" data-id="${esc(f.id)}">Find it…</button>${b}</div>`;
  }
  const rel = f.release ? `${esc(f.release)}: ` : '';
  const note = g && !f.usable ? ' <span class="warn">wrong version, nothing uses it</span>' : f.changed ? ' <span class="warn">not the original file, some things may not work</span>' : '';
  return `<div class="yg-file"><span class="yg-name" title="${esc(f.path)}">${rel}${esc(f.file)}</span>${note}<span class="grow"></span>${b}</div>`;
}
function ygGame(g) {
  const badge = { linked: '<span class="badge ok">linked</span>', moved: '<span class="badge bad">moved</span>', version: '<span class="badge new">wrong version</span>', none: '<span class="badge">not linked</span>' }[g.state];
  const uses = g.uses.map((u) => YG_USE[u] || u).concat(g.mods.length ? [`your mod${g.mods.length > 1 ? 's' : ''} ${g.mods.join(', ')}`] : []);
  const need = g.state !== 'linked' && g.reads.length ? ` Works with: ${ygWords(g.reads)}.` : '';
  const lacks = g.lacks.filter((l) => l.rom || l.releases.length).map((l) => `For ${YG_USE[l.use] || l.use} it ${l.rom ? 'needs the ROM file, not the Steam collection' : `takes the ${l.releases.join(' or ')} version`}.`).join(' ');
  return `<div class="yg-game" data-game="${esc(g.id)}"><div class="yg-head"><b>${esc(g.name)}</b> ${badge}<span class="grow"></span>` +
    `<button type="button" class="ghost" data-yg="choose">${g.files.length ? 'Choose another…' : 'Choose file…'}</button></div>` +
    `<div class="muted small">For ${esc(ygWords(uses))}.${esc(need)}${lacks ? ' ' + esc(lacks) : ''}</div>` + g.files.map((f) => ygFile(f, g)).join('') + '</div>';
}
function ygRender() {
  const v = YG.view;
  const at = $('dlg-setup').scrollTop;
  const open = [...$('yg-list').querySelectorAll('details[open]')].map((d) => d.dataset.group);
  $('yg-folders').innerHTML = (v.damaged ? `<p class="small warn">The list of your games was damaged and starts again empty. The old one is kept as ${esc(v.damaged)}.</p>` : '') +
    v.folders.map((f) => `<div class="yg-file"><span class="yg-name small" title="${esc(f.path)}">Searched: ${esc(f.path)}${f.missing ? ' <span class="warn">(not there now)</span>' : ''}</span><span class="grow"></span>` +
      `<button type="button" class="ghost" data-yg="again" data-folder="${esc(f.path)}"${f.missing ? ' disabled' : ''}>Search again</button><button type="button" class="ghost" data-yg="forget" data-folder="${esc(f.path)}">Forget</button></div>`).join('');
  $('yg-list').innerHTML = v.groups.map((g) => {
    const n = g.games.filter((x) => x.state === 'linked').length, pc = g.name === 'PC games';
    const rows = (pc ? '<p class="muted small">Choose the game\'s program (.exe) in the folder where it is installed.</p>' : '') + g.games.map(ygGame).join('');
    const head = `${esc(g.name)} <span class="muted small">${n} of ${g.games.length} linked</span>`;
    return pc ? `<details data-group="pc"${n || g.games.some((x) => x.files.length) || open.includes('pc') ? ' open' : ''}><summary><h3>${head}</h3></summary>${rows}</details>` : `<h3>${head}</h3>${rows}`;
  }).join('') + (v.other.length ? '<h3>Other files</h3><p class="muted small">Art &amp; Sounds can look into these.</p>' + v.other.map((f) => ygFile(f, null)).join('') : '');
  $('dlg-setup').scrollTop = at;
}
$('su-pane-games').addEventListener('click', async (e) => {
  const b = e.target.closest('[data-yg]');
  if (!b) return;
  const what = b.dataset.yg;
  if (what === 'remove') { await ygDo('unlink', { id: b.dataset.id }); ygSay('The link is removed. The file is still where it was.'); }
  else if (what === 'forget') await ygDo('forget_folder', { folder: b.dataset.folder });
  else if (what === 'link') ygLinkFound();
  else if (what === 'nolink') { $('yg-result').innerHTML = ''; ygSay('Nothing was linked.'); }
  else if (what === 'again') ygSearch(b.dataset.folder);
  else ygChoose(b.dataset.id, (b.closest('[data-game]') || { dataset: {} }).dataset.game);
});
async function ygChoose(replace, game) {   // (a file the player picks; game: the row it was asked for)
  ygSay('Choose the file in the window that opened…');
  const r = await ygDo('link', replace ? { replace } : {});
  if (!r) return;
  if (r.cancelled) { ygSay(''); return; }
  const e = r.linked, names = e.games.map((g) => g.label).join(', ');
  const row = r.groups.flatMap((g) => g.games).find((g) => g.files.some((f) => f.id === e.id));
  const file = row && row.files.find((f) => f.id === e.id);
  if (!e.games.length) ygSay('HoD Tools doesn\'t know this game or version. It is linked under Other files, for Art & Sounds.', true);
  else if (!file.usable) ygSay(`This is ${names}. Nothing in HoD Tools uses this version.` + (row.reads.length ? ` It works with: ${ygWords(row.reads)}.` : ''), true);
  else if (game && row.id !== game) ygSay(`This is ${names}, so it is linked there.`);
  else ygSay(`Linked: ${names}.`);
}
$('yg-add').onclick = () => ygChoose();

// ---------------------------------------------------------------- searching a folder
async function ygSearch(folder) {
  ygSay(folder ? '' : 'Choose the folder in the window that opened…');
  const r = await ygDo('search', folder ? { folder } : {});
  if (!r) return;
  ygSay('');
  if (!r.cancelled) { $('yg-result').innerHTML = ''; ygFollow(); }
}
$('yg-search').onclick = () => ygSearch();
$('yg-stop').onclick = () => { $('yg-stop').disabled = true; ygDo('search_state', { stop: true }); };
async function ygFollow() {
  clearTimeout(YG.timer);
  const r = await ygDo('search_state'), s = r && r.search, on = !!s && s.state === 'running';
  $('yg-run').classList.toggle('hidden', !on);
  $('yg-search').disabled = on;
  if (on) {
    $('yg-now').textContent = `${s.found.length} found · ${s.now || s.folder}`;
    YG.timer = setTimeout(ygFollow, 400);
    return;
  }
  $('yg-stop').disabled = false;
  if (!s) return;
  await ygDo('list');
  ygResult(s);
}
function ygResult(s) {   // (what it found: nothing is linked before the player says so)
  const part = (title, a, open) => (a.length ? `<details${open ? ' open' : ''}><summary>${title} (${a.length})</summary><ul class="small">` +
    a.map((x) => `<li title="${esc(x.path)}">${esc(x.file)}: ${esc(x.text)}</li>`).join('') + '</ul></details>' : '');
  const n = s.found.length, files = (k) => `${k} game file${k === 1 ? '' : 's'}`, ask = n && s.linked === null;
  const head = s.state === 'error' ? 'The search stopped: ' + esc(s.error)
    : s.linked !== null ? `Linked: ${files(s.linked)} from ${esc(s.folder)}`
    : `${s.state === 'stopped' ? 'Stopped. ' : ''}${n ? `Found ${files(n)}` : s.had.length ? 'Nothing new' : 'No games found'} in ${esc(s.folder)}`;
  $('yg-result').innerHTML = `<div class="on-box yg-box"><b>${head}</b>` + (s.cut ? `<p class="small warn">${esc(s.cut)}</p>` : '') +
    (ask ? '<p class="small muted">Nothing is linked yet. Take the tick off what you don\'t want.</p><div class="yg-found">' + s.found.map((x) =>
      `<label class="small" title="${esc(x.path)}"><input type="checkbox" checked data-path="${esc(x.path)}"> ${esc(x.text)} <span class="muted">${esc(x.file)}</span></label>`).join('') +
      '</div><div class="row"><button type="button" class="primary" data-yg="link"></button><button type="button" class="ghost" data-yg="nolink">Link nothing</button></div>' : '') +
    part('Linked already', s.had) + part('Wrong version', s.wrong, true) + part("Can't be read", s.unread, true) + part('Second copies, left out', s.same) + '</div>';
  ygTicks();
}
function ygTicks() {
  const b = $('yg-result').querySelector('[data-yg="link"]');
  if (!b) return;
  const n = $('yg-result').querySelectorAll('input[data-path]:checked').length;
  b.textContent = n === 1 ? 'Link this file' : `Link these ${n} files`;
  b.disabled = !n;
}
$('yg-result').addEventListener('change', ygTicks);
async function ygLinkFound() {
  const paths = [...$('yg-result').querySelectorAll('input[data-path]:checked')].map((i) => i.dataset.path);
  const r = await ygDo('search_link', { paths });
  if (r) ygResult(r.search);
}
document.addEventListener('click', (e) => {   // (a mod's card, and its window of files)
  const b = e.target.closest('[data-yg-open]');
  if (b) { e.stopPropagation(); openSetup('games'); }
}, true);
$('dlg-setup').addEventListener('close', () => { if ($('dlg-hmopts').open) hmResLinked($('dlg-hmopts').dataset.mod); });

// ---------------------------------------------------------------- the notice: once, never over a window, not before OpenHoD is set up
async function ygNotice() {
  if (YG.noticed || !L.state || !L.state.configured || document.hidden || document.querySelector('dialog[open]')) return;
  YG.noticed = true;
  clearInterval(YG.look);
  try {
    if (!(await api('/api/games/notice', {})).due) return;
    $('yg-banner').classList.remove('hidden');
    await api('/api/games/notice', { shown: true });
  } catch (e) { /* (asked again at the next start) */ }
}
YG.look = setInterval(ygNotice, 700);
$('yg-open').onclick = () => { $('yg-banner').classList.add('hidden'); openSetup('games'); };
$('yg-later').onclick = () => $('yg-banner').classList.add('hidden');
