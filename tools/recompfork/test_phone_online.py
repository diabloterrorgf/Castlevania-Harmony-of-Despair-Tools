"""Online play with mods between the phone and a PC, the Mod Loader's part, on this PC (docs/research/F7_ONLINE.md section 5.2): the same
mods and chapters go into a made-up app folder through the app's own archive (told that it is on Android) and into a made-up PC
install through the PC's code, under other numbers and in another order. What both starts write for the comparison in a room
(kinds/mod_match.txt, kinds/stage_fp.txt) has to be the same. Then the app's Online page: its choice, "match the host" and what it can't.

  py -3 -u -I tools/recompfork/test_phone_online.py [--game GAME-DATA] [--dlc FOLDER] [--build FOLDER] [--lib FOLDER]

--build: an OpenHoD install for Windows. The rest as in test_phone_enemies.py. Everything is copied to %TEMP%. Windows only. About two minutes."""
import argparse
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
import _winapi

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path[:0] = [HERE, TOOLS, os.path.join(TOOLS, "modloader")]
import phone_tools   # noqa: E402
import test_phone_characters as TC   # noqa: E402  (its app process says it is on Android)
import test_phone_enemies as TE   # noqa: E402
from hodlib import modmatch, toolcaps   # noqa: E402

T = TC.T
check = T.check
RULES = "5a1d7c3e-2b4f-4c6a-9e8d-1f2a3b4c5d6e"
KEY = "ABCDEFGHIJKLMNOPQRSTUVWXY2"
# The PC's side: its own Mod Loader code on an install of its own. argv: tools, install, content, game data, JSON of what goes in.
PC = r"""
import json, os, sys, time
tools, home, content, game, todo = sys.argv[1:]
todo = json.loads(todo)
os.environ["HOD_LOADER_DATA"] = os.path.join(home, "loader_data")
sys.path[:0] = [tools]
from modloader import modloader as ml
from hodlib import chapterpack, forkids
ml.game_running = lambda *a, **k: False
with open(os.environ["HOD_PATHS_JSON"], encoding="utf-8") as f:
    ml._store("config.json", {k: v for k, v in json.load(f).items() if k != "game_data"})
cfg = ml.config()
for path in todo["mods"]:
    with open(path, "rb") as f:
        ml.HODMODS.add(f.read(), os.path.basename(path))
ml.HODMODS.apply(cfg, {m["id"]: {"enabled": m["id"] in todo["on"], "options": dict(m.get("chosen") or {}, **todo["options"].get(m["id"], {}))}
                       for m in ml.HODMODS.list(cfg) if not m.get("builtin") or m["id"] in todo["on"]}, None, running=False)
def packages():
    for _ in range(120):
        bad = []
        ml.hodmod_packages_sync(cfg, bad)
        if not bad:
            return
        if any(b not in ml._PKG_BUILDING for b in bad):
            break
        time.sleep(1)
    raise SystemExit("packages: %s" % bad)
packages()   # (first: a chapter takes the mods' enemies from what this makes)
for path, package, chapter in todo["chapters"]:
    forkids.write_folder(chapterpack.install(path, content, os.path.join(os.path.dirname(content), "Headers", "00000002"), package, chapter,
                                             game_data=os.path.join(game, "data"))["folder"])
packages()
env = ml.start_setup(cfg)["env"]
print("KINDS " + os.path.join(env["HOD_FEATURE_DATA"], "kinds"))
"""


def kinds(folder):
    out = {}
    for n in ("mod_match.txt", "stage_fp.txt"):
        try:
            with open(os.path.join(folder, n), "rb") as f:
                out[n] = f.read()
        except FileNotFoundError:
            out[n] = b""
    return out


def data_mods(tmp):
    """A mod with items and a setting, which everybody in a room needs: the example's shoes under another name."""
    with zipfile.ZipFile(os.path.join(T.ROOT, "examples", "silly_soma_item", "example-prismatic-plodders.hodmod")) as z:
        files = {n: z.read(n) for n in z.namelist()}
    m = json.loads(files.pop("hodmod.json").decode("utf-8"))
    new = {x["uuid"]: "5a1d7c3e-2b4f-4c6a-9e8d-0000000000%02d" % i for i, x in enumerate(m["items"]) if x.get("uuid")}
    text = json.dumps(m)
    for old, now in new.items():
        text = text.replace(old, now)
    m = dict(json.loads(text), uuid=RULES, id="hard-rules", version=3, title="H\u00e4rtere Regeln", options=[
        {"id": "speed", "label": "Speed", "default": "slow", "choices": [{"value": "slow", "label": "Slow"}, {"value": "fast", "label": "Fast"}]}])
    return T.hodmod(os.path.join(tmp, "rules.hodmod"), m, files)


