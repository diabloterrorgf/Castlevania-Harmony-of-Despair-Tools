"""Several instances of the game on one PC (LOCAL_COOP.md section 5.6): Play is instance 1; "Start Instance 2-6" starts
the same game program again, each with its own settings file, saves, logs, pad and sound output, joined through an
online room (Wrexxial's room server). The HoD proxy does the per-instance parts inside the game (variables below;
tools/hodproxy/gameport.h, padmap.h, audiodev.h, instance.h); this module prepares the folders and the start.

Per instance n (2-6), in loader_data/instances/<n>/:
  harmonyrecomp.toml   the player's file (next to the exe) with this instance's values: its own online name (its own
                       online XUID), lobby port, online on, windowed, log file, and xinput when pads are per instance;
                       its search finds rooms only through the room server (netplay_remote_port, SEARCH_PORTS).
                       The proxy reads and writes it in place of the exe folder's one (HOD_INSTANCE_DIR).
  user/                its --user_data_root: 0000000000000000 (the DLC, the installed chapters: one for all) is a
                       junction to the player's content folder; the profile saves are its own (copied once from the
                       player's, so the instance starts with the same unlocks).
  harmonyrecomp.log, hodproxy.log   its logs.
Variables: HOD_INSTANCE=n (window title "... - Instance n"), HOD_INSTANCE_DIR, HOD_GAME_PORT=0 (the game socket on
any free port: instance 1 holds 49000), HOD_PAD (own pads on), HOD_AUDIO_DEVICE (a device chosen for n).
Own pads: XInput has 4 pads. Instances 1-3 each read their own (HOD_PAD=n, also in the background); instances 4-6
share pad 4, each reading it only while its window is in front (HOD_PAD=4f). All on the xinput backend. (The SDL
backend can't be steered: the game's window is not an SDL window, so SDL hands every pad to every copy.)
Instance 1 is the player's own Play: unchanged, but for HOD_AUDIO_DEVICE (a device chosen for 1) and, with own pads
on, HOD_PAD=1 and --input_backend=xinput (when the player's file doesn't set input_backend itself).
Settings (loader_data/instances.json): {"devices": {"1": "<endpoint id>", ...}, "own_pads": false}."""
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
def audio_devices(reg=None):
    """The PC's active output devices: [{"id", "name"}], by name. reg: a stand-in for winreg (tests)."""
    if reg is None:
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
                    if state != 1:   # (DEVICE_STATE_ACTIVE only)
                        continue
                    with reg.OpenKey(k, "Properties") as p:
                        desc = _value(reg, p, PK_DESC)
                        adapter = _value(reg, p, PK_ADAPTER)
            except OSError:
                continue
            dev_id = "{0.0.0.00000000}." + guid.lower()
            if not ID_RE.match(dev_id):
                continue
            name = " ".join(x for x in (desc, "(%s)" % adapter if adapter else "") if x) or dev_id
            out.append({"id": dev_id, "name": name})
    out.sort(key=lambda d: d["name"].lower())
    return out


def _value(reg, key, name):
    try:
        v = reg.QueryValueEx(key, name)[0]
        return v if isinstance(v, str) else ""
    except OSError:
        return ""


# ---------------------------------------------------------------- the settings file
def toml_values(text):
    """The flat "key = value" lines of a harmonyrecomp.toml -> {key: raw value text} (comments and tables skipped)."""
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
    raw = (raw or "").split("#")[0].strip() if not raw.startswith('"') else raw
    if raw.startswith('"'):
        end = raw.find('"', 1)
        return raw[1:end] if end > 0 else raw[1:]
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


