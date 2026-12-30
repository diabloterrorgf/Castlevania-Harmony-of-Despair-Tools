"""Mechanics from other characters in the character builder (mechanics.py, T-charmods-mix-mechanics option 1).

  .venv/Scripts/python.exe -I tools/charhost/test_mechanics.py             everything: the parts below side by side
  .venv/Scripts/python.exe -I tools/charhost/test_mechanics.py PART ...    rules, game (its tables, unchanged characters),
                                                                           or a frame's name (its builds)
Always: which groups each frame offers, every refusal (through charbuild.check), slots and borrows counted together with the
moves, the host entry against behaviourmod's check, a mod's needs_features, and parts without mechanics left as they were.
The groups that cast (CAST_ROUTER_PLAN.md 8.1 step 5): each on every frame that offers it, their items, slots, growth list
and motions, refusals, and the OpenHoD feature "char-casts". The typed ones (weapon skills, martial arts: 8.2) likewise. A worktree without the game: HOD_TEST_EXE=<harmonyrecomp.exe>.
With the development checkout's game (recomps/gamefiles; skipped cleanly without it): every offered group built on every
frame that offers it and read back as the Mod Loader reads it, the guardian souls and shields against the game's tables, and
a character without mechanics built the same with and without the empty key.
"""
import hashlib
import io
import json
import os
import struct
import subprocess
import sys
import zipfile
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from charhost import charbuild as CB  # noqa: E402
from charhost import mechanics as ME  # noqa: E402
from charhost import template as T  # noqa: E402
from hodlib import behaviourmod, hodmod, hodmod2, identity, itemslots  # noqa: E402
from hodlib import gamefiles  # noqa: E402

EXE = os.environ.get("HOD_TEST_EXE") or gamefiles.EXE
UU = ["11111111-2222-4333-8444-5555555555%02d" % i for i in (1, 2, 3)]
FAILS = []
NO_RB = ("simon", "soma", "yoko", "fuma", "axearmor")   # (the frames without an RB action of their own)
# The arts typed like one the frame keeps (Maria's own is a script slot of hers, so gone: she can take Jonathan's)
UPPERCUTS = [("jonathan", "jonathan_uppercut"), ("julius", "julius_uppercut"), ("richter", "richter_uppercut")]
TYPED_LIKE = {"jonathan": UPPERCUTS + [("maria", "guardian_knuckle")], "julius": UPPERCUTS,
              "axearmor": UPPERCUTS + [("maria", "guardian_knuckle"), ("jonathan", "danger_knee"), ("jonathan", "sonic_strike"),
                                       ("jonathan", "forward_roll"), ("julius", "omnia_vanitas")],   # (no art hits there)
              "richter": UPPERCUTS + [("maria", "guardian_knuckle"), ("jonathan", "sonic_strike")]}
WHIP = {"native": {"from": "simon", "state": 23}, "trigger": "up-x"}


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def off_for(frame, *picks):
    """The frame's own groups the picks need off."""
    return sorted({g for c in ME.catalog(frame) if (c["from"], c["group"]) in picks for g in c["turns_off"]})


def parts(frame, *picks, **kw):
    """picks: (from, group) or a whole entry."""
    ms = [p if isinstance(p, dict) else {"from": p[0], "group": p[1]} for p in picks]
    p = {"schema": CB.SCHEMA, "name": "Mixed", "frame": frame, "uuids": list(UU),
         "native_off": off_for(frame, *((m.get("from"), m.get("group")) for m in ms if isinstance(m, dict)))}
    if picks:
        p["mechanics"] = ms
    p.update(kw)
    return p


def refused(p, has, what):
    try:
        CB.check(p)
    except CB.BuildError as e:
        check(has in str(e), "refused: %s (%s)" % (what, e))
        return
    check(False, "refused: %s (it was taken)" % what)


def graph(n, button, slug="made"):
    """A move of your own with n nodes (n script slots) that starts on a button."""
    names = ["n%d" % i for i in range(n)]
    return {"custom": {"id": slug, "name": "Made", "model": {
        "nodes": [{"name": x, "length": 0.4, "tracks": {"anim": [{"at": 0, "len": 0.4, "motion": x}]}} for x in names],
        "edges": [{"from": "*", "to": "n0", "on": {"button": button}}] +
                 [{"from": a, "to": b, "on": {"button": "b"}, "window": [0.1, 0.3]} for a, b in zip(names, names[1:])]}}}


def test_offers():
    print("-- what each frame offers")
    every = {(d, g) for d in T.names() for g in T.groups(T.load(d))}
    routed = {(d, g) for d, g in every if "casts" in T.groups(T.load(d))[g]}
    typed = {(d, g) for d, g in every if T.groups(T.load(d))[g].get("trigger", {}).get("kind") == "command"}
    check(len(typed) == 11 and all("Y" in ME.TEXT[x][1] or "attack button" in ME.TEXT[x][1] for x in typed),
          "eleven typed groups, each says its input")
    check(set(ME.TEXT) == every and len(routed) == 7 and set(ME.CASTS) == routed, "every group has its text, the seven "
          "that cast their items: %s" % ", ".join(sorted(g for _d, g in ME.TEXT)))
    for f in CB.CHARACTERS:
        got = {(c["from"], c["group"]) for c in ME.catalog(f)}
        want = {(d, g) for d, g in ME.TEXT if d != f and not (g in ME.FRAME_PRESS and f not in NO_RB + ("shanoa",)) and
                f not in T.groups(T.load(d))[g].get("casts", {}).get("not_on", ()) and (d, g) not in TYPED_LIKE.get(f, ())}
        check(got == want, "%s: %s" % (f, ", ".join(sorted(g for _d, g in got))))
        check(all(c["kind"] == ("cast" if (c["from"], c["group"]) in routed else "command" if (c["from"], c["group"]) in typed else
                                "button") for c in ME.catalog(f)),
              "%s: each offer's kind" % f)
        for c in ME.catalog(f):
            CB.check(parts(f, (c["from"], c["group"])))   # (raises: not taken)
        for d, g in sorted(every - got):
            has = "own" if d == f else "isn't needed" if (d, g) in routed else "hits nothing on" if (d, g) in typed and f == "axearmor" else "is typed like" if (d, g) in typed else \
                "doesn't work"
            refused(parts(f, (d, g)), has, "%s %s on %s" % (d, g, f))
    own = {f: [n for n, _how in ME.own_actions(T.load(f))] for f in CB.CHARACTERS}
    check(own == {"simon": [], "soma": ["guardian"], "yoko": [], "fuma": [], "axearmor": [], "maria": ["beast"],
                  "charlotte": ["spell_charge"], "shanoa": ["magnes"], "julius": ["whip_alt"], "jonathan": ["mp_skill"],
                  "alucard": ["mist"], "richter": ["item_crash"]}, "each frame's own RB action")
    shown = json.dumps([ME.catalog(f) for f in CB.CHARACTERS]).lower()
    check(not [w for w in ("ctrl", "0x1", "borrow", "router", "capab") if w in shown], "the page's text has no engine terms")
    check([f["mechanics"] for f in CB.frames()] == [ME.catalog(f) for f in CB.CHARACTERS], "the frames list carries them")


