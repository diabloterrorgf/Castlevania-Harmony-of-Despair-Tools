"""Getsu Fuma's character host template and build (tools/charhost/templates/fuma.json, from
docs/research/charhost/FUMA_TEMPLATE_RE.md), and the Getsu test character (make_test_character.py --template fuma).

  .venv/Scripts/python.exe -I tools/charhost/test_fuma.py
Always: fuma.json passes the schema; 16 script-state slots (37-52, null in his module) on a copy of his state 20's
vtable; the per-seat patches for seats 12-15 (his private id function li r3,<seat> at rva 0x11068 behind entries
143/144, the 34-character body sprite chost<seat>/p_ch<seat>.opd in its 40-byte room) with no voice names (Getsu is
silent) and no package_files patch (his entry 147 already answers 1: a DLC character); the three own_weapon imm16
patches (the four cmplwi 0x90 against his sword's index 144) taking the package's weapon index; the word patch
wave_request (the three wave shot requests name 144, the wave shot's registry id) and wave_level (the init's li r5,-1
for ctrl+752 becomes li r5,0); base_id_sites at 8244D4E8's two id tests (0x8244D518, 0x8244D5E4: the host answers
11 there, so the exe sets its wave level 0/1/2 as Getsu's; checked against the generated exe code when
present); the free motion ids;
his sword art (DLC 16's p_wpad, one page); a fuma host entry with every native_off group, and commands refused (no
command table). With the development checkout's game (skipped cleanly without it): dllFuma.dll and player_fuma.def
against the template, the seat clones 12-15 (the id answers the seat, entry 147 li r3,1, the body name in place, the
four compares naming the package's weapon index), find_id_vtable on the plain clone, the def-clone at seats 13 and 14
(156 bytes: three collection ids), and the built test character charhost-fuma13 assembled at seat 13 and re-seated to
14 (body, its two pages and palette at the seat's folder, the three sword art files, the weapon row's mask, sprite
slot and class 17, the record's weapon, his three DLC 16 sub-weapons opened for the seat, no voice bank).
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

EXE = os.path.join(REPO, "recomps", "wrexxial", "game", "harmonyrecomp.exe")
FAILS = []
VT = 0x2890
ID = 0x11068          # (li r3,11; blr: private, entries 143/144 only)
LI1 = 0x18FA0         # (the module's shared li r3,1; blr: entry 147 and the states' accept word)
LI0 = 0x19DA8         # (the shared li r3,0; blr: entries 145/146/274/286/287)
BODY = 0x1C68
CMP = {0x112F0: 4, 0x1149C: 10, 0x116B8: 11, 0x11860: 11}   # (cmplwi crN,rX,0x90: rva -> register)
REQ = (0x114E4, 0x11704, 0x118AC)   # (lwz r4,0x138(r11) before each wave shot request: li r4,0x90 in a host)
LWZ_R4, LI_R4_144 = 0x808B0138, 0x38800090
LEVEL, LI_R5_M1, LI_R5_0 = 0x11A50, 0x38A0FFFF, 0x38A00000   # (the init's li r5,-1 for ctrl+752, the wave's level)
PAGES = ["c_fuma.col", "f_fuma00.csr", "f_fuma01.csr"]
ART = ["c_wpad.col", "f_wpad.csr", "p_wpad.opd"]
FUMA_FREE = [197, 198, 199, 200, 201, 203, 205, 206, 207, 208, 209, 210, 211, 212, 213, 214, 215, 216, 217, 218, 219,
             221, 224, 225, 226, 227, 228, 229, 230, 231, 232, 233, 234, 235, 241, 242, 243, 245, 246, 247, 248, 249,
             250, 254, 257, 258, 260, 261, 262, 263, 264, 265, 266, 267]
GROUPS = ["subweapon", "weapon_y", "weapon_x", "action_53"]
SETTER = 0x147B8       # (ctrl vtable entry 136, vt+544: stw r4,752(r3); blr, the wave level's setter)
LEVEL_SITES = {0x8244D518: 0x8244D4E8, 0x8244D5E4: 0x8244D4E8}   # (base_id_sites: return address -> function)
GEN = os.path.join(REPO, "recomps", "wrexxial", "HarmonyRecomp", "generated", "default")
WEAPON = 0x9E         # (the test character's weapon index, make_test_character MODS["fuma"])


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


def cmp_word(reg, value):
    return 0x2B000000 | (reg << 16) | value   # (cmplwi cr6,rX,value)


def schema(t):
    check("fuma" in T.names() and T.validate(t) == [], "fuma is a shipped template and passes the schema")
    check(t["module"]["path"] == "dlc:16/data/player/dllFuma.dll" and t["base"] == "host:fuma" and
          t["module"]["character_id"] == 11, "its module is DLC 16's dllFuma.dll, character id 11")
    check(T.slot_ids(t) == list(range(37, 53)), "16 script-state slots: 37-52 (null in his module)")
    st = t["states"]
    check(st["slot_object"]["states"] == list(range(37, 53)) and st["hurt"] == [26, 27, 28, 29, 30] and
          st["slot_object"]["vtable_rva"] == "0x3378" and st["slot_object"]["size"] >= 20,
          "engine-made objects for 37-52 on state 20's vtable; hurt states 26-30 (he has 29, as Simon)")
    ss = next(h for h in t["hooks"] if h["name"] == "script_states")
    check(ss["state"] == 20 and ss["serves"] == list(range(37, 53)) and ss["direct_calls"] == 0 and
          "20" in st["native"] and not any(s in T.slot_ids(t) for s in (20, 23, 24, 25, 53)),
          "the slots copy state 20's vtable (no direct calls); 20 and the attack states stay native")
    check(not [p for p in t["patches"] if p["kind"] in ("id_stub", "vtable_word")],
          "no id stub (his id function is private) and no entry-147 patch (it already answers 1)")
    check(patch(t, "id")["entries"] == [143, 144], "the id function is behind entries 143 and 144")
    check(not [p for p in t["patches"] if p["kind"] == "string_prefix" or p["name"].startswith("voice")],
          "no voice bank or cue patches (his module names none)")
    ow = [p for p in t["patches"] if p["kind"] == "imm16"]
    check(sorted(T.num(r) for p in ow for r in p["rvas"]) == sorted(CMP) and
          all(p["value"] == "package_weapon_index" and int(p["stock"], 16) & 0xFFFF == 0x90 for p in ow) and
          T.host_values(t) == ["package_weapon_index"],
          "three own_weapon imm16 patches name the four cmplwi 0x90 and take the package's weapon index")
    check(not [g for g in t["native_off"] if g.get("required")] and [g["group"] for g in t["native_off"]] == GROUPS,
          "native_off groups %s, none required" % ", ".join(GROUPS))
    mq = next(h for h in t["hooks"] if h["name"] == "martial_query")
    check(mq["answerable"] is False, "the martial query is not answerable (no command table: the exe never asks it)")
    w = t["equipment"]["weapon"]
    check(w["index"] == 144 and w["item"] == "0xC3" and w["mask"] == "0x400" and w["text"] is None and
          w["from"] == "dlc:16/data/item/weaponset_dlc16.dat" and sorted(w["art"]["files"]) == ART and
          w["art"]["folder"] == "dlc:16/data/opd/weapon/wp/",
          "his sword: DLC 16's weapon 144 (item 0xC3, mask 0x400), three art files in DLC 16's wp/")
    check([b["test"] for b in t["equipment"]["bits"]] == ["0x400"] * 6 and
          t["equipment"]["bits"][-1]["table"] == "dlc:16/data/item/subweaponset_dlc16.dat",
          "his bit 0x400 opens armour (base, DLC 2/3/4/7) and his three DLC 16 sub-weapons")
    refused(t, lambda c: patch(c, "body_sprite").update(value="data/opd/player/chosthostseat{seat}/p_ch{seat}.opd"),
            "don't fit 40", "a body name past his 39 characters")
    refused(t, lambda c: patch(c, "own_weapon_r11").update(value="weapon"), "own_weapon_r11 value: one of",
            "an own_weapon value other than the seat or the package's weapon index")
    wr = patch(t, "wave_request")
    check(wr["kind"] == "word" and sorted(T.num(r) for r in wr["rvas"]) == sorted(REQ) and
          int(wr["stock"], 16) == LWZ_R4 and int(wr["new"], 16) == LI_R4_144,
          "wave_request: the three shot requests' lwz r4,0x138(r11) become li r4,0x90 (the wave shot's registry id)")
    wl = patch(t, "wave_level")
    check(wl["kind"] == "word" and [T.num(r) for r in wl["rvas"]] == [LEVEL] and int(wl["stock"], 16) == LI_R5_M1 and
          int(wl["new"], 16) == LI_R5_0, "wave_level: the init's li r5,-1 (ctrl+752) becomes li r5,0")
    refused(t, lambda c: patch(c, "wave_request").update(new=wr["stock"]), "wave_request new: the same as stock",
            "a word patch that changes nothing")
    refused(t, lambda c: patch(c, "wave_request").update(new="4bfffff0"), "a branch (b) is never",
            "a word patch that writes a branch")
    refused(t, lambda c: patch(c, "wave_request").update(rvas=["0x114E6"]), "is not word-aligned",
            "a word patch off a word boundary")
    refused(t, lambda c: patch(c, "wave_request").update(rvas=["0x1149C"]), "overlaps patch own_weapon_r10",
            "a word patch over an imm16 word")


def patches(t):
    for seat in T.SEATS:
        base = 0x85000000 + 0x10000 * seat
        ps = {p["name"]: p for p in T.seat_patches(t, seat, base, {"package_weapon_index": WEAPON})}
        ok = all(len(p["stock"]) == len(p["new"]) for p in ps.values())
        ok = ok and ps["id"]["rva"] == ID and ps["id"]["stock"] == bytes.fromhex("3860000b4e800020") \
            and ps["id"]["new"] == struct.pack(">II", 0x38600000 | seat, 0x4E800020)
        ok = ok and T.seat_names(t, seat) == {"body_sprite": "data/opd/player/chost%d/p_ch%d.opd" % (seat, seat)}
        ok = ok and ps["body_sprite"]["rva"] == BODY and len(ps["body_sprite"]["new"]) == 40
        ok = ok and T.seat_prefixes(t, seat) == {}
        ow = {p["rva"]: p for n, p in ps.items() if n.startswith("own_weapon")}
        ok = ok and sorted(ow) == sorted(CMP) and all(
            ow[r]["stock"] == struct.pack(">I", cmp_word(g, 0x90)) and ow[r]["new"] == struct.pack(">I", cmp_word(
                g, WEAPON)) for r, g in CMP.items())
        check(ok, "seat %d: li r3,%d at rva 0x11068, the body chost%d/p_ch%d.opd in its 40-byte room, the four "
                  "compares 0x90 -> 0x%X, no voice names" % (seat, seat, seat, seat, WEAPON))
    wr = {p["rva"]: p for p in T.seat_patches(t, 13, 0x85D00000) if p["name"].startswith("wave_request")}
    check(sorted(wr) == sorted(REQ) and all(p["stock"] == struct.pack(">I", LWZ_R4) and
                                            p["new"] == struct.pack(">I", LI_R4_144) for p in wr.values()),
          "every seat: the three wave requests lwz r4,0x138(r11) -> li r4,0x90")
    wl = [p for p in T.seat_patches(t, 13, 0x85D00000) if p["name"].startswith("wave_level")]
    check([(p["rva"], p["stock"], p["new"]) for p in wl] == [(LEVEL, struct.pack(">I", LI_R5_M1),
                                                              struct.pack(">I", LI_R5_0))],
          "every seat: the init's li r5,-1 -> li r5,0")
    stock = {p["rva"]: p for p in T.seat_patches(t, 13, 0x85D00000) if p["name"].startswith("own_weapon")}
    check(all(p["new"] == p["stock"] for p in stock.values()) and len(stock) == 4,
          "without a package weapon index the four compares keep 0x90")
    check(T.id_address_rva(t) == ID, "the id's rva in a host clone: his own function")
    rows = {r[0]: r for r in T.def_rows(t)}
    check(rows["model_folder"][4] == "chost{seat}/p_ch{seat}" and rows["collection_count"][3] == 3 and
          rows["weapon"][3] == 0xC3 and rows["collection_2"][1] == 0x98 and "collection_3" not in rows,
          "def rows: the model folder the body's path, 3 collection ids (to +0x98), weapon item 0xC3")


def id_sites(t):
    """Fix 3: the exe's 8244D4E8 sets the wave level (ctrl+752, through the module's setter vt+544) only for character
    ids 10-11; base_id_sites makes a host answer the module's id 11 at exactly its two id tests, its seat elsewhere."""
    got = {T.num(s["lr"]): T.num(s["function"]) for s in t.get("base_id_sites", [])}
    check(got == LEVEL_SITES, "base_id_sites: 8244D4E8's two id tests (0x8244D518, 0x8244D5E4), nothing else")
    check(T.validate(t) == [] and t["module"]["character_id"] == 11,
          "the sites pass the schema; the id answered there is the module's 11")
    refused(t, lambda c: c["base_id_sites"][0].update(lr="0x8244D51A"), "not word-aligned", "an unaligned site")
    refused(t, lambda c: c["base_id_sites"][1].update(lr="0x8244D518"), "named twice", "a site named twice")
    refused(t, lambda c: c["base_id_sites"][0].update(function="0x8244D520"), "after its function's start",
            "a site before its function")
    refused(t, lambda c: c["base_id_sites"][0].update(lr="0x9244D518"), "not a number in", "a site outside the exe")
    if not os.path.isdir(GEN):
        print("skip  the sites against the generated exe code (no %s)" % GEN)
        return
    body = None
    for f in glob.glob(os.path.join(GEN, "*.cpp")):
        txt = open(f, encoding="utf-8", errors="replace").read()
        k = txt.find("DEFINE_REX_FUNC(sub_8244D4E8) {")
        if k >= 0:
            body = txt[k:txt.find("\n}", k)]
            break
    if body is None:
        check(False, "8244D4E8 in the generated exe code")
        return
    asm = [ln.strip()[3:] for ln in body.splitlines() if ln.strip().startswith("// ")]
    lrs = re.findall(r"ctx\.lr = 0x([0-9A-F]+);", body)
    after = {}
    for lr in LEVEL_SITES:   # (the two asm lines after each site: the id compares)
        m = re.search(r"ctx\.lr = 0x%08X;(?:.*\n){1,4}?\s*// (cmpwi cr6,r3,10)\s*\n(?:.*\n){1,4}?\s*// (cmpwi cr6,r3,11)"
                      % lr, body)
        after[lr] = bool(m)
    check(all(after.values()) and len([x for x in lrs if int(x, 16) in LEVEL_SITES]) == 2,
          "each site returns from the ctrl's vt+576 call and the exe compares the id with 10 and 11 (%s)" % after)
    check(asm.count("lwz r11,576(r11)") == 2 and asm.count("lwz r11,544(r11)") == 2 and asm.count("li r4,-1") == 1 and
          "bl 0x8245d320" in asm and "lwz r3,2348(r29)" in asm and asm.count("cmplwi cr6,r11,20") == 1,
          "8244D4E8: two id reads (vt+576), two setter calls (vt+544: -1, then 0/1/2), the level from 8245D320 "
          "over entity+2348, threshold 20; no other id test there")


