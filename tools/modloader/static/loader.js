// HoD Mod Loader page: the content packages on the left (a plan: mods are put in package numbers and given a
// chapter, and Install makes it so), the mod list on the right, the chapters and the other DLC below.
'use strict';
const $ = (id) => document.getElementById(id);
document.addEventListener('submit', (e) => e.preventDefault());   // (Enter in a field never closes a dialog)
const esc = (t) => String(t).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
// "made with HoD Level Editor 0.0.2-ALPHA" for a file's stamp ('' for files from before stamps were written).
const madeWith = (s) => (s && (s.tool || s.version) ? 'made with ' + esc([s.tool, s.version].filter(Boolean).join(' ')) : '');
// plan: every list mod that is to be in the game, [{id, package, chapter}]; base: what is installed now,
// {id: [package, chapter]} (what the plan was made from). sel: the plan row selected, selMod: the mod selected.
// Game mods (.hodmod) take no package or chapter: hm is their plan {order: [ids], on: {id: bool}, opts: {id: {...}}},
// hmBase the same as stored, hmView how each would fit with the plan (asked of the loader), selHm the one selected.
const L = { state: null, plan: [], base: {}, sel: null, selMod: null, ctxMod: null, hm: null, hmBase: null, hmView: null, selHm: null };

// (the server's requests that change nothing: modloader.py READ_ONLY_POSTS; any other is this tab's own change, whose
// result the page shows: not the note that a waiting Start was called off by it)
const READ_ONLY = new Set(['/api/games/list', '/api/games/notice', '/api/games/link', '/api/games/unlink', '/api/games/search', '/api/games/search_state', '/api/games/search_link', '/api/games/forget_folder', '/api/games/for_mod',
  '/api/makegame', '/api/forkinstall', '/api/forkinstall/install', '/api/forkinstall/update', '/api/forkinstall/saveconvert', '/api/chaptermusic/set', '/api/launch','/api/state', '/api/window', '/api/gamesettings', '/api/gamesettings/save', '/api/gamesettings/saves', '/api/saves', '/api/saves/clear', '/api/saves/clear_options', '/api/saves/clear_selected', '/api/saves/look',
  '/api/list/current', '/api/list/export', '/api/hodmods/check', '/api/hodmods/resources/status', '/api/browse', '/api/chapter/rom', '/api/chapter/rom_progress', '/api/reveal', '/api/android/zip', '/api/newmod', '/api/newmod/info', '/api/newmod/pack',
  '/api/list/declined', '/api/stores/list', '/api/stores/view', '/api/stores/remove_note', '/api/stores/export',
  '/api/stores/import_plan', '/api/stores/import', '/api/stores/clear', '/api/stores/restore', '/api/stores/delete',
  '/api/stores/prune', '/api/save_backups', '/api/overlay_style', '/api/last_mods', '/api/hodmods/reload',
  '/api/profiles/list', '/api/profiles/save', '/api/profiles/rename', '/api/profiles/duplicate', '/api/profiles/delete',
  '/api/profiles/export', '/api/profiles/import', '/api/modupdates/check']);   // (profiles: their own file; /api/profiles/switch is a change)
async function api(path, body, raw) {
  if (body !== undefined && !READ_ONLY.has(path)) L.ownChange = true;
  const opts = { method: body === undefined ? 'GET' : 'POST', headers: { 'X-HoD-Loader': '1' } };
  if (body !== undefined) {
    if (raw) { opts.body = body; opts.headers['Content-Type'] = 'application/octet-stream'; } else { opts.body = JSON.stringify(body); opts.headers['Content-Type'] = 'application/json'; }
  }
  const r = await fetch(path, opts);
  const j = await r.json().catch(() => ({ error: 'HTTP ' + r.status }));
  if (!r.ok || j.error) { msRuntime.saw(j.error); throw new Error(j.error || 'HTTP ' + r.status); }
  return j;
}
function status(t, err = false) { $('status').textContent = t; $('status').classList.toggle('err', err); }

