"""A link through a relay lasts longer than the relay's time limits (patches/gns-relay-renew.patch, our own notes 3.1).

  py -3 -I tools/recompfork/test_relay_renew.py [--jobs N] [--no-proof]     on Windows; takes 12 minutes

A relay forgets who may send to a player after 5 minutes, and the place it gave the player after 10, unless it is asked again (RFC 8656);
it also changes the number ("nonce") that each request must carry, and answers 438 to an old one. Two copies of the library's test program
play for 11.5 minutes, relay only, on addresses 127.0.x.x, through the library's own test relay, which gets these rules here, with their
real times. Then the same with the library without the patch: there each of the two rules has to end the game, or this test is broken.
The games run side by side. Library copies and helpers: test_relay_only.py."""
import argparse
import os
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_relay_only as tro  # noqa: E402

PERMISSION, NONCE = 300, 100   # seconds; the place's 600 are the test relay's own
LENGTH = 690                   # seconds


class Permissions(dict):
    """The relay's set of peers that may send, each for a while only."""
    life = PERMISSION

    def add(self, ip):
        self[ip] = time.monotonic() + self.life

    def __contains__(self, ip):
        return self.get(ip, 0) > time.monotonic()


def add_rules(relay, permission_ends, nonce_changes, refuse):
    """Puts the rules into this relay's copy of the module. refuse: how many renewals get error 500."""
    m = relay.mod
    relay.seen = {"renewals": 0, "stale": 0, "refreshes": 0, "refused": 0}
    first_init, check, permission, refresh = m.Allocation.__init__, m._check_turn_auth, m._handle_create_permission_request, m._handle_refresh_request
    started, changed = time.monotonic(), [time.monotonic()]

    def init(self, *a):
        first_init(self, *a)
        self.permissions = Permissions()
        self.permissions.life = PERMISSION if permission_ends else 1e9
    m.Allocation.__init__ = init

    def auth(sock, data, attrs, tid, addr, error_type):
        if nonce_changes and time.monotonic() - changed[0] > NONCE:
            changed[0] = time.monotonic()
            m._g_turn_nonce = os.urandom(16).hex()
        nonce = m._get_attr(attrs, m.ATTR_NONCE)
        if nonce is not None and bytes(nonce).decode() != m._g_turn_nonce:
            relay.seen["stale"] += 1
            sock.sendto(m._build_response(error_type, tid, m._build_error_attr(438, b"Stale Nonce"), m._build_str_attr(m.ATTR_REALM, m._g_turn_realm),
                                          m._build_str_attr(m.ATTR_NONCE, m._g_turn_nonce)), addr)
            return False
        return check(sock, data, attrs, tid, addr, error_type)
    m._check_turn_auth = auth

    def create(sock, data, addr):
        alloc = m._allocations.get((addr[0], addr[1]))
        old = alloc is not None and bool(alloc.permissions) and time.monotonic() - started > 60   # (not the first ones)
        if old and relay.seen["refused"] < refuse:
            relay.seen["refused"] += 1
            sock.sendto(m._build_response(m.MSG_CREATE_PERMISSION_ERROR, data[8:20], m._build_error_attr(500, b"Server Error")), addr)
            return
        before = dict(alloc.permissions) if alloc is not None else {}
        permission(sock, data, addr)
        if old and dict(alloc.permissions) != before:
            relay.seen["renewals"] += 1
    m._handle_create_permission_request = create

    def renew_place(sock, data, addr):
        alloc = m._allocations.get((addr[0], addr[1]))
        before = alloc.expiry if alloc is not None else 0
        refresh(sock, data, addr)
        relay.seen["refreshes"] += alloc is not None and alloc.expiry > before
    m._handle_refresh_request = renew_place


# name: (library, permission ends, nonce changes, renewals refused, the game's end in seconds: None = plays to the end)
CASES = {
    "with the patch, all rules": ("patched", True, True, 0, None),
    "with the patch, the relay refuses a renewal of each player": ("patched", True, True, 2, None),
    "without the patch, the permission ends": ("norenew", True, False, 0, (PERMISSION - 10, PERMISSION + 60)),
    "without the patch, the number changes": ("norenew", False, True, 0, (590, 660)),
}


def play(exe, script, port, name, case, out):
    _, ends, changes, refuse, death = case
    tro.RELAY_PORT = port   # (read when the relay and the players start, which happens one case after the other)
    relay = tro.Relay(script)
    add_rules(relay, ends, changes, refuse)
    server = tro.RoomServer()
    start = time.monotonic()
    a, b = "alice%d" % port, "bob%d" % port
    players = [tro.Player(exe, me, other, role, server, [(gate, "symmetric", own)], tro.RELAY_ONLY, LENGTH * 20)
               for me, other, role, gate, own in ((a, b, "server", "127.0.100.2", "127.0.1.10"), (b, a, "client", "127.0.100.3", "127.0.2.10"))]

    def watch():
        codes, times = [], []
        for p in players[::-1]:   # (the joiner ends the game)
            codes.append(p.wait(max(1, start + LENGTH * 1.15 + 30 - time.monotonic())))
            times.append(time.monotonic() - start)
        server.sock.close()
        faults, s = [], relay.seen
        if death is None:
            if codes != [0, 0]:
                faults.append("ended with %s after %d s" % (codes, min(times)))
            for what, least in (("renewals", 4), ("refreshes", 4), ("stale", 4)):   # (two players, two of each in this time)
                if s[what] < least:
                    faults.append("the relay saw only %d %s" % (s[what], what))
            if s["refused"] != refuse:
                faults.append("%d renewals refused, not %d" % (s["refused"], refuse))
        elif 0 in codes or not death[0] <= min(times) <= death[1]:
            faults.append("the game had to break between %d and %d s, but ended with %s after %d s" % (*death, codes, min(times)))
        said = sorted({x.strip()[10:].strip() for p in players for x in p.lines if "refused, error" in x or "is gone" in x})
        out[name] = faults
        print("%s %s: %d s, codes %s, relay %s%s" % ("FAIL" if faults else "ok  ", name, min(times), codes, s,
                                                    "".join("\n     " + x for x in said + faults)), flush=True)
    t = threading.Thread(target=watch)
    t.start()
    return t


def main():
    ap = argparse.ArgumentParser(usage=__doc__)
    ap.add_argument("--jobs", type=int, default=6)
    ap.add_argument("--no-proof", action="store_true", help="only the patched library")
    a = ap.parse_args()
    cases = {n: c for n, c in CASES.items() if not (a.no_proof and c[0] == "norenew")}
    built = {kind: tro.build(kind, a.jobs) for kind in sorted({c[0] for c in cases.values()})}
    out, threads = {}, []
    for i, (name, case) in enumerate(cases.items()):
        threads.append(play(*built[case[0]], 3491 + i, name, case, out))
    for t in threads:
        t.join()
    failed = sum(1 for n in cases if out.get(n) != [])
    print("test_relay_renew: %d failed" % failed)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
