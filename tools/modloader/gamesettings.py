"""The Mod Loader's "Game settings" page for the OpenHoD fork (docs/research/OPENHOD_LAUNCHER_SPEC.md section 2.1, 3.2).

A fork copy (hodfork.json beside the exe, ReXGlue v0.14) keeps its settings in OpenHoD.toml (before 1.0.0: harmonyrecomp.toml) under scoped names
([ui] fullscreen, [gpu] vsync, [harmony] save_location, [remap] a ...). This module reads and writes them:
  read(exe)            -> the page: groups of settings with their values in the file, defaults and the effective save folder
  write(exe, changes)  -> {"ui.fullscreen": True, "gpu.vblank_rate": None (take the line out), ...}: a read-modify-write of
                          the file's text (comments stay), the result checked to parse as TOML with the values as chosen.
                          Never while that copy runs (the page is read-only then; the game saves its own runtime values
                          into the same file when it closes).
A v0.8 flat line with the same meaning (fullscreen = true, user_language = 1 ...) goes when its v0.14 name is written, so the
file never holds two values for one setting. A stock build's file (no hodfork.json) is not this page's: it keeps v0.8 names.
"""
import glob
import json
import os
import re
import shutil
import time
import uuid

BUTTONS = ["A", "B", "X", "Y", "LB", "RB", "LT", "RT", "Back", "Start", "LS", "RS", "Up", "Down", "Left", "Right"]
REMAP_KEYS = ["a", "b", "x", "y", "lb", "rb", "lt", "rt", "back", "start", "ls", "rs", "up", "down", "left", "right"]
BINDS = ["a", "b", "x", "y", "left_trigger", "right_trigger", "left_shoulder", "right_shoulder", "lstick_up",
         "lstick_down", "lstick_left", "lstick_right", "lstick_press", "rstick_up", "rstick_down", "rstick_left",
         "rstick_right", "rstick_press", "dpad_up", "dpad_down", "dpad_left", "dpad_right", "back", "start", "guide"]
LANGUAGES = [(1, "English"), (2, "Japanese"), (3, "German"), (4, "French"), (5, "Spanish"), (6, "Italian"),
             (7, "Korean"), (8, "Chinese (traditional)"), (9, "Portuguese"), (10, "Chinese (simplified)"), (11, "Polish"), (12, "Russian")]
V08_NAMES = {"ui.fullscreen": "fullscreen", "ui.window_width": "window_width", "ui.window_height": "window_height",
             "ui.monitor": "monitor", "gpu.vsync": "vsync", "gpu.vblank_rate": "vsync_rate",
             "gpu.anisotropic_override": "anisotropic_override", "gpu.xenos.swap_post_effect": "swap_post_effect",
             "hid.mnk_mode": "mnk_mode", "hid.mnk_mouse": "mnk_mouse", "hid.mnk_sensitivity": "mnk_sensitivity",
             "hid.guide_button": "guide_button", "hid.vibration": "vibration", "hid.shared_pads": "merge_controllers",
             "apu.mute": "audio_mute", "kernel.user_language": "user_language", "harmony.show_fps": "show_fps",
             "harmony.aspect_ratio": "aspect_ratio",
             "harmony.aspect_ratio_ui_fix": "aspect_ratio_ui_fix"}
V08_NAMES.update({"hid.keybind_" + b: "keybind_" + b for b in BINDS})
V08_NAMES.update({"remap." + r: "remap_" + r for r in REMAP_KEYS})


class SettingsError(ValueError):
    pass


def _s(key, label, kind, **kw):
    d = {"key": key, "label": label, "type": kind}
    d.update(kw)
    return d


OUTPUT_DEVICE = "apu.output_device"   # (a Windows endpoint id, elsewhere the device's name; none or "default": the system's)

CHARACTER_VOICES = "harmony.character_voices"
VOICES_FEATURE = "character-voices"   # (openhod.json "features": the game goes by it)

