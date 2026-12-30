"""The phone's Mod Loader (phone.py) on the PC: the archive the app carries is unpacked into a made-up app folder, and the
commands run in a Python without numpy and Pillow and with no game program there. The game's files, a DLC package and the
mods are copies in %TEMP%: nothing of the player's is written.

  py -3 -I tools/modloader/test_phone.py [--game GAME-DATA] [--dlc FOLDER] [--stamp openhod.json] [--keep FOLDER]

--dlc: the folder that holds 0000000000000000. Skips when the game's files are not in this checkout or the main one."""
import argparse
import glob
import importlib.util
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import zipfile
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [os.path.join(ROOT, "tools", "recompfork"), os.path.join(ROOT, "tools")]
from hodlib import gamefiles  # noqa: E402
import phone_tools  # noqa: E402

BIG = ("menu", "arc", "gimmick")   # (195 MB no script or item mod touches)
DLC = os.path.join("0000000000000000", "58410A7A")
FAILS = []


def check(ok, what):
    print("%s  %s" % ("ok  " if ok else "FAIL", what), flush=True)
    if not ok:
        FAILS.append(what)


def main_checkout():
    r = subprocess.run(["git", "-C", ROOT, "rev-parse", "--path-format=absolute", "--git-common-dir"], capture_output=True, text=True)
    return os.path.dirname(r.stdout.strip()) if r.returncode == 0 else ROOT


def app_folder(app, game, dlc, stamp):
    """The app's folder as the phone has it after the game zip came in (without the game's biggest folders)."""
    shutil.copytree(game, os.path.join(app, "assets"),
                    ignore=lambda d, names: [n for n in names if n in BIG] if os.path.basename(d) == "data" else [])
    content = os.path.join(app, "OpenHoD", DLC)
    os.makedirs(os.path.join(content, "Headers", "00000002"))
    os.makedirs(os.path.join(content, "00000002"))
    if dlc:
        for header in sorted(glob.glob(os.path.join(glob.escape(os.path.join(dlc, DLC)), "Headers", "00000002", "*.header"))):
            name = os.path.basename(header)[:-7]
            src = os.path.join(dlc, DLC, "00000002", name)
            if len(name) == 42 and os.path.isdir(src):
                shutil.copy(header, os.path.join(content, "Headers", "00000002"))
                shutil.copytree(src, os.path.join(content, "00000002", name))
                break
    with open(stamp, encoding="utf-8") as f:
        s = json.load(f)
    s["platform"] = "android-arm64"
    s["module_runtime"] = {"file": "librexkernel.so", "stamp": "id:" + "0123456789abcdef" * 2}
    with open(os.path.join(app, "openhod.json"), "w", encoding="utf-8") as f:
        json.dump(s, f)


LOOP = """import json, sys
sys.path.insert(0, sys.argv[1])
import phone
for line in sys.stdin:
    print("ANSWER " + phone.run(*json.loads(line)), flush=True)
"""


# In front of LOOP: every look for a file that fails only because its name was asked for in other letters than the disk has is written
# down. Android tells big and small letters apart, Windows doesn't (a phone found no VX_CIMON.xsb, 2026-12-24).
LETTERS = """import builtins, os, sys
def _watch(note, tops):
    listdir, exists, held = os.listdir, os.path.exists, []
    def look(path):
        try:
            path = os.path.abspath(os.fspath(path))
        except (TypeError, ValueError):
            return
        top = next((t for t in tops if path.startswith(t + os.sep)), None) if isinstance(path, str) else None
        f = sys._getframe(2)
        while f:
            if f.f_code.co_name == "spelled":   # (gamepaths.spelled: it looks for the right letters)
                return
            f = f.f_back
        if not top or held:
            return
        held.append(1)
        try:
            at, other = top, False
            for part in path[len(top) + 1:].split(os.sep):
                names = listdir(at) if os.path.lexists(at) and exists(at) else []
                if part not in names:
                    part, other = next((n for n in names if n.lower() == part.lower()), None), True
                    if part is None:
                        return
                at = os.path.join(at, part)
            if other:
                with opened(note, "a", encoding="utf-8") as f:
                    f.write("%s is %s\\n" % (path[len(top) + 1:], at[len(top) + 1:]))
        except OSError:
            pass
        finally:
            held.clear()
    def asks(module, name):
        real = getattr(module, name)
        def ask(path, *a, **k):
            out = real(path, *a, **k)
            if not out:
                look(path)
            return out
        setattr(module, name, ask)
    def opens(module, name):
        real = getattr(module, name)
        def ask(path=".", *a, **k):
            try:
                return real(path, *a, **k)
            except (FileNotFoundError, NotADirectoryError):
                look(path)
                raise
        setattr(module, name, ask)
    opened = builtins.open
    for n in ("exists", "isfile", "isdir"):
        asks(os.path, n)
    opens(builtins, "open"), opens(os, "listdir"), opens(os, "stat"), opens(os.path, "getsize")
_watch(sys.argv[2], sys.argv[3:])
"""


