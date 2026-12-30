"""Where the game keeps its files, found from where these tools are.

Three layouts work without any setup:
  * the development checkout: game/game-data and game/content next to tools/ (run-game.ps1 passes them);
  * the tools placed next to the game's exe (the drop-in package): the exe, its launch scripts and
    harmonyrecomp.toml, then HarmonyRecomp's own defaults;
  * HarmonyRecomp's defaults alone: game data in %LOCALAPPDATA%\\HarmonyRecomp\\game-data, DLC and saves in
    Documents\\harmonyrecomp (the release setup and its importer put them there).
Both recomps work: Dojutsu's Harmony (game-data next to the exe) and the older PC build (assets next to the
exe; DLC and saves in Documents\\harmonyrecomp unless a launch script passes --user_data_root;
OpenHoD: in the folder user beside the exe, hodlib/saveplace.py).
paths.json next to tools/ ({"exe", "game_data", "content_root"}, any of them) overrides what is found
(tools/use_game.py writes it for a chosen exe).
"""
import ctypes
import json
import os
import re
import tempfile
import threading
import time
import uuid

from . import buildtarget
from . import longpaths   # (its import lets this process open paths of 260 characters and more)

def long_path(p):
    """The path under its long names (a compiled program can see its own folder under 8.3 names, HODEDI~1)."""
    if os.name != "nt" or "~" not in p:
        return p
    buf = ctypes.create_unicode_buffer(32768)
    n = ctypes.windll.kernel32.GetLongPathNameW(p, buf, len(buf))
    return buf.value if 0 < n < len(buf) else p


def spelled(root, rel):
    """rel (with /) in root as an absolute path, in the letters the disk has it: the tools name the game's files in lower case, the
    game's own names have capitals (data/sound/VX_CIMON.xsb), and Android and Linux tell the two apart. What isn't there keeps rel's own
    letters. Nothing is looked up when the path is there as given, as always on Windows."""
    path = os.path.join(root, *rel.split("/"))
    if os.path.exists(path):
        return path
    at = root
    for part in rel.split("/"):
        if not os.path.exists(os.path.join(at, part)):
            try:
                part = next((n for n in sorted(os.listdir(at)) if n.lower() == part.lower()), part)
            except OSError:
                pass
        at = os.path.join(at, part)
    return at


def same_file(a, b):
    """Whether two paths name the same file: by the file itself, so 8.3 names, junctions and case do not matter."""
    if not a or not b:
        return False
    try:
        return os.path.samefile(a, b)
    except (OSError, ValueError):
        return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))


ROOT = long_path(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
TITLE_ID = "58410A7A"
EXE_NAMES = buildtarget.exe_names()   # (OpenHoD.exe, then its name up to 2026-12; without .exe on Linux)
GAME_CONFIG = buildtarget.CONFIG   # (a copy's own: game_config_path)
LAUNCHER_NAME = "Harmony of Despair.exe"   # Dojutsu's release launcher: setup, then its own start window (not the game)
SETUP_SCRIPT = "Setup-Harmony.ps1"          # what that window's Play button runs: setup if needed, then the game
# Strings that tell the two HarmonyRecomp builds apart (in their exes).
FAMILY_MARKERS = (("dojutsu", b"Harmony chapter unlock: DLC chapters follow Chapter 6"),
                  ("harmonyrecomp", b"[dlc] dlc_packages.txt missing next to the exe"))


# Content packages this project writes (editor levels, chapters installed by the mod loader, their work and
# backup folders). They are never a source of assets: the editor's catalogs, sprites, items and music lists come
# from the base game and official DLC only. They still count as installed chapters and taken package numbers.
CUSTOM_PREFIXES = ("HoDEditor", "HoDMod_", "hodmod_", "HoDMusic_", "HoDGameMod_", "HoDTitles_")   # (HoDMusic_NN:
# music packs, hodlib/musicpack.py; HoDGameMod_NN: game mods' own packages, hodlib/modpackage.py; HoDTitles_NN: the
# Mod Loader's titles of chapters in packages 64-99, hodlib/titlepack.py)


# The official DLC by package number (folder names follow the player's package files, so they differ per machine).
OFFICIAL_NAMES = {1: "Pyramid Map Pack", 2: "One Who is Many", 3: "Lord of Flies", 4: "Origins", 7: "Legend of Fuma",
                  11: "Julius Belmont", 12: "Maria Renard", 13: "Richter Belmont", 14: "Yoko Belnades",
                  15: "Simon Belmont", 16: "Getsu Fuma", 28: "Music Pack 1", 29: "Music Pack 2"}


def package_name(folder_name, pkg):
    """What to call a content package: the official DLC by its name, anything else by its folder."""
    return OFFICIAL_NAMES.get(pkg) if is_official(folder_name) and pkg in OFFICIAL_NAMES else folder_name


def is_official(folder_name):
    return not folder_name.startswith(CUSTOM_PREFIXES) and not folder_name.endswith(".old")


def documents_folder():
    try:   # the runtime uses the Documents known folder (it can be redirected, e.g. to OneDrive)
        buf = ctypes.c_wchar_p()
        g = (ctypes.c_ubyte * 16).from_buffer_copy(uuid.UUID("{FDD39AD0-238F-46AF-ADB4-6C85480369C7}").bytes_le)
        if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(g), 0, None, ctypes.byref(buf)) == 0:
            path = buf.value
            ctypes.windll.ole32.CoTaskMemFree(buf)
            return path
    except (AttributeError, OSError, ValueError):
        pass
    return os.path.join(os.path.expanduser("~"), "Documents")


def user_folder():
    """The folder the game's own folder is in (buildtarget.SAVES; saves and DLC, unless they are beside the game): Documents on Windows; elsewhere
    $XDG_DATA_HOME, else ~/.local/share, as the SDK's GetUserFolder (file_posix.cpp)."""
    if os.name == "nt":
        return documents_folder()
    return os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share")


def default_game_data():
    base = os.environ.get("LOCALAPPDATA")
    return os.path.join(base, "HarmonyRecomp", "game-data") if base else None


def holds_game(folder):
    """Whether a copy of the game is in a folder: by its stamp."""
    return any(os.path.lexists(os.path.join(folder, n)) for n in ("openhod.json", "hodfork.json"))


def _in_use(folder):
    """Whether a save folder is in use: a save, DLC or an installed level is in it; other files (a download, a program) don't count. The
    game's own rule: src/names.cpp InUse, change both together."""
    try:
        return any(os.path.isdir(os.path.join(folder, n, TITLE_ID)) for n in os.listdir(folder))
    except OSError:
        return False


def save_folder_in_use(folder):
    """_in_use for the other modules."""
    return _in_use(folder)


def own_folder(exe=None):
    """The game's own folder in Documents. A build from before it was called OpenHoD has the old name. A newer one has the new
    name, and takes over what is under the old one (hodlib/newnames.py, or its first start): the old one while only that is used."""
    top = user_folder()
    if buildtarget.old_name(exe):
        return os.path.join(top, buildtarget.OLD_FOLDER)
    new = os.path.join(top, buildtarget.SAVES)
    if _in_use(new):
        return new
    return next((p for p in (os.path.join(top, n) for n in buildtarget.OLD_SAVES) if _in_use(p)), new)


def default_content_roots(exe=None):
    out = [own_folder(exe)]
    mid, old = (os.path.join(user_folder(), n) for n in buildtarget.OLD_SAVES)
    out += [p for p in ([mid] if _in_use(mid) and not holds_game(mid) else []) + [old] if p not in out]
    if os.environ.get("LOCALAPPDATA"):   # (the importer's fallback when there is no Documents folder)
        out.append(os.path.join(os.environ["LOCALAPPDATA"], "HarmonyRecomp", "content"))
    return out


