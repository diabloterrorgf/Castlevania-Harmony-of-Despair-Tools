"""Tests for native moves from another character (nativemoves.py; spec v0.31 "borrow", CHARACTER_PARTS_DESIGN.md §9):
the curated table against the proxy's generated data (tools/hodproxy/charhost_borrow.h, when present), the parts
checks and refusals (through movelib.check and charbuild.check), the pieces movelib.make writes (the host entry's
"borrow", the runner's config, the Lua) and that the Mod Loader's checks take them, and the generated Lua run in the
behaviour engine's own Lua (moves/offline/lua_run.c, built into %TEMP%\\hod_native_lua with the checkout's clang;
skipped cleanly without it): Simon's whip on a Soma frame entered by Up + X. The build with the game's files (the
motions file): test_charbuild.py.
usage: python -I tools/charhost/test_nativemoves.py"""
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from charhost import charbuild as CB    # noqa: E402
from charhost import movelib as L       # noqa: E402
from charhost import nativemoves as N   # noqa: E402
from hodlib import behaviourmod         # noqa: E402
from hodlib import gamefiles  # noqa: E402

FAILS = []
HEADER = os.path.join(TOOLS, "hodproxy", "charhost_borrow.h")
LUA_DIR = os.path.join(TOOLS, "hodproxy", "behaviour", "lua")
CLANG = os.path.join(ROOT, "toolchain", "clang+llvm-20.1.8-x86_64-pc-windows-msvc", "bin", "clang.exe")
SIMON = {"native": {"from": "simon", "state": 23}, "trigger": "up-x"}


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def refused(fn, has, what):
    try:
        fn()
    except (L.MoveError, CB.BuildError, behaviourmod.BehaviourError) as e:
        check(has in str(e), "%s (%s)" % (what, e))
        return
    check(False, what + ": not refused")


def header_rows():
    """{(module, state): (tail, why or None)} and {module: ctrl size} from charhost_borrow.h, or (None, None)."""
    if not os.path.exists(HEADER):
        return None, None
    rows, sizes, cur = {}, {}, None
    with open(HEADER, encoding="utf-8") as f:
        for line in f:
            m = re.match(r"static const BorrowState kBorrow_(\w+)\[", line)
            if m:
                cur = m.group(1)
                continue
            m = re.match(r"\s*\{(\d+), \d+, (?:0x)?[0-9A-F]+, (?:0x)?[0-9A-F]+, 0x([0-9A-F]+), \d+, .*, "
                         r"(nullptr|\"[^\"]*\")\},$", line)
            if m and cur:
                rows[(cur, int(m.group(1)))] = (int(m.group(2), 16), None if m.group(3) == "nullptr" else m.group(3))
            m = re.match(r'\s*\{"(\w+)", 0x[0-9A-F]+, (\d+), kBorrow_\w+\},$', line)
            if m:
                sizes[m.group(1)] = int(m.group(2))
    return rows, sizes


def test_table():
    print("-- the table against the proxy's data")
    rows, sizes = header_rows()
    if rows is None:
        print("-- no charhost_borrow.h here: skipped")
        return
    check(len(rows) == 12 * 53 and sizes == N.CTRL_SIZE, "the header's 12 x 53 states and ctrl sizes (= CTRL_SIZE)")
    check({k: t for k, (t, _w) in rows.items() if t} == N.TAIL, "TAIL is the header's states with a ctrl tail")
    for (d, s), e in N.TABLE.items():
        t, why = rows[(d, s)]
        check(t == 0 and why is None and set(e) >= {"label", "fields", "motions", "tested", "note"},
              "%s %d: borrowable (no ctrl tail, constructed by the proxy), complete" % (d, s))
    check([k for k, e in N.TABLE.items() if e["tested"]] == list(N.TABLE), "all four are marked tested in game")
    check(N.TABLE[("simon", 23)]["fields"] == {"0x260": 0} and N.TABLE[("simon", 23)]["motions"] == [187, 239],
          "Simon 23: ctrl+0x260 = 0, motions 0xBB and 0xEF")


