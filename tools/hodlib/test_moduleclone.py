"""The `module-clone` step (hodlib/moduleclone.py) and enemymodule.build's extra sources and dll/shot guest paths.

  .venv/Scripts/python.exe -I tools/hodlib/test_moduleclone.py [--build]
Always: the ten modules' table (names pass the Enemy Maker's clone rule or the dll/shot shape, never an official
name, fixed slots in the clone range, renames no longer than the old strings, PE names fit), from_dana, the readers'
refusals, a fake template (a small XEX2 with the template's strings and words, its pin swapped in) cloned end to end
for a code-word and a pointer-word module, every refusal of clone_module, and enemymodule.check_extra's refusals
(build() refuses before looking for the recomp). With the player's DLC 02 and 04 in the older game's content
folder and tools/bin/hodxex.exe: each of the ten modules cloned from the real templates (strings, words, layout,
pinned result sha256), a case flip, a changed template refused. When the game is missing, a SKIPPED line says so.
With --build and the clone tools (codegen, build tree, MSVC): a real build of dllshotPWorm with an empty extra source
into a temporary folder (its work folder work/enemy_modules/<profile>/dllshotPWorm is removed afterwards).
A clone without a slot (T-recomp-fork-enemy-slots step 6): its params, and that its module moved to a slot's address is
byte for byte the module made there, its shot number apart (a fake template always, the real ones with the DLC).
Nothing is written to the game folder; unpacking writes two temporary files to a private temp folder.
"""
import hashlib
import os
import shutil
import struct
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from hodlib import enemyclone, enemymodule, moduleclone as mc, modulelib, relocmodule  # noqa: E402

FAILS = []
E = mc.ModuleCloneError

# the clones of the real templates (sha256 of moduleclone.clone_module's result with the module's own name)
RESULTS = {
    "DLL_PWorm": "7b7a80394c2d5bdc386f352f5cae84f25b08ebce3d91c90f661210d9a57e531f",
    "dllshotPWorm": "26b0a61bcf1d6773de9c05e11655249684b1168a556ce0dc36bcb32b1ddbeaef",
    "dllshotSoulPWorm": "c6b49d00a65e85a16bc8804a5e3d7431b79bef1ae604340be1ca99d8ec6ac17e",
    "DLL_Cerbs": "9354c27138ae34a672c05e88521553d6cc85c74712779b013581bd425b23b510",
    "dllshotCerbs": "7195c99af5928a69a7c781398c8e2e3a427c6f998b3a7c75c82f5ac9b2e297d8",
    "dllshotSoulCerbs": "a343838df315cd89394018ad6c5c56876ee23d6142e530360f06af04cc501703",
    "dllshotLearnCerbs": "67c1696b23ee72c159b374a8373200e314538a779b6326c5c454e4931ec45973",
    "DLL_SBomb": "d079a7a43d88c4889008adce47897d475baf54e8687c6258a4736f8602400f7c",
    "dllshotSBomb": "fe137eb1dbf7adabe7c30dc569749061c1dd703bee3be73833b2a35848bc0098",
    "dllshotSoulSBomb": "431ce623b017fdea612aaa9791d87277e75621862907ab39abf8fad361dc2fe0",
}


def check(ok, what):
    print("%s  %s" % ("ok  " if ok else "FAIL", what))
    if not ok:
        FAILS.append(what)


def raises(fn, what, text="", kind=E):
    try:
        fn()
    except kind as e:
        check(text in str(e), "%s (%s)" % (what, e))
        return
    except Exception as e:  # noqa: BLE001
        check(False, "%s: %s instead of %s (%s)" % (what, type(e).__name__, kind.__name__, e))
        return
    check(False, "%s: nothing raised" % what)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def be(b, o):
    return struct.unpack_from(">I", b, o)[0]


# ------------------------------------------------------------------------------------------------ the table
def table():
    from hodlib import customenemies as ce
    names = list(mc.MODULES)
    check(len(names) == 10 and len(mc.ENEMIES) == 3 and len(mc.KIT) == 7, "ten modules: 3 enemies, 7 kit modules")
    check(len(set(mc.RESERVED_SLOTS)) == 10 and all(
        enemyclone.is_slot(s) and enemyclone.slot_index(s) < 32 for s in mc.RESERVED_SLOTS), "ten different clone slots in the clone range (%s)"
        % ", ".join("0x%08X" % s for s in mc.RESERVED_SLOTS))
    check(all(ce.clone_letters_ok(n) for n in mc.ENEMIES), "the enemies' names pass the Enemy Maker's clone rule")
    check(all(enemymodule.SHOT_NAME_RE.match(n) for n in mc.KIT), "the kit modules' names have the dll/shot shape")
    official = {n.lower() for n in mc.TEMPLATES} | set(ce.OFFICIAL_SHORT)
    check(not any(n.lower() in official for n in names), "no module has an official module's name")
    ok = True
    for n, m in mc.MODULES.items():
        t = mc.TEMPLATES[m["template"]]
        for a, b in m["renames"]:
            ok &= len(b.replace("{name}", n)) <= len(a)
        ok &= len(n) + 4 <= {"DLL_FCbat": 15, "DLL_Region": 15}.get(m["template"], 23)   # (PE name room)
        ok &= all(t[3] <= w[0] < t[3] + 0x80000 for w in m["words"])
        ok &= (m["kind"] == "enemy") == t[1].startswith("dll/enemy/")
    check(ok, "renames fit, PE names fit, word patches inside the template, kind matches the template's folder")
    check(sum(len(m["words"]) for m in mc.MODULES.values()) == 14,
          "14 word patches (the review's count of 13 is one short: M6 patches the soul's ID and attributes)")
    check(mc.guest_path("dllshotLearnCerbs") == "dll/shot/dllshotlearncerbs.dll" and
          mc.guest_path("DLL_PWorm") == "dll/enemy/dll_pworm.dll", "guest paths (lower case)")
    check(mc.modules_line("dllshotPWorm") == "module dll/shot/dllshotpworm.dll|dllshotpworm.dll|"
          + modulelib.list_path(modulelib.module_file("dllshotPWorm")), "modules.txt line of a kit module")
    check(mc.from_dana("DLL_PWorm", 0x893917E8) == 0x876117E8 and mc.from_dana("DLL_Cerbs", 0x8BF13F90) == 0x87913F90,
          "from_dana moves Dana's addresses to our slot")
    raises(lambda: mc.from_dana("DLL_PWorm", 0x88300000), "from_dana refuses an address outside Dana's module",
           "not in Dana's DLL_Cm050")
    raises(lambda: mc.guest_path("DLL_Cm050"), "an unknown module is refused", "no CotM module")
    check(mc.template_source("dllshotRegionHuman") == "dlc:02/dll/shot/dllshotRegionHuman.dll",
          "template sources are dlc:NN paths")


