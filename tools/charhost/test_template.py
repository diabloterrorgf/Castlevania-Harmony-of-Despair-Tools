"""Character host templates (tools/charhost/template.py, piece H2 of CHARACTER_HOST_DESIGN.md §12).

  .venv/Scripts/python.exe -I tools/charhost/test_template.py
Always: the shipped templates load (schema); every schema rule refuses a broken copy; the per-seat patches for seats
12-15 (fixed length, the stock bytes, the seat's id and names); the catalogue export; the fingerprint (the engine's
code_sig: FNV-1a 64 with lis/addis immediates masked). With the development checkout's files (skipped cleanly
without them): Simon's module file and def against the template, every function's length against the recomp's
function list, the template in a seat-13 clone (rebased by xexclone.official_clone, then the seat patches), and
code_sig against a signature the engine already checks (enemyclone.TURN's DLL_FuSimon).
"""
import copy
import json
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

FAILS = []
GEN = os.path.join(REPO, "recomps", "wrexxial", "HarmonyRecomp", "generated")


def check(ok, what):
    print("%s  %s" % ("ok  " if ok else "FAIL", what))
    if not ok:
        FAILS.append(what)


def raises(fn, what, text=""):
    try:
        fn()
    except T.TemplateError as e:
        check(text in str(e), "%s (%s)" % (what, str(e)[:150]))
        return
    check(False, "%s (no error)" % what)


def refused(t, mutate, text, what):
    """A copy of t changed by mutate(copy) must fail validate() with a problem containing text."""
    c = copy.deepcopy(t)
    mutate(c)
    errs = T.validate(c)
    hit = [e for e in errs if text in e]
    check(bool(hit), "refused: %s (%s)" % (what, hit[0] if hit else "got: %s" % ("; ".join(errs) or "valid")))


def hook(t, name):
    return next(h for h in t["hooks"] if h["name"] == name)


def loading():
    check("simon" in T.names(), "simon is a shipped template")
    t = T.load("simon")
    check(T.validate(t) == [], "simon.json passes the schema")
    check(t["base"] == "host:simon", "its catalogue base is host:simon")
    check(T.slot_ids(t) == [37] + list(range(38, 53)) and len(T.slot_ids(t)) >= T.K_MIN,
          "16 script-state slots in declaration order: 37, then 38-52 (CH-3: K >= 8)")
    check(t["states"]["idle"] == 1, "the fallback (CH-2) leaves script states for state 1")
    raises(lambda: T.load("Simon"), "a template name is lower-case", "not a template name")
    raises(lambda: T.load("../simon"), "no paths as names", "not a template name")
    raises(lambda: T.load("nosuchhost"), "nosuchhost isn't written (no template)", "no character host template")
    with open(os.path.join(T.TEMPLATES, "simon.json"), "rb") as f:
        raw = f.read()
    check(b"\r\n" not in raw, "simon.json has LF line endings")
    return t


