"""Mechanic groups in the character host templates ("groups", docs/research/charhost/CHARACTER_MIX_MECHANICS_DESIGN.md 4.1).

  .venv/Scripts/python.exe -I tools/charhost/test_groups.py            everything: the parts below side by side
  .venv/Scripts/python.exe -I tools/charhost/test_groups.py PART ...   data, exe, across (what all modules share), or a
                                                                       template's name (its module's code)
Always: the schema refuses broken copies; every group state can be borrowed (tools/hodproxy/charhost_borrow.h: built by
the init, no private ctrl field); conflicts name real groups; every pair of groups on every host is placed or refused
for a real reason; tools/hodproxy/charhost_groups.h matches the JSON.
With the player's modules (capstone needed; each module skipped with a message when it isn't installed): the data
against the module's own code, followed path by path (groupcode.py): which states the group's states ask for (the
remaps), the motions they start, the class the cast states queue, entry 283's air rule, which updates call the donor's
Try function with which target, its button, the init's capability bits and cost item, the bits the states' effect
components need, and entry 112 being the same code in all 12 modules. Each check is also run on broken copies. For the
six modules the game patches when it loads them (title update 2, tu2image.py) the same against the patched code, which is
what runs. And what the cast router stands on (docs/research/charhost/CAST_ROUTER_PLAN.md), in both: the functions of
states 23 and 25 have no other way in, nobody asks for state 25, who has an entry 283 of its own, entry 285's motions.
With the dump of the exe (work/re/default_image.bin, tools/ppc.py): who asks a ctrl for a state there, and that nothing
reads its state slots.
"""
import copy
import os
import re
import struct
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, TOOLS)
sys.path.insert(0, os.path.join(TOOLS, "hodproxy"))
import template as T               # noqa: E402
import gen_charhost_groups as GEN  # noqa: E402

BORROW = os.path.join(TOOLS, "hodproxy", "charhost_borrow.h")
FAILS = []


def check(ok, what):
    print("%s  %s" % ("ok  " if ok else "FAIL", what))
    if not ok:
        FAILS.append(what)


def refused(t, mutate, text, what):
    """A copy of t changed by mutate(its groups by name, it) must fail validate() with a problem containing text."""
    c = copy.deepcopy(t)
    mutate({g["group"]: g for g in c["groups"]}, c)
    errs = T.validate(c)
    check(any(text in e for e in errs), "refused: %s (%s)" % (what, "; ".join(errs)[:150] or "valid"))


