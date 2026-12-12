"""Steam tunnel (steamtunnel.py) without Steam: room codes, the packet format, the toml write/restore, the owner's
slot table, two bridges exchanging datagrams on loopback through a fake transport, and the Online panel's
host/join/launch/leave flow on a fake Steam. Nothing here starts the game or Steam.

  .venv/Scripts/python.exe -I tools/modloader/test_steamtunnel.py
"""
import json
import os
import shutil
import socket
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from modloader import steamtunnel as st  # noqa: E402

FAILS = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def raises(fn, *a):
    try:
        fn(*a)
    except (ValueError, RuntimeError):
        return True
    return False


LOBBY = (1 << 56) | (8 << 52) | (0x40000 << 32) | 123456789   # (universe 1, chat, lobby flag, an account number)
CLAN = (1 << 56) | (7 << 52) | 4242   # (a Steam group: not a room)


def test_codes():
    for n in (0, 1, LOBBY, (1 << 64) - 1, 0x0123456789ABCDEF):
        c = st.encode_code(n)
        check(st.decode_code(c) == n and len(c.replace("-", "")) == st.CODE_LEN, "code round trip %x -> %s" % (n, c))
    c = st.encode_code(LOBBY)
    check(st.decode_code(c.lower().replace("-", " ")) == LOBBY, "codes: case and spaces don't matter")
    check(st.decode_code(c.replace("0", "O").replace("1", "I")) == LOBBY, "codes: O and I read as 0 and 1")
    check(raises(st.decode_code, "") and raises(st.decode_code, "U" * 13) and raises(st.decode_code, "1" * 14)
          and raises(st.decode_code, "Z" * 13), "codes: empty, U, too long, over 64 bits refused")
    check(st.is_lobby_id(LOBBY) and not st.is_lobby_id(76561197960265728) and not st.is_lobby_id(CLAN),
          "a lobby ID vs a player's SteamID and a group's")
    check(st.is_lobby_id(0x0186000000000000 | (0x40000 << 32) | 99), "a real-looking lobby ID (0x0186...) passes")
    check(raises(st.encode_code, -1) and raises(st.encode_code, 1 << 64), "encode refuses out-of-range numbers")


def test_packets():
    for port in st.PORTS:
        for data in (b"", b"x", bytes(range(256)) * 5):
            check(st.unpack(st.pack(port, data)) == (port, data), "packet %d, %d bytes" % (port, len(data)))
    p = st.pack(49000, b"abc")
    check(p[:3] == b"\x01\xbf\x68" and len(p) == 6, "header: version 1, port big-endian, then the datagram")
    check(st.unpack(b"\x02" + p[1:]) is None, "wrong version dropped")
    check(st.unpack(st.pack(1234, b"abc")) is None, "unknown port dropped")
    check(st.unpack(b"\x01\xbf") is None, "too short dropped")


def test_names():
    check(st.cut_name("Alucard") == "Alucard", "short name kept")
    check(st.cut_name("A" * 20) == "A" * 15, "cut to 15 bytes")
    n = st.cut_name("ドラキュラ伯爵です")   # (3 bytes a character)
    check(len(n.encode()) <= 15 and n == "ドラキュラ", "never half a character")
    check(st.cut_name("") == "Player" and st.cut_name("\x01\x02") == "Player", "empty -> Player")
    u = st.unique_names({1: "Shanoa", 2: "shanoa", 3: "Soma"})
    check(u[1] != u[2] and u[3] == "Soma" and u[1].endswith("~1") and u[2].endswith("~2"), "same names made unique")
    long = st.unique_names({1: "X" * 15, 4: "X" * 15})
    check(all(len(v.encode()) <= 15 for v in long.values()) and long[1] != long[4], "unique names stay in 15 bytes")


TOML = ('# Runtime settings\r\nlicense_mask = 1\r\n\r\n# ---- Online co-op\r\nnetplay_enabled = false\r\n'
        'netplay_name = "Me"\r\n# netplay_ip = "26.12.34.56"\r\n# netplay_peers = "26.98.76.54"\r\nfullscreen = false\r\n')


def test_drawable_names():
    check(st.drawable_name("Alucard", 1) == "Alucard", "a Latin name kept")
    check(st.drawable_name("José Æther", 2) == "José Æther", "Latin-1 letters the fonts have kept")
    check(st.drawable_name("ドラキュラ", 3) == "Player 3", "a CJK name -> Player N")
    check(st.drawable_name("구스", 5) == "Player 5", "a Hangul name -> Player N")
    check(st.drawable_name("Ｓｏｍａ", 1) == "Soma", "full-width letters -> plain letters")
    check(st.drawable_name("Łukasz Šček", 1) == "ukasz Scek", "accents the fonts lack -> base letter "
          "(a letter with no base, like Ł, left out)")
    check(st.drawable_name("Дракула X", 4) == "X", "Cyrillic left out, Latin kept")
    check(st.drawable_name("★★", 2) == "Player 2" and st.drawable_name("", 6) == "Player 6",
          "symbols only or empty -> Player N")
    check(st.drawable_name("Soma 😀 Cruz", 1) == "Soma Cruz", "an emoji left out, spaces closed up")
    u = st.unique_names({1: "光", 2: "闇", 3: "Player 1"})
    check(u[1] != u[3] and u[2] == "Player 2" and all(set(v) <= st.DRAWABLE for v in u.values()),
          "fallback names stay different from the others")
    # the set is the install's own: the three Latin fonts of font.arc (checked when an install is found)
    arc = None
    try:
        with open(os.path.join(os.path.dirname(os.path.dirname(HERE)), "paths.json"), encoding="utf-8") as f:
            arc = os.path.join(json.load(f)["game_data"], "data", "arc", "font.arc")
    except (OSError, ValueError, KeyError):
        pass
    if arc and os.path.isfile(arc):
        import struct
        import zlib
        from hodlib import font_glyphs
        fonts = []
        for name, raw in font_glyphs.read_arc(open(arc, "rb").read()):
            if name.endswith(".kbf") and any(f in name for f in font_glyphs.FONTS):
                kbf = raw if raw[:3] == b"kbf" else zlib.decompress(raw)
                n = struct.unpack_from(">I", kbf, 0x14)[0]
                fonts.append({chr(struct.unpack_from(">I", kbf, 0x30 + 16 * i)[0]) for i in range(n)})
        check(len(fonts) == 3 and st.DRAWABLE <= set.intersection(*fonts),
              "every DRAWABLE character is in all three Latin fonts of the install's font.arc")
    else:
        print("  (no install's font.arc found: the font check is skipped)")


def test_slot_table():
    check(st.parse_copies("") == [1] and st.parse_copies("4,2,x,9,2") == [1, 2, 4], "copies: always 1, 1-6 only")
    check(st.parse_vips(st.format_vips({1: 2, 3: 5})) == {1: 2, 3: 5} and st.parse_vips("1:9,a:2,2:3") == {2: 3},
          "vips: round trip, bad parts left out")
    A, B, C = 11, 22, 33
    wants = {A: [1, 2], B: [1]}
    t = st.allocate_copies(wants, {})
    check(t == {(A, 1): 1, (B, 1): 2, (A, 2): 3}, "every instance 1 first, then the guests, lowest free slot")
    t2 = st.allocate_copies({A: [1, 2], B: [1], C: [1, 2, 3, 4, 5]}, t)
    check(t2[(A, 1)] == 1 and t2[(B, 1)] == 2 and t2[(A, 2)] == 3 and t2[(C, 1)] == 4 and len(t2) == 6 and
          len(set(t2.values())) == 6, "slots kept; six in all; a guest over six gets none")
    t3 = st.allocate_copies({A: [1], C: [1, 2]}, t2)
    check((A, 2) not in t3 and (B, 1) not in t3 and t3[(C, 1)] == 4 and t3[(C, 2)] == 5,
          "a guest gone and a member gone free their slots; the others keep theirs")

    def data_of(table, owner_writes_vips=True):
        d = {}
        for (m, i), n in table.items():
            if i == 1:
                d["vip:%d" % m] = str(n)
        if owner_writes_vips:
            for m in {m for m, _ in table}:
                d["vips:%d" % m] = st.format_vips({i: n for (x, i), n in table.items() if x == m})
        return d
    d = data_of(t)
    check(st.read_table(d, [A, B]) == t, "read back: every copy's slot")
    # an older owner takes over: it hands out vip: slots alone and never touches vips:
    d_old = dict(d)
    d_old["vip:%d" % C] = "3"   # (C joins and gets slot 3: A's guest's slot in the stale vips:)
    r = st.read_table(d_old, [A, B, C])
    check(r == {(A, 1): 1, (B, 1): 2, (C, 1): 3}, "older owner: a stale guest slot clashing with a player is dropped")
    d_old2 = dict(d)
    d_old2["vip:%d" % A] = "5"   # (A moved: its vips: no longer matches)
    check(st.read_table(d_old2, [A, B]) == {(A, 1): 5, (B, 1): 2}, "older owner: vips that don't match vip: unused")
    # a version-2 owner again: allocates from what it can trust; never two copies on one slot
    t4 = st.allocate_copies({A: [1, 2], B: [1], C: [1]}, r)
    check(len(set(t4.values())) == len(t4) == 4 and t4[(C, 1)] == 3 and t4[(A, 2)] == 4,
          "a version-2 owner again: the guest gets a free slot, never a player's")
    dup = {"vip:%d" % A: "1", "vip:%d" % B: "1"}
    check(st.read_table(dup, [A, B]) == {(A, 1): 1}, "two members on one vip: slot: only the first")


