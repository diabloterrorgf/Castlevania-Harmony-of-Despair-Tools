"""HoD Mod Loader: install mods into Harmony of Despair as DLC content packages. It is meant for every kind of
DLC package; for now it takes chapters made with the level editor (.hodchapter).

  python modloader.py [--port 8780] [--no-browser]

Opens a page in the browser. The tool can live anywhere: its settings and the mod files dropped on it are kept in
loader_data/ next to this script. On first run it asks for OpenHoD (install it, or where it is) and works out the
content folder (where DLC packages and saves live) from it.

Slots are chapter numbers. The chapter list holds 32 stages in all; chapters 1-6 are the base game and 7-11 the
official map DLC, so those slots are taken, and chapter 32 and package 31 are the level editor's (its Play). Package
numbers run 1-99 (the game's limit); a package above 63 cannot show its own name, and online play sees up to 31. A chapter
mod is installed as content package HoDMod_NN (the loader picks a free package number) whose stage shows as the
chosen chapter; the level editor's Install uses the same code (tools/editor/server.py install_level).
"""
import argparse
import errno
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
import zlib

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
from hodlib import apprun, chapterpack, chaptermusic, customenemies, dlcdiag, gamepaths, hodmod, identity, modpackage, musicpack, officialdlc, procs, saveio, savemusic, txrc, version, xact  # noqa: E402
from hodlib.stage import StageDef  # noqa: E402
from hodlib import survivalarena  # noqa: E402
from hodlib import gamenames  # noqa: E402  (an OpenHoD build's game: names for scripts: game_names.txt)
from hodlib import levelsettings  # noqa: E402
from hodlib import gamelinks  # noqa: E402  (what a chapter takes from the player's own game and DLC)
from hodlib import webguard  # noqa: E402  (other sites' pages kept out)
from hodlib import ziputil  # noqa: E402  (zips from other people: bounded reads)
from hodlib import modmatch  # noqa: E402  (... and the game mods every player must have: mod_match.txt)
from hodlib import stagefp  # noqa: E402  (an OpenHoD build's online stage versions: stage_fp.txt)
from hodlib import stagetime  # noqa: E402  (an OpenHoD build's stage time limits: stage_time.txt)
from hodlib import levelscript  # noqa: E402  (OpenHoD level scripts: a behaviour mod per chapter with a script)
from hodlib import androidzip  # noqa: E402  (Settings: the game zip for OpenHoD's Android app)
from hodlib import enemyproxy as forkstamp  # noqa: E402  (is_fork: the OpenHoD fork's hodfork.json)
from hodlib import legaltexts  # noqa: E402
from hodlib import msruntime  # noqa: E402  (Microsoft's C++ runtime, which the player installs)
from hodlib import directplay  # noqa: E402  (OpenHoD: Start straight into a chapter, --play.*)
from hodlib import pkgnum, toolcaps  # noqa: E402  (package numbers in names; what the chosen game takes)
from hodlib import titlepack  # noqa: E402  (the titles of chapters in packages 64-99: HoDTitles_NN)
from hodlib import kinds  # noqa: E402  (engine kinds: spec v0.28)
from hodlib import levelrefs  # noqa: E402  (game mods folded into another: folded_id)
from hodlib import bossrules  # noqa: E402  (the boss_rules kind's rows from the installed chapters)
from hodlib import nextchapter  # noqa: E402  (chapters that lead into another: next_chapter.txt)
from hodlib import skeletons  # noqa: E402  (stages that go on when every player is a skeleton: skeletons.txt)
from hodlib import things  # noqa: E402  (a level's own things to pick up, throw and break: a script of this start)
from hodlib import enemygrab  # noqa: E402  (OpenHoD's enemy grab switches: enemy_grab.txt)
from hodlib import bossrooms  # noqa: E402  (OpenHoD's boss rooms: boss_rooms.txt)
from hodlib import enemypaths  # noqa: E402  (the enemy_paths kind's patrol paths from the installed chapters)
from hodlib import forkids  # noqa: E402  (an OpenHoD build's per-package declarations: openhod_ids.json)
from hodlib import forkchars  # noqa: E402  (an OpenHoD build's character declarations: openhod_ids.json)
from hodlib import forkcrash  # noqa: E402  (OpenHoD crash reports: the start's mods list, the summary after a crash)
from hodlib import charmodules  # noqa: E402  (OpenHoD "char-modules": seatless characters by UUID tag)
from hodlib import mod2check, sharedpack  # noqa: E402  (mods of format 2, and the one package they share)
from hodlib import roster  # noqa: E402  (the character roster's roster.txt: CHARACTER_ROSTER_DESIGN §7)
from hodlib import laststart  # noqa: E402  (OpenHoD started without HoD Tools: the mods of its last start)
from hodlib import savebackups  # noqa: E402  (save backups before every start; Play's put-back of the save)
from hodlib import saveconvert  # noqa: E402  (a save between the stock format and OpenHoD's: FORK_HEAP_AND_CHAPTERS_DESIGN 2.5)
from modloader import hodmods, modlist, readiness  # noqa: E402  (game mods, .hodmod; mod lists, .hodlist; who can't
#                                                                 use a list's game mods)
from modloader import steamapi  # noqa: E402  (whether Steam runs)
from modloader import oldonline, roomsetup  # noqa: E402  (the old game's settings back; what a room's players are told)
from modloader import conflicts, profiles  # noqa: E402  (the conflict view of the game mods that are on; mod profiles)
from modloader import modupdates  # noqa: E402  (Check for updates: mods that say where they are published)
from modloader import proxylog  # noqa: E402  (the live log view: the HoD proxy's last 5 starts' logs)
from modloader import gamesettings  # noqa: E402  (the fork's Game settings page)
from modloader import overlaystyle  # noqa: E402  (Settings > Overlay text: HOD_OVERLAY_STYLE)
from hodlib import openhodplace  # noqa: E402  (which OpenHoD: the first window)
from hodlib import buildtarget  # noqa: E402  (which OS and CPU a build is for)
from modloader import forkinstall  # noqa: E402  (install, setup and update of the fork copy)
from hodlib import newnames  # noqa: E402  (what is taken over from the names before OpenHoD.exe)
from modloader import instances  # noqa: E402  (Play's Start Instance 2-6: several instances on one PC)
from modloader import modrules  # noqa: E402  (which game mods every player of an online room must have)
from modloader import forkonline  # noqa: E402  (the fork's own online, F7: --hod.* start arguments and its live link)

DATA = os.environ.get("HOD_LOADER_DATA") or os.path.join(ROOT, "loader_data")   # (named by a phone's app: gamepaths.loader_data)
STATIC = os.path.join(ROOT, "static")
TITLE_ID = "58410A7A"
MAX_STAGES = 32          # the chapter-select screen holds 32 stages in all (and the save's record arrays hold chapters 1-32)
TOP_CHAPTER = 99         # the top chapter NUMBER: 33-99 need the HoD proxy's "chapters" feature (it keeps their records
# beside the save, single player only: docs/research/DLC_99_AND_HODPATCH.md §11). The stage COUNT stays MAX_STAGES.
LIST_STAGES = 99         # the stage count with the HoD proxy's "stage-list-99" (Select a Chapter's object grown, §7.2)


def max_stages():
    """How many stages the chapter list may hold: 99 with a HoD proxy that has stage-list-99 or on an OpenHoD build with
    chapters-99 (its Select a Chapter has a slot per stage; with chapters-any no end), else 32."""
    if any_chapters():
        return toolcaps.LAST_NUMBER
    return LIST_STAGES if HODMODS.stagelist_ready() or fork_chapters() else MAX_STAGES   # (OpenHoD: as toolcaps.max_stages)


def _game(cfg=None):
    cfg = cfg if cfg is not None else config()
    return gamepaths.game_exe(cfg.get("exe")) or cfg.get("exe")


def any_chapters(cfg=None):
    """Whether the chosen game is an OpenHoD build that takes any number of chapters (toolcaps.ANY_FEATURE in its stamp)."""
    exe = _game(cfg)
    return bool(exe) and toolcaps.any_chapters(exe)


def top_package(cfg=None):
    """The highest package number the chosen game takes."""
    return toolcaps.LAST_NUMBER if any_chapters(cfg) else MAX_PACKAGES


def list_stages(pkgs):
    """The stages in the game's chapter list: the base game's and every installed package's."""
    return BASE_CHAPTERS + sum(len(p.get("stages") or []) for p in pkgs)


FORK_CHAPTERS = "chapters-99"   # (openhod.json "features": the fork keeps chapters 33-99 in its own source and save,
# FORK_HEAP_AND_CHAPTERS_DESIGN.md 2.3; no HoD proxy, no chapters.keep)


def fork_chapters(cfg=None):
    """Whether the chosen game is an OpenHoD build with "chapters-99" in its stamp: 33-99 need nothing from the tools."""
    cfg = cfg if cfg is not None else config()
    if not cfg.get("exe"):
        return False
    from hodlib import enemyproxy
    exe = gamepaths.game_exe(cfg["exe"]) or cfg["exe"]
    return enemyproxy.fork_has_feature(exe, FORK_CHAPTERS)


def top_chapter():
    """The highest chapter number a mod may be installed as: 99 with a HoD proxy that has the chapters feature or on an
    OpenHoD build with chapters-99, else 32."""
    if any_chapters():
        return toolcaps.LAST_NUMBER
    return TOP_CHAPTER if HODMODS.chapters_ready() or fork_chapters() else MAX_STAGES


def high_chapters(pkgs):
    """The installed chapters above 32, sorted (the HoD proxy's "chapters" feature keeps their records; no online)."""
    return sorted({s["chapter"] for p in pkgs for s in p.get("stages") or []
                   if isinstance(s.get("chapter"), int) and s["chapter"] > MAX_STAGES})


def old_build_check(cfg, high):
    """Refuses the start of an OpenHoD build from before chapters-any with a chapter above 99 installed (high: high_chapters): it
    writes that chapter's records into other places of the save (docs/research/OPENHOD_NOLIMIT_CHAPTERS.md)."""
    over = [c for c in high if c > TOP_CHAPTER]
    if over and fork_chapters(cfg) and not any_chapters(cfg):
        raise chapterpack.PackError("the game was not started: chapter%s %s %s above 99, and this older OpenHoD build would damage your "
                                    "save with %s: update OpenHoD, or move %s to 12-99" % (
                                        "s" if len(over) > 1 else "", ", ".join(map(str, over)), "are" if len(over) > 1 else "is",
                                        *["them" if len(over) > 1 else "it"] * 2))


FORK_ONLINE_CHAPTERS = "online-chapters-99"   # (openhod.json "features": the fork's lobby takes 33-99 online,
# OPENHOD_LIMITS.md 4; online protocol 4, so every member runs such a build)


def fork_online_chapters(cfg=None):
    """Whether the chosen game is an OpenHoD build with "online-chapters-99" in its stamp: online play takes 33-99."""
    cfg = cfg if cfg is not None else config()
    if not cfg.get("exe"):
        return False
    from hodlib import enemyproxy
    exe = gamepaths.game_exe(cfg["exe"]) or cfg["exe"]
    return enemyproxy.fork_has_feature(exe, FORK_ONLINE_CHAPTERS)


def _fork_music_zones(exe):
    """Whether the game at exe is an OpenHoD build with "music-zones" in its stamp: its stage update checks the levels'
    music zones in source (hodlib/musiczones.py fork_text; LEVEL_EDITOR_FORK_SOURCE.md §2e)."""
    if not exe:
        return False
    try:
        from hodlib import enemyproxy, musiczones
        return enemyproxy.fork_has_feature(gamepaths.game_exe(exe) or exe, musiczones.FORK_FEATURE)
    except (OSError, ImportError, ValueError):
        return False


def online_chapters_check():
    """Online play keeps to chapters 1-32 (the lobby's code reads past its 32 slots for a higher one, §11.2 D):
    refused while any chapter above 32 is installed, except on an OpenHoD build with online-chapters-99."""
    cfg = config()
    if not (cfg.get("exe") and cfg.get("content_root")):
        return
    if fork_online_chapters(cfg):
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
        # (an OpenHoD build with chapters-99 lists every stage itself: no keep file, so it never keeps a proxy placed)
        want = list_stages(packages(cfg)) > MAX_STAGES and not fork_chapters(cfg)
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


def wide_text_banks(cfg):
    """Whether the chosen game is an OpenHoD build with "wide-text-banks" in its stamp: packages 64-99 name their own
    text (titlepack.WIDE_FEATURE), so no titles package is needed."""
    if not cfg.get("exe"):
        return False
    from hodlib import enemyproxy
    return enemyproxy.fork_has_feature(gamepaths.game_exe(cfg["exe"]) or cfg["exe"], titlepack.WIDE_FEATURE)


def titles_sync(cfg):
    """The titles package right (hodlib/titlepack.py, F4): a text id names one of 64 banks, so a chapter installed in
    package 64-99 would show another chapter's title in Select a Chapter; the Mod Loader's HoDTitles_NN (NN below 64)
    holds those titles and their stage and music ids point into it. Gone again with no package of 64-99, and not used
    by a game that reads banks above 63 (wide_text_banks: the chapters' ids then name their own text). Best effort:
    -> [note] (why the titles of 64-99 can't show), never a refusal."""
    mk, hd = marketplace(cfg), headers_dir(cfg)
    if not cfg.get("content_root") or not os.path.isdir(mk):
        return []
    try:
        if not titlepack.high_packages(mk) and not titlepack.installed(mk):
            return []
        if wide_text_banks(cfg):
            from hodlib import textkeys
            pins = textkeys.load_pins(DATA)   # (the titles above package 255 are texts by name: titlepack.named_texts)
            had = dict(pins)
            titlepack.sync(mk, hd, [], None, wide=True, pins=pins)
            if pins != had:
                textkeys.save_pins(DATA, pins)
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
    """Whether the game's own online play is on (netplay_enabled = true in the settings file next to its exe):
    HarmonyRecomp's F6 > Online lobbies are then reachable from a normal Start (CHAPTERS99_REVIEW_1208 F2)."""
    path = gamepaths.game_config_path(exe)
    if forkstamp.is_fork(exe):
        return False   # (the fork's old lobby is compiled out: its F7 online is chosen per start in the fork online panel)
    try:
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            raw = instances.toml_values(f.read()).get("netplay_enabled", "")
    except (OSError, TypeError):
        return False
    return raw.split("#", 1)[0].strip().strip('"').strip("'").lower() == "true"


def netplay_chapters_check(cfg, high):
    """A normal Start with the game's own online play on keeps to chapters 1-32, as the Online window does
    (online_chapters_check): the HoD proxy already keeps 33-99 out of every lobby list, this says why up front. An
    OpenHoD build with online-chapters-99 takes them online."""
    if high and netplay_on(cfg.get("exe")) and not fork_online_chapters(cfg):
        raise chapterpack.PackError(
            "the game was not started: online play is on in the game's settings (netplay_enabled in "
            "game's settings file), and online play keeps to chapters 1-32: chapter%s %s %s installed above 32 (single "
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
                os.makedirs(DATA, exist_ok=True)
                f = open(os.path.join(DATA, ".lock"), "a+")
                end = time.time() + 60
                while True:
                    try:
                        if os.name == "nt":
                            import msvcrt
                            f.seek(0)
                            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                        else:
                            import fcntl
                            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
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
                f, self._f = self._f, None
                try:
                    if os.name == "nt":   # (elsewhere closing the file lets the lock go)
                        import msvcrt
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
    """One of the loader's own files, or default when there is none. A file another program holds for a moment is waited
    for, and one that can't be opened is an error: read as "nothing there", the next _store would put that in its place.
    A damaged one is kept beside it as <name>.bad-<time> (_set_aside) before default stands in for it."""
    path = os.path.join(DATA, name)
    for k in range(20):
        try:
            with open(path, "rb") as f:
                raw = f.read()
            break
        except FileNotFoundError:
            return default
        except OSError as e:
            if k == 19:
                raise chapterpack.PackError("%s can't be read (%s): another program may hold it; try again" % (path, e)) from None
            time.sleep(0.1)
    try:
        v = json.loads(raw.decode("utf-8"))
        if not isinstance(v, type(default)):
            raise ValueError("not a %s" % type(default).__name__)
    except (ValueError, RecursionError) as e:
        _set_aside(path, raw, e)
        return default
    if name in ("mods.json", "music.json"):   # (entries the loader can use)
        v = [e for e in v if isinstance(e, dict) and isinstance(e.get("id"), str) and isinstance(e.get("path"), str)]
    return v


LOADER_NOTES = []   # (what this run has to tell once, on the page: damaged files kept, a Play's save put back)


def _set_aside(path, raw, why):
    """A damaged file of the loader's, kept as <name>.bad-<time>: the next change writes a new one in its place."""
    dest = "%s.bad-%s-%s" % (path, time.strftime("%Y%m%d-%H%M%S"), uuid.uuid4().hex[:4])
    try:
        with open(path, "rb") as f:
            if f.read() != raw:   # (written again meanwhile)
                return
        os.replace(path, dest)
    except OSError:
        return
    LOADER_NOTES.append("%s was damaged (%s): it starts empty again, and the damaged file is kept as %s"
                   % (os.path.basename(path), why, dest))
    print(LOADER_NOTES[-1], flush=True)


def _store(name, obj):
    os.makedirs(DATA, exist_ok=True)
    saveio.write_whole(os.path.join(DATA, name), json.dumps(obj, indent=1, ensure_ascii=False).encode("utf-8"))


def config():
    """OpenHoD's program and content folder: chosen in the first window or made by the installer, else found by itself (tools
    next to OpenHoD). A saved game that is gone or is another build counts as none: setup_view says so on the page."""
    cfg = gamepaths.current_paths(_load("config.json", {}))   # (an update may have brought the program and its folders new names)
    if cfg.get("exe") and cfg.get("content_root"):
        return cfg if _usable(cfg["exe"]) else {k: v for k, v in cfg.items() if k not in ("exe", "content_root", "auto")}
    found = gamepaths.detect()
    if found["exe"] and found["content_root"] and _usable(found["exe"]):
        return {"exe": found["exe"], "content_root": found["content_root"], "auto": True}
    return cfg


def _usable(exe):
    """OpenHoD, or a copy of it that lost its stamp or its program in an update that was cut off (Roll back needs it)."""
    return openhodplace.is_openhod(exe) or _stampless_copy(exe) or _programless_copy(exe)


def _programless_copy(exe):
    try:
        return not os.path.isfile(exe) and forkstamp.is_fork(exe) and bool(forkinstall.list_backups(exe))
    except (OSError, forkinstall.InstallError):
        return False


def saved_exe():
    """The game used before, whatever it is: config.json's, else the one found by itself (never saved). None without one. (An
    older build's own files are offered to the installer, and it never installs into that build's folder.)"""
    exe = gamepaths.current_paths(_load("config.json", {})).get("exe")
    return exe if isinstance(exe, str) and exe else gamepaths.detect()["exe"]


_FOUND = {"t": 0.0, "key": None, "val": [], "thread": None}
_FOUND_LOCK = threading.Lock()
FOUND_WAIT = 0.6   # (seconds the page waits for the search: a drive that sleeps takes longer to wake)


def setup_view():
    """For the page while no OpenHoD is set up: {"why": a line about the game used before, "found": installations on this PC,
    "looking": the search still goes on, so the page asks again}. Kept 10 s: the page asks every few seconds."""
    cfg = _load("config.json", {})
    saved, was = saved_exe() or "", cfg.get("tools_home")
    key = (saved, was)

    def look():
        try:
            val = openhodplace.find(tools_folder(), saved, was if isinstance(was, str) else "")
        except Exception:  # noqa: BLE001  (a folder that can't be looked at never stops the page)
            traceback.print_exc()
            val = []
        with _FOUND_LOCK:
            if _FOUND["key"] == key:
                _FOUND.update(val=val, t=time.time(), thread=None)
    with _FOUND_LOCK:
        if _FOUND["key"] != key:   # (another game was saved meanwhile: a search still going on is no longer for this one)
            _FOUND.update(key=key, val=[], t=0.0, thread=None)
        t = _FOUND["thread"]
        if t is None and time.time() - _FOUND["t"] > 10:
            t = _FOUND["thread"] = threading.Thread(target=look, daemon=True)
            t.start()
    if t is not None:
        t.join(FOUND_WAIT)
    with _FOUND_LOCK:
        return {"why": openhodplace.why_not(saved), "found": _FOUND["val"], "looking": _FOUND["thread"] is not None}


def tools_folder():
    """The HoD Tools folder, as the player sees it (above "HoD Editor Files" in a package)."""
    return forkinstall.tools_home() or gamepaths.ROOT


def setup_save(req):
    """The first window's choice: {exe: OpenHoD's folder or program, content_root: only after need_root}. Its saves and DLC
    folder comes from its own settings; only one given after need_root is written there."""
    try:
        exe = openhodplace.chosen(req.get("exe"))
    except openhodplace.PlaceError as e:
        raise chapterpack.PackError(str(e)) from None
    root, note = str(req.get("content_root") or "").strip().strip('"').strip(), ""
    if root:
        if not os.path.isdir(root):
            raise chapterpack.PackError("There is no folder %s." % root)
        try:
            root, note = content_root_for(exe, root)
        except chapterpack.PackError:   # (nothing in it yet: OpenHoD fills it)
            root = os.path.abspath(root)
        try:   # (OpenHoD itself has to look there too)
            gamesettings.write(exe, {"harmony.save_location": root})
        except (gamesettings.SettingsError, OSError) as e:
            raise chapterpack.PackError("OpenHoD's setting for that folder was not saved: %s" % e) from None
        if os.path.normcase(os.path.abspath(gamesettings.effective_save_folder(exe))) != os.path.normcase(root):
            raise chapterpack.PackError("OpenHoD's settings file (OpenHoD.toml) names another folder (user_root): take that line out first.")
    else:
        root = os.path.abspath(gamesettings.effective_save_folder(exe))   # (OpenHoD makes it at its first start)
        if not os.path.exists(os.path.splitdrive(root)[0] + os.sep):   # (a drive that isn't there)
            return {"ok": True, "need_root": True, "exe": exe}
    old = _load("config.json", {})
    _store("config.json", dict({"exe": os.path.abspath(exe), "content_root": os.path.abspath(root), "tools_home": tools_folder()},
                               **{k: v for k, v in old.items() if k in ("overlay_style", laststart.SETTING)}))   # (kept)
    ONLINE.restore_when_closed()   # (this game's settings may wait to be put back, too)
    return {"ok": True, "exe": exe, "folder": os.path.dirname(os.path.abspath(exe)), "content_root": os.path.abspath(root), "note": note,
            "other_saves": forkinstall.other_saves(exe)}


def setup_copy_saves(req):
    """The first window's offer (other_saves): the saves in OpenHoD's folder in Documents, copied into the copy's
    own save folder. Those in Documents are only read."""
    if game_running():
        raise chapterpack.PackError("close the game first")
    cfg, exe = _fork_cfg()
    src = forkinstall.other_saves(exe)
    if not src or os.path.normcase(os.path.abspath(str(req.get("from") or ""))) != os.path.normcase(os.path.abspath(src)):
        raise chapterpack.PackError("there are no saves to copy, or this OpenHoD has some of its own already: nothing was copied")
    dst = _inst(gamesettings.copy_saves, src, gamesettings.effective_save_folder(exe))
    return {"ok": True, "folder": dst}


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
        info = os.path.join(folder, "000info")   # (root_dir: with "[PC]" in the path glob would read the folder above it at each state poll)
        dats = [os.path.join(info, n) for n in glob.glob("package*.dat", root_dir=info)]
        if not dats:
            continue
        try:
            num = name[len(chapterpack.MOD_PREFIX):]
            mnum = name[len(musicpack.PREFIX):]
            gnum = name[len(modpackage.PREFIX):]
            pkg = int(num) if name.startswith(chapterpack.MOD_PREFIX) and num.isdigit() else \
                int(mnum) if name.startswith(musicpack.PREFIX) and mnum.isdigit() else \
                int(gnum) if modpackage.FOLDER_RE.match(name) else \
                int(name[len(titlepack.PREFIX):]) if titlepack.FOLDER_RE.match(name) else pkgnum.of_folder(folder)
        except ValueError:
            continue
        if not pkg:   # (no number the game reads)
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
HODMODS.game = lambda: config()
PROFILES = profiles.Profiles(_load, _store)   # (mod profiles: loader_data/profiles.json, with the loader's other data)


def game_running():
    exe = gamepaths.game_exe(config().get("exe"))   # (Dojutsu's launcher stands for the game next to it)
    try:
        if exe:   # (the game of the install written to, by full path: another install's game does not count)
            return procs.exe_running(exe)
        return procs.running(buildtarget.exe_names())
    except OSError:
        return False


# ---------------------------------------------------------------- what the players of a room tell each other (forkroom.py)
def _online_setup():
    """(set code, summary) of this player's setup, for the room's mod-mismatch notice (information only)."""
    with LOCK:   # (not while a change is renaming the files this reads)
        chapters, game_mods, _official, _notes = current_setup(_need_configured())
    return modlist.set_code(chapters, game_mods), roomsetup.setup_summary(chapters, game_mods)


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
            "out": [c["title"] for c in r["chapters"] if c.get("out")],   # (here, but not in the game)
            "host_code": r["list"]["set_code"], "cant": r["cant"], "note": r["older_note"],
            "rows": readiness.rows_from_report(r)}   # (how this player stands, for everyone in the room: names only)


ROOM_GAME = {"setup": _online_setup, "export_list": _online_export, "check_list": _online_check, "share_dir": lambda: IMPORTS}


# ---------------------------------------------------------------- the old game's online settings back (oldonline.py; one more release)
def _old_tomls():
    """Where an online game of the older PC build may have left its lines: beside the game chosen (saved_exe: it no longer
    counts as chosen, config) and one the tools lie next to."""
    out = []
    for exe in dict.fromkeys((gamepaths.game_exe(saved_exe()), gamepaths.find_exe())):
        try:
            if exe and gamepaths.build_family(exe) == "harmonyrecomp" and not forkstamp.is_fork(exe):
                out.append(gamepaths.game_config_path(exe))
        except OSError:
            pass
    return out


def _old_running(toml):
    # (any program in its folder but these tools: the game may have been renamed, and OpenHoD may be the chosen game by now)
    own = {"hod tools.exe", os.path.basename(sys.executable).lower()}
    return any(procs.exe_running(p) for p in glob.glob(os.path.join(glob.escape(os.path.dirname(toml)), "*.exe"))
               if os.path.basename(p).lower() not in own)


ONLINE = oldonline.Restorer(DATA, _old_tomls, _old_running, roomsetup.print_log)


# ---------------------------------------------------------------- the fork's own online (F7, forkonline.py)
def _game_exe():
    try:
        return config().get("exe")
    except OSError:
        return None


FORK_ONLINE = forkonline.ForkOnline(_load, _store, game=ROOM_GAME, log=roomsetup.print_log, exe=_game_exe)


def fork_online_route(path, req):
    """/api/forkonline/state | start {mode, join, port, upnp, name, anyway, ask} | leave | who {n, who} | share {n, on} | fetch {n}: each answers with the fork online
    panel's state. Only when the game in Settings is OpenHoD."""
    err, launch, matched, needs = "", None, None, None
    try:
        exe = config().get("exe")
        if path != "/api/forkonline/state" and not forkstamp.is_fork(exe):
            raise RuntimeError("online play needs OpenHoD: the game in Settings is another build")
        if path == "/api/forkonline/start":   # (one start, never saved in the game's file: F7_ONLINE.md §8)
            ch = forkonline.choice(req)
            if ch["mode"] != "off":
                online_chapters_check()   # (no online start while a chapter above 32 is installed)
            with LOCK:
                if game_running():
                    raise RuntimeError("the game is running already: close it first, then start it online from here")
                FORK_ONLINE.remember(ch)   # (never under a running game: its own Online page may have changed them)
                FORK_ONLINE.arm(ch)
                try:
                    launch = launch_game(anyway=req.get("anyway") is True)
                finally:   # (a start waiting for a build keeps the choice: it starts by itself, online, later)
                    if (launch or {}).get("state") != "waiting":
                        FORK_ONLINE.take()
        elif path == "/api/forkonline/leave":
            FORK_ONLINE.leave(int(req.get("n") or 1))
        elif path == "/api/forkonline/who":   # who can join the open Steam room from now on
            FORK_ONLINE.set_who(int(req.get("n") or 1), req.get("who"))
        elif path == "/api/forkonline/share":   # the host's "let players download my files" switch
            FORK_ONLINE.set_share(int(req.get("n") or 1), req.get("on") is True)
        elif path == "/api/forkonline/match":   # refused for its game mods: set them as the host's
            text = FORK_ONLINE.host_mods(int(req.get("n") or 1))
            with LOCK:
                matched = match_host(_need_configured(), text)
        elif path == "/api/forkonline/fetch":   # a player: get the host's files
            FORK_ONLINE.fetch(int(req.get("n") or 1))
        elif path != "/api/forkonline/state":
            raise ValueError("no such request")
    except NeedsEnemies as e:
        if req.get("ask") is True:   # (the page asks what to do about these chapters, as for /api/launch)
            needs = e.chapters
        else:
            err = str(e)
    except (RuntimeError, ValueError, OSError, chapterpack.PackError) as e:
        err = str(e)
    try:
        fork = forkstamp.is_fork(config().get("exe"))
    except OSError:
        fork = False
    if matched is not None:
        matched = {k: v for k, v in matched.items() if k != "changes"}
    return dict(FORK_ONLINE.state(), fork=fork, launch=launch, error=err, **({"needs_enemies": needs} if needs else {}), lobby_base=instances.LOBBY_BASE, matched=matched,
                steam=steamapi.client_status() if os.name == "nt" else None,   # (None: can't be told here)
                router=True)   # (the game can ask the router on every system: PCP and NAT-PMP, on Windows UPnP too)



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
    HoD Tools and the --python package both carry it: tools/make_package.py; a bare copy of the tools may not.)
    Off Windows too: only OpenHoD runs there, whose program is never read for a mod (hodmod.Exe)."""
    if os.name != "nt":
        return ""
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


def number_twins(pk):
    """Two things in the game with one package or chapter number, in words (a save zip of an older app, or a folder copied by hand). Only what
    the start refuses anyway (installed_numbers, saveremap.current_numbers), where it would say that identity.txt can't be written."""
    out, now, told = [], installed_numbers(pk), set()
    by = {identity.parse(p["mod"]["uuid"]): p["title"] for p in pk if p["kind"] in ("mod", "music", "hodmod") and identity.is_uuid((p["mod"] or {}).get("uuid"))}
    for kind, what in (("chapter", "are both chapter %d"), ("package", "both have the package number %d")):
        first = {}
        for u, n in now[kind].items():
            one = first.setdefault(n, u)
            if one != u and (one, u) not in told:
                told.add((one, u))
                out.append("%s and %s %s: take one of the two out" % (by[one], by[u], what % n))
    return out


def check_installed(cfg):
    """Before the game starts: ([problem], [{name, title, stages}] expected in the game) for this tool's packages."""
    problems, expect = [], []
    mk, hd = marketplace(cfg), headers_dir(cfg)
    if not os.path.isdir(mk):   # (no DLC and nothing installed yet: the game makes no such folder by itself)
        return [], []
    from hodlib import scriptenemies
    scriptenemies.refresh_hangs(mk)   # (levels installed before the game knew enemies that hang in the air)
    scriptenemies.refresh_thin_floors(mk)   # (... and before enemies over a thin platform were put where they stand on it)
    for p in packages(cfg):
        if p["kind"] in ("official", "titles"):   # (titles: the Mod Loader's own, put right by titles_sync)
            continue
        bad = "" if chapterpack.header_whole(hd, p["name"]) else "its package header is %s" % (
            "damaged (a full disk can do that)" if os.path.isfile(os.path.join(hd, p["name"] + ".header")) else "missing")
        if p["kind"] in ("music", "hodmod"):   # (no chapter: only its header must be there)
            if bad:
                problems.append("%s (%s): %s; install it again or take it out" % (p["title"], p["name"], bad))
            continue
        why = [bad] if bad else []
        if not p["stages"]:
            why.append("its chapter data can't be read")
        if p["kind"] == "mod" and p["mod"] is None:   # (its rules and the game mods it needs are in there)
            why.append("its description (mod.json) can't be read")
        if why:
            problems.append("%s (%s): %s; install it again or take it out" % (p["title"], p["name"], " and ".join(why)))
        else:
            expect.append({"name": p["name"], "title": p["title"], "stages": [s["stage"] for s in p["stages"]]})
    for d in sorted(os.listdir(mk)):
        full = os.path.join(mk, d)
        if gamepaths.OUR_PACKAGE_RE.match(d) and not titlepack.FOLDER_RE.match(d) and os.path.isdir(full) and \
                not glob.glob(os.path.join(glob.escape(full), "000info", "package*.dat")):
            problems.append("%s is incomplete (no package information): install it again or delete that folder" % d)
    problems += number_twins(packages(cfg))
    try:
        gamepaths.check_listable(cfg["exe"])
        gamepaths.keep_listed(cfg["exe"], mk)   # (right before the start: an update may have rewritten the list)
    except (ValueError, OSError) as e:
        problems.append(str(e))
    return problems, expect


HEADER_TITLES = {"mod": chapterpack.TITLE_PREFIX, "editor": "HoD Editor: ", "music": musicpack.TITLE_PREFIX,
                 "hodmod": modpackage.TITLE_PREFIX}   # (the kinds of package whose header fix_headers makes again)


def bad_headers(cfg):
    """The installed packages of these tools whose header is missing or damaged: [{name, title}]. The page offers to put them right."""
    hd = headers_dir(cfg)
    return [{"name": p["name"], "title": p["title"]} for p in packages(cfg)
            if p["kind"] in HEADER_TITLES and not chapterpack.header_whole(hd, p["name"])]


def _pack_header(p):
    """The header in the file a chapter was installed from (the start of its own then, so that it is the same again), or None."""
    path = (p["mod"] or {}).get("source")
    try:
        with ziputil.SafeZip(path) as z:
            b = z.read("package.header")
        return b if len(b) == chapterpack.HEADER_SIZE else None
    except Exception:  # noqa: BLE001  (gone, damaged in any way: any other header does)
        return None


def fix_headers(cfg):
    """Those headers made again, as an install makes them -> {"fixed": [title], "problems": [text]}."""
    from hodlib import build_package
    out, hd = {"fixed": [], "problems": []}, headers_dir(cfg)
    bad = {b["name"] for b in bad_headers(cfg)}
    if not bad:
        return out
    try:
        try:
            with open(build_package.header_template(hd), "rb") as f:
                template = f.read()
        except (OSError, ValueError):   # (such as "start the game once first", which can't be done with a header missing)
            if not forkstamp.is_fork(gamepaths.game_exe(cfg["exe"]) or cfg["exe"]):
                raise
            template = build_package.own_header()
        os.makedirs(hd, exist_ok=True)
    except (OSError, ValueError) as e:
        out["problems"].append(str(e))
        return out
    for p in packages(cfg):
        if p["name"] in bad:
            try:
                saveio.write_whole(os.path.join(hd, p["name"] + ".header"),
                                   chapterpack.make_header(p["kind"] == "mod" and _pack_header(p) or template, p["name"], HEADER_TITLES[p["kind"]] + p["title"]))
                out["fixed"].append(p["title"])
            except (OSError, chapterpack.PackError) as e:
                out["problems"].append("%s: %s" % (p["title"], e))
    return out


NUMBER_KINDS = ("chapter", "package", "enemy_record")   # (identity.json "numbers" this module keeps, piece C1)


