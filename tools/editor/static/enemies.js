'use strict';
// The Enemy Maker (server side: tools/editor/enemymaker.py, hodlib/enemylib.py). Makes enemies kept in the editor's
// enemy library (projects/enemies), usable in any level through the level editor's "Custom enemies…" dialog.
const $ = (id) => document.getElementById(id);
$('em-form').addEventListener('submit', (e) => e.preventDefault());   // (Enter in a field never reloads the page)
const NAMES = {
  DLL_PSfishh: 'Fish Head', DLL_PSkillerf: 'Killer Fish', DLL_PSukobach: 'Ukoback', DLL_Region: 'Legion',
  DLL_PSgaibon: 'Gaibon', DLL_PsBeel: 'Beelzebub', DLL_PSanfauglir: 'Warg', DLL_PSberrigan: 'Slogra',
  DLL_FCzombi: 'R. Zombie', DLL_FClance: 'R. Black Knight', DLL_FCaxe: 'R. Axe-Man', DLL_FCpanther: 'R. Black Leopard',
  DLL_FCghost: 'R. Ghost', DLL_FCbat: 'R. Vampire Bat', DLL_FCbonep: 'R. Dragon Cannon', DLL_FCcrow: 'R. Raven',
  DLL_FCredskl: 'R. Red Skeleton', DLL_FCskl: 'R. Skeleton', DLL_FCwhitedra: 'R. Skele-Dragon', DLL_FCmeduhead: 'R. Medusa',
  DLL_FCnomi: 'R. Hunchback', DLL_FCfishman: 'R. Fish Man', DLL_FCaltair: 'R. Eagle', DLL_FCbigbat: 'R. Phantom Bat',
  DLL_FCmedusa: 'R. Queen Medusa', DLL_FCmummy: 'R. Mummy Man', DLL_FCfranc: 'R. The Creature', DLL_FCdeath: 'R. Grim Reaper',
  DLL_FcDracula: 'R. The Count', DLL_FuFugubara: 'Kung Fugu', DLL_FuHisyouka: 'Flying Flower', DLL_FuHannya: "Pejora's Mask",
  DLL_FuKetsugan: 'Peepilliary', DLL_FuHiguruma: 'Gyropyre', DLL_FuDokugan: 'Decapiclops', DLL_FuKyokotsu: 'Oxocutioner',
  DLL_FuRyukibi: 'Chimyriad', DLL_FuSimon: 'Hellmont', DLL_Ryukotsu: 'Ryukotsuki', DLL_FuHbsr: 'Fire Pillar',
};
// base-game (exe) classes the HoD proxy can run (hodlib/customenemies.BASE_GAME), by their wiki names
const BG_NAMES = {
  evil: 'Malachi', majo: 'Witch', fu_sg: 'Skeleton Gunman', spec00: 'Specter', disk00: 'Disc Armor', snip0: 'Lerajie',
  fm68: 'Merman', ya_skl: 'Skeleton', zombi: 'Zombie', axe_am: 'Axe Knight', halfh: 'Dead Warrior', nirus: 'Fleaman',
  sf_bor: 'Ghost', minoHD: 'Minotaur', matan0: 'Moldy Corpse', succ: 'Yorick', grasha: 'Glasya Labolas', sf_une: 'Une',
  imp: 'Imp', pros: 'Persephone', maze: 'Aliorumnas', cyupa: 'Cave Troll', sakyu: 'Succubus', YA_SK7: 'Nova Skeleton',
  ent: 'Treant', final: 'Final Guard', dula00: 'Dullahan', syoku: 'Man-eating Plant', frank: 'The Creature',
  frdm: 'Fire Demon', thdm: 'Thunder Demon', sedm: 'Sea Demon', boosk: 'Spittle Bone', oferia: 'Frozen Shade',
  wdrag: 'White Dragon', amala: 'Amalaric Sniper', armc02: 'Bat', eye: 'Peeping Eye', fu_he: 'Ectoplasm', harpy: 'Harpy',
  buer: 'Buer', troop: 'Gurkha Master', mimi00: 'Mimic',
  fafni: 'Gergoth', puppet: 'Puppet Master', last: 'Menace', brau: 'Brauner', death: 'Death',
  asyu: 'Astarte', x1dr00: 'Dracula',
};
// Base-game classes whose copies keep their base's values (hodlib/customenemies.BASE_GAME_BASE_STATS): Dracula's three
// forms take their own records, never the copy's
const BG_BASE_STATS = ['x1dr00'];
const BG_GROUP = 'Base game (HoD proxy, no build)';
const STATS = ['hp', 'attack', 'defense', 'defense2', 'points', 'common', 'rare', 'soul', 'soul_chance', 'common_chance', 'rare_chance'];
const S = { lib: null, index: null, cur: null, dirty: false, edits: 0, art: {}, sprite: null, raf: 0, t0: 0, spriteKey: '', spriteWait: 0 };

hostIsOpenHoD = () => !!(S.lib && S.lib.openhod);   // (hostwords.js)

