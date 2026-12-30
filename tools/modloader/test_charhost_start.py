"""The Mod Loader's Start with host characters (docs/research/CHARACTER_HOST_DESIGN.md §12d), outside the game:
a package re-seated to this start's seat (recipes.reseat, modpackage.reseat: the def-clone's seat and seat-named
fields, the menu art's seat, the seat_names files, the def's file name), the start's seat of a package
(modloader._start_seat), Start placing the character host (modloader._character_hosts over playerhost.ensure_host:
ready, building -> the start waits, failed / unusable -> refused), and H7's details (hodmods.hosts_for_page, the
CH-2 fallback line from hodproxy.log). Nothing is installed or built and the game is never started.
  .venv/Scripts/python.exe -I tools/modloader/test_charhost_start.py"""
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
from hodlib import modpackage, playerhost, recipes  # noqa: E402
from modloader import hodmods, modloader as ml  # noqa: E402
from modloader import test_charhost_mods as CM  # noqa: E402

FAILS = []
U = CM.U
HOST_DEF = CM.HOST_DEF   # (data/player/player_test13.def)


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def raises(fn, what, part="", errors=(modpackage.ModPackageError, recipes.RecipeError)):
    try:
        fn()
    except errors as e:
        check(part in str(e), "%s (%s)" % (what, e))
        return
    except Exception as e:  # noqa: BLE001
        check(False, "%s: raised %s: %s" % (what, type(e).__name__, e))
        return
    check(False, what + " (no error)")


PRE = "files/packages/ninja/"
FILES = {PRE + "data/opd/player/chost/p_body.opd": b"OPD", PRE + "data/sound/VX_CH.xsb": b"XSB",
         PRE + "data/sound/VX_CH.xwb": b"XWB", PRE + "data/misc.bin": b"M", "files/art/p.png": b"PNG"}


def spec(seat=13, **kw):
    make = {HOST_DEF: {"kind": "def-clone", "params": {"from": {"host": "simon"}, "seat": seat}},
            "data/menu/": {"kind": "nathan-menu-art", "params": {"files": {"nathan_menu_art.png": "files/art/p.png"},
                                                                 "seat": seat}}}
    return modpackage.parse([dict({"id": "ninja", "built_package": 17, "make": make, "seat_names": True}, **kw)],
                            set(FILES))[0]


def test_recipe_reseat():
    print("-- recipes.reseat")
    p = recipes.parse("def-clone", {"from": {"host": "simon"}, "seat": 13, "fields": {"hp": 400}})
    q = recipes.reseat("def-clone", p, 14)
    check(q["seat"] == 14 and [0x7C, "ascii:16", "chost14/p_ch14"] in q["set"] and
          [0x7C, "ascii:16", "chost13/p_ch13"] not in q["set"] and [0x20, "u16", 400] in q["set"],
          "a host def: the seat and its model folder follow, the mod's fields stay (%s)" % q["set"])
    check(p["seat"] == 13 and [0x7C, "ascii:16", "chost13/p_ch13"] in p["set"], "the parsed params are not changed")
    check(q == recipes.parse("def-clone", {"from": {"host": "simon"}, "seat": 14, "fields": {"hp": 400}}),
          "the same as parsing it for seat 14")
    plain = recipes.parse("def-clone", dict(CM.T.def_clone()["params"], set=[[0x20, "u16", 1]], seat=13))
    check(recipes.reseat("def-clone", plain, 15)["seat"] == 15, "a plain def-clone with a seat: the seat")
    noseat = recipes.parse("def-clone", CM.T.def_clone()["params"])
    check(recipes.reseat("def-clone", noseat, 15) is noseat, "a def-clone without a seat is left as it is")
    raises(lambda: recipes.reseat("def-clone", p, 16), "seat 16 refused", "12 to 15")