def installed_numbers(pk):
    """{kind: {uuid: number}} of what is installed now (UUID_IDENTITY_DESIGN §4): each chapter the Mod Loader installed
    (the level's uuid: its chapter and package), each music pack and game mod package (its uuid: its package number),
    and each custom enemy of an installed chapter (identity.level_enemy_uuid, as the editor gives it: its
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
                    # (two chapters may hold the same enemy, identity.same_as: the lowest record stands for it, as in OpenHoD)
                    e = identity.level_enemy_uuid(u, o)
                    out["enemy_record"][e] = min(o["index"], out["enemy_record"].get(e, o["index"]))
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
        # (an OpenHoD seatless start, T-recomp-fork-uuid-char-seatless: no seats, so no seat-row move; the rows at
        #  12-15 and the save's seat record stay as the last seated start left them, for the fork's adoption of rows
        #  saved before OHCR (legacy_seats.json, T-1 / F3). The mover would file them away and zero them)
        hooks = [] if getattr(seats, "seatless", False) else [
            charsave.mover(root, at, lambda u: own.get(u) or (cat.owner(u) if cat else None), name,
                           bench_now=bench, bench_out=bench_out), charsave.grant_hook(at)]
        with modstores.StoreLock(root, check_game=not inst):
            return saveremap.remap_all(found, nums, DATA, name,
                                       hooks=hooks + [saveremap.former_numbers_hook(name=name)],
                                       aliases=reg.aliases)
    except saveremap.RemapError as e:
        raise chapterpack.PackError("the game was not started: %s" % e) from None
    except (modstores.StoreError, OSError) as e:   # (StoreBusy too: a game runs, or another install holds the lock)
        raise chapterpack.PackError("the game was not started: your save could not be checked (%s)" % e) from None


def char_order():
    """The player's character select order (the Mod Loader's setting, loader_data/char_order.json): [character uuid]."""
    v = _load("char_order.json", {})
    return forkchars.clean_order(v.get("order"))


def char_order_set(order):
    """Stores the order (uuids, the first of a repeat stands, anything else left out) -> the stored list."""
    order = forkchars.clean_order(order)
    _store("char_order.json", {"order": order})
    return order


OFFICIAL_SELECT = ((1, "Soma Cruz"), (2, "Alucard"), (3, "Jonathan Morris"), (4, "Julius Belmont"), (5, "Richter Belmont"),
                   (6, "Shanoa"), (7, "Charlotte Aulin"), (8, "Yoko Belnades"), (9, "Maria Renard"), (10, "Simon Belmont"),
                   (11, "Getsu Fuma"))   # (the base game's select list in id order; Axe Armor, 16, is never listed)


def char_order_view(order=None):
    """The character order page's data: {"order": the stored order, "fork": whether the chosen game is an OpenHoD
    build (the order applies to it only), "characters": [{"uuid", "name", "official"}]: the base game's characters,
    then the characters of the mods on (hidden ones left out)}. `order` (a list of uuids) is stored first."""
    out = char_order_set(order) if isinstance(order, list) else char_order()
    chars = [{"uuid": identity.official("character", n), "name": name, "official": True} for n, name in OFFICIAL_SELECT]
    cfg = config()
    exe = gamepaths.game_exe(cfg.get("exe")) if cfg.get("exe") else None
    seen = {c["uuid"] for c in chars}
    try:
        for m in HODMODS.active(HODMODS.list(cfg)) if exe else []:
            for c in m["patch"].m.get("characters") or []:
                if isinstance(c, dict) and identity.is_uuid(c.get("uuid")) and not c.get("hidden") and c["uuid"] not in seen:
                    seen.add(c["uuid"])
                    chars.append({"uuid": c["uuid"], "name": c.get("name") or c["uuid"], "official": False})
    except (OSError, KeyError, ValueError, AttributeError):   # (a mod list that can't be read: the base game's characters only)
        pass
    return {"order": out, "fork": bool(exe and forkstamp.is_fork(exe)), "characters": chars}


def write_fork_identity(exe, pk):
    """OpenHoD: <exe folder>\\hodmods\\identity.txt (hodlib/forkidentity.py, OPENHOD_UUID_CONTENT §2.3) in this
    start's numbers, the ones remap_saves puts the save in (item_slots.json with the legacy pins, identity.json's
    chapter and package numbers), so the game's identity registry names the same things. Raises PackError (never a
    start whose registry would name things by another start's numbers). pk: packages(cfg)."""
    from hodlib import forkidentity, itemslots, saveremap
    try:
        cat = identity.Catalog.load(os.path.join(DATA, "identity.json"))
        kept = cat.other.get("numbers") if isinstance(cat.other.get("numbers"), dict) else {}
    except identity.IdentityError:
        cat, kept = None, {}
    now = installed_numbers(pk)
    other = {k: merge_numbers(kept.get(k) if isinstance(kept.get(k), dict) else {}, now[k])
             for k in ("chapter", "package")}
    held = {p.get("package") for p in pk}   # (a kept package number a package with no UUID holds now: not that UUID's)
    other["package"] = {u: n for u, n in other["package"].items() if u in now["package"] or n not in held}
    # (the same for a chapter number: a level taken out must not lend its uuid, and its records, to another chapter)
    held = {s["chapter"] for p in pk for s in p.get("stages") or []}
    other["chapter"] = {u: n for u, n in other["chapter"].items() if u in now["chapter"] or n not in held}
    try:
        nums = saveremap.current_numbers(itemslots.load_registry(HODMODS.slots_path), other)
        decls = getattr(HODMODS, "start_item_decls", None) or {}
        here = {i["uuid"]: i["id"] for i in decls.get("items") or []}
        on = getattr(HODMODS, "start_on", None) or ()   # (a pin is an item of its mod: Nathan's Tackle in format 1)
        pins = [itemslots.pin_uuid(m, kind, i) for kind, by in itemslots.PINS.items() for i, m in by.items() if m in on]
        forkidentity.write(exe, nums, cat.name if cat else None, declared=here, only=[*here, *pins])
    except (saveremap.RemapError, OSError) as e:
        raise chapterpack.PackError("the game was not started: hodmods\\identity.txt could not be written (%s)"
                                    % e) from None
    try:   # (items.json: the items' slot/shot/motion declarations and the character layouts, OPENHOD_MOVE_SLOTS §4-§5)
        forkidentity.write_items(exe, getattr(HODMODS, "start_item_decls", None))
    except OSError as e:
        raise chapterpack.PackError("the game was not started: hodmods\\items.json could not be written (%s)"
                                    % e) from None
    try:   # (characters.json: the player's order for the character select list, forkchars.write_order)
        forkchars.write_order(exe, char_order())
    except OSError as e:
        raise chapterpack.PackError("the game was not started: hodmods\\characters.json could not be written (%s)"
                                    % e) from None


def start_numbers(pk):
    """This start's numbering as remap_saves gives it to a save (saveremap.current_numbers). Raises RemapError."""
    from hodlib import itemslots, saveremap
    try:
        cat = identity.Catalog.load(os.path.join(DATA, "identity.json"))
        kept = cat.other.get("numbers") if isinstance(cat.other.get("numbers"), dict) else {}
    except identity.IdentityError:
        kept = {}
    now = installed_numbers(pk)
    other = {k: merge_numbers(kept.get(k) if isinstance(kept.get(k), dict) else {}, now[k]) for k in NUMBER_KINDS}
    return saveremap.current_numbers(itemslots.load_registry(HODMODS.slots_path), other)


def convert_stock_saves(cfg, exe, root=None, pk=None):
    """OpenHoD: a save still in the stock format with a number record (numbers.json: the save as the proxy route left it)
    is converted before the game reads it (saveconvert.to_openhod, OPENHOD_UUID_CONTENT 4.6) -> [note]. The game never
    reads numbers.json: it takes a stock save's mod items at this start's numbers, and an item whose number is another
    one now (a mod that moved to format 2) would be gone from the save (B-loader-openhod-first-start-items). After
    write_fork_identity: the converter reads identity.txt. The original stays beside the save as a .bak file. Raises
    PackError when a save can't be converted (nothing written then). root: as remap_saves. pk: packages(cfg), for the call
    before remap_saves: the save's own record then stands for every number it names, before this start's numbers could move or
    clear anything (a number of the record that another mod's item has now); the call after it is for a save that got its
    first record from remap_saves."""
    from hodlib import forkidentity, modstores, saveremap
    inst, content = bool(root), root or cfg.get("content_root") or ""
    todo = [s for s in saves(dict(cfg, content_root=content)) if saveremap.is_profile(s["xuid"]) and
            os.path.isfile(saveconvert.numbers_path(content, s["xuid"]))]
    if not todo:
        return []
    notes, s = [], todo[0]
    try:
        try:
            now = start_numbers(pk) if pk is not None else None
        except saveremap.RemapError:   # (numbers of this start that clash: the save's own record alone)
            now = None
        with modstores.StoreLock(content, check_game=not inst):
            for s in todo:
                if os.path.getsize(s["path"]) != saveconvert.STOCK_SIZE:   # (OpenHoD took it over without the tools)
                    notes += ["your save: " + t[len(saveconvert.WARNING):] for t in
                              saveconvert.finish_taken_over(s["path"], content, s["xuid"], forkidentity.path_for(exe))]
                    continue
                if pk is not None:   # (a record that can't be read: remap_saves sets it aside, and the next call converts)
                    try:
                        saveremap.load_snapshot(saveconvert.numbers_path(content, s["xuid"]))
                    except saveremap.RemapError:
                        continue
                report = saveconvert.to_openhod(s["path"], content, s["xuid"], forkidentity.path_for(exe), now=now)
                notes += ["your save: " + t[len(saveconvert.WARNING):] for t in report if t.startswith(saveconvert.WARNING)]
                if os.path.getsize(s["path"]) != saveconvert.STOCK_SIZE:
                    notes.append("your save was converted for OpenHoD (its mod items and chapter records are kept by "
                                 "identity now; the original is kept beside it as a .bak file)")
    except modstores.StoreError as e:
        raise chapterpack.PackError("the game was not started: your save could not be converted for OpenHoD (%s)" % e) from None
    except (saveconvert.ConvertError, OSError, ValueError, struct.error) as e:
        try:   # (a save that was written before something else failed is not "as it was")
            same = ". Your save is as it was" if os.path.getsize(s["path"]) == saveconvert.STOCK_SIZE else ""
        except OSError:
            same = ""
        raise chapterpack.PackError("the game was not started: your save could not be converted for OpenHoD (%s)%s" % (saveio.plain(e), same)) from None
    return notes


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
                        "%s could not be updated (%s): this older PC build would delete the change when the game "
                        "starts" % (gamepaths.dlc_list_path(cfg["exe"]), e))


def _runs(fid, cfg):
    """Whether the chosen game runs feature `fid`: an OpenHoD build with its own mod host by its stamp
    (hodmods.Mods.runs_feature), any other game by this tools' HoD proxy (HODMODS.hub_ready)."""
    if cfg is not None and hodmods.Mods.fork_serves_files(cfg):
        return hodmods.Mods.fork_has(cfg, fid)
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
    if hodmods.Mods.fork_runs_behaviour(cfg):   # (an OpenHoD build that runs the behaviour engine and the hub features its
        # stamp lists in its own source, phase F5: no proxy is placed, no keep file asks for one; anything else is off)
        off = [f for f in feats if not hodmods.Mods.fork_has(cfg, f)]
        if set(off) & set(wanted):
            raise chapterpack.PackError("the game was not started: an installed chapter needs %s, which this OpenHoD "
                                        "build doesn't run" % ", ".join(chapterpack.NEEDABLE_HODMODS.get(f, f)
                                                                        for f in off if f in wanted))
        why.update((f, "this OpenHoD build doesn't run it") for f in off)
        for f in list(hodmod.FEATURES) + list(RETIRED_KEEPS):   # (an earlier start's markers: never a proxy here)
            try:
                if os.path.exists(os.path.join(hm, f + ".keep")):
                    os.remove(os.path.join(hm, f + ".keep"))
            except OSError:
                pass
        return {k: v for k, v in feats.items() if k not in off}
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
        err += enemyproxy.fork_note(gamepaths.game_exe(cfg["exe"]))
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
        rows = kinds.header_rows(patch.m["mod2"]) if patch is not None and patch.m.get("mod2") else []
        if rows:   # (a format 2 mod's "slot_names")
            if not ready(kinds.HEADERS_FEATURE):
                rows, lost = kinds.old_headers(rows)
                if lost:
                    notes.append("%s: its equipment list headers %s are not shown: this OpenHoD build shows only short ones in "
                                 "plain letters for the RB and Enchanted slots (update OpenHoD)" % (
                                     m["title"], ", ".join('"%s"' % t for t in lost)))
            if rows:
                k = dict(k or {}, menu_labels=list((k or {}).get("menu_labels") or []) + rows)
        if m.get("slot_icons"):   # (a format 2 mod's pictures, drawn for this start: HODMODS.add_slot_icons)
            k = dict(k or {}, menu_icons=list((k or {}).get("menu_icons") or []) + m["slot_icons"])
        if k and any(isinstance(c, str) for key in ("menu_icons", "menu_labels") for r in k.get(key) or []
                     for c in r["characters"]) and not ready(kinds.UUID_ROWS):   # (OpenHoD characters by UUID: an older
            k, gone = kinds.without_uuid_rows(k)                                 # build refuses the whole file over one)
            notes.append("%s: its menu icon and equipment list header rows for its own characters are left out (%d): this "
                         "OpenHoD build can't read them (update OpenHoD)" % (m["title"], gone))
        if k and kinds.frame_refs(k.get("menu_icons")):   # (frames a recipe's values name: this start's numbers, A9)
            try:
                k = dict(k, menu_icons=kinds.resolve_frames(
                    k["menu_icons"], ((m.get("check") or {}).get("plan") or {}).get("feature_values"), m["title"]))
            except kinds.KindsError as e:
                raise chapterpack.PackError("the game was not started: %s" % e) from None
        if k:
            mods.append((m["id"], getattr(patch, "uuid", None) or m.get("uuid"), m["title"], k))
    for gone in kinds.drop_numbered_icons(mods):   # (a format 1 mod's picture for the same character of the game)
        notes.append("%s: its picture in character %d's %s slot is not shown: a format 2 mod has one for it" % gone)
    for gone in kinds.drop_numbered_icons(mods, "menu_labels"):
        notes.append("%s: its equipment list header for character %d's %s slot is not shown: a format 2 mod has one for it" % gone)
    for gone in kinds.last_headers(mods):
        notes.append("%s: its equipment list header \"%s\" is not shown: a mod below it has one for the same slot" % gone)
    if mods:
        feats["kinds"] = hodmod.KINDS_VAR
    return {"mods": mods, "feats": feats, "notes": notes, "text_keys": _text_key_mods(act)}


def _text_key_mods(act):
    """[(mod uuid, its text_keys block)] of the mods of act whose text an OpenHoD build looks up by name (plan
    "fork_text_keys"): what textkeys.assign numbers at the start."""
    return [(getattr(m.get("patch"), "m", {}).get("uuid"), getattr(m.get("patch"), "m", {}).get("text_keys"))
            for m in act if ((m.get("check") or {}).get("plan") or {}).get("fork_text_keys")]


def _prompt_key_ids(mods, tk_mods):
    """mods (_kinds_plan's) with each gimmick tag whose prompt_text is a text key (a format 2 mod's own prompt text,
    kinds.parse_levels), and each equipment list header with one (kinds.header_rows), given that key's id on this start: the row textkeys.assign gives it from the pins the start
    then saves (start_setup), so kinds/gimmick_tags.txt and kinds/text_keys.txt agree. Raises KindsError."""
    if not any(isinstance(t["prompt_text"], str) for _i, _u, _t, k in mods for t in k.get("gimmick_tags") or []) and \
            not any("key" in r for _i, _u, _t, k in mods for r in k.get("menu_labels") or []):
        return mods
    from hodlib import textkeys
    try:
        rows = textkeys.assign([(u, k) for u, k in tk_mods if k], textkeys.load_pins(DATA))[0]
    except (ValueError, OSError) as e:
        raise kinds.KindsError("text keys: %s" % e) from None
    at = {(u, key): n for n, (u, key, _t) in rows.items()}
    out = []
    for mid, u, title, k in mods:
        tags = []
        for t in k.get("gimmick_tags") or []:
            if isinstance(t["prompt_text"], str):
                n = at.get((str(u).lower(), t["prompt_text"]))
                if n is None:
                    raise kinds.KindsError("%s: gimmick tag %s %s: its prompt text %s is not among this start's text keys" % (
                        title, t["gimmick"], t["tag"], t["prompt_text"]))
                t = dict(t, prompt_text=textkeys.text_id(n))
            tags.append(t)
        heads = []
        for r in k.get("menu_labels") or []:
            if "key" in r:
                n = at.get((str(u).lower(), r["key"]))
                if n is None:
                    raise kinds.KindsError("%s: its equipment list header %s is not among this start's text keys" % (title, r["key"]))
                r = dict(r, id=textkeys.text_id(n))
            heads.append(r)
        out.append((mid, u, title, dict(k, **{x: v for x, v in (("gimmick_tags", tags), ("menu_labels", heads)) if x in k})))
    return out


WIDE_MAPS_ID = "wide-maps"   # (the proxy's hub row for levels over 409 cells online: Enhanced Level Editor Features)


def _grab_switches(plan, pkgs, ready):
    """The authors' "Can be grabbed" switches of the installed chapters, into plan's "texts", "summary", "feats" and
    "notes": the placements' rows (a chapter's manifest or the editor's level) and the enemy types' by UUID. They need no
    game mod, so a start with no kinds mod has them too (B-tools-grab-switches-need-mod). OpenHoD only, a build whose
    stamp lists "enemy-grab"; elsewhere nothing grabs: a note, nothing refused."""
    from hodlib import scriptenemies
    grab_rows, grab_types = {}, []   # (placement rows by stage, type rows [(uuid, yes|no)])
    for p in pkgs:
        if p["kind"] in ("official", "music", "hodmod", "titles"):
            continue
        info = _chapter_info(p)
        grows = enemygrab.clean_rows(info.get("enemy_grab")) or (enemygrab.project_rows(info) if p["kind"] == "editor" else [])
        grows = scriptenemies.lifted_rows(p.get("folder"), grows)   # (where the installed files have them)
        for s in p.get("stages") or [] if grows else []:
            grab_rows[s["stage"]] = grows
        if p.get("folder"):
            grab_types += [t for t in enemygrab.type_rows(p["folder"]) if t[0] not in {u for u, _v in grab_types}]
    eg = enemygrab.text(grab_types, grab_rows)
    if eg and ready(enemygrab.HUB_ID):
        plan["texts"][enemygrab.FILE] = eg
        plan["feats"][enemygrab.HUB_ID] = hodmod.HUB_VAR
        plan["summary"].append("enemy_grab.txt: %d rows" % (eg.count("\n") - 1))
    elif eg:
        plan.setdefault("notes", []).append(
            "Enemy grab switches (Can be grabbed) left out: only an OpenHoD build with enemy grab runs them")


def _next_chapters(plan, pkgs, ready):
    """The installed chapters that lead into another (hodlib/nextchapter.py), into plan's "texts" and "summary". It needs no game mod.
    A game without it, or a next chapter that isn't installed, is a note: the level plays all the same, and the menus open after it."""
    rows, again, played, titles, here, missing = {}, set(), {}, [], {identity.official("chapter", n) for n in nextchapter.OFFICIAL}, []
    levels = [p for p in pkgs if p["kind"] not in ("official", "music", "hodmod", "titles")]
    for p in levels:   # (not the editor's Play copy: the game has no number for its uuid, installed_numbers)
        u = _chapter_info(p).get("uuid")
        if p["kind"] == "mod" and identity.is_uuid(u):
            here.add(identity.parse(u))
    for p in levels:
        info = _chapter_info(p)
        if p["kind"] == "editor" and nextchapter.SCRIPT_RE.search(str(info.get("level_script") or "")):
            played.update({s["stage"]: info.get("uuid") for s in p.get("stages") or []})
        follows = nextchapter.of(info)
        if not follows:
            continue
        titles.append(p.get("title") or p["name"])
        stages, own = [s["stage"] for s in p.get("stages") or []], _chapter_info(p).get("uuid")
        rows.update({s: follows["uuid"] for s in stages})
        if identity.is_uuid(own) and identity.parse(own) == follows["uuid"]:
            again.update(stages)
        elif follows["uuid"] not in here:
            missing.append("%s leads into %s, which isn't installed: the menus open after it" % (
                titles[-1], follows["name"] or "a chapter with the UUID " + follows["uuid"]))
    text = nextchapter.text(rows, again, played)
    if not text:
        return
    if not ready(nextchapter.FEATURE):
        if titles:
            plan.setdefault("notes", []).append("%s lead%s into another chapter, which this game can't do: the menus open after %s. "
                                            "A newer OpenHoD does it" % (", ".join(titles), "" if len(titles) > 1 else "s",
                                                                         "them" if len(titles) > 1 else "it"))
        return
    plan["texts"][nextchapter.FILE] = text
    if rows:
        plan["summary"].append("%s: %d stages lead into another chapter" % (nextchapter.FILE, len(rows)))
    plan.setdefault("notes", []).extend(missing)


def _skeletons(plan, pkgs, ready, lenient=""):
    """The installed chapters whose stage goes on when every player is a skeleton (hodlib/skeletons.py), into plan's "texts" and
    "summary". It needs no game mod. Raises PackError on a game without it: the stage would end there at once, against what the
    level is made for. lenient (as _kinds_tables): a note instead, "play" for the level editor's Play copy alone."""
    titles, stages, scratch = [], [], True   # (scratch: only the Play copy asks for it)
    for p in pkgs:
        if p["kind"] in ("official", "music", "hodmod", "titles") or not skeletons.on(_chapter_info(p)):
            continue
        titles.append(p.get("title") or p["name"])
        stages += [s["stage"] for s in p.get("stages") or []]
        scratch = scratch and p["kind"] == "editor" and _chapter_info(p).get("id") == chapterpack.EDITOR_TEST_ID
    text = skeletons.text(stages)
    if not text:
        return
    if ready(skeletons.FEATURE):
        plan["texts"][skeletons.FILE] = text
        plan["summary"].append("%s: %d stages go on when every player is a skeleton" % (skeletons.FILE, text.count("\n") - 1))
        return
    why = "%s go%s on when every player is a skeleton, which this game can't do: the level%s a newer OpenHoD" % (
        ", ".join(titles), "" if len(titles) > 1 else "es", "s need" if len(titles) > 1 else " needs")
    if lenient != "all" and not (lenient == "play" and scratch):
        raise chapterpack.PackError("the game was not started: %s. Update OpenHoD, or take the level%s out" % (
            why, "s" if len(titles) > 1 else ""))
    plan.setdefault("notes", []).append(why + "; the stage ends there")


def _things(plan, pkgs, ready, lenient=""):
    """Refuses a start of a game that knows no things (hodlib/things.py) with a level installed that has some or lets players pick
    them up: a barrel would be an enemy there. As _skeletons otherwise; the levels' scripts come later (_level_scripts)."""
    titles, scratch = [], True
    for p in pkgs:
        if p["kind"] in ("official", "music", "hodmod", "titles") or not (things.on(_chapter_info(p)) or things.in_package(p.get("folder") or "")):
            continue
        titles.append(p.get("title") or p["name"])
        scratch = scratch and p["kind"] == "editor" and _chapter_info(p).get("id") == chapterpack.EDITOR_TEST_ID
    if not titles or ready(things.FEATURE):
        return
    many = len(titles) > 1
    why = "%s ha%s things to pick up, throw or break, which this game doesn't know: the level%s a newer OpenHoD" % (
        ", ".join(titles), "ve" if many else "s", "s need" if many else " needs")
    if lenient != "all" and not (lenient == "play" and scratch):
        raise chapterpack.PackError("the game was not started: %s. Update OpenHoD, or take the level%s out" % (why, "s" if many else ""))
    plan.setdefault("notes", []).append(why + "; there they are enemies")


def _kinds_tables(cfg, plan, pkgs, ready, lenient=""):
    """The kind files of this start from _kinds_plan's mods and the installed chapters' shape tables -> plan updated
    with "texts" ({file: text}, {} with no kinds), "summary" (lines) and "feats" (+ the hub rows gimmick-tags /
    menu-icons when their table has rows). ready(feature id): the tools' HoD proxy runs it. Raises PackError: the proxy
    can't run kinds ("update the HoD proxy"), a conflict between two mods, a chapter's shape no mod defines. lenient: whose
    shapes no mod defines are left out with a note instead: "play" the level editor's Play copy's, "all" every chapter's
    (a start that takes what they miss as a note only)."""
    plan["texts"], plan["summary"] = {}, []
    if not plan["mods"]:
        _grab_switches(plan, pkgs, ready)   # (the three kind files that need no game mod)
        _skeletons(plan, pkgs, ready, lenient)
        _next_chapters(plan, pkgs, ready)
        _things(plan, pkgs, ready, lenient)
        return plan
    titles = ", ".join(t for _i, _u, t, _k in plan["mods"])
    if not ready("kinds"):
        raise chapterpack.PackError("the game was not started: %s use%s engine kinds (collision shapes, mirror tags, "
                                    "menu icons), which this tools' HoD proxy (dxgi.dll) can't run: update the HoD "
                                    "proxy" % (titles, "s" if len(plan["mods"]) == 1 else ""))
    from hodlib import scriptenemies, toolcaps
    caps = toolcaps.limits(cfg.get("exe"))   # (what this game's tables hold; None: no cap)
    text_ok = kinds.base_text_ok(game_data_dir(cfg))
    try:
        for _mid, _u, title, k in plan["mods"]:
            for t in k.get("gimmick_tags") or []:
                if isinstance(t["prompt_text"], int) and t["prompt_text"] and text_ok is not None and \
                        not text_ok(t["prompt_text"]):   # (a text key's, a str here: _prompt_key_ids)
                    raise kinds.KindsError("%s: gimmick tag %s %s: prompt_text 0x%08X is not in the game's text" % (
                        title, t["gimmick"], t["tag"], t["prompt_text"]))
        merged = kinds.merge(_prompt_key_ids(plan["mods"], plan.get("text_keys") or []))
        chapters, boss_rows, path_data, path_title, path_first = [], {}, {}, {}, []
        room_rows, stage_title = {}, {}   # (boss rooms by stage; each stage's level name, for the notes)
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
                # (an editor install with renumbered rooms: collision_shapes holds the editor's room numbers)
                shapes = info.get("collision_shapes")
                if p["kind"] == "editor" and "collision_shapes_game" in info:
                    shapes = info["collision_shapes_game"]
                elif p["kind"] == "editor" and p.get("folder") and info.get("hit32"):   # (installed before that key)
                    from hodlib import build_package
                    made = build_package.installed_shape_table(p["folder"], info)
                    shapes = shapes if made is None else made
                table = kinds.check_stage_table(shapes, "%s's collision_shapes" % title,
                                                kinds.MAX_STAGE_SHAPES_TABLES)   # (the game's own cap: stages_over below)
                cells = kinds.check_cell_table(info.get("collision_cells"), "%s's collision_cells" % title)   # (OpenHoD's per-cell shapes)
            except kinds.KindsError as e:
                raise kinds.KindsError("%s (install the chapter again)" % e) from None
            scratch = p["kind"] == "editor" and _chapter_info(p).get("id") == chapterpack.EDITOR_TEST_ID
            if lenient == "all" or (lenient == "play" and scratch):
                lost = [e for e in table or [] if (e["mod"], e["shape"]) not in merged["shapes"]]
                gone = [c for c in (cells or {}).get("cells") or [] if (c[2], c[3]) not in merged["shapes"]]
                if lost:
                    table = [e for e in table if e not in lost]
                if gone:
                    cells = dict(cells, cells=[c for c in cells["cells"] if c not in gone]) if len(gone) < len(cells["cells"]) else None
                if lost or gone:
                    plan.setdefault("notes", []).append(
                        "%s: its collision shapes from a game mod that is not on are left out this start" % title)
            chapters.append({"title": title, "stages": [s["stage"] for s in p.get("stages") or []], "table": table,
                             "cells": cells,
                             "needs": info.get("needs_hodmods") if isinstance(info.get("needs_hodmods"), list) else []})
            stage_title.update({s: title for s in chapters[-1]["stages"]})
            # (boss rules: a chapter's manifest rows, or the editor's level's placement flags)
            rows = bossrules.clean_rows(info.get("boss_rules")) or (bossrules.project_rows(info) if p["kind"] == "editor" else [])
            at = lambda v, layer=None, folder=p.get("folder"): scriptenemies.lifted_rows(folder, v, layer)   # noqa: E731  (placements where the installed files have them)
            rows = at(rows)
            for s in chapters[-1]["stages"] if rows else []:
                boss_rows[s] = rows
            # (boss rooms: the manifest's, or the editor install's: game room ids; an empty boss_rooms_game means none of
            #  the level's boss rooms has a game id, and its boss_rooms are then the editor's own numbers)
            rooms = bossrooms.clean_entries(info["boss_rooms_game"] if p["kind"] == "editor" and "boss_rooms_game" in info
                                            else info.get("boss_rooms"))
            rooms = [dict(e, bind=at(e["bind"], {"n": "normal", "h": "hard"}.get(e.get("diff")))) for e in rooms]
            for s in chapters[-1]["stages"] if rooms else []:
                room_rows[s] = rooms
            # (patrol paths: a chapter's manifest data, or the editor's level's paths)
            pdata = enemypaths.clean_data(info.get("enemy_paths")) or (
                enemypaths.project_data(info) if p["kind"] == "editor" else None)
            pdata = pdata and dict(pdata, links=at(pdata["links"]))
            play = p["kind"] == "editor" and p.get("folder") and (
                info.get("id") or (_load_abs(os.path.join(p["folder"], "editor_project.json")) or {}).get("id")
            ) == chapterpack.EDITOR_TEST_ID   # (the editor's Play copy: its paths go in first)
            for s in chapters[-1]["stages"] if pdata else []:
                if s not in official:
                    path_data[s], path_title[s] = pdata, title
                    if play:
                        path_first.append(s)
        tables = kinds.stage_tables(chapters, merged)
        big = kinds.stages_over(tables)
        if big and not ready(kinds.STAGE_SHAPES_FEATURE):   # (OpenHoD's only: the proxy's table slots are one byte)
            raise kinds.KindsError("%s hold%s more than %d different collision shapes (%s), which only an OpenHoD build "
                                   "can play: play them on OpenHoD, or use fewer shapes there" % (
                                       "stage " + big[0][0] if len(big) == 1 else "%d stages" % len(big),
                                       "s" if len(big) == 1 else "", kinds.MAX_STAGE_SHAPES,
                                       ", ".join("%s: %d" % b for b in big[:4])))
        big = kinds.stages_over(tables, caps["stage_shapes"])
        if big:
            raise kinds.KindsError("%s more than the %d different collision shapes this OpenHoD build holds in one stage "
                                   "(%s): update OpenHoD, or use fewer shapes there" % (
                                       "stage " + big[0][0] + " has" if len(big) == 1 else "%d stages have" % len(big),
                                       caps["stage_shapes"], ", ".join("%s: %d" % b for b in big[:4])))
        percell = kinds.stages_with_cells(tables)
        if percell and not ready(kinds.CELL_SHAPES_FEATURE):   # (OpenHoD's only: kinds 5, more than 16 shapes in a room)
            raise kinds.KindsError("%s more than %d different collision shapes in one room (%s), which only an OpenHoD "
                                   "build can play: play them on OpenHoD, or use fewer shapes in those rooms" % (
                                       "stage " + percell[0] + " has" if len(percell) == 1 else
                                       "%d stages have" % len(percell), len(kinds.ALLOC_CODES),
                                       ", ".join(percell[:4])))
        wet = kinds.water_hazard_shapes(merged, tables)
        if wet and not ready(kinds.WATER_HAZARD_FEATURE):   # (OpenHoD's only: the proxy and older builds can't hurt in water)
            raise kinds.KindsError("the chapters use water + hazard collision shapes (%s), which only an OpenHoD build "
                                   "that runs them can play (on this game water never hurts): play them on OpenHoD, or "
                                   "take the chapter out" % ", ".join(wet))
        if toolcaps.over(len(merged["gimmick_tags"]), caps["mirror_tags"]):   # (the game would refuse the whole file)
            gone = merged["gimmick_tags"][caps["mirror_tags"]:]
            merged = dict(merged, gimmick_tags=merged["gimmick_tags"][:caps["mirror_tags"]])
            plan.setdefault("notes", []).append(
                "Warp mirror tags left out this start (the game runs %d in all game mods together): %s; those mirrors are "
                "plain ones" % (caps["mirror_tags"], ", ".join(t["tag"] for t in gone[:20]) + (", ..." if len(gone) > 20 else "")))
        plan["texts"] = kinds.files_text(merged, tables, caps["file_shapes"])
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
    br_dropped = {}
    # (a Stage boss with his camera intro off: OpenHoD's only, "bossnopan"; elsewhere the camera still visits him)
    br_intro = ready(bossrules.INTRO_FEATURE)
    br = bossrules.text(boss_rows, boss=ready("boss"), dropped=br_dropped, caps=caps, intro=br_intro)
    if br_dropped:
        plan.setdefault("notes", []).append(
            "Boss rules left out this start (the game runs %d in all installed chapters together, and switch groups up to "
            "%d): %s; those boss tags, must-be-beaten marks and switch groups do nothing. Uninstall chapters you don't "
            "play to make room" % (
                caps["boss_rows"], caps["gate_id"], "; ".join("%s: %d" % (stage_title.get(s, s), n) for s, n in sorted(br_dropped.items()))))
    if br and not br_intro and bossrules.intro_off(boss_rows):
        plan["summary"].append("boss_rules.txt: %d Stage bosses have their camera intro off, which this game can't do (an "
                               "OpenHoD build with %s can): the camera still visits them at the stage start" % (
                                   bossrules.intro_off(boss_rows), bossrules.INTRO_FEATURE))
    if br != bossrules.text(boss_rows, caps=caps, intro=br_intro):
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
    # (boss rooms: OpenHoD only, a build whose stamp lists "boss-rooms"; elsewhere the placed doors stay shut)
    bm_dropped = {}
    bm = bossrooms.text(room_rows, dropped=bm_dropped, caps=caps, hold=ready(bossrooms.HOLD_FEATURE))
    if bm:
        if bm_dropped and ready(bossrooms.HUB_ID):
            plan.setdefault("notes", []).append(
                "Boss rooms left out this start (the game runs %d rooms, %d doors and %d enemies in them in all installed "
                "chapters together): %s; doors placed there stay shut. Uninstall chapters you don't play to make room" % (
                    caps["boss_rooms"], caps["boss_room_doors"], caps["boss_room_enemies"],
                    bossrooms.left_out(bm_dropped, stage_title)))
        if ready(bossrooms.HUB_ID):
            plan["texts"][bossrooms.FILE] = bm
            plan["feats"][bossrooms.HUB_ID] = hodmod.HUB_VAR
            plan["summary"].append("boss_rooms.txt: %d rows" % (bm.count("\n") - 1))
        else:
            plan.setdefault("notes", []).append(
                "Boss rooms left out: only an OpenHoD build with boss rooms runs them, so their doors stay shut in this "
                "game and the levels with them may not be finishable")
    _grab_switches(plan, pkgs, ready)
    _skeletons(plan, pkgs, ready, lenient)
    _next_chapters(plan, pkgs, ready)
    _things(plan, pkgs, ready, lenient)
    # (patrol paths of placed enemies: the proxy's enemy-paths row, hodlib/enemypaths.py, ENEMY_PATROL_PATHS.md)
    ep_dropped, ep_unmoved = [], {}
    ep = enemypaths.text(path_data, first=path_first, dropped=ep_dropped, caps=caps, moves=enemypaths.known(cfg.get("exe")), unmoved=ep_unmoved)
    if ep_unmoved:   # (made for a build that moves more enemies: these stand as the game places them)
        plan.setdefault("notes", []).append(
            "This game can't move some enemies along their patrol paths, so they stand where the level puts them (a newer "
            "OpenHoD moves them): " + ", ".join("%s in %s" % (", ".join(enemypaths.title(c) for c in ep_unmoved[s]), path_title[s])
                                                for s in sorted(ep_unmoved, key=lambda s: path_title[s])))
    if ep_dropped:   # (the proxy's tables are full: those chapters' enemies stand as the game places them)
        plan.setdefault("notes", []).append(
            "Patrol paths left out this start (more than %d paths or %d enemies on paths in all installed chapters, or "
            "more than %d points on a path): the enemies of %s stand as the game places them; uninstall chapters you "
            "don't play to make room" % (
                caps["all_paths"], caps["all_path_links"], caps["path_points"], ", ".join(sorted({path_title[s] for s in ep_dropped}))))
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


def cant_run(mods):
    """{id: why} of the game mods that are on but can't run in the chosen game. mods: HODMODS.list."""
    return {m["id"]: m.get("reason") or "it does not fit this game" for m in mods
            if m.get("enabled") and m.get("status") == "incompatible"}


