"""Every log line of the online code goes through privacy.h: players post their logs in public (B-fork-log-shows-address).

  python src/online/tests/check_logs.py            (run_tests.cmd runs it)
  python src/online/tests/check_logs.py --selftest

A REXLOG_* call with a value in it ("{}") in src/online, or in the Online page's and the lobby invite's game files, is told: write
ONLINE_LOG, ONLINE_WARN or ONLINE_ERROR (src/online/game/game.h) instead, or put the text through privacy::Private. PLAIN has the
calls that were looked at and have nothing from outside but numbers, chapter and member names. No printf, SDL_Log or file in the
online code writes a log either."""
import os
import re
import sys

SRC = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ALSO = ("hod/ports/online_page_game.cpp", "hod/ports/invite_game.cpp", "online_page.cpp")
# (file: how many such calls it may have, and what is in them)
PLAIN = {
    "online/game/chsync_game.cpp": (5, "chapters' and members' names, message sizes"),
    "online/game/countsync_game.cpp": (3, "enemy counts, a member's number"),
    "online/game/idsync_game.cpp": (1, "characters' and items' names, a member's name"),
    "online/game/modsync_game.cpp": (1, "mods' and members' names"),
    "online/game/nettap.cpp": (1, "a message's type and size"),
    "online/game/seedwait_game.cpp": (3, "seconds, the session's state"),
    "online/game/sessions.cpp": (1, "a count"),
    "online/game/unlocks.cpp": (1, "a member's number"),
    "online/link/steam/link_steam.cpp": (1, "why Steam's library can't be opened, to stderr"),
}
# (these calls as they are; anything else in their files counts)
SAME = ('REXLOG_INFO("[online] test: would copy {} characters", text.size())', 'REXLOG_INFO("[online] lobby invite: {}", model::NameOf(what))')
CALL = re.compile(r"\b(REXLOG_[A-Z]+|SDL_Log\w*|printf|fprintf|OutputDebugString\w*)\s*\(")


def call_at(text, start):
    """The call's text to its closing bracket; brackets in strings don't count."""
    depth, i, quote = 0, text.index("(", start), ""
    while i < len(text):
        c = text[i]
        if quote:
            if c == "\\":
                i += 1
            elif c == quote:
                quote = ""
        elif c in "\"'":
            quote = c
        elif c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if not depth:
                break
        i += 1
    return " ".join(text[start:i + 1].split())


def raw_calls(text):
    """[(line number, call)] of the calls that write something not looked at."""
    text = re.sub(r'("(?:\\.|[^"\\\n])*")|//[^\n]*', lambda m: m[1] or "", text)   # (comments, not the // in a string)
    out = []
    for m in CALL.finditer(text):
        line = text[text.rfind("\n", 0, m.start()) + 1:m.start()]
        call = call_at(text, m.start())
        if re.match(r"\s*#\s*(define|undef)\s+$", line) or "privacy::Private(" in call or call in SAME or m[1].startswith("REXLOG_") and "{" not in call:
            continue
        out.append((text.count("\n", 0, m.start()) + 1, call))
    return out


def files():
    for here, dirs, names in os.walk(os.path.join(SRC, "online")):
        dirs[:] = [d for d in dirs if d != "tests"]
        yield from (os.path.join(here, n) for n in names if n.endswith((".cpp", ".h", ".inc")))
    yield from (p for p in (os.path.join(SRC, *a.split("/")) for a in ALSO) if os.path.isfile(p))


def selftest():
    cases = (('REXLOG_INFO("[online] up");', 0), ('REXLOG_WARN("[online] {}", text);', 1), ('ONLINE_LOG("{}", text);', 0),
             ('REXLOG_INFO("[x] {}", privacy::Private(line));', 0), ('#define REXLOG_WARN(...) Sink(std::format(__VA_ARGS__))', 0),
             ('#define ONLINE_LOG(...) REXLOG_INFO("{}", ::online::privacy::Private(std::format(__VA_ARGS__)))', 0),
             ('#define NEW_LOG(...) REXLOG_INFO("{}", std::format(__VA_ARGS__))', 1), ('  // REXLOG_INFO("{}", x);', 0),
             ('REXLOG_INFO("a) {}",\n  x);', 1), ('SDL_Log("%s", s);', 1), ('std::printf("%s", s);', 1), ('std::snprintf(b, 4, "%d", 1);', 0))
    bad = [c for c, n in cases if len(raw_calls(c)) != n]
    for c in bad:
        print("FAIL selftest: " + c)
    return bad


def main():
    bad, seen = [], 0
    for path in files():
        rel = os.path.relpath(path, SRC).replace("\\", "/")
        with open(path, encoding="utf-8") as f:
            calls = raw_calls(f.read())
        seen += len(calls)
        if len(calls) > PLAIN.get(rel, (0, ""))[0]:
            bad += ["src/%s, line %d: %s" % (rel, no, c[:150]) for no, c in calls]
    for b in bad:
        print("FAIL " + b)
    if bad:
        print("  a log line with a value goes through ONLINE_LOG, ONLINE_WARN or ONLINE_ERROR (privacy.h); one with nothing from outside: PLAIN in check_logs.py")
    bad += selftest()
    print("online log lines: %d looked at, %d failed" % (seen, len(bad)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(1 if selftest() else 0) if "--selftest" in sys.argv else sys.exit(main())
