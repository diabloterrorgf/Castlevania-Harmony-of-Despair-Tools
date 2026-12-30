"""The room server of OpenHoD's room codes (docs/research/OPENHOD_ROOM_CODE_INTERFACE.md): its address, what a code looks like, and
whether rooms can be opened now. The Mod Loader and the phone app only ask that; opening and joining is the game's."""
import http.client
import json
import os
import re
import urllib.error
import urllib.request

URL = "https://openhod-rooms.openhod.workers.dev"   # ("" would mean no server: room codes are "not ready yet". The game's own: src/online/room/server.h kRoomServer)
LETTERS = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
TIMEOUT = 3
MOVED = ""   # (where the server says it lives now: "The server moves"; for as long as this program runs)
NAME = re.compile(r"https://[a-z0-9.-]{4,200}")


def url():
    """The server's address without a slash at its end, "" for none. HOD_ROOM_SERVER is the tests'; as in the game, anything but
    https is only taken on this PC."""
    u = (os.environ.get("HOD_ROOM_SERVER") or URL).rstrip("/")
    return u if re.match(r"^(https://[^/\s]+|http://127\.0\.0\.1:\d+)", u) else ""


def ready():
    return bool(url())


def plain_code(text):
    """The 12 characters of a room code in any spelling, None when it isn't one."""
    s = re.sub(r"[\s\-\u2010-\u2014]", "", str(text or "")).upper().translate(str.maketrans("ILOU", "110V"))
    return s if len(s) == 12 and all(c in LETTERS for c in s) else None


def shown_code(text):
    """K7QM-4XTR-9BHD; None when it isn't one."""
    s = plain_code(text)
    return s and "-".join(s[i:i + 4] for i in range(0, 12, 4))


def can_ask():
    """Whether this Python can open an encrypted connection. The phone app's can't: its package leaves the module out (android_app.py)."""
    try:
        import _ssl  # noqa: F401
        return True
    except ImportError:
        return False


def _ask(base, open_):
    """{"word": "" when rooms can be opened, else the interface's word (section 6), "until": unix seconds or 0}. Takes seconds."""
    try:
        with open_(urllib.request.Request(base + "/v1/status", headers={"User-Agent": "OpenHoD-tools"}), timeout=TIMEOUT) as r:
            v = json.loads(r.read(4096).decode("utf-8"))
        rooms, until, move = v["rooms"], v.get("until"), v.get("move")
    except urllib.error.HTTPError as e:   # (one without the server's own word is Cloudflare's, when the day is used up: down)
        word = (e.headers or {}).get("X-HoD-Error", "")
        return {"word": word if word in ("limit", "down", "slow_down", "too_old") else "down", "until": 0}
    except OSError:
        return {"word": "unreachable", "until": 0}
    except (ValueError, KeyError, TypeError, http.client.HTTPException):
        return {"word": "down", "until": 0}
    return {"word": {"open": "", "limit": "limit"}.get(rooms, "down") if isinstance(rooms, str) else "down",
            "until": until if type(until) is int and 0 < until < 1 << 33 else 0, "move": move}


def status(open_=urllib.request.urlopen):
    """{"word", "until"} as _ask says them, from where the server lives now. It may send us on once, to an https name and nothing else;
    from the new address no further. Where nobody can ask (can_ask) nothing is said against room codes: the game asks by itself, over
    the system's own encryption, and says what is wrong."""
    global MOVED
    if (MOVED or url()).startswith("https") and not can_ask():
        return {"word": "", "until": 0}
    v = _ask(MOVED or url(), open_)
    to = v.pop("move", None)
    if not MOVED and isinstance(to, str) and NAME.fullmatch(to):
        MOVED = to
        v = _ask(MOVED, open_)
        v.pop("move", None)
    return v
