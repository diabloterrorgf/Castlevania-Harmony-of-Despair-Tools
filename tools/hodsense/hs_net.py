"""Test games listen on 127.0.0.1 only: no other PC reaches them, and Windows has nothing to ask.

  * every game Game-sense starts gets HOD_LISTEN=127.0.0.1, and HOD_LOG_FULL=1 (GAME_ENV; hs_setup.Setup.quiet_env, hs_mi.MiSetup)
  * kit_errs: a kit that names another address, or turns UPnP on, is refused by `run --check` and at every run
  * refused: a launch that can go online (online_why) is refused before any start when its exe doesn't know hod.listen or
    its OpenHoD.toml names another address or UPnP (a setting there, or REX_HOD_*, wins over HOD_*); one whose own `ml`
    steps start a game on a Mod Loader that isn't the launch's (no launch_by modloader), also with attach; a Steam start
    without the kit's word
  * Watch: from before every launch's start (not attach's) until its games are gone, the UDP sockets and TCP listeners of the
    copy's own games are read by PID, about once a second. One on another address, or sockets that can't be read: the run's
    own games are ended by PID, now and whenever one starts, and Guard refuses every later launch of the run.

Steam (mode steam-host / steam-join): Steam's own library opens UDP sockets in the game's process on every address (Valve's
relays; not the game's, and no setting of ours reaches them), so a launch with a Steam start is refused until its setup has
"steam_sockets": {"user_said": "the user's own words", "date": "2026-12-31"}. RULE: only the user can allow it. The field quotes
what they answered when they were asked just this; a coordinator's, a session's or a review's name or decision is never enough,
and nobody fills it in for them. `run --check`, the run log and the results show it. There a UDP socket elsewhere is logged once, unless it has a port of the game's; a TCP listener
elsewhere ends it as ever."""
import json
import os
import re
import socket
import struct
import sys
import threading

import hs_slots

ADDRESS = "127.0.0.1"
# (HOD_LOG_FULL: OpenHoD's log leaves out public addresses, a direct code's key and most of a Steam id, since players post it; a kit
# reads the code there. Only a test game writes them, and its logs stay on this PC: hs_private.py for what gets tracked)
GAME_ENV = {"HOD_LISTEN": ADDRESS, "HOD_LOG_FULL": "1"}
TEXT = b"IP joiners: listening on {} only (hod.listen)"   # (OpenHoD's startup.cpp, since fork 84a7fd42)
EVERY_S = 1.0
FAILS = 3   # (looks in a row that couldn't read the sockets: then the games go)
STEAM_KEY = "steam_sockets"
GAME_PORTS = frozenset(range(47661, 47668))   # (forkonline.DEFAULT_PORT, instances.LOBBY_BASE + n: what a game takes by itself)
# (routes of a Mod Loader that start a game, or an online one)
STARTS = re.compile(r"/api/(launch\b|launch_instance|play\b|online/(?!state|leave)|forkonline/(?!state|leave))")
_EXES = {}   # ({(exe, size, time): whether it has TEXT})


# ------------------------------------------------------------------------------------------------ the kit
def _walk(v, path=""):
    """(path, key, value) of every key in v, and (path, None, text) of every text in a list."""
    if isinstance(v, dict):
        for k, x in v.items():
            yield path, str(k), x
            yield from _walk(x, "%s.%s" % (path, k) if path else str(k))
    elif isinstance(v, list):
        for x in v:
            if isinstance(x, str):
                yield path, None, x
            yield from _walk(x, path)


def _on(v):
    return v is True or str(v).strip().lower() in ("1", "true", "yes", "on")


def _name(path, key):
    """The online setting a key stands for ("listen", "online", "upnp", ..), "" for any other: hod.x, HOD_X, REX_HOD_X, and x in
    a table hod."""
    k = (key or "").lower().replace("_", ".")
    k = k[4:] if k.startswith("rex.") else k
    return k[4:] if k.startswith("hod.") else k if path.split(".")[-1].lower() == "hod" else ""