def test_packets_v2():
    m = st.pack2(st.GAME_PORT, 2, 5, b"abc")
    check(len(m) == st.HEADER2_BYTES + 3 and st.unpack_any(m) == (st.GAME_PORT, b"abc", 2, 5), "v2 round trip")
    check(st.unpack_any(st.pack(st.LOBBY_PORT, b"x")) == (st.LOBBY_PORT, b"x", None, None), "v1 still read")
    check(st.unpack(m) is None, "an older reader (unpack) drops a v2 packet")
    check(st.unpack_any(st.pack2(st.GAME_PORT, 0, 1, b"")) is None and st.unpack_any(st.pack2(1234, 1, 2, b"")) is None
          and st.unpack_any(b"\x02\xbf") is None and st.unpack_any(b"\x07abc") is None,
          "bad slot, unknown port, short and other versions dropped")


def test_guest_bridges():
    """PC A: instance 1 and a local guest (instance 2) on their own ports; PC B: one game (its own stand-in range,
    127.67.0.N, so both bridges fit on this one PC)."""
    lp, gp = free_port(), free_port()
    ports = (lp, gp)
    hub = st.FakeHub()
    ta, tb, tx = hub.transport("A"), hub.transport("B"), hub.transport("X")
    host_a, host_b = "127.0.0.11", "127.0.0.12"
    real = {"a1l": free_port(), "a1g": free_port(), "a2l": free_port(), "a2g": free_port()}
    g = {}
    for k, port in real.items():
        g[k] = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        g[k].bind((host_a, port))
    for k, port in (("bl", lp), ("bg", gp)):
        g[k] = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        g[k].bind((host_b, port))
    stray = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    stray.bind((host_a, 0))
    a = st.Bridge(ta, 1, game_host=host_a, ports=ports, lobby_port=lp, slots=(1, 2, 3))
    b = st.Bridge(tb, 3, game_host=host_b, ports=ports, lobby_port=lp, vip="127.67.0.%d", slots=(1, 2, 3))
    a.set_local({1: {lp: real["a1l"], gp: real["a1g"]}, 2: {lp: real["a2l"], gp: real["a2g"]}})
    a.set_peers({3: "B"}, {"B": 3}, {"B"})
    b.set_peers({1: "A", 2: "A"}, {"A": 1}, {"A"})
    a.start()
    b.start()
    try:
        check({(1, gp), (2, gp), (3, gp)} <= set(a.socks) and (3, gp) not in b.socks,
              "two copies here: every slot bound; one copy: never the own one")
        g["a1g"].sendto(b"A1", ("127.66.0.3", gp))
        data, src = recv(g["bg"])
        check(data == b"A1" and src == ("127.67.0.1", gp), "instance 1 -> B: B sees slot 1")
        g["a2g"].sendto(b"A2", ("127.66.0.3", gp))
        data, src = recv(g["bg"])
        check(data == b"A2" and src == ("127.67.0.2", gp), "the guest -> B: B sees slot 2 (told by its source port)")
        g["bg"].sendto(b"to guest", ("127.67.0.2", gp))
        data, src = recv(g["a2g"])
        check(data == b"to guest" and src == ("127.66.0.3", gp), "B -> the guest: at the guest's own game port")
        g["bl"].sendto(b"search", ("127.67.0.1", lp))
        data, src = recv(g["a1l"])
        check(data == b"search" and src == ("127.66.0.3", lp), "B's search -> instance 1's own lobby port")
        g["a1g"].sendto(b"next door", ("127.66.0.2", gp))
        data, src = recv(g["a2g"])
        time.sleep(0.1)   # (the bridge counts it just after it sends it)
        check(data == b"next door" and src == ("127.66.0.1", gp) and a.stats["local"] >= 1,
              "instance 1 -> the guest on this PC: through the bridge, from slot 1")
        g["a2l"].sendto(b"answer", ("127.66.0.1", lp))
        data, src = recv(g["a1l"])
        check(data == b"answer" and src == ("127.66.0.2", lp), "the guest's lobby -> instance 1, from slot 2")
        before = a.stats["unknown_source"]
        stray.sendto(b"who", ("127.66.0.3", gp))
        time.sleep(0.2)
        check(a.stats["unknown_source"] == before + 1, "two copies here: a datagram from neither's port is counted")
        # a packet naming a slot that isn't the sender's, and one from outside the room: dropped
        before = a.stats["dropped"]
        tb.send("A", st.pack2(gp, 1, 2, b"spoof"), False)
        tx.send("A", st.pack2(gp, 3, 2, b"outsider"), False)
        time.sleep(0.2)
        data, _ = recv(g["a2g"], 0.3)
        check(data is None and a.stats["dropped"] - before == 2, "a slot not the sender's, and a non-member: dropped")
        # an older Mod Loader on B: version 1, instance 1 only
        a.set_peers({3: "B"}, {"B": 3}, set())
        hub.sent.clear()
        g["a1g"].sendto(b"old", ("127.66.0.3", gp))
        data, src = recv(g["bg"])
        check(data == b"old" and src == ("127.67.0.1", gp), "older B: instance 1's packets as version 1")
        before = a.stats["dropped"]
        g["a2g"].sendto(b"never", ("127.66.0.3", gp))
        time.sleep(0.2)
        check(a.stats["dropped"] == before + 1 and len(hub.sent) == 1, "older B: the guest's packets never sent")
        tb.send("A", st.pack(gp, b"v1 in"), False)
        data, src = recv(g["a1g"])
        check(data == b"v1 in" and src == ("127.66.0.3", gp), "older B's version 1 -> instance 1")
        # the guest leaves: its slot is nobody's on B, and A no longer delivers to it
        a.set_peers({3: "B"}, {"B": 3}, {"B"})
        a.set_local({1: {lp: real["a1l"], gp: real["a1g"]}})
        b.set_peers({1: "A"}, {"A": 1}, {"A"})
        tb.send("A", st.pack2(gp, 3, 2, b"late"), False)
        g["bg"].sendto(b"to nobody", ("127.67.0.2", gp))
        time.sleep(0.2)
        data, _ = recv(g["a2g"], 0.3)
        check(data is None, "a guest gone: nothing more for it")
        check(len({p for p in a.peers.values()}) == 1, "one peer however many slots")
    finally:
        a.stop()
        b.stop()
        for k in list(g.values()) + [stray]:
            k.close()


