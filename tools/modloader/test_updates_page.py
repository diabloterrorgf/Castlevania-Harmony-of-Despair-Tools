"""Headless Edge suite for three things of the Mod Loader's page: a newer music pack is asked about before it replaces the
player's (B-tools-music-pack-newer-by-add), the Update of an OpenHoD the player picked (B-tools-openhod-update-not-for-players)
and the Mod log's Reload row (B-tools-mod-log-empty-reload-row). Own PID on a spare port, data in a temp folder, the server's
answers to these faked (their own tests: test_music.py, test_forkinstall.py).
  .venv/Scripts/python.exe -I tools/modloader/test_updates_page.py"""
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

SUITE = r"""(async () => {
  const out = [], ok = (n, c, d) => out.push([n, !!c, d === undefined ? '' : JSON.stringify(d)]), nap = (ms) => new Promise((r) => setTimeout(r, ms));
  for (let i = 0; i < 100 && !(typeof L !== 'undefined' && L.state); i++) await nap(100);
  if ($('dlg-setup').open) $('dlg-setup').close();
  const real = api; let calls = [], asked = [], yes = true, answer = {};
  window.confirm = (t) => { asked.push(t); return yes; };
  api = async (p, b, raw) => {
    for (const k of Object.keys(answer)) if (p.startsWith(k)) { calls.push([p, raw ? '(file)' : b]); const v = answer[k](p, b); if (v instanceof Error) throw v; return v; }
    return real(p, b, raw);
  };
  const said = () => $('status').textContent, reset = () => { calls = []; asked = []; };

  // Add...: a newer version of an installed pack
  const ask = { title: 'Pack two', old_title: 'Pack', order: 'newer', old: '2026-01-01 00:00:00', new: '2026-02-02 00:00:00', installed: 40, lost: [] };
  answer = { '/api/browse': () => ({ path: 'D:\\Pack (1).hodmusic' }),
    '/api/music/add': (p, b) => b.replace ? { ok: true, replaced: true, music: { title: 'Pack two' }, result: { package: 40, warnings: [] } } : { ok: true, ask } };
  yes = false; await $('btn-music-add').onclick();
  ok('no: nothing is replaced', calls.filter((c) => c[0] === '/api/music/add').length === 1 && /Nothing was changed/.test(said()), [calls, said()]);
  ok('the question names both, with their days', asked.length === 1 && /newer version of "Pack", which is in your game/.test(asked[0]) && asked[0].includes('Pack two (made 2026-02-02') && asked[0].includes('2026-01-01'), asked);
  reset(); yes = true; await $('btn-music-add').onclick();
  ok('yes: sent again as a replacement', calls.filter((c) => c[0] === '/api/music/add').map((c) => c[1].replace).join() === 'false,true' && /in the game was replaced/.test(said()), [calls, said()]);
  reset(); ask.order = 'older'; ask.lost = [{ title: 'Song', users: ['My level'] }]; await $('btn-music-add').onclick();
  ok('an older one is called older, with what is lost', /OLDER/.test(asked[0]) && /"Song" is not in it: My level/.test(asked[0]), asked);
  // dropped on the page: the same question
  reset(); answer['/api/music/upload'] = (p) => p.includes('replace=1') ? { ok: true, replaced: true, music: { title: 'Pack two' } } : { ok: true, ask };
  const dt = new DataTransfer(); dt.items.add(new File(['x'], 'Pack.hodmusic')); document.dispatchEvent(new DragEvent('drop', { dataTransfer: dt, bubbles: true, cancelable: true }));
  for (let i = 0; i < 50 && !/replaced in the list/.test(said()); i++) await nap(100);
  ok('dropped: asked, then replaced', asked.length === 1 && calls.filter((c) => c[0].startsWith('/api/music/upload')).length === 2 && /replaced in the list/.test(said()), [calls, said()]);
  reset(); answer['/api/music/add'] = () => ({ ok: true, music: { title: 'New pack' } }); await $('btn-music-add').onclick();
  ok('a new pack: no question', !asked.length && /Added the music pack New pack/.test(said()), said());

  // Update of OpenHoD
  const view = { builds: [], targets: [{ id: 'this-pc', name: 'This PC', platform: 'windows-x64', ready: true, why: '' }], fork: true, saves: [], backups: [], update: { installed: { version: '0.7.0' }, newest: null } };
  let order = 'newer', bad = null;
  answer = { '/api/forkinstall/update': (p, b) => bad ? new Error(bad) : b.check ? { ok: true, from_version: '0.7.0', to_version: '0.8.0', order } : { ok: true, from_version: '0.7.0', to_version: '0.8.0', backup: 'D:\\OpenHoD\\update_backups\\1' }, '/api/forkinstall': () => view };
  await $('btn-fork-install').onclick(); reset();
  ok('Update can be pressed without a build of ours', !$('fi-apply').disabled && /choose the folder/i.test($('fi-state').textContent), $('fi-state').textContent);
  await $('fi-apply').onclick();
  ok('nothing picked: said so, nothing sent', !calls.length && /Choose the folder/.test($('fi-msg').textContent), $('fi-msg').textContent);
  $('fi-new').value = 'D:\\Downloads\\OpenHoD'; yes = false; await $('fi-apply').onclick();
  ok('picked: looked at, asked; no: nothing changes', calls.length === 1 && calls[0][1].check && /from 0.7.0 to 0.8.0/.test(asked[0]) && /Nothing was changed/.test($('fi-msg').textContent), [calls, asked]);
  reset(); yes = true; order = 'unknown'; await $('fi-apply').onclick();
  ok('which is newer is not known: the question says so', /nothing says which/.test(asked[0]), asked);
  ok('yes: updated from the picked folder', calls.some((c) => c[1] && c[1].sure && c[1].build === 'D:\\Downloads\\OpenHoD') && /Updated 0.7.0 to 0.8.0/.test($('fi-msg').textContent) && !$('fi-new').value, [calls, $('fi-msg').textContent]);
  reset(); bad = 'this OpenHoD build is not whole'; $('fi-new').value = 'D:\\x'; await $('fi-apply').onclick();
  ok('refused: the reason is shown, nothing asked', !asked.length && $('fi-msg').textContent === bad && $('fi-new').value === 'D:\\x', $('fi-msg').textContent);
  $('dlg-forkinstall').close();

  // the Mod log's Reload row
  let mods = []; answer = { '/api/hodmods/reloadable': () => ({ mods }), '/api/proxylog': () => ({ lines: [], offset: 0, file: 'x', exists: false }) };
  $('btn-log').onclick(); await nap(300);
  ok('no mod with Debug mode: no Reload row', getComputedStyle($('lg-reload-row')).display === 'none' && !$('lg-reload').offsetHeight);
  $('dlg-log').close(); mods = [{ id: 'm', title: 'My mod', when: 'stage' }]; $('btn-log').onclick(); await nap(300);
  ok('one with it: the row, with the mod', $('lg-reload').offsetHeight > 0 && $('lg-reload-mod').options.length === 1);
  return out;
})()"""