# type: bool | int | float | text | choice ("choices": [[value, label], ...]); "needs": another key that must be on (or "key=value");
# "restart": the game reads it only at its start (all of them are written while the game is closed anyway)
GROUPS = [
    {"id": "window", "title": "Window and graphics", "items": [
        _s("ui.fullscreen", "Fullscreen (a borderless window over the screen)", "bool", default=False),
        _s("ui.window_width", "Window width", "int", min=320, max=16384, default=None, note="blank: the game picks"),
        _s("ui.window_height", "Window height", "int", min=240, max=16384, default=None),
        _s("ui.monitor", "Monitor (0 = the first)", "int", min=0, max=15, default=None),
        _s("gpu.resolution_scale_x", "Resolution scale, across", "int", min=1, max=8, default=1, restart=True),
        _s("gpu.resolution_scale_y", "Resolution scale, down", "int", min=1, max=8, default=1, restart=True),
        _s("gpu.vsync", "Vertical sync", "bool", default=True),
        # Frame rate (OPENHOD_GRAPHICS_MENU.md 3.3): the game's own rate, with vsync on or off (vsync only picks the
        # present mode). Blank/0 = the title's 60; 1000 = Unlimited. Online a lock layer holds it at 60.
        _s("gpu.vblank_rate", "Frame rate (blank: the title's 60; online it stays 60)", "choice",
           choices=[[30, "30"], [60, "60"], [120, "120"], [1000, "Unlimited"]], default=None),
        _s("gpu.xenos.present_scaling", "Picture size in the window", "choice",
           choices=[["fit", "Fit (whole picture, bars around it)"], ["integer", "Whole multiples (crisp, bars around it)"],
                    ["stretch", "Stretch (fills the window)"]], default="fit"),
        _s("gpu.xenos.present_filter", "Picture filter", "choice",
           choices=[["bilinear", "Bilinear (smooth)"], ["nearest", "Nearest (crisp pixels)"],
                    ["sharp_bilinear", "Sharp bilinear (crisp, no shimmer)"], ["fsr1", "FSR 1 (AMD FidelityFX)"]],
           default="bilinear"),
        _s("gpu.xenos.present_sharpness", "FSR 1 sharpness (0 sharpest to 2 softest)", "float", min=0, max=2,
           default=0.2, needs="gpu.xenos.present_filter=fsr1"),
        _s("gpu.texture_filter", "Filter for the game's art (sprites, tiles, menus)", "choice",
           choices=[["game", "The game's own"], ["nearest", "Nearest (crisp pixels)"], ["bilinear", "Bilinear (smooth)"]],
           default="game"),
        # (the SDK's range: it refuses anything else at the start, and the game's next save takes the line out)
        _s("gpu.anisotropic_override", "Anisotropic filtering (-1 = the game's own, 0 = off, 1 to 5 = 1x, 2x, 4x, 8x, 16x)", "int",
           min=-1, max=5, default=None),
        _s("gpu.xenos.swap_post_effect", "Post effect when the picture is swapped", "text", default=None),
        # (OpenHoD's own default is auto; read once at the start. docs/start_here/TASKS.md T-recomp-fork-vulkan-texture-memory)
        _s("gpu.xenos.block_colors", "Texture colors (exact needs about 160 MB more graphics memory in big chapters; hardly "
           "visible)", "choice",
           choices=[["auto", "Automatic (exact if the graphics card has plenty of memory)"], ["exact", "Exact (as on the Xbox 360)"],
                    ["packed", "Economy (less graphics memory)"]], default="auto", restart=True),
        _s("harmony.aspect_ratio", "Aspect ratio of the picture (auto, 16:9, 16:10, 21:9 ...)", "text", default="auto"),
        _s("harmony.aspect_ratio_ui_fix", "Keep the HUD in its shape in a wide picture", "bool", default=True),
    ]},
    {"id": "controls", "title": "Controls", "items": [
        _s("hid.mnk_mode", "Keyboard-and-mouse mode (the game captures the mouse while it runs)", "bool", default=False),
        _s("hid.mnk_mouse", "Mouse looks and aims in that mode", "bool", default=None),
        _s("hid.mnk_sensitivity", "Mouse sensitivity", "float", min=0.01, max=100, default=None),
        _s("hid.vibration", "Vibration", "bool", default=True),
        _s("hid.guide_button", "The pad's guide button", "bool", default=None),
        _s("hid.shared_pads", "Any pad controls player 1 (shared pads)", "bool", default=True, restart=True),
        _s("hid.drivers", "Pad drivers (comma separated; blank: xinput,sdl3 on Windows)", "text", default=None,
           restart=True),
        _s("hid.only_pad", "This copy reads only pad 1-4 (0: all)", "int", min=0, max=4, default=None, restart=True),
    ] + [_s("remap." + r, "Game button %s is" % b, "choice", default=b, choices=[[x, x] for x in BUTTONS + ["None"]])
         for r, b in zip(REMAP_KEYS, BUTTONS)]},
    {"id": "keys", "title": "Keyboard binds (keyboard-and-mouse mode)", "items": [
        _s("hid.keybind_" + b, "Pad %s" % b.replace("_", " "), "text", default=None) for b in BINDS]},
    {"id": "sound", "title": "Sound and language", "items": [
        _s("apu.mute", "Mute the game's sound", "bool", default=False),
        # (the game's own Sound Settings have the same row; the choices are this PC's devices, _output_devices)
        _s(OUTPUT_DEVICE, "Output device (Default: the one the system uses, also when you change that)", "text", default=None),
        # (who hears the characters' fighting lines, on this PC only: the fork's src/hod/ports/voices.h; VOICES_FEATURE)
        _s(CHARACTER_VOICES, "Character voices when they fight (Default: as in the original game. Local: quieter with the distance. "
           "Everywhere: as loud on the whole map. Names and chat are always heard)", "choice",
           choices=[["default", "Default"], ["local", "Local"], ["everywhere", "Everywhere"]], default="default"),
        # (restart: the SDK locks it once the title runs, kLockedInGame, and its save at the close writes the old language back)
        _s("kernel.user_language", "Game language", "choice", choices=[[n, l] for n, l in LANGUAGES], default=None, restart=True),
    ]},
    {"id": "storage", "title": "Saves and shader cache", "items": [
        _s("harmony.save_location", "Saves: install (beside the game), documents (shared with other copies of OpenHoD), or a folder", "text",
           default="install", restart=True),
        _s("harmony.cache_location", "Shader cache: saves, documents, install, or a folder", "text", default="saves",
           restart=True),
        # OpenHoD only (the SDK's gpu.precompile_*; HoD Tools docs/research/OPENHOD_SHADER_PRECOMPILE.md). Game-sense
        # test copies always turn it off (hs_setup.fork_copy).
        _s("gpu.precompile_shaders", "Build the game's shaders at the start, once (later starts load them)", "bool",
           default=True, restart=True),
        _s("gpu.precompile_overlay", "Show the shader progress line and bar top-left while they build", "bool",
           default=True, needs="gpu.precompile_shaders", restart=True),
    ]},
    # The game's own Online page (docs/research/OPENHOD_ONLINE_PAGE.md; only for a build with it: ONLINE_FEATURE)
    {"id": "online", "title": "Online (also in the game: Help & Options, Settings, Online)", "items": [
        _s("online.play", "A plain Start opens a room for others", "choice", default="off",
           choices=[["off", "No: you play alone"], ["code", "Yes, by room code (nobody sees another player's IP)"], ["steam", "Yes, on Steam"], ["direct", "Yes, by direct code (they see your IP)"]]),
        _s("online.name_from", "Your name in Steam rooms", "choice", default="steam",
           choices=[["steam", "Your Steam name"], ["own", "Your own name (below)"]]),
        _s("online.name", "Your own name online (15 letters without accents; outside Steam rooms it is always this one)", "text",
           default=None),
        _s("online.who", "Who can join your Steam room", "choice", default="friends",
           choices=[["friends", "Friends"], ["private", "Whoever has the room number"], ["public", "Everyone, strangers too (Steam can show the room)"]],
           needs="online.play=steam"),
        _s("online.steam_direct", "Steam may also connect you straight to players who allow it too (can be faster; they can see "
           "your IP. Off: only through Steam's servers, no Steam player sees it)", "bool", default=False),
        _s("online.direct_too", "Direct: players without Steam can join your Steam room with your direct code (the code holds your IP address)", "bool", default=False,
           needs="online.play=steam"),
        _s("online.router", "Ask the router to open the port for direct joiners", "bool", default=True),
        _s("online.port", "UDP port for direct joiners", "int", min=1024, max=65535, default=47661),
    ]},
    {"id": "other", "title": "Show FPS, Compendium", "items": [
        _s("harmony.show_fps", "Show the FPS counter at start (F2 toggles it in game)", "bool", default=False),
        _s("harmony.compendium_seen", "Compendium: list enemies seen but not defeated yet (also on F6 in game)", "bool",
           default=False),
    ]},
]
if os.name == "nt":   # (elsewhere Vulkan is the only one; docs/research/OPENHOD_VULKAN_PLAN.md A.5 "A6")
    GROUPS[0]["items"].insert(4, _s("gpu.driver", "Graphics API (back to Direct3D 12 if Vulkan fails)", "choice",
                                    choices=[["d3d12", "Direct3D 12"], ["vulkan", "Vulkan"]], default="d3d12", restart=True))
    # (OpenHoD talks to Discord's program on Windows only: OPENHOD_DISCORD.md)
    next(g for g in GROUPS if g["id"] == "online")["items"].extend([
        _s("harmony.discord_presence", "Discord shows what you play, and friends can join your Steam room from there (a "
           "\"Friends\" room lets in only those who are your Steam friends too)", "bool",
           default=True, restart=True),
        _s("harmony.discord_codes", "Discord also offers Join in a room with a room code (anyone who sees your Discord status could come in)", "bool",
           default=False, needs="harmony.discord_presence", restart=True),
        _s("harmony.discord_mods", "Name needed mods in Discord: the mods others must have on to join your room (not music, "
           "chapters or ordinary characters)", "bool", default=True, needs="harmony.discord_presence", restart=True),
    ])
