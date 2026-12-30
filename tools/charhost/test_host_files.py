"""A host character's own files in its package (docs/research/CHARACTER_HOST_DESIGN.md §12g, §12j): the templates' weapon
"art" lists and resrecipes' host-weapon-art (the weapon's sprite, page and palette copied from the player's game into
the package that owns the weapon row), modpackage's folder "take" (every other output of a run's folder, the host
Nathan's body pages and palette) and seat_names moving every file of a placeholder's folder (chost/ -> chost<seat>/),
at the package's own seat and after a re-seat, with the weapon row's mask and sprite slot.

  .venv/Scripts/python.exe -I tools/charhost/test_host_files.py
Always: the schema and its refusals, the kind's refusals, the manifests' make entries. With the development checkout's
game (recomps/gamefiles; skipped cleanly without it): the art copied for both templates, a package assembled at
seat 13 and re-seated to 14 (files, row bytes).
"""
import copy
import hashlib
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
sys.path.insert(0, HERE)
from charhost import equipment as E, template as T  # noqa: E402
from hodlib import modpackage, recipes, resrecipes  # noqa: E402
from hodlib import gamefiles  # noqa: E402

FAILS = []
EXE = gamefiles.EXE


def check(cond, what):
    print(("  ok   " if cond else "  FAIL ") + what)
    if not cond:
        FAILS.append(what)


def raises(fn, what, part="", errors=(recipes.RecipeError, resrecipes.RecipeError, modpackage.ModPackageError,
                                      E.EquipmentError, T.TemplateError)):
    try:
        fn()
    except errors as e:
        check(part in str(e), "%s (%s)" % (what, e))
        return
    check(False, what + ": not refused")


def reader():
    if not os.path.exists(EXE):
        return None
    import make_hodmods
    try:
        return make_hodmods.glyph_reader(EXE)[0]
    except SystemExit:
        return None


def u32(b, o):
    return struct.unpack_from(">I", b, o)[0]


# ------------------------------------------------------------------------------------------------ the schema
def test_schema():
    print("-- the templates' weapon art")
    for name, folder, n in (("simon", "dlc:15/data/opd/weapon/wp/", 9), ("soma", "data/opd/weapon/wp/", 3),
                            ("maria", "data/opd/weapon/wp/", 3)):
        t = T.load(name)
        art = T.weapon_art(t)
        check(len(art) == n and all(p == folder + f for p, f, _s in art),
              "%s: %d art files in %s (%s)" % (name, n, folder, [f for _p, f, _s in art]))
        m = E.package_make(t, 13, {"simon": 0x93, "soma": 0x94, "maria": 0x96}[name], 17, None if name != "simon"
                           else {"en": ["Whip", "A whip."]})
        check(m.get("data/opd/weapon/wp/") == {"kind": "host-weapon-art", "params": {"host": name}},
              "%s: package_make names the art folder (a host-weapon-art run)" % name)
    t = T.load("simon")

    def bad(mut, what, part):
        x = copy.deepcopy(t)
        mut(x["equipment"]["weapon"]["art"])
        errs = T.validate(x)
        check(any(part in e for e in errs), "%s refused (%s)" % (what, "; ".join(errs)[:160]))
    bad(lambda a: a["files"].pop("c_wpab.col"), "a sprite id without its palette", "c_wpab.col")
    bad(lambda a: a.update(folder="data/opd/player/simon/"), "another folder", "art folder")
    bad(lambda a: a["files"].update({"x.opd": "0" * 64}), "a name that isn't wp art", "x.opd")
    bad(lambda a: a["files"].update({"p_wpaa.opd": "ABC"}), "a bad sha", "p_wpaa.opd")
    names = {}
    for name in ("simon", "soma", "maria"):   # (the game reuses a body sprite loaded under one file name: one per seat)
        for seat in range(12, 16):
            body = T.seat_names(T.load(name), seat)["body_sprite"]
            names.setdefault(body.rpartition("/")[2], set()).add(seat)
    check(all(len(s) == 1 for s in names.values()) and len(names) == 4,
          "each seat's body sprite has a file name of its own, in every template (%s)" % sorted(names))
    for name in ("simon", "soma", "maria"):   # (the character-select preload: DLCnn:\data\opd\player\<def +0x7C>.opd)
        tt = T.load(name)
        mf = tt["def"]["fields"]["model_folder"]["clone"]
        bad_seats = [s for s in T.SEATS if "data/opd/player/%s.opd" % T.seat_value(mf, s) !=
                     T.seat_names(tt, s)["body_sprite"]]
        check(not bad_seats and len(T.seat_value(mf, 14)) + 1 <= 16,
              "%s: the def's +0x7C %r plus .opd is the body sprite's path at every seat (seat 14: %s; wrong at %s)"
              % (name, mf, T.seat_value(mf, 14), bad_seats or "none"))
    check(set(modpackage.seat_placeholders(T.load("simon"))) >= {"data/opd/player/chost/p_body.opd"} and
          set(modpackage.seat_placeholders(T.load("soma"))) >= {"data/opd/player/ch/p_body.opd"},
          "the placeholders mods carry stay chost/p_body.opd and ch/p_body.opd")
    x = copy.deepcopy(t)
    next(q for q in x["patches"] if q["name"] == "body_sprite")["placeholder"] = "data/opd/player/chost{seat}/x.opd"
    check(any("placeholder" in e for e in T.validate(x)), "a placeholder naming the seat refused")
    x = copy.deepcopy(t)
    del x["equipment"]["weapon"]["art"]
    check(not T.validate(x) and T.weapon_art(x) == [] and "data/opd/weapon/wp/" not in E.package_make(
        x, 13, 0x93, 17, {"en": ["Whip", "A whip."]}), "a template without art: valid, no art entry")


