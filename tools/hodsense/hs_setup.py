"""hodsense part 12b: game set-up for `hodsense.py run KIT` (the kit file's "setup" block), generalised from the proven
single-player batch scripts (gt1a.py: copy, kit, level, mods, start, stop, remove) so a kit file names what it needs
and nothing is set up by hand:

  copy      <copy_dir>/game from <games_dir>/<source> ("game" default; never game_fresh_v060): assets and
            "HoD Editor Files" junctioned, logs empty, everything else copied with NO "game_*" ignore (the
            game-copy-ignore-patterns rule: that pattern drops game_ui0.dds and the stage crashes)
  kit       <copy_dir>/kit (or setup.kit; the copy is <copy_dir>/game: one fixed path, see copy_dir()): `git archive HEAD tools` + junctions to external/library/toolchain/HarmonyRecomp/rexglue-sdk,
            paths.json pointing at the copy, the proxy under test in tools/bin/hodproxy and next to the game
  level     a level JSON (made by its `make` script first) exported through the kit's editor and installed as the
            first free chapter by the kit's Mod Loader (or {"play": true}: kept for Play's copy name __playtest__)
  mods      .hodmod files added to the kit's Mod Loader, files extracted from the player's own sources (ROMs,
            collections, disk images: read in memory, nothing written into installs), settings, then applied;
            start variables -> env.json (pad-message-box always on)
  start     fast start through tools/play_chapter.py (--number/--stage, --character, --difficulty, --no-mnk, --start-env, the
            launch command of the kit's gamepaths) or a plain launch to the title; returns the game PID
  stop      the game by its own PID; remove: the copy and the kit (junctions first, never through them)

Everything here writes only into the copy, the kit and the run folder: never the user's install, never another project.
Live only (each step needs the user's OK + the test lock, checked by hs_run before it calls any of these);
`plan()` is the offline part the selftest covers."""
import datetime
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import zipfile

import hs_net
import hs_slots
import softpad

HERE = os.path.dirname(os.path.abspath(__file__))
if "__compiled__" in globals():   # (compiled into hodtools: the modules sit in tools/, this folder holds the data)
    HERE = os.path.join(HERE, "hodsense")
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))   # (the folder with tools/ in it: a checkout or "HoD Editor Files")
JUNCT = ["assets", "HoD Editor Files"]
KITJ = ["external", "library", "toolchain", os.path.join("recomps", "gamefiles")]
KITJ_OLD = [os.path.join("recomps", "wrexxial", "HarmonyRecomp"),   # (joined into kits made before 2026-12-23: only taken off)
            os.path.join("recomps", "wrexxial", "rexglue-sdk")]
SAVE_REL = os.path.join("user", "B13EBABEBABEBABE", "58410A7A", "00000001", "dchd_savedata", "savedata.dat")
VENV_PY = os.path.join(ROOT, ".venv", "Scripts", "python.exe")


def _pefile():
    """The Mod Loader reads the exe with pefile (pure Python, + its ordlookup package). This Python (py -3.12 -I) may
    not have it while the checkout's .venv does: then the .venv's site-packages goes LAST on sys.path, so only modules
    this Python lacks come from there. Raises if neither has it."""
    try:
        import pefile  # noqa: F401
        return
    except ImportError:
        pass
    site = os.path.join(ROOT, ".venv", "Lib", "site-packages")
    if not os.path.isfile(os.path.join(site, "pefile.py")):
        raise RuntimeError("the Mod Loader needs pefile: pip install pefile (or the checkout's .venv)")
    if site not in sys.path:
        sys.path.append(site)
    import pefile  # noqa: F401,F811
PADD = os.path.join(HERE, "paddaemon.py")
if "__compiled__" in globals():   # (hodtools: the pad daemon is its own command; no Python on the PC)
    from hodlib import apprun
    PADD_CMD = apprun.command("hodsense-pad")
    SOFTPAD_CMD = apprun.command("hodsense-softpad")
else:
    PADD_CMD = [sys.executable, PADD]
    SOFTPAD_CMD = [sys.executable, "-I", os.path.join(HERE, "softpad.py")]
SOFT_PADS = ("soft", "none")   # (setup.pad's kinds that need no virtual controller)
KIT_MODULES = {"hodlib", "server", "library", "gamepaths", "play_chapter", "hodmods"}   # (a kit's own tools)
MARKER = ".hodsense_made"   # (in every copy/kit folder Game-sense makes: clearing a leftover needs it)
QUIET_ENV = "SDL_WINDOW_ACTIVATE_WHEN_SHOWN"   # (Setup.quiet_env)
NO_LAST_START = "HOD_NO_LAST_START"   # (hodlib/laststart.py OPT_OUT)
NODATA_NAMES = ("OpenHoD.exe", "OpenHoD.toml", "harmonyrecomp.exe", "harmonyrecomp.toml")   # (the last two: installs from before 1.0.0)
NODATA_COPY = ("OpenHoD.exe", "its *.dll files", "OpenHoD.toml")   # (setup data none: all that is copied)
FORBIDDEN_COPIES = {"game", "game_fresh_v060", "game_v060_tag"}   # (sources only: never written, never removed)

# Everything that belongs to one PC lives in a local config, never in a kit file (kits stay shareable):
#   hodsense.local.json beside this file, or --config FILE. Keys (all optional):
#   games_dir   folder holding the game installs a kit copies from (default <checkout>/recomps/openhod)
#   lock_file   a shared test-lock file ("## Current holder" line): when set, a run needs --holder naming its own
#               line; unset = only --lock-ok (one person on one PC)
#   results / index   shared results files to append to (unset: results stay in the run folder only)
#   sandbox_dir the Windows Sandbox kit (two-PC kits); kits_dir: what --check/--coverage read by default
#   runs_dir    where run folders go (default: runs/ beside the kit file)
#   sources     {"name": "path"}: the player's own files a kit names as "$source:name" (ROMs, collections, disks)
#   parallel    how many runs may be up at once (default 2; 1 = one at a time, each game started as before slots),
#               parallel_spare_gb: memory left free when a run starts beside another (default 6); slots_dir: the slot
#               files (default <checkout>/work/hodsense_slots). See hs_slots.py
#   kit_from    "copy": build a kit from a copy of the tools folder even in a git checkout (default: git archive there)
CONFIG_NAME = "hodsense.local.json"
CFG = {}
CFG_AT = [None]   # (the folder of the config file read into CFG)


def load_config(path=None):
    """Read the local config into CFG (relative paths in it are relative to the config file)."""
    p = path or os.path.join(HERE, CONFIG_NAME)
    CFG.clear()
    CFG_AT[0] = None
    if os.path.isfile(p):
        d = json.load(open(p, encoding="utf-8"))
        base = CFG_AT[0] = os.path.dirname(os.path.abspath(p))
        for k, v in d.items():
            if k == "sources":
                CFG[k] = {n: os.path.normpath(os.path.join(base, s)) for n, s in v.items()}
            elif isinstance(v, str) and not k.startswith("_"):
                CFG[k] = os.path.normpath(os.path.join(base, v))
            else:
                CFG[k] = v
    elif path:
        raise SystemExit("config %s not found" % path)
    return CFG


def config_root():
    """The checkout whose tools/hodsense holds the config file in use, else this one."""
    d = CFG_AT[0]
    if d and os.path.normcase(d).replace("\\", "/").endswith("/tools/hodsense"):
        return os.path.dirname(os.path.dirname(d))
    return ROOT


def games_dir():
    return CFG.get("games_dir") or os.path.join(ROOT, "recomps", "openhod")


def copy_dir():
    """The ONE folder every launch's game copy and kit are made in (<checkout>/work/hodsense_copy; config "copy_dir").
    The copy is always <copy_dir>/game and the kit <copy_dir>/kit, made fresh at the same path for each launch: Windows
    asks its firewall question once per exe path, so a new folder per launch asked the user again every time. A second
    run at the same time is in slot 2 and has <copy_dir>_2 (hs_slots.py)."""
    return hs_slots.slot_copy_dir(base_copy_dir(), slot())


def base_copy_dir():
    """Slot 1's copy folder, whatever slot this run has."""
    return os.path.abspath(CFG.get("copy_dir") or os.path.join(ROOT, "work", "hodsense_copy"))


def slot():
    """The slot of this process's run, or of the run that started this process (a kit's script that asks for copy_dir();
    1 without one)."""
    if hs_slots.MINE[0]:
        return hs_slots.MINE[0].n
    n = os.environ.get("HODSENSE_SLOT") or "1"
    return int(n) if re.fullmatch("[1-9][0-9]?", n) else 1


def shared_run():
    """Whether another run may be up beside this one, now or later: its game then reads only its own pad and has its own
    pipe number. A run that is alone starts its games as they always were started."""
    return bool(hs_slots.MINE[0]) and not hs_slots.MINE[0].info["alone"]


def pad_port():
    return hs_slots.pad_port(slot())


def pad_kind(setup, exe=None):
    """Where a launch's pads come from (setup.pad; docs/research/HODSENSE_SOFTWARE_PAD.md): "soft" (the default:
    Game-sense's own, softpad.py, no driver), "none" (the same, but the game starts without a controller) or "vigem" (a
    virtual controller, for checks of the Windows path). A kit that doesn't say gets "vigem" on an install without the
    software pads (the older PC build, older OpenHoD builds), with setup.instances (its shared install is the older PC build's), and where it
    sets the game's own pad settings (toml hid.drivers, HOD_PAD): that launch is about real pads. None: no exe to look into yet. exe: the game's; else the source install's."""
    want = setup.get("pad")
    if setup.get("instances") or want == "vigem" or not want and (
            "drivers" in ((setup.get("toml") or {}).get("hid") or {}) or "HOD_PAD" in (setup.get("env") or {})):
        return "vigem"
    has = softpad.exe_reads(exe or hs_slots.game_exe(os.path.join(games_dir(), str(setup.get("source", "game")))))
    if has is None:
        return None
    return (want or "soft") if has or want else "vigem"


def pad_errs(setup, where="setup"):
    want = setup.get("pad")
    if "pad" not in setup:
        return []
    if want not in ("soft", "none", "vigem"):
        return ["%s.pad is \"soft\" (the default), \"none\" (no controller at the start) or \"vigem\"" % where]
    if want != "vigem" and setup.get("instances"):
        return ["%s.pad %r does not go with setup.instances (its games read ViGEm pads)" % (where, want)]
    return []


def is_source_path(p):
    """True if p is one of the source installs under games_dir (never written, never removed)."""
    p = os.path.normcase(os.path.abspath(p))
    return any(p == os.path.normcase(os.path.abspath(os.path.join(games_dir(), n))) for n in FORBIDDEN_COPIES)


def source(name):
    """A '$source:NAME' of a kit -> this PC's path for it (config 'sources')."""
    s = (CFG.get("sources") or {}).get(name)
    if not s:
        raise RuntimeError("the kit needs your own file '%s': add \"sources\": {\"%s\": \"<path>\"} to %s"
                           % (name, name, CONFIG_NAME))
    return s


def resolve(v, base):
    """A kit-file string: '$source:NAME' -> the local config's path; a relative path -> relative to the kit file."""
    if isinstance(v, str) and v.startswith("$source:"):
        return source(v[8:])
    return os.path.normpath(v if os.path.isabs(v) else os.path.join(base, v))


BASE = [ROOT]   # (the folder of the kit file being run: set by hs_run before set-up)


def rel(p):
    """A kit-file path: absolute, '$source:NAME', or relative to the kit file's folder."""
    return resolve(p, BASE[0])


# setup "keep_alive": true | {"every_s": S}: the test-only Lua mod in data/keep_alive (never shipped) goes on for the
# launch. A hit that would kill this machine's player is cut to leave 1 HP (smaller hits land in full, so hit checks
# still see the HP drop) and every S s (default 2) a hurt player is healed to max with the game's own heal (hod.heal).
KEEP_ALIVE_DIR = os.path.join(HERE, "data", "keep_alive")
KEEP_ALIVE_ID = "hodsense-keep-alive"
KEEP_ALIVE_DEFAULT_S, KEEP_ALIVE_MIN_S, KEEP_ALIVE_MAX_S = 2.0, 0.1, 60.0
KEEP_ALIVE_LINE = re.compile(r"^local EVERY_S = [0-9.]+", re.M)
KEEP_ALIVE_LOG = re.compile(r"keep_alive (on|heal|saved)")


def keep_alive_errs(v, where="setup"):
    """Errors of a setup.keep_alive value ([] when fine): true / false / null, or {"every_s": S}, 0.1 <= S <= 60."""
    if v is None or isinstance(v, bool):
        return []
    if not isinstance(v, dict):
        return ["%s.keep_alive is true or {\"every_s\": S}" % where]
    errs = ["%s.keep_alive: unknown key %r" % (where, k) for k in v if k not in ("every_s", "mem")]
    if "mem" in v and not isinstance(v["mem"], bool):
        errs.append("%s.keep_alive.mem is true or false" % where)
    s = v.get("every_s", KEEP_ALIVE_DEFAULT_S)
    if isinstance(s, bool) or not isinstance(s, (int, float)) or not KEEP_ALIVE_MIN_S <= s <= KEEP_ALIVE_MAX_S:
        errs.append("%s.keep_alive.every_s is seconds, %g to %g" % (where, KEEP_ALIVE_MIN_S, KEEP_ALIVE_MAX_S))
    return errs


START_LOG = "start.log"   # (a launch's Mod Loader start summary, one line each: kit log source "start")


def music_errs(setup, where="setup"):
    """Errors of setup.music ([] when fine): [{"file": a .hodmusic, an older pack or a pack folder (kit-relative), "package":
    N (optional, 1-the top package the Mod Loader allows)}], each installed by the kit's Mod Loader before the start
    (T-sense-setup-music-pack)."""
    v = setup.get("music")
    if v is None:
        return []
    if not isinstance(v, list) or not v:
        return ["%s.music: a list of {\"file\": .., \"package\": N}" % where]
    errs = []
    for k, m in enumerate(v):
        if not isinstance(m, dict) or not isinstance(m.get("file"), str) or not m["file"]:
            errs.append("%s.music[%d]: needs \"file\" (a music pack, kit-relative)" % (where, k))
            continue
        extra = set(m) - {"file", "package"}
        if extra:
            errs.append("%s.music[%d]: unknown key(s) %s" % (where, k, ", ".join(sorted(extra))))
        if "package" in m and not (isinstance(m["package"], int) and not isinstance(m["package"], bool) and m["package"] >= 1):
            errs.append("%s.music[%d].package: a package number 1 or more" % (where, k))
    if setup.get("attach") or setup.get("data") == "none" or setup.get("instances"):
        errs.append("%s.music: needs the kit's Mod Loader set-up (not attach, data none or instances)" % where)
    return errs


def keep_alive_proxy_errs(setup, where="setup"):
    """Errors of setup.keep_alive's Lua form beside "proxy": "none" ([] when fine): the mod needs the HoD proxy."""
    v = setup.get("keep_alive")
    if setup.get("proxy") != "none" or keep_alive_errs(v) or not keep_alive_every(v):   # (bad values: keep_alive_errs)
        return []
    return ["%s.keep_alive needs the HoD proxy (a Lua behaviour mod): not with \"proxy\": \"none\" (leave it out, or "
            "{\"mem\": true} with instances or ml_pads)" % where]


def modloader_toml_errs(setup, where="setup"):
    """setup.toml beside launch_by modloader ([] when fine): _start_modloader starts only the kit's Mod Loader, whose
    own starts write the games' OpenHoD.toml, so setup.toml would be silently ignored (T-sense-check-ml-toml)."""
    if setup.get("launch_by") == "modloader" and setup.get("toml"):
        return ["%s.toml is not written with launch_by modloader (the kit's Mod Loader starts the games): leave it out"
                % where]
    return []


API_LEVELS = ("read", "control", "test")


def save_items_errs(setup, where="setup"):
    """Errors of setup.save_items ([] when fine or missing): a list of mod items' UUIDs (OpenHoD copies only)."""
    v = setup.get("save_items")
    if v is None:
        return []
    if not isinstance(v, list) or any(not isinstance(u, str) or not UUID_RE.match(u) for u in v):
        return ["%s.save_items is a list of item UUIDs" % where]
    return []


def api_access_errs(setup, where="setup"):
    """Errors of setup.api_access ([] when fine or missing): {"file": kit path of the client access file, "grants":
    the start's grant levels (default read, control), "levels": the levels the file holds (default read; each one in
    grants)}. Only the fast start (play_chapter) and direct play start the game themselves with the tokens; with
    launch_by modloader the kit's Mod Loader starts it with its own read and control tokens and writes the file through
    its test-only endpoint (--test-api-access: T-sense-fork-api-items-lobby), so there grants is read/control only.
    "box": {"file", "ml_port"} (two-PC kits with an OpenHoD game in the box too): the access file there and the box's
    Mod Loader (box step `ml_start api`), so every box_hs command and box read goes through that game's API."""
    v = setup.get("api_access")
    if v is None:
        return []
    if not isinstance(v, dict):
        return ["%s.api_access is {\"file\", \"grants\", \"levels\"}" % where]
    errs = ["%s.api_access: unknown key %r" % (where, k) for k in v if k not in ("file", "grants", "levels", "box")]
    bx = v.get("box")
    if "box" in v and not (isinstance(bx, dict) and set(bx) == {"file", "ml_port"} and isinstance(bx["file"], str)
                           and re.match(r"[A-Za-z]:[\\/]", bx["file"]) and type(bx["ml_port"]) is int
                           and 0 < bx["ml_port"] < 65536):
        errs.append("%s.api_access.box is {\"file\": the access file's full path in the box, \"ml_port\": its Mod "
                    "Loader's port}" % where)
    if not isinstance(v.get("file"), str) or not v.get("file"):
        errs.append("%s.api_access.file is the client access file's path" % where)
    g, lv = v.get("grants", ["read", "control"]), v.get("levels", ["read"])
    for name, val in (("grants", g), ("levels", lv)):
        if not isinstance(val, list) or not val or any(x not in API_LEVELS for x in val):
            errs.append("%s.api_access.%s is a list of %s" % (where, name, "/".join(API_LEVELS)))
    if isinstance(g, list) and isinstance(lv, list) and not set(lv) <= set(g):
        errs.append("%s.api_access.levels must all be in grants" % where)
    np = setup.get("netplay")
    if np and np.get("enabled", True) is not False and isinstance(lv, list) and set(lv) <= {"test"}:
        errs.append("%s.api_access.levels: an online start gets no test token, so the file would be empty" % where)
    st = setup.get("start") or {}
    if setup.get("launch_by") == "modloader":   # (the kit's Mod Loader's tokens: read and control, never test)
        if isinstance(g, list) and set(g) != {"read", "control"}:
            errs.append("%s.api_access.grants: with launch_by modloader the Mod Loader's start grants read and control "
                        "(leave grants out)" % where)
        if isinstance(lv, list) and "test" in lv:
            errs.append("%s.api_access.levels: with launch_by modloader there is no test token" % where)
    elif setup.get("data") == "none" or st.get("exe_alone") or setup.get("attach") or setup.get("instances") \
            or st.get("fast") is False:
        errs.append("%s.api_access needs a fast start, direct play or launch_by modloader (not data none, exe_alone, "
                    "attach, instances or a title start; several OpenHoD games: launch_by modloader with ml_pads)" % where)
    if isinstance(setup.get("keep_alive"), dict) and setup["keep_alive"].get("mem") and isinstance(lv, list) \
            and "control" not in lv:   # (hs_heal heals through player.heal there)
        errs.append("%s.api_access.levels needs \"control\" for keep_alive.mem (player.heal)" % where)
    return errs


def api_access(setup):
    """setup.api_access as (file (absolute), grants, levels, online), or None."""
    v = setup.get("api_access")
    if v is None:
        return None
    errs = api_access_errs(setup)
    if errs:
        raise ValueError("; ".join(errs))
    np = setup.get("netplay")
    online = bool(np) and np.get("enabled", True) is not False
    return (os.path.abspath(rel(v["file"])), tuple(v.get("grants", ["read", "control"])),
            tuple(v.get("levels", ["read"])), online)


def _inst_access_files(api):
    """The access files of instances 2 up beside the kit's own (hs_run.LiveBackend.api_file)."""
    if not api:
        return []
    import glob
    root, ext = os.path.splitext(api[0])
    return glob.glob(glob.escape(root) + ".inst*" + glob.escape(ext))


