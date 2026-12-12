"""Steam tunnel for online co-op (docs/research/STEAM_TUNNEL_SPEC.md).

Wrexxial's HarmonyRecomp v0.6.0 has a serverless LAN mode (netplay_server = ""). The Mod Loader turns it into a LAN
over Steam: every player in a Steam lobby gets a stand-in loopback address 127.66.0.N (N = 1..6, handed out by the
lobby owner through lobby data). The game is told its own address (netplay_ip) and everyone else's (netplay_peers),
and a bridge here binds UDP 127.66.0.M:47658 and :49000 for every other player M:

- the game sends to 127.66.0.M:P -> the bridge's socket for M gets it and sends it over Steam to M, tagged with P;
- a packet from M tagged P -> the bridge sends it to the game at 127.0.0.1:P from its socket 127.66.0.M:P, so the
  game sees M's stand-in address as the source.

Traffic goes through Valve's relays only (ICE off: nobody learns anyone's IP), unless players opt in to a direct
route ("Allow direct connection": used only between two players who both allow it). The game, its runtime, the exe and the
proxy are not changed. Steam itself is in steamapi.py (ctypes on the flat API); everything here also runs with
FakeTransport (tests).
"""
import hashlib
import json
import os
import re
import select
import socket
import struct
import sys
import threading
import time
import unicodedata

from modloader import desync, instances, netem, readiness, roomshare

APP_ID = 480   # Spacewar, Valve's test app (the user's choice, 2026-11-29): players show as "Playing Spacewar"
LOBBY_PORT, GAME_PORT = 47658, 49000
PORTS = (LOBBY_PORT, GAME_PORT)
CONTROL_PORT = 0   # (the bridges' own messages, never sent to the game: older bridges drop an unknown port)
MAX_PLAYERS = 6
VIP = "127.66.0.%d"
GAME_HOST = "127.0.0.1"
NAME_BYTES = 15   # (the game cuts netplay_name to 15 bytes: netplay.cpp Gamertag)
LOBBY_TAG = "hodtunnel"   # (lobby data: "1" marks a room made by this tool)

# ---------------------------------------------------------------- room codes: the lobby's 64-bit SteamID
CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
_CROCK_IN = {c: i for i, c in enumerate(CROCKFORD)}
_CROCK_IN.update({c.lower(): i for c, i in list(_CROCK_IN.items())})
_CROCK_IN.update({"O": 0, "o": 0, "I": 1, "i": 1, "L": 1, "l": 1})
CODE_LEN = 13   # (13 x 5 bits >= 64)


def encode_code(n):
    """'XXXXX-XXXX-XXXX' for a 64-bit number."""
    if not isinstance(n, int) or not 0 <= n < 1 << 64:
        raise ValueError("a room code holds a 64-bit number")
    s = "".join(CROCKFORD[(n >> (5 * i)) & 31] for i in reversed(range(CODE_LEN)))
    return "%s-%s-%s" % (s[:5], s[5:9], s[9:])


def decode_code(text):
    """The number of a room code; spaces, dashes and case don't matter, O/I/L read as 0/1/1."""
    s = re.sub(r"[\s\-_.]", "", str(text or ""))
    if not s:
        raise ValueError("enter a room code")
    if len(s) > CODE_LEN:
        raise ValueError("a room code has %d letters and digits" % CODE_LEN)
    n = 0
    for c in s:
        if c not in _CROCK_IN:
            raise ValueError("'%s' is not used in room codes" % c)
        n = n << 5 | _CROCK_IN[c]
    if n >= 1 << 64:
        raise ValueError("that is not a room code")
    return n


def is_lobby_id(n):
    """A Steam lobby's ID: account type 8 (k_EAccountTypeChat), universe 1 (public), the lobby instance flag."""
    return (n >> 52) & 0xF == 8 and (n >> 56) == 1 and bool((n >> 32) & 0x40000)


# ---------------------------------------------------------------- packets: version, port, the game's datagram
PACKET_VERSION = 1
_HEAD = struct.Struct(">BH")
HEADER_BYTES = _HEAD.size
BIG_BYTES = 1100   # whole message: past this Steam sends an unreliable message in pieces (lost if any piece is), as
#   UDP over the internet does with a datagram past the path's MTU (the game's own online sends these as they are).
#   Counted ("big") and logged once. Before 2026-12-12 these went reliable, and waited for any lost packet before them.
MESSAGE_MAX = 512 * 1024   # k_cbMaxSteamNetworkingSocketsMessageSizeSend (a game datagram is at most 64 KB)
CH_GAME, CH_CONTROL = 0, 1   # (steamapi.CH_GAME / CH_CONTROL: Steam's message channels)
CH_KEY, CH_VERSION = "ch", "1"   # (member data: this Mod Loader reads control messages on CH_CONTROL)
IN_IDLE_S = 0.0005   # s the bridge waits between looks at Steam's queue when nothing came (Steam has no wake-up
#   for messages; time.sleep is precise on Windows, unlike select()'s timeout, which waits a whole 15.6 ms tick)
CTL_EVERY_S = 0.005


class Hist:
    """A latency histogram in ms (the bridge's own measurement: Online's state and log)."""
    EDGES = (0.5, 1, 2, 4, 8, 16, 32, 64)

    def __init__(self):
        self.lock = threading.Lock()
        self.counts = [0] * (len(self.EDGES) + 1)
        self.n, self.total, self.max = 0, 0.0, 0.0

    def add(self, ms):
        i = next((k for k, e in enumerate(self.EDGES) if ms <= e), len(self.EDGES))
        with self.lock:
            self.counts[i] += 1
            self.n += 1
            self.total += ms
            self.max = max(self.max, ms)

    def _pct(self, q):
        want, run = q * self.n, 0
        for k, c in enumerate(self.counts):
            run += c
            if run >= want:
                return self.EDGES[k] if k < len(self.EDGES) else round(self.max, 1)
        return None

    def snapshot(self):
        """{"n", "avg", "p50", "p95", "max" (ms; p50/p95 as the bucket's upper edge), "buckets": {"<=0.5": n, ...}}."""
        with self.lock:
            if not self.n:
                return {"n": 0}
            return {"n": self.n, "avg": round(self.total / self.n, 2), "p50": self._pct(0.5), "p95": self._pct(0.95),
                    "max": round(self.max, 1),
                    "buckets": dict(zip(["<=%g" % e for e in self.EDGES] + [">%g" % self.EDGES[-1]], self.counts))}


_SWITCH = {"n": 0, "old": None, "lock": threading.Lock()}
SWITCH_S = 0.0005


def _fast_switch(on):
    """While a bridge runs: Python hands its lock (the GIL) to a waiting thread after 0.5 ms instead of 5, so a bridge
    thread that wakes for a packet never waits long for a busy one (the page's server, the desync check, a build).
    Measured 2026-12-12 (Python 3.12 and 3.15, Windows 11): at 1 ms or more the hand-over waits a whole 15.6 ms
    timer tick (its timed wait is rounded up to one); under 1 ms it takes ~0.5 ms."""
    with _SWITCH["lock"]:
        if on:
            if _SWITCH["n"] == 0:
                _SWITCH["old"] = sys.getswitchinterval()
                sys.setswitchinterval(min(_SWITCH["old"], SWITCH_S))
            _SWITCH["n"] += 1
        elif _SWITCH["n"] > 0:
            _SWITCH["n"] -= 1
            if _SWITCH["n"] == 0 and _SWITCH["old"] is not None:
                sys.setswitchinterval(_SWITCH["old"])


def pack(port, data):
    return _HEAD.pack(PACKET_VERSION, port) + bytes(data)


def unpack(msg, ports=PORTS):
    """(port, datagram), or None for anything else (wrong version, unknown port, too short)."""
    if len(msg) < HEADER_BYTES:
        return None
    v, port = _HEAD.unpack_from(msg)
    if v != PACKET_VERSION or port not in ports:
        return None
    return port, bytes(msg[HEADER_BYTES:])


# Version 2 (several copies of the game per Steam account, spec section 8.4): the port, then the source and target
# slots. Sent only to a member whose Mod Loader says it reads it (member data tun = 2); the control channel stays
# version 1, so older Mod Loaders keep their heartbeats and room share.
PACKET_V2 = 2
_HEAD2 = struct.Struct(">BHBB")
HEADER2_BYTES = _HEAD2.size


def pack2(port, src, dst, data):
    return _HEAD2.pack(PACKET_V2, port, src, dst) + bytes(data)


def unpack_any(msg, ports=PORTS):
    """(port, datagram, source slot, target slot) of a version 1 or 2 packet (the slots None for version 1), or None
    for anything else (another version, an unknown port or slot, too short)."""
    if len(msg) >= 1 and msg[0] == PACKET_VERSION:
        got = unpack(msg, ports)
        return None if got is None else (got[0], got[1], None, None)
    if len(msg) < HEADER2_BYTES or msg[0] != PACKET_V2:
        return None
    _v, port, src, dst = _HEAD2.unpack_from(msg)
    if port not in ports or not 1 <= src <= MAX_PLAYERS or not 1 <= dst <= MAX_PLAYERS:
        return None
    return port, bytes(msg[HEADER2_BYTES:]), src, dst


# ---------------------------------------------------------------- the game's settings (harmonyrecomp.toml)
SETTINGS = "online_settings.json"   # (the Online dialog's own switches: {"desync_check": bool})
KEYS = ("netplay_enabled", "netplay_server", "netplay_ip", "netplay_peers", "netplay_name", "netplay_remote_port")
BACKUP = "online_toml_backup.json"
SIDE_BACKUP = ".hodtools-online-backup.json"   # (a second copy next to the toml, in the game folder: <toml>+this. Online
# Start's netplay_* edits are the user's accepted exception to "never write the install" (2026-12-01): this copy puts
# them back after a crash even when loader_data is gone, a fresh tools folder or a moved one)


def side_backup(toml_path):
    """The backup kept next to the game's settings file."""
    return os.path.abspath(toml_path) + SIDE_BACKUP


def _toml_str(s):
    return json.dumps(s, ensure_ascii=False)   # (a JSON string is a TOML basic string)


def cut_name(name, limit=NAME_BYTES):
    """At most `limit` UTF-8 bytes, never half a character."""
    name = re.sub(r"[\x00-\x1f\x7f]", "", str(name or "")).strip() or "Player"
    while len(name.encode("utf-8")) > limit:
        name = name[:-1]
    return name


# The characters the game can draw in a gamer card's name: the Latin fonts' glyphs (data/arc/font.arc: garricob,
# arrab and mlscv all have these 198; read from the Wrexxial install 2026-12-05). Text in the European languages draws
# only from those fonts, so any other character shows as nothing (a CJK Steam name was blank on the gamer cards).
DRAWABLE = frozenset(map(chr, range(0x20, 0x7F))) | frozenset(
    "\u00a0¡¢£¤¥§¨©ª«¬®¯°±´µ¶¸º»¿"
    "ÀÁÂÃÄÅÆÇÈÉÊËÌÍÎÏÑÒÓÔÕÖØÙÚÛÜß"
    "àáâãäåæçèéêëìíîïñòóôõö÷øùúûüÿ"
    "ŒœŸƒˆ˜–—‘’‚“”„†‡•…‰‹›™∙")


def drawable_name(name, slot):
    """The name as the game can draw it: each character the Latin fonts lack becomes its look-alike (full-width or
    styled letters, a letter without its accent: NFKC, then NFKD's base letters) or is left out. With no letter or
    digit left, "Player N" (N = the slot)."""
    out = []
    for ch in unicodedata.normalize("NFKC", str(name or "")):
        if ch in DRAWABLE:
            out.append(ch)
        else:
            out.extend(c for c in unicodedata.normalize("NFKD", ch) if c in DRAWABLE and not c.isspace())
    text = re.sub(r"\s+", " ", "".join(out)).strip()
    return text if any(c.isalnum() for c in text) else "Player %d" % slot