async function api(path, opts) {
  opts = opts || {};
  if (opts.body) opts.headers = Object.assign({ 'Content-Type': 'application/json' }, opts.headers || {});
  const r = await fetch(path, opts);
  const j = await r.json().catch(() => ({ error: 'HTTP ' + r.status }));
  if (j.error) msRuntime.saw(j.message || j.error);
  if (!r.ok || j.error) throw Object.assign(new Error(j.message || j.error || 'HTTP ' + r.status), { code: j.error });
  return j;
}
const post = (path, body) => api(path, { method: 'POST', body: JSON.stringify(body || {}) });
function esc(t) { return String(t).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`); }
function status(msg, err) { $('status').textContent = hostWords(msg); $('status').classList.toggle('err', !!err); }
const baseName = (b) => NAMES[b] || BG_NAMES[b] || b;
const isBg = (b) => !!(S.lib && (S.lib.basegame || []).some((x) => x.name === b));
const bgCaps = (b) => (S.lib && (S.lib.basegame || []).find((x) => x.name === b)) || null;
function readFile(f, how) {
  return new Promise((ok, bad) => { const r = new FileReader(); r.onload = () => ok(r.result); r.onerror = bad; r[how || 'readAsDataURL'](f); });
}

// ---------------------------------------------------------------- loading
async function loadLib(keep) {
  S.lib = await api('/api/enemylib');
  hostWordsPage();
  const bases = S.lib.bases.slice().sort((a, b) => a.dlc.localeCompare(b.dlc) || baseName(a.name).localeCompare(baseName(b.name)));
  const groups = {};
  for (const b of bases) (groups[b.dlc] = groups[b.dlc] || []).push(b);
  // (the base-game classes last: no module, the HoD proxy runs them)
  groups[BG_GROUP] = (S.lib.basegame || []).slice().sort((a, b) => baseName(a.name).localeCompare(baseName(b.name)));
  const keepBase = $('em-base').value;
  $('em-base').innerHTML = Object.entries(groups).filter(([, list]) => list.length).map(([dlc, list]) => `<optgroup label="${esc(hostWords(dlc))}">` + list.map((b) =>
    `<option value="${esc(b.name)}"${b.installed ? '' : ' disabled'}>${esc(baseName(b.name))}${b.boss ? ' (boss)' : ''}${b.basegame ? ' · base game' : ''}${b.installed ? '' : ' (not installed)'}</option>`).join('') + '</optgroup>').join('');
  if (keepBase && [...$('em-base').options].some((o) => o.value === keepBase)) $('em-base').value = keepBase;
  baseKind();
  $('em-game').textContent = gameLine();
  $('em-rom').classList.toggle('hidden', !S.lib.rom_import);   // (no enemy comes with its behaviour yet: nothing to import)
  renderList();
  if (keep && S.cur) {
    const e = S.lib.enemies.find((x) => x.id === S.cur.id);
    if (e && !S.dirty) select(e.id);
  }
}
// The status line: which recomps modules can be built for here, and whether that covers the game in use.
function gameLine() {
  const lib = S.lib;
  if (lib.openhod && lib.dlc_copies && lib.script_enemies) return 'Game in use: OpenHoD. It runs the enemies made here without a build (one that needs a build says so).';
  const can = Object.entries(lib.profiles).filter(([, p]) => !p.available).map(([, p]) => p.title);
  const game = lib.openhod ? 'Game in use: OpenHoD. ' : '';
  const forGame = lib.game_profile && lib.profiles[lib.game_profile] && !lib.profiles[lib.game_profile].available;
  let line = game + (can.length ? `Modules can be built here for: ${can.join(' and ')}.` : 'Modules cannot be built here: variants only.');
  if (lib.game_profile && can.length) line += forGame ? ' Clones can be built for the game in use.' : ' Not for the game in use.';
  return line;
}
// "From scratch" needs no base (the base menu hides); a base-game class has one kind (no module, no variant): the kind
// menu says so while one is picked.
function baseKind() {
  const thing = $('em-kind').value === 'thing', own = thing || $('em-kind').value === 'own', bg = !own && isBg($('em-base').value);
  $('em-base-l').classList.toggle('hidden', own);
  // (a base-game base makes a base-game copy whatever is picked: module and variant are greyed, From scratch stays)
  for (const o of $('em-kind').querySelectorAll('option[value="clone"], option[value="variant"]')) o.disabled = bg;
  $('em-new').textContent = thing ? 'New object' : 'New enemy';
  $('em-kind').title = thing ? 'A barrel, a table, a crate: something players pick up, throw and break, with your own pictures' : own ? 'A brand-new enemy: your own pictures, frames, animations and behaviour (no base enemy)'
    : bg ? hostWords('An enemy made from a base-game enemy needs no module: the HoD proxy runs it (its AI and colours too)') : 'How the new enemy is made';
}
$('em-base').addEventListener('change', baseKind);
$('em-kind').addEventListener('change', baseKind);
async function loadIndex() {
  if (!S.index) S.index = await api('/api/index');
  return S.index;
}
function renderList() {
  const list = S.lib.enemies;
  $('em-count').textContent = list.length ? `(${list.length})` : '';
  $('em-list').innerHTML = list.map((e) => e.error ? `<li class="muted" title="${esc(e.error)}">${esc(e.id)}: damaged</li>` :
    `<li data-id="${e.id}" class="${S.cur && S.cur.id === e.id ? 'active' : ''}"><span class="nm">${esc(e.name)}<span class="sub">${e.kind === 'own' ? (e.own.object ? 'object · ' : 'made from scratch · ') + esc(e.own.name) : esc(baseName(e.base))}` +
    `${e.kind === 'clone' ? ' · ' + esc(e.clone.name) : ''}</span></span><span class="tag ${e.kind}">${e.kind === 'clone' ? 'module' : e.kind === 'basegame' ? 'base game' : e.kind === 'own' ? (e.own.object ? 'object' : 'from scratch') : 'variant'}</span></li>`).join('') ||
    '<li class="muted">None yet</li>';
}
$('em-list').onclick = (ev) => { const li = ev.target.closest('li[data-id]'); if (li) select(li.dataset.id); };

// ---------------------------------------------------------------- editing
async function select(id) {
  if (S.dirty && S.cur && S.cur.id !== id && !confirm(`${S.cur.name} has unsaved changes. Leave them?`)) return;
  const e = S.lib.enemies.find((x) => x.id === id);
  if (!e || e.error) return;
  S.cur = JSON.parse(SAVING.get(id) || JSON.stringify(e));   // (its save still runs: what is being saved, the library has the older values)
  setDirty(false);
  renderList();
  await renderForm();
}
function setDirty(v) { S.dirty = v; if (v) S.edits++; $('em-dirty').textContent = v ? 'unsaved changes' : ''; }
function edit(fn) { fn(S.cur); setDirty(true); }

async function renderForm() {
  const e = S.cur;
  $('em-empty').classList.toggle('hidden', !!e);
  $('em-form').classList.toggle('hidden', !e);
  $('em-look').classList.toggle('hidden', !e || e.kind === 'own');   // (made from scratch: its own tabs, enemies_own.js)
  if (!e) return;
  const ix = await loadIndex();
  $('f-name').value = e.name;
  $('f-desc').value = e.desc || '';
  $('f-kind').textContent = e.kind === 'clone' ? 'own module' : e.kind === 'basegame' ? 'base game' : e.kind === 'own' ? 'from scratch' : 'variant';
  $('f-kind').className = 'tag ' + e.kind;
  $('f-base').textContent = e.kind === 'own' ? `made from scratch · game name ${e.own.name}${e.own.image_base ? ` · guest address ${e.own.image_base}` : ''}` :
    `moves like ${baseName(e.base)}` + (e.kind === 'clone' ? ` · game name ${e.clone.name}${e.clone.image_base ? ` · guest address ${e.clone.image_base}` : ''}` :
    e.kind === 'basegame' ? hostWords(' · needs the HoD proxy, no build needed') : '');
  for (const el of document.querySelectorAll('#f-stats input[data-k]')) el.value = e[el.dataset.k] ?? 0;
  const items = '<option value="0">nothing</option>' + Object.entries(groupItems(ix.items)).map(([kind, list]) =>
    `<optgroup label="${esc(kind)}">` + list.map((it) => `<option value="${it.id >>> 0}">${esc(it.name)}${it.package ? ' (DLC)' : ''}</option>`).join('') + '</optgroup>').join('');
  for (const k of ['common', 'rare']) { const s = document.querySelector(`.em-drops select[data-k="${k}"]`); s.innerHTML = items; setSel(s, e[k] || 0); }
  const souls = '<option value="0">nothing</option>' + ix.items.filter((it) => it.kind === 'soul').map((it) => `<option value="${it.id >>> 0}">${esc(it.name)}</option>`).join('');
  const ss = document.querySelector('.em-drops select[data-k="soul"]'); ss.innerHTML = souls; setSel(ss, e.soul || 0);
  for (const el of document.querySelectorAll('.em-drops input[data-c]')) el.value = (e[el.dataset.c] || 0) / 10;
  const r = e.resist || new Array(11).fill(0);
  $('f-resist').innerHTML = S.lib.elements.map((n, i) => `<label>${esc(n)}<input type="number" min="-100" max="100" step="5" data-i="${i}" value="${r[i] | 0}" class="${r[i] < 0 ? 'weak' : r[i] > 0 ? 'strong' : ''}"></label>`).join('');
  $('f-bestiary').checked = e.bestiary !== false;
  $('f-grab').value = e.can_grab === 'yes' || e.can_grab === 'no' ? e.can_grab : '';
  const assets = ix._assets || [];
  $('f-portrait').innerHTML = `<option value="">${e.kind === 'own' ? 'its first frame, enlarged' : 'the base\'s (in its colours)'}</option>` + (e.portrait ? `<option value="${esc(e.portrait)}">${esc(e.portrait)}</option>` : '');
  $('f-portrait').value = e.portrait || '';
  renderLocked();
  renderFuma();
  renderGravity();
  renderBoss();
  renderSounds();
  // (a copy of a DLC enemy needs a build only beside another of the big bosses, on a game that doesn't move the second: dlccopies.crowded)
  $('em-build').classList.toggle('hidden', !!(e.own && e.own.object) || e.kind !== 'own' && !(e.kind === 'clone' && (!S.lib.dlc_copies || ownBuild(e) || (BOSS_BASES.includes(e.base) && !S.lib.big_bosses))));   // (made from scratch: built whole, M4)
  renderModules();
  renderIdent();
  $('em-log').classList.toggle('hidden', BUILDING.logFor !== e.id);   // (the last build's log stays with its enemy)
  if (e.kind !== 'own') await renderArt();
}
// Dracula's copies (BG_BASE_STATS): stats, drops, resistances and the Compendium entry stay the base's (shown, locked)
function renderLocked() {
  const e = S.cur, locked = e.kind === 'basegame' && BG_BASE_STATS.includes(e.base);
  for (const el of document.querySelectorAll('#f-stats input, .em-drops select, .em-drops input, #f-resist input, #f-bestiary, #f-portrait, #f-portrait-file'))
    el.disabled = locked;
  $('f-locked-note').classList.toggle('hidden', !locked);
  $('f-locked-note').textContent = locked ? 'A copy of Dracula fights with his own stats, drops and resistances: his three forms take their own ' +
    'records, never the copy\'s. So these stay as his and are locked, and it has no Compendium entry of its own (its defeats count for Dracula). ' +
    'What it can change: where he appears, and whether he is the stage\'s boss (his forms play the boss music either way).' : '';
}
// Oxocutioner, Chimyriad and Decapiclops (the Fuma trio): the stock ones and their variants wait forever for their partners at
// the Fuma stage's own points (game memory read 2026-12-03); a clone runs their own AI anywhere (FUMA_TRIO_LINK.md)
const FUMA_TRIO = ['DLL_FuKyokotsu', 'DLL_FuRyukibi', 'DLL_FuDokugan'];
function renderFuma() {
  const e = S.cur, on = FUMA_TRIO.includes(e.base) && (e.kind === 'variant' || e.kind === 'clone'), el = $('f-fuma-note');
  el.classList.toggle('hidden', !on);
  el.classList.toggle('err', on && e.kind === 'variant');
  el.textContent = !on ? '' : e.kind === 'variant'
    ? `A variant of ${baseName(e.base)} never acts outside the Fuma stage: like the original, it waits forever for its partner bosses at that ` +
      `stage's own positions. Make an own module (clone) instead, or use "${baseName(e.base)} (Fixed Clone)" from the Level Editor's Custom enemies dialog.`
    : `A clone of the Fuma trio works in any stage (with "Its base's own AI" or "plus mine"): it waits for a player in its room and needs no ` +
      `partners; with other trio clones in the level it fights alongside them and absorbs a beaten partner's head. Made the stage's boss, ` +
      `the stage clears when the last trio clone made a boss in the level is beaten.`;
}
function groupItems(items) { const g = {}; for (const it of items) (g[it.kind] = g[it.kind] || []).push(it); return g; }
function setSel(sel, id) {
  sel.value = String(id >>> 0);
  if (sel.value !== String(id >>> 0)) { sel.insertAdjacentHTML('afterbegin', `<option value="${id >>> 0}">Unknown item 0x${(id >>> 0).toString(16)}</option>`); sel.value = String(id >>> 0); }
}
// A copy of a DLC enemy that needs a build also where the game runs copies on the official module (dlccopies.loops, as it was saved)
const ownBuild = (e) => !!(S.lib.enemies.find((x) => x.id === e.id) || {}).own_build;
const AGAIN = 'This version of OpenHoD needs this enemy built again once: the update changed the part of the game it plugs into. Press Build modules.';
function renderModules() {
  const e = S.cur;
  if (e.kind === 'own') { $('em-modules').textContent = ownBuildLine(e); return; }
  if (e.kind === 'basegame') { $('em-modules').textContent = hostWords('No module and nothing to build: the HoD proxy (dxgi.dll) runs it, with its AI and colours, on both recomps. The editor and the Mod Loader put the proxy next to the game.'); return; }
  if (e.kind !== 'clone') { $('em-modules').textContent = 'A variant needs no module.'; return; }
  if (S.lib.dlc_copies && !ownBuild(e)) { $('em-modules').textContent = `Nothing to build: OpenHoD runs it on the official DLC's own ${baseName(e.base)}. Players need that DLC; without it the enemy is left out of the level.`; return; }
  const lib = S.lib.enemies.find((x) => x.id === e.id) || {};
  const have = lib.modules || [];
  const titles = Object.fromEntries(Object.entries(S.lib.profiles).map(([k, p]) => [k, p.title]));
  $('em-modules').textContent = (lib.modules_other_sdk || []).length ? AGAIN : have.length ? `Modules built for: ${have.map((p) => titles[p] || p).join(', ')}.` +
    (have.length < 2 && !S.lib.openhod ? ' Players of the other recomp cannot use this enemy until it is built for theirs.' : '') +
    ((lib.modules_old_engine || []).length ? ' Built with another version of the AI engine than these tools: Build modules again to use this one.' : '') :
    'No module built yet: press Build modules before using it in a level.';
}
// Made from scratch: its build in words (hodlib/scratch/ownedit.build_state, as the library lists it).
function ownBuildLine(e) {
  const lib = S.lib.enemies.find((x) => x.id === e.id) || {}, st = lib.build || {};
  const titles = Object.fromEntries(Object.entries(S.lib.profiles).map(([k, p]) => [k, p.title]));
  const ok = (st.modules || []).filter((p) => !(st.modules_stale || []).includes(p));
  if (e.own.object) return 'Nothing to build.' + (S.dirty ? ' (Unsaved changes: save them before you use it in a level.)' : '');
  const head = 'Made from scratch: pictures in Art, pivots and boxes in Frames, animations in Animations, how it moves in Behaviour. ';
  if (S.lib.script_enemies && (!st.built || st.stale || !ok.length)) return head + 'Nothing to build: the game runs it from its script.' + (S.dirty ? ' (Unsaved changes: save them before you use it in a level.)' : '');
  if (!st.built) return head + 'Not built yet: press Build modules (it makes its art, its own module and the host library for each recomp, about a minute).';
  if (st.stale) return head + `Its build is out of date (${st.why || 'changed since'}): press Build modules again before testing it or using it in a level.`;
  if ((lib.modules_other_sdk || []).length) return head + AGAIN;
  if (!ok.length) return head + 'Built, but with no host library yet: press Build modules.';
  return head + `Built for: ${ok.map((p) => titles[p] || p).join(', ')}.` + (ok.length < 2 && !S.lib.openhod ? ' Players of the other recomp cannot use it until it is built for theirs.' : '') +
    (S.dirty ? ' (Unsaved changes: Build saves them first.)' : '');
}
// Made from scratch: '' when Test / Preview in game can use it (a current build for the game in use), else what to do.
function ownReady(e) {
  if (S.lib.script_enemies) return '';   // (the server says it when something is missing: scriptenemies.describe)
  const st = (S.lib.enemies.find((x) => x.id === e.id) || {}).build || {};
  if (!st.built) return 'Build it first (Build modules)';
  if (st.stale) return `Its build is out of date (${st.why || 'changed since'}): Build modules again first`;
  const ok = (st.modules || []).filter((p) => !(st.modules_stale || []).includes(p)), g = S.lib.game_profile;
  if (g ? !ok.includes(g) : !ok.length) return 'Build its module for the game in use first (Build modules)';
  return '';
}
$('f-name').oninput = () => edit((e) => { e.name = $('f-name').value.slice(0, 40); });
$('f-desc').oninput = () => edit((e) => { e.desc = $('f-desc').value.slice(0, 120); });
$('f-bestiary').onchange = () => edit((e) => { e.bestiary = $('f-bestiary').checked; });
// Can be grabbed (OpenHoD's enemy grab, hodlib/enemygrab.py): the enemy's "can_grab" "yes" | "no"; default = the key absent
$('f-grab').onchange = () => edit((e) => { const v = $('f-grab').value; if (v === 'yes' || v === 'no') e.can_grab = v; else delete e.can_grab; });
// Its own gravity (hodlib/customenemies.clean_gravity): a multiplier of its base's own gravity scale (+232), which the
// game's collision code applies; absent = as its base. Clones and base-game ones with collision of their own only.
const GRAV_MIN = 0.25, GRAV_MAX = 3;
function renderGravity() {
  const e = S.cur, caps = e.kind === 'basegame' ? bgCaps(e.base) : null;
  const can = e.kind === 'clone' || (e.kind === 'basegame' && !!caps && caps.collides !== false && !caps.data_only);
  $('f-grav-sec').classList.toggle('hidden', e.kind === 'variant' || e.kind === 'own');
  $('f-gravity').disabled = !can;
  $('f-gravity-reset').disabled = !can || e.gravity === undefined;
  $('f-gravity').value = can && typeof e.gravity === 'number' ? e.gravity : '';
  $('f-gravity').classList.remove('err');
  const own = (caps && caps.gravity) || 1, k = typeof e.gravity === 'number' ? e.gravity : 1;
  $('f-gravity-base').textContent = !can ? '' : own !== 1 ? `${baseName(e.base)}'s own gravity is ×${own}: it falls at ×${Math.round(own * k * 1000) / 1000} of a normal enemy`
    : k !== 1 ? `it falls at ×${k} of its base` : 'as its base';
  $('f-gravity-note').textContent = e.kind === 'basegame' && !can && caps && caps.data_only ? `A copy of ${baseName(e.base)} is data only: no gravity of its own.`
    : e.kind === 'basegame' && !can ? `${baseName(e.base)} has no collision of its own, so the game's gravity never acts on it: no gravity of its own.`
    : 'How strongly the game pulls it down while it is in the air (the game\'s own gravity scale): 0.5 floats down at half the pull, 2 falls twice as hard. ' +
      'Jumps in its AI still rise the height asked (a strong gravity may cap the highest ones). ' +
      (e.kind === 'clone' ? 'It acts while the game\'s gravity is on for it (a flyer only after "walls on" and "gravity on").' + (S.lib.dlc_copies ? '' : ' Needs modules built by these tools: Build modules after an update.')
        : hostWords('Set by the HoD proxy on this enemy only, never on the original.'));
}
// The stage's boss or not, for a clone (clone.boss: built into its module's code, hodlib/enemyclone.clone_fixes) or a
// base-game copy (boss: the HoD proxy sets its boss byte +0xEC); absent = as its base. Gergoth's copies may also keep
// the floor (floor_break false: the proxy marks his fall done). An enemy made from scratch keeps own.boss (true only:
// built into its module, hodlib/scratch/guestlib EnemySpec.boss).
const BOSS_BASES = ['DLL_FcDracula', 'DLL_PsBeel', 'DLL_Region', 'DLL_Ryukotsu'];
const BG_BOSS_BASES = ['fafni', 'puppet', 'last', 'brau', 'death', 'asyu', 'x1dr00'];
function bossOf(e) {   // [the setting's holder, its base is a boss]
  return e.kind === 'clone' ? [e.clone || {}, BOSS_BASES.includes(e.base)] : e.kind === 'own' ? [e.own || {}, false]
    : [e, BG_BOSS_BASES.includes(e.base)];
}
function renderBoss() {
  const e = S.cur, can = e.kind === 'clone' || e.kind === 'basegame' || e.kind === 'own';
  $('f-boss-sec').classList.toggle('hidden', !can);
  if (!can) return;
  const [h, baseBoss] = bossOf(e);
  const boss = typeof h.boss === 'boolean' ? h.boss : baseBoss;
  const how = e.kind === 'clone' ? (S.lib.dlc_copies ? '' : 'Needs its modules built again (Build modules) after a change.')
    : e.kind === 'own' ? 'Built into its module: build it again after a change. A boss needs a boss chest in the level (it appears when the boss is beaten).'
    : hostWords('Set by the HoD proxy on this enemy only, never on the original.');
  $('f-boss').checked = boss;
  // (a base-game copy whose class is not on the boss-byte list, hodlib/bossbyte.py: the proxy writes no boss byte)
  const caps = e.kind === 'basegame' ? bgCaps(e.base) : null, noByte = boss && !baseBoss && !!caps && caps.boss_byte === false;
  $('f-boss-note').textContent = noByte
    ? `The boss byte doesn't apply to ${baseName(e.base)}'s class: it is a normal enemy to the game: normal HP, and no intro, boss slot or stage clear from this setting. To make its class the stage's boss, tick Stage boss on its placement in the Level Editor).`
    : (boss
    ? (baseBoss ? 'Like its base: the boss of the stage (beating it clears the stage). '
      : 'Made a boss: the first boss the stage creates is its boss (the intro and its Boss tag, and beating it clears the stage). ' +
        'Put it first among the bosses of the level, in a room players walk into. ')
    : (baseBoss ? 'A mini-boss: it fights like its base but is a normal enemy to the game. Beating it does not clear the stage, and a stage can have several. '
      : e.kind === 'own' ? 'A normal enemy. ' : 'A normal enemy, like its base. ')) + how +
    // (Puppet Master copies run his own code: iron maidens report to the stage's boss only, docs/research/ai_copies/puppet.md)
    (e.kind === 'basegame' && e.base === 'puppet' ? (boss
      ? ' In the level he needs iron maidens (Boss uses it on) on the floor about 100 px to each side of him; Check level in the Level Editor tells you.'
      : ' Iron maidens serve only the stage\'s boss, so as a mini-boss he never gets one and stops attacking after his first iron-maiden try (3 picks in 5).') : '');
  const fl = e.kind === 'basegame' && e.base === 'fafni';
  $('f-floor-lbl').classList.toggle('hidden', !fl);
  if (fl) $('f-floor').checked = e.floor_break !== false;
}
$('f-boss').onchange = () => {
  const on = $('f-boss').checked, dies = on && S.cur.kind === 'own' && (S.cur.own || {}).death_anim != null;
  edit((e) => {
    if (e.kind === 'clone') e.clone = Object.assign({}, e.clone);
    if (e.kind === 'own') e.own = Object.assign({}, e.own);
    const [h, baseBoss] = bossOf(e);
    if (on === baseBoss) delete h.boss; else h.boss = on;
  });
  renderBoss();
  if (dies) status('A boss doesn\'t show its death animation: it is gone at once when it dies. The animation is kept for when it is no boss');
};
$('f-floor').onchange = () => {
  const on = $('f-floor').checked;
  edit((e) => { if (on) delete e.floor_break; else e.floor_break = false; });
  renderBoss();
};
function setGravity(v) {
  edit((e) => { if (v === null || v === 1) delete e.gravity; else e.gravity = v; });
  renderGravity();
  if (typeof aiCheckSoon === 'function') aiCheckSoon();   // (the preview's jumps and falls use it)
}
$('f-gravity').addEventListener('input', () => {
  const t = $('f-gravity'), raw = t.value.trim();
  if (raw === '') { setGravity(null); return; }
  const v = Math.round(+raw * 100) / 100;
  const ok = Number.isFinite(v) && v >= GRAV_MIN && v <= GRAV_MAX;
  t.classList.toggle('err', !ok);
  if (!ok) return;
  edit((e) => { if (v === 1) delete e.gravity; else e.gravity = v; });
  $('f-gravity-reset').disabled = S.cur.gravity === undefined;
  if (typeof aiCheckSoon === 'function') aiCheckSoon();
});
$('f-gravity').addEventListener('change', () => { if (!$('f-gravity').classList.contains('err')) renderGravity(); });   // (a bad value stays shown, marked)
$('f-gravity-reset').onclick = () => setGravity(null);
$('em-form').addEventListener('input', (ev) => {
  const t = ev.target;
  if (t.matches('#f-stats input[data-k]')) { const v = Math.round(+t.value); if (Number.isFinite(v) && v >= +t.min && v <= +t.max) edit((e) => { e[t.dataset.k] = v; }); }
  else if (t.matches('.em-drops input[data-c]')) { const v = Math.round(+t.value * 10); if (Number.isFinite(v) && v >= 0 && v <= 1000) edit((e) => { e[t.dataset.c] = v; }); }
  else if (t.matches('#f-resist input')) {
    const v = Math.round(+t.value);
    if (Number.isFinite(v) && v >= -100 && v <= 100) { edit((e) => { e.resist = (e.resist || new Array(11).fill(0)).slice(); e.resist[+t.dataset.i] = v; }); t.className = v < 0 ? 'weak' : v > 0 ? 'strong' : ''; }
  }
});
$('em-form').addEventListener('change', (ev) => {
  const t = ev.target;
  // (a number typed past its limits: the nearest one it can have, shown and kept; while typing, only its first digits
  // were taken. An empty box shows the value it has.)
  const stat = t.matches('#f-stats input[data-k]'), chance = t.matches('.em-drops input[data-c]'), res = t.matches('#f-resist input');
  if (stat || chance || res) {
    const e = S.cur, k = stat ? t.dataset.k : t.dataset.c, unit = chance ? 10 : 1;
    const now = res ? (e.resist || [])[+t.dataset.i] || 0 : e[k] || 0;
    const raw = String(t.value).trim() === '' ? NaN : Math.round(+t.value * unit);
    const v = Number.isFinite(raw) ? Math.min(Math.max(raw, +t.min * unit), +t.max * unit) : now;
    if (v !== now) edit((x) => { if (res) { x.resist = (x.resist || new Array(11).fill(0)).slice(); x.resist[+t.dataset.i] = v; } else x[k] = v; });
    t.value = v / unit;
    if (res) t.className = v < 0 ? 'weak' : v > 0 ? 'strong' : '';
  }
  if (t.matches('.em-drops select[data-k]')) edit((e) => { e[t.dataset.k] = (+t.value) >>> 0; });
  if (t.id === 'f-portrait') edit((e) => { if (t.value) e.portrait = t.value; else delete e.portrait; });
});
$('f-portrait-file').onchange = async () => {
  const f = $('f-portrait-file').files[0];
  $('f-portrait-file').value = '';
  if (!f || !S.cur) return;
  const id = S.cur.id;
  try {
    const data = await readFile(f);
    const name = (f.name.replace(/[^A-Za-z0-9_\-. ]/g, '_').replace(/\.(png|jpe?g)$/i, '') || 'enemy').slice(0, 50) + (/\.jpe?g$/i.test(f.name) ? '.jpg' : '.png');
    const r = await post('/api/asset', { name, image: data });
    if (!S.cur || S.cur.id !== id) { status('The picture was not added: another enemy was picked meanwhile', true); return; }
    edit((e) => { e.portrait = r.name; });
    $('f-portrait').innerHTML = `<option value="">the base's (in its colours)</option><option value="${esc(r.name)}">${esc(r.name)}</option>`;
    $('f-portrait').value = r.name;
    status(`Bestiary picture: ${r.name} (fitted into the game's 384×272)`);
  } catch (err) { status('The picture could not be added: ' + err.message, true); }
};

