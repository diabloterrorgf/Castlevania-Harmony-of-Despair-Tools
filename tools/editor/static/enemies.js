'use strict';
// The Enemy Maker (server side: tools/editor/enemymaker.py, hodlib/enemylib.py). Makes enemies kept in the editor's
// enemy library (projects/enemies), usable in any level through the level editor's "Custom enemies…" dialog.
const $ = (id) => document.getElementById(id);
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
const S = { lib: null, index: null, cur: null, dirty: false, art: {}, sprite: null, raf: 0, t0: 0, spriteKey: '', spriteWait: 0 };

async function api(path, opts) {
  opts = opts || {};
  if (opts.body) opts.headers = Object.assign({ 'Content-Type': 'application/json' }, opts.headers || {});
  const r = await fetch(path, opts);
  const j = await r.json().catch(() => ({ error: 'HTTP ' + r.status }));
  if (!r.ok || j.error) throw Object.assign(new Error(j.message || j.error || 'HTTP ' + r.status), { code: j.error });
  return j;
}
const post = (path, body) => api(path, { method: 'POST', body: JSON.stringify(body || {}) });
function esc(t) { return String(t).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`); }
function status(msg, err) { $('status').textContent = msg; $('status').classList.toggle('err', !!err); }
const baseName = (b) => NAMES[b] || BG_NAMES[b] || b;
const isBg = (b) => !!(S.lib && (S.lib.basegame || []).some((x) => x.name === b));
const bgCaps = (b) => (S.lib && (S.lib.basegame || []).find((x) => x.name === b)) || null;
function readFile(f, how) {
  return new Promise((ok, bad) => { const r = new FileReader(); r.onload = () => ok(r.result); r.onerror = bad; r[how || 'readAsDataURL'](f); });
}

// ---------------------------------------------------------------- loading
async function loadLib(keep) {
  S.lib = await api('/api/enemylib');
  const bases = S.lib.bases.slice().sort((a, b) => a.dlc.localeCompare(b.dlc) || baseName(a.name).localeCompare(baseName(b.name)));
  const groups = {};
  for (const b of bases) (groups[b.dlc] = groups[b.dlc] || []).push(b);
  // (the base-game classes last: no module, the HoD proxy runs them)
  groups[BG_GROUP] = (S.lib.basegame || []).slice().sort((a, b) => baseName(a.name).localeCompare(baseName(b.name)));
  const keepBase = $('em-base').value;
  $('em-base').innerHTML = Object.entries(groups).filter(([, list]) => list.length).map(([dlc, list]) => `<optgroup label="${esc(dlc)}">` + list.map((b) =>
    `<option value="${esc(b.name)}"${b.installed ? '' : ' disabled'}>${esc(baseName(b.name))}${b.boss ? ' (boss)' : ''}${b.basegame ? ' · base game' : ''}${b.installed ? '' : ' (not installed)'}</option>`).join('') + '</optgroup>').join('');
  if (keepBase && [...$('em-base').options].some((o) => o.value === keepBase)) $('em-base').value = keepBase;
  baseKind();
  $('em-game').textContent = gameLine();
  // (shown for a Wrexxial release the kit serves, for another Wrexxial version (the dialog says what to update), and
  // whenever clone building keeps files on this PC (any kit can be removed there))
  const kit = S.lib.kit || {};
  // (a setup going on the server, also one started before this page loaded: followed by the poll, so emBusy's answer
  // stays current; while a poll runs, it keeps KIT.running itself: this answer may be older than a run just started)
  if (!KIT.polling) KIT.running = !!kit.running;
  if (KIT.running && !KIT.polling) kitPoll();
  $('em-kit').classList.toggle('hidden', !(kit.applies || kit.advice || kit.on_pc));
  $('em-kit').textContent = kit.ready ? 'Clone building…' : kit.applies || kit.advice ? 'Set up clone building…' : 'Clone kits on this PC…';
  renderList();
  if (keep && S.cur) {
    const e = S.lib.enemies.find((x) => x.id === S.cur.id);
    if (e && !S.dirty) select(e.id);
  }
}
// The status line: which recomps modules can be built for here, and whether that covers the game in use.
function gameLine() {
  const lib = S.lib, kit = lib.kit || {};
  const can = Object.entries(lib.profiles).filter(([, p]) => !p.available).map(([, p]) => p.title + (p.source === 'kit' ? ` (clone kit ${kit.tag})` : ''));
  const game = lib.game_profile ? `Game in use: ${lib.game_profile === 'dojutsu' ? "Dojutsu's Harmony of Despair" : "Wrexxial's HarmonyRecomp"}${kit.tag ? ' ' + kit.tag : ''}. ` : '';
  const forGame = lib.game_profile && lib.profiles[lib.game_profile] && !lib.profiles[lib.game_profile].available;
  let line = game + (can.length ? `Modules can be built here for: ${can.join(' and ')}.` : 'Modules cannot be built here: variants only.');
  if (lib.game_profile && can.length) line += forGame ? ' Clones can be built for the game in use.' : ' Not for the game in use.';
  if (kit.applies && !forGame) line += kit.ready && kit.repair ? ` Clone building needs a repair: ${kit.why}` : kit.ready && !kit.ok ? ` The clone kit can't build for this game: ${kit.why}` : ' Set up clone building… to build clones for it.';
  else if (kit.advice && !forGame) line += ` Clone building: ${kit.advice}.`;
  return line;
}
// "From scratch" needs no base (the base menu hides); a base-game class has one kind (no module, no variant): the kind
// menu says so while one is picked.
function baseKind() {
  const own = $('em-kind').value === 'own', bg = !own && isBg($('em-base').value);
  $('em-base-l').classList.toggle('hidden', own);
  // (a base-game base makes a base-game copy whatever is picked: module and variant are greyed, From scratch stays)
  for (const o of $('em-kind').querySelectorAll('option[value="clone"], option[value="variant"]')) o.disabled = bg;
  $('em-kind').title = own ? 'A brand-new enemy: your own pictures, frames, animations and behaviour (no base enemy)'
    : bg ? 'An enemy made from a base-game enemy needs no module: the HoD proxy runs it (its AI and colours too)' : 'How the new enemy is made';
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
    `<li data-id="${e.id}" class="${S.cur && S.cur.id === e.id ? 'active' : ''}"><span class="nm">${esc(e.name)}<span class="sub">${e.kind === 'own' ? 'made from scratch · ' + esc(e.own.name) : esc(baseName(e.base))}` +
    `${e.kind === 'clone' ? ' · ' + esc(e.clone.name) : ''}</span></span><span class="tag ${e.kind}">${e.kind === 'clone' ? 'module' : e.kind === 'basegame' ? 'base game' : e.kind === 'own' ? 'from scratch' : 'variant'}</span></li>`).join('') ||
    '<li class="muted">None yet</li>';
}
$('em-list').onclick = (ev) => { const li = ev.target.closest('li[data-id]'); if (li) select(li.dataset.id); };

