"""host-module-func lookups on the real player-module libraries (harmonyrecomp_dll<Name>.dll next to the game exe).

  .venv/Scripts/python.exe -I tools/hodlib/test_module_func_map.py
Only with the installed game (gamepaths.detect(), paths.json) or the tests' own (gamefiles.TEST_EXE; the
stock v0.6.0 builds with run_all_tests.py --old-build): skipped otherwise. The libraries are only read. For every module in hodmod.MODULES:
its library is found, its function map starts at the module's code start and stays inside its code, the first
function resolves, and every mapped function gets bounds (about a third are leaf functions with no .pdata entry:
before 2026-12-02 the loader called them "not found", Dana's dllShanoa report). Then Dana's five Shanoa weapon-glyph
writes go through resolve_host as the Mod Loader does (the built-in Charlotte triple jump, checked here until
2026-12-05, is a behaviour script now: no code writes).
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from hodlib import enemyproxy, gamepaths, hodmod  # noqa: E402
from hodlib import gamefiles  # noqa: E402

FAILS = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        FAILS.append(what)


# Dana's group (HoD_loader_issue_dllShanoa.md, 2026-12-01): guest function, pattern, offset, host rva of the function
SHANOA = [
    (0x83251310, "3D 8A 00 00 00 0F 94 81 3E 01 00 00 0F 86", 1, 0xAE60),
    (0x832513A8, "81 FA 8A 00 00 00 0F 94 81 3E 01 00 00 0F 97", 2, 0xB020),
    (0x83251680, "3D 8A 00 00 00 0F 87 F0 01 00 00", 1, 0xC210),
    (0x832518D8, "3D 8A 00 00 00 0F 87 F0 01 00 00", 1, 0xCED0),
    (0x83251BA0, "3D 8A 00 00 00 0F 87 F0 01 00 00", 1, 0xDFF0),
]


def games():
    out = []
    exe = gamepaths.detect().get("exe")
    if exe and os.path.isfile(exe):
        if "game_fresh_v060" in os.path.normpath(exe).replace("\\", "/").split("/"):
            print("skip paths.json's game: it is game_fresh_v060 (never used for tests)")
        else:
            out.append(exe)
    for stock in (gamefiles.TEST_EXE,) + ((os.path.join(gamefiles.STOCK_TAG, "harmonyrecomp.exe"),) if gamefiles.OLD_BUILD else ()):
        if os.path.isfile(stock) and not any(gamepaths.same_file(stock, g) for g in out):
            out.append(stock)
    return out


def modules(exe):
    for m, (_ib, _isz, cs, csz) in sorted(hodmod.MODULES.items()):
        try:
            name, e = hodmod.module_library(exe, m)
        except hodmod.PatchError as err:
            check(False, "%s: %s" % (m, err))
            continue
        first = e.host_func(cs, cs)
        check(first is not None, "%s: %s has a function map from %08X" % (m, name, cs))
        if first is None:
            continue
        fm = e._funcs[cs]
        gs = sorted(fm)
        check(gs[0] == cs and gs[-1] < cs + csz, "%s: its %d functions are inside its code (%08X-%08X)"
              % (m, len(gs), gs[0], gs[-1]))
        b = e.func_bounds(cs, cs)
        check(b is not None and b[0] == first, "%s: the first function %08X resolves (host %X)" % (m, cs, first))
        starts = sorted(fm.values())
        bad = []
        for g in gs:
            r = e.func_bounds(g, cs)
            if not r or r[0] != fm[g] or not e.executable(r[0], r[1] - r[0]) or \
                    any(r[0] < s < r[1] for s in starts):
                bad.append(g)
        leaf = sum(1 for g in gs if e.func_range(fm[g]) is None)
        check(not bad, "%s: every mapped function has bounds (%d leaf ones without .pdata)%s"
              % (m, leaf, "" if not bad else ", not: " + " ".join("%08X" % g for g in bad[:8])))


def resolve(e, wid, module, guest, aob, offset, expect, of=1, occurrence=1):
    t = hodmod._target({"kind": "host-module-func", "module": module, "guest_func": "0x%08X" % guest, "aob": aob,
                        "offset": offset, "of": of, "occurrence": occurrence}, wid, len(expect))
    return hodmod.resolve_host(e, None, {"id": wid, "target": t, "expect": expect})


def shanoa(exe):
    _name, e = hodmod.module_library(exe, "dllshanoa.dll")
    for guest, aob, off, want in SHANOA:
        b = e.func_bounds(guest, 0x83250000)
        try:
            got = resolve(e, "w%08x" % guest, "dllShanoa.dll", guest, aob, off, b"\x8A")
        except hodmod.PatchError as err:
            got = str(err)
        ok = isinstance(got, int) and b is not None and b[0] == want and b[0] <= got < b[1]
        check(ok, "Shanoa %08X: function at %s (want %X), byte at %s" % (
            guest, "%X" % b[0] if b else "-", want, "%X" % got if isinstance(got, int) else got))


def main():
    found = games()
    if not found:
        print("skip: no installed game found (paths.json)")
        return 0
    for exe in found:
        print("== %s" % exe)
        modules(exe)
        if not enemyproxy.is_fork(exe):   # (the writes patch the stock build's code; OpenHoD takes none)
            shanoa(exe)
    print("\n%d failed" % len(FAILS) if FAILS else "\nall passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
