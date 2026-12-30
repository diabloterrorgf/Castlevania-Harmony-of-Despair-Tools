"""The Mod Loader's live log (Behaviour API v0.20 B, v0.21 J follow-up 4): the HoD proxy's log of this start and the
four before it (hodproxy.log, hodproxy.1.log .. hodproxy.4.log next to the game, in hodmods\\), read from an offset so
the page can tail it while the game runs, and split into lines the page filters by mod and level.

A line the engine writes about a mod starts "<mod id>: ". A script line follows with "[level] <seconds> t=<tick>
<owner> <event> <where>: <text>" (bh_lua.h lm_log_values; WASM: "- wasm"), an engine line with anything else ("limit:
...", "memory warning: ...", "budget ...", "not loaded: ...", "turned off ..."). Lines of the proxy itself have no mod.
Logs never hold other players' names or save data (the engine writes none).

OpenHoD writes no hodproxy.log: its engine's lines go into the game's own log, "<date> <time> <level> <module> t<thread>
openhod: <line>". Then the starts are the game logs, newest first (fork_logs), and only those lines are shown, without
their head.
"""
import glob
import os
import re

MAX_READ = 256 << 10   # bytes per request (the page asks again from the new offset)
STARTS = 5             # hodproxy.log and hodproxy.1.log .. hodproxy.4.log (hodproxy.cpp keeps them)

_SCRIPT = re.compile(r"^\[(debug|info|warn|error)\] ([0-9.]+) (?:t=(\d+) (p\d+|-) )?(\S+) (\S+): (.*)$")
_MOD = re.compile(r"^([A-Za-z0-9_.\-]{1,47}): (.*)$")
_WARN = re.compile(r"^(limit: |memory warning|budget (warning|over)|turned off|not loaded|stopped|error|WebAssembly trap|"
                   r"Lua error|fail)", re.I)


def log_path(hm, start=0):
    """The log of the start `start` back (0: this one, 1-4 the ones before) in the hodmods folder hm."""
    if not isinstance(start, int) or not 0 <= start < STARTS:
        raise ValueError("start is 0-%d" % (STARTS - 1))
    return os.path.join(hm, "hodproxy.log" if start == 0 else "hodproxy.%d.log" % start)


FORK_HEAD = "openhod: "
OWN_LOGS = ("OpenHoD.log", "OpenHoD.prev.log", "harmonyrecomp.log", "harmonyrecomp.prev.log")   # (the last two: tools before 1.0.0)


def fork_logs(exe, data):
    """OpenHoD's last STARTS game logs, newest first: [(name, path)]. data: the Mod Loader's data folder (its own start's
    log and the one before: instances.fork_log_args); any other start (the Level Editor's Play, the exe itself) logs in
    the logs folder beside the exe, a file each."""
    out = []
    for d, label, names in ((os.path.join(data, "game_logs", "1"), "game_logs/1", OWN_LOGS),
                            (os.path.join(os.path.dirname(exe), "logs"), "logs", None)):
        for p in [os.path.join(d, n) for n in names] if names else \
                [p for n in ("OpenHoD", "harmonyrecomp") for p in glob.glob(os.path.join(glob.escape(d), n + "*.log"))]:
            try:
                out.append((os.stat(p).st_mtime_ns, "%s/%s" % (label, os.path.basename(p)), p))
            except OSError:
                pass
    return [(name, p) for _, name, p in sorted(out, reverse=True)[:STARTS]]


# OpenHoD's lines about a module (a character's or an enemy's own code) it does not run in this start (src/hod/host.cpp
# RegisterModules, src/hod/modules.cpp Read): the module's file in the game, then why.
_LEFT_OUT = re.compile(r"openhod: modules: (\S+) ?(?:left out: (.+)|: (host library missing.*)|"
                       r"is (offered at two player slots).*)$")


def modules_left_out(path, limit=4 << 20):
    """[(module file name, why)] of the modules the game left out, from the log of the start it writes now; [] when the
    log can't be read. (The lines come at the start of the log: `limit` bytes are read.)"""
    try:
        with open(path, "rb") as f:
            text = f.read(limit).decode("utf-8", "replace")
    except OSError:
        return []
    out = {}
    for line in text.splitlines():
        m = _LEFT_OUT.search(line)
        if m:
            out[re.split(r"[/\\]", m.group(1).rstrip(":"))[-1]] = m.group(2) or m.group(3) or m.group(4)
    return sorted(out.items())


