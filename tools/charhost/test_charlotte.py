"""Charlotte's character host template and build (tools/charhost/templates/charlotte.json, from
docs/research/charhost/CHARLOTTE_TEMPLATE_RE.md).

  .venv/Scripts/python.exe -I tools/charhost/test_charlotte.py
Always: charlotte.json passes the schema; the def "record" rule (a later record of player_default.def) and the
learningset equipment table are accepted and broken copies refused; the per-seat patches for seats 12-15 (her own id
function, entry 147 -> the shared li r3,1, the 34-character body sprite in her 36-byte room, the banks, the 97 cue
prefixes); recipes' def-clone "record" refusals. With the development checkout's base-game files (skipped cleanly
without them): dllCharlotte.dll and player_default.def against the template, the seat clones 12-15 (build.clone: the
id answers the seat, entry 147 answers 1, the names in place), and the def-clone from host charlotte at seats 13 and
14 (one 232-byte record, count 1, +0x7C plus .opd is the body sprite's path). The C7 test character
(make_test_character --native-off spell,spell_charge): its host entry lists the two groups and the behaviour block's
check takes it; without the option the manifest has no native_off key.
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
VT = 0x2EA0
ID = 0x11218
YES, NO = 0x15090, 0x154D8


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
    check("charlotte" in T.names() and T.validate(t) == [], "charlotte is a shipped template and passes the schema")
    check(t["module"]["path"] == "data/player_dll/dllCharlotte.dll" and t["module"]["character_id"] == 7,
          "its module is the base game's data/player_dll/dllCharlotte.dll, id 7")
    check(T.slot_ids(t) == list(range(40, 53)), "13 script-state slots, 40-52 (her init makes 1-39 and 53)")
    check(T.num(t["def"]["record"]) == 0x350 and T.num(t["def"]["cut"]) == 0xE8,
          "her def is record 4 of player_default.def (file 0x350), 228 bytes: cut 0xE8 in the moved bytes")
    refused(t, lambda c: c["def"].pop("cut"), "goes with cut", "a record without cut")
    refused(t, lambda c: c["def"].update(record="0x4"), "def record", "a record over the count word")
    refused(t, lambda c: c["def"].update(record="0x4C0"), "def record", "a record past the file")
    refused(t, lambda c: c["def"]["fields"]["collection_21"].update(offset="0xE8"), "runs past the record",
            "a field past the moved record's cut")
    refused(t, lambda c: c["equipment"]["bits"][0].update(table="data/player/unionset.dat"), "equipment bits[0] table",
            "an equipment table outside the pattern (unionset)")
    refused(t, lambda c: patch(c, "body_sprite").update(room=34), "don't fit 34", "the 34-character body in 34 bytes")
    refused(t, lambda c: patch(c, "voice_cues").update(value="VX_CH{seat}_"), "not as long", "a cue prefix of another length")
    refused(t, lambda c: patch(c, "package_files").update(new_rva="0x15092"), "inside the code", "an unaligned target")


def patches(t):
    for seat in T.SEATS:
        base = 0x85000000 + 0x10000 * seat
        ps = {p["name"]: p for p in T.seat_patches(t, seat, base)}
        ok = all(len(p["stock"]) == len(p["new"]) for p in ps.values())
        ok = ok and ps["id"]["rva"] == ID and ps["id"]["stock"] == struct.pack(">II", 0x38600007, 0x4E800020) \
            and ps["id"]["new"] == struct.pack(">II", 0x38600000 | seat, 0x4E800020)
        pf = ps["package_files"]
        ok = ok and pf["rva"] == VT + 4 * 147 == 0x30EC and pf["stock"] == struct.pack(">I", base + NO) \
            and pf["new"] == struct.pack(">I", base + YES)
        cues = [p for n, p in ps.items() if n.startswith("voice_cues_")]
        ok = ok and len(cues) == 97 and all(p["stock"] == b"VX_CHA_" and p["new"] == b"VX_C%d_" % seat for p in cues)
        names = T.seat_names(t, seat)
        ok = ok and names == {"body_sprite": "data/opd/player/chost%d/p_ch%d.opd" % (seat, seat),
                              "voice_bank_en": "\\data\\sound\\VX_CH%d" % seat,
                              "voice_bank_ja": "\\data\\sound\\VXJ_CH%d" % seat}
        mf = T.seat_value(t["def"]["fields"]["model_folder"]["clone"], seat)
        ok = ok and "data/opd/player/%s.opd" % mf == names["body_sprite"] and len(mf) < 16
        check(ok, "seat %d: id li r3,%d at rva 0x11218, entry 147 (word 0x30EC) -> li r3,1 at 0x15090, 97 cue prefixes "
                  "VX_C%d_, chost%d/p_ch%d body = the def's +0x7C + .opd" % (seat, seat, seat, seat, seat))
    check(T.id_address_rva(t) == ID, "the id's rva in a host clone: her own function")
    check(T.free_motions(t) == list(range(141, 205)), "host:charlotte's 64 free motion ids 141-204")


def recipe_refusals():
    from hodlib import recipes
    base = {"from": "data/player/player_default.def", "size": 1216, "cut": "0xE8", "set": [[0x20, "u16", 1]]}
    for rec, what in ((4, "over the count word"), (1213, "past the file")):
        try:
            recipes.parse("def-clone", dict(base, record=rec))
            check(False, "def-clone record %s refused (no error)" % what)
        except recipes.RecipeError as e:
            check("record" in str(e), "def-clone record %s refused (%s)" % (what, e))
    try:
        recipes.parse("def-clone", dict(base, record=0x350, set=[[0xE8, "u16", 1]]))
        check(False, "def-clone: a set past the moved record refused (no error)")
    except recipes.RecipeError as e:
        check(True, "def-clone: a set past the moved record refused (%s)" % str(e)[:80])


def real(t):
    from hodlib import enemyclone, recipes
    path = T.default_module(t)
    if not path or not os.path.isfile(enemyclone.HODXEX):
        print("skip  Charlotte's module file (no recomps/gamefiles assets/data/player_dll/dllCharlotte.dll or no hodxex.exe)")
        return
    with open(path, "rb") as f:
        src = f.read()
    errs = T.check_module(t, src)
    check(errs == [], "dllCharlotte.dll: sha, image sha, every vtable word, stock byte, fingerprint, the id function "
                      "not shared, both entry-147 targets (%s)" % ("; ".join(errs[:3]) or "all hold"))
    dpath = os.path.join(os.path.dirname(os.path.dirname(path)), "player", "player_default.def")
    with open(dpath, "rb") as f:
        ddata = f.read()
    derrs = T.check_def(t, ddata)
    check(derrs == [], "player_default.def record 4: sha, size and every stock field (%s)" % ("; ".join(derrs[:3]) or "all hold"))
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
        ok = pm.id_function(out, base, VT) == (base + ID, seat)
        ok = ok and at == YES and im[at:at + 8].hex() == "386000014e800020" and im[NO:NO + 8].hex() == "386000004e800020"
        ok = ok and im[0x226C:0x2290].rstrip(b"\0") == b"data/opd/player/chost%d/p_ch%d.opd" % (seat, seat)
        ok = ok and rep["prefixes"] == {"voice_cues": "VX_C%d_" % seat}
        check(ok, "seat %d's clone (0x%08X): id answers %d, entry 147 -> li r3,1 (files from the package), body and "
                  "cue prefixes in place" % (seat, base, seat))
    for seat in (13, 14):
        try:
            r = recipes._parse_def_clone({"from": {"host": "charlotte"}, "seat": seat, "fields": {"hp": 400}})
            d = recipes.run("def-clone", r, lambda p: ddata if p == "data/player/player_default.def" else None)
        except recipes.RecipeError as e:
            check(False, "the def-clone from host charlotte at seat %d (%s)" % (seat, e))
            continue
        body = T.seat_names(t, seat)["body_sprite"]
        check(len(d) == 0xE8 and d[:4] == b"\0\0\0\1" and d[4:8] == struct.pack(">I", seat)
              and d[0x6C:0x7C] == (b"Test%d" % seat).ljust(16, b"\0") and d[0x20:0x22] == struct.pack(">H", 400)
              and "data/opd/player/%s.opd" % d[0x7C:0x8C].rstrip(b"\0").decode() == body
              and d[0x8C:0xE8] == ddata[0x350 + 0x88:0x434],
              "the def-clone from host charlotte at seat %d: one 232-byte record (count 1), the seat's id and module "
              "name, +0x7C %s + .opd = the body sprite, her collection list kept" % (seat, d[0x7C:0x8C].rstrip(b"\0").decode()))


def native_off_test_character():
    import make_test_character as MT
    from hodlib import behaviourmod
    m, files = MT.manifest(True, "charlotte", None, ["spell", "spell_charge"])
    row = m["behaviour"]["characters"]["test13"]
    names = set(files) | {"files/packages/test13/x"}
    try:
        parsed = behaviourmod.parse_block(m["behaviour"], names, ["harmonyrecomp"])
        got = parsed["characters"]["test13"]["native_off"]
    except behaviourmod.BehaviourError as e:
        got = "refused: %s" % e
    check(row["native_off"] == ["spell", "spell_charge"] and got == ["spell", "spell_charge"]
          and "native_off spell,spell_charge" in m["title"] and b"native_off spell,spell_charge" in files[MT.SCRIPT],
          "C7 test character: host entry native_off spell, spell_charge, accepted by the behaviour check (%s)" % (got,))
    m0, _ = MT.manifest(True, "charlotte", None)
    check("native_off" not in m0["behaviour"]["characters"]["test13"] and "native_off" not in m0["title"],
          "the plain Charlotte test character has no native_off")


if __name__ == "__main__":
    tt = T.load("charlotte")
    schema(tt)
    patches(tt)
    recipe_refusals()
    native_off_test_character()
    real(tt)
    print("\n%s" % ("all passed" if not FAILS else "%d FAILED" % len(FAILS)))
    sys.exit(1 if FAILS else 0)