const editing = () => { const a = document.activeElement; return !!a && ['INPUT', 'SELECT'].includes(a.tagName) && $('pkgs').contains(a); };
async function refresh(quiet) {
  const st = await api('/api/state'), text = JSON.stringify(st);
  if (quiet && (text === L.stateText || L.dragging)) return;   // (the look now and then: only when something changed)
  L.state = st; L.stateText = text;
  if (!L.dormantAt || Date.now() - L.dormantAt > 30000) {   // (what an OpenHoD save keeps for game mods that are off: read-only, offline)
    L.dormantAt = Date.now();
    api('/api/hodmods/dormant').then((d) => {
      const lines = Object.fromEntries((d.mods || []).map((m) => [String(m.uuid).toLowerCase(), m.line]));
      if (JSON.stringify(lines) !== JSON.stringify(L.dormant || {})) { L.dormant = lines; if (L.state) render(); }
    }).catch(() => {});
  }
  if (st.version) $('ver').textContent = st.version;
  if (st.prunes_dlc && !L.pruneShown) { L.pruneShown = true; status('Note: ' + st.prune_note + '.', /can't be written/.test(st.prune_note)); }
  renderLongDlcNames(st);
  renderDlcNames(st);
  renderLoaderNotes(st);
  const emp = ((st.enemy_modules || {}).problems || []).join(' · ');   // (enemy modules next to the game: hodlib/enemyproxy.py)
  if (emp && emp !== L.emShown) { L.emShown = emp; status('Enemy modules: ' + emp, true); }
  // (host libraries in this PC's cache or being built: what Start does, not a problem; hodlib/playerhost.py, cotmkit.py)
  const emn = ((st.enemy_modules || {}).notes || []).join(' · ');
  if (!emp && emn && emn !== L.emNoted) { L.emNoted = emn; status('Note: ' + emn + '.'); }
  if (!emp) L.emShown = '';
  const ln = st.launch || {}, lk = `${ln.time}|${ln.state}|${ln.msg}`;   // starting the game: what the check found
  if (ln.time && lk !== L.launchKey) {
    L.launchKey = lk;
    if (ln.msg) status((ln.alert ? ln.alert + '. ' : '') + 'Game: ' + ln.msg, !!ln.alert || ['error', 'timeout', 'closed'].includes(ln.state));
    else if (L.launchWas === 'waiting' && ((!L.pressed && !L.ownChange) || /starts by itself/.test($('status').textContent))) status('Game: the start that waited for a build was called off by a change: press Start again');
    L.pressed = false; L.ownChange = false;   // (used up by the launch state they changed)
  }
  L.launchWas = ln.state;
  $('btn-wait-cancel').classList.toggle('hidden', ln.state !== 'waiting');   // (a Start waiting for a build: Cancel)
  const ss = st.hodmod_session || {}, sk = JSON.stringify(Object.entries(ss).map(([k, v]) => [k, v.state, v.msg]));
  if (Object.keys(ss).length && sk !== L.sessKey) {   // game mods in the game the loader started
    L.sessKey = sk;
    status('Game mods: ' + Object.entries(ss).map(([k, v]) => `${hmTitle(k)}: ${v.state === 'applied' ? 'in the game' : v.msg}`).join('; '),
      Object.values(ss).some((v) => v.state === 'failed'));
  }
  const is = st.instance_sessions || {};   // (Start Instance 2-6's games: each has its own game mods session)
  const ik = JSON.stringify(Object.entries(is).map(([n, s]) => [n, Object.entries(s).map(([k, v]) => [k, v.state, v.msg])]));
  if (ik !== L.instKey) {
    const was = L.instKey; L.instKey = ik;
    const live = Object.entries(is).filter(([, s]) => Object.values(s).some((v) => v.state !== 'ended'));
    if (was !== undefined && live.length) status(live.map(([n, s]) => `Game mods in instance ${n}: ` + Object.entries(s)
      .map(([k, v]) => `${hmTitle(k)}: ${v.state === 'applied' ? 'in the game' : v.msg}`).join('; ')).join('. '),
      live.some(([, s]) => Object.values(s).some((v) => v.state === 'failed')));
  }
  syncPlan();
  syncHm();
  if (hmChanges().length) hmPreview();
  if (editing()) { renderRest(); L.stale = true; } else render();   // (a chapter being typed keeps its box)
  if (typeof ohSync === 'function') ohSync();   // (openhodplace.js: no OpenHoD set up opens its window)
  showCode();
  renderOverlaps();
  if ($('dlg-profiles').open) renderProfiles();
}

// ---------------------------------------------------------------- the plan
const modOf = (id) => (L.state.mods || []).find((m) => m.id === id);
const titleOf = (id) => (modOf(id) || {}).title || id;
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
function syncPlan() {
  const now = {}, ids = new Set((L.state.mods || []).map((m) => m.id));
  for (const m of L.state.mods || []) if (m.installed) now[m.id] = [m.installed.package, m.installed.chapter];
  L.plan = L.plan.filter((x) => ids.has(x.id));   // (taken out of the list)
  for (const id of new Set([...Object.keys(now), ...Object.keys(L.base)])) {
    if (same(L.base[id], now[id])) continue;
    // Installed or taken out elsewhere meanwhile (the level editor's Install, Delete): the plan takes it as it is now.
    L.plan = L.plan.filter((x) => x.id !== id);
    if (now[id]) L.plan.push({ id, package: now[id][0], chapter: now[id][1] });
  }
  L.base = now;
  // The game changed (an install or a removal elsewhere, a new build of the game): the plan's new chapters with enemy
  // modules are checked again, in plan order, and those that can't run now are taken out (Install would refuse them).
  const sofar = [], gone = [], leaving = leavingFolders(new Set(L.plan.map((x) => x.id)));
  for (const x of L.plan.slice()) {
    const m = modOf(x.id);
    if (L.base[x.id] || !m || !(m.to_build || Object.keys(m.enemy_modules || {}).length)) continue;
    const why = emRefusal(m, sofar.slice(), leaving);
    if (why) { L.plan = L.plan.filter((y) => y !== x); gone.push(`${m.title}: ${why}`); continue; }
    sofar.push(...emEntries(m, m.title));
  }
  if (gone.length) status('Taken out of the plan, as the game changed meanwhile: ' + gone.join('; '), true);
  if (L.sel && !L.plan.some((x) => x.id === L.sel)) L.sel = null;
}
function changes() {
  const out = [], kept = new Set();
  for (const x of L.plan) {
    kept.add(x.id);
    const b = L.base[x.id];
    if (!b) out.push({ kind: 'new', x });
    else if (b[0] !== x.package || b[1] !== x.chapter) out.push({ kind: 'moved', x, b });
    else if (updated(x)) out.push({ kind: 'updated', x });
  }
  for (const id of Object.keys(L.base)) if (!kept.has(id)) out.push({ kind: 'out', id, b: L.base[id] });
  return out;
}
const installedStages = () => (L.state.mods || []).reduce((n, m) => n + (m.installed && L.base[m.id] ? (m.installed.stages ?? 1) : 0), 0);
const changed = (x) => { const b = L.base[x.id]; return !b || b[0] !== x.package || b[1] !== x.chapter; };
// (installed at the numbers planned, but its file was made again since, e.g. by the level editor's Export: Install
// puts the new one in)
const updated = (x) => !!L.base[x.id] && !changed(x) && !!(modOf(x.id) || {}).replaced;
// What the plan cannot move: every package but the list's own installs (they are in the plan).
const fixedRows = () => (L.state.packages || []).filter((r) => !['free', 'kept', 'blocked'].includes(r.kind) && !(r.kind === 'mod' && r.mod_id && L.base[r.mod_id]) &&
  !String(r.what || '').startsWith('editor test chapter'));   // (Play's copy goes when Install needs its number)
const fixedAt = (n) => fixedRows().filter((r) => r.package === n);
const official = (n) => (L.state.official_names || {})[n];
const keptWhy = (n) => official(n) ? `kept for the official DLC (${official(n)})`
  : n === L.state.editor_package ? "kept for the level editor's Play"
  : (L.state.blocked_numbers || []).includes(n) ? `another package already has a stage named stage${String(n).padStart(2, '0')}_00` : '';
const freeNumber = (n, except) => n >= 1 && n <= L.state.max_packages && !keptWhy(n) && !fixedAt(n).length &&
  !L.plan.some((x) => x.package === n && x.id !== except);
function fixedChapters() {   // chapter -> what has it (base game, official DLC, editor levels, mods not in the list)
  const out = {};
  for (const s of L.state.slots || []) {
    for (const e of s.entries) if (!(e.kind === 'mod' && e.mod_id && L.base[e.mod_id])) out[s.chapter] = out[s.chapter] || e.title;
  }
  return out;
}
const topChapter = () => L.state.top_chapter || L.state.max_stages;   // (33-99 with the HoD proxy's chapters feature)
const chapterOk = (c) => Number.isInteger(c) && c > L.state.reserved && c <= topChapter() && c !== L.state.editor_chapter;
function freeChapter(c, except) { return chapterOk(c) && !fixedChapters()[c] && !L.plan.some((x) => x.chapter === c && x.id !== except); }
function firstFreeChapter(prefer, except) {
  if (prefer && freeChapter(prefer, except)) return prefer;
  for (let c = L.state.reserved + 1; c <= topChapter(); c++) if (freeChapter(c, except)) return c;
  return null;
}
function ceFits(m) {   // the packages a level's custom enemies fit (their names), in the order to try them
  const all = L.state.custom_enemy_packages || [];
  if (L.state.custom_enemy_any_name) return all;   // (the game takes any name: each fits)
  return Array.isArray(m.custom_enemy_packages) ? all.filter((n) => m.custom_enemy_packages.includes(n)) : (L.state.custom_enemy_preferred || all);
}
function nextFreePackage(except, customEnemies) {   // numbers online play sees first (17-31, then 1-16), then 32-63 (named), then 64-99
  const safe = L.state.custom_enemy_preferred || L.state.custom_enemy_packages || [];   // (custom enemies take these first)
  if (customEnemies) return customEnemies.find((n) => freeNumber(n, except)) || null;   // (only these hold enemy records)
  const online = L.state.online_packages || 31, order = [];
  for (let n = 17; n <= online; n++) if (!safe.includes(n)) order.push(n);
  for (let n = 1; n < 17; n++) if (!safe.includes(n)) order.push(n);
  order.push(...safe.slice().sort((a, b) => b - a));   // (ordinary levels leave the custom-enemy numbers for last)
  for (let n = online + 1; n <= L.state.max_packages; n++) order.push(n);
  return order.find((n) => freeNumber(n, except)) || null;
}
// What a package number above the game's limits for names (63) and online play (31) means.
const pkgNote = (n) => n > (L.state.named_packages || 63) ? "the game shows no name of its own for packages above " + (L.state.named_packages || 63)
  : !L.state.any_chapters && n > (L.state.online_packages || 31) ? 'online play does not see packages above ' + (L.state.online_packages || 31) : '';
// Everything that stops Install: per plan row (by mod id) and in all.
function problems() {
  const st = L.state, per = {}, all = new Set(), fc = fixedChapters(), byC = {}, byN = {};
  const add = (id, t) => { (per[id] = per[id] || []).push(t); all.add(t); };
  for (const x of L.plan) { (byC[x.chapter] = byC[x.chapter] || []).push(x); (byN[x.package] = byN[x.package] || []).push(x); }
  for (const x of L.plan) {
    const m = modOf(x.id) || {}, t = m.title || x.id, ch = changed(x), c = x.chapter, n = x.package;
    if (!Number.isInteger(c)) add(x.id, `${t}: type the chapter it goes to (${st.reserved + 1}-${topChapter()}, not ${st.editor_chapter})`);
    else {
      if (ch && !chapterOk(c)) add(x.id, `${t}: chapter ${c} cannot be used (${c === st.editor_chapter ? "kept for the level editor's Play" : `mods go to chapters ${st.reserved + 1}-${topChapter()}, not ${st.editor_chapter}`})`);
      if (ch && fc[c] && c !== st.editor_chapter) add(x.id, `${t}: chapter ${c} is taken by ${fc[c]}`);
      if (byC[c].length > 1 && byC[c].some(changed)) add(x.id, `chapter ${c} is given to ${byC[c].map((y) => titleOf(y.id)).join(' and ')}`);
    }
    if (ch && fixedAt(n).length) add(x.id, `${t}: package ${n} is taken by ${fixedAt(n)[0].title}`);
    if (byN[n].length > 1 && byN[n].some(changed)) add(x.id, `package ${n} is given to ${byN[n].map((y) => titleOf(y.id)).join(' and ')}`);
    if (ch && keptWhy(n)) add(x.id, `${t}: package ${n} is ${keptWhy(n)}`);
    if (ch && !(m.ok && m.exists)) add(x.id, `${t}: its file cannot be read, so it cannot be installed or moved`);
    if (ch && m.custom_enemies > 0 && !(st.custom_enemy_packages || []).includes(n)) {
      add(x.id, `${t} has custom enemies, which only packages ${st.custom_enemy_packages_text || ''} can hold`);
    } else if (ch && m.custom_enemies > 0 && !ceFits(m).includes(n)) {
      add(x.id, `${t}: its custom enemies' names have too few letters for package ${n}`);
    }
    // (music and sound banks are found by name: two mods cannot bring the same one; the others are checked on Install)
    for (const y of L.plan) {
      const n2 = modOf(y.id) || {};
      if (y.id < x.id && (ch || changed(y))) {
        const mine = new Set((m.cues || []).concat(m.banks || []).map((v) => v.toLowerCase()));
        const both = (n2.cues || []).concat(n2.banks || []).filter((v) => mine.has(v.toLowerCase()));
        if (both.length) add(x.id, `${t} and ${n2.title} both bring the music ${both[0]} (one at a time can be installed)`);
      }
    }
  }
  const stages = st.stage_count - installedStages() + L.plan.length;
  if (stages > st.max_stages) all.add(`the game's chapter list holds ${st.max_stages} stages: this plan has ${stages}`);
  hmProblems(add);
  return { per, all: [...all] };
}

// ---------------------------------------------------------------- game mods (.hodmod): on or off, in an order
// They change the game while it runs (and some change game files, in this order, top first). They take no package
// number or chapter, so the ones that are on sit at the top of the package list. Install stores the plan.
const hmList = () => L.state.hodmods || [];
const hmOf = (id) => (L.hmView || []).find((m) => m.id === id) || hmList().find((m) => m.id === id);
const hmTitle = (id) => (hmOf(id) || {}).title || id;
const hmOnIds = () => (L.hm ? L.hm.order.filter((id) => L.hm.on[id]) : []);
function hmStored() {
  const ms = hmList().filter((m) => !m.broken);
  return { order: ms.map((m) => m.id), on: Object.fromEntries(ms.map((m) => [m.id, !!m.enabled])),
           opts: Object.fromEntries(ms.map((m) => [m.id, m.chosen || {}])) };
}
function syncHm() {
  const base = hmStored(), pending = L.hm && L.hmBase && !same(L.hm, L.hmBase);
  if (!pending) L.hm = JSON.parse(JSON.stringify(base));
  else {   // (the plan kept; mods added or deleted meanwhile)
    if (same(L.hm.order, L.hmBase.order)) L.hm.order = base.order.slice();   // (this plan doesn't reorder: another tab's order is how it is now)
    L.hm.order = L.hm.order.filter((id) => base.order.includes(id)).concat(base.order.filter((id) => !L.hm.order.includes(id)));
    // (what changed elsewhere meanwhile, another tab's Install, is how it is now: not something this plan asks to undo)
    for (const id of base.order) {
      if (id in L.hmBase.on && base.on[id] !== L.hmBase.on[id]) L.hm.on[id] = base.on[id];
      if (id in L.hmBase.opts && !same(base.opts[id], L.hmBase.opts[id])) L.hm.opts[id] = base.opts[id];
    }
    for (const id of base.order) { if (!(id in L.hm.on)) L.hm.on[id] = base.on[id]; if (!(id in L.hm.opts)) L.hm.opts[id] = base.opts[id]; }
  }
  L.hmBase = base;
  if (L.selHm && !base.order.includes(L.selHm)) L.selHm = null;
  if (!hmChanges().length) L.hmView = null;
}
function hmChanges() {   // what Install would change for the game mods
  if (!L.hm || !L.hmBase) return [];
  const out = [];
  for (const id of L.hm.order) {
    const on = !!L.hm.on[id], was = !!L.hmBase.on[id];
    if (on !== was) out.push({ kind: on ? 'hm-on' : 'hm-off', id });
    else if (on && !same(L.hm.opts[id], L.hmBase.opts[id])) out.push({ kind: 'hm-opts', id });
  }
  const now = hmOnIds(), before = L.hmBase.order.filter((id) => L.hm.on[id]);
  if (now.length > 1 && !same(now, before)) out.push({ kind: 'hm-order' });
  return out;
}
function hmPayload() {
  const changes = {};
  for (const id of L.hm.order) {
    const c = {};
    if (!!L.hm.on[id] !== !!L.hmBase.on[id]) c.enabled = !!L.hm.on[id];
    if (!same(L.hm.opts[id], L.hmBase.opts[id])) c.options = L.hm.opts[id];
    if (Object.keys(c).length) changes[id] = c;
  }
  return { changes, order: L.hm.order };
}
let hmTok = 0;
function hmPreview() {   // how every game mod fits with the plan (an earlier one in the order changes what a later one builds on)
  const tok = ++hmTok;
  if (!hmChanges().length) { L.hmView = null; return; }
  api('/api/hodmods/check', hmPayload()).then((r) => { if (tok === hmTok) { L.hmView = r.hodmods; L.hmLimit = r.script_limit; if (editing()) renderRest(); else render(); } })
    .catch((e) => { if (tok === hmTok) status('Game mods: ' + e.message, true); });
}
function hmChanged() { render(); hmPreview(); }
// The "needs" badges of a game mod: its files from the player's own games, and a library this PC can't build (a player
// module: hodlib/playerhost.py), side by side when both apply.
function needsBadges(m) {
  const files = m.status === 'needs-files' ? `<span class="badge new" title="${esc(m.reason || '')}">needs files</span>` : '';
  const kit = m.needs_kit ? `<span class="badge new" title="${esc(m.needs_kit.why || m.reason || '')}">can't be built here</span>` : '';
  return files + kit;
}
// Why a game mod can't be on, with the way out when it only needs the other game build.
const hmReason = (m) => (m.reason || '') + (/only OpenHoD runs/.test(m.reason || '') ? ". Settings… > Install or update OpenHoD… makes an OpenHoD copy of your game" : '');
function hmSet(id, on) {
  const m = hmOf(id);
  if (!m || m.broken || !L.hm || !!L.hm.on[id] === on) return;
  if (on && m.status === 'needs-files') {   // (first its files from the player's own games: the gear's dialog)
    status(`${m.title} ${m.reason}`, true);
    openHmOptions(id);
    return;
  }
  if (on && m.status === 'needs-clone-building') {   // (it needs a library this PC can't build)
    status(`${m.title} ${m.reason}`, true);
    return;
  }
  if (on) {   // (last of the ones that are on: it builds on them)
    const last = hmOnIds().pop();
    L.hm.order = L.hm.order.filter((x) => x !== id);
    L.hm.order.splice(last ? L.hm.order.indexOf(last) + 1 : 0, 0, id);
  }
  L.hm.on[id] = on;
  const also = [];   // (the mods it needs on, and those they need: planned with it, each under the ones that need it;
  const bring = (x) => {   //  Practice mode brings the Hitbox overlay)
    for (const r of x.requires || []) {
      const n = hmOf(r);
      if (!n || n.broken || L.hm.on[r] || !['compatible', 'potential'].includes(n.status)) continue;
      L.hm.on[r] = true;
      bring(n);
      L.hm.order = L.hm.order.filter((y) => y !== r);
      L.hm.order.splice(L.hm.order.indexOf(id) + 1, 0, r);   // (after its own needs: above them)
      also.push(n.title);
    }
  };
  if (on && m.status !== 'incompatible') bring(m);
  L.selHm = id; L.selMod = null; L.sel = null;
  if (on && m.status === 'incompatible') status(`${m.title} can't be on: ${hmReason(m)}`, true);
  else status(on ? `${[m.title, ...also].join(' and ')} will be turned on when you click Install` : `${m.title} will be turned off when you click Install`);
  hmChanged();
}
function hmMove(id, d) {   // up or down among the ones that are on
  const on = hmOnIds(), i = on.indexOf(id), j = i + d;
  if (i < 0 || j < 0 || j >= on.length) return;
  const a = L.hm.order.indexOf(on[i]), b = L.hm.order.indexOf(on[j]);
  [L.hm.order[a], L.hm.order[b]] = [L.hm.order[b], L.hm.order[a]];
  hmChanged();
}
function hmMoveBefore(id, before) {
  if (id === before) return;
  L.hm.order = L.hm.order.filter((x) => x !== id);
  L.hm.order.splice(L.hm.order.indexOf(before), 0, id);
  hmChanged();
}
function selectHm(id) { L.selHm = id; L.selMod = null; L.sel = null; }
function hmProblems(add) {
  const seen = {}, on = hmOnIds();
  for (const id of on) {
    const m = hmOf(id) || {}, t = m.title || id;
    if (m.status === 'incompatible') add('hm:' + id, `${t} can't be on: ${hmReason(m)}`);
    if (m.status === 'needs-files' || m.status === 'needs-clone-building') add('hm:' + id, `${t} ${m.reason}`);
    for (const x of m.touches || []) { if (seen[x]) add('hm:' + id, `${t} and ${seen[x]} both change ${x}`); else seen[x] = t; }
    for (const r of m.requires || []) if (!on.includes(r)) add('hm:' + id, `${t} needs ${hmTitle(r)} on too`);
    for (const c of m.conflicts || []) if (on.includes(c)) add('hm:' + id, `${t} can't be on together with ${hmTitle(c)}`);
  }
}
const hmSession = (id) => (L.state.hodmod_session || {})[id];
function hmInstBadges(id) {   // the game mod in Start Instance 2-6's games (their own sessions), while they run
  return Object.entries(L.state.instance_sessions || {}).map(([n, s]) => [n, s[id]])
    .filter(([, v]) => v && v.state !== 'ended')
    .map(([n, v]) => `<span class="badge${v.state === 'failed' ? ' bad' : ' mod'}" title="${esc(`Instance ${n}: ${v.msg || ''}`)}">#${n} ${v.state === 'applied' ? 'in the game' : v.state === 'failed' ? 'failed' : 'waiting'}</span>`)
    .join('');
}
function hmBadge(id) {   // a game mod in the package list
  const m = hmOf(id) || {}, was = !!L.hmBase.on[id], s = hmSession(id);
  if (m.status === 'incompatible') return `<span class="badge bad" title="${esc(m.reason || '')}">can't be on</span>`;
  if (m.status === 'needs-files') return `<span class="badges">${needsBadges(m)}</span>`;
  if (m.status === 'needs-clone-building') return needsBadges(m);
  const maybe = m.status === 'potential' ? `<span class="badge new" title="${esc(m.reason || '')}">may not work</span>`
    : m.untested ? `<span class="badge" title="${esc(m.reason || '')}">not tested</span>` : '';
  if (!was) return `<span class="badges">${maybe}<span class="badge new">to turn on</span></span>`;
  if (m.status === 'potential') return maybe;
  const stale = s && s.state === 'applied' && s.options && !same(s.options, L.hmBase.opts[id] || {});
  const st = stale ? `<span class="badge new" title="The running game was started with: ${esc(Object.entries(s.options).map(([k, v]) => `${k} ${v}`).join(', '))}. The saved setting takes effect when the game is next started from the Mod Loader.">restart to change</span>`
    : s && s.state !== 'ended' ? `<span class="badge mod" title="${esc(s.msg || '')}">${s.state === 'applied' ? 'in the game' : s.state === 'failed' ? 'failed' : 'waiting'}</span>`
    // (only when this loader started the running game: then what it put in is known; with no mods on at that start
    // there is no session, but the launch shows it)
    : L.state.game_running && (Object.keys(L.state.hodmod_session || {}).length || (L.state.launch && L.state.launch.state !== 'idle'))
      && (!s || s.state === 'ended')
      ? '<span class="badge new" title="Not in the running game: it goes in when the game is next started from the Mod Loader.">from the next start</span>'
    : '<span class="badge mod">on</span>';
  const inst = hmInstBadges(id);
  return maybe || inst ? `<span class="badges">${maybe}${st}${inst}</span>` : st;
}
function hmOptText(id) {   // a game mod's chosen settings, short (each option's chosen label)
  return ((hmOf(id) || {}).options || []).map((o) => {
    const v = (L.hm.opts[id] || {})[o.id], c = o.choices.find((x) => x.value === v);
    return c ? c.label : v;
  }).join(', ');
}
// flow: the Import's file step (imFiles) {note, listed: the list's options, shown as set, lack: can say "I don't have
// it", pick(how)}: its files only; the options come from the list. Returns false when there is nothing to show.
// The view button beside a game mod's gear: what is inside the .hodmod, read-only (the HoD Mods page, /hodmods; its Edit… link opens the tab for changing a copy).
const HM_VIEW = '<button type="button" class="hm-gear hm-view ghost" data-view title="Look inside this game mod (read-only)">🔍</button>';
function viewHm(id) {   // (linked by the mod's UUID, its identity; the id only when the mod has none)
  const g = hmList().find((x) => x.id === id);
  window.open('/hodmods?ro=1&mod=' + encodeURIComponent((g && g.uuid) || id), '_blank', 'noopener');
}

function openHmOptions(id, flow) {   // the gear's dialog: the files it takes from your own games, then every option
  const m = hmOf(id);
  if (!m || (!(m.options || []).length && !m.resources)) return false;
  const cur = flow ? Object.assign({}, L.hm.opts[id] || {}, flow.listed || {}) : L.hm.opts[id] || {};
  $('ho-title').textContent = `${m.title}: ${flow ? 'files from your own games' : 'settings'}`;
  $('ho-summary').textContent = m.summary || '';
  $('ho-note').hidden = !flow;
  $('ho-note').textContent = flow ? flow.note : '';
  $('ho-lack').classList.toggle('hidden', !(flow && flow.lack));
  $('ho-ok').textContent = flow ? 'Done' : 'OK';
  $('ho-cancel').textContent = flow ? 'Skip for now' : 'Cancel';
  $('dlg-hmopts').dataset.mod = id;
  hmResRender(id, m.resources);
  if (m.resources) hmResLinked(id);
  if (m.resources && m.resources.job && m.resources.job.state === 'running') hmResPoll(id);
  $('ho-options').innerHTML = (m.options || []).map((o, k) => `<fieldset class="ho-opt"${flow ? ' disabled' : ''}><legend>${esc(o.label)}${flow ? ' (as in the list)' : ''}</legend>` +
    o.choices.map((c) => `<label><input type="radio" name="ho-${k}" value="${esc(c.value)}"${cur[o.id] === c.value ? ' checked' : ''}> ` +
      `${esc(c.label)}</label>`).join('') + '</fieldset>').join('');
  if (flow) {
    $('ho-ok').onclick = () => { flow.pick('done'); $('dlg-hmopts').close(); };
    $('ho-lack').onclick = () => { flow.pick('lack'); $('dlg-hmopts').close(); };
    $('ho-cancel').onclick = () => $('dlg-hmopts').close();
    $('dlg-hmopts').showModal();
    return true;
  }
  $('ho-ok').onclick = () => {
    const next = Object.assign({}, cur);
    m.options.forEach((o, k) => {
      const r = $('ho-options').querySelector(`input[name="ho-${k}"]:checked`);
      if (r) next[o.id] = r.value;
    });
    $('dlg-hmopts').close();
    if (m.options.some((o) => next[o.id] !== cur[o.id])) {
      L.hm.opts[id] = next;
      selectHm(id);
      hmChanged();
    }
  };
  $('ho-cancel').onclick = () => $('dlg-hmopts').close();
  $('dlg-hmopts').showModal();
  return true;
}
// The Import's file step for one game mod: its gear's dialog in flow mode; when it closes with the files still being
// taken out, wait for that to end. Resolves 'done', 'lack' (the player hasn't the game) or 'skip'.
function hmFilesStep(id, title, note, lack) {
  return new Promise((resolve) => {
    let how = 'skip';
    const dlg = $('dlg-hmopts');
    const shown = openHmOptions(id, { note, lack, listed: (L.imp.report.plan.hm.opts || {})[id], pick: (h) => { how = h; } });
    if (!shown) { resolve('skip'); return; }
    dlg.addEventListener('close', async () => {
      for (let k = 0; k < 7200; k++) {   // (an hour at most: a disc image read out of a zip on a slow drive)
        let j;
        try { j = await api('/api/hodmods/resources/status', { id }); } catch (e) { break; }
        if (j.unlock && j.unlock.state === 'failed') { status(`${title}: ${j.unlock.error}`, true); break; }
        const unlocking = j.unlock && j.unlock.state === 'running';   // (Steamless and the keys, before the files)
        if (!unlocking && (!j.job || j.job.state !== 'running')) break;
        $('im-msg').textContent = `${title}: ${unlocking ? j.unlock.what : (j.job.what || 'taking the files out of your copy')}…`;
        await new Promise((t) => setTimeout(t, 500));
      }
      $('im-msg').textContent = '';
      resolve(how);
    }, { once: true });
  });
}
// The list's game mods that need files from the player's own games (a ROM or disc they own, never in a mod or a
// list): each one's file step now, the way turning it on by hand asks for them. What still lacks them stays off (never
// half on) and the player is told.
async function imFiles(r) {
  const todo = r.game_mods.filter((g) => g.local && (g.status === 'needs-files' || (g.optional || []).length));
  if (!todo.length) return r;
  L.hmView = null;   // (the plan's view may hold a mod's old state: its gear reads the loader's)
  for (const g of todo) {
    const need = g.status === 'needs-files';
    const note = need
      ? `The list turns on ${g.title}, set as its maker has it. It needs files from your own ${(g.sources || []).join(' and ') || 'games'}, ` +
        'which no mod or list may hold: choose your copy below. If you don\'t have it, press "I don\'t have it": the mod stays off and the rest of the list is set up.'
      : `The list's maker also gave ${g.title} its optional files from their own ${g.optional.join(' and ')}. ` +
        'Choose your copy to have the mod the same as theirs, or skip: it works without them.';
    const how = await hmFilesStep(g.local, g.title, note, need);
    if (need) await api('/api/list/declined', { id: g.local, on: how === 'lack' }).catch((e) => status(e.message, true));
  }
  await refresh(true);
  return L.imp.report = await api('/api/list/check', L.imp.src);
}
// The gear's "files from your own games": each source the mod needs (a disc or ROM you own), its state, and a button
// to choose your copy; the Mod Loader takes the files out (checking each) into the mod's own folder.
function hmResLinked(id) {   // (your linked copies of what the mod needs: Settings > Your games)
  api('/api/games/for_mod', { id }).then((g) => {
    const had = L.resLinked && L.resLinked.id === id ? Object.keys(L.resLinked.linked).length : 0;
    L.resLinked = { id, linked: g.linked };
    const now = hmOf(id);
    if ((had || Object.keys(g.linked).length) && now && $('dlg-hmopts').open && $('dlg-hmopts').dataset.mod === id) hmResRender(id, now.resources);
  }).catch(() => {});
}
function hmResRender(id, r, job) {
  const box = $('ho-res');
  if (!r) { box.innerHTML = ''; box.hidden = true; return; }
  box.hidden = false;
  job = job || r.job;
  const mine = L.resLinked && L.resLinked.id === id ? L.resLinked.linked : {};   // (your linked copies, Settings > Your games: asked once a window)
  const running = !!job && job.state === 'running';
  const rows = r.sources.map((s) => {
    const st = s.state === 'ready' ? `<span class="badge mod">ready</span> <span class="muted small">${esc(s.found || '')}</span>`
      : s.state === 'damaged' ? '<span class="badge bad">damaged: choose it again</span>'
      : s.required ? '<span class="badge new">needed</span>' : '<span class="badge">optional, not chosen</span>';
    const dis = running ? ' disabled' : '';
    const btn = `<button type="button" class="ghost" data-res-pick="${esc(s.id)}" data-kind="${esc(s.kind)}"${dis}>` +
      `${s.state === 'ready' ? 'Choose again…' : 'Choose your copy…'}</button>` +
      (mine[s.id] && s.state !== 'ready' ? ` <button type="button" class="primary" data-res-pick="${esc(s.id)}" data-linked="${esc(mine[s.id].path)}" title="${esc(mine[s.id].path)}"${dis}>Use your linked copy</button> <span class="muted small">${esc(mine[s.id].file)}</span>` : '') +
      (s.state !== 'missing' ? ` <button type="button" class="ghost" data-res-forget="${esc(s.id)}"${dis}>Remove</button>` : '');
    return `<div class="ho-src"><div><b>${esc(s.label)}</b> ${st}</div>` +
      `<div class="muted small">Accepted: ${esc(s.accepts.join(', '))} (${esc(s.extensions.join(' '))})${s.hint ? ' · ' + esc(s.hint) : ''}</div>` +
      `<div>${btn}</div></div>`;
  }).join('');
  const prog = !job ? '' : job.state === 'running' ? `<div class="ho-prog">${esc(job.what)} <button type="button" class="ghost" data-res-cancel>Stop</button></div>`
    : job.state === 'failed' ? `<div class="ho-prog bad">${esc(job.error || 'failed')}</div>`
    : job.state === 'done' ? '<div class="ho-prog">Done: every file checked.</div>' : '';
  box.innerHTML = '<fieldset class="ho-opt"><legend>Files from your own games</legend>' +
    '<p class="muted small">This mod holds none of these games\' files: the Mod Loader takes the few it needs out of your own copy (it is only read) into the mod\'s own folder, and checks each one. They stay until you delete the mod (or press Remove).</p>' +
    rows + (r.sources.some((s) => s.state !== 'ready' && !mine[s.id]) ? '<p class="small"><button type="button" class="ghost" data-yg-open>Your games…</button> Link your games once, and every mod finds them.</p>' : '') + prog + '</fieldset>';
  box.onclick = async (e) => {
    const pick = e.target.closest('[data-res-pick]'), forget = e.target.closest('[data-res-forget]');
    try {
      if (pick) {
        const r2 = pick.dataset.linked ? { path: pick.dataset.linked } : await api('/api/browse', { kind: 'dump:' + pick.dataset.kind });
        if (!r2.path) return;
        let j = await api('/api/hodmods/resources/extract', { id, source: pick.dataset.resPick, path: r2.path });
        if (j.needs === 'steamless') {   // (an Inti Creates game: its keys come from the player's own program)
          const ask = 'To read this game\'s files, the Mod Loader needs keys from your own copy of its program, which ' +
            'Steam ships wrapped (SteamStub). It can use Steamless (atom0s\'s open-source SteamStub remover, ' +
            j.plan.page + ') to unpack a COPY of the program once; your game\'s install is only read.\n\n' +
            j.plan.steps.map((t) => '• ' + t).join('\n') + '\n\nGo ahead?';
          if (!window.confirm(ask)) { status('Nothing was downloaded: without the keys, this game\'s files can\'t be read'); return; }
          j = await api('/api/hodmods/resources/steamless', { id, source: j.source, path: j.path, agreed: true });
          status(j.unlock.what || 'Unpacking a copy of the program…');
        } else hmResRender(id, r, j.job);
        hmResPoll(id);
      } else if (forget) {
        const j = await api('/api/hodmods/resources/forget', { id, source: forget.dataset.resForget });
        hmResRender(id, j.resources);
        refresh(true);
      } else if (e.target.closest('[data-res-cancel]')) {
        await api('/api/hodmods/resources/cancel', { id });
      }
    } catch (err) { status(err.message, true); }
  };
}
function hmResPoll(id, tries = 0) {   // the extraction's progress, until it ends (then the mod list is read again)
  L.resTimers = L.resTimers || {};
  clearTimeout(L.resTimers[id]);
  L.resTimers[id] = setTimeout(async () => {
    let j;
    try { j = await api('/api/hodmods/resources/status', { id }); } catch (err) {
      if (tries < 10) hmResPoll(id, tries + 1); else status(err.message, true);
      return;
    }
    if ($('dlg-hmopts').open && $('dlg-hmopts').dataset.mod === id) hmResRender(id, j.resources, j.job);
    if (j.unlock && j.unlock.state === 'running') { status(j.unlock.what + '…'); hmResPoll(id); return; }
    if (j.unlock && j.unlock.state === 'failed') { status(j.unlock.error, true); return; }
    if (j.job && j.job.state === 'running') hmResPoll(id);
    else {
      await refresh(true);
      const t = (hmOf(id) || {}).title || id;
      if (j.job && j.job.state === 'done') status(`${t}: the files were taken out and checked; the mod can be turned on`);
      else if (j.job && j.job.state === 'failed') status(`${t}: ${j.job.error || 'taking the files out failed'}`, j.job.error !== 'stopped');
    }
  }, 400);
}
// The Survival arena game mod (hodlib/survivalarena.py): Survival plays an installed chapter that is a Survival arena
// (a level with a Survival layer). With several installed, the row's picker saves which (loader_data/survival_arena.json,
// read at each start); arenas that can't be used are listed with why. Not on an OpenHoD whose Survival has the choice in its own
// menus: the mod is in no list there, and survival_arenas is null.
const SA_ID = 'survival-arena';
function saRow() {
  const sa = L.state.survival_arenas;
  if (!sa) return '';
  const all = sa.arenas || [], ok = all.filter((a) => !a.problem);
  const bad = all.filter((a) => a.problem).map((a) => `${a.stage || a.folder}: ${a.problem}`);
  const tip = esc([sa.message].concat(bad).join(' · '));
  if (ok.length < 2 && !(sa.chosen && all.some((a) => a.stage === sa.chosen))) {
    const t = (all.find((a) => a.stage === sa.plays) || {}).title;
    return `<span class="hm-chosen" title="${tip}">${esc(sa.plays ? `plays ${t ? `${t} (${sa.plays})` : sa.plays}` : ok.length ? sa.message : all.length ? 'no usable arena' : 'no arena installed')}${bad.length ? ' ⚠' : ''}</span>`;
  }
  const opt = (a) => `<option value="${esc(a.stage)}"${a.stage === sa.chosen ? ' selected' : ''}${a.problem ? ' disabled' : ''}>${esc((a.title ? `${a.title} (${a.stage})` : a.stage) + (a.problem ? ' (not usable)' : ''))}</option>`;
  return `<select class="sa-pick" data-arena title="${tip}"><option value=""${sa.chosen ? '' : ' selected'}>Pick an arena…</option>${all.filter((a) => a.stage).map(opt).join('')}</select>` +
    (bad.length || !sa.plays ? `<span class="hm-chosen" title="${tip}">${esc(sa.plays ? '⚠' : sa.message)}</span>` : '');
}
async function saPick(stage) {
  try {
    const r = await api('/api/survival_arena', { stage: stage || null });
    L.state.survival_arenas = r.survival_arenas;
    const sa = r.survival_arenas || {};
    status(`Survival arena: ${sa.message || ''}${stage ? ' (from the next start)' : ''}`, !sa.plays && !!stage);
  } catch (e) { status('Survival arena: ' + e.message, true); }
  render();
}
$('pkgs').addEventListener('change', (e) => { const s = e.target.closest('[data-arena]'); if (s) saPick(s.value); });
function hmRows(ol) {
  const on = hmOnIds(), pr = problems().per;
  if (!on.length) return;
  const head = document.createElement('li');
  head.className = 'hm-head';
  head.innerHTML = '<span class="num">◆</span><span class="t">Game mods: no package or chapter. They change the game in this order, top first</span>';
  ol.appendChild(head);
  for (const id of on) {
    const m = hmOf(id) || { title: id }, li = document.createElement('li'), bad = pr['hm:' + id];
    li.className = `hm${L.selHm === id ? ' sel' : ''}${bad ? ' bad' : ''}${!L.hmBase.on[id] || hmChanges().some((c) => c.id === id) ? ' new' : ''}`;
    li.dataset.hm = id; li.draggable = true;
    li.title = (bad ? bad.join('\n') + '\n' : '') + (m.reason || '');
    // (a mod with options gets a gear: its settings open in a dialog; the row shows what is chosen)
    const opts = (m.options || []).length || m.resources ? `<button type="button" class="hm-gear ghost" data-gear title="Settings">⚙</button>` +
      `<span class="hm-chosen" title="${esc(hmOptText(id))}">${esc(hmOptText(id))}</span>` : '';
    li.innerHTML = `<span class="num">◆</span><span class="t">${esc(m.title)}</span><span class="opts">${HM_VIEW}${opts}${id === SA_ID ? saRow() : ''}</span>${hmBadge(id)}`;
    ol.appendChild(li);
  }
}

// ---------------------------------------------------------------- rendering
function render() { L.stale = false; renderPkgs(); renderRest(); cancelWaitOnPlan(); }
// A Start waiting for a build (modloader.py _start_after_build) was pressed for the set as it was: a change planned on
// this page since (not installed yet: Install comes later) calls it off, as the waiting message says.
const planKey = () => JSON.stringify([changes(), hmChanges()]);
function cancelWaitOnPlan() {
  const ln = (L.state || {}).launch || {};
  if (ln.state !== 'waiting' || L.waitCancelled === ln.time) return;
  // (the plan when this wait began: Start's press in this tab, else the plan the page first saw it with, as after a
  // reload or in another tab)
  if (!L.waitBase || L.waitBase.time !== ln.time) {
    L.waitBase = { time: ln.time, key: L.waitPlanKey !== undefined ? L.waitPlanKey : planKey() };
    L.waitPlanKey = undefined;   // (one press's plan: a later wait, from another tab, starts from the plan seen then)
  }
  if (planKey() === L.waitBase.key) return;
  L.waitCancelled = ln.time;
  api('/api/launch/cancel', {}).then(() => refresh(true)).catch(() => { L.waitCancelled = null; });   // (tried again)
}
function renderPkgs() {
  const st = L.state, ol = $('pkgs'), pr = problems().per;
  ol.innerHTML = '';
  if (!st.configured) return;
  hmRows(ol);
  const extra = fixedRows().filter((r) => r.package < 1 || r.package > st.max_packages).map((r) => r.package);
  for (const n of [...Array(st.max_packages).keys()].map((i) => i + 1).concat([...new Set(extra)])) {
    const fixed = fixedAt(n), here = L.plan.filter((x) => x.package === n), shared = fixed.length + here.length > 1;
    for (const r of fixed) {
      const li = document.createElement('li');
      li.className = `fixed ${r.kind}${shared ? ' shared' : ''}`;
      li.dataset.n = n;
      li.innerHTML = `<span class="num">${n}</span><span class="t" title="${esc(r.folder || r.title)}">${esc(r.title)}</span>` +
        `<span class="ch">${esc(r.chapters.join(', '))}</span><span class="badge ${r.kind === 'editor' ? 'editor' : ''}">${esc(r.what === 'chapter' ? 'DLC' : r.what)}</span>`;
      ol.appendChild(li);
    }
    for (const x of here) {
      const m = modOf(x.id) || {}, b = L.base[x.id], li = document.createElement('li'), bad = pr[x.id];
      const kind = !b ? 'new' : changed(x) ? 'moved' : updated(x) ? 'updated' : '';
      li.className = `plan ${kind}${L.sel === x.id ? ' sel' : ''}${bad ? ' bad' : ''}${!kind && keptWhy(n) ? ' warn' : ''}`;
      li.dataset.n = n; li.dataset.id = x.id; li.draggable = true;
      li.title = bad ? bad.join('\n') : '';
      const badge = kind === 'new' ? '<span class="badge new">to install</span>'
        : kind === 'moved' ? `<span class="badge new" title="installed now: package ${b[0]}, chapter ${b[1]}">to move</span>`
        : kind === 'updated' ? '<span class="badge new" title="its file was made again since it was installed">to update</span>'
        : keptWhy(n) ? `<span class="badge" title="package ${n} is ${esc(keptWhy(n))}: move it when you can">kept number</span>`
        : '<span class="badge mod">installed</span>';
      li.innerHTML = `<span class="num">${n}</span><span class="t" title="${esc(m.title || x.id)}">${esc(m.title || x.id)}</span>` +
        `<input type="number" min="${st.reserved + 1}" max="${topChapter()}" value="${Number.isInteger(x.chapter) ? x.chapter : ''}" title="The chapter it goes to (type another one if you like)">${badge}`;
      ol.appendChild(li);
    }
    if (!fixed.length && !here.length && n >= 1 && n <= st.max_packages) {
      const li = document.createElement('li'), why = keptWhy(n);
      li.className = official(n) || n === st.editor_package ? 'kept' : why ? 'blocked' : 'free';
      li.dataset.n = n;
      const editor = n === st.editor_package;   // (its Play copy goes in as this package, as chapter 32)
      const t = official(n) ? `${official(n)} (not installed)` : editor ? `Kept for the level editor's Play (chapter ${st.editor_chapter})` : why ? `free, but ${why}` : 'free';
      li.title = !official(n) && !editor ? pkgNote(n) : '';
      li.innerHTML = `<span class="num">${n}</span><span class="t">${esc(t)}${li.title && n > (st.named_packages || 63) ? ' · no name in game' : ''}</span>` +
        `<span class="ch">${editor ? st.editor_chapter : ''}</span><span>${official(n) ? dlcCode(n) : ''}</span>`;
      ol.appendChild(li);
    }
  }
}
function renderRest() {
  const st = L.state, ch = changes(), pr = problems();
  $('game-state').textContent = st.game_running ? 'game running: close it to install' : 'game closed';
  $('game-state').classList.toggle('on', st.game_running);
  const so = (st.starts_online || {}).mode || 'off';   // (the game's own Online page: a plain Start opens a room by it)
  $('btn-play').textContent = so === 'off' ? '▶ Start the game' : so === 'steam-host' ? '▶ Start the game (online: Steam room)' : '▶ Start the game (online: direct)';
  const used = new Set(fixedRows().map((r) => r.package).concat(L.plan.map((x) => x.package)));
  $('pkg-count').textContent = st.configured ? `${[...used].filter((n) => n >= 1 && n <= st.max_packages).length}${st.any_chapters ? '' : ` of ${st.max_packages}`} numbers used` : '';
  // the problems on the rows (also while a chapter is being typed)
  for (const li of $('pkgs').querySelectorAll('li.plan')) {
    const bad = pr.per[li.dataset.id], x = L.plan.find((y) => y.id === li.dataset.id);
    li.classList.toggle('bad', !!bad);
    li.title = bad ? bad.join('\n') : '';
    if (x) { li.classList.toggle('new', !L.base[x.id]); li.classList.toggle('moved', !!L.base[x.id] && changed(x)); }
  }
  for (const li of $('pkgs').querySelectorAll('li.hm')) {
    const bad = pr.per['hm:' + li.dataset.hm];
    li.classList.toggle('bad', !!bad);
  }
  // what Install will do, and what stops it
  const hc = hmChanges();
  const optText = (id) => (hmOf(id) || { options: [] }).options.map((o) => {
    const v = (L.hm.opts[id] || {})[o.id], c = o.choices.find((x) => x.value === v);
    return `${o.label}: ${c ? c.label : v}`;
  }).join(', ');
  const line = (c) => c.kind === 'new' ? `install ${esc(titleOf(c.x.id))}: package ${c.x.package}, chapter ${c.x.chapter ?? '?'}`
    : c.kind === 'moved' ? `move ${esc(titleOf(c.x.id))}: ` + [c.b[0] !== c.x.package ? `package ${c.b[0]} → ${c.x.package}` : '',
      c.b[1] !== c.x.chapter ? `chapter ${c.b[1]} → ${c.x.chapter ?? '?'}` : ''].filter(Boolean).join(', ')
    : c.kind === 'updated' ? `update ${esc(titleOf(c.x.id))} (its file was made again)`
    : c.kind === 'hm-on' ? `turn on the game mod ${esc(hmTitle(c.id))}` + (((hmOf(c.id) || {}).options || []).length ? ` (${esc(optText(c.id))})` : '')
    : c.kind === 'hm-off' ? `turn off the game mod ${esc(hmTitle(c.id))}`
    : c.kind === 'hm-opts' ? `set ${esc(hmTitle(c.id))}: ${esc(optText(c.id))}`
    : c.kind === 'hm-order' ? `game mods in this order: ${hmOnIds().map((id) => esc(hmTitle(id))).join(', ')}`
    : `take ${esc(titleOf(c.id))} out of the game (it stays in the list)`;
  const all = hc.concat(ch);
  const notes = [...new Set(L.plan.filter((x) => changed(x) && pkgNote(x.package)).map((x) => `${titleOf(x.id)}: package ${x.package}, ${pkgNote(x.package)}`))];
  const snd = soundCheck(), soundNote = snd.html;
  renderSoundBanner(snd);
  renderTimeBanner(timeCheck());
  renderFilesBanner();
  renderScriptsBanner();
  $('plan-note').innerHTML = soundNote + (!all.length && !pr.all.length ? ''
    : (all.length ? `<b>Install will</b><ul>${all.map((c) => `<li>${line(c)}</li>`).join('')}</ul>` : '') +
      (notes.length ? `<div class="muted"><b>Note</b><ul>${notes.map((t) => `<li>${esc(t)}</li>`).join('')}</ul></div>` : '') +
      (pr.all.length ? `<div class="bad"><b>Fix first</b><ul>${pr.all.map((t) => `<li>${esc(t)}</li>`).join('')}</ul></div>` : ''));
  $('btn-apply').disabled = !st.configured || !all.length || pr.all.length > 0 || st.game_running;
  $('btn-apply').title = st.game_running ? 'Close the game first' : pr.all.length ? 'Fix the problems listed below first'
    : all.length ? 'Install, move and take out mods, and turn game mods on and off, as planned'
    : 'Nothing to change: put a mod in a package first, or turn a game mod on (◀ or drag it here)';
  $('btn-undo').disabled = !all.length;
  const inPlan = (id) => L.plan.find((x) => x.id === id);
  const hs = L.selHm && hmOf(L.selHm);
  $('btn-add-plan').disabled = !st.configured || (hs ? !!L.hm.on[L.selHm] || !!hs.broken
    : !L.selMod || !!inPlan(L.selMod) || !(modOf(L.selMod) || {}).ok);
  $('btn-out-plan').disabled = hs ? !L.hm.on[L.selHm] : !(L.sel || (L.selMod && inPlan(L.selMod)));
  $('btn-up').disabled = $('btn-down').disabled = hs ? !L.hm.on[L.selHm] || hmOnIds().length < 2 : !L.sel;
  renderMods(inPlan);
  renderChapters();
  // (a row: number, title, its kind in small type, then the DLC code when one applies - always these four columns)
  $('other').innerHTML = (st.other_dlc || []).map((d) => `<li class="${d.installed ? '' : 'missing'}" title="${esc(d.folder || 'not installed')}">` +
    `<span class="num">${d.package}</span><span class="t">${esc(d.title)}${d.installed ? '' : ' (not installed)'}</span>` +
    `<span class="kind">${esc(d.what)}</span><span class="code">${d.installed ? '' : dlcCode(d.package)}</span></li>`).join('');
  renderMusic();
}
// The game's sound memory with the plan as it stands (st.sound, hodlib/soundbudget.py; the same worst case as its
// estimate()): how far the content in use goes beyond the game's and Konami's DLC's own heaviest track, voices and
// boss voices, against the room the Bigger sound and object memory game mod adds. installed: what is in the game now (the
// installed packages and game mods), not the plan. -> {html, over: more is needed than is free, need: the smallest
// size of the mod that holds it (undefined: none), fixable: the mod can be turned on or set to that size here, on,
// mib, by: what needs it}.
function soundCheck(installed) {
  const st = L.state;
  const S = st.sound, H = installed ? L.hmBase : L.hm;
  if (st.heap_grows) return { html: '<div class="snd-ok"><b>Sound memory</b>: grows by itself on this game build.</div>' };
  if (!S || !S.game || !H) return { html: '' };
  // (every package is held against the references, Konami's too: its own come out as nothing extra, a modified one
  // is caught)
  const plan = installed ? [] : L.plan;
  const inPlan = new Set(plan.map((x) => x.id)), others = [], inGame = new Set(), unread = [];
  const moving = new Set(plan.filter((x) => L.base[x.id] && changed(x)).map((x) => x.id));
  for (const p of S.packages) {
    if (p.kind === 'mod') inGame.add(p.mod_id);
    // (a chapter the plan takes out: only one in this list and installed by it; others stay, as Install keeps them;
    // one the plan moves is installed again from its file: counted from that, below)
    if (!installed && p.kind === 'mod' && p.mod_id && L.base[p.mod_id] && (!inPlan.has(p.mod_id) || moving.has(p.mod_id))) continue;
    if (p.m) others.push(Object.assign({ label: p.title }, p.m));
    else unread.push(p.title);   // (an installed package that could not be read)
  }
  for (const id of inPlan) {   // (to be installed, or installed again)
    if (inGame.has(id) && !moving.has(id)) continue;
    if (S.mods[id]) others.push(Object.assign({ label: titleOf(id) }, S.mods[id]));
    else unread.push(titleOf(id));
  }
  const worst = (parts, n) => {   // (n players on the heaviest character; the heaviest boss bank + level pack's)
    let voice = Math.max(0, ...Object.values(S.game.players)), boss = S.game.boss || 0, enemy = S.game.stage;
    const from = {};
    for (const p of parts) {
      const v = Math.max(0, ...Object.values(p.players));
      if (v > voice) { voice = v; from.voices = p.label; }
      if ((p.boss || 0) > boss) { boss = p.boss; from.boss = p.label; }
      if (p.stage > enemy) { enemy = p.stage; from.enemy = p.label; }
    }
    const bv = [...new Set([from.boss, from.enemy].filter(Boolean))].join(' and ');
    return { players: n * voice, stage: boss + enemy, from: Object.assign({ voices: from.voices }, bv ? { 'boss voices': bv } : {}) };
  };
  const known = worst(S.official ? [S.official] : [], S.players);   // (Konami's DLC's heaviest pieces, owned or not)
  const now = worst(others, S.players);
  const top = others.reduce((a, p) => (p.music > (a ? a.music : 0) ? p : a), null);
  const music = top ? Math.max(0, top.music - S.music_known) : 0;
  // (small differences are within the margin: per bank, so for voices before they count for every player)
  const over = (d, n) => (d > (S.voice_margin || 0) * n ? d : 0);
  const parts = { music, voices: over(now.players - known.players, S.players), 'boss voices': over(now.stage - known.stage, 1) };
  const extra = parts.music + parts.voices + parts['boss voices'];
  const from = Object.assign({}, now.from, top ? { music: top.label } : {});
  // (the mod counts only where it can go in: not while it is incompatible with this game)
  const hm = hmOf('sound-heap'), wanted = !!H.on['sound-heap'];
  // (it can't help where it can't go in, on or off: say so rather than to turn it on)
  const blocked = !!hm && hm.status === 'incompatible', on = wanted && !!hm && !blocked;
  const opt = hm && (hm.options || []).find((o) => o.id === 'size');
  const sizes = opt ? opt.choices.map((c) => +c.value).filter((v) => v > 0) : [];
  const dflt = opt ? +opt.default : S.stock / 1048576;
  const mib = on ? +((H.opts['sound-heap'] || {}).size || dflt) : S.stock / 1048576;
  const room = (mib - S.stock / 1048576) * 1048576;
  // (two decimals where one would round the need and the room to the same number)
  const digits = Math.abs(extra - room) < 1e5 ? 2 : 1;
  const mb = (b) => (b < 1e5 ? Math.max(1, Math.round(b / 1e3)) + ' KB' : (b / 1e6).toFixed(digits) + ' MB');
  // (while the game runs: say so only when the size planned is not the one the running game started with)
  const sess = (st.hodmod_session || {})['sound-heap'];
  const inEffect = sess && sess.state === 'applied' ? on && +((sess.options || {}).size) === mib : !on;
  const when = st.game_running && !inEffect ? ', from the next start' : '';
  const miss = unread.length ? ` (not counted, as they can't be read: ${esc(unread.join(', '))})` : '';
  if (!extra) return { html: `<div class="snd-ok"><b>Sound memory</b> (estimate, ${mib} MiB${when}): nothing in use needs more than the game's own content${miss}.</div>`, on, mib };
  const what = Object.entries(parts).filter(([, b]) => b > 0)
    .map(([k, b]) => `${k} +${mb(b)}` + (from[k] ? `, from ${esc(from[k])}` : '')).join('; ');
  if (extra <= room) {
    return { html: `<div class="snd-ok"><b>Sound memory</b> (estimate, ${mib} MiB${when}): the content in use needs ${mb(extra)} more than ` +
      `the game's own (${what}); ${mb(room)} is free with this size${miss}.</div>`, on, mib };
  }
  const need = sizes.find((v) => extra <= (v - S.stock / 1048576) * 1048576);
  const fix = !hm ? 'no size of sound memory can be set here (the Bigger sound and object memory game mod is not in the loader)'
    : blocked ? "the Bigger sound and object memory game mod can't go in on this game (see it in the mod list)"
    : need === undefined ? 'no size of the Bigger sound and object memory game mod is big enough'
    : on ? `set the Bigger sound and object memory game mod to ${need} MiB or more (its ⚙)`
    : `turn on the Bigger sound and object memory game mod at ${need} MiB or more`;
  const by = [...new Set(Object.keys(parts).filter((k) => parts[k] > 0 && from[k]).map((k) => from[k]))];
  return { html: `<div class="snd-over"><b>Sound memory</b> (estimate, ${mib} MiB${when}): the content in use needs ${mb(extra)} more than ` +
    `the game's own (${what}), but ${room > 0 ? 'only ' + mb(room) : 'nothing'} is free: ${esc(fix)}. Music or voices ` +
    `that don't fit stay silent${miss}.</div>`,
    over: true, need, fixable: !!hm && !blocked && need !== undefined, on, mib, by, fix };
}
// The banner above the panes while the content in use needs more sound memory than is free, with a button that turns
// the Bigger sound and object memory game mod on at the size it needs (or sets it to that size).
// Custom time limit (hodlib/stagetime.py, docs/research/TIME_LIMIT.md): chapters with their own stage time limit need
// the game mod Enhanced Level Editor Features (until 2026-12-06 its own game mod, Custom time limit), which the Mod
// Loader runs while the game runs. installed: the chapters in the game now (not the plan). -> {over: such chapters and
// the mod off, by: their titles, on, fixable: it can be turned on here, blocked: it can't go in on this game, name}.
const TL_ID = 'collision-shapes';
function timeCheck(installed) {
  const H = installed ? L.hmBase : L.hm;
  if (!H || !L.state || partOfGame(TL_ID)) return { over: false, by: [] };
  const ids = installed ? Object.keys(L.base || {}) : L.plan.map((x) => x.id);
  const by = ids.map((id) => modOf(id)).filter((m) => m && m.ok && +m.time_limit > 0).map((m) => m.title || m.id);
  const hm = hmOf(TL_ID), blocked = !!hm && (hm.status === 'incompatible' || !!hm.broken);
  const on = !!H.on[TL_ID] && !!hm && !blocked;
  return { over: by.length > 0 && !on, by, on, fixable: !!hm && !blocked, blocked, name: (hm && hm.title) || 'Enhanced Level Editor Features' };
}
// The banner above the panes while chapters in use have their own time limit and the game mod is off, with a button
// that turns it on.
function renderTimeBanner(t) {
  const b = $('tl-banner');
  b.classList.toggle('hidden', !t.over);
  if (!t.over) { b.innerHTML = ''; return; }
  const many = t.by.length > 1, who = esc(t.by.join(', ')), name = esc(t.name);
  const fix = !hmOf(TL_ID) ? 'the game mod is not in the loader: update the tools'
    : t.blocked ? `${name} can't go in on this game (see it in the mod list)` : `turn on the game mod ${name}`;
  b.innerHTML = `<span class="t">⚠ <b>Time limit:</b> ${who} ${many ? 'have their' : 'has its'} own stage time limit: ${fix}. ` +
    `The game starts only with it on.</span>` +
    (t.fixable ? `<button id="tl-fix" class="primary"${L.state.game_running ? ' disabled title="Close the game first"' : ''}>Turn on ${name}</button>` : '');
  const btn = $('tl-fix');
  if (btn) btn.onclick = () => timeFix();
}
// Turn the game mod that sets time limits on: installed at once when nothing else is planned, else planned with the rest
// (Install). -> 'installed', 'planned', or false (not done).
async function timeFix() {
  const t = timeCheck();
  if (!t.over || !t.fixable || !L.hm || L.state.game_running) {
    if (t.over) status(`Time limit: ${t.blocked ? `${t.name} can't go in on this game` : 'close the game first'}`, true);
    return false;
  }
  const pending = changes().length + hmChanges().filter((x) => x.id !== TL_ID).length;
  hmSet(TL_ID, true);
  if (!L.hm.on[TL_ID]) return false;   // (hmSet said why)
  selectHm(TL_ID); hmChanged();
  if (pending) { status(`${hmTitle(TL_ID)} goes in with the rest of the plan when you click Install`); return 'planned'; }
  return (await runInstall()).ok ? 'installed' : false;
}
// Ask whether to turn it on when chapters in the game have their own time limit: after an Install that put chapters
// in (what: 'installed'), or before a start. -> timeFix()'s answer, or null when nothing was asked or it was declined.
async function timeAsk(what, cancel) {
  if (L.state.game_running) return null;
  const t = timeCheck(true);
  if (!t.over || !t.fixable) return null;
  if (!timeCheck().over) return 'planned';   // (the plan already turns it on: Install puts it in)
  const many = t.by.length > 1;
  if (!confirm(`${t.by.join(', ')} ${what === 'installed' ? '(just installed) ' : ''}${many ? 'have their' : 'has its'} own stage ` +
    `time limit, which only the game mod ${t.name} sets; the game starts only with it on.\n\nTurn ${t.name} on? ` + cancel)) return null;
  return timeFix();
}
// The banner above the panes while game files are still a game mod's version (an older Mod Loader wrote them into the
// game; this one never changes a game file and puts the game's own back by itself when it has a copy): each file with
// the game's own SHA-256 and how to get it back (hodmods.Mods.restore_files).
function renderFilesBanner() {
  const b = $('gf-banner'), notes = (L.state && L.state.game_file_notes) || [];
  b.classList.toggle('hidden', !notes.length);
  if (!notes.length) { b.innerHTML = ''; return; }
  b.innerHTML = `<span class="t">⚠ <b>Game files:</b> ${notes.length === 1 ? '1 game file is' : notes.length + ' game files are'} ` +
    `still a game mod's version, written by an older Mod Loader, and the Mod Loader could not put the game's own back. ` +
    `Game mods that change ${notes.length === 1 ? 'it' : 'them'} can't be on, and the game started from Steam or a shortcut ` +
    `still has ${notes.length === 1 ? 'it' : 'them'}. Put the game's own files back (or install OpenHoD again), ` +
    `then open the Mod Loader again.<ul>${notes.map((n) => `<li>${esc(n)}</li>`).join('')}</ul></span>`;
}
// What the Mod Loader has to tell once (modloader.LOADER_NOTES): a damaged file of its own that was kept and starts empty
// again, a save of the level editor's Play put back. Until OK is pressed; new ones show again.
function renderLoaderNotes(st) {
  const b = $('ln-banner'), notes = (st.loader_notes || []).filter((n) => !(L.notesSeen || []).includes(n));
  b.classList.toggle('hidden', !notes.length);
  b.innerHTML = notes.length ? `<span class="t">⚠ <b>Mod Loader:</b><ul>${notes.map((n) => `<li>${esc(n)}</li>`).join('')}</ul></span><button id="ln-ok" class="ghost">OK</button>` : '';
  if (notes.length) $('ln-ok').onclick = () => { L.notesSeen = (L.notesSeen || []).concat(notes); renderLoaderNotes(st); };
}
// More script mods on than the game runs, with the page's plan (the server's count: modloader.script_limit), or null.
const scriptLimit = () => (L.hmView ? L.hmLimit : (L.state || {}).script_limit) || null;
const scriptLeft = (id) => ((scriptLimit() || {}).left || []).find((x) => !x.level && x.id === id);
// The banner above the panes for it: the first mods that won't run, and all of them in its details.
function renderScriptsBanner() {
  const b = $('sm-banner'), s = scriptLimit();
  b.classList.toggle('hidden', !s);
  if (!s) { b.innerHTML = ''; return; }
  const open = !!b.querySelector('details[open]');
  b.innerHTML = `<span class="t">⚠ <b>Script mods:</b> ${esc(s.text)}<details${open ? ' open' : ''}><summary>Mods that won't run</summary><ul>` +
    s.left.map((x) => `<li>${esc(x.title)}${x.level ? ' (level script)' : ''}: ${esc(x.note)}</li>`).join('') + '</ul></details></span>';
}
function renderSoundBanner(s) {
  const b = $('snd-banner');
  b.classList.toggle('hidden', !s.over);
  if (!s.over) { b.innerHTML = ''; return; }
  const many = s.by.length > 1, who = s.by.length ? esc(s.by.join(', ')) : 'The content in use';
  const name = esc((hmOf('sound-heap') || {}).title || 'Bigger sound and object memory');
  const busy = L.state.game_running;
  b.innerHTML = `<span class="t">⚠ <b>Sound memory:</b> ${who} need${many ? '' : 's'} more sound memory than the game ` +
    `has${s.on ? ` at ${s.mib} MiB` : ''}: ${esc(s.fix)}, or ${many ? 'their' : 'its'} music or voices stay silent.</span>` +
    (s.fixable ? `<button id="snd-fix" class="primary"${busy ? ' disabled title="Close the game first"' : ''}>` +
      `${s.on ? 'Set' : 'Turn on'} ${name} at ${s.need} MiB</button>` : '');
  const btn = $('snd-fix');
  if (btn) btn.onclick = () => soundFix();
}
// Turn the Bigger sound and object memory game mod on at the size the content needs (or set it to that size): installed at once
// when nothing else is planned, else planned with the rest (Install). -> 'installed', 'planned', or false (not done).
async function soundFix() {
  const s = soundCheck();
  const opt = ((hmOf('sound-heap') || {}).options || []).find((o) => o.id === 'size');
  const c = opt && s.over && opt.choices.find((x) => +x.value === s.need);
  if (!s.over || !s.fixable || !c || !L.hm || L.state.game_running) {
    if (s.over) status(`Sound memory: ${s.fix}`, true);   // (the plan as it stands can't be fixed here: said, never silent)
    return false;
  }
  const pending = changes().length + hmChanges().filter((x) => x.id !== 'sound-heap').length;
  if (!L.hm.on['sound-heap']) hmSet('sound-heap', true);
  if (!L.hm.on['sound-heap']) return false;   // (hmSet said why)
  L.hm.opts['sound-heap'] = Object.assign({}, L.hm.opts['sound-heap'] || {}, { size: c.value });
  selectHm('sound-heap'); hmChanged();
  if (pending) { status(`${hmTitle('sound-heap')} at ${s.need} MiB goes in with the rest of the plan when you click Install`); return 'planned'; }
  return (await runInstall()).ok ? 'installed' : false;
}
function renderMusic() {   // music packs: their own list, installed straight away (no chapter, so not in the plan)
  const list = L.state.music_packs || [];
  $('music').innerHTML = list.length ? list.map((m, i) => {
    const n = m.installed ? m.installed.package : '';
    const meta = m.ok ? [`${m.tracks.length} track${m.tracks.length === 1 ? '' : 's'}`, m.author && 'by ' + esc(m.author),
      m.tracks.some((t) => t.codec === 'PCM') ? 'some tracks uncompressed (PCM)' : '',
      m.converted_from ? 'converted from ' + esc(m.converted_from) : '',
      m.installed ? `installed as ${esc(m.installed.folder)}` : 'not installed'].filter(Boolean).join(' · ') +
      (m.installed && m.installed.changed ? ' · <span class="warn" title="The pack was made again (e.g. the loop or volume of its tracks edited in the Music tab and exported again). The game still has the copy installed before: Update puts the new one in.">⚠ changed since it was installed: Update puts the new version in the game</span>' : '')
      : esc(m.error || 'cannot read') + (m.orphan || m.exists ? '' : ' (file missing)');
    const heap = noUuidLines(m) + musicHeapNote(m) + soundtrackNote(m, i) +((m.used_by || []).length ? `<span class="meta">Used by: ${esc(m.used_by.join(', '))}</span>` : '');
    const acts = m.orphan ? `<button class="ghost" data-music="out" data-i="${i}">Take out</button>`
      : (m.installed ? (m.installed.changed ? `<button class="ghost" data-music="in" data-i="${i}" ${m.ok && L.state.configured ? '' : 'disabled'} title="Install the pack's new version in place of the old one">Update</button>` : '') +
        `<button class="ghost" data-music="out" data-i="${i}">Take out</button>`
        : `<button class="ghost" data-music="in" data-i="${i}" ${m.ok && L.state.configured && (!m.soundtrack || m.soundtrack.made) ? '' : 'disabled'}${m.soundtrack && !m.soundtrack.made ? ' title="Make its music from your copy of the game first"' : ''}>Install</button>`) +
        `<button class="ghost" data-music="tracks" data-i="${i}" title="Show the tracks">Tracks</button>` +
        `<button class="ghost" data-music="forget" data-i="${i}" title="Remove from this list (takes it out of the game first)">Remove</button>`;
    const open = L.musicOpen === (m.id || 'o' + n);
    return `<li class="${m.ok || m.orphan ? '' : 'broken'}"><span class="num">${n}</span><span class="t" title="${esc(m.summary || '')}">${esc(m.title)}</span>` +
      `<span class="acts">${acts}</span><span class="meta">${meta}</span>` + heap +
      (open ? `<ol class="tracks">${m.tracks.map((t) => `<li>${esc(t.title)} <span class="muted">(${esc(t.cue)}${t.seconds ? ', ' + Math.round(t.seconds) + ' s' : ''}${t.codec ? ', ' + esc(t.codec) : ''})</span></li>`).join('')}</ol>` : '') + '</li>';
  }).join('') : '<li><span></span><span class="muted small">No music packs yet: add a .hodmusic or an older pack.</span></li>';
}
function soundtrackNote(m, i) {   // a soundtrack pack: its music is made from the player's own copy of the game
  const s = m.soundtrack;
  if (!s) return '';
  const j = s.job, game = esc(s.rom.name);
  if (j && j.state === 'running') {
    if (!L.musicPoll) L.musicPoll = setTimeout(async () => { L.musicPoll = null; await refresh(); }, 1500);
    return `<span class="meta">Making its music from your ${game}: ${esc(j.step)} (${j.done} of ${j.total})…</span>`;
  }
  const again = s.rom_path ? `<button class="ghost" data-music="make" data-i="${i}" title="${esc(s.rom_path)}">Make it from my copy</button>` : '';
  const pick = `<button class="ghost" data-music="pick" data-i="${i}">Choose your copy…</button>`;
  if (s.made) return `<span class="meta">♪ Made from your ${game}` + (s.notes.length ? ` · <span class="warn">⚠ ${esc(s.notes.join('; '))}</span>` : '') + '</span>';
  return `<span class="meta ${j && j.state === 'error' ? 'warn' : ''}">${j && j.state === 'error' ? '⚠ ' + esc(j.error) + ' · ' : ''}` +
    `This pack carries no audio: its music is made from your own ${game} (a ${s.rom.kind === 'nds-rom' ? 'DS ROM' : s.rom.kind === 'gba-rom' ? 'GBA ROM' : 'copy of the game'}, or a .zip of it). ${again}${pick}</span>`;
}
function chapterHeapNote(m) {   // a chapter whose largest music bank needs more sound memory than the stock game has
  if (L.state.heap_grows) return '';   // (the heap grows by itself on this build)
  const need = +m.needs_sound_heap_mib || 16;
  if (need < 0) return '<span class="warn">⚠ its music is too large even for the Bigger sound and object memory game mod: it will not play</span>';
  if (need <= 16) return '';
  const mod = hmOf('sound-heap'), on = !!(L.hm && L.hm.on['sound-heap']) && !!mod && mod.status !== 'incompatible';
  const dflt = (((mod || {}).options || []).find((o) => o.id === 'size') || {}).default || 32;
  const size = on ? +(((L.hm.opts || {})['sound-heap'] || {}).size || dflt) : 16;
  const name = esc((mod && mod.title) || 'Bigger sound and object memory');
  return size >= need ? `<span>✓ needs the game mod ${name} at ${need} MiB or more (on, ${size} MiB)</span>`
    : `<span class="warn" title="Its music is larger than the stock game's sound memory holds: without the game mod it stays silent.">` +
      `⚠ needs the game mod ${name} at ${need} MiB or more${on ? ` (set to ${size} MiB)` : ': turn it on'}</span>`;
}
function musicHeapNote(m) {   // a pack whose largest track needs more sound memory than the stock game has
  const need = m.ok ? +m.needs_sound_heap_mib || 16 : 16;
  if (L.state.heap_grows) return '';   // (the heap grows by itself on a heap-grow build)
  if (need < 0) return '<span class="meta warn">⚠ Its largest tracks are too large even for the Bigger sound and object memory game mod: they do not play in this game</span>';
  if (need <= 16) return '';
  const mod = hmOf('sound-heap'), on = !!(L.hm && L.hm.on['sound-heap']);
  const dflt = (((mod || {}).options || []).find((o) => o.id === 'size') || {}).default || 32;
  const size = on ? +(((L.hm.opts || {})['sound-heap'] || {}).size || dflt) : 16;
  const enough = size >= need;
  const what = mod ? `the game mod ${esc(mod.title || 'Bigger sound and object memory')}` : 'the Bigger sound and object memory game mod';
  return `<span class="meta ${enough ? '' : 'warn'}">${enough ? '✓' : '⚠'} Needs ${what} at ${need} MiB or more` +
    (enough ? ` (it is on, ${size} MiB)` : on ? `: it is set to ${size} MiB, so its largest tracks do not play` : ': turn it on, or its largest tracks do not play') + '</span>';
}
$('music').addEventListener('click', async (e) => {
  const b = e.target.closest('[data-music]');
  if (!b) return;
  const m = (L.state.music_packs || [])[+b.dataset.i];
  if (!m) return;
  const act = b.dataset.music;
  if (act === 'tracks') { const k = m.id || 'o' + (m.installed || {}).package; L.musicOpen = L.musicOpen === k ? null : k; renderMusic(); return; }
  try {
    if (act === 'pick' || act === 'make') {   // (a soundtrack pack: its music from the player's own copy of the game)
      const s = m.soundtrack;
      const path = act === 'make' ? s.rom_path : (await api('/api/browse', { kind: 'dump:' + s.rom.kind })).path;
      if (!path) return;
      await api('/api/music/render', { id: m.id, path });
      status(`Making the music of ${m.title} from your ${s.rom.name}…`);
    } else
    if (act === 'in') {
      status(`${m.installed ? 'Updating' : 'Installing'} ${m.title}…`);
      const r = await api('/api/music/install', { id: m.id });
      status(`Installed ${m.title} as package ${r.result.package}` + (r.result.warnings.length ? ' (' + r.result.warnings.join('; ') + ')' : ''));
    } else if (act === 'out') {
      const users = (m.used_by || []).length ? `\n\nThese installed chapters use its music and would play none: ${m.used_by.join(', ')}.` : '';
      if (!confirm(`Take ${m.title} out of the game? (It stays in the list${m.orphan ? '' : ' and can be installed again'}.)${users}`)) return;
      await api('/api/music/uninstall', { package: m.installed.package });
      status(`Took ${m.title} out of the game`);
    } else if (act === 'forget') {
      if (!confirm(`Remove ${m.title} from the list?${m.installed ? ' It is taken out of the game first.' : ''}` +
        ((m.used_by || []).length && m.installed ? ` These installed chapters use its music and would play none: ${m.used_by.join(', ')}.` : '') +
        (m.converted_from || /[\\/]loader_data[\\/]music[\\/]/.test(m.path || '') ? ' The loader\'s copy of the pack is deleted too (your own files are kept).' : ''))) return;
      await api('/api/music/forget', { id: m.id, delete_file: true });
      status(`Removed ${m.title}`);
    }
  } catch (er) { status(er.message, true); }
  await refresh();
});
// Adds a music pack: call(replace) sends it. A version of a pack the player has is asked about first; -> what to say.
async function addMusic(call) {
  let r = await call(false);
  if (r.ask) {
    const a = r.ask, day = (t) => t ? ` (made ${t})` : '', where = a.installed ? 'in your game' : 'in your list';
    const what = a.order === 'older' ? `This is an OLDER version of "${a.old_title}" than the one ${where}.` :
      a.order === 'newer' ? `This is a newer version of "${a.old_title}", which is ${where}.` :
        `This is another version of "${a.old_title}", which is ${where}. It doesn't say which of the two is newer.`;
    const lost = a.lost.map((t) => `\n\nThe track "${t.title}" is not in it: ${t.users.join(', ')} would play no music there.`).join('');
    if (!confirm(`${what}\n\nYou have: ${a.old_title}${day(a.old)}\nThis file: ${a.title}${day(a.new)}\n\nReplace yours with it? Your settings for the pack stay.${lost}`)) return 'Nothing was changed: you keep the version you have';
    r = await call(true);
  }
  const t = r.music.title;
  if (r.had) return `${t}: you have this version already`;
  if (r.result) return `${t}: the version in the game was replaced` + (r.result.warnings.length ? ' (' + r.result.warnings.join('; ') + ')' : '');
  if (r.replaced) return `${t}: replaced in the list. If the pack is in the game, Update puts the new version there`;
  return `Added the music pack ${t}` + (r.music.converted_from ? ' (converted to a .hodmusic)' : '') + ': Install puts it in the game';
}
$('btn-music-add').onclick = async () => {
  try {
    const { path } = await api('/api/browse', { kind: 'music' });
    if (!path) return;
    status('Adding the music pack…');
    status(await addMusic((replace) => api('/api/music/add', { path, replace })));
  } catch (e) { status(e.message, true); }
  await refresh();
};
$('btn-music-folder').onclick = async () => {
  try {
    const { path } = await api('/api/browse', { kind: 'music-folder' });
    if (!path) return;
    status('Converting the music pack…');
    const r = await api('/api/music/add', { path });
    status(`Added ${r.music.title} (converted to a .hodmusic): Install puts it in the game`);
  } catch (e) { status(e.message, true); }
  await refresh();
};
// A behaviour mod's per-frame budget at the game's last start (hodmods.parse_budget, from the proxy's "budget" lines):
// a bar coloured green < 50%, yellow to 75%, red above; on "over" the owner and the costliest entry as the reason
function budgetMeter(b) {
  const pct = Math.max(0, Math.min(100, b.pct | 0)), who = o => o === 'global' ? 'the shared part' : esc(o || '?');
  const nums = b.lua && b.wasm ? ` (Lua ${b.lua[0].toLocaleString()} of ${b.lua[1].toLocaleString()} instructions, ` +
    `WebAssembly ${b.wasm[0].toLocaleString()} of ${b.wasm[1].toLocaleString()} ops)` : '';
  const text = b.over
    ? `⚠ Turned off at the game's last start: a frame took ${b.over.pct | 0}% of its per-frame budget, for ${who(b.over.owner)}, mostly in "${esc(b.over.top)}".`
    : b.owner ? `Script work at the game's last start: at most ${b.pct | 0}% of a frame's budget, for ${who(b.owner)}, mostly in "${esc(b.top)}"${nums}.`
      + (b.warned ? ' Close to the limit: past 75% it may be turned off.' : '')
    : '';
  return `<span class="meta budget b-${esc(b.level)}" title="Per-frame budget: Lua 1,000,000 instructions, WebAssembly 4,000,000 ops for each player each frame. Over it, the mod is turned off for the rest of that start.">` +
    `<span class="bmeter"><i style="width:${b.over ? 100 : pct}%"></i></span><span class="btext">${text}` +
    (b.capped ? ' (The game stopped logging these figures after 32 KB.)' : '') + '</span></span>';
}
// A game mod's characters in its details (CHARACTER_SLOTS §8 S7): name, its id on this start (12-15, given at every
// start from the characters that are on), and its UUID's short form with a Copy button (UUID_IDENTITY §12 D4).
function charLines(m) {
  return (m.characters || []).map((c) => {
    const name = esc(c.name || c.short);
    const seat = c.seatless ? (c.no_seat ? 'not on this start' : 'on (OpenHoD: no seat needed)')
      : c.seat != null ? `id ${c.seat} on this start` + (c.pin != null ? ' (kept at this id this release)' : '')
      + (c.preferred != null && c.preferred !== c.seat ? ` (it prefers ${c.preferred})` : '')
      : c.bench != null ? `on the bench this start (id ${c.bench}): swap it in on seat ${(c.swap || []).join(' or ')} ` +
        'on the character-select screen'
      : c.no_seat ? 'no seat' : 'gets an id 12-15 when it is on';
    const why = c.seat == null && c.no_seat ? `<span class="meta bad">${c.seatless ? name + ' is not on' : 'No seat for ' + name}: ${esc(c.no_seat)}</span>` : '';
    return `<span class="meta">Character ${name}: ${seat} · <code title="${esc(c.uuid)}">${esc(c.short)}</code> ` +
      `<button type="button" class="ghost small" data-copy="${esc(c.uuid)}" title="Copy its UUID (${esc(c.uuid)})">Copy</button></span>` + why;
  }).join('');
}
// A game mod's host characters in its details (CHARACTER_HOST_DESIGN.md H7): the template it plays on, the official
// DLC that template's module comes from (the player's own copy: the host is built from it on this PC) and the build.
const HOST_STATE = {
  placed: 'its host is in place', cached: 'its host is built on this PC (Start puts it in place)',
  building: 'its host is being built on this PC (a few minutes, once per seat and game version): Start waits for it',
  unbuilt: 'Start builds its host on this PC (a few minutes, once per seat and game version)',
  unknown: 'its host is built on this PC once OpenHoD is chosen in Settings',
};
function hostLines(m) {
  return (m.hosts || []).map((h) => {
    const dlc = h.dlc != null ? `${h.dlc_name ? 'the ' + esc(h.dlc_name) + ' DLC' : 'its DLC'} (package ${esc(String(h.dlc))})` : '';
    const hn = String(h.host || '?');
    const bad = ['no-dlc', 'no-builder', 'broken'].includes(h.state);
    const what = bad ? esc(h.why || "its host can't be built") : esc(HOST_STATE[h.state] || '');
    return `<span class="meta">${esc(h.character || '?')} plays on the ${esc(hn.charAt(0).toUpperCase() + hn.slice(1))} character host` +
      (h.seat != null ? ` (id ${esc(String(h.seat))})` : '') + (dlc ? `: it needs your own copy of ${dlc}` : '') + '.</span>' +
      (what ? `<span class="meta${bad ? ' bad' : ''}">${what.charAt(0).toUpperCase() + what.slice(1)}.</span>` : '');
  }).join('');
}
// The game's last start: a host character's scripts failed, so it played on the host's own moves (CH-2).
function fallbackLine(m) {
  return `<span class="meta warn" title="A character on a host can't leave a running stage: when its mod's scripts fail, it plays on with the host's own moves and the mod's art, and the mod stays off for the rest of that start.">` +
    `⚠ At the game's last start its scripts stopped and its character played on the host's own moves` +
    (m.fallback.why ? ` (${esc(m.fallback.why)})` : '') + '.</span>';
}
// The game's last start: the CPU time guard stopped some of its handlers (and maybe turned it off): Gunner feedback
// 2026-12-06 (players only saw moves stop working)
function stopsLine(m) {
  const s = m.stops;
  const n = s.count === 1 ? 'once' : `${s.count} times`;
  const what = s.count ? `the CPU time guard stopped its scripts ${n}` + (s.last ? ` (last in ${esc(s.last)})` : '') : '';
  const off = s.off ? `it was turned off for the rest of that start (${esc(s.off)})` : '';
  return `<span class="meta warn" title="A behaviour mod's handler may use 20 ms of CPU a call; past it the handler is stopped, and the third stop within 10 seconds turns the mod off until the game starts again. hodmods\\hodproxy.log has the details.">` +
    `⚠ At the game's last start ${what}${what && off ? '; ' : ''}${off}.</span>`;
}
// A chapter or music pack that still loads without a uuid (legacy, user 2026-12-06 "Warn for now"): the
// server's no_uuid notes (identity.no_uuid_note), one line each.
function noUuidLines(x) {
  return (x && x.no_uuid || []).map((n) => `<span class="meta warn no-uuid">⚠ ${esc(n)}</span>`).join('');
}
function renderMods(inPlan) {
  const ul = $('mods');
  ul.innerHTML = '';
  for (const g of hmList()) {   // game mods first: on or off, no package or chapter
    const m = hmOf(g.id) || g, li = document.createElement('li'), on = !!(L.hm && L.hm.on[g.id]), was = !!(L.hmBase && L.hmBase.on[g.id]);
    li.dataset.hm = g.id;
    li.className = 'hm' + (g.broken ? ' broken' : '') + (L.selHm === g.id ? ' sel' : '');
    li.draggable = !g.broken && !on;
    const where = on ? (was ? '<span class="badge mod">on</span>' : '<span class="badge new">to turn on</span>')
      : was ? '<span class="badge new">to turn off</span>' : '<span class="badge">off</span>';
    const fit = g.broken || m.status === 'incompatible' ? `<span class="badge bad" title="${esc(m.reason || '')}">can't be on</span>`
      : m.status === 'needs-files' || m.status === 'needs-clone-building' ? `<span class="badges">${needsBadges(m)}</span>`
      : m.status === 'potential' ? `<span class="badge new" title="${esc(m.reason || '')}">may not work</span>`
      : m.untested ? `<span class="badge" title="${esc(m.reason || '')}">not tested</span>` : '';
    const meta = g.broken ? esc(g.reason || 'cannot read') : ['game mod', g.author && 'by ' + esc(g.author), 'version ' + esc(g.version),
      madeWith(g.made_with), g.builtin ? (g.update ? hmUpdateText(g.update) : 'comes with the tools') : esc(g.file.split(/[\\/]/).pop())].filter(Boolean).join(' · ');
    const open = L.selHm === g.id;   // (the whole description for the selected one)
    const what = g.broken ? '' : (open ? `<span class="meta">${esc(g.summary || '')}</span>` +
      `<span class="meta">Changes: ${esc((m.changes || []).join('; ') || 'nothing for this game')}</span>` +
      matchText(m.match)
      : `<span class="meta clip">${esc(g.summary || '')}</span>`) +
      (g.code ? `<span class="meta warn">⚠ Changes the game's program code while it runs.</span>` : '') +
      (m.needs_start ? '<span class="meta">Start the game from the Mod Loader to play with it. OpenHoD then keeps it for starts from Steam or a shortcut, too (older games don\'t). The level editor\'s Play uses it for that start only.</span>' : '') +
      (open && g.warning ? `<span class="meta warn">${esc(g.warning)}</span>` : '') +
      (open ? charLines(m) + hostLines(m) : '') +
      ((g.backup || []).includes('saves') ? '<span class="meta">Your saves are backed up each time it is turned on.</span>' : '') +
      (m.status && m.status !== 'compatible' ? `<span class="meta ${m.status === 'incompatible' ? 'bad' : 'warn'}">${esc(hmReason(m))}</span>` : '') +
      (m.status === 'needs-files' ? '<span class="meta"><button type="button" class="ghost" data-yg-open title="Settings, Your games: link your ROMs and discs once, for every mod">Your games…</button> Link your own copy there once, then turn the mod on.</span>' : '') +
      ((L.dormant || {})[String(g.uuid).toLowerCase()] ? `<span class="meta">${esc(L.dormant[String(g.uuid).toLowerCase()])}</span>` : '') +
      (m.proxy_note && on ? `<span class="meta warn">⚠ ${esc(m.proxy_note)}</span>` : '') +
      (on && scriptLeft(g.id) ? `<span class="meta warn">⚠ ${esc(scriptLeft(g.id).note)}</span>` : '') +
      (m.budget && on ? budgetMeter(m.budget) : '') +
      (m.fallback && on ? fallbackLine(m) : '') +
      (m.stops && on ? stopsLine(m) : '') +
      updLine(g);
    // (a mod that takes files from the player's own games, or has settings: its gear opens them)
    const gear = !g.broken && (m.resources || (m.options || []).length) ? '<button type="button" class="hm-gear ghost" data-gear title="Settings and files">⚙</button>' : '';
    li.innerHTML = `<span class="title">${esc(g.title || '?')}</span><span>${g.broken ? '' : HM_VIEW}${gear}${fit}${where}</span><span class="meta">${meta}</span>${what}`;
    ul.appendChild(li);
  }
  for (const m of L.state.mods) {
    const li = document.createElement('li'), x = inPlan(m.id), b = L.base[m.id];
    li.dataset.id = m.id;
    li.className = (m.ok ? '' : 'broken') + (L.selMod === m.id ? ' sel' : '');
    li.draggable = !!m.ok && !x;
    const where = x ? (b && !changed(x) ? `<span class="badge mod">chapter ${x.chapter} · package ${x.package}</span>`
      : `<span class="badge new">${b ? 'to move' : 'to install'}: chapter ${x.chapter ?? '?'} · package ${x.package}</span>`)
      : b ? '<span class="badge new">to take out</span>' : '<span class="badge">not installed</span>';
    const meta = m.ok ? [m.author && 'by ' + esc(m.author), m.preferred_chapter ? 'prefers chapter ' + m.preferred_chapter : '', m.music && m.music.length ? m.music.length + ' music track(s)' : '',
                         m.custom_enemies > 0 ? m.custom_enemies + ' custom enem' + (m.custom_enemies > 1 ? 'ies' : 'y') + (m.needs_dlc === false ? ' (base-game enemies: no DLC needed)' : ' (needs every DLC its enemies come from)') : '',
                         emNote(m),
                         proxyNote(m),
                         hodmodNeedNote(m),
                         romNeedNote(m),
                         dlcNeedNote(m),
                         chapterHeapNote(m),
                         madeWith(m.made_with), esc(m.path.split(/[\\/]/).pop())].filter(Boolean).join(' · ')
      : esc(m.error || 'cannot read') + (m.exists ? '' : ' (file missing)');
    li.innerHTML = `<span class="title">${esc(m.title || '?')}</span>${where}<span class="meta">${meta}</span>${m.ok ? romNeedLine(m) + noUuidLines(m) + cmBox(m) : ''}`;
    ul.appendChild(li);
  }
  $('drop-hint').classList.toggle('hidden', L.state.mods.length > 0 || hmList().some((g) => !g.builtin));
}
// Music for an installed chapter above 32 (hodlib/chaptermusic.py): <save folder>/hodmods/_chapters/music.json, which the game
// reads at its start. A pick here counts before the one of the game's own music menu (OpenHoD src/hod/ports/chapter_music.h).
const CM_SLOTS = [['stage', 'Stage'], ['boss', 'Boss'], ['extra', 'Extra']];
function cmLoad() {
  if (L.cmBusy || L.cmFor === L.stateText) return;
  L.cmBusy = true; L.cmFor = L.stateText;
  api('/api/chaptermusic').then((j) => { L.cm = j; }, (e) => status('Chapter music: ' + e.message, true))
    .finally(() => { L.cmBusy = false; render(); });
}
function cmBox(m) {
  const ch = m.installed && m.installed.chapter;
  if (L.selMod !== m.id || !Number.isInteger(ch) || ch <= 32) return '';   // (the selected row's details; 33-99 only: 32 is the save's chapter count, not max_stages, which is 99 with stage-list-99)
  cmLoad();   // (once per change of the page's state: the picks and tracks as they are now)
  const row = L.cm && (L.cm.chapters || []).find((c) => c.chapter === ch);
  if (!row) {
    return `<span class="meta cm-box">Music: ${L.cmBusy ? 'loading the track list…' : 'not available'}</span>`;
  }
  const off = !!L.state.game_running, tracks = L.cm.tracks || [], groups = [...new Set(tracks.map((t) => t.group))];
  const sel = CM_SLOTS.map(([k, label]) => {
    const cur = (row.picks || {})[k] || '', known = !cur || tracks.some((t) => t.cue === cur);
    const opts = `<option value=""${cur ? '' : ' selected'}>Level's own music</option>` +
      (known ? '' : `<option value="${esc(cur)}" selected>${esc(cur)} (no installed track)</option>`) +
      groups.map((g) => `<optgroup label="${esc(g)}">${tracks.filter((t) => t.group === g).map((t) =>
        `<option value="${esc(t.cue)}"${t.cue === cur ? ' selected' : ''}>${esc(t.title)}</option>`).join('')}</optgroup>`).join('');
    return `<label>${label} <select data-cm="${k}" data-ch="${ch}"${off ? ' disabled' : ''}>${opts}</select></label>`;
  }).join(' ');
  return `<span class="meta cm-box" title="Used from the next start of the game. A track you pick here counts before the game's own music menu. With Level's own music, the game's menu decides, if you picked something there.">` +
    `Music: ${sel}${off ? ' <span class="warn">Close the game to change it.</span>' : ''}` +
    `${L.cm.problem ? ` <span class="warn">${esc(L.cm.problem)}</span>` : ''}</span>`;
}
$('mods').addEventListener('change', async (e) => {
  const s = e.target.closest('select[data-cm]');
  if (!s) return;
  const ch = +s.dataset.ch, row = L.cm && L.cm.chapters.find((c) => c.chapter === ch);
  s.disabled = true;
  try {
    const r = await api('/api/chaptermusic/set', { chapter: ch, [s.dataset.cm]: s.value });
    if (row) row.picks = r.picks;
    status(`Chapter ${ch} music saved (from the next start of the game)` + (r.warnings && r.warnings.length ? ': ' + r.warnings.join('; ') : ''), !!(r.warnings && r.warnings.length));
  } catch (err) { status('Chapter music: ' + err.message, true); L.cmFor = null; }
  render();
});
// (2026-12-05) A chapter whose enemies are drawn from the player's own ROM (hodlib/scratch/ownrom.py): which ROM, the copy linked in
// Settings > Your games that Install takes them from, or "Choose your copy…" without one that does (Install refuses until then)
function romNeedLine(m) {
  const needs = m.rom_needs || [];
  if (!needs.length) return '';
  const names = (ns, k) => [...new Set(ns.map((n) => n[k]).filter(Boolean))];
  const miss = needs.filter((n) => !n.ready && !n.linked), linked = needs.filter((n) => !n.ready && n.linked), here = needs.filter((n) => n.ready);
  const lines = [];
  if (here.length && !miss.length && !linked.length) lines.push(`<span class="meta">Its enemies are drawn from your ${esc(names(here, 'label').join(' and '))} (here)</span>`);
  if (linked.length) lines.push(`<span class="meta" title="Linked in Settings, Your games: ${esc(names(linked, 'linked').join(', '))}">Its enemies come from your linked ${esc(names(linked, 'label').join(' and '))}: Install takes them from there</span>`);
  if (!miss.length) return lines.join(' ');
  const why = names(miss, 'why').map((w) => w[0].toUpperCase() + w.slice(1) + '.').join(' ');
  lines.push(`<span class="meta warn">${why ? esc(why) + ' ' : ''}Needs your ${esc([...new Set(miss.map((n) => n.label))].join(' and '))} for ${esc([...new Set(miss.map((n) => n.title))].join(', '))} ` +
    `(never shared: each player's own copy draws them) <button type="button" class="ghost small" data-rom="${esc(m.id)}">Choose your copy…</button></span>`);
  return lines.join(' ');
}
// An Install, with what it takes from the linked copies told while it runs (the server is busy with it: only this is answered)
async function withRomProgress(work) {
  let on = true;
  const t = setInterval(() => api('/api/chapter/rom_progress', {}).then((r) => { if (on && r.now.text) status(r.now.text + '…'); }).catch(() => {}), 500);
  try { return await work; } finally { on = false; clearInterval(t); }
}
document.addEventListener('click', async (ev) => {
  const b = ev.target.closest && ev.target.closest('button[data-rom]');
  if (!b) return;
  ev.stopPropagation();
  b.disabled = true;
  try {
    const r = await api('/api/chapter/rom', { id: b.dataset.rom });
    if (!r.cancelled) status(r.ready ? 'Your copy is ready and linked in Settings, Your games: the chapter can be installed' : `Your copy is linked. This chapter also needs your ${r.next}: choose it too`, !r.ready);
    await refresh();
  } catch (err) { status(err.message, true); } finally { b.disabled = false; }
}, true);
function renderChapters() {   // the chapter list as it will be after Install
  const st = L.state, ol = $('slots');
  ol.innerHTML = '';
  let used = 0;
  const slots = (st.slots || []).slice();   // (and chapters of the plan past the list's end)
  for (const c of [...new Set(L.plan.map((x) => x.chapter))].sort((a, b) => a - b)) if (chapterOk(c) && !slots.some((s) => s.chapter === c)) slots.push({ chapter: c, entries: [] });
  for (const slot of slots) {
    const e = slot.entries.filter((x) => !(x.kind === 'mod' && x.mod_id && L.base[x.mod_id]))
      .concat(L.plan.filter((x) => x.chapter === slot.chapter).map((x) => ({ kind: 'mod', title: titleOf(x.id), planned: changed(x) })));
    if (slot.chapter > st.max_stages && !e.length) continue;   // (33-99: only the ones used or planned)
    used += e.length;
    const k = !e.length ? 'empty' : e.length > 1 ? 'clash' : e[0].kind, li = document.createElement('li');
    li.className = k + (e.some((x) => x.planned) ? ' planned' : '');
    li.dataset.ch = slot.chapter;
    const title = e.length ? e.map((x) => x.title).join(' + ') : 'empty';
    const badge = k === 'mod' ? `<span class="badge ${e[0].planned ? 'new' : 'mod'}">${e[0].planned ? 'after Install' : 'mod'}</span>`
      : k === 'editor' ? '<span class="badge editor">editor level</span>'
      : k === 'base' ? '<span class="badge">base game</span>' : k === 'reserved' ? `${dlcCode(e[0].package)}<span class="badge">DLC</span>`
      : k === 'official' ? '<span class="badge">DLC</span>'
      : k === 'editortest' ? '<span class="badge editor">editor</span>' : k === 'clash' ? '<span class="badge">shared</span>' : '';
    li.innerHTML = `<span class="num">${slot.chapter}</span><span class="t" title="${esc(title)}">${esc(title)}</span>${badge}`;
    ol.appendChild(li);
  }
  $('slot-count').textContent = st.configured ? `${Math.max(used, st.stage_count - installedStages() + L.plan.length)}${st.any_chapters ? '' : ` of ${st.max_stages}`} stages used` : '';
}

// ---------------------------------------------------------------- selection
function selectMod(id) { L.selMod = id; L.selHm = null; L.sel = L.plan.some((x) => x.id === id) ? id : null; }
function selectPlan(id) {   // (without drawing the rows again: a chapter box may be in use)
  L.sel = id; L.selMod = id; L.selHm = null;
  for (const li of $('pkgs').querySelectorAll('li.plan')) li.classList.toggle('sel', li.dataset.id === id);
  renderRest();
}
$('pkgs').addEventListener('click', (e) => {   // a game mod's row; its gear opens its settings
  const h = e.target.closest('li.hm');
  if (!h || e.target.closest('[data-arena]')) return;   // (the arena picker: drawing the row again would close it)
  if (e.target.closest('[data-view]')) { viewHm(h.dataset.hm); return; }
  if (e.target.closest('[data-gear]')) { openHmOptions(h.dataset.hm); return; }
  if (L.selHm !== h.dataset.hm) { selectHm(h.dataset.hm); render(); }
});
$('pkgs').addEventListener('click', (e) => {
  const li = e.target.closest('li.plan');
  if (li && L.sel !== li.dataset.id) selectPlan(li.dataset.id);
});
$('pkgs').addEventListener('focusin', (e) => {
  const li = e.target.closest('li.plan');
  if (li && L.sel !== li.dataset.id) selectPlan(li.dataset.id);
});
$('mods').addEventListener('click', (e) => {
  const h = e.target.closest('li[data-hm]');
  if (!h) return;
  if (e.target.closest('[data-view]')) { viewHm(h.dataset.hm); return; }
  if (e.target.closest('[data-gear]')) { openHmOptions(h.dataset.hm); return; }
  const cp = e.target.closest('[data-copy]');
  if (cp) {   // (a UUID in the details: copied, the selection stays)
    navigator.clipboard.writeText(cp.dataset.copy).then(() => status(`Copied ${cp.dataset.copy}`), () => status(`UUID: ${cp.dataset.copy}`));
    return;
  }
  selectHm(L.selHm === h.dataset.hm ? null : h.dataset.hm);
  render();
});
$('mods').addEventListener('click', (e) => {
  const li = e.target.closest('li[data-id]');
  if (!li || e.target.closest('.cm-box')) return;   // (the Music box's drop-downs: the selection stays)
  if (e.target.closest('[data-rom-pick]')) { romPick(); return; }   // (a chapter's "needs your own ROM": Pick ROM…)
  selectMod(L.selMod === li.dataset.id ? null : li.dataset.id);
  render();
});
// The chapter column: filled in, and anything can be typed (Install waits until no two things share one).
$('pkgs').addEventListener('input', (e) => {
  const li = e.target.closest('li.plan'), x = li && L.plan.find((y) => y.id === li.dataset.id);
  if (!x || e.target.tagName !== 'INPUT') return;
  const v = e.target.value.trim();
  x.chapter = /^\d{1,3}$/.test(v) ? +v : null;
  renderRest();
  cancelWaitOnPlan();
});
$('pkgs').addEventListener('keydown', (e) => { if (e.key === 'Enter' && e.target.tagName === 'INPUT') e.target.blur(); });
$('pkgs').addEventListener('focusout', () => setTimeout(() => { if (L.stale && !editing()) { L.stale = false; render(); } }, 0));

// Enemies made from base-game enemies (data only): they appear only with the HoD proxy (dxgi.dll) next to the game,
// which the loader puts there on Install (hodlib/enemyproxy.py); players online both need it.
// Built-in game mods a chapter needs (needs_hodmods: Extended collision for half and quarter blocks): the game starts
// only with them on.
const NEEDED_HODMODS = new Map([['collision-shapes', 'Enhanced Level Editor Features'], ['hidden-warp', 'Enhanced Level Editor Features'],
                                ['time-limit', 'Enhanced Level Editor Features'], ['music-zones', 'Enhanced Level Editor Features']]);
// (a feature a chapter needs -> the built-in game mod that runs it; "time-limit" and "music-zones" were game mods of their
// own until 2026-12-06, folded into Enhanced Level Editor Features: chapters installed before name them)
const NEED_MOD = { 'hidden-warp': 'collision-shapes', 'time-limit': 'collision-shapes', 'music-zones': 'collision-shapes' };
// (a mod that is part of the game: nothing to turn on, so no need of it is told; the server's built_in_mods, hodlib/builtinmods.py)
const partOfGame = (id) => ((L.state || {}).built_in_mods || []).includes(NEED_MOD[id] || id);
function hodmodNeedNote(m) {
  const seen = new Set();   // (one note per game mod: an old chapter may name it by more than one id)
  return (m.needs_hodmods || []).filter((need) => {
    const id = NEED_MOD[need] || need;
    if (seen.has(id) || partOfGame(id)) return false;
    seen.add(id); return true;
  }).map((need) => {
    const id = NEED_MOD[need] || need;
    const builtin = hmList().find((x) => x.id === id && x.builtin);   // (any of the tools' own game mods can be needed: a game mod's enemies)
    if (!NEEDED_HODMODS.has(need) && !builtin) return `<span class="warn">needs a game mod this Mod Loader does not have (${esc(id)}): update the tools</span>`;
    const mod = builtin || hmOf(id),
      on = !!(L.hm && L.hm.on[id]) && !!mod && mod.builtin && mod.status !== 'incompatible',   // (on, built in, and it fits this game)
      name = esc((mod && mod.title) || NEEDED_HODMODS.get(need));
    const tl = +m.time_limit > 0 ? `${Math.floor(m.time_limit / 60)}:${String(m.time_limit % 60).padStart(2, '0')}` : '';
    const elef = id === 'collision-shapes', extras = [];   // (Enhanced Level Editor Features: what the level uses of it)
    if (elef && tl) extras.push(`its own stage time limit (${tl} instead of 30:00; keep the Mod Loader open while you play)`);
    if (elef && (m.music_zones || []).length) extras.push('music zones');
    const why = elef ? `This level uses the level editor's extras (${extras.length ? extras.join(', ') + ', or ' : ''}half or quarter collision blocks, hidden warp mirrors, boss rules), which only the game mod ${name} runs.`
      : 'This level uses things that come from the game mod ' + name + ' (its enemies or items).';
    return `<span class="${on ? '' : 'warn'}" title="${why} The game starts only with it on (Game mods).">` +
      `${on ? '✓' : '⚠'} needs the game mod ${name}${elef && tl ? ` (time limit ${tl})` : ''}${on ? '' : ': turn it on in Game mods'}</span>`;
  }).join(' · ');
}
// Art of an official DLC (hodlib/gamelinks.py): the chapter only names it, and Install takes it from the player's own DLC.
function dlcNeedNote(m) {
  return (m.needs_game_dlc || []).map((d) => d.have
    ? `<span title="Some of its art comes from this DLC; Install takes it from yours.">✓ uses the ${esc(d.name)} DLC</span>`
    : `<span class="warn" title="Some of its art comes from this DLC, and the chapter does not carry it. Add the DLC to your game first.">⚠ needs the ${esc(d.name)} DLC</span>`).join(' · ');
}
// Tiles or a far background drawn from the player's own GBA / DS ROM (hodlib/romtiles.py): the chapter carries only
// the recipe, and Install draws the art from the ROM the player picks here (one per game, kept in loader_data).
function romNeedNote(m) {
  return (m.needs_roms || []).map((r) => r.have
    ? `<span title="Some of its tiles come from your own ${esc(r.name)} ROM; Install draws them from it.">✓ uses your ${esc(r.name)} ROM</span>`
    : `<span class="warn" title="Some of its tiles come from a ${esc(r.name)} ROM, which the chapter does not carry. Pick your own copy (.gba / .nds, or a .zip of one); Install then draws them from it.">` +
      `⚠ needs your own ${esc(r.name)} ROM <button type="button" class="ghost" data-rom-pick>Pick ROM…</button></span>`).join(' · ');
}
async function romPick() {
  try {
    const p = (await api('/api/browse', { kind: 'romtiles' })).path;
    if (!p) return;
    const r = await api('/api/romtiles/source', { path: p });
    const g = (r.games || []).find((x) => x.game === r.game);
    status(`ROM tiles: ${g ? g.name : r.game} will be read from ${p}`);
    await refresh();
  } catch (e) { status('ROM tiles: ' + e.message, true); }
}
function proxyNote(m) {
  return m.needs_proxy ? `<span class="warn" title="Some of its custom enemies are made from base-game enemies. The game finds them only through the HoD proxy (dxgi.dll), which this loader puts next to the game when you install. Without it those enemies are simply missing. Online, both players need the proxy and this level.">needs the HoD proxy (base-game custom enemies)</span>` : '';
}
// Enemies with code of their own (clones, enemies made from scratch): their libraries are built on this PC, never taken from
// a file (hodlib/levelmodules.py). What a chapter still needs built, with the button that does it.
function emNote(m) {
  const b = m.to_build, out = [];
  if (b) {
    const names = b.names.map(esc).join(', ');
    out.push(b.cannot ? `<span class="warn">Can't be installed here: ${esc(b.cannot)}</span>`
      : `<span class="warn">Its enemies are built on your PC first: ${names}. <button type="button" class="ghost small" data-embuild="${esc(m.id)}">Build enemies</button></span>`);
  } else if (Object.keys(m.enemy_modules || {}).length) out.push('<span title="The libraries of its enemies with code of their own, built on this PC">enemies built</span>');
  if (m.ignored_dlls) out.push(`<span class="muted">${m.ignored_dlls} enemy DLL${m.ignored_dlls === 1 ? '' : 's'} in the file ${m.ignored_dlls === 1 ? 'was' : 'were'} ignored: enemies are built on your own PC</span>`);
  return out.join(' ');
}
document.addEventListener('click', (ev) => {
  const b = ev.target.closest && ev.target.closest('button[data-embuild]');
  if (!b) return;
  ev.stopPropagation();
  emBuild(b.dataset.embuild).catch((err) => status(err.message, true));
}, true);
// Builds what a chapter's enemies lack; true when they are all built.
async function emBuild(id) {
  const title = titleOf(id);
  let st = await api('/api/chapter/build_enemies', { id });
  while (st.running) {
    status(`Building the enemies of ${title}… ${st.seconds} s` + (st.log.length ? ` (${st.log[st.log.length - 1]})` : ''));
    await new Promise((r) => setTimeout(r, 1500));
    st = await api('/api/chapter/build_enemies', {});
  }
  await refresh();
  L.emFailed = st.failed || '';
  if (st.failed) { status(`The enemies of ${title} could not be built: ${st.failed}`, true); return false; }
  status(`The enemies of ${title} are built: it can be installed`);
  return true;
}
// Whether a new chapter's enemies are ready, or built now with the person's yes.
async function emReady(mod) {
  const b = mod.to_build;
  if (!b) return true;
  const names = b.names.join(', ');
  if (b.cannot) { status(`${mod.title} can't be installed here: ${b.cannot}`, true); return false; }
  if (!confirm(`${mod.title} has enemies that are built on your own PC first: ${names}. ${b.again ? b.again + ' ' : ''}This takes a few minutes each. Build them now?`)) return false;
  try { return await emBuild(mod.id); } catch (err) { status(err.message, true); return false; }
}
// ---- Start while an installed chapter's enemies aren't built for this game (modloader.NeedsEnemies): asked, never just refused.
const neCan = (c, failed) => !!(c.id && c.build && !c.build.cannot && !failed[c.id]);   // (it can be built and installed again)
// The dialog -> 'build', 'without' or null. chapters: the server's needs_enemies; failed: {id: why} of this press.
function neAsk(chapters, failed) {
  const can = chapters.filter((c) => neCan(c, failed)), many = chapters.length > 1;
  const rest = chapters.filter((c) => !can.includes(c)), some = can.length && rest.length;
  $('ne-title').textContent = many ? `${chapters.length} chapters can't be played yet` : `${chapters[0].title} can't be played yet`;
  $('ne-text').textContent = `${many ? 'They have' : 'It has'} enemies that aren't built for this game, and the game would stop there. ` +
    (chapters.some((c) => (c.build || {}).again) ? chapters.find((c) => (c.build || {}).again).build.again + ' ' : '') +
    'The game can start once they are built, or without ' + (many ? 'these chapters.' : 'this chapter.');
  $('ne-list').innerHTML = chapters.map((c) => {
    const names = ((c.build || {}).names || []).map(esc).join(', ');
    const line = !can.includes(c) ? `can't be made ready here: ${esc(failed[c.id] || (c.build || {}).cannot || (c.id ? c.why : 'it is not from a file in your list'))}`
      : names ? `builds ${names}` : 'its enemies are built: it is only put in again';
    return `<li><b>${esc(c.title)}</b>${c.chapter ? ` (chapter ${Number(c.chapter)})` : ''}: ${line}</li>`;
  }).join('');
  const outs = !some ? '' : `Build and start leaves out ${rest.map((c) => c.title).join(', ')}, which can't be made ready here. `;
  $('ne-note').textContent = (can.length ? 'Building takes a few minutes for each enemy. ' : '') + outs +
    'A chapter left out is taken out of the game and stays in your list, so you can put it back later. Playing online, everyone needs the same chapters.';
  $('ne-build').classList.toggle('hidden', !can.length);
  $('ne-without').textContent = many ? 'Start without these chapters' : 'Start without this chapter';
  const dlg = $('dlg-needs');
  return new Promise((done) => {
    let how = null;
    const pick = (h) => () => { how = h; dlg.close(); };
    $('ne-build').onclick = pick('build'); $('ne-without').onclick = pick('without'); $('ne-cancel').onclick = pick(null);
    dlg.onclose = () => { dlg.onclose = null; done(how); };   // (Escape: as Cancel)
    dlg.showModal();
  });
}
async function neOut(c) {
  status(`Taking ${c.title} out of the game…`);
  await api(c.kind === 'editor' ? '/api/uninstall_editor' : '/api/uninstall', { package: c.package, folder: c.folder, keep: c.kind === 'editor' ? 'try' : 'must' });
}
// The page's Start: the server's answer once the game starts, or null when it wasn't started (the status line says why).
// start: how this start is asked for (Start itself, or the Online window's choice).
async function neLaunch(start) {
  const failed = {}, out = [], notes = [];
  for (;;) {
    L.waitPlanKey = planKey();   // (a Start that waits for a build is called off only by a change planned after this)
    const r = await start();
    if (!r.needs_enemies) {
      if (out.length) notes.unshift(`${out.join(', ')} ${out.length > 1 ? 'are' : 'is'} out of the game (still in your list)`);
      return Object.assign(r, { notes });
    }
    const chapters = r.needs_enemies, how = await neAsk(chapters, failed);
    if (!how) { status('The game was not started' + (out.length ? `. ${out.join(', ')}: taken out of the game (still in your list)` : '')); return null; }
    for (const c of chapters) {
      if (how === 'without' || !neCan(c, failed)) { await neOut(c); out.push(c.title); continue; }
      try {
        if (c.build.names.length && !await emBuild(c.id)) { failed[c.id] = L.emFailed || 'the build failed'; continue; }
        status(`Putting ${c.title} in again…`);
        const x = await withRomProgress(api('/api/install', { id: c.id, chapter: c.chapter }));   // (the installed copy holds the old library)
        notes.push(...((x.result || {}).warnings || []));
        failed[c.id] = 'it was built and put in again, and the game still can\'t run it: ' + c.why;   // (asked about only if it comes back)
      } catch (e) { failed[c.id] = e.message; }
    }
    await refresh();
  }
}
// Why a chapter's enemy modules cannot run in this game ('' when they can): no build for its recomp, an older clone
// layout, a guest address an installed chapter's module of another name uses, or the same enemy installed from a
// build for another address (one module per name loads). The level editor's Play copy never counts: it is a test
// and loses such clashes. A module that runs at any address (relocatable, OpenHoD) clashes with none: its install gives
// it another name where it needs one. Same rules as modloader.module_refusal and hodlib/enemyproxy.py plan().
// extra: the modules of other new chapters in the same plan ({name, image_base, package, relocatable}); skip: package folders the
// same change takes out.
function emEntries(mod, label) {
  const prof = (L.state.enemy_modules || {}).profile;
  return (((mod && mod.enemy_modules) || {})[prof] || []).map((m) => ({ name: String(m.name || ''), image_base: String(m.image_base || ''), package: label, relocatable: m.relocatable === true }));
}
// The folders of installed loader chapters a plan without them takes out (planIds: the ids the plan keeps).
function leavingFolders(planIds) {
  return (L.state.packages || []).filter((r) => r.kind === 'mod' && r.mod_id && L.base[r.mod_id] && !planIds.has(r.mod_id)).map((r) => r.folder);
}
function emRefusal(mod, extra = [], skip = []) {
  const st = L.state.enemy_modules || {}, prof = st.profile, mine = (mod.enemy_modules || {})[prof];
  if (!prof) return '';
  if (mod.to_build && mod.to_build.cannot) return mod.to_build.cannot;
  if (mod.to_build) return `its enemies must be built on this PC first (${mod.to_build.names.join(', ')}): press Build enemies on its card`;
  if (!mine || !mine.length) return '';
  const num = (x) => /^(0[xX])?[0-9A-Fa-f]{1,8}$/.test(String(x || '')) ? parseInt(String(x), 16) : NaN;
  for (const m of mine) {
    const any = m.relocatable === true;
    if (m.layout !== (any && prof === 'hodfork' ? st.any_layout : st.layout)) return `its enemy module ${m.name || m.file} was built by another version of the tools: build it again`;
    const at = num(m.image_base), nm = String(m.name || '').toLowerCase();
    if (!Number.isFinite(at) || !nm) return `its enemy module ${m.name || m.file} is damaged: build it again`;
    if (any && nm.startsWith('dll_')) {
      if (!st.any_address) return `its enemy module ${m.name} needs a newer OpenHoD: update the game`;
      continue;
    }
    for (const i of (st.present || st.installed || []).concat(extra)) {
      if (i.play || skip.includes(i.package)) continue;
      const same = String(i.name).toLowerCase() === nm, iat = num(i.image_base);
      if (iat === at && !same && !any && !i.relocatable) return `its enemy ${m.name} needs the guest address ${m.image_base}, which ${i.name} (${i.package}) uses: take that one out first`;
      if (same && iat !== at) return `its enemy ${m.name} is also installed in ${i.package}, built for another guest address (${i.image_base}): only one module per enemy can load, so take that one out first, or install both from the same build`;
    }
  }
  return '';
}
// ---------------------------------------------------------------- planning (nothing is installed until Install)
async function putInPlan(mod, n) {
  if (!mod) return;
  if (L.plan.some((x) => x.id === mod.id)) { selectMod(mod.id); render(); return; }
  if (!L.base[mod.id] && mod.to_build) {
    if (!await emReady(mod)) return;
    mod = (L.state.mods || []).find((m) => m.id === mod.id);
    if (!mod || L.plan.some((x) => x.id === mod.id)) return;
  }
  const em = Object.keys(mod.enemy_modules || {});
  if (em.length && !L.base[mod.id]) {   // (its enemies must be able to run here, or their stage stops the game)
    const others = L.plan.filter((x) => !L.base[x.id]).flatMap((x) => {   // (other new chapters of this plan)
      const om = (L.state.mods || []).find((m) => m.id === x.id);
      return emEntries(om, om ? om.title : x.id);
    });
    const why = emRefusal(mod, others, leavingFolders(new Set(L.plan.map((x) => x.id).concat([mod.id]))));
    if (why) { status(`${mod.title} cannot be installed here: ${why}`, true); return; }
  }
  const b = L.base[mod.id];   // (taken out earlier in this plan: back where it was, when that is still free)
  if (!b && !(mod.ok && mod.exists)) { status(`${mod.title}: its file cannot be read`, true); return; }
  const ce = mod.custom_enemies > 0, ceOk = ce ? ceFits(mod) : null, fits = (x) => !ce || ceOk.includes(x);
  const pkg = n && fits(n) && freeNumber(n, mod.id) ? n : b && fits(b[0]) && freeNumber(b[0], mod.id) ? b[0] : nextFreePackage(mod.id, ceOk);
  if (!pkg) {
    status(ce ? `${mod.title} has custom enemies, which only packages ${L.state.custom_enemy_packages_text || ''} can hold, and none is free`
      : `No free package number is left (1-${L.state.max_packages})`, true);
    return;
  }
  const ch = b && freeChapter(b[1], mod.id) ? b[1] : firstFreeChapter(mod.preferred_chapter, mod.id);
  L.plan.push({ id: mod.id, package: pkg, chapter: ch });
  selectMod(mod.id);
  status(`${mod.title}: package ${pkg}, chapter ${ch || '?'} (move it with ▲ ▼, type another chapter if you like, then Install)`);
  render();
}
function takeOutOfPlan(id) {
  if (!L.plan.some((x) => x.id === id)) return;
  L.plan = L.plan.filter((x) => x.id !== id);
  if (L.sel === id) L.sel = null;
  status(L.base[id] ? `${titleOf(id)} will be taken out of the game when you click Install (it stays in the list)` : `${titleOf(id)} is out of the plan`);
  render();
}
function moveTo(x, n) {   // to a free number, or swapping with the mod there
  const other = L.plan.find((y) => y.package === n && y.id !== x.id);
  if (other) other.package = x.package;
  x.package = n;
}
function moveSel(d) {
  const x = L.plan.find((y) => y.id === L.sel);
  if (!x) return;
  for (let n = x.package + d; n >= 1 && n <= L.state.max_packages; n += d) {
    if (fixedAt(n).length) continue;
    if (L.plan.some((y) => y.package === n) || freeNumber(n, x.id)) { moveTo(x, n); break; }
  }
  render();
  const li = $('pkgs').querySelector(`li.plan[data-id="${CSS.escape(x.id)}"]`);
  if (li) li.scrollIntoView({ block: 'nearest' });
}
$('btn-add-plan').onclick = () => (L.selHm ? hmSet(L.selHm, true) : putInPlan(modOf(L.selMod)));
$('btn-out-plan').onclick = () => (L.selHm ? hmSet(L.selHm, false) : takeOutOfPlan(L.sel || L.selMod));
$('btn-up').onclick = () => (L.selHm ? hmMove(L.selHm, -1) : moveSel(-1));
$('btn-down').onclick = () => (L.selHm ? hmMove(L.selHm, 1) : moveSel(1));
document.addEventListener('keydown', (e) => {
  const hm = L.selHm && L.hm && L.hm.on[L.selHm];
  if (!(L.sel || hm) || document.querySelector('dialog[open]') || ['INPUT', 'SELECT', 'TEXTAREA'].includes(e.target.tagName)) return;
  if (e.key === 'ArrowUp' || e.key === 'ArrowDown') {
    e.preventDefault();
    const d = e.key === 'ArrowUp' ? -1 : 1;
    if (hm) hmMove(L.selHm, d); else moveSel(d);
  }
});
$('btn-undo').onclick = () => {
  L.plan = []; L.base = {}; L.sel = null; L.hm = null; L.hmBase = null; L.hmView = null; hmTok++;
  syncPlan(); syncHm(); render(); status('Changes undone');
};
// Install: the plan made so. -> {ok, msg} (ok: it ran and nothing failed).
async function runInstall() {
  if (L.installing) return { ok: false };   // (one Install at a time: a second click while the first asks or runs)
  L.installing = true;
  let r;
  try { r = await installNow(); } finally { L.installing = false; }
  // (chapters went in whose music or voices need more sound memory than is free: asked, so it is never missed)
  if (r.ok && r.chapters) await soundAsk('installed', 'Cancel leaves it as it is.');
  // (chapters went in with their own time limit while the game mod that sets it is off: asked too)
  if (r.ok && r.chapters) await timeAsk('installed', 'Cancel leaves it off.');
  return r;
}
// Ask whether to turn the Bigger sound and object memory game mod on (or set its size) when the content in the game needs it:
// after an Install that put chapters in (what: 'installed'), or before a start. -> soundFix()'s answer, or null when
// nothing was asked or it was declined.
async function soundAsk(what, cancel) {
  if (L.state.game_running) return null;   // (the mod can't be set while the game runs: the banner says so)
  const s = soundCheck(true);
  if (!s.over || !s.fixable) return null;
  if (!soundCheck().over) return 'planned';   // (the plan already holds it: Install puts it in)
  const many = s.by.length > 1, who = s.by.length ? s.by.join(', ') : 'The content in the game';
  const name = hmTitle('sound-heap');
  if (!confirm(`${who} ${what === 'installed' ? '(just installed) ' : ''}need${many ? '' : 's'} more sound memory ` +
    `than the game has${s.on ? ` at ${s.mib} MiB` : ''}: without the game mod ${name} at ${s.need} MiB or more, ` +
    `${many ? 'their' : 'its'} music or voices stay silent.\n\n${s.on ? `Set ${name} to ${s.need} MiB` : `Turn ${name} on at ${s.need} MiB`}? ` +
    cancel)) return null;
  return soundFix();
}
async function installNow() {
  if ((changes().length || hmChanges().length) && ((L.state || {}).launch || {}).state === 'waiting') {
    await api('/api/launch/cancel', {}).catch(() => {});   // (a waiting Start called off before Install's questions; its
    await refresh(true).catch(() => {});                    // note shown now, so Install's own result is last)
  }
  const ch = changes(), hc = hmChanges(), outs = ch.filter((c) => c.kind === 'out').map((c) => titleOf(c.id)), pr = problems().all;
  if (!ch.length && !hc.length) return { ok: true, msg: 'Nothing to change' };
  if (pr.length) { status('Install waits: ' + pr.join('; '), true); return { ok: false }; }
  // Mods that change the game's program code, carry a warning or back up the saves: said first, then asked.
  const warned = hc.filter((c) => c.kind === 'hm-on').map((c) => hmOf(c.id) || { title: c.id })
    .filter((m) => m.code || m.warning || m.grants_items || (m.backup || []).includes('saves'));
  const why = (m) => [m.warning,
    m.code && "It changes the game's program code while it runs: a mistake in a mod like this can make the game crash or misbehave.",
    m.grants_items && 'This mod can add or remove items in your save.',
    (m.backup || []).includes('saves') && "Your saves are backed up first (in the Mod Loader's folder: loader_data, save_backups)."]
    .filter(Boolean).map((t) => '• ' + t).join('\n');
  if (warned.length && !confirm(warned.map((m) => `${m.title}:\n${why(m)}`).join('\n\n') +
    `\n\nTurn ${warned.length > 1 ? 'them' : 'it'} on?`)) {   // (declined: said, never silent)
    status(`Nothing was installed: ${warned.map((m) => m.title).join(', ')} not turned on (your planned changes are kept)`);
    return { ok: false };
  }
  if (outs.length && !confirm(`Take ${outs.join(', ')} out of the game? (${outs.length > 1 ? 'They stay' : 'It stays'} in the mod list.)`)) {
    status(`Nothing was installed: ${outs.join(', ')} not taken out (your planned changes are kept)`);
    return { ok: false };
  }
  $('btn-apply').disabled = true;
  status('Installing…');
  const done = [], warn = [];
  let ok = true, msg = '';
  try {
    if (hc.length) {   // game mods first: no package or chapter, so nothing the chapters depend on
      const r = await api('/api/hodmods/apply', hmPayload());
      const on = hc.filter((c) => c.kind === 'hm-on').length, off = hc.filter((c) => c.kind === 'hm-off').length;
      done.push(['game mods: ' + [on && `${on} turned on`, off && `${off} turned off`, hc.some((c) => c.kind === 'hm-opts') && 'options set',
        hc.some((c) => c.kind === 'hm-order') && 'order set'].filter(Boolean).join(', ')]);
      warn.push(...(r.notes || []));
      L.hm = null; L.hmBase = null; L.hmView = null; hmTok++;
    }
    if (ch.length) {
      const r = await withRomProgress(api('/api/apply', { mods: L.plan.map((x) => ({ id: x.id, package: x.package, chapter: x.chapter })), base: L.base }));
      done.push(...r.result.done);
      warn.push(...(r.result.warnings || []));
      L.plan = []; L.base = {};   // (the plan starts again from what is installed now)
    }
    msg = 'Done: ' + (done.join('; ') || 'nothing to change') + (warn.length ? '. Note: ' + warn.join(' ') : '');
    status(msg, warn.length > 0);
  } catch (e) { ok = false; msg = 'Install failed: ' + e.message; status(msg, true); }   // (what did go in is taken into the plan by refresh)
  L.stateText = null;
  try { await refresh(); } finally { render(); }
  return { ok, msg, chapters: ok && ch.length > 0, warn: warn.length > 0 };
}
$('btn-apply').onclick = () => runInstall();
window.addEventListener('beforeunload', (e) => { if (L.state && (changes().length || hmChanges().length)) { e.preventDefault(); e.returnValue = ''; } });
// What closing HoD Tools would cost (it asks the page): 'dirty' (changes not installed yet), 'playing' (the game runs with
// game mods this loader puts in at each stage start: they stop when it closes), or ''.
function closeQuestion() {
  if (!L.state) return '';
  if (changes().length || hmChanges().length) return 'dirty';
  const ss = L.state.hodmod_session || {};
  const all = Object.values(ss).concat(...Object.values(L.state.instance_sessions || {}).map((s) => Object.values(s)));
  return L.state.game_running && all.some((v) => v.state === 'waiting'
      || (v.state === 'applied' && (v.needs_loader !== false || v.checking)))
    ? 'playing' : '';
}

// Drag a mod from the list to a package (or anywhere on the left: the next free one), a planned mod to another
// number (onto a mod: they swap) or back to the list (out of the plan).
const MOD = 'text/x-hod-mod', PLAN = 'text/x-hod-plan', HM = 'text/x-hod-gamemod', HMROW = 'text/x-hod-gamemod-row';
const dragKind = (e) => [...e.dataTransfer.types].find((t) => t === MOD || t === PLAN || t === HM || t === HMROW);
const clearDrop = () => document.querySelectorAll('#pkgs li.drop').forEach((x) => x.classList.remove('drop'));
$('mods').addEventListener('dragstart', (e) => {
  const h = e.target.closest('li[data-hm]');
  if (h) {
    if (h.draggable !== true) { e.preventDefault(); return; }
    e.dataTransfer.setData(HM, h.dataset.hm);
    e.dataTransfer.effectAllowed = 'move';
    return;
  }
  const li = e.target.closest('li[data-id]');
  if (!li || li.draggable !== true) { e.preventDefault(); return; }
  e.dataTransfer.setData(MOD, li.dataset.id);
  e.dataTransfer.effectAllowed = 'move';
});
$('pkgs').addEventListener('dragstart', (e) => {
  const h = e.target.closest('li.hm');
  if (h) {
    if (e.target.tagName === 'SELECT') { e.preventDefault(); return; }
    e.dataTransfer.setData(HMROW, h.dataset.hm);
    e.dataTransfer.effectAllowed = 'move';
    return;
  }
  const li = e.target.closest('li.plan');
  if (!li || e.target.tagName === 'INPUT') { e.preventDefault(); return; }
  e.dataTransfer.setData(PLAN, li.dataset.id);
  e.dataTransfer.effectAllowed = 'move';
});
$('pkgs-pane').addEventListener('dragover', (e) => {
  const k = dragKind(e);
  if (!k) return;
  const li = e.target.closest('#pkgs li');
  clearDrop();
  if (k === HM) { e.preventDefault(); return; }
  if (k === HMROW) { if (li && li.classList.contains('hm')) { e.preventDefault(); li.classList.add('drop'); } return; }
  if (k === MOD) { e.preventDefault(); if (li && li.classList.contains('free')) li.classList.add('drop'); return; }
  if (li && (li.classList.contains('free') || li.classList.contains('plan'))) { e.preventDefault(); li.classList.add('drop'); }
});
$('pkgs-pane').addEventListener('drop', (e) => {
  const k = dragKind(e), li = e.target.closest('#pkgs li');
  clearDrop();
  if (!k) return;
  e.preventDefault();
  const id = e.dataTransfer.getData(k), n = li ? +li.dataset.n : null;
  if (k === HM) { hmSet(id, true); return; }
  if (k === HMROW) { if (li && li.classList.contains('hm')) hmMoveBefore(id, li.dataset.hm); return; }
  if (k === MOD) { putInPlan(modOf(id), li && li.classList.contains('free') ? n : null); return; }
  const x = L.plan.find((y) => y.id === id);
  if (x && n && n !== x.package && (li.classList.contains('free') || li.classList.contains('plan'))) { moveTo(x, n); L.sel = x.id; L.selMod = x.id; render(); }
});
$('mods-pane').addEventListener('dragover', (e) => { if ([PLAN, HMROW].includes(dragKind(e))) e.preventDefault(); });
$('mods-pane').addEventListener('drop', (e) => {
  const k = dragKind(e);
  if (k === HMROW) { e.preventDefault(); hmSet(e.dataTransfer.getData(HMROW), false); return; }
  if (k !== PLAN) return;
  e.preventDefault();
  takeOutOfPlan(e.dataTransfer.getData(PLAN));
});
document.addEventListener('dragstart', (e) => { if (!e.defaultPrevented) L.dragging = true; });
document.addEventListener('dragend', () => { L.dragging = false; clearDrop(); });
document.addEventListener('drop', () => { L.dragging = false; }, true);   // (a drop redraws the rows: their dragend never comes)

// ---------------------------------------------------------------- adding mods (drop files, or pick them)
let dragDepth = 0;
const hasFiles = (e) => e.dataTransfer && [...e.dataTransfer.types].includes('Files');
document.addEventListener('dragenter', (e) => { if (hasFiles(e)) { dragDepth++; $('mods-pane').classList.add('dragging'); } });
document.addEventListener('dragleave', (e) => { if (hasFiles(e) && --dragDepth <= 0) { dragDepth = 0; $('mods-pane').classList.remove('dragging'); } });
// A .hodchapter that is a newer export of an installed one (the same level, another file: a browser saves a second
// download as "name (1)"): asked whether it takes that entry's place, so Install updates the chapter where it is.
async function offerReplace(r, name) {
  const o = r && r.older;
  if (!o || !r.mod) return false;
  if (!confirm(`${name} is a newer export of ${o.title}, which is installed as chapter ${o.chapter} (package ${o.package}).\n\n` +
    'Use it for that chapter instead? Install then puts it in at the same chapter and package. (Cancel keeps both in the list.)')) return false;
  const x = await api('/api/mods/replace', { id: r.mod.id, old: o.id });
  selectMod(x.mod.id);
  status(`${o.title} now uses ${name}: Install updates chapter ${o.chapter} (it shows "to update" when the file differs)`);
  return true;
}
document.addEventListener('dragover', (e) => { if (hasFiles(e)) e.preventDefault(); });
document.addEventListener('drop', async (e) => {
  if (!hasFiles(e)) return;
  e.preventDefault();
  dragDepth = 0; $('mods-pane').classList.remove('dragging');
  const all = [...e.dataTransfer.files], lists = all.filter((f) => /\.hodlist$/i.test(f.name));
  const files = all.filter((f) => !/\.hodlist$/i.test(f.name));
  for (const f of files) {
    const game = /\.hodmod$/i.test(f.name);
    if (!/\.(hodmod|hodchapter|hodlist)$/i.test(f.name)) {   // a music pack (.hodmusic; older ones: a zip, or a file often with no extension)
      status(`Adding ${f.name}…`);
      try {
        status(await addMusic((replace) => api('/api/music/upload?name=' + encodeURIComponent(f.name) + (replace ? '&replace=1' : ''), f, true)));
      } catch (er) { status(`${f.name}: ${er.message}`, true); }
      continue;
    }
    if (!game && !/\.hodchapter$/i.test(f.name)) { status(`${f.name}: the loader takes .hodchapter, .hodmod, .hodmusic and .hodlist files`, true); continue; }
    status(`Adding ${f.name}…`);
    try {
      const r = await api((game ? '/api/hodmods/upload?name=' : '/api/mods/upload?name=') + encodeURIComponent(f.name), f, true);
      if (game) {
        const nw = r.hodmod.name_warnings || [];   // (hod.* names this engine doesn't have: luanames.py)
        const note = nw.length ? ` · Note: ${nw.length} hod.* name${nw.length > 1 ? 's' : ''} its scripts use ${nw.length > 1 ? 'are' : 'is'} not in this HoD Tools' engine (a typo, or a newer engine's call), e.g. ${nw[0]}` : '';
        selectHm(r.hodmod.id); status((r.hodmod.update ? `Added an update of ${r.hodmod.title}, which comes with the tools (used while it is newer than the tools' own; right-click it to remove the update)` : `Added the game mod ${r.hodmod.title} (off until you turn it on)`) + note, !!note);
      }
      else if (!(await offerReplace(r, f.name))) { selectMod(r.mod.id); status(`Added ${r.mod.title}`); }
    } catch (er) { status(`${f.name}: ${er.message}`, true); }
  }
  await refresh();
  if (lists.length) await importFrom(null, lists[0]);   // (one list at a time)
  else if (files.length && L.imp && $('dlg-import').open) recheckImport();   // (the files a list lacked: found by their hashes)
});
$('btn-add').onclick = async () => {
  try {
    const { path } = await api('/api/browse', { kind: 'mod' });
    if (!path) return;
    if (/\.hodlist$/i.test(path)) { await importFrom({ path }); return; }
    const r = await api('/api/mods/add', { path });
    if (r.hodmod) { selectHm(r.hodmod.id); status(`Added the game mod ${r.hodmod.title} (off until you turn it on)`); }
    else if (!(await offerReplace(r, path.split(/[\\/]/).pop()))) { selectMod(r.mod.id); status(`Added ${r.mod.title}`); }
  } catch (e) { status(e.message, true); }
  await refresh();
};

// ---------------------------------------------------------------- New mod... (T-loader-new-mod-button)
// A working mod skeleton in a folder the player picks (modloader.py new_mod: hodlib/modnew.py, as `hodtools new`); the
// server opens the new folder in Explorer. Nothing of the game or the page's plan changes.
$('btn-newmod').onclick = async () => {
  try {
    const info = await api('/api/newmod/info', {});
    const sel = $('nm-kind');
    if (!sel.options.length) for (const k of info.kinds) sel.add(new Option(`${k.id}: ${k.label}`, k.id));
    if (!$('nm-folder').value) $('nm-folder').value = info.folder;
    $('nm-msg').textContent = ''; $('nm-msg').classList.remove('err');
    if (!$('nm-mod').value) $('nm-mod').value = nmLast();
    $('dlg-newmod').showModal();
    $('nm-name').focus();
  } catch (e) { status(e.message, true); }
};
// The folder of the mod made or packed last (kept in the browser), offered again the next time.
const nmLast = (p) => { try { if (p) localStorage.setItem('hod-newmod-last', p); return localStorage.getItem('hod-newmod-last') || ''; } catch (e) { return p || ''; } };
$('nm-mod-browse').onclick = async () => {
  try {
    const { path } = await api('/api/browse', { kind: 'newmod-pack', initial: $('nm-mod').value });
    if (path) $('nm-mod').value = path;
  } catch (e) { $('nm-msg').textContent = e.message; $('nm-msg').classList.add('err'); }
};
$('nm-pack').onclick = async () => {
  const msg = $('nm-msg');
  msg.classList.remove('err');
  msg.textContent = 'Packing…';
  $('nm-pack').disabled = true;
  try {
    const r = await api('/api/newmod/pack', { folder: $('nm-mod').value.trim() });
    const a = await api('/api/mods/add', { path: r.path });
    nmLast($('nm-mod').value.trim());
    await refresh();
    selectHm(a.hodmod.id); render();
    const on = (hmOf(a.hodmod.id) || {}).on;
    msg.textContent = `Added ${a.hodmod.title}. ` + (on ? 'It is on: the next start uses it.' : 'To play with it: close this, press ◀, then Install.') +
      (r.notes.length ? ' Note: ' + r.notes.join('; ') : '');
    status(`Added the game mod ${a.hodmod.title}` + (on ? '' : ' (off until you turn it on)'));
  } catch (e) { msg.textContent = 'Not added: ' + e.message; msg.classList.add('err'); }
  finally { $('nm-pack').disabled = false; }
};
$('nm-browse').onclick = async () => {
  try {
    const { path } = await api('/api/browse', { kind: 'newmod-folder', initial: $('nm-folder').value });
    if (path) $('nm-folder').value = path;
  } catch (e) { $('nm-msg').textContent = e.message; $('nm-msg').classList.add('err'); }
};
$('nm-make').onclick = async () => {
  const msg = $('nm-msg');
  msg.classList.remove('err');
  msg.textContent = 'Making it…';
  try {
    const r = await api('/api/newmod', { kind: $('nm-kind').value, name: $('nm-name').value.trim(),
                                         title: $('nm-title').value.trim(), folder: $('nm-folder').value.trim() });
    msg.textContent = `Made ${r.path} (opened in Explorer). Change its files, then press Pack and add. Its README.md has the rest.`;
    $('nm-mod').value = nmLast(r.path);
    $('nm-name').value = ''; $('nm-title').value = '';
    status(`New mod made in ${r.path}`);
  } catch (e) { msg.textContent = e.message; msg.classList.add('err'); }
};
$('nm-close').onclick = () => $('dlg-newmod').close();

// ---------------------------------------------------------------- right-click menu
function closeMenu() { $('ctx').classList.add('hidden'); }
function resetMenu() { L.ctxMod = null; L.ctxEditors = null; L.ctxPlan = null; L.ctxHm = null; }
document.addEventListener('click', closeMenu);
window.addEventListener('blur', closeMenu);
function openMenu(e, items) {
  e.preventDefault();
  $('ctx').innerHTML = items.map(([a, t, c, i]) => `<button type="button" data-a="${a}" data-i="${i ?? ''}" class="${c || ''}">${esc(t)}</button>`).join('');
  $('ctx').classList.remove('hidden');
  $('ctx').style.left = Math.min(e.clientX, innerWidth - $('ctx').offsetWidth - 4) + 'px';
  $('ctx').style.top = Math.min(e.clientY, innerHeight - $('ctx').offsetHeight - 4) + 'px';
}
function hmMenu(e, id, inPkgs) {
  const g = hmList().find((x) => x.id === id);
  if (!g) return;
  resetMenu(); L.ctxHm = id; selectHm(id);
  render();
  const on = L.hm.on[id], items = [];
  if (on) items.push(['hm-off', 'Turn off (on Install)']);
  else if (!g.broken) items.push(['hm-on', 'Turn on (on Install)']);
  if (on && hmOnIds().length > 1) items.push(['hm-up', 'Move up'], ['hm-down', 'Move down']);
  if (!inPkgs && hmDeletable(g)) items.push(['hm-delete', 'Delete…', 'danger']);
  if (!inPkgs && g.builtin && g.update && g.update.added && !g.update.former) items.push(['hm-unupdate', !g.update.used && g.update.version <= g.update.shipped ? `Delete your copy (version ${g.update.version})…`
    : `Remove the update (back to version ${g.update.shipped})…`, 'danger']);
  openMenu(e, items);
}
$('mods').addEventListener('contextmenu', (e) => {
  const h = e.target.closest('li[data-hm]');
  if (h) hmMenu(e, h.dataset.hm, false);
});
$('mods').addEventListener('contextmenu', (e) => {
  const li = e.target.closest('li[data-id]');
  if (!li) return;
  const mod = modOf(li.dataset.id);
  resetMenu(); L.ctxMod = mod; selectMod(mod.id);
  render();
  const items = [];
  if (L.plan.some((x) => x.id === mod.id)) items.push(['out', L.base[mod.id] ? 'Take out of the game (on Install)' : 'Take out of the plan']);
  else if (mod.ok || L.base[mod.id]) items.push(['in', 'Put in the next free package']);
  items.push(['delete', 'Delete…', 'danger']);
  openMenu(e, items);
});
// Levels installed from the level editor (and its Play copy) can be taken out here too: the editor has no button
// for that, and they count towards the 32 chapters. This happens at once (they are not part of the plan).
function editorMenu(e, eds, plan) {
  resetMenu(); L.ctxEditors = eds;
  openMenu(e, (plan ? [['out', L.base[plan] ? 'Take out of the game (on Install)' : 'Take out of the plan']] : [])
    .concat(eds.map((ed, i) => ['uninstall-editor', `Take “${ed.title}” out of the game now`, '', i])));
  L.ctxPlan = plan;
}
$('slots').addEventListener('contextmenu', (e) => {
  const li = e.target.closest('li[data-ch]');
  const slot = li && L.state.slots.find((s) => s.chapter === +li.dataset.ch), eds = slot ? slot.entries.filter((x) => x.kind === 'editor') : [];
  if (eds.length) editorMenu(e, eds, null);
});
$('pkgs').addEventListener('contextmenu', (e) => {
  const li = e.target.closest('li');
  if (!li || e.target.tagName === 'INPUT') return;
  if (li.classList.contains('hm')) { hmMenu(e, li.dataset.hm, true); return; }
  const eds = li.classList.contains('editor') || li.classList.contains('mod')
    ? fixedAt(+li.dataset.n).filter((r) => r.kind === 'editor' || r.kind === 'mod') : [];
  if (li.classList.contains('plan')) selectPlan(li.dataset.id);
  if (eds.length || li.classList.contains('plan')) editorMenu(e, eds, li.dataset.id || null);
});
$('ctx').addEventListener('click', async (e) => {
  const b = e.target.closest('button');
  const mod = L.ctxMod, ed = b && L.ctxEditors && b.dataset.i !== '' ? L.ctxEditors[+b.dataset.i] : null, plan = L.ctxPlan;
  closeMenu();
  L.ctxEditors = null; L.ctxPlan = null;
  if (!b) return;
  const hmId = L.ctxHm;
  L.ctxHm = null;
  if (hmId && b.dataset.a.startsWith('hm-')) {
    if (b.dataset.a === 'hm-on') hmSet(hmId, true);
    if (b.dataset.a === 'hm-off') hmSet(hmId, false);
    if (b.dataset.a === 'hm-up') hmMove(hmId, -1);
    if (b.dataset.a === 'hm-down') hmMove(hmId, 1);
    if (b.dataset.a === 'hm-delete') askRemoveHm(hmId);
    if (b.dataset.a === 'hm-unupdate') askRemoveUpdate(hmId);
    return;
  }
  if (ed && b.dataset.a === 'uninstall-editor') {
    if (!confirm(`Take “${ed.title}” out of the game now?

It was installed from the level editor. Its level file in the editor is not touched: Install or Play in the editor puts it back.`)) return;
    status(`Taking ${ed.title} out of the game…`);
    try {
      if (ed.kind === 'mod') {   // (an install the mod list does not know: saved to a file first, or asked again)
        try { await api('/api/uninstall', { package: ed.package, keep: 'must' }); } catch (er) {
          if (!er.message.includes('only copy')) throw er;
          if (!confirm(`${er.message}.\n\nTake it out anyway, and lose it for good?`)) { status(`${ed.title} stays in the game`); return; }
          await api('/api/uninstall', { package: ed.package });
        }
      }
      else await api('/api/uninstall_editor', { package: ed.package, folder: ed.folder });
      status(`${ed.title} removed from the game`);
    }
    catch (er) { status('Remove failed: ' + er.message, true); }
    await refresh();
    return;
  }
  if (b.dataset.a === 'out') takeOutOfPlan(plan || (mod && mod.id));
  if (b.dataset.a === 'in' && mod) putInPlan(mod);
  if (b.dataset.a === 'delete' && mod) askRemove(mod);
});
function hmUpdateText(u) {   // (a mod that comes with the tools, with an update: hodmods.Mods.layout)
  if (u.former) return u.added ? `Dana's mod v${u.version}, added (no longer comes with the tools)`
    : `Dana's mod v${u.version}, left in the tools folder by an older version (no longer comes with the tools)`;
  const who = u.added ? 'added' : 'copied into the tools folder';
  if (!u.used && u.added && u.version <= u.shipped) return u.version < u.shipped
    ? `comes with the tools now (v${u.shipped}); your older copy (v${u.version}) isn't used: you can delete it (right-click)`
    : `comes with the tools now (v${u.shipped}); your own copy of the same version isn't used: you can delete it (right-click)`;
  return u.used ? `built-in v${u.shipped}, update v${u.version} ${who}`
    : `comes with the tools (v${u.shipped}); update v${u.version} ${who} is not used: ${esc(u.reason)}`;
}
async function askRemoveUpdate(id) {
  const g = hmList().find((x) => x.id === id);
  if (!g || !g.update || !g.update.added) return;
  if (!confirm(!g.update.used && g.update.version <= g.update.shipped ? `Delete your copy of “${g.title}” (version ${g.update.version})?

The version that comes with the tools (version ${g.update.shipped}) is in use. Its settings and save data stay.`
    : `Remove the update of “${g.title}” (version ${g.update.version})?

The version that comes with the tools (version ${g.update.shipped}) is used again. Its settings and save data stay.`)) return;
  try {
    const r = await api('/api/hodmods/remove_update', { id });
    status(`Removed ${r.removed}` + ((r.notes || []).length ? '. Note: ' + r.notes.join(' ') : ''), (r.notes || []).length > 0);
  } catch (e) { status('Remove failed: ' + e.message, true); }
  L.stateText = null;
  await refresh();
}
function hmDeletable(g) {   // (an added mod, or an added copy of one of Dana's mods the tools no longer ship)
  return !g.builtin || !!(g.update && g.update.former && g.update.added);
}
async function askRemoveHm(id) {
  const g = hmList().find((x) => x.id === id);
  if (!g || !hmDeletable(g)) return;
  if (!confirm(`Delete the game mod “${g.title}”?

Its file is deleted from the Mod Loader.${g.enabled && g.files && g.files.length ? ' The game files it changed get the game\'s own back.' : ''}`)) return;
  let deleteSaves = false;   // (its mod save data stays unless the player says otherwise: MOD_SAVE_DATA_DESIGN §6)
  try {
    const u32 = (g.uuid || '').replace(/-/g, '').toLowerCase();
    const has = u32 && (await api('/api/stores/list', {})).stores.some((s) => s.uuid32 === u32);
    if (has) {
      const note = (await api('/api/stores/remove_note', {})).text;
      deleteSaves = confirm(`Also delete its save data?\n\n${note}\n\nOK deletes it (a copy is kept in the backups first). Cancel keeps it, so the mod finds it again if you add it later.`);
    }
  } catch (e) { /* (no content folder yet: nothing to ask about) */ }
  try {
    const r = await api('/api/hodmods/remove', { id, delete_saves: deleteSaves });
    status(`Deleted ${r.removed}` + ((r.notes || []).length ? '. Note: ' + r.notes.join(' ') : ''), (r.notes || []).length > 0);
    if (L.selHm === id) L.selHm = null;
  } catch (e) { status('Delete failed: ' + e.message, true); }
  L.stateText = null;
  await refresh();
}
function askRemove(mod) {
  $('rm-title').textContent = `Delete “${mod.title}”`;
  $('rm-text').innerHTML = (mod.installed ? `It is installed as chapter ${mod.installed.chapter}; it will be taken out of the game first.<br>` : '') +
    `File: <span class="muted">${esc(mod.path)}</span>` +
    (mod.exists && mod.ok ? '' : mod.installed ? '<br><b>This file is gone or can\'t be read, so the game has the only copy: deleting it here loses the level for good.</b> ' +
      'To keep it, take it out of the game instead: it is saved to a new file first.' : mod.exists ? '' : '<br>This file is gone.');
  $('rm-file').disabled = !mod.exists;
  const go = async (deleteFile) => {
    $('dlg-remove').close();
    try {
      await api('/api/mods/forget', { id: mod.id, delete_file: deleteFile });
      status(deleteFile ? `Deleted ${mod.title} and its file` : `Removed ${mod.title} from the loader${mod.exists ? ' (the file is kept)' : ''}`);
      if (L.selMod === mod.id) L.selMod = null;
    } catch (e) { status('Delete failed: ' + e.message, true); }
    await refresh();
  };
  $('rm-track').onclick = () => go(false);
  $('rm-file').onclick = () => go(true);
  $('rm-cancel').onclick = () => $('dlg-remove').close();
  $('dlg-remove').showModal();
}
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') { closeMenu(); return; }
  if (e.key === 'Delete' && L.selHm && !document.querySelector('dialog[open]') && !['INPUT', 'SELECT', 'TEXTAREA'].includes(e.target.tagName)) {
    askRemoveHm(L.selHm);
    return;
  }
  if (e.key === 'Delete' && L.selMod && !document.querySelector('dialog[open]') && !['INPUT', 'SELECT', 'TEXTAREA'].includes(e.target.tagName)) {
    const mod = L.state.mods.find((m) => m.id === L.selMod);
    if (mod) askRemove(mod);
  }
});

// ---------------------------------------------------------------- Settings (without an OpenHoD: openhodplace.js's window)
function openSetup(tab) {
  if (tab === 'games') { ygShow(true); if (!$('dlg-setup').open) $('dlg-setup').showModal(); return; }   // (yourgames.js)
  ygShow(false);
  if (!L.state || !L.state.configured) { openOpenHoD(false); return; }
  const c = L.state.config || {};
  $('su-place').textContent = String(c.exe || '').replace(/[\\/][^\\/]*$/, '');
  $('su-place').title = `Saves and DLC: ${c.content_root || ''}`;
  $('su-msg').textContent = '';
  showWindowSetting();
  showKeepSetting();
  showOverlaySetting();
  $('su-last-mods').checked = !L.state || L.state.last_mods !== false;
  $('su-last-mods-msg').textContent = '';
  $('dlg-setup').showModal();
}
// The game window: one line in the game's own settings file (harmonyrecomp.toml next to its exe), so it holds
// however the game is started. These builds' fullscreen is borderless; none has exclusive fullscreen.
const WINDOW_NAMES = { fullscreen: 'fullscreen', windowed: 'windowed' };
function showWindowSetting() {
  const w = (L.state && L.state.window) || {}, sel = $('su-window');
  sel.disabled = !(L.state && L.state.configured && w.supported);
  sel.value = w.mode || 'default';
  sel.options[0].textContent = 'As the game is set' + (w.default ? ` (this build starts ${WINDOW_NAMES[w.default]})` : '');
  $('su-window-msg').textContent = '';
  $('su-window-note').textContent = !(L.state && L.state.configured) ? 'Set up OpenHoD first.'
    : !w.supported ? 'This game build has no window setting.'
    : `Saved at once in the game's own settings file (${w.file}), so it holds however the game is started. ` +
      "OpenHoD also saves the window as it was left (F11) when it closes, and that wins: " +
      "change it here while the game is closed. The game's fullscreen is borderless (a window that covers the screen); it has no exclusive fullscreen mode.";
}
$('su-window').onchange = async () => {
  const mode = $('su-window').value;
  $('su-window-msg').textContent = 'saving…';
  try {
    const r = await api('/api/window', { mode });
    $('su-window-msg').textContent = r.note ? 'saved, but ' + r.note : 'saved: it applies from the next start';
    L.stateText = null;
    await refresh();
  } catch (e) { $('su-window-msg').textContent = e.message; }
};
// Save backups: before every start from here and every Play in the level editor, every profile's saves are copied to
// loader_data\save_backups; the oldest of those automatic copies go beyond this number (hodlib/savebackups.py).
function showKeepSetting() {
  const b = (L.state && L.state.save_backups) || {};
  $('su-keep').value = b.keep || 10;
  $('su-keep-msg').textContent = '';
  $('su-keep-note').textContent = 'Before every start from the Mod Loader and every Play in the level editor, the saves of every ' +
    `profile are copied to ${b.folder || 'loader_data, save_backups'} (${b.count || 0} kept now). The oldest of these copies go ` +
    'beyond this number. Copies made for a reason (a game mod that backs up saves as it goes on, a chapter’s records cleared, ' +
    'an imported save) are not counted and stay until you delete them. Play puts the save back as it was once the game closes.';
}
$('su-keep').onchange = async () => {
  $('su-keep-msg').textContent = 'saving…';
  try {
    const r = await api('/api/save_backups', { keep: Number($('su-keep').value) });
    $('su-keep').value = r.keep;
    $('su-keep-msg').textContent = 'saved' + (r.removed ? `: ${r.removed} older backup(s) removed` : '');
    L.stateText = null;
    await refresh();
  } catch (e) { $('su-keep-msg').textContent = e.message; }
};
// OpenHoD started without HoD Tools has the mods of its last start from here (hodlib/laststart.py)
$('su-last-mods').onchange = async () => {
  const msg = $('su-last-mods-msg');
  msg.textContent = 'saving…';
  try {
    const r = await api('/api/last_mods', { on: $('su-last-mods').checked });
    $('su-last-mods').checked = r.last_mods;
    msg.textContent = r.last_mods ? 'Saved: from the next start on.' : 'Saved: started without HoD Tools, the game has no game mods.';
    L.stateText = null;
    await refresh();
  } catch (e) { msg.textContent = e.message; }
};
// Overlay text: the font and size of the proxy's debug panel, collision and AI labels (config.json overlay_style;
// the game gets HOD_OVERLAY_STYLE at its next start: overlaystyle.py)
function showOverlaySetting() {
  const o = (L.state && L.state.overlay_style) || { style: {}, fonts: [], defaults: {} };
  for (const k of ['panel', 'collision', 'ai']) {
    const sel = $('su-ov-' + k + '-font'), s = o.style[k] || o.defaults[k] || { font: '', pct: 100 };
    sel.innerHTML = o.fonts.map(([v, n]) => `<option value="${esc(v)}">${esc(n)}</option>`).join('');
    sel.value = s.font; $('su-ov-' + k + '-pct').value = s.pct;
  }
  $('su-ov-msg').textContent = '';
}
async function saveOverlaySetting() {
  const style = {};
  for (const k of ['panel', 'collision', 'ai']) style[k] = { font: $('su-ov-' + k + '-font').value, pct: Number($('su-ov-' + k + '-pct').value) };
  $('su-ov-msg').textContent = 'saving…';
  try {
    const r = await api('/api/overlay_style', { style });
    for (const k of ['panel', 'collision', 'ai']) { $('su-ov-' + k + '-font').value = r.overlay_style[k].font; $('su-ov-' + k + '-pct').value = r.overlay_style[k].pct; }
    $('su-ov-msg').textContent = 'saved: it applies from the next start';
    L.stateText = null;
    await refresh();
  } catch (e) { $('su-ov-msg').textContent = e.message; }
}
document.querySelectorAll('[data-ov]').forEach((el) => { el.onchange = saveOverlaySetting; });
$('su-close').onclick = () => $('dlg-setup').close();
// Open in Explorer: the save, cache, game, its logs and the tools' logs (of the game as saved in Settings)
$('su-reveal').onclick = async (e) => {
  const b = e.target.closest('[data-reveal]');
  if (!b) return;
  try {
    const r = await api('/api/reveal', { what: b.dataset.reveal });
    $('su-reveal-msg').textContent = 'Opened ' + r.path;
  } catch (err) { $('su-reveal-msg').textContent = err.message; }
};
// The game zip for OpenHoD's Android app: the game's own files (and saves and DLC), for the app's "Choose a zip"
$('su-android-zip').onclick = async () => {
  const msg = $('su-android-msg');
  try {
    const { path: to } = await api('/api/browse', { kind: 'android-zip', initial: 'OpenHoD Android game.zip' });
    if (!to) return;
    $('su-android-zip').disabled = true;
    msg.textContent = 'Making the zip (about a minute)...';
    const r = await api('/api/android/zip', { to, saves: $('su-android-saves').checked });
    msg.textContent = `Made ${r.result.path}: ${r.result.files} files, ${r.result.zip_mb} MB. Copy it to the phone and choose it there with "Bring saves in" (OpenHoD Settings).`;
  } catch (e) { msg.textContent = 'Failed: ' + e.message; }
  finally { $('su-android-zip').disabled = false; }
};
$('btn-settings').onclick = () => openSetup();
// Game-mod changes not installed yet (a gear option, on/off, the order): the game starts as the last Install left it, so
// Start says so and offers to install first (mod author's notes 2026-12-12: "Mod options need Install, silently").
function hmPendingAsk() {
  const hc = hmChanges();
  if (!hc.length) return false;
  const names = [...new Set(hc.filter((c) => c.id).map((c) => (hmOf(c.id) || { title: c.id }).title))];
  const opts = hc.some((c) => c.kind === 'hm-opts');
  return confirm(`Your changes to ${names.length ? 'the game mods ' + names.join(', ') : 'the game mods\' order'} are not ` +
    `installed yet${opts ? ' (a changed option takes effect only after Install)' : ''}.\n\nInstall them now, then start ` +
    `the game? Cancel starts the game as it was last installed.`);
}
// Installed chapters, music packs or mods whose package header is missing or damaged (a full disk, a power cut): the game would
// not show them. -> true when all are put right.
async function fixHeaders(bad) {
  const many = bad.length > 1;
  if (!confirm(`${bad.map((b) => b.title).join(', ')}: the package header${many ? 's are' : ' is'} missing or damaged (a full disk ` +
    `can do that), so the game would not show ${many ? 'them' : 'it'}.\n\nPut ${many ? 'them' : 'it'} right now, then start the game? ` +
    'Nothing else is changed.')) { status(`The game was not started: ${many ? 'package headers are' : 'a package header is'} missing or damaged. Press Start again to put ${many ? 'them' : 'it'} right`, true); return false; }
  try {
    const { result } = await api('/api/headers/fix', {});
    await refresh(true).catch(() => {});
    if (result.problems.length) { status('The game was not started: ' + result.problems.join('; '), true); return false; }
    return true;
  } catch (e) { status('The game was not started: ' + e.message, true); return false; }
}
// Every start from this page goes this way, so that all ask the same questions first. btn: the button pressed. -> the server's
// answer once the game starts, or null when it wasn't started (the status line says why).
async function pressStart(btn, start) {
  if (L.state && !L.state.game_running && hmPendingAsk()) {
    btn.disabled = true;
    let r;
    try { r = await runInstall(); } finally { btn.disabled = false; }
    if (!r || !r.ok) return null;   // (Install said why it stopped, as for its own button)
    await refresh(true).catch(() => {});
  }
  if (L.state && !L.state.game_running) {   // (content in the game that needs more sound memory than is free: asked first)
    btn.disabled = true;
    let f;
    try { f = await soundAsk('start', 'Cancel starts the game without it.'); } finally { btn.disabled = false; }
    if (f === 'planned') { status('The installed content needs more sound memory than the game has, and your plan fixes that: click Install, then start the game', true); return null; }
    if (f === false) return null;   // (turning it on failed: said in the status line)
    // (chapters with their own time limit and the game mod that sets it off: the start would be refused)
    btn.disabled = true;
    try { f = await timeAsk('start', 'Cancel tries the start without it (it will be refused).'); } finally { btn.disabled = false; }
    if (f === 'planned') { status('Chapters in the game have their own time limit, and your plan turns on the game mod for it: click Install, then start the game', true); return null; }
    if (f === false) return null;
  }
  if (L.state && !L.state.game_running && (L.state.bad_headers || []).length) {   // (the start would be refused)
    btn.disabled = true;
    let ok;
    try { ok = await fixHeaders(L.state.bad_headers); } finally { btn.disabled = false; }
    if (!ok) return null;
  }
  btn.disabled = true;
  L.waitBase = null;
  L.pressed = true;   // (this press's own result is shown: not a note that the wait before it was called off)
  try {
    const r = await neLaunch(start);
    if (!r) { L.waitPlanKey = undefined; return null; }
    L.launchKey = `${r.launch.time}|${r.launch.state}|${r.launch.msg}`;
    // (alert: said first and in red, e.g. code mods off for this start because this Python has no pefile)
    status((r.launch.alert ? r.launch.alert + '. ' : '') + 'Game: ' + r.launch.msg + r.notes.map((n) => '. ' + n).join(''), !!r.launch.alert);
    if (r.launch.state !== 'waiting') L.waitPlanKey = undefined;   // (no wait from this press: its plan is no baseline)
    return r;
  } catch (e) { status(e.message, true); L.waitPlanKey = undefined; return null; }
  finally { L.pressed = false; L.ownChange = false; btn.disabled = false; refresh(true).catch(() => {}); }
}
$('btn-play').onclick = async () => { await pressStart($('btn-play'), () => api('/api/launch', { ask: true })); };

// Cancel for a Start that waits for a build (modloader.py _start_after_build): the wait ends, the game isn't started
$('btn-wait-cancel').onclick = async () => {
  $('btn-wait-cancel').disabled = true;
  try {
    await api('/api/launch/stop', {});
    status('Game: the waiting start was called off: press Start again when you want the game');
  } catch (e) { status(e.message, true); }
  finally { $('btn-wait-cancel').disabled = false; refresh(true).catch(() => {}); }
};

// ---------------------------------------------------------------- Clear Save Data Options (hodlib/saveclear.py)
// One dialog: groups of what the save keeps for the tools' content, each item ticked on its own; what the ticks
// change is listed under them and again in the confirm. One backup of the save and one zip of the mod files first.
const SV = { groups: [], running: false };
async function svLoad() {
  const path = $('sv-file').value;
  $('sv-groups').innerHTML = ''; $('sv-old').innerHTML = ''; $('sv-preview').innerHTML = ''; SV.groups = [];
  if (!path) { $('sv-notes').textContent = ''; svPreview(); return; }
  $('sv-notes').textContent = 'Reading the save…';
  try {
    const r = await api('/api/saves/clear_options', { path });
    SV.groups = r.groups; SV.running = !!r.game_running;
    $('sv-notes').textContent = (r.game_running ? 'Close the game first: nothing can be cleared while it runs. ' : '') + (r.notes || []).join(' · ');
    svOld(r.old_characters || [], r.characters || []);
    $('sv-groups').innerHTML = r.groups.map((g, gi) => {
      const items = g.items.map((it) => `<label class="sv-item${it.empty ? ' muted' : ''}"><input type="checkbox" data-key="${esc(it.key)}" data-g="${gi}"${it.empty ? ' disabled' : ''}>` +
        ` <span>${esc(it.label)}</span> <span class="muted small">${esc(it.detail)}</span></label>`).join('') || '<p class="muted small">Nothing in this save.</p>';
      const unc = g.uncleared_option ? `<label class="small"><input type="checkbox" data-unc="${esc(g.id)}"> Also mark the ticked ones as not cleared (the chapters after them lock until they are cleared again)</label>` : '';
      const any = g.items.some((it) => !it.empty);
      const body = `<p class="muted small">${esc(g.about)}</p>${items}${unc}`;
      const head = `<label><input type="checkbox" data-all="${gi}"${any ? '' : ' disabled'}> <b>${esc(g.title)}</b></label>`;
      return g.base_game ? `<details class="sv-group sv-base"><summary>${esc(g.title)} <span class="warn small">base game, not mod content</span></summary>${head}${body}</details>`
        : `<fieldset class="sv-group"><legend>${head}</legend>${body}</fieldset>`;
    }).join('');
  } catch (e) { $('sv-notes').textContent = 'Failed: ' + e.message; }
  svPreview();
}
// Progress of mod characters that an older game's save kept by seat, with nothing that says whose it is: the player says it.
function svOld(old, chars) {
  if (!old.length) return;
  const pick = '<option value="">choose the character…</option>' + chars.map((c) => `<option value="${esc(c.uuid)}">${esc(c.name)}${c.mod && c.mod !== c.name ? ` (${esc(c.mod)})` : ''}</option>`).join('');
  $('sv-old').innerHTML = '<fieldset class="sv-group"><legend><b>Characters from an old save</b></legend>' +
    '<p class="muted small">This progress of mod characters came from the older game, and the save doesn\'t say whose it is. Choose the character: it gets the play time, equipment and mastery. ' +
    'If the character has progress already, the two change places.' + (chars.length ? '' : ' <b>Add the character\'s mod to the list first.</b>') + '</p>' +
    old.map((o) => `<div class="row sv-oldchar" data-seat="${o.seat}"><span>Seat ${o.seat}</span> <span class="muted small">${esc(o.detail)}</span>` +
      `<select aria-label="Whose progress seat ${o.seat} is"${chars.length ? '' : ' disabled'}>${pick}</select><button type="button" class="ghost" disabled>Give</button></div>`).join('') + '</fieldset>';
}
$('sv-old').addEventListener('change', (e) => {
  const row = e.target.closest('.sv-oldchar');
  if (row) row.querySelector('button').disabled = !e.target.value || SV.running;
});
$('sv-old').addEventListener('click', async (e) => {
  const row = e.target.closest('.sv-oldchar');
  if (!row || e.target.tagName !== 'BUTTON') return;
  const pick = row.querySelector('select'), who = pick.selectedOptions[0].textContent, path = $('sv-file').value;
  if (!pick.value || !confirm(`Give this progress to ${who}?\n\n${row.querySelector('.muted').textContent}\n\nA copy of the save is kept first.`)) return;
  e.target.disabled = true;
  try {
    const { result } = await api('/api/saves/give_character', { path, seat: Number(row.dataset.seat), character: pick.value });
    $('sv-msg').textContent = `${result.name} has it now. The save as it was: ${result.backup}`;
  } catch (err) { $('sv-msg').textContent = 'Failed: ' + err.message; }
  svLoad();
});
function svTicked() {
  const keys = [...$('sv-groups').querySelectorAll('input[data-key]:checked')].map((i) => i.dataset.key);
  const unc = {};
  $('sv-groups').querySelectorAll('input[data-unc]').forEach((i) => { unc[i.dataset.unc] = i.checked; });
  return { keys, unc };
}
function svLines() {   // (what each tick changes, in the dialog's order)
  const { keys, unc } = svTicked(), set = new Set(keys), out = [];
  for (const g of SV.groups) {
    for (const it of g.items) {
      if (!set.has(it.key)) continue;
      for (const c of (it.change || [])) out.push(`${g.title}: ${c}`);
      if (unc[g.id] && (it.cleared || []).length) out.push(`${g.title}: chapter ${it.label} marked not cleared (${it.cleared.join(', ')})`);
    }
  }
  return out;
}
function svPreview() {
  const lines = svLines();
  $('sv-preview').innerHTML = lines.length ? '<b>Will change:</b><ul>' + lines.map((l) => `<li>${esc(l)}</li>`).join('') + '</ul>' : '';
  $('sv-clear').disabled = !lines.length || SV.running;
}
$('sv-groups').addEventListener('change', (e) => {
  const a = e.target.dataset.all;
  if (a !== undefined) $('sv-groups').querySelectorAll(`input[data-g="${a}"]:not(:disabled)`).forEach((i) => { i.checked = e.target.checked; });
  svPreview();
});
$('sv-file').onchange = svLoad;
$('btn-saves').onclick = async () => {
  $('sv-msg').textContent = '';
  try {
    const r = await api('/api/saves', {});
    $('sv-file').innerHTML = r.saves.length ? r.saves.map((s) => `<option value="${esc(s.path)}">${esc(s.xuid)} (saved ${esc(s.modified)})</option>`).join('')
      : '<option value="">no save found</option>';
  } catch (e) { $('sv-msg').textContent = e.message; }
  $('dlg-saves').showModal();
  svLoad();
};
$('sv-clear').onclick = async () => {
  const path = $('sv-file').value, { keys, unc } = svTicked(), lines = svLines();
  if (!path) { $('sv-msg').textContent = 'No save to clear'; return; }
  if (!keys.length) { $('sv-msg').textContent = 'Tick what to clear'; return; }
  if (!confirm('Clear these from the save?\n\n' + lines.map((l) => '• ' + l).join('\n') + '\n\nA copy of the save (and of any mod save files) is kept first.')) return;
  try {
    const r = await api('/api/saves/clear_selected', { path, keys, uncleared: unc });
    $('sv-msg').innerHTML = '<b>Cleared:</b><ul>' + r.result.lines.map((l) => `<li>${esc(l)}</li>`).join('') + '</ul>' +
      (r.result.backup ? `The save as it was: ${esc(r.result.backup)}. ` : '') + (r.result.mods_backup ? `The mod files as they were: ${esc(r.result.mods_backup)}.` : '');
  } catch (e) { $('sv-msg').textContent = 'Failed: ' + e.message; }
  svLoad();
};
$('sv-export').onclick = async () => {   // (a .hodsave: the save and the numbers it is in, UUID piece C2)
  const path = $('sv-file').value;
  if (!path) { $('sv-msg').textContent = 'No save to export'; return; }
  try {
    const { path: to } = await api('/api/browse', { kind: 'save-export', initial: 'HoD save.hodsave' });
    if (!to) return;
    const r = await api('/api/saves/export', { path, to });
    $('sv-msg').textContent = `Exported to ${r.result.path}` + (r.result.openhod ? ' (an OpenHoD save: it keeps mod items by UUID itself)'
      : r.result.numbers ? '' : ' (no number record yet: press Start once first so another PC can keep your mod items)');
  } catch (e) { $('sv-msg').textContent = 'Failed: ' + e.message; }
};
$('sv-import').onclick = async () => {
  const path = $('sv-file').value;
  if (!path) { $('sv-msg').textContent = 'No save of this PC to replace: play once with a profile first'; return; }
  try {
    const { path: from } = await api('/api/browse', { kind: 'save-import' });
    if (!from) return;
    const zip = await api('/api/saves/look', { path, from });
    if (zip.phone) { await svImportPhone(path, from, zip); return; }
    if (!confirm('Replace this save with the imported one? A copy of the current save is kept first.')) return;
    const r = await api('/api/saves/import', { path, from });
    const notes = (r.result.notes || []).join(' ');
    $('sv-msg').textContent = `Imported. Backup: ${r.result.backup}. ` + (r.result.openhod
      ? 'An OpenHoD save: the game puts mod items, kills and chapter records in place by UUID. '
      : r.result.numbers
      ? "The next Start updates it to this PC's item, chapter and enemy numbers. "
      : 'It has no number record (a bare savedata.dat): items of mods are not checked. ') + notes;
  } catch (e) { $('sv-msg').textContent = 'Failed: ' + e.message; }
};
// The zip of the Android app's Export saves (hodlib/phonesaves.py): what is in it is said first.
async function svImportPhone(path, from, zip) {
  let one = zip.saves[0] || null;
  if (zip.saves.length > 1) {
    const n = prompt('The zip has the saves of ' + zip.saves.length + ' players. Which one do you want here? Type its number:\n' +
      zip.saves.map((s, i) => `${i + 1}. ${s.xuid}, ${s.text}`).join('\n'), '1');
    if (n === null) return;
    one = zip.saves[Number(n) - 1];
    if (!one) { $('sv-msg').textContent = 'Nothing was imported: that number is not in the list'; return; }
  }
  const who = one ? one.xuid : (zip.stores.map((s) => s.xuid).sort()[0] || '');   // (mods' saves alone: one player's)
  const mine = [...new Set(zip.stores.filter((s) => s.xuid === who).map((s) => s.name))];
  if (!one && !mine.length) { $('sv-msg').textContent = 'There is no save in this zip'; return; }
  const text = (one ? `A save from the Android app, ${one.text}.` : 'A zip from the Android app without a game save.') +
    (one && one.lines.length ? '\n\n' + one.lines.map((l) => '• ' + l).join('\n') : '') +
    (mine.length ? `\n\nMods' own save data in it: ${mine.join(', ')}.` : '') +
    (zip.about.length ? '\n\n' + zip.about.join('\n') : '') +
    `\n\nReplace ${one ? 'your save here' : 'these mods\' save data here'} with it? A copy of what is here now is kept first.`;
  if (!confirm(text)) return;
  const { result } = await api('/api/saves/import_phone', { path, from, player: who });
  $('sv-msg').textContent = 'Imported from the phone.' + (result.backup ? ` Your save as it was: ${result.backup}.` : '') + ' ' + (result.notes || []).join(' ');
  svLoad();
}
$('sv-phone').onclick = async () => {
  const path = $('sv-file').value;
  if (!path) { $('sv-msg').textContent = 'No save to export'; return; }
  try {
    const { path: to } = await api('/api/browse', { kind: 'save-export-phone', initial: 'OpenHoD saves for the phone.zip' });
    if (!to) return;
    const { result } = await api('/api/saves/export_phone', { path, to });
    $('sv-msg').textContent = `Exported to ${result.path}. Copy it to the phone, then choose it in the app with Bring saves in.`;
  } catch (e) { $('sv-msg').textContent = 'Failed: ' + e.message; }
};
$('sv-close').onclick = () => $('dlg-saves').close();

// ---------------------------------------------------------------- mod save data (hodlib/modstores.py)
// (behaviour mods' stores next to the game save; every change holds the stores' lock and makes a backup first)
const ST = { stores: [], busy: false };
const stKb = (n) => n < 1024 ? `${n} B` : `${(n / 1024).toFixed(1)} KB`;
const stWhat = { ok: 'ok', backup: 'restored from its backup copy', bad: 'damaged', newer: 'made by newer tools', new: 'empty' };
async function stLoad() {
  $('st-view').hidden = true;
  const xuid = $('st-profile').value || undefined;
  try {
    const r = await api('/api/stores/list', { xuid });
    ST.stores = r.stores;
    ST.busy = r.game || r.locked;
    const kb = r.backups.reduce((a, b) => a + b.size, 0), old = r.backups.filter((b) => b.old).length;
    $('st-state').textContent = (r.why_off ? `Mod save data can't be kept here: ${r.why_off}. ` : '') +
      (!r.proxy ? "This tools' HoD proxy doesn't keep mod save data yet. " : '') +
      (ST.busy ? `A game is using this save folder${r.lock_exe ? ` (${r.lock_exe})` : ''}: close it to change anything. ` : '') +
      `Folder: ${r.folder}. Backups: ${r.backups.length} (${stKb(kb)})${old ? `, ${old} older than 90 days` : ''}.`;
    $('st-prune').disabled = ST.busy || !old;
    $('st-export-all').disabled = ST.busy || !xuid || !r.stores.some((s) => s.kind === 'store');
    $('st-import').disabled = ST.busy;
    const dis = ST.busy ? ' disabled' : '';
    $('st-list').innerHTML = r.stores.length ? '<table class="small"><tr><th>Mod</th><th>Profile</th><th>Size</th><th>Data version</th><th>Last written</th><th>Status</th><th></th></tr>' +
      r.stores.map((s, i) => `<tr><td>${esc(s.name)}${s.installed ? '' : ' <span class="muted">(not installed here)</span>'}</td>
        <td>${esc(s.xuid)}${s.kind === 'set_aside' ? ` <span class="muted">(set aside ${esc(s.date)})</span>` : s.kind === 'debug' ? ' <span class="muted">(test store)</span>' : ''}</td>
        <td>${stKb(s.size)}, ${s.keys} keys</td><td>${esc(String(s.data_version ?? ''))}${s.mod_version ? ` <span class="muted">(v${esc(String(s.mod_version))})</span>` : ''}</td><td>${esc(s.written)}${s.tools ? ` (${esc(s.tools)})` : ''}</td>
        <td>${esc(stWhat[s.status] || s.status)}${s.newer_mod ? `; <b>written by a newer version (v${esc(String(s.mod_version))}, installed v${esc(String(s.installed_version))}): read-only in game</b>` : ''}${s.save_note ? `; may belong to another save: ${esc(s.save_note)}` : ''}${s.bad_files.length ? `; ${s.bad_files.length} damaged file(s)` : ''}</td>
        <td><button type="button" class="ghost" data-st="view" data-i="${i}">View</button>${s.kind === 'store' ? `<button type="button" class="ghost" data-st="export" data-i="${i}"${dis}>Export</button><button type="button" class="danger" data-st="clear" data-i="${i}"${dis}>Clear</button>` : ''}${s.kind === 'set_aside' ? `<button type="button" class="ghost" data-st="restore" data-i="${i}"${dis}>Restore</button><button type="button" class="danger" data-st="delete" data-i="${i}"${dis}>Delete</button>` : ''}${s.kind === 'debug' ? `<button type="button" class="danger" data-st="clear" data-i="${i}"${dis}>Clear</button>` : ''}${s.bad_files.map((f) => `<button type="button" class="danger" data-st="delbad" data-i="${i}" data-f="${esc(f)}"${dis}>Delete ${esc(f)}</button>`).join('')}</td></tr>`).join('') + '</table>'
      : '<p class="muted small">No game mod has saved anything for this profile yet.</p>';
  } catch (e) { $('st-msg').textContent = e.message; }
}
$('sv-stores').onclick = async () => {
  $('st-msg').textContent = '';
  try {
    const r = await api('/api/saves', {});
    $('st-profile').innerHTML = '<option value="">every profile</option>' + r.saves.map((s) => `<option value="${esc(s.xuid)}">${esc(s.xuid)}</option>`).join('');
    if (r.saves.length === 1) $('st-profile').value = r.saves[0].xuid;
  } catch (e) { $('st-msg').textContent = e.message; }
  await stLoad();
  $('dlg-stores').showModal();
};
$('st-profile').onchange = () => stLoad();
async function stExport(body, name) {
  const { path: to } = await api('/api/browse', { kind: 'stores-export', initial: name });
  if (!to) return;
  const r = await api('/api/stores/export', Object.assign({ to }, body));
  $('st-msg').textContent = `Exported ${r.result.stores} store(s) to ${to}` + (r.result.skipped.length ? `; skipped: ${r.result.skipped.join('; ')}` : '');
}
$('st-list').addEventListener('click', async (ev) => {
  const b = ev.target.closest('button[data-st]');
  if (!b) return;
  const s = ST.stores[+b.dataset.i], key = { uuid32: s.uuid32, xuid: s.xuid, kind: s.kind, date: s.date };
  $('st-msg').textContent = '';
  try {
    if (b.dataset.st === 'view') {
      const r = await api('/api/stores/view', key);
      $('st-view').textContent = r.text;
      $('st-view').hidden = false;
      return;
    }
    if (b.dataset.st === 'export') return await stExport({ uuid32: s.uuid32, xuid: s.xuid }, `${s.name} ${s.xuid}.zip`);
    if (b.dataset.st === 'clear') {
      if (!confirm(`Clear ${s.name}'s save data for profile ${s.xuid}? A copy is kept in the backups first.`)) return;
      const r = await api('/api/stores/clear', { uuid32: s.uuid32, xuid: s.xuid });
      $('st-msg').textContent = `Cleared. Backup: ${r.backup}`;
    } else if (b.dataset.st === 'restore') {
      if (!confirm(`Use the save data set aside on ${s.date} again? The current one, if any, is kept in the backups first.`)) return;
      const r = await api('/api/stores/restore', key);
      $('st-msg').textContent = 'Restored.' + (r.backup ? ` Backup: ${r.backup}` : '');
    } else if (b.dataset.st === 'delete' || b.dataset.st === 'delbad') {
      if (!confirm('Delete it? A copy is kept in the backups first.')) return;
      const r = await api('/api/stores/delete', Object.assign({ name: b.dataset.f || '' }, key));
      $('st-msg').textContent = `Deleted. Backup: ${r.backup}`;
    }
  } catch (e) { $('st-msg').textContent = 'Failed: ' + e.message; }
  await stLoad();
});
$('st-export-all').onclick = async () => {
  try { await stExport({ xuid: $('st-profile').value }, `Mod save data ${$('st-profile').value}.zip`); } catch (e) { $('st-msg').textContent = 'Failed: ' + e.message; }
};
$('st-import').onclick = async () => {
  $('st-msg').textContent = '';
  try {
    const { path: from } = await api('/api/browse', { kind: 'stores-import' });
    if (!from) return;
    const xuid = $('st-profile').value || undefined;
    let body = { from, xuid };
    if (/store\.json$/i.test(from)) {   // (a single store: which mod and profile it goes to)
      const mods = [...new Map(hmList().filter((g) => g.uuid).map((g) => [g.uuid.replace(/-/g, '').toLowerCase(), g.title])
        .concat(ST.stores.map((s) => [s.uuid32, s.name]))).entries()];
      const pick = prompt('Which mod is this store.json for? Type its number:\n' + mods.map(([, n], i) => `${i + 1}. ${n}`).join('\n'));
      const m = mods[(+pick || 0) - 1];
      if (!m || !xuid) { $('st-msg').textContent = 'Pick a profile above, and a mod that has save data here, first'; return; }
      body = { from, xuid, uuid32: m[0] };
    }
    const plan = (await api('/api/stores/import_plan', body)).plan, rep = plan.filter((p) => p.replaces);
    const nw = plan.filter((p) => p.newer_mod);
    if (!confirm(`Import ${plan.length} store(s)?` + (nw.length ? ` ${nw.map((p) => p.name || p.uuid32).join(', ')} ${nw.length > 1 ? 'were' : 'was'} written by a newer version of the mod than the one installed: the game will only read ${nw.length > 1 ? 'them' : 'it'} until the mod is updated.` : '') + (rep.length ? ` ${rep.length} replace save data that is there now (a copy is kept in the backups first).` : ''))) return;
    const r = await api('/api/stores/import', Object.assign({ replace: rep.length > 0 }, body));
    $('st-msg').textContent = `Imported ${r.result.imported} store(s).` + (r.result.backup ? ` Backup: ${r.result.backup}` : '');
  } catch (e) { $('st-msg').textContent = 'Failed: ' + e.message; }
  await stLoad();
};
$('st-prune').onclick = async () => {
  if (!confirm('Delete the mod save data backups older than 90 days?')) return;
  try { $('st-msg').textContent = `Deleted ${(await api('/api/stores/prune', {})).deleted} old backup(s).`; } catch (e) { $('st-msg').textContent = 'Failed: ' + e.message; }
  await stLoad();
};
$('st-close').onclick = () => $('dlg-stores').close();

// ---------------------------------------------------------------- credits & license (the text is in credits.json)
// (plain text; `name` becomes code)
const crText = (t) => esc(t).replace(/`([^`]+)`/g, '<code>$1</code>');
$('btn-credits').onclick = async () => {
  $('dlg-credits').showModal();
  try {
    const r = await fetch('/credits.json', { cache: 'no-cache' });
    if (!r.ok) throw new Error('HTTP ' + r.status);
    const c = await r.json();
    const list = (items) => '<ul class="cr-list">' + items.map((p) => `<li><span class="who">${esc(p.name)}` +
      (p.handle ? `<span class="muted">${esc(p.handle)}</span>` : '') + `</span><span>${crText(p.what)}</span></li>`).join('') + '</ul>';
    $('cr-body').innerHTML = (c.sections || []).map((s) => `<h4>${esc(s.title)}</h4>` +
      (s.intro ? `<p class="small muted">${crText(s.intro)}</p>` : '') +
      (s.points ? '<ul>' + s.points.map((t) => `<li>${crText(t)}</li>`).join('') + '</ul>' : '') +
      (s.texts ? s.texts.map((t) => `<button type="button" class="ghost" data-text="${esc(t.key)}">${esc(t.name)}</button>`).join(' ') + '<div class="cr-text hidden"></div>' : '') +
      (s.credits ? list(s.credits) : '') +
      (s.note ? `<p class="small muted">${crText(s.note)}</p>` : '')).join('');
  } catch (e) { $('cr-body').innerHTML = `<p class="warn">Could not load the credits: ${esc(e.message)}</p>`; }
};
$('cr-body').onclick = async (e) => {   // (the Terms of Service or the Privacy Policy, under its button; pressed again: away)
  const b = e.target.closest('button[data-text]');
  if (!b) return;
  const at = b.parentElement.querySelector('.cr-text'), key = b.dataset.text;
  if (at.dataset.shown === key) { at.dataset.shown = ''; at.classList.add('hidden'); return; }
  at.dataset.shown = key;
  let text;
  try {
    const r = await fetch('/api/legal?text=' + encodeURIComponent(key), { cache: 'no-cache' }), a = await r.json();
    text = a.text || a.error;
  } catch (err) { text = 'Could not load it: ' + err.message; }
  if (at.dataset.shown !== key) return;   // (the other one was asked for meanwhile)
  at.textContent = text;
  at.classList.remove('hidden');
};
$('cr-close').onclick = () => $('dlg-credits').close();

// ---------------------------------------------------------------- mod lists (.hodlist): the same setup for everyone
// What a mod means for online play (modrules.py: its parts decide, not what its author says).
function matchText(x) {
  if (!x) return '';
  if (x.must) return `<span class="meta">Online: everyone in the room needs this mod, with the same settings (it has ${esc(x.why.join(', '))}).${x.characters ? ' Its characters alone would be free.' : ''}</span>`;
  return x.characters ? '<span class="meta">Online: free. It changes characters only. A player without it sees Axe Armor in place of a new one.</span>'
    : '<span class="meta">Online: free. It only changes what you see or hear.</span>';
}

// Online play together takes the same chapters at the same numbers and the same game mods. The set code sums up the
// setup (two players with the same code have the same); Export list… saves it with SHA-256 hashes (and the files, when
// asked); Import list… finds the same files by their hashes, plans them as in the list, and installs.
const plural = (n, w) => `${n} ${w}${n === 1 ? '' : 's'}`;
const sizeText = (n) => n >= 1e6 ? (n / 1e6).toFixed(1) + ' MB' : Math.max(1, Math.round(n / 1e3)) + ' KB';
let codeTok = 0;
async function showCode() {   // (after every look that found a change)
  const b = $('set-code');
  if (!L.state || !L.state.configured) { b.classList.add('hidden'); return; }
  if (L.stateText === L.codeKey) return;
  L.codeKey = L.stateText;
  const tok = ++codeTok;
  try {
    const r = await api('/api/list/current', {});
    if (tok !== codeTok) return;
    L.current = r;
    b.textContent = 'set ' + r.set_code;
    b.title = `Your set code: ${plural(r.chapters.length, 'chapter')} and ${plural(r.game_mods.length, 'game mod')} on.\n` +
      'Players with the same set code have the same chapters at the same numbers and the same game mods: they can play online together.\n' +
      "Click to copy it. Export list… shares your setup; Import list… sets up someone else's.";
    b.classList.remove('hidden');
  } catch (e) { if (tok === codeTok) L.codeKey = null; }
}
$('set-code').onclick = async () => {
  const code = L.current && L.current.set_code;
  if (!code) return;
  try { await navigator.clipboard.writeText(code); status(`Set code ${code} copied`); } catch (e) { status(`Your set code: ${code}`); }
};
const notesHtml = (ns) => ns.length ? '<ul>' + ns.map((n) => `<li>${esc(n)}</li>`).join('') + '</ul>' : '';
async function openExport() {
  if (!L.state || !L.state.configured) { openSetup(); return; }
  $('ex-msg').textContent = ''; $('ex-items').innerHTML = ''; $('ex-notes').innerHTML = '';
  $('ex-code').textContent = 'Reading your setup…';
  $('ex-save').disabled = true;
  $('dlg-export').showModal();
  try {
    const r = L.current = await api('/api/list/current', {});
    $('ex-code').innerHTML = `Set code <b>${esc(r.set_code)}</b> · ${plural(r.chapters.length, 'chapter')} · ${plural(r.game_mods.length, 'game mod')} on`;
    $('ex-items').innerHTML = r.chapters.map((c) => `<li><span class="t"><span class="num">${c.package}</span>${esc(c.title)}</span><span class="badge">chapter ${c.chapter}</span></li>`).join('') +
      r.game_mods.map((g) => `<li><span class="t"><span class="num">◆</span>${esc(g.title)}</span><span class="badge mod">game mod · v${esc(g.version)}</span>` +
        (g.online !== 'same-set' ? `<span class="why">it keeps nobody out of an online room, so it is not part of the set code</span>` : '') + '</li>').join('') ||
      '<li><span class="t muted">No chapters installed and no game mods on: the list says just that.</span></li>';
    $('ex-files-label').textContent = `Include the files (${sizeText(r.files_size)}): one file to send, and the others need nothing else`;
    $('ex-notes').innerHTML = notesHtml(r.notes.concat(r.uncarried.length ? [`the list can't hold the files of ${r.uncarried.join(', ')}`] : []));
    $('ex-save').disabled = false;
  } catch (e) { $('ex-code').textContent = ''; $('ex-msg').textContent = e.message; }
}
$('ex-save').onclick = async () => {
  if (!L.current) return;
  $('ex-msg').textContent = '';
  try {
    const { path } = await api('/api/browse', { kind: 'save-list', initial: `HoD set ${L.current.set_code}.hodlist` });
    if (!path) return;
    $('ex-save').disabled = true;
    $('ex-msg').textContent = 'Saving…';
    const x = (await api('/api/list/export', { path, files: $('ex-files').checked })).result;
    $('ex-msg').innerHTML = `Saved <span class="muted">${esc(x.path)}</span> (${sizeText(x.size)}${x.files ? ', with ' + plural(x.files, 'file') : ''}; set code ${esc(x.set_code)}).`;
    status(`Mod list saved: ${x.path} (set code ${x.set_code})`);
  } catch (e) { $('ex-msg').textContent = 'Not saved: ' + e.message; }
  finally { $('ex-save').disabled = false; }
};
$('ex-close').onclick = () => $('dlg-export').close();
$('btn-export').onclick = openExport;

