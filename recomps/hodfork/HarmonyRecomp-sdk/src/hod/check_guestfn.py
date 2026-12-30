#!/usr/bin/env python3
"""src/hod replaces guest functions through guestfn::Set only (guestfn.h, B-fork-module-answers-exe-calls).

GuestAddressSpace::SetFunction writes a module's guest dispatch table alone: a call from the exe into a module goes
through the dispatcher's host map and never sees it. Any SetFunction call in src/hod outside guestfn.cpp and the tests
fails this check."""
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
CALL = re.compile(r"(?:\.|->)\s*SetFunction\s*\(")


def main():
    bad = []
    for path in sorted(HERE.rglob("*")):
        rel = path.relative_to(HERE).as_posix()
        if path.suffix not in (".cpp", ".h", ".inc") or rel == "guestfn.cpp" or rel.startswith("tests/"):
            continue
        for n, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if CALL.search(line.split("//", 1)[0]):
                bad.append(f"{rel}:{n}: {line.strip()}")
    if bad:
        print("check_guestfn: SetFunction called directly (a call from the exe would miss it): use guestfn::Set:")
        for b in bad:
            print("  " + b)
        return 1
    print("check_guestfn: src/hod replaces guest functions through guestfn::Set only")
    return 0


if __name__ == "__main__":
    sys.exit(main())
