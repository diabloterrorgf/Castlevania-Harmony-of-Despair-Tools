"""hodsense: the memory heal loop (setup "keep_alive": {"mem": true, "every_s": S}).

The Lua keep_alive mod needs the HoD proxy's behaviour engine; the OpenHoD fork has none. This is the same behaviour from
outside: a thread in the runner that, for every instance of a multi-instance launch (setup.instances or setup.ml_pads),
reads that game's guest memory and writes THAT game's own local player's HP back to its max. Reads only the local player
(entity +0x930 == 1), so a heal on one PC changes that PC's own HP only, exactly what the game's own heal does.

  every tick (TICK_S): a local player with 0 < HP < max whose HP is under GUARD_SHARE of max is healed at once (a hit
    that left it low never gets the next one in on top: the nearest thing to "a killing hit leaves 1 HP" without code
    in the game); otherwise a hurt player is healed every every_s seconds, like the Lua mod.
  A player already at 0 HP (dead) is left alone (no revive). A hit that takes a player from over GUARD_SHARE to 0 inside
    one tick cannot be stopped from outside the game: that is the limit of this form.
On OpenHoD (setup.api_access with ml_pads) the same loop runs through each game's own API (heal_api): player.get and
player.heal (the game's recovery, so a green number shows), never its memory.
Guest write path: ctrlmem.Live.write (hodsense's bounded guest writes), the f32 at body +4 ("HP", hs_status).
"""
import struct
import threading
import time

TICK_S = 0.2
RETRY_S = 2.0
GUARD_SHARE = 0.25
HP_OFF, MAX_OFF, MAX_OFF2 = 4, 0x10, 0x1C   # (body +4 HP; max = body +0x10 + body +0x1C, hs_status)


def fin(x):
    return isinstance(x, float) and x == x and abs(x) != float("inf")


def f32(m, a):
    d = m.read(a, 4) if a else None
    return struct.unpack(">f", d)[0] if d and len(d) == 4 else float("nan")


def local_player(m, players):
    """(entity, body) of this machine's local player ('players' = ctrlmem.players(m)), or None (not in a stage, or no
    player flagged local)."""
    for slot, (e, ctrl, body) in sorted(players.items()):
        d = m.read(e + 0x930, 4)
        if body and d and struct.unpack(">i", d)[0] == 1:
            return slot, body
    return None


def heal_once(m, players, now, last, every_s):
    """One pass on one game: -> (healed, guard) as 0/1 counts. last: {"t": time of the last heal} (mutated)."""
    lp = local_player(m, players)
    if not lp:
        return 0, 0
    _, body = lp
    hp, mx = f32(m, body + HP_OFF), f32(m, body + MAX_OFF) + f32(m, body + MAX_OFF2)
    if not (fin(hp) and fin(mx)) or mx <= 0 or not 0 < hp < mx:
        return 0, 0
    guard = hp < GUARD_SHARE * mx
    if not guard and now - last.get("t", -1e9) < every_s:
        return 0, 0
    new = struct.pack(">f", mx)
    if not m.write(body + HP_OFF, new):
        return 0, 0
    last["t"] = now
    return 1, 1 if guard else 0


def heal_api(client, now, last, every_s):
    """heal_once through the game API (OpenHoD): -> (a local player is there, healed, guard)."""
    h = next((p.get("h") for p in client.call("players") or [] if p.get("local") and p.get("h")), None)
    if not h:
        return False, 0, 0
    g = client.call("player.get", {"h": h, "fields": ["hp", "hp_max"]}) or {}
    hp, mx = g.get("hp"), g.get("hp_max")
    if hp is None or mx is None or mx <= 0 or not 0 < hp < mx:
        return True, 0, 0
    guard = hp < GUARD_SHARE * mx
    if not guard and now - last.get("t", -1e9) < every_s:
        return True, 0, 0
    client.call("player.heal", {"h": h, "hp": mx - hp})
    last["t"] = now
    return True, 1, 1 if guard else 0


class HealLoop:
    """Background thread over instances 1..n. pid_fn(k) -> that game's PID or raises (not started / stopped);
    mem_fn(pid) -> a writable ctrlmem reader. report() -> the log lines (also logged by stop())."""

    def __init__(self, n, pid_fn, every_s, log, mem_fn=None, players_fn=None, clock=time.monotonic, sleep=time.sleep,
                 client_fn=None):
        import ctrlmem as cm
        self.client_fn = client_fn        # (OpenHoD: client_fn(k) -> that game's API client, or raises; no memory then)
        self.n, self.pid_fn, self.every_s, self.log = n, pid_fn, every_s, log
        self.mem_fn = mem_fn or (lambda pid: cm.Live(pid))
        self.players_fn = players_fn or cm.players
        self.clock, self.sleep = clock, sleep
        self.heals = {k: 0 for k in range(1, n + 1)}
        self.guards = dict(self.heals)
        self.seen = dict(self.heals)      # (passes that found a local player)
        self.errors = dict(self.heals)
        self.last = {k: {} for k in range(1, n + 1)}
        self.mem = {}                     # (pid -> reader; the handle-per-write Live is cheap to keep)
        self.retry = {k: 0.0 for k in range(1, n + 1)}   # (no game for k yet: not asked again before this time)
        self.stop_ev = threading.Event()
        self.thread = None

    def tick(self):
        for k in range(1, self.n + 1):
            if self.clock() < self.retry[k]:
                continue
            try:
                pid = self.pid_fn(k)
            except Exception:  # noqa: BLE001  (not started yet / stopped by inst_stop)
                self.retry[k] = self.clock() + RETRY_S   # (the lookup may list processes: not on every tick)
                continue
            try:
                if self.client_fn:
                    seen, h, g = heal_api(self.client_fn(k), self.clock(), self.last[k], self.every_s)
                    self.seen[k] += 1 if seen else 0
                    self.heals[k] += h
                    self.guards[k] += g
                    continue
                m = self.mem.get(pid) or self.mem.setdefault(pid, self.mem_fn(pid))
                pl = self.players_fn(m)
                if pl and local_player(m, pl):
                    self.seen[k] += 1
                h, g = heal_once(m, pl, self.clock(), self.last[k], self.every_s)
                self.heals[k] += h
                self.guards[k] += g
            except (Exception, SystemExit):  # noqa: BLE001  (Live raises SystemExit for a gone PID; the thread must not die)
                self.errors[k] += 1
                self.mem.pop(pid, None)
                self.retry[k] = self.clock() + RETRY_S

    def _run(self):
        while not self.stop_ev.is_set():
            self.tick()
            self.stop_ev.wait(TICK_S)

    def start(self):
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()
        self.log("keep_alive(mem): on for %d instance(s), each game's own local player healed to max every %g s (at once "
                 "under %d%% HP), no Lua mod" % (self.n, self.every_s, GUARD_SHARE * 100))

    def stop(self):
        self.stop_ev.set()
        if self.thread:
            self.thread.join(5)
            self.thread = None
        for line in self.report():
            self.log(line)

    def report(self):
        return ["keep_alive(mem) instance %d: %s, %d heals (%d at once under %d%% HP)%s" % (
            k, "on" if self.seen[k] else "NOT SEEN (no local player found in a stage)", self.heals[k], self.guards[k],
            GUARD_SHARE * 100, ", %d unreadable passes" % self.errors[k] if self.errors[k] else "")
            for k in range(1, self.n + 1)]
