"""Offline checks for instances.py (Play's Start Instance 2-6): the settings, the output device list (a stand-in
registry and this PC's own), an instance's settings file and folder (in a temp folder: a stand-in game folder and
content folder), its variables and command line, and Play's extras. Nothing is started.
  .venv/Scripts/python.exe -I tools/modloader/test_instances.py"""
import os
import shutil
import sys
import tempfile
import tomllib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from modloader import instances as I  # noqa: E402

FAILS = []


def check(c, what):
    print(("ok   " if c else "FAIL ") + what)
    if not c:
        FAILS.append(what)


DEV_A = "{0.0.0.00000000}.{11111111-2222-3333-4444-555555555555}"
DEV_B = "{0.0.0.00000000}.{aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee}"


def test_settings():
    print("-- settings")
    store = {}
    load = lambda n, d: store.get(n, d)   # noqa: E731
    put = lambda n, v: store.__setitem__(n, v)   # noqa: E731
    s = I.settings(load)
    check(s == {"devices": {str(n): "" for n in range(1, 7)}, "own_pads": False}, "defaults: every instance Default, own pads off")
    out = I.save_settings(put, {"devices": {"1": DEV_A, "3": DEV_B}, "own_pads": True})
    check(out["devices"]["1"] == DEV_A and out["devices"]["3"] == DEV_B and out["devices"]["2"] == "" and out["own_pads"],
          "saved: devices of 1 and 3, own pads")
    check(I.settings(load) == out, "read back")
    try:
        I.save_settings(put, {"devices": {"2": "Speakers"}})
        check(False, "a name instead of an id is refused")
    except I.InstanceError as e:
        check("instance 2" in str(e), "a name instead of an id is refused (%s)" % e)
    store["instances.json"] = {"devices": {"4": "junk", "5": DEV_A}, "own_pads": 1}
    s = I.settings(load)
    check(s["devices"]["4"] == "" and s["devices"]["5"] == DEV_A and s["own_pads"] is True, "a bad stored id reads as Default")


class FakeKey:
    def __init__(self, d):
        self.d = d

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class FakeReg:
    HKEY_LOCAL_MACHINE = object()
    KEY_READ = 1
    KEY_WOW64_64KEY = 2

    def __init__(self, devices, names=None):
        self.root = FakeKey({"keys": devices})
        self.names = names or {}   # (device id: the full name Windows shows)

    def OpenKey(self, parent, name, *a):
        if parent is self.HKEY_LOCAL_MACHINE:
            if name == I.RENDER_KEY:
                return self.root
            top, _, dev_id = name.rpartition("\\")
            if top != I.ENDPOINT_KEY or dev_id not in self.names:
                raise OSError(name)
            return FakeKey({"values": {"FriendlyName": self.names[dev_id]}})
        sub = parent.d.get("keys", {}).get(name)
        if sub is None:
            raise OSError(name)
        return FakeKey(sub)

    def EnumKey(self, k, i):
        keys = sorted(k.d.get("keys", {}))
        if i >= len(keys):
            raise OSError("no more")
        return keys[i]

    def QueryValueEx(self, k, name):
        if name not in k.d.get("values", {}):
            raise OSError(name)
        return k.d["values"][name], 1


def test_devices():
    print("-- output devices")

    def dev(state, desc, adapter):
        return {"values": {"DeviceState": state},
                "keys": {"Properties": {"values": {I.PK_DESC: desc, I.PK_ADAPTER: adapter}}}}
    reg = FakeReg({"{AAAAAAAA-BBBB-CCCC-DDDD-EEEEEEEEEEEE}": dev(1, "Speakers", "Realtek(R) Audio"),
                   "{11111111-2222-3333-4444-555555555555}": dev(1, "Headphones", "USB Audio"),
                   "{99999999-2222-3333-4444-555555555555}": dev(4, "Unplugged", "HDMI"),
                   "{not-a-guid}": dev(1, "Odd", "")})
    d = I.audio_devices(reg)
    check([x["name"] for x in d] == ["Headphones (USB Audio)", "Speakers (Realtek(R) Audio)"],
          "active devices only, by name, with their adapter (%s)" % d)
    check(d[1]["id"] == DEV_B and d[0]["id"] == DEV_A, "ids: {0.0.0.00000000}.<guid in lower case>")
    usb = {"{AAAAAAAA-BBBB-CCCC-DDDD-EEEEEEEEEEEE}": dev(1, "Speakers", "USB Audio"),
           "{11111111-2222-3333-4444-555555555555}": dev(1, "Speakers", "USB Audio")}
    names = lambda **n: [x["name"] for x in I.audio_devices(FakeReg(usb, {DEV_A: n["a"], DEV_B: n["b"]}))]
    check(names(a="Speakers (USB Audio)", b="Speakers (2- USB Audio)") == ["Speakers (2- USB Audio)", "Speakers (USB Audio)"],
          "two devices of one kind: with the number Windows shows")
    check(I.device_name(DEV_B, FakeReg(usb, {DEV_B: "Speakers (2- USB Audio)"})) == "Speakers (2- USB Audio)",
          "one device's name by its id: with the number too")
    check(names(a="Old name (3- USB Audio)", b="Speakers (2- Other)") == ["Speakers (3- USB Audio)", "Speakers (USB Audio)"],
          "a renamed device: its new name, and the number; another adapter's number is not taken")
    check(I.unlike([{"id": "{b}", "name": "TV"}, {"id": "{a}", "name": "TV"}, {"id": "{c}", "name": "Amp"}]) ==
          [{"id": "{c}", "name": "Amp"}, {"id": "{a}", "name": "TV"}, {"id": "{b}", "name": "TV (2)"}], "one name twice: told apart by id")
    if os.name != "nt":
        import types
        sinks = '[{"index": 9, "description": "TV"}, {"index": 4, "description": "TV"}, {"index": 5, "description": "Kopfh\\u00f6rer"}]'
        ran = lambda *a, **k: types.SimpleNamespace(returncode=0, stdout=sinks.encode())
        check([x["name"] for x in I.output_devices(ran)] == ["Kopfh\u00f6rer", "TV", "TV (2)"], "Linux: the sound server's outputs")
        check(I.output_devices(lambda *a, **k: types.SimpleNamespace(returncode=1, stdout=b"")) == [], "no sound server: none")
    real = I.audio_devices()
    print("     this PC: %s" % ", ".join(x["name"] for x in real))
    check(all(I.ID_RE.match(x["id"]) for x in real), "this PC's list reads (%d device(s)), every id well formed" % len(real))


