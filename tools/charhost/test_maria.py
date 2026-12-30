"""Maria's character host template and build (tools/charhost/templates/maria.json, from
docs/research/charhost/MARIA_TEMPLATE_RE.md), and the Maria test character (make_test_character.py --template maria).

  .venv/Scripts/python.exe -I tools/charhost/test_maria.py
Always: maria.json passes the schema (beast4set as an equipment table); 14 script-state slots (37 and 40-52); the
per-seat patches for seats 12-15 (her private id function li r3,<seat> at rva 0x11218 behind entries 143/144, the
34-character body sprite chost<seat>/p_ch<seat>.opd in its 44-byte room, the banks, the 62 VX_MAR_ cue prefixes) and
no package_files patch (her entry 147 already answers 1: a DLC character); the free motion ids; a maria host entry
with every native_off group. With the development checkout's game (skipped cleanly without it): dllMaria.dll and
player_maria.def against the template, the seat clones 12-15 (build.clone: the id answers the seat, entry 147 li r3,1,
the names in place), find_id_vtable on the plain clone, the def-clone at seats 13 and 14 (+0x7C plus .opd = the body
sprite), and the built test character charhost-maria13 assembled at seat 13 and re-seated to 14 (body, its eight
pages and palette at the seat's folder, the weapon art, the weapon row's mask and sprite slot, the record's weapon).
"""
import copy
import hashlib
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, HERE)
sys.path.insert(0, TOOLS)
import template as T  # noqa: E402
import build as B  # noqa: E402
from hodlib import playermodule as pm  # noqa: E402
from hodlib import gamefiles  # noqa: E402

EXE = gamefiles.EXE
FAILS = []
VT = 0x2CA8
ID = 0x11218          # (li r3,9; blr: private, entries 143/144 only)
LI1 = 0x150B8         # (the module's shared li r3,1; blr: entry 147 and 31 other users)
BODY = 0x2044
PAGES = ["C_2PLAY.COL"] + ["F_2P_%d.%s" % (k, "CSR" if k < 5 else "csr") for k in range(8)]
MARIA_FREE = ([197, 198, 199, 200, 201, 202, 203, 204, 214, 215, 216] + list(range(228, 234)) + [242] +
              list(range(244, 252)) + [254] + list(range(257, 268)))


def check(ok, what):
    print("%s  %s" % ("ok  " if ok else "FAIL", what))
    if not ok:
        FAILS.append(what)


def raises(fn, what, text, exc):
    try:
        fn()
    except exc as e:
        check(text in str(e), "%s (%s)" % (what, str(e)[:160]))
        return
    check(False, "%s (no error)" % what)


def refused(t, mutate, text, what):
    c = copy.deepcopy(t)
    mutate(c)
    errs = T.validate(c)
    hit = [e for e in errs if text in e]
    check(bool(hit), "refused: %s (%s)" % (what, hit[0] if hit else "got: %s" % ("; ".join(errs) or "valid")))


def patch(t, name):
    return next(p for p in t["patches"] if p["name"] == name)


def u32(b, o):
    return struct.unpack_from(">I", b, o)[0]


def schema(t):
    check("maria" in T.names() and T.validate(t) == [], "maria is a shipped template and passes the schema")
    check(t["module"]["path"] == "dlc:12/data/player/dllMaria.dll" and t["base"] == "host:maria" and
          t["module"]["character_id"] == 9, "its module is DLC 12's dllMaria.dll, character id 9")
    check(T.slot_ids(t) == [37] + list(range(40, 53)),
          "14 script-state slots: 37 (her command special, replaced) and 40-52 (null in her module)")
    check(t["states"]["slot_object"]["states"] == list(range(40, 53)) and t["states"]["hurt"] == [26, 27, 28, 29, 30],
          "engine-made objects for 40-52 only; hurt states 26-30 (she has a state 29)")
    check(not [p for p in t["patches"] if p["kind"] in ("id_stub", "vtable_word")],
          "no id stub (her id function is private) and no entry-147 patch (it already answers 1)")
    check(not [g for g in t["native_off"] if g.get("required")], "no native_off group is required")
    refused(t, lambda c: patch(c, "body_sprite").update(value="data/opd/player/characterhost{seat}/p_character{seat}.opd"),
            "don't fit 44", "a body name past her 43 characters")
    refused(t, lambda c: patch(c, "voice_cues").update(value="VX_CH{seat}_"), "not as long", "a cue prefix of another length")
    refused(t, lambda c: c["equipment"]["bits"][-1].update(table="data/player/beast9set.dat"), "official DLC's",
            "an equipment table outside the item sets")
    check(T.EQUIP_TABLE_RE.match("data/player/beast4set.dat") and not T.EQUIP_TABLE_RE.match("data/player/useset.dat"),
          "beast4set is an equipment table (Maria's beasts), useset isn't")