def schema(ts):
    for n, t in ts.items():
        check(T.validate(t) == [], "%s: valid, groups: %s" % (n, ", ".join(T.groups(t)) or "none"))
    so, sh, ch, al, ju = (ts[n] for n in ("soma", "shanoa", "charlotte", "alucard", "julius"))
    refused(ch, lambda g, t: g["charge"].update(caps="0x8"), "not a known ctrl+528 bit", "an unknown bit")
    refused(ch, lambda g, t: g["charge"].pop("title"), "missing title", "no title")
    refused(ch, lambda g, t: g["charge"].pop("states"), "missing states", "no states")
    refused(ch, lambda g, t: g["charge"].update(attack=0), "unknown keys attack", "an unknown key")
    remap = lambda g: g["charge"]["states"][2].setdefault("remap", {})   # noqa: E731
    refused(ch, lambda g, t: remap(g).update({"15": "@37"}), "the same in every module", "a remap of a shared state")
    refused(ch, lambda g, t: remap(g).update({"37": "@40"}), "is not a state of this group", "a remap to nobody's state")
    refused(ch, lambda g, t: remap(g).update({"37": 37}), "is not a state of this group", "a remap without the @")
    refused(sh, lambda g, t: g["glyphs"].pop("with"), "is not a state of this group", "a remap into an unnamed group")
    refused(sh, lambda g, t: g["magnes"].update({"with": ["glyphs"]}), "no remap leads into", "a needless \"with\"")
    refused(sh, lambda g, t: g["glyphs"].update({"with": ["souls"]}), "not a group of this template", "\"with\" a stranger")
    refused(sh, lambda g, t: g["magnes"]["states"].append({"state": 23, "motions": []}), "already in group",
            "a state in two groups")
    refused(sh, lambda g, t: g["magnes"]["states"].append({"state": 40, "motions": []}), "a script slot", "a script slot")
    refused(sh, lambda g, t: g["magnes"]["trigger"].update(to="@33"), "own states", "a target outside the group")
    refused(sh, lambda g, t: g["magnes"]["trigger"]["from"].append(39), "isn't the group's own", "from a stranger's state")
    refused(sh, lambda g, t: g["magnes"].update(casts=g["glyphs"]["casts"]), "either trigger or casts", "trigger and casts")
    refused(ch, lambda g, t: g["charge"]["trigger"].update(cost_item=[15]), "[item type, index]", "half a cost item")
    refused(ch, lambda g, t: g["charge"]["trigger"].update(cost_item=15), "[item type, index]", "a cost without its type")
    refused(ch, lambda g, t: g["charge"]["trigger"]["from"].pop("air"), "for each of", "a target with no states")
    refused(ch, lambda g, t: g["charge"]["trigger"]["from"]["air"].insert(0, 9), "two places", "a state in two places")
    refused(ch, lambda g, t: g["charge"]["trigger"].update(button="0x300"), "one input bit", "two buttons")
    refused(ch, lambda g, t: g["charge"].update(conflicts=["charge"]), "group names", "a conflict with itself")
    refused(ch, lambda g, t: g["spells"]["casts"].update(air=37), "the group's two states", "a cast state it doesn't have")
    refused(ch, lambda g, t: g["spells"]["casts"].update(air_rule={"not": [1], "only": [2]}), "air_rule", "two air rules")
    plays = lambda g: g["spells"]["casts"]["plays"]   # noqa: E731
    refused(ch, lambda g, t: g["spells"]["casts"].pop("plays"), "missing plays", "casts without their motions")
    refused(ch, lambda g, t: plays(g).pop(), "one row for each of its motions", "a motion with no row")
    refused(ch, lambda g, t: plays(g)[0].update(motion=240), "one row for each of its motions", "a motion of the other state")
    refused(ch, lambda g, t: plays(g)[0].update(state=24), "state 24 is not the group's", "a row for a stranger's state")
    refused(ch, lambda g, t: plays(g)[0].update(only=[2, 1]), "item indexes", "indexes out of order")
    refused(ch, lambda g, t: plays(g)[0].update(only=[1], **{"not": [2]}), "item indexes", "both lists")
    refused(ch, lambda g, t: plays(g)[0].update(shot_at=1), "seconds", "a shot time that isn't seconds")
    for k, bad in [(k, x) for k in ("state", "motion") for x in ([1], {"a": 1}, "a", None, 23.0)] + [
            (k, x) for k in ("only", "not") for x in ([[1]], [{}], [1, "a"], [], 1, None)] + [("not", list(range(256)))]:
        refused(ch, lambda g, t: plays(g)[0].update({k: bad}), "spells casts plays", "%s %s" % (k, str(bad)[:20]))
    refused(so, lambda g, t: g["souls"]["casts"]["plays"][1].update(only=[28, 35]), "an index with two motions",
            "an index with two motions")
    for no, what in ((["simon"], "itself"), (["julius", "fuma"], "out of order"), ([], "nobody"), ("fuma", "no list")):
        refused(ts["simon"], lambda g, t: g["subweapons"]["casts"].update(not_on=no), "other templates' names",
                "not_on: " + what)
    refused(so, lambda g, t: g["guardian"].update(rows=[14]), "equipment words", "equipment word 14")
    refused(so, lambda g, t: g["guardian"]["trigger"]["souls"][0].update(to="@23"), "own states", "a soul's foreign pose")
    refused(so, lambda g, t: g["guardian"]["trigger"]["souls"][1].update(reset="never"), "or \"attack\"", "an unknown reset")
    refused(ju, lambda g, t: g["whip_alt"].pop("caps"), "only sets caps", "a group that does nothing")
    cmd = lambda t: t["commands"][0]   # noqa: E731
    jo, ma = ts["jonathan"], ts["maria"]
    refused(jo, lambda g, t: cmd(t).update(state=45), "a command group has one state", "a command group with no command")
    refused(jo, lambda g, t: cmd(t).update(state=38), "already in the list", "two commands into one state")
    refused(jo, lambda g, t: cmd(t).update(kind="art"), "one of weapon_skill", "an unknown kind of command")
    refused(jo, lambda g, t: cmd(t).pop("art"), "a martial art's index", "an art without its index")
    refused(so, lambda g, t: cmd(t).update(art=1), "nobody else's", "a weapon skill with an art")
    for bad in ([], [2, 8], ["0x40", "0x42"], ["0x40"] * 1 + [1] * 7, ["0x40", 0], "0x40", ["0x40", 128]):
        refused(jo, lambda g, t: cmd(t).update(input=bad), "the attack button first", "an input %s" % (bad,))
    refused(jo, lambda g, t: g["danger_knee"]["trigger"].update(skills={"4": [218]}), "a weapon-skill command's", "an art with skills")
    refused(so, lambda g, t: g["soma_skills"]["trigger"].pop("skills"), "a weapon-skill command's", "skills not named")
    for bad in ({}, {"32": [133]}, {"0": []}, {"0": 133}, {"x": [133]}, [0]):
        refused(so, lambda g, t: g["soma_skills"]["trigger"].update(skills=bad), "skill", "skills %s" % (bad,))
    refused(so, lambda g, t: g["soma_skills"]["states"][0]["motions"].pop(), "motions of its skills", "a skill's motion left out")
    refused(so, lambda g, t: g["soma_skills"]["trigger"].update(shot_at=1), "seconds", "a skill's shot time that isn't seconds")
    refused(ma, lambda g, t: g["guardian_knuckle"].update(trigger={"kind": "none"}), "a script slot", "a slot state, not typed")
    refused(al, lambda g, t: t["groups"].append(g["mist"]), "listed twice", "a group twice")
    refused(al, lambda g, t: g["mist"].update(check="A99"), "A99 is named but not described", "an unknown check")