def test_toml():
    print("-- an instance's settings file")
    main = ('# my settings\nnetplay_enabled = false\nnetplay_name = "Shanoa Fan Club X"\nfullscreen = true\n'
            'netplay_server = "203.0.113.23"\n[Graphics]\nvsync = true\n')
    t = I.instance_toml(main, 2, r"C:\L\instances\2", True)
    v = I.toml_values(t)
    check(v["netplay_enabled"] == "true" and v["fullscreen"] == "false", "online on, windowed (the lines replaced)")
    check(v["netplay_name"] == '"Shanoa Fan Cl 2"', "name: the player's, cut to fit \" 2\" in 15 (%s)" % v["netplay_name"])
    check(v["netplay_port"] == str(I.LOBBY_BASE + 2) and v["input_backend"] == '"xinput"', "own lobby port; xinput for own pads")
    check(v["log_file"] == '"C:\\\\L\\\\instances\\\\2\\\\OpenHoD.log"', "its own log file, escaped (%s)" % v["log_file"])
    check(v["netplay_server"] == '"203.0.113.23"' and "vsync = true" in t and "# my settings" in t, "the rest kept as it is")
    check(t.count("netplay_enabled") == 1 and t.count("fullscreen") == 1, "no key twice")
    check(v["netplay_remote_port"] == "47662", "search through the room server only: remote port 47662 (no lobby there)")
    t2 = I.instance_toml('netplay_port = 47662\nnetplay_remote_port = 47658\n', 3, "X", True)
    v2 = I.toml_values(t2)
    check(v2["netplay_remote_port"] == "47668" and t2.count("netplay_remote_port") == 1,
          "the player's lobby on 47662: the next free search port, the player's 47658 line replaced (%s)" % v2["netplay_remote_port"])
    used = {47658, 47660} | {I.LOBBY_BASE + k for k in range(2, 7)}
    check(all(p not in used and not 48001 <= p <= 49023 for p in I.SEARCH_PORTS), "search ports: no lobby, room server or game socket port")
    t = I.instance_toml('a = 1\n[Graphics]\nvsync = true\n', 4, "X", True)
    check(t.index("netplay_port") < t.index("[Graphics]") and t.index("input_backend") < t.index("[Graphics]"),
          "added keys go before the first [table] (top-level)")
    t = I.instance_toml("", 6, "X", False)
    v = I.toml_values(t)
    check(v["netplay_name"] == '"Player 6"' and "input_backend" not in v, "an empty file: Player 6, no input_backend")
    check(I.toml_values(I.instance_toml("", 5, "X", True))["input_backend"] == '"xinput"',
          "own pads: instance 5 on xinput too")
    check(I.instance_name("ABCDEFGHIJKLMNOP", 3) == "ABCDEFGHIJKLM 3" and len(I.instance_name("x" * 40, 5)) == 15, "names fit 15")
    for n in range(2, 7):
        p = I.LOBBY_BASE + n
        check(p not in (47658, 47660) and not 48001 <= p <= 49023, "instance %d's lobby port %d: free of 47658, 47660, the game socket's" % (n, p))


def test_prepare():
    print("-- an instance's folder")
    tmp = tempfile.mkdtemp(prefix="hodinst_")
    try:
        game, content, data = os.path.join(tmp, "game"), os.path.join(tmp, "content"), os.path.join(tmp, "loader_data")
        os.makedirs(game)
        exe = os.path.join(game, "OpenHoD.exe")
        open(exe, "wb").close()
        try:
            I.prepare(data, 2, exe, content, False)
            check(False, "no settings file: refused")
        except I.InstanceError as e:
            check("settings file" in str(e), "no settings file: refused (%s)" % e)
        open(os.path.join(game, "OpenHoD.toml"), "w").write('netplay_name = "Me"\n')
        os.makedirs(os.path.join(content, I.SHARED, I.TITLE_ID, "00000002", "mychapter"))
        save = os.path.join(content, "B13EBABEBABEBABE", I.TITLE_ID, "00000001", "dchd_savedata")
        os.makedirs(save)
        open(os.path.join(save, "savedata.dat"), "wb").write(b"main save")
        os.makedirs(os.path.join(content, "cache", "shaders"))
        f = I.prepare(data, 3, exe, content, True)
        check(f == os.path.join(data, "instances", "3"), "the folder: loader_data/instances/3")
        v = I.toml_values(open(os.path.join(f, "OpenHoD.toml")).read())
        check(v["netplay_name"] == '"Me 3"' and v["input_backend"] == '"xinput"', "its settings file")
        link = os.path.join(f, "user", I.SHARED)
        check(I._is_junction(link) and os.path.isdir(os.path.join(link, I.TITLE_ID, "00000002", "mychapter")),
              "the DLC folder: a junction to the player's (the installed chapters)")
        inst_save = os.path.join(f, "user", "B13EBABEBABEBABE", I.TITLE_ID, "00000001", "dchd_savedata", "savedata.dat")
        check(open(inst_save, "rb").read() == b"main save", "the profile save: copied once")
        check(not os.path.exists(os.path.join(f, "user", "cache")), "the cache is its own (not copied)")
        open(inst_save, "wb").write(b"instance save")
        I.prepare(data, 3, exe, content, False)
        check(open(inst_save, "rb").read() == b"instance save", "a later start keeps the instance's own save")
        v = I.toml_values(open(os.path.join(f, "OpenHoD.toml")).read())
        check("input_backend" not in v, "the settings file is written again each start (own pads off now)")
        for bad in (1, 7):
            try:
                I.prepare(data, bad, exe, content, False)
                check(False, "instance %d refused" % bad)
            except I.InstanceError:
                check(True, "instance %d refused" % bad)
        # the junction is unlinked, never followed, when cleaning up
        os.rmdir(link)
        check(os.path.isdir(os.path.join(content, I.SHARED, I.TITLE_ID)), "unlinking the junction leaves the player's DLC")
    finally:
        for root, dirs, _ in os.walk(tmp):
            for d in dirs:
                p = os.path.join(root, d)
                if I._is_junction(p):
                    os.rmdir(p)
        shutil.rmtree(tmp)