def test_online_guests(tmp):
    cloud = Cloud()
    game_dir = os.path.join(tmp, "gg")
    os.makedirs(game_dir)
    toml = os.path.join(game_dir, "harmonyrecomp.toml")
    exe = os.path.join(game_dir, "harmonyrecomp.exe")
    with open(exe, "wb") as f:
        f.write(b"exe v1")
    with open(toml, "wb") as f:
        f.write(TOML.encode())
    running = {"on": False}
    game = {"running": lambda: running["on"], "launch": lambda: None, "toml_path": lambda: toml, "exe": lambda: exe}
    status = {"running": True, "signed_in": True}
    host = st.Online(os.path.join(tmp, "gh"), lambda: FakeSteam(cloud, 101, "Soma"), game, log=lambda m: None)
    me = st.Online(os.path.join(tmp, "gm"), lambda: FakeSteam(cloud, 202, "Shanoa"), game, log=lambda m: None)
    for o in (host, me):
        o._thread = object()
    host.host()
    host.tick()
    me.join(host.state(status)["code"])
    for _ in range(2):
        me.tick()
        host.tick()
        me.tick()
    check(raises(me.guest_slot, 2) is False and me.guest_slot(2) is None, "not playing: no guest slot (room server)")
    me.launch()
    running["on"] = True
    me.tick()
    stop = threading.Event()

    def ticker():
        while not stop.is_set():
            host.tick()
            me.tick()
            time.sleep(0.02)
    th = threading.Thread(target=ticker, daemon=True)
    th.start()
    try:
        slot = me.guest_slot(2, wait=5.0)
        lb = cloud.lobbies[host.lobby]
        check(slot == 3 and lb["data"].get("vips:202") == "1:2,2:3" and lb["data"].get("vip:202") == "2",
              "a local guest gets the next slot; vip: still instance 1's")
        check(me.bridge.local.get(3) == st.instance_ports(2) and 2 in me.bridge.local,
              "the bridge knows the guest's ports before it starts")
        vals, env = me.guest_values(2, slot, toml)
        check(vals["netplay_ip"] == '"127.66.0.3"' and vals["netplay_port"] == "47663" and
              env == {"HOD_GAME_PORT": "49132"} and "127.66.0.2:47658" in vals["netplay_peers"] and
              "127.66.0.3:" not in vals["netplay_peers"] and vals["netplay_name"] == '"Shanoa 2"',
              "the guest's settings: own address, ports, name; every other slot a peer")
        time.sleep(0.1)
        hs = host.state(status)
        check(any(p.get("guest") == 2 and p["address"] == "127.66.0.3" for p in hs["players"]),
              "everyone's list shows the guest and its address")
        check(me.state(status)["guests"] == [2] and hs["older"] == [], "state: my guests; nobody older")
        me.guest_gone(2)
        time.sleep(0.3)
        check(lb["data"].get("vips:202") == "1:2" and 3 not in me.bridge.local, "the guest closed: its slot goes back")
        cloud.lobbies[host.lobby]["members"].append(303)   # (a member whose Mod Loader is older: no tun)
        cloud.names[303] = "Maria"
        time.sleep(0.2)
        e = None
        try:
            me.guest_slot(3, wait=1.0)
        except RuntimeError as x:
            e = str(x)
        check(e is not None and "Maria" in e and "older" in e and me.copies == {1},
              "an older Mod Loader in the room: guests refused, with its name")
    finally:
        stop.set()
        th.join(2.0)
        running["on"] = False
        me.leave()
        host.leave()


def test_print_log():
    """The default log on a cp1252 console (game test ST 6): a CJK Steam name never raises."""
    import io
    old = sys.stdout
    buf = io.BytesIO()
    out = sys.stdout = io.TextIOWrapper(buf, encoding="cp1252", errors="strict")
    try:
        st._print_log("room slots: 127.66.0.1 \u9b42\u6597\u7f85, 127.66.0.2 Shanoa")
        out.flush()
        ok = True
    except UnicodeEncodeError:
        ok = False
    finally:
        sys.stdout = old
    data = buf.getvalue()
    check(ok and b"127.66.0.2 Shanoa" in data and b"?" in data,
          "default log: a CJK name on a cp1252 console is replaced, not raised")


def test_host_left(tmp):
    """The room's host closes its game (its Mod Loader leaves the room) while the others play (game test ST 5)."""
    cloud = Cloud()
    game_dir = os.path.join(tmp, "hl")
    os.makedirs(game_dir)
    toml = os.path.join(game_dir, "harmonyrecomp.toml")
    exe = os.path.join(game_dir, "harmonyrecomp.exe")
    with open(exe, "wb") as f:
        f.write(b"exe v1")
    with open(toml, "wb") as f:
        f.write(TOML.encode())
    running = {"on": True}
    game = {"running": lambda: running["on"], "launch": lambda: None, "toml_path": lambda: toml, "exe": lambda: exe}
    status = {"running": True, "signed_in": True}
    logs = []
    host = st.Online(os.path.join(tmp, "h1"), lambda: FakeSteam(cloud, 101, "Soma"), game, log=lambda m: None)
    box = st.Online(os.path.join(tmp, "h2"), lambda: FakeSteam(cloud, 202, "Shanoa"), game, log=logs.append)
    third = st.Online(os.path.join(tmp, "h3"), lambda: FakeSteam(cloud, 303, "Maria"), game, log=lambda m: None)
    for o in (host, box, third):
        o._thread = object()

    def ticks(*who):
        for _ in range(3):
            for o in who:
                o.tick()
    host.host()
    host.tick()
    code = host.state(status)["code"]
    box.join(code)
    ticks(box, host)
    running["on"] = False   # (launch: the game isn't running yet; then it runs)
    box.launch()
    running["on"] = True
    box.tick()
    check(box.phase == "playing" and box.launch_host == (101, "Soma"), "the box plays; it knows the room's host")
    sl = box.state(status)["slots"]
    check([(r["slot"], r["name"], r["instance"]) for r in sl] == [(1, "Soma", 1), (2, "Shanoa", 1)] and
          sl[0]["address"] == "127.66.0.1", "state: the slot table (slot, address, name, instance)")
    check(any(m.startswith("room slots: 127.66.0.1 Soma, 127.66.0.2 Shanoa") for m in logs),
          "log: the slot table when it changes")
    n_logs = sum(m.startswith("room slots:") for m in logs)
    ticks(box)
    check(sum(m.startswith("room slots:") for m in logs) == n_logs, "log: not again while nothing changes")
    # two players (game test ST 5): the host leaves; the box, alone, leaves too and says why
    host.leave()
    ticks(box)
    check(box.phase == "idle" and box.bridge is None and "nobody else" in box.msg and "alone" in box.msg,
          "alone in the room: the box left it too, with the reason")
    running["on"] = False
    box.tick()
    box.restore_when_closed()
    check(open(toml, "rb").read().decode() == TOML, "the settings back once the game closed")
    check("nobody else" in box.msg and box.msg.endswith("your online settings are back]"),
          "the message says the settings are back, after the reason it left")
    # the box has a local guest: the guest is company, so the box stays and holds the room
    host.host()
    host.tick()
    box.join(host.state(status)["code"])
    ticks(box, host)
    running["on"] = False
    box.launch()
    running["on"] = True
    ticks(box)
    box.copies.add(2)
    host.leave()
    ticks(box)
    check(box.phase == "playing" and box.bridge is not None and "you hold it" in box.msg,
          "the host left, the box has a local guest: it stays (holding the room) and says so")
    box.leave()
    running["on"] = False
    box.restore_when_closed()
    # three players: the host leaves, the others stay in the room; the box says so once and keeps playing
    host.host()
    host.tick()
    code = host.state(status)["code"]
    box.join(code)
    third.join(code)
    ticks(box, third, host)
    box.launch()
    running["on"] = True
    ticks(box)
    host.leave()
    ticks(third, box)
    check(box.phase == "playing" and "Soma" in box.msg and "left the room" in box.msg and "you hold it" in box.msg,
          "the host left, others stay: the box says so (it holds the room now) and keeps playing")
    third.leave()
    ticks(box)
    check(box.phase == "playing", "the box now holds the room: alone there, it stays (as a host waiting would)")
    box.leave()
    running["on"] = False
    box.restore_when_closed()
    # the host itself, alone in its own room while waiting for players: stays
    running["on"] = False
    h2 = st.Online(os.path.join(tmp, "h4"), lambda: FakeSteam(cloud, 404, "Alucard"), game, log=lambda m: None)
    h2._thread = object()
    h2.host()
    ticks(h2)
    h2.launch()
    running["on"] = True
    ticks(h2)
    check(h2.phase == "playing" and h2.launch_host is None, "the host alone in its own room keeps playing")
    h2.leave()
    running["on"] = False
    h2.restore_when_closed()