def unique_names(personas):
    """{slot: persona} -> {slot: name}: names the game can draw (drawable_name), different for everyone (a name more
    than one player has gets ~N, N = the slot)."""
    base = {s: cut_name(drawable_name(p, s)) for s, p in personas.items()}
    out = {}
    for s, b in base.items():
        if sum(1 for o in base.values() if o.casefold() == b.casefold()) > 1:
            b = cut_name(b, NAME_BYTES - 2) + "~%d" % s
        out[s] = b
    return out


def netplay_values(own_slot, name, remote_port):
    """The toml values for a player in slot own_slot: serverless LAN mode, the own stand-in address pinned, every
    other slot as a peer (all six from the start: netplay_peers is read once, and late joiners need a known one).
    Each peer carries the bridge's lobby port, and netplay_remote_port is a port no game listens on (remote_port):
    the game's search broadcasts on the real LAN go there and find nobody, so two players on one network (or a
    Windows Sandbox on the same PC) can't join each other directly around the tunnel. The peers keep their own port
    (netplay.cpp ParsePeers), and a host's answer is followed back to the port it came from (lobby.cpp host_ports)."""
    peers = ",".join("%s:%d" % (VIP % n, LOBBY_PORT) for n in range(1, MAX_PLAYERS + 1) if n != own_slot)
    return {"netplay_enabled": "true", "netplay_server": '""', "netplay_ip": _toml_str(VIP % own_slot),
            "netplay_peers": _toml_str(peers), "netplay_name": _toml_str(cut_name(name)),
            "netplay_remote_port": str(int(remote_port))}


def remote_port_for(toml_path):
    """A netplay_remote_port nobody's game listens on: the first of instances.SEARCH_PORTS that isn't the player's
    own netplay_port (no game uses those: instances 2-6 listen on 47663-47667, the room server on 47660)."""
    try:
        own = instances.toml_values("\n".join(_read(toml_path)[0])).get("netplay_port", "")
    except (OSError, UnicodeDecodeError):
        own = ""
    return instances.search_port(own)


def _read(path):
    with open(path, "rb") as f:
        raw = f.read()
    bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw[3:].decode("utf-8") if bom else raw.decode("utf-8")
    return text.splitlines(), ("\r\n" if "\r\n" in text else "\n"), bom, text.endswith(("\n", "\r"))


def _write(path, lines, nl, bom, final):
    data = nl.join(lines) + (nl if final or not lines else "")
    tmp = path + ".hodtunnel.tmp"
    with open(tmp, "wb") as f:
        f.write((b"\xef\xbb\xbf" if bom else b"") + data.encode("utf-8"))
    os.replace(tmp, path)


_TABLE = re.compile(r"^\s*\[")


def _key_of(line):
    m = re.match(r"\s*([A-Za-z0-9_\-]+)\s*=", line)
    return m.group(1) if m else None


def _set_lines(lines, values):
    """Each key's line: the first top-level one replaced, any others taken out; a missing key goes at the end of the
    top-level keys. A value None takes the key out."""
    end = next((i for i, line in enumerate(lines) if _TABLE.match(line)), len(lines))
    head, tail = lines[:end], lines[end:]
    for key, line in values.items():
        at = [i for i, x in enumerate(head) if _key_of(x) == key]
        if at:
            if line is None:
                head = [x for i, x in enumerate(head) if i not in at]
            else:
                head[at[0]] = line
                head = [x for i, x in enumerate(head) if i not in at[1:]]
        elif line is not None:
            head.append(line)
    return head + tail


def _current(lines):
    end = next((i for i, line in enumerate(lines) if _TABLE.match(line)), len(lines))
    out = {}
    for line in lines[:end]:
        k = _key_of(line)
        if k in KEYS and k not in out:
            out[k] = line
    return out


def _dump(path, backup):
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(backup, f, indent=1, ensure_ascii=False)
    os.replace(path + ".tmp", path)


def write_netplay(toml_path, values, data_dir):
    """Back up the netplay_* lines of the game's settings file (in data_dir, and next to the file: side_backup),
    then write `values` ({key: toml literal}). A backup from before (a run that didn't end) is restored first, so the
    backup always holds the player's own lines."""
    restore_pending(data_dir, toml_path)
    lines, nl, bom, final = _read(toml_path)
    backup = {"path": os.path.abspath(toml_path), "lines": {k: _current(lines).get(k) for k in KEYS},
              "time": time.time()}
    _dump(side_backup(toml_path), backup)   # (first: the toml is never changed without it)
    os.makedirs(data_dir, exist_ok=True)
    _dump(os.path.join(data_dir, BACKUP), backup)
    _write(toml_path, _set_lines(lines, {k: "%s = %s" % (k, v) for k, v in values.items()}), nl, bom, final)


def set_values(toml_path, values):
    """Write `values` ({key: toml literal}) into a settings file the Mod Loader owns (a local guest's own
    loader_data/instances/<n>/harmonyrecomp.toml, written afresh before each start): no backup."""
    lines, nl, bom, final = _read(toml_path)
    _write(toml_path, _set_lines(lines, {k: "%s = %s" % (k, v) for k, v in values.items()}), nl, bom, final)


def pending(data_dir, toml_path=None):
    """Whether a backup waits to be put back (in data_dir, or next to toml_path)."""
    return os.path.isfile(os.path.join(data_dir, BACKUP)) or bool(toml_path) and os.path.isfile(side_backup(toml_path))


def restore_pending(data_dir, toml_path=None):
    """Put the backed-up netplay_* lines back (after the game, or at the next start after a crash). Only those lines
    change: the game writes its window size into the same file when it closes. The loader_data backup, then the one
    next to toml_path (the only one left after a crash when the tools folder is fresh or moved); each copy goes once
    restored. Returns the last path restored, or None. A damaged backup is kept as .bad and never blocks a start."""
    done = _restore_one(os.path.join(data_dir, BACKUP))
    if toml_path:
        done = _restore_one(side_backup(toml_path), toml_path) or done
    return done


def _restore_one(bp, path=None):
    """One backup file put back (path: the settings file it is next to, else the path it names)."""
    try:
        with open(bp, encoding="utf-8") as f:
            backup = json.load(f)
        named, old = backup["path"], backup["lines"]
        if not isinstance(named, str) or not isinstance(old, dict):
            raise TypeError("not a backup")
    except FileNotFoundError:
        return None
    except (OSError, ValueError, KeyError, TypeError):
        os.replace(bp, bp + ".bad")   # (kept for a look; never blocks the next start)
        return None
    path = path or named
    held = [k for k in KEYS if k in old]   # (an older version's backup lacks the keys it never changed: kept as they are)
    old = {k: v for k, v in old.items() if k in KEYS and (v is None or isinstance(v, str) and _key_of(v) == k and
                                                          not re.search(r"[\r\n]", v))}   # (one line of its own key)
    if os.path.isfile(path):
        lines, nl, bom, final = _read(path)
        _write(path, _set_lines(lines, {k: old.get(k) for k in held}), nl, bom, final)
    for f in {bp, side_backup(path)}:   # (both copies of this file's backup)
        if os.path.isfile(f):
            os.remove(f)
    return path


_VERSIONS = {}


def game_version(exe):
    """A short hash of the game's exe (the same build for everyone: put in the lobby data, warned about at launch);
    cached by path, size and time (the exe is large)."""
    try:
        s = os.stat(exe)
    except (OSError, TypeError, ValueError):
        return ""
    key = (os.path.normcase(os.path.abspath(exe)), s.st_size, s.st_mtime_ns)
    if key not in _VERSIONS:
        h = hashlib.sha256()
        try:
            with open(exe, "rb") as f:
                for block in iter(lambda: f.read(1 << 20), b""):
                    h.update(block)
        except OSError:
            return ""
        _VERSIONS[key] = h.hexdigest()[:12]
    return _VERSIONS[key]


# ---------------------------------------------------------------- transports
class FakeHub:
    """In-process stand-in for Steam: peers by name, a queue each."""

    def __init__(self):
        self.lock = threading.Lock()
        self.queues = {}
        self.sent = []   # (sender, peer, len, reliable): what the tests look at

    def transport(self, me):
        with self.lock:
            self.queues.setdefault(me, [])
        return FakeTransport(self, me)


class FakeTransport:
    channels = True

    def __init__(self, hub, me):
        self.hub, self.me = hub, me

    def send(self, peer, data, reliable, channel=CH_GAME):
        with self.hub.lock:
            self.hub.sent.append((self.me, peer, len(data), reliable) + ((channel,) if channel else ()))
            q = self.hub.queues.get(peer if not channel else (peer, channel))
            if q is None and channel:
                q = self.hub.queues.setdefault((peer, channel), []) if peer in self.hub.queues else None
            if q is not None:
                q.append((self.me, bytes(data), time.perf_counter()))
        return True

    def receive(self, limit=64, channel=CH_GAME):
        return [(p, d) for p, d, _age in self.receive_timed(limit, channel)]

    def receive_timed(self, limit=64, channel=CH_GAME):
        with self.hub.lock:
            q = self.hub.queues.get(self.me if not channel else (self.me, channel), [])
            out, q[:] = q[:limit], q[limit:]
        now = time.perf_counter()
        return [(p, d, (now - t) * 1e6) for p, d, t in out]

    def ping(self, peer):
        return 0


