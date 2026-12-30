"""Headless Edge suite for the Mod Loader's Online window on OpenHoD (static/forkonline.js): every choice, field and button, with
the server's answers faked as forkonline.py and the game (src/online/game/startup.cpp StateLine) give them. Nothing goes online.
Own PIDs on spare ports, data in a temp folder. --shots DIR also saves pictures.
  .venv/Scripts/python.exe -I tools/modloader/test_forkonline_page.py"""
import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, TOOLS)
from cdpshot import WS, EDGE  # noqa: E402
from modloader.test_charviewer_page import free_port, wait_for  # noqa: E402
from modloader.test_gamesettings_page import LAUNCHER  # noqa: E402

FAKE = r"""(() => { const real = window.fetch, every = window.setInterval;
  window.setInterval = (f, ms) => every(f, ms === 1000 ? 100 : ms);   // (the window asks ten times as often: no waiting for it here)
  window.FK = { fork: true, game: null, steam: { running: true, signed_in: true }, router: true, sent: [], error: '', needs: null, codes: { word: 'too_old', until: 0 },
    settings: { name: 'Me', port: 47661, upnp: true, lobby: 'friends', ip_joiners: false, play: 'off', way: 'steam', steam_direct: false, name_from: 'steam' } };
  window.fetch = async (u, o) => { const p = String(u).split('?')[0];
    if (!p.startsWith('/api/forkonline/')) return real(u, o);
    if (!p.endsWith('/state')) FK.sent.push([p.split('/').pop(), JSON.parse(o.body)]);
    const error = p.endsWith('/state') ? '' : FK.error, more = {};
    if (p.endsWith('/start') && !error) { if (FK.needs) more.needs_enemies = FK.needs; else more.launch = { time: FK.sent.length, state: 'starting', msg: 'starting the game' }; }
    return new Response(JSON.stringify({ fork: FK.fork, settings: FK.settings, codes: FK.codes, games: FK.game ? { 1: FK.game } : {}, matched: null, steam: FK.steam, router: FK.router, error, ...more }),
      { status: error ? 400 : 200, headers: { 'Content-Type': 'application/json' } }); }; })()"""
