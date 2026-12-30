// Crash drafts of levels too large for the browser's storage (T-le-big-level-crash-draft): the editor's server keeps them
// (hodlib/drafts.py, work/drafts). Run on a freshly loaded editor page:
//   await (await fetch('/static/tests/bigdraft.js', { cache: 'no-store' })).text().then((t) => (0, eval)(t))
// Works on unsaved throwaway levels "big_draft_test"; the drafts it makes are dropped, others are left alone.
(async () => {
  const out = [];
  const ok = (step, cond, detail = '') => out.push([step, !!cond, typeof detail === 'string' ? detail : JSON.stringify(detail)]);
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const eq = (a, b) => { if (a.length !== b.length) return false; for (let i = 0; i < a.length; i++) if (a[i] !== b[i]) return false; return true; };
  for (let k = 0; k < 200 && !S.ready; k++) await sleep(100);
  const keep = { confirm: window.confirm, fetch: window.fetch.bind(window) }, mine = new Set(), asked = [];
  const onServer = async () => (await (await keep.fetch('/api/drafts', { cache: 'no-store' })).json()).drafts.filter((d) => [...mine].some((k) => d.key === k || d.key.startsWith(k + '@')));
  // (as at the next start: only this suite's drafts count)
  const restart = async () => { S.draftOf = S.draftFrom = S.draftSent = S.draftOffer = null; S.dirty = false; S.serverDrafts = new Map((await onServer()).map((d) => [d.key, d])); draftOffer(); await S.draftMoving; };
  const make = async (w, h) => {
    S.dirty = false;
    await openProject(newProject({ name: 'big_draft_test', title: 'Big', width: w, height: h }));
    const p = S.project; mine.add(draftKey(p));
    for (let i = 0; i < p.fg.length; i += 3) p.fg[i] = (1 << 24) | (i % 5000);
    for (let i = 0; i < 40000; i++) p.bg[i] = ((1 << 24) | 0x800000 | 7) >>> 0;
    p.fg[p.fg.length - 1] = 0xFFFFFFFF; p.hit[p.hit.length - 1] = (60000 << 8) | 3;
    return p;
  };
  const locals = draftKeys().map((k) => [k, localStorageGet(k)]);
  try {
    window.confirm = (t) => { asked.push(t); return true; };
    document.querySelectorAll('dialog[open]').forEach((d) => d.close());
    for (const [k] of locals) localStorageRemove(k);
    let p = await make(1001, 707);   // (no whole number of blocks)
    ok('a level that isn\'t changed keeps no draft', !(await draftTick()) && !(await onServer()).length);
    snapshot(); p.title = 'Changed ü'; place().players[0][0] = 4242;
    const key = draftKey(p), want = { fg: p.fg.slice(), bg: p.bg.slice(), hit: p.hit.slice(), players: JSON.stringify(p.normal.players) };
    // (an edit while the cells are being taken, first and last block: all of it is in the draft, never a half)
    // (between two pieces: the piece takes longer than one may, so the draft pauses right after it and looks for edits)
    const part = window.histPart; let parts = 0;
    const between = (what) => (...a) => {
      if (++parts === 2) { what(); for (const t = performance.now(); performance.now() - t < 20;); }
      return part(...a);
    };
    window.histPart = between(() => { snapshot(); for (const i of [5, p.fg.length - 2]) p.fg[i] = want.fg[i] = 12345; });
    const steps = S.undo.length, kept = await draftTick();
    window.histPart = part;
    ok('a large level: the server keeps its changes', kept && (await onServer()).length === 1 && S.draftOf === key && S.undo.length === steps + 1, await onServer());
    ok('… taken in pieces, again after the edit meanwhile', parts > 2 && S.draftSent.fg[0][5] === 12345 && [].concat(S.draftSent.fg).pop()[(1001 % 32) * (707 % 32) - 2] === 12345, parts);
    ok('… the undo step after it shares its blocks', histTake().fg === S.draftSent.fg);
    drag = { paint: true };
    const stroke = draftTick(); await sleep(100);
    const waiting = S.draftJob && S.draftSent.time === undefined && parts; p.fg[5] = 777; drag = null;
    ok('a stroke that is being painted is waited for', waiting && await stroke && S.draftSent.fg[0][5] === 777);
    ok('… nothing of it in the browser\'s storage', !localStorageGet(key));
    let posts = 0;
    window.fetch = (u, o) => { if (u === '/api/draft') posts++; return keep.fetch(u, o); };
    p.fg[5] = want.fg[5];
    await draftTick(); const first = posts; await draftTick();
    ok('… not sent again while nothing changes', posts === first && first <= 1, posts);
    draftOffer(); ok('… nor offered to the page that writes it', !S.draftOffer);
    await restart();
    ok('after a crash it is offered, moved to a key of its own', S.draftOffer && S.draftOffer.key.startsWith(key + '@') && /big_draft_test/.test($('draft-text').textContent) &&
       !$('draft-bar').classList.contains('hidden') && (await onServer()).map((d) => d.key).join() === S.draftOffer.key, await onServer());
    await make(64, 64); mine.add(key);
    S.dirty = false;
    $('draft-restore').click();
    for (let k = 0; k < 100 && !(S.project.width === 1001 && !S.draftFrom && !S.draftJob); k++) await sleep(50);
    p = S.project;
    ok('Restore gives the level as it was kept', p.width === 1001 && p.height === 707 && ['fg', 'bg', 'hit'].every((k) => p[k] instanceof Uint32Array && eq(p[k], want[k])) &&
       p.title === 'Changed ü' && JSON.stringify(p.normal.players) === want.players && S.dirty, [p.width, p.title]);
    const now = await onServer();
    ok('… and it is kept on under the level\'s own key only', now.length === 1 && now[0].key === key, now);

    // a save (draftClear) while one is on its way
    snapshot(); p.fg.fill(77);
    parts = 0; window.histPart = between(() => { S.dirty = false; draftClear(); });
    const late = await draftTick();
    window.histPart = part;
    ok('a save stops the one on its way', !late && parts >= 2, parts);
    await sleep(400);
    ok('… and removes what was kept', !(await onServer()).length && !S.draftOf, await onServer());
    S.dirty = true; ok('… the next change is kept again', await draftTick() && (await onServer()).length === 1);
    S.dirty = false; await draftTick(); await sleep(300);
    ok('a clean level drops the draft it wrote', !(await onServer()).length);
    S.dirty = true; await draftTick(); confirmDiscard(); await sleep(300);
    ok('changes you agree to discard are dropped', !(await onServer()).length);

    S.dirty = true; await draftTick(); await restart();
    $('draft-discard').click(); await sleep(300);
    ok('Discard removes the offered one', !(await onServer()).length && !S.draftOffer && $('draft-bar').classList.contains('hidden'), asked.slice(-1));

    // files put aside after earlier crashes: a save leaves the newest of this level, and every other level's
    S.dirty = true; await draftTick();
    const aside = [key + '@1000000000001', key + '@1000000000002', key + 'x@1000000000003'], other = key + 'x'; mine.add(other);
    for (const k of aside) {
      await api('/api/draft/move', { method: 'POST', body: JSON.stringify({ key, to: k }) });
      S.serverDrafts.set(k, { key: k, name: 'x', id: 'x', time: +k.split('@')[1] }); S.draftSent = null; await draftTick();
    }
    S.dirty = false; draftClear(); await sleep(300);
    ok('a save removes this level\'s older files, never another level\'s', (await onServer()).map((d) => d.key).sort().join() === [aside[1], aside[2]].sort().join(), await onServer());
    for (const k of aside) draftDrop(k);
    await sleep(300);

    // an old one, and one that can't be read
    S.dirty = true; await draftTick();
    S.serverDrafts.get(key).time = Date.now() - 15 * 864e5; S.draftOf = null; draftOffer(); await sleep(300);
    ok('two weeks old: let go', !S.draftOffer && !(await onServer()).length);
    S.dirty = true; await draftTick(); await restart();
    window.fetch = (u, o) => (String(u).startsWith('/api/draft?') ? Promise.resolve(new Response(new Uint8Array(40))) : keep.fetch(u, o));
    const before = S.project;
    $('draft-restore').click(); await sleep(300);
    ok('a damaged one: said, the open level and the offer stay', S.project === before && S.draftOffer && /can't be read/.test($('status').textContent), $('status').textContent);
    window.fetch = keep.fetch; $('draft-discard').click(); await sleep(300);

    // without the server
    window.fetch = (u, o) => (u === '/api/draft' ? Promise.reject(new TypeError('Failed to fetch')) : keep.fetch(u, o));
    S.dirty = true; status('');
    const no = await draftTick(), said = $('status').textContent; status(''); await draftTick();
    ok('without the server: said once that nothing is kept', !no && /can't be kept/.test(said) && !$('status').textContent, said);
    window.fetch = keep.fetch;
    ok('… and kept again once it answers', await draftTick() && !S.draftWarned);

    // small levels as before; the server only when the browser has no room
    S.dirty = false; await draftTick();
    const small = await make(128, 96);
    S.dirty = true; posts = 0;
    window.fetch = (u, o) => { if (/^\/api\/draft/.test(u)) posts++; return keep.fetch(u, o); };
    ok('a small level is kept in the browser, the server is not asked', await draftTick() && draftRead(draftKey(small)) && !posts, posts);
    const set = Storage.prototype.setItem;
    Storage.prototype.setItem = () => { throw new DOMException('full', 'QuotaExceededError'); };
    try { ok('… with no room there, the server keeps it', await draftTick() && (await onServer()).length === 1 && !draftRead(draftKey(small))); } finally { Storage.prototype.setItem = set; }
    await draftTick(); await sleep(300);
    ok('… and back in the browser once there is room', !!draftRead(draftKey(small)) && !(await onServer()).length);
    S.dirty = false; await draftTick();
  } catch (err) {
    ok('exception', false, err.stack);
  } finally {
    window.fetch = keep.fetch; window.confirm = keep.confirm; drag = null;
    S.dirty = false; S.draftOf = S.draftFrom = S.draftOffer = null; $('draft-bar').classList.add('hidden');
    for (const d of await onServer()) { S.serverDrafts.set(d.key, d); draftDrop(d.key); }
    for (const k of mine) localStorageRemove(k);
    for (const [k, v] of locals) localStorageSet(k, v);
    await sleep(300);
    ok('nothing of the suite is left', !(await onServer()).length);
  }
  return out;
})();
