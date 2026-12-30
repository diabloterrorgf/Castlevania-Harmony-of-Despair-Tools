"""Axe Armor's character host template and build (tools/charhost/templates/axearmor.json, from
docs/research/charhost/AXEARMOR_TEMPLATE_RE.md), and the Axe Armor test character (make_test_character.py --template
axearmor).

  .venv/Scripts/python.exe -I tools/charhost/test_axearmor.py
Always: axearmor.json passes the schema; 16 script-state slots (37-52), every one holding the init's stock filler
object (vtable rva 0x2B88), which the engine points at the seat's vtable copy (none made by the engine); hurt states
26-30 (his 29 has an object); the per-seat patches for seats 12-15 (his private id function li r3,<seat> at rva 0x11180
behind entries 143/144, the 34-character body sprite chost<seat>/p_ch<seat>.opd in its 40-byte room) and the
package_files patch (entry 147 from the shared li r3,0 to the shared li r3,1: a base-game character); no voice
patches (his module names no bank and no cue); no equipment (his def starts him with nothing and no table row has his
bit 0x8000); the free motion ids; an axearmor host entry with every native_off group. With the development checkout's
game (skipped cleanly without it): dllAxeArmor.dll and player_default.def against the template, the seat clones 12-15
(the id answers the seat, entry 147 li r3,1, the body name in place), find_id_vtable on the plain clone, the
def-clone at seats 13 and 14 (his last record of player_default.def: 0x90 bytes), and the built test character
charhost-axearmor13 assembled at seat 13 and re-seated to 14 (body, its page and palette at the seat's folder; no
weapon table, text banks, voice banks or overlays).
"""
import copy
import glob
import os
import re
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
VT = 0x26C0
ID = 0x11180          # (li r3,16; blr: private, entries 143/144 only)
LI0 = 0x19BF0         # (the module's shared li r3,0; blr: entry 147's stock answer, the filler's accept word)
LI1 = 0x18DD0         # (the module's shared li r3,1; blr: entry 283's and the accept word of most states)
FILLER = 0x2B88       # (the vtable of the init's objects in 37-52)
BODY = 0x1C68
PAGES = ["F_AXE_PL.CSR", "c_axe_pl.col"]
AXE_FREE = [197, 198, 199, 200, 201, 203, 205, 206, 207, 208, 209, 210, 211, 212, 213, 214, 215, 216, 217, 218, 219,
            221, 222, 223, 224, 225, 226, 227, 228, 229, 230, 231, 232, 233, 234, 235, 241, 242, 243, 245, 246, 247,
            248, 249, 250, 254, 257, 258, 260, 261, 262, 263, 264, 265, 266, 267]
GROUPS = ["subweapon", "weapon_y", "weapon_x", "action_53"]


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
    check("axearmor" in T.names() and T.validate(t) == [], "axearmor is a shipped template and passes the schema")
    check(t["module"]["path"] == "data/player_dll/dllAxeArmor.dll" and t["base"] == "host:axearmor" and
          t["module"]["character_id"] == 16 and t["module"]["package"] == 0,
          "its module is the base game's data/player_dll/dllAxeArmor.dll, character id 16")
    check(T.slot_ids(t) == list(range(37, 53)), "16 script-state slots: 37-52 (the init's filler objects)")
    st = t["states"]
    check(st["slot_object"]["states"] == list(range(38, 53)) and st["slot_object"]["vtable_rva"] == "0x2B88" and
          "37" in st["native"] and st["hurt"] == [26, 27, 28, 29, 30],
          "slot 37 named native (the filler) and 38-52 as slot objects, all on the filler vtable 0x2B88; hurt 26-30")
    ss = next(h for h in t["hooks"] if h["name"] == "script_states")
    check(ss["state"] == 37 and ss["serves"] == list(range(37, 53)) and ss["vtable_rva"] == "0x2B88",
          "the script states copy the filler vtable (no live native state is a donor)")
    check(T.equipment(t) is None and T.weapon_art(t) == [], "no equipment block: no weapon row, no art, no bits")
    check([p["name"] for p in t["patches"]] == ["id", "package_files", "body_sprite"],
          "patches: the id, entry 147 and the body sprite (no voice bank or cue patches: his module names none)")
    pf = patch(t, "package_files")
    check(pf["entry"] == 147 and T.num(pf["stock_rva"]) == LI0 and T.num(pf["new_rva"]) == LI1,
          "entry 147 from the shared li r3,0 (0x19BF0) to the shared li r3,1 (0x18DD0)")
    vc = next(h for h in t["hooks"] if h["name"] == "voice_cue")
    check(T.num(vc["stock_rva"]) == LI0 and T.num(vc["answers"]["silent"]["rva"]) == LI0,
          "the voice cue entry's stock answer already is the silent one (li r3,0)")
    check(not [g for g in t["native_off"] if g.get("required")] and [g["group"] for g in t["native_off"]] == GROUPS,
          "native_off groups %s, none required" % ", ".join(GROUPS))
    refused(t, lambda c: patch(c, "body_sprite").update(
        value="data/opd/player/characterhost{seat}/p_ch{seat}.opd"), "don't fit 40",
        "a body name past his 39 characters")
    refused(t, lambda c: c["states"]["slot_object"]["states"].append(53), "not a slot", "a slot object outside the slots")


