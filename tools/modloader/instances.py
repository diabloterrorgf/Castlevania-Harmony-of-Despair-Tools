"""Several instances of the game on one PC (LOCAL_COOP.md section 5.6): Play is instance 1; "Start Instance 2-6" starts
the same game program again, each with its own settings file, saves, logs, pad and sound output, joined through an
online room (the older PC build's room server). The HoD proxy does the per-instance parts inside the game (variables below;
tools/hodproxy/gameport.h, padmap.h, audiodev.h, instance.h); this module prepares the folders and the start.

Per instance n (2-6), in loader_data/instances/<n>/:
  OpenHoD.toml   the player's file (next to the exe) with this instance's values: its own online name (its own
                       online XUID), lobby port, online on, windowed, log file, and xinput when pads are per instance;
                       its search finds rooms only through the room server (netplay_remote_port, SEARCH_PORTS).
                       The proxy reads and writes it in place of the exe folder's one (HOD_INSTANCE_DIR).
  user/                its --user_data_root: 0000000000000000 (the DLC, the installed chapters: one for all) is a
                       junction to the player's content folder; the profile saves and their mod saves (user/hodmods)
                       are its own: copied once from the player's at its first start (the same unlocks), remapped to
                       each start's item numbers as Play's are, replaced on request (Settings > Instances, Copy:
                       copy_saves; the old ones go to old-saves/<stamp>).
  features/            its own copy of the start's game mod data (HOD_FEATURE_DATA), written at each start: stores.txt's
                       root is its user folder (its mod saves are kept there), roster.txt points through it; with a kit's
                       packages.txt, kinds/stage_fp.txt is made from its own packages (own_stage_fp).
  OpenHoD.log, hodproxy.log   its logs.
Variables: HOD_INSTANCE=n (window title "... - Instance n"), HOD_INSTANCE_DIR, HOD_GAME_PORT=0 (the game socket on
any free port: instance 1 holds 49000), HOD_PAD (own pads on), HOD_AUDIO_DEVICE (a device chosen for n).
Own pads: XInput has 4 pads. Instances 1-3 each read their own (HOD_PAD=n, also in the background); instances 4-6
share pad 4, each reading it only while its window is in front (HOD_PAD=4f). All on the xinput backend. (The SDL
backend can't be steered: the game's window is not an SDL window, so SDL hands every pad to every copy.)
Instance 1 is the player's own Play: unchanged, but for HOD_AUDIO_DEVICE (a device chosen for 1) and, with own pads
on, HOD_PAD=1 and --input_backend=xinput (when the player's file doesn't set input_backend itself).
Settings (loader_data/instances.json): {"devices": {"1": "<endpoint id>", ...}, "own_pads": false}."""
import json
import os
import re
import shutil
import subprocess

MAX = 6                 # (an online room holds 6 players)
TITLE_ID = "58410A7A"
SHARED = "0000000000000000"   # (the content folder's "all profiles" folder: DLC and installed chapters)
LOBBY_BASE = 47661      # (instance n's netplay_port: 47661 + n, so 47663-47667: not 47658 (instance 1), not the
#                         room server's 47660, outside the game socket's 48001-49023 (gameport.h))
SEARCH_PORTS = (47662, 47668, 47669)   # (instances 2-6's netplay_remote_port: the first that isn't the player's
#                         netplay_port; no lobby listens there, so their LAN search misses every copy on this PC and
#                         rooms are found only through the room server. On one PC the LAN answer came first and mixed
#                         LAN and virtual addresses: members dropped 3 of 13 joins, against 0 of 10 this way
#                         (game-test-results.md 2026-12-05 slot 29d). Instance 1 keeps the player's own value.)
RENDER_KEY = r"SOFTWARE\Microsoft\Windows\CurrentVersion\MMDevices\Audio\Render"
PK_DESC = "{a45c254e-df1c-4efd-8020-67d146a850e0},2"     # (PKEY_Device_DeviceDesc: "Speakers")
PK_ADAPTER = "{b3f8fa53-0004-438e-9003-51a46e139bfc},6"  # (PKEY_DeviceInterface_FriendlyName: "Realtek(R) Audio")
ENDPOINT_KEY = r"SYSTEM\CurrentControlSet\Enum\SWD\MMDEVAPI"   # (<device id>: "FriendlyName", the whole name Windows shows)
ID_RE = re.compile(r"^\{0\.0\.0\.00000000\}\.\{[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\}\Z")
OWN_PAD_MAX = 3         # (XInput has 4 pads: 1-3 each their own; 4-6 share pad 4, each only while in front)
NAME_MAX = 15           # (netplay_name: at most 15 characters)


class InstanceError(Exception):
    pass


# ---------------------------------------------------------------- the settings
def settings(load):
    """load: the Mod Loader's _load. -> {"devices": {"1".."6": id or ""}, "own_pads": bool}."""
    s = load("instances.json", {}) or {}
    dev = s.get("devices") if isinstance(s.get("devices"), dict) else {}
    return {"devices": {str(n): dev.get(str(n)) if ID_RE.match(str(dev.get(str(n)) or "")) else ""
                        for n in range(1, MAX + 1)},
            "own_pads": bool(s.get("own_pads"))}


def save_settings(store, req):
    dev = req.get("devices") or {}
    out = {"devices": {}, "own_pads": bool(req.get("own_pads"))}
    for n in range(1, MAX + 1):
        v = str(dev.get(str(n)) or "")
        if v and not ID_RE.match(v):
            raise InstanceError("instance %d: not an output device id: %s" % (n, v))
        out["devices"][str(n)] = v
    store("instances.json", out)
    return out


