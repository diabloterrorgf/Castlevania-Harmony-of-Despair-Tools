"""Offline test of the Mod Loader's behaviour budget meter (hodmods.Mods.parse_budget / budget_meter / proxy_notes):
the HoD proxy's "budget" lines (docs/research/behaviour_api/LOADER_CONTRACT_2026-11-29.md §2) in a temp game folder's
hodmods\\hodproxy.log. No game.

  .venv/Scripts/python.exe -I tools/modloader/test_budgetmeter.py
"""
import os
import shutil
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
sys.path.insert(0, HERE)
from hodmods import Mods  # noqa: E402

ok = fails = 0


def check(cond, what):
    global ok, fails
    if cond:
        ok += 1
    else:
        fails += 1
        print("FAIL:", what)


LOG = """hodproxy: dxgi.dll proxy for HarmonyRecomp enemy modules
behaviour: self-check passed (Lua 5.4.7, WebAssembly wasm3 0.5.0)
features: warning: refectio: hooked on a build it was not made for
rod: budget warning: owner=player 2 pct=80 top=spawn
rod: budget peak: owner=player 2 pct=81 lua=810000/1000000 wasm=0/4000000 top=spawn
rod: budget peak: owner=global pct=12 lua=120000/1000000 wasm=4000/4000000 top=timer
calm: budget peak: owner=global pct=49 lua=490000/1000000 wasm=0/4000000 top=frame
calm: budget peak: owner=player 1 pct=30 lua=300000/1000000 wasm=0/4000000 top=tick
mid: budget peak: owner=player 1 pct=50 lua=500000/1000000 wasm=0/4000000 top=hurt
edge: budget peak: owner=player 1 pct=75 lua=1/1000000 wasm=3000000/4000000 top=frame
beam: budget warning: owner=player 1 pct=90 top=frame
beam: budget over: owner=player 1 pct=104 top=frame
beam: turned off for the rest of this start: the per-frame budget (4,000,000 WebAssembly ops for one owner)
beam: budget over: owner=player 3 pct=150 top=tick
spam: budget peak: owner=global pct=5 lua=50000/1000000 wasm=0/4000000 top=frame
spam: budget lines capped (32 KB) this start
only: budget lines capped (32 KB) this start
Bad_Id: budget peak: owner=global pct=99 lua=1/1000000 wasm=0/4000000 top=frame
junk: budget peak: owner=someone pct=99 top=frame
junk: budget peak: owner=global pct=abc top=frame
"""


