"""Character slots in mods (hodlib/charseats.py, docs/research/CHARACTER_SLOTS_DESIGN.md §3 and §8: S1's hooks and S2),
outside the game: the "characters" block (uuid, name, seat, pin, package, def), character references in feature
settings checked with the seats a mod was made with, check(seats=) resolving this start's seats, the loader's scan
(seats before the checks, "no seat left", a pin or a built-in character's uuid on an added mod, the scan again
without mods that turned out not on, notes and details), the start's numbers.character in identity.json, and the
built nathan.hodmod's entry. Nothing is installed and the game is never started.
  .venv/Scripts/python.exe -I tools/modloader/test_charslots.py"""
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from hodlib import charseats, hodmod, identity  # noqa: E402
from hodlib import gamefiles  # noqa: E402
from modloader import hodmods  # noqa: E402

EXE = gamefiles.OLD_EXE   # (card-icon, the setting tried here, is a part of the HoD proxy: nothing for OpenHoD)
FAILS = []


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def raises(fn, what, part=""):
    try:
        fn()
    except (hodmod.PatchError, charseats.SeatError) as e:
        check(part in str(e), "%s (%s)" % (what, e))
        return
    except Exception as e:  # noqa: BLE001
        check(False, "%s: raised %s: %s" % (what, type(e).__name__, e))
        return
    check(False, what + " (no error)")


def U(n):
    """A test UUID that sorts by n (the seat rule takes characters in UUID order)."""
    return "00000000-0000-4000-8000-%012x" % n


DEF = "data/player/player_test13.def"


def def_clone(seat=13):
    return {"kind": "def-clone", "params": {"from": "dlc:15/data/player/player_simon.def", "from_sha256": "0" * 64,
                                            "size": 164, "check": [], "set": [[4, "u32", seat]]}}


def manifest(mid, chars=None, mod_uuid=None, pkg_uuid=None, make=None, **kw):
    """A mod with one package (a def-clone recipe per character) and a characters block."""
    m = {"format": "hodmod", "format_version": 1, "id": mid, "version": 1, "title": mid.title(),
         "uuid": mod_uuid or U(0x1000 + sum(map(ord, mid))), "needs": ["packages"],
         "packages": [{"id": "c", "title": "C", "built_package": 17, "uuid": pkg_uuid or U(0x2000 + sum(map(ord, mid))),
                       "make": make or {DEF: def_clone()}}]}
    if chars is not None:
        m["characters"] = chars
    m.update(kw)
    return m


def char(u, name="Hero", **kw):
    return dict({"uuid": u, "name": name, "package": "c", "def": DEF}, **kw)


def patch(m):
    return hodmod.Patch(hodmod.build_patch(m, {}))


HOST_LUA = "files/behaviour/hero.lua"


def hosted(m):
    """(manifest, files) of m with its characters on the Simon character host (spec v0.23 B: what an added mod needs
    to have characters): each def a def-clone from {"host": "simon"} at its seat (one package per character, S3's
    one seat per package), and a behaviour block naming each with "host". m without characters: as it is."""
    if not m.get("characters"):
        return m, {}
    m = json.loads(json.dumps(m))
    pk0 = m["packages"][0]
    names = {}
    olds = [next(x for x in m["packages"] if x["id"] == c["package"])["make"][c["def"]]["params"]
            for c in m["characters"]]
    for i, (c, old) in enumerate(zip(m["characters"], olds)):
        seat = next((v for o, _t, v in old.get("set", []) if o == 4), None) or old.get("seat") or 13
        rec = {"kind": "def-clone", "params": {"from": {"host": "simon"}, "seat": seat}}
        if i == 0:
            pk0["make"] = {c["def"]: rec}
        else:
            m["packages"].append(dict(pk0, id="c%d" % i, built_package=17 + i,
                                      uuid=U(0x3000 + 16 * sum(map(ord, m["id"])) + i), make={c["def"]: rec}))
            c["package"] = "c%d" % i
        names["hero%d" % i] = {"character": c["uuid"], "host": "simon", "scripts": ["hero"]}
    m["needs"] = sorted(set(m["needs"]) | {"behaviour"})
    m["behaviour"] = {"api": 1, "scripts": [{"id": "hero", "lua": HOST_LUA}], "families": ["harmonyrecomp"],
                      "characters": names}
    return m, {HOST_LUA: b"-- a host character\n"}


