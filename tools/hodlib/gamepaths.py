"""Where the game keeps its files, found from where these tools are.

Three layouts work without any setup:
  * the development checkout: game/game-data and game/content next to tools/ (run-game.ps1 passes them);
  * the tools placed next to the game's exe (the drop-in package): the exe, its launch scripts and
    harmonyrecomp.toml, then HarmonyRecomp's own defaults;
  * HarmonyRecomp's defaults alone: game data in %LOCALAPPDATA%\\HarmonyRecomp\\game-data, DLC and saves in
    Documents\\harmonyrecomp (the release setup and its importer put them there).
Both recomps work: Dojutsu's Harmony (game-data next to the exe) and Wrexxial's HarmonyRecomp (assets next to the
exe; DLC and saves in Documents\\harmonyrecomp unless a launch script passes --user_data_root).
paths.json next to tools/ ({"exe", "game_data", "content_root"}, any of them) overrides what is found
(tools/use_game.py writes it for a chosen exe).
"""
import ctypes
import glob
import json
import os
import re
import tempfile
import threading
import time
import uuid

def long_path(p):
    """The path under its long names (a compiled program can see its own folder under 8.3 names, HODEDI~1)."""
    if os.name != "nt" or "~" not in p:
        return p
    buf = ctypes.create_unicode_buffer(32768)
    n = ctypes.windll.kernel32.GetLongPathNameW(p, buf, len(buf))
    return buf.value if 0 < n < len(buf) else p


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
EXE_NAMES = ("harmonyrecomp.exe",)
LAUNCHER_NAME = "Harmony of Despair.exe"   # Dojutsu's release launcher: setup, then its own start window (not the game)
SETUP_SCRIPT = "Setup-Harmony.ps1"          # what that window's Play button runs: setup if needed, then the game
# Strings that tell the two HarmonyRecomp builds apart (in their exes).
FAMILY_MARKERS = (("dojutsu", b"Harmony chapter unlock: DLC chapters follow Chapter 6"),
                  ("wrexxial", b"[dlc] dlc_packages.txt missing next to the exe"))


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


def default_game_data():
    base = os.environ.get("LOCALAPPDATA")
    return os.path.join(base, "HarmonyRecomp", "game-data") if base else None


def default_content_roots():
    out = [os.path.join(documents_folder(), "harmonyrecomp")]
    if os.environ.get("LOCALAPPDATA"):   # (the importer's fallback when there is no Documents folder)
        out.append(os.path.join(os.environ["LOCALAPPDATA"], "HarmonyRecomp", "content"))
    return out


def launch_values(exe, key):
    """--<key> values passed by launcher scripts near the exe (e.g. run-game.ps1) and harmonyrecomp.toml: [{path, why}]."""
    out = []
    exe_dir = d = os.path.dirname(os.path.abspath(exe))
    for _ in range(5):   # a launcher script that passes --<key>
        ed = glob.escape(d)   # ("[XBLA]" in a folder name is not a pattern)
        for script in glob.glob(os.path.join(ed, "*.ps1")) + glob.glob(os.path.join(ed, "*.bat")) + glob.glob(os.path.join(ed, "*.cmd")):
            try:
                text = open(script, encoding="utf-8", errors="replace").read()
            except OSError:
                continue
            # A script above the exe's folder launches this exe only when it names it (run-game.ps1 names
            # runtime\release\...\harmonyrecomp.exe): another install further down (recomps\...) is not its game.
            if d != exe_dir and os.path.relpath(os.path.abspath(exe), d).lower() not in text.replace("/", "\\").lower():
                continue
            m = re.search(r"--%s[= ]\"([^\"]+)\"" % key, text) or \
                re.search(r"--%s=([^\"'\s)]+(?: [^\"'\s)-][^\"'\s)]*)*)" % key, text)
            if m:
                p = m.group(1).replace("$PSScriptRoot", d).replace("$root", d).replace("%~dp0", d + os.sep)
                if "$" in p or "%" in p:   # (a script variable this cannot expand)
                    continue
                out.append({"path": os.path.normpath(os.path.join(d, p)), "why": "launch script " + os.path.basename(script)})
        d2 = os.path.dirname(d)
        if d2 == d:
            break
        d = d2
    # The game's own settings file next to its exe (both builds read it at every start): game_data_root, user_data_root
    # and update_data_root may point at folders elsewhere (relative ones are taken from the exe's folder).
    toml = os.path.join(exe_dir, "harmonyrecomp.toml")
    if os.path.exists(toml):
        value = None
        try:
            import tomllib
            with open(toml, "rb") as f:
                v = tomllib.load(f).get(key)
            value = v if isinstance(v, str) and v.strip() else None
        except (ImportError, OSError, ValueError):   # (an invalid file: the game ignores it too; a simple look then)
            try:
                text = open(toml, encoding="utf-8", errors="replace").read()
            except OSError:
                text = ""
            m = re.search(r'^\s*%s\s*=\s*(?:"([^"]+)"|\'([^\']+)\')' % key, text, re.M)
            value = (m.group(1).replace("\\\\", "\\") if m.group(1) else m.group(2)) if m else None
        if value:
            out.append({"path": os.path.normpath(os.path.join(exe_dir, value)), "why": "harmonyrecomp.toml"})
    return out


