// Online on the OpenHoD fork (F7; tools/modloader/forkonline.py, docs/research/F7_ONLINE.md §8-9).
// When the game in Settings is OpenHoD, Online… opens this window; for any other game loader.js says that it needs OpenHoD:
// open a room (by room code, over Steam or by direct code, in this order) or join one with whatever the host sent, name, port and
// router choice, for one start, then
// "Start the game online". While the game runs, its live link (the pipe) shows the codes to copy, the players and the
// game's notices. The words are those of the game's own Online page (src/hod/texts.inc kOl*: room number, direct code,
// Open router port). Uses loader.js's $, esc, refresh, status.
(() => {
  const dlg = $('dlg-forkonline'), btn = $('btn-online');
  if (!dlg || !btn) return;
  const FO = { timer: null, busy: false, err: '', last: null, filled: {}, shareBusy: false, codes: {}, show: false, tab: 'host' };
  const needsOpenHoD = btn.onclick;   // (loader.js)
  const call = async (path, body) => {
    const r = await fetch(path, { method: 'POST', headers: { 'X-HoD-Loader': '1', 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}) });
    const j = await r.json().catch(() => ({ error: 'HTTP ' + r.status }));
    msRuntime.saw(j.error);
    return j;
  };
  const way = () => (dlg.querySelector('input[name="fo-way"]:checked') || {}).value || '';
  // Which of the three was pasted (forkonline.py kind_of): '' when it is none of them.
  const kindOf = (t) => { const s = t.replace(/\s/g, ''); return /[#:.]/.test(s) ? 'ip' : /^\d{15,20}$/.test(s) ? 'steam' : /^[0-9A-Za-z]{12}$/.test(s.replace(/[-\u2010-\u2014]/g, '')) ? 'code' : ''; };
  const mode = () => { const w = FO.tab === 'join' ? kindOf($('fo-join').value) : way(); return w ? w + '-' + FO.tab : ''; };
  const KINDS = { code: ['A room code. No player sees another\'s IP.', 'ok'], steam: ['A Steam room number. Steam has to be running.', 'ok'],
    ip: ['A direct code. The host will see your IP.', 'warn'] };
  // The words of the room server and the game (OPENHOD_ROOM_CODE_INTERFACE.md section 6), as the player reads them; '' for one whose
  // sentence the game itself sends. ELSE: those after which another way helps.
  const day = (u) => new Date(u * 1000).toLocaleDateString(undefined, { day: 'numeric', month: 'long' });
  const clock = (u) => new Date(u * 1000).toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' });
  const DOWN = 'Room codes don\'t work right now.', NOROOM = 'There is no room with this code. Ask the host for a new one.';
  const WORDS = { not_ready: 'Room codes are not ready yet.', unreachable: DOWN, down: DOWN, too_old: 'Room codes need a newer OpenHoD.',
    no_room: NOROOM, wrong_key: NOROOM, door_closed: 'The host\'s room takes nobody right now. Try again in a minute.', full: 'The room is full.', room_over: 'The host closed the room.',
    replaced: 'You joined again from another start.', relay_unreachable: 'Your network blocks this kind of connection.' };
  const ELSE = ['not_ready', 'unreachable', 'down', 'limit', 'too_old', 'relay_unreachable'];
  const wordText = (c) => (c.word === 'slow_down' ? 'Too many tries. ' + (c.until ? `Try again after ${clock(c.until)}.` : 'Wait some minutes.') : c.word === 'limit' ? (c.until ? `Room codes don't work until ${c.until - Date.now() / 1000 < 86400 ? clock(c.until) : day(c.until)}.` : DOWN) : WORDS[c.word] || '');
  function showFields() {
    const m = FO.running ? '' : mode();   // (a running game's choice is made)
    const codes = (FO.last || {}).codes, join = FO.tab === 'join', w = m.split('-')[0];   // (codes null: a build without them)
    for (const t of ['host', 'join']) { $('fo-tab-' + t).classList.toggle('on', FO.tab === t); $('fo-tab-' + t).setAttribute('aria-selected', String(FO.tab === t)); }
    $('fo-tabs').classList.toggle('hidden', !!FO.running);
    $('fo-modes').classList.toggle('hidden', !!FO.running || join);
    $('fo-join-row').classList.toggle('hidden', !!FO.running || !join);
    const typed = $('fo-join').value.trim(), kind = join ? kindOf(typed) : '';
    const never = !codes || codes.word === 'not_ready' || codes.word === 'too_old';   // (no server yet, or this OpenHoD has no room codes: nothing to choose)
    const old = kind === 'code' && never;
    $('fo-kind').textContent = !typed ? '' : old ? (codes && codes.word === 'not_ready' ? 'A room code. Room codes are not ready yet.' : 'A room code, which this version of OpenHoD can\'t use: update OpenHoD first.') : kind ? KINDS[kind][0] : 'This is none of the three. Copy the whole code again.';
    $('fo-kind').className = 'small ' + (!typed ? 'muted' : old || !kind ? 'warn' : KINDS[kind][1] === 'warn' ? 'warn' : 'muted');
    // Said before the start, with the other ways in their order; which one is the player's to choose (never by itself: Direct shows the IP)
    const down = !FO.running && !never && !!codes.word, stuck = down && w === 'code' && !join;   // (the answer is about new rooms: one that is open may still take a player, and the game says if not)
    $('fo-way-code').classList.toggle('off', down || never);
    $('fo-way-code').querySelector('input').disabled = never;
    $('fo-code-soon').classList.toggle('hidden', !never);
    $('fo-code-soon').textContent = codes && codes.word === 'not_ready' ? 'not ready yet' : 'needs a newer OpenHoD';
    $('fo-down').classList.toggle('hidden', !stuck);
    if (stuck) {
      $('fo-down-what').textContent = wordText(codes);
      $('fo-down-do').textContent = 'You can open a room another way:';
    }
    $('fo-nofiles').classList.toggle('hidden', !(w === 'code' && !stuck));
    const ipj = m === 'steam-host' && $('fo-ipj').checked;   // (a Steam host that also takes IP joiners: port, router)
    $('fo-ipj-row').classList.toggle('hidden', m !== 'steam-host');
    $('fo-lobby-row').classList.toggle('hidden', m !== 'steam-host');
    const kept = m.startsWith('steam-') && ((FO.last || {}).settings || {}).name_from !== undefined;   // (a build with the Online page's settings)
    const own = m.startsWith('ip-') || m.startsWith('code-') || (kept && $('fo-name-from').value === 'own');
    $('fo-steam-row').classList.toggle('hidden', !kept);
    $('fo-ip-row').classList.toggle('hidden', !(own || ipj));
    $('fo-name-label').classList.toggle('hidden', !own);
    $('fo-port').parentElement.classList.toggle('hidden', !(m.startsWith('ip-') || ipj));
    $('fo-upnp').parentElement.classList.toggle('hidden', !(m === 'ip-host' || ipj) || !!(FO.last && FO.last.router === false));   // (a joiner opens no port)
    const st = (FO.last || {}).steam;   // (null where it can't be told: Linux)
    $('fo-steam').classList.toggle('hidden', !(m.startsWith('steam-') && st && !(st.running && st.signed_in)));
    $('fo-steam').textContent = !st ? '' : !st.running ? 'Steam is not running: start Steam and sign in first, or the game starts offline.' : 'Steam runs, but nobody is signed in: sign in first, or the game starts offline.';
    $('fo-start').disabled = !m || FO.busy || stuck || old || (never && w === 'code');
  }
  const STARS = '********';
  function showCodes() {
    $('fo-join-show').textContent = FO.show ? FO.codes.join : STARS;
    $('fo-code-show').textContent = FO.show ? FO.codes.code : STARS;
    $('fo-lobby-show').textContent = FO.show ? FO.codes.lobby : STARS;
    for (const id of ['fo-see', 'fo-lobby-see', 'fo-code-see']) $(id).textContent = FO.show ? 'Hide' : 'Show';
  }
  const LINKS = { cloud: 'relay', relay: 'via the host', steam: 'Steam', ip: 'direct', self: '' };
  // (as the game's own page says it: online_page.cpp QualityOf and its Way texts. An older game sends neither relayed nor loss)
  const wayOf = (p) => (p.link === 'steam' && p.relayed !== undefined ? (p.relayed ? 'Steam relay' : 'Steam direct') : LINKS[p.link] !== undefined ? LINKS[p.link] : p.link || '');
  const wordOf = (p) => { const lost = p.loss || 0; return p.self || p.ping == null || p.ping < 0 ? '' : p.ping < 80 && lost < 10 ? 'Good' : p.ping < 150 && lost < 30 ? 'Fair' : 'Poor'; };
  const STATES = { starting: 'going online…', listening: 'your room is open, nobody has joined yet', in: 'in the room', joining: 'joining…' };
  // The game mods that are on and must be the same for everyone (modrules.py): said before the start. A host refuses a player
  // whose mods differ; the game then hands us the host's list, and Match sets this PC's mods like it.
  const FREE = 'New characters, drops, chests, the shop, pictures, sounds and texts are free. A player who hasn\'t got your new character sees Axe Armor '
    + 'in its place.';
  function renderRules(s) {
    const on = ((typeof L !== 'undefined' && L.state && L.state.hodmods) || []).filter((m) => m.enabled && m.match && m.match.must).map((m) => m.title);
    $('fo-rules').innerHTML = on.length ? `Everyone in the room needs these game mods, with the same settings: <b>${on.map(esc).join(', ')}</b>. ${FREE}`
      : `No game mod that is on restricts who can join. ${FREE}`;
    const g = (s.games || {})['1'], m = s.matched || FO.matched;
    if (s.matched) FO.matched = s.matched;
    const box = [];
    if (m) {
      for (const [k, t] of [['on', 'Turned on'], ['set', 'Settings changed'], ['off', 'Turned off']]) if (m[k].length) box.push(`${t}: ${m[k].map(esc).join(', ')}.`);
      for (const c of m.cant) box.push(`<span class="warn">${esc(c.title)}: ${esc(c.why)}.</span>`);
      box.push(m.cant.length ? 'You can\'t join this host until that is solved.' : `Your game mods match the host's now. ${g && !g.ended ? 'Close the game and start' : 'Start'} it online again.`);
    } else if (g && g.mods_differ) {
      box.push('Your game mods are not the host\'s. <button type="button" class="primary" id="fo-match-mods" title="Turns the host\'s game mods on and others off, with the host\'s settings. Characters, pictures, sounds and texts stay as they are.">Set my game mods like the host\'s</button>');
    }
    $('fo-differ').classList.toggle('hidden', !box.length);
    $('fo-differ').innerHTML = box.join('<br>');
  }
  // What a plain Start does by the settings the game's own Online page saves (gamesettings.py online.*)
  const savedText = (play) => (play === 'code' ? 'A plain Start opens a room with a room code' : play === 'steam' ? 'A plain Start opens a room on Steam' : play === 'direct' ? 'A plain Start opens a room by direct code' : 'A plain Start plays offline')
    + ' (change it in Game settings, under Online, or in the game: Help &amp; Options, Settings, Online). What you choose here counts for one start; only your name, the port, the router choice, the Steam route and which name is shown are kept.';
  // F7.5: the Mod Loaders of a game exchange setups over the game's control channel (forkroom.py). What a matched setup changes
  // takes effect at the next start of the game.
  function renderRoom(r) {
    $('fo-room').classList.toggle('hidden', !r);
    if (!r) return;
    const rows = Object.values(r.members || {}).map((m) => {
      const what = !m.known ? '<span class="muted">setup not received yet</span>'
        : m.same ? '<span class="muted">same chapters and game mods as you</span>'
          : `<span class="warn">${m.differences.map(esc).join('; ')}</span>`;
      const chars = (m.chars || []).map((c) => `<div class="warn">${esc(m.name)} ${esc(c)}</div>`).join('');
      return `<div>${esc(m.name)}${m.host ? ' <span class="muted">(host)</span>' : ''}: ${what}</div>${chars}`;
    });
    $('fo-room-diff').innerHTML = rows.length ? rows.join('') : '<span class="muted">No other players yet.</span>';
    $('fo-share-row').classList.toggle('hidden', !r.host || !!r.no_files);
    if (r.host && !FO.shareBusy) $('fo-share').checked = !!r.share_on;
    const box = [];
    if (r.no_files && Object.values(r.members || {}).some((m) => m.known && !m.same)) box.push('<span class="muted">Chapters and game mods are not sent in a room with a room code. Get what is missing in a Steam room, or as a file from the one who has it.</span>');
    if (!r.host && r.list) {
      const rep = r.list.report;
      if (!rep) box.push('<span class="muted">Comparing your setup with the host\'s…</span>');
      else if (rep.error) box.push(`<span class="warn">The host's list could not be read: ${esc(rep.error)}</span>`);
      else if (rep.same) box.push(rep.note ? `You have the host's setup, but ${esc(rep.note)}.` : "Your setup matches the host's.");
      else if (rep.complete || !rep.missing) box.push(`You have everything the host uses, set up differently. <button type="button" class="ghost" data-fo-import="${esc(r.list.token)}">Match the host's setup…</button>`);
      else {
        box.push(`You're missing ${esc(rep.missing)} of the host's chapters and game mods${rep.titles && rep.titles.length ? ' (' + esc(rep.titles.join(', ')) + (rep.missing > rep.titles.length ? ', …' : '') + ')' : ''}.`);
        if (r.files) box.push(`<button type="button" class="primary" data-fo-import="${esc(r.files)}">Install from the host's files…</button>`);
        else if (r.progress) box.push(`<span class="muted">Getting them from the host: ${esc(sizeText(r.progress[0]))} of ${esc(sizeText(r.progress[1]))}</span>`);
        else if (r.asked) box.push('<span class="muted">Asked the host: it packs its files, then they come…</span>');
        else if (r.share_on) box.push('<button type="button" class="ghost" id="fo-fetch">Get the host\'s files</button>');
        else box.push('<span class="muted">The host hasn\'t allowed downloads. You can still play together.</span>');
        box.push(`<button type="button" class="ghost" data-fo-import="${esc(r.list.token)}">See the host's list…</button>`);
      }
      for (const c of (rep && rep.cant) || []) if (c.kind === 'dlc' || c.kind === 'art') box.push(`<div class="warn">${esc(c.text)}.</div>`);
      if (!rep || !rep.same) box.push('<div class="muted">A setup you match takes effect at the next start of the game: this one already runs.</div>');
    } else if (!r.host && r.list_progress) box.push('<span class="muted">Getting the host\'s mod list…</span>');
    if (!r.host && r.msg) box.push(`<span class="muted">${esc(r.msg)}</span>`);
    $('fo-match').innerHTML = box.join(' ');
  }
  function render(s) {
    FO.last = s;
    renderRules(s);
    // The saved values fill the fields at first, and again whenever one changed elsewhere (Game settings, the game's own Online
    // page): a start keeps name, port and router choice, so an old value left standing here would undo that change.
    const fill = (k, put) => {
      const v = (s.settings || {})[k];
      if (v === undefined || FO.filled[k] === v) return;
      FO.filled[k] = v;
      put(v);
    };
    fill('way', (v) => { const b = dlg.querySelector(`input[name="fo-way"][value="${v}"]`); if (b) b.checked = true; });
    fill('name', (v) => { $('fo-name').value = v || ''; });
    fill('port', (v) => { $('fo-port').value = v || 47661; });
    fill('upnp', (v) => { $('fo-upnp').checked = v !== false; });
    fill('lobby', (v) => { if (v) $('fo-lobby').value = v; });
    fill('steam_direct', (v) => { $('fo-route').value = String(!!v); });
    fill('name_from', (v) => { $('fo-name-from').value = v; });
    fill('ip_joiners', (v) => { $('fo-ipj').checked = !!v; });
    $('fo-saved').classList.toggle('hidden', !(s.settings && s.settings.play));
    $('fo-saved').innerHTML = savedText(s.settings && s.settings.play);
    const g = (s.games || {})['1'], on = (g && g.online) || {};
    const out = on.state === 'failed';   // (the game's word for no longer online too: refused, link lost, left)
    FO.running = !!(g && !g.ended);
    $('fo-game').classList.toggle('hidden', !FO.running);
    const coded = /^code-/.test(on.mode || '');   // (its room code comes where a direct code does)
    $('fo-code-show-row').classList.toggle('hidden', !on.join || !coded || out);
    $('fo-join-show-row').classList.toggle('hidden', !on.join || coded || out);
    if (!FO.running || FO.since !== g.since) FO.show = false;   // (hidden at each start, as on the game's page)
    FO.since = g && g.since;
    FO.codes = { code: coded ? on.join || '' : '', join: coded ? '' : on.join || '', lobby: on.lobby || '' };
    showCodes();
    $('fo-lan').classList.toggle('hidden', !(on.join && on.lan) || out);
    $('fo-lan').textContent = on.lan ? `Port ${on.port || ''} was not opened on the router, so only players in your own network can join with this code. For others: set the router to forward UDP port ${on.port || ''} to this PC, and in the code you send put your internet address in place of the one before the colon.` : '';
    $('fo-players').innerHTML = (on.members || []).map((p) => `<tr><td>${esc(p.name || '?')}${p.self ? ' <span class="muted">(you)</span>' : ''}${p.host ? ' <span class="muted">(host)</span>' : ''}</td>` +
      `<td>${p.self || p.ping == null || p.ping < 0 ? '<span class="muted">-</span>' : esc(p.ping) + ' ms'}</td><td class="${wordOf(p) === 'Poor' ? 'warn' : 'muted'}">${wordOf(p)}</td><td class="muted">${esc(p.self ? '' : wayOf(p))}</td></tr>`).join('');
    // (on.who: only a Steam host's game says it, from the build on that also takes the change)
    $('fo-who-row').classList.toggle('hidden', !on.who || out || coded);   // (a room by code takes whoever has the code)
    if (on.who && (!FO.whoAsked || FO.whoAsked === on.who || Date.now() - FO.whoAt > 5000)) { FO.whoAsked = ''; $('fo-who').value = on.who; }   // (not back to the old one while Steam changes it)
    renderRoom((g && g.room) || null);
    const notes = (g && g.notices) || [];
    $('fo-notices').innerHTML = notes.slice(-5).reverse().map((n) => `<div class="${/^refused/.test(n.text) ? 'warn' : 'muted'}">${esc(n.time)} ${esc(n.text)}</div>`).join('');
    const running = FO.running;
    $('fo-leave').classList.toggle('hidden', !(running && g.connected && !out));
    $('fo-modes').disabled = !!running;
    $('fo-start').classList.toggle('hidden', !!running);
    const how = on.mode || (g && g.choice && g.choice.mode) || 'off';   // (the game's own word: "Restart now" on its Online page can change it)
    const line = !g ? '' : g.ended ? 'The game has closed.'
      : g.offline ? 'The game runs offline (started with plain Start).'
      : !g.connected ? (g.error ? esc(g.error) : 'The game is starting: waiting for its live link…')
        : out ? 'The game is not in an online room now. It goes on offline.'
          : how !== 'off' ? `The game plays ${esc({ 'code-host': 'as the host, with a room code', 'code-join': 'with a room code', 'steam-host': 'as the host on Steam', 'steam-join': 'over Steam', 'ip-host': 'as the host, by direct code', 'ip-join': 'by direct code' }[how] || how)}${on.state ? ': ' + esc(STATES[on.state] || on.state) : ''}.`
          : 'The game runs offline (started with plain Start).';
    $('fo-lobby-show-row').classList.toggle('hidden', !on.lobby || out);
    const word = coded && out ? wordText(on) : '';
    const why = word ? word + (ELSE.includes(on.word) ? ' Close the game and use Steam, or Direct (then the others see your IP).' : '') : on.error ? 'Not online: ' + on.error : '';
    const soon = !coded || out ? '' : on.ending && on.ends && on.word !== 'limit' ? `This room ends at ${clock(on.ends)}: ${on.word === 'unreachable' ? 'the room server can\'t be reached' : 'room codes don\'t work right now'}.`
      : on.ends && (on.server === 'limit' || on.ending) ? `The month's free amount for room codes is used up: this room ends at ${clock(on.ends)}.`
      : on.server === 'away' ? 'The room server doesn\'t answer right now. You play on; nobody new can join.' + (on.ends ? ` If it stays away, the room ends at ${clock(on.ends)}.` : '') : '';
    $('fo-msg').innerHTML = [line, soon ? `<span class="warn">${esc(soon)}</span>` : '', why ? `<span class="warn">${esc(why)}</span>` : '', running && g.refused ? `<span class="warn">Not let into your room: ${esc(g.refused)}</span>` : ''   // (only a host's game says it, "<name>: <reason>"; a joiner's reason is on.error)
      ,
      s.launch && s.launch.msg ? esc(s.launch.msg) : '', FO.err ? `<span class="warn">${esc(FO.err)}</span>` : ''].filter(Boolean).join('<br>');
    showFields();
  }
  async function tick() {
    if (!dlg.open) { clearInterval(FO.timer); FO.timer = null; return; }
    if (FO.busy) return;
    FO.busy = true;
    try { const s = await call('/api/forkonline/state'); if (!FO.starting) render(s); } catch (e) { $('fo-msg').textContent = e.message; } finally { FO.busy = !!FO.starting; showFields(); }
  }
  btn.onclick = async (ev) => {
    let s = null;
    try { s = await call('/api/forkonline/state'); } catch (e) { s = null; }
    if (s && !s.fork && typeof L !== 'undefined' && L.state && !L.state.configured) {   // (no game chosen: nothing to say about it yet)
      status('Choose your game first: how you play online depends on it.', true);
      return openSetup();
    }
    if (!s) return status('The Mod Loader does not answer: open it again.', true);
    if (!s.fork) return needsOpenHoD();
    FO.err = '';
    dlg.showModal();
    render(s);
    if (!FO.timer) FO.timer = setInterval(tick, 1000);
  };
  dlg.querySelectorAll('input[name="fo-way"]').forEach((r) => { r.onchange = showFields; });
  for (const t of ['host', 'join']) $('fo-tab-' + t).onclick = () => { FO.tab = t; showFields(); if (t === 'join') $('fo-join').focus(); };
  $('fo-join').oninput = showFields;
  for (const w of ['steam', 'ip']) $('fo-use-' + w).onclick = () => { dlg.querySelector(`input[name="fo-way"][value="${w}"]`).checked = true; showFields(); };
  $('fo-ipj').onchange = $('fo-name-from').onchange = showFields;
  $('fo-see').onclick = $('fo-lobby-see').onclick = $('fo-code-see').onclick = () => { FO.show = !FO.show; showCodes(); };
  $('fo-close').onclick = () => dlg.close();
  $('fo-start').onclick = async () => {
    const m = mode();
    if (!m) return;
    FO.busy = FO.starting = true; FO.err = ''; FO.matched = null; showFields();
    try {
      const choice = { ask: true, mode: m, join: FO.tab === 'join' ? $('fo-join').value : '', name: $('fo-name').value,
        port: $('fo-port').value, upnp: $('fo-upnp').checked && m !== 'ip-join', ip_joiners: m === 'steam-host' && $('fo-ipj').checked, lobby: $('fo-lobby').value };
      if (!$('fo-steam-row').classList.contains('hidden')) Object.assign(choice, { steam_direct: $('fo-route').value === 'true', name_from: $('fo-name-from').value });
      // (as Start: what isn't installed yet, sound memory, time limits, enemies to build are asked about first)
      status('');   // (what stands there afterwards is this start's)
      const s = await pressStart($('fo-start'), async () => {
        const r = await call('/api/forkonline/start', choice);
        if (r.error) throw new Error(r.error);
        return r;
      });
      FO.err = s ? '' : $('status').textContent || 'The game was not started';   // (the status line lies under this window)
      render(s || await call('/api/forkonline/state'));
    } catch (e) { FO.err = e.message; } finally { FO.busy = FO.starting = false; showFields(); }
  };
  $('fo-join').onkeydown = (e) => { if (e.key === 'Enter') { e.preventDefault(); $('fo-start').click(); } };   // (not the window's own Enter, which would close it)
  $('fo-leave').onclick = async () => {
    const s = await call('/api/forkonline/leave', { n: 1 });
    FO.err = s.error || '';
    render(s);
  };
  $('fo-who').onchange = async () => {
    FO.whoAsked = $('fo-who').value; FO.whoAt = Date.now();
    const s = await call('/api/forkonline/who', { n: 1, who: FO.whoAsked });
    FO.err = s.error || '';
    if (s.error) FO.whoAsked = '';
    render(s);
  };
  $('fo-differ').onclick = async (e) => {
    if (!e.target.closest('#fo-match-mods')) return;
    FO.busy = true; FO.err = '';
    try { const s = await call('/api/forkonline/match', { n: 1 }); FO.err = s.error || ''; render(s); if (!s.error) refresh(true); } finally { FO.busy = false; showFields(); }
  };
  $('fo-share').onchange = async () => {
    FO.shareBusy = true;
    try { const s = await call('/api/forkonline/share', { n: 1, on: $('fo-share').checked }); FO.err = s.error || ''; render(s); } finally { FO.shareBusy = false; }
  };
  $('fo-match').onclick = async (e) => {
    const b = e.target.closest('button');
    if (!b) return;
    if (b.id === 'fo-fetch') { const s = await call('/api/forkonline/fetch', { n: 1 }); FO.err = s.error || ''; render(s); return; }
    if (b.dataset.foImport) importFrom({ token: b.dataset.foImport });   // (the Import list dialog, over this one)
  };
  const copier = (btn, what) => async () => {
    try { await navigator.clipboard.writeText(FO.codes[what]); btn.textContent = 'Copied'; } catch (e) { FO.show = true; showCodes(); btn.textContent = 'Select and copy'; }
    setTimeout(() => { btn.textContent = 'Copy'; }, 1500);
  };
  $('fo-code-copy').onclick = copier($('fo-code-copy'), 'code');
  $('fo-lobby-copy').onclick = copier($('fo-lobby-copy'), 'lobby');
  $('fo-copy').onclick = copier($('fo-copy'), 'join');
})();
