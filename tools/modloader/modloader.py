"""HoD Mod Loader: install mods into Harmony of Despair as DLC content packages. It is meant for every kind of
DLC package; for now it takes chapters made with the level editor (.hodchapter).

  python modloader.py [--port 8780] [--no-browser]

Opens a page in the browser. The tool can live anywhere: its settings and the mod files dropped on it are kept in
loader_data/ next to this script. On first run it asks where the game's exe is and works out the content folder
(where DLC packages and saves live) from it.

Slots are chapter numbers. The chapter list holds 32 stages in all; chapters 1-6 are the base game and 7-11 the
official map DLC, so those slots are taken, and chapter 32 and package 31 are the level editor's (its Play). Package
numbers run 1-99 (the game's limit); a package above 63 cannot show its own name, and online play sees up to 31. A chapter
mod is installed as content package HoDMod_NN (the loader picks a free package number) whose stage shows as the
chosen chapter; the level editor's Install uses the same code (tools/editor/server.py install_level).
"""
import argparse
import glob
import hashlib
import http.server
import json
import os
import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import urllib.parse
import uuid
import webbrowser
import zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))
for _stream in (sys.stdout, sys.stderr):   # (a console or log file in cp1252: a Steam name in CJK must not raise)
    try:
        _stream.reconfigure(errors="replace")
    except (AttributeError, ValueError):   # (no console: pythonw; or a stream that can't change)
        pass
for cand in (ROOT, os.path.dirname(ROOT)):          # hodlib next to this script or one folder up
    if os.path.isdir(os.path.join(cand, "hodlib")):
        sys.path.insert(0, cand)
        break
from hodlib import modview  # noqa: E402
from hodlib import charviewer  # noqa: E402  (the Character Viewer page, /characters)
from hodlib import artbrowse  # noqa: E402  (the Art & Sounds page, /artbrowser)
from hodlib import romtiles  # noqa: E402  (tiles from the player's own ROMs: a chapter that needs one)
from charhost import charbuild  # noqa: E402  (Build a character: a host character from parts, /charbuild)
from hodlib import aotcache  # noqa: E402
from hodlib import apprun, chapterpack, chaptermusic, customenemies, dlcdiag, gamepaths, hodmod, identity, modpackage, musicpack, procs, savemusic, txrc, version, xact  # noqa: E402
from hodlib.stage import StageDef  # noqa: E402
from hodlib import survivalarena  # noqa: E402
from hodlib import titlepack  # noqa: E402  (the titles of chapters in packages 64-99: HoDTitles_NN)
from hodlib import kinds  # noqa: E402  (engine kinds: spec v0.28)
from hodlib import levelrefs  # noqa: E402  (game mods folded into another: folded_id)
from hodlib import bossrules  # noqa: E402  (the boss_rules kind's rows from the installed chapters)
from hodlib import enemypaths  # noqa: E402  (the enemy_paths kind's patrol paths from the installed chapters)
from hodlib import roster  # noqa: E402  (the character roster's roster.txt: CHARACTER_ROSTER_DESIGN §7)
from hodlib import savebackups  # noqa: E402  (save backups before every start; Play's put-back of the save)
from modloader import hodmods, modlist, readiness  # noqa: E402  (game mods, .hodmod; mod lists, .hodlist; who can't
#                                                                 use a list's game mods)
from modloader import steamapi, steamtunnel  # noqa: E402  (online co-op over Steam's relays)
from modloader import netem  # noqa: E402  (tests only: fake network conditions and a Steam room on this PC alone)
from modloader import conflicts, profiles  # noqa: E402  (the conflict view of the game mods that are on; mod profiles)
from modloader import modupdates  # noqa: E402  (Check for updates: mods that say where they are published)
from modloader import proxylog  # noqa: E402  (the live log view: the HoD proxy's last 5 starts' logs)
from modloader import overlaystyle  # noqa: E402  (Settings > Overlay text: HOD_OVERLAY_STYLE)
from modloader import instances  # noqa: E402  (Play's Start Instance 2-6: several instances on one PC)

DATA = os.path.join(ROOT, "loader_data")
STATIC = os.path.join(ROOT, "static")
TITLE_ID = "58410A7A"
MAX_STAGES = 32          # the chapter-select screen holds 32 stages in all (and the save's record arrays hold chapters 1-32)
TOP_CHAPTER = 99         # the top chapter NUMBER: 33-99 need the HoD proxy's "chapters" feature (it keeps their records
# beside the save, single player only: docs/research/DLC_99_AND_HODPATCH.md §11). The stage COUNT stays MAX_STAGES.
LIST_STAGES = 99         # the stage count with the HoD proxy's "stage-list-99" (Select a Chapter's object grown, §7.2)


def max_stages():
    """How many stages the chapter list may hold: 99 with a HoD proxy that has stage-list-99, else 32."""
    return LIST_STAGES if HODMODS.stagelist_ready() else MAX_STAGES


def list_stages(pkgs):
    """The stages in the game's chapter list: the base game's and every installed package's."""
    return BASE_CHAPTERS + sum(len(p.get("stages") or []) for p in pkgs)


def top_chapter():
    """The highest chapter number a mod may be installed as: 99 with a HoD proxy that has the chapters feature, else
    32."""
    return TOP_CHAPTER if HODMODS.chapters_ready() else MAX_STAGES


def high_chapters(pkgs):
    """The installed chapters above 32, sorted (the HoD proxy's "chapters" feature keeps their records; no online)."""
    return sorted({s["chapter"] for p in pkgs for s in p.get("stages") or []
                   if isinstance(s.get("chapter"), int) and s["chapter"] > MAX_STAGES})


def online_chapters_check():
    """Online play keeps to chapters 1-32 (the lobby's code reads past its 32 slots for a higher one, §11.2 D):
    refused while any chapter above 32 is installed."""
    cfg = config()
    if not (cfg.get("exe") and cfg.get("content_root")):
        return
    high = high_chapters(packages(cfg))
    if high:
        raise RuntimeError("online play keeps to chapters 1-32: chapter%s %s %s installed above 32 (single player "
                           "only); move %s to a chapter of 12-31 or uninstall %s first" % (
                               "s" if len(high) > 1 else "", ", ".join(map(str, high)), "are" if len(high) > 1 else "is",
                               "them" if len(high) > 1 else "it", "them" if len(high) > 1 else "it"))


STAGELIST_KEEP = "stagelist.keep"   # (hodmods\stagelist.keep next to the game: the HoD proxy applies stage-list-99
#                                     whenever it is there, with or without HOD_FEATURES; hodproxy.cpp stagelist_wanted)


def stagelist_keep(cfg):
    """hodmods\\stagelist.keep next to the game while the installed packages list more than 32 stages, gone otherwise
    (CHAPTERS99_REVIEW_1208 F3): a start from Steam, the exe or another launcher sets no HOD_FEATURES, and without the
    grown screen Select a Chapter would write past its object. Any .keep file also keeps the proxy placed
    (enemyproxy.py). Best effort: True when the file is wanted."""
    from hodlib import enemyproxy
    try:
        exe = gamepaths.game_exe(cfg.get("exe"))
        if not exe or not cfg.get("content_root"):
            return False
        want = list_stages(packages(cfg)) > MAX_STAGES
        keep = os.path.join(os.path.dirname(exe), enemyproxy.FOLDER, STAGELIST_KEEP)
        if want and not os.path.exists(keep):
            os.makedirs(os.path.dirname(keep), exist_ok=True)
            with open(keep, "w") as fh:
                fh.write("More than 32 stages are installed: the HoD proxy grows Select a Chapter to 99 entries at "
                         "every start of the game, also one from Steam or the game's exe.\n")
        elif not want and os.path.exists(keep):
            os.remove(keep)
        return want
    except (OSError, TypeError, ValueError):
        return False


def titles_sync(cfg):
    """The titles package right (hodlib/titlepack.py, F4): a text id names one of 64 banks, so a chapter installed in
    package 64-99 would show another chapter's title in Select a Chapter; the Mod Loader's HoDTitles_NN (NN below 64)
    holds those titles and their stage and music ids point into it. Gone again with no package of 64-99. Best effort:
    -> [note] (why the titles of 64-99 can't show), never a refusal."""
    mk, hd = marketplace(cfg), headers_dir(cfg)
    if not cfg.get("content_root") or not os.path.isdir(mk):
        return []
    try:
        if not titlepack.high_packages(mk) and not titlepack.installed(mk):
            return []
        pk = packages(cfg)
        used = {p["package"] for p in pk}
        names = {s["stage"].lower() for p in pk for s in p["stages"]}
        free_low = [n for n in range(chapterpack.NAMED_PACKAGES, 0, -1) if n not in used and n not in OFFICIAL_PACKAGES
                    and n != chapterpack.EDITOR_PACKAGE and ("stage%02d_00" % n) not in names]
        from hodlib import build_package
        try:
            template = build_package.header_template(hd)
        except ValueError as e:
            template = None
            if not titlepack.installed(mk):
                return ["the chapters in packages 64-99 show another chapter's title in Select a Chapter (%s)" % e]
        r = titlepack.sync(mk, hd, free_low, template)
    except (titlepack.TitlesError, OSError, ValueError, struct.error) as e:
        return ["the titles of the chapters in packages 64-99 could not be put right (%s): they show another "
                "chapter's title in Select a Chapter" % e]
    return [r["note"]] if r["note"] else []


def netplay_on(exe):
    """Whether the game's own online play is on (netplay_enabled = true in the harmonyrecomp.toml next to its exe):
    Wrexxial's F6 > Online lobbies are then reachable from a normal Start (CHAPTERS99_REVIEW_1208 F2)."""
    path = gamepaths.game_config_path(exe)
    try:
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            raw = instances.toml_values(f.read()).get("netplay_enabled", "")
    except (OSError, TypeError):
        return False
    return raw.split("#", 1)[0].strip().strip('"').strip("'").lower() == "true"


def netplay_chapters_check(cfg, high):
    """A normal Start with the game's own online play on keeps to chapters 1-32, as the Online panel does
    (online_chapters_check): the HoD proxy already keeps 33-99 out of every lobby list, this says why up front."""
    if high and netplay_on(cfg.get("exe")):
        raise chapterpack.PackError(
            "the game was not started: online play is on in the game's settings (netplay_enabled in "
            "harmonyrecomp.toml), and online play keeps to chapters 1-32: chapter%s %s %s installed above 32 (single "
            "player only); turn online play off, or move %s to a chapter of 12-31 or uninstall %s first" % (
                "s" if len(high) > 1 else "", ", ".join(map(str, high)), "are" if len(high) > 1 else "is",
                "them" if len(high) > 1 else "it", "them" if len(high) > 1 else "it"))


BASE_CHAPTERS = 6        # built into the game
RESERVED = 11            # base game + official map DLC chapters
# Package numbers of the official DLC (maps, characters, music): kept free even when that DLC is not installed.
OFFICIAL_PACKAGES = set(gamepaths.OFFICIAL_NAMES)   # 1-4, 7, 11-16, 28, 29: kept for the official DLC, owned or not
MAX_PACKAGES = chapterpack.MAX_PACKAGE   # content package numbers 1-99 (the game's DLC, editor levels and mods share them)
CHARACTER_PACKS, MUSIC_PACKS = {11, 12, 13, 14, 15, 16}, {28, 29}
class _Lock:
    """One change at a time (installs, saves, the mod list), also across processes: the level editor's Install runs
    this module in its own server, so a lock file in loader_data/ is held (Windows byte-range lock) besides the
    thread lock."""

    def __init__(self):
        self._t = threading.RLock()
        self._f = None
        self._depth = 0

    def __enter__(self):
        if not self._t.acquire(timeout=90):
            raise chapterpack.PackError("the mod loader is busy with another change: try again")
        try:
            if self._depth == 0:
                import msvcrt
                os.makedirs(DATA, exist_ok=True)
                f = open(os.path.join(DATA, ".lock"), "a+")
                end = time.time() + 60
                while True:
                    try:
                        f.seek(0)
                        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                        break
                    except OSError:
                        if time.time() > end:
                            f.close()
                            raise chapterpack.PackError("the mod loader is busy with another change: try again")
                        time.sleep(0.1)
                self._f = f
            self._depth += 1
        except BaseException:
            self._t.release()
            raise
        return self

    def __exit__(self, *exc):
        try:
            self._depth -= 1
            if self._depth == 0 and self._f:
                import msvcrt
                f, self._f = self._f, None
                try:
                    f.seek(0)
                    msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
                finally:
                    f.close()
        finally:
            self._t.release()
        return False


LOCK = _Lock()
DIALOG_LOCK = threading.Lock()


# ---------------------------------------------------------------- settings and the mod list
def _load(name, default):
    try:
        with open(os.path.join(DATA, name), encoding="utf-8") as f:
            v = json.load(f)
    except (OSError, ValueError):
        return default
    if not isinstance(v, type(default)):
        return default
    if name in ("mods.json", "music.json"):   # (entries the loader can use)
        v = [e for e in v if isinstance(e, dict) and isinstance(e.get("id"), str) and isinstance(e.get("path"), str)]
    return v


def _store(name, obj):
    os.makedirs(DATA, exist_ok=True)
    tmp = os.path.join(DATA, name + ".%s.tmp" % uuid.uuid4().hex[:6])
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(obj, f, indent=1, ensure_ascii=False)
        chapterpack.retry(os.replace, tmp, os.path.join(DATA, name))
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def config():
    """The game's exe and content folder: chosen in setup, else found by itself (tools next to the game's exe, or
    HarmonyRecomp's default folders)."""
    cfg = _load("config.json", {})
    if cfg.get("exe") and cfg.get("content_root"):
        return cfg
    found = gamepaths.detect()
    if found["exe"] and found["content_root"]:
        return {"exe": found["exe"], "content_root": found["content_root"], "auto": True}
    return cfg


def marketplace(cfg):
    return os.path.join(cfg["content_root"], "0000000000000000", TITLE_ID, "00000002")


def headers_dir(cfg):
    return os.path.join(cfg["content_root"], "0000000000000000", TITLE_ID, "Headers", "00000002")


# ---------------------------------------------------------------- finding the game's folders (hodlib.gamepaths)
documents_folder = gamepaths.documents_folder
launch_values = gamepaths.launch_values
content_candidates = gamepaths.content_candidates


# ---------------------------------------------------------------- what is installed
def _title(folder, pkg):
    for lang in ("en", "ja"):
        p = os.path.join(folder, "data", "text", "textres%02d_%s.txrc" % (pkg, lang))
        if os.path.exists(p):
            try:
                return txrc.read_group(open(p, "rb").read(), 0, 12, 1)[0].replace("\n", " ")
            except (ValueError, IndexError, struct.error):
                pass
    return ""


def packages(cfg):
    """Every content package: [{folder, name, package, kind, stages: [{stage, chapter}], title, mod}]."""
    out = []
    mk = marketplace(cfg)
    for name in sorted(os.listdir(mk)) if os.path.isdir(mk) else []:
        folder = os.path.join(mk, name)
        if not os.path.isdir(folder) or name.endswith(".old") or name.startswith("hodmod_"):
            continue
        dats = glob.glob(os.path.join(glob.escape(folder), "000info", "package*.dat"))
        if not dats:
            continue
        try:
            num = name[len(chapterpack.MOD_PREFIX):]
            mnum = name[len(musicpack.PREFIX):]
            gnum = name[len(modpackage.PREFIX):]
            pkg = int(num) if name.startswith(chapterpack.MOD_PREFIX) and num.isdigit() else \
                int(mnum) if name.startswith(musicpack.PREFIX) and mnum.isdigit() else \
                int(gnum) if modpackage.FOLDER_RE.match(name) else \
                int(name[len(titlepack.PREFIX):]) if titlepack.FOLDER_RE.match(name) else \
                int(os.path.basename(dats[0])[7:9])
        except ValueError:
            continue
        stages = []
        d = os.path.join(folder, "data", "stage", "stage%02d_def.dat" % pkg)
        if os.path.exists(d):
            try:
                stages = [{"stage": s.stage, "chapter": s.chapter, "music": [c for c in (s.bgm, s.bgm_boss, s.bgm_extra) if c]}
                          for s in StageDef.parse_all(open(d, "rb").read())]
            except (OSError, struct.error):
                stages = []
        kind = "mod" if name.startswith(chapterpack.MOD_PREFIX) else "editor" if name.startswith("HoDEditor") else \
            "music" if name.startswith(musicpack.PREFIX) else "hodmod" if modpackage.FOLDER_RE.match(name) else \
            "titles" if titlepack.FOLDER_RE.match(name) else "official"
        if kind == "titles":   # (the Mod Loader's own text package: no stage, never a chapter, F4)
            stages = []
        mod = None
        if kind in ("mod", "music", "hodmod", "titles"):
            mod = _load_abs(os.path.join(folder, "mod.json"))
        title = (mod or {}).get("title") or _title(folder, pkg) or gamepaths.package_name(name, pkg).replace(".pkg", "").replace("_", " ")
        out.append({"folder": folder, "name": name, "package": pkg, "kind": kind, "stages": stages,
                    "title": title.replace("\n", " "), "mod": mod})
    seen = set()
    for p in out:   # (one list entry installed twice, after a move that could not take out its old number)
        lid = (p["mod"] or {}).get("loader_id")
        if lid and lid in seen:
            p["mod"] = dict(p["mod"], loader_id=None)
        elif lid:
            seen.add(lid)
    return out


_CUES = {}


def _bank_cues(path):
    try:
        st = os.stat(path)
    except OSError:
        return set()
    key = (path, st.st_mtime, st.st_size)
    if key not in _CUES:
        try:
            _CUES[key] = {c.name for c in xact.read_soundbank(open(path, "rb").read()).cues}
        except Exception:  # noqa: BLE001  (a bank this reader does not understand: its file name)
            _CUES[key] = {os.path.splitext(os.path.basename(path))[0]}
    return _CUES[key]


def own_cues(folder):
    """The music cues of an installed package's own sound banks (not the custom enemies' voice banks, which are
    copied from the player's DLC and are not part of a pack made from it)."""
    sound_dir = os.path.join(folder, "data", "sound")
    skip = customenemies.has_recipe(folder)
    out = set()
    for f in glob.glob(os.path.join(glob.escape(sound_dir), "*.xsb")):
        if not (skip and customenemies.generated("data/sound/" + os.path.basename(f))):
            out |= _bank_cues(f)
    return out


def folder_cues(sound_dir):
    out = set()
    for f in glob.glob(os.path.join(glob.escape(sound_dir), "*.xsb")):
        out |= _bank_cues(f)
    return out


def game_data_dir(cfg):
    """The game's own data folder (base game music), or None when it cannot be found."""
    cands = gamepaths.game_data_candidates(cfg.get("exe") or None)
    if cfg.get("content_root"):
        cands.append(os.path.join(os.path.dirname(os.path.abspath(cfg["content_root"])), "game-data"))
    return next((c for c in cands if os.path.isdir(os.path.join(c, "data", "sound"))), None)


def _load_abs(path):
    try:
        with open(path, encoding="utf-8") as f:
            v = json.load(f)
    except (OSError, ValueError):
        return None
    return v if isinstance(v, dict) else None


# Game mods (.hodmod): the tools' own in mods/ next to this script, the ones added here in loader_data/hodmods/.
artbrowse.configure(DATA, [os.path.join(DATA, "hodmods")])   # (its source list and the mods added here)
HODMODS = hodmods.Mods(os.path.join(ROOT, "mods"), DATA, _load, _store, game_data_dir,
                       lambda cfg: marketplace(cfg) if cfg.get("content_root") else None, lambda cfg: save_folders(cfg))
PROFILES = profiles.Profiles(_load, _store)   # (mod profiles: loader_data/profiles.json, with the loader's other data)


def game_running():
    exe = gamepaths.game_exe(config().get("exe"))   # (Dojutsu's launcher stands for the game next to it)
    try:
        if exe:   # (the game of the install written to, by full path: another install's game does not count)
            return procs.exe_running(exe)
        return procs.running({"harmonyrecomp.exe"})
    except OSError:
        return False


# ---------------------------------------------------------------- online co-op over Steam (steamtunnel.py)
# A room code instead of an IP: the game's serverless LAN mode over stand-in loopback addresses, bridged through
# Valve's relays (docs/research/STEAM_TUNNEL_SPEC.md). Wrexxial's v0.6.0 only; the game itself is not changed.
def _online_toml():
    exe = config().get("exe")
    if gamepaths.build_family(exe) != "wrexxial":
        raise RuntimeError("online rooms work with Wrexxial's HarmonyRecomp v0.6.0 only: choose it in Settings")
    return gamepaths.game_config_path(exe)


def _online_launch(anyway=False):
    online_chapters_check()
    with LOCK:
        r = launch_game(anyway=anyway)
    if r.get("state") == "error":
        raise RuntimeError(r.get("msg") or "the game was not started")


def _online_setup():
    """(set code, summary) of this player's setup, for the room's mod-mismatch notice (information only)."""
    with LOCK:   # (not while a change is renaming the files this reads)
        chapters, game_mods, _official, _notes = current_setup(_need_configured())
    return modlist.set_code(chapters, game_mods), steamtunnel.setup_summary(chapters, game_mods)


ONLINE_OUT = os.path.join(DATA, "online_out")   # (the host's list, and its list with files, for the room)


def _online_export(with_files):
    """The host's setup as a mod list for the room (with_files: holding its chapters and game mods too)."""
    os.makedirs(ONLINE_OUT, exist_ok=True)
    for f in os.listdir(ONLINE_OUT):   # (exports older than a day go; the newest ones may still be on their way)
        full = os.path.join(ONLINE_OUT, f)
        try:
            if time.time() - os.path.getmtime(full) > 86400:
                os.remove(full)
        except OSError:
            pass
    # (a fresh name each time: a file still being sent to one player is never rewritten under it)
    name = "%s_%s" % ("room_files" if with_files else "room_list", uuid.uuid4().hex[:8])
    with LOCK:
        return export_list(os.path.join(ONLINE_OUT, name + modlist.EXT), with_files)["path"]


def _online_check(token):
    """How the host's list fits this setup: same, complete (every file here), and what is missing."""
    with LOCK:
        r = check_list(_list_path({"token": token}))
    lacking = [x["title"] for x in r["chapters"] + r["game_mods"]   # (here but not usable: those are in "cant")
               if x["status"] not in ("have", "installed", "needs-files", "unusable")]
    return {"same": r["same"], "complete": r["complete"], "missing": len(lacking), "titles": lacking[:5],
            "host_code": r["list"]["set_code"], "cant": r["cant"],
            "rows": readiness.rows_from_report(r)}   # (how this player stands, for everyone in the room: names only)


def _steam():
    """Steam, or with HOD_FAKE_STEAM=1 (tests only) a room on this PC alone (netem.LocalSteam)."""
    if netem.fake_steam_on():
        return netem.LocalSteam()
    return steamapi.Steam(steamapi.find_dll(DATA), steamtunnel.APP_ID)


ONLINE = steamtunnel.Online(DATA, _steam,
                            {"running": game_running, "launch": _online_launch, "toml_path": _online_toml,
                             "exe": lambda: gamepaths.game_exe(config().get("exe")), "setup": _online_setup,
                             "export_list": _online_export, "check_list": _online_check,
                             "share_dir": lambda: IMPORTS, "instance_running": lambda n: _instance_running(n)})


def online_route(path, req):
    """/api/online/state | host | join {code} | leave | launch | desync {on} | steady {on} | direct {on} | share {on} | fetch: each answers with
    the panel's state."""
    try:
        if path in ("/api/online/host", "/api/online/join", "/api/online/launch", "/api/online/guest"):
            online_chapters_check()   # (no online room or start while a chapter above 32 is installed)
        if path == "/api/online/host":
            ONLINE.host()
        elif path == "/api/online/join":
            ONLINE.join(req.get("code", ""))
        elif path == "/api/online/leave":
            ONLINE.leave()
        elif path == "/api/online/launch":   # ({"anyway": true}: start even when an installed chapter needs a game mod
            ONLINE.launch(anyway=req.get("anyway") is True)   # that is off here; the refusal stays the default)
        elif path == "/api/online/steady":
            ONLINE.set_steady(bool(req.get("on")))
        elif path == "/api/online/direct":   # "Allow direct connection (shows your IP to other players)": off by default
            ONLINE.set_direct(req.get("on") is True)
        elif path == "/api/online/share":
            ONLINE.set_share(bool(req.get("on")))
        elif path == "/api/online/fetch":
            ONLINE.fetch()
        elif path == "/api/online/desync":
            ONLINE.set_desync(bool(req.get("on")))
        elif path == "/api/online/guest":   # Add a local guest: the next free instance 2-6 in this room
            n = next((k for k in range(2, instances.MAX + 1) if not _instance_running(k)), None)
            if n is None:
                raise RuntimeError("instances 2-%d are all running already" % instances.MAX)
            with LOCK:
                launch_instance(n)
        elif path != "/api/online/state":
            raise ValueError("no such request")
        err = ""
    except (RuntimeError, ValueError, OSError, chapterpack.PackError) as e:
        err = str(e)
    if netem.fake_steam_on():   # (tests only: a room on this PC alone, no Steam)
        status = {"running": True, "signed_in": True, "dll": True, "app_id": steamtunnel.APP_ID, "fake": True}
    else:
        status = dict(steamapi.client_status(), dll=bool(steamapi.find_dll(DATA)), app_id=steamtunnel.APP_ID)
    return dict(ONLINE.state(status), error=err)


# ---------------------------------------------------------------- starting the game from here
# The way to play with mods: the loader checks the packages it (and the editor) installed, keeps a build that deletes
# unlisted packages from deleting them (gamepaths.keep_listed), starts the game, and then reads the game's own chapter
# list from its memory (dev_unlock_lib.stage_list, built by the time the main menu shows) to confirm every installed
# chapter made it in. A build that deletes unlisted packages acts as it starts: their folders are checked too.
LAUNCH = {"state": "idle", "msg": "", "missing": [], "found": [], "time": 0, "alert": ""}
_LAUNCH_LOCK = threading.Lock()
_WATCHER = None   # the thread checking the last start


def _launch_set(**kw):
    with _LAUNCH_LOCK:
        if "time" in kw or kw.get("state") == "idle":   # (a new start, or none: its alert, else none. The start's
            kw.setdefault("alert", "")                    # checks after it never pass time: the alert stays)
        LAUNCH.update(kw)


def no_pefile_note(cfg):
    """What to say loudly at a start when this Python has no pefile: the Mod Loader reads the game's exe with it, so
    every code mod (a game mod that changes the game's code) is off. "" when pefile is there. (The release's compiled
    HoD Tools and the --python package both carry it: tools/make_package.py; a bare copy of the tools may not.)"""
    try:
        import pefile  # noqa: F401  (an import, not find_spec: the compiled HoD Tools' modules answer imports)
        return ""
    except ImportError:
        pass
    off = [m["title"] for m in HODMODS.list(cfg) if m.get("enabled") and m.get("status") == "incompatible" and
           "pefile" in (m.get("reason") or "")]
    return ("CODE MODS ARE OFF FOR THIS START%s: this Python (%s) has no pefile, so the Mod Loader can't read the "
            "game's program. Install it (python -m pip install pefile) or start the tools from the release's HoD "
            "Tools.exe" % (" (%s)" % ", ".join(off) if off else "", sys.executable))


def check_installed(cfg):
    """Before the game starts: ([problem], [{name, title, stages}] expected in the game) for this tool's packages."""
    problems, expect = [], []
    mk, hd = marketplace(cfg), headers_dir(cfg)
    if not os.path.isdir(mk):   # (no DLC and nothing installed yet: the game makes no such folder by itself)
        return [], []
    for p in packages(cfg):
        if p["kind"] in ("official", "titles"):   # (titles: the Mod Loader's own, put right by titles_sync)
            continue
        if p["kind"] in ("music", "hodmod"):   # (no chapter: only its header must be there)
            if not os.path.isfile(os.path.join(hd, p["name"] + ".header")):
                problems.append("%s (%s): its package header is missing; install it again or take it out"
                                % (p["title"], p["name"]))
            continue
        why = []
        if not os.path.isfile(os.path.join(hd, p["name"] + ".header")):
            why.append("its package header is missing")
        if not p["stages"]:
            why.append("its chapter data can't be read")
        if why:
            problems.append("%s (%s): %s; install it again or take it out" % (p["title"], p["name"], " and ".join(why)))
        else:
            expect.append({"name": p["name"], "title": p["title"], "stages": [s["stage"] for s in p["stages"]]})
    for d in sorted(os.listdir(mk)):
        full = os.path.join(mk, d)
        if gamepaths.OUR_PACKAGE_RE.match(d) and not titlepack.FOLDER_RE.match(d) and os.path.isdir(full) and \
                not glob.glob(os.path.join(glob.escape(full), "000info", "package*.dat")):
            problems.append("%s is incomplete (no package information): install it again or delete that folder" % d)
    try:
        gamepaths.check_listable(cfg["exe"])
        gamepaths.keep_listed(cfg["exe"], mk)   # (right before the start: an update may have rewritten the list)
    except (ValueError, OSError) as e:
        problems.append(str(e))
    return problems, expect


NUMBER_KINDS = ("chapter", "package", "enemy_record")   # (identity.json "numbers" this module keeps, piece C1)


def installed_numbers(pk):
    """{kind: {uuid: number}} of what is installed now (UUID_IDENTITY_DESIGN §4): each chapter the Mod Loader installed
    (the level's uuid: its chapter and package), each music pack and game mod package (its uuid: its package number),
    and each custom enemy of an installed chapter (v5(level uuid, "enemy/<local id>"), as the editor gives it: its
    kill-count record, 56 + (package - 1) * 10 + slot). The level editor's Play copy is not counted (it carries the
    real level's uuid). pk: packages(cfg)."""
    out = {k: {} for k in NUMBER_KINDS}
    for p in pk:
        mod = p.get("mod") or {}
        u = identity.parse(mod["uuid"]) if p["kind"] in ("mod", "music", "hodmod") and identity.is_uuid(
            mod.get("uuid")) else None
        if not u:
            continue
        out["package"][u] = p["package"]
        if p["kind"] != "mod":
            continue
        ch = mod.get("installed_chapter") if isinstance(mod.get("installed_chapter"), int) else \
            (p["stages"][0]["chapter"] if p["stages"] else None)
        if ch:
            out["chapter"][u] = ch
        try:
            with open(os.path.join(p["folder"], *customenemies.RECIPE.split("/")), encoding="utf-8") as f:
                rec = json.load(f)
            inst = (rec.get("installed") or {}).get("enemies") or []
        except (OSError, ValueError, AttributeError, TypeError, RecursionError):
            inst = []
        for o in inst if isinstance(inst, list) else []:
            if isinstance(o, dict) and isinstance(o.get("id"), str) and o["id"] and \
                    isinstance(o.get("index"), int) and not isinstance(o["index"], bool):
                try:
                    out["enemy_record"][identity._v5(u, ["enemy", o["id"]], "custom enemy")] = o["index"]
                except identity.IdentityError:
                    continue
    return out


def merge_numbers(old, now):
    """One kind's numbers after a change: what is installed now, plus the entries of things no longer installed whose
    number nothing installed has now (kept, §4: a save may still hold them; one number never names two uuids)."""
    used = set(now.values())
    out = {u: n for u, n in (old or {}).items() if u not in now and n not in used and identity.is_uuid(u)
           and isinstance(n, int) and not isinstance(n, bool)}
    out.update(now)
    return dict(sorted(out.items(), key=lambda kv: (kv[1], kv[0])))


def record_numbers(cfg, pk=None):
    """identity.json "numbers" for chapters, packages and enemy records, by uuid (piece C1; C2's save remap reads
    them), after an install, move or take-out. Written with Catalog.update (other tools write the catalog too) and only
    when they changed; a catalog that can't be written now is written at the next change (never stops one)."""
    try:
        now = installed_numbers(pk if pk is not None else packages(cfg))
        path = os.path.join(DATA, "identity.json")
        try:
            cur = identity.Catalog.load(path).other.get("numbers") or {}
        except identity.IdentityError:
            return
        want = {k: merge_numbers(cur.get(k) if isinstance(cur.get(k), dict) else {}, now[k]) for k in NUMBER_KINDS}
        if all(cur.get(k) == want[k] for k in NUMBER_KINDS):
            return

        def fn(c):
            nums = c.other.get("numbers") if isinstance(c.other.get("numbers"), dict) else {}
            nums = dict(nums)
            for k in NUMBER_KINDS:
                nums[k] = merge_numbers(nums.get(k) if isinstance(nums.get(k), dict) else {}, now[k])
            c.other["numbers"] = nums
        identity.Catalog.update(path, fn)
    except Exception:  # noqa: BLE001  (the record is kept for later pieces: it never stops a change)
        pass


def remap_saves(cfg, pk, bench_out=None, root=None):
    """Each profile's save in this start's numbers (UUID piece C2, hodlib/saveremap.py, UUID_IDENTITY_DESIGN §6, D2;
    the game is closed): a backup and a note when something moved -> [note]. Raises PackError when a save can't be
    updated (never a start with a save read in the wrong numbers). pk: packages(cfg). bench_out: a {} that gets the
    benched characters' rows per profile (charsave.mover's, for roster.txt: CHARACTER_ROSTER_DESIGN §7). root: another
    folder of saves than the game's content folder (Start Instance n: the instance's own user folder, its own saves in
    the numbers of the last Play; checked by that folder's store.lock only, since instance 1 runs meanwhile)."""
    from hodlib import charsave, itemslots, modstores, saveremap
    found = saves(dict(cfg, content_root=root) if root else cfg)
    if not found:
        return []
    if not root:
        record_numbers(cfg, pk)
    try:
        cat = identity.Catalog.load(os.path.join(DATA, "identity.json"))
        kept = cat.other.get("numbers") if isinstance(cat.other.get("numbers"), dict) else {}
    except identity.IdentityError:
        cat, kept = None, {}
    now = installed_numbers(pk)
    other = {k: merge_numbers(kept.get(k) if isinstance(kept.get(k), dict) else {}, now[k]) for k in NUMBER_KINDS}
    # (character slots S6, hodlib/charsave.py: each seat's rows follow its holder, in the same write; this start's
    # seats from the scan before_start ran, never from identity.json)
    seats = getattr(HODMODS, "start_seats", None)
    at = seats.numbers() if seats is not None else {}
    own = dict(seats.owner) if seats is not None else {}
    bench = dict(seats.bench) if seats is not None else {}
    inst, root = bool(root), root or cfg.get("content_root", "")
    try:
        reg = itemslots.load_registry(HODMODS.slots_path)
        nums = saveremap.current_numbers(reg, other)
    except saveremap.RemapError as e:
        if at or bench:   # (the rows would not move: the next move would file one character's progress under another)
            raise chapterpack.PackError("the game was not started: your save's characters could not be checked (%s)"
                                        % e) from None
        return ["your save was not checked for moved numbers (%s)" % e]
    name = cat.message_name if cat else identity.short
    try:   # (store.lock for the whole remap: numbers.json and the rows files sit next to the save, which other
        # installs may play too, MOD_SAVE_DATA_DESIGN §1.6, §6.1; released before the launch)
        hook = charsave.mover(root, at, lambda u: own.get(u) or (cat.owner(u) if cat else None), name,
                              bench_now=bench, bench_out=bench_out)
        with modstores.StoreLock(root, check_game=not inst):
            return saveremap.remap_all(found, nums, DATA, name, hooks=[hook, charsave.grant_hook(at),
                                                                      saveremap.former_numbers_hook(name=name)],
                                       aliases=reg.aliases)
    except saveremap.RemapError as e:
        raise chapterpack.PackError("the game was not started: %s" % e) from None
    except (modstores.StoreError, OSError) as e:   # (StoreBusy too: a game runs, or another install holds the lock)
        raise chapterpack.PackError("the game was not started: your save could not be checked (%s)" % e) from None


def _relist(cfg, warnings):
    """After a change: a build that deletes unlisted packages must list the new set (else say so). The installed
    numbers by uuid are recorded (record_numbers)."""
    record_numbers(cfg)
    warnings.extend(titles_sync(cfg))   # (before the list below: the titles package is listed with the rest, F4)
    stagelist_keep(cfg)   # (before the proxy sync below: the keep file keeps the proxy placed)
    try:   # (and the enemy modules' problems after the change are told)
        gamepaths.keep_listed(cfg["exe"], marketplace(cfg), warnings)
    except OSError as e:
        from hodlib import enemyproxy   # (a module sync error says what it is: the list was written before it)
        warnings.append(str(e) if isinstance(e, enemyproxy.SyncError) else
                        "%s could not be updated (%s): this HarmonyRecomp build would delete the change when the game "
                        "starts" % (gamepaths.dlc_list_path(cfg["exe"]), e))


def _runs(fid, cfg):
    """Whether the chosen game runs feature `fid`: by this tools' HoD proxy (HODMODS.hub_ready)."""
    return HODMODS.hub_ready(fid)


RETIRED_KEEPS = ("refectio", "arma-custos", "shield-rod", "familiars")   # (the compiled glyph, Shield Rod and familiar features, K7)