def needs_text(need, builtin, mods=()):
    """Why the game was not started, from chapter_needs()'s unmet needs. mods: the Mod Loader's list (HODMODS.list): a
    needed mod that is on but can't run in the chosen game says why, not "turn it on"."""
    cant = cant_run(mods)
    own = {m["id"]: m for m in mods if m.get("built_in")}   # (part of OpenHoD: nothing to turn on, only a build too old)
    return "; ".join(
        ("%s need%s parts of OpenHoD that this build can't run (%s): update OpenHoD" % (
            ", ".join(t), "" if len(t) > 1 else "s", own[h].get("reason") or "it is too old for them"))
        if h in own else
        ("%s need%s the game mod %s, which is on but can't run in this game (%s): choose a game it runs in (Settings), or "
         "take %s out" % (", ".join(t), "" if len(t) > 1 else "s", chapterpack.needable(h, builtin), cant[h],
                          "them" if len(t) > 1 else "it"))
        if h in cant and chapterpack.needable(h, builtin) else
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


def _level_text(make):
    """make()'s kind file text of the installed levels; what the fork would refuse (ValueError) refuses the start."""
    try:
        return make()
    except ValueError as e:
        raise chapterpack.PackError("the game was not started: %s" % e) from None


def _stage_time_text(cfg, act):
    """kinds\\stage_time.txt of a start with the mods `act`: an OpenHoD build's stage start sets the chapters' own time
    limits from it (no watcher, hodlib/stagetime.py fork_text); "" for no file."""
    if not any(m["check"]["plan"].get("fork_stage_time") for m in act):
        return ""
    return _level_text(lambda: stagetime.fork_text(stagetime.limits_from_content(marketplace(cfg))))


def _survival_arena_text(cfg, act):
    """(kinds\\survival_arena.txt of a start with the mods `act`, its summary line): an OpenHoD build's stage start plays
    the Survival arena named in it (no watcher, hodlib/survivalarena.py fork_text); "" for no file, the line None when no
    mod asks for an arena."""
    if not any(m["check"]["plan"].get("fork_survival_arena") for m in act):
        return "", None

    def make():
        stage, msg = survivalarena.pick(survivalarena.arenas_from_content(marketplace(cfg)), survivalarena.chosen(DATA))
        return survivalarena.fork_text(stage), msg
    return _level_text(make)


def _survival_hand_over(cfg):
    """kinds\\survival_arena.txt's text for a game whose Survival has the chapter's choice in its own menus: what the Survival arena mod
    played there until now, once (survivalarena.settle); "" for no file. Called at every start, for any game."""
    from hodlib import kinds
    taken = survivalarena.settle(DATA, os.path.join(HODMODS.feature_root(), kinds.FOLDER, survivalarena.FORK_FILE))
    if taken or not hodmod.fork_survival_chapters(cfg.get("exe")) or \
            not (HODMODS.saved().get(survivalarena.MOD_ID) or {}).get("enabled"):   # (as it was left: the mod is in no list there)
        return ""
    try:
        return survivalarena.fork_text(survivalarena.pick(survivalarena.arenas_from_content(marketplace(cfg)), survivalarena.chosen(DATA))[0])
    except ValueError:   # (a stage name the game wouldn't take: its own stage is the first choice)
        return ""


def _music_zones_text(cfg, notes=None):
    """kinds\\music_zones.txt: an OpenHoD build with "music-zones" checks the zones in its own stage update from it
    (LEVEL_EDITOR_FORK_SOURCE.md §2e); "" for no file, None for a game without the feature (the Lua script switches)."""
    from hodlib import musiczones, toolcaps
    if not _fork_music_zones(cfg.get("exe")):
        if notes is not None:   # (the Lua script runs them all, each tested every frame: nothing is cut, so say it)
            most = musiczones.max_zones(cfg.get("exe"))
            over = {s: len(z) for s, z in musiczones.zones_from_content(marketplace(cfg), cfg.get("exe")).items()
                    if toolcaps.over(len(z), most)}
            if over:
                notes.append("More music zones in a level than %s is made for (%d): %s; they all run, which can slow the game" % (
                    toolcaps.game_name(cfg.get("exe")), most, ", ".join("%s has %d" % d for d in sorted(over.items()))))
        return None
    dropped, most = {}, musiczones.max_zones(cfg.get("exe"))
    text = _level_text(lambda: musiczones.fork_text(musiczones.within(musiczones.zones_from_content(marketplace(cfg), cfg.get("exe")),
                                                                      musiczones.max_px(cfg.get("exe"))), dropped, most))
    if dropped and notes is not None:
        notes.append("Music zones left out this start (the game runs %d in a level): %s; the music doesn't change there" % (
            most, ", ".join("%s has %d" % d for d in sorted(dropped.items()))))
    return text


def level_start_data(cfg, act):
    """What a start with the mods `act` (start_setup's "act") gives the game from the installed levels and the game reads
    only once, as {name: text}: the kind files (time limits, boss rooms, music zones, collision shapes...), the music
    zones' Lua data, the level scripts and each level package's stage definition and texts (OPENHOD_DIRECT_PLAY_RE.md
    §2.4: its chapter, music and names). Writes nothing, so the game may be running: the level editor's Play compares it
    with the running start's and starts the game again when it differs (B-le-replay-kinds-stale). Raises PackError where
    start_setup would."""
    def ready(f):
        return _runs(f, cfg)
    pkgs = packages(cfg)
    kd = _kinds_tables(cfg, _kinds_plan(act, HODMODS.features(act), ready), pkgs, ready)
    from hodlib import musiczones
    zones = _music_zones_text(cfg)
    out = dict(kd["texts"])
    out[stagetime.FORK_FILE] = _stage_time_text(cfg, act)
    out[stagefp.FORK_FILE] = stagefp.fork_text(stagefp.from_packages(pkgs))
    out[modmatch.FORK_FILE] = modmatch.fork_text(_match_rows(cfg, act, pkgs))
    out[survivalarena.FORK_FILE] = _survival_arena_text(cfg, act)[0]
    if zones is None and "behaviour" in kd["feats"]:
        zones = json.dumps(musiczones.computed(marketplace(cfg), cfg.get("exe")), sort_keys=True)
    out[musiczones.FORK_FILE] = zones
    for lv in _start_levels(cfg, pkgs):
        out["script " + lv["id"]] = "%s %s" % (lv["chapter"], hashlib.sha256(lv["lua"]).hexdigest())
    for p in pkgs:
        if p["kind"] in ("mod", "editor"):
            h = hashlib.sha256()
            for f in sorted(glob.glob(os.path.join(glob.escape(p["folder"]), "data", "stage", "stage*_def.dat")) +
                            glob.glob(os.path.join(glob.escape(p["folder"]), "data", "text", "*.txrc"))):
                with open(f, "rb") as fh:
                    h.update(("%s %d\n" % (os.path.basename(f), os.path.getsize(f))).encode("utf-8") + fh.read())
            out["package " + p["name"]] = h.hexdigest()
    at = getattr(HODMODS, "start_item_at", None)
    if at and HODMODS.fork_serves_content(cfg):   # (the copies _item_words_serve serves, fixed in the running game's
        # redirect table: a Play whose copy's set files move items starts the game again, B-tools-mod2-items-installed-chapters)
        from hodlib import itemwords
        for game, data in itemwords.plan(pkgs, at)[0].items():
            out["items " + game] = hashlib.sha256(data).hexdigest()
    return {k: v for k, v in out.items() if v}


def redirects_keep(cfg, redirects, fork2):
    """hodmods/redirects.keep asks the proxy's sync to keep the proxy next to the game while mods make files (enemyproxy.py): written
    or taken away for this start. redirects: the table those files are in, or None. fork2: an OpenHoD build (fork_host)."""
    from hodlib import enemyproxy
    keep = os.path.join(os.path.dirname(gamepaths.game_exe(cfg["exe"])), enemyproxy.FOLDER, enemyproxy.REDIRECTS_KEEP)
    try:
        if redirects and not os.path.exists(keep):
            os.makedirs(os.path.dirname(keep), exist_ok=True)
            with open(keep, "w") as fh:
                fh.write("Game mods that change game files are on: the HoD proxy hands the game their versions.\n")
        elif not redirects and os.path.exists(keep):
            os.remove(keep)
            if fork2:   # (that file alone kept hodmods/modules.txt: it goes now, not at the page's next look, which would
                # come after this start's record and end it: B-loader-last-start-ends-itself)
                enemyproxy.sync(cfg["exe"], marketplace(cfg))
    except OSError:   # (a SyncError is one: the next look does it)
        pass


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
    last_start_begin(cfg)
    if check_needs:
        _need_enemies(cfg)
    act = HODMODS.before_start(cfg, False, saved)   # (their game files in place; raises when something is off)
    feats = HODMODS.features(act)
    # Installed chapters that need a game mod (Extended collision, a game mod's enemies) start only with it on.
    # (any of the tools' own game mods can be needed; titles as the list has them)
    builtin = {m["id"]: m["title"] for m in HODMODS.list(cfg) if m.get("builtin") and not m.get("broken")}
    title_notes = titles_sync(cfg)   # (chapters in packages 64-99 named from the titles package: before the list, F4)
    pkgs = packages(cfg)
    kd = _kinds_plan(act, feats, lambda f: _runs(f, cfg))   # (engine kinds: the old features translated,
    # spec v0.28)
    if getattr(HODMODS, "slot_icon_note", ""):
        kd["notes"].append(HODMODS.slot_icon_note)
    feats = kd["feats"]
    play = [p for p in pkgs if p["kind"] == "editor" and _chapter_info(p).get("id") == chapterpack.EDITOR_TEST_ID]
    # (the level editor's Play copy is a scratch build the next Play makes again: what it misses is only a note)
    own = [p for p in pkgs if p not in play]
    on = ({m["id"] for m in act}, builtin, {mid for mid, _u, _t, _k in kd["mods"]},
          {getattr(m.get("patch"), "uuid", None) or m.get("uuid") for m in act})
    need, wanted = chapter_needs(own, feats, *on)
    play_need = chapter_needs(play, feats, *on)[0] if play else {}
    from hodlib import enemyproxy
    fork_exe = gamepaths.game_exe(cfg["exe"]) or cfg["exe"]
    fork2 = enemyproxy.fork_host(fork_exe)   # (an OpenHoD build sizes the sound and object heaps itself, from the
    # packs it holds and the sound-heap mod's sizes: no "needs the sound-heap mod" refusal, whether the mod is on or not)
    fork_sizes = fork2 and not enemyproxy.pack_heap_too_big(marketplace(cfg), fork_exe)   # (a pack no heap size can
    # hold, -1 or over the fork's 512 MiB: still refused as before; on a heap-grow build only a bank over 256 MiB)
    if enemyproxy.heap_grows(fork_exe):   # (the sound-heap game mod is built in there: its need is met, packs and chapters)
        need, play_need = ({h: t for h, t in d.items() if h != chapterpack.objheap.MOD_ID} for d in (need, play_need))
        if not fork_sizes and check_needs and not allow_unmet:
            raise chapterpack.PackError("the game was not started: an installed pack has a music bank bigger than %d MiB, "
                                        "which no game memory holds: take it out" % (enemyproxy.GROW_BANK_MAX >> 20))
        fork_sizes = True   # (no sound or object memory refusals there)
    if fork_sizes:
        need, play_need = ({h: t for h, t in d.items() if h != chapterpack.objheap.MOD_ID} for d in (need, play_need))
    if need and check_needs and not allow_unmet:
        raise chapterpack.PackError("the game was not started: " + needs_text(need, builtin, HODMODS.list(cfg)))
    unmet_note = ("started anyway, as asked: " + needs_text(need, builtin, HODMODS.list(cfg))) if need and check_needs else ""
    if any(kinds.NEED_ALIASES.get(h, h) in {mid for mid, _u, _t, _k in kd["mods"]} for h in wanted):
        wanted = set(wanted) | {"kinds"}   # (a chapter needs a mod that runs as kinds: no start without the proxy)
    kd = _kinds_tables(cfg, kd, pkgs, lambda f: _runs(f, cfg),   # (the kind files; refuses without a proxy that reads them)
                       ("all" if allow_unmet else "play") if check_needs else "")   # (what the Play copy misses is a note)
    kind_files = set(kd["texts"]) - {enemygrab.FILE, skeletons.FILE, nextchapter.FILE}   # (the kinds mods' own; the levels' and the text keys' come from no mod's kinds)
    feats = kd["feats"]
    st_text = _stage_time_text(cfg, act)
    if st_text:
        kd["texts"][stagetime.FORK_FILE] = st_text
        kd["summary"] = list(kd["summary"]) + ["%s: %d stages with their own time limit" % (
            stagetime.FORK_FILE, st_text.count("\n") - 1)]
    t_fp = time.perf_counter()
    fp_text = stagefp.fork_text(stagefp.from_packages(pkgs))   # (online: each chapter's stage files, by UUID)
    if fp_text:
        kd["texts"][stagefp.FORK_FILE] = fp_text
        kd["summary"] = list(kd["summary"]) + ["%s: %d chapters, %d ms" % (   # (what the start spent on it: a kit's
            stagefp.FORK_FILE, fp_text.count("\n") - 1, round((time.perf_counter() - t_fp) * 1000))]   # SV3 reads it)
    mm_rows = _match_rows(cfg, act, pkgs)   # (online: the game mods every player must have, set the same way)
    if mm_rows:
        kd["texts"][modmatch.FORK_FILE] = modmatch.fork_text(mm_rows)
        kd["summary"] = list(kd["summary"]) + ["%s: %d game mods that must match online" % (modmatch.FORK_FILE, len(mm_rows))]
    sa_text, sa_msg = _survival_arena_text(cfg, act)
    if sa_msg is not None:
        if sa_text:
            kd["texts"][survivalarena.FORK_FILE] = sa_text
        kd["summary"] = list(kd["summary"]) + ["%s: %s" % (survivalarena.FORK_FILE, sa_msg)]
    sa_old = _survival_hand_over(cfg)
    if sa_old:
        kd["texts"][survivalarena.FORK_FILE] = sa_old
        kd["summary"] = list(kd["summary"]) + ["%s: Survival's first choice is %s, as chosen in the Mod Loader before" % (
            survivalarena.FORK_FILE, sa_old.split()[-1])]
    # (the chapters' titles first: their rows are in the definitions already, titles_sync)
    tk_mods = titlepack.named_texts(marketplace(cfg)) + _text_key_mods(act)
    if tk_mods:   # (an OpenHoD build's text lookup answers the mods' text by name from kinds\text_keys.txt: each key
        # keeps its row across starts, pinned in the loader's data folder; hodlib/textkeys.py)
        from hodlib import textkeys
        try:
            tk_rows, tk_pins = textkeys.assign([(u, k) for u, k in tk_mods if k], textkeys.load_pins(DATA))
            textkeys.save_pins(DATA, tk_pins)
        except (ValueError, OSError) as e:
            raise chapterpack.PackError("the game was not started: text keys: %s" % e) from None
        kd["texts"][textkeys.FORK_FILE] = textkeys.fork_text(tk_rows)
        kd["summary"] = list(kd["summary"]) + ["%s: %d text keys" % (textkeys.FORK_FILE, len(tk_rows))]
    # (a busy chapter's object memory: the Bigger sound and object memory game mod on, at least that size)
    short, play_short = (chapterpack.objheap.shortfall(
        [(p.get("title") or p["name"], chapterpack.objheap.need_of(_chapter_info(p).get("needs_object_heap_mib")))
         for p in group if p["kind"] not in ("official", "music", "titles")], act) for group in (own, play))
    if fork_sizes:
        short = play_short = ""
    if fork2:
        pick = next((m["check"]["plan"].get("fork_heap") for m in act if m.get("id") == chapterpack.objheap.MOD_ID), None) or {}
        heap_notes = []
        try:   # (the mod's sizes, if it is on; the packs' needs are added by sync_fork_heap, which every sync repeats)
            enemyproxy.sync_fork_heap(fork_exe, marketplace(cfg), (pick.get("sound") or 0, pick.get("objects") or 0),
                                      heap_notes)
        except enemyproxy.SyncError as e:
            raise chapterpack.PackError("the game was not started: %s" % e) from None
        kd["notes"] = list(kd["notes"]) + heap_notes   # (a copy.txt of the user's own: told, left as it is)
    if short and check_needs:
        raise chapterpack.PackError("the game was not started: " + short)
    if check_needs:   # (Play itself checks its own level's needs)
        kd["notes"] = list(kd["notes"]) + [
            "the Level Editor's Play copy may not work right until the next Play: %s" % t
            for t in (needs_text(play_need, builtin, HODMODS.list(cfg)) if play_need else "", play_short) if t] + (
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
        feats = {k: v for k, v in feats.items() if k in used or k == enemygrab.HUB_ID or
                 (kept and k in hodmod.ENGINE_FEATURES - {"behaviour"})}
        # (only the features of the mods still running; the kinds are the start's, checked by _kinds_tables, while a
        # mod that runs them is still in)
        if not kept:
            kd["texts"] = {k: v for k, v in kd["texts"].items() if k not in kind_files}
            kd["summary"] = [s for s in kd["summary"] if s.split(":")[0] in kd["texts"]]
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
    item_notes = _item_words_serve(cfg)   # (installed chapters' item words moved to this start's numbers by UUID, B-tools-mod2-items-installed-chapters)
    redirects = HODMODS.start_redirects   # (the files the mods make, which the HoD proxy hands the game)
    from hodlib import enemyproxy
    redirects_keep(cfg, redirects, fork2)
    if redirects:
        try:
            enemyproxy.sync(cfg["exe"], marketplace(cfg))
        except enemyproxy.SyncError as e:
            why = " (%s)" % e
        else:
            why = ""
        why += enemyproxy.fork_note(gamepaths.game_exe(cfg["exe"]))
        if not fork2 and not enemyproxy.proxy_current(gamepaths.game_exe(cfg["exe"])):   # (a fork host (API 2) serves
            # HOD_REDIRECTS itself: no proxy asked for)
            raise chapterpack.PackError("the game was not started: game mods that change game files need this "
                                        "tools' HoD proxy (dxgi.dll) next to the game, and it could not be placed%s" % why)
    # Chapters above 32 (DLC_99_AND_HODPATCH.md §11): the game's save holds records for 1-32 only, and its record
    # writes have no bound, so every run with one installed needs the HoD proxy's "chapters" feature (it keeps their
    # records beside the save). Never a start without it.
    # More than 32 stages in the list (§7.2): Select a Chapter's screen holds 32 slots, so every start then needs the
    # HoD proxy's "stage-list-99" (it grows the screen to 99 before the game runs). Never a start without it.
    # (an OpenHoD build with chapters-99 keeps 33-99 in its own save and gives Select a Chapter a slot per stage: no
    # proxy, no keep file for either; online still refuses 33-99)
    high = high_chapters(own)
    old_build_check(cfg, high)
    proxy_high = high if not fork_chapters(cfg) else []
    long_list = list_stages(pkgs) > MAX_STAGES and not fork_chapters(cfg)
    ckeep = os.path.join(os.path.dirname(gamepaths.game_exe(cfg["exe"])), enemyproxy.FOLDER, "chapters.keep")
    try:   # (keeps the proxy next to the game while such a chapter is installed: enemyproxy.py's keep files)
        if (proxy_high or long_list) and not os.path.exists(ckeep):
            os.makedirs(os.path.dirname(ckeep), exist_ok=True)
            with open(ckeep, "w") as fh:
                fh.write("Chapters above 32, or more than 32 stages, are installed: the HoD proxy keeps their "
                         "records and grows Select a Chapter.\n")
        elif not (proxy_high or long_list) and os.path.exists(ckeep):
            os.remove(ckeep)
    except OSError:
        pass
    stagelist_keep(cfg)   # (a direct start of the game, from Steam or its exe, gets stage-list-99 too: F3)
    netplay_chapters_check(cfg, high)   # (the game's own online play on: no start with a chapter above 32, F2)
    if proxy_high or long_list:
        if proxy_high and not HODMODS.chapters_ready():
            raise chapterpack.PackError("the game was not started: chapter%s %s %s above 32, which needs this tools' "
                                        "HoD proxy with the chapters feature: update the tools, or move %s to 12-31" % (
                                            "s" if len(high) > 1 else "", ", ".join(map(str, high)),
                                            "are" if len(high) > 1 else "is", "them" if len(high) > 1 else "it"))
        if long_list and not HODMODS.stagelist_ready():
            raise chapterpack.PackError("the game was not started: the chapter list holds %d stages, and more than %d "
                                        "need this tools' HoD proxy with stage-list-99: update the tools, or remove "
                                        "some chapters" % (list_stages(pkgs), MAX_STAGES))
        if list_stages(pkgs) > LIST_STAGES and not any_chapters(cfg):   # (the grown screen holds 99: more would write past it, review item 4)
            raise chapterpack.PackError("the game was not started: the chapter list holds %d stages, and Select a "
                                        "Chapter holds at most %d: remove some chapters" % (list_stages(pkgs),
                                                                                           LIST_STAGES))
        try:
            enemyproxy.sync(cfg["exe"], marketplace(cfg))
        except enemyproxy.SyncError as e:
            why = " (%s)" % e
        else:
            why = ""
        why += enemyproxy.fork_note(gamepaths.game_exe(cfg["exe"]))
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
        mz_lua = musiczones.computed(marketplace(cfg), cfg.get("exe")) if "behaviour" in feats else None
        mz_notes = []
        mz_text = _music_zones_text(cfg, mz_notes)
        kd["notes"] = list(kd["notes"]) + mz_notes
        if mz_text is not None:   # (the game checks the zones itself: the Lua script gets none, so only one switches)
            if mz_text:
                kd["texts"][musiczones.FORK_FILE] = mz_text
                kd["summary"] = list(kd["summary"]) + ["%s: %d music zones (in source)" % (
                    musiczones.FORK_FILE, mz_text.count("\n") - 1)]
            if mz_lua is not None:
                mz_lua = {"stages": {}}
        hodmods.Mods.music_zones = mz_lua   # (read by the classmethod behaviour_mods: on the class, not this instance)
        behaviour = HODMODS.write_behaviour(act, cfg.get("content_root"),
                                            os.path.dirname(gamepaths.game_exe(cfg["exe"])),
                                            installed, cfg=cfg) if "behaviour" in feats else ""   # (installed: the computed
        # data files, {"computed": feature id}: the host Nathan's dss-text from his package's number)
        level_notes = []   # (shown with the start's notes; scripts past the limit are named by script_limit below)
        behaviour = start_level_scripts(cfg, pkgs, behaviour, level_notes.append, _stderr_line)   # (OpenHoD level scripts, after
        # the game mods'; none on a proxy start)
        if enemyproxy.fork_has_feature(fork_exe, gamenames.FORK_FEATURE):   # (scripts ask hod.item("game:...") there)
            kd["texts"][gamenames.FORK_FILE] = gamenames.fork_text()
        kinds.write_files(HODMODS.feature_root(), kd["texts"])   # (every start: no stale table is left to read)
        if sa_old:
            survivalarena.given(DATA)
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
        from hodlib import behaviourmod
        ids = behaviour.split(",")
        try:
            env[hodmod.BEHAVIOUR_VAR] = behaviourmod.list_value(HODMODS.feature_root(), ids)
        except OSError as e:
            raise chapterpack.PackError("the game was not started: the list of its script mods could not be written (%s)"
                                        % e) from None
        env[hodmod.HUB_DATA_VAR] = HODMODS.feature_root()
        aot = start_aot(HODMODS.feature_root(), ids, aot_notes)
        if aot:
            env[aotcache.AOT_VAR] = aot
    if kd["texts"]:   # (the kind files, read from HOD_FEATURE_DATA\kinds\)
        env[hodmod.HUB_DATA_VAR] = HODMODS.feature_root()
    ov_style = overlaystyle.overlay_style_env(_load("config.json", {}))   # (Settings > Overlay text; None: all default)
    if ov_style:
        env[overlaystyle.VAR] = ov_style
    if redirects:
        env["HOD_REDIRECTS"] = redirects
    if proxy_high:   # (the proxy's chapters feature: no settings file; its store sits beside the game save. A chapters-99
    # fork keeps 33-99 itself: nothing named)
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
    # (the saves last: a refused start never rewrites one)
    save_notes, fork = [], forkstamp.is_fork(fork_exe)
    converts = fork and HODMODS.fork_has(cfg, forkchars.FEATURE)
    if fork:   # (OpenHoD's identity registry: this start's numbers)
        write_fork_identity(fork_exe, pkgs)
    if converts:   # (the game's first look at a save from the proxy route: by its own record, before the remap)
        save_notes = convert_stock_saves(cfg, fork_exe, pk=pkgs)
    save_notes = save_notes + remap_saves(cfg, pkgs, bench_rows)
    if converts:   # (and one the remap has just given its first record)
        save_notes = save_notes + convert_stock_saves(cfg, fork_exe)
    if fork:
        try:   # (the mods of this start for the game's crash reports, hodlib/forkcrash.py; a list that can't be
            forkcrash.write_active_mods(fork_exe, act, pkgs)   # written is taken away, never another start's)
        except OSError:
            forkcrash.remove_active_mods(fork_exe)
        if HODMODS.fork_has(cfg, forkchars.FEATURE):   # (each level/chapter package's openhod_ids.json: hodlib/forkids.py)
            save_notes = save_notes + forkids.sync_folders([p["folder"] for p in pkgs])
    if roster_lines:   # (with the benched characters' rows of the save written last: one profile's, §7)
        newest = max(bench_rows.values(), key=lambda v: v["mtime"], default={"rows": {}})
        try:
            roster.write(HODMODS.feature_root(), roster_lines, newest["rows"])
        except OSError as e:
            raise chapterpack.PackError("the game was not started: the character roster could not be written (%s)"
                                        % e) from None
    save_notes = ([HODMODS.store_note] if HODMODS.store_note else []) + list(getattr(HODMODS, "store_newer", [])) + save_notes
    limit = script_limit(cfg, act, pkgs)   # (script mods past what the game runs: left out above, named here)
    save_notes = ([limit["text"]] if limit else []) + level_notes + kd["notes"] + aot_notes + save_notes + (roster_plan["notes"] if roster_plan else []) + item_notes + title_notes
    return {"act": act, "env": env, "feats": feats, "off": off, "also": also, "save_notes": save_notes,
            "level_notes": level_notes, "kinds": kd["summary"]}   # (level_notes: in save_notes too; the editor's Play says them)


AOT_CACHE = os.path.join(DATA, "aotcache")   # (the compiled WASM tier's cache: in the tools' own data, portable)


LEVEL_SCRIPTS_FEATURE = "level-scripts"   # (the OpenHoD stamp's kFeatures name: bh_levelscript.h)


def _level_scripts(cfg, pkgs):
    """The installed levels' own scripts, then those the tools write for their things (hodlib/things.py)."""
    numbers = installed_numbers(pkgs)["chapter"]
    return levelscript.collect(pkgs, numbers) + (things.collect(pkgs, numbers) if hodmods.Mods.fork_has(cfg, things.FEATURE) else [])


def _start_levels(cfg, pkgs):
    """The level scripts a start of the chosen game runs (levelscript.collect, without those whose api it doesn't run);
    [] on a game that runs none."""
    if not hodmods.Mods.fork_runs_behaviour(cfg) or not hodmods.Mods.fork_has(cfg, LEVEL_SCRIPTS_FEATURE):
        return []
    from hodlib import behaviourmod
    values = hodmods.Mods.fork_has(cfg, behaviourmod.VALUES_FEATURE)
    return [lv for lv in _level_scripts(cfg, pkgs)
            if not levelscript.left_out(lv["lua"], values)]


def _stderr_line(line):
    sys.stderr.write("behaviour: %s\n" % line)


def start_level_scripts(cfg, pkgs, value, log=None, log_full=None):
    """OpenHoD level scripts (docs/research/OPENHOD_LEVEL_SCRIPTS.md section 1): for each installed chapter that has a
    script.lua, a behaviour mod level-<16 hex of the level uuid> in <feature data>\\behaviour\\ (main.lua and a behaviour.txt
    with api, lua main, the chapter number of this start and the level uuid), its id put after `value`, the game mods'
    ids. A level script past the mods the engine takes (Mods.script_mods_max) or, with such a limit, the 2047 characters is
    left out and logged (log: a line writer, stderr by default; log_full: the one for scripts past the limit, else log).
    OpenHoD starts only (an OpenHoD build that runs the
    behaviour engine): the HoD proxy refuses the chapter line, so any other start gets no level mod and `value` back. -> the new value."""
    if not hodmods.Mods.fork_runs_behaviour(cfg) or not hodmods.Mods.fork_has(cfg, LEVEL_SCRIPTS_FEATURE):
        return value   # (an OpenHoD build without the feature refuses the chapter line: no level mods there)
    from hodlib import behaviourmod
    levels = _level_scripts(cfg, pkgs)
    value, _left = levelscript.write(HODMODS.feature_root(), levels, value,
                                     log or _stderr_line, log_full=log_full,
                                     spawn_lines=hodmods.Mods.fork_has(cfg, behaviourmod.SPAWN_FEATURE),
                                     lists=hodmods.Mods.fork_has(cfg, behaviourmod.LISTS_FEATURE),
                                     named=hodmods.Mods.fork_has(cfg, levelscript.OBJECTS_FEATURE),
                                     survival=hodmods.Mods.fork_has(cfg, levelscript.SURVIVAL_FEATURE),
                                     most=hodmods.Mods.script_mods_max(cfg),
                                     values=hodmods.Mods.fork_has(cfg, behaviourmod.VALUES_FEATURE))
    return value


def script_limit(cfg, act, pkgs):
    """More script mods on than the chosen game runs: behaviourmod.over_limit's {"on", "max", "text", "left"}, else None.
    act: the mods that are on (HODMODS.active, or a start's) in load order; pkgs: packages(cfg), whose level scripts load
    after them. The same mods as write_behaviour and start_level_scripts leave out."""
    from hodlib import behaviourmod
    most = hodmods.Mods.script_mods_max(cfg)
    mods = hodmods.Mods.script_mods(act)
    if most is None or not _runs("behaviour", cfg):
        return None
    if len(mods) + 2 * len(pkgs) <= most and sum(len(m["id"]) + 1 for m in mods) + len(pkgs) * 80 <= behaviourmod.MAX_IDS:
        return None   # (a package has at most two level scripts, its own and its things', its id shorter than 40: no need to read them)
    rows = [{"id": m["id"], "title": m["title"], "characters": bool(m["patch"].m.get("characters"))} for m in mods]
    rows += [{"id": lv["id"], "title": lv["title"], "level": True} for lv in _start_levels(cfg, pkgs)]
    return behaviourmod.over_limit(rows, most, "this OpenHoD build" if hodmods.Mods.fork_serves_files(cfg) else "this game")


def start_aot(feature_root, mod_ids, notes, cache=None, tools=None):
    """The compiled WASM tier (hodlib/aotcache.py, WASM_LOADTIME_COMPILE.md C3): preps and compiles this start's WASM
    scripts into the cache -> the folder for HOD_WASM_AOT_DIR, or "" (no WASM script, no tools, or the cache can't be
    written: every script on wasm3). notes gets one line per script left on wasm3 or compiled again."""
    scripts = aotcache.start_scripts(feature_root, mod_ids)
    tools = tools or aotcache.find_tools()
    target = aotcache.host_target()
    if not tools or not target:   # (no tools shipped, or no compiled code on this system: quietly wasm3, as before C3)
        return ""
    cache = cache or AOT_CACHE
    try:
        lines = aotcache.prepare(cache, scripts, notes.append, tools, target=target)
    except Exception as e:   # (never a refused start: every script on wasm3)
        notes.append("compiled WASM tier: %s (%s): every WASM script runs on wasm3" % (
            "its cache could not be written" if isinstance(e, OSError) else "an error", e))
        return ""
    return os.path.abspath(aotcache.target_dir(cache, target)) if lines else ""


def start_env(env_add, base=None):
    """The environment of a start: `base` (os.environ) without any game mod variable of an earlier start, plus this
    start's (start_setup()["env"])."""
    env = {k: v for k, v in (os.environ if base is None else base).items() if k not in hodmod.FEATURES.values() and
           k not in ("HOD_REDIRECTS", hodmod.HUB_DATA_VAR, hodmod.HUB_VAR, aotcache.AOT_VAR, overlaystyle.VAR,
                        laststart.OPT_OUT)}
    env.update(env_add)
    return env


# ---------------------------------------------------------------- the fork's Game settings page (gamesettings.py)
_GAME_EXIT = {}   # (how the last game this Mod Loader started on the fork ended: {code, tail, log, time})


def _fork_cfg():
    cfg = config()
    exe = gamepaths.game_exe(cfg.get("exe")) if cfg.get("exe") else None
    if not exe or not forkstamp.is_fork(exe):
        raise chapterpack.PackError("the Game settings page is for the OpenHoD fork (a game folder with hodfork.json): "
                                    "the game chosen in Settings is not one")
    return cfg, exe


def game_settings_view():
    try:
        cfg, exe = _fork_cfg()
    except chapterpack.PackError as e:
        return {"fork": False, "msg": str(e)}
    running = game_running()
    v = gamesettings.read(exe, running)
    if instances.settings(_load)["devices"].get("1"):   # (it wins over the player's setting: the fork's host.cpp)
        for it in (it for g in v["groups"] for it in g["items"] if it["key"] == gamesettings.OUTPUT_DEVICE):
            it["note"] = "Instances (Settings) gives Play a device of its own: that one is used"
    # (live: an OpenHoD game started here on the API route runs: the page saves the non-restart settings into it too)
    v.update(fork=True, live=bool(running and directplay.api_route(exe) and directplay.running()),
             last_exit=dict(_GAME_EXIT) or None,
             backups=os.path.join(DATA, "game_save_copies"))
    return v


def game_settings_save(values, copy_saves=False):
    """Write the page's values (only while the game is closed); a changed save folder is also the Mod Loader's content
    folder from then on (Play passes no --app.user_root: the file decides) and may take the old saves along."""
    cfg, exe = _fork_cfg()
    if not isinstance(values, dict):
        raise chapterpack.PackError("no settings were sent")
    live = None   # (an OpenHoD game started from here with game API 6: the changed settings go into it too)
    if game_running():
        if not (directplay.api_route(exe) and directplay.running()):
            raise chapterpack.PackError("close the game to change these settings (it saves its own values into the file "
                                        "when it closes)")
        try:
            live, restart = gamesettings.live_changes(exe, values)
        except (gamesettings.SettingsError, OSError) as e:
            raise chapterpack.PackError("the settings were not saved: %s" % e) from None
        if restart:
            raise chapterpack.PackError("close the game to change %s: the game reads %s only as it starts" % (
                ", ".join(gamesettings.SETTINGS[k]["label"] for k in restart), "it" if len(restart) == 1 else "them"))
    before = gamesettings.effective_save_folder(exe)
    try:
        written = gamesettings.write(exe, values)
    except (gamesettings.SettingsError, OSError) as e:
        raise chapterpack.PackError("the settings were not saved: %s" % e) from None
    after = gamesettings.effective_save_folder(exe)
    if copy_saves and gamepaths.saves_may_move(after) and not buildtarget.old_name(exe) and not gamesettings.save_folder_named(exe):
        # (the older game's, which the next start would take over (newnames.take_over): the player's own count)
        after = os.path.join(gamepaths.user_folder(), buildtarget.SAVES)
    note = _settings_live(live) if live else ""
    if os.path.normcase(os.path.normpath(after)) != os.path.normcase(os.path.normpath(before)):
        c = dict(_load("config.json", {}), **cfg)   # (config() of a game found by itself has only its two folders)
        # (the settings are written: the Mod Loader follows the game's save folder first)
        c["content_root"] = os.path.abspath(after)
        _store("config.json", c)
        note = "the saves are now read from %s; the old ones stay in %s" % (after, before)
        if copy_saves:
            try:
                gamesettings.copy_saves(before, after)
                note = "your saves were copied to " + after
            except (gamesettings.SettingsError, OSError) as e:
                note = "the settings were saved, but your saves were not copied (%s); the old ones stay in %s" % (e, before)
                c["content_root"] = os.path.abspath(gamesettings.effective_save_folder(exe))
                _store("config.json", c)
    out = game_settings_view()
    out.update(ok=True, written=written, note=note)
    return out


def _settings_live(changes):
    """The saved settings into the running game (settings.set over the control token of the game started here; this
    run only: the file the Mod Loader just wrote holds them for the next start) -> a note for the page."""
    from hodlib import openhodapi
    took, kept = [], []
    try:
        with directplay.client("control", timeout=5.0, name="hodtools-loader-settings") as c:
            for k, v in sorted(changes.items()):
                label = gamesettings.SETTINGS[k]["label"]
                try:
                    if v is None:   # (the line taken out: back to the game's default)
                        got = c.call("settings.get", {"name": k}) or []
                        if not isinstance(got, list) or not got or not isinstance(got[0], dict) \
                                or "default" not in got[0]:
                            raise openhodapi.ApiError("not found", k)
                        text = str(got[0]["default"])
                    else:
                        text = gamesettings.live_text(k, v)
                    c.call("settings.set", {"name": k, "value": text})
                    took.append(label)
                except openhodapi.ApiError as e:
                    kept.append("%s (%s)" % (label, e.detail or e.error))
    except (openhodapi.ApiError, ConnectionError, TimeoutError, OSError) as e:
        note = ("the running game took %s; " % ", ".join(took)) if took else ""
        # (the game's save at its close writes the values it runs with over the file's)
        return note + ("the rest did not reach the game (%s): if it is still running, it puts its old values back when it closes. "
                       "Close it, then save them again" % e)
    note = ("the running game took %s" % ", ".join(took)) if took else ""
    if kept:
        note += ("; " if note else "") + "not taken now: " + ", ".join(kept) + (
            ". The game may put its old values back when it closes: close it, then save them again")
    return note


def game_settings_saves(action):
    cfg, exe = _fork_cfg()
    if action != "backup":
        raise chapterpack.PackError("unknown action")
    if game_running():
        raise chapterpack.PackError("close the game first: its saves are copied only while it is closed")
    try:
        dest = gamesettings.backup_saves(exe, os.path.join(DATA, "game_save_copies"))
    except (gamesettings.SettingsError, OSError) as e:
        raise chapterpack.PackError("the saves were not copied: %s" % e) from None
    return {"ok": True, "msg": "your saves were copied to " + dest, "folder": dest}


# ---------------------------------------------------------------- install, setup and update of the fork (forkinstall.py)
def _inst(fn, *a, **k):
    try:
        return fn(*a, **k)
    except (forkinstall.InstallError, gamesettings.SettingsError) as e:
        raise chapterpack.PackError(str(e)) from None
    except OSError as e:
        raise chapterpack.PackError("%s: %s" % (type(e).__name__, e)) from None


def fork_install_view():
    """The install page: local builds, what the player's current game offers (data, saves), and, when the game chosen in
    Settings is a fork copy, its update state."""
    cfg = config()
    exe = cfg.get("exe") or saved_exe()   # (another build used before: its files are offered)
    exe = gamepaths.game_exe(exe) if exe and os.path.isfile(exe) or cfg.get("exe") else None
    out = {"builds": forkinstall.find_builds(), "running": game_running(), "fork": False, "default_dest": None,
           "game_data": [], "old_saves": []}
    out["targets"] = buildtarget.targets(out["builds"])
    out["old_saves"] = forkinstall.detect_old_saves(exe)   # (an OpenHoD in use, too: a new copy starts without its saves)
    out["documents_used"] = forkinstall.documents_used()
    if exe and not forkstamp.is_fork(exe):   # (a v0.8 copy: its data and saves are offered to the new copy, read only)
        out["game_data"] = [p for p in dict.fromkeys(os.path.abspath(c) for c in gamepaths.game_data_candidates(exe))
                            if gamepaths.valid_game_data(p)]
        out["old_exe"] = exe
        out["dlc_dirs"] = gamepaths.dlc_folders(exe, (out["game_data"] or [None])[0])   # (the game's own dlc folder)
    if exe and forkstamp.is_fork(exe):
        out["fork"] = True
        try:
            out["update"] = forkinstall.check_update(exe)
            out["backups"] = forkinstall.list_backups(exe)
        except forkinstall.InstallError as e:
            out["error"] = str(e)
        out["exe"] = exe
        out["saves"] = fork_save_kinds(cfg)
    elif exe and _stampless_copy(exe):   # (an update that was cut off: only Roll back is left)
        out.update(fork=True, exe=exe, saves=[], old_exe=None, game_data=[], backups=forkinstall.list_backups(exe),
                   error="this OpenHoD copy lost its openhod.json, in an update that was cut off: choose Roll back")
    return out


def _stampless_copy(exe):
    """Whether the game chosen is an OpenHoD copy without its stamp (or its exe) that has an update backup to go back to."""
    try:
        return not forkstamp.is_fork(exe) and forkinstall.read_stamp(os.path.dirname(os.path.abspath(exe))) is None and \
            bool(forkinstall.list_backups(exe))
    except (OSError, forkinstall.InstallError):
        return False


def fork_save_kinds(cfg):
    """[{xuid, path, modified, kind, note}] for the save format row: kind is "stock" (15,104 bytes), "openhod" (with the
    extension area) or "unreadable" (note says why)."""
    out = []
    for s in saves(cfg):
        row = dict(s, kind="unreadable", note="")
        try:
            with open(s["path"], "rb") as f:
                _, chunks = saveconvert.split_save(f.read())
            row["kind"] = "stock" if chunks is None else "openhod"
        except (saveconvert.ConvertError, ValueError, OSError) as e:
            row["note"] = str(e)
        out.append(row)
    return out


def fork_save_convert(req):
    """/api/forkinstall/saveconvert {path, mode: "to-stock"|"to-openhod", dry}: the converter of one of this copy's saves
    (hodlib/saveconvert.py). Only the saves() list's paths are accepted; the original is kept as a .bak file."""
    if game_running():
        raise chapterpack.PackError("close the game first")
    cfg, exe = _fork_cfg()
    mode = req.get("mode")
    if mode not in ("to-stock", "to-openhod"):
        raise chapterpack.PackError("mode must be to-stock or to-openhod")
    want = os.path.normcase(os.path.abspath(str(req.get("path") or "")))
    entry = next((s for s in saves(cfg) if os.path.normcase(os.path.abspath(s["path"])) == want), None)
    if not entry:
        raise chapterpack.PackError("that is not one of this game's saves")
    content = cfg.get("content_root") or ""
    from hodlib import forkidentity
    ident = forkidentity.find(exe, content)   # (the game's <exe folder>\hodmods\identity.txt, which each start writes)
    dry = bool(req.get("dry"))
    if not dry:
        _play_save_first("save not converted")
    fn = saveconvert.to_stock if mode == "to-stock" else saveconvert.to_openhod
    from hodlib import modstores
    try:
        with modstores.StoreLock(content):   # (numbers.json next to the save: the remap's record, read and written)
            report = fn(entry["path"], content, entry["xuid"], ident, dry)
    except modstores.StoreError as e:
        raise chapterpack.PackError("save not converted: %s" % e) from None
    except (saveconvert.ConvertError, OSError, ValueError) as e:
        raise chapterpack.PackError("save not converted: %s" % e) from None
    return {"ok": True, "report": list(report), "dry": dry}


def use_fork_copy(exe):
    """The Mod Loader now works with this new copy; the content folder follows its save folder."""
    c = dict(_load("config.json", {}), exe=exe, tools_home=tools_folder())
    c["content_root"] = os.path.abspath(gamesettings.effective_save_folder(exe))
    c.pop("auto", None)
    _store("config.json", c)


MAKE_GAME = None   # (pc_make.Job, made when the page first asks)


def make_game_route(req):
    """/api/makegame: OpenHoD from the player's own Xbox 360 files (pc_make.py). {action: "look" | "make", folder, dest or update: true, save_location,
    old_saves} | {action: "stop" | "remove"} | {}: how it goes. Outside LOCK: a run takes minutes."""
    global MAKE_GAME
    from modloader import pc_make
    MAKE_GAME = MAKE_GAME or pc_make.Job()
    home, kit, action = os.path.join(DATA, "openhod_make"), pc_make.find_kit(), req.get("action")
    if action in ("look", "make"):
        exe = _fork_cfg()[1] if req.get("update") else None
        where = {"folder": str(req.get("folder") or "").strip().strip('"') or None, "dest": None if exe else str(req.get("dest") or "").strip().strip('"') or None, "exe": exe}
        if not exe and not where["dest"]:
            raise chapterpack.PackError("choose the new folder for OpenHoD first")
        try:
            if MAKE_GAME.running():
                raise pc_make.MakeError("OpenHoD is being made already")
            if action == "make" and msruntime.problem():
                raise pc_make.MakeError(msruntime.problem())
            if action == "look":
                return dict(pc_make.Maker(home, kit).look(**where), ok=True)
            was = config().get("exe") or saved_exe()
            with LOCK:   # (the new copy may take the saves over: as they were before a Play)
                _play_save_first("OpenHoD was not made")

            def use(result):
                if not exe:
                    with LOCK:
                        use_fork_copy(result["exe"])
                    result["new"] = True   # (a page loaded again during the run doesn't know what was made)
            MAKE_GAME.start(home, kit, game_running, use, LOCK,   # (LOCK: no start of the game and no other install while a copy changes)
                            save_location=req.get("save_location") or "install", old_saves=req.get("old_saves") or None, old_exe=None if exe else was, **where)
        except (pc_make.MakeError, OSError) as e:
            raise chapterpack.PackError(str(e)) from None
    elif action == "stop":
        MAKE_GAME.stop()
    elif action == "remove":
        if MAKE_GAME.running():
            raise chapterpack.PackError("OpenHoD is being made: stop it first")
        try:
            pc_make.Maker(home, kit).remove()
        except OSError as e:
            raise chapterpack.PackError("not everything could be removed (%s): try again" % (e.strerror or e)) from None
    out = dict(MAKE_GAME.status(), ok=True, here=bool(kit))
    if req.get("size") and kit and not out["running"]:
        out["size"] = pc_make.Maker(home, kit).size()
    return out


def fork_install_do(req):
    if game_running():
        raise chapterpack.PackError("close the game first")
    dlc = req.get("dlc_dirs") or []
    _play_save_first("nothing was installed")   # (the new copy may take the saves over: as they were before a Play)
    res = _inst(forkinstall.install, req.get("build"), req.get("dest"), req.get("game_data"), req.get("update_data") or None,
                dlc if isinstance(dlc, list) else [dlc], req.get("save_location") or "install",
                req.get("old_saves") or None, config().get("exe") or saved_exe(),   # (the chosen game is never written to)
                req.get("target") or buildtarget.THIS_PC)
    if req.get("use", True):
        use_fork_copy(res["exe"])
    res["ok"] = True
    return res


def fork_install_update(req):
    if game_running():
        raise chapterpack.PackError("close the game first")
    was = config().get("exe")
    if req.get("action") == "rollback" and was and _stampless_copy(gamepaths.game_exe(was)):
        return dict(_inst(forkinstall.rollback, gamepaths.game_exe(was), req.get("stamp") or None), ok=True)
    cfg, exe = _fork_cfg()
    if not req.get("check"):
        _play_save_first()   # (an update may take the saves over: as they were before a Play)
    if req.get("action") == "rollback":
        res = _inst(forkinstall.rollback, exe, req.get("stamp") or None)
    else:
        c = _inst(forkinstall.check_build, exe, req.get("build"))   # (whole, newer, for this PC, room on the drive)
        if req.get("check"):   # (the page asks the player before anything changes)
            return dict(c, ok=True)
        if c["order"] != "newer" and not req.get("sure"):
            raise chapterpack.PackError("this build has the version you have (%s), and nothing says which of the two is newer" % c["to_version"])
        res = _inst(forkinstall.apply_update, exe, c["build"])
    saved = _load("config.json", {})
    if gamepaths.current_paths(saved) != saved:   # (the program and its folders may have other names now)
        _store("config.json", gamepaths.current_paths(saved))
    res["ok"] = True
    return res


def _fork_start_args(folder):
    """The log options of a fork start (OPENHOD_LAUNCHER_SPEC.md 3.1): where the loader finds the log."""
    return instances.fork_log_args(folder)


def _watch_exit(proc, log_path, label="instance 1", exe=None):
    """Wait for a fork game's process, then keep how it ended (exit code, the log's tail) for the Game settings page
    (OPENHOD_LAUNCHER_SPEC.md 3.3). Code 0 is a normal close. exe: the game program; after an error exit the
    newest crash report it wrote since this start (<exe folder>\\logs\\crash_*.txt) is summed up too (hodlib/forkcrash.py:
    the top guest frames, the last calls, the mods)."""
    started = time.time() - 2   # (file times are coarse)

    def run():
        try:
            code = proc.wait()
        except Exception:   # noqa: BLE001
            return
        tail = ""
        try:
            with open(log_path, "rb") as f:
                f.seek(0, 2)
                f.seek(max(0, f.tell() - 4000))
                tail = f.read().decode("utf-8", "replace").strip()
        except OSError:
            pass
        crash = None
        if code and exe:
            try:
                crash = forkcrash.crash_summary(os.path.join(os.path.dirname(os.path.abspath(exe)), "logs"), started)
            except Exception:   # noqa: BLE001  (a report that can't be read: the exit code and the log still show)
                crash = None
        _GAME_EXIT.clear()
        _GAME_EXIT.update(code=code, tail=tail if code else "", log=log_path, label=label, time=time.time(),
                          crash=crash, crash_text=forkcrash.crash_text(crash))
    threading.Thread(target=run, daemon=True).start()


_LAST_START = {}   # (the last Play from this Mod Loader: its command and game variables, for Start Instance 2-6)
_INSTANCES = {}   # (instance number -> its process from this Mod Loader: one start each while it runs)


def _instance_running(n):
    p = _INSTANCES.get(int(n))
    return p is not None and p.poll() is None


def _v014_fork(exe):
    """A start of our fork on ReXGlue v0.14 (its --app.*/--hod.* options, save folder from its settings file). A fork
    build still on v0.8 (F2/F3) starts like an older build: gamepaths gives it --user_data_root."""
    return gamepaths._is_fork(exe)


def _platform_check(exe, what="the game"):
    """Refuse to start an OpenHoD copy built for another OS or CPU (its openhod.json "platform": buildtarget.py)."""
    why = forkstamp.fork_start_refusal(exe)
    if why:
        raise chapterpack.PackError("%s was not started: %s" % (what, why))
    why = msruntime.problem(exe)
    if why:   # (in place of Windows' own box; the page opens the window with Microsoft's download)
        raise chapterpack.PackError("%s was not started. %s" % (what, why))


def launch_instance(n):
    """Start Instance n (2-6): the same game program as the last Play, with the instance's own folder and options
    (instances.py). The game mods are the ones of that Play; instance 1 must be running."""
    cfg = config()
    if not _LAST_START or not game_running():
        raise chapterpack.PackError("start the game with Play first (instance 1), then the other instances")
    was = _LAST_START.get("proc")
    if was is not None and _v014_fork(_LAST_START["exe"]) and was.poll() is not None:   # (its mods are that start's)
        raise chapterpack.PackError("the game that runs now was not started from here (the one that was is closed): close it "
                                    "and press Play, then start the other instances")
    if not gamepaths.same_file(_LAST_START["exe"], cfg.get("exe")):
        raise chapterpack.PackError("the game in Settings changed since Play: press Play again")
    cmd = _LAST_START["cmd"]
    if not cmd or not buildtarget.is_program(cmd[0]):
        raise chapterpack.PackError("instances need the game program itself (%s), not a launcher" % buildtarget.exe_name())
    _platform_check(cmd[0], "instance %s" % n)
    old = _INSTANCES.get(int(n))
    if old is not None and old.poll() is None:
        raise chapterpack.PackError("instance %s is running already (close its window first)" % n)
    sets = instances.settings(_load)
    try:
        folder = instances.prepare(DATA, int(n), cfg["exe"], cfg["content_root"], sets["own_pads"])
    except (instances.InstanceError, OSError) as e:
        raise chapterpack.PackError("instance %s was not started: %s" % (n, e)) from None
    env = start_env(instances.start_env(_LAST_START["env"], int(n), folder, sets))
    if _v014_fork(cmd[0]):
        instances.launcher_env(env)   # (the fork's: OPENHOD_LAUNCHER_SPEC.md 3.1)
    try:   # (the files mods make in official packages, named through the instance's own user folder; its own
        # copy of the game mod data, whose mod saves are the instance's own)
        env = instances.redirects_env(env, int(n), folder, cfg["content_root"])
        env = instances.features_env(env, int(n), folder, cfg["content_root"])
        instances.own_stage_fp(env, folder, lambda root: packages(dict(cfg, content_root=root)), stagefp)
        if TEST_API_ACCESS[0]:   # (a kit's games only: instance n as a PC with other script mods, or another order)
            env = instances.test_scripts_env(env, int(n))
            instances.own_mod_match(env, folder)
    except (instances.InstanceError, OSError) as e:
        raise chapterpack.PackError("instance %s was not started: its game mod files: %s" % (n, e)) from None
    # (its own saves in this start's numbers, as Play's are: a moved item or a reseated character)
    bench = {}
    pk, user = packages(cfg), os.path.join(folder, "user")
    fork_exe = gamepaths.game_exe(cfg["exe"]) or cfg["exe"]
    converts = HODMODS.fork_has(cfg, forkchars.FEATURE)   # (its save from the proxy route, as Play's: identity.txt is Play's)
    notes = convert_stock_saves(cfg, fork_exe, root=user, pk=pk) if converts else []
    notes = notes + remap_saves(cfg, pk, bench, root=user)
    if converts:
        notes = notes + convert_stock_saves(cfg, fork_exe, root=user)
    try:   # (its roster.txt with its own benched characters' rows, never Play's: CHARACTER_ROSTER_DESIGN §7)
        instances.roster_rows(folder, bench)
    except OSError as e:
        raise chapterpack.PackError("instance %s was not started: the character roster could not be written (%s)"
                                    % (n, e)) from None
    i_cmd = instances.start_cmd(cmd, folder)
    fork_i, fork_note = None, ""
    if _v014_fork(cmd[0]):   # (fork online: the instance joins instance 1's game by direct IP, on its own
        #                             port LOBBY_BASE + n; instance 1 offline: the instance too, with the reason)
        play_ch, play_on = FORK_ONLINE.play()
        fork_i, fork_note = forkonline.instance_choice(play_ch, play_on, int(n), instances.LOBBY_BASE + int(n))
        i_cmd = forkonline.strip_args(i_cmd) + (forkonline.start_args(fork_i) or FORK_ONLINE.off_args())
        forkonline.start_env(fork_i, env)   # (fork online for F7.2 builds: HOD_ONLINE/JOIN/PORT/NAME, until F7.4)
    if TEST_API_ACCESS[0] and directplay.api_route(cmd[0]):   # (a kit's games only: this one's own API tokens)
        _INSTANCES[int(n)] = directplay.start_instance(int(n), i_cmd, env, start_fn=procs.start_detached,
                                                       cwd=gamepaths.launch_cwd(cmd))
    else:
        _INSTANCES[int(n)] = procs.start_detached(i_cmd, cwd=gamepaths.launch_cwd(cmd), env=env)
    if _v014_fork(cmd[0]):
        _watch_exit(_INSTANCES[int(n)], instances.game_log(folder), "instance %d" % int(n),
                    exe=cmd[0])
        FORK_ONLINE.started(int(n), fork_i, env.get("HOD_LAUNCH_ID", ""),
                            lambda p=_INSTANCES[int(n)]: p.poll() is None)   # (its live link: hodfork-<n>)
    # (Play's game mods kept in this game too, by a session of its own on its own process: the Survival arena, stage
    # times, module writes... which only go in while the loader watches that game)
    HODMODS.after_instance(int(n), cfg, _LAST_START.get("act") or [], _INSTANCES[int(n)].pid)
    if _v014_fork(cmd[0]):   # (joined by direct code at its start, or offline with the reason)
        note = "; ".join([fork_note] + notes).strip("; ")
        return {"msg": "starting instance %s (its window title ends with \"Instance %s\")%s%s" % (
            n, n, "; it joins instance 1's room" if fork_i else "",
            "; " + note if note else ""), "folder": folder, "online": fork_i}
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


def last_mods_on():
    """Settings > "Start with the last mods": OpenHoD started without HoD Tools runs its last start's mods."""
    return _load("config.json", {}).get(laststart.SETTING) is not False


def last_mods_set(on):
    """Stores the setting; off: the record of the last start goes too, so the game starts without mods from now on."""
    _store("config.json", dict(_load("config.json", {}), **{laststart.SETTING: bool(on)}))
    exe = gamepaths.game_exe(config().get("exe") or "")
    if not on and exe and os.path.exists(laststart.path_for(exe)) and not laststart.forget(exe):
        raise chapterpack.PackError("the setting is saved, but %s can't be deleted: the game still starts with its last "
                                    "mods until it is" % laststart.path_for(exe))


def last_start_begin(cfg):
    """Before a start writes anything (Start, the editor's Play): the last start's record counts no more
    (hodlib/laststart.py). None on a build that reads no record."""
    exe = gamepaths.game_exe(cfg.get("exe") or "")
    if exe and forkstamp.is_fork(exe):
        laststart.begin(exe, HODMODS.feature_root())


def _last_start_no(cfg, act, anyway):
    """Why this start must not be the one the game later goes by, or ""."""
    from hodlib import enemyproxy
    if TEST_API_ACCESS[0] or os.environ.get("HOD_DEV_FEATURES"):
        return "a test"
    if anyway:
        return "an installed chapter needs a game mod that is off"
    if not enemyproxy.fork_without_proxy(gamepaths.game_exe(cfg["exe"]) or cfg["exe"]):
        return "the HoD proxy is next to the game"
    held = [m["title"] for m in act if any((m["check"]["plan"] or {}).get(k) for k in (
        "early", "early_lib", "modules", "stage_time", "survival_arena"))]
    return "%s needs the Mod Loader while the game runs" % ", ".join(held) if held else ""


def last_start_prepare(cfg, st, cmd, before, anyway=False, since=None):
    """This start's record for hodlib/laststart.py, just before the game is started -> (record or None, note). before:
    the packages' folder as it was when the start's set-up began (laststart.listing), or None. since: when it began."""
    exe = gamepaths.game_exe(cfg["exe"]) or cfg["exe"]
    if not HODMODS.fork_has(cfg, laststart.FEATURE):
        return None, ""
    if not last_mods_on():
        laststart.forget(exe)
        return None, ""
    mods = len([m for m in st["act"] if not m.get("built_in")])
    try:
        why = _last_start_no(cfg, st["act"], anyway)
        if why:
            raise laststart.NotRecorded(why)
        if not laststart.writable(exe):
            raise laststart.NotRecorded("the game's folder can't be written")
        content = laststart.listing(marketplace(cfg))
        if before is None or not laststart.only_setup_wrote(before, content):
            raise laststart.NotRecorded("the installed chapters changed while the game was being started")
        roots = {k: v for k, eq, v in (a.partition("=") for a in cmd) if eq}
        return laststart.prepare(
            exe, st["env"], cfg["content_root"], marketplace(cfg), HODMODS.feature_root(),
            game_root=roots.get("--title.game_root", ""), update_root=roots.get("--title.update_root", ""),
            files=[m["file"] for m in st["act"] if m.get("file")],
            absent=[os.path.join(savebackups.folder(DATA), savebackups.PENDING)],
            texts=[os.path.join(DATA, "hodmods.json")], tools=version.VERSION, packages=content, since=since, mods=mods), ""
    except (laststart.NotRecorded, OSError, UnicodeError) as e:
        laststart.begin(exe, HODMODS.feature_root(), mods)   # (the game asks when it has none of these)
        return None, "" if str(e) == "a test" else (
            "started without HoD Tools, the game won't have these mods: %s" % e)


def launch_game(pressed=None, anyway=False, play=None):
    """pressed: when the Start press was (a start that waited for a build keeps its own press time). anyway: start
    even when an installed chapter needs a game mod that is off (start_setup's allow_unmet; the online launch only).
    play: {"chapter": number, stage name or UUID, "character": id, "difficulty": "normal"|"hard"}: an OpenHoD build with
    direct play opens that chapter at once, no logos, title or menus (hodlib/directplay.py; --play.* on a cold start)."""
    cfg = config()
    if not (cfg.get("exe") and cfg.get("content_root")):
        raise chapterpack.PackError("choose the game in Settings first")
    _platform_check(gamepaths.game_exe(cfg["exe"]))   # (before anything is written into the copy or its save)
    if not game_running():   # (a copy that got OpenHoD's new names by hand: before the mods learn where its saves are)
        try:
            newnames.take_over(cfg["exe"])
            cfg = config()
        except (OSError, gamesettings.SettingsError):
            pass   # (the old ones are used, and the game tries it itself)
    if play:
        if not directplay.supported(gamepaths.game_exe(cfg["exe"]) or cfg["exe"]):
            raise chapterpack.PackError("the game was not started: Start into a chapter needs an OpenHoD build with "
                                        "direct play (this game is another build)")
        if game_running():
            raise chapterpack.PackError("the game was not started: the game is running: close it to start it into a "
                                        "chapter (the Level Editor's Play restarts a stage in a game it started)")
        directplay.play_args(play.get("chapter"), play.get("character"), play.get("difficulty"))   # (checked before anything starts)
    global _WATCHER
    if _WATCHER is not None and _WATCHER.is_alive():   # (requests come one at a time, under LOCK)
        raise chapterpack.PackError("the game is being started and checked already")
    _wait_cancel()   # (this press replaces any start still waiting; its own result is what the page shows)
    token = None
    began = time.time() - 2   # (file times are coarse)
    if not game_running():
        last_start_begin(cfg)
    if not game_running() and (_PKG_DIRTY[0] or _pkg_in_use(cfg)):   # (game mods' own packages in place first: then
        #                                                                  checked and listed with the rest)
        bad = []
        token = _wait_arm(pressed, anyway, play)   # (armed before the sync, so a build that ends during it starts the game once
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
        try:   # (the packages this start sets up: last_start_prepare compares)
            content_before = laststart.listing(marketplace(cfg))
        except (OSError, UnicodeError):
            content_before = None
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
            raise chapterpack.PackError("%s was not found: check Settings" % buildtarget.exe_name())
        if _v014_fork(cmd[0]):   # (no --app.user_root: the game's file decides where its saves are, and the
            # chapters and DLC go where the game reads them)
            try:   # (a copy updated by hand: its saves stay where these tools have had them)
                gamesettings.keep_save_place(cmd[0], cfg["content_root"])
            except (OSError, gamesettings.SettingsError):
                pass   # (said below)
            eff, why, wanted = gamesettings.save_place(cmd[0])
            eff = os.path.abspath(eff)
            if os.path.normcase(eff) != os.path.normcase(os.path.abspath(cfg["content_root"])):
                raise chapterpack.PackError(
                    "the game was not started: the game reads its saves from %s (%s), but the Mod Loader "
                    "uses %s: choose the game again in Settings, or set the save folder in Game settings%s" % (
                        eff, os.path.basename(gamesettings.config_path(cmd[0])), cfg["content_root"], " (nothing can be written in %s: put OpenHoD in a folder you can write in, "
                        "not in Program Files)" % wanted if why == "notwritable" else ""))
        env = start_env(st["env"])
        i_env, i_args = instances.play_extras(instances.settings(_load), cfg["exe"])   # (instance 1: device, pad)
        env.update(i_env)
        fork = bool(cmd) and _v014_fork(cmd[0])
        if cmd and buildtarget.is_program(cmd[0]):
            cmd = cmd + i_args
            if fork:   # (the fork's log where the loader finds it, and its start is marked as the Mod Loader's)
                log_dir = os.path.join(DATA, "game_logs", "1")
                os.makedirs(log_dir, exist_ok=True)
                cmd = cmd + _fork_start_args(log_dir)
                instances.launcher_env(env)
                forkinstall.stamp_tools_dir(os.path.dirname(os.path.abspath(cmd[0])))   # (F6's "Open HoD Tools")
        fork_online = FORK_ONLINE.take()   # (the fork online panel's choice for this start; a plain Play: offline)
        if fork:
            if fork_online.get("mode", "off") == "off":
                # (the game goes by its own Online page's saved choice; a start into a chapter and a kit's never do)
                if play or TEST_API_ACCESS[0]:
                    cmd = cmd + FORK_ONLINE.off_args()
                else:
                    fork_online = FORK_ONLINE.plain()
            else:
                cmd = cmd + forkonline.start_args(fork_online)   # (--hod.*: this start only, F7_ONLINE.md §8)
            forkonline.start_env(None if fork_online.get("saved") else fork_online, env)   # (and HOD_ONLINE/JOIN/PORT/NAME for F7.2 builds, until F7.4)
        _LAST_START.update(cmd=list(cmd), env=dict(st["env"]), exe=cfg["exe"], content_root=cfg["content_root"],
                           act=list(act), proc=None)
        if play and fork and fork_online.get("mode", "off") != "off":
            raise chapterpack.PackError("the game was not started: direct play is offline (the online panel's choice is set)")
        last_rec, last_note = last_start_prepare(cfg, st, cmd, content_before, anyway, began) if fork else (None, "")
        if last_note:
            st["save_notes"] = list(st.get("save_notes") or []) + [last_note]
        if play or (fork and directplay.api_route(cmd[0])):
            # (with read and control tokens this process keeps: a later Start into a chapter is a stage.play; on an
            # OpenHoD build serving game API 6 every start comes here, and the start check, the mods' status and live
            # settings go through the API, never a process handle: T-modloader-openhod-api)
            play = play or {}
            proc = directplay.start(cmd, env, play.get("chapter"), play.get("character"), play.get("difficulty"),
                                    start_fn=procs.start_detached, cwd=gamepaths.launch_cwd(cmd))
        else:
            proc = procs.start_detached(cmd, cwd=gamepaths.launch_cwd(cmd), env=env)   # (outlives the loader, and HoD Tools.exe)
        _LAST_START["proc"] = proc
        if last_rec:
            why = laststart.write(gamepaths.game_exe(cfg["exe"]) or cfg["exe"], last_rec)
            if why:
                print("the last start's record was not written: " + why, flush=True)
        if fork:
            _GAME_EXIT.clear()
            _watch_exit(proc, instances.game_log(os.path.join(DATA, "game_logs", "1")),
                        exe=gamepaths.game_exe(cfg["exe"]) or cfg["exe"])
            # (its live link, \\.\pipe\hodfork-1: online state, notices; fork online panel)
            FORK_ONLINE.started(1, fork_online, env.get("HOD_LAUNCH_ID", ""), lambda p=proc: p.poll() is None)
        HODMODS.after_start(cfg, act, procs.find_pid)
        loud = no_pefile_note(cfg)
        if loud:
            print("WARNING: " + loud, flush=True)
        # (keep the loader open only for mods it puts in while the game runs: values for game modules or their code
        # libraries, at each stage start; a mod that goes in as the game starts needs nothing more from it)
        told = [m for m in act if not m.get("built_in")]   # (the player's mods; not what is part of the game)
        stay = [m["title"] for m in told if m["check"]["plan"].get("modules") or m["check"]["plan"].get("early_lib")
                or (m["check"]["plan"].get("stage_time") and getattr(HODMODS.session, "stage_limits", True))
                or m["check"]["plan"].get("survival_arena")]   # (stage_time: only while a chapter has its own time
        # limit; Enhanced Level Editor Features carries it for every start since 2026-12-06)
        _launch_set(state="starting", alert=loud, msg="starting the game: your chapters are checked once it reaches its main menu" +
                    (" (game mods: %s%s)" % (", ".join(m["title"] for m in told),
                                             "; keep the Mod Loader open while you play: it puts %s in as stages load"
                                             % ", ".join(stay) if stay else "") if told else "") +
                    "".join("; %s is off for this start: %s" % (chapterpack.NEEDABLE_HODMODS.get(f, f),
                            "its game mod also needs a feature that is off" if f in also else
                            "this OpenHoD build doesn't run it" if hodmods.Mods.fork_runs_behaviour(cfg) else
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


TEST_API_ACCESS = [None]   # (--test-api-access FOLDER: Game-sense kits only; None = the endpoint is off)


def test_api_access(req):
    """/api/test/api_access {file, levels}: TEST ONLY (T-sense-fork-api-items-lobby). Writes the client access file
    (openhodapi.write_access: instance, launch id, the tokens of `levels`) of the OpenHoD game this Mod Loader started
    with tokens, so a Game-sense kit that starts its games through the Mod Loader (setup launch_by modloader) can use
    the game API. Off unless the Mod Loader was started with --test-api-access FOLDER, and then only into a file inside
    that folder (the kit's run folder); POSTs come from this PC only (Handler.do_POST)."""
    from hodlib import openhodapi
    root = TEST_API_ACCESS[0]
    if not isinstance(req, dict):
        raise ValueError("the body is {file, levels}")
    if not root:
        raise PermissionError("the test access endpoint is off (start the Mod Loader with --test-api-access FOLDER)")
    path = os.path.abspath(str(req.get("file") or ""))
    if not req.get("file") or os.path.normcase(os.path.commonpath([root, path])) != os.path.normcase(root) or path == root:
        raise ValueError("the access file must be inside %s" % root)
    levels = req.get("levels") or ["read"]
    if not isinstance(levels, list) or any(lv not in directplay.GRANTS for lv in levels):
        raise ValueError("levels is a list of %s" % "/".join(directplay.GRANTS))
    inst = req.get("instance", 1)   # (2 up: Start Instance n's game, its own tokens: launch_instance)
    if isinstance(inst, bool) or not isinstance(inst, int) or not 1 <= inst <= 6:
        raise ValueError("instance is 1-6")
    sess = directplay.session(inst)
    proc = sess.get("proc")
    if not proc or proc.poll() is not None or not sess.get("tokens"):
        raise ValueError("no game started from here with the game API is running (instance %d)" % inst)
    openhodapi.write_access(path, sess["instance"], sess["launch_id"], sess["tokens"], levels)
    return {"ok": True, "file": path, "levels": levels, "pid": getattr(proc, "pid", None)}


def _api_readers():
    """The start check's three reads of an OpenHoD game this process started (game API 6, directplay.client's read
    token), never a process handle: (running(), entries() -> [(chapter, stage)], screen() -> the presence value
    (0 title, 2 main menu, 3 Single Player, 4 stage, 6 chapter select, 7 lobby) or None, close())."""
    from hodlib import openhodapi
    st = {"c": None}

    def close():
        c, st["c"] = st["c"], None
        if c is not None:
            try:
                c.close()
            except (OSError, ConnectionError):
                pass

    def call(name):
        for _ in range(2):   # (a pipe that closed is opened again once)
            try:
                if st["c"] is None or getattr(st["c"], "closed", False):
                    close()
                    st["c"] = directplay.client("read", timeout=5.0, name="hodtools-loader-check")
                return st["c"].call(name)
            except (openhodapi.ApiError, ConnectionError, TimeoutError, OSError):
                close()
        return None

    def entries():
        return [(int(e["chapter"]), str(e["stage"])) for e in call("stage.list") or []
                if isinstance(e, dict) and isinstance(e.get("chapter"), int) and e.get("stage")]

    def screen():
        p = (call("game.scene") or {}).get("presence")
        return None if p is None else int(p)
    return directplay.running, entries, screen, close


def _dev_readers(exe_name):
    """The start check's reads of the game's memory (dev_unlock_lib, VM_READ): the older PC build and OpenHoD builds before
    game API 6."""
    import dev_unlock_lib   # (reads the running game's memory; tools/ is on the path)

    def running():
        try:
            dev_unlock_lib.find_pid(exe_name)
            return True
        except (Exception, SystemExit):   # noqa: BLE001  (find_pid exits when the game isn't there)
            return False

    def entries():
        try:
            return dev_unlock_lib.stage_list(exe_name)
        except (Exception, SystemExit):   # noqa: BLE001  (not built yet: the title screen)
            return []
    return running, entries, lambda: _lobby_screen(exe_name), lambda: None


def _watch_launch(cfg, expect, limit=900, every=2.0, hold=20.0):
    """After the start: our package folders still there, and every installed chapter in the game's own list."""
    want = {s: e["title"] for e in expect for s in e["stages"]}
    # The game lists the base chapters first and adds the DLC ones a moment later. The list is complete once it has
    # every installed official chapter and holds still for a few looks. An official package the game drops or can't
    # load would never come, so a list still short of one is complete once it has held still for `hold` seconds (and,
    # without official DLC chapters, after half that: character and music packs add none).
    official = {p["folder"]: {s["stage"].lower() for s in p["stages"]} for p in packages(cfg) if p["kind"] == "official"}
    every_official = set().union(*official.values())
    quiet, patient = (2 if every_official else max(2, int(hold / 2 / every))), max(2, int(hold / every))
    mk, t0 = marketplace(cfg), time.time()   # (_watch_loop: title_t0 = when the base chapters were first in the list)
    exe_name = gamepaths.game_exe(cfg.get("exe")) or buildtarget.exe_name()   # (never the launcher; its full path: never another install's game)
    proc = _LAST_START.get("proc") if directplay.api_route(exe_name) else None
    if directplay.api_route(exe_name):   # (OpenHoD with game API 6: read only through the API of a game started here)
        if not directplay.running():
            code = proc.poll() if proc is not None else None
            if code is not None and not game_running():   # (over before this first look; another one may run, which is not ours)
                return _launch_set(state="error", msg=_closed_text(code))
            return _launch_set(state="ok", missing=[], found=[],
                               msg="the game is running, started outside the Mod Loader: chapters not checked (an "
                                   "OpenHoD game is read only through the game API of a game started here)")
        is_running, read_entries, read_screen, done = _api_readers()
    else:
        is_running, read_entries, read_screen, done = _dev_readers(exe_name)
    try:
        return _watch_loop(expect, want, official, every_official, quiet, patient, mk, t0, limit, every,
                           is_running, read_entries, read_screen, proc.poll if proc is not None else lambda: None)
    finally:
        done()


def _closed_text(code):
    return "the game closed as it started (exit code %s): its log is in Game settings" % (
        code if 0 <= code < 0x10000 else "0x%08X" % (code & 0xFFFFFFFF))


def _left_out_text(log):
    """What the page says about modules the game could not run in this start ('' for none)."""
    out = proxylog.modules_left_out(log)
    if not out:
        return ""
    return ("%d character or enemy module%s of your mods could not be loaded and %s missing in this start: %s%s. The other "
            "mods work. The whole reason is in the game's log (Game settings)" % (
                len(out), "" if len(out) == 1 else "s", "is" if len(out) == 1 else "are",
                "; ".join("%s (%s)" % (n, w) for n, w in out[:3]), "; …" if len(out) > 3 else ""))


def _watch_loop(expect, want, official, every_official, quiet, patient, mk, t0, limit, every, is_running,
                read_entries, read_screen, ended=lambda: None):
    """ended() -> the exit code of a game started here (OpenHoD, which never starts through another program), else None."""
    seen, last, same, title_t0 = False, None, 0, None
    while time.time() - t0 < limit:
        time.sleep(every)
        running = is_running()
        if not running:
            if seen:
                return _launch_set(state="closed", msg="the game was closed before its chapter list was ready: chapters not checked")
            code = ended()
            if code is not None:
                return _launch_set(state="error", msg=_closed_text(code))
            if time.time() - t0 > 180:   # (a first start can run a setup step before the game itself)
                return _launch_set(state="error", msg="the game did not start within 3 minutes (see its window or logs)")
            continue
        seen = True
        gone = [e for e in expect if not os.path.isdir(os.path.join(mk, e["name"]))]
        if gone:
            return _launch_set(state="error", missing=[s for e in gone for s in e["stages"]], found=[],
                               msg="the game deleted %s as it started (a build that removes DLC it did not build): close it, "
                                   "install them again here, then start the game from here" % ", ".join(e["title"] for e in gone))
        entries = read_entries()
        names = {n.lower() for _, n in entries}
        # The list is judged only from the main menu on (LOBBY_SCREEN 2+): at the title the game may still be adding the
        # DLC chapters and a list that holds still there is not the whole one. (A screen that can't be read: as before.)
        screen = read_screen()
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
        out = _left_out_text(instances.game_log(os.path.join(DATA, "game_logs", "1"))) if _LAST_START.get("proc") else ""
        found = [s for s in want if s.lower() in names]
        missing = [s for s in want if s.lower() not in names]
        if missing:
            return _launch_set(state="error", missing=missing, found=found,
                               msg="not in the game's chapter list: %s. Close the game, install them again here, then start "
                                   "it from here%s" % (", ".join("%s (%s)" % (want[s], s) for s in missing), note) + (". " + out if out else ""))
        if out:
            return _launch_set(state="error", missing=[], found=found, msg=out + note)
        return _launch_set(state="ok", missing=[], found=found,
                           msg=(("all %d of your chapters are in the game" % len(found)) if found else
                                "the game is running (no chapters of yours installed)") + note)
    _launch_set(state="timeout", msg="the game did not reach its main menu within 15 minutes: chapters not checked")


def state(running=None, sync=True):
    cfg = config()
    st = {"configured": bool(cfg.get("exe") and cfg.get("content_root")), "config": cfg, "max_stages": max_stages(),
          "top_chapter": top_chapter(),
          "reserved": RESERVED, "base": BASE_CHAPTERS, "game_running": game_running() if running is None else running,
          "runtime": msruntime.problem(cfg.get("exe")),   # (Microsoft's C++ runtime: '' or what is missing)
          "starts_online": FORK_ONLINE.plain(),   # (what a plain Start does by the game's own Online page)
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
    st["dlc_names"] = dlc_names_view(cfg) if st["configured"] else {"wrong": [], "done": []}
    st["bad_headers"] = bad_headers(cfg) if st["configured"] else []   # (the page's Start offers to put them right)
    st["dlc_diag"] = {}   # why an official package isn't seen: {number: {code, title, text}} (hodlib/dlcdiag.py)
    if st["configured"]:
        try:
            st["dlc_diag"] = {str(n): d for n, d in dlcdiag.diagnose(cfg["exe"], cfg["content_root"], game_data_dir(cfg)).items()}
        except Exception as e:  # noqa: BLE001  (a diagnosis that fails never stops the page; its codes are left out)
            st["dlc_diag"] = {"error": str(e)}
    if st["configured"]:   # cloned enemies' modules and the HoD proxy next to the game (also after installs/removals)
        from hodlib import enemyclone, enemyproxy, relocmodule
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
        # layout, and the guest addresses the installed chapters' modules use; "any_layout": the layout of modules that
        # run at any address, "any_address": whether this game takes them)
        try:   # (host libraries built on this PC: a build in the cache or being built is a note, not a problem)
            p["problems"], em_notes = host_library_notes(cfg, p)
        except Exception:  # noqa: BLE001  (never stops the page: the problems stay as they are)
            traceback.print_exc()
            em_notes = []
        st["enemy_modules"] = {"problems": p["problems"], "notes": em_notes, "profile": p["profile"], "layout": enemyclone.LAYOUT,
                               "any_layout": relocmodule.LAYOUT, "any_address": enemyproxy.any_address_ok(cfg["exe"]),
                               "installed": [module_entry(f, i) for f, i, _ in p["modules"]]}
        try:   # (every installed package's modules for this game, used or not: what finalize checks a new one against)
            st["enemy_modules"]["present"] = [
                module_entry(f, i) for f, i, _ in enemyproxy.package_modules(marketplace(cfg), p["profile"])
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
    st["last_mods"] = last_mods_on()   # (Settings: OpenHoD started without HoD Tools runs its last start's mods)
    st["overlay_style"] = {"style": overlaystyle.clean(_load("config.json", {}).get("overlay_style")),   # (Settings > Overlay text)
                           "fonts": overlaystyle.FONTS, "defaults": overlaystyle.default_style(),
                           "min": overlaystyle.PCT_MIN, "max": overlaystyle.PCT_MAX}
    st["save_backups"] = {"keep": savebackups.keep_count(DATA), "folder": savebackups.folder(DATA),
                          "count": len(savebackups.automatic(DATA))}   # (the backups made before each start)
    st["loader_notes"] = LOADER_NOTES[-20:]   # (the page's banner: renderLoaderNotes)
    if not st["configured"]:
        st["setup"] = setup_view()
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
    st["built_in_mods"] = sorted(m["id"] for m in mods_now if m.get("built_in"))   # (part of the game: no need of them is told)
    try:   # (which of them must be the same on every PC of an online room, and why)
        match = modrules.rules(mods_now, game_data_dir(cfg))
        for x in st["hodmods"]:
            x["match"] = {k: match[x["id"]][k] for k in ("must", "why", "characters")} if x.get("id") in match else None
    except Exception:  # noqa: BLE001  (a mark on the page only: a start works it out again)
        traceback.print_exc()
    pk = packages(cfg)
    try:
        st["script_limit"] = script_limit(cfg, HODMODS.active(mods_now), pk)
    except Exception:  # noqa: BLE001  (a warning only: never stops the page)
        traceback.print_exc()
        st["script_limit"] = None
    used = {p["package"] for p in pk}
    installed = {}   # loader mod id -> package entry
    for p in pk:
        if p["kind"] == "mod" and p["mod"] and p["mod"].get("loader_id"):
            installed[p["mod"]["loader_id"]] = p
    chapters_used = {s["chapter"] for p in pk for s in p["stages"] if isinstance(s["chapter"], int) and 1 <= s["chapter"] <= top_chapter()}
    last_slot = max(TOP_CHAPTER, toolcaps.room(len(chapters_used) + RESERVED, _game(cfg)))
    slots = [{"chapter": c, "entries": []} for c in   # (33 and up: shown when used; past the list's end only those)
             list(range(1, last_slot + 1)) + sorted(c for c in chapters_used if c > last_slot)]
    slot_of = {s["chapter"]: s for s in slots}
    for c in range(1, BASE_CHAPTERS + 1):
        slots[c - 1]["entries"].append({"kind": "base", "title": "Base game chapter %d" % c})
    stage_count = BASE_CHAPTERS
    for p in pk:
        for s in p["stages"]:
            stage_count += 1
            e = {"kind": p["kind"], "title": p["title"], "package": p["package"], "folder": p["name"]}
            if p["kind"] == "mod" and p["mod"]:
                e["mod_id"] = p["mod"].get("loader_id")
            if s["chapter"] in slot_of:
                slot_of[s["chapter"]]["entries"].append(e)
    for c in range(BASE_CHAPTERS + 1, RESERVED + 1):
        if not slots[c - 1]["entries"]:
            slots[c - 1]["entries"].append({"kind": "reserved", "title": "Official DLC chapter %d (not installed)" % c,
                                            "package": dlcdiag.CHAPTER_PACKAGES.get(c)})
            stage_count += 1
    if not slots[chapterpack.EDITOR_CHAPTER - 1]["entries"]:   # (taken by the editor's test copy while it is installed)
        slots[chapterpack.EDITOR_CHAPTER - 1]["entries"].append(
            {"kind": "editortest", "title": "Kept for the level editor's Play (package %d)" % chapterpack.EDITOR_PACKAGE})
        stage_count += 1   # (no mod can have it: count it like the official DLC's kept slots)
    out_mods, here_dlc = [], officialdlc.folders(marketplace(cfg)) if mods else {}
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
            try:
                info["rom_needs"] = ownrom.pack_status(m["path"])
            except Exception as e:  # noqa: BLE001  (one damaged chapter never takes the whole page down)
                info.update(ok=False, error="its enemies can't be read (%s)" % e)
        if info["ok"] and (st.get("enemy_modules") or {}).get("profile"):   # (its enemies' libraries: built on this PC)
            need = enemies_to_build(m["path"], st["enemy_modules"]["profile"])
            if need:
                info["to_build"] = need
        for d in info.get("needs_game_dlc") or []:   # (the DLC its art comes from: is it here)
            d["have"] = d["package"] in here_dlc
        p = installed.get(m["id"])
        # (installed, but its file was made again since: Install puts the new one in at the same numbers)
        info["replaced"] = bool(p and info["ok"] and _update_ready(info, p["mod"], p["folder"], (st.get("enemy_modules") or {}).get("profile")))
        info["installed"] = {"chapter": p["stages"][0]["chapter"] if p["stages"] else 0, "package": p["package"],
                             "stages": len(p["stages"])} if p else None
        out_mods.append(info)
    stage_names = {s["stage"].lower() for p in pk for s in p["stages"]}
    # (the numbers online play sees first, above the official DLC's: 17-31, then 1-16; then those that still show a
    # name of their own, 32-63; then 64-99)
    on = chapterpack.ONLINE_PACKAGES
    safe = set(customenemies.PREFERRED_PACKAGES)   # (custom enemies take these first: ordinary levels take them last)
    last_number = max(MAX_PACKAGES, toolcaps.room(max(len(used), chapterpack.TEXT_PACKAGES) if len(used) > 99 else len(used), _game(cfg)))
    order = [n for n in range(17, on + 1) if n not in safe] + [n for n in range(1, 17) if n not in safe] + \
        sorted(safe, reverse=True) + list(range(on + 1, chapterpack.NAMED_PACKAGES + 1)) + \
        list(range(chapterpack.NAMED_PACKAGES + 1, min(199, last_number) + 1)) + \
        list(range(chapterpack.TEXT_PACKAGES + 1, last_number + 1)) + \
        list(range(200, min(chapterpack.TEXT_PACKAGES, last_number) + 1))   # (200-255 last: game mods and music packs need a
    # number whose text bank an id can name)
    free = [n for n in order if n not in used and n not in OFFICIAL_PACKAGES
            and n != chapterpack.EDITOR_PACKAGE and ("stage%02d_00" % n) not in stage_names]
    low = [n for n in free if n <= chapterpack.NAMED_PACKAGES]
    if low and not any(p["kind"] == "titles" for p in pk) and not wide_text_banks(cfg):
        free.remove(low[-1])   # (the last free number below 64 is kept for the titles package a chapter in 64-99 needs:
                               # titlepack.py, F4)
    st.update(slots=slots, mods=out_mods, stage_count=stage_count, free_packages=free)
    st["music_packs"] = music_state(cfg, pk)
    # (the conflict view: what the game mods that are on, and the installed music packs, both touch; informational
    # only, it never blocks Start: modloader/conflicts.py)
    try:
        st["overlaps"] = conflicts.overlaps([m for m in mods_now if not m.get("built_in")], stack_now, st["music_packs"])
    except Exception as e:  # noqa: BLE001  (informational: never stops the page)
        st["overlaps"] = {"pairs": [], "count": 0, "refused": 0, "notes": ["mods could not be compared (%s)" % e]}
    try:   # (mod profiles: named sets of game mods; an unreadable file shows none)
        st["profiles"] = _profiles_shown(cfg, mods_now)
    except Exception as e:  # noqa: BLE001
        st["profiles"] = {"profiles": [], "current": None, "ext": profiles.EXT, "error": str(e)}
    try:   # (the Survival arena game mod's row: the installed chapters that are arenas, and the player's pick)
        st["survival_arenas"] = None if hodmod.fork_survival_chapters(cfg.get("exe")) else survivalarena.loader_state(marketplace(cfg), DATA)
    except Exception:  # noqa: BLE001  (unreadable folders: the row shows no picker)
        st["survival_arenas"] = None
    try:   # (an estimate: whatever goes wrong in it must not take the rest of the page's state with it)
        st["sound"] = sound_state(cfg, pk, out_mods)
    except Exception:  # noqa: BLE001
        st["sound"] = None
    try:   # (an OpenHoD build with heap-grow: its sound and object memory grow by themselves, no budget or size to set)
        from hodlib import enemyproxy
        st["heap_grows"] = bool(cfg.get("exe")) and enemyproxy.heap_grows(gamepaths.game_exe(cfg["exe"]) or cfg["exe"])
    except Exception:  # noqa: BLE001
        st["heap_grows"] = False
    st.update(packages=package_table(pk, stage_names, last_number), other_dlc=other_dlc(pk), max_packages=last_number,
              named_packages=last_number if any_chapters(cfg) else chapterpack.NAMED_PACKAGES, any_chapters=any_chapters(cfg), online_packages=chapterpack.ONLINE_PACKAGES,
              editor_chapter=chapterpack.EDITOR_CHAPTER, editor_package=chapterpack.EDITOR_PACKAGE,
              custom_enemy_packages=[n for n in customenemies.SAFE_PACKAGES + tuple(range(100, last_number + 1))
                                     if customenemies.can_hold(n)],   # (levels with custom enemies fit only these)
              custom_enemy_preferred=list(customenemies.PREFERRED_PACKAGES),   # (tried first; ordinary levels: last)
              custom_enemy_any_name=customenemies.any_names(),   # (the game takes any record name: every level fits them all)
              custom_enemy_packages_text=customenemies.packages_text(),
              official_names={str(n): t for n, t in gamepaths.OFFICIAL_NAMES.items()},
              # numbers another package's stage name takes (an install at NN is named stageNN_00)
              blocked_numbers=sorted({n for p in pk for s in p["stages"]
                                      for n in [pkgnum.parse(s["stage"].lower()[5:-3])]
                                      if n and n != p["package"] and s["stage"].lower() == "stage%02d_00" % n}))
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


def package_table(pk, stage_names, last=MAX_PACKAGES):
    """Every package number 1-`last`: what uses it (two packages on one number are marked shared), or that the official
    DLC keeps it, or that another package's stage name blocks it, or that it is free. Numbers outside that last."""
    by_number = {}
    for p in pk:
        by_number.setdefault(p["package"], []).append(p)
    rows = []
    for n in list(range(1, last + 1)) + sorted(k for k in by_number if not 1 <= k <= last):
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
# Official DLC installed from a renamed file: its folder has that name. An OpenHoD build with officialdlc.FEATURE plays it as it is;
# the page offers to give it its own name for other programs, and the way back. DLC_NAMES holds what the player did:
# {"done": [{number, title, folder, name, content}] renamed here, "leave": [content folder + name] they want left as it is}.
DLC_NAMES = "dlc_names.json"


def _dlc_names():
    v = _load(DLC_NAMES, {})
    v = v if isinstance(v, dict) else {}
    done = [e for e in v.get("done") or [] if isinstance(e, dict) and all(isinstance(e.get(k), str) for k in ("folder", "name", "content"))]
    return {"done": done, "leave": [x for x in v.get("leave") or [] if isinstance(x, str)]}


def dlc_names_view(cfg):
    """{"wrong": the DLC folders that could get their own name, "done": those renamed here and still so}, of this content folder."""
    try:
        if not forkstamp.fork_has_feature(cfg["exe"], officialdlc.FEATURE):
            return {"wrong": [], "done": []}   # (a build before it would unpack the renamed file a second time)
        mk, st = marketplace(cfg), _dlc_names()
        here = os.path.normcase(os.path.abspath(mk))
        return {"wrong": [e for e in officialdlc.wrong_names(mk) if os.path.join(here, e["folder"]) not in st["leave"]],
                "done": [e for e in st["done"] if e["content"] == here and not e.get("seen") and
                         os.path.isdir(os.path.join(mk, e["name"])) and not os.path.lexists(os.path.join(mk, e["folder"]))]}
    except OSError:
        return {"wrong": [], "done": []}


def dlc_names_api(action, req, cfg):
    """rename {folders}: those get their own names; back {folders}: their old ones again (also after "seen"); leave {folders}: not
    offered again; seen: the note about renamed ones goes away. -> {"changed": [title], "problems": [text]}."""
    if action not in ("rename", "back", "leave", "seen"):
        raise chapterpack.PackError("unknown action %s" % action)
    mk, hd, st = marketplace(cfg), headers_dir(cfg), _dlc_names()
    here = os.path.normcase(os.path.abspath(mk))
    asked = req.get("folders")
    picked = lambda es: [e for e in es if not isinstance(asked, list) or e["folder"] in asked]   # noqa: E731
    out = {"changed": [], "problems": []}
    if action == "seen":
        for e in st["done"]:
            if e["content"] == here:
                e["seen"] = True
        _store(DLC_NAMES, st)
        return out
    if action == "leave":
        st["leave"] += [os.path.join(here, e["folder"]) for e in picked(officialdlc.wrong_names(mk))]
        _store(DLC_NAMES, st)
        return out
    _need_game_closed()
    if action == "rename" and not forkstamp.fork_has_feature(cfg["exe"], officialdlc.FEATURE):
        raise chapterpack.PackError("this OpenHoD build knows its DLC by the folder names: update it first")
    for e in picked(officialdlc.wrong_names(mk) if action == "rename" else [x for x in st["done"] if x["content"] == here]):
        others = [x for x in st["done"] if (x["content"], x["folder"]) != (here, e["folder"])]
        renamed = action == "rename"
        now, then = (e["folder"], e["name"]) if renamed else (e["name"], e["folder"])
        if renamed:   # (written down before the folder is touched: whatever happens then, the way back is known)
            _store(DLC_NAMES, dict(st, done=others + [dict(e, content=here)]))
        try:
            officialdlc.rename(mk, hd, now, then)
        except (OSError, ValueError) as err:
            out["problems"].append("%s: %s" % (e.get("title") or now, err))
            _store(DLC_NAMES, st)
            continue
        st["done"] = others + ([dict(e, content=here)] if renamed else [])
        _store(DLC_NAMES, st)
        out["changed"].append(e.get("title") or now)
    return out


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
    """(2026-12-05) A chapter whose enemies are drawn from the player's ROM installs only once that ROM is on this PC. What isn't yet is taken
    from the copies linked in Settings > Your games."""
    if man.get("needs_rom"):
        from hodlib.scratch import ownrom
        ownrom.pack_take_linked(path)
        why = ownrom.pack_refusal(path, title)
        if why:
            raise chapterpack.PackError(why)
    why = _tile_roms(man)   # (before anything changes: the install would stop half way)
    if why:
        raise chapterpack.PackError("%s needs %s" % (title, why))


def _tile_roms(man):
    """What a chapter whose tiles or far background are drawn from the player's ROMs (hodlib/romtiles.py) lacks on this PC, or ""."""
    miss = [str(r.get("name") or r.get("game")) for r in man.get("needs_roms") or [] if r.get("have") is False]
    return "your own %s ROM%s for its tiles: choose %s with \"Pick ROM…\" on its card first" % (
        " and ".join(miss), "s" if len(miss) > 1 else "", "them" if len(miss) > 1 else "it") if miss else ""


def _rom_trouble(m):
    """Why a chapter of the list (a row of state()) can't go in for want of the player's ROM, or "": one that is linked in Settings > Your
    games is taken from there by Install."""
    miss = [n for n in m.get("rom_needs") or [] if not n["ready"] and not n.get("linked")]
    if miss:
        labels = sorted({n["label"] for n in miss})
        return "it needs your own %s for its enemies: choose %s with \"Choose your copy…\" on its card first" % (" and ".join(labels), "them" if len(labels) > 1 else "it")
    why = _tile_roms(m)
    return "it needs " + why if why else ""


def _need_game_files(cfg, path, title):
    """A chapter whose layers are made from the player's own game and DLC (hodlib/gamelinks.py) goes in only when those are here."""
    try:
        with ziputil.SafeZip(path) as z:
            links = gamelinks.read(z)
            why = links.trouble(z, gamelinks.Game(marketplace(cfg), game_data_dir(cfg))) if links else ""
    except (gamelinks.LinkError, zipfile.BadZipFile, OSError) as e:
        why = str(e)
    if why:
        raise chapterpack.PackError("%s can't be installed: %s" % (title, why))


def chapter_rom(mod_id):
    """A chapter's card's "Choose your copy…": the player picks their ROM (the system's dialog) and the files its
    enemies use are taken from it into this PC's store (hodlib/scratch/ownrom.py). The copy is linked in Settings > Your games too, so no
    other chapter asks for it. -> {ready: Install can go on, next?: the label of another game it still needs, cancelled?}"""
    from hodlib import dumps, gamelibrary
    from hodlib.scratch import ownrom
    e = find_mod(mod_id)

    def missing():
        st = ownrom.pack_status(e["path"], look=True)
        return [n for n, s in zip(ownrom.pack_needs(e["path"]), st) if not s["ready"] and not s["linked"]]
    needs = missing()
    if not needs:
        return {"ok": True, "ready": True}
    label = needs[0]["label"]
    p = browse("rom:" + str(needs[0]["kind"]))
    if not p:
        return {"ok": True, "cancelled": True}
    if p.lower().endswith(".exe") and needs[0]["kind"] in dumps.COLLECTION_KINDS:   # (typed: the dialog doesn't offer one)
        raise chapterpack.PackError("%s: a Steam collection doesn't do for enemies: they need the ROM file" % label)
    for n in needs:
        if n["label"] == label:
            try:
                with ownrom._TAKING:   # (an Install may be taking the same enemy's files)
                    ownrom.take(n["own"], p)
            except ownrom.RomError as ex:
                raise chapterpack.PackError("%s: %s" % (label, ex))
    gamelibrary.of(ownrom.DATA_DIR).link_quietly(p, needs[0]["kind"])
    left = missing()
    return {"ok": True, "ready": not left, **({"next": left[0]["label"]} if left else {})}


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


def module_entry(folder, info):
    """An installed package's enemy module (enemyproxy.package_modules) as the page and module_refusal compare it."""
    from hodlib import enemyproxy
    return {"name": info["name"], "image_base": "0x%08X" % info["image_base"], "package": os.path.basename(folder),
            "play": enemyproxy.is_play_copy(folder), **({"relocatable": True} if info.get("relocatable") else {})}


def module_entries(mods, prof, package):
    """A manifest's modules for `prof` as installed-module entries ({name, image_base, package, relocatable})."""
    return [{"name": str(m.get("name") or ""), "image_base": str(m.get("image_base") or ""), "package": package,
             **({"relocatable": True} if m.get("relocatable") is True else {})}
            for m in (mods or {}).get(prof) or [] if isinstance(m, dict)]


def lacking_modules(path, st):
    """The enemies of a .hodchapter without a library for the game in use on this PC (customenemies.pack_lacking_modules)."""
    prof = (st.get("enemy_modules") or {}).get("profile")
    return customenemies.pack_lacking_modules(path, prof, config().get("exe")) if prof else []


def cannot_make(path, st):
    """Why the enemies a .hodchapter lacks here can't be built here ("" when they can): one made from scratch, whose code no
    file brings (levelmodules.own_code)."""
    from hodlib import levelmodules
    prof = (st.get("enemy_modules") or {}).get("profile")
    return levelmodules.why_not(levelmodules.missing(levelmodules.of_pack(path), prof, exe=config().get("exe")), prof) if prof else ""


def needs_newer_game(man):
    """Why the game in use can't run a chapter's enemies made from scratch ("" when it can): they are data and script
    (hodlib/scriptenemies.py), which only a newer OpenHoD runs."""
    from hodlib import scriptenemies
    names = man.get("script_enemies") or []
    return "" if not names or scriptenemies.supported(config().get("exe")) else scriptenemies.NEEDS_GAME % names[0]


NOT_BUILT = ("%s %s built on this PC first: press Build enemies on the chapter's card (a few minutes each)")


def not_built(names):
    return NOT_BUILT % (", ".join(names[:5]) + (" and %d more" % (len(names) - 5) if len(names) > 5 else ""),
                        "must be" if len(names) == 1 else "must all be")


def enemies_to_build(path, prof):
    """What the page needs to know about a chapter's enemies without a library for the game `prof` here: {"names", "cannot":
    why the first one that can't be built here can't (or "")}."""
    from hodlib import levelmodules
    miss = levelmodules.missing(levelmodules.of_pack(path), prof, exe=config().get("exe"))
    if not miss:
        return None
    bad = levelmodules.why_not(miss, prof) or _kit_why(prof)
    again = levelmodules.again(miss)   # (only then in the answer: why they are built a second time)
    return {"names": [i["label"] for i, _ in miss], "cannot": bad,
            **({"again": again} if again else {})}


_KIT_WHY = {}   # {profile: (time, enemymodule.available's answer)}: the page asks every few seconds


def _kit_why(prof):
    from hodlib import enemymodule
    t, why = _KIT_WHY.get(prof, (0, ""))
    if time.time() - t > 10:
        why = enemymodule.available(prof)
        _KIT_WHY[prof] = (time.time(), why)
    return why


ENEMY_BUILD = {"thread": None, "id": "", "log": [], "error": "", "built": [], "started": 0}
_ENEMY_BUILD_LOCK = threading.Lock()


def build_enemies(mod_id):
    """Start building the libraries a listed chapter's enemies lack for the game in use (its page's Build enemies)."""
    from hodlib import enemyproxy, levelmodules
    cfg = _need_configured()
    e = find_mod(mod_id)
    prof = enemyproxy.runtime_of(cfg["exe"])[1]
    if not prof:
        raise chapterpack.PackError("the game in use runs no enemies with code of their own")
    its = levelmodules.of_pack(e["path"])
    with _ENEMY_BUILD_LOCK:
        t = ENEMY_BUILD["thread"]
        if t and t.is_alive():
            raise chapterpack.PackError("enemies are being built already: wait for them")
        ENEMY_BUILD.update(id=mod_id, log=[], error="", built=[], started=time.time())

        def run():
            try:
                ENEMY_BUILD["built"] = levelmodules.build(its, prof, marketplace(cfg), ENEMY_BUILD["log"].append,
                                                           exe=cfg["exe"])
            except Exception as ex:  # noqa: BLE001  (told on the page)
                ENEMY_BUILD["error"] = str(ex) or type(ex).__name__
        th = ENEMY_BUILD["thread"] = threading.Thread(target=run, daemon=True)
        th.start()
    return build_enemies_status()


def build_enemies_status():
    t = ENEMY_BUILD["thread"]
    return {"id": ENEMY_BUILD["id"], "running": bool(t and t.is_alive()), "log": ENEMY_BUILD["log"][-8:],
            "failed": ENEMY_BUILD["error"], "built": ENEMY_BUILD["built"],
            "seconds": int(time.time() - ENEMY_BUILD["started"]) if ENEMY_BUILD["started"] else 0}


class NeedsEnemies(chapterpack.PackError):
    """A start refused because of installed chapters whose enemies can't run in this game. .chapters: what the page asks
    about (Build and start / Start without them), one dict each (_unready). Every other start (online, the phone, a kit) shows
    the text as any refusal."""

    def __init__(self, text, chapters):
        super().__init__(text)
        self.chapters = chapters


def _unready(cfg, p, why, prof):
    """One installed chapter (packages()'s) that keeps the game from starting: {"id": its list entry's or "", "title", "chapter",
    "package", "folder", "kind": which take-out it needs, "why", "build": enemies_to_build's answer ("names" [] when its
    enemies are built and only the installed copy is old), None when its file can't be installed again}."""
    mid = str((p["mod"] or {}).get("loader_id") or "") if p["kind"] == "mod" else ""
    build, path = None, next((e.get("path") for e in _load("mods.json", []) if e["id"] == mid), None) if mid else None
    if path:
        try:
            chapterpack.read_manifest(path)
            build = enemies_to_build(path, prof) or {"names": [], "cannot": "", "kit": None}
        except (chapterpack.PackError, OSError):
            build = None
    return {"id": mid if path else "", "title": p["title"], "chapter": p["stages"][0]["chapter"] if p["stages"] else 0,
            "package": p["package"], "folder": p["name"], "kind": p["kind"], "why": why, "build": build}


def _need_enemies(cfg):
    """Refuse a start while an installed chapter's enemies can't run in this game (their stage would stop it): NeedsEnemies
    when each of those chapters can be taken out here, else a plain refusal."""
    from hodlib import enemyproxy
    try:
        plan = enemyproxy.plan(cfg["exe"], marketplace(cfg))
    except OSError:
        return   # (the sync says it)
    bad = sorted(d for d in plan.get("unusable") or () if not enemyproxy.is_play_copy(os.path.join(marketplace(cfg), d)))
    if bad:
        whys = {d: ((plan.get("why") or {}).get(d) or [d])[0] for d in bad}
        text = "the game was not started: %s%s. Or take that level out" % (
            whys[bad[0]], " (and %d more)" % (len(bad) - 1) if len(bad) > 1 else "")
        there = {p["name"]: p for p in packages(cfg) if p["kind"] in ("mod", "editor")}
        if any(d not in there for d in bad):   # (not a chapter of ours: nothing here can take it out)
            raise chapterpack.PackError(text)
        raise NeedsEnemies(text, [_unready(cfg, there[d], whys[d], plan.get("profile")) for d in bad])


def module_refusal(mods, em, skip=(), extra=(), play=False, lacking=()):
    """Why a chapter's enemy modules (its manifest's enemy_modules) can't run in this game ('' when they can): the
    rules of loader.js emRefusal, checked again here before anything changes. `em` is state()["enemy_modules"]
    (its "present" list: every installed package's modules for this game, used or not); `skip`: package folders that
    go out in the same change; `extra`: modules of the new installs before this one in the same change (as entries).
    The level editor's Play copy never counts, except with play=True: then only clashes with Play's copy are said
    (that copy is taken out, the next Play makes it again). A module that runs at any address clashes with none: its
    install gives it another name where it needs one (customenemies.local_name). lacking: the pack's enemies without a
    library for this game on this PC (lacking_modules)."""
    from hodlib import relocmodule
    prof = (em or {}).get("profile")
    if prof and lacking and not play:   # (each needs its module here, or its stage stops the game)
        return "its enemies are built on your own PC, and " + not_built(list(lacking))
    if not prof or not mods:
        return ""
    mine = mods.get(prof) or []
    if "present" in em and em["present"] is None and not play:
        return "the enemy modules of the installed chapters could not be listed just now: try again"
    for m in mine:
        label = m.get("name") or m.get("file") or "?"
        if not relocmodule.layout_ok(dict(m, profile=prof)):
            return "" if play else "its enemy module %s was built by another version of the tools: build it again" % label
        at = _hex(m.get("image_base"))
        if at is None or not m.get("name"):
            return "" if play else "its enemy module %s is damaged: build it again" % label
        if m.get("relocatable") and str(m["name"]).startswith("DLL_"):
            if not em.get("any_address"):
                return "" if play else "its enemy module %s needs a newer OpenHoD: update the game" % label
            continue
        for i in list(em.get("present") if em.get("present") is not None else em.get("installed") or []) + list(extra):
            if bool(i.get("play")) != play or i.get("package") in skip:
                continue
            same, iat = str(i["name"]).lower() == str(m["name"]).lower(), _hex(i["image_base"])
            if iat == at and not same and not (m.get("relocatable") or i.get("relocatable")):
                return ("its enemy %s needs the guest address 0x%08X, which %s (%s) uses: take that one out "
                        "first" % (m["name"], at, i["name"], i["package"]))
            if same and iat != at:
                return ("its enemy %s is also installed in %s, built for another guest address (%s): only one module per "
                        "enemy can load, so take that one out first, or install both from the same build"
                        % (m["name"], i["package"], i["image_base"]))
    return ""


def _is_installed(path, rec, folder):
    """Whether a .hodchapter / .hodmusic is the very file an install was made from. rec: the pack_sha256 in its mod.json. Tools
    before the settings counted (0.10.1 and older) recorded the plain hash: then the settings are compared with the install's,
    so a level doesn't ask for an update only because hashes count more now."""
    full, plain = modlist.pack_hash(path), modlist.pack_hash(path, settings=False)
    if rec == full != plain:
        return True
    return rec == plain and (not folder or modlist.same_settings(path, folder))


def _pack_replaced(entry, installed_mod, folder=None):
    """A list entry's file is not the one installed (_is_installed; folder: its package folder, None for a music pack): the
    pack was made again (the level editor's Export, a new version). Unknown (installed before hashes, a file that
    can't be read) counts as not replaced, except an entry that took another export's file (replace_entry: "swapped")."""
    rec = (installed_mod or {}).get("pack_sha256")
    if not rec:
        return bool(entry.get("swapped") and entry.get("ok") and entry.get("exists"))
    if not (entry.get("ok") and entry.get("exists")):
        return False
    try:
        return not _is_installed(entry["path"], rec, folder)
    except Exception:  # noqa: BLE001  (unreadable now: left as it is)
        return False


def _update_ready(entry, installed_mod, folder, prof=""):
    """An installed list entry whose file was made again, or whose enemies were built again after an update of HoD Tools
    (prof: the game's), and can go in at its numbers as it is (one with an enemy that can't be made here, or with the art of
    a DLC that isn't here, is left out: what is installed stays)."""
    from hodlib import levelmodules
    if any(not d.get("have") for d in entry.get("needs_game_dlc") or [] if isinstance(d, dict)):
        return False
    if _pack_replaced(entry, installed_mod, folder):
        return not (entry.get("to_build") or {}).get("cannot")
    return bool(prof and folder and entry.get("enemy_modules") and not entry.get("to_build") and
                levelmodules.newer_here(folder, levelmodules.of_pack(entry["path"]), prof))


def _pack_uuid(man, path):
    """A .hodchapter's level uuid as install() records it: its manifest's, else v5 of its pack hash (B2); "" when
    neither can be had."""
    if man.get("uuid"):
        return man["uuid"]
    try:
        return identity.migrate_hodchapter(modlist.pack_hash(path, settings=False))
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
# stage or boss music and no music-zone switches (B-loader-chapter-package-order). The older PC build only: OpenHoD reads
# the list to its end (B-fork-music-chapter-order).
def music_in_any_order(cfg):
    """Whether this game finds a chapter's music wherever its package stands in the list."""
    exe = cfg.get("exe")
    return bool(exe and forkstamp.is_fork(exe))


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
    slot = next((s for s in st["slots"] if s["chapter"] == chapter), {"entries": []})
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
    _need_game_files(cfg, e["path"], (current or {}).get("title") or man.get("title") or mod_id)
    twin = same_level_installed(packages(cfg), _pack_uuid(man, e["path"]), mod_id)
    if twin:   # (one uuid is one level: two installs of it would be two chapters of one thing, §4)
        raise chapterpack.PackError("this level is installed already as %s (chapter %s): one level is installed once, "
                                    "so take that one out first" % (twin["title"], twin["chapter"]))
    own_folder = {p["name"] for p in packages(cfg) if moving and p["kind"] == "mod" and (p["mod"] or {}).get("loader_id") == mod_id}
    why = needs_newer_game(man) or cannot_make(e["path"], st) or module_refusal(man.get("enemy_modules"), st.get("enemy_modules"), own_folder,
                                                       lacking=lacking_modules(e["path"], st))   # (a move reinstalls from
    # the pack file, which may have been made again since)
    if why:   # (before anything changes: its stage, or an installed chapter's, would stop the game)
        raise chapterpack.PackError("this level can't be installed here: %s" % why)
    gone_dlc = customenemies.missing_dlc(man.get("custom_enemy_bases") or [], marketplace(cfg))
    if gone_dlc:   # (before anything changes: Play's copy may be taken out below)
        raise chapterpack.PackError("this level has custom enemies made from enemies of %s, which is not installed"
                                    % " and ".join(gone_dlc))
    # (custom enemies: only some package numbers can hold enemy records, hodlib/customenemies.py)
    # (their game names fit only some of them: the pack's summary lists those; an older summary, the first six)
    ce_fit = list(customenemies.SAFE_PACKAGES) if customenemies.any_names() else man.get("custom_enemy_packages")
    ce_fit = set(ce_fit if isinstance(ce_fit, list) else customenemies.PREFERRED_PACKAGES) & set(customenemies.SAFE_PACKAGES) - {chapterpack.EDITOR_PACKAGE}
    fits = (lambda n: n in ce_fit or n >= 100 and customenemies.can_hold(n) and customenemies.any_names()) if man.get("custom_enemies") else (lambda n: True)
    free = [n for n in st["free_packages"] if fits(n)]
    if man.get("custom_enemies"):
        free.sort(key=lambda n: customenemies.SAFE_PACKAGES.index(n) if n in customenemies.SAFE_PACKAGES else n + 100)
    # (a number of our own choosing keeps the stage list's order where one can: among numbers alike to online play
    # (up to 31) and, for custom enemies, to kill counts (up to 20), those that would cost a chapter its music come
    # last; a number asked for or already held stays, and is warned about below)
    stay = [] if music_in_any_order(cfg) else listed_stages(
        [p for p in packages(cfg) if not (p["kind"] == "mod" and (p["mod"] or {}).get("loader_id") == mod_id)])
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
        raise chapterpack.PackError("no free content package number is left (1-%d)" % top_package())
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
    warnings.extend([] if music_in_any_order(cfg) else order_warnings(packages(cfg)))
    return {"package": pkg, "chapter": chapter, "warnings": warnings}


def _other_level(man, p):
    """Whether a file (its manifest) is another level than the installed one it is listed for: saved under the same name."""
    was = _level_uuid(p)   # (one made from a file without a uuid gets its first real one with a newer file: no other level)
    return bool(was and identity.is_uuid(man.get("uuid")) and uuid.UUID(was).version != 5 and identity.parse(man["uuid"]) != was)


def _file_here(entry, p):
    """Whether a list entry's file holds the level of package p, so that it can be installed again: read to its end, and that level (any
    version of it for p's own entry), or the very file p was made from or would be saved as."""
    path = entry.get("path") or ""
    try:
        man, h = chapterpack.read_manifest(path), modlist.pack_hash(path)   # (pack_hash reads all of it: the manifest's reader doesn't)
        info = p["mod"] or {}
        if info.get("loader_id") == entry["id"]:
            return not _other_level(man, p)
        rec = info.get("pack_sha256")
        return bool(rec) and _is_installed(path, rec, p["folder"]) or \
            h == modlist.repack_hash(p["folder"], os.path.join(headers_dir(config()), p["name"] + ".header"))
    except Exception:  # noqa: BLE001  (gone, damaged, not to be read now: no copy to count on)
        return False


def _save_copy(cfg, p, dest):
    """The .hodchapter of an installed package whose file is gone, at dest: the same level, or an exception that says why not."""
    from hodlib import levelmodules
    own = levelmodules.of_folder(p["folder"])
    if own:
        raise chapterpack.PackError("its enemy %s was made from scratch, and a file can't hold that enemy's code" % own[0])
    if not chapterpack.header_whole(headers_dir(cfg), p["name"]):
        fix_headers(cfg)
        if not chapterpack.header_whole(headers_dir(cfg), p["name"]):
            raise chapterpack.PackError("its package header is gone or damaged")
    info, was = _chapter_info(p), _level_uuid(p)
    if p["kind"] == "editor" and any(info.get(k) for k in ("level_script", "needs_mods", "item_slots")):
        raise chapterpack.PackError("an earlier level editor installed it, with a script or things of game mods: save it from the level editor")
    header = os.path.join(headers_dir(cfg), p["name"] + ".header")
    _repack(p, header, dest, cfg)
    man = chapterpack.read_manifest(dest)
    # (the hash leaves these out: what tells which level it is, and which mods its things are from)
    if modlist.pack_hash(dest) != modlist.repack_hash(p["folder"], header) or was and man.get("uuid") != was or p["kind"] == "mod" and (
            (man.get("item_slots") or {}) != levelrefs.clean_map(info.get("item_slots")) or
            any(n not in (man.get("needs_mods") or []) for n in levelrefs.clean_needs(info.get("needs_mods")) or [])):   # (cleaned as the manifest's reader does)
        raise chapterpack.PackError("the copy would not be the same level")


def keep_only_copies(cfg, leaving):
    """Before levels leave the game: of each whose .hodchapter is gone or damaged, the game has the only copy. That one is written to a
    file in the loader's folder first and stays in the mod list with it, so that it can go in again. leaving: packages (packages()).
    Nothing is changed when one can't be copied: a PackError says which and why. -> what to tell the player."""
    mods, made, notes = _load("mods.json", []), [], []
    try:
        for p in leaving:
            if p["kind"] not in ("mod", "editor") or _play_copy(p):
                continue
            entry = next((e for e in mods if e["id"] == (p["mod"] or {}).get("loader_id")), None)
            if entry and _file_here(entry, p) or any(_file_here(e, p) for e in mods if e is not entry):
                continue   # (its own entry first: the others are compared by the hash of the whole file)
            dest = _free_chapter_path(p["title"])
            made.append(dest)
            try:
                _save_copy(cfg, p, dest)
            except Exception as e:  # noqa: BLE001  (whatever it is: without a copy it stays)
                raise chapterpack.PackError(
                    "%s stays in the game, and nothing was changed: its own file is gone or damaged, so the game has the only copy of it, and it "
                    "can't be saved to a new file (%s). Put its file back where it was, or keep it in the game. To lose it for good, delete it "
                    "from its own row" % (p["title"], e)) from e
            try:
                other = bool(entry) and _other_level(chapterpack.read_manifest(entry["path"]), p)
            except Exception:  # noqa: BLE001  (gone or damaged)
                other = False
            if entry and not other:
                entry.update(path=os.path.abspath(dest), copied=True)
            else:   # (not in the list, or its entry's file is another level by now, which stays listed)
                mods.append({"id": uuid.uuid4().hex[:12], "path": os.path.abspath(dest), "copied": True, "title": p["title"],
                             "added": time.strftime("%Y-%m-%d %H:%M:%S")})
            notes.append("the own file of %s was gone or damaged, so it was saved to a new one before it left the game: it stays in your mod "
                         "list (%s)" % (p["title"], dest))
        if notes:
            _store("mods.json", mods)
    except BaseException:
        for f in made:
            try:
                os.remove(f)
            except OSError:
                pass
        raise
    return notes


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
        if not 1 <= pkg <= top_package():
            raise chapterpack.PackError("%s: package numbers are 1-%d" % (t, top_package()))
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
                if m.get("custom_enemies") and not customenemies.can_hold(pkg):
                    raise chapterpack.PackError("%s has custom enemies, which only packages %s can hold"
                                                % (t, customenemies.packages_text()))
                if m.get("custom_enemies") and isinstance(m.get("custom_enemy_packages"), list) and \
                        pkg not in m["custom_enemy_packages"] and not customenemies.any_names():
                    raise chapterpack.PackError("%s: its custom enemies' names have too few letters for package %d"
                                                % (t, pkg))
                if not (m.get("ok") and m.get("exists")):
                    raise chapterpack.PackError("%s: its file cannot be read (%s), so it cannot be installed or moved"
                                                % (t, m.get("error") or "missing"))
                try:   # (read to its end before what is installed goes: a damaged one can't come back in)
                    modlist.pack_hash(m["path"])
                except Exception as e:  # noqa: BLE001
                    raise chapterpack.PackError("%s: its file is damaged (%s), so it cannot be installed or moved" % (t, e)) from None
                # (what it is made from on this PC: the player's ROM, ownrom.py; the game's and the DLC's own art, gamelinks.py)
                _need_roms(chapterpack.read_manifest(m["path"]), m["path"], t)
                _need_game_files(cfg, m["path"], t)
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
            why = needs_newer_game(mans[x["id"]]) or cannot_make(x["path"], st) or module_refusal(em_mods, st.get("enemy_modules"), leaving, new_mods, lacking=lacking_modules(x["path"], st))
            if why:
                raise chapterpack.PackError("%s can't be installed here: %s" % (x["title"], why))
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
    warnings += keep_only_copies(cfg, [ours[i] for i in gone + [x["id"] for x in pending if x["cur"]] if i in ours])   # (first: it may refuse the plan)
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
    warnings.extend([] if music_in_any_order(cfg) else order_warnings(packages(cfg)))   # (a plan's numbers, from the page, the player or a list: not moved)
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


KEEP = {"must": "must", "try": "try"}   # (what the page may ask of _keep_first)


def _keep_first(cfg, p, keep):
    """keep_only_copies of a package that is taken out by itself. keep: "must" (one that can't be copied stays), "try" (it goes all the same:
    the player asked for this very one), None (the player deletes it, or it is somewhere else already)."""
    if not p or not keep:
        return
    try:
        keep_only_copies(cfg, [p])
    except chapterpack.PackError:
        if keep == "must":
            raise


def uninstall_package(pkg, keep=None):
    cfg = config()
    _need_game_closed()
    _keep_first(cfg, next((p for p in packages(cfg) if p["name"] == "%s%02d" % (chapterpack.MOD_PREFIX, pkg)), None), keep)
    if not chapterpack.uninstall(marketplace(cfg), headers_dir(cfg), pkg):
        raise chapterpack.PackError("%s%02d is not installed (any more)" % (chapterpack.MOD_PREFIX, pkg))
    drop_stale_test_copy(cfg)
    stagelist_keep(cfg)   # (32 stages or fewer again: no stale stagelist.keep for a direct start, F3)
    chapter_music_prune(cfg)
    return True


def uninstall_editor_level(pkg, folder, keep=None):
    """Take a level installed from the level editor out of the game (its project in the editor stays). The folder
    name says which one (two folders may claim one number). keep: as _keep_first."""
    cfg = config()
    _need_game_closed()
    p = next((x for x in packages(cfg) if x["kind"] == "editor" and x["package"] == pkg and x["name"] == folder), None)
    _keep_first(cfg, p, keep)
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
    (installed: kind "official" for Konami's own (officialdlc.of_folder; held against the same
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
                          # (Konami's by what is in it, whatever its folder is called; a fan pack put in by hand has
                          # only the number, or not even that)
                          "kind": "other" if p["kind"] == "official" and not officialdlc.of_folder(p["folder"]) else p["kind"],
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
        # (the tracks in the game count too: a new version of the file may have lost one a level plays)
        info["used_by"] = _music_users(pk, {str(t.get("cue", "")).lower() for t in (info.get("tracks") or []) + (
            _list(p["mod"].get("tracks")) if p else []) if isinstance(t, dict)})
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
    """{game code: path} of the linked games soundtrack packs can be made from (Settings > Your games)."""
    from hodlib import gamelibrary, romsound
    try:   # (part of the page's state: nothing is opened for it)
        return gamelibrary.of(DATA).paths_for({c: g["source"] for c, g in romsound.ROMS.items()}, look=False)
    except (gamelibrary.LibraryError, OSError):
        return {}


def games_route(path, req):
    """/api/games/...: Settings > Your games, the player's own copies of other games (hodlib/gamelibrary.py)."""
    from hodlib import gamelibrary, resources
    lib = gamelibrary.of(DATA)

    def sources_of(p):
        try:
            return resources.parse(p.m["resources"])["sources"] if p.m.get("resources") else []
        except resources.ResourceError:
            return []

    def mods():
        got = [(p.m["title"], [c for s in sources_of(p) for c in lib.accept_codes(s)]) for p in HODMODS.patches()]
        return [m for m in got if m[1]]

    def view():
        return dict(lib.view(mods()), search=gamelibrary.search_view())
    if path == "/api/games/list":
        return view()
    if path == "/api/games/notice":   # {shown: true}: seen, never shown again; {}: whether it is due
        if req.get("shown"):
            lib.notice_shown()
        return {"due": lib.notice_due()}
    if path == "/api/games/link":   # {path}: a file; {}: the player picks it; {replace: id}: in place of a moved one
        p = req.get("path")
        if p is None:
            p = browse("game", str(req.get("initial") or ""))
            if not p:
                return {"cancelled": True}
        e = lib.link(str(p))
        if req.get("replace") and req["replace"] != e["id"]:
            try:
                lib.unlink(str(req["replace"]))
            except gamelibrary.LibraryError:   # (removed in another tab meanwhile)
                pass
        return dict(view(), linked=dict(e, uses=sorted({u for g in e["games"] for u in gamelibrary.file_uses(e, g["code"])})))
    if path == "/api/games/unlink":
        lib.unlink(str(req.get("id")))
        return view()
    if path == "/api/games/search":   # {folder}: one the player named before; {}: they pick it. It links nothing
        folder = req.get("folder")
        if folder is None:
            folder = browse("games-folder")
            if not folder:
                return {"cancelled": True}
        return {"search": gamelibrary.search(str(folder), lib, {c for _t, cs in mods() for c in cs})}
    if path == "/api/games/search_link":   # {paths}: those the player left ticked
        n = gamelibrary.search_link([str(p) for p in req.get("paths") or []])
        return dict(view(), linked=n)
    if path == "/api/games/search_state":
        if req.get("stop"):
            gamelibrary.search_stop()
        return {"search": gamelibrary.search_view()}
    if path == "/api/games/forget_folder":
        lib.forget_folder(str(req.get("folder")))
        return view()
    if path == "/api/games/for_mod":   # {id}: the linked copy each of the mod's sources may take
        p = HODMODS.patch_of(str(req.get("id", "")))
        out = {}
        for s in sources_of(p) if p else []:
            got = lib.match(s)
            if got:
                out[s["id"]] = {"path": got[0], "file": os.path.basename(got[0])}
        return {"linked": out}
    raise gamelibrary.LibraryError("unknown request")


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
    from hodlib import gamelibrary, rommusic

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
            if _music_roms().get(code) != os.path.abspath(rom_path):
                gamelibrary.of(DATA).link_quietly(rom_path, rommusic.rom_kind(code), code)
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
        c.lower() in cues for c in [c for s in p["stages"] for c in s.get("music") or []] + [   # (and its music zones)
            str(z.get("cue", "")) for z in _list((p.get("mod") or {}).get("music_zones")) if isinstance(z, dict)])})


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


def _music_versions(path):
    """What the player has of the pack in the file `path` (the same uuid), or None for a pack that is new here: {entry (None:
    installed, but not in the list), pkg (its installed package or None), man (the new file's manifest), ask}. The
    installed one first, then one that is only in the list. ask: what the page asks before music_replace."""
    try:
        man = musicpack.read_manifest(path)
    except musicpack.MusicPackError:
        return None
    if not man.get("uuid") or man.get("no_uuid"):
        return None
    cfg = config()
    pk = packages(cfg) if cfg.get("content_root") else []
    entries = _load("music.json", [])
    pkg = next((p for p in pk if p["kind"] == "music" and (p["mod"] or {}).get("uuid") == man["uuid"]
                and (p["mod"] or {}).get("loader_id")), None)
    entry = next((e for e in entries if pkg and e["id"] == pkg["mod"]["loader_id"]), None)
    old = None
    for e in [entry] if entry else [] if pkg else entries:
        try:
            m = _music_manifest(e["path"])
        except (musicpack.MusicPackError, OSError):
            continue
        if m.get("uuid") == man["uuid"]:
            entry, old = e, m
            break
    if not pkg and not old:
        return None
    if entry and os.path.normcase(os.path.abspath(entry["path"])) == os.path.normcase(os.path.abspath(path)):
        return None   # (the same file: its row offers Update by itself)
    made = pkg["mod"] if pkg and not man.get("soundtrack") else old or {}   # (a soundtrack pack's installed copy has the day it was made here)
    t0, t1 = str(made.get("created") or ""), str(man.get("created") or "")
    day = re.compile(r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\Z")
    order = "unknown" if not (day.match(t0) and day.match(t1)) else "same" if t0 == t1 else "newer" if t1 > t0 else "older"
    now = {c.lower() for c in man["cues"]}
    lost = []
    for t in _list((pkg["mod"] if pkg else {}).get("tracks")):   # (tracks of the installed one that levels play and the new one lacks)
        cue = str(t.get("cue", "")) if isinstance(t, dict) else ""
        users = _music_users(pk, {cue.lower()}) if cue and cue.lower() not in now else []
        if users:
            lost.append({"title": str(t.get("title") or cue), "users": users})
    return {"entry": entry, "pkg": pkg, "man": man, "same": bool(old) and _file_sha(entry["path"]) == _file_sha(path),
            "ask": {"title": man["title"], "old_title": (pkg["mod"].get("title") if pkg else None) or (old or {}).get("title") or man["title"],
                    "order": order, "old": t0, "new": t1, "installed": pkg["package"] if pkg else None, "lost": lost}}


def music_offer(path, name, replace, keep):
    """A music pack chosen with Add... (keep: False, the list points at the player's file) or dropped on the page (keep: True,
    the loader keeps a copy). A version of a pack the player has is asked about first -> {"ask": ...} and nothing changes;
    with replace it takes the old one's place (music_replace)."""
    v = _music_versions(path) if os.path.isfile(path) else None
    if v and v["same"]:
        return {"music": v["entry"], "had": True}
    if v and not replace:
        return {"ask": v["ask"]}
    if v:
        return music_replace(v, path, name, keep)
    if keep:
        with open(path, "rb") as f:
            return {"music": music_add(f.read(), name)}
    return {"music": music_add(path, path)}


def music_replace(v, path, name, keep):
    """The pack file `path` in the place of the version the player has (v: _music_versions): the same list entry, so the
    package number, the copy of a game chosen for it and the music choices by track stay. An installed one is installed anew
    at once; if that fails the old one stays, in the game and in the list."""
    if v["pkg"]:
        _need_configured()
        _need_game_closed()
    before = _load("music.json", [])
    entries = [dict(e) for e in before]
    dest = os.path.abspath(path)
    if keep:
        dest = _music_dest(v["man"]["title"])
        try:
            shutil.copyfile(path, dest)
        except BaseException:
            if os.path.exists(dest):
                os.remove(dest)
            raise
    e = next((x for x in entries if v["entry"] and x["id"] == v["entry"]["id"]), None)
    if e is None:   # (installed on another computer, or the list was cleared: it is in the list again)
        e = {"id": v["pkg"]["mod"]["loader_id"], "added": time.strftime("%Y-%m-%d %H:%M:%S")}
        entries.append(e)
    was = dict(e)
    e.update(path=dest, copied=bool(keep), title=v["man"]["title"])
    e.pop("converted_from", None)
    # (the same file as an entry of its own, from before this was asked: it could never be installed)
    entries = [x for x in entries if x is e or os.path.normcase(os.path.abspath(x["path"])) != os.path.normcase(dest)]
    out = {"replaced": True}
    try:
        _store("music.json", entries)
        if v["pkg"] and not v["man"].get("soundtrack"):   # (a soundtrack pack: its music is made first, then Update)
            out["result"] = music_install(e["id"])
    except BaseException:
        _store("music.json", before)
        if keep and os.path.exists(dest):
            os.remove(dest)
        raise
    if was.get("copied") and was.get("path") and os.path.normcase(os.path.abspath(was["path"])) != os.path.normcase(dest):
        try:   # (the loader's own copy of the old version)
            os.remove(was["path"])
        except OSError:
            pass
    out["music"] = _soundtrack_added(e)
    return out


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


def _best_package(free, top):
    """The number of `free` (up to top) a package that isn't a level takes, or None: 63 down (chapters take the low ones
    first), then 99 down (only a game with "wide-text-banks" has a top above 63), then those custom enemies need."""
    free = [n for n in free if n <= top]
    return max(free, default=None, key=lambda n: (n not in customenemies.PREFERRED_PACKAGES,
                                                  n <= chapterpack.NAMED_PACKAGES, n <= MAX_PACKAGES, n))


def _music_number(st, own=None, top=chapterpack.NAMED_PACKAGES):
    """A free package number for a music pack, up to top (chapterpack.top_package: above 63 the track titles show
    another package's text unless the game has "wide-text-banks")."""
    if own and 1 <= own <= top:
        return own
    best = _best_package(st["free_packages"], top)
    if best is None:
        raise chapterpack.PackError("no free package number 1-%d is left for a music pack%s" % (
            top, "" if top > chapterpack.NAMED_PACKAGES else " (with this game, music packs can't use higher numbers: "
            "their track titles would show another package's text)"))
    return best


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
    top = chapterpack.top_package(wide_text_banks(cfg))
    if package and package > top:
        raise chapterpack.PackError("music packs need a package number 1-%d with this game (above it the track titles "
                                    "show another package's text)" % top)
    pkg = package or _music_number(st, mine["package"] if mine else None, top)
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
    warnings, now = [], {c.lower() for c in man["cues"]}
    for t in _list(mine["mod"].get("tracks")) if mine else []:   # (an update that takes away a track a level plays)
        cue = str(t.get("cue", "")) if isinstance(t, dict) else ""
        users = _music_users(pk, {cue.lower()}) if cue and cue.lower() not in now else []
        if users:
            warnings.append('the track "%s" (%s) is not in this version of the pack: %s used it and now plays no music there'
                            % (t.get("title") or cue, cue, ", ".join(users)))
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


def _level_uuid(p):
    """The uuid of an installed level: its install's note's, or its project's (an editor install); None for none."""
    u = (p["mod"] or {}).get("uuid") if p["kind"] == "mod" else \
        (_load_abs(os.path.join(p["folder"], "editor_project.json")) or {}).get("uuid")
    return identity.parse(u) if identity.is_uuid(u) else None


def _match_rows(cfg, act, pkgs):
    """What of this start every player of an online room must have (modrules): the game mods of `act` by their parts, and the
    installed levels and packs with items, weapons or characters of their own."""
    return modrules.mod_rows(act, game_data_dir(cfg)) + modrules.pack_rows(pkgs, _level_uuid)


def match_host(cfg, text):
    """This PC's game mods set as a host's mod_match.txt says (its game told us when it refused the join) -> the plan of
    modrules.plan, with "notes" of what was stored. Nothing changes when nothing can."""
    r = modrules.plan(text, HODMODS.list(cfg), game_data_dir(cfg), modrules.pack_rows(packages(cfg), _level_uuid))
    if r["changes"]:
        r["notes"] = apply_hodmods(cfg, r["changes"], None)
    return r


def current_setup(cfg):
    """The setup as it is -> (chapters, game mods, official DLC, notes). Chapters: every package in the game but the
    official DLC and the level editor's Play copy, with where a pack of it is ("_src": ("file", path) when its
    .hodchapter is the one installed, ("installed", package) to be made from the installed files); game mods: the ones
    that are on, in order."""
    from hodlib import levelmodules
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
        plain = modlist.game_hash(p["folder"], settings=False)
        if plain != c["game_sha256"]:   # (the level has settings: what older tools call the same files)
            c["_plain"] = plain
        inside = modlist.content_hash(p["folder"])
        if inside != c["game_sha256"]:   # (for lists of tools that compared it with the package's number)
            c["content_sha256"] = inside
        c["level_sha256"] = modlist.level_hash(p["folder"])   # (what tells whether another PC or phone has the same)
        if "_plain" in c:
            c["_level_plain"] = modlist.level_hash(p["folder"], settings=False)
        entry = entries.get(info.get("loader_id")) if p["kind"] == "mod" else None
        path = (entry or {}).get("path")
        # (a pack of older tools with enemy DLLs, chapterpack.holds_modules, is never carried as it is: the list gets a
        # pack made again from the install, which leaves them out)
        if path and os.path.isfile(path) and not chapterpack.holds_modules(path):
            try:
                h = modlist.pack_hash(path)
            except modlist.ListError:
                h = None
            rec, t = info.get("pack_sha256"), _installed_at(info)   # (installs before lists: by the file's time)
            if h and (_is_installed(path, rec, p["folder"]) if rec else t is not None and os.path.getmtime(path) <= t + 2):
                c.update(pack_sha256=h, _src=("file", path), _pack_plain=modlist.pack_hash(path, settings=False))
        header = os.path.join(hd, p["name"] + ".header")
        own = levelmodules.of_folder(p["folder"])
        if own:   # (its hashes name it, so a player who has the very file is told so; nobody gets it from a list)
            c["_src"] = None
            notes.append("%s is only named in the list, its file can't be in it: %s made from scratch, and an enemy's code is never "
                         "shared" % (p["title"], "%s is an enemy" % own[0] if len(own) == 1 else "%s are enemies" % ", ".join(own)))
        elif not c["_src"] and chapterpack.header_whole(hd, p["name"]):   # (its file is gone, or changed since: what is installed)
            c.update(pack_sha256=modlist.repack_hash(p["folder"], header), _src=("installed", p),
                     _pack_plain=modlist.repack_hash(p["folder"], header, settings=False))
            if p["stages"][0]["stage"] != "stage%02d_00" % p["package"]:
                notes.append("%s was installed by an earlier level editor: install it again with the level editor's "
                             "Install, so that others get exactly the same" % p["title"])
        if not c["_src"] and not own:
            notes.append("%s (%s) has no whole package header: the list names it but can't hold it" % (p["title"], p["name"]))
        # (the level's uuid, as its install recorded it; an install from before uuids: v5 of its pack hash, as install()
        # gives one, when the pack is the very file; else none, and the list's hashes alone say which it is: C3)
        u = info.get("uuid") if identity.is_uuid(info.get("uuid")) else None
        if not u and c.get("_pack_plain") and (own or c["_src"] and c["_src"][0] == "file"):
            try:
                u = identity.migrate_hodchapter(c["_pack_plain"])
            except identity.IdentityError:
                u = None
        c["uuid"] = identity.parse(u) if u else None
        c["_uuid"] = _level_uuid(p)   # (for the room, roomsetup.identity_lines: only one that is written down)
        chapters.append(c)
    game_mods = []
    act = [m for m in HODMODS.active(HODMODS.list(cfg)) if not m.get("built_in")]   # (part of the game: in no list)
    must = modrules.rules(act, game_data_dir(cfg))   # (what the mod's parts do decides, not its own "online" word)
    for m in act:   # (on and fitting this game: what really goes in)
        game_mods.append({"id": m["id"], "title": m["title"], "version": m["version"],
                          "online": "same-set" if must.get(m["id"], {}).get("must", True) else "safe",
                          # (the options the player chose; files taken from the player's own games are not part of it)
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
    official = [{"package": p["package"], "title": p["title"]} for p in pk if p["kind"] == "official" and 1 <= p["package"] <= 99]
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
    return {"set_code": modlist.set_code(chapters, game_mods),
            "codes": {way: modlist.set_code(chapters, game_mods, way) for way in modlist.WAYS},   # (as a list of older tools has it)
            "chapters": _public(chapters),
            "game_mods": _public(game_mods, keep=("status",)), "official_dlc": official, "notes": notes,
            "files_size": size, "uncarried": [c["title"] for c in chapters if not c["_src"]]}


def _repack(p, header, out, cfg=None):
    """A .hodchapter made from an installed package: the files the game has."""
    d = os.path.join(p["folder"], "data", "stage", "stage%02d_def.dat" % p["package"])
    sd = StageDef.parse_all(open(d, "rb").read())[0]
    info = p["mod"] or {}
    chapterpack.export_package(p["folder"], header, out, {
        "title": p["title"], "author": str(info.get("author") or ""), "preferred_chapter": sd.chapter,
        "package": p["package"], "stage": sd.stage, "map": sd.map, "editor_id": str(info.get("editor_id") or ""),
        # (the level's uuid, as its install has it: the same level on the PC that gets this pack)
        **({"uuid": _level_uuid(p)} if _level_uuid(p) else {}),
        "music": sorted(own_cues(p["folder"])),
        # (which mods' items its chests hold, the mods it needs by uuid, the music packs and titles: no part of its hash)
        **{k: info[k] for k in ("item_slots", "needs_mods", "music_packs", "titles") if info.get(k)},
        # (the game mods it needs: Extended collision; export_package raises the format to 8 for it)
        "needs_hodmods": [h for h in (info.get("needs_hodmods") if isinstance(info.get("needs_hodmods"), list) else [])
                          if isinstance(h, str)],
        # (its settings, kept from its install: time limit, boss rules, custom shapes, ...: hodlib/levelsettings.py)
        **levelsettings.package_settings(p["folder"]),
        # (package_settings names the next chapter by its uuid alone, as the hash counts it: a pack has its name too)
        **nextchapter.key(_chapter_info(p)),
        # (the stamp of the tool that made the chapter, kept from its install; else this loader's)
        "made_with": version.read_made_with(info.get("made_with")) or version.made_with(version.LOADER)},
        content_dir=marketplace(cfg) if cfg else None, game_data=game_data_dir(cfg) if cfg else None,
        # (the DLC its art came from when it was installed: without it now, the pack would hold copies)
        dlc=[d.get("package") for d in _list(info.get("needs_game_dlc")) if isinstance(d, dict)])
    chapterpack.read_manifest(out)   # (one the loader can install, or why not)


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
                if src[0] == "file":
                    files[c["file"]] = src[1]
                    continue
                out = os.path.join(work, c["pack_sha256"] + chapterpack.EXT)
                try:
                    _repack(src[1], os.path.join(headers_dir(cfg), src[1]["name"] + ".header"), out, cfg)
                except (chapterpack.PackError, OSError, struct.error, IndexError) as e:
                    raise chapterpack.PackError("%s can't be put in the list: %s" % (c["title"], e)) from None
                if modlist.pack_hash(out) != c["pack_sha256"]:
                    raise chapterpack.PackError("%s changed while the list was being made: try again" % c["title"])
                files[c["file"]] = out
            for g in game_mods:
                g["file"] = "files/%s%s" % (g["sha256"], hodmod.EXT)
                files[g["file"]] = g["_file"]
        lst = {"format": modlist.FORMAT, "uuid": identity.mint(), "settings_in_hashes": True, "contents_in_hashes": True, "levels_in_hashes": True,
               # (2: an older loader can't work out every hash of it, so it asks for an update)
               "format_version": modlist.FORMAT_LINKS if any(
                   n.endswith(chapterpack.EXT) and modlist.holds_links(src) for n, src in files.items()) else modlist.FORMAT_NUMBERS if any(max(c["package"], c["chapter"]) > 99 for c in chapters) else
               modlist.FORMAT_SETTINGS if any(
                   c.get("_plain") or c["pack_sha256"] != c.get("_pack_plain") for c in chapters) else modlist.FORMAT_VERSION,
               "made": time.strftime("%Y-%m-%d %H:%M:%S"), "tools": VERSION, "game": _game_id(cfg),
               **{key: modlist.set_code(chapters, game_mods, way) for way, key in modlist.CODES.items()},
               "chapters": _public(chapters), "game_mods": _public(game_mods), "official_dlc": official, "notes": notes}
        modlist.write(path, lst, files)
    finally:
        if work:
            shutil.rmtree(work, ignore_errors=True)
    return {"path": path, "set_code": lst["level_code"], "chapters": len(chapters), "game_mods": len(game_mods),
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


def _charbuild_add(data, name, rom=None):
    """A .hodmod made by Build a character (charhost/charbuild.py), added as a dropped one is (/api/mods/add). rom:
    the DS ROM its body is drawn from: its files are taken out in the background, as the mod's "Files from your own
    games" would."""
    if len(data) > hodmod.MAX_ZIP:
        raise hodmod.PatchError("that character is too large for a game mod")
    added = HODMODS.add(data, name)
    _PKG_DIRTY[0] = True   # (a new version of a mod that is on: its package is made again)
    if rom:
        added = dict(added, job=resources_api("extract", {"id": added["id"], "source": "rom", "path": rom})["job"])
    return added


def listed_chapter(path, c, full, dest):
    """A chapter a list holds, out of it to dest: only the file the list names (its size and hash), and one that can go in."""
    modlist.member_to(path, c["file"], dest, chapterpack.MAX_BYTES)
    if modlist.pack_hash(dest, full) != c["pack_sha256"]:
        raise chapterpack.PackError("%s in the list is damaged (its hash does not match)" % c["title"])
    chapterpack.read_manifest(dest)


def listed_mod(path, g):
    """The bytes of a game mod a list holds: only the file the list names (its size and hash)."""
    with ziputil.SafeZip(path) as z:
        if z.getinfo(g["file"]).file_size > hodmod.MAX_ZIP:
            raise chapterpack.PackError("%s in the list is too large for a game mod" % g["title"])
        data = z.read(g["file"])
    if modlist.hodmod_hash(data) != g["sha256"]:
        raise chapterpack.PackError("%s in the list is damaged (its hash does not match)" % g["title"])
    return data


def _hash_as(lst, folder, full=True):
    """An installed chapter's hash as the list's maker's tools work it out (to compare with modlist.chapter_hash of its chapters)."""
    way = modlist.list_way(lst)
    return modlist.folder_hash(folder, way, full or way != "packed")


def _staying(lst, pk):
    """[the installed chapter that each chapter of the list is, at its chapter number but in another package than the list says; None
    for the others]. Such a level stays where it is, unless another one of the list goes into that package: then it moves, as the plan
    says. All None for a list of tools that counted the package's number."""
    out, known = [None] * len(lst["chapters"]), {}
    if not lst["levels_in_hashes"]:
        return out
    for p in pk:
        if p["kind"] in ("mod", "editor") and not _play_copy(p):
            for s in p["stages"]:
                known.setdefault((s["chapter"], _hash_as(lst, p["folder"])), []).append(p)
    for n, c in enumerate(lst["chapters"]):
        at = known.get((c["chapter"], modlist.chapter_hash(c)), [])
        out[n] = None if any(p["package"] == c["package"] for p in at) else next(iter(at), None)
    while True:   # (one that moves may need the place of another)
        taken = {c["package"] for c, p in zip(lst["chapters"], out) if p is None}
        moves = [n for n, p in enumerate(out) if p is not None and p["package"] in taken]
        if not moves:
            return out
        for n in moves:
            out[n] = None


def _add_from_list(cfg, path, lst):
    """Add the chapters and game mods a list holds that the player lacks (by their hashes) -> [titles]."""
    added, have, inst = [], {}, {}   # (have: pack hash -> what only the full hash counts, of each; inst: (package, chapter) -> {hash: settings})
    full = lst["settings_in_hashes"]   # (False: a list from older tools, compared with the hashes they compute)
    for m in _load("mods.json", []):
        try:
            if os.path.isfile(m["path"]):
                have.setdefault(modlist.pack_hash(m["path"], full), []).append(modlist.pack_extra(m["path"]))
        except (modlist.ListError, OSError, zipfile.BadZipFile):
            pass
    pk = packages(cfg)
    for p in pk:
        if p["kind"] not in ("official", "music", "hodmod", "titles"):
            for s in p["stages"]:   # (at another chapter it isn't the listed one: check_list)
                inst.setdefault((p["package"], s["chapter"]), {})[_hash_as(lst, p["folder"], full)] = modlist.folder_settings(p["folder"])
    for c, stays in zip(lst["chapters"], _staying(lst, pk)):
        if not c["file"]:
            continue
        here, there = have.get(c["pack_sha256"], []), inst.get((c["package"], c["chapter"]), {})
        theirs = None if full else modlist.member_extra(path, c["file"])   # (an older list's hashes leave its settings out)
        listed = modlist.chapter_hash(c)
        if (here if full else theirs in here) or listed in there and (
                full or there[listed] == modlist.settings_of(theirs)) or stays:
            continue
        tmp = os.path.join(DATA, "mods", ".%s.tmp" % uuid.uuid4().hex[:8])
        os.makedirs(os.path.dirname(tmp), exist_ok=True)
        try:
            listed_chapter(path, c, full, tmp)
            dest = _free_chapter_path(c["title"])
            chapterpack.retry(os.replace, tmp, dest)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
        track(dest, True)
        have.setdefault(c["pack_sha256"], []).append(theirs)
        added.append(c["title"])
    hm = {m["id"]: m for m in HODMODS.list(cfg) if not m.get("broken")}
    hashes = {modlist.hodmod_hash(m["file"]) for m in hm.values()}
    for g in lst["game_mods"]:
        if not g["file"] or g["sha256"] in hashes or (g["id"] in hm and hm[g["id"]]["builtin"]) or \
                _uuid_elsewhere(g, hm.values()) or _folded_into(g):   # (Add refuses a folded one: check_list says)
            continue
        HODMODS.add(listed_mod(path, g), g["id"] + hodmod.EXT)   # (in place of another version with the same id)
        _PKG_DIRTY[0] = True
        hashes.add(g["sha256"])
        added.append(g["title"])
    return added


_DECLINED = set()   # (game mods whose files from the player's own games they said they don't have: until the files
#                     are there or the loader restarts)


def set_declined(mod_id, on):
    """The import's "I don't have them" for a game mod's files from the player's own games."""
    p = HODMODS.patch_of(mod_id)
    if p is None or HODMODS.resources_of(p) is None:
        raise hodmod.PatchError("that mod takes no files from other games")
    (_DECLINED.add if on else _DECLINED.discard)(mod_id)
    FORK_ONLINE.recheck()   # (in a room: what is missing is looked at again)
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


def _without_built_in(cfg, lst):
    """A mod list without the game mods that are part of the chosen game (hodlib/builtinmods.py), its set code worked out
    without them as this setup's is -> (the list, their titles)."""
    from hodlib import builtinmods
    exe = cfg.get("exe")
    gone = [g for g in lst["game_mods"] if builtinmods.is_built_in(exe, g["id"], g.get("uuid"))]
    if not gone:
        return lst, []
    lst = dict(lst, game_mods=[g for g in lst["game_mods"] if g not in gone])
    if lst["code_ok"]:
        lst["set_code"] = modlist.set_code(lst["chapters"], lst["game_mods"], modlist.list_way(lst))
    return lst, list(dict.fromkeys(g["title"] for g in gone))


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


def _art_trouble(game, budget, path, name=None):
    """(the names of the DLC that a chapter takes art from and that are not here, why its art can't be made here or ""). name: the
    chapter's in the list `path`. game: gamelinks.Game; budget: as Links.trouble takes it."""
    def look(z):
        links = gamelinks.read(z)
        return ([gamelinks.dlc_name(p) for p in links.packages() if p not in game.roots], links.trouble(z, game, budget)) if links else ([], "")
    try:
        with ziputil.SafeZip(path) as z:
            if name is None:
                return look(z)
            with z.open(name) as f, ziputil.SafeZip(f) as inner:
                return look(inner)
    except (gamelinks.LinkError, zipfile.BadZipFile, zlib.error, OSError, KeyError, RuntimeError, EOFError):   # (damaged: said when it is added)
        return [], ""


def check_list(path, add=False):
    """How a mod list fits this setup (nothing changes; with `add`, the files it holds that are missing here are
    added first): each chapter and game mod found by its hash or not, and the plan that sets the game up as listed:
    {"mods": [{id, package, chapter}], "hm": {order, on, opts}}; "remove": packages the plan can't take out."""
    from hodlib.version import VERSION
    cfg = _need_configured()
    lst, members = modlist.read(path)
    lst, part_of_game = _without_built_in(cfg, lst)
    added = _add_from_list(cfg, path, lst) if add and members else []
    st, pk = state(), packages(cfg)
    known = {m["id"] for m in st["mods"]}
    full = lst["settings_in_hashes"]   # (False: a list from older tools, compared with the hashes they compute)
    by_pack, by_uuid = {}, {}   # (the player's chapters by pack hash, and by level uuid: C3)
    for m in st["mods"]:
        if m.get("ok") and m.get("exists"):
            try:
                h = modlist.pack_hash(m["path"], full)
                m["_full"] = modlist.pack_hash(m["path"])
            except (modlist.ListError, OSError):
                continue
            by_pack.setdefault(h, []).append(m)
            u = m.get("uuid") if identity.is_uuid(m.get("uuid")) else None
            if not u:   # (a pack from before uuids: v5 of its pack hash, as install() gives it)
                try:
                    u = identity.migrate_hodchapter(modlist.pack_hash(m["path"], settings=False))
                except identity.IdentityError:
                    u = None
            if u:
                by_uuid.setdefault(identity.parse(u), []).append(m)
    inst = {}   # package number -> [(package, its hash as the list's)]
    for p in pk:
        if p["kind"] != "official" and p["stages"] and not _play_copy(p):
            inst.setdefault(p["package"], []).append((p, _hash_as(lst, p["folder"], full)))
    chapters, plan, used, keep = [], [], set(), set()
    unlike = False   # (an older list's own file has other settings than the level here)
    # (budget: pictures of at most 4 GB are made to look at a whole list, some seconds)
    game, budget = gamelinks.Game(marketplace(cfg), game_data_dir(cfg)), [4 << 30]
    stay = []   # (installed versions of levels whose listed version lacks its DLC)
    copies = []   # (chapters with the same files here under another level uuid)
    quiet = []   # (chapters an older list names that have settings here, which its hashes leave out)
    for c, stays in zip(lst["chapters"], _staying(lst, pk)):
        r = {k: c[k] for k in ("title", "author", "package", "chapter")}
        theirs = None if full or not c["file"] else modlist.member_extra(path, c["file"])   # (None: the hashes say all there is)
        at = [p for p, gh in inst.get(c["package"], []) if gh == modlist.chapter_hash(c)
              and any(s["chapter"] == c["chapter"] for s in p["stages"])]
        there = next((p for p in at if theirs is None or
                      modlist.folder_settings(p["folder"]) == modlist.settings_of(theirs)), None) or stays
        unlike = unlike or bool(at and not there)
        here_u = _level_uuid(there) if there else None
        if c["uuid"] and here_u and c["uuid"] != here_u:   # (the set code can't tell)
            copies.append(c["title"])
        lid = (there["mod"] or {}).get("loader_id") if there else None
        if there:
            r["package"] = there["package"]   # (where it is, and stays)
        mine = sorted((m for m in by_pack.get(c["pack_sha256"], []) if m["id"] not in used and
                       (theirs is None or modlist.pack_extra(m["path"]) == theirs)),
                      key=lambda m: (m["_full"] != c["pack_sha256"], not m.get("installed"))) if c["pack_sha256"] else []
        # (by an older list's plain hash every version of a level that differs in its settings only fits: one without any first)
        # (the same level by its uuid in another file: another version of it, or one the list's maker repacked from
        # their install; it is planned at the listed numbers, a move rather than a second copy: UUID_IDENTITY §7)
        same = sorted((m for m in by_uuid.get(c["uuid"], []) if m["id"] not in used),
                      key=lambda m: not m.get("installed")) if c["uuid"] else []
        if _hash_as(lst, there["folder"]) != modlist.chapter_hash(c) if there else \
                mine and mine[0]["_full"] != c["pack_sha256"]:
            quiet.append(c["title"])
        if there and lid in known and lid not in used:
            used.add(lid)
            plan.append({"id": lid, "package": there["package"], "chapter": c["chapter"]})   # (it stays where it is)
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
                else "you have it: it goes in on Install"), out=not now)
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
        lack, why = _art_trouble(game, budget, path, c["file"]) if r["status"] == "in-file" else \
            _art_trouble(game, budget, next(m["path"] for m in st["mods"] if m["id"] == r["id"])) if r["status"] in ("have", "other-version") else ([], "")
        if not why and r["status"] in ("have", "other-version"):   # (nor its enemies or tiles without the player's ROM)
            why = _rom_trouble(next(m for m in st["mods"] if m["id"] == r["id"]))
        if why:   # (its art can't be made here, mostly for a DLC this player hasn't got: left out of the plan, so that the rest goes in)
            r["lacks_dlc"], r["no_art"] = lack, why
            r["why"] = "it needs your own %s DLC, which is not installed: add %s first" % (
                " and ".join(lack), "it" if len(lack) == 1 else "them") if lack else why
            plan = [x for x in plan if x["id"] != r.get("id")]
            r["out"] = False
            # (what is in the game of this level, itself or another version, stays where it is: never taken out for nothing)
            for m in st["mods"]:
                now = m.get("installed")
                if now and (m["id"] == r.get("id") or m["id"] not in used and m in by_uuid.get(c["uuid"], [])):
                    used.add(m["id"])
                    stay.append(m)
        chapters.append(r)
    for m in stay:   # (at its numbers, or at free ones when the list has another chapter there)
        now = m["installed"]
        pkgs, chs = {x["package"] for x in plan}, {x["chapter"] for x in plan}
        fits = m.get("custom_enemy_packages") if m.get("custom_enemies") else None
        pkg = now["package"] if now["package"] not in pkgs else next(
            (n for n in st["free_packages"] if n not in pkgs and (fits is None or n in fits)), now["package"])
        taken = chs | {s["chapter"] for p in pk for s in p["stages"]} | {chapterpack.EDITOR_CHAPTER}
        ch = now["chapter"] if now["chapter"] not in chs else next(
            (n for n in range(RESERVED + 1, top_chapter() + 1) if n not in taken), now["chapter"])
        plan.append({"id": m["id"], "package": pkg, "chapter": ch})
    out = [{"id": m["id"], "title": m["title"], "package": m["installed"]["package"], "chapter": m["installed"]["chapter"]}
           for m in st["mods"] if m.get("installed") and m["id"] not in used]
    remove = []   # in the game, not in the list, and not the mod list's (the plan can't take them out)
    for p in pk:
        lid = (p["mod"] or {}).get("loader_id") if p["kind"] == "mod" else None
        if p["kind"] in ("official", "music", "hodmod", "titles") or _play_copy(p) or p["name"] in keep or lid in known:
            continue
        remove.append({"package": p["package"], "folder": p["name"], "title": p["title"], "kind": p["kind"]})
    hm = [m for m in HODMODS.list(cfg) if not m.get("broken") and not m.get("built_in")]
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
        elif m and m["status"] in ("needs-files", hodmods.playerhost.STATUS):   # (left off until its library is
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
        elif local and local["status"] in ("needs-files", hodmods.playerhost.STATUS):   # (yours needs a library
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
    if part_of_game:
        notes.append("%s: part of OpenHoD now, so nothing to turn on" % ", ".join(part_of_game))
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
    now_ch, now_gm = current_setup(cfg)[:2]
    way = modlist.list_way(lst)   # (a list from older tools: both codes as they work them out)
    cur = modlist.set_code(now_ch, now_gm, way)
    same = cur == lst["set_code"] or not full and not unlike and lst["set_code"] == modlist.set_code(
        [dict(c, game_sha256=c.get("_plain") or c["game_sha256"]) for c in now_ch], now_gm, "packed")
    if copies:
        notes.append("%s: %s" % (", ".join(copies), roomsetup.OTHER_COPY))
    older = ""
    if quiet:
        older = ("the list was made with older tools, whose set code leaves out a level's own settings (time limit, boss rules, "
                 "music zones and so on). %s has such settings here, so your set codes differ; with the newest tools on both PCs "
                 "they show whether you play the same" % ", ".join(quiet))
        notes.append(older)
    return {"list": {"made": lst["made"], "tools": lst["tools"], "game": lst["game"], "set_code": lst["set_code"], "way": way,
                     "chapters": len(lst["chapters"]), "game_mods": len(lst["game_mods"]), "files": len(members)},
            "current_code": cur, "same": same, "older_note": older, "chapters": chapters, "game_mods": gms,
            "out": out, "off": off, "remove": remove, "added": added, "notes": notes,
            # (game mods of the list that are part of another now: its set code, made with their hashes, can't be
            # reached here, B-loader-list-code-folded)
            "folded": [g["title"] for g in lst["game_mods"] if _folded_into(g)],
            "plan": {"mods": plan, "hm": plan_hm},
            "complete": all(c["status"] in ("have", "installed") and not c.get("no_art") for c in chapters) and all(g["status"] == "have" for g in gms),
            # (what of it this player can't turn on although they have the mod: for the player, and in a room for
            # readiness.py)
            "cant": [dict(c, text=readiness.player_line(c)) for c in readiness.cant_from_report({"chapters": chapters, "game_mods": gms})]}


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


def put_play_save_back(nothing="nothing was changed"):
    """A level editor Play's save that was never put back (its editor closed while the game ran), put back now: before
    a start, and before the loader changes a save itself (else the put-back at the next start would undo that).
    -> notes for the page. PackError, begun with `nothing`, while a Play starts its game or when it can't be put back."""
    rec = savebackups.play_pending(DATA)
    if not rec:
        return []
    if savebackups.starting(rec):
        raise chapterpack.PackError(nothing + ": the level editor's Play is starting the game (wait for it, or press Stop "
                                    "in the editor)")
    try:
        res = savebackups.play_restore(DATA, lambda root: save_folders({"content_root": root}), game_running=game_running)
    except savebackups.Busy:
        res = None
    except OSError as e:
        raise chapterpack.PackError("%s: the save of the level editor's last Play could not be put back as it was before "
                                    "it (%s; its backup: %s)" % (nothing, e, rec["backup"])) from None
    return [savebackups.note(res, recovered=True)] if res else []


def _play_save_first(nothing="nothing was changed"):
    """put_play_save_back before the loader changes a save itself; what it did is told on the page."""
    LOADER_NOTES.extend(put_play_save_back(nothing))


def start_save_backup(cfg):
    """Before every start from the Mod Loader (the game closed): a level editor Play's save that was never put back
    (its editor closed while the game ran) is put back first, then every profile's saves are backed up to
    save_backups and the automatic backups pruned to the setting (hodlib/savebackups.py). -> notes for the start's
    message. A backup that fails never stops the start (it is said); a Play still starting its game does."""
    notes = put_play_save_back("the game was not started")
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
    save_backups; the next Start puts it in this PC's numbers (UUID piece C2). OpenHoD-aware (saveremap.import_save:
    a stock save onto an OpenHoD save is converted for OpenHoD with the game's identity.txt; an OpenHoD save onto a
    copy that is not OpenHoD is converted to stock)."""
    from hodlib import forkidentity, modstores, saveremap
    _need_game_closed()
    _play_save_first("the save was not imported")
    cfg = config()
    exe = gamepaths.game_exe(cfg.get("exe")) if cfg.get("exe") else None
    fork = bool(exe) and forkstamp.is_fork(exe)
    try:   # (this PC's chapter numbers: the old game has no identity.txt)
        chapters = start_numbers(packages(cfg)).get("chapter") or {}
    except saveremap.RemapError:   # (numbers that clash)
        chapters = None
    try:
        with modstores.StoreLock(cfg.get("content_root") or ""):   # (numbers.json is next to the save)
            return saveremap.import_save(src, path, _save_xuid(path), DATA,
                                         forkidentity.find(exe if fork else None, cfg.get("content_root")),
                                         fork if exe else None, chapters)
    except (saveremap.RemapError, modstores.StoreError, OSError) as e:
        raise chapterpack.PackError("the save could not be imported (%s)" % e) from None


def _phone_zip(src, use):
    """use(its content folder in a temporary place, whether its times are real) of a save zip of the Android app (hodlib/phonesaves.py)."""
    from hodlib import phonesaves
    tmp = tempfile.mkdtemp(prefix="hodphone_")
    try:
        return use(os.path.join(tmp, "content"), phonesaves.unpack(src, os.path.join(tmp, "content")), tmp)
    finally:
        saveio.rmtree(tmp, ignore_errors=True)


def _names_of_mods(cfg):
    """({uuid32: title}, {uuid32: version}) of the mods in the list."""
    from hodlib import modstores
    names, versions = {}, {}
    for m in HODMODS.list(cfg):
        if not m.get("broken") and identity.is_uuid(m.get("uuid")):
            names[modstores.uuid32(m["uuid"])] = m["title"]
            if isinstance(m.get("version"), int):
                versions[modstores.uuid32(m["uuid"])] = m["version"]
    return names, versions


def look_phone_save(path, src):
    """What a file chosen in Import a save is: {"phone": False} for a .hodsave or savedata.dat, else what the app's zip holds, for the page's
    question: {"phone": True, "saves": [{"xuid", "text", "lines": [what it keeps for mods and levels]}], "stores": [{"xuid", "name"}], "about": [lines]}."""
    from hodlib import modstores, phonesaves, saveremap
    if not phonesaves.is_one(src):
        return {"phone": False}
    cfg = _need_configured()
    here = os.path.getmtime(path) if path and os.path.isfile(path) else 0

    def day(t):
        return time.strftime("%Y-%m-%d %H:%M", time.localtime(t))

    def look(root, times, _tmp):
        found = []
        for s in phonesaves.saves(root):
            text = ("last saved %s" if times else "saved on %s or earlier (an older app: the zip doesn't say when)") % day(s["time"])
            if here and s["time"] + 3 < here:
                text += ". YOURS HERE IS NEWER: " + day(here)
            elif here:
                text += ". Yours here: " + day(here)
            kept = dormant_content(cfg, s["path"])
            lines = [m["line"].replace("this save keeps", "it keeps").replace(" while it is off", "") for m in kept["mods"]]
            lines += [m["line"].replace("this save keeps", "it keeps").replace(" while it is off", " (not in your list here)") for m in kept["other"]]
            if kept["unowned"]:
                lines.append("it keeps %d thing%s of mods or levels this PC doesn't know: they wait in the save until the mod or level is here"
                             % (kept["unowned"], "" if kept["unowned"] == 1 else "s"))
            found.append({"xuid": s["xuid"], "text": text, "lines": lines + kept["notes"]})
        names, _versions = _names_of_mods(cfg)
        inside = modstores.list_stores(root, names)
        aside.extend(sorted({e["name"] for e in inside if e["kind"] != "store"}))
        return found, [{"xuid": e["xuid"], "name": e["name"]} for e in inside if e["kind"] == "store"]
    aside = []
    try:
        found, stores = _phone_zip(src, look)
        rest = phonesaves.rest(src)
    except (saveremap.RemapError, OSError, ValueError, zipfile.BadZipFile) as e:
        raise chapterpack.PackError("the zip can't be read (%s)" % e) from None
    about = []
    for k, one, many, how in (("chapters", "level", "levels", "add the .hodchapter files here if you want them on this PC"),
                              ("music", "music pack", "music packs", "add the .hodmusic files here if you want them on this PC"),
                              ("mods", "mod's package", "mods' packages", "add the mods here, their packages are made by themselves"),
                              ("dlc", "DLC", "DLC", "this PC uses its own")):
        if rest[k]:
            about.append("Not brought in: %d %s (%s): %s." % (len(rest[k]), one if len(rest[k]) == 1 else many,
                                                              ", ".join(rest[k][:6]) + (" and %d more" % (len(rest[k]) - 6) if len(rest[k]) > 6 else ""), how))
    if aside:
        about.append("Not brought in: older mods' saves that were set aside on the phone, or test ones (%s)." % ", ".join(aside[:6]))
    if rest["game"]:
        about.append("Not brought in: the game's own files.")
    return {"phone": True, "saves": found, "stores": stores, "about": about}


def import_phone_save(path, src, player=None):
    """A save zip of the Android app in place of this save: the game save as any other PC's (import_save: a copy of this one is kept), then the
    mods' own saves of that player (modstores: the ones they replace go to hodmods/_backups). player: whose, None: the newest. -> import_save's
    result with "stores": n."""
    from hodlib import modstores, phonesaves, saveremap
    _need_game_closed()
    cfg = _need_configured()
    xuid, root = _save_xuid(path), cfg.get("content_root") or ""
    names, versions = _names_of_mods(cfg)

    def bring(top, times, tmp):
        found = phonesaves.saves(top)
        inside = modstores.list_stores(top, names)
        players = [s["xuid"] for s in found] or sorted({e["xuid"] for e in inside if e["kind"] == "store"})
        who = player or (players[0] if players else None)
        if who is None or who not in players:
            raise saveremap.RemapError("the zip holds no save of that player")
        mine = [e for e in inside if e["kind"] == "store" and e["xuid"] == who]
        zipped, plan = os.path.join(tmp, "stores.zip"), []
        notes = ["%s's own save data in the zip can't be read and was left out" % e["name"] for e in mine if e["status"] == "bad"]
        if any(e["status"] not in ("bad", "new") for e in mine):   # (checked before anything here is changed)
            notes += ["left out: " + t for t in modstores.export(top, zipped, None, who)["skipped"] if not any(e["name"] in t for e in mine if e["status"] == "bad")]
            plan = modstores.import_plan(root, zipped, None, xuid, versions, HODMODS.stores_big(cfg))
        out = {"backup": "", "numbers": False, "openhod": False, "notes": []}
        save = next((s for s in found if s["xuid"] == who), None)
        if save:
            made = os.path.join(tmp, "phone" + saveremap.BUNDLE_EXT)
            if not times:   # (an older app's zip: when it was saved isn't known, so it counts as saved now)
                os.utime(save["path"])
            saveremap.export_save(save["path"], who, os.path.join(tmp, "data"), made)
            out = import_save(path, made)   # (with the time it was saved: the next look on either side says by it which one is newer)
        else:
            _play_save_first("the mods' saves were not imported")
        n = 0
        if plan:
            try:
                got = modstores.import_stores(root, zipped, None, xuid, True, big=HODMODS.stores_big(cfg))
                n = got["imported"]
                notes.append("Mods' own save data brought in: %s." % ", ".join(names.get(p["uuid32"]) or p["name"] or p["uuid32"][:8] for p in plan))
                if got["backup"]:
                    notes.append("What was here of them: %s. To have it back: Mod save data, Import, and choose that file." % got["backup"])
                newer = [names.get(p["uuid32"]) or p["name"] for p in plan if p["newer_mod"]]
                if newer:
                    notes.append("%s: written by a newer version of the mod than yours, so the game only reads it until the mod is updated." % ", ".join(newer))
            except (modstores.StoreError, OSError) as e:
                if not save:
                    raise
                notes.append("The save is in, but the own save data of %s could not be brought in (%s): import the zip again." % (
                    ", ".join(names.get(p["uuid32"]) or p["name"] or p["uuid32"][:8] for p in plan), e))
        there = {p["uuid32"] for p in plan}
        stay = [e["name"] for e in modstores.list_stores(root, names, xuid) if e["kind"] == "store" and e["uuid32"] not in there]
        if stay:
            notes.append("Not in the zip, so left as it is here: the own save data of %s." % ", ".join(stay))
        return dict(out, notes=list(out.get("notes") or []) + notes, stores=n)
    try:
        return _phone_zip(src, bring)
    except (saveremap.RemapError, modstores.StoreError, OSError, ValueError, zipfile.BadZipFile) as e:
        raise e if isinstance(e, chapterpack.PackError) else chapterpack.PackError("the zip could not be imported (%s)" % e) from None


def export_phone_save(path, dest):
    """This save for the Android app's "Bring saves in" (hodlib/phonesaves.py)."""
    from hodlib import modstores, phonesaves, saveremap
    root, xuid = config().get("content_root") or "", _save_xuid(path)
    _play_save_first("the save was not exported")
    try:
        with modstores.StoreLock(root):
            with open(path, "rb") as f:
                data = f.read()
            if len(data) == SAVE_SIZE:   # (its record of numbers beside it, and no change half done: as export_save)
                saveremap.settle_levels(saveremap.migrate_snapshot(DATA, xuid, path), saveremap._levels_path(path, xuid), saveremap.sha256(data))
            return phonesaves.export(root, path, xuid, dest)
    except (saveremap.RemapError, modstores.StoreError, OSError) as e:
        raise chapterpack.PackError("the save could not be exported (%s)" % e) from None


def stores_api(action, req):
    """Mod save data (hodlib/modstores.py, MOD_SAVE_DATA_DESIGN §6): the behaviour mods' stores next to the game save.
    Every change holds store.lock and refuses while any game runs; each copies what it deletes or replaces into
    <content root>\\hodmods\\_backups first."""
    from hodlib import modstores
    cfg = _need_configured()
    root = cfg.get("content_root") or ""
    if action in ("import", "clear", "restore", "delete") and not game_running():
        _play_save_first()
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
    A copy of the save is kept in loader_data/save_backups. An OpenHoD save (the stock block plus its extension area,
    FORK_HEAP_AND_CHAPTERS_DESIGN §2.2): the stock block's records as above, and the CHUU entry of each chapter that
    has a UUID in the game's hodmods\\identity.txt (the fork loads a non-official chapter's records from there by
    UUID); the rest of the area is kept byte for byte."""
    from hodlib import charsave, forkidentity, saveclear, saveconvert
    _need_game_closed()
    _play_save_first()
    if os.path.normcase(os.path.abspath(path)) not in {os.path.normcase(s["path"]) for s in saves()}:
        raise chapterpack.PackError("unknown save file")
    data = bytearray(open(path, "rb").read())
    was = bytes(data)
    openhod = len(data) > SAVE_SIZE and saveconvert.is_openhod(data)
    if len(data) != SAVE_SIZE and not openhod:
        raise chapterpack.PackError("unexpected save size %d (expected %d, or more for an OpenHoD save)"
                                    % (len(data), SAVE_SIZE))
    if openhod:
        cfg = config()
        try:
            ident = saveconvert.read_identity(forkidentity.find(gamepaths.game_exe(cfg.get("exe")) if cfg.get("exe")
                                                                else None, cfg.get("content_root")))
            data = bytearray(saveconvert.chuu_reset(data, [ident[c] for c in chapters if c in ident], cleared)[0])
        except (saveconvert.ConvertError, OSError, ValueError) as e:
            raise chapterpack.PackError("the save's chapter records could not be reset (%s)" % e) from None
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
    relist = None if openhod else charsave.relisted(path, _save_xuid(path), was, data)   # (the game's list of who sits where names its save)
    aside = None if openhod else saveclear.kept_changes(path, _save_xuid(path), DATA, was, ["chapter:%d" % c for c in chapters], cleared)
    if aside:
        shutil.copy2(aside[0], backup + ".kept-aside")   # (not saveremap.CHUNKS_EXT: an import would read it, with no record of numbers beside)
    _write_save(path, data)
    try:
        if aside:
            saveconvert.write_kept(aside[0], aside[2])
        if relist:
            relist()
    except OSError:
        _write_save(path, was)
        if aside:
            saveconvert.write_kept(*aside[:2])
        raise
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
    if len(data) != SAVE_SIZE and not saveconvert.is_openhod(data):
        raise chapterpack.PackError("unexpected save size %d (expected %d, or more for an OpenHoD save)"
                                    % (len(data), SAVE_SIZE))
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


def dormant_content(cfg=None, newest=None):
    """What the newest OpenHoD save keeps for the game mods in the list (hodlib/savedormant.py: the extension area's items,
    equips, kills and chapter records, by UUID, read offline) -> {"mods": [{"uuid", "title", "enabled", "line"}], "other":
    [{"uuid", "title", "line"}] (owners that are not game mods: levels, removed mods), "unowned": n (UUIDs the identity
    catalog has no owner for), "save": the file or None, "notes": [text]}. A stock save, or no OpenHoD save: no mods.
    newest: a save path to read instead of looking for one (tests)."""
    from hodlib import saveconvert, savedormant
    cfg = cfg or config()
    out = {"mods": [], "other": [], "unowned": 0, "save": None, "notes": []}
    path = newest
    if path is None:
        found = [s for s in saves(cfg) if os.path.getsize(s["path"]) > saveconvert.STOCK_SIZE]
        path = max(found, key=lambda s: os.path.getmtime(s["path"]))["path"] if found else None
    if not path:
        return out
    try:
        with open(path, "rb") as f:
            kept = savedormant.read_save(f.read())
    except OSError as e:
        out["notes"].append("the save can't be read (%s)" % e)
        return out
    out["save"], out["notes"] = path, kept["notes"]
    try:
        cat = identity.Catalog.load(os.path.join(DATA, "identity.json"))
    except identity.IdentityError:
        cat = None

    def root(u):
        return cat.root_owner(u) if cat is not None and u in cat and cat.owner(u) else None
    uuids = set(kept["items"]) | set(kept["kills"]) | set(kept["chapters"]) | {u for _c, _s, u in kept["equips"]}
    owner = {u: root(u) for u in uuids}
    owners = {k: owner for k in ("item", "enemy", "chapter")}
    groups, out["unowned"] = savedormant.by_owner(kept, owners)
    mods = {identity.parse(m["uuid"]): m for m in HODMODS.list(cfg) if not m.get("broken") and identity.is_uuid(m.get("uuid"))}
    for u, r in sorted(groups.items(), key=lambda kv: str(kv[0])):
        m = mods.get(u)
        title = m["title"] if m else ((cat.name(u) if cat else None) or identity.short(u))
        line = savedormant.phrase(r, title, off=not (m and m.get("enabled")))
        if not line:
            continue
        if m:
            out["mods"].append({"uuid": u, "title": title, "enabled": bool(m.get("enabled")), "line": line})
        else:
            out["other"].append({"uuid": u, "title": title, "line": line})
    return out


def _openhod_chapters(cfg, data):
    """{chapter number: uuid} of the game's identity.txt for an OpenHoD save (its area keeps a mod chapter's records
    by UUID), None for a stock save."""
    from hodlib import forkidentity
    if len(data) == SAVE_SIZE:
        return None
    try:
        return saveconvert.read_identity(forkidentity.find(gamepaths.game_exe(cfg.get("exe")) if cfg.get("exe") else None,
                                                           cfg.get("content_root")))
    except (saveconvert.ConvertError, OSError, ValueError) as e:
        raise chapterpack.PackError("the save's chapter records can't be read (%s)" % e) from None


def clear_options(path):
    """Clear Save Data Options: the groups of what this save keeps for the tools' content (read only)."""
    from hodlib import saveclear
    cfg, xuid, _root, data, numbers, from_record, name, owner, ctitle, rows, stores, notes = _clear_context(path)
    chapters = _openhod_chapters(cfg, data)
    parts, why = saveclear.openhod_parts(data) if chapters is not None else (None, "")
    owner = saveclear.top_owner(owner) if chapters is not None else owner
    try:
        groups = saveclear.options(data, numbers, name, owner, ctitle, rows, stores, xuid, chapters, parts)
    except saveconvert.ConvertError as e:
        raise chapterpack.PackError("the save's chapter records can't be read (%s)" % e) from None
    if chapters is not None:
        notes = [n for n in notes if not n.startswith("this save has no number record")] + ([why] if why else [])
    who = _mod_characters(cfg) if chapters is not None else []
    old = saveclear.old_characters(data, name) if chapters is not None else []
    return {"groups": groups, "from_record": from_record, "notes": notes, "game_running": game_running(), "old_characters": old,
            "characters": [{"uuid": c["uuid"], "name": c["name"], "mod": c["mod"]} for c in who] if old else []}


def _mod_characters(cfg):
    """[{"uuid", "name", "mod": its title, "host": whether it has a weapon table of its own (forkchars.host_items)}] of the characters of
    every mod in the list, on or off, by name."""
    out = {}
    for m in HODMODS.list(cfg):
        if m.get("broken") or not m.get("patch"):
            continue
        man = m["patch"].m
        cs = [c for c in man.get("characters") or [] if isinstance(c, dict) and identity.is_uuid(c.get("uuid"))]
        hosts = set()
        for spec in man.get("packages") or []:   # (as modswap._format1)
            mine = [identity.parse(c["uuid"]) for c in cs if c.get("package") == spec.get("id")]
            if len(mine) == 1 and forkchars.host_items(spec, mine[0]):
                hosts.add(mine[0])
        items = {identity.parse(i["uuid"]) for i in man.get("item_slots") or [] if isinstance(i, dict) and identity.is_uuid(i.get("uuid"))}
        hosts |= {u for u in (identity.parse(c["uuid"]) for c in cs) if identity.host_item(u, 0) in items}   # (moved to format 2: an item as any)
        for c in cs:
            u = identity.parse(c["uuid"])
            out.setdefault(u, {"uuid": u, "name": c.get("name") or identity.short(u), "mod": m.get("title") or "", "host": u in hosts})
    return sorted(out.values(), key=lambda c: (c["name"].lower(), c["uuid"]))


def give_old_character(path, seat, character):
    """Clear Save Data Options, "Characters from an old save": the progress nobody is named for goes to the character the player chose
    (the game closed; a backup of the save first) -> {"backup", "name"}."""
    from hodlib import modstores, saveclear
    _need_game_closed()
    _play_save_first()
    cfg = _need_configured()
    c = next((c for c in _mod_characters(cfg) if c["uuid"] == character), None)
    if c is None:
        raise chapterpack.PackError("choose a character of a mod in your list")
    try:
        r = saveclear.give_character(path, _save_xuid(path), DATA, cfg.get("content_root") or "", seat, c["uuid"], c["host"], _write_save)
    except (saveclear.ClearError, modstores.StoreError) as e:
        raise chapterpack.PackError("nothing was changed: %s" % e) from None
    except OSError as e:
        raise chapterpack.PackError("nothing was changed: the save could not be written (%s)" % e) from None
    return dict(r, name=c["name"])


def _write_save(p, b):
    """Temp + replace; a sync client may hold the save for a moment."""
    tmp = p + ".%s.tmp" % uuid.uuid4().hex[:6]
    try:
        with open(tmp, "wb") as f:
            f.write(b)
            f.flush()
            os.fsync(f.fileno())   # (on the disk before it takes the save's place: a power cut)
        saveio.replace(tmp, p)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def clear_selected(path, keys, uncleared=None):
    """Clear what was ticked in Clear Save Data Options (the game closed; one backup of the save and one zip of the
    mod files first) -> {"backup", "mods_backup", "lines"}."""
    from hodlib import modstores, saveclear
    _need_game_closed()
    _play_save_first()
    cfg, xuid, root, data, numbers, _fr, name, owner, ctitle, rows, stores, _n = _clear_context(path)
    chapters = _openhod_chapters(cfg, data)
    parts = saveclear.openhod_parts(data)[0] if chapters is not None else None
    owner = saveclear.top_owner(owner) if chapters is not None else owner

    try:
        groups = saveclear.options(data, numbers, name, owner, ctitle, rows, stores, xuid, chapters, parts)
        return saveclear.clear(path, xuid, DATA, root, [str(k) for k in keys], numbers, groups, owner,
                               uncleared if isinstance(uncleared, dict) else bool(uncleared), rows, _write_save, chapters, parts)
    except (saveclear.ClearError, modstores.StoreError, saveconvert.ConvertError) as e:
        raise chapterpack.PackError("nothing was cleared: %s" % e) from None
    except OSError as e:   # (the backups were made before the first change)
        raise chapterpack.PackError("the clear stopped: %s (the backups in save_backups and hodmods\\_backups hold "
                                    "what was there)" % e) from None


# ---------------------------------------------------------------- game mods' own packages (hodlib/modpackage.py)
def _hodmod_package_number(cfg, spec, taken, free_now):
    """A free package number for a game mod's package: at most its max_package (chapterpack.top_package), not the
    numbers custom enemies need unless it must be that low."""
    top = chapterpack.top_package(wide_text_banks(cfg), spec["max_package"])
    best = _best_package([n for n in free_now if n not in taken], top)
    if best is None:
        raise chapterpack.PackError("no free package number up to %d is left for %s" % (top, spec["title"]))
    return best


_PKG_DIRTY = [False]   # (game mods changed while the game ran: their packages are put right once it is closed)
_PKG_NOTES = []        # (what the last sync had to say: shown on the page)
_IN_SYNC = [False]     # (a sync is running: the state() it asks for numbers never starts another)
_PKG_FAILED = [None]   # (the wanted set of the last sync that failed: the page's look doesn't retry it each time)
_PKG_BUILDING = []     # (the last sync's failures that are only host library builds running: Start waits for those)
_WAIT = {"token": None, "pressed": 0.0, "anyway": False, "play": None}   # (anyway, play: launch_game's, kept for the start
#                                                                         after the build)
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


def _wait_arm(pressed=None, anyway=False, play=None):
    """A new Start press: it replaces any waiting one -> its token. anyway, play: launch_game's, for the start
    after the build."""
    token = object()
    with _WAIT_LOCK:
        _WAIT.update(token=token, pressed=pressed or time.time(), anyway=bool(anyway), play=dict(play) if play else None)
    return token


def _wait_cancel(token=None, why=None):
    """End the wait (only token's, when given) -> whether a start was waiting. why: the page is told the waiting start
    was called off; without it the "waiting" message is only cleared (msg "": the page shows nothing new), as when the
    request that cancels it has its own result to show."""
    with _WAIT_LOCK:
        was = _WAIT["token"] is not None and (token is None or _WAIT["token"] is token)
        if was:
            _WAIT.update(token=None, pressed=0.0, anyway=False, play=None)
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


# The format 2 mods share one package (hodlib/sharedpack.py), made from all of them that are on.
SHARED_KEY = (mod2check.SHARED_ID, mod2check.SHARED_PACKAGE)   # (its key in modpackage.installed)
SHARED_PARTS = os.path.join(DATA, "shared_parts")              # (the files with no number in them, kept between starts)


def _shared_mods(cfg, mods):
    """[(mod entry, sharedpack.Want)] of the format 2 mods in the shared package (hodmods.Mods.shared_wants)."""
    return HODMODS.shared_wants(mods, HODMODS.fork_has(cfg, charmodules.ART_NAMES), HODMODS.fork_has(cfg, mod2check.LOOKS),
                                marketplace(cfg))


def _pkg_want_keys(wanted, shared):
    """The packages the mods that are on want, as a set _pkg_have_keys is compared with. The shared one's key has its
    mods, order and versions in it."""
    return frozenset([(m["id"], s["id"]) for m, s in wanted] + (
        [SHARED_KEY + (sharedpack.signature([w for _m, w in shared]),)] if shared else []))


def _pkg_have_keys(mk):
    return frozenset(k + (sharedpack.read_info(e["folder"]).get("want"),) if k == SHARED_KEY else k
                     for k, e in modpackage.installed(mk).items())


def _has_packages(m):
    """Whether a parsed mod has files in a package of the content folder: its own, or the shared one."""
    return bool(m.get("packages") or m.get("mod2") and sharedpack.needs_package(m["mod2"]))


def _pkg_in_use(cfg):
    """Whether any game mod package is installed or any mod file has packages (else a sync has nothing to do)."""
    try:
        mk = marketplace(cfg)
        return any(modpackage.FOLDER_RE.match(d) for d in (os.listdir(mk) if os.path.isdir(mk) else [])) or \
            any(_has_packages(p.m) for p in HODMODS.patches())
    except (OSError, ValueError):
        return True   # (unsure: the sync finds out and says so)


def hodmod_packages_differ(cfg, mods=None):
    """Whether the installed game mods' packages are not the set the mods that are on want (cheap: names only); a set
    that failed last time counts as the same until something changes."""
    try:
        mk = marketplace(cfg)
        if not any(modpackage.FOLDER_RE.match(d) for d in (os.listdir(mk) if os.path.isdir(mk) else [])) and \
                not any(_has_packages(m["patch"].m) for m in (mods or []) if m.get("patch")) and \
                (mods is not None or not any(_has_packages(p.m) for p in HODMODS.patches())):
            return False   # (nothing uses packages: no scan)
        mods = HODMODS.list(cfg) if mods is None else mods
        want = _pkg_want_keys(_pkg_wanted(cfg, mods), _shared_mods(cfg, mods))
        have = _pkg_have_keys(mk)
    except (OSError, ValueError):
        return False
    return want != have and _PKG_FAILED[0] != (want, have, _free_count(cfg))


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
        mods = HODMODS.list(cfg)
        return (_pkg_want_keys(_pkg_wanted(cfg, mods), _shared_mods(cfg, mods)), _pkg_have_keys(marketplace(cfg)),
                _free_count(cfg))
    except Exception:  # noqa: BLE001
        return None


def _hodmod_packages_sync(cfg, failed):
    from hodlib import build_package, cotmkit
    _PKG_DIRTY[0] = False
    mk, hd = marketplace(cfg), headers_dir(cfg)
    notes = []
    shared, scanned = [], None   # (the format 2 mods in the shared package, and the scan that numbered their items)
    try:
        if any(p.m.get("mod2") for p in HODMODS.patches()):
            mods, scanned = HODMODS.scan(cfg)
            wanted, shared = _pkg_wanted(cfg, mods), _shared_mods(cfg, mods)
        else:
            wanted = _pkg_wanted(cfg)
        dup = []
        have = modpackage.installed(mk, dup)
    except (OSError, hodmod.PatchError) as e:
        failed.append(str(e))
        return notes + ["game mods' packages could not be checked (%s)" % e]
    keys = {(m["id"], s["id"]) for m, s in wanted}
    stay = keys | ({SHARED_KEY} if shared else set())
    for inst in [v for k, v in have.items() if k not in stay] + dup:   # (off, gone, unreadable or a second copy:
        try:                                                           # out first, so their numbers are free again)
            modpackage.uninstall(mk, hd, inst["package"], inst["name"])
        except modpackage.ModPackageError as e:
            notes.append(str(e))
            failed.append(str(e))
    free_now, wide = [], wide_text_banks(cfg)
    if any(not have.get((m["id"], s["id"])) or
           have[(m["id"], s["id"])]["package"] > chapterpack.top_package(wide, s["max_package"]) for m, s in wanted) or \
            shared and (SHARED_KEY not in have or have[SHARED_KEY]["package"] > chapterpack.top_package(wide)):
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
    def body_note(m, spec, files):   # (a character's body made on this PC: the scan can't tell, so the mod goes in and
        # the page says what is missing)
        body = ((spec.get("seatless") or {}).get("names") or {}).get("body")
        why = modpackage.body_problem(files, body) if body in files else ""
        if why:
            notes.append("%s: %s" % (m["title"], why))
    short_art = HODMODS.fork_has(cfg, charmodules.ART_NAMES)   # (its characters' menu pictures by their short names)
    fork_ids = HODMODS.fork_has(cfg, forkchars.FEATURE)   # (an OpenHoD build whose stamp lists "ids" reads each package's
    # openhod_ids.json: the Mod Loader writes the characters' declarations, hodlib/forkchars.py)
    taken = {have[SHARED_KEY]["package"]} if shared and SHARED_KEY in have else set()
    # (the installed packages of this sync's mods not made yet, by folder: a package whose file is still in one of them,
    # e.g. a host character's seat body file when a seat moved, takes that one out first; it is made again below)
    pending = {have[k]["name"]: have[k] for k in keys if k in have}
    for m, spec in wanted:
        inst = have.get((m["id"], spec["id"]))
        if inst:
            pending.pop(inst["name"], None)
        pkg = inst["package"] if inst and inst["package"] <= chapterpack.top_package(wide, spec["max_package"]) else None
        try:
            spec = hodmod.start_package(spec, (m.get("check") or {}).get("plan"))   # (this start's item numbers in
            # its def-clone: a changed number changes the def, so the content hash below makes it again)
            kit = cotmkit.spec_of(m["patch"].m, m.get("builtin"), m["kit_names"]) if m.get("kit_names") else None
            local = kit and spec["id"] == kit.package_id   # (a kit without slots: its shot modules' names on this PC)
            if local:
                spec = cotmkit.local_package(spec, kit)
            bench = _start_bench(m, spec)   # (benched: its record at its parking id, its files at bench names)
            made_spec = spec
            sl = _start_seatless(m, spec)   # (OpenHoD "char-modules": its character by its tag, hodlib/charmodules.py)
            spec = modpackage.seatless(spec, *sl, short_art) if sl else modpackage.bench(spec, *bench) if bench else \
                modpackage.reseat(spec, _start_seat(m, spec))   # (this start's seat: its def, art and names)
            res = HODMODS.resources_of(m["patch"])
            extra = _seatless_extra(m, sl) if sl else None

            def ids_of(files, spec=spec, made_spec=made_spec, m=m, extra=extra, sl=sl):   # (an OpenHoD build's
                # character declarations: openhod_ids.json in the package, hodlib/forkchars.py; the files are hashed
                # with it; a seatless one's host_values from its assembled weapon table, E-3)
                if extra and sl:
                    hv = charmodules.host_values_from_files(sl[1], files)
                    extra = {k: dict(v, **({"host_values": charmodules.host_values_decl(hv)} if hv else {}))
                             for k, v in extra.items()}
                return forkchars.add_ids(files, spec, m["patch"].m.get("characters"), made_spec, extra) \
                    if fork_ids else files
            if pkg is not None:   # (number 0 is a number too)
                try:
                    files = ids_of(modpackage.assemble(spec, m["patch"].files, res, pkg, read, mod_id=m["id"]))
                except (modpackage.ModPackageError, OSError, hodmod.PatchError) as e:
                    if inst["sha256"] and chapterpack.header_whole(hd, inst["name"]):
                        notes.append("%s: its package %s stays as installed (it can't be made again now: %s)" % (
                            m["title"], spec["title"], e))
                        taken.add(pkg)
                        continue
                    raise
                if modpackage.content_hash(files, spec["title"]) == inst["sha256"] and \
                        chapterpack.header_whole(hd, inst["name"]) and \
                        all(os.path.isfile(p) and os.path.getsize(p) == len(b) for p, b in
                            ((os.path.join(inst["folder"], *r.split("/")), b) for r, b in files.items())):
                    taken.add(pkg)
                    body_note(m, spec, files)
                    late = clashes(files, inst["name"])   # (a DLC or package added since may carry one of its files)
                    if late:
                        notes.append("%s: its package %s has %s, which %s has too (the game reads only one of them)" % (
                            m["title"], spec["title"], late[0][0], late[0][1]))
                    continue   # (as it should be)
            else:
                if inst:   # (installed above the number it may have now)
                    modpackage.uninstall(mk, hd, inst["package"], inst["name"])
                pkg = _hodmod_package_number(cfg, spec, taken, free_now)
                files = ids_of(modpackage.assemble(spec, m["patch"].files, res, pkg, read, mod_id=m["id"]))
            body_note(m, spec, files)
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
                                                  else {}),   # (its identity: identity.json numbers, C1)
                **({"modules": {n: kit.local(n) for n in kit.shots}} if local else {})))   # (enemyproxy
            # ._kit_package_shots: which of its shot modules is which)
            taken.add(pkg)
            other_dirs.append(own_name)   # (the packages after it in this sync are checked against it too)
        except Exception as e:  # noqa: BLE001  (whatever goes wrong with one package is told, and recorded below)
            msg = "%s: its package %s could not be installed (%s)" % (m["title"], spec["title"], e)
            notes.append(msg)
            failed.append(msg)
    if shared:   # (after the others: its items' numbers come after the ones in their tables)
        _shared_package_sync(cfg, shared, scanned, have.get(SHARED_KEY), mk, hd, taken, free_now, notes, failed)
    _player_modules(cfg, wanted, mk, notes, failed)   # (their host libraries in the installed packages, before the list)
    _character_hosts(cfg, wanted + [(m, None) for m, _w in shared], mk, notes, failed)   # (host characters' seat modules, hodlib/playerhost ensure_host)
    _mod_enemy_kits(cfg, wanted + [(m, None) for m, _w in shared], mk, notes, failed, read)   # (the CotM enemies' kit and host libraries, hodlib/cotmkit)
    notes.extend(_same_sprite_notes(cfg, mk, wanted))
    _relist(cfg, notes)   # (a build that deletes unlisted packages lists the new set)
    _PKG_NOTES[:] = notes
    try:   # (a set that failed is not tried again on every look at the page: Apply, Start or a change tries again)
        _PKG_FAILED[0] = (_pkg_want_keys(wanted, shared), _pkg_have_keys(mk), _free_count(cfg)) if failed else None
    except OSError:
        _PKG_FAILED[0] = None
    return notes


SAME_SPRITE = ("%s and %s have different sprite files of one name (%s). The game tells sprites apart by their file name only, so one of the two may "
               "look like the other: a mod's author has to rename it")


def _level_title(folder):
    """The title of the installed level in `folder` as its mod.json has it, "" without one."""
    try:
        with open(os.path.join(folder, "mod.json"), encoding="utf-8") as f:
            t = json.load(f).get("title")
        return " ".join(t.split())[:60] if isinstance(t, str) else ""
    except (OSError, ValueError, AttributeError, RecursionError):
        return ""


def _same_sprite_notes(cfg, mk, wanted):
    """What the installed packages of format 1 mods share by a sprite's bare file name with each other or with an installed level
    (modpackage.shared_sprites); format 2 mods' sprites are named after their UUIDs."""
    from hodlib import customenemies
    from hodlib.gamepaths import OFFICIAL_NAMES
    try:
        inst = modpackage.installed(mk)
        mine = {inst[k]["folder"]: m["title"] for m, s in wanted for k in [(m["id"], s["id"])] if k in inst}
        levels = {e["folder"]: e["name"] for e in ({"folder": f, "name": os.path.basename(f)} for n, f in customenemies.package_folders(mk).items()
                                                    if n not in OFFICIAL_NAMES) if e["folder"] not in mine}
        out = {}
        for f, a, b in modpackage.shared_sprites(list(mine), list(levels)):
            if mine.get(b) != mine[a]:   # (two packages of one mod: its author's own business)
                out.setdefault((mine[a], mine.get(b) or _level_title(b) or levels[b]), []).append(f)
        return [SAME_SPRITE % (a, b, ", ".join(fs[:3])) for (a, b), fs in list(out.items())[:5]]
    except (OSError, ValueError, KeyError):   # (a note: never stops the sync)
        return []


def _shared_package_sync(cfg, shared, scanned, inst, mk, hd, taken, free_now, notes, failed):
    """The shared package of the format 2 mods (hodlib/sharedpack.py) as this start needs it. shared: _shared_mods's;
    scanned: the scan's hodmod.Stack; inst: the installed one (modpackage.installed's entry) or None."""
    from hodlib import build_package, customenemies, itemslots, sharedloot
    titles = {m["uuid"]: m["title"] for m, _w in shared}
    wants = [w for _m, w in shared]

    def loot(mods):
        foes = any(d.enemy.source != "game" for m in mods for d in m.drops)
        return sharedloot.entries(mods, sharedloot.library_reader(), sorted({r for w in wants for r in w.records}),
                                  customenemies.kit_enemy_bases() if foes else ())
    try:
        top = chapterpack.top_package(wide_text_banks(cfg))
        pkg = inst["package"] if inst and inst["package"] <= top else _hodmod_package_number(
            cfg, {"max_package": sharedpack.MAX_PACKAGE, "title": "the mods' shared package"}, taken, free_now)
        taken.add(pkg)
        cache = sharedpack.Cache(SHARED_PARTS)
        has_loot = any(w.mod.chests or w.mod.drops for w in wants) and scanned.mod2.env.has(mod2check.LOOT)
        p = sharedpack.plan(wants, scanned.mod2.taken_now(mk), scanned.original, pkg, cache,
                            HODMODS.fork_has(cfg, itemslots.EXT_FEATURE), loot if has_loot else None,
                            sharedpack.others(wants, getattr(scanned, "slots", None)),
                            scanned.get, sharedpack.package_reader(mk))
        notes.extend(p.notes)
        for u, why in p.failed.items():
            msg = "%s: its files could not be made (%s)" % (titles.get(u, u), why)
            notes.append(msg)
            failed.append(msg)
        if not p.mods:
            if inst:
                modpackage.uninstall(mk, hd, inst["package"], inst["name"])
            return
        if not (inst and sharedpack.in_place(inst["folder"], p, hd)):
            sharedpack.install(p, mk, hd, build_package.header_template(hd), inst["folder"] if inst else None)
        cache.sweep()
    except Exception as e:  # noqa: BLE001  (whatever goes wrong is told, and recorded: the start stops on it)
        msg = "the package of the mods %s could not be installed (%s)" % (", ".join(titles.values()), e)
        notes.append(msg)
        failed.append(msg)


STALE_ENEMY = ("%s in the level in %s is from before its game mod's last change: it runs without the mod's script until you "
               "install the level again")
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
        kit = cotmkit.spec_of(m["patch"].m, m.get("builtin"), m.get("kit_names"))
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
        bad, stale = [], []
        with _REFRESH_LOCK:   # (the build's then() and a page look: one at a time)
            if not enemyproxy._game_running(exe):
                try:
                    customenemies.refresh_mod_hosts(mk, failed=bad, stale=stale)
                except OSError:
                    pass
        for d, title in stale:   # (it can be played: no reason to refuse the start)
            msg = STALE_ENEMY % (title, os.path.basename(d))
            if msg not in notes:
                notes.append(msg)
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
                "few minutes each), and its enemies can't be played until then")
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
        if any(re.match(r"icon%s_.*\.dds\Z" % pkgnum.NUM, n, re.I) for n in names):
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
    if p.get("profile") in playerhost.profiles():
        kits = []   # (the mods whose enemy kit package is installed: (mod, spec, installed package))
        there = [(mod_id, (mod_id, pkg_id)) for mod_id, pkg_id in inst if (mod_id, pkg_id) != SHARED_KEY]
        if SHARED_KEY in inst:   # (the format 2 mods in the shared one)
            there += [(x[1], SHARED_KEY) for x in sharedpack.read_info(inst[SHARED_KEY]["folder"]).get("mods") or []]
        mods = HODMODS.by_id() if there else {}   # (once: the page asks every few seconds, and there can be 100)
        for mod_id, at in sorted(there, key=str):
            kit, (mp, spec) = inst[at], HODMODS.kit_of(mod_id, mods)
            if spec and spec.key == at:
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


