"""Online play on the OpenHoD fork (F7, docs/research/F7_ONLINE.md §8-9): the Mod Loader side.

The fork's own online (Steam lobbies and direct IP through GameNetworkingSockets) is chosen here before the start and
passed for that start only, on the command line (never written into the game's settings file):
  --hod.online=off|code-host|code-join|steam-host|steam-join|ip-host|ip-join   --hod.join=<room code>|<steam lobby id>|<ip:port#key>
  --hod.port=<n>   --hod.upnp=true|false   --hod.name=<name>   --hod.ipjoin=true (a Steam host that also takes IP joiners)
Once the game runs it owns Steam and the network; the Mod Loader follows it over the live link, the named pipe
\\\\.\\pipe\\hodfork-<instance> (OPENHOD_LAUNCHER_SPEC.md §3.3): JSON lines both ways, the loader's first line is
{"hello": HOD_LAUNCH_ID}. The game sends its online state (mode, join string, lobby, members), notices and admission
refusals; the loader sends {"leave": true}.

OpenHoD only: online play in other builds isn't set up from here (the rooms for HarmonyRecomp v0.6.0 were taken out, 2026-12-26).
Instances 2-6 on one PC join instance 1's game by direct IP, each listening on its own port (LOBBY_BASE + n)."""
import base64
import binascii
import ctypes
import ipaddress
import json
import os
import re
import sys
import threading
import time

from hodlib import modmatch, roomserver
from modloader import gamesettings, roomcodes

MODES = ("off", "code-host", "code-join", "steam-host", "steam-join", "ip-host", "ip-join")
HOSTS = ("code-host", "steam-host", "ip-host")
WAYS = ("code", "steam", "ip")   # (what the page offers, in this order; a build without room codes: the last two)
LOBBIES = ("friends", "private", "public")   # (--hod.lobby: a Steam host's lobby type, default friends)
DEFAULT_PORT = 47661          # (the game's own default, hod.port; instances 2-6 use instances.LOBBY_BASE + n)
NAME_MAX = 15                 # (an Xbox gamertag's length: the game derives its gamertag from it)
PIPE = r"\\.\pipe\hodfork-%d"
SETTINGS = "forkonline.json"  # (loader_data: the last name, port and UPnP choice; never the join key. A build with the
#                               game's Online page keeps them in the game's own file: ForkOnline.settings)

_KEY_RE = re.compile(r"^[A-Z2-7]{16,64}$")       # (base32 of the host's 128-bit join key: 26 characters)
_LOBBY_RE = re.compile(r"^[0-9]{15,20}$")         # (a Steam lobby's SteamID64)


class ChoiceError(ValueError):
    pass


# ---------------------------------------------------------------- the choice and its command line
def parse_join(text):
    """A direct-IP join string, `ip:port#key` (IPv6 in brackets) -> (host, port, key). ChoiceError when it isn't one."""
    s = "".join(str(text or "").split())
    if "#" not in s:
        raise ChoiceError("this is not a whole direct code (its key is missing): it looks like 1.2.3.4:47661#ABCD…; copy the whole "
                          "line the host sees")
    addr, key = s.rsplit("#", 1)
    key = key.upper()
    if not _KEY_RE.match(key):
        raise ChoiceError("the direct code's key (after #) is not right: copy the whole line the host sees")
    if addr.startswith("["):
        host, sep, port = addr[1:].partition("]:")
        if not sep:
            raise ChoiceError("the direct code's address is not right: an IPv6 address is written [address]:port")
        try:
            ipaddress.IPv6Address(host)
        except ValueError:
            raise ChoiceError("the direct code's address (%s) is not an IPv6 address" % host) from None
    else:
        host, sep, port = addr.rpartition(":")
        if not sep:
            raise ChoiceError("the direct code has no port: it looks like 1.2.3.4:47661#ABCD…")
        try:
            ipaddress.IPv4Address(host)
        except ValueError:
            raise ChoiceError("the direct code's address (%s) is not an IP address like 1.2.3.4" % (host or "empty")) from None
    p = _port(port, "the direct code's port")
    return host, p, key


def kind_of(text):
    """Which of the three a host sent: "code", "steam", "ip", or "" (forkonline.js kindOf and RoomCodes.java say the same)."""
    s = "".join(str(text or "").split())
    return "ip" if any(c in s for c in "#:.") else "steam" if _LOBBY_RE.match(s) else "code" if roomserver.plain_code(s) else ""


def join_text(host, port, key):
    return "%s:%d#%s" % ("[%s]" % host if ":" in host else host, port, key)