def _proxy_features(cfg, feats, wanted=(), why=None):
    """The HoD proxy next to the game for the features the active game mods use: hodmods/<feature>.keep asks the
    proxy's sync to place it (and keep it while the file is there); a feature that is off takes its file away.
    Returns the features this start runs. Without this build of the proxy next to the game, a feature an installed
    chapter needs (`wanted`) stops the start; one nothing needs is left off for this start. why: {} that gets, for
    each feature left off, the reason."""
    why = {} if why is None else why
    from hodlib import enemyproxy
    hm = os.path.join(os.path.dirname(gamepaths.game_exe(cfg["exe"])), enemyproxy.FOLDER)
    # (features of the proxy's hub that this tools' proxy can't run: left off before anything is placed for them)
    hub_off = [f for f in feats if hodmod.proxy_checked(f) and not HODMODS.hub_ready(f)]
    if set(hub_off) & set(wanted):
        raise chapterpack.PackError("the game was not started: an installed chapter needs %s, which this tools' HoD "
                                    "proxy (dxgi.dll) can't run" % ", ".join(f for f in hub_off if f in wanted))
    feats = {k: v for k, v in feats.items() if k not in hub_off}
    why.update((f, "this tools' HoD proxy (dxgi.dll) can't run it") for f in hub_off)
    for f in hodmod.FEATURES:
        keep = os.path.join(hm, f + ".keep")
        try:
            if f in feats and not os.path.exists(keep):
                os.makedirs(hm, exist_ok=True)
                with open(keep, "w") as fh:
                    fh.write("The game mod that uses the HoD proxy's %s is on: the proxy stays next to the game.\n" % f)
            elif f not in feats and os.path.exists(keep):
                os.remove(keep)
        except OSError:   # (a folder that can't be written: the check below decides)
            pass
    for f in RETIRED_KEEPS:   # (a marker of a feature this loader no longer has: it would keep the proxy next to the game
        # for nothing; redirects.keep and the current features' markers are managed here and below)
        try:
            if f not in hodmod.FEATURES and os.path.exists(os.path.join(hm, f + ".keep")):
                os.remove(os.path.join(hm, f + ".keep"))
        except OSError:
            pass
    if feats:
        err = ""
        try:
            enemyproxy.sync(cfg["exe"], marketplace(cfg))
        except enemyproxy.SyncError as e:   # (the proxy may still be in place from before: checked below)
            err = " (%s)" % e
        if not enemyproxy.proxy_current(gamepaths.game_exe(cfg["exe"])):   # (never a start whose game mod silently does nothing)
            if set(feats) & set(wanted):
                raise chapterpack.PackError("the game was not started: an installed chapter needs %s, which runs in the "
                                            "HoD proxy (dxgi.dll), and this tools' proxy is not next to the game%s"
                                            % (", ".join(chapterpack.NEEDABLE_HODMODS.get(f, f) for f in feats if f in wanted), err))
            why.update((f, "this tools' HoD proxy (dxgi.dll) is not next to the game, and it could not be placed%s"
                        % err) for f in feats)
            for f in feats:   # (left off for this start: its keep file is not left behind)
                try:
                    os.remove(os.path.join(hm, f + ".keep"))
                except OSError:
                    pass
            return {}
    return feats


def _chapter_info(p):
    """A package's needs as the start's checks read them: the chapter's manifest, or, for the level editor's own
    installs (Play's copy among them, which have none), their built project."""
    info = p.get("mod") or {}
    if p["kind"] == "editor" and not info and p.get("folder"):
        info = _load_abs(os.path.join(p["folder"], "editor_project.json")) or {}
        if info.get("object_memory_mib"):
            info = dict(info, needs_object_heap_mib=info["object_memory_mib"])
    return info


def chapter_needs(pkgs, feats, on_ids, builtin, kind_mods=(), on_uuids=None):
    """Installed chapters' game mod needs (needs_hodmods) -> ({mod id: [chapter titles] it is unmet for}, {every id
    needed}). A need is met by the game mod's feature in this start (feats), or, for the other built-in game mods
    (builtin: {id: title}), by the mod being on and fitting this game (on_ids). kind_mods: the ids of this start's mods
    that run engine kinds (_kinds_plan): a need of one of them, or of its alias (kinds.NEED_ALIASES: "hidden-warp" is
    Enhanced Level Editor Features), is met by the mod being on, not by the old proxy feature of that name.
    on_uuids: the UUIDs of this start's mods that are on and fit (None: the mods players added are not checked): a
    chapter's needs_mods entry with "added" (a game mod a player added, its enemies) is met by one of those; an unmet
    one is the key "added:<uuid>|<name>"."""
    need, wanted = {}, set()
    for p in pkgs:
        needs_mods = (_chapter_info(p).get("needs_mods") or []) if on_uuids is not None and \
            p["kind"] not in ("official", "music", "titles") else []
        for e in needs_mods:
            if isinstance(e, dict) and e.get("added") is True and isinstance(e.get("uuid"), str) and \
                    e["uuid"] not in on_uuids:
                need.setdefault("added:%s|%s" % (e["uuid"], str(e.get("name") or "")[:80]), []).append(
                    p.get("title") or p["name"])
        hs = _chapter_info(p).get("needs_hodmods") if p["kind"] not in ("official", "music", "titles") else None
        for h in hs if isinstance(hs, list) else []:
            if not isinstance(h, str):
                continue
            h = levelrefs.folded_id(h)   # ("time-limit", "music-zones": Enhanced Level Editor Features since 2026-12-06)
            wanted.add(h)
            if kinds.NEED_ALIASES.get(h, h) in kind_mods:
                h = kinds.NEED_ALIASES.get(h, h)
                if h not in on_ids or not chapterpack.needable(h, builtin):
                    need.setdefault(h, []).append(p.get("title") or p["name"])
            elif (h not in feats) if h in hodmod.FEATURES else (h not in on_ids or not chapterpack.needable(h, builtin)):
                need.setdefault(h, []).append(p.get("title") or p["name"])
    return need, wanted


def _kinds_plan(act, feats, ready):
    """This start's engine kinds (spec v0.28, hodlib/kinds.py), before the needs check -> {"mods": [(mod id, UUID,
    title, kinds)], "feats": feats with the legacy features of translated mods out and "kinds" in, "notes"}. A mod
    whose manifest still names the old HoD proxy features collision-shapes / hidden-warp runs as kinds (Enhanced Level
    Editor Features' markup) when the proxy runs that kind (ready(feature id), asked only for such a mod: "kinds" =
    kinds.PROXY_MARK for collision-shapes, and the hub row gimmick-tags too for hidden-warp), for one release; a
    feature whose kind the proxy can't run stays the old feature, as before."""
    mods, notes, feats = [], [], dict(feats)
    for m in act:
        plan_f = set(((m.get("check") or {}).get("plan") or {}).get("features") or [])
        patch = m.get("patch")
        k = ((getattr(patch, "m", None) or {}).get("behaviour") or {}).get("kinds") if "kinds" in plan_f else None
        old = plan_f & set(kinds.LEGACY_FEATURES)
        if not k and old and ready("kinds"):
            old = {f for f in old if f == "collision-shapes" or ready(kinds.HUB_IDS["gimmick_tags"])}
            lb = kinds.legacy_block()
            k = {x: lb[x] for x, f in (("collision_shapes", "collision-shapes"), ("gimmick_tags", "hidden-warp"))
                 if f in old}
            if old:
                notes.append("%s names the old HoD proxy feature%s %s: it runs as engine kinds instead (this works "
                             "until the next release; update the mod)" % (m["title"], "s" if len(old) > 1 else "",
                                                                          " and ".join(sorted(old))))
            for f in old:
                feats.pop(f, None)
        for key in ("menu_icons", "menu_labels"):
            got = (((m.get("check") or {}).get("plan") or {}).get("behaviour") or {}).get(key)
            if k and got:   # (characters named by reference: the check resolved them to this start's ids)
                k = dict(k, **{key: got})
        if k and kinds.frame_refs(k.get("menu_icons")):   # (frames a recipe's values name: this start's numbers, A9)
            try:
                k = dict(k, menu_icons=kinds.resolve_frames(
                    k["menu_icons"], ((m.get("check") or {}).get("plan") or {}).get("feature_values"), m["title"]))
            except kinds.KindsError as e:
                raise chapterpack.PackError("the game was not started: %s" % e) from None
        if k:
            mods.append((m["id"], getattr(patch, "uuid", None) or m.get("uuid"), m["title"], k))
    if mods:
        feats["kinds"] = hodmod.KINDS_VAR
    return {"mods": mods, "feats": feats, "notes": notes}


WIDE_MAPS_ID = "wide-maps"   # (the proxy's hub row for levels over 409 cells online: Enhanced Level Editor Features)


def _kinds_tables(cfg, plan, pkgs, ready):
    """The kind files of this start from _kinds_plan's mods and the installed chapters' shape tables -> plan updated
    with "texts" ({file: text}, {} with no kinds), "summary" (lines) and "feats" (+ the hub rows gimmick-tags /
    menu-icons when their table has rows). ready(feature id): the tools' HoD proxy runs it. Raises PackError: the proxy
    can't run kinds ("update the HoD proxy"), a conflict between two mods, a chapter's shape no mod defines."""
    plan["texts"], plan["summary"] = {}, []
    if not plan["mods"]:
        return plan
    titles = ", ".join(t for _i, _u, t, _k in plan["mods"])
    if not ready("kinds"):
        raise chapterpack.PackError("the game was not started: %s use%s engine kinds (collision shapes, mirror tags, "
                                    "menu icons), which this tools' HoD proxy (dxgi.dll) can't run: update the HoD "
                                    "proxy" % (titles, "s" if len(plan["mods"]) == 1 else ""))
    text_ok = kinds.base_text_ok(game_data_dir(cfg))
    try:
        for _mid, _u, title, k in plan["mods"]:
            for t in k.get("gimmick_tags") or []:
                if t["prompt_text"] and text_ok is not None and not text_ok(t["prompt_text"]):
                    raise kinds.KindsError("%s: gimmick tag %s %s: prompt_text 0x%08X is not in the game's text" % (
                        title, t["gimmick"], t["tag"], t["prompt_text"]))
        merged = kinds.merge(plan["mods"])
        chapters, boss_rows, path_data, path_title, path_first = [], {}, {}, {}, []
        # (gate 2 of enemy_paths, ENEMY_PATROL_PATHS.md 4.1: never a stage an official package has)
        official = {s.get("stage") for p in pkgs if p["kind"] == "official" for s in p.get("stages") or []}
        for p in pkgs:
            if p["kind"] in ("official", "music", "hodmod", "titles"):
                continue
            info = p.get("mod") or {}
            if p["kind"] == "editor" and not info:   # (the editor's own installs, Play's copy: their built project)
                info = _load_abs(os.path.join(p["folder"], "editor_project.json")) or {} if p.get("folder") else {}
            title = p.get("title") or p["name"]
            try:
                table = kinds.check_stage_table(info.get("collision_shapes"), "%s's collision_shapes" % title)
            except kinds.KindsError as e:
                raise kinds.KindsError("%s (install the chapter again)" % e) from None
            chapters.append({"title": title, "stages": [s["stage"] for s in p.get("stages") or []], "table": table,
                             "needs": info.get("needs_hodmods") if isinstance(info.get("needs_hodmods"), list) else []})
            # (boss rules: a chapter's manifest rows, or the editor's level's placement flags)
            rows = bossrules.clean_rows(info.get("boss_rules")) or (bossrules.project_rows(info) if p["kind"] == "editor" else [])
            for s in chapters[-1]["stages"] if rows else []:
                boss_rows[s] = rows
            # (patrol paths: a chapter's manifest data, or the editor's level's paths)
            pdata = enemypaths.clean_data(info.get("enemy_paths")) or (
                enemypaths.project_data(info) if p["kind"] == "editor" else None)
            play = p["kind"] == "editor" and p.get("folder") and (
                info.get("id") or (_load_abs(os.path.join(p["folder"], "editor_project.json")) or {}).get("id")
            ) == chapterpack.EDITOR_TEST_ID   # (the editor's Play copy: its paths go in first)
            for s in chapters[-1]["stages"] if pdata else []:
                if s not in official:
                    path_data[s], path_title[s] = pdata, title
                    if play:
                        path_first.append(s)
        tables = kinds.stage_tables(chapters, merged)
        plan["texts"] = kinds.files_text(merged, tables)
    except kinds.KindsError as e:
        raise chapterpack.PackError("the game was not started: %s" % e) from None
    plan["summary"] = kinds.summary(merged, tables)
    if merged.get("menu_labels") and not ready("labels"):   # (cosmetic: the start goes on with the game's own headers)
        plan["texts"].pop(kinds.FILES["menu_labels"], None)
        merged = dict(merged, menu_labels=[])
        plan["summary"].append("kinds: menu_labels not shown: this tools' HoD proxy (dxgi.dll) can't run them (update "
                               "the HoD proxy)")
    if plan["texts"].get(kinds.FILES["collision_shapes"], "").startswith("kinds 2") and not ready("kinds2"):
        raise chapterpack.PackError("the game was not started: a chapter of this start uses collision shapes with free "
                                    "heights (v2) from %s, which this tools' HoD proxy (dxgi.dll) can't run: update "
                                    "the HoD proxy" % titles)
    if plan["texts"].get(kinds.FILES["collision_shapes"], "").startswith("kinds 3") and not ready("kinds3"):
        raise chapterpack.PackError("the game was not started: a chapter of this start uses collision shapes made by a "
                                    "cell_height function from %s, which this tools' HoD proxy (dxgi.dll) can't run: "
                                    "update the HoD proxy" % titles)
    if plan["texts"].get(kinds.FILES["collision_shapes"], "").startswith("kinds 4") and not ready("kinds4"):
        raise chapterpack.PackError("the game was not started: a chapter of this start uses one-way walls, ceilings, floors or player-only stairs "
                                    "from %s, which this tools' HoD proxy (dxgi.dll) can't run: update the HoD proxy"
                                    % titles)
    # (a "switched" mirror tag, ENEMY_GATES.md: gimmick_tags.txt "kinds 2")
    if plan["texts"].get(kinds.FILES["gimmick_tags"], "").startswith("kinds 2") and not ready("gates"):
        raise chapterpack.PackError("the game was not started: %s use%s warp mirrors that turn on with a switch, which "
                                    "this tools' HoD proxy (dxgi.dll) can't run: update the HoD proxy" % (
                                        titles, "s" if len(plan["mods"]) == 1 else ""))
    # (boss rules: Target tags and required enemies by placement, from the installed chapters; the proxy's boss-rules
    # row, hodlib/bossrules.py, MULTI_BOSS.md §5; enemy-switch groups: gate rows, "kinds 2", ENEMY_GATES.md)
    # (Stage boss rows, "kinds 3", ANY_ENEMY_BOSS.md: a proxy without them gets each as a tag row and a need row)
    br = bossrules.text(boss_rows, boss=ready("boss"))
    if br != bossrules.text(boss_rows):
        plan["summary"].append("boss_rules.txt: Stage bosses as Target tag + Must be beaten only (no boss music or boss "
                               "scaling): this tools' HoD proxy (dxgi.dll) is older: update the HoD proxy")
    if br.startswith("kinds 2") and not ready("gates"):
        raise chapterpack.PackError("the game was not started: a chapter of this start has enemy switches that wait for "
                                    "a group of enemies, which this tools' HoD proxy (dxgi.dll) can't run: update the "
                                    "HoD proxy")
    if br:
        if not ready(bossrules.HUB_ID):
            raise chapterpack.PackError("the game was not started: a chapter of this start has boss tags or enemies that "
                                        "must be beaten, which this tools' HoD proxy (dxgi.dll) can't run: update the "
                                        "HoD proxy")
        plan["texts"][bossrules.FILE] = br
        plan["feats"][bossrules.HUB_ID] = hodmod.HUB_VAR
        plan["summary"].append("boss_rules.txt: %d rows" % (br.count("\n") - 1))
    # (patrol paths of placed enemies: the proxy's enemy-paths row, hodlib/enemypaths.py, ENEMY_PATROL_PATHS.md)
    ep_dropped = []
    ep = enemypaths.text(path_data, first=path_first, dropped=ep_dropped)
    if ep_dropped:   # (the proxy's tables are full: those chapters' enemies stand as the game places them)
        plan.setdefault("notes", []).append(
            "Patrol paths left out this start (more than %d paths or %d enemies on paths in all installed chapters): "
            "the enemies of %s stand as the game places them; uninstall chapters you don't play to make room" % (
                enemypaths.MAX_PATHS, enemypaths.MAX_ROWS, ", ".join(sorted({path_title[s] for s in ep_dropped}))))
    if ep:
        if not ready(enemypaths.HUB_ID):
            raise chapterpack.PackError("the game was not started: a chapter of this start has enemies on patrol paths, "
                                        "which this tools' HoD proxy (dxgi.dll) can't run: update the HoD proxy")
        plan["texts"][enemypaths.FILE] = ep
        plan["feats"][enemypaths.HUB_ID] = hodmod.HUB_VAR
        plan["summary"].append("enemy_paths.txt: %d placements" % sum(1 for ln in ep.splitlines() if ln.startswith("path")))
    # (wide and tall levels online: the proxy's wide-maps row unwraps every position the game packs into 16 bits past
    # 6553.6 px, ONLINE_SYNC_AND_DESYNC.md §1.7. Enhanced Level Editor Features turns it on for every start it is on in;
    # it does nothing on a stage up to 409 cells. A level over 409 cells needs that mod: build_package)
    if any(mid == kinds.LEGACY_MOD for mid, _u, _t, _k in plan["mods"]):
        if ready(WIDE_MAPS_ID):
            plan["feats"][WIDE_MAPS_ID] = hodmod.HUB_VAR
        else:
            plan["summary"].append("wide-maps: off (this tools' HoD proxy is older: levels over 409 cells wrap online; "
                                   "update the HoD proxy)")
    for key, fid in kinds.HUB_IDS.items():
        if merged[key]:
            if not ready(fid):
                raise chapterpack.PackError("the game was not started: %s use%s %s, which this tools' HoD proxy "
                                            "(dxgi.dll) can't run: update the HoD proxy" % (
                                                titles, "s" if len(plan["mods"]) == 1 else "", fid))
            plan["feats"][fid] = hodmod.HUB_VAR
    return plan


def needs_text(need, builtin):
    """Why the game was not started, from chapter_needs()'s unmet needs."""
    return "; ".join(
        ("%s need%s the game mod %s (one players add): add its .hodmod in Game mods and turn it on, or take %s out" % (
            ", ".join(t), "" if len(t) > 1 else "s", h.split("|", 1)[1] or h.split("|", 1)[0][6:],
            "them" if len(t) > 1 else "it"))
        if h.startswith("added:") else
        ("%s need%s the game mod %s: turn it on in Game mods (it must also work with this game), or take %s out" % (
            ", ".join(t), "" if len(t) > 1 else "s", chapterpack.needable(h, builtin), "them" if len(t) > 1 else "it"))
        if chapterpack.needable(h, builtin) else
        ("%s need%s a game mod this Mod Loader does not have (%s): update the tools" % (
            ", ".join(t), "" if len(t) > 1 else "s", h))
        for h, t in need.items())


def start_setup(cfg, check_needs=True, saved=None, allow_unmet=False):
    """The game mods' part of a start, the Mod Loader's Start and the level editor's Play alike (the game is closed):
    their game files in place (HODMODS.before_start: overwritten files, the HoD proxy's redirect table), the HoD proxy
    next to the game when it hands the game files, the feature hub's settings files -> {"act": the mods that go in,
    "env": the environment variables this start sets, "feats", "off" (features asked for but left off), "also" (left
    off because its mod is out for another feature)}. check_needs: refuse when an installed chapter needs a game mod
    that is off (Play checks its own level's needs instead). saved: a planned state instead of the stored one
    (HODMODS.before_start; Play's mods on for one run). allow_unmet: an installed chapter that needs a game mod that is
    off does not refuse the start, it is only a note (the online launch's "anyway": a test of a mixed room, or a player
    who accepts it). Raises PackError."""
    act = HODMODS.before_start(cfg, False, saved)   # (their game files in place; raises when something is off)
    feats = HODMODS.features(act)
    # Installed chapters that need a game mod (Extended collision, a game mod's enemies) start only with it on.
    # (any of the tools' own game mods can be needed; titles as the list has them)
    builtin = {m["id"]: m["title"] for m in HODMODS.list(cfg) if m.get("builtin") and not m.get("broken")}
    title_notes = titles_sync(cfg)   # (chapters in packages 64-99 named from the titles package: before the list, F4)
    pkgs = packages(cfg)
    kd = _kinds_plan(act, feats, lambda f: _runs(f, cfg))   # (engine kinds: the old features translated,
    # spec v0.28)
    feats = kd["feats"]
    play = [p for p in pkgs if p["kind"] == "editor" and _chapter_info(p).get("id") == chapterpack.EDITOR_TEST_ID]
    # (the level editor's Play copy is a scratch build the next Play makes again: what it misses is only a note)
    own = [p for p in pkgs if p not in play]
    on = ({m["id"] for m in act}, builtin, {mid for mid, _u, _t, _k in kd["mods"]},
          {getattr(m.get("patch"), "uuid", None) or m.get("uuid") for m in act})
    need, wanted = chapter_needs(own, feats, *on)
    play_need = chapter_needs(play, feats, *on)[0] if play else {}
    from hodlib import enemyproxy
    if need and check_needs and not allow_unmet:
        raise chapterpack.PackError("the game was not started: " + needs_text(need, builtin))
    unmet_note = ("started anyway, as asked: " + needs_text(need, builtin)) if need and check_needs else ""
    if any(kinds.NEED_ALIASES.get(h, h) in {mid for mid, _u, _t, _k in kd["mods"]} for h in wanted):
        wanted = set(wanted) | {"kinds"}   # (a chapter needs a mod that runs as kinds: no start without the proxy)
    kd = _kinds_tables(cfg, kd, pkgs, lambda f: _runs(f, cfg))   # (the kind files; refuses without a proxy
    # that reads them)
    feats = kd["feats"]
    # (a busy chapter's object memory: the Bigger sound and object memory game mod on, at least that size)
    short, play_short = (chapterpack.objheap.shortfall(
        [(p.get("title") or p["name"], chapterpack.objheap.need_of(_chapter_info(p).get("needs_object_heap_mib")))
         for p in group if p["kind"] not in ("official", "music", "titles")], act) for group in (own, play))
    if short and check_needs:
        raise chapterpack.PackError("the game was not started: " + short)
    if check_needs:   # (Play itself checks its own level's needs)
        kd["notes"] = list(kd["notes"]) + [
            "the Level Editor's Play copy may not work right until the next Play: %s" % t
            for t in (needs_text(play_need, builtin) if play_need else "", play_short) if t] + (
            [unmet_note] if unmet_note else [])
    asked = dict(feats)
    off_why = {}   # (feature left off -> why)
    feats = _proxy_features(cfg, feats, wanted, off_why)
    off = [f for f in asked if f not in feats]   # (asked for, but no proxy for it: left off for this start)
    also = []
    if off:   # (its mod is not listed as running; the note says why)
        dropped = [m for m in act if set(m["check"]["plan"].get("features") or []) & (set(off) - hodmod.OPTIONAL_FEATURES)]
        made = [m["title"] for m in dropped if m["check"]["plan"].get("files")]
        if made:   # (before_start's redirect table already holds their files, and the mods below may build on
            # them: never a start that hands the game a mod's files without the proxy part they go with)
            raise chapterpack.PackError("the game was not started: %s can't run this start (%s), and %s game "
                                        "files the HoD proxy would still hand the game: turn %s off in Game mods" % (
                                            ", ".join(made), "its HoD proxy feature is off: " + "; ".join(
                                                "%s (%s)" % (f, off_why[f]) if off_why.get(f) else f for f in off),
                                            "it makes" if len(made) == 1 else "they make",
                                            "it" if len(made) == 1 else "them"))
        act = [m for m in act if m not in dropped]
        used = {f for m in act for f in m["check"]["plan"].get("features") or []}
        kept = {mid for mid, _u, _t, _k in kd["mods"]} & {m["id"] for m in act}
        feats = {k: v for k, v in feats.items() if k in used or (kept and k in hodmod.ENGINE_FEATURES - {"behaviour"})}
        # (only the features of the mods still running; the kinds are the start's, checked by _kinds_tables, while a
        # mod that runs them is still in)
        if not kept:
            kd["texts"], kd["summary"] = {}, []
        also = [f for f in asked if f not in feats and f not in off]   # (its mod is out for another of its features)
        if set(also) & set(wanted):
            raise chapterpack.PackError("the game was not started: an installed chapter needs %s, but the game mod "
                                        "that runs it also needs %s, which is off for this start" % (
                                            ", ".join(chapterpack.NEEDABLE_HODMODS.get(f, f) for f in also if f in wanted),
                                            ", ".join(off)))
        for f in also:   # (no keep file left behind for it)
            try:
                os.remove(os.path.join(os.path.dirname(gamepaths.game_exe(cfg["exe"])), "hodmods", f + ".keep"))
            except OSError:
                pass
        off += also
    roster_plan = _roster_prepare(cfg, act)   # (the character roster: its copies made before the save is touched,
    # and the files it serves from the start in the redirect table, CHARACTER_ROSTER_DESIGN §7)
    if roster_plan and roster_plan["extra"]:
        try:
            HODMODS.add_redirects(roster_plan["extra"], HODMODS._game_data(cfg), marketplace(cfg))
        except (hodmod.PatchError, roster.RosterError, OSError) as e:
            raise chapterpack.PackError("the game was not started: the character roster's files could not be "
                                        "served (%s)" % e) from None
    redirects = HODMODS.start_redirects   # (the files the mods make, which the HoD proxy hands the game)
    from hodlib import enemyproxy
    keep = os.path.join(os.path.dirname(gamepaths.game_exe(cfg["exe"])), enemyproxy.FOLDER, "redirects.keep")
    try:   # (asks the proxy's sync to keep the proxy next to the game while mods make files: enemyproxy.py)
        if redirects and not os.path.exists(keep):
            os.makedirs(os.path.dirname(keep), exist_ok=True)
            with open(keep, "w") as fh:
                fh.write("Game mods that change game files are on: the HoD proxy hands the game their versions.\n")
        elif not redirects and os.path.exists(keep):
            os.remove(keep)
    except OSError:
        pass
    if redirects:
        try:
            enemyproxy.sync(cfg["exe"], marketplace(cfg))
        except enemyproxy.SyncError as e:
            why = " (%s)" % e
        else:
            why = ""
        if not enemyproxy.proxy_current(gamepaths.game_exe(cfg["exe"])):
            raise chapterpack.PackError("the game was not started: game mods that change game files need this "
                                        "tools' HoD proxy (dxgi.dll) next to the game, and it could not be placed%s" % why)
    # Chapters above 32 (DLC_99_AND_HODPATCH.md §11): the game's save holds records for 1-32 only, and its record
    # writes have no bound, so every run with one installed needs the HoD proxy's "chapters" feature (it keeps their
    # records beside the save). Never a start without it.
    # More than 32 stages in the list (§7.2): Select a Chapter's screen holds 32 slots, so every start then needs the
    # HoD proxy's "stage-list-99" (it grows the screen to 99 before the game runs). Never a start without it.
    high = high_chapters(own)
    long_list = list_stages(pkgs) > MAX_STAGES
    ckeep = os.path.join(os.path.dirname(gamepaths.game_exe(cfg["exe"])), enemyproxy.FOLDER, "chapters.keep")
    try:   # (keeps the proxy next to the game while such a chapter is installed: enemyproxy.py's keep files)
        if (high or long_list) and not os.path.exists(ckeep):
            os.makedirs(os.path.dirname(ckeep), exist_ok=True)
            with open(ckeep, "w") as fh:
                fh.write("Chapters above 32, or more than 32 stages, are installed: the HoD proxy keeps their "
                         "records and grows Select a Chapter.\n")
        elif not (high or long_list) and os.path.exists(ckeep):
            os.remove(ckeep)
    except OSError:
        pass
    stagelist_keep(cfg)   # (a direct start of the game, from Steam or its exe, gets stage-list-99 too: F3)
    netplay_chapters_check(cfg, high)   # (the game's own online play on: no start with a chapter above 32, F2)
    if high or long_list:
        if high and not HODMODS.chapters_ready():
            raise chapterpack.PackError("the game was not started: chapter%s %s %s above 32, which needs this tools' "
                                        "HoD proxy with the chapters feature: update the tools, or move %s to 12-31" % (
                                            "s" if len(high) > 1 else "", ", ".join(map(str, high)),
                                            "are" if len(high) > 1 else "is", "them" if len(high) > 1 else "it"))
        if long_list and not HODMODS.stagelist_ready():
            raise chapterpack.PackError("the game was not started: the chapter list holds %d stages, and more than %d "
                                        "need this tools' HoD proxy with stage-list-99: update the tools, or remove "
                                        "some chapters" % (list_stages(pkgs), MAX_STAGES))
        if list_stages(pkgs) > LIST_STAGES:   # (the grown screen holds 99: more would write past it, review item 4)
            raise chapterpack.PackError("the game was not started: the chapter list holds %d stages, and Select a "
                                        "Chapter holds at most %d: remove some chapters" % (list_stages(pkgs),
                                                                                           LIST_STAGES))
        try:
            enemyproxy.sync(cfg["exe"], marketplace(cfg))
        except enemyproxy.SyncError as e:
            why = " (%s)" % e
        else:
            why = ""
        if not enemyproxy.proxy_current(gamepaths.game_exe(cfg["exe"])):
            raise chapterpack.PackError("the game was not started: chapters above 32, or more than 32 stages, need "
                                        "this tools' HoD proxy (dxgi.dll) next to the game, and it could not be "
                                        "placed%s" % why)
    hub = sorted(f for f, v in feats.items() if v == hodmod.HUB_VAR)
    try:
        installed = modpackage.installed(marketplace(cfg)) if hub or "behaviour" in feats else None
        hub_data = HODMODS.write_feature_data(
            HODMODS.hub_settings(act, hub), HODMODS.hub_data(act, hub),
            HODMODS.hub_computed(act, hub, installed)) if hub else None   # (computed:
        # nathan-dss's text from the number its package was installed under, card-icon's frames from the checks)
        # (the behaviour mods' scripts, data and behaviour.txt, groundwork: hodlib/behaviourmod.py; an earlier start's
        # folders stay until the next behaviour start, unread: without HOD_BEHAVIOUR the proxy loads none)
        HODMODS.bh_start = None   # (Reload: this start's behaviour mods, set by write_behaviour)
        HODMODS.store_note = ""   # (mod save data: why stores are off this start, hodlib/modstores.py)
        HODMODS.store_newer = []  # (and the mods whose store is from a newer version: Start's summary, §3.4)
        from hodlib import musiczones   # (the installed chapters' music zones: the Music zones mod's data file)
        hodmods.Mods.music_zones = musiczones.computed(marketplace(cfg), cfg.get("exe")) if "behaviour" in feats else None   # (read by
        # the classmethod behaviour_mods: on the class, not this instance)
        behaviour = HODMODS.write_behaviour(act, cfg.get("content_root"),
                                            os.path.dirname(gamepaths.game_exe(cfg["exe"])),
                                            installed, cfg=cfg) if "behaviour" in feats else ""   # (installed: the computed
        # data files, {"computed": feature id}: the host Nathan's dss-text from his package's number)
        kinds.write_files(HODMODS.feature_root(), kd["texts"])   # (every start: no stale table is left to read)
    except OSError as e:
        raise chapterpack.PackError("the game was not started: the game mods' feature settings could not be "
                                    "written (%s)" % e) from None
    env = {}   # (what this start sets; start_env() takes the other game mod variables out)
    env.update({v: "1" for v in feats.values() if v not in (hodmod.HUB_VAR, hodmod.BEHAVIOUR_VAR)})   # (the HoD
    # proxy's features: only this start's)
    if hub:   # (the feature hub's: their ids, and the folder of their settings files)
        env[hodmod.HUB_VAR] = ",".join(hub)
        env[hodmod.HUB_DATA_VAR] = hub_data
    aot_notes = []
    if behaviour:   # (the behaviour engine's mods, in load order; their files in HOD_FEATURE_DATA\behaviour\<id>\)
        env[hodmod.BEHAVIOUR_VAR] = behaviour
        env[hodmod.HUB_DATA_VAR] = HODMODS.feature_root()
        aot = start_aot(HODMODS.feature_root(), behaviour.split(","), aot_notes)
        if aot:
            env[aotcache.AOT_VAR] = aot
    if kd["texts"]:   # (the kind files, read from HOD_FEATURE_DATA\kinds\)
        env[hodmod.HUB_DATA_VAR] = HODMODS.feature_root()
    ov_style = overlaystyle.overlay_style_env(_load("config.json", {}))   # (Settings > Overlay text; None: all default)
    if ov_style:
        env[overlaystyle.VAR] = ov_style
    if redirects:
        env["HOD_REDIRECTS"] = redirects
    if high:   # (the proxy's chapters feature: no settings file; its store sits beside the game save)
        env[hodmod.HUB_VAR] = ",".join([x for x in (env.get(hodmod.HUB_VAR) or "").split(",") if x] + ["chapters"])
    if long_list:   # (stage-list-99: host-side, no settings file; the proxy grows Select a Chapter at its boot)
        env[hodmod.HUB_VAR] = ",".join([x for x in (env.get(hodmod.HUB_VAR) or "").split(",") if x] + ["stage-list-99"])
    roster_lines = roster_plan["lines"] if roster_plan else []
    if roster_lines:
        env[hodmod.HUB_VAR] = ",".join([x for x in (env.get(hodmod.HUB_VAR) or "").split(",") if x] + ["roster"])
        env[hodmod.HUB_DATA_VAR] = HODMODS.feature_root()
    dev_feats = [x for x in (os.environ.get("HOD_DEV_FEATURES") or "").split(",") if x]   # (dev test builds only: a hub
    if dev_feats:   # feature of a dev proxy no mod names, e.g. netprobe [hodsense kit mi_mirror_rate]; unset: nothing)
        env[hodmod.HUB_VAR] = ",".join([x for x in (env.get(hodmod.HUB_VAR) or "").split(",") if x] + dev_feats)
    bench_rows = {}
    save_notes = remap_saves(cfg, pkgs, bench_rows)   # (last: a refused start never rewrites the save)
    if roster_lines:   # (with the benched characters' rows of the save written last: one profile's, §7)
        newest = max(bench_rows.values(), key=lambda v: v["mtime"], default={"rows": {}})
        try:
            roster.write(HODMODS.feature_root(), roster_lines, newest["rows"])
        except OSError as e:
            raise chapterpack.PackError("the game was not started: the character roster could not be written (%s)"
                                        % e) from None
    save_notes = ([HODMODS.store_note] if HODMODS.store_note else []) + list(getattr(HODMODS, "store_newer", [])) + save_notes
    save_notes = kd["notes"] + aot_notes + save_notes + (roster_plan["notes"] if roster_plan else []) + title_notes
    return {"act": act, "env": env, "feats": feats, "off": off, "also": also, "save_notes": save_notes,
            "kinds": kd["summary"]}


AOT_CACHE = os.path.join(DATA, "aotcache")   # (the compiled WASM tier's cache: in the tools' own data, portable)


def start_aot(feature_root, mod_ids, notes, cache=None, tools=None):
    """The compiled WASM tier (hodlib/aotcache.py, WASM_LOADTIME_COMPILE.md C3): preps and compiles this start's WASM
    scripts into the cache -> the folder for HOD_WASM_AOT_DIR, or "" (no WASM script, no tools, or the cache can't be
    written: every script on wasm3). notes gets one line per script left on wasm3 or compiled again."""
    scripts = aotcache.start_scripts(feature_root, mod_ids)
    tools = tools or aotcache.find_tools()
    if not tools:   # (no tools shipped: quietly wasm3, as before C3)
        return ""
    cache = cache or AOT_CACHE
    try:
        lines = aotcache.prepare(cache, scripts, notes.append, tools)
    except Exception as e:   # (never a refused start: every script on wasm3)
        notes.append("compiled WASM tier: %s (%s): every WASM script runs on wasm3" % (
            "its cache could not be written" if isinstance(e, OSError) else "an error", e))
        return ""
    return os.path.abspath(cache) if lines else ""


def start_env(env_add, base=None):
    """The environment of a start: `base` (os.environ) without any game mod variable of an earlier start, plus this
    start's (start_setup()["env"])."""
    env = {k: v for k, v in (os.environ if base is None else base).items() if k not in hodmod.FEATURES.values() and
           k not in ("HOD_REDIRECTS", hodmod.HUB_DATA_VAR, hodmod.HUB_VAR, aotcache.AOT_VAR, overlaystyle.VAR)}
    env.update(env_add)
    return env


_LAST_START = {}   # (the last Play from this Mod Loader: its command and game variables, for Start Instance 2-6)
_INSTANCES = {}   # (instance number -> its process from this Mod Loader: one start each while it runs)


def _instance_running(n):
    p = _INSTANCES.get(int(n))
    return p is not None and p.poll() is None


def launch_instance(n):
    """Start Instance n (2-6): the same game program as the last Play, with the instance's own folder and options
    (instances.py). The game mods are the ones of that Play; instance 1 must be running."""
    cfg = config()
    if not _LAST_START or not game_running():
        raise chapterpack.PackError("start the game with Play first (instance 1), then the other instances")
    if not gamepaths.same_file(_LAST_START["exe"], cfg.get("exe")):
        raise chapterpack.PackError("the game in Settings changed since Play: press Play again")
    cmd = _LAST_START["cmd"]
    if not cmd or os.path.basename(cmd[0]).lower() != "harmonyrecomp.exe":
        raise chapterpack.PackError("instances need the game program itself (harmonyrecomp.exe), not a launcher")
    old = _INSTANCES.get(int(n))
    if old is not None and old.poll() is None:
        raise chapterpack.PackError("instance %s is running already (close its window first)" % n)
    sets = instances.settings(_load)
    try:   # (playing in a Steam room: the instance is a local guest there, with its own place: STEAM_TUNNEL_SPEC 8.6)
        slot = ONLINE.guest_slot(int(n))
    except RuntimeError as e:
        raise chapterpack.PackError("instance %s was not started: %s" % (n, e)) from None
    try:
        try:
            folder = instances.prepare(DATA, int(n), cfg["exe"], cfg["content_root"], sets["own_pads"])
        except (instances.InstanceError, OSError) as e:
            raise chapterpack.PackError("instance %s was not started: %s" % (n, e)) from None
        env = start_env(instances.start_env(_LAST_START["env"], int(n), folder, sets))
        try:   # (the files mods make in official packages, named through the instance's own user folder; its own
            # copy of the game mod data, whose mod saves are the instance's own)
            env = instances.redirects_env(env, int(n), folder, cfg["content_root"])
            env = instances.features_env(env, int(n), folder, cfg["content_root"])
        except OSError as e:
            raise chapterpack.PackError("instance %s was not started: its game mod files: %s" % (n, e)) from None
        # (its own saves in this start's numbers, as Play's are: a moved item or a reseated character)
        bench = {}
        notes = remap_saves(cfg, packages(cfg), bench, root=os.path.join(folder, "user"))
        try:   # (its roster.txt with its own benched characters' rows, never Play's: CHARACTER_ROSTER_DESIGN §7)
            instances.roster_rows(folder, bench)
        except OSError as e:
            raise chapterpack.PackError("instance %s was not started: the character roster could not be written (%s)"
                                        % (n, e)) from None
        if slot:
            vals, more = ONLINE.guest_values(int(n), slot, gamepaths.game_config_path(cfg["exe"]))
            steamtunnel.set_values(os.path.join(folder, "harmonyrecomp.toml"), vals)
            env.update(more)
        i_cmd = instances.start_cmd(cmd, folder)
        _INSTANCES[int(n)] = procs.start_detached(i_cmd, cwd=gamepaths.launch_cwd(cmd), env=env)
    except BaseException:
        if slot:
            ONLINE.guest_gone(int(n))
        raise
    # (Play's game mods kept in this game too, by a session of its own on its own process: the Survival arena, stage
    # times, module writes... which only go in while the loader watches that game)
    HODMODS.after_instance(int(n), cfg, _LAST_START.get("act") or [], _INSTANCES[int(n)].pid)
    if slot:
        return {"msg": "starting instance %s as a local guest in your Steam room (%s; its window title ends with "
                       "\"Instance %s\"): use Search in its online menu to find the team" % (n, steamtunnel.VIP % slot, n),
                "folder": folder, "address": steamtunnel.VIP % slot}
    note = "; ".join([instances.online_note(cfg["exe"])] + notes).strip("; ")
    return {"msg": "starting instance %s (its window title ends with \"Instance %s\"; it joins instance 1's room by "
                   "its code, F6 > Online)%s" % (n, n, "; " + note if note else ""), "folder": folder}