def motions(t):
    check(T.free_motions(t) == FUMA_FREE and len(FUMA_FREE) == 54, "host:fuma's 54 free motion ids")
    used = {73, 74, 75, 202, 204, 220, 222, 223, 236, 237, 238, 239, 240, 244, 251, 252, 253, 255, 256, 259}
    check(not used & set(FUMA_FREE) and min(FUMA_FREE) > 196,
          "no id the module writes, passes or compares; none below 197 (entry 285's reach)")


def host_entry():
    from hodlib import behaviourmod
    try:
        r = behaviourmod._host({"character": "x", "host": "fuma", "scripts": ["s"], "native_off": GROUPS},
                               "ninja", ["s"], [], [])
    except Exception as e:  # noqa: BLE001
        check(False, "a fuma host entry parses (%s)" % e)
        return
    check(sorted(r["native_off"]) == sorted(GROUPS), "a fuma host entry takes each native_off group")
    n, size = behaviourmod.host_motions("fuma")
    check(n == 54 and size == 268, "the Mod Loader reads his 54 free motion ids (%s, %s)" % (n, size))
    try:
        behaviourmod._host({"character": "x", "host": "fuma", "scripts": ["s"], "commands": "c.json"},
                           "ninja", ["s"], ["c.json"], [])
        got = "accepted"
    except behaviourmod.BehaviourError as e:
        got = str(e)
    check("no command query" in got, "a fuma host entry's commands are refused (%s)" % got[:90])