def test_stale_room(tmp):
    """B-loader-online-join-stale-room (two-PC kit R5): a guest still "joined" to an earlier room (its launch was
    refused, then the host left and Steam made the guest the owner of the empty room) joins the host's new room: the
    old room is left first, not refused. Also launch(anyway=True) reaches the game's launch."""
    cloud = Cloud()
    game_dir = os.path.join(tmp, "sr")
    os.makedirs(game_dir)
    toml = os.path.join(game_dir, "harmonyrecomp.toml")
    exe = os.path.join(game_dir, "harmonyrecomp.exe")
    with open(exe, "wb") as f:
        f.write(b"exe v1")
    with open(toml, "wb") as f:
        f.write(TOML.encode())
    running = {"on": False}
    launched = []
    game = {"running": lambda: running["on"], "launch": lambda **kw: launched.append(kw), "toml_path": lambda: toml,
            "exe": lambda: exe}
    status = {"running": True, "signed_in": True}
    host = st.Online(os.path.join(tmp, "s1"), lambda: FakeSteam(cloud, 101, "Soma"), game, log=lambda m: None)
    box = st.Online(os.path.join(tmp, "s2"), lambda: FakeSteam(cloud, 202, "Shanoa"), game, log=lambda m: None)
    for o in (host, box):
        o._thread = object()

    def ticks(*who):
        for _ in range(3):
            for o in who:
                o.tick()
    host.host()
    host.tick()
    old_code = host.state(status)["code"]
    old_lobby = host.lobby
    host.host()   # (already hosting: the same room)
    check(host.lobby == old_lobby and host.state(status)["code"] == old_code, "host again while hosting: same room")
    box.join(old_code)
    ticks(box, host)
    check(box.phase == "joined", "the box joined the first room")
    box.join(old_code)   # (already in that room: nothing changes)
    check(box.phase == "joined" and box.lobby == old_lobby, "join the same room again: no change, no error")
    host.leave()   # (the host's game closed: it left; the box is alone, Steam made it the owner)
    ticks(box)
    check(box.phase == "joined" and box.lobby == old_lobby and cloud.lobbies[old_lobby]["members"] == [202],
          "the stale state: the box still 'joined', alone, owner of the old room")
    host.host()
    host.tick()
    new_code = host.state(status)["code"]
    err = raises(box.join, new_code)
    check(err is False, "join the host's new room from the stale room: no refusal (%r)" % err)
    ticks(box, host)
    check(box.phase == "joined" and box.lobby == host.lobby and 202 not in cloud.lobbies[old_lobby]["members"],
          "the box left the old room and is in the new one")
    box.launch(anyway=True)
    running["on"] = True
    check(launched == [{"anyway": True}] and box.phase == "playing", "launch(anyway=True) reaches the game's launch")
    check(raises(box.join, old_code) is not False and box.phase == "playing",
          "join while its game runs: still refused (the game's settings point at this room)")
    check(raises(box.host) is not False and box.phase == "playing", "host while its game runs: still refused")
    box.leave()
    running["on"] = False
    box.restore_when_closed()
    host.leave()
    box_joined = st.Online(os.path.join(tmp, "s3"), lambda: FakeSteam(cloud, 303, "Maria"), game, log=lambda m: None)
    box_joined._thread = object()
    host.host()
    host.tick()
    box_joined.join(host.state(status)["code"])
    ticks(box_joined, host)
    check(raises(box_joined.host) is False and box_joined.phase == "creating" and box_joined.lobby is None,
          "host while joined to another room: that room is left, a new one is being made")
    box_joined.leave()
    host.leave()


def test_toml(tmp):
    game, data = os.path.join(tmp, "game"), os.path.join(tmp, "data")
    os.makedirs(game)
    path = os.path.join(game, "harmonyrecomp.toml")
    with open(path, "wb") as f:
        f.write(TOML.encode())
    vals = st.netplay_values(2, "Shanoa", 47662)
    check(vals["netplay_ip"] == '"127.66.0.2"' and vals["netplay_server"] == '""', "values: pinned ip, no server")
    check(vals["netplay_peers"] == '"127.66.0.1:47658,127.66.0.3:47658,127.66.0.4:47658,127.66.0.5:47658,'
          '127.66.0.6:47658"', "values: all five other slots as peers, each with the bridge's lobby port")
    check(vals["netplay_remote_port"] == "47662", "values: the LAN search goes to a port nobody listens on")
    st.write_netplay(path, vals, data)
    raw = open(path, "rb").read().decode()
    lines = raw.split("\r\n")
    check(raw.count("\r\n") == raw.count("\n"), "CRLF file stays CRLF")
    check("netplay_enabled = true" in lines and 'netplay_name = "Shanoa"' in lines and 'netplay_server = ""' in lines
          and 'netplay_ip = "127.66.0.2"' in lines, "netplay lines written")
    check(lines.index("netplay_enabled = true") == 4, "an existing key keeps its place")
    check("netplay_remote_port = 47662" in lines, "netplay_remote_port written")
    check('# netplay_ip = "26.12.34.56"' in lines and "fullscreen = false" in lines and "license_mask = 1" in lines,
          "comments and other keys untouched")
    check(os.path.isfile(os.path.join(data, st.BACKUP)), "backup written")
    # the game closes and writes its window size (LF, like WriteConfigValues): only netplay lines go back
    with open(path, "wb") as f:
        f.write(raw.replace("\r\n", "\n").replace("fullscreen = false", "fullscreen = true").encode())
    check(st.restore_pending(data) == os.path.abspath(path), "restore says which file")
    back = open(path, "rb").read().decode()
    check(back == TOML.replace("\r\n", "\n").replace("fullscreen = false", "fullscreen = true"),
          "restored: player's netplay lines back, the game's own change kept, added keys gone")
    check(not os.path.exists(os.path.join(data, st.BACKUP)) and st.restore_pending(data) is None,
          "backup gone after restore; a second restore does nothing")
    # a crash in between: the next write restores the first backup, so the player's lines are never lost
    with open(path, "wb") as f:
        f.write(TOML.encode())
    st.write_netplay(path, st.netplay_values(1, "A", 47662), data)
    st.write_netplay(path, st.netplay_values(3, "B", 47662), data)   # (no restore between: a crash)
    st.restore_pending(data)
    check(open(path, "rb").read().decode() == TOML, "two writes without a restore: still the player's own lines")
    # a BOM and duplicate keys; a key under a [table] is not top-level
    with open(path, "wb") as f:
        f.write(b"\xef\xbb\xbfnetplay_ip = \"1.2.3.4\"\nnetplay_ip = \"5.6.7.8\"\n[other]\nnetplay_peers = \"x\"\n")
    st.write_netplay(path, st.netplay_values(1, "A", 47662), data)
    t = open(path, "rb").read()
    check(t.startswith(b"\xef\xbb\xbf") and t.count(b"netplay_ip") == 1, "BOM kept, duplicate key made one")
    check(t.index(b"netplay_peers = \"127") < t.index(b"[other]") and b"netplay_peers = \"x\"" in t,
          "new keys go before the first table; the table's own key untouched")
    st.restore_pending(data)
    t = open(path, "rb").read()
    check(t == b"\xef\xbb\xbfnetplay_ip = \"1.2.3.4\"\n[other]\nnetplay_peers = \"x\"\n",
          "restore: first original line back (its duplicate was already one key to the game)")
    # a backup that can't be read never blocks
    with open(os.path.join(data, st.BACKUP), "w") as f:
        f.write("{not json")
    check(st.restore_pending(data) is None and os.path.exists(os.path.join(data, st.BACKUP + ".bad")),
          "a broken backup is set aside")
    # the copy next to the toml (game folder): a crash, then a fresh tools folder (no loader_data backup)
    with open(path, "wb") as f:
        f.write(TOML.encode())
    st.write_netplay(path, st.netplay_values(2, "C", 47662), data)
    side = st.side_backup(path)
    check(os.path.isfile(side) and os.path.dirname(side) == game, "a second backup is kept next to the toml")
    fresh = os.path.join(tmp, "fresh_data")
    check(st.pending(fresh, path) and not st.pending(fresh), "pending: seen through the copy next to the toml")
    check(st.restore_pending(fresh) is None and open(path, "rb").read().decode() != TOML,
          "without the toml's path, a fresh tools folder has nothing to restore")
    check(st.restore_pending(fresh, path) == path and open(path, "rb").read().decode() == TOML and
          not os.path.exists(side) and not st.pending(fresh, path), "a fresh tools folder restores from the copy next "
          "to the toml, and removes it")
    check(os.path.isfile(os.path.join(data, st.BACKUP)), "(the old loader_data backup is left where it was)")
    os.remove(os.path.join(data, st.BACKUP))
    st.write_netplay(path, st.netplay_values(2, "C", 47662), data)
    st.restore_pending(data)
    check(open(path, "rb").read().decode() == TOML and not os.path.exists(side),
          "a restore from loader_data removes the copy next to the toml too")
    st.write_netplay(path, st.netplay_values(2, "C", 47662), data)
    moved = os.path.join(tmp, "moved")   # (the game folder moved: the copy next to the toml goes by its own place)
    shutil.copytree(game, moved)
    mpath = os.path.join(moved, "harmonyrecomp.toml")
    st.restore_pending(fresh, mpath)
    check(open(mpath, "rb").read().decode() == TOML, "a moved game folder: restored from the copy beside it")
    st.restore_pending(data, path)
    with open(side, "w") as f:
        json.dump({"path": "x", "lines": {"netplay_ip": "fullscreen = true", "netplay_name": "netplay_name = 1\nx = 2"}},
                  f)
    with open(path, "wb") as f:
        f.write(b'netplay_ip = "9.9.9.9"\nnetplay_name = "Me"\nfullscreen = false\n')
    st.restore_pending(fresh, path)
    check(open(path, "rb").read() == b"fullscreen = false\n" and not os.path.exists(side),
          "a backup line that is not one line of its own key is not written back")
    with open(side, "w") as f:
        f.write("{not json")
    check(st.restore_pending(fresh, path) is None and os.path.exists(side + ".bad") and not st.pending(fresh, path),
          "a broken copy next to the toml is set aside too")