def across(ts):
    """Problems between templates: a group's name is used once, its conflicts exist."""
    where, errs = {}, []
    for n, t in ts.items():
        for g in T.groups(t):
            if g in where:
                errs.append("group %s in %s and %s" % (g, where[g], n))
            where[g] = n
    for n, t in ts.items():
        for name, g in T.groups(t).items():
            errs += ["%s %s: conflict %r is no group" % (n, name, c) for c in g.get("conflicts", []) if c not in where]
            errs += ["%s %s: not_on %r is no template" % (n, name, c) for c in g.get("casts", {}).get("not_on", [])
                     if c not in ts]
    return errs


def borrow_rows():
    """{(module, state): (tail, why or None)} of charhost_borrow.h."""
    rows, cur = {}, None
    with open(BORROW, encoding="utf-8") as f:
        for line in f:
            m = re.match(r"static const BorrowState kBorrow_(\w+)\[", line)
            cur = m.group(1) if m else cur
            m = re.match(r"\s*\{(\d+), \d+, \w+, \w+, 0x([0-9A-F]+), \d+, .*, (nullptr|\"[^\"]*\")\},$", line)
            if m:
                rows[cur, int(m.group(1))] = (int(m.group(2), 16), None if m.group(3) == "nullptr" else m.group(3))
    return rows


def borrowable(ts, rows):
    errs = []
    for n, t in ts.items():
        for name, g in T.groups(t).items():
            for s in g["states"]:
                tail, why = rows.get((n, s["state"]), (0, "not in the header"))
                if why or tail:
                    errs.append("%s %s: state %d %s" % (n, name, s["state"], why or "uses ctrl+0x%X" % tail))
    return errs


def borrowed(g):
    """The states a group puts in the host's script slots: a cast group's two run on the cast router's objects."""
    return [] if "casts" in g else g["states"]


def want_refused(host, a, b):
    """Why the groups a and b, (donor, name, group) each, can't both be on this host: worked out here again, not by
    place_groups. A part of its message, or None."""
    (n1, g1, d1), (n2, g2, d2) = a, b
    button = d1.get("trigger", {}).get("button")
    for n, d in ((n1, d1), (n2, d2)):
        if host["template"] == n:
            return "own"
        if host["template"] in d.get("casts", {}).get("not_on", []):
            return "without another character's"
        if host["template"] == "axearmor" and d.get("trigger", {}).get("command") == "martial_art":
            return "hits nothing"
        if any(d.get("trigger", {}).get("command") == c["kind"] == "martial_art" and c["input"] == d["trigger"]["input"] and
               c["state"] not in T.slot_ids(host) for c in T.commands(host)):
            return "typed like"
    if g2 in d1.get("conflicts", []) or g1 in d2.get("conflicts", []):
        return "same character"
    if "art" in d1.get("trigger", {}) and "art" in d2.get("trigger", {}) and d1["trigger"]["input"] == d2["trigger"]["input"]:
        return "typed the same"
    if button and button == d2.get("trigger", {}).get("button"):
        return "share button"
    return "free script slots" if len(borrowed(d1) + borrowed(d2)) > len(T.slot_ids(host)) else None