def test_kind():
    print("-- resrecipes host-weapon-art")
    check(resrecipes.parse("host-weapon-art", {"host": "simon"}) == {"host": "simon"}, "params {host}")
    raises(lambda: resrecipes.parse("host-weapon-art", {"host": "nobody"}), "an unknown template", "host-weapon-art")
    raises(lambda: resrecipes.parse("host-weapon-art", {"host": "simon", "seat": 13}), "another key", "params")
    check(resrecipes.output("host-weapon-art", {"host": "simon"}, "p_wpaa.opd") ==
          ("package", "data/opd/weapon/wp/p_wpaa.opd"), "its outputs go in the package's data/opd/weapon/wp/")
    raises(lambda: resrecipes.output("host-weapon-art", {"host": "simon"}, "p_wp08.opd"), "another template's art",
           "does not make")
    check(resrecipes.is_game("host-weapon-art") and "host-weapon-art" in resrecipes.PACKAGE_KINDS,
          "a game kind, of the package's")
    files = {p: b"<%s>" % f.encode() for p, f, _s in T.weapon_art(T.load("simon"))}
    raises(lambda: resrecipes.run("host-weapon-art", {"host": "simon"}, None, lambda p: None),
           "a game without DLC 15: the template's missing text", "dlc:15")
    raises(lambda: resrecipes.run("host-weapon-art", {"host": "simon"}, None, lambda p: files.get(p)),
           "another version of the art", "another version")


def test_game(read):
    print("-- with the game: the art copied")
    for name in ("simon", "soma", "maria"):
        p = {"host": name}
        outs, _inputs = resrecipes.made("host-weapon-art", p, None, read)
        pk = resrecipes.package_outputs("host-weapon-art", p, outs)
        art = T.weapon_art(T.load(name))
        check(sorted(pk) == sorted("data/opd/weapon/wp/" + f for _p, f, _s in art) and
              all(hashlib.sha256(pk["data/opd/weapon/wp/" + f]).hexdigest() == s for _p, f, s in art),
              "%s: %d files, byte for byte the game's" % (name, len(pk)))


# ------------------------------------------------------------------------------------------------ a host package
PAGES = {"p_nathan.opd": b"OPD", "c_nath.col": b"COL", "f_nathan00.csr": b"P0", "f_nathan01.csr": b"P1",
         "f_ndss0.csr": b"D0", "f_ndss74.csr": b"D74"}