def find_exe(start=ROOT):
    """harmonyrecomp.exe in this folder, the one above (tools placed next to the game) or the one above that."""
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
    out += [{"path": p, "why": "HarmonyRecomp's default"} for p in default_content_roots()]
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
        # Wrexxial's HarmonyRecomp: assets next to the installed exe, or in the project above out/build/<preset>/
        out += [os.path.join(d, "assets"), os.path.normpath(os.path.join(d, "..", "..", "..", "assets"))]
    if default_game_data():
        out.append(default_game_data())
    return out


def _override():
    try:
        with open(os.path.join(ROOT, "paths.json"), encoding="utf-8") as f:
            v = json.load(f)
        return v if isinstance(v, dict) else {}
    except (OSError, ValueError):
        return {}


# Wrexxial's HarmonyRecomp from v0.3.2 (commit e4f7d20) deletes, every time the game starts, each installed DLC package
# that is not in the dlc_packages.txt next to its exe (the packages it recompiled code for, so that a package with code
# it never saw can't crash the game). Ours hold no code: the editor and the loader list them in that file (their own
# lines only; the build's stay as they are). Such a build is known by that log message in its exe.
PRUNE_MARK = b"was not part of this build; removed its installed copy"
PRUNE_NOTE = ("this HarmonyRecomp build (Wrexxial's v0.3.2 or later) deletes, every time the game starts, each DLC package "
              "missing from the dlc_packages.txt next to harmonyrecomp.exe. The editor and the Mod Loader list their "
              "packages there: start the game from the Mod Loader (Start the game), which puts the list right just "
              "before the game starts, also after you update or rebuild that game")
OUR_PACKAGE_RE = re.compile(r"^(HoDMod_|HoDEditor_|HoDMusic_|HoDGameMod_|HoDTitles_)\d{2}\Z")
_PRUNES = {}


def game_exe(path):
    """The game's own exe for a path chosen in Settings: Dojutsu's release launcher stands for the harmonyrecomp.exe
    next to it (the launcher is never the game process)."""
    if path and os.path.basename(path).lower() == LAUNCHER_NAME.lower():
        cand = os.path.join(os.path.dirname(path), EXE_NAMES[0])
        if os.path.isfile(cand):
            return cand
    return path


_FAMILY = {}


def build_family(exe):
    """'dojutsu', 'wrexxial' or None: which HarmonyRecomp build an exe is (found by marker strings, cached)."""
    exe = game_exe(exe)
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
# Both builds read their settings, at every start, from harmonyrecomp.toml next to their exe (rexglue's cvars; a
# top-level key is the option's name), whichever way the game is started: Dojutsu's release launcher and setup script
# pass no window option, so this file is the one place that works for every start. Their "fullscreen" is borderless
# (a window covering the screen: SDL 3's desktop fullscreen in Dojutsu's, the Win32 popup way in Wrexxial's); neither
# offers exclusive fullscreen. Defaults: Dojutsu's starts fullscreen, Wrexxial's windowed.
GAME_CONFIG = "harmonyrecomp.toml"
WINDOW_DEFAULTS = {"dojutsu": "fullscreen", "wrexxial": "windowed"}
WINDOW_LINE = "fullscreen = %s   # the game window: set by the HoD Mod Loader (Settings)"
_CONFIG_HEADER = "# Settings for harmonyrecomp.exe, read at every start. Made by the HoD Mod Loader for the game window."
_WINDOW = {}


def game_config_path(exe):
    exe = game_exe(exe)
    return os.path.join(os.path.dirname(exe), GAME_CONFIG) if exe else None


def window_support(exe):
    """Whether this build has the window option and reads its settings file (marker strings in the exe, cached)."""
    exe = game_exe(exe)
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
    """Whether this build writes the window as it was left into its settings file when it closes (Wrexxial's v0.6.0
    and later: its F11 key; the marker is that key's binding name in the exe, cached with window_support's reading)."""
    exe = game_exe(exe)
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


def _top_level_end(lines):
    """Index of the first [table] or [[array]] header: top-level keys (option names) come before it. (A line of a
    multi-line array that starts with [ is not a header.)"""
    return next((i for i, line in enumerate(lines) if _TABLE_RE.match(line)), len(lines))