SETTINGS = {it["key"]: it for g in GROUPS for it in g["items"]}
ONLINE_FEATURE = "online-page"   # (openhod.json "features": the game has the page and goes by online.*)
CODES_FEATURE = "room-codes"     # (it can open and join rooms by a room code)
NAME_BYTES = 15                  # (the game's own room for a name)
VULKAN_RETRY = "vulkan-retry"   # (the page's extra choice after a failure: "vulkan" in the file, the record cleared)


# ---------------------------------------------------------------- Vulkan's failures
# The game keeps "gpu-trial-vulkan-PID-TIME.txt" beside its settings file while a start on Vulkan has not proven itself
# (the SDK's rex/gpu/driver_fallback.h). Two left by dead games, or one that says "lost": it uses Direct3D 12.
def _vulkan_trials(exe):
    return glob.glob(os.path.join(glob.escape(os.path.dirname(config_path(exe))), "gpu-trial-vulkan-*.txt"))


def vulkan_failed(exe):
    """Whether the next start uses Direct3D 12 though Vulkan is chosen. Only while the game is closed: a running one
    has such a file too."""
    files = _vulkan_trials(exe)
    for p in files:
        try:
            with open(p, encoding="utf-8", errors="replace") as f:
                if f.readline().startswith("lost"):
                    return True
        except OSError:
            pass
    return len(files) >= 2


