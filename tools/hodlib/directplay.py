"""OpenHoD direct play from the tools (T-le-direct-play; OPENHOD_DIRECT_PLAY_RE.md 7, OPENHOD_GAME_API.md 4.4).

The Level Editor's Play and the Mod Loader's Start start an OpenHoD build straight into a chapter:
- cold start: the launch command gets `--play.chapter=<stage or number> [--play.character=<UUID or id>] [--play.difficulty=<d>]`
  and the game is started with a `control` API token on the inherited token pipe (openhodapi.start_with_tokens), so this
  process can drive it afterwards. The tokens stay in this process's memory (never in a file or the command line).
- the game already runs (started by this process): the next Play goes through the API: `stage.play` with the chapter
  (the stage's files are read again, so an edit applies); it answers at once and finishes with a `play_done` event, which is
  waited for.
A game this process did not start (or whose tokens are gone) can't be driven: the caller closes it and starts cold.
- every Mod Loader start of a build serving game API 6 or later (api_route) comes through start() too, with no chapter
  (T-modloader-openhod-api): the Mod Loader then reads the game through client() (stage.list, game.scene, mods.loaded,
  settings.set), never by opening the process, and a later Start into a chapter is a stage.play.
The older PC build never comes here (the callers check enemyproxy.is_fork first).
"""
from __future__ import annotations

import os
import sys
import threading
import time
import uuid

if __package__ in (None, ""):   # (run as a script: the CLI the kits call)
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import openhodapi  # noqa: E402

LOCK = threading.RLock()   # (SESSION's own changes; never held across a wait for the game)
REPLAY_LOCK = threading.Lock()   # (one re-Play at a time)
SESSION = {}   # {proc, instance, launch_id, tokens, play}: the game this process started with a control token
DONE_WAIT = 90.0   # seconds the re-Play waits for play_done (a stage start loads the chapter)
INSTANCES = {}   # {n: {proc, instance, launch_id, tokens}}: Start Instance n's games started with tokens (start_instance)
GRANTS = ("read", "control")


class PlayError(RuntimeError):
    """A direct play the game refused or could not finish; the text is for the player."""


FEATURE = "direct-play"   # (the stamp's kFeatures name)
GAME_API_FEATURE = "game-api"
MIN_API = 2   # (stage.play / stage.reload / play_done are "since API 2": an API 1 build has the pipe but no such command)
ROUTE_API = 6   # (stage.list, mods.loaded, settings.set: the Mod Loader's reads of a game it started, OPENHOD_GAME_API §4.5)


def stamp_supports(stamp):
    """Whether an OpenHoD stamp (openhod.json as a dict) has direct play: "direct-play" in its features, or "game-api"
    with the stamp's "game_api" [oldest, newest] naming API 2 or later."""
    feats = stamp.get("features")
    feats = {x for x in feats if isinstance(x, str)} if isinstance(feats, list) else set()
    if FEATURE in feats:
        return True
    api = stamp.get("game_api")
    return (GAME_API_FEATURE in feats and isinstance(api, list) and len(api) == 2
            and isinstance(api[1], int) and not isinstance(api[1], bool) and api[1] >= MIN_API)


def stamp_api(stamp):
    """The newest game API an OpenHoD stamp serves ("game_api": [oldest, newest]), 0 when none."""
    api = stamp.get("game_api") if isinstance(stamp, dict) else None
    if isinstance(api, list) and len(api) == 2 and isinstance(api[1], int) and not isinstance(api[1], bool):
        return api[1]
    return 0


def api_route(exe):
    """Whether the Mod Loader starts this game with tokens and reads it only through the game API: an OpenHoD build
    serving game API ROUTE_API or later (stage.list, mods.loaded, settings.set). Older builds keep the old way, and so
    does a fork with the HoD proxy on it for a proxy test (hodmods/proxy-on-fork.keep: not fork_without_proxy)."""
    from hodlib import enemyproxy
    try:
        return bool(exe) and enemyproxy.fork_without_proxy(exe) and stamp_api(enemyproxy._fork_stamp(exe)) >= ROUTE_API
    except (OSError, ValueError):
        return False


def supported(exe):
    """Whether the game is an OpenHoD build whose stamp lists direct play (stamp_supports)."""
    from hodlib import enemyproxy
    try:
        return bool(exe) and enemyproxy.is_fork(exe) and stamp_supports(enemyproxy._fork_stamp(exe))
    except (OSError, ValueError):
        return False


