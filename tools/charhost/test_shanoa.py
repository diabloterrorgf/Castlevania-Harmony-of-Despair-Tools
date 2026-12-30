"""Shanoa's character host template and build (tools/charhost/templates/shanoa.json, from
docs/research/charhost/SHANOA_TEMPLATE_RE.md).

  .venv/Scripts/python.exe -I tools/charhost/test_shanoa.py
Always: shanoa.json passes the schema; its def "record" (record 3 of player_default.def), the glyphset equipment tables
and the 14 slots are accepted and broken copies refused; the per-seat patches for seats 12-15 (her own id function,
entry 147 -> the shared li r3,1, the 34-character body sprite in her 44-byte room, the banks, the 67 cue prefixes);
its weapon art published as p_wp0b.opd and the imm16 own_weapon patch (check S12). With the development checkout's
base-game files (skipped cleanly without them): dllShanoa.dll and player_default.def against the template, the seat clones 12-15 (build.clone: the id
answers the seat, entry 147 answers 1, the names in place), and the def-clone from host shanoa at seats 13 and 14
(one 156-byte record, count 1, +0x7C plus .opd is the body sprite's path, her glyph collection kept).
"""
import copy
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, TOOLS)
import template as T  # noqa: E402
import build as B  # noqa: E402
from hodlib import playermodule as pm  # noqa: E402

FAILS = []
VT = 0x2D50
ID = 0x11138
YES, NO = 0x1C8F0, 0x1CC48
BODY = 0x20E4
REC = 0x2B4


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


def schema(t):
    check("shanoa" in T.names() and T.validate(t) == [], "shanoa is a shipped template and passes the schema")
    check(t["module"]["path"] == "data/player_dll/dllShanoa.dll" and t["module"]["character_id"] == 6
          and t["module"]["vtable_rva"] == "0x2D50", "its module is the base game's data/player_dll/dllShanoa.dll, id 6, "
                                                     "vtable 0x2D50")
    check(T.slot_ids(t) == list(range(39, 53)), "14 script-state slots, 39-52 (her init makes 1-38 and 53)")
    sr = next(h for h in t["hooks"] if h["name"] == "script_states")
    check(sr["state"] == 38 and sr["vtable_rva"] == t["states"]["slot_object"]["vtable_rva"] == "0x3380",
          "the slots run on a copy of state 38's vtable (Magnes launch, rva 0x3380)")
    check(T.num(t["def"]["record"]) == REC and T.num(t["def"]["cut"]) == 0xA0,
          "her def is record 3 of player_default.def (file 0x2B4), 156 bytes: cut 0xA0 in the moved bytes")
    check(T.weapon_art(t)[-1][:2] == ("data/opd/weapon/wp/p_rap0b.opd", "p_wp0b.opd") and
          [p["name"] for p in t["patches"] if p["kind"] == "imm16"] == ["own_weapon"],
          "the template's weapon art publishes p_rap0b.opd as p_wp0b.opd, and imm16 own_weapon names the six compares "
          "(test_patch_kinds.py, S12)")
    gl = [b for b in t["equipment"]["bits"] if "glyphset" in b["table"]]
    check([b["table"] for b in gl] == ["data/player/glyphset.dat", "dlc:02/data/item/glyphset_dlc02.dat",
                                       "dlc:03/data/item/glyphset_dlc03.dat", "dlc:07/data/item/glyphset_dlc07.dat"]
          and all(b["test"] == "0x20" and b["offset"] == "0x2E" and b["size"] == 62 for b in gl),
          "her glyph tables (base + DLC 2/3/7, bit 0x20 at +0x2E) are equipment bits")
    refused(t, lambda c: c["def"].pop("cut"), "goes with cut", "a record without cut")
    refused(t, lambda c: c["def"].update(record="0x4"), "def record", "a record over the count word")
    refused(t, lambda c: c["def"].update(record="0x4C0"), "def record", "a record past the file")
    refused(t, lambda c: c["def"]["fields"]["collection_3"].update(offset="0xA0"), "runs past the record",
            "a field past the moved record's cut")
    refused(t, lambda c: c["equipment"]["bits"][-1].update(table="data/player/unionset.dat"), "table",
            "an equipment table outside the pattern (unionset)")
    refused(t, lambda c: patch(c, "body_sprite").update(room=34), "don't fit 34", "the 34-character body in 34 bytes")
    refused(t, lambda c: patch(c, "voice_cues").update(value="VX_CH{seat}_"), "not as long", "a cue prefix of another length")
    refused(t, lambda c: patch(c, "package_files").update(new_rva="0x1C8F2"), "inside the code", "an unaligned target")