def placed_wrong(host, a, b, got, casts):
    """What is wrong with place_groups' and place_casts' answers for two groups that fit."""
    states = [(d, s) for d, _, g in (a, b) for s in borrowed(g)]
    at = {(p["from"], p["state"]): p["slot"] for p in got}
    if set(at) != {(d, s["state"]) for d, s in states} or len(got) != len(states):
        return "states %s" % sorted(at)
    if len(set(at.values())) != len(got) or not set(at.values()) <= set(T.slot_ids(host)):
        return "slots %s" % at
    want = {(d, s["state"]): {x: at[d, y] for x, y in s["remap"].items() if (d, y) in at} for d, s in states}
    wrong = [p for p in got if p["remap"] != want[p["from"], p["state"]]]
    if wrong:
        return "remaps %s" % wrong
    routed = [(d, n, g) for d, n, g in (a, b) if "casts" in g]
    want = [{"from": d, "group": n, "class": g["casts"]["class"],
             "remap": {x: at[d, y] for s in g["states"] for x, y in s["remap"].items() if (d, y) in at}} for d, n, g in routed]
    return "casts %s" % casts if casts != want else None


def slots(ts):
    """Every pair of groups on every host: placed in slots of its own, or refused for the right reason."""
    allg = [(n, name, g) for n, t in ts.items() for name, g in T.groups(t).items()]
    bad, fits, why = [], 0, {}
    for h, host in ts.items():
        for i, a in enumerate(allg):
            for b in allg[i + 1:]:
                want = want_refused(host, a, b)
                picks = [(ts[a[0]], a[1]), (ts[b[0]], b[1])]
                try:
                    got, casts, err = T.place_groups(host, picks), T.place_casts(host, picks), None
                except T.TemplateError as e:
                    got, casts, err = None, None, str(e)
                wrong = None
                if (want is None) != (err is None) or (want and want not in err):
                    wrong = "%s, expected %s" % (err or "placed", want or "placed")
                elif want:
                    why[want] = why.get(want, 0) + 1
                else:
                    fits += 1
                    wrong = placed_wrong(host, a, b, got, casts)
                if wrong:
                    bad.append("%s and %s on %s: %s" % (a[1], b[1], h, wrong))
    check(not bad and fits and len(allg) > 1, "every pair of %d groups on %d hosts: %d placed, refused: %s%s" % (
        len(allg), len(ts), fits, why, "; ".join([""] + bad[:3])))

    def place(host, picks, scripts=0, do=T.place_groups, of=ts):
        try:
            return do(ts[host], [(of[d], g) for d, g in picks], scripts)
        except T.TemplateError as e:
            return str(e)
    r = place("soma", [("shanoa", "glyphs"), ("shanoa", "magnes")])
    check(isinstance(r, list) and [(p["state"], p["slot"], p["remap"]) for p in r] == [
        (37, 40, {38: 41}), (38, 41, {37: 40})], "Soma with glyphs and Magnes: 2 slots, the remaps point at them")
    r = place("soma", [("shanoa", "glyphs"), ("shanoa", "magnes")], 1, T.place_casts)
    check(r == [{"from": "shanoa", "group": "glyphs", "class": 6, "remap": {37: 41}}],
          "behind a script state: the glyphs ask for Magnes' slot (%s)" % r)
    check(place("soma", [("shanoa", "glyphs")]) == [] and place("soma", [("shanoa", "glyphs")], 0, T.place_casts) == [
        {"from": "shanoa", "group": "glyphs", "class": 6, "remap": {}}], "glyphs without Magnes: no slot, no remap")
    casts = [(n, g) for n, t in ts.items() for g, x in T.groups(t).items() if "casts" in x]
    check(len(casts) == 7 and place("axearmor", casts, 99) == [] and len(place("axearmor", casts, 99, T.place_casts)) == 7,
          "all 7 cast groups on one character with no free slot")
    check("without another character's" in str(place("richter", [("simon", "subweapons")], 0, T.place_casts)),
          "Simon's subweapons on Richter's frame")
    c = copy.deepcopy(ts)   # (all the groups with states start with the same button: only copies without it go together)
    four = [("charlotte", "charge"), ("shanoa", "magnes"), ("maria", "beasts"), ("alucard", "mist")]
    for n, g in four:
        next(x for x in c[n]["groups"] if x["group"] == g)["trigger"].pop("button")
    check(len(place("jonathan", four[:3], 2, of=c)) == 7, "Jonathan: 7 borrows behind 2 script states fit his 9 slots")
    check("6 free script slots" in str(place("jonathan", four[:3], 3, of=c)), "behind 3 script states they don't")
    check("at most 8" in str(place("simon", four, of=c)), "9 borrows are refused")
    check("picked twice" in str(place("simon", casts[:1] * 2)), "a group picked twice")
    check("no group" in str(place("simon", [("soma", "glyphs")])), "a group its template doesn't have")