def test_refusals():
    print("-- refusals")
    mag, mist, shield, guard = ("shanoa", "magnes"), ("alucard", "mist"), ("alucard", "shield"), ("soma", "guardian")
    for f in CB.CHARACTERS:
        for d, g in ((c["from"], c["group"]) for c in ME.catalog(f) if c["turns_off"]):
            if f == "soma":   # (by itself: characters made before his guardian souls worked don't list them)
                check(CB.check(parts(f, (d, g), native_off=[]))["native_off"] == ["guardian"], "%s on soma turns the guardians off" % g)
                continue
            refused(parts(f, (d, g), native_off=[]), "turn that off in the Frame part", "%s on %s with its own RB action on" % (
                g, f))
    refused(parts("simon", mag, mist), "both use RB", "two mechanics on RB")
    refused(parts("simon", ("charlotte", "charge"), guard), "both use RB", "the charge and the guardians")
    refused(parts("simon", mag, mag), "picked twice", "one mechanic twice")
    refused(parts("simon", ("shanoa", "mist")), "has no mechanic", "another character's group")
    refused(parts("simon", ("dracula", "mist")), "has no mechanic", "an unknown character")
    refused(parts("simon", mechanics={"from": "shanoa"}), "mechanics: a list", "no list")
    refused(parts("simon", mechanics=["magnes"]), "mechanics[0]", "a bare name")
    refused(parts("simon", mechanics=[{"from": ["shanoa"], "group": "magnes"}]), "mechanics[0]", "a character that is no text")
    refused(parts("simon", dict(zip(("from", "group"), mag), slot=1)), "mechanics[0]", "an unknown key")
    refused(parts("simon", dict(zip(("from", "group"), mag), anims={"251": 1})), "anims", "a motion it doesn't play")
    refused(parts("simon", dict(zip(("from", "group"), mag), anims={"250": 300})), "anims", "an animation past 254")
    refused(parts("simon", dict(zip(("from", "group"), shield), anims={"250": 1})), "anims", "an animation for a group with none")
    refused(parts("simon", mag, moves=[{"id": "uppercut", "trigger": "rb"}]), "the move uppercut both use RB", "a library move on RB")
    refused(parts("simon", mag, moves=[{"native": {"from": "yoko", "state": 23}, "trigger": "rb"}]), "Staff attack (Yoko) both",
            "a native move on RB")
    refused(parts("simon", mag, moves=[graph(1, "rb")]), "the move Made both", "a move of your own on RB")
    for pick, slot, name in ((guard, 12, "special"), (shield, 1, "of the left hand")):
        refused(parts("simon", pick, record={"fixed": [slot]}), "slot %s" % name, "%s with its slot fixed" % pick[1])
        c = CB.check(parts("simon", pick, record={"fixed": [13]}))
        check(c["record"] == {"fixed": [13]}, "%s with another slot fixed" % pick[1])
    c = CB.check(parts("simon", shield, moves=[{"id": "uppercut", "trigger": "rb"}]))
    check(len(c["moves"]) == 1, "the shield guard leaves RB free")
    c = CB.check(parts("simon", mag, shield))
    check([m["group"] for m in c["mechanics"]] == ["magnes", "shield"], "one on RB and the shield guard together")


def test_limits():
    print("-- slots and borrowed states, counted with the moves")
    charge = ("charlotte", "charge")   # (3 states)
    n4 = [{"native": {"from": d, "state": 23}, "trigger": "up-x"} for d in ("simon",)]
    check(len(CB.check(parts("jonathan", charge, moves=[graph(6, "x")]))["mechanics"]) == 1, "Jonathan: 6 + 3 of his 9 slots")
    refused(parts("jonathan", charge, moves=[graph(7, "x")]), "the moves need 7 script slots and the mechanics 3", "7 + 3 slots")
    refused(parts("jonathan", charge, moves=[graph(6, "y")] + n4), "need 7 script slots", "6 + a native move + 3 slots")
    check(CB.check(parts("jonathan", ("alucard", "shield"), moves=[graph(9, "x")]))["mechanics"], "the shield guard takes none")
    cap = behaviourmod.MAX_BORROWS
    check(cap == 16, "the engine takes as many borrowed states as a host has slots")
    real = behaviourmod.MAX_BORROWS
    behaviourmod.MAX_BORROWS = 3   # (four native moves and one group on RB never reach it)
    try:
        refused(parts("simon", charge, moves=n4), "borrow at most 3", "a native move and 3 states, with a limit of 3")
        check(CB.check(parts("simon", charge))["mechanics"], "3 states alone fit it")
    finally:
        behaviourmod.MAX_BORROWS = real


