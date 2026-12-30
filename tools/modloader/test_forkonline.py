"""Offline checks for the fork's online start (forkonline.py, F7_ONLINE.md §8-9): the choice and its --hod.* arguments,
join strings, instances 2-6 joining instance 1, the pipe client against a stand-in game (a real named pipe made the
way the game makes it), and the Mod Loader's /api/forkonline routes over HTTP (its own server on a spare port, a
stand-in fork folder in a temp folder, stopped by its own PID at the end; no game is started).
  py -3 -I tools/modloader/test_forkonline.py"""
import ctypes
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import uuid
from ctypes import wintypes as w

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
from modloader import forkonline as F  # noqa: E402

FAILS = []
KEY = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def check(c, what, extra=""):
    print(("ok   " if c else "FAIL ") + what + ("" if c else "  [%s]" % (extra,)))
    if not c:
        FAILS.append(what)


def err(fn, *a):
    try:
        fn(*a)
    except F.ChoiceError as e:
        return str(e)
    return None


def unit():
    # join strings
    check(F.parse_join("203.0.113.7:47661#" + KEY.lower()) == ("203.0.113.7", 47661, KEY), "IPv4 join string, key upper-cased")
    check(F.parse_join(" 203.0.113.7 : 47661 # %s \n" % KEY) == ("203.0.113.7", 47661, KEY), "spaces and a newline from a paste are dropped")
    check(F.parse_join("[2001:db8::1]:50000#" + KEY) == ("2001:db8::1", 50000, KEY), "IPv6 in brackets")
    check(F.join_text("2001:db8::1", 50000, KEY) == "[2001:db8::1]:50000#" + KEY, "IPv6 written back in brackets")
    for bad, why in (("203.0.113.7:47661", "no key"), ("203.0.113.7#" + KEY, "no port"), ("host.example:47661#" + KEY, "a name, not an IP"),
                     ("203.0.113.7:80#" + KEY, "port under 1024"), ("203.0.113.7:47661#AB1", "short key"),
                     ("2001:db8::1:47661#" + KEY, "IPv6 without brackets"), ("[zz::1]:47661#" + KEY, "bad IPv6"), ("", "empty")):
        check(err(F.parse_join, bad) is not None, "join string refused: " + why)
    # the choice
    check(F.choice({}) == {"mode": "off"}, "no mode: offline")
    check(err(F.choice, {"mode": "lan"}) is not None, "an unknown mode is refused")
    ch = F.choice({"mode": "ip-host", "name": "  Alu  card ", "port": "47661"})
    check(ch == {"mode": "ip-host", "port": 47661, "upnp": True, "name": "Alu card"}, "ip-host: port, UPnP on by default, name tidied", ch)
    check(F.choice({"mode": "ip-host", "name": "A", "upnp": False})["upnp"] is False, "ip-host: UPnP can be turned off")
    ch = F.choice({"mode": "ip-join", "name": "B", "join": "10.1.2.3:47661#" + KEY, "port": 47670})
    check(ch == {"mode": "ip-join", "join": "10.1.2.3:47661#" + KEY, "port": 47670, "upnp": False, "name": "B"}, "ip-join: joiner's UPnP off unless asked", ch)
    check(err(F.choice, {"mode": "ip-join", "name": "B"}) is not None, "ip-join without a join string is refused")
    check(err(F.choice, {"mode": "ip-host"}) is not None, "direct IP without a name is refused")
    check(err(F.choice, {"mode": "ip-host", "name": "x" * 16}) is not None, "a name over 15 characters is refused")
    check(F.choice({"mode": "ip-host", "name": 'a"b\\c'})["name"] == "abc", "quotes and backslashes are dropped from the name")
    check(F.choice({"mode": "steam-host", "name": "ignored", "port": 1}) == {"mode": "steam-host", "lobby": "friends"}, "steam-host: friends lobby by default, nothing else (Steam name, no IP port)")
    check(F.choice({"mode": "steam-host", "lobby": "public"})["lobby"] == "public" and err(F.choice, {"mode": "steam-host", "lobby": "open"}),
          "steam-host: lobby public taken, an unknown lobby type refused")
    ch = F.choice({"mode": "steam-host", "ip_joiners": True, "port": 47700, "upnp": False, "name": "x"})
    check(ch == {"mode": "steam-host", "lobby": "friends", "ipjoin": True, "port": 47700, "upnp": False}, "steam-host also taking IP joiners: ipjoin, port (and UPnP), no name", ch)
    check(F.start_args(ch) == ["--hod.online=steam-host", "--hod.lobby=friends", "--hod.ipjoin=true", "--hod.port=47700", "--hod.upnp=false"], "steam-host + IP joiners: --hod.ipjoin=true and its port", F.start_args(ch))
    check(F.choice({"mode": "steam-join", "join": "109775240000000001"}) == {"mode": "steam-join", "join": "109775240000000001"}, "steam-join: lobby id")
    check(err(F.choice, {"mode": "steam-join", "join": "1.2.3.4:5#" + KEY}) is not None, "steam-join refuses an IP join string")
    check(err(F.choice, {"mode": "steam-join", "join": " "}) is not None, "steam-join without a lobby id is refused (the game can't wait for an invite)")
    # arguments
    check(F.start_args({"mode": "off"}) == [] and F.start_args(None) == [], "offline: no --hod arguments")
    a = F.start_args(F.choice({"mode": "ip-join", "name": "Bo b", "join": "10.1.2.3:47661#" + KEY, "port": 47663}))
    check(a == ["--hod.online=ip-join", "--hod.join=10.1.2.3:47661#" + KEY, "--hod.port=47663", "--hod.upnp=false", "--hod.name=Bo b"], "ip-join arguments", a)
    check(F.start_args({"mode": "steam-host"}) == ["--hod.online=steam-host"], "steam-host arguments")
    cmd = ["x.exe", "--app.log_root=L", "--hod.online=ip-host", "--hod.port=1", "--hod.upnp=true", "--hod.name=n", "--hod.join=j", "--hod.ipjoin=true", "--hod.lobby=public"]
    env = F.start_env(F.choice({"mode": "ip-join", "name": "Bo b", "join": "10.1.2.3:47661#" + KEY, "port": 47663}), {"X": "1", "HOD_NAME": "old"})
    check(env == {"X": "1", "HOD_ONLINE": "ip-join", "HOD_JOIN": "10.1.2.3:47661#" + KEY, "HOD_PORT": "47663", "HOD_NAME": "Bo b"},
          "F7.2 variables: ip-join mapped onto HOD_ONLINE/JOIN/PORT/NAME", env)
    env = F.start_env(F.choice({"mode": "ip-host", "name": "H", "port": 47661}), {})
    check(env == {"HOD_ONLINE": "ip-host", "HOD_PORT": "47661", "HOD_NAME": "H"}, "F7.2 variables: ip-host has no HOD_JOIN", env)
    check(F.start_env({"mode": "steam-host"}, {"HOD_ONLINE": "ip-host", "HOD_PORT": "1", "Y": "2"}) == {"Y": "2"},
          "F7.2 variables: Steam or offline takes Play's left-over ones away")
    check(F.strip_args(cmd) == ["x.exe", "--app.log_root=L"], "Play's --hod arguments are taken off an instance's command")
    # instances 2-6
    play = F.choice({"mode": "ip-host", "name": "Shanoa", "port": 47661})
    ic, note = F.instance_choice(play, {"join": "198.51.100.4:47661#" + KEY}, 3, 47664)
    check(ic == {"mode": "ip-join", "join": "127.0.0.1:47661#" + KEY, "port": 47664, "upnp": False, "name": "Shanoa 3"} and not note,
          "instance 3 joins instance 1's IP host by loopback on its own port", ic)
    for state in ({"port": 47661}, {}):   # (an older game that doesn't say its port: the one it was started with)
        ic, _ = F.instance_choice(play, {"join": "198.51.100.4:50001#" + KEY, **state}, 2, 47663)
        check(ic and ic["join"] == "127.0.0.1:47661#" + KEY, "the router opened another port: the instance takes the game's own", ic)
    ic, _ = F.instance_choice(play, {"join": "198.51.100.4:50001#" + KEY, "port": 47700}, 2, 47663)
    check(ic and ic["join"] == "127.0.0.1:47700#" + KEY, "what the running game says comes first", ic)
    ic, note = F.instance_choice(play, {}, 2, 47663)
    check(ic is None and "direct code" in note, "host without a join string yet: offline, with the reason", note)
    ic, note = F.instance_choice({"mode": "off"}, {}, 2, 47663)
    check(ic is None and "offline" in note, "instance 1 offline: the instance too", note)
    ic, note = F.instance_choice({"mode": "steam-host"}, {}, 2, 47663)
    check(ic is None and "Steam" in note, "Steam host without IP joiners: refused with the reason", note)
    ic, _ = F.instance_choice({"mode": "steam-host", "ipjoin": True, "port": 47661}, {"join": "198.51.100.4:47661#" + KEY}, 2, 47663)
    check(ic and ic["join"] == "127.0.0.1:47661#" + KEY and ic["name"] == "Player 2", "Steam host that takes IP joiners: by loopback", ic)
    j = F.choice({"mode": "ip-join", "name": "Maria Renard 15"[:15], "join": "10.9.8.7:47661#" + KEY, "port": 47661})
    ic, _ = F.instance_choice(j, {}, 6, 47667)
    check(ic["join"] == "10.9.8.7:47661#" + KEY and ic["name"] == "Maria Renard 6" and len(ic["name"]) <= 15,
          "instance 1 joined someone: the instance joins the same host, name cut to fit", ic)
    # settings and the pending choice
    store = {}
    fo = F.ForkOnline(lambda n, d: store.get(n, d), lambda n, o: store.__setitem__(n, o), client_factory=FakeClient)
    check(fo.settings() == {"name": "", "port": 47661, "upnp": True}, "settings: defaults")
    fo.remember(F.choice({"mode": "ip-join", "name": "Cha", "join": "10.1.2.3:47661#" + KEY, "port": 47700}))
    check(store[F.SETTINGS] == {"name": "Cha", "port": 47700, "upnp": True} and KEY not in json.dumps(store),
          "remembered: name and port; never the join string or key", store)
    fo.arm({"mode": "steam-host"})
    check(fo.take() == {"mode": "steam-host"} and fo.take() == {"mode": "off"}, "a choice is used by one start only")
    fo.started(1, {"mode": "ip-host"}, "id1", lambda: True)
    fo.games[1]["client"].handle({"online": {"join": "1.2.3.4:47661#" + KEY, "members": []}})
    check(fo.play() == ({"mode": "ip-host"}, {"join": "1.2.3.4:47661#" + KEY, "members": []}), "play(): instance 1's choice and live state")
    fo.leave(1)
    check(fo.games[1]["client"].sent == [{"leave": True}], "leave: {\"leave\": true} to the game")
    def refused(who):
        try:
            fo.set_who(1, who)
        except (RuntimeError, F.ChoiceError):
            return True
        return False
    check(refused("public"), "who can join: not without an open Steam room (or with an older game, which doesn't say it)")
    fo.games[1]["client"].handle({"online": {"mode": "steam-host", "who": "friends"}})
    check(refused("anybody") and not refused("public") and fo.games[1]["client"].sent[1:] == [{"who": "public"}],
          "who can join: {\"who\": ...} to the game", fo.games[1]["client"].sent)
    check("1" in fo.state()["games"], "state lists instance 1")
    alive = [True]
    fo.started(2, {"mode": "off"}, "id2", lambda: alive[0])
    v = fo.state()["games"]["2"]
    check(v["offline"] and not v["connected"] and not v["ended"], "an offline start: no pipe client (the game serves none), shown as offline", v)
    alive[0] = False
    check(fo.games[2]["client"].view()["ended"], "an offline start ends with its game")
    # a game that has closed leaves the page, but for one a host refused for its game mods: Match still needs it
    for differ in (False, True):
        fo.started(1, {"mode": "ip-join"}, "id3", lambda: False)
        c = fo.games[1]["client"]
        c.c.ended = True
        if differ:
            c.handle({"mods_differ": "the host's list"})
        fo.games[1]["since"] -= 10
        check(("1" in fo.state()["games"]) is differ, "a closed game, refused for its mods: %s, is %s" % (differ, "kept" if differ else "gone"))
    e = err(F.choice, {"mode": "ip-host", "name": "Zo\u00eb"})
    check(e is not None and "accents" in str(e), "a name the game's file can't keep is refused, as in Game settings", e)



