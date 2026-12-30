"""The game's stage list is in package order and its music lookup stops at the first higher chapter, so the Mod Loader
picks package numbers that keep the order and warns where it can't (B-loader-chapter-package-order). OpenHoD reads the
list to its end: no choice and no warning there. Offline: the game,
the pack and the install are stood in for; nothing is written.
  .venv/Scripts/python.exe -I tools/modloader/test_chapter_order.py"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
from modloader import modloader as ml  # noqa: E402

fails = []


def check(c, w):
    print(("ok  " if c else "FAIL"), w)
    c or fails.append(w)


def pk(package, *chapters, title=None, kind="editor"):
    return {"package": package, "name": "p%d" % package, "folder": "", "kind": kind, "mod": None,
            "title": title or "P%d" % package, "stages": [{"stage": "s", "chapter": c} for c in chapters]}


def lost(packs):
    return [(lo[2], lo[0], hi[2], hi[0]) for lo, hi in ml.order_breaks(ml.listed_stages(packs))]


OFFICIAL = [pk(n, c, kind="official") for n, c in ((1, 7), (2, 8), (3, 9), (4, 10), (7, 11))]
check(lost(OFFICIAL + [pk(21, 12), pk(22, 13)]) == [], "chapters rising with the packages: nothing lost")
check(lost(OFFICIAL + [pk(21, 13), pk(22, 12)]) == [(12, 22, 13, 21)], "a lower chapter in a later package: only it")
check(lost(OFFICIAL + [pk(31, 32), pk(40, 14)]) == [(14, 40, 32, 31)], "behind Play's copy (chapter 32)")
check(lost(OFFICIAL + [pk(5, 12)]) == [(11, 7, 12, 5)], "package 5 costs the official chapter in package 7 its music")
check(lost([pk(21, 15, 14)]) == [(14, 21, 15, 21)], "rows of one package count in their order")
w = ml.order_warnings(OFFICIAL + [pk(21, 13, title="Tall"), pk(22, 12, title="Short")])
check(len(w) == 1 and "chapter 12 (Short, package 22)" in w[0] and "chapter 13 (Tall, package 21)" in w[0], "in words: %s" % w)
check(len(ml.order_warnings([pk(21, 20)] + [pk(22 + i, 12 + i) for i in range(5)])) == 4, "many: three, then a count")


# install(): the number it picks, with the game and the pack stood in for.
def run(installed, chapter, package=None, free=(21, 22, 23, 5, 6, 8), man=None, openhod=False):
    packs = OFFICIAL + installed
    used = {p["package"] for p in packs}
    got = {}

    def put(path, market, headers, n, ch, **kw):
        got["package"] = n
        packs.append(pk(n, ch, title="New"))
        return {}
    slots = [{"chapter": c, "entries": []} for c in range(1, ml.MAX_STAGES + 1)]
    stubs = dict(top_chapter=lambda: 32, max_stages=lambda: 32, config=lambda: {"exe": "x/harmonyrecomp.exe"}, _need_game_closed=lambda: None, find_mod=lambda i: {"path": "x"},
                 state=lambda: {"slots": slots, "mods": [], "stage_count": 11, "enemy_modules": None,
                                "free_packages": [n for n in free if n not in used]},
                 packages=lambda cfg: list(packs), _need_roms=lambda *a: None, _need_game_files=lambda *a: None, _pack_uuid=lambda *a: None,
                 same_level_installed=lambda *a: None, module_refusal=lambda *a, **k: None,
                 marketplace=lambda cfg: "", headers_dir=lambda cfg: "", game_data_dir=lambda cfg: "",
                 _sound_index=lambda *a: ({}, {}, "base"), _sound_check=lambda *a: None, _missing_music=lambda *a: [],
                 _relist=lambda *a: None)
    other = [(ml.gamepaths, "check_listable", lambda e: None), (ml.chapterpack, "read_manifest", lambda p: man or {}),
             (ml.chapterpack, "install", put), (ml.modlist, "pack_hash", lambda p: "h"),
             (ml.forkstamp, "is_fork", lambda exe: openhod),
             (ml.customenemies, "missing_dlc", lambda *a: []), (ml.savemusic, "refresh_note", lambda *a: None)]
    other += [(ml, k, v) for k, v in stubs.items()]
    saved = [(o, k, getattr(o, k)) for o, k, _ in other]
    try:
        for o, k, v in other:
            setattr(o, k, v)
        r = ml.install("m", chapter, package=package)
    finally:
        for o, k, v in saved:
            setattr(o, k, v)
    return got["package"], r["warnings"]


n, w = run([pk(21, 13)], 12)
check(n == 8 and not w, "chapter 12 with chapter 13 in package 21: package 8, not 22 (nor 5, before the official 11): %s %s" % (n, w))
n, w = run([pk(21, 12)], 13)
check(n == 22 and not w, "the usual case is unchanged: the first free number (%s)" % n)
n, w = run([pk(21, 13)], 12, package=22)
check(n == 22 and len(w) == 1, "a number asked for stays, with the warning (%s)" % n)
n, w = run([pk(21, 13)], 12, free=(22, 23))
check(n == 22 and len(w) == 1, "no number keeps the order: the first free one, with the warning (%s)" % n)
n, w = run([pk(30, 12)], 13, free=(21, 32))
check(n == 21 and len(w) == 1, "order never sends a chapter past online play's packages (31): %s" % n)
ce = {"custom_enemies": 1, "custom_enemy_packages": [20, 19, 22]}
n, w = run([pk(21, 12)], 13, free=(22, 20, 19), man=ce)
check(n == 20 and len(w) == 1, "nor custom enemies past the kill counts' packages (20): %s" % n)
n, w = run([pk(21, 13)], 12, openhod=True)
check(n == 22 and not w, "OpenHoD finds the music in any order: the first free number, no warning: %s %s" % (n, w))
n, w = run([pk(31, 32), pk(21, 13)], 12, package=22, openhod=True)
check(n == 22 and not w, "nor for a number asked for: %s %s" % (n, w))
print("%d failed" % len(fails))
sys.exit(1 if fails else 0)