def keep_alive_every(v):
    """Seconds between heal passes for a setup.keep_alive value, or None when it is off (false, null, missing)."""
    if v is None or v is False:   # ({} is on, at the default seconds)
        return None
    if keep_alive_errs(v):
        raise ValueError("; ".join(keep_alive_errs(v)))
    if isinstance(v, dict) and v.get("mem"):   # (the memory form has no Lua mod: keep_alive_mem_every)
        return None
    return float(v.get("every_s", KEEP_ALIVE_DEFAULT_S)) if isinstance(v, dict) else KEEP_ALIVE_DEFAULT_S


def keep_alive_mem_every(v):
    """Seconds between heals for setup.keep_alive {"mem": true, "every_s": S} (hs_heal: a memory write loop, no Lua mod,
    for the OpenHoD fork), or None when it is not that form."""
    if not isinstance(v, dict) or not v.get("mem"):
        return None
    if keep_alive_errs(v):
        raise ValueError("; ".join(keep_alive_errs(v)))
    return float(v.get("every_s", KEEP_ALIVE_DEFAULT_S))


def keep_alive_mod(dest, every_s):
    """The keep-alive mod folder written under dest (the launch's run folder) with its EVERY_S line set; its path."""
    out = os.path.join(dest, "keep_alive")
    os.makedirs(out, exist_ok=True)
    shutil.copyfile(os.path.join(KEEP_ALIVE_DIR, "hodmod.json"), os.path.join(out, "hodmod.json"))
    lua = open(os.path.join(KEEP_ALIVE_DIR, "main.lua"), encoding="utf-8").read()
    lua, n = KEEP_ALIVE_LINE.subn("local EVERY_S = %r" % float(every_s), lua, count=1)
    if n != 1:
        raise RuntimeError("data/keep_alive/main.lua has no 'local EVERY_S = ' line to set")
    with open(os.path.join(out, "main.lua"), "w", encoding="utf-8", newline="\n") as f:
        f.write(lua)
    return out


def keep_alive_count(paths):
    """{"on": n, "heal": n, "saved": n}: the keep-alive mod's log lines in the given (proxy) log files."""
    got = {"on": 0, "heal": 0, "saved": 0}
    for p in paths:
        try:
            with open(p, encoding="utf-8", errors="replace") as f:
                for line in f:
                    m = KEEP_ALIVE_LOG.search(line)
                    if m:
                        got[m.group(1)] += 1
        except OSError:
            pass
    return got


def md5(p):
    return hashlib.md5(open(p, "rb").read()).hexdigest() if p and os.path.isfile(p) else None


def proxy_label(out, source, source_md5):
    """play_chapter's "(tools/bin's)" compares with the KIT's tools/bin, which make() overwrote with the proxy of this
    launch: the label names that proxy's real source instead ("NOT <source>" when the md5 differs from it)."""
    return re.sub(r"(md5 ([0-9a-f]{32})) \((?:NOT )?tools/bin's\)",
                  lambda m: "%s (%s %s)" % (m.group(1), "from" if m.group(2) == source_md5 else "NOT", source), out)


# ------------------------------------------------------------------------------------------------ the lock
def lock_holder(path):
    """The 'Current holder' line of the shared Desktop lock ('' if unreadable)."""
    try:
        lines = open(path, "rb").read().decode("utf-8").splitlines()
        return lines[lines.index("## Current holder") + 1].strip()
    except (OSError, ValueError, IndexError, UnicodeDecodeError):
        return ""


AUTO = "kept by hodsense run"   # (in a holder line `run --lock-min` wrote: the last run of that holder takes it out again)


def _lock_line(path, change):
    """change(holder line) -> the new one (None: leave it), the rest of the shared lock file byte for byte."""
    with hs_slots.guard(path):
        raw = open(path, "rb").read()
        nl = "\r\n" if b"\r\n" in raw else "\n"
        lines = raw.decode("utf-8").split(nl)
        at = lines.index("## Current holder") + 1
        new = change(lines[at].strip())
        if new is not None and new != lines[at]:
            lines[at] = new
            if open(path, "rb").read() != raw:
                raise OSError("it changed just now: try again")
            with open(path, "r+b") as f:
                f.write(nl.join(lines).encode("utf-8"))
                f.truncate()


def lock_take(holder_text, minutes, path=None, now=None):
    """`run --lock-min MIN`: the shared lock is this holder's for `minutes` from now -> None, or why not. Free, or over
    15 minutes past its expected end: taken. This holder's already: kept (one written by a run gets the later end). Two
    runs of one holder share the line; lock_give takes it out with the last one."""
    path, now = path or CFG.get("lock_file"), now or datetime.datetime.now()
    if not path:
        return None
    if not holder_text or len(holder_text) < 12:
        return "--holder: 12 characters or more"
    why, end = [], now + datetime.timedelta(minutes=minutes)

    def change(h):
        m, was = re.search(r"expected end (\d\d):(\d\d)", h), None
        d = re.search(r"since (\d{4})-(\d\d)-(\d\d) (\d\d):(\d\d)", h)
        if m:   # (only HH:MM: the first one after the line's "since", or the one nearest to now without it)
            since = datetime.datetime(*map(int, d.groups())) if d else now - datetime.timedelta(hours=12)
            was = since.replace(hour=int(m.group(1)), minute=int(m.group(2)), second=0, microsecond=0)
            if was < since.replace(second=0, microsecond=0):
                was += datetime.timedelta(days=1)
        mine = holder_text.lower() in h.lower()
        if mine and AUTO not in h:
            return None   # (the session took it itself, and gives it back itself)
        if mine and was and was >= end:
            return None
        if mine and was and end - was < datetime.timedelta(hours=12) and was >= now:
            return h[:m.start()] + "expected end " + end.strftime("%H:%M") + h[m.end():]
        if h.lower() != "none" and not mine and not (was and now - was > datetime.timedelta(minutes=15)):
            why.append("the lock is held by someone else: %s" % h[:200])
            return None
        return "%s (since %s, expected end %s KST, %s)" % (
            holder_text, now.strftime("%Y-%m-%d %H:%M"), end.strftime("%H:%M"), AUTO)
    try:
        _lock_line(path, change)
    except (OSError, ValueError, UnicodeDecodeError) as e:
        return "lock file %s: %s" % (path, e)
    return why[0] if why else None


def lock_give(holder_text, path=None):
    """The shared lock is free again, when its line is one lock_take wrote for this holder. Never fails a run's end."""
    path = path or CFG.get("lock_file")
    if path and holder_text:
        try:
            _lock_line(path, lambda h: "none" if AUTO in h and holder_text.lower() in h.lower() else None)
        except (OSError, ValueError) as e:
            print("the test lock could not be freed (%s): %s" % (e, path))


def lock_ok(holder_text, path=None):
    """(ok, why): the lock is held (not 'none') by a holder line naming `holder_text`. The session that
    got the user's OK takes it, or has `run --lock-min` take it (lock_take)."""
    path = path or CFG.get("lock_file")
    if not path:
        return True, "no shared lock file configured (lock_file in %s): --lock-ok is the OK" % CONFIG_NAME
    if not holder_text or len(holder_text) < 12:
        return False, ("--holder: give your own holder line's text (12+ characters, e.g. your session title), so "
                       "another session's lock is never taken for yours")
    h = lock_holder(path)
    if not h:
        return False, "lock file unreadable or has no '## Current holder' line: %s" % path
    if h.lower() == "none":
        return False, "the test lock is free: take it first (user's OK in chat), then pass --lock-ok"
    if holder_text.lower() not in h.lower():
        return False, "the lock is held by someone else: %s" % h[:200]
    return True, h


# ------------------------------------------------------------------------------------------------ plan (offline)
NETPLAY_WHEN = ("make", "after_start")
NETPLAY_KEYS = {"enabled", "name", "server", "when"}


def netplay_errs(where, np):
    """Errors of a launch's setup.netplay ([] for none / null)."""
    if np is None:
        return []
    if not isinstance(np, dict):
        return ["%s: setup.netplay is {\"enabled\": true, \"name\", \"server\", \"when\": \"make\"|\"after_start\"}" % where]
    errs = ["%s: setup.netplay: unknown key %r (keys %s)" % (where, k, ", ".join(sorted(NETPLAY_KEYS)))
            for k in sorted(set(np) - NETPLAY_KEYS)]
    if np.get("when", "make") not in NETPLAY_WHEN:
        errs.append("%s: setup.netplay.when must be one of %s" % (where, ", ".join(NETPLAY_WHEN)))
    if not isinstance(np.get("enabled", True), bool):
        errs.append("%s: setup.netplay.enabled must be true or false" % where)
    for k in ("name", "server"):
        if k in np and not isinstance(np[k], str):
            errs.append("%s: setup.netplay.%s must be a string" % (where, k))
    return errs


KIND_FILE_RE = re.compile(r"^[a-z0-9_]{1,48}\.txt$")
FEATURE_ID_RE = re.compile(r"^[a-z0-9-]{1,48}$")


def kind_files_errs(where, features, kinds):
    """Errors of a launch's setup.features (engine feature ids added to HOD_FEATURES after the Mod Loader's start,
    for a fork feature the loader does not plan yet) and setup.kind_files ({"name.txt": repo path}: copied into
    HOD_FEATURE_DATA\\kinds\\ after the start, as the loader's kinds plan would write them)."""
    errs = []
    if features is not None and (not isinstance(features, list) or
                                 not all(isinstance(x, str) and FEATURE_ID_RE.match(x) for x in features)):
        errs.append("%s: setup.features is a list of feature ids ([a-z0-9-])" % where)
    if kinds is not None:
        if not isinstance(kinds, dict):
            errs.append("%s: setup.kind_files is {\"name.txt\": repo path}" % where)
        else:
            for k, v in kinds.items():
                if not KIND_FILE_RE.match(k):
                    errs.append("%s: setup.kind_files: %r is not a kind file name ([a-z0-9_].txt)" % (where, k))
                elif not isinstance(v, str) or not v:
                    errs.append("%s: setup.kind_files[%r] must be a repo path" % (where, k))
    return errs


def put_kind_files(env, kinds):
    """Copy setup.kind_files into the folder the start's HOD_FEATURE_DATA names (its kinds\\), after the Mod Loader's
    start wrote its own kind files there. Returns the log lines."""
    if not kinds:
        return []
    root = env.get("HOD_FEATURE_DATA")
    if not root:
        raise RuntimeError("setup.kind_files: the Mod Loader's start set no HOD_FEATURE_DATA")
    d = os.path.join(root, "kinds")
    os.makedirs(d, exist_ok=True)
    out = []
    for name, src in sorted(kinds.items()):
        if not KIND_FILE_RE.match(name):
            raise RuntimeError("setup.kind_files: %r is not a kind file name" % name)
        shutil.copyfile(rel(src), os.path.join(d, name))
        out.append("kind file %s -> %s" % (src, os.path.join(d, name)))
    return out


LAST_CHAPTER = 999999   # (toolcaps.LAST_NUMBER; above 99 only on an OpenHoD build with "chapters-any": the Mod Loader's
#                         install says so by name on another one)


def extra_chapters(lv):
    """The level spec's "extra_chapters" (chapter numbers the same level is installed as again, e.g. to fill the
    chapter list): a sorted list of distinct ints from 12 on, none of them its own "chapter"; ValueError otherwise."""
    xs = lv.get("extra_chapters") or []
    if not isinstance(xs, list) or not all(isinstance(n, int) and not isinstance(n, bool) and 12 <= n <= LAST_CHAPTER
                                       for n in xs):
        raise ValueError("level.extra_chapters must be a list of chapter numbers 12-%d: %r" % (LAST_CHAPTER, xs))
    if len(set(xs)) != len(xs) or lv.get("chapter") in xs or lv.get("play") and xs:
        raise ValueError("level.extra_chapters repeats a chapter, holds level.chapter, or comes with play: %r" % (xs,))
    return sorted(xs)


def _ranges(ns):
    """[34, 35, 36, 40] -> "34-36, 40"."""
    out, i = [], 0
    while i < len(ns):
        j = i
        while j + 1 < len(ns) and ns[j + 1] == ns[j] + 1:
            j += 1
        out.append(str(ns[i]) if i == j else "%d-%d" % (ns[i], ns[j]))
        i = j + 1
    return ", ".join(out)


def extra_level(p, n):
    """Level project `p` as its copy for extra chapter n: id/name/title suffixed with the number and its own uuid
    (v5 of the level's uuid, or of its id, and n): the Mod Loader installs one level uuid once
    (modloader.same_level_installed)."""
    import uuid as _uuid
    base = p.get("uuid")
    try:
        base = _uuid.UUID(str(base))
    except ValueError:
        base = _uuid.uuid5(_uuid.NAMESPACE_URL, "hodsense-level:%s" % (p.get("id") or p.get("name") or ""))
    q = json.loads(json.dumps(p))
    q["id"] = "%sc%d" % (p.get("id") or "lv", n)
    q["name"] = "%s_c%d" % (p.get("name") or "level", n)
    q["title"] = "%s %d" % (p.get("title") or p.get("name") or "Level", n)
    q["uuid"] = str(_uuid.uuid5(base, str(n)))
    return q


def fill_chapters(extra, state, max_stages, install):
    """Install the level again as each chapter of `extra` (sorted), highest first, to fill the chapter list: a chapter
    the copy's own install already holds is skipped, and a full list or no free package number ends the fill (the
    source install's chapters and mods vary). state() -> the Mod Loader state, max_stages() -> the list's size,
    install(n) installs one copy. -> (installed, skipped as taken, not installed)."""
    done, taken = [], []
    for i, n in enumerate(reversed(extra)):
        st = state()
        if any(s["chapter"] == n and s["entries"] for s in st["slots"]):   # (past the list's end only the used ones are in it)
            taken.append(n)
            continue
        if st["stage_count"] >= max_stages():
            return sorted(done), sorted(taken), extra[:len(extra) - i]
        try:
            install(n)
        except Exception as ex:  # noqa: BLE001  (PackError: only "no free content package number" ends the fill)
            if "no free content package number" not in str(ex):
                raise
            return sorted(done), sorted(taken), extra[:len(extra) - i]
        done.append(n)
    return sorted(done), sorted(taken), []


def plan(setup):
    """The ordered set-up actions a launch block asks for, as text (what `run --plan` prints; no side effects)."""
    out = []
    if setup.get("attach"):
        return ["attach to the running game (%s): no copy, kit, level or mods" % setup.get("exe", "OpenHoD.exe")]
    copy, src = setup.get("copy"), setup.get("source", "game")
    if not copy:
        raise ValueError("setup.copy is required (a new folder name under games_dir, e.g. game_hs)")
    if copy in FORBIDDEN_COPIES or copy == src:
        raise ValueError("setup.copy %r is a source install: give a new copy name" % copy)
    if src == "game_fresh_v060":
        raise ValueError("game_fresh_v060 is never used for tests")
    for cmd in setup.get("prepare") or ():
        out.append("prepare: %s" % " ".join(cmd))
    if setup.get("data") == "none":
        out.append("copy <games_dir>/%s -> the fixed copy folder %s; NO GAME DATA (setup data none): only %s are copied (no assets, game, dlc, kit, proxy, level, mods or "
                   "pad); OpenHoD.exe is started directly, never through play_chapter or the Mod Loader; the "
                   "kit's steps read its native message box (hs msgbox)" % (src, os.path.join(copy_dir(), "game"), ", ".join(NODATA_COPY)))
        return out
    out.append("copy <games_dir>/%s -> the fixed copy folder %s (removed and remade there for every launch; setup.copy "
               "%s only names it; junctions %s; no game_* ignore)" % (src, os.path.join(copy_dir(), "game"), copy,
                                                                       ", ".join(JUNCT)))
    if setup.get("save_items"):
        out.append("save items: 1 copy of %s in the copy's savedata.dat (OpenHoD, by UUID)" % ", ".join(setup["save_items"]))
    if setup.get("save_patch"):
        out.append("save patch: %d write(s) into the copy's savedata.dat" % len(setup["save_patch"]))
    for f in setup.get("files") or ():
        out.append("file %s -> %s" % (f["from"], f["to"]))
    if setup.get("features"):
        out.append("HOD_FEATURES also names %s (after the Mod Loader's start)" % ", ".join(setup["features"]))
    for k, v in sorted((setup.get("kind_files") or {}).items()):
        out.append("kind file %s -> HOD_FEATURE_DATA\\kinds\\%s (after the Mod Loader's start)" % (v, k))
    np = setup.get("netplay")
    if np:
        out.append("netplay in the copy's OpenHoD.toml: enabled %s%s" % (
            str(np.get("enabled", True)).lower(), ", off for the Mod Loader's start, written after it at each launch "
            "(right before the game starts)" if np.get("when") == "after_start" else ", at make"))
    kit = setup.get("kit") or os.path.join(copy_dir(), "kit")
    pr = setup.get("proxy")
    out.append("kit %s from this install's tools (git archive HEAD in a checkout); proxy %s" % (kit, "NONE (no dxgi.dll)" if pr == "none" else pr or "tools/bin/hodproxy/dxgi.dll (HEAD)"))
    lv = setup.get("level")
    if lv:
        out.append("level %s%s -> %s" % (lv["json"], " (made by %s)" % lv["make"] if lv.get("make") else "",
                                         "Play copy __playtest__" if lv.get("play") else
                                         "chapter %d" % lv["chapter"] if lv.get("chapter") else "first free chapter"))
        extra = extra_chapters(lv)
        if extra:
            out.append("level %s again as up to %d more chapter(s) (%s, highest first; ones the copy holds skipped, ends "
                       "at a full list or no free package), each its own id, name, title and uuid" % (
                           lv["json"], len(extra), _ranges(extra)))
    for m in setup.get("mods") or ():
        out.append("mod %s%s%s" % (m.get("file") or m.get("id"), " extract %s" % m["extract"]["source"]
                                   if m.get("extract") else "", " settings" if m.get("settings") else ""))
    for m in setup.get("music") or ():
        if isinstance(m, dict):
            out.append("music pack %s installed by the kit's Mod Loader (package %s)" % (m.get("file"), m.get("package") or "its own pick"))
    ka = keep_alive_every(setup.get("keep_alive"))
    if ka:
        out.append("mod %s (keep_alive: a killing hit leaves 1 HP, a hurt player healed to max every %g s)"
                   % (KEEP_ALIVE_ID, ka))
    km = keep_alive_mem_every(setup.get("keep_alive"))
    if km:
        out.append("keep_alive.mem: a memory heal loop, no Lua mod: every instance's own local player written back to max "
                   "HP every %g s (at once under 25%% HP)" % km)
    for e in setup.get("edit_at_start") or ():
        out.append("edit at start: copy:%s /%s/ -> %s" % (e["file"], e["re"], e["to"]))
    for table, keys in (setup.get("toml") or {}).items():
        out.append("OpenHoD.toml [%s]: %s (written before each start)" % (
            table, ", ".join("%s: no line" % k if v is None else "%s = %s" % (k, toml_value(v))
                             for k, v in keys.items()) if isinstance(keys, dict)
            else "NOT a table of keys (the start refuses it)"))
    aa = setup.get("api_access")
    if aa is not None:
        errs = api_access_errs(setup)
        if errs:
            raise ValueError("; ".join(errs))
        out.append("game API: the game started with tokens for %s on an inherited pipe (openhodapi.start_with_tokens)%s; "
                   "access file %s with %s only, written at each start, deleted when the game stops" % (
                       ", ".join(aa.get("grants", ["read", "control"])),
                       " (online: no test token)" if setup.get("netplay") and setup["netplay"].get("enabled", True)
                       is not False else "", aa["file"], ", ".join(aa.get("levels", ["read"]))))
    soft = pad_kind(setup) in SOFT_PADS
    if setup.get("launch_by") == "modloader":
        if aa is not None:   # (the line above names the grants; this start's are the Mod Loader's)
            out.append("game API with launch_by modloader: the kit's Mod Loader runs with --test-api-access (the run "
                       "folder) and writes the access file of the game it started before the first api read")
        out.append("the kit's own Mod Loader on a free port, no game: the kit's ml steps start them%s" % (
            " (env %s)" % ", ".join(sorted(setup["env"])) if setup.get("env") else ""))
        if setup.get("ml_pads"):
            out.append("ml_pads: %d games, each with software pads of its own (softpad.py)" % setup["ml_pads"] if soft else
                       "ml_pads: the kit Mod Loader's own pads on; padd.py X360 pads 1-%d (own PID, XInput slots 1-%d "
                       "must be free) + one bridge per game, no hodsense pad daemon" % (setup["ml_pads"], setup["ml_pads"]))
        return out
    st = setup.get("start") or {}
    if st.get("direct") == "auto":
        out.append("start: OpenHoD direct play (%s) when the copy's build has it, else the fast start (chapter %s "
                   "character %s)" % (" ".join(direct_play_args(st, "<the level's chapter>")), st.get("number", "-"),
                                      st.get("character", "-")))
        return out
    if st.get("direct"):
        out.append("start: OpenHoD direct play (%s): no logos, title or menus" % " ".join(
            direct_play_args(st, "<the level's chapter>")))
        return out
    if st.get("exe_alone"):
        out.append("start: EXE ALONE, OpenHoD.exe with its data as a double click (no play_chapter, no Mod "
                   "Loader, no HOD_LAUNCHER / HOD_LAUNCH_ID in its env, no fast start, no direct play)")
        return out
    out.append("start: %s" % ("%s chapter %s stage %s character %s" % (
        "menus by our pad (no proxy)" if pr == "none" else "fast start",
        st.get("number", "-"), st.get("stage", "-"), st.get("character", "-")) if st.get("fast", True) else "title"))
    return out