def copy_instance_saves(n):
    """Settings > Instances' "Copy my saves to instance n": the player's saves and mod saves replace the instance's own
    (its old ones kept in loader_data/instances/<n>/old-saves). Every game closed (a save being written is never
    copied half)."""
    from hodlib import modstores
    cfg = config()
    if not cfg.get("content_root"):
        raise chapterpack.PackError("choose the game in Settings first")
    p = _INSTANCES.get(int(n))
    user = os.path.join(DATA, "instances", str(int(n)), "user")
    if (p is not None and p.poll() is None) or modstores.game_running() or             (os.path.isdir(user) and modstores.lock_held(user)):
        raise chapterpack.PackError("close the games first (Play's and the instances'): saves are copied only while "
                                    "no game runs")
    try:
        r = instances.copy_saves(DATA, int(n), cfg["content_root"], time.strftime("%Y%m%d-%H%M%S"))
    except (instances.InstanceError, OSError) as e:
        raise chapterpack.PackError("your saves were not copied to instance %s: %s" % (n, e)) from None
    return {"msg": "your saves and mod saves are now instance %s's (%d profile%s)%s" % (
        n, len(r["profiles"]), "" if len(r["profiles"]) == 1 else "s",
        "; its old ones are in %s" % r["backup"] if r["backup"] else ""), "backup": r["backup"]}


def launch_game(pressed=None, anyway=False):
    """pressed: when the Start press was (a start that waited for a build keeps its own press time). anyway: start
    even when an installed chapter needs a game mod that is off (start_setup's allow_unmet; the online launch only)."""
    cfg = config()
    if not (cfg.get("exe") and cfg.get("content_root")):
        raise chapterpack.PackError("choose the game in Settings first")
    global _WATCHER
    if _WATCHER is not None and _WATCHER.is_alive():   # (requests come one at a time, under LOCK)
        raise chapterpack.PackError("the game is being started and checked already")
    _wait_cancel()   # (this press replaces any start still waiting; its own result is what the page shows)
    token = None
    if not game_running() and (_PKG_DIRTY[0] or _pkg_in_use(cfg)):   # (game mods' own packages in place first: then
        #                                                                  checked and listed with the rest)
        bad = []
        token = _wait_arm(pressed, anyway)   # (armed before the sync, so a build that ends during it starts the game once
        try:                         # this request lets go of LOCK)
            hodmod_packages_sync(cfg, bad)
        except BaseException:
            _wait_cancel(token)
            raise
        if bad and not all(b in _PKG_BUILDING for b in bad):
            _wait_cancel(token)
        if bad and all(b in _PKG_BUILDING for b in bad):   # (only host libraries being built: the start waits for
            #                                               them, and goes ahead when they end: _start_after_build)
            with _WAIT_LOCK:   # (the check and the message together: /api/state cancels outside LOCK)
                current = _WAIT["token"] is token
                if current:
                    _wait_note(_WAIT["pressed"])
                    _launch_set(state="waiting", msg="waiting for a build on this PC, then the game starts by itself "
                                "(%s; any change in the Mod Loader cancels it)" % "; ".join(bad), missing=[], found=[],
                                time=time.time())
            if not current:   # (called off during the sync: the game was seen running)
                raise chapterpack.PackError("the game was not started: " + (LAUNCH.get("msg") or "Start was called off"))
            return dict(LAUNCH)
        if bad:
            raise chapterpack.PackError("the game was not started: " + "; ".join(bad))
    if token is not None:
        _wait_cancel(token)   # (no build to wait for: this press starts now, or is refused)
    problems, expect = check_installed(cfg)
    if problems:
        raise chapterpack.PackError("the game was not started: " + "; ".join(problems))
    busy = [m["title"] for m in HODMODS.list(cfg) if m["enabled"] and (HODMODS.jobs.view(m["id"]) or {}).get("state") == "running"]
    if busy:
        raise chapterpack.PackError("the game was not started: the Mod Loader is still taking files out for, or "
                                    "making the files of, %s" % ", ".join(busy))
    if game_running():
        on = HODMODS.active(HODMODS.list(cfg))
        _launch_set(state="checking", msg="the game is already running: checking its chapter list" +
                    (" (game mods go in when the game is started from here: close it first)" if on else ""),
                    missing=[], found=[], time=time.time())
    else:
        backup_notes = start_save_backup(cfg)   # (before start_setup: its save remap writes the save)
        st = start_setup(cfg, allow_unmet=anyway)
        st["save_notes"] = backup_notes + list(st.get("save_notes") or [])
        act, feats, off, also = st["act"], st["feats"], st["off"], st["also"]
        paths = dict(gamepaths.detect())
        same = gamepaths.same_file(paths.get("exe"), gamepaths.game_exe(cfg["exe"]))
        if same:
            paths["content_root"] = cfg["content_root"]
        else:   # (a game chosen in Settings: its own folders)
            paths = {"exe": cfg["exe"], "content_root": cfg["content_root"], "game_data": game_data_dir(cfg), "layout": "player"}
        cmd = gamepaths.launch_command(paths)
        if not cmd or not (os.path.isfile(cmd[0]) or shutil.which(cmd[0])):
            raise chapterpack.PackError("harmonyrecomp.exe was not found: check Settings")
        env = start_env(st["env"])
        i_env, i_args = instances.play_extras(instances.settings(_load), cfg["exe"])   # (instance 1: device, pad)
        env.update(i_env)
        if cmd and os.path.basename(cmd[0]).lower() == "harmonyrecomp.exe":
            cmd = cmd + i_args
        _LAST_START.update(cmd=list(cmd), env=dict(st["env"]), exe=cfg["exe"], content_root=cfg["content_root"],
                           act=list(act))
        proc = procs.start_detached(cmd, cwd=gamepaths.launch_cwd(cmd), env=env)   # (outlives the loader, and HoD Tools.exe)
        HODMODS.after_start(cfg, act, procs.find_pid)
        loud = no_pefile_note(cfg)
        if loud:
            print("WARNING: " + loud, flush=True)
        # (keep the loader open only for mods it puts in while the game runs: values for game modules or their code
        # libraries, at each stage start; a mod that goes in as the game starts needs nothing more from it)
        stay = [m["title"] for m in act if m["check"]["plan"].get("modules") or m["check"]["plan"].get("early_lib")
                or (m["check"]["plan"].get("stage_time") and getattr(HODMODS.session, "stage_limits", True))
                or m["check"]["plan"].get("survival_arena")]   # (stage_time: only while a chapter has its own time
        # limit; Enhanced Level Editor Features carries it for every start since 2026-12-06)
        _launch_set(state="starting", alert=loud, msg="starting the game: your chapters are checked once it reaches its main menu" +
                    (" (game mods: %s%s)" % (", ".join(m["title"] for m in act),
                                             "; keep the Mod Loader open while you play: it puts %s in as stages load"
                                             % ", ".join(stay) if stay else "") if act else "") +
                    "".join("; %s is off for this start: %s" % (chapterpack.NEEDABLE_HODMODS.get(f, f),
                            "its game mod also needs a feature that is off" if f in also else
                            "this tools' HoD proxy can't run it"
                            if hodmod.proxy_checked(f) and not HODMODS.hub_ready(f) else
                            "this tools' HoD proxy is not next to the game") for f in off) +
                    "".join("; " + n for n in st.get("save_notes") or ()),
                    missing=[], found=[], time=time.time(),
                    kinds=st.get("kinds") or [])   # (the merged kind tables of this start, for the debug list)
    _WATCHER = threading.Thread(target=_watch_launch, args=(cfg, expect), daemon=True)
    _WATCHER.start()
    return dict(LAUNCH)


def _lobby_screen(exe_name):
    """The game's lobby screen (dev_unlock_lib.LOBBY_SCREEN: 0 title and logos, 2 main menu, 3 Single Player, 4 in a
    stage), or None when it can't be read."""
    import dev_unlock_lib
    try:
        k32, h = dev_unlock_lib.open_process(dev_unlock_lib.find_pid(exe_name))
        try:
            v = dev_unlock_lib.read_guest(k32, h, dev_unlock_lib.LOBBY_SCREEN, 1)[0]
            return v if v <= 4 else None   # (anything else: not the lobby byte in this build)
        finally:
            k32.CloseHandle(h)
    except (Exception, SystemExit):   # noqa: BLE001  (find_pid exits when the game isn't there)
        return None


def _watch_launch(cfg, expect, limit=900, every=2.0, hold=20.0):
    """After the start: our package folders still there, and every installed chapter in the game's own list."""
    import dev_unlock_lib   # (reads the running game's memory; tools/ is on the path)
    want = {s: e["title"] for e in expect for s in e["stages"]}
    # The game lists the base chapters first and adds the DLC ones a moment later. The list is complete once it has
    # every installed official chapter and holds still for a few looks. An official package the game drops or can't
    # load would never come, so a list still short of one is complete once it has held still for `hold` seconds (and,
    # without official DLC chapters, after half that: character and music packs add none).
    official = {p["folder"]: {s["stage"].lower() for s in p["stages"]} for p in packages(cfg) if p["kind"] == "official"}
    every_official = set().union(*official.values())
    quiet, patient = (2 if every_official else max(2, int(hold / 2 / every))), max(2, int(hold / every))
    mk, t0, seen, last, same = marketplace(cfg), time.time(), False, None, 0
    title_t0 = None   # (when the base chapters were first in the list)
    exe_name = gamepaths.game_exe(cfg.get("exe")) or "harmonyrecomp.exe"   # (never the launcher; its full path: never another install's game)
    while time.time() - t0 < limit:
        time.sleep(every)
        try:
            dev_unlock_lib.find_pid(exe_name)
            running = True
        except (Exception, SystemExit):   # noqa: BLE001  (find_pid exits when the game isn't there)
            running = False
        if not running:
            if seen:
                return _launch_set(state="closed", msg="the game was closed before its chapter list was ready: chapters not checked")
            if time.time() - t0 > 180:   # (a first start can run a setup step before the game itself)
                return _launch_set(state="error", msg="the game did not start within 3 minutes (see its window or logs)")
            continue
        seen = True
        gone = [e for e in expect if not os.path.isdir(os.path.join(mk, e["name"]))]
        if gone:
            return _launch_set(state="error", missing=[s for e in gone for s in e["stages"]], found=[],
                               msg="the game deleted %s as it started (a build that removes DLC it did not build): close it, "
                                   "install them again here, then start the game from here" % ", ".join(e["title"] for e in gone))
        try:
            entries = dev_unlock_lib.stage_list(exe_name)
        except (Exception, SystemExit):   # noqa: BLE001  (not built yet: the title screen)
            entries = []
        names = {n.lower() for _, n in entries}
        # The list is judged only from the main menu on (LOBBY_SCREEN 2+): at the title the game may still be adding the
        # DLC chapters and a list that holds still there is not the whole one. (A screen that can't be read: as before.)
        screen = _lobby_screen(exe_name)
        based = sum(1 for c, _ in entries if 1 <= c <= 6) >= 6
        if based and title_t0 is None:
            title_t0 = time.time()
        # (a screen that reads "title" for 3 minutes after the base chapters came may be one this build keeps elsewhere:
        # the list is judged then anyway, as before this wait)
        at_title = screen is not None and screen < 2 and not (title_t0 and time.time() - title_t0 > 180)
        if not based or at_title:
            _launch_set(state="checking", msg="the game is running: your chapters are checked once it reaches its main menu")
            last, same = None, 0
            continue
        same = same + 1 if names == last else 1
        last = names
        unlisted = sorted(every_official - names)
        waiting = unlisted or any(s.lower() not in names for s in want)   # (chapters may still be coming)
        if same < (patient if waiting else quiet):   # (unchanged over a few looks: it is built)
            continue
        note = ""
        if unlisted:   # (official DLC the game did not take: deleted as it started, or not loadable)
            dropped = sorted(os.path.basename(f) for f in official if not os.path.isdir(f))
            note = " (the game did not list %d official DLC chapter%s: %s%s%s)" % (
                len(unlisted), "" if len(unlisted) == 1 else "s", ", ".join(unlisted[:6]), ", …" if len(unlisted) > 6 else "",
                "; deleted as it started: " + ", ".join(dropped) if dropped else "")
        found = [s for s in want if s.lower() in names]
        missing = [s for s in want if s.lower() not in names]
        if missing:
            return _launch_set(state="error", missing=missing, found=found,
                               msg="not in the game's chapter list: %s. Close the game, install them again here, then start "
                                   "it from here%s" % (", ".join("%s (%s)" % (want[s], s) for s in missing), note))
        return _launch_set(state="ok", missing=[], found=found,
                           msg=(("all %d of your chapters are in the game" % len(found)) if found else
                                "the game is running (no chapters of yours installed)") + note)
    _launch_set(state="timeout", msg="the game did not reach its main menu within 15 minutes: chapters not checked")


def state(running=None, sync=True):
    cfg = config()
    st = {"configured": bool(cfg.get("exe") and cfg.get("content_root")), "config": cfg, "max_stages": max_stages(),
          "top_chapter": top_chapter(),
          "reserved": RESERVED, "base": BASE_CHAPTERS, "game_running": game_running() if running is None else running,
          "prunes_dlc": gamepaths.prunes_unlisted_dlc(cfg.get("exe")), "prune_note": gamepaths.PRUNE_NOTE}
    with _LAUNCH_LOCK:
        st["launch"] = dict(LAUNCH)

    if st["prunes_dlc"] and st["configured"]:
        try:   # (put right on every look: after that game was updated, its new list lacks our packages)
            gamepaths.keep_listed(cfg["exe"], marketplace(cfg))
        except OSError as e:
            from hodlib import enemyproxy
            if not isinstance(e, enemyproxy.SyncError):   # (module problems are reported under enemy_modules below)
                st["prune_note"] = gamepaths.PRUNE_NOTE + " (the list can't be written now: %s)" % e
    # DLC package files named over 42 characters: that build deletes and unpacks them again at every start
    # (gamepaths.long_dlc_names); the page offers to rename them (/api/dlc/fix_names).
    st["dlc_long_names"], st["dlc_long_note"], st["dlc_long_error"] = [], gamepaths.LONG_NAME_NOTE, ""
    if st["prunes_dlc"] and st["configured"]:
        try:   # (a list or folder that can't be read now never stops the page)
            st["dlc_long_names"] = gamepaths.long_dlc_names(cfg["exe"], game_data_dir(cfg))
        except (OSError, ValueError) as e:
            st["dlc_long_error"] = "DLC package names could not be checked (%s)" % e
    st["dlc_diag"] = {}   # why an official package isn't seen: {number: {code, title, text}} (hodlib/dlcdiag.py)
    if st["configured"]:
        try:
            st["dlc_diag"] = {str(n): d for n, d in dlcdiag.diagnose(cfg["exe"], cfg["content_root"], game_data_dir(cfg)).items()}
        except Exception as e:  # noqa: BLE001  (a diagnosis that fails never stops the page; its codes are left out)
            st["dlc_diag"] = {"error": str(e)}
    if st["configured"]:   # cloned enemies' modules and the HoD proxy next to the game (also after installs/removals)
        from hodlib import enemyclone, enemyproxy
        try:
            p = enemyproxy.sync(cfg["exe"], marketplace(cfg))
        except OSError as e:
            try:
                p = dict(enemyproxy.plan(cfg["exe"], marketplace(cfg)), problems=[str(e)])
            except Exception:  # noqa: BLE001  (what made the sync fail makes the plan fail too: the message is enough)
                try:
                    prof = enemyproxy.runtime_of(cfg["exe"])[1]
                except OSError:
                    prof = None
                p = {"profile": prof, "modules": [], "problems": [str(e)]}
        # (what loader.js checks before planning in a chapter with enemy modules: the game's recomp, the clone
        # layout, and the guest addresses the installed chapters' modules use)
        try:   # (host libraries built on this PC: a build in the cache or being built is a note, not a problem)
            p["problems"], em_notes = host_library_notes(cfg, p)
        except Exception:  # noqa: BLE001  (never stops the page: the problems stay as they are)
            traceback.print_exc()
            em_notes = []
        st["enemy_modules"] = {"problems": p["problems"], "notes": em_notes, "profile": p["profile"], "layout": enemyclone.LAYOUT,
                               "installed": [{"name": i["name"], "image_base": "0x%08X" % i["image_base"],
                                              "package": os.path.basename(f), "play": enemyproxy.is_play_copy(f)}
                                             for f, i, _ in p["modules"]]}
        try:   # (every installed package's modules for this game, used or not: what finalize checks a new one against)
            st["enemy_modules"]["present"] = [
                {"name": i["name"], "image_base": "0x%08X" % i["image_base"], "package": os.path.basename(f),
                 "play": enemyproxy.is_play_copy(f)} for f, i, _ in enemyproxy.package_modules(marketplace(cfg), p["profile"])
            ] if p.get("profile") else []
        except OSError:
            st["enemy_modules"]["present"] = None   # (unknown: chapters with enemy modules are refused until it reads)
    mods = _load("mods.json", [])
    from hodlib.version import VERSION
    st["version"] = VERSION
    st["capabilities"] = hodmod.CAPABILITIES
    st["hodmod_session"] = HODMODS.status()
    st["instance_sessions"] = HODMODS.instance_status()   # (Start Instance 2-6's games: {"n": {patch id: status}})
    st["window"] = {"supported": gamepaths.window_support(cfg.get("exe")), "mode": gamepaths.window_mode(cfg.get("exe")),
                    "default": gamepaths.WINDOW_DEFAULTS.get(gamepaths.build_family(cfg.get("exe"))),
                    "file": gamepaths.game_config_path(cfg.get("exe"))}
    st["overlay_style"] = {"style": overlaystyle.clean(_load("config.json", {}).get("overlay_style")),   # (Settings > Overlay text)
                           "fonts": overlaystyle.FONTS, "defaults": overlaystyle.default_style(),
                           "min": overlaystyle.PCT_MIN, "max": overlaystyle.PCT_MAX}
    st["save_backups"] = {"keep": savebackups.keep_count(DATA), "folder": savebackups.folder(DATA),
                          "count": len(savebackups.automatic(DATA))}   # (the backups made before each start)
    if not st["configured"]:
        st.update(slots=[], mods=[], free_packages=[], stage_count=0, hodmods=[], music_packs=[],
                  overlaps={"pairs": [], "count": 0, "refused": 0, "notes": []},
                  profiles={"profiles": [], "current": None, "ext": profiles.EXT})
        return st
    try:   # (game files an older Mod Loader wrote a mod's version of: the game's own back at the first look with the
        # game closed, before the list is made; the ones it can't put back go in the page's banner)
        st["game_file_notes"] = (list(getattr(HODMODS, "file_notes", None) or []) if st["game_running"] else
                                 HODMODS.check_files_once(cfg))
    except Exception as e:  # noqa: BLE001  (never stops the page: tried again at the next change or start)
        traceback.print_exc()
        st["game_file_notes"] = ["the game's files could not be checked for mods' versions (%s)" % e]
    mods_now, stack_now = HODMODS.scan(cfg)
    if sync and not _IN_SYNC[0] and st["configured"] and not st["game_running"] and (
            _PKG_DIRTY[0] or hodmod_packages_differ(cfg, mods_now)):
        try:   # (changed while it ran, a new mod file, or the folders changed outside: put right on the next look)
            hodmod_packages_sync(cfg)
        except Exception:  # noqa: BLE001  (told at the next start, which syncs again)
            traceback.print_exc()
    st["hodmod_package_notes"] = list(_PKG_NOTES)
    st["hodmods"] = HODMODS.public(mods_now)
    pk = packages(cfg)
    used = {p["package"] for p in pk}
    installed = {}   # loader mod id -> package entry
    for p in pk:
        if p["kind"] == "mod" and p["mod"] and p["mod"].get("loader_id"):
            installed[p["mod"]["loader_id"]] = p
    slots = [{"chapter": c, "entries": []} for c in range(1, TOP_CHAPTER + 1)]   # (33-99: shown when used)
    for c in range(1, BASE_CHAPTERS + 1):
        slots[c - 1]["entries"].append({"kind": "base", "title": "Base game chapter %d" % c})
    stage_count = BASE_CHAPTERS
    for p in pk:
        for s in p["stages"]:
            stage_count += 1
            e = {"kind": p["kind"], "title": p["title"], "package": p["package"], "folder": p["name"]}
            if p["kind"] == "mod" and p["mod"]:
                e["mod_id"] = p["mod"].get("loader_id")
            if 1 <= s["chapter"] <= TOP_CHAPTER:
                slots[s["chapter"] - 1]["entries"].append(e)
    for c in range(BASE_CHAPTERS + 1, RESERVED + 1):
        if not slots[c - 1]["entries"]:
            slots[c - 1]["entries"].append({"kind": "reserved", "title": "Official DLC chapter %d (not installed)" % c,
                                            "package": dlcdiag.CHAPTER_PACKAGES.get(c)})
            stage_count += 1
    if not slots[chapterpack.EDITOR_CHAPTER - 1]["entries"]:   # (taken by the editor's test copy while it is installed)
        slots[chapterpack.EDITOR_CHAPTER - 1]["entries"].append(
            {"kind": "editortest", "title": "Kept for the level editor's Play (package %d)" % chapterpack.EDITOR_PACKAGE})
        stage_count += 1   # (no mod can have it: count it like the official DLC's kept slots)
    out_mods = []
    for m in mods:
        info = dict(m)
        try:
            info.update(chapterpack.read_manifest(m["path"]))
            info["ok"] = True
            info["no_uuid"] = chapterpack.no_uuid_notes(info)   # (legacy: a warning, user 2026-12-06)
        except Exception as e:  # noqa: BLE001  (a damaged or missing file shows as such in the list)
            info.update(ok=False, error=str(e), title=info.get("title") or os.path.basename(m.get("path", "?")))
        info["exists"] = os.path.exists(m.get("path", ""))
        info["needs_sound_heap_mib"] = int(info.get("needs_sound_heap_mib") or 16)   # (-1: too large for any size)
        if info.get("needs_rom"):   # (2026-12-05: enemies drawn from the player's ROM: is it on this PC, ownrom.py)
            from hodlib.scratch import ownrom
            info["rom_needs"] = ownrom.pack_status(m["path"])
        p = installed.get(m["id"])
        # (installed, but its file was made again since: Install puts the new one in at the same numbers)
        info["replaced"] = bool(p and info["ok"] and _update_ready(info, p["mod"]))
        info["installed"] = {"chapter": p["stages"][0]["chapter"] if p["stages"] else 0, "package": p["package"],
                             "stages": len(p["stages"])} if p else None
        out_mods.append(info)
    stage_names = {s["stage"].lower() for p in pk for s in p["stages"]}
    # (the numbers online play sees first, above the official DLC's: 17-31, then 1-16; then those that still show a
    # name of their own, 32-63; then 64-99)
    on = chapterpack.ONLINE_PACKAGES
    safe = set(customenemies.PREFERRED_PACKAGES)   # (custom enemies take these first: ordinary levels take them last)
    order = [n for n in range(17, on + 1) if n not in safe] + [n for n in range(1, 17) if n not in safe] + \
        sorted(safe, reverse=True) + list(range(on + 1, chapterpack.NAMED_PACKAGES + 1)) + \
        list(range(chapterpack.NAMED_PACKAGES + 1, MAX_PACKAGES + 1))
    free = [n for n in order if n not in used and n not in OFFICIAL_PACKAGES
            and n != chapterpack.EDITOR_PACKAGE and ("stage%02d_00" % n) not in stage_names]
    low = [n for n in free if n <= chapterpack.NAMED_PACKAGES]
    if low and not any(p["kind"] == "titles" for p in pk):   # (the last free number below 64 is kept for the titles
        free.remove(low[-1])                                 # package a chapter in 64-99 needs: titlepack.py, F4)
    st.update(slots=slots, mods=out_mods, stage_count=stage_count, free_packages=free)
    st["music_packs"] = music_state(cfg, pk)
    # (the conflict view: what the game mods that are on, and the installed music packs, both touch; informational
    # only, it never blocks Start: modloader/conflicts.py)
    try:
        st["overlaps"] = conflicts.overlaps(mods_now, stack_now, st["music_packs"])
    except Exception as e:  # noqa: BLE001  (informational: never stops the page)
        st["overlaps"] = {"pairs": [], "count": 0, "refused": 0, "notes": ["mods could not be compared (%s)" % e]}
    try:   # (mod profiles: named sets of game mods; an unreadable file shows none)
        st["profiles"] = profiles.summary(PROFILES, mods_now)
    except Exception as e:  # noqa: BLE001
        st["profiles"] = {"profiles": [], "current": None, "ext": profiles.EXT, "error": str(e)}
    try:   # (the Survival arena game mod's row: the installed chapters that are arenas, and the player's pick)
        st["survival_arenas"] = survivalarena.loader_state(marketplace(cfg), DATA)
    except Exception:  # noqa: BLE001  (unreadable folders: the row shows no picker)
        st["survival_arenas"] = None
    try:   # (an estimate: whatever goes wrong in it must not take the rest of the page's state with it)
        st["sound"] = sound_state(cfg, pk, out_mods)
    except Exception:  # noqa: BLE001
        st["sound"] = None
    st.update(packages=package_table(pk, stage_names), other_dlc=other_dlc(pk), max_packages=MAX_PACKAGES,
              named_packages=chapterpack.NAMED_PACKAGES, online_packages=chapterpack.ONLINE_PACKAGES,
              editor_chapter=chapterpack.EDITOR_CHAPTER, editor_package=chapterpack.EDITOR_PACKAGE,
              custom_enemy_packages=list(customenemies.SAFE_PACKAGES),   # (levels with custom enemies fit only these)
              custom_enemy_preferred=list(customenemies.PREFERRED_PACKAGES),   # (tried first; ordinary levels: last)
              custom_enemy_packages_text=customenemies.packages_text(),
              official_names={str(n): t for n, t in gamepaths.OFFICIAL_NAMES.items()},
              # numbers another package's stage name takes (an install at NN is named stageNN_00)
              blocked_numbers=sorted({n for n in range(1, MAX_PACKAGES + 1) for p in pk
                                      if p["package"] != n and ("stage%02d_00" % n) in {s["stage"].lower() for s in p["stages"]}}))
    return st


def _what(p):
    if p["kind"] == "official":
        return ("chapter" if p["stages"] else "character pack" if p["package"] in CHARACTER_PACKS
                else "music pack" if p["package"] in MUSIC_PACKS else "DLC")
    if p["kind"] == "music":
        return "music pack"
    if p["kind"] == "hodmod":
        return "game mod package"
    if p["kind"] == "titles":
        return "the Mod Loader's chapter titles (packages 64-99)"
    if p["kind"] == "editor":
        proj = _load_abs(os.path.join(p["folder"], "editor_project.json")) or {}
        return "editor test chapter" if proj.get("id") == chapterpack.EDITOR_TEST_ID else "editor level"
    return "mod-loader chapter"


def package_table(pk, stage_names):
    """Every package number 1-99: what uses it (two packages on one number are marked shared), or that the official
    DLC keeps it, or that another package's stage name blocks it, or that it is free. Numbers outside 1-99 last."""
    by_number = {}
    for p in pk:
        by_number.setdefault(p["package"], []).append(p)
    rows = []
    for n in list(range(1, MAX_PACKAGES + 1)) + sorted(k for k in by_number if not 1 <= k <= MAX_PACKAGES):
        ps = by_number.get(n, [])
        for p in ps:
            kept = (n in OFFICIAL_PACKAGES and p["kind"] != "official") or \
                (n == chapterpack.EDITOR_PACKAGE and _what(p) != "editor test chapter")
            rows.append({"package": n, "kind": p["kind"], "title": p["title"], "folder": p["name"],
                         "mod_id": (p["mod"] or {}).get("loader_id") if p["kind"] == "mod" else None,
                         "what": _what(p) + (" (on a kept number)" if kept else ""),
                         "chapters": sorted({s["chapter"] for s in p["stages"]}), "shared": len(ps) > 1})
        if not ps:
            official, blocked = n in OFFICIAL_PACKAGES, ("stage%02d_00" % n) in stage_names
            editor = n == chapterpack.EDITOR_PACKAGE
            rows.append({"package": n, "kind": "kept" if official or editor else "blocked" if blocked else "free", "folder": "",
                         "chapters": [chapterpack.EDITOR_CHAPTER] if editor else [], "shared": False,
                         "title": "%s (not installed)" % gamepaths.OFFICIAL_NAMES[n] if official
                         else "Kept for the level editor's Play (chapter %d)" % chapterpack.EDITOR_CHAPTER if editor
                         else "free, but stage%02d_00 is used by another package" % n if blocked else "free",
                         "what": "kept for official DLC" if official else "editor" if editor else ""})
    return rows


def other_dlc(pk):
    """The official DLC without chapters (character and music packs), installed or not."""
    have = {p["package"]: p for p in pk if p["kind"] == "official"}
    out = []
    for n in sorted(CHARACTER_PACKS | MUSIC_PACKS):
        p = have.get(n)
        out.append({"package": n, "title": gamepaths.OFFICIAL_NAMES[n], "installed": bool(p), "folder": p["name"] if p else "",
                    "what": "character pack" if n in CHARACTER_PACKS else "music pack"})
    return out


# ---------------------------------------------------------------- changes
def _need_game_closed():
    if game_running():
        raise chapterpack.PackError("close the game first (it keeps its packages open)")


def track(path, copied):
    m = chapterpack.read_manifest(path)
    mods = _load("mods.json", [])
    for e in mods:
        if gamepaths.same_file(e["path"], path) or os.path.normcase(os.path.abspath(e["path"])) == os.path.normcase(os.path.abspath(path)):
            return e
    e = {"id": _orphan_id(m, {x["id"] for x in mods}) or uuid.uuid4().hex[:12], "path": os.path.abspath(path),
         "copied": copied, "title": m["title"], "added": time.strftime("%Y-%m-%d %H:%M:%S")}
    mods.append(e)
    _store("mods.json", mods)
    return e


def _editor_install_copy(path):
    """Whether a list entry's file is one the level editor's Install made (work/chapters): the editor keeps those
    entries itself, so a downloaded export never takes their place."""
    from hodlib import library
    return os.path.normcase(os.path.dirname(os.path.abspath(path or ""))) == \
        os.path.normcase(os.path.abspath(os.path.join(library.ROOT, "work", "chapters")))


def older_export(entry):
    """The installed list entry a just-added .hodchapter is a newer export of (the same level: its editor id), from
    another file: {"id", "title", "chapter", "package"}, else None. A browser saves a new download as "name (1)", so a
    level exported again comes in as a second entry, and its chapter is held by the first. (The page asks before
    replace_entry(): two levels can share an id, e.g. both made from the same example.)"""
    try:
        eid = chapterpack.read_manifest(entry["path"]).get("editor_id") or ""
    except Exception:  # noqa: BLE001  (unreadable: nothing to match)
        return None
    cfg = config()
    if not eid or not cfg.get("content_root"):
        return None
    entries = {e["id"]: e for e in _load("mods.json", [])}
    pk = packages(cfg)
    if any(p["kind"] == "mod" and (p["mod"] or {}).get("loader_id") == entry["id"] for p in pk):
        return None   # (an entry that is installed itself, added again: never folded into another chapter's entry)
    for p in pk:
        mod = p["mod"] or {}
        lid = mod.get("loader_id")
        if p["kind"] != "mod" or mod.get("editor_id") != eid or not lid or lid == entry["id"] or lid not in entries:
            continue
        if _editor_install_copy(entries[lid].get("path")):
            continue
        return {"id": lid, "title": p["title"], "chapter": p["stages"][0]["chapter"] if p["stages"] else 0,
                "package": p["package"]}
    return None


def replace_entry(new_id, old_id):
    """The installed entry old_id takes the file of entry new_id (a newer export of the same level), which leaves the
    list: the chapter keeps its package and chapter, and Install puts the new file in there ("to update"). A file the
    loader copied for the old entry goes. -> the old entry."""
    mods = _load("mods.json", [])
    new = next((e for e in mods if e["id"] == new_id), None)
    old = next((e for e in mods if e["id"] == old_id), None)
    if not new or not old or new is old:
        raise chapterpack.PackError("that mod is not in the list any more")
    if older_export(new) is None or older_export(new)["id"] != old_id:   # (checked again: the list may have changed)
        raise chapterpack.PackError("%s is not an installed export of the same level any more" % old.get("title", old_id))
    gone = old["path"] if old.get("copied") and not gamepaths.same_file(old["path"], new["path"]) else None
    old.update(path=new["path"], copied=new.get("copied", False), title=new.get("title") or old.get("title"),
               swapped=True)   # (an install from before pack hashes has none to compare: _pack_replaced goes by this)
    _store("mods.json", [e for e in mods if e["id"] != new_id])
    if gone and os.path.exists(gone) and not any(gamepaths.same_file(e["path"], gone) for e in mods if e["id"] != new_id):
        try:
            os.remove(gone)
        except OSError:
            pass
    return old


def _orphan_id(m, known):
    """The loader id of an installed mod made from this same pack that no list entry claims."""
    cfg = config()
    if not cfg.get("content_root"):
        return None
    same = ("title", "stage", "created", "editor_id", "package")
    for p in packages(cfg):
        mod = p["mod"] or {}
        if p["kind"] == "mod" and mod.get("loader_id") and mod["loader_id"] not in known and \
                all(str(mod.get(k, "")) == str(m.get(k, "")) for k in same):
            return mod["loader_id"]
    return None


def _need_roms(man, path, title):
    """(2026-12-05) A chapter whose enemies are drawn from the player's ROM installs only once that ROM is on this PC."""
    if man.get("needs_rom"):
        from hodlib.scratch import ownrom
        why = ownrom.pack_refusal(path, title)
        if why:
            raise chapterpack.PackError(why)


def chapter_rom(mod_id):
    """A chapter's card's "Choose your copy…": the player picks their ROM (the system's dialog) and the files its
    enemies use are taken from it into this PC's store (hodlib/scratch/ownrom.py). -> {ready, cancelled?}"""
    from hodlib.scratch import ownrom
    e = find_mod(mod_id)
    needs = [n for n in ownrom.pack_needs(e["path"]) if not ownrom.ready(n["own"])]
    if not needs:
        return {"ok": True, "ready": True}
    label = needs[0]["label"]
    p = browse("dump:" + str(needs[0]["kind"]))
    if not p:
        return {"ok": True, "cancelled": True}
    for n in needs:
        if n["label"] == label:
            try:
                ownrom.take(n["own"], p)
            except ownrom.RomError as ex:
                raise chapterpack.PackError("%s: %s" % (label, ex))
    return {"ok": True, "ready": not any(not ownrom.ready(n["own"]) for n in ownrom.pack_needs(e["path"]))}


def find_mod(mod_id):
    for e in _load("mods.json", []):
        if e["id"] == mod_id:
            return e
    raise chapterpack.PackError("that mod is not in the list any more")


def _sound_index(cfg, skip_names):
    """Music cue names and sound bank file names (lower case) -> where they are: the base game's and those of every
    installed package except the folders in `skip_names`. Music is found by cue name and wave banks by file name,
    in any case, so both must be unique in the game."""
    cues, banks, base = {}, {}, game_data_dir(cfg)
    dirs = ([(os.path.join(base, "data", "sound"), "the base game")] if base else []) + \
        [(os.path.join(p["folder"], "data", "sound"), p["title"]) for p in packages(cfg) if p["name"] not in skip_names]
    for d, where in dirs:
        for c in folder_cues(d):
            cues.setdefault(c.lower(), where)
        for f in os.listdir(d) if os.path.isdir(d) else []:
            if f.lower().endswith((".xsb", ".xwb")):
                banks.setdefault(os.path.splitext(f)[0].lower(), where)
    return cues, banks, base


def _sound_check(man, cues, banks, who="its"):
    clash = [c for c in man["cues"] if c.lower() in cues]
    if clash:
        raise chapterpack.PackError("%s music %s is also in %s (music names must be unique in the game; to use the same "
                                    "track in two installed levels, import it again in the editor under another title "
                                    "for the second one)" % (who, ", ".join(clash), cues[clash[0].lower()]))
    clash = [b for b in man["banks"] if b.lower() in banks]
    if clash:
        raise chapterpack.PackError("%s sound bank %s is also in %s (bank names must be unique in the game)"
                                    % (who, ", ".join(clash), banks[clash[0].lower()]))


def _shares_sound(man, test):
    """Whether a pack brings music or a sound bank the level editor's Play copy has too (the copy then goes)."""
    d = os.path.join(test["folder"], "data", "sound")
    files = os.listdir(d) if os.path.isdir(d) else []
    cues = {c.lower() for c in folder_cues(d)}
    banks = {os.path.splitext(f)[0].lower() for f in files if f.lower().endswith((".xsb", ".xwb"))}
    return any(c.lower() in cues for c in man["cues"]) or any(b.lower() in banks for b in man["banks"])


def _missing_music(man, cues, base, who="its"):
    own = {c.lower() for c in man["cues"]}
    missing = [c for c in man["needs"] if c.lower() not in cues and c.lower() not in own]
    packs = [p for p in man.get("music_packs") or [] if any(c.lower() in {m.lower() for m in missing} for c in p["cues"])]
    out = []
    if packs:   # (music from a music pack: say which one to install)
        out.append("%s music comes from the music pack %s, which is not installed: add and install it under Music "
                   "packs, or the stage plays no music" % (who, " and ".join('"%s"' % (p["title"] or p["id"]) for p in packs)))
        from_packs = {c.lower() for p in packs for c in p["cues"]}
        missing = [c for c in missing if c.lower() not in from_packs]
    if missing and base:
        out.append("%s music %s is not in the game or in any installed package (it may come from DLC that is not "
                   "installed): the stage may play no music or fail to load" % (who, ", ".join(missing)))
    return out