def _port(v, what="the port"):
    try:
        p = int(str(v).strip())
    except (TypeError, ValueError):
        raise ChoiceError("%s must be a number (1024-65535)" % what) from None
    if not 1024 <= p <= 65535:
        raise ChoiceError("%s must be 1024-65535" % what)
    return p


def clean_name(v):
    name = " ".join(str(v or "").split())
    name = "".join(c for c in name if c.isprintable() and c not in "\"\\")
    if not name:
        raise ChoiceError("enter your own name: it is the one the others see")
    if not name.isascii():   # (as the game's own page and Game settings: the file would keep another name than this start shows)
        raise ChoiceError("your own name can have only plain letters (no accents), digits and signs for now")
    if len(name) > NAME_MAX:
        raise ChoiceError("the player name is %d characters: %d at most" % (len(name), NAME_MAX))
    return name


def choice(req):
    """A start's online choice from the page's request -> {mode, join, port, upnp, name} (only what the mode uses).
    ChoiceError with the reason when something is missing or wrong."""
    mode = str(req.get("mode") or "off")
    if mode not in MODES:
        raise ChoiceError("no such online mode: %s" % mode)
    out = {"mode": mode}
    if mode == "off":
        return out
    if mode.startswith("steam-") and os.name != "nt" and not sys.platform.startswith("linux"):
        raise ChoiceError("Steam rooms are not available on this system: use a direct code")
    if mode.startswith("code-") and not roomserver.url():
        raise ChoiceError("room codes are not ready yet: use a Steam room or a direct code")
    if mode == "code-join":
        out["join"] = roomserver.shown_code(req.get("join"))
        if not out["join"]:
            raise ChoiceError("this is not a whole room code: it looks like K7QM-4XTR-9BHD; copy the whole code the host sees")
    if mode == "steam-join":
        lobby = "".join(str(req.get("join") or "").split())
        # (required: a running game can't wait for an invite, its online is decided at the start; F7.4 refuses
        # steam-join without one and plays offline. An invite that comes while it runs is a notice in the game)
        if not _LOBBY_RE.match(lobby):
            raise ChoiceError("enter the host's room number (a long number, digits only; the host sees it in the Online "
                              "window and on the game's Online page)")
        out["join"] = lobby
    if mode == "ip-join":
        out["join"] = join_text(*parse_join(req.get("join")))
    if mode.startswith("ip-") or (mode == "steam-host" and req.get("ip_joiners") is True):
        # (a Steam host takes IP joiners only with --hod.ipjoin=true, listening on --hod.port: F7_ONLINE.md §9)
        if mode == "steam-host":
            out["ipjoin"] = True
        out["port"] = _port(req.get("port") if req.get("port") not in (None, "") else DEFAULT_PORT)
    if mode.startswith(("ip-", "code-")):
        out["name"] = clean_name(req.get("name"))
    if mode == "steam-host":   # (who can find the lobby: friends by default, --hod.lobby; F7_ONLINE.md §8)
        lobby = str(req.get("lobby") or "friends")
        if lobby not in LOBBIES:
            raise ChoiceError("who can join is friends, private or public")
        out["lobby"] = lobby
    if mode.startswith("steam-") and req.get("name_from") is not None:   # (the page's, for a build whose file keeps them: remember)
        if req["name_from"] not in ("steam", "own"):
            raise ChoiceError("the name shown is the Steam name or your own")
        out.update(name_from=req["name_from"], steam_direct=req.get("steam_direct") is True)
        if out["name_from"] == "own":
            out["name"] = clean_name(req.get("name"))
    if mode == "ip-host" or "port" in out and mode == "steam-host":
        out["upnp"] = req.get("upnp") is not False
    elif mode == "ip-join":
        out["upnp"] = req.get("upnp") is True   # (a joiner maps its port only when asked: hosts default to on, §8)
    return out


def start_args(ch):
    """The --hod.* command-line arguments of one start (F7_ONLINE.md §8). Offline: none (the game's default)."""
    if not ch or ch.get("mode", "off") == "off":
        return []
    out = ["--hod.online=" + ch["mode"]]
    if ch.get("lobby"):
        out.append("--hod.lobby=" + ch["lobby"])
    if ch.get("ipjoin"):
        out.append("--hod.ipjoin=true")
    if ch.get("join"):
        out.append("--hod.join=" + ch["join"])
    if "port" in ch:
        out.append("--hod.port=%d" % ch["port"])
    if "upnp" in ch:
        out.append("--hod.upnp=" + ("true" if ch["upnp"] else "false"))
    if ch.get("name"):
        out.append("--hod.name=" + ch["name"])
    return out


OFF_ARGS = ["--hod.online=off"]   # (a start that stays offline whatever the game's Online page has saved)