# ------------------------------------------------------------------------------------------------ live steps
def direct_play_args(st, chapter=None):
    """setup.start {"direct": true, "number" or "stage", "character_id", "difficulty"}: OpenHoD's direct play (fork row
    T-recomp-fork-direct-play): the fork boots straight into the chapter (no logos, title or menus) from its
    command-line settings play.chapter / play.character / play.difficulty. "number" (or the kit level's chapter) or
    "stage" (a stage name) picks the chapter; "character_id" is the game's character id (not play_chapter's index);
    "difficulty" normal or hard. A fast start's "character" (play_chapter's index: 0 Soma) is taken when there is no
    "character_id" (id = index + 1), so a fast-start kit runs as direct play unchanged ("direct": "auto"). The
    arguments to add to the launch command."""
    if st.get("stage"):
        ch = st["stage"]
    elif st.get("number") is not None:
        ch = st["number"]
    elif chapter is not None:
        ch = chapter
    else:
        raise ValueError("start.direct needs a number, a stage or a level")
    out = ["--play.chapter=%s" % ch]
    if st.get("character_id") is not None:
        out.append("--play.character=%s" % st["character_id"])
    elif isinstance(st.get("character"), int) and not isinstance(st["character"], bool) and st["character"] >= 0:
        out.append("--play.character=%d" % (st["character"] + 1))
    if st.get("difficulty"):
        if st["difficulty"] not in ("normal", "hard"):
            raise ValueError("start.difficulty is normal or hard")
        out.append("--play.difficulty=%s" % st["difficulty"])
    return out


def direct_play_ok(exe):
    """Whether the game at exe is an OpenHoD build whose stamp has direct play (hodlib.directplay.stamp_supports)."""
    from hodlib import directplay, enemyproxy
    try:
        return bool(enemyproxy.is_fork(exe) and directplay.stamp_supports(enemyproxy._fork_stamp(exe)))
    except (OSError, ValueError):
        return False


def kit_tools(kit):
    """The kit's own tools/ folder. In a git checkout (and unless the config says "kit_from": "copy"): the committed
    tools (`git archive HEAD tools`), so a test runs what is checked in. Anywhere else (a release's "HoD Editor
    Files"): a copy of the tools folder this file sits in, without caches, shots and this PC's config."""
    if CFG.get("kit_from", "auto") != "copy" and os.path.isdir(os.path.join(ROOT, ".git")) and shutil.which("git"):
        z = os.path.join(kit, "t.zip")
        subprocess.run(["git", "archive", "--format=zip", "-o", z, "HEAD", "tools"], cwd=ROOT, check=True)
        zipfile.ZipFile(z).extractall(kit)
        os.remove(z)
        return "git archive HEAD tools"
    shutil.copytree(os.path.join(ROOT, "tools"), os.path.join(kit, "tools"),
                    ignore=shutil.ignore_patterns("__pycache__", "shots", "runs", CONFIG_NAME))
    return "copy of %s" % os.path.join(ROOT, "tools")


LOG_KEEP = 10            # (the game's newest log files kept from a copy's logs/ folder)
LOG_MAX = 64 << 20       # (bytes: a bigger log is kept as its head + tail, not whole)
IN_USE = (5, 32, 145)    # (WinError: access denied / used by another process / directory not empty [a file deleted
#                          but still held: delete-pending], while a killed game or a scanner lets go)


def _rm_readonly(func, path, _exc):
    """rmtree's error handler: a read-only file loses the flag and is tried once more (else that error stands); a
    file gone in the meantime is fine."""
    import stat
    try:
        os.chmod(path, stat.S_IWRITE)
    except FileNotFoundError:
        return
    func(path)


def rmtree_retry(path, wait=60.0, step=1.0, rm=None, sleep=time.sleep):
    """shutil.rmtree, tried again every `step` s for up to `wait` s while a file is still in use (WinError 32/5/145:
    a game killed a moment ago, or a scanner, still holds it) or the folder is still there after a pass. The seconds
    waited; the last error (or a still-there error) after `wait`."""
    how = {"onexc": _rm_readonly} if sys.version_info >= (3, 12) else {"onerror": _rm_readonly}
    rm = rm or (lambda p: shutil.rmtree(p, **how))
    waited = 0.0
    while True:
        try:
            rm(path)
            err = None
        except FileNotFoundError:
            err = None
        except OSError as e:
            if getattr(e, "winerror", None) not in IN_USE:
                raise
            err = e
        if err is None and not os.path.lexists(path):
            return waited
        if waited >= wait:
            raise err or OSError("still there after %.0f s: %s" % (waited, path))
        sleep(step)
        waited += step


def _unjunction(p):
    if os.path.lexists(p) and (os.path.islink(p) or os.path.realpath(p) != os.path.abspath(p)):
        os.rmdir(p)


def _junction(dst, src):
    subprocess.run(["cmd", "/c", "mklink", "/J", dst, src], check=True, capture_output=True)


def enemy_names_in(folder):
    """{custom enemy id: its game name} of an installed content package folder: the "installed" list its custom enemy
    recipe (data/enemy/custom_enemies.json) gets at install (hodlib/customenemies._finalize). A base-game copy's game
    name is "<class>.<package><k>" (zombi.200), a DLC copy's a case flip of its base: neither holds the editor id, so
    `read dlc` "@id" needs this map. {} when the folder has no recipe or it is damaged."""
    try:
        with open(os.path.join(folder, "data", "enemy", "custom_enemies.json"), encoding="utf-8") as f:
            rec = json.load(f)
    except (OSError, ValueError):
        return {}
    inst = rec.get("installed") if isinstance(rec, dict) else None
    out = {}
    for o in (inst.get("enemies") or []) if isinstance(inst, dict) else []:
        if isinstance(o, dict) and isinstance(o.get("id"), str) and isinstance(o.get("game_name"), str):
            out[o["id"]] = o["game_name"]
    return out


def wait_packages(ml, cfg, most=2400, every=5):
    """The Mod Loader's packages of the mods that are on put in place, and its builds of their game modules waited for
    (at most `most` s). -> (notes: the first look's and, after a build, the last one's; [what could not be put right])"""
    failed = []
    notes = list(ml.hodmod_packages_sync(cfg, failed))
    t0 = time.time()
    while failed and all(f in ml._PKG_BUILDING for f in failed) and time.time() - t0 < most:
        time.sleep(every)
        failed = []
        last = ml.hodmod_packages_sync(cfg, failed)
        if not failed or not all(f in ml._PKG_BUILDING for f in failed):
            notes += ["after %d s:" % (time.time() - t0)] + (list(last) or ["all built and in place"])
    return notes, failed


def legacy_needs(path, ids):
    """Rewrites an exported .hodchapter's manifest to the needs an older tools version wrote: needs_hodmods = ids (e.g.
    ["time-limit"]) in place of "collision-shapes", and no needs_mods (what T-sense-elef-legacy-chapter needs: no tool
    writes one today). Every other file of the zip is copied unchanged."""
    import zipfile
    tmp = path + ".tmp"
    with zipfile.ZipFile(path) as zi, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zo:
        for it in zi.infolist():
            data = zi.read(it.filename)
            if it.filename == "manifest.json":
                m = json.loads(data.decode("utf-8"))
                m["needs_hodmods"] = [h for h in m.get("needs_hodmods") or [] if h != "collision-shapes"] + list(ids)
                m.pop("needs_mods", None)
                data = json.dumps(m, indent=1).encode("utf-8")
            zo.writestr(it, data)
    os.replace(tmp, path)


def forget_kit(kit):
    """Forget every module imported from a kit folder and its sys.path entries (paths are read at import time, so a
    module kept from one launch's kit would look for files in that kit after it is removed)."""
    root = os.path.normcase(os.path.abspath(kit)) + os.sep

    def under(p):
        return os.path.normcase(os.path.abspath(p) + os.sep).startswith(root)
    for name, m in list(sys.modules.items()):
        f = getattr(m, "__file__", None)
        if any(under(p) for p in ([f] if f else list(getattr(m, "__path__", None) or []))):
            del sys.modules[name]
    sys.path[:] = [p for p in sys.path if not (p and under(p))]


def fresh_kit(kit):
    """Before a kit is made at this path: no module state from an earlier launch's kit, same path or not. An earlier kit at the
    same path may have had other tools (setup.files over kit:tools), and every module of it goes, not only KIT_MODULES: charhost
    stayed, read the newer tools' names in the older hodlib (2026-12-20, player_modules L3)."""
    forget_kit(kit)
    for name in list(sys.modules):
        top = name.split(".")[0]
        if top in KIT_MODULES or top.startswith("modloader"):
            del sys.modules[name]


KITS_IMPORTED = set()   # (the kit folders this run has imported tools from)