def main(run=None):
    """run: another suite's steps on the same app folder (test_phone_room.py)."""
    top = T.main_checkout()
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--game", default=os.path.join(top, "game", "game-data"))
    p.add_argument("--dlc", default=os.path.join(top, "recomps", "gamefiles", "user"))
    p.add_argument("--build", default=os.path.join(top, "recomps", "hodfork", "game_sdk0150"))
    p.add_argument("--lib", default=os.path.join(top, "recomps", "hodfork", "sdk-train13", "android-arm64", "lib"))
    a = p.parse_args()
    stamp, program = os.path.join(a.build, "openhod.json"), os.path.join(a.build, "harmonyrecomp.exe")
    if not (os.path.isfile(os.path.join(a.game, "default.xex")) and os.path.isfile(stamp) and os.path.isfile(program) and
            os.path.isfile(os.path.join(a.lib, "librexkernel.so"))):
        print("skip: the game's files or an OpenHoD build are not in this checkout")
        return 0
    with open(stamp, encoding="utf-8") as f:
        features = set(json.load(f)["features"])
    toolcaps.has_feature = lambda name, exe=None: name in features   # (the authors' game)
    toolcaps.is_openhod = lambda: True
    with tempfile.TemporaryDirectory(prefix="phoneon_") as tmp:
        made = TE.author(tmp, falls=False)   # (the PC's game here is a build from before shots could fall)
        made["rules"] = data_mods(tmp)
        phone_tools.make(os.path.join(tmp, "tools.zip"))
        home = os.path.join(tmp, "v1")
        with zipfile.ZipFile(os.path.join(tmp, "tools.zip")) as z:
            z.extractall(home)
        lib = os.path.join(tmp, "lib_app")
        os.makedirs(lib)
        for path in glob.glob(os.path.join(glob.escape(a.lib), "librex*.so")):
            shutil.copy2(path, lib)
        with open(os.path.join(home, "app.json"), "w", encoding="utf-8") as f:
            json.dump({"lib": lib}, f)
        app = os.path.join(tmp, "app")
        T.BIG = ()
        T.app_folder(app, a.game, None, stamp)
        TC.add_dlc(app, a.dlc, 4)
        phone = T.Phone(app, home, python=("-I",))
        try:
            (run or steps)(tmp, app, phone, made, a.build)
        finally:
            phone.close()
        if T.FAILS:
            with open(phone.log, encoding="utf-8") as f:
                print(f.read()[-5000:])
    print("\n%s" % ("%d FAILED: %s" % (len(T.FAILS), T.FAILS) if T.FAILS else "all passed"))
    return 1 if T.FAILS else 0


def pc_home(tmp, app, build, name):
    """A PC's install with the phone's game data and DLC -> (its folder, its content folder, its paths file). home/assets is a
    junction: os.rmdir it when done."""
    home = os.path.join(tmp, name)
    content = os.path.join(home, "user", T.DLC, "00000002")
    os.makedirs(home)
    for n in os.listdir(build):
        if n.endswith((".exe", ".dll", ".json")):
            shutil.copy2(os.path.join(build, n), home)
    _winapi.CreateJunction(os.path.join(app, "assets"), os.path.join(home, "assets"))   # (the player's game data is the same)
    paths = os.path.join(home, "paths.json")
    with open(paths, "w", encoding="utf-8") as f:
        json.dump({"exe": os.path.join(home, "harmonyrecomp.exe"), "content_root": os.path.join(home, "user"), "game_data": os.path.join(home, "assets")}, f)
    shutil.copytree(os.path.join(app, "OpenHoD", T.DLC), os.path.dirname(content),
                    ignore=lambda d, names: [n for n in names if n.startswith("HoD")])   # (the DLC alone)
    return home, content, paths