// Import: src is {path} (picked in the dialog) or, for a dropped file, the file itself (sent, then named by a token).
async function importFrom(src, file) {
  if (!L.state || !L.state.configured) { status('Set up OpenHoD first', true); openSetup(); return; }
  if ((changes().length || hmChanges().length) && !confirm('Importing a mod list replaces the changes you planned (nothing of them is installed yet). Go on?')) return;
  status('Reading the mod list…');
  try {
    const r = file ? await api('/api/list/upload?name=' + encodeURIComponent(file.name), file, true) : await api('/api/list/check', src);
    L.imp = { src: file ? { token: r.token } : src, report: r, name: file ? file.name : src.path.split(/[\\/]/).pop() };
    $('im-remove').checked = false;   // (taking packages out is the player's choice, each time)
    renderImport();
    if (!$('dlg-import').open) $('dlg-import').showModal();
    status(r.same ? `Your setup matches ${L.imp.name} already (set code ${r.current_code})` : `Mod list ${L.imp.name}: see what it sets up`);
  } catch (e) { status('Import: ' + e.message, true); }
}
async function recheckImport() {
  try { L.imp.report = await api('/api/list/check', L.imp.src); renderImport(); } catch (e) { $('im-msg').textContent = e.message; }
}
const IM_BADGE = { installed: ['ok', 'in your game'], have: ['ok', 'you have it'], 'in-file': ['new', "in the list's files"],
                   missing: ['bad', 'missing'], 'other-version': ['new', 'another version'], unusable: ['bad', "can't be on"],
                   'needs-files': ['new', 'needs your files'], declined: ['bad', "you don't have its files"] };
