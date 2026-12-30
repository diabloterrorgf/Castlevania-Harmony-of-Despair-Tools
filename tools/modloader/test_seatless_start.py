"""Seatless characters on OpenHoD "char-modules" (docs/research/OPENHOD_CHAR_MODULES.md T-1..T-8, T-11; row
T-recomp-fork-uuid-char-seatless), outside the game: a seatless package (modpackage.seatless: its def by tag, the
def's id placeholder and H<template> module name, its body/banks at tag names, its pages renamed, its menu art by
uuid, no stand-in module file), the Mod Loader's seatless start pieces (hodmods.char_seats with the feature, the
package's declaration, modules.txt lines, behaviour lines) and the proxy route unchanged. Nothing is installed or
built and the game is never started.
  py -3 -I tools/modloader/test_seatless_start.py"""
import glob
import json
import os
import shutil
import struct
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
from hodlib import charmodules as cm, forkchars, identity, modpackage, playerhost, recipes  # noqa: E402
from hodlib import gamefiles  # noqa: E402
from modloader import test_charhost_mods as CM  # noqa: E402
from modloader import test_charhost_start as CS  # noqa: E402

FAILS = []
U = CM.U


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def raises(fn, what, part=""):
    try:
        fn()
    except (modpackage.ModPackageError, recipes.RecipeError, cm.CharModuleError) as e:
        check(part in str(e), "%s (%s)" % (what, e))
        return
    except Exception as e:  # noqa: BLE001
        check(False, "%s: raised %s: %s" % (what, type(e).__name__, e))
        return
    check(False, what + " (no error)")