def patches(t):
    for seat in T.SEATS:
        base = 0x85000000 + 0x10000 * seat
        ps = {p["name"]: p for p in T.seat_patches(t, seat, base)}
        ok = all(len(p["stock"]) == len(p["new"]) for p in ps.values())
        ok = ok and ps["id"]["rva"] == ID and ps["id"]["stock"] == bytes.fromhex("386000094e800020") \
            and ps["id"]["new"] == struct.pack(">II", 0x38600000 | seat, 0x4E800020)
        cues = [p for n, p in ps.items() if n.startswith("voice_cues_")]
        ok = ok and len(cues) == 62 and all(p["stock"] == b"VX_MAR_" and p["new"] == b"VX_C%d_" % seat for p in cues)
        names = T.seat_names(t, seat)
        ok = ok and names == {"body_sprite": "data/opd/player/chost%d/p_ch%d.opd" % (seat, seat),
                              "voice_bank_en": "\\data\\sound\\VX_CH%d" % seat,
                              "voice_bank_ja": "\\data\\sound\\VXJ_CH%d" % seat}
        ok = ok and ps["body_sprite"]["rva"] == BODY and len(ps["body_sprite"]["new"]) == 44
        ok = ok and T.seat_prefixes(t, seat) == {"voice_cues": "VX_C%d_" % seat}
        check(ok, "seat %d: li r3,%d at rva 0x11218, 62 cue prefixes VX_C%d_, the body chost%d/p_ch%d.opd in its "
                  "44-byte room, the banks" % (seat, seat, seat, seat, seat))
    check(T.id_address_rva(t) == ID, "the id's rva in a host clone: her own function")
    rows = {r[0]: r for r in T.def_rows(t)}
    check(rows["model_folder"][4] == "chost{seat}/p_ch{seat}" and rows["collection_count"][3] == 4 and
          rows["weapon"][3] == 0x80, "def rows: the model folder the body's path, 4 collection ids, weapon item 0x80")


def motions(t):
    check(T.free_motions(t) == MARIA_FREE and len(MARIA_FREE) == 38, "host:maria's 38 free motion ids")
    used = {2, 6, 9, 11, 12, 13, 17, 20, 21, 22, 24, 27, 28, 32, 34, 35, 37, 38, 39, 42, 45, 46, 50, 54, 55, 56, 65,
            70, 73, 74, 75, 79, 81, 217, 222, 234, 235, 236, 237, 238, 239, 240, 252, 253}
    check(not used & set(MARIA_FREE) and min(MARIA_FREE) > 196,
          "no id the module writes or passes, none in entry 285's reach (75-196)")


def host_entry():
    from hodlib import behaviourmod
    try:
        r = behaviourmod._host({"character": "x", "host": "maria", "scripts": ["s"],
                                "native_off": ["subweapon", "beast", "weapon_x", "weapon_y", "action_53"]},
                               "ninja", ["s"], [], [])
    except Exception as e:  # noqa: BLE001
        check(False, "a maria host entry parses (%s)" % e)
        return
    check(sorted(r["native_off"]) == sorted(["subweapon", "beast", "weapon_x", "weapon_y", "action_53"]),
          "a maria host entry takes each native_off group (beast: the 0x100 summon, states 38/39)")
    n, size = behaviourmod.host_motions("maria")
    check(n == 38 and size == 268, "the Mod Loader reads her 38 free motion ids (%s, %s)" % (n, size))