def saved_page():
    """The game's Online page (openhod.json "online-page"): its settings are the Mod Loader's, a plain start goes by them."""
    from hodlib import enemyproxy
    from modloader import gamesettings as G
    with tempfile.TemporaryDirectory() as td:
        exe = os.path.join(td, "harmonyrecomp.exe")
        toml = os.path.join(td, "harmonyrecomp.toml")
        open(exe, "wb").close()
        has, real = [False], enemyproxy.fork_has_feature
        enemyproxy.fork_has_feature = lambda e, name: has[0] and e == exe and name == G.ONLINE_FEATURE
        try:
            store = {F.SETTINGS: {"name": "Zo\u00eb \"K\"", "port": 47700, "upnp": False}}
            log = []
            fo = F.ForkOnline(lambda n, d: store.get(n, d), lambda n, o: store.__setitem__(n, o), client_factory=FakeClient,
                              late_factory=lambda *a: LateFake(*a), exe=lambda: exe, log=log.append)
            check(fo.settings() == {"name": "Zo\u00eb \"K\"", "port": 47700, "upnp": False} and fo.plain() == {"mode": "off"}
                  and fo.off_args() == [] and not os.path.exists(toml), "a build without the page: as before", fo.settings())
            check(not any(g["id"] == "online" for g in G.read(exe)["groups"]), "a build without the page: no Online group in Game settings")
            has[0] = True
            check(any(g["id"] == "online" for g in G.read(exe)["groups"]), "with the page: the Online group")
            with open(toml, "w", encoding="utf-8") as f:
                f.write('[online]\nport = 50000\n')
            s = fo.settings()
            check((s["name"], s["port"], s["upnp"], s["play"], s["lobby"]) == ("Zo K", 50000, False, "off", "friends"),
                  "moved over once: only what the file doesn't have", s)
            G.write(exe, {"online.name": None})
            check(fo.settings()["name"] == "", "moved over once: not again")
            fo.remember(F.choice({"mode": "steam-host", "lobby": "public", "ip_joiners": True, "port": 47701}))
            v = G.saved_online(exe)
            check((v["who"], v["direct_too"], v["port"], v["router"], v["play"]) == ("friends", False, 47701, True, "off"),
                  "port and router are kept; who gets in is one start's choice", v)
            check(fo.settings()["steam_direct"] is False and fo.settings()["name_from"] == "steam", "the Steam route and the name shown", fo.settings())
            ch = F.choice({"mode": "steam-join", "join": "109775240000000001", "steam_direct": True, "name_from": "own", "name": "Cha"})
            fo.remember(ch)
            v = G.saved_online(exe)
            check((v["steam_direct"], v["name_from"], v["name"]) == (True, "own", "Cha") and "--hod.name=Cha" in F.start_args(ch)
                  and not any("direct" in a or "from" in a for a in F.start_args(ch)), "kept in the game's file, where the game reads them", (v, F.start_args(ch)))
            check(err(F.choice, {"mode": "steam-host", "name_from": "own", "name": ""}) is not None, "My own needs a name")
            real_write, G.write = G.write, lambda *a: (_ for _ in ()).throw(OSError("no"))
            try:
                fo.remember(dict(ch, steam_direct=False))
                check(False, "a start whose Steam route can't be kept is refused")
            except RuntimeError:
                check(True, "a start whose Steam route can't be kept is refused")
            finally:
                G.write = real_write
            fo.remember(F.choice({"mode": "steam-host", "steam_direct": False, "name_from": "steam"}))
            check(G.saved_online(exe)["steam_direct"] is False and G.saved_online(exe)["name_from"] == "steam", "and back")
            G.write(exe, {"online.who": "public", "online.direct_too": True})
            fo.remember(F.choice({"mode": "ip-join", "name": "Cha", "join": "10.1.2.3:47661#" + KEY, "port": 47702}))
            text = open(toml, encoding="utf-8").read()
            check(G.saved_online(exe)["name"] == "Cha" and G.saved_online(exe)["router"] is True and KEY not in text, "a joiner's name and port; no key", text)
            check(fo.plain() == {"mode": "off"} and fo.off_args() == ["--hod.online=off"], "Play online off: a plain start is offline")
            G.write(exe, {"online.play": "steam"})
            check(fo.plain() == {"mode": "steam-host", "lobby": "public", "saved": True, "ipjoin": True, "port": 47702, "upnp": True},
                  "Play online on Steam: what the plain start does", fo.plain())
            G.write(exe, {"online.play": "direct"})
            check(fo.plain()["mode"] == "ip-host" and fo.plain()["name"] == "Cha", "Play online direct", fo.plain())
            fo.started(1, fo.plain(), "id", lambda: True)
            fo.games[1]["client"].handle({"online": {"mode": "ip-host", "join": "1.2.3.4:47702#" + KEY}})
            ic, _ = F.instance_choice(*fo.play(), 2, 47663)
            check(ic and ic["join"] == "127.0.0.1:47702#" + KEY, "instances join a game that is online by its saved settings", ic)
            fo.started(1, {"mode": "off"}, "id", lambda: True)
            check(isinstance(fo.games[1]["client"], LateFake), "an offline start is followed: Restart now may take it online")
            def refused(key, value):
                try:
                    G.write(exe, {key: value})
                except G.SettingsError:
                    return True
                return False
            for bad in ("Zo\u00eb", "a" * 16, 'a"b'):
                check(refused("online.name", bad), "Game settings refuses the name %r" % bad)
            check(refused("online.port", 80) and not refused("online.port", 47661), "Game settings refuses port 80")
            with open(toml, "w", encoding="utf-8") as f:
                f.write('[online]\nplay = "steam"\nport = "x"\nwho = "nobody"\n')
            v = G.saved_online(exe)
            check(v["port"] == 47661 and v["who"] == "friends" and v["play"] == "steam", "values the game refuses count as their defaults", v)
            with open(toml, "w", encoding="utf-8") as f:
                f.write("[online\n")
            check(fo.plain() == {"mode": "off"}, "a file that is no TOML: no choice")
            fo.remember({"mode": "ip-host", "name": "X", "port": 47661, "upnp": True})   # (no error: a start is never refused for it)
        finally:
            enemyproxy.fork_has_feature = real
        late = F.LateLink(3, "id", lambda: True, name="none", win=object())
        check(late.view()["offline"] and late.view()["online"] == {}, "no pipe yet: offline")
        late.connected = True
        late.handle({"online": {"mode": "steam-host"}})
        check(not late.view().get("offline") and late.view()["online"]["mode"] == "steam-host", "its pipe came: online")