class Setup:
    """One launch's copy + kit. `log` gets one line per action (the runner's evidence)."""

    nodata = False   # (setup data none sets it in __init__)

    def __init__(self, setup, run_dir, log=print):
        if "__compiled__" in globals():   # (kits copy the tools folder and run its Python files)
            raise RuntimeError("kit runs (hodsense run) need the Python tools (the GitHub copy); this program has "
                               "the reading, pad and menu commands")
        self.s, self.run, self.log = setup, run_dir, log
        # (setup.copy only names the launch: the folders are the same fixed ones every time; see copy_dir())
        self.copy = os.path.join(copy_dir(), "game")
        self.src = os.path.abspath(os.path.join(games_dir(), setup.get("source", "game")))
        self.default_kit = os.path.join(copy_dir(), "kit")
        self.kit = rel(setup["kit"]) if setup.get("kit") else self.default_kit
        # setup "proxy": "none" = a copy WITHOUT the proxy (no dxgi.dll; a launch for checks of "the game as stock")
        self.proxy = None if setup.get("proxy") == "none" else rel(setup["proxy"]) if setup.get("proxy") else             os.path.join(ROOT, "tools", "bin", "hodproxy", "dxgi.dll")
        self.pid = None
        self.padd = None
        self.pads_soft = None  # (whether the pad server that is up is a software one; None: none yet)
        self.feed = None       # (software pads: the address this run's games read them from, softpad.py)
        self.pad_slot = None   # (the XInput slot of this run's pad: HOD_PAD of a game beside another run's)
        self.made = False
        self.nodata = setup.get("data") == "none"   # (the fork's "Game data not found" box: the exe alone, no data)
        if setup.get("data") not in (None, "none"):
            raise ValueError('setup.data: only "none" is known (got %r)' % (setup.get("data"),))
        st = setup.get("start") or {}
        if st.get("exe_alone") and (st.get("direct") or setup.get("launch_by") or setup.get("data")):
            raise ValueError("setup start.exe_alone (the exe alone with its data) cannot go with start.direct, "
                             "launch_by or data: they start the game another way")
        if is_source_path(self.copy) \
                or os.path.normcase(os.path.abspath(self.copy)) == os.path.normcase(os.path.abspath(self.src)) \
                or not all(c.isalnum() or c in "_-" for c in setup["copy"]):
            raise ValueError("setup.copy %r: a plain new folder name, not a source install" % setup["copy"])
        os.makedirs(run_dir, exist_ok=True)

    # -- kit imports (the kit's own tools, never the checkout's)
    def _kit_path(self):
        mine = os.path.normcase(os.path.abspath(self.kit))
        for other in KITS_IMPORTED - {mine}:
            forget_kit(other)
        KITS_IMPORTED.add(mine)
        h = sys.modules.get("hodlib")
        hf = getattr(h, "__file__", None) or ""
        if h is not None and not os.path.normcase(os.path.abspath(hf)).startswith(mine + os.sep):
            for name in list(sys.modules):     # (another kit's tools were imported: forget them, paths read at import)
                top = name.split(".")[0]
                if top in KIT_MODULES or top.startswith("modloader"):
                    del sys.modules[name]
        # Every time, not only when hodlib is loaded: a play step puts the checkout's tools at the front of the path,
        # and the next launch (hodlib forgotten by then) would import it and approve clone modules in the checkout.
        sys.path[:] = [p for p in sys.path if not (p.endswith(os.path.join("tools", "editor")) or
                                                   (p.endswith("tools") and os.path.isdir(os.path.join(p, "hodlib"))
                                                    and not os.path.normcase(os.path.abspath(p)).startswith(mine)))]
        for p in (os.path.join(self.kit, "tools"), os.path.join(self.kit, "tools", "editor")):
            if p in sys.path:
                sys.path.remove(p)
            sys.path.insert(0, p)

    def _gamepaths(self):
        from hodlib import gamepaths
        gamepaths._override = lambda: {"exe": hs_slots.game_exe(self.copy),
                                       "game_data": os.path.join(self.copy, "assets"),
                                       "content_root": os.path.join(self.copy, "user")}
        return gamepaths

    def prepare(self):
        for cmd in self.s.get("prepare") or ():
            c = [sys.executable if x == "py" else rel(x) if x.endswith(".py") else x for x in cmd]
            if c[0] == sys.executable and "-I" not in c:
                c.insert(1, "-I")
            r = run_listed(c, "a kit's prepare step", cwd=BASE[0], timeout=None)
            self.log("prepare %s -> rc %d %s" % (" ".join(cmd), r.returncode, (r.stdout + r.stderr).strip()[-300:]))
            if r.returncode:
                raise RuntimeError("prepare step failed: %s" % " ".join(cmd))

    def clear_leftover(self):
        """The fixed copy (and the default kit) of an earlier launch that was never cleaned up (cleanup off, a crash)
        is removed so this launch can be made at the same path. Refused while a game still runs from it (someone's
        live run) and for anything that is not the fixed folder (a kit named by the kit file stays "not ours")."""
        exe = hs_slots.game_exe(self.copy)
        if not os.path.lexists(self.copy) and not os.path.lexists(self.default_kit):
            return
        if os.path.lexists(self.copy) and _pids_of(exe):
            raise RuntimeError("a game is running from %s (another run holds the fixed copy): not touched" % self.copy)
        # (only a folder holding the marker is removed: a copy_dir pointed at a folder with a real install in its
        # "game" subfolder must never lose it; an unmarked leftover from before the marker is removed by hand)
        for p in (self.copy, self.default_kit):
            if os.path.lexists(p) and not os.path.isfile(os.path.join(p, MARKER)):
                raise RuntimeError("%s has no %s marker: not made by Game-sense, left alone (check copy_dir in %s; "
                                   "remove it by hand if it is an old Game-sense copy)" % (p, MARKER, CONFIG_NAME))
        for n in KITJ + KITJ_OLD:
            _unjunction(os.path.join(self.default_kit, n))
        for n in JUNCT:
            _unjunction(os.path.join(self.copy, n))
        for p in (self.copy, self.default_kit):
            if os.path.lexists(p):
                rmtree_retry(p)
                self.log("removed the leftover %s of an earlier launch" % p)

    def make_nodata(self):
        """setup data none: the copy holds only OpenHoD.exe, its DLLs (never the proxy's dxgi.dll) and
        OpenHoD.toml: no assets\\, game\\, dlc\\, user\\, kit or save. The exe, started on its own, has no data to
        load and must say so in a native message box."""
        self.clear_leftover()
        if os.path.exists(self.copy):
            raise RuntimeError("copy already there (%s): not ours, left alone" % self.copy)
        self.made = True
        os.makedirs(self.copy)
        open(os.path.join(self.copy, MARKER), "w").write("made by Game-sense hs_setup; removed by it\n")
        got = []
        for n in sorted(os.listdir(self.src)):
            low = n.lower()
            if os.path.isfile(os.path.join(self.src, n)) and low != "dxgi.dll" and \
                    (n in NODATA_NAMES or low.endswith(".dll")):
                shutil.copy2(os.path.join(self.src, n), os.path.join(self.copy, n))
                got.append(n)
        if not any(n in got for n in hs_slots.game_names()):
            raise RuntimeError("setup data none: no OpenHoD.exe in %s" % self.src)
        self.proxy = None
        # (the fork's default save_location was Documents, the user's real saves: a test copy never uses it;
        # the exe may write its logs or cache there before it shows its box)
        toml = hs_slots.game_toml(self.copy)
        if os.path.isfile(toml):
            set_install_save_location(toml)
            set_toml_keys(toml, {"gpu": {"precompile_shaders": False}})
        self.log("made NO-DATA copy %s: %s" % (self.copy, ", ".join(got)))

    def make(self):
        if self.nodata:
            return self.make_nodata()
        self.clear_leftover()
        if os.path.exists(self.copy) or os.path.exists(self.kit):
            raise RuntimeError("copy or kit already there (%s, %s): not ours, left alone; remove it by hand if it "
                               "is a leftover" % (self.copy, self.kit))
        self.made = True     # (from here on the copy and kit are this run's: remove() may delete them)
        fresh_kit(self.kit)
        os.makedirs(self.copy)
        open(os.path.join(self.copy, MARKER), "w").write("made by Game-sense hs_setup; removed by it\n")
        for n in os.listdir(self.src):
            s, d = os.path.join(self.src, n), os.path.join(self.copy, n)
            if n in JUNCT:
                _junction(d, s)
            elif n == "logs":
                os.makedirs(d)
            elif os.path.isdir(s):
                shutil.copytree(s, d, ignore=shutil.ignore_patterns("hodproxy*.log"))   # (never "game_*")
            else:
                shutil.copy2(s, d)
        os.makedirs(self.kit)
        open(os.path.join(self.kit, MARKER), "w").write("made by Game-sense hs_setup; removed by it\n")
        how = kit_tools(self.kit)
        for n in KITJ:                   # (big shared folders, when this install has them: junctions, never copies)
            if not os.path.isdir(os.path.join(ROOT, n)):
                continue
            d = os.path.join(self.kit, n)
            os.makedirs(os.path.dirname(d), exist_ok=True)
            _junction(d, os.path.join(ROOT, n))
        self.log("kit tools: %s" % how)
        json.dump({"exe": hs_slots.game_exe(self.copy), "game_data": os.path.join(self.copy, "assets"),
                   "content_root": os.path.join(self.copy, "user")},
                  open(os.path.join(self.kit, "paths.json"), "w"), indent=1)
        os.makedirs(os.path.join(self.kit, "tools", "bin", "hodproxy"), exist_ok=True)
        hx = os.path.join(ROOT, "tools", "bin", "hodxex.exe")
        if os.path.isfile(hx):
            shutil.copy2(hx, os.path.join(self.kit, "tools", "bin", "hodxex.exe"))
        if self.proxy:
            shutil.copy2(self.proxy, os.path.join(self.kit, "tools", "bin", "hodproxy", "dxgi.dll"))
            shutil.copy2(self.proxy, os.path.join(self.copy, "dxgi.dll"))
            self.proxy_md5 = md5(os.path.join(self.copy, "dxgi.dll"))   # (kept: the source may be rebuilt mid-run)
            self.log("made copy %s and kit %s; proxy %s md5 %s" % (self.copy, self.kit, self.proxy, self.proxy_md5))
        else:   # "proxy": "none": no dxgi.dll in the copy (one the source copy held goes too), none in the kit
            for d in (os.path.join(self.kit, "tools", "bin", "hodproxy", "dxgi.dll"), os.path.join(self.copy, "dxgi.dll")):
                if os.path.isfile(d):
                    os.remove(d)
            self.log("made copy %s and kit %s; NO proxy (setup proxy none)" % (self.copy, self.kit))
        if os.environ.get("HODSENSE_EXE"):   # (named before there was a copy to look into)
            os.environ["HODSENSE_EXE"] = hs_slots.today(os.environ["HODSENSE_EXE"])
        self.files()
        self.netplay()
        self.fork_copy()   # (first: a new install gets its save profile there)
        self.save_patch("make")
        self.save_items()

    def fork_copy(self):
        """An OpenHoD copy (openhod.json, or the old hodfork.json, beside the exe) needs two things an older copy does not (2026-12-12, fork
        v0.14): the save profile user\\B13EBABEBABEBABE (without it HoD opens its "create save" box, an exclusive
        dialog that Start never passes), and [harmony] save_location = "install" in OpenHoD.toml (the fork's
        default was Documents: the user's real saves, which a test must never touch)."""
        if not any(os.path.isfile(os.path.join(self.copy, n)) for n in ("openhod.json", "hodfork.json")):
            return
        if os.path.normcase(os.path.abspath(self.copy)) == os.path.normcase(os.path.abspath(self.src)):
            raise RuntimeError("fork copy: refusing to write the source install's files")
        got = ensure_fork_profile(self.copy, [self.src, os.path.join(ROOT, "recomps", "hodfork", "game")])
        if got:
            self.log("fork copy: save profile %s copied from %s" % (FORK_PROFILE, got))
        if set_install_save_location(hs_slots.game_toml(self.copy)):
            self.log('fork copy: [harmony] save_location = "install" written to the copy\'s OpenHoD.toml')
        # The shader pre-compile is on for players and off for tests (user 2026-12-13: "for tests we will run it
        # off"); a kit that checks it turns it on with setup.toml {"gpu": {"precompile_shaders": true}}, written at each
        # start after this.
        set_toml_keys(hs_slots.game_toml(self.copy), {"gpu": {"precompile_shaders": False}})
        self.log("fork copy: [gpu] precompile_shaders = false (test copies don't pre-compile shaders)")
        # Vulkan's fall back to Direct3D 12 is for players: a test must never pass on the other driver. A kit that checks
        # the fallback itself sets setup.toml {"gpu": {"driver_fallback": "d3d12"}}.
        set_toml_keys(hs_slots.game_toml(self.copy), {"gpu": {"driver_fallback": ""}})
        self.log('fork copy: [gpu] driver_fallback = "" (a test copy never changes the graphics driver)')
        # A copy never goes online because of what the game's Online page once saved in it (OPENHOD_ONLINE_PAGE.md §4). A kit
        # that checks the page writes setup.toml {"online": {...}} and asks for it with setup.env {"HOD_ONLINE": "saved"}.
        set_toml_keys(hs_slots.game_toml(self.copy), {"online": {"play": None}})
        if shared_run():   # (HOD_PAD counts XInput pads only then: a controller of another kind would take a number too)
            set_toml_keys(hs_slots.game_toml(self.copy), {"hid": {"drivers": "xinput"}})

    def save_items(self):
        """setup.save_items [item UUID, ...]: the new copy's save owns one copy of each mod item, so player.equip takes
        it (the equip check 8245A000 refuses an item with no copies, and the API's save.give is refused online). By
        UUID in the save's OHIT chunk: stock-range and extension ids alike. Only the copy's save, never the source's."""
        want = self.s.get("save_items")
        if not want:
            return
        if not any(os.path.isfile(os.path.join(self.copy, n)) for n in ("openhod.json", "hodfork.json")):
            raise RuntimeError("setup.save_items needs an OpenHoD copy (no openhod.json in %s)" % self.copy)
        self._kit_path()
        from hodlib import saveconvert
        p = os.path.join(self.copy, SAVE_REL)
        with open(p, "rb") as f:
            b = f.read()
        b = saveconvert.with_items(b, want)
        with open(p, "wb") as f:
            f.write(b)
        self.log("save items: 1 copy each of %s (savedata.dat now %d bytes)" % (", ".join(want), len(b)))

    def save_patch(self, when):
        """setup.save_patch writes for this moment: "make" (the default: once, into the new copy) or "after_start"
        (each launch, after the Mod Loader's start, which moves a mod character's save rows and would wipe them)."""
        for w in self.s.get("save_patch") or ():
            if w.get("when", "make") != when:
                continue
            p = os.path.join(self.copy, SAVE_REL)
            if not os.path.isfile(p):
                raise RuntimeError("setup.save_patch: the copy has no save yet (%s): the install its save profile came "
                                   "from has none either; start that one once and make a save" % p)
            b = bytearray(open(p, "rb").read())
            at = int(eval(w["at"], {"__builtins__": {}}))   # ("0x3E8+0x673": the kit file's own arithmetic)
            data = bytes.fromhex(w["hex"])
            b[at:at + len(data)] = data
            open(p, "wb").write(b)
            self.log("save patch +0x%X = %s" % (at, w["hex"]))

    def netplay(self, when="make"):
        """setup.netplay {"enabled": bool, "name": "...", "server": "...", "when": "make"|"after_start"}: the copy's own
        OpenHoD.toml lines netplay_enabled / netplay_name / netplay_server (the older PC build: online co-op is off by
        default, and off the game runs the SDK's offline behaviour: no Live sign-in, so the Multiplayer menus can't
        start [the older PC build README "Online co-op", src/netplay/netplay.h]). Only ever the copy, never the install.
        "when": "make" (the default): written at make (and by a reuse launch that names netplay). "after_start": at
        make only netplay_enabled = false goes in (the Mod Loader's Start refuses a chapter above 32 while online play
        is on: netplay_chapters_check), and the lines go in at each launch after that start, right before the game
        process starts (_start): hodsense starts the game itself, so the game reads them at its boot (no race)."""
        np = self.s.get("netplay")
        if not np:
            return
        want_when = np.get("when", "make")
        if want_when not in NETPLAY_WHEN:
            raise RuntimeError("setup.netplay.when must be one of %s" % ", ".join(NETPLAY_WHEN))
        if when == "make" and want_when == "after_start":
            np = {"enabled": False}         # (off for the Mod Loader's start; on again in _start)
        elif when != want_when:
            return
        p = hs_slots.game_toml(self.copy)
        if os.path.normcase(os.path.abspath(self.copy)) == os.path.normcase(os.path.abspath(self.src)):
            raise RuntimeError("netplay: refusing to write the source install's settings")
        self._kit_path()
        from hodlib import netplay_toml   # (top-level keys only, keeps CRLF/BOM, refuses the install: its own checks)
        want = netplay_toml.set_netplay(p, np.get("enabled", True), np.get("name"), np.get("server"), protect=(self.src,))
        self.log("netplay in the copy's OpenHoD.toml (%s%s): %s" % (
            when, ", off until after the Mod Loader's start" if when == "make" and want_when == "after_start" else "",
            ", ".join("%s = %s" % kv for kv in want.items())))

    def files(self):
        """setup.files: [{"from": repo path, "to": "kit:REL" | "copy:REL"}] copied after make (e.g. a level's
        sound files into the kit's projects/assets)."""
        for f in self.s.get("files") or ():
            where, _, sub = f["to"].partition(":")
            if where not in ("kit", "copy") or not sub or ".." in sub.replace("\\", "/").split("/"):
                raise RuntimeError("setup.files 'to' must be kit:REL or copy:REL inside it: %r" % f["to"])
            dst = os.path.join(self.kit if where == "kit" else self.copy, sub)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            if os.path.isdir(rel(f["from"])):   # (a folder, e.g. a built enemy module in projects/enemymods, is copied whole)
                shutil.copytree(rel(f["from"]), dst, dirs_exist_ok=True)
            else:
                shutil.copy2(rel(f["from"]), dst)
            self.log("file %s -> %s" % (f["from"], dst))

    def level(self):
        lv = self.s.get("level")
        if not lv or self.nodata:
            return None
        if lv.get("make"):
            subprocess.run([sys.executable, "-I", rel(lv["make"])], cwd=BASE[0], check=True)
        p = json.load(open(rel(lv["json"]), encoding="utf-8"))
        for k in ("id", "name", "title"):
            if lv.get(k):
                p[k] = lv[k]
        if any(str(e.get("base")).startswith("mod:") for e in p.get("custom_enemies") or () if isinstance(e, dict)):
            self._mods_in_place()   # (a level takes a mod's enemy from its kit on this PC: made before the export)
            self._extracted = True
        self._kit_path()
        self._gamepaths()
        _pefile()   # (install reads clone modules' imports: without it they count as damaged, cached for the run)
        import server
        from modloader import modloader as ml
        if not (server.__file__.startswith(self.kit) and ml.__file__.startswith(self.kit)):
            raise RuntimeError("kit imports resolved outside the kit: %s %s" % (server.__file__, ml.__file__))
        name = "__playtest__" if lv.get("play") else p["name"]
        os.makedirs(server.sharepack.PROJECTS, exist_ok=True)   # (a fresh kit's tools archive has no projects folder)
        json.dump(p, open(os.path.join(server.sharepack.PROJECTS, name + ".json"), "w"))
        out = os.path.join(self.kit, "chapters")
        os.makedirs(out, exist_ok=True)
        for m in self.s.get("mods") or ():   # (a kit-local mod's file is in the Mod Loader before the export: it refuses a
            #   level whose custom collision shapes come from a mod not added yet; _mods_in_place() reuses this add)
            if isinstance(m, dict) and m.get("file"):
                self._add_mod(ml, m["file"])
        path = server.export_chapter(p, out, private_modules=True)   # (installed in the copy, as the editor's Install)
        if lv.get("legacy_needs"):   # (an old chapter: its manifest names the folded mods by their old ids, as a pack made before 2026-12-06)
            legacy_needs(path, lv["legacy_needs"])
            self.log("level manifest patched: needs_hodmods %s, no needs_mods" % lv["legacy_needs"])
        e = ml.track(path, False)
        slots = ml.state()["slots"]
        want = lv.get("chapter")
        chapter = want or next(c for c in range(ml.RESERVED + 1, ml.MAX_STAGES)
                               if c <= len(slots) and not slots[c - 1]["entries"])
        r = ml.install(e["id"], chapter)
        self.log("level %s exported %s, installed as chapter %d: %s" % (p.get("id"), path, chapter,
                                                                       json.dumps(r, default=str)[:300]))
        pkg = r.get("package") if isinstance(r, dict) else None   # (its custom enemies' game names: `read dlc` "@id")
        folder = next((q["folder"] for q in ml.packages(ml.config()) if q["package"] == pkg), None) if pkg else None
        self.enemy_names = enemy_names_in(folder) if folder else {}
        if self.enemy_names:
            self.log("custom enemies' game names: %s" % ", ".join("%s=%s" % kv for kv in sorted(self.enemy_names.items())))
        extra = extra_chapters(lv)

        def one(n):   # (each copy its own uuid: extra_level)
            q = extra_level(p, n)
            json.dump(q, open(os.path.join(server.sharepack.PROJECTS, q["name"] + ".json"), "w"))
            ml.install(ml.track(server.export_chapter(q, out, private_modules=True), False)["id"], n)
        done, taken, left = fill_chapters(extra, ml.state, ml.max_stages, one)
        if extra:
            self.log("level %s installed again as %d chapter(s): %s; skipped (taken in the copy): %s; not installed "
                     "(list full or no free package): %s; stages listed now %d" % (
                         p.get("id"), len(done), _ranges(done) or "none", _ranges(taken) or "none",
                         _ranges(left) or "none", ml.state()["stage_count"]))
        self.chapter = chapter
        return chapter

    _extracted = False   # (level() ran the launch's mods already: mods() does not take their files out again)

    def _add_mod(self, ml, file):
        """A setup mod's file (or folder) added to the Mod Loader once per run while its content is the same: the same
        path with the same bytes again reuses the first add's answer; changed bytes (keep_alive's mod, a file a step
        made again between reuse launches) are added again. (level() adds a kit-local mod before the export and
        _mods_in_place() before the launch; a second add of an update of a mod that comes with the tools is refused,
        "version N ... is in use already".) -> (answer, added before)"""
        src = rel(file)
        h = hashlib.sha256()
        if os.path.isdir(src):   # (the folder's files, not the packed zip: packing may stamp times)
            for d, dirs, names in sorted(os.walk(src)):
                dirs.sort()
                for n in sorted(names):
                    p = os.path.join(d, n)
                    h.update(os.path.relpath(p, src).replace("\\", "/").encode("utf-8") + b"\0")
                    with open(p, "rb") as f:
                        h.update(f.read() + b"\0")
        else:
            with open(src, "rb") as f:
                h.update(f.read())
        key = (os.path.normcase(os.path.realpath(src)), h.hexdigest())
        done = self.__dict__.setdefault("_mods_added", {})
        if key in done:
            return done[key], True
        data = pack_folder(src) if os.path.isdir(src) else open(src, "rb").read()
        r = ml.HODMODS.add(data, os.path.basename(file.rstrip("/\\")) + (".hodmod" if os.path.isdir(src) else ""))
        done[key] = r if isinstance(r, dict) else {}
        return done[key], False

    def _mods_in_place(self):
        """The launch's mods added and on (every other one off), their packages installed and their game modules built:
        a build that fails, or a package that can't be put right, stops the launch with the Mod Loader's own words, as
        its Start does. -> (the Mod Loader, its config, the launch's mods, the ids that are on)"""
        self._kit_path()
        self._gamepaths()
        _pefile()
        from modloader import modloader as ml
        cfg = ml.config()
        # (pad-message-box runs in the HoD proxy: with setup "proxy": "none" it can't be on, and the Mod Loader refuses)
        want, order = {"pad-message-box": {"enabled": True}} if self.proxy else {}, []
        mods = list(self.s.get("mods") or ())
        ka = keep_alive_every(self.s.get("keep_alive"))
        if ka:
            if not self.proxy:
                raise RuntimeError("setup.keep_alive needs the HoD proxy (a Lua behaviour mod): not with \"proxy\": \"none\"")
            mods.append({"file": keep_alive_mod(self.run, ka), "id": KEEP_ALIVE_ID})
            self.log("keep_alive: on, a hurt player healed to max every %g s, a killing hit leaves 1 HP" % ka)
        own = self._built_in(ml, cfg)
        for m in mods:
            mid = m.get("id")
            if m.get("file") and own and ml.HODMODS.loose_id(rel(m["file"])) in own:
                mid = m["id"] = ml.HODMODS.loose_id(rel(m["file"]))
            elif m.get("file"):
                r, again = self._add_mod(ml, m["file"])
                mid = r.get("id") or mid
                self.log("mod added %s %s %s%s" % (mid, r.get("status"), (r.get("reason") or "")[:200],
                                                    " (added earlier this run, not again)" if again else ""))
            if m.get("extract") and not self._extracted:
                ex = m["extract"]
                r = ml.resources_api("extract", {"id": mid, "source": ex["source"], "path": rel(ex["path"])})
                self.log("mod %s extract %s" % (mid, json.dumps(r, default=str)[:300]))
                t0 = time.time()
                while time.time() - t0 < 900:
                    j = ml.resources_api("status", {"id": mid})
                    if (j.get("job") or {}).get("state") != "running":
                        break
                    time.sleep(3)
            if m.get("on", True):
                want[mid] = {"enabled": True}
                if m.get("settings"):   # (the Mod Loader's per-mod "options", as its page stores them)
                    want[mid]["options"] = m["settings"]
                    self.log("mod %s options %s" % (mid, json.dumps(m["settings"])[:200]))
                order.append(mid)
        listed = ml.HODMODS.list(cfg)
        named = sorted(own & set(want))   # (a level that uses one has it; a kit that names one neither turns it on nor off)
        if named:
            self.log("part of OpenHoD, nothing to turn on: %s%s" % (", ".join(named), " (their settings are not used)" if any(
                want[k].get("options") for k in named) else ""))
        want, order = {k: v for k, v in want.items() if k not in own}, [k for k in order if k not in own]
        for m in listed:   # (a launch has exactly the mods it names: the earlier launch's go off)
            if m.get("enabled") and m["id"] not in want and m["id"] not in own:
                want[m["id"]] = {"enabled": False}
        notes = ml.HODMODS.apply(cfg, want, order + [k for k in want if k not in order], running=False)
        more, failed = wait_packages(ml, cfg)
        notes += more
        if failed:
            raise RuntimeError("the launch's mods are not in place: %s" % "; ".join(failed))
        on = [m["id"] for m in ml.HODMODS.list(cfg) if m.get("enabled")]
        extra = [x for x in on if x not in own and (x not in want or not want[x].get("enabled"))]
        if extra:
            raise RuntimeError("mods still on that this launch does not name: %s" % ", ".join(extra))
        self.log("mods on: %s; notes %s" % (", ".join(on), str(notes)[:600]))
        return ml, cfg, mods, on + [x for x in named if x not in on]

    @staticmethod
    def _built_in(ml, cfg):
        """The ids of the tools' mods that are part of the kit's game (tools/hodlib/builtinmods.py)."""
        try:
            from hodlib import builtinmods
        except ImportError:   # (a kit's older tools)
            return set()
        have = builtinmods.built_in(cfg.get("exe"))
        return {i for i, u in builtinmods.IDS.items() if u in have}

    def music(self, ml):
        """setup.music: each pack added to the kit's Mod Loader and installed (its music_add / music_install, as its Music
        page), before the start; an install the Mod Loader refuses stops the launch with its words."""
        for m in self.s.get("music") or ():
            src = rel(m["file"])
            e = ml.music_add(src, os.path.basename(m["file"].rstrip("/\\")))
            r = ml.music_install(e["id"], m.get("package"))
            self.log("music pack %s: entry %s, package %s%s" % (m["file"], e["id"], r.get("package"),
                                                                 "; " + "; ".join(r["warnings"]) if r.get("warnings") else ""))

    def mods(self):
        if self.nodata:
            return
        ml, cfg, mods, on = self._mods_in_place()
        if self.s.get("music"):
            self.music(ml)
        self._extracted = False
        self.limits = {}   # (a chapter's own time limit, stagetime.py: the Mod Loader's session thread sets it while
        try:               # the game runs; a launch here has none, so start() runs the same Watcher)
            from hodlib import stagetime
            self.limits = stagetime.limits_from_content(ml.marketplace(cfg))
            self.log("time limits of installed chapters: %s" % (self.limits or "none"))
        except Exception as e:   # noqa: BLE001
            self.log("time limits not read: %s" % e)
        if (self.s.get("netplay") or {}).get("when") == "after_start":
            self.netplay("make")   # (off again: a launch before this one turned it on after its start)
        st = ml.start_setup(cfg)
        os.makedirs(self.run, exist_ok=True)   # (the start's summary, as the Mod Loader's Start shows it: in the run log,
        with open(os.path.join(self.run, START_LOG), "w", encoding="utf-8") as f:   # and alone in the launch's start.log,
            for line in st.get("kinds") or ():                                       # which a kit expects as log "start"
                self.log("start: %s" % line)                                         # (e.g. "stage_fp.txt: N chapters, X ms")
                f.write(line + "\n")
        self.save_patch("after_start")
        self.cfg = cfg
        # (the game mods the Mod Loader's Play keeps applied through a hodmod.Session on the game: early code writes
        # (sound-heap), module and library writes (yoko-dive-kick, B-charmods-yoko-kick-unpatched), Survival arena...)
        self.act = session_mods(st.get("act"))
        env = st["env"]
        f = [x for x in (env.get("HOD_FEATURES") or "").split(",") if x]
        if self.proxy and "pad-message-box" not in f:
            f.append("pad-message-box")
        f += [x for x in self.s.get("features") or () if x not in f]
        if f:
            env["HOD_FEATURES"] = ",".join(f)
        env.update(self.s.get("env") or {})
        for line in put_kind_files(env, self.s.get("kind_files")):
            self.log(line)
        self.env_path = os.path.join(self.run, "env.json")
        json.dump(env, open(self.env_path, "w"), indent=1)
        missing = [m.get("id") for m in mods if m.get("on", True) and m.get("id")
                   and m["id"] not in on]
        if missing:
            raise RuntimeError("mods not on after apply: %s" % ", ".join(missing))
        return on

    def pads(self, quiet=False):
        """One ViGEm pad (paddaemon on 127.0.0.1:47615 in slot 1, pad_port()), started here by own PID unless one already answers a real
        request ('reset' -> 'ok': an open port alone is not enough). Called before each launch and each case: a
        daemon that went away since (2026-12-06 19:23: a foreign one, left by another run, was stopped mid-launch and
        four cases failed on a refused pad) is started again; one whose port is open but that does not answer is
        an error (ours: stopped by its PID and started again; not ours: left alone, the run says which).
        setup "ml_pads": N (launch_by modloader): padd.py's pads 1..N and a bridge per game instead (hs_mi.MlPads).
        setup data none: no pad (the game never gets past its message box)."""
        kind = pad_kind(self.s, hs_slots.game_exe(self.copy))
        soft = kind in SOFT_PADS
        if soft and softpad.exe_reads(hs_slots.game_exe(self.copy)) is False:
            raise RuntimeError("setup.pad %r: this install has no software pads yet (build it again, or \"pad\": \"vigem\")" % kind)
        if not quiet:
            self.log("pads: %s" % ("Game-sense's own, no virtual controller" if soft else "ViGEm"))
        if not soft:
            os.environ.pop(softpad.ENV, None)
            if hs_slots.MINE[0] and not hs_slots.MINE[0].info["pads"] and not self.nodata:
                raise RuntimeError("this launch needs a ViGEm pad, and the run asked for none: its install changed since")
        else:   # (in this process's environment, so every way of starting a game passes it on, a kit's own script too)
            self.feed = self.feed or softpad.new_address()
            os.environ[softpad.ENV] = self.feed
        if not quiet:   # (a reuse launch keeps the server of the launch before: only of the same kind, and with this launch's pads in)
            if self.pads_soft not in (None, soft) or (self.padd if self.s.get("ml_pads") else getattr(self, "mlpads", None)):
                self.log("pads: the launch before used another kind: its pad server ends")
                self._stop_padd()
                if getattr(self, "mlpads", None):
                    self.mlpads.stop()
                    self.mlpads = None
                self.pad_slot = None
                hs_slots.note_pads([])
            self.pads_soft = soft
        plugged = 0 if kind == "none" else 1
        if self.nodata:   # (software: no server answers, so the game has no pad at all, not the user's either)
            return
        if self.s.get("ml_pads"):
            if getattr(self, "mlpads", None) is None:
                import hs_mi
                mp = (hs_mi.MlSoftPads if soft else hs_mi.MlPads)(self.s["ml_pads"], self.ml_game_pids, self.run, self.log,
                                  api=bool(self.s.get("api_access")))
                if soft:
                    mp.feed, mp.plugged = self.feed, plugged
                mp.start()
                self.mlpads = mp
                hs_slots.note_pads(mp.slots_got)
            else:
                self.mlpads.check()
                if soft and not quiet:
                    self.mlpads.plugged = plugged
                    self.mlpads.plug_as_started()
            self.mlpads.heal_set(keep_alive_mem_every(self.s.get("keep_alive")))   # (keep_alive.mem: no Lua on the fork)
            return
        port = pad_port()
        st = pad_probe(("127.0.0.1", port))
        if self.padd and self.padd.poll() is None:
            if st == "ok":
                if soft and not quiet:
                    self._plug_as_started(port, plugged)
                return
            self.log("pad daemon pid %d does not answer (%s): stopped, starting it again" % (self.padd.pid, st))
            subprocess.run(["taskkill", "/PID", str(self.padd.pid), "/F"], capture_output=True)
            self.padd = None
            time.sleep(0.5)
            st = pad_probe(("127.0.0.1", port))
        if st == "ok":
            feed = soft_feed_of(("127.0.0.1", port))
            if soft and feed:   # (left by an earlier run: its games' pads come from its address)
                self.feed = os.environ[softpad.ENV] = feed
                self.log("software pads already up on %d (not ours: left running)" % port)
                if not quiet:
                    self._plug_as_started(port, plugged)
                return
            if soft or feed:
                raise RuntimeError("127.0.0.1:%d has %s that is not ours, and this launch needs the other kind: stop it by "
                                   "its own PID (whoever started it), then run again" % (
                                       port, "software pads" if feed else "a ViGEm pad daemon"))
            if not quiet:
                self.log("pad daemon already up on %d (not ours: left running; answers a request)" % port)
            self._pad_known(port)
            return
        if st != "down":
            raise RuntimeError("a pad daemon that is not ours holds 127.0.0.1:%d but does not answer (%s): stop "
                               "it by its own PID (whoever started it), then run again" % (port, st))
        if quiet:
            self.log("pad daemon gone (refused on %d): starting our own" % port)
        # (no -I: vgamepad sits in the user site-packages; paddaemon.py is this tool's own script)
        plog = os.path.join(self.run, "padd.log")
        cmd = SOFTPAD_CMD + ["--feed", self.feed, "--ports", str(port), "--pads", str(plugged)] if soft else \
            PADD_CMD + (["--port", str(port)] if port != hs_slots.PAD_PORT else [])
        self.padd = subprocess.Popen(cmd,
                                     stdout=open(plog, "a"),
                                     stderr=subprocess.STDOUT, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        hs_slots.child(self.padd.pid, "pad daemon")
        for _ in range(20):
            time.sleep(0.5)
            if self.padd.poll() is not None:
                break
            if pad_probe(("127.0.0.1", port)) == "ok":
                self.log("pad daemon pid %d" % self.padd.pid)
                if not soft:
                    self._pad_known(port)
                return
        tail = open(plog, encoding="utf-8", errors="replace").read()[-400:]
        if self.padd.poll() is None:
            subprocess.run(["taskkill", "/PID", str(self.padd.pid), "/F"], capture_output=True)
        self.padd = None
        raise RuntimeError("pad daemon did not come up on %d: %s" % (port, tail.strip()))

    def pads_said(self):
        """The kind of pad of this launch, for the results' info line."""
        return {None: "no pads of ours", True: "software pads", False: "ViGEm pads"}[self.pads_soft]

    def _plug_as_started(self, port, n):
        """The software pads as a fresh server has them: n in, nothing held (the launch before may have unplugged some)."""
        with socket.create_connection(("127.0.0.1", port), timeout=5) as s:
            s.sendall(b"start %d\n" % n)
            got = s.makefile("r").readline().strip()
        if got != "ok":
            raise RuntimeError("the software pads on %d refused to start over: %s" % (port, got))

    def _pad_known(self, port):
        """The XInput slot of this run's pad, asked of its daemon. A run beside which another may start needs it (its
        game must read that pad alone); a daemon that can't say it (an older one, left up) is fine for a run that is
        alone. A pad plugged again into another slot while the game runs would not reach it: an error, not silence."""
        got = pad_slot_of(("127.0.0.1", port))
        if self.pid and self.pad_slot and got != self.pad_slot and shared_run():
            raise RuntimeError("this run's pad came back in XInput slot %s, its game reads slot %d" % (got, self.pad_slot))
        self.pad_slot = got
        if got is None and shared_run() and not hs_slots.MINE[0].be_alone(
                "its pad daemon can't say which XInput slot its pad has"):
            raise RuntimeError("the pad daemon on %d can't say which XInput slot its pad has, and another run is up: "
                               "stop that daemon by its own PID (whoever started it), then run again" % port)
        hs_slots.note_pads([got] if got else [])

    def quiet_env(self):
        """HOD_LISTEN=127.0.0.1 (hs_net.py: a test game takes nobody from another PC), the whole online log (HOD_LOG_FULL), and
        what lets an OpenHoD game's window open without taking the focus from the user (SDL reads it in the game), unless
        the kit's own env names it. Nothing in a test needs a window in front: the pads are read in the background (the
        app sets hid.background_input; only a shared pad, HOD_PAD=<n>f, asks for the front), test keys are posted, pictures are PrintWindow's."""
        own = {k: v for k, v in hs_net.GAME_ENV.items() if k == "HOD_LISTEN" or k not in (self.s.get("env") or {})}
        if not any(os.path.isfile(os.path.join(d, n)) for d in (self.copy, self.src) for n in ("openhod.json", "hodfork.json")):
            return own
        env = self.s.get("env") or {}
        out = dict(own)
        if QUIET_ENV not in env:
            out[QUIET_ENV] = "0"
        # (OpenHoD started without HoD Tools takes the mods of its last start from there: never what a kit means, unless
        # its setup.env has "HOD_LAST_START": "1", which also lets a game with software pads take them)
        if str(env.get("HOD_LAST_START") or "0") == "0":
            out[NO_LAST_START] = "1"
        return out

    def slot_env(self):
        """What this run's slot adds to its games' environment: only its own pad (HOD_PAD; HOD_OWN_PADS for the games of
        a Mod Loader with own pads), and above slot 1 a pipe number no other run has (HOD_INSTANCE above 6 names only the
        game API's pipe: no window title; slot 1 keeps 1, online runs the Mod Loader's 1-4). {} for a run that is
        alone, but for four games' pads (the Mod Loader's own rule has instance 4 read pad 4 only while in front)."""
        pads = getattr(self, "mlpads", None)
        if not shared_run():
            return {"HOD_OWN_PADS": ",".join(map(str, pads.slots_got))} if pads and pads.n > 3 and pads.slots_got else {}
        out = {}
        if getattr(self, "mlpads", None) and self.mlpads.slots_got:
            out["HOD_OWN_PADS"] = ",".join(map(str, self.mlpads.slots_got))
        elif self.pad_slot:
            out["HOD_PAD"] = str(self.pad_slot)
        if slot() > 1:   # (online runs are in slot 1)
            out["HOD_INSTANCE"] = str(10 + slot())
        return out

    def _kill_game(self, pid):
        """Ends game pid when it is this copy's game still (another process may have got the id of one that closed)."""
        if hs_slots.IS_WIN:
            return hs_slots.end(pid, exe=hs_slots.game_exe(self.copy))
        subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True)

    def _power_optout(self, pid):
        """Full speed without focus: the game opted out of Windows 11's background throttling (1 ms timers and
        no EcoQoS; hs_fps.py, B-game-slow-unfocused), unless the setup's env says HOD_POWER_THROTTLE=default."""
        import hs_fps
        if not hs_fps.wanted(self.s.get("env")):
            self.log("power throttling: Windows' default (setup env HOD_POWER_THROTTLE=default)")
            return
        try:
            self.log(hs_fps.optout(pid)[1])
        except Exception as e:  # noqa: BLE001  (never fails a launch)
            self.log("power throttling: not set: %s" % e)

    def start(self):
        self.direct_up = False         # (direct play began its stage: hs_run.Runner.await_stage then waits for it)
        self.watch = self.attacher = None
        try:
            return self._start()
        finally:   # (also a failed start: the watch never reaches a later launch's game)
            if self.watch:
                self.watch.halt.set()
            if self.attacher:   # (the chosen game's session is self.sess by now; any other one stops)
                self.attacher.close(keep=getattr(self, "sess", None))

    def _start_nodata(self, what="no game data"):
        """The exe alone: OpenHoD.exe started directly (the copy as its folder), the setup's env on top of ours.
        Also setup start.exe_alone (`what` = "with its data"): a player's double click, so no Mod Loader (no
        HOD_LAUNCHER or HOD_LAUNCH_ID, which a launcher sets and a double click never has), no play_chapter, no fast
        start."""
        exe = hs_slots.game_exe(self.copy)
        before = set(_pids_of(exe))
        env = {k: v for k, v in os.environ.items() if k not in ("HOD_LAUNCHER", "HOD_LAUNCH_ID")}
        env.update({k: str(v) for k, v in (self.s.get("env") or {}).items()})
        self.launch_t0 = time.time()
        if self.s.get("toml"):
            for t in set_toml_keys(hs_slots.game_toml(self.copy), self.s["toml"]):
                self.log("OpenHoD.toml in the copy: %s" % t)
        env.update(self.quiet_env(), **self.slot_env())
        proc = subprocess.Popen([exe], cwd=self.copy, env=env)
        hs_slots.child(proc.pid, "game")
        t0 = time.time()
        while time.time() - t0 < 60:
            new = [p for p in _pids_of(exe) if p not in before]
            if new:
                self.pid = new[0]
                self.log("game pid %d (%s), started directly, %s" % (self.pid, exe, what))
                self._power_optout(self.pid)
                return self.pid
            time.sleep(0.5)
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/F"], capture_output=True)   # (never an orphan)
        raise RuntimeError("no new OpenHoD.exe under %s within 60 s" % self.copy)

    def _start_with_api(self, api, cmd, env):
        """setup.api_access on a start Game-sense makes itself (direct play): openhodapi.start_with_tokens, then the
        access file with the setup's levels. HOD_LAUNCH_ID is made when the start has none (the game serves its API
        pipe only with one); HOD_LAUNCHER stays as it is. The tokens are never logged."""
        import uuid
        from hodlib import openhodapi
        if os.path.basename(str(cmd[0])).lower() not in [n.lower() for n in hs_slots.game_names()]:
            raise RuntimeError("setup.api_access needs the game exe itself as the launch command, not %s" % cmd[0])
        env = dict(env)
        if not env.get("HOD_LAUNCH_ID"):
            env["HOD_LAUNCH_ID"] = uuid.uuid4().hex
        proc, tokens = openhodapi.start_with_tokens(cmd, env=env, grants=api[1], online=api[3],
                                                    cwd=os.path.dirname(cmd[0]))
        hs_slots.child(proc.pid, "game")
        levels = tuple(g for g in api[2] if g in tokens)   # (an online start has no test token)
        try:
            openhodapi.write_access(api[0], env.get("HOD_INSTANCE") or 1, env["HOD_LAUNCH_ID"], tokens, levels)
        except (OSError, ValueError):   # (never an orphan: the game this start made goes too)
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/F"], capture_output=True)
            raise
        self.log("game API: started with grants %s; access file %s (%s)" % (",".join(sorted(tokens)), api[0],
                                                                         ",".join(levels)))

    def _start(self):
        self.api = None   # (a reuse launch of the exe alone has no game API: never the launch before's)
        if self.nodata:
            return self._start_nodata()
        if (self.s.get("start") or {}).get("exe_alone"):   # (the exe alone WITH its data: T-sense-fork-direct-start)
            return self._start_nodata("with its data, as a double click")
        self._kit_path()
        if self.s.get("launch_by") == "modloader":
            return self._start_modloader()
        gp = self._gamepaths()
        from hodlib import library
        from hodlib import enemyproxy
        try:
            gp.keep_listed(library.PATHS.get("exe"), library.CONTENT)
        except enemyproxy.SyncError as e:   # (no proxy: the DLC list is written first, then the proxy sync says that
            if self.proxy:                  # enemies made from base-game enemies will not appear: what C17 checks)
                raise
            self.log("no proxy: %s" % e)
        cmd = gp.launch_command(library.PATHS)
        if any("mnk" in str(c) for c in cmd):
            raise RuntimeError("launch command has an mnk flag: %s" % cmd)
        self.netplay("after_start")   # (setup.netplay "when": "after_start": after the Mod Loader's start, before the game)
        if self.s.get("toml"):   # (setup.toml: settings keys in the copy's OpenHoD.toml, written before each start)
            for t in set_toml_keys(hs_slots.game_toml(self.copy), self.s["toml"]):
                self.log("OpenHoD.toml in the copy: %s" % t)
        st = self.s.get("start") or {}
        exe = hs_slots.game_exe(self.copy)
        before = set(_pids_of(exe))
        api = self.api = api_access(self.s)
        if api and os.path.isfile(api[0]):   # (an earlier start's access file: never read by this start's clients)
            os.remove(api[0])
        if not self.proxy:   # (level or mod set-up may have placed one: a no-proxy launch never starts with it)
            dll = os.path.join(self.copy, "dxgi.dll")
            if os.path.isfile(dll):
                os.remove(dll)
                self.log("removed a dxgi.dll placed in the copy since it was made (setup proxy none)")
        edits = self.s.get("edit_at_start")
        watch = self.watch = EditAtStart(edits, self.copy, lambda: [p for p in _pids_of(exe) if p not in before],
                            self.log) if edits else None
        self._mod_session_status()   # (an earlier game's session, if any: logged and stopped)
        if getattr(self, "act", None):   # (before the launch: early writes must be in before the boot code runs them)
            from hodlib import procs
            from modloader import modloader as ml
            self.attacher = ModAttach(lambda: ml.HODMODS._new_session(self.cfg, self.act),
                                      lambda sess, pid: ml.HODMODS._attach(sess, pid, exe),
                                      lambda: [p for p in procs.exe_pids(exe)[0] if p not in before], self.log)
        auto = st.get("direct") == "auto"
        if auto:   # (run --direct-play: direct play when this build has it, else the fast start)
            st = dict(st, direct=direct_play_ok(exe))
            self.log("start.direct auto: %s" % ("direct play (the build's stamp has it)" if st["direct"] else
                                                "fast start (the build's stamp has no direct play)"))
        if self.quiet_env() or self.slot_env():   # (into the file both ways of starting read)
            env = json.load(open(self.env_path))
            if "HOD_PAD" not in (self.s.get("env") or {}):   # (a reuse launch: the launch before may have had a slot of Windows')
                env.pop("HOD_PAD", None)
            env.update(self.quiet_env(), **self.slot_env())
            json.dump(env, open(self.env_path, "w"), indent=1)
        if self.slot_env():
            self.log("slot %d: %s" % (slot(), " ".join("%s=%s" % kv for kv in sorted(self.slot_env().items()))))
        self.launch_t0 = time.time()   # (game logs older than this are an earlier launch's: _game_log_since)
        if st.get("fast", True) and not st.get("direct"):
            a = [VENV_PY if os.path.isfile(VENV_PY) else sys.executable, "-I", os.path.join(self.kit, "tools", "play_chapter.py"), "--no-mnk", "--keep-proxy",
                 "--exe", exe, "--launch", json.dumps(cmd), "--start-env", self.env_path]
            if not self.proxy:   # (no fast start without the proxy; the menus are driven by our pad, not keys,
                i = a.index("--keep-proxy")   # which would need the window's focus)
                a[i:i + 1] = ["--no-proxy-start", "--pad-daemon", str(pad_port())]
            if st.get("number") is not None:
                a += ["--number", str(st["number"])]
            elif getattr(self, "chapter", None):
                a += ["--number", str(self.chapter)]
            if st.get("stage"):
                a += ["--stage", st["stage"]]
            if st.get("character") is not None:
                a += ["--character", str(st["character"])]
            if st.get("difficulty"):   # ("hard": play_chapter writes it with the stage and character)
                a += ["--difficulty", st["difficulty"]]
            if api:   # (setup.api_access: play_chapter starts the game with the tokens and writes the access file)
                a += ["--api-access", api[0], "--api-grants", ",".join(api[1]), "--api-levels", ",".join(api[2])] \
                    + (["--api-online"] if api[3] else [])
            for attempt in (1, 2):   # (a failed start is retried once, then the launch is an ERROR, never a case
                try:          # FAIL: live 2026-12-06 20:29 "the game ignored the keys")
                    r = run_listed(a, "fast start (play_chapter.py)", cwd=os.path.join(self.kit, "tools"), timeout=300)
                except subprocess.TimeoutExpired:   # (a hung start: the same as a failed one)
                    r = subprocess.CompletedProcess(a, 124, "", "play_chapter timed out after 300 s")
                out = (r.stdout + r.stderr).strip()
                if self.proxy:
                    out = proxy_label(out, self.proxy, getattr(self, "proxy_md5", None) or md5(self.proxy))
                self.log("play_chapter rc %d: %s" % (r.returncode, out[-400:]))
                if r.returncode == 0:
                    break
                for pid in [q for q in _pids_of(exe) if q not in before]:   # (only the game this start made)
                    self._kill_game(pid)
                    self.log("start %d failed: stopped game pid %d" % (attempt, pid))
                if attempt == 2:
                    raise RuntimeError("game start-up failed twice (play_chapter rc %d): %s" % (
                        r.returncode, out.splitlines()[-1] if out else "no output"))
                time.sleep(3)
        else:
            env = dict(os.environ)
            env.update(json.load(open(self.env_path)))
            if st.get("direct"):   # (OpenHoD direct play: the chapter from the command line)
                cmd = list(cmd) + direct_play_args(st, getattr(self, "chapter", None))
                self.log("direct play: %s" % " ".join(cmd[-3:]))
            if api:
                self._start_with_api(api, cmd, env)
            else:
                hs_slots.child(subprocess.Popen(cmd, cwd=os.path.dirname(cmd[0]), env=env).pid, "game")
        t0 = time.time()
        while time.time() - t0 < 60:
            new = [p for p in _pids_of(exe) if p not in before]
            if new:
                self.pid = new[0]
                hs_slots.child(self.pid, "game", exe)
                self.log("game pid %d (%s)" % (self.pid, exe))
                self._power_optout(self.pid)
                if watch:
                    watch.finish(self.pid)
                self._watch_limits(self.pid)
                self._mod_session(self.pid)
                if st.get("direct"):   # (as the fast start, return with the stage up: the cases start in it)
                    self._wait_direct_play(strict=auto)
                return self.pid
            time.sleep(1)
        raise RuntimeError("no new OpenHoD.exe under %s within 60 s" % self.copy)

    DIRECT_RE = re.compile(r"openhod: play: (?:request \d+ (started|refused)|launch request (?:for chapter \S+ )?"
                           r"(refused))[^\n]*")

    def _wait_direct_play(self, strict, wait=180, settle=3.0):
        """Waits for the direct play's start in the game log ("openhod: play: request N started", play_game.cpp), then
        lets the players spawn. The stage still loads then: the run waits for it before a case that has no wait of its
        own (hs_run.Runner.await_stage, by self.direct_up). strict (start.direct "auto", a fast start made direct): a refusal, no start in time or
        the game gone is a set-up error, as a failed fast start; else (a kit's own "direct": true, which may check a
        refusal itself) it is only logged."""
        end = time.time() + wait
        why = "no stage start in the game log within %d s" % wait
        while time.time() < end:
            m = self.DIRECT_RE.search(self._read_text(self._game_log_since(self.launch_t0) or ""))
            if m and m.group(1) == "started":
                self.log("direct play: %s" % m.group(0).strip())
                self.direct_up = True
                time.sleep(settle)
                return
            if m:
                why = "refused: %s" % m.group(0).strip()
                break
            if self.pid not in _pids_of(hs_slots.game_exe(self.copy)):
                why = "the game closed before its stage started"
                break
            time.sleep(0.5)
        if strict:
            raise RuntimeError("direct play: %s" % why)
        self.log("direct play: %s" % why)

    def _start_modloader(self, wait=60):
        """setup "launch_by": "modloader": the kit's own Mod Loader (the kit's tools; its paths.json = this copy) on a
        free port, and NO game: the kit's `ml` steps start the games as a player would (Play, the fork online panel,
        Start Instance), so the check covers the loader's own starts. The backend attaches to the first game of this
        copy that shows (ml_game_pid). Returns 0 (no game yet)."""
        exe = hs_slots.game_exe(self.copy)
        self.ml_before = set(_pids_of(exe))
        script = os.path.join(self.kit, "tools", "modloader", "modloader.py")
        if not os.path.isfile(script):
            raise RuntimeError("launch_by modloader: the kit has no Mod Loader (%s)" % script)
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()
        py = VENV_PY if os.path.isfile(VENV_PY) else sys.executable
        if self.s.get("ml_pads"):   # (each game reads its own XInput pad n: the loader's own-pads setting, put back at stop)
            self._own_pads_on(bool(self.mlpads.slots_got))
        env = dict(os.environ)
        env.update(self.s.get("env") or {})   # (setup.env: the loader's games inherit it, instances too)
        env.update(self.quiet_env(), **self.slot_env())
        self.ml_out = open(os.path.join(self.run, "modloader.out"), "a", encoding="utf-8")
        extra = []
        api = self.api = api_access(self.s)   # (setup.api_access: the loader writes the file when asked, hs_run)
        if api:
            for f in [api[0]] * os.path.isfile(api[0]) + _inst_access_files(api):   # (an earlier start's files: never
                os.remove(f)                                                        # read by this start's clients)
            extra = ["--test-api-access", os.path.dirname(api[0])]
        self.ml_proc = subprocess.Popen([py, "-I", script, "--port", str(port), "--no-browser"] + extra,
                                        cwd=os.path.dirname(script), stdout=self.ml_out, stderr=subprocess.STDOUT,
                                        env=env)
        hs_slots.child(self.ml_proc.pid, "Mod Loader")
        self.ml_url = "http://127.0.0.1:%d" % port
        self.launch_t0 = time.time()
        import urllib.request
        t0 = time.time()
        while time.time() - t0 < wait:
            if self.ml_proc.poll() is not None:
                raise RuntimeError("the kit's Mod Loader exited (rc %s): see modloader.out" % self.ml_proc.returncode)
            try:
                rq = urllib.request.Request(self.ml_url + "/api/forkonline/state", data=b"{}",
                                            headers={"Content-Type": "application/json", "X-HoD-Loader": "1"})
                st = json.loads(urllib.request.urlopen(rq, timeout=5).read().decode("utf-8"))
                self.log("kit Mod Loader pid %d at %s (fork: %s); no game started by the set-up"
                         % (self.ml_proc.pid, self.ml_url, st.get("fork")))
                return 0
            except (OSError, ValueError):
                time.sleep(1)
        raise RuntimeError("the kit's Mod Loader did not answer within %d s" % wait)

    def _own_pads_path(self):
        return os.path.join(self.kit, "tools", "modloader", "loader_data", "instances.json")

    def _own_pads_on(self, on=True):
        """(on False: off. Software pads are each game's own already, and HOD_PAD=2 would look for a second one.) The kit Mod Loader's "own pads" setting on (instances.py: game n gets HOD_PAD=n); the old file is kept in
        memory and put back by _own_pads_back() at stop."""
        p = self._own_pads_path()
        old = self._read_text(p) if os.path.isfile(p) else None
        if not hasattr(self, "own_pads_old"):   # (a reuse launch: the first launch's original is the one put back)
            self.own_pads_old = old
        try:
            cur = json.loads(old) if old else {}
        except ValueError:
            cur = {}
        cur = cur if isinstance(cur, dict) else {}
        cur["own_pads"] = on
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            json.dump(cur, f, indent=1)
        self.log("ml_pads: %s own_pads %s" % (p, "on (game n reads XInput pad n)" if on else "off (each game has software pads of its own)"))

    def _own_pads_back(self):
        if not hasattr(self, "own_pads_old"):
            return
        p, old = self._own_pads_path(), self.own_pads_old
        del self.own_pads_old
        try:
            if old is None:
                os.remove(p)
            else:
                with open(p, "w", encoding="utf-8") as f:
                    f.write(old)
            self.log("ml_pads: %s put back" % p)
        except OSError as e:
            self.log("ml_pads: %s not put back: %s" % (p, e))

    def ml_game_pids(self):
        """This copy's games started since the kit's Mod Loader came up, oldest first."""
        exe = hs_slots.game_exe(self.copy)
        before = getattr(self, "ml_before", set())
        out = [p for p in _pids_of(exe, by_start=True) if p not in before]
        for p in out:
            hs_slots.child(p, "game (by the Mod Loader)", exe)
        return out

    def ml_log(self, n):
        """The log of the kit Mod Loader's instance n (a crash report lies beside it)."""
        ld = os.path.join(self.kit, "tools", "modloader", "loader_data")
        return hs_slots.today(os.path.join(ld, *(("game_logs", "1") if n == 1 else ("instances", str(n))), "OpenHoD.log"))

    def ml_game_pid(self):
        """The first game the kit's Mod Loader started (instance 1), once it shows; None before."""
        if not self.pid:
            new = self.ml_game_pids()
            if new:
                self.pid = new[0]
                self.log("game pid %d (started by the kit's Mod Loader)" % self.pid)
                self._power_optout(self.pid)
        return self.pid

    def _stop_modloader(self):
        for pid in self.ml_game_pids():   # (only this copy's games started since the loader came up: instances too)
            self._kill_game(pid)
            self.log("stopped game pid %d (started by the kit's Mod Loader)" % pid)
        t0 = time.time()
        while self.ml_game_pids() and time.time() - t0 < 15:
            time.sleep(0.5)
        if self.ml_proc.poll() is None:
            subprocess.run(["taskkill", "/PID", str(self.ml_proc.pid), "/F"], capture_output=True)
            self.log("kit Mod Loader pid %d stopped" % self.ml_proc.pid)
        self.ml_proc = None
        self.ml_out.close()
        self.pid = None

    def _mod_session(self, pid, wait=60):
        """The Mod Loader's hodmod.Session on this game (attached by self.attacher as the process showed, as Play's
        after_start does), then each early-code mod's result in the run log. A mod whose early writes did not go in,
        went in late, or whose plan's own late_if_set values the game does not hold is an error: the set-up fails
        (B-sense-early-mods-not-applied: sound-heap runs went on at the stock size)."""
        if not self.attacher:
            return
        self.sess = self.attacher.finish(pid)
        self.log("mod session on for %s" % ", ".join(m["id"] for m in self.act))
        end = time.time() + wait   # (the fast start returns in the stage: the boot code ran long ago; a plain start
        while True:                #  to the title may still be booting)
            lines, bad, pending = early_verdict(self.act, self.sess.status(), getattr(self.sess, "proc", None))
            fl, fbad, fpend = fork_heap_verdict(
                self.act, self._read_text(self._game_log_since(getattr(self, "launch_t0", 0))),
                self._read_text(os.path.join(self.copy, "hodmods", "copy.txt")), time.time() >= end)
            lines, bad, pending = lines + fl, bad + fbad, pending + fpend   # (a fork build: the log, not guest memory)
            if bad or not pending or time.time() >= end:
                break
            time.sleep(0.25)
        for ln in lines:
            self.log("early mod %s" % ln)
        if bad or pending:
            raise RuntimeError("game mods with early code writes not in effect: %s" % "; ".join(bad + pending))

    def _game_log_since(self, t0):
        """The newest game log written since this launch began (t0, a second of slack for file times), else '': an
        earlier run's log, which may name another size, is never read."""
        d = os.path.join(self.copy, "logs")
        try:
            files = [os.path.join(d, f) for f in os.listdir(d)]
            files = [f for f in files if os.path.isfile(f) and os.path.getmtime(f) >= t0 - 1]
        except OSError:
            return ""
        return max(files, key=os.path.getmtime, default="")

    @staticmethod
    def _read_text(path):
        """A small text file as text ('' when it can't be read: the game may still be writing it)."""
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                return f.read() if path else ""
        except OSError:
            return ""

    def _mod_session_status(self):
        sess = getattr(self, "sess", None)
        if sess:
            try:
                self.log("mod session: %s" % json.dumps(sess.status(), default=str)[:400])
            except Exception as e:   # noqa: BLE001
                self.log("mod session status: %s" % e)
            sess.stop.set()
            self.sess = None

    def _watch_limits(self, pid):
        """Runs stagetime.Watcher (the Mod Loader session's own-time-limit setter) on the game while it runs, when an
        installed chapter has a limit (F3 2026-12-06: without it the clock stayed at the game's 1800 s)."""
        if not getattr(self, "limits", None):
            return
        import threading
        from hodlib import enemyproxy, hodmod, stagetime
        if enemyproxy.fork_without_proxy(hs_slots.game_exe(self.copy)):   # (OpenHoD takes no memory
            self.log("time limit watcher off: OpenHoD takes no memory patching (fork row %s)" % hodmod.FORK_ROW_STAGE)
            return                                                                      #  patching: OPENHOD_LAUNCHER_SPEC §1)
        try:
            proc = hodmod.Proc(pid)
        except OSError as e:
            self.log("time limit watcher: %s" % e)
            return
        w, limits, log = stagetime.Watcher(proc, self.limits), self.limits, self.log

        def run():
            try:
                while proc.alive():
                    try:
                        done = w.tick()
                    except stagetime.GameMismatch as err:
                        log("time limit watcher: %s" % err)
                        return
                    except OSError:
                        done = None
                    if done:
                        log("time limit set: stage %s %d s" % done)
                    time.sleep(0.1)
            finally:
                proc.close()

        threading.Thread(target=run, daemon=True).start()
        self.log("time limit watcher on for %s" % limits)

    def stop(self, pads=True):
        """The game by its own PID; the pad daemon too unless the next launch reuses this copy (pads=False)."""
        try:
            if getattr(self, "ml_proc", None):   # (launch_by modloader: its games, then the loader)
                self._stop_modloader()
            self._own_pads_back()
        finally:
            if getattr(self, "mlpads", None):   # (setup ml_pads: this launch's games are gone; padd.py and the bridges
                self.mlpads.heal_stop()         #  stay for a reuse launch, else stop; the heal loop never outlives the games)
                self.mlpads.forget()
                if pads:
                    self.mlpads.stop()
                    self.mlpads = None
        if self.pid:
            self._mod_session_status()
            got = self._kill_game(self.pid)
            if got in ("stays", "other"):
                self.log("game pid %d: %s" % (self.pid, "could not be ended" if got == "stays" else "belongs to another process now"))
            exe = hs_slots.game_exe(self.copy)
            t0 = time.time()
            while self.pid in _pids_of(exe) and time.time() - t0 < 15:   # (gone before its files are touched: a
                time.sleep(0.5)                                          # closing game still holds its logs)
            self.log("stopped game pid %d (%.1f s)" % (self.pid, time.time() - t0))
            self.pid = None
        api = getattr(self, "api", None)
        if api and os.path.isfile(api[0]):   # (setup.api_access: the tokens die with the game; the file goes too)
            os.remove(api[0])
            self.log("game API access file removed: %s" % api[0])
        for f in _inst_access_files(api):
            os.remove(f)
        if pads:
            self._stop_padd()

    def _stop_padd(self):
        """Our own one-game pad server (software or ViGEm) ends."""
        if self.padd and self.padd.poll() is None:
            try:
                s = socket.create_connection(("127.0.0.1", pad_port()), timeout=2)
                s.sendall(b"quit\n")
                s.close()
                time.sleep(1)
            except OSError:
                pass
            if self.padd.poll() is None:
                subprocess.run(["taskkill", "/PID", str(self.padd.pid), "/F"], capture_output=True)
            self.log("pad daemon pid %d stopped" % self.padd.pid)
            self.padd = None

    def remove(self):
        if is_source_path(self.copy) \
                or os.path.normcase(os.path.abspath(self.copy)) == os.path.normcase(os.path.abspath(self.src)):
            raise RuntimeError("refusing to remove a source install")
        if not self.made:
            self.log("remove: the copy/kit were not made by this run: left alone")
            return
        if self.nodata:   # (no kit and no junction were made: only the copy, never the default kit's path)
            rmtree_retry(self.copy)
            self.log("removed the no-data copy")
            return
        for n in KITJ + KITJ_OLD:
            _unjunction(os.path.join(self.kit, n))
        for n in JUNCT:
            _unjunction(os.path.join(self.copy, n))
        for n in JUNCT:
            if os.path.exists(os.path.join(self.copy, n)):
                raise RuntimeError("junction still there: %s" % n)
        for n in KITJ + KITJ_OLD:
            if os.path.exists(os.path.join(self.kit, n)):
                raise RuntimeError("junction still there: %s" % n)
        try:   # (evidence first: the copy's logs go with it [live 2026-12-06: failed runs lost their proxy log])
            kept = self.keep_logs()
            self.log("logs kept in %s: %s" % (os.path.join(self.run, "logs"), ", ".join(kept) or "none found"))
        except Exception as e:   # noqa: BLE001  (never a reason to leave the copy behind)
            self.log("logs not kept: %s" % e)
        waited, err = 0.0, None
        for p in (self.copy, self.kit):   # (the kit goes even when the copy could not)
            try:
                waited += rmtree_retry(p)
            except OSError as e:
                err = err or e
        if err:
            raise err
        self.log("removed copy and kit" + (" (after %.0f s of files still in use)" % waited if waited else ""))

    def keep_logs(self):
        """Copies the copy's logs (hodmods/*.log, the proxy's; logs/*, the game's newest LOG_KEEP) into
        <launch run folder>/logs before the copy is removed, and the kit Mod Loader's game logs (kit_game_logs_<n>_*,
        kit_instances_<n>_*), and the game's shader recording (user_cache_shaders_shareable_*). The copied names: relative to the copy, absolute for the kit's."""
        dest = os.path.join(self.run, "logs")
        found = []
        for sub in ("hodmods", ""):
            d = os.path.join(self.copy, sub)
            if os.path.isdir(d):
                found += [os.path.join(sub, f) for f in sorted(os.listdir(d))
                          if f.lower().endswith(".log") and os.path.isfile(os.path.join(d, f))]
        d = os.path.join(self.copy, "logs")
        if os.path.isdir(d):
            gl = [f for f in os.listdir(d) if os.path.isfile(os.path.join(d, f))]
            gl.sort(key=lambda f: os.path.getmtime(os.path.join(d, f)), reverse=True)
            found += [os.path.join("logs", f) for f in gl[:LOG_KEEP]]
        # (the shader recording of an OpenHoD game: what the shipped shader seed is made from [T-recomp-fork-shader-seed])
        sh = os.path.join("user", "cache", "shaders", "shareable")
        d = os.path.join(self.copy, sh)
        if os.path.isdir(d):
            found += [os.path.join(sh, f) for f in sorted(os.listdir(d)) if f.lower().endswith((".xpso", ".xsh"))]
        # (the kit Mod Loader's game logs: a fork game it starts logs into loader_data\game_logs\<n> and an instance
        # into loader_data\instances\<n>, both inside the kit, which goes too [fork_r1_hooks 2026-12-12 lost them])
        ld = os.path.join(self.kit, "tools", "modloader", "loader_data")
        for sub in ("game_logs", "instances"):
            d = os.path.join(ld, sub)
            try:
                for n in (sorted(os.listdir(d)) if os.path.isdir(d) else ()):
                    dn = os.path.join(d, n)
                    if os.path.isdir(dn):
                        found += [os.path.join(ld, sub, n, f) for f in sorted(os.listdir(dn))
                                  if f.lower().endswith(".log") and os.path.isfile(os.path.join(dn, f))]
            except OSError as e:   # (the copy's own logs are still kept)
                self.log("kit logs not listed: %s: %s" % (d, e))
        kept = []
        for r in found:
            src = os.path.join(self.copy, r)   # (an absolute r, a kit log, stays itself)
            try:
                os.makedirs(dest, exist_ok=True)
                name = "kit_" + os.path.relpath(r, ld) if os.path.isabs(r) else r
                if os.path.getsize(src) > LOG_MAX:   # (too big to copy whole: keep the head and the tail, as evidence)
                    part = 8 << 20
                    size = os.path.getsize(src)
                    with open(src, "rb") as fi, open(os.path.join(dest, name.replace(os.sep, "_")), "wb") as fo:
                        fo.write(fi.read(part))
                        fo.write(b"\n=== log cut: %d MB in the middle left out (over %d MB) ===\n" % (
                            (size - 2 * part) >> 20, LOG_MAX >> 20))
                        fi.seek(size - part)
                        fo.write(fi.read(part))
                    self.log("log kept as head + tail (over %d MB, %d MB): %s" % (LOG_MAX >> 20, size >> 20, r))
                    kept.append(r)
                    continue
                shutil.copyfile(src, os.path.join(dest, name.replace(os.sep, "_")))
                kept.append(r)
            except OSError as e:
                self.log("log not kept: %s: %s" % (r, e))
        if keep_alive_every(self.s.get("keep_alive")):   # (evidence: the mod loaded, and how often it acted)
            c = keep_alive_count([os.path.join(self.copy, r) for r in found if r.startswith("hodmods")])
            self.log("keep_alive: %s, %d heals, %d killing hits cut" % (
                "on" if c["on"] else "NOT SEEN in the proxy log (the mod may not have loaded)", c["heal"], c["saved"]))
        return kept

    # -- evidence paths
    def logs(self):
        d = os.path.join(self.copy, "logs")
        newest = max((os.path.join(d, f) for f in os.listdir(d) if not f.startswith("crash_")),   # (a crash report is
                     key=os.path.getmtime, default="") if os.path.isdir(d) else ""                 #  newer than the log)
        return {"proxy": os.path.join(self.copy, "hodmods", "hodproxy.log"), "game": newest,
                "save": os.path.join(self.copy, SAVE_REL),
                "start": os.path.join(self.run, START_LOG) if getattr(self, "run", None) else ""}   # (this launch's start
        #   summary only: mods() writes it anew; "" for a Setup made without a run folder)