def test_checks():
    print("-- checks and refusals")
    c = L.check([SIMON], "soma")
    check(c == [{"native": {"from": "simon", "state": 23}, "trigger": "up-x", "anims": {}}], "Simon 23 on Soma normalised")
    check(L.check([{"native": {"from": "simon", "state": 23}}], "soma")[0]["trigger"] == "up-x", "default trigger Up + X")
    refused(lambda: L.check([{"native": {"from": "jonathan", "state": 23}}], "soma"), "ctrl+0x348",
            "Jonathan 23 on a Soma frame (the ctrl tail)")
    refused(lambda: L.check([{"native": {"from": "richter", "state": 38}}], "simon"), "ctrl+0x34A",
            "Richter 38 on a Simon frame (the ctrl tail)")
    refused(lambda: L.check([{"native": {"from": "jonathan", "state": 23}}], "jonathan"), "not one of the native moves",
            "Jonathan 23 on his own frame: tail fine, but not in the table")
    refused(lambda: L.check([{"native": {"from": "soma", "state": 37}}], "simon"), "not one of the native moves",
            "a state not in the table")
    refused(lambda: L.check([{"native": {"from": "dracula", "state": 23}}], "soma"), "from:", "an unknown donor")
    refused(lambda: L.check([{"native": {"from": "simon", "state": 54}}], "soma"), "state:", "state 54")
    refused(lambda: L.check([{"native": {"from": "simon", "state": "23"}}], "soma"), "state:", "a state as text")
    refused(lambda: L.check([{"native": {"from": "simon"}}], "soma"), "native", "no state")
    refused(lambda: L.check([dict(SIMON, slot=45)], "soma"), "moves[0]", "an unknown key")
    refused(lambda: L.check([dict(SIMON, trigger="down-x-air")], "soma"), "trigger", "an air trigger for a ground attack")
    refused(lambda: L.check([SIMON, dict(SIMON, trigger="rb")], "soma"), "picked twice", "the same move twice")
    refused(lambda: L.check([SIMON, {"id": "uppercut"}], "soma"), "both use the trigger", "a trigger clash with a library move")
    refused(lambda: L.check([dict(SIMON, anims={"73": 1})], "soma"), "anims", "an animation for a motion it doesn't play")
    refused(lambda: L.check([dict(SIMON, anims={"187": 300})], "soma"), "anims", "an animation past 254")
    check(len(L.check([dict(SIMON, trigger="rb")], "jonathan")) == 1, "Simon 23 on RB on Jonathan's frame")
    check([(e["from"], e["state"]) for e in N.catalog()] == list(N.TABLE), "the page is offered all four")
    pair = [dict(SIMON), {"native": {"from": "charlotte", "state": 23}, "trigger": "rb"}]
    check(len(L.check(pair, "jonathan")) == 2, "two native moves on Jonathan's frame, one per trigger")
    check(len(L.check([{"native": {"from": "axearmor", "state": 23}, "trigger": "rb"}], "soma")) == 1,
          "Axe Armor 23 on RB on a Soma frame")
    check(len(L.check([{"native": {"from": "yoko", "state": 23}, "trigger": "rb"}], "soma")) == 1,
          "Yoko 23 on RB on a Soma frame")
    N.TABLE[("yoko", 23)]["not_working"] = "a test reason"
    try:
        refused(lambda: L.check([{"native": {"from": "yoko", "state": 23}}], "soma"), "not offered yet: a test reason",
                "a move with a not_working reason is refused with it")
        check(("yoko", 23) not in [(e["from"], e["state"]) for e in N.catalog()], "... and left off the page")
    finally:
        N.TABLE[("yoko", 23)].pop("not_working")
    refused(lambda: L.check([dict(SIMON, trigger="down-jump")], "soma"), "trigger",
            "Down + Jump for a native ground attack (its code reads the held Down and crouches)")
    refused(lambda: L.check([dict(SIMON, trigger="tap2-forward")], "soma"), "trigger",
            "forward tapped twice for a native ground attack (its code reads the held forward and walks)")
    real = L._template
    L._template = lambda frame: {"states": {"slots": [51, 52]}}   # (a frame with two free slots)
    try:
        refused(lambda: L.check([SIMON, {"id": "slide"}, {"id": "counter"}], "soma"), "free slots",
                "a native and two library states on two slots")
    finally:
        L._template = real
    N.TABLE[("simon", 23)]["fields"]["0x348"] = 1
    try:
        refused(lambda: L.check([SIMON], "soma"), "can't give", "a field past the frame's ctrl")
    finally:
        del N.TABLE[("simon", 23)]["fields"]["0x348"]
    p = {"schema": CB.SCHEMA, "name": "Borrow Test", "frame": "soma", "moves": [SIMON]}
    check(CB.check(p)["moves"][0]["native"] == {"from": "simon", "state": 23}, "charbuild.check takes it")
    refused(lambda: CB.check(dict(p, moves=[{"native": {"from": "julius", "state": 24}}])), "ctrl+0x348",
            "charbuild.check: Julius 24 on Soma is a BuildError")
    # (a hand-written host entry: the borrows and the script states share the template's script slots, as the proxy
    #  refuses past them)
    t = behaviourmod.charhost_template().load("soma")
    n = len(t["states"]["slots"])
    bo = [{"name": "whip", "from": "simon", "state": 23, "fields": {"0x260": 0}}]
    check(len(behaviourmod.check_borrow(bo, t, "soma", ["s%d" % i for i in range(n - 1)])) == 1,
          "check_borrow: one borrow beside %d script states fits Soma's %d slots" % (n - 1, n))
    refused(lambda: behaviourmod.check_borrow(bo, t, "soma", ["s%d" % i for i in range(n)]), "script slots",
            "check_borrow: one borrow beside %d script states is past Soma's slots" % n)