# harmonyrecomp.toml names. ReXGlue v0.8 (the older PC build and Dojutsu's) reads flat top-level keys
# ("game_data_root = ..."). Our fork on ReXGlue v0.14 reads scoped names ("[title] game_root = ...", or the flat form
# "title.game_root" = ...) and converts a v0.8 file at its first start (OPENHOD_LAUNCHER_SPEC.md §3.2). Readers take
# the v0.14 name first, then the v0.8 one.
CONFIG_V014_NAMES = {
    "game_data_root": "title.game_root",
    "update_data_root": "title.update_root",
    "user_data_root": "app.user_root",
    "fullscreen": "ui.fullscreen",
}


def config_lookup(data, key):
    """A setting's value in a parsed harmonyrecomp.toml (a dict from tomllib), by its v0.8 name: the v0.14 name in
    either TOML form ([title] game_root, or the quoted key "title.game_root") first, then the v0.8 flat key. None
    when neither is there."""
    if not isinstance(data, dict):
        return None
    new = CONFIG_V014_NAMES.get(key)
    for name in ([new] if new else []) + [key]:
        if name in data and not isinstance(data[name], dict):   # (the flat forms)
            return data[name]
        node = data
        for part in name.split(".") if "." in name else ():
            node = node.get(part) if isinstance(node, dict) else None
        if node is not None and not isinstance(node, dict):
            return node
    return None


def _config_lookup_text(text, key):
    """config_lookup for a file tomllib can't read: a simple line scan for a quoted string value, the v0.14 name
    first ("title.game_root" = ..., or game_root = ... inside [title]), then the v0.8 top-level key."""
    def value(m):
        return m.group(1).replace("\\\\", "\\") if m.group(1) is not None else m.group(2)
    val = r'\s*=\s*(?:"([^"]+)"|\'([^\']+)\')'
    new = CONFIG_V014_NAMES.get(key)
    if new:
        scope, name = new.rsplit(".", 1)
        m = re.search(r'^\s*"?%s"?%s' % (re.escape(new), val), text, re.M)
        if m:
            return value(m)
        section = None
        for line in text.splitlines():
            h = re.match(r"\s*\[\s*([A-Za-z0-9_.]+)\s*\]", line)
            if h:
                section = h.group(1)
                continue
            m = re.match(r"\s*%s%s" % (re.escape(name), val), line)
            if m and section == scope:
                return value(m)
    lines = text.splitlines()
    top = "\n".join(lines[:_top_level_end(lines)])
    m = re.search(r"^\s*%s%s" % (re.escape(key), val), top, re.M)
    return value(m) if m else None


_SCRIPTS = {}   # ({folder: (when it changed, its launcher scripts)})


def _launch_scripts(d):
    """The launcher scripts in a folder: .ps1, .bat, .cmd. Asked at nearly every request, for the folders above the game too, so each
    folder is read once until it changes. (No glob: with "[PC]" in a folder's name it reads the folder above, each time, and
    in a big one the Level Editor stood still, 2026-12-27.)"""
    try:
        when = os.stat(d).st_mtime_ns
        kept = _SCRIPTS.get(d)
        if kept is None or kept[0] != when:
            names = [n for n in os.listdir(d) if n.lower().endswith((".ps1", ".bat", ".cmd")) and not n.startswith(".")]
            kept = _SCRIPTS[d] = (when, sorted(names, key=lambda n: (".ps1", ".bat", ".cmd").index(n[-4:].lower())))
    except OSError:
        return []
    return [os.path.join(d, n) for n in kept[1]]


def launch_values(exe, key):
    """--<key> values passed by launcher scripts near the exe (e.g. run-game.ps1) and harmonyrecomp.toml: [{path, why}].
    key is the v0.8 name (game_data_root, user_data_root, update_data_root); the v0.14 name counts too."""
    out = []
    names = [key] + ([CONFIG_V014_NAMES[key]] if key in CONFIG_V014_NAMES else [])
    exe_dir = d = os.path.dirname(os.path.abspath(exe))
    for _ in range(5):   # a launcher script that passes --<key>
        for script in _launch_scripts(d):
            try:
                text = open(script, encoding="utf-8", errors="replace").read()
            except OSError:
                continue
            # A script above the exe's folder launches this exe only when it names it (run-game.ps1 names
            # runtime\release\...\harmonyrecomp.exe): another install further down (recomps\...) is not its game.
            if d != exe_dir and os.path.relpath(os.path.abspath(exe), d).lower() not in text.replace("/", "\\").lower():
                continue
            opt = "(?:%s)" % "|".join(re.escape(n) for n in names)
            m = re.search(r"--%s[= ]\"([^\"]+)\"" % opt, text) or \
                re.search(r"--%s=([^\"'\s)]+(?: [^\"'\s)-][^\"'\s)]*)*)" % opt, text)
            if m:
                p = m.group(1).replace("$PSScriptRoot", d).replace("$root", d).replace("%~dp0", d + os.sep)
                if "$" in p or "%" in p:   # (a script variable this cannot expand)
                    continue
                out.append({"path": os.path.normpath(os.path.join(d, p)), "why": "launch script " + os.path.basename(script)})
        d2 = os.path.dirname(d)
        if d2 == d:
            break
        d = d2
    # The game's own settings file next to its exe (every build reads it at every start): game_data_root, user_data_root
    # and update_data_root (v0.14: title.game_root, app.user_root, title.update_root) may point at folders elsewhere
    # (relative ones are taken from the exe's folder).
    toml = game_config_path(exe)
    if os.path.exists(toml):
        value = None
        try:
            import tomllib
            with open(toml, "rb") as f:
                v = config_lookup(tomllib.load(f), key)
            value = v if isinstance(v, str) and v.strip() else None
        except (ImportError, OSError, ValueError):   # (an invalid file: the game ignores it too; a simple look then)
            try:
                text = open(toml, encoding="utf-8", errors="replace").read()
            except OSError:
                text = ""
            value = _config_lookup_text(text, key)
        if value:
            out.append({"path": os.path.normpath(os.path.join(exe_dir, value)), "why": os.path.basename(toml)})
    return out


def save_location_root(exe):
    """The folder an OpenHoD copy's own settings give its saves and DLC (hodlib/saveplace.py; below [app] user_root and
    --user_data_root, which launch_values finds). [{path, why}], with "sure": True when the build looks nowhere else; [] for
    a build whose default is HarmonyRecomp's folder and whose file names no other."""
    from . import saveplace
    harmony, old = None, False
    try:
        import tomllib
        with open(game_config_path(os.path.abspath(exe)), "rb") as f:
            data = tomllib.load(f)
        harmony = data.get("harmony")
        old = any(not isinstance(v, dict) and "." not in k for k, v in data.items())
        named = data.get("harmony.save_location")   # (the quoted key)
    except (ImportError, OSError, ValueError):   # (no file, or one the game can't read either)
        named = None
    named = harmony.get("save_location", named) if isinstance(harmony, dict) else named
    sure = saveplace.has_rule(exe)
    if not sure and (not isinstance(named, str) or not named.strip() or named == "documents"):
        return []
    path, why, _ = saveplace.place(exe, named, old)
    out = {"path": path, "why": os.path.basename(game_config_path(exe)) + " save_location" if why == "named" else "OpenHoD's save folder"}
    return [dict(out, sure=True) if sure else out]


def find_exe(start=ROOT):
    """The game's program in this folder, the one above (tools placed next to the game) or the one above that."""
    d = os.path.abspath(start)
    for _ in range(3):
        for n in EXE_NAMES:
            if os.path.isfile(os.path.join(d, n)):
                return os.path.join(d, n)
        d2 = os.path.dirname(d)
        if d2 == d:
            break
        d = d2
    return None


def valid_game_data(p):
    return bool(p) and os.path.isdir(os.path.join(p, "data", "stage"))


def content_has_title(p):
    return bool(p) and os.path.isdir(os.path.join(p, "0000000000000000", TITLE_ID))