def test_entry():
    print("-- the host entry")
    for f in CB.CHARACTERS:
        t = T.load(f)
        bad = []
        for c in ME.catalog(f):
            mech, bo = ME.host_entry([{"from": c["from"], "group": c["group"], "anims": {}}], f)
            whip = {"name": "whip", "from": "yoko", "state": 23, "fields": {"0x260": 0}}
            try:
                behaviourmod.check_mechanics(mech, t, behaviourmod.check_borrow([whip] + bo, t, f))
            except behaviourmod.BehaviourError as e:
                bad.append(str(e))
            if len(bo) != c["slots"]:
                bad.append("%s: %d borrows" % (c["group"], len(bo)))
        check(not bad, "%s: every offered mechanic passes the Mod Loader's check beside a native move%s" % (f, "; ".join([""] + bad)))
    mech, bo = ME.host_entry([{"from": "shanoa", "group": "magnes"}, {"from": "alucard", "group": "shield"}], "soma")
    check(mech == [{"from": "shanoa", "group": "magnes"}, {"from": "alucard", "group": "shield"}] and bo == [
        {"name": "mech-shanoa-37", "from": "shanoa", "state": 37, "remap": {"38": "mech-shanoa-38"}},
        {"name": "mech-shanoa-38", "from": "shanoa", "state": 38, "remap": {"37": "mech-shanoa-37"}}], "Magnes and the shield guard")
    print("-- motions")
    m = [{"from": "shanoa", "group": "magnes", "anims": {"250": 5}}]
    rows, notes = ME.motions(m, {32: 9, 0: 0, 73: 2}, {73: [4, "picked"]})
    check(rows == {73: [4, "picked"], 250: [5, "picked"], 32: [9, "same"]} and not notes, "a pick, the body's own, a native move's kept")
    rows, notes = ME.motions([dict(m[0], anims={})], {240: 7, 0: 0})
    check(rows == {250: [7, "stand-in"], 32: [0, "stand-in"]} and len(notes) == 2, "stand-ins, noted")
    check(ME.motions(m, {}, {250: [5, "same"], 32: [1, "picked"]})[0] == {250: [5, "picked"], 32: [1, "picked"]}, "the same motion")
    try:
        ME.motions(m, {}, {250: [6, "picked"]})
        check(False, "two picks for one motion are refused")
    except ME.MechError as e:
        check("picked twice" in str(e), "two picks for one motion are refused (%s)" % e)
    print("-- slots and items of the guardian souls and the shield guard")
    si = T.load("simon")
    g, s = [{"from": "soma", "group": "guardian"}], [{"from": "alucard", "group": "shield"}]
    check(ME.record(None, g, si) == {"fixed": [0, 1, 13]} and ME.record(None, s, si) == {"fixed": [0, 12, 13]} and
          ME.record(None, m, si) is None and ME.record({"fixed": [0]}, g, si) == {"fixed": [0]} and
          ME.record(None, s, T.load("shanoa")) is None, "the slot they need is free, the others as they were")
    _s, keys, _n = CB.record_keys(ME.record(None, g, si), si)
    check(keys == {"fixed_slots": ["main_hand", "off_hand", "enchanted"]}, "Simon's record: the Special slot is free (%r)" % keys)
    eq = ME.equips(None, g)
    check(eq["like"] is True and len(eq["items"]) == 16 and all(CB.official_item(x) == "soul" for x in eq["items"]),
          "no equipment choice: like the frame, plus the guardian souls")
    u = "3f2a1c6e-6a1b-4c1d-9e2f-0a1b2c3d4e5f"
    eq = ME.equips({"like": False, "kinds": ["glyph"], "items": [1551, u]}, s)
    check(eq["like"] is False and eq["items"] == list(range(143, 156)) + [1551, u], "a choice of its own keeps its items")
    both = {"like": True, "kinds": ["soul"], "items": []}
    check(ME.equips(both, g) is both and ME.equips(None, m) is None, "nothing to add: unchanged")