def test_package_reseat():
    print("-- modpackage.reseat")
    sp = spec()
    check(modpackage.reseat(sp, 13) is sp and modpackage.reseat(sp, None) is sp, "its own seat or none: the same spec")
    r = modpackage.reseat(sp, 14)
    check(r["seat"] == 14 and sp["seat"] == 13, "the new spec's seat (the old one kept)")
    check("data/player/player_test14.def" in r["make"] and HOST_DEF not in r["make"] and HOST_DEF in sp["make"],
          "the def named for the new seat (%s)" % sorted(r["make"]))
    d = r["make"]["data/player/player_test14.def"]["params"]
    check(d["seat"] == 14 and [0x7C, "ascii:16", "chost14/p_ch14"] in d["set"], "the def's seat and model folder")
    check(r["make"]["data/menu/"]["params"]["seat"] == 14, "the menu art's seat (its names: NN = 13)")
    check(r["seat_files"] == {"data/opd/player/chost/p_body.opd": "data/opd/player/chost14/p_ch14.opd",
                              "data/sound/VX_CH.xsb": "data/sound/VX_CH14.xsb",
                              "data/sound/VX_CH.xwb": "data/sound/VX_CH14.xwb"},
          "seat_names files at seat 14's names (%s)" % r["seat_files"])
    other = modpackage.parse([{"id": "ninja", "built_package": 17, "make": {
        "data/player/my_ninja.def": {"kind": "def-clone", "params": {"from": {"host": "simon"}, "seat": 13}}}}],
        set(FILES))[0]
    check(list(modpackage.reseat(other, 15)["make"]) == ["data/player/my_ninja.def"],
          "a def named otherwise keeps its name")
    out = modpackage.assemble(dict(r, make={}), FILES, None, 21)
    check(out.get("data/opd/player/chost14/p_ch14.opd") == b"OPD" and "data/opd/player/chost13/p_ch13.opd" not in out,
          "assemble puts the files at the new seat's names")
    pm = dict(sp, player_module={"dll": "data/player/dllTest13.dll"})
    check(modpackage.reseat(pm, 14) is pm, "a package with a player module of its own: as built")
    raises(lambda: modpackage.reseat(sp, 16), "seat 16 refused", "12-15")
    raises(lambda: modpackage.reseat(sp, True), "a bool seat refused", "12-15")
    clash = modpackage.parse([{"id": "ninja", "built_package": 17, "make": {
        HOST_DEF: {"kind": "def-clone", "params": {"from": {"host": "simon"}, "seat": 13}}}}],
        {PRE + "data/player/player_test14.def", PRE + "data/misc.bin"})[0]
    raises(lambda: modpackage.reseat(clash, 14), "a record name it carries already", "carries already")
    src = CM._simon_def()
    if src is None:
        print("skip the made record (no player_simon.def in the checkout)")
        return
    t = playerhost.host_template("simon")
    out = recipes.run("def-clone", d, lambda path: src if path == t["def"]["path"] else None, pkg=21)
    check(out[4:8] == (14).to_bytes(4, "big") and out[0x6C:0x7C].rstrip(b"\0") == b"Test14" and
          out[0x7C:0x8C].rstrip(b"\0") == b"chost14/p_ch14", "the made record: id 14, Test14, chost14/p_ch14")


def entry(seats, title="Ninja", mid="ninja", chars=None):
    m = CM.mod(chars=chars)
    return {"id": mid, "title": title, "version": 1, "patch": types.SimpleNamespace(m=m, id=mid),
            "check": {"plan": {"seats": seats}}}


def test_start_seat():
    print("-- modloader._start_seat")
    sp = {"id": "ninja"}
    check(ml._start_seat(entry({U(1): 14}), sp) == 14, "the plan's seat of the package's character")
    check(ml._start_seat(entry({}), sp) is None, "not seated: None")
    check(ml._start_seat(entry({U(1): 14}), {"id": "other"}) is None, "another package: None")
    check(ml._start_seat({"patch": types.SimpleNamespace(m={}), "check": {"plan": None}}, sp) is None,
          "no plan, no characters: None")


