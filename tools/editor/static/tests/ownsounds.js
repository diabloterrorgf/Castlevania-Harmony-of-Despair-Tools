// Own sounds for enemies made from scratch (enemies.js Sounds list, enemies_own.js "Sounds on actions" and the Shots
// tab's Sound column; server: enemylib.save / ownedit.validate, the AI check with its sounds): the Sounds list shows for
// them, picks (one of its sounds or a game sound number) for a hit, its death and each shot, a rename followed by the
// picks, warnings for a pick naming a missing sound, saving, and the AI check taking `sound "NAME"` / `sound N`.
// In a hidden frame of the Enemy Maker; the enemy it makes is deleted at the end; its test pictures go to
// projects/assets as zz_ownsounds_* and its two imported sounds as snd_<id>_N.wav (listed in the last step's detail).
// Run on an editor page:
//   await (await fetch('/static/tests/ownsounds.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
(async () => {
  const out = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail)]);
  const post = (p, b) => api(p, { method: 'POST', body: JSON.stringify(b) });
  const made = [], files = [];
  let frame = null;
  const canvas = (w, h, draw) => { const c = document.createElement('canvas'); c.width = w; c.height = h; draw(c.getContext('2d'), c); return c; };
  const pic = (color) => canvas(24, 32, (c) => { c.fillStyle = color; c.fillRect(4, 2, 16, 28); });
  const asFile = (c, name) => new Promise((res) => c.toBlob((b) => res(new File([b], name, { type: 'image/png' })), 'image/png'));
  const wavUrl = (hz) => {   // (0.2 s of a sine, 16-bit mono 22050 Hz, as a data URL)
    const n = 4410, b = new DataView(new ArrayBuffer(44 + 2 * n)), s = (o, t) => [...t].forEach((ch, i) => b.setUint8(o + i, ch.charCodeAt(0)));
    s(0, 'RIFF'); b.setUint32(4, 36 + 2 * n, true); s(8, 'WAVEfmt '); b.setUint32(16, 16, true); b.setUint16(20, 1, true);
    b.setUint16(22, 1, true); b.setUint32(24, 22050, true); b.setUint32(28, 44100, true); b.setUint16(32, 2, true);
    b.setUint16(34, 16, true); s(36, 'data'); b.setUint32(40, 2 * n, true);
    for (let i = 0; i < n; i++) b.setInt16(44 + 2 * i, Math.round(8000 * Math.sin(2 * Math.PI * hz * i / 22050)), true);
    let bin = ''; new Uint8Array(b.buffer).forEach((x) => { bin += String.fromCharCode(x); });
    return 'data:audio/wav;base64,' + btoa(bin);
  };
  try {
    frame = document.createElement('iframe');
    frame.style.cssText = 'position:fixed;left:-3000px;top:0;width:1500px;height:1000px';
    frame.src = '/enemies';
    document.body.appendChild(frame);
    const w = await new Promise((res, rej) => {
      const t0 = Date.now();
      const tick = () => { try { if (frame.contentWindow.obSndRender && frame.contentWindow.eval('S.lib && true')) return res(frame.contentWindow); } catch (e) { /* loading */ }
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
    await w.ownAddFiles([await asFile(pic('#c03030'), 'zz_ownsounds_f0.png'), await asFile(pic('#30a030'), 'zz_ownsounds_f1.png')]);
    ok('two frames, packed', await until(() => PS.cur.own.frames.length === 2 && O.pack && O.pack.frames.length === 2));
    w.edit((x) => { x.own.anims = [{ name: 'idle', keys: [[0, 10], [1, 10]], loop: true }]; });
    // the Sounds list is there for it now
    w.renderSounds();
    ok('the Sounds list shows for an enemy made from scratch', !$('f-snd-body').hidden && $('f-snd-na').hidden);
    for (const [hz, nm] of [[440, 'Roar'], [880, 'Hiss']]) {
      const r = await post('/api/enemylib/own_sound_import', { id: PS.cur.id, data: wavUrl(hz), filename: 'zz_ownsounds.wav' });
      files.push(r.file);
      w.edit((x) => { x.sounds = (x.sounds || []).concat([{ name: nm, file: r.file }]); });
    }
    w.renderSounds();
    ok('two sounds imported', PS.cur.sounds.length === 2 && $('f-snd-list').querySelectorAll('li[data-i]').length === 2, files);
    // a clone or copy with sounds and no AI of its own is told it never plays them
    const was = { kind: PS.cur.kind, ai: PS.cur.ai };
    const noai = (kind, ai) => { Object.assign(PS.cur, { kind, ai }); w.sndNoAi(); return !$('f-snd-noai').hidden; };
    ok('the no-AI note: only a clone or copy without an AI of its own', noai('clone') && noai('basegame', { mode: 'original' }) &&
      !noai('clone', { mode: 'replace' }) && !noai('own'));
    Object.assign(PS.cur, was);
    w.sndNoAi();
    // Behaviour tab: hurt = its own Roar, death = game sound 40
    w.ownTabShow('behaviour');
    const sel = (ev) => $('ob-snd-' + ev).querySelector('select'), num = (ev) => $('ob-snd-' + ev).querySelector('input[type=number]');
    const opts = [...sel('hurt').options].map((o) => o.textContent);
    ok('the picks list none, its sounds and a game sound', opts.join('|') === 'none|♪ Roar|♪ Hiss|game sound №', opts);
    sel('hurt').value = 'own:Roar'; fire(sel('hurt'), 'change');
    ok('hurt = Roar', PS.cur.own.sound_on && PS.cur.own.sound_on.hurt === 'Roar', PS.cur.own.sound_on);
    sel('death').value = 'game'; fire(sel('death'), 'change');
    ok('a game sound shows its number box', !num('death').hidden && PS.cur.own.sound_on.death === 0, PS.cur.own.sound_on);
    num('death').value = '40'; fire(num('death'), 'change');
    ok('death = game sound 40', PS.cur.own.sound_on.death === 40, PS.cur.own.sound_on);
    num('death').value = '99999'; fire(num('death'), 'change');
    ok('a number past 65535 is held at 65535', PS.cur.own.sound_on.death === 65535, PS.cur.own.sound_on);
    num('death').value = '40'; fire(num('death'), 'change');
    // a rename in the Sounds list: the pick follows
    const nameInp = $('f-snd-list').querySelector('li[data-i="0"] input[type=text]');
    nameInp.value = 'Growl'; fire(nameInp, 'change');
    ok('a renamed sound: the pick follows', PS.cur.sounds[0].name === 'Growl' && PS.cur.own.sound_on.hurt === 'Growl', PS.cur.own.sound_on);
    ok('the picks show the new name', [...sel('hurt').options].some((o) => o.selected && o.textContent === '♪ Growl'));
    // a pick naming a sound it no longer has is warned about
    w.edit((x) => { x.own.sound_on.hurt = 'Gone'; });
    w.obSndRender();
    ok('a missing sound is warned about', /when hit: its sound "Gone" is not in its Sounds list/.test($('ob-snd-msgs').textContent), $('ob-snd-msgs').textContent);
    ok('and shown as missing in the pick', [...sel('hurt').options].some((o) => o.selected && /Gone \(missing\)/.test(o.textContent)));
    sel('hurt').value = ''; fire(sel('hurt'), 'change');
    ok('none: the key goes', !('hurt' in PS.cur.own.sound_on) && !$('ob-snd-msgs').textContent, PS.cur.own.sound_on);
    sel('hurt').value = 'own:Growl'; fire(sel('hurt'), 'change');
    // Shots tab: a shot's sound
    w.ownTabShow('shots');
    $('os-add').click();
    const ssel = () => $('os-list').querySelector('select[data-k="sound"]');
    ok('the Shots tab has a Sound column', ssel() && [...$('os-list').querySelectorAll('th')].some((t) => t.textContent === 'Sound'));
    ssel().value = 'own:Hiss'; fire(ssel(), 'change');
    ok('the shot plays Hiss', PS.cur.own.shots[0].sound === 'Hiss', PS.cur.own.shots[0]);
    w.edit((x) => { x.own.shots[0].sound = 'Nope'; }); w.osRender();
    ok('a shot naming a missing sound is warned about', /its sound "Nope" is not in its Sounds list/.test($('os-msgs').textContent), $('os-msgs').textContent);
    w.edit((x) => { x.own.shots[0].sound = 'Hiss'; }); w.osRender();
    // save: the library keeps the sounds and the picks (the server checks them)
    $('em-save').click();
    ok('saved', await until(() => !PS.dirty), $('status').textContent);
    let lib = (await api('/api/enemylib')).enemies.find((e) => e.id === made[0]);
    ok('saved with its sounds and picks', lib && lib.sounds.length === 2 && lib.own.sound_on.hurt === 'Growl' &&
       lib.own.sound_on.death === 40 && lib.own.shots[0].sound === 'Hiss', lib && { sounds: lib.sounds, own: lib.own.sound_on });
    const bad = await post('/api/enemylib/save', { enemy: Object.assign({}, lib, { own: Object.assign({}, lib.own, { sound_on: { hurt: 70000 } }) }) }).catch((e) => ({ error: e.message }));
    ok('a game sound past 65535 is refused by the save', bad.error && /0 to 65535/.test(bad.error), bad);
    // the level editor (this page): a level's copy of it keeps its sounds, also through opening a level again
    const lc = ceFromLib(lib);
    ok('a level copy from the library has its sounds', lc.sounds && lc.sounds.length === 2 && lc.sounds[0].name === 'Growl', lc.sounds);
    const lv = { width: 10, height: 10, normal: { players: [], enemies: [], spawners: [], gimmicks: [] }, custom_enemies: [Object.assign({ id: 'zs1' }, lc)] };
    sanitizeProject(lv);
    ok('opening the level keeps them', lv.custom_enemies[0] && JSON.stringify(lv.custom_enemies[0].sounds) === JSON.stringify(lc.sounds), lv.custom_enemies[0]);
    const lv2 = { width: 10, height: 10, normal: { players: [], enemies: [], spawners: [], gimmicks: [] },
                  custom_enemies: [Object.assign({ id: 'zs2' }, lc, { sounds: [{ name: 'bad/name', file: 'x.wav' }] })] };
    sanitizeProject(lv2);
    ok('a damaged sounds list is dropped', lv2.custom_enemies[0] && !lv2.custom_enemies[0].sounds, lv2.custom_enemies[0]);
    // the AI check: its own sounds and the game's
    const chk = (script, sounds) => post('/api/enemylib/ai', { ai: { mode: 'replace', level: 'script', script }, base: 'own', own: { name: lib.name, own: lib.own }, sounds: sounds || lib.sounds });
    const a = await chk('state a:\n    sound "Growl"\n    sound 12\n    wait 1\n');
    ok('sound "Growl" and sound 12 compile', !a.error_text && a.bytes > 0, a.error_text);
    const b = await chk('state a:\n    sound "Nope"\n    wait 1\n');
    ok('sound "Nope" is refused', b.error_text && /no sound of its own named "Nope"/.test(b.error_text), b.error_text);
    const c = await chk('state a:\n    sound "Growl"\n    wait 1\n', []);
    ok('without sounds: none of its own yet', c.error_text && /no sounds of its own yet/.test(c.error_text), c.error_text);
  } catch (e) {
    ok('no exception', false, e.stack || String(e));
  } finally {
    if (frame) frame.remove();
    for (const id of made) await post('/api/enemylib/delete', { id }).catch(() => {});
  }
  ok('cleaned up', !(await api('/api/enemylib')).enemies.some((e) => made.includes(e.id)), 'sound files left in projects/assets: ' + files.join(', '));
  return out;
})();
