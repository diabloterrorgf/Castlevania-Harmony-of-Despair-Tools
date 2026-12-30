"""Yoko's character host template and build (tools/charhost/templates/yoko.json, from
docs/research/charhost/YOKO_TEMPLATE_RE.md), and the Yoko test character (make_test_character.py --template yoko).

  .venv/Scripts/python.exe -I tools/charhost/test_yoko.py
Always: yoko.json passes the schema; 16 script-state slots (37-52, all null in her module) on a copy of her state 10's
vtable, which stays native; the per-seat patches for seats 12-15 (her private id function li r3,<seat> at rva 0x11058
behind entries 143/144, the 31-character body sprite ch<seat>/p_ch<seat>.opd in its 32-byte room (Soma's short form),
the 20- and 24-byte banks, the 68 VX_YOK_ cue prefixes) and no package_files patch (her entry 147 already answers 1: a
DLC character); the free motion ids; her staff row (no weapon art) and her spells' table (spiritset, a new equipment
table name); a yoko host entry with every native_off group. With the development checkout's game (skipped cleanly
without it): dllYoko.dll and player_yoko.def against the template, the seat clones 12-15 (the id answers the seat,
entry 147 li r3,1, the names in place), find_id_vtable on the plain clone, the def-clone at seats 13 and 14 (156 bytes:
three collection ids), and the built test character charhost-yoko13 assembled at seat 13 and re-seated to 14 (body, its
12 pages and palette at the seat's folder, no weapon art, the weapon row's mask, empty sprite slot and staff class 15,
the record's weapon, her three spells opened to the seat).
"""
import copy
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
VT = 0x2CB0
ID = 0x11058          # (li r3,8; blr: private, entries 143/144 only)
LI1 = 0x1B0F8         # (the module's shared li r3,1; blr: entries 146/147 and the states' accept word)
LI0 = 0x1CC28         # (the shared li r3,0; blr: entry 287, state 10's accept word, the silent voice answer)
BODY = 0x2090
PAGES = ["c_yoko.col"] + ["f_yoko%02X.csr" % k for k in range(0x0C)]
YOKO_FREE = [197, 198, 199, 200, 201, 203, 214, 215, 216, 228, 229, 230, 231, 233, 248, 250, 258, 260, 261, 262, 263,
             264, 265, 266, 267]
GROUPS = ["spell", "weapon_y", "weapon_x", "action_53"]
SLOTS = list(range(37, 53))


def check(ok, what):
    print("%s  %s" % ("ok  " if ok else "FAIL", what))
    if not ok:
        FAILS.append(what)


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
    check("yoko" in T.names() and T.validate(t) == [], "yoko is a shipped template and passes the schema")
    check(t["module"]["path"] == "dlc:14/data/player/dllYoko.dll" and t["base"] == "host:yoko" and
          t["module"]["character_id"] == 8, "its module is DLC 14's dllYoko.dll, character id 8")
    check(T.slot_ids(t) == SLOTS, "16 script-state slots: 37-52 (null in her module; the engine's maximum)")
    st = t["states"]
    check(st["slot_object"]["states"] == SLOTS and st["hurt"] == [26, 27, 28, 29, 30] and
          st["slot_object"]["vtable_rva"] == "0x3178",
          "engine-made objects for 37-52 on state 10's vtable; hurt states 26-30 (29 present)")
    ss = next(h for h in t["hooks"] if h["name"] == "script_states")
    check(ss["state"] == 10 and ss["serves"] == SLOTS and "10" in st["native"] and 10 not in T.slot_ids(t),
          "the slots copy state 10's vtable; her 10 stays native")
    check(not [p for p in t["patches"] if p["kind"] in ("id_stub", "vtable_word")],
          "no id stub (her id function is private) and no entry-147 patch (it already answers 1)")
    check(patch(t, "id")["entries"] == [143, 144], "the id function is behind entries 143 and 144")
    check(not [g for g in t["native_off"] if g.get("required")] and [g["group"] for g in t["native_off"]] == GROUPS,
          "native_off groups %s, none required" % ", ".join(GROUPS))
    w = t["equipment"]["weapon"]
    check(w["index"] == 113 and w["item"] == "0xA4" and w["sprites"] == "0xFFFFFFFF" and "art" not in w and
          not T.weapon_art(t), "her staff: base weapon 113 (item 0xA4), no sprite ids and no weapon art")
    bits = {b["table"]: b for b in t["equipment"]["bits"]}
    check(bits.get("data/player/spiritset.dat", {}).get("rows") == 3 and
          all(b["test"] == "0x80" for b in bits.values()) and len(bits) == 6,
          "her bit 0x80 opens armour (base + DLC 2/3/4/7) and her three spells (base spiritset)")
    check(T.EQUIP_TABLE_RE.match("data/player/spiritset.dat") and
          not T.EQUIP_TABLE_RE.match("dlc:14/data/item/spiritset_dlc14.dat"),
          "the equipment table names take the base spiritset (no DLC table has spirits)")
    refused(t, lambda c: patch(c, "body_sprite").update(value="data/opd/player/chost{seat}/p_ch{seat}.opd"),
            "don't fit 32", "Simon's chost<seat> body name (34 characters) in her 32-byte room")
    refused(t, lambda c: patch(c, "voice_bank_en").update(value="\\data\\sound\\VX_YOKO{seat}"), "don't fit 20",
            "an English bank name past her 19 characters")
    refused(t, lambda c: patch(c, "voice_cues").update(value="VX_CH{seat}_"), "not as long",
            "a cue prefix of another length")