def pack_folder(folder):
    """A mod folder (hodmod.json + its scripts, as the examples ship) packed as a .hodmod: each file the manifest names
    ("files/...": scripts, settings, motions; format 1 or 2) is taken from that path in the folder, or from the file of
    that name at the folder's top."""
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    from hodlib import hodmod
    m = json.load(open(os.path.join(folder, "hodmod.json"), encoding="utf-8"))
    files = {}

    def named(v):
        if isinstance(v, (dict, list)):
            for x in v.values() if isinstance(v, dict) else v:
                yield from named(x)
        elif isinstance(v, str) and v.startswith("files/") and not v.endswith("/") and ".." not in v.split("/"):
            yield v
    for p in named(m):
        for src in (os.path.join(folder, *p.split("/")), os.path.join(folder, os.path.basename(p))):
            if os.path.isfile(src):   # (one that is nowhere: build_patch says which)
                with open(src, "rb") as f:
                    files[p] = f.read()
                break
    fdir = os.path.join(folder, "files")      # (the mod's other files: textures, data, required scripts)
    for d, _, fs in os.walk(fdir):
        for f in fs:
            full = os.path.join(d, f)
            name = os.path.relpath(full, folder).replace(os.sep, "/")
            if name not in files:
                files[name] = open(full, "rb").read()
    return hodmod.build_patch(m, files)


