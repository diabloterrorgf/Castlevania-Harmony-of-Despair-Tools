'use strict';
// "Preview in game" on the Enemy Maker's AI page (server: enemymaker.py preview_options / preview_in_game /
// preview_status; rooms: hodlib/aiscenarios.py + hodlib/enemypreview.py). It saves the enemy, installs a small room of
// the chosen layout as the level editor's Play copy (chapter 32: the Play slot) and starts the game into it with fast
// Play and the chosen character (play_chapter.py --character writes it into the lobby; "the one the menus pick" leaves
// the save's own). The character picker (#ai-char: "" or 0-10, play_chapter's numbers) is shared with the page preview.
const GP = { opts: null, busy: false };
const GP_KEY = 'hod.enemymaker.preview';

// (its own fetch: the answer's "code" says a running game, which the page asks about before closing it)
async function gpApi(path, body) {
  const r = await fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}) });
  const j = await r.json().catch(() => ({ error: 'HTTP ' + r.status }));
  if (!r.ok && !j.error) j.error = 'HTTP ' + r.status;
  msRuntime.saw(j.error);
  return j;
}
function gpPrefs() { try { return JSON.parse(localStorage.getItem(GP_KEY) || '{}') || {}; } catch (e) { return {}; } }
function gpKeep() {
  try { localStorage.setItem(GP_KEY, JSON.stringify({ character: $('ai-char').value, layout: $('ai-layout').value, distance: $('ai-distance').value, facing: $('ai-facing').value })); } catch (e) { /* (no storage: fine) */ }
}
async function gpLoad() {
  try { GP.opts = await post('/api/enemylib/preview_options', {}); } catch (err) {
    GP.opts = null; $('ai-game-note').textContent = 'Preview in game is not available: ' + err.message; gpRender(); return;
  }
  const p = gpPrefs(), o = GP.opts;
  $('ai-char').innerHTML = '<option value="">The one the menus pick</option>' + o.characters.map((c) => `<option value="${c.id}" data-pack="${c.pack == null ? '' : c.pack}">${esc(c.name)}</option>`).join('');
  $('ai-layout').innerHTML = o.scenarios.map((s) => `<option value="${esc(s.id)}">${esc(s.name)}</option>`).join('');
  $('ai-char').value = p.character != null && [...$('ai-char').options].some((x) => x.value === String(p.character)) ? String(p.character) : '';
  if (p.layout && o.scenarios.some((s) => s.id === p.layout)) $('ai-layout').value = p.layout;
  $('ai-distance').min = o.distance.min; $('ai-distance').max = o.distance.max;
  $('ai-distance').value = p.distance || o.distance.default;
  if (p.facing === 'away') $('ai-facing').value = 'away';
  gpRender();
  // (the page preview reads these four controls: it hears the values restored here as a change)
  for (const id of ['ai-char', 'ai-layout', 'ai-distance', 'ai-facing']) $(id).dispatchEvent(new Event('change'));
}
function gpScenario() { return GP.opts && GP.opts.scenarios.find((s) => s.id === $('ai-layout').value); }
function gpCharName() {
  const v = $('ai-char').value, c = v !== '' && GP.opts && GP.opts.characters.find((x) => String(x.id) === v);
  return c ? c.name : '';
}
function gpRender() {
  const sc = gpScenario(), busy = typeof emBusy === 'function' ? emBusy() : '';
  if (sc) {
    const ch = gpCharName();
    $('ai-game-note').textContent = (ch ? `Plays as ${ch} (written into the lobby before the stage starts; Play refuses a character whose pack isn't installed).`
      : 'Uses the character the menus pick (the save\'s own).') + ' Uses the Play slot (chapter 32).';
  }
  const b = $('ai-preview-game');
  const stop = typeof luaBlocked === 'function' ? luaBlocked() : '';
  b.disabled = GP.busy || !!busy || !S.cur || !GP.opts || !!stop;
  b.title = stop && !busy ? stop : busy ? 'A module build is running: wait for it'
    : 'Start the game in a small room of this layout with this enemy and your character (saves first; uses the Play slot, chapter 32)';
}
function gpStatus(msg, err) { $('ai-game-status').textContent = msg; $('ai-game-status').classList.toggle('err', !!err); }
function gpRequest() {
  const d = parseInt($('ai-distance').value, 10);
  return { id: S.cur && S.cur.id, character: $('ai-char').value === '' ? null : +$('ai-char').value, layout: $('ai-layout').value,
    distance: Number.isFinite(d) ? d : (GP.opts ? GP.opts.distance.default : 240), facing: $('ai-facing').value };
}
async function gpStart() {
  const e = S.cur, sc = gpScenario();
  if (!e || !sc) return;
  const busy = emBusy();
  if (busy) { gpStatus('A module build is running: preview once it is done', true); return; }
  const ch = gpCharName() || 'the character the menus pick';
  if (!confirm(`Start the game in a "${sc.name}" room with ${e.name}, playing as ${ch}?\n\n` +
      `This uses the Play slot: the level editor's Play copy (chapter 32) is replaced by this room.` +
      (S.dirty ? ' Your changes to this enemy are saved first.' : ''))) { gpStatus('Not started'); return; }
  GP.busy = true; gpRender();
  try {
    if (S.dirty) await save();
    const req = Object.assign(gpRequest(), { id: e.id });   // (another enemy may be picked while it saves)
    gpStatus('Checking…');
    let r = await gpApi('/api/enemylib/preview_in_game', req);
    if (r.code === 'game_running') {
      if (!confirm(`The game is running. Close it and start it again in the preview room?`)) { gpStatus('Not started: the game keeps running'); return; }
      r = await gpApi('/api/enemylib/preview_in_game', Object.assign({}, req, { close_game: true }));
    }
    if (r.error) { gpStatus('Preview in game: ' + r.error, true); return; }
    await gpFollow(e.name, sc.name, ch);
  } catch (err) { gpStatus('Preview in game failed: ' + err.message, true); } finally { GP.busy = false; gpRender(); }
}
// Follows the server's steps, then Play's own status (as the level editor's Play does).
async function gpFollow(name, title, ch) {
  for (let i = 0; i < 500; i++) {
    await new Promise((res) => setTimeout(res, GP.pollMs || 1200));
    const st = await gpApi('/api/enemylib/preview_status', {});
    if (st.error && !('running' in st)) { gpStatus('Preview in game: ' + st.error, true); return; }
    if (st.running || (st.result && !st.play)) { gpStatus(`${(st.steps || []).slice(-1)[0] || 'Starting…'} (${st.seconds || 0} s)`); continue; }
    if (st.error) { gpStatus(st.error, true); return; }
    const res = st.result || {}, warn = (res.warnings || []).join(' '), draft = res.draft ? ` (${res.draft})` : '';
    const play = st.play || {};
    if (play.running) { gpStatus(`${res.replay ? 'Restarting the stage with the room in the running game: switch to the game window.' : 'Starting the game straight into the room (about 11-13 s): leave the game window alone until the stage loads.'}${draft}${warn ? ' ' + warn : ''}`, !!warn); continue; }
    if (play.code === 0) gpStatus(`In the game: ${name} in the "${title}" room, playing as ${ch}.${draft}${warn ? ' ' + warn : ''}`, !!warn);
    else gpStatus(`Play could not start the stage: ${play.last || play.error || (play.stopped ? 'it was stopped' : 'the script stopped')}${draft}`, true);
    return;
  }
  gpStatus('Preview in game: no answer from Play for a long time', true);
}
$('ai-preview-game').onclick = () => gpStart();
for (const id of ['ai-char', 'ai-layout', 'ai-distance', 'ai-facing']) $(id).addEventListener('change', () => { gpKeep(); gpRender(); });
setInterval(gpRender, 1000);   // (a build started or ended, another enemy picked)
gpLoad();