def _forget_vulkan_failures(exe):
    gone = 0
    for p in _vulkan_trials(exe):
        try:
            os.remove(p)
            gone += 1
        except OSError:
            pass
    if gone:   # (as the game's own page: the next start compiles its kept pipelines again, which may be why Vulkan failed)
        try:
            with open(os.path.join(os.path.dirname(config_path(exe)), "gpu-fresh-vulkan.txt"), "w", encoding="utf-8") as f:
                f.write("chosen again after it failed\n")
        except OSError:
            pass


# ---------------------------------------------------------------- the file's text
_TABLE_RE = re.compile(r"^\s*(\[\[?)\s*([A-Za-z0-9_.\"' -]+?)\s*\]\]?\s*(#.*)?$")


def _read(path):
    try:
        with open(path, encoding="utf-8-sig", newline="") as f:
            text = f.read()
    except FileNotFoundError:
        return [], "\n"
    return text.splitlines(), "\r\n" if "\r\n" in text else "\n"


def _parse(lines):
    import tomllib
    try:
        return tomllib.loads("\n".join(lines) + "\n")
    except tomllib.TOMLDecodeError as e:
        raise SettingsError("the game's settings file is not valid TOML (%s): the Mod Loader leaves it alone" % e) from None


def _lookup(data, key):
    """key's value in a parsed file: [scope] table form, the quoted/dotted flat form, then the v0.8 flat name."""
    if key in data and not isinstance(data[key], dict):
        return data[key]
    node = data
    for part in key.split("."):
        node = node.get(part) if isinstance(node, dict) else None
    if node is not None and not isinstance(node, dict):
        return node
    old = V08_NAMES.get(key)
    if old and old in data and not isinstance(data[old], dict):
        return data[old]
    return None


def _raw(item, value):
    t = item["type"]
    if t == "bool":
        return "true" if value else "false"
    if t in ("int", "float", "choice") and isinstance(value, (int, float)) and not isinstance(value, bool):
        return repr(value)
    import json
    return json.dumps(str(value))   # (a basic string: the escapes TOML and JSON share)


def clean_name(value):
    """A name as the game keeps it (src/online_page.cpp CleanOwnName): the letters every language's font has, without " and \\."""
    name = "".join(c for c in str(value or "") if " " <= c <= "~" and c not in "\"\\").strip()
    return name[:NAME_BYTES].strip()