def readers():
    d = tempfile.mkdtemp(prefix="moduleclone_test_")
    try:
        for folder, pkg in (("AAAA58", 4), ("HoDMod_X", 2)):
            os.makedirs(os.path.join(d, folder, "000info"))
            open(os.path.join(d, folder, "000info", "package%02d.dat" % pkg), "w").close()
        os.makedirs(os.path.join(d, "AAAA58", "dll", "enemy"))
        with open(os.path.join(d, "AAAA58", "dll", "enemy", "DLL_FCbat.dll"), "wb") as f:
            f.write(b"bat")
        r = mc.content_reader(d)
        check(r("dlc:04/dll/enemy/DLL_FCbat.dll") == b"bat", "content_reader reads an official package's file")
        check(r("dlc:04/dll/enemy/DLL_FCaxe.dll") is None and r("dlc:02/dll/enemy/DLL_Region.dll") is None,
              "a missing file, and a package only a Mod Loader folder claims, read as None")
        raises(lambda: r("dlc:04/../x"), "a path out of the package is refused", "bad DLC path")
        raises(lambda: r("C:/x.dll"), "a path that is not dlc:NN/... is refused", "bad DLC path")
        os.makedirs(os.path.join(d, "BBBB58", "000info"))
        open(os.path.join(d, "BBBB58", "000info", "package04.dat"), "w").close()
        raises(lambda: mc.content_reader(d)("dlc:04/dll/enemy/DLL_FCbat.dll"),
               "two official folders claiming one package are refused", "two installed folders")
        check(mc.content_reader(os.path.join(d, "none"))("dlc:04/dll/enemy/DLL_FCbat.dll") is None,
              "no content folder: None")
    finally:
        shutil.rmtree(d, ignore_errors=True)


# ------------------------------------------------------------------------------------------------ fake templates
PE_OFF = 0x400
SEC = 0x100
IMG = 0x20000


def fake_template(base, strings, words, pe_name):
    """(xex, image): a plain XEX2 at `base` whose .rdata (0x400-0x4000) holds `strings` {offset: text} and whose
    image holds `words` {address: word}; .text at 0x10000 with one lis of the image's high half."""
    img = bytearray(IMG)
    img[:2] = b"MZ"
    pe = 0x80
    struct.pack_into("<I", img, 0x3C, pe)
    img[pe:pe + 4] = b"PE\0\0"
    struct.pack_into("<H", img, pe + 6, 2)
    struct.pack_into("<H", img, pe + 20, 0xE0)
    struct.pack_into("<I", img, pe + 24 + 28, base)
    s = pe + 24 + 0xE0
    for i, (nm, rva, vs) in enumerate(((b".rdata", 0x400, 0x3C00), (b".text", 0x10000, 0x10000))):
        img[s + 40 * i:s + 40 * i + 8] = nm.ljust(8, b"\0")
        struct.pack_into("<II", img, s + 40 * i + 8, vs, rva)
    for o, t in strings.items():
        img[o:o + len(t)] = t.encode("ascii")
    for a, w in words.items():
        struct.pack_into(">I", img, a - base, w)
    struct.pack_into(">I", img, 0x10000, 0x3D600000 | (base >> 16))   # lis r11, the image's high half
    x = bytearray(PE_OFF)
    x[:4] = b"XEX2"
    struct.pack_into(">III", x, 8, PE_OFF, 0, SEC)
    hdrs = [(0x3FF, 0x80), (0x10100, base + 0x10000), (0x10201, base), (0x183FF, 0x90)]
    struct.pack_into(">I", x, 0x14, len(hdrs))
    for i, (k, v) in enumerate(hdrs):
        struct.pack_into(">II", x, 0x18 + 8 * i, k, v)
    struct.pack_into(">IHH", x, 0x80, 8, 1, 2)
    struct.pack_into(">I", x, 0x90, 4 + 24)
    x[0x94:0x94 + len(pe_name)] = pe_name.encode("ascii")
    struct.pack_into(">I", x, SEC + 4, IMG)
    struct.pack_into(">I", x, SEC + 0x110, base)
    return bytes(x) + bytes(img), bytes(img)


