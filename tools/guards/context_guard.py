"""Claude Code PostToolUse hook: tell a long session how big its context is, so it hands off in time.

Why (token review 2026-12-06): the coordinator and two Game-sense sessions ran at about 230k context all day (peaks of
366k, then auto-compact) and made about 70% of the day's usage, because every turn re-reads the whole context. The
rule "fresh sessions over long ones, roughly over 200k" in ~/.claude/CLAUDE.md never fired: no session ever checked
its size, and the "nothing still running" clean point never came while relays and agents kept arriving.

What it does: reads the last main-chain usage from the session's transcript (input + cache read + cache write = the
context the model just read). Silent below 300k. From 300k it adds a short note to the session's context, at the first
crossing and then each further 25k. From 350k the note says to stop starting new work and hand off as soon as what is
running returns, and repeats every 10 tool calls. Subagents are skipped (they end on their own). Main coordinators
(found by their brief) and long-running Game-sense/test owners (found by their current session title: "... owner",
"Test window ...", "GAME TESTING - ...", Game-sense, autoplay, kit) use 350k/400k instead.

Wire-up: ~/.claude/settings.json, hooks.PostToolUse, no matcher, command
`py -3 -I "<project>/tools/guards/context_guard.py"`. State per session sits in %TEMP%/claude_context_guard.
Thresholds: CONTEXT_GUARD_SOFT / CONTEXT_GUARD_HARD (tokens). `--selftest` runs the built-in cases;
`--measure TRANSCRIPT` prints the size it would see. Any error inside the guard prints nothing and exits 0.
"""
import json
import os
import re
import sys
import tempfile

SOFT = int(os.environ.get("CONTEXT_GUARD_SOFT", "300000"))
HARD = int(os.environ.get("CONTEXT_GUARD_HARD", "350000"))
# Coordinators may keep more context (user, 2026-12-07: "coordinators can keep context to 400k").
COORD_SOFT = int(os.environ.get("CONTEXT_GUARD_COORD_SOFT", "350000"))
COORD_HARD = int(os.environ.get("CONTEXT_GUARD_COORD_HARD", "400000"))
COORD_RE = re.compile(rb"(?:You are(?: now)?|Rename yourself|renamed? (?:this session|yourself)(?: to)?) \\?\"?Main coordinator \d+")
# Long-running Game-sense / test owners get the coordinator limits too (user via coordinator 20, 2026-12-07: autoplay
# owners, test windows and kit owners kept running out at 200k). Found by the session's own current title (the
# set_session_title "custom-title" entries in its transcript), not by brief text, which also names other sessions.
# Not sticky: a reserve renamed to an ordinary task drops back to 300k/350k (user, 2026-12-07: "Change limit to minimum 300k for all sessions").
OWNER_TITLE_RE = re.compile(r"(?i)\bowner\b|^test window\b|^GAME TESTING - |\bgame-sense\b|\bautoplay\b|\bkits?\b")
TITLE_RE = re.compile(rb'"customTitle"\s*:\s*("(?:[^"\\]|\\.)*")')
SOFT_STEP = 25000      # re-warn each time the context grows this much past the last soft note
HARD_EVERY = 10        # above HARD, repeat the note every N tool calls
TAIL_BYTES = 4 << 20   # read at most this much from the end of the transcript
STATE_DIR = os.path.join(tempfile.gettempdir(), "claude_context_guard")


def context_size(path):
    """Tokens the model read on the last main-chain assistant turn, or None."""
    with open(path, "rb") as f:
        f.seek(0, 2)
        end = f.tell()
        f.seek(max(0, end - TAIL_BYTES))
        data = f.read()
    for line in reversed(data.splitlines()):
        if b'"usage"' not in line or b'"assistant"' not in line:
            continue
        try:
            j = json.loads(line)
        except ValueError:
            continue  # first line of the tail may be cut
        if j.get("type") != "assistant" or j.get("isSidechain"):
            continue
        u = (j.get("message") or {}).get("usage")
        if not u:
            continue
        return (u.get("input_tokens", 0) + u.get("cache_read_input_tokens", 0)
                + u.get("cache_creation_input_tokens", 0))
    return None


def scan(path, start=0):
    """(coordinator brief found, last session title or None, offset scanned to) for the transcript part from `start`
    (minus an overlap), so each tool call reads just the new part of the transcript."""
    with open(path, "rb") as f:
        f.seek(max(0, start - 256))
        data = f.read()
        end = f.tell()
    title = None
    for line in data.splitlines():
        if b'"custom-title"' not in line:
            continue
        for m in TITLE_RE.finditer(line):
            try:
                title = json.loads(m.group(1).decode("utf-8", "replace"))
            except ValueError:
                pass
    return bool(COORD_RE.search(data)), title, end


def is_owner_title(title):
    return bool(title) and bool(OWNER_TITLE_RE.search(title))