def header(ts):
    rows = [g["group"] for n in sorted(ts) for g in ts[n].get("groups", [])]
    cur = open(GEN.OUT, encoding="utf-8").read() if os.path.isfile(GEN.OUT) else ""
    check(cur == GEN.render(), "charhost_groups.h matches the templates (gen_charhost_groups.py)")
    n = sum(len(t.get("groups", [])) for t in ts.values())
    check(len(re.findall(r'^    \{"\w+", "\w+", 0x', cur, re.M)) == n and "kNumGroups = %d;" % n in cur,
          "it has all %d groups" % n)
    pairs = {(rows[int(a)], rows[int(b)]) for a, b in re.findall(r"^    \{(\d+), (\d+)\},   // ", cur, re.M)}
    same = [("charge", "guardian"), ("jonathan_uppercut", "julius_uppercut"), ("jonathan_uppercut", "richter_uppercut"),
            ("julius_uppercut", "richter_uppercut"), ("sonic_strike", "guardian_knuckle")]
    check(pairs == {y for x in same for y in (x, x[::-1])}, "its conflicts, both ways round: %s" % sorted(pairs))
    for donor, name, change in (("charlotte", "charge", lambda g: g["trigger"]["from"]["air"].pop()),
                                ("charlotte", "charge", lambda g: g["trigger"].update(ready_unchecked=[])),
                                ("charlotte", "charge", lambda g: g["trigger"].update(cost_item=[15, 2])),
                                ("charlotte", "spells", lambda g: g["casts"]["air_rule"]["not"].pop()),
                                ("shanoa", "magnes", lambda g: g["states"][0]["remap"].clear()),
                                ("soma", "guardian", lambda g: g["trigger"]["souls"][1].update(reset=True)),
                                ("jonathan", "danger_knee", lambda g: g["states"][0].update(state=39)),
                                ("simon", "simon_skills", lambda g: g["trigger"].update(skills={"24": [187]})),
                                ("alucard", "mist", lambda g: g.update(caps="0x10"))):
        c = copy.deepcopy(ts)
        change(next(g for g in c[donor]["groups"] if g["group"] == name))
        check(GEN.render(c) != cur, "a change in %s %s changes the header" % (donor, name))


def breaks(name, g):
    """[(what, change(group))]: the broken copies of one group that the module's code must contradict."""
    tr, out = g.get("trigger", {}), [("a bit its init doesn't set", lambda x: x.update(caps=x.get("caps", 0) | 0x8)),
                                     ("equipment words it doesn't need", lambda x: x.update(rows=[3]))]
    if g["states"]:
        out += [("a wrong motion", lambda x: x["states"][-1]["motions"].append(1)),
                ("a remap nobody asks for", lambda x: x["states"][0]["remap"].update({52: 52}))]
    if any(s["remap"] for s in g["states"]):
        out.append(("a missing remap", lambda x: [s["remap"].clear() for s in x["states"]]))
    if "caps" in g:
        out += [("a missing capability bit", lambda x: x.pop("caps")),
                ("another bit of its init", lambda x: x.update(caps=0x200 if x["caps"] != 0x200 else 0x40))]
    if "casts" in g:
        row = lambda x: x["casts"]["plays"][0]   # noqa: E731
        out += [("a wrong class", lambda x: x["casts"].update({"class": x["casts"]["class"] % 8 + 2})),
                ("a wrong air rule", lambda x: x["casts"].update(air_rule={"not": [7]})),
                ("a wrong index for a motion", lambda x: row(x).update({"not": row(x).get("not", []) + [200]})),
                ("a wrong shot time", lambda x: row(x).update(shot_at=row(x).get("shot_at", 0.0) + 0.05))]
    if "from" in tr:
        one = lambda x: x if isinstance(x, list) else next(iter(x.values()))   # noqa: E731
        out.append(("a missing \"from\" state", lambda x: one(x["trigger"]["from"]).pop()))
    if "skills" in tr:
        one = lambda x: x["trigger"]["skills"]   # noqa: E731
        out += [("a skill it doesn't know", lambda x: one(x).update({30: [1]})),
                ("a skill left out", lambda x: one(x).pop(next(iter(one(x))))),
                ("a wrong motion for a skill", lambda x: one(x)[next(iter(one(x)))].append(1)),
                ("a wrong shot time", lambda x: x["trigger"].update(shot_at=x["trigger"].get("shot_at", 0.0) + 0.05))]
    if "button" in tr:
        out.append(("a wrong button", lambda x: x["trigger"].update(button=0x80)))
    if tr.get("kind") == "press":
        place = next(p for p in T.PLACES if p in tr)
        out += [("a wrong cost item", lambda x: x["trigger"].update(cost_item=[15, 7])),
                ("a wrong target", lambda x: x["trigger"].update({place: 52})),
                ("a wrong extra entry", lambda x: x["trigger"].update(entry_yes=3))]
    if tr.get("kind") == "guardian":
        out += [("a wrong soul", lambda x: x["trigger"]["souls"][0].update(soul=35)),
                ("a wrong reset", lambda x: x["trigger"]["souls"][1].update(reset=True)),
                ("a soul without a pose", lambda x: x["trigger"]["souls"].append(dict(x["trigger"]["souls"][0], soul=50)))]
    if tr.get("kind") == "magnet":
        out += [("a wrong radius", lambda x: x["trigger"].update(radius=32)),
                ("a wrong component", lambda x: x["trigger"].update(component=5))]
    return out


