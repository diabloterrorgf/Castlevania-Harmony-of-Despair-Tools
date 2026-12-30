"""Tests for the move library (movelib.py, moves/): the headers, check's refusals, make's pieces and that they pass the
Mod Loader's own checks. The moves' behaviour in the real engine: moves/offline/engine.cmd.
usage: python -I tools/charhost/test_movelib.py"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from charhost import movelib as L          # noqa: E402
from charhost import charbuild             # noqa: E402
from hodlib import behaviourmod            # noqa: E402

OK = FAIL = 0
# native motion ids with an animation in all 12 modules (CHARACTER_PARTS_DESIGN.md §3)
ALL12 = {0, 2, 6, 9, 11, 12, 17, 20, 21, 22, 24, 28, 31, 32, 34, 35, 38, 39, 40, 42, 45, 46, 50, 54, 55, 56, 64, 65,
         70, 236, 237, 238, 252}
FIRST = ["dash_tackle", "slide", "backdash_triple", "dodge_roll", "uppercut", "ground_pound", "counter"]


def check(cond, what):
    global OK, FAIL
    if cond:
        OK += 1
        print("ok    " + what)
    else:
        FAIL += 1
        print("FAIL  " + what)


def refused(fn, *a, has=""):
    try:
        fn(*a)
    except L.MoveError as e:
        return has in str(e)
    return False


def main():
    cat = L.catalog()
    ids = [h["id"] for h in cat]
    check(sorted(ids) == sorted(FIRST), "catalog: the seven first-batch moves")
    good = True
    for h in cat:
        d = os.path.join(L.MOVES_DIR, h["id"])
        good &= os.path.isfile(os.path.join(d, "move.lua")) and L.ID_RE.fullmatch(h["id"]) is not None
        good &= h["trigger"] in h["triggers"] and all(t in L.TRIGGERS for t in h["triggers"])
        good &= h["kind"] in ("state", "modifier") and (h["states"] == 0) == (h["kind"] == "modifier")
        for name, m in h["motions"].items():
            good &= bool(m["fallback"]) and set(m["fallback"]) <= ALL12 and len(L.motion_name(h["id"], name)) <= 40
        for k, p in h["params"].items():
            if p.get("kind") == "bool":
                good &= isinstance(p["default"], bool)
            else:
                good &= p["min"] <= p["default"] <= p["max"]
        with open(os.path.join(d, "move.lua"), encoding="utf-8") as f:
            text = f.read()
        good &= text.lstrip().startswith("--") and "return function(M)" in text
    check(good, "headers: files, triggers, kinds, fallbacks on motions all 12 bodies have, defaults in range")

    ms = L.check([{"id": i} for i in FIRST], "jonathan")
    check([m["id"] for m in ms] == FIRST and ms[1]["trigger"] == "down-jump" and ms[1]["params"]["speed"] == 3.0,
          "check: defaults filled (trigger, params)")
    check(L.check(None, "simon") == [] and L.check([], "simon") == [], "check: no moves")
    check(refused(L.check, [{"id": "nope"}], "simon", has="one of"), "check: unknown move refused")
    check(refused(L.check, [{"id": "slide"}, {"id": "slide"}], "simon", has="twice"), "check: a move twice refused")
    check(refused(L.check, [{"id": "slide", "params": {"speed": 99}}], "simon", has="speed"), "check: param out of range")
    check(refused(L.check, [{"id": "slide", "params": {"bogus": 1}}], "simon", has="params"), "check: unknown param")
    check(refused(L.check, [{"id": "backdash_triple", "params": {"count": 2.5}}], "simon", has="whole"),
          "check: a whole-number param refuses 2.5")
    check(refused(L.check, [{"id": "dodge_roll", "params": {"back": 1}}], "simon", has="true or false"),
          "check: a bool param refuses 1")
    check(refused(L.check, [{"id": "slide", "trigger": "up-x"}], "simon", has="trigger"), "check: a trigger the move lacks")
    check(refused(L.check, [{"id": "slide"}, {"id": "dodge_roll", "trigger": "down-jump"}], "simon", has="both use"),
          "check: two moves on one trigger refused")
    check(refused(L.check, [{"id": "slide", "anims": {"slide": 300}}], "simon", has="anims"), "check: anim 300 refused")
    check(refused(L.check, [{"id": "slide", "anims": {"other": 1}}], "simon", has="anims"), "check: unknown anim name")
    check(refused(L.check, [{"id": "slide", "extra": 1}], "simon"), "check: unknown key refused")
    # slots: a frame with fewer free slots than the moves' states
    real = L._template

    def tiny(frame):
        t = json.loads(json.dumps(real(frame)))
        t["states"]["slots"] = t["states"]["slots"][:2]
        return t
    L._template = tiny
    try:
        check(refused(L.check, [{"id": i} for i in FIRST], "simon", has="free slots"), "check: more states than slots")
    finally:
        L._template = real

    body = {0: 0, 9: 2, 20: 5, 28: 3, 42: 7, 45: 12}   # (no 46: ground pound falls back to 45)
    ms = L.check([{"id": i} for i in FIRST] [:6] + [{"id": "counter", "anims": {"strike": 30}}], "simon")
    r = L.make("vlad", ms, "simon", body, "vlad")
    check(r["motions"]["mv_ground_pound_pound"] == {"anim": 12} and r["motions"]["mv_slide_slide"] == {"anim": 5} and
          r["motions"]["mv_counter_strike"] == {"anim": 30}, "make: anims from the pick, else the first fallback the body has")
    check(len(r["motions"]) == 6 and not r["notes"], "make: one named motion per state move, no notes")
    r2 = L.make("vlad", L.check([{"id": "slide"}], "simon"), "simon", {0: 0}, "vlad")
    check(r2["motions"]["mv_slide_slide"] == {"anim": 0} and r2["notes"] and "Slide" in r2["notes"][0],
          "make: no fallback in the body -> animation 0 and a note")
    lua = r["files"]["files/behaviour/vlad/moves.lua"].decode()
    check(L.MARK not in lua and all('LIB["%s"]' % i in lua for i in FIRST), "make: the script holds every move")
    cfg = json.loads(r["files"]["files/behaviour/vlad/moves.json"])
    check('local CHAR = "vlad"\n' in lua and "who" not in cfg and cfg["idle"] == 1 and cfg["fall"] == 15 and
          [m["id"] for m in cfg["moves"]] == FIRST[:6] + ["counter"] and
          cfg["moves"][1]["motions"] == {"slide": "mv_slide_slide"}, "make: the moves data (character, idle, fall, order)")
    check(r["scripts"] == [{"id": "vlad-moves", "lua": "files/behaviour/vlad/moves.lua"}] and
          r["data"] == {"moves": "files/behaviour/vlad/moves.json"}, "make: one script, one data file")
    check(L.make("vlad", [], "simon", body) == {"files": {}, "scripts": [], "data": {}, "motions": {}, "notes": []},
          "make: no moves -> nothing")
    # the Mod Loader's own checks on the pieces merged with a remap set like charbuild's
    mo = dict({"m187": {"action": 187, "anim": 16}}, **r["motions"])
    try:
        behaviourmod.check_motions(mo, "simon")
        files = dict(r["files"])
        files["files/behaviour/vlad/main.lua"] = b"--\n"
        files["files/behaviour/vlad/motions.json"] = json.dumps(mo).encode()
        block = {"api": 1, "families": ["harmonyrecomp"],
                 "scripts": [{"id": "vlad", "lua": "files/behaviour/vlad/main.lua"}] + r["scripts"],
                 "data": dict(r["data"], motions="files/behaviour/vlad/motions.json"),
                 "characters": {"vlad": {"character": "11111111-2222-3333-4444-555555555555", "host": "simon",
                                         "scripts": ["vlad", "vlad-moves"], "motions": "motions"}}}
        parsed = behaviourmod.parse_block(block, set(files), ["harmonyrecomp"])
        behaviourmod.check_files(parsed, files)
        ok = True
    except behaviourmod.BehaviourError as e:
        print("  " + str(e))
        ok = False
    check(ok, "make: the pieces pass check_motions, parse_block and check_files")
    # every frame takes the first batch (slots >= 6, free motion ids >= 6)
    bad = []
    for f in charbuild.CHARACTERS:
        try:
            L.make("x", L.check([{"id": i} for i in FIRST], f), f, body)
        except L.MoveError as e:
            bad.append("%s: %s" % (f, e))
    check(not bad, "every frame takes all seven moves%s" % (": " + "; ".join(bad) if bad else ""))
    # the builder's hooks: a parts file's "moves" is checked there, a refusal is the builder's own error
    c = charbuild.check({"name": "Vlad", "frame": "simon", "moves": [{"id": "slide", "trigger": "rb"}]})
    check(c["moves"] == L.check([{"id": "slide", "trigger": "rb"}], "simon"), "charbuild.check: the moves part")
    try:
        charbuild.check({"name": "Vlad", "frame": "simon", "moves": [{"id": "nope"}]})
        ok = False
    except charbuild.BuildError as e:
        ok = "one of" in str(e)
    check(ok, "charbuild.check: a bad move is a BuildError")
    print("%d passed, %d failed" % (OK, FAIL))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