def stand_in(setup):
    """Whether the launch has a stand-in router (HOD_TEST_GATEWAY=127.x.x.x:port, tools/recompfork/stand_in_router.py): the game then asks
    that one to open the port and never the real one. A build that doesn't know the variable asks nobody while it listens on 127.0.0.1."""
    env = (setup or {}).get("env")
    m = re.fullmatch(r"127\.(\d{1,3})\.(\d{1,3})\.(\d{1,3}):(\d{1,5})", str(env.get("HOD_TEST_GATEWAY", "")) if isinstance(env, dict) else "")
    return bool(m) and all(int(x) < 256 for x in m.groups()[:3]) and 0 < int(m[4]) < 65536


def kit_errs(setup, launch=None, where="setup"):
    """Errors of a launch (its merged setup, and its cases) that names another listen address or turns UPnP on."""
    out = []
    router = stand_in(setup)
    parts = [(where, setup or {})]
    parts += [("%s/%s" % (where.split(":")[0], c.get("id")), c.get("steps")) for c in (launch or {}).get("cases") or [] if isinstance(c, dict)]
    for at, part in parts:
        for path, key, v in _walk(part):
            name = _name(path, key)
            body = path.split(".")[-1].lower() == "body"
            if (name == "listen" or body and key == "listen") and str(v).strip() != ADDRESS:
                out.append("%s: %s.%s is %r: a test game listens on %s only" % (at, path, key, v, ADDRESS))
            if (name == "upnp" or body and key == "upnp") and _on(v) and not router:
                out.append("%s: %s.%s turns UPnP on: a test never asks the router for a port (only a stand-in, HOD_TEST_GATEWAY)" % (at, path, key))
            if isinstance(v, str):
                m = re.search(r"hod\.listen[\"']?\s*[=:]\s*[\"']?([^\s\"',]+)", v)
                if m and m[1] != ADDRESS:
                    out.append("%s: %s: hod.listen %s: a test game listens on %s only" % (at, path, m[1], ADDRESS))
                if not router and re.search(r"hod\.upnp[\"']?\s*[=:]\s*[\"']?(true|1|yes|on)\b", v, re.I):
                    out.append("%s: %s: turns UPnP on: a test never asks the router for a port" % (at, path))
    if STEAM_KEY in (setup or {}) and not steam_word(setup):
        out.append('%s.%s is {"user_said": the user\'s own words, "date": "YYYY-MM-DD"}: only the user can allow it' % (where, STEAM_KEY))
    for e in (setup or {}).get("edit_at_start") or []:
        if isinstance(e, dict) and str(e.get("file", "")).lower().endswith(("harmonyrecomp.toml", "openhod.toml")) and re.search(
                r"\bhod\b|listen|upnp|online", json.dumps(e), re.I):
            out.append("%s: edit_at_start changes the online settings of the game's file: use setup.toml or env, which are checked" % where)
    return list(dict.fromkeys(out))


def start_routes(launch):
    """The `ml` steps of a launch that start a game through a Mod Loader of this PC (not the sandbox box's)."""
    out = []

    def look(v):
        if isinstance(v, dict):
            if isinstance(v.get("ml"), str) and v.get("loader", "host") != "box" and STARTS.search(v["ml"]):
                out.append(v["ml"])
            if isinstance(v.get("run"), list):   # (a script that is given the route)
                out.extend(m[0] for m in (STARTS.search(x) for x in v["run"] if isinstance(x, str)) if m)
            for x in v.values():
                look(x)
        elif isinstance(v, list):
            for x in v:
                look(x)
    look([(c or {}).get("steps") for c in (launch or {}).get("cases") or []])
    return out