COMMAND_ENTRIES = (89, 265, 267, 268)   # (what OpenHoD's port of the command step 82449A40 leans on: CAST_ROUTER_PLAN.md 8.2)
OWN_283 = ("alucard", "charlotte", "jonathan", "maria")   # (the others' entry 283 is a shared "return 1")
# Where a group follows the title update and the module without it differs: there TryGuardian has no pose for soul 67, and
# soul 47 never resets the state (with the update both do when an attack is asked for but not begun).
WITHOUT_UPDATE = {"soma": ["soma guardian: soul %d at ctrl+308 = %d is (38, 'attack'), the code's %s" % (s, at, x)
                           for s, x in ((47, "(38, False)"), (67, "None")) for at in (2, 3)]}


def router_errors(C, M):
    """What the cast router stands on (CAST_ROUTER_PLAN.md 2.1, 3.1, 3.3, 3.6) and this module's code doesn't keep."""
    errs = ["state %d word %d at 0x%X: in %d words, %d direct calls" % (s, w, f, n, calls)
            for (s, w), (f, n, calls) in C.cast_words(M).items() if (n, calls) != (1, 0)]
    asked, odd = C.asked_states(M)
    moves = C.command_states(M)
    if moves is None or 25 in asked | moves:
        errs.append("state 25 is asked for, or the command moves' list isn't read")
    # (three numbers aren't constants: entry 86's own argument, the base update handing on ctrl+580, and ctrl+356, which
    # entry 89 takes from the command moves' list)
    texts = sorted(re.sub(r"0x[0-9A-F]+", "#", what) for _, what in odd)
    if texts != ["('ld', 356)", "for #: ('ld', 580)", "its argument"] or M.entry(86) not in {f for f, _ in odd}:
        errs.append("states asked for that aren't read: %s" % sorted(odd))
    own = [x[1:] for x in M.body(M.entry(283))] != [("li", "r3, 1"), ("blr", "")]
    if own != (M.key in OWN_283):
        errs.append("entry 283 is %s" % ("its own" if own else "the shared yes"))
    twins = [C.ground_twin(M, m) for m in (75, 73, 239, 240, 222, 223, 8)]
    if twins != [0 if M.key == "julius" else 73] + [0] * 6:
        errs.append("entry 285 of the casts' motions: %s" % twins)
    return errs


def router(C, M, what):
    errs = router_errors(C, M)
    check(not errs, "%s: 23 / 25 only through their vtables, 25 never asked for, entries 283 and 285%s" % (
        what, "; ".join([""] + errs)))


def patched_word(S, M, rva, word):
    img = bytearray(M.img)
    struct.pack_into(">I", img, rva, word)
    return S.Module(M.key, bytes(img))


