"""Offline tests of netem.py (fake network conditions for the Steam tunnel's bridge) and netem.LocalSteam (a Steam room
on this PC alone), and their hooks in steamtunnel.Bridge and Online. No game, no Steam.

  python -I tools/modloader/test_netem.py
"""
import json
import os
import shutil
import socket
import sys
import tempfile
import threading
import time

TOOLS = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, TOOLS)
from modloader import netem, steamtunnel as st  # noqa: E402

FAILS = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def make(tmp, profile, name="p.json"):
    path = os.path.join(tmp, name)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(profile, f)
    clock = Clock()
    logs = []
    return netem.Netem(path, log=logs.append, clock=clock), clock, logs, path


def run(n, clock, until, step=0.001):
    """Advance the clock to `until`, running due datagrams every step; returns [(time, item)] as they were sent."""
    out = []
    while clock.t < until:
        clock.t += step
        n.run_due()
    return out


def test_profile():
    p = netem.parse_profile({"seed": 3, "default": {"delay_ms": 50, "loss": 0.1}, "links": {"1>2": {"delay_ms": 7}}})
    check(p["seed"] == 3 and p["default"]["delay_ms"] == 50 and p["default"]["jitter_ms"] == 0,
          "profile: default keys over the defaults")
    check(p["links"][(1, 2)]["delay_ms"] == 7 and p["links"][(1, 2)]["loss"] == 0.1,
          "profile: a link's own entry over the default, key by key")
    for bad, what in (([], "not an object"), ({"default": {"lag": 1}}, "unknown key"),
                      ({"default": {"loss": 2}}, "loss over 1"), ({"default": {"delay_ms": True}}, "a bool"),
                      ({"links": {"1-2": {}}}, "a bad link key"), ({"seed": "x"}, "a bad seed")):
        try:
            netem.parse_profile(bad)
            ok = False
        except netem.ProfileError:
            ok = True
        check(ok, "profile refused: %s" % what)


def test_delay_and_order(tmp):
    n, clock, logs, _ = make(tmp, {"default": {"delay_ms": 100}})
    got = []
    n.submit((1, 2), False, False, lambda: got.append(("u", clock.t)))
    n.submit((1, 2), True, False, lambda: got.append(("r", clock.t)))
    run(n, clock, clock.t + 0.099)
    check(got == [], "delay 100 ms: nothing before")
    run(n, clock, clock.t + 0.003)
    check([g[0] for g in got] == ["u", "r"], "delay 100 ms: both after, in order")
    check(any("netem: on" in m for m in logs), "the profile's conditions are logged")


def test_loss_dup_reorder(tmp):
    n, clock, _, _ = make(tmp, {"seed": 7, "default": {"delay_ms": 10, "loss": 0.1, "dup": 0.05, "reorder": 0.2,
                                                         "reorder_ms": 30}})
    got = []
    for i in range(4000):
        n.submit((1, 2), False, False, lambda i=i: got.append(i))
        clock.t += 0.001
        n.run_due()
    run(n, clock, clock.t + 0.2)
    lost = n.stats["lost"]
    check(300 <= lost <= 500, "loss 10%%: %d of 4000 lost" % lost)
    check(110 <= n.stats["doubled"] <= 260 and len(got) == 4000 - lost + n.stats["doubled"],
          "dup 5%%: %d doubled, every one sent twice" % n.stats["doubled"])
    out_of_order = sum(1 for a, b in zip(got, got[1:]) if b < a)
    check(n.stats["reordered"] > 0 and out_of_order > 100, "reorder 20%%: %d arrive after a later one" % out_of_order)
    # reliable: never lost or doubled, always in order; a "lost" one is resent later and the rest wait for it
    n2, c2, _, _ = make(tmp, {"seed": 7, "default": {"delay_ms": 10, "jitter_ms": 8, "loss": 0.3, "dup": 0.5,
                                                       "reorder": 0.5}}, "p2.json")
    got2 = []
    for i in range(500):
        n2.submit((1, 2), True, False, lambda i=i: got2.append(i))
        c2.t += 0.001
        n2.run_due()
    run(n2, c2, c2.t + 1.0)
    check(got2 == list(range(500)) and n2.stats["resent"] > 100, "reliable: all 500, in order, %d resent" %
          n2.stats["resent"])