def online_why(setup, launch=None):
    """Why a game of this launch can go online, or "" when none can."""
    s = setup or {}
    again = [x for x in start_routes(launch) if not re.search(r"/api/(launch|play)\b", x)]
    if again:
        return "its ml steps start an online game or a second one: %s" % again[0]
    if s.get("attach"):
        return ""
    np = s.get("netplay")
    if s.get("instances"):
        return "setup.instances"
    if s.get("ml_pads"):
        return "setup.ml_pads"
    if np and not (isinstance(np, dict) and np.get("enabled", True) is False):
        return "setup.netplay"
    steps = [(c or {}).get("steps") for c in (launch or {}).get("cases") or []]
    for path, key, v in _walk({"setup": s, "steps": steps}):
        if _name(path, key) in ("online", "join") and v not in (None, False) and str(v).strip().lower() not in ("", "off"):
            return "%s.%s turns online play on" % (path, key)
        if isinstance(v, str) and not path.startswith("steps") and re.search(r"hod\.(online\s*=\s*[\"']?(?!off)[a-z]|join\s*=)", v, re.I):
            return "%s turns online play on" % path
    return ""


def is_steam(setup, launch=None):
    steps = [(c or {}).get("steps") for c in (launch or {}).get("cases") or []]   # (not a case's title or checks)
    return bool(re.search(r"steam-(host|join)", json.dumps([setup or {}, steps]), re.I))


def steam_ports(setup, launch=None):
    """None, or for a launch with a Steam start that its kit has allowed (STEAM_KEY) the ports a game of it may have itself."""
    if not is_steam(setup, launch) or not steam_word(setup):
        return None
    text = json.dumps([setup or {}, (launch or {}).get("cases") or []])
    return GAME_PORTS | {int(x) for x in re.findall(r'"(?:port|HOD_PORT|HOD_GAME_PORT|hod\.port)": "?(\d+)', text)} | {
        int(x) for x in re.findall(r"hod\.port=(\d+)", text)}


def steam_word(setup):
    """What the user said when asked to allow Steam's sockets ('"words" (date)'), or "" (see the RULE at the top)."""
    v = (setup or {}).get(STEAM_KEY)
    if not isinstance(v, dict) or set(v) != {"user_said", "date"} or not all(isinstance(x, str) and x.strip() for x in v.values()) \
            or not re.fullmatch(r"20\d\d-\d\d-\d\d", v["date"]):
        return ""
    return '"%s" (the user, %s)' % (v["user_said"].strip(), v["date"])


# ------------------------------------------------------------------------------------------------ the install
def exe_lacks(exe):
    """Why this exe can't be kept on 127.0.0.1, or None. OSError when it can't be read."""
    st = os.stat(exe)
    key = (os.path.normcase(os.path.abspath(exe)), st.st_size, st.st_mtime_ns)
    if key not in _EXES:
        with open(exe, "rb") as f:
            _EXES[key] = TEXT in f.read()
    return None if _EXES[key] else ("%s doesn't know hod.listen (no text %r): its games would listen on every address of this PC. "
                                    "Use an install of fork 84a7fd42 or newer" % (exe, TEXT.decode()))


def toml_hod(path):
    """{setting: its text} of the hod settings in a settings file ({} without the file)."""
    try:
        with open(path, encoding="utf-8-sig") as f:
            lines = f.read().splitlines()
    except FileNotFoundError:
        return {}
    sec, out = "", {}
    for ln in lines:
        x = ln.split("#")[0].strip()
        if x.startswith("["):
            sec = x.strip("[] \t").lower().replace('"', "").replace("'", "")
            continue
        k, eq, v = x.partition("=")
        k = (sec + "." if sec else "") + k.strip().lower().replace('"', "").replace("'", "")
        if eq and k.startswith("hod."):
            out[k[4:]] = v.strip().strip("\"'")
    return out


def toml_wrong(path):
    """Why a settings file would let its games listen elsewhere or ask the router, or None."""
    h = toml_hod(path)
    if h.get("listen", "") not in ("", ADDRESS):
        return "%s: hod.listen = %s (a setting there wins over HOD_LISTEN)" % (path, h["listen"])
    return "%s: hod.upnp = %s" % (path, h["upnp"]) if _on(h.get("upnp", "")) else None