# ---------------------------------------------------------------- the bridge
class Bridge:
    """Loopback sockets for the room's stand-in addresses <-> the transport.

    transport: send(peer, data, reliable), receive() -> [(peer, data)], from any thread.
    own_slot: this PC's instance 1 (Play). Sockets for every slot not on this PC are bound at once (start), so a game
    packet to a slot nobody has yet lands here and is dropped: never a port-unreachable reset on the game's own
    socket. With two or more copies of the game on this PC (Start Instance 2-6 in the room: spec section 8), their
    slots are bound too: a copy's packet to another copy here goes through the bridge, which tells the sender by its
    source port.
    set_peers({slot: peer}, first, v2) says who is in which slot as players and their copies come and go;
    set_local({slot: {wire port: real port}}) which slots are this PC's copies and where each one listens."""

    def __init__(self, transport, own_slot, game_host=GAME_HOST, ports=PORTS, vip=VIP, lobby_port=LOBBY_PORT,
                 log=None, slots=None):
        self.transport, self.own, self.game_host, self.ports = transport, own_slot, game_host, tuple(ports)
        self.all_slots = list(slots or range(1, MAX_PLAYERS + 1))
        self.vip, self.lobby_port, self.log = vip, lobby_port, log or (lambda m: None)
        self.lock = threading.Lock()
        self.peers, self.slots, self.socks = {}, {}, {}   # slot -> peer, peer -> its instance-1 slot, (slot, port) -> socket
        self.v2 = set()   # (peers that read version-2 packets)
        self.local = {own_slot: {p: p for p in self.ports}}   # (this PC's copies: slot -> {wire port: real port})
        self.stats = {"out": 0, "in": 0, "dropped": 0, "big": 0, "max_bytes": 0, "local": 0, "unknown_source": 0}
        self.errors = {}   # slot -> why its sockets could not be bound
        # Latency (ms): "in" = from Steam's arrival here to the game's socket (Steam's queue + the bridge), "out" =
        # from the game's datagram read to Steam taking it.
        self.lat = {"in": Hist(), "out": Hist()}
        self.ch1 = set()   # (peers whose Mod Loader reads control messages on CH_CONTROL)
        self._ctl_q, self._ctl_lock = [], threading.Lock()   # (control messages from CH_GAME: older Mod Loaders)
        self._netem_lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = None
        self._threads = []
        self._big_logged = False
        self.on_control = None   # on_control(peer, data): a control-channel message from a player in the room
        self.netem = netem.from_env(self.log)   # (fake network conditions: tests only, HOD_TUNNEL_NETEM; else None)

    @property
    def bind_slots(self):
        """The slots whose sockets this bridge holds: every slot not on this PC; all of them with two copies or more."""
        return list(self.all_slots) if len(self.local) > 1 else [n for n in self.all_slots if n not in self.local]

    # -- players
    def set_peers(self, mapping, first=None, v2=None, ch1=None):
        """mapping {slot: peer} (slots on this PC are left out); first {peer: its instance-1 slot} (default: each
        peer's lowest slot); v2: the peers that read version-2 packets; ch1: the peers that read control messages on
        CH_CONTROL (default: none, all on CH_GAME as before)."""
        mapping = {int(s): p for s, p in mapping.items() if p is not None}
        if first is None:
            first = {}
            for n, p in sorted(mapping.items()):
                first.setdefault(p, n)
        with self.lock:
            mapping = {n: p for n, p in mapping.items() if n not in self.local}
            self.peers = dict(mapping)
            self.slots = {p: n for p, n in first.items() if mapping.get(n) == p}
            self.v2 = set(v2 or ())
            self.ch1 = set(ch1 or ())

    def set_local(self, mapping):
        """{slot: {wire port: real port}}: this PC's copies (instance 1 always among them). Binds what that needs."""
        with self.lock:
            local = {int(n): dict(m) for n, m in mapping.items()} or {self.own: {p: p for p in self.ports}}
            if local == self.local:   # (called at every lobby refresh: binds only when the copies change)
                return
            self.local = local
            for n in self.local:
                self.peers.pop(n, None)
            self.slots = {p: n for p, n in self.slots.items() if n not in self.local}
        if self._thread is not None:
            self._bind()

    def _bind(self):
        with self.lock:
            for s in self.bind_slots:
                if (s, self.ports[0]) in self.socks:
                    continue
                socks = {}
                try:
                    for port in self.ports:
                        k = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                        socks[port] = k
                        k.bind((self.vip % s, port))   # (no exclusive use: the game's 0.0.0.0 socket shares the port)
                        k.setblocking(False)
                except OSError as e:
                    for k in socks.values():
                        k.close()
                    self.errors[s] = str(e)
                    self.log("bridge: can't bind %s: %s" % (self.vip % s, e))
                    continue
                self.errors.pop(s, None)
                for port, k in socks.items():
                    self.socks[(s, port)] = k

    # -- running
    def start(self):
        """Three threads: "out" waits on the game's sockets (wakes as a datagram comes), "in" looks at Steam's game
        channel every IN_IDLE_S while nothing comes (at once again while something does), "ctl" handles the Mod
        Loaders' own messages (room share writes files, the desync check compares) so they never hold up a game
        packet. Before 2026-12-12 one thread did all three with a 2 ms select(), which on Windows waits 15.6 ms."""
        if self._threads:   # (started already: once only, so the switch interval's count stays right)
            return
        self._stop.clear()
        self._bind()
        _fast_switch(True)
        self._threads = [threading.Thread(target=self._run, args=(fn,), name="steam-bridge-" + name, daemon=True)
                         for name, fn in (("out", self._run_out), ("in", self._run_in), ("ctl", self._run_ctl))]
        self._thread = self._threads[0]
        for t in self._threads:
            t.start()

    def stop(self):
        self._stop.set()
        for t in self._threads:
            t.join(2.0)
        if self._threads:
            _fast_switch(False)
        self._threads, self._thread = [], None
        with self.lock:
            for k in self.socks.values():
                k.close()
            self.socks, self.peers, self.slots = {}, {}, {}

    def running(self):
        return bool(self._threads) and all(t.is_alive() for t in self._threads)

    def _run(self, fn):
        while not self._stop.is_set():
            try:
                fn()
            except Exception as e:  # noqa: BLE001  (one bad packet never stops the bridge)
                self.log("bridge: %s: %s" % (type(e).__name__, e))
                time.sleep(0.01)

    def _run_out(self):
        if not self._pump_out(0.01):   # (sockets bound meanwhile are watched from the next round)
            self._stop.wait(0.05)

    def _netem_due(self):
        """The test conditions' datagrams whose time has come (netem is one-thread code: out submits, in runs)."""
        with self._netem_lock:
            self.netem.run_due()

    def _netem_submit(self, *args):
        with self._netem_lock:
            self.netem.submit(*args)

    def _run_in(self):
        if self.netem is not None:
            self._netem_due()
        if not self._pump_in():
            time.sleep(IN_IDLE_S)

    def _run_ctl(self):
        self._pump_ctl()
        self._stop.wait(CTL_EVERY_S)

    def _source(self, port, src_port):
        """The local copy that sent a datagram from src_port to a bridge socket on `port` (lobby or game), or None.
        One copy on this PC: that copy, whatever the port (as before)."""
        with self.lock:
            if len(self.local) == 1:
                return next(iter(self.local))
            return next((n for n, m in self.local.items() if m.get(port) == src_port), None)

    def pump(self, wait=0.0):
        """One round of all three (tests): datagrams from the game out to the transport, messages from the transport
        in to the game, then the control messages."""
        if self.netem is not None:   # (the test conditions' datagrams whose time has come)
            self._netem_due()
        if not self._pump_out(wait) and wait:
            time.sleep(wait)
        self._pump_in()
        self._pump_ctl()

    def _pump_out(self, wait):
        """The game's datagrams out to the transport, waiting up to `wait` s for one. False: no sockets."""
        with self.lock:
            socks = dict(self.socks)
        if not socks:
            return False
        try:
            ready, _, _ = select.select(list(socks.values()), [], [], wait)
        except (OSError, ValueError):   # (a socket closed by set_peers meanwhile)
            ready = []
        back = {k: key for key, k in socks.items()}
        for k in ready:
            slot, port = back[k]
            for _ in range(64):
                try:
                    data, src = k.recvfrom(65535)
                except BlockingIOError:
                    break
                except ConnectionResetError:   # (Windows: an earlier send to a closed port; not this packet)
                    continue
                except OSError:
                    break
                t0 = time.perf_counter()
                if not src[0].startswith("127."):
                    self.stats["dropped"] += 1
                    continue
                sender = self._source(port, src[1])
                if sender is None:   # (two copies here, and not from either's port: spec 8.2)
                    self.stats["unknown_source"] += 1
                    self.stats["dropped"] += 1
                    continue
                self._out(sender, slot, port, data, t0)
        return True

    def _pump_in(self):
        """Steam's game channel in to the game. The number of messages taken."""
        timed = getattr(self.transport, "receive_timed", None)
        got = timed() if timed is not None else [(p, m, None) for p, m in self.transport.receive()]
        for peer, msg, age_us in got:
            self._in(peer, msg, age_us)
        return len(got)

    def _pump_ctl(self):
        """The Mod Loaders' own messages: those that came on the game channel (older Mod Loaders), then CH_CONTROL."""
        with self._ctl_lock:
            q, self._ctl_q = self._ctl_q, []
        if getattr(self.transport, "channels", False):
            for peer, msg in self.transport.receive(64, channel=CH_CONTROL):
                got = unpack(msg, (CONTROL_PORT,))
                if got is not None:
                    q.append((peer, got[1]))
        for peer, data in q:
            with self.lock:
                known = peer in self.slots
                handler = self.on_control
            if known and handler is not None:
                handler(peer, data)

    def _out(self, src, slot, port, data, t0=None):
        with self.lock:
            here = self.local.get(slot)
            k = self.socks.get((src, port))
            peer = self.peers.get(slot)
            v2 = peer in self.v2
            first = self.slots.get(peer)
        if here is not None:   # (to another copy on this PC: from the sender's own stand-in socket)
            if k is None:
                self.stats["dropped"] += 1
                return
            to = (self.game_host, here.get(port, port))

            def deliver():
                try:
                    k.sendto(data, to)
                    self.stats["local"] += 1
                except OSError:
                    self.stats["dropped"] += 1
            if self.netem is None:
                deliver()
            else:   # (as if the copies were apart: the lobby port reliable, the game port as the transport sends it)
                self._netem_submit((src, slot), port == self.lobby_port, bool(getattr(self.transport, "gentle", False)),
                                  deliver)
            return
        if peer is None:   # (a slot nobody has yet: a search to it just gets no answer)
            self.stats["dropped"] += 1
            return
        if v2:
            msg = pack2(port, src, slot, data)
        elif src == self.own and slot == first:   # (an older Mod Loader: only instance 1 to its one slot)
            msg = pack(port, data)
        else:
            self.stats["dropped"] += 1
            return
        reliable = port == self.lobby_port   # (the game's lobby port: searches and joins; small and rare)
        if len(msg) > MESSAGE_MAX:   # (can't happen: a datagram is at most 64 KB)
            self.stats["dropped"] += 1
            return
        if len(msg) > self.stats["max_bytes"]:
            self.stats["max_bytes"] = len(msg)
        if not reliable and len(msg) > BIG_BYTES:
            self.stats["big"] += 1
            if not self._big_logged:
                self._big_logged = True
                self.log("bridge: a %d-byte game packet (over %d bytes: Steam sends it in pieces, unreliable as the "
                         "game sent it)" % (len(msg), BIG_BYTES))

        def send():
            if self.transport.send(peer, msg, reliable):
                self.stats["out"] += 1
                if t0 is not None:
                    self.lat["out"].add((time.perf_counter() - t0) * 1000.0)
            else:
                self.stats["dropped"] += 1
        if self.netem is None:
            send()
        else:
            self._netem_submit((src, slot), reliable, bool(getattr(self.transport, "gentle", False)), send)

    def send_control(self, data):
        """A message for every other player's bridge (reliable; their game never sees it). Version 1: every Mod
        Loader reads it. Once per player, however many copies it runs. On CH_CONTROL to a Mod Loader that reads it."""
        with self.lock:
            peers = list(dict.fromkeys(self.peers.values()))
            ch1 = set(self.ch1) if getattr(self.transport, "channels", False) else set()
        msg = pack(CONTROL_PORT, data)
        for peer in peers:
            if peer in ch1:
                self.transport.send(peer, msg, True, channel=CH_CONTROL)
            else:
                self.transport.send(peer, msg, True)

    def _in(self, peer, msg, age_us=None):
        t0 = time.perf_counter()
        got = unpack_any(msg, self.ports + (CONTROL_PORT,))
        with self.lock:
            first = self.slots.get(peer)
            handler = self.on_control
            k = here = None
            if got is not None and got[0] != CONTROL_PORT:
                port, _data, src, dst = got
                if src is None:   # (version 1: the member's instance 1 to this PC's instance 1)
                    src, dst = first, self.own
                elif self.peers.get(src) != peer:   # (a slot that isn't that member's)
                    src = None
                here = self.local.get(dst)
                k = self.socks.get((src, port)) if src is not None and here is not None else None
        if got is not None and got[0] == CONTROL_PORT:
            if first is not None and got[2] is None and handler is not None:
                with self._ctl_lock:   # (handled on the "ctl" thread: never holds up the game's packets)
                    if len(self._ctl_q) < 4096:
                        self._ctl_q.append((peer, got[1]))
            return
        if k is None:   # (not a player in the room, an unknown port, or a slot not on this PC)
            self.stats["dropped"] += 1
            return
        try:
            k.sendto(got[1], (self.game_host, here.get(got[0], got[0])))
            self.stats["in"] += 1
            if age_us is not None:
                self.lat["in"].add(age_us / 1000.0 + (time.perf_counter() - t0) * 1000.0)
        except OSError:
            self.stats["dropped"] += 1


# ---------------------------------------------------------------- slots in the lobby
def allocate(members, current):
    """The owner's slot table: {member: N}. Members keep their slot; anyone gone frees theirs; new members get the
    lowest free one (members over six get none). current: {member: N} from the lobby data."""
    keep = {m: n for m, n in current.items() if m in members and 1 <= n <= MAX_PLAYERS}
    used, seen = set(), {}
    for m in sorted(keep, key=lambda m: keep[m]):   # (two with one slot: the first keeps it)
        if keep[m] not in used:
            used.add(keep[m])
            seen[m] = keep[m]
    for m in members:
        if m not in seen:
            free = next((n for n in range(1, MAX_PLAYERS + 1) if n not in used), None)
            if free is None:
                continue
            used.add(free)
            seen[m] = free
    return seen


# Several copies per Steam account (spec section 8.3): member data tun = 2 and copies = "1,2,4" (the instances
# that want a slot); lobby data vip:<id> = instance 1's slot (every version reads it) and vips:<id> = "1:1,2:3".
TUN_KEY, TUN_VERSION, COPIES_KEY = "tun", "2", "copies"
INSTANCE_GAME_BASE, INSTANCE_GAME_STEP = 49100, 16   # (instance n's HOD_GAME_PORT: 49100 + 16 n, 49132-49196)