# ---------------------------------------------------------------- output devices (no COM: the registry's list)
def unlike(devices):
    """The devices with names no two share, as the game names them (OpenHoD's SDK, output_switch.cpp): "TV", "TV (2)", in
    the order of their ids; -> by name."""
    used, out = set(), []
    for d in sorted(devices, key=lambda d: d["id"].lower()):
        name, n = d["name"], 2
        while name in used:
            name, n = "%s (%d)" % (d["name"], n), n + 1
        used.add(name)
        out.append(dict(d, name=name))
    return sorted(out, key=lambda d: d["name"].lower())


def output_devices(run=subprocess.run):
    """What the game's Sound Settings offer: [{"id", "name"}]. Windows: audio_devices(). Linux: the sound server's outputs
    by name, which is their id too (SDL lists them by the same text); [] when it can't be asked."""
    if os.name == "nt":
        return audio_devices()
    try:
        r = run(["pactl", "--format=json", "list", "sinks"], capture_output=True, timeout=5,
                env=dict(os.environ, LC_ALL="C.UTF-8"))
        sinks = json.loads(r.stdout.decode("utf-8", "replace")) if r.returncode == 0 else []
        names = [str(s["description"]) for s in sorted(sinks, key=lambda s: s.get("index", 0)) if s.get("description")]
    except (OSError, ValueError, TypeError, AttributeError, subprocess.SubprocessError):
        return []
    out = []
    for name in names:
        n, text = 2, name
        while any(d["id"] == text for d in out):
            text, n = "%s (%d)" % (name, n), n + 1
        out.append({"id": text, "name": text})
    return sorted(out, key=lambda d: d["name"].lower())


def device_name(dev_id, reg=None):
    """The name of an output device by its id, also of one that is not connected; "" when this PC never had it."""
    if os.name != "nt" and reg is None:
        return dev_id
    return next((d["name"] for d in audio_devices(reg, active=False) if d["id"] == dev_id.lower()), "")


def audio_devices(reg=None, active=True):
    """The PC's active output devices: [{"id", "name"}], by name. reg: a stand-in for winreg (tests). active=False: every
    device the PC knows."""
    if reg is None:
        if os.name != "nt":
            return []   # (no registry: the game uses the system's own default device)
        import winreg as reg
    out = []
    try:
        root = reg.OpenKey(reg.HKEY_LOCAL_MACHINE, RENDER_KEY, 0, reg.KEY_READ | getattr(reg, "KEY_WOW64_64KEY", 0))
    except OSError:
        return out
    with root:
        i = 0
        while True:
            try:
                guid = reg.EnumKey(root, i)
            except OSError:
                break
            i += 1
            try:
                with reg.OpenKey(root, guid) as k:
                    state = reg.QueryValueEx(k, "DeviceState")[0]
                    if active and state != 1:   # (DEVICE_STATE_ACTIVE only)
                        continue
                    with reg.OpenKey(k, "Properties") as p:
                        desc = _value(reg, p, PK_DESC)
                        adapter = _value(reg, p, PK_ADAPTER)
            except OSError:
                continue
            dev_id = "{0.0.0.00000000}." + guid.lower()
            if not ID_RE.match(dev_id):
                continue
            if adapter:
                adapter = _adapter_number(reg, dev_id, adapter) + adapter
            name = " ".join(x for x in (desc, "(%s)" % adapter if adapter else "") if x) or dev_id
            out.append({"id": dev_id, "name": name})
    return unlike(out)


def _adapter_number(reg, dev_id, adapter):
    """"2- " when Windows (and so the game) shows the device as "Speakers (2- USB Audio)": the number it gives a second
    adapter of one kind stands only in the device's full name. "" without one. Only the number is taken from there:
    the rest of that name may be older than the "Properties" values when the player has renamed the device."""
    try:
        with reg.OpenKey(reg.HKEY_LOCAL_MACHINE, ENDPOINT_KEY + "\\" + dev_id, 0, reg.KEY_READ) as k:
            m = re.search(r"\((\d+- )%s\)\Z" % re.escape(adapter), _value(reg, k, "FriendlyName"))
    except OSError:
        return ""
    return m.group(1) if m else ""


def _value(reg, key, name):
    try:
        v = reg.QueryValueEx(key, name)[0]
        return v if isinstance(v, str) else ""
    except OSError:
        return ""


# ---------------------------------------------------------------- the settings file
def toml_values(text):
    """The flat "key = value" lines of a settings file -> {key: raw value text} (comments and tables skipped)."""
    out = {}
    for ln in text.splitlines():
        s = ln.strip()
        if not s or s.startswith("#") or s.startswith("["):
            continue
        m = re.match(r"([A-Za-z0-9_]+)\s*=\s*(.*)$", s)
        if m:
            out[m.group(1)] = m.group(2).strip()
    return out


def _unquote(raw):
    raw = (raw or "").split("#")[0].strip() if not (raw or "").startswith(('"', "'")) else raw
    if raw.startswith('"'):
        end = raw.find('"', 1)
        return raw[1:end] if end > 0 else raw[1:]
    if raw.startswith("'"):   # (TOML's other quotes)
        return raw[1:].split("'")[0]
    return raw


def _quote(s):
    return '"%s"' % s.replace("\\", "\\\\").replace('"', '\\"')


def instance_name(base, n):
    """Instance n's online name: the player's name (or "Player") with " <n>", at most 15 characters."""
    base = (base or "").strip() or "Player"
    tail = " %d" % n
    return base[:NAME_MAX - len(tail)].rstrip() + tail


def search_port(main_port_raw):
    """Instances 2-6's netplay_remote_port: the first of SEARCH_PORTS that isn't the player's netplay_port."""
    main = _unquote(main_port_raw or "").strip()
    return next(p for p in SEARCH_PORTS if str(p) != main)