def play_args(chapter, character=None, difficulty=None):
    """The launch options of a cold direct play. chapter: a number, a stage name (stage31_99) or a UUID.
    character: a UUID, or the game's id, which counts from 1 (the lobby's number + 1)."""
    if chapter is None or str(chapter).strip() == "":
        raise ValueError("direct play needs a chapter")
    out = ["--play.chapter=%s" % str(chapter).strip()]
    if character is not None and str(character) != "":
        if str(character) == "0":   # (the game refuses it: a lobby number got here)
            raise ValueError("a character's id counts from 1")
        out.append("--play.character=%s" % character)
    if difficulty:
        if difficulty not in ("normal", "hard"):
            raise ValueError("difficulty is normal or hard")
        out.append("--play.difficulty=%s" % difficulty)
    return out


def play_key(chapter, character=None, difficulty=None):
    return (str(chapter), None if character in (None, "") else str(character), difficulty or None)


def start(cmd, env, chapter=None, character=None, difficulty=None, start_fn=None, **kw):
    """Starts the game, cold into the chapter (None: as a plain start, to its title), with read and control tokens
    this process keeps: -> the process. env: a HOD_LAUNCH_ID is made when it has none (the game serves its API pipe
    only with one) and written back into env when env is a dict, so the caller's other users of it see the same id."""
    base = os.environ if env is None else env
    if not base.get("HOD_LAUNCH_ID"):
        lid = uuid.uuid4().hex
        if isinstance(env, dict):
            env["HOD_LAUNCH_ID"] = lid
        base = dict(base, HOD_LAUNCH_ID=lid)
    env = dict(base)
    full = list(cmd) + (play_args(chapter, character, difficulty) if chapter not in (None, "") else [])
    with LOCK:
        SESSION.clear()
        proc, tokens = openhodapi.start_with_tokens(full, env=env, grants=GRANTS, start=start_fn, **kw)
        SESSION.update(proc=proc, instance=int(env.get("HOD_INSTANCE") or 1), launch_id=env["HOD_LAUNCH_ID"],
                       tokens=tokens,
                       play=play_key(chapter, character, difficulty) if chapter not in (None, "") else None)
    return proc


def start_instance(n, cmd, env, start_fn=None, **kw):
    """Starts instance n (2 up) with read and control tokens of its own, kept in INSTANCES[n]: -> the process. SESSION
    (the game Play started) is not touched. env needs the instance's HOD_INSTANCE and HOD_LAUNCH_ID."""
    proc, tokens = openhodapi.start_with_tokens(list(cmd), env=env, grants=GRANTS, start=start_fn, **kw)
    with LOCK:
        INSTANCES[int(n)] = dict(proc=proc, instance=int(env["HOD_INSTANCE"]), launch_id=env["HOD_LAUNCH_ID"],
                                 tokens=tokens)
    return proc


def session(n=1):
    """A copy of instance n's session ({} when this process started none with tokens)."""
    with LOCK:
        return dict(SESSION if n == 1 else INSTANCES.get(n) or {})


def owns(pid):
    """Whether process pid is the game this process started with tokens (and it still runs)."""
    p = SESSION.get("proc")
    return bool(p) and p.poll() is None and getattr(p, "pid", None) == pid


def client(level="read", timeout=10.0, name="hodtools-loader"):
    """A new API client on the game this process started (its read or control token): the caller closes it. Raises
    ConnectionError when there is no such game, or openhodapi's errors when its pipe doesn't answer."""
    with LOCK:
        s = dict(SESSION)
    p = s.get("proc")
    if not p or p.poll() is not None or level not in (s.get("tokens") or {}):
        raise ConnectionError("no game started from here with a %s token is running" % level)
    return openhodapi.Client.connect(s["instance"], s["launch_id"], s["tokens"][level], client=name, timeout=timeout)


def forget():
    with LOCK:
        SESSION.clear()


def running():
    """Whether the game this process started with a control token is still running."""
    p = SESSION.get("proc")   # (no lock: a re-Play waiting for the game must not block a look)
    return bool(p) and p.poll() is None


def _connect(timeout=10.0):
    s = SESSION
    return openhodapi.Client.connect(s["instance"], s["launch_id"], s["tokens"]["control"], client="hodtools-play",
                                     timeout=timeout)