def tell_letters_apart(folder):
    """Folders made in folder from now on tell big and small letters apart, as Android's do. -> whether they do."""
    if os.name == "nt":
        subprocess.run(["fsutil.exe", "file", "setCaseSensitiveInfo", folder, "enable"], capture_output=True)
    os.makedirs(os.path.join(folder, "Letters"))
    apart = not os.path.exists(os.path.join(folder, "letters"))
    os.rmdir(os.path.join(folder, "Letters"))
    print("      big and small letters are %s" % ("two things here" if apart else "THE SAME HERE: names are not checked"), flush=True)
    return apart


class Phone:
    """One Python that takes the commands one after the other, as the app's loader process does."""

    def __init__(self, app, tools, python=("-I", "-S")):   # (-S: no site-packages, so no numpy and no Pillow)
        self.app, self.tools = app, tools
        self.state = os.path.join(app, "modloader", "hodmods.json")
        self.log = os.path.join(os.path.dirname(app), "phone_log.txt")
        self.letters = os.path.join(os.path.dirname(app), "letters.txt")
        self.p = subprocess.Popen([sys.executable, *python, "-c", LETTERS + LOOP, os.path.join(tools, "tools", "modloader"), self.letters,
                                   os.path.abspath(app), os.path.abspath(tools)], encoding="utf-8",
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=open(self.log, "w"),
                                  env={k: v for k, v in os.environ.items() if k != "HOD_PATHS_JSON"})   # (run_all_tests.py's: this PC's game, not the phone's)

    def __call__(self, *args):
        t = time.time()
        self.p.stdin.write(json.dumps([self.app, *args]) + "\n")
        self.p.stdin.flush()
        for line in self.p.stdout:
            if line.startswith("ANSWER "):
                out = json.loads(line[7:])
                break
        else:
            out = {"ok": False, "text": "no answer: it ended with %s" % self.p.wait()}
        self.ours = [m for m in out.get("mods") or [] if m["builtin"]]
        if "mods" in out:
            out["mods"] = [m for m in out["mods"] if not m["builtin"]]
        print("      %s: %.1f s, %s" % (" ".join(os.path.basename(a) for a in args), time.time() - t, out["text"][:300]), flush=True)
        return out

    def close(self):
        self.p.stdin.close()
        self.p.wait(30)
        wrong = sorted(set(open(self.letters, encoding="utf-8").read().splitlines())) if os.path.exists(self.letters) else []
        check(not wrong, "no file is asked for in other letters than it has: %s" % wrong[:20])

    def turn(self, **on):
        """What the settings page writes."""
        s = json.load(open(self.state, encoding="utf-8")) if os.path.exists(self.state) else {}
        for k, v in on.items():
            s.setdefault(k.replace("_", "-"), {})["enabled"] = v
        with open(self.state, "w", encoding="utf-8") as f:
            json.dump(s, f)


def progress_steps(tmp):
    """The app's bar: whole steps, and the part of the one it is at."""
    sys.path.insert(0, HERE)
    import phone
    data = os.path.join(tmp, "steps")
    os.makedirs(data)

    def now():
        with open(os.path.join(data, "progress.json"), encoding="utf-8") as f:
            return json.load(f)
    s, seen = phone.Steps(data), []
    for _ in s.WHAT:
        s.next()
        seen.append((now()["done"], now()["whole"], now()["what"]))
        if len(seen) == 3:
            s.say("building", 1500, 2000)
            check(now() == {"done": 2, "whole": 6, "what": "building", "part": 750, "parts": 1000}, "inside a step it says how far that is")
            s.say("building", 1000, 2000)
            check(now()["part"] == 750, "and never goes back")
    check(seen == [(i, len(s.WHAT), w) for i, w in enumerate(s.WHAT)], "one step after the other")
    check([w for w, _ in s.end()] == list(s.WHAT) and not os.listdir(data), "and nothing is left")