def _hex(v):
    """An address as the tools write it ("0x86100000"): its number, or None."""
    s = str(v or "")
    return int(s, 16) if re.fullmatch(r"(0[xX])?[0-9A-Fa-f]{1,8}", s) else None


def module_entries(mods, prof, package):
    """A manifest's modules for `prof` as installed-module entries ({name, image_base, package})."""
    return [{"name": str(m.get("name") or ""), "image_base": str(m.get("image_base") or ""), "package": package}
            for m in (mods or {}).get(prof) or [] if isinstance(m, dict)]


def module_refusal(mods, em, skip=(), extra=(), play=False):
    """Why a chapter's enemy modules (its manifest's enemy_modules) can't run in this game ('' when they can): the
    rules of loader.js emRefusal, checked again here before anything changes. `em` is state()["enemy_modules"]
    (its "present" list: every installed package's modules for this game, used or not); `skip`: package folders that
    go out in the same change; `extra`: modules of the new installs before this one in the same change (as entries).
    The level editor's Play copy never counts, except with play=True: then only clashes with Play's copy are said
    (that copy is taken out, the next Play makes it again)."""
    from hodlib import enemyclone
    prof = (em or {}).get("profile")
    if not prof or not mods:
        return ""
    mine = mods.get(prof) or []
    if not mine:
        return "" if play else ("its enemy modules are built for %s only, not for this game: ask its author for a build "
                                "that includes it" % " and ".join(sorted(mods)))
    names = {str(m.get("name") or "").lower() for v in mods.values() for m in v if isinstance(m, dict)} - {""}
    lacking = sorted(names - {str(m.get("name") or "").lower() for m in mine if isinstance(m, dict)})
    if lacking and not play:   # (every cloned enemy needs its module here, or its stage stops the game)
        return "its enemy %s has no module for this game, only for another recomp: ask its author for a build that includes it" % lacking[0]
    if "present" in em and em["present"] is None and not play:
        return "the enemy modules of the installed chapters could not be listed just now: try again"
    for m in mine:
        label = m.get("name") or m.get("file") or "?"
        if m.get("layout") != enemyclone.LAYOUT:
            return "" if play else "its enemy module %s was built by another version of the tools: ask its author to build it again" % label
        at = _hex(m.get("image_base"))
        if at is None or not m.get("name"):
            return "" if play else "its enemy module %s is damaged: ask its author to build it again" % label
        for i in list(em.get("present") if em.get("present") is not None else em.get("installed") or []) + list(extra):
            if bool(i.get("play")) != play or i.get("package") in skip:
                continue
            same, iat = str(i["name"]).lower() == str(m["name"]).lower(), _hex(i["image_base"])
            if iat == at and not same:
                return ("its enemy %s needs the guest address 0x%08X, which %s (%s) uses: take that one out first, or ask "
                        "an author to build theirs for another address" % (m["name"], at, i["name"], i["package"]))
            if same and iat != at:
                return ("its enemy %s is also installed in %s, built for another guest address (%s): only one module per "
                        "enemy can load, so take that one out first, or install both from the same build"
                        % (m["name"], i["package"], i["image_base"]))
    return ""


CHANGED_NATIVE = ("%s: its file was replaced since it was installed, and it brings enemy modules (native code) that "
                  "you were not asked about: take it out, then put it in again, so you are asked")


def _pack_entries(path, prefix):
    """[(name in the zip, bytes)] of a .hodchapter's files under `prefix` (any case)."""
    with zipfile.ZipFile(path) as z:
        return [(i.filename, z.read(i)) for i in z.infolist()
                if not i.is_dir() and i.filename.lower().startswith(prefix.lower())]


def _pack_replaced(entry, installed_mod):
    """A list entry's file is not the one installed (its hash differs from the installed mod.json's pack_sha256): the
    pack was made again (the level editor's Export, a new version). Unknown (installed before hashes, a file that
    can't be read) counts as not replaced, except an entry that took another export's file (replace_entry: "swapped")."""
    rec = (installed_mod or {}).get("pack_sha256")
    if not rec:
        return bool(entry.get("swapped") and entry.get("ok") and entry.get("exists"))
    if not (entry.get("ok") and entry.get("exists")):
        return False
    try:
        return modlist.pack_hash(entry["path"]) != rec
    except Exception:  # noqa: BLE001  (unreadable now: left as it is)
        return False


def _update_ready(entry, installed_mod):
    """An installed list entry whose file was made again, and can go in at its numbers as it is (a file that brings
    enemy modules never agreed to is left out: taking it out and in again asks about them)."""
    return _pack_replaced(entry, installed_mod) and not _changed_native(entry["path"], installed_mod,
                                                                       entry.get("enemy_modules"))


def _changed_native(path, installed_mod, em_mods):
    """A move reinstalls from the pack file: when that file is not the one installed (another hash than its mod.json's
    pack_sha256) and it brings an enemy module (native code) that was never agreed to, the move is refused (the page
    asks for new chapters). A pack made again with the same modules (all in projects/enemymods/approved.json, by the
    SHA-256 of each DLL) moves; a pack that can't be read does not."""
    if not em_mods:
        return False
    rec = (installed_mod or {}).get("pack_sha256")
    try:
        if rec and modlist.pack_hash(path) == rec:
            return False
        import hashlib
        from hodlib import enemyproxy
        dlls = [hashlib.sha256(b).hexdigest()
                for n, b in _pack_entries(path, "package/%s/" % customenemies.MODULES_DIR) if n.lower().endswith(".dll")]
        ok = enemyproxy.approved()
        return any(h not in ok for h in dlls)
    except Exception:  # noqa: BLE001  (an unreadable or damaged file: not the one agreed to)
        return True


def _pack_uuid(man, path):
    """A .hodchapter's level uuid as install() records it: its manifest's, else v5 of its pack hash (B2); "" when
    neither can be had."""
    if man.get("uuid"):
        return man["uuid"]
    try:
        return identity.migrate_hodchapter(modlist.pack_hash(path))
    except Exception:  # noqa: BLE001  (unreadable, or legacy names off: no uuid to compare)
        return ""


def same_level_installed(pk, u, mod_id, leaving=()):
    """The installed chapter (another list entry than mod_id, not one of `leaving`'s folder names) that is the level
    with uuid u -> {"title", "chapter"}, else None (the Play copy never counts)."""
    if not identity.is_uuid(u):
        return None
    u = identity.parse(u)
    for p in pk:
        mod = p.get("mod") or {}
        if p["kind"] == "mod" and identity.is_uuid(mod.get("uuid")) and identity.parse(mod["uuid"]) == u and \
                mod.get("loader_id") != mod_id and p["name"] not in leaving:
            return {"title": p["title"], "chapter": mod.get("installed_chapter") or
                    (p["stages"][0]["chapter"] if p["stages"] else "?")}
    return None


# The game keeps its stage list in package order (the base game's chapters first, a package's stages in their rows) and
# its stage-music lookup (sub_82593438) stops at the first higher chapter: a chapter listed after a higher one gets no
# stage or boss music and no music-zone switches (B-loader-chapter-package-order).
def listed_stages(pk):
    """The game's stage list for packages `pk` -> [(package, row, chapter, title)], base game included."""
    return [(0, i, i + 1, "base game") for i in range(BASE_CHAPTERS)] +         [(p["package"], i, s["chapter"], p["title"]) for p in pk for i, s in enumerate(p["stages"])]


def order_breaks(entries):
    """The stages of `entries` ((package, row, chapter, title)) that get no music -> [(it, the first higher chapter
    listed before it)]."""
    before, out = [], []
    for e in sorted(entries, key=lambda e: (e[0], e[1])):
        higher = next((x for x in before if x[2] > e[2]), None)
        if higher:
            out.append((e, higher))
        before.append(e)
    return out


def order_warnings(pk):
    """order_breaks of the installed packages `pk`, in words (the first three)."""
    bad = order_breaks(listed_stages(pk))
    out = ["chapter %d (%s, package %d) has no stage or boss music and no music-zone switches in the game: it looks "
           "music up in package order and stops at chapter %d (%s, package %d). Give chapter %d a package number below "
           "%d, or a chapter number above %d" % (lo[2], lo[3], lo[0], hi[2], hi[3], hi[0], lo[2], hi[0], hi[2])
           for lo, hi in bad[:3]]
    if len(bad) > 3:
        out.append("%d more chapters have no music for the same reason" % (len(bad) - 3))
    return out


def install(mod_id, chapter, package=None):
    """Install list entry `mod_id` as chapter `chapter` (moving it there when it is installed) in a free package
    (`package` when that one is free)."""
    cfg = config()
    _need_game_closed()
    try:
        gamepaths.check_listable(cfg.get("exe"))
    except ValueError as e:
        raise chapterpack.PackError(str(e))
    if not RESERVED < chapter <= top_chapter():
        if chapter > MAX_STAGES and chapter <= TOP_CHAPTER:
            raise chapterpack.PackError("chapters above %d need the tools' HoD proxy with the chapters feature: update "
                                        "the tools" % MAX_STAGES)
        raise chapterpack.PackError("mods go to chapters %d-%d (1-%d are taken by the base game and official DLC)" % (
            RESERVED + 1, top_chapter(), RESERVED))
    if chapter == chapterpack.EDITOR_CHAPTER:
        raise chapterpack.PackError("chapter %d is kept for the level editor's Play and Test here" % chapter)
    e = find_mod(mod_id)
    st = state()
    slot = st["slots"][chapter - 1]
    current = next((m for m in st["mods"] if m["id"] == mod_id), None)
    others = [x for x in slot["entries"] if x.get("mod_id") != mod_id]
    if others:
        raise chapterpack.PackError("chapter %d already holds %s" % (chapter, others[0]["title"]))
    moving = current and current.get("installed")
    if not moving and st["stage_count"] + 1 > max_stages():
        raise chapterpack.PackError("the chapter list is full (%d stages)" % max_stages())
    own = current["installed"]["package"] if moving else None   # (its own music never clashes with itself)
    test = next((p for p in packages(cfg) if p["kind"] == "editor" and _what(p) == "editor test chapter"), None)
    man = chapterpack.read_manifest(e["path"])
    _need_roms(man, e["path"], (current or {}).get("title") or man.get("title") or mod_id)
    twin = same_level_installed(packages(cfg), _pack_uuid(man, e["path"]), mod_id)
    if twin:   # (one uuid is one level: two installs of it would be two chapters of one thing, §4)
        raise chapterpack.PackError("this level is installed already as %s (chapter %s): one level is installed once, "
                                    "so take that one out first" % (twin["title"], twin["chapter"]))
    own_folder = {p["name"] for p in packages(cfg) if moving and p["kind"] == "mod" and (p["mod"] or {}).get("loader_id") == mod_id}
    why = module_refusal(man.get("enemy_modules"), st.get("enemy_modules"), own_folder)   # (a move reinstalls from
    # the pack file, which may have been made again since)
    if why:   # (before anything changes: its stage, or an installed chapter's, would stop the game)
        raise chapterpack.PackError("this level can't be installed here: %s" % why)
    if moving:
        inst_mod = next((p["mod"] for p in packages(cfg) if p["kind"] == "mod" and (p["mod"] or {}).get("loader_id") == mod_id), None)
        if _changed_native(e["path"], inst_mod, man.get("enemy_modules")):
            raise chapterpack.PackError(CHANGED_NATIVE % (current.get("title") or mod_id))
    gone_dlc = customenemies.missing_dlc(man.get("custom_enemy_bases") or [], marketplace(cfg))
    if gone_dlc:   # (before anything changes: Play's copy may be taken out below)
        raise chapterpack.PackError("this level has custom enemies made from enemies of %s, which is not installed"
                                    % " and ".join(gone_dlc))
    # (custom enemies: only some package numbers can hold enemy records, hodlib/customenemies.py)
    # (their game names fit only some of them: the pack's summary lists those; an older summary, the first six)
    ce_fit = man.get("custom_enemy_packages")
    ce_fit = set(ce_fit if isinstance(ce_fit, list) else customenemies.PREFERRED_PACKAGES) & set(customenemies.SAFE_PACKAGES) - {chapterpack.EDITOR_PACKAGE}
    fits = (lambda n: n in ce_fit) if man.get("custom_enemies") else (lambda n: True)
    free = [n for n in st["free_packages"] if fits(n)]
    if man.get("custom_enemies"):
        free.sort(key=customenemies.SAFE_PACKAGES.index)
    # (a number of our own choosing keeps the stage list's order where one can: among numbers alike to online play
    # (up to 31) and, for custom enemies, to kill counts (up to 20), those that would cost a chapter its music come
    # last; a number asked for or already held stays, and is warned about below)
    stay = listed_stages([p for p in packages(cfg) if not (p["kind"] == "mod" and (p["mod"] or {}).get("loader_id") == mod_id)])
    had = len(order_breaks(stay))
    free.sort(key=lambda n: (n > chapterpack.ONLINE_PACKAGES,
                             bool(man.get("custom_enemies")) and n > customenemies.KILL_COUNT_PACKAGES,
                             len(order_breaks(stay + [(n, 0, chapter, "")])) > had))
    pkg = own if moving and fits(own) else package if package in free else (free or [None])[0]
    if moving and pkg == chapterpack.EDITOR_PACKAGE:   # (installed before 31 was kept for the editor: moves out)
        pkg = (free or [None])[0]
    take_test = False
    if not pkg and man.get("custom_enemies") and test and test["package"] in ce_fit:
        pkg, take_test = test["package"], True   # (Play's copy holds the last such number: it goes, the next Play makes it again)
    if not pkg:
        if man.get("custom_enemies"):
            raise chapterpack.PackError("this level has custom enemies, which only packages %s can hold%s, and none "
                                        "of them is free" % (customenemies.packages_text(), "" if len(ce_fit) == len(
                                            customenemies.SAFE_PACKAGES) else " (with their names: %d of them)" % len(ce_fit)))
        raise chapterpack.PackError("no free content package number is left (1-%d)" % MAX_PACKAGES)
    skip = {p["name"] for p in packages(cfg) if p["package"] in (pkg, own)} | ({test["name"]} if test else set())
    cues, banks, base = _sound_index(cfg, skip)
    _sound_check(man, cues, banks)
    warnings = _missing_music(man, cues, base)
    if not base:
        warnings.append("the game's own data folder was not found, so its music was checked against installed packages only")
    play_clash = bool(module_refusal(man.get("enemy_modules"), st.get("enemy_modules"), play=True))
    if test and (take_test or _shares_sound(man, test) or play_clash):   # (the level editor's Play copy has the same music, the number, or a clashing enemy module: it goes first, the next Play makes it again)
        chapterpack.uninstall(marketplace(cfg), headers_dir(cfg), test["package"], content_id=test["name"])
    inst = chapterpack.install(e["path"], marketplace(cfg), headers_dir(cfg), pkg, chapter,
                               extra={"loader_id": mod_id, "pack_sha256": modlist.pack_hash(e["path"])},
                               game_data=game_data_dir(cfg))   # (base-game enemies' records come from it)   # (what went in: lists)
    warnings.extend(inst.get("notes") or [])
    if inst.get("approve_error"):
        warnings.append(inst["approve_error"])
    if moving and pkg != own:   # (moved to another package: the old one goes once the new one is in)
        uninstall_package(own)
    # (the save keeps the music the chapter had: changed music would not play, hodlib/savemusic.py)
    savemusic.refresh_note(marketplace(cfg), [chapter], warnings, os.path.join(DATA, "save_backups"))
    chapter_music_prune(cfg, warnings)   # (chapters above 32: picks of chapters no longer installed go)
    _relist(cfg, warnings)
    warnings.extend(order_warnings(packages(cfg)))
    return {"package": pkg, "chapter": chapter, "warnings": warnings}


def apply_plan(want, base):
    """Bring the mod list's installs to the page's plan in one go. `want` is every list entry that is to be in the
    game ([{"id", "package", "chapter"}]); installed entries left out are taken out. `base` is what the page saw
    installed ({id: [package, chapter]}): when that changed meanwhile, nothing is done (the page looks again).
    Everything is checked first; then the take-outs, then the moves and installs."""
    cfg = config()
    _need_game_closed()
    _wait_cancel()   # (a start waiting for a build is for the set it was pressed with: a new plan drops it)
    st = state()
    mods = {m["id"]: m for m in st["mods"]}
    if want:
        try:
            gamepaths.check_listable(cfg.get("exe"))   # (a build that deletes unlisted packages needs its list)
        except ValueError as e:
            raise chapterpack.PackError(str(e))
    now = {i: [m["installed"]["package"], m["installed"]["chapter"]] for i, m in mods.items() if m.get("installed")}
    if {str(k): list(v) for k, v in (base or {}).items()} != now:
        raise chapterpack.PackError("the installed mods changed meanwhile (the level editor may have installed one): "
                                    "look at the plan again, then Install")
    pk = packages(cfg)
    ours = {p["mod"]["loader_id"]: p for p in pk if p["kind"] == "mod" and (p["mod"] or {}).get("loader_id") in now}
    fixed = [p for p in pk if p["name"] not in {x["name"] for x in ours.values()}]
    test = next((p for p in fixed if p["kind"] == "editor" and _what(p) == "editor test chapter"
                 and p["package"] == chapterpack.EDITOR_PACKAGE), None)
    test_any = test or next((p for p in fixed if p["kind"] == "editor" and _what(p) == "editor test chapter"), None)   # (Play's copy anywhere)
    taken_n = {p["package"]: p["title"] for p in fixed if p is not test and p is not test_any}   # (Play's copy goes when its number is wanted)
    taken_c = {c: "base game chapter %d" % c for c in range(1, BASE_CHAPTERS + 1)}
    for p in fixed:
        if p is not test:
            for s in p["stages"]:
                taken_c.setdefault(s["chapter"], p["title"])
    names = {s["stage"].lower(): p["title"] for p in fixed for s in p["stages"]}
    plan, skipped = [], []   # (updates left out: said with the warnings)
    for w in want:
        mid = str(w.get("id", ""))
        m = mods.get(mid)
        if not m:
            raise chapterpack.PackError("a mod in the plan is not in the list any more: look at the plan again")
        if any(x["id"] == mid for x in plan):
            raise chapterpack.PackError("%s is in the plan twice" % m["title"])
        try:
            pkg, ch = int(w["package"]), int(w["chapter"])
        except (KeyError, TypeError, ValueError):
            raise chapterpack.PackError("%s needs a package number and a chapter" % m["title"])
        cur = now.get(mid)
        # (installed at these numbers, but its file was made again since: installed again from that file)
        update = cur == [pkg, ch] and bool(m.get("replaced"))
        change = cur != [pkg, ch] or update
        t = m["title"]
        if not 1 <= pkg <= MAX_PACKAGES:
            raise chapterpack.PackError("%s: package numbers are 1-%d" % (t, MAX_PACKAGES))
        # (what is installed and stays as it is never blocks a plan, even where an older version left two on one number)
        # (nor does an update that can't stay where it is: it is left as it is, and said)
        if change:
            try:
                if pkg in taken_n:
                    raise chapterpack.PackError("%s: package %d is taken by %s" % (t, pkg, taken_n[pkg]))
                if ch in taken_c:
                    raise chapterpack.PackError("%s: chapter %d is taken by %s" % (t, ch, taken_c[ch]))
                if pkg in OFFICIAL_PACKAGES:
                    raise chapterpack.PackError("%s: package %d is kept for the official DLC (%s)" % (t, pkg, gamepaths.OFFICIAL_NAMES[pkg]))
                if pkg == chapterpack.EDITOR_PACKAGE:
                    raise chapterpack.PackError("%s: package %d is kept for the level editor's Play" % (t, pkg))
                if ("stage%02d_00" % pkg) in names:
                    raise chapterpack.PackError("%s: package %d cannot be used (%s has a stage named stage%02d_00)" % (t, pkg, names["stage%02d_00" % pkg], pkg))
                if not RESERVED < ch <= top_chapter():
                    if MAX_STAGES < ch <= TOP_CHAPTER:
                        raise chapterpack.PackError("%s: chapters above %d need the tools' HoD proxy with the chapters "
                                                    "feature: update the tools" % (t, MAX_STAGES))
                    raise chapterpack.PackError("%s: mods go to chapters %d-%d (1-%d are the base game's and the official "
                                                "DLC's)" % (t, RESERVED + 1, top_chapter(), RESERVED))
                if ch == chapterpack.EDITOR_CHAPTER:
                    raise chapterpack.PackError("%s: chapter %d is kept for the level editor's Play" % (t, ch))
                if m.get("custom_enemies") and pkg not in customenemies.SAFE_PACKAGES:
                    raise chapterpack.PackError("%s has custom enemies, which only packages %s can hold"
                                                % (t, customenemies.packages_text()))
                if m.get("custom_enemies") and isinstance(m.get("custom_enemy_packages"), list) and                         pkg not in m["custom_enemy_packages"]:
                    raise chapterpack.PackError("%s: its custom enemies' names have too few letters for package %d"
                                                % (t, pkg))
                if not (m.get("ok") and m.get("exists")):
                    raise chapterpack.PackError("%s: its file cannot be read (%s), so it cannot be installed or moved"
                                                % (t, m.get("error") or "missing"))
            except chapterpack.PackError as e:
                if not update:
                    raise
                skipped.append("%s was not updated (its file was made again, but %s)" % (t, str(e)[len(t):].lstrip(": ")))
                change = update = False
        plan.append({"id": mid, "title": t, "package": pkg, "chapter": ch, "cur": cur, "change": change, "update": update,
                     "path": m["path"]})
    for i, x in enumerate(plan):   # two of the plan on one number or chapter, when one of them changes
        for y in plan[:i]:
            if x["change"] or y["change"]:
                if x["package"] == y["package"]:
                    raise chapterpack.PackError("%s and %s both have package %d" % (y["title"], x["title"], x["package"]))
                if x["chapter"] == y["chapter"]:
                    raise chapterpack.PackError("%s and %s both have chapter %d" % (y["title"], x["title"], x["chapter"]))
    for x in plan:   # (enemies drawn from the player's ROM: it must be on this PC first, ownrom.py)
        if x["change"]:
            _need_roms(chapterpack.read_manifest(x["path"]), x["path"], x["title"])
    stages = st["stage_count"] - sum(len(p["stages"]) for p in ours.values()) + len(plan)
    if stages > max_stages():
        raise chapterpack.PackError("the chapter list holds %d stages: this plan has %d" % (max_stages(), stages))
    # Sounds: those of the packages that stay, then each mod of the plan in turn.
    cues, banks, sbase = _sound_index(cfg, {p["name"] for p in ours.values()} | ({test_any["name"]} if test_any else set()))
    warnings = [] if sbase else ["the game's own data folder was not found, so music was checked against installed packages only"]
    warnings += skipped
    mans = {}
    for x in sorted(plan, key=lambda x: x["change"]):   # (the ones that stay as they are first)
        if x["change"] or (mods[x["id"]].get("ok") and mods[x["id"]].get("exists")):
            man = mans[x["id"]] = chapterpack.read_manifest(x["path"])
        else:   # (installed, its file gone: its installed sounds)
            d = os.path.join(ours[x["id"]]["folder"], "data", "sound")
            files = os.listdir(d) if os.path.isdir(d) else []
            man = {"cues": sorted(folder_cues(d)), "banks": [os.path.splitext(f)[0] for f in files if f.lower().endswith((".xsb", ".xwb"))]}
        if x["change"]:
            _sound_check(man, cues, banks, who="%s: its" % x["title"])
        for c in man["cues"]:
            cues.setdefault(c.lower(), x["title"])
        for b in man["banks"]:
            banks.setdefault(b.lower(), x["title"])
    market_dir = marketplace(cfg)
    leaving = {ours[i]["name"] for i in now if i in ours and i not in {y["id"] for y in plan}}
    leaving |= {ours[y["id"]]["name"] for y in plan if y["cur"] and y["change"] and y["id"] in ours}   # (moved
    # chapters' installed copies are replaced: their packs, in new_mods, count instead)
    new_mods, play_clash = [], False   # (the new installs' modules so far: one plan's new chapters must fit together)
    levels = {}   # (level uuid -> the plan's chapter that installs it: one level is installed once, §4)
    for x in plan:
        if x["change"]:
            u = _pack_uuid(mans[x["id"]], x["path"])
            twin = same_level_installed(pk, u, x["id"], leaving) or ({"title": levels[u], "chapter": "in this plan"}
                                                                      if u and u in levels else None)
            if twin:
                raise chapterpack.PackError("%s is the same level as %s (chapter %s): one level is installed once" % (
                    x["title"], twin["title"], twin["chapter"]))
            if u:
                levels[u] = x["title"]
            warnings += _missing_music(mans[x["id"]], cues, sbase, who="%s: its" % x["title"])
            # (a new install, or a move, which reinstalls from the pack file: its enemy modules must run beside
            # what stays; a moved chapter's own installed copy does not count)
            em_mods = mans[x["id"]].get("enemy_modules")
            why = module_refusal(em_mods, st.get("enemy_modules"), leaving, new_mods)
            if why:
                raise chapterpack.PackError("%s can't be installed here: %s" % (x["title"], why))
            if x["cur"] and x["id"] in ours and _changed_native(x["path"], ours[x["id"]].get("mod"), em_mods):
                raise chapterpack.PackError(CHANGED_NATIVE % x["title"])
            play_clash = play_clash or bool(module_refusal(em_mods, st.get("enemy_modules"), play=True))
            new_mods += module_entries(em_mods, (st.get("enemy_modules") or {}).get("profile"), x["title"])
            gone_dlc = customenemies.missing_dlc(mans[x["id"]].get("custom_enemy_bases") or [], market_dir)
            if gone_dlc:   # (checked before anything changes: the install would stop half way)
                raise chapterpack.PackError("%s has custom enemies made from enemies of %s, which is not installed"
                                            % (x["title"], " and ".join(gone_dlc)))
    # Changes.
    market, headers = marketplace(cfg), headers_dir(cfg)
    gone = [i for i in now if i not in {x["id"] for x in plan}]
    pending = [x for x in plan if x["change"]]
    done, took_out, relisted, noted = [], bool(gone), False, False
    music_chapters = []   # (chapters put in: the save's music for them is put right)
    try:
        if test_any and (any(_shares_sound(mans[x["id"]], test_any) for x in pending)   # (as in install())
                         or any(x["package"] == test_any["package"] for x in pending)   # (its number is wanted)
                         or play_clash):   # (a new chapter's enemy module clashes with one of Play's)
            chapterpack.uninstall(market, headers, test_any["package"], content_id=test_any["name"])
            done.append("took out the level editor's Play copy (package %d; the next Play makes it again)" % test_any["package"])
        for i in gone:
            chapterpack.uninstall(market, headers, now[i][0], content_id=ours[i]["name"])
            done.append("took out %s" % mods[i]["title"])
        at = {x["cur"][0]: x["id"] for x in plan if x["cur"]}   # package number -> the plan's mod installed there now
        while pending:
            x = next((y for y in pending if at.get(y["package"], y["id"]) == y["id"]), None)
            if x is None:   # a ring of moves (one to the other's number and back): one goes out first, then comes back in
                y = next(y for y in pending if y["cur"])
                took_out = True
                chapterpack.uninstall(market, headers, y["cur"][0], content_id=ours[y["id"]]["name"])
                done.append("took %s out for a moment (to free package %d)" % (y["title"], y["cur"][0]))
                at.pop(y["cur"][0], None)
                y["cur"] = None
                continue
            inst = chapterpack.install(x["path"], market, headers, x["package"], x["chapter"],
                                       extra={"loader_id": x["id"], "pack_sha256": modlist.pack_hash(x["path"])},
                                       game_data=game_data_dir(cfg))
            warnings.extend("%s: %s" % (x["title"], n) for n in inst.get("notes") or [])
            if inst.get("approve_error"):   # (a problem, not something done)
                warnings.append("%s: %s" % (x["title"], inst["approve_error"]))
            at[x["package"]] = x["id"]
            pending.remove(x)
            music_chapters.append(x["chapter"])
            done.append("%s %s as chapter %d (package %d)" % ("updated" if x["update"] else "moved" if x["id"] in now
                                                              else "installed", x["title"], x["chapter"], x["package"]))
            if x["cur"] and x["cur"][0] != x["package"]:   # (moved: the old number goes once the new one is in)
                took_out = True
                try:
                    chapterpack.uninstall(market, headers, x["cur"][0], content_id=ours[x["id"]]["name"])
                except (chapterpack.PackError, OSError) as er:
                    raise chapterpack.PackError("%s is in package %d now, but its old copy in package %d could not be "
                                                "taken out (%s): take it out from its row" % (x["title"], x["package"], x["cur"][0], er))
                at.pop(x["cur"][0], None)
    except Exception as er:  # noqa: BLE001  (a pack damaged since it was checked, a locked file: say what went in)
        relisted = True   # (the clean-up runs here, before the message; finally does not run it again)
        if music_chapters:   # (the save's music note is a warning too: before the message, so the message holds it)
            noted = True
            try:
                savemusic.refresh_note(market, music_chapters, warnings, os.path.join(DATA, "save_backups"))
            except Exception as ne:  # noqa: BLE001
                warnings.append("the save's music note could not be written (%s)" % ne)
        cleanup = []   # (a clean-up that fails is told with the rest: it never hides what was and wasn't done)
        if took_out:   # (Play's copy may have counted on music that went)
            try:
                drop_stale_test_copy(cfg)
            except Exception as ce:  # noqa: BLE001
                cleanup.append("the level editor's Play copy could not be checked (%s): if Play's chapter misses "
                               "music, Play again" % ce)
        try:
            _relist(cfg, warnings)   # (before the message: the enemy modules' problems are part of it)
        except Exception as ce:  # noqa: BLE001
            cleanup.append("the game's list of installed packages could not be brought up to date (%s)" % ce)
        raise chapterpack.PackError("%s. Done before that: %s. Not done: %s%s%s" % (
            er, "; ".join(done) or "nothing", ", ".join(x["title"] for x in pending) or "nothing else",
            (". Warnings: " + "; ".join(warnings)) if warnings else "",
            (". Cleaning up after it failed too: " + "; ".join(cleanup)) if cleanup else "")) from er
    finally:
        if music_chapters and not noted:   # (the save keeps the music a chapter had: changed music would not play, hodlib/savemusic.py)
            savemusic.refresh_note(market, music_chapters, warnings, os.path.join(DATA, "save_backups"))
        chapter_music_prune(cfg, warnings)   # (chapters above 32: picks of chapters no longer installed go)
        if not relisted:
            if took_out:   # (Play's copy may have counted on music that went)
                drop_stale_test_copy(cfg)
            _relist(cfg, warnings)
    warnings.extend(order_warnings(packages(cfg)))   # (a plan's numbers, from the page, the player or a list: not moved)
    return {"done": done, "warnings": warnings}


def drop_entries(loader_ids, keep=None):
    """Take list entries out of the mod list; files the loader copied for them go too (others stay)."""
    gone = set(loader_ids) - {keep}
    mods = _load("mods.json", [])
    for x in mods:
        if x["id"] in gone and x.get("copied") and os.path.exists(x.get("path", "")):
            try:
                os.remove(x["path"])
            except OSError:
                pass
    _store("mods.json", [x for x in mods if x["id"] not in gone])


def drop_stale_test_copy(cfg):
    """The level editor's Play copy leaves out music another package had; when that package is gone, so is the
    copy (the next Play makes it again with the music)."""
    test = next((p for p in packages(cfg) if p["kind"] == "editor" and _what(p) == "editor test chapter"), None)
    if not test:   # (with custom enemies it is not in package 31)
        return
    final, pkg = test["folder"], test["package"]
    proj = _load_abs(os.path.join(final, "editor_project.json")) or {}
    if proj.get("id") != chapterpack.EDITOR_TEST_ID or not proj.get("music_elsewhere"):
        return
    have = set()   # sound bank file names (lower case), as the editor lists them for the copy
    for p in packages(cfg):
        if p["name"] != os.path.basename(final):
            sound = os.path.join(p["folder"], "data", "sound")
            have.update(os.path.splitext(f)[0].lower() for f in (os.listdir(sound) if os.path.isdir(sound) else [])
                        if f.lower().endswith(".xsb"))
    if any(c.lower() not in have for c in proj["music_elsewhere"]):
        try:
            chapterpack.uninstall(marketplace(cfg), headers_dir(cfg), pkg, content_id=os.path.basename(final))
        except chapterpack.PackError:
            pass   # (the uninstall that called this worked; the copy goes with the next Play)


def uninstall_package(pkg):
    cfg = config()
    _need_game_closed()
    if not chapterpack.uninstall(marketplace(cfg), headers_dir(cfg), pkg):
        raise chapterpack.PackError("%s%02d is not installed (any more)" % (chapterpack.MOD_PREFIX, pkg))
    drop_stale_test_copy(cfg)
    stagelist_keep(cfg)   # (32 stages or fewer again: no stale stagelist.keep for a direct start, F3)
    chapter_music_prune(cfg)
    return True


def uninstall_editor_level(pkg, folder):
    """Take a level installed from the level editor out of the game (its project in the editor stays). The folder
    name says which one (two folders may claim one number)."""
    cfg = config()
    _need_game_closed()
    p = next((x for x in packages(cfg) if x["kind"] == "editor" and x["package"] == pkg and x["name"] == folder), None)
    if not p or not chapterpack.uninstall(marketplace(cfg), headers_dir(cfg), pkg, content_id=p["name"]):
        raise chapterpack.PackError("%s is not installed (any more)" % folder)
    drop_stale_test_copy(cfg)
    stagelist_keep(cfg)   # (as uninstall_package)
    chapter_music_prune(cfg)
    return True


# ---------------------------------------------------------------- music picks for chapters 33-99 (hodlib/chaptermusic.py)
def chapter_music_prune(cfg, warnings=None):
    """Drop the picks of chapters above 32 that are no longer installed (after every install and uninstall)."""
    try:
        if cfg.get("content_root"):
            chaptermusic.prune(cfg["content_root"], high_chapters(packages(cfg)))
    except (chaptermusic.ChapterMusicError, OSError) as e:
        if warnings is not None:
            warnings.append("the music picks for chapters above 32 could not be tidied (%s)" % e)


def chapter_music_tracks(cfg):
    """The tracks a chapter above 32 can pick: [{cue, title, group}] - the game's own BGM cues, every installed music
    pack's, and the player's own BGM_U_ tracks (the Level Editor's lists: hodlib/music.py, hodlib/musicpack.py)."""
    from hodlib import music
    pk = packages(cfg)
    out, seen = [], set()

    def add(cue, title, group):
        if cue and cue not in seen and chaptermusic.valid_cue(cue):
            seen.add(cue)
            out.append({"cue": cue, "title": title or cue, "group": group})
    for c in music.game_cues(game_data_dir(cfg), [p["folder"] for p in pk if p["kind"] == "official"]):
        add(c, c, "Game")
    for t in musicpack.installed_tracks(marketplace(cfg)):
        add(t["cue"], "%s (%s)" % (t["title"], t["cue"]) if t["title"] != t["cue"] else t["cue"], t["pack_title"] or "Music pack")
    for t in music.list_tracks():
        add(t["cue"], "%s (%s)" % (t["title"], t["cue"]) if t["title"] != t["cue"] else t["cue"], "Your own tracks")
    return out


def chapter_music_state(cfg):
    """GET /api/chaptermusic: each installed chapter above 32 with its picks, and the track list."""
    if not cfg.get("content_root"):
        return {"chapters": [], "tracks": [], "running": game_running(), "problem": ""}
    picks, problem = chaptermusic.read(cfg["content_root"])
    pk = packages(cfg)
    chapters = {}
    for p in pk:
        for s in p.get("stages") or []:
            c = s.get("chapter")
            if isinstance(c, int) and c > MAX_STAGES and c not in chapters:
                chapters[c] = {"chapter": c, "package": p["package"], "title": p["title"],
                               "picks": picks.get(c) or {k: "" for k in chaptermusic.SLOTS}}
    return {"chapters": [chapters[c] for c in sorted(chapters)], "tracks": chapter_music_tracks(cfg),
            "running": game_running(), "problem": problem}


def chapter_music_set(req):
    """POST /api/chaptermusic/set {chapter, stage, boss, extra}: one chapter's picks (slots left out stay as they were)."""
    cfg = config()
    _need_game_closed()
    ch = req.get("chapter")
    if isinstance(ch, bool) or not isinstance(ch, int) or not chaptermusic.FIRST <= ch <= chaptermusic.LAST:
        raise chapterpack.PackError("chapter music is for chapters %d-%d" % (chaptermusic.FIRST, chaptermusic.LAST))
    if not cfg.get("content_root") or ch not in high_chapters(packages(cfg)):
        raise chapterpack.PackError("chapter %d is not installed" % ch)
    slots = {k: req[k] for k in chaptermusic.SLOTS if k in req}
    for k, v in slots.items():
        if not chaptermusic.valid_cue(v):
            raise chapterpack.PackError("the %s music is not a cue name (1-31 letters, digits, _ - .)" % k)
    try:
        now = chaptermusic.set_pick(cfg["content_root"], ch, slots)
    except (chaptermusic.ChapterMusicError, OSError) as e:
        raise chapterpack.PackError(str(e)) from e
    have = {t["cue"] for t in chapter_music_tracks(cfg)}
    warnings = ["%s music: no installed track is named %s, so the level's own music plays instead" % (k, v)
                for k, v in now.items() if v and v not in have]
    return {"ok": True, "chapter": ch, "picks": now, "warnings": warnings}


def forget(mod_id, delete_file):
    st = state()
    m = next((x for x in st["mods"] if x["id"] == mod_id), None)
    if not m:
        return
    if m.get("installed"):
        uninstall_package(m["installed"]["package"])
    if delete_file and os.path.exists(m["path"]):
        os.remove(m["path"])
    mods = [x for x in _load("mods.json", []) if x["id"] != mod_id]
    _store("mods.json", mods)