def fork_instance_toml(main_text, n, own_pads):
    """Instance n's settings file on our fork (ReXGlue v0.14, OPENHOD_LAUNCHER_SPEC.md 3.1, 3.2): the player's file with
    this instance's values under the v0.14 names: windowed, and pads read through xinput when pads are per instance.
    Its user and log folders go on the command line (start_cmd), its pad number in HOD_PAD. The v0.8 netplay_* values the
    old lobby needed are not written: that table is compiled out of the fork (its online play comes with F7)."""
    from . import gamesettings
    lines = main_text.splitlines()
    for key, raw in (("ui.fullscreen", "false"), ("hid.drivers", '"xinput"') if own_pads else ("hid.drivers", None)):
        gamesettings._set_line(lines, key, raw, gamesettings.V08_NAMES.get(key))
    lines = gamesettings._tidy(lines)
    data = gamesettings._parse(lines)
    if gamesettings._lookup(data, "ui.fullscreen") is not False:
        raise InstanceError("the game's settings file is laid out in a way instance %d can't be written from" % n)
    return "\n".join(["# Instance %d (the Mod Loader writes this file before each start of the instance)" % n] + lines) + "\n"


def instance_toml(main_text, n, folder, own_pads):
    """Instance n's settings file: the player's file with this instance's values (each key's line replaced, or
    added before the file's first [table])."""
    vals = toml_values(main_text)
    want = {
        "netplay_enabled": "true",
        "netplay_name": _quote(instance_name(_unquote(vals.get("netplay_name", "")), n)),
        "netplay_port": str(LOBBY_BASE + n),
        "netplay_remote_port": str(search_port(vals.get("netplay_port"))),
        "fullscreen": "false",
        "log_file": _quote(game_log(folder)),
    }
    if own_pads:   # (XInput reads the pad also in the background; HOD_PAD picks which: start_env)
        want["input_backend"] = '"xinput"'
    lines = main_text.splitlines()
    top = next((i for i, ln in enumerate(lines) if ln.lstrip().startswith("[")), len(lines))   # (keys are top-level)
    done = set()
    for i, ln in enumerate(lines[:top]):
        m = re.match(r"\s*([A-Za-z0-9_]+)\s*=", ln)
        if m and m.group(1) in want:
            lines[i] = "%s = %s" % (m.group(1), want[m.group(1)])
            done.add(m.group(1))
    add = ["# Instance %d (the Mod Loader writes this file before each start of the instance)" % n]
    add += ["%s = %s" % (k, v) for k, v in want.items() if k not in done]
    lines[top:top] = add
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- the instance's folder
def _is_junction(p):
    if os.name != "nt":
        return os.path.islink(p)
    return os.path.lexists(p) and (os.path.islink(p) or getattr(os.path, "isjunction", lambda _: False)(p)
                                   or os.path.realpath(p) != os.path.abspath(p))


def _unlink(link):
    (os.rmdir if os.name == "nt" else os.unlink)(link)   # (a junction, or a symbolic link)


def _fork(exe):
    """Our fork (hodfork.json beside the exe) on ReXGlue v0.14: scoped settings names. A fork build still on v0.8 (the
    F2/F3 builds) is started like an older build, with --user_data_root (gamepaths._is_fork)."""
    from hodlib import gamepaths
    return gamepaths._is_fork(exe)


PACKAGES = "packages.txt"   # (in the instance's folder: a Game-sense kit's other set of packages for instance n)
OWN_CONTENT = "content"     # (<folder>/content: that set, made again at each start)


def package_rows(folder):
    """The kit's changes to instance n's installed packages, from <folder>/packages.txt: `- <package folder>` leaves one
    of the player's out, `+ <absolute folder>` adds one only this instance has (its folder name is the package's, its
    header is <absolute folder>.header beside it). -> (left out, added), ([], []) without the file. InstanceError for a
    line that is neither, a folder without its header, or two added packages of one name."""
    path = os.path.join(folder, PACKAGES)
    if not os.path.isfile(path):
        return [], []
    with open(path, encoding="utf-8-sig") as f:
        lines = [ln.strip() for ln in f.read().splitlines() if ln.strip()]
    out, add = [], []
    for ln in lines:
        sign, _, what = ln.partition(" ")
        what = what.strip()
        if sign == "-" and what not in ("", ".", "..") and not re.search(r'[\\/:]', what):
            out.append(what)
        elif sign == "+" and os.path.isabs(what) and os.path.isdir(what):
            what = os.path.abspath(what)
            if not os.path.isfile(what + ".header"):
                raise InstanceError("%s: the package has no header file %s.header" % (path, what))
            if os.path.basename(what).lower() in {os.path.basename(x).lower() for x in add}:
                raise InstanceError("%s: two added packages are named %s" % (path, os.path.basename(what)))
            add.append(what)
        else:
            raise InstanceError("%s: a bad line %r (want - <package folder> or + <absolute folder that is there>)"
                                % (path, ln))
    return out, add


def _link_tree(src, dst, skip=lambda rel: False, rel=""):
    """src's files into dst as hard links (copies on another drive); skip(rel) leaves a file or folder out."""
    os.makedirs(dst, exist_ok=True)
    for e in os.scandir(src):
        r = rel + "/" + e.name if rel else e.name
        if skip(r):
            continue
        if e.is_dir():
            _link_tree(e.path, os.path.join(dst, e.name), skip, r)
        else:
            try:
                os.link(e.path, os.path.join(dst, e.name))
            except OSError:
                shutil.copy2(e.path, os.path.join(dst, e.name))