def _item_words_serve(cfg):
    """The installed chapters' item words moved to this start's numbers (docs/research/ITEM_WORDS_AT_START.md): each
    chapter's item map by UUID against this start's numbering, its changed set files and enemy table served from the
    start's redirect table (content: rows; the install is never written). Only on an OpenHoD build that serves content
    rows (format 2 items run only there). Never stops the start -> [notes]."""
    at = getattr(HODMODS, "start_item_at", None)
    if not at or not HODMODS.fork_serves_content(cfg):
        return []
    from hodlib import itemwords
    taken = []
    if HODMODS.start_redirects:
        try:
            with open(HODMODS.start_redirects, encoding="utf-8") as f:
                taken = [ln.split("\t", 1)[0] for ln in f.read().splitlines() if "\t" in ln]
        except OSError:
            pass
    try:
        extra, notes = itemwords.plan(packages(cfg), at, taken)
    except OSError as e:
        return ["The installed chapters keep their item numbers this start (%s)" % e]
    if extra:
        try:
            HODMODS.add_redirects(extra, HODMODS._game_data(cfg), marketplace(cfg), label="an installed chapter's items",
                                  sub="items", what="installed chapters' files with their item words moved to this "
                                                     "start's numbers (hodlib/itemwords.py)")
        except (hodmod.PatchError, OSError) as e:
            return notes + ["The installed chapters keep their item numbers this start (%s)" % e]
    return notes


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