# ---------------------------------------------------------------- music packs (.hodmusic)
# A list of their own (music.json) and folders of their own (HoDMusic_NN): never in the chapter plan, whose Install
# takes out every HoDMod_NN it does not hold. Older packs (an Xbox content file, a zip holding one, an unpacked folder)
# are converted to a .hodmusic in loader_data/music when they are added. A soundtrack pack (hodlib/rommusic.py: recipes
# only) is kept as it came; its music is made from the player's own copy of the game (music_render, in the background)
# into loader_data/music/rendered/<entry id>.hodmusic, which is what Install puts in the game. The copy of each game
# the player chose is remembered (music_roms.json), so the next pack from that game is made straight away.
MUSIC_DIR = os.path.join(DATA, "music")
_MUSIC_JOBS = {}          # {entry id: {state, step, done, total, error}} (soundtrack packs being made)
_MUSIC_JOBS_LOCK = threading.Lock()


_MUSIC_MAN = {}


def _music_manifest(path):
    """musicpack.read_manifest, kept while the file stays the same (state() is asked for every few seconds)."""
    from hodlib import music
    st = os.stat(path)
    where, stamp = os.path.normcase(os.path.abspath(path)), (st.st_mtime, st.st_size, music.heap_sizes())
    got = _MUSIC_MAN.get(where)
    if not got or got[0] != stamp:
        if len(_MUSIC_MAN) > 1024:
            _MUSIC_MAN.clear()
        try:
            got = (stamp, musicpack.read_manifest(path))
        except Exception as e:  # noqa: BLE001  (a damaged pack of any kind: remembered as its message)
            if isinstance(e, OSError) or isinstance(e.__context__, OSError):   # (the file locked a moment: read it again next time)
                _MUSIC_MAN.pop(where, None)
                raise
            got = (stamp, str(e) if isinstance(e, musicpack.MusicPackError) else "damaged pack (%s)" % e)
        _MUSIC_MAN[where] = got
    if isinstance(got[1], str):
        raise musicpack.MusicPackError(got[1])   # (a new exception each time: no traceback piles up)
    return got[1]


def sound_state(cfg, pk, mods):
    """What every package and chapter file puts in the game's sound memory (hodlib.soundbudget), for loader.js to add
    up for the plan as it stands: {"game": the game's own (or None), "packages": [{package, kind, mod_id, title, m}]
    (installed: kind "official" for Konami's own (its numbers and content-ID folder names; held against the same
    references as any other, the kind is for the page's information); "other" for
    any other package that is not ours, a fan pack put in by hand; music packs kind "music"; the editor's test copy
    kind "editor"; installed chapters kind "mod", with their list id), "mods": {list id: m} (the chapter files in the list), "stock": 16 MiB,
    "music_known": the largest track known to fit with a stage}. m: {"music", "players", "stage", "boss"} in bytes
    (soundbudget.measure); None when it can't be read."""
    from hodlib import soundbudget
    gd = game_data_dir(cfg)
    def m(path, music_pack=False):
        r = soundbudget.measure(path, music_pack) if path else None
        return {"music": r["music"], "players": r["players"], "stage": r["stage"], "boss": r["boss"]} if r else None
    game = soundbudget.base(gd) if gd else None
    # (the game's own tracks larger than the one known to fit with a stage, BGM_007: a level may play one; it counts as
    # that level's music)
    big = {c: b for c, b in soundbudget.base_tracks(gd).items() if b > soundbudget.MUSIC_KNOWN} if gd else {}

    def plays(r, cues):
        if r is None:
            return None
        heavy = [big[c.upper()] for c in cues if isinstance(c, str) and c.upper() in big]
        return dict(r, music=max([r["music"]] + heavy)) if heavy else r
    return {"game": {"boot": game["boot"], "music": game["music"], "players": game["players"], "stage": game["stage"],
                     "boss": game["boss"]} if game else None,
            "packages": [{"package": p["package"], "title": p["title"],
                          # (Konami's: one of its numbers and its content-ID folder name, 42 hex digits; a fan pack
                          # put in by hand has neither, or only the number)
                          "kind": "other" if p["kind"] == "official" and not (p["package"] in OFFICIAL_PACKAGES and
                                                                              re.fullmatch(r"[0-9A-Fa-f]{42}", p["name"]))
                          else p["kind"],
                          "mod_id": (p["mod"] or {}).get("loader_id") if p["kind"] == "mod" else None,
                          "m": plays(m(p["folder"], p["kind"] == "music"),
                                     [c for s in p["stages"] for c in s.get("music") or []])}
                         for p in pk],
            "mods": {x["id"]: plays(m(x.get("path")), x.get("needs") or []) for x in mods if x.get("ok") and x.get("exists")},
            "stock": soundbudget.HEAP_STOCK, "music_known": soundbudget.MUSIC_KNOWN, "players": soundbudget.MAX_PLAYERS,
            "official": soundbudget.OFFICIAL_PARTS,   # (Konami's DLC's heaviest pieces, owned or not)
            "voice_margin": soundbudget.VOICE_MARGIN}


def music_state(cfg, pk):
    """The music list with what each pack holds and where it is installed; installed packs the list does not know
    (added on another computer, or the list was cleared) come last, so they can be taken out."""
    entries = _load("music.json", [])
    inst = {(p["mod"] or {}).get("loader_id"): p for p in pk if p["kind"] == "music" and (p["mod"] or {}).get("loader_id")}
    out, known = [], set()
    for e in entries:
        info = {"id": e["id"], "path": e["path"], "title": e.get("title") or os.path.basename(e["path"]),
                "converted_from": e.get("converted_from") or ""}
        try:
            m = _music_manifest(e["path"])
            if m.get("no_uuid"):   # (made before UUIDs: still loads, legacy, user 2026-12-06 "Warn for now")
                info["no_uuid"] = [identity.no_uuid_note('The music pack "%s"' % m.get("title", ""))]
            if m.get("soundtrack"):   # (made from the player's own game: the made copy's tracks once it is there)
                info["soundtrack"] = _soundtrack_state(e, m)
                if info["soundtrack"]["made"]:
                    m = _music_manifest(e["rendered"])
            info.update(ok=True, title=m["title"], author=m["author"], summary=m["summary"],
                        needs_sound_heap_mib=m.get("needs_sound_heap_mib") or 16,
                        tracks=[{"cue": t["cue"], "title": t["title"], "seconds": t["seconds"], "codec": t["codec"]}
                                for t in m["tracks"]])
        except Exception as ex:  # noqa: BLE001  (a damaged or missing file shows as such)
            info.update(ok=False, error=str(ex), tracks=[])
        info["exists"] = os.path.exists(e["path"])
        p = inst.get(e["id"])
        # (changed: the file was made again since it went in, e.g. a track's loop or volume edited in the Music tab and
        # exported again; the game still has the old copy until it is installed again: the page offers Update)
        info["installed"] = {"package": p["package"], "folder": p["name"],
                             "changed": _pack_replaced(dict(info, path=_music_src(e, info)), p["mod"])} if p else None
        info["used_by"] = _music_users(pk, {str(t["cue"]).lower() for t in info.get("tracks") or []})
        known.add(e["id"])
        out.append(info)
    for p in pk:
        if p["kind"] == "music" and (p["mod"] or {}).get("loader_id") not in known:
            out.append({"id": "", "orphan": True, "title": p["title"], "ok": False, "exists": False,
                        "tracks": [{"cue": str(t.get("cue", "")), "title": str(t.get("title", ""))}
                                   for t in _list((p["mod"] or {}).get("tracks")) if isinstance(t, dict)],
                        "installed": {"package": p["package"], "folder": p["name"]},
                        "error": "installed, but not in this list"})
    return out


def _music_roms():
    """{game code: path} of the copies of games the player chose for soundtrack packs."""
    d = _load("music_roms.json", {})
    return {str(k): str(v) for k, v in d.items() if isinstance(v, str)} if isinstance(d, dict) else {}


def _file_sha(path):
    """sha256 of a soundtrack pack's file (a few KB: its recipe only), so any new version of it is made again."""
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def _soundtrack_made(e):
    """The entry's made copy is there and was made from the pack file it has now (a new version dropped since is
    made again)."""
    r = e.get("rendered")
    if not (r and os.path.isfile(r) and os.path.isfile(e["path"])):
        return False
    try:
        return _file_sha(e["path"]) == e.get("rendered_from")
    except Exception:  # noqa: BLE001  (unreadable now)
        return False


def _soundtrack_state(e, m):
    from hodlib import rommusic
    with _MUSIC_JOBS_LOCK:
        job = dict(_MUSIC_JOBS[e["id"]]) if e["id"] in _MUSIC_JOBS else None
    code = m["rom"]["code"]
    path = _music_roms().get(code) or ""
    return {"rom": dict(m["rom"], kind=rommusic.rom_kind(code)), "made": _soundtrack_made(e), "job": job,
            "notes": [str(x) for x in _list(e.get("render_notes"))][:4], "rom_path": path if os.path.isfile(path) else ""}


def _music_src(e, info=None):
    """The file Install puts in the game: a soundtrack pack's made copy, else the pack itself."""
    if (info or {}).get("soundtrack") is not None:
        return e["rendered"] if info["soundtrack"]["made"] else e["path"]
    return e["rendered"] if e.get("rendered") and _soundtrack_made(e) else e["path"]


def music_render(entry_id, rom_path):
    """Make a soundtrack pack's music from the player's own copy of its game, in the background (the page follows it
    in the music list's job)."""
    e = _music_find(entry_id)
    try:
        man = musicpack.read_manifest(e["path"])
    except musicpack.MusicPackError as ex:
        raise chapterpack.PackError(str(ex))
    if not man.get("soundtrack"):
        raise chapterpack.PackError("that music pack needs no game of yours")
    if not os.path.isfile(rom_path):
        raise chapterpack.PackError("choose your copy of %s (a file)" % man["rom"]["name"])
    with _MUSIC_JOBS_LOCK:
        if (_MUSIC_JOBS.get(entry_id) or {}).get("state") == "running":
            raise chapterpack.PackError("its music is being made already")
        _MUSIC_JOBS[entry_id] = {"state": "running", "step": "Opening your copy of the game", "done": 0,
                                 "total": len(man["tracks"]), "error": ""}
    out = os.path.join(MUSIC_DIR, "rendered", entry_id + musicpack.EXT)
    src_hash = _file_sha(e["path"])
    code = man["rom"]["code"]

    def progress(done, total, title):
        with _MUSIC_JOBS_LOCK:
            _MUSIC_JOBS.setdefault(entry_id, {}).update(done=done, total=total,
                                                        step=("Making %s" % title)[:120] if title else "Checking")

    def run():
        try:
            os.makedirs(os.path.dirname(out), exist_ok=True)
            _man, notes = musicpack.render_recipe_pack(e["path"], rom_path, out, progress)
            with LOCK:
                entries = _load("music.json", [])
                for x in entries:
                    if x["id"] == entry_id:
                        x.update(rendered=out, rendered_from=src_hash, render_notes=notes)
                if not any(x["id"] == entry_id for x in entries):   # (forgotten while it was made)
                    os.remove(out)
                _store("music.json", entries)
                roms = _music_roms()
                roms[code] = os.path.abspath(rom_path)
                _store("music_roms.json", roms)
            with _MUSIC_JOBS_LOCK:
                _MUSIC_JOBS.setdefault(entry_id, {}).update(state="done", step="Done", done=len(man["tracks"]))
        except Exception as ex:  # noqa: BLE001  (the page shows why)
            with _MUSIC_JOBS_LOCK:
                _MUSIC_JOBS.setdefault(entry_id, {}).update(state="error", error=str(ex) or type(ex).__name__)
    threading.Thread(target=run, daemon=True).start()
    return True


def _soundtrack_added(e):
    """A soundtrack pack just added: made straight away from the copy of its game the player chose before."""
    try:
        man = musicpack.read_manifest(e["path"])
        if man.get("soundtrack") and not _soundtrack_made(e):
            path = _music_roms().get(man["rom"]["code"])
            if path and os.path.isfile(path):
                music_render(e["id"], path)
    except (musicpack.MusicPackError, chapterpack.PackError, OSError):
        pass   # (the list shows it, with its Choose your copy button)
    return e


def _music_users(pk, cues):
    """The installed chapters (titles) whose stages play any of `cues`: they lose their music when the pack goes."""
    return sorted({p["title"] for p in pk if p["kind"] != "music" and any(
        c.lower() in cues for s in p["stages"] for c in s.get("music") or [])})


def _music_entry(path, copied, converted_from=""):
    m = musicpack.read_manifest(path)
    entries = _load("music.json", [])
    for e in entries:
        if os.path.normcase(os.path.abspath(e["path"])) == os.path.normcase(os.path.abspath(path)):
            return e
    e = {"id": uuid.uuid4().hex[:12], "path": os.path.abspath(path), "copied": copied, "title": m["title"],
         "added": time.strftime("%Y-%m-%d %H:%M:%S")}
    if converted_from:
        e["converted_from"] = converted_from
    entries.append(e)
    _store("music.json", entries)
    return e


def _list(v):
    return v if isinstance(v, list) else []


def _music_dest(stem):
    stem = re.sub(r"[^A-Za-z0-9 _.-]", "_", stem)[:60].strip(" .") or "music pack"
    if musicpack.RESERVED.match(stem):
        stem = "_" + stem
    os.makedirs(MUSIC_DIR, exist_ok=True)
    dest, n = os.path.join(MUSIC_DIR, stem + musicpack.EXT), 2
    while os.path.exists(dest):
        if n > 999:
            raise chapterpack.PackError("too many music packs named %s" % stem)
        dest = os.path.join(MUSIC_DIR, "%s_%d%s" % (stem, n, musicpack.EXT))
        n += 1
    return dest


def _music_same_pack(man):
    """The list entry holding the loader's own copy (a pack that was dropped on the page) of the pack `man` is another
    version of (the same uuid), or None."""
    want = man.get("uuid")
    if not want:
        return None
    for e in _load("music.json", []):
        if not e.get("copied") or not os.path.isfile(e["path"]):
            continue
        try:
            if musicpack.read_manifest(e["path"]).get("uuid") == want:
                return e
        except (musicpack.MusicPackError, OSError):
            continue
    return None


def music_add(data, name):
    """Add a music pack from bytes (a .hodmusic, or an older pack that is converted) or a path (file or folder)."""
    return _soundtrack_added(_music_add(data, name))


def _music_add(data, name):
    src_name = os.path.basename(str(name).rstrip("/\\")) or "music pack"
    if isinstance(data, str) and os.path.isfile(data) and data.lower().endswith(musicpack.EXT):
        musicpack.read_manifest(data)
        return _music_entry(data, False)
    if isinstance(data, str) and os.path.isfile(data) and os.path.getsize(data) > musicpack.MAX_BYTES:
        raise chapterpack.PackError("that file is too large for a music pack")
    raw = data if isinstance(data, str) and os.path.isdir(data) else (open(data, "rb").read() if isinstance(data, str) else data)
    if isinstance(raw, (bytes, bytearray)) and raw[:2] == b"PK":
        try:   # (a .hodmusic: kept as it is)
            m = musicpack.read_manifest(bytes(raw))
            for e in _load("music.json", []):
                if os.path.exists(e["path"]) and os.path.getsize(e["path"]) == len(raw) and open(e["path"], "rb").read() == raw:
                    return e
            same = _music_same_pack(m)
            if same:   # (the same pack made again, e.g. exported after its tracks were edited: the loader's copy is
                # replaced, so the list keeps one entry and its Update puts the new version in the game)
                tmp = "%s.%s.tmp" % (same["path"], uuid.uuid4().hex[:6])
                try:
                    with open(tmp, "wb") as f:
                        f.write(raw)
                    chapterpack.retry(os.replace, tmp, same["path"])
                finally:
                    if os.path.exists(tmp):
                        os.remove(tmp)
                return same
            dest = _music_dest(os.path.splitext(src_name)[0] if src_name.lower().endswith(musicpack.EXT) else m["title"])
            try:
                with open(dest, "wb") as f:
                    f.write(raw)
                return _music_entry(dest, True)
            except BaseException:
                if os.path.exists(dest):
                    os.remove(dest)   # (never left in loader_data/music, outside the list)
                raise
        except musicpack.MusicPackError as e:
            if "not a .hodmusic" not in str(e) and "no manifest" not in str(e) and "file list" not in str(e):
                raise chapterpack.PackError(str(e))
    info = {}
    try:
        files = musicpack.read_source(raw, src_name, info)
        parsed = musicpack.parse_files(files, src_name)
    except musicpack.MusicPackError as e:
        raise chapterpack.PackError(str(e))
    title = info.get("display_name") or os.path.splitext(src_name)[0]
    dest = _music_dest(title)
    try:
        musicpack.write_hodmusic(dest, {"title": title, "converted_from": src_name}, parsed["tracks"], parsed["banks"],
                                 parsed["pictures"])
        return _music_entry(dest, True, src_name)
    except BaseException as e:
        if os.path.exists(dest):
            os.remove(dest)   # (never left in loader_data/music, outside the list)
        if isinstance(e, musicpack.MusicPackError):
            raise chapterpack.PackError(str(e))
        raise


def _music_upload(handler):
    """A music pack sent by the page (raw bytes), streamed to a file in loader_data/music -> its path."""
    n = int(handler.headers.get("Content-Length", "0") or 0)
    if n <= 0 or n > musicpack.MAX_BYTES:
        raise chapterpack.PackError("that file is too large for a music pack" if n > 0 else "the file is empty")
    os.makedirs(MUSIC_DIR, exist_ok=True)
    dest = os.path.join(MUSIC_DIR, "_upload_%s.tmp" % uuid.uuid4().hex[:12])
    try:
        with open(dest, "wb") as f:
            while n:
                b = handler.rfile.read(min(n, 1 << 20))
                if not b:
                    raise chapterpack.PackError("the file arrived cut off: try again")
                f.write(b)
                n -= len(b)
    except BaseException:
        if os.path.exists(dest):
            os.remove(dest)
        raise
    return dest


def _music_find(entry_id):
    for e in _load("music.json", []):
        if e["id"] == entry_id:
            return e
    raise chapterpack.PackError("that music pack is not in the list any more")


def _music_number(st, own=None):
    """A free package number for a music pack: 1-63 (above, track titles show another package's text), not the
    numbers custom enemies need, from the top down (chapters take the low ones first)."""
    if own and 1 <= own <= musicpack.MAX_PACKAGE:
        return own
    free = [n for n in st["free_packages"] if n <= musicpack.MAX_PACKAGE]
    best = sorted((n for n in free if n not in customenemies.PREFERRED_PACKAGES), reverse=True) or sorted(free, reverse=True)
    if not best:
        raise chapterpack.PackError("no free package number 1-%d is left for a music pack (music packs can't use higher "
                                    "numbers: their track titles would show another package's text)" % musicpack.MAX_PACKAGE)
    return best[0]


def music_install(entry_id, package=None):
    cfg = _need_configured()
    _need_game_closed()
    try:
        gamepaths.check_listable(cfg.get("exe"))
    except ValueError as ex:
        raise chapterpack.PackError(str(ex))
    e = _music_find(entry_id)
    st, pk = state(), packages(cfg)
    try:
        man = musicpack.read_manifest(e["path"])
        if man.get("soundtrack"):   # (its music, made from the player's own game, is what goes in)
            if not _soundtrack_made(e):
                raise chapterpack.PackError("make its music from your copy of %s first (Choose your copy)"
                                            % man["rom"]["name"])
            src = e["rendered"]
            man = musicpack.read_manifest(src)
        else:
            src = e["path"]
    except musicpack.MusicPackError as ex:
        raise chapterpack.PackError(str(ex))
    mine = next((p for p in pk if p["kind"] == "music" and (p["mod"] or {}).get("loader_id") == entry_id), None)
    if package:
        package = int(package)
        if package not in st["free_packages"] and not (mine and mine["package"] == package):
            raise chapterpack.PackError("package %d is not free" % package)
    pkg = package or _music_number(st, mine["package"] if mine else None)
    test = next((p for p in pk if p["kind"] == "editor" and _what(p) == "editor test chapter"), None)
    skip = {p["name"] for p in pk if p["package"] == pkg or (mine and p["name"] == mine["name"])} | \
        ({test["name"]} if test else set())
    cues, banks, base = _sound_index(cfg, skip)
    try:
        _sound_check(man, cues, banks, who="its")
    except chapterpack.PackError:
        clash = next((c for c in man["cues"] if c.lower() in cues), None) or \
            next((b for b in man["banks"] if b.lower() in banks), "?")
        where = cues.get(clash.lower()) or banks.get(clash.lower()) or "another package"
        raise chapterpack.PackError(
            "its music %s is already in %s (music and sound bank names must be unique in the game). If that is a "
            "level that carries the same track (one made from your music library), take the level out, install this "
            "pack, then install the level again: it then uses the pack's copy" % (clash, where))
    if test and _shares_sound(man, test):   # (the level editor's Play copy has the same music: it goes, Play makes it again)
        chapterpack.uninstall(marketplace(cfg), headers_dir(cfg), test["package"], content_id=test["name"])
    from hodlib import build_package
    try:
        header = build_package.header_template(headers_dir(cfg))
        musicpack.install(src, marketplace(cfg), headers_dir(cfg), pkg, header,
                          extra={"loader_id": entry_id, "pack_sha256": modlist.pack_hash(src)})
    except (musicpack.MusicPackError, ValueError) as ex:
        raise chapterpack.PackError(str(ex))
    warnings = []
    if mine and mine["package"] != pkg:
        try:
            musicpack.uninstall(marketplace(cfg), headers_dir(cfg), mine["package"])
        except (musicpack.MusicPackError, OSError) as ex:
            warnings.append("its old copy (package %d) could not be taken out: %s" % (mine["package"], ex))
    if not base:
        warnings.append("the game's own data folder was not found, so the music names were checked against installed "
                        "packages only")
    _relist(cfg, warnings)
    return {"package": pkg, "warnings": warnings}


def music_uninstall(package):
    cfg = _need_configured()
    _need_game_closed()
    try:
        if not musicpack.uninstall(marketplace(cfg), headers_dir(cfg), int(package)):
            raise chapterpack.PackError("%s%02d is not installed (any more)" % (musicpack.PREFIX, int(package)))
    except musicpack.MusicPackError as ex:
        raise chapterpack.PackError(str(ex))
    _relist(cfg, [])
    return True


def music_forget(entry_id, delete_file):
    cfg = config()
    e = _music_find(entry_id)
    if cfg.get("content_root"):
        for p in packages(cfg):
            if p["kind"] == "music" and (p["mod"] or {}).get("loader_id") == entry_id:
                music_uninstall(p["package"])
    ours = bool(e.get("copied"))
    if not ours:
        try:   # (a pack on another drive: commonpath refuses, and it is not ours)
            ours = os.path.commonpath([os.path.abspath(e["path"]), os.path.abspath(MUSIC_DIR)]) == os.path.abspath(MUSIC_DIR)
        except ValueError:
            ours = False
    if delete_file and ours and os.path.exists(e["path"]):
        os.remove(e["path"])
    r = e.get("rendered")   # (a soundtrack pack's made copy: always the loader's own)
    if r and os.path.isfile(r) and os.path.dirname(os.path.abspath(r)) == os.path.abspath(os.path.join(MUSIC_DIR, "rendered")):
        os.remove(r)
    with _MUSIC_JOBS_LOCK:
        _MUSIC_JOBS.pop(entry_id, None)
    _store("music.json", [x for x in _load("music.json", []) if x["id"] != entry_id])


# ---------------------------------------------------------------- mod lists (.hodlist): the same setup for everyone
# Playing online together takes the same chapters at the same numbers and the same game mods (modlist.py). Export
# writes the setup as it is (with SHA-256 hashes, and the files themselves when asked); Import finds the same files by
# their hashes, and the page plans them as in the list; Install makes it so. The set code sums the setup up.
IMPORTS = os.path.join(DATA, "imports")   # lists dropped on the page (kept a day)


def _need_configured():
    cfg = config()
    if not (cfg.get("exe") and cfg.get("content_root")):
        raise chapterpack.PackError("choose the game in Settings first")
    return cfg


def _installed_at(info):
    try:
        return time.mktime(time.strptime(str(info.get("installed", "")), "%Y-%m-%d %H:%M:%S"))
    except (ValueError, OverflowError):
        return None


def _play_copy(p):
    return p["kind"] == "editor" and _what(p) == "editor test chapter"


def current_setup(cfg):
    """The setup as it is -> (chapters, game mods, official DLC, notes). Chapters: every package in the game but the
    official DLC and the level editor's Play copy, with where a pack of it is ("_src": ("file", path) when its
    .hodchapter is the one installed, ("installed", package) to be made from the installed files); game mods: the ones
    that are on, in order."""
    entries = {e["id"]: e for e in _load("mods.json", [])}
    hd = headers_dir(cfg)
    chapters, notes, pk = [], [], packages(cfg)
    for p in pk:
        if p["kind"] == "official":
            continue
        if p["kind"] == "music":
            notes.append("the music pack %s is not part of the list (mod lists hold chapters and game mods)" % p["title"])
            continue
        if p["kind"] in ("hodmod", "titles"):   # (a game mod's own package: the game mod is in the list; the Mod
            # Loader's titles package is made again from the chapters)
            continue
        if _play_copy(p):
            notes.append("the level editor's Play copy (chapter %d) is not part of the list: it is for testing only"
                         % chapterpack.EDITOR_CHAPTER)
            continue
        if not p["stages"]:
            notes.append("%s (%s) is left out: its chapter data can't be read" % (p["title"], p["name"]))
            continue
        info = p["mod"] or {}
        c = {"package": p["package"], "chapter": p["stages"][0]["chapter"], "title": p["title"],
             "author": str(info.get("author") or ""), "kind": "mod" if p["kind"] == "mod" else "editor",
             "game_sha256": modlist.game_hash(p["folder"]), "pack_sha256": None, "_src": None}
        entry = entries.get(info.get("loader_id")) if p["kind"] == "mod" else None
        path = (entry or {}).get("path")
        # (an install pack with private modules, chapterpack.holds_private_modules, is never carried as it is: the
        # list gets a pack made again from the install, which leaves them out)
        if path and os.path.isfile(path) and not chapterpack.holds_private_modules(path):
            try:
                h = modlist.pack_hash(path)
            except modlist.ListError:
                h = None
            rec, t = info.get("pack_sha256"), _installed_at(info)   # (installs before lists: by the file's time)
            if h and (h == rec if rec else t is not None and os.path.getmtime(path) <= t + 2):
                c.update(pack_sha256=h, _src=("file", path))
        header = os.path.join(hd, p["name"] + ".header")
        if not c["_src"] and os.path.isfile(header):   # (its file is gone, or changed since: what is installed)
            c.update(pack_sha256=modlist.repack_hash(p["folder"], header), _src=("installed", p))
            if p["stages"][0]["stage"] != "stage%02d_00" % p["package"]:
                notes.append("%s was installed by an earlier level editor: install it again with the level editor's "
                             "Install, so that others get exactly the same" % p["title"])
        if not c["_src"]:
            notes.append("%s (%s) has no package header: the list names it but can't hold it" % (p["title"], p["name"]))
        # (the level's uuid, as its install recorded it; an install from before uuids: v5 of its pack hash, as install()
        # gives one, when the pack is the very file; else none, and the list's hashes alone say which it is: C3)
        u = info.get("uuid") if identity.is_uuid(info.get("uuid")) else None
        if not u and c["_src"] and c["_src"][0] == "file":
            try:
                u = identity.migrate_hodchapter(c["pack_sha256"])
            except identity.IdentityError:
                u = None
        c["uuid"] = identity.parse(u) if u else None
        chapters.append(c)
    game_mods = []
    for m in HODMODS.active(HODMODS.list(cfg)):   # (on and fitting this game: what really goes in)
        game_mods.append({"id": m["id"], "title": m["title"], "version": m["version"], "online": m["online"],
                          # (the options the player chose; files taken from the player's own games are not part
                          # of it: HoD's networking doesn't need the same mods, so no online rule depends on them)
                          "options": dict(m.get("chosen") or {}),
                          # (which of its files from the maker's own games it has: a player's import offers the
                          # optional ones they lack, so the mod is the same; not part of the set code)
                          **({"files_from": [x["id"] for x in m["resources"]["sources"] if x["state"] == "ready"]}
                             if m.get("resources") else {}),
                          "sha256": modlist.hodmod_hash(m["file"]),
                          "uuid": identity.parse(m["uuid"]) if identity.is_uuid(m.get("uuid")) else None,
                          "status": m["status"], "_file": m["file"],
                          # (its seated characters, for the room's "a character you don't have" mark; never in a list)
                          "_chars": [[c["uuid"], c["seat"], c["name"]] for c in m.get("characters") or []
                                     if c.get("seat") is not None]})
    official = [{"package": p["package"], "title": p["title"]} for p in pk if p["kind"] == "official"]
    return chapters, game_mods, official, notes


def _public(items, keep=()):
    return [{k: v for k, v in x.items() if not k.startswith("_") and (k != "status" or "status" in keep)} for x in items]


def _game_id(cfg):
    try:
        i = hodmod.identify(cfg["exe"])
        return {"family": i["family"], "build": i["build"]}
    except hodmod.PatchError:
        return {"family": gamepaths.build_family(cfg["exe"]), "build": None}


def current_list(cfg):
    """The setup as it is, for the page: its set code, what is in it, and how big the list is with its files."""
    chapters, game_mods, official, notes = current_setup(cfg)
    size = sum(os.path.getsize(g["_file"]) for g in game_mods)
    for c in chapters:
        s = c["_src"]
        if s:
            size += os.path.getsize(s[1]) if s[0] == "file" else sum(os.path.getsize(f) for _, f in modlist.folder_files(s[1]["folder"]))
    return {"set_code": modlist.set_code(chapters, game_mods), "chapters": _public(chapters),
            "game_mods": _public(game_mods, keep=("status",)), "official_dlc": official, "notes": notes,
            "files_size": size, "uncarried": [c["title"] for c in chapters if not c["_src"]]}


def _repack(p, header, out):
    """A .hodchapter made from an installed package: the files the game has."""
    d = os.path.join(p["folder"], "data", "stage", "stage%02d_def.dat" % p["package"])
    sd = StageDef.parse_all(open(d, "rb").read())[0]
    info = p["mod"] or {}
    chapterpack.export_package(p["folder"], header, out, {
        "title": p["title"], "author": str(info.get("author") or ""), "preferred_chapter": sd.chapter,
        "package": p["package"], "stage": sd.stage, "map": sd.map, "editor_id": str(info.get("editor_id") or ""),
        "music": sorted(own_cues(p["folder"])),
        # (the game mods it needs: Extended collision; export_package raises the format to 8 for it)
        "needs_hodmods": [h for h in (info.get("needs_hodmods") if isinstance(info.get("needs_hodmods"), list) else [])
                          if isinstance(h, str)],
        # (its own stage time limit, seconds, kept from its install: the Custom time limit game mod sets it)
        **({"time_limit": info["time_limit"]} if chapterpack.stagetime.seconds_ok(info.get("time_limit")) else {}),
        # (its music zones, kept from its install: the Music zones game mod plays them)
        **({"music_zones": chapterpack.musiczones.clean_zones(info.get("music_zones"), exe=(config() or {}).get("exe"))}
           if chapterpack.musiczones.clean_zones(info.get("music_zones"), exe=(config() or {}).get("exe")) else {}),
        # (its boss rules, kept from its install: Target tags and enemies that must be beaten, hodlib/bossrules.py)
        **({"boss_rules": chapterpack.bossrules_rows(info.get("boss_rules"))}
           if chapterpack.bossrules_rows(info.get("boss_rules")) else {}),
        # (its patrol paths, kept from its install: the enemy_paths kind, hodlib/enemypaths.py)
        **({"enemy_paths": enemypaths.clean_data(info.get("enemy_paths"))}
           if enemypaths.clean_data(info.get("enemy_paths")) else {}),
        # (a busy level's object memory, MiB, kept from its install: Bigger sound and object memory at least that size)
        **({"needs_object_heap_mib": info["needs_object_heap_mib"]}
           if chapterpack.objheap.need_of(info.get("needs_object_heap_mib")) else {}),
        # (the stamp of the tool that made the chapter, kept from its install; else this loader's)
        "made_with": version.read_made_with(info.get("made_with")) or version.made_with(version.LOADER)})
    chapterpack.read_manifest(out)   # (one the loader can install, or why not)


def _private_modules(items):
    """[(enemy name or file name, what it holds)] of enemy module files ([(name, bytes)]) that hold this machine's user
    folder or user name (modules built before the tools mapped paths away: never shared)."""
    from hodlib import enemymodule
    out = []
    for n, blob in items:
        left = enemymodule.private_hits(blob)
        if left:
            m = re.search(r"DLL_[A-Za-z0-9]{5}", os.path.basename(n))
            out.append((m.group(0) if m else os.path.basename(n), " and ".join(left)))
    return out


def _own_enemies():
    """The clone names (lower case) of the Enemy Maker's own enemies here (whose modules it can build again)."""
    try:
        from hodlib import enemylib
        return {str(e["clone"].get("name") or "").lower() for e in enemylib.list_all()
                if e.get("kind") == "clone" and isinstance(e.get("clone"), dict)}
    except Exception:  # noqa: BLE001  (a library that can't be read: none counts as theirs)
        return set()


def _list_privacy(title, src):
    """Refuse (PackError) to put a chapter in a list with files when one of its enemy modules holds this machine's user
    folder or user name: the file a list carries is copied as it is, and a repacked chapter's modules are those of its
    install. src: the chapter's _src (("file", path) or ("package", package))."""
    if src[0] == "file":
        try:
            items = [(n, b) for n, b in _pack_entries(src[1], "package/%s/" % customenemies.MODULES_DIR)
                     if n.lower().endswith((".dll", ".json"))]
        except (OSError, zipfile.BadZipFile, ValueError) as e:
            raise chapterpack.PackError("%s can't be put in the list: its file can't be read (%s)" % (title, e)) from None
        fix = "export or install that level again with the current tools, then make the list again"
    else:
        mods = os.path.join(src[1]["folder"], customenemies.MODULES_DIR)
        items = []
        for r, _, fs in os.walk(mods):
            if os.path.basename(r) in customenemies.PRIVATE_PROFILES:   # (never in a pack: chapterpack._write_pack)
                continue
            for f in fs:
                if f.lower().endswith((".dll", ".json")):
                    with open(os.path.join(r, f), "rb") as fh:
                        items.append((f, fh.read()))
        fix = None
    bad = _private_modules(items)
    if not bad:
        return
    if fix is None:
        if {n.lower() for n, _ in bad} <= _own_enemies():   # (their own enemies: the Enemy Maker builds them again)
            fix = ("build that enemy's modules again in the Enemy Maker (Build modules), install the level again, then "
                   "make the list again")
        else:
            fix = "install a newer version of that level (made with the current tools), then make the list again"
    raise chapterpack.PackError("%s can't be put in the list: its enemy module %s holds %s: %s"
                                % (title, bad[0][0], bad[0][1], fix))


def export_list(path, with_files):
    """Write the setup as a mod list (with_files: holding every chapter and game mod in it too)."""
    cfg = _need_configured()
    if not path or not os.path.isdir(os.path.dirname(os.path.abspath(path))):
        raise chapterpack.PackError("choose where to save the list")
    path = os.path.abspath(path)
    if not path.lower().endswith(modlist.EXT):
        path += modlist.EXT
    from hodlib.version import VERSION
    chapters, game_mods, official, notes = current_setup(cfg)
    files, work = {}, None
    try:
        if with_files:
            work = tempfile.mkdtemp(prefix="hodlist_", dir=DATA)
            for c in chapters:
                src = c["_src"]
                if not src:
                    continue
                c["file"] = "files/%s%s" % (c["pack_sha256"], chapterpack.EXT)
                try:   # (before anything is written: no user folder or user name leaves this machine)
                    _list_privacy(c["title"], src)
                except OSError as e:
                    raise chapterpack.PackError("%s can't be put in the list: %s" % (c["title"], e)) from None
                if src[0] == "file":
                    files[c["file"]] = src[1]
                    continue
                out = os.path.join(work, c["pack_sha256"] + chapterpack.EXT)
                try:
                    _repack(src[1], os.path.join(headers_dir(cfg), src[1]["name"] + ".header"), out)
                except (chapterpack.PackError, OSError, struct.error, IndexError) as e:
                    raise chapterpack.PackError("%s can't be put in the list: %s" % (c["title"], e)) from None
                if modlist.pack_hash(out) != c["pack_sha256"]:
                    raise chapterpack.PackError("%s changed while the list was being made: try again" % c["title"])
                files[c["file"]] = out
            for g in game_mods:
                g["file"] = "files/%s%s" % (g["sha256"], hodmod.EXT)
                files[g["file"]] = g["_file"]
        lst = {"format": modlist.FORMAT, "format_version": modlist.FORMAT_VERSION, "uuid": identity.mint(),
               "made": time.strftime("%Y-%m-%d %H:%M:%S"), "tools": VERSION, "game": _game_id(cfg),
               "set_code": modlist.set_code(chapters, game_mods), "chapters": _public(chapters),
               "game_mods": _public(game_mods), "official_dlc": official, "notes": notes}
        modlist.write(path, lst, files)
    finally:
        if work:
            shutil.rmtree(work, ignore_errors=True)
    return {"path": path, "set_code": lst["set_code"], "chapters": len(chapters), "game_mods": len(game_mods),
            "files": len(files), "size": os.path.getsize(path), "notes": notes}


def _list_path(req):
    """The list a request names: a file chosen in the dialog ({"path"}) or one dropped on the page ({"token"})."""
    tok = str(req.get("token") or "")
    if tok:
        if not re.match(r"^[0-9a-f]{16}\Z", tok):
            raise chapterpack.PackError("unknown list")
        p = os.path.join(IMPORTS, tok + modlist.EXT)
    else:
        p = os.path.abspath(str(req.get("path") or ""))
    if not os.path.isfile(p):
        raise chapterpack.PackError("the list file is not there any more: import it again")
    return p


def _free_chapter_path(title):
    stem = re.sub(r"[^A-Za-z0-9 _.-]", "_", title)[:60].strip(" .") or "chapter"
    os.makedirs(os.path.join(DATA, "mods"), exist_ok=True)
    dest, n = os.path.join(DATA, "mods", stem + chapterpack.EXT), 2
    while os.path.exists(dest):
        dest = os.path.join(DATA, "mods", "%s_%d%s" % (stem, n, chapterpack.EXT))
        n += 1
    return dest


def _charbuild_add(data, name):
    """A .hodmod made by Build a character (charhost/charbuild.py), added as a dropped one is (/api/mods/add)."""
    if len(data) > hodmod.MAX_ZIP:
        raise hodmod.PatchError("that character is too large for a game mod")
    added = HODMODS.add(data, name)
    _PKG_DIRTY[0] = True   # (a new version of a mod that is on: its package is made again)
    return added


