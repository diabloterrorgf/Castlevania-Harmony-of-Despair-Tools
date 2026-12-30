"""What the phone's Mod Loader says of a mod that needs another game (phone._never): the manifest as its author wrote it, where
"label" and "required" may be left out (hodlib/resources.py gives them values). One such mod must not take the page down.

  .venv/Scripts/python.exe -I tools/modloader/test_phone_never.py"""
import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from modloader import phone  # noqa: E402

FAILS = []


def check(ok, what):
    print("%s  %s" % ("ok  " if ok else "FAIL", what))
    if not ok:
        FAILS.append(what)


def never(*sources):
    return phone._never({"patch": types.SimpleNamespace(m={"resources": {"sources": list(sources)}}), "builtin": False})


def main():
    # (a kind this app can't take: a PC game's folder)
    pc, why = {"id": "luna", "kind": "pc-game"}, phone.phone_games.FOLDER
    check(never(dict(pc, label="a game", required=True)) == why % "a game", "a label")
    check(never(dict(pc, required=True)) == why % "luna", "no label: its id")
    check(never(dict(pc, label="a game")) == why % "a game", "required left out: it is")
    check(never(dict(pc, label="a game", required=False)) is None, "one that isn't required")
    check(never({"id": "a", "kind": "pc-game", "required": False}, dict(pc, id="b")) == why % "b", "the second one")
    check(never({"id": "sotn", "label": "a disc", "kind": "ps1-disc"}) is None, "a disc: the app takes it")
    check(never("no source", {"kind": "gba-rom"}) is None, "nonsense is no reason to stop")
    print("\n%s" % ("%d FAILED" % len(FAILS) if FAILS else "all passed"))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