def updated(ts, mods, C, S):
    """The modules as the game runs them, title update 2 applied; and that router_errors notices a broken one."""
    import tu2image
    from hodlib import charviewer
    for n, P in mods.items():
        path = charviewer._game_path(*charviewer._module_where(P.t))
        if not os.path.isfile(path + "p"):
            continue
        with open(path, "rb") as f, open(path + "p", "rb") as g:
            xex, delta = f.read(), g.read()
        M = S.Module(n, tu2image.patched(xex, delta, P.img))
        check(M.img != P.img, "%s: title update 2 applied, its blocks' hashes are right" % n)
        check(S.state_vtables(M).keys() == S.state_vtables(P).keys() and all(
            M.entry(i) is not None and C.masked(M, M.entry(i)) == C.masked(P, P.entry(i)) for i in (37, 86, 112, 163, 285)),
            "%s: the ctrl vtable at the same place, the same state slots" % n)
        router(C, M, n + " with the title update")
        check(C.own_casts(M)[1] == C.own_casts(P)[1], "%s: it casts the same item classes" % n)
        check(C.own_commands(M) == C.own_commands(P) and all(C.masked(M, M.entry(i)) == C.masked(P, P.entry(i))
                                                             for i in COMMAND_ENTRIES + (C.SKILL_OK,)),
              "%s: the same typed commands and weapon skills" % n)
        gs = T.groups(ts[n])
        errs = C.differences(C.Facts(M, gs, P), gs)
        check(not errs, "%s: its groups match the updated code%s" % (n, "; ".join([""] + errs)))
        if n == "soma":
            bad = bytearray(delta)
            bad[-100] ^= 1
            try:
                tu2image.patched(xex, bytes(bad), P.img)
                got = "taken"
            except tu2image.PatchError as e:
                got = str(e)
            check("hash" in got, "a broken patch file: %s" % got)
    if "soma" not in mods:
        return
    M = mods["soma"]
    f = C.cast_words(M)[25, 0][0]
    spare = next(a for a in range(M.text[0], M.text[1] - 4, 4) if M.word(a) == 0 and M.func_of(a) is None)
    li = next(a for a, m, o in M.ins if m == "li" and o == "r4, 0x18" and any(
        x[1] == "lwz" and ", 0x158(" in x[2] for x in M.ins[M.at[a] - 4:M.at[a] + 5]))
    for rva, word, text, what in ((spare, M.ib + f, "in 2 words", "a second pointer to 25's enter"),
                                  (spare, 0x48000001 | f - spare & 0x3FFFFFC, "1 direct calls", "a direct call of it"),
                                  (li, 0x38800019, "state 25 is asked for", "a setState(25)")):
        errs = router_errors(C, patched_word(S, M, rva, word))
        check(any(text in e for e in errs), "%s is noticed (%s)" % (what, "; ".join(errs)[:120] or "no"))


# The exe's calls of vtable entry 86: four on a player's ctrl, with constants or the number the owner's game sent, and
# two on an enemy module's object (its stand-in 82250B78 and that one's update), where the entry is something else.
EXE_ASKS = {0x82449328: "a room change (32)", 0x82453680: "a ride's end (8)", 0x824626F0: "PAMA, what a copy's owner is in",
            0x82463EF8: "a copy sent back to idle or a fall (1, 8)", 0x82250B78: "an enemy's object", 0x82254F80: "an enemy's object"}


def exe():
    try:
        import groupcode as C
        import ppc
    except ImportError as e:
        print("skip  the exe's code (%s)" % e)
        return
    if not os.path.isfile(ppc.IMAGE):
        print("skip  the exe's code: no dump (%s)" % ppc.IMAGE)
        return
    asks, reads = C.exe_sites(ppc)
    check(asks == set(EXE_ASKS), "the exe asks for a state in %s" % ", ".join("%X" % x for x in sorted(asks)))
    check(not reads, "it reads no state slot of a ctrl%s" % "".join(" %X" % x for x in sorted(reads)))
    n = len(C.exe_sites(ppc, range(4))[1])
    check(n > 500, "(it reads a ctrl's vtable in %d places)" % n)


def modules(ts, part):
    """part: a template's name (its own module), or "across": what the modules have in common."""
    try:
        import capstone   # noqa: F401
        import groupcode as C
        import scan_charview as S
        from hodlib import charviewer
    except ImportError as e:
        print("skip  the modules' code (%s)" % e)
        return
    mods = {}
    for n in ts if part == "across" else [part]:
        _, img, why = charviewer.module_image(n)
        if img is None:
            print("skip  %s's code: %s" % (n, why))
        else:
            mods[n] = S.Module(n)
    if not mods:
        return
    if part == "across":
        shared(ts, mods, C)
        return
    module(ts, part, mods[part], C)
    updated(ts, mods, C, S)