def test_make():
    print("-- the mod's pieces (no game files)")
    soma = {187: 21, 239: 30, 73: 5}
    mv = L.make("borrow-test", L.check([SIMON, {"id": "slide"}], "soma"), "soma", soma, "borrow-test")
    check(mv["borrow"] == [{"name": "borrow-simon-23", "from": "simon", "state": 23, "fields": {"0x260": 0},
                            "attack": 0}],
          "the host entry's borrow list")
    check(mv["native_motions"] == {187: [21, "same"], 239: [30, "same"]}, "the body's own animations for 187 / 239")
    cfg = json.loads(mv["files"]["files/behaviour/borrow-test/moves.json"])
    check(cfg["moves"][0] == {"id": "native-simon-23", "params": {"state": "borrow-simon-23"}, "trigger": "up-x",
                              "motions": {}} and cfg["moves"][1]["id"] == "slide", "the runner's config, in order")
    lua = mv["files"]["files/behaviour/borrow-test/moves.lua"].decode()
    check('LIB["native-simon-23"]' in lua and "M.params.state" in lua and 'LIB["slide"]' in lua, "the Lua parts")
    nm, notes = N.motions(L.check([dict(SIMON, anims={"239": 7})], "soma"), {187: 2, 200: 9})
    check(nm == {187: [2, "same"], 239: [7, "picked"]} and not notes, "a picked animation wins")
    nm, notes = N.motions(L.check([SIMON], "soma"), {0: 1, 190: 4, 236: 6})
    check(nm == {187: [4, "stand-in"], 239: [6, "stand-in"]} and len(notes) == 2, "stand-ins from the body, noted")
    try:
        N.motions([{"native": {"from": "charlotte", "state": 23}, "trigger": "up-x", "anims": {"73": 1}},
                   {"native": {"from": "yoko", "state": 23}, "trigger": "rb", "anims": {"73": 2}}], {73: 0})
        check(False, "two picks for one motion: not refused")
    except N.NativeError as e:
        check("picked twice" in str(e), "two different picks for motion 73 are refused (%s)" % e)
    host = {"character": "11111111-2222-4333-8444-555555555502", "host": "soma", "scripts": ["borrow-test",
            "borrow-test-moves"], "borrow": mv["borrow"]}
    block = {"api": 1, "families": ["harmonyrecomp"], "scripts": [{"id": "borrow-test", "lua": "files/behaviour/borrow-test/main.lua"}] + mv["scripts"],
             "characters": {"borrow-test": host}, "data": mv["data"]}
    files = dict(mv["files"], **{"files/behaviour/borrow-test/main.lua": b"-- x\n"})
    try:
        parsed = behaviourmod.parse_block(block, set(files), ["harmonyrecomp"])
        behaviourmod.check_files(parsed, files)
        check(parsed["characters"]["borrow-test"]["borrow"] == mv["borrow"], "the Mod Loader's check keeps the borrow list")
    except behaviourmod.BehaviourError as e:
        check(False, "the Mod Loader's check: %s" % e)
    t = behaviourmod.host_template("soma")
    good = [{"name": "b", "from": 10, "state": 23, "fields": {"608": 0}, "remap": {"24": 1, "25": "b"}}]
    check(behaviourmod.check_borrow(good, t, "soma")[0]["from"] == 10, "check_borrow: a character id, decimal field, remaps")
    check(behaviourmod.check_borrow([dict(good[0], attack=1)], t, "soma")[0]["attack"] == 1,
          "check_borrow: \"attack\" 1")
    check("attack" not in behaviourmod.check_borrow(good, t, "soma")[0], "check_borrow: no \"attack\" stays out")
    for bad, has, what in (
            ([{"name": "b", "from": "simon", "state": 23}] * 2, "named twice", "a name twice"),
            ([{"name": "x", "from": "simon", "state": 23}], "also in", "a name that is a script state"),
            ([{"name": "b", "from": "simon", "state": 23, "fields": {"0x5C": 0}}], "fields", "a state slot field"),
            ([{"name": "b", "from": "simon", "state": 23, "fields": {"0x348": 0}}], "fields", "past Soma's 840 bytes"),
            ([{"name": "b", "from": "simon", "state": 23, "fields": {"0x262": 0}}], "fields", "not a multiple of 4"),
            ([{"name": "b", "from": "simon", "state": 23, "remap": {"24": 45}}], "remap", "a remap to a script slot"),
            ([{"name": "b", "from": "dracula", "state": 23}], "from", "an unknown donor"),
            ([{"name": "b", "from": "simon", "state": 23, "attack": 2}], "attack", "\"attack\" 2"),
            ([{"name": "b", "from": "simon", "state": 23, "attack": 0.5}], "attack", "\"attack\" 0.5"),
            ([{"name": "b", "from": "simon", "state": 23, "attack": True}], "attack", "\"attack\" true"),
            ([{"name": "b%d" % i, "from": "simon", "state": 23} for i in range(14)], "at most 13", "a move more than Soma's 13 slots")):
        refused(lambda: behaviourmod.check_borrow(bad, t, "soma", ["x"]), has, "check_borrow refuses " + what)
    check(len(behaviourmod.check_borrow([{"name": "b%d" % i, "from": "simon", "state": 23} for i in range(13)], t,
                                        "soma")) == 13, "check_borrow: 13 borrows, all of Soma's slots")


