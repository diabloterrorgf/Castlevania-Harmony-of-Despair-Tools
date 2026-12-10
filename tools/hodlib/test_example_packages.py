"""Every shipped example mod that builds packages (examples/**/hodmod.json and examples/**/*.hodmod with "packages")
installs: its packages are assembled as the Mod Loader assembles them (modpackage.assemble), so an example that names
only part of what its recipe makes ("rom-sprite also made ..., which the package does not take") fails here and not
first in a game test.

  python -I tools/hodlib/test_example_packages.py

Always: every example is read as the Mod Loader reads it (hodmod.Patch), and every package make entry of a kind whose
run makes more than one file (rom-sprite: the .opd, its .csr pages and the .col; rom-sound: the .xsb and the .xwb)
names a folder or takes one output ("take"); a plain file name there would leave the run's other files behind.
Golden (the player's own files, read only; each example skipped with a note when its game or the dev game is absent):
the example's resources taken from the player's game into a temporary loader folder, then every package assembled at
package number 40 with the dev Wrexxial game's files, every made file under the package's own folders.
Where the files are looked for: HOD_FILES_ROOT (default: the checkout root) holds the ROM zips, the .jar zip and
recomps/wrexxial/game; STEAM_COMMON (default: the first of C:/Program Files (x86)/Steam/steamapps/common and
X:/STEAM/steamapps/common that has the game) the Steam games. Nothing is written but a temporary folder.
"""
import glob
import io
import json
import os
import shutil
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
sys.path.insert(0, os.path.join(REPO, "examples", "wasm"))
from hodlib import gamepaths, hodmod, modpackage, resources  # noqa: E402
import pack_hodmod  # noqa: E402

FAILS = []
ASSEMBLED = []   # (examples whose packages were assembled: the rest were checked by shape only)
FILES = os.environ.get("HOD_FILES_ROOT", REPO)
GAME = os.path.join(FILES, "recomps", "wrexxial", "game")
EXE = os.path.join(GAME, "harmonyrecomp.exe")
CONTENT = os.path.join(GAME, "user", "0000000000000000", gamepaths.TITLE_ID, "00000002")
STEAMS = [s for s in (os.environ.get("STEAM_COMMON"), "C:/Program Files (x86)/Steam/steamapps/common",
                      "X:/STEAM/steamapps/common") if s]
PKG = 40   # (a free package number for the assembles: renumbered names are checked, nothing is installed)
# (kinds whose one run makes several files: a make entry of these names a folder, or takes one of them)
MULTI = {"rom-sprite": "the .opd, its .csr pages and the .col", "rom-sound": "the .xsb and the .xwb"}


def _steam(*rel):
    return [os.path.join(s, *rel) for s in STEAMS]


# (game_code -> where the player's copy may be: the paths the game's own tests read)
WHERE = {
    "COTM-STEAM": _steam("Bloodstained Curse of the Moon", "exe", "COTM.exe"),
    "COTM2-STEAM": _steam("Bloodstained Curse of the Moon 2", "game.exe"),
    "CSPLUS-STEAM": _steam("Cave Story+", "CaveStory+.exe"),
    "LAMULANA-STEAM": _steam("La-Mulana", "LaMulanaWin.exe"),
    "LUNANIGHTS-STEAM": _steam("Touhou Luna Nights", "touhou_luna_nights.exe"),
    "GESTALT-STEAM": _steam("Gestalt", "Gestalt.exe"),
    "LAMULANA2-STEAM": _steam("La-Mulana 2", "LaMulana2.exe"),
    "RKS-STEAM": _steam("Rosenkreuzstilette", "rks.exe"),
    "RKSF-STEAM": _steam("Rosenkreuzstilette Freudenstachel", "rksf.exe"),
    "OOS-J2ME": [os.path.join(FILES, "Castlevania-Order-of-Shadows_J2ME_EN_v108.zip"),
                 os.path.join(FILES, "Castlevania-Order-of-Shadows_J2ME_EN_v108-Motorola-A1000.jar")],
    "PC98-RUSTY": [os.path.join(FILES, "Rusty (Japan) (T-En by 46 OkuMen v1.0.3) (Harddisk).zip"),
                   os.path.join(os.path.expanduser("~"), "Downloads",
                                "Rusty (Japan) (T-En by 46 OkuMen v1.0.3) (Harddisk).zip")],
}


def check(cond, what):
    print(("ok    " if cond else "FAIL  ") + what)
    if not cond:
        FAILS.append(what)