// ---------------------------------------------------------------- its own sounds (hodlib/enemysounds.py)
// Clones, base-game copies (not bosses) and enemies made from scratch keep "sounds": [{name, file, heard?}] (WAV files in
// projects/assets); the script plays one with `sound "NAME"` (an enemy made from scratch also on a hit, its death and
// its shots: enemies_own.js "Sounds on actions"). Saved with the enemy as the portrait is, and sent with the AI check.
const SND_MAX = 16, SND_NAME_RE = /^[A-Za-z0-9_][A-Za-z0-9_ \-]{0,23}$/;
const sndCan = (e) => e.kind === 'clone' || e.kind === 'own' || (e.kind === 'basegame' && !BG_BOSS_BASES.includes(e.base));
const OWN_SND = { seconds: {}, bytes: 0, max: 0, error: '', tok: 0 };
async function sndInfo() {
  const e = S.cur, tok = ++OWN_SND.tok;
  if (!e || !(e.sounds || []).length) { OWN_SND.seconds = {}; OWN_SND.bytes = 0; OWN_SND.error = ''; return; }
  try {
    const r = await post('/api/enemylib/own_sounds_info', { sounds: e.sounds, own: e.kind === 'own' ? e.own : undefined });
    if (tok !== OWN_SND.tok) return;
    OWN_SND.seconds = r.seconds || {}; OWN_SND.bytes = r.bytes || 0; OWN_SND.max = r.max_bytes || 0; OWN_SND.error = r.error || '';
    OWN_SND.romMissing = r.rom_missing || '';
  } catch (err) { if (tok === OWN_SND.tok) OWN_SND.error = err.message; }
  if (tok === OWN_SND.tok) renderSounds(true);
}
// a clone or base-game copy plays its sounds only from its AI script's `sound` lines: say so while it has none
function sndNoAi() {
  const e = S.cur;
  if (e) $('f-snd-noai').hidden = !((e.sounds || []).length && e.kind !== 'own' && (!e.ai || (e.ai.mode || 'original') === 'original'));
}
function renderSounds(infoOnly) {
  const e = S.cur;
  if (!e) return;
  const can = sndCan(e);
  $('f-snd-na').hidden = can;
  $('f-snd-body').hidden = !can;
  if (!can) return;
  sndNoAi();
  const list = e.sounds || [];
  $('f-snd-rom').classList.toggle('hidden', !(e.kind === 'own' && e.own && e.own.rom));   // (enemies_own.js "From a ROM…")
  const sndKey = (s) => (s.rom ? 'rom:' + s.name : s.file);   // (a ROM sound {name, rom}: drawn from the player's ROM)
  $('f-snd-list').innerHTML = list.map((s, i) => `<li data-i="${i}"><input type="text" maxlength="24" value="${esc(s.name)}" title="The name the script uses: sound &quot;NAME&quot;">` +
    `<button type="button" class="ghost small" data-act="play" title="Play it">&#9654;</button>` +
    `<span class="muted small">${s.rom ? 'ROM ' + esc(s.rom.format === 'mix' ? 'several sounds' : s.rom.strm || '№' + (s.rom.song ?? s.rom.index ?? s.rom.file)) + ' · ' : ''}${sndKey(s) in OWN_SND.seconds ? (OWN_SND.seconds[sndKey(s)] === null ? (s.rom ? 'needs your ROM' : 'damaged') : OWN_SND.seconds[sndKey(s)] + ' s') : '…'}</span>` +
    `<label class="small" title="Off: it gets quieter with the distance, as the game's own sounds do. On: every player hears it at full volume, wherever they are on the map.">` +
    `<input type="checkbox" data-act="far"${s.heard === 'everywhere' ? ' checked' : ''}> Heard everywhere</label>` +
    `<button type="button" class="ghost small" data-act="del" title="Remove it from this enemy">Delete</button></li>`).join('') ||
    '<li class="muted small">No sounds yet</li>';
  $('f-snd-size').textContent = list.length ? `${list.length} of ${SND_MAX} sounds · bank ${(OWN_SND.bytes / 1024).toFixed(0)} KB of ${((OWN_SND.max || 512 * 1024) / 1024).toFixed(0)} KB` +
    (OWN_SND.bytes > (OWN_SND.max || 512 * 1024) ? ' (too long: shorten or delete some)' : '') + (OWN_SND.error ? ' · ' + OWN_SND.error : '') +
    (OWN_SND.romMissing ? ' · ROM sounds not counted (' + OWN_SND.romMissing + ')' : '') : '';
  $('f-snd-size').classList.toggle('err', OWN_SND.bytes > (OWN_SND.max || Infinity) || !!OWN_SND.error);
  if (!infoOnly) sndInfo();
  if (!infoOnly && typeof ownSoundsChanged === 'function') ownSoundsChanged();   // (made from scratch: its picks)
}
$('f-snd-list').addEventListener('change', (ev) => {
  const li = ev.target.closest('li[data-i]');
  if (!li || !S.cur) return;
  if (ev.target.dataset.act === 'far') {   // (no key: it fades with the distance, enemysounds.nears)
    const far = ev.target.checked, at = +li.dataset.i;
    edit((en) => {
      en.sounds = en.sounds.map((s, j) => {
        if (j !== at) return s;
        const n = Object.assign({}, s);
        if (far) n.heard = 'everywhere'; else delete n.heard;
        return n;
      });
    });
    return;
  }
  if (ev.target.type !== 'text') return;
  const i = +li.dataset.i, v = ev.target.value.trim(), list = S.cur.sounds || [];
  if (!SND_NAME_RE.test(v) || list.some((s, j) => j !== i && s.name.toLowerCase() === v.toLowerCase())) {
    ev.target.value = list[i].name;
    status('A sound name is 1 to 24 letters, digits, spaces, _ or -, and different from the other sounds\' names', true);
    return;
  }
  const old = list[i].name;
  edit((en) => {
    en.sounds = en.sounds.map((s, j) => (j === i ? Object.assign({}, s, { name: v }) : s));   // (a file or a ROM sound)
    if (en.own && typeof ownSoundRenamed === 'function') ownSoundRenamed(en.own, old, v);   // (its picks follow)
  });
  if (typeof ownSoundsChanged === 'function') ownSoundsChanged();
  if (typeof aiCheckSoon === 'function') aiCheckSoon(true);   // (a script naming the old name shows its error now)
});
$('f-snd-list').addEventListener('click', (ev) => {
  const b = ev.target.closest('button[data-act]'), li = ev.target.closest('li[data-i]');
  if (!b || !li || !S.cur) return;
  const i = +li.dataset.i, s = (S.cur.sounds || [])[i];
  if (!s) return;
  if (b.dataset.act === 'play' && s.rom) {   // (a ROM sound: decoded from this PC's copy of the ROM its art comes from)
    const r = S.cur.own && S.cur.own.rom;
    post('/api/enemylib/own_rom_listen', { table: r && r.table, rom: s.rom })
      .then((x) => { const a = $('f-snd-audio'); a.src = x.wav; return a.play(); })
      .catch((err) => status('The sound could not be played: ' + err.message, true));
  } else if (b.dataset.act === 'play') {
    const a = $('f-snd-audio');
    a.src = '/api/enemylib/ownsound/' + encodeURIComponent(s.file) + '?t=' + Date.now();
    a.play().catch((err) => status('The sound could not be played: ' + err.message, true));
  } else if (b.dataset.act === 'del') {
    edit((en) => { en.sounds = en.sounds.filter((_, j) => j !== i); if (!en.sounds.length) delete en.sounds; });
    renderSounds();
    if (typeof aiCheckSoon === 'function') aiCheckSoon(true);
  }
});
$('f-snd-file').onchange = async () => {
  const f = $('f-snd-file').files[0];
  $('f-snd-file').value = '';
  if (!f || !S.cur || !sndCan(S.cur)) return;
  if ((S.cur.sounds || []).length >= SND_MAX) { status(`At most ${SND_MAX} sounds of its own`, true); return; }
  const id = S.cur.id;
  try {
    status('Importing the sound…');
    const data = await readFile(f);
    const r = await post('/api/enemylib/own_sound_import', { id, data, filename: f.name });
    if (!S.cur || S.cur.id !== id) return;
    const base = (f.name.replace(/\.[^.]*$/, '').replace(/[^A-Za-z0-9_ \-]/g, '_').replace(/^[ \-]+/, '').slice(0, 20).trim() || 'Sound');
    const taken = new Set((S.cur.sounds || []).map((s) => s.name.toLowerCase()));
    let name = base, k = 2;
    while (taken.has(name.toLowerCase())) name = base.slice(0, 20) + ' ' + k++;
    edit((en) => { en.sounds = (en.sounds || []).concat([{ name, file: r.file }]); });
    renderSounds();
    status(`Sound "${name}" added (${r.seconds} s). Play it in the script with: sound "${name}"`);
    if (typeof aiCheckSoon === 'function') aiCheckSoon(true);
  } catch (err) { status('The sound could not be added: ' + err.message, true); }
};