def group_borrow(host, picks):
    """The "borrow" entries template.place_groups gives for picks, its slots as names (as a mod writes them)."""
    T = behaviourmod.charhost_template()
    got = T.place_groups(T.load(host), [(T.load(d), g) for d, g in picks])
    name = {b["slot"]: "mech-%s-%d" % (b["from"], b["state"]) for b in got}
    return [dict({"name": name[b["slot"]], "from": b["from"], "state": b["state"]},
                 **({"remap": {str(a): name[s] for a, s in b["remap"].items()}} if b["remap"] else {})) for b in got]


def mech_list(picks):
    return [{"from": d, "group": g} for d, g in picks]


def test_mechanics():
    print("-- mechanic groups in a host entry (check_mechanics)")
    T = behaviourmod.charhost_template()
    BE = behaviourmod.BehaviourError

    def mech(host, v, borrow):
        t = T.load(host)
        return behaviourmod.check_mechanics(v, t, behaviourmod.check_borrow(borrow, t, host))

    # every group of every template, on a host of another one: its own place_groups entries pass; a group that casts
    # needs no borrow (the cast router runs its states, CAST_ROUTER_PLAN.md 8.1 step 5)
    for d in T.names():
        host = "simon" if d != "simon" else "soma"
        for g, x in T.groups(T.load(d)).items():
            v, bo = mech_list([(d, g)]), group_borrow(host, [(d, g)])
            if "casts" in x:
                check(bo == [] and mech(host, v, []) == v and behaviourmod.casts_used(v),
                      "%s %s on %s: taken without a borrow, and it casts" % (d, g, host))
                continue
            check(mech(host, v, bo) == v and not behaviourmod.casts_used(v) and behaviourmod.arts_used(v) == (
                x.get("trigger", {}).get("kind") == "command"), "%s %s on %s: taken" % (d, g, host))
            for i, s in enumerate(x["states"]):
                refused(lambda: mech(host, v, bo[:i] + [dict(bo[i], state=1)] + bo[i + 1:]),
                        "needs its state %d" % s["state"], "%s %s without state %d" % (d, g, s["state"]))
                for a in s["remap"]:
                    for rm, what in ({}, "no remap"), ({str(a): 1}, "another state"):
                        refused(lambda: mech(host, v, bo[:i] + [dict(bo[i], remap=rm)] + bo[i + 1:]), '"remap": {"%d"' % a,
                                "%s %s state %d: %s of %d" % (d, g, s["state"], what, a))
    mg = [("shanoa", "magnes")]
    bo = group_borrow("soma", mg)
    by_id = [dict(b, **{"from": T.num(T.load("shanoa")["def"]["fields"]["id"]["stock"])}) for b in bo]
    check(mech("soma", mech_list(mg), by_id) == mech_list(mg), "the borrows name their donor by its character id")
    whip = {"name": "whip", "from": "simon", "state": 23, "fields": {"0x260": 0}}
    check(mech("soma", mech_list(mg), [whip] + bo) == mech_list(mg), "a native move beside the group's states")
    refused(lambda: mech("soma", mech_list(mg), [dict(bo[0], name="plain", remap={})] + bo), "borrow 'plain' needs",
            "the same state borrowed twice: the first one runs, so it needs the remap")
    check(mech("soma", [], []) == [], "an empty list")
    casts = mech_list([("shanoa", "glyphs"), ("charlotte", "spells"), ("alucard", "dark_magic"), ("maria", "skills"),
                       ("yoko", "spirits"), ("simon", "subweapons")])
    check(mech("soma", casts + mech_list(mg), bo) == casts + mech_list(mg), "six cast groups and Magnes on Soma: only "
          "Magnes' states in borrow")
    check(not behaviourmod.casts_used(mech_list(mg)) and not behaviourmod.casts_used([{"from": "nobody", "group": "x"}]),
          "casts_used: no cast group, or an unknown one: no")
    for host, v, has, what in (
            ("soma", {}, "a list of mechanic groups", "no list"),
            ("soma", mech_list(mg) * 9, "picked twice", "one group nine times"),
            ("soma", ["magnes"], "template's name", "a bare name"),
            ("soma", [dict(mech_list(mg)[0], slot=1)], "template's name", "an unknown key"),
            ("soma", [{"from": "dracula", "group": "magnes"}], "template's name", "an unknown donor"),
            ("soma", [{"from": ["shanoa"], "group": "magnes"}], "template's name", "a donor that is no string"),
            ("soma", [{"from": "shanoa", "group": "mist"}], "no mechanic group", "another donor's group"),
            ("soma", [{"from": "shanoa", "group": ["magnes"]}], "no mechanic group", "a group that is no string"),
            ("soma", mech_list(mg) * 2, "picked twice", "a group twice"),
            ("shanoa", mech_list(mg), "shanoa's own", "the host's own group"),
            ("simon", mech_list(mg + [("alucard", "mist")]), "share button 0x100", "two groups on one button"),
            ("simon", mech_list([("charlotte", "charge"), ("soma", "guardian")]), "same character", "a conflict"),
            ("soma", mech_list([("soma", "souls")]), "soma's own", "a cast group of the host's own"),
            ("jonathan", mech_list([("simon", "subweapons")]), "jonathan casts subweapons", "subweapons on a frame "
             "that casts its own (not_on)")):
        refused(lambda: mech(host, v, []), has, "check_mechanics refuses " + what)
    # through a whole block, to the engine's data
    entry = {"character": "11111111-2222-4333-8444-555555555502", "host": "soma", "scripts": ["m"], "borrow": bo,
             "mechanics": mech_list(mg)}

    def block(e):
        return behaviourmod.parse_block({"api": 1, "families": ["harmonyrecomp"],
                                         "scripts": [{"id": "m", "lua": "files/behaviour/m/main.lua"}],
                                         "characters": {"m": e}}, {"files/behaviour/m/main.lua"}, ["harmonyrecomp"])
    try:
        b = block(entry)
        ref = b["characters"]["m"]
        check(ref["mechanics"] == mech_list(mg), "the Mod Loader's check keeps the mechanics")
        b["characters_data"] = {"m": dict({"uuid": entry["character"], "name": None, "id": 13, "bit": 1 << 12, "index": 12,
                                           "base": 0}, **dict(behaviourmod.host_keys(ref)))}
        cd = behaviourmod.loader_data(b)[behaviourmod.CHARACTERS_DATA]["m"]
        check(cd["mechanics"] == mech_list(mg) and cd["borrow"] == bo, "the engine's characters data has both lists")
        b["characters_data"]["m"]["mechanics"] = []
        check("mechanics" not in behaviourmod.loader_data(b)[behaviourmod.CHARACTERS_DATA]["m"], "an empty list is left out")
    except BE as e:
        check(False, "a block with mechanics: %s" % e)
    refused(lambda: block(dict(entry, borrow=bo[:1])), "m.mechanics", "a block whose borrow lacks a state, naming the entry")
    from hodlib import hodmod
    files = {"files/behaviour/m/main.lua": b"-- x\n"}
    arts = group_borrow("simon", [("jonathan", "danger_knee")])
    for feats, more, want in ((["char-mechanics"], None, None), (["char-mechanics"], ("alucard", "dark_magic"), "char-casts"),
                              (["char-casts", "char-mechanics"], ("alucard", "dark_magic"), None),
                              (["char-mechanics"], ("jonathan", "danger_knee"), "char-arts"),
                              (["char-arts", "char-mechanics"], ("jonathan", "danger_knee"), None)):
        m = {"format": "hodmod", "format_version": hodmod.FORMAT_VERSION, "id": "casts-test", "version": 1, "title": "t",
             "uuid": "11111111-2222-4333-8444-555555555509", "needs": ["behaviour"], "needs_features": feats,
             "behaviour": {"api": 1, "families": ["harmonyrecomp"], "scripts": [{"id": "m", "lua": "files/behaviour/m/main.lua"}],
                           "characters": {"m": dict(entry, mechanics=mech_list(mg + ([more] if more else [])),
                                                       borrow=bo + (arts if more and more[0] == "jonathan" else []))}}}
        try:
            hodmod.parse_manifest(m, set(files))
            err = ""
        except hodmod.PatchError as e:
            err = str(e)
        check(want in err if want else "needs_features" not in err, "a format 1 mod, a further group %s, needs_features %s: %s"
              % (more, feats, err or "taken"))