def on_pc(tmp, app, build, name, **todo):
    """The PC's start with these mods and chapters -> its two lists."""
    home, content, paths = pc_home(tmp, app, build, name)
    r = subprocess.run([sys.executable, "-I", "-c", PC, TOOLS, home, content, os.path.join(app, "assets"), json.dumps(dict({"options": {}}, **todo))],
                       capture_output=True, encoding="utf-8", errors="replace", env=dict(os.environ, HOD_PATHS_JSON=paths, PYTHONIOENCODING="utf-8"))
    os.rmdir(os.path.join(home, "assets"))
    where = next((ln[6:] for ln in r.stdout.splitlines() if ln.startswith("KINDS ")), None)
    if not where:
        print((r.stdout + r.stderr)[-3000:])
    return kinds(where) if where else {}


def steps(tmp, app, phone, made, build):
    data = os.path.join(app, "modloader")

    def prepare():
        r = phone("prepare")
        check(r["ok"], "the phone prepares its start")
        with open(os.path.join(data, "start.json"), encoding="utf-8") as f:
            return kinds(os.path.join(json.load(f)["env"]["HOD_FEATURE_DATA"], "kinds"))

    def mods_of(text):
        return modmatch.read_text(text.decode("utf-8")) or {}

    files = []
    for path in (made["rules"], made["spitters"], TE.EXAMPLE, made["level"], made["own"]):
        copy = os.path.join(tmp, "sent %d" % len(files))
        shutil.copy(path, copy)
        files.append({"path": copy, "name": os.path.basename(path)})
    r = phone("add_many", json.dumps({"files": files}))
    check(r["ok"] and r["text"].startswith("5 of 5"), "three mods and two chapters are added")
    phone.turn(hard_rules=True, spitters=True, example_mod_enemies=True)
    here = prepare()
    on = ["hard-rules", "spitters", "example-mod-enemies"]
    mods = [TE.EXAMPLE, made["spitters"], made["rules"]]
    there = on_pc(tmp, app, build, "pc", mods=mods, on=on, chapters=[[made["own"], 41, 57], [made["level"], 23, 44]])
    check(RULES in mods_of(here["mod_match.txt"]) and here["mod_match.txt"] == there.get("mod_match.txt"),
          "the same game mods have the same fingerprints on both: %s" % [m["title"] for m in mods_of(here["mod_match.txt"]).values()])
    n = here["stage_fp.txt"].count(b"\n") - 1
    check(n == 2 and here["stage_fp.txt"] == there.get("stage_fp.txt"), "and so do the chapters, those with script enemies, under other numbers (%d)" % n)
    if here != there:
        print("phone", here, "\npc   ", there)

    # ---- the page
    r = phone("online")
    check(r["ok"] and set(r["must"]) == {m["title"] for m in mods_of(here["mod_match.txt"]).values()} and r["port"] == 47661 and r["name"] == "", "the page names what everybody needs: %s" % r.get("must"))
    ask = {"mode": "ip-join", "join": " 192.168.1.5:47661#%s\n" % KEY.lower(), "name": "Tel", "port": ""}
    r = phone("online_start", json.dumps(ask))
    check(r["ok"] and r["args"] == ["--hod.online=ip-join", "--hod.join=192.168.1.5:47661#" + KEY, "--hod.port=47661", "--hod.upnp=false", "--hod.name=Tel"], "joining: %s" % r.get("args"))
    r = phone("online_start", json.dumps({"mode": "ip-host", "name": "Tel", "port": "47700"}))
    check(r["ok"] and r["args"] == ["--hod.online=ip-host", "--hod.port=47700", "--hod.upnp=true", "--hod.name=Tel"], "opening a room asks the router: %s" % r.get("args"))
    check(phone("online")["router"] is True, "and the page starts with that")
    r = phone("online_start", json.dumps({"mode": "ip-host", "name": "Tel", "port": "47700", "router": False}))
    check(r["ok"] and "--hod.upnp=false" in r["args"] and phone("online")["router"] is False, "unless it is turned off, which is kept: %s" % r.get("args"))
    r = phone("online_start", json.dumps({"mode": "code-join", "name": "Tel", "port": "", "join": "k7qm 4xtr 9bhd"}))
    check(r["ok"] and r["args"] == ["--hod.online=code-join", "--hod.join=K7QM-4XTR-9BHD", "--hod.name=Tel"], "joining by room code: %s" % r)
    r = phone("online")   # (a --build with room codes asks our server here whether they can be used)
    check(r["codes"]["word"] in ("too_old", "", "limit", "down", "unreachable"), "room codes: only for a game that has them, and never \"not ready\": %s" % r)
    check(r["name"] == "Tel" and r["port"] == 47700, "the name and the port are kept")
    kept = b"".join(open(os.path.join(d, f), "rb").read() for d, _s, names in os.walk(data) for f in names )
    check(KEY.encode() not in kept and KEY.lower().encode() not in kept, "the join key is not")
    for bad, word in ((dict(ask, join="192.168.1.5"), "key"), (dict(ask, name=""), "name"), (dict(ask, mode="steam-join"), "room"), (dict(ask, port="80"), "1024")):
        r = phone("online_start", json.dumps(bad))
        check(not r["ok"] and word in r["text"], "refused: %s" % r["text"])
    for bad in ("203.0.113.77:47661:47661#" + KEY, "2001:db8::77:47661#" + KEY):   # (typed wrongly: the page says what it read, Android's log must not)
        r = phone("online_start", json.dumps(dict(ask, join=bad)))
        with open(phone.log, encoding="utf-8", errors="replace") as f:
            log = f.read()
        check(not r["ok"] and "ChoiceError" in log and "203.0.113.77" not in log and "2001:db8" not in log and KEY not in log,
              "a wrong direct code leaves no address in the log: %s" % r["text"])

    # ---- refused by a host with other mods: the PC has the setting changed, the bat's mod off and no spitters
    changed = os.path.exists(os.path.join(data, "changed"))
    check(not changed, "nothing of this asks for a new prepare")
    r = phone("online_match")
    check(not r["ok"] and "no host" in r["text"], "nothing to match before a refusal: %s" % r["text"])
    host = on_pc(tmp, app, build, "pc2", mods=mods, on=["hard-rules"], options={"hard-rules": {"speed": "fast"}}, chapters=[])
    check(set(mods_of(host["mod_match.txt"])) == {RULES} and mods_of(host["mod_match.txt"])[RULES]["fp"] != mods_of(here["mod_match.txt"])[RULES]["fp"],
          "a host with another setting has another fingerprint")

    def refused(text):
        with open(os.path.join(data, "online_last.json"), "w", encoding="utf-8") as f:
            json.dump({"text": "Your game mods are not the host's.", "mods": text.decode("utf-8")}, f)
    refused(host["mod_match.txt"])
    r = phone("online_match")
    check(r["ok"] and r["matched"] and "Settings changed: H\u00e4rtere Regeln" in r["text"] and "Turned off:" in r["text"] and "Spitters" in r["text"], "matched: %s" % r["text"])
    check("Spitter hall needs" in r["text"] and "take the chapter out" in r["text"], "a chapter that needs what is off now is named: it would keep the game from starting")
    check(not phone("prepare")["ok"], "it does")
    check(os.path.exists(os.path.join(data, "changed")) and not os.path.exists(os.path.join(data, "online_last.json")), "the next start prepares, and the refusal is over")
    phone("take_out", next(c["id"] for c in TE.shown(data) if c["title"] == "Spitter hall"))
    check(prepare()["mod_match.txt"] == host["mod_match.txt"], "and has the host's list, byte for byte")
    other = there["mod_match.txt"].replace(TE.IDS["mod"].encode(), b"99999999-9999-4999-8999-999999999999").replace(b"Spitters", b"Dragons")
    refused(other)
    r = phone("online_match")
    check(r["ok"] and not r["matched"] and "Dragons: you don't have it" in r["text"] and "ask the host" in r["text"] and "Turned on:" in r["text"], "a mod that isn't here is named: %s" % r["text"])
    check(os.path.exists(os.path.join(data, "online_last.json")), "and the page can try again")
    phone("add", TE.old_mod(tmp))
    old = modmatch.fork_text([{"uuid": TE.IDS["old"], "fp": "0" * 16, "title": "Old bat", "version": 1, "options": {}}]).encode("utf-8")
    refused(old)
    r = phone("online_match")
    check(r["ok"] and not r["matched"] and "Old bat: its enemy Old Mist Bat needs compiled code" in r["text"], "a mod no phone can run stays off, with the reason: %s" % r["text"])
    check(not next(m["on"] for m in phone("list")["mods"] if m["id"] == "old-bat"), "it is off")


if __name__ == "__main__":
    sys.exit(main())
