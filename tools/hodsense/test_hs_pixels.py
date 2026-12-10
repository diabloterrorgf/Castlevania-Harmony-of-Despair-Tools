"""Offline test of hs_pixels.py: python -I tools/hodsense/test_hs_pixels.py"""
import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hs_pixels as hp  # noqa: E402
from PIL import Image  # noqa: E402

F = []


def check(c, w):
    print(("ok   " if c else "FAIL ") + w)
    if not c:
        F.append(w)


im = Image.new("RGB", (80, 40), (0, 0, 0))
im.paste((0, 0, 255), (0, 0, 40, 40))        # 1600 blue
im.paste((250, 10, 5), (40, 0, 80, 10))      # 400 reddish
c = hp.count_colors(im, {"blue": (0, 0, 255), "red": (255, 0, 0), "green": (0, 255, 0)}, 30)
check(c == {"blue": 1600, "red": 400, "green": 0}, "counts with tolerance %s" % c)
c2 = hp.count_colors(im, {"blue": (0, 0, 255)}, 30, box=(0, 0, 20, 20))
check(c2["blue"] == 400, "box")
check(hp.resolve_box((0, -10, 30, 99999), 80, 40) == (0, 30, 30, 40), "negative Y from the bottom, clamped")
check(hp.resolve_box((-20, 0, -1, 5), 80, 40) == (60, 0, 79, 5), "negative X from the right")
c4 = hp.count_colors(im, {"red": (255, 0, 0), "blue": (0, 0, 255)}, 30, box=(-40, -40, 99999, -30))
check(c4 == {"red": 400, "blue": 0}, "negative box: the top-right 40x10 strip %s" % c4)
c3 = hp.count_colors(im, {"blue": (0, 0, 255)}, 30, shrink=4)
check(c3["blue"] == 100, "shrink %s" % c3)
ok, why = hp.judge([{"blue": 300, "red": 0}, {"blue": 250, "red": 3}], {"blue": 200}, {"red": 5})
check(ok and "blue 250..300" in why, "judge pass: " + why)
ok, why = hp.judge([{"blue": 300, "red": 0}, {"blue": 250, "red": 9}], {"blue": 200}, {"red": 5})
check(not ok and "BAD" in why, "judge fail on max")
ok, _ = hp.judge([{"blue": 100}], {"blue": 200}, {})
check(not ok, "judge fail on min")
ok, _ = hp.judge([{"blue": 100}], {"green": 1}, {})
check(not ok, "unknown name fails")
args = types.SimpleNamespace(pid=7, color=["blue=0000FF"], frames=3, gap=0, tol=30, box=None, shrink=1, min=["blue=1000"], max=[])
check(hp.run(args, lambda h: im, lambda p: 1, lambda s: None) == 0, "run pass")
args.min = ["blue=2000"]
check(hp.run(args, lambda h: im, lambda p: 1, lambda s: None) == 1, "run fail")
check(hp.run(args, lambda h: im, lambda p: 0, lambda s: None) == 1, "no window fails")
try:
    hp.parse_color("blue=12")
    check(False, "bad colour raises")
except SystemExit:
    check(True, "bad colour raises")
sys.exit(1 if F else 0)