def schema(t):
    def put(path, value):
        def f(c):
            o = c
            for k in path[:-1]:
                o = o[k]
            o[path[-1]] = value
        return f

    def delete(path):
        def f(c):
            o = c
            for k in path[:-1]:
                o = o[k]
            del o[path[-1]]
        return f

    refused(t, put(["schema"], "hod-charhost-template/2"), "schema", "another schema version")
    refused(t, put(["base"], "host:soma"), "base", "a base that isn't host:<template>")
    refused(t, put(["surprise"], 1), "unknown keys surprise", "an unknown top-level key")
    refused(t, delete(["events"]), "missing events", "a missing top-level key")
    refused(t, put(["module", "sha256"], "ABC"), "module sha256", "a malformed module sha")
    refused(t, put(["module", "image_base"], "0x835A8000"), "multiple of 0x10000", "an image base off a 64 KB step")
    refused(t, put(["module", "code_size"], "0x80000"), "code range runs past", "code past the image")
    refused(t, put(["states", "slots"], [37, 38, 39, 40, 41, 42, 43]), "at least 8", "fewer than 8 slots")
    refused(t, put(["states", "slots"], [37, 38, 38, 39, 40, 41, 42, 43, 44]), "listed twice", "a slot listed twice")
    refused(t, put(["states", "slots"], T.slot_ids(t) + [54]), "not a valid state id", "slot 54 (setState refuses it)")
    refused(t, lambda c: c["states"]["slot_object"]["states"].remove(45), "neither a native state object",
            "a slot without a state object")
    refused(t, lambda c: c["states"]["slot_object"]["states"].append(37), "has a native state object",
            "an engine-made object over a native one")
    refused(t, put(["states", "slot_object", "words", "6"], "ctrl"), "not a word", "a misaligned slot object word")
    refused(t, put(["states", "valid"], [0, 53]), "states valid", "state 0 as valid")
    refused(t, put(["states", "exit_by_engine"], False), "exit_by_engine", "exit left to the game")
    refused(t, put(["states", "idle"], 2), "states idle", "an idle state not in states.native")
    refused(t, lambda c: hook(c, "script_states").update(direct_calls=1), "direct_calls",
            "a state_replace on a directly called function")
    refused(t, lambda c: hook(c, "script_states").update(context_current=False), "context_current",
            "a state_replace without context_current")
    refused(t, lambda c: hook(c, "script_states")["functions"]["enter"].update(sig="0x1234"), "sig",
            "a malformed fingerprint")
    refused(t, lambda c: hook(c, "script_states")["functions"]["enter"].update(rva="0x8"), "outside the module's code",
            "a function outside the code range")
    refused(t, lambda c: hook(c, "script_states")["functions"]["update"].update(words=3), "differs from states.native",
            "a state_replace that disagrees with states.native")
    refused(t, lambda c: hook(c, "script_states").update(serves=[37, 60]), "serves", "serving a state that isn't a slot")
    refused(t, lambda c: hook(c, "enter_17").update(states=[17, 18]), "share one enter",
            "a state hook over states with different enter functions")
    refused(t, lambda c: hook(c, "motions").update(rva="0x7FF00"), "outside the image", "a table past the image")
    refused(t, lambda c: hook(c, "voice_cue").update(answers={}), "answers", "a slot without answers")
    refused(t, lambda c: hook(c, "voice_cue").update(entry=300), "past the vtable", "a slot past the vtable's entries")
    refused(t, put(["patches", 0, "entries"], [143, 400]), "entries", "an id entry past the vtable")
    refused(t, put(["patches", 0, "entries"], []), "entries", "an id patch without entries")
    refused(t, lambda c: hook(c, "voice_cue").pop("answerable"), "answerable", "a hook without its answerable flag")
    refused(t, lambda c: hook(c, "motions").update(answerable=True), "never answered", "an answerable table")
    refused(t, lambda c: c["states"]["slot_object"].update(vtable_rva="0x3570"), "another vtable",
            "slot objects on a vtable the slot replacement doesn't serve")
    refused(t, put(["module"], []), "module: not an object", "a module that isn't an object")
    refused(t, lambda c: hook(c, "motions").update(count="abc"), "count", "a table count that isn't a number")
    refused(t, lambda c: hook(c, "motions").update(entry_size=0), "entry_size", "a zero-size table entry")
    refused(t, lambda c: hook(c, "motions").update(player_copy="zz"), "player_copy", "a bad per-player copy offset")
    refused(t, lambda c: hook(c, "motions").update(copied_by_entry=99999), "copied_by_entry", "a copy entry past the vtable")
    refused(t, lambda c: hook(c, "motions").update(player_copy=None), "names its per-player copy",
            "a writable table without its copy")
    refused(t, lambda c: hook(c, "martial_query").update(vtable_rva="0x2DB0"), "module.vtable_rva",
            "a command on another vtable")
    refused(t, lambda c: hook(c, "voice_cue").update(vtable_rva="0x7FFFFFF"), "module.vtable_rva",
            "a slot on a vtable past the image")
    refused(t, put(["patches", 2, "name"], "body_sprite"), "unique patch name", "two patches with one name")
    refused(t, lambda c: c["patches"].append(copy.deepcopy(c["patches"][1]) | {"name": "again"}), "overlaps",
            "two patches on the same bytes")
    refused(t, put(["patches", 1, "rva"], "0x12000"), "outside it", "a string patch inside the code")
    refused(t, lambda c: hook(c, "motions").update(rva="zz"), "not a number", "a table rva that isn't a number")
    refused(t, put(["states", "slot_object", "alloc_word_rva"], None), "not a number", "an allocator word that isn't one")
    refused(t, put(["patches", 1, "rva"], "0x1CA4h"), "not a number", "a patch rva that isn't a number")
    refused(t, lambda c: hook(c, "motions").update(rva="0x11150"), "in the code", "a writable table over code")
    refused(t, lambda c: hook(c, "motions").update(rva="0x1C68"), "overlaps patch damage_cue", "a table over a patch")
    refused(t, put(["patches", 0, "rva"], "0x116C8"), "inside the fingerprinted", "the id patch inside a hooked function")
    refused(t, lambda c: c["states"]["native"].__setitem__("0x35", c["states"]["native"].pop("53")), "not a valid state id",
            "a state key not in canonical decimal")
    refused(t, lambda c: hook(c, "script_states")["serves"].append(40), "listed twice", "a slot served twice")
    refused(t, put(["move", "air_jumps_max", "reset_states"], [17, 44]), "native states", "a counter on a non-native state")
    refused(t, put(["native_off", 1, "also_stops"], [99]), "also_stops", "also_stops naming no native state")
    refused(t, lambda c: c["hooks"].append(copy.deepcopy(c["hooks"][0])), "listed twice", "two hooks with one name")
    refused(t, lambda c: c["hooks"].append({"name": "x", "kind": "patch", "tag": "code", "side_effects": []}),
            "kind", "an unknown hook kind")
    refused(t, delete(["fields", "in_water"]), "in_water is neither", "a spec v0.23 D read-only field missing")
    refused(t, put(["fields", "state", "access"], "owner_write"), "read-only in spec", "state made writable")
    refused(t, lambda c: c["fields"]["walk_base"].pop("range"), "range", "an owner-writable field without a range")
    refused(t, put(["fields", "walk_base", "default"], 999.0), "outside its range", "a default outside the range")
    refused(t, lambda c: c["fields"]["air_mode"].pop("check"), "names its owed check", "an inferred field without a check")
    refused(t, put(["fields", "state", "object"], "nowhere"), "unknown object", "a field on an unknown object")
    refused(t, put(["fields", "state", "type"], "f64"), "type", "an unknown field type")
    refused(t, put(["objects", "ctrl", "from"], "body"), "loops", "a pointer chain that loops")
    refused(t, put(["absent", "frame"], ""), "give the reason", "an absent field without a reason")
    refused(t, delete(["move", "gravity_scale"]), "move.gravity_scale is missing", "a spec movement field missing")
    refused(t, put(["move", "walk_speed", "range"], [0.25, 5.0]), "leaves field walk_base", "a scale past its field's range")
    refused(t, put(["move", "walk_speed", "range"], [1.5, 3.0]), "range", "a scale range without the native 1")
    refused(t, put(["move", "walk_speed", "field"], "state"), "owner-writable", "a scale on a read-only field")
    refused(t, put(["move", "air_jumps_max", "range"], [2, 3]), "range", "an air jump range without the native count")
    refused(t, put(["move", "air_jumps_max", "used_field"], "walk_base"), "used_field", "the counter on a writable field")
    refused(t, put(["patches", 1, "value"], "data/opd/player/chost{seat}/p_body_with_a_long_name.opd"), "don't fit",
            "a per-seat sprite path too long for its room")
    refused(t, put(["patches", 4, "value"], "VX_CHOST{seat}_DAM"), "don't fit", "a per-seat cue name too long")
    refused(t, put(["patches", 2, "value"], "\\data\\sound\\VX_CH13"), "{seat}", "a patch value that isn't per seat")
    refused(t, put(["patches", 0, "stock"], "3860000c4e800020"), "another id", "an id function answering another id")
    refused(t, put(["patches", 0, "stock"], "386000aa4e800021"), "not li r3", "an id function that isn't li; blr")
    refused(t, put(["def", "fields", "model_folder", "clone"], "chost{seat}/p_body_long"), "doesn't fit",
            "a def folder too long for its field")
    refused(t, put(["def", "fields", "hp", "offset"], "0x21"), "overlap", "two def fields overlapping")
    refused(t, put(["def", "fields", "hp", "type"], "f32"), "type", "a def type recipes can't write")
    refused(t, put(["def", "fields", "hp", "stock"], 70000), "fits", "a def stock value too big for its type")
    refused(t, put(["native_off", 3, "redirect_state"], {"from": 53, "to": 44}), "redirect_state",
            "a redirect to a state without native code")
    refused(t, put(["native_off", 3, "hook"], "nothing"), "isn't in hooks", "a native_off group naming no hook")
    refused(t, lambda c: c["native_off"].append(copy.deepcopy(c["native_off"][0])), "listed twice", "a group twice")
    refused(t, put(["events", "land", "hooks"], ["enter_99"]), "isn't in hooks", "an event on an unknown hook")
    refused(t, lambda c: c["events"]["hurt_react"].update(supported=False), "gives why",
            "an unsupported event without a reason")
    check(T.load("simon")["events"]["hurt_react"]["supported"], "host:simon's hurt_react is supported (spec v0.44)")
    refused(t, delete(["events", "land"]), "land is missing", "a spec v0.23 E event missing")
    refused(t, delete(["checks", "C5"]), "C5 is named but not described", "an owed check named but not written")
    refused(t, put(["checks", "C5"], {"do": "x"}), "needs, do, expect", "an owed check without its expectation")


