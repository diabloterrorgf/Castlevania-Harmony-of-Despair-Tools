"""Tool caps (hodlib/toolcaps.py): the Wrex numbers.
  py -3 -I tools/hodlib/test_toolcaps.py"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from hodlib import toolcaps  # noqa: E402

out = []


def ok(what, cond, detail=""):
    out.append((what, bool(cond), detail))


toolcaps.tool_exe = lambda: None   # (this PC's own game does not matter here)
ok("no exe: Wrex numbers", toolcaps.limits(None) == toolcaps.WREX == {"music_zones": 64, "chest_pools": 100, "chest_pool_items": 100,
                                                                       "patrol_paths": 64, "patrol_links": 512, "own_wall_pictures": 32})
ok("a missing exe: Wrex", toolcaps.limits("C:/does/not/exist.exe") == toolcaps.WREX)
ok("limit() reads one", toolcaps.limit("music_zones") == toolcaps.WREX["music_zones"])
got = toolcaps.limits(); got["music_zones"] = 1
ok("limits() hands out a copy", toolcaps.WREX["music_zones"] != 1)
bad = [o for o in out if not o[1]]
for what, good, detail in out:
    print("%s  %s%s" % ("ok  " if good else "FAIL", what, ("  (%s)" % (detail,)) if detail and not good else ""))
print("%d/%d" % (len(out) - len(bad), len(out)))
sys.exit(1 if bad else 0)