NATHAN = [os.path.join(ROOT, "work", d, "hodmods", "nathan") for d in ("dana_pr_1205", "cvhdmods_pr",
                                                                       "dana_nathan_upstream")]


def test_no_borrow():
    print("-- host entries without \"borrow\" behave as before v0.31")
    host = {"character": "11111111-2222-4333-8444-555555555502", "host": "soma", "scripts": ["plain"]}
    block = {"api": 1, "families": ["harmonyrecomp"], "scripts": [{"id": "plain", "lua": "files/behaviour/plain/main.lua"}],
             "characters": {"plain": host}}
    files = {"files/behaviour/plain/main.lua": b"-- x\n"}
    try:
        parsed = behaviourmod.parse_block(block, set(files), ["harmonyrecomp"])
        behaviourmod.check_files(parsed, files)
        ref = parsed["characters"]["plain"]
        keys = dict(behaviourmod.host_keys(ref))
        check("borrow" not in keys and
              set(keys) == set(behaviourmod.HOST_KEYS) - set(behaviourmod.OPTIONAL_HOST_KEYS) and
              set(behaviourmod.OPTIONAL_HOST_KEYS) == {"borrow", "menu_palettes", "hurt", "menu_column", "mechanics"},
              "a host entry without borrow, menu_palettes, hurt, menu_column or mechanics passes; its engine keys are the "
              "pre-v0.31 ones")
        check("borrow" not in dict(behaviourmod.host_keys({k: v for k, v in ref.items() if k != "borrow"})),
              "host_keys on an entry with no borrow key at all (no KeyError)")
        parsed["characters_data"] = {"plain": dict({"uuid": host["character"], "name": None, "id": 13, "bit": 1 << 12,
                                                     "index": 12, "base": 0}, **keys)}
        cd = behaviourmod.loader_data(parsed)[behaviourmod.CHARACTERS_DATA]["plain"]
        check("borrow" not in cd, "its characters data has no borrow key")
    except behaviourmod.BehaviourError as e:
        check(False, "a host entry without borrow: %s" % e)
    src = next((d for d in NATHAN if os.path.isfile(os.path.join(d, "hodmod.json"))), None)
    if src is None:
        print("-- no Nathan mod folder here: its check skipped")
        return
    import io
    import zipfile
    from hodlib import hodmod
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for r, _d, fs in os.walk(src):
            for f in fs:
                p = os.path.join(r, f)
                z.write(p, os.path.relpath(p, src).replace(os.sep, "/"))
    try:
        patch = hodmod.Patch(b.getvalue())
        bh = patch.m.get("behaviour") or {}
        hosts = [k for k, r in (bh.get("characters") or {}).items() if "host" in r]
        check(hosts and all("borrow" not in dict(behaviourmod.host_keys(bh["characters"][k])) for k in hosts),
              "the Nathan mod (%s) reads back; its host entry has no borrow" % os.path.relpath(src, ROOT))
    except Exception as e:  # noqa: BLE001
        check(False, "the Nathan mod: %r" % e)
    hodtools = os.path.join(TOOLS, "hodtools.py")
    game = gamefiles.EXE
    if os.path.exists(game):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "nathan.hodmod")
            with open(f, "wb") as fh:
                fh.write(b.getvalue())
            r = subprocess.run([sys.executable, "-I", hodtools, "check", f], capture_output=True, text=True,
                               timeout=600, cwd=ROOT)
        out = r.stdout + r.stderr
        check("Traceback" not in out and "KeyError" not in out and "status:" in out,
              "hodtools check on the Nathan mod runs (%s)" % next((x for x in out.splitlines()
                                                                 if x.startswith("status:")), out[-200:]))