# ---------------------------------------------------------------- the block
def test_block():
    print("-- the characters block")
    p = patch(manifest("hero", [char(U(1), seat=14)]))
    c = p.m["characters"][0]
    check(c == {"uuid": U(1), "name": "Hero", "seat": 14, "pin": None, "package": "c", "def": DEF},
          "an entry: uuid, name, preferred seat, its package and def recipe (%s)" % c)
    ids = [e for e in p.identities() if e["kind"] == charseats.KIND]
    check(len(ids) == 1 and ids[0]["uuid"] == U(1) and ids[0]["owner"] == p.uuid and ids[0]["from"] == "stored",
          "identities(): the character for the catalog, owned by its mod")
    m = manifest("hero", [char(U(1))])
    del m["uuid"]
    del m["packages"][0]["uuid"]
    raises(lambda: patch(m), "a mod without a uuid has no characters", "has no uuid")
    raises(lambda: patch({"format": "hodmod", "format_version": 1, "id": "x", "uuid": U(5), "needs": ["card-icon"],
                          "characters": [char(U(1))]}), "characters without packages", "needs packages")
    raises(lambda: patch(manifest("hero", [char(U(1), slot=13)])), "an unknown key", "'slot'")
    raises(lambda: patch(manifest("hero", [char(U(1), package="d")])), "a package the mod doesn't have",
           "package is the id")
    raises(lambda: patch(manifest("hero", [char(U(1), def_="x")])), "a key spelled wrong", "'def_'")
    raises(lambda: patch(manifest("hero", [char(U(1), **{"def": "data/player/other.def"})])), "a def that is no recipe",
           "def-clone recipe")
    raises(lambda: patch(manifest("hero", [char(U(1)), char(U(2), "Other")])), "two characters, one def",
           "another character's record")
    two = manifest("hero", [char(U(1)), char(U(2), "Other", **{"def": "data/player/player_test14.def"})],
                   make={DEF: def_clone(), "data/player/player_test14.def": def_clone(14)})
    check(len(patch(two).m["characters"]) == 2, "two characters, each with its own def recipe")
    raises(lambda: patch(manifest("hero", [char(U(0x2000 + sum(map(ord, "hero"))))])),
           "a character with its package's uuid", "")
    raises(lambda: patch(manifest("hero", [char(U(1), pin=12)])), "a pin that isn't charseats'", "pin")
    raises(lambda: patch(manifest("hero", [char(U(1), seat=16)])), "seat 16 (Axe Armor's)", "16 is Axe Armor's")
    raises(lambda: patch(manifest("nat", [char(charseats.NATHAN, "Nathan Graves", pin=12)])),
           "the compiled Nathan's old pin (dropped after 0.7.1)", "pin")
    n = patch(manifest("nat", [char(charseats.NATHAN, "Nathan Graves", seat=12)]))
    check(n.m["characters"][0]["seat"] == 12 and n.m["characters"][0]["pin"] is None,
          "the retired Nathan's uuid parses, no pin (the scan decides who may carry it)")
    raises(lambda: patch(manifest("hero", [])), "an empty block", "a list of characters")


def fan(ref, builds=None):
    """A mod whose card-icon setting is a character reference."""
    m = {"format": "hodmod", "format_version": 1, "id": "fan", "version": 1, "title": "Fan", "uuid": U(0x3000),
         "needs": ["card-icon"],
         "features": [{"id": "card-icon", "families": ["harmonyrecomp"], "settings": {"character": ref}}]}
    if builds:
        m["builds"] = builds
    return m