def _own_content(folder, shared):
    """The folder instance n's content junction goes to: the player's (shared), or, when a Game-sense kit wrote
    packages.txt, <folder>/content with the same files but other packages, as a second PC with other mods would have
    (so its game numbers characters by itself). A package in `-` that isn't installed, or in `+` that is, is an
    error: the kit would test nothing."""
    own = os.path.join(folder, OWN_CONTENT)
    old = own + ".old"
    if os.path.lexists(old):
        shutil.rmtree(old)
    if os.path.lexists(own):
        try:
            os.rename(own, old)   # (Windows refuses while a game has a file in it open: nothing is deleted then)
        except OSError as e:
            raise InstanceError("%s is in use, close that game first (%s)" % (own, e))
        shutil.rmtree(old)   # (hard links: the player's files stay)
    out, add = package_rows(folder)
    if not out and not add:
        return shared
    pkgs = "%s/00000002" % TITLE_ID
    at = os.path.join(shared, TITLE_ID, "00000002")
    have = {x.lower() for x in (os.listdir(at) if os.path.isdir(at) else ())}
    gone = {x.lower() for x in out}
    wrong = sorted(gone - have) + sorted(os.path.basename(x) for x in add if os.path.basename(x).lower() in have - gone)
    if wrong:
        raise InstanceError("%s: not installed (-) or installed already (+): %s"
                            % (os.path.join(folder, PACKAGES), ", ".join(wrong)))
    skip = {("%s/%s" % (pkgs, x)).lower() for x in gone} | \
        {("%s/headers/00000002/%s.header" % (TITLE_ID, x)).lower() for x in gone}
    _link_tree(shared, own, lambda r: r.lower() in skip)
    for x in add:
        _link_tree(x, os.path.join(own, TITLE_ID, "00000002", os.path.basename(x)))
        heads = os.path.join(own, TITLE_ID, "Headers", "00000002")
        os.makedirs(heads, exist_ok=True)
        shutil.copy2(x + ".header", heads)
    return own


def prepare(data_dir, n, exe, content_root, own_pads):
    """loader_data/instances/<n>: its settings file and its user folder. -> the folder."""
    from hodlib import gamepaths
    if not 2 <= n <= MAX:
        raise InstanceError("instances are 2-%d (Play is instance 1)" % MAX)
    folder = os.path.join(data_dir, "instances", str(n))
    user = os.path.join(folder, "user")
    os.makedirs(user, exist_ok=True)
    main = gamepaths.game_config_path(exe)
    if not os.path.isfile(main):
        raise InstanceError("the game's settings file (%s) is not there: start the game once with Play first" % main)
    text = open(main, encoding="utf-8-sig", errors="replace").read()
    try:
        body = fork_instance_toml(text, n, own_pads) if _fork(exe) else instance_toml(text, n, folder, own_pads)
    except ValueError as e:   # (gamesettings.SettingsError: a file the game's TOML reader would refuse too)
        raise InstanceError(str(e)) from None
    with open(os.path.join(folder, os.path.basename(main)), "w", encoding="utf-8", newline="\n") as f:
        f.write(body)
    shared, link = os.path.join(content_root, SHARED), os.path.join(user, SHARED)
    if os.path.isdir(shared):
        shared = _own_content(folder, shared)
        if os.path.lexists(link) and not _is_junction(link):
            raise InstanceError("%s is a real folder, not the link to the DLC: remove it first" % link)
        if _is_junction(link) and os.path.normcase(os.path.realpath(link)) != os.path.normcase(os.path.realpath(shared)):
            _unlink(link)   # (the link only: the player's content folder moved)
        if not os.path.lexists(link):
            try:   # (not through cmd's mklink, which reads &, ^, % and more in a path as its own signs)
                if os.name == "nt":
                    import _winapi   # (Windows only, as junctions are)
                    _winapi.CreateJunction(os.path.abspath(shared), os.path.abspath(link))
                else:
                    os.symlink(os.path.abspath(shared), link, target_is_directory=True)
            except (OSError, ImportError) as e:
                raise InstanceError("the DLC link for instance %d could not be made: %s" % (n, e)) from None
    elif _is_junction(link):   # (this game has no DLC folder: never the one of the game chosen before)
        _unlink(link)
    # the profile saves and their mod saves: copied once from the player's (the same unlocks); later starts keep the
    # instance's own (copy_saves replaces them on the player's request)
    for xuid in profiles(content_root):
        if not os.path.exists(os.path.join(user, xuid)):
            _copy_profile(content_root, user, xuid)
    return folder


# ---------------------------------------------------------------- the instance's saves and mod saves
MOD_SAVES = "hodmods"                    # (<root>\hodmods: modstores.FOLDER, the mod saves next to the game saves)
SAVES_RE = re.compile(r"^[0-9a-f]{32}-SAVES\Z")
CHAPTERS_DIR = "_chapters"               # (<root>\\hodmods\\_chapters\\<XUID>: the records of chapters 33-99, HoD proxy)
PROFILES_DIR = "_profiles"               # (<root>\hodmods\_profiles\<XUID>: numbers.json, characters.json...)
CHARACTERS_DIR = "_characters"           # (<root>\hodmods\_characters\<XUID>: rows of characters whose mod isn't known)


def profiles(content_root):
    """The player's profile folders (16 hex, not the shared one) that hold the game's saves."""
    if not os.path.isdir(content_root):
        return []
    return sorted(n for n in os.listdir(content_root)
                  if n != SHARED and re.fullmatch(r"[0-9A-Fa-f]{16}", n)
                  and os.path.isdir(os.path.join(content_root, n, TITLE_ID)))