def _fake_runs(real):
    """modpackage._resource_run with the Nathan art run faked (no ROM here): its body outputs only."""
    def run(spec, r, patch_files, res, read):
        if r["kind"] == "cotm-nathan-art":
            return dict(PAGES)
        return real(spec, r, patch_files, res, read)
    return run


def package(seat=13, extra_own=(), pages=True):
    art = {"files": {"graves_down_spike.png": "files/n/a.png", "graves_diagonal_spike.png": "files/n/b.png"}}
    t = T.load("simon")
    make = {"data/player/player_test13.def": {"kind": "def-clone", "params": {
                "from": {"host": "simon"}, "seat": seat, "fields": E.def_fields(t, 0x95)}},
            "data/opd/player/chost/p_body.opd": {"kind": "cotm-nathan-art", "params": art, "take": "p_nathan.opd"},
            "data/opd/player/chost/": {"kind": "cotm-nathan-art", "params": art, "take": "data/opd/player/nathan/"}}
    if not pages:   # (no folder take: a file the package carries may then lie in chost/)
        del make["data/opd/player/chost/"]
    make.update(E.package_make(t, seat, 0x95, 18, {"en": ["Hunter Whip", "A whip."]}))
    names = {"files/n/a.png", "files/n/b.png"} | {"files/packages/host/" + r for r in extra_own}
    return modpackage.parse([{"id": "host", "built_package": 18, "seat_names": True, "make": make}], names)[0]


def test_package():
    print("-- a host package: the folder take and the seat's folder")
    sp = package()
    check(sp["seat_files"] == {"data/opd/player/chost/p_body.opd": "data/opd/player/chost13/p_ch13.opd"} and
          sp["seat_folders"] == {"data/opd/player/chost/": "data/opd/player/chost13/"},
          "p_body.opd at chost13/, the pages' folder entry moves to chost13/ (%s, %s)" % (
              sp["seat_files"], sp["seat_folders"]))
    sp2 = package(extra_own=("data/opd/player/chost/f_extra.csr",), pages=False)
    check(sp2["seat_files"].get("data/opd/player/chost/f_extra.csr") == "data/opd/player/chost13/f_extra.csr",
          "a carried file in chost/ moves too, under its own name")
    moved = modpackage.reseat(sp, 14)
    check(moved["seat_folders"] == {"data/opd/player/chost/": "data/opd/player/chost14/"} and
          moved["seat_files"] == {"data/opd/player/chost/p_body.opd": "data/opd/player/chost14/p_ch14.opd"},
          "reseat 14: the body and its folder move to chost14/")
    check(modpackage.reseat(sp2, 15)["seat_files"].get("data/opd/player/chost/f_extra.csr") ==
          "data/opd/player/chost15/f_extra.csr", "reseat 15: the carried file follows")
    bad = {"data/opd/player/chost/": {"kind": "cotm-nathan-art", "params": {"files": {
        "graves_down_spike.png": "files/n/a.png", "graves_diagonal_spike.png": "files/n/b.png"}},
        "take": "data/opd/player/elsewhere/"}}
    raises(lambda: modpackage.parse([{"id": "x", "built_package": 18, "make": bad}], {"files/n/a.png", "files/n/b.png"}),
           "a folder take of a folder the run has none of", "take names none of its folders")
    bad2 = dict(bad)
    bad2["data/opd/player/chost/p_body.opd"] = dict(bad["data/opd/player/chost/"], take="data/opd/player/nathan/")
    del bad2["data/opd/player/chost/"]
    raises(lambda: modpackage.parse([{"id": "x", "built_package": 18, "make": bad2}], {"files/n/a.png", "files/n/b.png"}),
           "a file entry taking a folder", "make")


