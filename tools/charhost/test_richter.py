"""Richter's character host template and build (tools/charhost/templates/richter.json, from
docs/research/charhost/RICHTER_TEMPLATE_RE.md), and the Richter test character (make_test_character.py --template
richter).

  .venv/Scripts/python.exe -I tools/charhost/test_richter.py
Always: richter.json passes the schema; 10 script-state slots (43-52) on a copy of his state 37's vtable, his own states
37-42 (two command specials, the item crash, the air move on the backdash button, the move from state 10, the whip
hold) and 10 left native; the per-seat patches for seats 12-15 (his private id function li r3,<seat> at rva 0x11420
behind entries 143/144/145, the 34-character body sprite chost<seat>/p_ch<seat>.opd in its 44-byte room, the banks, the
65 VX_RIC_ cue prefixes) and no package_files patch (his entry 147 already answers 1: a DLC character); the free motion
ids; his one-page whip art (p_wp74); a richter host entry with every native_off group. With the development checkout's
game (skipped cleanly without it): dllRichter.dll and player_richter.def against the template, the seat clones 12-15
(the id answers the seat through all three entries, entry 147 li r3,1, the names in place), find_id_vtable on the plain
clone, the def-clone at seats 13 and 14 (168 bytes: six collection ids), and the built test character
charhost-richter13 assembled at seat 13 and re-seated to 14 (body, its 29 pages and palette at the seat's folder under
the names the body gives, the three whip art files, the weapon row's mask, sprite slot and whip class 17, the record's
weapon).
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
VT = 0x2DA8
ID = 0x11420          # (li r3,5; blr: private, entries 143/144/145 only)
LI1 = 0x10000         # (the module's li r3,1; blr at the start of .text: entry 147, 283 and the states' accept word)
BODY = 0x2094
PAGES = (["C_0S_RIC.COL"] + ["S0_RI_%02X.CSR" % k for k in list(range(0x0B)) + list(range(0x0C, 0x17)) + [0x19]] +
         ["SO_RI_%02X.csr" % k for k in range(0x1A, 0x20)])
ART = ["c_wp74.col", "f_wp74.csr", "p_wp74.opd"]
RICHTER_FREE = [197, 198, 199, 200, 201, 203, 214, 215, 216, 228, 229, 230, 231, 232, 233, 242, 245, 246, 247, 248, 249,
                250, 257, 258, 260, 261, 262, 263, 264, 265, 266, 267]
GROUPS = ["subweapon", "weapon_y", "whip", "item_crash", "backdash", "action_53"]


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
    check("richter" in T.names() and T.validate(t) == [], "richter is a shipped template and passes the schema")
    check(t["module"]["path"] == "dlc:13/data/player/dllRichter.dll" and t["base"] == "host:richter" and
          t["module"]["character_id"] == 5, "its module is DLC 13's dllRichter.dll, character id 5")
    check(T.slot_ids(t) == list(range(43, 53)), "10 script-state slots: 43-52 (null in his module)")
    st = t["states"]
    check(st["slot_object"]["states"] == list(range(43, 53)) and st["hurt"] == [26, 27, 28, 30] and
          st["slot_object"]["vtable_rva"] == "0x3400" and st["slot_object"]["alloc_word_rva"] == "0x31330",
          "engine-made objects for 43-52 on state 37's vtable; hurt states 26-28 and 30 (no state 29, as Julius)")
    ss = next(h for h in t["hooks"] if h["name"] == "script_states")
    own = (10, 37, 38, 39, 40, 41, 42)
    check(ss["state"] == 37 and ss["serves"] == list(range(43, 53)) and all(str(s) in st["native"] for s in own) and
          not any(s in T.slot_ids(t) for s in own),
          "the slots copy state 37's vtable; his 10 and 37-42 stay native (commands, item crash, specials, whip hold)")
    check(not [p for p in t["patches"] if p["kind"] in ("id_stub", "vtable_word")],
          "no id stub (his id function is private) and no entry-147 patch (it already answers 1)")
    check(patch(t, "id")["entries"] == [143, 144, 145], "the id function is behind entries 143, 144 and 145")
    check(not [g for g in t["native_off"] if g.get("required")] and [g["group"] for g in t["native_off"]] == GROUPS,
          "native_off groups %s, none required" % ", ".join(GROUPS))
    check(all(len(g.get("also_stops", [])) <= 1 for g in t["native_off"]) and len(T.slot_ids(t)) <= 16,
          "at most one also_stops per group and 16 slots (the proxy's table)")
    w = t["equipment"]["weapon"]
    check(w["index"] == 123 and w["item"] == "0xAE" and w["sprites"] == "0xFFFFFF74" and
          sorted(w["art"]["files"]) == ART, "his whip: base weapon 123 (item 0xAE), sprite 0x74, three art files")
    check(all(b["test"] == "0x10" for b in t["equipment"]["bits"]) and len(t["equipment"]["bits"]) == 8,
          "his bit 0x10 opens armour (base + DLC 2/3/4/7) and sub-weapons (base + DLC 2/4)")
    refused(t, lambda c: patch(c, "body_sprite").update(
        value="data/opd/player/characterhostseat{seat}/p_charseat{seat}.opd"), "don't fit 44",
        "a body name past his 43 characters")
    refused(t, lambda c: patch(c, "voice_cues").update(value="VX_CH{seat}_"), "not as long", "a cue prefix of another length")
    refused(t, lambda c: c["equipment"]["weapon"]["art"]["files"].pop("f_wp74.csr"), "f_wp74.csr",
            "the whip art without its page")


def patches(t):
    for seat in T.SEATS:
        base = 0x85000000 + 0x10000 * seat
        ps = {p["name"]: p for p in T.seat_patches(t, seat, base)}
        ok = all(len(p["stock"]) == len(p["new"]) for p in ps.values())
        ok = ok and ps["id"]["rva"] == ID and ps["id"]["stock"] == bytes.fromhex("386000054e800020") \
            and ps["id"]["new"] == struct.pack(">II", 0x38600000 | seat, 0x4E800020)
        cues = [p for n, p in ps.items() if n.startswith("voice_cues_")]
        ok = ok and len(cues) == 65 and all(p["stock"] == b"VX_RIC_" and p["new"] == b"VX_C%d_" % seat for p in cues)
        names = T.seat_names(t, seat)
        ok = ok and names == {"body_sprite": "data/opd/player/chost%d/p_ch%d.opd" % (seat, seat),
                              "voice_bank_en": "\\data\\sound\\VX_CH%d" % seat,
                              "voice_bank_ja": "\\data\\sound\\VXJ_CH%d" % seat}
        ok = ok and ps["body_sprite"]["rva"] == BODY and len(ps["body_sprite"]["new"]) == 44
        ok = ok and T.seat_prefixes(t, seat) == {"voice_cues": "VX_C%d_" % seat}
        check(ok, "seat %d: li r3,%d at rva 0x11420, 65 cue prefixes VX_C%d_, the body chost%d/p_ch%d.opd in its "
                  "44-byte room, the banks" % (seat, seat, seat, seat, seat))
    check(T.id_address_rva(t) == ID, "the id's rva in a host clone: his own function")
    rows = {r[0]: r for r in T.def_rows(t)}
    check(rows["model_folder"][4] == "chost{seat}/p_ch{seat}" and rows["collection_count"][3] == 6 and
          rows["weapon"][3] == 0xAE and rows["collection_5"][1] == 0xA4,
          "def rows: the model folder the body's path, 6 collection ids (to +0xA4), weapon item 0xAE")


def motions(t):
    check(T.free_motions(t) == RICHTER_FREE and len(RICHTER_FREE) == 32, "host:richter's 32 free motion ids")
    used = {187, 188, 189, 191, 192, 217, 218, 239, 254}
    check(not used & set(RICHTER_FREE) and min(RICHTER_FREE) > 196,
          "no id the module writes (whip, hold, specials, sub-weapon); none below 197 (entry 285's reach)")


def host_entry():
    from hodlib import behaviourmod
    try:
        r = behaviourmod._host({"character": "x", "host": "richter", "scripts": ["s"], "native_off": GROUPS},
                               "ninja", ["s"], [], [])
    except Exception as e:  # noqa: BLE001
        check(False, "a richter host entry parses (%s)" % e)
        return
    check(sorted(r["native_off"]) == sorted(GROUPS), "a richter host entry takes each native_off group")
    n, size = behaviourmod.host_motions("richter")
    check(n == 32 and size == 268, "the Mod Loader reads his 32 free motion ids (%s, %s)" % (n, size))


def real(t):
    path = T.default_module(t)
    from hodlib import enemyclone, recipes, xexclone
    if not path or not os.path.isfile(enemyclone.HODXEX):
        print("skip  Richter's module file (no recomps/gamefiles DLC 13 dllRichter.dll or no hodxex.exe)")
        return
    with open(path, "rb") as f:
        src = f.read()
    errs = T.check_module(t, src)
    check(errs == [], "dllRichter.dll: sha, image sha, every vtable word, stock byte and fingerprint (%s)" % (
        "; ".join(errs[:3]) or "all hold"))
    with open(os.path.join(os.path.dirname(path), "player_richter.def"), "rb") as f:
        ddata = f.read()
    derrs = T.check_def(t, ddata)
    check(derrs == [], "player_richter.def: sha, size and every stock field (%s)" % ("; ".join(derrs[:3]) or "all hold"))
    image = T.unpack(src)
    base0 = T.num(t["module"]["image_base"])
    check(sorted(pm.image_refs(image, base0, base0 + ID)) == [VT + 4 * 143, VT + 4 * 144, VT + 4 * 145] and
          pm.shared_id_refs(image, base0, base0 + ID, VT) == [] and
          u32(image, VT + 4 * 147) == base0 + LI1 and image[LI1:LI1 + 8].hex() == "386000014e800020",
          "the plain image: the id function referred to by entries 143/144/145 only (none outside the vtable); entry "
          "147 -> li r3,1")
    for seat in T.SEATS:
        base = pm.seat_constants(seat)["image_base"]
        try:
            out, rep = B.clone(t, src, seat)
        except B.HostBuildError as e:
            check(False, "seat %d's clone (%s)" % (seat, e))
            continue
        im = out[u32(out, 8):]
        ok = pm.id_function(out, base, VT) == (base + ID, seat) and u32(im, VT + 4 * 145) == base + ID
        ok = ok and u32(im, VT + 4 * 147) == base + LI1 and im[LI1:LI1 + 8].hex() == "386000014e800020"
        ok = ok and all(im[T.num(r):T.num(r) + 7] == b"VX_C%d_" % seat for r in patch(t, "voice_cues")["rvas"])
        ok = ok and im[BODY:BODY + 44].rstrip(b"\0") == b"data/opd/player/chost%d/p_ch%d.opd" % (seat, seat)
        ok = ok and im[0x2064:0x207C].rstrip(b"\0") == b"\\data\\sound\\VX_CH%d" % seat
        ok = ok and im[0x207C:0x2094].rstrip(b"\0") == b"\\data\\sound\\VXJ_CH%d" % seat
        ok = ok and im[0x2044:0x2061] == b"data/opd/weapon/wp/p_wp74.opd"
        ok = ok and rep["prefixes"] == {"voice_cues": "VX_C%d_" % seat}
        check(ok, "seat %d's clone (0x%08X): the id answers %d (entries 143/144/145), entry 147 still li r3,1, body, "
                  "bank and cue names in place, the whip art path untouched" % (seat, base, seat))
    sc = pm.seat_constants(13)
    plain, _ = xexclone.official_clone(src, sc["image_base"], sc["pe_name"], name="dllRichter.dll")
    check(pm.find_id_vtable(plain, sc["image_base"]) == VT, "find_id_vtable finds 0x2DA8 in Richter's plain clone")
    rd = lambda p: ddata if p == "dlc:13/data/player/player_richter.def" else None  # noqa: E731
    try:
        d14 = recipes.run("def-clone", recipes._parse_def_clone({"from": {"host": "richter"}, "seat": 14, "fields": {}}),
                          rd)
        d13 = recipes.run("def-clone", recipes._parse_def_clone({"from": {"host": "richter"}, "seat": 13,
                                                                 "fields": {"hp": 400}}), rd)
    except recipes.RecipeError as e:
        check(False, "the def-clone from host richter (%s)" % e)
        return
    body14 = T.seat_names(t, 14)["body_sprite"]
    check("data/opd/player/%s.opd" % d14[0x7C:0x8C].rstrip(b"\0").decode() == body14 and u32(d14, 4) == 14,
          "the def-clone at seat 14: id 14, +0x7C plus .opd is the body sprite %s" % body14)
    check(len(d13) == 168 and u32(d13, 4) == 13 and d13[0x6C:0x72] == b"Test13" and
          d13[0x7C:0x8C] == b"chost13/p_ch13".ljust(16, b"\0") and d13[0x20:0x22] == struct.pack(">H", 400) and
          d13[0x8C:] == ddata[0x8C:] and d13[0x50:0x64] == ddata[0x50:0x64],
          "the def-clone at seat 13: 168 bytes, id, module and model names, the mod's HP, his start items and the six "
          "collection ids")


def test_character():
    import make_test_character as MTC
    from hodlib import charseats, hodmod, modpackage, recipes
    m, _files = MTC.manifest(True, "richter")
    check(m["id"] == "charhost-richter13" and m["behaviour"]["characters"]["test13"]["host"] == "richter" and
          m["characters"][0]["seat"] == 13, "the test character's manifest: charhost-richter13 on the richter host, seat 13")
    check(len({MTC.MODS[k]["weapon"] for k in MTC.MODS}) == len(MTC.MODS) and
          len({MTC.MODS[k]["uuids"][i] for k in MTC.MODS for i in range(3)}) == 3 * len(MTC.MODS),
          "the test characters' weapon indexes and UUIDs all differ (they can be on together)")
    if not os.path.exists(EXE):
        print("skip  the built test character (no development game at %s)" % EXE)
        return
    import make_hodmods
    read = make_hodmods.glyph_reader(EXE)[0]
    if read("dlc:13/data/player/dllRichter.dll") is None:
        print("skip  the built test character (no DLC 13 in the development game)")
        return
    patch_ = hodmod.Patch(MTC.build(EXE, True, "richter"))
    pmf = patch_.m
    kinds = sorted(o["target"].rsplit("/", 1)[1].split("_dlc")[0].split(".")[0] for o in pmf["overlays"])
    check(len(pmf["overlays"]) == 8 and set(kinds) == {"guardset", "subweaponset"},
          "the built mod reads back with 8 overlays (armour base + DLC 2/3/4/7, sub-weapons base + DLC 2/4)")
    cu = MTC.MODS["richter"]["uuids"][1]
    seats = charseats.assign([(patch_.uuid, pmf["id"], [dict(c, seat=14) for c in pmf["characters"]])])
    sub = next(o for o in pmf["overlays"] if o["target"].endswith("data/player/subweaponset.dat"))
    res = seats.resolve(sub["raw_params"], patch_.uuid, pmf["characters"], "test")
    data = read("data/player/subweaponset.dat")
    made = recipes.run("table-bits", recipes.parse("table-bits", dict(res)), read, data)
    check(seats.at.get(cu) == 14 and res["set"] == 0x2000 and
          all(u32(made, 16 + 70 * k + 0x22) & 0x2010 == 0x2010 for k in range(6)),
          "seated at 14: the sub-weapon overlay gives his six base sub-weapons seat 14's bit 0x2000 beside his 0x10")
    sp13 = pmf["packages"][0]
    for seat, sp in ((13, sp13), (14, modpackage.reseat(sp13, 14))):
        out = modpackage.assemble(sp, patch_.files, None, 40, read)
        body = sorted(k for k in out if k.startswith("data/opd/player/"))
        want = sorted(["data/opd/player/chost%d/p_ch%d.opd" % (seat, seat)] +
                      ["data/opd/player/chost%d/%s" % (seat, n) for n in PAGES])
        check(body == want, "seat %d: the body and its 29 pages and palette in chost%d/, nothing in chost/ (%s)" % (
            seat, seat, body[:3]))
        check(out["data/opd/player/chost%d/p_ch%d.opd" % (seat, seat)] ==
              read("dlc:13/data/opd/player/ric/P_0S_RIC.OPD") and
              out["data/opd/player/chost%d/SO_RI_1F.csr" % seat] == read("dlc:13/data/opd/player/ric/SO_RI_1F.csr") and
              out["data/opd/player/chost%d/S0_RI_19.CSR" % seat] == read("dlc:13/data/opd/player/ric/s0_ri_19.csr"),
              "seat %d: the stand-ins are byte for byte Richter's own files" % seat)
        art = sorted(k for k in out if k.startswith("data/opd/weapon/wp/"))
        check(art == ["data/opd/weapon/wp/" + n for n in ART] and
              all(out["data/opd/weapon/wp/" + n] == read("data/opd/weapon/wp/" + n) for n in ART),
              "seat %d: his whip's art (sprite id 0x74), the base game's three files" % seat)
        table = out["data/item/weaponset_dlc40.dat"]
        row = table[16:16 + 150]
        check(u32(row, 0x38) == T.seat_bit(seat) and u32(row, T.sprite_offset(seat)) == 0xFFFFFF74 and
              u32(row, T.sprite_offset(5)) == 0xFFFFFF74 and u32(table, 12) == 0x9A and u32(row, 8) == 17,
              "seat %d: the weapon row at 0x9A, mask 0x%X, Richter's sprite ids in slot %d, whip class 17 kept" % (
                  seat, T.seat_bit(seat), seat))
        d = out["data/player/player_test%d.def" % seat]
        check(len(d) == 168 and u32(d, 4) == seat and u32(d, 0x30) == 0x33 + 0x9A and
              d[0x6C:0x6C + 6] == b"Test%d" % seat and d[0x7C:0x8C].rstrip(b"\0") == b"chost%d/p_ch%d" % (seat, seat),
              "seat %d: the record (id %d) names the package's weapon 0x%X and the seat's module and body" % (
                  seat, seat, 0x33 + 0x9A))
        for lang in ("en", "ja"):
            if "data/sound/VX%s_CH%d.xsb" % ("J" if lang == "ja" else "", seat) not in out:
                check(False, "seat %d: the %s voice bank at the seat's name" % (seat, lang))


if __name__ == "__main__":
    tt = T.load("richter")
    schema(tt)
    motions(tt)
    patches(tt)
    host_entry()
    real(tt)
    test_character()
    print("\n%s" % ("all passed" if not FAILS else "%d FAILED" % len(FAILS)))
    sys.exit(1 if FAILS else 0)