def test_start():
    print("-- the start")
    sets = {"devices": {"1": DEV_A, "2": "", "3": DEV_B, "4": "", "5": "", "6": ""}, "own_pads": True}
    env = I.start_env({"HOD_FEATURES": "pad-message-box", "HOD_AUDIO_DEVICE": DEV_A, "HOD_PAD": "1"}, 3, r"C:\L\i\3", sets)
    check(env == {"HOD_FEATURES": "pad-message-box", "HOD_INSTANCE": "3", "HOD_INSTANCE_DIR": r"C:\L\i\3",
                  "HOD_GAME_PORT": "0", "HOD_PAD": "3", "HOD_AUDIO_DEVICE": DEV_B}, "instance 3's variables (%s)" % env)
    check([I.start_env({}, n, "F", sets).get("HOD_PAD") for n in (2, 3, 4, 5, 6)] == ["2", "3", "4f", "4f", "4f"],
          "own pads: 2-3 their own, 4-6 share pad 4 by focus")
    env = I.start_env({"HOD_AUDIO_DEVICE": DEV_A}, 2, "F", dict(sets, own_pads=False))
    check("HOD_PAD" not in env and "HOD_AUDIO_DEVICE" not in env, "instance 2: no pad, Default device (Play's removed)")
    cmd = I.start_cmd(["x.exe", "--game_data_root=G", "--user_data_root=C", "--input_backend=xinput"], r"C:\L\i\2")
    check(cmd == ["x.exe", "--game_data_root=G", r"--user_data_root=C:\L\i\2\user"], "its command line (%s)" % cmd)
    tmp = tempfile.mkdtemp(prefix="hodinst_")
    try:
        exe = os.path.join(tmp, "OpenHoD.exe")
        open(os.path.join(tmp, "OpenHoD.toml"), "w").write("netplay_enabled = false\n")
        e, a = I.play_extras(sets, exe)
        check(e == {"HOD_AUDIO_DEVICE": DEV_A, "HOD_PAD": "1"} and a == ["--input_backend=xinput"], "Play: device, pad 1, xinput")
        open(os.path.join(tmp, "OpenHoD.toml"), "w").write('input_backend = "sdl"\nnetplay_enabled = true\n')
        e, a = I.play_extras(sets, exe)
        check(a == [], "Play: the player's own input_backend line wins (no option that it would beat)")
        e, a = I.play_extras({"devices": {}, "own_pads": False}, exe)
        check(e == {} and a == [], "Play with nothing set: unchanged")
        check(I.online_note(exe) == "", "online on: no note")
        open(os.path.join(tmp, "OpenHoD.toml"), "w").write("netplay_enabled = false\n")
        check("online play off" in I.online_note(exe), "online off: a note")
    finally:
        shutil.rmtree(tmp)


def test_redirects():
    print("-- the instance's redirect table")
    tmp = tempfile.mkdtemp(prefix="hodinst_")
    try:
        content, folder = os.path.join(tmp, "content"), os.path.join(tmp, "loader_data", "instances", "2")
        pkgs = os.path.join(content, I.SHARED, I.TITLE_ID, "00000002")
        built = os.path.join(tmp, "loader_data", "hodmods", "built", "0123456789abcdef")
        os.makedirs(built)
        table = os.path.join(built, "redirects.txt")
        open(table, "w", newline="\n").write("hodredirects 1\nroot game G:\\game\nroot content %s\n"
                                              "content:dlc07/data/item/x.dat\t%s\\dlc07\\x.dat\n" % (pkgs, built))
        env = {"HOD_REDIRECTS": table, "HOD_INSTANCE": "2"}
        out = I.redirects_env(env, 2, folder, content)
        copy = os.path.join(built, "redirects-instance2.txt")
        check(out["HOD_REDIRECTS"] == copy and env["HOD_REDIRECTS"] == table, "a copy beside Play's table (Play's env unchanged)")
        got = open(copy).read().splitlines()
        want = os.path.join(folder, "user", I.SHARED, I.TITLE_ID, "00000002")
        check(got[2] == "root content " + want, "its content root: through the instance's own user folder (%s)" % got[2])
        check(got[:2] + got[3:] == open(table).read().splitlines()[:2] + open(table).read().splitlines()[3:],
              "every other line as Play's")
        check(I.redirects_env({"HOD_REDIRECTS": table}, 3, folder, content)["HOD_REDIRECTS"].endswith("redirects-instance3.txt"),
              "one copy per instance")
        check(I.redirects_env({}, 2, folder, content) == {}, "no table: unchanged")
        plain = os.path.join(built, "plain.txt")
        open(plain, "w").write("hodredirects 1\nroot game G:\\game\n")
        check(I.redirects_env({"HOD_REDIRECTS": plain}, 2, folder, content)["HOD_REDIRECTS"] == plain,
              "no content root (no official package file): unchanged")
        other = os.path.join(built, "other.txt")
        open(other, "w").write("hodredirects 1\nroot content %s\n" % os.path.join(tmp, "elsewhere"))
        check(I.redirects_env({"HOD_REDIRECTS": other}, 2, folder, content)["HOD_REDIRECTS"] == other,
              "a content root outside the shared content folder: unchanged")
    finally:
        shutil.rmtree(tmp)


def _w(p, text):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", newline="\n") as f:
        f.write(text)


def _r(p):
    with open(p) as f:
        return f.read()


