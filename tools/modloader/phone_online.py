"""Online play in OpenHoD's Android app (phone.py's commands online, online_start, online_match and online_drop; docs/research/F7_ONLINE.md section
5.2): the choice for one start, checked as the PC's Online window checks it, the game mods everyone in the room needs, and setting
this device's as a host's that refused them. Steam has no Android version, so there are room codes and direct play only. The game's screen
(OnlineLink.java) follows the running game and leaves what the page asks for in modloader/online_last.json: {"text": why the last
online game ended, "mods": the host's list when it was for the game mods}."""
import json
import os

from hodlib import modmatch
from modloader import forkonline, gamesettings, modrules, roomcodes

COMMANDS = ("online", "online_start", "online_match", "online_drop")
LAST = "online_last.json"


def _last(data):
    try:
        with open(os.path.join(data, LAST), encoding="utf-8") as f:
            v = json.load(f)
    except (OSError, ValueError):   # (nothing of the player's: gone or half written, there is nothing to say)
        return {}
    return v if isinstance(v, dict) else {}


def look(ml, cfg):
    s = ml.FORK_ONLINE.settings()
    on = [m for m in ml.HODMODS.list(cfg) if m.get("enabled")]
    codes = gamesettings.has_room_codes(ml.FORK_ONLINE.exe())
    return {"text": "", "name": s["name"], "port": s["port"], "router": s["upnp"], "codes": ml.FORK_ONLINE.codes.ask_now() if codes else roomcodes.OLD_BUILD,
            "way": ml.FORK_ONLINE.way(ml.FORK_ONLINE.saved()), "must": [r["title"] for r in ml._match_rows(cfg, on, ml.packages(cfg))]}


def start(ml, data, argument):
    """The game's options for one online start. The join string is not written down here."""
    req = json.loads(argument)
    if req.get("mode") not in ("code-host", "code-join", "ip-host", "ip-join"):
        raise forkonline.ChoiceError("choose whether to open a room or to join one")
    ch = forkonline.choice({k: req.get(k) for k in ("mode", "join", "name", "port")} | {"upnp": req.get("router") is not False and req["mode"] == "ip-host"})
    ml.FORK_ONLINE.remember(ch)
    if os.path.exists(os.path.join(data, LAST)):
        os.remove(os.path.join(data, LAST))
    return {"text": "", "args": forkonline.start_args(ch)}


def _here(text):
    return text.replace("this PC", "this device")


def match(ml, cfg, data, never, lacking):
    """This device's game mods as the host's list says. never(mod): why no phone can run it, or None. lacking(): the chapters in the
    game that need a mod which is off now, and which would keep the game from starting."""
    host = _last(data).get("mods")
    if not isinstance(host, str) or len(host.encode("utf-8")) > modmatch.MAX_TEXT:
        raise forkonline.ChoiceError("no host has refused this device for its game mods")
    mods = [dict(m, status="incompatible", reason=why) if why else m for m in ml.HODMODS.list(cfg) for why in [never(m)]]
    r = modrules.plan(host, mods, ml.game_data_dir(cfg), modrules.pack_rows(ml.packages(cfg), ml._level_uuid))
    notes = ml.HODMODS.apply(cfg, r["changes"], None, running=False) if r["changes"] else []
    lines = ["%s: %s." % (what, ", ".join(r[k])) for k, what in (("on", "Turned on"), ("set", "Settings changed"), ("off", "Turned off")) if r[k]]
    lines += ["%s: %s." % (c["title"], _here(c["why"])) for c in r["cant"]]
    left = [] if r["cant"] else lacking()
    lines += ["%s needs %s, which this host doesn't play with: take the chapter out under Mods first." % (t, " and ".join(off)) for t, off in left]
    lines.append("Your game mods match the host's now, but the game can't start before that" if left else "You can't join this host until that is solved" if r["cant"] else "Your game mods match the host's now: join again")
    if not r["cant"]:
        os.remove(os.path.join(data, LAST))
    return {"text": "\n".join(lines), "matched": not r["cant"], "notes": [_here(str(n)) for n in notes]}


def run(ml, cfg, data, command, argument, never, lacking):
    if command == "online_start":
        return start(ml, data, argument)
    if command == "online_match":
        return match(ml, cfg, data, never, lacking)
    if command == "online_drop":   # (what a host sent, phone_room.py)
        path = os.path.join(data, "host_files.hodlist")
        if os.path.exists(path):
            os.remove(path)
        return {"text": "The host's files were deleted."}
    return look(ml, cfg)
