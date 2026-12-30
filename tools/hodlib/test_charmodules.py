"""Offline test of seatless characters on OpenHoD (hodlib/charmodules.py; T-recomp-fork-uuid-char-seatless).

  py -3 -I tools/hodlib/test_charmodules.py
"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import charmodules as cm, forkchars, identity  # noqa: E402

FAILS = []
A = "1a2b3c4d-1111-4111-8111-111111111111"
B = "22222222-2222-4222-8222-222222222222"
C = "1A2B3C4D-9999-4999-8999-999999999999"   # (A's tag)


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def raises(fn, what, text=""):
    try:
        fn()
    except cm.CharModuleError as e:
        check(text in str(e), "%s (%s)" % (what, e))
        return
    check(False, what + ": no error")


# ---- names: the fork's modules.cpp NamesOf / CueOf
check(cm.tag(A) == "1A2B3C4D" and cm.tag(A.upper()) == "1A2B3C4D", "tag: first 8 hex, upper case")
n = cm.names(A, "simon")
check(n["body"] == "data/opd/player/c/p_c1A2B3C4D.opd" and n["model"] == "c/p_c1A2B3C4D", "body and model folder")
check(n["bank_en"] == "data/sound/VX_C1A2B3C4D" and n["bank_ja"] == "data/sound/VXJ_C1A2B3C4D", "banks")
check(n["def"] == "data/player/player_c1A2B3C4D.def" and n["def_module"] == "Hsimon", "def and its module name")
check(n["guest"] == "data/player/dllhsimon.dll", "template image guest path")
check(n["menu_art"] == "data/menu/chara/%s/" % identity.compact(A), "menu art by uuid32 (older builds)")
short = cm.names(A, "simon", short_art=True)
check(short["menu_art"] == "data/menu/chara/c%s_" % cm.tag(A) and dict(short, menu_art=n["menu_art"]) == cm.names(A, "simon"),
      "menu art by the tag, the rest the same")
o = cm.names(A)
for _t in cm.TEMPLATES:   # (8245BFA8: the def's module name in the file's path, with its case; B-fork-seatless-standin)
    _n = cm.names(A, _t)
    check(_n["def_module"] in cm.placed_name(_n["guest"]) and cm.placed_name(_n["guest"]).lower() ==
          _n["guest"].rpartition("/")[2].lower(), "%s: the placed file holds the def's module name" % _t)
check(o["def_module"] in cm.placed_name(o["guest"]) and cm.placed_name(o["guest"]) == "dllC1A2B3C4D.dll",
      "an own module's too")
check(o["guest"] == "data/player/dllc1A2B3C4D.dll" and o["def_module"] == "C1A2B3C4D", "own module names")
check(len(o["model"]) <= 16 and len(o["def_module"]) <= 16, "model folder and module name fit 16 bytes")
check(cm.cue_of(A, "VX_CIM_DAM") == "VX_C1A2B3C4D_DAM", "cue: prefix to the second '_' replaced")
check(cm.cue_of(A, "VX_CIM_DAM_2") == "VX_C1A2B3C4D_DAM_2", "cue: the rest kept")
check(cm.cue_of(A, "DAM") == "VX_C1A2B3C4D_DAM" and cm.cue_of(A, "VX_DAM") == "VX_C1A2B3C4D_VX_DAM",
      "cue: fewer than two '_' (the fork's CueOf)")
# every per-seat value of the 12 character host templates has a seatless name (T-2)
import re  # noqa: E402
TDIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "charhost", "templates")
pats = set()
for t in cm.TEMPLATES:
    with open(os.path.join(TDIR, t + ".json"), encoding="utf-8") as f:
        pats |= {(t, json.loads('"%s"' % x)) for x in re.findall(r'"((?:[^"\\]|\\.)*\{seat\}(?:[^"\\]|\\.)*)"', f.read())}
got = {}
for t, pt in sorted(pats):
    try:
        got[(t, pt)] = cm.seat_pattern_value(pt, A, t)
    except cm.CharModuleError as e:
        check(False, "template %s: %s" % (t, e))
check(len(got) == len(pats) and all("{seat}" not in v and "1A2B3C4D" in v or v == "H" + t
                                     for (t, _), v in got.items()), "every template's {seat} value maps (%d)" % len(pats))
check(cm.seat_pattern_value("\\data\\sound\\VX_CH{seat}", A, "simon") == "\\data\\sound\\VX_C1A2B3C4D" and
      cm.seat_pattern_value("\\data\\sound\\VXJ_CH{seat}", A, "simon") == "\\data\\sound\\VXJ_C1A2B3C4D",
      "banks: the fork's NamesOf bank_en / bank_ja text")
check(cm.seat_pattern_value("VX_CH{seat}_DAM", A, "simon") == "VX_C1A2B3C4D_DAM" and
      cm.seat_pattern_value("VX_C{seat}_", A, "maria") == "VX_C1A2B3C4D_", "cues")
check(cm.seat_pattern_value("data/opd/player/ch{seat}/p_ch{seat}.opd", A, "soma") == n["body"] and
      cm.seat_pattern_value("Test{seat}", A, "soma") == "Hsoma" and cm.seat_pattern_value("Test{seat}", A) ==
      "C1A2B3C4D", "body and module name")
raises(lambda: cm.seat_pattern_value("data/foo{seat}.bin", A, "simon"), "an unknown per-seat value", "no seatless")
raises(lambda: cm.names(A, "nathan"), "an unknown template is refused", "12 template names")
check(cm.tag_clashes([A, B, C, A]) == [identity.parse(C)], "tag clash: the second one is refused")

# ---- images: two characters on one template make one image and one modules.txt line (T-11)
im = cm.images_of([{"uuid": A, "template": "simon"}, {"uuid": B, "template": "simon"}])
check(list(im) == ["tmpl:simon"] and im["tmpl:simon"]["characters"] == [identity.parse(A), identity.parse(B)],
      "two characters on one template: one image")
bases = cm.assign_bases(im)
lines = cm.modules_lines(im, bases)
check(lines == ["module data/player/dllhsimon.dll|dllhsimon.dll|modules\\harmonyrecomp_dllhsimon.dll|0x85700000"],
      "one modules.txt line with the player slot base (%s)" % lines)
check(cm.modules_line("data/player/dllc1a2b3c4d.dll", 0x836C0000) ==
      "module data/player/dllc1A2B3C4D.dll|dllc1A2B3C4D.dll|modules\\harmonyrecomp_dllc1A2B3C4D.dll|0x836C0000",
      "own module line: the fork's test_f3 form")
raises(lambda: cm.modules_line("data/player/dllhsimon.dll", 0x85800000), "a base that is no player slot", "11")
raises(lambda: cm.images_of([{"uuid": A, "own": True}, {"uuid": C, "own": True}]), "own modules sharing a tag",
      "share the tag")

# ---- 20 characters on at once (T-11): no seats, no 4-seat limit
many = ["%08x-0000-4000-8000-%012x" % (i * 0x0A000001, i) for i in range(1, 21)]
chars = [{"uuid": u, "template": cm.TEMPLATES[i % 5]} for i, u in enumerate(many[:16])] + \
        [{"uuid": u, "own": True} for u in many[16:]]
im = cm.images_of(chars)
check(len(im) == 9 and sum(len(x["characters"]) for x in im.values()) == 20, "20 characters: 5 templates + 4 own")
b = cm.assign_bases(im)
check(len(set(b.values())) == 9 and not cm.shared_bases(b), "9 images: 9 distinct full slots")
check(set(b.values()) <= {x for x, s in cm.PLAYER_SLOTS if s == cm.FULL}, "unknown sizes: full slots only")
check(cm.assign_bases(dict(reversed(list(im.items())))) == b, "bases by sorted key, whatever the order")
check(len(cm.modules_lines(im, b)) == 9, "one line per image")
names20 = set()
for u in many:
    nn = cm.names(u, "simon")
    names20 |= {nn["def"], nn["body"], nn["bank_en"], nn["bank_ja"]}
check(len(names20) == 80, "20 characters: every def, body and bank name distinct")
check(not cm.tag_clashes(many), "20 characters: no tag clash")
# 12 images (past the 9 full slots): small slots when the size fits, then repeats (U-2 (b))
keys = ["tmpl:" + t for t in cm.TEMPLATES]
b = cm.assign_bases(keys, {k: 0x100000 for k in keys})
check(len(set(b.values())) == 11 and len(cm.shared_bases(b)) == 1, "12 small images: 11 slots, one base shared")
b = cm.assign_bases(keys)
check(len(set(b.values())) == 9 and len(cm.shared_bases(b)) == 3, "12 images of unknown size: 9 slots, 3 repeats")
raises(lambda: cm.assign_bases(["own:1A2B3C4D"], {"own:1A2B3C4D": 0x200001}), "an image over 2 MB", "at most")

# ---- images that run at any address (ANY): no base, no sharing
check(cm.modules_line("data/player/dllhsimon.dll", cm.ANY) ==
      "module data/player/dllhsimon.dll|dllhsimon.dll|modules\\harmonyrecomp_dllhsimon.dll|any", "ANY: the dllh line ends in |any")
check(cm.modules_line("data/player/dllc1a2b3c4d.dll", cm.ANY) ==
      "module data/player/dllc1A2B3C4D.dll|dllc1A2B3C4D.dll|modules\\harmonyrecomp_dllc1A2B3C4D.dll|any",
      "ANY: the dllc line ends in |any")
raises(lambda: cm.modules_line("data/player/dllhsimon.dll", 0x85800000), "ANY changes nothing for a wrong base", "11")
raises(lambda: cm.modules_line("data/player/dllhsimon.dll", "any "), "a near-ANY text is no base", "11")
six = {"tmpl:" + t: cm.ANY for t in cm.TEMPLATES[:6]}
check(cm.shared_bases(six) == [], "six ANY images share no base")
check(cm.shared_bases(dict(six, **{"tmpl:x": 0x85700000, "tmpl:y": 0x85700000})) == [
    (0x85700000, ["tmpl:x", "tmpl:y"])], "fixed bases still count beside ANY ones")
for n in (6, 12):
    ws = [("aaaaaaaa-0000-4000-8000-%012x" % 1, "any%d" % n, [{"uuid": u, "name": "c"} for u in many[:n]])]
    ss = cm.seatless_seats(ws, {cm.identity.parse(u): cm.TEMPLATES[i] for i, u in enumerate(many[:n])}, anywhere=True)
    check(len(ss.images) == n and set(ss.bases.values()) == {cm.ANY} and not cm.shared_bases(ss.bases),
          "seatless_seats(anywhere): %d images, every base ANY" % n)
    check(all(ss.base_of(u) == cm.ANY for u in many[:n]), "anywhere: base_of is ANY (%d)" % n)
ss = cm.seatless_seats(ws, {cm.identity.parse(u): cm.TEMPLATES[i] for i, u in enumerate(many[:12])})
check(cm.ANY not in ss.bases.values(), "without anywhere the bases are player slots")

# ---- declarations (T-6) and behaviour lines (T-7)
d = cm.decl_extra(A, "fuma", host_values={"weapon_index": 3})
check(d == {"def": "data/player/player_c1A2B3C4D.def", "module": {"template": "fuma"}, "tag": "1A2B3C4D",
            "host_values": {"weapon_index": 3}}, "template declaration")
d = cm.decl_extra(A, base=0x89380000, id_rva=0x11220)
check(d["module"] == {"own": "data/player/dllc1A2B3C4D.dll", "base": "0x89380000", "id_rva": "0x11220"} and
      "host_values" not in d, "own declaration (registry.cpp ReadModule's keys)")
raises(lambda: cm.decl_extra(A), "an own module needs its base", "base")
raises(lambda: cm.host_values_decl({"x": -1}), "a bad host value", "host_values")
check(cm.behaviour_line("vlad", A.upper(), "simon") == "character vlad %s simon" % A, "behaviour line by uuid")
from hodlib import behaviourmod as bm  # noqa: E402
ln = bm._character_lines([("c%d" % i, u, "simon") for i, u in enumerate(many)])
check(len(ln) == 20 and ln[0] == "character c0 %s simon" % identity.parse(many[0]),
      "behaviour.txt: 20 uuid character lines (no 4-host limit)")
check(bm._character_lines([("a", 13, "simon")]) == ["character a 13 simon"], "behaviour.txt: seat lines as before")
try:
    bm._character_lines([("a", A, "simon"), ("b", A, "maria")])
    check(False, "one uuid twice: no error")
except bm.BehaviourError:
    check(True, "one uuid twice is refused")
try:
    bm._character_lines([("a", 12, "simon")] * 1 + [("b%d" % i, 13 + i % 3, "simon") for i in range(4)])
    check(False, "five seat lines: no error")
except bm.BehaviourError:
    check(True, "seat lines keep the 4-host limit")
entry = forkchars.decl({"uuid": A, "name": "Vlad"}, None, extra=cm.decl_extra(A, "simon"))
check(entry["def"] == "data/player/player_c1A2B3C4D.def" and entry["module"] == {"template": "simon"} and
      entry["tag"] == "1A2B3C4D" and entry["uuid"] == A and "seat" not in json.dumps(entry),
      "forkchars.decl with the seatless extra: no seat anywhere")
check(forkchars.decl({"uuid": A, "name": "Vlad"}, "data/player/player_test13.def") ==
      {"def": "data/player/player_test13.def", "uuid": A, "name": "Vlad", "hidden": False},
      "forkchars.decl without it: as before (the seat route)")

# ---- references (T-8)
im = cm.images_of([{"uuid": A, "template": "simon"}])
bu = cm.bases_by_uuid(im, cm.assign_bases(im))
check(cm.resolve_ref("base", A, bu, plus=0x10) == (0x85700010, None), "base: the image's slot base + plus")
check(cm.resolve_ref("bit", A, bu) == (0, identity.parse(A)), "bit: goes through equips")
raises(lambda: cm.resolve_ref("id", A, bu), "id is refused", "game API")
raises(lambda: cm.resolve_ref("index", A, bu), "index is refused", "game API")
raises(lambda: cm.resolve_ref("base", B, bu), "base of a character with no image", "no module image")
bany = cm.bases_by_uuid(im, {k: cm.ANY for k in im})
raises(lambda: cm.resolve_ref("base", A, bany), "base of an ANY image is refused", "each time")
check(cm.resolve_ref("bit", A, bany) == (0, identity.parse(A)), "bit still works for an ANY image")

# ---- which characters are on (T-1): no seats, no per-mod limit
M1, M2, M3 = "aaaaaaaa-0000-4000-8000-000000000001", "bbbbbbbb-0000-4000-8000-000000000002", \
    "cccccccc-0000-4000-8000-000000000003"
w = [(M1, "five", [{"uuid": u, "name": "c", "seat": 13, "pin": 12} for u in many[:5]]),
     (M2, "fifteen", [{"uuid": u, "name": ""} for u in many[5:]])]
own, err = cm.enable(w)
check(len(own) == 20 and not err and own[identity.parse(many[0])] == M1, "20 characters on, 5 and 15 in one mod each")
own, err = cm.enable(w + [(M3, "clash", [{"uuid": C, "name": "Twin"}]), (M1.replace("a", "d"), "a", [{"uuid": A}])])
check(set(err) == {M3} and "name tag 1A2B3C4D" in err[M3] and identity.parse(A) in own,
      "tag clash: the later mod is refused whole (%s)" % err.get(M3))
own, err = cm.enable([(M1, "x", [{"uuid": A}]), (M2, "y", [{"uuid": A}, {"uuid": B}])])
check(list(err) == [M2] and identity.parse(B) not in own, "a character two mods have: the second mod is refused")
own, err = cm.enable([(M1, "x", [{"uuid": A}, {"uuid": C}])])
check(list(err) == [M1] and not own, "a mod whose two characters share a tag is refused")

# ---- the old seat map (T-1)
with tempfile.TemporaryDirectory() as td:
    cat = os.path.join(td, "identity.json")
    with open(cat, "w", encoding="utf-8") as f:
        json.dump({"numbers": {"character": {A: 13, B: 12, "x": 14, C: 99}}}, f)
    seats = cm.legacy_seats_from_catalog(cat)
    check(seats == {identity.parse(A): 13, identity.parse(B): 12}, "legacy seats from identity.json")
    exe = os.path.join(td, "game", "game.exe")
    check(cm.write_legacy_seats(exe, seats), "legacy_seats.json written")
    with open(cm.legacy_seats_path(exe), encoding="utf-8") as f:
        v = json.load(f)
    check(v == {"version": 1, "seats": {identity.parse(B): 12, identity.parse(A): 13}}, "its contents")
    check(not cm.write_legacy_seats(exe, {identity.parse(A): 14}), "written once (an existing one is kept)")
    check(not cm.write_legacy_seats(os.path.join(td, "g2", "game.exe"), {}), "nothing for an empty map")

print("\n%d failure(s)" % len(FAILS))
sys.exit(1 if FAILS else 0)