def test_refs():
    print("-- character references, checked with the seats the mod was made with")
    raises(lambda: patch(fan({"character": charseats.NATHAN, "name": "Nathan"})),
           "a reference to the compiled Nathan without tested (no pin after 0.7.1)", "tested")
    p = patch(fan({"character": charseats.NATHAN, "name": "Nathan", "tested": 12}))
    f = p.m["features"][0]
    check(f["settings"] == {"character": 12} and f["raw_settings"] == {"character": {
        "character": charseats.NATHAN, "name": "Nathan", "tested": 12}},
          "a reference to Nathan: tested 12, the raw kept (%s)" % f)
    check(patch(fan({"character": U(9), "tested": 14})).m["features"][0]["settings"] == {"character": 14},
          "another mod's character: the seat it was made with (tested)")
    raises(lambda: patch(fan({"character": U(9)})), "another mod's character without tested", "tested")
    raises(lambda: patch(fan({"character": U(9), "tested": 14, "slot": 1})), "a reference with an unknown key",
           "'slot'")
    raises(lambda: patch(fan({"character": "Nathan"})), "a name in place of a uuid", "uuid")
    own = manifest("hero", [char(U(1), seat=15)], needs=["packages"])
    check(hodmod.parse_manifest(own)["characters"][0]["seat"] == 15, "(own character, preferred 15)")


def test_check():
    print("-- check(seats=): this start's seats")
    if not os.path.isfile(EXE):
        print("(no older PC build here: the check test was skipped)")
        return
    builds = gamefiles.old_builds().get("builds")
    caps = set(hodmod.CAPABILITIES)
    p = patch(fan({"character": U(9), "tested": 14}, builds))
    r = hodmod.check(p, EXE, None, None, caps)
    check(r["status"] != "incompatible" and r["plan"]["settings"]["card-icon"] == {"character": 14},
          "no seats (a mod that is off): the tested seat (%s)" % r["reason"])
    seats = charseats.assign([(U(0x4000), "Other", [{"uuid": U(9), "name": "Nine", "seat": None, "pin": None}])])
    r = hodmod.check(p, EXE, None, None, caps, seats=seats)
    check(r["status"] != "incompatible" and r["plan"]["settings"]["card-icon"] == {"character": 12},
          "this start's seat (12, the lowest free) in its setting (%s)" % r["reason"])
    r = hodmod.check(p, EXE, None, None, caps, seats=charseats.Seats())
    check(r["status"] == "incompatible" and "has no seat on this start" in r["reason"],
          "the character's mod off: incompatible (%s)" % r["reason"])
    n = patch(fan({"character": charseats.NATHAN, "as": "index", "tested": 12}, builds))
    r = hodmod.check(n, EXE, None, None, caps, seats=charseats.Seats())
    check(r["status"] == "incompatible" and "has no seat on this start" in r["reason"],
          "Nathan off: a mod naming him can't be on (%s)" % r["reason"])


# ---------------------------------------------------------------- the scan (hodmod.check stubbed: the seats' part only)
def fake_check(p, exe, gd=None, chosen=None, allowed=None, packages=None, stack=None, res=None, slots=None,
               seats=None):
    CALLS.setdefault(p.id, []).append(seats)
    base = {"build": "b", "family": "harmonyrecomp"}
    if p.m["title"].startswith("Broken"):
        return dict(base, status="incompatible", reason="broken on purpose", plan=None)
    plan = {"early": [], "early_lib": [], "modules": {}, "overlays": [], "files": {}, "features": []}
    chars = p.m.get("characters") or []
    try:   # (as hodmod.check: references with this start's seats, own characters seated)
        for f in p.m.get("features") or []:
            if f.get("raw_settings") is not None:
                (seats.resolve if seats is not None else lambda v, _u, c, w: charseats.probe(v, c, w))(
                    f["raw_settings"], p.uuid, chars, "feature")
    except charseats.SeatError as e:
        return dict(base, status="incompatible", reason=str(e), plan=None)
    if chars and seats is not None:
        if any(c["uuid"] not in seats.at for c in chars):
            return dict(base, status="incompatible", reason="no seat", plan=None)
        plan["seats"] = {c["uuid"]: seats.at[c["uuid"]] for c in chars}
    return dict(base, status="compatible", reason="", plan=plan)


CALLS = {}
HN = "a7d99a26-f2e1-4c2b-b4da-0ab2b0cb0676"   # (the host Nathan: nathan.hodmod's character, preferred seat 13)


