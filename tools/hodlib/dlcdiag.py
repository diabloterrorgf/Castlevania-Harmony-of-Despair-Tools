"""Why the Mod Loader doesn't see an official DLC package: a short code (DLC-0 ... DLC-10) and what to do about it.

The Mod Loader counts an official package as installed when its content folder holds it unpacked
(<content root>/0000000000000000/58410A7A/00000002/<name>/000info/packageNN.dat). How it gets there, for the older PC build's
HarmonyRecomp (v0.6.0 read: installer/, scripts/build.py, src/dlc.cpp):
  1. HarmonyRecomp-Setup.exe asks for a DLC folder (kept in the registry, HKCU\\Software\\HarmonyRecomp DlcDir, and
     written to <game>\\setup.log as "DLC folder: ..."). Every setup run builds dlc_packages.txt from THAT folder only
     and copies the packages it lists into <game>\\dlc (files already in <game>\\dlc stay, but are not listed again).
  2. The setup leaves a package out when its code can't be recompiled ("DLC: <name> - LEFT OUT"), and all of them
     when the title update (000B0000) is missing.
  3. At every start the game deletes installed packages missing from dlc_packages.txt and unpacks listed ones from
     <game>\\dlc into the content folder it was started with (--user_data_root: the Mod Loader passes its own content
     folder, a launch script may pass <game>\\user, nothing at all, as with the setup's shortcuts, means
     Documents\\harmonyrecomp).
  4. A package file named over 42 characters is unpacked again at every start (gamepaths.long_dlc_names).
The links are checked from the game's end back to the setup's (_diagnose); the first broken one gives the code.
Everything here only reads files.
Codes are stable: docs/research/DLC_ERROR_CODES.md lists them (players quote them when they ask for help).
"""
import glob
import mmap
import os
import re
import time

from . import gamepaths, officialdlc, pkgnum, stfs

TITLE_ID = gamepaths.TITLE_ID
DLC_RE = re.compile(r"^000info/package(\d\d)\.dat$", re.I)

CODES = {   # code -> its short name (the page's tooltip adds the details for the package at hand)
    "DLC-0": "not installed in the content folder (a game build without a DLC list)",
    "DLC-1": "no package file for it was found",
    "DLC-2": "in the setup's DLC folder, but the setup hasn't been run with it",
    "DLC-3": "only in the game's dlc folder: the setup's DLC folder doesn't have it",
    "DLC-4": "listed: the game installs it at its next start",
    "DLC-5": "the game could not install it",
    "DLC-6": "its file name is over 42 characters",
    "DLC-7": "the game's last start used another content folder (a note)",
    "DLC-8": "the setup left it out",
    "DLC-9": "the setup left all DLC out (the title update was missing)",
    "DLC-10": "listed, but its file is gone from the game's dlc folder",
}

# Chapter -> the official map pack that adds it (read from their stage definitions: stage00_04 ... stage00_11).
CHAPTER_PACKAGES = {7: 1, 8: 2, 9: 3, 10: 4, 11: 7}

_NUM = {}      # (path, size, mtime) -> (package number, title): HoD DLC packages only
_DIRS = {}     # folder -> (time, {number: [paths]}): the setup's DLC folder, walked again only every few minutes
_CACHE = {}    # (exe, content root, ...) -> (time, result)
CACHE_SECONDS = 15
DIR_SECONDS = 300
MIN_PACKAGE = 0xA000   # (stfs.Stfs refuses anything smaller: no package is)