def test_character_hosts():
    print("-- modloader._character_hosts (Start places the host)")
    calls = []
    saved = (playerhost.ensure_host, modpackage.installed, playerhost.hosts_of_mod)
    answer = {"r": {"state": "ready", "text": ""}}

    def ensure_host(folder, hb, exe, content_dir, mod=None, then=None, cache=None, work=None):
        calls.append((folder, dict(hb), exe, content_dir, mod, then is not None))
        if isinstance(answer["r"], Exception):
            raise answer["r"]
        return answer["r"]
    playerhost.ensure_host = ensure_host
    modpackage.installed = lambda mk: {("ninja", "ninja"): {"folder": "C:/mk/HoDGameMod_21"}}
    try:
        cfg = {"exe": "C:/game/harmonyrecomp.exe"}
        m = entry({U(1): 14})
        wanted = [(m, {"id": "ninja"})]
        for state, text in (("ready", ""), ("building", "its character host is being built on this PC"),
                            ("failed", "its character host could not be built (x)"),
                            ("needs-kit", "its host can't be built on this PC (y)"), ("unusable", "needs Simon's DLC (package 15)")):
            answer["r"] = {"state": state, "text": text}
            calls[:] = []
            ml._PKG_BUILDING[:] = []
            notes, failed = [], []
            ml._character_hosts(cfg, wanted, "C:/mk", notes, failed)
            ok = len(calls) == 1 and calls[0][0] == "C:/mk/HoDGameMod_21" and calls[0][1] == {
                "host": "simon", "character": U(1), "seat": 14} and calls[0][3] == "C:/mk" and \
                calls[0][4] == ("ninja", 1) and calls[0][5]
            if state == "ready":
                check(ok and not failed and not notes, "ready: ensure_host asked for seat 14, nothing to say")
            else:
                msg = "Ninja: " + text
                check(ok and failed == [msg] and notes == [msg] and
                      (ml._PKG_BUILDING == [msg]) == (state == "building"),
                      "%s: the start %s (%s)" % (state, "waits" if state == "building" else "is refused", failed))
        answer["r"] = playerhost.PlayerHostError("boom")
        notes, failed = [], []
        ml._character_hosts(cfg, wanted, "C:/mk", notes, failed)
        check(failed == ["Ninja: its character host could not be put in place (boom)"], "an error: said (%s)" % failed)
        calls[:] = []
        notes, failed = [], []
        ml._character_hosts(cfg, [(m, {"id": "ninja"}), (m, {"id": "ninja2"})], "C:/mk", notes, failed)
        check(len(calls) == 1, "one mod with two packages: its hosts once")
        modpackage.installed = lambda mk: {}
        calls[:] = []
        ml._character_hosts(cfg, wanted, "C:/mk", [], [])
        check(not calls, "its package not installed (said by the install step): no host asked for")
        plain = entry({U(1): 14})
        plain["patch"].m.pop("behaviour")
        calls[:] = []
        ml._character_hosts(cfg, [(plain, {"id": "ninja"})], "C:/mk", [], [])
        check(not calls, "no host character: nothing")

        def bad(*_a, **_k):
            raise playerhost.PlayerHostError("character x: no seat 12-15 for its character host")
        playerhost.hosts_of_mod = bad
        failed = []
        ml._character_hosts(cfg, wanted, "C:/mk", [], failed)
        check(failed and "no seat 12-15" in failed[0], "hosts_of_mod refuses: the start is refused (%s)" % failed)
    finally:
        playerhost.ensure_host, modpackage.installed, playerhost.hosts_of_mod = saved
        ml._PKG_BUILDING[:] = []


def test_details():
    print("-- H7: hosts_for_page and the fallback line")
    p = CM.build(CM.mod())
    saved = (playerhost.pending_host, playerhost.runtime_of, modpackage.installed, playerhost._charhost, playerhost.builder_for)
    try:
        modpackage.installed = lambda mk: {("ninja", "ninja"): {"folder": "F"}}
        seen = []
        playerhost.pending_host = lambda folder, hb, exe, cache=None: seen.append((folder, hb["seat"])) or "placed"
        res = {"plan": {"seats": {U(1): 14}}}
        h = hodmods.Mods.hosts_for_page(p, res, "game.exe", os.path.dirname(HERE))
        check(len(h) == 1 and h[0]["character"] == "Ninja" and h[0]["host"] == "simon" and h[0]["seat"] == 14 and
              h[0]["dlc"] == 15 and h[0]["dlc_name"] == "Simon Belmont" and h[0]["state"] == "placed" and
              seen == [("F", 14)], "placed at this start's seat, Simon's DLC named (%s)" % h)
        playerhost.pending_host = lambda folder, hb, exe, cache=None: None
        playerhost.runtime_of = lambda exe: None
        check(hodmods.Mods.hosts_for_page(p, res, "other.exe", None)[0]["state"] == "unknown",
              "not OpenHoD: unknown")
        playerhost.runtime_of = lambda exe: "rt"

        class E(Exception):
            pass
        B = types.SimpleNamespace(HostBuildError=E, template_module=lambda t, read: b"")
        real = saved[3]()[0]
        playerhost._charhost = lambda: (real, B)
        playerhost.builder_for = lambda rt, fresh=False: ({"source": "root"}, "")
        check(hodmods.Mods.hosts_for_page(p, {"plan": None}, "game.exe", None)[0]["state"] == "unbuilt",
              "the DLC is here: Start builds it")
        playerhost.builder_for = lambda rt, fresh=False: (None, "no compiler")
        h = hodmods.Mods.hosts_for_page(p, {"plan": None}, "game.exe", None)[0]
        check(h["state"] == "no-builder" and h["why"] == "its host can't be built on this PC (no compiler)", "nothing here builds it: never promised (%s)" % h)

        def missing(t, read):
            raise E("needs Simon's DLC (package 15) for its character host")
        B.template_module = missing
        h = hodmods.Mods.hosts_for_page(p, {"plan": None}, "game.exe", None)[0]
        check(h["state"] == "no-dlc" and "package 15" in h["why"] and h["seat"] is None, "no DLC: said (%s)" % h)
        check(hodmods.Mods.hosts_for_page(CM.build(CM.mod(make={HOST_DEF: CM.T.def_clone()},
                                                          bh_chars={"friend": {"character": U(1)}})), None,
                                          "game.exe", None) == [], "no host characters: []")
    finally:
        playerhost.pending_host, playerhost.runtime_of, modpackage.installed, playerhost._charhost, playerhost.builder_for = saved
    fb = hodmods.Mods.parse_fallback([
        "ninja: budget peak: owner=player 1 pct=12 top=x",
        "ninja: scripts stopped; playing on the host's own moves (lua error: attempt to call nil)",
        "ninja: scripts stopped; playing on the host's own moves",
        "behaviour: other: scripts stopped; playing on the host's own moves",
        "third: scripts stopped; playing on the host's own movesX"])
    check(fb == {"ninja": {"why": "lua error: attempt to call nil"}, "other": {"why": ""}},
          "the fallback lines: the first per mod, with its reason (%s)" % fb)