def edit_file(root, e):
    """setup.edit_at_start entry {"file": REL, "re": regex (multiline), "to": replacement}: one change to a file of the
    copy, bytes otherwise untouched. Raises when the file or the text is not there."""
    sub = e["file"].replace("\\", "/")
    if os.path.isabs(sub) or ":" in sub or ".." in sub.split("/"):
        raise RuntimeError("edit_at_start 'file' must be a path inside the copy: %r" % e["file"])
    p = hs_slots.today(os.path.join(root, sub))
    with open(p, "rb") as f:
        text = f.read().decode("latin-1")
    new, n = re.subn(e["re"], e["to"], text, count=1, flags=re.M)
    if not n:
        raise RuntimeError("edit_at_start: %s has nothing that matches %r" % (e["file"], e["re"]))
    with open(p, "wb") as f:
        f.write(new.encode("latin-1"))


class EditAtStart:
    """setup.edit_at_start: files of the copy changed as soon as a new game process shows, i.e. after the tools' syncs
    (which rewrite hodmods files at every start) and long before the first stage reads them. A retried start syncs
    again, so each new process gets the edits again."""

    def __init__(self, edits, copy, new_pids, log, every=0.5):
        self.edits, self.copy, self.new_pids, self.log, self.every = edits, copy, new_pids, log, every
        self.done, self.errors = set(), {}
        self.halt = threading.Event()
        self.th = threading.Thread(target=self.run, daemon=True)
        self.th.start()

    def run(self):
        while not self.halt.is_set():
            self.look()
            self.halt.wait(self.every)

    def look(self):
        for pid in self.new_pids():
            if pid in self.done or pid in self.errors:
                continue
            try:
                for e in self.edits:
                    edit_file(self.copy, e)
                    self.log("edit_at_start (game pid %d): %s changed" % (pid, e["file"]))
                self.done.add(pid)
            except (OSError, RuntimeError, re.error) as err:
                self.errors[pid] = str(err)

    def finish(self, pid):
        """Stops the watch; an error unless the game that runs now got the edits."""
        self.halt.set()
        self.th.join(30)
        if pid not in self.done and pid not in self.errors:
            self.look()
        if pid not in self.done:
            raise RuntimeError("edit_at_start did not reach game pid %d: %s" % (pid, self.errors.get(pid, "not seen")))