function imItem(t, st, what, why) {
  const [cls, label] = IM_BADGE[st] || ['', st];
  return `<li class="${esc(st)}"><span class="t">${t}</span><span><span class="badge">${esc(what)}</span> <span class="badge ${cls}">${esc(label)}</span></span>` +
    (why ? `<span class="why">${esc(why)}</span>` : '') + '</li>';
}
const imAdds = (r) => r.chapters.some((c) => c.status === 'in-file') || r.game_mods.some((g) => g.status === 'in-file');
function renderImport() {
  const r = L.imp.report, l = r.list;
  $('im-head').innerHTML = `<b>${esc(L.imp.name)}</b>: ${plural(l.chapters, 'chapter')}, ${plural(l.game_mods, 'game mod')}` +
    (l.files ? ', with their files' : ' (the list alone, without files)') + (l.made ? ` · made ${esc(l.made)}` : '') +
    `<br>Its set code <span class="code">${esc(l.set_code)}</span>, yours <span class="code">${esc(r.current_code)}</span>` +
    (r.same ? (r.current_code === l.set_code ? ': the same, your setup matches this list' : ': your setup matches this list as far as its tools can tell') : foldedNote(r) ? `<br>${esc(foldedNote(r))}` : '');
  $('im-items').innerHTML = r.chapters.map((c) => imItem(`<span class="num">${c.package}</span>${esc(c.title)}`, c.status, `chapter ${c.chapter}`, c.why)).join('') +
    r.game_mods.map((g) => imItem(`<span class="num">◆</span>${esc(g.title)}`, g.status === 'needs-files' && g.declined ? 'declined' : g.status,
      `game mod · v${g.version}`, g.why)).join('') ||
    '<li><span class="t muted">The list has no chapters and no game mods: importing it takes yours out and turns them off.</span></li>';
  const also = r.out.map((x) => `take ${esc(x.title)} out of the game (package ${x.package}, chapter ${x.chapter}: it is not in the list; it stays in your mod list)`)
    .concat(r.off.map((x) => `turn off the game mod ${esc(x.title)} (it is not in the list)`));
  $('im-changes').innerHTML = also.length ? '<b>Also</b><ul>' + also.map((t) => `<li>${t}</li>`).join('') + '</ul>' : '';
  $('im-remove-row').classList.toggle('hidden', !r.remove.length);
  $('im-remove-label').textContent = 'Take out now: ' + r.remove.map((x) => `${x.title} (package ${x.package})`).join(', ') +
    ". They are not in the list and not in the Mod Loader's list (installed by an earlier level editor, or without their mod file). Each is saved to a file first and stays in your mod list.";
  const notes = r.notes.slice(), lacking = (x) => ['missing', 'other-version', 'unusable'].includes(x.status);
  if (r.chapters.some(lacking) || r.game_mods.some(lacking)) notes.unshift('What is missing stays out, so your game will not match the list. Drop the missing files here: they are found by their hashes.');
  const own = r.game_mods.filter((g) => g.status === 'needs-files').map((g) => g.title);
  if (own.length) notes.unshift(`${own.join(', ')} need${own.length > 1 ? '' : 's'} files from your own games: Install and Only plan ask you for them first (what you can't give stays off).`);
  $('im-notes').innerHTML = notesHtml(notes);
  $('im-msg').textContent = L.state.game_running ? 'The game is running: close it to install (you can plan it now).' : '';
  $('im-install').textContent = imAdds(r) ? 'Add the files and install' : 'Install as in the list';
  $('im-install').disabled = L.state.game_running || r.same;
  $('im-plan').disabled = r.same;
}
// A list from older tools can name a game mod that is part of another now: its set code can't be reached here.
function foldedNote(r) {
  const f = r.folded || [];
  return f.length ? `The list is from older tools: ${f.join(' and ')} ${f.length > 1 ? 'are' : 'is'} part of Enhanced Level Editor ` +
    "Features now, so your set code can't be the list's. For the same code, ask its maker to save the list again with newer tools." : '';
}
async function imApply(install) {
  let r = L.imp.report;
  $('im-install').disabled = $('im-plan').disabled = true;
  try {
    if (imAdds(r)) {
      $('im-msg').textContent = 'Adding the files from the list…';
      r = L.imp.report = await api('/api/list/check', Object.assign({ add: true }, L.imp.src));
    }
    // (chapters whose enemies are built here: before anything changes, as by hand)
    await refresh();
    r = await imFiles(r);   // (files from the player's own games, for the list's mods that need them: asked now)
    const native = r.plan.mods.map((x) => (L.state.mods || []).find((m) => m.id === x.id))
      .filter((m) => m && !L.base[m.id] && (m.to_build || Object.keys(m.enemy_modules || {}).length));
    const leaving = leavingFolders(new Set(r.plan.mods.map((x) => x.id)))   // (installed chapters the list leaves out)
      .concat(install && r.remove.length && $('im-remove').checked ? r.remove.map((x) => x.folder) : []);
    const sofar = [];   // (each new chapter is checked against the ones before it in the list too)
    const refused = native.map((m) => { const why = emRefusal(m, sofar.slice(), leaving); sofar.push(...emEntries(m, m.title)); return [m, why]; })
      .filter(([, why]) => why);
    if (refused.length) { $('dlg-import').close(); status(refused.map(([m, why]) => `${m.title} cannot be installed here: ${why}`).join(' · '), true); return; }
    if (install && r.remove.length && $('im-remove').checked) {   // (Only plan it changes nothing)
      for (const x of r.remove) {
        $('im-msg').textContent = `Taking ${x.title} out of the game…`;
        await api(x.kind === 'editor' ? '/api/uninstall_editor' : '/api/uninstall', { package: x.package, folder: x.folder, keep: 'must' });
      }
    }
    L.stateText = null;
    await refresh();
    // The plan as in the list (what is missing stays out); game mods as listed, the others off.
    const ids = new Set((L.state.mods || []).map((m) => m.id)), hmIds = hmStored().order, ph = r.plan.hm;
    L.plan =r.plan.mods.filter((x) => ids.has(x.id)).map((x) => ({ id: x.id, package: x.package, chapter: x.chapter }));
    L.sel = null; L.selMod = null; L.selHm = null;
    L.hm = { order: ph.order.filter((id) => hmIds.includes(id)).concat(hmIds.filter((id) => !ph.order.includes(id))),
             on: Object.fromEntries(hmIds.map((id) => [id, !!ph.on[id]])),
             opts: Object.fromEntries(hmIds.map((id) => [id, ph.opts[id] || L.hmBase.opts[id] || {}])) };
    L.hmView = null;
    render();
    hmPreview();
    $('dlg-import').close();
    const want = r.list.set_code;
    // (what stays off because it lacks the player's own files, or can't run here: said plainly, every time)
    const cant = (r.cant || []).length ? ` Left off: ${r.cant.map((c) => c.text).join(' · ')}.` : '';
    const old = [foldedNote(r), r.older_note ? r.older_note[0].toUpperCase() + r.older_note.slice(1) + '.' : ''].filter(Boolean).join(' ');
    if (!install) { status(`Planned as in the list${old ? '' : ` (set code ${want})`}: see what Install will do below, then Install.${cant}`, !!cant); return; }
    const res = await runInstall();
    if (!res.ok) return;
    const cur = Object.assign({}, L.current = await api('/api/list/current', {}));
    L.codeKey = null; showCode();
    if (cur.codes) cur.set_code = cur.codes[r.list.way] || cur.set_code;   // (a list from older tools: this setup's code as they work it out)
    // (r.complete: every chapter and game mod of the list was found here, so nothing but the folded ones, or level settings
    // an older list can't name, differs)
    const differs = cur.set_code !== want && !(old && r.complete);
    status((cur.set_code === want ? `${res.msg}. Your setup matches the list: set code ${want}`
      : differs ? `${res.msg}. Your set code ${cur.set_code} is not the list's ${want}: import the list again to see what differs${old ? `. ${old}` : ''}`
      : `${res.msg}. The list is set up; your set code is ${cur.set_code}, not the list's ${want}. ${old}`) + cant,
      differs || !!cant);
  } catch (e) {
    $('im-msg').textContent = 'Import stopped: ' + e.message;
    status('Import stopped: ' + e.message, true);
    L.stateText = null;
    refresh().catch(() => {});
  } finally { if ($('dlg-import').open) renderImport(); }
}
$('im-install').onclick = () => imApply(true);
$('im-plan').onclick = () => imApply(false);
$('im-close').onclick = () => $('dlg-import').close();
$('btn-import').onclick = async () => {
  try { const { path } = await api('/api/browse', { kind: 'list' }); if (path) await importFrom({ path }); } catch (e) { status(e.message, true); }
};