def synthetic():
    real_t = dict(mc.TEMPLATES)
    try:
        # dllshotPWorm from a fake dllshotRegionHuman: code words, one sprite path
        tb = 0x83880000
        x, img = fake_template(tb, {0x1D60: mc.REGION_SPRITE}, {mc.SHOT_ID: 0x38E00065, mc.SHOT_ATTR: 0x6108004A},
                               "dllshotRegionHuman.dll")
        mc.TEMPLATES["dllshotRegionHuman"] = real_t["dllshotRegionHuman"][:2] + (sha(x), tb)
        ident = lambda s: s[PE_OFF:]  # noqa: E731
        out, rep = mc.clone_module("dllshotPWorm", x, unpack=ident)
        im = out[PE_OFF:]
        slot = 0x87700000
        check(len(out) == PE_OFF + enemyclone.AI_OFFSET + enemyclone.AI_SIZE and enemyclone.image_base(out) == slot,
              "fake shot: clone layout at its slot")
        check(im[0x1D60:0x1D60 + 35] == b"data/enemy/DLL_PWorm/p_PWormw.opd\0\0", "fake shot: sprite path renamed")
        check(be(im, mc.SHOT_ID - tb) == 0x38E04050 and be(im, mc.SHOT_ATTR - tb) == 0x6108404A,
              "fake shot: shot ID and attribute words patched")
        check(be(im, 0x10000) == 0x3D600000 | (slot >> 16), "fake shot: the lis moved to the slot")
        check(out[0x94:0x94 + 17] == b"dllshotPWorm.dll\0", "fake shot: original PE name")
        check(rep["strings"] == 1 and len(rep["patches"]) == 2 and rep["guest_path"] == "dll/shot/dllshotpworm.dll"
              and rep["result_sha256"] == sha(out), "fake shot: report")
        # refusals
        raises(lambda: mc.clone_module("dllshotPWorm", x + b"\0", unpack=ident), "another template file is refused",
               "not the expected template from DLC package 2")
        raises(lambda: mc.clone_module("dllshotPWorm", None), "a missing template is refused with the DLC's name",
               "official DLC package 2")
        raises(lambda: mc.clone_module("dllshotPWorm", "text"), "a non-bytes template is refused", "must be bytes")
        raises(lambda: mc.clone_module("dllshotPWorm", x, unpack=ident, game_name="dllshotpworm"),
               "a kit module refuses a case flip", "one name")
        raises(lambda: mc.clone_module("dllshotPWorm", x, unpack=lambda s: ident(s)[:-0x1000]),
               "an image that is not the module's own size is refused", "not the module's own size")
        x2, _ = fake_template(tb, {0x1D60: mc.REGION_SPRITE}, {mc.SHOT_ID: 0x38E00066, mc.SHOT_ATTR: 0x6108004A},
                              "dllshotRegionHuman.dll")
        mc.TEMPLATES["dllshotRegionHuman"] = real_t["dllshotRegionHuman"][:2] + (sha(x2), tb)
        raises(lambda: mc.clone_module("dllshotPWorm", x2, unpack=ident), "a template word that differs is refused",
               "is 0x38E00066, not 0x38E00065")
        x3, _ = fake_template(tb, {0x1D60: mc.REGION_SPRITE, 0x2000: mc.REGION_SPRITE},
                              {mc.SHOT_ID: 0x38E00065, mc.SHOT_ATTR: 0x6108004A}, "dllshotRegionHuman.dll")
        mc.TEMPLATES["dllshotRegionHuman"] = real_t["dllshotRegionHuman"][:2] + (sha(x3), tb)
        raises(lambda: mc.clone_module("dllshotPWorm", x3, unpack=ident), "a second copy of a string is refused",
               "2 strings renamed, expected 1")
        x4, _ = fake_template(tb, {}, {mc.SHOT_ID: 0x38E00065, mc.SHOT_ATTR: 0x6108004A}, "dllshotRegionHuman.dll")
        mc.TEMPLATES["dllshotRegionHuman"] = real_t["dllshotRegionHuman"][:2] + (sha(x4), tb)
        raises(lambda: mc.clone_module("dllshotPWorm", x4, unpack=ident), "a missing string is refused",
               "0 strings renamed, expected 1")
        x5, _ = fake_template(tb + 0x10000, {0x1D60: mc.REGION_SPRITE}, {}, "dllshotRegionHuman.dll")
        mc.TEMPLATES["dllshotRegionHuman"] = real_t["dllshotRegionHuman"][:2] + (sha(x5), tb)
        raises(lambda: mc.clone_module("dllshotPWorm", x5, unpack=ident), "a template at another base is refused",
               "not the template's 0x83880000")
        y = b"XEX1" + x[4:]
        mc.TEMPLATES["dllshotRegionHuman"] = real_t["dllshotRegionHuman"][:2] + (sha(y), tb)
        raises(lambda: mc.clone_module("dllshotPWorm", y, unpack=ident), "a non-XEX2 template is refused",
               "not an XEX2")
        saved = mc.MODULES["dllshotPWorm"]["renames"]
        try:
            mc.MODULES["dllshotPWorm"]["renames"] = [(mc.REGION_SPRITE, "data/enemy/DLL_PWorm/p_PWormwwwww.opd")]
            mc.TEMPLATES["dllshotRegionHuman"] = real_t["dllshotRegionHuman"][:2] + (sha(x), tb)
            raises(lambda: mc.clone_module("dllshotPWorm", x, unpack=ident), "a longer new string is refused",
                   "is longer than")
        finally:
            mc.MODULES["dllshotPWorm"]["renames"] = saved

        # DLL_Cerbs from a fake DLL_Region: a pointer word (moves with the image), the PDB path -> the bank name
        rb = 0x8BF00000
        xs, _ = fake_template(rb, {0x1E14: mc.REGION_SPRITE, 0x1E38: "DLL_region", 0x2D4C: mc.REGION_PDB},
                              {0x8BF01FFC: 0x8BF10478}, "DLL_Region.dll")
        mc.TEMPLATES["DLL_Region"] = real_t["DLL_Region"][:2] + (sha(xs), rb)
        out, rep = mc.clone_module("DLL_Cerbs", xs, unpack=ident)
        im = out[PE_OFF:]
        s = 0x87900000
        check(be(im, 0x1FFC) == 0x8BF13F90 - rb + s, "fake boss: the vtable pointer moved and patched (0x%08X)"
              % be(im, 0x1FFC))
        check(im[0x2D4C:0x2D4C + 18] == b"VX_ENEMY_CERBERUS\0" and rep["bank_name"] == "0x%08X" % (s + 0x2D4C),
              "fake boss: the PDB path is the voice bank name, at slot + 0x2D4C")
        check(im[0x1E38:0x1E38 + 10] == b"DLL_Cerbs\0" and im[0x1E14:0x1E14 + 31] == b"data/enemy/DLL_Cerbs/p_Cerbs.opd"[:31],
              "fake boss: own name and sprite path")
        outs, reps = mc.clone_module("DLL_Cerbs", xs, unpack=ident, scripted=True)
        ims = outs[PE_OFF:]
        check(be(ims, 0x1FFC) == 0x8BF10478 - rb + s and not reps["patches"] and reps["scripted"] and not rep["scripted"]
              and ims[0x2D4C:0x2D4C + 18] == b"VX_ENEMY_CERBERUS\0" and ims[:0x1FFC] == im[:0x1FFC]
              and ims[0x2000:] == im[0x2000:],
              "fake boss, scripted (gap L1): slot 103 keeps Legion's own word, moved; nothing else differs")
        out2, rep2 = mc.clone_module("DLL_Cerbs", xs, unpack=ident, game_name="DLL_cERbs")
        check(out2[PE_OFF + 0x1E38:PE_OFF + 0x1E38 + 10] == b"DLL_cERbs\0" and
              out2[PE_OFF + 0x1E14:PE_OFF + 0x1E14 + 21] == b"data/enemy/DLL_cERbs/" and rep2["pe_name"] == "dll_cerbs.dll"
              and rep2["guest_path"] == "dll/enemy/dll_cerbs.dll", "fake boss: a case flip renames name and folder")
        raises(lambda: mc.clone_module("DLL_Cerbs", xs, unpack=ident, game_name="DLL_Cerbx"),
               "a game name that is not a case flip is refused", "not a case flip")
        xp, _ = fake_template(rb, {0x1E14: mc.REGION_SPRITE, 0x1E38: "DLL_region", 0x2D4C: mc.REGION_PDB},
                              {0x8BF01FFC: 0x8BF10470}, "DLL_Region.dll")
        mc.TEMPLATES["DLL_Region"] = real_t["DLL_Region"][:2] + (sha(xp), rb)
        raises(lambda: mc.clone_module("DLL_Cerbs", xp, unpack=ident), "a pointer word that differs is refused",
               "is 0x8BF10470, not 0x8BF10478")
    finally:
        mc.TEMPLATES.clear()
        mc.TEMPLATES.update(real_t)