def _start_seatless(m, spec):
    """(character uuid, template) when the character of mod entry `m`'s package `spec` is seatless this start (its
    scan's plan "seatless": OpenHoD "char-modules", OPENHOD_CHAR_MODULES.md T-2), else None."""
    sl = ((m.get("check") or {}).get("plan") or {}).get("seatless") or {}
    if not sl:   # (the seat route: nothing more read)
        return None
    for c in m["patch"].m.get("characters") or []:
        if isinstance(c, dict) and c.get("package") == spec["id"] and sl.get(c.get("uuid")):
            return c["uuid"], sl[c["uuid"]]
    return None


def _seatless_extra(m, sl):
    """{character uuid: its declaration's seatless keys} (charmodules.decl_extra, T-6) for _start_seatless's (uuid,
    template): with "equips" when items name it (its manifest equips plus the plan's "seatless_items", T-8)."""
    u, t = sl
    ex = charmodules.decl_extra(u, t)
    items = (((m.get("check") or {}).get("plan") or {}).get("seatless_items") or {}).get(u)
    if items:
        c = next((c for c in m["patch"].m.get("characters") or [] if isinstance(c, dict) and c.get("uuid") == u), {})
        ex["equips"] = charmodules.equips_with_items(c.get("equips"), items)
    return {u: ex}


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
    images = {}   # (OpenHoD "char-modules": (template, player slot base) -> [(mod entry, package id)], T-3)
    for m in mods.values():
        if not hodmod.host_characters(m["patch"].m):
            continue
        plan = (m.get("check") or {}).get("plan") or {}
        if plan.get("seatless") is not None:   # (no seats: one template image per template, in every package of a
            for c in m["patch"].m.get("characters") or []:   # character on it)
                u = c.get("uuid") if isinstance(c, dict) else None
                t, b = (plan.get("seatless") or {}).get(u), (plan.get("seatless_bases") or {}).get(u)
                if t and b is not None and c.get("package"):
                    images.setdefault((t, b), []).append((m, c["package"]))
            continue
        try:
            want += [(m, spec, hb) for spec, hb in playerhost.hosts_of_mod(m["patch"].m, _host_seats(m))]
        except playerhost.PlayerHostError as e:
            msg = "%s: its character host can't be made (%s)" % (m["title"], e)
            notes.append(msg)
            failed.append(msg)
    if not want and not images:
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
    keep = {}   # (the shared package holds the images of several templates)
    if SHARED_KEY in have:
        keep[have[SHARED_KEY]["folder"]] = {
            charmodules.template_guest(t).rpartition("/")[2][:-4] for (t, _b), users in images.items()
            if any(m["patch"].m.get("mod2") for m, _pid in users)}
    for (t, b), users in sorted(images.items()):   # (one build per image, placed in each of its characters' packages)
        places = [SHARED_KEY if m["patch"].m.get("mod2") else (m["id"], pid) for m, pid in users]
        folders = list(dict.fromkeys(have[k]["folder"] for k in places if k in have))
        if not folders:
            continue
        m0 = users[0][0]
        try:
            # (the shared package has several characters on one image, so nothing of one character is baked in)
            r = playerhost.ensure_image(folders, t, b, exe, mk, mod=(m0["id"], m0["version"]), then=then,
                                        values={} if SHARED_KEY in places else None, keep=keep)
        except (OSError, ValueError, playerhost.PlayerHostError) as e:
            r = {"state": "failed", "text": "its character's template module could not be put in place (%s)" % e}
        if r["state"] != "ready":
            msg = "%s: %s" % (" / ".join(sorted({m["title"] for m, _ in users})), r["text"])
            notes.append(msg)
            failed.append(msg)
            if r["state"] == "building":
                _PKG_BUILDING.append(msg)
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
        token, pressed, anyway, play = _WAIT["token"], _WAIT["pressed"], _WAIT["anyway"], _WAIT["play"]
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
                    _WAIT.update(token=None, pressed=0.0, anyway=False, play=None)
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
                launch_game(pressed, anyway, play)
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
        prepare = bool(made and cfg.get("exe"))

        def then():   # (the copy the files came from is linked: Settings > Your games)
            from hodlib import gamelibrary
            gamelibrary.of(DATA).link_quietly(dump, kind)
            if prepare:
                HODMODS.prepare(cfg, mid)
        try:   # (its files made from them in the same job: the next look at the page finds them made, never a check
            # that makes them while the page waits)
            return {"ok": True, "job": HODMODS.jobs.start(
                res, sid, dump, then=then, then_what="Making the mod's files from them and your game files (a few seconds)"
                if prepare else "Linking your copy")}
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
        if job and job["state"] != "running":   # (the files are there or not: in a room, what is missing is looked at again)
            FORK_ONLINE.recheck()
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
         "then choose it here. It is the folder user beside OpenHoD unless its settings say otherwise.")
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
        raise chapterpack.PackError("choose OpenHoD first (Change, above)")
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