def refused(setup, launch, exe, tomls=()):
    """Why this launch may not start, or None."""
    errs = kit_errs(setup, launch, "launch %s: setup" % (launch or {}).get("id"))
    if errs:
        return "; ".join(errs)
    routes = start_routes(launch)
    s = setup or {}
    if routes and (s.get("attach") or s.get("launch_by") != "modloader" and not s.get("instances")):   # (attach: no Mod Loader is
        #                                                               made, whatever launch_by says, and nothing is watched)
        return "its step %s starts a game on a Mod Loader that isn't this launch's: use launch_by modloader" % routes[0]
    if is_steam(setup, launch) and not steam_word(setup):
        return "it has a Steam start, whose sockets can't be kept on %s: only the user can allow that, in their own words (setup.%s, hs_net.py)" % (ADDRESS, STEAM_KEY)
    why = online_why(setup, launch) or next(("%s turns online play on" % p for p in tomls
                                             if toml_hod(p).get("online", "off").lower() not in ("", "off")), "")
    bad = next((w for w in map(toml_wrong, tomls) if w), None)
    if bad:
        return bad
    if not why:
        return None
    try:
        lack = exe_lacks(exe)
    except OSError as e:
        lack = "%s can't be read (%s)" % (exe, e)
    return "it can go online (%s), and %s" % (why, lack) if lack else None


# ------------------------------------------------------------------------------------------------ the sockets
def _table(fn, family, kind):
    """The raw table of GetExtendedTcpTable / GetExtendedUdpTable: (rows, bytes)."""
    import ctypes
    size, buf = ctypes.c_ulong(0), None
    for _ in range(10):   # (it can grow between the two calls)
        rc = fn(buf, ctypes.byref(size), 0, family, kind, 0)
        if rc == 0 and buf is not None:
            return struct.unpack_from("<I", buf.raw)[0], buf.raw
        if rc not in (0, 122):   # ERROR_INSUFFICIENT_BUFFER
            break
        size = ctypes.c_ulong(size.value + 4096)
        buf = ctypes.create_string_buffer(size.value)
    raise OSError("the PC's socket table can't be read (error %d)" % rc)


def sockets(pids):
    """{pid: [("udp" | "tcp", address, port)]} of the UDP sockets and TCP listeners of these processes. Raises OSError."""
    import ctypes
    pids, out = set(pids), {p: [] for p in pids}
    if not pids:
        return out
    ip = ctypes.WinDLL("iphlpapi")
    v4, v6 = socket.AF_INET, 23   # (AF_INET6 of Windows)
    # (each: function, family, table class, bytes a row, where its address / port / pid are)
    for proto, fn, family, kind, row, a_at, p_at, pid_at in (
            ("udp", ip.GetExtendedUdpTable, v4, 1, 12, 0, 4, 8), ("udp", ip.GetExtendedUdpTable, v6, 1, 28, 0, 20, 24),
            ("tcp", ip.GetExtendedTcpTable, v4, 3, 24, 4, 8, 20), ("tcp", ip.GetExtendedTcpTable, v6, 3, 56, 0, 20, 52)):
        n, b = _table(fn, family, kind)
        for i in range(n):
            o = 4 + row * i
            pid = struct.unpack_from("<I", b, o + pid_at)[0]
            if pid in pids:
                addr = b[o + a_at:o + a_at + (4 if family == v4 else 16)]
                out[pid].append((proto, socket.inet_ntop(socket.AF_INET if family == v4 else socket.AF_INET6, addr),
                                 struct.unpack_from(">H", b, o + p_at)[0]))
    return out


def wide(socks, steam=None):
    """(the sockets that are not on this PC's own address, the ones that can be the Steam library's). steam: steam_ports'."""
    bad, theirs = [], []
    for s in socks:
        if s[1] in (ADDRESS, "::1"):
            continue
        (theirs if steam is not None and s[0] == "udp" and s[2] not in steam else bad).append(s)
    return bad, theirs


def _pids(exe):
    """The running games of this copy. (One whose path can't be read isn't ours: what a run starts has the run's own rights.)"""
    tools = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    if tools not in sys.path:
        sys.path.append(tools)
    from hodlib import procs
    if not procs.processes():   # (never so on a running PC: the list couldn't be read)
        raise OSError("the PC's processes can't be listed")
    return procs.exe_pids(exe)[0]


