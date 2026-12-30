"""The build error for a module that still holds this PC's paths says where (hodlib/enemymodule.py private_found,
leak_message; the player-module and enemy-module builds raise it).

  .venv/Scripts/python.exe -I tools/hodlib/test_leak_message.py
Fake module bytes with a path in the user folder (as ASCII and as UTF-16LE) and the user name as a folder elsewhere:
the message shows each whole path with the user folder as %USERPROFILE% and the user name as <user name>, never the
name itself; the tools' own paths and a clean file give nothing.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from hodlib import enemymodule as em  # noqa: E402

FAILS = []


def check(ok, what):
    print("%s  %s" % ("ok  " if ok else "FAIL", what))
    if not ok:
        FAILS.append(what)


def main():
    home = os.path.normpath(os.path.expanduser("~")).rstrip("\\/")
    names = [n for n in em.user_names() if em._distinctive(n)]
    leak = home + "\\AppData\\Local\\kit\\include\\rex\\assert.h"
    blob = b"MZ\x00\x00junk\x00" + leak.encode("utf-8") + b"\x00more\x00"
    left = em.private_hits(blob)
    found = em.private_found(blob)
    check(left and found == ["%USERPROFILE%\\AppData\\Local\\kit\\include\\rex\\assert.h"],
          "a path in the user folder: shown whole, the folder as %%USERPROFILE%% (%s)" % found)
    msg = em.leak_message(blob, left)
    check("found in: %USERPROFILE%\\AppData\\Local\\kit\\include\\rex\\assert.h" in msg and
          not any(n.lower() in msg.lower() for n in names) and home.lower() not in msg.lower(),
          "the message names the path and not the user name (%s)" % msg)
    wide = b"\x00\x00" + (home + "/x/y.cpp").encode("utf-16-le") + b"\x00\x00"
    check(em.private_found(wide) == ["%USERPROFILE%/x/y.cpp"], "a UTF-16 path with / (%s)" % em.private_found(wide))
    if names:
        other = b"\x00D:\\Builds\\" + names[0].encode("utf-8") + b"\\src\\a.h\x00"
        f2 = em.private_found(other)
        check(f2 == ["D:\\Builds\\<user name>\\src\\a.h"], "the user name as a folder elsewhere: <user name> (%s)" % f2)
    else:
        print("skip  the user name case (this PC's user name is too short to look for)")
    own = b"\x00work\\enemy_modules\\harmonyrecomp\\DLL_PWorm\\hodmod_init.h\x00.\\tools\\x.h\x00"
    check(em.private_found(own) == [] and em.private_found(b"") == [] and em.private_found(b"clean\x00") == [],
          "the tools' own paths and a clean file: nothing")
    many = b"\x00".join((home + "\\p%d\\f.h" % k).encode() for k in range(10))
    check(len(em.private_found(many)) == 3, "at most 3 paths")
    long_one = b"\x00" + (home + "\\" + "d" * 400 + "\\f.h").encode() + b"\x00"
    check(all(len(f) <= em.FOUND_MAX + 20 for f in em.private_found(long_one)), "a very long path is cut")
    print("\n%s" % ("all passed" if not FAILS else "%d FAILED" % len(FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