def session_mods(act):
    """The game mods (start_setup's "act") that get the Mod Loader's hodmod.Session: all of them, as Play's
    after_start(cfg, act, ...) does. The Session itself tells which need writes (early code, modules, libraries,
    Survival arena, stage times) and which only say "in place" (file and proxy-run mods). Keeping only modules /
    early_lib dropped the plain early code writes (sound-heap): B-sense-early-mods-not-applied."""
    return [m for m in act or () if (m.get("check") or {}).get("plan") is not None]


FORK_PROFILE = "B13EBABEBABEBABE"
UUID_RE = re.compile(r"[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}\Z")


def ensure_fork_profile(copy, sources):
    """The fork copy's user\\B13EBABEBABEBABE folder: "" when it is there, else the source folder it was copied from
    (the first of `sources` that has one); RuntimeError (clear message) when none has."""
    d = os.path.join(copy, "user", FORK_PROFILE)
    if os.path.isdir(d):
        return ""
    for src in sources:
        sd = os.path.join(src, "user", FORK_PROFILE)
        if os.path.isdir(sd):
            shutil.copytree(sd, d)
            return src
    raise RuntimeError("fork copy has no save profile user\\%s and none of %s has one: HoD would open its "
                       "'create save' box and Game-sense could not pass it; make the profile by hand once" % (
                           FORK_PROFILE, ", ".join(sources)))


def set_install_save_location(path):
    """OpenHoD.toml: [harmony] save_location = "install" (the section and line added, or the line replaced;
    CRLF/BOM kept). True when the file changed."""
    raw = open(path, "rb").read() if os.path.isfile(path) else b""
    bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw[3:].decode("utf-8") if bom else raw.decode("utf-8")
    eol = "\r\n" if "\r\n" in text else "\n"
    lines = text.split(eol)
    if not text:
        lines = []
    want = 'save_location = "install"'
    sec = None
    for i, ln in enumerate(lines):
        t = ln.strip()
        if t.startswith("["):
            if sec is not None and t != "[harmony]":
                lines.insert(i, want)        # (the section ended without the key)
                sec = None
                break
            sec = i if t == "[harmony]" else None
        elif sec is not None and re.match(r"save_location\s*=", t):
            if t == want:
                return False
            lines[i] = want
            sec = None
            break
    else:
        if sec is not None:                  # (the section is the last one)
            lines.insert(len(lines) if lines[-1].strip() else len(lines) - 1, want)
            if lines[-1] != "":
                lines.append("")
        else:
            if lines and lines[-1] != "":
                lines.append("")
            lines += ["[harmony]", want, ""]
    out = eol.join(lines).encode("utf-8")
    open(path, "wb").write((b"\xef\xbb\xbf" if bom else b"") + out)
    return True


def toml_value(v):
    """A TOML value for a str / bool / int / float (strings quoted, backslashes and quotes escaped)."""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    if isinstance(v, str):
        return '"%s"' % v.replace("\\", "\\\\").replace('"', '\\"')
    raise ValueError("setup toml: %r is not a str, bool or number" % (v,))


def set_toml_keys(path, tables):
    """OpenHoD.toml: {"gpu.xenos": {"present_filter": "nearest"}, ...} -> each key set in its [table] (the
    line replaced, or added at the table's end; the table added at the file's end when missing; CRLF/BOM kept). A value
    None (null in a kit) takes the key's line out: the game then uses its own default. Returns the "table.key = value"
    texts written."""
    raw = open(path, "rb").read() if os.path.isfile(path) else b""
    bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw[3:].decode("utf-8") if bom else raw.decode("utf-8")
    eol = "\r\n" if "\r\n" in text else "\n"
    lines = text.split(eol) if text else []
    done = []
    for table, keys in tables.items():
        if not isinstance(keys, dict):
            raise ValueError("setup toml: [%s] must map key names to values" % table)
        for key, value in keys.items():
            if value is None:
                at = None
                for i, ln in enumerate(lines):
                    if ln.strip().startswith("["):
                        at = ln.strip()
                    elif at == "[%s]" % table and re.match(r"\s*%s\s*=" % re.escape(key), ln):
                        lines[i] = None
                lines = [ln for ln in lines if ln is not None]
                done.append("%s.%s: no line" % (table, key))
                continue
            want = "%s = %s" % (key, toml_value(value))
            done.append("%s.%s = %s" % (table, key, toml_value(value)))
            start = next((i for i, ln in enumerate(lines) if ln.strip() == "[%s]" % table), None)
            if start is None:
                while lines and lines[-1] == "":
                    lines.pop()
                lines += ["", "[%s]" % table, want, ""]
                continue
            end = next((i for i in range(start + 1, len(lines)) if lines[i].strip().startswith("[")), len(lines))
            hit = next((i for i in range(start + 1, end)
                        if re.match(r"\s*%s\s*=" % re.escape(key), lines[i])), None)
            if hit is not None:
                lines[hit] = want
            else:
                at = end
                while at > start + 1 and lines[at - 1].strip() == "":
                    at -= 1
                lines.insert(at, want)
    if lines and lines[-1] != "":
        lines.append("")
    open(path, "wb").write((b"\xef\xbb\xbf" if bom else b"") + eol.join(lines).encode("utf-8"))
    return done


FORK_HEAP_RE = re.compile(r"(?:openhod|hodfork): sound heap: (\d+) MiB at 0x[0-9A-Fa-f]+")
FORK_HEAP_GREW_RE = re.compile(r"(?:openhod|hodfork): sound heap: grew to (\d+) MiB")   # (heap-grow builds)
FORK_HEAP_NOMEM_RE = re.compile(r"(?:openhod|hodfork): ((?:sound heap|object heap [0-9A-Fa-f]+): no memory for [^\r\n]*)")
FORK_HEAP_KEY_RE =re.compile(r"^\s*sound_heap_mib\s+(\d+)", re.M)


def fork_heap_verdict(act, log_text, copy_text, final=False):
    """The sound-heap game mod on an OpenHoD build (plan["fork_heap"]): it writes no exe bytes there, the fork reads the
    size from the copy's hodmods/copy.txt (sound_heap_mib) and logs "openhod: sound heap: N MiB at 0x..." once the game
    made the heap. In effect: the newest such line in the game's log says the size copy.txt holds (the larger of the
    mod's and what the installed packs need). -> (lines, bad, pending) as early_verdict; nothing for a stock size. A
    size that is not the asked one is pending (an older log may still be what is read) until `final`, the deadline."""
    lines, bad, pending = [], [], []
    for m in act or ():
        plan = (m.get("check") or {}).get("plan") or {}
        if plan.get("heap_grow"):   # (a heap-grow build: no copy.txt size; it fails only when the game ran out of memory)
            starved = FORK_HEAP_NOMEM_RE.findall(log_text or "")
            grew = FORK_HEAP_GREW_RE.findall(log_text or "")
            if starved:
                bad.append("%s: the game's log says the heap ran out of memory (%s)" % (m["id"], starved[-1].strip()))
                lines.append("NOT IN EFFECT %s: %s" % (m["id"], starved[-1].strip()))
            else:
                lines.append("%s: the heap grows by itself on this build%s" % (
                    m["id"], " (log: sound heap grew to %s MiB)" % grew[-1] if grew else ""))
            continue
        fh = plan.get("fork_heap")
        if fh is None:
            continue
        got = FORK_HEAP_KEY_RE.search(copy_text or "")
        want = int(got.group(1)) if got else int(fh.get("sound") or 0)
        if not want:
            continue
        seen = FORK_HEAP_RE.findall(log_text or "")
        if not seen:
            why = (pending, "%s: no 'openhod: sound heap' line in the game's log yet (copy.txt asks for %d MiB)" % (m["id"], want))
        elif int(seen[-1]) != want:
            why = (bad if final else pending, "%s: the game's log says a sound heap of %s MiB, copy.txt asked for %d MiB" % (m["id"], seen[-1], want))
        else:
            lines.append("%s: in effect, the fork's log says its sound heap is %d MiB" % (m["id"], want))
            continue
        why[0].append(why[1])
        lines.append("NOT IN EFFECT " + why[1])
    return lines, bad, pending


def early_verdict(act, status, proc):
    """Whether each mod with early code writes (plan["early"]) is in effect in the game -> (lines, bad, pending).
    status: Session.status(); proc: the session's hodmod.Proc (None before it attached). In effect: state not failed,
    all its early writes counted as applied, not "applied late", and for each of its written groups' late_if_set
    (the plan's own values, e.g. sound-heap's guest u32 0x8291E35C) the address is set, holds the chosen value when
    the plan names one ("equals"), and then_nonzero is set. bad: can't come right in this game; pending: not yet."""
    lines, bad, pending = [], [], []
    for m in act or ():
        plan = (m.get("check") or {}).get("plan") or {}
        early = plan.get("early") or []
        if not early:
            continue
        mid = m["id"]
        s = status.get(mid) or {}
        state, msg = s.get("state"), s.get("msg") or ""
        why = None
        if state in ("failed", "ended"):
            why = (bad, "%s: %s (%s)" % (mid, state, msg))
        elif state not in ("applied", "waiting") or (s.get("applied") or 0) < len(early):
            why = (pending, "%s: early writes not in yet (state %s: %s)" % (mid, state, msg))
        elif "applied late" in msg:
            why = (bad, "%s: %s" % (mid, msg))
        if why:
            why[0].append(why[1])
            lines.append("NOT IN EFFECT " + why[1])
            continue
        groups = {w[4] for w in early}
        reads = []
        for gid, late in plan.get("early_late") or []:
            if gid not in groups:   # (a group with no write for these options: nothing went in)
                continue
            cur = proc.guest(late["guest"], late["size"]) if proc else None
            where = "guest 0x%08X" % late["guest"]
            if not cur or not any(cur):
                why = (pending, "%s group %s: %s not set yet" % (mid, gid, where))
                break
            want = (late.get("equals") or (None, None))[0]
            if want is not None and cur != want:
                stock = late["equals"][1]
                why = (bad, "%s group %s: %s holds %s, not the chosen %s%s" % (
                    mid, gid, where, cur.hex(), want.hex(), " (the game's own value: the writes came too late)"
                    if cur == stock else ""))
                break
            if late.get("then_nonzero") is not None:
                v = proc.guest(late["then_nonzero"], 4)
                if not v or not any(v):
                    why = (pending, "%s group %s: guest 0x%08X still 0 (%s)" % (
                        mid, gid, late["then_nonzero"], late.get("fail") or "not set up"))
                    break
            reads.append("%s = %s%s" % (where, cur.hex(), " (the chosen value)" if want is not None else ""))
        if why:
            why[0].append(why[1])
            lines.append("NOT IN EFFECT " + why[1])
            continue
        lines.append("%s: in effect, %d early write%s (%s)%s" % (mid, len(early), "" if len(early) == 1 else "s", msg,
                                                                  "; " + ", ".join(reads) if reads else ""))
    return lines, bad, pending


class ModAttach:
    """The Mod Loader's hodmod.Session for this launch's game mods, made and attached to each new game process as soon
    as it shows (polled every 20 ms with the Toolhelp list, as Play's after_start polls every 50 ms), from before the
    launch: the fast start's play_chapter only returns with the stage up, long after the boot code that early writes
    change (sound-heap's heap size) has run. A retried start's new process gets a session of its own."""

    def __init__(self, new_session, attach, new_pids, log, every=0.02):
        self.new_session, self.attach, self.new_pids, self.log, self.every = new_session, attach, new_pids, log, every
        self.sessions = {}
        self.halt = threading.Event()
        self.th = threading.Thread(target=self.run, daemon=True)
        self.th.start()

    def run(self):
        while not self.halt.is_set():
            try:
                self.look()
            except Exception as e:   # noqa: BLE001  (a listing that failed: tried again next time)
                self.log("mod session watch: %s" % e)
            self.halt.wait(self.every)

    def look(self):
        for pid in self.new_pids():
            if pid in self.sessions:
                continue
            sess = self.sessions[pid] = self.new_session()
            threading.Thread(target=self.attach, args=(sess, pid), daemon=True).start()
            self.log("mod session attaching to new game pid %d" % pid)

    def finish(self, pid):
        """Stops the watch -> the session of game pid (the one that runs now); the others stop."""
        self.halt.set()
        self.th.join(10)
        if pid not in self.sessions:
            self.look()
        sess = self.sessions.get(pid)
        if sess is None:
            raise RuntimeError("the mod session never saw game pid %d" % pid)
        self.close(keep=sess)
        return sess

    def close(self, keep=None):
        self.halt.set()
        for s in self.sessions.values():
            if s is not keep:
                s.stop.set()


def find_game_pid(name=None):
    """The one running game process by image name (--attach); None when there is none or more than one."""
    names = [name] if name and os.path.basename(name).lower() not in ("harmonyrecomp.exe", "openhod.exe") else hs_slots.game_names()
    r = subprocess.run(["powershell", "-NoProfile", "-Command",
                        "Get-Process %s -ErrorAction SilentlyContinue | ForEach-Object { $_.Id }"
                        % ",".join(os.path.splitext(os.path.basename(n))[0] for n in names)], capture_output=True, text=True)
    ids = [int(x) for x in r.stdout.split() if x.isdigit()]
    return ids[0] if len(ids) == 1 else None


def pad_probe(addr=("127.0.0.1", 47615), timeout=2.0):
    """'ok' when a paddaemon at addr answers a real request ('reset' -> 'ok'; it releases all buttons, harmless
    between cases), 'down' when nothing listens (refused), else why it does not answer (hung, wrong reply)."""
    try:
        s = socket.create_connection(addr, timeout=timeout)
    except (ConnectionRefusedError, socket.timeout):
        return "down"   # (Windows retries a refused localhost connect: it can end as a timeout; a live daemon,
        #                  even a hung one, accepts at once)
    except OSError as e:
        return "down" if getattr(e, "winerror", None) == 10061 else "connect: %s" % e
    try:
        s.settimeout(timeout)
        s.sendall(b"reset\n")
        buf = b""
        while b"\n" not in buf:
            chunk = s.recv(64)
            if not chunk:
                break
            buf += chunk
        line = buf.decode("ascii", "replace").strip()
        return "ok" if line == "ok" else "reply %r" % line[:40]
    except OSError as e:
        return "no reply: %s" % e
    finally:
        try:
            s.close()
        except OSError:
            pass


def soft_feed_of(addr, timeout=2.0):
    """The address the games read from when software pads (softpad.py) answer at addr; None for a ViGEm daemon."""
    try:
        with socket.create_connection(addr, timeout=timeout) as s:
            s.settimeout(timeout)
            s.sendall(b"soft\n")
            line = s.makefile("r").readline().strip()
    except OSError:
        return None
    return line[5:] if line.startswith("soft ") else None


def pad_slot_of(addr, timeout=2.0, tries=10):
    """The XInput slot (1-4) of the pad of the paddaemon at addr, None when it can't say (an older daemon, or Windows has
    given the pad no slot within `tries` half seconds)."""
    for _ in range(tries):
        try:
            with socket.create_connection(addr, timeout=timeout) as s:
                s.settimeout(timeout)
                s.sendall(b"xinput\n")
                line = s.makefile("r").readline().split()
        except OSError:
            return None
        if line[:1] != ["slot"]:
            return None
        if line[1:] and line[1] in ("1", "2", "3", "4"):
            return int(line[1])
        time.sleep(0.5)
    return None


def run_listed(cmd, what, timeout, **kw):
    """subprocess.run(capture_output, text) with the process on the run's list of started processes meanwhile."""
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, **kw)
    hs_slots.child(p.pid, what)
    try:
        out, err = p.communicate(timeout=timeout)
    except BaseException:
        p.kill()
        p.communicate()
        raise
    return subprocess.CompletedProcess(cmd, p.returncode, out, err)


def _pids_of(exe, by_start=False):
    """PIDs of the game (OpenHoD.exe) running from exactly this path (by_start: oldest first)."""
    r = subprocess.run(["powershell", "-NoProfile", "-Command",
                        "Get-Process '" + os.path.splitext(os.path.basename(exe))[0] + "' -ErrorAction SilentlyContinue | "
                        "ForEach-Object { \"$($_.Id)|$($_.StartTime.Ticks)|$($_.Path)\" }"],
                       capture_output=True, text=True)
    out = []
    for ln in r.stdout.splitlines():
        pid, _, rest = ln.partition("|")
        ticks, _, path = rest.partition("|")
        if pid.strip().isdigit() and path.strip() and                 os.path.normcase(os.path.abspath(path.strip())) == os.path.normcase(os.path.abspath(exe)):
            out.append((int(ticks) if ticks.strip().isdigit() else 0, int(pid)))
    return [p for _, p in (sorted(out) if by_start else out)]