def parse_line(text, mods=None):
    """{"text", "mod", "level", "secs", "tick", "owner", "event", "where", "msg"} of one log line. mod: the id before
    ": " when it is one of `mods` (a set of known ids; None: any id-like word followed by ": " that is not a proxy
    word such as "behaviour" or "features"), else None. level: the script line's, or "engine" / "warn" for the
    engine's lines about a mod, or "proxy" for the proxy's own lines."""
    out = {"text": text, "mod": None, "level": "proxy", "secs": None, "tick": None, "owner": None, "event": None,
           "where": None, "msg": text}
    m = _MOD.match(text)
    if not m or (mods is not None and m.group(1) not in mods) or (mods is None and m.group(1) in _PROXY_WORDS):
        return out
    out["mod"], rest = m.group(1), m.group(2)
    s = _SCRIPT.match(rest)
    if s:
        out.update(level=s.group(1), secs=float(s.group(2)), tick=int(s.group(3)) if s.group(3) else None,
                   owner=s.group(4), event=s.group(5), where=s.group(6), msg=s.group(7))
    else:
        out.update(level="warn" if _WARN.match(rest) else "engine", msg=rest)
    return out


# the proxy's own line heads (hodproxy.cpp, features.h, the engine's global lines): never a mod id
_PROXY_WORDS = {"hodproxy", "behaviour", "features", "modules", "baseclones", "fastplay", "collshapes", "redirects",
                "dxgi", "hub", "boot", "wasm", "lua", "store", "stores", "charhost", "roster", "music", "glyphs",
                "familiars", "nathan", "warning", "enemypaths", "bcx", "kinds", "hook", "hubcore", "hitcensus", "census",
                "ai", "hubtest", "hubtestcell"}


def read_fork(logs, start=0, offset=0, mods=None, file=None, limit=MAX_READ):
    """read's answer from fork_logs' files. file: the last answer's "file"; another one now (a newer start's log) is read
    from its start, with reset true. Parts without a line of the engine are read over, so no lines means the end."""
    if not isinstance(start, int) or not 0 <= start < STARTS:
        raise ValueError("start is 0-%d" % (STARTS - 1))
    if start >= len(logs):
        return {"file": OWN_LOGS[0], "exists": False, "size": 0, "mtime": 0, "offset": 0, "reset": bool(file and offset),
                "lines": []}
    name, path = logs[start]
    moved = bool(file) and file != name
    offset, reset = 0 if moved else offset, moved
    while True:
        res = _read(path, offset, limit)
        res["file"] = name
        res["reset"] = reset = reset or res["reset"]
        res["lines"] = [parse_line(t.split(FORK_HEAD, 1)[1], mods) for t in res["lines"] if FORK_HEAD in t]
        if res["lines"] or res["offset"] in (offset, res["size"]):
            return res
        offset = res["offset"]


def read(hm, start=0, offset=0, mods=None, limit=MAX_READ):
    """What the page shows next: {"file", "exists", "size", "mtime", "offset", "reset", "lines"}. offset: where the
    last read ended (0 the first time). When the file is shorter than offset (a new start rewrote it) the read starts
    over and reset is true. Only whole lines are returned; offset is the byte after the last one."""
    res = _read(log_path(hm, start), offset, limit)
    res["lines"] = [parse_line(t, mods) for t in res["lines"]]
    return res


def _read(path, offset, limit):
    """read's answer for one file, its lines as texts."""
    res = {"file": os.path.basename(path), "exists": False, "size": 0, "mtime": 0, "offset": 0, "reset": False,
           "lines": []}
    try:
        st = os.stat(path)
    except OSError:
        return res
    res.update(exists=True, size=st.st_size, mtime=int(st.st_mtime))
    offset = max(0, int(offset or 0))
    if offset > st.st_size:
        offset, res["reset"] = 0, True
    with open(path, "rb") as f:
        f.seek(offset)
        data = f.read(max(0, min(limit, st.st_size - offset)))
    end = data.rfind(b"\n")
    if end < 0 and len(data) >= limit:   # (one line longer than a read: given in pieces, never stuck)
        end = len(data) - 1
    if end < 0:
        res["offset"] = offset   # (no whole line yet)
        return res
    data = data[:end + 1]
    res["offset"] = offset + len(data)
    text = data.decode("utf-8", "replace")
    if not text.endswith("\n"):   # (a piece of a long line)
        text += "\n"
    res["lines"] = [t.rstrip("\r") for t in text.split("\n")[:-1]]
    return res
