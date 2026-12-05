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
    ok('the voice list has the ten voiced characters and none', $('cb-voice').options.length === 11, $('cb-voice').options.length);
    $('cb-voice').value = 'alucard';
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
    try { await post('/api/charbuild/check', {parts: Object.assign({}, p, {frame: 'fuma'})}); } catch (e) { bad = e.message; }
    ok('a voice on a mute frame is refused', bad && bad.includes('plays no voices'), bad);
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
    window.fetch = real;
    ok('Build sends the parts', sent && sent.parts.name === 'Suite Vlad' && sent.portrait === null);
    ok('Build shows the result and notes', $('cb-notes').textContent.includes('Added to the Mod Loader') && $('cb-notes').textContent.includes('a note'));
    ok('a rebuild keeps the uuids', JSON.stringify(parts().uuids) === '["a","b","c"]');
    // a frame without voice or weapon
    $('cb-frame').value = 'axearmor';
    $('cb-frame').onchange();
    ok('Axe Armor\'s frame: no voice, no weapon part', $('cb-voice').disabled && $('cb-weapon-part').classList.contains('hidden'));
    ok('a new frame: a new plan', await until(() => CB.plan && CB.plan.frame_motions === 48), CB.plan && CB.plan.frame_motions);
    // a shared parts file's values never reach the page as markup
    fillFrame({stats: {hp: '"><img id="cb-evil" src=x>'}, move: {walk_speed: '"><b id="cb-evil2">'}});
    ok('a parts file\'s text values are not markup', !document.getElementById('cb-evil') && !document.getElementById('cb-evil2') &&
       $('cb-st-hp').value === String(frame().stats.hp));
    ok('no page errors', !(window.__errs || []).length, JSON.stringify(window.__errs || []));
  } catch (e) {
    ok('the suite ran', false, e && e.stack || e);
  }
  return out;
})();