SUITE = r"""(async () => { const out = [], ok = (n, c, d) => out.push([n, !!c, d === undefined ? '' : String(d)]);
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms)), el = (id) => document.getElementById(id);
  for (let i = 0; i < 100 && !(typeof L !== 'undefined' && L.state); i++) await sleep(100);
  if (typeof L === 'undefined' || !L.state) return [['the page loaded its state', false, '']];
  const seen = (id) => { const e = el(id); return !!e.offsetParent; }, text = (id) => seen(id) ? el(id).innerText : '';
  const type = (t) => { el('fo-join').value = t; el('fo-join').oninput(); };
  const SENT = { code: 'k7qm 4xtr-9bhd', steam: '109775240000000001', ip: '203.0.113.7:47661#ABCDEFGHIJKLMNOPQRSTUVWXYZ' };
  const pick = (m) => { const [w, t] = m.split('-'); el('fo-tab-' + t).onclick();
    if (t === 'join') type(SENT[w]); else { const r = document.querySelector(`input[name="fo-way"][value="${w}"]`); r.checked = true; r.onchange(); } };
  const poll = () => sleep(350);   // (two of the window's looks)
  if (el('dlg-openhod').open) el('dlg-openhod').close();
  FK.fork = false;
  await el('btn-online').onclick();
  ok('no game chosen: neither online window, the question for OpenHoD instead', !el('dlg-online').open && !el('dlg-forkonline').open && el('dlg-openhod').open);
  el('dlg-openhod').close();
  // another build of the game: what to do about it
  L.state.configured = true;
  await el('btn-online').onclick();
  ok('another game: online play needs OpenHoD', el('dlg-online').open && el('dlg-online').innerText.includes('needs OpenHoD') && !el('dlg-forkonline').open);
  const fi = el('btn-fork-install').onclick;
  el('btn-fork-install').onclick = async () => { el('su-msg').textContent = 'no build here'; };
  await el('on-install').onclick();
  ok('the install button: what goes wrong is said here', text('on-msg') === 'no build here' && el('dlg-online').open, text('on-msg'));
  el('btn-fork-install').onclick = async () => { el('dlg-forkinstall').showModal(); };
  await el('on-install').onclick();
  ok('and it opens the install window', el('dlg-forkinstall').open && !el('dlg-online').open);
  el('dlg-forkinstall').close(); el('btn-fork-install').onclick = fi; el('su-msg').textContent = '';
  FK.fork = true;
  await el('btn-online').onclick();
  ok('OpenHoD: its own window', el('dlg-forkonline').open && !el('dlg-online').open);
  const chosen = () => (document.querySelector('input[name="fo-way"]:checked') || {}).value;
  ok('an OpenHoD without room codes: the last way is chosen, and a room code needs a newer one', chosen() === 'steam' && document.querySelector('input[value="code"]').disabled && text('fo-code-soon').includes('newer OpenHoD') && !el('fo-start').disabled, chosen());
  el('fo-tab-join').onclick();
  ok('joining, nothing entered: no start', el('fo-start').disabled && !seen('fo-modes') && seen('fo-join') && text('fo-kind') === '');
  type('hello');
  ok('something else: said, no start', el('fo-start').disabled && text('fo-kind').includes('none of the three'), text('fo-kind'));
  type(SENT.code);
  ok('a room code this OpenHoD can\'t use: said, no start', el('fo-start').disabled && text('fo-kind').includes('update OpenHoD'), text('fo-kind'));
  const shown = () => ['fo-lobby-row', 'fo-ipj-row', 'fo-join-row', 'fo-steam-row', 'fo-name-label', 'fo-port', 'fo-upnp'].filter(seen).join(' ');
  for (const [m, want] of [['steam-host', 'fo-lobby-row fo-ipj-row fo-steam-row'], ['steam-join', 'fo-join-row fo-steam-row'],
    ['ip-host', 'fo-name-label fo-port fo-upnp'], ['ip-join', 'fo-join-row fo-name-label fo-port']]) {
    pick(m);
    ok(`${m}: its fields`, shown() === want, shown());
    ok(`${m}: can be started`, !el('fo-start').disabled);
  }
  pick('steam-join');
  ok('a room number is seen', text('fo-kind').includes('Steam room number'), text('fo-kind'));
  pick('ip-join');
  ok('a direct code is seen, and what it means', text('fo-kind').includes('direct code') && text('fo-kind').includes('see your IP'), text('fo-kind'));
  pick('steam-host');
  el('fo-ipj').checked = true; el('fo-ipj').onchange();
  ok('Direct: port and router too', shown() === 'fo-lobby-row fo-ipj-row fo-steam-row fo-port fo-upnp', shown());
  el('fo-ipj').checked = false; el('fo-ipj').onchange();
  el('fo-name-from').value = 'own'; el('fo-name-from').onchange();
  ok('My own name: its field, no port', shown() === 'fo-lobby-row fo-ipj-row fo-steam-row fo-name-label', shown());
  el('fo-route').value = 'true'; await el('fo-start').onclick();
  const steamed = FK.sent.pop()[1];
  ok('the Steam route and the name shown are sent', steamed.steam_direct === true && steamed.name_from === 'own' && steamed.name === 'Me', JSON.stringify(steamed));
  el('fo-name-from').value = 'steam'; el('fo-name-from').onchange();
  const kept = FK.settings; FK.settings = { name: 'Me', port: 47661, upnp: true }; await poll();
  ok('an older OpenHoD: no such rows', shown() === 'fo-lobby-row fo-ipj-row', shown());
  FK.settings = kept; await poll();
  ok('Steam runs: nothing said', !seen('fo-steam'));
  FK.steam = { running: false, signed_in: false }; await poll();
  ok('Steam closed: said before the start', text('fo-steam').includes('not running'), text('fo-steam'));
  pick('ip-host');
  ok('by direct code Steam does not matter', !seen('fo-steam'));
  pick('steam-host');
  FK.steam = { running: true, signed_in: false }; await poll();
  ok('signed out: said', text('fo-steam').includes('signed in'), text('fo-steam'));
  FK.steam = null; FK.router = false; await poll();
  ok('a system where nobody can ask the router: no such choice, and nothing about Steam', !seen('fo-steam') && !seen('fo-upnp'), shown());
  FK.router = true; FK.steam = { running: true, signed_in: true }; await poll();
  // what is typed stays; what changed elsewhere comes in
  pick('ip-host');
  el('fo-name').value = 'Typed'; await poll();
  ok('a typed name stays', el('fo-name').value === 'Typed');
  FK.settings = Object.assign({}, FK.settings, { port: 50001 }); await poll();
  ok('a port changed in the game comes in, the typed name stays', el('fo-port').value === '50001' && el('fo-name').value === 'Typed', el('fo-port').value);
  await el('fo-start').onclick();
  ok('Start sends the choice', JSON.stringify(FK.sent.pop()) === JSON.stringify(['start', { ask: true, mode: 'ip-host', join: '', name: 'Typed', port: '50001', upnp: true, ip_joiners: false, lobby: 'friends' }]));
  FK.error = 'a reason'; await el('fo-start').onclick(); FK.error = '';
  ok('a refused start says why', text('fo-msg').includes('a reason'), text('fo-msg'));
  // room codes
  FK.codes = { word: 'not_ready', until: 0 }; await poll();
  el('fo-tab-host').onclick();
  ok('no room server yet: shown as not ready, can\'t be chosen', seen('fo-way-code') && text('fo-code-soon') === 'not ready yet' && document.querySelector('input[value="code"]').disabled && !seen('fo-down') && chosen() !== 'code');
  FK.codes = { word: '', until: 0 }; FK.settings = Object.assign({}, FK.settings, { way: 'code' }); await poll();
  el('fo-tab-host').onclick();
  ok('with room codes: first in the list, and chosen when it is the last way', seen('fo-way-code') && !seen('fo-code-soon') && chosen() === 'code' && document.querySelector('input[name="fo-way"]').value === 'code');
  ok('room code: only the name is asked, and no files are said', shown() === 'fo-name-label' && seen('fo-nofiles') && !el('fo-start').disabled, shown());
  await el('fo-start').onclick();
  ok('Start sends it', FK.sent.pop()[1].mode === 'code-host');
  pick('code-join');
  ok('a pasted room code is seen', text('fo-kind').includes('A room code') && shown() === 'fo-join-row fo-name-label', text('fo-kind') + shown());
  await el('fo-start').onclick();
  const joined = FK.sent.pop()[1];
  ok('and sent', joined.mode === 'code-join' && joined.join === SENT.code, JSON.stringify(joined));
  FK.codes = { word: 'limit', until: 4102488000 }; await poll();
  ok('no new rooms: a room that is open can still be joined', !seen('fo-down') && !el('fo-start').disabled);
  el('fo-tab-host').onclick();
  ok('down: said with the date, no start, still on room code', seen('fo-down') && /January|1/.test(text('fo-down-what')) && el('fo-start').disabled && chosen() === 'code', text('fo-down-what'));
  FK.codes = { word: 'limit', until: Math.floor(Date.now() / 1000) + 3 * 3600 }; await poll();
  ok('used up for the day: until an hour, not a day', /until \d+:\d\d/.test(text('fo-down-what')), text('fo-down-what'));
  FK.codes = { word: 'limit', until: 0 }; await poll();
  ok('no date known: right now', text('fo-down-what').includes('right now'), text('fo-down-what'));
  ok('Steam is offered first, then Direct', el('fo-use-steam').compareDocumentPosition(el('fo-use-ip')) & 4 && text('fo-use-ip').includes('see your IP'));
  el('fo-use-ip').onclick();
  await poll();
  ok('Direct only by the player\'s own click', chosen() === 'ip' && !seen('fo-down') && !el('fo-start').disabled);
  pick('code-host'); el('fo-use-steam').onclick();
  ok('Use Steam', chosen() === 'steam' && !seen('fo-down'));
  FK.codes = { word: '', until: 0 }; pick('ip-host'); await poll();
  FK.sent.length = 0;
  // the same questions as Start
  FK.sent.length = 0;
  FK.needs = [{ id: '', title: 'My Level', chapter: 20, package: 40, folder: 'x', kind: 'mod', why: 'its enemies must be built', build: null }];
  const run = el('fo-start').onclick(); await sleep(400);
  ok('chapters that can\'t run: asked, as Start asks', el('dlg-needs').open);
  el('ne-cancel').click(); await run; FK.needs = null;
  ok('Cancel: not started, and it says so', text('fo-msg').includes('not started') && FK.sent.length === 1, text('fo-msg'));
  const conf = window.confirm, inst = runInstall, ch = hmChanges; let asked = '', installed = 0;
  window.confirm = (t) => { asked = t; return true; };
  hmChanges = () => (installed ? [] : [{ kind: 'hm-on', id: 'some-mod' }]);
  runInstall = async () => { installed++; return { ok: true }; };
  L.state.game_running = false;   // (whatever runs on this PC)
  FK.sent.length = 0; await el('fo-start').onclick();
  window.confirm = conf; runInstall = inst; hmChanges = ch;
  ok('changes not installed yet: asked, installed, then started', asked.includes('not installed yet') && installed === 1 && FK.sent.length === 1 && FK.sent[0][0] === 'start', asked);
  FK.sent.length = 0;
  // a host's room
  const me = { name: 'Me', self: true, host: true, link: '', ping: 0 };
  FK.game = { connected: true, choice: { mode: 'ip-host' }, notices: [], refused: '', online: { mode: 'ip-host', state: 'listening', join: '192.168.1.5:50001#ABC', lan: true, port: 50001, members: [me] } };
  await poll();
  ok('running: no choices and no fields', el('fo-modes').disabled && shown() === '' && !seen('fo-start') && seen('fo-leave'), shown());
  ok('the direct code, hidden at first', text('fo-join-show') === '********' && !seen('fo-lobby-show-row'), text('fo-join-show'));
  let copied = '';
  Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText: async (t) => { copied = t; } } });
  await el('fo-copy').onclick();
  ok('Copy gives the real one while hidden', copied === '192.168.1.5:50001#ABC' && text('fo-join-show') === '********', copied);
  el('fo-see').onclick();
  ok('Show', text('fo-join-show') === '192.168.1.5:50001#ABC' && text('fo-see') === 'Hide');
  await poll();
  ok('and it stays shown', text('fo-join-show') === '192.168.1.5:50001#ABC');
  FK.game.since = 2; await poll();
  ok('another start of the game: hidden again', text('fo-join-show') === '********');
  ok('the port is closed: what to do', text('fo-lan').includes('internet address') && text('fo-lan').includes('50001'), text('fo-lan'));
  ok('the state in words', text('fo-msg').includes('nobody has joined yet') && !text('fo-msg').includes('listening'), text('fo-msg'));
  FK.game.refused = 'Bob: the game versions differ';
  FK.game.online = { mode: 'steam-host', state: 'in', lobby: '109775240000000001', port: 47661, members: [me, { name: 'Ann', link: 'steam', ping: 30 }, { name: 'Cy', link: 'relay', ping: 90 }] };   // (a game from before who, relayed and loss)
  await poll();
  ok('a joiner this host refused, not "this game"', text('fo-msg').includes('Not let into your room: Bob'), text('fo-msg'));
  ok('the room number, hidden at first', text('fo-lobby-show') === '********');
  el('fo-lobby-see').onclick();
  ok('the room number', text('fo-lobby-show') === '109775240000000001' && !seen('fo-join-show-row') && !seen('fo-lan'));
  ok('the players', /Ann[\s\S]*30 ms[\s\S]*Good[\s\S]*Steam[\s\S]*Cy[\s\S]*90 ms[\s\S]*Fair[\s\S]*via the host/.test(text('fo-players')), text('fo-players'));
  ok('an older game: no choice of who can join', !seen('fo-who-row'));
  FK.game.online.who = 'friends';
  FK.game.online.members = [me, { name: 'Ann', link: 'steam', relayed: true, ping: 30, loss: 9 }, { name: 'Bo', link: 'steam', relayed: false, ping: 30, loss: 30 }, { name: 'Di', link: 'ip', ping: -1 }];
  await poll();
  ok('relay or direct, and how good', /Ann[\s\S]*Good[\s\S]*Steam relay[\s\S]*Bo[\s\S]*Poor[\s\S]*Steam direct[\s\S]*Di\s+-\s+direct/.test(text('fo-players')), text('fo-players'));
  ok('who can join is shown', seen('fo-who-row') && el('fo-who').value === 'friends');
  el('fo-who').value = 'private'; await el('fo-who').onchange();
  ok('a change is sent', JSON.stringify(FK.sent.pop()) === '["who",{"n":1,"who":"private"}]');
  ok('and stays while Steam changes it', el('fo-who').value === 'private');
  FK.game.online.who = 'private'; await poll();
  FK.game.online.who = 'public'; await poll();
  ok('a change in the game is shown', el('fo-who').value === 'public', el('fo-who').value);
  await el('fo-leave').onclick();
  ok('Leave asks the game', JSON.stringify(FK.sent.pop()) === '["leave",{"n":1}]');
  FK.game.refused = '';
  FK.game.online = { mode: 'steam-host', state: 'failed', port: 47661, members: [] }; await poll();
  ok('after Leave: said, and no second Leave', text('fo-msg').includes('not in an online room') && !text('fo-msg').includes('failed') && !seen('fo-leave'), text('fo-msg'));
  FK.game.online.error = 'Steam did not start'; await poll();
  ok('it did not work: why', text('fo-msg').includes('Not online: Steam did not start'), text('fo-msg'));
  // the room's part: sharing, the host's files
  FK.game.online = { mode: 'ip-host', state: 'in', port: 47661, members: [me] };
  FK.game.room = { host: true, share_on: false, members: {} }; await poll();
  el('fo-share').checked = true; await el('fo-share').onchange();
  ok('sharing is sent', JSON.stringify(FK.sent.pop()) === '["share",{"n":1,"on":true}]');
  FK.game.room = { host: false, share_on: true, members: {}, list: { token: 't', report: { missing: 1, titles: ['My Level'] } } }; await poll();
  ok('what is missing', text('fo-match').includes('My Level') && !seen('fo-share-row'), text('fo-match'));
  el('fo-fetch').click(); await sleep(300);
  ok('its files are asked for', JSON.stringify(FK.sent.pop()) === '["fetch",{"n":1}]');
  // a room with a room code
  FK.game.since = 3;   // (another start: hidden again)
  FK.game.room = { host: true, no_files: true, share_on: false, members: {} };
  FK.game.online = { mode: 'code-host', state: 'in', join: 'K7QM-4XTR-9BHD', server: 'ok', who: 'friends', ends: 1798804800, members: [me, { name: 'Ann', link: 'cloud', ping: 30, loss: 0 }] }; await poll();
  ok('the room code, hidden at first; no files switch', text('fo-code-show') === '********' && !seen('fo-join-show-row') && !seen('fo-lobby-show-row') && !seen('fo-share-row'));
  ok('who can join: no question there', !seen('fo-who-row'));
  await el('fo-code-copy').onclick();
  ok('Copy gives it', copied === 'K7QM-4XTR-9BHD', copied);
  ok('its players', /Ann[\s\S]*Good[\s\S]*relay/.test(text('fo-players')) && text('fo-msg').includes('with a room code'), text('fo-players') + text('fo-msg'));
  ok('the room server answers: nothing said about the end', !text('fo-msg').includes('ends at'));
  FK.game.online.server = 'away'; await poll();
  ok('it does not: said', text('fo-msg').includes('nobody new can join'), text('fo-msg'));
  FK.game.online.server = 'limit'; await poll();
  ok('used up while playing: when it ends', /used up: this room ends at \d/.test(text('fo-msg')), text('fo-msg'));
  for (const [word, want] of [['down', 'don\'t work right now'], ['unreachable', 'can\'t be reached'], ['limit', 'used up']]) {
    Object.assign(FK.game.online, { server: 'ok', ending: true, word }); await poll();
    ok(`no more time, ${word}: when it ends and why`, /ends at \d/.test(text('fo-msg')) && text('fo-msg').includes(want), text('fo-msg'));
  }
  Object.assign(FK.game.online, { ending: undefined, word: '' }); await poll();
  ok('a new pass came: gone', !text('fo-msg').includes('ends at'), text('fo-msg'));
  FK.game.room = { host: false, no_files: true, share_on: false, members: { a: { name: 'Ann', host: true, known: true, same: false, differences: ['you don\'t have chapter 2 (My Level)'] } }, list: null }; await poll();
  ok('what is missing is named, nothing to fetch', text('fo-room-diff').includes('My Level') && text('fo-match').includes('not sent') && !el('fo-fetch') && !text('fo-match').includes('Install from'), text('fo-match'));
  for (const [word, want, other] of [['no_room', 'no room with this code', false], ['wrong_key', 'no room with this code', false], ['door_closed', 'takes nobody', false], ['full', 'full', false],
    ['room_over', 'closed the room', false], ['slow_down', 'Too many tries', false], ['too_old', 'newer OpenHoD', true], ['unreachable', 'don\'t work right now', true], ['relay_unreachable', 'blocks', true]]) {
    FK.game.online = { mode: 'code-join', state: 'failed', error: 'log words', word, members: [] }; await poll();
    ok(`${word}: in the player's words`, text('fo-msg').includes(want) && !text('fo-msg').includes('log words') && /Steam[\s\S]*Direct/.test(text('fo-msg')) === other, text('fo-msg'));
  }
  FK.game.online.word = 'other_version'; await poll();
  ok('one the game says itself', text('fo-msg').includes('log words'), text('fo-msg'));
  // refused for its game mods, then closed: Match stays
  FK.game = { connected: false, ended: true, choice: { mode: 'ip-join' }, notices: [], refused: '', mods_differ: true, online: {}, room: null }; await poll();
  ok('closed after a refusal: Match is there, and so is Start', seen('fo-match-mods') && seen('fo-start') && !el('fo-modes').disabled && !seen('fo-game'));
  ok('hidden again for the next game', el('fo-join-show').textContent === '********');
  FK.game = null; await poll();
  ok('no game: the choices are back', seen('fo-start') && !el('fo-modes').disabled);
  for (const [play, want] of [['off', 'plays offline'], ['code', 'with a room code'], ['steam', 'on Steam'], ['direct', 'by direct code']]) {
    FK.settings = Object.assign({}, FK.settings, { play }); await poll();
    ok(`a plain Start, ${play}`, text('fo-saved').includes(want), text('fo-saved'));
  }
  const all = el('dlg-forkonline').textContent + [...el('dlg-forkonline').querySelectorAll('[title]')].map((e) => e.title).join(' ');
  ok('one name for each thing', !/join string|lobby id/i.test(all));
  el('fo-close').onclick();
  ok('Close', !el('dlg-forkonline').open);
  return out; })()"""