def test_casts():
    print("-- the groups that cast")
    for (d, g), (k, idx) in sorted(ME.CASTS.items()):
        grp = T.groups(T.load(d))[g]
        check(itemslots.KINDS[k].cast == grp["casts"]["class"] and len(set(idx)) == len(idx) and
              set(idx) <= set(range(itemslots.KINDS[k].official)), "%s %s: class %d is the %s kind's; %d of its %d items"
              % (d, g, grp["casts"]["class"], k, len(idx), itemslots.KINDS[k].official))
    check(10 not in ME.CASTS[("simon", "subweapons")][1] and 4 not in ME.CASTS[("shanoa", "glyphs")][1] and
          3 not in ME.CASTS[("maria", "skills")][1] and len(ME.CASTS[("soma", "souls")][1]) == 60,
          "not the Wrecking Ball, Magnes or Xuan Wu; 60 bullet souls")
    check(not [k for k, _i in ME.CASTS.values() if k == "martial"], "no martial arts (class 0) among the castable items")
    offered = 0
    for f in CB.CHARACTERS:
        bad, t = [], T.load(f)
        for c in ME.catalog(f):
            if c["kind"] != "cast":
                continue
            offered += 1
            w = c["group"]
            try:
                got = CB.check(parts(f, (c["from"], c["group"])))
            except CB.BuildError as e:
                bad.append("%s: %s" % (w, e))
                continue
            mech, bo = ME.host_entry(got["mechanics"], f)
            if bo or c["slots"] or c["rb"] or c["turns_off"]:
                bad.append("%s takes a slot, a borrow or RB" % w)
            try:
                behaviourmod.check_mechanics(mech, t, [])
            except behaviourmod.BehaviourError as e:
                bad.append("%s: the Mod Loader's check: %s" % (w, e))
            if ME.features(got["mechanics"]) != ["char-casts", "char-mechanics"]:
                bad.append("%s: features %s" % (w, ME.features(got["mechanics"])))
            k, idx = ME.CASTS[(c["from"], c["group"])]
            eq = ME.equips(None, got["mechanics"])
            if not (eq and eq["like"] and set(eq["items"]) == {itemslots.KINDS[k].base + i for i in idx}) or c["items"] != len(idx):
                bad.append("%s: equips" % w)
            rec = ME.record(None, got["mechanics"], t)
            if set((rec or CB.record_stock(t))["fixed"]) & set(ME.CAST_SLOTS):
                bad.append("%s: a skill slot stays fixed" % w)
            if sorted(p["motion"] for p in c["plays"]) != c["motions"] or not all(p["for"] for p in c["plays"]):
                bad.append("%s: plays %r" % (w, c["plays"]))
        check(not bad, "%s: every cast group it offers is taken: no slot, no borrow, its items, the skill slots free, "
                       "its motions%s" % (f, "; ".join([""] + bad)))
    check(offered == 7 * 11 - 4, "each cast group on all other frames, subweapons not on the four that throw their own "
                                 "(%d)" % offered)
    ax = T.load("axearmor")
    souls = [{"from": "soma", "group": "souls"}]
    check(ME.record(None, souls, ax) == {"fixed": [0, 1, 2, 3, 4, 5, 6, 7, 12, 13, 14]} and
          CB.record_keys(ME.record(None, souls, ax), ax)[1]["fixed_slots"] == [
              "main_hand", "off_hand", "head", "body", "arms", "feet", "accessory_1", "accessory_2", "special", "enchanted",
              "item"], "Axe Armor: its skill slots open with a cast group")
    print("-- refusals")
    refused(parts("simon", ("soma", "souls"), record={"fixed": [9]}), "slot skill 2", "souls with a skill slot fixed")
    for f in ("jonathan", "julius", "richter", "fuma"):
        refused(parts(f, ("simon", "subweapons")), "isn't needed", "Simon's subweapons on %s's frame" % f)
    refused(parts("simon", ("soma", "souls"), ("soma", "souls")), "picked twice", "a cast group twice")
    refused(parts("simon", dict(zip(("from", "group"), ("soma", "souls")), anims={"241": 1})), "anims",
            "an animation for a motion souls don't play")
    many = [(d, g) for d, g in sorted(ME.CASTS) if d != "simon"] + [("shanoa", "magnes"), ("alucard", "shield")]
    check(len(CB.check(parts("simon", *many))["mechanics"]) == 8, "six cast groups, Magnes and the shield guard on Simon")
    refused(parts("simon", *(many + [("alucard", "mist")])), "both use RB", "two groups on one button")
    print("-- motions")
    dm, so = [{"from": "alucard", "group": "dark_magic"}], [{"from": "soma", "group": "souls"}]
    rows = {8: [1, "picked"], 239: [2, "same"]}
    check(ME.cast_motions(dm, rows, {1: 0.2, 2: 0.5}) == [], "every motion has an animation, Hellfire's long enough")
    for r, sec, has, what in (({8: [1, "stand-in"], 239: [2, "same"]}, {2: 0.5}, "motion 8 (all but Hellfire)", "a stand-in"),
                              ({239: [2, "same"]}, {2: 0.5}, "motion 8", "no row"),
                              (rows, {1: 0.2, 2: 0.3}, "Hellfire needs at least 0.4 s", "Hellfire too short"),
                              (rows, {1: 0.2, 2: 0.35}, "plays animation 2 (a2), 0.350 s long: Hellfire needs at least 0.4 s",
                               "Hellfire's shot leaves in the frame the animation ends in (0.3333 s, 0.35 s)"),
                              ({223: [3, "same"], 239: [4, "picked"], 240: [5, "same"]}, {3: 0.01, 4: 0.5, 5: 0.15},
                               "motion 240 plays animation 5, 0.150 s long: all but Cave Troll, Merman need at least 0.25",
                               "a soul's air cast too short")):
        try:
            ME.cast_motions(so if 223 in r else dm, r, sec, ["a%d" % i for i in range(3)])
            check(False, "refused: %s" % what)
        except ME.MechError as e:
            check(has in str(e), "refused: %s (%s)" % (what, e))
    n = ME.cast_motions(dm, rows, None)
    check(ME.cast_motions(dm, rows, {1: 0.2, 2: 0.4}) == [], "0.4 s is enough for it")
    check(len(n) == 1 and "0.4 s" in n[0], "a body whose lengths aren't known: noted (%s)" % n)
    print("-- the growth list")
    si, ax, ja = T.load("simon"), T.load("axearmor"), T.load("jonathan")
    rec, n = ME.growth(None, dm, si)
    check(rec == {"growth": {"by": "owned", "items": [1851, 1852, 1853, 1854, 1855]}} and "and so does the weapon" in n[0],
          "Simon with dark magic: its list is the dark magic, by copies owned (%s)" % n)
    rec, n = ME.growth({"fixed": [0]}, so, ja)
    k, idx = ME.CASTS[("soma", "souls")]
    first = [itemslots.KINDS[k].base + i for i in idx][:12]
    check(rec == {"fixed": [0], "growth": {"by": "owned", "items": first}} and "first 12 of the %d" % len(idx) in n[0]
          and "so does the weapon" in n[0], "Jonathan with souls: the first 12 he casts, never an empty list (%s)" % n)
    rec, n = ME.growth(None, so, ax)
    check(rec == {"growth": {"by": "none", "items": []}} and "no room" in n[0], "Axe Armor: no room, an empty list")
    own = {"growth": {"by": "owned", "items": [1652]}}
    check(ME.growth(own, so, si)[0] is own and ME.growth(None, [{"from": "shanoa", "group": "glyphs"}], si) == (None, []),
          "the author's own list is kept; glyphs don't grow with it")
    sm = T.load("soma")
    rec, n = ME.growth(None, dm + [{"from": "charlotte", "group": "spells"}], sm)
    check(rec["growth"] == CB.record_stock(sm)["growth"] and "is kept" in n[0],
          "Soma with dark magic and spells: his own 50 souls kept as they are (%s)" % n)
    ch = T.load("charlotte")
    rec, n = ME.growth(None, so, ch)
    check(rec["growth"] == CB.record_stock(ch)["growth"] and "is kept" in n[0],
          "Charlotte with souls: her 22 spells kept, the weapon grows as before (%s)" % n)
    for f in sorted(ME._names()):
        t = T.load(f)
        for m in (so, dm):
            g = ME.growth(None, m, t)[0]
            g = g and g["growth"]
            if g and CB.record_stock(t)["growth"]["items"] and (not g["items"] or g["by"] == "mastery"):
                check(False, "%s with %s: the list must not be emptied nor stay by mastery (%s)" % (f, m, g))


