"""Writes the unpacked player module images the charhost tests read: out/<name>_image.bin, and out/<name>_tu2_image.bin with
the title update's patch applied (the code the game runs). From the development checkout's own copy of the game; nothing of it
is kept in the repository.

    py -3 -I tools/hodproxy/tests/harness/make_images.py [folder with data/player_dll, for a worktree that has none]
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools", "hodlib"))
sys.path.insert(0, os.path.join(ROOT, "tools", "charhost"))
import template  # noqa: E402
import tu2image  # noqa: E402


def module_path(name, assets):
    t = template.load(name)
    if not assets:
        return template.default_module(t)
    return os.path.join(assets, *t["module"]["path"].split("/"))


def main(argv):
    assets = argv[1] if len(argv) > 1 else None
    out = os.path.join(HERE, "out")
    os.makedirs(out, exist_ok=True)
    for name, tu2 in (("simon", False), ("soma", False), ("soma", True), ("alucard", True), ("shanoa", True)):
        path = module_path(name, assets)
        if not path or not os.path.isfile(path):
            sys.exit("no copy of %s's module here: name the game's assets folder" % name)
        with open(path, "rb") as f:
            xex = f.read()
        bad = template.check_module(template.load(name), xex)
        if bad:
            sys.exit("%s: %s" % (path, "; ".join(bad)))
        image = template.unpack(xex)
        if tu2:
            with open(path + "p", "rb") as f:
                image = tu2image.patched(xex, f.read(), image)
        with open(os.path.join(out, name + ("_tu2" if tu2 else "") + "_image.bin"), "wb") as f:
            f.write(image)
    print("images written to", out)


if __name__ == "__main__":
    main(sys.argv)