def patches(t):
    for seat in T.SEATS:
        ps = T.seat_patches(t, seat)
        ok = all(len(p["stock"]) == len(p["new"]) for p in ps)
        byname = {p["name"]: p for p in ps}
        idp = byname["id"]
        ok = ok and idp["new"] == struct.pack(">II", 0x38600000 | seat, 0x4E800020) and idp["stock"].hex() == "3860000a4e800020"
        names = T.seat_names(t, seat)
        ok = ok and names == {"body_sprite": "data/opd/player/chost%d/p_ch%d.opd" % (seat, seat),
                              "voice_bank_en": "\\data\\sound\\VX_CH%d" % seat,
                              "voice_bank_ja": "\\data\\sound\\VXJ_CH%d" % seat,
                              "damage_cue": "VX_CH%d_DAM" % seat}
        ok = ok and all(byname[n]["new"].rstrip(b"\0").decode() == v and byname[n]["new"].endswith(b"\0")
                        for n, v in names.items())
        check(ok, "seat %d: fixed-length patches (id li r3,%d; per-seat body, banks, damage cue, NUL-ended)" % (seat, seat))
    try:
        T.seat_patches(t, 16)
        check(False, "seat 16 refused (no error)")
    except T.TemplateError as e:
        check("not a character seat" in str(e), "seat 16 refused (%s)" % e)
    cat = T.catalogue(t)
    ss = next(h for h in cat["hooks"] if h["name"] == "script_states")
    check(cat["base"] == "host:simon" and cat["image_base"] == 0x835A0000 and ss["functions"]["enter"]["rva"] == 0x116C8
          and isinstance(ss["functions"]["enter"]["sig"], str) and cat["fields"]["state"]["offset"] == 572
          and cat["objects"]["ctrl"]["at"] == 0x924 and json.loads(json.dumps(cat)) == cat
          and cat["native_off"][0]["suppress_pressed"] == 0x80 and cat["states"]["slot_object"]["alloc_word_rva"] == 0x31330
          and cat["states"]["slot_object"]["vtable_rva"] == 0x2DB0
          and not [s for s in re.findall(r'"(0x[0-9A-Fa-f]+)"', json.dumps(cat)) if len(s) != 18],
          "the catalogue export: base host:simon, rvas and offsets as numbers, signatures as hex text, JSON-clean")
    rows = T.def_rows(t)
    check(rows[0][:2] == ("record_count", 0) and ("module_name", 0x6C, "ascii:16", "Simon", "Test{seat}") in rows,
          "def rows by offset, in recipes' def-clone terms (module name -> Test<seat>)")