ANDROID_ZIP_LOCK = threading.Lock()


def android_zip(to, saves):
    """Settings' Android game zip: the game's own assets (the folder with default.xex) and, with saves, the saves and DLC
    folder (the game's save_location, else Settings' content folder) into TO, for OpenHoD's Android app ("Choose a zip")."""
    if not to:
        raise ValueError("no file chosen")
    cfg = config()
    exe = gamepaths.game_exe(cfg.get("exe")) or cfg.get("exe")
    if not exe:
        raise ValueError("choose the game first (Settings: the game's program)")
    assets = next((a for a in (androidzip.find_assets(c) for c in gamepaths.game_data_candidates(exe)) if a), None)
    if not assets:
        raise ValueError("the game's extracted files (a folder with default.xex) were not found next to the game")
    folder = None
    if saves:
        # (Settings' content folder first: the loader reads saves and DLC there and warns when the game uses another)
        folder = cfg.get("content_root") or next((c["path"] for c in gamepaths.save_location_root(exe)), None)
        if not folder or not os.path.isdir(folder):
            raise ValueError("the save folder was not found (Settings: the content folder)")
    if not ANDROID_ZIP_LOCK.acquire(blocking=False):
        raise ValueError("a zip is being made already")
    try:
        r = androidzip.make(assets, to, folder)
    finally:
        ANDROID_ZIP_LOCK.release()
    r.update(assets=assets, saves=folder)
    return r


