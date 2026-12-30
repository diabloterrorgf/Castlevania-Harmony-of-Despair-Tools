"""What the tools say when a player's PC can't build a module with the kit HoD Tools brings (hodlib/pckit.py). Made-up kits and games.

usage: py -3 -I tools/hodlib/test_pckit.py"""
import json
import os
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))
os.environ.pop("HOD_PC_KIT", None)
from hodlib import enemymodule as em, enemyproxy, gamepaths, pckit, relocmodule  # noqa: E402

FAILS = []
RECIPE = {"stamp": "s", "modules": [], "compile": [], "module_flags": [], "link": []}


def check(ok, what, said=""):
    print("%s  %s%s" % ("ok  " if ok else "FAIL", what, "" if ok else ": %r" % (said,)))
    if not ok:
        FAILS.append(what)


def put(top, name, text=""):
    path = os.path.join(top, *name.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path


def main():
    with tempfile.TemporaryDirectory() as top:
        kit, exe = os.path.join(top, "kit"), put(top, "game/harmonyrecomp.exe")
        gamepaths.detect = lambda: {"exe": exe, "game_data": None, "content_root": None, "layout": "test"}
        for _, name in pckit.PROGRAMS:
            put(kit, "programs/" + name)
        put(kit, "config/harmonyrecomp_config_tu2.toml")
        put(kit, "headers/rex/rex/ppc/image.h", "struct PPCRelocatableImage {\n  static constexpr uint32_t kVersion = 2;\n")

        def listed():
            out = {}
            for d, _, names in os.walk(kit):
                for n in names:
                    path = os.path.join(d, n)
                    out[os.path.relpath(path, kit).replace(os.sep, "/")] = [os.path.getsize(path), ""]
            put(kit, "files.json", json.dumps({n: v for n, v in out.items() if n != "files.json"}))

        def said():
            pckit._WHOLE.clear()
            em.PROFILES["hodfork"] = pckit.profile(em.HODFORK, kit)
            return em.available("hodfork")
        put(kit, "recipe.json", json.dumps(RECIPE))
        library = put(kit, "programs/rexbase.dll", "x")
        listed()
        check(said() == pckit.NO_GAME, "a whole kit: only the game's files are missing", said())
        whole = json.dumps(RECIPE)
        for text, what in ((whole[:30], "cut off"), ("", "empty"), ("[]", "another kind"), ("{}", "without its parts")):
            put(kit, "recipe.json", text)
            check("recipe.json" in said() and "isn't whole" in said(), "a recipe %s: the tools start and say so" % what, said())
        os.remove(os.path.join(kit, "recipe.json"))
        os.environ["HOD_PC_KIT"] = kit
        check(pckit.folder() == os.path.abspath(kit) and "recipe.json" in said(), "a kit that lost its recipe is still one, and says so", said())
        del os.environ["HOD_PC_KIT"]
        put(kit, "recipe.json", whole)
        put(kit, "programs/rexbase.dll", "")
        check("rexbase.dll" in said(), "a cut off library of the translator: said", said())
        os.remove(library)
        check("rexbase.dll" in said(), "a library of the translator that is gone: said", said())
        put(kit, "programs/rexbase.dll", "x")
        for _, name in pckit.PROGRAMS:
            os.remove(os.path.join(kit, "programs", name))
            check(name in said() and "isn't whole" in said(), "a virus scanner took %s: said, with what helps" % name, said())
            put(kit, "programs/" + name)
        known, enemyproxy._sdk_image_known = enemyproxy._sdk_image_known, lambda folder: None
        for have, want in ((1, pckit.OLD_GAME), (2, pckit.NO_GAME), (3, pckit.OLD_TOOLS), (None, pckit.NO_GAME)):
            relocmodule.game_sdk_image = lambda folder, v=have: v
            check(said() == want, "a game whose SDK asks for %s, a kit for 2" % have, said())
        enemyproxy._sdk_image_known = known
    print("%d FAILED" % len(FAILS) if FAILS else "all passed")
    return bool(FAILS)


if __name__ == "__main__":
    sys.exit(main())