def kept_file():
    """loader_data/forkonline.json through the Mod Loader's own reader: a good file stays from start to start, a damaged one is
    put aside once."""
    from hodlib import enemyproxy
    from modloader import gamesettings as G
    from modloader import modloader as ml
    kept_data, real = ml.DATA, enemyproxy.fork_has_feature
    with tempfile.TemporaryDirectory() as td:
        exe = os.path.join(td, "harmonyrecomp.exe")
        open(exe, "wb").close()
        ml.DATA = os.path.join(td, "loader_data")
        enemyproxy.fork_has_feature = lambda e, name: name == G.ONLINE_FEATURE
        path = os.path.join(ml.DATA, F.SETTINGS)
        notes = len(ml.LOADER_NOTES)
        try:
            def start():   # (a start of the Mod Loader, the page's fields and a start of the game)
                fo = F.ForkOnline(ml._load, ml._store, client_factory=FakeClient, exe=lambda: exe)
                s = fo.settings()
                fo.plain()
                return fo, s
            fo, _ = start()
            check(not os.path.exists(path), "no file yet: none is made by looking")
            fo.remember(F.choice({"mode": "ip-host", "name": "Cha", "port": 47700, "upnp": True}))
            text = open(path, encoding="utf-8").read()
            for k in (2, 3):
                fo, _ = start()
                check(os.listdir(ml.DATA) == [F.SETTINGS] and open(path, encoding="utf-8").read() == text and len(ml.LOADER_NOTES) == notes,
                      "start %d: a good file stays, no copy put aside" % k, os.listdir(ml.DATA))
                check(fo.way(G.saved_online(exe)) == "ip", "start %d: the way to play chosen last is remembered" % k)
            for bad in ("{\"way\": ", "[]"):
                with open(path, "w", encoding="utf-8") as f:
                    f.write(bad)
                before = len(os.listdir(ml.DATA))
                start()
                start()
                left = os.listdir(ml.DATA)
                check(F.SETTINGS not in left and len(left) == before and len(ml.LOADER_NOTES) == notes + before,
                      "a damaged file (%s) is put aside, once" % bad, (left, ml.LOADER_NOTES[notes:]))
        finally:
            ml.DATA, enemyproxy.fork_has_feature = kept_data, real
            del ml.LOADER_NOTES[notes:]