# ------------------------------------------------------------------------------------------------ enemymodule
def extra_checks():
    d = tempfile.mkdtemp(prefix="moduleclone_extra_")
    try:
        src = os.path.join(d, "cotm_extra.cpp")
        with open(src, "w") as f:
            f.write("// empty\n")
        ib = 0x87700000
        ok = enemymodule.check_extra(None, "dll/enemy", "DLL_PWorm", 0x87600000)
        check(ok == {"sources": [], "includes": [], "header_define": None, "functions": []},
              "check_extra: no extra, the default guest folder: nothing changes")
        ok = enemymodule.check_extra({"sources": [src], "includes": [d], "header_define": "COTM_HEADER",
                                      "functions": [(ib + 0x119C0, "info")]}, "dll/shot", "dllshotPWorm", ib)
        check(ok["sources"] == [os.path.abspath(src)] and ok["functions"] == [(ib + 0x119C0, "info")],
              "check_extra: a full extra for a dll/shot module")
        E2 = enemymodule.ModuleBuildError
        raises(lambda: enemymodule.check_extra(None, "dll/boss", "DLL_PWorm", ib), "another guest folder is refused",
               "guest path must be in", E2)
        raises(lambda: enemymodule.check_extra(None, "dll/shot", "DLL_PWorm", ib), "a dll/shot name without dllshot "
               "is refused", "dllshot and 1-13", E2)
        raises(lambda: enemymodule.check_extra(None, "dll/shot", "dllshotTooLongNameHere", ib),
               "a dll/shot name too long is refused", "dllshot and 1-13", E2)
        raises(lambda: enemymodule.check_extra({"patch": 1}, "dll/enemy", "DLL_PWorm", ib), "an unknown field is "
               "refused", "unknown extra fields patch", E2)
        raises(lambda: enemymodule.check_extra({"sources": [src + ".missing.cpp"]}, "dll/enemy", "DLL_PWorm", ib),
               "a missing source is refused", "is not there", E2)
        raises(lambda: enemymodule.check_extra({"sources": [os.path.join(d, "x.h")]}, "dll/enemy", "DLL_PWorm", ib),
               "a source that is not .cpp is refused", "not a .cpp", E2)
        raises(lambda: enemymodule.check_extra({"sources": [src, src]}, "dll/enemy", "DLL_PWorm", ib),
               "a source listed twice is refused", "name of another source", E2)
        eng = os.path.join(d, "hodai_engine.cpp")
        open(eng, "w").close()
        raises(lambda: enemymodule.check_extra({"sources": [eng]}, "dll/enemy", "DLL_PWorm", ib),
               "a source named like the engine is refused", "name of another source", E2)
        raises(lambda: enemymodule.check_extra({"includes": [src + "_dir"]}, "dll/enemy", "DLL_PWorm", ib),
               "a missing include folder is refused", "include folder", E2)
        raises(lambda: enemymodule.check_extra({"header_define": "A B"}, "dll/enemy", "DLL_PWorm", ib),
               "a bad header define is refused", "bad header define", E2)
        raises(lambda: enemymodule.check_extra({"functions": [(0x82000000, "exe")]}, "dll/enemy", "DLL_PWorm", ib),
               "a function outside the image is refused", "is not code of the module's image", E2)
        raises(lambda: enemymodule.check_extra({"functions": [(ib + 2, "odd")]}, "dll/enemy", "DLL_PWorm", ib),
               "an unaligned function is refused", "is not code", E2)
        raises(lambda: enemymodule.check_extra({"functions": ["x"]}, "dll/enemy", "DLL_PWorm", ib),
               "a malformed function entry is refused", "bad extra function", E2)
        raises(lambda: enemymodule.build("dojutsu", src, "DLL_PWorm", ib, d, guest_dir="dll/x"),
               "build() refuses a bad guest folder before it builds anything", "guest path must be in", E2)
        raises(lambda: mc.build_module("dojutsu", "dllshotPWorm", src, d, extra={"bad": 1}),
               "build_module passes the extra to build(), which refuses it", "unknown extra fields", E2)
    finally:
        shutil.rmtree(d, ignore_errors=True)


# ------------------------------------------------------------------------------------------------ real templates
def real_reader():
    try:
        from hodlib import library
        content = library.CONTENT
    except Exception as e:  # noqa: BLE001
        return None, "no game paths (%s)" % e
    if not os.path.isfile(enemyclone.HODXEX):
        return None, "tools/bin/hodxex.exe is missing"
    r = mc.content_reader(content)
    missing = [t for t in mc.TEMPLATES if r(mc.template_source(t)) is None]
    if missing:
        return None, "the player's DLC lacks %s (%s)" % (", ".join(missing), content)
    return r, ""


