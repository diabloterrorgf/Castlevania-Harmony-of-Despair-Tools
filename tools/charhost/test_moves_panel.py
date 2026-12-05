"""The Moves panel (tools/editor/static/charbuild_moves.js) in headless Edge, on its own: the move library's real catalog
(movelib.catalog) behind a mocked /api/charbuild/moves, no server. Checks the cards, the slot meter, picking, the
trigger clash, the param sliders, and that set() / value() round-trip a parts file's "moves" list.
usage: python -I tools/charhost/test_moves_panel.py"""
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from charhost import movelib   # noqa: E402

EDGE = [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"]
JS = os.path.join(os.path.dirname(HERE), "editor", "static", "charbuild_moves.js")

SUITE = r"""
(async () => {
  const out = [], ok = (n, c, i) => out.push([n, !!c, i === undefined ? '' : String(i)]);
  const wait = ms => new Promise(r => setTimeout(r, ms));
  const el = document.getElementById('host');
  let frame = 'simon', changes = 0;
  try {
    await CharMoves.mount(el, {frame: () => frame, anims: () => ['stand', 'walk', 'crouch'], change: () => changes++});
    const cards = el.querySelectorAll('input[data-on]');
    ok('one card per move', cards.length === CAT.moves.length, cards.length);
    ok('slot meter 0 of 16 on simon', /0 of 16 script slots/.test(el.textContent));
    const on = id => el.querySelector('input[data-on="' + id + '"]');
    const fire = (n, type) => n.dispatchEvent(new Event(type || 'change', {bubbles: true}));
    on('slide').checked = true; fire(on('slide'));
    ok('picking a move: value() has it with no extras', JSON.stringify(CharMoves.value()) === '[{"id":"slide"}]',
       JSON.stringify(CharMoves.value()));
    ok('the change callback ran', changes === 1, changes);
    ok('slot meter 1 of 16', /1 of 16 script slots/.test(el.textContent));
    const tr = el.querySelector('select[data-trig="slide"]');
    tr.value = 'rb'; fire(tr);
    ok('a trigger change shows in value()', CharMoves.value()[0].trigger === 'rb', JSON.stringify(CharMoves.value()));
    on('dodge_roll').checked = true; fire(on('dodge_roll'));
    const dr = el.querySelector('select[data-trig="dodge_roll"]');
    const rbOpt = [...dr.options].find(o => o.value === 'rb');
    ok('a trigger another move took is disabled', rbOpt && rbOpt.disabled, rbOpt && rbOpt.textContent);
    ok('a move picked with its trigger taken gets a free one', CharMoves.value()[1].trigger &&
       CharMoves.value()[1].trigger !== 'rb' && dr.value === CharMoves.value()[1].trigger, JSON.stringify(CharMoves.value()));
    const sl = el.querySelector('input[data-m="slide"][data-p="speed"]');
    sl.value = '4.5'; fire(sl, 'input');
    ok('a slider change shows in value()', CharMoves.value()[0].params && CharMoves.value()[0].params.speed === 4.5 && CharMoves.value()[1].id === 'dodge_roll',
       JSON.stringify(CharMoves.value()[0]));
    const an = el.querySelector('select[data-anim="slide"]');
    an.value = '2'; fire(an);
    ok('an animation pick shows in value()', CharMoves.value()[0].anims && CharMoves.value()[0].anims.slide === 2);
    const list = [{id: 'uppercut', params: {rise: 500}, trigger: 'rb', anims: {rise: 1}}, {id: 'counter'}];
    CharMoves.set(list);
    ok('set() then value() round-trips', JSON.stringify(CharMoves.value()) === JSON.stringify(list),
       JSON.stringify(CharMoves.value()));
    CharMoves.set([{id: 'nope'}, {id: 'slide'}]);
    ok('set() skips a move not in the library', JSON.stringify(CharMoves.value()) === '[{"id":"slide"}]');
    CharMoves.set([{id: 'slide', anims: {slide: 7}}]);
    ok('a loaded pick waits for its own body (set keeps it)', CharMoves.value()[0].anims && CharMoves.value()[0].anims.slide === 7);
    CharMoves.refresh();
    ok('refresh: a pick past the body animations goes back to auto', JSON.stringify(CharMoves.value()) === '[{"id":"slide"}]',
       JSON.stringify(CharMoves.value()));
    frame = 'tiny';
    CharMoves.set([{id: 'slide'}, {id: 'uppercut'}]);
    ok('a full frame greys the other state moves', on('dash_tackle').disabled && !on('backdash_triple').disabled,
       on('dash_tackle').disabled + '/' + on('backdash_triple').disabled);
    ok('slot meter 2 of 2', /2 of 2 script slots/.test(el.textContent));
    // native moves from another character (nativemoves.py)
    frame = 'simon';
    CharMoves.set([]);
    const q = s => el.querySelector(s);
    ok('the native picker lists the donors', q('select[data-nat-from]') &&
       q('select[data-nat-from]').options.length === new Set(CAT.natives.map(e => e.from)).size);
    q('select[data-nat-from]').value = 'simon'; fire(q('select[data-nat-from]'));
    ok('Simon\'s whip is offered, marked tested', [...q('select[data-nat-state]').options].some(o => o.value === '23' &&
       !/not tested/.test(o.textContent)), q('select[data-nat-state]').innerHTML);
    q('select[data-nat-trig]').value = 'up-x'; fire(q('select[data-nat-trig]'));
    q('button[data-nat-add]').click();
    ok('Add: value() has the native entry', JSON.stringify(CharMoves.value()) ===
       '[{"native":{"from":"simon","state":23},"trigger":"up-x"}]', JSON.stringify(CharMoves.value()));
    ok('it takes a slot: 1 of 16', /1 of 16 script slots/.test(el.textContent));
    ok('the same move again: Add disabled', q('button[data-nat-add]').disabled);
    ok('its input is taken for the library\'s moves', [...el.querySelectorAll('select[data-trig]')].length === 0 &&
       on('uppercut') && !on('uppercut').disabled);
    on('uppercut').checked = true; fire(on('uppercut'));
    ok('a library move picked after it avoids Up + X', CharMoves.value()[0].id === 'uppercut' &&
       CharMoves.value()[0].trigger === 'rb' && CharMoves.value()[1].native, JSON.stringify(CharMoves.value()));
    const an2 = q('select[data-nat-anim="0"][data-k="187"]');
    an2.value = '1'; fire(an2);
    ok('a native move\'s animation pick shows in value()', CharMoves.value()[1].anims && CharMoves.value()[1].anims['187'] === 1,
       JSON.stringify(CharMoves.value()[1]));
    q('button[data-nat-del="0"]').click();
    ok('Remove takes it out', JSON.stringify(CharMoves.value()) === '[{"id":"uppercut","trigger":"rb"}]', JSON.stringify(CharMoves.value()));
    const nlist = [{id: 'slide'}, {native: {from: 'simon', state: 23}, trigger: 'rb', anims: {'187': 2}}];
    CharMoves.set(nlist);
    ok('set() then value() round-trips a native move', JSON.stringify(CharMoves.value()) === JSON.stringify(nlist),
       JSON.stringify(CharMoves.value()));
    CharMoves.set([{native: {from: 'jonathan', state: 23}}, {native: {from: 'simon', state: 23}, trigger: 'nope'}]);
    ok('set() skips a native move not offered and fixes a bad input', JSON.stringify(CharMoves.value()) ===
       '[{"native":{"from":"simon","state":23},"trigger":"up-x"}]', JSON.stringify(CharMoves.value()));
    frame = 'tiny';
    CharMoves.set([{id: 'slide'}, {id: 'uppercut'}]);
    ok('a full frame: Add disabled, no free slot', q('button[data-nat-add]').disabled && /2 of 2 script slots/.test(el.textContent) &&
       /no free slot/.test(el.textContent));
  } catch (e) {
    ok('no exception', false, e.stack || e);
  }
  document.getElementById('out').textContent = 'RESULT ' + JSON.stringify(out);
})();
"""


def run_page(url, profile):
    """Headless Edge over CDP (cdpshot.WS, as run_suites.py): the page's #out text once the suite wrote it."""
    import socket
    import time
    import urllib.request
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "docs", "start_here", "enemy_maker_scripts"))
    from cdpshot import WS, tie_children_to_me
    tie_children_to_me()   # (Edge's child processes end with this test)
    sk = socket.socket()
    sk.bind(("127.0.0.1", 0))
    port = sk.getsockname()[1]
    sk.close()
    exe = next(b for b in EDGE if os.path.isfile(b))
    edge = subprocess.Popen([exe, "--headless=new", "--disable-gpu", "--remote-debugging-port=%d" % port,
                             "--user-data-dir=" + profile, "about:blank"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        t = None
        for _ in range(150):
            try:
                t = next(x for x in json.load(urllib.request.urlopen("http://127.0.0.1:%d/json/list" % port, timeout=2))
                         if x.get("type") == "page")
                break
            except Exception:  # noqa: BLE001
                time.sleep(0.2)
        if not t:
            return None
        ws = WS(t["webSocketDebuggerUrl"])
        ws.call("Page.navigate", url=url)
        for _ in range(100):
            time.sleep(0.2)
            r = ws.call("Runtime.evaluate", expression="(document.getElementById('out')||{}).textContent||''")
            v = (r.get("result") or {}).get("value") or ""
            if v.startswith("RESULT"):
                return v
        return None
    finally:
        edge.kill()
        edge.wait()


def main():
    from charhost import nativemoves
    cat = {"moves": movelib.catalog(), "triggers": movelib.TRIGGERS, "natives": nativemoves.catalog(),
           "slots": {"simon": 16, "jonathan": 9, "tiny": 2}}
    with open(JS, encoding="utf-8") as f:
        js = f.read()
    page = ("<!doctype html><meta charset='utf-8'><div id='host'></div><pre id='out'></pre><script>"
            "const CAT = %s;\nwindow.fetch = async () => ({ok: true, status: 200, json: async () => CAT});\n</script>"
            "<script>%s</script><script>%s</script>") % (json.dumps(cat), js, SUITE)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        p = os.path.join(d, "page.html")
        with open(p, "w", encoding="utf-8") as f:
            f.write(page)
        text = run_page("file:///" + p.replace("\\", "/"), os.path.join(d, "u"))
    m = re.search(r"RESULT (\[.*\])", text or "", re.S)
    if not m:
        print("FAIL  no result from the page: %r" % (text or "")[:500])
        return 1
    res = json.loads(m.group(1))
    bad = 0
    for name, good, info in res:
        print(("ok    " if good else "FAIL  ") + name + ("" if good or not info else "  (" + info + ")"))
        bad += not good
    print("%d passed, %d failed" % (len(res) - bad, bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