def _copy_profile(src_root, dst_root, xuid):
    """One profile from src_root to dst_root (neither has the other's files afterwards in common): its game saves
    (<xuid>\\58410A7A) and its mod saves (<root>\\hodmods\\<uuid32>-SAVES\\<xuid> with owner.json, and
    _profiles\\<xuid>: the save's numbering record, which the start's save remap reads; _chapters\\<xuid>; _characters\\<xuid>: rows of
    characters whose mod isn't known). Never the lock, the backups,
    set-aside or debug stores. A copy that fails is taken out again whole (a later start copies it afresh)."""
    from hodlib import saveio
    made = []
    try:
        made.append(os.path.join(dst_root, xuid))
        shutil.copytree(os.path.join(src_root, xuid, TITLE_ID), os.path.join(dst_root, xuid, TITLE_ID))
        sb, db = os.path.join(src_root, MOD_SAVES), os.path.join(dst_root, MOD_SAVES)
        if not os.path.isdir(sb):
            return
        for n in os.listdir(sb):   # (a mod save the destination has already, e.g. its game save folder removed by
            # hand, is kept as it is: never replaced, never removed here)
            s = os.path.join(sb, n)
            if SAVES_RE.match(n) and os.path.isdir(os.path.join(s, xuid)) and \
                    not os.path.exists(os.path.join(db, n, xuid)):
                made.append(os.path.join(db, n, xuid))
                shutil.copytree(os.path.join(s, xuid), made[-1])
                if os.path.isfile(os.path.join(s, "owner.json")):
                    own = os.path.join(db, n, "owner.json")   # (there already, and read-only, when the player's is)
                    try:
                        shutil.copy2(os.path.join(s, "owner.json"), own + ".tmp")
                        saveio.replace(own + ".tmp", own)
                    finally:
                        if os.path.exists(own + ".tmp"):
                            saveio.remove(own + ".tmp")
        for d in (PROFILES_DIR, CHAPTERS_DIR, CHARACTERS_DIR):   # (and the rows of characters whose mod isn't known)
            p = os.path.join(sb, d, xuid.upper())
            if os.path.isdir(p) and not os.path.exists(os.path.join(db, d, xuid.upper())):
                made.append(os.path.join(db, d, xuid.upper()))
                shutil.copytree(p, made[-1])
    except BaseException:
        for m in made:
            saveio.rmtree(m, ignore_errors=True)
        raise


def _profile_paths(root, xuid):
    """Everything of one profile under a root: its game saves folder and its mod save folders."""
    out = [os.path.join(root, xuid)] if os.path.isdir(os.path.join(root, xuid)) else []
    b = os.path.join(root, MOD_SAVES)
    if os.path.isdir(b):
        out += [os.path.join(b, n, xuid) for n in os.listdir(b)
                if SAVES_RE.match(n) and os.path.isdir(os.path.join(b, n, xuid))]
        for d in (PROFILES_DIR, CHAPTERS_DIR, CHARACTERS_DIR):
            if os.path.isdir(os.path.join(b, d, xuid.upper())):
                out.append(os.path.join(b, d, xuid.upper()))
    return out


def copy_saves(data_dir, n, content_root, stamp):
    """Settings > Instances' "Copy my saves": every profile of the player (game saves and mod saves) into instance n,
    replacing the instance's own; its old ones are moved first to loader_data\\instances\\<n>\\old-saves\\<stamp>\\
    (same layout). The caller checks that instance n's game is closed (its process, and the store.lock in the
    instance's user\\hodmods that its game's HoD proxy holds). -> {"profiles": [xuid], "backup": folder or ""}"""
    if not 2 <= n <= MAX:
        raise InstanceError("instances are 2-%d (Play is instance 1)" % MAX)
    xs = profiles(content_root)
    if not xs:
        raise InstanceError("there is no save to copy in %s: play once with Play first" % content_root)
    folder = os.path.join(data_dir, "instances", str(n))
    user = os.path.join(folder, "user")
    backup, k = os.path.join(folder, "old-saves", stamp), 1
    while os.path.exists(backup):   # (two copies in the same second: never into the earlier one's backup)
        k += 1
        backup = os.path.join(folder, "old-saves", "%s-%d" % (stamp, k))
    moved, done = [], []   # ([(instance path, its place in the backup)], profiles copied)
    try:
        for x in xs:
            for p in _profile_paths(user, x):
                dst = os.path.join(backup, os.path.relpath(p, user))
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                os.rename(p, dst)   # (whole or not at all: a file held open leaves the save where it is)
                moved.append((p, dst))
        os.makedirs(user, exist_ok=True)
        for x in xs:
            _copy_profile(content_root, user, x)   # (takes its own partial copy out when it fails)
            done.append(x)
    except BaseException as e:   # (the instance's own saves back as they were)
        from hodlib import saveio
        for x in done:
            for p in _profile_paths(user, x):
                saveio.rmtree(p, ignore_errors=True)
        left = []
        for p, dst in reversed(moved):
            try:
                if not os.path.exists(p):
                    os.makedirs(os.path.dirname(p), exist_ok=True)
                    shutil.move(dst, p)
                else:   # (a part of the copy that can't be deleted now stands there)
                    left.append(dst)
            except OSError:
                left.append(dst)
        if left and isinstance(e, OSError):   # (the copy's own error, and where the saves not put back are)
            raise OSError("%s; the instance's own saves not put back are in %s" % (e, backup)) from e
        raise
    return {"profiles": xs, "backup": backup if moved else ""}


# ---------------------------------------------------------------- the instance's game mod data
FEATURES_DIR = "features"                # (loader_data\instances\<n>\features: the start's HOD_FEATURE_DATA, its own copy)
FEATURE_VAR = "HOD_FEATURE_DATA"


