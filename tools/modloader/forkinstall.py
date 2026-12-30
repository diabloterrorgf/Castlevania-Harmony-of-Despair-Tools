r"""Install, setup and update of the OpenHoD fork from the Mod Loader (docs/research/OPENHOD_LAUNCHER_SPEC.md 4a).

The fork has no installer of its own (the user: "we are doing everything by HoD Tools Launcher"). This module:
  * install(): copies a local fork build (a folder with OpenHoD.exe + openhod.json: our build output) into a new
    folder the player picks, then the player's own game files (title data -> assets, the title update, the DLC
    packages), writes a first settings file and the save folder choice, and copies old v0.8 saves in.
  * check_update() / check_build() / apply_update(): "update" is taking a newer local build output, or a newer build the
    player has downloaded and picks (nothing here downloads one); check_build says whether it is whole and newer. The replaced files are backed up first and put back by rollback(); the settings file, the saves, the game
    data, the DLC and hodmods are never touched.
Nothing here ever writes into the player's original game install: it is only read (and refused as a destination).
Everything is plain files, nothing is started."""
import filecmp
import hashlib
import json
import os
import re
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from hodlib import buildtarget, enemyproxy, gamepaths, laststart, modulelib, newnames, officialdlc, saveio, saveplace  # noqa: E402
from modloader import gamesettings  # noqa: E402

STAMP = enemyproxy.FORK_STAMP   # (openhod.json; the old hodfork.json is still read, enemyproxy.fork_stamp_path)
EXE = buildtarget.exe_name()   # (OpenHoD.exe; OpenHoD on Linux; a build before 1.0.0 has another name: program_in)
RECORD = "hodfork-install.json"   # beside the exe: where the install came from (the Mod Loader's own file)
BACKUPS = "update_backups"        # beside the exe: one folder per update, with manifest.json
KEEP_BACKUPS = 3
TRIALS = ("gpu-trial-", "gpu-fresh-")   # (the record of failed Vulkan starts, gamesettings.py: each copy keeps its own, a build has none to give)
RESCUED = "kept_from_updates"      # beside the exe: files of the player's an old backup held (_rescue); never pruned
# What an update never replaces or removes, and an install never takes from a build folder (the build tree holds
# copies of its builder's game files and settings).
KEEP = {"assets", "dlc", "update", "user", "hodmods", buildtarget.CONFIG.lower(), buildtarget.OLD_CONFIG, buildtarget.OLD_CONFIG + newnames.KEPT, RECORD, BACKUPS.lower(), "logs",
        "dlc_packages.txt"}
SAVE_CHOICES = ("install", "documents")
STAMPS = ("openhod.json", "hodfork.json")   # (the build's stamp, its name today and the older one)
STEAM_FILES = ("steam_api64.dll", "libsteam_api.so", "steam_appid.txt")   # (ship_steam's: a build without them doesn't take them away)


class InstallError(Exception):
    pass


STEAM_APP_ID = "480"   # (Spacewar, RECOMP_FORK_PLAN.md 6; as tools/recompfork/ship_steam.py)
STEAM_DLL = os.path.join(HERE, "loader_data", "steam", "steam_api64.dll")   # (the Mod Loader's own copy)


def ship_steam(folder, dll=None):
    """steam_appid.txt (480) and steam_api64.dll beside the fork's exe (F7.3: its Steam online modes load the DLL from
    there, only when a Steam mode starts), as tools/recompfork/ship_steam.py does for a built copy. The DLL is Valve's
    redistributable, copied from the Mod Loader's loader_data/steam; missing there: a note, not an error (offline and
    direct-IP play don't need it). -> a note for the page."""
    name = "steam_api64.dll" if os.name == "nt" else "libsteam_api.so"
    if os.name != "nt" and buildtarget.host() != "linux-x64":   # (the systems with a Steam build of the fork)
        return "Steam online is not available on this system yet (direct IP and offline play work)"
    given, dll = dll, dll or STEAM_DLL
    if not given:   # (in the Mod Loader's own data, else as the tools' package brings it: make_package.ship_steam_dll)
        dll = next((p for p in (os.path.join(d, name) for d in (os.path.dirname(STEAM_DLL), os.path.join(HERE, "steam")))
                    if os.path.isfile(p)), os.path.join(os.path.dirname(STEAM_DLL), name))
    saveio.write_whole(os.path.join(folder, "steam_appid.txt"), (STEAM_APP_ID + "\n").encode("ascii"))
    dst = os.path.join(folder, name)
    if os.path.isfile(dll):
        try:
            _put(dll, dst)   # (an update that finds the disk full leaves the copy's own)
            return "Steam files (%s, steam_appid.txt) placed for Steam online" % name
        except OSError as e:
            return "%s could not be copied (%s): Steam online modes will say it is missing" % (name, e)
    if os.path.isfile(dst):
        return "steam_appid.txt placed; the copy's own %s is kept" % name
    return ("%s is not in the Mod Loader's loader_data%ssteam folder: Steam online modes will say it is "
            "missing (direct IP and offline play don't need it)" % (name, os.sep if os.name != "nt" else "\\"))


def _norm(p):
    return os.path.normcase(os.path.realpath(p))   # (through links and junctions: the folder it really is)


def _inside(a, b):
    """a is b or below b."""
    a, b = _norm(a), _norm(b)
    return a == b or a.startswith(b.rstrip("\\/") + os.sep)


