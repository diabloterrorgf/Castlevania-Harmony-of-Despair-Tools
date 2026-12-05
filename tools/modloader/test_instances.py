"""Offline checks for instances.py (Play's Start Instance 2-6): the settings, the output device list (a stand-in
registry and this PC's own), an instance's settings file and folder (in a temp folder: a stand-in game folder and
content folder), its variables and command line, and Play's extras. Nothing is started.
  .venv/Scripts/python.exe -I tools/modloader/test_instances.py"""
import os
import shutil
import sys
import tempfile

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

    def __init__(self, devices):
        self.root = FakeKey({"keys": devices})

    def OpenKey(self, parent, name, *a):
        if parent is self.HKEY_LOCAL_MACHINE:
            return self.root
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
    real = I.audio_devices()
    print("     this PC: %s" % ", ".join(x["name"] for x in real))
    check(all(I.ID_RE.match(x["id"]) for x in real), "this PC's list reads (%d device(s)), every id well formed" % len(real))


def test_toml():
    print("-- an instance's settings file")
    main = ('# my settings\nnetplay_enabled = false\nnetplay_name = "Shanoa Fan Club X"\nfullscreen = true\n'
            'netplay_server = "87.106.10.23"\n[Graphics]\nvsync = true\n')
    t = I.instance_toml(main, 2, r"C:\L\instances\2", True)
    v = I.toml_values(t)
    check(v["netplay_enabled"] == "true" and v["fullscreen"] == "false", "online on, windowed (the lines replaced)")
    check(v["netplay_name"] == '"Shanoa Fan Cl 2"', "name: the player's, cut to fit \" 2\" in 15 (%s)" % v["netplay_name"])
    check(v["netplay_port"] == str(I.LOBBY_BASE + 2) and v["input_backend"] == '"xinput"', "own lobby port; xinput for own pads")
    check(v["log_file"] == '"C:\\\\L\\\\instances\\\\2\\\\harmonyrecomp.log"', "its own log file, escaped (%s)" % v["log_file"])
    check(v["netplay_server"] == '"87.106.10.23"' and "vsync = true" in t and "# my settings" in t, "the rest kept as it is")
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
        exe = os.path.join(game, "harmonyrecomp.exe")
        open(exe, "wb").close()
        try:
            I.prepare(data, 2, exe, content, False)
            check(False, "no settings file: refused")
        except I.InstanceError as e:
            check("settings file" in str(e), "no settings file: refused (%s)" % e)
        open(os.path.join(game, "harmonyrecomp.toml"), "w").write('netplay_name = "Me"\n')
        os.makedirs(os.path.join(content, I.SHARED, I.TITLE_ID, "00000002", "mychapter"))
        save = os.path.join(content, "B13EBABEBABEBABE", I.TITLE_ID, "00000001", "dchd_savedata")
        os.makedirs(save)
        open(os.path.join(save, "savedata.dat"), "wb").write(b"main save")
        os.makedirs(os.path.join(content, "cache", "shaders"))
        f = I.prepare(data, 3, exe, content, True)
        check(f == os.path.join(data, "instances", "3"), "the folder: loader_data/instances/3")
        v = I.toml_values(open(os.path.join(f, "harmonyrecomp.toml")).read())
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
        v = I.toml_values(open(os.path.join(f, "harmonyrecomp.toml")).read())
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
        exe = os.path.join(tmp, "harmonyrecomp.exe")
        open(os.path.join(tmp, "harmonyrecomp.toml"), "w").write("netplay_enabled = false\n")
        e, a = I.play_extras(sets, exe)
        check(e == {"HOD_AUDIO_DEVICE": DEV_A, "HOD_PAD": "1"} and a == ["--input_backend=xinput"], "Play: device, pad 1, xinput")
        open(os.path.join(tmp, "harmonyrecomp.toml"), "w").write('input_backend = "sdl"\nnetplay_enabled = true\n')
        e, a = I.play_extras(sets, exe)
        check(a == [], "Play: the player's own input_backend line wins (no option that it would beat)")
        e, a = I.play_extras({"devices": {}, "own_pads": False}, exe)
        check(e == {} and a == [], "Play with nothing set: unchanged")
        check(I.online_note(exe) == "", "online on: no note")
        open(os.path.join(tmp, "harmonyrecomp.toml"), "w").write("netplay_enabled = false\n")
        check("online play off" in I.online_note(exe), "online off: a note")
    finally:
        shutil.rmtree(tmp)


def main():
    test_settings()
    test_devices()
    test_toml()
    test_prepare()
    test_start()
    print("failures:", len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
