"""The start's loud note when this Python has no pefile (code mods are off: the Mod Loader can't read the game's exe),
and how the start's alert stays through the checks after it. Steam tunnel game test, 2026-12-05: a kit's Python
without pefile turned pad-message-box off and the start said nothing. Nothing here starts a game.

  .venv/Scripts/python.exe -I tools/modloader/test_pefile_note.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from modloader import modloader as ml  # noqa: E402

FAILS = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


class FakeMods:
    def list(self, cfg):
        return [{"title": "Pad Message Box", "enabled": True, "status": "incompatible",
                 "reason": "can't read the game's exe (No module named 'pefile')"},
                {"title": "Off Mod", "enabled": False, "status": "incompatible",
                 "reason": "can't read the game's exe (No module named 'pefile')"},
                {"title": "Needs DLC", "enabled": True, "status": "incompatible", "reason": "needs the X DLC"},
                {"title": "Data Mod", "enabled": True, "status": "ok", "reason": ""}]


def main():
    real_mods, had = ml.HODMODS, sys.modules.get("pefile")
    try:
        try:
            import pefile  # noqa: F401
            check(ml.no_pefile_note({}) == "", "pefile there: no note")
        except ImportError:
            print("  (this Python has no pefile: the no-note check is skipped)")
        ml.HODMODS = FakeMods()
        sys.modules["pefile"] = None   # (an import of it raises ImportError)
        note = ml.no_pefile_note({})
        check(note.startswith("CODE MODS ARE OFF FOR THIS START (Pad Message Box):") and "pip install pefile" in note,
              "no pefile: the note names the enabled code mods it turned off")
        check("Off Mod" not in note and "Needs DLC" not in note and "Data Mod" not in note,
              "... and no other mod")
    finally:
        ml.HODMODS = real_mods
        if had is None:
            sys.modules.pop("pefile", None)
        else:
            sys.modules["pefile"] = had
    # the alert: set by the start, kept by the checks after it (they never pass time), gone at the next start or idle
    ml._launch_set(state="starting", alert="CODE MODS ARE OFF", msg="starting the game", time=1.0)
    ml._launch_set(state="checking", msg="the game is running")
    ml._launch_set(state="ok", msg="all chapters found")
    check(ml.LAUNCH["alert"] == "CODE MODS ARE OFF", "the start's alert stays through its checks")
    ml._launch_set(state="error", msg="the game was not started: x", time=2.0)
    check(ml.LAUNCH["alert"] == "", "a new start (or a refused one) clears it")
    ml._launch_set(state="starting", alert="A", msg="m", time=3.0)
    ml._launch_set(state="idle", msg="")
    check(ml.LAUNCH["alert"] == "", "idle clears it")
    print("\n%s" % ("all passed" if not FAILS else "%d FAILED" % len(FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