def room_codes():
    """Room codes over Cloudflare: the choice, the three things a host can send, and which way the window starts with."""
    from hodlib import roomserver as RS
    C = "K7QM-4XTR-9BHD"
    for t in (C, " k7qm-4xtr-9bhd\n", "k7qm4xtr9bhd", "K7QM \u2013 4XTR \u2013 9BHD"):
        check(RS.shown_code(t) == C and F.kind_of(t) == "code", "a room code: %r" % t)
    check(RS.plain_code("iLoU-0000-0000") == "110V00000000", "letters that look like others are read as those")
    check(not RS.plain_code(C + "X") and not RS.plain_code("") and not RS.plain_code("K7QM-4XTR-9B\u00d6D"), "no room code")
    check([F.kind_of(x) for x in ("[2001:db8::1]:47661", "1.2.3.4", "123456789012")] == ["ip", "ip", "code"], "part of a direct code; a code of digits only")
    was = os.environ.pop("HOD_ROOM_SERVER", None)   # (run_all_tests.py sets one for every test: here the players' address is looked at, nothing is asked)
    check(RS.url() == RS.URL and (not RS.URL or RS.NAME.fullmatch(RS.URL)), "our server's address: https and a name")
    real, RS.URL = RS.URL, ""
    said = err(F.choice, {"mode": "code-host", "name": "A"})
    check(RS.url() == "" and said and "not ready" in said, "no server: not ready", said)
    RS.URL = real
    env = {}
    for u, ok in (("https://rooms.example", True), ("http://127.0.0.1:8787/", True), ("http://rooms.example", False), ("http://127.0.0.1.example:1", False), ("ftp://x", False)):
        os.environ["HOD_ROOM_SERVER"] = u
        env[u] = (RS.url() == u.rstrip("/")) is ok if ok else RS.url() == ""
    check(all(env.values()), "a server only over https, or on this PC", env)
    os.environ["HOD_ROOM_SERVER"] = "https://rooms.example"      # (the phone app's Python has no _ssl: it can't ask, which is no answer of the server)
    asked, kept = [], sys.modules.get("_ssl")

    def refuse(*a, **k):
        asked.append(a)
        raise OSError("unknown url type: https")
    check(RS.can_ask() and RS.status(refuse)["word"] == "unreachable" and asked, "a server that doesn't answer is told where it can be asked")
    del asked[:]
    sys.modules["_ssl"] = None
    try:
        check(not RS.can_ask() and RS.status(refuse) == {"word": "", "until": 0} and not asked, "without encryption nobody asks and nothing is said against room codes")
        os.environ["HOD_ROOM_SERVER"] = "http://127.0.0.1:9"
        check(RS.status(refuse)["word"] == "unreachable" and asked, "a test's own server on this PC is asked all the same")
    finally:
        sys.modules["_ssl"] = kept
    os.environ["HOD_ROOM_SERVER"] = "http://127.0.0.1:9"
    check((F.kind_of("109775240000000001"), F.kind_of("1.2.3.4:47661#" + KEY), F.kind_of("hello")) == ("steam", "ip", ""), "the other two, and neither")
    check(F.start_args(F.choice({"mode": "code-host", "name": "A", "port": 1, "upnp": True})) == ["--hod.online=code-host", "--hod.name=A"], "opening: a name, no port, no router")
    check(F.start_args(F.choice({"mode": "code-join", "name": "A", "join": "k7qm4xtr9bhd"})) == ["--hod.online=code-join", "--hod.join=" + C, "--hod.name=A"], "joining")
    check(err(F.choice, {"mode": "code-join", "name": "A", "join": "K7QM"}) is not None and err(F.choice, {"mode": "code-host"}) is not None, "half a code or no name: refused")
    ic, _ = F.instance_choice({"mode": "code-host", "name": "A"}, {"join": C}, 2, 5)
    check(ic == {"mode": "code-join", "join": C, "port": 5, "name": "A 2"}, "instances join by the code", ic)
    for first in ({"mode": "code-host", "name": "A"}, {"mode": "code-join", "join": C, "name": "A"}, F.saved_choice({"play": "code", "name": "A"})):
        args = [F.start_args(F.instance_choice(first, {"join": C}, n, 47661 + n)[0]) for n in (2, 3)]
        check(["--hod.port=47663" in args[0], "--hod.port=47664" in args[1]] == [True, True], "each with a port of its own: else all are one player to the host", args)
    check(F.instance_choice({"mode": "code-host", "name": "A"}, {}, 2, 5)[0] is None, "not before there is one")
    from modloader import gamesettings as G, roomcodes as RC
    real, saved, store, has = (G.has_room_codes, G.saved_online), None, {}, [True]
    G.has_room_codes = lambda exe: has[0]
    G.saved_online = lambda exe: saved and dict(saved)
    try:
        fo = F.ForkOnline(lambda n, d: store.get(n, d), lambda n, o: store.__setitem__(n, o))
        fo.settings = lambda: {}
        way = lambda: fo.state()["settings"]["way"]   # noqa: E731
        check(fo.way({"play": "off"}) == "code" and way() == "code", "first time: room code")
        check(fo.way({"play": "steam"}) == "steam" and fo.way({"play": "direct"}) == "ip", "a way chosen before in the game stays")
        fo.remember({"mode": "steam-host"})
        check(way() == "steam", "the last way stays")
        fo.remember({"mode": "code-join", "name": "A", "join": C})
        check(way() == "steam" and C not in json.dumps(store), "joining changes nothing of it, no code is kept", store)
        fo.remember({"mode": "ip-host", "name": "A", "port": 47661, "upnp": True})
        check(way() == "ip" and store[F.SETTINGS]["name"] == "A", "beside name and port")
        fo.remember({"mode": "code-host", "name": "A"})
        has[0] = False
        check(way() == "steam" and fo.state()["codes"]["word"] == "too_old", "an OpenHoD without them: Steam, and none offered")
    finally:
        G.has_room_codes, G.saved_online = real
    check(F.saved_choice({"play": "code", "name": ""}) == {"mode": "code-host", "name": "Player", "saved": True}, "a plain start by a saved room code")
    # can they be used
    import http.client
    import io
    import urllib.error

    class Answer(io.BytesIO):
        pass

    def said(v):
        def open_(req, timeout):
            if isinstance(v, Exception):
                raise v
            return Answer(v if isinstance(v, bytes) else json.dumps(v).encode())
        return RS.status(open_)
    check(said({"rooms": "open", "until": 0}) == {"word": "", "until": 0} and said({"rooms": "limit", "until": 1798761600}) == {"word": "limit", "until": 1798761600}, "the server's answers")
    check(said(urllib.error.HTTPError("u", 403, "m", {"X-HoD-Error": "too_old"}, None))["word"] == "too_old" and said(http.client.BadStatusLine("x"))["word"] == "down", "a refusal with the server's word; a broken answer")
    check([said(v)["word"] for v in ({"rooms": "down", "until": 0}, {"rooms": "x"}, {"rooms": []}, {}, [], b"<html>", urllib.error.HTTPError("u", 429, "m", None, None))] == ["down"] * 7
          and said(OSError("no net"))["word"] == "unreachable" and said({"rooms": "limit", "until": "<b>"})["until"] == 0, "none, or one nobody can read")
    # the server moves: once, only to an https name, kept as long as the program runs
    def moving(first, second=None):
        asked = []

        def open_(req, timeout):
            asked.append(req.full_url)
            return Answer(json.dumps(first if len(asked) == 1 else second).encode())
        RS.MOVED = ""
        return RS.status(open_), asked, RS.status(open_)
    there = {"rooms": "open", "until": 0, "move": "https://third.example"}
    v, asked, again = moving({"rooms": "down", "until": 0, "move": "https://new.example"}, there)
    check(v == again == {"word": "", "until": 0} and asked == ["http://127.0.0.1:9/v1/status"] + ["https://new.example/v1/status"] * 2, "the server moves: asked there, once, and from then on", (v, asked))
    for bad in ("http://new.example", "https://new.example/x", "https://a:1", "https://NEW.example", "https://new.example\n", 5, None, ["https://new.example"]):
        v, asked, _ = moving({"rooms": "down", "until": 0, "move": bad}, {"rooms": "down", "until": 0})
        check(v == {"word": "down", "until": 0} and RS.MOVED == "" and all("127.0.0.1" in u for u in asked), "not sent on to %r" % (bad,))
    RS.MOVED = ""
    t, answer, asked = [0.0], [{"word": "limit", "until": 5}], []
    s = RC.Status(lambda: asked.append(1) or dict(answer[0]), lambda: "x", lambda: t[0])
    first = s.look()
    s.busy.join(5)
    check(first["word"] == "" and s.look() == {"word": "limit", "until": 5} and len(asked) == 1, "asked in the background; nothing said before the answer")
    answer[0], t[0] = {"word": "", "until": 0}, 59.0
    s.look()
    t[0] = 60.5
    s.look()
    s.busy.join(5)
    check(s.look()["word"] == "" and len(asked) == 2, "at most once a minute", asked)
    check(RC.Status(url=lambda: "").look()["word"] == "not_ready" == RC.Status(url=lambda: "").ask_now()["word"], "no server: not ready, nothing asked")
    del os.environ["HOD_ROOM_SERVER"]
    if was is not None:
        os.environ["HOD_ROOM_SERVER"] = was


