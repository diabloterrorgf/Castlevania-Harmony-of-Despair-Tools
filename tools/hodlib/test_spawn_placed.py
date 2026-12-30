"""A level's own custom enemy that only a `--@spawn <UUID>` line of its level script names reaches the package, as a placed
one does (B-tools-spawn-line-unplaced-enemy). Nothing is built or installed.

  .venv/Scripts/python.exe -I tools/hodlib/test_spawn_placed.py"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from hodlib import customenemies as ce, identity  # noqa: E402

FAILS = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


LEVEL, OWN = "0c9a7e52-2f0b-4d0e-9d1c-5a3b8e7f6a10", "7d1f3c88-61a5-4b6e-8f02-c4e9b7a0d533"
A = identity._v5(LEVEL, ["enemy", "aa"], "custom enemy")


def level(script, **more):
    return dict({"uuid": LEVEL, "level_script": script, "normal": {"enemies": [], "spawners": []}, "hard": {"enemies": []},
                 "custom_enemies": [{"id": "aa", "base": "DLL_FCzombi", "name": "One"},
                                    {"id": "bb", "base": "DLL_FCzombi", "name": "Two", "uuid": OWN},
                                    {"id": "cc", "base": "DLL_FCzombi", "name": "Three"}]}, **more)


check(ce.placed_ids(level("--@spawn %s\nhod.spawn_enemy('x', 1, 1)\n" % A)) == {"aa"}, "named by the UUID its level gives it")
check(ce.placed_ids(level("  --@spawn  %s \r\n" % OWN.upper())) == {"bb"}, "named by the UUID it carries, in capitals")
check(ce.placed_ids(level("--@spawn %s\n--@spawn %s\n" % (A, OWN))) == {"aa", "bb"}, "two lines, two enemies")
check(ce.placed_ids(level("--@spawn %s\n" % A, hard={"enemies": [{"name": "@cc"}]})) == {"aa", "cc"}, "beside a placed one")
check(ce.placed_ids(level("-- %s\n--@spawn zombi\n--@spawn %s\n" % (A, LEVEL))) == set(), "a comment, a game enemy, another UUID: none")
check(ce.placed_ids(level("--@spawn %s\x00" % A)) == set() and ce.placed_ids(level(None)) == set() and
      ce.placed_ids(dict(level("--@spawn %s\n" % A), custom_enemies=None)) == set() and
      ce.placed_ids(dict(level("--@spawn %s\n" % OWN), uuid="?", custom_enemies=[7, {"id": 3}, {"id": "bb", "uuid": OWN}])) == {"bb"},
      "a script that can't be read, none, a damaged level: no error")
_p, recipe = ce.placeholders(level("--@spawn %s\n" % OWN))
check(recipe and [e["id"] for e in recipe["enemies"]] == ["bb"], "the build's recipe has it, and only it")
check(ce.placeholders(level("--@spawn zombi\n"))[1] is None, "none named, none placed: no recipe")

print("\n%s" % ("all passed" if not FAILS else "%d FAILED" % len(FAILS)))
sys.exit(1 if FAILS else 0)
