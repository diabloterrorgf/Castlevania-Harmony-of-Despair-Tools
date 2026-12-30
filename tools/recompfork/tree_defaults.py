"""build-hodfork.cmd helpers for fork worktrees (T-recomp-build-worktree-dlc).

  tree_defaults.py options TREE [build.py options...]
      Prints the build.py options to add for TREE: a worktree has no game\\ or dlc\\ of its own, and build.py then
      finds no title update and re-extracts the assets without it. When TREE lacks game\\ (no package file in it) and
      no --game is given, prints --game <main tree>\\game\\<its package>; when TREE lacks dlc\\ and no --dlc-dir is
      given, prints --dlc-dir <main tree>\\dlc. The main tree is recomps\\hodfork\\HarmonyRecomp. Prints nothing when
      nothing is needed. One line, paths in double quotes (for cmd's for /f).

  tree_defaults.py install-dlc INSTALL_DIR [SOURCE]
      Copies the official DLC content (user\\0000000000000000: the unpacked packages and their Headers, which the game
      writes at its first start) into a new install, so a kit can install a level before the game first ran (kits
      refuse a level install without an official DLC header). SOURCE defaults to the fork's base install,
      recomps\\hodfork\\game\\user\\0000000000000000. An install that already has it is left alone (the game's own copy).
      Never writes anywhere but INSTALL_DIR.

Exit 0 on success (also "nothing to do"), 1 on an error (printed).
"""
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
FORK = os.path.normpath(os.path.join(HERE, "..", "..", "recomps", "hodfork"))
MAIN_TREE = os.path.join(FORK, "HarmonyRecomp")
DLC_USER = os.path.join("user", "0000000000000000")
DEFAULT_SOURCE = os.path.join(FORK, "game", DLC_USER)


def _files(folder):
    try:
        return sorted(n for n in os.listdir(folder) if os.path.isfile(os.path.join(folder, n)))
    except OSError:
        return []


def _given(extra, name):
    return any(a == name or a.startswith(name + "=") for a in (x.strip('"') for x in extra))


def options(tree, extra, main_tree=MAIN_TREE):
    """-> the list of options to add (each a str; paths unquoted)."""
    tree, main_tree = os.path.abspath(tree), os.path.abspath(main_tree)
    out = []
    if os.path.normcase(tree) == os.path.normcase(main_tree):
        return out
    if not _files(os.path.join(tree, "game")) and not _given(extra, "--game"):
        packages = _files(os.path.join(main_tree, "game"))
        if len(packages) != 1:
            raise RuntimeError("%s has no game\\ and %s\\game holds %d files, not one package: pass --game"
                               % (tree, main_tree, len(packages)))
        out += ["--game", os.path.join(main_tree, "game", packages[0])]
    if not os.path.isdir(os.path.join(tree, "dlc")) and not _given(extra, "--dlc-dir"):
        if not os.path.isdir(os.path.join(main_tree, "dlc")):
            raise RuntimeError("%s has no dlc\\ and neither has %s: pass --dlc-dir" % (tree, main_tree))
        out += ["--dlc-dir", os.path.join(main_tree, "dlc")]
    return out


def install_dlc(install, source=DEFAULT_SOURCE):
    """-> a line saying what was done. Copies source into install\\user\\0000000000000000 when that is missing."""
    target = os.path.join(os.path.abspath(install), DLC_USER)
    if os.path.exists(target):
        return "DLC content: %s is already there (kept)" % target
    if not os.path.isdir(source):
        return "DLC content: not copied (no %s; the game installs it at its first start)" % source
    tmp = target + ".part"
    if os.path.exists(tmp):
        shutil.rmtree(tmp)
    shutil.copytree(source, tmp)
    os.replace(tmp, target)
    return "DLC content: copied %s -> %s" % (source, target)


def main(argv):
    if len(argv) >= 2 and argv[0] == "options":
        try:
            opts = options(argv[1], argv[2:])
        except RuntimeError as e:
            print("tree_defaults: %s" % e, file=sys.stderr)
            return 1
        if opts:
            print(" ".join('"%s"' % o if not o.startswith("--") else o for o in opts))
            print("tree_defaults: worktree build uses " + " ".join(opts), file=sys.stderr)
        return 0
    if len(argv) in (2, 3) and argv[0] == "install-dlc":
        try:
            print(install_dlc(*argv[1:]))
        except OSError as e:
            print("tree_defaults: DLC content not copied: %s" % e, file=sys.stderr)
            return 1
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