def lua_runner():
    """The bare Lua host (moves/offline/lua_run.c over the engine's Lua), built once into %TEMP%\\hod_native_lua;
    None when the checkout's clang or Visual Studio's tools are not here."""
    if not os.path.exists(CLANG) or os.name != "nt":
        return None
    out = os.path.join(tempfile.gettempdir(), "hod_native_lua")
    exe = os.path.join(out, "lua_run.exe")
    srcs = [os.path.join(LUA_DIR, f) for f in sorted(os.listdir(LUA_DIR)) if f.endswith(".c")]
    srcs.append(os.path.join(HERE, "moves", "offline", "lua_run.c"))
    if os.path.exists(exe) and os.path.getmtime(exe) >= max(os.path.getmtime(s) for s in srcs):
        return exe
    os.makedirs(out, exist_ok=True)
    cmd = os.path.join(out, "build.cmd")
    with open(cmd, "w", encoding="utf-8") as f:
        f.write('@echo off\r\ncall "%s" >nul 2>nul || exit /b 1\r\n"%s" -O1 -std=c99 -w -D_CRT_SECURE_NO_WARNINGS '
                '-fuse-ld=lld -I"%s" %s -o "%s" || exit /b 1\r\n' % (
                    os.path.join(TOOLS, "vsenv.cmd"), CLANG, LUA_DIR, " ".join('"%s"' % s for s in srcs), exe))
    r = subprocess.run(["cmd", "/c", cmd], capture_output=True, text=True, timeout=600)
    if r.returncode or not os.path.exists(exe):
        print("-- the Lua host did not build: %s" % (r.stdout + r.stderr)[-400:])
        return None
    return exe