def test_remote_port(tmp):
    d = os.path.join(tmp, "rp")
    os.makedirs(d)
    path = os.path.join(d, "harmonyrecomp.toml")
    for text, want, what in (("fullscreen = true\n", 47662, "no netplay_port: the first spare port"),
                             ("netplay_port = 47658\n", 47662, "the default port: the first spare port"),
                             ('netplay_port = "47662"  # mine\n', 47668, "the player's own port is never used")):
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        check(st.remote_port_for(path) == want, "remote port: " + what)
    check(st.remote_port_for(os.path.join(d, "none.toml")) == 47662, "remote port: no settings file")
    # a backup written before netplay_remote_port was a key: the player's own line for it is left as it is
    data = os.path.join(d, "data")
    with open(path, "w", encoding="utf-8") as f:
        f.write("netplay_enabled = true\nnetplay_remote_port = 47700\n")
    os.makedirs(data)
    with open(os.path.join(data, st.BACKUP), "w", encoding="utf-8") as f:
        json.dump({"path": path, "lines": {k: None for k in st.KEYS if k != "netplay_remote_port"}}, f)
    st.restore_pending(data)
    check(open(path, encoding="utf-8").read() == "netplay_remote_port = 47700\n",
          "an older backup puts back only its own keys")


def test_allocate():
    a = st.allocate([10, 20, 30], {})
    check(a == {10: 1, 20: 2, 30: 3}, "first slots in member order")
    b = st.allocate([10, 30, 40], a)
    check(b == {10: 1, 30: 3, 40: 2}, "a gone member frees its slot; others keep theirs")
    c = st.allocate([30, 40], b)   # (the owner left: the new owner keeps the table)
    check(c == {30: 3, 40: 2}, "after the owner leaves: same addresses")
    d = st.allocate(list(range(1, 9)), {})
    check(sorted(d.values()) == [1, 2, 3, 4, 5, 6] and len(d) == 6, "over six: no slot for the rest")
    e = st.allocate([1, 2], {1: 2, 2: 2})
    check(e[1] != e[2], "two with one slot: made different")
    check(st.allocate([1], {1: 9}) == {1: 1}, "an out-of-range slot is replaced")


def free_port():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def recv(sock, timeout=2.0):
    sock.settimeout(timeout)
    try:
        return sock.recvfrom(65535)
    except socket.timeout:
        return None, None


def test_bridges():
    lp, gp = free_port(), free_port()
    ports = (lp, gp)
    hub = st.FakeHub()
    ta, tb, tx = hub.transport("A"), hub.transport("B"), hub.transport("X")
    # two players on one PC: each "game" on its own loopback address (the real one is 127.0.0.1:47658 / :49000)
    ga, gb = "127.0.0.11", "127.0.0.12"
    games = {}
    for host in (ga, gb):
        for p in ports:
            k = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            k.bind((host, p))
            games[(host, p)] = k
    log = []
    a = st.Bridge(ta, 1, game_host=ga, ports=ports, lobby_port=lp, log=log.append, slots=(1, 2, 3, 4))
    b = st.Bridge(tb, 2, game_host=gb, ports=ports, lobby_port=lp, log=log.append, slots=(1, 2))
    a.set_peers({2: "B"})
    b.set_peers({1: "A"})
    a.start()
    b.start()
    try:
        games[(ga, gp)].sendto(b"hello from A", ("127.66.0.2", gp))
        data, src = recv(games[(gb, gp)])
        check(data == b"hello from A", "game packet A -> B")
        check(src == ("127.66.0.1", gp), "B's game sees A's stand-in address as the source")
        games[(gb, lp)].sendto(b"search", ("127.66.0.1", lp))
        data, src = recv(games[(ga, lp)])
        check(data == b"search" and src == ("127.66.0.2", lp), "lobby packet B -> A, from B's stand-in address")
        rel = {(s, r) for s, _p, _n, r in hub.sent}
        check(("A", False) in rel and ("B", True) in rel, "game packets unreliable, lobby packets reliable")
        big = bytes(1300)
        games[(ga, gp)].sendto(big, ("127.66.0.2", gp))
        data, _ = recv(games[(gb, gp)])
        big_sent = [r for s, _p, n, r in hub.sent if s == "A" and n == len(big) + st.HEADER_BYTES]
        check(data == big and a.stats["big"] == 1 and a.stats["max_bytes"] >= len(big) and big_sent == [False]
              and any("in pieces" in m for m in log),
              "an oversized game packet goes unreliable (Steam sends it in pieces), counted and logged, not dropped")
        lobby_big = bytes(1400)
        games[(ga, lp)].sendto(lobby_big, ("127.66.0.2", lp))
        data, _ = recv(games[(gb, lp)])
        check(data == lobby_big, "a 1400-byte lobby packet arrives whole")
        # from a non-member, and with an unknown port: dropped
        before = b.stats["dropped"]
        tx.send("B", st.pack(gp, b"intruder"), False)
        ta.send("B", st.pack(4242, b"bad port"), False)
        ta.send("B", b"\x09junk", False)
        time.sleep(0.2)
        data, _ = recv(games[(gb, gp)], 0.3)
        check(data is None and b.stats["dropped"] - before == 3, "non-member, unknown port and junk are dropped")
        # every other slot is bound from the start; a packet to a slot with nobody is dropped (no reset)
        check((3, gp) in a.socks and (4, lp) in a.socks and (1, gp) not in a.socks,
              "all other slots bound at start, never the own one")
        before = a.stats["dropped"]
        games[(ga, lp)].sendto(b"search slot 4", ("127.66.0.4", lp))
        time.sleep(0.2)
        check(a.stats["dropped"] == before + 1, "a search to an empty slot is dropped quietly")
        cq = hub.transport("C")
        a.set_peers({2: "B", 3: "C"})
        games[(ga, gp)].sendto(b"to C", ("127.66.0.3", gp))
        time.sleep(0.2)
        check(any(d == st.pack(gp, b"to C") for _, d in cq.receive()), "a late joiner gets packets at once")
        a.set_peers({3: "C"})
        check("B" not in a.slots and (2, gp) in a.socks, "a player who left: no peer, socket kept")
        a.set_peers({2: "B", 3: "C"})
        games[(ga, gp)].sendto(b"again", ("127.66.0.2", gp))
        data, _ = recv(games[(gb, gp)])
        check(data == b"again", "rebound after coming back")
        # own slot ignored; a game that isn't there (port closed) never stops the bridge
        a.set_peers({1: "A", 2: "B"})
        check((1, gp) not in a.socks and 1 not in a.peers, "own stand-in address never bound or mapped")
        games.pop((gb, gp)).close()
        for _ in range(3):
            games[(ga, gp)].sendto(b"nobody", ("127.66.0.2", gp))
        time.sleep(0.3)
        check(a.running() and b.running(), "bridges keep running when the other game's port is closed")
    finally:
        a.stop()
        b.stop()
        for k in games.values():
            k.close()
    check(not a.socks and not b.socks and not a.running(), "stop closes every socket")
    # the address a stand-in socket needs: the game's own 0.0.0.0 socket on the same port shares it
    gport = free_port()
    g = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    g.bind(("0.0.0.0", gport))
    c = st.Bridge(hub.transport("Q"), 1, ports=(gport,), lobby_port=gport, slots=(5,))
    c.start()
    check((5, gport) in c.socks and not c.errors, "a stand-in socket binds next to a 0.0.0.0 socket on its port")
    c.stop()
    g.close()


# ---------------------------------------------------------------- a fake Steam for the Online flow
class Cloud:
    def __init__(self):
        self.hub = st.FakeHub()
        self.lobbies = {}   # id -> {"members": [...], "data": {}}
        self.names = {}
        self.next = LOBBY