def fingerprints():
    code = struct.pack(">IIII", 0x3D60835A, 0x396B1CA4, 0x3C80FFFF, 0x4E800020)   # lis r11; addi; lis r4; blr
    moved = struct.pack(">IIII", 0x3D608570, 0x396B1CA4, 0x3C80FFFF, 0x4E800020)
    other = struct.pack(">IIII", 0x3D60835A, 0x396B1CA8, 0x3C80FFFF, 0x4E800020)
    h = 0xCBF29CE484222325
    for b in struct.pack(">IIII", 0x3D600000, 0x396B1CA4, 0x3C800000, 0x4E800020):
        h = ((h ^ b) * 1099511628211) & 0xFFFFFFFFFFFFFFFF
    check(T.code_sig(code, 0, 4) == h, "code_sig: FNV-1a 64 over big-endian words, lis/addis immediates zeroed")
    check(T.code_sig(code, 0, 4) == T.code_sig(moved, 0, 4) != T.code_sig(other, 0, 4),
          "code_sig: a rebased lis keeps the fingerprint, any other change doesn't")
    turn = os.path.join(GEN, "dll_fusimon", "harmonyrecomp_init.h")
    src = None
    dlc = os.path.join(REPO, "recomps", "wrexxial", "HarmonyRecomp", "assets", "dlc")
    for d in sorted(os.listdir(dlc)) if os.path.isdir(dlc) else []:
        p = os.path.join(dlc, d, "dll", "enemy", "DLL_FuSimon.dll")
        if os.path.isfile(p):
            src = p
    try:
        from hodlib import enemyclone
        have = src and os.path.isfile(turn) and os.path.isfile(enemyclone.HODXEX) and "DLL_FuSimon" in enemyclone.TURN
    except ImportError:
        have = False
    if not have:
        print("skip  code_sig against the engine's TURN signature (no DLL_FuSimon, generated headers or hodxex.exe)")
        return
    base = int(re.search(r"REX_IMAGE_BASE (0x[0-9A-F]+)", open(turn).read()).group(1), 16)
    a, _kind, words, sig = enemyclone.TURN["DLL_FuSimon"][:4]
    with open(src, "rb") as f:
        img = T.unpack(f.read())
    check(T.code_sig(img, a - base, words) == sig,
          "code_sig gives the signature the engine already checks (enemyclone.TURN DLL_FuSimon 0x%016X)" % sig)