def features_env(env, n, folder, content_root):
    """The instance's own copy of the start's game mod data folder (HOD_FEATURE_DATA), so its mod saves are its own:
    behaviour\\stores.txt's root (the folder whose hodmods\\ keeps the mod saves; the HoD proxy keeps them only when it
    is the game's own --user_data_root) becomes the instance's user folder, and roster.txt's paths are moved like the
    redirect table's (redirects_env): its content root through the instance's own user folder, its files into the
    copy. Its `rows` lines (Play's benched characters' progress) are left out: roster_rows() writes the instance's
    own after its save remap. -> env with HOD_FEATURE_DATA = the copy (env unchanged without one). Written again at
    each start."""
    src = env.get(FEATURE_VAR)
    if not src or not os.path.isdir(src):
        return env
    dst = os.path.join(folder, FEATURES_DIR)
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    user = os.path.join(folder, "user")
    st = os.path.join(dst, "behaviour", "stores.txt")
    if os.path.isfile(st):
        with open(st, encoding="utf-8") as f:
            lines = f.read().splitlines()
        for i, ln in enumerate(lines):
            if ln.startswith("root ") and os.path.normcase(os.path.abspath(ln[5:])) == \
                    os.path.normcase(os.path.abspath(content_root)):
                lines[i] = "root %s" % user
        _write_lf(st, lines)
    ro = os.path.join(dst, "roster.txt")
    if os.path.isfile(ro):
        with open(ro, encoding="utf-8") as f:
            lines = [ln for ln in f.read().splitlines() if not ln.startswith("rows ")]
        src_pre = os.path.normcase(os.path.abspath(src)).rstrip("\\/") + os.sep
        for i, ln in enumerate(lines):
            if ln.startswith("root content "):
                mine = _instance_content(ln[len("root content "):], folder, content_root)
                if mine:
                    lines[i] = "root content %s" % mine
            elif "\t" in ln:
                head, _, real = ln.rpartition("\t")
                if os.path.normcase(os.path.abspath(real)).startswith(src_pre):
                    lines[i] = "%s\t%s" % (head, os.path.join(dst, os.path.abspath(real)[len(src_pre):]))
        _write_lf(ro, lines)
    env = dict(env)
    env[FEATURE_VAR] = dst
    return env


def own_stage_fp(env, folder, packages, stagefp):
    """An OpenHoD start's kinds\\stage_fp.txt (online: each installed chapter's stage files), made from the instance's own
    packages when a kit gave it others (packages.txt): features_env copied Play's, so a copy with other stage files would
    claim the host's. packages(content_root) lists the packages under a content root (the Mod Loader's), stagefp is
    hodlib's module. Without packages.txt, or without a kinds folder (another game program), nothing changes."""
    if not any(package_rows(folder)):
        return
    kinds = os.path.join(env.get(FEATURE_VAR) or "", "kinds")
    if not env.get(FEATURE_VAR) or not os.path.isdir(kinds) or \
            os.path.normcase(os.path.abspath(env[FEATURE_VAR])) != os.path.normcase(os.path.abspath(os.path.join(folder, FEATURES_DIR))):
        return   # (never Play's own folder)
    text = stagefp.fork_text(stagefp.from_packages(packages(os.path.join(folder, "user"))))
    path = os.path.join(kinds, stagefp.FORK_FILE)
    if text:
        _write_lf(path, text.splitlines())
    elif os.path.isfile(path):
        os.remove(path)


MOD_MATCH = "mod_match_changes.txt"   # (Game-sense kits only, in loader_data\\instances\\<n>)


def own_mod_match(env, folder):
    """Kits only (the Mod Loader calls it with --test-api-access): the instance's kinds\\mod_match.txt (online: the game mods that
    must match) as a second PC with other mods or options would have it. features_env copied Play's; <folder>\\mod_match_changes.txt
    changes the copy: `- <mod UUID>` leaves a mod out, `+ <a line of mod_match.txt>` adds one or replaces the line of that UUID.
    Only the list differs: the mods themselves are still Play's. A bad line, or a mod to leave out that isn't listed, raises
    InstanceError."""
    from hodlib import modmatch
    path = os.path.join(folder, MOD_MATCH)
    feat = env.get(FEATURE_VAR)
    if not os.path.isfile(path):
        return
    kinds = os.path.join(feat or "", "kinds")
    if not feat or not os.path.isdir(kinds) or \
            os.path.normcase(os.path.abspath(feat)) != os.path.normcase(os.path.abspath(os.path.join(folder, FEATURES_DIR))):
        raise InstanceError("%s: this start has no list of game mods of its own to change" % path)   # (never Play's own folder)
    at = os.path.join(kinds, modmatch.FORK_FILE)
    rows = {}
    if os.path.isfile(at):
        with open(at, encoding="utf-8") as f:
            rows = {ln.split(" ")[0]: ln for ln in f.read().split("\n")[1:] if ln}
    with open(path, encoding="utf-8-sig") as f:
        lines = [ln for ln in f.read().splitlines() if ln.strip()]
    for ln in lines:
        what = ln[2:]
        if ln.startswith("- ") and what.strip().lower() in rows:
            del rows[what.strip().lower()]
        elif ln.startswith("+ ") and modmatch.read_text("%s\n%s\n" % (modmatch.HEADER, what)):
            rows[what.split(" ")[0]] = what
        else:
            raise InstanceError("%s: a bad line %r (want - <UUID of a listed mod> or + <a line of mod_match.txt>)" % (path, ln))
    if rows:
        _write_lf(at, [modmatch.HEADER] + [rows[u] for u in sorted(rows)])
    elif os.path.isfile(at):
        os.remove(at)


TEST_SCRIPTS_VAR = "HOD_TEST_INSTANCE_SCRIPTS"   # (Game-sense kits only, setup.env: "2=mod-b,mod-a")


def test_scripts_env(env, n):
    """Kits only (the Mod Loader calls it with --test-api-access): HOD_TEST_INSTANCE_SCRIPTS "n=id,id" gives instance n
    these script mods in this order, out of the ones of the last Play, as a second PC with other mods on would have.
    -> env (unchanged when it names another instance). A mod that isn't on raises InstanceError."""
    from hodlib import behaviourmod
    want, _, ids = (os.environ.get(TEST_SCRIPTS_VAR) or "").partition("=")
    if want.strip() != str(n):
        return env
    on = behaviourmod.listed(env.get(FEATURE_VAR) or "", env.get("HOD_BEHAVIOUR"))
    ids = [x.strip() for x in ids.split(",") if x.strip()]
    wrong = [x for x in ids if x not in on]
    if wrong:
        raise InstanceError("%s names script mods that aren't on: %s" % (TEST_SCRIPTS_VAR, ", ".join(wrong)))
    return dict(env, HOD_BEHAVIOUR=behaviourmod.list_value(env.get(FEATURE_VAR) or "", ids))


