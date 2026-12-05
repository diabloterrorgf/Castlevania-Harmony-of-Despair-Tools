"""Offline tests of the live log reader (proxylog.py): python -I tools/modloader/test_proxylog.py"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from modloader import proxylog  # noqa: E402

FAILS = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def main():
    p = proxylog.parse_line("jumpy: [info] 12.345 t=901 p2 after_update main:7: hi\tthere", {"jumpy"})
    check(p["mod"] == "jumpy" and p["level"] == "info" and p["tick"] == 901 and p["owner"] == "p2"
          and p["event"] == "after_update", "script line: mod, level, tick, owner, event")
    check(p["where"] == "main:7" and p["msg"] == "hi\tthere", "script line: where and text")
    p = proxylog.parse_line("jumpy: [warn] 1.000 t=3 - - wasm: x", {"jumpy"})
    check(p["level"] == "warn" and p["owner"] == "-" and p["event"] == "-" and p["msg"] == "x", "wasm line")
    p = proxylog.parse_line("jumpy: [error] 1.000 - main:3: old format", {"jumpy"})
    check(p["level"] == "error" and p["tick"] is None and p["msg"] == "old format", "a line without tick/owner (older proxy)")
    p = proxylog.parse_line("jumpy: limit: draws: a player's list is full", {"jumpy"})
    check(p["level"] == "warn" and p["mod"] == "jumpy", "limit line is a warning")
    p = proxylog.parse_line("jumpy: memory warning: 13000 KB of 16384 KB", {"jumpy"})
    check(p["level"] == "warn", "memory warning")
    p = proxylog.parse_line("jumpy: 3 host character(s)", {"jumpy"})
    check(p["level"] == "engine", "engine line")
    p = proxylog.parse_line("behaviour: engine api 1 (Lua 5.4.9)", None)
    check(p["mod"] is None and p["level"] == "proxy", "proxy line (no known ids)")
    p = proxylog.parse_line("other: [info] 1 t=1 - - x:1: y", {"jumpy"})
    check(p["mod"] is None, "an id that isn't a known mod stays the proxy's")
    with tempfile.TemporaryDirectory() as hm:
        r = proxylog.read(hm)
        check(not r["exists"] and r["lines"] == [], "no log")
        log = os.path.join(hm, "hodproxy.log")
        with open(log, "wb") as f:
            f.write(b"hodproxy 2 (x)\njumpy: [info] 0.5 t=1 p1 tick main:1: a\npartial")
        r = proxylog.read(hm, 0, 0, {"jumpy"})
        check(len(r["lines"]) == 2 and r["lines"][1]["mod"] == "jumpy", "two whole lines")
        check(r["offset"] == len(b"hodproxy 2 (x)\njumpy: [info] 0.5 t=1 p1 tick main:1: a\n"), "offset after the last whole line")
        with open(log, "ab") as f:
            f.write(b" line\n")
        r2 = proxylog.read(hm, 0, r["offset"], {"jumpy"})
        check([x["text"] for x in r2["lines"]] == ["partial line"], "the tail continues from the offset")
        with open(log, "wb") as f:
            f.write(b"new start\n")
        r3 = proxylog.read(hm, 0, r2["offset"])
        check(r3["reset"] and r3["lines"][0]["text"] == "new start", "a shorter file starts over (reset)")
        with open(log, "wb") as f:
            f.write(b"x" * 300)
        r4 = proxylog.read(hm, 0, 0, None, limit=100)
        check(len(r4["lines"]) == 1 and r4["offset"] == 100, "a line longer than a read comes in pieces")
        with open(os.path.join(hm, "hodproxy.3.log"), "wb") as f:
            f.write(b"old\n")
        check(proxylog.read(hm, 3)["lines"][0]["text"] == "old", "start 3 reads hodproxy.3.log")
        try:
            proxylog.read(hm, 5)
            check(False, "start 5 refused")
        except ValueError:
            check(True, "start 5 refused")
    print("%d failed" % len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