def _coerce(item, value):
    """The page's value -> the Python value the file holds, or raise SettingsError."""
    t, k = item["type"], item["key"]
    try:
        if t == "bool":
            if not isinstance(value, bool):
                raise ValueError("true or false")
            return value
        if t == "int":
            if isinstance(value, bool) or int(value) != float(value):
                raise ValueError("a whole number")
            v = int(value)
        elif t == "float":
            if isinstance(value, bool):
                raise ValueError("a number")
            v = float(value)
        elif t == "choice":
            ok = [c[0] for c in item["choices"]]
            if value not in ok and (not isinstance(value, str) or not any(str(c) == value for c in ok)):
                raise ValueError("one of " + ", ".join(str(c) for c in ok))
            v = next(c for c in ok if c == value or str(c) == value)
            return v
        else:
            if not isinstance(value, str) or any(c in value for c in "\r\n\x00"):
                raise ValueError("text on one line")
            if k == "online.name":
                if value.strip() and clean_name(value) != value.strip():
                    raise ValueError("at most %d letters, digits and signs, without accents, \" and \\" % NAME_BYTES)
                return clean_name(value)
            if k == "harmony.save_location" and value.strip().lower() in ("documents", "install"):
                return value.strip().lower()
            return value.strip()
        if ("min" in item and v < item["min"]) or ("max" in item and v > item["max"]):
            raise ValueError("between %s and %s" % (item.get("min"), item.get("max")))
        return v
    except (TypeError, ValueError) as e:
        raise SettingsError("%s: needs %s" % (k, e)) from None


def _scope_name(key):
    scope, name = key.rsplit(".", 1)
    return scope, name


def _tables(lines):
    return [(i, m.group(2).replace('"', "").replace("'", "").replace(" ", "")) for i, ln in enumerate(lines)
            for m in [_TABLE_RE.match(ln)] if m]


def _set_line(lines, key, raw, v08=None):
    """In-place: key = raw under its [scope] table (raw None: the line goes). The same setting's flat forms at top level
    ("scope.name = ..." or a v0.8 name) go, and any other line of the same key in the table."""
    scope, name = _scope_name(key)
    first = (_tables(lines) or [(len(lines), "")])[0][0]
    dotted = r"\s*\.\s*".join(re.escape(p) for p in key.split("."))
    flat = re.compile(r"""\s*(?:"%s"|'%s'|%s)\s*=""" % (re.escape(key), re.escape(key), dotted))
    old = re.compile(r"\s*%s\s*=" % re.escape(v08)) if v08 else None
    for i in reversed([i for i in range(first) if flat.match(lines[i]) or (old and old.match(lines[i]))]):
        del lines[i]
    tables = _tables(lines)
    start = next((i for i, n in tables if n == scope), None)
    if start is None:
        if raw is None:
            return
        while lines and not lines[-1].strip():
            lines.pop()
        lines += ([""] if lines else []) + ["[%s]" % scope, "%s = %s" % (name, raw)]
        return
    stop = next((i for i, _ in tables if i > start), len(lines))
    mine = [i for i in range(start + 1, stop) if re.match(r"\s*%s\s*=" % re.escape(name), lines[i])]
    if raw is None:
        for i in reversed(mine):
            del lines[i]
        return
    if mine:
        lines[mine[0]] = "%s = %s" % (name, raw)
        for i in reversed(mine[1:]):
            del lines[i]
        return
    at = stop
    while at > start + 1 and not lines[at - 1].strip():
        at -= 1
    lines.insert(at, "%s = %s" % (name, raw))


def _tidy(lines):
    """Take out a [scope] table left with nothing in it."""
    out, i = [], 0
    while i < len(lines):
        m = _TABLE_RE.match(lines[i])
        if m and m.group(1) == "[":
            j = i + 1
            while j < len(lines) and not _TABLE_RE.match(lines[j]) and not lines[j].strip():
                j += 1
            if j >= len(lines) or _TABLE_RE.match(lines[j]):
                i = j
                continue
        out.append(lines[i])
        i += 1
    while out and not out[-1].strip():
        out.pop()
    return out


# ---------------------------------------------------------------- the page
def config_path(exe):
    from hodlib import gamepaths
    return gamepaths.game_config_path(exe)


def save_place(exe, data=None):
    """(folder, why, wanted) of the copy's saves: [app] user_root, else harmony.save_location and the game's own rule when that
    isn't set (hodlib/saveplace.py)."""
    from hodlib import gamepaths, saveplace
    exe_dir = os.path.dirname(os.path.abspath(exe))
    if data is None:
        try:
            data = _parse(_read(config_path(exe))[0])
        except SettingsError:
            data = {}
    root = gamepaths.config_lookup(data, "user_data_root")
    if isinstance(root, str) and root.strip():
        return os.path.normpath(os.path.join(exe_dir, root)), "named", None
    old = any(not isinstance(v, dict) and "." not in k for k, v in data.items())   # (v0.8's flat names)
    return saveplace.place(exe, _lookup(data, "harmony.save_location"), old)


