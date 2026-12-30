// A level's own things to pick up, throw and break (tools/hodlib/things.py). In a hidden frame of the Enemy Maker: a new object
// (our barrel and its explosion), its page (enemies_thing.js: the ticks and numbers, their limits, pictures in place of ours,
// breaking pictures none and again, sounds), what an enemy has and a thing hasn't, save. In the level editor: "Players can pick
// up things" (undo / redo, save), the object from the library in the level, the level format, the level check's words.
// Run on a freshly loaded editor page (its level suite_ch1 is made by tests/testlevel.js):
//   await (await fetch('/static/tests/things.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
// It deletes the enemies it makes; its pictures stay in projects/assets as zz_things_* (reused each run).
(async () => {
  const LEVEL = await (await fetch('/static/tests/testlevel.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t));
  const NAME = 'zz_things', out = [], created = [], made = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail)]);
  const post = (p, b) => api(p, { method: 'POST', body: JSON.stringify(b) });
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const open = async (name) => {
    S.dirty = false; S.edits = 0;
    const sel = $('sel-project'); sel.value = name; await openNamed(name);
    for (let k = 0; k < 100 && !(S.project && S.project.name === name && S.savedAs === name); k++) await sleep(100);
    await sleep(300);
  };
  for (let k = 0; k < 200 && !S.ready; k++) await sleep(100);
  const realConfirm = window.confirm, target = S.index.target;
  window.confirm = () => true;
  let frame = null, saved = null;
  try {
    frame = document.createElement('iframe');
    frame.style.cssText = 'position:fixed;left:-3000px;top:0;width:1500px;height:1000px';
    frame.src = '/enemies';
    document.body.appendChild(frame);
    let w = null;
    for (let k = 0; k < 200 && !w; k++) { try { if (frame.contentWindow.eval('typeof thRender === "function" && !!S.lib')) w = frame.contentWindow; } catch (e) { /* loading */ } if (!w) await sleep(100); }
    const d = w.document, $e = (id) => d.getElementById(id), P = w.eval('S'), fire = (el, type) => el.dispatchEvent(new w.Event(type, { bubbles: true }));
    const vis = (el) => !el.closest('.hidden'), until = async (fn) => { for (let k = 0; k < 150; k++) { try { if (fn()) return true; } catch (e) { /* not yet */ } await sleep(100); } return false; };
    const tick = (id, v) => { $e(id).checked = v; fire($e(id), 'change'); }, type = (id, v) => { $e(id).value = v; fire($e(id), 'input'); };
    const obj = () => P.cur.own.object;
    w.confirm = () => true;
    $e('em-kind').value = 'thing'; fire($e('em-kind'), 'change');
    ok('the button says it', $e('em-new').textContent === 'New object' && !vis($e('em-base-l')));
    $e('em-new').click();
    ok('a new object', await until(() => P.cur && P.cur.own && P.cur.own.object && !P.dirty), $e('em-status') ? $e('em-status').textContent : '');
    made.push(P.cur.id);
    ok('it is our barrel', P.cur.name === 'Exploding barrel' && P.cur.hp === 1 && P.cur.points === 0 && P.cur.bestiary === false && obj().blast.size === 60 && obj().break === 1 && P.cur.own.images.length === 9, obj());
    await until(() => vis($e('own-thing')));
    const tabs = [...$e('own-tabs').querySelectorAll('button')].filter(vis).map((b) => b.dataset.tab);
    ok('its page comes first, without behaviour and shots', tabs.join() === 'thing,art,frames,anims' && vis($e('own-thing')) && !vis($e('own-art')), tabs);
    ok('nothing an enemy alone has', [...d.querySelectorAll('[data-enemy-only]')].every((x) => !vis(x)) && !vis($e('f-boss-sec')));
    ok('its pictures', !!$e('th-pic').querySelector('img') && $e('th-break').querySelectorAll('img').length === 8 && $e('th-lift').checked && $e('th-breaks').checked && $e('th-blast').checked && $e('th-gravity').checked);
    tick('th-lift', false);
    ok('not to be picked up: no throw either', obj().lift === false && !vis($e('th-throw')));
    tick('th-lift', true); type('th-hit', '35'); type('th-size', '90'); type('th-players', '0');
    ok('numbers', obj().hit === 35 && obj().blast.size === 90 && obj().blast.players === 0, obj());
    type('th-size', '9000');
    ok('... within their limits', obj().blast.size === 90 && $e('th-size').classList.contains('err'));
    tick('th-blast', false);
    ok('no explosion', obj().blast === null && !vis($e('th-blast-box')));
    tick('th-blast', true); tick('th-deadly', true);
    ok('... and again, its numbers kept', obj().blast.size === 90 && obj().blast.deadly === true, obj());
    $e('th-break-clear').click();
    ok('no breaking pictures: frames and pictures gone too', obj().break === null && P.cur.own.anims.length === 1 && P.cur.own.frames.length === 1 && P.cur.own.images.length === 1, P.cur.own.images);
    const file = (name, W, H, x, y, ww, hh, color) => new Promise((res) => { const c = document.createElement('canvas'); c.width = W; c.height = H; const g = c.getContext('2d'); g.fillStyle = color; g.fillRect(x, y, ww, hh);
      c.toBlob((b) => res(new w.File([b], name, { type: 'image/png' })), 'image/png'); });
    await w.eval('thPictures')([await file('zz_things_table.png', 40, 30, 4, 10, 32, 18, '#a06030')], false);
    const own = () => P.cur.own, f0 = () => own().frames[own().anims[0].keys[0][0]];
    ok('a picture of one\'s own takes its place', own().images.length === 1 && /zz_things_table/.test(own().images[0]) && JSON.stringify(f0().boxes) === '[[4,10,36,28]]' && JSON.stringify(f0().pivot) === '[20,28]', own().frames);
    await w.eval('thPictures')([await file('zz_things_b10.png', 60, 60, 0, 0, 60, 60, '#805030'), await file('zz_things_b2.png', 60, 60, 9, 9, 40, 40, '#805030')], true);
    ok('breaking pictures, by the numbers in their names', obj().break === 1 && own().anims[1].keys.length === 2 && own().anims[1].loop === false && /b2/.test(own().images[own().frames[own().anims[1].keys[0][0]].src]), own().images);
    ok('... over its middle', JSON.stringify(own().frames[own().anims[1].keys[0][0]].pivot) === '[30,39]', own().frames);
    const sel = $e('th-snd-death').querySelector('select'), num = $e('th-snd-death').querySelector('input');
    sel.value = 'game'; num.value = '40'; fire(sel, 'change');
    ok('a sound of the game', own().sound_on && own().sound_on.death === 40, own().sound_on);
    const before = JSON.stringify(obj());
    saved = (await post('/api/enemylib/save', { enemy: P.cur })).enemy;
    ok('saved as it was', JSON.stringify(saved.own.object) === before && saved.own.touch === false && saved.own.move.think === 'idle', saved.own.object);
    P.dirty = false;
    const plain = (await post('/api/enemylib/new', { base: 'own', kind: 'own' })).enemy;
    ok('an enemy made from scratch is as before', !plain.own.object && plain.bestiary === true);
    const e2 = (await post('/api/enemylib/save', { enemy: plain })).enemy; made.push(e2.id);
    await w.eval('loadLib')(); await w.eval('select')(e2.id); await until(() => vis($e('own-art')));
    ok('... with its own tabs', [...$e('own-tabs').querySelectorAll('button')].filter(vis).map((b) => b.dataset.tab).join() === 'art,frames,anims,behaviour,shots,more' && [...d.querySelectorAll('[data-enemy-only]')].every(vis) && !vis($e('own-thing')));

    // ---- the level editor
    document.querySelectorAll('dialog[open]').forEach((x) => x.close());
    await open(LEVEL);
    const json = JSON.parse(JSON.stringify(serializeProject()));
    json.name = NAME; for (const k of ['id', 'uuid', 'former_names', 'pick_up_things', 'skeletons_go_on']) delete json[k];
    await openProject(json, null); await sleep(100);
    const box = $('l-things'), format = levelFormatOf(S.project), words = () => checkLevel().map((m) => m.msg).filter((m) => /pick/.test(m));
    ok('a level has it off, with no key', !box.checked && !('pick_up_things' in S.project) && format < 22, format);
    box.checked = true; box.dispatchEvent(new Event('change', { bubbles: true }));
    ok('ticked', S.project.pick_up_things === true && levelFormatOf(S.project) === 22 && serializeProject().pick_up_things === true);
    $('btn-undo').click(); ok('undo', !S.project.pick_up_things && !box.checked);
    $('btn-redo').click(); ok('redo', S.project.pick_up_things === true && box.checked);
    S.index.target = Object.assign({}, target, { things: false });
    ok('level check: a game that can\'t', words().length === 1 && /newer OpenHoD/.test(words()[0]), words());
    S.index.target = Object.assign({}, target, { things: true });
    ok('... nothing on one that can', words().length === 0, words());
    ok('the server says whether the game can', typeof target.things === 'boolean', target);
    created.push(`projects/${NAME}.json`, `projects/${NAME}.json.bak`);
    await save();
    const disk = await (await fetch('/api/project?name=' + NAME, { cache: 'no-store' })).json();
    ok('saved', disk.pick_up_things === true && disk.format === 22, disk.format);
    box.checked = false; box.dispatchEvent(new Event('change', { bubbles: true }));
    ok('unticked: the key is gone', !('pick_up_things' in S.project) && levelFormatOf(S.project) === format);
    S.project.custom_enemies = [{ id: 'c1', name: 'Barrel', base: 'own', own: { name: 'DLL_ABCDE', thing: true } }];
    ok('a level with an object: its format, and a word that nobody can pick it up', levelFormatOf(S.project) === 22 && words().length === 1 && /nobody can/.test(words()[0]), words());
    ok('... it stays an object when saved', serializeProject().custom_enemies[0].own.thing === true, serializeProject().custom_enemies);
  } catch (err) {
    ok('no exception', false, err.stack || String(err));
  } finally {
    S.index.target = target;
    for (const id of made) { try { await post('/api/enemylib/delete', { id }); } catch (e) { ok('deleted ' + id, false, e.message); } }
    if (frame) frame.remove();
    window.confirm = realConfirm;
    S.dirty = false; S.edits = 0;
    await open(LEVEL);
  }
  out.push(['created files (delete after the test)', true, created.join(', ')]);
  return out;
})();