def test_assemble(read):
    print("-- with the game: assembled at seat 13, re-seated to 14")
    real = modpackage._resource_run
    modpackage._resource_run = _fake_runs(real)
    try:
        files = {"files/n/a.png": b"a", "files/n/b.png": b"b"}
        out13 = modpackage.assemble(package(), files, None, 40, read)
        out14 = modpackage.assemble(modpackage.reseat(package(), 14), files, None, 40, read)
    finally:
        modpackage._resource_run = real
    for seat, out in ((13, out13), (14, out14)):
        body = {k for k in out if k.startswith("data/opd/player/")}
        want = {"data/opd/player/chost%d/%s" % (seat, "p_ch%d.opd" % seat if n == "p_nathan.opd" else n)
                for n in PAGES}
        check(body == want, "seat %d: the body and every page and palette in chost%d/, nothing left in chost/ (%s)" % (
            seat, seat, sorted(body)))
        art = sorted(k for k in out if k.startswith("data/opd/weapon/wp/"))
        check(len(art) == 9 and "data/opd/weapon/wp/p_wpaa.opd" in art, "seat %d: Simon's whip art, the same names "
                                                                         "(sprite ids, not seats)" % seat)
        row = out["data/item/weaponset_dlc40.dat"][16:16 + 150]
        slots = [u32(row, T.sprite_offset(k)) for k in range(1, 17)]
        check(u32(row, 0x38) == T.seat_bit(seat) and slots[seat - 1] == 0xFFACABAA and slots[10 - 1] == 0xFFACABAA and
              all(slots[k - 1] == 0 for k in range(12, 17) if k != seat),
              "seat %d: the weapon row's mask 0x%X and Simon's sprite ids in slot %d only (row+0x%X)" % (
                  seat, T.seat_bit(seat), seat, T.sprite_offset(seat)))
    check(out13["data/opd/player/chost13/f_ndss74.csr"] == out14["data/opd/player/chost14/f_ndss74.csr"] == b"D74",
          "the pages' bytes are the run's")


def test_held():
    print("-- behaviourmod: a host entry's held rules (spec v0.29)")
    import make_hodmods
    from hodlib import behaviourmod as B
    block, files = make_hodmods.nathan_host_behaviour(make_hodmods.nathan_host_uuid())
    parsed = B.parse_block({k: v for k, v in block.items() if k != "items"}, set(files), ["harmonyrecomp"])
    check(parsed["characters"]["nathan"]["held"] == make_hodmods.NATHAN_HOST_HELD,
          "the host Nathan's two held rules are accepted and kept")
    check(B.loader_data(dict(parsed, characters_data={"nathan": dict(parsed["characters"]["nathan"], id=13)}))
          ["characters"]["nathan"]["held"] == make_hodmods.NATHAN_HOST_HELD, "and passed in the characters data")
    t = B.host_template("simon")
    ok = {"state": 23, "release": 1, "swing": 187, "motion": "whip_spin", "button": "whip"}
    for what, rule in (("death", dict(ok, state=31)), ("a script slot", dict(ok, state=37)),
                       ("release = state", dict(ok, release=23)), ("motion = swing", dict(ok, motion=187)),
                       ("a group that isn't buttons", dict(ok, button="action_53")), ("another key", dict(ok, x=1))):
        raises(lambda: B.check_held([rule], t), "held refused: %s" % what, "held", errors=(B.BehaviourError,))
    raises(lambda: B.check_held([ok, dict(ok, release=8)], t), "held refused: two rules for one state with the same motions", "two rules",
           errors=(B.BehaviourError,))
    raises(lambda: B.check_held([ok] * 5, t), "held refused: the same rule five times", "held", errors=(B.BehaviourError,))
    check(B.check_held([], t) == [], "none: an empty list (the default)")
    bad = copy.deepcopy({k: v for k, v in block.items() if k != "items"})
    bad["characters"]["nathan"]["held"] = [dict(ok, motion="no_such_motion")]
    raises(lambda: B.check_files(B.parse_block(bad, set(files), ["harmonyrecomp"]), files),
           "held refused: a named motion its motions file lacks", "no_such_motion", errors=(B.BehaviourError,))


