"""Jonathan's character host template and build (tools/charhost/templates/jonathan.json, from
docs/research/charhost/JONATHAN_TEMPLATE_RE.md), and the Jonathan test character (make_test_character.py --template
jonathan).

  .venv/Scripts/python.exe -I tools/charhost/test_jonathan.py
Always: jonathan.json passes the schema; 9 script-state slots (44-52) on a copy of his state 38's vtable, his own
states 37-43 (four command specials, the 0x100 MP skill on the ground and in the air, the whip hold) and 10 left
native; his def is record 2 of player_default.def (file 0x1F8, 188 bytes: cut 0xC0); the per-seat patches for seats
12-15 (his private id function li r3,<seat> at rva 0x117D8 behind entries 143/144/287, entry 147 -> the shared
li r3,1, the 34-character body sprite chost<seat>/p_ch<seat>.opd in its 36-byte room, the banks, the 70 VX_JON_ cue
prefixes); the free motion ids; his whip art p_wp75 (the exe's plain wp/p_wp%02x.opd form); a jonathan host entry with
every native_off group. With the development checkout's game (skipped cleanly without it): dllJonathan.dll and
player_default.def against the template, the seat clones 12-15 (the id answers the seat through all three entries,
entry 147 li r3,1, the names in place), find_id_vtable on the plain clone, the def-clone at seats 13 and 14, and the
built test character charhost-jonathan13 assembled at seat 13 and re-seated to 14 (body, its 27 pages and palette at
the seat's folder, the three whip art files, the weapon row's mask, sprite slot and whip class 17, the record's weapon).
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
VT = 0x2E18
ID = 0x117D8          # (li r3,3; blr: private, entries 143/144/287 only)
YES, NO = 0x16468, 0x16A88   # (the module's shared li r3,1 / li r3,0; blr: entry 147's new and stock target)
BODY = 0x20EC
REC = 0x1F8
PAGES = ["C_TPM.COL"] + ["f_tpm%02x.csr" % k for k in range(0x1A)] + ["f_tpm1A.csr"]
ART = ["c_wp75.col", "f_wp75.csr", "p_wp75.opd"]
JONATHAN_FREE = [197, 198, 199, 200, 201, 203, 214, 215, 216, 228, 229, 230, 231, 232, 233, 242, 245, 247, 249, 250,
                 258, 260, 261, 262, 263, 264, 265, 266, 267]
GROUPS = ["subweapon", "weapon_y", "whip", "mp_skill", "action_53"]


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
    check("jonathan" in T.names() and T.validate(t) == [], "jonathan is a shipped template and passes the schema")
    check(t["module"]["path"] == "data/player_dll/dllJonathan.dll" and t["base"] == "host:jonathan" and
          t["module"]["character_id"] == 3, "its module is the base game's dllJonathan.dll, character id 3")
    check(T.slot_ids(t) == list(range(44, 53)), "9 script-state slots: 44-52 (null in his module)")
    st = t["states"]
    check(st["slot_object"]["states"] == list(range(44, 53)) and st["hurt"] == [26, 27, 28, 30] and
          st["slot_object"]["vtable_rva"] == "0x3484",
          "engine-made objects for 44-52 on state 38's vtable; hurt states 26-28 and 30 (no state 29, as Julius)")
    ss = next(h for h in t["hooks"] if h["name"] == "script_states")
    native = (10, 37, 38, 39, 40, 41, 42, 43)
    check(ss["state"] == 38 and ss["serves"] == list(range(44, 53)) and ss["direct_calls"] == 0 and
          all(str(s) in st["native"] for s in native) and not any(s in T.slot_ids(t) for s in native),
          "the slots copy state 38's vtable; his 10 and 37-43 stay native (commands, MP skill, whip hold)")
    check([p["kind"] for p in t["patches"] if p["kind"] in ("id_stub", "vtable_word")] == ["vtable_word"] and
          patch(t, "package_files")["entry"] == 147, "no id stub (his id function is private); entry 147 re-pointed")
    check(patch(t, "id")["entries"] == [143, 144, 287], "the id function is behind entries 143, 144 and 287")
    check(not [g for g in t["native_off"] if g.get("required")] and [g["group"] for g in t["native_off"]] == GROUPS,
          "native_off groups %s, none required" % ", ".join(GROUPS))
    masks = {g["group"]: g.get("suppress_pressed") for g in t["native_off"]}
    s53 = next(h for h in t["hooks"] if h["name"] == "state_53")
    a53 = next(g for g in t["native_off"] if g["group"] == "action_53")
    check(masks == {"subweapon": "0x80", "weapon_y": "0x40", "whip": "0x20", "mp_skill": "0x100", "action_53": None} and
          a53["redirect_state"] == {"from": 53, "to": 1} and s53["vtable_rva"] == "0x3AF0" and
          [s53["functions"][k]["rva"] for k in ("enter", "update", "exit")] == ["0x1AFE8", "0x1B0C8", "0x1B248"],
          "native_off masks: sub-weapon 0x80, Y 0x40, whip 0x20, the MP skill 0x100; action_53 sends 53 to 1 through "
          "state 53's vtable 0x3AF0")
    f = t["fields"]
    check((f["whip_hold"]["offset"], f["whip_hold"]["type"]) == (840, "u8") and f["skill_mp"]["offset"] == 764 and
          f["capabilities"]["offset"] == 528,
          "fields: the whip-hold byte ctrl+0x348, the MP skill's cost ctrl+764, the capability bits ctrl+528")
    check(T.num(t["def"]["record"]) == REC and T.num(t["def"]["cut"]) == 0xC0,
          "his def is record 2 of player_default.def (file 0x1F8), 188 bytes: cut 0xC0 in the moved bytes")
    w = t["equipment"]["weapon"]
    check(w["index"] == 123 and w["item"] == "0xAE" and w["sprites"] == "0xFFFFFF75" and w["mask"] == "0x1C" and
          sorted(w["art"]["files"]) == ART and T.weapon_art(t)[0][1] in ART,
          "his whip: base weapon 123 (item 0xAE), sprite 0x75, three art files under their own names")
    bits = t["equipment"]["bits"]
    check(all(b["test"] == "0x4" for b in bits) and [b["rows"] for b in bits] == [151, 5, 4, 5, 5, 12, 1, 4],
          "his bit 0x4: armour (base 151, DLC 2/3/4/7) and sub-weapons (base 12, DLC 2: 1, DLC 4: 4)")
    refused(t, lambda c: patch(c, "body_sprite").update(
        value="data/opd/player/characterhost{seat}/p_ch{seat}.opd"), "don't fit 36", "a body name past his 35 characters")
    refused(t, lambda c: patch(c, "voice_cues").update(value="VX_CH{seat}_"), "not as long", "a cue prefix of another length")
    refused(t, lambda c: patch(c, "package_files").update(new_rva="0x1646A"), "inside the code", "an unaligned target")
    refused(t, lambda c: c["def"]["fields"]["collection_11"].update(offset="0xC0"), "runs past the record",
            "a field past the moved record's cut")


def patches(t):
    for seat in T.SEATS:
        base = 0x85000000 + 0x10000 * seat
        ps = {p["name"]: p for p in T.seat_patches(t, seat, base)}
        ok = all(len(p["stock"]) == len(p["new"]) for p in ps.values())
        ok = ok and ps["id"]["rva"] == ID and ps["id"]["stock"] == bytes.fromhex("386000034e800020") \
            and ps["id"]["new"] == struct.pack(">II", 0x38600000 | seat, 0x4E800020)
        pf = ps["package_files"]
        ok = ok and pf["rva"] == VT + 4 * 147 == 0x3064 and pf["stock"] == struct.pack(">I", base + NO) \
            and pf["new"] == struct.pack(">I", base + YES)
        cues = [p for n, p in ps.items() if n.startswith("voice_cues_")]
        ok = ok and len(cues) == 70 and all(p["stock"] == b"VX_JON_" and p["new"] == b"VX_C%d_" % seat for p in cues)
        names = T.seat_names(t, seat)
        ok = ok and names == {"body_sprite": "data/opd/player/chost%d/p_ch%d.opd" % (seat, seat),
                              "voice_bank_en": "\\data\\sound\\VX_CH%d" % seat,
                              "voice_bank_ja": "\\data\\sound\\VXJ_CH%d" % seat}
        ok = ok and ps["body_sprite"]["rva"] == BODY and len(ps["body_sprite"]["new"]) == 36
        mf = T.seat_value(t["def"]["fields"]["model_folder"]["clone"], seat)
        ok = ok and "data/opd/player/%s.opd" % mf == names["body_sprite"] and len(mf) < 16
        ok = ok and T.seat_prefixes(t, seat) == {"voice_cues": "VX_C%d_" % seat}
        check(ok, "seat %d: li r3,%d at rva 0x117D8, entry 147 (word 0x3064) -> li r3,1 at 0x16468, 70 cue prefixes "
                  "VX_C%d_, the body chost%d/p_ch%d.opd in its 36-byte room, the banks" % (seat, seat, seat, seat, seat))
    check(T.id_address_rva(t) == ID, "the id's rva in a host clone: his own function")
    rows = {r[0]: r for r in T.def_rows(t)}
    check(rows["model_folder"][4] == "chost{seat}/p_ch{seat}" and rows["collection_count"][3] == 12 and
          rows["weapon"][3] == 0xAE and rows["collection_11"][1] == 0xBC and rows["collection_11"][3] == 0x61A,
          "def rows: the model folder the body's path, 12 collection ids (0x60F-0x61A, to +0xBC), weapon item 0xAE")


def motions(t):
    check(T.free_motions(t) == JONATHAN_FREE and len(JONATHAN_FREE) == 29, "host:jonathan's 29 free motion ids")
    used = {187, 188, 189, 191, 192, 193, 202, 204, 217, 218, 222, 224, 226, 234, 235, 239, 240, 244, 246, 251, 259}
    check(not used & set(JONATHAN_FREE) and min(JONATHAN_FREE) > 196,
          "no id the module writes, passes or compares; none below 197 (entry 285's reach)")


def host_entry():
    from hodlib import behaviourmod
    try:
        r = behaviourmod._host({"character": "x", "host": "jonathan", "scripts": ["s"], "native_off": GROUPS},
                               "ninja", ["s"], [], [])
    except Exception as e:  # noqa: BLE001
        check(False, "a jonathan host entry parses (%s)" % e)
        return
    check(sorted(r["native_off"]) == sorted(GROUPS), "a jonathan host entry takes each native_off group")
    n, size = behaviourmod.host_motions("jonathan")
    check(n == 29 and size == 268, "the Mod Loader reads his 29 free motion ids (%s, %s)" % (n, size))


def real(t):
    path = T.default_module(t)
    from hodlib import enemyclone, recipes, xexclone
    if not path or not os.path.isfile(enemyclone.HODXEX):
        print("skip  Jonathan's module file (no recomps/gamefiles data/player_dll/dllJonathan.dll or no hodxex.exe)")
        return
    with open(path, "rb") as f:
        src = f.read()
    errs = T.check_module(t, src)
    check(errs == [], "dllJonathan.dll: sha, image sha, every vtable word, stock byte and fingerprint (%s)" % (
        "; ".join(errs[:3]) or "all hold"))
    dpath = os.path.join(os.path.dirname(os.path.dirname(path)), "player", "player_default.def")
    with open(dpath, "rb") as f:
        ddata = f.read()
    derrs = T.check_def(t, ddata)
    check(derrs == [], "player_default.def record 2: sha, size and every stock field (%s)" % (
        "; ".join(derrs[:3]) or "all hold"))
    image = T.unpack(src)
    base0 = T.num(t["module"]["image_base"])
    check(sorted(pm.image_refs(image, base0, base0 + ID)) == [VT + 4 * 143, VT + 4 * 144, VT + 4 * 287] and
          pm.shared_id_refs(image, base0, base0 + ID, VT) == [] and
          u32(image, VT + 4 * 147) == base0 + NO and image[NO:NO + 8].hex() == "386000004e800020" and
          image[YES:YES + 8].hex() == "386000014e800020" and u32(image, VT + 4 * 286) == base0 + NO and
          image[0x2098:0x20B5] == b"data/opd/weapon/wp/p_wp75.opd",
          "the plain image: the id function referred to by entries 143/144/287 only (none outside the vtable); entry "
          "147 -> li r3,0 (a base-game character); entry 286 -> li r3,0 (so the exe never asks 287); the whip art path")
    for seat in T.SEATS:
        base = pm.seat_constants(seat)["image_base"]
        try:
            out, rep = B.clone(t, src, seat)
        except B.HostBuildError as e:
            check(False, "seat %d's clone (%s)" % (seat, e))
            continue
        im = out[u32(out, 8):]
        at = u32(im, VT + 4 * 147) - base
        ok = pm.id_function(out, base, VT) == (base + ID, seat) and u32(im, VT + 4 * 287) == base + ID
        ok = ok and pm.shared_id_refs(im, base, base + ID, VT) == []
        ok = ok and at == YES and im[YES:YES + 8].hex() == "386000014e800020"
        ok = ok and all(im[T.num(r):T.num(r) + 7] == b"VX_C%d_" % seat for r in patch(t, "voice_cues")["rvas"])
        ok = ok and im[BODY:BODY + 36].rstrip(b"\0") == b"data/opd/player/chost%d/p_ch%d.opd" % (seat, seat)
        ok = ok and im[0x20B8:0x20D0].rstrip(b"\0") == b"\\data\\sound\\VX_CH%d" % seat
        ok = ok and im[0x20D0:0x20EC].rstrip(b"\0") == b"\\data\\sound\\VXJ_CH%d" % seat
        ok = ok and im[0x2098:0x20B5] == b"data/opd/weapon/wp/p_wp75.opd"
        ok = ok and rep["prefixes"] == {"voice_cues": "VX_C%d_" % seat}
        ok = ok and T.check_image(t, im, base, seat) == []
        check(ok, "seat %d's clone (0x%08X): the id answers %d (entries 143/144/287), entry 147 -> li r3,1 (files from "
                  "the package), body, bank and cue names in place, the whip art path untouched, check_image clean"
              % (seat, base, seat))
    sc = pm.seat_constants(13)
    plain, _ = xexclone.official_clone(src, sc["image_base"], sc["pe_name"], name="dllJonathan.dll")
    check(pm.find_id_vtable(plain, sc["image_base"]) == VT, "find_id_vtable finds 0x2E18 in Jonathan's plain clone")
    for seat in (13, 14):
        try:
            r = recipes._parse_def_clone({"from": {"host": "jonathan"}, "seat": seat, "fields": {"hp": 400}})
            d = recipes.run("def-clone", r, lambda p: ddata if p == "data/player/player_default.def" else None)
        except recipes.RecipeError as e:
            check(False, "the def-clone from host jonathan at seat %d (%s)" % (seat, e))
            continue
        body = T.seat_names(t, seat)["body_sprite"]
        check(len(d) == 0xC0 and d[:4] == b"\0\0\0\1" and d[4:8] == struct.pack(">I", seat)
              and d[0x6C:0x7C] == (b"Test%d" % seat).ljust(16, b"\0") and d[0x20:0x22] == struct.pack(">H", 400)
              and "data/opd/player/%s.opd" % d[0x7C:0x8C].rstrip(b"\0").decode() == body
              and u32(d, 0x30) == 0xAE and d[0x8C:0x8E] == b"\x02\x0c"
              and d[0x90:0xC0] == ddata[REC + 0x8C:REC + 0xBC] and d[0x50:0x64] == ddata[REC + 0x4C:REC + 0x60],
              "the def-clone from host jonathan at seat %d: one 188-byte record (count 1), the seat's id and module "
              "name, +0x7C %s + .opd = the body sprite, the mod's HP, his start items and twelve sub-weapons kept"
              % (seat, d[0x7C:0x8C].rstrip(b"\0").decode()))


def test_character():
    import make_test_character as MTC
    from hodlib import charseats, hodmod, modpackage, recipes
    m, _files = MTC.manifest(True, "jonathan")
    check(m["id"] == "charhost-jonathan13" and m["behaviour"]["characters"]["test13"]["host"] == "jonathan" and
          m["characters"][0]["seat"] == 13, "the test character's manifest: charhost-jonathan13 on the jonathan host, "
                                            "seat 13")
    check(len({MTC.MODS[k]["weapon"] for k in MTC.MODS}) == len(MTC.MODS) and
          len({MTC.MODS[k]["uuids"][i] for k in MTC.MODS for i in range(3)}) == 3 * len(MTC.MODS),
          "the test characters' weapon indexes and UUIDs all differ (they can be on together)")
    if not os.path.exists(EXE):
        print("skip  the built test character (no development game at %s)" % EXE)
        return
    import make_hodmods
    read = make_hodmods.glyph_reader(EXE)[0]
    if read("data/player_dll/dllJonathan.dll") is None:
        print("skip  the built test character (no base-game dllJonathan.dll in the development game)")
        return
    patch_ = hodmod.Patch(MTC.build(EXE, True, "jonathan"))
    pmf = patch_.m
    kinds = sorted(o["target"].rsplit("/", 1)[1].split("_dlc")[0].split(".")[0] for o in pmf["overlays"])
    check(len(pmf["overlays"]) == 8 and set(kinds) == {"guardset", "subweaponset"},
          "the built mod reads back with 8 overlays (armour base + DLC 2/3/4/7, sub-weapons base + DLC 2/4)")
    cu = MTC.MODS["jonathan"]["uuids"][1]
    seats = charseats.assign([(patch_.uuid, pmf["id"], [dict(c, seat=14) for c in pmf["characters"]])])
    sub = next(o for o in pmf["overlays"] if o["target"].endswith("data/player/subweaponset.dat"))
    res = seats.resolve(sub["raw_params"], patch_.uuid, pmf["characters"], "test")
    data = read("data/player/subweaponset.dat")
    made = recipes.run("table-bits", recipes.parse("table-bits", dict(res)), read, data)
    check(seats.at.get(cu) == 14 and res["set"] == 0x2000 and
          all(u32(made, 16 + 70 * k + 0x22) & 0x2004 == 0x2004 for k in range(12)),
          "seated at 14: the sub-weapon overlay gives his twelve base sub-weapons seat 14's bit 0x2000 beside his 0x4")
    sp13 = pmf["packages"][0]
    for seat, sp in ((13, sp13), (14, modpackage.reseat(sp13, 14))):
        out = modpackage.assemble(sp, patch_.files, None, 40, read)
        body = sorted(k for k in out if k.startswith("data/opd/player/"))
        want = sorted(["data/opd/player/chost%d/p_ch%d.opd" % (seat, seat)] +
                      ["data/opd/player/chost%d/%s" % (seat, n) for n in PAGES])
        check(body == want, "seat %d: the body and its 27 pages and palette in chost%d/, nothing in chost/ (%s)" % (
            seat, seat, body[:3]))
        check(out["data/opd/player/chost%d/p_ch%d.opd" % (seat, seat)] == read("data/opd/player/tpm/P_TPM.OPD")
              and out["data/opd/player/chost%d/f_tpm1A.csr" % seat] == read("data/opd/player/tpm/f_tpm1A.csr"),
              "seat %d: the stand-ins are byte for byte Jonathan's own files" % seat)
        art = sorted(k for k in out if k.startswith("data/opd/weapon/wp/"))
        check(art == ["data/opd/weapon/wp/" + n for n in ART] and
              all(out["data/opd/weapon/wp/" + n] == read("data/opd/weapon/wp/" + n) for n in ART),
              "seat %d: his whip's art (sprite id 0x75), the base game's three files" % seat)
        table = out["data/item/weaponset_dlc40.dat"]
        row = table[16:16 + 150]
        check(u32(row, 0x38) == T.seat_bit(seat) and u32(row, T.sprite_offset(seat)) == 0xFFFFFF75 and
              u32(row, T.sprite_offset(3)) == 0xFFFFFF75 and u32(table, 12) == 0x9B and u32(row, 8) == 17,
              "seat %d: the weapon row at 0x9B, mask 0x%X, Jonathan's sprite id 0x75 in slot %d, whip class 17 kept" % (
                  seat, T.seat_bit(seat), seat))
        d = out["data/player/player_test%d.def" % seat]
        check(len(d) == 0xC0 and u32(d, 4) == seat and u32(d, 0x30) == 0x33 + 0x9B and
              d[0x6C:0x6C + 6] == b"Test%d" % seat and d[0x7C:0x8C].rstrip(b"\0") == b"chost%d/p_ch%d" % (seat, seat),
              "seat %d: the record (id %d) names the package's weapon 0x%X and the seat's module and body" % (
                  seat, seat, 0x33 + 0x9B))
        for lang in ("en", "ja"):
            if "data/sound/VX%s_CH%d.xsb" % ("J" if lang == "ja" else "", seat) not in out:
                check(False, "seat %d: the %s voice bank at the seat's name" % (seat, lang))


if __name__ == "__main__":
    tt = T.load("jonathan")
    schema(tt)
    motions(tt)
    patches(tt)
    host_entry()
    real(tt)
    test_character()
    print("\n%s" % ("all passed" if not FAILS else "%d FAILED" % len(FAILS)))
    sys.exit(1 if FAILS else 0)