class FakeSteam:
    def __init__(self, cloud, me, name):
        self.cloud, self.me = cloud, me
        cloud.names[me] = name
        self.t = cloud.hub.transport(me)
        self.events = []
        self.allowed = set()

    def poll(self):
        out, self.events = self.events, []
        return out

    def create_lobby(self, n):
        lid = self.cloud.next
        self.cloud.next += 1
        self.cloud.lobbies[lid] = {"members": [self.me], "data": {}}
        self.events.append({"kind": "entered", "ok": True, "lobby": lid})   # (Steam may tell the owner this first)
        self.events.append({"kind": "created", "ok": True, "lobby": lid})

    def join_lobby(self, lid):
        lb = self.cloud.lobbies.get(lid)
        if lb is None:
            self.events.append({"kind": "entered", "ok": False, "lobby": lid, "why": "gone"})
            return
        lb["members"].append(self.me)
        self.events.append({"kind": "entered", "ok": True, "lobby": lid})

    def leave_lobby(self, lid):
        lb = self.cloud.lobbies.get(lid)
        if lb and self.me in lb["members"]:
            lb["members"].remove(self.me)

    def members(self, lid):
        return list(self.cloud.lobbies[lid]["members"])

    def owner(self, lid):
        m = self.cloud.lobbies[lid]["members"]
        return m[0] if m else 0

    def get_lobby_data(self, lid, k):
        return self.cloud.lobbies[lid]["data"].get(k, "")

    def set_lobby_data(self, lid, k, v):
        assert self.owner(lid) == self.me, "only the owner sets lobby data"
        self.cloud.lobbies[lid]["data"][k] = str(v)
        return True

    def delete_lobby_data(self, lid, k):
        assert self.owner(lid) == self.me
        self.cloud.lobbies[lid]["data"].pop(k, None)
        return True

    def lobby_data(self, lid):
        return dict(self.cloud.lobbies[lid]["data"])

    def get_member_data(self, lid, member, k):
        return self.cloud.lobbies[lid].setdefault("mdata", {}).get((member, k), "")

    def set_member_data(self, lid, k, v):   # (only your own entry, as in Steam)
        self.cloud.lobbies[lid].setdefault("mdata", {})[(self.me, k)] = str(v)

    def my_id(self):
        return self.me

    def persona(self, sid):
        return self.cloud.names.get(sid, "")

    def allow_peers(self, ids):
        self.allowed = set(ids)

    def send(self, peer, data, reliable):
        return self.t.send(peer, data, reliable)

    def receive(self, limit=64):
        return self.t.receive(limit)

    def ping(self, peer):
        return 42

    def shutdown(self):
        pass


def test_online(tmp):
    cloud = Cloud()
    game_dir = os.path.join(tmp, "og")
    os.makedirs(game_dir)
    toml = os.path.join(game_dir, "harmonyrecomp.toml")
    exe = os.path.join(game_dir, "harmonyrecomp.exe")
    with open(exe, "wb") as f:
        f.write(b"exe v1")
    with open(toml, "wb") as f:
        f.write(TOML.encode())
    running = {"on": False}
    launches = []

    def launch_fn():   # (records the phase another thread sees during the start: the panel isn't held up)
        seen = []
        th = threading.Thread(target=lambda: seen.append(guest.state(status)["phase"]))
        th.start()
        th.join(2.0)
        launches.append(seen[0] if seen else "blocked")
    game = {"running": lambda: running["on"], "launch": launch_fn, "toml_path": lambda: toml,
            "exe": lambda: exe}
    status = {"running": True, "signed_in": True}
    host = st.Online(os.path.join(tmp, "hd"), lambda: FakeSteam(cloud, 101, "Alucard"), game, log=lambda m: None)
    guest = st.Online(os.path.join(tmp, "gd"), lambda: FakeSteam(cloud, 202, "Alucard"), game, log=lambda m: None)
    nobody = st.Online(os.path.join(tmp, "nd"), lambda: (_ for _ in ()).throw(RuntimeError("Steam is not running")),
                       game, log=lambda m: None)
    for o in (host, guest):   # (tick by hand: no threads)
        o._thread = object()
    check(raises(nobody.host) and "not running" in nobody.state(status)["steam"]["error"],
          "no Steam: a clear message, nothing else happens")
    check(open(toml, "rb").read().decode() == TOML, "no Steam: the toml untouched")
    host.host()
    host.tick()
    s = host.state(status)
    check(host.lobby in cloud.lobbies and 101 in cloud.lobbies[host.lobby]["members"],
          "host: an 'entered' before 'created' never leaves the new room")
    check(s["phase"] == "hosting" and s["code"] and s["players"][0]["address"] == "127.66.0.1",
          "host: room made, code shown, host gets 127.66.0.1")
    check(raises(guest.join, "not a code!") and raises(guest.join, st.encode_code(76561197960265728)),
          "join: a bad code and a player's ID refused")
    check(guest.phase == "idle", "after refused joins: still idle")
    guest.join(s["code"])
    guest.tick()
    check(guest.phase == "joined", "guest joined")
    check(raises(guest.launch), "guest can't launch before the host gave it a place")
    host.tick()
    guest.tick()
    gs = guest.state(status)
    check(gs["own_address"] == "127.66.0.2" and len(gs["players"]) == 2 and not gs["version_mismatch"],
          "guest gets 127.66.0.2 from the owner's lobby data; same version")
    check(any(p["host"] and p["address"] == "127.66.0.1" and p["placed"] for p in gs["players"]) and
          all(p["route"] == "relay" for p in gs["players"]),
          "player list: the host (placed, its stand-in address shown to others too), relay route")
    guest.launch()
    t = open(toml, "rb").read().decode()
    check('netplay_ip = "127.66.0.2"' in t and 'netplay_name = "Alucard~2"' in t and launches == ["launching"],
          "launch: toml written (same Steam names made unique), game started")
    check("netplay_remote_port = 47662" in t and '"127.66.0.1:47658,127.66.0.3:47658' in t,
          "launch: peers with the lobby port, the LAN search to a port nobody listens on")
    check(guest.bridge is not None and guest.bridge.running() and (1, st.GAME_PORT) in guest.bridge.socks,
          "launch: bridge running with the host's slot")
    running["on"] = True
    guest.tick()
    check(guest.phase == "playing", "playing while the game runs")
    running["on"] = False
    guest.tick()
    check(guest.phase == "idle" and guest.bridge is None and open(toml, "rb").read().decode() == TOML,
          "game closed: bridge stopped, toml restored, room left")
    check(202 not in cloud.lobbies[host.lobby]["members"], "guest left the Steam lobby")
    # Leave while the game still runs: the bridge stops, but the settings go back only once the game is closed
    guest.join(s["code"])
    guest.tick()
    host.tick()
    guest.tick()
    guest.launch()
    running["on"] = True
    guest.tick()
    guest.leave()
    check(guest.bridge is None and 'netplay_ip = "127.66.0.2"' in open(toml, "rb").read().decode(),
          "Leave during the game: bridge stopped, settings kept while the game runs")
    running["on"] = False
    # The restorer thread polls every 2 s (and may be mid-write or waiting for the lock): wait on the real
    # condition against a generous deadline, not a fixed few seconds.
    deadline = time.time() + 20
    while time.time() < deadline:
        try:
            if open(toml, "rb").read().decode() == TOML:
                break
        except (OSError, UnicodeDecodeError):   # (read while the restorer replaces the file)
            pass
        time.sleep(0.05)
    check(open(toml, "rb").read().decode() == TOML, "... and put back once the game is closed")
    # version mismatch shows; a failed launch puts everything back
    guest.join(s["code"])
    guest.tick()
    host.tick()
    guest.tick()
    with open(exe, "wb") as f:
        f.write(b"exe v2")
    check(guest.state(status)["version_mismatch"], "a different game build is flagged")

    def boom():
        raise RuntimeError("exe missing")
    game["launch"] = boom
    check(raises(guest.launch) and guest.bridge is None and open(toml, "rb").read().decode() == TOML,
          "a launch that fails: bridge stopped and toml restored")
    game["launch"] = launch_fn
    running["on"] = True
    check(raises(guest.launch), "the game already running: refused (it reads the settings only at start)")
    running["on"] = False
    # the owner leaves: the guest becomes owner and keeps its address
    host.leave()
    guest.tick()
    check(guest.state(status)["own_address"] == "127.66.0.2", "owner left: the new owner keeps the addresses")
    # a non-HoD lobby
    other = FakeSteam(cloud, 303, "Maria")
    other.create_lobby(6)
    other_id = other.poll()[0]["lobby"]
    joiner = st.Online(os.path.join(tmp, "jd"), lambda: FakeSteam(cloud, 404, "Jonathan"), game, log=lambda m: None)
    joiner._thread = object()
    joiner.join(st.encode_code(other_id))
    joiner.tick()
    check(joiner.phase == "idle" and "not a Harmony" in joiner.msg and 404 not in cloud.lobbies[other_id]["members"],
          "a lobby that is not a HoD room: left with a message")