def content_candidates(exe):
    """Places the game may keep its DLC and saves, most likely first: [{path, why, valid}]."""
    out = launch_values(exe, "user_data_root") if exe else []
    mine = save_location_root(exe) if exe else []
    if not out and mine and mine[0].get("sure"):   # (another build's saves in Documents are not this copy's)
        c = mine[0]
        return [{"path": c["path"], "why": c["why"],
                 "valid": os.path.isdir(os.path.join(c["path"], "0000000000000000", TITLE_ID, "00000002"))}]
    out += mine
    out += [{"path": p, "why": "the game's default"} for p in default_content_roots(exe)]
    seen, res = set(), []
    for c in out:
        key = os.path.normcase(c["path"])
        if key in seen:
            continue
        seen.add(key)
        c["valid"] = os.path.isdir(os.path.join(c["path"], "0000000000000000", TITLE_ID, "00000002"))
        res.append(c)
    return sorted(res, key=lambda c: not c["valid"])


def game_data_candidates(exe):
    out = []
    if exe:
        out += [c["path"] for c in launch_values(exe, "game_data_root")]
        d = os.path.dirname(os.path.abspath(exe))
        out += [os.path.join(d, "game-data"), d]
        # the older PC build: assets next to the installed exe, or in the project above out/build/<preset>/
        out += [os.path.join(d, "assets"), os.path.normpath(os.path.join(d, "..", "..", "..", "assets"))]
    if default_game_data():
        out.append(default_game_data())
    return out


_HERE = ROOT


def _paths_json():
    """This checkout's paths.json; HOD_PATHS_JSON names another file in its place (tools/run_all_tests.py: the tests work on
    their own game, never on the player's). Not for a ROOT a test made up."""
    return (os.environ.get("HOD_PATHS_JSON") if ROOT == _HERE else None) or os.path.join(ROOT, "paths.json")


def _override():
    try:
        with open(_paths_json(), encoding="utf-8") as f:
            v = json.load(f)
        return current_paths(v) if isinstance(v, dict) else {}
    except (OSError, ValueError):
        return {}


def override_problem():
    """What is wrong with the paths.json there is, as a line for the player ("" when it is fine or there is none): a
    path written with single backslashes is not JSON, and the file was passed over without a word."""
    p = _paths_json()
    if not os.path.isfile(p):
        return ""
    try:
        with open(p, encoding="utf-8") as f:
            v = json.load(f)
    except (OSError, ValueError) as e:
        return ("\n\nThe paths.json there now can't be read (%s), so it is not used. Write each \\ in a path as \\\\ or /." % e)
    if not isinstance(v, dict):
        return "\n\nThe paths.json there now is not of that form, so it is not used."
    data = v.get("game_data")
    if data and not valid_game_data(data):
        return "\n\nThe paths.json there now names a game_data folder that has no data\\stage in it: %s" % data
    return ""


# the older PC build from v0.3.2 (commit e4f7d20) deletes, every time the game starts, each installed DLC package
# that is not in the dlc_packages.txt next to its exe (the packages it recompiled code for, so that a package with code
# it never saw can't crash the game). Ours hold no code: the editor and the loader list them in that file (their own
# lines only; the build's stay as they are). Such a build is known by that log message in its exe.
PRUNE_MARK = b"was not part of this build; removed its installed copy"
PRUNE_NOTE = ("this older PC build (v0.3.2 or later) deletes, every time the game starts, each DLC package "
              "missing from the dlc_packages.txt next to the game. The editor and the Mod Loader list their "
              "packages there: start the game from the Mod Loader (Start the game), which puts the list right just "
              "before the game starts, also after you update or rebuild that game")
OUR_PACKAGE_RE = re.compile(r"^(HoDMod_|HoDEditor_|HoDMusic_|HoDGameMod_|HoDTitles_)(?:[0-9]{2}|[1-9][0-9]{2,8})\Z")   # (pkgnum.NUM)
_PRUNES = {}


def game_exe(path):
    """The game's own exe for a path chosen in Settings: Dojutsu's release launcher stands for the program next to it (the
    launcher is never the game process), and a program for the one of the other name in its folder: when an update brought
    OpenHoD.exe (an older one may still lie beside it: a download unzipped over the old folder), or Roll back the older one."""
    if path and (os.path.basename(path).lower() == LAUNCHER_NAME.lower() or
                 (buildtarget.is_program(path) and (buildtarget.old_name(path) or not os.path.isfile(path)))):
        for n in EXE_NAMES:
            cand = os.path.join(os.path.dirname(path), n)
            if os.path.isfile(cand):
                return cand
    return path


def current_paths(paths):
    """Saved paths ({"exe", "content_root", ..}) with the names of today: the program (game_exe), and the content folder when it is
    the game's own in Documents under the other name (its saves have been taken over since, or it was rolled back)."""
    exe, content = paths.get("exe"), paths.get("content_root")
    if not isinstance(exe, str) or not exe or os.path.basename(exe).lower() == LAUNCHER_NAME.lower():
        return paths
    out = dict(paths, exe=game_exe(exe))
    if isinstance(content, str) and content and any(
            os.path.isfile(os.path.join(os.path.dirname(exe), n)) for n in ("openhod.json", "hodfork.json")):
        both = [os.path.join(user_folder(), n) for n in (buildtarget.SAVES, *buildtarget.OLD_SAVES)]
        both = [os.path.normcase(os.path.abspath(p)) for p in both]
        if os.path.normcase(os.path.abspath(content)) in both:
            now = content_candidates(out["exe"])[0]["path"]
            if os.path.normcase(os.path.abspath(now)) in both:
                out["content_root"] = now
    return out


def saves_may_move(content_root):
    """Whether a save folder is one of the older ones in Documents and nothing is in the new one yet: a game may take it over."""
    old = [os.path.normcase(os.path.join(user_folder(), n)) for n in buildtarget.OLD_SAVES]
    return bool(content_root) and os.path.normcase(os.path.abspath(content_root)) in old and not _in_use(os.path.join(user_folder(), buildtarget.SAVES))


def saves_moved(content_root):
    """For a tool that read the game's paths when it started: the folder the game's saves and levels are in now, when an update or Roll back
    has given them the other name since (Documents\\harmonyrecomp -> Documents\\OpenHoD Saves); else None."""
    both = [os.path.normcase(os.path.join(user_folder(), n)) for n in (buildtarget.SAVES, *buildtarget.OLD_SAVES)]
    if not content_root or os.path.normcase(os.path.abspath(content_root)) not in both:
        return None
    now = detect().get("content_root")
    if now and os.path.normcase(os.path.abspath(now)) in both and os.path.normcase(os.path.abspath(now)) != os.path.normcase(os.path.abspath(content_root)):
        return now
    return None


_FAMILY = {}


def build_family(exe):
    """'dojutsu', 'harmonyrecomp' or None: which HarmonyRecomp build an exe is (found by marker strings, cached). Our fork
    (hodfork.json beside the exe) is the older PC build's family: from 377d3ac it no longer carries the dlc_packages.txt
    marker."""
    exe = game_exe(exe)
    if _is_fork(exe):
        return "harmonyrecomp"
    try:
        st = os.stat(exe)
    except (OSError, TypeError, ValueError):
        return None
    key = (os.path.normcase(os.path.abspath(exe)), st.st_size, int(st.st_mtime))
    if key not in _FAMILY:
        found, tail = None, b""
        width = max(len(m) for _, m in FAMILY_MARKERS)
        try:
            with open(exe, "rb") as f:
                while not found:
                    chunk = f.read(8 << 20)
                    if not chunk:
                        break
                    block = tail + chunk
                    found = next((fam for fam, m in FAMILY_MARKERS if m in block), None)
                    tail = chunk[-width:]
        except OSError:
            pass
        _FAMILY[key] = found
    return _FAMILY[key]