def _run(c, name, args, timeout):
    """One play command and its play_done: -> the play_done data. Raises PlayError."""
    sub = c.subscribe(["play_done"])
    try:
        r = c.call(name, args)
        pid = r.get("play") if isinstance(r, dict) else None
        end = time.time() + timeout
        while True:
            left = end - time.time()
            if left <= 0:
                raise PlayError("the game did not finish starting the stage within %d s" % timeout)
            ev = c.next_event(timeout=min(left, 5.0))
            if not ev and c.closed:
                raise ConnectionError("the game closed the API pipe")
            if not ev or ev.get("event") != "play_done":
                continue
            d = ev.get("data") or {}
            if pid is not None and d.get("play") not in (None, pid):
                continue   # (an earlier request's end)
            return d
    finally:
        try:
            c.unsubscribe(sub)
        except (openhodapi.ApiError, ConnectionError, OSError):
            pass


def replay_on(c, chapter, character=None, difficulty=None, same=True, timeout=DONE_WAIT):
    """The re-Play on a connected client: stage.play with the chapter, always by its name: the stage the game is in can
    be another one by now (a level that leads on, nextchapter.py), and a stage.reload would restart that. Its files are read again
    either way. Without a chapter (the CLI) stage.reload. -> "reload" (`same`: the request the game last got, or no chapter) or
    "play". Raises PlayError naming what the game said."""
    args = {"chapter": str(chapter)}
    if character not in (None, ""):
        args["character"] = int(character) if str(character).isdigit() else str(character)
    if difficulty:
        args["difficulty"] = difficulty
    tried = []
    named = chapter not in (None, "")
    for name, a in ([("stage.play", args)] if named else [("stage.reload", {})] if same else []):
        try:
            d = _run(c, name, a, timeout)
        except openhodapi.ApiError as e:
            tried.append("%s: %s%s" % (name, e.error, " (%s)" % e.detail if e.detail else ""))
            continue
        if d.get("ok") or d.get("ok") is None and not d.get("error"):
            return "reload" if same or not named else "play"
        tried.append("%s: %s" % (name, d.get("error") or d.get("needs") or "refused"))
    raise PlayError("the game would not start the stage (%s)" % "; ".join(tried or ["no chapter named"]))


def replay(chapter, character=None, difficulty=None, timeout=DONE_WAIT):
    """Plays again in the game this process started (replay_on over its control token; a reload when the request is
    the one the game last played). Raises PlayError (the game's own words) when it is not driveable or refuses."""
    key = play_key(chapter, character, difficulty)
    with REPLAY_LOCK:
        if not running():
            raise PlayError("the game is not running from here")
        try:
            with LOCK:
                c = _connect()
        except (openhodapi.ApiError, ConnectionError, TimeoutError, OSError) as e:
            raise PlayError("the game's API pipe did not answer (%s)" % e) from None
        try:
            how = replay_on(c, chapter, character, difficulty, SESSION.get("play") == key, timeout)
            with LOCK:
                SESSION["play"] = key
            return how
        except (ConnectionError, TimeoutError, OSError) as e:
            raise PlayError("the game's API pipe closed (%s)" % e) from None
        finally:
            c.close()


def _main(argv):
    """CLI for Game-sense kits: `replay --access FILE --chapter C [--character N] [--difficulty D] [--fresh]` connects with
    the access file's control token, starts the chapter (stage.play; without --chapter
    the stage the game is in, stage.reload) and prints one JSON line."""
    import argparse
    import json
    ap = argparse.ArgumentParser(prog="directplay.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("replay")
    r.add_argument("--access", required=True)
    r.add_argument("--chapter", default="", help="the chapter to start; none: the stage the game is in, again")
    r.add_argument("--character")
    r.add_argument("--difficulty")
    r.add_argument("--fresh", action="store_true", help="say \"play\", not \"reload\", in the answer; needs --chapter")
    r.add_argument("--timeout", type=float, default=DONE_WAIT)
    a = ap.parse_args(argv)
    try:
        with openhodapi.Client.from_access(a.access, client="directplay-replay", level="control") as c:
            out = {"ok": replay_on(c, a.chapter, a.character, a.difficulty, not a.fresh, a.timeout)}
    except (PlayError, openhodapi.ApiError, ConnectionError, TimeoutError, OSError, ValueError) as e:
        out = {"error": type(e).__name__, "detail": str(e)}
    print(json.dumps(out))
    return 0 if "ok" in out else 1


if __name__ == "__main__":
    sys.exit(_main(sys.argv[1:]))