def real_module(t):
    path = T.default_module(t)
    if not path:
        print("skip  Simon's module file (no recomps/wrexxial assets with DLC 15)")
        return
    from hodlib import enemyclone, playermodule as pm, xexclone
    if not os.path.isfile(enemyclone.HODXEX):
        print("skip  Simon's module image (no tools/bin/hodxex.exe)")
        return
    with open(path, "rb") as f:
        src = f.read()
    errs = T.check_module(t, src)
    check(errs == [], "dllSimon.dll: sha, image sha, every vtable word, stock byte and fingerprint (%s)"
          % ("; ".join(errs[:3]) or "all hold"))
    dpath = os.path.join(os.path.dirname(path), "player_simon.def")
    with open(dpath, "rb") as f:
        derrs = T.check_def(t, f.read())
    check(derrs == [], "player_simon.def: sha, size and every field's stock value (%s)" % ("; ".join(derrs[:3]) or "all hold"))
    image = T.unpack(src)
    bad = bytearray(image)
    bad[0x116C8 + 8] ^= 0x01
    check(any("state 37 enter" in e for e in T.check_image(t, bytes(bad))), "a changed byte in state 37's enter is caught")
    sc = pm.seat_constants(13)
    out, _rep = xexclone.official_clone(src, sc["image_base"], sc["pe_name"], name="dllSimon.dll")
    pe = struct.unpack_from(">I", out, 8)[0]
    clone = bytearray(out[pe:pe + len(image)])
    errs = T.check_image(t, bytes(clone), image_base=sc["image_base"])
    check(errs == [], "a seat-13 clone (0x%08X): every fingerprint and moved vtable word holds (%s)"
          % (sc["image_base"], "; ".join(errs[:3]) or "all hold"))
    for p in T.seat_patches(t, 13):
        clone[p["rva"]:p["rva"] + len(p["new"])] = p["new"]
    errs = T.check_image(t, bytes(clone), image_base=sc["image_base"], seat=13)
    check(errs == [], "and with seat 13's patches made (%s)" % ("; ".join(errs[:3]) or "all hold"))
    x2, a, was = pm.patch_id(out, 13, vtable_rva=pm.find_id_vtable(out, sc["image_base"]))
    idp = next(p for p in t["patches"] if p["name"] == "id")
    check(a == sc["image_base"] + T.num(idp["rva"]) and was == t["module"]["character_id"],
          "playermodule.patch_id finds the template's id function (rva %s, id %d)" % (idp["rva"], was))
    check(any("stock bytes differ" in e for e in T.check_image(t, bytes(clone), image_base=sc["image_base"])),
          "a patched clone checked as stock reports the patched strings")