def test_own_saves():
    print("-- the instance's own saves and mod saves")
    tmp = tempfile.mkdtemp(prefix="hodinst_")
    try:
        game, content, data = os.path.join(tmp, "game"), os.path.join(tmp, "content"), os.path.join(tmp, "loader_data")
        exe = os.path.join(game, "OpenHoD.exe")
        _w(os.path.join(game, "OpenHoD.toml"), 'netplay_name = "Me"\n')
        open(exe, "wb").close()
        x, u = "B13EBABEBABEBABE", "0123456789abcdef0123456789abcdef"
        save = os.path.join(content, x, I.TITLE_ID, "00000001", "dchd_savedata", "savedata.dat")
        _w(save, "main save")
        hm = os.path.join(content, I.MOD_SAVES)
        _w(os.path.join(hm, u + "-SAVES", x, "store.json"), "main store")
        _w(os.path.join(hm, u + "-SAVES", "owner.json"), "{}")
        _w(os.path.join(hm, u + "-SAVES", "debug", x, "store.json"), "debug store")
        _w(os.path.join(hm, I.PROFILES_DIR, x, "numbers.json"), "numbers")
        _w(os.path.join(hm, I.CHARACTERS_DIR, x, "character_rows.bin"), "fallback rows")
        _w(os.path.join(hm, "store.lock"), "")
        _w(os.path.join(hm, "_backups", "a.zip"), "zip")
        f = I.prepare(data, 2, exe, content, False)
        iu = os.path.join(f, "user")
        ih = os.path.join(iu, I.MOD_SAVES)
        check(_r(os.path.join(iu, x, I.TITLE_ID, "00000001", "dchd_savedata", "savedata.dat")) == "main save",
              "first start: the save copied")
        check(_r(os.path.join(ih, u + "-SAVES", x, "store.json")) == "main store" and
              os.path.isfile(os.path.join(ih, u + "-SAVES", "owner.json")), "first start: the mod save copied")
        check(_r(os.path.join(ih, I.PROFILES_DIR, x, "numbers.json")) == "numbers", "first start: the numbering record copied")
        check(_r(os.path.join(ih, I.CHARACTERS_DIR, x, "character_rows.bin")) == "fallback rows",
              "first start: the rows of characters whose mod isn't known copied")
        check(os.path.join(ih, I.CHARACTERS_DIR, x) in I._profile_paths(iu, x), "Copy moves them aside too")
        check(not any(os.path.exists(os.path.join(ih, n)) for n in ("store.lock", "_backups")) and
              not os.path.exists(os.path.join(ih, u + "-SAVES", "debug")), "never the lock, backups or debug stores")
        shutil.rmtree(os.path.join(iu, x))   # (its game save folder removed by hand: the mod saves stay)
        _w(os.path.join(ih, u + "-SAVES", x, "store.json"), "instance store")
        I.prepare(data, 2, exe, content, False)
        check(os.path.isdir(os.path.join(iu, x)) and _r(os.path.join(ih, u + "-SAVES", x, "store.json")) == "instance store",
              "game save folder removed by hand: copied again, the instance's mod save kept (never removed)")
        I.prepare(data, 2, exe, content, False)
        check(_r(os.path.join(ih, u + "-SAVES", x, "store.json")) == "instance store", "a later start keeps the instance's mod save")
        owner = os.path.join(content, I.MOD_SAVES, u + "-SAVES", "owner.json")
        os.chmod(owner, 0o444)   # (a read-only one: each copy goes over the one before)
        r = I.copy_saves(data, 2, content, "20261206-0400")
        check(r["profiles"] == [x] and _r(os.path.join(ih, u + "-SAVES", x, "store.json")) == "main store",
              "Copy my saves: the instance's replaced by the player's")
        old = os.path.join(f, "old-saves", "20261206-0400")
        check(r["backup"] == old and _r(os.path.join(old, I.MOD_SAVES, u + "-SAVES", x, "store.json")) == "instance store"
              and os.path.isfile(os.path.join(old, x, I.TITLE_ID, "00000001", "dchd_savedata", "savedata.dat")),
              "its old saves and mod saves kept in old-saves/<stamp>")
        r = I.copy_saves(data, 2, content, "20261206-0400")   # (again in the same second)
        check(r["backup"] == old + "-2" and _r(os.path.join(old, I.MOD_SAVES, u + "-SAVES", x, "store.json")) ==
              "instance store", "a second copy in the same second: its own backup, the first one's kept")
        for p in (owner, os.path.join(ih, u + "-SAVES", "owner.json")):
            os.chmod(p, 0o644)
        r = I.copy_saves(data, 3, content, "s3")   # (an instance that never started: no folder at all)
        check(r["backup"] == "" and _r(os.path.join(data, "instances", "3", "user", I.MOD_SAVES, u + "-SAVES", x,
                                                    "store.json")) == "main store", "copy to an instance never started")
        y = "C0FFEEC0FFEEC0FF"   # (a second profile of the player's that instance 3 hasn't got)
        _w(os.path.join(content, y, I.TITLE_ID, "00000001", "dchd_savedata", "savedata.dat"), "second save")
        r = I.copy_saves(data, 3, content, "s3b")
        check(r["profiles"] == sorted([x, y]) and os.path.isdir(os.path.join(data, "instances", "3", "user", y)),
              "copy with a profile the instance hasn't got")
        _w(os.path.join(ih, u + "-SAVES", x, "store.json"), "instance store 2")
        real = I._copy_profile
        I._copy_profile = lambda *a: (_ for _ in ()).throw(OSError("disk full"))
        try:
            I.copy_saves(data, 2, content, "fail")
            check(False, "a failed copy raises")
        except OSError:
            check(_r(os.path.join(ih, u + "-SAVES", x, "store.json")) == "instance store 2",
                  "a failed copy puts the instance's own saves back")
        finally:
            I._copy_profile = real
        for bad in (1, 7):
            try:
                I.copy_saves(data, bad, content, "s")
                check(False, "copy to %d refused" % bad)
            except I.InstanceError:
                check(True, "copy to %d refused" % bad)
        # the game mod data: the instance's own copy, its mod saves kept in its own folder
        feat = os.path.join(data, "hodmods", "features")
        _w(os.path.join(feat, "behaviour", "stores.txt"), "format 1\nroot %s\ntools 0.8.1\n" % content)
        _w(os.path.join(feat, "behaviour", "mod", "main.lua"), "-- lua")
        pkgs = os.path.join(content, I.SHARED, I.TITLE_ID, "00000002")
        ua, ub = "a" * 32, "b" * 32   # (two benched characters; Play has rows for both)
        _w(os.path.join(feat, "roster.txt"), "roster 1\nroot content %s\nalias 12 u content:p/a.opd\t%s\n"
           "bench 17 t %s m\nbench 18 t %s m\nrows %s %s\nrows %s %s\n"
           % (pkgs, os.path.join(feat, "roster", "12", "a.opd"), ua, ub, ua, "11" * 290, ub, "22" * 290))
        env = I.features_env({"HOD_FEATURE_DATA": feat, "X": "1"}, 2, f, content)
        cp = os.path.join(f, I.FEATURES_DIR)
        check(env["HOD_FEATURE_DATA"] == cp and env["X"] == "1", "HOD_FEATURE_DATA: the instance's copy")
        check("root %s" % iu in _r(os.path.join(cp, "behaviour", "stores.txt")).splitlines(),
              "stores.txt's root: the instance's user folder (its --user_data_root)")
        check(_r(os.path.join(feat, "behaviour", "stores.txt")).splitlines()[1] == "root %s" % content, "Play's left as it was")
        ro = _r(os.path.join(cp, "roster.txt")).splitlines()
        check(ro[1] == "root content " + os.path.join(iu, I.SHARED, I.TITLE_ID, "00000002") and
              ro[2].endswith("\t" + os.path.join(cp, "roster", "12", "a.opd")) and ro[3:] == [
                  "bench 17 t %s m" % ua, "bench 18 t %s m" % ub],
              "roster.txt: its content root and files moved, Play's rows left out, other lines kept (%s)" % ro)
        # the instance's own benched rows (remap_saves' bench_out): the newest profile's; none for a character it
        # has no rows for, never Play's
        bench = {"OLD": {"mtime": 1, "rows": {ua: b"\x33" * 290, ub: b"\x33" * 290}},
                 "NEW": {"mtime": 2, "rows": {ua: b"\x44" * 290}}}
        check(I.roster_rows(f, bench) == os.path.join(cp, "roster.txt"), "roster_rows writes the copy")
        ro = _r(os.path.join(cp, "roster.txt")).splitlines()
        rows = [ln for ln in ro if ln.startswith("rows ")]
        check(rows == ["rows %s %s" % (ua, "44" * 290)], "rows: the instance's newest profile's only (%s)" % rows)
        check(ro[:5] == ["roster 1", "root content " + os.path.join(iu, I.SHARED, I.TITLE_ID, "00000002")] + ro[2:3]
              + ["bench 17 t %s m" % ua, "bench 18 t %s m" % ub], "the other lines kept")
        I.roster_rows(f, {})
        check(not [ln for ln in _r(os.path.join(cp, "roster.txt")).splitlines() if ln.startswith("rows ")],
              "no saves in the instance: no rows lines")
        check("rows %s" % ua in _r(os.path.join(feat, "roster.txt")), "Play's roster.txt left as it was")
        check(I.roster_rows(os.path.join(tmp, "nowhere"), bench) is None, "no roster this start: nothing written")
        check(os.path.isfile(os.path.join(cp, "behaviour", "mod", "main.lua")), "the mods' files copied")
        check(I.features_env({}, 2, f, content) == {}, "no game mod data: unchanged")
    finally:
        shutil.rmtree(tmp)