def test_package():
    print("-- modpackage.seatless")
    u = U(1)
    tg = cm.tag(u)
    sp = CS.spec()
    s = modpackage.seatless(sp, u, "simon")
    df = "data/player/player_c%s.def" % tg
    check(df in s["make"] and not any("player_test" in k for k in s["make"]), "its def named by tag (%s)" %
          sorted(s["make"]))
    d = s["make"][df]["params"]
    check(d["parking"] == modpackage.SEATLESS_DEF_ID == 32 and d["module_name"] == "Hsimon" and
          [0x7C, "ascii:16", "c/p_c%s" % tg] in d["set"], "the record: id 32, Hsimon, c/p_c<TAG> (%s)" % d["set"])
    check(s["seat_files"] == {"data/opd/player/chost/p_body.opd": "data/opd/player/c/p_c%s.opd" % tg,
                              "data/sound/VX_CH.xsb": "data/sound/VX_C%s.xsb" % tg,
                              "data/sound/VX_CH.xwb": "data/sound/VX_C%s.xwb" % tg},
          "seat_names files at tag names (%s)" % s["seat_files"])
    check(not any(str(n) in json.dumps(s["seat_files"]) for n in (12, 13, 14, 15)), "no seat number in any name")
    check(s["seatless"]["tag"] == tg and s["seatless"]["template"] == "simon", "the spec says it is seatless")
    check(modpackage.seatless(dict(sp, player_module={"dll": "x"}), u, "simon")["make"] == sp["make"],
          "an own player module's package: as made (T-4 is its own path)")
    raises(lambda: modpackage.seatless(sp, u, "nathan"), "an unknown template refused", "template")
    art = modpackage.seatless_art({"data/menu/ui_face12.dds": b"F", "data/menu/ui_face11.dds": b"X",
                                   "data/other.bin": b"O"}, s)
    check(art == {"data/menu/chara/%s/ui_face.dds" % identity.compact(u): b"F", "data/menu/ui_face11.dds": b"X",
                  "data/other.bin": b"O"}, "menu art of seat 13 (NN 12) into data/menu/chara/<uuid32>/<kind>.dds, "
          "the name an older build looks up (%s)" % sorted(art))
    art = modpackage.seatless_art({"data/menu/%s12.dds" % k: k.encode() for k in ("chara_SEL", "ui_chara", "g_face")},
                                  s)
    check(sorted(art) == ["data/menu/chara/%s/%s.dds" % (identity.compact(u), k)
                          for k in ("chara_SEL", "g_face", "ui_chara")], "every kind by its name (%s)" % sorted(art))
    short = modpackage.seatless(sp, u, "simon", True)
    art = modpackage.seatless_art({"data/menu/%s12.dds" % k: k.encode() for k in ("chara_SEL", "g_face")}, short)
    check(sorted(art) == ["data/menu/chara/c%s_%s.dds" % (tg, k) for k in ("chara_SEL", "g_face")] and
          short["make"] == s["make"] and short["seat_files"] == s["seat_files"],
          "a build that lists char-art-names: by the tag, the rest the same (%s)" % sorted(art))
    check(modpackage.seatless_art({"a": b"A"}, sp) ==
          {"a": b"A"} and modpackage.seatless_body({"a": b"A"}, sp) == {"a": b"A"}, "a seated package: as made")
    opd = os.path.join(os.path.dirname(TOOLS), "game", "game-data", "data", "gimmick", "ahiru", "p_drift.opd")
    if os.path.isfile(opd):
        real = open(opd, "rb").read()
        pre = "files/packages/ninja/data/opd/player/chost/"
        bare = dict(CS.FILES, **{pre + "p_body.opd": real})
        one = dict(s, own=["data/opd/player/chost/p_body.opd"], make={})
        check("invisible" in modpackage.own_body_problem(one, bare), "a body without its pages and palette: the scan can say why")
        check(not modpackage.own_body_problem(dict(one, make={"data/opd/player/chost/": {}}), bare) and
              not modpackage.own_body_problem(dict(one, player_module={"dll": "x"}), bare),
              "files made beside the body, an own player module: not the scan's to say")
        c_opd = "data/opd/player/c/p_c%s.opd" % tg
        for left, what in (("c_drift.col", "pages"), ("f_drift.csr", "palette")):
            b = modpackage.seatless_body({c_opd: real, "data/opd/player/c/" + left: b"X"}, s)
            check("invisible" in modpackage.body_problem(b, c_opd), "a made body without its %s: said" % what)
        files = dict(bare, **{pre + "c_drift.col": b"C", pre + "f_drift.csr": b"P"})
        long_opd = os.path.join(os.path.dirname(opd), "..", "bbrock", "p_hd_bbrock00.opd")
        if os.path.isfile(long_opd):   # (page names of 17 letters: never renamed, so nothing can be missed under a new name)
            kept = {c_opd: open(long_opd, "rb").read(), "data/opd/player/c/c_hd_bbrock00.col": b"C"}
            check(not modpackage.body_problem(kept, c_opd), "a body whose page names are too long to rename: taken")
        at = "data/opd/player/chost/"
        full = dict(s, make={}, own=list(s["own"]) + [at + "c_drift.col", at + "f_drift.csr"], seat_files=dict(
            s["seat_files"], **{at + n: "data/opd/player/c/" + n for n in ("c_drift.col", "f_drift.csr")}))
        out = modpackage.assemble(full, files, None, 21)
        check("data/opd/player/c/p_c%s.opd" % tg in out and not any("chost" in k or "13" in k.rpartition("/")[2]
                                                                    for k in out),
              "assemble puts its files at tag names only (%s)" % sorted(out))
        body = modpackage.seatless_body({"data/opd/player/c/p_c%s.opd" % tg: real,
                                         "data/opd/player/c/c_drift.col": b"C",
                                         "data/opd/player/c/f_drift.csr": b"P"}, s)
        rest = sorted(k.rpartition("/")[2] for k in body if not k.endswith(".opd"))
        check(len(body) == 3 and all(x.startswith(tg) and len(x) <= 15 for x in rest) and
              {x[-4:] for x in rest} == {".col", ".csr"},
              "pages and palette renamed <TAG><nnn> within 15 letters (%s)" % sorted(body))
        check(not modpackage.body_problem(body, c_opd), "a whole body: nothing to say")
        for blob in (real[:200], b""):
            modpackage.body_problem({c_opd: blob}, c_opd)   # (raises: the scan would stop)
        print("ok   a cut file: no exception")
    else:
        print("skip the body pages (no game data in the checkout)")
    src = CM._simon_def()
    if src is None:
        print("skip the made record (no player_simon.def in the checkout)")
        return
    t = playerhost.host_template("simon")
    rec = recipes.run("def-clone", d, lambda path: src if path == t["def"]["path"] else None, pkg=21)
    check(rec[4:8] == (32).to_bytes(4, "big") and rec[0x6C:0x7C].rstrip(b"\0") == b"Hsimon" and
          rec[0x7C:0x8C].rstrip(b"\0") == ("c/p_c%s" % tg).encode(), "the made record: id 32, Hsimon, c/p_c<TAG>")