class FakeClient:
    def __init__(self, n, launch_id, alive):
        self.sent = []
        self.c = F.PipeClient(n, launch_id, alive, win=object())

    def start(self):
        return self

    def stop(self):
        pass

    def handle(self, m):
        self.c.handle(m)

    def view(self):
        return self.c.view()

    def send(self, o):
        self.sent.append(o)
        return True


# ---------------------------------------------------------------- a stand-in game: the pipe made as the game makes it
k32 = ctypes.WinDLL("kernel32", use_last_error=True)
k32.CreateNamedPipeW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, w.DWORD, w.DWORD, w.DWORD, w.DWORD, ctypes.c_void_p]
k32.CreateNamedPipeW.restype = w.HANDLE
k32.ConnectNamedPipe.argtypes = [w.HANDLE, ctypes.c_void_p]
k32.ReadFile.argtypes = [w.HANDLE, ctypes.c_void_p, w.DWORD, ctypes.POINTER(w.DWORD), ctypes.c_void_p]
k32.WriteFile.argtypes = [w.HANDLE, ctypes.c_void_p, w.DWORD, ctypes.POINTER(w.DWORD), ctypes.c_void_p]
k32.CloseHandle.argtypes = [w.HANDLE]
k32.DisconnectNamedPipe.argtypes = [w.HANDLE]
k32.FlushFileBuffers.argtypes = [w.HANDLE]


