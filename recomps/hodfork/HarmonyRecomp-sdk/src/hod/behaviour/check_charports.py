"""Guard for T-recomp-fork-charhost-vtable-ports: the vendored charhost.h writes no module-image word on OpenHoD.

The proxy's charhost points ctrl vtable words at its thunks (hubcore::wr_image) and gives the script slots' and
borrowed moves' objects vtable copies. On OpenHoD (HOD_FORK_HOST) those are source answers (bh_charports.h); this
check reads charhost.h as the fork build sees it (HOD_FORK_HOST defined; other conditions kept) and fails on any line
that would still write such a word:
  - hubcore::wr_image( ... )      (an image word)
  - a vtable copy: g_borrow_vt0 =, hubcore::wr(b, obj, vtc), hubcore::wr(b, obj, sc.vt_copy), hubcore::wr(b, v, ...)

The vendored features.h is read the same way for image word writes (wr_image): its can_kick modifier pointed the
modules' entry-150 word at a thunk on the proxy; on OpenHoD the modules' TryJumpKick ports ask the engine instead
(T-recomp-fork-cankick-port, src/hod/chars/cankick/).

Run by src/hod/tests/run_tests.cmd. Exit 0: clean.
"""
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CHARHOST = HERE / "proxy" / "hodproxy" / "charhost.h"
FEATURES = HERE / "proxy" / "hodproxy" / "features.h"

FORBIDDEN = [
    (re.compile(r"\bwr_image\s*\("), "an image word write (wr_image)"),
    (re.compile(r"\bg_borrow_vt0\s*="), "the borrowed moves' vtable copy"),
    (re.compile(r"hubcore::wr\(\s*b\s*,\s*obj\s*,\s*(vtc|sc\.vt_copy)\s*\)"), "an object given a vtable copy"),
    (re.compile(r"hubcore::wr\(\s*b\s*,\s*(v|vtc)\s*(\+[^,]*)?,"), "a vtable copy's word"),
]


def fork_lines(text):
    """(line number, line) of the lines the fork build compiles: HOD_FORK_HOST defined, other conditions active."""
    stack = []  # each: True/False (this arm compiled), for HOD_FORK_HOST conditions; None for other conditions
    for n, line in enumerate(text.splitlines(), 1):
        s = line.strip()
        if s.startswith("#ifdef HOD_FORK_HOST") or s.startswith("#if defined(HOD_FORK_HOST)"):
            stack.append(True)
            continue
        if s.startswith("#ifndef HOD_FORK_HOST") or s.startswith("#if !defined(HOD_FORK_HOST)"):
            stack.append(False)
            continue
        if s.startswith("#if"):
            stack.append(None)
            continue
        if s.startswith("#else") or s.startswith("#elif"):
            if stack and stack[-1] is not None:
                stack[-1] = not stack[-1]
            continue
        if s.startswith("#endif"):
            if stack:
                stack.pop()
            continue
        if all(v is not False for v in stack):
            yield n, line


def main():
    bad = []
    for path, rules in ((CHARHOST, FORBIDDEN), (FEATURES, FORBIDDEN[:1])):
        for n, line in fork_lines(path.read_text(encoding="utf-8")):
            code = line.split("//", 1)[0]
            for rx, what in rules:
                if rx.search(code):
                    bad.append(f"{path.name}:{n}: {what}: {line.strip()}")
    if bad:
        print("check_charports: the OpenHoD build of charhost.h / features.h still writes module words:")
        for b in bad:
            print("  " + b)
        return 1
    print("check_charports: charhost.h and features.h (HOD_FORK_HOST) write no module-image word or vtable copy")
    return 0


if __name__ == "__main__":
    sys.exit(main())