// ---------------------------------------------------------------- why an official DLC isn't seen (error codes)
// A short code next to "not installed" (DLC-0 ... DLC-10, hodlib/dlcdiag.py; docs/research/DLC_ERROR_CODES.md): its
// tooltip says why the Mod Loader doesn't see that package and what to do. Players quote the code when asking for help.
function dlcCode(n) {
  const d = ((L.state || {}).dlc_diag || {})[String(n)];
  if (!d || !d.code) return '';
  // ("info": a normal state - not owned, not unpacked yet, a note - shown calm; else something to act on)
  return `<span class="badge dlc-code${d.level === 'info' ? ' info' : ''}" title="${esc(`${d.code}: ${d.title}.\n${d.text}`)}">${esc(d.code)}</span>`;
}

// ---------------------------------------------------------------- DLC package files named over 42 characters
// The older PC build installs such a file under its first 42 characters, then deletes and unpacks that copy again at
// every start (hodlib/gamepaths.py long_dlc_names). A banner above the panes names them; Fix names renames them.
function renderLongDlcNames(st) {
  const items = st.dlc_long_names || [], key = JSON.stringify(items);
  if (st.dlc_long_error && st.dlc_long_error !== L.dlcLongErr) status(st.dlc_long_error, true);
  L.dlcLongErr = st.dlc_long_error;
  let box = $('dlc-long');
  if (!items.length) { if (box) box.remove(); L.dlcLongKey = key; return; }
  if (box && key === L.dlcLongKey) return;
  L.dlcLongKey = key;
  if (!box) {
    box = document.createElement('div');
    box.id = 'dlc-long';
    box.className = 'dlc-long';
    document.querySelector('main').before(box);
  }
  // One line (what, which file, Fix names, Details); the explanation and the list open under Details.
  const fixable = items.filter((i) => i.fixable);
  box.innerHTML = `<div class="dlc-long-row"><b>DLC file name${items.length > 1 ? 's' : ''} too long</b>` +
    `<span class="dlc-long-file" title="${esc(items.map((i) => i.file).join('\n'))}"><code>${esc(items[0].file)}</code>` +
    `${items.length > 1 ? ` and ${items.length - 1} more: the game unpacks them` : ': the game unpacks it'} again at every start</span>` +
    (fixable.length ? `<button id="dlc-long-fix" title="Gives ${fixable.length > 1 ? 'these files their' : 'the file its'} short name in dlc_packages.txt ` +
      'first, then in the DLC folder (a copy of the list is kept first)">Fix names</button>' : '') +
    `<button id="dlc-long-more" class="ghost">${L.dlcLongOpen ? 'Hide' : 'Details'}</button></div>` +
    `<div class="dlc-long-details${L.dlcLongOpen ? '' : ' hidden'}">` +
    `${esc(st.dlc_long_note.charAt(0).toUpperCase() + st.dlc_long_note.slice(1))}.<ul>` + items.map((i) => `<li><code>${esc(i.file)}</code> (${i.bytes} characters` +
      `${i.id && i.id !== i.file ? ', ' + esc(i.id) : ''}${i.listed ? '' : ', not listed'}): installed as <code>${esc(i.installed)}</code>` +
      (i.fixable ? ` <span class="muted">— Fix names: ${esc(i.action)}</span>` : ` <span class="warn">— can't be fixed here: ${esc(i.why)}</span>`) +
      '</li>').join('') + '</ul></div>';
  if (fixable.length) $('dlc-long-fix').onclick = () => fixLongDlcNames(fixable);
  $('dlc-long-more').onclick = () => {
    L.dlcLongOpen = !L.dlcLongOpen;
    box.querySelector('.dlc-long-details').classList.toggle('hidden', !L.dlcLongOpen);
    $('dlc-long-more').textContent = L.dlcLongOpen ? 'Hide' : 'Details';
  };
}
async function fixLongDlcNames(fixable) {
  if (L.state.game_running) return status('Close the game first, then fix the names.', true);
  if (!confirm(`Fix ${fixable.length} DLC package file name${fixable.length > 1 ? 's' : ''}?\n\n` +
    fixable.map((i) => `${i.file}\n  → ${i.installed}: ${i.action}`).join('\n') +
    '\n\nThe game keeps the same DLC under the short name, and from its next start on keeps it installed between ' +
    'starts. Running that game\'s setup again brings the long name back: rename the file in the folder you give the ' +
    'setup too. A copy of dlc_packages.txt is kept next to it.')) return;
  try {
    const { result } = await api('/api/dlc/fix_names', { names: fixable.map((i) => i.file) });
    const probs = result.problems || [];
    status((result.fixed.length ? `Fixed ${result.fixed.map((f) => f.to).join(', ')}. ` : '') +
      `Copy of the old list: ${result.backup}` + (probs.length ? `. Not done: ${probs.join('; ')}` : ''), probs.length > 0);
  } catch (e) { status('Fix names: ' + e.message, true); }
  L.stateText = null;
  refresh().catch(() => {});
}