def patches(t):
    for seat in T.SEATS:
        base = 0x85000000 + 0x10000 * seat
        ps = {p["name"]: p for p in T.seat_patches(t, seat, base)}
        ok = all(len(p["stock"]) == len(p["new"]) for p in ps.values())
        ok = ok and ps["id"]["rva"] == ID and ps["id"]["stock"] == bytes.fromhex("386000084e800020") \
            and ps["id"]["new"] == struct.pack(">II", 0x38600000 | seat, 0x4E800020)
        cues = [p for n, p in ps.items() if n.startswith("voice_cues_")]
        ok = ok and len(cues) == 68 and all(p["stock"] == b"VX_YOK_" and p["new"] == b"VX_C%d_" % seat for p in cues)
        names = T.seat_names(t, seat)
        ok = ok and names == {"body_sprite": "data/opd/player/ch%d/p_ch%d.opd" % (seat, seat),
                              "voice_bank_en": "\\data\\sound\\VX_CH%d" % seat,
                              "voice_bank_ja": "\\data\\sound\\VXJ_CH%d" % seat}
        ok = ok and ps["body_sprite"]["rva"] == BODY and len(ps["body_sprite"]["new"]) == 32
        ok = ok and T.seat_prefixes(t, seat) == {"voice_cues": "VX_C%d_" % seat}
        check(ok, "seat %d: li r3,%d at rva 0x11058, 68 cue prefixes VX_C%d_, the body ch%d/p_ch%d.opd in its "
                  "32-byte room, the banks" % (seat, seat, seat, seat, seat))
    check(T.id_address_rva(t) == ID, "the id's rva in a host clone: her own function")
    rows = {r[0]: r for r in T.def_rows(t)}
    check(rows["model_folder"][4] == "ch{seat}/p_ch{seat}" and rows["collection_count"][3] == 3 and
          rows["weapon"][3] == 0xA4 and rows["collection_2"][1] == 0x98,
          "def rows: the model folder the body's path, 3 collection ids (to +0x98), weapon item 0xA4")


def motions(t):
    check(T.free_motions(t) == YOKO_FREE and len(YOKO_FREE) == 25, "host:yoko's 25 free motion ids")
    used = {202, 204, 220, 222, 223, 236, 237, 238, 239, 244, 251, 252, 253, 255, 256, 259}
    check(not used & set(YOKO_FREE) and min(YOKO_FREE) > 196,
          "no id the module writes, passes or compares; none below 197 (entry 285's reach)")


def host_entry():
    from hodlib import behaviourmod
    try:
        r = behaviourmod._host({"character": "x", "host": "yoko", "scripts": ["s"], "native_off": GROUPS},
                               "ninja", ["s"], [], [])
    except Exception as e:  # noqa: BLE001
        check(False, "a yoko host entry parses (%s)" % e)
        return
    check(sorted(r["native_off"]) == sorted(GROUPS), "a yoko host entry takes each native_off group")
    n, size = behaviourmod.host_motions("yoko")
    check(n == 25 and size == 268, "the Mod Loader reads her 25 free motion ids (%s, %s)" % (n, size))