def real():
    r, why = real_reader()
    if not r:
        print("SKIPPED  real template checks: %s" % why)
        return None
    for t, (pkg, rel, pin, base) in mc.TEMPLATES.items():
        b = r(mc.template_source(t))
        check(sha(b) == pin and enemyclone.image_base(b) == base, "the installed %s is the pinned template" % rel)
    got = mc.clone_all(r)
    for name, (out, rep) in got.items():
        m = mc.MODULES[name]
        im = out[enemyclone._be32(out, 8):]
        ok = enemyclone.image_base(out) == m["slot"] and len(out) == enemyclone._be32(out, 8) + 0x90000
        for row in rep["renames"]:
            ok &= row["new"].encode() + b"\0" in im and row["old"].encode() not in im[:0x80000]
        tb = mc.TEMPLATES[m["template"]][3]
        for addr, old, new, what, ptr in m["words"]:
            ok &= be(im, addr - tb) == ((new - tb + m["slot"]) if ptr else new)
        ok &= out[:4] == b"XEX2" and struct.unpack_from(">HH", out, enemyclone.headers(out)[0][0x3FF][1] + 4) == (0, 0)
        pin = RESULTS.get(name)
        check(ok and (pin is None or pin == rep["result_sha256"]),
              "%s (%s): from 0x%08X to 0x%08X, %d lis, %d words moved, %d strings, %d patches, sha %s%s"
              % (name, m["what"], rep["from"], rep["to"], rep["lis"], rep["words"], rep["strings"],
                 len(rep["patches"]), rep["result_sha256"][:12], "" if pin else " (not pinned)"))
    out, rep = got["DLL_Cerbs"]
    im = out[enemyclone._be32(out, 8):]
    check(im[mc.CERBERUS_BANK_OFFSET:mc.CERBERUS_BANK_OFFSET + 18] == b"VX_ENEMY_CERBERUS\0",
          "Cerberus: the voice bank name at slot + 0x%X (%s)" % (mc.CERBERUS_BANK_OFFSET, rep["bank_name"]))
    once = got["DLL_PWorm"]
    flip, frep = mc.clone_module("DLL_PWorm", r(mc.template_source("DLL_FCbat")),
                                 unpack=lambda s: _image(r, "DLL_FCbat"), game_name="DLL_pWoRm")
    fim = flip[enemyclone._be32(flip, 8):]
    check(b"data/enemy/DLL_pWoRm/p_PWorm.opd\0" in fim and b"DLL_pWoRm\0" in fim and flip != once[0] and
          len(flip) == len(once[0]), "a case flip of the worm: its own name and folder, same layout")
    src = r(mc.template_source("dllshotRegionHuman"))
    raises(lambda: mc.clone_module("dllshotCerbs", src[:-1] + bytes([src[-1] ^ 1])),
           "a changed dllshotRegionHuman.dll is refused", "not the expected template")
    return got


def params_of(name):
    """MODULES[name] written as a generic clone's params (module-clone: template strings and numbers by name)."""
    m = mc.MODULES[name]
    known = {v: k for k, v in mc.TEMPLATE_STRINGS[m["template"]].items()}
    words = {w[0]: (k, w[1], w[3]) for k, w in mc.TEMPLATE_WORDS.get(m["template"], {}).items()}
    sets = {}
    for addr, _old, new, _what, ptr in m["words"]:
        if ptr:
            continue   # (a pointer into the compiled port's code: never a generic clone's)
        k, reg, op = words[addr]
        v = new & 0xFFFF
        sets[k] = v - 0x10000 if op == "li" and v >= 0x8000 else v
    return {"template": m["template"], "name": name, "slot": m["slot"], "what": m["what"],
            "strings": {known[a]: b for a, b in m["renames"]}, "set": sets}