def main():
    lines = LOG.splitlines()
    b = Mods.parse_budget(lines)
    check(set(b) == {"rod", "calm", "mid", "edge", "beam", "spam", "only"}, "mods seen: %r" % sorted(b))
    r = b["rod"]
    check(r["pct"] == 81 and r["owner"] == "player 2" and r["top"] == "spawn" and r["level"] == "red",
          "rod: highest line, player owner with a space: %r" % r)
    check(r["lua"] == [810000, 1000000] and r["wasm"] == [0, 4000000], "rod: figures from its highest peak: %r" % r)
    check(r["warned"] and not r["over"] and not r["capped"], "rod: warned, not over: %r" % r)
    c = b["calm"]
    check(c["pct"] == 49 and c["level"] == "green" and c["owner"] == "global" and c["top"] == "frame", "calm: %r" % c)
    check(c["lua"] == [490000, 1000000] and not c["warned"], "calm: figures of the 49%% peak: %r" % c)
    check(b["mid"]["level"] == "yellow" and b["edge"]["level"] == "yellow", "50 and 75 are yellow")
    check(b["edge"]["wasm"] == [3000000, 4000000], "edge: WASM figures")
    be = b["beam"]
    check(be["level"] == "red" and be["over"] == {"owner": "player 1", "pct": 104, "top": "frame"},
          "beam: the first over is the reason: %r" % be)
    check(be["pct"] == 150 and be["lua"] is None and be["wasm"] is None and be["warned"], "beam: %r" % be)
    check(b["spam"]["capped"] and b["spam"]["pct"] == 5 and b["spam"]["level"] == "green", "spam: %r" % b["spam"])
    o = b["only"]
    check(o["capped"] and o["pct"] == 0 and o["owner"] is None and o["level"] == "green", "only the notice: %r" % o)
    check(Mods.parse_budget(["x: budget peak: owner=global pct=10 top=frame\r"]).get("x", {}).get("pct") == 10,
          "a peak without figures, CR at the end")
    check(Mods.parse_budget([]) == {}, "no lines")
    check([Mods.budget_level(p) for p in (0, 49, 50, 75, 76, 100)] == ["green", "green", "yellow", "yellow", "red", "red"],
          "levels")

    # (from a game folder: <exe folder>\hodmods\hodproxy.log, newer than the tools' proxy)
    tmp = tempfile.mkdtemp(prefix="budgetmeter_")
    try:
        exe = os.path.join(tmp, "harmonyrecomp.exe")
        open(exe, "wb").write(b"MZ")
        os.makedirs(os.path.join(tmp, "hodmods"))
        log = os.path.join(tmp, "hodmods", "hodproxy.log")
        with open(log, "w", encoding="utf-8", newline="\n") as f:
            f.write(LOG)
        later = time.time() + 3600
        os.utime(log, (later, later))
        Mods._pnote = None
        check(Mods.budget_meter(exe, "rod") and Mods.budget_meter(exe, "rod")["pct"] == 81, "budget_meter from the log")
        check(Mods.budget_meter(exe, "nope") is None and Mods.budget_meter(None, "rod") is None, "unknown mod, no game")
        notes = Mods.proxy_notes(exe)
        check(notes.get("refectio") == [("warning", "hooked on a build it was not made for")],
              "proxy_notes unchanged: %r" % notes)
        with open(log, "a", encoding="utf-8", newline="\r\n") as f:
            f.write("calm: budget over: owner=global pct=101 top=frame\n")
        os.utime(log, (later + 5, later + 5))
        check(Mods.budget_meter(exe, "calm")["level"] == "red", "a changed log is read again")
        os.utime(log, (1000, 1000))   # (older than the tools' proxy: an older proxy's log)
        from hodlib import enemyproxy
        if os.path.exists(enemyproxy.PROXY):
            check(Mods.budget_meter(exe, "calm") is None and Mods.proxy_notes(exe) == {}, "an old log is not used")
        os.remove(log)
        check(Mods.budget_meter(exe, "calm") is None and Mods.proxy_notes(exe) == {}, "no log")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    # (OpenHoD: no hodproxy.log; the engine's lines are in the game log, behind "openhod: ")
    tmp = tempfile.mkdtemp(prefix="budgetmeter_fk_")
    try:
        exe = os.path.join(tmp, "harmonyrecomp.exe")
        open(exe, "wb").write(b"MZ")
        open(os.path.join(tmp, "openhod.json"), "w").write("{}")
        os.makedirs(os.path.join(tmp, "logs"))
        with open(os.path.join(tmp, "logs", "harmonyrecomp.log"), "w", encoding="utf-8", newline="\n") as f:
            for ln in LOG.splitlines():
                f.write("2026-12-21 10:00:00 info mods t1 openhod: %s\n" % ln)
            f.write("2026-12-21 10:00:01 info x t1 other: calm: budget over: owner=global pct=500 top=frame\n")
        Mods._pnote = None
        old = Mods.LOADER_DATA
        Mods.LOADER_DATA = os.path.join(tmp, "nodata")
        try:
            m = Mods.budget_meter(exe, "rod")
            check(m and m["pct"] == 81, "OpenHoD: budget_meter from the game log: %r" % m)
            check(Mods.proxy_notes(exe).get("refectio") == [("warning", "hooked on a build it was not made for")],
                  "OpenHoD: proxy_notes from the game log")
            check(Mods.budget_meter(exe, "calm")["pct"] == 49, "OpenHoD: lines without the head are skipped")
        finally:
            Mods.LOADER_DATA = old
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("%d ok, %d failed" % (ok, fails))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