// ---------------------------------------------------------------- editing
async function select(id) {
  if (S.dirty && S.cur && S.cur.id !== id && !confirm(`${S.cur.name} has unsaved changes. Leave them?`)) return;
  const e = S.lib.enemies.find((x) => x.id === id);
  if (!e || e.error) return;
  S.cur = JSON.parse(JSON.stringify(e));
  setDirty(false);
  renderList();
  await renderForm();
}
function setDirty(v) { S.dirty = v; $('em-dirty').textContent = v ? 'unsaved changes' : ''; }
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
  $('f-base').textContent = e.kind === 'own' ? `made from scratch · game name ${e.own.name} · guest address ${e.own.image_base}` :
    `moves like ${baseName(e.base)}` + (e.kind === 'clone' ? ` · game name ${e.clone.name} · guest address ${e.clone.image_base}` :
    e.kind === 'basegame' ? ' · needs the HoD proxy, no build needed' : '');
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
  const assets = ix._assets || [];
  $('f-portrait').innerHTML = `<option value="">${e.kind === 'own' ? 'its first frame, enlarged' : 'the base\'s (in its colours)'}</option>` + (e.portrait ? `<option value="${esc(e.portrait)}">${esc(e.portrait)}</option>` : '');
  $('f-portrait').value = e.portrait || '';
  renderLocked();
  renderFuma();
  renderGravity();
  renderBoss();
  renderSounds();
  $('em-build').classList.toggle('hidden', e.kind !== 'clone' && e.kind !== 'own');   // (made from scratch: built whole, M4)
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
function renderModules() {
  const e = S.cur;
  if (e.kind === 'own') { $('em-modules').textContent = ownBuildLine(e); return; }
  if (e.kind === 'basegame') { $('em-modules').textContent = 'No module and nothing to build: the HoD proxy (dxgi.dll) runs it, with its AI and colours, on both recomps. The editor and the Mod Loader put the proxy next to the game.'; return; }
  if (e.kind !== 'clone') { $('em-modules').textContent = 'A variant needs no module.'; return; }
  const lib = S.lib.enemies.find((x) => x.id === e.id) || {};
  const have = lib.modules || [];
  const titles = Object.fromEntries(Object.entries(S.lib.profiles).map(([k, p]) => [k, p.title]));
  $('em-modules').textContent = have.length ? `Modules built for: ${have.map((p) => titles[p] || p).join(', ')}.` +
    (have.length < 2 ? ' Players of the other recomp cannot use this enemy until it is built for theirs.' : '') +
    ((lib.modules_old_engine || []).length ? ' Built with another version of the AI engine than these tools: Build modules again to use this one.' : '') :
    'No module built yet: press Build modules before using it in a level.';
}
// Made from scratch: its build in words (hodlib/scratch/ownedit.build_state, as the library lists it).
function ownBuildLine(e) {
  const lib = S.lib.enemies.find((x) => x.id === e.id) || {}, st = lib.build || {};
  const titles = Object.fromEntries(Object.entries(S.lib.profiles).map(([k, p]) => [k, p.title]));
  const ok = (st.modules || []).filter((p) => !(st.modules_stale || []).includes(p));
  const head = 'Made from scratch: pictures in Art, pivots and boxes in Frames, animations in Animations, how it moves in Behaviour. ';
  if (!st.built) return head + 'Not built yet: press Build modules (it makes its art, its own module and the host library for each recomp, about a minute).';
  if (st.stale) return head + `Its build is out of date (${st.why || 'changed since'}): press Build modules again before testing it or using it in a level.`;
  if (!ok.length) return head + 'Built, but with no host library yet: press Build modules.';
  return head + `Built for: ${ok.map((p) => titles[p] || p).join(', ')}.` + (ok.length < 2 ? ' Players of the other recomp cannot use it until it is built for theirs.' : '') +
    (S.dirty ? ' (Unsaved changes: Build saves them first.)' : '');
}
// Made from scratch: '' when Test / Preview in game can use it (a current build for the game in use), else what to do.
function ownReady(e) {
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
      (e.kind === 'clone' ? 'It acts while the game\'s gravity is on for it (a flyer only after "walls on" and "gravity on"). Needs modules built by these tools: Build modules after an update.'
        : 'Set by the HoD proxy on this enemy only, never on the original.');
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
  const how = e.kind === 'clone' ? 'Needs its modules built again (Build modules) after a change.'
    : e.kind === 'own' ? 'Built into its module: build it again after a change. A boss needs a boss chest in the level (it appears when the boss is beaten).'
    : 'Set by the HoD proxy on this enemy only, never on the original.';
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
  const on = $('f-boss').checked;
  edit((e) => {
    if (e.kind === 'clone') e.clone = Object.assign({}, e.clone);
    if (e.kind === 'own') e.own = Object.assign({}, e.own);
    const [h, baseBoss] = bossOf(e);
    if (on === baseBoss) delete h.boss; else h.boss = on;
  });
  renderBoss();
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
  if (t.matches('.em-drops select[data-k]')) edit((e) => { e[t.dataset.k] = (+t.value) >>> 0; });
  if (t.id === 'f-portrait') edit((e) => { if (t.value) e.portrait = t.value; else delete e.portrait; });
});
$('f-portrait-file').onchange = async () => {
  const f = $('f-portrait-file').files[0];
  $('f-portrait-file').value = '';
  if (!f) return;
  try {
    const data = await readFile(f);
    const name = (f.name.replace(/[^A-Za-z0-9_\-. ]/g, '_').replace(/\.(png|jpe?g)$/i, '') || 'enemy').slice(0, 50) + (/\.jpe?g$/i.test(f.name) ? '.jpg' : '.png');
    const r = await post('/api/asset', { name, image: data });
    edit((e) => { e.portrait = r.name; });
    $('f-portrait').innerHTML = `<option value="">the base's (in its colours)</option><option value="${esc(r.name)}">${esc(r.name)}</option>`;
    $('f-portrait').value = r.name;
    status(`Bestiary picture: ${r.name} (fitted into the game's 384×272)`);
  } catch (err) { status('The picture could not be added: ' + err.message, true); }
};