def instance_toml(main_text, n, folder, own_pads):
    """Instance n's harmonyrecomp.toml: the player's file with this instance's values (each key's line replaced, or
    added before the file's first [table])."""
    vals = toml_values(main_text)
    want = {
        "netplay_enabled": "true",
        "netplay_name": _quote(instance_name(_unquote(vals.get("netplay_name", "")), n)),
        "netplay_port": str(LOBBY_BASE + n),
        "netplay_remote_port": str(search_port(vals.get("netplay_port"))),
        "fullscreen": "false",
        "log_file": _quote(os.path.join(folder, "harmonyrecomp.log")),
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
    return os.path.lexists(p) and (os.path.islink(p) or getattr(os.path, "isjunction", lambda _: False)(p)
                                   or os.path.realpath(p) != os.path.abspath(p))


def prepare(data_dir, n, exe, content_root, own_pads):
    """loader_data/instances/<n>: its settings file and its user folder. -> the folder."""
    if not 2 <= n <= MAX:
        raise InstanceError("instances are 2-%d (Play is instance 1)" % MAX)
    folder = os.path.join(data_dir, "instances", str(n))
    user = os.path.join(folder, "user")
    os.makedirs(user, exist_ok=True)
    main = os.path.join(os.path.dirname(exe), "harmonyrecomp.toml")
    if not os.path.isfile(main):
        raise InstanceError("the game's settings file (%s) is not there: start the game once with Play first" % main)
    text = open(main, encoding="utf-8", errors="replace").read()
    with open(os.path.join(folder, "harmonyrecomp.toml"), "w", encoding="utf-8", newline="\n") as f:
        f.write(instance_toml(text, n, folder, own_pads))
    shared, link = os.path.join(content_root, SHARED), os.path.join(user, SHARED)
    if os.path.isdir(shared):
        if os.path.lexists(link) and not _is_junction(link):
            raise InstanceError("%s is a real folder, not the link to the DLC: remove it first" % link)
        if _is_junction(link) and os.path.normcase(os.path.realpath(link)) != os.path.normcase(os.path.realpath(shared)):
            os.rmdir(link)   # (unlinks the junction only: the player's content folder moved)
        if not os.path.lexists(link):
            r = subprocess.run(["cmd", "/c", "mklink", "/J", link, shared], capture_output=True, text=True)
            if r.returncode:
                raise InstanceError("the DLC link for instance %d could not be made: %s" % (n, (r.stderr or r.stdout).strip()))
    # the profile saves: copied once from the player's (the same unlocks); later starts keep the instance's own
    for name in os.listdir(content_root) if os.path.isdir(content_root) else []:
        src, dst = os.path.join(content_root, name), os.path.join(user, name)
        if name == SHARED or not os.path.isdir(src) or not re.fullmatch(r"[0-9A-Fa-f]{16}", name):
            continue
        if not os.path.exists(dst) and os.path.isdir(os.path.join(src, TITLE_ID)):
            shutil.copytree(os.path.join(src, TITLE_ID), os.path.join(dst, TITLE_ID))
    return folder


def start_env(env, n, folder, sets):
    """The game variables of instance n's start: the last Play's (env) with the instance's own."""
    out = dict(env)
    out.update({"HOD_INSTANCE": str(n), "HOD_INSTANCE_DIR": folder, "HOD_GAME_PORT": "0"})
    if sets["own_pads"]:
        out["HOD_PAD"] = str(n) if n <= OWN_PAD_MAX else "%df" % (OWN_PAD_MAX + 1)
    else:
        out.pop("HOD_PAD", None)
    dev = sets["devices"].get(str(n))
    if dev:
        out["HOD_AUDIO_DEVICE"] = dev
    else:
        out.pop("HOD_AUDIO_DEVICE", None)
    return out


def start_cmd(cmd, folder):
    """Instance n's command line: Play's, with its own --user_data_root (instance 1's content folder replaced)."""
    out = [a for a in cmd if not a.startswith("--user_data_root=") and not a.startswith("--input_backend=")]
    out.append("--user_data_root=" + os.path.join(folder, "user"))
    return out


def play_extras(sets, exe):
    """Instance 1 (Play): (extra variables, extra command-line options)."""
    env, args = {}, []
    if sets["devices"].get("1"):
        env["HOD_AUDIO_DEVICE"] = sets["devices"]["1"]
    if sets["own_pads"]:
        env["HOD_PAD"] = "1"
        main = os.path.join(os.path.dirname(exe or ""), "harmonyrecomp.toml")
        vals = toml_values(open(main, encoding="utf-8", errors="replace").read()) if os.path.isfile(main) else {}
        if "input_backend" not in vals:   # (a value in the file beats the command line: then the file decides)
            args.append("--input_backend=xinput")
    return env, args


def online_note(exe):
    """A warning when instance 1 plays offline (the instances meet in an online room), else ""."""
    main = os.path.join(os.path.dirname(exe or ""), "harmonyrecomp.toml")
    vals = toml_values(open(main, encoding="utf-8", errors="replace").read()) if os.path.isfile(main) else {}
    if _unquote(vals.get("netplay_enabled", "false")).lower() != "true":
        return ("instance 1 has online play off (netplay_enabled in the game's settings file): turn it on and restart "
                "it, or the instances can't meet in a room")
    if not _unquote(vals.get("netplay_server", '"x"')).strip() and "netplay_server" in vals:
        return "the game's online server is empty (netplay_server): the instances can only meet through a room server"
    return ""
