"""Soma's character host template and build (tools/charhost/templates/soma.json; H2 + H3 for Soma, piece H8 of
docs/research/CHARACTER_HOST_DESIGN.md §12, from docs/research/charhost/SOMA_TEMPLATE_RE.md).

  .venv/Scripts/python.exe -I tools/charhost/test_soma.py
Always: soma.json passes the schema; the new schema rules (id_stub, string_prefix, clear_bits and required groups, a
cut def, data/player_dll paths) refuse broken copies; the per-seat patches for seats 12-15 (the private id stub and
its two vtable words, the 31-character body sprite, the full 19-character bank, the 78 voice cue prefixes); the
guardian group always off in a mod's host entry; playermodule.patch_id refuses a shared id function (a made-up
module). With the development checkout's base-game files (skipped cleanly without them): dllSoma.dll and
player_default.def against the template, the seat clones 12-15 (build.clone: the stub answers the seat, the shared
`li r3,1` and its 32 other users unchanged), patch_id refusing the plain clone's shared stub, an id_function template
over the shared stub refused, and the def-clone from host soma (one 340-byte record, count 1).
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

FAILS = []
SHARED = 0x1CC10
STUB = 0x21468
VT = 0x2E50


def check(ok, what):
    print("%s  %s" % ("ok  " if ok else "FAIL", what))
    if not ok:
        FAILS.append(what)


def raises(fn, what, text, exc):
    try:
        fn()
    except exc as e:
        check(text in str(e), "%s (%s)" % (what, str(e)[:160]))
        return
    check(False, "%s (no error)" % what)


def refused(t, mutate, text, what):
    c = copy.deepcopy(t)
    mutate(c)
    errs = T.validate(c)
    hit = [e for e in errs if text in e]
    check(bool(hit), "refused: %s (%s)" % (what, hit[0] if hit else "got: %s" % ("; ".join(errs) or "valid")))


def patch(t, name):
    return next(p for p in t["patches"] if p["name"] == name)


def schema(t):
    check("soma" in T.names() and T.validate(t) == [], "soma is a shipped template and passes the schema")
    check(t["module"]["path"] == "data/player_dll/dllSoma.dll" and t["base"] == "host:soma",
          "its module is the base game's data/player_dll/dllSoma.dll")
    check(T.slot_ids(t) == list(range(40, 53)), "13 script-state slots, 40-52 (37-39 are Soma's own, 29 TryHurt's)")
    refused(t, lambda c: c["module"].update(path="data/enemy/dllSoma.dll"), "module path", "a module outside data/player(_dll)")
    refused(t, lambda c: patch(c, "id").update(stock="386000014e800020"), "are zero", "an id stub over bytes in use")
    refused(t, lambda c: patch(c, "id").update(rva="0x2000"), "lies in the code", "an id stub outside the code")
    refused(t, lambda c: patch(c, "id").update(shared_rva="0x21468"), "overlap the shared", "a stub over the shared function")
    refused(t, lambda c: patch(c, "id").update(shared_stock="386000024e800020"), "another id", "a shared stub of another id")
    refused(t, lambda c: c["patches"].append(dict(patch(c, "id"), name="id2", rva="0x26FE8")), "exactly one",
            "two id patches")
    refused(t, lambda c: patch(c, "body_sprite").update(value="data/opd/player/chost{seat}/p_body.opd"),
            "don't fit 32", "Simon's 34-character body name in Soma's 31")
    refused(t, lambda c: patch(c, "voice_bank_en").update(value="\\data\\sound\\VX_CHS{seat}"), "don't fit 20",
            "a bank name past the full 19")
    refused(t, lambda c: patch(c, "voice_cues").update(value="VX_CH{seat}_"), "not as long", "a cue prefix of another length")
    refused(t, lambda c: patch(c, "voice_cues")["rvas"].append("0x1CB8"), "each once", "a cue string listed twice")
    refused(t, lambda c: patch(c, "voice_cues")["rvas"].insert(1, "0x1CBB"),
            "overlaps patch voice_cues", "cue strings that overlap")
    g = lambda c: next(x for x in c["native_off"] if x["group"] == "guardian")  # noqa: E731
    refused(t, lambda c: g(c)["clear_bits"].update(when="always"), "after_init", "a clear_bits at another moment")
    refused(t, lambda c: g(c)["clear_bits"].update(bits="0x100", type="u8"), "clear_bits bits", "bits past the field")
    refused(t, lambda c: g(c).update(required=""), "required", "a required group without its reason")
    refused(t, lambda c: g(c).pop("required"), "free_in_openhod", "free in OpenHoD, but not required elsewhere")
    refused(t, lambda c: g(c).update(free_in_openhod=False), "free_in_openhod", "free_in_openhod: false")
    refused(t, lambda c: c["def"]["fields"].pop("record_count"), "record_count", "a cut def without its count field")
    refused(t, lambda c: c["def"]["fields"]["collection_49"].update(offset="0x158"), "runs past the record",
            "a def field past the cut")


def patches(t):
    for seat in T.SEATS:
        base = 0x85000000 + 0x10000 * seat   # (any base: the vtable words follow it)
        ps = {p["name"]: p for p in T.seat_patches(t, seat, base)}
        ok = all(len(p["stock"]) == len(p["new"]) for p in ps.values())
        ok = ok and ps["id"]["rva"] == STUB and ps["id"]["stock"] == bytes(8) \
            and ps["id"]["new"] == struct.pack(">II", 0x38600000 | seat, 0x4E800020)
        ok = ok and [ps["id_entry_%d" % e]["rva"] for e in (143, 144)] == [0x308C, 0x3090] and all(
            ps["id_entry_%d" % e]["stock"] == struct.pack(">I", base + SHARED)
            and ps["id_entry_%d" % e]["new"] == struct.pack(">I", base + STUB) for e in (143, 144))
        cues = [p for n, p in ps.items() if n.startswith("voice_cues_")]
        ok = ok and len(cues) == 78 and all(p["stock"] == b"VX_SOM_" and p["new"] == b"VX_C%d_" % seat for p in cues)
        ok = ok and SHARED not in {p["rva"] for p in ps.values()}
        names = T.seat_names(t, seat)
        ok = ok and names == {"body_sprite": "data/opd/player/ch%d/p_ch%d.opd" % (seat, seat),
                              "voice_bank_en": "\\data\\sound\\VX_CH%d" % seat,
                              "voice_bank_ja": "\\data\\sound\\VXJ_CH%d" % seat}
        ok = ok and len(names["body_sprite"]) == 31 and len(names["voice_bank_en"]) == 19
        ok = ok and T.seat_prefixes(t, seat) == {"voice_cues": "VX_C%d_" % seat}
        check(ok, "seat %d: the private stub li r3,%d at rva 0x21468, entries 143/144 -> it (not the shared 0x1CC10), "
                  "78 cue prefixes VX_C%d_, the 31-char body and 19-char bank" % (seat, seat, seat))
    check(T.id_address_rva(t) == STUB and T.id_address_rva(T.load("simon")) == 0x11150,
          "the id's rva in a host clone: Soma's stub, Simon's own function")
    rows = {r[0]: r for r in T.def_rows(t)}
    check(rows["model_folder"][4] == "ch{seat}/p_ch{seat}" and len(rows) == 70 and rows["collection_count"][3] == 50,
          "def rows: record 0's fields with its 50 collection ids, the model folder the body's path (ch<seat>/p_ch<seat>)")
    for seat in T.SEATS:
        base = 0x85000000 + 0x10000 * seat
        pf = [p for p in T.seat_patches(t, seat, base) if p["name"] == "package_files"]
        check(len(pf) == 1 and pf[0]["rva"] == VT + 4 * 147 == 0x309C
              and pf[0]["stock"] == struct.pack(">I", base + 0x1B468) and pf[0]["new"] == struct.pack(">I", base + SHARED),
              "seat %d: entry 147 (files from the package) moves from li r3,0 at +0x1B468 to the shared li r3,1" % seat)


def package_files_schema(t):
    refused(t, lambda c: patch(c, "package_files").update(entry=288), "vtable entries", "an entry past the vtable")
    refused(t, lambda c: patch(c, "package_files").update(entry=143), "overlaps patch", "an entry the id stub moves")
    refused(t, lambda c: patch(c, "package_files").update(new_rva="0x2000"), "inside the code", "a target outside the code")
    refused(t, lambda c: patch(c, "package_files").update(new_rva="0x1CC12"), "inside the code", "an unaligned target")
    refused(t, lambda c: patch(c, "package_files").update(new_code="7c0802a64e800020"), "not li r3", "a target that isn't li r3,n; blr")
    refused(t, lambda c: patch(c, "package_files").update(new_rva="0x1B468"), "same as stock_rva", "the stock target again")
    refused(t, lambda c: patch(c, "package_files").pop("used_by"), "used_by", "no reader named")


def required_groups():
    from hodlib import behaviourmod
    t = T.load("soma")
    def off(**more):
        return behaviourmod._host(dict({"character": "x", "host": "soma", "scripts": ["s"], "native_off": ["bullet"]}, **more),
                                  "ninja", ["s"], [], [])["native_off"]
    magnes = {"mechanics": [{"from": "shanoa", "group": "magnes"}],
              "borrow": [{"name": "a", "from": "shanoa", "state": 37, "remap": {"38": "b"}}, {"name": "b", "from": "shanoa", "state": 38, "remap": {"37": "a"}}]}
    try:
        r = [off(), off(native_off=["guardian"]), off(**magnes)]
    except Exception as e:  # noqa: BLE001
        check(False, "a soma host entry parses (%s)" % e)
        return
    check(r == [["bullet"], ["guardian"], ["bullet", "guardian"]], "guardians: on unless the mod turns them off or gives RB to a "
          "mechanic of another character (%r)" % (r,))
    sys.path.insert(0, os.path.join(TOOLS, "hodproxy"))
    import gen_charhost
    rows = [ln.strip() for ln in gen_charhost.render().split("\n") if ln.strip().startswith('{"guardian", 3,')]
    check([g["group"] for g in t["native_off"] if g.get("required")] == ["guardian"] and rows == ['{"guardian", 3, 0x80, 528, 0, 0, 0, 2},'],
          "the engine's table: always off outside OpenHoD only (%r)" % rows)


def older_builder_mod():
    """A mod of format 1 (the Character Builder's until 0.10.0) with a move on RB: its guardians stay off."""
    from charhost import make_test_character as MT
    from hodlib import hodmod
    got = {}
    stand = ["files/packages/test13/" + d for d in MT.MODS["soma"]["stand_ins"].values()]
    for what, moves in (("rb", [{"id": "uppercut", "trigger": "rb"}]), ("up-x", [{"id": "uppercut", "trigger": "up-x"}]), ("bad", 5), (None, None)):
        m, files = MT.manifest(template="soma")
        if what:
            m["charparts"] = {"moves": moves}
        got[what] = [c["native_off"] for c in hodmod.parse_manifest(m, list(files) + stand)["behaviour"]["characters"].values()]
    check(got == {"rb": [["guardian"]], "up-x": [[]], "bad": [[]], None: [[]]}, "a format 1 character with a move on RB: guardians off (%r)" % got)


def fake_image():
    """A made-up flat-image module: .rdata at 0x1000 (the vtable), .text at 0x10000 (the id stub at 0x12000)."""
    img = bytearray(0x20000)
    img[0:2] = b"MZ"
    struct.pack_into("<I", img, 0x3C, 0x80)
    img[0x80:0x84] = b"PE\0\0"
    struct.pack_into("<H", img, 0x86, 2)
    struct.pack_into("<H", img, 0x94, 0xE0)
    s = 0x80 + 24 + 0xE0
    for i, (name, va, vs) in enumerate(((b".rdata", 0x1000, 0x1000), (b".text", 0x10000, 0x10000))):
        img[s + 40 * i:s + 40 * i + 8] = name.ljust(8, b"\0")
        struct.pack_into("<II", img, s + 40 * i + 8, vs, va)
    base = 0x85700000
    struct.pack_into(">II", img, 0x12000, 0x38600001, 0x4E800020)
    for e in (143, 144):
        struct.pack_into(">I", img, 0x1000 + 4 * e, base + 0x12000)
    return img, base


def guard():
    img, base = fake_image()
    a = base + 0x12000
    check(pm.image_refs(bytes(img), base, a) == [0x1000 + 4 * 143, 0x1000 + 4 * 144], "image_refs: the vtable's two words")
    struct.pack_into(">I", img, 0x1000 + 4 * 150, a)    # (another data word: a shared stub)
    struct.pack_into(">I", img, 0x1022, a)              # (unaligned: not a word)
    struct.pack_into(">I", img, 0x13000, a)             # (in the code: not data)
    check(pm.image_refs(bytes(img), base, a) == [0x1000 + 4 * 143, 0x1000 + 4 * 144, 0x1000 + 4 * 150],
          "image_refs: aligned data words only, not the code's")
    check(pm.shared_id_refs(bytes(img), base, a, 0x1000) == [], "shared_id_refs: another entry of the player vtable "
          "(Jonathan's 287, Richter's 145) doesn't make it shared")
    struct.pack_into(">I", img, 0x1000 + 4 * pm.PLAYER_VTABLE_ENTRIES, a)   # (past the player vtable: a state's)
    check(pm.shared_id_refs(bytes(img), base, a, 0x1000) == [0x1000 + 4 * pm.PLAYER_VTABLE_ENTRIES],
          "shared_id_refs: a word past the player vtable's 288 entries does")
    raises(lambda: pm.image_refs(b"XEX2" + bytes(0x100), base, a), "image_refs: not a flat image", "flat PE",
           pm.PlayerModuleError)


def reader():
    import tempfile
    from hodlib import playerhost
    d = tempfile.mkdtemp(prefix="somahost_")
    os.makedirs(os.path.join(d, "assets", "data", "player_dll"))
    with open(os.path.join(d, "assets", "data", "player_dll", "dllSoma.dll"), "wb") as f:
        f.write(b"XEX2 base-game module")
    exe = os.path.join(d, "harmonyrecomp.exe")
    rd = playerhost._host_reader(None, exe)
    check(rd("data/player_dll/dllSoma.dll") == b"XEX2 base-game module" and rd("data/player_dll/dllNobody.dll") is None
          and playerhost._host_reader(None, None)("data/player_dll/dllSoma.dll") is None,
          "the host reader takes a base-game module from the game data next to the exe (none without an exe)")
    try:
        B.template_module(T.load("soma"), rd)
        check(False, "another file at Soma's path refused (no error)")
    except B.HostBuildError as e:
        check("not the one" in str(e), "another file at Soma's path refused (%s)" % str(e)[:100])
    import shutil
    shutil.rmtree(d, ignore_errors=True)


def real(t):
    path = T.default_module(t)
    from hodlib import enemyclone, recipes, xexclone
    if not path or not os.path.isfile(enemyclone.HODXEX):
        print("skip  Soma's module file (no recomps/gamefiles assets/data/player_dll/dllSoma.dll or no hodxex.exe)")
        return
    with open(path, "rb") as f:
        src = f.read()
    errs = T.check_module(t, src)
    check(errs == [], "dllSoma.dll: sha, image sha, every vtable word, stock byte, fingerprint, the shared stub and "
                      "the unreferenced gap (%s)" % ("; ".join(errs[:3]) or "all hold"))
    dpath = os.path.join(os.path.dirname(os.path.dirname(path)), "player", "player_default.def")
    with open(dpath, "rb") as f:
        ddata = f.read()
    derrs = T.check_def(t, ddata)
    check(derrs == [], "player_default.def: sha, size and record 0's stock fields (%s)" % ("; ".join(derrs[:3]) or "all hold"))
    image = T.unpack(src)
    users = pm.image_refs(image, T.num(t["module"]["image_base"]), T.num(t["module"]["image_base"]) + SHARED)
    check(len(users) == 34 and {VT + 4 * 143, VT + 4 * 144} <= set(users),
          "the plain image: 34 data words point at the shared li r3,1 (entries 143/144 among them)")
    bad = copy.deepcopy(t)
    p = patch(bad, "id")
    bad["patches"][bad["patches"].index(p)] = {"name": "id", "kind": "id_function", "rva": "0x1CC10",
                                               "entries": [143, 144], "stock": "386000014e800020", "tag": "code"}
    check(T.validate(bad) == [] and any("is shared (" in e for e in T.check_image(bad, image)),
          "an id_function template over the shared stub passes the schema but the image check refuses it")
    for seat in T.SEATS:
        sc = pm.seat_constants(seat)
        base = sc["image_base"]
        try:
            out, rep = B.clone(t, src, seat)
        except B.HostBuildError as e:
            check(False, "seat %d's clone (%s)" % (seat, e))
            continue
        pe = struct.unpack_from(">I", out, 8)[0]
        im = out[pe:]
        ok = pm.id_function(out, base, VT) == (base + STUB, seat)
        ok = ok and im[SHARED:SHARED + 8].hex() == "386000014e800020"
        shared_users = pm.image_refs(im, base, base + SHARED)
        # (33 = the 32 other users + entry 147, files from the package; 143/144 moved to the stub)
        ok = ok and len(shared_users) == 33 and VT + 4 * 143 not in shared_users and VT + 4 * 147 in shared_users
        ok = ok and struct.unpack_from(">I", im, VT + 4 * 147)[0] == base + SHARED
        ok = ok and sorted(pm.image_refs(im, base, base + STUB)) == [VT + 4 * 143, VT + 4 * 144]
        ok = ok and all(im[T.num(r):T.num(r) + 7] == b"VX_C%d_" % seat for r in patch(t, "voice_cues")["rvas"])
        ok = ok and im[0x2180:0x21A0].rstrip(b"\0") == b"data/opd/player/ch%d/p_ch%d.opd" % (seat, seat)
        ok = ok and pm.patch_id(out, seat, base, VT)[0] == out
        ok = ok and rep["prefixes"] == {"voice_cues": "VX_C%d_" % seat}
        check(ok, "seat %d's clone (0x%08X): entries 143/144 -> the stub answering %d, the shared li r3,1 and its 32 "
                  "other users unchanged, entry 147 -> it too, names and cue prefixes in place, patch_id leaves it as it is" % (seat, base, seat))
    sc = pm.seat_constants(13)
    plain, _ = xexclone.official_clone(src, sc["image_base"], sc["pe_name"], name="dllSoma.dll")
    check(pm.find_id_vtable(plain, sc["image_base"]) == VT, "find_id_vtable finds 0x2E50 in Soma's plain clone")
    raises(lambda: pm.patch_id(plain, 13, sc["image_base"], VT), "playermodule.patch_id refuses the plain clone's shared "
           "id function (the character-slot path)", "is shared: ", pm.PlayerModuleError)
    import glob
    assets = os.path.dirname(os.path.dirname(os.path.dirname(path)))
    mods = sorted(set(glob.glob(os.path.join(assets, "data", "player_dll", "dll*.dll"))
                      + glob.glob(os.path.join(assets, "dlc", "*", "data", "player", "dll*.dll"))), key=os.path.basename)
    res = {}
    for f in mods:
        with open(f, "rb") as fh:
            x, _ = xexclone.official_clone(fh.read(), sc["image_base"], sc["pe_name"], name=os.path.basename(f))
        try:
            pm.patch_id(x, 13, sc["image_base"], pm.find_id_vtable(x, sc["image_base"]))
            res[os.path.basename(f)] = "patched"
        except pm.PlayerModuleError as e:
            res[os.path.basename(f)] = "shared" if "is shared" in str(e) else str(e)
    check(len(res) >= 2 and res.get("dllSoma.dll") == "shared" and all(v == "patched" for k, v in res.items() if k != "dllSoma.dll"),
          "the guard over every official player module here: only Soma's id is shared (%s)"
          % ", ".join("%s %s" % (k[3:-4], v) for k, v in res.items()))
    try:
        r14 = recipes._parse_def_clone({"from": {"host": "soma"}, "seat": 14, "fields": {}})
        d14 = recipes.run("def-clone", r14, lambda p: ddata if p == "data/player/player_default.def" else None)
        body14 = T.seat_names(t, 14)["body_sprite"]
        check("data/opd/player/%s.opd" % d14[0x7C:0x8C].rstrip(b"\0").decode() == body14,
              "the def-clone at seat 14: +0x7C %r plus .opd is the body sprite %s" % (d14[0x7C:0x8C].rstrip(b"\0"), body14))
        r = recipes._parse_def_clone({"from": {"host": "soma"}, "seat": 13, "fields": {"hp": 400}})
        d = recipes.run("def-clone", r, lambda p: ddata if p == "data/player/player_default.def" else None)
    except recipes.RecipeError as e:
        check(False, "the def-clone from host soma (%s)" % e)
        return
    check(len(d) == 0x158 and d[:4] == b"\0\0\0\1" and d[4:8] == struct.pack(">I", 13) and d[0x6C:0x72] == b"Test13"
          and d[0x7C:0x8C] == b"ch13/p_ch13".ljust(16, b"\0") and d[0x20:0x22] == struct.pack(">H", 400) and d[0x8C:0x158] == ddata[0x8C:0x158],
          "the def-clone from host soma: one 340-byte record (count 1), seat 13's id, module and model names, the mod's HP")


SOMA_FREE = ([194, 197, 198] + list(range(205, 214)) + list(range(216, 222)) + list(range(226, 232)) + [235] +
             list(range(241, 244)) + [250, 251] + list(range(253, 268)))


def motions(t):
    """The free motion ids (design 12h): the motions table's "free", checked in the schema and in the image."""
    check(T.free_motions(t) == SOMA_FREE and len(SOMA_FREE) == 45, "host:soma's 45 free motion ids (%s)" % T.free_motions(t))
    check(T.free_motions(T.load("simon")) == list(range(193, 236)), "host:simon's free motion ids 193-235")
    mo = lambda c: next(h for h in c["hooks"] if h["name"] == "motions")  # noqa: E731
    refused(t, lambda c: mo(c).update(free=[194, 194]), "distinct motion ids", "a free id twice")
    refused(t, lambda c: mo(c).update(free=[268]), "below count", "a free id past the table")
    refused(t, lambda c: mo(c).update(free=[]), "1 to 64", "an empty free list")
    refused(t, lambda c: mo(c).update(free=list(range(65))), "1 to 64", "65 free ids")
    refused(t, lambda c: mo(c).update(free=[True]), "distinct motion ids", "a boolean id")
    refused(t, lambda c: next(h for h in c["hooks"] if h["name"] == "hurt_reactions").update(free=[1]),
            "only the motions table", "free ids on another table")
    check(T.free_motions({"hooks": []}) == [], "a template without a motions table: no free ids")
    path = T.default_module(t)
    if not path:
        print("skip  the free ids in Soma's image (no module file)")
        return
    with open(path, "rb") as f:
        image = T.unpack(f.read())
    mrva = T.num(mo(t)["rva"])
    check(all(struct.unpack_from(">I", image, mrva + 8 * i)[0] == 0xFF for i in SOMA_FREE),
          "every free id's stock word 0 is 0xFF (no animation)")
    bad = copy.deepcopy(t)
    mo(bad)["free"] = SOMA_FREE + [2]
    check(any("free motion 2 has an animation" in e for e in T.check_image(bad, image)),
          "the image check refuses a free id with an animation (motion 2, stand)")
    used = {2, 6, 9, 12, 13, 17, 20, 21, 24, 28, 32, 34, 38, 39, 42, 45, 46, 50, 54, 65, 70, 73, 74, 133, 139, 145,
            147, 157, 161, 193, 195, 196, 204, 223, 233, 234, 236, 237, 238, 239, 240, 252}
    check(not used & set(SOMA_FREE), "no id the module writes, passes as a state argument or maps through entry 285")


if __name__ == "__main__":
    tt = T.load("soma")
    schema(tt)
    motions(tt)
    patches(tt)
    package_files_schema(tt)
    required_groups()
    older_builder_mod()
    guard()
    reader()
    real(tt)
    print("\n%s" % ("all passed" if not FAILS else "%d FAILED" % len(FAILS)))
    sys.exit(1 if FAILS else 0)