def test_scan_seat12():
    print("-- the scan: two host characters preferring 13, one forced onto 12 (the lowest free: seat 12 pooled after 0.7.1) and re-seated")
    import shutil
    import tempfile
    from hodlib import hodmod
    T = CM.T
    tmp = tempfile.mkdtemp(prefix="chost_start_")
    real = (hodmods.hodmod.check, hodmods.playerhost.status, hodmods.playerhost.pending_host, hodmods.Mods._proxy_log)
    hodmods.hodmod.check = T.fake_check
    hodmods.playerhost.status = lambda *a, **k: None
    hodmods.playerhost.pending_host = lambda folder, hb, exe, cache=None: "cached"
    hodmods.Mods._proxy_log = classmethod(lambda cls, exe: ({}, {}, {"ninja": {"why": "lua error"}}))
    try:
        builtin, data = os.path.join(tmp, "builtin"), os.path.join(tmp, "data")
        user = os.path.join(data, "hodmods")
        os.makedirs(builtin)
        os.makedirs(user)

        def put(m):
            open(os.path.join(user, m["id"] + ".hodmod"), "wb").write(
                hodmod.build_patch(m, {"files/behaviour/ninja.lua": b"-- ninja\n"}))
        put(CM.mod())
        later = CM.mod()
        later.update(id="later", uuid=U(0x950))
        later["packages"][0]["uuid"] = U(0x951)
        later["characters"][0]["uuid"] = later["behaviour"]["characters"]["ninja"]["character"] = U(4)
        put(later)
        store = {"hodmods.json": {k: {"enabled": True, "order": i} for i, k in enumerate(("ninja", "later"))}}
        m = hodmods.Mods(builtin, data, lambda n, d: store.get(n, d), lambda n, v: store.__setitem__(n, v),
                         lambda c: tmp, lambda c: None, lambda c: [])
        hodmods.Mods.redirects_ready = classmethod(lambda cls: True)
        mods, stack = m.scan({"exe": os.path.join(tmp, "no.exe")})
        by = {x["id"]: x for x in mods}
        check(stack.seats.at.get(U(1)) == 13 and stack.seats.at.get(U(4)) == 12,
              "ninja keeps 13, later gets 12 (%s)" % stack.seats.at)
        h = by["later"]["hosts"]
        check(len(h) == 1 and h[0]["seat"] == 12 and h[0]["state"] == "cached" and h[0]["dlc"] == 15,
              "later's details: on the Simon host at id 12, built (%s)" % h)
        check(by["ninja"]["fallback"] == {"why": "lua error"} and by["later"]["fallback"] is None,
              "the fallback line: on its own mod only")
        sp = by["later"]["patch"].m["packages"][0]
        check(sp["seat"] == 13 and ml._start_seat(by["later"], sp) == 12, "its package was made for 13; this start: 12")
        r = modpackage.reseat(sp, ml._start_seat(by["later"], sp))
        d = r["make"].get("data/player/player_test12.def")
        check(d is not None and d["params"]["seat"] == 12 and [0x7C, "ascii:16", "chost12/p_ch12"] in d["params"]["set"],
              "re-seated for the start: player_test12.def, seat 12, chost12/p_ch12")
        check(modpackage.reseat(by["ninja"]["patch"].m["packages"][0], ml._start_seat(by["ninja"], sp)) is
              by["ninja"]["patch"].m["packages"][0], "ninja at its own seat: its package as made")
        import json
        json.dumps(hodmods.Mods.public(mods))
        check(True, "the scan's list stays JSON for the page")
    finally:
        (hodmods.hodmod.check, hodmods.playerhost.status, hodmods.playerhost.pending_host,
         hodmods.Mods._proxy_log) = real
        shutil.rmtree(tmp, ignore_errors=True)