def test_level_rows():
    print("-- the instance's own level rows")
    tmp = tempfile.mkdtemp(prefix="hodinst_")
    try:
        content = os.path.join(tmp, "content")
        pkgs = os.path.join(content, I.SHARED, I.TITLE_ID, "00000002")
        built = os.path.join(tmp, "loader_data", "hodmods", "built", "0123456789abcdef")
        os.makedirs(built)
        f2, f3 = (os.path.join(tmp, "loader_data", "instances", str(k)) for k in (2, 3))
        os.makedirs(f2)
        os.makedirs(f3)
        table = os.path.join(built, "redirects.txt")
        play = "hodredirects 1\nroot game G:\\game\nroot content %s\ncontent:dlc07/data/x.dat\t%s\\x.dat\n" % (pkgs, built)
        open(table, "w", newline="\n").write(play)
        scratch = os.path.join(tmp, "scratch", "stage12_00_set.dat")
        _w(scratch, "own level")
        env = {"HOD_REDIRECTS": table}
        check(I.level_rows(f2) == [] and I.redirects_env(env, 2, f2, content)["HOD_REDIRECTS"].endswith("redirects-instance2.txt"),
              "no rows file: the table as before")
        before = open(os.path.join(built, "redirects-instance2.txt")).read()
        _w(os.path.join(f2, I.LEVEL_ROWS), "HoDMod_12/data/stage/stage12_00_set.dat\t%s\n" % scratch)
        out = I.redirects_env(env, 2, f2, content)
        got = open(out["HOD_REDIRECTS"]).read().splitlines()
        copy = os.path.join(built, "instance2-level", "HoDMod_12", "data", "stage", "stage12_00_set.dat")
        check(got[3] == "content:HoDMod_12/data/stage/stage12_00_set.dat\t" + copy, "the level's row follows the root lines")
        check(open(copy).read() == "own level", "its file copied into the table's folder")
        check(got[2].endswith(os.path.join("2", "user", I.SHARED, I.TITLE_ID, "00000002")) and
              got[4].startswith("content:dlc07/"), "root mapped, Play's own rows kept")
        check(open(table).read() == play, "Play's table untouched")
        check(open(scratch).read() == "own level", "the scratch file is left where it was")
        check(not os.path.exists(os.path.join(built, "instance3-level")) and
              "HoDMod_12" not in open(I.redirects_env(env, 3, f3, content)["HOD_REDIRECTS"]).read(),
              "another instance without rows gets nothing of it")
        check(before != "".join(open(out["HOD_REDIRECTS"]).read()), "with rows the table differs")
        # no Play table: a table of its own in the instance's folder
        own = I.redirects_env({}, 2, f2, content)["HOD_REDIRECTS"]
        check(own == os.path.join(f2, "redirects", "redirects-instance2.txt") and
              open(own).read().splitlines()[0] == "hodredirects 1" and
              any(ln.startswith("content:HoDMod_12/") for ln in open(own).read().splitlines()),
              "no Play table: the instance's own table with the level's rows")
        # bad rows
        for text, what in (("HoDMod_12/a.dat\tC:\\no\\such\n", "a missing file"),
                           ("a.dat\t%s\n" % scratch, "a key without a package folder"),
                           ("HoDMod_12/../a.dat\t%s\n" % scratch, "a key with .."),
                           ("HoDMod_12/a.dat\tscratch.dat\n", "a relative file"),
                           ("HoDMod_12/a.dat\t%s\nhodmod_12/A.dat\t%s\n" % (scratch, scratch), "a duplicate key")):
            _w(os.path.join(f3, I.LEVEL_ROWS), text)
            try:
                I.redirects_env(env, 3, f3, content)
                check(False, "refused: " + what)
            except OSError:
                check(True, "refused: " + what)
    finally:
        shutil.rmtree(tmp)