class FakeGame:
    """Accepts one client: reads its hello line, refuses a wrong id (closes), else sends `lines` and collects what
    the client sends until `stop`."""
    def __init__(self, name, want_id, lines):
        self.name, self.want_id, self.lines = name, want_id, lines
        self.hello, self.got, self.done = None, [], threading.Event()
        self.h = k32.CreateNamedPipeW(name, 0x3 | 0x00080000, 0x0 | 0x0 | 0x0 | 0x8, 1, 65536, 65536, 0, None)
        assert self.h not in (None, ctypes.c_void_p(-1).value), ctypes.get_last_error()
        self.t = threading.Thread(target=self.run, daemon=True)
        self.t.start()

    def readline(self):
        buf = b""
        while not buf.endswith(b"\n"):
            b, n = ctypes.create_string_buffer(1), w.DWORD(0)
            if not k32.ReadFile(self.h, b, 1, ctypes.byref(n), None) or not n.value:
                return None
            buf += b.raw[:1]
        return json.loads(buf)

    def run(self):
        k32.ConnectNamedPipe(self.h, None)
        self.hello = self.readline()
        if not self.hello or self.hello.get("hello") != self.want_id:
            k32.DisconnectNamedPipe(self.h)
            k32.CloseHandle(self.h)
            self.done.set()
            return
        for ln in self.lines:
            data = (json.dumps(ln) + "\n").encode()
            n = w.DWORD(0)
            k32.WriteFile(self.h, data, len(data), ctypes.byref(n), None)
        while True:
            m = self.readline()
            if m is None:
                break
            self.got.append(m)
            if m.get("leave"):
                break
        k32.FlushFileBuffers(self.h)
        k32.DisconnectNamedPipe(self.h)
        k32.CloseHandle(self.h)
        self.done.set()


