"""Package numbers of any size in names, and what each game takes (hodlib/pkgnum.py, toolcaps.ANY_FEATURE, titlepack.named_texts;
T-recomp-fork-nolimit-chapters step 6). Run: python tools/hodlib/test_pkgnum.py"""
import os
import struct
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from hodlib import chapterpack, customenemies, library, modpackage, ownwalls, pkgnum, stagefp, textkeys, titlepack, toolcaps, txrc  # noqa: E402

fails = 0


def check(ok, what):
    global fails
    if not ok:
        fails += 1
        print("FAIL", what)


NUMBERS = (1, 9, 10, 31, 63, 64, 99, 100, 101, 255, 256, 1000, 123456)

# ---- one spelling for a number
for n in NUMBERS:
    t = pkgnum.text(n)
    check(pkgnum.parse(t) == n and pkgnum.of_file("package%s.dat" % t) == n and pkgnum.of_file("PACKAGE%s.DAT" % t) == n, t)
    check(pkgnum.after("HoDMod_", "HoDMod_" + t) == n, "HoDMod_" + t)
for bad in ("", "7", "007", "0100", "1a", "-1", " 7", "1234567890"):
    check(pkgnum.parse(bad) is None, "%r is no number" % bad)
for bad in ("package.dat", "package7.dat", "package00.dat", "package007.dat", "xpackage07.dat", "package07.dat.bak"):
    check(pkgnum.of_file(bad) is None, bad)

with tempfile.TemporaryDirectory() as tmp:
    for n in NUMBERS:
        d = os.path.join(tmp, "p%d" % n)
        os.makedirs(os.path.join(d, "000info"))
        open(os.path.join(d, "000info", "package%02d.dat" % n), "wb").close()
        check(pkgnum.of_folder(d) == n and library.package_number(d) == n, "folder of package %d" % n)
    check(sorted(customenemies.package_folders(tmp)) == sorted(NUMBERS), "every package folder")
    check(pkgnum.of_folder(os.path.join(tmp, "none")) is None, "no folder")

# ---- the names of a package's files under another number
for old, new in ((20, 300), (300, 20), (100, 10), (10, 100)):
    for f in ("000info/package%02d.dat", "data/text/textres%02d_en.txrc", "data/sound/bgm%02d_def.dat"):
        r = chapterpack._rename((f % old).replace("/", os.sep), old, new, "stageX", "stageY", "mapX", "mapY").replace(os.sep, "/")
        check(r == f % new, "%s -> %s" % (f % old, r))
        check(modpackage.renumber(f % old, old, new) == f % new, "a game mod's %s" % (f % old))
check(ownwalls.rename("ewall100_03.dds", 100, 10) == "ewall10_03.dds" and ownwalls.rename("ewall100_03.dds", 10, 20) == "ewall100_03.dds",
      "a wall picture's number is read whole")
check(ownwalls.in_package(["data/gimmick/ewall/ewall100_03.dds"], 100) == {("ewall", 3)}
      and not ownwalls.in_package(["data/gimmick/ewall/ewall100_03.dds"], 10), "a wall picture's package")

# ---- copies of base-game enemies: no two packages have one name
names = {}
for n in (9, 10, 19, 99, 100, 101, 190, 1000, 3300):
    for k in range(customenemies.MAX_ENEMIES_OPENHOD):
        name = customenemies.basegame_name("zombi", n, k)
        check(len(name) <= 16 and customenemies.basegame_parts(name) == ("zombi", n, k), name)
        check(name not in names, "%s is both %s and %s" % (name, names.get(name), (n, k)))
        names[name] = (n, k)
        check(bool(customenemies.BASE_GAME_FOLDER_RE.match("data/opd/enemy/" + name.replace(".", "_"))), "the folder of " + name)
check(customenemies.basegame_name("zombi", 19, 12) == "zombi.1912", "below 100 the names stay")
for bad in ("zombi.19x0", "zombi.0101x0", "zombi.101x00", "zombi.1901", "zombi.101x"):
    check(customenemies.basegame_parts(bad) is None, bad)
places = [customenemies._place(n) for n in customenemies.SAFE_PACKAGES + tuple(range(100, 140))]
check(places == list(range(len(places))), "the packages' places run on past 99")

# ---- the sprite files of the copies: no code of one copy begins another's, and the class's own files stay apart
codes = {}
for n in list(range(1, 100)) + list(range(100, 420)) + [3299, 3300]:
    for k in range(customenemies.MAX_ENEMIES_OPENHOD):
        code = customenemies.sprite_code(n, k)
        check(code not in codes, "%s: %s and %s" % (code, codes.get(code), (n, k)))
        codes[code] = (n, k)
for code in codes:
    check(not any(code[:i] in codes for i in range(2, len(code)) if codes[code][0] >= 100), "%s begins with another copy's code" % code)
for name, code, want in (("p_imp.opd", "zu700", "zu700.opd"), ("t_zombi00.dds", "zn00", "zn00mbi00.dds"), ("p_uo.opd", "zu700", None)):
    try:
        got = customenemies.copy_sprite_name(name, code)
    except customenemies.CustomEnemyError:
        got = None
    check(got == want, "%s under %s: %s" % (name, code, got))