def generic_checks():
    print("-- generic clones (module-clone params)")
    sp = mc.clone_spec(params_of("dllshotSoulCerbs"))
    check(sp["kind"] == "shot" and sp["slot"] == 0x87B00000 and sp["strings"] is None and sp["dana"] is None and
          [w[0] for w in sp["words"]] == [mc.SOUL_ID, mc.SOUL_ATTR] and sp["words"][0][2] == mc._li(11, 117),
          "a module's params give its spec (numbers by name)")
    check(mc.template_kind("DLL_Region") == "enemy" and mc.template_kind("dllshotSoulFCzombi") == "shot",
          "a template's kind is its folder's")
    base = {"template": "DLL_FCbat", "name": "DLL_Abcde", "slot": 0x86000000}
    check(mc.clone_spec(base)["renames"] == [] and mc.clone_spec(base)["kind"] == "enemy", "a plain clone")
    check(mc.clone_spec(dict(base, slot="0x86000000"))["slot"] == 0x86000000, "a slot written \"0x86000000\"")
    for bad, part, what in (
            (dict(base, template="DLL_Nope"), "template is one of", "an unknown template"),
            (dict(base, name="DLL_ab"), "DLL_ + 5", "an enemy name not DLL_ + 5"),
            (dict(base, name="dllshotX"), "DLL_ + 5", "a shot name for an enemy template"),
            (dict(base, template="dllshotRegionHuman"), "dllshot", "an enemy name for a shot template"),
            (dict(base, name="DLL_FCBAT"), "own name", "the template's own name"),
            (dict(base, slot=0x86080000), "1 MB steps", "an unaligned slot"),
            (dict(base, slot=0x88000000), "1 MB steps", "a slot past the clone slots"),
            (dict(base, slot=0x8BF00000), "1 MB steps", "a slot past the second run (the DLC bosses' base)"),
            (dict(base, slot="0x8600000"), "1 MB steps", "a slot as text that isn't 0x + 8 hex digits"),
            (dict(base, slot=0x87600000), "CotM enemies' module DLL_PWorm", "the compiled port's slot"),
            (dict(base, name="DLL_pworm", slot=0x86100000), "the name DLL_pworm", "the compiled port's name"),
            (dict(params_of("dllshotCerbs"), slot=0x87700000), "dllshotCerbs", "a port module at another's slot"),
            (dict(params_of("DLL_SBomb"), template="DLL_Region", strings={}), "DLL_SBomb",
             "a port module from another template"),
            (dict(base, strings={"pdb_path": "x"}), "no string", "a string the template doesn't have"),
            (dict(base, strings={"sprite": "data/enemy/{name}/p_" + "x" * 30 + ".opd"}), "longer", "a longer string"),
            (dict(base, strings={"sprite": "a b"}), "path or name", "a string with a space"),
            (dict(base, set={"shot_id": 1}), "no number", "a number the template doesn't have"),
            (dict(base, strings={"module_name": "{name}"}), "rename sprite too",
             "the module name alone (it is part of the sprite path)"),
            (dict(base, template="dllshotRegionHuman", name="dllshotX", set={"shot_id": 0x8000}), "-32768..32767",
             "a li number out of range"),
            (dict(base, template="dllshotRegionHuman", name="dllshotX", set={"attack": -1}), "0..65535",
             "an ori number out of range"),
            (dict(base, extra=1), "unknown key", "an unknown key")):
        raises(lambda b=bad: mc.clone_spec(b), "refused: %s" % what, part)
    from hodlib import resrecipes as rr
    shot = dict(params_of("dllshotCerbs"), slot="0x87A00000")
    q = rr.parse("module-clone", shot)
    check(q["slot"] == 0x87A00000 and q["set"] == {"shot_id": 0x4068} and rr.is_game("module-clone") and
          rr.CAPABILITY["module-clone"] == "packages", "the module-clone kind: params checked, slot \"0x...\" a number")
    check(rr.output("module-clone", q, "dllshotCerbs.dll") == ("package", "dll/shot/dllshotCerbs.dll") and
          rr.output("module-clone", rr.parse("module-clone", params_of("DLL_Cerbs")), "DLL_Cerbs.dll") ==
          ("kit", "DLL_Cerbs/module/DLL_Cerbs.dll") and "dll/shot/" in rr.package_folders("module-clone"),
          "its output: a shot template's in the package's dll/shot/, an enemy's in the enemy kit")
    raises(lambda: rr.output("module-clone", q, "other.dll"), "it makes no other file", "does not make",
           kind=rr.RecipeError)
    raises(lambda: rr.parse("module-clone", dict(shot, slot="0x8700")), "a slot that isn't 0x + 8 digits is refused",
           "1 MB steps", kind=rr.RecipeError)
    # art "template": the template's sheets copied into the clone's kit sprite folder (runner 26, 2026-12-03)
    art = dict(base, art="template", strings={"sprite": "data/enemy/{name}/p_FCbat.opd"})
    check(mc.clone_spec(art)["art"] == "template" and mc.clone_spec(base)["art"] is None and
          mc.art_files(art) == [("dlc:04/data/enemy/DLL_FCbat/p_FCbat.opd", "p_FCbat.opd"),
                                ("dlc:04/data/enemy/DLL_FCbat/c_FCbat.col", "c_FCbat.col"),
                                ("dlc:04/data/enemy/DLL_FCbat/f_FCbat.csr", "f_FCbat.csr")] and
          mc.art_files(base) == [], "art: the Bat's three sheets from DLC 04")
    for bad, part, what in (
            (dict(art, art="own"), "art is", "art other than \"template\""),
            (dict(base, art="template"), "strings.sprite is", "art without the copy's sprite path"),
            (dict(art, strings={"sprite": "data/enemy/{name}/p_Zz.opd"}), "strings.sprite is",
             "art with another sprite path"),
            (dict(base, template="DLL_Region", art="template", strings={"sprite": "data/enemy/{name}/p_FCbat.opd"}),
             "art is", "art for a template without a table")):
        raises(lambda b=bad: mc.clone_spec(b), "refused: %s" % what, part)
    qa = rr.parse("module-clone", art)
    check(qa["art"] == "template" and
          rr.output("module-clone", qa, "c_FCbat.col") == ("kit", "DLL_Abcde/sprites/DLL_Abcde/c_FCbat.col") and
          rr.kit_outputs("module-clone", qa, {"DLL_Abcde.dll": b"m", "p_FCbat.opd": b"p", "f_FCbat.csr": b"f"}) ==
          {"DLL_Abcde/module/DLL_Abcde.dll": b"m", "DLL_Abcde/sprites/DLL_Abcde/p_FCbat.opd": b"p",
           "DLL_Abcde/sprites/DLL_Abcde/f_FCbat.csr": b"f"}, "art: the sheets are kit sprites of the clone")
    raises(lambda: rr.output("module-clone", q, "p_FCbat.opd"), "no sheets without art", "does not make",
           kind=rr.RecipeError)


def real_generic(r):
    """Every MODULES module made from its generic params is byte for byte the module (Cerberus: its scripted clone,
    the pointer word being the compiled port's)."""
    for name in mc.MODULES:
        t = mc.MODULES[name]["template"]
        src = r(mc.template_source(t))
        want, _ = mc.clone_module(name, src, unpack=lambda b, t=t: _image(r, t), scripted=True)
        got, rep = mc.clone_module(name, src, unpack=lambda b, t=t: _image(r, t), spec=mc.clone_spec(params_of(name)))
        check(got == want and rep["dana"] is None and rep["guest_path"] == mc.guest_path(name),
              "generic %s: the same bytes as the module's (%d strings)" % (name, rep["strings"]))
    plain, prep = mc.clone_module("DLL_Abcde", r(mc.template_source("DLL_FCbat")),
                                  unpack=lambda b: _image(r, "DLL_FCbat"),
                                  spec=mc.clone_spec({"template": "DLL_FCbat", "name": "DLL_Abcde", "slot": 0x86000000}))
    check(enemyclone.image_base(plain) == 0x86000000 and prep["strings"] == 0 and prep["guest_path"] ==
          "dll/enemy/dll_abcde.dll", "a plain clone at another slot")
    from hodlib import resrecipes as rr
    q = dict(params_of("dllshotSoulSBomb"), slot="0x87F00000")   # (run takes the mod's params as written)
    out = rr.run("module-clone", q, None, r)
    want = mc.clone_module("dllshotSoulSBomb", r(mc.template_source("dllshotSoulFCzombi")),
                           unpack=lambda b: _image(r, "dllshotSoulFCzombi"))[0]
    check(list(out) == ["dllshotSoulSBomb.dll"] and out["dllshotSoulSBomb.dll"] == want,
          "the module-clone recipe's run makes the module (the soul of the bomber)")
    art = {"template": "DLL_FCbat", "name": "DLL_Abcde", "slot": "0x86000000", "art": "template",
           "strings": {"sprite": "data/enemy/{name}/p_FCbat.opd"}}
    out = rr.run("module-clone", art, None, r)
    check(sorted(out) == ["DLL_Abcde.dll", "c_FCbat.col", "f_FCbat.csr", "p_FCbat.opd"] and
          all(out[n] == r("dlc:04/data/enemy/DLL_FCbat/" + n) for n in ("p_FCbat.opd", "c_FCbat.col", "f_FCbat.csr")) and
          b"data/enemy/DLL_Abcde/p_FCbat.opd" in out["DLL_Abcde.dll"],
          "art: the run copies the Bat's sheets byte for byte and points the clone at them")
    raises(lambda: mc.clone_module("dllshotZz", r(mc.template_source("dllshotRegionHuman")),
                                   unpack=lambda b: _image(r, "dllshotRegionHuman"),
                                   spec=dict(mc.clone_spec({"template": "dllshotRegionHuman", "name": "dllshotZz",
                                                            "slot": 0x86100000}), renames=[("no such text", "x")])),
           "a string the template image lacks is refused", "no 'no such text'")