def instance_ports(n, main_lobby_port=LOBBY_PORT):
    """{wire port: real port} of this PC's instance n: where the bridge delivers its lobby and game packets."""
    if n == 1:
        return {LOBBY_PORT: int(main_lobby_port), GAME_PORT: GAME_PORT}
    return {LOBBY_PORT: instances.LOBBY_BASE + n, GAME_PORT: INSTANCE_GAME_BASE + INSTANCE_GAME_STEP * n}


def parse_copies(text):
    """The instances a member wants slots for: sorted, 1-6, always with 1."""
    out = {1}
    for part in str(text or "").split(","):
        try:
            n = int(part)
        except ValueError:
            continue
        if 1 <= n <= MAX_PLAYERS:
            out.add(n)
    return sorted(out)


def format_vips(table):
    """{instance: slot} -> "1:1,2:3"."""
    return ",".join("%d:%d" % (i, n) for i, n in sorted(table.items()))


def parse_vips(text):
    out = {}
    for part in str(text or "").split(","):
        i, _, n = part.partition(":")
        try:
            i, n = int(i), int(n)
        except ValueError:
            continue
        if 1 <= i <= MAX_PLAYERS and 1 <= n <= MAX_PLAYERS:
            out[i] = n
    return out


def read_table(data, members):
    """{(member, instance): slot} from the lobby data. Instance 1's slot is vip:<id> (every version writes it). A
    member's other slots come from vips:<id>, and only when that gives instance 1 the vip: slot, and no slot is any
    member's vip: slot or another extra one: an older owner hands out vip: slots alone and never touches vips:, so a
    stale extra can never share a slot with a player (spec 8.3)."""
    vip = {}
    for m in members:
        try:
            n = int(data.get("vip:%d" % m, ""))
        except ValueError:
            continue
        if 1 <= n <= MAX_PLAYERS and n not in vip.values():
            vip[m] = n
    out = {(m, 1): n for m, n in vip.items()}
    used = set(vip.values())
    for m in sorted(vip):
        ex = parse_vips(data.get("vips:%d" % m, ""))
        if ex.get(1) != vip[m]:
            continue
        for i, n in sorted(ex.items()):
            if i != 1 and n not in used:
                used.add(n)
                out[(m, i)] = n
    return out


def allocate_copies(wants, current):
    """The owner's table {(member, instance): slot}. wants: {member: [instances]} in the lobby's member order;
    current: read_table's. Pairs keep their slot; pairs gone free theirs; new pairs take the lowest free slot, every
    member's instance 1 first (a pair over six gets none)."""
    out, used = {}, set()
    for k, n in sorted(current.items(), key=lambda x: (x[0][1] != 1, x[1])):
        if k[0] in wants and k[1] in wants[k[0]] and 1 <= n <= MAX_PLAYERS and n not in used:
            used.add(n)
            out[k] = n
    order = [(m, 1) for m in wants] + [(m, i) for m in wants for i in wants[m] if i != 1]
    for k in order:
        if k in out:
            continue
        free = next((n for n in range(1, MAX_PLAYERS + 1) if n not in used), None)
        if free is None:
            continue
        used.add(free)
        out[k] = free
    return out


# ---------------------------------------------------------------- heartbeat: keeps routes warm, measures loss
HB_KIND, HB_VERSION = 0x48, 1   # "H": the first byte of a heartbeat on the control channel
_HB = struct.Struct(">BBI")      # kind, version, sequence number
HB_EVERY = 1.0                   # s between heartbeats to each player
HB_WINDOW = 30                   # the last 30 heartbeats give the loss
HB_SILENT = 3.0                  # s without a heartbeat: "no answer"
HB_LOSSY = 0.05                  # more than 5% lost: "unstable"


class Heartbeat:
    """A small unreliable message to every other player once a second, from the moment they are in the room (so the
    Steam relay route is up before the game sends anything: the plan's "pre-warm"), on the same path as the game's
    packets. What comes back gives each player's liveness and loss. Older Mod Loaders don't answer (no control
    channel): their row just shows no heartbeat."""

    def __init__(self, log=None):
        self.log = log or (lambda m: None)
        self.lock = threading.Lock()
        self.seq, self.last_send = 0, float("-inf")
        self.peers = {}   # peer -> {"first", "high", "got": [seq...], "seen": time, "state"}

    def due(self, now):
        if now - self.last_send < HB_EVERY:
            return None
        self.last_send = now
        self.seq = (self.seq + 1) & 0xFFFFFFFF
        return _HB.pack(HB_KIND, HB_VERSION, self.seq)

    def received(self, peer, data, now):
        if len(data) != _HB.size:
            return
        kind, ver, seq = _HB.unpack(data)
        if kind != HB_KIND or ver != HB_VERSION:
            return
        with self.lock:
            p = self.peers.get(peer)
            if p is None or seq < p["high"] - 1000 or seq > p["high"] + 1000:   # (new, or the other side restarted)
                p = self.peers[peer] = {"high": seq, "got": [], "seen": now, "state": "ok"}
            p["got"] = [x for x in p["got"] if x > seq - HB_WINDOW and x != seq] + [seq]
            p["high"] = max(p["high"], seq)
            p["seen"] = now

    def keep_only(self, peers):
        with self.lock:
            for k in [k for k in self.peers if k not in peers]:
                del self.peers[k]

    def status(self, peer, now, name="a player"):
        """{"heard": bool, "loss": 0..1 or None, "silent": s or 0, "state": "ok" | "unstable" | "no answer" | ""}."""
        with self.lock:
            p = self.peers.get(peer)
            if p is None:
                return {"heard": False, "loss": None, "silent": 0, "state": ""}
            span = min(HB_WINDOW, p["high"] - min(p["got"]) + 1)
            got = sum(1 for x in p["got"] if x > p["high"] - span)
            loss = 1.0 - got / span if span >= 10 else None
            silent = now - p["seen"]
            state = "no answer" if silent > HB_SILENT else "unstable" if loss is not None and loss > HB_LOSSY else "ok"
            if state != p["state"]:
                self.log("connection to %s: %s%s" % (name, state, " (%d%% lost)" % round(loss * 100)
                                                       if state == "unstable" else ""))
                p["state"] = state
            return {"heard": True, "loss": loss, "silent": silent if silent > HB_SILENT else 0, "state": state}


# ---------------------------------------------------------------- setups: who has which chapters and game mods
# Information only, never a block (the user's rule: HoD's networking doesn't need the same mods). Each player puts
# their set code and a short summary in their own lobby member data; the dialog says how the others' differ.
SETUP_KEY, SET_KEY = "setup", "set"
SETUP_MAX = 6000   # bytes of summary JSON (Steam's member data holds 8 KB)
CHARS_MOST, CHAR_IDS = 4, (12, 15)   # (the character seats, hodlib/charseats.py)
UUID32 = re.compile(r"^[0-9a-f]{32}\Z")
TITLE_CUT = 32


def _short(s):
    return str(s or "")[:12]


def setup_summary(chapters, game_mods):
    """{"c": [[chapter, hash, title]], "m": [[id, hash, title]]}: the chapters and the same-set game mods (those that
    change online play), with short hashes (a game mod's covers its chosen options too)."""
    cs = sorted([int(c["chapter"]), _short(c.get("game_sha256")), str(c.get("title") or "")[:TITLE_CUT]]
                for c in chapters)
    ms = []
    for g in game_mods:
        if g.get("online", "same-set") != "same-set":
            continue
        opts = json.dumps(sorted([str(k), str(v)] for k, v in (g.get("options") or {}).items()))
        h = hashlib.sha256((str(g.get("sha256") or "") + opts).encode()).hexdigest()
        ms.append([str(g.get("id") or "")[:64], _short(h), str(g.get("title") or "")[:TITLE_CUT]])
    ch = sorted([str(u).replace("-", "").lower(), int(seat), str(n or "")[:TITLE_CUT]]
                for g in game_mods for u, seat, n in g.get("_chars") or [])[:CHARS_MOST]
    out = {"c": cs, "m": sorted(ms), "ch": ch}   # (ch: the seated characters [[uuid32, id, name]]; an older Mod
    # Loader sends none, and its players get no character mark)
    while len(json.dumps(out, separators=(",", ":"))) > SETUP_MAX and (out["c"] or out["m"]):
        (out["c"] if len(out["c"]) >= len(out["m"]) else out["m"]).pop()   # (huge setups: the rest goes unsaid)
    return out


def read_summary(text):
    """A player's summary from the lobby, or None when missing or malformed (their bytes are not trusted)."""
    try:
        v = json.loads(text) if text and len(text) <= 2 * SETUP_MAX else None
        cs = [[int(c), str(h)[:12], str(t)[:TITLE_CUT]] for c, h, t in v["c"][:200]]
        ms = [[str(i)[:64], str(h)[:12], str(t)[:TITLE_CUT]] for i, h, t in v["m"][:200]]
        if not all(1 <= c[0] <= 999 for c in cs):
            return None
        ch = None
        try:   # (bad character data drops only the character marks, not the setup differences)
            if isinstance(v.get("ch"), list):
                ch = [[u, seat, str(n)[:TITLE_CUT]] for u, seat, n in v["ch"][:CHARS_MOST]]
                if not all(isinstance(c[0], str) and UUID32.match(c[0]) and type(c[1]) is int and
                           CHAR_IDS[0] <= c[1] <= CHAR_IDS[1] for c in ch):
                    ch = None
        except Exception:  # noqa: BLE001
            ch = None
        return {"c": cs, "m": ms, "ch": ch}
    except Exception:  # noqa: BLE001  (anything malformed: inf, deep nesting, wrong shapes)
        return None


def _list(items, more_after=3):
    items = list(items)
    return ", ".join(items[:more_after]) + (" and %d more" % (len(items) - more_after) if len(items) > more_after else "")


def char_lines(mine, theirs):
    """The room's "a character you don't have" mark (CHARACTER_SLOTS §6, §8 S7): the other player's seated characters
    that this player's game doesn't hold at the same id, in words ([] when none, or when either side's summary has no
    character data: an older Mod Loader). Information only: no online rule depends on it."""
    a, b = (mine or {}).get("ch"), (theirs or {}).get("ch")
    if a is None or b is None:
        return []
    by_uuid, by_seat = {c[0]: c for c in a}, {c[1]: c for c in a}
    out = []
    for u, seat, name in b:
        here = by_uuid.get(u)
        if here and here[1] == seat:
            continue
        holder = by_seat.get(seat)
        shows = ("your game shows %s in its place" % (holder[2] or holder[0][:8])) if holder else (
            "nobody holds id %d in your game (what it shows then is not known)" % seat)
        what = name or u[:8]
        out.append(("plays a character you have as another id: %s is id %d for them, id %d for you; %s" % (
            what, seat, here[1], shows)) if here else
            "has a character you don't have: %s (id %d); %s" % (what, seat, shows))
    return out


def setup_diff(mine, theirs):
    """What differs, in words, from this player's side ([] when the same)."""
    out = []
    a, b = {m[0]: m for m in mine["m"]}, {m[0]: m for m in theirs["m"]}
    only_them = [b[i][2] or i for i in sorted(b) if i not in a]
    only_me = [a[i][2] or i for i in sorted(a) if i not in b]
    other = [a[i][2] or i for i in sorted(a) if i in b and a[i][1] != b[i][1]]
    if only_them:
        out.append("you don't have " + _list(only_them))
    if only_me:
        out.append("they don't have " + _list(only_me))
    if other:
        out.append("a different version or settings of " + _list(other))
    ca, cb = {c[0]: c for c in mine["c"]}, {c[0]: c for c in theirs["c"]}
    diff = ["chapter %d (theirs: %s)" % (n, cb[n][2] or "?") for n in sorted(ca) if n in cb and ca[n][1] != cb[n][1]]
    gone = ["chapter %d" % n for n in sorted(cb) if n not in ca]
    extra = ["chapter %d" % n for n in sorted(ca) if n not in cb]
    if diff:
        out.append("different levels at " + _list(diff))
    if gone:
        out.append("you don't have " + _list(gone))
    if extra:
        out.append("they don't have " + _list(extra))
    return out