def lua_value(v):
    if isinstance(v, dict):
        return "{" + ", ".join("[%s] = %s" % (json.dumps(k), lua_value(x)) for k, x in v.items()) + "}"
    if isinstance(v, list):
        return "{" + ", ".join(lua_value(x) for x in v) + "}"
    if isinstance(v, bool):
        return "true" if v else "false"
    return json.dumps(v)


DRIVER = r"""
local CFG = %s
local SRC = [==[%s]==]
local handlers, declared, entered, out = {}, {}, {}, {}
local function ok(name, cond) out[#out + 1] = (cond and "ok   " or "FAIL ") .. name end
hod = {
  data = function(n) if n == "moves" then return CFG end end,
  on = function(ev, fn, filter) handlers[ev] = fn end,
  state = function(t) declared[#declared + 1] = t.id end,
  vars = function(p) p.v = p.v or {} return p.v end,
  get = function(p, k) if k == "state" then return p.state end return 0 end,
  set = function() end,
  set_state = function(p, s) entered[#entered + 1] = s p.next = s return true end,
  grounded = function() return true end,
  log = function() end,
}
assert(load(SRC, "=moves.lua", "t"))()
ok("the runner declares only the library move's state", #declared == 1 and declared[1] == "mv-slide")
local p = {state = 1, facing = 1, x = 0, y = 0}
handlers.character_spawn(p)
handlers.after_update(p, 1 / 60)
local r = handlers.input(p, 0x20, 0x20, 0)
ok("X alone: nothing entered", #entered == 0 and r == nil)
handlers.after_update(p, 1 / 60)
r = handlers.input(p, 0x4 | 0x20, 0x20, 0)
ok("Up + X standing: hod.set_state(p, 'borrow-simon-23')", #entered == 1 and entered[1] == "borrow-simon-23")
ok("that X is consumed (the native attack never sees it)", type(r) == "table" and r.pressed & 0x20 == 0 and
   r.buttons & 0x20 == 0 and r.buttons & 0x4 ~= 0)
p.state = 14
handlers.after_update(p, 0.5)
r = handlers.input(p, 0x4 | 0x20, 0x20, 0)
ok("Up + X in the air: nothing entered", #entered == 1)
p.state = 2
handlers.after_update(p, 0.5)
r = handlers.input(p, 0x8 | 0x10, 0x10, 0)
ok("Down + Jump still enters the library slide", #entered == 2 and entered[2] == "mv-slide")
print(table.concat(out, "\n"))
"""