def wait(cond, secs=5):
    end = time.time() + secs
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.05)
    return False


def pipe():
    name = r"\\.\pipe\hodfork-test-%s" % uuid.uuid4().hex[:8]
    state = {"mode": "ip-host", "state": "listening", "join": "198.51.100.4:47661#" + KEY, "lan": False,
             "members": [{"name": "Shanoa", "self": True, "host": True, "link": "self"}]}
    alive = [True]
    c = F.PipeClient(1, "goodid", lambda: alive[0], name=name).start()   # (the game isn't up yet: it retries)
    time.sleep(0.7)
    check(not c.view()["connected"], "pipe: no game yet, not connected (retrying)")
    g = FakeGame(name, "goodid", [{"online": state}, {"notice": "Alucard joined"}, {"refused": "different mods"}])
    check(wait(lambda: c.view()["online"].get("join")), "pipe: connects once the game makes the pipe, reads its state", c.view())
    check(g.hello == {"hello": "goodid"}, "pipe: the first line is the hello with HOD_LAUNCH_ID", g.hello)
    check(wait(lambda: c.view()["refused"] == "different mods"), "pipe: a refusal is kept")
    v = c.view()
    check([n["text"] for n in v["notices"]] == ["Alucard joined", "refused: different mods"], "pipe: notices in order", v["notices"])
    check(c.send({"leave": True}), "pipe: leave is sent")
    check(g.done.wait(5) and g.got == [{"leave": True}], "pipe: the game got {\"leave\": true}", g.got)
    alive[0] = False
    check(wait(lambda: c.view()["ended"]), "pipe: the client ends when the link closes and the game is gone")
    # a wrong hello: the game closes the link
    name2 = r"\\.\pipe\hodfork-test-%s" % uuid.uuid4().hex[:8]
    g2 = FakeGame(name2, "rightid", [{"online": state}])
    alive2 = [True]
    c2 = F.PipeClient(2, "wrongid", lambda: alive2[0], name=name2).start()
    check(g2.done.wait(5) and g2.hello == {"hello": "wrongid"}, "pipe: a wrong id reaches the game, which drops it")
    time.sleep(0.5)
    check(not c2.view()["online"], "pipe: nothing read after a refused hello")
    alive2[0] = False
    check(wait(lambda: c2.view()["ended"]), "pipe: then the client ends with the game")


# ---------------------------------------------------------------- HTTP
LAUNCHER = '''import os, sys
sys.path.insert(0, %(tools)r)
from modloader import modloader as ml
ml.DATA = %(data)r
ml.config = lambda: {"exe": %(exe)r}
ml.WAIT_NOTE = os.path.join(ml.DATA, "start_wait.json")
ml.ONLINE.data_dir = ml.DATA
ml.FORK_ONLINE._load = ml._load
ml.FORK_ONLINE._store = ml._store
ml.game_running = lambda: False
if %(needs)r:
    def refuse(**k):
        raise ml.NeedsEnemies("a chapter's enemies can't run", [{"title": "My Level"}])
    ml.launch_game = refuse
sys.argv = ["modloader.py", "--no-browser", "--port", %(port)r]
ml.main()
'''


class LateFake(FakeClient):
    pass


