"""A host entry's held rules with the optional phase key (behaviourmod.check_held, spec v0.29 addendum).

  .venv/Scripts/python.exe -I tools/hodlib/test_behaviour_held.py
"""
import copy
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
from hodlib import behaviourmod as bm  # noqa: E402

FAILS = []
SIMON = os.path.join(TOOLS, "charhost", "templates", "simon.json")


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def main():
    with open(SIMON, encoding="utf-8") as f:
        t = json.load(f)
    rule = {"state": 23, "release": 1, "swing": 187, "motion": "whip_spin", "button": "whip"}
    check(bm.check_held([rule], t) == [rule], "a rule without phase is as before")
    ph = {"field": "attack_phase", "held": 2, "release": 3}
    got = bm.check_held([dict(rule, phase=ph)], t)
    check(got == [dict(rule, phase=ph)] and got[0]["phase"] is not ph, "a rule with a phase is kept (a copy)")

    def refused(r, what):
        try:
            bm.check_held([r], t)
            check(False, "refused: %s (it parsed)" % what)
        except bm.BehaviourError as e:
            check("held" in str(e), "refused: %s" % what)
    refused(dict(rule, phase=dict(ph, field="nope")), "a field the template lacks")
    refused(dict(rule, phase=dict(ph, field="time_in_state")), "a field that is not a ctrl i32/u32 (f32)")
    refused(dict(rule, phase=dict(ph, held="2")), "held that is not a number")
    refused(dict(rule, phase=dict(ph, release=True)), "release that is a bool")
    refused(dict(rule, phase=dict(ph, held=2 ** 31)), "held out of the i32 range")
    refused(dict(rule, phase={"field": "attack_phase", "held": 2}), "a phase without release")
    refused(dict(rule, phase=dict(ph, extra=1)), "a phase with another key")
    refused(dict(rule, phase="attack_phase"), "a phase that is not an object")
    refused(dict(rule, phase=dict(ph, field=["x"])), "a field that is a list")
    refused(dict(rule, extra=1), "another unknown key")
    t2 = copy.deepcopy(t)
    t2["fields"]["u"] = {"object": "ctrl", "type": "u32", "access": "read"}
    check(bm.check_held([dict(rule, phase={"field": "u", "held": 0, "release": 2 ** 32 - 1})], t2)[0]["phase"]["release"]
          == 2 ** 32 - 1, "a u32 field takes up to 2**32-1")
    many = [dict(rule, state=23 if i < 70 else 24, swing=2 * (i % 70), motion=2 * (i % 70) + 1) for i in range(140)]
    check(bm.check_held(many, t) == many, "140 rules, 70 for one state, each with its own motions")
    for bad, what in ((dict(rule, motion=190), "the same swing"), (dict(rule, swing=100), "the same named motion"),
                      (dict(rule, swing=100, motion=187), "one's motion is the other's swing")):
        try:
            bm.check_held([rule, bad], t)
            check(False, "refused: two rules for one state with %s (it parsed)" % what)
        except bm.BehaviourError as e:
            check("two rules for state 23" in str(e), "refused: two rules for one state with %s" % what)
    try:
        bm.held_unique([rule, dict(rule, swing=100, motion=191)], "held", {"whip_spin": 191})
        check(False, "refused: a name that is the other rule's motion (it passed)")
    except bm.BehaviourError:
        check(True, "refused: a name that is the other rule's motion")
    try:
        bm.check_held([dict(rule, phase={"field": "u", "held": -1, "release": 1})], t2)
        check(False, "a negative value for a u32 is refused (it parsed)")
    except bm.BehaviourError:
        check(True, "a negative value for a u32 is refused")
    print("\nall passed" if not FAILS else "\n%d FAILED" % len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