def test_decl():
    print("-- the package's declaration (T-6)")
    u = U(1)
    sp = CS.spec()
    s = modpackage.seatless(sp, u, "simon")
    chars = [{"uuid": u, "name": "Ninja", "package": "ninja", "def": CS.HOST_DEF}]
    b = forkchars.package_ids(s, chars, sp, extra={u: cm.decl_extra(u, "simon")})
    v = json.loads(b)
    c = v["characters"][0]
    check(c["def"] == "data/player/player_c%s.def" % cm.tag(u) and c["module"] == {"template": "simon"} and
          c["tag"] == cm.tag(u), "openhod_ids.json: def by tag, module, tag (%s)" % c)
    # (T-9: the host weapon row's items, through the real parse and the seatless make, as the Mod Loader passes them)
    wp = modpackage.parse([{"id": "ninja", "built_package": 17, "seat_names": True, "make": {
        CS.HOST_DEF: {"kind": "def-clone", "params": {"from": {"host": "simon"}, "seat": 13}},
        "data/item/weaponset_dlc17.dat": {"kind": "table-row", "params": {
            "from": {"host": "simon"}, "seat": 13, "first": 201}}}}], set(CS.FILES))[0]
    ws = modpackage.seatless(wp, u, "simon")
    wc = [dict(chars[0], equips={"like": str(identity.official("character", 15))})]
    wv = json.loads(forkchars.package_ids(ws, wc, wp, extra={u: cm.decl_extra(u, "simon")}))
    check(wv.get("items") == [{"id": 0x33 + 201, "uuid": identity.host_item(u, 0), "name": "host weapon"}] and
          identity.host_item(u, 0) in wv["characters"][0]["equips"]["items"],
          "a seatless package's host weapon row: declared in items and in the character's equips (%s)" % wv.get("items"))
    b2 = forkchars.package_ids(sp, chars, sp)
    check(json.loads(b2)["characters"][0]["def"] == CS.HOST_DEF and "module" not in json.loads(b2)["characters"][0],
          "without extra: the seat route's declaration as before")


def test_seats():
    print("-- charmodules.seatless_seats (T-1, T-8)")

    def V(n):   # (UUIDs whose tags differ: CM.U's all share 00000000)
        return "%08x-0000-4000-8000-%012x" % (0x10000000 + n * 0x00F00F01, n)
    from hodlib import charseats
    w = [(U(0x900 + i), "m%d" % i, [{"uuid": V(i * 10 + j), "name": "c%d" % j} for j in range(1, 6)])
         for i in range(1, 5)]
    tm = {V(i * 10 + j): ("simon", "maria", "soma")[j % 3] for i in range(1, 5) for j in range(1, 6)}
    s = cm.seatless_seats(w, tm)
    check(len(s.owner) == 20 and not s.errors and not s.at and s.numbers() == {} and s.seatless,
          "20 characters on, 5 per mod, no seats")
    check(len(s.images) == 3 and len(set(s.bases.values())) == 3, "3 templates: 3 images, 3 bases")
    ref = {"character": V(11), "as": "base", "plus": 4}
    chars = w[0][2]
    check(s.resolve(ref, U(0x901), chars, "x") == s.base_of(V(11)) + 4, "a base reference: the image base + plus")
    check(s.resolve({"character": V(11), "as": "bit"}, U(0x901), chars, "x") == 0 and s.bits[-1][1] == identity.parse(V(11)),
          "a bit reference: 0, recorded for equips")
    try:
        s.resolve({"character": V(11), "as": "id"}, U(0x901), chars, "x")
        check(False, "an id reference: no error")
    except charseats.SeatError as e:
        check("game API" in str(e), "an id reference refused (%s)" % e)
    s2 = cm.seatless_seats(w + [(U(0x9FF), "own", [{"uuid": V(99), "name": "Own"}])], tm)
    check(U(0x9FF) in s2.errors and "own player module" in s2.errors[U(0x9FF)] and len(s2.owner) == 20,
          "a character with its own module: its mod refused (T-4 not built)")
    from modloader import hodmods
    found = [(None, False, (type("P", (), {"id": "m%d" % i, "uuid": mu, "m": {"title": t, "characters": cs}})(),
                            None, True)) for i, (mu, t, cs) in enumerate(w)]
    saved = {"m%d" % i: {"enabled": True} for i in range(len(w))}
    real = hodmods.hodmod.host_characters
    hodmods.hodmod.host_characters = lambda m: [{"uuid": c["uuid"], "host": tm[c["uuid"]]} for c in m["characters"]]
    try:
        h = hodmods.Mods.__new__(hodmods.Mods)
        got = h.char_seats(found, saved, seatless=True)
        gany = h.char_seats(found, saved, seatless=True, anywhere=True)
    finally:
        hodmods.hodmod.host_characters = real
    check(getattr(got, "seatless", False) and len(got.owner) == 20 and not got.errors,
          "hodmods.char_seats(seatless=True): every character on (%s)" % got.errors)
    check(cm.ANY not in got.bases.values() and len(got.images) == 3,
          "char_seats(seatless=True): the images' bases are player slots")
    check(getattr(gany, "seatless", False) and len(gany.owner) == 20 and not gany.errors and len(gany.images) == 3
          and set(gany.bases.values()) == {cm.ANY}, "hodmods.char_seats(anywhere=True): every image's base is ANY")
    check(not hodmods.Mods.seatless({}), "no exe: the seat route")
    old = cm.TOOLS_READY
    try:
        cm.TOOLS_READY = False
        check(not hodmods.Mods.seatless({"exe": "x"}), "tools not ready: the seat route on every install")
    finally:
        cm.TOOLS_READY = old


