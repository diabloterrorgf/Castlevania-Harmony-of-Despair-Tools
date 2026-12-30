// In-page suite for Build a Character (/charbuild), run by tools/modloader/test_charbuild_page.py. The build call is
// caught here (window.fetch) so nothing is added to the Mod Loader; charhost/test_charbuild.py builds for real.
(async () => {
  const out = [], wait = ms => new Promise(r => setTimeout(r, ms));
  const ok = (name, cond, info) => out.push([name, !!cond, info === undefined ? '' : String(info)]);
  const until = async (f, ms = 20000) => { for (let t = 0; t < ms; t += 100) { if (f()) return true; await wait(100); } return false; };
  try {
    ok('the 12 frames are listed', $('cb-frame').options.length === 12, $('cb-frame').options.length);
    ok('Jonathan is the first frame shown', $('cb-frame').value === 'jonathan');
    ok('the frame own art: no stand-ins', await until(() => CB.plan && CB.plan.remaps.length === 0) &&
       $('cb-body-moves').classList.contains('hidden'));
    $('cb-body').value = 'alucard';
    $('cb-body').onchange();
    ok('Alucard\'s body on Jonathan: a plan', await until(() => CB.plan && CB.plan.remaps.length === 79), CB.plan && CB.plan.remaps.length);
    const rows = document.querySelectorAll('#cb-picks tr');
    ok('the stand-in moves are listed', rows.length === CB.plan.remaps.filter(r => r[2] !== 'same').length && rows.length > 0, rows.length);
    const whip = document.querySelector('#cb-picks select[data-m="187"]');
    ok('the whip (187) can be picked', !!whip && whip.options.length === CB.plan.anims.length);
    whip.value = '3';
    whip.onchange();
    ok('the preview draws both', await until(() => CB.pv.frame && CB.pv.body),
       JSON.stringify([!!CB.pv.frame, !!CB.pv.body]));
    await wait(300);
    const px = c => { const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; let n = 0; for (let i = 3; i < d.length; i += 4) n += d[i] > 0; return n; };
    ok('the preview canvases hold pixels', px($('cb-pv-frame')) > 50 && px($('cb-pv-body')) > 50, px($('cb-pv-frame')) + '/' + px($('cb-pv-body')));
    const cvf = Object.assign(document.createElement('canvas'), {width: 200, height: 200});
    const low = () => { cvf.width = 200; drawAnim(cvf, 0, 0, {x: 100, y: 100, z: 1}); const d = cvf.getContext('2d').getImageData(0, 0, 200, 200).data;
      let y = -1; for (let i = 3; i < d.length; i += 4) if (d[i]) y = i / 800 | 0; return y; };
    ok('the move editor draws his body with its feet on the floor line', CB.plan.up === 25 && CB.plan.floor === 0 && low() === 99, CB.plan.up + ' / ' + low());
    ok('the voice list has the ten voiced characters and none', $('cb-voice').options.length === 11, $('cb-voice').options.length);
    const setVoice = v => { $('cb-voice').value = v; $('cb-voice').onchange({target: $('cb-voice')}); };
    setVoice('alucard');
    $('cb-mv-walk_speed').value = '1.5';
    $('cb-mv-air_jumps_max').value = '2';
    $('cb-st-hp').value = '420';
    $('cb-name').value = 'Suite Vlad';
    const p = parts();
    ok('the parts: frame, body, pick, voice', p.frame === 'jonathan' && p.body.from === 'alucard' && p.body.pick['187'] === 3 &&
       p.voice.from === 'alucard', JSON.stringify(p.body));
    ok('the parts: move and stats changed only', p.move.walk_speed === 1.5 && p.move.air_jumps_max === 2 && p.stats.hp === 420 &&
       !('mp' in p.stats) && !('jump_velocity' in p.move), JSON.stringify([p.move, p.stats]));
    const chk = await post('/api/charbuild/check', {parts: p});
    ok('the server accepts the parts', chk.parts && chk.parts.frame === 'jonathan' && chk.parts.uuids.length === 3, JSON.stringify(chk).slice(0, 200));
    let bad = null;
    try { await post('/api/charbuild/check', {parts: Object.assign({}, p, {frame: 'fuma', move: {}, voice: {lines: {WAZA01: null}}})}); } catch (e) { bad = e.message; }
    ok('a skill line on a frame without voices is refused', bad && bad.includes('no voices of its own'), bad);
    // native moves from another character (spec v0.31 borrow)
    ok('the Moves panel has the native move picker', !!document.querySelector('#cb-moves-lib select[data-nat-from]') &&
       !!document.querySelector('#cb-moves-lib button[data-nat-add]'));
    const pn = Object.assign({}, p, {frame: 'soma', voice: null, move: {}, native_off: [],
                                     moves: [{native: {from: 'simon', state: 23}, trigger: 'up-x'}]});
    const cn = await post('/api/charbuild/check', {parts: pn});
    ok('the server takes Simon\'s whip on a Soma frame', cn.parts && cn.parts.moves.length === 1 &&
       cn.parts.moves[0].native.from === 'simon' && cn.parts.moves[0].trigger === 'up-x', JSON.stringify(cn).slice(0, 200));
    bad = null;
    try { await post('/api/charbuild/check', {parts: Object.assign({}, pn, {moves: [{native: {from: 'jonathan', state: 23}}]})}); } catch (e) { bad = e.message; }
    ok('Jonathan\'s 23 (the ctrl tail) on a Soma frame is refused', bad && bad.includes('ctrl+0x348'), bad);
    bad = null;
    try { await post('/api/charbuild/check', {parts: Object.assign({}, pn, {moves: [{native: {from: 'soma', state: 37}}]})}); } catch (e) { bad = e.message; }
    ok('a native move not in the list is refused', bad && bad.includes('not one of the native moves'), bad);
    // Mechanics from other characters (T-charmods-mix-mechanics)
    const mech = k => document.querySelector('#cb-mech input[data-mech="' + k + '"]');
    const tick = (el, on) => { el.checked = on; el.dispatchEvent(new Event('change', {bubbles: true})); };
    const offBox = g => document.querySelector('#cb-off input[value="' + g + '"]');
    const meter = () => (document.querySelector('#cb-moves-lib b') || {}).textContent;
    ok('nothing picked: no mechanics part', !('mechanics' in parts()) && CharMech.slots() === 0);
    ok('Jonathan is offered what fits him', [...document.querySelectorAll('#cb-mech input[data-mech]')].map(x => x.dataset.mech).sort().join() ===
       'alucard:alucard_skills,alucard:dark_magic,alucard:mist,alucard:shield,charlotte:charge,charlotte:spells,julius:omnia_vanitas,' +
       'maria:beasts,maria:skills,shanoa:glyphs,shanoa:magnes,simon:simon_skills,soma:soma_skills,soma:souls,yoko:spirits',
       $('cb-mech').textContent.slice(0, 200));
    ok('... the casts under their own heading, not Simon\'s subweapons (he throws his own)',
       /Casts \(equipped in the skill slots\)/.test($('cb-mech').textContent) && !mech('simon:subweapons'));
    ok('... the typed ones under theirs, not the Uppercuts (he has his own)',
       /Weapon skills and martial arts \(typed\)/.test($('cb-mech').textContent) && !mech('richter:richter_uppercut'));
    tick(mech('shanoa:magnes'), true);
    ok('Magnes: in the parts, with Jonathan\'s own RB action off', JSON.stringify(parts().mechanics) === '[{"from":"shanoa","group":"magnes"}]' &&
       offBox('mp_skill').checked && parts().native_off.join() === 'mp_skill', JSON.stringify([parts().mechanics, parts().native_off]));
    ok('it says so, and that it is not tested', /own RB action \(mp_skill\) is turned off/.test($('cb-mech').textContent) &&
       /Not tested in the game yet/.test($('cb-mech').textContent));
    ok('its two states count in the slot meter', meter() === '2 of 9 script slots', meter());
    ok('another one on RB can\'t be picked, the shield guard can', mech('alucard:mist').disabled && !mech('alucard:shield').disabled);
    tick(mech('alucard:shield'), true);
    const ma = document.querySelector('#cb-mech select[data-mech-anim="shanoa:magnes"][data-k="250"]');
    ma.value = '3'; ma.dispatchEvent(new Event('change', {bubbles: true}));
    const cme = await post('/api/charbuild/check', {parts: parts()});
    ok('the server takes both, with the picked animation', cme.parts && JSON.stringify(cme.parts.mechanics) ===
       '[{"from":"shanoa","group":"magnes","anims":{"250":3}},{"from":"alucard","group":"shield"}]', JSON.stringify(cme).slice(0, 300));
    offBox('mp_skill').checked = false;
    bad = null;
    try { await post('/api/charbuild/check', {parts: parts()}); } catch (e) { bad = e.message; }
    ok('his own RB action turned on again: refused in plain words', bad && bad.includes('turn that off in the Frame part'), bad);
    bad = null;
    try { await post('/api/charbuild/check', {parts: Object.assign(parts(), {mechanics: [{from: 'simon', group: 'subweapons'}]})}); } catch (e) { bad = e.message; }
    ok('Simon\'s subweapons on Jonathan are refused', bad && bad.includes('isn\'t needed'), bad);
    offBox('mp_skill').checked = true;
    tick(mech('soma:souls'), true);
    ok('a cast takes no script slot', meter() === '2 of 9 script slots' && !mech('alucard:dark_magic').disabled, meter());
    ok('its motions say which items play them and how long', /motion 239 \(all but Cave Troll, Merman, at least 0.25 s\)/.test(
       $('cb-mech').textContent) && /motion 223 \(Cave Troll, Merman\)/.test($('cb-mech').textContent), $('cb-mech').textContent.slice(0, 900));
    const sa = document.querySelector('#cb-mech select[data-mech-anim="soma:souls"][data-k="239"]');
    sa.value = '4'; sa.dispatchEvent(new Event('change', {bubbles: true}));
    const cso = await post('/api/charbuild/check', {parts: parts()});
    ok('the server takes souls beside Magnes and the shield guard', cso.parts && JSON.stringify(cso.parts.mechanics.map(m => m.group)) ===
       '["magnes","shield","souls"]' && cso.parts.mechanics[2].anims['239'] === 4, JSON.stringify(cso).slice(0, 300));
    tick(mech('soma:souls'), false);
    ok('unpicked: gone from the parts', !parts().mechanics.some(m => m.group === 'souls'));
    tick(mech('julius:omnia_vanitas'), true);
    ok('a martial art takes one script slot and no button', meter() === '3 of 9 script slots', meter());
    const car = await post('/api/charbuild/check', {parts: parts()});
    ok('the server takes it beside Magnes', car.parts && car.parts.mechanics.some(m => m.group === 'omnia_vanitas'), JSON.stringify(car).slice(0, 300));
    tick(mech('julius:omnia_vanitas'), false);
    try { bad = ''; await post('/api/charbuild/check', {parts: Object.assign(parts(), {mechanics: [{from: 'richter', group: 'richter_uppercut'}]})}); } catch (e) { bad = e.message; }
    ok('another Uppercut on Jonathan is refused', bad && bad.includes('is typed like a martial art'), bad);
    CharMoves.set([{id: 'slide'}, {id: 'uppercut'}]);
    CharMech.refresh();
    ok('the slots are shared with the moves', meter() === '4 of 9 script slots' && offBox('mp_skill').checked, meter());
    CharMoves.set([]);
    CharMech.set([{from: 'charlotte', group: 'charge', anims: {258: 2, 999: 1, 259: '<b>'}}, {from: 'soma', group: 'guardian'}, {from: '<b>', group: 5}, null]);
    ok('a loaded parts file\'s mechanics are cleaned', JSON.stringify(parts().mechanics) === '[{"from":"charlotte","group":"charge","anims":{"258":2}}]',
       JSON.stringify(parts().mechanics));
    CharMech.set(null);
    CharMoves.refresh();
    offBox('mp_skill').checked = false;
    ok('cleared: no mechanics part again', !('mechanics' in parts()) && meter() === '0 of 9 script slots', meter());
    tick(mech('shanoa:magnes'), true);
    tick(mech('shanoa:magnes'), false);
    ok('unpicked: his own RB action is on again', !offBox('mp_skill').checked && parts().native_off.length === 0, JSON.stringify(parts().native_off));
    offBox('mp_skill').checked = true;
    tick(mech('shanoa:magnes'), true);
    tick(mech('shanoa:magnes'), false);
    ok('turned off by hand before: it stays off', offBox('mp_skill').checked);
    CharMech.set([{from: 'shanoa', group: 'magnes'}]);
    CharMech.refresh();
    ok('a loaded character with a mechanic: still off', offBox('mp_skill').checked);
    tick(mech('shanoa:magnes'), false);
    ok('unpicked there: on again', !offBox('mp_skill').checked && !('mechanics' in parts()));
    // Equipment (OpenHoD equips: the frame's, kinds, items; T-charmods-builder-equips)
    ok('no equipment choice: no equips part', !('equips' in parts()));
    await CharFields.loadItems();
    ok('the item list has the game\'s items', CharFields.loadItems && document.querySelectorAll('#cb-items-dl option').length > 400,
       document.querySelectorAll('#cb-items-dl option').length);
    ok('Equipment names the frame', $('cb-eq-likename').textContent === frame().name, $('cb-eq-likename').textContent);
    $('cb-eq-like').checked = false; $('cb-eq-like').onchange({target: $('cb-eq-like')});
    const sk = document.querySelector('#cb-eq-kinds input[value="soul"]');
    sk.checked = true; sk.onchange();
    $('cb-eq-pick').value = '1551'; $('cb-eq-add').onclick();
    $('cb-eq-pick').value = '3F2A1C6E-6A1B-4C1D-9E2F-0A1B2C3D4E5F'; $('cb-eq-add').onclick();
    $('cb-eq-pick').value = 'no such thing'; $('cb-eq-add').onclick();
    ok('a bad item is refused in the page', $('cb-eq-info').textContent.includes('not an item'), $('cb-eq-info').textContent);
    const pe = parts();
    ok('the parts carry equips', pe.equips && pe.equips.like === false && pe.equips.kinds.join() === 'soul' &&
       JSON.stringify(pe.equips.items) === '[1551,"3f2a1c6e-6a1b-4c1d-9e2f-0a1b2c3d4e5f"]', JSON.stringify(pe.equips));
    ok('the listed item shows its name', /#1551/.test($('cb-eq-items').textContent) && !/^item #1551/.test($('cb-eq-items').textContent),
       $('cb-eq-items').textContent);
    const ce = await post('/api/charbuild/check', {parts: pe});
    ok('the server takes the equips', ce.parts && JSON.stringify(ce.parts.equips) === JSON.stringify(pe.equips), JSON.stringify(ce).slice(0, 300));
    document.querySelector('#cb-eq-items button').onclick();
    ok('an item can be removed', parts().equips.items.length === 1);
    CharFields.set({equips: {like: true, kinds: ['bogus', 'glyph'], items: ['<b>', 7]}});
    ok('a loaded parts file\'s equips are cleaned', JSON.stringify(parts().equips) === '{"like":true,"kinds":["glyph"],"items":[7]}',
       JSON.stringify(parts().equips));
    CharFields.set({});
    ok('cleared: no equips part again', !('equips' in parts()));
    // Starting equipment (the def record: T-charmods-record-fields)
    ok('no record change: no record part', !('record' in parts()));
    const slot = n => document.querySelector('#cb-rec-slots input[data-rec-slot="' + n + '"]');
    const fix = n => document.querySelector('#cb-rec-slots input[data-rec-fix="' + n + '"]');
    ok('13 slots and the hands listed; Jonathan\'s fixed slots checked', document.querySelectorAll('#cb-rec-slots input[data-rec-slot]').length === 13 &&
       fix(0).checked && fix(12).checked && !fix(3).checked, document.querySelectorAll('#cb-rec-slots input[data-rec-slot]').length);
    ok('the frame\'s own armour shows as the placeholder', /#712/.test(slot(3).placeholder), slot(3).placeholder);
    ok('Jonathan grows by mastery of his 12 sub-weapons', $('cb-rec-by').value === 'mastery' && $('cb-rec-gitems').children.length === 12);
    slot(3).value = '556'; slot(3).onchange();
    slot(14).value = '0'; slot(14).onchange();
    fix(12).checked = false; fix(12).onchange();
    slot(9).value = 'nonsense'; slot(9).onchange();
    ok('a bad slot item is refused in the page', $('cb-rec-info').textContent.includes('Skill 2'), $('cb-rec-info').textContent);
    $('cb-rec-by').value = 'owned'; $('cb-rec-by').onchange({target: $('cb-rec-by')});
    document.querySelector('#cb-rec-gitems button').onclick();
    const pr = parts().record;
    ok('the parts carry the record', pr && pr.start['3'] === 556 && pr.start['14'] === 0 && !('9' in pr.start) &&
       JSON.stringify(pr.fixed) === '[0,1,13]' && pr.growth.by === 'owned' && pr.growth.items.length === 11, JSON.stringify(pr));
    const cr = await post('/api/charbuild/check', {parts: parts()});
    ok('the server takes the record', cr.parts && cr.parts.record && cr.parts.record.start['3'] === 556, JSON.stringify(cr).slice(0, 300));
    $('cb-rec-gpick').value = '1551'; $('cb-rec-gadd').onclick();
    $('cb-rec-gpick').value = '1552'; $('cb-rec-gadd').onclick();
    ok('the growth list stops at the record\'s room', parts().record.growth.items.length === 12 && $('cb-rec-info').textContent.includes('holds 12'),
       $('cb-rec-info').textContent);
    CharFields.set({record: {start: {'3': 556, '99': 1, '4': '<b>'}, fixed: [0, 'x'], growth: {by: 'owned', items: [1551]}}});
    ok('a loaded parts file\'s record is cleaned', JSON.stringify(parts().record) === '{"start":{"3":556},"fixed":[0],"growth":{"by":"owned","items":[1551]}}',
       JSON.stringify(parts().record));
    CharFields.set({});
    ok('cleared: no record part again', !('record' in parts()));
    // ... another mod's item, by its UUID (T-charmods-record-mod-items)
    const mu = '1c9a1c52-6f0b-4a8e-9d57-2b6f0e4a7c31', au = '5e0c7d1a-0b1f-4f4e-8f3b-7a1d2c3b4e50', su = '5e0c7d1a-0b1f-4f4e-8f3b-7a1d2c3b4e51';
    const coat = {item: au, kind: 'armor', name: 'Night Coat', mod: {uuid: mu, name: 'Night Gear'}};
    slot(3).value = au; slot(3).onchange();
    ok('a UUID no added mod has is refused in the page', $('cb-rec-info').textContent.includes('Armour (body)') && !('record' in parts()));
    CharFields.setModItems([{uuid: au, kind: 'armor', name: 'Night Coat', mod: coat.mod},
                            {uuid: su, kind: 'subweapon', name: 'Night Star', mod: coat.mod, slot: 'skill'}]);
    slot(3).value = 'Night Coat (armor, Night Gear)'; slot(3).onchange();
    ok('a mod\'s item picked by its name', JSON.stringify(parts().record) === JSON.stringify({start: {'3': coat}}), JSON.stringify(parts().record));
    ok('... shown by its name', slot(3).value === 'Night Coat (armor, Night Gear)', slot(3).value);
    $('cb-rec-by').value = 'owned'; $('cb-rec-by').onchange({target: $('cb-rec-by')});
    document.querySelector('#cb-rec-gitems button').onclick();
    $('cb-rec-gpick').value = su.toUpperCase(); $('cb-rec-gadd').onclick();
    const mr = parts().record;
    ok('a growth item by its UUID, with its declared slot', mr.growth.items.length === 12 && mr.growth.items[11].item === su &&
       mr.growth.items[11].slot === 'skill', JSON.stringify(mr.growth));
    const cm = await post('/api/charbuild/check', {parts: parts()});
    ok('the server takes it as it is', cm.parts && JSON.stringify(cm.parts.record.start) === JSON.stringify({'3': coat}) &&
       cm.parts.record.growth.items[11].item === su, JSON.stringify(cm).slice(0, 300));
    CharFields.setModItems([]);
    CharFields.set({record: {start: {'3': coat, '4': {item: 'x'}, '5': null}}});
    slot(3).onchange();
    ok('a loaded character keeps an item whose mod is not here', JSON.stringify(parts().record) === JSON.stringify({start: {'3': coat}}) &&
       slot(3).value === 'Night Coat (armor, Night Gear)', JSON.stringify(parts().record));
    CharFields.set({});
    // Movement's extra settings (T-charmods-builder-moves)
    ok('no move setting: no abilities part', !('abilities' in parts()));
    ok('the help: boots are not added up, the chained backdash multiplies', ['slide', 'run'].every(k => $('cb-ab-' + k).parentNode.textContent.includes('not added to worn boots')) &&
       $('cb-ab-backdash').parentNode.textContent.includes('multiplies'), $('cb-abil').textContent);
    const setv = (id, v) => { $(id).value = v; $(id).onchange({target: $(id)}); };
    setv('cb-ab-kick', '1'); setv('cb-ab-backdash', '150'); setv('cb-ab-air_backdash', '9'); setv('cb-ab-slide', '40');
    setv('cb-ab-kick_speed', '');
    ok('the parts carry the move settings, held in range', JSON.stringify(parts().abilities) ===
       '{"kick":true,"backdash":150,"air_backdash":3,"slide":40}', JSON.stringify(parts().abilities));
    const ca = await post('/api/charbuild/check', {parts: parts()});
    ok('the server takes the move settings', ca.parts && ca.parts.abilities && ca.parts.abilities.backdash === 150, JSON.stringify(ca).slice(0, 300));
    CharFields.set({abilities: {kick: 'x', run: 50, slide: 999}});
    ok('a loaded parts file\'s move settings are cleaned and shown', JSON.stringify(parts().abilities) === '{"run":50}' &&
       $('cb-ab-run').value === '50' && $('cb-ab-kick').value === '', JSON.stringify(parts().abilities));
    CharFields.set({});
    ok('cleared: no abilities part again', !('abilities' in parts()));
    // Costumes (T-charmods-costumes)
    ok('no costume change: no costumes part', !('costumes' in parts()));
    ok('8 figures and 15 colours of the body', await until(() => document.querySelectorAll('#cb-cs-figs canvas').length === 8 &&
       document.querySelectorAll('#cb-cs-cols input').length === 15), $('cb-cs-info').textContent);
    const csPx = c => [...document.querySelectorAll('#cb-cs-figs canvas')[c].getContext('2d').getImageData(0, 0, 400, 400).data].join();
    const was0 = csPx(0), was3 = csPx(3);
    document.querySelectorAll('#cb-cs-figs figure')[3].onclick({target: null, clientX: 0, clientY: 0});
    const own5 = $('cb-cs-c5').value;
    setv('cb-cs-c5', '#12ff34');
    ok('a colour goes to the picked costume, at the game\'s 5 bits', JSON.stringify(parts().costumes) === '{"3":{"5":"10ff31"}}', JSON.stringify(parts().costumes));
    ok('only that costume\'s figure changes', csPx(0) === was0 && csPx(3) !== was3);
    const cc = await post('/api/charbuild/check', {parts: parts()});
    ok('the server takes the costumes', cc.parts && cc.parts.costumes['3']['5'] === '10ff31', JSON.stringify(cc).slice(0, 300));
    const keep = CharCostumes.strip();
    setv('cb-cs-c5', own5);
    ok('the body\'s own colour again: no costumes part', !('costumes' in parts()), JSON.stringify(parts().costumes));
    const blob = await new Promise(r => keep.toBlob(r, 'image/png'));
    ok('a saved palette picture reads back the same', await CharCostumes.open(blob) && JSON.stringify(parts().costumes) === '{"3":{"5":"10ff31"}}',
       JSON.stringify(parts().costumes));
    ok('a picture of another size is refused', !CharCostumes.fromPixels(15, 8, []) && $('cb-cs-info').textContent.includes('16 x 8'));
    const body0 = $('cb-body').value;
    $('cb-body').value = body0 === 'simon' ? 'soma' : 'simon'; await replan();
    ok('another body starts with its own colours', !('costumes' in parts()));
    $('cb-body').value = body0; await replan();
    ok('back on the first body: its colours again', JSON.stringify(parts().costumes) === '{"3":{"5":"10ff31"}}', JSON.stringify(parts().costumes));
    CharCostumes.set({3: {5: '00FF00', 16: '000000', 2: '"><b'}, 9: {1: '000000'}, x: 1});
    ok('a loaded parts file\'s costumes are cleaned', JSON.stringify(parts().costumes) === '{"3":{"5":"00ff00"}}', JSON.stringify(parts().costumes));
    CharCostumes.set(undefined); await CharCostumes.refresh();
    ok('cleared: no costumes part again', !('costumes' in parts()));
    // More colours and sprites (T-charmods-builder-looks)
    ok('no look: no looks part', !('looks' in parts()) && $('cb-lk-edit').classList.contains('hidden'));
    document.querySelectorAll('#cb-cs-figs figure')[2].onclick({target: null, clientX: 0, clientY: 0});
    $('cb-lk-add').onclick();
    ok('a look is a 9th figure, picked, its fields shown', document.querySelectorAll('#cb-cs-figs figure').length === 9 &&
       !$('cb-lk-edit').classList.contains('hidden') && $('cb-lk-base').value === '2', document.querySelectorAll('#cb-cs-figs figure').length);
    $('cb-lk-name').value = 'Dusk'; $('cb-lk-name').oninput({target: $('cb-lk-name')});
    let lk = parts().looks;
    ok('a look with nothing of its own keeps all 15 colours', lk.length === 1 && lk[0].name === 'Dusk' && lk[0].base === 2 &&
       Object.keys(lk[0].colors).length === 15 && /^[0-9a-f-]{36}$/.test(lk[0].uuid), JSON.stringify(lk));
    const lkUuid = lk[0].uuid, lkPx = csPx(8);
    setv('cb-cs-c4', '#ff0000');
    lk = parts().looks;
    ok('a colour goes to the look, not to a costume', JSON.stringify(lk[0].colors) === '{"4":"ff0000"}' && !('costumes' in parts()) &&
       csPx(8) !== lkPx && lk[0].uuid === lkUuid, JSON.stringify(lk));
    $('cb-lk-mosaic').value = '3'; $('cb-lk-mosaic').onchange({target: $('cb-lk-mosaic')});
    ok('a mosaic', parts().looks[0].mosaic === 3 && document.querySelectorAll('#cb-cs-figs figcaption')[8].textContent.includes('mosaic'));
    const one = await new Promise(r => { const c = document.createElement('canvas'); c.width = c.height = 2; c.getContext('2d').fillRect(0, 0, 2, 2); c.toBlob(r, 'image/png'); });
    const fileOf = n => new File([one], n, {type: 'image/png'});
    $('cb-lk-add').onclick();
    ok('a second look starts from the first one\'s colours', parts().looks.length === 2 && parts().looks[1].base === 2 &&
       parts().looks[1].colors['4'] === 'ff0000' && parts().looks[1].uuid !== lkUuid, JSON.stringify(parts().looks[1]));
    $('cb-lk-file').onchange({target: {files: [fileOf('0012.png'), fileOf('12_-2_3.png'), fileOf('stand.png')], value: ''}});
    ok('pictures by frame: one per frame, a bad name said', await until(() => parts().looks[1].frames &&
       JSON.stringify(Object.keys(parts().looks[1].frames)) === '["12_-2_3.png"]') && $('cb-cs-info').textContent.includes('stand.png'),
       JSON.stringify(Object.keys(parts().looks[1].frames || {})) + ' ' + $('cb-cs-info').textContent);
    const cl = await post('/api/charbuild/check', {parts: parts()});
    ok('the server takes the looks', cl.parts && cl.parts.looks.length === 2 && cl.parts.looks[0].mosaic === 3 &&
       cl.parts.looks[1].frames['12_-2_3.png'], JSON.stringify(cl).slice(0, 300));
    const saved = JSON.parse(JSON.stringify(parts()));
    CharCostumes.set(undefined); await CharCostumes.refresh();
    ok('cleared: no looks', !('looks' in parts()) && document.querySelectorAll('#cb-cs-figs figure').length === 8);
    CharCostumes.set(saved.costumes, saved.looks.concat([{name: 'x', base: 9, colors: {0: '000000', 3: 'zz'}, frames: [1], mosaic: 1}, 5]));
    await CharCostumes.refresh();
    lk = parts().looks;
    ok('a loaded parts file\'s looks come back, cleaned', lk.length === 3 && lk[0].uuid === lkUuid && lk[1].frames['12_-2_3.png'] &&
       lk[2].base === 0 && !lk[2].mosaic && !lk[2].frames && Object.keys(lk[2].colors).length === 15, JSON.stringify(lk).slice(0, 300));
    const lkBody = $('cb-body').value;
    $('cb-body').value = lkBody === 'simon' ? 'soma' : 'simon'; await replan();
    ok('another body starts without the looks', !('looks' in parts()) && document.querySelectorAll('#cb-cs-figs figure').length === 8);
    $('cb-body').value = lkBody; await replan();
    ok('back on the first body: its looks again', parts().looks && parts().looks.length === 3 && parts().looks[0].uuid === lkUuid);
    window.confirm = () => true;
    document.querySelectorAll('#cb-cs-figs figure')[10].onclick({target: null, clientX: 0, clientY: 0});
    $('cb-lk-del').onclick();
    ok('a look removed', parts().looks.length === 2 && document.querySelectorAll('#cb-cs-figs figure').length === 10);
    CharCostumes.set(undefined); await CharCostumes.refresh();
    // a body from the player's own DS ROM (T-charmods-ds-body); the file dialog is answered here
    const pickRom = async path => {
      const real = window.fetch;
      window.fetch = (u, o) => u === '/api/browse' ? Promise.resolve(new Response(JSON.stringify({path}))) : real(u, o);
      try { await $('cb-rom-pick').onclick(); } finally { window.fetch = real; }
    };
    ok('eight bodies from a DS ROM in the list', document.querySelectorAll('#cb-body optgroup option').length === 8);
    ok('a game body asks for no ROM', $('cb-rom').classList.contains('hidden') && !('rom' in parts().body));
    $('cb-body').value = 'rom:soma-dos'; await replan();
    ok('a ROM body: on the same character\'s body, asks for the ROM', parts().body.from === 'soma' && parts().body.rom === 'soma-dos' &&
       !$('cb-rom').classList.contains('hidden') && $('cb-rom-info').textContent.includes('Dawn of Sorrow') && CB.plan && CB.plan.anims.length === 104,
       JSON.stringify(parts().body));
    const crom = await post('/api/charbuild/check', {parts: Object.assign(parts(), {moves: []})});
    ok('the server accepts it', crom.parts && crom.parts.body.rom === 'soma-dos', JSON.stringify(crom).slice(0, 200));
    if (window.__roms.por) {
      await pickRom(window.__roms.por);
      ok('another game\'s ROM is refused', romPath() === null && $('cb-rom-info').textContent.includes('needs Dawn of Sorrow'), $('cb-rom-info').textContent);
    }
    if (window.__roms.dos) {
      const before = CB.bodyView, row1 = CharCostumes.strip().getContext('2d').getImageData(1, 0, 1, 1).data.join();
      await pickRom(window.__roms.dos);
      ok('the ROM chosen: the preview is drawn from it', romPath() === window.__roms.dos && CB.bodyView !== before && CB.pv.body &&
         CB.pv.body.v.img.src.startsWith('data:') && CB.pv.body.a.keys.length > 0, $('cb-rom-info').textContent);
      $('cb-pv-body').getContext('2d').clearRect(0, 0, 9999, 9999);
      ok('... and holds pixels', await until(() => px($('cb-pv-body')) > 50));
      ok('... costume 1 in the ROM\'s colours', await until(() => CharCostumes.strip().getContext('2d').getImageData(1, 0, 1, 1).data.join() !== row1), row1);
      ok('the ROM\'s path is not in the parts', !JSON.stringify(parts()).includes('Sorrow (USA)'));
    }
    $('cb-body').value = body0; await replan();
    ok('back on a game body: no ROM', $('cb-rom').classList.contains('hidden') && !('rom' in parts().body) && romPath() === null);
    // Voice (T-charmods-voice): single lines, recordings, the select voice, extra lines
    const part = $('cb-voice-part'), q = s => part.querySelector(s);
    const pickSrc = (at, f, v) => { const s = q('select[data-vo="' + at + '"][data-f="' + f + '"]'); s.value = v; s.dispatchEvent(new Event('change', {bubbles: true})); };
    ok('one whole voice: the part as before', JSON.stringify(parts().voice) === '{"from":"alucard"}', JSON.stringify(parts().voice));
    ok('the lines Jonathan\'s frame plays are listed', await until(() => $('cb-vo-line').options.length > 40) &&
       ![...$('cb-vo-line').options].some(o => /TITLE|TEMP_|SELECT/.test(o.value)), $('cb-vo-line').options.length);
    $('cb-vo-line').value = 'ATK2'; $('cb-vo-add').onclick();
    $('cb-vo-line').value = 'DAM1'; $('cb-vo-add').onclick();
    ok('a new single line starts at the same line', JSON.stringify(parts().voice.lines) ===
       '{"ATK2":{"from":"alucard","line":"ATK2"},"DAM1":{"from":"alucard","line":"DAM1"}}', JSON.stringify(parts().voice));
    ok('a changed line is not offered twice', ![...$('cb-vo-line').options].some(o => o.value === 'ATK2'));
    pickSrc('lines.0', 'who', 'soma'); pickSrc('lines.0', 'line', 'WAZA03'); pickSrc('lines.1', 'who', '');
    ok('a line from another character, a silent one', JSON.stringify(parts().voice.lines) === '{"ATK2":{"from":"soma","line":"WAZA03"},"DAM1":null}',
       JSON.stringify(parts().voice.lines));
    const tone = (secs, rate) => {   // (a stereo 16-bit WAV)
      const n = Math.round(secs * rate), d = new DataView(new ArrayBuffer(44 + n * 4)), t = (at, s) => [...s].forEach((c, i) => d.setUint8(at + i, c.charCodeAt(0)));
      t(0, 'RIFF'); d.setUint32(4, 36 + n * 4, true); t(8, 'WAVEfmt '); d.setUint32(16, 16, true); d.setUint16(20, 1, true); d.setUint16(22, 2, true);
      d.setUint32(24, rate, true); d.setUint32(28, rate * 4, true); d.setUint16(32, 4, true); d.setUint16(34, 16, true); t(36, 'data'); d.setUint32(40, n * 4, true);
      for (let i = 0; i < n; i++) for (const c of [0, 2]) d.setInt16(44 + i * 4 + c, 9000 * Math.sin(i * 2764.6 / rate), true);
      return d.buffer;
    };
    ok('a recording is taken', await CharVoice.addOwn(new File([tone(0.5, 22050)], '1 My Shout!.wav')) && parts().voice.own[0].name === 'my_shout',
       $('cb-voice-msg').textContent);
    ok('... as a mono 32 kHz WAV', Math.abs(atob(parts().voice.own[0].wav).length - 44 - 32000) < 200, atob(parts().voice.own[0].wav).length);
    ok('a 9 second one is refused', !await CharVoice.addOwn(new File([tone(9, 8000)], 'long.wav')) && $('cb-voice-msg').textContent.includes('longer than 8'));
    ok('a text file is refused', !await CharVoice.addOwn(new File(['hello'], 'x.wav')) && $('cb-voice-msg').textContent.includes('not a sound file'));
    pickSrc('lines.1', 'who', 'own:my_shout');
    q('button[data-vo-del="own.0"]').click();
    ok('a recording in use stays', parts().voice.own.length === 1 && $('cb-voice-msg').textContent.includes('used by a line'));
    pickSrc('select', 'who', 'alucard');
    $('cb-vo-name').value = 'ATK1'; $('cb-vo-xadd').onclick();
    ok('an extra line can\'t take a line\'s name', !parts().voice.extra && $('cb-voice-msg').textContent.includes('not SELECT'));
    $('cb-vo-name').value = 'roar'; $('cb-vo-xadd').onclick();
    const pv = parts().voice;
    ok('the parts carry every voice setting', pv.lines.DAM1.own === 'my_shout' && JSON.stringify(pv.select) === '{"from":"alucard","line":"SELECT"}' &&
       JSON.stringify(pv.extra) === '{"ROAR":{"own":"my_shout"}}', JSON.stringify(Object.assign({}, pv, {own: 0})));
    const cvo = await post('/api/charbuild/check', {parts: parts()});
    ok('the server takes the voice as it is', cvo.parts && cvo.parts.voice.from === 'alucard' && cvo.parts.voice.lines.ATK2.line === 'WAZA03' &&
       cvo.parts.voice.own[0].wav === pv.own[0].wav && cvo.parts.voice.extra.ROAR.own === 'my_shout', JSON.stringify(cvo).slice(0, 300));
    const yell = {custom: {id: 'yell', name: 'Yell', model: {nodes: [{name: 'yell', length: 0.4, tracks: {anim: [{at: 0, len: 0.4, motion: 'yell'}],
      events: [{at: 0.1, do: 'voice', cue: 'own:ROAR'}]}}], edges: [{from: '*', to: 'yell', on: {button: 'rb'}}]}}, anims: {yell: 0}};
    CharCustom.set([yell]);
    const M = CharCustom._M;
    M.sel = {key: 'events', item: M.list[0].model.nodes[0].tracks.events[0]}; CharCustom.refresh();
    ok('a move\'s event offers the extra line as its cue', !!document.querySelector('#cc-cues option[value="own:ROAR"]'));
    const note = () => document.querySelector('[data-cc-cuenote]').textContent;
    const cueIs = v => { const i = document.querySelector('[data-cc-span] input[data-f="cue"]'); i.value = v; i.dispatchEvent(new Event('input', {bubbles: true})); return note(); };
    ok('the game\'s sounds are offered as cues', await until(() => document.querySelector('#cc-cues') && (CharCustom.refresh(), document.querySelector('#cc-cues option[value="SE_PL_ATK_SWORD"]'))));
    ok('a cue that plays has no note', note() === '' && cueIs('SE_PL_ATK_SWORD') === '');
    ok('a cue the game lacks: it stays silent', cueIs('SE_SWING').includes('no sound SE_SWING') && M.sel.item.cue === 'SE_SWING', note());
    ok('an extra line that isn\'t there', cueIs('own:GONE').includes('no extra line GONE'), note());
    ok('no cue at all', cueIs('').includes('stays silent'), note());
    ok('and back: no note', cueIs('own:ROAR') === '');
    const cmv = await post('/api/charbuild/check', {parts: parts()});
    ok('the server takes a move that plays it', cmv.parts && cmv.parts.moves.length === 1, JSON.stringify(cmv).slice(0, 300));
    CharCustom.set([]);
    // who hears a line: the tick shows what counts, a choice other than the usual is written, the usual one isn't
    const farBox = at => q('input[data-vo="' + at + '"][data-f="far"]'), usual = at => farBox(at).closest('td').textContent.includes('usual');
    const choose = at => farBox(at).click();
    ok('no choice made: a fight\'s lines and an extra line fade', ['lines.0', 'lines.1', 'extra.0'].every(a => !farBox(a).checked && !farBox(a).disabled && usual(a)));
    choose('lines.0'); choose('lines.1'); choose('extra.0');
    ok('heard everywhere: a line, a recording, an extra line', JSON.stringify([parts().voice.lines, parts().voice.extra]) ===
       '[{"ATK2":{"from":"soma","line":"WAZA03","heard":"everywhere"},"DAM1":{"own":"my_shout","heard":"everywhere"}},{"ROAR":{"own":"my_shout","heard":"everywhere"}}]' &&
       farBox('lines.0').checked && !usual('lines.0'), JSON.stringify([parts().voice.lines, parts().voice.extra]));
    const chv = await post('/api/charbuild/check', {parts: parts()});
    ok('the server takes the choice', chv.parts && chv.parts.voice.lines.ATK2.heard === 'everywhere' && chv.parts.voice.extra.ROAR.heard === 'everywhere',
       JSON.stringify(chv).slice(0, 300));
    const hv = parts().voice;
    await CharVoice.set(JSON.parse(JSON.stringify(hv)));
    ok('the choice loads back', JSON.stringify(parts().voice) === JSON.stringify(hv) && farBox('extra.0').checked);
    pickSrc('lines.0', 'line', 'WAZA04'); pickSrc('lines.0', 'who', 'own:my_shout'); pickSrc('lines.0', 'who', 'soma'); pickSrc('lines.0', 'line', 'WAZA03');
    ok('another source keeps the choice', JSON.stringify(parts().voice) === JSON.stringify(hv), JSON.stringify(parts().voice.lines));
    choose('lines.0'); choose('lines.1'); choose('extra.0');
    ok('back to the usual: nothing written', JSON.stringify(parts().voice) === JSON.stringify(pv) && usual('lines.0'), JSON.stringify(parts().voice.lines));
    $('cb-vo-line').value = 'CHAT_01'; $('cb-vo-add').onclick();
    ok('a chat line: everybody hears it as usual', farBox('lines.2').checked && usual('lines.2') && !('heard' in parts().voice.lines.CHAT_01));
    choose('lines.2');
    ok('... unless it is turned off', parts().voice.lines.CHAT_01.heard === 'near' && !farBox('lines.2').checked);
    pickSrc('lines.2', 'who', '');
    ok('a silent line has no such choice', !farBox('lines.2') && parts().voice.lines.CHAT_01 === null);
    await CharVoice.set(JSON.parse(JSON.stringify(pv)));
    ok('a parts file\'s voice loads back the same', JSON.stringify(parts().voice) === JSON.stringify(pv));
    await CharVoice.set({from: '<b>', lines: {ATK1: {from: 'fuma', line: 'ATK1'}, '<i>': null, DAM1: {own: 'gone'}, DAM2: null}, own: [{name: 'A<b>', wav: ''}, 5],
                         select: {from: 'soma'}, extra: {SELECT: {from: 'soma', line: 'ATK1'}, YELL: {from: 'soma', line: 'ATK1'}}});
    ok('a loaded parts file\'s voice is cleaned', JSON.stringify(parts().voice) === '{"lines":{"DAM2":null},"extra":{"YELL":{"from":"soma","line":"ATK1"}}}',
       JSON.stringify(parts().voice));
    await CharVoice.set(null);
    ok('cleared: no voice part', parts().voice === null);
    await CharVoice.set({from: 'alucard', lines: {WAZA01: null, ATK1: null}});
    // the build button, caught
    const real = window.fetch;
    let sent = null;
    window.fetch = async (u, o) => {
      if (String(u).includes('/api/charbuild/make')) {
        sent = JSON.parse(o.body);
        return new Response(JSON.stringify({ok: true, id: 'charparts-suite-vlad', title: 'Suite Vlad (built from parts)', bytes: 5000,
          notes: ['a note'], parts: Object.assign({}, sent.parts, {uuids: ['a', 'b', 'c']})}), {status: 200});
      }
      return real(u, o);
    };
    await build();
    ok('Build sends the parts', sent && sent.parts.name === 'Suite Vlad' && sent.portrait === null && sent.hud_icon === null);
    // a portrait of your own: the head is marked by the player, and Build waits for it
    const drawn = document.createElement('canvas'), dg = drawn.getContext('2d');
    drawn.width = 400; drawn.height = 600;
    dg.fillStyle = '#203050'; dg.fillRect(0, 0, 400, 600); dg.fillStyle = '#ff0000'; dg.fillRect(240, 60, 120, 120);
    const pngFile = new File([await new Promise(r => drawn.toBlob(r, 'image/png'))], 'me.png', {type: 'image/png'});
    await $('cb-portrait').onchange({target: {files: [pngFile], value: ''}});
    const hc = $('cb-head-pic');
    ok('a chosen portrait is shown to mark its head', CB.portrait && !CB.hudIcon && !$('cb-head').classList.contains('hidden') && px(hc) === hc.width * hc.height,
       hc.width + 'x' + hc.height);
    sent = null;
    await build();
    ok('Build without a marked head says so and sends nothing', sent === null && $('cb-notes').textContent.includes('drag a square over the head'));
    const drag = (type, x, y) => { const r = hc.getBoundingClientRect(), s = hc.clientLeft;
      hc.dispatchEvent(new PointerEvent(type, {bubbles: true, pointerId: 1, clientX: r.left + s + x * hc.width, clientY: r.top + s + y * hc.height})); };
    drag('pointerdown', 0.6, 0.1); drag('pointermove', 0.602, 0.101);
    ok('a click marks nothing', CB.hudIcon === null);
    drag('pointermove', 0.9, 0.2); drag('pointerup', 0.9, 0.2);
    ok('a drag marks a square', CB.hudIcon && [0.6, 0.1, 0.9, 0.3].every((v, i) => Math.abs(CB.hudIcon[i] - v) < 0.01), JSON.stringify(CB.hudIcon));
    const fd = $('cb-head-face').getContext('2d').getImageData(40, 40, 1, 1).data;
    ok('... and the small picture shows it', fd[0] === 255 && fd[1] === 0 && fd[2] === 0, Array.from(fd));
    const far = headBox(hc.width - 20, 10, hc.width + 500, 400), back = headBox(50, 60, 10, 30);
    ok('a drag out of the picture stays in it; a drag up and left works', far && far[2] === 1 && far[3] < 0.2 && back && back[0] < back[2] && back[1] < back[3],
       JSON.stringify([far, back]));
    await build();
    ok('Build sends the portrait and its head', sent && sent.portrait === CB.portrait && JSON.stringify(sent.hud_icon) === JSON.stringify(CB.hudIcon));
    await $('cb-portrait').onchange({target: {files: [new File(['no'], 'no.png')], value: ''}});
    ok('a file that is no picture: the placeholder, and it is said', CB.portrait === null && $('cb-portrait-info').textContent.includes('can\'t be read'));
    await $('cb-portrait').onchange({target: {files: [pngFile], value: ''}});
    ok('a new portrait needs its own mark', CB.portrait && CB.hudIcon === null);
    $('cb-portrait-clear').onclick();
    ok('the placeholder needs none', CB.portrait === null && $('cb-head').classList.contains('hidden'));
    await build();
    window.fetch = real;
    ok('Build after that sends no portrait', sent.portrait === null && sent.hud_icon === null);
    ok('Build shows the result and notes', $('cb-notes').textContent.includes('Added to the Mod Loader') && $('cb-notes').textContent.includes('a note'));
    ok('a rebuild keeps the uuids', JSON.stringify(parts().uuids) === '["a","b","c"]');
    // the portrait travels in the parts file, and never stays from the character before
    await $('cb-portrait').onchange({target: {files: [pngFile], value: ''}});
    CB.hudIcon = [0.6, 0.1, 0.9, 0.3];
    const pfMine = CB.portrait, pfMakeUrl = URL.createObjectURL, pfClick = HTMLAnchorElement.prototype.click;
    let pfBlob = null;
    URL.createObjectURL = b => { pfBlob = b; return pfMakeUrl.call(URL, b); };
    HTMLAnchorElement.prototype.click = () => {};
    save();
    URL.createObjectURL = pfMakeUrl;
    HTMLAnchorElement.prototype.click = pfClick;
    const pfSaved = JSON.parse(await pfBlob.text()), pfOpenParts = o => load(new File([JSON.stringify(o)], 'x.json'));
    ok('Save keeps the portrait and its head', pfSaved.portrait === pfMine && JSON.stringify(pfSaved.hud_icon) === '[0.6,0.1,0.9,0.3]');
    await pfOpenParts({schema: pfSaved.schema, name: 'Other', frame: 'soma'});
    ok('another parts file: not the portrait of the one before', CB.portrait === null && CB.hudIcon === null);
    await pfOpenParts(pfSaved);
    ok('opened again: its portrait and head', CB.portrait === pfMine && JSON.stringify(CB.hudIcon) === '[0.6,0.1,0.9,0.3]' && parts().body.pick['187'] === pfSaved.body.pick['187'],
       JSON.stringify(pfSaved.body.pick));
    $('cb-portrait-clear').onclick();
    // the game can't be read: the file's picks are still there to save, and come back with the list
    window.fetch = (u, o) => String(u).includes('/api/charbuild/plan') ? Promise.resolve(new Response('{"error": "no game"}', {status: 400})) : real(u, o);
    await pfOpenParts(pfSaved);
    ok('without the game Save keeps the picked animations', JSON.stringify(parts().body.pick) === JSON.stringify(pfSaved.body.pick), JSON.stringify(parts().body));
    // two bodies picked one after the other, the first answer last
    window.fetch = async (u, o) => { const r = await real(u, o); if (String(u).includes('/plan') && JSON.parse(o.body).donor === 'maria') await wait(1500); return r; };
    $('cb-body').value = 'maria'; const pfSlow = replan();
    $('cb-body').value = 'alucard'; await replan(pfSaved.body.pick); await pfSlow;
    window.fetch = real;
    ok('a late answer for the body before changes nothing', CB.plan && CB.plan.remaps.length === 79 && JSON.stringify(parts().body.pick) === JSON.stringify(pfSaved.body.pick),
       CB.plan && CB.plan.remaps.length);
    // the loader has it under another name: pfAsked, then renamed or made new
    const pfAsked = [];
    window.fetch = async (u, o) => {
      if (!String(u).includes('/api/charbuild/make')) return real(u, o);
      const q = JSON.parse(o.body); pfAsked.push(q);
      return new Response(JSON.stringify(q.renamed || !q.parts.uuids ? {ok: true, id: 'x', title: 'X', bytes: 1, notes: [], parts: Object.assign({}, q.parts, {uuids: ['n', 'n', 'n']})} :
        {renamed: 'Old Vlad'}), {status: 200});
    };
    CB.uuids = ['a', 'b', 'c'];
    await build();
    ok('another name: asks if it is the same character', $('cb-notes').textContent.includes('Old Vlad') && !!$('cb-rename') && !!$('cb-another'));
    $('cb-rename').onclick();
    await until(() => pfAsked.length === 2 && CB.uuids[0] === 'n');
    ok('... Rename keeps its uuids', pfAsked[1].renamed === true && pfAsked[1].parts.uuids[0] === 'a');
    CB.uuids = ['a', 'b', 'c'];
    await build();
    $('cb-another').onclick();
    await until(() => pfAsked.length === 4);
    ok('... a new character gets its own', pfAsked[3].renamed === false && !pfAsked[3].parts.uuids);
    await until(() => CB.uuids && CB.uuids[0] === 'n');
    window.fetch = real;
    CB.uuids = ['a', 'b', 'c'];
    // a frame without voice or weapon
    $('cb-frame').value = 'axearmor';
    $('cb-frame').onchange();
    ok('Axe Armor\'s frame: no weapon part', $('cb-weapon-part').classList.contains('hidden'));
    ok('... no voice until one is picked, for its script', $('cb-voice').value === '' && $('cb-voice-info').textContent.includes('script speaks'));
    ok('... its ten lines; a line it never plays is left out', await until(() => CharVoice.value() && !('WAZA01' in CharVoice.value().lines)) &&
       JSON.stringify(parts().voice) === '{"lines":{"ATK1":null}}' && $('cb-vo-line').options.length === 9, JSON.stringify(parts().voice) + $('cb-vo-line').options.length);
    setVoice('maria');
    const cax = await post('/api/charbuild/check', {parts: Object.assign(parts(), {moves: [], uuids: undefined})});
    ok('the server takes a voice for it', cax.parts && cax.parts.voice.from === 'maria', JSON.stringify(cax).slice(0, 300));
    ok('a new frame: a new plan', await until(() => CB.plan && CB.plan.frame_motions === 48), CB.plan && CB.plan.frame_motions);
    // another frame: its own offers; a pick it doesn't offer is dropped
    ok('Axe Armor is offered the guardians', !!mech('soma:guardian') && !offBox('mp_skill'));
    tick(mech('soma:guardian'), true);
    $('cb-frame').value = 'alucard';
    $('cb-frame').onchange();
    ok('... Alucard is not: the pick is dropped', !mech('soma:guardian') && !('mechanics' in parts()) && !mech('alucard:mist'));
    await until(() => CB.plan && CB.plan.frame_motions !== 48);
    // a shared parts file's values never reach the page as markup
    fillFrame({stats: {hp: '"><img id="cb-evil" src=x>'}, move: {walk_speed: '"><b id="cb-evil2">'}});
    ok('a parts file\'s text values are not markup', !document.getElementById('cb-evil') && !document.getElementById('cb-evil2') &&
       $('cb-st-hp').value === String(frame().stats.hp));
    // built before under another name: "Make a new character" makes a second one, with its own identity and own look identities
    const fetch0 = window.fetch, made2 = [], ids = ['a', 'b', 'c'].map(x => x.repeat(8) + '-1111-4111-8111-111111111111');
    let fail = false;
    const another = async n => { $('cb-another').onclick(); await until(() => made2.length === n && !$('cb-build').disabled); await wait(100); };
    window.fetch = async (u, o) => {
      if (!/charbuild\/make/.test(String(u))) return fetch0(u, o);
      const p = JSON.parse(o.body).parts; made2.push(p);
      const old = p.uuids && p.uuids[0] === ids[0];
      const j = old ? {renamed: 'Y'} : fail ? {error: 'no room'} :
        {title: 'X', id: 'x', bytes: 2048, notes: [], parts: Object.assign({}, p, {uuids: crypto.randomUUID ? [1, 2, 3].map(() => crypto.randomUUID()) : ids})};
      return new Response(JSON.stringify(j), {status: j.error ? 400 : 200, headers: {'Content-Type': 'application/json'}});
    };
    try {
      $('cb-lk-add').click(); await wait(300);
      const here = $('cb-body').value, there = [...$('cb-body').options].map(x => x.value).find(x => x !== here && !x.startsWith('rom:'));
      const goBody = async v => { $('cb-body').value = v; $('cb-body').dispatchEvent(new Event('change')); await until(() => CharCostumes.value().looks === undefined || v === here); await wait(500); };
      await goBody(there); $('cb-lk-add').click(); await wait(300);
      const other = parts().looks[0].uuid;
      await goBody(here); await until(() => parts().looks);
      const look = () => (parts().looks || [])[0].uuid, first = look();
      CB.uuids = ids; await build();
      ok('a second name: asked, nothing built, identity kept', made2.length === 1 && CB.uuids === ids && look() === first && /Is it the same one/.test($('cb-notes').textContent));
      fail = true; await another(2);
      ok('a new character, but the build fails: the first identity is back', CB.uuids === ids && look() === first && /no room/.test($('cb-notes').textContent), $('cb-notes').textContent);
      fail = false; await build(); await another(4);
      const p = made2[made2.length - 1];
      ok('a new character: built with a new identity, its looks too', !p.uuids && p.looks[0].uuid !== first && look() === p.looks[0].uuid && CB.uuids !== ids && /Added to the Mod Loader/.test($('cb-notes').textContent), $('cb-notes').textContent);
      const now = look();
      await goBody(there); await until(() => parts().looks);
      ok('... and the looks kept for another body', parts().looks && parts().looks.length === 1 && parts().looks[0].uuid !== other && parts().looks[0].uuid !== now, JSON.stringify([other, parts().looks]).slice(0, 200));
      await goBody(here);
    } finally { window.fetch = fetch0; }
    ok('no page errors', !(window.__errs || []).length, JSON.stringify(window.__errs || []));
  } catch (e) {
    ok('the suite ran', false, e && e.stack || e);
  }
  return out;
})();
