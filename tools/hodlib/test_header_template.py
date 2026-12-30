"""build_package.header_template's words when no official DLC is unpacked yet (B-le-install-before-first-start): an
OpenHoD copy with DLC files in its dlc folder asks for a first start, one without any DLC gets a header of the tools' own
(T-editor-openhod-audit: no level needs an official DLC there); any other game keeps the old message.
Run: .venv/Scripts/python.exe -I tools/hodlib/test_header_template.py"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import build_package, library, toolcaps   # noqa: E402

FAILS = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def said(headers):
    try:
        return "took " + build_package.header_template(headers)
    except ValueError as e:
        return str(e)


def main():
    keep = library.PATHS.get("exe"), library.CONTENT
    with tempfile.TemporaryDirectory() as d:
        game, content, headers = (os.path.join(d, n) for n in ("game", "content", "headers"))
        for p in (os.path.join(game, "dlc"), content, headers):
            os.makedirs(p)
        exe = os.path.join(game, "harmonyrecomp.exe")
        for p in (exe, os.path.join(game, "dlc", "A" * 42)):
            open(p, "wb").write(b"x")
        stamp = os.path.join(game, "openhod.json")
        open(stamp, "w").write("{}")
        library.PATHS["exe"], library.CONTENT = exe, content
        os.environ["HOD_LOADER_DATA"] = os.path.join(d, "loader")
        try:
            check("start the game once first" in said(headers), "OpenHoD with DLC files not unpacked: start it once")
            os.remove(os.path.join(game, "dlc", "A" * 42))
            own = os.path.join(d, "loader", "package_header.bin")
            check(said(headers) == "took " + own, "OpenHoD without DLC files: a header of the tools' own")
            h = open(own, "rb").read()
            # (as the game's runtime writes one: device 1, marketplace content, title id, license mask; no name yet)
            check(len(h) == 332 and h[:8] == bytes.fromhex("0000000100000002") and not any(h[8:320])
                  and h[320:] == bytes.fromhex("58410a7a0000000001000000"), "its fields")
            open(own, "wb").write(b"damaged")
            check(said(headers) == "took " + own and open(own, "rb").read() == h, "a damaged one is made again")
            os.rmdir(os.path.join(game, "dlc"))
            check(said(headers) == "took " + own, "OpenHoD without a dlc folder: the same")
            # the Mod Loader's game counts when library.PATHS is another one or none (its first run), and so do its folders
            library.PATHS["exe"] = None
            toolcaps.follow(lambda: exe)
            check(said(headers) == "took " + own, "the Mod Loader's OpenHoD, found by nobody else: the same")
            theirs = os.path.join(headers, "2DFBA40020122B64483033DAAF9ABDCA3D88E1CB58.header")
            open(theirs, "wb").write(b"x" * 332)
            check(said(headers) == "took " + theirs, "an official DLC's header in its folder is taken")
            os.remove(theirs)
            toolcaps.follow(None)
            library.PATHS["exe"] = exe
            os.makedirs(os.path.join(game, "dlc"))
            open(os.path.join(game, "dlc", "A" * 42), "wb").write(b"x")
            os.remove(stamp)
            check("no official DLC header found" in said(headers), "another game with a dlc folder: the old message")
            h = os.path.join(headers, build_package.HEADER_TEMPLATE + ".header")
            open(h, "wb").write(b"x" * 332)
            check(said(headers) == "took " + h, "a header is taken when there is one")
        finally:
            library.PATHS["exe"], library.CONTENT = keep
    print("%d failed" % len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