def test_wiring():
    print("-- the start's wiring (gate, save_seats, package declaration, T-8 items, E-3 values)")
    from modloader import hodmods
    from modloader import modloader as ML
    old, real = cm.TOOLS_READY, hodmods.Mods.fork_has
    try:
        cm.TOOLS_READY = True
        hodmods.Mods.fork_has = classmethod(lambda cls, cfg, name: False)
        check(not hodmods.Mods.seatless({"exe": "x"}), "tools ready, a stamp without char-modules: the seat route")
        hodmods.Mods.fork_has = classmethod(lambda cls, cfg, name: name == cm.FEATURE)
        check(hodmods.Mods.seatless({"exe": "x"}), "tools ready, a stamp with char-modules: seatless")
    finally:
        cm.TOOLS_READY, hodmods.Mods.fork_has = old, real
    d = tempfile.mkdtemp(prefix="seatless_")
    try:
        exe = os.path.join(d, "game", "harmonyrecomp.exe")
        os.makedirs(os.path.dirname(exe))
        idp = os.path.join(d, "identity.json")
        cat = {"version": 1, "numbers": {"character": {U(1): 13, U(2): 14}}}
        with open(idp, "w", encoding="utf-8") as f:
            json.dump(cat, f)
        before = open(idp, "rb").read()
        h = hodmods.Mods.__new__(hodmods.Mods)
        h.identity_path = idp
        st = type("S", (), {})()
        st.seats = cm.SeatlessSeats()
        h.save_seats(st, {"exe": exe})
        lp = cm.legacy_seats_path(exe)
        got = json.load(open(lp, encoding="utf-8"))
        check(got["seats"] == {identity.parse(U(1)): 13, identity.parse(U(2)): 14} and open(idp, "rb").read() == before,
              "save_seats seatless: legacy_seats.json written from numbers.character, identity.json unchanged")
        with open(idp, "w", encoding="utf-8") as f:
            json.dump({"version": 1, "numbers": {"character": {U(3): 15}}}, f)
        h.save_seats(st, {"exe": exe})
        check(json.load(open(lp, encoding="utf-8")) == got, "… written once: a later start keeps the first map")
    finally:
        shutil.rmtree(d, ignore_errors=True)
    u = identity.parse(U(1))
    it = "%08x-1111-4111-8111-111111111111" % 7
    m = {"id": "ninja", "check": {"plan": {"seatless": {u: "simon"}, "seatless_items": {u: [it]}}},
         "patch": type("P", (), {"m": {"characters": [{"uuid": u, "package": "ninja",
                                                        "equips": {"like": U(5), "items": [U(6)]}}]}})()}
    sl = ML._start_seatless(m, {"id": "ninja"})
    check(sl == (u, "simon") and ML._start_seatless(m, {"id": "other"}) is None, "_start_seatless by package")
    ex = ML._seatless_extra(m, sl)[u]
    check(ex["module"] == {"template": "simon"} and ex["equips"]["like"] == U(5)
          and ex["equips"]["items"] == sorted([identity.parse(U(6)), identity.parse(it)]),
          "_seatless_extra: decl_extra plus the items naming it in equips.items (%s)" % ex.get("equips"))
    m["check"]["plan"]["seatless_items"] = {}
    check("equips" not in ML._seatless_extra(m, sl)[u], "no items: equips as the manifest's (left to forkchars)")
    import struct
    row = bytearray(150)
    struct.pack_into(">I", row, 0x54 + 4 * 3, 0xFFFFFF2C)   # (Julius, id 4: his own sprite slot)
    table = b"WEPN" + struct.pack(">III", 3, 1, 0x91) + bytes(row)
    files = {"data/item/weaponset_dlc21.dat": table}
    check(cm.host_values_from_files("shanoa", files) == {"weapon_index": 0x91}
          and cm.host_values_from_files("fuma", files) == {"weapon_index": 0x91}
          and cm.host_values_from_files("julius", files) == {"whip_sprite": 0x2C}
          and cm.host_values_from_files("simon", files) == {} and cm.host_values_from_files("shanoa", {}) == {},
          "host_values from the package's weapon table (E-3)")
    from hodlib import itemslots
    s = cm.seatless_seats([(U(0x901), "m", [{"uuid": U(1), "name": "a"}])], {identity.parse(U(1)): "simon"})
    sl_ = type("Sl", (), {})()
    sl_.items = {it: {"id": "sword", "characters": [{"character": U(1)}]}}
    sl_.owner, sl_.errors, sl_.bits, sl_.by_equips = {it: U(0x901)}, {}, {}, set()
    sl_.mod_error = lambda mod, why: sl_.errors.setdefault(mod, why)
    itemslots.seat_bits(sl_, s, {U(0x901): [{"uuid": U(1), "name": "a"}]})
    check(sl_.bits == {it: 0} and sl_.by_equips == {it} and s.equip_items == {identity.parse(U(1)): [identity.parse(it)]},
          "seat_bits seatless: no bit, the item in the character's equip_items (T-8)")