def window_mode(exe):
    """'fullscreen', 'windowed', or None (no line, or a file that can't be read: the build's own default), from the
    game's settings file."""
    p = game_config_path(exe)
    try:
        lines, _ = _config_lines(p) if p else (None, None)
    except (OSError, UnicodeDecodeError):   # (saved in another encoding, say: the loader leaves it alone)
        return None
    for line in (lines or [])[:_top_level_end(lines or [])]:
        m = re.match(r"\s*fullscreen\s*=\s*(true|false)\b", line)
        if m:
            return "fullscreen" if m.group(1) == "true" else "windowed"
    return None


def set_window_mode(exe, mode):
    """Set the window line of the game's settings file: 'fullscreen', 'windowed', or None to take it out (the build's
    own default). Every other line stays; a file made only for this goes again when the line does."""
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
    end = _top_level_end(lines)
    at = [i for i in range(end) if re.match(r"\s*fullscreen\s*=", lines[i])]
    for i in reversed(at):
        del lines[i]
    end -= len(at)
    if mode:
        lines.insert(at[0] if at else end, WINDOW_LINE % ("true" if mode == "fullscreen" else "false"))
    if [line for line in lines if line.strip()] in ([], [_CONFIG_HEADER]):
        if os.path.exists(p):
            os.remove(p)
        return
    if os.path.exists(p) and not _can_write(p):
        raise OSError("%s can't be changed (read-only, or the folder needs administrator rights)" % p)
    text = nl.join(lines) + nl
    try:   # (the file as changed must read back as TOML with the window as chosen, or it stays as it was)
        import tomllib
        got = tomllib.loads(text).get("fullscreen")
    except (ImportError, ValueError):
        got = "unreadable"
    if got != {None: None, "fullscreen": True, "windowed": False}[mode]:
        raise OSError("%s is laid out in a way the Mod Loader can't safely change: set fullscreen = true or false in it "
                      "yourself" % p)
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
        raise ValueError("this HarmonyRecomp build (Wrexxial's v0.3.2 or later) deletes, every time the game starts, each "
                         "DLC package missing from %s, and that file %s: installed levels would vanish. Fix the file "
                         "(or use Wrexxial's v0.3.1 or Dojutsu's build) and try again"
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
# Wrexxial's HarmonyRecomp (v0.6.0 checked, src/dlc.cpp) installs each package file listed in dlc_packages.txt from dlc/
# into the content folder. The SDK keeps a content file name in 42 bytes (XCONTENT_DATA::file_name_raw[42], cut
# silently by set_file_name), so a package file named longer is installed under its first 42 characters; the build's
# removal pass then looks that short name up among the full names of the list, never finds it, and deletes the
# installed copy as "not part of this build" at every start, and the install pass unpacks it again. The DLC still
# plays, but anything changed in its installed folder is undone at each start (and its online id isn't found:
# DlcIdOf has the same blind spot). Official package names are exactly 42 characters: only renamed files hit it. The
# tools never change the game, so the way out is the file's name: its first 42 characters, in dlc/ and in the list.
# Running that game's setup again copies the package from the folder it was given, under that folder's name.
XCONTENT_NAME_MAX = 42
LONG_NAME_NOTE = ("this HarmonyRecomp build installs a DLC package file under the first 42 characters of its name, then "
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


def detect():
    """{"exe", "game_data", "content_root", "layout"}: any path may be None when it cannot be found."""
    ov = _override()
    dev_data, dev_content = os.path.join(ROOT, "game", "game-data"), os.path.join(ROOT, "game", "content")
    if valid_game_data(dev_data) and not ov:   # the development checkout
        exe = find_exe(os.path.join(ROOT, "runtime", "release", "HarmonyRecomp-windows-amd64")) or find_exe()
        return {"exe": exe, "game_data": dev_data, "content_root": dev_content, "layout": "dev"}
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


def launch_command(paths, keys=False):
    """How to start the game for a player. Dojutsu's release: its setup script, as the release launcher's Play button
    runs it (setup when needed, then the game with the player's own name, language and online settings); the launcher
    exe itself, started with no option, only opens its start window and the game waits for a click there.
    Otherwise the exe with these paths. keys: keyboard-and-mouse mode on for this run (the editor's Play presses menu
    keys); off for a player's start, since that mode captures the mouse while the game runs."""
    exe = game_exe(paths.get("exe"))
    if not exe:
        return None
    setup = os.path.join(os.path.dirname(exe), SETUP_SCRIPT)
    ps = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
    if os.path.isfile(setup) and paths.get("layout") != "dev" and os.path.isfile(ps) and not under_wine():
        return [ps, "-NoLogo", "-NoProfile", "-STA", "-ExecutionPolicy", "Bypass", "-File", setup]
    # (under Wine/Proton there is no PowerShell: the exe itself, with the folders the tools found)
    cmd = [exe] + (["--mnk_mode=true"] if keys else [])   # (without it: the player's own Controls setting)
    if paths.get("game_data"):
        cmd += ["--game_data_root=" + paths["game_data"], "--update_data_root=" + paths["game_data"]]
    if paths.get("content_root"):
        cmd.append("--user_data_root=" + paths["content_root"])
    return cmd