def examples():
    """[(name, hodmod bytes or the reason it can't be packed)] of every shipped example that builds packages: a folder
    packed as its README says (examples/wasm/pack_hodmod.py, which runs the Mod Loader's own read), a .hodmod as is."""
    out = []
    for p in sorted(glob.glob(os.path.join(REPO, "examples", "**", "hodmod.json"), recursive=True)):
        with open(p, encoding="utf-8") as f:
            if not json.load(f).get("packages"):
                continue
        folder = os.path.dirname(p)
        name = os.path.relpath(folder, REPO).replace("\\", "/")
        if os.path.isfile(os.path.join(folder, "make_example.py")):
            continue   # (packed by its own make_example.py, files/ layout; its shipped .hodmod is read below)
        try:
            out.append((name, pack_hodmod.pack(folder)[1]))
        except (ValueError, OSError, hodmod.PatchError) as e:
            out.append((name, "%s" % e))
    for p in sorted(glob.glob(os.path.join(REPO, "examples", "**", "*.hodmod"), recursive=True)):
        with open(p, "rb") as f:
            data = f.read()
        if json.loads(zipfile.ZipFile(io.BytesIO(data)).read("hodmod.json")).get("packages"):
            out.append((os.path.relpath(p, REPO).replace("\\", "/"), data))
    return out


def shape(name, g):
    for spec in g.m["packages"]:
        for rel, r in spec.get("make", {}).items():
            if r["kind"] in MULTI:
                check(rel.endswith("/") or bool(r.get("take")), "%s: package %s's %s entry %s names a folder or takes "
                      "one output (a run makes %s)" % (name, spec["id"], r["kind"], rel, MULTI[r["kind"]]))


def dump_of(src):
    codes = [a.get("game_code") for a in src["accept"]]
    for c in codes:
        for p in WHERE.get(c, ()):
            if os.path.isfile(p):
                return p
    return None


def golden(name, g, tmp, read):
    m = g.m
    res = None
    if m.get("resources"):
        res = resources.Resources(os.path.join(tmp, "hodmods"), g.id, m["resources"])
        for src in m["resources"]["sources"]:
            p = dump_of(src)
            if p is None:
                print("skip  %s: the player's %s is not here" % (name, src["label"]))
                return
            try:
                st = res.extract(src["id"], p)
            except resources.ResourceError as e:   # (a Steam game wrapped in SteamStub: its keys need the player's
                # Steamless copy, which the tests don't make)
                print("skip  %s: %s" % (name, e))
                return
            check(st["ready"], "%s: its resources taken from %s" % (name, os.path.basename(p)))
            if not st["ready"]:
                return
    for spec in m["packages"]:
        try:
            files = modpackage.assemble(spec, g.files, res, PKG, read, mod_id=g.id)
        except (modpackage.ModPackageError, OSError, hodmod.PatchError) as e:
            check(False, "%s: package %s assembled (%s)" % (name, spec["id"], e))
            continue
        made = sorted(files)
        ASSEMBLED.append(name)
        check(bool(made), "%s: package %s assembled at %d: %d files (%s)" % (
            name, spec["id"], PKG, len(made), ", ".join(made[:6]) + (" ..." if len(made) > 6 else "")))


def main():
    found = examples()
    check(len(found) >= 10, "%d shipped examples build packages" % len(found))
    loaded = []
    for name, data in found:
        try:
            if isinstance(data, str):
                raise hodmod.PatchError(data)
            g = hodmod.Patch(data)
        except hodmod.PatchError as e:
            check(False, "%s: packed and read as the Mod Loader reads it (%s)" % (name, e))
            continue
        loaded.append((name, g))
        shape(name, g)
    if not os.path.isfile(EXE) or not os.path.isdir(CONTENT):
        print("skip: the dev Wrexxial game is not at %s: no package was assembled" % GAME)
    else:
        stack = hodmod.Stack(hodmod._wrexxial_game_data(EXE), None, CONTENT)

        def read(rel):   # (as the Mod Loader's: the game's own file, or an official DLC's)
            b = stack.original(rel)
            if b is None:
                raise OSError("the game's %s is missing" % rel)
            return b
        tmp = tempfile.mkdtemp(prefix="test-example-packages-")
        try:
            for name, g in loaded:
                golden(name, g, tmp, read)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    print("\n%d of %d examples assembled; the others were checked by shape only (their game or the dev game is not "
          "here)" % (len(set(ASSEMBLED)), len(found)))
    print("\n%d failed" % len(FAILS) if FAILS else "\nall passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