def prunes_unlisted_dlc(exe):
    exe = game_exe(exe)
    try:
        st = os.stat(exe)
    except (OSError, TypeError, ValueError):
        return False
    key = (os.path.normcase(os.path.abspath(exe)), st.st_size, int(st.st_mtime))
    if key not in _PRUNES:
        found, tail = False, b""
        try:
            with open(exe, "rb") as f:
                while not found:
                    chunk = f.read(8 << 20)
                    if not chunk:
                        break
                    found = PRUNE_MARK in tail + chunk
                    tail = chunk[-len(PRUNE_MARK):]
        except OSError:
            pass
        _PRUNES[key] = found
    return _PRUNES[key]


def under_wine():
    """True when running under Wine or Proton (its ntdll has wine_get_version)."""
    if os.name != "nt":
        return False
    try:
        return hasattr(ctypes.WinDLL("ntdll"), "wine_get_version")
    except OSError:
        return False


def launch_cwd(cmd):
    """The folder a launch command runs in: the script's (a -File script) or the program's."""
    if "-File" in cmd[:-1]:
        return os.path.dirname(os.path.abspath(cmd[cmd.index("-File") + 1]))
    return os.path.dirname(os.path.abspath(cmd[0])) if os.path.dirname(cmd[0]) else None


def dlc_list_path(exe):
    return os.path.join(os.path.dirname(os.path.abspath(game_exe(exe))), "dlc_packages.txt")


def _replace(src, dst, tries=40):
    """os.replace, retried for a moment: on Windows a file another program has open (the editor and the Mod Loader
    both read this list, and so may a virus scanner) can't be replaced until it lets go."""
    for k in range(tries):
        try:
            return os.replace(src, dst)
        except PermissionError:
            if k == tries - 1:
                raise
            time.sleep(0.05)


def _can_write(p):
    """The list can be rewritten: the file isn't read-only, and its folder takes the temp file keep_listed writes
    (os.access alone only sees the read-only attribute on Windows, not the folder's permissions)."""
    if not os.access(p, os.W_OK):
        return False
    try:
        fd, t = tempfile.mkstemp(prefix=".hodcheck-", dir=os.path.dirname(os.path.abspath(p)))
        os.close(fd)
        os.remove(t)
        return True
    except OSError:
        return False


# ---------------------------------------------------------------- the game window (windowed or fullscreen)
# Both builds read their settings, at every start, from OpenHoD.toml (an older one: harmonyrecomp.toml) next to their exe (rexglue's cvars; a
# top-level key is the option's name), whichever way the game is started: Dojutsu's release launcher and setup script
# pass no window option, so this file is the one place that works for every start. Their "fullscreen" is borderless
# (a window covering the screen: SDL 3's desktop fullscreen in Dojutsu's, the Win32 popup way in the older PC build's); neither
# offers exclusive fullscreen. Defaults: Dojutsu's starts fullscreen, the older PC build's windowed.
WINDOW_DEFAULTS = {"dojutsu": "fullscreen", "harmonyrecomp": "windowed"}
WINDOW_LINE = "fullscreen = %s   # the game window: set by the HoD Mod Loader (Settings)"
_CONFIG_HEADER = "# The game's settings, read at every start. Made by the HoD Mod Loader for the game window."
_WINDOW = {}


def game_config_path(exe):
    """The settings file of this build: OpenHoD.toml, or while only the old file is there that one (the game takes it over at its
    first start: newnames.py). An older build's is always harmonyrecomp.toml."""
    exe = game_exe(exe)
    if not exe:
        return None
    new, old = (os.path.join(os.path.dirname(exe), n) for n in (buildtarget.CONFIG, buildtarget.OLD_CONFIG))
    older = buildtarget.old_name(exe) or os.path.basename(exe).lower() == LAUNCHER_NAME.lower()
    return old if older or (not os.path.isfile(new) and os.path.isfile(old)) else new


def _is_fork(exe):
    """Our fork (hodfork.json beside the exe) on ReXGlue v0.14: settings under v0.14 names, saves where [harmony]
    save_location says (OPENHOD_LAUNCHER_SPEC.md). A fork build still on the v0.8 SDK (fork main up to v0.6.0-hod.4,
    the F2/F3 builds) is not: it knows neither the v0.14 names nor save_location, so it is started like the older PC build
    build, with --user_data_root (without it: Documents\\harmonyrecomp, the user's real saves; 2026-12-12 F3 kits)."""
    from . import enemyproxy   # (here: enemyproxy is the stamp's one reader)
    return enemyproxy.is_fork(exe) and not _v08_sdk(exe)


def _v08_sdk(exe):
    """Whether a real exe is a ReXGlue v0.8 build: it has the v0.8 setting name user_data_root and not v0.14's
    title.game_root (cached by path, size and time). A file with neither (a test's stand-in) counts as v0.14."""
    try:
        st = os.stat(exe)
    except (OSError, TypeError, ValueError):
        return False
    key = ("v08", os.path.normcase(os.path.abspath(exe)), st.st_size, int(st.st_mtime))
    if key not in _WINDOW:
        try:
            with open(exe, "rb") as f:
                data = f.read()
            _WINDOW[key] = b"user_data_root" in data and b"title.game_root" not in data
        except OSError:
            _WINDOW[key] = False
    return _WINDOW[key]


def window_support(exe):
    """Whether this build has the window option and reads its settings file (marker strings in the exe, cached; our
    fork always: v0.14's ui.fullscreen, and its exe has no gflags markers)."""
    exe = game_exe(exe)
    if _is_fork(exe):
        return True
    try:
        st = os.stat(exe)
    except (OSError, TypeError, ValueError):
        return False
    key = (os.path.normcase(os.path.abspath(exe)), st.st_size, int(st.st_mtime))
    if key not in _WINDOW:
        try:
            with open(exe, "rb") as f:
                data = f.read()
            _WINDOW[key] = b"FLAGS_fullscreen" in data and b"Loaded config" in data
        except OSError:
            _WINDOW[key] = False
    return _WINDOW[key]


def remembers_window(exe):
    """Whether this build writes the window as it was left into its settings file when it closes (HarmonyRecomp v0.6.0
    and later: its F11 key; the marker is that key's binding name in the exe, cached with window_support's reading;
    our fork saves its runtime settings when it closes: OPENHOD_LAUNCHER_SPEC.md §3.4)."""
    exe = game_exe(exe)
    if _is_fork(exe):
        return True
    try:
        st = os.stat(exe)
        key = ("remembers", os.path.normcase(os.path.abspath(exe)), st.st_size, int(st.st_mtime))
    except (OSError, TypeError, ValueError):
        return False
    if key not in _WINDOW:
        try:
            with open(exe, "rb") as f:
                _WINDOW[key] = b"bind_fullscreen" in f.read()
        except OSError:
            _WINDOW[key] = False
    return _WINDOW[key]


def _config_lines(p):
    try:
        with open(p, encoding="utf-8-sig", newline="") as f:   # (a byte-order mark is not part of the first line)
            text = f.read()
    except FileNotFoundError:
        return None, "\n"
    return text.splitlines(), "\r\n" if "\r\n" in text else "\n"


_TABLE_RE = re.compile(r"^\s*(\[[^\[\]]+\]|\[\[[^\[\]]+\]\])\s*(#.*)?$")
_UI_TABLE_RE = re.compile(r"^\s*\[\s*ui\s*\]\s*(#.*)?$")
_V014_FULLSCREEN_RE = re.compile(r"""\s*(?:"ui\.fullscreen"|'ui\.fullscreen'|ui\s*\.\s*fullscreen)\s*=""")


def _top_level_end(lines):
    """Index of the first [table] or [[array]] header: top-level keys (option names) come before it. (A line of a
    multi-line array that starts with [ is not a header.)"""
    return next((i for i, line in enumerate(lines) if _TABLE_RE.match(line)), len(lines))