def test_voice():
    print("-- seatless_voice (cues and bank names by tag)")
    from hodlib import xact
    d = os.path.join(os.path.dirname(TOOLS), "game", "game-data", "data", "sound")
    if not os.path.isfile(os.path.join(d, "VX_SOMA.xsb")):
        print("skip  no game VX_SOMA bank in the development checkout")
        return
    u = U(1)
    tg = cm.tag(u)
    sb = xact.read_soundbank(open(os.path.join(d, "VX_SOMA.xsb"), "rb").read(), check_crc=False)
    for i, c in enumerate(sb.cues):   # (as host-voice-bank leaves it for seat 13)
        c.name = "VX_C13_A%03d" % i
    sb.cues[0].name, sb.cues[1].name, sb.cues[2].name = "VX_CH13_DAM", "VX_CH134_DAM", "VX_C131_ATK1"
    sb.name, sb.wavebank_names = "VX_CH13", ["VX_CH13"]
    xwb = open(os.path.join(d, "VX_SOMA.xwb"), "rb").read()
    s = modpackage.seatless(CS.spec(), u, "simon")
    out = {"data/sound/VX_C%s.xsb" % tg: xact.write_soundbank(sb), "data/sound/VX_C%s.xwb" % tg: xwb, "x": b"X"}
    got = modpackage.seatless_voice(out, s)
    nb = xact.read_soundbank(got["data/sound/VX_C%s.xsb" % tg], check_crc=False)
    names = [c.name for c in nb.cues]
    check(names[:3] == ["VX_C%s_DAM" % tg, "VX_C%s4_DAM" % tg, "VX_C%s1_ATK1" % tg]
          and all(n.startswith("VX_C%s_" % tg) for n in names[3:])
          and nb.name == "VX_C%s" % tg and nb.wavebank_names == ["VX_C%s" % tg] and got["x"] == b"X",
          "the bank's cues VX_C<TAG>_<suffix> and its names VX_C<TAG> (%s)" % names[:3])
    check(xact.read_wavebank(got["data/sound/VX_C%s.xwb" % tg]).name == "VX_C%s" % tg, "the wave bank's name")
    check(modpackage.seatless_voice(out, CS.spec()) == out, "a seated package: as made")