// ---------------------------------------------------------------- colours, pages and the preview
const art = () => S.cur.art || {};
function setArt(fn) { edit((e) => { const a = Object.assign({}, e.art || {}); fn(a); for (const k of Object.keys(a)) if (a[k] && typeof a[k] === 'object' && !Object.keys(a[k]).length) delete a[k]; e.art = a; }); }
async function renderArt() {
  const e = S.cur;
  const caps = e.kind === 'basegame' ? bgCaps(e.base) : null;
  $('art-note').textContent = e.kind === 'clone' ? '(its own sprite files)' : !caps ? '(shared in a level with other variants of this base)'
    : !caps.sprites ? hostWords(`(not available for ${baseName(e.base)} yet: it has no sprite folder the HoD proxy can load, so it looks like its base)`)
      : (caps.partial ? `(its own sprite folder; ${caps.partial})` : hostWords('(its own sprite folder, loaded by the HoD proxy)')) +
        // (the game keys loaded sprite files by bare file name: game-tested 2026-11-16 with a zombie copy; so Install gives
        // the copy's files names of their own, hodlib/customenemies.rename_copy_sprites; game-tested 2026-11-16: zombie, Axe Knight)
        ` Install gives its sprite files names of their own, so it keeps its colours beside stock ${baseName(e.base)}s and other copies in the same stage. A level installed before this needs installing again for that.`;
  for (const id of ['a-hue', 'a-sat', 'a-light', 'a-reset']) $(id).disabled = !!caps && !caps.sprites;
  // (its size, art.scale: an own module of a base whose body box comes from its sprite; T-em-variant-scale)
  const sizeWhy = e.kind !== 'clone' ? 'only an own module (clone) can have a size of its own' : (S.lib.scale_refused || {})[e.base] || '';
  $('a-size').value = String(+(e.art || {}).scale || 1);
  $('a-size').disabled = !!sizeWhy && !(+(e.art || {}).scale > 0 && +(e.art || {}).scale !== 1);
  $('a-size').title = sizeWhy ? sizeWhy[0].toUpperCase() + sizeWhy.slice(1) : 'Its own size: its sprite, hit boxes and body box rewritten at install (build its modules again after a change)';
  if (caps && !caps.sprites) {
    $('a-swatches').innerHTML = '<span class="muted small">No colours of its own for this enemy yet.</span>';
    $('a-pages').innerHTML = '<span class="muted small">No pages</span>';
    $('pv-anim').innerHTML = '';
    S.sprite = null; S.spriteKey = '';
    return;
  }
  const a = art();
  $('a-hue').value = +a.hue || 0; $('a-hue-v').textContent = `${+a.hue || 0}°`;
  $('a-sat').value = a.sat ?? 100; $('a-sat-v').textContent = `${a.sat ?? 100}%`;
  $('a-light').value = a.light ?? 100; $('a-light-v').textContent = `${a.light ?? 100}%`;
  if (!S.art[e.base]) {
    $('a-swatches').innerHTML = '<span class="muted small">Loading…</span>';
    try { S.art[e.base] = await post('/api/enemylib/art', { base: e.base }); } catch (err) { $('a-swatches').textContent = err.message; return; }
  }
  const info = S.art[e.base];
  $('pv-anim').innerHTML = '<option value="-1">all frames</option>' +
    // (the value picks the preview; #N is the number the AI's anim / attack commands use)
    info.anims.map((x, i) => `<option value="${i}">${esc(x.name)} (${x.frames} frames) · anim #${x.i}</option>`).join('');
  renderSwatches();
  renderPages();
  spriteSoon();
}
function renderSwatches() {
  const info = S.art[S.cur.base], set = art().colors || {};
  $('a-swatches').innerHTML = Object.entries(info.rows).map(([row, cols]) => `<div class="row"><b>${row}</b>` + cols.map((src, i) => {
    if (!i) return '<span class="clear" title="Transparent"></span>';
    const k = `${row}:${i}`;
    return `<input type="color" class="sw${set[k] ? ' set' : ''}" data-k="${k}" value="${esc(set[k] || src)}" title="Palette ${row}, colour ${i} (originally ${src})${set[k] ? ': set by hand, right-click to undo' : ''}">`;
  }).join('') + '</div>').join('');
}
$('a-swatches').addEventListener('change', (ev) => { const t = ev.target; if (!t.matches('input.sw')) return; setArt((a) => { a.colors = Object.assign({}, a.colors || {}, { [t.dataset.k]: t.value }); }); renderSwatches(); spriteSoon(); });
$('a-swatches').addEventListener('contextmenu', (ev) => {
  const t = ev.target; if (!t.matches('input.sw.set')) return; ev.preventDefault();
  setArt((a) => { a.colors = Object.assign({}, a.colors || {}); delete a.colors[t.dataset.k]; }); renderSwatches(); spriteSoon();
});
for (const [id, k, def] of [['a-hue', 'hue', 0], ['a-sat', 'sat', 100], ['a-light', 'light', 100]]) {
  $(id).oninput = () => { setArt((a) => { a[k] = +$(id).value; if (a[k] === def) delete a[k]; }); $(id + '-v').textContent = $(id).value + (k === 'hue' ? '°' : '%'); spriteSoon(); };
}
$('a-size').onchange = () => { setArt((a) => { const v = +$('a-size').value; if (v === 1) delete a.scale; else a.scale = v; }); };
$('a-reset').onclick = () => { setArt((a) => { for (const k of ['hue', 'sat', 'light', 'tint', 'tint_amount', 'swap', 'colors']) delete a[k]; }); renderArt(); };
function renderPages() {
  const info = S.art[S.cur.base], pages = art().pages || {};
  $('a-pages').innerHTML = info.pages.map((p) => `<div class="em-page${pages[p.file] ? ' set' : ''}"><img src="${pages[p.file] ? '/assets/' + encodeURIComponent(pages[p.file]) : p.image}" alt="">` +
    `<div class="small">${esc(p.file)} · ${p.w}×${p.h}${pages[p.file] ? ' · repainted' : ''}</div><div class="acts">` +
    `<a href="${p.image}" download="${esc(S.cur.base + '_' + p.file.replace(/\.csr$/i, '') + '.png')}">Download</a>` +
    `<label class="btn-like">Upload…<input type="file" accept=".png" data-csr="${esc(p.file)}" hidden></label>` +
    (pages[p.file] ? `<button class="ghost small" data-reset="${esc(p.file)}">Original</button>` : '') + '</div></div>').join('') ||
    '<span class="muted small">No pages</span>';
}
$('a-pages').addEventListener('change', async (ev) => {
  const t = ev.target; if (!t.matches('input[type=file][data-csr]')) return;
  const f = t.files[0], id = S.cur && S.cur.id; t.value = ''; if (!f || !id) return;
  try {
    const r = await post('/api/enemylib/page', { base: S.cur.base, csr: t.dataset.csr, image: await readFile(f) });
    if (!S.cur || S.cur.id !== id) { status('That page was not used: another enemy was picked meanwhile', true); return; }
    setArt((a) => { a.pages = Object.assign({}, a.pages || {}, { [t.dataset.csr]: r.name }); });
    renderPages(); spriteSoon();
    status(`${t.dataset.csr} repainted`);
  } catch (err) { status('That page could not be used: ' + err.message, true); }
});
$('a-pages').addEventListener('click', (ev) => {
  const b = ev.target.closest('button[data-reset]'); if (!b) return;
  setArt((a) => { a.pages = Object.assign({}, a.pages || {}); delete a.pages[b.dataset.reset]; }); renderPages(); spriteSoon();
});
$('pv-anim').onchange = () => spriteSoon(true);
function spriteSoon(now) {
  clearTimeout(S.spriteWait);
  S.spriteWait = setTimeout(loadSprite, now ? 0 : 200);
}
async function loadSprite() {
  const e = S.cur; if (!e) return;
  const body = { base: e.base, art: art(), anim: +$('pv-anim').value || 0 }, key = JSON.stringify(body);
  if (key === S.spriteKey) return;
  S.spriteKey = key;
  try {
    const m = await post('/api/enemylib/sprite', body);
    if (S.spriteKey !== key) return;
    const im = new Image();
    im.onload = () => { m.im = im; m.total = m.durations.reduce((x, y) => x + y, 0) || 1; S.sprite = m; S.t0 = performance.now(); };
    im.src = m.image_data;
  } catch (err) { S.spriteKey = ''; status('Preview: ' + err.message, true); }
}
// animFrameAt (the key shown at a time into an animation): spriteanim.js, shared with the Character Viewer.
function drawLoop(t) {
  S.raf = requestAnimationFrame(drawLoop);
  const m = S.sprite, cv = $('pv'), ctx = cv.getContext('2d');
  if (!m || !m.im) return;
  const scale = Math.max(1, Math.min(4, Math.floor(Math.min(300 / m.w, 220 / m.h))));
  if (cv.width !== m.w * scale + 20 || cv.height !== m.h * scale + 20) { cv.width = m.w * scale + 20; cv.height = m.h * scale + 20; }
  const f = animFrameAt(m.durations, t - S.t0, true, m.frames);
  ctx.imageSmoothingEnabled = false;
  ctx.clearRect(0, 0, cv.width, cv.height);
  ctx.drawImage(m.im, f * m.w, 0, m.w, m.h, 10, 10, m.w * scale, m.h * scale);
  if ($('pv-hit').checked) {
    ctx.strokeStyle = '#e5566d';
    for (const [x, y, w, h] of m.hitboxes[f] || []) ctx.strokeRect(10 + x * scale + 0.5, 10 + y * scale + 0.5, w * scale, h * scale);
  }
}
requestAnimationFrame(drawLoop);