def saved_choice(saved):
    """What a plain start of the game does by its saved online.* settings (gamesettings.saved_online), as a choice: a start this
    Mod Loader makes without --hod.*, which the game decides by itself (src/online/game/launch.cpp). {"mode": "off"} for none."""
    play = (saved or {}).get("play", "off")
    if play not in ("code", "steam", "direct"):
        return {"mode": "off"}
    name = saved["name"] or "Player"
    if play == "code":
        return {"mode": "code-host", "name": name, "saved": True}
    if play == "direct":
        return {"mode": "ip-host", "port": saved["port"], "upnp": saved["router"], "name": name, "saved": True}
    out = {"mode": "steam-host", "lobby": saved["who"], "saved": True}
    if saved["direct_too"]:
        out.update(ipjoin=True, port=saved["port"], upnp=saved["router"])
    return out


ENV_KEYS = ("HOD_ONLINE", "HOD_JOIN", "HOD_PORT", "HOD_NAME")


def start_env(ch, env):
    """The same choice as game variables, for the fork's F7.2 builds that read only these (IP modes; vnet.h
    OptionsFromEnvironment) until F7.4 parses --hod.*: HOD_ONLINE, HOD_JOIN, HOD_PORT, HOD_NAME. Any left over from
    the env given are taken away first (an instance copies Play's). -> env, changed in place."""
    for k in ENV_KEYS:
        env.pop(k, None)
    if ch and ch.get("mode") in ("ip-host", "ip-join"):
        env["HOD_ONLINE"] = ch["mode"]
        if ch.get("join"):
            env["HOD_JOIN"] = ch["join"]
        env["HOD_PORT"] = str(ch["port"])
        env["HOD_NAME"] = ch["name"]
    return env


def strip_args(cmd):
    """A command line without any --hod.online/join/port/upnp/name (Start Instance copies Play's command)."""
    return [a for a in cmd if not a.startswith(("--hod.online=", "--hod.join=", "--hod.port=", "--hod.upnp=",
                                                "--hod.name=", "--hod.ipjoin=", "--hod.lobby="))]


def instance_name(name, n):
    """Instance n's player name: the player's own with " n", cut to fit."""
    tail = " %d" % n
    return (name or "Player")[:NAME_MAX - len(tail)].rstrip() + tail


def instance_choice(play, play_state, n, port):
    """Instance n's (2-6) online choice from instance 1's: it joins the same game by direct IP, listening on its own
    port. (choice or None, note): None = offline, with the reason in note."""
    mode = (play or {}).get("mode", "off")
    if mode == "off":
        return None, "instance 1 plays offline: start it online (Online…) and the instances join its game"
    if mode.startswith("code-"):   # (everyone in such a room links through the relay: the instances join it by its code too)
        code = roomserver.shown_code(play.get("join") if mode == "code-join" else (play_state or {}).get("join"))
        if not code:
            return None, "instance 1's game hasn't got its room code yet: wait until it is online, then start the instance"
        # (such a room opens no port, but the game names its player id's file by it: with instance 1's port they would be the same
        # player, and the host refuses the second: src/online/game/startup.cpp)
        return {"mode": "code-join", "join": code, "port": port, "name": instance_name(play.get("name") or "Player", n)}, ""
    if mode == "ip-join":   # (instance 1 joined someone: the instances join the same host)
        target = play["join"]
    else:   # (instance 1 hosts: its own join string, from its pipe; on this PC it is reached by loopback)
        js = (play_state or {}).get("join")
        if not js:
            if mode.startswith("steam-") and (mode == "steam-join" or not play.get("ipjoin")):
                return None, ("instance 1 plays over Steam, and one Steam account can't be in a game twice: the "
                              "instances join by direct code only when instance 1 hosts with \"Direct\" on")
            return None, "instance 1's game hasn't reported its direct code yet: wait until it is online, then start the instance"
        try:
            _host, p, key = parse_join(js)
        except ChoiceError:
            return None, "instance 1's game reported a direct code the Mod Loader can't read (%s)" % js
        # (its code names the router's port, which may be another one; on this PC the port the game itself listens on counts)
        target = join_text("127.0.0.1", play_state.get("port") or play.get("port") or p, key)
    name = instance_name((play or {}).get("name") or "Player", n)
    return {"mode": "ip-join", "join": target, "port": port, "upnp": False, "name": name}, ""