def test_lua():
    print("-- the generated Lua in the engine's Lua")
    exe = lua_runner()
    if exe is None:
        print("-- no clang / Visual Studio here: the Lua run skipped")
        return
    mv = L.make("borrow-test", L.check([SIMON, {"id": "slide"}], "soma"), "soma", {187: 21, 239: 30, 34: 3},
                "borrow-test")
    lua = mv["files"]["files/behaviour/borrow-test/moves.lua"].decode()
    cfg = json.loads(mv["files"]["files/behaviour/borrow-test/moves.json"])
    check("]==]" not in lua, "the script fits the driver's long string")
    with tempfile.TemporaryDirectory() as d:
        f = os.path.join(d, "drive.lua")
        with open(f, "w", encoding="utf-8") as fh:
            fh.write(DRIVER % (lua_value(cfg), lua))
        r = subprocess.run([exe, f], capture_output=True, text=True, timeout=60)
    lines = [x for x in r.stdout.splitlines() if x.startswith(("ok   ", "FAIL "))]
    check(r.returncode == 0 and len(lines) == 6, "the driver ran (%s)" % (r.stderr.strip()[-300:] or "6 checks"))
    for x in lines:
        check(x.startswith("ok"), "lua: " + x[5:])


def main():
    test_table()
    test_checks()
    test_make()
    test_mechanics()
    test_no_borrow()
    test_lua()
    print("%d failed" % len(FAILS) if FAILS else "all passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
