"""Microsoft's Visual C++ Runtime missing, too old or there (hodlib/msruntime.py, static/msruntime.js), with a folder standing in for System32:
nothing is installed, removed or downloaded, and no browser opens. Offline part, then headless Edge on the Mod Loader's page.
  .venv/Scripts/python.exe -I tools/modloader/test_msruntime.py [--shots FOLDER]"""
import os
import shutil
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_first_openhod as first  # noqa: E402
from hodlib import chapterpack, gamepaths, msruntime as ms, pckit  # noqa: E402
from modloader import modloader as ml  # noqa: E402

check, SYSTEM = first.check, os.path.join(os.environ.get("SystemRoot", ""), "System32")


def refusal(f, *a, **k):
    try:
        f(*a, **k)
    except (chapterpack.PackError, ValueError) as e:
        return str(e)
    return "not refused"


def offline(tmp):
    folder, game = os.path.join(tmp, "system"), os.path.join(tmp, "game")
    os.makedirs(folder), os.makedirs(game)
    os.environ["HOD_MSRUNTIME_FOLDER"] = folder
    exe = os.path.join(game, "x.exe")
    check(ms.problem() == ms.MISSING == ms.problem(exe), "none of the four: missing", ms.problem())
    for n in ms.FILES:
        shutil.copy(os.path.join(SYSTEM, n), folder)
    check(ms.problem() == "", "all four: nothing is said", ms.problem())
    os.remove(os.path.join(folder, ms.FILES[1]))
    check(ms.problem() == ms.MISSING, "one of them gone: missing", ms.problem())
    shutil.copy(os.path.join(SYSTEM, ms.FILES[1]), game)
    check(ms.problem(exe) == "" and ms.problem() == ms.MISSING, "... beside the program it counts for that program only")
    with open(os.path.join(folder, ms.FILES[1]), "wb") as f:
        f.write(b"MZ")
    check(ms.problem() == ms.MISSING, "a damaged one is none", ms.problem())
    shutil.copy(os.path.join(SYSTEM, ms.FILES[1]), folder)
    needed, wine = ms.NEEDED, gamepaths.under_wine
    ms.NEEDED = (99, 0)
    check(ms.problem() == ms.TOO_OLD, "an older one than our programs need: said so", ms.problem())
    check(ms.problem(exe) == ms.BESIDE % ms.FILES[1], "an old one beside the program: named, as no download helps", ms.problem(exe))
    gamepaths.under_wine = lambda: True
    check(ms.problem() == "", "Wine and Proton have their own: nothing is asked")
    ms.NEEDED, gamepaths.under_wine = needed, wine
    check(all(ms.THEIRS.match(n) for n in ms.FILES) and not ms.THEIRS.match("msvcp140-a4c2229bdc2a2a630acdc095b4d86008.dll") and not ms.THEIRS.match("rexbase.dll"),
          "the files that must not ship are known by name")
    check(all(t.endswith(ms.NAME + ".") and t.startswith("Windows needs") for t in (ms.MISSING, ms.TOO_OLD)), "both sentences are ones msruntime.js knows")
    check(ms.URL.startswith("https://aka.ms/"), "Microsoft's own address")
    shutil.rmtree(folder)
    check(refusal(ml._platform_check, exe).endswith(ms.MISSING), "a start is refused with the sentence", refusal(ml._platform_check, exe))
    from modloader import pc_make
    kit, pc_make.find_kit = pc_make.find_kit, lambda: tmp
    check(refusal(ml.make_game_route, {"action": "make", "dest": os.path.join(tmp, "new"), "folder": tmp}) == ms.MISSING and not os.path.exists(os.path.join(tmp, "new")),
          "Make OpenHoD too, and nothing is begun")
    pc_make.find_kit = kit
    from editor import enemymaker
    check(refusal(enemymaker.preview_start, {}, 0).endswith(ms.MISSING), "the Enemy Maker's preview too")
    whole, pckit.missing = pckit.missing, lambda p: ""
    check(pckit.with_game({})["missing"] == ms.MISSING, "a module that would be built: the reason", pckit.with_game({})["missing"])
    pckit.missing = whole


