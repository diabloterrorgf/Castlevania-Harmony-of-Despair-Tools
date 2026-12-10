"""Offline tests of `hodtools items` (hodlib/itemsdump.py). python -I tools/hodlib/test_itemsdump.py"""
import io
import os
import sys
from contextlib import redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import itemsdump as d  # noqa: E402

E = [{"type": 3, "index": 65, "id": 3 << 16 | 65, "kind": "weapon", "name": "Mace", "package": 0},
     {"type": 6, "index": 2, "id": 6 << 16 | 2, "kind": "soul", "name": "Skeleton", "package": 0},
     {"type": 3, "index": 200, "id": 3 << 16 | 200, "kind": "weapon", "name": "Big mace", "package": 3}]
F = []


def check(c, w):
    print(("ok   " if c else "FAIL ") + w)
    if not c:
        F.append(w)


check(len(d.select(E, "weapon")) == 2, "type by kind")
check(len(d.select(E, 6)) == 1, "type by number")
check([e["name"] for e in d.select(E, find="mace")] == ["Mace", "Big mace"], "find any case")
check(len(d.select(E, package=3)) == 1, "package")
t = d.table(E)
check(len(t) == 4 and "0x00030041" in t[1] and "Mace" in t[1], "table line")
b = io.StringIO()
with redirect_stdout(b):
    r = d.main(["--type", "soul", "--json"], E)
check(r == 0 and '"Skeleton"' in b.getvalue(), "main json")
with redirect_stdout(io.StringIO()):
    check(d.main(["--find", "zzz"], E) == 1, "nothing found returns 1")
sys.exit(1 if F else 0)
