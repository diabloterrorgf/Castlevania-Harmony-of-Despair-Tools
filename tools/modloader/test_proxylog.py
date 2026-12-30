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


def fork():
    """OpenHoD's game logs (B-ml-livelog-openhod)."""
    head = b"2026-12-21 00:47:55.241 I core       t44596 "
    with tempfile.TemporaryDirectory() as d:
        data, exe = os.path.join(d, "loader_data"), os.path.join(d, "game", "harmonyrecomp.exe")
        mine, beside = os.path.join(data, "game_logs", "1"), os.path.join(d, "game", "logs")
        os.makedirs(mine)
        os.makedirs(beside)
        r = proxylog.read_fork(proxylog.fork_logs(exe, data))
        check(not r["exists"] and r["lines"] == [], "OpenHoD: no log")

        def put(folder, name, body, when):
            p = os.path.join(folder, name)
            with open(p, "wb") as f:
                f.write(body)
            os.utime(p, (when, when))
            return p
        put(mine, "harmonyrecomp.prev.log", head + b"openhod: before\r\n", 1000)
        put(beside, "crash_1.txt", b"x", 5000)
        put(beside, "harmonyrecomp_001.log", head + b"openhod: played\n", 2000)
        log = put(mine, "harmonyrecomp.log", head + b"module loaded\n" + head +
                  b"openhod: jumpy: [info] 0.5 t=1 p1 tick main:1: a openhod: b\n" + (head + b"noise\n") * 50 +
                  head + b"openhod: behaviour: up\n" + head + b"noise\n", 3000)
        logs = proxylog.fork_logs(exe, data)
        check([n for n, _ in logs] == ["game_logs/1/harmonyrecomp.log", "logs/harmonyrecomp_001.log",
                                       "game_logs/1/harmonyrecomp.prev.log"], "OpenHoD: the starts' logs, newest first")
        r = proxylog.read_fork(logs, 0, 0, {"jumpy"}, limit=300)
        check([x["msg"] for x in r["lines"]] == ["a openhod: b"] and r["lines"][0]["mod"] == "jumpy" and
              r["lines"][0]["level"] == "info", "OpenHoD: the engine's lines only, without the log's head")
        r = proxylog.read_fork(logs, 0, r["offset"], {"jumpy"}, r["file"], limit=300)
        check([x["text"] for x in r["lines"]] == ["behaviour: up"] and not r["reset"],
              "OpenHoD: parts without an engine line are read over")
        r = proxylog.read_fork(logs, 0, r["offset"], {"jumpy"}, r["file"], limit=300)
        check(r["lines"] == [] and r["offset"] == r["size"] == os.path.getsize(log), "OpenHoD: no lines only at the end")
        check(proxylog.read_fork(logs, 2)["lines"][0]["text"] == "before", "OpenHoD: 2 starts back")
        put(beside, "harmonyrecomp_002.log", head + b"openhod: a new start " + b"x" * 9000 + b"\n", 4000)
        r = proxylog.read_fork(proxylog.fork_logs(exe, data), 0, r["offset"], {"jumpy"}, r["file"])
        check(r["reset"] and len(r["lines"]) == 1 and r["lines"][0]["text"].startswith("a new start"),
              "OpenHoD: a newer start's file is read from its start, though it is longer")


def route():
    """GET /api/proxylog through the Mod Loader's own handler, on both kinds of game."""
    import json
    import threading
    import urllib.request
    from modloader import modloader as ml
    with tempfile.TemporaryDirectory() as d:
        exe = os.path.join(d, "harmonyrecomp.exe")
        for p, body in (("harmonyrecomp.exe", b"MZ"), ("hodmods/hodproxy.log", b"jumpy: limit: of the proxy\n"),
                        ("logs/harmonyrecomp_001.log", b"2026 I core t1 openhod: jumpy: limit: of OpenHoD\n")):
            os.makedirs(os.path.dirname(os.path.join(d, p)), exist_ok=True)
            with open(os.path.join(d, p), "wb") as f:
                f.write(body)
        keep = ml.config, ml.DATA
        ml.config, ml.DATA = lambda: {"exe": exe}, os.path.join(d, "data")
        srv = ml.Server(("127.0.0.1", 0), ml.Handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()

        def get():
            with urllib.request.urlopen("http://127.0.0.1:%d/api/proxylog?mods=jumpy&file=x" % srv.server_address[1], timeout=20) as r:
                return json.loads(r.read())
        try:
            r = get()
            check([x["msg"] for x in r["lines"]] == ["limit: of the proxy"] and not r.get("openhod"), "the route, proxy game: hodproxy.log")
            with open(os.path.join(d, "openhod.json"), "w") as f:
                f.write("{}")
            r = get()
            check([x["msg"] for x in r["lines"]] == ["limit: of OpenHoD"] and r["openhod"], "the route, OpenHoD: the game log")
        finally:
            srv.shutdown()
            srv.server_close()
            ml.config, ml.DATA = keep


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
    with tempfile.TemporaryDirectory(prefix="Jörg 김 ゲーム ") as d:   # (the modules a start left out)
        log = os.path.join(d, "OpenHoD.log")
        check(proxylog.modules_left_out(log) == [], "left out: no log, nothing said")
        with open(log, "wb") as f:
            f.write("[I] openhod: modules: registered data/player/dllc11.dll -> C:/ü/x\n"
                    "[W] openhod: modules: game:\\data\\enemy\\em01.dll left out: its clone slot 0x82000000 is taken\n"
                    "[I] openhod: modules: data/player/dllc12345678.dll: host library missing (é)\r\n"
                    "[I] openhod: modules: data/player/dllhsoma.dll is offered at two player slots: none registered\n"
                    "[I] openhod: modules: 3 modules\n".encode())
        got = proxylog.modules_left_out(log)
        check([n for n, _ in got] == ["dllc12345678.dll", "dllhsoma.dll", "em01.dll"] and got[2][1].startswith("its clone slot")
              and got[0][1] == "host library missing (é)", "left out: each module once, with why")
    fork()
    route()
    print("%d failed" % len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