// ---------------------------------------------------------------- its own sounds (hodlib/enemysounds.py)
// Clones, base-game copies (not bosses) and enemies made from scratch keep "sounds": [{name, file}] (WAV files in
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
    `<span class="muted small">${s.rom ? 'ROM ' + esc(s.rom.strm || '№' + s.rom.song) + ' · ' : ''}${sndKey(s) in OWN_SND.seconds ? (OWN_SND.seconds[sndKey(s)] === null ? (s.rom ? 'needs your ROM' : 'damaged') : OWN_SND.seconds[sndKey(s)] + ' s') : '…'}</span>` +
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
  if (!li || ev.target.type !== 'text' || !S.cur) return;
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
    post('/api/enemylib/own_rom_listen', { table: r && r.table, pick: s.rom.strm || s.rom.song })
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
    : !caps.sprites ? `(not available for ${baseName(e.base)} yet: it has no sprite folder the HoD proxy can load, so it looks like its base)`
      : (caps.partial ? `(its own sprite folder; ${caps.partial})` : '(its own sprite folder, loaded by the HoD proxy)') +
        // (the game keys loaded sprite files by bare file name: game-tested 2026-11-16 with a zombie copy; so Install gives
        // the copy's files names of their own, hodlib/customenemies.rename_copy_sprites; game-tested 2026-11-16: zombie, Axe Knight)
        ` Install gives its sprite files names of their own, so it keeps its colours beside stock ${baseName(e.base)}s and other copies in the same stage. A level installed before this needs installing again for that.`;
  for (const id of ['a-hue', 'a-sat', 'a-light', 'a-reset']) $(id).disabled = !!caps && !caps.sprites;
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
  const f = t.files[0]; t.value = ''; if (!f) return;
  try {
    const r = await post('/api/enemylib/page', { base: S.cur.base, csr: t.dataset.csr, image: await readFile(f) });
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
  if (!Object.values(S.lib.profiles).every((p) => p.available)) return '';
  const k = S.lib.kit || {};
  return k.applies && k.ready && k.repair ? 'Modules cannot be built here now: clone building needs a repair (Clone building…, then Repair), or make a variant'
    : k.applies && k.ready && !k.ok ? `Modules cannot be built here: ${k.why}. Make a variant instead`
    : k.applies ? 'Modules cannot be built here yet: Set up clone building… first, or make a variant'
    : k.advice ? `Modules cannot be built here: ${k.advice}. Make a variant instead`
    : 'Modules cannot be built here: make a variant, or build a recomp from source first';
}
$('em-new').onclick = async () => {
  if (S.dirty && !confirm(`${S.cur.name} has unsaved changes. Leave them?`)) return;
  try {
    const own = $('em-kind').value === 'own';
    const base = own ? 'own' : $('em-base').value, kind = own ? 'own' : isBg(base) ? 'basegame' : $('em-kind').value;
    if (kind === 'clone' && cloneBlocked()) { status(cloneBlocked(), true); return; }
    const r = await post('/api/enemylib/new', { base, kind });
    r.enemy.name = own ? 'My enemy' : ('My ' + baseName(base).replace(/^R\. /, '')).slice(0, 40);
    const saved = await post('/api/enemylib/save', { enemy: r.enemy });
    await loadLib();
    S.dirty = false;
    await select(saved.enemy.id);
    if (own) { status(`${saved.enemy.name} made from scratch: add its pictures in the Art tab`); return; }
    status(`${saved.enemy.name} made from ${baseName(base)}` + (kind === 'clone' ? ': press Build modules once you are happy with it' :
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
      await loadLib(); S.cur = JSON.parse(JSON.stringify(S.lib.enemies.find((x) => x.id === e.id)));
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
async function save() {
  const r = await post('/api/enemylib/save', { enemy: S.cur });
  setDirty(false);
  await loadLib();
  S.cur = JSON.parse(JSON.stringify(S.lib.enemies.find((x) => x.id === r.enemy.id) || r.enemy));
  renderList(); renderModules(); renderIdent();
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
  if (!confirm(`No level and no installed package uses ${e.name}'s built modules. Remove them too? That frees its guest address for a new cloned enemy (there are 64). This can't be undone.`)) {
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
  const workLine = workMb ? `Temporary files earlier module builds left behind (about ${workMb} MB) go too: they are never needed again.` : '';
  if (!r.builds.length) {
    if (!workMb) { status(`No unused builds: every built module is used by an enemy in your library, a level or an installed package (${r.slots_used} of 64 guest addresses in use)`); return; }
    if (!confirm(`No unused builds: every built module is in use (${r.slots_used} of 64 guest addresses in use).\n\n${workLine}\n\nRemove them?`)) return;
  } else {
    const list = r.builds.map((b) => `${b.name} (${b.profiles.join(', ') || 'empty'})`).join('\n');
    if (!confirm(`These built modules are not used by any enemy in your library, any level or any installed package:\n\n${list}\n\nRemove them? That frees ${r.builds.length} guest address${r.builds.length > 1 ? 'es' : ''} (${r.slots_used} of 64 in use now). This can't be undone.` + (workLine ? `\n\n${workLine}` : ''))) return;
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
    if (S.dirty) await save();
    const r = await post('/api/enemylib/export', { id: S.cur.id });
    const a = document.createElement('a'); a.href = r.url; a.download = ''; document.body.appendChild(a); a.click(); a.remove();
    const ownSt = S.cur.kind === 'own' ? (S.lib.enemies.find((x) => x.id === S.cur.id) || {}).build || {} : null;   // (made from scratch: its build travels when current)
    status(`Exported ${S.cur.name} (${Math.round(r.bytes / 1024)} KB)` + (S.cur.kind === 'clone' || (ownSt && ownSt.built && !ownSt.stale) ? ': it carries its modules, which are native code: share it with people who trust you'
      : ownSt ? ': its pictures and settings, without a build (Build modules first to share it ready to play)' : ''));
  } catch (err) { status('Export failed: ' + err.message, true); }
};
$('em-import').onchange = async () => {
  const f = $('em-import').files[0]; $('em-import').value = ''; if (!f) return;
  if (!confirm('An enemy file can bring enemy modules: native code that runs in the game when you play a level with ' +
      'that enemy. Import it only if you trust where it comes from. Go on?')) return;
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
  } catch (err) { status('Import failed: ' + err.message, true); }
};
const BUILDING = { on: false };   // (a module build this page started is running: emBusy)
// A build message about the host compiler or the clone kit (enemymodule.available, clonekit.health): the kit dialog helps.
const buildNeedsKit = (text) => /\b(llvm|clang\+*|compiler|clone kit|kit|vcvars|msvc|microsoft's c\+\+)\b/i.test(String(text || ''));
$('em-build').onclick = async () => {
  try {
    if (S.dirty) await save();
    await post('/api/enemylib/build', { id: S.cur.id });
    BUILDING.on = true;
    BUILDING.logFor = S.cur.id;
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
      // (made from scratch: a recomp skipped for the compiler (LLVM / clang) or the clone kit opens the clone-building dialog,
      // which sets up, repairs or explains it)
      const why = [st.error || ''].concat(Object.values((st.result && st.result.skipped) || {})).join(' ');
      const kit = S.lib.kit || {};   // (only where the kit can help: its button shows)
      if (S.cur && S.cur.kind === 'own' && buildNeedsKit(why) && (kit.applies || kit.advice || kit.on_pc)) kitOpen();
      break;
    }
    BUILDING.on = false;
    await loadLib(true); renderModules();
  } catch (err) { status('Build failed: ' + err.message, true); } finally { BUILDING.on = false; $('em-build').disabled = false; }
};
$('em-test').onclick = async () => {
  try {
    if (S.dirty) await save();
    const e = S.cur;
    if (e.kind === 'clone' && !(S.lib.enemies.find((x) => x.id === e.id) || {}).modules?.includes(S.lib.game_profile)) {
      status(`Build its module for the game in use first (Build modules)`, true); return;
    }
    if (e.kind === 'own' && ownReady(e)) { status(ownReady(e), true); return; }   // (made from scratch: a current build)
    if ($('em-build').disabled) { status('Its modules are being built: test it once the build is done', true); return; }
    $('em-test').disabled = true;
    const draft = e.ai_error ? ` (its AI is a draft that does not work yet: the test room uses its base's AI)` : '';
    status(`Installing a test room with ${e.name} as chapter 32…` + draft);
    const r = await post('/api/enemylib/arena', { id: e.id });
    try { await post('/api/game/stop', {}); } catch (err) { /* not running */ }
    const x = await post('/api/export', r.project);
    const p = await post(`/api/play?stage=${encodeURIComponent(x.result.stage)}&difficulty=normal`, {});
    const pw = (p && p.warnings) || [];   // (Play's own say the build's sync error again, with more words: once)
    const warn = [...new Set([...(x.result.warnings || []).filter((w) => !pw.some((y) => y.includes(w))), ...pw])];
    const wtext = warn.length ? ' ' + warn.join(' ') : '';
    status(`Starting the game straight into the test room (about 11-13 s): leave the game window alone until the stage loads` + draft +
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
// ---------------------------------------------------------------- clone building (hodlib/clonekit.py)
// The yeses live on the server (one chain of runs): the page answers only the question the latest run asked; a No
// drops it and every earlier yes (kit_clear), and opening the dialog again drops a question left open.
// ("running": the last status the page saw says a setup run is going: kitPoll, kitOpen, kitStart and loadLib keep it)
const KIT = { polling: false, plan: null, running: false };
// For HoD Tools' close warning (tools/host calls it from native code through ExecuteScript, so it answers at once from
// what this page knows last, never async): 'kit' while clone building is being set up, 'build' while a module build
// this page started runs, else ''.
function emBusy() {
  try {
    if (KIT.running) return 'kit';
    if (BUILDING.on) return 'build';
  } catch (e) { /* (called before the page's script ran to its end: nothing of this page runs yet) */ }
  return '';
}
const mb = (b) => b ? (b >= 1000 * 1048576 ? `${(b / 1073741824).toFixed(1)} GB` : `${Math.round(b / 1048576)} MB`) : '';
// The main button: Start, Resume (something was downloaded or unpacked already) or Repair (a finished kit lost
// Microsoft's components or some of its own files); hidden for a kit that works or can't be helped by running the
// setup again, and while a run is going (kitRender).
function kitStartWord(plan) {
  if (!plan || !plan.game || plan.game.why) return '';
  if (plan.ready) return plan.repair ? 'Repair' : '';
  return plan.size || plan.downloads ? 'Resume' : 'Start';
}
// The server's messages say "Resume" for "set it up again"; the button may read Start or Repair instead.
function kitWord(text, plan) {
  const w = kitStartWord(plan);
  return w && w !== 'Resume' ? String(text).replace(/\bResume\b/g, w) : String(text);
}
function kitGameName(g) {
  if (!g || !g.family) return 'the game in use';
  return g.family === 'wrexxial' ? `Wrexxial's HarmonyRecomp${g.tag ? ' ' + g.tag : ''}` : "Dojutsu's Harmony of Despair";
}
// The kits and downloads of other releases on this PC, downloads of no known release, and Microsoft's components no
// kit uses (none while a kit, finished or set up partly, or a run uses them): each can be removed.
function kitPcRender(plan) {
  const rows = (plan.pc || []).map((k) => k.unknown
    ? `<li>Downloads of no known release (${mb(k.downloads) || 'under 1 MB'}) <button class="danger" data-kit-unknown="1">Remove</button></li>`
    : `<li>Wrexxial ${esc(k.tag)}: ${[k.size ? `${k.ready ? (k.repair ? 'kit (needs a repair)' : 'kit') : 'unfinished kit'} ${mb(k.size) || 'under 1 MB'}` : '',
      k.downloads ? `downloads ${mb(k.downloads) || 'under 1 MB'}` : ''].filter(Boolean).join(', ') || 'empty folder'}` +
      ` <button class="danger" data-kit-tag="${esc(k.tag)}">Remove</button></li>`);
  if (plan.msvc_left) rows.push(`<li>Microsoft's C++ components downloaded for clone building (${mb(plan.msvc_left)}; no kit uses them)` +
    ' <button class="danger" data-kit-msvc="1">Remove</button></li>');
  $('kit-pc').classList.toggle('hidden', !rows.length);
  $('kit-pc-list').innerHTML = rows.join('');
  // (also while a question is open: removing a kit drops it on the server, and its Yes would no longer count)
  const busy = !!(plan.status && (plan.status.running || plan.status.ask));
  for (const b of $('kit-pc-list').querySelectorAll('button')) {
    b.disabled = busy;
    b.onclick = () => (b.dataset.kitMsvc
      ? kitRemove({ msvc: true }, `Delete Microsoft's C++ components downloaded for clone building (${mb(plan.msvc_left)})? Without Visual Studio, a kit set up or repaired later asks Microsoft's license again and downloads them again (${plan.msvc_text || 'a 300-500 MB download, about 1.3 GB on disk once unpacked'}).`)
      : b.dataset.kitUnknown
        ? kitRemove({ unknown: true }, 'Delete the downloads in the clone kit folder that belong to no known Wrexxial release?')
        : kitRemove({ tag: b.dataset.kitTag }, `Delete the clone kit and the downloads for Wrexxial ${b.dataset.kitTag}? Microsoft's C++ components downloaded for clone building go too when no other kit uses them. Modules already built stay; Wrexxial's own setup files are not touched.`));
  }
}
function kitRender(plan) {
  KIT.plan = plan;
  const running = !!(plan.status && plan.status.running);
  // (the Yes/No box only while the live status has a question open: a No, a Remove or a new run dropped it)
  if (running || !(plan.status && plan.status.ask)) $('kit-ask').classList.add('hidden');
  $('kit-game').textContent = kitGameName(plan.game);
  $('kit-dir').textContent = plan.kit || 'HoD Editor Files\\work\\clonekit';
  $('kit-mb').textContent = plan.kit_mb || 230;
  $('kit-zips-mb').textContent = plan.zips_mb || 170;
  $('kit-msvc-text').textContent = plan.msvc_text || 'a 300-500 MB download, about 1.3 GB on disk once unpacked';
  const words = { done: 'done', todo: 'to do', ask: 'asks first', blocked: 'blocked' };
  $('kit-steps').innerHTML = plan.steps.map((s) => `<li class="${s.state}"><span class="st">${words[s.state] || s.state}</span> ${esc(s.title)}` +
    `${s.size_text ? ' (' + esc(s.size_text) + ')' : s.bytes ? ' (' + mb(s.bytes) + ')' : ''}<span class="src">${esc(s.state === 'done' ? s.detail : [s.source, s.detail].filter(Boolean).join(': '))}</span></li>`).join('');
  const h = plan.health, m = plan.match;
  $('kit-progress').textContent = running ? `${plan.status.progress || 'Working…'} (${plan.status.seconds} s)` : plan.ready ? (h && h.ok ? `Ready: clones can be built for the game in use${m && m.how === 'same-api' ? " (the kit's runtime is another build of the game's, with the same functions)" : ''}.` :
    plan.repair && h.rebuild ? `The kit needs a repair: ${h.why.split(': open ')[0]}. Repair makes the kit again from the release's files (kept on this PC, or downloaded after asking).` :
    plan.repair ? `The kit needs a repair: ${h.msvc.why}. Repair gets Microsoft's C++ components again (it asks first); the rest of the kit stays.` +
      (plan.need_free ? ` It needs about ${(plan.need_free / 1073741824).toFixed(1)} GB of free disk space.` : '') :
    `The kit can't build for this game: ${h ? h.why : (m ? m.why : '')}`) : plan.game.why ||
    (plan.size || plan.downloads ? 'Set up partly: Resume goes on from the last finished step.' : 'Not set up yet: Start asks before each download.') +
    (plan.need_free ? ` It needs about ${(plan.need_free / 1073741824).toFixed(1)} GB of free disk space while the kit is made.` : '');
  const files = plan.ready || plan.size || plan.downloads;
  $('kit-remove').classList.toggle('hidden', !files || running);
  $('kit-remove').textContent = plan.ready || plan.size ? 'Remove the kit' : 'Clear downloads';
  const w = kitStartWord(plan);
  $('kit-start').classList.toggle('hidden', !w || running);
  $('kit-start').textContent = w || 'Start';
  $('kit-cancel').classList.toggle('hidden', !running);
  kitPcRender(plan);
}
async function kitOpen() {
  $('kit-dlg').showModal();
  $('kit-ask').classList.add('hidden');
  $('kit-log').textContent = '';
  $('kit-progress').textContent = 'Looking…';
  try {
    const st = await api('/api/enemylib/kit_status');
    if (!st.running && st.ask) await post('/api/enemylib/kit_clear', {});   // (a question left open: the button asks it again)
    const plan = await api('/api/enemylib/kit_plan');
    KIT.running = !!plan.status.running;
    kitRender(plan);
    if (plan.status.log.length) $('kit-log').textContent = plan.status.log.join('\n');
    if (plan.status.running) kitPoll();
  } catch (err) { $('kit-progress').textContent = 'Could not look: ' + err.message; }
}
function kitAsk(ask) {
  $('kit-ask').classList.remove('hidden');
  $('kit-question').textContent = ask.question;
  $('kit-license').classList.toggle('hidden', !ask.license_url);
  if (ask.license_url) { $('kit-license-link').href = ask.license_url; $('kit-license-link').textContent = ask.license_url; }
  $('kit-yes').textContent = ask.license_url ? 'I accept the license: download' : `Download (${mb(ask.bytes)})`;
  for (const b of $('kit-pc-list').querySelectorAll('button')) b.disabled = true;   // (until it is answered: kitRender)
  $('kit-yes').onclick = () => { $('kit-ask').classList.add('hidden'); kitStart({ answer: { run: ask.run, step: ask.step } }); };
  $('kit-no').onclick = async () => {
    $('kit-ask').classList.add('hidden');
    let msg = '';
    try { await post('/api/enemylib/kit_clear', {}); kitRender(await api('/api/enemylib/kit_plan')); } catch (err) { msg = ' ' + err.message; }
    $('kit-progress').textContent = `Stopped: nothing was downloaded for that step. ${kitStartWord(KIT.plan) || 'Resume'} asks again.${msg}`;
  };
  $('kit-start').classList.add('hidden');
}
async function kitStart(body) {
  try {
    await post('/api/enemylib/kit_start', body || {});
    KIT.running = true;
    kitPoll();
  } catch (err) {
    let msg = 'Could not start: ' + err.message;
    try { kitRender(await api('/api/enemylib/kit_plan')); } catch (e) { msg += ' ' + e.message; }
    $('kit-progress').textContent = kitWord(msg, KIT.plan);
  }
}
async function kitPoll() {
  if (KIT.polling) return;
  KIT.polling = true;
  let over = false;   // (this run ended and the dialog shows its end: a run started from here on is polled on its own)
  $('kit-start').classList.add('hidden'); $('kit-cancel').classList.remove('hidden'); $('kit-remove').classList.add('hidden');
  for (const b of $('kit-pc-list').querySelectorAll('button')) b.disabled = true;
  try {
    for (;;) {
      const st = await api('/api/enemylib/kit_status');
      KIT.running = !!st.running;
      $('kit-progress').textContent = `${st.progress || 'Working…'} (${st.seconds} s)`;
      $('kit-log').textContent = st.log.join('\n');
      $('kit-log').scrollTop = $('kit-log').scrollHeight;
      if (st.running) { await new Promise((r) => setTimeout(r, 1000)); continue; }
      const plan = await api('/api/enemylib/kit_plan');
      kitRender(plan);
      const fit = st.result && st.result.match;   // (a kit made for a game whose runtime doesn't fit it: no success)
      if (st.ask) kitAsk(st.ask);
      else if (st.error) $('kit-progress').textContent = 'Stopped: ' + kitWord(st.error, plan);
      else if (st.cancelled) $('kit-progress').textContent = `Cancelled: ${kitStartWord(plan) || 'Resume'} goes on from the last finished step.`;
      else if (st.result && fit && !fit.ok) status(`The clone kit for Wrexxial's ${st.result.tag} is made, but it can't build for the game in use: ${fit.why}`, true);
      else if (st.result) status(st.result.repaired ? `Clone building is repaired for Wrexxial's ${st.result.tag}` : `Clone building is set up for Wrexxial's ${st.result.tag} (${st.result.mb} MB kept)`);
      // (the question and the buttons are up now: a Yes, Start, Resume or Repair pressed while the library reloads
      // starts a run that kitStart polls on its own; this poll is done with the dialog)
      over = true;
      KIT.polling = false;
      await loadLib(true);
      break;
    }
  } catch (err) {
    if (!over) $('kit-progress').textContent = 'Lost track of it: ' + err.message;
    else status('Could not load the enemy library: ' + err.message, true);
  } finally { if (!over) KIT.polling = false; }
}
// What Remove deletes, in words (the confirm): the kit, our downloads of its release (partial ones too), Microsoft's
// components we downloaded when no other kit is left. Wrexxial's own setup files are never touched.
function kitRemoveText(plan) {
  const what = [];
  if (plan.ready || plan.size) what.push(`the clone kit (${mb(plan.size) || 'under 1 MB'})`);
  if (plan.downloads) what.push(`its downloads (${mb(plan.downloads) || 'under 1 MB'}, partial ones too)`);
  if (plan.msvc_ours) what.push(`Microsoft's C++ components downloaded for it (${mb(plan.msvc_ours)}; another kit or a repair downloads them again, after asking)`);
  return `Delete ${what.join(', ') || 'the clone kit'}? Building clones for this game then needs setting it up again. ` +
    "Modules already built stay; Wrexxial's own setup files are not touched.";
}
async function kitRemove(body, question) {
  if (!confirm(question)) return;
  let msg = '';
  try {
    const r = await post('/api/enemylib/kit_remove', body);
    status(r.msvc ? `Microsoft's C++ components removed (${r.freed_mb} MB freed)`
      : r.unknown ? `Downloads of no known release removed (${r.freed_mb} MB freed)`
        : `Clone kit for Wrexxial ${r.tag} removed (${r.freed_mb} MB freed)`);
  } catch (err) { msg = 'Not all removed: ' + err.message; }
  try { kitRender(await api('/api/enemylib/kit_plan')); await loadLib(true); } catch (err) { msg += ' ' + err.message; }
  if (msg) $('kit-progress').textContent = kitWord(msg, KIT.plan);
}
$('em-kit').onclick = kitOpen;
$('kit-start').onclick = () => kitStart({});
$('kit-cancel').onclick = async () => { try { await post('/api/enemylib/kit_cancel', {}); $('kit-progress').textContent = 'Cancelling…'; } catch (err) { $('kit-progress').textContent = err.message; } };
$('kit-close').onclick = () => $('kit-dlg').close();
$('kit-remove').onclick = () => KIT.plan && KIT.plan.tag && kitRemove({ tag: KIT.plan.tag }, kitRemoveText(KIT.plan));   // (the server needs the tag named)
window.addEventListener('beforeunload', (ev) => { if (S.dirty) { ev.preventDefault(); ev.returnValue = ''; } });
// (enemies#clone-kit, the Mod Loader's link for a game mod that needs clone building: the kit dialog opens at once)
loadLib().then(() => { status('Ready'); if (location.hash === '#clone-kit') kitOpen(); })
  .catch((err) => status('Could not load the enemy library: ' + err.message, true));
