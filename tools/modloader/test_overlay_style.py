"""Offline checks for Settings > Overlay text (overlaystyle.py): the HOD_OVERLAY_STYLE builder and the config validation.
Nothing is started.
  py -3 -I tools/modloader/test_overlay_style.py"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from modloader import overlaystyle as O  # noqa: E402

FAILS = []


def check(c, what):
    print(("ok   " if c else "FAIL ") + what)
    if not c:
        FAILS.append(what)


def raises(style):
    try:
        O.validate(style)
    except ValueError:
        return True
    return False


E_ = O.overlay_style_env
check(E_({}) is None and E_(None) is None, "no config -> no variable")
check(E_({"overlay_style": O.default_style()}) is None, "all default -> no variable")
check(E_({"overlay_style": {"panel": {"font": "Consolas", "pct": 125}}}) is None, "missing parts are default")
check(E_({"overlay_style": {"ai": {"font": "Consolas", "pct": 100}}}) == "ai=Consolas@100", "one font change")
check(E_({"overlay_style": {"collision": {"font": "outlined", "pct": 150}}}) == "collision=outlined@150", "one size change")
three = {"panel": {"font": "Segoe UI", "pct": 200}, "collision": {"font": "5x7", "pct": 50},
         "ai": {"font": "Lucida Console", "pct": 400}}
check(E_({"overlay_style": three}) == "panel=Segoe UI@200;collision=5x7@50;ai=Lucida Console@400", "all three changed")
check(E_({"overlay_style": {"panel": {"font": "Wingdings", "pct": 125}}}) is None, "unknown font in the file resets to default")
check(E_({"overlay_style": {"panel": {"font": "Arial", "pct": 9999}}}) == "panel=Arial@400", "oversize clamped")
check(E_({"overlay_style": {"panel": {"font": "Arial", "pct": 1}}}) == "panel=Arial@50", "undersize clamped")
check(E_({"overlay_style": {"panel": {"font": "Arial", "pct": "big"}}}) == "panel=Arial@125", "non-number size resets")
check(E_({"overlay_style": "junk"}) is None and E_({"overlay_style": {"panel": 3}}) is None, "junk shapes ignored")
check(E_({"overlay_style": {"panel": {"font": "Arial", "pct": float("inf")}}}) == "panel=Arial@125", "inf resets")

ok = {"panel": {"font": "Arial", "pct": 125}, "collision": {"font": "outlined", "pct": 100}, "ai": {"font": "5x7bold", "pct": 100}}
check(O.validate(ok) == ok, "validate keeps a good style")
check(O.validate({"panel": {"font": "Arial"}})["panel"] == {"font": "Arial", "pct": 125}, "validate: missing pct is default")
check(raises({"panel": {"font": "Wingdings", "pct": 100}}), "validate rejects an unknown font")
check(raises({"panel": {"font": "Arial", "pct": 49}}) and raises({"panel": {"font": "Arial", "pct": 401}}), "validate rejects out of range")
check(raises({"panel": {"font": "Arial", "pct": 12.5}}) and raises({"panel": {"font": "Arial", "pct": True}}), "validate rejects fractions and booleans")
check(raises({"panel": "Arial"}) and raises("x"), "validate rejects wrong shapes")
check(O.validate({}) == O.default_style(), "validate: empty -> defaults")
check(set(O.FONT_NAMES) >= {"5x7", "5x7bold", "outlined", "Consolas", "Verdana"} and len(O.FONTS) == 11, "eleven fonts")

print("%d failed" % len(FAILS) if FAILS else "all ok")
sys.exit(1 if FAILS else 0)
