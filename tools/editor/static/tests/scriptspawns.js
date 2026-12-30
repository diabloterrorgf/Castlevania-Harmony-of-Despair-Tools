// The Level script window's list of the enemies a script calls in (its `--@spawn` lines): picked from groups, written under the
// notes at the top, taken off again; bosses not offered; the button that writes the call; what is said about a name nothing
// has, a boss, and one neither placed nor listed; a level's own enemy by its uuid, which a copy of the level gives a new one.
// Then every finished example: nothing wrong with it. And the level check about an enemy that another one lets go.
//   await (await fetch('/static/tests/scriptspawns.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
(async () => {
  const out = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail)]);
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const until = async (f, ms = 8000) => { const t0 = Date.now(); while (!f() && Date.now() - t0 < ms) await sleep(60); return f(); };
  const t = $('l-script-text'), add = $('l-script-spawn-add'), list = $('l-script-spawn'), box = $('l-script-list');
  const pick = (v) => { add.value = v; add.dispatchEvent(new Event('change')); };
  const write = (v) => { t.value = v; t.dispatchEvent(new Event('input', { bubbles: true })); };
  const names = () => [...list.querySelectorAll('.chip')].map((c) => c.dataset.kind);
  const realC = window.confirm, lib = CE.lib;
  window.confirm = () => true;
  try {
    await openProject(newProject({ name: 'zz_scripts', title: 'Scripts', width: 160, height: 96 }));
    const p = S.project, c = ceFromBase('DLL_FCzombi'), boss = ceFromBase('fafni');
    c.name = 'Cellar guard'; boss.name = 'Small Gergoth';
    p.custom_enemies = (p.custom_enemies || []).concat([c, boss]);
    identityFill(p);
    for (const m of placeModes(p)) p[m].enemies = p[m].enemies.filter((e) => e.name !== 'imp' && e.name !== 'zombi');
    p.level_script = '-- My script\n-- What it does\nlocal n = 0\n';
    $('l-script-edit').click();
    await until(() => LS.words && LS.ed);
    ok('no enemy listed: "none"', /none/.test(list.textContent) && !names().length, list.textContent);
    const offered = [...add.options].map((o) => o.value);
    ok('offered: the game\'s, the level\'s own, no boss and no copy of one', offered.includes('zombi') && offered.includes('@' + c.id) && !offered.includes('@' + boss.id) && !offered.includes('fafni') && !offered.includes('honeb') && !offered.includes('x1dr00'), offered.length);
    pick('zombi');
    ok('picked: its line stands under the notes at the top', t.value === '-- My script\n-- What it does\n--@spawn zombi\nlocal n = 0\n' && names().join() === 'zombi' && /Zombie/.test(list.textContent), t.value);
    pick('@' + c.id);
    ok('one of the level\'s own: by its uuid, shown by its name', t.value.includes(`--@spawn zombi\n--@spawn ${c.uuid}\nlocal`) && /Cellar guard/.test(list.textContent), t.value);
    pick('zombi');
    ok('not twice', names().length === 2, names());
    t.setSelectionRange(t.value.length, t.value.length);
    list.querySelector('[data-kind="zombi"] [data-act="call"]').click();
    ok('its name writes the call, at a place of this level', /hod\.spawn_enemy\("zombi", \d+, \d+\)   -- Zombie/.test(t.value), t.value);
    ok('and nothing is wrong with it', await until(() => /All right/.test(box.textContent)), box.textContent);
    list.querySelector('[data-kind="zombi"] [data-act="drop"]').click();
    ok('taken off the list: the line is gone, the call isn\'t', names().join() === c.uuid && /spawn_enemy\("zombi"/.test(t.value), t.value);
    ok('said at the call: neither placed nor listed', await until(() => /line \d+.*Zombie is neither placed/.test(box.textContent)), box.textContent);
    write('--@spawn zomby\n--@spawn fafni\nhod.spawn_enemy("imp", 1, 1)\n-- hod.spawn_enemy("nobody", 1, 1)\n');
    ok('a name nothing has, a boss, one not listed: each at its line; a comment is none', await until(() => /line 1.*no enemy "zomby"/.test(box.textContent) && /line 2.*can't be called in/.test(box.textContent) && /line 3.*Imp is neither/.test(box.textContent)) && !/line 4/.test(box.textContent), box.textContent);
    ok('the list follows what is typed', names().join() === 'zomby,fafni', names());
    write(`--@spawn ${c.uuid}\nhod.spawn_enemy("${c.uuid}", 10, 10)\n`);
    $('l-script-apply').click();
    const before = c.uuid;
    p.uuid = uuidV4(); identityFill(p);
    ok('a copy of the level: its script names the copy\'s enemy', c.uuid !== before && p.level_script.split(c.uuid).length === 3 && !p.level_script.includes(before), p.level_script);
    $('l-script-edit').click();
    await until(() => LS.words);
    ok('examples: at least nine, the last numbers last', LS.words.examples.length >= 9 && LS.words.examples.every((x, i) => parseInt(x.id, 10) === i + 1), LS.words.examples.map((x) => x.id));
    for (const x of LS.words.examples) {
      $('l-script-example').value = x.id; $('l-script-example').dispatchEvent(new Event('change'));
      box.textContent = '';
      ok(`example "${x.name}": nothing wrong with it`, await until(() => box.textContent) && [...box.children].every((l) => /All right|no object of this level is called|a newer OpenHoD does/.test(l.textContent)), box.textContent);   // (its doors and levers aren't in this level)
    }
    // hod.clear_stage only brings the boss chest: the level check warns where there is none
    const said = () => checkLevel().filter((x) => /level script clears the stage/.test(x.msg)).map((x) => x.msg);
    const chest = (flags = 0) => ({ name: 'treasureBox', x: 800 << 1, y: 400, flags, params: '00000004' + '0'.repeat(56) });
    for (const m of ['normal', 'hard']) p[m].gimmicks = p[m].gimmicks.filter((g) => g.name !== 'treasureBox');
    p.level_script = 'hod.after(3, hod.clear_stage)';
    ok('no boss chest: one warning for Normal, one for Hard', said().length === 2 && /Normal has no boss chest/.test(said()[0]) && /Hard has no/.test(said()[1]), said());
    p.normal.gimmicks.push(chest()); p.hard.gimmicks.push(chest(0x8000));
    ok('a chest in Normal, one in Hard only for solo play: Hard in co-op is left', said().length === 1 && /Hard has no boss chest .* in co-op play/.test(said()[0]), said());
    p.normal.gimmicks.pop(); p.hard.gimmicks.pop();
    for (const [lua, n] of [['-- hod.clear_stage()\n--[[ hod.clear_stage()\n]] hod.log("info", "--")', 0], ['local s = "--" hod.clear_stage()', 2], ['hod["clear_stage"]()', 2], ['hod.clear_stop()', 0], ['', 0]]) {
      p.level_script = lua;
      ok(`${n ? 'found' : 'not a clear'}: ${lua}`, said().length === n, said());
    }
    // an enemy that a placed one lets go reaches the game without being placed; one that nobody lets go doesn't
    const about = (name) => checkLevel().filter((x) => x.msg.startsWith(name + ' ') && /not placed/.test(x.msg)).map((x) => x.msg);
    const child = '7a1c2f3e-5b6d-4e8f-9a0b-1c2d3e4f5a6b';
    const own = (name, u) => ({ id: ceNewId(), base: 'own', name, desc: '', library: { id: name.toLowerCase(), version: 1, uuid: u }, own: { name: 'DLL_Z' + name.slice(0, 4).toUpperCase() } });
    const add2 = (e) => { p.custom_enemies.push(e); return e; };
    const knight = add2(own('Knight', '11111111-2222-4333-8444-555555555555')), owl = add2(own('Owls', child.toUpperCase()));
    identityFill(p);
    knight.own.def = { v: 1, own: { lets_go: [{ name: 'owl', enemy: child, at: [0, 0], at_once: 1 }, null, { name: 'flea', enemy: 'game:enemy/fleaman', at_once: 2 }] } };
    ok('nobody is placed: neither goes into the game', /only placed ones/.test(about('Knight').join()) && /only placed ones/.test(about('Owls').join()), [about('Knight'), about('Owls')]);
    p.normal.enemies.push({ name: '@' + knight.id, x: 400, y: 400, flags: 0 });
    ok('its parent is placed: it is said to go into the game', about('Owls').length === 1 && /Knight lets it go: it goes into the game too/.test(about('Owls')[0]) && !about('Knight').length, about('Owls'));
    CE.lib = { enemies: [{ id: 'knight', uuid: knight.library.uuid, own: knight.own.def.own }, { id: 'owls', uuid: child }], modules: {} };
    delete knight.own.def; delete owl.library.uuid;
    ok('known from the library too, by a link from before UUIDs', /Knight lets it go/.test(about('Owls').join()), about('Owls'));
    CE.lib.enemies[0].own = {};
    ok('no longer let go: only placed ones', /only placed ones/.test(about('Owls').join()), about('Owls'));
    // one that only the library has is named; a boss never comes
    knight.own.def = { v: 1, own: { lets_go: [{ name: 'bat', enemy: '0a1b2c3d-1111-4222-8333-44445555aaaa' }, { name: 'owl', enemy: child }] } };
    CE.lib.enemies.push({ id: 'bat', name: 'Great Bat', uuid: '0a1b2c3d-1111-4222-8333-44445555aaaa', kind: 'own', base: 'own', own: { rom: { game: 'x' } } });
    const comes = () => checkLevel().filter((x) => /of your enemy library comes along/.test(x.msg)).map((x) => x.msg);
    ok('one of the library comes along: named, with what it needs', comes().length === 1 && /^Great Bat .*Knight lets it go \(it needs your own ROM\)/.test(comes()[0]), comes());
    CE.lib.enemies[CE.lib.enemies.length - 1].own.boss = true;
    ok('a boss of the library is said to never come', !comes().length && checkLevel().some((x) => /^Great Bat .*never comes/.test(x.msg)), comes());
    owl.own.boss = true;
    ok('a boss is let go by nobody', /lets no boss and no thing go/.test(about('Owls').join()), about('Owls'));
    delete owl.own.boss; delete knight.own.def; CE.lib.enemies.pop();
    // the same for enemies of a mod: whom one lets go comes with the list of bases (customenemies.mod_enemies)
    const bases = S.index.custom_enemy_bases.length;
    const wasp = '0a1b2c3d-1111-4222-8333-444455556666', mod = (n, u, more) => S.index.custom_enemy_bases.push({ name: 'mod:zz-nest/' + n, mod: 'zz-nest', title: n, installed: true, ready: true, enemy_uuid: u, ...more });
    try {
      mod('hive', '0a1b2c3d-1111-4222-8333-444455557777', { lets_go: [{ name: 'wasp', enemy: wasp }] }); mod('wasp', wasp);
      const hive = add2({ id: ceNewId(), base: 'mod:zz-nest/hive', name: 'Hive', desc: '' }), sting = add2({ id: ceNewId(), base: 'mod:zz-nest/wasp', name: 'Wasp', desc: '' });
      ok('a mod\'s, its parent not placed', /only placed ones/.test(about('Wasp').join()), about('Wasp'));
      p.normal.enemies.push({ name: '@' + hive.id, x: 400, y: 400, flags: 0 });
      ok('a mod\'s, its parent placed: it is said to go into the game', /Hive lets it go/.test(about('Wasp').join()), about('Wasp'));
      ok('and what the level needs of it is said as for a placed one', checkLevel().some((x) => /^Wasp comes from the game mod .*the level needs that mod/.test(x.msg)), sting.base);
    } finally { S.index.custom_enemy_bases.length = bases; }
  } catch (e) {
    ok('ran to the end', false, e.stack || e.message);
  } finally {
    window.confirm = realC, CE.lib = lib;
    if ($('dlg-script').open) $('dlg-script').close();
    S.dirty = false;
  }
  return out;
})();