def post(port, path, body):
    req = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path), json.dumps(body).encode(),
                                 {"X-HoD-Loader": "1", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def get(port, path):
    with urllib.request.urlopen("http://127.0.0.1:%d%s" % (port, path), timeout=20) as r:
        return r.read().decode("utf-8")


def http():
    from modloader.test_charviewer_page import free_port
    tmp = tempfile.mkdtemp(prefix="fko_")
    proc = None
    try:
        game = os.path.join(tmp, "fork")
        os.makedirs(game)
        open(os.path.join(game, "harmonyrecomp.exe"), "wb").write(b"MZ")
        open(os.path.join(game, "hodfork.json"), "w").write(json.dumps({"hodfork": 1, "version": "0.14.0-hod.1"}))
        other = os.path.join(tmp, "wrex")
        os.makedirs(other)
        open(os.path.join(other, "harmonyrecomp.exe"), "wb").write(b"MZ")
        data = os.path.join(tmp, "data")
        os.makedirs(data)

        def run(exe, needs=False):
            port = free_port()
            script = os.path.join(tmp, "launch_%d.py" % port)
            open(script, "w").write(LAUNCHER % {"tools": TOOLS, "data": data, "exe": os.path.join(exe, "harmonyrecomp.exe"), "port": str(port), "needs": needs})
            p = subprocess.Popen([sys.executable, "-I", script], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            for _ in range(200):
                try:
                    get(port, "/api/state")
                    break
                except OSError:
                    time.sleep(0.1)
            return p, port

        proc, port = run(game)
        code, s = post(port, "/api/forkonline/state", {})
        check(code == 200 and s["fork"] is True and s["settings"]["port"] == 47661 and s["lobby_base"] == 47661,
              "HTTP: state on a fork: fork true, default port", s)
        code, s = post(port, "/api/forkonline/start", {"mode": "ip-join", "name": "A", "join": "1.2.3.4:47661"})
        check(code == 400 and "key" in s["error"], "HTTP: a join string without its key is refused with the reason", s)
        code, s = post(port, "/api/forkonline/start", {"mode": "ip-host", "name": "Jonathan", "port": 47690, "upnp": False})
        check(code == 400 and s["error"] and s["pending"] is None, "HTTP: a start that can't start (no game folders) leaves no choice armed", s)
        code, s = post(port, "/api/forkonline/state", {})
        check(s["settings"] == {"name": "Jonathan", "port": 47690, "upnp": False, "way": "ip"}, "HTTP: name, port and UPnP remembered", s["settings"])
        saved = open(os.path.join(data, "forkonline.json"), encoding="utf-8").read()
        check("Jonathan" in saved and "#" not in saved, "HTTP: loader_data/forkonline.json holds no join string")
        code, s = post(port, "/api/forkonline/leave", {"n": 1})
        check(s["router"] is (os.name == "nt") and (set(s["steam"]) == {"running", "signed_in"} if os.name == "nt" else s["steam"] is None),
              "HTTP: state says how Steam stands and whether the game can ask the router", (s["steam"], s["router"]))
        check(code == 400 and "isn't linked" in s["error"], "HTTP: leave with no game from here: refused", s)
        page = get(port, "/")
        check('id="dlg-forkonline"' in page and '/forkonline.js' in page, "HTTP: the page has the fork online dialog and its script")
        js = get(port, "/forkonline.js")
        check("/api/forkonline/start" in js, "HTTP: forkonline.js is served")
        proc.terminate()
        proc.wait(10)
        proc, port = run(game, needs=True)
        host = {"mode": "ip-host", "name": "Jonathan"}
        code, s = post(port, "/api/forkonline/start", dict(host, ask=True))
        check(code == 200 and s["needs_enemies"] == [{"title": "My Level"}] and not s["error"] and s["pending"] is None,
              "HTTP: the page's start is asked what to do about chapters that can't run, as Start is", s)
        code, s = post(port, "/api/forkonline/start", host)
        check(code == 400 and "can't run" in s["error"] and "needs_enemies" not in s, "HTTP: any other online start gets the refusal", s)
        proc.terminate()
        proc.wait(10)
        proc, port = run(other)
        code, s = post(port, "/api/forkonline/state", {})
        check(code == 200 and s["fork"] is False, "HTTP: on another build, state says not the fork", s)
        code, s = post(port, "/api/forkonline/start", {"mode": "steam-host"})
        check(code == 400 and "needs OpenHoD" in s["error"], "HTTP: a fork online start on another build is refused", s)
    finally:
        if proc and proc.poll() is None:
            proc.terminate()
            proc.wait(10)
        shutil.rmtree(tmp, ignore_errors=True)


def steam_files():
    from modloader import forkinstall as FI
    tmp = tempfile.mkdtemp(prefix="fks_")
    try:
        dll = os.path.join(tmp, "src.dll")
        open(dll, "wb").write(b"valve")
        game = os.path.join(tmp, "game")
        os.makedirs(game)
        note = FI.ship_steam(game, dll)
        check(open(os.path.join(game, "steam_appid.txt")).read() == "480\n" and
              open(os.path.join(game, "steam_api64.dll"), "rb").read() == b"valve" and "placed" in note,
              "install: steam_appid.txt (480) and steam_api64.dll beside the exe", note)
        note = FI.ship_steam(game, os.path.join(tmp, "none.dll"))
        check("kept" in note and os.path.isfile(os.path.join(game, "steam_api64.dll")), "no DLL in loader_data: the copy's own is kept", note)
        os.remove(os.path.join(game, "steam_api64.dll"))
        note = FI.ship_steam(game, os.path.join(tmp, "none.dll"))
        check("missing" in note and os.path.isfile(os.path.join(game, "steam_appid.txt")), "no DLL anywhere: a note, not an error", note)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    unit()
    room_codes()
    saved_page()
    kept_file()
    steam_files()
    pipe()
    http()
    print("\n%d failed" % len(FAILS) if FAILS else "\nall passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