// Official DLC installed from a renamed file (hodlib/officialdlc.py): the game knows it all the same; its folder can get its own
// name here, and its old one back.
function renderDlcNames(st) {
  const n = st.dlc_names || { wrong: [], done: [] }, key = JSON.stringify(n);
  let box = $('dlc-names');
  if (!n.wrong.length && !n.done.length) { if (box) box.remove(); L.dlcNamesKey = key; return; }
  if (box && key === L.dlcNamesKey) return;
  L.dlcNamesKey = key;
  if (!box) {
    box = document.createElement('div');
    box.id = 'dlc-names';
    box.className = 'dlc-long dlc-names';
    document.querySelector('main').before(box);
  }
  const line = (items, what, buttons) => `<div class="dlc-long-row"><b>${what}</b>` +
    `<span class="dlc-long-file" title="${esc(items.map((i) => `${i.title}: ${i.folder} / ${i.name}`).join('\n'))}">` +
    `${esc(items.map((i) => i.title).join(', '))}</span>${buttons}</div>`;
  box.innerHTML = (n.wrong.length ? line(n.wrong, 'DLC under another name',
    '<button id="dlc-names-fix" title="The game plays them as they are. Their own folder names help other programs that read your DLC.">Give own names</button>' +
    '<button id="dlc-names-leave" class="ghost" title="Leave the folders as they are and don\'t ask again">Leave them</button>') : '') +
    (n.done.length ? line(n.done, 'DLC folders renamed',
      '<button id="dlc-names-back" title="The folders get their old names back">Undo</button>' +
      '<button id="dlc-names-seen" class="ghost" title="Hides this line, and Undo with it">OK</button>') : '');
  const on = (id, action, items) => { if ($(id)) $(id).onclick = () => dlcNames(action, items); };
  on('dlc-names-fix', 'rename', n.wrong);
  on('dlc-names-leave', 'leave', n.wrong);
  on('dlc-names-back', 'back', n.done);
  on('dlc-names-seen', 'seen', n.done);
}
async function dlcNames(action, items) {
  if (L.state.game_running && (action === 'rename' || action === 'back')) return status('Close the game first, then rename the DLC.', true);
  if (action === 'rename' && !confirm(`Give ${items.length} DLC folder${items.length > 1 ? 's their' : ' its'} own name?\n\n` +
    items.map((i) => `${i.title}\n  ${i.folder}\n  → ${i.name}`).join('\n') + '\n\nNothing in them changes. Undo gives the old names back.')) return;
  try {
    const { result } = await api('/api/dlc/names/' + action, { folders: items.map((i) => i.folder) });
    const text = (result.changed.length ? `${action === 'back' ? 'Old name back' : 'Renamed'}: ${result.changed.join(', ')}. ` : '') +
      (result.problems.length ? `Not done: ${result.problems.join('; ')}` : '');
    status(text, result.problems.length > 0);
  } catch (e) { status('DLC names: ' + e.message, true); }
  L.stateText = null;
  refresh().catch(() => {});
}