def moved_is_slot(name, src, unpack, params, slot, what):
    """The module of `params` (no slot) made at two bases and moved to `slot` is the module made there from the same params,
    but for the number in its info function, which is -1."""
    t = params["template"]
    here = mc.clone_spec(mc.local_params(params, name))
    a, rep = mc.clone_module(name, src, unpack=unpack, spec=here)
    b, _ = mc.clone_module(name, src, unpack=unpack, spec=here, base=relocmodule.other_base(relocmodule.BASE))
    number = mc.ID_WORDS.get(t)
    sets = dict(params.get("set") or {}, **({number: 0x1234} if number else {}))
    if "category" in sets:
        sets["category"] = 8   # (a spell's)
    old, _ = mc.clone_module(name, src, unpack=unpack, spec=mc.clone_spec(dict(params, name=name, slot=slot, set=sets)))
    moved = bytearray(relocmodule.move(a, relocmodule.reloc(a, b), slot))
    ok = True
    if number:
        at = enemyclone._be32(a, 8) + mc.TEMPLATE_WORDS[t][number][0] - mc.TEMPLATES[t][3] + 2
        ok = moved[at:at + 2] == b"\xff\xff" and old[at:at + 2] == b"\x12\x34"
        moved[at:at + 2] = b"\x12\x34"
    check(ok and bytes(moved) == old and rep["relocatable"] is True and rep["layout"] == relocmodule.LAYOUT and
          rep["image_base"] == "0x%08X" % relocmodule.BASE and enemyclone.image_base(b) != enemyclone.image_base(a),
          "%s: without a slot, moved to 0x%08X, the same bytes as made there%s" % (
              what, slot, " (its number -1)" if number else ""))


def any_checks():
    print("-- clones without a slot (OpenHoD)")
    from hodlib import resrecipes as rr
    bat = {"template": "DLL_FCbat", "name": "mist-bat", "art": "template", "strings": {
        "sprite": "data/enemy/{name}/p_FCbat.opd", "common_sprite": "data/enemy/{name}/p_none.opd", "module_name": "{name}"}}
    ball = {"template": "dllshotRegionHuman", "name": "mist-ball", "set": {"attack": 0x404A}}
    soul = {"template": "dllshotSoulFCzombi", "name": "Mist_Soul", "set": {"category": "spell"}}
    sp = mc.clone_spec(ball)
    check(sp["slot"] is None and sp["what"] == "mist-ball" and
          [w[2] for w in sp["words"]] == [mc._li(7, -1), 0x6108404A] and mc._li(7, -1) == 0x38E0FFFF,
          "a shot's number is -1 without being asked for")
    check([w[2] for w in mc.clone_spec(soul)["words"]] == [mc._li(10, 8), mc._li(11, -1)],
          "set.category \"spell\" is 8, the soul template's number -1")
    check(mc.clone_spec(dict(soul, set={}))["words"][0][2] == mc._li(11, -1), "the category may be left out")
    for bad, part, what in (
            (dict(ball, set={"shot_id": 5}), "set.shot_id", "set.shot_id"),
            (dict(soul, set={"soul_id": 5}), "set.soul_id", "set.soul_id"),
            (dict(soul, set={"category": 8}), "a kind's name", "a category by number"),
            (dict(soul, set={"category": "weapon"}), "a kind's name", "a kind that fires nothing"),
            (dict(ball, name="a b"), "the mod's own name", "a name with a space"),
            (dict(ball, name="a" * 41), "the mod's own name", "a name of 41 characters"),
            (dict(ball, name="Nul"), "the mod's own name", "a device's name"),
            (dict(ball, name="my\u017fbat"), "the mod's own name", "a letter that is no ASCII one"),
            (dict(ball, strings={"sprite": "data/enemy/{name}/" + "a" * 5}), "longer",
             "a shot's string that fits only a file name shorter than the longest one"),
            (dict(ball, name="dllshotX", slot=None), "slot is a clone slot", "a null slot"),
            (dict(ball, slot="auto"), "dllshot", "\"auto\" with a name of the mod's own"),
            (dict(ball, module="DLL_Abcde"), "no name for its module's file", "an enemy's file name for a shot"),
            (dict(bat, strings=dict(bat["strings"], module_name="DLL_Abcde")), "{name}", "a module name written out"),
            (dict(bat, art=None, strings={"sprite": "data/enemy/DLL_Abcde/p.opd"}), "{name}", "a sprite folder written out"),
            (dict(bat, art=None, strings={"sprite": "data/enemy/{name}/p_FCbatX.opd"}), "longer",
             "a string too long with a local name in it")):
        raises(lambda b=bad: mc.clone_spec({k: v for k, v in b.items() if k != "art" or v}), "refused: %s" % what, part)
    q = rr.parse("module-clone", bat)
    check("slot" not in q and q["name"] == "mist-bat", "the recipe's params keep no slot")
    raises(lambda: rr.parse("module-clone", dict(bat, module="DLL_Abcde")), "a manifest never names the file",
           "unknown key module", kind=rr.RecipeError)
    raises(lambda: rr.run("module-clone", q, None, lambda p: b""), "nothing is made before the file has a name",
           "no file name on this PC yet", kind=rr.RecipeError)
    here = mc.local_params(q, "DLL_QW3RT")
    check(rr.output("module-clone", here, "DLL_QW3RT.dll") == ("kit", "mist-bat/module/DLL_QW3RT.dll") and
          rr.output("module-clone", here, "c_FCbat.col") == ("kit", "mist-bat/sprites/DLL_QW3RT/c_FCbat.col") and
          rr.output("module-clone", mc.local_params(ball, "dllshotQWERTYUIOP"), "dllshotQWERTYUIOP.dll") ==
          ("package", "dll/shot/dllshotQWERTYUIOP.dll"), "its files have this PC's name, in the folder of the mod's")
    check(mc.local_params(params_of("DLL_PWorm"), "DLL_Other") == params_of("DLL_PWorm") and
          mc.module_name(params_of("DLL_PWorm")) == "DLL_PWorm" and mc.module_name(dict(bat, name="DLL_ExBat")) == "DLL_ExBat"
          and mc.module_name(bat) is None, "a clone with a slot keeps its one name")
    real_t = dict(mc.TEMPLATES)
    try:
        tb = 0x83880000
        x, _ = fake_template(tb, {0x1D60: mc.REGION_SPRITE}, {mc.SHOT_ID: 0x38E00065, mc.SHOT_ATTR: 0x6108004A},
                             "dllshotRegionHuman.dll")
        x = bytearray(x)
        struct.pack_into("<I", x, PE_OFF + 0x80 + 24 + 56, IMG)   # (SizeOfImage: relocmodule reads it)
        x = bytes(x)
        mc.TEMPLATES["dllshotRegionHuman"] = real_t["dllshotRegionHuman"][:2] + (sha(x), tb)
        moved_is_slot("dllshotQWERTYUIOP", x, lambda s: s[PE_OFF:], dict(ball, strings={
            "sprite": "data/enemy/x/p_x.opd"}), 0x8BE00000, "fake shot")
        raises(lambda: mc.clone_module("dllshotPWorm", x, unpack=lambda s: s[PE_OFF:], base=0x86000000),
               "a module with a slot is made nowhere else", "has a slot")
    finally:
        mc.TEMPLATES.clear()
        mc.TEMPLATES.update(real_t)
    raises(lambda: mc.build_module("hodfork", "dllshotAbc", "x", "y", spec={"kind": "shot", "slot": None}),
           "a library for any address needs the second image", "two images")
    keep, got = enemymodule.build, []
    enemymodule.build = lambda *a, **k: got.append((a, k))
    try:
        mc.build_module("hodfork", "dllshotAbc", "x", "y", spec={"kind": "shot", "slot": None}, reloc=b"other")
        mc.build_module("dojutsu", "dllshotAbc", "x", "y", spec={"kind": "shot", "slot": 0x86100000})
    finally:
        enemymodule.build = keep
    check(got[0][0][3] == relocmodule.BASE and got[0][1]["reloc"] == b"other" and got[0][1]["guest_dir"] == "dll/shot" and
          got[1][0][3] == 0x86100000 and "reloc" not in got[1][1], "the build: at BASE with the second image, or at the slot")