def _parse_config(lines):
    """The file as a dict, or None when tomllib can't read it."""
    try:
        import tomllib
        return tomllib.loads("\n".join(lines))
    except (ImportError, ValueError):
        return None


def window_mode(exe):
    """'fullscreen', 'windowed', or None (no line, or a file that can't be read: the build's own default), from the
    game's settings file: v0.14's [ui] fullscreen first, then v0.8's top-level fullscreen."""
    p = game_config_path(exe)
    try:
        lines, _ = _config_lines(p) if p else (None, None)
    except (OSError, UnicodeDecodeError):   # (saved in another encoding, say: the loader leaves it alone)
        return None
    data = _parse_config(lines or [])
    if data is not None:
        v = config_lookup(data, "fullscreen")
        return ("fullscreen" if v else "windowed") if isinstance(v, bool) else None
    for line in (lines or [])[:_top_level_end(lines or [])]:   # (a file tomllib can't read: a simple look)
        m = re.match(r"\s*fullscreen\s*=\s*(true|false)\b", line)
        if m:
            return "fullscreen" if m.group(1) == "true" else "windowed"
    return None


def _uses_v014_names(exe, lines):
    """Whether the window goes in as v0.14's [ui] fullscreen: our fork's file, or a file already laid out that way."""
    if _is_fork(exe):
        return True
    data = _parse_config(lines)
    return isinstance(data, dict) and (isinstance(data.get("ui"), dict) or "ui.fullscreen" in data)