def test_jitter(tmp):
    n, clock, _, _ = make(tmp, {"seed": 2, "default": {"delay_ms": 50, "jitter_ms": 30}})
    times = []
    for _ in range(300):
        t0 = clock.t
        n.submit((1, 2), False, False, lambda t0=t0: times.append(clock.t - t0))
        clock.t += 0.0005
        n.run_due()
    run(n, clock, clock.t + 0.2)
    check(len(times) == 300 and min(times) >= 0.0195 and max(times) <= 0.0815 and max(times) - min(times) > 0.04,
          "jitter +-30 ms around 50: %.0f-%.0f ms" % (min(times) * 1000, max(times) * 1000))


def test_outage(tmp):
    prof = {"default": {"delay_ms": 20, "outage_at_s": 1, "outage_s": 2, "gentle_hold_ms": 2500}}
    n, clock, _, path = make(tmp, prof)
    clock.t += 1.5   # (inside the outage: 1.0-3.0 s after the file was read)
    got = []
    n.submit((1, 2), False, False, lambda: got.append("nodelay"))
    n.submit((1, 2), False, True, lambda: got.append("gentle"))
    n.submit((1, 2), True, False, lambda: got.append("reliable"))
    run(n, clock, clock.t + 1.4)
    check(got == [], "outage: nothing gets through while the link is down")
    run(n, clock, clock.t + 0.2)
    check(sorted(got) == ["gentle", "reliable"] and n.stats["outage_dropped"] == 1,
          "outage: the reliable one and the gentle (Steadier) one wait; NoDelay is dropped")
    # a gentle datagram whose wait would be longer than gentle_hold_ms is dropped too
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"default": {"delay_ms": 20, "outage_at_s": 0, "outage_s": 5, "gentle_hold_ms": 1000}}, f)
    os.utime(path, None)
    clock.t += 1.0
    n.reload(force=True)
    got.clear()
    n.submit((1, 2), False, True, lambda: got.append("gentle"))
    run(n, clock, clock.t + 6)
    check(got == [], "outage longer than gentle_hold_ms: the gentle one is dropped as well")
    clock.t += 1.0
    n.submit((1, 2), False, False, lambda: got.append("after"))
    run(n, clock, clock.t + 0.05)
    check(got == ["after"], "after the outage: through again")


def test_reload_and_links(tmp):
    n, clock, logs, path = make(tmp, {"default": {"delay_ms": 0}, "links": {"2>1": {"loss": 1.0}}})
    got = []
    n.submit((1, 2), False, False, lambda: got.append(12))
    n.submit((2, 1), False, False, lambda: got.append(21))
    n.submit((2, 1), True, False, lambda: got.append("r21"))
    run(n, clock, clock.t + 0.3)
    check(got == [12, "r21"], "a link's own conditions: 2>1 loses every unreliable one, 1>2 none")
    os.remove(path)
    clock.t += 1
    got.clear()
    n.submit((2, 1), False, False, lambda: got.append(21))
    check(got == [21] and any("is not there" in m for m in logs), "the file removed: conditions off, sent at once")
    with open(path, "w", encoding="utf-8") as f:
        f.write("{bad json")
    clock.t += 1
    n.submit((2, 1), False, False, lambda: got.append("bad"))
    check(got[-1] == "bad" and n.profile is None, "a bad file: conditions off")
    check(netem.from_env(env={}) is None and netem.from_env(env={"HOD_TUNNEL_NETEM": "  "}) is None,
          "no HOD_TUNNEL_NETEM: no Netem at all (off by default)")
    lines = []
    check(netem.from_env(lines.append, env={"HOD_TUNNEL_NETEM": path}) is not None and
          any("ACTIVE" in m for m in lines), "HOD_TUNNEL_NETEM set: on, and says so loudly")


def free_port():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def recv(sock, timeout=2.0):
    sock.settimeout(timeout)
    try:
        return sock.recvfrom(65535)
    except (socket.timeout, OSError):
        return None, None