def test_kit_packages():
    print("-- a kit's own packages for one instance")
    tmp = tempfile.mkdtemp(prefix="hodinst_")
    try:
        game, content, data = os.path.join(tmp, "game"), os.path.join(tmp, "content"), os.path.join(tmp, "loader_data")
        pk = os.path.join(content, I.SHARED, I.TITLE_ID, "00000002")
        heads = os.path.join(content, I.SHARED, I.TITLE_ID, "Headers", "00000002")
        os.makedirs(game)
        os.makedirs(heads)
        exe = os.path.join(game, "OpenHoD.exe")
        open(exe, "wb").close()
        open(os.path.join(game, "OpenHoD.toml"), "w").write('netplay_name = "Me"\n')
        extra = os.path.join(tmp, "kit", "PkgF")
        for d in (os.path.join(pk, "PkgJ"), os.path.join(pk, "PkgM"), extra):
            os.makedirs(os.path.join(d, "000info"))
            open(os.path.join(d, "000info", "x.dat"), "w").write(os.path.basename(d))
        for x in ("PkgJ", "PkgM"):
            open(os.path.join(heads, x + ".header"), "w").close()
        open(extra + ".header", "w").write("F's")
        same = os.path.join(tmp, "kit", "PkgM")   # (the kit's other build of an installed package: the same name)
        shutil.copytree(extra, same)
        open(same + ".header", "w").write("kit M's")
        bare = os.path.join(tmp, "kit", "PkgBare")
        os.makedirs(bare)
        shutil.copytree(extra, os.path.join(tmp, "kit2", "PkgF"))
        open(os.path.join(tmp, "kit2", "PkgF.header"), "w").close()
        seen = lambda: sorted(os.listdir(os.path.join(data, "instances", "2", "user", I.SHARED, I.TITLE_ID, "00000002")))   # noqa: E731
        f = I.prepare(data, 2, exe, content, False)
        check(seen() == ["PkgJ", "PkgM"] and not os.path.exists(os.path.join(f, "content")), "no packages.txt: the player's")
        rows = os.path.join(f, "packages.txt")
        open(rows, "w").write("- pkgj\n+ %s\n" % extra)
        I.prepare(data, 2, exe, content, False)
        own = os.path.join(f, "user", I.SHARED, I.TITLE_ID)
        check(seen() == ["PkgF", "PkgM"], "one left out, one added: %s" % seen())
        check(open(os.path.join(own, "00000002", "PkgF", "000info", "x.dat")).read() == "PkgF", "the added one's files")
        own_heads = os.path.join(own, "Headers", "00000002")
        check(sorted(os.listdir(own_heads)) == ["PkgF.header", "PkgM.header"], "a header for each, none of the one left out")
        check(open(os.path.join(own_heads, "PkgF.header")).read() == "F's", "the added one's own header")
        stray = os.path.join(own, "00000002", "PkgM", "stray")
        open(stray, "w").close()
        I.prepare(data, 2, exe, content, False)
        check(seen() == ["PkgF", "PkgM"] and not os.path.exists(stray), "a second start: the same, made again")
        if os.name == "nt":
            with open(os.path.join(own, "00000002", "PkgF", "000info", "x.dat")):
                try:
                    I.prepare(data, 2, exe, content, False)
                    check(False, "a file of it in use: refused")
                except I.InstanceError:
                    check(seen() == ["PkgF", "PkgM"] and len(os.listdir(own_heads)) == 2, "a file of it in use: refused, nothing deleted")
        open(rows, "w", encoding="utf-8-sig").write("- PkgM\n+ %s\n" % same)
        I.prepare(data, 2, exe, content, False)
        check(seen() == ["PkgJ", "PkgM"] and
              open(os.path.join(own, "00000002", "PkgM", "000info", "x.dat")).read() == "PkgF" and
              open(os.path.join(own_heads, "PkgM.header")).read() == "kit M's" and
              os.path.getsize(os.path.join(heads, "PkgM.header")) == 0, "one changed for another build of the same name, with its header")
        I.prepare(data, 3, exe, content, False)
        check(sorted(os.listdir(pk)) == ["PkgJ", "PkgM"] and
              os.path.realpath(os.path.join(data, "instances", "3", "user", I.SHARED)) ==
              os.path.realpath(os.path.join(content, I.SHARED)), "the player's folder and instance 3: unchanged")
        for bad in ("- nothere", "+ " + same, "+ " + bare, "+ %s\n+ %s" % (extra, os.path.join(tmp, "kit2", "PkgF")),
                    "+ relative", "- a/b", "- ..", "PkgJ"):
            open(rows, "w").write(bad + "\n")
            try:
                I.prepare(data, 2, exe, content, False)
                check(False, "%r: refused" % bad)
            except I.InstanceError:
                check(True, "%r: refused" % bad.split(os.sep)[-1])
        os.remove(rows)
        I.prepare(data, 2, exe, content, False)
        check(seen() == ["PkgJ", "PkgM"] and not os.path.exists(os.path.join(f, "content")),
              "packages.txt gone: the player's again, the own set removed")
        check(open(os.path.join(pk, "PkgM", "000info", "x.dat")).read() == "PkgM", "the player's files are whole")
    finally:
        shutil.rmtree(tmp)


def test_own_stage_fp():
    print("-- a kit's own packages: their stage files' fingerprints (stage_fp.txt)")
    from hodlib import chapterpack, stagefp
    from modloader import modloader as ml
    tmp = tempfile.mkdtemp(prefix="hodinst_")
    try:
        game, content, data = os.path.join(tmp, "game"), os.path.join(tmp, "content"), os.path.join(tmp, "loader_data")
        pk = os.path.join(content, I.SHARED, I.TITLE_ID, "00000002")
        heads = os.path.join(content, I.SHARED, I.TITLE_ID, "Headers", "00000002")
        os.makedirs(game)
        os.makedirs(heads)
        exe = os.path.join(game, "OpenHoD.exe")
        open(exe, "wb").close()
        open(os.path.join(game, "OpenHoD.toml"), "w").write('netplay_name = "Me"\n')
        ids = {80: "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee", 81: "bbbbbbbb-bbbb-4ccc-8ddd-eeeeeeeeeeee"}

        def package(root, num, byte):
            d = os.path.join(root, "%s%02d" % (chapterpack.MOD_PREFIX, num))
            os.makedirs(os.path.join(d, "000info"))
            os.makedirs(os.path.join(d, "data", "stage"))
            open(os.path.join(d, "000info", "package%02d.dat" % num), "wb").close()
            open(os.path.join(d, "data", "stage", "x.bin"), "wb").write(b"level" + byte)
            open(os.path.join(d, "mod.json"), "w").write('{"uuid": "%s", "title": "L%d"}' % (ids[num], num))
            return d
        for num in ids:
            open(os.path.join(heads, os.path.basename(package(pk, num, b"0")) + ".header"), "w").close()
        changed = package(os.path.join(tmp, "kit"), 81, b"1")
        open(changed + ".header", "w").close()
        listed = lambda root: ml.packages({"content_root": root})   # noqa: E731
        play = stagefp.fork_text(stagefp.from_packages(listed(content)))
        feat = os.path.join(tmp, "feat")
        _w(os.path.join(feat, "kinds", "stage_fp.txt"), play)
        _w(os.path.join(feat, "kinds", "other.txt"), "x\n")
        check(play.count("\n") == 3, "Play's list has both levels")

        def start(rows, var=feat):
            f = os.path.join(data, "instances", "2")
            os.makedirs(f, exist_ok=True)
            at = os.path.join(f, "packages.txt")
            if rows:
                open(at, "w").write(rows)
            elif os.path.isfile(at):
                os.remove(at)
            f = I.prepare(data, 2, exe, content, False)
            env = I.features_env({"HOD_FEATURE_DATA": var} if var else {}, 2, f, content)
            I.own_stage_fp(env, f, listed, stagefp)
            mine = os.path.join(f, "features", "kinds", "stage_fp.txt")
            return open(mine, encoding="utf-8", newline="").read() if os.path.isfile(mine) else None
        name = os.path.basename(changed)
        check(start("") == play, "no packages.txt: Play's list")
        own = start("- %s\n+ %s\n" % (name, changed))
        a, b = play.splitlines(), (own or "").splitlines()
        check(len(b) == 3 and a[:2] == b[:2] and a[2] != b[2] and a[2].split()[0] == b[2].split()[0] and own.endswith("\n"),
              "one byte changed in one level: that level's line alone differs: %r" % b)
        check((start("- %s\n" % name) or "").splitlines() == a[:2], "a level left out: its line is gone")
        check(start("- %s\n- %s80\n" % (name, chapterpack.MOD_PREFIX)) is None, "no level left: no list")
        check(open(os.path.join(feat, "kinds", "stage_fp.txt"), encoding="utf-8", newline="").read() == play, "Play's own list is unchanged")
        shutil.rmtree(os.path.join(feat, "kinds"))
        start("- %s\n+ %s\n" % (name, changed))
        check(not os.path.exists(os.path.join(data, "instances", "2", "features", "kinds")), "no kinds folder in Play's data: none made")
        env = {"HOD_FEATURE_DATA": feat}
        os.makedirs(os.path.join(feat, "kinds"))
        I.own_stage_fp(env, os.path.join(data, "instances", "2"), listed, stagefp)
        I.own_stage_fp({}, os.path.join(data, "instances", "2"), listed, stagefp)
        check(os.listdir(os.path.join(feat, "kinds")) == [], "never written into Play's own folder")
    finally:
        shutil.rmtree(tmp)