// The game state (running or not) changes outside this page: look again now and then.
setInterval(() => { if (!document.querySelector('dialog[open]')) refresh(true).catch(() => {}); }, 5000);
status('Reading your game and mods… (the first time this can take a minute)');   // (an empty page said nothing until then)
const FIRST_STATUS = $('status').textContent;
refresh().then(() => { if ($('status').textContent === FIRST_STATUS) status(''); }, (e) => status(e.message, true));

// ---------------------------------------------------------------- Online in a game that isn't OpenHoD (OpenHoD's window: forkonline.js)
$('btn-online').onclick = () => { $('on-msg').textContent = ''; $('dlg-online').showModal(); };
$('on-close').onclick = () => $('dlg-online').close();
$('on-install').onclick = async () => {
  $('on-msg').textContent = 'Looking for builds and your game files…';
  await $('btn-fork-install').onclick();   // (forkinstall.js; what goes wrong it says in Settings' window)
  if ($('dlg-forkinstall').open) $('dlg-online').close();
  else $('on-msg').textContent = $('su-msg').textContent;
};

// --- the live log (Mod log…): /api/proxylog tails the HoD proxy's log (proxylog.py); filtered here, never changed ---
const LG = { lines: [], offset: 0, start: 0, timer: null, mods: new Set(), busy: false, gen: 0, again: false };
const LG_RANK = { debug: 0, info: 1, engine: 1, proxy: 1, warn: 2, error: 3 };
function lgShown(l) {
  const mod = $('lg-mod').value, min = LG_RANK[$('lg-level').value], find = $('lg-find').value.toLowerCase();
  if (mod === '-' ? l.mod : mod && l.mod !== mod) return false;
  if ((LG_RANK[l.level] ?? 1) < min) return false;
  return !find || l.text.toLowerCase().includes(find);
}
function lgRender() {
  const out = $('lg-out'), shown = LG.lines.filter(lgShown).slice(-4000);
  out.innerHTML = shown.map((l) => `<span class="l-${esc(l.level)}">${esc(l.text)}</span>`).join('\n');
  if ($('lg-follow').checked) out.scrollTop = out.scrollHeight;
  const sel = $('lg-mod'), have = new Set([...sel.options].map((o) => o.value));
  for (const m of [...LG.mods].sort()) if (!have.has(m)) sel.add(new Option(m, m));
}
async function lgPoll() {
  if (LG.busy) { LG.again = true; return; }   // (one read at a time; a restart meanwhile reads again after it)
  LG.busy = true;
  LG.again = false;
  const gen = LG.gen;
  try {
    const ids = hmList().map((m) => m.id).join(',');
    const r = await api(`/api/proxylog?start=${LG.start}&offset=${LG.offset}&file=${encodeURIComponent(LG.file || '')}&mods=${encodeURIComponent(ids)}`);
    if (gen !== LG.gen) return;   // (the view restarted while this was read: its answer is another start's)
    if (r.reset) LG.lines = [];
    LG.offset = r.offset;
    LG.file = r.file;
    $('lg-mod').options[1].textContent = r.openhod ? 'OpenHoD\'s own lines' : 'the proxy\'s own lines';
    if (r.lines.length) {
      for (const l of r.lines) if (l.mod) LG.mods.add(l.mod);
      const w = LG.reload, said = w && r.lines.find((l) => l.text.includes(`${w.id}: reload ${w.seq}: `));
      if (said) { LG.reload = null; LG.note = said.text; }   // (the engine's answer to the last Reload, kept shown)
      LG.lines.push(...r.lines);
      if (LG.lines.length > 20000) LG.lines.splice(0, LG.lines.length - 20000);
      lgRender();
    }
    if (LG.note) { $('lg-msg').textContent = LG.note; return; }
    $('lg-msg').textContent = r.exists ? `${r.file}: ${(r.size / 1024).toFixed(1)} KB, written ${new Date(r.mtime * 1000).toLocaleString()}${LG.start ? '' : ' (read every second)'}`
      : `${r.file}: none yet (the game writes it when it starts${r.openhod ? '' : ' with the HoD proxy'})`;
  } catch (e) { if (gen === LG.gen) $('lg-msg').textContent = e.message; } finally {
    LG.busy = false;
    if (LG.again) lgPoll();
  }
}
function lgRestart() { LG.gen++; LG.lines = []; LG.offset = 0; LG.file = ''; LG.start = Number($('lg-start').value); lgRender(); lgPoll(); }
// Reload (spec v0.20 F): the running start's script mods with Debug on; the engine's answer shows here from the log
async function lgReloadList() {
  try {
    const r = await api('/api/hodmods/reloadable'), sel = $('lg-reload-mod'), was = sel.value;
    sel.innerHTML = '';
    for (const m of r.mods) sel.add(new Option(`${m.title} (${m.when === 'now' ? 'at once' : 'at the next stage start'})`, m.id));
    if (r.mods.some((m) => m.id === was)) sel.value = was;
    $('lg-reload-row').classList.toggle('hidden', !r.mods.length);   // (the class: .row's display wins over the attribute)
  } catch (e) { $('lg-reload-row').classList.add('hidden'); }
}
$('lg-reload').onclick = async () => {
  const id = $('lg-reload-mod').value;
  if (!id) return;
  $('lg-reload').disabled = true;
  try {
    const r = await api('/api/hodmods/reload', { id });
    LG.reload = { id, seq: r.seq };
    LG.note = `Reload ${r.seq} of ${id} asked (${r.changed.length ? r.changed.join(', ') : 'no file'} changed): ${r.when === 'now' ? 'at once' : 'at the next stage start'}; the game's answer shows here.`;
    $('lg-msg').textContent = LG.note;
    if (LG.start !== 0) { $('lg-start').value = '0'; lgRestart(); }
  } catch (e) { LG.note = e.message; $('lg-msg').textContent = e.message; } finally { $('lg-reload').disabled = false; }
};
$('btn-log').onclick = () => {
  $('dlg-log').showModal();
  LG.note = '';
  lgReloadList();
  lgRestart();
  clearInterval(LG.timer);
  LG.timer = setInterval(() => { if (LG.start === 0) lgPoll(); }, 1000);
};
$('lg-start').onchange = lgRestart;
for (const id of ['lg-mod', 'lg-level', 'lg-find']) $(id).oninput = lgRender;
$('lg-clear').onclick = () => { LG.lines = []; lgRender(); };
$('lg-copy').onclick = async () => {
  try { await navigator.clipboard.writeText(LG.lines.filter(lgShown).map((l) => l.text).join('\n')); $('lg-msg').textContent = 'Copied.'; } catch (e) { $('lg-msg').textContent = e.message; }
};
$('lg-close').onclick = () => $('dlg-log').close();
$('dlg-log').onclose = () => { clearInterval(LG.timer); LG.timer = null; };


