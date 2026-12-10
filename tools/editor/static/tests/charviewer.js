// The Character Viewer page (charviewer.html / charviewer.js; server side hodlib/charviewer.py). Run on /characters?key=soma.
// tools/modloader/test_charviewer_page.py runs it in headless Edge on the Mod Loader. Read-only: it changes nothing.
(async () => {
  const out = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail)]);
  const wait = async (f, ms = 15000) => { const t = Date.now(); while (Date.now() - t < ms) { try { if (f()) return true; } catch (e) { /* not yet */ } await new Promise((r) => setTimeout(r, 50)); } return false; };
  const $ = (id) => document.getElementById(id);
  const set = (id, v) => { const e = $(id); if (e.type === 'checkbox') e.checked = v; else e.value = v; e.dispatchEvent(new Event(e.tagName === 'INPUT' && e.type !== 'checkbox' ? 'input' : 'change')); };
  const pixels = () => { const c = $('cv-canvas'), d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; let n = 0; for (let i = 3; i < d.length; i += 4) if (d[i]) n++; return n; };
  try {
    // the shared clock
    ok('spriteanim: frame at', animFrameAt([4, 4, 2], 8.5, true) === 2 && animFrameAt([4, 4, 2], 10, true) === 0 && animFrameAt([4, 4, 2], 99, false) === 2);
    ok('spriteanim: 30 fps samples every 2 ticks', animSampleAt([1, 1, 1, 1], 1 / 30, 30, true).tick === 2 && animSampleAt([1, 1, 1, 1], 1 / 30, 30, true).key === 2);
    ok('spriteanim: 1-tick keys skipped at 30', JSON.stringify(animSkippedKeys([1, 1, 1, 1], 30)) === '[1,3]' && animSkippedKeys([1, 1, 1, 1], 60).length === 0
      && animSkippedKeys([2, 2, 1, 3], 30).length === 0 && JSON.stringify(animSkippedKeys([3, 1, 4], 30)) === '[1]', JSON.stringify(animSkippedKeys([1, 1, 1, 1], 30)));
    ok('spriteanim: 144 fps shows a 1-tick key on about 2.4 frames', animSampleAt([1, 5], 2 / 144, 144, false).key === 0 && animSampleAt([1, 5], 3 / 144, 144, false).key === 1);

    // the picker
    ok('picker lists the 12 game characters', await wait(() => document.querySelectorAll('#cv-pick optgroup[label="Game characters"] option').length === 12),
      document.querySelectorAll('#cv-pick option').length);
    ok('frame rate choices 30-144', [...$('cv-fps').options].map((o) => o.value).join(',') === '30,60,90,120,144' && $('cv-fps').value === '60');
    ok('Soma opened by ?key=', await wait(() => CV.D && CV.D.character.key === 'soma' && CV.img && CV.img.complete), CV.key);
    ok('Save links: sheet PNG and frame data JSON for Soma', !$('cv-save-sheet').classList.contains('hidden') && /\/api\/charview\/sheet\?key=soma$/.test($('cv-save-sheet').href) && $('cv-save-sheet').download === 'soma_sheet.png'
      && /\/api\/charview\/data\?key=soma$/.test($('cv-save-data').href) && $('cv-save-data').download === 'soma_frames.json', $('cv-save-sheet').href);
    ok('the frame data link serves JSON', ((await (await fetch($('cv-save-data').href)).json()).frames || []).length > 100);
    ok('the state list shows named states', await wait(() => [...document.querySelectorAll('#cv-list .row .nm')].some((e) => e.textContent === 'stand')));
    // stand: motion 2, animation 0
    const stand = [...document.querySelectorAll('#cv-list .row')].find((r) => r.dataset.id === '1');
    stand.click();
    ok('stand plays motion 2 = animation 0', CV.clip && CV.clip.motion.id === 2 && CV.clip.anim.index === 0, CV.clip && [CV.clip.motion.id, CV.clip.anim.index]);
    ok('the sprite is drawn', await wait(() => pixels() > 200), pixels());
    ok('stand: the default body box stands in for the missing hurt box', /hurt \(default, standing\) -4,-40 8x39/.test($('cv-readout').textContent), $('cv-readout').textContent.slice(-120));
    [...document.querySelectorAll('#cv-list .row')].find((r) => r.dataset.id === '7').click();
    ok('crouch: the crouched default box', /hurt \(default, crouched\) -4,-16 8x15/.test($('cv-readout').textContent) || !!(CV.clip && CV.D.frames[CV.clip.anim.keys[0][0]].boxes.some((b) => b.role === 'hurt')), $('cv-readout').textContent.slice(-120));
    stand.click();
    ok('the read-out names key, art frame and ticks', /Key 1\/\d+ · art frame \d+ · \d+ ticks?/.test($('cv-readout').textContent), $('cv-readout').textContent.slice(0, 90));
    ok('the key strip has one cell per key', document.querySelectorAll('#cv-keys span').length === CV.clip.anim.keys.length);
    // stepping
    $('cv-restart').click();
    $('cv-fwd').click();
    ok('step pauses and moves one shown frame', !CV.playing && Math.abs(CV.seconds - 1 / 60) < 1e-6, CV.seconds);
    const first = CV.clip.anim.keys[0][1];
    for (let i = 1; i < first; i++) $('cv-fwd').click();
    ok('after the first key\'s ticks the second key shows', /Key 2\//.test($('cv-readout').textContent), $('cv-readout').textContent.slice(0, 30));
    $('cv-back').click();
    ok('step back', /Key 1\//.test($('cv-readout').textContent));
    // frame rate: find an animation with a 1-tick key
    const anim1 = CV.D.anims.find((a) => a.keys.length > 2 && animSkippedKeys(a.keys.map((k) => k[1]), 30).length > 0);
    if (anim1) {
      set('cv-mode', 'anims');
      const row = [...document.querySelectorAll('#cv-list .row')].find((r) => r.dataset.id === String(anim1.index));
      row.click();
      set('cv-fps', '30');
      const want = animSkippedKeys(anim1.keys.map((k) => k[1]), 30).length;
      ok('30 fps marks the never-drawn keys', document.querySelectorAll('#cv-keys span.skip').length === want && want > 0, want);
      set('cv-fps', '60');
      ok('60 fps draws every key', document.querySelectorAll('#cv-keys span.skip').length === 0);
    } else ok('an animation with a key 30 fps never draws exists', false);
    // boxes: an animation whose frames have a hurt box
    set('cv-mode', 'anims');
    const withBox = CV.D.anims.find((a) => a.keys.length && a.keys.every((k) => CV.D.frames[k[0]].boxes.length));
    ok('an animation with boxes on every key', !!withBox);
    if (withBox) {
      [...document.querySelectorAll('#cv-list .row')].find((r) => r.dataset.id === String(withBox.index)).click();
      $('cv-restart').click(); $('cv-play').textContent === 'Pause' && $('cv-play').click();
      const withB = pixels();
      set('cv-b-hurt', false); set('cv-b-attack', false); set('cv-b-other', false);
      const without = pixels();
      ok('box overlays draw and toggle off', withB > without, [withB, without]);
      set('cv-b-hurt', true); set('cv-b-attack', true); set('cv-b-other', true);
      ok('the read-out lists the frame\'s boxes', /boxes: (hurt|attack|other) /.test($('cv-readout').textContent), $('cv-readout').textContent.slice(-80));
    }
    // all motions list
    set('cv-mode', 'motions');
    ok('all motions with art are listed', document.querySelectorAll('#cv-list .row').length === CV.D.motions.filter((m) => m.anim !== null && CV.D.anims[m.anim]).length);
    set('cv-filter', 'zzzz-nothing');
    ok('the filter empties the list', document.querySelectorAll('#cv-list .row').length === 0);
    set('cv-filter', '');
    set('cv-mode', 'states');
    // sounds: the voice board plays a cue through the server (muted: recorded, not played)
    ok('voice bank board lists cues', document.querySelectorAll('#cv-voice .snd').length > 10, document.querySelectorAll('#cv-voice .snd').length);
    ok('player SE board lists cues', document.querySelectorAll('#cv-se .snd').length > 10);
    set('cv-mute', true);
    const n0 = CV.played.length;
    document.querySelector('#cv-voice .snd').click();
    ok('a muted sound is recorded, not played', CV.played.length === n0 + 1 && !Object.keys(CV.audio).some((u) => u.includes(encodeURIComponent(document.querySelector('#cv-voice .snd').dataset.cue))));
    const cue = document.querySelector('#cv-voice .snd').dataset.cue;
    const r = await fetch(soundURL('@voice', cue));
    ok('the sound route returns WAV', r.ok && (r.headers.get('content-type') || '').startsWith('audio/wav') && (await r.arrayBuffer()).byteLength > 1000, r.status);
    const se = await fetch(soundURL('@se', 'SE_PL_JUMP1'));
    ok('a player SE as WAV', se.ok, se.status);
    const bad = await fetch('/api/charview/sound?key=soma&bank=%40se&cue=..%2Fx');
    ok('a bad cue name is refused', bad.status === 404);
    // sounds read from the module's code (design 9.2): the jump kick's voice 3 and its SE on enter
    const row = (id) => [...document.querySelectorAll('#cv-list .row')].find((r) => r.dataset.id === String(id));
    if (!CV.playing) $('cv-play').click();
    const p0 = CV.played.length;
    row(22).click();
    ok('jump kick: the code\'s voice and SE are listed', /VX_SOM_ATK3/.test($('cv-state-sounds').textContent) && /SE_PL_JUMP_KICK/.test($('cv-state-sounds').textContent), $('cv-state-sounds').textContent.slice(0, 160));
    ok('jump kick: both play on enter', CV.played.slice(p0).includes('@voice:VX_SOM_ATK3') && CV.played.slice(p0).includes('@se:SE_PL_JUMP_KICK'), CV.played.slice(p0));
    row(26).click();
    ok('hurt: 1 of 3 voices at random', /1 of 3 at random/.test($('cv-state-sounds').textContent) && (CV.D.states.find((s) => s.id === 26).code_sounds[0].choices.length === 3));
    row(23).click();
    ok('ground attack: the weapon swing by class', /Weapon swing \(from the state's code\)/.test($('cv-info').textContent) && /axe 9 → motion 145/.test($('cv-info').textContent), $('cv-info').textContent.slice(0, 300));
    ok('ground attack: a 30% chance voice', /30% chance/.test($('cv-state-sounds').textContent));
    // the Dual Crush voices (design 9.2): the partner's name, else START/ANSWER_WAZA; then one by ctrl+0x29C
    row(34).click();
    ok('Dual Crush start: a voice per partner', /partner Alucard/.test($('cv-state-sounds').textContent) && /no other partner/.test($('cv-state-sounds').textContent)
      && !/not read/.test($('cv-state-sounds').textContent), $('cv-state-sounds').textContent.slice(0, 200));
    const p1 = CV.played.length;
    row(36).click();
    ok('Dual Crush voices by ctrl+0x29C: listed, played only from their buttons', /ctrl\+0x29C = 8/.test($('cv-state-sounds').textContent)
      && !CV.played.slice(p1).some((x) => x.startsWith('@voice:')), CV.played.slice(p1));
    // weapons (design 9.1)
    ok('the weapon bar lists Soma\'s weapons', !$('cv-wbar').classList.contains('hidden') && $('cv-weapon').options.length > 20, $('cv-weapon').options.length);
    const wi = CV.W.list.findIndex((w) => w.class === 9 && w.art.some((x) => x.ok) && w.se.plays);
    ok('an axe with art', wi >= 0);
    row(23).click();
    $('cv-restart').click(); if (CV.playing) $('cv-play').click();
    const bare = pixels();
    set('cv-weapon', String(wi));
    ok('the weapon loads', await wait(() => CV.W.D && CV.W.img && CV.W.img.complete), CV.W.cur && CV.W.cur.name);
    ok('Save links: the weapon sheet and data', !$('cv-save-wsheet').classList.contains('hidden') && /weaponsheet\?key=soma&index=\d+&n=\d+$/.test($('cv-save-wsheet').href) && /_sheet\.png$/.test($('cv-save-wsheet').download)
      && /\/api\/charview\/weapon\?key=soma/.test($('cv-save-wdata').href), $('cv-save-wsheet').href);
    ok('the weapon is drawn on the attack state', /weapon key 1\/\d+/.test($('cv-readout').textContent) && pixels() > bare, [bare, pixels(), $('cv-readout').textContent.slice(-80)]);
    ok('the info names what the weapon starts', /<b>[^<]+: motion 145\.<\/b>/.test($('cv-info').innerHTML), $('cv-info').innerHTML.slice(0, 200));
    ok('the swing sound is listed', /SE_PL_ATK_AXE/.test($('cv-state-sounds').textContent) && /weapon swing/.test($('cv-state-sounds').textContent), $('cv-state-sounds').textContent.slice(-120));
    const wbox = CV.W.D.frames.some((f) => f.boxes.some((b) => b.role === 'weapon'));
    ok('the weapon art has hit clips (box 0)', wbox);
    row(1).click();
    ok('no weapon on stand', !/weapon key/.test($('cv-readout').textContent));
    const wr = await fetch('/api/charview/weapon?key=soma&index=99999&n=0');
    ok('an unknown weapon is an error', wr.status === 404);
    set('cv-weapon', '');
    ok('Save links: the weapon links hide with no weapon', await wait(() => $('cv-save-wsheet').classList.contains('hidden') && $('cv-save-wdata').classList.contains('hidden')));
    // Alucard's swing by weapon index (design 9.1)
    set('cv-pick', 'alucard');
    ok('Alucard loads', await wait(() => CV.D && CV.D.character.key === 'alucard' && CV.W.list.length > 20 && row(23)), CV.key);
    row(23).click();
    ok('Alucard ground swing: by class and by weapon', /motion 121 \(recovery 125\)/.test($('cv-info').textContent)
      && /By weapon: .*\(75\) → motion 73 \(recovery 77\)/.test($('cv-info').textContent), $('cv-info').textContent.slice(0, 400));
    const tonfa = CV.W.list.findIndex((w) => w.index === 75);
    ok('Alucard has the Tonfa (75)', tonfa >= 0);
    if (tonfa >= 0) {
      set('cv-weapon', String(tonfa));
      ok('Alucard + Tonfa: its own swing in bold', await wait(() => /<b>[^<]+: motion 73 \(recovery 77\)\.<\/b>/.test($('cv-info').innerHTML)), $('cv-info').innerHTML.slice(0, 200));
      set('cv-weapon', '');
    }
    // another character, DLC
    set('cv-pick', 'simon');
    ok('Simon loads (a DLC character)', await wait(() => CV.D && CV.D.character.key === 'simon' && document.querySelectorAll('#cv-list .row').length > 10), CV.key);
    ok('the notes say where the art is', /data\/opd\/player\/simon/.test($('cv-notes').textContent));
    const missing = await fetch('/api/charview/data?key=nobody');
    ok('an unknown character is an error', missing.status === 404);
  } catch (e) {
    ok('no exception', false, String(e && e.stack || e));
  }
  return out;
})();