def set_window_mode(exe, mode):
    """Set the window line of the game's settings file: 'fullscreen', 'windowed', or None to take it out (the build's
    own default). Every other line stays; a file made only for this goes again when the line does. A v0.14 file
    (our fork) gets [ui] fullscreen, and a v0.8 top-level fullscreen line in it goes (OPENHOD_LAUNCHER_SPEC.md §3.2);
    a v0.8 file keeps the top-level line."""
    if mode not in (None, "fullscreen", "windowed"):
        raise ValueError("the game window is fullscreen or windowed")
    p = game_config_path(exe)
    if not p or not os.path.isdir(os.path.dirname(p)):
        raise OSError("the game's folder was not found")
    try:
        lines, nl = _config_lines(p)
    except UnicodeDecodeError:
        raise OSError("%s is not saved as UTF-8 text, so the Mod Loader leaves it alone: set fullscreen = true or false "
                      "in it yourself" % p) from None
    if lines is None:
        if mode is None:
            return
        lines = [_CONFIG_HEADER]
    v014 = _uses_v014_names(exe, lines)
    value = "true" if mode == "fullscreen" else "false"
    end = _top_level_end(lines)
    # Top-level lines for the window: v0.8's fullscreen, and v0.14's flat "ui.fullscreen" / ui.fullscreen.
    at = [i for i in range(end) if re.match(r"\s*fullscreen\s*=", lines[i]) or _V014_FULLSCREEN_RE.match(lines[i])]
    for i in reversed(at):
        del lines[i]
    end -= len(at)
    if not v014:
        if mode:
            lines.insert(at[0] if at else end, WINDOW_LINE % value)
    else:
        ui = next((i for i, line in enumerate(lines) if _UI_TABLE_RE.match(line)), None)
        if ui is not None:
            stop = next((i for i in range(ui + 1, len(lines)) if _TABLE_RE.match(lines[i])), len(lines))
            for i in reversed([i for i in range(ui + 1, stop) if re.match(r"\s*fullscreen\s*=", lines[i])]):
                del lines[i]
        if mode:
            if ui is None:
                lines += ([""] if lines and lines[-1].strip() else []) + ["[ui]"]
                ui = len(lines) - 1
            lines.insert(ui + 1, WINDOW_LINE % value)
    if [line for line in lines if line.strip()] in ([], [_CONFIG_HEADER], [_CONFIG_HEADER, "[ui]"]):
        if os.path.exists(p):
            os.remove(p)
        return
    if os.path.exists(p) and not _can_write(p):
        raise OSError("%s can't be changed (read-only, or the folder needs administrator rights)" % p)
    text = nl.join(lines) + nl
    # (the file as changed must read back as TOML with the window as chosen, and only one window value, or it stays
    # as it was)
    data = _parse_config(lines)
    if data is None:
        got = "unreadable"
    else:
        got = config_lookup(data, "fullscreen")
        if v014 and "fullscreen" in data:
            got = "two values"
    if got != {None: None, "fullscreen": True, "windowed": False}[mode]:
        raise OSError("%s is laid out in a way the Mod Loader can't safely change: set %s = true or false in it "
                      "yourself" % (p, "fullscreen under [ui]" if v014 else "fullscreen"))
    tmp = "%s.%s.tmp" % (p, uuid.uuid4().hex[:6])
    try:
        with open(tmp, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        _replace(tmp, p)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def check_listable(exe):
    """Before installing: a build that deletes unlisted packages needs its list, writable (else the level would go)."""
    if not prunes_unlisted_dlc(exe):
        return
    p = dlc_list_path(exe)
    if not os.path.isfile(p) or not _can_write(p):
        raise ValueError("this older PC build (v0.3.2 or later) deletes, every time the game starts, each "
                         "DLC package missing from %s, and that file %s: installed levels would vanish. Fix the file "
                         "(or use OpenHoD) and try again"
                         % (p, "can't be written" if os.path.isfile(p) else "is missing"))


def keep_listed(exe, market, problems=None):
    """For a build that deletes unlisted packages: its dlc_packages.txt lists exactly our installed packages (HoDMod_NN,
    HoDEditor_NN), besides the build's own lines, which stay as they are. A missing list is left alone (that build
    installs no DLC at all then). Returns True when the list was checked, None when nothing was needed. OSError when it
    can't be written.
    Then puts the installed packages' enemy modules and the HoD proxy next to the game (hodlib/enemyproxy.py): after
    the list, so a module that can't be copied never keeps a package off it; its SyncError is an OSError too. The
    modules' problems (a clone that can't run in this game, ...) are added to `problems` when a list is given."""
    listed = _keep_listed(exe, market)
    from . import enemyproxy
    res = enemyproxy.sync(exe, market)
    if problems is not None:
        problems.extend(p for p in res.get("problems", ()) if p not in problems)
    return listed


def _keep_listed(exe, market):
    if not prunes_unlisted_dlc(exe):
        return None
    p = dlc_list_path(exe)
    try:
        with open(p, encoding="utf-8", newline="") as f:
            text = f.read()
    except FileNotFoundError:
        return None
    except (UnicodeDecodeError, ValueError) as e:
        raise OSError("%s is not UTF-8 text (%s): save it as UTF-8, or let that game's setup write it again" % (p, e))
    nl = "\r\n" if "\r\n" in text else "\n"
    lines = [ln.rstrip("\r") for ln in text.split("\n")]
    while lines and not lines[-1].strip():
        lines.pop()
    ours = sorted(d for d in os.listdir(market) if OUR_PACKAGE_RE.match(d) and os.path.isdir(os.path.join(market, d))) \
        if os.path.isdir(market) else []
    new = [ln for ln in lines if not OUR_PACKAGE_RE.match(ln.strip())] + ours
    if new != lines:
        tmp = "%s.%d.%s.hodtmp" % (p, os.getpid(), uuid.uuid4().hex[:6])   # (the editor and the loader may both write)
        try:
            with open(tmp, "w", encoding="utf-8", newline="") as f:
                f.write(nl.join(new) + nl)
            _replace(tmp, p)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
    return True


# ---------------------------------------------------------------- DLC package files named over 42 characters
# the older PC build (v0.6.0 checked, src/dlc.cpp) installs each package file listed in dlc_packages.txt from dlc/
# into the content folder. The SDK keeps a content file name in 42 bytes (XCONTENT_DATA::file_name_raw[42], cut
# silently by set_file_name), so a package file named longer is installed under its first 42 characters; the build's
# removal pass then looks that short name up among the full names of the list, never finds it, and deletes the
# installed copy as "not part of this build" at every start, and the install pass unpacks it again. The DLC still
# plays, but anything changed in its installed folder is undone at each start (and its online id isn't found:
# DlcIdOf has the same blind spot). Official package names are exactly 42 characters: only renamed files hit it. The
# tools never change the game, so the way out is the file's name: its first 42 characters, in dlc/ and in the list.
# Running that game's setup again copies the package from the folder it was given, under that folder's name.
XCONTENT_NAME_MAX = 42
LONG_NAME_NOTE = ("this older PC build installs a DLC package file under the first 42 characters of its name, then "
                  "takes that installed copy for one that isn't part of the build: at every start it deletes it and "
                  "unpacks it again, so anything changed inside it is undone each time. Fix names renames the file in "
                  "the game's DLC folder; running that game's setup again brings the long name back, so rename it in the "
                  "folder you give the setup too")
_SAME = {}


def _nbytes(name):
    return len(name.encode("utf-8", "surrogatepass"))


def installed_name(name):
    """The name the game installs a package file under: its first 42 bytes (as the SDK keeps it), without trailing
    spaces and dots (Windows drops them from a file or folder name, so that is the name its folder and a renamed file
    get, and the one the list has to hold)."""
    if _nbytes(name) <= XCONTENT_NAME_MAX:
        return name
    return name.encode("utf-8", "surrogatepass")[:XCONTENT_NAME_MAX].decode("utf-8", "replace").rstrip(" .")


def _same_content(a, b, cached=True):
    """Two package files hold the same bytes, neither is a link (the page looks every 5 s: compared once per pair of file
    versions; the fix compares again, uncached, right before it deletes)."""
    try:
        sa, sb = os.lstat(a), os.lstat(b)
    except OSError:
        return False
    import stat
    reparse = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    if any(stat.S_ISLNK(s.st_mode) or getattr(s, "st_file_attributes", 0) & reparse or not stat.S_ISREG(s.st_mode)
           for s in (sa, sb)) or sa.st_size != sb.st_size:
        return False
    if (sa.st_ino, sa.st_dev) == (sb.st_ino, sb.st_dev) or os.path.basename(a) != os.path.basename(a).rstrip(" .") \
            or os.path.basename(b) != os.path.basename(b).rstrip(" ."):
        return False   # (one file under two names: a hard link, or "S." which Windows opens as "S" - never a copy)
    key = (os.path.normcase(a), os.path.normcase(b), sa.st_size, sa.st_mtime_ns, sb.st_mtime_ns)
    if cached and _SAME.get(key) is not None:
        return _SAME.get(key, False)
    try:   # (byte by byte here: filecmp keeps a cache of its own, keyed on size and time)
        with open(a, "rb") as fa, open(b, "rb") as fb:
            while True:
                ca, cb = fa.read(1 << 20), fb.read(1 << 20)
                if ca != cb:
                    same = False
                    break
                if not ca:
                    same = True
                    break
    except OSError:
        return False
    if cached:
        if len(_SAME) > 64:
            _SAME.clear()
        _SAME[key] = same
    return same


def _is_hod_dlc(path):
    """The file is a Harmony of Despair DLC package as the game checks it (ReadPackageInfo in src/dlc.cpp: an STFS
    header, title 58410A7A, content type 2): other files in dlc/ the game never installs."""
    try:
        with open(path, "rb") as f:
            h = f.read(0x400)
    except OSError:
        return False
    return len(h) == 0x400 and h[:4] in (b"LIVE", b"PIRS", b"CON ") and h[0x360:0x364] == bytes.fromhex(TITLE_ID) \
        and h[0x344:0x348] == b"\x00\x00\x00\x02"


def dlc_folders(exe, game_data=None):
    """The folders that build installs package files from (DlcFolders in src/dlc.cpp): dlc/ next to the game-data
    folder, and dlc/ next to the exe; those that exist, each once."""
    exe = game_exe(exe)
    if not exe:
        return []
    roots = [game_data] if game_data else []
    roots += [c for c in game_data_candidates(exe) if valid_game_data(c)][:1]
    out = []
    for d in [os.path.join(os.path.dirname(os.path.abspath(r)), "dlc") for r in roots] + \
            [os.path.join(os.path.dirname(os.path.abspath(exe)), "dlc")]:
        if os.path.isdir(d) and not any(same_file(d, o) for o in out):
            out.append(d)
    return out


def _list_entries(p):
    """dlc_packages.txt as the build reads it: [(line index, file name, id)], the lines and their line ending. A file
    that isn't UTF-8 is read byte for byte (so its names show; it is not rewritten). None when there is no list."""
    try:
        with open(p, "rb") as f:
            raw = f.read()
    except FileNotFoundError:
        return None
    try:
        text, utf8 = raw.decode("utf-8"), True
    except UnicodeDecodeError:
        text, utf8 = raw.decode("latin-1"), False
    nl = "\r\n" if "\r\n" in text else "\n"
    lines = [ln.rstrip("\r") for ln in text.split("\n")]
    out = []
    for i, ln in enumerate(lines):
        ln = ln.rstrip("\r ")   # (as BuiltList: trailing CRs and spaces go, then "<file>\t<id>" or the file alone)
        if not ln:
            continue
        name, tab, pid = ln.partition("\t")
        out.append((i, name, pid if tab and pid else name))
    return {"entries": out, "lines": lines, "nl": nl, "utf8": utf8}


# (a copy Windows Explorer made of a package file, "<name> - Copy" / "<name> - Copy (2)": the user's own copy, never a
# leftover of an interrupted name fix, so the page doesn't offer to delete it)
COPY_NAME_RE = re.compile(r" - Copy(?: \(\d+\))?\Z", re.I)


def long_dlc_names(exe, game_data=None):
    """For a build that deletes unlisted packages: the package files in its dlc_packages.txt whose names are over 42
    characters, and long files left in its dlc/ folders next to their short name's line (from an interrupted fix).
    [{file, installed, bytes, id, listed, paths, fixable, action, why, ops}]: `installed` is the name the game installs
    it under (what the fix renames it to), `fixable` whether fix_long_dlc_names can do it (`action` says what it does,
    else `why` says why not), `ops` the file steps: ["rename", file, new name] or ["delete", file, its same copy].
    (The game compares names in the list with file names letter case and all: a short-named file in other letter case
    is never taken for the one the list means.)"""
    if not prunes_unlisted_dlc(exe):
        return []
    lst = _list_entries(dlc_list_path(exe))
    if not lst:   # (no list: that build installs no DLC at all)
        return []
    folders = dlc_folders(exe, game_data)
    files, in_dir = {}, {}   # file name -> its paths (one per dlc folder); folder -> its file names
    for d in folders:
        try:
            names = os.listdir(d)
        except OSError:
            continue
        in_dir[d] = names
        for n in names:
            if os.path.isfile(os.path.join(d, n)):
                files.setdefault(n, []).append(os.path.join(d, n))
    listed = {}
    for _, name, pid in lst["entries"]:
        listed[name] = pid   # (the game keeps the last line's id)
    by_short = {}
    for name in listed:
        by_short.setdefault(installed_name(name).lower(), []).append(name)
    leftovers = {}   # short name -> unlisted long Harmony of Despair DLC package files that come out as it
    for n in files:
        if n not in listed and _nbytes(n) > XCONTENT_NAME_MAX and installed_name(n) in listed and \
                not COPY_NAME_RE.search(n) and any(_is_hod_dlc(f) for f in files[n]):
            leftovers.setdefault(installed_name(n), []).append(n)
    out = []
    for name in sorted(set(listed) | {n for ns in leftovers.values() for n in ns}):
        short = installed_name(name)
        if short == name:
            continue
        item = {"file": name, "installed": short, "bytes": _nbytes(name), "id": listed.get(name) or listed.get(short, ""),
                "listed": name in listed, "paths": files.get(name, []), "fixable": False, "action": "", "why": "", "ops": []}
        out.append(item)
        others = [n for n in by_short.get(short.lower(), []) + leftovers.get(short, []) if n not in (name, short)]
        if not lst["utf8"]:
            item["why"] = "dlc_packages.txt is not UTF-8 text, so the Mod Loader leaves it alone"
            continue
        if not name.isascii():
            item["why"] = "the name has letters beyond plain ASCII: rename the file and its line yourself"
            continue
        if name != name.rstrip(" ."):   # (Windows opens "S." as "S": such a name can't be handled safely here)
            item["why"] = "the name ends in a space or a dot, which Windows programs can't open: rename it yourself"
            continue
        if not short:
            item["why"] = "its first 42 characters are only spaces and dots: rename the file and its line yourself"
            continue
        if others:
            item["why"] = "%s also comes out as %s in 42 characters: rename one of them yourself" % (others[0], short)
            continue
        if item["listed"] and short in listed and listed[short] != listed[name]:
            item["why"] = "%s is listed already with the id %s, this one with %s: fix dlc_packages.txt yourself" % (
                short, listed[short], listed[name])
            continue
        # A file with the short name (any letter case) in any dlc folder: the same file as this one, exactly so named.
        twins = [os.path.join(d, n) for d, ns in in_dir.items() for n in ns if n.lower() == short.lower()]
        def differs(t):   # (each short-named file against the long copy in its own folder, else any long copy)
            here = [s for s in item["paths"] if os.path.dirname(s) == os.path.dirname(t)] or item["paths"]
            return any(not _same_content(s, t) for s in here)
        bad = next((t for t in twins if os.path.basename(t) != short or not os.path.isfile(t) or differs(t)), None)
        if bad:
            item["why"] = ("a file named %s is in %s already: rename it to %s, or this one yourself" % (
                os.path.basename(bad), os.path.dirname(bad), short) if os.path.basename(bad) != short else
                "a different file named %s is in %s already" % (short, os.path.dirname(bad)))
            continue
        ops, hidden = [], None
        for src in item["paths"]:
            dst = os.path.join(os.path.dirname(src), short)
            if dst not in twins and os.path.lexists(dst):   # (another file's 8.3 alias, or a device name such as NUL)
                hidden = dst
            ops.append(["delete", src, dst] if dst in twins else ["rename", src, dst])
        if hidden:
            item["why"] = "Windows already has something under the name %s (another file's short name, or a device): " \
                          "rename the file yourself" % hidden
            continue
        if not item["paths"]:
            if not twins:
                item["why"] = "the package file is not in the DLC folder (%s)" % (", ".join(folders) or "no dlc folder found")
                continue
            if not all(_is_hod_dlc(t) for t in twins):
                item["why"] = "the file named %s is not a Harmony of Despair DLC package" % short
                continue
            item["action"] = "the file is named %s already: only its line in dlc_packages.txt changes" % short
        elif any(o[0] == "delete" for o in ops):
            item["action"] = ("a copy named %s, the same file, is there already (left by an earlier fix or by the setup): "
                              "this long-named copy is deleted%s" % (short, ", and the list names the short one" if item["listed"]
                                                                    else " (the game never uses it)"))
        else:
            item["action"] = "renamed to %s%s" % (short, ", in the DLC folder and in dlc_packages.txt" if item["listed"]
                                                  else " (dlc_packages.txt names %s, and no file has that name)" % short)
        cut = name.encode("utf-8")[:XCONTENT_NAME_MAX].decode("utf-8", "replace")
        if cut.endswith(" "):   # (the game unpacked such a name into a second folder ending in a space)
            item["action"] += ("; the game may keep warning about a leftover folder named \"%s\" next to it: delete that "
                               "one with the game closed" % cut)
        item["ops"], item["fixable"] = ops, True
    return out


def _write_list(p, lines, nl):
    while lines and not lines[-1].strip():
        lines.pop()
    tmp = "%s.%d.%s.hodtmp" % (p, os.getpid(), uuid.uuid4().hex[:6])
    try:
        with open(tmp, "w", encoding="utf-8", newline="") as f:
            f.write(nl.join(lines) + nl)
        _replace(tmp, p)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def _rename_in_list(p, rename, strict=True):
    """dlc_packages.txt with each long name's lines naming the short one instead (its id kept; a line without one gets
    the long name as its id, which it had). A line whose short name is listed already goes. -> the long names found."""
    lst = _list_entries(p)   # (read just now: the editor or the loader may have listed a package meanwhile)
    if not lst or not lst["utf8"]:
        raise OSError("%s changed meanwhile and can't be read as UTF-8 text" % p)
    lines, found, drop = list(lst["lines"]), set(), set()
    names = {name for _, name, _ in lst["entries"]}
    for idx, name, pid in reversed(lst["entries"]):   # (from the end: the game keeps a name's last line and its id)
        if name not in rename:
            continue
        found.add(name)
        if rename[name] in names:
            drop.add(idx)
        else:
            lines[idx] = rename[name] + "\t" + pid   # (pid is the long name itself for a line that had no id)
            names.add(rename[name])
    if strict and set(rename) - found:   # (checked before anything is written)
        raise OSError("%s is no longer in %s (it changed meanwhile): look again" % (sorted(set(rename) - found)[0], p))
    if found:
        _write_list(p, [ln for i, ln in enumerate(lines) if i not in drop], lst["nl"])
    return found


_FIX_LOCK = threading.Lock()


def fix_long_dlc_names(exe, game_data=None, names=None):
    """Give each fixable long package file (all, or those in `names`) its installed name: first in dlc_packages.txt
    (with the short name listed the game keeps an installed copy, whichever name the file has meanwhile), then the
    file in dlc/ (renamed; a long copy whose short-named copy is the same file is deleted). A copy of the list is kept
    first. The game must be closed. -> {fixed: [{from, to, action}], backup, problems}: problems are steps that failed
    after the list was changed (Fix names offers what is left again). ValueError when there is nothing to fix;
    OSError when nothing could be changed."""
    with _FIX_LOCK:
        items = long_dlc_names(exe, game_data)
        chosen = [i for i in items if i["fixable"] and (names is None or i["file"] in names)]
        if names is not None:
            blocked = [i for i in items if i["file"] in names and not i["fixable"]]
            if blocked:
                raise ValueError("%s can't be renamed: %s" % (blocked[0]["file"], blocked[0]["why"]))
        if not chosen:
            raise ValueError("no DLC package file needs a shorter name")
        p = dlc_list_path(exe)
        for f in [p] + [o[1] for i in chosen for o in i["ops"]]:   # (checked before anything is changed)
            if not _can_write(f):
                raise OSError("%s can't be changed (read-only, or the folder needs administrator rights)" % f)
        backup = "%s.%s-%s.hodbak" % (p, time.strftime("%Y%m%d-%H%M%S"), uuid.uuid4().hex[:4])
        with open(p, "rb") as f, open(backup, "xb") as g:
            g.write(f.read())
        rename = {i["file"]: i["installed"] for i in chosen if i["listed"]}
        try:
            if rename:
                _rename_in_list(p, rename)
        except BaseException:
            try:
                os.remove(backup)   # (the list is as it was)
            except OSError:
                pass
            raise
        problems, done = [], []
        for i in chosen:
            ok = True
            for kind, src, dst in sorted(i["ops"], key=lambda o: o[0] != "rename"):   # (renames first: a delete is final)
                try:
                    if kind == "rename":
                        if os.path.exists(dst):   # (os.rename would replace it outside Windows)
                            raise OSError("%s is there already" % dst)
                        os.rename(src, dst)
                    elif _same_content(src, dst, cached=False):
                        os.remove(src)
                    else:
                        raise OSError("%s is no longer the same file as %s" % (dst, src))
                except OSError as e:
                    ok = False
                    problems.append("%s: %s (the list names %s already; Fix names again once the file is free)"
                                    % (src, e, i["installed"]))
            if ok:
                done.append(i)
        if rename:   # (an editor or loader writing the list at the same moment may have put a long name back)
            try:
                _rename_in_list(p, rename, strict=False)
            except OSError as e:
                problems.append("dlc_packages.txt could not be checked again (%s): look at the warning again" % e)
        return {"fixed": [{"from": i["file"], "to": i["installed"], "action": i["action"]} for i in done], "backup": backup,
                "problems": problems}


def loader_data():
    """The Mod Loader's own data folder: loader_data beside it, or the one HOD_LOADER_DATA names. A phone's app names one
    (modloader/phone.py): there the tools' own folder is replaced by each new version of the app, and the numbers its
    items got must outlive that. Read when modloader.py is imported, so it is set before."""
    return os.environ.get("HOD_LOADER_DATA") or os.path.join(ROOT, "tools", "modloader", "loader_data")


def _loader_choice():
    """The game chosen in the Mod Loader's Settings ({"exe", "content_root"}), or {}: with no paths.json the editor
    works on the same game. Its content folder may not be there yet: OpenHoD makes it at its first start."""
    try:
        with open(os.path.join(loader_data(), "config.json"), encoding="utf-8") as f:
            v = json.load(f)
        v = current_paths(v) if isinstance(v, dict) else v
        if isinstance(v, dict) and isinstance(v.get("exe"), str) and isinstance(v.get("content_root"), str) and \
                os.path.isfile(v["exe"]) and v["content_root"] and (
                    os.environ.get("HOD_TEST_OLD_BUILD") == "1" or any(
                        os.path.isfile(os.path.join(os.path.dirname(v["exe"]), n)) for n in ("openhod.json", "hodfork.json"))):
            # (OpenHoD only, as openhodplace.is_openhod; enemyproxy.is_fork can't be imported here: hodlib/library.py asks this
            # while it is being imported)
            return {"exe": v["exe"], "content_root": v["content_root"]}
    except (OSError, ValueError):
        pass
    return {}


def _other_build(exe):
    """Whether a program is there and is not OpenHoD (as _loader_choice looks)."""
    return bool(exe) and os.path.isfile(exe) and os.environ.get("HOD_TEST_OLD_BUILD") != "1" and not any(
        os.path.isfile(os.path.join(os.path.dirname(exe), n)) for n in ("openhod.json", "hodfork.json"))


def detect():
    """{"exe", "game_data", "content_root", "layout"}: any path may be None when it cannot be found. In this order:
    paths.json, the development checkout's own game, the Mod Loader's choice, what is found by itself. A paths.json whose
    game is gone or another build, or a checkout's own game that is one, steps back for an OpenHoD chosen in the Mod Loader."""
    ov = _override()
    if ov.get("exe") and (_other_build(ov["exe"]) or not os.path.isfile(ov["exe"])) and _loader_choice():
        ov = _loader_choice()
    dev_data, dev_content = os.path.join(ROOT, "game", "game-data"), os.path.join(ROOT, "game", "content")
    if valid_game_data(dev_data) and not ov:   # the development checkout
        exe = find_exe(os.path.join(ROOT, "runtime", "release", "HarmonyRecomp-windows-amd64")) or find_exe()
        if not (_other_build(exe) and _loader_choice()):
            return {"exe": exe, "game_data": dev_data, "content_root": dev_content, "layout": "dev"}
    ov = ov or _loader_choice()
    exe = ov.get("exe") if ov.get("exe") and os.path.isfile(ov["exe"]) else find_exe()
    game_data = ov.get("game_data") if valid_game_data(ov.get("game_data")) else \
        next((c for c in game_data_candidates(exe) if valid_game_data(c)), None)
    if ov.get("content_root"):
        content = ov["content_root"]
    else:
        cands = content_candidates(exe)
        found = [c["path"] for c in cands if content_has_title(c["path"])]
        # Nothing yet (no DLC installed, never played): the folder the game will use.
        content = found[0] if found else (cands[0]["path"] if cands else None)
    return {"exe": exe, "game_data": game_data, "content_root": content, "layout": "package" if exe else "defaults"}


def play_exes(paths):
    """The full paths of the game exes the editor's Play may start for these paths (its Stop closes only them, never
    another install's game): the game in use, and in the development checkout the two builds play_chapter.py starts
    through run-game.ps1."""
    out = [game_exe(paths.get("exe"))] if paths.get("exe") else []
    if paths.get("layout") == "dev":
        out += [os.path.join(ROOT, "build", "runtime", EXE_NAMES[0]),
                os.path.join(ROOT, "runtime", "release", "HarmonyRecomp-windows-amd64", EXE_NAMES[0])]
    seen, uniq = set(), []
    for p in out:
        k = os.path.normcase(os.path.abspath(p))
        if k not in seen:
            seen.add(k)
            uniq.append(p)
    return uniq


def update_folder(exe, game_data):
    """The folder with title update 2: the game's own, where it is copied over the game's files; an OpenHoD that HoD Tools made
    before 2026-12-26 may have it in one of its own, which its settings name. The game lays that one over its files, but only
    when it is told where it is (B-fork-title-update-own-folder)."""
    if not os.path.isfile(os.path.join(game_data, "default.xexp")):
        for v in launch_values(exe, "update_data_root"):
            if os.path.isfile(os.path.join(v["path"], "default.xexp")):
                return v["path"]
    return game_data


def launch_command(paths, keys=False):
    """How to start the game for a player. Dojutsu's release: its setup script, as the release launcher's Play button
    runs it (setup when needed, then the game with the player's own name, language and online settings); the launcher
    exe itself, started with no option, only opens its start window and the game waits for a click there.
    Otherwise the exe with these paths. keys: keyboard-and-mouse mode on for this run (the editor's Play presses menu
    keys); off for a player's start, since that mode captures the mouse while the game runs.
    Raises ValueError for an OpenHoD copy built for another OS or CPU (buildtarget.py), and for an exe whose path is too
    long for Windows to start (longpaths.py)."""
    exe = game_exe(paths.get("exe"))
    if not exe:
        return None
    from . import enemyproxy   # (here: enemyproxy is the stamp's one reader)
    refused = enemyproxy.fork_start_refusal(exe) or longpaths.start_refusal(exe)
    if refused:
        raise ValueError(refused)
    setup = os.path.join(os.path.dirname(exe), SETUP_SCRIPT)
    ps = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
    if os.path.isfile(setup) and paths.get("layout") != "dev" and os.path.isfile(ps) and not under_wine():
        return [ps, "-NoLogo", "-NoProfile", "-STA", "-ExecutionPolicy", "Bypass", "-File", setup]
    # (under Wine/Proton there is no PowerShell: the exe itself, with the folders the tools found)
    cmd = [exe] + (["--mnk_mode=true"] if keys else [])   # (without it: the player's own Controls setting)
    if _is_fork(exe):   # (our fork, ReXGlue v0.14: the scoped names; no --app.user_root for instance 1, since a command-line
        # value would override the Game settings page's save location and is never saved: OPENHOD_LAUNCHER_SPEC.md 3.1)
        if keys:
            cmd[-1:] = ["--hid.mnk_mode=true"]
        if paths.get("game_data"):
            cmd += ["--title.game_root=" + paths["game_data"], "--title.update_root=" + update_folder(exe, paths["game_data"])]
        return cmd
    if paths.get("game_data"):
        cmd += ["--game_data_root=" + paths["game_data"], "--update_data_root=" + paths["game_data"]]
    if paths.get("content_root"):
        cmd.append("--user_data_root=" + paths["content_root"])
    return cmd