def save_folder_named(exe):
    """Whether the copy's settings name its save folder by a path, not as "documents" or "install" or not at all."""
    from hodlib import gamepaths
    try:
        data = _parse(_read(config_path(exe))[0])
    except SettingsError:
        return False
    root, value = gamepaths.config_lookup(data, "user_data_root"), _lookup(data, "harmony.save_location")
    return bool(isinstance(root, str) and root.strip()) or \
        bool(isinstance(value, str) and value.strip() and value.lower() not in ("documents", "install"))


def effective_save_folder(exe, data=None):
    """The folder the saves are in (save_place)."""
    return save_place(exe, data)[0]


def keep_save_place(exe, folder=None):
    """Writes "documents" into a file that names no save folder while the copy's saves are there: before an update, which may
    bring a build that keeps them beside the game when nothing is said. folder: where they are (else: as the build in place
    finds it). -> whether it was written."""
    from hodlib import gamepaths, saveplace
    try:
        data = _parse(_read(config_path(exe))[0])
    except (SettingsError, OSError, UnicodeDecodeError):
        return False
    if folder and saveplace.saves(os.path.join(os.path.dirname(os.path.abspath(exe)), "user")):   # (played beside the game since)
        return False
    if _lookup(data, "harmony.save_location") or gamepaths.config_lookup(data, "user_data_root"):
        return False
    docs = gamepaths.own_folder(exe)
    found = save_place(exe, data)[0]
    if saveplace.has_rule(exe) and (not folder or os.path.normcase(os.path.abspath(folder)) == os.path.normcase(os.path.abspath(found))):
        return False   # (this build finds them by itself, and so does a newer one)
    folder = folder or found
    if os.path.normcase(os.path.abspath(folder)) != os.path.normcase(os.path.abspath(docs)):
        return False
    write(exe, {"harmony.save_location": "documents"})
    return True


def _output_devices(d):
    """The page's row of the output device: a choice of this PC's devices, and the chosen one while it is not connected."""
    from modloader import instances
    value = d["value"] if isinstance(d["value"], str) and d["value"] != "default" else ""
    devices = instances.output_devices()
    d["type"], d["choices"] = "choice", [[x["id"], x["name"]] for x in devices]
    if not value:
        d["value"], d["set"] = None, False   # ("" is what the game writes for Default)
        return
    hit = next((x["id"] for x in devices if value.lower() == x["id"].lower() or value == x["name"]), None)
    if hit is None:
        d["choices"].append([value, "%s (not connected)" % (instances.device_name(value) or "Another device")])
        d["note"] = "not connected: the game plays on the default device until it is back"
    d["value"] = hit or value


def read(exe, running=False):
    """The page: {"file", "running", "save_folder", "groups": [{id, title, items: [{key, label, type, ..., "value": the
    file's value or None, "set": whether the file has it}]}]}."""
    from hodlib import saveplace
    path = config_path(exe)
    lines, _ = _read(path)
    error, data = "", {}
    try:
        data = _parse(lines)
    except SettingsError as e:
        error = str(e)
    from hodlib import roomserver
    codes = has_room_codes(exe) and roomserver.ready()   # (no choice while our room server has no address)
    groups = []
    for g in GROUPS:
        if g["id"] == "online" and not has_online_page(exe):
            continue
        items = []
        for it in g["items"]:
            if it["key"] == "harmony.discord_codes" and not codes:
                continue
            if it["key"] == CHARACTER_VOICES and not has_character_voices(exe):
                continue
            v = _lookup(data, it["key"])
            d = dict(it)
            d["value"], d["set"] = v, v is not None
            if it["key"] == "online.play" and not codes:
                d["choices"] = [c for c in it["choices"] if c[0] != "code"]
            if it["key"] == "gpu.driver" and v == "vulkan" and not running and vulkan_failed(exe):
                d["choices"] = it["choices"] + [[VULKAN_RETRY, "Vulkan: try it again"]]
                d["note"] = "Vulkan failed, so the game uses Direct3D 12"
            if it["key"] == OUTPUT_DEVICE:
                _output_devices(d)
            if it["key"] == "harmony.save_location" and not saveplace.has_rule(exe):
                d["default"] = "documents"
            items.append(d)
        groups.append({"id": g["id"], "title": g["title"], "items": items})
    folder, why, wanted = save_place(exe, data)
    return {"file": path, "exists": os.path.isfile(path), "running": bool(running), "error": error, "groups": groups,
            "save_folder": folder, "save_why": why, "save_wanted": wanted,
            "save_in_game": saveplace.below(folder, os.path.dirname(os.path.abspath(exe)))}