def _add_from_list(cfg, path, lst):
    """Add the chapters and game mods a list holds that the player lacks (by their hashes) -> [titles]."""
    added, have, inst = [], set(), {}
    for m in _load("mods.json", []):
        try:
            if os.path.isfile(m["path"]):
                have.add(modlist.pack_hash(m["path"]))
        except modlist.ListError:
            pass
    for p in packages(cfg):
        if p["kind"] not in ("official", "music", "hodmod", "titles"):
            inst.setdefault(p["package"], set()).add(modlist.game_hash(p["folder"]))
    for c in lst["chapters"]:
        if not c["file"] or c["pack_sha256"] in have or c["game_sha256"] in inst.get(c["package"], ()):
            continue
        tmp = os.path.join(DATA, "mods", ".%s.tmp" % uuid.uuid4().hex[:8])
        os.makedirs(os.path.dirname(tmp), exist_ok=True)
        try:
            modlist.member_to(path, c["file"], tmp, chapterpack.MAX_BYTES)
            if modlist.pack_hash(tmp) != c["pack_sha256"]:
                raise chapterpack.PackError("%s in the list is damaged (its hash does not match)" % c["title"])
            chapterpack.read_manifest(tmp)
            dest = _free_chapter_path(c["title"])
            chapterpack.retry(os.replace, tmp, dest)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
        track(dest, True)
        have.add(c["pack_sha256"])
        added.append(c["title"])
    hm = {m["id"]: m for m in HODMODS.list(cfg) if not m.get("broken")}
    hashes = {modlist.hodmod_hash(m["file"]) for m in hm.values()}
    for g in lst["game_mods"]:
        if not g["file"] or g["sha256"] in hashes or (g["id"] in hm and hm[g["id"]]["builtin"]) or \
                _uuid_elsewhere(g, hm.values()) or _folded_into(g):   # (Add refuses a folded one: check_list says)
            continue
        with zipfile.ZipFile(path) as z:
            if z.getinfo(g["file"]).file_size > hodmod.MAX_ZIP:
                raise chapterpack.PackError("%s in the list is too large for a game mod" % g["title"])
            data = z.read(g["file"])
        if modlist.hodmod_hash(data) != g["sha256"]:
            raise chapterpack.PackError("%s in the list is damaged (its hash does not match)" % g["title"])
        HODMODS.add(data, g["id"] + hodmod.EXT)   # (in place of another version with the same id)
        _PKG_DIRTY[0] = True
        hashes.add(g["sha256"])
        added.append(g["title"])
    return added


_DECLINED = set()   # (game mods whose files from the player's own games they said they don't have: until the files
#                     are there or the loader restarts; readiness.py tells a room's host)


def set_declined(mod_id, on):
    """The import's "I don't have them" for a game mod's files from the player's own games."""
    p = HODMODS.patch_of(mod_id)
    if p is None or HODMODS.resources_of(p) is None:
        raise hodmod.PatchError("that mod takes no files from other games")
    (_DECLINED.add if on else _DECLINED.discard)(mod_id)
    ONLINE.recheck()   # (in a room: its host is told soon)
    return {"ok": True}


def _uuid_elsewhere(g, mods):
    """Whether a list's game mod (with its uuid) can't be added here as its file: the player has that mod under another
    id, or another mod under its id (Add refuses both, D1: check_list keeps the player's or says missing). C3."""
    u = g.get("uuid")
    if not u:
        return False
    for m in mods:
        mu = identity.parse(m["uuid"]) if identity.is_uuid(m.get("uuid")) else None
        if mu and (mu == u) != (m["id"] == g["id"]):
            return True
    return False


def _folded_into(g):
    """A list's game mod that is part of another now (Custom time limit, Music zones: Enhanced Level Editor Features
    since 2026-12-06) -> ("uuid", that mod's uuid) or ("id", its id); None for any other. By its uuid when the list
    gives one; an older list's entry by its id."""
    if identity.is_uuid(g.get("uuid")):
        u = levelrefs.FOLDED_UUIDS.get(identity.parse(g["uuid"]))
        return ("uuid", u) if u else None
    if not g.get("uuid") and g["id"] in levelrefs.FOLDED_IDS:
        return ("id", levelrefs.FOLDED_IDS[g["id"]])
    return None


def check_list(path, add=False):
    """How a mod list fits this setup (nothing changes; with `add`, the files it holds that are missing here are
    added first): each chapter and game mod found by its hash or not, and the plan that sets the game up as listed:
    {"mods": [{id, package, chapter}], "hm": {order, on, opts}}; "remove": packages the plan can't take out."""
    from hodlib.version import VERSION
    cfg = _need_configured()
    lst, members = modlist.read(path)
    added = _add_from_list(cfg, path, lst) if add and members else []
    st, pk = state(), packages(cfg)
    known = {m["id"] for m in st["mods"]}
    by_pack, by_uuid = {}, {}   # (the player's chapters by pack hash, and by level uuid: C3)
    for m in st["mods"]:
        if m.get("ok") and m.get("exists"):
            try:
                h = modlist.pack_hash(m["path"])
            except (modlist.ListError, OSError):
                continue
            by_pack.setdefault(h, []).append(m)
            u = m.get("uuid") if identity.is_uuid(m.get("uuid")) else None
            if not u:   # (a pack from before uuids: v5 of its pack hash, as install() gives it)
                try:
                    u = identity.migrate_hodchapter(h)
                except identity.IdentityError:
                    u = None
            if u:
                by_uuid.setdefault(identity.parse(u), []).append(m)
    inst = {}   # package number -> [(package, game hash)]
    for p in pk:
        if p["kind"] != "official" and p["stages"] and not _play_copy(p):
            inst.setdefault(p["package"], []).append((p, modlist.game_hash(p["folder"])))
    chapters, plan, used, keep = [], [], set(), set()
    for c in lst["chapters"]:
        r = {k: c[k] for k in ("title", "author", "package", "chapter")}
        there = next((p for p, gh in inst.get(c["package"], []) if gh == c["game_sha256"]
                      and any(s["chapter"] == c["chapter"] for s in p["stages"])), None)
        lid = (there["mod"] or {}).get("loader_id") if there else None
        mine = sorted((m for m in by_pack.get(c["pack_sha256"], []) if m["id"] not in used),
                      key=lambda m: not m.get("installed")) if c["pack_sha256"] else []
        # (the same level by its uuid in another file: another version of it, or one the list's maker repacked from
        # their install; it is planned at the listed numbers, a move rather than a second copy: UUID_IDENTITY §7)
        same = sorted((m for m in by_uuid.get(c["uuid"], []) if m["id"] not in used),
                      key=lambda m: not m.get("installed")) if c["uuid"] else []
        if there and lid in known and lid not in used:
            used.add(lid)
            plan.append({"id": lid, "package": c["package"], "chapter": c["chapter"]})
            r.update(status="installed", id=lid, why="in your game already")
        elif there:   # (installed as listed, but not by this copy's mod list: it stays, never taken out)
            keep.add(there["name"])
            r.update(status="installed", why="in your game already")
        elif mine:
            m, now = mine[0], mine[0].get("installed")
            used.add(m["id"])
            plan.append({"id": m["id"], "package": c["package"], "chapter": c["chapter"]})
            r.update(status="have", id=m["id"], why=(
                "you have it: it moves from package %d, chapter %d" % (now["package"], now["chapter"]) if now
                else "you have it: it goes in on Install"))
        elif c["file"]:
            r.update(status="in-file", why="in the list's files: added from there" +
                     ("; it takes the place of your other version (%s)" % os.path.basename(same[0]["path"]) if same else ""))
        elif same:
            m, now = same[0], same[0].get("installed")
            used.add(m["id"])
            plan.append({"id": m["id"], "package": c["package"], "chapter": c["chapter"]})
            r.update(status="other-version", id=m["id"], why=(
                "you have another version of it (%s): it %s; the list's maker has another file of it, so the set code "
                "may not match: ask them for the list saved with its files" % (
                    os.path.basename(m["path"]), "moves from package %d, chapter %d" % (now["package"], now["chapter"])
                    if now else "goes in on Install")))
        else:
            other = [m for m in st["mods"] if m["title"].lower() == c["title"].lower()] if not c["uuid"] else []
            r.update(status="missing", why="not among your chapters (found by its %s)" % (
                "uuid and hash" if c["uuid"] else "hash") +
                ("; yours (%s) is another version" % os.path.basename(other[0]["path"]) if other else "") +
                ": ask the list's maker for it, or for the list saved with its files")
        chapters.append(r)
    out = [{"id": m["id"], "title": m["title"], "package": m["installed"]["package"], "chapter": m["installed"]["chapter"]}
           for m in st["mods"] if m.get("installed") and m["id"] not in used]
    remove = []   # in the game, not in the list, and not the mod list's (the plan can't take them out)
    for p in pk:
        lid = (p["mod"] or {}).get("loader_id") if p["kind"] == "mod" else None
        if p["kind"] in ("official", "music", "hodmod", "titles") or _play_copy(p) or p["name"] in keep or lid in known:
            continue
        remove.append({"package": p["package"], "folder": p["name"], "title": p["title"], "kind": p["kind"]})
    hm = [m for m in HODMODS.list(cfg) if not m.get("broken")]
    by_hash = {}
    for m in hm:
        try:
            by_hash.setdefault(modlist.hodmod_hash(m["file"]), m)
        except modlist.ListError:
            pass
    by_id = {m["id"]: m for m in hm}
    by_mod_uuid = {}
    for m in hm:
        if identity.is_uuid(m.get("uuid")):
            by_mod_uuid.setdefault(identity.parse(m["uuid"]), m)
    gms, on, opts = [], [], {}
    fold_on = []   # (the mods that game mods the list names were folded into: on after the list's own, below)

    def needs_files(r, m, g, before=""):
        """A mod that needs files from the player's own games first: the Import runs its gear's file step (loader.js
        imFiles), then checks again; until then it stays off, set as listed, so it goes on as the maker has it."""
        lack = [s["label"] for s in m["resources"]["sources"] if s["required"] and s["state"] != "ready"]
        opts[m["id"]] = m["patch"].option_values(g["options"])
        r.update(status="needs-files", local=m["id"], sources=lack, declined=m["id"] in _DECLINED,
                 why=before + m["reason"] + ("; you said you don't have them" if m["id"] in _DECLINED else ""))

    def optional(r, m, g):
        """Optional files the list's maker gave the mod from their own games (files_from) that this player hasn't."""
        mine = {s["id"]: s for s in (m.get("resources") or {}).get("sources") or []}
        want = [mine[i] for i in g.get("files_from") or [] if i in mine and not mine[i]["required"] and
                mine[i]["state"] != "ready"]
        if want:
            r["optional"] = [s["label"] for s in want]
            r["why"] = (r["why"] + "; " if r["why"] else "") + "the list's maker also gave it the optional files " \
                "from their own %s: choose yours in its settings (the gear) to have it the same" % " and ".join(r["optional"])

    for g in lst["game_mods"]:
        r = {"title": g["title"], "id": g["id"], "version": g["version"], "options": g["options"]}
        # (Custom time limit, Music zones: part of Enhanced Level Editor Features since 2026-12-06. A list from older
        # tools that names one means that mod: on, as it is set here)
        f = _folded_into(g)
        into = (by_mod_uuid if f[0] == "uuid" else by_id).get(f[1]) if f else False
        if into is not False:
            if into and into["status"] == "incompatible":
                r.update(status="unusable", local=into["id"], why="it is part of %s now, which can't be on in your "
                         "game: %s" % (into["title"], into["reason"]))
            elif into and into["status"] in ("needs-files", hodmods.playerhost.STATUS):
                r.update(status="unusable", local=into["id"], why="it is part of %s now, which %s" % (
                    into["title"], into["reason"]))
            elif into:
                fold_on.append(into)
                r.update(status="have", local=into["id"], why="part of %s now" % into["title"])
            else:
                r.update(status="missing", why="it is part of Enhanced Level Editor Features now, which your tools "
                         "don't have")
            gms.append(r)
            continue
        # (the player's version of it: by its uuid when the list gives one, whatever its id is here; the same id with
        # another uuid is another mod. An older list's entry: by id, as before: C3)
        m = by_hash.get(g["sha256"])
        local = by_mod_uuid.get(g["uuid"]) if g.get("uuid") else by_id.get(g["id"])
        clash = by_id.get(g["id"]) if g.get("uuid") and not local else None
        if m and m["status"] == "incompatible":   # (left off: Install would wait on it, and nothing else would go in)
            r.update(status="unusable", local=m["id"], why="it can't be on in your game: %s" % m["reason"])
        elif m and m["status"] == "needs-files" and m.get("resources"):
            needs_files(r, m, g)
        elif m and m["status"] in ("needs-files", hodmods.playerhost.STATUS):   # (left off until clone building is
            # set up)
            r.update(status="unusable", local=m["id"], why=m["reason"])
        elif m and m["id"] not in on:
            on.append(m["id"])
            opts[m["id"]] = m["patch"].option_values(g["options"])
            r.update(status="have", local=m["id"], why="")
            optional(r, m, g)
        elif g["file"] and not (local and local["builtin"]) and not _uuid_elsewhere(g, hm):
            r.update(status="in-file", why="in the list's files: added from there" +
                     (" (in place of your version %s)" % local["version"] if local else ""))
        elif local and local["status"] == "needs-files" and local.get("resources"):
            needs_files(r, local, g, "you have version %s, which " % local["version"])
        elif local and local["status"] in ("needs-files", hodmods.playerhost.STATUS):   # (yours needs clone building
            # first: left off until then)
            r.update(status="unusable", local=local["id"], why="you have version %s, which %s" % (local["version"], local["reason"]))
        elif local:   # (another version of it: kept on, set as listed, rather than turned off)
            if local["status"] != "incompatible" and local["id"] not in on:
                on.append(local["id"])
                opts[local["id"]] = local["patch"].option_values(g["options"])
            r.update(status="other-version", local=local["id"],
                     why="you have version %s%s; the list's is version %s, another file: yours stays on, set as listed" % (
                         local["version"], ", which comes with your tools (the list was made with tools %s)"
                         % (lst["tools"] or "?") if local["builtin"] else "", g["version"]))
            optional(r, local, g)
        else:
            r.update(status="missing", why="not among your game mods (found by its %s)%s: ask the list's maker for it" % (
                "uuid and hash" if g.get("uuid") else "hash",
                "; yours named %s is another mod" % g["id"] if clash else ""))
        gms.append(r)
    for m in fold_on:   # (a mod the list's folded entries name: on, set as it is here, unless the list set it already)
        if m["id"] not in on:
            on.append(m["id"])
            opts[m["id"]] = m["patch"].option_values(m.get("chosen"))
    for m in hm:   # ("I don't have them" counts until the mod's files are there)
        if m["status"] != "needs-files":
            _DECLINED.discard(m["id"])
    listed = {g.get("local") for g in gms if g["status"] in ("needs-files", "unusable")}   # (in the list, off until set up)
    off = [{"id": m["id"], "title": m["title"]} for m in hm if m["enabled"] and m["id"] not in on and m["id"] not in listed]
    order = on + [m["id"] for m in hm if m["id"] not in on]
    plan_hm = {"order": order, "on": {i: i in on for i in order},
               "opts": {m["id"]: opts.get(m["id"], dict(m.get("chosen") or {})) for m in hm}}
    notes = []
    if not lst["code_ok"]:
        notes.append("the set code written in the list does not fit what it lists (was it edited?): what it lists counts")
    mine = _game_id(cfg)
    theirs = lst["game"]
    if theirs["family"] and mine["family"] and (theirs["family"] != mine["family"] or
                                                 (theirs["build"] and mine["build"] and theirs["build"] != mine["build"])):
        notes.append("the list was made with %s; your game is %s: online play between different game builds may not work"
                     % (theirs["build"] or theirs["family"], mine["build"] or mine["family"]))
    if lst["tools"] and lst["tools"] != VERSION:
        notes.append("the list was made with the tools %s, yours are %s" % (lst["tools"], VERSION))
    their_dlc = {d["package"]: d["title"] for d in lst["official_dlc"]}
    my_dlc = {p["package"]: p["title"] for p in pk if p["kind"] == "official"}
    lack = [their_dlc[n] for n in sorted(set(their_dlc) - set(my_dlc))]
    extra = [my_dlc[n] for n in sorted(set(my_dlc) - set(their_dlc))]
    if lack:
        notes.append("the list's maker has official DLC you don't: %s" % ", ".join(lack))
    if extra:
        notes.append("you have official DLC the list's maker doesn't: %s" % ", ".join(extra))
    if any(_play_copy(p) for p in pk):
        notes.append("your level editor's Play copy (chapter %d) stays unless a chapter of the list needs its package number "
                     "(then it goes; the next Play makes it again): it is not part of any list" % chapterpack.EDITOR_CHAPTER)
    cur = modlist.set_code(*current_setup(cfg)[:2])
    return {"list": {"made": lst["made"], "tools": lst["tools"], "game": lst["game"], "set_code": lst["set_code"],
                     "chapters": len(lst["chapters"]), "game_mods": len(lst["game_mods"]), "files": len(members)},
            "current_code": cur, "same": cur == lst["set_code"], "chapters": chapters, "game_mods": gms,
            "out": out, "off": off, "remove": remove, "added": added, "notes": notes,
            # (game mods of the list that are part of another now: its set code, made with their hashes, can't be
            # reached here, B-loader-list-code-folded)
            "folded": [g["title"] for g in lst["game_mods"] if _folded_into(g)],
            "plan": {"mods": plan, "hm": plan_hm},
            "complete": all(c["status"] in ("have", "installed") for c in chapters) and all(g["status"] == "have" for g in gms),
            # (what of it this player can't turn on although they have the mod: for the player, and in a room for
            # its host, readiness.py)
            "cant": [dict(c, text=readiness.player_line(c)) for c in readiness.cant_from_report({"game_mods": gms})]}


def keep_upload(handler):
    """A list dropped on the page, streamed to loader_data/imports -> (token, path). Lists older than a day go."""
    os.makedirs(IMPORTS, exist_ok=True)
    for f in os.listdir(IMPORTS):
        full = os.path.join(IMPORTS, f)
        try:
            if time.time() - os.path.getmtime(full) > 86400:
                os.remove(full)
        except OSError:
            pass
    n = int(handler.headers.get("Content-Length", "0") or 0)
    if n <= 0 or n > modlist.MAX_BUNDLE:
        raise chapterpack.PackError("that list file is too large" if n > 0 else "the list file is empty")
    tok = uuid.uuid4().hex[:16]
    dest = os.path.join(IMPORTS, tok + modlist.EXT)
    try:
        with open(dest, "wb") as f:
            while n:
                b = handler.rfile.read(min(n, 1 << 20))
                if not b:
                    raise chapterpack.PackError("the list file arrived cut off: try again")
                f.write(b)
                n -= len(b)
    except BaseException:
        if os.path.exists(dest):
            os.remove(dest)
        raise
    return tok, dest


# ---------------------------------------------------------------- saves
def saves(cfg=None):
    cfg = cfg or config()
    out = []
    root = cfg.get("content_root", "")
    for d in sorted(glob.glob(os.path.join(glob.escape(root), "*", TITLE_ID, "00000001", "*", "savedata.dat"))):
        xuid = os.path.relpath(d, root).split(os.sep)[0]
        if xuid != "0000000000000000":
            out.append({"xuid": xuid, "path": d, "modified": time.strftime("%Y-%m-%d %H:%M", time.localtime(os.path.getmtime(d)))})
    return out


def save_folders(cfg):
    """[(profile/save name, folder)]: every save folder of the game (the folder holding a savedata.dat)."""
    root = cfg.get("content_root") or ""
    if not root:
        return []
    return [(os.path.relpath(os.path.dirname(d), root), os.path.dirname(d)) for d in
            sorted(glob.glob(os.path.join(glob.escape(root), "*", TITLE_ID, "00000001", "*", "savedata.dat")))]


def start_save_backup(cfg):
    """Before every start from the Mod Loader (the game closed): a level editor Play's save that was never put back
    (its editor closed while the game ran) is put back first, then every profile's saves are backed up to
    save_backups and the automatic backups pruned to the setting (hodlib/savebackups.py). -> notes for the start's
    message. A backup that fails never stops the start (it is said); a Play still starting its game does."""
    notes = []
    rec = savebackups.play_pending(DATA)
    if rec and savebackups.starting(rec):
        raise chapterpack.PackError("the game was not started: the level editor's Play is starting the game (wait for "
                                    "it, or press Stop in the editor)")
    if rec:
        try:
            res = savebackups.play_restore(DATA, lambda root: save_folders({"content_root": root}),
                                           game_running=game_running)
        except savebackups.Busy:
            res = None
        except OSError as e:
            raise chapterpack.PackError("the game was not started: the save of the level editor's last Play could "
                                        "not be put back as it was before it (%s; its backup: %s)" % (e, rec["backup"])) from None
        if res:
            notes.append(savebackups.note(res, recovered=True))
    try:
        savebackups.start_backup(HODMODS, cfg, DATA, save_folders(cfg))   # (none when the newest is the same)
    except Exception as e:  # noqa: BLE001  (never stops the start: said in its message)
        traceback.print_exc()
        notes.append("your saves could not be backed up before this start (%s)" % e)
    return notes


# savedata.dat is the game's 15104-byte save block as is (no checksum; big-endian). Per chapter N (1..32) and
# difficulty h (0 normal, 1 hard), i = 2(N-1)+h. Verified in game: the reset chapter shows no records, others keep theirs.
SAVE_SIZE = 15104
SAVE_HIGH_SCORE = 13020    # int32[64], -1 = none
SAVE_BEST_TIME = 13276     # int32[64], hundredths of a second; 600000 = none
SAVE_MUSIC = 13520         # + 12N: uint32[3] music chosen for the chapter (0 = the stage's own)
SAVE_MUSIC_SET = 13913     # + 3N: u8[3] flags for those choices
SAVE_CLEARED = 14012       # u8[64]: cleared (unlocks the next chapter)


def _save_xuid(path):
    """The profile of one of the game's saves (saves()), else PackError."""
    for s in saves():
        if os.path.normcase(os.path.abspath(path)) == os.path.normcase(s["path"]):
            return s["xuid"]
    raise chapterpack.PackError("unknown save file")


def export_save(path, dest):
    """A .hodsave of this save with its numbers.json, for "Import a save" on another PC (UUID piece C2)."""
    from hodlib import modstores, saveremap
    try:
        with modstores.StoreLock(config().get("content_root") or ""):   # (numbers.json is next to the save)
            return saveremap.export_save(path, _save_xuid(path), DATA, dest)
    except (saveremap.RemapError, modstores.StoreError, OSError) as e:
        raise chapterpack.PackError("the save could not be exported (%s)" % e) from None


def import_save(path, src):
    """Another PC's save (a .hodsave, or a bare savedata.dat) in place of this one, the current one kept in
    save_backups; the next Start puts it in this PC's numbers (UUID piece C2)."""
    from hodlib import modstores, saveremap
    _need_game_closed()
    try:
        with modstores.StoreLock(config().get("content_root") or ""):   # (numbers.json is next to the save)
            return saveremap.import_save(src, path, _save_xuid(path), DATA)
    except (saveremap.RemapError, modstores.StoreError, OSError) as e:
        raise chapterpack.PackError("the save could not be imported (%s)" % e) from None


def stores_api(action, req):
    """Mod save data (hodlib/modstores.py, MOD_SAVE_DATA_DESIGN §6): the behaviour mods' stores next to the game save.
    Every change holds store.lock and refuses while any game runs; each copies what it deletes or replaces into
    <content root>\\hodmods\\_backups first."""
    from hodlib import modstores
    cfg = _need_configured()
    root = cfg.get("content_root") or ""
    u, x = req.get("uuid32") or None, req.get("xuid") or None
    kind, date = str(req.get("kind") or "store"), str(req.get("date") or "")
    try:
        if action == "list":   # (read only: no lock; the actions are greyed out while a game holds it)
            installed, versions = {}, {}
            for m in HODMODS.list(cfg):
                if not m.get("broken") and m.get("uuid"):
                    installed[modstores.uuid32(m["uuid"])] = m["title"]
                    if isinstance(m.get("version"), int):
                        versions[modstores.uuid32(m["uuid"])] = m["version"]
            held = modstores.lock_held(root) if os.path.isdir(root) else False
            return {"stores": modstores.list_stores(root, installed, x, versions), "locked": held,
                    "game": modstores.game_running(), "folder": modstores.base(root),
                    "why_off": modstores.check_root(root, os.path.dirname(gamepaths.game_exe(cfg["exe"]))),
                    "proxy": HODMODS.stores_ready(cfg), "backups": modstores.backups(root),
                    "lock_exe": modstores.lock_info(root).get("exe", "")}
        if action == "view":
            status, text = modstores.view(root, u, x, kind, date)
            return {"status": status, "text": text}
        if action == "remove_note":
            return {"text": modstores.remove_note(root, gamepaths.game_exe(cfg.get("exe")) or "")}
        if action == "export":
            return {"result": modstores.export(root, str(req["to"]), u, x)}
        if action == "import_plan":
            versions = {modstores.uuid32(m["uuid"]): m["version"] for m in HODMODS.list(cfg)
                        if not m.get("broken") and m.get("uuid") and isinstance(m.get("version"), int)}
            return {"plan": modstores.import_plan(root, str(req["from"]), u, x, versions, HODMODS.stores_big(cfg))}
        if action == "import":
            return {"result": modstores.import_stores(root, str(req["from"]), u, x, bool(req.get("replace")),
                                                       big=HODMODS.stores_big(cfg))}
        if action == "clear":
            n, bk = modstores.clear(root, u, x)
            return {"cleared": n, "backup": bk}
        if action == "restore":
            return {"backup": modstores.restore_set_aside(root, u, x, date)}
        if action == "delete":   # (a set-aside store, or one damaged file: {name})
            if req.get("name"):
                return {"backup": modstores.delete_bad(root, u, x, str(req["name"]), kind, date)}
            return {"backup": modstores.delete_set_aside(root, u, x, date)}
        if action == "prune":
            return {"deleted": modstores.delete_old_backups(root)}
    except (modstores.StoreError, OSError, KeyError) as e:
        raise chapterpack.PackError(str(e) if not isinstance(e, KeyError) else "missing %s" % e) from None
    raise chapterpack.PackError("unknown mod save action")


def clear_chapters(path, chapters, cleared=False):
    """Reset what the save remembers about these chapters (high scores, best times, music choices; with
    `cleared` also the cleared flags, which locks the chapters after them until cleared again).
    A copy of the save is kept in loader_data/save_backups."""
    _need_game_closed()
    if os.path.normcase(os.path.abspath(path)) not in {os.path.normcase(s["path"]) for s in saves()}:
        raise chapterpack.PackError("unknown save file")
    data = bytearray(open(path, "rb").read())
    if len(data) != SAVE_SIZE:
        raise chapterpack.PackError("unexpected save size %d (expected %d)" % (len(data), SAVE_SIZE))
    os.makedirs(os.path.join(DATA, "save_backups"), exist_ok=True)
    backup = os.path.join(DATA, "save_backups", "savedata_%s_%s.dat" % (time.strftime("%Y%m%d-%H%M%S"), uuid.uuid4().hex[:6]))
    shutil.copyfile(path, backup)
    for c in chapters:
        if not 1 <= c <= MAX_STAGES:
            continue
        for h in (0, 1):
            i = 2 * (c - 1) + h
            struct.pack_into(">i", data, SAVE_HIGH_SCORE + 4 * i, -1)
            struct.pack_into(">i", data, SAVE_BEST_TIME + 4 * i, 600000)
            if cleared:
                data[SAVE_CLEARED + i] = 0
        data[SAVE_MUSIC + 12 * c:SAVE_MUSIC + 12 * c + 12] = bytes(12)
        data[SAVE_MUSIC_SET + 3 * c:SAVE_MUSIC_SET + 3 * c + 3] = bytes(3)
    tmp = path + ".%s.tmp" % uuid.uuid4().hex[:6]
    try:
        with open(tmp, "wb") as f:
            f.write(data)
        chapterpack.retry(os.replace, tmp, path)   # (a sync client may hold the save for a moment)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return backup


def _clear_context(path):
    """What Clear Save Data Options needs for one of the game's saves (hodlib/saveclear.py): (cfg, xuid, root, data,
    numbers, from_record, name, owner, chapter_title, rows_files, stores, notes)."""
    from hodlib import itemslots, modstores, saveclear, saveremap
    cfg = _need_configured()
    xuid = _save_xuid(path)
    root = cfg.get("content_root") or ""
    with open(path, "rb") as f:
        data = f.read()
    if len(data) != SAVE_SIZE:
        raise chapterpack.PackError("unexpected save size %d (expected %d)" % (len(data), SAVE_SIZE))
    pk = packages(cfg)
    try:
        cat = identity.Catalog.load(os.path.join(DATA, "identity.json"))
        kept = cat.other.get("numbers") if isinstance(cat.other.get("numbers"), dict) else {}
    except identity.IdentityError:
        cat, kept = None, {}
    now = installed_numbers(pk)
    other = {k: merge_numbers(kept.get(k) if isinstance(kept.get(k), dict) else {}, now[k]) for k in NUMBER_KINDS}
    notes = []
    try:
        nums_now = saveremap.current_numbers(itemslots.load_registry(HODMODS.slots_path), other)
    except saveremap.RemapError as e:
        nums_now, notes = other, ["this install's item numbers could not be read (%s)" % e]
    try:
        numbers, from_record = saveclear.save_numbering(path, xuid, DATA, data, nums_now)
    except saveremap.RemapError as e:
        raise chapterpack.PackError("the number record of this save can't be read (%s): press Start once, then try "
                                    "again" % e) from None
    if not from_record:
        notes.append("this save has no number record yet (no Start since the tools began keeping one): it is read "
                     "in this install's numbers")
    titles, own = {}, {}   # (uuid -> name of what is installed; custom enemy uuid -> its level's uuid)
    chapter_titles = {}
    for p in pk:
        mod = p.get("mod") or {}
        for s in p["stages"]:
            chapter_titles.setdefault(s["chapter"], p["title"])
        if identity.is_uuid(mod.get("uuid")):
            u = identity.parse(mod["uuid"])
            titles[u] = p["title"]
            if p["kind"] == "mod":
                for e in installed_numbers([p])["enemy_record"]:
                    own[e] = u
    installed32 = {}
    for m in HODMODS.list(cfg):
        if not m.get("broken") and identity.is_uuid(m.get("uuid")):
            titles.setdefault(identity.parse(m["uuid"]), m["title"])
            installed32[modstores.uuid32(m["uuid"])] = m["title"]

    def name(u):
        return titles.get(u) or (cat.name(u) if cat else None)

    def owner(u):
        return own.get(u) or (cat.owner(u) if cat else None)

    def chapter_title(n):
        if n in chapter_titles:
            return chapter_titles[n]
        if n <= BASE_CHAPTERS:
            return "Base game chapter %d" % n
        if n <= RESERVED:
            return "Official DLC chapter %d" % n
        if n == chapterpack.EDITOR_CHAPTER:
            return "Kept for the level editor's Play"
        return None
    rows, bad = saveclear.rows_files(root, xuid) if os.path.isdir(root) else ([], [])
    notes += ["%s: not offered" % b for b in bad]
    stores = modstores.list_stores(root, installed32, xuid) if os.path.isdir(root) else []
    return cfg, xuid, root, data, numbers, from_record, name, owner, chapter_title, rows, stores, notes


def clear_options(path):
    """Clear Save Data Options: the groups of what this save keeps for the tools' content (read only)."""
    from hodlib import saveclear
    _cfg, xuid, _root, data, numbers, from_record, name, owner, ctitle, rows, stores, notes = _clear_context(path)
    groups = saveclear.options(data, numbers, name, owner, ctitle, rows, stores, xuid)
    return {"groups": groups, "from_record": from_record, "notes": notes, "game_running": game_running()}


def clear_selected(path, keys, uncleared=None):
    """Clear what was ticked in Clear Save Data Options (the game closed; one backup of the save and one zip of the
    mod files first) -> {"backup", "mods_backup", "lines"}."""
    from hodlib import modstores, saveclear
    _need_game_closed()
    _cfg, xuid, root, data, numbers, _fr, name, owner, ctitle, rows, stores, _n = _clear_context(path)
    groups = saveclear.options(data, numbers, name, owner, ctitle, rows, stores, xuid)

    def write(p, b):   # (temp + replace; a sync client may hold the save for a moment)
        tmp = p + ".%s.tmp" % uuid.uuid4().hex[:6]
        try:
            with open(tmp, "wb") as f:
                f.write(b)
            chapterpack.retry(os.replace, tmp, p)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
    try:
        return saveclear.clear(path, xuid, DATA, root, [str(k) for k in keys], numbers, groups, owner,
                               uncleared if isinstance(uncleared, dict) else bool(uncleared), rows, write)
    except (saveclear.ClearError, modstores.StoreError) as e:
        raise chapterpack.PackError("nothing was cleared: %s" % e) from None
    except OSError as e:   # (the backups were made before the first change)
        raise chapterpack.PackError("the clear stopped: %s (the backups in save_backups and hodmods\\_backups hold "
                                    "what was there)" % e) from None


# ---------------------------------------------------------------- game mods' own packages (hodlib/modpackage.py)
def _hodmod_package_number(cfg, spec, taken, free_now):
    """A free package number for a game mod's package: at most its max_package, not the numbers custom enemies need
    unless it must be that low, from the top down (chapters take the low ones first)."""
    free = [n for n in free_now if n <= spec["max_package"] and n not in taken]
    best = sorted((n for n in free if n not in customenemies.PREFERRED_PACKAGES), reverse=True) or sorted(free, reverse=True)
    if not best:
        raise chapterpack.PackError("no free package number up to %d is left for %s" % (spec["max_package"], spec["title"]))
    return best[0]


_PKG_DIRTY = [False]   # (game mods changed while the game ran: their packages are put right once it is closed)
_PKG_NOTES = []        # (what the last sync had to say: shown on the page)
_IN_SYNC = [False]     # (a sync is running: the state() it asks for numbers never starts another)
_PKG_FAILED = [None]   # (the wanted set of the last sync that failed: the page's look doesn't retry it each time)
_PKG_BUILDING = []     # (the last sync's failures that are only host library builds running: Start waits for those)
_WAIT = {"token": None, "pressed": 0.0, "anyway": False}   # (anyway: launch_game's, kept for the start after the build)
# (the Start press waiting for host library builds: _start_after_build)
_WAIT_LOCK = threading.Lock()
START_WAIT_MAX = 180 * 60   # (a start left waiting longer than this is dropped: never a game that opens much later;
#                            the CotM enemies' first build is ten modules of a few minutes each, more on a slow PC;
#                            the page's Cancel ends a wait at any time)
WAIT_NOTE = os.path.join(DATA, "start_wait.json")   # (written while a start waits for a build, removed when the wait
#                                                     ends: one left at the next open means HoD Tools closed while it
#                                                     waited, and the page says so: wait_left_over)


EDITOR_CHANGED = os.path.join(DATA, "editor_changed.json")   # (written by the Level Editor, its own process, when it
#                                                             changes what the game gets: a Start that waits for a build
#                                                             and was pressed before it is dropped, as a change in the
#                                                             Mod Loader's own page drops it)


def note_editor_change(what):
    """Called from the Level Editor's process (it imports this module, but its LOCK and _WAIT are not the Mod
    Loader's): what it changed, said on the page ("a level was installed"), with the time, for _editor_change_since."""
    try:
        os.makedirs(os.path.dirname(EDITOR_CHANGED), exist_ok=True)
        tmp = EDITOR_CHANGED + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"time": time.time(), "what": str(what)}, f)
        os.replace(tmp, EDITOR_CHANGED)
    except OSError:   # (only this call-off is lost: the waiting start goes ahead as before)
        pass


def _editor_change_since(pressed):
    """What the Level Editor changed after a Start pressed at `pressed` (note_editor_change), or ""."""
    try:
        with open(EDITOR_CHANGED, encoding="utf-8") as f:
            v = json.load(f)
        if isinstance(v, dict) and float(v.get("time") or 0) > float(pressed or 0):
            return str(v.get("what") or "a change")
    except (OSError, ValueError, TypeError):
        pass
    return ""


def _wait_note(pressed):
    """Write the waiting start down (under _WAIT_LOCK, as the "waiting" message is set)."""
    try:
        os.makedirs(os.path.dirname(WAIT_NOTE), exist_ok=True)
        with open(WAIT_NOTE, "w", encoding="utf-8") as f:
            json.dump({"pressed": pressed, "since": time.time()}, f)
    except OSError:   # (only the next open's message is lost)
        pass


def _wait_note_clear():
    try:
        os.remove(WAIT_NOTE)
    except OSError:
        pass


def wait_left_over():
    """At the Mod Loader's start: a start that was waiting for a build when HoD Tools closed (its note still there) is
    not resumed (closing the tools is a way to call it off, and the game must never open much later): the page says
    it was dropped -> whether one was."""
    if not os.path.isfile(WAIT_NOTE):
        return False
    pressed = 0.0
    try:
        with open(WAIT_NOTE, encoding="utf-8") as f:
            v = json.load(f)
        pressed = float(v.get("pressed") or 0) if isinstance(v, dict) else 0.0
    except (OSError, ValueError, TypeError):
        pass
    _wait_note_clear()
    when = (" (pressed at %s)" % time.strftime("%H:%M", time.localtime(pressed))) if pressed > 0 else ""
    _launch_set(state="idle", msg="Start was waiting for a build when HoD Tools closed%s, so the game was not "
                "started: press Start again (it waits again if a build is still needed)" % when, missing=[], found=[],
                time=time.time())
    return True


def _wait_arm(pressed=None, anyway=False):
    """A new Start press: it replaces any waiting one -> its token. anyway: launch_game's, for the start after the build."""
    token = object()
    with _WAIT_LOCK:
        _WAIT.update(token=token, pressed=pressed or time.time(), anyway=bool(anyway))
    return token