// ---------------------------------------------------------------- overlaps (the conflict view: modloader/conflicts.py)
// What the game mods that are on, and the installed music packs, both change, pair by pair, with who wins where the
// Mod Loader decides it. Informational only: nothing here stops Start or touches online play.
function renderOverlaps() {
  const o = (L.state && L.state.overlaps) || { pairs: [], count: 0, refused: 0, notes: [] };
  const b = $('btn-overlaps');
  b.textContent = o.count ? `Overlaps (${o.count})…` : 'Overlaps…';
  b.classList.toggle('has', !!o.count);
  if (!$('dlg-overlaps').open) return;
  $('ov-head').textContent = o.count ? `${plural(o.count, 'pair')} of mods change the same things` +
    (o.refused ? ` (${o.refused} of them refused by the Mod Loader's own checks)` : '') + '.' :
    'No two game mods that are on (or installed music packs) change the same thing.';
  $('ov-items').innerHTML = o.pairs.map((p) => `<li class="${p.refused ? 'refused' : ''}"><span class="t">${esc(p.titles[0])} <span class="muted">and</span> ${esc(p.titles[1])}</span>` +
    `<span>${p.refused ? '<span class="badge bad">refused</span>' : ''}</span><ul>` +
    p.items.map((i) => `<li><span class="badge">${esc(i.label)}</span> ${esc(i.what)}` +
      `<br><span class="win">${i.winner ? 'Who wins: ' + esc(i.winner) : 'Who wins: not decided by the Mod Loader'}</span></li>`).join('') +
    '</ul></li>').join('');
  $('ov-notes').innerHTML = notesHtml(o.notes || []);
}
$('btn-overlaps').onclick = () => { $('dlg-overlaps').showModal(); renderOverlaps(); };
$('ov-close').onclick = () => $('dlg-overlaps').close();

// ---------------------------------------------------------------- mod profiles (modloader/profiles.py)
const PF = { sel: null };
const PF_STATE = { here: ['ok', 'here'], missing: ['bad', 'missing'], cant: ['bad', "can't be on"] };
function pfData() { return (L.state && L.state.profiles) || { profiles: [], current: null, ext: '.hodprofile' }; }
function renderProfiles() {
  const d = pfData(), ps = d.profiles || [];
  if (PF.sel && !ps.some((p) => p.name === PF.sel)) PF.sel = null;
  if (!PF.sel && ps.length) PF.sel = (ps.find((p) => p.name === d.current) || ps[0]).name;
  $('pf-list').innerHTML = ps.map((p) => {
    const tags = [p.matches ? '<span class="badge ok">matches now</span>' : '',
      p.missing ? `<span class="badge bad">${p.missing} missing</span>` : '',
      p.cant ? `<span class="badge bad">${p.cant} can't be on</span>` : ''].join(' ');
    const sel = p.name === PF.sel;
    return `<li class="${sel ? 'sel' : ''}" data-name="${esc(p.name)}"><span class="t"><b>${esc(p.name)}</b> <span class="muted">· ${plural(p.mods.length, 'game mod')}</span></span><span>${tags}</span>` +
      (sel ? `<span class="acts"><button type="button" class="primary" data-act="switch" title="Turn this profile's game mods on, in its order with its options, and the other game mods off">Switch to it</button>` +
        `<button type="button" class="ghost" data-act="update" title="Save the game mods on now into this profile">Save current into it</button>` +
        `<button type="button" class="ghost" data-act="rename">Rename…</button><button type="button" class="ghost" data-act="duplicate">Duplicate</button>` +
        `<button type="button" class="ghost" data-act="export">Export…</button><button type="button" class="danger" data-act="delete">Delete</button></span>` : '') + '</li>';
  }).join('') || '';
  const p = ps.find((x) => x.name === PF.sel);
  $('pf-detail').innerHTML = !ps.length ? '<span class="muted">No profiles yet: name the game mods on now and click Save current.</span>' :
    !p ? '' : !p.mods.length ? `<b>${esc(p.name)}</b>: no game mods (switching turns them all off).` :
      `<b>${esc(p.name)}</b>, in its order:<ul>` + p.mods.map((m) => {
        const [cls, label] = PF_STATE[m.state] || ['', m.state];
        const opts = Object.entries(m.options || {}).map(([k, v]) => `${k}=${v}`).join(', ');
        return `<li class="${esc(m.state)}">${esc(m.title)} <span class="badge ${cls}">${esc(label)}</span>` +
          (opts ? ` <span class="muted">(${esc(opts)})</span>` : '') + (m.why ? `<br><span class="muted">${esc(m.why)}</span>` : '') + '</li>';
      }).join('') + '</ul>';
}
async function pfDo(path, body, done) {
  $('pf-msg').textContent = '';
  try {
    const r = await api(path, body);
    await refresh();
    if (done) $('pf-msg').textContent = done(r);
    renderProfiles();
    return r;
  } catch (e) { $('pf-msg').textContent = e.message; return null; }
}
$('btn-profiles').onclick = () => {
  if (!L.state || !L.state.configured) { openSetup(); return; }
  $('pf-msg').textContent = '';
  $('dlg-profiles').showModal();
  renderProfiles();
};
$('pf-close').onclick = () => $('dlg-profiles').close();
$('pf-save').onclick = async () => {
  const name = $('pf-name').value.trim();
  if (!name) { $('pf-msg').textContent = 'Give the profile a name first.'; return; }
  const exists = pfData().profiles.some((p) => p.name.toLowerCase() === name.toLowerCase());
  if (exists && !confirm(`Replace the profile "${name}" with the game mods on now?`)) return;
  const r = await pfDo('/api/profiles/save', { name, replace: exists }, () => `Saved "${name}"` +
    (hmChanges().length ? ' (as installed: your planned game mod changes count once you click Install)' : '') + '.');
  if (r) { PF.sel = pfData().profiles.find((p) => p.name.toLowerCase() === name.toLowerCase())?.name || name; $('pf-name').value = ''; renderProfiles(); }
};
$('pf-list').onclick = async (ev) => {
  const li = ev.target.closest('li[data-name]');
  if (!li) return;
  const name = li.dataset.name, act = ev.target.closest('button[data-act]')?.dataset.act;
  if (!act) { PF.sel = name; renderProfiles(); return; }
  if (act === 'switch') {
    if (hmChanges().length && !confirm('Switching replaces the game mod changes you planned (nothing of them is installed yet). Go on?')) return;
    $('pf-msg').textContent = 'Switching…';
    status(`Switching to the profile ${name}…`);
    try {
      const r = await api('/api/profiles/switch', { name });
      L.hm = null; L.hmBase = null; L.hmView = null; hmTok++;   // (the game mods' plan starts again from what is stored)
      await refresh();
      const msg = `Switched to "${name}"` + (r.notes.length ? '. Note: ' + r.notes.join(' ') : '');
      $('pf-msg').textContent = msg; status(msg);
      renderProfiles();
    } catch (e) { $('pf-msg').textContent = 'Not switched: ' + e.message; status('Not switched: ' + e.message, true); }
  } else if (act === 'update') {
    if (!confirm(`Replace the profile "${name}" with the game mods on now?`)) return;
    await pfDo('/api/profiles/save', { name, replace: true }, () => `Saved the game mods on now into "${name}".`);
  } else if (act === 'rename') {
    const nn = prompt('New name for the profile', name);
    if (!nn || nn.trim() === name) return;
    const r = await pfDo('/api/profiles/rename', { name, new: nn.trim() }, () => `Renamed to "${nn.trim()}".`);
    if (r) { PF.sel = nn.trim(); renderProfiles(); }
  } else if (act === 'duplicate') {
    await pfDo('/api/profiles/duplicate', { name }, () => `Duplicated "${name}".`);
  } else if (act === 'delete') {
    if (!confirm(`Delete the profile "${name}"? (The game mods themselves stay as they are.)`)) return;
    await pfDo('/api/profiles/delete', { name }, () => `Deleted "${name}".`);
  } else if (act === 'export') {
    try {
      const { path } = await api('/api/browse', { kind: 'save-profile', initial: name.replace(/[<>:"/\\|?*]/g, '_') + pfData().ext });
      if (!path) return;
      const x = (await api('/api/profiles/export', { name, path })).result;
      $('pf-msg').textContent = `Exported "${x.name}" (${plural(x.mods, 'game mod')}) to ${x.path}`;
    } catch (e) { $('pf-msg').textContent = 'Not exported: ' + e.message; }
  }
};
$('pf-import').onclick = async () => {
  try {
    const { path } = await api('/api/browse', { kind: 'profile' });
    if (!path) return;
    const r = await pfDo('/api/profiles/import', { path }, (x) => {
      const miss = x.mods.filter((m) => m.state === 'missing').map((m) => m.title);
      return `Imported "${x.name}"` + (miss.length ? `; not in your Mod Loader: ${miss.join(', ')}` : '') + '.';
    });
    if (r) { PF.sel = r.name; renderProfiles(); }
  } catch (e) { $('pf-msg').textContent = 'Not imported: ' + e.message; }
};


// ---------------------------------------------------------------- Check for updates (modloader/modupdates.py)
// Only when the player clicks: GitHub's latest release of each mod that says where it is published ("published" in
// its manifest). Update downloads and adds it (the copy in use backed up first); Roll back puts that copy back.
const UPD = { res: {}, busy: '' };
function updLine(g) {
  if (g.broken || !g.published) return '';
  const r = UPD.res[g.id];
  if (UPD.busy === g.id) return '<span class="meta">Updating…</span>';
  if (!r) return '';
  const link = r.url && /^https:\/\/github\.com\//.test(r.url) ? ` · <a href="${esc(r.url)}" target="_blank" rel="noopener">release page</a>` : '';
  const can = r.state === 'update' && r.asset && r.asset.api;
  const rb = r.rollback && (r.rollback.backups || r.rollback.shipped) ? ` <button type="button" class="ghost upd-btn" data-upd-rollback="${esc(g.id)}" title="${r.rollback.backups ? 'Put back the copy that was in use before the last Update' : 'Take the added update away: the version that comes with the tools is used again'}">Roll back</button>` : '';
  return `<span class="meta upd ${esc(r.state)}">${r.state === 'update' ? '⬆ ' : r.state === 'error' ? '⚠ ' : ''}${esc(r.message)}${link}` +
    (can ? ` <button type="button" class="primary upd-btn" data-upd-install="${esc(g.id)}">Update to ${esc(r.latest)}</button>` : '') + rb + '</span>';
}
$('btn-updates').onclick = async () => {
  if (!L.state || !L.state.configured) { openSetup(); return; }
  const pub = hmList().filter((g) => !g.broken && g.published);
  if (!pub.length) { status('None of your game mods says where it is published, so there is nothing to check'); return; }
  $('btn-updates').disabled = true;
  status(`Checking ${plural(pub.length, 'game mod')} for updates on GitHub…`);
  try {
    const r = await api('/api/modupdates/check', {});
    UPD.res = r.results || {};
    const vals = Object.values(UPD.res), n = vals.filter((x) => x.state === 'update').length, bad = vals.filter((x) => x.state === 'error');
    status(n ? `${plural(n, 'update')} available (see the Mods list)` : bad.length ? 'Not checked: ' + bad[0].message : 'Your published game mods are up to date', !!bad.length && !n);
    render();
  } catch (e) { status('Check for updates: ' + e.message, true); } finally { $('btn-updates').disabled = false; }
};
$('mods').addEventListener('click', async (ev) => {
  const b = ev.target.closest('button[data-upd-install], button[data-upd-rollback]');
  if (!b) return;
  ev.stopPropagation();
  const id = b.dataset.updInstall || b.dataset.updRollback, title = hmTitle(id), r = UPD.res[id] || {};
  if (b.dataset.updInstall) {
    if (!confirm(`Download ${title} ${r.latest} from GitHub and add it in place of the version you have? (Your copy is backed up first, so Roll back can put it back.)`)) return;
    UPD.busy = id; render();
    try {
      const x = await api('/api/modupdates/install', { id });
      UPD.res[id] = Object.assign({}, r, { state: 'current', message: `updated to version ${x.version}`, rollback: { backups: x.backup ? 1 : 0, shipped: !x.backup } });
      status(`${title} updated to version ${x.version}` + (x.hodmod && x.hodmod.name_warnings && x.hodmod.name_warnings.length ? '. Note: ' + x.hodmod.name_warnings.join(' ') : ''));
    } catch (e) { status(`${title} not updated: ${e.message}`, true); }
    finally { UPD.busy = ''; await refresh().catch(() => {}); }
  } else {
    if (!confirm(`Put back the copy of ${title} that was in use before?`)) return;
    try {
      const x = await api('/api/modupdates/rollback', { id });
      delete UPD.res[id];
      status(`${title}: rolled back` + (x.version ? ` to version ${x.version}` : ' to the version that comes with the tools') + (x.notes && x.notes.length ? '. Note: ' + x.notes.join(' ') : ''));
    } catch (e) { status(`${title} not rolled back: ${e.message}`, true); }
    finally { await refresh().catch(() => {}); }
  }
}, true);
