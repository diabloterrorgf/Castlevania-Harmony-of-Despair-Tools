"""The Mod Loader's live log (Behaviour API v0.20 B, v0.21 J follow-up 4): the HoD proxy's log of this start and the
four before it (hodproxy.log, hodproxy.1.log .. hodproxy.4.log next to the game, in hodmods\\), read from an offset so
the page can tail it while the game runs, and split into lines the page filters by mod and level.

A line the engine writes about a mod starts "<mod id>: ". A script line follows with "[level] <seconds> t=<tick>
<owner> <event> <where>: <text>" (bh_lua.h lm_log_values; WASM: "- wasm"), an engine line with anything else ("limit:
...", "memory warning: ...", "budget ...", "not loaded: ...", "turned off ..."). Lines of the proxy itself have no mod.
Logs never hold other players' names or save data (the engine writes none).
"""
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


def read(hm, start=0, offset=0, mods=None, limit=MAX_READ):
    """What the page shows next: {"file", "exists", "size", "mtime", "offset", "reset", "lines"}. offset: where the
    last read ended (0 the first time). When the file is shorter than offset (a new start rewrote it) the read starts
    over and reset is true. Only whole lines are returned; offset is the byte after the last one."""
    path = log_path(hm, start)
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
    res["lines"] = [parse_line(t.rstrip("\r"), mods) for t in text.split("\n")[:-1]]
    return res