def reveal(what):
    """Open a folder of the game or the tools in Windows Explorer (this PC only: the page is local)."""
    path, select = reveal_target(what)
    from hodlib import dialogs
    dialogs.show_folder(path, select)
    return path


def new_mod_info():
    """The Mods pane's New mod... dialog: the skeleton kinds (hodlib/modnew.py, as `hodtools new`) and the folder it
    offers first (Documents when there is one, else the user's folder)."""
    from hodlib import modnew
    home = os.path.expanduser("~")
    docs = os.path.join(home, "Documents")
    return {"kinds": [{"id": k, "label": modnew.KIND_LABELS.get(k, k)} for k in modnew.KINDS],
            "folder": docs if os.path.isdir(docs) else home}


def open_folder(path):
    """Open a folder in the system's file manager."""
    from hodlib import dialogs
    dialogs.show_folder(path)


def new_mod(req):
    """The Mods pane's New mod... (T-loader-new-mod-button): {kind, name, title, folder} -> a working mod skeleton at
    <folder>\\<name> made by hodlib/modnew.create (what `hodtools new` makes: it packs and checks as it is), the folder
    then opened in Explorer. Nothing of the game or the loader's setup changes. -> {"path", "pack", "check"} (the next
    steps' commands), or {"error"} for a missing folder, a bad kind, name or title, or a folder that already exists."""
    from hodlib import modnew
    kind, name = str(req.get("kind") or ""), str(req.get("name") or "").strip()
    folder, title = str(req.get("folder") or "").strip(), str(req.get("title") or "").strip() or None
    if not folder or not os.path.isabs(folder) or not os.path.isdir(folder):
        return {"error": "Choose an existing folder to make the mod in"}
    try:
        dst = modnew.create(kind, name, os.path.join(folder, name), title)
    except (ValueError, OSError) as e:
        return {"error": str(e)}
    open_folder(dst)
    # (the whole command: hodtools is not on the PATH of a player who unzipped the package)
    tool = '"%s"' % apprun.program() if apprun.COMPILED else "hodtools"
    return {"path": dst, "pack": '%s pack "%s"' % (tool, dst),
            "check": '%s check "%s"' % (tool, os.path.join(dst, name + hodmod.EXT))}


