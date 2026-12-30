"""Julius's character host template and build (tools/charhost/templates/julius.json, from
docs/research/charhost/JULIUS_TEMPLATE_RE.md), and the Julius test character (make_test_character.py --template julius).

  .venv/Scripts/python.exe -I tools/charhost/test_julius.py
Always: julius.json passes the schema; 11 script-state slots (42-52) on a copy of his state 10's vtable, his own states
37-41 (two command specials, the whip hold, the Magnes swing) and 10 left native; the per-seat patches for seats 12-15
(his private id function li r3,<seat> at rva 0x116D8 behind entries 143/144/287, the 34-character body sprite
chost<seat>/p_ch<seat>.opd in its 48-byte room, the banks, the 67 VX_JUL_ cue prefixes) and no package_files patch (his
entry 147 already answers 1: a DLC character); the free motion ids; his whip art with three pages (f_wpa9_00-02.csr,
the art schema's paged form); a julius host entry with every native_off group. With the development checkout's game
(skipped cleanly without it): dllJulius.dll and player_julius.def against the template, the seat clones 12-15 (the id
answers the seat through all three entries, entry 147 li r3,1, the names in place), find_id_vtable on the plain clone,
the def-clone at seats 13 and 14 (168 bytes: six collection ids), and the built test character charhost-julius13
assembled at seat 13 and re-seated to 14 (body, its 34 pages and palette at the seat's folder, the five whip art
files, the weapon row's mask, sprite slot and whip class 17, the record's weapon).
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
VT = 0x2E40
ID = 0x116D8          # (li r3,4; blr: private, entries 143/144/287 only)
LI1 = 0x1AB38         # (the module's shared li r3,1; blr: entry 147 and the states' accept word)
BODY = 0x2100
PAGES = ["c_juli.col"] + ["f_juli%02x.csr" % k for k in range(0x23) if k != 0x1E]
ART = ["c_wpa9.col", "f_wpa9_00.csr", "f_wpa9_01.csr", "f_wpa9_02.csr", "p_wpa9.opd"]
JULIUS_FREE = [197, 198, 205, 206, 207, 208, 209, 210, 211, 212, 213, 216, 217, 218, 219, 221, 223, 224, 225, 226, 227,
               228, 229, 230, 231, 234, 235, 241, 242, 243, 245, 246, 247, 248, 250, 253, 254, 257, 261, 262, 263, 264,
               265, 266, 267]
GROUPS = ["subweapon", "weapon_y", "whip", "whip_alt", "action_53"]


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
    check("julius" in T.names() and T.validate(t) == [], "julius is a shipped template and passes the schema")
    check(t["module"]["path"] == "dlc:11/data/player/dllJulius.dll" and t["base"] == "host:julius" and
          t["module"]["character_id"] == 4, "its module is DLC 11's dllJulius.dll, character id 4")
    check(T.slot_ids(t) == list(range(42, 53)), "11 script-state slots: 42-52 (null in his module)")
    st = t["states"]
    check(st["slot_object"]["states"] == list(range(42, 53)) and st["hurt"] == [26, 27, 28, 30] and
          st["slot_object"]["vtable_rva"] == "0x331C",
          "engine-made objects for 42-52 on state 10's vtable; hurt states 26-28 and 30 (no state 29, as Soma)")
    ss = next(h for h in t["hooks"] if h["name"] == "script_states")
    check(ss["state"] == 10 and ss["serves"] == list(range(42, 53)) and
          all(str(s) in st["native"] for s in (10, 37, 38, 39, 40, 41)) and
          not any(s in T.slot_ids(t) for s in (10, 37, 38, 39, 40, 41)),
          "the slots copy state 10's vtable; his 10 and 37-41 stay native (commands, whip hold, Magnes swing)")
    check(not [p for p in t["patches"] if p["kind"] in ("id_stub", "vtable_word")],
          "no id stub (his id function is private) and no entry-147 patch (it already answers 1)")
    check(patch(t, "id")["entries"] == [143, 144, 287], "the id function is behind entries 143, 144 and 287")
    check(not [g for g in t["native_off"] if g.get("required")] and [g["group"] for g in t["native_off"]] == GROUPS,
          "native_off groups %s, none required" % ", ".join(GROUPS))
    w = t["equipment"]["weapon"]
    check(w["index"] == 123 and w["item"] == "0xAE" and w["sprites"] == "0xFFFFFFA9" and
          sorted(w["art"]["files"]) == ART, "his whip: base weapon 123 (item 0xAE), sprite 0xA9, five art files")
    refused(t, lambda c: patch(c, "body_sprite").update(
        value="data/opd/player/characterhostseat{seat}/p_characterseat{seat}.opd"), "don't fit 48",
        "a body name past his 47 characters")
    refused(t, lambda c: patch(c, "voice_cues").update(value="VX_CH{seat}_"), "not as long", "a cue prefix of another length")
    refused(t, lambda c: c["equipment"]["weapon"]["art"]["files"].pop("f_wpa9_01.csr") and
            [c["equipment"]["weapon"]["art"]["files"].pop(n) for n in ("f_wpa9_00.csr", "f_wpa9_02.csr")],
            "f_wpa9.csr", "the whip art without any of its pages")
    refused(t, lambda c: c["equipment"]["weapon"]["art"]["files"].update({"f_wpa9_0.csr": "0" * 64}),
            "no p_/f_/c_", "a page name with a one-digit suffix")
    check(T.ART_GAME_RE.match("f_wpa9_02.csr") and T.ART_GAME_RE.match("f_rap0b.csr") and
          not T.ART_GAME_RE.match("p_wpa9_00.opd") and not T.ART_GAME_RE.match("c_wpa9_00.col"),
          "the art names: a page may be f_<stem>_NN.csr; the body and palette stay single")


def patches(t):
    for seat in T.SEATS:
        base = 0x85000000 + 0x10000 * seat
        ps = {p["name"]: p for p in T.seat_patches(t, seat, base)}
        ok = all(len(p["stock"]) == len(p["new"]) for p in ps.values())
        ok = ok and ps["id"]["rva"] == ID and ps["id"]["stock"] == bytes.fromhex("386000044e800020") \
            and ps["id"]["new"] == struct.pack(">II", 0x38600000 | seat, 0x4E800020)
        cues = [p for n, p in ps.items() if n.startswith("voice_cues_")]
        ok = ok and len(cues) == 67 and all(p["stock"] == b"VX_JUL_" and p["new"] == b"VX_C%d_" % seat for p in cues)
        names = T.seat_names(t, seat)
        ok = ok and names == {"body_sprite": "data/opd/player/chost%d/p_ch%d.opd" % (seat, seat),
                              "voice_bank_en": "\\data\\sound\\VX_CH%d" % seat,
                              "voice_bank_ja": "\\data\\sound\\VXJ_CH%d" % seat}
        ok = ok and ps["body_sprite"]["rva"] == BODY and len(ps["body_sprite"]["new"]) == 48
        ok = ok and T.seat_prefixes(t, seat) == {"voice_cues": "VX_C%d_" % seat}
        check(ok, "seat %d: li r3,%d at rva 0x116D8, 67 cue prefixes VX_C%d_, the body chost%d/p_ch%d.opd in its "
                  "48-byte room, the banks" % (seat, seat, seat, seat, seat))
    check(T.id_address_rva(t) == ID, "the id's rva in a host clone: his own function")
    rows = {r[0]: r for r in T.def_rows(t)}
    check(rows["model_folder"][4] == "chost{seat}/p_ch{seat}" and rows["collection_count"][3] == 6 and
          rows["weapon"][3] == 0xAE and rows["collection_5"][1] == 0xA4,
          "def rows: the model folder the body's path, 6 collection ids (to +0xA4), weapon item 0xAE")


def motions(t):
    check(T.free_motions(t) == JULIUS_FREE and len(JULIUS_FREE) == 45, "host:julius's 45 free motion ids")
    used = {187, 189, 191, 193, 194, 195, 196, 202, 204, 220, 236, 237, 238, 239, 240, 244, 251, 252, 255, 256, 258,
            259}
    check(not used & set(JULIUS_FREE) and min(JULIUS_FREE) > 196,
          "no id the module writes, passes or compares; none below 197 (entry 285's reach)")


def host_entry():
    from hodlib import behaviourmod
    try:
        r = behaviourmod._host({"character": "x", "host": "julius", "scripts": ["s"], "native_off": GROUPS},
                               "ninja", ["s"], [], [])
    except Exception as e:  # noqa: BLE001
        check(False, "a julius host entry parses (%s)" % e)
        return
    check(sorted(r["native_off"]) == sorted(GROUPS), "a julius host entry takes each native_off group")
    n, size = behaviourmod.host_motions("julius")
    check(n == 45 and size == 268, "the Mod Loader reads his 45 free motion ids (%s, %s)" % (n, size))


def real(t):
    path = T.default_module(t)
    from hodlib import enemyclone, recipes, xexclone
    if not path or not os.path.isfile(enemyclone.HODXEX):
        print("skip  Julius's module file (no recomps/gamefiles DLC 11 dllJulius.dll or no hodxex.exe)")
        return
    with open(path, "rb") as f:
        src = f.read()
    errs = T.check_module(t, src)
    check(errs == [], "dllJulius.dll: sha, image sha, every vtable word, stock byte and fingerprint (%s)" % (
        "; ".join(errs[:3]) or "all hold"))
    with open(os.path.join(os.path.dirname(path), "player_julius.def"), "rb") as f:
        ddata = f.read()
    derrs = T.check_def(t, ddata)
    check(derrs == [], "player_julius.def: sha, size and every stock field (%s)" % ("; ".join(derrs[:3]) or "all hold"))
    image = T.unpack(src)
    base0 = T.num(t["module"]["image_base"])
    check(sorted(pm.image_refs(image, base0, base0 + ID)) == [VT + 4 * 143, VT + 4 * 144, VT + 4 * 287] and
          pm.shared_id_refs(image, base0, base0 + ID, VT) == [] and
          u32(image, VT + 4 * 147) == base0 + LI1 and image[LI1:LI1 + 8].hex() == "386000014e800020" and
          image[u32(image, VT + 4 * 286) - base0:][:8].hex() == "386000004e800020",
          "the plain image: the id function referred to by entries 143/144/287 only (none outside the vtable); entry "
          "147 -> li r3,1; entry 286 -> li r3,0 (so the exe never asks 287)")
    for seat in T.SEATS:
        base = pm.seat_constants(seat)["image_base"]
        try:
            out, rep = B.clone(t, src, seat)
        except B.HostBuildError as e:
            check(False, "seat %d's clone (%s)" % (seat, e))
            continue
        im = out[u32(out, 8):]
        ok = pm.id_function(out, base, VT) == (base + ID, seat) and u32(im, VT + 4 * 287) == base + ID
        ok = ok and u32(im, VT + 4 * 147) == base + LI1 and im[LI1:LI1 + 8].hex() == "386000014e800020"
        ok = ok and all(im[T.num(r):T.num(r) + 7] == b"VX_C%d_" % seat for r in patch(t, "voice_cues")["rvas"])
        ok = ok and im[BODY:BODY + 48].rstrip(b"\0") == b"data/opd/player/chost%d/p_ch%d.opd" % (seat, seat)
        ok = ok and im[0x20D0:0x20E8].rstrip(b"\0") == b"\\data\\sound\\VX_CH%d" % seat
        ok = ok and im[0x20E8:0x2100].rstrip(b"\0") == b"\\data\\sound\\VXJ_CH%d" % seat
        ok = ok and im[0x20B0:0x20CD] == b"data/opd/weapon/wp/p_wpa9.opd"
        ok = ok and rep["prefixes"] == {"voice_cues": "VX_C%d_" % seat}
        ok = ok and im[DRIVE:DRIVE + 4].hex() == "39600000"
        check(ok, "seat %d's clone (0x%08X): the id answers %d (entries 143/144/287), entry 147 still li r3,1, body, "
                  "bank and cue names in place, the whip art path and its drive word untouched" % (seat, base, seat))
    try:
        vals = {T.WEAPON_ART_VALUE: 0xE0}
        out, rep = B.clone(t, src, 13, values=vals)
        im = out[u32(out, 8):]
        check(im[WHIP:WHIP + 30] == b"data/opd/weapon/wp/p_wpe0.opd\0" and im[DRIVE:DRIVE + 4].hex() == "39600001" and
              rep["values"] == vals and B.host_key(t, 13, vals) != B.host_key(t, 13) and
              im[0x20D0:0x20E8].rstrip(b"\0") == b"\\data\\sound\\VX_CH13",
              "seat 13's clone with the package's art 0xE0: p_wpe0.opd at rva 0x20B0, li r11,1 at rva 0x112D4, the "
              "bank after it intact, the value in the report and the cache key")
    except B.HostBuildError as e:
        check(False, "seat 13's clone with the package's art (%s)" % e)
    sc = pm.seat_constants(13)
    plain, _ = xexclone.official_clone(src, sc["image_base"], sc["pe_name"], name="dllJulius.dll")
    check(pm.find_id_vtable(plain, sc["image_base"]) == VT, "find_id_vtable finds 0x2E40 in Julius's plain clone")
    rd = lambda p: ddata if p == "dlc:11/data/player/player_julius.def" else None  # noqa: E731
    try:
        d14 = recipes.run("def-clone", recipes._parse_def_clone({"from": {"host": "julius"}, "seat": 14, "fields": {}}),
                          rd)
        d13 = recipes.run("def-clone", recipes._parse_def_clone({"from": {"host": "julius"}, "seat": 13,
                                                                 "fields": {"hp": 400}}), rd)
    except recipes.RecipeError as e:
        check(False, "the def-clone from host julius (%s)" % e)
        return
    body14 = T.seat_names(t, 14)["body_sprite"]
    check("data/opd/player/%s.opd" % d14[0x7C:0x8C].rstrip(b"\0").decode() == body14 and u32(d14, 4) == 14,
          "the def-clone at seat 14: id 14, +0x7C plus .opd is the body sprite %s" % body14)
    check(len(d13) == 168 and u32(d13, 4) == 13 and d13[0x6C:0x72] == b"Test13" and
          d13[0x7C:0x8C] == b"chost13/p_ch13".ljust(16, b"\0") and d13[0x20:0x22] == struct.pack(">H", 400) and
          d13[0x8C:] == ddata[0x8C:] and d13[0x50:0x64] == ddata[0x50:0x64],
          "the def-clone at seat 13: 168 bytes, id, module and model names, the mod's HP, his start items and the six "
          "collection ids")


WHIP = 0x20B0         # (entry 152 with r5 != 0: the whip art path, 29 characters + NUL)
DRIVE = 0x112D4       # (entry 152's li r11,0 before stb r11,0(r31) on that branch: *r4 = 0, the base data)
ART_DIR = os.path.join(gamefiles.DATA, "opd", "weapon", "wp")


def weapon_art(t):
    """The whip_art patch (kind weapon_art): stock without a value; with the package's sprite id, its p_wpXX.opd path
    and li r11,1 (the package's device); the schema's refusals; playerhost.package_weapon_art on a package folder."""
    p = patch(t, "whip_art")
    check(p["kind"] == "weapon_art" and T.weapon_art_patch(t) is p and T.host_values(t) == [T.WEAPON_ART_VALUE],
          "whip_art is the template's one weapon_art patch; host_values names package_weapon_art")
    for seat in T.SEATS:
        base = 0x85000000 + 0x10000 * seat
        plain = {q["name"] for q in T.seat_patches(t, seat, base)} | \
            {q["name"] for q in T.seat_patches(t, seat, base, {"package_weapon_index": 3})}
        ps = {q["name"]: q for q in T.seat_patches(t, seat, base, {T.WEAPON_ART_VALUE: 0xE0})}
        w, d = ps.get("whip_art"), ps.get("whip_art_drive")
        check("whip_art" not in plain and "whip_art_drive" not in plain and w and d and
              w["rva"] == WHIP and w["stock"] == b"data/opd/weapon/wp/p_wpa9.opd\0" and
              w["new"] == b"data/opd/weapon/wp/p_wpe0.opd\0" and
              d["rva"] == DRIVE and d["stock"].hex() == "39600000" and d["new"].hex() == "39600001",
              "seat %d: no value keeps the whip path and drive stock; sprite 0xE0 -> p_wpe0.opd in the 30-byte room "
              "and li r11,1 at rva 0x112D4" % seat)
    for bad in (0xFF, -1, True, "e0"):
        try:
            T.seat_patches(t, 13, None, {T.WEAPON_ART_VALUE: bad})
            check(False, "a bad sprite id %r refused" % (bad,))
        except T.TemplateError:
            check(True, "a bad sprite id %r refused" % (bad,))
    refused(t, lambda c: patch(c, "whip_art").update(value="data/opd/weapon/wp/p_wpa9.opd"), "{sprite}",
            "a whip path without {sprite}")
    refused(t, lambda c: patch(c, "whip_art").update(value="data/opd/weapon/wp/p_wp{sprite}{seat}.opd"), "{sprite}",
            "a whip path with {seat}")
    refused(t, lambda c: patch(c, "whip_art").update(room=20), "room", "a room the stock path doesn't fit")
    refused(t, lambda c: patch(c, "whip_art")["drive"].update(new="39600000"), "the same as stock",
            "a drive word that changes nothing")
    refused(t, lambda c: patch(c, "whip_art")["drive"].update(new="48000010"), "branch", "a branch as the drive word")
    refused(t, lambda c: patch(c, "whip_art").pop("needs"), "missing needs", "no needs")
    refused(t, lambda c: patch(c, "whip_art").update(needs={"anims": 0, "frames": 2}), "needs anims",
            "needs 0 animations")
    refused(t, lambda c: c["patches"].append(dict(copy.deepcopy(patch(c, "whip_art")), name="whip_art2")),
            "at most one weapon_art", "two weapon_art patches")
    refused(t, lambda c: patch(c, "whip_art").update(rva="0x20C0"), "overlaps", "a whip path over the voice bank")
    refused(t, lambda c: patch(c, "whip_art")["drive"].update(rva="0x2104"), "lies in the code",
            "a drive word outside the code")
    package_art(t)


def package_art(t):
    import shutil
    import tempfile
    from hodlib import playerhost
    src = os.path.join(ART_DIR, "p_wpa9.opd")
    one = os.path.join(ART_DIR, "p_wp74.opd")
    if not (os.path.isfile(src) and os.path.isfile(one)):
        print("skip  playerhost.package_weapon_art (no game p_wpa9.opd / p_wp74.opd)")
        return
    d = tempfile.mkdtemp(prefix="whipart")
    try:
        os.makedirs(os.path.join(d, "data", "item"))
        wp = os.path.join(d, "data", "opd", "weapon", "wp")
        os.makedirs(wp)

        def table(word, seat=13, rows=1):
            data = bytearray(b"WEPN" + struct.pack(">III", 3, rows, 151)) + bytearray(150 * rows)
            for s in range(1, 17):
                struct.pack_into(">I", data, 16 + 0x54 + 4 * (s - 1), 0xFFFFFFFF)
            struct.pack_into(">I", data, 16 + 0x54 + 4 * (seat - 1), word)
            with open(os.path.join(d, "data", "item", "weaponset_dlc23.dat"), "wb") as f:
                f.write(data)

        table(0xFFFFFFE0)
        check(playerhost.package_weapon_art(t, d, 13) is None and playerhost.host_values(t, d, 13) == {},
              "package art: the row names 0xE0 but the package has no p_wpe0.opd -> None (stock path)")
        shutil.copyfile(src, os.path.join(wp, "p_wpe0.opd"))
        check(playerhost.package_weapon_art(t, d, 13) == 0xE0 and
              playerhost.host_values(t, d, 13) == {T.WEAPON_ART_VALUE: 0xE0},
              "package art: seat 13's word 0xFFFFFFE0 and a p_wpe0.opd with 9 clips -> 0xE0")
        check(playerhost.package_weapon_art(t, d, 14) is None and playerhost.package_weapon_art(t, d, None) is None
              and playerhost.package_weapon_art(t, None, 13) is None and
              playerhost.package_weapon_art(T.load("simon"), d, 13) is None,
              "package art: another seat's slot (0xFFFFFFFF), no seat, no folder, a template without the patch -> None")
        table(0xFFF2F1E0)
        check(playerhost.package_weapon_art(t, d, 13) == 0xE0, "package art: several ids -> the lowest byte's (0xE0)")
        table(0xFFFFFFE1)
        shutil.copyfile(one, os.path.join(wp, "p_wpe1.opd"))
        check(playerhost.package_weapon_art(t, d, 13) is None,
              "package art: a p_wpe1.opd with 1 clip (fewer than p_wpa9's 9) -> None")
        with open(os.path.join(wp, "p_wpe1.opd"), "wb") as f:
            f.write(b"not a sprite")
        check(playerhost.package_weapon_art(t, d, 13) is None, "package art: an unreadable .opd -> None")
        table(0xFFFFFFE0)
        with open(os.path.join(d, "data", "item", "weaponset_dlc24.dat"), "wb") as f:
            f.write(b"WEPN")
        check(playerhost.package_weapon_art(t, d, 13) is None, "package art: two weapon tables -> None")
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_character():
    import make_test_character as MTC
    from hodlib import charseats, hodmod, modpackage, recipes
    m, _files = MTC.manifest(True, "julius")
    check(m["id"] == "charhost-julius13" and m["behaviour"]["characters"]["test13"]["host"] == "julius" and
          m["characters"][0]["seat"] == 13, "the test character's manifest: charhost-julius13 on the julius host, seat 13")
    check(len({MTC.MODS[k]["weapon"] for k in MTC.MODS}) == len(MTC.MODS) and
          len({MTC.MODS[k]["uuids"][i] for k in MTC.MODS for i in range(3)}) == 3 * len(MTC.MODS),
          "the test characters' weapon indexes and UUIDs all differ (they can be on together)")
    if not os.path.exists(EXE):
        print("skip  the built test character (no development game at %s)" % EXE)
        return
    import make_hodmods
    read = make_hodmods.glyph_reader(EXE)[0]
    if read("dlc:11/data/player/dllJulius.dll") is None:
        print("skip  the built test character (no DLC 11 in the development game)")
        return
    patch_ = hodmod.Patch(MTC.build(EXE, True, "julius"))
    pmf = patch_.m
    kinds = sorted(o["target"].rsplit("/", 1)[1].split("_dlc")[0].split(".")[0] for o in pmf["overlays"])
    check(len(pmf["overlays"]) == 8 and set(kinds) == {"guardset", "subweaponset"},
          "the built mod reads back with 8 overlays (armour base + DLC 2/3/4/7, sub-weapons base + DLC 2/4)")
    cu = MTC.MODS["julius"]["uuids"][1]
    seats = charseats.assign([(patch_.uuid, pmf["id"], [dict(c, seat=14) for c in pmf["characters"]])])
    sub = next(o for o in pmf["overlays"] if o["target"].endswith("data/player/subweaponset.dat"))
    res = seats.resolve(sub["raw_params"], patch_.uuid, pmf["characters"], "test")
    data = read("data/player/subweaponset.dat")
    made = recipes.run("table-bits", recipes.parse("table-bits", dict(res)), read, data)
    check(seats.at.get(cu) == 14 and res["set"] == 0x2000 and
          all(u32(made, 16 + 70 * k + 0x22) & 0x2008 == 0x2008 for k in range(6)),
          "seated at 14: the sub-weapon overlay gives his six base sub-weapons seat 14's bit 0x2000 beside his 0x8")
    sp13 = pmf["packages"][0]
    for seat, sp in ((13, sp13), (14, modpackage.reseat(sp13, 14))):
        out = modpackage.assemble(sp, patch_.files, None, 40, read)
        body = sorted(k for k in out if k.startswith("data/opd/player/"))
        want = sorted(["data/opd/player/chost%d/p_ch%d.opd" % (seat, seat)] +
                      ["data/opd/player/chost%d/%s" % (seat, n) for n in PAGES])
        check(body == want, "seat %d: the body and its 34 pages and palette in chost%d/, nothing in chost/ (%s)" % (
            seat, seat, body[:3]))
        check(out["data/opd/player/chost%d/p_ch%d.opd" % (seat, seat)] == read("dlc:11/data/opd/player/julius/p_juli.opd")
              and out["data/opd/player/chost%d/f_juli1f.csr" % seat] == read("dlc:11/data/opd/player/julius/f_juli1f.csr"),
              "seat %d: the stand-ins are byte for byte Julius's own files" % seat)
        art = sorted(k for k in out if k.startswith("data/opd/weapon/wp/"))
        check(art == ["data/opd/weapon/wp/" + n for n in ART] and
              all(out["data/opd/weapon/wp/" + n] == read("data/opd/weapon/wp/" + n) for n in ART),
              "seat %d: his whip's art (sprite id 0xA9), the base game's five files (three pages)" % seat)
        table = out["data/item/weaponset_dlc40.dat"]
        row = table[16:16 + 150]
        check(u32(row, 0x38) == T.seat_bit(seat) and u32(row, T.sprite_offset(seat)) == 0xFFFFFFA9 and
              u32(row, T.sprite_offset(4)) == 0xFFFFFFA9 and u32(table, 12) == 0x99 and u32(row, 8) == 17,
              "seat %d: the weapon row at 0x99, mask 0x%X, Julius's sprite ids in slot %d, whip class 17 kept" % (
                  seat, T.seat_bit(seat), seat))
        d = out["data/player/player_test%d.def" % seat]
        check(len(d) == 168 and u32(d, 4) == seat and u32(d, 0x30) == 0x33 + 0x99 and
              d[0x6C:0x6C + 6] == b"Test%d" % seat and d[0x7C:0x8C].rstrip(b"\0") == b"chost%d/p_ch%d" % (seat, seat),
              "seat %d: the record (id %d) names the package's weapon 0x%X and the seat's module and body" % (
                  seat, seat, 0x33 + 0x99))
        for lang in ("en", "ja"):
            if "data/sound/VX%s_CH%d.xsb" % ("J" if lang == "ja" else "", seat) not in out:
                check(False, "seat %d: the %s voice bank at the seat's name" % (seat, lang))


if __name__ == "__main__":
    tt = T.load("julius")
    schema(tt)
    motions(tt)
    patches(tt)
    weapon_art(tt)
    host_entry()
    real(tt)
    test_character()
    print("\n%s" % ("all passed" if not FAILS else "%d FAILED" % len(FAILS)))
    sys.exit(1 if FAILS else 0)
