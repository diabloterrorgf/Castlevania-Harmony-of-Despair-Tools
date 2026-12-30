"""Alucard's character host template and build (tools/charhost/templates/alucard.json, from
docs/research/charhost/ALUCARD_TEMPLATE_RE.md), and the Alucard test character
(make_test_character.py --template alucard).

  .venv/Scripts/python.exe -I tools/charhost/test_alucard.py
Always: alucard.json passes the schema; 13 script-state slots (40-52) on a copy of his state 10's vtable, his own states
37/38 (the mist) and 39 (the command moves) left native; the per-seat patches for seats 12-15 (his private id function
li r3,<seat> at rva 0x11220 behind entries 143/144, entry 147 pointed at the shared li r3,1 as Soma's, the 34-character
body chost<seat>/p_ch<seat>.opd in its 52-byte room, the banks, the 71 VX_ALC_ cue prefixes); the free motion ids; his
sword art from the ar/ folder (P_ARSW00.OPD published as wp/p_wp0c.opd, seat sprite id 0x0C, with T_ARSW01.CSR and C_ARSW01.COL: the exe's
weapon art path 8246CA28 asks a seat for wp/p_wp<id>.opd); the bits (guard rows and the five dark magic spells, no
weapon rows); an alucard host entry with every native_off group. With the development checkout's game (skipped cleanly
without it): dllAlucard.dll and player_default.def against the template, the seat clones 12-15, find_id_vtable on the
plain clone, the def-clone at seats 13 and 14 (164 bytes: five collection ids), and the test character
charhost-alucard13 assembled at seat 13 and re-seated to 14 (body, its 61 pages and palette at the seat's folder, the
sword art, the weapon row). Its .hodmod holds 70 entries (past the old 64-entry cap; MAX_ENTRIES is now 256).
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
VT = 0x2DA0
ID = 0x11220          # (li r3,2; blr: private, entries 143/144 only)
LI1 = 0x11228         # (the module's shared li r3,1; blr: entries 145/150 and the states' accept word)
LI0 = 0x18A50         # (the shared li r3,0; blr: stock entry 147)
BODY = 0x20C0
PAGES = ["C_X2BASE.COL"] + ["T_ARU_%02X.CSR" % k for k in range(0x3D)]
ART = ["C_ARSW01.COL", "T_ARSW01.CSR", "p_wp0c.opd"]
ALUCARD_FREE = [197, 198, 199, 200, 201, 203, 205, 206, 207, 208, 209, 210, 211, 212, 213, 214, 217, 218, 219, 221, 225,
                226, 227, 228, 229, 230, 231, 232, 233, 234, 235, 250, 253, 254, 257, 260, 261, 262, 263, 264, 265, 266,
                267]
GROUPS = ["spells", "weapon_y", "weapon_x", "mist", "shield_guard", "command_moves", "action_53"]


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
    check("alucard" in T.names() and T.validate(t) == [], "alucard is a shipped template and passes the schema")
    check(t["module"]["path"] == "data/player_dll/dllAlucard.dll" and t["base"] == "host:alucard" and
          t["module"]["character_id"] == 2, "its module is the base game's dllAlucard.dll, character id 2")
    check(T.slot_ids(t) == list(range(40, 53)), "13 script-state slots: 40-52 (null in his module)")
    st = t["states"]
    check(st["slot_object"]["states"] == list(range(40, 53)) and st["hurt"] == [26, 27, 28, 30] and
          st["slot_object"]["vtable_rva"] == "0x32B8" and st["slot_object"]["alloc_word_rva"] == "0x41350",
          "engine-made objects for 40-52 on state 10's vtable; hurt states 26-28 and 30 (no state 29)")
    ss = next(h for h in t["hooks"] if h["name"] == "script_states")
    check(ss["state"] == 10 and ss["serves"] == list(range(40, 53)) and
          all(str(s) in st["native"] for s in (10, 37, 38, 39)) and
          not any(s in T.slot_ids(t) for s in (10, 37, 38, 39)),
          "the slots copy state 10's vtable; his 10, the mist (37/38) and the command moves (39) stay native")
    check([p["kind"] for p in t["patches"] if p["name"] in ("id", "package_files")] == ["id_function", "vtable_word"],
          "a private id function and the entry-147 patch (a base-game character answers 0 there)")
    pf = patch(t, "package_files")
    check(pf["entry"] == 147 and pf["stock_rva"] == "0x18A50" and pf["new_rva"] == "0x11228" and
          patch(t, "id")["entries"] == [143, 144], "entry 147: li r3,0 -> the shared li r3,1; the id behind 143/144")
    check(not [g for g in t["native_off"] if g.get("required")] and [g["group"] for g in t["native_off"]] == GROUPS,
          "native_off groups %s, none required" % ", ".join(GROUPS))
    mist = next(g for g in t["native_off"] if g["group"] == "mist")
    sg = next(g for g in t["native_off"] if g["group"] == "shield_guard")
    check(mist["suppress_pressed"] == "0x100" and sg["clear_bits"]["offset"] == 528 and
          sg["clear_bits"]["bits"] == "0x100",
          "mist: pressed 0x100 (RB); shield guard: ctrl+528 bit 0x100 cleared after init")
    w = t["equipment"]["weapon"]
    check(w["index"] == 47 and w["item"] == "0x62" and w["mask"] == "0x2" and w["sprites"] == "0xFFFFFF00" and
          w["seat_sprites"] == "0xFFFFFF0C" and
          w["art"]["folder"] == "data/opd/weapon/ar/" and w["art"]["publish"] == {"p_wp0c.opd": "P_ARSW00.OPD"},
          "his sword: base weapon 47 (item 0x62), sprite 0x00, the seat's row sprite 0x0C (p_wp00.opd is a game "
          "file), ar/P_ARSW00.OPD published as wp/p_wp0c.opd")
    check(sorted(n for _p, n, _s in T.weapon_art(t)) == ART and
          [p for p, n, _s in T.weapon_art(t) if n == "p_wp0c.opd"] == ["data/opd/weapon/ar/P_ARSW00.OPD"],
          "the package's wp/ files: p_wp0c.opd (his P_ARSW00.OPD) and the page and palette it names")
    tables = [b["table"] for b in t["equipment"]["bits"]]
    check("data/player/darkmagicset.dat" in tables and not [x for x in tables if "weaponset" in x] and
          all(b["test"] == "0x2" for b in t["equipment"]["bits"]),
          "bits: his guard rows and the dark magic spells (bit 0x2); no weapon rows (their ar/ sprite ids)")
    refused(t, lambda c: patch(c, "body_sprite").update(
        value="data/opd/player/characterhostseat{seat}/p_characterseat{seat}.opd"), "don't fit 52",
        "a body name past his 51 characters")
    refused(t, lambda c: patch(c, "voice_cues").update(value="VX_CH{seat}_"), "not as long",
            "a cue prefix of another length")
    refused(t, lambda c: c["equipment"]["weapon"]["art"]["files"].pop("T_ARSW01.CSR"), "T_AR*.CSR",
            "the sword art without its page")
    refused(t, lambda c: c["equipment"]["weapon"]["art"].update(folder="data/opd/weapon/aru/"), "art folder",
            "an art folder other than wp/ or ar/")
    refused(t, lambda c: c["equipment"]["weapon"]["art"]["files"].update({"P_ARUBAT.OPD": "0" * 64}), "no p_/f_/c_",
            "an ar/ name outside P_ARSW/P_ARSH")
    check(T.ART_GAME_RE.match("P_ARSH0B.OPD") and T.ART_GAME_RE.match("C_ARSW0C.COL") and
          not T.ART_GAME_RE.match("p_arsw00.opd") and not T.ART_GAME_RE.match("F_WOLF00.CSR"),
          "the ar/ names: upper case P_AR/T_AR/C_AR SW or SH with two hex digits; his wolf art isn't weapon art")


def patches(t):
    for seat in T.SEATS:
        base = 0x85000000 + 0x10000 * seat
        ps = {p["name"]: p for p in T.seat_patches(t, seat, base)}
        ok = all(len(p["stock"]) == len(p["new"]) for p in ps.values())
        ok = ok and ps["id"]["rva"] == ID and ps["id"]["stock"] == bytes.fromhex("386000024e800020") \
            and ps["id"]["new"] == struct.pack(">II", 0x38600000 | seat, 0x4E800020)
        ok = ok and ps["package_files"]["new"] == struct.pack(">I", base + LI1)
        cues = [p for n, p in ps.items() if n.startswith("voice_cues_")]
        ok = ok and len(cues) == 71 and all(p["stock"] == b"VX_ALC_" and p["new"] == b"VX_C%d_" % seat for p in cues)
        names = T.seat_names(t, seat)
        ok = ok and names == {"body_sprite": "data/opd/player/chost%d/p_ch%d.opd" % (seat, seat),
                              "voice_bank_en": "\\data\\sound\\VX_CH%d" % seat,
                              "voice_bank_ja": "\\data\\sound\\VXJ_CH%d" % seat}
        ok = ok and ps["body_sprite"]["rva"] == BODY and len(ps["body_sprite"]["new"]) == 52
        ok = ok and T.seat_prefixes(t, seat) == {"voice_cues": "VX_C%d_" % seat}
        check(ok, "seat %d: li r3,%d at rva 0x11220, entry 147 -> li r3,1, 71 cue prefixes VX_C%d_, the body "
                  "chost%d/p_ch%d.opd in its 52-byte room, the banks" % (seat, seat, seat, seat, seat))
    check(T.id_address_rva(t) == ID, "the id's rva in a host clone: his own function")
    rows = {r[0]: r for r in T.def_rows(t)}
    check(rows["model_folder"][4] == "chost{seat}/p_ch{seat}" and rows["collection_count"][3] == 5 and
          rows["weapon"][3] == 0x62 and rows["collection_4"][1] == 0xA0 and rows["item_0"][3] == 0x73C,
          "def rows: the model folder the body's path, 5 collection ids (dark magic, to +0xA0), weapon item 0x62")


def motions(t):
    check(T.free_motions(t) == ALUCARD_FREE and len(ALUCARD_FREE) == 43, "host:alucard's 43 free motion ids")
    used = {151, 157, 162, 163, 164, 165, 166, 167, 168, 169, 175, 181, 183, 184, 185, 186, 187, 188, 193, 196, 202,
            204, 215, 216, 220, 223, 236, 237, 238, 239, 244, 251, 252, 255, 256, 258, 259}
    check(not used & set(ALUCARD_FREE) and min(ALUCARD_FREE) > 196,
          "no id the module writes, passes or compares; none below 197")


def host_entry():
    from hodlib import behaviourmod
    try:
        r = behaviourmod._host({"character": "x", "host": "alucard", "scripts": ["s"], "native_off": GROUPS},
                               "ninja", ["s"], [], [])
    except Exception as e:  # noqa: BLE001
        check(False, "an alucard host entry parses (%s)" % e)
        return
    check(sorted(r["native_off"]) == sorted(GROUPS), "an alucard host entry takes each native_off group")
    n, size = behaviourmod.host_motions("alucard")
    check(n == 43 and size == 268, "the Mod Loader reads his 43 free motion ids (%s, %s)" % (n, size))


def real(t):
    path = T.default_module(t)
    from hodlib import enemyclone, recipes, xexclone
    if not path or not os.path.isfile(enemyclone.HODXEX):
        print("skip  Alucard's module file (no recomps/gamefiles dllAlucard.dll or no hodxex.exe)")
        return
    with open(path, "rb") as f:
        src = f.read()
    errs = T.check_module(t, src)
    check(errs == [], "dllAlucard.dll: sha, image sha, every vtable word, stock byte and fingerprint (%s)" % (
        "; ".join(errs[:3]) or "all hold"))
    dpath = os.path.join(os.path.dirname(os.path.dirname(path)), "player", "player_default.def")
    with open(dpath, "rb") as f:
        ddata = f.read()
    derrs = T.check_def(t, ddata)
    check(derrs == [], "player_default.def (record 1): sha, size and every stock field (%s)" % (
        "; ".join(derrs[:3]) or "all hold"))
    image = T.unpack(src)
    base0 = T.num(t["module"]["image_base"])
    check(sorted(pm.image_refs(image, base0, base0 + ID)) == [VT + 4 * 143, VT + 4 * 144] and
          pm.shared_id_refs(image, base0, base0 + ID, VT) == [] and
          u32(image, VT + 4 * 147) == base0 + LI0 and image[LI0:LI0 + 8].hex() == "386000004e800020" and
          image[LI1:LI1 + 8].hex() == "386000014e800020",
          "the plain image: the id function referred to by entries 143/144 only; entry 147 -> li r3,0")
    for seat in T.SEATS:
        base = pm.seat_constants(seat)["image_base"]
        try:
            out, rep = B.clone(t, src, seat)
        except B.HostBuildError as e:
            check(False, "seat %d's clone (%s)" % (seat, e))
            continue
        im = out[u32(out, 8):]
        ok = pm.id_function(out, base, VT) == (base + ID, seat)
        ok = ok and u32(im, VT + 4 * 147) == base + LI1 and im[LI0:LI0 + 8].hex() == "386000004e800020"
        ok = ok and all(im[T.num(r):T.num(r) + 7] == b"VX_C%d_" % seat for r in patch(t, "voice_cues")["rvas"])
        ok = ok and im[BODY:BODY + 52].rstrip(b"\0") == b"data/opd/player/chost%d/p_ch%d.opd" % (seat, seat)
        ok = ok and im[0x2090:0x20A8].rstrip(b"\0") == b"\\data\\sound\\VX_CH%d" % seat
        ok = ok and im[0x20A8:0x20C0].rstrip(b"\0") == b"\\data\\sound\\VXJ_CH%d" % seat
        ok = ok and rep["prefixes"] == {"voice_cues": "VX_C%d_" % seat}
        check(ok, "seat %d's clone (0x%08X): the id answers %d, entry 147 li r3,1 (the shared li r3,0 untouched), "
                  "body, bank and cue names in place" % (seat, base, seat))
    sc = pm.seat_constants(13)
    plain, _ = xexclone.official_clone(src, sc["image_base"], sc["pe_name"], name="dllAlucard.dll")
    check(pm.find_id_vtable(plain, sc["image_base"]) == VT, "find_id_vtable finds 0x2DA0 in Alucard's plain clone")
    rd = lambda p: ddata if p == "data/player/player_default.def" else None  # noqa: E731
    try:
        d14 = recipes.run("def-clone", recipes._parse_def_clone({"from": {"host": "alucard"}, "seat": 14,
                                                                 "fields": {}}), rd)
        d13 = recipes.run("def-clone", recipes._parse_def_clone({"from": {"host": "alucard"}, "seat": 13,
                                                                 "fields": {"hp": 400}}), rd)
    except recipes.RecipeError as e:
        check(False, "the def-clone from host alucard (%s)" % e)
        return
    body14 = T.seat_names(t, 14)["body_sprite"]
    check("data/opd/player/%s.opd" % d14[0x7C:0x8C].rstrip(b"\0").decode() == body14 and u32(d14, 4) == 14,
          "the def-clone at seat 14: id 14, +0x7C plus .opd is the body sprite %s" % body14)
    rec = ddata[0x158:]
    check(len(d13) == 164 and u32(d13, 0) == 1 and u32(d13, 4) == 13 and d13[0x6C:0x72] == b"Test13" and
          d13[0x7C:0x8C] == b"chost13/p_ch13".ljust(16, b"\0") and d13[0x20:0x22] == struct.pack(">H", 400) and
          d13[0x8C:0xA4] == rec[0x88:0xA0] and d13[0x50:0x64] == rec[0x4C:0x60],
          "the def-clone at seat 13: 164 bytes (count 1 + his record), id, module and model names, the mod's HP, his "
          "start item and the five dark magic collection ids")


def test_character():
    import make_test_character as MTC
    from hodlib import charseats, hodmod, modpackage
    m, _files = MTC.manifest(True, "alucard")
    check(m["id"] == "charhost-alucard13" and m["behaviour"]["characters"]["test13"]["host"] == "alucard" and
          m["characters"][0]["seat"] == 13,
          "the test character's manifest: charhost-alucard13 on the alucard host, seat 13")
    check(len({MTC.MODS[k]["weapon"] for k in MTC.MODS}) == len(MTC.MODS) and
          len({MTC.MODS[k]["uuids"][i] for k in MTC.MODS for i in range(3)}) == 3 * len(MTC.MODS),
          "the test characters' weapon indexes and UUIDs all differ (they can be on together)")
    if not os.path.exists(EXE):
        print("skip  the built test character (no development game at %s)" % EXE)
        return
    import make_hodmods
    read = make_hodmods.glyph_reader(EXE)[0]
    if read("data/player_dll/dllAlucard.dll") is None:
        print("skip  the built test character (no dllAlucard.dll in the development game)")
        return
    data = MTC.build(EXE, True, "alucard")
    patch_ = hodmod.Patch(data)
    import io
    import zipfile
    n = len(zipfile.ZipFile(io.BytesIO(data)).infolist())
    check(64 < n <= hodmod.MAX_ENTRIES, "the built .hodmod reads back: %d entries (his body's 61 pages, palette and "
          "body, 4 banks, manifest, script, portrait), past the old cap of 64" % n)
    pmf = patch_.m
    kinds = sorted(o["target"].rsplit("/", 1)[1].split("_dlc")[0].split(".")[0] for o in pmf["overlays"])
    check(set(kinds) == {"guardset", "darkmagicset"} and kinds.count("darkmagicset") == 1,
          "the built mod's overlays: armour base + DLC 2/3/4/7 and the dark magic spells (%s)" % kinds)
    cu = MTC.MODS["alucard"]["uuids"][1]
    seats = charseats.assign([(patch_.uuid, pmf["id"], [dict(c, seat=14) for c in pmf["characters"]])])
    check(seats.at.get(cu) == 14, "the character seats at 14 when asked")
    sp13 = pmf["packages"][0]
    for seat, sp in ((13, sp13), (14, modpackage.reseat(sp13, 14))):
        out = modpackage.assemble(sp, patch_.files, None, 40, read)
        body = sorted(k for k in out if k.startswith("data/opd/player/"))
        want = sorted(["data/opd/player/chost%d/p_ch%d.opd" % (seat, seat)] +
                      ["data/opd/player/chost%d/%s" % (seat, n) for n in PAGES])
        check(body == want, "seat %d: the body and its 61 pages and palette in chost%d/, nothing in chost/ (%s)" % (
            seat, seat, body[:3]))
        check(out["data/opd/player/chost%d/p_ch%d.opd" % (seat, seat)] == read("data/opd/player/aru/P_ARU_00.OPD")
              and out["data/opd/player/chost%d/T_ARU_3C.CSR" % seat] == read("data/opd/player/aru/T_ARU_3C.CSR"),
              "seat %d: the stand-ins are byte for byte Alucard's own files" % seat)
        art = sorted(k for k in out if k.startswith("data/opd/weapon/"))
        check(art == ["data/opd/weapon/wp/" + n for n in ART] and
              out["data/opd/weapon/wp/p_wp0c.opd"] == read("data/opd/weapon/ar/P_ARSW00.OPD") and
              out["data/opd/weapon/wp/T_ARSW01.CSR"] == read("data/opd/weapon/ar/T_ARSW01.CSR"),
              "seat %d: his sword's art in the package's wp/ (sprite id 0x0C: P_ARSW00.OPD as p_wp0c.opd)" % seat)
        table = out["data/item/weaponset_dlc40.dat"]
        row = table[16:16 + 150]
        check(u32(row, 0x38) == T.seat_bit(seat) and u32(row, T.sprite_offset(seat)) == 0xFFFFFF0C and
              u32(row, T.sprite_offset(2)) == 0xFFFFFF0C and u32(table, 12) == 0x9C and u32(row, 8) == 4,
              "seat %d: the weapon row at 0x9C, mask 0x%X, sprite id 0x0C in slot %d and in his own slot 2 (OpenHoD "
              "weapon_sprites.like = Alucard reads it), "
              "sword class 4 kept" % (
                  seat, T.seat_bit(seat), seat))
        d = out["data/player/player_test%d.def" % seat]
        check(len(d) == 164 and u32(d, 4) == seat and u32(d, 0x30) == 0x33 + 0x9C and
              d[0x6C:0x6C + 6] == b"Test%d" % seat and d[0x7C:0x8C].rstrip(b"\0") == b"chost%d/p_ch%d" % (seat, seat),
              "seat %d: the record (id %d) names the package's weapon 0x%X and the seat's module and body" % (
                  seat, seat, 0x33 + 0x9C))
        for lang in ("en", "ja"):
            if "data/sound/VX%s_CH%d.xsb" % ("J" if lang == "ja" else "", seat) not in out:
                check(False, "seat %d: the %s voice bank at the seat's name" % (seat, lang))


if __name__ == "__main__":
    tt = T.load("alucard")
    schema(tt)
    motions(tt)
    patches(tt)
    host_entry()
    real(tt)
    test_character()
    print("\n%s" % ("all passed" if not FAILS else "%d FAILED" % len(FAILS)))
    sys.exit(1 if FAILS else 0)