def real(t):
    path = T.default_module(t)
    from hodlib import enemyclone, recipes, xexclone
    if not path or not os.path.isfile(enemyclone.HODXEX):
        print("skip  Yoko's module file (no recomps/gamefiles DLC 14 dllYoko.dll or no hodxex.exe)")
        return
    with open(path, "rb") as f:
        src = f.read()
    errs = T.check_module(t, src)
    check(errs == [], "dllYoko.dll: sha, image sha, every vtable word, stock byte and fingerprint (%s)" % (
        "; ".join(errs[:3]) or "all hold"))
    with open(os.path.join(os.path.dirname(path), "player_yoko.def"), "rb") as f:
        ddata = f.read()
    derrs = T.check_def(t, ddata)
    check(derrs == [], "player_yoko.def: sha, size and every stock field (%s)" % ("; ".join(derrs[:3]) or "all hold"))
    image = T.unpack(src)
    base0 = T.num(t["module"]["image_base"])
    check(sorted(pm.image_refs(image, base0, base0 + ID)) == [VT + 4 * 143, VT + 4 * 144] and
          pm.shared_id_refs(image, base0, base0 + ID, VT) == [] and
          u32(image, VT + 4 * 147) == base0 + LI1 and image[LI1:LI1 + 8].hex() == "386000014e800020" and
          u32(image, VT + 4 * 287) == base0 + LI0 and image[LI0:LI0 + 8].hex() == "386000004e800020",
          "the plain image: the id function referred to by entries 143/144 only (none outside the vtable); entry "
          "147 -> li r3,1; entry 287 -> the shared li r3,0")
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
        ok = ok and im[BODY:BODY + 32].rstrip(b"\0") == b"data/opd/player/ch%d/p_ch%d.opd" % (seat, seat)
        ok = ok and im[0x2064:0x2078].rstrip(b"\0") == b"\\data\\sound\\VX_CH%d" % seat
        ok = ok and im[0x2078:0x2090].rstrip(b"\0") == b"\\data\\sound\\VXJ_CH%d" % seat
        ok = ok and im[0x20B0:0x20B4] == image[0x20B0:0x20B4]
        ok = ok and rep["prefixes"] == {"voice_cues": "VX_C%d_" % seat}
        check(ok, "seat %d's clone (0x%08X): the id answers %d, entry 147 still li r3,1, body, bank and cue names in "
                  "place, the float after the body name untouched" % (seat, base, seat))
    sc = pm.seat_constants(13)
    plain, _ = xexclone.official_clone(src, sc["image_base"], sc["pe_name"], name="dllYoko.dll")
    check(pm.find_id_vtable(plain, sc["image_base"]) == VT, "find_id_vtable finds 0x2CB0 in Yoko's plain clone")
    rd = lambda p: ddata if p == "dlc:14/data/player/player_yoko.def" else None  # noqa: E731
    try:
        d14 = recipes.run("def-clone", recipes._parse_def_clone({"from": {"host": "yoko"}, "seat": 14, "fields": {}}),
                          rd)
        d13 = recipes.run("def-clone", recipes._parse_def_clone({"from": {"host": "yoko"}, "seat": 13,
                                                                 "fields": {"hp": 400}}), rd)
    except recipes.RecipeError as e:
        check(False, "the def-clone from host yoko (%s)" % e)
        return
    body14 = T.seat_names(t, 14)["body_sprite"]
    check("data/opd/player/%s.opd" % d14[0x7C:0x8C].rstrip(b"\0").decode() == body14 and u32(d14, 4) == 14,
          "the def-clone at seat 14: id 14, +0x7C plus .opd is the body sprite %s" % body14)
    check(len(d13) == 156 and u32(d13, 4) == 13 and d13[0x6C:0x72] == b"Test13" and
          d13[0x7C:0x8C] == b"ch13/p_ch13".ljust(16, b"\0") and d13[0x20:0x22] == struct.pack(">H", 400) and
          d13[0x8C:] == ddata[0x8C:] and d13[0x50:0x64] == ddata[0x50:0x64],
          "the def-clone at seat 13: 156 bytes, id, module and model names, the mod's HP, her start spells and the "
          "three collection ids")


