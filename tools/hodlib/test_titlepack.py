"""The Mod Loader's titles package (hodlib/titlepack.py; CHAPTERS99_REVIEW_1208 F4, B-proxy-sl99-row-titles): a fake
content folder with a chapter in package 70 and one in package 6; the sync writes HoDTitles_NN with package 70's
strings, points its ids there, keeps what it had beside it, and takes it all back when package 70 goes. Offline: temp
folders only.
  .venv/Scripts/python.exe -I tools/hodlib/test_titlepack.py"""
import hashlib
import os
import shutil
import struct
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
from hodlib import chapterpack, titlepack, txrc  # noqa: E402
from modloader import modlist  # noqa: E402

fails = []


def check(c, w):
    print(("ok  " if c else "FAIL"), w)
    c or fails.append(w)


def tid(pkg, idx):
    return chapterpack.text_bank(pkg) | 12 << 16 | idx


def put(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def stage_def(*ids):
    out = b""
    for i in ids:
        r = bytearray(titlepack.STAGE_REC)
        struct.pack_into(">I", r, titlepack.STAGE_ID_AT, i)
        out += bytes(r)
    return out


def bgm_def(*ids):
    return b"".join(struct.pack(">I32s", i, b"cue%d" % n) for n, i in enumerate(ids))


def make_pkg(mk, name, pkg, strings, stage_ids, bgm_ids=()):
    d = os.path.join(mk, name)
    put(os.path.join(d, "000info", "package%02d.dat" % pkg), b"PackageInfo\r\n")
    put(os.path.join(d, "data", "stage", "stage%02d_def.dat" % pkg), stage_def(*stage_ids))
    if bgm_ids:
        put(os.path.join(d, "data", "sound", "bgm%02d_def.dat" % pkg), bgm_def(*bgm_ids))
    for lang in ("en", "ja"):
        cats = [[] for _ in range(17)]
        cats[12] = [s if lang == "en" else s + " (ja)" for s in strings]
        put(os.path.join(d, "data", "text", "textres%02d_%s.txrc" % (pkg, lang)), txrc.write([cats]))
    return d


def ids_of(path, rec, at):
    b = open(path, "rb").read()
    return [struct.unpack_from(">I", b, o + at)[0] for o in range(0, len(b) - rec + 1, rec)]


def text_of(mk, n, lang):
    return txrc.read(open(os.path.join(mk, "HoDTitles_%02d" % n, "data", "text",
                                       "textres%02d_%s.txrc" % (n, lang)), "rb").read())[1][0][12]


root = tempfile.mkdtemp(prefix="hod_titlepack_")
try:
    mk, hd = os.path.join(root, "content"), os.path.join(root, "headers")
    os.makedirs(hd)
    tpl = os.path.join(root, "template.header")
    put(tpl, b"\0" * chapterpack.HEADER_SIZE)
    p70 = make_pkg(mk, "HoDMod_70", 70, ["Seventy title", "Seventy track"], [tid(70, 0)], [tid(70, 1), 0x12345678])
    p06 = make_pkg(mk, "HoDMod_06", 6, ["Six title"], [tid(6, 0)])
    s70 = os.path.join(p70, "data", "stage", "stage70_def.dat")
    b70 = os.path.join(p70, "data", "sound", "bgm70_def.dat")
    s06 = os.path.join(p06, "data", "stage", "stage06_def.dat")
    before = modlist.game_hash(p70)
    raw70 = open(s70, "rb").read()

    check(titlepack.high_packages(mk) == [70], "package 70 is a package of 64-99")
    check(titlepack.bank_byte(70) == titlepack.bank_byte(6), "package 70's own ids land on package 6's bank (the bug)")

    r = titlepack.sync(mk, hd, [63, 62], tpl)
    check(r["package"] == 63 and r["titles"] == 2 and r["note"] == "", "sync: HoDTitles_63 with two titles")
    check(os.path.isfile(os.path.join(hd, "HoDTitles_63.header")) and
          os.path.isfile(os.path.join(mk, "HoDTitles_63", "000info", "package63.dat")), "its header and package info")
    check(text_of(mk, 63, "en") == ["Seventy title", "Seventy track"] and
          text_of(mk, 63, "ja") == ["Seventy title (ja)", "Seventy track (ja)"] and
          text_of(mk, 63, "de") == ["Seventy title", "Seventy track"], "its text: every language (missing: English)")
    check(ids_of(s70, titlepack.STAGE_REC, titlepack.STAGE_ID_AT) == [tid(63, 0)], "package 70's stage names it")
    check(ids_of(b70, titlepack.BGM_REC, 0) == [tid(63, 1), 0x12345678], "its music too; another bank's id kept")
    check(ids_of(s06, titlepack.STAGE_REC, titlepack.STAGE_ID_AT) == [tid(6, 0)], "package 6 untouched")
    check(os.path.isfile(os.path.join(p70, titlepack.SIDECAR)) and
          not os.path.exists(os.path.join(p06, titlepack.SIDECAR)), "what it had is kept beside package 70 only")
    check(titlepack.as_installed(p70, "data/stage/stage70_def.dat") == raw70 and
          titlepack.as_installed(p06, "data/stage/stage06_def.dat") is None, "as_installed gives the installed bytes")
    check(modlist.game_hash(p70) == before, "a mod list's content hash is the same as before the sync")

    r2 = titlepack.sync(mk, hd, [62], tpl)
    check(r2["package"] == 63 and r2["changed"] == 0, "a second sync keeps its number and changes nothing")

    # installed again (the definitions as a fresh install writes them): seen as new, rewritten again
    put(s70, raw70)
    r3 = titlepack.sync(mk, hd, [62], tpl)
    check(r3["changed"] == 1 and ids_of(s70, titlepack.STAGE_REC, titlepack.STAGE_ID_AT) == [tid(63, 0)],
          "a package installed again is rewritten again")

    # a second package of 64-99 joins: one titles package for both, in package order
    p65 = make_pkg(mk, "HoDEditor_65", 65, ["Editor sixty-five"], [tid(65, 0)])
    titlepack.sync(mk, hd, [62], tpl)
    check(text_of(mk, 63, "en") == ["Editor sixty-five", "Seventy title", "Seventy track"] and
          ids_of(os.path.join(p65, "data", "stage", "stage65_def.dat"), titlepack.STAGE_REC,
                 titlepack.STAGE_ID_AT) == [tid(63, 0)] and
          ids_of(s70, titlepack.STAGE_REC, titlepack.STAGE_ID_AT) == [tid(63, 1)], "two packages share it")

    # an OpenHoD build with "wide-text-banks": both name their own text, no titles package; and back on an older build
    ww = titlepack.sync(mk, hd, [], None, wide=True)
    s65 = os.path.join(p65, "data", "stage", "stage65_def.dat")
    check(ww["package"] is None and ww["note"] == "" and not titlepack.installed(mk) and
          not os.path.exists(os.path.join(hd, "HoDTitles_63.header")), "wide banks: no titles package, no note")
    check(ids_of(s70, titlepack.STAGE_REC, titlepack.STAGE_ID_AT) == [0x190C0000] and
          ids_of(s65, titlepack.STAGE_REC, titlepack.STAGE_ID_AT) == [0x050C0000] and
          ids_of(b70, titlepack.BGM_REC, 0) == [0x190C0001, 0x12345678] and
          ids_of(s06, titlepack.STAGE_REC, titlepack.STAGE_ID_AT) == [tid(6, 0)],
          "wide banks: packages 70 and 65 name their own text, another bank's id and package 6 untouched")
    check(titlepack.as_installed(p70, "data/stage/stage70_def.dat") == raw70 and modlist.game_hash(p70) == before,
          "wide banks: the content hash and the installed bytes are the same as before")
    check(titlepack.sync(mk, hd, [], None, wide=True)["changed"] == 0, "wide banks: a second sync changes nothing")
    back = titlepack.sync(mk, hd, [63], tpl)
    check(back["package"] == 63 and text_of(mk, 63, "en") == ["Editor sixty-five", "Seventy title", "Seventy track"] and
          ids_of(s70, titlepack.STAGE_REC, titlepack.STAGE_ID_AT) == [tid(63, 1)], "an older build after it: as before")
    check([chapterpack.wide_bank(n) for n in (0, 1, 63, 64, 77, 99)] ==
          [0, 0x04000000, 0xFC000000, 0x01000000, 0x35000000, 0x8D000000], "wide_bank: the fork's textbank.h numbers")

    shutil.rmtree(p65)

    # package 70 gone: the titles package and its header go too
    shutil.rmtree(p70)
    r4 = titlepack.sync(mk, hd, [62], tpl)
    check(r4["package"] is None and not titlepack.installed(mk) and
          not os.path.exists(os.path.join(hd, "HoDTitles_63.header")), "no package of 64-99: the titles package goes")

    # no free number below 64: a note, the ids stay (or go back to) their own
    p70 = make_pkg(mk, "HoDMod_70", 70, ["Seventy title"], [tid(70, 0)])
    titlepack.sync(mk, hd, [63], tpl)
    os.remove(os.path.join(hd, "HoDTitles_63.header"))
    shutil.rmtree(os.path.join(mk, "HoDTitles_63"))
    r5 = titlepack.sync(mk, hd, [], tpl)
    check(r5["package"] is None and "no package number below 64" in r5["note"] and
          ids_of(os.path.join(p70, "data", "stage", "stage70_def.dat"), titlepack.STAGE_REC,
                 titlepack.STAGE_ID_AT) == [tid(70, 0)] and not os.path.exists(os.path.join(p70, titlepack.SIDECAR)),
          "no free number: a note, and package 70's own ids back")
    try:
        titlepack.plan(mk, 64)
        check(False, "a titles package of 64 is refused")
    except titlepack.TitlesError:
        check(True, "a titles package of 64 is refused")
finally:
    shutil.rmtree(root, ignore_errors=True)

# ---- the Mod Loader's wiring
src = open(os.path.join(TOOLS, "modloader", "modloader.py"), encoding="utf-8").read()
check('"titles" if titlepack.FOLDER_RE.match(name)' in src, "packages(): HoDTitles_NN is kind \"titles\"")
check("title_notes = titles_sync(cfg)" in src and "warnings.extend(titles_sync(cfg))" in src,
      "Start and every install change sync it")
check('if p["kind"] in ("official", "music", "hodmod", "titles") or _play_copy(p)' in src,
      "a mod list's plan never takes it out")
check("titlepack.sync(mk, hd, [], None, wide=True, pins=pins)" in src and titlepack.WIDE_FEATURE == "wide-text-banks",
      "titles_sync: a build that lists wide-text-banks gets the wide ids")
check("free.remove(low[-1])" in src, "the last free number below 64 is kept for it")
from hodlib import gamepaths  # noqa: E402
check(gamepaths.OUR_PACKAGE_RE.match("HoDTitles_63") and not gamepaths.is_official("HoDTitles_63"),
      "the older PC build's dlc_packages.txt lists it; it is never an official package")

print("%d failed" % len(fails) if fails else "all passed")
sys.exit(1 if fails else 0)