def has_online_page(exe):
    from hodlib import enemyproxy
    try:
        return bool(exe) and enemyproxy.fork_has_feature(exe, ONLINE_FEATURE)
    except (OSError, ValueError):
        return False


def has_character_voices(exe):
    from hodlib import enemyproxy
    try:
        return bool(exe) and enemyproxy.fork_has_feature(exe, VOICES_FEATURE)
    except (OSError, ValueError):
        return False


def has_room_codes(exe):
    from hodlib import enemyproxy
    try:
        return bool(exe) and enemyproxy.fork_has_feature(exe, CODES_FEATURE)
    except (OSError, ValueError):
        return False


def saved_online(exe):
    """The file's online.* settings, each with its default: {"play", "name_from", "name", "who", "direct_too", "router", "port"},
    and "set": the ones the file has. None when the build has no Online page or its file can't be read."""
    if not has_online_page(exe):
        return None
    try:
        data = _parse(_read(config_path(exe))[0])
    except (SettingsError, OSError, UnicodeDecodeError):
        return None
    out, have = {}, set()
    for it in next(g for g in GROUPS if g["id"] == "online")["items"]:
        if not it["key"].startswith("online."):   # (Discord's switches: on this group, no part of how a start goes online)
            continue
        k, v = it["key"].split(".")[1], _lookup(data, it["key"])
        try:
            v = None if v is None else _coerce(it, v)
        except SettingsError:   # (the game refuses it too and takes the default)
            v = None
        if k == "play" and v == "code" and not has_room_codes(exe):   # (saved by a newer build)
            v = None
        if v is not None:
            have.add(k)
        out[k] = v if v is not None else it["default"] if it["default"] is not None else ""
    out["set"] = have
    return out


def write(exe, changes):
    """changes: {key: value, None = take the line out}. Every key and value is checked first; nothing is written when
    one is wrong. -> the keys written."""
    items = {}
    retry = (changes or {}).get("gpu.driver") == VULKAN_RETRY
    if retry:
        changes = dict(changes, **{"gpu.driver": "vulkan"})
    for k, v in (changes or {}).items():
        if k not in SETTINGS:
            raise SettingsError("%s is not a setting this page knows" % k)
        items[k] = None if v is None or v == "" else _coerce(SETTINGS[k], v)
    path = config_path(exe)
    if not os.path.isdir(os.path.dirname(path)):
        raise SettingsError("the game's folder was not found")
    lines, nl = _read(path)
    before = _parse(lines)
    for k, v in items.items():
        _set_line(lines, k, None if v is None else _raw(SETTINGS[k], v), V08_NAMES.get(k))
    lines = _tidy(lines)
    data = _parse(lines)
    for k, v in items.items():
        got = _lookup(data, k)
        if got != v and not (isinstance(v, (int, float)) and isinstance(got, (int, float)) and float(got) == float(v)):
            raise SettingsError("the game's settings file is laid out in a way the Mod Loader can't safely change (%s): set "
                                "it in the file yourself" % k)
    from hodlib import saveio
    tmp = "%s.%s.tmp" % (path, uuid.uuid4().hex[:6])
    try:
        with open(tmp, "w", encoding="utf-8", newline="") as f:
            f.write(nl.join(lines) + nl if lines else "")
        saveio.replace(tmp, path, keep_mark=True)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    # (chosen again, not merely saved again: a save of the page must not clear the record)
    if retry or (items.get("gpu.driver") == "vulkan" and _lookup(before, "gpu.driver") != "vulkan"):
        _forget_vulkan_failures(exe)
    return sorted(items)


def live_changes(exe, values):
    """The page's values that differ from the file's: ({key: the value to set, None = back to the default}, [the
    "restart" keys among them]). For a save while an OpenHoD game started from the Mod Loader runs (game API 6): the
    changed keys also go into that game with settings.set (T-modloader-openhod-api); a restart key can't."""
    lines, _ = _read(config_path(exe))
    data = _parse(lines)
    out = {}
    for k, v in (values or {}).items():
        if k not in SETTINGS:
            raise SettingsError("%s is not a setting this page knows" % k)
        want = None if v is None or v == "" else _coerce(SETTINGS[k], v)
        got = _lookup(data, k)
        same = got == want or (isinstance(want, (int, float)) and not isinstance(want, bool) and
                               isinstance(got, (int, float)) and not isinstance(got, bool) and float(got) == float(want))
        if not same:
            out[k] = want
    return out, sorted(k for k in out if SETTINGS[k].get("restart"))