def test_bridge(tmp):
    """Two copies on this PC through one bridge (spec section 8), with conditions: the game port loses everything,
    the lobby port waits 150 ms."""
    path = os.path.join(tmp, "bridge.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"default": {"delay_ms": 150}, "links": {"1>2": {"delay_ms": 150, "loss": 1.0}}}, f)
    lp, gp = free_port(), free_port()
    host = "127.0.0.21"
    real = {k: free_port() for k in ("1l", "1g", "2l", "2g")}
    g = {}
    for k, port in real.items():
        g[k] = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        g[k].bind((host, port))
    os.environ[netem.ENV] = path
    try:
        b = st.Bridge(st.FakeHub().transport("A"), 1, game_host=host, ports=(lp, gp), lobby_port=lp, slots=(1, 2))
    finally:
        del os.environ[netem.ENV]
    check(b.netem is not None, "the bridge takes HOD_TUNNEL_NETEM")
    b.set_local({1: {lp: real["1l"], gp: real["1g"]}, 2: {lp: real["2l"], gp: real["2g"]}})
    b.start()
    try:
        g["1l"].sendto(b"warm", ("127.66.0.2", lp))   # (the bridge's first round after its start)
        recv(g["2l"])
        t0 = time.monotonic()
        g["1l"].sendto(b"lobby", ("127.66.0.2", lp))
        data, src = recv(g["2l"])
        dt = time.monotonic() - t0
        check(data == b"lobby" and src == ("127.66.0.1", lp) and 0.45 <= dt <= 0.9,
              "copy 1 -> copy 2, lobby port (reliable) on a link losing everything: resent, arrives after 150 ms + "
              "the 320 ms resend (%.0f ms)" % (dt * 1000))
        g["1g"].sendto(b"game", ("127.66.0.2", gp))
        data, _ = recv(g["2g"], 0.5)
        check(data is None and b.netem.stats["lost"] == 1, "copy 1 -> copy 2, game port, loss 100%: lost")
        g["2g"].sendto(b"back", ("127.66.0.1", gp))
        data, _ = recv(g["1g"])
        check(data == b"back", "copy 2 -> copy 1 (the default: no loss): arrives")
    finally:
        b.stop()
        for k in g.values():
            k.close()
    b2 = st.Bridge(st.FakeHub().transport("A"), 1)
    check(b2.netem is None, "without HOD_TUNNEL_NETEM the bridge has no conditions")


def test_local_steam(tmp):
    """A room on this PC alone: host, start the game online, two local guests get slots 2 and 3."""
    game_dir = os.path.join(tmp, "ls")
    os.makedirs(game_dir)
    toml = os.path.join(game_dir, "harmonyrecomp.toml")
    exe = os.path.join(game_dir, "harmonyrecomp.exe")
    with open(exe, "wb") as f:
        f.write(b"exe v1")
    with open(toml, "w", encoding="utf-8") as f:
        f.write('netplay_enabled = false\nnetplay_server = "x"\nnetplay_name = "me"\n')
    running = {"on": False}
    game = {"running": lambda: running["on"], "launch": lambda: None, "toml_path": lambda: toml, "exe": lambda: exe}
    status = {"running": True, "signed_in": True}
    check(netem.fake_steam_on({"HOD_FAKE_STEAM": "1"}) and not netem.fake_steam_on({}), "HOD_FAKE_STEAM=1 only")
    o = st.Online(os.path.join(tmp, "lsd"), netem.LocalSteam, game, log=lambda m: None)
    o._thread = object()
    o.host()
    for _ in range(3):
        o.tick()
    s = o.state(status)
    check(s["phase"] == "hosting" and o.slots.get(netem.LocalSteam.ME) == 1, "host: a room, this PC in slot 1")
    o.launch()
    running["on"] = True
    stop = threading.Event()

    def ticker():
        while not stop.is_set():
            o.tick()
            time.sleep(0.02)
    th = threading.Thread(target=ticker, daemon=True)
    th.start()
    try:
        s2, s3 = o.guest_slot(2, wait=5.0), o.guest_slot(3, wait=5.0)
        check((s2, s3) == (2, 3) and {1, 2, 3} <= set(o.bridge.local), "two local guests: slots 2 and 3 on this bridge")
        vals, env = o.guest_values(3, s3, toml)
        check(vals["netplay_ip"] == '"127.66.0.3"' and env == {"HOD_GAME_PORT": "49148"},
              "guest 3's settings: its own address and game port")
        o.steam.join_lobby(1)
        ev = o.steam.poll()
        check(ev and ev[0]["ok"] is False and "host only" in ev[0]["why"], "joining another room: refused (host only)")
    finally:
        stop.set()
        th.join(2.0)
        running["on"] = False
        o.leave()


def main():
    tmp = tempfile.mkdtemp(prefix="netem_")
    try:
        test_profile()
        test_delay_and_order(tmp)
        test_loss_dup_reorder(tmp)
        test_jitter(tmp)
        test_outage(tmp)
        test_reload_and_links(tmp)
        test_bridge(tmp)
        test_local_steam(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("%d failed" % len(FAILS) if FAILS else "all passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
