// M5 for enemies made from scratch (enemies_own.js, enemies_ai.js; server: enemylib.save / ownedit.validate, the AI
// check): the attack box and touch toggles of the Frames tab (box 1's role), the Shots tab (add, name, animation,
// start, life, walls, hits, remove, its checks), saving (a guest address for the shot module, kept), and the AI check
// taking `shoot` of its own shot only. In a hidden frame of the Enemy Maker; the enemy it makes is deleted at the end;
// its test pictures go to projects/assets as zz_ownshots_* (the same bytes each run). Run on an editor page:
//   await (await fetch('/static/tests/ownshots.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
(async () => {
  const out = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail)]);
  const post = (p, b) => api(p, { method: 'POST', body: JSON.stringify(b) });
  const made = [];
  let frame = null;
  const canvas = (w, h, draw) => { const c = document.createElement('canvas'); c.width = w; c.height = h; draw(c.getContext('2d'), c); return c; };
  const pic = (color) => canvas(24, 32, (c) => { c.fillStyle = color; c.fillRect(4, 2, 16, 28); });
  const asFile = (c, name) => new Promise((res) => c.toBlob((b) => res(new File([b], name, { type: 'image/png' })), 'image/png'));
  try {
    frame = document.createElement('iframe');
    frame.style.cssText = 'position:fixed;left:-3000px;top:0;width:1500px;height:1000px';
    frame.src = '/enemies';
    document.body.appendChild(frame);
    const w = await new Promise((res, rej) => {
      const t0 = Date.now();
      const tick = () => { try { if (frame.contentWindow.osRender && frame.contentWindow.eval('S.lib && true')) return res(frame.contentWindow); } catch (e) { /* loading */ }
        if (Date.now() - t0 > 20000) rej(new Error('the Enemy Maker page did not load')); else setTimeout(tick, 100); };
      tick();
    });
    const d = w.document, $ = (id) => d.getElementById(id), PS = w.eval('S'), O = w.eval('OWN');
    const until = async (fn, ms = 15000) => { const t0 = Date.now(); while (Date.now() - t0 < ms) { try { if (fn()) return true; } catch (e) { /* not yet */ } await new Promise((r) => setTimeout(r, 100)); } return false; };
    w.confirm = () => true;
    const fire = (el, ev) => el.dispatchEvent(new w.Event(ev, { bubbles: true }));
    $('em-kind').value = 'own'; fire($('em-kind'), 'change');
    $('em-new').click();
    ok('a new enemy from scratch', await until(() => PS.cur && PS.cur.kind === 'own'), PS.cur && PS.cur.kind);
    made.push(PS.cur.id);
    await w.ownAddFiles([await asFile(pic('#c03030'), 'zz_ownshots_f0.png'), await asFile(pic('#30a030'), 'zz_ownshots_f1.png')]);
    ok('two frames, packed', await until(() => PS.cur.own.frames.length === 2 && O.pack && O.pack.frames.length === 2));
    // Frames tab: box 1 is "kept for later" until the attack box is on
    w.ownTabShow('frames'); w.ofRender();
    w.edit((x) => { x.own.frames[0].pivot = [12, 30]; x.own.frames[0].boxes = [[4, 2, 20, 30], [20, 8, 24, 14]]; });
    w.ofRender();
    const roles = () => [...$('of-items').querySelectorAll('button[data-sel]:not([data-sel="pivot"])')].map((b) => b.textContent);
    ok('box 1 is kept for later by default', roles().join('|') === 'Box 0 (body)|Box 1 (kept for later)', roles());
    ok('the attack box is off, touch on', !$('of-attack').checked && $('of-touch').checked);
    $('of-attack').checked = true; fire($('of-attack'), 'change');
    ok('attack box on: box 1 is the attack box', PS.cur.own.attack_box === true && roles()[1] === 'Box 1 (attack)', roles());
    const reach = () => w.ownFrameMsgs(PS.cur).filter((m) => /overlaps the body box by less than 8 px/.test(m.text));
    ok('an attack box only touching the body is warned about', reach().length === 1 && reach()[0].frame === 0, reach());
    w.edit((x) => { x.own.frames[0].boxes[1] = [10, 8, 24, 14]; });
    ok('an attack box reaching into the body is not', reach().length === 0, reach());
    $('of-touch').checked = false; fire($('of-touch'), 'change');
    ok('touch off is written as touch: false', PS.cur.own.touch === false);
    $('of-touch').checked = true; fire($('of-touch'), 'change');
    ok('touch on again: the key is gone', !('touch' in PS.cur.own));
    // Shots tab
    w.edit((x) => { x.own.anims = [{ name: 'idle', keys: [[0, 10], [1, 10]], loop: true }, { name: 'spin', keys: [[1, 6]], loop: true }]; });
    w.ownTabShow('shots');
    ok('the Shots tab shows, empty', !$('own-shots').classList.contains('hidden') && !$('os-list').querySelector('tr'));
    $('os-add').click(); $('os-add').click();
    ok('two projectiles added', PS.cur.own.shots && PS.cur.own.shots.length === 2 && PS.cur.own.shots[1].name === 'shot 2', PS.cur.own.shots);
    const inp = (i, k) => $('os-list').querySelector(`[data-i="${i}"][data-k="${k}"]`);
    const knows = PS.lib.shot_fall, cols = () => $('os-list').querySelector('tr').children.length === $('os-list').querySelectorAll('tr')[1].children.length;
    PS.lib.shot_fall = false; w.eval('osRender()');
    ok('a game that knows no falling shots: no Falls and no Strength', !inp(0, 'gravity') && !inp(0, 'power') && cols());
    w.edit((x) => { x.own.shots[0].power = 0.5; }); w.eval('osRender()');
    ok('but an enemy that has one shows them, so it can be taken out', !!inp(0, 'power') && inp(0, 'power').value === '0.5' && cols());
    w.edit((x) => { delete x.own.shots[0].power; });
    PS.lib.shot_fall = true; w.eval('osRender()');
    ok('a game that knows them: both are there', !!inp(0, 'gravity') && !!inp(1, 'power') && cols());
    PS.lib.shot_fall = knows; w.eval('osRender()');
    inp(0, 'name').value = '  Fire Ball '; fire(inp(0, 'name'), 'change');
    inp(0, 'anim').value = '1'; fire(inp(0, 'anim'), 'change');
    inp(0, 'at0').value = '14'; fire(inp(0, 'at0'), 'change');
    inp(0, 'life').value = '99'; fire(inp(0, 'life'), 'change');
    inp(0, 'walls').value = 'pass'; fire(inp(0, 'walls'), 'change');
    const s0 = PS.cur.own.shots[0];
    ok('its fields: the name lower case and trimmed, animation 1, start 14, life capped at 30, walls pass',
      s0.name === 'fire ball' && s0.anim === 1 && s0.at[0] === 14 && s0.life === 30 && s0.walls === 'pass' && s0.hit === 'end', s0);
    inp(1, 'name').value = 'fire ball'; fire(inp(1, 'name'), 'change');
    ok('two of one name: said', [...$('os-msgs').querySelectorAll('li')].some((li) => /two projectiles/.test(li.textContent)));
    // deleting an animation: a shot follows its animation; one drawn with the deleted one falls back to 0
    w.edit((x) => { x.own.anims.splice(0, 0, { name: 'extra', keys: [[0, 5]], loop: true }); x.own.shots[0].anim = 2; x.own.shots[1].anim = 0; });
    w.ownTabShow('anims'); w.eval('OWN').anim = 0; w.oaRender();
    $('oa-del').click();
    ok('deleting animation 0: shot 0 (on 2) moves to 1, shot 1 (on the deleted one) to 0',
      PS.cur.own.shots[0].anim === 1 && PS.cur.own.shots[1].anim === 0 && PS.cur.own.anims.length === 2, PS.cur.own.shots.map((s) => s.anim));
    w.edit((x) => { x.own.shots[1].anim = 7; });
    w.ownTabShow('shots');
    ok('an animation that does not exist: said', [...$('os-msgs').querySelectorAll('li')].some((li) => /doesn't exist/.test(li.textContent)));
    w.edit((x) => { x.own.shots[1].anim = 0; });
    $('os-list').querySelector('button[data-del="1"]').click();
    ok('removed', PS.cur.own.shots.length === 1);
    ok('only an AI fires them: said', [...$('os-msgs').querySelectorAll('li')].some((li) => /only an AI fires them/.test(li.textContent)));
    // save: a guest address for the shot module, kept on a second save
    w.edit((x) => { x.own.move = { think: 'ai', gravity: true, box: 'auto', half: 6 };
      x.ai = { mode: 'replace', level: 'script', script: 'state a:\n    shoot "fire ball" speed 2 angle 10\n    wait 1\n' }; });
    $('em-save').click();
    ok('saved', await until(() => !PS.dirty), $('status').textContent);
    let lib = (await api('/api/enemylib')).enemies.find((e) => e.id === made[0]);
    const sb = lib && lib.own.shot_base, sid = lib && lib.own.shot_id;
    ok('its shots got an id from its uuid (OpenHoD), or their module a guest address of its own', lib && (lib.own.image_base === undefined
      ? sb === undefined && sid >= 0x10000 && sid < 0x80000000
      : sid >= 0x10000 || (/^0x(8[67][0-9A-F]|89F|8A[0-9A-F]|8B[0-9A-E])00000$/.test(sb) && sb !== lib.own.image_base)), lib && lib.own);
    ok('saved with its attack box and shot', lib.own.attack_box === true && lib.own.shots[0].name === 'fire ball');
    const r2 = await post('/api/enemylib/save', { enemy: lib });
    lib = (await api('/api/enemylib')).enemies.find((e) => e.id === made[0]);
    ok('kept on the next save', lib.own.shot_base === sb && lib.own.shot_id === sid, r2);
    // the AI check: its own shot fires; a DLC one is refused
    const chk = (script) => post('/api/enemylib/ai', { ai: { mode: 'replace', level: 'script', script }, base: 'own', own: { name: lib.name, own: lib.own } });
    const a = await chk('state a:\n    shoot "fire ball" speed 2 angle 10\n    wait 1\n');
    ok('shoot "fire ball" compiles', !a.error_text && a.bytes > 0, a.error_text);
    const b = await chk('state a:\n    shoot "axe" speed 2\n    wait 1\n');
    ok('shoot "axe" (a DLC shot) is refused', b.error_text && /no projectile 'axe' of its own/.test(b.error_text), b.error_text);
    const c = await post('/api/enemylib/ai', { ai: { mode: 'replace', level: 'script', script: 'state a:\n    shoot "axe" speed 2\n    wait 1\n' }, base: 'own', own: { name: lib.name, own: Object.assign({}, lib.own, { shots: [] }) } });
    ok('without shots: no projectiles yet', c.error_text && /no projectiles yet/.test(c.error_text), c.error_text);
  } catch (e) {
    ok('no exception', false, e.stack || String(e));
  } finally {
    if (frame) frame.remove();
    for (const id of made) await post('/api/enemylib/delete', { id }).catch(() => {});
  }
  ok('cleaned up', !(await api('/api/enemylib')).enemies.some((e) => made.includes(e.id)));
  return out;
})();