def decide(size, state, soft=None, hard=None):
    """Return (note or None, new state). state: {"calls": n, "last_soft": tokens, "last_hard_call": n}."""
    SOFT = soft or globals()["SOFT"]
    HARD = hard or globals()["HARD"]
    state = dict(state)
    state["calls"] = state.get("calls", 0) + 1
    if size is None or size < SOFT:
        # after a compact or hand-off the context is small again: start over
        return None, {"calls": state["calls"]}
    k = size // 1000
    if size >= HARD:
        last = state.get("last_hard_call")
        if last is not None and state["calls"] - last < HARD_EVERY:
            return None, state
        state["last_hard_call"] = state["calls"]
        return (f"CONTEXT GUARD: this session's context is {k}k tokens, over the {HARD // 1000}k hard limit "
                "(~/.claude/CLAUDE.md, 'Fresh sessions over long ones'). Every turn re-reads all of it. "
                "Start no new work, agents, reviews or test runs. As soon as what is already running returns, "
                "update and commit your start-here/handover file, start the fresh session from it, and hand over. "
                "Relays that arrive meanwhile go into the handover, not into new work here."), state
    last_soft = state.get("last_soft")
    if last_soft is not None and size - last_soft < SOFT_STEP:
        return None, state
    state["last_soft"] = size
    return (f"CONTEXT GUARD: this session's context is {k}k tokens, over the {SOFT // 1000}k mark "
            "(~/.claude/CLAUDE.md, 'Fresh sessions over long ones'). Plan the hand-off: at the next finished step, "
            "start nothing new; when what is running returns, update your start-here file and hand off to a fresh "
            f"session. At {HARD // 1000}k this becomes mandatory."), state


def main():
    try:
        hook = json.loads(sys.stdin.read() or "{}")
        if hook.get("agent_id") or hook.get("agent_type"):
            return  # subagent call
        path = hook.get("transcript_path")
        sid = hook.get("session_id") or "unknown"
        if not path or not os.path.isfile(path):
            return
        size = context_size(path)
        os.makedirs(STATE_DIR, exist_ok=True)
        sp = os.path.join(STATE_DIR, "".join(c for c in sid if c.isalnum() or c in "-_") + ".json")
        try:
            with open(sp, encoding="utf-8") as f:
                state = json.load(f)
        except (OSError, ValueError):
            state = {}
        if state.get("off"):
            # the user turned the limit off for this one session (2026-12-08: "Remove the scripted context limit of
            # this room, let it auto compact"): {"off": true} in its state file; silent from then on
            return
        if size is not None and size >= SOFT:
            # a reserve can be briefed as coordinator or renamed later: scan the new part of the transcript each time
            found, title, state["coord_at"] = scan(path, state.get("coord_at", 0))
            state["coord"] = bool(state.get("coord")) or found
            if title is not None:
                state["title"] = title
        coord = state.get("coord", False)
        big = coord or is_owner_title(state.get("title"))
        old = dict(state)
        note, state = decide(size, state, *((COORD_SOFT, COORD_HARD) if big else ()))
        for k in ("coord", "coord_at", "title"):
            if k in old:
                state.setdefault(k, old[k])
        with open(sp, "w", encoding="utf-8") as f:
            json.dump(state, f)
        if note:
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": note}}))
    except Exception:
        pass  # never get in the way of a tool call


def selftest():
    s = {}
    seq = [(200000, False), (250000, False), (301000, True), (310000, False), (326000, True), (340000, False),
           (351000, True)] + [(352000, False)] * 9 + [(353000, True), (90000, False), (305000, True)]
    for i, (size, want) in enumerate(seq):
        note, s = decide(size, s)
        assert bool(note) == want, (i, size, note, s)
    assert decide(None, {})[0] is None
    s = {}
    for size, want in [(260000, False), (351000, True), (360000, False), (401000, True)]:
        note, s = decide(size, s, COORD_SOFT, COORD_HARD)
        assert bool(note) == want, (size, note, s)
    assert COORD_RE.search(b'"content":"You are now Main coordinator 20 for the HoD')
    assert COORD_RE.search(b'Rename yourself \\"Main coordinator 21\\".')
    assert not COORD_RE.search(b'report to it: the session named \\"Main coordinator 19\\"')
    for t in ["Ch1 autoplay owner (87)", "GAME TESTING - Ch1 autoplay owner (87)", "Menace room owner (92)",
              "Test window C2: two-PC checks", "Folded kit F8 limits", "Game-sense menu sub-pages (81)",
              "Loader live kits owner (84)"]:
        assert is_owner_title(t), t
    for t in [None, "", "Reserve 92 (idle)", "Main coordinator 20", "Context-size guard hook",
              "Gergoth room-x mode 2 fix", "Token usage review for today (read-only)"]:
        assert not is_owner_title(t), t
    import os as _os
    p = _os.path.join(tempfile.gettempdir(), "context_guard_selftest.jsonl")
    with open(p, "w", encoding="utf-8") as f:
        f.write(json.dumps({"type": "user", "message": {"content": "brief naming Test window A2 and Main coordinator 9"}}) + "\n")
        f.write(json.dumps({"type": "custom-title", "customTitle": "Reserve 85 (idle)"}) + "\n")
        f.write(json.dumps({"type": "custom-title", "customTitle": "Ch1 \"autoplay\" owner (85)"}) + "\n")
    c, t, off = scan(p)
    assert (c, t) == (False, 'Ch1 "autoplay" owner (85)') and off > 0, (c, t, off)
    assert scan(p, off + 10_000)[1] is None
    _os.remove(p)
    print("context_guard selftest: ok")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    elif "--measure" in sys.argv:
        print(context_size(sys.argv[sys.argv.index("--measure") + 1]))
    else:
        main()