// ---------------------------------------------------------------- actions
// Why a clone (a module of its own) can't be built here now, or '' when it can (New enemy and Make variant ask).
function cloneBlocked() {
  if (S.lib.dlc_copies) return '';   // (nothing is built)
  if (!Object.values(S.lib.profiles).every((p) => p.available)) return '';
  return S.lib.openhod ? 'This OpenHoD is too old to run a copy without a build: update OpenHoD, or make a variant'
    : 'Modules cannot be built here: make a variant';
}
$('em-new').onclick = async () => {
  if (S.dirty && !confirm(`${S.cur.name} has unsaved changes. Leave them?`)) return;
  try {
    const thing = $('em-kind').value === 'thing', own = thing || $('em-kind').value === 'own';
    const base = own ? 'own' : $('em-base').value, kind = thing ? 'thing' : own ? 'own' : isBg(base) ? 'basegame' : $('em-kind').value;
    if (kind === 'clone' && cloneBlocked()) { status(cloneBlocked(), true); return; }
    const r = await post('/api/enemylib/new', { base, kind });
    r.enemy.name = thing ? r.enemy.name : own ? 'My enemy' : ('My ' + baseName(base).replace(/^R\. /, '')).slice(0, 40);
    const saved = await post('/api/enemylib/save', { enemy: r.enemy });
    await loadLib();
    S.dirty = false;
    await select(saved.enemy.id);
    if (thing) { status(`${saved.enemy.name}: change its picture and numbers to make it yours`); return; }
    if (own) { status(`${saved.enemy.name} made from scratch: add its pictures in the Art tab`); return; }
    status(`${saved.enemy.name} made from ${baseName(base)}` + (kind === 'clone' ? (S.lib.dlc_copies ? '' : ': press Build modules once you are happy with it') :
      kind === 'basegame' ? ': no module to build (the HoD proxy runs it)' : ''));
  } catch (err) { status('Could not make it: ' + err.message, true); }
};
// the enemy's identity (design 12 D4: details only, short form, Copy button); code keys by uuid, the name is display
function renderIdent() {
  const e = S.cur, box = $('em-ident');
  if (!e || !e.uuid) { box.innerHTML = ''; $('em-dup').classList.add('hidden'); return; }
  $('em-dup').classList.toggle('hidden', e.kind === 'clone' || e.kind === 'own');
  const twins = (e.uuid_twins || []).map((i) => (S.lib.enemies.find((x) => x.id === i) || {}).name || i);
  box.innerHTML = `Identity <code title="${esc(e.uuid)}">${esc(e.uuid.slice(0, 8))}</code> <button type="button" class="ghost small" id="em-uuid-copy">Copy</button>` +
    (e.forked_from ? ` · copied from ${esc(e.forked_from.name || e.forked_from.uuid.slice(0, 8))}` : '') +
    (twins.length ? `<div class="err">Another file in your library has this identity (${esc(twins.join(', '))}). Is this a copy? ` +
      '<button type="button" class="small" id="em-uuid-own">Give it its own identity</button> (Leave it if it is the same enemy, moved.)</div>' : '');
  $('em-uuid-copy').onclick = async () => {
    try { await navigator.clipboard.writeText(e.uuid); status('Identity copied: ' + e.uuid); } catch (err) { status('Could not copy: ' + e.uuid, true); }
  };
  const own = $('em-uuid-own');
  if (own) own.onclick = async () => {
    try {
      if (S.dirty) await save();
      await post('/api/enemylib/new_identity', { id: e.id });
      await loadLib();
      if (!S.cur || S.cur.id !== e.id || S.dirty) return;   // (another enemy picked, or more typed, meanwhile: left as it is)
      S.cur = JSON.parse(JSON.stringify(S.lib.enemies.find((x) => x.id === e.id)));
      renderList(); renderIdent(); status(`${e.name} has its own identity now`);
    } catch (err) { status('Not changed: ' + err.message, true); }
  };
}
$('em-dup').onclick = async () => {
  const e = S.cur; if (!e) return;
  try {
    if (S.dirty) await save();
    const r = await post('/api/enemylib/duplicate', { id: e.id });
    await loadLib(); await select(r.enemy.id); status(`Duplicated as ${r.enemy.name}`);
  } catch (err) { status('Not duplicated: ' + err.message, true); }
};
const SAVING = new Map();   // (enemy id -> its JSON on the way to the library, until the library here is read again)
async function save() {
  const was = S.cur, edits = S.edits;   // (the page stays usable while it saves: another enemy picked or more typed is kept)
  const sent = JSON.stringify(was);
  let r;
  SAVING.set(was.id, sent);
  try {
    r = await post('/api/enemylib/save', { enemy: was });
    if (S.cur === was && S.edits === edits) setDirty(false);
    await loadLib();
  } catch (err) {
    if (S.cur && S.cur !== was && S.cur.id === was.id) setDirty(true);   // (picked again meanwhile: the form has what was not saved)
    throw err;
  } finally { if (SAVING.get(was.id) === sent) SAVING.delete(was.id); }
  if (!S.cur || S.cur.id !== r.enemy.id) return r.enemy;   // (another enemy is shown now: it stays the one being edited)
  const e = JSON.parse(JSON.stringify(S.lib.enemies.find((x) => x.id === r.enemy.id) || r.enemy));
  const again = S.cur !== was;   // (left and picked again meanwhile: the form shows what it was before)
  if (S.edits === edits) S.cur = e;
  else for (const k of ['version', 'uuid', 'forked_from', 'uuid_twins']) { if (k in e) S.cur[k] = e[k]; else delete S.cur[k]; }   // (typed meanwhile: still unsaved)
  renderList(); renderModules(); renderIdent();
  if (again) await renderForm();
  return r.enemy;
}
$('em-save').onclick = async () => { try { const e = await save(); status(`${e.name} saved (version ${e.version})`); } catch (err) { status('Not saved: ' + err.message, true); } };
$('em-delete').onclick = async () => {
  const e = S.cur; if (!e || !confirm(`Delete ${e.name} from your library? Levels keep their own copies` + (e.kind === 'clone' || e.kind === 'own' ? ', and its built modules stay while a level uses them' : '') + '.')) return;
  let r;
  try { r = await post('/api/enemylib/delete', { id: e.id }); S.cur = null; setDirty(false); await loadLib(); renderForm(); status(`${e.name} deleted`); }
  catch (err) { status('Not deleted: ' + err.message, true); return; }
  const b = r.build;   // (its built modules, still in projects/enemymods: removed only when nothing uses them, and on a yes)
  if (!b) return;
  if (b.users.length) { status(`${e.name} deleted. Its built modules stay: ${b.users.slice(0, 3).join(', ')}${b.users.length > 3 ? '…' : ''} still use${b.users.length > 1 ? '' : 's'} them`); return; }
  if (!confirm(`No level and no installed package uses ${e.name}'s built modules. Remove them too?${(e[e.kind] || {}).image_base ? ' That frees its guest address for a new cloned enemy (there are 64).' : ''} This can't be undone.`)) {
    status(`${e.name} deleted. Its built modules stay (Clean up builds removes them later)`); return;
  }
  try {
    const x = await post('/api/enemylib/remove_builds', { names: [b.name] });
    status(x.removed.length ? `${e.name} deleted, and its built modules removed` : `${e.name} deleted. Its built modules stay: ${x.kept[b.name] || 'not removed'}`, !x.removed.length);
  } catch (err) { status(`${e.name} deleted. Its built modules were not removed: ${err.message}`, true); }
};
$('em-cleanup').onclick = async () => {
  let r;
  try { r = await post('/api/enemylib/leftovers', {}); } catch (err) { status('Could not look for unused builds: ' + err.message, true); return; }
  const workMb = Math.round((r.work_bytes || 0) / 1e6);   // (build folders earlier builds left in work\enemy_modules)
  const inUse = r.slots_matter === false ? '' : ` (${r.slots_used} of 64 guest addresses in use)`;   // (OpenHoD: no addresses to free)
  const workLine = workMb ? `Temporary files earlier module builds left behind (about ${workMb} MB) go too: they are never needed again.` : '';
  if (!r.builds.length) {
    if (!workMb) { status(`No unused builds: every built module is used by an enemy in your library, a level or an installed package${inUse}`); return; }
    if (!confirm(`No unused builds: every built module is in use${inUse}.\n\n${workLine}\n\nRemove them?`)) return;
  } else {
    const list = r.builds.map((b) => `${b.name} (${b.profiles.join(', ') || 'empty'})`).join('\n');
    if (!confirm(`These built modules are not used by any enemy in your library, any level or any installed package:\n\n${list}\n\nRemove them?${inUse ? ` That frees ${r.builds.length} guest address${r.builds.length > 1 ? 'es' : ''} (${r.slots_used} of 64 in use now).` : ''} This can't be undone.` + (workLine ? `\n\n${workLine}` : ''))) return;
  }
  try {
    const x = await post('/api/enemylib/remove_builds', { names: r.builds.map((b) => b.name), work: workMb > 0 });
    const kept = Object.entries(x.kept);
    const freed = x.work_freed ? `; freed ${Math.round(x.work_freed / 1e6)} MB of temporary build files` : '';
    status(`Removed ${x.removed.length} unused build${x.removed.length === 1 ? '' : 's'}` + freed + (kept.length ? `; kept ${kept.map(([n, why]) => `${n} (${why})`).join(', ')}` : ''), kept.length > 0);
  } catch (err) { status('Not removed: ' + err.message, true); }
};
$('em-export').onclick = async () => {
  try {
    const e = S.cur;   // (another enemy may be picked while it saves)
    if (S.dirty) await save();
    const r = await post('/api/enemylib/export', { id: e.id });
    const a = document.createElement('a'); a.href = r.url; a.download = ''; document.body.appendChild(a); a.click(); a.remove();
    status(`Exported ${e.name} (${Math.round(r.bytes / 1024)} KB)` + (!['clone', 'own'].includes(e.kind) || (S.lib.openhod && !ownBuild(e) && (e.kind === 'clone' ? S.lib.dlc_copies : S.lib.script_enemies)) ? '' : ': whoever imports it builds it on their own PC (not possible for OpenHoD yet)') + (r.note ? `. ${r.note}` : ''));
  } catch (err) { status('Export failed: ' + err.message, true); }
};
$('em-import').onchange = async () => {
  const f = $('em-import').files[0]; $('em-import').value = ''; if (!f) return;
  // (the file may hold the enemy being edited: its import would reload it from the library and drop unsaved edits)
  if (S.dirty && S.cur && !confirm(`${S.cur.name} has unsaved changes, and the file may hold this enemy. Save them ` +
      'before importing? (Cancel imports nothing and keeps your changes unsaved.)')) { status('Not imported: save or undo your changes first'); return; }
  try {
    if (S.dirty && S.cur) {
      try { await save(); } catch (err) { status('Not imported: your unsaved changes could not be saved first: ' + err.message, true); return; }
    }
    const data = await readFile(f);
    let r = await post('/api/enemylib/import', { data });
    if (r.ask) {   // (the library's copy of this clone differs: replacing it loses changes made to it)
      if (!confirm(r.ask)) { status('Not imported: your library keeps its copy'); return; }
      r = await post('/api/enemylib/import', { data, replace: true });
    }
    await loadLib(); await select(r.id);
    status(`Imported ${r.name}` + (r.notes.length ? ' (' + r.notes.join('; ') + ')' : ''));
    importBuild(r.id);
  } catch (err) { status('Import failed: ' + err.message, true); }
};
// An imported enemy with code of its own: no file carries its module, so it is built here at once where that is possible.
function importBuild(id) {
  const e = S.lib.enemies.find((x) => x.id === id), game = S.lib.game_profile;
  if (e && ((e.kind === 'own' && S.lib.script_enemies) || (e.kind === 'clone' && S.lib.dlc_copies && !e.own_build))) return;   // (the game runs it from its script: nothing to build)
  if (!e || !['clone', 'own'].includes(e.kind) || !game || (e.modules || []).includes(game) || S.cur.id !== id) return;
  const why = ((S.lib.profiles || {})[game] || {}).available;   // ('' when modules can be built here)
  if (why === undefined || why) {   // (OpenHoD's: with the compiler HoD Tools brings, hodlib/pckit.py; no setup helps)
    status(`${e.name} is imported, but can't be used in the game yet: OpenHoD needs a library for it that can't be built on this PC${why ? ` (${why})` : ''}`, true);
    return;
  }
  $('em-build').click();
}
const BUILDING = { on: false };   // (a module build this page started is running: emBusy)
$('em-build').onclick = async () => {
  try {
    const id = S.cur.id;   // (another enemy may be picked while it saves)
    if (S.dirty) await save();
    await post('/api/enemylib/build', { id });
    BUILDING.on = true;
    BUILDING.logFor = id;
    $('em-build').disabled = true; $('em-log').classList.remove('hidden'); $('em-log').textContent = 'Building…';
    for (;;) {
      await new Promise((r) => setTimeout(r, 1500));
      // (raw: a failed build's answer has "error", which api() would throw before its log is shown)
      const st = await fetch('/api/enemylib/build_status', { cache: 'no-store' }).then((r) => r.json());
      $('em-log').textContent = `${st.seconds} s\n` + st.log.join('\n');
      if (st.running) continue;
      if (st.error) status('Build failed: ' + st.error, true);
      else {
        const sk = Object.entries(st.result.skipped || {});
        status(`Modules built for ${st.result.built.join(', ') || 'nothing'}` + (sk.length ? `; not built: ${sk.map(([p, w]) => p + ' (' + w + ')').join('; ')}` : '') +
          (st.result.warnings && st.result.warnings.length ? ` (art: ${st.result.warnings.join('; ')})` : ''), !st.result.built.length);
      }
      break;
    }
    BUILDING.on = false;
    await loadLib(true); renderModules();
  } catch (err) { status('Build failed: ' + err.message, true); } finally { BUILDING.on = false; $('em-build').disabled = false; }
};
$('em-test').onclick = async () => {
  try {
    let e = S.cur;   // (another enemy may be picked while it saves)
    if (S.dirty) { const id = e.id; await save(); e = S.lib.enemies.find((x) => x.id === id) || e; }
    if (e.kind === 'clone' && !(S.lib.dlc_copies && !ownBuild(e)) && !(S.lib.enemies.find((x) => x.id === e.id) || {}).modules?.includes(S.lib.game_profile)) {
      status(`Build its module for the game in use first (Build modules)`, true); return;
    }
    if (e.kind === 'own' && ownReady(e)) { status(ownReady(e), true); return; }   // (made from scratch: a current build)
    if ($('em-build').disabled) { status('Its modules are being built: test it once the build is done', true); return; }
    $('em-test').disabled = true;
    const draft = e.ai_error ? ` (its AI is a draft that does not work yet: the test room uses its base's AI)` : '';
    status(`Installing a test room with ${e.name} as chapter 32…` + draft);
    const r = await post('/api/enemylib/arena', { id: e.id });
    // (replay=1: the server closes the running game first, unless it can show the room by restarting its stage)
    const x = await post('/api/export?replay=1', r.project);
    const p = await post(`/api/play?stage=${encodeURIComponent(x.result.stage)}&difficulty=normal`, {});
    const pw = (p && p.warnings) || [];   // (Play's own say the build's sync error again, with more words: once)
    const warn = [...new Set([...(x.result.warnings || []).filter((w) => !pw.some((y) => y.includes(w))), ...pw])];
    const wtext = warn.length ? ' ' + warn.join(' ') : '';
    status((p && p.replay ? `Restarting the stage with the test room in the running game: switch to the game window`
      : `Starting the game straight into the test room (about 11-13 s): leave the game window alone until the stage loads`) + draft +
           (warn.length ? ' ' + warn.join(' ') : ''), warn.length > 0);
    for (let i = 0; i < 400; i++) {
      await new Promise((res) => setTimeout(res, 1500));
      const st = await post('/api/play/status', {}).catch(() => null);
      if (!st || st.running) continue;
      status(st.code === 0 ? `In the game: ${e.name}'s test room (chapter 32). Walk right to meet it.` + draft + wtext : `Play could not start the stage: ${st.last || 'the script stopped'}` + draft, st.code !== 0 || warn.length > 0);
      break;
    }
  } catch (err) { status('Test failed: ' + err.message, true); } finally { $('em-test').disabled = false; }
};
// For HoD Tools' close warning (tools/host calls it from native code through ExecuteScript, so it answers at once from
// what this page knows last, never async): 'build' while a module build this page started runs, else ''.
function emBusy() {
  try {
    if (BUILDING.on) return 'build';
  } catch (e) { /* (called before the page's script ran to its end: nothing of this page runs yet) */ }
  return '';
}
window.addEventListener('beforeunload', (ev) => { if (S.dirty) { ev.preventDefault(); ev.returnValue = ''; } });
loadLib().then(() => { status('Ready'); })
  .catch((err) => status('Could not load the enemy library: ' + err.message, true));
