"""A behaviour mod's Lua scripts checked as the HoD behaviour engine loads them (Dana's request 6, `luac -p`): by
hodluac.exe (tools/luacheck/hodluac.c), built from the engine's own patched Lua 5.4.9 (tools/hodproxy/behaviour/lua),
so its answer is the engine's: a syntax error, one of Lua's limits (200 locals in one function, 255 upvalues, the
nesting the engine caps at 64), the '<close>' attribute the engine refuses, a string literal past its 64 KB cap. Nothing
runs. The Mod Loader runs it when a mod is added; `hodtools check` runs it too.

The exe: tools/bin/luacheck/hodluac.exe (a release ships it; tools/build_exe.py builds it with tools/luacheck/build.cmd);
on Linux hodluac, from tools/build_linux_helpers.sh.
Without it (a checkout that never built it) the check is skipped: available() says so."""
import os
import subprocess
import tempfile

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
_EXE = ".exe" if os.name == "nt" else ""
TIMEOUT = 60   # (seconds for one mod's scripts; each is at most 1 MB)


def exe(root=None):
    """hodluac.exe's path, or None when it isn't there."""
    p = os.path.join(root or _ROOT, "tools", "bin", "luacheck", "hodluac" + _EXE)
    return p if os.path.isfile(p) else None


def available(root=None):
    return exe(root) is not None


def lua_scripts(patch):
    """[(script id, bytes)]: the Lua scripts of a hodmod.Patch's behaviour block, in its order."""
    b = patch.m.get("behaviour") or {}
    return [(s["id"], patch.files[s["file"]]) for s in b.get("scripts") or [] if s["kind"] == "lua"]


def check(scripts, root=None):
    """scripts: [(script id, bytes)] -> [message] for the ones the engine would not load ("<id>:<line>: <what>"), []
    when every one loads. None when hodluac.exe is not there (nothing checked). Raises OSError when it can't run."""
    path = exe(root)
    if path is None:
        return None
    if not scripts:
        return []
    with tempfile.TemporaryDirectory(prefix="hodluac_") as tmp:
        args = [path]
        for n, (sid, text) in enumerate(scripts):
            with open(os.path.join(tmp, "%d.lua" % n), "wb") as out:
                out.write(text)
            args += [sid, "%d.lua" % n]   # (relative to cwd: a temp folder the ANSI code page can't spell still works)
        try:
            r = subprocess.run(args, cwd=tmp, capture_output=True, timeout=TIMEOUT, stdin=subprocess.DEVNULL,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except subprocess.TimeoutExpired:
            raise OSError("the Lua check took over %d s" % TIMEOUT) from None
    out = r.stdout.decode("utf-8", "replace").splitlines()
    if r.returncode == 0:
        return []
    if r.returncode != 1:
        raise OSError("the Lua check failed: %s" % r.stderr.decode("utf-8", "replace").strip()[-200:])
    return [m for m in out if m.strip()]   # (each "<id>:<line>: <what>", or "<id>: <what>" without a line)


def problem(patch, root=None):
    """The reason a mod can't be added for its Lua scripts ("its Lua script ... doesn't load: ..."), or "" (they all
    load, it has none, or hodluac.exe is not there)."""
    try:
        bad = check(lua_scripts(patch), root)
    except OSError:
        return ""   # (the check itself couldn't run: the engine still reports a script that doesn't load, at the start)
    if not bad:
        return ""
    return "its Lua script%s won't load in the game (the behaviour engine's Lua 5.4 says: %s)" % (
        "s" if len(bad) > 1 else "", "; ".join(bad[:4]) + (" ..." if len(bad) > 4 else ""))