def test_own_mod_match():
    print("-- a kit's own list of game mods for one instance (mod_match.txt)")
    tmp = tempfile.mkdtemp(prefix="hodinst_")
    try:
        a, b = ("11111111-1111-4111-8111-1111111111%02d %016x\tMod %d\t1\t" % (n, n, n) for n in (1, 2))
        other = b.replace("%016x" % 2, "%016x" % 9)
        folder = os.path.join(tmp, "2")
        feat = os.path.join(folder, I.FEATURES_DIR)
        at, env = os.path.join(feat, "kinds", "mod_match.txt"), {"HOD_FEATURE_DATA": feat}

        def run(changes, env=env):
            _w(at, "modmatch 1\n%s\n%s\n" % (a, b))
            if changes is not None:
                _w(os.path.join(folder, I.MOD_MATCH), changes)
            try:
                I.own_mod_match(env, folder)
            except I.InstanceError:
                return "refused"
            return open(at, encoding="utf-8", newline="").read() if os.path.isfile(at) else None
        check(run(None) == "modmatch 1\n%s\n%s\n" % (a, b), "no changes: Play's list")
        check(run("- %s\n" % a.split()[0].upper()) == "modmatch 1\n%s\n" % b, "one mod left out")
        check(run("+ %s\n" % other) == "modmatch 1\n%s\n%s\n" % (a, other), "one with other settings")
        check(run("- %s\n- %s\n" % (a.split()[0], b.split()[0])) is None, "none left: no list")
        check(run("- 11111111-1111-4111-8111-111111111109\n") == "refused" and run("+ rubbish\n") == "refused" and run("x\n") == "refused", "a wrong line is refused")
        play = os.path.join(tmp, "play")
        _w(os.path.join(play, "kinds", "mod_match.txt"), "modmatch 1\n%s\n" % a)
        check(run("- %s\n" % a.split()[0], {"HOD_FEATURE_DATA": play}) == "refused" and
              open(os.path.join(play, "kinds", "mod_match.txt"), encoding="utf-8", newline="").read() == "modmatch 1\n%s\n" % a, "never Play's own list")
    finally:
        shutil.rmtree(tmp)


def test_kit_scripts():
    print("-- a kit's own script mods for one instance")
    tmp = tempfile.mkdtemp(prefix="hodinst_")
    was = os.environ.pop(I.TEST_SCRIPTS_VAR, None)
    try:
        env = {"HOD_FEATURE_DATA": tmp, "HOD_BEHAVIOUR": "a,b,c", "X": "1"}
        check(I.test_scripts_env(env, 2) is env, "not asked for: unchanged")
        os.environ[I.TEST_SCRIPTS_VAR] = "2=c, a"
        check(I.test_scripts_env(env, 2) == dict(env, HOD_BEHAVIOUR="c,a"), "instance 2: its own mods in its own order")
        check(I.test_scripts_env(env, 3) is env and env["HOD_BEHAVIOUR"] == "a,b,c", "instance 3 and Play's: unchanged")
        os.environ[I.TEST_SCRIPTS_VAR] = "2=c,d"
        try:
            I.test_scripts_env(env, 2)
            check(False, "a mod that isn't on: refused")
        except I.InstanceError as e:
            check(" d" in str(e), "a mod that isn't on: refused (%s)" % e)
    finally:
        os.environ.pop(I.TEST_SCRIPTS_VAR, None)
        if was is not None:
            os.environ[I.TEST_SCRIPTS_VAR] = was
        shutil.rmtree(tmp)


def _stand_in(base, name="Me"):
    """A stand-in game, its content folder (a DLC package, one profile with a save and its mod saves) and a loader_data."""
    game, content, data = os.path.join(base, "game"), os.path.join(base, "content"), os.path.join(base, "loader_data")
    exe = os.path.join(game, "OpenHoD.exe")
    _w(exe, "MZ")
    _w(os.path.join(game, "OpenHoD.toml"), 'netplay_enabled = true\nnetplay_name = "%s"\n' % name)
    _w(os.path.join(content, I.SHARED, I.TITLE_ID, "00000002", "mychapter", "a.bin"), "dlc")
    _w(os.path.join(content, X, SAVE), "main save")
    _w(os.path.join(content, X, I.TITLE_ID, "00000001", "a_first", "x.dat"), "main first")
    _w(os.path.join(content, I.MOD_SAVES, "_chapters", X, "chapters.json"), "main chapters")
    _w(os.path.join(content, I.MOD_SAVES, U + "-SAVES", X, "store.json"), "main store")
    return exe, content, data


X, U = "B13EBABEBABEBABE", "0123456789abcdef0123456789abcdef"
SAVE = os.path.join(I.TITLE_ID, "00000001", "dchd_savedata", "savedata.dat")


def _files(d):
    """{path in d: text} (a junction is not entered)."""
    out = {}
    for r, ds, fs in os.walk(d):
        ds[:] = [n for n in ds if not I._is_junction(os.path.join(r, n))]
        out.update({os.path.relpath(os.path.join(r, f), d).replace("\\", "/"): _r(os.path.join(r, f)) for f in fs})
    return out


def _clean(tmp):
    """Takes tmp away; its junctions are unlinked first, never followed."""
    for r, ds, _ in os.walk(tmp):
        for n in list(ds):
            if I._is_junction(os.path.join(r, n)):
                os.rmdir(os.path.join(r, n))
                ds.remove(n)
    shutil.rmtree(tmp)


