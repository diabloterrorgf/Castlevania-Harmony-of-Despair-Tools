"""Headless Edge check of the Mod Loader's details-page character lines (CHARACTER_SLOTS §8 S7, UUID_IDENTITY §12 D4):
charLines() in static/loader.js renders a mod's characters with their id on this start, "it prefers N", the bench text,
"No seat for ..." with the reason, the short UUID and a Copy button that reaches the status line. Also the online
room's character mark: renderOnline() puts steamtunnel.char_lines' words under the other player's name, never under
your own. Starts the Mod Loader
on a spare port (own PID, stopped at the end); nothing is installed or written. Closes C-loader-character-mod-ids
(offline half).

  py -3.12 -I tools/modloader/test_charids_page.py
"""
import json
import os
import shutil
import sys
import tempfile
import time
import urllib.request
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "docs", "start_here", "enemy_maker_scripts"))
sys.path.insert(0, TOOLS)
from modloader import steamtunnel  # noqa: E402
from cdpshot import WS, EDGE  # noqa: E402
from test_charviewer_page import free_port, wait_for  # noqa: E402

PY = sys.executable
fails = []


def check(c, w):
    print(("ok   " if c else "FAIL ") + w)
    if not c:
        fails.append(w)


JS = r"""
(async () => {
  const U = 'a7d99a26-f2e1-4c2b-b4da-0ab2b0cb0676';
  const mk = (o) => Object.assign({uuid: U, short: 'a7d99a26', name: 'Nathan Graves', seat: null, bench: null, swap: [],
                                   preferred: null, pin: null, no_seat: null}, o);
  const out = {};
  const html = (cs) => charLines({characters: cs});
  out.seated = html([mk({seat: 13, preferred: 13})]);
  out.prefers = html([mk({seat: 14, preferred: 13})]);
  out.pin = html([mk({seat: 12, pin: 12})]);
  out.bench = html([mk({bench: 17, swap: [12, 13]})]);
  out.noseat = html([mk({no_seat: 'all character seats (12-15) are in use by <b>Al</b>'})]);
  out.off = html([mk({})]);
  out.none = charLines({});
  // (the page's own start-up notes, e.g. a configured game's install note, land on the status line late: wait until
  // it has stayed the same for 1.5 s, so none overwrites the Copy's text)
  for (let i = 0, last = null, same = 0; i < 100 && same < 15; i++) {
    const t = document.getElementById('status').textContent;
    same = t === last ? same + 1 : 0; last = t;
    await new Promise(r => setTimeout(r, 100));
  }
  const box = document.createElement('li'); box.dataset.hm = 'zz-test'; box.innerHTML = out.seated; document.getElementById('mods').appendChild(box);
  box.querySelector('[data-copy]').click();
  for (let i = 0; i < 40 && !document.getElementById('status').textContent.includes(U); i++) await new Promise(r => setTimeout(r, 100));
  out.afterCopy = document.getElementById("status").textContent;
  out.copyAttr = box.querySelector('[data-copy]').dataset.copy;
  const row = (o) => Object.assign({address: '127.66.0.1', placed: true, me: false, host: false, lacks: null,
                                   characters: [], ping: 20}, o);
  renderOnline({steam: {dll: true, running: true, signed_in: true}, phase: 'joined', code: 'X', own_address: '1',
    players: [row({name: 'Me', me: true, host: true, characters: __MARKS__}),
              row({name: 'Other', address: '127.66.0.2', characters: __MARKS__})]});
  out.rows = Array.from(document.querySelectorAll('#on-players tr')).map((tr) => ({
    first: tr.cells[0].textContent, marks: Array.from(tr.cells[0].querySelectorAll('div.warn')).map((d) => d.textContent)}));
  return JSON.stringify(out);
})()
"""