def test_seat_edits():
    print("-- table-bits that write a seat's bit on a seatless start (B-fork-seatless-bit-overlay)")
    u = identity.parse(U(1))
    like = identity.official("character", 10)
    o = {"id": "equip-bits-guardset", "build": {"kind": "table-bits"}, "raw_params": {
        "test": 512, "set": {"character": u, "as": "bit"}, "copy": {"index": {"character": u, "as": "index"}}}}
    check(len(cm.seat_edit_refs(o)) == 2, "its bit and index references")
    check(cm.seat_edit_refs({"build": {"kind": "table-bits"}, "raw_params": None}) == [] and
          cm.seat_edit_refs(dict(o, build={"kind": "table-row"})) == [], "no reference, or another recipe: none")
    own = [{"uuid": u, "equips": {"like": like}}]
    check(cm.seat_edit_covered(o, own), "equips.like the character whose bit the table is tested for: covered")
    check(not cm.seat_edit_covered(o, [{"uuid": u}]) and not cm.seat_edit_covered(o, []) and
          not cm.seat_edit_covered(dict(o, raw_params=dict(o["raw_params"], test=1)), own),
          "no equips, another mod's character, or another character's rows: not covered (a note)")
    # equips.items / kinds that hold what the overlay opens (a made-up sub-weapon table: rows 0 and 2 are Simon's)
    from hodlib import itemslots
    k = itemslots.KINDS["subweapon"]
    rows = [bytearray(k.size) for _ in range(3)]
    for n, mask in ((0, 512), (1, 1), (2, 513)):
        struct.pack_into(">I", rows[n], k.mask, mask)
    table = b"SWPN" + struct.pack(">III", 3, 3, 4) + b"".join(rows)   # (first index 4)
    s = {"id": "s", "target": "data/player/subweaponset.dat", "build": {"kind": "table-bits"}, "raw_params": {
        "size": k.size, "offset": k.mask, "type": "u32", "test": 512, "set": {"character": u, "as": "bit"},
        "expect_rows": 2}}
    want = [identity.official("item", k.base + i) for i in (4, 6)]
    check(cm.seat_edit_items(s, lambda t: table) == want, "the items it opens, by UUID")
    check(cm.seat_edit_items(dict(s, raw_params=dict(s["raw_params"], expect_rows=3)), lambda t: table) is None and
          cm.seat_edit_items(s, lambda t: None) is None and
          cm.seat_edit_items(dict(s, raw_params=dict(s["raw_params"], offset=0)), lambda t: table) is None,
          "not told: other rows than expected, no file, another field")
    check(cm.seat_edit_items(dict(s, raw_params=dict(s["raw_params"], skip=[0], expect_rows=1)), lambda t: table)
          == want[1:], "a skipped row is not opened")
    check(cm.seat_edit_covered(s, [{"uuid": u, "equips": {"items": want}}], lambda t: table) and
          cm.seat_edit_covered(s, [{"uuid": u, "equips": {"kinds": ["subweapon"]}}], lambda t: table),
          "equips that list them all, or their kind: covered")
    check(not cm.seat_edit_covered(s, [{"uuid": u, "equips": {"items": want[:1]}}], lambda t: table) and
          not cm.seat_edit_covered(s, [{"uuid": u, "equips": {"items": want}}], lambda t: None) and
          not cm.seat_edit_covered(s, [{"uuid": u, "equips": {"kinds": ["armor"]}}], lambda t: table),
          "one missing, the file not here, or another kind: not covered")