def _failed(fn, *a):
    try:
        fn(*a)
    except (OSError, I.InstanceError) as e:
        return str(e) or type(e).__name__
    return None


def test_link():
    print("-- the DLC link: folders with odd names, and another game")
    tmp = tempfile.mkdtemp(prefix="hodinst_")
    try:
        for name in ("R&D ^a %TEMP%", "50% (x) a,b;c=d", "M\u00fcller \u65e5\u672c"):
            exe, content, data = _stand_in(os.path.join(tmp, name))
            link = os.path.join(data, "instances", "2", "user", I.SHARED)
            for again in ("", ", again"):
                why = _failed(I.prepare, data, 2, exe, content, False)
                check(why is None and I._is_junction(link) and os.path.isfile(os.path.join(link, I.TITLE_ID, "00000002", "mychapter", "a.bin")),
                      "in a folder named %s: the link shows the DLC%s (%s)" % (ascii(name), again, ascii(why)))
        exe, content, data = _stand_in(os.path.join(tmp, "games"))
        link = os.path.join(data, "instances", "2", "user", I.SHARED)
        I.prepare(data, 2, exe, content, False)
        other = os.path.join(tmp, "games", "content2")   # (another game chosen in Settings: no DLC folder yet)
        _w(os.path.join(other, X, SAVE), "other save")
        I.prepare(data, 2, exe, other, False)
        check(not os.path.lexists(link), "a game without a DLC folder: the link to the other game's goes")
        check(os.path.isfile(os.path.join(content, I.SHARED, I.TITLE_ID, "00000002", "mychapter", "a.bin")), "that game's DLC stays")
        I.prepare(data, 2, exe, other, False)
        I.prepare(data, 2, exe, content, False)
        check(os.path.isfile(os.path.join(link, I.TITLE_ID, "00000002", "mychapter", "a.bin")), "the first game again: the link is back")
    finally:
        _clean(tmp)


def test_held_saves():
    print("-- Copy my saves while another program holds a file of the instance's")
    tmp = tempfile.mkdtemp(prefix="hodinst_")
    try:
        exe, content, data = _stand_in(tmp)
        user = os.path.join(I.prepare(data, 2, exe, content, False), "user")
        own = {p: "instance " + p for p in _files(user)}
        check(len(own) == 4, "(the instance has its save, a second save folder, a mod save and the chapters' records: %s)" % sorted(own))
        for p, t in own.items():
            _w(os.path.join(user, *p.split("/")), t)
        for k, p in enumerate(sorted(own)):   # (the first one moved, and ones after others were moved already)
            with open(os.path.join(user, *p.split("/")), "rb"):
                why = _failed(I.copy_saves, data, 2, content, "held%d" % k)
            check(why is not None, "%s held: it fails" % p)
            now = _files(user)
            check(now == own, "  every file of the instance's is as it was (%s)" % sorted(q for q in set(now) | set(own) if now.get(q) != own.get(q)))
            left = _files(os.path.join(data, "instances", "2", "old-saves"))
            check(not left, "  and no part of them is in old-saves (%s)" % sorted(left))
        r = I.copy_saves(data, 2, content, "free")
        check(r["profiles"] == [X] and _files(user) == {p: _r(os.path.join(content, *p.split("/"))) for p in own}, "nothing held: the player's saves are there")
        check(_files(r["backup"]) == own, "and the instance's own in old-saves")
    finally:
        _clean(tmp)


def test_chapter_records():
    print("-- the records of chapters 33-99 (_chapters)")
    tmp = tempfile.mkdtemp(prefix="hodinst_")
    try:
        exe, content, data = _stand_in(tmp)
        p = os.path.join(I.MOD_SAVES, "_chapters", X, "chapters.json")
        mine = os.path.join(I.prepare(data, 2, exe, content, False), "user", p)
        check(os.path.isfile(mine) and _r(mine) == "main chapters", "first start: copied with the save")
        _w(mine, "instance chapters")
        I.prepare(data, 2, exe, content, False)
        check(_r(mine) == "instance chapters", "a later start keeps the instance's own")
        r = I.copy_saves(data, 2, content, "s")
        check(_r(mine) == "main chapters", "Copy my saves: the player's")
        old = os.path.join(r["backup"], p)
        check(os.path.isfile(old) and _r(old) == "instance chapters", "and the instance's old ones are in old-saves")
    finally:
        _clean(tmp)


def test_toml_forms():
    print("-- the game's settings file: names in single quotes, a file that begins with a BOM")
    for line, want in (("netplay_name = 'Bob'", "Bob 2"), ("netplay_name = 'A \"B\"'  # me", 'A "B" 2'), ("netplay_name = 'a # b'", "a # b 2"),
                       ('netplay_name = "Bob"  # me', "Bob 2"), ("netplay_name = ''", "Player 2")):
        got = tomllib.loads(I.instance_toml(line + "\n", 2, "C:\\f", False)).get("netplay_name")
        check(got == want, "%s: %s (%s)" % (line, want, got))
    tmp = tempfile.mkdtemp(prefix="hodinst_")
    try:
        exe, content, data = _stand_in(tmp)
        main = os.path.join(os.path.dirname(exe), "OpenHoD.toml")
        for what, body in (("with a BOM", b"\xef\xbb\xbfnetplay_enabled = true\nnetplay_name = 'Bob'\n"), ("without", b"netplay_enabled = true\n")):
            with open(main, "wb") as f:
                f.write(body)
            check(I.online_note(exe) == "", "online on in a file %s: no \"online play off\" (%s)" % (what, I.online_note(exe)))
        with open(main, "wb") as f:
            f.write(b"\xef\xbb\xbfnetplay_name = 'Bob'\nnetplay_enabled = false\n")
        check("online play off" in I.online_note(exe), "online off in one with a BOM: it says so")
        with open(os.path.join(I.prepare(data, 2, exe, content, False), "OpenHoD.toml"), "rb") as f:
            t = tomllib.loads(f.read().decode("utf-8"))
        check(t["netplay_name"] == "Bob 2" and t["netplay_enabled"] is True, "and the instance's own file is made from it (%s)" % t)
    finally:
        _clean(tmp)


def main():
    test_settings()
    test_kit_scripts()
    test_kit_packages()
    test_own_stage_fp()
    test_own_mod_match()
    test_devices()
    test_toml()
    test_prepare()
    test_start()
    test_redirects()
    test_level_rows()
    test_own_saves()
    test_link()
    test_held_saves()
    test_chapter_records()
    test_toml_forms()
    print("failures:", len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