def test_character():
    import make_test_character as MTC
    from hodlib import charseats, hodmod, modpackage, recipes
    m, _files = MTC.manifest(True, "yoko")
    check(m["id"] == "charhost-yoko13" and m["behaviour"]["characters"]["test13"]["host"] == "yoko" and
          m["characters"][0]["seat"] == 13, "the test character's manifest: charhost-yoko13 on the yoko host, seat 13")
    check(len({MTC.MODS[k]["weapon"] for k in MTC.MODS}) == len(MTC.MODS) and
          len({MTC.MODS[k]["uuids"][i] for k in MTC.MODS for i in range(3)}) == 3 * len(MTC.MODS),
          "the test characters' weapon indexes and UUIDs all differ (they can be on together)")
    if not os.path.exists(EXE):
        print("skip  the built test character (no development game at %s)" % EXE)
        return
    import make_hodmods
    read = make_hodmods.glyph_reader(EXE)[0]
    if read("dlc:14/data/player/dllYoko.dll") is None:
        print("skip  the built test character (no DLC 14 in the development game)")
        return
    patch_ = hodmod.Patch(MTC.build(EXE, True, "yoko"))
    pmf = patch_.m
    kinds = sorted(o["target"].rsplit("/", 1)[1].split("_dlc")[0].split(".")[0] for o in pmf["overlays"])
    check(len(pmf["overlays"]) == 6 and set(kinds) == {"guardset", "spiritset"},
          "the built mod reads back with 6 overlays (armour base + DLC 2/3/4/7, spells base)")
    cu = MTC.MODS["yoko"]["uuids"][1]
    seats = charseats.assign([(patch_.uuid, pmf["id"], [dict(c, seat=14) for c in pmf["characters"]])])
    sp = next(o for o in pmf["overlays"] if o["target"].endswith("data/player/spiritset.dat"))
    res = seats.resolve(sp["raw_params"], patch_.uuid, pmf["characters"], "test")
    data = read("data/player/spiritset.dat")
    made = recipes.run("table-bits", recipes.parse("table-bits", dict(res)), read, data)
    check(seats.at.get(cu) == 14 and res["set"] == 0x2000 and
          all(u32(made, 16 + 62 * k + 0x2E) & 0x2080 == 0x2080 for k in range(3)),
          "seated at 14: the spell overlay gives her three spells seat 14's bit 0x2000 beside her 0x80")
    sp13 = pmf["packages"][0]
    for seat, spk in ((13, sp13), (14, modpackage.reseat(sp13, 14))):
        out = modpackage.assemble(spk, patch_.files, None, 40, read)
        body = sorted(k for k in out if k.startswith("data/opd/player/"))
        want = sorted(["data/opd/player/ch%d/p_ch%d.opd" % (seat, seat)] +
                      ["data/opd/player/ch%d/%s" % (seat, n) for n in PAGES])
        check(body == want, "seat %d: the body and its 12 pages and palette in ch%d/, nothing in ch/ (%s)" % (
            seat, seat, body[:3]))
        check(out["data/opd/player/ch%d/p_ch%d.opd" % (seat, seat)] == read("dlc:14/data/opd/player/yoko/p_yoko.opd")
              and out["data/opd/player/ch%d/f_yoko0B.csr" % seat] == read("dlc:14/data/opd/player/yoko/f_yoko0B.csr"),
              "seat %d: the stand-ins are byte for byte Yoko's own files" % seat)
        check(not [k for k in out if k.startswith("data/opd/weapon/")], "seat %d: no weapon art (her staff has none)"
              % seat)
        table = out["data/item/weaponset_dlc40.dat"]
        row = table[16:16 + 150]
        check(u32(row, 0x38) == T.seat_bit(seat) and u32(row, T.sprite_offset(seat)) == 0xFFFFFFFF and
              u32(table, 12) == 0x9D and u32(row, 8) == 15,
              "seat %d: the weapon row at 0x9D, mask 0x%X, no sprite id in slot %d, staff class 15 kept" % (
                  seat, T.seat_bit(seat), seat))
        d = out["data/player/player_test%d.def" % seat]
        check(len(d) == 156 and u32(d, 4) == seat and u32(d, 0x30) == 0x33 + 0x9D and
              d[0x6C:0x6C + 6] == b"Test%d" % seat and d[0x7C:0x8C].rstrip(b"\0") == b"ch%d/p_ch%d" % (seat, seat),
              "seat %d: the record (id %d) names the package's weapon 0x%X and the seat's module and body" % (
                  seat, seat, 0x33 + 0x9D))
        for lang in ("en", "ja"):
            if "data/sound/VX%s_CH%d.xsb" % ("J" if lang == "ja" else "", seat) not in out:
                check(False, "seat %d: the %s voice bank at the seat's name" % (seat, lang))


if __name__ == "__main__":
    tt = T.load("yoko")
    schema(tt)
    motions(tt)
    patches(tt)
    host_entry()
    real(tt)
    test_character()
    print("\n%s" % ("all passed" if not FAILS else "%d FAILED" % len(FAILS)))
    sys.exit(1 if FAILS else 0)