def patches(t):
    for seat in T.SEATS:
        base = 0x85000000 + 0x10000 * seat
        ps = {p["name"]: p for p in T.seat_patches(t, seat, base)}
        ok = all(len(p["stock"]) == len(p["new"]) for p in ps.values())
        ok = ok and ps["id"]["rva"] == ID and ps["id"]["stock"] == struct.pack(">II", 0x38600006, 0x4E800020) \
            and ps["id"]["new"] == struct.pack(">II", 0x38600000 | seat, 0x4E800020)
        pf = ps["package_files"]
        ok = ok and pf["rva"] == VT + 4 * 147 == 0x2F9C and pf["stock"] == struct.pack(">I", base + NO) \
            and pf["new"] == struct.pack(">I", base + YES)
        cues = [p for n, p in ps.items() if n.startswith("voice_cues_")]
        ok = ok and len(cues) == 67 and all(p["stock"] == b"VX_SHA_" and p["new"] == b"VX_C%d_" % seat for p in cues)
        names = T.seat_names(t, seat)
        ok = ok and names == {"body_sprite": "data/opd/player/chost%d/p_ch%d.opd" % (seat, seat),
                              "voice_bank_en": "\\data\\sound\\VX_CH%d" % seat,
                              "voice_bank_ja": "\\data\\sound\\VXJ_CH%d" % seat}
        mf = T.seat_value(t["def"]["fields"]["model_folder"]["clone"], seat)
        ok = ok and "data/opd/player/%s.opd" % mf == names["body_sprite"] and len(mf) < 16
        check(ok, "seat %d: id li r3,%d at rva 0x11138, entry 147 (word 0x2F9C) -> li r3,1 at 0x1C8F0, 67 cue prefixes "
                  "VX_C%d_, chost%d/p_ch%d body = the def's +0x7C + .opd" % (seat, seat, seat, seat, seat))
    check(T.id_address_rva(t) == ID, "the id's rva in a host clone: her own function")
    fm = T.free_motions(t)
    check(len(fm) == 50 and fm[0] == 197 and fm[-1] == 267 and 222 not in fm and 236 not in fm and 250 not in fm,
          "host:shanoa's 50 free motion ids (197-221, 223-235, 240-247, 249, 255, 257, 267)")


def real(t):
    from hodlib import enemyclone, recipes
    path = T.default_module(t)
    if not path or not os.path.isfile(path) or not os.path.isfile(enemyclone.HODXEX):
        print("skip  Shanoa's module file (no recomps/gamefiles assets/data/player_dll/dllShanoa.dll or no hodxex.exe)")
        return
    with open(path, "rb") as f:
        src = f.read()
    errs = T.check_module(t, src)
    check(errs == [], "dllShanoa.dll: sha, image sha, every vtable word, stock byte, fingerprint, the id function "
                      "not shared, both entry-147 targets, the free motions (%s)" % ("; ".join(errs[:3]) or "all hold"))
    dpath = os.path.join(os.path.dirname(os.path.dirname(path)), "player", "player_default.def")
    with open(dpath, "rb") as f:
        ddata = f.read()
    derrs = T.check_def(t, ddata)
    check(derrs == [], "player_default.def record 3: sha, size and every stock field (%s)" % ("; ".join(derrs[:3]) or "all hold"))
    for seat in T.SEATS:
        base = pm.seat_constants(seat)["image_base"]
        try:
            out, rep = B.clone(t, src, seat)
        except B.HostBuildError as e:
            check(False, "seat %d's clone (%s)" % (seat, e))
            continue
        pe = struct.unpack_from(">I", out, 8)[0]
        im = out[pe:]
        at = struct.unpack_from(">I", im, VT + 4 * 147)[0] - base
        ok = pm.find_id_vtable(out, base) == VT and pm.id_function(out, base, VT) == (base + ID, seat)
        ok = ok and pm.shared_id_refs(im, base, base + ID, VT) == []
        ok = ok and at == YES and im[at:at + 8].hex() == "386000014e800020" and im[NO:NO + 8].hex() == "386000004e800020"
        ok = ok and im[BODY:BODY + 44].rstrip(b"\0") == b"data/opd/player/chost%d/p_ch%d.opd" % (seat, seat)
        ok = ok and im[0x20B4:0x20CC].rstrip(b"\0") == b"\\data\\sound\\VX_CH%d" % seat
        ok = ok and rep["prefixes"] == {"voice_cues": "VX_C%d_" % seat}
        ok = ok and T.check_image(t, im, base, seat) == []
        check(ok, "seat %d's clone (0x%08X): find_id_vtable 0x2D50, id answers %d (not shared), entry 147 -> li r3,1 "
                  "(files from the package), body, bank and cue prefixes in place, check_image clean" % (seat, base, seat))
    for seat in (13, 14):
        try:
            r = recipes._parse_def_clone({"from": {"host": "shanoa"}, "seat": seat, "fields": {"hp": 400}})
            d = recipes.run("def-clone", r, lambda p: ddata if p == "data/player/player_default.def" else None)
        except recipes.RecipeError as e:
            check(False, "the def-clone from host shanoa at seat %d (%s)" % (seat, e))
            continue
        body = T.seat_names(t, seat)["body_sprite"]
        check(len(d) == 0xA0 and d[:4] == b"\0\0\0\1" and d[4:8] == struct.pack(">I", seat)
              and d[0x6C:0x7C] == (b"Test%d" % seat).ljust(16, b"\0") and d[0x20:0x22] == struct.pack(">H", 400)
              and "data/opd/player/%s.opd" % d[0x7C:0x8C].rstrip(b"\0").decode() == body
              and d[0x30:0x38] == struct.pack(">II", 0x42, 0x42) and d[0x8C:0x8E] == b"\x02\x04"
              and d[0x90:0xA0] == ddata[REC + 0x8C:REC + 0x9C],
              "the def-clone from host shanoa at seat %d: one 156-byte record (count 1), the seat's id and module "
              "name, +0x7C %s + .opd = the body sprite, Confodere in both arms, her 4 glyphs kept"
              % (seat, d[0x7C:0x8C].rstrip(b"\0").decode()))


if __name__ == "__main__":
    tt = T.load("shanoa")
    schema(tt)
    patches(tt)
    real(tt)
    print("\n%s" % ("all passed" if not FAILS else "%d FAILED" % len(FAILS)))
    sys.exit(1 if FAILS else 0)
