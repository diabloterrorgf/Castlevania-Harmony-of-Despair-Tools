"""Offline test: DLC package files named over 42 characters (the older PC build reinstalls them at every start).

  .venv/Scripts/python.exe -I tools/modloader/test_longdlcnames.py
Builds a fake game folder in a temp folder (an exe holding the pruning build's log message, dlc/, dlc_packages.txt)
and checks hodlib.gamepaths.long_dlc_names / fix_long_dlc_names and the Mod Loader's /api/dlc/fix_names. No game.
"""
import glob
import json
import os
import shutil
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
from hodlib import chapterpack, gamepaths  # noqa: E402
from modloader import modloader as ml  # noqa: E402

ok = fails = 0
OFFICIAL = "9CF520072EB8FA1F1BFFAE7F2C4CC375043CDA9658"      # 42: Chapter 8's real name
LONG = "9CF5200072EB8FA1F1BFFAE7F22C4CC375043CDA9658"        # 44: the renamed copy from the report
SHORT = LONG[:42]
OTHER = "B7ED140B15B0633AF9A9CDC03BA3FCDCAE40188D58"          # 42, untouched


def check(cond, what):
    global ok, fails
    if cond:
        ok += 1
    else:
        fails += 1
        print("FAIL:", what)


def make_game(tmp, lines, files, prunes=True, nl="\r\n"):
    game = os.path.join(tmp, "game")
    os.makedirs(os.path.join(game, "assets", "data", "stage"))
    os.makedirs(os.path.join(game, "dlc"))
    with open(os.path.join(game, "harmonyrecomp.exe"), "wb") as f:
        f.write(b"MZ" + b"\0" * 64 + (b"[dlc] " + gamepaths.PRUNE_MARK if prunes else b"nothing") + b"\0" * 64)
    for n in files:   # (a list of names, or {name: bytes})
        with open(os.path.join(game, "dlc", n), "wb") as f:
            f.write(files[n] if isinstance(files, dict) else package(n.encode()))
    with open(os.path.join(game, "dlc_packages.txt"), "w", encoding="utf-8", newline="") as f:
        f.write(nl.join(lines) + nl)
    return os.path.join(game, "harmonyrecomp.exe")


def package(body):
    """A file the game takes for a HoD DLC package (STFS "CON " header, title 58410A7A at 0x360, type 2 at 0x344)."""
    h = bytearray(0x400)
    h[0:4], h[0x344:0x348], h[0x360:0x364] = b"CON ", b"\x00\x00\x00\x02", bytes.fromhex("58410A7A")
    return bytes(h) + body


def read(p):
    with open(p, "rb") as f:
        return f.read()


