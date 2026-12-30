'use strict';
// Build a Character: the character's own fields beyond looks and moves (tools/charhost/charbuild.py check()):
// Equipment (T-charmods-builder-equips): the parts file's "equips" {like, kinds, items}.
// Record (T-charmods-record-fields): the parts file's "record" {start, fixed, growth}: the def record's equipment
//   defaults by slot, the slots the player can't change, the weapon/skill growth list (
//   docs/research/charhost/DEF_RECORD_FIELDS.md).
// Abilities (T-charmods-builder-moves): the parts file's "abilities" {kick, kick_speed, backdash, air_backdash, slide,
//   run}, the Movement section's extra settings (hod.modifier calls in the character's script).
//   CharFields.mount({frame: () => the frame entry of /api/charbuild/frames})
//   CharFields.value() -> {equips?, record?}; CharFields.set(parts) (a loaded parts file); CharFields.refresh() (frame changed)
// The item list comes from /api/charbuild/items: the game's own items (needs the game) and the items of the mods in the
// Mod Loader. Another mod's item goes by its UUID: that text in "equips"; in "record" an object {item: uuid, kind,
// name, mod: {uuid, name}, slot?} (charbuild._mod_item).
window.CharFields = (function () {
  const F = {opt: null, items: null, itemsErr: '', byId: {}, byUuid: {}, byLabel: {}, eq: {like: true, kinds: [], items: []},
             rec: {start: {}, fixed: null, growth: null}, ab: {}};
  const SLOTS = {2: 'Armour (head)', 3: 'Armour (body)', 4: 'Armour (arms)', 5: 'Armour (feet)', 6: 'Accessory 1',
                 7: 'Accessory 2', 8: 'Skill 1', 9: 'Skill 2', 10: 'Skill 3', 11: 'Skill 4', 12: 'Special', 13: 'Soul',
                 14: 'Item'};
  const GROWTH = {none: 'nothing', owned: 'copies owned of these items', mastery: 'mastery of these skills'};
  const KINDS = ['weapon', 'armor', 'subweapon', 'soul', 'darkmagic', 'spell', 'glyph', 'spirit', 'beast', 'martial',
                 'consumable'];
  const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
  const esc = s => String(s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
  const $ = id => document.getElementById(id);

  async function loadItems() {   // (once: [{id, kind, name}] of the game's own items, and the mods' items by UUID)
    if (F.items) return F.items;
    try {
      const r = await fetch('/api/charbuild/items', {cache: 'no-store'});
      const j = await r.json();
      if (!r.ok || j.error) throw new Error(j.error || r.statusText);
      F.items = j.items;
      setModItems(j.mod_items || []);
    } catch (e) {
      F.items = [];
      F.itemsErr = e.message;
    }
    F.items.forEach(it => { F.byId[it.id] = it; });
    $('cb-items-dl').innerHTML = F.items.map(it => label(it.id)).concat(Object.keys(F.byLabel))
      .map(t => '<option value="' + esc(t) + '">').join('');
    return F.items;
  }
  function setModItems(list) {   // (two items with one label: the later one's shows the start of its UUID too)
    F.byUuid = {}; F.byLabel = {};
    list.forEach(it => {
      let t = it.name + ' (' + it.kind + ', ' + it.mod.name + ')';
      if (F.byLabel[t]) t += ' ' + it.uuid.slice(0, 8);
      F.byUuid[it.uuid] = Object.assign({label: t}, it);
      F.byLabel[t] = it.uuid;
    });
  }
  // another mod's item as the record holds it, or null for a UUID no added mod has
  function modItem(uuid) {
    const it = F.byUuid[uuid];
    if (!it) return null;
    const o = {item: it.uuid, kind: it.kind, name: it.name, mod: {uuid: it.mod.uuid, name: it.mod.name}};
    if (it.slot) o.slot = it.slot;
    return o;
  }
  // a record item from a loaded parts file: an id, or another mod's item (the server checks the rest); else undefined
  const recItem = v => Number.isInteger(v) ? v : v && typeof v === 'object' && UUID_RE.test(v.item) && v.mod &&
    typeof v.mod === 'object' ? v : undefined;
  function label(x) {
    if (x && typeof x === 'object') return F.byUuid[x.item] ? F.byUuid[x.item].label : (x.name || x.item) + ' (' + x.kind + ', ' + (x.mod.name || 'another mod') + ')';
    if (typeof x === 'string') return F.byUuid[x] ? F.byUuid[x].label : x;
    const it = F.byId[x];
    return it ? it.name + ' (' + it.kind + ' #' + x + ')' : 'item #' + x;
  }
  // an item typed or picked: its id (a label from the list, "#1551" or a bare number) or a UUID; null when neither
  function parseItem(t) {
    t = String(t || '').trim();
    if (UUID_RE.test(t)) return t.toLowerCase();
    if (Object.prototype.hasOwnProperty.call(F.byLabel, t)) return F.byLabel[t];
    const m = t.match(/#(\d+)\)?$/) || t.match(/^(\d+)$/);
    if (m) return parseInt(m[1], 10);
    const hit = (F.items || []).filter(it => it.name.toLowerCase() === t.toLowerCase());
    return hit.length === 1 ? hit[0].id : null;
  }

  // ---------------------------------------------------------------------------------------------- equipment
  function drawEquips() {
    const f = F.opt.frame();
    $('cb-eq-likename').textContent = f.name;
    $('cb-eq-like').checked = F.eq.like;
    $('cb-eq-like').disabled = !f.equipment;
    $('cb-eq-kinds').innerHTML = '<span class="muted">Every item of these kinds:</span> ' + KINDS.map(k =>
      '<label><input type="checkbox" value="' + k + '"' + (F.eq.kinds.includes(k) ? ' checked' : '') + '> ' + k + '</label>').join(' ');
    $('cb-eq-kinds').querySelectorAll('input').forEach(c => c.onchange = () => {
      F.eq.kinds = [...$('cb-eq-kinds').querySelectorAll('input:checked')].map(x => x.value);
    });
    $('cb-eq-items').innerHTML = F.eq.items.map((x, i) => '<li>' + esc(label(x)) +
      ' <button type="button" data-eq-del="' + i + '" title="Remove">×</button></li>').join('');
    $('cb-eq-items').querySelectorAll('button').forEach(b => b.onclick = () => {
      F.eq.items.splice(+b.dataset.eqDel, 1);
      drawEquips();
    });
    $('cb-eq-info').textContent = F.itemsErr ? 'item names need the game (' + F.itemsErr + '): type an item id or UUID' : '';
  }
  function addEquip() {
    const x = parseItem($('cb-eq-pick').value);
    if (x === null) { $('cb-eq-info').textContent = 'not an item of the list, an item id or a UUID'; return; }
    if (!F.eq.items.includes(x)) F.eq.items.push(x);
    $('cb-eq-pick').value = '';
    drawEquips();
  }

  // ---------------------------------------------------------------------------------------------- abilities
  // [field, label, lowest, highest, no change, unit, help]
  const ABIL = [
    ['kick_speed', 'Dive kick speed', 25, 400, 100, '%', ''],
    ['backdash', 'Backdash speed', 25, 400, 100, '%', 'distance follows the speed; the Chained backdash move\'s own speed multiplies with it (150% and 1.5 times: 225%)'],
    ['air_backdash', 'Air backdashes', 0, 3, 0, '', 'backdashes in the air before landing'],
    ['slide', 'Slide boost', 0, 100, 0, '', 'the boots\' slide ability: Slick Boots 10, Slide Boots 40; not added to worn boots, the higher one counts'],
    ['run', 'Run boost', 0, 100, 0, '', 'the boots\' run ability: Mercury Boots 20, Winged Boots 50, Sonic Boots 60; not added to worn boots, the higher one counts'],
  ];
  function drawAbil() {
    const a = F.ab;
    let h = '<div class="cb-row"><label style="min-width:9em" title="Down + Jump in the air">Dive kick</label><select id="cb-ab-kick">' +
      [['', "the frame's own"], ['1', 'yes'], ['0', 'no']].map(([v, t]) => '<option value="' + v + '"' +
        ((a.kick === undefined ? '' : a.kick ? '1' : '0') === v ? ' selected' : '') + '>' + t + '</option>').join('') + '</select></div>';
    for (const [k, name, lo, hi, own, unit, help] of ABIL)
      h += '<div class="cb-row"><label style="min-width:9em"' + (help ? ' title="' + esc(help) + '"' : '') + '>' + name + '</label>' +
        '<input type="number" id="cb-ab-' + k + '" min="' + lo + '" max="' + hi + '" step="1" value="' + (a[k] === undefined ? own : a[k]) +
        '" style="width:5em">' + (unit ? ' ' + unit : '') + (help ? ' <span class="muted">' + esc(help) + '</span>' : '') + '</div>';
    $('cb-abil').innerHTML = h;
    $('cb-ab-kick').onchange = e => { if (e.target.value === '') delete a.kick; else a.kick = e.target.value === '1'; };
    for (const [k, , lo, hi, own] of ABIL) $('cb-ab-' + k).onchange = e => {
      const v = Math.round(Number(e.target.value));
      const x = e.target.value === '' || !Number.isFinite(v) ? own : Math.min(hi, Math.max(lo, v));
      e.target.value = x;
      if (x === own) delete a[k]; else a[k] = x;
    };
  }

  // ---------------------------------------------------------------------------------------------- record
  const stockRec = () => F.opt.frame().record || {fixed: [], start: {}, growth: {by: 'none', items: []}, room: 0};
  const fixedNow = () => F.rec.fixed || stockRec().fixed;
  const growthNow = () => F.rec.growth || stockRec().growth;
  function drawRecord() {
    const st = stockRec(), fx = fixedNow();
    let h = '<tr><th>Slot</th><th>Starts with</th><th title="The player can\'t change it (the equipment menu shows it, the cursor skips it); its item comes back when lost">Fixed</th></tr>';
    h += '<tr><td>Hands</td><td class="muted">the Weapon part</td><td>' + [0, 1].map(n => '<input type="checkbox" data-rec-fix="' + n + '"' +
      (fx.includes(n) ? ' checked' : '') + '>').join(' ') + '</td></tr>';
    for (const n of Object.keys(SLOTS).map(Number)) {
      const own = st.start[n], v = F.rec.start[n];
      const ph = own === undefined ? "the frame's own" : own ? label(own) : 'empty';
      h += '<tr><td>' + esc(SLOTS[n]) + '</td><td><input data-rec-slot="' + n + '" list="cb-items-dl" placeholder="' + esc(ph) +
        '" value="' + esc(v === undefined ? '' : v === 0 ? '0' : label(v)) + '" style="width:16em"></td><td><input type="checkbox" data-rec-fix="' + n + '"' +
        (fx.includes(n) ? ' checked' : '') + '></td></tr>';
    }
    $('cb-rec-slots').innerHTML = h;
    $('cb-rec-slots').querySelectorAll('input[data-rec-fix]').forEach(c => c.onchange = () => {
      F.rec.fixed = [...$('cb-rec-slots').querySelectorAll('input[data-rec-fix]:checked')].map(x => +x.dataset.recFix);
    });
    $('cb-rec-slots').querySelectorAll('input[data-rec-slot]').forEach(c => c.onchange = () => {
      const n = +c.dataset.recSlot, t = c.value.trim();
      if (!t) { delete F.rec.start[n]; $('cb-rec-info').textContent = ''; return; }
      if (F.rec.start[n] && t === label(F.rec.start[n])) return;   // (unchanged: a mod's item whose mod isn't here stays)
      let x = t === '0' ? 0 : parseItem(t);
      if (typeof x === 'string') x = modItem(x);
      if (x === null) { $('cb-rec-info').textContent = SLOTS[n] + ': an item of the list or its id (0: empty)'; return; }
      F.rec.start[n] = x;
      $('cb-rec-info').textContent = '';
      c.value = x === 0 ? '0' : label(x);
    });
    const g = growthNow();
    $('cb-rec-by').innerHTML = Object.keys(GROWTH).map(k => '<option value="' + k + '"' + (g.by === k ? ' selected' : '') + '>' + esc(GROWTH[k]) + '</option>').join('');
    $('cb-rec-room').textContent = st.room ? 'up to ' + st.room + ' items (the frame\'s record)' : "this frame's record has no room for a list";
    $('cb-rec-gitems').innerHTML = g.items.map((x, i) => '<li>' + esc(label(x)) +
      ' <button type="button" data-g-del="' + i + '" title="Remove">×</button></li>').join('');
    $('cb-rec-gitems').querySelectorAll('button').forEach(b => b.onclick = () => {
      const now = growthNow();   // (at the click: the mode may have changed since the draw)
      F.rec.growth = {by: now.by, items: now.items.filter((_x, i) => i !== +b.dataset.gDel)};
      drawRecord();
    });
  }
  function addGrowth() {
    const g = growthNow();
    let x = parseItem($('cb-rec-gpick').value);
    if (typeof x === 'string') x = modItem(x);
    if (x === null) { $('cb-rec-info').textContent = 'growth: an item of the list or its id'; return; }
    if (g.items.length >= stockRec().room) { $('cb-rec-info').textContent = 'growth: the frame\'s record holds ' + stockRec().room; return; }
    F.rec.growth = {by: g.by, items: g.items.concat([x])};
    $('cb-rec-gpick').value = '';
    drawRecord();
  }
  function recordValue() {
    const out = {}, st = stockRec();
    if (Object.keys(F.rec.start).length) out.start = Object.fromEntries(Object.entries(F.rec.start).map(([k, v]) => [String(k), v]));
    if (F.rec.fixed && JSON.stringify([...F.rec.fixed].sort((a, b) => a - b)) !== JSON.stringify(st.fixed)) out.fixed = [...F.rec.fixed].sort((a, b) => a - b);
    const g = F.rec.growth;
    if (g && (g.by !== st.growth.by || JSON.stringify(g.items) !== JSON.stringify(st.growth.items))) out.growth = {by: g.by, items: g.items.slice()};
    return Object.keys(out).length ? out : null;
  }

  return {
    mount(opt) {
      F.opt = opt;
      $('cb-eq-like').onchange = e => { F.eq.like = e.target.checked; };
      $('cb-eq-add').onclick = addEquip;
      $('cb-eq-pick').onkeydown = e => { if (e.key === 'Enter') addEquip(); };
      $('cb-rec-by').onchange = e => { F.rec.growth = {by: e.target.value, items: growthNow().items.slice()}; };
      $('cb-rec-gadd').onclick = addGrowth;
      $('cb-rec-gpick').onkeydown = e => { if (e.key === 'Enter') addGrowth(); };
      drawEquips(); drawRecord(); drawAbil();
      loadItems().then(() => { drawEquips(); drawRecord(); });
    },
    refresh() { F.rec = {start: {}, fixed: null, growth: null}; drawEquips(); drawRecord(); },
    value() {
      const out = {}, f = F.opt.frame();
      const like = f.equipment ? F.eq.like : true;
      if (!like || F.eq.kinds.length || F.eq.items.length)
        out.equips = {like, kinds: F.eq.kinds.slice(), items: F.eq.items.slice()};
      const rec = recordValue();
      if (rec) out.record = rec;
      if (Object.keys(F.ab).length) out.abilities = Object.assign({}, F.ab);
      return out;
    },
    set(p) {
      const e = p && p.equips && typeof p.equips === 'object' ? p.equips : {};
      F.eq = {like: e.like !== false,
              kinds: Array.isArray(e.kinds) ? e.kinds.filter(k => KINDS.includes(k)) : [],
              items: Array.isArray(e.items) ? e.items.filter(x => Number.isInteger(x) || (typeof x === 'string' && UUID_RE.test(x))) : []};
      const r = p && p.record && typeof p.record === 'object' ? p.record : {};
      const ints = a => Array.isArray(a) ? a.filter(x => Number.isInteger(x)) : null;
      F.rec = {start: {}, fixed: ints(r.fixed), growth: null};
      if (r.start && typeof r.start === 'object')
        for (const [k, v] of Object.entries(r.start)) if (SLOTS[k] && recItem(v) !== undefined) F.rec.start[+k] = v;
      if (r.growth && typeof r.growth === 'object' && GROWTH[r.growth.by || 'none'])
        F.rec.growth = {by: r.growth.by || 'none', items: (Array.isArray(r.growth.items) ? r.growth.items : []).filter(v => recItem(v) !== undefined)};
      const ab = p && p.abilities && typeof p.abilities === 'object' ? p.abilities : {};
      F.ab = {};
      if (typeof ab.kick === 'boolean') F.ab.kick = ab.kick;
      for (const [k, , lo, hi, own] of ABIL) if (Number.isInteger(ab[k]) && ab[k] >= lo && ab[k] <= hi && ab[k] !== own) F.ab[k] = ab[k];
      drawEquips(); drawRecord(); drawAbil();
    },
    loadItems, setModItems, parseItem, label,
  };
})();