def test_room_share(tmp):
    """Matching the host: the host's list reaches the player and is checked; files only once the host allows it."""
    cloud = Cloud()
    hdir, gdir = os.path.join(tmp, "rs_host"), os.path.join(tmp, "rs_guest")
    os.makedirs(hdir)
    exports = []

    def export(with_files):
        exports.append(with_files)
        p = os.path.join(hdir, "files.hodlist" if with_files else "list.hodlist")
        with open(p, "wb") as f:
            f.write((b"FILES" * 100000) if with_files else b"LIST")
        return p
    checked = []

    def check_fn(token):
        checked.append(token)
        return {"same": False, "complete": False, "missing": 2, "titles": ["A", "B"], "host_code": "HOST-CODE"}
    base = {"running": lambda: False, "exe": lambda: "", "toml_path": lambda: "", "launch": lambda: None}
    host = st.Online(os.path.join(tmp, "rs_hd"), lambda: FakeSteam(cloud, 101, "Host"),
                     dict(base, setup=lambda: ("HOST-CODE", {"c": [], "m": []}), export_list=export,
                          share_dir=lambda: hdir), log=lambda m: None)
    guest = st.Online(os.path.join(tmp, "rs_gd"), lambda: FakeSteam(cloud, 202, "Guest"),
                      dict(base, setup=lambda: ("GUEST-CODE", {"c": [], "m": []}), check_list=check_fn,
                           share_dir=lambda: gdir), log=lambda m: None)
    for o in (host, guest):
        o._thread = object()
    host.host()
    host.tick()
    guest.join(st.encode_code(host.lobby))

    def run(until, secs=10.0):
        t = time.time()
        while time.time() - t < secs:
            host.tick()
            guest.tick()
            if until():
                return True
            time.sleep(0.02)
        return False
    status = {"running": True, "signed_in": True}
    ok = run(lambda: (guest.state(status)["room"] or {}).get("list") and guest.state(status)["room"]["list"]["report"])
    room = guest.state(status)["room"]
    check(ok and room["list"]["report"]["missing"] == 2 and checked and exports == [False],
          "room share: the host's list (alone) reaches the player and is checked there")
    check(os.path.isfile(os.path.join(gdir, room["list"]["token"] + ".hodlist")), "room share: kept as <token>.hodlist")
    check(raises(guest.fetch) and not room["share_on"], "room share: no files until the host allows downloads")
    check(raises(guest.set_share, True), "room share: only the host allows downloads")
    host.set_share(True)
    run(lambda: guest.state(status)["room"]["share_on"], 3.0)
    guest.fetch()
    ok = run(lambda: guest.state(status)["room"]["files"])
    room = guest.state(status)["room"]
    got = open(os.path.join(gdir, room["files"] + ".hodlist"), "rb").read() if ok else b""
    check(ok and got == b"FILES" * 100000 and exports == [False, True],
          "room share: once allowed, the list with its files arrives whole (%d KB)" % (len(got) // 1024))
    host.set_share(False)
    run(lambda: not guest.state(status)["room"]["share_on"], 3.0)
    check(raises(guest.fetch), "room share: switched off again, no more files")
    guest.leave()
    check(guest.share is None and guest.state(status)["room"] is None, "room share: leaving forgets it all")
    host.leave()


def test_room_share_owner_change(tmp):
    """B-modloader-share-consent-owner-change: A allows downloads and leaves; Steam makes B the owner. B never agreed,
    so the switch A left in the lobby must not count as B's: no files from B, and the lobby keys speak for B (share,
    share_by, ver)."""
    from modloader import roomshare
    cloud = Cloud()
    exes, exports, onl = {}, {}, {}
    for sid, name in ((101, "Alucard"), (202, "Bert"), (303, "Cleo")):
        d = os.path.join(tmp, "oc_%d" % sid)
        os.makedirs(d)
        exes[sid] = os.path.join(d, "game.exe")
        with open(exes[sid], "wb") as f:
            f.write(b"EXE-%d" % sid)   # (a different build each: ver must follow the owner)
        exports[sid] = []

        def export(with_files, sid=sid, d=d):
            exports[sid].append(with_files)
            p = os.path.join(d, "files.hodlist" if with_files else "list.hodlist")
            with open(p, "wb") as f:
                f.write(b"FILES" if with_files else b"LIST")
            return p
        onl[sid] = st.Online(os.path.join(d, "o"), lambda sid=sid, name=name: FakeSteam(cloud, sid, name),
                             {"running": lambda: False, "exe": lambda sid=sid: exes[sid], "toml_path": lambda: "",
                              "launch": lambda: None, "setup": lambda sid=sid: ("CODE-%d" % sid, {"c": [], "m": []}),
                              "export_list": export, "share_dir": lambda d=d: d,
                              "check_list": lambda token: {"same": True, "complete": True, "missing": 0, "titles": [],
                                                           "host_code": "X"}},
                             log=lambda m: None)
        onl[sid]._thread = object()
    a, b, c = onl[101], onl[202], onl[303]
    status = {"running": True, "signed_in": True}

    def run(until, secs=5.0, who=(a, b, c)):
        t = time.time()
        while time.time() - t < secs:
            for o in who:
                o.tick()
            if until():
                return True
            time.sleep(0.02)
        return False
    a.host()
    a.tick()
    lid = a.lobby
    b.join(st.encode_code(lid))
    b.tick()
    c.join(st.encode_code(lid))
    run(lambda: b.phase == "joined" and c.phase == "joined" and len(cloud.lobbies[lid]["members"]) == 3)
    data = cloud.lobbies[lid]["data"]
    check(data.get("ver") == st.game_version(exes[101]), "owner change: the first owner's game version in the room")
    a.set_share(True)
    check(run(lambda: c.state(status)["room"]["share_on"]) and data.get("share_by") == "101",
          "owner change: A allows downloads (share_by names A)")
    a.leave()   # (Steam makes B the owner; A's lobby data stays)
    check(cloud.lobbies[lid]["members"][0] == 202 and data.get("share") == "1",
          "owner change: B owns the room, A's switch still in the lobby")
    check(raises(c.fetch) and not c.state(status)["room"]["share_on"],
          "owner change: before B's next tick, A's switch already counts as off (share_by is not B)")
    run(lambda: data.get("share") == "0" and "share_by" not in data, 3.0, (b, c))
    check(data.get("share") == "0" and "share_by" not in data and not b.share_on,
          "owner change: B rewrites the switch from its own setting (off)")
    check(data.get("ver") == st.game_version(exes[202]), "owner change: ver now names B's game version")
    room_b = b.state(status)["room"]
    check(room_b["host"] and not room_b["share_on"], "owner change: B's dialog shows its own switch off")
    c._ensure_share().ask(202, roomshare.BUNDLE)   # (an older Mod Loader that skips fetch's own check)
    run(lambda: "hasn't allowed" in c.share_msg, 3.0, (b, c))
    check(True not in exports[202] and "hasn't allowed" in c.share_msg,
          "owner change: asked anyway, B refuses and packs nothing")
    b.set_share(True)
    check(run(lambda: c.state(status)["room"]["share_on"], 3.0, (b, c)) and data.get("share_by") == "202",
          "owner change: B's own consent opens downloads again")
    b.set_share(False)
    check(run(lambda: not c.state(status)["room"]["share_on"], 3.0, (b, c)) and "share_by" not in data,
          "owner change: B switches off; share_by goes")
    b.leave()
    c.leave()


# ---------------------------------------------------------------- lag work (T-online-steam-lag)
def test_lag_bridge():
    """Control messages on CH_CONTROL to a Mod Loader that reads it (else on the game channel, as before), handled
    off the game's path; arriving game packets wait well under Windows' 15.6 ms select() tick."""
    lp, gp = free_port(), free_port()
    ports = (lp, gp)
    hub = st.FakeHub()
    ta, tb = hub.transport("A"), hub.transport("B")
    ga, gb = "127.0.0.21", "127.0.0.22"
    games = {}
    for host in (ga, gb):
        for p in ports:
            k = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            k.bind((host, p))
            games[(host, p)] = k
    a = st.Bridge(ta, 1, game_host=ga, ports=ports, lobby_port=lp, slots=(1, 2))
    b = st.Bridge(tb, 2, game_host=gb, ports=ports, lobby_port=lp, slots=(1, 2))
    got, main_thread = [], threading.current_thread()
    b.on_control = lambda peer, data: got.append((peer, data, threading.current_thread().name))
    a.set_peers({2: "B"}, ch1={"B"})
    b.set_peers({1: "A"})
    old_switch = sys.getswitchinterval()
    a.start()
    b.start()
    try:
        check(sys.getswitchinterval() <= 0.001, "a running bridge: the GIL is handed over every 1 ms")
        a.send_control(b"Xnew")
        b.send_control(b"Xold")   # (A isn't in B's ch1: the game channel, as to an older Mod Loader)
        time.sleep(0.3)
        check(("A", "B", 7, True, st.CH_CONTROL) in hub.sent and ("B", "A", 7, True) in hub.sent,
              "control: CH_CONTROL to a Mod Loader that reads it, the game channel to one that doesn't")
        check([(p, d) for p, d, _n in got] == [("A", b"Xnew")] and got[0][2] == "steam-bridge-ctl",
              "a control message is handled on the bridge's own control thread")
        a.set_peers({2: "B"})   # (now A sends on the game channel: B's in thread queues it for the control thread)
        a.send_control(b"Xch0")
        time.sleep(0.3)
        check(got[-1][:2] == ("A", b"Xch0") and got[-1][2] == "steam-bridge-ctl",
              "a control message on the game channel: also handled on the control thread")
        for i in range(150):
            games[(ga, gp)].sendto(b"p%d" % i, ("127.66.0.2", gp))
            time.sleep(0.004)
        n = 0
        while recv(games[(gb, gp)], 0.5)[0] is not None:
            n += 1
            if n >= 150:
                break
        li, lo = b.lat["in"].snapshot(), a.lat["out"].snapshot()
        print("     (bridge latency: in %s, out %s)" % ({k: li.get(k) for k in ("n", "avg", "p50", "p95", "max")},
                                                       {k: lo.get(k) for k in ("n", "avg", "p50", "p95", "max")}))
        check(n == 150 and li["n"] >= 150 and li["p50"] <= 8 and lo["n"] >= 150,
              "arriving game packets wait a few ms at most (p50 %s ms; one 2 ms select() waited 15.6)" % li.get("p50"))
    finally:
        a.stop()
        b.stop()
        for k in games.values():
            k.close()
    check(sys.getswitchinterval() == old_switch, "bridges stopped: the GIL hand-over interval is back")
    h = st.Hist()
    for ms in (0.2, 0.7, 3, 3, 100):
        h.add(ms)
    s = h.snapshot()
    check(s["n"] == 5 and s["p50"] == 4 and s["p95"] == 100 and s["max"] == 100 and s["buckets"][">64"] == 1,
          "latency histogram: buckets, p50/p95 by bucket, max")


def test_lag_steamapi():
    """steamapi.Steam without its DLL: send flags per channel and queue, link()'s route and queue, receive's times."""
    import ctypes
    import struct
    from modloader import steamapi as sa
    s = object.__new__(sa.Steam)
    calls = []
    s._lock, s._allowed, s._slow, s._ids, s.msgs, s.utils, s.gentle = threading.Lock(), {7}, set(), {}, 1, 2, True
    s._identity = lambda peer: peer
    s._send = lambda msgs, ident, data, n, flags, ch: calls.append((ident, flags, ch)) or sa.RESULT_OK
    s.send(7, b"x", False)
    s.send(7, b"x", True, channel=sa.CH_CONTROL)
    s._slow.add(7)
    s.send(7, b"x", False)
    s._slow.clear()
    s.gentle = False
    s.send(7, b"x", False)
    check(calls == [(7, 1 | 32, 0), (7, 8 | 32, 1), (7, 5 | 32, 0), (7, 5 | 32, 0)] and not s.send(8, b"x", False),
          "flags: NoNagle (steady), Reliable on CH_CONTROL, NoDelay to a peer with a long queue or steady off")
    s.gentle = True
    look = {"queue_us": 0, "state": 3, "flags": sa.INFO_FLAG_RELAYED, "info_state": 3}

    def info(msgs, ident, inf, status):
        struct.pack_into("<iiffffffiiii", status, 0, look["state"], 42, 0.9, 1.0, 50.0, 30720.0, 0, 0, 262144,
                         0, 100, 0)
        struct.pack_into("<q", status, 48, look["queue_us"])
        struct.pack_into("<i", inf, 176, look["info_state"])
        struct.pack_into("<i", inf, 440, look["flags"])
        return look["state"]
    s._info = info
    q = s.link(7)
    check(q["ping"] == 42 and q["route"] == "relay" and q["out_kbs"] == 30.0 and q["rate_kbs"] == 256 and
          q["queue_ms"] == 0 and q["pending"] == 100 and not q["nodelay"], "link: ping, relay route, rate, queue")
    look.update(flags=0, queue_us=80_000)
    q = s.link(7)
    check(q["route"] == "direct" and q["nodelay"] and 7 in s._slow, "link: direct route; a long queue -> NoDelay")
    look.update(queue_us=20_000)
    check(s.link(7)["nodelay"], "a queue between 10 and 50 ms: stays NoDelay (no flapping)")
    look.update(queue_us=5_000, info_state=0)
    q = s.link(7)
    check(not q["nodelay"] and q["route"] is None, "queue short again: NoNagle; a layout that reads wrong: no route")
    look.update(state=1)
    check(s.link(7) is None and s.quality(7) is None, "not connected: no link")
    # receive_timed: SteamNetworkingMessage_t read at its offsets; the channel read back confirms the layout
    payload = ctypes.create_string_buffer(b"hello", 5)
    msg = ctypes.create_string_buffer(216)
    struct.pack_into("<Qi", msg, 0, ctypes.addressof(payload), 5)
    struct.pack_into("<iiQ", msg, 16, sa.IDENTITY_STEAMID, 8, 7)
    struct.pack_into("<q", msg, 160, 1_000_000)
    struct.pack_into("<i", msg, 192, 0)
    released = []

    def recv(msgs, ch, arr, limit):
        arr[0] = ctypes.addressof(msg)
        return 1
    s._recv, s._release, s._now_us = recv, released.append, lambda u: 1_003_000
    s._msg_layout_ok = None
    out = s.receive_timed(8, 0)
    check(out == [(7, b"hello", 3000)] and len(released) == 1 and s.receive(8) == [(7, b"hello")],
          "receive_timed: data, sender and 3 ms waited in Steam's queue; every message released")
    s._msg_layout_ok = None
    check(s.receive_timed(8, 1) == [(7, b"hello", None)], "a channel that doesn't read back: no times (layout unsure)")


class DirectSteam:
    channels = True

    def __init__(self):
        self.direct, self.gentle = [], None

    def set_direct(self, on):
        self.direct.append(on)


def test_lag_online(tmp):
    d = os.path.join(tmp, "direct")
    os.makedirs(d)
    made = []

    def factory():
        made.append(DirectSteam())
        return made[-1]
    game = {"running": lambda: False, "exe": lambda: ""}
    o = st.Online(d, factory, game)
    check(o.direct_on is False and o.state({})["direct"] is False, "direct connection: off by default")
    o.set_direct(True)
    o2 = st.Online(d, factory, game)
    check(o2.direct_on is True and o2.state({})["direct"] is True, "direct connection: on is remembered")
    o2._stop.set()
    o2._thread = object()   # (no tick thread for this check)
    o2._ensure_steam()
    check(made and made[-1].direct == [True], "Steam starts with direct allowed when the switch is on")
    o2.set_direct(False)
    check(made[-1].direct == [True, False] and st.Online(d, factory, game).direct_on is False,
          "switched off: Steam told at once (sessions from then on), and remembered")


def main():
    tmp = tempfile.mkdtemp(prefix="hodtunnel_")
    try:
        test_codes()
        test_packets()
        test_names()
        test_drawable_names()
        test_toml(tmp)
        test_remote_port(tmp)
        test_allocate()
        test_bridges()
        test_slot_table()
        test_packets_v2()
        test_guest_bridges()
        test_online(tmp)
        test_online_guests(tmp)
        test_host_left(tmp)
        test_stale_room(tmp)
        test_print_log()
        test_room_share(tmp)
        test_room_share_owner_change(tmp)
        test_lag_bridge()
        test_lag_steamapi()
        test_lag_online(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("\n%s" % ("all passed" if not FAILS else "%d FAILED" % len(FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