def test_scan():
    print("-- the loader's scan: seats before the checks")
    tmp = tempfile.mkdtemp(prefix="cslots_")
    real, real_ph = hodmods.hodmod.check, hodmods.playerhost.status
    hodmods.hodmod.check = fake_check
    hodmods.playerhost.status = lambda *a, **k: None   # (the host builds: test_charhost_mods, tools/charhost)
    try:
        builtin, data = os.path.join(tmp, "builtin"), os.path.join(tmp, "data")
        user = os.path.join(data, "hodmods")
        os.makedirs(builtin)
        os.makedirs(user)
        nat = U(0x500)

        def put(folder, m):   # (an added mod's characters run on a host: spec v0.23 B)
            mm, files = hosted(m) if folder == user else (m, {})
            open(os.path.join(folder, m["id"] + ".hodmod"), "wb").write(hodmod.build_patch(mm, files))
        put(builtin, manifest("nathan", [char(HN, "Nathan Graves", seat=13)], mod_uuid=nat))   # (as nathan.hodmod)
        put(user, manifest("alpha", [char(U(1), "Al")]))
        put(user, manifest("beta", [char(U(2), "Bea", seat=13)]))
        put(user, manifest("gamma", [char(U(3), "Gam"), char(U(4), "Gil", **{"def": "data/player/player_test14.def"})],
                           make={DEF: def_clone(), "data/player/player_test14.def": def_clone(14)}))
        put(builtin, fan({"character": U(3), "tested": 14}))   # (card-icon: a built-in feature)
        on = {k: {"enabled": True, "order": i} for i, k in enumerate(("nathan", "alpha", "beta", "gamma", "fan"))}
        store = {"hodmods.json": on}
        m = hodmods.Mods(builtin, data, lambda n, d: store.get(n, d), lambda n, v: store.__setitem__(n, v),
                         lambda c: tmp, lambda c: None, lambda c: [])
        hodmods.Mods.redirects_ready = classmethod(lambda cls: True)
        cfg = {"exe": os.path.join(tmp, "no.exe")}
        mods, stack = m.scan(cfg)
        by = {x["id"]: x for x in mods}
        st = {k: by[k]["status"] for k in by}
        check(st == {"nathan": "incompatible", "alpha": "compatible", "beta": "compatible", "gamma": "compatible",
                     "fan": "compatible"}, "four seats: Al, Bea, Gam and Gil seated; Nathan (last by uuid) left out "
              "(%s)" % {k: by[k]["reason"] for k in by})
        check("all character seats (12-15) are in use by Al, Bea, Gam, Gil" in by["nathan"]["reason"],
              "nathan: no seat left, the holders named (%s)" % by["nathan"]["reason"])
        check(stack.seats.numbers() == {U(1): 12, U(2): 13, U(3): 14, U(4): 15},
              "Al (first by uuid) the lowest free 12, Bea her preferred 13, Gam 14, Gil 15 (%s)" % stack.seats.numbers())
        check("preferred" not in by["beta"]["reason"], "beta got her preferred seat: no note (%s)" % by["beta"]["reason"])
        check(any("Bea (id 13 on this start)" in x for x in by["beta"]["changes"]), "beta's details: its id (%s)" %
              by["beta"]["changes"])
        check(not os.path.exists(m.identity_path) or "numbers" not in json.load(open(m.identity_path)) or
              charseats.KIND not in json.load(open(m.identity_path))["numbers"], "a scan writes no seats")
        m.save_seats(stack)
        cat = json.load(open(m.identity_path))
        check(cat["numbers"][charseats.KIND] == {U(1): 12, U(2): 13, U(3): 14, U(4): 15},
              "the start writes numbers.character (%s)" % cat["numbers"])
        check(identity.Catalog.load(m.identity_path).kind(U(3)) == charseats.KIND,
              "the catalog knows each mod's characters (the scan remembers them)")

        # alpha fails its own check: the scan runs again without it, and Nathan fits
        put(user, manifest("alpha", [char(U(1), "Al")], title="Broken Alpha"))
        CALLS.clear()
        mods, stack = m.scan(cfg)
        by = {x["id"]: x for x in mods}
        check(by["alpha"]["status"] == "incompatible" and by["gamma"]["status"] == "compatible" and
              by["fan"]["status"] == "compatible" and by["beta"]["status"] == "compatible" and
              by["nathan"]["status"] == "compatible",
              "alpha broken: again without it, Nathan on (%s)" % {k: by[k]["reason"] for k in by})
        check(stack.seats.numbers() == {U(3): 12, U(2): 13, U(4): 14, HN: 15},
              "Gam 12, Bea her preferred 13, Gil 14, Nathan 15 (his preferred 13 held) (%s)" % stack.seats.numbers())
        check(by["alpha"]["reason"] == "broken on purpose" and len(CALLS["alpha"]) == 2 and CALLS["alpha"][1] is None,
              "alpha keeps its own reason, checked without seats in the second pass")
        check("preferred seat 13 is held by Bea" in by["nathan"]["reason"], "Nathan's note: his preferred seat (%s)" %
              by["nathan"]["reason"])

        # an added mod with the compiled Nathan's (built-in) uuid: not on, and nothing else changes
        put(user, manifest("copy", [char(charseats.NATHAN, "Not Nathan")]))
        on.update(copy={"enabled": True, "order": 9})
        mods, stack = m.scan(cfg)
        by = {x["id"]: x for x in mods}
        check(by["copy"]["status"] == "incompatible" and "only the mods that come with the tools" in by["copy"]["reason"]
              and by["nathan"]["status"] == "compatible" and charseats.NATHAN not in stack.seats.at,
              "a copy of the compiled Nathan's uuid on an added mod: refused, Nathan on (%s)" % by["copy"]["reason"])

        # Nathan off: no seat is held for anyone (no pins); a mod naming the compiled Nathan can't be on
        on["nathan"]["enabled"] = on["copy"]["enabled"] = False
        put(builtin, fan({"character": charseats.NATHAN, "tested": 12}))
        mods, stack = m.scan(cfg)
        by = {x["id"]: x for x in mods}
        check(stack.seats.numbers() == {U(3): 12, U(2): 13, U(4): 14} and by["fan"]["status"] == "incompatible",
              "Nathan off: 12 is in use (Gam), fan (naming the compiled Nathan) not on (%s)" % by["fan"]["reason"])

        # Nathan seated, then not on for a later step's reason (his files from your own games not taken): the scan runs
        # again without him, and that reason, not "no seat in an earlier pass", is the one shown
        on["nathan"]["enabled"] = True
        put(builtin, fan({"character": U(3), "tested": 14}))

        class NotTaken:
            def status(self):
                return {"ready": False, "size": 0, "sources": [{"label": "CotM ROM", "required": True,
                                                                "state": "missing"}]}

            def reader(self):
                return None
        m.resources_of = lambda q: NotTaken() if q.id == "nathan" else None
        CALLS.clear()
        mods, stack = m.scan(cfg)
        by = {x["id"]: x for x in mods}
        check(by["nathan"]["status"] == "needs-files" and "CotM ROM" in by["nathan"]["reason"] and
              len(CALLS["nathan"]) == 2 and HN not in stack.seats.at,
              "Nathan needs his files: his own reason after the second pass, no seat kept (%s)" % by["nathan"]["reason"])
    finally:
        hodmods.hodmod.check, hodmods.playerhost.status = real, real_ph
        shutil.rmtree(tmp, ignore_errors=True)


def test_built():
    print("-- the built nathan.hodmod")
    path = os.path.join(os.path.dirname(HERE), "dana_mods", "nathan.hodmod")
    p = hodmod.Patch(path)
    c = (p.m.get("characters") or [{}])[0]   # (the host-only Nathan since the release after 0.5.5: seated per start)
    check(len(p.m.get("characters") or []) == 1 and c["uuid"] == "a7d99a26-f2e1-4c2b-b4da-0ab2b0cb0676" and
          c["pin"] is None and c["seat"] == 13 and c["package"] == "nathan-host" and
          c["def"] in p.m["packages"][0]["make"] and charseats.NATHAN not in [x["uuid"] for x in p.m["characters"]],
          "Nathan's entry: the host Nathan's stored uuid, no pin (seat 13 preferred), his def recipe (%s)" % c)


def main():
    test_block()
    test_refs()
    test_check()
    test_scan()
    test_built()
    print("\n%d failed" % len(FAILS) if FAILS else "\nall passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