def live_text(key, value):
    """A value as the game's settings.set takes it (the SDK's text form: true/false, a number, the text itself)."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return repr(value)
    return str(value)


PATH_KEYS = ("title.game_root", "title.update_root")   # (the data folders the install page sets; not on the page)


def write_paths(exe, paths):
    """Set [title] game_root / update_root ({key: folder text}, written as given: a relative one counts from the exe's
    folder). Same text handling as write()."""
    path = config_path(exe)
    lines, nl = _read(path)
    _parse(lines)
    for k, v in paths.items():
        if k not in PATH_KEYS:
            raise SettingsError("%s is not a data folder setting" % k)
        _set_line(lines, k, json.dumps(str(v)), {"title.game_root": "game_data_root", "title.update_root": "update_data_root"}[k])
    lines = _tidy(lines)
    data = _parse(lines)
    for k, v in paths.items():
        if _lookup(data, k) != str(v):
            raise SettingsError("the game's settings file is laid out in a way the Mod Loader can't safely change (%s)" % k)
    from hodlib import saveio
    tmp = "%s.%s.tmp" % (path, uuid.uuid4().hex[:6])
    try:
        with open(tmp, "w", encoding="utf-8", newline="") as f:
            f.write(nl.join(lines) + nl if lines else "")
        saveio.replace(tmp, path, keep_mark=True)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return sorted(paths)


def write_save_folder(exe, folder):
    """harmony.save_location = a folder's full path."""
    write(exe, {"harmony.save_location": os.path.abspath(folder)})


def first_setup(exe):
    """A first settings file (saves beside the game) when the copy has none."""
    path = config_path(exe)
    if os.path.exists(path):
        return False
    write(exe, {"harmony.save_location": "install"})
    return True


# ---------------------------------------------------------------- the save folder
def backup_saves(exe, dest_root, stamp=None):
    """Copy the effective save folder to dest_root/<stamp> (the game closed). -> the new folder."""
    src = effective_save_folder(exe)
    if not os.path.isdir(src):
        raise SettingsError("there is no save folder yet (%s)" % src)
    out = os.path.join(dest_root, stamp or time.strftime("%Y%m%d-%H%M%S"))
    shutil.copytree(src, out)
    return out


def copy_saves(src, dst):
    """After the save location changed: copy the old folder's files into the new one when that is empty or new, or holds only DLC,
    which stays. Whole or not at all: copied beside it first, so a copy that fails leaves no part that the next one would take for saves."""
    if not os.path.isdir(src):
        raise SettingsError("the old save folder (%s) is not there" % src)
    if os.path.abspath(src).lower() == os.path.abspath(dst).lower():
        raise SettingsError("the old and new folders are the same")
    from hodlib import saveio, saveplace
    if not saveplace.only_dlc(dst):
        raise SettingsError("the new folder (%s) already has files: nothing was copied" % dst)
    real, old = os.path.realpath(dst), os.path.realpath(src)
    if os.path.normcase(real).startswith(os.path.normcase(old).rstrip("\\/") + os.sep):
        raise SettingsError("the new folder (%s) is inside the old one: nothing was copied" % dst)
    tmp = "%s.copying-%s" % (real, uuid.uuid4().hex[:6])
    try:
        shutil.copytree(old, tmp)
        for d, _, names in os.walk(real) if os.path.isdir(real) else ():   # (the DLC there that the old folder lacks)
            to = os.path.join(tmp, os.path.relpath(d, real))
            os.makedirs(to, exist_ok=True)
            for n in names:
                if not os.path.lexists(os.path.join(to, n)):
                    shutil.copy2(os.path.join(d, n), os.path.join(to, n))
        aside = None
        if os.path.isdir(real) and os.listdir(real):
            aside = real + ".before-" + uuid.uuid4().hex[:6]
            os.rename(real, aside)
        elif os.path.isdir(real):
            os.rmdir(real)
        try:
            os.rename(tmp, real)
        except OSError:
            if aside:
                os.rename(aside, real)
            raise
        if aside:
            saveio.rmtree(aside, ignore_errors=True)
    finally:
        if os.path.isdir(tmp):
            saveio.rmtree(tmp, ignore_errors=True)
    return dst