SITES = {0x8244A8B4: 0x8244A450, 0x8244A024: 0x82449F80, 0x8246295C: 0x824626F0, 0x82462F98: 0x824626F0,
         0x82463748: 0x824626F0, 0x8246FBB0: 0x8246FB18}   # (base_id_sites: return address -> exe function)
GEN = os.path.join(gamefiles.RECOMPILED, "default")


def id_sites(t):
    got = {T.num(s["lr"]): T.num(s["function"]) for s in t["base_id_sites"]}
    check(got == SITES, "base_id_sites: the six exe sites that branch on id 16 (body-frame attack 8244A450, the motion "
                        "flag 82449F80, 824626F0's three, the shot start 8246FB18); not 8245A400 (items) or 82459E30 "
                        "(the save table)")
    refused(t, lambda c: c["base_id_sites"][0].update(lr="0x9244A8B4"), "not a number in", "a site outside the exe")
    refused(t, lambda c: c["base_id_sites"][0].update(lr="0x8244A8B6"), "not word-aligned", "an unaligned site")
    refused(t, lambda c: c["base_id_sites"].append(dict(c["base_id_sites"][0])), "named twice", "a site named twice")
    refused(t, lambda c: c["base_id_sites"][0].update(function="0x8244A8B8"), "after its function's start",
            "a site before its function")
    refused(t, lambda c: c["base_id_sites"].extend([dict(c["base_id_sites"][0], lr="0x%08X" % (0x82500000 + 4 * i))
                                                     for i in range(11)]), "a list of 1-16", "17 sites")
    if not os.path.isdir(GEN):
        print("skip  the sites against the generated exe code (no %s)" % GEN)
        return
    found = {}
    for f in glob.glob(os.path.join(GEN, "*.cpp")):
        txt = open(f, encoding="utf-8", errors="replace").read()
        for m in re.finditer(r"// lwz r\d+,576\(r\d+\)\s*\n(?:.*\n){0,6}?\s*ctx\.lr = 0x([0-9A-F]+);\s*\n.*\n"
                             r"\s*// (cmpwi cr6,r3,16)?", txt):
            lr = int(m.group(1), 16)
            if lr in SITES:
                k = txt.rfind("DEFINE_REX_FUNC(sub_", 0, m.start())
                found[lr] = (int(txt[k + 20:k + 28], 16), bool(m.group(2)))
    check(found == {lr: (fn, True) for lr, fn in SITES.items()},
          "each site returns from the ctrl's vt+576 call in its function and compares the id with 16 (%s)" % (
              {"%X" % k: ("%X" % v[0], v[1]) for k, v in found.items()}))


def patches(t):
    for seat in T.SEATS:
        base = 0x85000000 + 0x10000 * seat
        ps = {p["name"]: p for p in T.seat_patches(t, seat, base)}
        ok = all(len(p["stock"]) == len(p["new"]) for p in ps.values())
        ok = ok and ps["id"]["rva"] == ID and ps["id"]["stock"] == bytes.fromhex("386000104e800020") \
            and ps["id"]["new"] == struct.pack(">II", 0x38600000 | seat, 0x4E800020)
        ok = ok and T.seat_names(t, seat) == {"body_sprite": "data/opd/player/chost%d/p_ch%d.opd" % (seat, seat)}
        ok = ok and ps["body_sprite"]["rva"] == BODY and len(ps["body_sprite"]["new"]) == 40
        ok = ok and T.seat_prefixes(t, seat) == {}
        ok = ok and not [n for n in ps if n.startswith("voice")]
        check(ok, "seat %d: li r3,%d at rva 0x11180, the body chost%d/p_ch%d.opd in its 40-byte room, no voice names"
              % (seat, seat, seat, seat))
    check(T.id_address_rva(t) == ID, "the id's rva in a host clone: his own function")
    rows = {r[0]: r for r in T.def_rows(t)}
    check(rows["model_folder"][4] == "chost{seat}/p_ch{seat}" and rows["collection_count"][3] == 0 and
          rows["weapon"][3] == 0 and rows["name_text"][3] == 0xFFFFFFFF and rows["module_name"][3] == "AxeArmor",
          "def rows: the model folder the body's path, no collection ids, no weapon, no text ids, module AxeArmor")