def package_info(path):
    """(official package number, display name) of a DLC package file (its 000info/packageNN.dat and its header's
    English title), or (None, None) for any other file (cached per file version)."""
    try:
        st = os.stat(path)
    except OSError:
        return None, None
    if st.st_size < MIN_PACKAGE:
        return None, None
    key = (os.path.normcase(os.path.abspath(path)), st.st_size, st.st_mtime_ns)
    got = _NUM.get(key)
    if got is not None:
        return got
    num, title = None, None
    if gamepaths._is_hod_dlc(path):
        try:
            with open(path, "rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as m:
                pkg = stfs.Stfs(m)
                title = (pkg.display_name or "").strip() or None   # (the setup prints it stripped)
                for name in pkg.names():
                    hit = DLC_RE.match(name)
                    if hit:
                        num = int(hit.group(1))
                        break
        except (OSError, ValueError):
            num = None
    if len(_NUM) > 8192:
        _NUM.clear()
    _NUM[key] = (num, title)   # (other files too: a big setup DLC folder isn't read again at each walk)
    return num, title


def package_number(path):
    return package_info(path)[0]


def _package_files(folder, depth=5):
    """{number: [paths]} of the HoD DLC packages in a folder and its subfolders, as the setup searches its DLC folder
    (build.py find_packages: 5 levels, no dot files or folders, a file name only once). Walked again every few minutes."""
    if not folder:
        return {}
    key = os.path.normcase(os.path.abspath(folder))
    hit = _DIRS.get(key)
    if hit and hit[2] is None and time.time() - hit[0] < DIR_SECONDS:
        return hit[1]   # (a folder that isn't there - maybe an offline network drive - is looked for again later)
    if not os.path.isdir(folder):
        _DIRS[key] = (time.time(), {}, None)
        return {}
    try:   # (walked again when the folder itself changed, else every few minutes)
        stamp = os.stat(folder).st_mtime_ns
    except OSError:
        stamp = None
    hit = _DIRS.get(key)
    if hit and hit[2] == stamp and time.time() - hit[0] < DIR_SECONDS:
        return hit[1]
    out, seen = {}, set()
    base = len(os.path.abspath(folder).rstrip("\\/").split(os.sep))
    for root, dirs, files in os.walk(folder):
        level = len(os.path.abspath(root).rstrip("\\/").split(os.sep)) - base
        dirs[:] = sorted(d for d in dirs if not d.startswith(".")) if level < depth else []
        for n in sorted(files):
            if n.startswith(".") or n in seen:
                continue
            num = package_number(os.path.join(root, n))
            if num is not None:
                seen.add(n)
                out.setdefault(num, []).append(os.path.join(root, n))
    if len(_DIRS) > 8:
        _DIRS.clear()
    _DIRS[key] = (time.time(), out, stamp)
    return out


def installed_numbers(content_root):
    """{number: folder name} of the packages unpacked in a content folder."""
    mk = os.path.join(content_root or "", "0000000000000000", TITLE_ID, "00000002")
    out = {}
    if not content_root or not os.path.isdir(mk):
        return out
    spare = officialdlc.spares(mk)
    for name in os.listdir(mk):
        if not gamepaths.is_official(name) or name in spare:   # (our own packages and .old folders are never the official DLC)
            continue
        for dat in glob.glob(os.path.join(glob.escape(os.path.join(mk, name)), "000info", "package*.dat")):
            m = pkgnum.of_file(os.path.basename(dat))
            if m:
                out.setdefault(m, name)
    return out


def setup_info(exe):
    """What the last HarmonyRecomp setup run for this game did: {dlc_dir, left_out: {name: why}, no_update: bool,
    log}. From <game>\\setup.log (its own install; each setup run writes it anew), else the registry when its
    InstallDir is this game's folder. None when this game wasn't installed by that setup."""
    game = os.path.dirname(os.path.abspath(gamepaths.game_exe(exe)))
    log = os.path.join(game, "setup.log")
    info = {"dlc_dir": None, "left_out": {}, "no_update": False, "log": None}
    if os.path.isfile(log):
        info["log"] = log
        try:
            with open(log, encoding="utf-8", errors="replace") as f:
                for line in f:
                    line = line.strip()
                    if line.startswith("DLC folder: "):
                        info["dlc_dir"] = line[len("DLC folder: "):].strip()
                    m = re.match(r"(?:##\S+\s+)?DLC: (.+?) - LEFT OUT", line)
                    if m:
                        info["left_out"][m.group(1).strip()] = "its code could not be recompiled"
                    m = re.match(r"skipping (.+?): (.+)$", line)   # (build.py: a package it could not read or use)
                    if m:
                        info["left_out"][m.group(1).strip()] = m.group(2).strip()
                    if "were found but LEFT OUT" in line or "DLC is left out of this build" in line:
                        info["no_update"] = True
        except OSError:
            pass
        return info
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\HarmonyRecomp") as k:
            inst = winreg.QueryValueEx(k, "InstallDir")[0]
            if not gamepaths.same_file(inst, game):
                return None
            try:
                info["dlc_dir"] = winreg.QueryValueEx(k, "DlcDir")[0] or None
            except OSError:
                pass
            return info
    except (ImportError, OSError):
        return None


def _newest_log(exe):
    logs = glob.glob(os.path.join(glob.escape(os.path.dirname(os.path.abspath(gamepaths.game_exe(exe)))), "logs", "*.log"))
    try:
        return max(logs, key=lambda p: (os.path.getmtime(p), p)) if logs else None   # (same time: the higher number)
    except OSError:   # (a log deleted meanwhile)
        return None


def last_user_data(exe):
    """The content folder the game used at its last start ("User data:" near the top of its newest log), or None."""
    log = _newest_log(exe)
    try:
        with open(log, "rb") as f:
            head = f.read(16384)
        head = head[:head.rfind(b"\n") + 1] or head   # (whole lines: no character cut in two)
    except (OSError, TypeError):
        return None
    try:   # (a path the game was given comes as UTF-8; its default folder in the Windows code page)
        text = head.decode("utf-8")
    except UnicodeDecodeError:
        text = head.decode("mbcs" if os.name == "nt" else "latin-1", "replace")
    for line in text.splitlines()[:40]:
        m = re.search(r"\bUser data:\s+(.+?)\s*$", line)
        if m:
            return m.group(1)
    return None


def game_install_errors(exe):
    """{package file name: log line} for packages the game's newest log says it could not install."""
    newest = _newest_log(exe)
    if not newest:
        return {}
    out = {}
    try:
        with open(newest, encoding="utf-8", errors="replace") as f:
            for line in f:
                m = re.search(r"\[dlc\] (?:could not install (.+?) \(error|(.+?) is not a Harmony of Despair DLC package)", line)
                if m:
                    out[(m.group(1) or m.group(2)).strip()] = line[line.find("[dlc]"):].strip()
    except OSError:
        pass
    return out


# How a code shows: "info" (a normal state: not owned, not unpacked yet, a note about the game's last start) is shown
# calm; "warn" means something is in the way and the player can act on it.
LEVELS = {"DLC-0": "info", "DLC-1": "info", "DLC-4": "info", "DLC-7": "info"}


def _entry(code, text):
    return {"code": code, "title": CODES[code], "text": text, "level": LEVELS.get(code, "warn")}


def diagnose(exe, content_root, game_data=None, numbers=None, cached=True):
    """{package number: {code, title, text, level}} for each official package (OFFICIAL_NAMES, or `numbers`) that the content
    folder doesn't hold. Only reads files; cached for a few seconds (the page looks every 5 s)."""
    numbers = sorted(numbers if numbers is not None else gamepaths.OFFICIAL_NAMES)
    key = (os.path.normcase(os.path.abspath(exe or "")), os.path.normcase(os.path.abspath(content_root or "")),
           tuple(numbers), game_data)
    hit = _CACHE.get(key)
    if cached and hit and time.time() - hit[0] < CACHE_SECONDS:
        return hit[1]
    res = _diagnose(exe, content_root, game_data, numbers)
    if len(_CACHE) > 16:
        _CACHE.clear()
    _CACHE[key] = (time.time(), res)
    return res


def _ran_elsewhere(exe, content_root):
    """The content folder the game's last start used, when its log proves it wasn't the Mod Loader's (else None). A
    start from the Mod Loader always passes the Mod Loader's folder; only a start from elsewhere (a shortcut, the exe
    itself) can use another one, and only a log line says it did."""
    used = last_user_data(exe) if exe else None
    if not used or not content_root:
        return None
    if gamepaths.same_file(used, content_root) or \
            os.path.normcase(os.path.abspath(used)) == os.path.normcase(os.path.abspath(content_root)):
        return None
    return used


def _dlc7(used, n, content_root):
    there = n in installed_numbers(used)
    return _entry("DLC-7", "Nothing to fix: the game's last start used %s for its DLC and saves%s, not the Mod "
                  "Loader's folder %s. Starting the game from the Mod Loader installs it there." % (
                      used, " (it is installed there)" if there else "", content_root))


def _diagnose(exe, content_root, game_data, numbers):
    """The checks run from the game's end back to the setup's (the first broken link the player can act on wins):
    long name, the listed file, the game's start (an install error, a last start with another folder, not unpacked yet), then
    the setup (left out, no title update, not run with it, the folder it reads), then nothing found."""
    have = installed_numbers(content_root)
    missing = [n for n in numbers if n not in have]
    if not missing:
        return {}
    out = {}
    mk = os.path.join(content_root or "?", "0000000000000000", TITLE_ID, "00000002")
    used = _ran_elsewhere(exe, content_root)
    if not exe or not gamepaths.prunes_unlisted_dlc(exe):
        for n in missing:
            out[n] = _dlc7(used, n, content_root) if used and n in installed_numbers(used) else \
                _entry("DLC-0", "Not in %s. Install it with that game's own DLC setup (this game build has no DLC list "
                       "to check further)." % mk)
        return out
    lst = gamepaths._list_entries(gamepaths.dlc_list_path(exe))
    listed = {name: pid for _, name, pid in (lst["entries"] if lst else [])}
    folders = gamepaths.dlc_folders(exe, game_data)
    in_game, present = {}, set()   # number -> file names in the game's dlc folders; every file name there
    for d in folders:
        try:
            names = os.listdir(d)
        except OSError:
            continue
        for name in names:
            if os.path.isfile(os.path.join(d, name)):
                present.add(name)
                num = package_number(os.path.join(d, name))
                if num is not None:
                    in_game.setdefault(num, []).append(name)
    long_names = {i["file"]: i for i in gamepaths.long_dlc_names(exe, game_data)}
    setup = setup_info(exe)
    in_setup = _package_files(setup["dlc_dir"]) if setup and setup.get("dlc_dir") else {}
    errors = game_install_errors(exe)
    game_dir = ", ".join(folders) or os.path.join(os.path.dirname(os.path.abspath(gamepaths.game_exe(exe))), "dlc")

    def labels(n):   # (how the setup's log names a package: its title, else its file name)
        paths = [os.path.join(d, f) for d in folders for f in in_game.get(n, []) if os.path.isfile(os.path.join(d, f))]
        paths += in_setup.get(n, [])
        return {os.path.basename(p) for p in paths} | {package_info(p)[1] for p in paths if package_info(p)[1]}

    for n in missing:
        files = in_game.get(n, [])
        listed_here = [f for f in files if f in listed]
        by_id = [name for name, pid in listed.items() if pid.lower() == "package%02d" % n and name not in listed_here]
        left = next(((x, setup["left_out"][x]) for x in labels(n) if setup and x in setup["left_out"]), None)
        if any(f in long_names for f in files + by_id):
            f = next(f for f in files + by_id if f in long_names)
            out[n] = _entry("DLC-6", "%s is %d characters long: the game unpacks it again at every start. Use Fix names "
                            "in the warning at the top of the Mod Loader." % (f, long_names[f]["bytes"]))
        elif listed_here:
            f = listed_here[0]
            if f in errors:
                out[n] = _entry("DLC-5", "At its last start the game's log said: %s. The file may be damaged: copy it again from your "
                                "console." % errors[f])
            elif used:   # (listed and there, and the last start used another folder: a note)
                out[n] = _dlc7(used, n, content_root)
            else:
                out[n] = _entry("DLC-4", "%s is in %s and in dlc_packages.txt: the game unpacks it the next time it "
                                "starts. Start the game once (from the Mod Loader), close it, and look again." % (f, game_dir))
        elif by_id and by_id[0] in present:   # (listed and there, but not readable as a package)
            out[n] = _entry("DLC-5", "%s is in %s but can't be read as a Harmony of Despair DLC package%s. It may be "
                            "damaged or cut short: copy it again from your console." % (
                                by_id[0], game_dir, " (the game's log says: %s)" % errors[by_id[0]] if by_id[0] in errors else ""))
        elif by_id:
            out[n] = _entry("DLC-10", "dlc_packages.txt lists %s for it, but that file is not in %s%s. Put it back, or run "
                            "the older PC build's setup again with the package in the setup's DLC folder." % (
                                by_id[0], game_dir, " (%s there is not listed: the setup lists files by their name)" % files[0]
                                if files else ""))
        elif left:
            out[n] = _entry("DLC-8", "The last setup run left %s out: %s (see %s)." % (
                left[0], left[1], setup.get("log") or "the setup's log"))
        elif setup and setup.get("no_update") and n in in_setup:
            out[n] = _entry("DLC-9", "The last setup run found DLC but left all of it out: the title update (the "
                            "000B0000 package from your console) was missing. Put it into the setup's DLC folder (%s) "
                            "and run the setup again." % setup.get("dlc_dir"))
        elif n in in_setup:
            out[n] = _entry("DLC-2", "The setup's DLC folder has it (%s), but the game wasn't built with it: run the "
                            "older PC build's setup again (Update / Repair)." % in_setup[n][0])
        elif files and not setup:   # (a game built by hand, not by HarmonyRecomp-Setup.exe here)
            out[n] = _entry("DLC-3", "%s is in %s but not in dlc_packages.txt: the game's build wrote that list without "
                            "it. Build the game again with this package in the DLC folder you build with (build.py "
                            "--dlc-dir)." % (files[0], game_dir))
        elif files:
            out[n] = _entry("DLC-3", "%s is in %s but not in dlc_packages.txt, and the setup's DLC folder (%s) doesn't "
                            "have it: each setup run builds the list from that folder only, so it drops this package "
                            "again. Copy the file into the setup's DLC folder (keep that a folder of its own, not the "
                            "game's dlc folder), then run the setup again." % (files[0], game_dir,
                                                                                 setup.get("dlc_dir") or "none chosen"))
        elif not setup:
            out[n] = _entry("DLC-1", "No package file for it in %s. Copy it from your console (58410A7A\00000002) into "
                            "the DLC folder you build the game with and build it again." % game_dir)
        else:
            out[n] = _entry("DLC-1", "No package file for it in %s%s. Copy it from your console (58410A7A\\00000002) "
                            "into the setup's DLC folder and run the older PC build's setup again." % (
                                game_dir, " or in the setup's DLC folder (%s)" % setup["dlc_dir"] if setup and setup.get("dlc_dir") else ""))
    return out