def main():
    lp, dbg = free_port(), free_port()
    proc = edge = None
    profile = tempfile.mkdtemp(prefix="hodcid-suite-")
    try:
        proc = subprocess.Popen([PY, "-I", os.path.join(TOOLS, "modloader", "modloader.py"), "--no-browser", "--port", str(lp)],
                                cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        base = "http://127.0.0.1:%d" % lp
        check(wait_for(base + "/") is not None, "the Mod Loader serves /")
        browser = next(b for b in EDGE if os.path.isfile(b))
        edge = subprocess.Popen([browser, "--headless=new", "--disable-gpu", "--remote-debugging-port=%d" % dbg,
                                 "--user-data-dir=" + profile, "--window-size=1400,900", "about:blank"],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        target = None
        for _ in range(100):
            try:
                target = next(t for t in json.load(urllib.request.urlopen("http://127.0.0.1:%d/json/list" % dbg, timeout=2))
                              if t.get("type") == "page")
                break
            except Exception:  # noqa: BLE001
                time.sleep(0.2)
        ws = WS(target["webSocketDebuggerUrl"])
        ws.call("Page.enable")
        ws.call("Page.navigate", url=base + "/")
        for _ in range(100):
            r = ws.call("Runtime.evaluate", expression="typeof charLines", returnByValue=True)
            if r.get("result", {}).get("value") == "function":
                break
            time.sleep(0.3)
        mine = steamtunnel.setup_summary([], [{"id": "hero", "sha256": "b" * 64, "title": "Hero", "_chars": [[
            "00000000-0000-4000-8000-000000000001", 13, "Hero"]]}])
        theirs = steamtunnel.setup_summary([], [{"id": "villa", "sha256": "c" * 64, "title": "Villa", "_chars": [[
            "00000000-0000-4000-8000-000000000002", 13, "<i>Villa</i>"]]}])
        marks = steamtunnel.char_lines(mine, steamtunnel.read_summary(json.dumps(theirs)))
        r = ws.call("Runtime.evaluate", expression=JS.replace("__MARKS__", json.dumps(marks)), awaitPromise=True, returnByValue=True, timeout=30000)
        val = r.get("result", {}).get("value")
        if not isinstance(val, str):
            check(False, "no result: %s" % str(r)[:400])
            return 1
        o = json.loads(val)
        U = "a7d99a26-f2e1-4c2b-b4da-0ab2b0cb0676"
        check("Character Nathan Graves: id 13 on this start" in o["seated"] and ">a7d99a26<" in o["seated"]
              and 'data-copy="%s"' % U in o["seated"] and ">Copy<" in o["seated"], "seated: name, id on this start, short uuid, Copy button")
        check("(it prefers" not in o["seated"], "seated at its preferred id: no 'prefers' note")
        check("id 14 on this start (it prefers 13)" in o["prefers"], "seated elsewhere: 'it prefers 13'")
        check("id 12 on this start (kept at this id this release)" in o["pin"], "pinned id text")
        check("on the bench this start (id 17): swap it in on seat 12 or 13 on the character-select screen" in o["bench"],
              "bench text with the swap seats")
        check("No seat for Nathan Graves: all character seats (12-15) are in use by &#60;b&#62;Al&#60;/b&#62;" in o["noseat"]
              and "no seat" in o["noseat"], "no seat: the reason shown, escaped")
        check("gets an id 12-15 when it is on" in o["off"] and "No seat for" not in o["off"], "mod off: no id, no reason")
        check(o["none"] == "", "no characters: nothing drawn")
        check(o["copyAttr"] == U and ("Copied " + U in o["afterCopy"] or "UUID: " + U in o["afterCopy"]),
              "the Copy button reaches the status line with the full uuid")
        rows = o["rows"]
        check(len(marks) == 1 and "you don't have: <i>Villa</i> (id 13); your game shows Hero in its place" in marks[0],
              "char_lines words the other player's character (%s)" % marks)
        check(len(rows) == 2 and rows[1]["first"].startswith("Other") and rows[1]["marks"] == marks,
              "online room: the mark is under the other player's name, escaped (%s)" % rows)
        check(rows[0]["marks"] == [], "online room: no mark under your own name")
    finally:
        for p in (edge, proc):
            if p:
                p.terminate()
                try:
                    p.wait(10)
                except Exception:  # noqa: BLE001
                    p.kill()
        shutil.rmtree(profile, ignore_errors=True)
    print("failures:", len(fails))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
