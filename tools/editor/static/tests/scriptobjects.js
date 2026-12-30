// Objects a level's script works (levelscript.py project_objects): the "Name for the script" in a gimmick's settings, the list in the script
// window and what a click writes, and what is said about a name the level hasn't, one that can only be read, one that can't go back.
//   await (await fetch('/static/tests/scriptobjects.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
(async () => {
  const out = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail)]);
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const until = async (f, ms = 8000) => { const t0 = Date.now(); while (!f() && Date.now() - t0 < ms) await sleep(60); return f(); };
  const target = S.index.target, t = $('l-script-text'), list = $('l-script-objects'), box = $('l-script-list');
  const write = (v) => { t.value = v; t.dispatchEvent(new Event('input', { bubbles: true })); };
  const select = (i) => { S.sel = { kind: 'gimmick', i }; showProps(); };
  const name = (v) => { $('sn-name').value = v; $('sn-name').dispatchEvent(new Event('change')); };
  try {
    S.index.target = Object.assign({}, target, { stage_orders: true, stage_blocks: true, survival_end: true });
    await openProject(newProject({ name: 'zz_scripts', title: 'Scripts', width: 160, height: 96 }));
    const p = S.project, n = place().gimmicks.length;
    place().gimmicks.push({ name: 'shutterV', x: 800, y: 400, flags: 0, params: wordsHex([0, 0, 0, 0]) }, { name: 'footSwitch', x: 900, y: 400, flags: 0, params: wordsHex([0, 0, 0]) },
      { name: 'eraseWall', x: 1000, y: 400, flags: 0, params: wordsHex([0, 0, 0]) }, { name: 'candle', x: 1100, y: 400, flags: 0, params: wordsHex([0, 0]) });
    select(n + 3);
    ok('a candle has no name for the script', $('p-script-name').classList.contains('hidden'));
    select(n);
    ok('a shutter has, with what a script can do with it', !$('p-script-name').classList.contains('hidden') && /on moves it/.test($('sn-note').textContent), $('sn-note').textContent);
    name('  cellar   door ');
    ok('kept in the level', place().gimmicks[n].script_name === 'cellar   door', place().gimmicks[n]);
    name('cellar door');
    select(n + 1); name('plate'); select(n + 2); name('old wall');
    // a door the script works is not one that never opens; neither note may come back for a script that leaves it alone
    const said = (re) => checkLevel().some((m) => re.test(m.msg)), note = () => { select(n); return $('p-gnote').textContent; };
    const NEVER = /shutterV.*no trigger/, IDLE = /footSwitch.*drives nothing/;
    p.level_script = '-- hod.switch("cellar door", true)\nhod.switch("old wall", true)\n';
    ok('a door no script works: it never opens, said in the level check and at the door', said(NEVER) && /No trigger/.test(note()) && said(IDLE), note());
    p.level_script = 'hod.on("switched", function(name, on)\n  if name == "plate" then hod.switch("cellar door", on) end\nend)\n';
    ok('one the script opens: not said', !said(NEVER) && !/No trigger/.test(note()) && !said(IDLE), note());
    p.level_script = 'for _, d in ipairs({ "cellar door" }) do hod.switch(d, true) end\n';
    ok('nor with the name in a variable', !said(NEVER) && !/No trigger/.test(note()), note());
    p.level_script = 'for i = 1, 2 do hod.switch("cellar " .. i, true) end\n';
    ok('nor with a name put together', !said(NEVER), note());
    p.level_script = 'local n = 0\n';
    $('l-script-edit').click();
    await until(() => LS.ed && LS.words);
    ok('the script window lists them', [...list.querySelectorAll('.chip')].map((x) => x.textContent).join() === 'cellar door,plate,old wall', list.textContent);
    list.querySelector('[data-name="cellar door"]').click();
    ok('a click on a door writes the line that opens it', /\nhod\.switch\("cellar door", true\)/.test(t.value), t.value);
    list.querySelector('[data-name="plate"]').click();
    ok('on a plate the lines that wait for it', /hod\.on\("switched", function\(name, on\)\n {2}if name == "plate" and on then/.test(t.value), t.value);
    ok('nothing wrong with them', await until(() => /All right/.test(box.textContent)), box.textContent);
    write('hod.switch("celar door", true)\nhod.switch("plate", true)\nhod.switch("old wall", false)\nif hod.switched("plate") then end\n-- hod.switch("no", true)\n');
    ok('a name the level hasn\'t, one to read only, one that can\'t go back: each at its line', await until(() => /line 1.*no object.*celar door/.test(box.textContent) && /line 2.*only read/.test(box.textContent) && /line 3.*can't be taken back/.test(box.textContent)) &&
      !/line [45]/.test(box.textContent), box.textContent);
    S.index.target = Object.assign({}, target, { stage_orders: false, stage_blocks: false, survival_end: false });
    write('hod.switch("cellar door")\nhod.clear_blocks(0, 0, 16, 16)\nhod.end_survival()\n');
    ok('a game that can\'t: said', await until(() => /line 1.*can't work doors/.test(box.textContent) && /line 2.*can't change blocks/.test(box.textContent) && /line 3.*can't end a Survival round/.test(box.textContent)), box.textContent);
    $('dlg-script').close();
    select(n); name('');
    ok('emptied: the key goes', !('script_name' in place().gimmicks[n]));
  } catch (e) {
    ok('ran to the end', false, e.stack || e.message);
  } finally {
    if ($('dlg-script').open) $('dlg-script').close();
    S.index.target = target;
    S.dirty = false;
  }
  return out;
})();
