// What a slow answer may not do to a level edited or opened meanwhile: a share pack's import, New level from a stage of the
// game, Export chapter. Run on a freshly loaded editor page:
//   await (await fetch('/static/tests/lateanswers.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
// The slow answers are stand-ins (nothing is imported or exported, the stage is made up: no game files needed). Works on
// throwaway new levels, saved and named in the result's last row, which tools/run_suites.py deletes.
(async () => {
  const out = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail)]);
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const until = async (f) => { for (let k = 0; k < 100; k++) { if (f()) return true; await sleep(50); } return false; };
  const part = async (name, fn) => { try { await fn(); } catch (err) { ok(name + ': exception', false, err.stack); } };
  for (let k = 0; k < 200 && !S.ready; k++) await sleep(100);
  const realFetch = window.fetch, realCells = stageCells, keep = { confirm: window.confirm, stages: S.index.stages, last: null };
  try { keep.last = localStorage.getItem('hod-last-project'); } catch (e) { /* private mode */ }
  const A = 'lateanswers_a', B = 'lateanswers_b', C = 'lateanswers_c', KEY = 'stage98_00';
  let asked = 0, answer = false;
  const make = async (name) => {
    S.dirty = false; await openProject(newProject({ name, title: name, width: 128, height: 68 })); S.dirty = true; await save();
  };
  const open = async (name) => { S.dirty = false; await openNamed(name); asked = 0; };
  const edit = () => { snapshot(); S.project.normal.enemies.push({ name: 'zombi', x: xWord(400, 0), y: yWord(400, 0), params: '0'.repeat(16), flags: 0 }); touch(); };
  const edited = () => S.project.normal.enemies.length === 1;
  const gate = () => { let go; const p = new Promise((r) => { go = r; }); return [p, go]; };
  const json = (o, status = 200) => new Response(JSON.stringify(o), { status, headers: { 'Content-Type': 'application/json' } });

  try {
    window.confirm = () => { asked++; return answer; };
    document.querySelectorAll('dialog[open]').forEach((d) => d.close());
    await make(A); await make(B); await make(C);

    await part('enemies with code', async () => {   // (the server's own answers: hodlib/levelmodules.py; nothing is exported)
      let sent = [];
      window.fetch = async (u, o) => {
        if (/^\/api\/(share|chapter)\/export/.test(String(u))) { sent.push(String(u)); return json({ error: 'stopped by the test' }, 400); }
        return realFetch(u, o);
      };
      const press = async (id, enemy, yes) => {
        await open(A); answer = yes; sent = [];
        S.project.custom_enemies = enemy ? [Object.assign({ id: 'zz', hp: 1 }, enemy)] : [];
        S.project.normal.enemies = enemy ? [{ name: '@zz', x: xWord(400, 0), y: yWord(400, 0), params: '0'.repeat(16), flags: 0 }] : [];
        await shareAsk().then(async (go) => { if (go) await api(id, { method: 'POST', body: '{}' }).catch(() => {}); });
        return [$('status').textContent, asked, sent.length];
      };
      const own = { name: 'Spitter', base: 'own', own: { name: 'DLL_QWERT' } }, bat = { name: 'Cave Bat', base: 'DLL_FCbat', clone: { name: 'DLL_BatCV' } };
      let r = await press('/api/share/export', own, true);
      ok('export with an enemy of which only an old build is left: refused at once, named, nothing asked or sent', /Not exported: .*Spitter is not in your enemy library any more/.test(r[0]) && r[1] === 0 && r[2] === 0, r);
      r = await press('/api/share/export', bat, false);
      ok('with a copy of a DLC enemy: asked first, No exports nothing', r[1] === 1 && r[2] === 0 && r[0] === 'Not exported', r);
      r = await press('/api/share/export', bat, true);
      ok('Yes goes on', r[1] === 1 && r[2] === 1, r);
      r = await press('/api/share/export', null, true);
      ok('a level without either: no question', r[1] === 0 && r[2] === 1, r);
      await open(A); S.project.custom_enemies = [Object.assign({ id: 'zz', hp: 1 }, own)];
      S.project.normal.enemies = [{ name: '@zz', x: xWord(400, 0), y: yWord(400, 0), params: '0'.repeat(16), flags: 0 }];
      sent = [];
      await $('btn-chapter-export').onclick(); await $('btn-pack-export').onclick();
      ok('both export buttons ask it before they save or build', sent.length === 0 && /Spitter/.test($('status').textContent), sent);
      const line = "Spitter: the enemy's code in the file was left out, it can't be used from a shared file";
      window.fetch = async (u, o) => String(u).startsWith('/api/share/import') ? json({ result: { project: B, renamed: [line], skipped: [], notes: [],
        code_left_out: ['Spitter'], to_build: { names: ['Spitter'], cannot: 'Spitter: no', kit: 'x' } } }) : realFetch(u, o);
      await open(A);
      const file = new DataTransfer(); file.items.add(new File(['x'], 'x.zip')); $('pack-file').files = file.files;
      await $('pack-file').onchange();
      ok('an older pack: read without the code, one line says so', $('status').textContent.includes(line) && asked === 0 && S.project.name === B, $('status').textContent);
      window.fetch = realFetch; S.dirty = false;
    });

    await part('share pack', async () => {
      // the pack brings level B, once `go` is called; `meanwhile` runs before that
      const run = async (meanwhile, yes) => {
        await open(A); answer = yes;
        const [wait, go] = gate();
        let sent = false;
        window.fetch = async (u, o) => {
          if (!String(u).startsWith('/api/share/import')) return realFetch(u, o);
          sent = true; await wait;
          return json({ result: { project: B, renamed: [], skipped: [], notes: [] } });
        };
        try {
          const dt = new DataTransfer(); dt.items.add(new File(['x'], 'p.hodlevel.zip')); $('pack-file').files = dt.files;
          const done = $('pack-file').onchange();
          await until(() => sent);
          await meanwhile();
          go(); await done;
        } finally { window.fetch = realFetch; }
      };
      await run(async () => {});
      ok('import, nothing done meanwhile: its level opens, nothing is asked', S.project.name === B && !asked, [S.project.name, asked]);
      await run(async () => edit(), false);
      ok('import, the open level edited meanwhile: asked; No: it stays, with the edit', asked === 1 && S.project.name === A && edited() && S.dirty, [asked, S.project.name, S.dirty]);
      ok('… and the status says where the imported one is', new RegExp(`Imported ${B}`).test($('status').textContent) && /level list/.test($('status').textContent), $('status').textContent);
      await run(async () => edit(), true);
      ok('… Yes: the imported one opens', asked === 1 && S.project.name === B, [asked, S.project.name]);
      await run(async () => { await openNamed(C); edit(); }, false);
      ok('import, another level opened and edited meanwhile: asked; No: that one stays', asked === 1 && S.project.name === C && edited(), [asked, S.project.name]);
    });

    await part('stage copy', async () => {
      // a made-up stage of the game: one enemy, one chest; the "slow" part is reading its cells
      const W = 128, H = 68, n = W * H;
      const layer = { players: [[200, 0xC000 | 180]], enemies: [{ name: 'zombi', x: xWord(320, 0), y: yWord(320, 0), params: '0'.repeat(16), flags: 0 }], spawners: [],
                      gimmicks: [{ name: 'treasureBox', x: gWord(480), y: gWord(320), flags: 0, params: '0'.repeat(56) }] };
      const meta = { width: W, height: H, def: {}, normal: layer, hard: layer };
      S.index.stages = keep.stages.concat([Object.assign({}, keep.stages[0] || {}, { key: KEY, width: W, height: H })]);
      $('n-from').insertAdjacentHTML('beforeend', `<option value="${KEY}">${KEY}</option>`);
      const run = async (before, meanwhile, yes) => {
        await open(A); answer = yes;
        const [wait, go] = gate();
        let asking = false;
        stageCells = async () => { asking = true; await wait; return { meta, fg: new Uint32Array(n), bg: new Uint32Array(n), hit: new Uint16Array(n) }; };   // eslint-disable-line no-global-assign
        try {
          await before();
          $('btn-new').onclick();
          $('n-from').value = KEY; newFromChanged(); $('n-name').value = 'lateanswers_copy';
          $('dlg-new').querySelector('button[value=ok]').click();
          await until(() => asking);
          await meanwhile();
          $('status').textContent = '';
          go(); await until(() => /New level: a copy|was dropped|Could not/.test($('status').textContent));
        } finally { stageCells = realCells; }   // eslint-disable-line no-global-assign
      };
      const none = async () => {};
      const copied = () => S.project.name === 'lateanswers_copy' && S.project.normal.enemies.length === 1 && S.project.hard.gimmicks.length === 1;
      await run(none, none);
      ok('New from a stage, nothing done meanwhile: the copy opens, with its objects', copied() && !asked, [S.project.name, asked, $('status').textContent]);
      await run(async () => { S.project = null; S.dirty = false; }, none);
      ok('… with no level open: too', copied(), [S.project && S.project.name, $('status').textContent]);
      await run(none, async () => { await openNamed(B); });
      ok('another level opened meanwhile: it stays, the copy is dropped, said', S.project.name === B && /was dropped/.test($('status').textContent), [S.project.name, $('status').textContent]);
      await run(none, async () => edit(), false);
      ok('the open level edited meanwhile: asked; No: it stays, with the edit', asked === 1 && S.project.name === A && edited() && S.dirty, [asked, S.project.name, $('status').textContent]);
      await run(none, async () => edit(), true);
      ok('… Yes: the copy opens', asked === 1 && copied(), [asked, S.project.name]);
    });

    await part('Export chapter', async () => {
      const run = async (meanwhile) => {
        await open(A); answer = true; S.dirty = true;
        const [wait, go] = gate(), sent = [];
        let saving = false;
        window.fetch = async (u, o) => {
          u = String(u);
          if (u.startsWith('/api/chapter/export')) { sent.push(JSON.parse(o.body).name); return json({ error: 'a stand-in' }, 500); }
          if (/^\/api\/project(\?|$)/.test(u) && o && o.method === 'POST') { saving = true; await wait; }
          return realFetch(u, o);
        };
        try {
          const done = $('btn-chapter-export').onclick();
          const waited = await until(() => saving);
          await meanwhile();
          go(); await done;
          return [waited, sent, $('status').textContent];
        } finally { window.fetch = realFetch; }
      };
      let [waited, sent, said] = await run(async () => {});
      ok('Export: the level is saved first, then exported', waited && sent.length === 1 && sent[0] === A, [waited, sent, said]);
      [waited, sent, said] = await run(async () => { S.dirty = false; await openNamed(B); });
      ok('another level opened while it was saved: that one is not exported', waited && S.project.name === B && !sent.length, [sent, S.project.name]);
      ok('… and the status says to export again', /another level was opened meanwhile/.test(said), said);
    });
  } catch (err) {
    ok('exception', false, err.stack);
  } finally {
    window.fetch = realFetch; window.confirm = keep.confirm; stageCells = realCells; S.index.stages = keep.stages;   // eslint-disable-line no-global-assign
    $('n-from').querySelectorAll(`option[value="${KEY}"]`).forEach((o) => o.remove());
    $('n-from').value = '';
    S.dirty = false; S.undo = []; S.redo = []; S.histLast = null;
    try { if (keep.last === null) localStorage.removeItem('hod-last-project'); else localStorage.setItem('hod-last-project', keep.last); } catch (e) { /* private mode */ }
  }
  out.push(['created files (delete after the test)', true, [A, B, C].map((n) => n + '.json').join(', ')]);
  return out;
})();
