"""Offline test of the Mod Loader's CPU time guard note (hodmods.Mods.parse_stops; Gunner feedback 2026-12-06): the
HoD proxy's "handler stopped by the CPU time guard" and "turned off for the rest of this start" lines, old and new
form. Also hodmod.check's reason for overlays stacked on another mod's version of a file. No game.

  .venv/Scripts/python.exe -I tools/modloader/test_stopsnote.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
sys.path.insert(0, HERE)
from hodmods import Mods  # noqa: E402
from hodlib import hodmod  # noqa: E402

ok = fails = 0


def check(cond, what):
    global ok, fails
    if cond:
        ok += 1
    else:
        fails += 1
        print("FAIL:", what)


def main():
    lines = [
        "behaviour: self-check passed (Lua ok, WebAssembly ok)",
        "gunner: handler stopped by the CPU time guard (1 of 3 within 10 s)",   # (0.8.1's form)
        "gunner: handler stopped by the CPU time guard (2 of 3 within 10 s): after_update #1, script CPU 20.3 ms, "
        "game sound calls 2 (0.4 ms, not counted)",
        "gunner: handler stopped by the CPU time guard (3 of 3 within 10 s): frame, script CPU 21.0 ms, "
        "game sound calls 0 (0.0 ms, not counted)",
        "gunner: turned off for the rest of this start: CPU time guard, 3 times within 10 s",
        "calm: budget peak: owner=global pct=3 lua=3000/1000000 wasm=0/4000000 top=frame",
        "broken: turned off for the rest of this start: script error",   # (no stop: not this note's)
        "slow: turned off for the rest of this start: CPU time guard, 3 times within 10 s",
    ]
    s = Mods.parse_stops(lines)
    g = s.get("gunner")
    check(g and g["count"] == 3, "three stops counted (%r)" % g)
    check(g and g["last"] == "frame", "the last stopped handler (%r)" % g)
    check(g and g["off"] == "CPU time guard, 3 times within 10 s", "why it was turned off (%r)" % g)
    check("calm" not in s and "broken" not in s, "mods with no stop are left out (%r)" % sorted(s))
    sl = s.get("slow")
    check(sl and sl["count"] == 0 and sl["off"], "a guard turn-off alone is kept (%r)" % sl)
    one = Mods.parse_stops(["x-1: handler stopped by the CPU time guard (1 of 3 within 10 s): after_update #2, "
                            "script CPU 20.0 ms, game sound calls 0 (0.0 ms, not counted)"])
    check(one.get("x-1", {}).get("last") == "after_update #2", "a handler's rank (%r)" % one)
    check(Mods.stops_note(None, "gunner") is None, "no game: no note")
    # (hodmod.check's reason: a note of a stack on another mod's version is recognised, a plain one isn't)
    check(hodmod.STACKED_RE.search("data/stage/a.bin is made on Gabriel's version, not on the file it was tested with"),
          "a stacked note is recognised")
    check(not hodmod.STACKED_RE.search("data/stage/a.bin is made on another version of the game's, not on the file it "
                                       "was tested with"), "another game version is not a stack")
    print("%d ok, %d failed" % (ok, fails))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