def shared(ts, mods, C):
    code = {n: C.entry112(M) for n, M in mods.items()}
    first = code[next(iter(code))]
    odd = [n for n, c in code.items() if c != first]
    check(not odd and len(first) == 86, "entry 112 is the same %d instructions in %d modules%s" % (
        len(first), len(code), " but " + ", ".join(odd) if odd else ""))
    own = {n: C.own_casts(M)[1] for n, M in mods.items()}
    for n, t in ts.items():
        for name, g in T.groups(t).items():
            if "not_on" in g.get("casts", {}):
                same = sorted(m for m, x in own.items() if g["casts"]["class"] in x and m != n)
                check(same == [m for m in g["casts"]["not_on"] if m in mods],
                      "%s: the other frames that cast class %d themselves: %s" % (name, g["casts"]["class"], ", ".join(same)))
    cmd = {n: [M.entry(e) and C.masked(M, M.entry(e)) for e in COMMAND_ENTRIES] for n, M in mods.items()}
    first = cmd[next(iter(cmd))]
    odd = [n for n, c in cmd.items() if c != first or None in c]
    check(not odd, "ctrl entries 89, 265, 267, 268 are the same code in %d modules%s" % (len(cmd), " but " + ", ".join(odd) if odd else ""))


def module(ts, n, M, C):
    router(C, M, n)
    got = C.own_commands(M)
    want = [{k: c[k] for k in ("state", "kind", "input", "art") if k in c} for c in T.commands(ts[n])]
    check(got == want, "%s: its init sets up %d typed commands%s" % (n, len(want), "" if got == want else ": %s" % got))
    gs = T.groups(ts[n])
    if not gs:
        return
    facts = C.Facts(M, gs)
    errs = C.differences(facts, gs)
    known = WITHOUT_UPDATE.get(n, [])
    check(errs == known, "%s: %s match the module's code%s%s" % (
        n, ", ".join(gs), " but for %d answers of the title update" % len(known) if known else "",
        "; ".join([""] + [e for e in errs if e not in known])))
    for name, g in gs.items():
        for what, change in breaks(name, g):
            c = copy.deepcopy(gs)
            change(c[name])
            got = [e for e in C.differences(facts, c) if e not in errs]
            check(bool(got), "%s %s: %s is noticed (%s)" % (n, name, what, (got or ["no"])[0][:110]))


def data(ts):
    schema(ts)
    errs = across(ts)
    check(not errs, "every group name is used once and every conflict exists%s" % "; ".join([""] + errs))
    for change, what in ((lambda g: g.update(conflicts=["guardians"]), "a conflict with no group"),
                         (lambda g: g.update(group="souls"), "a name used twice")):
        c = copy.deepcopy(ts)
        change(c["charlotte"]["groups"][1])
        check(across(c) != [], "%s is noticed" % what)
    rows = borrow_rows()
    check(len(rows) == 12 * 53, "charhost_borrow.h read: %d states" % len(rows))
    errs = borrowable(ts, rows)
    check(not errs, "every group state can be borrowed%s" % "; ".join([""] + errs))
    c = copy.deepcopy(ts)   # (Richter's item crash, state 38, uses ctrl+842: why it isn't offered)
    for n in ("richter", "simon"):
        c[n]["groups"] = [{"group": "x", "title": "x", "states": [{"state": 38, "motions": []}], "tag": "code"}]
    errs = borrowable(c, rows)
    check(len(errs) == 2 and "uses ctrl+0x34A" in errs[0] and "no object" in errs[1],
          "a private ctrl field and a state nobody builds are refused (%s)" % "; ".join(errs))
    slots(ts)
    header(ts)


def main(argv):
    ts = {n: T.load(n) for n in T.names()}
    parts = ["data", "exe", "across"] + list(ts)
    if not argv:   # (each part a process of its own; the output in the parts' order)
        run = lambda p: subprocess.run([sys.executable, "-I", os.path.abspath(__file__), p], capture_output=True, text=True)   # noqa: E731
        with ThreadPoolExecutor(min(8, os.cpu_count() or 1)) as pool:
            got = list(pool.map(run, parts))
        for p, r in zip(parts, got):
            print("== %s\n%s%s" % (p, r.stdout, r.stderr))
        bad = [p for p, r in zip(parts, got) if r.returncode]
        print("all parts passed" if not bad else "FAILED: %s" % ", ".join(bad))
        return 1 if bad else 0
    for p in argv:
        if p not in parts:
            raise SystemExit("parts: %s" % ", ".join(parts))
        {"data": lambda: data(ts), "exe": exe}.get(p, lambda: modules(ts, p))()
    print("\n%s" % ("all passed" if not FAILS else "%d FAILED" % len(FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