def motions(t):
    check(T.free_motions(t) == AXE_FREE and len(AXE_FREE) == 56, "host:axearmor's 56 free motion ids")
    used = {202, 204, 220, 236, 237, 238, 239, 240, 244, 251, 252, 253, 255, 256, 259}
    check(not used & set(AXE_FREE) and min(AXE_FREE) > 196,
          "no id the module animates, writes, passes or compares; none below 197 (entry 285's reach)")


def host_entry():
    from hodlib import behaviourmod
    try:
        r = behaviourmod._host({"character": "x", "host": "axearmor", "scripts": ["s"], "native_off": GROUPS},
                               "ninja", ["s"], [], [])
    except Exception as e:  # noqa: BLE001
        check(False, "an axearmor host entry parses (%s)" % e)
        return
    check(sorted(r["native_off"]) == sorted(GROUPS), "an axearmor host entry takes each native_off group")
    n, size = behaviourmod.host_motions("axearmor")
    check(n == 56 and size == 268, "the Mod Loader reads his 56 free motion ids (%s, %s)" % (n, size))


def real(t):
    path = T.default_module(t)
    from hodlib import enemyclone, recipes, xexclone
    if not path or not os.path.isfile(enemyclone.HODXEX):
        print("skip  Axe Armor's module file (no recomps/gamefiles data/player_dll/dllAxeArmor.dll or no hodxex.exe)")
        return
    with open(path, "rb") as f:
        src = f.read()
    errs = T.check_module(t, src)
    check(errs == [], "dllAxeArmor.dll: sha, image sha, every vtable word, stock byte and fingerprint (%s)" % (
        "; ".join(errs[:3]) or "all hold"))
    dpath = os.path.join(gamefiles.DATA, "player", "player_default.def")
    with open(dpath, "rb") as f:
        ddata = f.read()
    derrs = T.check_def(t, ddata)
    check(derrs == [], "player_default.def: sha, size and every stock field of his record (%s)" % (
        "; ".join(derrs[:3]) or "all hold"))
    image = T.unpack(src)
    base0 = T.num(t["module"]["image_base"])
    fill = [u32(image, FILLER + 4 * k) - base0 for k in range(5)]
    check(sorted(pm.image_refs(image, base0, base0 + ID)) == [VT + 4 * 143, VT + 4 * 144] and
          pm.shared_id_refs(image, base0, base0 + ID, VT) == [] and
          u32(image, VT + 4 * 147) == base0 + LI0 and image[LI0:LI0 + 8].hex() == "386000004e800020" and
          image[LI1:LI1 + 8].hex() == "386000014e800020" and fill[3] == LI0,
          "the plain image: the id function referred to by entries 143/144 only; entry 147 -> li r3,0; the filler "
          "vtable's accept word li r3,0")
    # (the init's sixteen calls of rva 0x11330 for 37-52, each storing an object with the filler vtable)
    calls = [0x11030 + 12 * k for k in range(16)]
    check(all(u32(image, a) >> 26 == 18 and (a + ((u32(image, a) & 0x03FFFFFC) ^ 0x02000000) - 0x02000000) == 0x11330
              and u32(image, a - 8) == 0x38800025 + k for k, a in enumerate(calls)) and
          u32(image, 0x11398) == 0x394A0000 | FILLER,
          "the init fills 37-52 (li r4,37..52; bl 0x11330) with filler objects (vtable 0x2B88)")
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
        ok = ok and im[BODY:BODY + 40].rstrip(b"\0") == b"data/opd/player/chost%d/p_ch%d.opd" % (seat, seat)
        ok = ok and u32(im, 0x1D60) == base + BODY and rep["prefixes"] == {}
        check(ok, "seat %d's clone (0x%08X): the id answers %d, entry 147 -> li r3,1, the body name in place" % (
            seat, base, seat))
    sc = pm.seat_constants(13)
    plain, _ = xexclone.official_clone(src, sc["image_base"], sc["pe_name"], name="dllAxeArmor.dll")
    check(pm.find_id_vtable(plain, sc["image_base"]) == VT, "find_id_vtable finds 0x26C0 in Axe Armor's plain clone")
    rd = lambda p: ddata if p == "data/player/player_default.def" else None  # noqa: E731
    try:
        d14 = recipes.run("def-clone", recipes._parse_def_clone({"from": {"host": "axearmor"}, "seat": 14,
                                                                 "fields": {}}), rd)
        d13 = recipes.run("def-clone", recipes._parse_def_clone({"from": {"host": "axearmor"}, "seat": 13,
                                                                 "fields": {"hp": 400}}), rd)
    except recipes.RecipeError as e:
        check(False, "the def-clone from host axearmor (%s)" % e)
        return
    body14 = T.seat_names(t, 14)["body_sprite"]
    check("data/opd/player/%s.opd" % d14[0x7C:0x8C].rstrip(b"\0").decode() == body14 and u32(d14, 4) == 14,
          "the def-clone at seat 14: id 14, +0x7C plus .opd is the body sprite %s" % body14)
    rec = ddata[0x434:]
    check(len(d13) == 0x90 and u32(d13, 0) == 1 and u32(d13, 4) == 13 and d13[0x6C:0x72] == b"Test13" and
          d13[0x7C:0x8C] == b"chost13/p_ch13".ljust(16, b"\0") and d13[0x20:0x22] == struct.pack(">H", 400) and
          d13[0x08:0x20] == rec[0x04:0x1C] and d13[0x8C:] == rec[0x88:],
          "the def-clone at seat 13: his record (0x90 bytes, count 1), id, module and model names, the mod's HP, "
          "his text ids and the empty collection")