for n in (100, 646, 700, 3300):
    for k in (0, 9, 10, 98):
        check(0 < customenemies.compendium_number(n, k) < 65536, "the Compendium number of %d, %d" % (n, k))
check(not customenemies.can_hold(3301) and customenemies.can_hold(3300), "the last package with enemies")
check(customenemies.portrait_number(99, 3) == customenemies.global_index(99, 3) and customenemies.portrait_number(100, 0) == 1100000
      and customenemies.record_index(100, 0) is None, "a picture's number: enemyrec.cpp PortraitNumber")

with tempfile.TemporaryDirectory() as tmp:
    for n in (10, 100, 101):
        os.makedirs(os.path.join(tmp, "HoDMod_%d" % n))
    os.makedirs(os.path.join(tmp, "HoDMod_10.abc.old"))
    check(sorted(chapterpack.installed_mods(tmp)) == [10, 100, 101], "the installed chapters by number")

# ---- what a game takes
real = toolcaps.has_feature
try:
    for any_, c99, want in ((True, True, (toolcaps.LAST_NUMBER, toolcaps.LAST_NUMBER, 350)), (False, True, (99, 99, 99)),
                            (False, False, (99, 32, 99))):
        toolcaps.has_feature = lambda name, exe=None, a=any_, c=c99: a if name == toolcaps.ANY_FEATURE else c if name == "chapters-99" else False
        check((toolcaps.top_number(), toolcaps.max_stages(), toolcaps.room(300)) == want, "ends with %s, %s" % (any_, c99))
        check(chapterpack.top_package(True) == (255 if any_ else 99) and chapterpack.top_package(False) == 63, "text packages")
finally:
    toolcaps.has_feature = real


# ---- titles: a text id of the package's own up to 255, above it a text by name
def package(content, prefix, n, title):
    d = os.path.join(content, "%s%02d" % (prefix, n))
    for sub in ("000info", "data/stage", "data/text"):
        os.makedirs(os.path.join(d, *sub.split("/")))
    open(os.path.join(d, "000info", "package%02d.dat" % n), "wb").close()
    rec = bytearray(titlepack.STAGE_REC)
    struct.pack_into(">I", rec, titlepack.STAGE_ID_AT, chapterpack.text_bank(n) | titlepack.CATEGORY << 16 | 1)
    with open(os.path.join(d, "data", "stage", "stage%02d_def.dat" % n), "wb") as f:
        f.write(rec)
    cats = [[] for _ in range(titlepack.CATEGORY)] + [["", title]]
    with open(os.path.join(d, "data", "text", "textres%02d_en.txrc" % n), "wb") as f:
        f.write(txrc.write([cats]))
    with open(os.path.join(d, "mod.json"), "w", encoding="utf-8") as f:
        f.write('{"uuid": "00000000-0000-4000-8000-%012d"}' % n)
    return d


def stage_id(d, n):
    with open(os.path.join(d, "data", "stage", "stage%02d_def.dat" % n), "rb") as f:
        return struct.unpack_from(">I", f.read(), titlepack.STAGE_ID_AT)[0]


with tempfile.TemporaryDirectory() as tmp:
    content, headers = os.path.join(tmp, "c"), os.path.join(tmp, "h")
    os.makedirs(content)
    os.makedirs(headers)
    made = {n: package(content, "HoDMod_", n, "Level %d" % n) for n in (40, 77, 100, 255, 256, 300, 1000)}
    before = {n: open(os.path.join(d, "data", "stage", "stage%02d_def.dat" % n), "rb").read() for n, d in made.items()}
    pins = {"00000000-0000-4000-8000-00000000aaaa/other": 0}
    titlepack.sync(content, headers, [], None, wide=True, pins=pins)
    for n in (40, 77, 100, 255):
        check(stage_id(made[n], n) == chapterpack.wide_bank(n) | titlepack.CATEGORY << 16 | 1, "package %d: an id of its own bank" % n)
    texts = titlepack.named_texts(content)
    rows, again = textkeys.assign(texts, pins)
    check(len(texts) == 3 and again == pins and 0 not in rows, "the three above 255 have rows of their own, kept")
    for n in (256, 300, 1000):
        t = stage_id(made[n], n)
        row = rows.get(t - textkeys.BASE)
        check(t >> 16 == textkeys.BASE >> 16 and row and row[2] == {la: "Level %d" % n for la in titlepack.LANGS}, "package %d: its title by name" % n)
        check(titlepack.as_installed(made[n], "data/stage/stage%02d_def.dat" % n) == before[n], "package %d: a pack has its own ids" % n)
    ids = {n: stage_id(d, n) for n, d in made.items()}
    titlepack.sync(content, headers, [], None, wide=True, pins=pins)
    check(ids == {n: stage_id(d, n) for n, d in made.items()}, "a second start changes nothing")
    check("text %04x en Level 300" % (ids[300] - textkeys.BASE) in textkeys.fork_text(rows), "text_keys.txt has it")

print("test_pkgnum: %s" % ("%d FAILED" % fails if fails else "ok"))
sys.exit(1 if fails else 0)