# ------------------------------------------------------------------------------------------------- selftest
def selftest():
    """Offline: clean-up keeps the copy's logs and retries a file still in use (temp folders only)."""
    import stat
    import tempfile
    import unittest
    if "__compiled__" in globals():   # (the kit runner's set-up is not in the package: Setup() refuses there)
        raise unittest.SkipTest("the kit runner's set-up (hodsense run) needs the source folder")

    def ok(name, cond, info=""):
        print(("  ok   " if cond else "  FAIL ") + name + (("  (%s)" % info) if info else ""))
        if not cond:
            raise SystemExit("hs_setup selftest failed: " + name)

    def busy(n, err=32):
        calls = []

        def rm(p):
            calls.append(p)
            if len(calls) <= n:
                e = PermissionError(13, "in use")
                e.winerror = err
                raise e
        return rm, calls

    print("hs_setup selftest")
    def _fails(fn):
        try:
            fn()
        except RuntimeError:
            return True
        return False

    with tempfile.TemporaryDirectory() as td:   # fork copy: profile + save_location
        cp, sr = os.path.join(td, "c"), os.path.join(td, "s")
        os.makedirs(os.path.join(cp, "user")); os.makedirs(os.path.join(sr, "user", FORK_PROFILE, "x"))
        ok("fork profile: missing -> copied from the source", ensure_fork_profile(cp, [sr]) == sr and
           os.path.isdir(os.path.join(cp, "user", FORK_PROFILE, "x")))
        ok("fork profile: present -> nothing", ensure_fork_profile(cp, [sr]) == "")
        os.rmdir(os.path.join(cp, "user", FORK_PROFILE, "x")); os.rmdir(os.path.join(cp, "user", FORK_PROFILE))
        ok("fork profile: nowhere -> clear error", _fails(lambda: ensure_fork_profile(cp, [td])))
        t = os.path.join(td, "h.toml")
        for name, body, want in (
                ("no section", "a = 1\r\n", "a = 1\r\n\r\n[harmony]\r\nsave_location = \"install\"\r\n"),
                ("empty file", "", "[harmony]\nsave_location = \"install\"\n"),
                ("replaced", "[harmony]\nsave_location = \"documents\"\nz = 2\n", "[harmony]\nsave_location = \"install\"\nz = 2\n"),
                ("section, no key", "[harmony]\nz = 2\n[ui]\nq = 1\n", "[harmony]\nz = 2\nsave_location = \"install\"\n[ui]\nq = 1\n"),
                ("last section, no key", "[harmony]\nz = 2\n", "[harmony]\nz = 2\nsave_location = \"install\"\n"),
                ("other section's key ignored", "[ui]\nsave_location = \"x\"\n", "[ui]\nsave_location = \"x\"\n\n[harmony]\nsave_location = \"install\"\n")):
            open(t, "wb").write(body.encode())
            ch = set_install_save_location(t)
            got = open(t, "rb").read().decode()
            ok("save_location: " + name, got == want and ch and not set_install_save_location(t), repr(got))
    sleeps = []
    rm, calls = busy(3)
    ok("rmtree_retry: a file in use (WinError 32) is tried again until it lets go",
       rmtree_retry("x", wait=10, step=1.0, rm=rm, sleep=sleeps.append) == 3.0 and len(calls) == 4, calls)
    rm, calls = busy(99)
    try:
        rmtree_retry("x", wait=5, step=1.0, rm=rm, sleep=sleeps.append)
        raised = False
    except OSError:
        raised = True
    ok("rmtree_retry: a lock that never clears is an error after the wait", raised and len(calls) == 6, len(calls))
    rm, calls = busy(1, err=3)
    try:
        rmtree_retry("x", rm=rm, sleep=sleeps.append)
        raised = False
    except OSError:
        raised = True
    ok("rmtree_retry: other errors (not in use) are not retried", raised and len(calls) == 1)

    def gone(p):
        raise FileNotFoundError(p)
    ok("rmtree_retry: a folder already gone is fine", rmtree_retry("x", rm=gone) == 0.0)
    rm, calls = busy(2, err=145)
    ok("rmtree_retry: directory not empty (WinError 145, a delete-pending file) is tried again",
       rmtree_retry("x", rm=rm, sleep=sleeps.append) == 2.0 and len(calls) == 3)
    tmp0 = tempfile.mkdtemp(prefix="hs_setup_selftest_")
    passes = []

    def half(p):   # (a pass that returns or hits a vanished file while the folder is still there, then a real one)
        passes.append(p)
        if len(passes) == 1:
            raise FileNotFoundError(p)
        if len(passes) >= 3:
            shutil.rmtree(p)
    ok("rmtree_retry: a pass that leaves the folder there is not taken as removed",
       rmtree_retry(tmp0, rm=half, sleep=sleeps.append) == 2.0 and not os.path.exists(tmp0), len(passes))

    def _raises(fn):
        try:
            fn()
        except RuntimeError:
            return True
        return False

    tmp = tempfile.mkdtemp(prefix="hs_setup_selftest_")
    try:
        copy, kit, run = (os.path.join(tmp, n) for n in ("game_selftest", "kit_selftest", "run"))
        for d in (os.path.join(copy, "hodmods"), os.path.join(copy, "logs"), os.path.join(kit, "tools"), run):
            os.makedirs(d)
        open(os.path.join(copy, "hodmods", "hodproxy.log"), "w").write("proxy line\n")
        open(os.path.join(copy, "hodmods", "mods.json"), "w").write("{}")
        for i in range(LOG_KEEP + 2):
            p = os.path.join(copy, "logs", "game_%02d.txt" % i)
            open(p, "w").write("game %d\n" % i)
            os.utime(p, (1000 + i, 1000 + i))
        ro = os.path.join(copy, "readonly.bin")
        open(ro, "w").write("x")
        os.chmod(ro, stat.S_IREAD)
        su = Setup.__new__(Setup)
        lines = []
        su.copy, su.kit, su.run, su.src, su.made, su.log = copy, kit, run, os.path.join(tmp, "game"), True, lines.append
        su.remove()
        kept = sorted(os.listdir(os.path.join(run, "logs")))
        ok("remove: the proxy log and the game's newest logs are kept in the run folder first",
           "hodmods_hodproxy.log" in kept and "logs_game_%02d.txt" % (LOG_KEEP + 1) in kept and
           "logs_game_00.txt" not in kept and "hodmods_mods.json" not in kept and len(kept) == LOG_KEEP + 1, kept)
        ok("remove: the kept proxy log holds the copy's lines",
           open(os.path.join(run, "logs", "hodmods_hodproxy.log")).read() == "proxy line\n")
        ok("remove: copy (a read-only file in it too) and kit are gone", not os.path.exists(copy) and
           not os.path.exists(kit), lines)
        su.made = False
        su.remove()
        ok("remove: a copy this run did not make is left alone", "left alone" in lines[-1], lines[-1])

        # T-sense-fixed-copy-path: every launch uses the same copy and kit paths (one firewall prompt per exe path)
        old_cfg = dict(CFG)
        try:
            fixed = os.path.join(tmp, "fixed")
            CFG["copy_dir"] = fixed
            paths = set()
            for name in ("game_a", "game_b", "game_hs_x"):
                s1 = Setup({"copy": name}, os.path.join(tmp, "run_" + name), lambda *_: None)
                paths.add((s1.copy, s1.kit))
            ok("fixed copy path: different setup.copy names give the same copy and kit paths",
               paths == {(os.path.join(os.path.abspath(fixed), "game"), os.path.join(os.path.abspath(fixed), "kit"))}, paths)
            ok("fixed copy path: the copy folder is never a source install name under games_dir",
               not is_source_path(s1.copy) and is_source_path(os.path.join(games_dir(), "game")))
            ok("fixed copy path: plan() names the fixed folder",
               any(os.path.join(fixed, "game") in x for x in plan({"copy": "game_a"})))
            # a leftover from a launch that was never cleaned up is removed and remade at the same path
            os.makedirs(os.path.join(s1.copy, "hodmods"))
            os.makedirs(os.path.join(s1.kit, "tools"))
            open(os.path.join(s1.copy, "old.txt"), "w").write("x")
            ok("ownership marker: a folder without the marker is refused and kept",
               _raises(s1.clear_leftover) and os.path.isfile(os.path.join(s1.copy, "old.txt")))
            open(os.path.join(s1.copy, "OpenHoD.exe"), "w").write("x")
            open(os.path.join(s1.kit, "paths.json"), "w").write("{}")
            ok("ownership marker: an unmarked install-shaped copy_dir/game (exe + hodmods) is refused and kept",
               _raises(s1.clear_leftover) and os.path.isfile(os.path.join(s1.copy, "OpenHoD.exe")))
            for d in (s1.copy, s1.kit):
                open(os.path.join(d, MARKER), "w").write("x")
            lines.clear()
            global _pids_of
            real = _pids_of
            try:
                _pids_of = lambda exe: [4242]
                try:
                    s1.clear_leftover()
                    refused = False
                except RuntimeError:
                    refused = True
                ok("fixed copy path: a leftover with a game running from it is refused and untouched",
                   refused and os.path.isfile(os.path.join(s1.copy, "old.txt")))
                _pids_of = lambda exe: []
                s1.log = lines.append
                s1.clear_leftover()
            finally:
                _pids_of = real
            ok("fixed copy path: a finished launch's leftover copy and kit are removed before the next make",
               not os.path.exists(s1.copy) and not os.path.exists(s1.kit) and len(lines) == 2, lines)
            s1.clear_leftover()
            ok("fixed copy path: nothing there is fine", True)
            os.makedirs(os.path.join(s1.copy, "hodmods"))
            open(os.path.join(s1.copy, "OpenHoD.exe"), "w").write("x")
            os.makedirs(os.path.join(s1.kit, "tools"))
            open(os.path.join(s1.kit, "paths.json"), "w").write("{}")
            _pids_of = lambda exe: []
            try:
                refused = _raises(s1.clear_leftover)
            finally:
                _pids_of = real
            ok("ownership marker: a marker-less copy (exe + hodmods) and kit (paths.json + tools) are refused and kept",
               refused and os.path.isfile(os.path.join(s1.copy, "OpenHoD.exe"))
               and os.path.isfile(os.path.join(s1.kit, "paths.json")))
        finally:
            CFG.clear()
            CFG.update(old_cfg)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    _selftest_early_mods(ok)
    print("hs_setup selftest: all ok")


def _selftest_early_mods(ok):
    """B-sense-early-mods-not-applied: the Session filter, the attach watch and the early-mod verdict, with the real
    hodmod.Session on a fake game process (no game)."""
    tools = os.path.dirname(HERE)
    if tools not in sys.path:
        sys.path.insert(0, tools)
    from hodlib import hodmod
    size, stock = b"\x00\x00\x00\x04", b"\x00\x00\x00\x01"   # (raw bytes, as the loader compares them)
    heap, heap_base = 0x8291E35C, 0x8291E358

    def plan(**kw):
        p = {"early": [], "early_lib": [], "modules": {}, "files": [], "features": []}
        p.update(kw)
        return p
    early = plan(early=[("sound-heap/size", 0x100, stock, size, "sound-heap")],
                 early_late=[("sound-heap", {"guest": heap, "size": 4, "what": "its sound memory",
                                             "equals": (size, stock), "then_nonzero": heap_base, "fail": "no memory"})])
    act = [{"id": "sound-heap", "check": {"plan": early}},
           {"id": "yoko-dive-kick", "check": {"plan": plan(modules={"m": []})}},
           {"id": "files-only", "check": {"plan": plan(files=["x"])}}]
    old = [m for m in act if m["check"]["plan"].get("modules") or m["check"]["plan"].get("early_lib")]
    ok("session filter: the old filter dropped the early-only mod (the bug)", "sound-heap" not in [m["id"] for m in old])
    ok("session filter: every game mod gets the Session, as the Mod Loader's Play (early-only sound-heap too)",
       [m["id"] for m in session_mods(act)] == ["sound-heap", "yoko-dive-kick", "files-only"])

    class FakeMl:   # (each look: what failed, and which of it is only a build still running)
        def __init__(self, *looks):
            self.looks, self._PKG_BUILDING = list(looks), []

        def hodmod_packages_sync(self, cfg, failed):
            bad, building = self.looks.pop(0)
            failed += bad
            self._PKG_BUILDING[:] = building
            return list(bad)
    ml = FakeMl((["b"], ["b"]), (["b"], ["b"]), ([], []))
    ok("packages: a build is waited for", wait_packages(ml, {}, every=0) ==
       (["b", "after 0 s:", "all built and in place"], []) and not ml.looks)
    ok("packages: a build that fails is said", wait_packages(FakeMl((["b"], ["b"]), (["no compiler"], [])), {}, every=0) ==
       (["b", "after 0 s:", "no compiler"], ["no compiler"]))
    ok("packages: a failure beside a build ends the wait", wait_packages(FakeMl((["b", "x"], ["b"])), {}, every=0)[1] == ["b", "x"])
    ok("packages: a build that never ends is a failure", wait_packages(FakeMl((["b"], ["b"])), {}, most=0)[1] == ["b"])

    class FakeProc:   # (the exe at 0x140000000; guest memory empty until the "boot code" sets it)
        def __init__(self):
            self.code, self.mem = {0x140000100: stock}, {}

        def exe_base(self):
            return 0x140000000

        def read(self, a, n):
            return self.code.get(a)

        def write(self, a, v, code=False):
            self.code[a] = v

        def guest(self, a, n):
            return self.mem.get(a)

        def alive(self):
            return True

    def session(proc):
        s = hodmod.Session(proc, [(act[0]["id"], early)])
        s.apply_early()
        return s
    p = FakeProc()
    s = session(p)
    ok("early mod: the Session writes the chosen value into the exe's code", p.code[0x140000100] == size, p.code)
    lines, bad, pending = early_verdict(act, s.status(), p)
    ok("verdict: before the boot code sets the heap the mod is pending, not in effect",
       not bad and pending and "not set yet" in pending[0], pending)
    p.mem.update({heap: size, heap_base: b"\x10\x00\x00\x00"})
    lines, bad, pending = early_verdict(act, s.status(), p)
    ok("verdict: guest 0x8291E35C holds the chosen size and the base is set -> in effect",
       not bad and not pending and "0x8291E35C = 00000004" in lines[0], lines)
    p.mem[heap] = stock
    lines, bad, pending = early_verdict(act, s.status(), p)
    ok("verdict: the game's own size there -> bad, the writes came too late", bad and "too late" in bad[0], bad)
    p.mem[heap], p.mem[heap_base] = size, b"\x00" * 4
    lines, bad, pending = early_verdict(act, s.status(), p)
    ok("verdict: the size set but no heap base (allocation failed) stays pending, which fails the start at the wait",
       pending and "no memory" in pending[0], pending)
    s.stop.set()
    p2 = FakeProc()
    p2.mem[heap] = stock   # (attached after the boot code ran)
    s2 = session(p2)
    lines, bad, pending = early_verdict(act, s2.status(), p2)
    ok("verdict: a session attached too late (state failed) is bad", bad and "failed" in bad[0] and
       p2.code[0x140000100] == stock, bad)
    lines, bad, pending = early_verdict(act, {"sound-heap": {"state": "waiting", "msg": "waiting", "applied": 0}}, None)
    ok("verdict: a session that never attached is pending", pending and not bad, pending)
    ok("verdict: mods without early writes are not judged", len(lines) == 1)
    s2.stop.set()

    made, attached, logs, pids = [], [], [], []

    class Stub:
        def __init__(self):
            self.stop = threading.Event()
    w = ModAttach(lambda: made.append(Stub()) or made[-1], lambda sess, pid: attached.append(pid), lambda: list(pids),
                  logs.append, every=60)
    pids.append(11)
    w.look()
    pids[:] = [11, 12]   # (a retried start: the first game is still listed until it is stopped)
    got = w.finish(12)
    time.sleep(0.1)
    ok("attach watch: each new game process gets a session of its own, attached at once",
       len(made) == 2 and sorted(attached) == [11, 12], "%d sessions, attached %s" % (len(made), attached))
    ok("attach watch: finish keeps the running game's session and stops the other",
       got is made[1] and made[0].stop.is_set() and not made[1].stop.is_set())
    w2 = ModAttach(Stub, lambda sess, pid: None, lambda: [], logs.append, every=60)
    try:
        w2.finish(13)
        raised = False
    except RuntimeError:
        raised = True
    ok("attach watch: a game the watch never saw is an error", raised)

    import tempfile
    # setup data none: the exe, its DLLs (never dxgi.dll) and the toml only; nothing else of a game folder
    with tempfile.TemporaryDirectory() as td:
        src, cp = os.path.join(td, "src"), os.path.join(td, "copy")
        os.makedirs(os.path.join(src, "assets"))
        os.makedirs(os.path.join(src, "dlc"))
        for n in ("OpenHoD.exe", "SDL3.dll", "dxgi.dll", "OpenHoD.toml", "openhod.json", "savedata.dat"):
            open(os.path.join(src, n), "w").write("[harmony]\nsave_location = \"documents\"\n" if n.endswith(".toml") else n)
        nd = Setup({"copy": "game_nodata", "data": "none", "env": {"HOD_TEST_KEYS": "1"}}, os.path.join(td, "run"),
                   lambda *_: None)
        nd.copy, nd.src, nd.default_kit = cp, src, os.path.join(td, "kit")
        nd.make()
        ok("no data: the copy holds only the exe, its DLLs (not dxgi.dll), the toml and the marker",
           sorted(os.listdir(cp)) == sorted([MARKER, "SDL3.dll", "OpenHoD.exe", "OpenHoD.toml"]),
           str(sorted(os.listdir(cp))))
        tm = open(os.path.join(cp, "OpenHoD.toml")).read()
        ok("no data: the copy's toml saves into the install folder and pre-compiles no shaders",
           'save_location = "install"' in tm and "precompile_shaders = false" in tm and "documents" not in tm, tm)
        nd.remove()
        ok("no data: remove takes the copy and nothing else", not os.path.exists(cp) and os.path.isdir(src))
        ok("no data: no kit folder, no proxy, and level/mods/pads do nothing",
           not os.path.exists(nd.default_kit) and nd.proxy is None and nd.level() is None and nd.mods() is None and
           nd.pads() is None)
        pl = globals()["plan"]({"copy": "game_nodata", "data": "none"})
        ok("no data: the plan is one line that says so, with no kit, level, mod or start steps",
           len(pl) == 1 and "NO GAME DATA" in pl[0], str(pl))
        try:
            Setup({"copy": "game_nodata", "data": "all"}, os.path.join(td, "run2"), lambda *_: None)
            bad = False
        except ValueError:
            bad = True
        ok("no data: an unknown setup.data is refused", bad)
        # start.exe_alone: the exe alone with its data; a launcher's env vars never reach it
        dr = Setup({"copy": "game_alone", "start": {"exe_alone": True},
                    "env": {"HOD_TEST_KEYS": "1", "HOD_POWER_THROTTLE": "default"}},
                   os.path.join(td, "run3"), lambda *_: None)
        dr.copy, dr.src, dr.default_kit = cp, src, os.path.join(td, "kit3")
        os.makedirs(cp, exist_ok=True)
        open(os.path.join(cp, "OpenHoD.exe"), "w").close()
        seen = {}
        real_popen, real_pids, real_env = subprocess.Popen, globals()["_pids_of"], dict(os.environ)
        os.environ["HOD_LAUNCHER"], os.environ["HOD_LAUNCH_ID"] = "x", "y"
        box = []
        globals()["_pids_of"] = lambda exe, by_start=False: [4242] if box else []
        subprocess.Popen = lambda cmd, **kw: box.append(1) or seen.update(kw, cmd=cmd) or type("P", (), {"pid": 4242})()
        try:
            pid = dr._start()
        finally:
            subprocess.Popen, globals()["_pids_of"] = real_popen, real_pids
            os.environ.clear()
            os.environ.update(real_env)
        ok("start.exe_alone: the exe alone, its env keeps the setup's keys and has no launcher variables",
           pid == 4242 and seen["cmd"] == [os.path.join(cp, "OpenHoD.exe")] and
           seen["env"].get("HOD_TEST_KEYS") == "1" and "HOD_LAUNCHER" not in seen["env"] and
           "HOD_LAUNCH_ID" not in seen["env"], str(seen.get("cmd")))
        try:
            Setup({"copy": "game_alone", "start": {"exe_alone": True, "direct": True}}, os.path.join(td, "run4"),
                  lambda *_: None)
            clash = False
        except ValueError:
            clash = True
        ok("start.exe_alone: refused together with start.direct", clash)
        ok("start.exe_alone: the plan says so",
           "EXE ALONE" in globals()["plan"]({"copy": "game_alone", "start": {"exe_alone": True}})[-1])
    # run --direct-play: a fast start's character index becomes the direct play's id; the log lines it waits for
    ok("direct play: character index 3 (Julius) -> --play.character=4",
       direct_play_args({"number": 40, "character": 3}) == ["--play.chapter=40", "--play.character=4"])
    ok("direct play: character_id wins over character",
       direct_play_args({"number": 40, "character": 3, "character_id": 12})[1] == "--play.character=12")
    ok("direct play: the plan names auto", "when the copy's build has it" in globals()["plan"](
        {"copy": "game_x", "proxy": "none", "start": {"fast": True, "number": 40, "direct": "auto"}})[-1])
    m = Setup.DIRECT_RE.search("x\n[i] openhod: play: request 1 started: chapter 40\n")
    ok("direct play: the start line", bool(m) and m.group(1) == "started")
    m = Setup.DIRECT_RE.search("openhod: play: request 1 refused: chapter 98 is not in the stage list (the main menu opens)")
    ok("direct play: a refusal", bool(m) and m.group(1) == "refused")
    m = Setup.DIRECT_RE.search("openhod: play: launch request for chapter 40 refused: direct play needs a title update 2")
    ok("direct play: a build refusal", bool(m) and m.group(2) == "refused")
    m = Setup.DIRECT_RE.search("openhod: play: launch request refused: no such chapter")
    ok("direct play: a request refusal", bool(m) and m.group(2) == "refused")
    ok("direct play: a step line is not the start",
       not Setup.DIRECT_RE.search("openhod: play: request 1: main menu, Single Player"))