def test_typed():
    print("-- weapon skills and martial arts")
    upper, skills = ("jonathan", "jonathan_uppercut"), ("alucard", "alucard_skills")
    c = CB.check(parts("shanoa", upper, skills, native_off=[]))
    check(len(c["mechanics"]) == 2 and ME.features(c["mechanics"]) == ["char-arts", "char-mechanics"],
          "Shanoa with an Uppercut and Alucard's weapon skills; her own RB action stays on")
    base = itemslots.KINDS["martial"].base
    eq = ME.equips(None, c["mechanics"])
    check(eq == {"like": True, "kinds": [], "items": [base]}, "the art is in its equips, the skills add nothing (%s)" % eq)
    eq = ME.equips(None, [{"from": "julius", "group": "omnia_vanitas"}, {"from": "maria", "group": "guardian_knuckle"}])
    check(eq["items"] == [base + 3, base + 7], "Omnia Vanitas is art 7, Guardian Knuckle 3")
    both = {"like": True, "kinds": ["martial"], "items": []}
    check(ME.equips(both, c["mechanics"]) is both, "every martial art allowed already: unchanged")
    check(ME.record(None, c["mechanics"], T.load("shanoa")) is None and ME.growth(None, c["mechanics"], T.load("shanoa")) == (None, []),
          "no slot and no growth list of theirs")
    refused(parts("simon", upper, ("richter", "richter_uppercut")), "Uppercut (Jonathan) and Uppercut (Richter) are typed the same",
            "two Uppercuts")
    refused(parts("simon", ("maria", "guardian_knuckle"), ("jonathan", "sonic_strike")), "are typed the same",
            "Sonic Strike and Guardian Knuckle")
    refused(parts("simon", dict(zip(("from", "group"), upper), anims={"34": 1})), "anims", "a motion the Uppercut doesn't play")
    many = [("jonathan", g) for g in ("jonathan_uppercut", "danger_knee", "sonic_strike", "forward_roll")] + [
        ("julius", "omnia_vanitas"), ("soma", "soma_skills"), skills]
    check(len(CB.check(parts("shanoa", *many))["mechanics"]) == 7, "five arts and two characters' weapon skills on Shanoa")
    refused(parts("shanoa", *(many + [("alucard", "mist")])), "at most 8", "and the mist: 9 borrowed states")
    refused(parts("jonathan", ("julius", "omnia_vanitas"), moves=[graph(9, "x")]), "script slots", "no slot left for an art")
    check("On the ground only" in str([x["limit"] for x in ME.catalog("shanoa") if x["group"] == "danger_knee"]) and
          "On the ground only" in str([x["limit"] for x in ME.catalog("richter") if x["group"] == "danger_knee"]),
          "on the ground only, on Richter's frame too")
    one = [{"from": "simon", "group": "simon_skills"}]
    check(ME.plays("simon", "simon_skills") == [{"motion": 187, "for": "all", "min": 0.25}] and not ME.plays(*skills),
          "Simon's skill leaves late: its animation has a shortest length")
    for rows, has in (({187: [1, "stand-in"]}, "motion 187"), ({187: [1, "picked"]}, "at least 0.25")):
        try:
            ME.cast_motions(one, rows, {1: 0.1})
            check(False, "refused: %s" % has)
        except ME.MechError as e:
            check(has in str(e), "refused: %s" % e)
    print("-- arts that hit with the body's animation")
    rows = {33: [11, "same"], 121: [26, "same"]}
    n = ME.strike_notes(c["mechanics"], rows, {15: 5, 50: 2})
    check(len(n) == 1 and "Uppercut (Jonathan) hits nothing: animation 11 (motion 33)" in n[0] and "15, 50" in n[0], "no box: %s" % n)
    check(ME.strike_notes(c["mechanics"], {33: [15, "picked"]}, {15: 5}) == [] and ME.strike_notes(c["mechanics"], rows) == [],
          "an animation with a box, and a body that isn't known: no note")
    check(ME.strike_notes([{"from": "jonathan", "group": "sonic_strike"}], {224: [1, "same"], 226: [2, "same"]}, {}) == [],
          "Sonic Strike makes its own box")
    n = ME.notes(c["mechanics"], "shanoa")
    check(any("weapon in the hand" in x for x in n) and any(x.startswith("Uppercut (Jonathan)") and "save must own" in x for x in n),
          "the notes: %s" % n)


def test_feature():
    print("-- the OpenHoD feature")
    check(behaviourmod.MECHANICS_FEATURE == "char-mechanics", "its name")
    host_h = os.path.join(REPO, "recomps", "hodfork", "HarmonyRecomp-mixmech", "src", "hod", "host.h")
    if os.path.isfile(host_h):
        sys.path.insert(0, os.path.join(TOOLS, "recompfork"))
        import write_stamp
        check(behaviourmod.MECHANICS_FEATURE in write_stamp.features(os.path.join(os.path.dirname(host_h), "..", "..")),
              "the fork branch's kFeatures has it")
    check(behaviourmod.ARTS_FEATURE == hodmod2.ARTS == "char-arts", "the command step's: char-arts")
    check(behaviourmod.CASTS_FEATURE == hodmod2.CASTS == "char-casts", "the cast router's: char-casts")
    host_h = os.path.join(REPO, "recomps", "hodfork", "HarmonyRecomp-sdk", "src", "hod", "host.h")
    if not os.path.isfile(host_h):   # (a worktree: the checkout's fork folder, two levels up)
        host_h = os.path.join(REPO, "..", "HarmonyRecomp-sdk", "src", "hod", "host.h")
    if os.path.isfile(host_h):
        sys.path.insert(0, os.path.join(TOOLS, "recompfork"))
        import write_stamp
        check(behaviourmod.CASTS_FEATURE in write_stamp.features(os.path.join(os.path.dirname(host_h), "..", "..")),
              "the fork's sdk branch lists char-casts")
    from hodlib import enemyproxy
    real = enemyproxy.fork_host, enemyproxy.fork_has_feature
    try:
        enemyproxy.fork_has_feature = lambda exe, f: False
        for fork, feats, want in ((False, None, "isn't OpenHoD"), (False, ["char-mechanics"], "isn't OpenHoD"),
                                  (True, ["char-mechanics"], "newer OpenHoD"), (True, None, "")):
            enemyproxy.fork_host = lambda exe, fork=fork: fork
            got = CB._lacks({"exe": EXE}, feats)
            check(bool(got) == bool(want) and want in "".join(got), "the Builder's note: OpenHoD %s, %s: %s" % (fork, feats, got))
    finally:
        enemyproxy.fork_host, enemyproxy.fork_has_feature = real
    check(CB._lacks({}, None) == [], "no game chosen: no note")


def members(data):
    z = zipfile.ZipFile(io.BytesIO(data))
    return {n: z.read(n) for n in z.namelist()}


def cast_picks(c, read, body="soma"):
    """A cast group's anims for a body: the longest animation for each motion the body lacks or plays too short."""
    have, sec = CB.motion_table(body, read), CB.anim_seconds(body, read)
    longest = max(sec, key=lambda a: (sec[a], -a))
    mins = {p["motion"]: p["min"] or 0 for p in c["plays"]}
    return {str(x): longest for x in c["motions"] if x not in have or sec.get(have[x], 0) < mins.get(x, 0)}