def real(t):
    path = T.default_module(t)
    from hodlib import enemyclone, recipes, xexclone
    if not path or not os.path.isfile(enemyclone.HODXEX):
        print("skip  Maria's module file (no recomps/gamefiles DLC 12 dllMaria.dll or no hodxex.exe)")
        return
    with open(path, "rb") as f:
        src = f.read()
    errs = T.check_module(t, src)
    check(errs == [], "dllMaria.dll: sha, image sha, every vtable word, stock byte and fingerprint (%s)" % (
        "; ".join(errs[:3]) or "all hold"))
    with open(os.path.join(os.path.dirname(path), "player_maria.def"), "rb") as f:
        ddata = f.read()
    derrs = T.check_def(t, ddata)
    check(derrs == [], "player_maria.def: sha, size and every stock field (%s)" % ("; ".join(derrs[:3]) or "all hold"))
    image = T.unpack(src)
    base0 = T.num(t["module"]["image_base"])
    check(sorted(pm.image_refs(image, base0, base0 + ID)) == [VT + 4 * 143, VT + 4 * 144] and
          u32(image, VT + 4 * 147) == base0 + LI1 and image[LI1:LI1 + 8].hex() == "386000014e800020",
          "the plain image: the id function referred to by entries 143/144 only; entry 147 -> li r3,1 (files from "
          "the package, stock)")
    for seat in T.SEATS:
        base = pm.seat_constants(seat)["image_base"]
        try:
            out, rep = B.clone(t, src, seat)
        except B.HostBuildError as e:
            check(False, "seat %d's clone (%s)" % (seat, e))
            continue
        im = out[u32(out, 8):]
        ok = pm.id_function(out, base, VT) == (base + ID, seat)
        ok = ok and u32(im, VT + 4 * 147) == base + LI1 and im[LI1:LI1 + 8].hex() == "386000014e800020"
        ok = ok and all(im[T.num(r):T.num(r) + 7] == b"VX_C%d_" % seat for r in patch(t, "voice_cues")["rvas"])
        ok = ok and im[BODY:BODY + 44].rstrip(b"\0") == b"data/opd/player/chost%d/p_ch%d.opd" % (seat, seat)
        ok = ok and im[0x2014:0x202C].rstrip(b"\0") == b"\\data\\sound\\VX_CH%d" % seat
        ok = ok and rep["prefixes"] == {"voice_cues": "VX_C%d_" % seat}
        check(ok, "seat %d's clone (0x%08X): the id answers %d, entry 147 still li r3,1, body, bank and cue names in "
                  "place" % (seat, base, seat))
    sc = pm.seat_constants(13)
    plain, _ = xexclone.official_clone(src, sc["image_base"], sc["pe_name"], name="dllMaria.dll")
    check(pm.find_id_vtable(plain, sc["image_base"]) == VT, "find_id_vtable finds 0x2CA8 in Maria's plain clone")
    rd = lambda p: ddata if p == "dlc:12/data/player/player_maria.def" else None  # noqa: E731
    try:
        d14 = recipes.run("def-clone", recipes._parse_def_clone({"from": {"host": "maria"}, "seat": 14, "fields": {}}),
                          rd)
        d13 = recipes.run("def-clone", recipes._parse_def_clone({"from": {"host": "maria"}, "seat": 13,
                                                                 "fields": {"hp": 400}}), rd)
    except recipes.RecipeError as e:
        check(False, "the def-clone from host maria (%s)" % e)
        return
    body14 = T.seat_names(t, 14)["body_sprite"]
    check("data/opd/player/%s.opd" % d14[0x7C:0x8C].rstrip(b"\0").decode() == body14 and u32(d14, 4) == 14,
          "the def-clone at seat 14: id 14, +0x7C plus .opd is the body sprite %s" % body14)
    check(len(d13) == 160 and u32(d13, 4) == 13 and d13[0x6C:0x72] == b"Test13" and
          d13[0x7C:0x8C] == b"chost13/p_ch13".ljust(16, b"\0") and d13[0x20:0x22] == struct.pack(">H", 400) and
          d13[0x8C:] == ddata[0x8C:] and d13[0x50:0x64] == ddata[0x50:0x64],
          "the def-clone at seat 13: 160 bytes, id, module and model names, the mod's HP, her start items and collection")