def _sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for blk in iter(lambda: f.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()


def read_stamp(folder):
    """The stamp (openhod.json, else the old hodfork.json) of a build or install folder, or None."""
    try:
        with open(enemyproxy.fork_stamp_path(folder) or os.path.join(folder, STAMP), encoding="utf-8") as f:
            v = json.load(f)
        return v if isinstance(v, dict) else None
    except (OSError, ValueError):
        return None


def program_in(folder):
    """The path of the game's program in a build or copy: OpenHoD.exe, or its name before 1.0.0 (EXE's when neither is there)."""
    return next((p for p in (os.path.join(folder, n) for n in gamepaths.EXE_NAMES) if os.path.isfile(p)), os.path.join(folder, EXE))


def _runnable(folder):
    """Off Windows the game program needs its execute permission, which a zip or a Windows drive doesn't keep."""
    if os.name != "nt":
        p = program_in(folder)
        os.chmod(p, os.stat(p).st_mode | 0o755)


def is_build(folder):
    return bool(folder) and os.path.isfile(program_in(folder)) and read_stamp(folder) is not None


def _program(folder, stamp):
    """The game program of a build for any platform, or None when it isn't there. The stamp file stands in for it on a
    platform whose program name isn't settled (buildtarget.PLATFORMS)."""
    name = buildtarget.program(buildtarget.platform_of(stamp))
    names = [os.path.join(folder, n) for n in (name, buildtarget.OLD_PROGRAMS.get(name)) if n]
    return next((p for p in names or [enemyproxy.fork_stamp_path(folder)] if p and os.path.isfile(p)), None)


def _check_platform(build, target=buildtarget.THIS_PC):
    """Refuse a build for another OS or CPU than the target's. Before is_build: such a build has no OpenHoD.exe,
    and the player should read why, not that a file is missing."""
    why = buildtarget.install_refusal(read_stamp(build) if build else None, target)
    if why:
        raise InstallError("%s (%s)" % (why, build) if build else why)


# ---------------------------------------------------------------- tools_dir (OPENHOD_LAUNCHER_SPEC.md 4)
# The files that open the Mod Loader, in the order the game tries them (src/hod/launcher.cpp in the fork): the
# package's window, the package's .cmd launcher (a package without the window), this checkout's start script.
TOOLS_LAUNCHERS = ("HoD Tools.exe", "HoD Mod Loader.cmd", "start-modloader.cmd") if os.name == "nt" else ("start-modloader.sh",)


def tools_home(start=None):
    """The HoD Tools folder that holds one of TOOLS_LAUNCHERS: looked for from this module's folder upwards (the
    checkout's root, or a package's root above "HoD Editor Files\\tools"), or None."""
    d = os.path.dirname(os.path.abspath(start or HERE))
    for _ in range(4):
        if any(os.path.isfile(os.path.join(d, n)) for n in TOOLS_LAUNCHERS):
            return d
        up = os.path.dirname(d)
        if up == d:
            break
        d = up
    return None


def stamp_tools_dir(folder, home=None):
    """Write "tools_dir" (the HoD Tools folder) into the copy's openhod.json, so the game started without the
    launcher can offer "Open HoD Tools" in F6. Done by install, update, rollback and every start of the copy from
    the Mod Loader (HoD Tools may have moved). Not found or not writable: left alone. -> the folder written, or None."""
    home = home or tools_home()
    path = enemyproxy.fork_stamp_path(folder)
    if not home or not path:
        return None
    try:
        with open(path, encoding="utf-8-sig") as f:   # (as enemyproxy reads stamps)
            st = json.load(f)
        if not isinstance(st, dict):
            return None
        if st.get("tools_dir") == home:
            return home
        st["tools_dir"] = home
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            json.dump(st, f, indent=2)
        os.replace(tmp, path)
        return home
    except (OSError, ValueError):
        return None


_vkey = buildtarget.version_key


def find_builds(extra=None, default_places=True):
    """Local fork build outputs, for any platform: [{folder, version, commit, platform, exe_sha256, mtime}], newest
    first. Looks in recomps/hodfork/game* (the build script's install folders) and the folders in `extra`."""
    cands = list(extra or [])
    base = os.path.join(gamepaths.ROOT, "recomps", "hodfork")
    if default_places and os.path.isdir(base):
        cands += [os.path.join(base, n) for n in sorted(os.listdir(base)) if n.lower().startswith("game")]
    out, seen = [], set()
    for c in cands:
        if not c or _norm(c) in seen:
            continue
        st = read_stamp(c)
        prog = _program(c, st) if st is not None else None
        if not prog:
            continue
        seen.add(_norm(c))
        out.append({"folder": os.path.abspath(c), "version": st.get("version"), "commit": st.get("commit"),
                    "platform": buildtarget.platform_of(st), "exe_sha256": st.get("exe_sha256"),
                    "mtime": os.path.getmtime(prog)})
    out.sort(key=lambda b: (_vkey(b["version"]), b["mtime"]), reverse=True)
    return out


def detect_old_saves(old_exe=None):
    """Save folders with a save in them that the install page offers to copy: those of the game used until now (an OpenHoD keeps
    its own beside itself), and OpenHoD's in Documents (Documents\\OpenHoD Saves, or an older name): [{path, why, documents, saves}]. One that
    holds only DLC or levels (saves: False) comes last."""
    out, seen = [], set()
    shared = gamepaths.default_content_roots()[0]
    docs = [{"path": p, "why": "in Documents" if os.name == "nt" else "in " + p} for p in gamepaths.default_content_roots()]   # (also the one under its old name)
    for c in (gamepaths.content_candidates(old_exe) if old_exe else []) + docs:
        if _norm(c["path"]) not in seen and (saveplace.saves(c["path"]) or (old_exe and gamepaths.content_has_title(c["path"]))):
            seen.add(_norm(c["path"]))
            out.append({"path": c["path"], "why": c.get("why", ""), "documents": _norm(c["path"]) == _norm(shared), "saves": bool(saveplace.saves(c["path"]))})
    return sorted(out, key=lambda c: not c["saves"])


def documents_used():
    """Whether the folder in Documents holds more than DLC: a new copy that saves there uses that, and nothing is copied over it."""
    return not saveplace.only_dlc(gamepaths.default_content_roots()[0])


def other_saves(exe):
    """The folder in Documents when it holds saves and this copy, which keeps its own elsewhere, has nothing yet: offered to
    be copied. None otherwise."""
    docs, mine = gamepaths.own_folder(exe), gamesettings.effective_save_folder(exe)
    if _norm(docs) == _norm(mine) or not saveplace.only_dlc(mine) or not saveplace.saves(docs):
        return None
    return docs


def _copy_tree(src, dst):
    shutil.copytree(src, dst, dirs_exist_ok=True)


def _check_dest(dest, protected):
    dest = os.path.abspath(dest)
    for p in protected:
        if p and (_inside(dest, p) or _inside(p, dest)):
            raise InstallError("%s is your own game's folder, or holds it: pick a new empty folder for OpenHoD" % p)
    if os.path.isdir(dest) and os.listdir(dest):
        raise InstallError("%s is not empty: pick a new empty folder for OpenHoD" % dest)
    if os.path.isfile(dest):
        raise InstallError("%s is a file" % dest)
    for p in (os.path.join(gamepaths.user_folder(), n) for n in (buildtarget.SAVES, buildtarget.OLD_FOLDER)):
        if _inside(dest, p):   # (whoever deletes that copy later would delete the saves of every other one)
            raise InstallError("%s is the folder for saves: pick another new folder for OpenHoD" % p)
    return dest


def install(build, dest, game_data, update_data=None, dlc_dirs=(), save_location="install", old_saves=None,
            old_exe=None, target=buildtarget.THIS_PC):
    """Make an OpenHoD copy in `dest` (new or empty) from the build folder `build` and the player's own files.
    game_data: the title data folder (has data/stage); update_data: the title update's folder (or None); dlc_dirs: folders
    of DLC package files; save_location: "install" (beside the game) or "documents"; old_saves: a save folder to copy into the new
    one (only read); target: where it goes (a
    buildtarget.targets id; only this PC today). -> {exe, dest, notes}."""
    if not str(build or "").strip():
        raise InstallError("choose the OpenHoD build first: type the folder it is in (it holds %s and openhod.json)" % EXE)
    if not str(game_data or "").strip():
        raise InstallError("choose your game data first: the folder of your own game that holds data\\stage (OpenHoD's is called assets)")
    if not os.path.isabs(str(dest or "").strip()):   # (an empty or half path would mean a folder of these tools)
        raise InstallError("choose the new folder for OpenHoD first, as a full path such as D:\\Games\\OpenHoD")
    if save_location not in SAVE_CHOICES:
        raise InstallError("the save folder is 'install' or 'documents'")
    _check_platform(build, target)
    if not is_build(build):
        raise InstallError("%s is not a fork build (it needs %s and openhod.json)" % (build, EXE))
    if not gamepaths.valid_game_data(game_data):
        raise InstallError("%s is not the game's data folder (it has no data\\stage)" % game_data)
    if update_data and not os.path.isdir(update_data):
        raise InstallError("the title update folder %s is not there" % update_data)
    if update_data and not os.path.isfile(os.path.join(update_data, "default.xexp")):
        raise InstallError("%s is not title update 2: it has no default.xexp" % update_data)
    dlc_dirs = [d for d in (dlc_dirs or []) if d]
    for d in dlc_dirs:
        if not os.path.isdir(d):
            raise InstallError("the DLC folder %s is not there" % d)
    protected = [game_data, update_data, old_exe and os.path.dirname(os.path.abspath(old_exe)), build] + dlc_dirs
    dest = _check_dest(dest, protected)
    if old_saves and _inside(dest, old_saves):
        raise InstallError("%s is in the old save folder (%s), which is copied into the new copy: pick a folder outside it"
                           % (dest, old_saves))
    notes = []
    created = not os.path.isdir(dest)
    try:
        os.makedirs(dest, exist_ok=True)
        for name in os.listdir(build):   # (the program: exe, libraries, stamp, whatever the build holds but no data)
            if name.lower() in KEEP or name.startswith(TRIALS):
                continue
            s = os.path.join(build, name)
            if os.path.isdir(s):
                _copy_tree(s, os.path.join(dest, name))
            else:
                shutil.copy2(s, os.path.join(dest, name))
        _runnable(dest)
        _copy_tree(game_data, os.path.join(dest, "assets"))
        notes.append("game data copied to assets")
        if update_data:
            # Over the game's own files, as the fork's scripts/build.py does it: the program is patched only when default.xexp lies beside
            # default.xex. A folder of its own left the game at its first version (B-fork-title-update-own-folder).
            _copy_tree(update_data, os.path.join(dest, "assets"))
            notes.append("title update copied over the game data")
        if dlc_dirs:
            n = 0
            os.makedirs(os.path.join(dest, "dlc"), exist_ok=True)
            for d in dlc_dirs:
                for name in sorted(os.listdir(d)):
                    s = os.path.join(d, name)
                    if not os.path.isfile(s):
                        continue
                    t = os.path.join(dest, "dlc", officialdlc.own_file_name(s))   # (a renamed DLC gets its own name back)
                    if not os.path.exists(t):
                        shutil.copy2(s, t)
                        n += 1
            notes.append("%d DLC package files copied to dlc" % n)
        notes.append(ship_steam(dest))
        exe = program_in(dest)
        if stamp_tools_dir(dest):
            notes.append("openhod.json names this HoD Tools folder (the game's F6 \"Open HoD Tools\")")
        gamesettings.first_setup(exe)
        gamesettings.write(exe, {"harmony.save_location": save_location})
        try:   # (saves in Documents under the old name: now, not at the first start, so that mods and levels go to the right place)
            notes += newnames.take_over(exe)
        except (OSError, gamesettings.SettingsError) as e:
            notes.append("your saves could not be copied to their new folder yet (%s): the old ones are used" % e)
        if old_saves:
            if not os.path.isdir(old_saves):
                raise InstallError("the old save folder %s is not there" % old_saves)
            new = gamesettings.effective_save_folder(exe)
            if _norm(old_saves) == _norm(new):
                notes.append("your saves in %s are used" % new)
            else:
                try:
                    gamesettings.copy_saves(old_saves, new)
                    notes.append("saves copied to " + new)
                except gamesettings.SettingsError as e:
                    notes.append("saves not copied: %s" % e)
        if dlc_dirs:   # (after the taking over: a folder with DLC in it counts as in use)
            notes += [n for n in [place_dlc(exe)] if n]
        st = read_stamp(build) or {}
        with open(os.path.join(dest, RECORD), "w", encoding="utf-8", newline="\n") as f:
            json.dump({"build": os.path.abspath(build), "version": st.get("version"),
                       "exe_sha256": st.get("exe_sha256"), "installed": time.strftime("%Y-%m-%d %H:%M:%S"),
                       "files": _files(build, KEEP)}, f, indent=1)   # (what an update may take out again: _gone_files)
    except BaseException:
        if created:   # (a half copy of our own new folder: taken away again; the player's files were only read)
            shutil.rmtree(dest, ignore_errors=True)
        else:   # (it was empty: _check_dest)
            for name in os.listdir(dest):
                p = os.path.join(dest, name)
                if os.path.isdir(p):
                    shutil.rmtree(p, ignore_errors=True)
                else:
                    try:
                        os.remove(p)
                    except OSError:
                        pass
        raise
    return {"exe": exe, "dest": dest, "notes": notes}


# ---------------------------------------------------------------- updates
def place_dlc(exe):
    """Unpacks the packages in the copy's dlc folder where the game would at its next start, file for file the same: characters on a DLC's
    template, enemies and levels can be made before the game ran once. What is there already stays. -> words for the player when
    something isn't in place (the game does it at its start), else ''."""
    from hodlib import gamepackages as G
    top, opened, work = os.path.join(os.path.dirname(os.path.abspath(exe)), "dlc"), [], None
    try:
        for name in sorted(os.listdir(top)) if os.path.isdir(top) else []:
            path = os.path.join(top, name)
            if os.path.isfile(path):
                f, size = open(path, "rb"), os.path.getsize(path)
                opened.append((None, f, size))
                opened[-1] = (G.look(f, size, name), f, size)
        packages = [opened[i] for i in G.sort_out([one for one, _, _ in opened])["take"] if opened[i][0]["kind"] == G.DLC]
        saves = gamesettings.effective_save_folder(exe)
        build = G.Build(saves, [])
        build.content, build.work = os.path.join(saves, G.CONTENT), os.path.join(saves, ".openhod-dlc")
        # (the official ones only: the game names another package by its file, and would install it a second time)
        packages = build.packages = [p for p in packages if p[0]["root"] in officialdlc.BY_ROOT and not build._installed(p[0])]
        if not packages:
            return ""
        if not gamesettings.save_folder_named(exe) and _norm(saves) in [_norm(os.path.join(gamepaths.user_folder(), n)) for n in buildtarget.OLD_SAVES]:
            # (the saves there couldn't be taken over yet: that folder is the older game's, and only read)
            raise OSError("its saves have to be copied to their new folder first")
        os.makedirs(saves, exist_ok=True)
        work = build.work
        build.run()
        left = [one["title"] for one, _, _ in packages if not build._installed(one)]
        why = "%s could not be unpacked" % ", ".join(left) if left else ""
    except (ValueError, gamesettings.SettingsError, OSError) as e:   # (ValueError: PackageError, and a damaged list of files)
        why = str(e)
    finally:
        for _, f, _ in opened:
            f.close()
        if work:
            shutil.rmtree(work, ignore_errors=True)
    return "not all of its DLC is in place yet (%s): start OpenHoD once, then it is there" % why if why else ""


def installed_info(exe):
    folder = os.path.dirname(os.path.abspath(exe))
    st = read_stamp(folder)
    if st is None:
        raise InstallError("%s is not an OpenHoD copy (no openhod.json)" % folder)
    return folder, st


def check_update(exe, extra=None, default_places=True):
    """The newest local build for this PC that differs from the installed copy: {installed, newest: {...} or None,
    builds}."""
    folder, st = installed_info(exe)
    mine = st.get("exe_sha256")
    try:
        mine = mine or _sha(program_in(folder))
    except OSError:
        pass
    inst_key = _vkey(st.get("version"))
    try:
        installed_at = time.mktime(time.strptime(_record(folder).get("installed"), "%Y-%m-%d %H:%M:%S"))
    except (TypeError, ValueError, OverflowError):   # (no date, or a damaged record)
        installed_at = 0
    newest = None
    builds = [b for b in find_builds(extra, default_places)
              if _norm(b["folder"]) != _norm(folder) and b["platform"] == buildtarget.host()]
    for b in builds:
        if b["exe_sha256"] == mine:
            continue
        if (_vkey(b["version"]), b["mtime"]) > (inst_key, installed_at if _vkey(b["version"]) == inst_key else 0):
            newest = b
            break
    return {"installed": {"version": st.get("version"), "commit": st.get("commit"), "exe_sha256": mine},
            "newest": newest, "builds": builds}


FILES = "openhod-files.json"   # (write_stamp.py: {"exe_sha256", "files": {name: [size, sha256]}} of a build)
MODULE_RE = re.compile(r"^(?:lib)?harmonyrecomp_\w+\.(dll|so)\Z", re.I)   # (the game's own modules, loaded by name while it runs)


def _build_folder(path):
    """The build in the picked folder: itself, or the one folder in it that is a build (an unzipped download often has a
    folder of its own inside)."""
    path = os.path.abspath(path)
    if read_stamp(path) is None and os.path.isdir(path):
        inner = [os.path.join(path, n) for n in os.listdir(path) if read_stamp(os.path.join(path, n)) is not None]
        if len(inner) == 1:
            return inner[0]
    return path


def _missing(build, stamp, folder):
    """The files of a build that are missing or damaged. By its own list; a build from before there was one: the libraries
    its program needs to start, and the game's modules, that the installed copy in `folder` has and it lacks."""
    exe = program_in(build)
    exe_sha = _sha(exe)
    if stamp.get("exe_sha256") and exe_sha != stamp["exe_sha256"]:
        return [os.path.basename(exe)]
    made = _json_dict(os.path.join(build, FILES))
    rows = made.get("files")
    if made.get("exe_sha256") == exe_sha and isinstance(rows, dict) and rows:
        out = []
        for name, row in sorted(rows.items()):
            p = os.path.join(build, name) if _named(name) else None
            if not (p and isinstance(row, list) and len(row) == 2 and os.path.isfile(p) and
                    os.path.getsize(p) == row[0] and (name == os.path.basename(exe) or _sha(p) == row[1])):
                out.append(str(name))
        return out
    try:
        need = set(modulelib.imports(exe, ""))
    except Exception:  # noqa: BLE001  (its imports can't be read: the hash above is the check)
        need = set()
    had = _record(folder).get("files")
    need |= {n for n in had if isinstance(n, str) and MODULE_RE.match(n)} if isinstance(had, list) else set()
    return sorted(n for n in need if os.path.isfile(os.path.join(folder, n)) and not os.path.isfile(os.path.join(build, n)))


def _same_files(build, folder):
    """Whether every file of the build is in `folder` as it is. Not counted: the stamp (the copy's names this HoD Tools), the
    list of files, Steam's, and .map / .pdb files."""
    names = [n for n in _files(build, KEEP) if n.lower() not in STAMPS + STEAM_FILES + (FILES,) and not n.lower().endswith((".map", ".pdb"))]
    return all(os.path.isfile(os.path.join(folder, n)) and filecmp.cmp(os.path.join(build, n), os.path.join(folder, n), shallow=False)
               for n in names)


def check_build(exe, build):
    """Whether the build in the folder the player picked can update the installed copy: {build, from_version, to_version,
    order}, order "newer", or "unknown" when the two have one version and nothing says which is newer (the page asks).
    InstallError with the reason for one that isn't whole, is the installed one, is older, or is for another system.
    Only reads."""
    folder, st = installed_info(exe)
    build = str(build or "").strip().strip('"').strip()   # (Explorer's "Copy as path" puts quotes around it)
    if not os.path.isabs(build):
        raise InstallError("choose the folder of the newer OpenHoD first (it holds %s and openhod.json)" % EXE)
    build = _build_folder(build)
    _check_platform(build)
    if not is_build(build):
        raise InstallError("%s is not an OpenHoD build: it needs %s and openhod.json. If you downloaded a .zip, unzip it "
                           "first and choose the unzipped folder" % (build, EXE))
    if _inside(folder, build) or _inside(build, folder):
        raise InstallError("that is the folder of the OpenHoD you use now, or a folder in or around it: choose the folder "
                           "of the newer version")
    new = read_stamp(build)
    bad = _missing(build, new, folder)
    if bad:
        raise InstallError("this OpenHoD build is not whole: %s%s missing or damaged. Download and unzip it again. Nothing "
                           "was changed" % (", ".join(bad[:5]) + (" and %d more" % (len(bad) - 5) if len(bad) > 5 else ""),
                                            " is" if len(bad) == 1 else " are"))
    mine, theirs = _vkey(st.get("version")), _vkey(new.get("version"))
    t0, t1 = st.get("commit_time"), new.get("commit_time")
    names = (new.get("version") or "?", st.get("version") or "?")
    if _same_files(build, folder):   # (not by the program alone: builds with one exe and other libraries exist)
        raise InstallError("that is the version you have already (%s)" % names[1])
    if theirs < mine:
        raise InstallError("that OpenHoD is older (%s) than the one you have (%s)" % names)
    order = "newer"
    if theirs == mine:
        if isinstance(t0, int) and isinstance(t1, int) and t1 < t0:
            raise InstallError("that OpenHoD is an older build of the version you have (%s)" % names[1])
        order = "newer" if isinstance(t0, int) and isinstance(t1, int) and t1 > t0 else "unknown"
    need = 2 * sum(os.path.getsize(os.path.join(build, n)) for n in _files(build, KEEP))   # (the new files, and a backup of the old)
    free = shutil.disk_usage(folder).free
    if free < need + (64 << 20):
        raise InstallError("not enough room on the drive of %s: the update needs about %d MB, and %d MB are free" % (
            folder, (need >> 20) + 64, free >> 20))
    return {"build": build, "from_version": st.get("version"), "to_version": new.get("version"), "order": order}


def _record(folder):
    """The Mod Loader's own record beside the exe (RECORD), {} when there is none or it is damaged."""
    return _json_dict(os.path.join(folder, RECORD))


def _json_dict(path):
    try:
        with open(path, encoding="utf-8") as f:
            v = json.load(f)
    except (OSError, ValueError, RecursionError):
        return {}
    return v if isinstance(v, dict) else {}


def _write_json(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, indent=1)
    os.replace(tmp, path)


def _files(folder, skip=()):
    """The files below `folder` as paths with /, without the top-level names in `skip` (lower case) and TRIALS."""
    out = []
    for base, dirs, names in os.walk(folder):
        rel = os.path.relpath(base, folder)
        if rel == ".":
            dirs[:] = [d for d in dirs if d.lower() not in skip]
            names = [n for n in names if n.lower() not in skip and not n.startswith(TRIALS)]
        out += [n if rel == "." else rel.replace(os.sep, "/") + "/" + n for n in names]
    return sorted(out)


def _named(rel):
    """Whether a name from a record or manifest stays in its folder (by the name alone: a folder in it may be a link)."""
    return isinstance(rel, str) and bool(rel) and not re.search(r'[:\\\0]', rel) and \
        all(p not in ("", ".", "..") for p in rel.split("/"))


def _at(folder, rel):
    """The path of a file named in a record or manifest; InstallError for one that leaves the folder."""
    if not _named(rel):
        raise InstallError("a damaged record names a file outside the folder: %s" % rel)
    return os.path.join(folder, *rel.split("/"))


def _put(src, dst):
    """src over dst, whole or not at all (a copy beside it, then the swap); a read-only file is no obstacle."""
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    tmp = dst + ".hodnew"
    try:
        if os.path.exists(tmp):
            os.chmod(tmp, 0o666)
        shutil.copy2(src, tmp)
        os.chmod(tmp, os.stat(tmp).st_mode | 0o200)
        if os.path.exists(dst):
            os.chmod(dst, os.stat(dst).st_mode | 0o200)
        os.replace(tmp, dst)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def _drop(path):
    if os.path.lexists(path):
        os.chmod(path, os.stat(path).st_mode | 0o200)
        os.remove(path)


def _late(rel):
    """Sort key: the exe, then the stamp, after every other file (a copy cut off in the middle keeps the stamp it had)."""
    return (2 if rel.lower() in STAMPS else 1 if buildtarget.is_program(rel) else 0, rel)


def _gone_files(folder, new, skip):
    """The files the previous build put into the copy that the new one (`new`: its files) lacks. Only those: what is not
    known to come from a build is the player's and stays. From the record's list; a copy without one: the files that are
    the same, byte for byte, in the build folder it came from. An old stamp goes when the new one has the other name."""
    rec, have = _record(folder), {n.lower() for n in new}
    names = rec.get("files")
    if isinstance(names, list):
        names = [n for n in names if _named(n)]   # (a damaged record: never a file outside the copy)
    else:
        src = rec.get("build")
        names = [n for n in (_files(src, skip) if isinstance(src, str) and os.path.isdir(src) and
                             _norm(src) != _norm(folder) else [])
                 if n.lower() not in have and os.path.isfile(_at(folder, n)) and
                 filecmp.cmp(os.path.join(src, n), _at(folder, n), shallow=False)]
    names = names + [n for n in STAMPS if n not in [x.lower() for x in names]]
    if EXE.lower() in have:   # (the program under its old name, also in a copy whose record doesn't list it)
        names += [n for n in (gamepaths.EXE_NAMES[1], "harmonyrecomp.map") if n not in names]
    return sorted({n for n in names if n.lower() not in have and n.lower() not in STEAM_FILES and
                   n.split("/")[0].lower() not in skip and os.path.isfile(_at(folder, n))}, key=_late)


def _saves_top(exe, folder):
    """The top-level name of the save folder when it is inside the install folder under a name KEEP lacks (else [])."""
    try:
        sv = gamesettings.effective_save_folder(exe)
    except (OSError, gamesettings.SettingsError):
        return []
    if _inside(sv, folder) and _norm(sv) != _norm(folder):
        return [os.path.relpath(os.path.abspath(sv), folder).split(os.sep)[0]]
    return []


def apply_update(exe, build):
    """Put `build`'s program files over the installed copy, file by file. The files replaced, and the previous build's
    files the new one lacks, are first copied to update_backups/<stamp>; any failure puts them back. Nothing else in the
    folder is touched: saves, the player's own files and folders, HoD Tools beside the exe. The game must be closed (the
    caller checks). -> {backup, ...}."""
    folder, st = installed_info(exe)
    _check_platform(build)
    if not is_build(build):
        raise InstallError("%s is not a fork build" % build)
    if _inside(folder, build) or _inside(build, folder):
        raise InstallError("the build and the installed copy are the same place or hold each other")
    try:   # (the new build may keep saves elsewhere when the settings file says nothing: say where they are)
        gamesettings.keep_save_place(exe)
    except (OSError, gamesettings.SettingsError) as e:
        raise InstallError("the game's settings file could not be written, so the update would lose sight of your saves (%s). Nothing "
                           "was changed" % e) from e
    was = gamesettings.effective_save_folder(exe)
    skip = KEEP | {k.lower() for k in _saves_top(exe, folder)}
    new = _files(build, skip)
    gone = _gone_files(folder, new, skip)
    replaced = [n for n in new if os.path.isfile(_at(folder, n))]
    for n in new:   # (a folder of the player's with a program file's name, or a file where the build has a folder)
        p = _at(folder, n)
        up = os.path.dirname(p)
        while not os.path.lexists(up):
            up = os.path.dirname(up)
        if os.path.isdir(p) or not os.path.isdir(up):
            raise InstallError("%s is in the way of the update: move it out of the folder first" % (p if os.path.isdir(p) else up))
    root = os.path.join(folder, BACKUPS)
    stamp = base = time.strftime("%Y%m%d-%H%M%S")
    n = 2
    while os.path.exists(os.path.join(root, stamp)):
        stamp, n = "%s-%d" % (base, n), n + 1
    bdir = os.path.join(root, stamp)
    old_list = _record(folder).get("files")
    manifest = {"format": 2, "stamp": stamp, "seq": max([b["seq"] for b in _backups(folder)] or [0]) + 1,
                "from_version": st.get("version"), "to_version": (read_stamp(build) or {}).get("version"),
                "build": os.path.abspath(build), "replaced": replaced, "removed": gone,
                "added": sorted(set(new) - set(replaced)), "files": old_list if isinstance(old_list, list) else None}
    try:
        os.makedirs(os.path.join(bdir, "files"))
        for name in replaced + gone:   # (everything that is replaced or goes away is kept first)
            _put(_at(folder, name), os.path.join(bdir, "files", name))
        manifest["sizes"] = {n: os.path.getsize(os.path.join(bdir, "files", n)) for n in replaced + gone}
        _write_json(os.path.join(bdir, "manifest.json"), manifest)   # (last: a backup without it changed nothing)
    except BaseException:
        shutil.rmtree(bdir, ignore_errors=True)
        raise
    laststart.begin(exe)   # (the last start was this build's: hodlib/laststart.py)
    try:
        for name in sorted(new, key=_late):
            _put(os.path.join(build, name), _at(folder, name))
        for name in gone:
            _drop(_at(folder, name))
        _runnable(folder)
    except BaseException as e:
        bad = _restore(folder, bdir, manifest)
        if bad:   # (the backup stays: Roll back finishes it)
            raise InstallError("the update stopped (%s) and these files could not be put back: %s. Close every program that "
                               "uses the folder, then choose Roll back" % (e, "; ".join(bad[:5]))) from e
        shutil.rmtree(bdir, ignore_errors=True)   # (nothing was changed after all: no backup to list)
        raise
    try:   # (the Steam files the new build may lack)
        manifest["steam"] = ship_steam(folder)
    except OSError as e:
        manifest["steam"] = "the Steam files could not be placed (%s)" % e
    stamp_tools_dir(folder)   # (the build's own openhod.json came over the copy's: named again)
    rec = _record(folder)
    rec.update(build=os.path.abspath(build), version=manifest["to_version"], files=new,
               exe_sha256=(read_stamp(folder) or {}).get("exe_sha256"), installed=time.strftime("%Y-%m-%d %H:%M:%S"),
               updated_from=manifest["from_version"])
    try:
        _write_json(os.path.join(folder, RECORD), rec)
    except OSError as e:   # (the update itself is done)
        manifest["note"] = "%s could not be written (%s)" % (RECORD, e)
    try:   # (the settings and saves of a build from before it was called OpenHoD)
        now = gamesettings.effective_save_folder(program_in(folder))
        if _norm(now) != _norm(was) and saveplace.has_title(was):
            # (another copy of OpenHoD has begun the new folder already: this one goes on with the saves it had)
            gamesettings.write_save_folder(program_in(folder), was)
            manifest["note"] = "this OpenHoD goes on with its saves in %s: those in %s are another copy's. To use them, choose Documents in Game settings" % (was, now)
        manifest["taken"] = newnames.take_over(program_in(folder))
    except (OSError, gamesettings.SettingsError) as e:   # (they are used under their old names, and the game tries again)
        done = os.path.isfile(os.path.join(folder, buildtarget.CONFIG))
        manifest["note"] = "your %s could not be copied to %s yet (%s): the old ones are used" % (
            "saves" if done else "settings and saves", "their new folder" if done else "their new names", e)
    _prune(folder)
    manifest["backup"] = bdir
    manifest["exe"] = program_in(folder)
    return manifest


def _names(manifest, key):
    v = manifest.get(key)
    return [n for n in v if isinstance(n, str)] if isinstance(v, list) else []


def _restore(folder, bdir, manifest):
    """Put a backup's files back -> [what could not be]. The backup is checked first (InstallError when a file of it is
    missing: nothing is changed then). Each file is swapped in whole, one that can't be is passed over, and only when all
    are back do the files the update added go. A removed file that is there again is left as it is."""
    kept = os.path.join(bdir, "files")
    replaced, removed, added = (_names(manifest, k) for k in ("replaced", "removed", "added"))
    lack = [n for n in replaced + removed if not os.path.exists(_at(kept, n))]
    sizes = manifest.get("sizes") if isinstance(manifest.get("sizes"), dict) else {}
    lack += [n for n in replaced + removed if n not in lack and n in sizes and os.path.getsize(_at(kept, n)) != sizes[n]]
    if lack:
        raise InstallError("the backup %s is not complete (%s): it can't be put back" % (bdir, ", ".join(lack[:5])))
    if manifest.get("format") != 2:   # (a backup of tools up to 0.10.1's time: top-level names, folders whole)
        def spread(names):
            return [n + "/" + f for n in names if os.path.isdir(_at(kept, n)) for f in _files(_at(kept, n))] + \
                [n for n in names if os.path.isfile(_at(kept, n))]
        replaced, removed = spread(replaced), spread(removed)
        added = [n for n in added if os.path.isfile(_at(folder, n))]   # (an added folder stays: what is the player's in it isn't known)
    # (never over the saves or other files of the player's, whatever a manifest says: only a removed file that is gone comes back)
    own = KEEP | {k.lower() for k in _saves_top(program_in(folder), folder)}
    replaced, added = ([n for n in names if n.split("/")[0].lower() not in own] for names in (replaced, added))
    bad = []
    for name in sorted(replaced + removed, key=_late):
        s, t = _at(kept, name), _at(folder, name)
        try:
            if os.path.isfile(t) and (name in removed or filecmp.cmp(s, t, shallow=False)):
                continue
            _put(s, t)
        except OSError as e:
            bad.append("%s (%s)" % (name, e.strerror or e))
    if bad:
        return bad
    for name in sorted(added, key=_late):
        try:
            p = _at(folder, name)
            _drop(p)
            while os.path.dirname(p) != folder:   # (a folder the update made, empty now)
                p = os.path.dirname(p)
                os.rmdir(p)
        except OSError as e:
            if os.path.isfile(_at(folder, name)):
                bad.append("%s (%s)" % (name, e.strerror or e))
    return bad


def _rescue(folder, bdir, manifest):
    """Tools up to 0.10.1's time moved everything a new build lacked into the backup, the player's saves and folders too,
    so such a backup can hold the only copy. Before it goes, each of its "removed" files that is not in the copy as it
    was is copied to RESCUED/<stamp> -> that folder, or None when there was none. Raises OSError: the backup then stays."""
    if manifest.get("format") == 2:   # (only files of the build itself)
        return None
    out, kept = None, os.path.join(bdir, "files")
    for top in _names(manifest, "removed"):
        src = _at(kept, top)
        for name in [top + "/" + f for f in _files(src)] if os.path.isdir(src) else [top] if os.path.isfile(src) else []:
            s, t = _at(kept, name), _at(folder, name)
            if not (os.path.isfile(t) and filecmp.cmp(s, t, shallow=False)):
                out = os.path.join(folder, RESCUED, os.path.basename(bdir))
                _put(s, _at(out, name))
    return out


def _discard(bdir):
    """Delete a backup, its manifest first: one cut off here is no backup any more (_prune takes the rest)."""
    try:
        os.remove(os.path.join(bdir, "manifest.json"))
    except FileNotFoundError:
        pass
    shutil.rmtree(bdir, ignore_errors=True)


def _backups(folder):
    """The copy's update backups, newest first: [{stamp, seq, manifest}]. By the number each got (a clock set back
    doesn't change the order), older ones without a number by their time."""
    root, out = os.path.join(folder, BACKUPS), []
    for n in os.listdir(root) if os.path.isdir(root) else []:
        m = _json_dict(os.path.join(root, n, "manifest.json"))
        if m:
            seq = m.get("seq")
            out.append({"stamp": n, "manifest": m, "seq": seq if isinstance(seq, int) and not isinstance(seq, bool) else 0})
    return sorted(out, key=lambda b: (b["seq"], b["stamp"]), reverse=True)


def list_backups(exe):
    """(No stamp is asked for: a copy that lost it in an update that was cut off has its backups still.)"""
    return [{"stamp": b["stamp"], "from_version": b["manifest"].get("from_version"),
             "to_version": b["manifest"].get("to_version")} for b in _backups(os.path.dirname(os.path.abspath(exe)))]


def rollback(exe, stamp=None):
    """Put the program files of the newest (or the named) update backup back; the backup is then used up."""
    folder = os.path.dirname(os.path.abspath(exe))
    backs = _backups(folder)
    if not backs:
        raise InstallError("there is no update backup to go back to")
    if stamp is None:
        stamp = backs[0]["stamp"]
    if stamp != backs[0]["stamp"]:
        raise InstallError("only the newest backup can be rolled back to (the later ones first)")
    bdir, manifest = os.path.join(folder, BACKUPS, stamp), backs[0]["manifest"]
    laststart.begin(exe)
    was = newnames.before_going_back(program_in(folder))
    bad = _restore(folder, bdir, manifest)
    if bad:
        raise InstallError("these files could not be put back: %s. Close every program that uses the folder, then choose "
                           "Roll back again (the backup is kept)" % "; ".join(bad[:5]))
    exe = program_in(folder)
    try:
        newnames.go_back(exe, was)
        went = ""
    except (OSError, gamesettings.SettingsError) as e:
        went = "your settings could not be put under their old name (%s): %s has them" % (e, was["config"])
    stamp_tools_dir(folder)   # (the backed-up openhod.json may be older than tools_dir)
    rec = _record(folder)
    if rec:
        rec.update(version=manifest.get("from_version"), exe_sha256=(read_stamp(folder) or {}).get("exe_sha256"),
                   rolled_back=time.strftime("%Y-%m-%d %H:%M:%S"))
        rec.pop("files", None)
        if isinstance(manifest.get("files"), list):
            rec["files"] = manifest["files"]
        try:
            _write_json(os.path.join(folder, RECORD), rec)
        except OSError:
            pass
    out = {"restored": stamp, "version": manifest.get("from_version"), "exe": exe}
    if went:
        out["note"] = went
    try:
        kept = _rescue(folder, bdir, manifest)
        _discard(bdir)
    except OSError as e:   # (the program files are back; what is left of the backup stays)
        out["note"] = "the backup %s could not be cleared (%s)" % (bdir, e)
        return out
    if kept:
        out["note"] = ("the update had taken out files of yours that are in the folder again in a newer version: the older "
                       "ones, saves too, are kept in %s" % kept)
    return out


def _prune(folder):
    """Keep the newest KEEP_BACKUPS backups. One without a manifest was cut off before anything was changed: it goes."""
    root = os.path.join(folder, BACKUPS)
    for b in _backups(folder)[KEEP_BACKUPS:]:
        try:
            _rescue(folder, os.path.join(root, b["stamp"]), b["manifest"])
            _discard(os.path.join(root, b["stamp"]))
        except (OSError, InstallError):   # (kept: tried again at the next update)
            pass
    for n in os.listdir(root):
        if not os.path.exists(os.path.join(root, n, "manifest.json")):
            shutil.rmtree(os.path.join(root, n), ignore_errors=True)