def new_mod_pack(req):
    """New mod... > Pack and add: {folder} -> <folder>\\<id>.hodmod, packed and checked as `hodtools pack` does it (the
    page then adds that file like any other). -> {"path", "notes"}, or {"error"}."""
    from hodlib import modpack
    folder = str(req.get("folder") or "").strip().strip('"').strip()
    if not folder or not os.path.isabs(folder) or not os.path.isdir(folder):
        return {"error": "choose your mod's folder first (the one Make made)"}
    if not os.path.isfile(os.path.join(folder, "hodmod.json")):
        return {"error": "there is no hodmod.json in that folder: choose the mod's own folder"}
    try:
        mod_id, data, notes = modpack.pack(folder)
        out = os.path.join(folder, mod_id + hodmod.EXT)
        with open(out + ".tmp", "wb") as f:   # (whole or not at all: the file before stays on an error)
            f.write(data)
        os.replace(out + ".tmp", out)
    except json.JSONDecodeError as e:
        return {"error": "a JSON file has a mistake: %s" % e}
    except Exception as e:  # noqa: BLE001  (the player's own files, half written: any reason goes to the page)
        return {"error": str(e) or type(e).__name__}
    return {"path": out, "notes": notes}


def _after_hodmods_change(cfg, running):
    """After the game mods' stored state changed: their own packages made again (or once the game is closed) -> notes."""
    if not running:   # (their own packages)
        return hodmod_packages_sync(cfg)
    if any(_has_packages(m["patch"].m) for m in HODMODS.list(cfg) if not m.get("broken")) or \
            modpackage.installed(marketplace(cfg)):
        _PKG_DIRTY[0] = True
        return ["game mods' own packages change once the game is closed"]
    return []


def apply_hodmods(cfg, changes, order, running=None):
    """The game mods' plan stored as Install does (hodmods.Mods.apply), then their packages -> notes."""
    running = game_running() if running is None else running
    notes = HODMODS.apply(cfg, changes, order, running=running)
    return notes + _after_hodmods_change(cfg, running)


def _listed(cfg):
    """The game mods as the page lists them: without those that are part of the game (a profile that names one keeps it)."""
    return [m for m in HODMODS.list(cfg) if not m.get("built_in")]


def _profile_store(cfg):
    """PROFILES as the chosen game reads them: without what is part of it."""
    from hodlib import builtinmods
    exe = cfg.get("exe")
    return PROFILES.without(lambda e: builtinmods.is_built_in(exe, e["id"], e.get("uuid") or None)) if builtinmods.built_in(exe) \
        else PROFILES


def _profiles_shown(cfg, mods):
    """The profiles as the page shows them, against a scan's mods: without what is part of the game."""
    return profiles.summary(_profile_store(cfg), [m for m in mods if not m.get("built_in")])


def profiles_api(action, req):
    """Mod profiles (modloader/profiles.py): list, save {name, replace}, rename {name, new}, duplicate {name, new},
    delete {name}, export {name, path}, import {path}, switch {name}. Only switch changes what Start starts."""
    name = str(req.get("name") or "")
    if action == "save":
        cfg = _need_configured()
        PROFILES.save(name, _listed(cfg), replace=bool(req.get("replace")))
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
        mods = _listed(cfg) if cfg.get("exe") and cfg.get("content_root") else []
        p = PROFILES.find(_profile_store(cfg).read(), p["name"]) or p
        return {"ok": True, "name": p["name"], "mods": profiles.resolve(p, mods)}
    elif action == "switch":
        cfg = _need_configured()
        d = _profile_store(cfg).read()
        p = PROFILES.find(d, name)
        if not p:
            raise profiles.ProfileError("no profile named %s" % name)
        mods = _listed(cfg)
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
    mods = _listed(cfg) if cfg.get("exe") and cfg.get("content_root") else []
    return dict(_profiles_shown(cfg, mods), ok=True)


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
        mods = [m for m in _listed(cfg) if not m.get("broken")]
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
        FORK_ONLINE.recheck()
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


FORK_BROWSE = {"fork-build": "Choose the OpenHoD build's folder (it holds %s and openhod.json)" % buildtarget.exe_name(),
               "fork-dest": "Choose where OpenHoD goes: an empty folder, or the folder to make it in",
               "make-files": "Choose the folder with your Xbox 360 files: the game, title update 2 and your DLC",
               "fork-data": "Choose your game data folder (it holds data\\stage; OpenHoD's is called assets)",
               "fork-update": "Choose your title update's folder",
               "fork-dlc": "Choose a folder with your DLC package files"}


def browse(kind, initial=""):
    """A path the player picks in the system's own dialog ("" when they cancel)."""
    from hodlib import dialogs
    with DIALOG_LOCK:
        if kind == "exe":
            p = dialogs.open_file("Where is OpenHoD's program (OpenHoD.exe)?", [("Programs", "*.exe")], initial) \
                if os.name == "nt" else dialogs.open_file("Where is OpenHoD's program (%s)?" % buildtarget.exe_name(),
                                                          [("Programs", "*")], initial)
        elif kind == "folder":
            p = dialogs.pick_folder("Choose the folder where OpenHoD keeps your saves and DLC", initial)
        elif kind == "openhod-folder":
            p = dialogs.pick_folder("Choose OpenHoD's folder (it holds %s)" % buildtarget.exe_name(), initial)
        elif kind == "list":
            p = dialogs.open_file("Import a mod list", [("Mod lists", "*" + modlist.EXT)], initial)
        elif kind == "music":
            p = dialogs.open_file("Add a music pack", [("Music packs", "*" + musicpack.EXT),
                                                       ("Older music packs (zip or Xbox content file)", "*.*")], initial)
        elif kind == "music-folder":
            p = dialogs.pick_folder("Choose an unpacked music pack folder (it holds 000info and data)", initial)
        elif kind.startswith(("dump:", "rom:")):   # a game mod's resources: the player's own disc or ROM (hodlib/dumps.py)
            from hodlib import dumps
            rom_only = kind.startswith("rom:") and kind[4:] in dumps.COLLECTION_KINDS   # (a chapter's enemies: never from a Steam collection)
            kind = "dump:" + kind.split(":", 1)[1]
            if kind[5:] not in dumps.EXTENSIONS:
                return ""
            exts = [e for e in dumps.pick_extensions(kind[5:]) if not (rom_only and e == ".exe")]   # (a .zip holding one too)
            what = {"ps1-disc": "PS1 disc images", "nds-rom": "NDS ROMs", "gba-rom": "GBA ROMs",
                    "nes-rom": "NES ROMs", "pc98-hdi": "PC-98 hard-disk images",
                    "dxlib-game": "The game's program (.exe), in the folder where it is installed",
                    "png-game": "The game's program (.exe), in the folder where it is installed",
                    "inti-game": "The game's program (COTM.exe in its exe folder, or game.exe), where it is "
                                 "installed",
                    "pc-game": "The game's program (.exe), in the folder where it is installed",
                    "j2me-jar": "J2ME phone games (.jar)"}[kind[5:]]
            what += "" if kind[5:] in dumps.FOLDER_KINDS else " (or a .zip of one)"
            if kind[5:] in dumps.COLLECTION_KINDS and not rom_only:   # (Konami's Steam collections: hodlib/m2collection.py)
                what += " or a Castlevania collection's game.exe (Steam)"
            p = dialogs.open_file("Choose your own copy of the game", [(what, ";".join("*" + e for e in exts))], initial)
        elif kind == "game":   # (Settings > Your games: any game file)
            p = dialogs.open_file("Choose your own copy of a game", [
                ("Games (ROMs, discs, .zip, a PC game's program)", "*.gba;*.nds;*.nes;*.iso;*.bin;*.cue;*.chd;*.hdi;*.nhd;*.jar;*.zip;*.exe"),
                ("All files", "*.*")], initial)
        elif kind == "games-folder":
            p = dialogs.pick_folder("Choose the folder with your games", initial)
        elif kind == "romtiles":   # (a chapter whose tiles come from the player's own ROM: hodlib/romtiles.py)
            p = dialogs.open_file("Choose your own GBA or DS ROM (or Order of Shadows .jar)", [(
                "GBA or DS ROMs, J2ME .jar (or a .zip of one)", "*.gba;*.nds;*.jar;*.zip")], initial)
        elif kind == "newmod-folder":   # (the Mods pane's New mod...: where the new mod's folder goes)
            p = dialogs.pick_folder("Choose the folder to make the new mod in (it gets a folder named after the mod)", initial)
        elif kind == "newmod-pack":   # (New mod... > Pack and add)
            p = dialogs.pick_folder("Choose your mod's folder (it holds hodmod.json)", initial)
        elif kind in FORK_BROWSE:   # (Install or update OpenHoD...)
            p = dialogs.pick_folder(FORK_BROWSE[kind], initial)
            if p and kind == "fork-dest" and os.path.basename(p).lower() != "openhod" and os.path.isdir(p) and os.listdir(p):   # (D:\\Games: a new folder in it)
                p = os.path.join(p, "OpenHoD")
        elif kind == "android-zip":
            p = dialogs.save_file("Save the Android game zip", [("Zip", "*.zip")], initial, "zip")
        elif kind == "save-export":
            p = dialogs.save_file("Export the save", [("Saves", "*.hodsave")], initial, "hodsave")
        elif kind == "save-import":
            p = dialogs.open_file("Import a save", [("Saves", "*.hodsave;savedata.dat;*.zip"), ("All files", "*.*")], initial)
        elif kind == "save-export-phone":
            p = dialogs.save_file("Export the save for a phone", [("Saves for the Android app", "*.zip")], initial, "zip")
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
READ_ONLY_POSTS = {"/api/games/list", "/api/games/notice", "/api/games/link", "/api/games/unlink", "/api/games/search", "/api/games/search_state", "/api/games/search_link",
                   "/api/games/forget_folder", "/api/games/for_mod",   # (Settings > Your games: where files are, not what Start starts)
                   "/api/runtime/open", "/api/makegame", "/api/forkinstall", "/api/forkinstall/install", "/api/forkinstall/update", "/api/forkinstall/saveconvert", "/api/chaptermusic/set", "/api/launch","/api/launch_instance", "/api/instances", "/api/instances/copy_saves", "/api/state", "/api/window", "/api/overlay_style", "/api/last_mods", "/api/charorder", "/api/gamesettings", "/api/gamesettings/save", "/api/gamesettings/saves", "/api/saves", "/api/saves/clear",
                   "/api/saves/clear_options", "/api/saves/clear_selected", "/api/saves/give_character", "/api/saves/look", "/api/list/current",   # (saves/clear: a chapter's save data, not what Start starts)
                   "/api/list/export", "/api/hodmods/check", "/api/hodmods/resources/status", "/api/reveal", "/api/android/zip",
                   "/api/newmod", "/api/newmod/info", "/api/newmod/pack", "/api/list/declined", "/api/stores/list", "/api/stores/view", "/api/stores/remove_note",
                   "/api/stores/export", "/api/stores/import_plan", "/api/stores/import", "/api/stores/clear",
                   "/api/stores/restore", "/api/stores/delete", "/api/stores/prune",
                   "/api/save_backups",
                   "/api/profiles/list", "/api/profiles/save", "/api/profiles/rename", "/api/profiles/duplicate",
                   "/api/profiles/delete", "/api/profiles/export", "/api/profiles/import"}
# (stores: mod save data, not what Start starts; /api/list/check can add mods: add: true; it is a change. Profiles:
# their own file, not what Start starts; /api/profiles/switch is a change)


class Handler(webguard.Guard, http.server.BaseHTTPRequestHandler):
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
        url = urllib.parse.urlparse(self.path)
        if not self.local() or webguard.foreign(self.headers, url.path):
            return self.send_error(403)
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
            if url.path == "/api/runtime":   # (Microsoft's C++ runtime: static/msruntime.js asks while it is missing)
                return self.send_json({"need": msruntime.problem() or msruntime.problem(config().get("exe"))})
            if url.path == "/api/legal":   # (?text=terms or privacy: Credits & License)
                key = urllib.parse.parse_qs(url.query).get("text", [""])[0]
                if key not in legaltexts.SHOWN:
                    return self.send_json({"error": "no such text"}, 404)
                try:
                    return self.send_json({"text": legaltexts.plain(legaltexts.read(key, os.path.dirname(os.path.dirname(ROOT))))})
                except OSError as e:
                    return self.send_json({"error": str(e)}, 404)
            if url.path == "/api/chaptermusic":   # chapters above 32: their music picks and the track list (read-only)
                with LOCK:
                    return self.send_json(chapter_music_state(config()))
            if url.path == "/api/proxylog":   # the live log: ?start=0-4&offset=n&file=&mods=id,id (proxylog.py; read-only)
                q = urllib.parse.parse_qs(url.query)
                exe = gamepaths.game_exe(config().get("exe"))
                if not exe:
                    return self.send_json({"error": "no game is set up (Settings)"}, 400)
                mods = set(filter(None, q.get("mods", [""])[0].split(","))) or None
                start, offset = int(q.get("start", ["0"])[0]), int(q.get("offset", ["0"])[0])
                if forkstamp.is_fork(exe):   # (OpenHoD: its game log)
                    return self.send_json(dict(proxylog.read_fork(proxylog.fork_logs(exe, DATA), start, offset, mods,
                                                                  q.get("file", [""])[0]), openhod=True))
                return self.send_json(proxylog.read(os.path.join(os.path.dirname(exe), "hodmods"), start, offset, mods))
            if url.path == "/api/hodmods/dormant":   # what the newest OpenHoD save keeps for each game mod (read-only)
                with LOCK:
                    return self.send_json(dormant_content(config()))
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
            if charbuild.handle_get(self, url, urllib.parse.parse_qs(url.query), HODMODS.patches):   # Build a character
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
            if url.path.startswith("/api/forkonline/"):   # the fork online panel (F7): the start takes LOCK itself
                st = fork_online_route(url.path, json.loads(self.body(1 << 16) or b"{}"))
                return self.send_json(st, 400 if st["error"] else 200)
            if url.path in ("/api/modupdates/check", "/api/modupdates/install"):   # GitHub: never under the lock
                req = json.loads(self.body(1 << 12) or b"{}")
                if url.path == "/api/modupdates/check":
                    return self.send_json(updates_check(req.get("ids")))
                return self.send_json(update_install(str(req.get("id") or "")))
            if url.path in ("/api/newmod", "/api/newmod/info", "/api/newmod/pack"):   # the Mods pane's New mod...: a skeleton in a folder
                req = json.loads(self.body(1 << 12) or b"{}")             # the player picked (no change: outside the lock)
                if url.path == "/api/newmod/info":
                    return self.send_json(new_mod_info())
                r = new_mod_pack(req) if url.path == "/api/newmod/pack" else new_mod(req)
                return self.send_json(r, 400 if "error" in r else 200)
            if url.path == "/api/test/api_access":   # TEST ONLY (--test-api-access): a kit's game API access file
                if not TEST_API_ACCESS[0]:
                    return self.send_error(404)
                try:
                    return self.send_json(test_api_access(json.loads(self.body(1 << 12) or b"{}")))
                except (ValueError, OSError) as e:
                    return self.send_json({"error": str(e)}, 400)
            if url.path == "/api/android/zip":   # {to, saves}: the Android game zip (reads the game only; outside the lock)
                req = json.loads(self.body(1 << 12) or b"{}")
                try:
                    return self.send_json({"ok": True, "result": android_zip(str(req.get("to", "")), bool(req.get("saves")))})
                except (ValueError, OSError) as e:
                    return self.send_json({"error": str(e)}, 400)
            if url.path == "/api/reveal":   # {what}: Settings' Open in Explorer (no change: outside the lock)
                req = json.loads(self.body(1 << 12) or b"{}")
                return self.send_json({"ok": True, "path": reveal(str(req.get("what", "")))})
            if url.path == "/api/chapter/rom":   # {id}: its enemies' ROM picked (a native dialog): never under the lock
                req = json.loads(self.body(1 << 12) or b"{}")
                return self.send_json(chapter_rom(str(req.get("id", ""))))
            if url.path == "/api/chapter/rom_progress":   # what an Install takes from the linked copies right now (it holds the lock)
                from hodlib.scratch import ownrom
                return self.send_json({"now": dict(ownrom.NOW)})
            if url.path == "/api/chapter/build_enemies":   # {id}: starts it; {}: how it goes (own lock: a build takes minutes)
                req = json.loads(self.body(1 << 12) or b"{}")
                return self.send_json(build_enemies(str(req["id"])) if req.get("id") else build_enemies_status())
            if url.path == "/api/runtime/open":   # (always the one address, in the player's browser)
                return self.send_json({"ok": msruntime.open_download()})
            if url.path == "/api/makegame":   # OpenHoD from the player's own Xbox 360 files (its own job)
                try:
                    return self.send_json(make_game_route(json.loads(self.body(1 << 14) or b"{}")))
                except chapterpack.PackError as e:
                    return self.send_json({"error": str(e)}, 400)
            if url.path == "/api/browse":   # a native dialog can stay open a while: never under the lock
                req = json.loads(self.body(1 << 20) or b"{}")
                return self.send_json({"path": browse(req.get("kind", "mod"), req.get("initial", ""))})
            if url.path.startswith("/api/games/"):   # Settings > Your games (its own lock; a dialog or a look at files takes a while)
                from hodlib import gamelibrary
                try:
                    return self.send_json(games_route(url.path, json.loads(self.body(1 << 14) or b"{}")))
                except gamelibrary.LibraryError as e:
                    return self.send_json({"error": str(e)}, 400)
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
                        return self.send_json(dict(music_offer(tmp, os.path.basename(q.get("name", ["music pack"])[0]),
                                                               q.get("replace") == ["1"], True), ok=True))
                finally:
                    try:
                        os.remove(tmp)
                    except OSError:
                        pass
            if url.path.startswith("/api/charbuild/"):   # Build a character: a character from parts, added as a game mod
                req = json.loads(self.body(32 << 20) or b"{}")   # (its own animations and recordings ride along)
                with LOCK:
                    st = charbuild.handle_post(url.path, req, config(), _charbuild_add,
                                               lambda: {p.id: (p.uuid, p.m["title"]) for p in HODMODS.patches()})
                if url.path == "/api/charbuild/rom" and st.get("characters") and not req.get("linked"):
                    from hodlib import gamelibrary
                    gamelibrary.of(DATA).link_quietly(str(req.get("path")), "nds-rom")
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
            full = isinstance(e, OSError) and (e.errno == errno.ENOSPC or getattr(e, "winerror", None) in (39, 112))
            self.send_json({"error": "the disk is full: make room and try again (%s)" % e if full else "%s: %s" % (type(e).__name__, e)}, 500)

    def route(self, path, q):
        if path not in READ_ONLY_POSTS:   # (a change: a start waiting for a build was pressed for the set before it;
            #                                 the change's own result is what the page shows, except for the page's
            #                                 own call-off)
            _wait_cancel(why={"/api/launch/cancel": "a change was planned on the page (press Start again)",
                              "/api/launch/stop": "you pressed Cancel (press Start again when you want the game)"}
                         .get(path))
            FORK_ONLINE.recheck()   # (in a room: this player's setup is looked at again once the change is done)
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
                saveio.write_whole(dest, data)
            e = track(dest, True)
            return self.send_json({"ok": True, "mod": e, "older": older_export(e)})
        req = json.loads(self.body(1 << 20) or b"{}")
        if path == "/api/chaptermusic/set":   # {chapter, stage, boss, extra}: a chapter above 32's music picks (chaptermusic.py)
            return self.send_json(chapter_music_set(req))
        if path == "/api/music/add":   # {path, replace: the player said yes to {"ask"}}: a .hodmusic, an older pack's file, or an unpacked pack folder
            p = str(req.get("path") or "")
            if not (os.path.isfile(p) or os.path.isdir(p)):
                raise chapterpack.PackError("choose a music pack file or folder")
            return self.send_json(dict(music_offer(p, p, req.get("replace") is True, False), ok=True))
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
        if path == "/api/setup/save":
            return self.send_json(setup_save(req))
        if path == "/api/setup/copysaves":
            return self.send_json(setup_copy_saves(req))
        if path == "/api/forkinstall":   # the install/update page's state
            return self.send_json(fork_install_view())
        if path == "/api/forkinstall/install":
            return self.send_json(fork_install_do(req))
        if path == "/api/forkinstall/update":   # {build, check: only look, sure} or {action: "rollback", stamp}
            return self.send_json(fork_install_update(req))
        if path == "/api/forkinstall/saveconvert":   # {path, mode: "to-stock"|"to-openhod", dry}
            return self.send_json(fork_save_convert(req))
        if path == "/api/charorder":   # the character select order (OpenHoD): {order: [uuid]} stored, or just read
            return self.send_json(char_order_view(req.get("order")))
        if path == "/api/gamesettings":   # the fork's Game settings page (OPENHOD_LAUNCHER_SPEC.md 2.1): the file's values
            return self.send_json(game_settings_view())
        if path == "/api/gamesettings/save":   # {values: {key: value or null}, copy_saves: bool}
            return self.send_json(game_settings_save(req.get("values"), bool(req.get("copy_saves"))))
        if path == "/api/gamesettings/saves":   # {action: "backup"}: the save folder copied to loader_data/game_save_copies
            return self.send_json(game_settings_saves(req.get("action")))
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
        if path == "/api/last_mods":   # {on}: Settings > "Start with the last mods" (hodlib/laststart.py)
            last_mods_set(req.get("on") is not False)
            return self.send_json({"ok": True, "last_mods": last_mods_on()})
        if path == "/api/save_backups":   # {keep}: how many save backups made before starts are kept (pruned at once)
            try:
                keep, gone = savebackups.set_keep(DATA, req.get("keep"))
            except ValueError as e:
                raise chapterpack.PackError(str(e)) from None
            return self.send_json({"ok": True, "keep": keep, "removed": len(gone)})
        if path == "/api/survival_arena":   # {stage}: the arena Survival plays from the next start (null: none picked)
            if hodmod.fork_survival_chapters(config().get("exe")):   # (an old page)
                raise chapterpack.PackError("choose the chapter in the game, in Survival (Host Lobby, or Preparations)")
            survivalarena.save_choice(DATA, req.get("stage"))
            return self.send_json({"ok": True, "survival_arenas": survivalarena.loader_state(marketplace(config()), DATA)})
        if path == "/api/mods/add":
            p = req.get("path", "")
            if p.lower().endswith(hodmod.EXT) and os.path.isfile(p):   # a game mod: a copy goes in loader_data
                if os.path.getsize(p) > hodmod.MAX_ZIP:
                    raise hodmod.PatchError("that file is too large for a game mod")
                with open(p, "rb") as f:
                    data = f.read()   # (closed before add: it may be the older file add takes away)
                added = HODMODS.add(data, os.path.basename(p))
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
                mods = HODMODS.scan(cfg, HODMODS.planned(cfg, req.get("changes") or {}, req.get("order")))[0]
                return self.send_json({"hodmods": HODMODS.public(mods),
                                       "script_limit": script_limit(cfg, HODMODS.active(mods), packages(cfg))})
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
        if path == "/api/list/declined":   # {id, on}: the import's "I don't have them" for a mod's files
            return self.send_json(set_declined(str(req.get("id", "")), bool(req.get("on"))))
        if path == "/api/mods/replace":   # {id: the entry just added, old: the installed entry it is a newer export of}
            return self.send_json({"ok": True, "mod": replace_entry(str(req["id"]), str(req["old"]))})
        if path == "/api/mods/forget":
            forget(req["id"], bool(req.get("delete_file")))
            return self.send_json({"ok": True})
        if path.startswith("/api/dlc/names/"):   # DLC folders named after a renamed file: rename, back, leave, seen
            return self.send_json({"ok": True, "result": dlc_names_api(path.rsplit("/", 1)[1], req, _need_configured())})
        if path == "/api/headers/fix":   # installed packages whose header is missing or damaged: made again
            _need_game_closed()
            return self.send_json({"ok": True, "result": fix_headers(_need_configured())})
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
            FORK_ONLINE.arm(None)   # (a plain Play starts the fork offline, even after an online start that waited)
            lreq = req   # (optional {"play": {chapter, character, difficulty}}: an OpenHoD build starts straight into
            #               it. route() read the body above: a second self.body() waits forever, B-modloader-launch-body-reread)
            lplay = lreq.get("play") if isinstance(lreq, dict) else None
            if lplay is not None and not isinstance(lplay, dict):
                return self.send_json({"error": "play is {chapter, character, difficulty}"}, 400)
            try:
                return self.send_json({"ok": True, "launch": launch_game(play=lplay)})
            except NeedsEnemies as e:   # (the page's Start, {"ask": true}, offers what to do; others get the refusal)
                if not (isinstance(lreq, dict) and lreq.get("ask") is True):
                    raise
                return self.send_json({"ok": True, "needs_enemies": e.chapters})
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
            return self.send_json({"ok": True, "removed": uninstall_package(int(req["package"]), KEEP.get(str(req.get("keep"))))})
        if path == "/api/uninstall_editor":
            return self.send_json({"ok": True, "removed": uninstall_editor_level(int(req["package"]), str(req.get("folder", "")), KEEP.get(str(req.get("keep"))))})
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
        if path == "/api/saves/give_character":
            return self.send_json({"ok": True, "result": give_old_character(str(req["path"]), int(req["seat"]), str(req["character"]))})
        if path == "/api/saves/export":
            return self.send_json({"ok": True, "result": export_save(str(req["path"]), str(req["to"]))})
        if path == "/api/saves/export_phone":
            return self.send_json({"ok": True, "result": export_phone_save(str(req["path"]), str(req["to"]))})
        if path == "/api/saves/look":   # {path, from}: whether it is the Android app's zip, and what is in it
            return self.send_json(dict(look_phone_save(str(req["path"]), str(req["from"])), ok=True))
        if path == "/api/saves/import_phone":   # {path, from, player}
            return self.send_json({"ok": True, "result": import_phone_save(str(req["path"]), str(req["from"]), str(req.get("player") or "") or None)})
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
    ap.add_argument("--test-api-access", metavar="FOLDER", help=argparse.SUPPRESS)   # (Game-sense kits only:
    #   /api/test/api_access writes a game API access file into FOLDER; off without it)
    a = ap.parse_args()
    if a.test_api_access:
        TEST_API_ACCESS[0] = os.path.abspath(a.test_api_access)
        print("TEST: the game API access endpoint is on (files in %s only)" % TEST_API_ACCESS[0])
    url = "http://localhost:%d/" % a.port
    try:
        srv = Server(("127.0.0.1", a.port), Handler)
    except OSError:
        print("The loader is already running (or port %d is taken): opening %s" % (a.port, url))
        if not a.no_browser:
            apprun.open_url(url)
        sys.exit(1)
    print("HoD Mod Loader on", url)
    from hodlib import toolcaps
    toolcaps.follow(lambda: (config() or {}).get("exe"))   # (this process works on the game of its Settings)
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
        ONLINE.shutdown()
        srv.server_close()


if __name__ == "__main__":
    main()