def hodmod(path, manifest, files=()):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("hodmod.json", json.dumps(manifest))
        for n, data in dict(files).items():
            z.writestr(n, data)
    return path


def main():
    top = main_checkout()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--game", default=os.path.join(top, "game", "game-data"))
    ap.add_argument("--dlc", default=os.path.join(top, os.path.relpath(gamefiles.USER, ROOT)))
    ap.add_argument("--stamp", default=os.path.join(top, "recomps", "hodfork", "game_train5", "openhod.json"))
    ap.add_argument("--keep", help="leave the app's folder here (for the emulator)")
    a = ap.parse_args()
    if not (os.path.isfile(os.path.join(a.game, "default.xex")) and os.path.isfile(a.stamp)):
        print("skip: the game's files or an OpenHoD build are not in this checkout")
        return 0
    with tempfile.TemporaryDirectory(prefix="phone_") as tmp:
        tell_letters_apart(tmp)
        tools = os.path.join(tmp, "tools_unpacked")
        made = phone_tools.make(os.path.join(tmp, "tools.zip"))
        print("      archive: %(files)d files, %(bytes)d bytes, zip %(zip)d" % made)
        with zipfile.ZipFile(os.path.join(tmp, "tools.zip")) as z:
            z.extractall(tools)
        app = a.keep or os.path.join(tmp, "app")
        app_folder(app, a.game, a.dlc, a.stamp)
        progress_steps(tmp)
        phone = Phone(app, tools)
        try:
            steps(tmp, app, phone)
        finally:
            phone.close()
        if not all(importlib.util.find_spec(n) for n in ("numpy", "PIL")):
            print("skip: the art mods with the picture libraries (this Python has no numpy or Pillow)")
        else:   # (as the app is now: it brings both, recompfork/phone_libs.py)
            shutil.rmtree(app)
            app_folder(app, a.game, a.dlc, a.stamp)
            phone = Phone(app, tools, python=("-I",))
            try:
                with_pictures(tmp, app, phone)
            finally:
                phone.close()
    print("\n%s" % ("%d FAILED: %s" % (len(FAILS), FAILS) if FAILS else "all passed"))
    return 1 if FAILS else 0