def test_lacking_states():
    """B-charmods-missing-state-freezes: a state number the character lacks (29 of five of the twelve) is refused with a
    line that names him and the states he has."""
    print("-- behaviourmod: states a character doesn't have")
    import re
    from hodlib import behaviourmod as B
    import template
    head = os.path.join(TOOLS, "hodproxy", "charhost_borrow.h")
    if os.path.isfile(head):   # (what each module's init makes, read from its code)
        rows, cur = {}, None
        with open(head, encoding="utf-8") as f:
            for line in f:
                m = re.match(r"static const BorrowState kBorrow_(\w+)\[", line)
                cur = m.group(1) if m else cur
                m = re.match(r"\s*\{(\d+), .*, (nullptr|\"[^\"]*\")\},$", line)
                if m and cur:
                    rows.setdefault(cur, {})[int(m.group(1))] = m.group(2) == "nullptr"
        check(len(rows) == 12 and all(len(r) == 53 for r in rows.values()), "charhost_borrow.h: 12 x 53 states read")
        for n, r in sorted(rows.items()):
            t, made = B.host_template(n), {x for x, ok in r.items() if ok}
            check(B.donor_states(t) == made and B.own_states(t) == made - set(t["states"]["slots"]),
                  "%s: the states his module makes, less the script slots" % n)
    without = {n for n in template.names() if 29 not in B.own_states(B.host_template(n))}
    check(without == {"soma", "julius", "jonathan", "richter", "alucard"}, "no state 29: the five")
    for n in template.names():   # (native_off names groups, never states; the templates' own numbers are his)
        t = B.host_template(n)
        nums = [x for g in t["native_off"] for x in list(g.get("also_stops", [])) + list((g.get("redirect_state") or {}).values())]
        check(set(nums) <= B.own_states(t), "%s: native_off's states are his own" % n)
    soma, simon = B.host_template("soma"), B.host_template("simon")
    line = "Soma has no state 29. Own states: 1-28, 30-39, 53."
    for what, f in (("hurt state", lambda: B.check_hurt([{"kind": 5, "state": 29}], soma)),
                    ("hurt from", lambda: B.check_hurt([{"kind": 5, "from": 29, "state": 28}], soma)),
                    ("held state", lambda: B.check_held([{"state": 29, "release": 1, "swing": 73, "motion": 5, "button": "x"}], soma)),
                    ("held release", lambda: B.check_held([{"state": 23, "release": 29, "swing": 73, "motion": 5, "button": "x"}], soma)),
                    ("borrow remap", lambda: B.check_borrow([{"name": "x", "from": "simon", "state": 23, "remap": {"1": 29}}], soma, "soma"))):
        raises(f, "refused: %s 29 on Soma" % what, line, errors=(B.BehaviourError,))
    for x in ([29], {"a": 1}, True, None, "29", 29.5):
        raises(lambda: B.check_held([{"state": x, "release": 1, "swing": 73, "motion": 5, "button": "weapon_x"}], soma),
               "held refused: state %r" % (x,), "held", errors=(B.BehaviourError,))
        raises(lambda: B.check_hurt([{"kind": 5, "from": x, "state": 28}], soma) if x != "29" else B.check_hurt([{"kind": 5, "state": ""}], soma),
               "hurt refused: from %r" % (x,), "hurt", errors=(B.BehaviourError,))
    raises(lambda: B.check_borrow([{"name": "x", "from": "soma", "state": 29}], simon, "simon"), "refused: a borrow of Soma's 29",
           "Soma has no state 29 to borrow", errors=(B.BehaviourError,))
    raises(lambda: B.check_hurt([{"kind": 5, "state": 45}], soma, ["a"], True, slots=[40]), "refused: an empty script slot",
           "Soma has no state 45", errors=(B.BehaviourError,))
    check(B.check_hurt([{"kind": 5, "state": 40}], soma, ["a"], True, slots=[40]) and B.check_hurt([{"kind": 5, "state": 45}], soma),
          "a slot in use, or slots not known here: accepted")
    check(B.check_hurt([{"kind": 13, "state": 29}], simon), "Simon has his 29")
    check(B.check_borrow([{"name": "x", "from": "simon", "state": 37}], soma, "soma"), "Simon's own 37, a slot of his: can be borrowed")
    block = {"characters": {"hero": {"host": "soma"}, "other": {"host": "simon"}}}
    one = {"characters": {"hero": {"host": "soma"}}}
    for text, b, bad in (("hod.hurt_rule{kind = 5, state = 29}", one, True),
                         ("hod.hurt_rule({ kind = {5, 6}, state = 'b', from = 29 })", one, True),
                         ("hod.hurt_rule{character = 'hero', kind = 5, state = 29}", block, True),
                         ("local s = '\\'--' hod.hurt_rule{kind = 5, state = 29}", one, True),
                         ("hod.hurt_rule{character = 'other', kind = 5, state = 29}", block, False),
                         ("hod.hurt_rule{kind = 5, state = 29}", block, False),   # (whose: the engine says)
                         ("-- hod.hurt_rule{kind = 5, state = 29}", one, False),
                         ("--[[ hod.hurt_rule{kind = 5, state = 29} ]]", one, False),
                         ("print('hod.hurt_rule{kind = 5, state = 29}')", one, False),
                         ("hod.hurt_rule{kind = 5, state = 29 - 1}", one, False),
                         ("hod.hurt_rule{kind = 5, state = 28}", one, False)):
        if bad:
            raises(lambda: B.check_lua_hurt(b, text, "main.lua"), "Lua refused: %s" % text, line, errors=(B.BehaviourError,))
        else:
            check(B.check_lua_hurt(b, text, "main.lua") is None, "Lua accepted: %s" % text)