def test_menu_rows():
    print("-- menu_icons / menu_labels name a character by UUID on a seatless start (B-ml-nathan-menu-icon-refused)")
    from hodlib import charseats, hodmod
    exe = gamefiles.TEST_EXE
    content = glob.glob(gamefiles.PACKAGES)
    if not os.path.isfile(exe) or not content:
        print("skip (no game in the checkout)")
        return
    u = identity.parse(U(1))

    def made(chars, seat=13):
        m = CM.mod()
        m.update(gamefiles.old_builds())
        if seat is None:
            del m["characters"][0]["seat"]
        m["behaviour"]["menu_icons"] = [{"slot": "enchanted", "characters": chars, "frame": 180, "dim_frame": 181}]
        m["behaviour"]["menu_labels"] = [{"slot": "rb", "characters": chars, "text": "Card"}]
        return CM.build(m)

    def rows(p, seats):
        r = hodmod.check(p, exe, packages_root=content[0], seats=seats)
        bh = (r["plan"] or {}).get("behaviour") or {}
        return [i["characters"] for k in ("menu_icons", "menu_labels") for i in bh.get(k) or []], r
    ref = {"character": U(1), "as": "id"}
    for seat in (13, None):
        p = made([2, ref], seat)
        less = cm.seatless_seats([(p.uuid, "Ninja", p.m["characters"])], {u: "simon"})
        got, r = rows(p, less)
        check(r["status"] != "incompatible" and got == [[2, u], [2, u]],
              "OpenHoD, entry seat %s: goes in, its rows by UUID (%s %s %s)" % (seat, r["status"], r["reason"], got))
        full = charseats.assign([(p.uuid, "Ninja", p.m["characters"])])
        got, r = rows(p, full)
        n = full.at[u]
        check(r["status"] != "incompatible" and got == [[2, n], [2, n]] and n in charseats.SEATS and n == (seat or n),
              "an old proxy start, entry seat %s: its rows by seat number %s (%s %s)" % (seat, n, r["reason"], got))
    def no_chars(icons):   # (a mod with scripts and no characters of its own)
        m = CM.mod()
        m.update(gamefiles.old_builds())
        for k in ("characters", "packages"):
            del m[k]
        del m["behaviour"]["characters"]
        m["needs"] = ["behaviour"]
        if icons:
            m["behaviour"]["menu_icons"] = [{"slot": "enchanted", "characters": icons, "frame": 180, "dim_frame": 181}]
        return CM.build(m)
    for icons, want in ((None, []), ([2], [[2]])):
        got, r = rows(no_chars(icons), cm.seatless_seats([], {}))
        check(r["status"] != "incompatible" and got == want, "OpenHoD: a mod with no characters, icons %s: goes in (%s %s)" % (
            icons, r["reason"], got))
    got, r = rows(no_chars([13]), cm.seatless_seats([], {}))
    check(r["status"] == "incompatible" and "13 is a seat number" in r["reason"],
          "OpenHoD: an undeclared number in a mod with no characters refused (%s)" % r["reason"])
    p = made([13])
    got, r = rows(p, cm.seatless_seats([(p.uuid, "Ninja", p.m["characters"])], {u: "simon"}))
    check(r["status"] == "incompatible" and "13 is a seat number" in r["reason"], "OpenHoD: a bare seat number refused (%s)" %
          r["reason"])
    got, r = rows(p, charseats.assign([(p.uuid, "Ninja", p.m["characters"])]))
    check(r["status"] != "incompatible" and not got, "an old proxy start: a bare seat number as made (%s)" % r["reason"])


def test_first_reason():
    print("-- the scan's later pass keeps why the first one left a mod off")
    import shutil
    import tempfile
    from modloader import hodmods
    tmp = tempfile.mkdtemp(prefix="seatless_why_")
    real = (hodmods.hodmod.check, hodmods.playerhost.status)

    def fake(p, *a, **k):
        if a[-1] is not None:   # (seats: the first pass)
            return {"status": "incompatible", "build": None, "plan": None, "reason": "the first reason"}
        return {"status": "compatible", "build": None, "plan": {"files": {}, "overlays": []}, "reason": ""}
    hodmods.hodmod.check = fake
    hodmods.playerhost.status = lambda *a, **k: None
    try:
        builtin, data = os.path.join(tmp, "builtin"), os.path.join(tmp, "data")
        os.makedirs(builtin)
        os.makedirs(os.path.join(data, "hodmods"))
        m = CM.mod()
        with open(os.path.join(data, "hodmods", m["id"] + ".hodmod"), "wb") as f:
            f.write(hodmods.hodmod.build_patch(m, {"files/behaviour/ninja.lua": b"-- ninja\n"}))
        store = {"hodmods.json": {m["id"]: {"enabled": True}}}
        mm = hodmods.Mods(builtin, data, lambda n, d: store.get(n, d), lambda n, v: store.__setitem__(n, v),
                          lambda c: tmp, lambda c: None, lambda c: [])
        mods, _stack = mm.scan({"exe": os.path.join(tmp, "no.exe")})
        got = next(x for x in mods if x["id"] == m["id"])
        check(got["status"] == "incompatible" and got["reason"] == "the first reason",
              "the first reason shown, not \"no seat\" (%s)" % got["reason"])
    finally:
        hodmods.hodmod.check, hodmods.playerhost.status = real
        shutil.rmtree(tmp, ignore_errors=True)