def test_builds(read, frame):
    print("-- every offered mechanic built on %s" % frame)
    for f in [frame]:
        bad, t = [], T.load(f)
        for c in ME.catalog(f):
            cast, typed = c["kind"] == "cast", c["kind"] == "command"
            pick = dict(zip(("from", "group"), (c["from"], c["group"])), **({"anims": cast_picks(c, read)} if c["plays"] else {}))
            try:
                data, m, notes = CB.make(parts(f, pick, body={"from": "soma"}), read)
                patch = hodmod.Patch(data)
            except (CB.BuildError, hodmod.PatchError, ValueError) as e:
                bad.append("%s: %s" % (c["group"], e))
                continue
            host = patch.m["behaviour"]["characters"]["mixed"]
            files = members(data)
            mo = json.loads(files.get("files/behaviour/mixed/motions.json", b"{}"))
            shown = {r["action"] for r in mo.values()}
            have = CB.motion_table(f, read)
            want = {x for x in c["motions"] if f != "soma" or x not in have or str(x) in pick.get("anims", {})}
            ok = [x for x in (
                None if host["mechanics"] == [{"from": c["from"], "group": c["group"]}] else "mechanics",
                None if [b["state"] for b in host.get("borrow", [])] == ([] if cast else [
                    s["state"] for s in T.groups(T.load(c["from"]))[c["group"]]["states"]]) else "borrow",
                None if patch.m["needs_features"] == (["char-casts"] * cast + ["char-arts"] * typed + ["char-mechanics"])
                else "needs_features",
                None if set(c["turns_off"]) <= set(host["native_off"]) else "native_off",
                None if want <= shown else "motions %s" % sorted(want - shown),
                None if any(c["name"] in n for n in notes) else "its note",
                None if m["charparts"]["mechanics"] == [{k: v for k, v in pick.items() if v}] else "the kept parts",
                None if not cast or any("no voice line" in n for n in notes) else "the voice note") if x]
            own = patch.m["mod2"].characters[0]
            fixed, eq = own.fixed_slots, own.equips
            if c["group"] in ME.NEEDS:
                slot, items = ME.NEEDS[c["group"]]
                bits = T.num(t["def"]["fields"]["permission_bits"]["stock"])
                free = bits >> slot & 1 if fixed is None else hodmod2.SLOTS[slot] not in fixed
                ids = {identity.official("item", itemslots.KINDS[k].base + i) for k, i in items}
                ok += [] if free and eq and ids <= {r.uuid for r in eq.items} else ["slot or items"]
            elif cast:
                k, idx = ME.CASTS[(c["from"], c["group"])]
                ids = {identity.official("item", itemslots.KINDS[k].base + i) for i in idx}
                bits = T.num(t["def"]["fields"]["permission_bits"]["stock"])
                free = all(bits >> n & 1 for n in ME.CAST_SLOTS) if fixed is None else not set(
                    hodmod2.SLOTS[n] for n in ME.CAST_SLOTS) & set(fixed)
                ok += [] if free and eq and ids <= {r.uuid for r in eq.items} else ["skill slots or items"]
                if k in ME.GROWS and own.growth is None:
                    ok.append("no growth list")
            elif ME.art(c["from"], c["group"]) is not None:
                want = identity.official("item", itemslots.KINDS["martial"].base + ME.art(c["from"], c["group"]))
                ok += [] if fixed is None and eq and want in {r.uuid for r in eq.items} else ["the art isn't in its equips"]
            elif fixed is not None or eq is not None:
                ok.append("changed equipment")
            bad += ["%s: %s" % (c["group"], ", ".join(ok))] if ok else []
        check(not bad, "%s: %d builds%s" % (f, len(ME.catalog(f)), "; ".join([""] + bad)))


def test_picks(read):
    print("-- picks of several parts together")
    for pick, said in (({}, True), ({"anims": {"33": 15}}, False)):
        _d, _m, n = CB.make(parts("shanoa", dict({"from": "jonathan", "group": "jonathan_uppercut"}, **pick), native_off=[]), read)
        check(any("hits nothing" in x for x in n) == said, "an Uppercut on Shanoa's own body, %s: %s" % (
            "her attack picked" if pick else "nothing picked", "noted that it hits nothing" if said else "no such note"))
    data, m, _n = CB.make(parts("soma", dict(zip(("from", "group"), ("shanoa", "magnes")), anims={"250": 3}), ("alucard", "shield"),
                                body={"from": "simon"}, moves=[WHIP]), read)
    host = hodmod.Patch(data).m["behaviour"]["characters"]["mixed"]
    check([b["name"] for b in host["borrow"]] == ["borrow-simon-23", "mech-shanoa-37", "mech-shanoa-38"] and len(
        host["mechanics"]) == 2, "Simon's whip, Magnes and the shield guard on Soma's frame")
    mo = json.loads(members(data)["files/behaviour/mixed/motions.json"])
    check(mo["m250"]["anim"] == 3 and "m187" in mo, "the picked animation and the whip's own are in the motions file")
    try:
        CB.make(parts("soma", dict(zip(("from", "group"), ("shanoa", "magnes")), anims={"250": 3}),
                      body={"from": "simon", "pick": {"250": 4}}), read)
        check(False, "the Looks part and the mechanic pick another animation: refused")
    except CB.BuildError as e:
        check("a mechanic 3" in str(e), "the Looks part and the mechanic pick another animation: refused (%s)" % e)
    print("-- the key without the feature")
    broken, names = json.loads(json.dumps(m)), {n for n in members(data) if n.startswith("files/")}
    broken.pop("needs_features")
    check(hodmod2.parse(json.loads(json.dumps(broken)), names).needs_features == ("char-mechanics",),
          "a mod with mechanics needs the feature, said or not")
    c = broken["characters"][0]
    c.pop("mechanics")
    for n, want in ((4, ()), (5, ("char-mechanics",))):
        c["borrow"] = [dict(c["borrow"][0], name="b%d" % i) for i in range(n)]
        check(hodmod2.parse(json.loads(json.dumps(broken)), names).needs_features == want,
              "with %d borrowed moves and no mechanics: %s" % (n, "it needs it too" if want else "it doesn't"))