def roster_rows(folder, bench_rows):
    """The instance's own benched characters' rows into its roster.txt copy (features_env's), as Play's start writes
    its own (roster.write with the newest profile's): bench_rows is remap_saves' bench_out for the instance's saves.
    A benched character the instance has no rows for gets no line (never Play's progress). -> the path, or None
    without a roster this start."""
    ro = os.path.join(folder, FEATURES_DIR, "roster.txt")
    if not os.path.isfile(ro):
        return None
    from hodlib import roster
    with open(ro, encoding="utf-8") as f:
        lines = [ln for ln in f.read().splitlines() if not ln.startswith("rows ")]
    newest = max((bench_rows or {}).values(), key=lambda v: v["mtime"], default={"rows": {}})
    return roster.write(os.path.join(folder, FEATURES_DIR), lines, newest["rows"])


def _write_lf(path, lines):
    with open(path + ".tmp", "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    os.replace(path + ".tmp", path)


def _instance_content(root, folder, content_root):
    """A path under the player's shared content folder, as instance n's game names it (through its own user folder's
    junction), or None for a path outside it."""
    root = os.path.abspath(root)
    shared = os.path.abspath(os.path.join(content_root, SHARED))
    try:
        rel = os.path.relpath(root, shared)
    except ValueError:   # (another drive)
        return None
    if rel == os.pardir or rel.startswith(os.pardir + os.sep) or os.path.isabs(rel):
        return None
    mine = os.path.join(folder, "user", SHARED)
    return mine if rel == os.curdir else os.path.join(mine, rel)


def launcher_env(env):
    """HOD_LAUNCHER=1 and a fresh HOD_LAUNCH_ID: the start is the Mod Loader's (OPENHOD_LAUNCHER_SPEC.md 3.1, 3.3)."""
    import uuid
    env["HOD_LAUNCHER"] = "1"
    env["HOD_LAUNCH_ID"] = uuid.uuid4().hex
    return env


def own_pad(n):
    """Instance n's HOD_PAD with own pads on: XInput pad n, or the n-th of HOD_OWN_PADS ("3,4": Game-sense, when another
    test's pads hold the first slots)."""
    given = [x for x in (os.environ.get("HOD_OWN_PADS") or "").split(",") if x in ("1", "2", "3", "4")]
    if n <= len(given):
        return given[n - 1]
    return str(n) if n <= OWN_PAD_MAX else "%df" % (OWN_PAD_MAX + 1)


def start_env(env, n, folder, sets):
    """The game variables of instance n's start: the last Play's (env) with the instance's own."""
    out = dict(env)
    out.update({"HOD_INSTANCE": str(n), "HOD_INSTANCE_DIR": folder, "HOD_GAME_PORT": "0"})
    if sets["own_pads"]:
        out["HOD_PAD"] = own_pad(n)
    else:
        out.pop("HOD_PAD", None)
    dev = sets["devices"].get(str(n))
    if dev:
        out["HOD_AUDIO_DEVICE"] = dev
    else:
        out.pop("HOD_AUDIO_DEVICE", None)
    return out


LEVEL_ROWS = "level_rows.txt"   # (in the instance's folder: the kit's own level for instance n, see level_rows)
LEVEL_DIR = "instance%d-level"   # (beside the table: the instance's level files, copied there at its start)


def level_rows(folder):
    """The instance's own level files (Game-sense setup.instance_levels, hs_mi.KitLevel.install_instance), read from
    <folder>/level_rows.txt: one `<package folder>/<rel>` TAB `<absolute file>` line per file of the shared chapter
    package the instance's level replaces or adds (the package folder is HoDMod_NN: the chapter the kit installed).
    -> [(key, file)], [] without the file. OSError for a bad line, a file that is missing, a duplicate key."""
    path = os.path.join(folder, LEVEL_ROWS)
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8") as f:
        lines = [ln for ln in f.read().splitlines() if ln.strip()]
    rows, seen = [], set()
    for ln in lines:
        key, tab, real = ln.partition("\t")
        parts = key.replace("\\", "/").split("/")
        if not tab or len(parts) < 2 or any(x in ("", ".", "..") for x in parts) or ":" in key \
                or not os.path.isabs(real):
            raise OSError("%s: a bad line %r (want <package folder>/<file> TAB <absolute file>)" % (path, ln))
        if not os.path.isfile(real):
            raise OSError("%s: %s is not a file" % (path, real))
        low = "/".join(parts).lower()
        if low in seen:
            raise OSError("%s: %s listed twice" % (path, key))
        seen.add(low)
        rows.append(("/".join(parts), real))
    return rows


def _with_level(lines, rows, out_dir, n):
    """The table's lines with instance n's level rows put right after its root lines (a path listed twice keeps its
    first line), the files copied into out_dir/instance<n>-level/ (a replacement must lie in the table's own folder)."""
    base = os.path.join(out_dir, LEVEL_DIR % n)
    if os.path.isdir(base):
        shutil.rmtree(base)
    extra = []
    for key, real in rows:
        dst = os.path.join(base, *key.split("/"))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(real, dst)
        extra.append("content:%s\t%s" % (key, dst))
    at = max((i for i, ln in enumerate(lines) if ln.startswith("root ")), default=0) + 1
    return lines[:at] + extra + lines[at:]


def redirects_env(env, n, folder, content_root):
    """Instance n's redirect table (HOD_REDIRECTS): the HoD proxy keys the files mods make in official packages
    (`content:` lines: item slots' tables, a character's package files) by the path the game names. Play's game names
    them under the player's content folder (the table's "root content"); an instance's game names the same files
    through its own user folder's junction (<folder>/user/0000000000000000), a path the proxy never matched, so its game
    read the stock tables and dropped every mod item from the equipment (Ender Belmont's report, 2026-12-06). A copy of
    Play's table beside it (redirects-instance<n>.txt: the replacements stay in the table's folder) gets the instance's
    root -> env with HOD_REDIRECTS pointing at the copy; env unchanged without a table, a content root or when the
    content root lies outside the player's shared content folder.
    The instance's own level (level_rows: <folder>/level_rows.txt, written by the Game-sense kit before the start)
    adds `content:` rows for its files of the installed chapter package to its own table only (never Play's table,
    never another instance's: instance 1 keeps the shared level). Without Play's table the instance gets a table of
    its own in <folder>/redirects/ holding just those rows. Without the file everything is as before."""
    rows = level_rows(folder)
    table = env.get("HOD_REDIRECTS")
    if not table or not os.path.isfile(table):
        if not rows:
            return env
        mine = _instance_content(os.path.join(content_root, SHARED, TITLE_ID, "00000002"), folder, content_root)
        out_dir = os.path.join(folder, "redirects")
        os.makedirs(out_dir, exist_ok=True)
        lines = _with_level(["hodredirects 1", "root content %s" % mine], rows, out_dir, n)
        return _write_table(env, os.path.join(out_dir, "redirects-instance%d.txt" % n), lines)
    with open(table, encoding="utf-8") as f:
        lines = f.read().splitlines()
    at = next((i for i, ln in enumerate(lines) if ln.startswith("root content ")), None)
    if at is None and not rows:
        return env
    if at is None:   # (Play's table has no content root: the level's rows need the instance's)
        mine = _instance_content(os.path.join(content_root, SHARED, TITLE_ID, "00000002"), folder, content_root)
        lines.insert(1, "root content %s" % mine)
        at = 1
    else:
        mine = _instance_content(lines[at][len("root content "):], folder, content_root)
        if not mine:
            if not rows:
                return env
            mine = _instance_content(os.path.join(content_root, SHARED, TITLE_ID, "00000002"), folder, content_root)
        lines[at] = "root content %s" % mine
    out_dir = os.path.dirname(table)
    if rows:
        lines = _with_level(lines, rows, out_dir, n)
    return _write_table(env, os.path.join(out_dir, "redirects-instance%d.txt" % n), lines)


def _write_table(env, out, lines):
    with open(out + ".tmp", "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    os.replace(out + ".tmp", out)
    env = dict(env)
    env["HOD_REDIRECTS"] = out
    return env


LOG, PREV_LOG = "OpenHoD.log", "OpenHoD.prev.log"


def game_log(folder):
    """The game's log in an instance's or game_logs folder."""
    return os.path.join(folder, LOG)


def fork_log_args(folder):
    """A fork start's log options: the log at exactly <folder>/OpenHoD.log. The SDK uses log.file_name as the
    exact file only when it is an absolute path; a bare name is a prefix of numbered files (OpenHoD.log_001.log,
    FOL1). The file is appended to, so the last start's log moves to OpenHoD.prev.log first."""
    path = game_log(folder)
    try:
        os.replace(path, os.path.join(folder, PREV_LOG))
    except OSError:
        pass   # (no earlier log, or it is still open: the new start appends to it)
    return ["--app.log_root=" + folder, "--log.file_name=" + path]


def start_cmd(cmd, folder):
    """Instance n's command line: Play's, with its own --user_data_root (instance 1's content folder replaced)."""
    from hodlib import gamepaths
    if _fork(cmd[0]):   # (v0.14: its own user and log folders and its own settings file, OPENHOD_LAUNCHER_SPEC.md 3.1)
        out = [a for a in cmd if not a.startswith(("--app.user_root=", "--app.config_file=", "--app.log_root=",
                                                   "--log.file_name=", "--hid.drivers="))]
        return out + ["--app.user_root=" + os.path.join(folder, "user"),
                      "--app.config_file=" + os.path.join(folder, os.path.basename(gamepaths.game_config_path(cmd[0]))),
                      ] + fork_log_args(folder)
    out = [a for a in cmd if not a.startswith("--user_data_root=") and not a.startswith("--input_backend=")]
    out.append("--user_data_root=" + os.path.join(folder, "user"))
    return out


def play_extras(sets, exe):
    """Instance 1 (Play): (extra variables, extra command-line options)."""
    from hodlib import gamepaths
    env, args = {}, []
    if sets["devices"].get("1"):
        env["HOD_AUDIO_DEVICE"] = sets["devices"]["1"]
    if sets["own_pads"]:
        env["HOD_PAD"] = own_pad(1)
        main = gamepaths.game_config_path(exe) or ""
        vals = toml_values(open(main, encoding="utf-8", errors="replace").read()) if os.path.isfile(main) else {}
        if exe and _fork(exe):   # (v0.14: hid.drivers, in the file the page writes; nothing on the command line)
            pass
        elif "input_backend" not in vals:   # (a value in the file beats the command line: then the file decides)
            args.append("--input_backend=xinput")
    return env, args


def online_note(exe):
    """A warning when instance 1 plays offline (the instances meet in an online room), else ""."""
    from hodlib import gamepaths
    if exe and _fork(exe):
        return ""   # (fork online, F7: launch_instance says itself how the instance joins: forkonline.instance_choice)
    main = gamepaths.game_config_path(exe) or ""
    vals = toml_values(open(main, encoding="utf-8-sig", errors="replace").read()) if os.path.isfile(main) else {}
    if _unquote(vals.get("netplay_enabled", "false")).lower() != "true":
        return ("instance 1 has online play off (netplay_enabled in the game's settings file): turn it on and restart "
                "it, or the instances can't meet in a room")
    if not _unquote(vals.get("netplay_server", '"x"')).strip() and "netplay_server" in vals:
        return "the game's online server is empty (netplay_server): the instances can only meet through a room server"
    return ""