# ---------------------------------------------------------------- the live link (named pipe, the game is the server)
class _Win:
    """The Win32 calls the pipe client needs (ctypes, no pywin32). The handle is opened OVERLAPPED and every ReadFile and
    WriteFile has its own OVERLAPPED and event: with a synchronous handle, Windows serialises all I/O on it, so a write
    of a big line waiting for the game to read would also block this side's reads, while the game (which writes big
    lines without reading meanwhile) waits for us to read: a stall, and the game drops the link after 1 s. Now reads
    (only what PeekNamedPipe says has arrived) and writes never wait on each other."""
    GENERIC_RW = 0xC0000000
    OPEN_EXISTING = 3
    FILE_FLAG_OVERLAPPED = 0x40000000
    INVALID = ctypes.c_void_p(-1).value
    ERROR_PIPE_BUSY = 231
    ERROR_IO_PENDING = 997
    WRITE_TIMEOUT_MS = 30000   # (a write the game doesn't take for 30 s: the link is treated as broken)

    def __init__(self):
        from ctypes import wintypes as w

        class OVERLAPPED(ctypes.Structure):
            _fields_ = [("Internal", ctypes.c_void_p), ("InternalHigh", ctypes.c_void_p), ("Offset", w.DWORD),
                        ("OffsetHigh", w.DWORD), ("hEvent", w.HANDLE)]
        self.OVERLAPPED = OVERLAPPED
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        self.k = k
        k.CreateFileW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, ctypes.c_void_p, w.DWORD, w.DWORD, w.HANDLE]
        k.CreateFileW.restype = w.HANDLE
        k.PeekNamedPipe.argtypes = [w.HANDLE, ctypes.c_void_p, w.DWORD, ctypes.c_void_p, ctypes.POINTER(w.DWORD), ctypes.c_void_p]
        k.PeekNamedPipe.restype = w.BOOL
        k.ReadFile.argtypes = [w.HANDLE, ctypes.c_void_p, w.DWORD, ctypes.POINTER(w.DWORD), ctypes.c_void_p]
        k.ReadFile.restype = w.BOOL
        k.WriteFile.argtypes = [w.HANDLE, ctypes.c_void_p, w.DWORD, ctypes.POINTER(w.DWORD), ctypes.c_void_p]
        k.WriteFile.restype = w.BOOL
        k.CreateEventW.argtypes = [ctypes.c_void_p, w.BOOL, w.BOOL, w.LPCWSTR]
        k.CreateEventW.restype = w.HANDLE
        k.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
        k.WaitForSingleObject.restype = w.DWORD
        k.GetOverlappedResult.argtypes = [w.HANDLE, ctypes.c_void_p, ctypes.POINTER(w.DWORD), w.BOOL]
        k.GetOverlappedResult.restype = w.BOOL
        k.CancelIoEx.argtypes = [w.HANDLE, ctypes.c_void_p]
        k.CancelIoEx.restype = w.BOOL
        k.CloseHandle.argtypes = [w.HANDLE]
        k.CloseHandle.restype = w.BOOL
        self.w = w

    def open(self, name):
        h = self.k.CreateFileW(name, self.GENERIC_RW, 0, None, self.OPEN_EXISTING, self.FILE_FLAG_OVERLAPPED, None)
        if h in (None, self.INVALID):
            return None
        return h

    def avail(self, h):
        n = self.w.DWORD(0)
        if not self.k.PeekNamedPipe(h, None, 0, None, ctypes.byref(n), None):
            raise OSError(ctypes.get_last_error(), "the game closed the link")
        return n.value

    def _io(self, fn, h, buf, n, wait_ms):
        """One overlapped ReadFile/WriteFile with its own event -> bytes done. Raises OSError (link closed, timeout)."""
        ev = self.k.CreateEventW(None, True, False, None)
        if not ev:
            raise OSError(ctypes.get_last_error(), "no event for the pipe")
        ov = self.OVERLAPPED()
        ov.hEvent = ev
        got = self.w.DWORD(0)
        try:
            if not fn(h, buf, n, None, ctypes.byref(ov)):
                if ctypes.get_last_error() != self.ERROR_IO_PENDING:
                    raise OSError(ctypes.get_last_error(), "the game closed the link")
                if self.k.WaitForSingleObject(ev, wait_ms) != 0:   # (timeout)
                    self.k.CancelIoEx(h, ctypes.byref(ov))
                    self.k.GetOverlappedResult(h, ctypes.byref(ov), ctypes.byref(got), True)
                    raise OSError(0, "the game did not take the data for %d s" % (wait_ms // 1000))
            if not self.k.GetOverlappedResult(h, ctypes.byref(ov), ctypes.byref(got), True):
                raise OSError(ctypes.get_last_error(), "the game closed the link")
            return got.value
        finally:
            self.k.CloseHandle(ev)

    def read(self, h, n):
        buf = ctypes.create_string_buffer(n)
        got = self._io(self.k.ReadFile, h, buf, n, 0xFFFFFFFF)   # (data is there: PeekNamedPipe said so)
        return buf.raw[:got]

    def write(self, h, data):
        done = 0
        while done < len(data):
            chunk = data[done:]
            buf = ctypes.create_string_buffer(chunk, len(chunk))
            done += self._io(self.k.WriteFile, h, buf, len(chunk), self.WRITE_TIMEOUT_MS)

    def close(self, h):
        self.k.CloseHandle(h)


class _Sock:
    """The same calls on a Unix-domain socket: the game's link off Windows, and on Windows for a start with
    HOD_IPC=socket (openhodapi.address). Its folder must be this user's alone, as for the game API."""
    WRITE_TIMEOUT = 30.0

    def __init__(self):
        self.why = ""   # (why the last open failed for good: another user's folder)

    def open(self, path):
        from hodlib import openhodapi
        try:
            s = openhodapi._open_unix(path, 0)
        except PermissionError as e:
            self.why = str(e)
            return None
        except OSError:   # (not served yet)
            return None
        self.why = ""
        s.settimeout(self.WRITE_TIMEOUT)
        return s

    def avail(self, s):
        import select
        import socket
        try:
            if not select.select([s], [], [], 0)[0]:
                return 0
            n = len(s.recv(65536, socket.MSG_PEEK))
        except ValueError as e:   # (closed here meanwhile)
            raise OSError(0, str(e)) from None
        if not n:
            raise OSError(0, "the game closed the link")
        return n

    def read(self, s, n):
        return s.recv(n)

    def write(self, s, data):
        s.sendall(data)

    def close(self, s):
        s.close()


class PipeClient:
    """One running game's live link. A thread connects to \\\\.\\pipe\\hodfork-<n>, or off Windows to its Unix-domain
    socket (openhodapi.address; retrying while the game starts),
    says hello with the start's HOD_LAUNCH_ID, then keeps the game's latest online state, its notices and refusals.
    alive(): whether that game's process still runs (the thread ends with it)."""
    POLL = 0.05
    RETRY = 0.5
    NOTICES = 30
    MAX_LINE = 1 << 20
    CTL_MAX = 256 * 1024   # (one control message: F7_ONLINE.md §9 item 6)
    _PEER = re.compile(r"^[0-9a-fA-F]{16}$")

    def __init__(self, n, launch_id, alive, name=None, win=None):
        self.n, self.launch_id, self.alive = int(n), launch_id, alive
        self.on_ctl = None       # (peer, bytes): a control message from a member (the pipe thread; never under self.lock)
        self.on_ctlfail = None   # (to): the game could not deliver a message to `to`
        from hodlib import openhodapi
        kind, addr = openhodapi.address("hodfork", self.n)
        self.name = name or addr
        self.win = win or (_Win() if kind == "pipe" else _Sock())
        self.lock = threading.Lock()    # (the state below; never held across a pipe write or a callback)
        self.wlock = threading.Lock()   # (one write at a time: a big line may wait for the game to read, and the reader
        #                                  thread must keep draining meanwhile, or both sides stall: F7_ONLINE.md §9)
        self._ctlq = None               # (set by start(): ctl callbacks run on their own thread, never the reader's)
        self.h = None
        self.connected = False
        self.ended = False
        self.online = {}
        self.notices = []
        self.refused = ""
        self.host_mods = None
        self.error = ""
        self._stop = threading.Event()
        self.thread = threading.Thread(target=self._run, name="hodfork-pipe-%d" % self.n, daemon=True)

    def start(self):
        import queue
        self._ctlq = queue.Queue()
        threading.Thread(target=self._ctl_worker, name="hodfork-ctl-%d" % self.n, daemon=True).start()
        self.thread.start()
        return self

    def _ctl_worker(self):
        while True:
            fn, arg = self._ctlq.get()
            if fn is None:
                return
            try:
                fn(arg)
            except Exception:  # noqa: BLE001  (a failing callback never stops the others)
                pass

    def stop(self):
        self._stop.set()
        if self._ctlq is not None:
            self._ctlq.put((None, None))

    def view(self):
        with self.lock:
            return {"connected": self.connected, "ended": self.ended, "online": dict(self.online),
                    "notices": list(self.notices[-10:]), "refused": self.refused, "error": self.error,
                    "mods_differ": self.host_mods is not None}

    def send(self, obj):
        """One message to the game. False when the link isn't up."""
        data = (json.dumps(obj, separators=(",", ":")) + "\n").encode("utf-8")
        with self.lock:
            h = self.h
            if h is None or not self.connected:
                return False
        try:
            with self.wlock:   # (not self.lock: handle() on the reader thread needs that while this write waits)
                self.win.write(h, data)
            return True
        except OSError as e:
            with self.lock:
                self.error = "the link to the game closed (%s)" % e
            return False

    def send_ctl(self, to, data):
        """A control message for a member's Mod Loader (`to`: its 16-hex peer id, or "all"): 1 B to 256 KB. False when
        it can't go (bad size or address, no link)."""
        to = str(to)
        if not isinstance(data, (bytes, bytearray)) or not 1 <= len(data) <= self.CTL_MAX or \
                not (to == "all" or self._PEER.match(to)):
            return False
        return self.send({"ctl": to + ":" + base64.b64encode(bytes(data)).decode("ascii")})

    def _note(self, text):
        self.notices.append({"time": time.strftime("%H:%M:%S"), "text": str(text)})
        del self.notices[:-self.NOTICES]

    def handle(self, msg):
        """One message from the game (also used by the tests)."""
        if not isinstance(msg, dict):
            return
        try:
            self._ctl(msg)
        except Exception:  # noqa: BLE001  (a bad line from the game never stops the link)
            pass
        with self.lock:
            if isinstance(msg.get("online"), dict):
                self.online = msg["online"]
            if msg.get("notice"):
                self._note(msg["notice"])
            if isinstance(msg.get("mods_differ"), str) and len(msg["mods_differ"]) <= modmatch.MAX_TEXT:
                self.host_mods = msg["mods_differ"]   # (the host refused this player for its game mods: the host's list)
            if msg.get("refused"):
                self.refused = str(msg["refused"])
                self._note("refused: %s" % self.refused)

    def _dispatch(self, fn, arg):
        if self._ctlq is not None:
            self._ctlq.put((fn, arg))
        else:
            fn(arg)

    def _ctl(self, msg):
        """{"ctl": "<from>:<base64>"} -> on_ctl(from, bytes); {"ctlfail": "<to>"} -> on_ctlfail(to). Outside the lock:
        the callbacks send (acks) through this client."""
        v = msg.get("ctl")
        if isinstance(v, str):
            peer, sep, b64 = v.partition(":")
            if sep and self._PEER.match(peer) and self.on_ctl is not None:
                try:
                    data = base64.b64decode(b64, validate=True)
                except (binascii.Error, ValueError):
                    return
                if data:
                    self._dispatch(lambda a: self.on_ctl(*a), (peer.lower(), data))
        f = msg.get("ctlfail")
        if isinstance(f, str) and (f == "all" or self._PEER.match(f)):
            if self.on_ctlfail is not None:
                self._dispatch(self.on_ctlfail, f.lower())
            else:
                with self.lock:
                    self._note("a message to another player did not get through")

    def _run(self):
        buf = b""
        try:
            while not self._stop.is_set():
                if self.h is None:
                    if not self.alive():
                        return
                    h = self.win.open(self.name)
                    if h is None:
                        with self.lock:
                            self.error = getattr(self.win, "why", "") or self.error
                        self._stop.wait(self.RETRY)
                        continue
                    with self.lock:
                        self.h = h
                        try:
                            self.win.write(h, (json.dumps({"hello": self.launch_id}) + "\n").encode("utf-8"))
                            self.connected = True
                            self.error = ""
                        except OSError as e:
                            self.error = "the game refused the link (%s)" % e
                            self.win.close(h)
                            self.h = None
                            self.connected = False
                    if self.h is None:
                        self._stop.wait(self.RETRY)
                    continue
                try:
                    n = self.win.avail(self.h)
                    if n:
                        buf += self.win.read(self.h, min(n, 65536))
                except OSError:
                    with self.lock:   # (the game closed its end: it ended, refused the hello, or went offline by Restart now)
                        self.online = {}
                        self.win.close(self.h)
                        self.h = None
                        self.connected = False
                    if not self.alive():
                        return
                    self._stop.wait(self.RETRY)
                    continue
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    try:
                        self.handle(json.loads(line.decode("utf-8")))
                    except (ValueError, UnicodeDecodeError):
                        pass
                if len(buf) > self.MAX_LINE:
                    buf = b""
                if not n:
                    self._stop.wait(self.POLL)
        finally:
            with self.lock:
                if self.h is not None:
                    self.win.close(self.h)
                    self.h = None
                self.connected = False
                self.ended = True


class LateLink(PipeClient):
    """An offline start of a build with the game's Online page: "Restart now" there can take the same game online, and its pipe
    comes then. Until it is there the game counts as offline."""

    def view(self):
        v = super().view()
        if not v["connected"]:
            v.update(online={}, error="", offline=True)
        return v


class NoLink:
    """An offline fork start: the game opens no pipe (F7.4 serves it only for an online mode), so there is nothing to
    connect to; it only says whether the game still runs."""

    def __init__(self, alive):
        self.alive = alive

    def start(self):
        return self

    def stop(self):
        pass

    def send(self, obj):
        return False

    def send_ctl(self, to, data):
        return False

    def view(self):
        return {"connected": False, "ended": not self.alive(), "online": {}, "notices": [], "refused": "", "mods_differ": False,
                "error": "", "offline": True}


# ---------------------------------------------------------------- per running game
class ForkOnline:
    """The fork's online starts from this Mod Loader: the choice waiting for the next Start, and each started game's
    choice and live link (instance number -> {choice, client})."""

    def __init__(self, load, store, client_factory=PipeClient, game=None, log=None, exe=None, late_factory=LateLink, codes=None):
        self._load, self._store = load, store
        self.exe = exe or (lambda: None)   # (the game in Settings: its file has the settings when it has an Online page)
        self.late_factory = late_factory
        self.codes = codes or roomcodes.Status()   # (whether room codes can be used now)
        self.game = game   # (setup, export_list, check_list, share_dir: forkroom.py; None = no room features)
        self.log = log or (lambda m: None)
        self.client_factory = client_factory
        self.lock = threading.Lock()
        self.pending = None   # (the choice the next Play uses: set by "Start the game online", used once)
        self.games = {}

    def _old(self):
        s = self._load(SETTINGS, {}) or {}
        return {"name": str(s.get("name") or ""), "port": int(s.get("port") or DEFAULT_PORT),
                "upnp": s.get("upnp") is not False}

    def saved(self):
        """The game's own online.* settings (gamesettings.saved_online), None for a build without the Online page. What this Mod
        Loader kept before moves over once, into those the file doesn't have."""
        exe = self.exe()
        s = gamesettings.saved_online(exe)
        if s is None:
            return None
        old = self._load(SETTINGS, {})   # (the default says what the file has to hold: with None a good one counts as damaged)
        if old and "name" in old and not old.get("moved"):   # (a file with only the last way has nothing to move)
            v = self._old()
            keep = {"name": gamesettings.clean_name(v["name"]), "port": v["port"], "router": v["upnp"]}
            keep = {k: x for k, x in keep.items() if k not in s["set"] and x != s[k] and not (k == "port" and x < 1024)}
            if self._write(exe, keep):
                self._store(SETTINGS, dict(old, moved=True))
                s = gamesettings.saved_online(exe) or s
        return s

    def _write(self, exe, values):
        if not values:
            return True
        try:
            gamesettings.write(exe, {"online." + k: v for k, v in values.items()})
        except (gamesettings.SettingsError, OSError) as e:   # (a start is never refused for it)
            self.log("the online settings were not saved in the game's file: %s" % e)
            return False
        return True

    def way(self, s):
        """The way to play online the page starts with: the player's own last choice, here or in the game; else the first there is."""
        old = (self._load(SETTINGS, {}) or {}).get("way") or {"direct": "ip"}.get((s or {}).get("play"), (s or {}).get("play"))
        ways = WAYS if gamesettings.has_room_codes(self.exe()) and self.codes.url() else WAYS[1:]
        return old if old in ways else ways[0]

    def settings(self):
        """What the page's fields start with."""
        s = self.saved()
        if s is None:
            return self._old()
        return {"name": s["name"], "port": s["port"], "upnp": s["router"], "lobby": s["who"], "ip_joiners": s["direct_too"],
                "play": s["play"], "steam_direct": s["steam_direct"], "name_from": s["name_from"]}

    def plain(self):
        """What a plain Start does: the saved choice of a build with the Online page, else offline."""
        return saved_choice(self.saved())

    def off_args(self):
        """What keeps a start of this game offline whatever is saved: nothing for a build that saves nothing."""
        return list(OFF_ARGS) if gamesettings.has_online_page(self.exe()) else []

    def remember(self, ch):
        """Keep the choice for the page's next visit (never the join string or key). With the game's Online page: in its file, for
        the game's page too. What decides who gets in (Play online, who can join, Direct) stays as it is: that is one start's choice,
        and a later plain Start must not open a room to more people because of it. The Steam route and which name is shown the game
        reads only there, so a start that asks for others than it could keep is refused (RuntimeError)."""
        way = ch.get("mode", "off").partition("-")
        if way[0] in WAYS and way[2] == "host":   # (which way a joiner goes is the host's choice)
            kept = self._load(SETTINGS, {}) or {}
            if kept.get("way") != way[0]:
                self._store(SETTINGS, dict(kept, way=way[0]))
        s = self.saved()
        steam = {k: ch[k] for k in ("steam_direct", "name_from") if k in ch}
        if s is None and steam:
            raise RuntimeError("the game was not started: its settings file can't be read, so the Steam route can't be set")
        if s is not None:
            values = {}
            if ch.get("name"):
                values["name"] = gamesettings.clean_name(ch["name"])
            if "port" in ch and ch["port"] >= 1024:
                values["port"] = ch["port"]
            if ch.get("mode") in HOSTS and "upnp" in ch:
                values["router"] = ch["upnp"]
            values.update(steam)
            values = {k: v for k, v in values.items() if v != s[k]}
            if not self._write(self.exe(), values) and (any(k in values for k in steam) or steam.get("name_from") == "own" and "name" in values):
                raise RuntimeError("the game was not started: the Steam route and the name shown could not be saved in its settings file")
            return
        if not ch.get("mode", "off").startswith("ip-"):
            return
        s = self._old()
        s.update({k: v for k, v in (self._load(SETTINGS, {}) or {}).items() if k == "way"}, name=ch["name"], port=ch["port"])
        if ch["mode"] == "ip-host":
            s["upnp"] = ch["upnp"]
        self._store(SETTINGS, s)

    def arm(self, ch):
        with self.lock:
            self.pending = ch

    def take(self):
        """The choice for the Start being made now (then cleared: a plain Play starts offline)."""
        with self.lock:
            ch, self.pending = self.pending, None
        return ch or {"mode": "off"}

    def started(self, n, ch, launch_id, alive):
        """Instance n's game was started with ch: follow its live link (every fork start has one, online or not)."""
        old = self.games.get(int(n))
        if old:
            old["client"].stop()
            if old.get("room"):
                old["room"].stop()
        if (ch or {}).get("mode", "off") == "off":   # (the game serves its pipe only for an online start: F7.4)
            client = self.late_factory(int(n), launch_id, alive).start() if self.off_args() else NoLink(alive)
        else:
            client = self.client_factory(int(n), launch_id, alive).start()
        room = None
        if self.game and not isinstance(client, NoLink):   # (F7.5: setups and the host's files over the control channel)
            from modloader import forkroom
            room = forkroom.ForkRoom(client, self.game, lambda m, n=int(n): self.log("[instance %d] %s" % (n, m)))
            client.on_ctl, client.on_ctlfail = room.on_ctl, room.on_ctlfail
            room.start()
        self.games[int(n)] = {"choice": dict(ch or {"mode": "off"}), "client": client, "since": time.time(), "room": room}

    def _room(self, n):
        g = self.games.get(int(n))
        if not g or not g.get("room"):
            raise RuntimeError("the game isn't linked to the Mod Loader (start it online from here, and wait until it runs)")
        return g["room"]

    def set_share(self, n, on):
        """The host's switch: players may download its chapters and game mods (this game only)."""
        self._room(n).set_share(on)

    def fetch(self, n=1):
        """A player asks the host for its files."""
        self._room(n).fetch()

    def recheck(self):
        """This player's setup changed: every room looks at it at its next tick."""
        for g in list(self.games.values()):
            if g.get("room"):
                g["room"].recheck()

    def play(self):
        g = self.games.get(1)
        if not g:
            return None, {}
        return g["choice"], g["client"].view()["online"]

    def host_mods(self, n=1):
        """The host's list of game mods that must match, which came with its refusal (also after the game has ended)."""
        g = self.games.get(int(n))
        text = getattr(g["client"], "host_mods", None) if g else None
        if text is None:
            raise RuntimeError("no host has refused this player for its game mods")
        return text

    def leave(self, n=1):
        g = self.games.get(int(n))
        if not g or not g["client"].send({"leave": True}):
            raise RuntimeError("the game isn't linked to the Mod Loader (start it from here, and wait until it "
                               "runs)")

    def set_who(self, n, who):
        """Who can join the host's open Steam room from now on (this room only, nothing is saved). The game says the new one in
        its online state once Steam has taken it."""
        if who not in LOBBIES:
            raise ChoiceError("who can join is friends, private or public")
        g = self.games.get(int(n))
        if not g or not g["client"].view()["online"].get("who"):
            raise RuntimeError("no Steam room of yours is open in this game, or this OpenHoD can't change it")
        if not g["client"].send({"who": who}):
            raise RuntimeError("the game isn't linked to the Mod Loader any more")

    def state(self):
        codes = gamesettings.has_room_codes(self.exe())
        s = self.settings()
        out = {"settings": dict(s, way=self.way(s)), "pending": self.pending, "games": {},
               "codes": self.codes.look() if codes else dict(roomcodes.OLD_BUILD)}
        for n, g in sorted(self.games.items()):
            v = g["client"].view()
            if v["ended"] and time.time() - g["since"] > 2 and not v.get("mods_differ"):
                continue   # (one the host refused for its game mods stays: the page can still set them like the host's)
            out["games"][str(n)] = dict(v, since=g["since"], choice=g["choice"], room=g["room"].state() if g.get("room") and not v.get("offline") else None)
        return out
