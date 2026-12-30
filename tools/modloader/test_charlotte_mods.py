"""Charlotte's two built-in mods on the behaviour API (Behaviour API follow-up A, 2026-12-05): the shipped .hodmod files
are the builder's, keep their ids and UUIDs (players' toggles carry over), patch no code or memory, and the jump kick's
"motions" resolve at a start to behaviour.txt "motion" lines (the recipe's new animations on the game's own sprite, or
the slide for the test choice); the base-module motions checks (parse_motions, motion_lines, motion_clashes) and the
proxy mark rule. Needs the game data at game/game-data (the jump kick's check reads her sprite file).
Run: .venv/Scripts/python.exe -I tools/modloader/test_charlotte_mods.py"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
sys.path.insert(0, HERE)
from hodlib import behaviourmod, hodmod  # noqa: E402
from hodlib import gamefiles  # noqa: E402
import hodmods  # noqa: E402
import make_hodmods  # noqa: E402

FAILS = []
OLD_UUIDS = {"charlotte-triple-jump": "448a435e-cb8a-5b3b-b8c0-5373e1d85cae",   # (the patched versions': toggles are kept by
             "charlotte-jump-kick": "ca96b9bd-05e7-59b9-a027-118a91bd7e61"}     #  these)


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def raises(fn, what, text):
    try:
        fn()
    except (behaviourmod.BehaviourError, hodmod.PatchError) as e:
        check(text in str(e), "%s (%s)" % (what, e))
        return
    check(False, what + ": not refused")


def read(mid):
    with open(os.path.join(HERE, "mods", mid + ".hodmod"), "rb") as f:
        return hodmod.Patch(f.read())


def act_of(p, chosen=None, plan=None):
    return [{"id": p.id, "title": p.m["title"], "patch": p, "chosen": p.option_values(chosen or {}),
             "check": {"plan": dict({"features": ["behaviour"]}, **(plan or {}))}}]


def main():
    game = os.path.join(os.path.dirname(TOOLS), "game", "game-data")
    tj, kick = read("charlotte-triple-jump"), read("charlotte-jump-kick")
    m, files = make_hodmods.charlotte_triple_jump()
    check(tj.m["version"] == m["version"] == 10 and tj.uuid == OLD_UUIDS[tj.id], "triple jump: version 10, the old UUID")
    check(tj.m["needs"] == ["behaviour"] and not tj.m["groups"] and
          tj.files[make_hodmods.CHARLOTTE_TJ_SCRIPT] == files[make_hodmods.CHARLOTTE_TJ_SCRIPT],
          "triple jump: behaviour only, no code writes, the builder's script")
    check(tj.m["summary"].startswith("Idea: Dana (GitHub: DanaCrysalis)"), "triple jump: Dana's credit first")
    s = files[make_hodmods.CHARLOTTE_TJ_SCRIPT].decode()
    check('stat = "air_jumps", add = 1' in s and "CHARLOTTE = 7" in s, "triple jump: air_jumps add 1 for character 7")
    km, kfiles = make_hodmods.charlotte_jump_kick(game)
    check(kick.m["version"] == km["version"] == 8 and kick.uuid == OLD_UUIDS[kick.id], "kick: version 8, the old UUID")
    check(set(kick.m["needs"]) == {"behaviour", "file-overlay", "sprite-edit"} and not kick.m["groups"] and
          kick.files[make_hodmods.CHARLOTTE_KICK_SCRIPT] == kfiles[make_hodmods.CHARLOTTE_KICK_SCRIPT],
          "kick: no memory writes, the builder's script")
    check('stat = "can_kick", add = 1' in kfiles[make_hodmods.CHARLOTTE_KICK_SCRIPT].decode(), "kick: can_kick add 1")
    mo = kick.m["behaviour"]["motions"]
    check([(x["base"], x["action"]) for x in mo] == [("charlotte", 45), ("charlotte", 46)], "kick: motions 45, 46")
    check([x["values"] for x in mo] == [[([("frames", "new")], {"overlay": "frames", "new_anim": k}),
                                          ([("frames", "slide")], 16)] for k in (0, 1)], "kick: option values parsed")
    exe = gamefiles.EXE
    if os.path.isfile(exe) and os.path.isdir(game):
        for choice, want in (("new", [("charlotte", 45, 53), ("charlotte", 46, 54)]),
                             ("slide", [("charlotte", 45, 16), ("charlotte", 46, 16)])):
            r = hodmod.check(kick, exe, game, kick.option_values({"frames": choice}))
            got = ((r.get("plan") or {}).get("behaviour") or {}).get("motions")
            check(r["status"] != "incompatible" and got == want, "start (%s): motion lines %s (%s)" % (choice, got, r.get("reason")))
            plan = r.get("plan") or {}
            (mid, block, mfiles, dbg), = hodmods.Mods.behaviour_mods(act_of(kick, {"frames": choice}, plan))
            root = tempfile.mkdtemp()
            behaviourmod.write_mods(root, [(mid, block, mfiles, dbg)])
            txt = open(os.path.join(root, "behaviour", mid, "behaviour.txt")).read()
            check(all("motion charlotte %d %d\n" % (a, n) in txt for _t, a, n in want), "behaviour.txt (%s): %r" % (choice, txt))
        r = hodmod.check(tj, exe, game, tj.option_values({}))
        check(r["status"] != "incompatible" and r["plan"]["behaviour"]["motions"] == [], "triple jump: no motion lines")
    else:
        print("(no game here: the start checks skipped)")

    # the block's motions and the lines
    P = behaviourmod.parse_motions
    check(P(None) == [] and P([{"base": "soma", "action": 0, "anim": 3}]) == [{"base": "soma", "action": 0, "anim": 3}],
          "parse: none, a plain one")
    raises(lambda: P([{"base": "nosuch", "action": 1, "anim": 1}]), "parse: an unknown template", "nosuch")
    raises(lambda: P([{"base": "charlotte", "action": 268, "anim": 1}]), "parse: past her 268 motions", "action")
    raises(lambda: P([{"base": "charlotte", "action": 4, "anim": 65536}]), "parse: anim past 65535", "anim")
    raises(lambda: P([{"base": "charlotte", "action": 4, "anim": 1}] * 2), "parse: twice", "twice")
    raises(lambda: P([{"base": "charlotte", "action": 4}]), "parse: no anim", "{base, action, anim}")
    many = P([{"base": "charlotte", "action": i, "anim": 1} for i in range(17)])   # (any number since the engine's lists grow)
    check(len(many) == 17 and behaviourmod.list_needs({"characters": {}, "motions": many}) == ["17 changed motions (16)"],
          "parse: 17 are read, and what an older engine can't take is said")
    raises(lambda: P([{"base": "charlotte", "action": 4, "anim": {"overlay": 3, "new_anim": 0}}]), "parse: bad overlay",
           "{overlay, new_anim}")
    check(behaviourmod.motion_lines([("charlotte", 45, 53)]) == ["motion charlotte 45 53"], "lines: one")
    raises(lambda: behaviourmod.motion_lines([("charlotte", 45, 53), ("charlotte", 45, 1)]), "lines: twice", "twice")
    c = behaviourmod.motion_clashes([("a", [("charlotte", 45, 1)]), ("b", [("charlotte", 45, 2)]),
                                     ("c", [("charlotte", 46, 2)]), ("d", [("soma", 45, 2)])])
    check(list(c) == ["b"] and "also changed by a" in c["b"], "clashes: the later mod of one (template, action)")
    check(behaviourmod.motion_clashes([("a", [("charlotte", 45, 1)]), ("b", [("charlotte", 45, 2)])], {"a": "x"}) == {},
          "clashes: a refused mod claims nothing")
    raises(lambda: hodmod.parse_manifest(dict(make_hodmods.stamp_uuids(km), behaviour=dict(
        km["behaviour"], motions=[{"base": "charlotte", "action": 45, "anim": {"overlay": "nope", "new_anim": 0}}])),
        set(kfiles)), "manifest: a motion from an unknown recipe", "not one of this mod's opd-append recipes")
    raises(lambda: hodmod.parse_manifest(dict(make_hodmods.stamp_uuids(km), behaviour=dict(
        km["behaviour"], motions=[{"base": "charlotte", "action": 45, "anim": {"overlay": "frames", "new_anim": 2}}])),
        set(kfiles)), "manifest: a recipe animation it doesn't make", "new_anim")

    # an older proxy (no MOTIONS_MARK) gets no motion lines: the start is refused with a reason
    class Old(hodmods.Mods):
        def __init__(self):
            self.store_note = None

        @classmethod
        def hub_ready(cls, fid):
            return fid != "motions"

        @classmethod
        def stores_ready(cls):
            return False

        @classmethod
        def stores_guard(cls):
            return False

        def feature_root(self):
            return tempfile.mkdtemp()
    if os.path.isfile(exe) and os.path.isdir(game):
        r = hodmod.check(kick, exe, game, kick.option_values({}))
        raises(lambda: Old().write_behaviour(act_of(kick, {}, r["plan"])), "an older proxy: refused", "update the tools")
    print("%d failed" % len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