# ---------------------------------------------------------------- the Online panel's controller
def _print_log(m):
    """The default log: print, never raising on a console that can't show a name (a CJK Steam name in cp1252)."""
    line = "[online] %s" % m
    try:
        print(line)
    except UnicodeEncodeError:
        enc = getattr(sys.stdout, "encoding", None) or "ascii"
        print(line.encode(enc, "replace").decode(enc, "replace"))
    except (OSError, ValueError, AttributeError):   # (no console)
        pass


class Online:
    """Host / join / launch / leave, the Steam lobby, and the bridge while the game runs.

    steam: a factory -> an object like steamapi.Steam (or a fake in tests). game: callables
    {running(), launch(), toml_path(), exe()}. Everything Steam runs on one worker thread (tick); the page reads
    state()."""

    SETUP_EVERY = 120.0   # s between looks at this player's own setup while in a room (installs can change it)

    def __init__(self, data_dir, steam_factory, game, log=None):
        self.data_dir, self.factory, self.game = data_dir, steam_factory, game
        self.log = log or _print_log
        self.lock = threading.RLock()
        self.steam, self.steam_error = None, ""
        self.lobby, self.phase, self.msg = None, "idle", ""
        self.joining = None   # (lobby id while JoinLobby is pending)
        self.slots, self.names = {}, {}   # (slots: each member's instance-1 slot)
        self.table = {}      # ((member, instance) -> slot: every copy in the room, spec 8.3)
        self.v2 = set()      # (members whose Mod Loader runs copies: member data tun = 2)
        self.copies = {1}    # (this PC's instances that want a slot: instance 1 and local guests, Start Instance 2-6)
        self._copy_at = {}   # (instance -> when it asked: one not running a while later leaves the room)
        self.main_lobby = LOBBY_PORT   # (instance 1's netplay_port: where the bridge hands it lobby packets)
        self.launch_host = None   # ((member, name) of the room's host when this player's game started, if not this one)
        self._logged_table = None   # (the slot table last written to the log)
        self.bridge = None
        self._restorer = None
        self.seen_game, self.launched_at = False, 0.0
        self._thread = None
        self._stop = threading.Event()
        self.watch = None   # (the desync check while the game runs online, when it is switched on)
        self.heartbeat = Heartbeat(self.log)
        self.my_setup = None   # (set code, summary) of this player's setup, from game["setup"]()
        self._setup_at, self._setup_thread = float("-inf"), None
        # Matching the host (roomshare.py): the host's list goes to every player; the list with its files only when
        # the host allows downloads. Received lists are checked with the Import list's own check.
        self.share = None
        self.share_on = False       # (the host's "let players download" switch: per room, never remembered)
        self.host_list = None       # (on a player: {"token", "report" or None} of the host's list)
        self.host_files = None      # (on a player: the token of the host's list with files, once it is here)
        self.share_msg = ""
        self.offered = {}           # (on the host: member -> the set code of the list sent to them)
        self.my_list = None         # (on the host: (set code, path) of its exported list)
        self._bundle = None         # (on the host: (set code, path) of its list with files)
        self._bundle_lock = threading.Lock()
        # (the room share's callbacks can come on the bridge's thread, which must never wait for self.lock: they
        # queue here, and tick handles them)
        self._share_events, self._ev_lock = [], threading.Lock()
        self._asked_at = {}          # (on the host: (peer, purpose) -> when it last acted on that ask)
        self._checked_at = float("-inf")
        self._list_asked_at = float("-inf")
        self.desync_on = bool(self._settings().get("desync_check"))
        self.steady_on = self._settings().get("steady", True) is not False   # (on unless switched off)
        self.direct_on = self._settings().get("direct") is True   # (off unless the player turns it on)
        self.ch1 = set()   # (members whose Mod Loader reads control messages on CH_CONTROL: member data ch = 1)
        self._links, self._links_at, self._netlog_at = {}, float("-inf"), float("-inf")

    # -- the dialog's switches
    def _settings(self):
        try:
            with open(os.path.join(self.data_dir, SETTINGS), encoding="utf-8") as f:
                v = json.load(f)
            return v if isinstance(v, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save_setting(self, key, value):
        v = dict(self._settings(), **{key: value})
        path = os.path.join(self.data_dir, SETTINGS)
        with open(path + ".tmp", "w", encoding="utf-8", newline="\n") as f:
            json.dump(v, f, indent=1)
        os.replace(path + ".tmp", path)

    def set_steady(self, on):
        """The "Steadier connection" switch: the heartbeat (route kept warm, the Route column's state) and Steam's
        gentler send mode for game packets. Remembered; takes effect at once."""
        with self.lock:
            self._save_setting("steady", bool(on))
            self.steady_on = bool(on)
            if self.steam is not None:
                self.steam.gentle = self.steady_on
            if not self.steady_on:
                self.heartbeat.keep_only(set())

    def set_direct(self, on):
        """The "Allow direct connection" switch (off by default): Steam may then connect straight to another player
        who allows it too, which shows each of you the other's IP address; else Valve's relays only. Remembered; for
        connections made from then on (a room joined or hosted afterwards)."""
        with self.lock:
            if self.steam is not None:
                setter = getattr(self.steam, "set_direct", None)
                if setter is not None:
                    setter(bool(on))   # (raises when Steam won't go back to relays only: the switch stays on)
            self._save_setting("direct", bool(on))
            self.direct_on = bool(on)

    def set_desync(self, on):
        """The "Check for desyncs" switch: remembered, and takes effect at once in a running online game."""
        with self.lock:
            v = dict(self._settings(), desync_check=bool(on))
            path = os.path.join(self.data_dir, SETTINGS)
            with open(path + ".tmp", "w", encoding="utf-8", newline="\n") as f:
                json.dump(v, f, indent=1)
            os.replace(path + ".tmp", path)
            self.desync_on = bool(on)   # (only once it is saved)
            if self.bridge is not None:
                if self.desync_on:
                    self._start_watch()
                else:
                    self._stop_watch()

    def _start_watch(self):
        if self.watch is not None or self.bridge is None:
            return
        exe = self.game["exe"]()

        def open_game():
            from hodlib import procs
            pid = procs.find_pid(exe) if exe else None
            if pid is None:
                raise OSError("the game is not running")
            return desync.GameMemory(pid)

        self.watch = desync.Watch(self.data_dir, open_game, self.bridge.send_control,
                                  lambda m: self.names.get(m) or "a player", self.log)
        self.watch.start()
        self.log("desync check on")

    def _stop_watch(self):
        if self.watch is None:
            return
        self.watch.stop()
        self.watch = None
        self.log("desync check off")

    def _look_setup(self, now):
        """Now and then, in a thread of its own (it reads the installed files): this player's set code and summary,
        then into the lobby as member data."""
        if "setup" not in self.game or now - self._setup_at < self.SETUP_EVERY or \
                (self._setup_thread and self._setup_thread.is_alive()):
            return
        self._setup_at = now
        lobby = self.lobby

        def run():
            try:
                got = self.game["setup"]()
            except Exception as e:  # noqa: BLE001  (no game chosen, a damaged package: the notice just has less)
                self.log("could not read the setup for the room: %s" % e)
                return
            with self.lock:
                if self.lobby != lobby or self.steam is None:
                    return
                self.my_setup = got
                code, summary = got
                self.steam.set_member_data(lobby, SET_KEY, code)
                self.steam.set_member_data(lobby, SETUP_KEY, json.dumps(summary, separators=(",", ":")))
                hosting = self.steam.owner(lobby) == self.steam.my_id()
                need_list = hosting and "export_list" in self.game and \
                    ((self.my_list or ("",))[0] != code or not os.path.isfile(self.my_list[1]))
                if not hosting and self.host_list:   # (this player's setup changed: check the host's list again)
                    self.host_list["report"] = None
            if need_list:   # (the host's list, for the players to match)
                try:
                    path = self.game["export_list"](False)
                    with self.lock:
                        self.my_list = (code, path)
                except Exception as e:  # noqa: BLE001
                    self.log("could not make the room's list: %s" % e)


        self._setup_thread = threading.Thread(target=run, name="online-setup", daemon=True)
        self._setup_thread.start()

    def recheck(self):
        """This player's setup changed (an install, files chosen from their own games): look at it again at the next
        tick, not in SETUP_EVERY (in a room, everyone then sees soon how this player stands, readiness.py)."""
        self._setup_at = float("-inf")

    # -- matching the host
    LIST_CHECK_EVERY = 10.0   # s: a host list arriving more often than this waits (each check reads the setup)
    ASK_COOLDOWN = 30.0       # s between a player's asks for the files that the host acts on

    def _share_send(self, peer, data):
        """True when Steam took it (False: its send buffer is full for now, or no Steam)."""
        steam = self.steam
        return bool(steam is not None and self._ctl_send(steam, peer, pack(CONTROL_PORT, data), True))

    def _ctl_send(self, steam, peer, msg, reliable):
        """A control message: on CH_CONTROL to a Mod Loader that reads it, else on the game channel (older ones)."""
        if peer in self.ch1 and getattr(steam, "channels", False):
            return steam.send(peer, msg, reliable, channel=CH_CONTROL)
        return steam.send(peer, msg, reliable)

    def _ensure_share(self):
        if self.share is None and "share_dir" in self.game:
            self.share = roomshare.Share(
                self._share_send, self.game["share_dir"](),
                lambda *a: self._queue_share(self._got_file, a), lambda *a: self._queue_share(self._asked, a),
                lambda *a: self._queue_share(self._refused, a), self.log)
        return self.share

    def _queue_share(self, fn, args):
        with self._ev_lock:
            if len(self._share_events) < 64:
                self._share_events.append((fn, args))

    def _share_events_run(self):
        """In tick, under self.lock: what the room share's callbacks queued."""
        with self._ev_lock:
            evs, self._share_events = self._share_events, []
        for fn, args in evs:
            fn(*args)

    def _got_file(self, peer, purpose, token, path):
        """A file from the host arrived whole."""
        if purpose == roomshare.LIST:
            self.host_list = {"token": token, "report": None}
        else:
            self.host_files, self.share_msg = token, ""

    def _check_round(self):
        """A player: check a host list that came (not more often than LIST_CHECK_EVERY, one at a time)."""
        hl = self.host_list
        if not hl or hl["report"] is not None or hl.get("checking"):
            return
        now = time.monotonic()
        if now - self._checked_at < self.LIST_CHECK_EVERY:
            return
        self._checked_at, hl["checking"] = now, True
        threading.Thread(target=self._check_host_list, args=(hl["token"],), name="online-check", daemon=True).start()

    def _check_host_list(self, token):
        try:
            report = self.game["check_list"](token)
        except Exception as e:  # noqa: BLE001
            report = {"error": str(e)}
        with self.lock:
            if self.host_list and self.host_list["token"] == token:
                self.host_list["report"] = report
                self.host_list["checking"] = False
                self._publish_ready(report)

    def _publish_ready(self, report):
        """Under self.lock: how this player stands against the host's list (what they are missing, or have but not
        fully configured for play), for everyone in the room (readiness.py; information only). A list that could not
        be checked says nothing."""
        if self.lobby is None or self.steam is None:
            return
        ok = report and not report.get("error") and report.get("host_code")
        try:
            self.steam.set_member_data(self.lobby, readiness.READY_KEY,
                                       readiness.encode(report["host_code"], report.get("rows") or []) if ok else "")
        except Exception as e:  # noqa: BLE001
            self.log("could not tell the host what I can use: %s" % e)

    def _refused(self, peer, purpose, why):
        if self.share is not None and peer == self.share.accept_from:   # (only the host's answer counts)
            self.share.unwant(purpose)
            self.share_msg = "the host said no: " + why

    def _asked(self, peer, purpose):
        """A player asks the host for its list, or its list with files."""
        if self.lobby is None or self.steam is None or self.steam.owner(self.lobby) != self.steam.my_id() or \
                peer not in self.names or self.share is None:
            return
        share = self.share
        now = time.monotonic()
        if share.sending(peer, purpose):
            if purpose != roomshare.LIST:   # (they ask again: theirs stopped; ours goes on, so they get an answer)
                share.refuse(peer, purpose, "it is still on its way from the host: ask again once that ends")
            return
        if purpose == roomshare.LIST:
            if now - self._asked_at.get((peer, purpose), float("-inf")) >= self.LIST_CHECK_EVERY:
                self._asked_at[(peer, purpose)] = now
                self.offered.pop(peer, None)   # (sent again on the next round)
            return
        if not self.share_on:
            share.refuse(peer, purpose, "the host hasn't allowed downloads")
            return
        if self.phase not in ("hosting", "joined"):
            share.refuse(peer, purpose, "the host is playing: ask again in the room before the game starts")
            return
        if now - self._asked_at.get((peer, purpose), float("-inf")) < self.ASK_COOLDOWN:
            share.refuse(peer, purpose, "asked again too soon: try again in half a minute")
            return
        self._asked_at[(peer, purpose)] = now
        threading.Thread(target=self._serve_bundle, args=(peer,), name="online-serve", daemon=True).start()

    def _serve_bundle(self, peer):
        with self._bundle_lock:   # (one export at a time; the same setup is exported once)
            code = (self.my_setup or ("",))[0]
            if not self._bundle or self._bundle[0] != code or not os.path.isfile(self._bundle[1]):
                try:
                    self._bundle = (code, self.game["export_list"](True))
                except Exception as e:  # noqa: BLE001
                    self.log("could not make the list with files: %s" % e)
                    if self.share:
                        self.share.refuse(peer, roomshare.BUNDLE, "the host's files could not be packed (%s)" % e)
                    return
            path = self._bundle[1]
        with self.lock:   # (the export can take minutes: still allowed, still in the room before the game?)
            if not self.share or peer not in self.names:
                return
            if not self.share_on or self.phase not in ("hosting", "joined"):
                self.share.refuse(peer, roomshare.BUNDLE, "the host stopped downloads or started the game")
                return
            self.log("sending my chapters and game mods to %s" % (self.names.get(peer) or "a player"))
            self.share.offer(peer, roomshare.BUNDLE, path)

    def _share_round(self, members, me):
        """Each tick in a room: who files are taken from, and (on the host) the list to players who lack it."""
        share = self._ensure_share()
        if share is None:
            return
        owner = self.steam.owner(self.lobby)
        if share.accept_from != (owner if owner != me else None):   # (a new host: what came from the old one is stale)
            self.host_list, self.host_files, self.share_msg = None, None, ""
            self._publish_ready(None)   # (and what this player said of the old host's list)
        share.set_source(owner if owner != me else None)
        share.tick()
        if self.phase not in ("hosting", "joined"):   # (the game runs or starts: no files beside it)
            share.stop(roomshare.BUNDLE)
        self._share_events_run()
        if owner != me:
            self.offered = {}
            self.share_on = False   # (not the host now: a switch set as host does not come back if it is again)
            self._check_round()
            now = time.monotonic()
            if self.host_list is None and share.progress(roomshare.LIST) is None and now - self._list_asked_at > 15.0:
                self._list_asked_at = now   # (no list yet: an offer may have come before we knew the host; ask)
                share.ask(owner, roomshare.LIST)
            return
        if self.my_list and os.path.isfile(self.my_list[1]):
            for m in members:
                if m != me and self.offered.get(m) != self.my_list[0] and \
                        share.offer(m, roomshare.LIST, self.my_list[1]) is not False:
                    self.offered[m] = self.my_list[0]

    def set_share(self, on):
        """The host's "let players download my chapters and game mods" switch (this room only)."""
        with self.lock:
            if self.lobby is None or self.steam is None or self.steam.owner(self.lobby) != self.steam.my_id():
                raise RuntimeError("only the room's host can allow downloads")
            self.share_on = bool(on)   # (this Mod Loader's own choice: the only thing _asked trusts)
            if on:
                self.steam.set_lobby_data(self.lobby, "share_by", str(self.steam.my_id()))
            else:
                self.steam.delete_lobby_data(self.lobby, "share_by")
            self.steam.set_lobby_data(self.lobby, "share", "1" if on else "0")

    def fetch(self):
        """A player asks the host for the list with its files (only when the host allows it)."""
        with self.lock:
            if self.lobby is None or self.steam is None:
                raise RuntimeError("join a room first")
            owner = self.steam.owner(self.lobby)
            if owner == self.steam.my_id():
                raise RuntimeError("you are the host")
            if not self._share_allowed():
                raise RuntimeError("the host hasn't allowed downloads")
            if self.phase not in ("hosting", "joined"):
                raise RuntimeError("get the files in the room, before the game starts")
            share = self._ensure_share()
            if share.expecting(roomshare.BUNDLE) or share.progress(roomshare.BUNDLE):
                return   # (asked already: on its way)
            share.want(roomshare.BUNDLE)
            share.ask(owner, roomshare.BUNDLE)
            self.host_files, self.share_msg = None, "asked the host for the files (it packs them first)..."

    def _room_state(self, me):
        owner = self.steam.owner(self.lobby)
        share = self.share
        rep = (self.host_list or {}).get("report")
        prog = share.progress(roomshare.BUNDLE) if share else None
        return {"host": owner == me, "share_on": self.share_on if owner == me else self._share_allowed(),
                "asked": bool(share and share.expecting(roomshare.BUNDLE)),
                "list": None if not self.host_list else {"token": self.host_list["token"], "report": rep},
                "files": self.host_files, "progress": list(prog) if prog else None, "msg": self.share_msg}

    def _lacks(self, owner):
        """{member: room_lines} for every player in the room but the host (readiness.py): the host's chapters and
        game mods they are missing, or have but not fully configured for play; None when unknown (an older Mod
        Loader, or checked against an older host setup). Everyone sees it; information only: they still play."""
        out = {}
        try:   # (another player's data never breaks the dialog)
            host_code = self.steam.get_member_data(self.lobby, owner, SET_KEY)
        except Exception:  # noqa: BLE001
            host_code = ""
        for m in self.names:
            if m == owner:
                continue
            try:
                out[m] = readiness.room_lines(readiness.decode(
                    self.steam.get_member_data(self.lobby, m, readiness.READY_KEY)), host_code)
            except Exception as e:  # noqa: BLE001
                self.log("a player's readiness could not be read: %s" % e)
                out[m] = None
        return out

    def _chars(self, me):
        """{member: char_lines} for every other player in the room (their seated characters this player's game doesn't
        hold at the same id); none until this player's own setup is known."""
        if self.my_setup is None:
            return {}
        out = {}
        for m in self.names:
            if m == me:
                continue
            try:   # (another player's data never breaks the dialog)
                out[m] = char_lines(self.my_setup[1], read_summary(self.steam.get_member_data(self.lobby, m, SETUP_KEY)))
            except Exception as e:  # noqa: BLE001
                self.log("a player's characters could not be read: %s" % e)
        return out

    def _setups(self, me, lacks=None):
        """[{name, set, differences}] for every other player whose setup differs from this player's (not for those
        whose per-player row names what they lack, nor the host when this player's own row does)."""
        if self.my_setup is None:
            return []
        code, summary = self.my_setup
        lacks = lacks or {}
        owner = self.steam.owner(self.lobby)
        out = []
        for m in self.names:
            if m == me or lacks.get(m) or (m == owner and lacks.get(me)):   # (a row that names what is missing
                # says it; an empty one doesn't cover options, package numbers or order: the note still does)
                continue
            try:   # (another player's data never breaks the dialog)
                theirs = self.steam.get_member_data(self.lobby, m, SET_KEY)
                if not theirs or theirs == code:   # (the same, or an older Mod Loader that doesn't share it)
                    continue
                s = read_summary(self.steam.get_member_data(self.lobby, m, SETUP_KEY))
                diff = setup_diff(summary, s) if s else []
                if s and not diff:   # (the set code also counts package numbers and the game mods' order)
                    diff = ["the same chapters and game mods, at other package numbers or in another order"]
                out.append({"name": self.names.get(m) or "a player", "set": theirs[:9], "differences": diff})
            except Exception as e:  # noqa: BLE001
                self.log("a player's setup could not be read: %s" % e)
        return out

    def _control(self, peer, data):
        """A control-channel message from a player in the room (from the bridge's thread, or tick before a launch)."""
        if not data:
            return
        if data[0] == HB_KIND and not self.steady_on:   # (switched off: no heartbeat state)
            return
        if data[0] == roomshare.KIND:
            share = self.share
            if share is not None:
                share.handle(peer, data)
        elif data[0] == HB_KIND:
            self.heartbeat.received(peer, data, time.monotonic())
        elif data[0] == desync.MSG_KIND:
            w = self.watch
            if w is not None:
                w.received(peer, data)

    def _beat(self):
        """Heartbeats out; and with no bridge running (in the room before Start), what Steam has for us in."""
        me = self.steam.my_id()
        others = [m for m in self.names if m != me]
        msg = self.heartbeat.due(time.monotonic()) if self.steady_on else None
        if msg is not None:
            for m in others:
                self._ctl_send(self.steam, m, pack(CONTROL_PORT, msg), False)
        if self.bridge is None:
            # (a game packet now comes from a player who already started; our game isn't running to take it, so it
            # goes, as it did when it waited in Steam's queue until a bridge started ahead of the game; the game
            # searches again while its search page is open)
            got_all = list(self.steam.receive())
            if getattr(self.steam, "channels", False):
                got_all += self.steam.receive(64, channel=CH_CONTROL)
            for peer, raw in got_all:
                got = unpack(raw, (CONTROL_PORT,))
                if got is not None and peer in others:
                    self._control(peer, got[1])

    # -- Steam
    def _ensure_steam(self):
        if self.steam is None:
            try:
                steam = self.factory()
                steam.gentle = self.steady_on
                if self.direct_on and hasattr(steam, "set_direct"):   # (before any session: Steam reads it then)
                    try:
                        steam.set_direct(True)
                    except Exception as e:  # noqa: BLE001  (relays only, as without the switch)
                        self.log("direct connection could not be allowed: %s" % e)
                self.steam, self.steam_error = steam, ""
            except Exception as e:  # noqa: BLE001  (no DLL, Steam not running, not signed in: shown on the page)
                self.steam_error = str(e)
                raise RuntimeError(self.steam_error) from None
        if self._thread is None:
            self._stop.clear()
            self._thread = threading.Thread(target=self._loop, name="steam-online", daemon=True)
            self._thread.start()
        return self.steam

    def _loop(self):
        while not self._stop.is_set():
            try:
                self.tick()
            except Exception as e:  # noqa: BLE001
                self.log("tick: %s: %s" % (type(e).__name__, e))
            time.sleep(0.05)

    def tick(self):
        with self.lock:
            if self.steam is None:
                return
            for ev in self.steam.poll():
                self._event(ev)
            if self.lobby is not None:
                self._refresh()
                self._beat()
                self._look_links(time.monotonic())
                if self.phase in ("hosting", "joined"):
                    self._look_setup(time.monotonic())
            if self.phase == "playing":
                self._watch_game()
                if self.phase == "playing":
                    self._watch_guests()
                    self._watch_host()

    def _event(self, ev):
        kind = ev.get("kind")
        if kind == "created" and self.phase != "creating":   # (left before Steam answered: not wanted any more)
            if ev.get("ok") and ev.get("lobby"):
                self.steam.leave_lobby(ev["lobby"])
            return
        if kind == "created":
            if ev.get("ok"):
                self.lobby, self.phase, self.msg = ev["lobby"], "hosting", ""
                self.steam.set_lobby_data(self.lobby, LOBBY_TAG, "1")
                self.steam.set_lobby_data(self.lobby, "ver", game_version(self.game["exe"]()))
                self._announce()
                self.log("room %s made" % encode_code(self.lobby))
            else:
                self.phase, self.msg = "idle", "Steam could not make the room (%s)" % ev.get("why", "error")
        elif kind == "entered":
            if self.phase == "creating":   # (the owner's own entry into the room being made: "created" follows)
                return
            if ev.get("lobby") != self.joining:
                if ev.get("ok") and ev.get("lobby") and ev["lobby"] != self.lobby:   # (a join called off by Leave)
                    self.steam.leave_lobby(ev["lobby"])
                return
            self.joining = None
            if not ev.get("ok"):
                self.phase, self.msg = "idle", "could not join the room (%s)" % ev.get("why", "error")
                return
            if self.steam.get_lobby_data(ev["lobby"], LOBBY_TAG) != "1":
                self.steam.leave_lobby(ev["lobby"])
                self.phase, self.msg = "idle", "that code is not a Harmony of Despair room"
                return
            self.lobby, self.phase, self.msg = ev["lobby"], "joined", ""
            self._announce()

    def _announce(self):
        """This Mod Loader's member data: it runs copies (tun = 2), and which of its instances want a slot."""
        self.steam.set_member_data(self.lobby, TUN_KEY, TUN_VERSION)
        self.steam.set_member_data(self.lobby, COPIES_KEY, ",".join(str(n) for n in sorted(self.copies)))
        if getattr(self.steam, "channels", False):
            self.steam.set_member_data(self.lobby, CH_KEY, CH_VERSION)

    def _own_room_keys(self, data, me):
        """On the owner, each tick: the room keys that speak for the owner say what THIS owner chose. Steam keeps lobby
        data when an owner leaves, so a new owner would otherwise inherit the old one's download consent (`share`) and
        game version (`ver`). The switch is this Mod Loader's own (self.share_on, off until set_share here)."""
        want = {"share": "1" if self.share_on else "0", "share_by": str(me) if self.share_on else None,
                "ver": game_version(self.game["exe"]()) or None}
        for key, val in want.items():
            if val is None:
                if key in data:
                    self.steam.delete_lobby_data(self.lobby, key)
            elif data.get(key) != val:
                self.steam.set_lobby_data(self.lobby, key, val)

    def _share_allowed(self):
        """Downloads are allowed only when `share` is on AND it was set by the current owner (`share_by`): a switch
        left behind by an owner who has gone counts as off, even before the new owner's next tick rewrites it."""
        owner = self.steam.owner(self.lobby)
        return self.steam.get_lobby_data(self.lobby, "share") == "1" and \
            self.steam.get_lobby_data(self.lobby, "share_by") == str(owner)

    def _refresh(self):
        members = self.steam.members(self.lobby)
        me = self.steam.my_id()
        if me not in members:   # (left, or kicked: Steam's own view)
            return
        data = self.steam.lobby_data(self.lobby)
        self.v2 = {m for m in members if self.steam.get_member_data(self.lobby, m, TUN_KEY) == TUN_VERSION} | {me}
        self.ch1 = {m for m in members if m != me and self.steam.get_member_data(self.lobby, m, CH_KEY) == CH_VERSION}
        if self.steam.owner(self.lobby) == me:   # (its own wants from memory: never waits on Steam's copy of them)
            wants = {m: sorted(self.copies) if m == me else
                     parse_copies(self.steam.get_member_data(self.lobby, m, COPIES_KEY)) if m in self.v2 else [1]
                     for m in members}
            want = allocate_copies(wants, read_table(data, members))
            for m in members:
                first = want.get((m, 1))
                mine = {i: n for (x, i), n in want.items() if x == m}
                for key, val in (("vip:%d" % m, None if first is None else str(first)),
                                 ("vips:%d" % m, format_vips(mine) if mine else None)):
                    if val is None:
                        if key in data:
                            self.steam.delete_lobby_data(self.lobby, key)
                    elif data.get(key) != val:
                        self.steam.set_lobby_data(self.lobby, key, val)
            for key in data:   # (members who left)
                if key.startswith(("vip:", "vips:")):
                    try:
                        gone = int(key.partition(":")[2]) not in members
                    except ValueError:
                        gone = False
                    if gone:
                        self.steam.delete_lobby_data(self.lobby, key)
            self._own_room_keys(data, me)
            self.table = want
        else:
            self.table = read_table(data, members)
        self.slots = {m: n for (m, i), n in self.table.items() if i == 1}
        self.names = {m: self.steam.persona(m) for m in members}
        if self.table != self._logged_table:   # (for testers: who has which stand-in address, guests too)
            self._logged_table = dict(self.table)
            self.log("room slots: " + (", ".join(row["text"] for row in self._slot_rows()) or "none"))
        self.steam.allow_peers(set(members) - {me})
        self._share_round(members, me)
        if self.bridge is not None:
            self._bridge_tables(me)
        self.heartbeat.keep_only(set(members) - {me})
        if self.watch is not None:
            self.watch.keep_only(set(members) - {me})

    def _slot_rows(self):
        """The slot table for the page and the log: [{slot, address, member, name, instance, text}] by slot."""
        out = []
        for (m, i), n in sorted(self.table.items(), key=lambda x: x[1]):
            name = self.names.get(m) or str(m)
            out.append({"slot": n, "address": VIP % n, "member": str(m), "name": name, "instance": i,
                        "text": "%s %s%s" % (VIP % n, name, "" if i == 1 else " (local guest %d)" % i)})
        return out

    def _watch_host(self):
        """While playing: the room's host (when the game started) left the room. Alone now (no other member, no
        local guest): leave too, and say why (the game itself plays on alone); with others still there, or this PC's
        own guests: say so once (the game moves its team's host by itself)."""
        if self.launch_host is None or self.launch_host[0] in self.names:
            return
        me = self.steam.my_id()
        name = self.launch_host[1] or "the host"
        if not [m for m in self.names if m != me] and self.copies <= {1}:   # (local guests are company: they stay)
            self.leave("the room's host (%s) left and nobody else is in the room, so you left it too: your game "
                       "plays on alone, and your online settings go back when you close it" % name)
            return
        owner = self.steam.owner(self.lobby)
        if owner not in self.names:   # (Steam hasn't named the new owner yet: the next tick looks again)
            return
        self.launch_host = None if owner == me else (owner, self.names.get(owner, ""))
        self.msg = "the room's host (%s) left the room; %s now (the game picks its team's new host itself)" % (
            name, "you hold it" if owner == me else "%s holds it" % (self.names.get(owner) or "another player"))

    def _bridge_tables(self, me):
        """The bridge's peers (every slot of the others) and this PC's copies (instance 1 always)."""
        self.bridge.set_peers({n: m for (m, i), n in self.table.items() if m != me},
                              {m: n for m, n in self.slots.items() if m != me}, self.v2, self.ch1)
        local = {n: instance_ports(i, self.main_lobby) for (m, i), n in self.table.items()
                 if m == me and i in self.copies and n != self.bridge.own}
        local[self.bridge.own] = instance_ports(1, self.main_lobby)
        self.bridge.set_local(local)

    def _read_slots(self):
        """{member: instance-1 slot} from the lobby data."""
        out = {}
        for k, v in self.steam.lobby_data(self.lobby).items():
            if k.startswith("vip:"):
                try:
                    out[int(k[4:])] = int(v)
                except ValueError:
                    pass
        return out

    # -- local guests: Start Instance 2-6 in the room (spec section 8.6)
    def older_members(self):
        """Names of the room's members whose Mod Loader can't carry copies."""
        with self.lock:
            if self.lobby is None or self.steam is None:
                return []
            me = self.steam.my_id()
            return [self.names.get(m) or "a player" for m in self.names if m != me and m not in self.v2]

    def guest_slot(self, n, wait=10.0):
        """A slot in the room for this PC's instance n (2-6), or None when not playing in a room (the instances then
        meet through the room server, as before). Asks the room's host and waits for the answer; RuntimeError with
        the reason when there is none."""
        with self.lock:
            if self.lobby is None or self.phase not in ("launching", "playing") or self.bridge is None:
                return None
            old = self.older_members()
            if old:
                raise RuntimeError("%s %s an older Mod Loader: local guests need everyone in the room on this version"
                                   % (", ".join(old), "has" if len(old) == 1 else "have"))
            lobby, me = self.lobby, self.steam.my_id()
            self.copies.add(int(n))
            self._copy_at[int(n)] = time.monotonic()
            self._announce()
        end = time.monotonic() + wait
        while True:
            with self.lock:
                if self.lobby != lobby or self.bridge is None:
                    break
                slot = self.table.get((me, int(n)))
                if slot:
                    self._bridge_tables(me)   # (the bridge knows the copy before it starts)
                    return slot
            if time.monotonic() > end:
                break
            time.sleep(0.1)
        self.guest_gone(n)
        raise RuntimeError("the room has no place for it (six players and guests in all, or the room's host's Mod "
                           "Loader did not answer)")

    def guest_values(self, n, slot, toml_path):
        """(toml values, start variables) of local guest n in `slot`: the tunnel's settings with its own address,
        name and ports (spec 8.6)."""
        with self.lock:
            me = self.steam.my_id()
            names = unique_names({k: self.names.get(m) or "Player" for m, k in self.slots.items()})
            base = names.get(self.slots.get(me), "Player")
        name = cut_name(instances.instance_name(base, int(n)))
        with self.lock:
            if int(n) in self._copy_at:   # (its folder is ready, the start follows: the 20 s count starts now)
                self._copy_at[int(n)] = time.monotonic()
        vals = netplay_values(slot, name, remote_port_for(toml_path))
        ports = instance_ports(int(n))
        vals["netplay_port"] = str(ports[LOBBY_PORT])
        return vals, {"HOD_GAME_PORT": str(ports[GAME_PORT])}

    def guest_gone(self, n):
        """Local guest n closed (or never started): its slot goes back to the room."""
        with self.lock:
            if int(n) == 1 or int(n) not in self.copies:
                return
            self.copies.discard(int(n))
            self._copy_at.pop(int(n), None)
            if self.lobby is not None and self.steam is not None:
                self._announce()
                if self.bridge is not None:
                    self._bridge_tables(self.steam.my_id())

    def _watch_guests(self):
        running = self.game.get("instance_running")
        if running is None:
            return
        now = time.monotonic()
        for n in sorted(self.copies - {1}):
            if now - self._copy_at.get(n, now) > 20.0 and not running(n):   # (a start takes a moment)
                self.guest_gone(n)

    # -- the page's actions
    def _leave_stale(self, keep=None):
        """Before a new host or join: a room left over from an earlier session (e.g. a launch that was refused, then
        its host left and Steam made this player the owner of an empty room) is left first, while no game of this
        room runs. keep: the lobby asked for: already in it, nothing changes (True). A starting or running game
        still refuses: its settings point at the current room."""
        if self.phase == "idle":
            return False
        if keep is not None and self.phase == "joined" and self.lobby == keep:
            return True
        if self.phase in ("launching", "playing") or self.bridge is not None:
            raise RuntimeError("leave the current room first: its game is starting or running")
        old = self.phase
        self.leave()
        self.log("left the earlier room (%s) for a new %s" % (old, "join" if keep is not None else "room"))
        return False

    def host(self):
        with self.lock:
            if self.phase == "hosting" and self.lobby is not None and self.bridge is None:
                return   # (already hosting a room: the same room, no new code)
            self._leave_stale()
            st = self._ensure_steam()
            st.create_lobby(MAX_PLAYERS)
            self.phase, self.msg = "creating", "making the room..."

    def join(self, code):
        lobby = decode_code(code)
        if not is_lobby_id(lobby):
            raise ValueError("that is not a room code (check the letters)")
        with self.lock:
            if self._leave_stale(keep=lobby):
                return   # (already in that room)
            st = self._ensure_steam()
            self.joining = lobby
            st.join_lobby(lobby)
            self.phase, self.msg = "joining", "joining the room..."

    def leave(self, why=""):
        with self.lock:
            self._end_game()
            if self.lobby is not None and self.steam is not None:
                self.steam.leave_lobby(self.lobby)
            if self.joining is not None and self.steam is not None:
                self.steam.leave_lobby(self.joining)
            if self.steam is not None:
                self.steam.allow_peers(set())
            self.lobby, self.joining, self.phase, self.msg = None, None, "idle", why
            self.slots, self.names, self.table, self.v2 = {}, {}, {}, set()
            self.copies, self._copy_at = {1}, {}
            self.launch_host, self._logged_table = None, None
            self.heartbeat.keep_only(set())
            self.my_setup, self._setup_at = None, float("-inf")
            if self.share is not None:
                self.share.close()
            self.share, self.share_on, self.host_list, self.host_files, self.share_msg = None, False, None, None, ""
            self.offered, self.my_list, self._asked_at = {}, None, {}
            self._checked_at = self._list_asked_at = float("-inf")
            with self._ev_lock:
                self._share_events = []

    def launch(self, anyway=False):
        """anyway: start even when an installed chapter needs a game mod that is off here (the Mod Loader's own
        refusal, on purpose: a test of a mixed room, or a player who accepts what may go wrong)."""
        with self.lock:
            if self.lobby is None or self.phase not in ("hosting", "joined"):
                raise RuntimeError("host or join a room first")
            me = self.steam.my_id()
            own = self.slots.get(me)
            if not own:
                raise RuntimeError("waiting for the room's host to give you a place: try again in a moment")
            if self.game["running"]():
                raise RuntimeError("close the game first: it reads the online settings only when it starts")
            path = self.game["toml_path"]()
            if not path or not os.path.isfile(path):
                raise RuntimeError("the game's settings file (harmonyrecomp.toml) was not found")
            by_slot = {n: self.names.get(m) or "Player" for m, n in self.slots.items()}
            name = unique_names(by_slot)[own]
            write_netplay(path, netplay_values(own, name, remote_port_for(path)), self.data_dir)
            try:
                lp = int(instances._unquote(instances.toml_values("\n".join(_read(path)[0])).get("netplay_port", "")))
            except (ValueError, OSError, UnicodeDecodeError):
                lp = LOBBY_PORT
            self.main_lobby = lp if 1 <= lp <= 65535 else LOBBY_PORT
            if self.share is not None:   # (the game starts: files stop, both ways)
                self.share.stop(roomshare.BUNDLE)
            owner = self.steam.owner(self.lobby)   # (only a known other member: else never left on its account)
            self.launch_host = (owner, self.names[owner]) if owner != me and owner in self.names else None
            bridge = self.bridge = Bridge(self.steam, own, log=self.log)
            self.bridge.on_control = self._control
            self._bridge_tables(me)
            self.bridge.start()
            if self.desync_on:
                try:
                    self._start_watch()
                except Exception as e:  # noqa: BLE001  (the check never stops the game from starting)
                    self.watch = None
                    self.log("desync check could not start: %s" % e)
            before, self.phase, self.msg = self.phase, "launching", "starting the game..."
        # (the start can wait for a build: Steam's callbacks, the player list and the page go on meanwhile)
        try:
            if anyway:
                self.game["launch"](anyway=True)
            else:
                self.game["launch"]()
        except BaseException:
            with self.lock:
                if self.bridge is bridge:
                    self._end_game()
                    if self.phase == "launching":
                        self.phase, self.msg = before, ""
            raise
        with self.lock:
            if self.phase == "launching" and self.bridge is bridge:   # (not left meanwhile)
                self.phase, self.seen_game, self.launched_at = "playing", False, time.time()
                self.msg = "the game is starting: use Search in the game's online menu to find the host's team"

    def _watch_game(self):
        if self.game["running"]():
            self.seen_game = True
        elif self.seen_game or time.time() - self.launched_at > 600:   # (a start may wait for a build first)
            self.leave("the game was closed: left the room and put your online settings back")

    def _end_game(self):
        self._stop_watch()
        if self.bridge is not None:
            self.bridge.stop()
            self.bridge = None
        self.restore_when_closed()

    def restore_when_closed(self):
        """Put the player's online settings back now, or once the game is closed (it could write its settings
        file while it runs: its own Save in the F6 menu writes every setting). Also from the backup next to the
        game's settings file (a crash, then a fresh or moved tools folder)."""
        if not pending(self.data_dir, self._toml()):
            return
        try:
            running = self.game["running"]()
        except Exception:  # noqa: BLE001
            running = True
        if not running:
            try:
                restore_pending(self.data_dir, self._toml())
                self._settings_back()
            except (OSError, ValueError) as e:   # (ValueError: a settings file that is not UTF-8)
                self.log("could not put the online settings back yet: %s" % e)
                running = True
        if running and not (self._restorer and self._restorer.is_alive()):
            self._restorer = threading.Thread(target=self._restore_later, name="online-restore", daemon=True)
            self._restorer.start()

    def _settings_back(self):
        """The settings were put back: say so after the reason it left (which stays readable)."""
        back = " [your game closed: your online settings are back]"
        if self.phase == "idle" and self.msg and not self.msg.endswith(back):
            self.msg += back

    def _toml(self):
        """The game's settings file, or None (no game chosen, or not Wrexxial's build)."""
        try:
            return self.game["toml_path"]() or None
        except Exception:  # noqa: BLE001
            return None

    def _restore_later(self):
        wait = 2.0
        while pending(self.data_dir, self._toml()):
            if self._stop.wait(wait):   # (the loader is closing; never waits while holding the lock)
                return
            wait = 2.0
            with self.lock:
                if self.bridge is not None:   # (a new launch took over the backup)
                    return
                try:
                    if self.game["running"]():
                        continue
                    restore_pending(self.data_dir, self._toml())
                    self._settings_back()
                except (OSError, ValueError) as e:
                    self.log("could not put the online settings back yet: %s" % e)
                    wait = 30.0   # (a file that stays unreadable: not a log line every 2 s)

    def shutdown(self):
        """The loader is closing."""
        self._stop.set()
        try:
            self.leave()
        except Exception:  # noqa: BLE001
            pass
        if self.steam is not None:
            try:
                self.steam.shutdown()
            except Exception:  # noqa: BLE001
                pass

    LINKS_EVERY, NETLOG_EVERY = 1.0, 30.0   # s

    def _look_links(self, now):
        """Once a second, under self.lock: Steam's view of each other player (steamapi.Steam.link: ping, route, queue,
        rate; it also moves a peer with a long queue to NoDelay). Every NETLOG_EVERY s while playing: one log line of
        it with the bridge's counters and latency (the before/after measurement of the lag work, T-online-steam-lag)."""
        if now - self._links_at < self.LINKS_EVERY:
            return
        self._links_at = now
        look = getattr(self.steam, "link", None) or getattr(self.steam, "quality", None)
        me = self.steam.my_id()
        self._links = {m: look(m) for m in self.names if m != me} if look is not None else {}
        if self.phase == "playing" and self.bridge is not None and now - self._netlog_at >= self.NETLOG_EVERY:
            self._netlog_at = now
            self.log("net: " + self.net_summary())

    def net_summary(self):
        """One line: each player's ping, route, Steam queue and send rate; the bridge's packets and latency."""
        parts = []
        for m, q in sorted(self._links.items()):
            who = self.names.get(m) or "a player"
            if not q:
                parts.append("%s not connected" % who)
                continue
            parts.append("%s %s ms %s, queue %s ms, out %s KB/s of %s%s" % (
                who, q.get("ping"), q.get("route") or "?", q.get("queue_ms"), q.get("out_kbs"), q.get("rate_kbs"),
                ", nodelay" if q.get("nodelay") else ""))
        b = self.bridge
        if b is not None:
            s, li, lo = b.stats, b.lat["in"].snapshot(), b.lat["out"].snapshot()
            parts.append("bridge out %d in %d dropped %d big %d (max %d B); in %s; out %s" % (
                s["out"], s["in"], s["dropped"], s["big"], s["max_bytes"],
                "p50 %s p95 %s max %s ms" % (li["p50"], li["p95"], li["max"]) if li["n"] else "-",
                "p50 %s p95 %s max %s ms" % (lo["p50"], lo["p95"], lo["max"]) if lo["n"] else "-"))
        return "; ".join(parts) or "nobody else"

    def _link(self, m):
        """A player's connection for the table: the heartbeat's state and loss, and Steam's own quality."""
        q = self._links.get(m) or {}
        out = {"route": q.get("route") or "relay", "queue_ms": None if q.get("queue_ms") is None
               else round(q["queue_ms"], 1), "rate_kbs": q.get("rate_kbs"), "out_kbs": q.get("out_kbs")}
        if not self.steady_on:
            return out
        hb = self.heartbeat.status(m, time.monotonic(), self.names.get(m) or "a player")
        worst = min([x for x in (q.get("local"), q.get("remote")) if x is not None], default=None)
        return dict(out, link=hb["state"], loss=None if hb["loss"] is None else round(hb["loss"] * 100),
                    silent=round(hb["silent"]), quality=None if worst is None else round(worst * 100))

    # -- for the page
    def state(self, steam_status):
        with self.lock:
            me = self.steam.my_id() if self.steam is not None else None
            ver = ""
            players, setups, room = [], [], None
            if self.lobby is not None:
                owner = self.steam.owner(self.lobby)
                lacks = self._lacks(owner)
                chars = self._chars(me)
                for m, n in sorted(self.slots.items(), key=lambda x: x[1]):
                    # (every placed player's stand-in address: the one the game shows in its logs for them)
                    players.append(dict({"name": self.names.get(m, ""), "address": VIP % n,
                                         "placed": True, "me": m == me,
                                         "host": m == owner, "lacks": lacks.get(m), "characters": chars.get(m, []),
                                         "ping": None if m == me else self.steam.ping(m), "route": "relay"},
                                        **({} if m == me else self._link(m))))
                for (m, i), n in sorted(self.table.items(), key=lambda x: x[1]):
                    if i != 1:   # (a player's local guest: Start Instance i on their PC)
                        players.append(dict({"name": "%s (local guest %d)" % (self.names.get(m, ""), i),
                                             "address": VIP % n, "placed": True, "me": m == me, "guest": i,
                                             "host": False, "lacks": None, "characters": [],
                                             "ping": None if m == me else self.steam.ping(m), "route": "relay"},
                                            **({} if m == me else self._link(m))))
                for m in self.names:
                    if m not in self.slots:
                        players.append({"name": self.names[m], "address": "", "placed": False, "me": m == me,
                                        "host": m == owner, "lacks": lacks.get(m), "characters": chars.get(m, []),
                                        "ping": None, "route": "relay"})
                ver = self.steam.get_lobby_data(self.lobby, "ver") or ""
                setups = self._setups(me, lacks)
                room = self._room_state(me)
            mine = game_version(self.game["exe"]()) if self.lobby is not None else ""
            return {"steam": dict(steam_status, error=self.steam_error, connected=self.steam is not None),
                    "phase": self.phase, "msg": self.msg,
                    "code": encode_code(self.lobby) if self.lobby is not None else "",
                    "players": players, "own_address": next((p["address"] for p in players if p["me"]), ""),
                    "version_mismatch": bool(ver and mine and ver != mine),
                    "setups": setups, "my_set": self.my_setup[0] if self.my_setup else "", "room": room,
                    "bridge": dict(self.bridge.stats, lat_in=self.bridge.lat["in"].snapshot(),
                                   lat_out=self.bridge.lat["out"].snapshot()) if self.bridge is not None else None,
                    "direct": self.direct_on,
                    "bridge_errors": dict(self.bridge.errors) if self.bridge is not None else {},
                    "netem": dict(self.bridge.netem.stats, waiting=self.bridge.netem.waiting())
                    if self.bridge is not None and self.bridge.netem is not None else None,   # (tests only)
                    "steady": self.steady_on,
                    "guests": sorted(n for (m, n) in self.table if m == me and n != 1) if self.lobby is not None else [],
                    "slots": [{k: v for k, v in r.items() if k != "text"} for r in self._slot_rows()]
                    if self.lobby is not None else [],
                    "older": [self.names.get(m) or "a player" for m in self.names if m != me and m not in self.v2]
                    if self.lobby is not None else [],
                    "desync": dict(self.watch.state() if self.watch is not None else {"status": "", "warnings": []},
                                   on=self.desync_on)}
