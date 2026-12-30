"""Every shipped example mod that puts something in a package (examples/**/hodmod.json and examples/**/*.hodmod: format 2
with items, characters or art; format 1 with "packages") installs: a format 2 one goes through the shared package's plan as
the Mod Loader makes it (sharedpack.plan), a format 1 one's packages are assembled (modpackage.assemble), so an example whose
recipe or item is wrong fails here and not first in a game test.

  python -I tools/hodlib/test_example_packages.py

Always: every example is read as the Mod Loader reads it (hodmod.Patch), and every package make entry of a kind whose
run makes more than one file (rom-sprite: the .opd, its .csr pages and the .col; rom-sound: the .xsb and the .xwb)
names a folder or takes one output ("take"); a plain file name there would leave the run's other files behind.
Golden (the player's own files, read only; each example skipped with a note when its game or the dev game is absent):
the example's resources taken from the player's game into a temporary loader folder, then every package assembled at
package number 40 with the older PC build's files, every made file under the package's own folders.
Where the files are looked for: HOD_FILES_ROOT (default: the checkout root) holds the ROM zips, the .jar zip and
recomps/gamefiles; STEAM_COMMON (default: the first of C:/Program Files (x86)/Steam/steamapps/common and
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
from hodlib import gamepaths, hodmod, modpackage, resources, sharedpack  # noqa: E402
from hodlib import gamefiles  # noqa: E402
import pack_hodmod  # noqa: E402

FAILS = []
ASSEMBLED = []   # (examples whose packages were assembled: the rest were checked by shape only)
FILES = os.environ.get("HOD_FILES_ROOT", REPO)
GAME = gamefiles.GAME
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


def builds(m):
    """Whether a manifest puts something in a package."""
    return bool(m.get("packages") or m.get("format_version") == 2 and (m.get("items") or m.get("characters") or m.get("art")))


def examples():
    """[(name, hodmod bytes or the reason it can't be packed)] of every shipped example that builds packages: a folder
    packed as its README says (examples/wasm/pack_hodmod.py, which runs the Mod Loader's own read), a .hodmod as is."""
    out = []
    for p in sorted(glob.glob(os.path.join(REPO, "examples", "**", "hodmod.json"), recursive=True)):
        with open(p, encoding="utf-8") as f:
            if not builds(json.load(f)):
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
        if builds(json.loads(zipfile.ZipFile(io.BytesIO(data)).read("hodmod.json"))):
            out.append((os.path.relpath(p, REPO).replace("\\", "/"), data))
    return out


def shape(name, g):
    for spec in g.m["packages"] or []:
        for rel, r in spec.get("make", {}).items():
            if r["kind"] in MULTI:
                check(rel.endswith("/") or bool(r.get("take")), "%s: package %s's %s entry %s names a folder or takes "
                      "one output (a run makes %s)" % (name, spec["id"], r["kind"], rel, MULTI[r["kind"]]))


def held(name, data):
    """A move that goes on while a button is held keeps the attack going, too: the game ends it with the first swing, and then not even
    a weapon with the turns in its own art hits again (B-examples-held-spin-no-hit). Mod makers copy the examples."""
    m = json.loads(zipfile.ZipFile(io.BytesIO(data)).read("hodmod.json"))
    who = list(m.get("characters") or ()) + list(((m.get("behaviour") or {}).get("characters") or {}).values())
    for rule in [r for c in who if isinstance(c, dict) for r in c.get("held") or ()]:
        check(rule.get("phase") == {"field": "attack_phase", "held": 2, "release": 3}, "%s: the held rule of state %s keeps the attack going" % (name, rule.get("state")))


def dump_of(src):
    codes = [a.get("game_code") for a in src["accept"]]
    for c in codes:
        for p in WHERE.get(c, ()):
            if os.path.isfile(p):
                return p
    return None


def _or_none(read, rel):
    try:
        return read(rel)
    except OSError:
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
            taken = next(s for s in st["sources"] if s["id"] == src["id"])
            check(taken["state"] == "ready", "%s: its resources taken from %s" % (name, os.path.basename(p)))
            if taken["state"] != "ready":
                return
    if m.get("mod2"):
        want = sharedpack.Want(m["mod2"], g.files, g.sha256, res, tuple(sorted(res.values().items())) if res else ())
        plan = sharedpack.plan([want], {}, lambda rel: _or_none(read, rel), PKG, sharedpack.Cache(os.path.join(tmp, "parts", g.id)))
        if any("needs ffmpeg" in w for w in plan.failed.values()):
            print("skip  %s: its sound needs ffmpeg, which is not set up" % name)
            return
        art = sorted(p for p in plan.listing if p.lower().endswith((".opd", ".xsb")))
        ASSEMBLED.append(name)
        want_art = sum(i.art is not None for i in m["mod2"].items) + len(m["mod2"].sounds)
        check(not plan.failed and len(plan.numbers) == len(m["mod2"].items) and len(art) >= want_art,
              "%s: in the shared package: %d item(s), %d files, art and sounds: %s%s%s" % (
                  name, len(plan.numbers), len(plan.listing), ", ".join(art) or "none", " FAILED: %s" % plan.failed if plan.failed else "",
                  "; notes: %s" % plan.notes if plan.notes else ""))
        check(not plan.notes, "%s: nothing to note" % name)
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
        held(name, data)
    if not os.path.isfile(EXE) or not os.path.isdir(CONTENT):
        print("skip: the older PC build is not at %s: no package was assembled" % GAME)
    else:
        stack = hodmod.Stack(hodmod.exe_game_data(EXE), None, CONTENT)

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