def main():
    shots = sys.argv[sys.argv.index("--shots") + 1] if "--shots" in sys.argv else ""
    fails, proc, edge = [], None, None
    lp, dbg = free_port(), free_port()
    profile, data = tempfile.mkdtemp(prefix="fopage-edge-"), tempfile.mkdtemp(prefix="fopage-data-")
    launcher = os.path.join(data, "launch_loader.py")
    with open(launcher, "w", encoding="utf-8") as f:
        f.write(LAUNCHER % {"tools": TOOLS, "data": os.path.join(data, "loader_data"), "port": str(lp)})
    try:
        proc = subprocess.Popen([sys.executable, launcher], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        base = "http://127.0.0.1:%d" % lp
        if wait_for(base + "/") is None:
            print("FAIL the Mod Loader starts")
            return 1
        edge = subprocess.Popen([next(b for b in EDGE if os.path.isfile(b)), "--headless=new", "--disable-gpu",
                                 "--remote-debugging-port=%d" % dbg, "--user-data-dir=" + profile, "--window-size=1400,1000", "about:blank"],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        tabs = json.loads(wait_for("http://127.0.0.1:%d/json/list" % dbg) or b"[]")
        ws = WS(next(t for t in tabs if t.get("type") == "page")["webSocketDebuggerUrl"])
        ws.call("Page.enable")
        ws.call("Page.addScriptToEvaluateOnNewDocument", source=FAKE)
        ws.call("Page.navigate", url=base + "/")
        time.sleep(2)
        r = ws.call("Runtime.evaluate", expression=SUITE, awaitPromise=True, returnByValue=True)
        rows = (r.get("result") or {}).get("value")
        if not isinstance(rows, list):
            rows = [["the suite ran", False, str(r)[:800]]]
        for name, good, detail in rows:
            print(("ok   " if good else "FAIL ") + name + ("" if good or not detail else ": " + detail))
            if not good:
                fails.append(name)
        if shots:
            js = "(async () => { await document.getElementById('btn-online').onclick(); return 1; })()"
            ws.call("Runtime.evaluate", expression=js, awaitPromise=True, returnByValue=True)
            with open(os.path.join(shots, "online_window.png"), "wb") as f:
                f.write(base64.b64decode(ws.call("Page.captureScreenshot", format="png")["data"]))
    finally:
        for p in (edge, proc):
            if p:
                p.terminate()
                try:
                    p.wait(10)
                except Exception:  # noqa: BLE001
                    p.kill()
        shutil.rmtree(profile, ignore_errors=True)
        shutil.rmtree(data, ignore_errors=True)
    print("%s: %d failed" % ("FAIL" if fails else "PASS", len(fails)))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