# The button "installs": the server copies the four files into the folder that stands in for System32.
MORE = '''import shutil
os.environ["HOD_MSRUNTIME_FOLDER"] = %r
def _got():
    for n in ml.msruntime.FILES:
        shutil.copy(os.path.join(%r, n), os.environ["HOD_MSRUNTIME_FOLDER"])
    return True
ml.msruntime.open_download = _got
'''
STEP = first.HEAD + r"""
  const seen = () => [...$('dlg-openhod').querySelectorAll('button, input')].filter((e) => e.offsetParent).map((e) => e.id || e.className.split(' ').pop()).join();
  ok('first of all what Windows lacks, alone', seen() === 'ms-get,ms-again,oh-later' && /small part from Microsoft/.test($('oh-runtime').innerText), seen());
  $('dlg-openhod').querySelector('.ms-again').click();
  ok('Check again: not there yet, said', await until(() => /doesn't have it yet/.test($('oh-runtime').innerText)), $('oh-runtime').innerText);
  await refresh(); await sleep(300);
  ok('... the page\'s own looks leave it as it is', /doesn't have it yet/.test($('oh-runtime').innerText));
"""
LATER = STEP + r"""
  $('oh-later').click();
  ok('Later: the two choices', seen() === 'oh-install,oh-have', seen());
  await refresh(); await sleep(300);
  ok('... and it stays away', seen() === 'oh-install,oh-have', seen());
  await api('/api/makegame', { action: 'make', folder: 'x', dest: 'Q:\\none' }).catch((e) => ok('Make OpenHoD is refused with the sentence', /Visual C\+\+ Runtime\.$/.test(e.message), e.message));
  ok('... and the same button is there', $('dlg-msruntime') && $('dlg-msruntime').open && !!$('dlg-msruntime').querySelector('.ms-get').offsetParent);
  $('dlg-msruntime').querySelector('menu button').click();
  ok('... Close', !$('dlg-msruntime').open);
  return out;
})()
"""
GET = STEP + r"""
  $('dlg-openhod').querySelector('.ms-get').click();
  ok('installed: it goes on by itself', await until(() => seen() === 'oh-install,oh-have'), seen());
  ok('... and the window stays for the choice', $('dlg-openhod').open && !L.state.runtime);
  return out;
})()
"""
START = first.HEAD.replace("$('dlg-openhod').open", "L.state.configured") + r"""
  ok('OpenHoD in use and the part gone: no window by itself', !$('dlg-openhod').open && !$('dlg-msruntime'));
  $('btn-play').click();
  ok('Start opens it', await until(() => $('dlg-msruntime') && $('dlg-msruntime').open) && /small part from Microsoft/.test($('dlg-msruntime').innerText), $('status').textContent);
  ok('... the status line says it too', await until(() => /was not started\. Windows needs/.test($('status').textContent)), $('status').textContent);
  $('dlg-msruntime').querySelector('menu button').click();
  $('btn-online').click(); await until(() => $('dlg-forkonline').open);
  $('fo-use-ip').click(); $('fo-name').value = 'Test'; $('fo-start').click();
  ok('Online opens it too', await until(() => $('dlg-msruntime').open), $('status').textContent);
  $('dlg-msruntime').querySelector('.ms-get').click();
  ok('installed: said by itself', await until(() => $('dlg-msruntime').querySelector('.ms-done')), $('dlg-msruntime').innerText);
  return out;
})()
"""


# The Level Editor and the Enemy Maker: their own server, with an empty folder for System32 (so nothing is ever started).
EDITOR = '''
def _editor():
    sys.argv = ["server.py", "--port", sys.argv[-1]]
    from editor import server
    server.PROJECTS, server.LIB = os.path.join(ml.DATA, "projects"), %r
    server.add_example_levels = lambda: []
    server.main()
ml.main = _editor
'''
EDITOR_PAGE = r"""
(async () => {
  const out = [], ok = (n, c, d) => out.push([n, !!c, d === undefined ? '' : String(d)]);
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const until = async (f) => { for (let i = 0; i < 100 && !f(); i++) await sleep(100); return !!f(); };
  await until(() => typeof msRuntime !== 'undefined' && (__READY__));
  const e = await __ASK__;
  ok('__NAME__: refused with the sentence', /Windows needs .*Visual C\+\+ Runtime\.$/.test(e), e);
  const d = document.getElementById('dlg-msruntime');
  ok('__NAME__: the window with the button', d && d.open && !!d.querySelector('.ms-get').offsetParent);
  d.querySelector('.ms-get').click();
  ok('__NAME__: installed: said by itself', await until(() => d.querySelector('.ms-done')), d.innerText);
  return out;
})()
"""


def main():
    shots = os.path.abspath(sys.argv[sys.argv.index("--shots") + 1]) if "--shots" in sys.argv else None
    if shots:
        os.makedirs(shots, exist_ok=True)
    if os.name != "nt":
        print("skip: Windows only")
        return 0
    tmp = tempfile.mkdtemp(prefix="hodmsrt-")
    try:
        offline(tmp)
        for name, suite, config in (("later", LATER, None), ("get", GET, None), ("start", START, lambda base, old: os.path.join(base, "Games", "OpenHoD", first.EXE))):
            folder = os.path.join(tmp, "system_" + name)
            os.makedirs(folder)
            first.page(tmp, name, suite, config=config, shot=os.path.join(shots, "runtime_step.png") if shots and name == "later" else None, more=MORE % (folder, SYSTEM))
        library = next((d for d in (os.path.join(first.ROOT, "library"), os.environ.get("HOD_TEST_LIBRARY") or "") if os.path.isfile(os.path.join(d, "index.json"))), None)
        if not library:
            print("skip: the editor's pages (no library: HOD_TEST_LIBRARY names one)")
        else:   # (its list only: nothing is written into the real one)
            os.makedirs(os.path.join(tmp, "library"))
            library = shutil.copy(os.path.join(library, "index.json"), os.path.join(tmp, "library")) and os.path.join(tmp, "library")
        for name, at, ready, ask in (("Play", "/", "typeof api === 'function'",
                                      "api('/api/play?stage=stage00_00', { method: 'POST', body: '{}' }).then(() => 'not refused', (x) => x.message)"),
                                     ("Preview in game", "/enemies", "typeof gpApi === 'function'", "gpApi('/api/enemylib/preview_in_game', {}).then((j) => j.error || 'not refused')")):
            if library:
                folder = os.path.join(tmp, "system_" + name.split()[0])
                os.makedirs(folder)
                first.page(tmp, name.split()[0].lower(), EDITOR_PAGE.replace("__READY__", ready).replace("__ASK__", ask).replace("__NAME__", name), at=at,
                           more=MORE % (folder, SYSTEM) + EDITOR % library)
    finally:
        for _ in range(20):
            shutil.rmtree(tmp, ignore_errors=True)
            if not os.path.exists(tmp):
                break
            time.sleep(0.3)
    print("FAILED: %d" % len(first.FAILS) if first.FAILS else "all passed")
    return 1 if first.FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