def test_hurt():
    print("-- behaviourmod: a host entry's hurt rules (spec v0.44 hurt_react)")
    import make_hodmods
    from hodlib import behaviourmod as B
    t = B.host_template("simon")
    good = [{"kind": [5, 6, 7], "state": "stagger"}, {"kind": "any", "from": 1, "state": 28},
            {"native": 30, "from": "dash", "state": "big-fall"}, {"kind": 13, "state": 26}]
    check(B.check_hurt(good, t) == good, "four rules: kind lists, any, native, from (names checked by the proxy)")
    check(B.check_hurt(good[:1], t, ["stagger"], True) == good[:1], "a name in the entry's states")
    check(B.check_hurt([], t) == [], "none: an empty list (the default)")
    for what, rule in (("death", {"kind": 5, "state": 31}), ("kind 0", {"kind": 0, "state": 28}),
                       ("kind 14", {"kind": [5, 14], "state": 28}), ("native 25", {"native": 25, "state": 28}),
                       ("native 31", {"native": 31, "state": 28}), ("kind and native", {"kind": 5, "native": 28, "state": 28}),
                       ("neither", {"state": 28}), ("no state", {"kind": 5}), ("state 54", {"kind": 5, "state": 54}),
                       ("an empty kind list", {"kind": [], "state": 28}), ("another key", {"kind": 5, "state": 28, "x": 1}),
                       ("a bad id", {"kind": 5, "state": "Bad Id"}), ("a bool kind", {"kind": True, "state": 28})):
        raises(lambda: B.check_hurt([rule], t), "hurt refused: %s" % what, "hurt", errors=(B.BehaviourError,))
    raises(lambda: B.check_hurt([{"kind": 5, "state": "nope"}], t, ["stagger"], True),
           "hurt refused: a name not in the entry's states", "hurt", errors=(B.BehaviourError,))
    check(len(B.check_hurt([good[3]] * 9, t)) == 9, "hurt: more than 8 (char_needs: an older engine)")
    block, files = make_hodmods.nathan_host_behaviour(make_hodmods.nathan_host_uuid())
    plain = B.parse_block({k: v for k, v in block.items() if k != "items"}, set(files), ["harmonyrecomp"])
    check("hurt" not in dict(B.host_keys(plain["characters"]["nathan"])),
          "an entry without hurt rules: no \"hurt\" key in the engine's data (the same data as before)")
    withh = copy.deepcopy({k: v for k, v in block.items() if k != "items"})
    withh["characters"]["nathan"]["hurt"] = [{"kind": "any", "state": 28}]
    parsed = B.parse_block(withh, set(files), ["harmonyrecomp"])
    check(dict(B.host_keys(parsed["characters"]["nathan"]))["hurt"] == [{"kind": "any", "state": 28}],
          "an entry with hurt rules passes them in the characters data")


def main():
    test_schema()
    test_held()
    test_lacking_states()
    test_hurt()
    test_kind()
    test_package()
    read = reader()
    if read is None:
        print("-- (no development game at %s: the game parts are skipped)" % EXE)
    else:
        test_game(read)
        test_assemble(read)
    print("\n%s" % ("ALL PASS" if not FAILS else "%d FAILED" % len(FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