def test_body_left_out():
    print("-- a mod whose character body has no pages is left out by the scan, the others stay on")
    from modloader import hodmods
    opd = os.path.join(os.path.dirname(TOOLS), "game", "game-data", "data", "gimmick", "ahiru", "p_drift.opd")
    if not os.path.isfile(opd):
        print("skip (no game data in the checkout)")
        return
    tmp = tempfile.mkdtemp(prefix="seatless_body_")
    real = (hodmods.hodmod.check, hodmods.playerhost.status, hodmods.Mods.seatless)
    hodmods.hodmod.check = lambda p, *a, **k: {"status": "compatible", "build": None, "reason": "", "plan": {
        "files": {}, "overlays": [], "modules": set(), "early": []}}
    hodmods.playerhost.status = lambda *a, **k: None
    try:
        builtin, data = os.path.join(tmp, "builtin"), os.path.join(tmp, "data")
        os.makedirs(builtin)
        os.makedirs(os.path.join(data, "hodmods"))
        at, store = CS.PRE + "data/opd/player/chost/", {"hodmods.json": {}}
        long16 = os.path.join(os.path.dirname(opd), "..", "..", "opd", "title", "p_presstart0.opd")   # (16-letter names)
        for k, name in enumerate(("bad", "good", "long")):
            m = CM.mod()   # (its character's UUID is named by other blocks too)
            m = json.loads(json.dumps(m).replace(str(m["characters"][0]["uuid"]), str(U(80 + k))))
            m.update(id="body-" + name, uuid=str(U(70 + k)), title=name.title())
            m["packages"] = [{"id": "ninja", "built_package": 17, "seat_names": True, "uuid": str(U(90 + k)), "make": {
                CS.HOST_DEF: {"kind": "def-clone", "params": {"from": {"host": "simon"}, "seat": 13}}}}]
            files = {"files/behaviour/ninja.lua": b"-- ninja\n", at + "p_body.opd": open(long16 if name == "long" else opd, "rb").read()}
            if name == "good":
                files.update({at + "c_drift.col": b"C", at + "f_drift.csr": b"P"})
            with open(os.path.join(data, "hodmods", m["id"] + ".hodmod"), "wb") as f:
                f.write(hodmods.hodmod.build_patch(m, files))
            store["hodmods.json"][m["id"]] = {"enabled": True}
        m = {"format": "hodmod", "format_version": 1, "id": "other", "uuid": str(U(60)), "title": "Other", "version": 1,
             "needs": ["behaviour"], "behaviour": {"api": 1, "families": ["harmonyrecomp"], "scripts": [
                 {"id": "main", "lua": "files/behaviour/o.lua"}]}}
        with open(os.path.join(data, "hodmods", "other.hodmod"), "wb") as f:
            f.write(hodmods.hodmod.build_patch(m, {"files/behaviour/o.lua": b"-- other\n"}))
        store["hodmods.json"]["other"] = {"enabled": True}
        mm = hodmods.Mods(builtin, data, lambda n, d: store.get(n, d), lambda n, v: store.__setitem__(n, v),
                          lambda c: tmp, lambda c: None, lambda c: [])
        for on in (True, False):
            hodmods.Mods.seatless = classmethod(lambda cls, cfg, on=on: on)
            got = {x["id"]: x for x in mm.scan({"exe": os.path.join(tmp, "no.exe")})[0]}
            bad, good = got["body-bad"], got["body-good"]
            goes = [x["id"] for x in mm.active(list(got.values()))]
            if on:
                check(bad["status"] == "incompatible" and "f_drift.csr" in bad["reason"] and "body-bad" not in goes,
                      "the bad mod is left out, with its reason (%s)" % bad["reason"])
            else:
                check("invisible" not in bad["reason"], "a build without seatless characters: not judged (%s)" % bad["reason"])
            check("invisible" not in good["reason"], "the good mod isn't (%s: %s)" % (good["status"], good["reason"]))
            check("body-long" in got, "a body with 16-letter names doesn't stop the scan (%s)" % got["body-long"]["reason"])
            check("other" in goes, "another mod goes in (%s: %s)" % (goes, got["other"]["reason"]))
    finally:
        hodmods.hodmod.check, hodmods.playerhost.status, hodmods.Mods.seatless = real
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    test_voice()
    test_package()
    test_decl()
    test_seats()
    test_seat_edits()
    test_menu_rows()
    test_first_reason()
    test_body_left_out()
    test_wiring()
    print("\n%d failure(s)" % len(FAILS))
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