def test_character():
    import make_test_character as MTC
    from hodlib import hodmod, modpackage
    m, _files = MTC.manifest(True, "axearmor")
    check(m["id"] == "charhost-axearmor13" and m["behaviour"]["characters"]["test13"]["host"] == "axearmor" and
          m["characters"][0]["seat"] == 13, "the test character's manifest: charhost-axearmor13 on the axearmor host, "
                                            "seat 13")
    mk = m["packages"][0]["make"]
    check(sorted(mk) == sorted([MTC.DEF, "data/menu/"]) and mk[MTC.DEF]["params"]["fields"] == {},
          "no equipment: only the def-clone (no weapon fields) and the menu art, no weapon table or text banks")
    check(len({MTC.MODS[k]["uuids"][i] for k in MTC.MODS for i in range(3)}) == 3 * len(MTC.MODS),
          "the test characters' UUIDs all differ (they can be on together)")
    if not os.path.exists(EXE):
        print("skip  the built test character (no development game at %s)" % EXE)
        return
    import make_hodmods
    read = make_hodmods.glyph_reader(EXE)[0]
    if read("data/player_dll/dllAxeArmor.dll") is None:
        print("skip  the built test character (no dllAxeArmor.dll in the development game)")
        return
    patch_ = hodmod.Patch(MTC.build(EXE, True, "axearmor"))
    pmf = patch_.m
    check(not pmf.get("overlays"), "the built mod reads back with no overlays (no table row has his bit)")
    sp13 = pmf["packages"][0]
    for seat, sp in ((13, sp13), (14, modpackage.reseat(sp13, 14))):
        out = modpackage.assemble(sp, patch_.files, None, 40, read)
        body = sorted(k for k in out if k.startswith("data/opd/player/"))
        want = sorted(["data/opd/player/chost%d/p_ch%d.opd" % (seat, seat)] +
                      ["data/opd/player/chost%d/%s" % (seat, n) for n in PAGES])
        check(body == want, "seat %d: the body, its page and palette in chost%d/, nothing in chost/ (%s)" % (
            seat, seat, body))
        check(out["data/opd/player/chost%d/p_ch%d.opd" % (seat, seat)] == read("data/opd/player/axe_pl/P_AXE_PL.OPD")
              and out["data/opd/player/chost%d/F_AXE_PL.CSR" % seat] == read("data/opd/player/axe_pl/F_AXE_PL.CSR"),
              "seat %d: the stand-ins are byte for byte Axe Armor's own files" % seat)
        check(not [k for k in out if k.startswith(("data/item/", "data/text/", "data/sound/", "data/opd/weapon/"))],
              "seat %d: no weapon table, text bank, voice bank or weapon art" % seat)
        d = out["data/player/player_test%d.def" % seat]
        check(len(d) == 0x90 and u32(d, 4) == seat and u32(d, 0x30) == 0 and
              d[0x6C:0x6C + 6] == b"Test%d" % seat and d[0x7C:0x8C].rstrip(b"\0") == b"chost%d/p_ch%d" % (seat, seat),
              "seat %d: the record (id %d, no weapon) names the seat's module and body" % (seat, seat))


if __name__ == "__main__":
    tt = T.load("axearmor")
    schema(tt)
    motions(tt)
    patches(tt)
    id_sites(tt)
    host_entry()
    real(tt)
    test_character()
    print("\n%s" % ("all passed" if not FAILS else "%d FAILED" % len(FAILS)))
    sys.exit(1 if FAILS else 0)