def _wait_cancel(token=None, why=None):
    """End the wait (only token's, when given) -> whether a start was waiting. why: the page is told the waiting start
    was called off; without it the "waiting" message is only cleared (msg "": the page shows nothing new), as when the
    request that cancels it has its own result to show."""
    with _WAIT_LOCK:
        was = _WAIT["token"] is not None and (token is None or _WAIT["token"] is token)
        if was:
            _WAIT.update(token=None, pressed=0.0, anyway=False)
            _wait_note_clear()
    if was:
        if why:
            _launch_set(state="idle", msg="the start that waited for a build was called off: " + why, missing=[],
                        found=[], time=time.time())
        else:
            _launch_set(state="idle", msg="", missing=[], found=[])
    return was


def _free_count(cfg):
    """How many package folders the content folder holds (a freed number changes it)."""
    mk = marketplace(cfg)
    try:
        return len(os.listdir(mk)) if os.path.isdir(mk) else 0
    except OSError:
        return 0


def _pkg_wanted(cfg, mods=None):
    mods = HODMODS.list(cfg) if mods is None else mods
    return [(m, spec) for m in HODMODS.active(mods) for spec in m["patch"].m.get("packages") or []]


def _pkg_in_use(cfg):
    """Whether any game mod package is installed or any mod file has packages (else a sync has nothing to do)."""
    try:
        mk = marketplace(cfg)
        return any(modpackage.FOLDER_RE.match(d) for d in (os.listdir(mk) if os.path.isdir(mk) else [])) or \
            any(p.m.get("packages") for p in HODMODS.patches())
    except (OSError, ValueError):
        return True   # (unsure: the sync finds out and says so)


def hodmod_packages_differ(cfg, mods=None):
    """Whether the installed game mods' packages are not the set the mods that are on want (cheap: names only); a set
    that failed last time counts as the same until something changes."""
    try:
        mk = marketplace(cfg)
        if not any(modpackage.FOLDER_RE.match(d) for d in (os.listdir(mk) if os.path.isdir(mk) else [])) and \
                not any(m["patch"].m.get("packages") for m in (mods or []) if m.get("patch")) and \
                (mods is not None or not any(p.m.get("packages") for p in HODMODS.patches())):
            return False   # (nothing uses packages: no scan)
        want = {(m["id"], s["id"]) for m, s in _pkg_wanted(cfg, mods)}
        have = set(modpackage.installed(mk))
    except (OSError, ValueError):
        return False
    return want != have and _PKG_FAILED[0] != (frozenset(want), frozenset(have), _free_count(cfg))


def hodmod_packages_sync(cfg, failed=None):
    """The game mods' own packages as the mods that are on want them (the game closed): each installed, under the
    number it has or a free one, made again when its files changed; packages of mods that are off or gone are taken
    out. -> notes; `failed` (a list) gets every package that could not be put right."""
    if _IN_SYNC[0]:
        return []
    _IN_SYNC[0] = True
    fl = [] if failed is None else failed
    _PKG_BUILDING[:] = []
    try:
        notes = _hodmod_packages_sync(cfg, fl)
        if fl:   # (also an early stop: the page's look doesn't run it again until something changes)
            _PKG_FAILED[0] = _pkg_snapshot(cfg)
        return notes
    except Exception as e:  # noqa: BLE001  (anything unexpected: recorded, so the page's look doesn't repeat it)
        fl.append(str(e))
        _PKG_FAILED[0] = _pkg_snapshot(cfg)
        raise
    finally:
        _IN_SYNC[0] = False


def _pkg_snapshot(cfg):
    """(wanted, installed, folder count): what a failed sync saw, so the page's look tries again only after a change."""
    try:
        return (frozenset((m["id"], s["id"]) for m, s in _pkg_wanted(cfg)),
                frozenset(modpackage.installed(marketplace(cfg))), _free_count(cfg))
    except Exception:  # noqa: BLE001
        return None


def _hodmod_packages_sync(cfg, failed):
    from hodlib import build_package
    _PKG_DIRTY[0] = False
    mk, hd = marketplace(cfg), headers_dir(cfg)
    notes = []
    try:
        wanted = _pkg_wanted(cfg)
        dup = []
        have = modpackage.installed(mk, dup)
    except (OSError, hodmod.PatchError) as e:
        failed.append(str(e))
        return notes + ["game mods' packages could not be checked (%s)" % e]
    keys = {(m["id"], s["id"]) for m, s in wanted}
    for inst in [v for k, v in have.items() if k not in keys] + dup:   # (off, gone, unreadable or a second copy:
        try:                                                           # out first, so their numbers are free again)
            modpackage.uninstall(mk, hd, inst["package"], inst["name"])
        except modpackage.ModPackageError as e:
            notes.append(str(e))
            failed.append(str(e))
    free_now = []
    if any(not have.get((m["id"], s["id"])) or have[(m["id"], s["id"])]["package"] > s["max_package"] for m, s in wanted):
        try:
            free_now = state(sync=False)["free_packages"]
        except Exception as e:  # noqa: BLE001  (no number can be picked then: each says so below)
            notes.append("free package numbers could not be found (%s)" % e)
    gd = game_data_dir(cfg)
    # (package files made from the game's own: as the game has them; mk lets a package's def-clone / table-row read
    # its pinned source from an official DLC package, never one of ours: hodmod.Stack.dlc_folder)
    stack = hodmod.Stack(gd, HODMODS.game_files(cfg), mk if cfg.get("content_root") else None)
    try:
        other_dirs = [d for d in (os.listdir(mk) if os.path.isdir(mk) else []) if not d.endswith(".old")
                      and not d.startswith("hodmod_") and os.path.isdir(os.path.join(mk, d, "000info"))]
    except OSError as e:
        failed.append(str(e))
        return notes + ["the content folder could not be read (%s)" % e]

    def same(path, data):   # (a byte-for-byte copy of the game's or another package's file: whichever the game reads
        # is the same; a host character's weapon art, CHARACTER_HOST_DESIGN.md §12g, is one: resrecipes host-weapon-art)
        try:
            if os.path.getsize(path) != len(data):
                return False
            with open(path, "rb") as f:
                return f.read() == data
        except OSError:
            return False

    def clashes(files, own_name):
        """(path, folder) pairs where the package's files are also the game's own or another package's (other bytes)."""
        out = [(r, "the game") for r in files if r.startswith("data/") and gd and os.path.isfile(os.path.join(gd, *r.split("/")))
               and not same(os.path.join(gd, *r.split("/")), files[r])]
        return out + [(r, d) for r in files if r.startswith("data/") for d in other_dirs
                      if d != own_name and os.path.isfile(os.path.join(mk, d, *r.split("/")))
                      and not same(os.path.join(mk, d, *r.split("/")), files[r])]

    def read(rel):
        if not gd:
            raise OSError("the game's data folder was not found")
        try:
            b = stack.original(rel)
        except (hodmod.PatchError, ValueError, TypeError) as e:
            raise OSError("the game's %s can't be read (%s)" % (rel, e)) from None
        if b is None:
            raise OSError("the game's %s is missing" % rel)
        return b
    taken = set()
    # (the installed packages of this sync's mods not made yet, by folder: a package whose file is still in one of them,
    # e.g. a host character's seat body file when a seat moved, takes that one out first; it is made again below)
    pending = {have[k]["name"]: have[k] for k in keys if k in have}
    for m, spec in wanted:
        inst = have.get((m["id"], spec["id"]))
        if inst:
            pending.pop(inst["name"], None)
        pkg = inst["package"] if inst and inst["package"] <= spec["max_package"] else None
        try:
            spec = hodmod.start_package(spec, (m.get("check") or {}).get("plan"))   # (this start's item numbers in
            # its def-clone: a changed number changes the def, so the content hash below makes it again)
            bench = _start_bench(m, spec)   # (benched: its record at its parking id, its files at bench names)
            spec = modpackage.bench(spec, *bench) if bench else modpackage.reseat(spec, _start_seat(m, spec))   # (this
            # start's seat: its def, art and names)
            res = HODMODS.resources_of(m["patch"])

            if pkg is not None:   # (number 0 is a number too)
                try:
                    files = modpackage.assemble(spec, m["patch"].files, res, pkg, read, mod_id=m["id"])
                except (modpackage.ModPackageError, OSError, hodmod.PatchError) as e:
                    if inst["sha256"] and os.path.isfile(os.path.join(hd, inst["name"] + ".header")):
                        notes.append("%s: its package %s stays as installed (it can't be made again now: %s)" % (
                            m["title"], spec["title"], e))
                        taken.add(pkg)
                        continue
                    raise
                if modpackage.content_hash(files, spec["title"]) == inst["sha256"] and \
                        os.path.isfile(os.path.join(hd, inst["name"] + ".header")) and \
                        all(os.path.isfile(p) and os.path.getsize(p) == len(b) for p, b in
                            ((os.path.join(inst["folder"], *r.split("/")), b) for r, b in files.items())):
                    taken.add(pkg)
                    late = clashes(files, inst["name"])   # (a DLC or package added since may carry one of its files)
                    if late:
                        notes.append("%s: its package %s has %s, which %s has too (the game reads only one of them)" % (
                            m["title"], spec["title"], late[0][0], late[0][1]))
                    continue   # (as it should be)
            else:
                if inst:   # (installed above the number it may have now)
                    modpackage.uninstall(mk, hd, inst["package"], inst["name"])
                pkg = _hodmod_package_number(cfg, spec, taken, free_now)
                files = modpackage.assemble(spec, m["patch"].files, res, pkg, read, mod_id=m["id"])
            own_name = "%s%02d" % (modpackage.PREFIX, pkg)
            clash = clashes(files, own_name)
            if clash and clash[0][1] == "the game":
                raise modpackage.ModPackageError("it carries %s, a file of the game itself (a package may only add files)"
                                                 % clash[0][0])
            old = [pending.pop(d) for d in dict.fromkeys(d for _r, d in clash) if d in pending]
            for o in old:   # (a mod later in this sync: its package is made again below, with this start's files)
                modpackage.uninstall(mk, hd, o["package"], o["name"])
            if old:
                clash = clashes(files, own_name)
            if clash:
                raise modpackage.ModPackageError("it carries %s, which the installed package %s has too (the game would "
                                                 "read only one of them)" % clash[0])
            header = build_package.header_template(hd)
            modpackage.install(files, mk, hd, pkg, header, m["id"], spec, extra=dict(
                {"mod_version": m["version"]}, **({"uuid": spec["uuid"], "mod_uuid": m["uuid"]} if spec.get("uuid")
                                                  else {})))   # (its identity: identity.json numbers, C1)
            taken.add(pkg)
            other_dirs.append(own_name)   # (the packages after it in this sync are checked against it too)
        except Exception as e:  # noqa: BLE001  (whatever goes wrong with one package is told, and recorded below)
            msg = "%s: its package %s could not be installed (%s)" % (m["title"], spec["title"], e)
            notes.append(msg)
            failed.append(msg)
    _player_modules(cfg, wanted, mk, notes, failed)   # (their host libraries in the installed packages, before the list)
    _character_hosts(cfg, wanted, mk, notes, failed)   # (host characters' seat modules, hodlib/playerhost ensure_host)
    _mod_enemy_kits(cfg, wanted, mk, notes, failed, read)   # (the CotM enemies' kit and host libraries, hodlib/cotmkit)
    _relist(cfg, notes)   # (a build that deletes unlisted packages lists the new set)
    _PKG_NOTES[:] = notes
    try:   # (a set that failed is not tried again on every look at the page: Apply, Start or a change tries again)
        _PKG_FAILED[0] = (frozenset((m["id"], s["id"]) for m, s in wanted), frozenset(modpackage.installed(mk)),
                          _free_count(cfg)) if failed else None
    except OSError:
        _PKG_FAILED[0] = None
    return notes


_REFRESH_LOCK = threading.Lock()   # (_mod_enemy_kits's refresh of installed levels' host copies)


def _mod_enemy_kits(cfg, wanted, mk, notes, failed, read):
    """Each mod's own enemy kit build (hodlib/cotmkit.py; the manifest's enemy_kit block, or the built-in cotm-enemies
    mod's), once its kit package is installed: its enemy kit on this PC (work/mod_enemies/<mod id>/, the editor's mod
    enemies and chest items) and the host libraries of its modules (the enemies' in the kit, the shot modules' beside the
    installed package), built in the background (the start waits: `failed` says why); once a build ends, the next look
    syncs again. Once they are in place, installed levels' copies of the enemies' host libraries follow the kit's
    (customenemies.refresh_mod_hosts)."""
    from hodlib import cotmkit
    seen = set()
    for m, _spec in wanted:
        if m["id"] in seen or not m.get("patch"):
            continue
        seen.add(m["id"])
        kit = cotmkit.spec_of(m["patch"].m, m.get("builtin"))
        if kit:
            _one_enemy_kit(cfg, m, kit, mk, notes, failed, read)


def _one_enemy_kit(cfg, m, kit, mk, notes, failed, read):
    from hodlib import cotmkit, customenemies, enemyproxy
    try:
        inst = modpackage.installed(mk).get(kit.key)
    except (OSError, ValueError) as e:
        failed.append("game mods' packages could not be checked (%s)" % e)
        return
    if not inst:   # (its install failed: said above)
        return
    exe = cfg.get("exe")

    def refresh():   # (never while the game runs: its files are in use; the next look tries again)
        bad = []
        with _REFRESH_LOCK:   # (the build's then() and a page look: one at a time)
            if not enemyproxy._game_running(exe):
                try:
                    customenemies.refresh_mod_hosts(mk, failed=bad)
                except OSError:
                    pass
        return ["%s: the level in %s was left with %s half updated: %s (Start or Apply tries again)"
                % (m["title"], os.path.basename(d), name, why) for d, name, why in bad]

    def then(state, msg):   # (from the build's thread: the page's next look tries the packages again)
        _PKG_FAILED[0] = None
        _PKG_DIRTY[0] = True
        _COTM_PENDING["key"] = None   # (the page's note looks again)
        try:
            if state == "done":
                refresh()
                try:
                    enemyproxy.sync(exe, mk)
                except (OSError, enemyproxy.SyncError):
                    pass   # (the next sync says it)
        finally:
            _start_after_build(state, msg)
    _COTM_PENDING["key"] = None
    try:
        cotmkit.build_kit(HODMODS.resources_of(m["patch"]), read, m["version"], spec=kit,
                          mod_files=getattr(m["patch"], "files", None))
        r = cotmkit.ensure(inst["folder"], exe, then=then, spec=kit)
    except (OSError, ValueError, cotmkit.CotmKitError) as e:
        r = {"state": "failed", "text": "its enemy kit could not be made (%s)" % e}
    if r["state"] == "ready":
        for msg in refresh():   # (Start refuses: never a new host library run against an old module)
            notes.append(msg)
            failed.append(msg)
    if r["state"] != "ready":
        msg = "%s: %s" % (m["title"], r["text"])
        notes.append(msg)
        failed.append(msg)
        if r["state"] == "building":
            _PKG_BUILDING.append(msg)


HOST_CACHED = "%s: its %s built on this PC already (in the cache): Start puts %s in place"
HOST_BUILDING = "%s: its %s being built on this PC (a few minutes, once per game version): Start waits for it"
COTM_UNBUILT = ("%s has enemy game modules whose host libraries are not built on this PC for these tools and this game "
                "yet (after a tools or game update too): the Mod Loader builds them when you press Start or Apply (a "
                "few minutes each; clone building must be set up), and its enemies can't be played until then")
_COTM_PENDING = {"key": None, "t": 0.0, "val": None}


ICON_SHEETS_NOTE = ("%s ships its own item icon sheets (data/item/icon/icon<NN>_*.dds): the game takes the sheets from "
                    "the highest-numbered package that has them, so the item and card icons other mods add to the base "
                    "sheet don't show while it is installed")


def icon_sheet_notes(inst):
    """A note for each installed package that ships item icon sheets (hodlib/item_icons.py: they hide the base sheets'
    cells that mods fill, as the familiar and Nathan cards' icons) -> [text]."""
    out = []
    for (mod_id, pkg_id), e in sorted(inst.items(), key=lambda kv: str(kv[0])):
        d = os.path.join(e["folder"], "data", "item", "icon")
        try:
            names = os.listdir(d) if os.path.isdir(d) else []
        except OSError:
            continue
        if any(re.match(r"icon\d\d_.*\.dds\Z", n, re.I) for n in names):
            mp = HODMODS.patch_of(mod_id)
            out.append(ICON_SHEETS_NOTE % ("%s (%s)" % (mp.m["title"] if mp else mod_id, os.path.basename(e["folder"]))))
    return out


def host_library_notes(cfg, p):
    """The enemy modules' problems (enemyproxy.plan's p) with the host libraries this PC builds told as the next Start
    will find them -> (problems, notes). A package whose player module (hodlib/playerhost.py) or CotM kit modules
    (hodlib/cotmkit.py) have no host library in place yet: a note when a usable build is in the cache (by ensure()'s
    key rules: Start puts it in place) or being built; a problem only when there is neither."""
    from hodlib import cotmkit, playerhost
    problems, notes = list(p.get("problems") or []), []
    unbuilt = p.get("player_unbuilt") or []
    mk = marketplace(cfg)
    try:
        inst = modpackage.installed(mk) if os.path.isdir(mk) else {}
    except (OSError, ValueError):
        inst = {}
    by_folder = {os.path.normcase(os.path.abspath(e["folder"])): (k, e) for k, e in inst.items()}
    for folder, text in unbuilt:
        hit = by_folder.get(os.path.normcase(os.path.abspath(folder)))
        mp = HODMODS.patch_of(hit[0][0]) if hit else None
        pm = next((x for spec, x in playerhost.of_mod(mp.m) if spec["id"] == hit[0][1]), None) if mp else None
        st = playerhost.pending(folder, pm, cfg.get("exe"), mod=(mp.id, mp.m["version"]),
                                package_id=hit[0][1]) if pm else None
        if st in ("cached", "building"):
            if text in problems:
                problems.remove(text)
            who = "%s (%s)" % (mp.m["title"], os.path.basename(folder))
            notes.append(HOST_CACHED % (who, "player module's host library is", "it") if st == "cached" else
                         HOST_BUILDING % (who, "player module's host library is"))
    notes.extend(icon_sheet_notes(inst))
    if p.get("profile") in playerhost.profiles():   # (Wrexxial's)
        kits = []   # (the mods whose enemy kit package is installed: (mod, spec, installed package))
        for (mod_id, pkg_id), kit in sorted(inst.items(), key=lambda kv: str(kv[0])):
            mp, spec = HODMODS.kit_of(mod_id)
            if spec and spec.package_id == pkg_id:
                kits.append((mod_id, mp, spec, kit))
        key = (tuple((k[3]["folder"], k[0]) for k in kits), cfg.get("exe"))   # (modules' files hashed: kept 10 s, the
        # page asks every few)
        if _COTM_PENDING["key"] != key or time.time() - _COTM_PENDING["t"] > 10:
            _COTM_PENDING.update(key=key, t=time.time(), val={
                k[0]: cotmkit.pending(k[3]["folder"], cfg.get("exe"), spec=k[2]) for k in kits})
        for mod_id, mp, spec, kit in kits:
            st = (_COTM_PENDING["val"] or {}).get(mod_id)
            who = "%s (%s)" % (mp.m["title"] if mp else mod_id, os.path.basename(kit["folder"]))
            if st in ("cached", "building"):
                what = "game modules' host libraries are"
                notes.append(HOST_CACHED % (who, what, "them") if st == "cached" else HOST_BUILDING % (who, what))
            elif st is None:
                problems.append(COTM_UNBUILT % who)
    return problems, notes


def _player_modules(cfg, wanted, mk, notes, failed):
    """The host library of each installed package's player module (hodlib/playerhost.py) in place: from the cache, or
    built in the background (the start waits: `failed` says why); once a build ends, the next look syncs again."""
    from hodlib import enemyproxy, playerhost
    want = [(m, spec, playerhost.parse(spec[playerhost.KEY], spec["id"])) for m, spec in wanted
            if spec.get(playerhost.KEY) is not None]
    if not want:
        return
    try:
        have = modpackage.installed(mk)
    except (OSError, ValueError) as e:
        failed.append("game mods' packages could not be checked (%s)" % e)
        return
    exe = cfg.get("exe")

    def then(state, msg):   # (from the build's thread: the page's next look tries the packages again)
        _PKG_FAILED[0] = None
        _PKG_DIRTY[0] = True
        try:
            if state == "done":
                try:
                    enemyproxy.sync(exe, mk)
                except (OSError, enemyproxy.SyncError):
                    pass   # (the next sync says it)
        finally:
            _start_after_build(state, msg)
    for m, spec, pm in want:
        inst = have.get((m["id"], spec["id"]))
        if not inst:   # (its install failed: said above)
            continue
        try:
            r = playerhost.ensure(inst["folder"], pm, exe, mod=(m["id"], m["version"]), then=then, package_id=spec["id"])
        except (OSError, ValueError, playerhost.PlayerHostError) as e:
            r = {"state": "failed", "text": "its player module could not be put in place (%s)" % e}
        if r["state"] != "ready":
            msg = "%s: %s" % (m["title"], r["text"])
            notes.append(msg)
            failed.append(msg)
            if r["state"] == "building":
                _PKG_BUILDING.append(msg)


def _roster_prepare(cfg, act):
    """roster.prepare's plan (roster.txt's lines without rows, the redirect table's extra files, notes) when this start
    benches a character and the placed proxy has the roster, else None (an earlier start's roster goes). A character
    whose mod start_setup dropped (not in `act`) takes no part: its seat takes no swap, and a benched one stays out,
    with a note (plan "lines" only "roster 1" when nobody is left: the
    proxy still takes the benched packages' records out of the game's table). Raises PackError."""
    seats = getattr(HODMODS, "start_seats", None)
    root = HODMODS.feature_root()
    if seats is None or not seats.bench or not HODMODS.roster_ready():
        roster.clear(root)
        return None
    mk = marketplace(cfg)
    try:
        have = modpackage.installed(mk)
        where = {}
        for m in act:
            for c in m["patch"].m.get("characters") or []:
                if c["uuid"] in seats.at or c["uuid"] in seats.bench:
                    inst = have.get((m["id"], c.get("package")))
                    where[c["uuid"]] = (m["uuid"], inst["folder"] if inst else None)
        out = [u for u in list(seats.at) + list(seats.bench) if u not in where]   # (a mod dropped this start)
        return roster.prepare(root, seats, where, mk, HODMODS._game_data(cfg), out=out)
    except (roster.RosterError, OSError, ValueError) as e:
        raise chapterpack.PackError("the game was not started: the character roster could not be made (%s)" %
                                    e) from None


def _start_bench(m, spec):
    """(parking id, seat) when the character of mod entry `m`'s package `spec` is benched this start (its scan's plan
    "bench", built for the first seat of its template: modpackage.bench), else None."""
    plan = (m.get("check") or {}).get("plan") or {}
    bench, swap = plan.get("bench") or {}, plan.get("bench_seats") or {}
    for c in m["patch"].m.get("characters") or []:
        if isinstance(c, dict) and c.get("package") == spec["id"] and c.get("uuid") in bench and swap.get(c["uuid"]):
            return bench[c["uuid"]], swap[c["uuid"]][0]
    return None


def _start_seat(m, spec):
    """The seat this start gives the character of mod entry `m`'s package `spec` (its scan's plan "seats", by the
    manifest's "characters" entry naming that package), or None (no character, or not seated)."""
    at = ((m.get("check") or {}).get("plan") or {}).get("seats") or {}
    for c in m["patch"].m.get("characters") or []:
        if isinstance(c, dict) and c.get("package") == spec["id"] and c.get("uuid") in at:
            return at[c["uuid"]]
    return None


def _host_seats(m):
    """{character uuid: seat} of mod entry `m` this start (its scan's plan "seats"; a benched character None: it has
    no host build of its own, playerhost.hosts_of_mod), or None when it has none."""
    plan = (m.get("check") or {}).get("plan") or {}
    out = dict(plan.get("seats") or {}, **{u: None for u in plan.get("bench") or {}})
    return out or None


def _character_hosts(cfg, wanted, mk, notes, failed):
    """The character host of each installed package with a host character (CHARACTER_HOST_DESIGN.md §12b, H3's
    playerhost.ensure_host) in place for this start's seat: from the cache, or built in the background (the start
    waits for it, as for a player module's host library: `failed` says why); once a build ends, the next look syncs
    again and a waiting start goes ahead."""
    from hodlib import enemyproxy, playerhost
    mods = {}
    for m, _spec in wanted:
        mods.setdefault(m["id"], m)
    want = []
    for m in mods.values():
        if not hodmod.host_characters(m["patch"].m):
            continue
        try:
            want += [(m, spec, hb) for spec, hb in playerhost.hosts_of_mod(m["patch"].m, _host_seats(m))]
        except playerhost.PlayerHostError as e:
            msg = "%s: its character host can't be made (%s)" % (m["title"], e)
            notes.append(msg)
            failed.append(msg)
    if not want:
        return
    try:
        have = modpackage.installed(mk)
    except (OSError, ValueError) as e:
        failed.append("game mods' packages could not be checked (%s)" % e)
        return
    exe = cfg.get("exe")

    def then(state, msg):   # (from the build's thread: the page's next look tries the packages again)
        _PKG_FAILED[0] = None
        _PKG_DIRTY[0] = True
        try:
            if state == "done":
                try:
                    enemyproxy.sync(exe, mk)
                except (OSError, enemyproxy.SyncError):
                    pass   # (the next sync says it)
        finally:
            _start_after_build(state, msg)
    for m, spec, hb in want:
        inst = have.get((m["id"], spec["id"]))
        if not inst:   # (its install failed: said above)
            continue
        try:
            r = playerhost.ensure_host(inst["folder"], hb, exe, mk, mod=(m["id"], m["version"]), then=then)
        except (OSError, ValueError, playerhost.PlayerHostError) as e:
            r = {"state": "failed", "text": "its character host could not be put in place (%s)" % e}
        if r["state"] != "ready":
            msg = "%s: %s" % (m["title"], r["text"])
            notes.append(msg)
            failed.append(msg)
            if r["state"] == "building":
                _PKG_BUILDING.append(msg)


