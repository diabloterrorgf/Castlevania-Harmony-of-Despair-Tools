"""hodlib/sharedloot.py: the loot lists of openhod_items.json and `hodtools list-chests` (work package T7).

Synthetic (always): made-up set files with chests of styles 4 and 6 and others: "boss", place numbers that skip mimics, both
difficulties, several mods in one chest, bad entries named by mod, drops, and the writer (sharedicons) accepting the output.
Golden (the player's own game files, skipped when absent): every official stage listed with one boss chest on each file,
and the ten chests of the Nathan mod (CVHDmods nathan_dss_balance.json "boss_chests", also make_hodmods.NATHAN_CHESTS)
found by "boss" with the loot ranks the config names.

  .venv/Scripts/python.exe -I tools/hodlib/test_sharedloot.py
"""
import copy
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from hodlib import gamenames, hodmod2, sharedicons, sharedloot, stage, testmods2  # noqa: E402

FAILS = []
NATHAN_CONFIG = os.path.join(ROOT, "work", "cvhdmods_dl", "x", "CVHDmods-main", "mods", "nathan", "config",
                             "nathan_dss_balance.json")


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def box(x, y, style, w2=0, w3=0):
    return stage.Gimmick(x, y, "treasureBox", struct.pack(">4I", style, 0, w2, w3) + struct.pack(">II", 0x60001, 50))


def setfile(*boxes):
    sf = stage.SetFile()
    sf.players = [(0, 0)]
    sf.gimmicks = list(boxes) + [stage.Gimmick(5, 5, "ironMaiden", b"")]
    return sf.serialize()


def fake(files):
    return lambda key, hard: files.get((key, hard))


def mod(n, chests=(), drops=()):
    m, _f = testmods2.nathan(n)
    m["loot"] = {"chests": list(chests), "drops": list(drops)}
    return hodmod2.parse(m)


def chest(stage_name, where, item, chance, **kw):
    return dict({"stage": "game:stage/" + stage_name, "chest": where, "item": item, "chance": chance}, **kw)


def test_synthetic():
    # 00-03 normal: places 1, mimic, 2, boss (the 3rd counted), 4; hard: only a boss
    files = {("stage00_03", False): setfile(box(10, 20, 1), box(30, 40, 6), box(50, 60, 2), box(70, 80, 4), box(90, 100, 3)),
             ("stage00_03", True): setfile(box(70, 81, 4))}
    rd = fake(files)
    rows = sharedloot.list_chests(rd, "00-03")
    check([(r[1], r[2], r[3]) for r in rows] == [(False, 1, 1), (False, "mimic", 6), (False, 2, 2), (False, "boss", 4),
                                                (False, 4, 3), (True, "boss", 4)], "list: places skip mimics, boss named")
    check(sharedloot.list_chests(rd, "00-03", (True,)) == [("00-03", True, "boss", 4, 70, 81)], "list: one difficulty")

    m1 = mod(1, [chest("00-03", "boss", "card-01", 3.0), chest("00-03", 2, "card-02", 2.5, difficulty="normal"),
                 {"stage": "game:stage/00-03", "chest": 4, "item": "game:weapon/axe", "remove": True,
                  "difficulty": "normal"}])
    m2 = mod(2, [chest("00-03", "boss", "card-01", 1.0, difficulty="normal")])
    out = sharedloot.entries([m1, m2], rd)
    check(not out.problems, "no problems: %r" % out.problems)
    by = {(c["hard"], c["x"], c["y"]): c for c in out.chests}
    boss_n, boss_h, c2, c3 = by[(False, 70, 80)], by[(True, 70, 81)], by[(False, 50, 60)], by[(False, 90, 100)]
    check(len(out.chests) == 4, "four chests: both difficulties of the boss, place 2, place 4")
    check({a["chance"] for a in boss_h["add"]} == {300} and len(boss_h["add"]) == 1, "hard boss: mod 1's 3% = 300")
    check(len(boss_n["add"]) == 2 and sorted(a["chance"] for a in boss_n["add"]) == [100, 300],
          "two mods in one chest: one entry, two items")
    check(c2["add"][0]["chance"] == 250 and c2["style"] == 2, "place 2 (after the mimic) is the style-2 chest, 2.5% = 250")
    check(c3["remove"] == [gamenames.find("weapon", "axe").uuid] and "add" not in c3 and c3["style"] == 3,
          "remove goes in the chest's remove list")
    doc = sharedicons.items_json([], chests=out.chests, drops=out.drops)
    check(sharedicons.read_items_json(sharedicons.dumps(doc)) == doc, "sharedicons writes and reads it back")
    # the same item from two mods: the later mod's chance wins
    out2 = sharedloot.entries([mod(1, [chest("00-03", "boss", "game:weapon/axe", 1.0)]),
                               mod(2, [chest("00-03", "boss", "game:weapon/axe", 5.0)])], rd)
    check([a["chance"] for a in out2.chests[1]["add"]] == [500], "one item twice: the later mod's chance wins")

    # bad entries: named, skipped, the good ones kept
    bad = [chest("00-03", 9, "card-01", 1.0), chest("00-04", "boss", "card-01", 1.0), chest("00-03", "boss", "card-02", 1.0)]
    out = sharedloot.entries([mod(3, bad)], rd)
    check(len(out.problems) == 4 and out.problems[0].startswith(mod(3).id + ": loot.chests[0]")
          and "no chest 9" in out.problems[0] and "has 4 chests" in out.problems[0], "place too high: mod, entry, count")
    check("stage00_04_set.dat" in out.problems[2] and out.problems[2].startswith(mod(3).id + ": loot.chests[1]"),
          "missing file named")
    check(len(out.chests) == 2, "the good entry is kept (both difficulties)")
    two = sharedloot.entries([mod(4, [chest("00-03", "boss", "card-01", 1.0)])],
                             fake({("stage00_03", False): setfile(box(1, 1, 4), box(2, 2, 4)), ("stage00_03", True): setfile()}))
    check(len(two.problems) == 2 and "2 boss chests" in two.problems[0] and "0 boss chests" in two.problems[1], "boss not unique")
    junk = sharedloot.entries([mod(5, [chest("00-03", 1, "card-01", 1.0)])], fake({("stage00_03", False): b"junk",
                                                                                  ("stage00_03", True): None}))
    check(len(junk.problems) == 2 and "not a stage set file" in junk.problems[0], "a damaged file is a message, not a crash")

    # drops
    d1 = mod(1, drops=[{"enemy": "game:enemy/skeleton", "item": "card-11", "chance": 2.5},
                       {"enemy": "game:enemy/skeleton", "item": "card-12", "chance": 0.01}])
    d2 = mod(2, drops=[{"enemy": "game:enemy/skeleton", "item": "card-11", "chance": 4}])
    out = sharedloot.entries([d1, d2], rd)
    sk = gamenames.find("enemy", "skeleton")
    check(len(out.drops) == 1 and out.drops[0]["enemy"] == sk.uuid and out.drops[0]["record"] == "ya_skl"
          and sorted(a["chance"] for a in out.drops[0]["add"]) == [1, 250, 400], "drops: one entry per enemy, record name, chance in 1/10000")
    sharedicons.items_json([], drops=out.drops)
    check(not sharedloot.entries([], rd).chests and not sharedloot.entries([], rd).problems, "no mods, no loot")
    check(sharedloot.entries([mod(1, [{"stage": "game:stage/00-03", "chest": 1, "item": "card-01", "chance": 1}])],
                             fake({("stage00_03", False): setfile(box(1, 1, 5)), ("stage00_03", True): setfile(box(1, 1, 5))}))
          .chests[0]["style"] == 5, "style comes from the file")


