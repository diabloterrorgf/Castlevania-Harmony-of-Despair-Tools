"""Offline test: the Level Editor numbers format 2 items from the shared package in the MARKETPLACE folder
(B-tools-editor-mod2-numbers: server.slot_numbers looked in the content root, found no package and gave no numbers).

  .venv/Scripts/python.exe -I tools/hodlib/test_editor_slot_numbers.py

No game is needed: the Mod Loader is a stub, the package folder a temp one.
"""
import os
import sys
import tempfile
import types

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [TOOLS, os.path.join(TOOLS, "editor")]
from hodlib import levelrefs, mod2check  # noqa: E402
from modloader import modloader as real_ml  # noqa: E402
import server  # noqa: E402

FAILS = []


def check(ok, what):
    print("%s  %s" % ("ok  " if ok else "FAIL", what))
    if not ok:
        FAILS.append(what)


def main():
    root = tempfile.mkdtemp(prefix="edslots_")
    market = real_ml.marketplace({"content_root": root})
    pkg = os.path.join(market, "HoDGameMod_63")
    asked, given = [], {"item-uuid": ("consumable", 64, 2385)}
    patch = types.SimpleNamespace(m={"mod2": True})
    hm = types.SimpleNamespace(patches=lambda: [patch], catalog=lambda: {}, saved=lambda: {}, slots_path="x",
                               v1_item_uuid=lambda p, c: None)
    ml = types.SimpleNamespace(HODMODS=hm, config=lambda: {"content_root": root}, marketplace=real_ml.marketplace)
    old = server.mod_loader, mod2check.shared_folders, mod2check.installed_numbers, levelrefs.slot_numbers
    try:
        server.mod_loader = lambda: ml
        mod2check.shared_folders = lambda d: asked.append(d) or ([pkg] if d == market else [])
        mod2check.installed_numbers = lambda f: given if f == pkg else {}
        levelrefs.slot_numbers = lambda patches, saved, path, cat, uuids, given, places=None: given
        got = server.slot_numbers()
        check(asked == [market], "the shared package is looked for in the marketplace folder (%s)" % asked)
        check(got == given, "the editor gets the installed package's numbers (%s)" % got)
        ml.config = lambda: {}
        asked.clear()
        check(server.slot_numbers() == {} and asked == [], "no content folder: no numbers, nothing looked for")
    finally:
        server.mod_loader, mod2check.shared_folders, mod2check.installed_numbers, levelrefs.slot_numbers = old


if __name__ == "__main__":
    main()
    print("%d failed" % len(FAILS) if FAILS else "all ok")
    sys.exit(bool(FAILS))