def _start_after_build(state, msg):
    """From a host library build's thread, as it ends: the start that waited for it (_WAIT) goes ahead now,
    as the page's Start would (launch_game, under the requests' LOCK); a failed build ends the wait with its reason.
    Another build still running makes launch_game wait again."""
    with _WAIT_LOCK:
        token, pressed, anyway = _WAIT["token"], _WAIT["pressed"], _WAIT.get("anyway", False)
    if token is None:
        return

    def drop(why):
        _launch_set(state="error", msg="the game was not started: " + why, missing=[], found=[], time=time.time())

    taken = []

    def go():   # (under LOCK, after the request that may be setting "waiting" right now: a request that changed
        try:     # things meanwhile has cancelled this token; of two builds that end together, only the first finds it)
            with LOCK:
                with _WAIT_LOCK:
                    if _WAIT["token"] is not token:
                        return
                    _WAIT.update(token=None, pressed=0.0, anyway=False)
                    _wait_note_clear()
                    taken.append(True)
                if state != "done":
                    return drop("a build it waited for failed (%s)" % msg)
                if game_running():
                    return drop("the game was started another way while Start waited for a build")
                edited = _editor_change_since(pressed)
                if edited:
                    return drop("%s in the Level Editor while Start waited for a build: press Start again" % edited)
                if time.time() - pressed > START_WAIT_MAX:
                    return drop("Start waited more than %d minutes for a build: press Start again" % (START_WAIT_MAX // 60))
                launch_game(pressed, anyway)
        except Exception as e:  # noqa: BLE001  (told on the page as Start's own error would be; LOCK busy too)
            if taken or _wait_cancel(token):   # (its own start's error, or LOCK busy while it still waited: never
                _launch_set(state="error", msg=str(e), missing=[], found=[], time=time.time())   # a newer message)
    threading.Thread(target=go, daemon=True).start()


# ---------------------------------------------------------------- game mods' resources (hodlib/resources.py)
_UNLOCKS = {}   # (mod id -> the Steamless step's state for an Inti Creates game: {state, what, error})
_UNLOCK_LOCK = threading.Lock()


def _inti_data(dump):
    """The data folder beside an Inti Creates game's program (raises when there is none: not the game's program)."""
    from hodlib import inti
    g_folder = os.path.dirname(os.path.abspath(dump))
    data = next((os.path.normpath(os.path.join(g_folder, *parts)) for parts in inti.DATA_FOLDERS
                 if os.path.isdir(os.path.normpath(os.path.join(g_folder, *parts)))), None)
    if data is None:
        raise hodmod.PatchError("the game's data folder is not beside that program: choose the game's own program")
    return data


def _unlock_run(mid, sid, dump):
    """Steamless (got when missing) on a copy of the game's program, its keys found and kept; then the files taken."""
    from hodlib import inti, steamless

    def step(what):
        with _UNLOCK_LOCK:
            _UNLOCKS[mid] = {"state": "running", "what": what, "error": ""}
    folder = None
    try:
        if inti.wrapped(dump) and not steamless.have():
            step("Downloading Steamless from GitHub (about 600 KB)")
            steamless.get()
        if inti.wrapped(dump):
            step("Unpacking a copy of the game's program with Steamless")
            folder, unpacked = steamless.unpack(dump)
        else:   # (a program already unpacked: its keys are read from it as it is)
            unpacked = dump
        step("Finding the game's file keys in the unpacked copy")
        keys = inti.find_keys(unpacked, _inti_data(dump))
        inti.save_keys(inti.program_sha256(dump), keys)
        step("The game's keys were found: taking the files out")
        r = resources_api("extract", {"id": mid, "source": sid, "path": dump})
        if not r.get("job"):
            raise inti.IntiError("the keys were kept, but taking the files out did not start")
        with _UNLOCK_LOCK:   # (after the files' job has started: the page keeps polling that job)
            _UNLOCKS[mid] = {"state": "done", "what": "The game's keys were found", "error": ""}
    except Exception as e:   # (any failure ends the step: never left "running")
        traceback.print_exc()
        with _UNLOCK_LOCK:
            _UNLOCKS[mid] = {"state": "failed", "what": "", "error": str(e)}
    finally:
        if folder:
            shutil.rmtree(folder, ignore_errors=True)   # (both copies of the program: never kept)


def resources_api(action, req):
    """extract {id, source, path}: take the files out of that dump (in the background; poll with status); for an
    Inti Creates game whose keys are not found yet: {needs: "steamless", plan}, and the page asks the player;
    steamless {id, source, path, agreed}: Steamless on a copy of the program, the keys found, then extract;
    status {id}; cancel {id}; forget {id, source}: drop one source's files."""
    from hodlib import resources
    mid = str(req.get("id", ""))
    p = HODMODS.patch_of(mid)
    res = HODMODS.resources_of(p) if p else None
    if res is None:
        raise hodmod.PatchError("that mod takes no files from other games")
    if action == "extract":
        if any(m["id"] == mid and m["enabled"] for m in HODMODS.list(config())) and game_running():
            raise hodmod.PatchError("close the game first: the mod is on and uses these files")
        sid, dump = str(req.get("source", "")), str(req.get("path", ""))
        if not os.path.isfile(dump):
            raise hodmod.PatchError("choose your copy of the game (a file)")
        kind = next((s["kind"] for s in res.status()["sources"] if s["id"] == sid), None)
        if kind == "inti-game":   # (its keys come from the player's own program, unpacked by Steamless once)
            from hodlib import inti, steamless
            if not inti.keys_complete(inti.cached_keys(inti.program_sha256(dump))):   # (none, or older ones)
                _inti_data(dump)
                return {"ok": True, "needs": "steamless", "plan": steamless.plan(dump), "source": sid, "path": dump}
        made = any(o["build"] and o["build"]["kind"] in hodmod.RESOURCE_RECIPES for o in p.m["overlays"]) or \
            any(f.get("data") for f in p.m.get("features") or []) or bool(hodmod.behaviour_builds(p.m))
        cfg = config()
        try:   # (its files made from them in the same job: the next look at the page finds them made, never a check
            # that makes them while the page waits)
            return {"ok": True, "job": HODMODS.jobs.start(res, sid, dump, then=(
                lambda: HODMODS.prepare(cfg, mid)) if made and cfg.get("exe") else None,
                then_what="Making the mod's files from them and your game files (a few seconds)")}
        except resources.ResourceError as e:
            raise hodmod.PatchError(str(e)) from None
    if action == "steamless":
        if not req.get("agreed"):
            raise hodmod.PatchError("Steamless is downloaded and run only when you agree: the page asks first")
        sid, dump = str(req.get("source", "")), str(req.get("path", ""))
        if not os.path.isfile(dump):
            raise hodmod.PatchError("choose your copy of the game (a file)")
        if next((s["kind"] for s in res.status()["sources"] if s["id"] == sid), None) != "inti-game":
            raise hodmod.PatchError("only an Inti Creates game's source needs Steamless")
        _inti_data(dump)   # (never Steamless on a program that is not the game's)
        with _UNLOCK_LOCK:
            if (_UNLOCKS.get(mid) or {}).get("state") == "running":
                return {"ok": True, "unlock": dict(_UNLOCKS[mid])}
            _UNLOCKS[mid] = {"state": "running", "what": "Starting", "error": ""}
        threading.Thread(target=_unlock_run, args=(mid, sid, dump), daemon=True).start()
        return {"ok": True, "unlock": dict(_UNLOCKS[mid])}
    if action == "status":
        job = HODMODS.jobs.view(mid)
        if job and job["state"] != "running":   # (the files are there or not: in a room, its host is told soon)
            ONLINE.recheck()
        with _UNLOCK_LOCK:   # (a finished step is told once, then dropped: never mistaken for a later one)
            unlock = dict(_UNLOCKS[mid]) if mid in _UNLOCKS else None
            if unlock and unlock["state"] != "running":
                del _UNLOCKS[mid]
        return {"ok": True, "job": job, "resources": res.status(), "unlock": unlock}
    if action == "cancel":
        HODMODS.jobs.cancel(mid)
        return {"ok": True}
    if action == "forget":
        j = HODMODS.jobs.view(mid)
        if j and j["state"] == "running":
            raise hodmod.PatchError("the Mod Loader is taking files out for this mod: stop it first")
        cfg = config()
        on = any(m["id"] == mid and m["enabled"] for m in HODMODS.list(cfg))
        if on and game_running():
            raise hodmod.PatchError("close the game first: the mod is on and uses these files")
        res.forget_source(str(req.get("source", "")))
        HODMODS.jobs.clear(mid)   # (the last result shown no longer holds)
        return {"ok": True, "resources": res.status()}
    raise hodmod.PatchError("unknown resources action %s" % action)


def romchar_api(action, req):
    """Character from a ROM (tools/charhost/romchar.py, docs/research/ROM_CHARACTER.md): list (the characters and
    hosts); detect {path}: the ROM's game and characters; build {path, character, host}: the character's .hodmod made
    (recipes only), added as a game mod, and its files taken from that ROM in the background (as the mod's "Files from
    your own games" would)."""
    from charhost import romchar
    from charhost import make_test_character as MT
    if action == "list":
        return {"ok": True, "characters": [dict(id=k, name=c["name"], game=romchar.GAMES[c["game"]], twin=c["twin"])
                                           for k, c in romchar.CHARACTERS.items()],
                "hosts": [{"id": h, "title": MT.MODS[h]["title"]} for h in romchar.hosts()]}
    dump = str(req.get("path", ""))
    if not os.path.isfile(dump):
        raise hodmod.PatchError("choose your own copy of the game (a file)")
    if action == "detect":
        try:
            code = romchar.rom_code(dump)
        except romchar.RomCharError as e:
            raise hodmod.PatchError(str(e)) from None
        return {"ok": True, "code": code, "game": romchar.GAMES.get(code[:3], ""),
                "characters": romchar.characters_for(code)}
    if action == "build":
        cfg = config()
        if not cfg.get("exe"):
            raise chapterpack.PackError("choose the game in Settings first")
        char = str(req.get("character", ""))
        host = str(req.get("host", "")) or (romchar.CHARACTERS.get(char) or {}).get("twin")
        old = HODMODS.patch_of(romchar.mod_id(char, host)) if host else None   # (built before: this replaces it)
        if old and game_running():
            raise hodmod.PatchError("close the game first: this character's mod is there already and would change")
        try:
            data, info = romchar.build(dump, char, host, exe=gamepaths.game_exe(cfg["exe"]),
                                       version=old.m["version"] + 1 if old else 1)
        except romchar.RomCharError as e:
            raise hodmod.PatchError(str(e)) from None
        added = HODMODS.add(data, "romchar-%s-%s%s" % (info["character"], info["host"], hodmod.EXT))
        _PKG_DIRTY[0] = True
        job = resources_api("extract", {"id": added["id"], "source": "rom", "path": dump})["job"]
        return {"ok": True, "hodmod": added, "info": info, "job": job}
    raise hodmod.PatchError("unknown action %s" % action)


# ---------------------------------------------------------------- native file dialogs (on this machine)
_CONTENT_PARTS = {"0000000000000000", TITLE_ID.lower(), "00000002", "00000001", "headers"}


def content_root_for(exe, root):
    """The folder where the game keeps its DLC and saves (the one holding 0000000000000000\\58410A7A), from what the
    player chose -> (folder, note). A folder inside it (0000000000000000, 58410A7A, 00000002, ...) counts as it; the
    game's own folder counts as the place its launcher or HarmonyRecomp's default names. PackError, in plain words,
    when none of that is it (most often: the game was never started, so it has not made that folder yet)."""
    root = os.path.abspath(root)
    up = root
    while os.path.basename(up).lower() in _CONTENT_PARTS or os.path.basename(up).lower().startswith("b13e"):
        up = os.path.dirname(up)   # (a folder inside the content folder: its parent is the one)
    if glob.glob(os.path.join(glob.escape(up), "*", TITLE_ID)):
        return up, ("" if up == root else "used %s, the folder that holds it" % up)
    valid = [c["path"] for c in content_candidates(exe) if c.get("valid")]
    game_dir = os.path.dirname(os.path.abspath(exe))
    if os.path.normcase(root) == os.path.normcase(game_dir) and valid:
        return valid[0], "the game keeps its DLC and saves in %s: used that" % valid[0]
    hint = (" It is probably %s." % valid[0]) if valid else \
        (" The game makes that folder the first time it starts: start the game once (as you normally do), close it, "
         "then choose it here. Wrexxial's HarmonyRecomp keeps it in Documents\\harmonyrecomp unless its launcher says "
         "otherwise.")
    raise chapterpack.PackError("that isn't where the game keeps its DLC and saves (the right folder has a "
                                "0000000000000000\\%s folder inside).%s" % (TITLE_ID, hint))


REVEAL = ("saves", "cache", "game", "game-logs", "tools-logs")   # (Settings: the folders it opens in Explorer)


def reveal_target(what, cfg=None):
    """(path, select) Settings' "Open in Explorer" opens: select True means a file shown selected in its folder.
    Raises PackError (with what to do) when it is not there."""
    cfg = config() if cfg is None else cfg
    exe = gamepaths.game_exe(cfg.get("exe")) if cfg.get("exe") else ""
    root = cfg.get("content_root") or ""
    if what not in REVEAL:
        raise chapterpack.PackError("unknown folder %r" % what)
    if what == "tools-logs":   # (the level editor's Play log, play_chapter.log, and the tools' other notes)
        folder = os.path.join(gamepaths.ROOT, "work")
        if not os.path.isdir(folder):
            raise chapterpack.PackError("the tools have written no log yet (they go in %s)" % folder)
        return folder, False
    if what in ("game", "game-logs") and not (exe and os.path.isfile(exe)):
        raise chapterpack.PackError("choose the game's program first (above)")
    if what == "game":
        return exe, True
    if what == "game-logs":
        folder = os.path.join(os.path.dirname(exe), "logs")
        if not os.path.isdir(folder):
            raise chapterpack.PackError("the game has written no log yet: it makes %s at its first start" % folder)
        return folder, False
    if not (root and os.path.isdir(root)):
        raise chapterpack.PackError("choose the folder where the game keeps its DLC and saves first (above)")
    if what == "cache":
        folder = os.path.join(root, "cache")
        if not os.path.isdir(folder):
            raise chapterpack.PackError("there is no cache folder yet: the game makes %s when it starts" % folder)
        return folder, False
    found = sorted(glob.glob(os.path.join(glob.escape(root), "*", TITLE_ID, "00000001", "*", "savedata.dat")),
                   key=os.path.getmtime)
    found = [f for f in found if os.path.relpath(f, root).split(os.sep)[0] != "0000000000000000"]
    if not found:
        raise chapterpack.PackError("no save file yet: the game makes one once you play with a profile")
    return found[-1], True   # (the save played last; its profile's other saves sit next to it)


def reveal(what):
    """Open a folder of the game or the tools in Windows Explorer (this PC only: the page is local)."""
    path, select = reveal_target(what)
    # (one command line as Explorer wants it: /select,"<path>" with the path quoted after the comma, so a path with
    # spaces works; a list would quote "/select,<path>" whole. Explorer exits 1 even when it worked: never waited on)
    p = os.path.normpath(path).replace('"', "")
    subprocess.Popen('explorer /select,"%s"' % p if select else 'explorer "%s"' % p,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return path


def _after_hodmods_change(cfg, running):
    """After the game mods' stored state changed: their own packages made again (or once the game is closed) -> notes."""
    if not running:   # (their own packages)
        return hodmod_packages_sync(cfg)
    if any((m["patch"].m.get("packages") for m in HODMODS.list(cfg) if not m.get("broken"))) or \
            modpackage.installed(marketplace(cfg)):
        _PKG_DIRTY[0] = True
        return ["game mods' own packages change once the game is closed"]
    return []


def apply_hodmods(cfg, changes, order, running=None):
    """The game mods' plan stored as Install does (hodmods.Mods.apply), then their packages -> notes."""
    running = game_running() if running is None else running
    notes = HODMODS.apply(cfg, changes, order, running=running)
    return notes + _after_hodmods_change(cfg, running)


def profiles_api(action, req):
    """Mod profiles (modloader/profiles.py): list, save {name, replace}, rename {name, new}, duplicate {name, new},
    delete {name}, export {name, path}, import {path}, switch {name}. Only switch changes what Start starts."""
    name = str(req.get("name") or "")
    if action == "save":
        cfg = _need_configured()
        PROFILES.save(name, HODMODS.list(cfg), replace=bool(req.get("replace")))
    elif action == "rename":
        PROFILES.rename(name, str(req.get("new") or ""))
    elif action == "duplicate":
        PROFILES.duplicate(name, req.get("new") or None)
    elif action == "delete":
        PROFILES.delete(name)
    elif action == "export":
        return {"ok": True, "result": PROFILES.export(name, str(req.get("path") or ""))}
    elif action == "import":
        p = PROFILES.import_file(str(req.get("path") or ""))
        cfg = config()
        mods = HODMODS.list(cfg) if cfg.get("exe") and cfg.get("content_root") else []
        return {"ok": True, "name": p["name"], "mods": profiles.resolve(p, mods)}
    elif action == "switch":
        cfg = _need_configured()
        d = PROFILES.read()
        p = PROFILES.find(d, name)
        if not p:
            raise profiles.ProfileError("no profile named %s" % name)
        mods = HODMODS.list(cfg)
        changes, order, res = profiles.plan(p, mods)
        notes = apply_hodmods(cfg, changes, order)
        PROFILES.set_current(p["name"])
        missing = [r["title"] for r in res if r["state"] == "missing"]
        cant = ["%s (%s)" % (r["title"], r["why"]) for r in res if r["state"] == "cant"]
        if missing:
            notes.append("not in the Mod Loader, so left out (the profile keeps them): %s" % ", ".join(missing))
        if cant:
            notes.append("can't be on in this game, so left off: %s" % "; ".join(cant))
        return {"ok": True, "name": p["name"], "notes": notes, "mods": res}
    elif action != "list":
        raise profiles.ProfileError("no such profile action: %s" % action)
    cfg = config()
    mods = HODMODS.list(cfg) if cfg.get("exe") and cfg.get("content_root") else []
    return dict(profiles.summary(PROFILES, mods), ok=True)


def _published_mod(mod_id):
    cfg = _need_configured()
    m = next((x for x in HODMODS.list(cfg) if x["id"] == mod_id and not x.get("broken")), None)
    if not m:
        raise modupdates.UpdateError("no game mod %s in the Mod Loader" % mod_id)
    return cfg, m


def _rollback_info(m):
    """{"backups": n, "shipped": bool}: what Roll back would put back for a mod."""
    try:
        n = len(modupdates.backups(DATA, m["id"]))
    except modupdates.UpdateError:
        n = 0
    return {"backups": n, "shipped": bool(m.get("builtin") and m.get("update"))}


def updates_check(ids=None):
    """Check for updates (only when the player asks): the mods that say where they are published, against their
    latest GitHub release -> {"ok", "results": {id: ...}, "checked": n}. The network is used outside the lock."""
    with LOCK:
        cfg = _need_configured()
        mods = [m for m in HODMODS.list(cfg) if not m.get("broken")]
    if isinstance(ids, list):
        mods = [m for m in mods if m["id"] in ids]
    res = modupdates.check(mods)
    by = {m["id"]: m for m in mods}
    for mid, r in res.items():
        r["rollback"] = _rollback_info(by[mid])
    return {"ok": True, "results": res, "checked": len(res)}


def update_install(mod_id):
    """Update (the player clicked it): the release file downloaded through the GitHub API, checked to be the same mod
    at a higher version, the copy in use backed up, then added with the same checks as Add (hodmods.Mods.add)."""
    with LOCK:
        cfg, m = _published_mod(mod_id)
    if not m.get("published"):
        raise modupdates.UpdateError("%s doesn't say where it is published" % m["title"])
    r = modupdates.check_one(m)
    if r["state"] != "update":
        raise modupdates.UpdateError("%s: %s" % (m["title"], r["message"]))
    if not r.get("asset") or not r["asset"].get("api"):
        raise modupdates.UpdateError("%s: %s" % (m["title"], r["message"]))
    data = modupdates.download(r["asset"]["api"], hodmod.MAX_ZIP)
    with LOCK:
        _wait_cancel()   # (a change, as route() does for every other one)
        ONLINE.recheck()
        cfg, m = _published_mod(mod_id)
        try:
            p = hodmod.Patch(data, HODMODS.frozen())
        except (hodmod.PatchError, OSError) as e:
            raise modupdates.UpdateError("the release file of %s is not a mod the Mod Loader can read: %s"
                                         % (m["title"], e)) from None
        if p.uuid != m["uuid"] or p.id != m["id"]:
            raise modupdates.UpdateError("the release file is another mod (%s, %s), not %s: not installed"
                                         % (p.m["title"], p.id, m["title"]))
        if p.m["version"] <= int(m["version"]):
            raise modupdates.UpdateError("the release file is version %d, not newer than version %d in use: not "
                                         "installed" % (p.m["version"], m["version"]))
        saved = None
        if os.path.normcase(os.path.dirname(os.path.abspath(m["file"]))) == \
                os.path.normcase(os.path.abspath(HODMODS.user_dir)) and os.path.isfile(m["file"]):
            saved = modupdates.backup(DATA, m["id"], m["version"], m["file"])   # (a shipped file stays as it is)
        try:
            added = HODMODS.add(data, r["asset"]["name"] or (m["id"] + hodmod.EXT))
        except Exception:
            if saved:   # (refused by Add: the copy in use stays, so its backup would roll back to itself)
                try:
                    os.remove(saved)
                except OSError:
                    pass
            raise
        modupdates.prune(DATA, m["id"])
        _PKG_DIRTY[0] = True   # (a new version of a mod that is on: its package is made again)
        return {"ok": True, "hodmod": added, "version": p.m["version"], "backup": saved, "url": r["url"]}


def update_rollback(mod_id):
    """Roll back the last Update: the newest backup put back as the mod's file (it passed Add's checks before), or,
    for a mod that comes with the tools and has no backup, its added update taken away (the shipped one is used)."""
    cfg, m = _published_mod(mod_id)
    olds = modupdates.backups(DATA, mod_id)
    if olds:
        with open(olds[0], "rb") as f:
            data = f.read()
        p = hodmod.Patch(data, HODMODS.frozen())
        if p.uuid != m["uuid"] or p.id != m["id"]:
            raise modupdates.UpdateError("the backup is another mod: not put back")
        dst = os.path.join(HODMODS.user_dir, p.id + hodmod.EXT)
        os.makedirs(HODMODS.user_dir, exist_ok=True)
        with open(dst + ".tmp", "wb") as f:
            f.write(data)
        os.replace(dst + ".tmp", dst)
        os.remove(olds[0])
        _PKG_DIRTY[0] = True
        return {"ok": True, "version": p.m["version"], "notes": []}
    if m.get("builtin") and m.get("update"):
        running = game_running()
        title, notes = HODMODS.remove_update(cfg, mod_id, running=running)
        return {"ok": True, "version": None, "notes": notes + _after_hodmods_change(cfg, running)}
    raise modupdates.UpdateError("%s has no earlier copy to go back to" % m["title"])


def browse(kind, initial=""):
    """A path the player picks in the system's own dialog ("" when they cancel)."""
    from hodlib import dialogs
    with DIALOG_LOCK:
        if kind == "exe":
            p = dialogs.open_file("Where is harmonyrecomp.exe (or Harmony of Despair.exe)?", [("Programs", "*.exe")], initial)
        elif kind == "folder":
            p = dialogs.pick_folder("Choose the folder where the game keeps its DLC and saves (for Wrexxial's HarmonyRecomp usually Documents\\harmonyrecomp)", initial)
        elif kind == "list":
            p = dialogs.open_file("Import a mod list", [("Mod lists", "*" + modlist.EXT)], initial)
        elif kind == "music":
            p = dialogs.open_file("Add a music pack", [("Music packs", "*" + musicpack.EXT),
                                                       ("Older music packs (zip or Xbox content file)", "*.*")], initial)
        elif kind == "music-folder":
            p = dialogs.pick_folder("Choose an unpacked music pack folder (it holds 000info and data)", initial)
        elif kind.startswith("dump:"):   # a game mod's resources: the player's own disc or ROM (hodlib/dumps.py)
            from hodlib import dumps
            if kind[5:] not in dumps.EXTENSIONS:
                return ""
            exts = dumps.pick_extensions(kind[5:])   # (a .zip holding one too)
            what = {"ps1-disc": "PS1 disc images", "nds-rom": "NDS ROMs", "gba-rom": "GBA ROMs",
                    "nes-rom": "NES ROMs", "pc98-hdi": "PC-98 hard-disk images",
                    "dxlib-game": "The game's program (.exe), in the folder where it is installed",
                    "png-game": "The game's program (.exe), in the folder where it is installed",
                    "inti-game": "The game's program (COTM.exe in its exe folder, or game.exe), where it is "
                                 "installed",
                    "pc-game": "The game's program (.exe), in the folder where it is installed",
                    "j2me-jar": "J2ME phone games (.jar)"}[kind[5:]]
            what += "" if kind[5:] in dumps.FOLDER_KINDS else " (or a .zip of one)"
            if kind[5:] in dumps.COLLECTION_KINDS:   # (Konami's Steam collections: hodlib/m2collection.py)
                what += " or a Castlevania collection's game.exe (Steam)"
            p = dialogs.open_file("Choose your own copy of the game", [(what, ";".join("*" + e for e in exts))], initial)
        elif kind == "romtiles":   # (a chapter whose tiles come from the player's own ROM: hodlib/romtiles.py)
            p = dialogs.open_file("Choose your own GBA or DS ROM (or Order of Shadows .jar)", [(
                "GBA or DS ROMs, J2ME .jar (or a .zip of one)", "*.gba;*.nds;*.jar;*.zip")], initial)
        elif kind == "save-export":
            p = dialogs.save_file("Export the save", [("Saves", "*.hodsave")], initial, "hodsave")
        elif kind == "save-import":
            p = dialogs.open_file("Import a save", [("Saves", "*.hodsave;savedata.dat"), ("All files", "*.*")], initial)
        elif kind == "stores-export":
            p = dialogs.save_file("Export mod save data", [("Mod save data", "*.zip")], initial, "zip")
        elif kind == "stores-import":
            p = dialogs.open_file("Import mod save data", [("Mod save data", "*.zip;store.json"), ("All files", "*.*")],
                                  initial)
        elif kind == "save-profile":
            p = dialogs.save_file("Export the mod profile", [("Mod profiles", "*" + profiles.EXT)], initial,
                                  profiles.EXT[1:])
        elif kind == "profile":
            p = dialogs.open_file("Import a mod profile", [("Mod profiles", "*" + profiles.EXT)], initial)
        elif kind == "save-list":
            p = dialogs.save_file("Export the mod list", [("Mod lists", "*" + modlist.EXT)], initial, modlist.EXT[1:])
        else:
            p = dialogs.open_file("Add a mod", [("Mods and mod lists", "*%s;*%s;*%s" % (chapterpack.EXT, hodmod.EXT, modlist.EXT)),
                                                ("Chapters made with the level editor", "*" + chapterpack.EXT),
                                                ("Game mods", "*" + hodmod.EXT), ("Mod lists", "*" + modlist.EXT)])
        return os.path.normpath(p) if p else ""


# ---------------------------------------------------------------- HTTP
READ_ONLY_POSTS = {"/api/chaptermusic/set", "/api/launch","/api/launch_instance", "/api/instances", "/api/instances/copy_saves", "/api/state", "/api/window", "/api/overlay_style", "/api/setup/detect", "/api/saves", "/api/saves/clear",
                   "/api/saves/clear_options", "/api/saves/clear_selected", "/api/list/current",   # (saves/clear: a chapter's save data, not what Start starts)
                   "/api/list/export", "/api/hodmods/check", "/api/hodmods/resources/status", "/api/reveal",
                   "/api/list/declined", "/api/stores/list", "/api/stores/view", "/api/stores/remove_note",
                   "/api/stores/export", "/api/stores/import_plan", "/api/stores/import", "/api/stores/clear",
                   "/api/stores/restore", "/api/stores/delete", "/api/stores/prune",
                   "/api/save_backups", "/api/romchar/list", "/api/romchar/detect",
                   "/api/profiles/list", "/api/profiles/save", "/api/profiles/rename", "/api/profiles/duplicate",
                   "/api/profiles/delete", "/api/profiles/export", "/api/profiles/import"}
# (stores: mod save data, not what Start starts; /api/list/check can add mods: add: true; it is a change. Profiles:
# their own file, not what Start starts; /api/profiles/switch is a change)


class Handler(http.server.BaseHTTPRequestHandler):
    server_version = "HoDChapterLoader/1"

    def log_message(self, fmt, *args):
        sys.stderr.write("%s\n" % (fmt % args))

    def local(self):
        return self.headers.get("Host", "").split(":")[0] in ("localhost", "127.0.0.1")

    def send_json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def body(self, limit=chapterpack.MAX_BYTES):
        n = int(self.headers.get("Content-Length", "0") or 0)
        if n < 0 or n > limit:
            raise chapterpack.PackError("request too large")
        return self.rfile.read(n)

    def do_GET(self):
        if not self.local():
            return self.send_error(403)
        url = urllib.parse.urlparse(self.path)
        try:
            if url.path == "/api/state":
                with _WAIT_LOCK:   # (the start waiting before the look: a press during the slow look is its own)
                    waited, pressed = _WAIT["token"], _WAIT["pressed"]
                running = game_running()   # (slow: outside the lock)
                if running and waited is not None:   # (started another way while a start waited for a build: dropped)
                    _wait_cancel(waited, why="the game was started another way")
                elif waited is not None:   # (the Level Editor changed what the game gets since the press: dropped)
                    edited = _editor_change_since(pressed)
                    if edited:
                        _wait_cancel(waited, why="%s in the Level Editor (press Start again)" % edited)
                with LOCK:   # not while a change is renaming the files this reads
                    st = state(running)
                return self.send_json(st)
            if url.path == "/api/chaptermusic":   # chapters above 32: their music picks and the track list (read-only)
                with LOCK:
                    return self.send_json(chapter_music_state(config()))
            if url.path == "/api/proxylog":   # the live log: ?start=0-4&offset=n&mods=id,id (proxylog.py; read-only)
                q = urllib.parse.parse_qs(url.query)
                exe = gamepaths.game_exe(config().get("exe"))
                if not exe:
                    return self.send_json({"error": "no game is set up (Settings)"}, 400)
                mods = set(filter(None, q.get("mods", [""])[0].split(","))) or None
                return self.send_json(proxylog.read(os.path.join(os.path.dirname(exe), "hodmods"),
                                                    int(q.get("start", ["0"])[0]), int(q.get("offset", ["0"])[0]), mods))
            if url.path == "/api/hodmods/reloadable":   # the running start's Debug script mods Reload takes
                running = game_running()   # (slow: outside the lock)
                with LOCK:
                    return self.send_json({"running": running, "mods": HODMODS.reloadable() if running else []})
            if modview.handle_get(self, url, urllib.parse.parse_qs(url.query)):   # the HoD Mods tab (read-only look into a .hodmod)
                return
            if charviewer.handle_get(self, url, urllib.parse.parse_qs(url.query)):   # the Character Viewer (read-only)
                return
            if artbrowse.handle_get(self, url, urllib.parse.parse_qs(url.query)):   # Art & Sounds (the player's own games)
                return
            if charbuild.handle_get(self, url, urllib.parse.parse_qs(url.query)):   # Build a character (its page)
                return
            path = "/index.html" if url.path in ("/", "") else url.path
            full = os.path.normpath(os.path.join(STATIC, path.lstrip("/")))
            if not full.startswith(STATIC + os.sep) or not os.path.isfile(full):
                return self.send_error(404)
            ctype = {".html": "text/html; charset=utf-8", ".js": "text/javascript", ".css": "text/css",
                     ".svg": "image/svg+xml", ".png": "image/png", ".json": "application/json"}.get(os.path.splitext(full)[1], "application/octet-stream")
            data = open(full, "rb").read()
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(data)
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            self.send_json({"error": str(e)}, 500)

    def do_POST(self):
        # Only this tool's own page: same origin, and a custom header other sites cannot send without asking.
        origin = self.headers.get("Origin")
        if not self.local() or self.headers.get("X-HoD-Loader") != "1" or \
                (origin is not None and urllib.parse.urlparse(origin).netloc != self.headers.get("Host")):
            return self.send_error(403)
        url = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(url.query)
        try:
            if url.path.startswith("/api/modview/"):   # the HoD Mods tab: upload to look into, edit drafts, Save as (never the loader's own mods)
                if not modview.handle_post(self, url, self.body(modview.MAX_UPLOAD * 2)):
                    self.send_error(404)
                return
            if url.path.startswith("/api/artbrowse/"):   # Art & Sounds: its own lock; previews in memory, never saved
                artbrowse.handle_post(self, url, self.body(1 << 20))
                return
            if url.path.startswith("/api/online/"):   # the Online panel: its own lock (the launch takes LOCK)
                st = online_route(url.path, json.loads(self.body(1 << 16) or b"{}"))
                return self.send_json(st, 400 if st["error"] else 200)
            if url.path in ("/api/modupdates/check", "/api/modupdates/install"):   # GitHub: never under the lock
                req = json.loads(self.body(1 << 12) or b"{}")
                if url.path == "/api/modupdates/check":
                    return self.send_json(updates_check(req.get("ids")))
                return self.send_json(update_install(str(req.get("id") or "")))
            if url.path == "/api/reveal":   # {what}: Settings' Open in Explorer (no change: outside the lock)
                req = json.loads(self.body(1 << 12) or b"{}")
                return self.send_json({"ok": True, "path": reveal(str(req.get("what", "")))})
            if url.path == "/api/chapter/rom":   # {id}: its enemies' ROM picked (a native dialog): never under the lock
                req = json.loads(self.body(1 << 12) or b"{}")
                return self.send_json(chapter_rom(str(req.get("id", ""))))
            if url.path == "/api/browse":   # a native dialog can stay open a while: never under the lock
                req = json.loads(self.body(1 << 20) or b"{}")
                return self.send_json({"path": browse(req.get("kind", "mod"), req.get("initial", ""))})
            if url.path == "/api/romtiles/source":   # {path}: the player's own ROM for chapters with ROM tiles
                req = json.loads(self.body(1 << 12) or b"{}")   # (romtiles has its own lock)
                try:
                    game = romtiles.add_source(str(req["path"]))
                except romtiles.RomTilesError as e:   # (not a ROM, or not one of the games: the page says why)
                    return self.send_json({"error": str(e)}, 400)
                return self.send_json({"ok": True, "game": game, "games": romtiles.status()})
            if url.path == "/api/music/upload":   # a music pack dropped on the page: it streams in outside the lock
                tmp = _music_upload(self)
                try:
                    with LOCK:
                        return self.send_json({"ok": True, "music": music_add(open(tmp, "rb").read(),
                                                                              os.path.basename(q.get("name", ["music pack"])[0]))})
                finally:
                    try:
                        os.remove(tmp)
                    except OSError:
                        pass
            if url.path.startswith("/api/charbuild/"):   # Build a character: a character from parts, added as a game mod
                req = json.loads(self.body(8 << 20) or b"{}")
                with LOCK:
                    st = charbuild.handle_post(url.path, req, config(), _charbuild_add)
                return self.send_json(st, 400 if st.get("error") else 200)
            if url.path == "/api/hodmods/reload":   # {id}: Reload a Debug script mod in the running game (v0.20 F)
                req = json.loads(self.body(1 << 12) or b"{}")
                if not game_running():   # (slow: outside the lock)
                    raise hodmod.PatchError("Reload works while the game runs: start it from here first")
                with LOCK:
                    return self.send_json(dict(HODMODS.reload_behaviour(str(req.get("id", ""))), ok=True))
            if url.path == "/api/list/upload":   # a mod list dropped on the page (raw bytes): it arrives outside the lock
                tok, dest = keep_upload(self)
                with LOCK:
                    return self.send_json(dict(check_list(dest), token=tok))
            with LOCK:
                return self.route(url.path, q)
        except (chapterpack.PackError, hodmod.PatchError, modlist.ListError, musicpack.MusicPackError,
                profiles.ProfileError, modupdates.UpdateError) as e:
            self.send_json({"error": str(e)}, 400)
        except (KeyError, TypeError, ValueError) as e:   # (a request with a missing or wrong-typed value)
            traceback.print_exc()
            self.send_json({"error": "the request was not understood (%s: %s)" % (type(e).__name__, e)}, 400)
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            self.send_json({"error": "%s: %s" % (type(e).__name__, e)}, 500)

    def route(self, path, q):
        if path not in READ_ONLY_POSTS:   # (a change: a start waiting for a build was pressed for the set before it;
            #                                 the change's own result is what the page shows, except for the page's
            #                                 own call-off)
            _wait_cancel(why={"/api/launch/cancel": "a change was planned on the page (press Start again)",
                              "/api/launch/stop": "you pressed Cancel (press Start again when you want the game)"}
                         .get(path))
            ONLINE.recheck()   # (in a room: this player's setup is looked at again once the change is done)
        if path == "/api/hodmods/upload":   # raw .hodmod bytes; ?name=file name
            data = self.body(hodmod.MAX_ZIP)
            added = HODMODS.add(data, os.path.basename(q.get("name", ["mod"])[0]))
            _PKG_DIRTY[0] = True   # (a new version of a mod that is on: its package is made again at the next look)
            return self.send_json({"ok": True, "hodmod": added})
        if path == "/api/mods/upload":   # raw .hodchapter bytes; ?name=file name
            name = os.path.basename(q.get("name", ["chapter"])[0])
            stem = re.sub(r"[^A-Za-z0-9 _.-]", "_", os.path.splitext(name)[0])[:60] or "chapter"
            data = self.body()
            chapterpack.read_manifest(data)
            os.makedirs(os.path.join(DATA, "mods"), exist_ok=True)
            dest = os.path.join(DATA, "mods", stem + chapterpack.EXT)
            n = 2
            while os.path.exists(dest):
                if open(dest, "rb").read() == data:
                    break
                dest = os.path.join(DATA, "mods", "%s_%d%s" % (stem, n, chapterpack.EXT))
                n += 1
            if not os.path.exists(dest):
                open(dest, "wb").write(data)
            e = track(dest, True)
            return self.send_json({"ok": True, "mod": e, "older": older_export(e)})
        req = json.loads(self.body(1 << 20) or b"{}")
        if path == "/api/chaptermusic/set":   # {chapter, stage, boss, extra}: a chapter above 32's music picks (chaptermusic.py)
            return self.send_json(chapter_music_set(req))
        if path == "/api/music/add":   # {path}: a .hodmusic, an older pack's file, or an unpacked pack folder
            p = str(req.get("path") or "")
            if not (os.path.isfile(p) or os.path.isdir(p)):
                raise chapterpack.PackError("choose a music pack file or folder")
            return self.send_json({"ok": True, "music": music_add(p, p)})
        if path == "/api/music/install":
            return self.send_json({"ok": True, "result": music_install(str(req["id"]), req.get("package"))})
        if path == "/api/music/render":   # {id, path}: a soundtrack pack's music made from the player's copy of the game
            return self.send_json({"ok": music_render(str(req["id"]), str(req.get("path") or ""))})
        if path == "/api/music/uninstall":
            return self.send_json({"ok": True, "removed": music_uninstall(int(req["package"]))})
        if path == "/api/music/forget":
            music_forget(str(req["id"]), bool(req.get("delete_file")))
            return self.send_json({"ok": True})
        if path == "/api/browse":
            return self.send_json({"path": browse(req.get("kind", "mod"), req.get("initial", ""))})
        if path == "/api/setup/detect":
            exe = req.get("exe", "")
            if not os.path.isfile(exe) or not exe.lower().endswith(".exe"):
                raise chapterpack.PackError("choose the game's .exe file")
            return self.send_json({"candidates": content_candidates(exe)})
        if path == "/api/setup/save":
            exe, root = req.get("exe", ""), req.get("content_root", "")
            if not os.path.isfile(exe):
                raise chapterpack.PackError("the exe was not found")
            if not os.path.isdir(root):
                raise chapterpack.PackError("that folder does not exist")
            root, note = content_root_for(exe, root)
            _store("config.json", dict({"exe": os.path.abspath(exe), "content_root": os.path.abspath(root)},
                                       **({"overlay_style": _load("config.json", {})["overlay_style"]}
                                          if "overlay_style" in _load("config.json", {}) else {})))   # (kept)
            return self.send_json({"ok": True, "content_root": os.path.abspath(root), "note": note})
        if path == "/api/window":   # the game window: fullscreen, windowed or default (the game's own settings file)
            cfg = config()
            if not gamepaths.window_support(cfg.get("exe")):
                raise chapterpack.PackError("this game build has no window setting")
            mode = req.get("mode")
            try:
                gamepaths.set_window_mode(cfg.get("exe"), None if mode == "default" else mode)
            except (OSError, ValueError) as e:
                raise chapterpack.PackError("the game window could not be set: %s" % e) from None
            note = ("the game is running: it saves the window as it is now when it closes, which replaces this. Close "
                    "the game, then choose again" if gamepaths.remembers_window(cfg.get("exe")) and game_running() else "")
            return self.send_json({"ok": True, "mode": gamepaths.window_mode(cfg.get("exe")), "note": note})
        if path == "/api/overlay_style":   # {style: {panel|collision|ai: {font, pct}}}: Settings > Overlay text (saved in config.json)
            if "style" in req:
                try:
                    style = overlaystyle.validate(req.get("style"))
                except ValueError as e:
                    raise chapterpack.PackError(str(e)) from None
                c = dict(_load("config.json", {}))
                c["overlay_style"] = style
                _store("config.json", c)
            return self.send_json({"ok": True, "overlay_style": overlaystyle.clean(_load("config.json", {}).get("overlay_style"))})
        if path == "/api/save_backups":   # {keep}: how many save backups made before starts are kept (pruned at once)
            try:
                keep, gone = savebackups.set_keep(DATA, req.get("keep"))
            except ValueError as e:
                raise chapterpack.PackError(str(e)) from None
            return self.send_json({"ok": True, "keep": keep, "removed": len(gone)})
        if path == "/api/survival_arena":   # {stage}: the arena Survival plays from the next start (null: none picked)
            survivalarena.save_choice(DATA, req.get("stage"))
            return self.send_json({"ok": True, "survival_arenas": survivalarena.loader_state(marketplace(config()), DATA)})
        if path == "/api/mods/add":
            p = req.get("path", "")
            if p.lower().endswith(hodmod.EXT) and os.path.isfile(p):   # a game mod: a copy goes in loader_data
                if os.path.getsize(p) > hodmod.MAX_ZIP:
                    raise hodmod.PatchError("that file is too large for a game mod")
                with open(p, "rb") as f:
                    added = HODMODS.add(f.read(), os.path.basename(p))
                    _PKG_DIRTY[0] = True   # (a new version of a mod that is on: its package is made again)
                    return self.send_json({"ok": True, "hodmod": added})
            if not p.lower().endswith(chapterpack.EXT) or not os.path.isfile(p):
                raise chapterpack.PackError("choose a %s or %s file" % (chapterpack.EXT, hodmod.EXT))
            e = track(p, False)
            return self.send_json({"ok": True, "mod": e, "older": older_export(e)})
        if path in ("/api/hodmods/check", "/api/hodmods/apply", "/api/hodmods/remove", "/api/hodmods/remove_update"):
            cfg = config()
            if not (cfg.get("exe") and cfg.get("content_root")):
                raise chapterpack.PackError("choose the game in Settings first")
            if path == "/api/hodmods/check":   # how the mods would fit with the page's plan (nothing changes)
                return self.send_json({"hodmods": HODMODS.preview(cfg, req.get("changes") or {}, req.get("order"))})
            running = game_running()
            if path == "/api/hodmods/apply":   # the page's plan: {changes: {id: {enabled, options}}, order: [ids]}
                return self.send_json({"ok": True, "notes": apply_hodmods(cfg, req.get("changes") or {},
                                                                          req.get("order"), running)})
            elif path == "/api/hodmods/remove_update":   # {id}: a built-in mod's added update goes (the shipped one
                title, notes = HODMODS.remove_update(cfg, str(req.get("id", "")), running=running)   # is used again)
            else:
                title, notes = HODMODS.remove(cfg, str(req.get("id", "")), running=running,
                                              delete_saves=bool(req.get("delete_saves")))
            notes += _after_hodmods_change(cfg, running)
            return self.send_json({"ok": True, "removed": title, "notes": notes})
        if path == "/api/modupdates/rollback":   # {id}: the copy in use before the last Update (modupdates.py)
            return self.send_json(update_rollback(str(req.get("id") or "")))
        if path.startswith("/api/profiles/"):   # mod profiles: named sets of game mods (modloader/profiles.py)
            return self.send_json(profiles_api(path.rsplit("/", 1)[1], req))
        if path == "/api/list/current":   # the setup as it is: its set code and what a list of it holds
            return self.send_json(current_list(_need_configured()))
        if path == "/api/list/export":   # {path, files}: write the mod list there (with its files, when asked)
            return self.send_json({"ok": True, "result": export_list(str(req.get("path") or ""), bool(req.get("files")))})
        if path == "/api/list/check":   # {path} or {token}: how a mod list fits; add: first add the files it holds
            return self.send_json(check_list(_list_path(req), bool(req.get("add"))))
        if path.startswith("/api/hodmods/resources/"):   # a game mod's files from the player's own games
            return self.send_json(resources_api(path.rsplit("/", 1)[1], req))
        if path.startswith("/api/romchar/"):   # Character from a ROM: list, detect {path}, build {path, character, host}
            return self.send_json(romchar_api(path.rsplit("/", 1)[1], req))
        if path == "/api/list/declined":   # {id, on}: the import's "I don't have them" for a mod's files
            return self.send_json(set_declined(str(req.get("id", "")), bool(req.get("on"))))
        if path == "/api/mods/replace":   # {id: the entry just added, old: the installed entry it is a newer export of}
            return self.send_json({"ok": True, "mod": replace_entry(str(req["id"]), str(req["old"]))})
        if path == "/api/mods/forget":
            forget(req["id"], bool(req.get("delete_file")))
            return self.send_json({"ok": True})
        if path == "/api/dlc/fix_names":   # {names: [file names]}: DLC package files over 42 characters -> their first 42
            _need_game_closed()
            names, cfg = req.get("names"), _need_configured()
            try:   # (problems in the result: file steps that failed after the list was changed; the DLC stays installed)
                res = gamepaths.fix_long_dlc_names(cfg["exe"], game_data_dir(cfg),
                                                   names=[str(n) for n in names] if isinstance(names, list) else None)
            except ValueError as e:
                raise chapterpack.PackError(str(e)) from None
            except OSError as e:
                raise chapterpack.PackError("the names could not be changed (%s)" % e) from None
            return self.send_json({"ok": True, "result": res})
        if path in ("/api/launch/cancel", "/api/launch/stop"):   # (a change planned on the page, or the Cancel button:
            #                                                      route() above called the waiting start off)
            return self.send_json({"ok": True})
        if path == "/api/launch":   # check what is installed, start the game, then check its chapter list
            return self.send_json({"ok": True, "launch": launch_game()})
        if path == "/api/launch_instance":   # Start Instance 2-6 (instances.py)
            return self.send_json({"ok": True, "result": launch_instance(int(req["n"]))})
        if path == "/api/instances":   # the instances' settings and this PC's output devices
            return self.send_json({"settings": instances.settings(_load), "devices": instances.audio_devices()})
        if path == "/api/instances/copy_saves":   # Settings > Instances: the player's saves into instance n
            return self.send_json({"ok": True, "result": copy_instance_saves(int(req["n"]))})
        if path == "/api/instances/save":
            try:
                return self.send_json({"ok": True, "settings": instances.save_settings(_store, req)})
            except instances.InstanceError as e:
                raise chapterpack.PackError(str(e)) from None
        if path == "/api/install":
            return self.send_json({"ok": True, "result": install(req["id"], int(req["chapter"]))})
        if path == "/api/apply":   # the page's whole plan: every mod that is to be in the game, and where
            return self.send_json({"ok": True, "result": apply_plan(list(req.get("mods") or []), req.get("base") or {})})
        if path == "/api/uninstall":
            return self.send_json({"ok": True, "removed": uninstall_package(int(req["package"]))})
        if path == "/api/uninstall_editor":
            return self.send_json({"ok": True, "removed": uninstall_editor_level(int(req["package"]), str(req.get("folder", "")))})
        if path == "/api/saves":
            return self.send_json({"saves": saves()})
        if path == "/api/saves/clear":
            chapters = [int(c) for c in req.get("chapters", [])]
            return self.send_json({"ok": True, "backup": clear_chapters(req["path"], chapters, bool(req.get("cleared")))})
        if path == "/api/saves/clear_options":   # (Clear Save Data Options: what each tick would change)
            return self.send_json(dict(clear_options(str(req["path"])), ok=True))
        if path == "/api/saves/clear_selected":
            return self.send_json({"ok": True, "result": clear_selected(str(req["path"]), list(req.get("keys") or []),
                                                                         req.get("uncleared"))})
        if path == "/api/saves/export":
            return self.send_json({"ok": True, "result": export_save(str(req["path"]), str(req["to"]))})
        if path == "/api/saves/import":
            return self.send_json({"ok": True, "result": import_save(str(req["path"]), str(req["from"]))})
        if path.startswith("/api/stores/"):   # mod save data (stores_api)
            return self.send_json(dict(stores_api(path.rsplit("/", 1)[1], req), ok=True))
        self.send_error(404)


class Server(http.server.ThreadingHTTPServer):
    allow_reuse_address = False   # (on Windows that would let a second loader share the port)

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def sweep_dump_temp():
    """Disc images copied out of zips (hodlib/dumps.py) that a run left behind (closed mid-copy, a crash): at
    start-up no extraction job runs, so every one is a leftover, whatever its age."""
    if any((HODMODS.jobs.view(m) or {}).get("state") == "running" for m in list(HODMODS.jobs.jobs)):
        return
    from hodlib import dumps
    dumps.sweep_temp(os.path.join(DATA, "dump-temp"), age=0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8780)
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    url = "http://localhost:%d/" % a.port
    try:
        srv = Server(("127.0.0.1", a.port), Handler)
    except OSError:
        print("The loader is already running (or port %d is taken): opening %s" % (a.port, url))
        if not a.no_browser:
            apprun.open_url(url)
        sys.exit(1)
    print("HoD Mod Loader on", url)
    sweep_dump_temp()
    wait_left_over()   # (a start that waited for a build when HoD Tools closed: the page says it was dropped)
    # (online settings a run that didn't end left in the game's settings file: the player's own back, now or once a
    # game still running from that run is closed)
    ONLINE.restore_when_closed()
    if not a.no_browser:
        threading.Timer(0.5, lambda: apprun.open_url(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:   # (Ctrl+C: stop quietly)
        print("Mod Loader stopped.")
    finally:
        ONLINE.shutdown()   # (leaves the room, stops the bridge, puts the online settings back)
        srv.server_close()


if __name__ == "__main__":
    main()