def test_scan_weapon_clash():
    print("-- the scan: two host mods choosing one weapon index (CHARACTER_HOST_DESIGN.md §12g)")
    import shutil
    import tempfile
    from hodlib import hodmod
    T = CM.T
    tmp = tempfile.mkdtemp(prefix="chost_clash_")
    real = (hodmods.hodmod.check, hodmods.playerhost.status, hodmods.playerhost.pending_host, hodmods.Mods._proxy_log,
            hodmods.Mods.__dict__.get("redirects_ready"))
    hodmods.hodmod.check = T.fake_check
    hodmods.playerhost.status = lambda *a, **k: None
    hodmods.playerhost.pending_host = lambda folder, hb, exe, cache=None: "cached"
    hodmods.Mods._proxy_log = classmethod(lambda cls, exe: ({}, {}, {}))
    try:
        builtin, data = os.path.join(tmp, "builtin"), os.path.join(tmp, "data")
        user = os.path.join(data, "hodmods")
        os.makedirs(builtin)
        os.makedirs(user)

        def host_mod(mid, n, first):
            m = CM.mod(make={HOST_DEF: {"kind": "def-clone", "params": {"from": {"host": "simon"}, "seat": 13}},
                             "data/item/weaponset_dlc17.dat": {"kind": "table-row", "params": {
                                 "from": {"host": "simon"}, "seat": 13, "first": first}}})
            m.update(id=mid, title=mid.title(), uuid=U(0x960 + 2 * n))
            m["packages"][0]["uuid"] = U(0x961 + 2 * n)
            m["characters"][0]["uuid"] = m["behaviour"]["characters"]["ninja"]["character"] = U(20 + n)
            open(os.path.join(user, mid + ".hodmod"), "wb").write(
                hodmod.build_patch(m, {"files/behaviour/ninja.lua": b"-- ninja\n"}))
        host_mod("first", 0, 200)
        host_mod("second", 1, 200)
        host_mod("third", 2, 201)
        store = {"hodmods.json": {k: {"enabled": True, "order": i} for i, k in enumerate(("first", "second", "third"))}}
        m = hodmods.Mods(builtin, data, lambda n, d: store.get(n, d), lambda n, v: store.__setitem__(n, v),
                         lambda c: tmp, lambda c: None, lambda c: [])
        hodmods.Mods.redirects_ready = classmethod(lambda cls: True)
        mods, _stack = m.scan({"exe": os.path.join(tmp, "no.exe")})
        by = {x["id"]: x for x in mods}
        why = by["second"].get("reason") or ""
        check(by["second"]["status"] == "incompatible" and "weapon index 200" in why and "First's" in why,
              "the second mod with weapon index 200 can't be on, naming the first (%s: %s)" % (
                  by["second"]["status"], why))
        check(by["first"]["status"] != "incompatible" and by["third"]["status"] != "incompatible",
              "the first keeps 200; a third with 201 is on (%s, %s: %s)" % (
                  by["first"]["status"], by["third"]["status"], by["third"].get("reason")))
        store["hodmods.json"]["first"]["enabled"] = False
        mods, _stack = m.scan({"exe": os.path.join(tmp, "no.exe")})
        by = {x["id"]: x for x in mods}
        check(by["second"]["status"] != "incompatible", "with the first off, the second takes 200 (%s: %s)" % (
            by["second"]["status"], by["second"].get("reason")))
    finally:
        (hodmods.hodmod.check, hodmods.playerhost.status, hodmods.playerhost.pending_host,
         hodmods.Mods._proxy_log) = real[:4]
        if real[4] is not None:
            hodmods.Mods.redirects_ready = real[4]
        elif "redirects_ready" in hodmods.Mods.__dict__:
            delattr(hodmods.Mods, "redirects_ready")
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    test_recipe_reseat()
    test_package_reseat()
    test_start_seat()
    test_character_hosts()
    test_details()
    test_scan_seat12()
    test_scan_weapon_clash()
    print("\n%d failure(s)" % len(FAILS))
    for f in FAILS:
        print("  FAIL " + f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