def package_drive():
    """Every template's seat-14 host answers 1 at ctrl vtable entry 147: the exe (824481B0, 82448330, 824537B8) then
    puts the player's package drive in front of the body sprite and voice bank paths. 0 opens them from D: / game:, so
    a host whose files are in its package never finds its body (Soma's stock 0, seat-14 run 2026-12-01)."""
    from hodlib import enemyclone
    if not os.path.isfile(enemyclone.HODXEX):
        print("skip  entry 147 in every template's image (no tools/bin/hodxex.exe)")
        return
    for name in T.names():
        t = T.load(name)
        path = T.default_module(t)
        if not path:
            print("skip  entry 147 in %s's image (no module file)" % name)
            continue
        with open(path, "rb") as f:
            image = bytearray(T.unpack(f.read()))
        base = T.num(t["module"]["image_base"])
        for p in T.seat_patches(t, 14, base):
            image[p["rva"]:p["rva"] + len(p["new"])] = p["new"]
        at = struct.unpack_from(">I", image, T.num(t["module"]["vtable_rva"]) + 4 * 147)[0] - base
        words = bytes(image[at:at + 8]).hex() if 0 <= at < len(image) - 8 else "outside the image"
        check(words == "386000014e800020", "%s at seat 14: entry 147 -> rva 0x%X, %s (li r3,1; blr: files from the "
                                           "package)" % (name, at, words))


def function_list(t):
    init = os.path.join(GEN, "dllsimon", "harmonyrecomp_init.cpp")
    cpp = os.path.join(GEN, "dllsimon", "harmonyrecomp_recomp.0.cpp")
    if not (os.path.isfile(init) and os.path.isfile(cpp)):
        print("skip  the recomp's function list (no generated/dllsimon)")
        return
    base = T.num(t["module"]["image_base"])
    starts = sorted(int(a, 16) - base for a in re.findall(r"\{ 0x([0-9A-F]{8}), sub_", open(init).read()))
    end = T.num(t["module"]["code_rva"]) + T.num(t["module"]["code_size"])
    nxt = dict(zip(starts, starts[1:] + [end]))
    wrong = [(w, f) for w, f in T._funcs(t) if (nxt.get(T.num(f["rva"])) or 0) - T.num(f["rva"]) != 4 * f["words"]]
    check(not wrong, "every function reference starts a recompiled function and spans to the next one (%s)"
          % (", ".join(w for w, _ in wrong[:3]) or "%d references" % len(T._funcs(t))))
    text = open(cpp).read()
    direct = [h["name"] for h in t["hooks"] if h["kind"] in ("state_replace", "command")
              for f in ([h["function"]] if h["kind"] == "command" else h["functions"].values())
              if "sub_%08X(ctx, base);" % (base + T.num(f["rva"])) in text]
    check(not direct, "no direct calls into a replaced or answered function (%s)" % (", ".join(direct) or "none"))


if __name__ == "__main__":
    tt = loading()
    schema(tt)
    patches(tt)
    fingerprints()
    real_module(tt)
    package_drive()
    function_list(tt)
    print("\n%s" % ("all passed" if not FAILS else "%d FAILED" % len(FAILS)))
    sys.exit(1 if FAILS else 0)