def test_character():
    import make_test_character as MTC
    from hodlib import charseats, hodmod, modpackage, recipes
    m, _files = MTC.manifest(True, "maria")
    check(m["id"] == "charhost-maria13" and m["behaviour"]["characters"]["test13"]["host"] == "maria" and
          m["characters"][0]["seat"] == 13, "the test character's manifest: charhost-maria13 on the maria host, seat 13")
    check(len({MTC.MODS[k]["weapon"] for k in MTC.MODS}) == len(MTC.MODS),
          "the test characters' weapon indexes all differ (they can be on together)")
    if not os.path.exists(EXE):
        print("skip  the built test character (no development game at %s)" % EXE)
        return
    import make_hodmods
    read = make_hodmods.glyph_reader(EXE)[0]
    if read("dlc:12/data/player/dllMaria.dll") is None:
        print("skip  the built test character (no DLC 12 in the development game)")
        return
    patch_ = hodmod.Patch(MTC.build(EXE, True, "maria"))
    pmf = patch_.m
    check(len(pmf["overlays"]) == 6 and {o["target"].rsplit("/", 1)[1].split("_dlc")[0].split(".")[0]
                                        for o in pmf["overlays"]} == {"guardset", "beast4set"},
          "the built mod reads back with 6 overlays (armour base + DLC 2/3/4/7, her beasts)")
    cu = MTC.MODS["maria"]["uuids"][1]
    seats = charseats.assign([(patch_.uuid, pmf["id"], [dict(c, seat=14) for c in pmf["characters"]])])
    beast = next(o for o in pmf["overlays"] if "beast4set" in o["target"])
    res = seats.resolve(beast["raw_params"], patch_.uuid, pmf["characters"], "test")
    data = read("data/player/beast4set.dat")
    made = recipes.run("table-bits", recipes.parse("table-bits", dict(res)), read, data)
    check(seats.at.get(cu) == 14 and res["set"] == 0x2000 and
          all(u32(made, 16 + 62 * k + 0x2E) & 0x2100 == 0x2100 for k in range(5)),
          "seated at 14: the beast overlay gives all five beasts seat 14's bit 0x2000 beside Maria's 0x100")
    sp13 = pmf["packages"][0]
    for seat, sp in ((13, sp13), (14, modpackage.reseat(sp13, 14))):
        out = modpackage.assemble(sp, patch_.files, None, 40, read)
        body = sorted(k for k in out if k.startswith("data/opd/player/"))
        want = sorted(["data/opd/player/chost%d/p_ch%d.opd" % (seat, seat)] +
                      ["data/opd/player/chost%d/%s" % (seat, n) for n in PAGES])
        check(body == want, "seat %d: the body and its eight pages and palette in chost%d/, nothing in chost/ (%s)" % (
            seat, seat, body[:3]))
        src = read("dlc:12/data/opd/player/maria/P_2P_0.OPD")
        check(out["data/opd/player/chost%d/p_ch%d.opd" % (seat, seat)] == src and
              out["data/opd/player/chost%d/F_2P_3.CSR" % seat] == read("dlc:12/data/opd/player/maria/F_2P_3.CSR"),
              "seat %d: the stand-ins are byte for byte Maria's own files" % seat)
        art = sorted(k for k in out if k.startswith("data/opd/weapon/wp/"))
        check(art == ["data/opd/weapon/wp/c_wpa5.col", "data/opd/weapon/wp/f_wpa5.csr", "data/opd/weapon/wp/p_wpa5.opd"],
              "seat %d: her weapon's art (sprite id 0xA5), the base game's three files" % seat)
        row = out["data/item/weaponset_dlc40.dat"][16:16 + 150]
        check(u32(row, 0x38) == T.seat_bit(seat) and u32(row, T.sprite_offset(seat)) == 0xFFFFFFA5 and
              u32(row, T.sprite_offset(9)) == 0xFFFFFFA5 and u32(out["data/item/weaponset_dlc40.dat"], 12) == 0x96,
              "seat %d: the weapon row at 0x96, mask 0x%X, Maria's sprite ids in slot %d" % (seat, T.seat_bit(seat), seat))
        d = out["data/player/player_test%d.def" % seat]
        check(u32(d, 4) == seat and u32(d, 0x30) == 0x33 + 0x96 and d[0x6C:0x6C + 6] == b"Test%d" % seat and
              d[0x7C:0x8C].rstrip(b"\0") == b"chost%d/p_ch%d" % (seat, seat),
              "seat %d: the record (id %d) names the package's weapon 0x%X and the seat's module and body" % (
                  seat, seat, 0x33 + 0x96))
        for lang in ("en", "ja"):
            if "data/sound/VX%s_CH%d.xsb" % ("J" if lang == "ja" else "", seat) not in out:
                check(False, "seat %d: the %s voice bank at the seat's name" % (seat, lang))


if __name__ == "__main__":
    tt = T.load("maria")
    schema(tt)
    motions(tt)
    patches(tt)
    host_entry()
    real(tt)
    test_character()
    print("\n%s" % ("all passed" if not FAILS else "%d FAILED" % len(FAILS)))
    sys.exit(1 if FAILS else 0)