def test_unchanged(read):
    print("-- a character without mechanics")
    p = parts("jonathan", body={"from": "alucard"}, moves=[WHIP], record={"start": {"14": 0}}, equips={"kinds": ["soul"]})
    a, ma, na = CB.make(p, read)
    b, mb, nb = CB.make(dict(p, mechanics=[]), read)
    check(members(a) == members(b) and na == nb and ma == mb, "an empty list builds the same files as no key")
    check("needs_features" not in ma and "mechanics" not in ma["charparts"] and
          "mechanics" not in ma["characters"][0], "no trace of the key in the mod")


def test_game_tables(read):
    print("-- the guardian souls and shields, from the game's tables")
    from hodlib import items, library

    def rows(name):
        out = {}
        src = [(0, os.path.join(library.GAME_DATA, "data", "player", name + ".dat"))]
        src += [(n, os.path.join(x, "data", "item", "%s_dlc%02d.dat" % (name, n))) for n, x in sorted(
            (library.package_number(x), x) for x in library.official_folders())]
        at = 0
        for n, p in src:
            if not os.path.isfile(p):
                continue
            at = items._first(p, name) if n and items._first(p, name) is not None else at
            for r in items._records(p):
                out[at] = r
                at += 1
        return out
    so, we = rows("soulset"), rows("weaponset")
    if len(so) < itemslots.KINDS["soul"].official or len(we) < itemslots.KINDS["weapon"].official:
        print("-- not every official DLC is here: skipped")
        return
    guards = {i for i, r in so.items() if struct.unpack_from(">H", r, 12)[0] in (5, 9, 14)} | {36, 47, 67}
    check({i for _k, i in ME.NEEDS["guardian"][1]} == guards, "the souls: types 5, 9 and 14, Final Guard, Medusa Head and R. Medusa")
    check({struct.unpack_from(">H", so[i], 12)[0] for i in (36, 47, 67)} == {13, 10} and {s["soul"] for s in T.groups(
        T.load("soma"))["guardian"]["trigger"]["souls"]} == {36, 47, 67}, "those three are the ones with a pose of the group")
    check({i for _k, i in ME.NEEDS["shield"][1]} == {i for i, r in we.items() if struct.unpack_from(">I", r, 4)[0] == 14},
          "the shields: weapon class 14")
    word = {5, 9, 10, 13, 14, 3, 4, 6, 7, 8, 11, 12}   # (the soul row types of words 12 and 13: 8246EC70)
    check(set(ME.CAST_SOULS) == {i for i, r in so.items() if struct.unpack_from(">H", r, 12)[0] not in word},
          "the castable souls: every row type but those of words 12 and 13")
    for name, k in (("subweaponset", "subweapon"), ("darkmagicset", "darkmagic"), ("learningset", "spell"),
                    ("glyphset", "glyph"), ("spiritset", "spirit"), ("beast4set", "beast")):
        check(len(rows(name)) == itemslots.KINDS[k].official, "%s: the game has %d" % (k, itemslots.KINDS[k].official))
    print("-- a cast group's motions, against the body's art")
    c = next(x for x in ME.catalog("simon") if x["group"] == "dark_magic")
    try:
        CB.make(parts("simon", ("alucard", "dark_magic"), body={"from": "soma"}), read)
        check(False, "Alucard's dark magic on Soma's body with no pick for motion 8: refused")
    except CB.BuildError as e:
        check("motion 8" in str(e) and "pick one" in str(e), "Alucard's dark magic on Soma's body with no pick for motion "
                                                             "8: refused (%s)" % e)
    sec = CB.anim_seconds("soma", read)
    short = min(sec, key=lambda a: (sec[a], a))
    try:
        CB.make(parts("simon", dict(zip(("from", "group"), ("alucard", "dark_magic")), anims=dict(
            cast_picks(c, read), **{"239": short})), body={"from": "soma"}), read)
        check(False, "Hellfire's motion on a %.3f s animation: refused" % sec[short])
    except CB.BuildError as e:
        check("0.4 s" in str(e), "Hellfire's motion on a %.3f s animation: refused (%s)" % (sec[short], e))
    data, m, _n = CB.make(parts("simon", dict(zip(("from", "group"), ("alucard", "dark_magic")), anims=cast_picks(c, read)),
                                body={"from": "soma", "pick": {"8": cast_picks(c, read)["8"]}}), read)
    check(m["needs_features"] == ["char-casts", "char-mechanics"], "the Looks part's pick of the same animation: taken")