def real_any(r):
    """Each real template, with every string and number a mod may set."""
    for t, name, strings, sets in (
            ("DLL_FCbat", "DLL_QW3RT", {"sprite": "data/enemy/{name}/p_Mist.opd", "module_name": "{name}",
                                        "common_sprite": "data/enemy/{name}/p_none.opd"}, {}),
            ("DLL_Region", "DLL_QW3RT", {"sprite": "data/enemy/{name}/p_Mist.opd", "module_name": "{name}",
                                         "pdb_path": "VX_ENEMY_MIST"}, {}),
            ("dllshotRegionHuman", "dllshotQWERTYUIOP", {"sprite": "data/enemy/mist/p_ball.opd"}, {"attack": 0x404A}),
            ("dllshotSoulFCzombi", "dllshotQWERTYUIOP", {"sprite": "data/enemy/mist/p_soul.opd"},
             {"category": "spell", "attack": 0x402})):
        moved_is_slot(name, r(mc.template_source(t)), lambda b, t=t: _image(r, t),
                      {"template": t, "name": "mist", "strings": strings, "set": sets}, 0x89F00000, "real %s" % t)


_IMAGES = {}


def _image(r, t):
    if t not in _IMAGES:
        from hodlib import xexclone
        _IMAGES[t] = xexclone.unpack_bytes(r(mc.template_source(t)), name=t + ".dll")
    return _IMAGES[t]


def real_build(got):
    if got is None:
        print("SKIPPED  real build: no real templates")
        return
    profile = "harmonyrecomp"
    missing = enemymodule.available(profile)
    if missing:
        print("SKIPPED  real build: %s" % missing)
        return
    name = "dllshotPWorm"
    d = tempfile.mkdtemp(prefix="moduleclone_build_")
    work = os.path.join(enemymodule.ROOT, "work", "enemy_modules", profile, name)
    try:
        xp = os.path.join(d, name + ".dll")
        with open(xp, "wb") as f:
            f.write(got[name][0])
        src = os.path.join(d, "cotm_empty.cpp")
        with open(src, "w", newline="\n") as f:
            f.write("// An empty extra source: it only includes the module's generated header.\n"
                    "#include COTM_MODULE_HEADER\n")
        slot = mc.MODULES[name]["slot"]
        info_fn = mc.from_dana(name, 0x857919C0)   # (the info function, vtable +0x60: Dana's 0x838919C0 shifted)
        out = os.path.join(d, "out")
        info = mc.build_module(profile, name, xp, out, extra={
            "sources": [src], "header_define": "COTM_MODULE_HEADER", "functions": [(info_fn, "info function")]},
            log=lambda s: print("   ", s))
        lib = os.path.join(out, "harmonyrecomp_%s.dll" % name)
        exports = enemymodule.export_names(lib) if os.path.isfile(lib) else set()
        check(os.path.isfile(lib) and info["guest_path"] == "dll/shot/dllshotpworm.dll" and
              info["image_base"] == "0x%08X" % slot and info["extra_sources"] == ["cotm_empty.cpp"] and
              info["extra_functions"] == ["0x%08X" % info_fn] and info["ai_engine_built_in"] is False and
              "ReXModule_Register" in exports and os.path.isfile(os.path.join(out, name + "." + profile + ".json")),
              "real build of %s with an empty extra source: %s, code 0x%s" % (name, os.path.basename(lib),
                                                                             info["code_size"][2:]))
    finally:
        shutil.rmtree(d, ignore_errors=True)
        shutil.rmtree(work, ignore_errors=True)


def main():
    table()
    readers()
    synthetic()
    extra_checks()
    generic_checks()
    any_checks()
    got = real()
    if got is not None:
        real_generic(real_reader()[0])
        real_any(real_reader()[0])
    if "--build" in sys.argv[1:]:
        real_build(got)
    print("\n%d failed" % len(FAILS) if FAILS else "\nall passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