def test_golden():
    rd = sharedloot.library_reader()
    if rd("stage00_00", True) is None:
        print("skip  golden: the game files are not here")
        return
    rows = sharedloot.list_chests(rd)
    stages = {r[0] for r in rows}
    check(stages == set(gamenames.names()["stage"]), "every official stage listed (%d stages, %d chests)" % (len(stages), len(rows)))
    for name in sorted(stages):
        for hard in (False, True):
            check(sum(1 for r in rows if r[0] == name and r[1] == hard and r[2] == "boss") == 1,
                  "%s %s: exactly one boss chest" % (name, "hard" if hard else "normal"))
    check(all(r[3] == 4 for r in rows if r[2] == "boss") and not any(r[3] == 6 and r[2] != "mimic" for r in rows),
          "boss is style 4, mimics are style 6 and have no number")
    # the Nathan mod's ten
    if not os.path.exists(NATHAN_CONFIG):
        print("skip  golden: the Nathan config is not here")
        return
    cfg = json.load(open(NATHAN_CONFIG, encoding="utf-8"))["boss_chests"]["chests"]
    check(len(cfg) == 10, "the Nathan config lists ten chests")
    cards = [{"stage": "game:stage/" + c["stage"][5:10].replace("_", "-"), "difficulty": "hard", "chest": "boss",
              "item": "card-%02d" % (k + 1), "chance": 1.0} for k, c in enumerate(cfg)]
    out = sharedloot.entries([mod(1, cards)], rd)
    check(not out.problems and len(out.chests) == 10, "the ten Nathan chests found: %r" % out.problems)
    for c in cfg:
        key = c["stage"][:10]
        data = rd(key, True)
        boss = [g for g in stage.SetFile.parse(data).gimmicks if g.name == "treasureBox"
                and struct.unpack_from(">I", g.params, 0)[0] == 4][0]
        ranks = list(struct.unpack_from(">2I", boss.params, 8))
        hit = [e for e in out.chests if e["stage"] == key and e["x"] == boss.x and e["y"] == boss.y]
        check(ranks == c["ranks"] and len(hit) == 1, "%s: boss chest at %d,%d has the config's ranks %s" % (key, boss.x, boss.y, ranks))


def main():
    test_synthetic()
    test_golden()
    print("\n%s" % ("ALL OK" if not FAILS else "%d FAILED" % len(FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