def real(t):
    path = T.default_module(t)
    from hodlib import enemyclone, recipes, xexclone
    if not path or not os.path.isfile(enemyclone.HODXEX):
        print("skip  Getsu's module file (no recomps/wrexxial DLC 16 dllFuma.dll or no hodxex.exe)")
        return
    with open(path, "rb") as f:
        src = f.read()
    errs = T.check_module(t, src)
    check(errs == [], "dllFuma.dll: sha, image sha, every vtable word, stock byte and fingerprint (%s)" % (
        "; ".join(errs[:3]) or "all hold"))
    with open(os.path.join(os.path.dirname(path), "player_fuma.def"), "rb") as f:
        ddata = f.read()
    derrs = T.check_def(t, ddata)
    check(derrs == [], "player_fuma.def: sha, size and every stock field (%s)" % ("; ".join(derrs[:3]) or "all hold"))
    image = T.unpack(src)
    base0 = T.num(t["module"]["image_base"])
    check(sorted(pm.image_refs(image, base0, base0 + ID)) == [VT + 4 * 143, VT + 4 * 144] and
          pm.shared_id_refs(image, base0, base0 + ID, VT) == [] and
          u32(image, VT + 4 * 147) == base0 + LI1 and image[LI1:LI1 + 8].hex() == "386000014e800020" and
          all(u32(image, VT + 4 * e) == base0 + LI0 for e in (145, 146, 274, 286, 287)) and
          image[LI0:LI0 + 8].hex() == "386000004e800020" and
          all(u32(image, r) == cmp_word(g, 0x90) for r, g in CMP.items()) and
          all(u32(image, r) == LWZ_R4 and u32(image, r + 4) >> 26 == 18 for r in REQ) and
          u32(image, LEVEL) == LI_R5_M1 and u32(image, 0x11ACC) == 0x90A302F0 and
          not any(u32(image, 0x25F0 + 4 * k) for k in range(114)) and
          u32(image, VT + 4 * 136) == base0 + SETTER and
          image[SETTER:SETTER + 8].hex() == "908302f04e800020" and
          image[u32(image, VT + 4 * 235) - base0:][:8].hex() == "386000034e800020" and
          u32(image, VT + 4 * 144) == base0 + ID,
          "the plain image: the id function referred to by entries 143/144 only; entry 147 -> li r3,1; 145/146/274/"
          "286/287 -> li r3,0 (no bank path); the four cmplwi 0x90; the three lwz r4,0x138(r11) each before a bl; li r5,-1 "
          "for stw r5,0x2F0(r3); the "
          "voice cue table all 0; the wave level setter entry 136 (vt+544) -> rva 0x147B8 stw r4,752(r3); entry 235 "
          "(vt+940) answers 3; entry 144 (vt+576) the id function")
    for seat in T.SEATS:
        base = pm.seat_constants(seat)["image_base"]
        try:
            out, rep = B.clone(t, src, seat, values={"package_weapon_index": WEAPON})
        except B.HostBuildError as e:
            check(False, "seat %d's clone (%s)" % (seat, e))
            continue
        im = out[u32(out, 8):]
        ok = pm.id_function(out, base, VT) == (base + ID, seat)
        ok = ok and u32(im, VT + 4 * 147) == base + LI1 and im[LI1:LI1 + 8].hex() == "386000014e800020"
        ok = ok and im[BODY:BODY + 40].rstrip(b"\0") == b"data/opd/player/chost%d/p_ch%d.opd" % (seat, seat)
        ok = ok and all(u32(im, r) == cmp_word(g, WEAPON) for r, g in CMP.items())
        ok = ok and all(u32(im, r) == LI_R4_144 for r in REQ) and u32(im, LEVEL) == LI_R5_0
        ok = ok and rep["prefixes"] == {} and rep["values"] == {"package_weapon_index": WEAPON}
        check(ok, "seat %d's clone (0x%08X): the id answers %d, entry 147 still li r3,1, the body name in place, the "
                  "four compares name 0x%X, the three wave requests li r4,0x90, li r5,0 for ctrl+752" % (seat, base, seat, WEAPON))
    sc = pm.seat_constants(13)
    plain, _ = xexclone.official_clone(src, sc["image_base"], sc["pe_name"], name="dllFuma.dll")
    check(pm.find_id_vtable(plain, sc["image_base"]) == VT, "find_id_vtable finds 0x2890 in Getsu's plain clone")
    rd = lambda p: ddata if p == "dlc:16/data/player/player_fuma.def" else None  # noqa: E731
    try:
        d14 = recipes.run("def-clone", recipes._parse_def_clone({"from": {"host": "fuma"}, "seat": 14, "fields": {}}),
                          rd)
        d13 = recipes.run("def-clone", recipes._parse_def_clone({"from": {"host": "fuma"}, "seat": 13,
                                                                 "fields": {"hp": 400}}), rd)
    except recipes.RecipeError as e:
        check(False, "the def-clone from host fuma (%s)" % e)
        return
    body14 = T.seat_names(t, 14)["body_sprite"]
    check("data/opd/player/%s.opd" % d14[0x7C:0x8C].rstrip(b"\0").decode() == body14 and u32(d14, 4) == 14,
          "the def-clone at seat 14: id 14, +0x7C plus .opd is the body sprite %s" % body14)
    check(len(d13) == 156 and u32(d13, 4) == 13 and d13[0x6C:0x72] == b"Test13" and
          d13[0x7C:0x8C] == b"chost13/p_ch13".ljust(16, b"\0") and d13[0x20:0x22] == struct.pack(">H", 400) and
          d13[0x8C:] == ddata[0x8C:] and d13[0x50:0x64] == ddata[0x50:0x64],
          "the def-clone at seat 13: 156 bytes, id, module and model names, the mod's HP, his start items and the "
          "three collection ids")