def main():
    fails, proc, edge = 0, None, None
    lp, dbg = free_port(), free_port()
    profile, data = tempfile.mkdtemp(prefix="updates-edge-"), tempfile.mkdtemp(prefix="updates-data-")
    launcher = os.path.join(data, "launch_loader.py")
    with open(launcher, "w", encoding="utf-8") as f:
        f.write(LAUNCHER % {"tools": TOOLS, "data": os.path.join(data, "loader_data"), "port": str(lp)})
    try:
        proc = subprocess.Popen([sys.executable, launcher], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        base = "http://127.0.0.1:%d" % lp
        rows = [["the Mod Loader starts", wait_for(base + "/") is not None, ""]]
        if rows[0][1]:
            edge = subprocess.Popen([next(b for b in EDGE if os.path.isfile(b)), "--headless=new", "--disable-gpu",
                                     "--remote-debugging-port=%d" % dbg, "--user-data-dir=" + profile, "--window-size=1400,1000", "about:blank"],
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            tabs = json.loads(wait_for("http://127.0.0.1:%d/json/list" % dbg) or b"[]")
            ws = WS(next(t for t in tabs if t.get("type") == "page")["webSocketDebuggerUrl"])
            ws.call("Page.enable")
            ws.call("Page.navigate", url=base + "/")
            time.sleep(2)
            r = ws.call("Runtime.evaluate", expression=SUITE, awaitPromise=True, returnByValue=True)
            v = (r.get("result") or {}).get("value")
            rows += v if isinstance(v, list) else [["the suite ran", False, str(r)[:600]]]
        for name, good, detail in rows:
            print(("ok   " if good else "FAIL ") + name + ("" if good else " " + detail))
            fails += not good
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
    print("%s: %d failed" % ("FAIL" if fails else "PASS", fails))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