def steps(tmp, app, phone):
    start = os.path.join(app, "modloader", "start.json")
    plodders = os.path.join(ROOT, "examples", "silly_soma_item", "example-prismatic-plodders.hodmod")
    r = phone("list")
    check(r["ok"] and r["mods"] == [], "no mods yet")
    r = phone("add", plodders)
    check(r["ok"] and [(m["id"], m["on"], m["problem"]) for m in r["mods"]] == [("example-prismatic-plodders", False, None)],
          "an item mod with a script is added, off")
    bad = os.path.join(tmp, "bad.hodmod")
    with open(bad, "wb") as f:
        f.write(b"no zip")
    r = phone("add", bad)
    check(not r["ok"] and "went wrong" not in r["text"], "a damaged file is refused in words")
    r = phone("prepare")
    check(r["ok"] and json.load(open(start))["mods"] == [], "prepared with every mod off")
    left = [n for n in ("progress.json", "progress.json.new", "stop", "changed") if os.path.exists(os.path.join(app, "modloader", n))]
    check(len(r["times"]) == 6 and not left, "every step has its time, and nothing is left behind: %s %s" % (r["times"], left))
    phone.turn(example_prismatic_plodders=True)
    open(os.path.join(app, "modloader", "stop"), "w").close()
    r = phone("prepare")
    check(not r["ok"] and r["text"].startswith("stopped") and not os.path.exists(os.path.join(app, "modloader", "stop"))
          and os.path.exists(os.path.join(app, "modloader", "changed")), "Stop counts between two steps, and the start asks for it again")
    r = phone("prepare")
    check(r["ok"], "prepared with the mod on")
    if not r["ok"]:
        with open(phone.log, encoding="utf-8") as f:
            print(f.read()[-3000:])
        return
    s = json.load(open(start))
    features = s["env"].get("HOD_FEATURE_DATA", "")
    check(s["mods"] == ["example-prismatic-plodders"] and s["env"].get("HOD_BEHAVIOUR") == "example-prismatic-plodders"
          and os.path.isfile(os.path.join(features, "behaviour", "example-prismatic-plodders", "main.lua")), "start.json names the mod and its script")
    with open(os.path.join(app, "hodmods", "items.json"), encoding="utf-8") as f:
        check("720107c8-089b-402a-b53c-8de7863aa85a" in f.read(), "its item has a number")
    check(any(os.path.exists(os.path.join(d, "openhod_ids.json")) for d in glob.glob(
        os.path.join(glob.escape(os.path.join(app, "OpenHoD", DLC)), "00000002", "*"))), "its item tables are in an installed package")
    check(not os.path.exists(os.path.join(app, "modloader", "changed")), "no mark that something changed since")
    check(not glob.glob(os.path.join(glob.escape(phone.tools), "tools", "modloader", "loader_data", "*")), "nothing is kept in the tools' folder")

    with zipfile.ZipFile(plodders) as z:   # (a new version of the mod that is on)
        m = json.loads(z.read("hodmod.json"))
        newer = hodmod(os.path.join(tmp, "newer.hodmod"), dict(m, version=m["version"] + 1),
                       {n: z.read(n) for n in z.namelist() if n != "hodmod.json"})
    r = phone("add", newer)
    check(r["ok"] and r["mods"][0]["on"] and os.path.exists(os.path.join(app, "modloader", "changed")),
          "a new version of a mod that is on: it stays on, and the start is prepared again")

    # what can't run is listed with its reason, and a start with it on is refused
    r = phone("add", os.path.join(ROOT, "examples", "mod_enemies", "example-mod-enemies.hodmod"))
    old = r["ok"] and next(m["problem"] for m in r["mods"] if m["id"] == "example-mod-enemies")
    check(old, "a copied enemy in an app of before such copies: added with its reason: %s" % old)
    phone.turn(example_mod_enemies=True)
    r = phone("prepare")
    check(not r["ok"] and " is on, but " in r["text"] and not os.path.exists(start), "with it on nothing is prepared, and no old start.json stays")
    r = phone("remove", "example-mod-enemies")
    check(r["ok"] and [m["id"] for m in r["mods"]] == ["example-prismatic-plodders"], "removed")
    phone.turn(example_prismatic_plodders=False)
    ours(phone, start)
    phone.turn(example_prismatic_plodders=True)
    from_art = art_mod(tmp)
    r = phone("add", from_art)
    phone.turn(art_one=True)
    r = phone("prepare")
    check(not r["ok"] and "picture tools" in r["text"], "a mod with an icon of its own: refused in words")
    phone("remove", "art-one")
    check(os.path.exists(os.path.join(app, "modloader", "changed")), "a removed mod leaves the mark: prepare again")

    packages = os.path.join(glob.escape(os.path.join(app, "OpenHoD", DLC)), "00000002", "HoDGameMod_*")
    phone.turn(example_prismatic_plodders=False)
    check(glob.glob(packages) and phone("prepare")["ok"] and not glob.glob(packages), "turned off and prepared: its package is gone")
    phone.turn(example_prismatic_plodders=True)

    shutil.rmtree(os.path.join(app, "OpenHoD"))   # (a phone without DLC; the numbers stay in modloader/)
    r = phone("prepare")
    check(r["ok"] and glob.glob(packages), "without any DLC an item mod goes in too (a package header of the tools' own)")
    shutil.rmtree(os.path.join(app, "OpenHoD"))
    dlc = os.path.join(os.path.dirname(json.load(open(os.path.join(app, "modloader", "config.json")))["exe"]), "dlc")
    os.makedirs(dlc)
    with open(os.path.join(dlc, "A" * 42), "wb") as f:
        f.write(b"x")
    r = phone("prepare")
    check(not r["ok"] and "Look for new DLC" in r["text"] and app not in r["text"], "with DLC files not unpacked yet: said in words")
    shutil.rmtree(dlc)
    phone.turn(example_prismatic_plodders=False)
    with open(os.path.join(app, "modloader", "config.json"), "w") as f:
        f.write("{")
    r = phone("prepare")
    check(r["ok"] and json.load(open(start))["mods"] == [], "with it off again a start is prepared")


