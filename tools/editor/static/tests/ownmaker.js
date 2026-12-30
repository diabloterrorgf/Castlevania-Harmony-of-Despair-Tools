// The Enemy Maker's "From scratch" kind and its Art tab (M4 step 2: enemies_own.js; server: enemymaker.py own_import /
// own_pack, hodlib/scratch/artpack.py). First the ops and every refusal, then the page in a hidden frame: the kind list
// (From scratch first, clone and variant under "Start from an existing enemy…"), a new own enemy and its tabs, PNG
// frames added (several at once), a non-PNG refused, the packed view (pages, rows, per-frame packed / original), the
// colour-loss warning with before / after, removing a picture, a sheet cut by the grid dialog (live overlay, empty
// cells left out, re-grid). Its test pictures go to projects/assets as zz_ownmaker_* (the same bytes each run: reused);
// the enemy it makes is deleted at the end. Run on an editor page:
//   await (await fetch('/static/tests/ownmaker.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
(async () => {
  const out = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail)]);
  const post = (p, b) => api(p, { method: 'POST', body: JSON.stringify(b) });
  const fails = async (p, b, re) => { try { await post(p, b); return false; } catch (e) { return re.test(e.message) ? true : e.message; } };
  const made = [];
  let frame = null;
  // pictures drawn here (the same pixels each run)
  const canvas = (w, h, draw) => { const c = document.createElement('canvas'); c.width = w; c.height = h; draw(c.getContext('2d'), c); return c; };
  const flat = (color) => canvas(24, 32, (x) => { x.fillStyle = color; x.fillRect(4, 2, 16, 28); x.fillStyle = '#ffffff'; x.fillRect(8, 6, 4, 4); });
  const grad = canvas(64, 24, (x) => { for (let i = 0; i < 64; i++) { x.fillStyle = `rgb(${i * 4},${80},${255 - i * 4})`; x.fillRect(i, 0, 1, 24); } });
  const sheet = canvas(54, 20, (x) => { x.fillStyle = '#20c040'; x.fillRect(3, 2, 14, 16); x.fillStyle = '#4060ff'; x.fillRect(39, 4, 12, 14); });   // (cells 16x16 at margin 2, spacing 2: cell 1 empty)
  const blank = canvas(8, 8, () => {});
  const durl = (c) => c.toDataURL('image/png');
  const asFile = (c, name) => new Promise((res) => c.toBlob((b) => res(new File([b], name, { type: 'image/png' })), 'image/png'));
  try {
    // ---- own_import
    const a = await post('/api/enemylib/own_import', { name: 'zz_ownmaker_a.png', data: durl(flat('#c03030')) });
    ok('import: a PNG frame is kept, its size and a pivot under its pixels', /^zz_ownmaker_a(_\d+)?\.png$/.test(a.name) && a.w === 24 && a.h === 32 &&
      a.frames.length === 1 && a.frames[0].pivot[0] === 12 && a.frames[0].pivot[1] === 30, a);
    const a2 = await post('/api/enemylib/own_import', { name: 'zz_ownmaker_a.png', data: durl(flat('#c03030')) });
    ok('import: the same picture again reuses it', a2.name === a.name, [a.name, a2.name]);
    const b = await post('/api/enemylib/own_import', { name: 'zz_ownmaker_a.png', data: durl(flat('#3030c0')) });
    ok('import: another picture of that name gets a name of its own', b.name !== a.name && /^zz_ownmaker_a_\d+\.png$/.test(b.name), b.name);
    const g = await post('/api/enemylib/own_import', { name: 'zz_ownmaker_grad.png', data: durl(grad) });
    const s = await post('/api/enemylib/own_import', { name: 'zz_ownmaker_sheet.png', data: durl(sheet), sheet: { cell: [16, 16], count: 3, margin: [2, 2], spacing: [2, 0] } });
    ok('import a sheet: its grid back, frames for the cells with pixels, empty cells listed', s.sheet && s.sheet.image === s.name && s.cells === 3 &&
      JSON.stringify(s.empty) === '[1]' && s.frames.map((f) => f.src).join() === '0,2' && s.sheet.columns === null, s);
    const rg = await post('/api/enemylib/own_import', { name: s.name, sheet: { cell: [16, 16], count: 1, margin: [2, 2], spacing: [2, 0] } });
    ok('re-grid a sheet already there (no data)', rg.name === s.name && rg.frames.length === 1 && rg.cells === 1, rg);
    const png = durl(flat('#000'));
    const refusals = [
      ['a path as the name', { name: '../zz_evil.png', data: png }, /plain file name/],
      ['a Windows path as the name', { name: '..\\zz_evil.png', data: png }, /plain file name/],
      ['an absolute path', { name: 'C:/zz_evil.png', data: png }, /plain file name/],
      ['a name with ".."', { name: 'zz..png', data: png }, /plain file name/],
      ['no name', { data: png }, /plain file name/],
      ['a name of other characters', { name: 'zz<evil>.png', data: png }, /picture names/],
      ['a .jpg name', { name: 'zz_x.jpg', data: png }, /picture names/],
      ['a JPEG / other file sent as data', { name: 'zz_x.png', data: 'data:image/png;base64,' + btoa('GIF89a this is no png') }, /not a PNG/],
      ['not a data URL', { name: 'zz_x.png', data: 'hello' }, /data URL/],
      ['a damaged PNG', { name: 'zz_x.png', data: 'data:image/png;base64,' + btoa('\x89PNG\r\n\x1a\n' + 'garbage'.repeat(10)) }, /cannot be read/],
      ['a picture over 4096 px', { name: 'zz_x.png', data: durl(canvas(4097, 1, (x) => { x.fillRect(0, 0, 1, 1); })) }, /4096 pixels a side/],
      ['an empty picture', { name: 'zz_x.png', data: durl(blank) }, /empty/],
      ['a grid whose cells are all empty', { name: 'zz_x.png', data: durl(sheet), sheet: { cell: [2, 2], count: 1, margin: [0, 0], spacing: [0, 0] } }, /every cell/],
      ['a sheet too small for the count', { name: 'zz_x.png', data: durl(sheet), sheet: { cell: [16, 16], count: 9 } }, /holds 3 cells/],
      ['a zero cell size', { name: 'zz_x.png', data: durl(sheet), sheet: { cell: [0, 16], count: 1 } }, /cell size/],
      ['a negative margin', { name: 'zz_x.png', data: durl(sheet), sheet: { cell: [16, 16], count: 1, margin: [-1, 0] } }, /margin/],
      ['a damaged grid', { name: 'zz_x.png', data: durl(sheet), sheet: 'all of it' }, /grid/],
      ['re-grid of a picture that is not there', { name: 'zz_ownmaker_nothere.png', sheet: { cell: [16, 16], count: 1 } }, /not in projects\/assets/],
      ['no picture and no grid', { name: 'zz_x.png' }, /no picture/],
    ];
    for (const [what, body, re] of refusals) ok('import refuses ' + what, await fails('/api/enemylib/own_import', body, re));
    const big = 'data:image/png;base64,' + btoa('\x89PNG\r\n\x1a\n\0') + 'A'.repeat(Math.ceil(17 * 1048576 / 3) * 4);
    ok('import refuses a file over 16 MB', await fails('/api/enemylib/own_import', { name: 'zz_x.png', data: big }, /larger than 16 MB/));
    const st = await api('/api/enemylib');
    ok('no refused picture was kept', !(await fetch('/assets/zz_x.png')).ok && !(await fetch('/assets/zz_evil.png')).ok);

    // ---- own_pack
    const own = (await post('/api/enemylib/new', { base: 'own', kind: 'own' })).enemy.own;
    const withFrames = Object.assign({}, own, { images: [a.name, g.name, a.name], frames: [{ src: 0, pivot: a.frames[0].pivot }, { src: 1, pivot: g.frames[0].pivot }, { src: 2, pivot: [0, 0] }] });
    const pk = await post('/api/enemylib/own_pack', { enemy: { name: 'T', own: withFrames } });
    ok('pack: one page, palette rows of 16, a packed and an original picture per frame', pk.pages.length === 1 && /^data:image\/png;base64,/.test(pk.pages[0]) &&
      Object.values(pk.rows).every((r) => r.length === 16 && r.every((c) => /^#[0-9a-f]{6}$/.test(c))) && pk.frames.length === 3 &&
      pk.frames.every((f) => /^data:image\/png/.test(f.packed) && /^data:image\/png/.test(f.original)), { pages: pk.pages.length, rows: Object.keys(pk.rows) });
    ok('pack: frame 0 sits on its pivot (packed and original at the same spot)', JSON.stringify(pk.frames[0].packed_at) === JSON.stringify(pk.frames[0].original_at) &&
      pk.frames[0].packed_at[0] === -8 && pk.frames[0].packed_at[1] === -28, pk.frames[0].packed_at);
    ok('pack: the 64-colour frame is reported (reduced to 15), only it', pk.reduced.length === 1 && pk.reduced[0].frame === 1 && pk.reduced[0].colours === 64 &&
      pk.reduced[0].kept === 15 && pk.warnings.length === 1 && /frame 1 had more than 15 colours \(64\)/.test(pk.warnings[0]) && pk.frames[1].lost.length === 1 && !pk.frames[0].lost.length, pk.warnings);
    ok('pack: a repeated picture is kept once', pk.unique < pk.parts, [pk.parts, pk.unique]);
    const pe = await post('/api/enemylib/own_pack', { enemy: { name: 'T', own } });
    ok('pack of an enemy with no frames: empty, no error', pe.frames.length === 0 && pe.pages.length === 0, pe);
    const ps = await post('/api/enemylib/own_pack', { enemy: { name: 'T', own: Object.assign({}, own, { images: [], sheet: s.sheet, frames: [{ src: 0, pivot: [8, 16] }, { src: 2, pivot: [8, 16] }] }) } });
    ok('pack of a sheet', ps.frames.length === 2 && !ps.warnings.length, ps.warnings);
    ok('pack refuses a missing picture', await fails('/api/enemylib/own_pack', { enemy: { own: Object.assign({}, own, { images: ['zz_ownmaker_nothere.png'], frames: [{ src: 0, pivot: [0, 0] }] }) } }, /is missing/));
    ok('pack refuses a picture path', await fails('/api/enemylib/own_pack', { enemy: { own: Object.assign({}, own, { images: ['../x.png'], frames: [{ src: 0, pivot: [0, 0] }] }) } }, /picture name/));
    ok('pack refuses a frame on an empty cell', await fails('/api/enemylib/own_pack', { enemy: { own: Object.assign({}, own, { images: [], sheet: s.sheet, frames: [{ src: 1, pivot: [0, 0] }] }) } }, /empty/));
    ok('pack refuses damaged data', await fails('/api/enemylib/own_pack', { enemy: { own: { v: 1 } } }, /./));
    ok('pack refuses newer data', await fails('/api/enemylib/own_pack', { enemy: { own: Object.assign({}, own, { v: 9 }) } }, /newer tools/));
    ok('pack refuses no enemy', await fails('/api/enemylib/own_pack', {}, /no enemy/));

    // ---- the page
    frame = document.createElement('iframe');
    frame.style.cssText = 'position:fixed;left:-3000px;top:0;width:1500px;height:1000px';
    frame.src = '/enemies';
    document.body.appendChild(frame);
    const w = await new Promise((res, rej) => {
      const t0 = Date.now();
      const tick = () => { try { if (frame.contentWindow.scratchRender && frame.contentWindow.eval('S.lib && true')) return res(frame.contentWindow); } catch (e) { /* loading */ }
        if (Date.now() - t0 > 20000) rej(new Error('the Enemy Maker page did not load')); else setTimeout(tick, 100); };
      tick();
    });
    const d = w.document, $ = (id) => d.getElementById(id), PS = w.eval('S'), O = w.eval('OWN');
    const vis = (id) => !$(id).classList.contains('hidden') && !$(id).closest('.hidden');
    const until = async (fn, ms = 15000) => { const t0 = Date.now(); while (Date.now() - t0 < ms) { try { if (fn()) return true; } catch (e) { /* not yet */ } await new Promise((r) => setTimeout(r, 100)); } return false; };
    w.confirm = () => true;
    const kind = $('em-kind');
    ok('kind list: From scratch first, then clone and variant under "Start from an existing enemy…"', kind.options[0].value === 'own' && kind.options[0].text === 'From scratch' &&
      kind.querySelector('optgroup') && /Start from an existing enemy/.test(kind.querySelector('optgroup').label) &&
      [...kind.querySelector('optgroup').children].map((o) => o.value).join() === 'clone,variant' && kind.value === 'own', [...kind.options].map((o) => o.value));
    ok('From scratch hides the base menu', !vis('em-base-l'));
    kind.value = 'clone'; kind.dispatchEvent(new w.Event('change'));
    ok('clone shows the base menu', vis('em-base-l'));
    kind.value = 'own'; kind.dispatchEvent(new w.Event('change'));
    $('em-new').click();
    ok('New enemy (from scratch) makes one and shows its tabs', await until(() => PS.cur && PS.cur.kind === 'own' && vis('em-own')), PS.cur && PS.cur.kind);
    made.push(PS.cur.id);
    ok('its tabs: Art on, Frames / Animations / Behaviour open (M4 step 4); the base\'s Look and AI panels hidden', $('own-tabs').querySelector('.on').dataset.tab === 'art' &&
      !$('own-tabs').querySelectorAll('button:disabled').length && !vis('em-look') && !vis('ai-sec') && !vis('f-grav-sec'));
    ok('shared parts stay: stats, bestiary, Save / Export / Delete; Build modules and Test in game shown (M4 step 4)', vis('f-stats') && vis('f-bestiary') && vis('em-save') && vis('em-export') &&
      vis('em-delete') && vis('em-build') && vis('em-test') && /made from scratch/.test($('f-base').textContent) && $('f-kind').textContent === 'from scratch');
    ok('the list tags it "from scratch"', /from scratch/.test(d.querySelector(`#em-list li[data-id="${PS.cur.id}"]`).textContent));
    ok('no pictures yet: a hint, no pack', /Add PNG frames/.test($('own-pics').textContent) && !$('own-pages').children.length);
    // a file that is not a PNG
    const txt = new File(['hello'], 'notes.txt', { type: 'text/plain' });
    await w.ownAddFiles([txt]);
    ok('a file that is not a PNG is refused, nothing added', /not/.test($('status').textContent) && $('status').classList.contains('err') && PS.cur.own.frames.length === 0, $('status').textContent);
    // several PNG frames at once
    await w.ownAddFiles([await asFile(flat('#c03030'), 'zz_ownmaker_a.png'), await asFile(grad, 'zz_ownmaker_grad.png'), await asFile(flat('#3030c0'), 'zz ownmaker/b?.png')]);
    ok('three PNG frames added at once: pictures, frames with pivots and names, unsaved', PS.cur.own.images.length === 3 && PS.cur.own.frames.length === 3 &&
      PS.cur.own.frames.every((f, i) => f.src === i && f.pivot.length === 2) && PS.cur.own.frames[1].name === 'zz_ownmaker_gra' && PS.dirty &&
      d.querySelectorAll('#own-pics .own-pic').length === 3 && /^zz_ownmaker_b_\.png$|^zz_ownmaker_b__\d+\.png$|^zz ownmaker_b_/.test(PS.cur.own.images[2]), PS.cur.own.images);
    ok('the packed view: pages, palette rows, a frame menu', await until(() => $('own-pages').children.length >= 1 && $('own-rows').children.length >= 2 && $('own-frame').options.length === 3),
      $('own-pack-note').textContent);
    ok('pack note in words', /3 frames: \d+ parts, \d+ kept once, on 1 page, \d+ palette rows/.test($('own-pack-note').textContent), $('own-pack-note').textContent);
    ok('colour-loss warning: the gradient frame, in words', vis('own-warn') && /frame 1 had more than 15 colours \(64\)/.test($('own-warn').textContent) &&
      /\(colours reduced\)/.test($('own-frame').options[1].text) && !/\(colours reduced\)/.test($('own-frame').options[0].text), $('own-warn').textContent);
    // before / after
    ok('frame 0 (no loss): no before / after', await until(() => $('own-cv').width > 20 && !vis('own-ba')));
    $('own-warn').querySelector('li').click();
    ok('picking the warning shows that frame with before / after', await until(() => O.frame === 1 && vis('own-ba') && $('own-before').width > 0 && $('own-after').width === $('own-before').width));
    const pix = (id) => Array.from($(id).getContext('2d').getImageData(0, 0, $(id).width, $(id).height).data);
    const before = pix('own-before'), after = pix('own-after');
    ok('before and after differ (colours changed), same size', before.length === after.length && before.some((v, i) => v !== after[i]));
    // packed / original toggle
    const packedPx = pix('own-cv');
    $('own-view').querySelector('[data-v="original"]').click();
    ok('Original shows the picture as drawn (different pixels where colours were reduced)', await until(() => O.view === 'original' && pix('own-cv').some((v, i) => v !== packedPx[i])));
    $('own-view').querySelector('[data-v="packed"]').click();
    ok('Packed again', await until(() => O.view === 'packed' && pix('own-cv').every((v, i) => v === packedPx[i])));
    // remove a picture: frames and animation keys follow
    w.eval('edit((x) => { x.own.anims = [{ name: "idle", keys: [[0, 10], [1, 10], [2, 10]], loop: true }]; })');
    d.querySelector('#own-pics [data-own-del="1"]').click();
    ok('removing picture 1: its frame goes, later frames move down, animation keys follow', PS.cur.own.images.length === 2 && PS.cur.own.frames.length === 2 &&
      PS.cur.own.frames[1].src === 1 && JSON.stringify(PS.cur.own.anims[0].keys) === '[[0,10],[1,10]]', [PS.cur.own.frames, PS.cur.own.anims]);
    ok('no colour warning without the gradient', await until(() => $('own-frame').options.length === 2 && !vis('own-warn')));
    // save it
    $('em-save').click();
    ok('Save keeps the pictures and frames', await until(() => !PS.dirty && (PS.lib.enemies.find((e) => e.id === made[0]) || { own: { frames: [] } }).own.frames.length === 2), $('status').textContent);
    // a sheet through the grid dialog
    await w.gridOpen(durl(sheet), 'zz_ownmaker_sheet.png', durl(sheet), null);
    ok('the grid dialog opens with a guess and a live overlay', $('own-grid-dlg').open && +$('g-ch').value === 20 && $('g-cv').width > 0, [$('g-cw').value, $('g-ch').value, $('g-count').value]);
    const set = (id, v) => { $(id).value = v; $(id).dispatchEvent(new w.Event('input')); };
    set('g-cw', 16); set('g-ch', 16); set('g-mx', 2); set('g-my', 2); set('g-sx', 2); set('g-sy', 0); set('g-count', 9);
    ok('a count the sheet can\'t hold: said, Use disabled', /holds 3 cells/.test($('g-note').textContent) && $('g-ok').disabled, $('g-note').textContent);
    set('g-count', 3);
    ok('the overlay counts frames and names the empty cell', /2 frames \(3 a row\); empty cells left out: 1/.test($('g-note').textContent) && !$('g-ok').disabled, $('g-note').textContent);
    const ov = pix('g-cv');
    set('g-mx', 0);
    ok('the overlay follows the fields at once', pix('g-cv').some((v, i) => v !== ov[i]));
    set('g-mx', 2);
    set('g-cw', 0);
    ok('a bad cell size: said, Use disabled', $('g-ok').disabled && /whole numbers/.test($('g-note').textContent));
    set('g-cw', 16);
    $('g-ok').click();
    ok('Use these frames: the sheet replaces the pictures, frames for cells 0 and 2', await until(() => PS.cur.own.sheet && !$('own-grid-dlg').open) &&
      !PS.cur.own.images && PS.cur.own.frames.map((f) => f.src).join() === '0,2' && PS.cur.own.sheet.count === 3 && JSON.stringify(PS.cur.own.anims[0].keys) === '[]', PS.cur.own);
    ok('the sheet shows with Edit grid…; packed: 2 frames', vis('own-regrid') && d.querySelectorAll('#own-pics .own-pic.sheet').length === 1 &&
      await until(() => $('own-frame').options.length === 2), $('own-pack-note').textContent);
    w.eval('edit((x) => { x.own.frames[1].pivot = [3, 4]; })');
    $('own-regrid').click();
    ok('Edit grid… opens with the sheet\'s grid', await until(() => $('own-grid-dlg').open && +$('g-count').value === 3 && +$('g-mx').value === 2));
    set('g-cols', 2);
    ok('columns: 2 a row leaves room for 2 cells only', /holds 2 cells/.test($('g-note').textContent) && $('g-ok').disabled, $('g-note').textContent);
    set('g-count', 2);
    ok('2 columns, 2 cells: 1 frame, cell 1 empty', /1 frame \(2 a row\); empty cells left out: 1/.test($('g-note').textContent), $('g-note').textContent);
    set('g-count', 3); set('g-cols', '');
    $('g-ok').click();
    ok('re-grid keeps a frame on a cell still there (its pivot)', await until(() => !$('own-grid-dlg').open) && PS.cur.own.frames[1].src === 2 && JSON.stringify(PS.cur.own.frames[1].pivot) === '[3,4]', PS.cur.own.frames);
    $('em-save').click();
    ok('Save keeps the sheet', await until(() => !PS.dirty && (PS.lib.enemies.find((e) => e.id === made[0]) || { own: {} }).own.sheet), $('status').textContent);
    // ROM frames stay when a sheet or pictures come or go (page only: nothing of it is saved)
    const keepOwn = JSON.stringify(PS.cur.own), sheetR = { sheet: JSON.parse(keepOwn).sheet, frames: [{ src: 0, pivot: [8, 16] }], empty: [] };
    const romOwn = (more) => Object.assign(JSON.parse(keepOwn), { rom: { game: 'x' }, frames: [0, 1, 2].map((i) => ({ rom: { src: 'a', frame: i }, palette: 0, pivot: [0, 0], boxes: [] })),
      anims: [{ name: 'a', keys: [[0, 4], [2, 6]], loop: true }] }, more);
    const romLeft = () => PS.cur.own.frames.filter((f) => f.rom).length + ' ' + JSON.stringify(PS.cur.own.anims[0].keys);
    PS.cur.own = romOwn({});
    w.ownRemoveSheet();
    ok('a sheet no longer used is removed: the ROM frames and their animation keys stay', !PS.cur.own.sheet && romLeft() === '3 [[0,4],[2,6]]', romLeft());
    PS.cur.own = romOwn({ sheet: undefined, images: [] });
    w.ownApplySheet(sheetR);
    ok('a sheet added to ROM frames: its frame first, the keys follow the ROM frames', PS.cur.own.frames.length === 4 && romLeft() === '3 [[1,4],[3,6]]', romLeft());
    PS.cur.own = romOwn({});
    await w.ownAddFiles([await asFile(flat('#c03030'), 'zz_ownmaker_a.png')]);
    ok('pictures instead of the sheet: the ROM frames stay too', PS.cur.own.frames.length === 4 && romLeft() === '3 [[0,4],[2,6]]', romLeft());
    PS.cur.own = JSON.parse(keepOwn); PS.dirty = false;
    // pictures chosen for this enemy, another one picked while they upload
    const n2 = (await post('/api/enemylib/new', { base: 'own', kind: 'own' })).enemy;
    const second = (await post('/api/enemylib/save', { enemy: Object.assign(n2, { name: 'T Second' }) })).enemy;
    made.push(second.id);
    await w.loadLib(); await w.select(made[0]);
    const realFetch = w.fetch.bind(w);
    w.fetch = async (u, o) => { if (/own_import/.test(String(u))) await new Promise((r) => setTimeout(r, 400)); return realFetch(u, o); };
    const adding = w.ownAddFiles([await asFile(flat('#c03030'), 'zz_ownmaker_a.png'), await asFile(flat('#3030c0'), 'zz_ownmaker_a.png')]);
    await new Promise((r) => setTimeout(r, 100));
    await w.select(second.id); await adding;
    w.fetch = realFetch;
    ok('pictures for the enemy left meanwhile are not given to the next', PS.cur.id === second.id && !PS.cur.own.frames.length && !PS.dirty && /not added to/.test($('status').textContent), [PS.cur.own.frames.length, $('status').textContent]);
    await w.select(made[0]);
    // switching to another enemy kind hides the tabs
    const other = PS.lib.enemies.find((e) => e.kind !== 'own' && !e.error);
    if (other) {
      await w.select(other.id);
      ok('another kind of enemy: own tabs hidden, its Look back', !vis('em-own') && vis('em-look') && !d.querySelector('.em-main').classList.contains('own'));
      await w.select(made[0]);
    }
    ok('back to it: tabs again', vis('em-own') && d.querySelector('.em-main').classList.contains('own'));
  } catch (e) {
    ok('no exception', false, e.stack || String(e));
  } finally {
    if (frame) frame.remove();
    for (const id of made) await post('/api/enemylib/delete', { id }).catch(() => {});
  }
  ok('cleaned up', !(await api('/api/enemylib')).enemies.some((e) => made.includes(e.id)));
  return out;
})();
