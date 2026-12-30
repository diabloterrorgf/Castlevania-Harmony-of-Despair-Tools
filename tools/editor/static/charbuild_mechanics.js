'use strict';
// Build a Character: the Mechanics section (tools/charhost/mechanics.py): whole mechanics of other characters, the parts
// file's "mechanics" list. What a frame offers comes with /api/charbuild/frames (each frame's "mechanics").
//   CharMech.mount(el, {frame: () => the frame entry, anims: () => [body animation names], offBox: group => the "turn
//     off" checkbox of one of the frame's own actions, room: () => ({slots, borrows}) free for the mechanics,
//     change: () => {}})
//   CharMech.value() -> the "mechanics" list; CharMech.set(list) (a loaded parts file); CharMech.slots() (script slots
//   taken); CharMech.refresh() (another frame, body or moves: picks the new frame doesn't offer are dropped)
// Each offer has a "kind" (mechanics.py KINDS): "button" groups, and "cast" groups (souls, glyphs, spells ...: equipped
// in the skill slots, no script slot, each motion with what it is for and how long its animation must last). Each kind
// is listed under its own heading (KIND_TITLE); "command": weapon skills and martial arts, typed as their own character does.
window.CharMech = (function () {
  const M = {el: null, opt: null, on: [], forced: new Map()};   // on: [{from, group, anims}]; forced: own group -> the
                                                                //   "turn off" checkbox a pick ticked
  const esc = s => String(s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
  const key = m => m.from + ':' + m.group;
  const offers = () => (M.opt && M.opt.frame() && M.opt.frame().mechanics) || [];
  const offer = m => offers().find(o => key(o) === key(m));
  const picked = o => M.on.find(m => key(m) === key(o));
  const KIND_TITLE = {button: 'On a button', cast: 'Casts (equipped in the skill slots)',
    command: 'Weapon skills and martial arts (typed)'};

  function slots() { return M.on.reduce((n, m) => n + ((offer(m) || {}).slots || 0), 0); }
  function value() {
    return M.on.filter(offer).map(m => Object.assign({from: m.from, group: m.group},
      Object.keys(m.anims).length ? {anims: Object.assign({}, m.anims)} : {}));
  }
  function blocked(o) {   // (why it can't be picked now, or '')
    if (picked(o)) return '';
    const rb = o.rb && M.on.map(offer).find(x => x && x.rb);
    if (rb) return rb.name + ' is on RB already';
    const room = M.opt.room();
    return o.slots > room.slots ? 'no free slots left on this frame' : o.slots > room.borrows ?
      'too many moves from other characters' : '';
  }
  function turnOff(o) {   // (the frame's own RB action goes off with the pick; the Frame part shows it)
    o.turns_off.forEach(g => {
      const c = M.opt.offBox(g);
      if (c && !c.checked) { c.checked = true; M.forced.set(g, c); }
    });
  }
  function turnBack() {   // (on again once no pick needs it off; a box the user ticked stays, and so does another frame's)
    const need = new Set(M.on.map(offer).filter(Boolean).flatMap(o => o.turns_off));
    [...M.forced].forEach(([g, c]) => {
      if (need.has(g)) return;
      if (M.opt.offBox(g) === c && !c.disabled) c.checked = false;
      M.forced.delete(g);
    });
  }

  function motionLabel(o, id) {   // (a cast group's motion: which items play it, and the shortest animation it takes)
    const p = (o.plays || []).find(x => x.motion === id);
    return 'motion ' + id + (p ? ' (' + (p.for === 'all' ? (o.kind === 'command' ? 'every skill' : 'every cast') : p.for) + (p.min ? ', at least ' + p.min + ' s' : '') + ')' : '');
  }
  function draw() {
    if (!M.el) return;
    const anims = M.opt.anims() || [];
    const kinds = [...new Set(offers().map(o => o.kind || 'button'))];
    M.el.innerHTML = kinds.map(k => (kinds.length > 1 || k !== 'button' ? '<div class="cb-row"><b>' +
      esc(KIND_TITLE[k] || k) + '</b></div>' : '') + offers().filter(o => (o.kind || 'button') === k).map(o => {
      const m = picked(o), why = blocked(o);
      return '<div class="cb-row"><label><input type="checkbox" data-mech="' + esc(key(o)) + '"' + (m ? ' checked' : '') +
        (why ? ' disabled' : '') + '> <b>' + esc(o.name) + '</b></label><span class="small">' + esc(o.what) + '</span>' +
        (why ? '<span class="muted small">(' + esc(why) + ')</span>' : '') + '</div>' + (!m ? '' :
        '<div class="cb-row small" data-mech-info="' + esc(key(o)) + '">' + (o.limit ? '<span>' + esc(o.limit) + '</span>' : '') +
        (o.turns_off.length ? '<span>' + esc(M.opt.frame().name) + '\'s own RB action (' + esc(o.turns_off.join(', ')) +
          ') is turned off.</span>' : '') +
        (o.kind === 'cast' ? '<span>Every motion needs an animation of the body\'s own: pick one where it has none.</span>' : '') +
        (o.tested ? '' : '<span class="muted">Not tested in the game yet.</span>') +
        o.motions.map(id => '<label>' + esc(motionLabel(o, id)) + ' <select data-mech-anim="' + esc(key(o)) + '" data-k="' + id +
          '"><option value="">auto</option>' + anims.map((a, i) => '<option value="' + i + '"' + (m.anims[id] === i ?
          ' selected' : '') + '>' + i + ' ' + esc(a) + '</option>').join('') + '</select></label>').join('') + '</div>');
    }).join('')).join('');
  }
  function onEvent(e) {
    const d = e.target.dataset;
    if (d.mech !== undefined) {
      const o = offers().find(x => key(x) === d.mech);
      M.on = M.on.filter(m => key(m) !== d.mech);
      if (e.target.checked) { M.on.push({from: o.from, group: o.group, anims: {}}); turnOff(o); }
      turnBack();
      draw();
      M.opt.change();
    } else if (d.mechAnim !== undefined) {
      const m = M.on.find(x => key(x) === d.mechAnim);
      if (e.target.value === '') delete m.anims[d.k]; else m.anims[d.k] = parseInt(e.target.value, 10);
      M.opt.change();
    }
  }
  function set(list) {
    M.on = [];
    M.forced.clear();
    (Array.isArray(list) ? list : []).forEach(m => {
      const o = m && typeof m === 'object' && offer(m);
      if (!o || picked(o)) return;
      const a = m.anims && typeof m.anims === 'object' && !Array.isArray(m.anims) ? m.anims : {};
      M.on.push({from: o.from, group: o.group, anims: Object.fromEntries(Object.entries(a).filter(([k, v]) =>
        o.motions.includes(+k) && Number.isInteger(v)))});
      // (the file's own "off" of the action a pick replaces goes with that pick too)
      o.turns_off.forEach(g => { const c = M.opt.offBox(g); if (c && c.checked && !c.disabled) M.forced.set(g, c); });
    });
    draw();
  }
  function refresh() {
    const n = (M.opt && M.opt.anims() || []).length;
    M.on = M.on.filter(offer);
    M.on.forEach(m => {
      turnOff(offer(m));
      if (n) Object.keys(m.anims).forEach(k => { if (m.anims[k] >= n) delete m.anims[k]; });
    });
    turnBack();
    draw();
  }
  function mount(el, opt) {
    M.el = el;
    M.opt = Object.assign({change: () => {}}, opt);
    el.addEventListener('change', onEvent);
    draw();
  }
  return {mount, value, set, slots, refresh};
})();