def test_fog(read):
    """The mist on every other body: Alucard's own fog frame, page and colours in the player's copy of the body, shown for
    its motion (B-tools-mix-mist-no-cloud)."""
    from hodlib import hostparts as hp, moveart, resrecipes as rr
    from hodlib.scratch import opdfile
    print("-- the mist's cloud")
    al = hp.body_files("alucard", CB._under(read))
    o = opdfile.read(al[hp.body_path("alucard").rpartition("/")[2]])
    want = o.frames[o.anims[CB.motion_table("alucard", read)[258]].keys[0].frame]
    pal = al[next(n for n in al if n.lower() == o.col.lower())]
    # (25 px higher than in his body: his origin is 25 px over his feet, the Simon and Soma frames' at them)
    shape = [(p.x, p.y - 25, p.u, p.v, p.w, p.h, p.flip) for p in want.parts]
    colours = pal[0x20 + want.parts[0].pal * 64:][:64]
    page = o.pages[want.parts[0].page][0]
    bad = []
    for body in [c for c in CB.CHARACTERS if c != "alucard"]:
        frame = "simon" if body != "simon" else "soma"
        data, made, notes = CB.make(parts(frame, ("alucard", "mist"), body={"from": body}), read)
        hodmod.Patch(data)
        rec = next(r for r in made["art"] if r["kind"] == "host-body-art")
        params = rr.parse("host-body-art", rec["params"])
        out = rr.run("host-body-art", params, None, CB._under(read), {})
        name = hp.body_path(body).rpartition("/")[2]
        stock = hp.body_files(body, CB._under(read))   # (at the frame's height: hostparts.rise)
        b, stock = opdfile.read(out[name]), opdfile.read(moveart.raised(stock, name, hp.rise(frame, body, CB._under(read)))[name])
        mo = json.loads(next(v for n, v in members(data).items() if n.endswith("motions.json")))["m258"]
        fr = b.frames[b.anims[mo["anim"]].keys[0].frame] if mo["anim"] < len(b.anims) else None
        col = next((out[n] for n in out if n.lower() == b.col.lower()), b"")
        if params.get("mist") is not True or mo["anim"] != len(stock.anims) or fr is None or \
                [(p.x, p.y, p.u, p.v, p.w, p.h, p.flip) for p in fr.parts] != shape or \
                b.pages[fr.parts[0].page][0] != page or out.get(page) != al[page] or \
                any(col[0x20 + (fr.parts[0].pal + c) * 64:][:64] != colours for c in range(8)) or \
                [f.pack() for f in b.frames[:len(stock.frames)]] != [f.pack() for f in stock.frames] or \
                b.col.lower() == stock.col.lower() or any(rr.output("host-body-art", params, n)[1] != hp.BODY_FOLDER + n for n in out) or \
                any("258" in n or "cloud" in n for n in notes):
            bad.append("%s: %s %s" % (body, mo, notes))
    check(not bad, "on 11 bodies: his fog frame, its page and its colours in all 8 costumes, the body's own frames as they "
                   "were%s" % "; ".join([""] + bad))
    # the cloud's middle over the floor (B-tools-mix-mist-cloud-low): as high as Alucard's own on every frame, whatever its height
    from hodlib import moveart as ma
    name, high, floors = hp.body_path("soma").rpartition("/")[2], {}, {}
    sha = hashlib.sha256(hp.body_files("soma", CB._under(read))[name]).hexdigest()
    for host in CB.CHARACTERS:
        out = rr.run("host-body-art", rr.parse("host-body-art", {"from": "soma", "host": host, "sha256": sha, "mist": True}),
                     None, CB._under(read), {})
        f = opdfile.read(out[name]).frames[-1]
        floors[host] = ma.feet(hp.body_files(host, CB._under(read)), hp.body_path(host).rpartition("/")[2])
        high[host] = floors[host] - (min(p.y for p in f.parts) + max(p.y + p.h for p in f.parts)) / 2 + f.oy
    check(set(high.values()) == {25}, "the cloud's middle is 25 px over the floor on all 12 frames: %s" % high)
    check({h: v for h, v in floors.items() if v} == {"alucard": 25, "maria": 22, "richter": 24, "axearmor": 25},
          "how far below their positions the frames stand: %s" % floors)
    # (after the body's own animations and the character's own; its palette after both changes)
    png = io.BytesIO()
    from PIL import Image
    Image.new("RGBA", (16, 16), (200, 40, 40, 255)).save(png, "PNG")
    import base64
    art = [{"name": "wave", "png": base64.b64encode(png.getvalue()).decode(), "fw": 16}]
    data, made, _n = CB.make(parts("soma", ("alucard", "mist"), body={"from": "soma", "art": art},
                                   costumes={"1": {"3": "102030"}}), read)
    params = rr.parse("host-body-art", next(r for r in made["art"] if r["kind"] == "host-body-art")["params"])
    mine = {n: members(data)[f] for n, f in params["files"].items()}
    out = rr.run("host-body-art", params, None, CB._under(read), mine)
    name = hp.body_path("soma").rpartition("/")[2]
    b, stock = opdfile.read(out[name]), opdfile.read(hp.body_files("soma", CB._under(read))[name])
    mo = json.loads(next(v for n, v in members(data).items() if n.endswith("motions.json")))["m258"]["anim"]
    n = len(stock.anims)
    col = out.get(b.col, b"")
    check([a.name for a in b.anims[n:]] == ["wave", moveart.FOG_ANIM] and mo == n + 1 and
          col[0x20 + b.frames[-1].parts[0].pal * 64:][:64] == colours and
          b.frames[-1].parts[0].pal != b.frames[-2].parts[0].pal and
          hp.costume_rows(out, name)[1][3] != hp.costume_rows(hp.body_files("soma", CB._under(read)), name)[1][3] and
          sum(x.lower().endswith(".col") for x in out) == 1 + sum(x.lower().endswith(".col") and x.lower() != stock.col.lower()
                                                                for x in hp.body_files("soma", CB._under(read))),
          "on the frame's own body, with an own animation and costume colours: all three are there")
    for f, kw, has in (("shanoa", {}, "the Shanoa frame uses the mist's motion 258"),):
        _d, m, notes = CB.make(parts(f, ("alucard", "mist"), body={"from": "soma"}), read)
        check(any("no cloud" in n and has in n for n in notes) and not any("mist" in r["params"] for r in m["art"]),
              "a frame that plays the motion itself: no fog, and the author is told")
    _d, m, notes = CB.make(parts("simon", {"from": "alucard", "group": "mist", "anims": {"258": 3}}, body={"from": "soma"}), read)
    check(not any("mist" in r["params"] for r in m["art"]) and not any("cloud" in n for n in notes), "an animation picked for it: that one")
    for p in ({"mist": False}, {"mist": 1}, {"mist": True, "from": "alucard"}):
        try:
            rr.parse("host-body-art", dict({"from": "soma", "host": "simon", "sha256": "0" * 64}, **p))
            check(False, "refused: %r" % p)
        except rr.RecipeError as e:
            check("mist" in str(e), "refused: %r" % p)


def rules():
    test_offers()
    test_refusals()
    test_limits()
    test_entry()
    test_casts()
    test_typed()
    test_feature()


def game(part):
    read = None
    if os.path.exists(EXE):
        try:
            read = CB.game_reader(EXE)
        except CB.BuildError:
            read = None
    if read is None:
        print("-- no game here: %s skipped" % part)
    elif part == "game":
        test_game_tables(read)
        test_picks(read)
        test_unchanged(read)
        test_fog(read)
    else:
        test_builds(read, part)


def main(argv):
    parts_ = ["rules", "game"] + list(CB.CHARACTERS)
    if not argv:   # (each part a process of its own; the output in the parts' order)
        run = lambda p: subprocess.run([sys.executable, "-I", os.path.abspath(__file__), p], capture_output=True, text=True)   # noqa: E731
        with ThreadPoolExecutor(min(6, os.cpu_count() or 1)) as pool:
            got = list(pool.map(run, parts_))
        for p, r in zip(parts_, got):
            print("== %s\n%s%s" % (p, r.stdout, r.stderr))
        bad = [p for p, r in zip(parts_, got) if r.returncode]
        print("FAILED: %s" % ", ".join(bad) if bad else "all parts passed")
        return 1 if bad else 0
    for p in argv:
        if p not in parts_:
            raise SystemExit("parts: %s" % ", ".join(parts_))
        rules() if p == "rules" else game(p)
    print("%d failed" % len(FAILS) if FAILS else "all passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