def main():
    tmp = tempfile.mkdtemp(prefix="longdlc_")
    try:
        # 1. detection: one long listed name (fixable), the 42-character ones left alone
        t1 = os.path.join(tmp, "t1")
        exe = make_game(t1, ["%s\tpackage02" % LONG, "%s\tpackage04" % OTHER, "HoDMod_17"], [LONG, OTHER])
        items = gamepaths.long_dlc_names(exe)
        check(len(items) == 1 and items[0]["file"] == LONG, "one long name found: %r" % items)
        it = items[0] if items else {}
        check(it.get("installed") == SHORT and it.get("id") == "package02" and it.get("listed") and it.get("fixable"),
              "installed name, id, listed, fixable: %r" % it)
        check(len(it.get("paths", [])) == 1, "its file in dlc/ found once (exe dir and assets' parent are one folder)")
        check(gamepaths.installed_name(OFFICIAL) == OFFICIAL, "a 42-character name is installed as it is")

        # 2. a build that doesn't prune: nothing to say
        t2 = os.path.join(tmp, "t2")
        exe2 = make_game(t2, ["%s\tpackage02" % LONG], [LONG], prunes=False)
        check(gamepaths.long_dlc_names(exe2) == [], "a build without the removal pass is not affected")

        # 3. the fix: file renamed, line rewritten with its id and CRLF kept, backup = old list, our lines still kept
        listp = gamepaths.dlc_list_path(exe)
        before = read(listp)
        res = gamepaths.fix_long_dlc_names(exe)
        check([(x["from"], x["to"]) for x in res["fixed"]] == [(LONG, SHORT)], "fixed: %r" % res)
        check(os.path.isfile(os.path.join(t1, "game", "dlc", SHORT)) and
              not os.path.exists(os.path.join(t1, "game", "dlc", LONG)), "the file renamed to its first 42 characters")
        after = read(listp).decode("utf-8")
        check(after == "%s\tpackage02\r\n%s\tpackage04\r\nHoDMod_17\r\n" % (SHORT, OTHER), "list rewritten: %r" % after)
        check(read(res["backup"]) == before, "the backup holds the old list")
        check(gamepaths.long_dlc_names(exe) == [], "nothing left to fix")
        mk = os.path.join(tmp, "market")
        os.makedirs(os.path.join(mk, "HoDMod_18"))
        os.makedirs(os.path.join(mk, SHORT))   # (the official installed copy: not ours, never listed by keep_listed)
        check(gamepaths._keep_listed(exe, mk) is True, "keep_listed runs on the rewritten list")
        after2 = read(listp).decode("utf-8")
        check(after2 == "%s\tpackage02\r\n%s\tpackage04\r\nHoDMod_18\r\n" % (SHORT, OTHER),
              "keep_listed keeps the build's (renamed) lines and lists ours: %r" % after2)
        try:
            gamepaths.fix_long_dlc_names(exe)
            check(False, "a second fix with nothing to do is refused")
        except ValueError:
            check(True, "")

        # 4. two listed names that come out the same in 42 characters: refused, nothing touched
        t4 = os.path.join(tmp, "t4")
        long2 = SHORT + "ZZ"
        exe4 = make_game(t4, ["%s\tpackage02" % LONG, "%s\tpackage03" % long2], [LONG, long2], nl="\n")
        items4 = gamepaths.long_dlc_names(exe4)
        check(len(items4) == 2 and not any(i["fixable"] for i in items4) and "also comes out" in items4[0]["why"],
              "collision flagged, not fixable: %r" % items4)
        lst4 = read(gamepaths.dlc_list_path(exe4))
        try:
            gamepaths.fix_long_dlc_names(exe4)
            check(False, "fix refused on a collision")
        except ValueError:
            check(True, "")
        try:
            gamepaths.fix_long_dlc_names(exe4, names=[LONG])
            check(False, "fix of a named colliding file refused")
        except ValueError as e:
            check("also comes out" in str(e), "the refusal says why: %s" % e)
        check(read(gamepaths.dlc_list_path(exe4)) == lst4 and os.path.isfile(os.path.join(t4, "game", "dlc", LONG)),
              "nothing changed on a refusal")
        check(not glob.glob(gamepaths.dlc_list_path(exe4) + ".*.hodbak"), "no backup left by a refused fix")

        # 5. a short-named copy next to the long one: a different file -> refused; the same file (setup run again after
        # a fix copies the long one back) -> the long copy deleted and the list names the short one
        t5 = os.path.join(tmp, "t5")
        exe5 = make_game(t5, ["%s\tpackage02" % LONG], {LONG: b"CON one", SHORT: b"CON two"})
        i5 = gamepaths.long_dlc_names(exe5)
        check(len(i5) == 1 and not i5[0]["fixable"] and "different file" in i5[0]["why"], "different twin: %r" % i5)
        t5b = os.path.join(tmp, "t5b")
        exe5b = make_game(t5b, ["%s\tpackage02" % LONG, "HoDMod_17"], {LONG: b"CON same", SHORT: b"CON same"})
        i5b = gamepaths.long_dlc_names(exe5b)
        check(len(i5b) == 1 and i5b[0]["fixable"] and i5b[0]["ops"][0][0] == "delete", "same twin: fixable by delete")
        r5b = gamepaths.fix_long_dlc_names(exe5b)
        d5b = os.path.join(t5b, "game", "dlc")
        check(sorted(os.listdir(d5b)) == [SHORT] and not r5b["problems"], "long duplicate deleted, short kept")
        check(read(gamepaths.dlc_list_path(exe5b)).decode() == "%s\tpackage02\r\nHoDMod_17\r\n" % SHORT, "list names short")
        t5c = os.path.join(tmp, "t5c")   # (the same copy, but named in other letter case: the list must not guess)
        exe5c = make_game(t5c, ["%s\tpackage02" % LONG], {LONG: b"CON same", SHORT.lower(): b"CON same"})
        i5c = gamepaths.long_dlc_names(exe5c)
        check(len(i5c) == 1 and not i5c[0]["fixable"] and "rename it to" in i5c[0]["why"], "case twin refused: %r" % i5c)

        # 6. cut at a space (Windows drops trailing spaces and dots): the short name loses them, in the file and the
        # list, so both match what Windows stores; an id-less (older) line keeps its old id (the long name)
        t6 = os.path.join(tmp, "t6")
        spaced = "Castlevania HoD Legion map pack copy" + "z" * 5 + " v2.bin"   # (42nd character is a space)
        check(spaced[41] == " ", "test name cut at a space")
        dotted = "x" * 40 + "..y"
        exe6 = make_game(t6, ["%s\tpackage02" % spaced, dotted], [spaced, dotted])
        i6 = {i["file"]: i for i in gamepaths.long_dlc_names(exe6)}
        check(i6[spaced]["installed"] == spaced[:41] and i6[dotted]["installed"] == "x" * 40, "trailing space/dot dropped")
        gamepaths.fix_long_dlc_names(exe6)
        check(sorted(os.listdir(os.path.join(t6, "game", "dlc"))) == sorted([spaced[:41], "x" * 40]), "files renamed")
        check(read(gamepaths.dlc_list_path(exe6)).decode() == "%s\tpackage02\r\n%s\t%s\r\n" % (spaced[:41], "x" * 40, dotted),
              "list: no trailing space before the tab; the id-less line keeps its id: %r" % read(gamepaths.dlc_list_path(exe6)))

        # 6b. an interrupted fix (list short already, file still long, not listed): the file is renamed, list unchanged;
        # the opposite (list long, file short already): only the line changes
        t6b = os.path.join(tmp, "t6b")
        exe6b = make_game(t6b, ["%s\tpackage02" % SHORT], [LONG])
        i6b = gamepaths.long_dlc_names(exe6b)
        check(len(i6b) == 1 and i6b[0]["fixable"] and not i6b[0]["listed"] and i6b[0]["ops"][0][0] == "rename",
              "leftover long file: fixable by rename: %r" % i6b)
        lst6b = read(gamepaths.dlc_list_path(exe6b))
        gamepaths.fix_long_dlc_names(exe6b)
        check(os.listdir(os.path.join(t6b, "game", "dlc")) == [SHORT] and read(gamepaths.dlc_list_path(exe6b)) == lst6b,
              "renamed, list unchanged")
        t6c = os.path.join(tmp, "t6c")
        exe6c = make_game(t6c, ["%s\tpackage02" % LONG], [SHORT])
        i6c = gamepaths.long_dlc_names(exe6c)
        check(len(i6c) == 1 and i6c[0]["fixable"] and not i6c[0]["ops"], "file short already: list-only fix: %r" % i6c)
        gamepaths.fix_long_dlc_names(exe6c)
        check(read(gamepaths.dlc_list_path(exe6c)).decode() == "%s\tpackage02\r\n" % SHORT, "only the line changed")

        # 6b2. an unlisted identical "<name> - Copy" (Explorer's copy of an official package) is not offered as a leftover
        t6b2 = os.path.join(tmp, "t6b2")
        body = package(b"x")
        cp = {SHORT: body, SHORT + " - Copy": body, SHORT + " - Copy (2)": body}
        exe6b2 = make_game(t6b2, ["%s\tpackage02" % SHORT], cp)
        i6b2 = gamepaths.long_dlc_names(exe6b2)
        check(i6b2 == [], "unlisted '- Copy' files are not offered: %r" % i6b2)

        # 6b3. the Mod Loader's note for an installed package that ships item icon sheets (icon<NN>_*.dds)
        t6b3 = os.path.join(tmp, "t6b3")
        ico = os.path.join(t6b3, "pkgA", "data", "item", "icon")
        os.makedirs(ico)
        os.makedirs(os.path.join(t6b3, "pkgB", "data", "item", "icon"))
        open(os.path.join(ico, "icon02_extra.dds"), "wb").close()
        open(os.path.join(t6b3, "pkgB", "data", "item", "icon", "readme.txt"), "wb").close()
        n6b3 = ml.icon_sheet_notes({("no-such-mod", "pkgA"): {"folder": os.path.join(t6b3, "pkgA")},
                                    ("no-such-mod", "pkgB"): {"folder": os.path.join(t6b3, "pkgB")}})
        check(len(n6b3) == 1 and "pkgA" in n6b3[0] and "icon sheets" in n6b3[0], "icon-sheet note for pkgA only: %r" % n6b3)

        # 6d. listed but the file is missing; a long file not listed (and no short line): not shown; a non-ASCII name
        t6d = os.path.join(tmp, "t6d")
        uni = "Légion " + "x" * 40
        notlisted = "N" * 43
        exe6d = make_game(t6d, [LONG, uni + "\tpackage03"], [notlisted, uni])
        i6d = {i["file"]: i for i in gamepaths.long_dlc_names(exe6d)}
        check(set(i6d) == {LONG, uni}, "listed ones found, the unlisted file left out: %r" % sorted(i6d))
        check(i6d[LONG]["id"] == LONG and not i6d[LONG]["fixable"] and "not in the DLC folder" in i6d[LONG]["why"],
              "missing file: %r" % i6d.get(LONG))
        check(not i6d[uni]["fixable"] and "ASCII" in i6d[uni]["why"] and i6d[uni]["bytes"] > len(uni), "non-ASCII")

        # 6e. a rename that fails: the list already names the short name (the game keeps the installed copy); the
        # failure is reported, and a second fix finishes it
        t6e = os.path.join(tmp, "t6e")
        exe6e = make_game(t6e, ["%s\tpackage02" % LONG], [LONG])
        real = os.rename
        os.rename = lambda a, b: (_ for _ in ()).throw(PermissionError("in use"))
        try:
            r6e = gamepaths.fix_long_dlc_names(exe6e)
        finally:
            os.rename = real
        check(r6e["problems"] and "in use" in r6e["problems"][0], "failure reported: %r" % r6e)
        check(read(gamepaths.dlc_list_path(exe6e)).decode() == "%s\tpackage02\r\n" % SHORT, "list names short already")
        i6e = gamepaths.long_dlc_names(exe6e)
        check(len(i6e) == 1 and i6e[0]["fixable"] and not i6e[0]["listed"], "still offered (leftover long file)")
        r6e2 = gamepaths.fix_long_dlc_names(exe6e)
        check(not r6e2["problems"] and os.listdir(os.path.join(t6e, "game", "dlc")) == [SHORT], "second fix finishes it")
        check(len(glob.glob(gamepaths.dlc_list_path(exe6e) + ".*.hodbak")) == 2, "each fix kept its own list copy")

        # 6f. round-2 cases: a list-only fix with the short file in other letter case is refused (the game compares
        # case and all); "<long>\t" (tab, no id) keeps the long name as id; a short line with another id is refused;
        # two leftover long files for one short line are refused; a different short-named file in the other dlc
        # folder (next to the game data) is refused; a short-named link is never taken for the same file
        t6f = os.path.join(tmp, "t6f")
        exe6f = make_game(t6f, ["%s\tpackage02" % LONG], [SHORT.lower()])
        i6f = gamepaths.long_dlc_names(exe6f)
        check(len(i6f) == 1 and not i6f[0]["fixable"] and "rename it to" in i6f[0]["why"], "list-only, case: %r" % i6f)
        t6g = os.path.join(tmp, "t6g")
        exe6g = make_game(t6g, ["%s\t" % LONG], [LONG])
        gamepaths.fix_long_dlc_names(exe6g)
        check(read(gamepaths.dlc_list_path(exe6g)).decode() == "%s\t%s\r\n" % (SHORT, LONG), "tab without id: long kept as id")
        t6h = os.path.join(tmp, "t6h")
        exe6h = make_game(t6h, ["%s\tpackage05" % SHORT, "%s\tpackage02" % LONG], [LONG])
        i6h = gamepaths.long_dlc_names(exe6h)
        check(len(i6h) == 1 and not i6h[0]["fixable"] and "listed already with the id" in i6h[0]["why"], "id clash: %r" % i6h)
        t6i = os.path.join(tmp, "t6i")
        exe6i = make_game(t6i, ["%s\tpackage02" % SHORT], [LONG, LONG + "X"])
        i6i = gamepaths.long_dlc_names(exe6i)
        check(len(i6i) == 2 and not any(i["fixable"] for i in i6i), "two leftovers refused: %r" % i6i)
        t6j = os.path.join(tmp, "t6j")
        exe6j = make_game(t6j, ["%s\tpackage02" % LONG], [LONG])
        other = os.path.join(t6j, "other")
        os.makedirs(os.path.join(other, "dlc"))
        with open(os.path.join(other, "dlc", SHORT), "wb") as f:
            f.write(b"CON another package")
        i6j = gamepaths.long_dlc_names(exe6j, os.path.join(other, "assets"))
        check(len(i6j) == 1 and not i6j[0]["fixable"] and "different file" in i6j[0]["why"], "twin in other folder: %r" % i6j)
        a, b = os.path.join(t6j, "game", "dlc", LONG), os.path.join(tmp, "linktest")
        try:
            os.symlink(a, b)
        except OSError:
            b = None   # (no right to make links here: that check is skipped)
        if b:
            check(not gamepaths._same_content(a, b) and not gamepaths._same_content(a, b, cached=False), "a link never counts")
        # 6k. a long name listed twice: the last line's id is kept (as the game does); a listed long name and an unlisted
        # long file for one short line: both refused; the uncached compare sees a same-size, same-time change
        t6k = os.path.join(tmp, "t6k")
        exe6k = make_game(t6k, ["%s\tpackage09" % LONG, "%s\tpackage02" % LONG], [LONG])
        gamepaths.fix_long_dlc_names(exe6k)
        check(read(gamepaths.dlc_list_path(exe6k)).decode() == "%s\tpackage02\r\n" % SHORT, "last id kept: %r"
              % read(gamepaths.dlc_list_path(exe6k)))
        t6l = os.path.join(tmp, "t6l")
        exe6l = make_game(t6l, ["%s\tpackage02" % SHORT, "%s\tpackage02" % (SHORT + "QQ")], [LONG])
        i6l = gamepaths.long_dlc_names(exe6l)
        check(len(i6l) == 2 and not any(i["fixable"] for i in i6l), "listed + leftover collision refused: %r" % i6l)
        fa, fb = os.path.join(t6l, "a.bin"), os.path.join(t6l, "b.bin")
        for f_, data in ((fa, b"AAAA"), (fb, b"AAAA")):
            with open(f_, "wb") as h:
                h.write(data)
        st = os.stat(fb)
        check(gamepaths._same_content(fa, fb), "same files compare the same")
        with open(fb, "wb") as h:
            h.write(b"AAAB")
        os.utime(fb, ns=(st.st_atime_ns, st.st_mtime_ns))
        check(not gamepaths._same_content(fa, fb, cached=False), "uncached compare sees the change")

        # 6m. round-4: "S." next to S (Windows opens "S." as S): refused and never compared as a copy; an unlisted
        # long file that is no HoD package is ignored; a hard link is never "a copy"
        t6m = os.path.join(tmp, "t6m")
        exe6m = make_game(t6m, ["%s\tpackage04" % OTHER], {OTHER: package(b"real")})
        d6m = os.path.join(t6m, "game", "dlc")
        with open("\\\\?\\" + os.path.join(d6m, OTHER + "."), "wb") as f:   # (only \\?\ paths make such a name)
            f.write(package(b"other"))
        with open(os.path.join(d6m, OTHER + " - notes.txt"), "wb") as f:
            f.write(b"not a package")
        i6m = gamepaths.long_dlc_names(exe6m)
        check(len(i6m) == 1 and i6m[0]["file"] == OTHER + "." and not i6m[0]["fixable"] and "space or a dot" in i6m[0]["why"],
              "dot alias refused, the text file ignored: %r" % i6m)
        check(not gamepaths._same_content("\\\\?\\" + os.path.join(d6m, OTHER + "."), os.path.join(d6m, OTHER), cached=False),
              "an alias name never compares as a copy")
        check(read(os.path.join(d6m, OTHER)) == package(b"real"), "the real package untouched")
        lk = os.path.join(t6m, "hardlink.bin")
        os.link(os.path.join(d6m, OTHER), lk)
        check(not gamepaths._same_content(os.path.join(d6m, OTHER), lk, cached=False), "a hard link is not a copy")

        # 6n. round-5: a short name Windows already resolves (device name NUL) is refused before anything is written;
        # a list-only fix needs the short-named file to be a HoD package
        t6n = os.path.join(tmp, "t6n")
        devlong = "nul" + " " * 39 + "tail.bin"   # (cut and trimmed: "nul")
        exe6n = make_game(t6n, ["%s\tpackage02" % devlong], [devlong])
        lst6n = read(gamepaths.dlc_list_path(exe6n))
        i6n = gamepaths.long_dlc_names(exe6n)
        check(len(i6n) == 1 and not i6n[0]["fixable"] and "Windows already has" in i6n[0]["why"], "device name: %r" % i6n)
        check(read(gamepaths.dlc_list_path(exe6n)) == lst6n, "list untouched")
        t6o = os.path.join(tmp, "t6o")
        exe6o = make_game(t6o, ["%s\tpackage02" % LONG], {SHORT: b"just some file"})
        i6o = gamepaths.long_dlc_names(exe6o)
        check(len(i6o) == 1 and not i6o[0]["fixable"] and "not a Harmony" in i6o[0]["why"], "list-only non-package: %r" % i6o)

        # 7. the loader's route: refused while the game runs; then fixes; state() lists the names for the page
        t7 = os.path.join(tmp, "t7")
        exe7 = make_game(t7, ["%s\tpackage02" % LONG], [LONG])
        cfg = {"exe": exe7, "content_root": os.path.join(t7, "content")}
        ml.config = lambda: cfg
        ml._need_configured = lambda: cfg
        out = []
        h = types.SimpleNamespace(body=lambda n=0: json.dumps({"names": [LONG]}).encode(),
                                  send_json=lambda obj, code=200: out.append(obj), send_error=lambda c: out.append(c))
        ml.game_running = lambda: True
        try:
            ml.Handler.route(h, "/api/dlc/fix_names", {})
            check(False, "refused while the game runs")
        except chapterpack.PackError as e:
            check("close the game" in str(e), "running: %s" % e)
        check(os.path.isfile(os.path.join(t7, "game", "dlc", LONG)), "nothing renamed while the game runs")
        ml.game_running = lambda: False
        st = ml.state(False)
        check([i["file"] for i in st.get("dlc_long_names", [])] == [LONG] and st.get("dlc_long_note"),
              "state() carries the long names: %r" % st.get("dlc_long_names"))
        ml.Handler.route(h, "/api/dlc/fix_names", {})
        check(out and out[-1].get("ok") and out[-1]["result"]["fixed"][0]["to"] == SHORT, "route fixed it: %r" % out[-1:])
        check(ml.state(False).get("dlc_long_names") == [], "state() has none left")
        try:
            ml.Handler.route(h, "/api/dlc/fix_names", {})
            check(False, "a second request is refused")
        except chapterpack.PackError as e:
            check("can't be renamed" in str(e) or "needs a shorter" in str(e), "second: %s" % e)
    finally:
        shutil.rmtree("\\\\?\\" + tmp if os.name == "nt" else tmp, ignore_errors=True)   # (\\?\: it holds a name ending in ".")
    print("%d ok, %d failed" % (ok, fails))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