def test_character():
    import make_test_character as MTC
    from hodlib import charseats, hodmod, modpackage, recipes
    m, _files = MTC.manifest(True, "fuma")
    check(m["id"] == "charhost-fuma13" and m["behaviour"]["characters"]["test13"]["host"] == "fuma" and
          m["characters"][0]["seat"] == 13, "the test character's manifest: charhost-fuma13 on the fuma host, seat 13")
    check(MTC.MODS["fuma"]["weapon"] == WEAPON and len({MTC.MODS[k]["weapon"] for k in MTC.MODS}) == len(MTC.MODS) and
          len({MTC.MODS[k]["uuids"][i] for k in MTC.MODS for i in range(3)}) == 3 * len(MTC.MODS),
          "the test characters' weapon indexes and UUIDs all differ (they can be on together)")
    if not os.path.exists(EXE):
        print("skip  the built test character (no development game at %s)" % EXE)
        return
    import make_hodmods
    read = make_hodmods.glyph_reader(EXE)[0]
    if read("dlc:16/data/player/dllFuma.dll") is None:
        print("skip  the built test character (no DLC 16 in the development game)")
        return
    patch_ = hodmod.Patch(MTC.build(EXE, True, "fuma"))
    pmf = patch_.m
    kinds = sorted(o["target"].rsplit("/", 1)[1].split("_dlc")[0].split(".")[0] for o in pmf["overlays"])
    check(len(pmf["overlays"]) == 6 and set(kinds) == {"guardset", "subweaponset"},
          "the built mod reads back with 6 overlays (armour base + DLC 2/3/4/7, his DLC 16 sub-weapons)")
    cu = MTC.MODS["fuma"]["uuids"][1]
    seats = charseats.assign([(patch_.uuid, pmf["id"], [dict(c, seat=14) for c in pmf["characters"]])])
    sub = next(o for o in pmf["overlays"] if o["target"].endswith("subweaponset_dlc16.dat"))
    res = seats.resolve(sub["raw_params"], patch_.uuid, pmf["characters"], "test")
    data = read("dlc:16/data/item/subweaponset_dlc16.dat")
    made = recipes.run("table-bits", recipes.parse("table-bits", dict(res)), read, data)
    check(seats.at.get(cu) == 14 and res["set"] == 0x2000 and
          all(u32(made, 16 + 70 * k + 0x22) & 0x2400 == 0x2400 for k in range(3)),
          "seated at 14: the sub-weapon overlay gives his three DLC 16 sub-weapons seat 14's bit 0x2000 beside his 0x400")
    sp13 = pmf["packages"][0]
    for seat, sp in ((13, sp13), (14, modpackage.reseat(sp13, 14))):
        out = modpackage.assemble(sp, patch_.files, None, 40, read)
        body = sorted(k for k in out if k.startswith("data/opd/player/"))
        want = sorted(["data/opd/player/chost%d/p_ch%d.opd" % (seat, seat)] +
                      ["data/opd/player/chost%d/%s" % (seat, n) for n in PAGES])
        check(body == want, "seat %d: the body and its two pages and palette in chost%d/, nothing in chost/ (%s)" % (
            seat, seat, body[:3]))
        check(out["data/opd/player/chost%d/p_ch%d.opd" % (seat, seat)] == read("dlc:16/data/opd/player/fuma/p_fuma.opd")
              and out["data/opd/player/chost%d/f_fuma01.csr" % seat] == read("dlc:16/data/opd/player/fuma/f_fuma01.csr"),
              "seat %d: the stand-ins are byte for byte Getsu's own files" % seat)
        art = sorted(k for k in out if k.startswith("data/opd/weapon/wp/"))
        check(art == ["data/opd/weapon/wp/" + n for n in ART] and
              all(out["data/opd/weapon/wp/" + n] == read("dlc:16/data/opd/weapon/wp/" + n) for n in ART),
              "seat %d: his sword's art (sprite id 0xAD), DLC 16's three files" % seat)
        table = out["data/item/weaponset_dlc40.dat"]
        row = table[16:16 + 150]
        check(u32(row, 0x38) == T.seat_bit(seat) and u32(row, T.sprite_offset(seat)) & 0xFF == 0xAD and
              u32(row, T.sprite_offset(11)) & 0xFF == 0xAD and u32(table, 12) == WEAPON and u32(row, 8) == 17,
              "seat %d: the weapon row at 0x%X, mask 0x%X, Getsu's sprite id in slot %d, class 17 kept" % (
                  seat, WEAPON, T.seat_bit(seat), seat))
        d = out["data/player/player_test%d.def" % seat]
        check(len(d) == 156 and u32(d, 4) == seat and u32(d, 0x30) == 0x33 + WEAPON and
              d[0x6C:0x6C + 6] == b"Test%d" % seat and d[0x7C:0x8C].rstrip(b"\0") == b"chost%d/p_ch%d" % (seat, seat),
              "seat %d: the record (id %d) names the package's weapon 0x%X and the seat's module and body" % (
                  seat, seat, 0x33 + WEAPON))
        check(not [k for k in out if k.startswith("data/sound/")], "seat %d: no voice bank (Getsu is silent)" % seat)


if __name__ == "__main__":
    tt = T.load("fuma")
    schema(tt)
    motions(tt)
    patches(tt)
    id_sites(tt)
    host_entry()
    real(tt)
    test_character()
    print("\n%s" % ("all passed" if not FAILS else "%d FAILED" % len(FAILS)))
    sys.exit(1 if FAILS else 0)