def ours(phone, start):
    """The tools' own mods, which the app brings along (format 1 but for one): each that can run is prepared by itself."""
    found = {m["id"]: m["problem"] for m in phone.ours}
    print("      the app's own mods that can't run here:", {k: v for k, v in found.items() if v})
    with open(os.path.join(os.path.dirname(os.path.dirname(start)), "openhod.json"), encoding="utf-8") as f:
        gone = {"collision-shapes", "pad-message-box", "sound-heap"} | ({"survival-arena"} if "survival-chapters" in json.load(f)["features"] else set())
    check(set(found) == {os.path.basename(p)[:-7] for p in glob.glob(os.path.join(glob.escape(HERE), "mods", "*.hodmod"))} - gone, "the app's own mods are listed, without those that are part of OpenHoD")
    from hodlib import builtinmods as B
    told = json.load(open(os.path.join(os.path.dirname(start), "built_in.json"), encoding="utf-8"))
    check({*gone, *(B.IDS[i] for i in gone), "time-limit"} <= set(told), "the page is told which those are, by id and uuid")
    needs = {"practice-mode": ("hitbox-overlay",)}
    for mid in sorted(k for k, v in found.items() if not v):
        on = {mid, *needs.get(mid, ())}
        phone.turn(**{k.replace("-", "_"): k in on for k in found})
        r = phone("prepare")
        check(r["ok"] and set(json.load(open(start))["mods"]) == on, "%s: prepared" % mid)
    phone.turn(**{k.replace("-", "_"): False for k in found})
    with zipfile.ZipFile(os.path.join(HERE, "mods", "voice-language.hodmod")) as z, tempfile.TemporaryDirectory() as tmp:
        m = json.loads(z.read("hodmod.json"))
        r = phone("add", hodmod(os.path.join(tmp, "v.hodmod"), dict(m, version=m["version"] + 1),
                                {n: z.read(n) for n in z.namelist() if n != "hodmod.json"}))
    check(r["ok"], "an update of one of the app's own mods is taken")
    r = phone("remove", "voice-language")
    check(r["ok"] and "voice-language" in {m["id"] for m in phone.ours}, "and removed again: the app's own is back")


def with_pictures(tmp, app, phone):
    phone("add", art_mod(tmp))
    phone.turn(art_one=True, collision_shapes=True)   # (an old choice for a mod that is part of OpenHoD now: not asked)
    r = phone("prepare")
    check(r["ok"] and set(json.load(open(os.path.join(app, "modloader", "start.json")))["mods"]) == {"art-one"},
          "with the picture libraries: a mod with an icon is prepared")
    check(glob.glob(os.path.join(glob.escape(os.path.join(app, "OpenHoD", DLC)), "00000002", "HoDGameMod_*", "data", "menu", "ohicon",
                                 "*.dds")), "its icon is in the installed package")


def art_mod(tmp):
    """An item with a picture (16 x 16, one colour)."""
    row = b"\0" + b"\x80\x40\x20\xff" * 16
    chunk = lambda k, d: struct.pack(">I", len(d)) + k + d + struct.pack(">I", zlib.crc32(k + d))   # noqa: E731
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 16, 16, 8, 6, 0, 0, 0)) + \
        chunk(b"IDAT", zlib.compress(row * 16)) + chunk(b"IEND", b"")
    return hodmod(os.path.join(tmp, "art.hodmod"), {
        "format": "hodmod", "format_version": 2, "id": "art-one", "uuid": "0b0e0000-0000-4000-8000-000000000002", "version": 1,
        "title": "Art one", "summary": "x", "author": "test", "items": [{
            "id": "boots", "uuid": "0b0e0000-0000-4000-8000-000000000003", "kind": "armor", "copy_of": "game:armor/sandals",
            "name": "Boots", "description": "x", "icon": "files/boots.png"}]}, {"files/boots.png": png})


if __name__ == "__main__":
    sys.exit(main())