def _text(s):
    return "%s %s:%d" % s


class Guard:
    """One run's: why says what a game did (then no launch starts any more)."""

    def __init__(self, log):
        self.log, self.why = log, None

    def before(self, setup, launch, exe, tomls=()):
        """Raises RuntimeError when this launch may not start."""
        if self.why:
            raise RuntimeError("no more starts in this run: %s" % self.why)
        why = refused(setup, launch, exe, tomls)
        if why:
            raise RuntimeError("start refused: %s" % why)

    def watch(self, setup, launch, exe):
        """The Watch of a launch (not of somebody's game: attach)."""
        if setup.get("attach"):
            return None
        return Watch(self, exe, steam_ports(setup, launch)).start()


class Watch:
    def __init__(self, guard, exe, steam=None, every=EVERY_S, read=sockets, pids=_pids, ender=hs_slots.end):
        self.guard, self.exe, self.steam, self.every = guard, exe, steam, every
        self.read, self.pids, self.ender = read, pids, ender
        self.seen, self.halt, self.th, self.fails = set(), threading.Event(), None, 0

    def start(self):
        self.th = threading.Thread(target=self._run, daemon=True)
        self.th.start()
        return self

    def _run(self):
        while not self.halt.is_set():
            try:
                self.look()
            except Exception as e:  # noqa: BLE001  (a full disk under the log, say: it goes on looking)
                print("network guard: %s: %s" % (type(e).__name__, e), file=sys.stderr)
            self.halt.wait(self.every)

    def games(self):
        """{pid: its exe}: the copy's running games, under either name of the program (an update or Roll back changes it in a run)."""
        return {pid: exe for exe in hs_slots.both_programs(self.exe) for pid in self.pids(exe)}

    def look(self):
        """One look. Ends the copy's games when one listens elsewhere, or did before in this run."""
        g, mine = self.guard, {}
        try:
            mine = self.games()
            for pid, socks in (self.read(list(mine)) if mine and not g.why else {}).items():
                bad, theirs = wide(socks, self.steam)
                new = [s for s in socks if (pid, s) not in self.seen]
                self.seen |= {(pid, s) for s in new}
                if [s for s in new if s not in theirs]:
                    g.log("sockets of game pid %d: %s" % (pid, ", ".join(_text(s) for s in new if s not in theirs)))
                if [s for s in new if s in theirs]:
                    g.log("sockets of game pid %d on other addresses, taken for the Steam library's: %s" % (
                        pid, ", ".join(_text(s) for s in new if s in theirs)))
                if bad:
                    g.why = "game pid %d listened on %s, not only on %s" % (pid, ", ".join(map(_text, bad)), ADDRESS)
                    break
            self.fails = 0
        except Exception as e:  # noqa: BLE001  (not known where it listens: as bad as elsewhere)
            self.fails += 1
            if self.fails >= FAILS:
                g.why = g.why or "where the games listen can't be read (%s: %s)" % (type(e).__name__, e)
        if g.why:
            self._end(mine)

    def _end(self, mine):
        if not mine:
            try:
                mine = self.games()
            except Exception as e:  # noqa: BLE001  (tried again at the next look)
                self.guard.log("NETWORK GUARD: %s: this copy's games can't be listed (%s)" % (self.guard.why, e))
        for pid, exe in mine.items():
            try:
                self.guard.log("NETWORK GUARD: %s: game pid %d %s" % (self.guard.why, pid, self.ender(pid, exe=os.path.realpath(exe))))
            except Exception as e:  # noqa: BLE001  (tried again at the next look)
                self.guard.log("NETWORK GUARD: %s: game pid %d not ended (%s)" % (self.guard.why, pid, e))

    def stop(self):
        """After the launch's games were stopped: one last look, then no more."""
        self.halt.set()
        if self.th:
            self.th.join(30)
        self.look()
