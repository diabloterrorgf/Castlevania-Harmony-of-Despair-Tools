"""The Android app's settings page without a device: its plain Java classes (settings file, settings list, mod list) are
compiled with the JDK and run on the PC, and what they write is read back with the PC Mod Loader's own reader.

  py -3 -I tools/recompfork/test_android_settings.py
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import tomllib
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, ".."), os.path.join(HERE, "..", "modloader")]
import gamesettings as G   # noqa: E402
from hodlib import builtinmods as own_mods   # noqa: E402

PLAIN = ("Json", "TomlFile", "PhoneSettings", "ModList", "ContentList", "StartValues", "ScreenArea", "Licenses", "OnlineState", "RoomCodes", "RoomRelay",
         "AwayState", "TouchArea")
PLAIN += ("StartState", "OldNames", "SaveZip", "SaveChange", "SavePackages", "GameLog", "SaveRecords", "ModFetch", "Extras")
# On the PC's page and not on the phone's, each with its reason (PhoneSettings.java). A setting that is new on the PC fails
# the test until it is put in one of the two places.
NOT_ON_A_PHONE = {
    "ui.fullscreen": "always full screen", "ui.window_width": "no window", "ui.window_height": "no window",
    "ui.monitor": "one screen", "hid.mnk_mode": "keyboard and mouse", "hid.mnk_mouse": "keyboard and mouse",
    "hid.mnk_sensitivity": "keyboard and mouse", "hid.guide_button": "Android keeps that button",
    "hid.shared_pads": "always on", "hid.drivers": "SDL's and the buttons on the screen, always", "hid.only_pad": "one copy of the game",
    "harmony.save_location": "the app's own folder", "harmony.cache_location": "the app's own folder",
    "gpu.driver": "Vulkan is the only one there",
    "harmony.aspect_ratio_ui_fix": "read by nothing",
    "gpu.driver": "a phone has only Vulkan",
    "apu.output_device": "the phone chooses where the sound goes",
    "gpu.anisotropic_override": "no use in a 2D game, costs speed",
    # (the game's Online page, OPENHOD_ONLINE_PAGE.md: the app's own page starts online, by direct IP only)
    "online.name": "on the app's Online page", "online.port": "on the app's Online page",
    "online.play": "the app's Online page starts online", "online.router": "the app can't ask the router",
    **{"online." + k: "Steam is not on Android" for k in ("name_from", "who", "steam_direct", "direct_too")},
    "harmony.discord_presence": "Discord's program is not on Android", "harmony.discord_codes": "Discord's program is not on Android", "harmony.discord_mods": "Discord's program is not on Android",
    **{"hid.keybind_" + b: "keyboard and mouse" for b in G.BINDS},
}
NOT_ON_THE_PC_PAGE = {"harmony.hud_placement", "harmony.skip_far_sprites",   # (on the game's own Graphics page)
                      "harmony.camera_area",   # (a phone's screen only)
                      "harmony.touch_controls", "harmony.touch_size", "harmony.touch_opacity", "harmony.touch_move", "harmony.touch_tick",
                      "harmony.touch_keys"}
FAILED = []


def check(good, what):
    print(("ok    " if good else "FAIL  ") + what)
    if not good:
        FAILED.append(what)


def jdk():
    found = sorted(glob.glob(r"C:\Program Files\Java\jdk-*"))
    if not found:
        raise SystemExit("no JDK in C:\\Program Files\\Java")
    return os.path.join(found[-1], "bin")


def at(data, key):
    for part in key.split("."):
        data = data.get(part) if isinstance(data, dict) else None
    return data


def old_names(tmp, run):
    """The app's folder of app 0.0.24 and older gets the names of OpenHoD 1.0.0 (OldNames.java)."""
    app, was = os.path.join(tmp, "files"), "harmonyrecomp"
    save, dlc = "B13E/58410A7A/00000001/dchd_savedata/savedata.dat", "0000/58410A7A/00000002/pack/a.bin"

    def put(name, text):
        path = os.path.join(app, *name.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)

    def tree():
        out = {}
        for d, _, names in os.walk(app):
            for n in names:
                path = os.path.join(d, n)
                with open(path) as f:
                    out[os.path.relpath(path, app).replace(os.sep, "/")] = f.read()
        return out
    os.makedirs(app)
    run("names", app)
    assert tree() == {} and os.listdir(app) == [], "a new app: nothing to do"
    for name, text in ((was + ".toml", "[ui]"), (was + "/" + save, "mine"), (was + "/" + dlc, "dlc"), (was + "/cache/s.bin", "c"), ("assets/default.xex", "x")):
        put(name, text)
    os.makedirs(os.path.join(app, "OpenHoD"))   # (an empty one is in nobody's way)
    want = {"OpenHoD.toml": "[ui]", was + ".toml.old": "[ui]", "OpenHoD/" + save: "mine", "OpenHoD/" + dlc: "dlc", "OpenHoD/cache/s.bin": "c",
            was + "-saves-old/" + save: "mine", "assets/default.xex": "x"}
    run("names", app)
    assert tree() == want, tree()
    put("OpenHoD/" + save, "played on")
    os.remove(os.path.join(app, "OpenHoD.toml"))   # (deleted by the player: the old settings don't come back)
    run("names", app)
    want.pop("OpenHoD.toml")
    assert tree() == dict(want, **{"OpenHoD/" + save: "played on"}), "once only: %s" % tree()
    put(was + ".toml", "older")
    put(was + "/" + save, "older")
    put("OpenHoD.toml", "now")
    run("names", app)
    assert tree()["OpenHoD.toml"] == "now" and tree()["OpenHoD/" + save] == "played on", "never over what is there"
    print("old names: taken over once, with a copy of the settings and saves")


def logs(tmp, run):
    """What "Share the game's logs" gives away (GameLog.java): the newest two and the last crash, without names and addresses."""
    top = os.path.join(tmp, "logs")
    os.makedirs(top)
    head = "2026-12-28 14:47:00.542 I core       t12785 "
    lines = {1: ["==== OpenHoD crash report, rexglue 0.15.0.174 ====", "    x0  = 0x0000007812345678", "==== end of crash report ===="],
             2: ["nothing of note", "[online] link to 'Older Friend': IP direct"],
             3: ["[online] started as ip-host 'Mara K.' (game 2.04, DLC [4,15], OpenHoD 1.0.0), join string 192.168.178.23:47661#<key>", "[online] link to 'Jo': IP direct",
                 "[online] chapters: Jo sent its chapter table (11 chapters)", "[online] ids: Late Guest sent its item table (0 non-official in this part)", "[online] chapters: the room of Some One plays chapter 12 here",
                 "[online] QoS fe80::a00:27ff:fe4e:66a1%wlan0 session 00: from 10.100.79.137", "[online] QoS again from 192.168.178.23", "[online] XSessionJoin obj 12AA remote 0009000012ABCDEF at 10.100.79.137",
                 "[online] chapters: synced by UUID (11 chapters with a UUID here)", "module 'rexui' SDK build 0.15.0.174-dev.g2f0cf14f", "Journey begins, Jo2 stays", "music from /storage/emulated/0/My Music/a b.zip",
                 "the player Mara K. is hurt", "[online] refused a joiner: Alice Smith: other game mods", "Alice Smith can't join", "[online]   00090000AABBCCDD host 'Carol: Host' at 0A644F89 players 1/6 state 0 rtt 3 ms",
                 "[online] R1 desync frame 77: Desync with Desy: enemy 3 [k]"],
             4: ["long " + "x" * 90] * 900 + ["the end"]}
    for n, all_ in lines.items():
        p = os.path.join(top, "openhod_%03d.log" % n)
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write("".join(head + x + "\n" if not x.startswith(("=", " ")) else x + "\n" for x in all_) + ("\0" * 40 if n == 3 else ""))
        os.utime(p, (1790000000 + n,) * 2)
    t = run("logs", top, "Mara K.", "Never Seen")
    check("last crash: in openhod_001.log" in t and "0x0000007812345678" in t and "openhod_004.log (the newest)" in t and "openhod_003.log" in t and "openhod_002.log" not in t, "the newest two logs, and the crash out of an older one")
    given = [x for x in ("Mara", "Late Guest", "Some One", "192.168", "10.100", "fe80", "0009000012ABCDEF", "/storage", "'Jo'", " Jo sent", "Older Friend", "Alice", "Carol", "Desy:", "\0") if x in t]
    check(not given, "no name, address or player's number is in it: %s" % given)
    check("0.15.0.174-dev" in t and "14:47:00.542" in t and "Journey begins, Jo2 stays" in t and "synced by UUID" in t and "the end" in t and "characters left out" in t and len(t) < 90000,
          "what a fault is found by stays, a long log is cut in its middle")
    one = re.search(r"join string (<address \d+>):47661", t)
    check(one and "QoS again from " + one[1] in t, "the same address has the same stand-in")
    with open(os.path.join(top, "openhod_005.log"), "w", encoding="utf-8", newline="\n") as f:   # (a name where the text is cut, in a log of some MB)
        f.write(head + "[online] link to 'Edgar Edge': IP direct\n" + ("y" * 79 + "\n") * 25000 + ("Edgar Edge " * 9 + "\n") * 3000)
    os.utime(os.path.join(top, "openhod_005.log"), (1790000009,) * 2)
    t = run("logs", top)
    check("Edg" not in t and "characters left out" in t and len(t) < 110000, "a name at the cut is whole or gone, and a very long log is read in part")
    with open(os.path.join(top, "openhod_006.log"), "w", encoding="utf-8", newline="\n") as f:   # (the game was ended in the middle of a path)
        f.write(head + "it is here\n" + head + "music from /storage/emulated/0/Musi" + "\0" * 40)
    os.utime(os.path.join(top, "openhod_006.log"), (1790000011,) * 2)
    t = run("logs", top)
    check("it is here" in t and "/storage" not in t and "\0" not in t, "a log that ends inside a folder's name can be shared")
    empty = os.path.join(tmp, "no logs")
    os.makedirs(empty)
    check("none in the logs" in run("logs", empty), "no logs: said")


ME, OTHER, TITLE = "B13EBABEBABEBABE", "E000000000000001", "58410A7A"
GAME = "%s/" + TITLE + "/00000001/dchd_savedata/savedata.dat"
STORE = "hodmods/%s-SAVES/%s/store.json"
MOD, MOD2 = "a" * 32, "b" * 32
HEAD = ME + "/" + TITLE + "/Headers/00000001/dchd_savedata.header"
NUMBERS = "hodmods/_profiles/%s/numbers.json"
LEVEL = "0000000000000000/" + TITLE + "/00000002/%s/%s"
HEADER = "0000000000000000/" + TITLE + "/Headers/00000002/%s.header"
DAY = 86400


def level(title, chapter, uuid=None):
    """A level's mod.json."""
    return json.dumps(dict({"title": title, "installed_chapter": chapter}, **({"uuid": uuid} if uuid else {})))


def packages(phone, tree, do, left, zipped):
    """Levels, music, mods' packages and DLC that come along with saves (SavePackages.java), and what is marked for the next start (SaveChange.mark)."""
    U = ["0c0e0000-0000-4000-8000-%012d" % n for n in range(9)]

    def one(name, text, file="mod.json"):
        return {LEVEL % (name, file): (text, 5), HEADER % name: ("h", 5)}

    def names(app):
        return sorted({k.split("/")[3] for k in tree(app) if k.split("/")[2] == "00000002" and "Headers" not in k}), sorted(k.split("/")[4] for k in tree(app) if "/Headers/00000002/" in k)
    stage = b"\0" * 0x20 + (15).to_bytes(4, "big") + b"\0" * 0x74
    here = dict({GAME % ME: ("mine", 1)}, **one("HoDMod_20", level("Cave", 12, U[0])), **one("HoDMusic_45", level("Songs", None, U[1])), **one("HoDGameMod_42", level("Rod", None, U[2])),
                **one("HoDMod_24", level("Old one", 14)), **one("HoDTitles_62", level("t", None)), **one("DLC5", "x", "000info/package05.dat"), **one("HoDEditor_31", json.dumps({"title": "Drawn"}), "editor_project.json"),
                **{LEVEL % ("HoDEditor_31", "data/stage/stage31_def.dat"): (stage.decode("latin-1"), 5)})
    own = dict(here, **{GAME % ME: ("older", 9)})
    z = zipped("own_levels.zip", own)
    app = phone("p", here)
    was = names(app)
    check(do(app, "bring", z, "replace", "say") == "1||false" and names(app) == was, "the device's own levels in the zip: as they are, not a word")
    come = dict({GAME % ME: ("theirs", 9)}, **one("HoDMod_21", level("Same chapter", 12, U[3])), **one("HoDMod_22", level("Fine", 13, U[4])), **one("HoDMod_45", level("Same number", 16, U[5])),
                **one("HoDMod_23", level("Cave", 17, U[0].upper())), **one("HoDMusic_46", "no text", "mod.json"), **one("HoDMod_25", level("Drawn too", 15, U[6])), **one("HoDGameMod_24", level("Sword", None, U[7])),
                **one("HoDTitles_63", level("t", None)), **one("DLC6", "x", "000info/package06.dat"), **one("HoDMod_26", level("Same as Fine", 13, U[8])), **one("HoDMod_12", level("Free", 18)))
    z = zipped("theirs.zip", come)
    want = "Not brought in, because something on this device has the same number: Same chapter, Drawn too, Same as Fine, Same number, Sword. Add them under Mods. " \
           "Not brought in, because they are damaged in the zip: HoDMusic_46. Add them under Mods. Not brought in, because this device has them already: Cave."
    for how, count in (("replace", "1"), ("keep", "0")):
        app = phone("p", here)
        before = tree(app)
        said = do(app, "bring", z, how, "say")
        check(said == "%s|%s|true" % (count, want), "%s: what stays out is named: %s" % (how, said))
        new = {"HoDMod_12", "HoDMod_22", "DLC6"}
        check(names(app) == (sorted(set(was[0]) | new), sorted(set(was[1]) | {n + ".header" for n in new})), "  the others are in, with their headers: %s" % (names(app),))
        check(all(tree(app)[k] == v for k, v in before.items() if k != GAME % ME), "  nothing that was here is touched")
    # what the next start needs
    marks = lambda app: [os.path.exists(os.path.join(app, *n.split("/"))) for n in ("modloader/changed", ".program_undone")]  # noqa: E731
    for what, files, words, want in (("levels, nothing ever prepared here", one("HoDMod_22", level("Fine", 13, U[4])), ("loader", "makes"), [True, False]),
                                     ("DLC, the program made here", one("DLC6", "x", "000info/package06.dat"), ("loader", "makes"), [True, True]),
                                     ("DLC, an app that brings the program", one("DLC6", "x", "000info/package06.dat"), ("loader",), [True, False]),
                                     ("levels, an app without its Mod Loader", one("HoDMod_22", level("Fine", 13, U[4])), (), [False, False]),
                                     ("saves alone", {}, ("loader", "makes"), [False, False]), ("levels that stay out", one("HoDMod_21", level("Same chapter", 12, U[3])), ("loader", "makes"), [False, False])):
        app = phone("q", here)
        do(app, "bring", zipped("q.zip", dict({GAME % ME: ("theirs", 9)}, **files)), "replace", *words)
        check(marks(app) == want, "%s: prepared again %s, program made on %s: %s" % ((what,) + tuple(want) + (marks(app),)))
        app = phone("q", here)
        os.makedirs(os.path.join(app, "modloader"))
        for n in ("start.json", "content.json"):
            open(os.path.join(app, "modloader", n), "w").close()
        do(app, "bring", os.path.join(os.path.dirname(app), "q.zip"), "replace", *words)
        check(marks(app)[0] and not os.path.exists(os.path.join(app, "modloader", "content.json")), "  prepared before: always again")
    app, z = phone("q", {}), zipped("q.zip", dict(one("HoDMod_22", level("Fine", 13, U[4])), **one("DLC6", "x", "000info/package06.dat"), **{GAME % ME: ("theirs", 9)}))
    do(app, "bring", z, "replace", "loader", "makes")
    bad = []
    for n in range(1, do.steps + 1):   # (ended at any step: a package in place is never without its mark)
        app = phone("q", {})
        do(app, "bring", z, "replace", "loader", "makes", "die=%d" % n)
        if marks(app) != [True, True]:
            bad.append(n)
    check(not bad and n > 3, "the app ends at each of %d steps: marked before anything is in place: %s" % (n, bad))


def saves(tmp, java, classes):
    """Other saves in the place of the ones on the device (SaveZip.java, SaveChange.java): asked, a copy first, whole or not at all."""
    now = int(time.time()) // 2 * 2 - 3600
    top = os.path.join(tmp, "save_change")

    def phone(name, files):
        """{file of the save folder: (text, days ago)} -> an app folder"""
        app = os.path.join(top, name)
        shutil.rmtree(app, ignore_errors=True)
        os.makedirs(app)
        for n, (text, ago) in files.items():
            path = os.path.join(app, "OpenHoD", *n.split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as f:
                f.write(text)
            os.utime(path, (now - ago * DAY,) * 2)
        return app

    def tree(app, folder="OpenHoD"):
        out, base = {}, os.path.join(app, *folder.split("/"))
        for d, _, names in os.walk(base):
            for n in names:
                with open(os.path.join(d, n)) as f:
                    out[os.path.relpath(os.path.join(d, n), base).replace(os.sep, "/")] = f.read()
        return out

    def do(app, *args):
        r = subprocess.run([java, "-cp", classes, "dev.openhod.app.SettingsTest", "saves", app, *args], capture_output=True, encoding="utf-8")
        if r.returncode not in (0, 9):
            raise SystemExit(r.stderr)
        do.steps = int(r.stderr or 0) if r.returncode == 0 else -1
        return r.stdout

    def left(app):
        """What may not stay behind: half copies, the note of a change, the unpacked zip."""
        return [n for n in os.listdir(app) if n not in ("OpenHoD", "saves_kept")] + [n for n in os.listdir(os.path.join(app, "saves_kept")) if n.endswith(".part")] \
            if os.path.isdir(os.path.join(app, "saves_kept")) else [n for n in os.listdir(app) if n != "OpenHoD"]

    def zipped(name, files, times=True, more=()):
        path = os.path.join(top, name)
        with zipfile.ZipFile(path, "w") as z:
            for n, (text, ago) in dict({"openhod_saves.txt": ("", 0)} if times else {}, **{"OpenHoD/" + k: v for k, v in files.items()}, **dict(more)).items():
                z.writestr(zipfile.ZipInfo(n, time.localtime(now - ago * DAY)[:6]), text)
        return path
    os.makedirs(top)
    here = {GAME % ME: ("mine today", 1), STORE % (MOD, ME): ("rod 9", 1), STORE % (MOD2, ME): ("later mod", 1), NUMBERS % ME: ("numbers now", 1), HEAD: ("head", 1), GAME % OTHER: ("my sister's", 3),
            STORE % (MOD, OTHER): ("her rod", 3), "hodmods/store.lock": ("", 1), LEVEL % ("HoDMod_12", "mod.json"): (level("my level", 12), 9), HEADER % "HoDMod_12": ("h", 9),
            LEVEL % ("HoDMod_12", "data/own.bin"): ("own", 9)}
    old = {GAME % ME: ("mine of last week", 7), STORE % (MOD, ME): ("rod 4", 7), "hodmods/%s-SAVES/owner.json" % MOD: ("name", 7), LEVEL % ("HoDMod_12", "mod.json"): (level("another level", 14), 7),
           LEVEL % ("HoDMod_12", "data/new.bin"): ("n", 7), HEADER % "HoDMod_12": ("h2", 7), LEVEL % ("HoDMod_13", "mod.json"): (level("level 13", 13), 7), HEADER % "HoDMod_13": ("h13", 7),
           "cache/x.bin": ("cache", 7)}
    text = {k: v[0] for k, v in here.items()}
    want = {k: v for k, v in text.items() if k not in (STORE % (MOD2, ME), NUMBERS % ME)}
    want.update({GAME % ME: "mine of last week", STORE % (MOD, ME): "rod 4", "hodmods/%s-SAVES/owner.json" % MOD: "name", LEVEL % ("HoDMod_13", "mod.json"): level("level 13", 13), HEADER % "HoDMod_13": "h13"})
    app, z = phone("a", here), zipped("old.zip", old)
    q = do(app, "bring", z, "ask")
    check("NEWER" in q and q.index("this device") < q.index("NEWER") and time.strftime("%d %B %Y", time.localtime(now - DAY)).lstrip("0") in q
          and time.strftime("%d %B %Y", time.localtime(now - 7 * DAY)).lstrip("0") in q and tree(app) == text and not left(app), "an older save: asked, with both days and which is newer: %s" % q.replace("\n", " "))
    check(do(app, "bring", z, "keep") == "0" and tree(app)[GAME % ME] == "mine today" and not os.path.exists(os.path.join(app, "saves_kept")), "Keep mine: the saves stay")
    app = phone("a", here)
    check(do(app, "bring", z, "replace") == "2" and tree(app) == want and not left(app), "replaced: this player's things all together, the other player's, the present level and what the zip lacks elsewhere stay")
    whole = do.steps
    copies = do(app, "copies").splitlines()
    check(len(copies) == 1 and "Last saved " + time.strftime("%d %B %Y", time.localtime(now - DAY)).lstrip("0") in copies[0], "a copy is kept and says of when: %s" % copies)
    kept = tree(app, "%s/OpenHoD" % copies[0].split("|")[0])
    check(kept == {k: v for k, v in text.items() if ME in k and k != HEAD}, "all that was replaced is in it")
    check(do(app, "put", copies[0].split("|")[0]) == "" and {k: v for k, v in tree(app).items() if ME in k and k != HEAD} == kept and len(do(app, "copies").splitlines()) == 2, "put back: as before, and the ones it replaced are kept, too")
    check(abs(os.path.getmtime(os.path.join(app, "OpenHoD", *(GAME % ME).split("/"))) - (now - DAY)) < 3, "with the time they were saved at")
    newest = do(app, "copies").splitlines()[0].split("|")[0]
    do(app, "put", newest)
    check(tree(app) == want, "and once more the other way")
    check("not there any more" in do(app, "put", "saves_kept/2020-01-01_00-00-00-000"), "a copy that is gone: said")
    # whole or not at all: every step fails once, and Android ends the app at every step once
    for how in ("fail", "die"):
        bad = []
        for n in range(1, whole + 1):
            app = phone("b", here)
            said = do(app, "bring", z, "replace", "%s=%d" % (how, n))
            if how == "die":
                do(app, "recover")
                shutil.rmtree(os.path.join(app, ".import"), ignore_errors=True)
            else:
                check("REFUSED" in said and "as they were" in said or "nothing was changed" in said, "step %d fails: %s" % (n, said)) if n in (1, whole) else None
            if tree(app) != text or left(app):
                bad.append((n, left(app)))
        check(not bad and whole > 8, "%s at each of %d steps: everything is as it was: %s" % ({"fail": "an error", "die": "the app ended"}[how], whole, bad))
    app = phone("c", here)
    said = do(app, "bring", z, "replace", "room=1000000")
    check("not enough space" in said and "nothing was changed" in said and "MB" in said and tree(app) == text and not left(app), "no room for the copy: nothing happens: %s" % said)
    # the copies that the Mod Loader makes before a start (hodlib/savebackups.py makes this one)
    import types
    from hodlib import savebackups as B
    from modloader import hodmods as M
    app = phone("i", here)
    data, root = os.path.join(app, "modloader"), os.path.join(app, "OpenHoD")
    saved = [(os.path.relpath(os.path.dirname(p), root), os.path.dirname(p)) for p in [os.path.join(root, *(GAME % x).split("/")) for x in (ME, OTHER)]]
    B.start_backup(types.SimpleNamespace(backup_saves=lambda cfg, why: M.Mods.backup_saves(types.SimpleNamespace(_saves=lambda _c: saved, save_backups=os.path.join(data, "save_backups")), cfg, why)), {"content_root": root}, data, saved)
    os.makedirs(os.path.join(data, "save_backups", "20991228-120000_start_0000", *(GAME % ME).split("/")[:-1]))
    open(os.path.join(data, "save_backups", "20991228-120000_start_0000", *(GAME % ME).split("/")), "w").close()   # (one that broke off: never offered)
    line = do(app, "copies").splitlines()
    check(len(line) == 1 and "before the game started" in line[0] and line[0].startswith("modloader/save_backups/"), "a copy made before a start is offered: %s" % line)
    shutil.copytree(os.path.join(app, *line[0].split("|")[0].split("/")), os.path.join(data, "save_backups", "20261228-120000_clear_12ab"))
    check(any("before records were cleared, 28 December 2026, 12:00" in x for x in do(app, "copies").splitlines()), "one made before records were cleared, too")
    shutil.rmtree(os.path.join(data, "save_backups", "20261228-120000_clear_12ab"))
    for n, v in ((GAME % ME, "played on"), (STORE % (MOD, ME), "rod 10"), (STORE % ("c" * 32, ME), "new mod")):
        os.makedirs(os.path.dirname(os.path.join(root, *n.split("/"))), exist_ok=True)
        with open(os.path.join(root, *n.split("/")), "w") as f:
            f.write(v)
    check(do(app, "put", line[0].split("|")[0]) == "" and tree(app) == text and len(do(app, "copies").splitlines()) == 2, "put back: the saves are as they were then, what the player has besides stays, and the ones after it are kept")
    # which is newer
    q = do(app, "bring", zipped("new.zip", {GAME % ME: ("further", 0)}), "ask")
    check("zip are newer" in q or "in the zip are newer" in q, "a newer one: %s" % q.replace("\n", " "))
    q = do(app, "bring", zipped("unsure.zip", {GAME % ME: ("further", 0)}, times=False), "ask")
    check("isn't known" in q and "not later than" in q, "a zip of an older app has the day of its export: not known: %s" % q.replace("\n", " "))
    check("NEWER" in do(app, "bring", zipped("unsure2.zip", {GAME % ME: ("x", 7)}, times=False), "ask"), "exported before the last save here: the ones here are newer all the same")
    # what asks nothing
    check(do(phone("d", {}), "bring", z, "ask") == "no question", "a device without saves: no question")
    app = phone("d", {})
    os.makedirs(os.path.join(app, "OpenHoD"))
    do(app, "bring", z, "replace")
    check(tree(app) == {k: v[0] for k, v in old.items() if not k.startswith("cache/")} and not do(app, "copies") and not left(app), "all of the zip is there, and no empty copy")
    app = phone("e", here)
    out = os.path.join(top, "own.zip")
    n = do(app, "export", out)
    with zipfile.ZipFile(out) as f:
        check(int(n) == len(here) and {i.filename for i in f.infolist()} == {"OpenHoD/" + k for k in here} | {"openhod_saves.txt"}, "exported: %s files" % n)
    check(do(app, "bring", out, "ask") == "no question", "its own export, nothing saved since: no question")
    with open(os.path.join(app, "OpenHoD", *(GAME % ME).split("/")), "w") as f:
        f.write("played on")
    check("NEWER" in do(app, "bring", out, "ask"), "played on since: asked, the ones here are newer")
    do(app, "bring", out, "replace")
    check(tree(app) == text, "back as exported")
    # a mod's saves alone, and a game's zip
    app = phone("f", here)
    z = zipped("mod.zip", {STORE % (MOD, ME): ("rod 2", 0)})
    check(do(app, "bring", z, "ask").startswith("Replace") and do(app, "bring", z, "replace") == "1" and tree(app) == dict(text, **{STORE % (MOD, ME): "rod 2"}) and
          tree(app, "%s/OpenHoD" % do(app, "copies").split("|")[0]) == {STORE % (MOD, ME): "rod 9"}, "a mod's saves alone: only those are replaced, asked and kept as well")
    app = phone("g", here)
    z = zipped("game.zip", {GAME % ME: ("from the PC", 0), LEVEL % ("DLC", "000info/package01.dat"): ("dlc", 0)}, times=False, more={"assets/default.xex": ("x", 0)}.items())
    q = do(app, "bring", z, "ask")
    check("newer" in q and "game's files, and DLC" in q, "the PC's game zip with saves: asked: %s" % q.replace("\n", " "))
    do(app, "bring", z, "keep")
    check(tree(app) == dict(text, **{LEVEL % ("DLC", "000info/package01.dat"): "dlc"}), "Keep mine: its DLC comes in, the saves stay")
    # zips that aren't whole
    with open(os.path.join(top, "old.zip"), "rb") as f:
        data = f.read()
    second = data.index(b"PK\x03\x04", data.index(b"PK\x03\x04", 4) + 4)
    for what, cut in (("cut between two files", second), ("cut in its list", data.rindex(b"PK\x05\x06") - 5), ("cut in a file", second + 80)):
        with open(os.path.join(top, "cut.zip"), "wb") as f:
            f.write(data[:cut])
        said = do(app, "bring", os.path.join(top, "cut.zip"), "replace")
        check("REFUSED the zip is not whole" in said and tree(app)[GAME % ME] == "mine today", "a zip that is %s: refused: %s" % (what, said))
    with open(os.path.join(top, "cut.zip"), "wb") as f:
        f.write(b"no zip at all" * 50)
    check("not a zip" in do(app, "bring", os.path.join(top, "cut.zip"), "replace"), "no zip: said")
    # no more than five copies
    app = phone("h", {GAME % ME: ("0", 0)})
    for n in range(1, 8):
        do(app, "bring", zipped("n.zip", {GAME % ME: (str(n), 0)}), "replace")
    check(sorted(tree(app, "%s/OpenHoD" % c.split("|")[0])[GAME % ME] for c in do(app, "copies").splitlines()) == ["2", "3", "4", "5", "6"], "the last five are kept")
    # the app ends while the oldest copy is being deleted (the last step of a change)
    do(app, "bring", zipped("n.zip", {GAME % ME: ("8", 0)}), "replace")
    last = do.steps
    do(app, "bring", zipped("n.zip", {GAME % ME: ("9", 0)}), "replace", "die=%d" % last)
    listed = do(app, "copies").splitlines()
    check(tree(app)[GAME % ME] == "9" and len(listed) == 5 and any(n.endswith(".part") for n in os.listdir(os.path.join(app, "saves_kept"))), "a copy that is half deleted is on no list: %s" % listed)
    do(app, "recover")
    check(not left(app) and len(do(app, "copies").splitlines()) == 5, "and goes at the next start")
    packages(phone, tree, do, left, zipped)
    with open(os.path.join(HERE, "android", "java", "dev", "openhod", "app", "FilesActivity.java"), encoding="utf-8") as f:   # (needs Android: only read)
        page = f.read()
    create, play = (page.split(w)[1].split("\n    }\n")[0] for w in ("protected void onCreate(", "private void play() {"))
    first = play.split("if (Components.prepareFirst(this))")[0]
    check("OwnProgram.unfinished(this) && !tried" in first and first.index("tried = true;") < first.index("build();") < first.rindex("return;") and "startActivity" not in first,
          "Play after new DLC came in: it is added to the game first, once")
    early = create.split("layout();")[0]
    check(early.count("play();") == 1 and "!SaveChange.halfDone(getFilesDir())" in early.split("play();")[0], "a change that is still half done: the page is there before play() says so")


def main():
    with tempfile.TemporaryDirectory() as tmp:
        java, classes = jdk(), os.path.join(tmp, "classes")
        folder = os.path.join(HERE, "android", "java", "dev", "openhod", "app")
        subprocess.run([os.path.join(java, "javac.exe"), "-Xlint:all,-options", "-Werror", "-encoding", "UTF-8", "--release",
                        "11", "-d", classes] + [os.path.join(folder, n + ".java") for n in PLAIN] +
                       [os.path.join(HERE, "android", "test", "SettingsTest.java")], check=True)

        def run(*args):
            return subprocess.run([os.path.join(java, "java.exe"), "-cp", classes, "dev.openhod.app.SettingsTest", *args],
                                  check=True, capture_output=True, encoding="utf-8").stdout
        settings(tmp, run)
        old_names(tmp, run)
        saves(tmp, os.path.join(java, "java.exe"), classes)
        answer = json.dumps({"ok": True, "text": "Ready", "notes": ["your saves could not be backed up before this start (no space)", "", "a mod is left out", "a mod is left out"]})
        check(run("notes", answer).replace("\r", "") == "Your saves could not be backed up before this start (no space)\nA mod is left out." and run("notes", '{"ok": true}') == "", "the start's notes are shown, each once")
        logs(tmp, run)
        with open(os.path.join(tmp, "records.json"), "w", encoding="utf-8") as f:
            json.dump({"groups": [{"id": "official", "title": "Official", "about": "", "base": True, "items": [{"key": "official:3", "label": "3", "detail": "", "change": ["chapter 3: best time goes"]}]},
                                  {"id": "chapter", "title": "Chapters", "about": "", "uncleared": True, "items": [{"key": "chapter:40", "label": "40 Forty", "detail": "a score", "change": ["score goes", "music goes"],
                                                                                                                   "cleared": ["Normal"]}, {"key": "chapter:41", "label": "41", "detail": "", "empty": True}]}]}, f)
        out = run("records", os.path.join(tmp, "records.json"), "official:3", "chapter:40", "+chapter").splitlines()
        check(out[0] == "Chapters: score goes|Chapters: music goes|Chapters: chapter 40 Forty marked not cleared (Normal)|Official: chapter 3: best time goes"
              and json.loads("".join(out[1:])) == {"keys": ["official:3", "chapter:40"], "uncleared": {"chapter": True}}, "clearing records: what goes is said, the mods' first: %s" % out[0])
        licences(tmp, run)
        mods(tmp, run)
        options(tmp, run)
        content(tmp, run)
        start_values(tmp, run)
        area(run)
        away(run)
        online(tmp, run)
        touch(tmp, run)
        start_picture(run)
        fetching(tmp, run)
        extras(tmp, run)
    print("%d failed" % len(FAILED) if FAILED else "all passed")
    return bool(FAILED)


def settings(tmp, run):
    rows = json.loads(run("list"))
    keys = {k for row in rows for k in row[0]}
    check(keys | set(NOT_ON_A_PHONE) == set(G.SETTINGS) | NOT_ON_THE_PC_PAGE,
          "every PC setting is on the phone's page or named as left out: %s" % sorted(
              (keys | set(NOT_ON_A_PHONE)) ^ (set(G.SETTINGS) | NOT_ON_THE_PC_PAGE)))
    check(not keys & set(NOT_ON_A_PHONE), "none is in both")

    # every choice, written by the app: valid TOML, the right kind of value, and one the PC's page takes
    folder = os.path.join(tmp, "all")
    os.makedirs(folder)
    run("all", folder)
    bad = []
    for names, values, text, standard in rows:
        if standard not in values:
            bad.append("%s: its standard value is no choice" % names[0])
        for n, value in enumerate(values):
            with open(os.path.join(folder, "%s.%d.toml" % (names[0], n)), "rb") as f:
                data = tomllib.load(f)
            for key in names:
                v = at(data, key)
                if isinstance(v, str) != text or str(v).lower() != value:
                    if not (text and v == value):
                        bad.append("%s = %r, not %s" % (key, v, value))
                if key in G.SETTINGS:
                    try:
                        G._coerce(G.SETTINGS[key], v)
                    except G.SettingsError as e:
                        bad.append(str(e))
    check(not bad, "every choice is a value the PC's page takes %s" % bad)

    # a file with comments, other lines, a setting written twice and one in the flat form
    path = os.path.join(tmp, "harmonyrecomp.toml")
    before = ('# mine\n"gpu.vsync" = true\n\n[gpu]\nvblank_rate = 60.0 # rate\nresolution_scale_x = 1\n\n[gpu.xenos]\n'
              'present_filter = "bilinear"\n\n[app]\nother = "a = b"\n')
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(before)
    check(run("get", path, "gpu.vsync", "gpu.vblank_rate", "gpu.xenos.present_sharpness").split() ==
          ["0|true|true", "1|60.0|true", "1|0.2|false"], "values read: flat form, comment behind the value, standard")
    run("set", path, "gpu.vsync", "1", "gpu.vblank_rate", "2", "gpu.resolution_scale_x", "1",
        "gpu.xenos.present_filter", "3", "harmony.aspect_ratio", "2", "remap.a", "1")
    with open(path, encoding="utf-8") as f:
        text = f.read()
    d = tomllib.loads(text)
    check(d["gpu.vsync"] is False and d["gpu"]["vblank_rate"] == 120 and d["gpu"]["resolution_scale_x"] == 2
          and d["gpu"]["resolution_scale_y"] == 2 and d["gpu"]["xenos"]["present_filter"] == "fsr1"
          and d["harmony"]["aspect_ratio"] == "16:10" and d["remap"]["a"] == "B", "values written")
    check(text.startswith("# mine\n") and d["app"]["other"] == "a = b" and not os.path.exists(path + ".new"),
          "the other lines stay, no file left behind")
    check(run("get", path, "gpu.xenos.present_sharpness").strip() == "1|0.2|true", "FSR sharpness shows with FSR")
    for rate in ("", "vblank_rate = 0.0\n"):   # (the SDK: no rate means 60 with vsync and unlimited without)
        with open(path, "w", encoding="utf-8") as f:
            f.write("[gpu]\nvsync = true\n" + rate)
        check(run("get", path, "gpu.vblank_rate").startswith("1|60|"), "no rate, vsync on: 60")
        run("set", path, "gpu.vsync", "1")
        with open(path, "rb") as f:
            check(tomllib.load(f)["gpu"] == {"vsync": False, "vblank_rate": 60}, "vsync off keeps the game at 60")
        with open(path, "w", encoding="utf-8") as f:
            f.write("[gpu]\nvsync = false\n" + rate)
        check(run("get", path, "gpu.vblank_rate").startswith("3|1000|"), "no rate, vsync off already: shown as unlimited")
    with open(path, "w", encoding="utf-8") as f:
        f.write("[gpu]\nvblank_rate = 144.0\n")
    check(run("get", path, "gpu.vblank_rate").strip() == "-1|144.0|true", "a value the page doesn't offer is left as it is")
    with open(path, "w", encoding="utf-8") as f:
        f.write('[gpu]\nvblank_rate = 144.0\n[gpu.xenos]\npresent_sharpness = 0.4\n[harmony]\naspect_ratio = "2400x1080"\ncamera_area = "behind"\n')
    check(run("named", path, "gpu.vblank_rate", "gpu.xenos.present_sharpness", "harmony.aspect_ratio", "gpu.vsync").split() ==
          ["144", "0.4", "2400x1080", "On", "true"], "shown: 144 without .0, other values whole; the picture goes behind the camera")
    run("set", path, "harmony.camera_area", "0")
    check(run("named", path).strip() == run("named", path + ".gone").strip() == "false", "bars beside the camera: chosen, or no file")


def content(tmp, run):
    app = os.path.join(tmp, "content")
    os.makedirs(os.path.join(app, "modloader", "hodmods"))
    check(run("content", app) == "progress|null\nshare|-1000\n", "no chapters and no music yet")
    for name in ("shapes", "other"):
        with zipfile.ZipFile(os.path.join(app, "modloader", "hodmods", name + ".hodmod"), "w") as z:
            z.writestr("hodmod.json", json.dumps({"id": name, "uuid": "U-" + name, "title": name, "version": 1, "format_version": 2}))
    with open(os.path.join(app, "modloader", "hodmods.json"), "w") as f:
        json.dump({"shapes": {"enabled": True}}, f)
    needs = [{"id": "shapes", "uuid": "", "title": "Shapes"}, {"id": "", "uuid": "u-other", "title": "Other"}]
    with open(os.path.join(app, "modloader", "content.json"), "w", encoding="utf-8") as f:
        json.dump({"chapters": [{"id": "a", "title": "One", "author": "me", "chapter": 12, "on": True, "problem": "", "needs": needs},
                                {"id": "b", "title": "Two", "chapter": 0, "on": False, "problem": "why", "needs": needs[:1]}],
                   "music": [{"id": "c", "title": "Songs", "tracks": 3, "on": True, "problem": "", "rom": ""}]}, f)
    with open(os.path.join(app, "modloader", "progress.json"), "w") as f:
        json.dump({"done": 1, "whole": 4, "what": "x", "part": 1, "parts": 2}, f)
    out = run("content", app, "A.HODMOD", "a.hodchapter", "a.hodlist", "a.hodenemy", "a.hodlevel.zip", "a.zip").splitlines()
    check(out.pop(4) == "share|375", "the bar: a whole step and half of the next")
    check(out[:4] == ["chapter|a|One|12|true||It needs Other: turn it on under Mods.", "chapter|b|Two|0|false|why|null",
                      "music|c|Songs|3|true||", "progress|2 of 4: x"], "chapters, music and progress as the Mod Loader wrote them %s" % out[:4])
    check([x.split("|")[1] + str(x.endswith("|null")) for x in out[4:]] == ["trueTrue"] * 3 + ["trueFalse"] * 2 + ["falseFalse"],
          "which files of a folder can be added")
    import phone_content   # (the page and the Mod Loader know the same kinds)
    known = {e: run("content", app, "x" + e).splitlines()[-1].endswith("|null") for e in list(phone_content.EXTENSIONS) + [".hodlevel.zip"]}
    check({e for e, add in known.items() if not add} == {e for e, k in phone_content.EXTENSIONS.items() if k in phone_content.NOT_HERE}
          | {".hodlevel.zip"}, "the same kinds as phone_content.py")


def fetching(tmp, run):
    """ModFetch.java: what the app gets from GitHub for the page of newer versions, from a server made here."""
    import http.server
    import threading
    asked = []

    class Server(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            asked.append((self.path, self.headers.get("X-Test")))
            what = self.path.rsplit("/", 1)[1]
            to = {"on": "https://b.test/file", "off": "https://c.test/file", "plain": "http://b.test/file", "round": "https://a.test/round"}.get(what)
            if to:
                self.send_response(302)
                self.send_header("Location", to)
            elif what in ("404", "403"):
                self.send_response(int(what))
                self.send_header("X-RateLimit-Remaining", "0")
            else:
                self.send_response(200)
                self.send_header("Content-Length", "200000" if what == "short" else "100000")
            self.end_headers()
            if what in ("file", "short"):
                self.wfile.write(b"x" * 100000)

        def log_message(self, *a):
            pass
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Server)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    port, to = str(server.server_port), os.path.join(tmp, "got.hodmod")

    def get(url, file="-", most=1 << 20, stop=-1):
        return json.loads(run("fetch", port, file, str(most), str(stop), url, "a.test", "b.test"))
    try:
        r = get("https://a.test/file", to)
        check(r["status"] == 200 and r["file"] == to and os.path.getsize(to) == 100000 and asked[-1][1] == "yes", "a file, with the headers that were asked for")
        os.remove(to)
        r = get("https://a.test/on")
        check(r.get("body") == "x" * 100000 and asked[-1][0] == "/b.test/file", "sent on to a host that may")
        count = len(asked)
        check(get("https://a.test/off", to) == {"elsewhere": "https://c.test/file"} and get("https://a.test/plain", to) == {"elsewhere": "http://b.test/file"}
              and len(asked) == count + 2 and not os.path.exists(to), "never to another host or without encryption: that one isn't asked")
        check(get("http://a.test/file") == {"elsewhere": "http://a.test/file"} and len(asked) == count + 2, "nor the first time")
        check("elsewhere" in get("https://a.test/round") and len(asked) < count + 12, "round and round: it ends")
        check(get("https://a.test/404") == {"status": 404, "headers": {"X-RateLimit-Remaining": "0"}}, "an error with what GitHub says of its limit")
        check("error" in get("https://a.test/short", to) and not os.path.exists(to), "broken off: no file stays")
        check(get("https://a.test/file", to, stop=1000) is None and not os.path.exists(to), "stopped: no file stays")
        check(len(get("https://a.test/file", most=500)["body"]) == 501, "too long: one byte more than allowed, so that it is seen")
        r = json.loads(run("fetch_all", port, "https://a.test/404", "https://a.test/403", "https://a.test/file"))
        check(list(r) == ["https://a.test/404", "https://a.test/403"], "after GitHub's limit nothing more is asked")
    finally:
        server.shutdown()
    check(json.loads(run("fetch", port, "-", "10", "-1", "https://a.test/file", "a.test")).get("error"), "no connection: said")


def extras(tmp, run):
    """The words of the pages of ExtrasActivity.java for phone_extras.py's answers (Extras.java)."""
    path = os.path.join(tmp, "extras.json")
    asset = {"name": "a.hodmod", "api": "https://api.github.com/x", "size": 1300000}
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"profiles": [{"mods": [{"title": "One", "state": "here"}, {"title": "Two", "state": "missing"}, {"title": "Three", "state": "cant", "why": "it needs DLC"}]}, {"mods": []}],
                   "pairs": [{"titles": ["A", "B"], "refused": True, "items": [{"label": "game file", "what": "x.dat", "winner": None}, {"label": "item", "what": "y", "winner": "A"}]}],
                   "refused": 1, "versions": [{"id": "a", "title": "A", "version": 2, "published": True}, {"id": "b", "title": "B", "version": 1, "published": False},
                                              {"id": "c", "title": "C", "version": 1, "published": True}],
                   "results": {"a": {"state": "update", "latest": "v3", "message": "update available: v3", "asset": asset}, "c": {"state": "update", "latest": "v2", "message": "x", "asset": None}},
                   "order": ["u2", "gone"], "characters": [{"uuid": "u1", "name": "Soma", "official": True}, {"uuid": "u2", "name": "New", "official": False}],
                   "tracks": [{"cue": "BGM_1", "title": "Song", "group": "Game"}]}, f)
    r = json.loads(run("extras", path))
    check(r["profiles"] == ["One.\nTwo: not on this device. Add the mod again, and the profile turns it on.\nThree: It needs DLC.", "No mods."], "profiles %s" % r["profiles"])
    check(r["overlaps"] == "1 pair of mods change the same things, and 1 can't be on together." and r["pairs"][0].count("Who wins: ") == 2 and "not decided" in r["pairs"][0], "overlaps %s" % r)
    check(r["versions"] == [["Version 2. Update available: v3.", "Get v3 of A (1.2 MB)"], ["Version 1. It doesn't say where newer versions are.", None], ["Version 1. X.", None]],
          "newer versions %s" % r["versions"])
    check(r["order"] == [["u2", "New", "From a mod"], ["gone", "gone", "Not installed"], ["u1", "Soma", ""]], "the order as the PC's page shows it %s" % r["order"])
    check(r["tracks"] == ["The level's own music", "Game: Song"] and r["cues"] == ["", "BGM_1"] and r["picked"][:2] == r["tracks"] and "no such track" in r["picked"][2], "the tracks")


def licences(tmp, run):
    """The page "About and licences" reads what app_licenses.py writes, and a long text comes whole, in pieces."""
    path, long = os.path.join(tmp, "index.json"), os.path.join(tmp, "long.txt")
    parts = [{"name": "One \u00e9", "what": "w", "licence": "GPL 3 or later", "address": "", "file": "one.txt", "source": True},
             {"name": "Two", "what": "w", "licence": "MIT", "address": "https://example.org", "file": "two.txt", "source": False}]
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"version": "1.2.3", "rexglue": "0.15.0", "source": "https://example.org/s", "parts": parts, "terms": 3,
                   "texts": [{"name": "Terms", "file": "terms.txt"}]}, f, ensure_ascii=False)
    text = "".join("line %d of a licence\n%s" % (n, "\n" if n % 7 == 0 else "") for n in range(2000)) + "x" * 9000
    with open(long, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    said = json.loads(run("licences", path, long))
    check(said["about"].startswith("Version 1.2.3 [ReXGlue 0.15.0]") and "(One \u00e9)" in said["about"] and "https://example.org/s" in said["about"], "the page names version and source")
    check(said["files"] == ["one.txt", "two.txt"], "every part has its text")
    check(said["texts"] == ["Terms|terms.txt"], "the page has the Terms of Service")
    check(said["terms"] == 3 and said["accepted"] == [0, 12, 0], "the terms' number, and the one accepted here: none, kept, a damaged file is none")
    check(max(map(len, said["pieces"])) <= 4000 and len(said["pieces"]) > 5
          and "".join("".join(said["pieces"]).split()) == "".join(text.split()), "a long text comes whole, in pieces")
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"version": "1", "source": "", "parts": parts}, f)
    said = json.loads(run("licences", path, long))
    check(said["about"].startswith("Version 1\n") and "test version" in said["about"], "a test app says that it is one")
    check(said["terms"] == 0, "a list without terms asks for none")


def mods(tmp, run):
    app = os.path.join(tmp, "app")
    folder = os.path.join(app, "modloader", "hodmods")
    state = os.path.join(app, "modloader", "hodmods.json")
    check(run("mods", app) == "", "no mods folder: an empty list")
    os.makedirs(folder)

    def make(name, **m):
        with zipfile.ZipFile(os.path.join(folder, name + ".hodmod"), "w") as z:
            z.writestr("hodmod.json", json.dumps(dict({"id": name, "uuid": "u-" + name, "title": name.title(),
                                                       "version": 1, "format_version": 2}, **m)))
    make("a")
    make("b", depends=[{"uuid": "u-a", "name": "A", "min_version": 1}])
    make("c", conflicts_with=[{"uuid": "u-a", "name": "A"}])
    make("d", depends=[{"uuid": "u-gone", "name": "Gone", "min_version": 1}])
    make("e", enemy_kit={"package": "x"})   # (named by the Mod Loader, below)
    make("f", depends=[{"uuid": "u-a", "min_version": 2, "optional": True}])
    make("g", id="a")
    make("h", format_version=2, characters=[{"id": "x"}])
    make("i", characters=[{"uuid": "x"}])
    make("j", characters=[{"uuid": "x"}], behaviour={"characters": {"x": {"host": "yoko"}}})
    make("m", format_version=1)
    make("l", format_version=2, characters=[{"id": "game:character/soma", "equips": {"items": ["x"]}}])
    with open(os.path.join(folder, "k.hodmod"), "wb") as f:
        f.write(b"no zip")
    check([x.split("|")[1] for x in run("mods", app).splitlines() if x.split("|")[3] not in ("null", "Another file here is the same mod (A).")] == ["k"],
          "new enemies and characters can be turned on as long as the Mod Loader says nothing against them")
    with open(os.path.join(app, "modloader", "problems.json"), "w", encoding="utf-8") as f:
        json.dump({"e": "its enemy Bat needs compiled code"}, f)
    with open(state, "w", encoding="utf-8") as f:
        json.dump({"a": {"enabled": False, "options": {"x": "\u00e9\n"}, "order": 3}, "gone": {"enabled": True, "z": 1.5}}, f)

    def lines(*args):
        return [x.split("|") for x in run("mods", app, *args).splitlines()]
    got = {x[1]: x for x in lines() if x[1] != "null"}
    check(list(got)[0] == "a" and got["a"][2] == "false", "the saved order first")
    check([k for k, x in got.items() if x[3] != "null"] == ["e", "k"], "what the Mod Loader found and a broken file are named")
    check([x[3] for x in lines() if x[1] == "null"] == ["Another file here is the same mod (A)."], "a second file of one mod")
    out = lines("on", "b", "on", "a", "on", "b", "on", "c", "on", "d", "on", "e", "on", "f")
    check([x[1] for x in out if x[0] == "refused"] == [
        "It needs A: turn that on first.", "It can't be on together with A.", "It needs Gone, which isn't installed.",
        "its enemy Bat needs compiled code",
        "It doesn't work with the version of A that is installed."], "what can't be on is refused with its reason")
    check({x[1] for x in out if x[0] == "mod" and x[2] == "true"} == {"a", "b"}, "a and b are on")
    out = lines("off", "a")
    check(out[0] == ["also", "B"] and not [x for x in out if x[0] == "mod" and x[2] == "true"], "b goes off with a")
    games = os.path.join(app, "modloader", "own_games.json")   # (phone_games.py writes it: a mod made from the player's own copy of a game)
    for here, required, want in ((False, True, "It needs your own copy of Another Game: what it takes from it is made on this device."),
                                 (True, True, "Its files are still to be made from your copy of Another Game."), (False, False, None)):
        with open(games, "w", encoding="utf-8") as f:
            json.dump({"a": {"name": "Another Game", "source": "x", "required": required, "here": here}}, f)
        out = lines("on", "a")
        check([x[1] for x in out if x[0] == "refused"] == ([want] if want else []) and any(x[1] == "a" and x[2] == str(not want).lower() for x in out if x[0] == "mod"),
              "its files from another game: %s" % (want or "it can be on without them"))
    with open(games, "w", encoding="utf-8") as f:   # (a mod whose enemies are drawn from the player's ROM: it can be on, and says what they need)
        json.dump({"a": {"name": "Another Game", "source": "enemies ABCD", "required": False, "here": False, "text": "Levels with its enemy Bat need it."}}, f)
    out = lines("on", "a")
    check(not [x for x in out if x[0] == "refused"] and any(x[1] == "a" and x[2] == "true" for x in out if x[0] == "mod")
          and [x[1:] for x in out if x[0] == "text"] == [["a", "Levels with its enemy Bat need it."]], "a mod with enemies from another game can be on without the copy, and its words are read")
    lines("off", "a")
    os.remove(games)
    order = [x[1] for x in lines("down", "a", "up", "d") if x[0] == "mod" and x[1] != "null"]
    check(order[:4] == ["b", "a", "d", "c"], "order: %s" % order)
    with open(state, encoding="utf-8") as f:
        kept = json.load(f)
    check(kept["a"] == {"enabled": False, "options": {"x": "\u00e9\n"}, "order": 1} and kept["gone"] == {"enabled": True, "z": 1.5},
          "options and mods that aren't here stay in hodmods.json; order is a whole number as the PC wants it")
    ours = os.path.join(app, "ours")   # (the mods that come with the app)
    os.makedirs(ours)
    make("o2", id="p", uuid="u-p", version=3)   # (an older copy of the app's own p)
    for name, version in (("a", 0), ("o", 1), ("p", 3)):
        with zipfile.ZipFile(os.path.join(ours, name + ".hodmod"), "w") as z:
            z.writestr("hodmod.json", json.dumps({"id": name, "uuid": "u-" + name, "title": name, "version": version, "format_version": 1}))
    out = {x[1]: x for x in lines("on", "o") if x[0] == "mod"}
    check(out["o"][2:] == ["true", "null", "true"] and out["a"][4] == "false" and out["p"][4] == "true",
          "the app's own mods are in the list; an added one is used only as a newer version")
    # the mods that are part of OpenHoD: the app's own, one added by hand, one with only an id; whatever is stored about them
    shape, heap = own_mods.LEVELS, own_mods.HEAP
    make("shapes-by-hand", id="collision-shapes", uuid=shape.upper(), title="Shapes")
    make("noid", id="pad-message-box", uuid="", title="Pad")
    make("other", id="sound-heap", uuid="u-another", title="Another")   # (its uuid is another mod's: not ours)
    make("needs", depends=[{"uuid": shape, "name": "Shapes", "min_version": 1}])
    with zipfile.ZipFile(os.path.join(ours, "shapes.hodmod"), "w") as z:
        z.writestr("hodmod.json", json.dumps({"id": "collision-shapes", "uuid": shape, "title": "Shapes", "version": 9}))
    with open(state, encoding="utf-8") as f:
        kept = json.load(f)
    kept["collision-shapes"] = {"enabled": True, "order": 0}
    with open(state, "w", encoding="utf-8") as f:
        json.dump(kept, f)
    before = [x for x in lines()]
    check({"collision-shapes", "pad-message-box"} <= {x[1] for x in before if x[0] == "mod"}, "a game they are not part of: they are mods")
    with open(os.path.join(app, "modloader", "built_in.json"), "w", encoding="utf-8") as f:
        json.dump(sorted([shape, heap, own_mods.PAD, *own_mods.IDS]), f)
    out = lines("on", "needs")
    check(sorted(x[1] for x in out if x[0] == "part") == ["Pad", "Shapes"], "part of OpenHoD: named once each")
    left = {x[1]: x for x in out if x[0] == "mod"}
    check(not {"collision-shapes", "pad-message-box"} & set(left) and "sound-heap" in left, "... and not in the list; another mod with such an id stays")
    check(left["needs"][2] == "true", "a mod that needs one can be turned on")
    with open(state, encoding="utf-8") as f:
        check(json.load(f)["collision-shapes"] == {"enabled": True, "order": 0}, "what was stored about them stays as it is")
    os.remove(os.path.join(app, "modloader", "built_in.json"))
    with open(state, "w", encoding="utf-8") as f:
        f.write("[1,")
    try:
        run("mods", app, "on", "a")
        check(False, "a damaged hodmods.json is not written over")
    except subprocess.CalledProcessError:
        with open(state, encoding="utf-8") as f:
            check(f.read() == "[1,", "a damaged hodmods.json is not written over")


def options(tmp, run):
    """A mod's options (OptionsActivity.java): from what phone.py writes about the real mods, and read back as the PC reads them."""
    import make_hodmods
    from hodlib import hodmod
    from modloader import phone
    app = os.path.join(tmp, "options")
    loader = os.path.join(app, "modloader")
    state = os.path.join(loader, "hodmods.json")
    os.makedirs(os.path.join(loader, "hodmods"))
    overlay = make_hodmods.hitbox_overlay_manifest([])
    other = {"id": "other", "uuid": "u-o", "title": "Other", "version": 1, "format_version": 1, "options": [
        {"id": "speed", "label": "Speed", "choices": [{"value": str(n), "label": "x%d" % n} for n in (1, 2, 3)], "default": "2"},
        {"id": "side", "choices": [{"value": "LEFT"}, {"value": "RIGHT"}], "default": "LEFT"}]}
    for m in (overlay, other, {"id": "none", "title": "None", "version": 1, "format_version": 1}):
        with zipfile.ZipFile(os.path.join(loader, "hodmods", m["id"] + ".hodmod"), "w") as z:
            z.writestr("hodmod.json", json.dumps(m))

    def lines(*args):
        return [x.split("|") for x in run("options", app, *args).splitlines()]

    def kept():
        with open(state, encoding="utf-8") as f:
            return json.load(f)
    check(lines("hitbox-overlay") == [], "before the Mod Loader has said anything there are no options")

    class Listed:   # (what phone._mods asks of modloader.py)
        class HODMODS:
            @staticmethod
            def list(_cfg):
                return [{"id": m["id"], "title": m["title"], "status": "compatible", "options": m.get("options") or []} for m in (overlay, other)] + [
                    {"id": "none", "title": "None", "status": "compatible", "options": []}]
    before = os.environ.get("HOD_LOADER_DATA")
    os.environ["HOD_LOADER_DATA"] = loader
    try:
        phone._mods(Listed, {})
    finally:
        os.environ.pop("HOD_LOADER_DATA") if before is None else os.environ.update(HOD_LOADER_DATA=before)
    got = {x[0]: x for x in lines("hitbox-overlay")}
    check(list(got) == [o["id"] for o in overlay["options"]], "every option of the Hitbox overlay, in the PC's order")
    check(all(x[2] == x[3] for x in got.values()) and got["colors"][1:3] == ["Colours", "Standard"], "nothing chosen yet: the defaults, by their names")
    check({k for k, x in got.items() if x[4] == "true"} == {"key_all", "key_hit", "key_hurt", "key_cells", "key_ai"}, "the options that choose a key are marked")
    check([x[4] for x in lines("other")] == ["false", "false"] and lines("none") == [], "numbers and directions are not taken for keys; a mod without options has none")
    with open(state, "w", encoding="utf-8") as f:
        json.dump({"hitbox-overlay": {"enabled": True, "options": {"later": "x", "fill": "gone", "line": "3"}, "order": 0, "z": [1]}, "gone": {"options": {"a": "b"}}}, f)
    got = {x[0]: x[2] for x in lines("hitbox-overlay")}
    check(got["line"] == "Thick" and got["fill"] == "Outline and see-through fill", "a choice made before counts; one the mod no longer has is the default")
    os.path.exists(os.path.join(loader, "changed")) and os.remove(os.path.join(loader, "changed"))
    got = {x[0]: x[2] for x in lines("hitbox-overlay", "colors", "2", "start", "3")}
    check(got["colors"] == "Colour-blind safe" and got["start"].startswith("Hidden; holding"), "two options changed")
    now = kept()
    check(now["hitbox-overlay"]["options"] == {"later": "x", "fill": "gone", "line": "3", "colors": "colorblind", "start": "hidden_pad"} and now["hitbox-overlay"]["enabled"] is True
          and now["hitbox-overlay"]["z"] == [1] and now["gone"] == {"options": {"a": "b"}}, "kept where the PC keeps them; what the page doesn't know stays")
    check(os.path.exists(os.path.join(loader, "changed")), "the mods are prepared again before the next start")

    def pc():   # (hodmod.Patch.option_values, on the manifest alone)
        return hodmod.Patch.option_values(type("P", (), {"m": overlay})(), kept()["hitbox-overlay"]["options"])
    check(pc()["colors"] == "colorblind" and pc()["start"] == "hidden_pad" and pc()["fill"] == "outline_fill" and pc()["key_all"] == "F8", "the PC's reader takes the same choices")
    got = lines("hitbox-overlay", "defaults", "-")
    check(all(x[2] == x[3] for x in got) and kept()["hitbox-overlay"]["options"] == {"later": "x"} and pc()["start"] == "shown", "back to the defaults")
    check([x[2] for x in lines("other", "speed", "2")] == ["x3", "LEFT"] and kept()["other"]["options"] == {"speed": "3"}, "another mod's, which had no entry")

    def start(*ids):
        with open(os.path.join(loader, "start.json"), "w", encoding="utf-8") as f:
            json.dump({"env": {}, "mods": list(ids)}, f)

    def keys():
        return [x.split("|") for x in run("keys", app).splitlines()]
    check(keys() == [], "nothing was prepared: no keys")
    start("other", "hitbox-overlay")
    check(keys() == [["F8", "F8", "everything on/off"], ["F5", "F5", "hitboxes"], ["F9", "F9", "hurtboxes"], ["F1", "F1", "collision"], ["END", "End", "AI view"]],
          "the keys of the mod that is on, with what they do: %s" % keys())
    places = [c["value"] for c in overlay["options"][0]["choices"]]
    run("options", app, "hitbox-overlay", "key_all", str(places.index("PAGEUP")), "key_hit", str(places.index("off")), "key_cells", str(places.index("F9")))
    check(keys() == [["PAGEUP", "Page Up", "everything on/off"], ["F9", "F9", "hurtboxes, collision"], ["END", "End", "AI view"]],
          "as the player set them: another key, none, and one for two things")
    start("other")
    check(keys() == [], "no such mod in the start: no keys")


def start_values(tmp, run):
    app = os.path.join(tmp, "start")
    data = os.path.join(app, "modloader")
    os.makedirs(data)

    def put(text, name="start.json"):
        with open(os.path.join(data, name), "w", encoding="utf-8") as f:
            f.write(text)
    check(run("start", app, "v1") == run("start", app, "") and run("start", app, "v1").split() == ["stale|false"],
          "nothing was ever prepared: the game starts as it is")
    put(json.dumps({"env": {"HOD_BEHAVIOUR": "a,b", "HOD_FEATURE_DATA": "/data/x y"}, "mods": ["a", "b"], "build": "v1"}))
    check(run("start", app, "v1").splitlines() == ["stale|false", "HOD_BEHAVIOUR|a,b", "HOD_FEATURE_DATA|/data/x y"], "the values are read")
    check(run("start", app, "v2").startswith("stale|true"), "another version of the app prepares again")
    put("1", "changed")
    check(run("start", app, "v1").startswith("stale|true"), "a change to the mods prepares again")
    os.remove(os.path.join(data, "changed"))
    put('{"env": {"LD_PRELOAD": "x"}, "build": "v1"}')
    check("refused|" in run("start", app, "v1"), "a value that isn't the game's is refused")
    put('{"env": ')
    check(run("start", app, "v1").splitlines()[0] == "stale|true", "a damaged file prepares again")


def online(tmp, run):
    """The game's lines about its room (F7_ONLINE.md section 9, item 3) and what the player reads of them (OnlineState.java)."""
    path = os.path.join(tmp, "lines.txt")

    def lines(*all_):
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write("".join((x if isinstance(x, str) else json.dumps(x)) + "\n" for x in all_))
        return json.loads(run("online", path))

    def room(state, **more):
        return {"online": dict({"mode": "ip-host", "state": state, "port": 47661, "members": []}, **more)}
    me, other = {"name": "Tel", "host": True, "self": True}, {"name": "T\u00e9o", "host": False, "self": False}
    join = "192.168.1.5:47661#ABCDEFGHIJKLMNOPQRSTUVWXY2"
    r = lines(room("starting"), room("listening", join=join, lan=True, members=[me]), {"notice": "Players outside your network need UDP port 47661 forwarded."})
    check(r["shown"] == ["Players outside your network need UDP port 47661 forwarded."] and r["invite"].endswith("\n" + join) and r["join"] == join and r["kept"] is None,
          "a host is given the direct code to send")
    r = lines(room("listening", join=join, members=[me]), room("in", join=join, members=[me, other]), {"refused": "Ann: wrong join key"})
    check(r["invite"] is None and r["summary"] == "2 players: Tel, T\u00e9o" and r["shown"] == ["Not let in: Ann: wrong join key"], "until somebody is in; who was refused is said")
    r = lines(room("joining"), room("in", members=[dict(me, host=False), dict(other, host=True)]), room("in", members=[dict(me, host=False), dict(other, host=True)]))
    check(r["shown"] == ["You are in the room of T\u00e9o."] and r["invite"] is None and r["kept"] is None, "who joins is told once: %s" % r["shown"])
    code = "K7QM-4XTR-9BHD"
    r = lines(room("listening", mode="code-host", join=code, members=[me]))
    check("Tap here to send" in r["invite"] and code not in r["invite"] and r["join"] == code and "room code" in r["summary"], "a host with a room code: %s" % r)
    r = lines(room("joining", mode="code-join"), room("in", mode="code-join", join=code, members=[dict(me, host=False), dict(other, host=True)]))
    check(r["shown"] == ["You are in the room of T\u00e9o."] and r["join"] == "", "who joined by it is a guest: %s" % r)
    said = [run("typed", t, c).strip() for t, c in ((code, "-"), (" k7qm4xtr9bhd", "limit"), (code, "too_old"), ("109775240000000001", "-"), (join, "-"), ("hello", "-"), ("", "-"), (code, "not_ready"))]
    check(said[0] == said[1] and "No player sees" in said[0] and "update the app" in said[2] and "can't join Steam rooms" in said[3] and "will see your IP" in said[4]
          and "Copy the whole code" in said[5] and said[6] == "" and "not ready yet" in said[7], "what stands under the field: %s" % said)
    down = [run("down", json.dumps(v)).strip() for v in (None, {"word": "", "until": 0}, {"word": "not_ready", "until": 0}, {"word": "down", "until": 0},
                                                         {"word": "limit", "until": 4102488000}, {"word": "limit", "until": 0},
                                                         {"word": "limit", "until": int(time.time()) + 3 * 3600})]
    check(down[:2] == ["", ""] and "not ready yet" in down[2] and "right now" in down[3] and "2100" in down[4] and down[5] == down[3] and ":" in down[6] and str(time.localtime().tm_year) not in down[6], "why room codes can't be used: %s" % down)
    why, mods = "You can't join: your game mods are not the host's. Turn on: Spitters.", "modmatch 1\n11111111-2222-3333-4444-555555555555 0123456789abcdef\tGr\u00f6\u00dfer\t3\t\n"
    r = lines(room("joining"), {"notice": why}, room("failed", error=why), {"mods_differ": mods})
    check(r["shown"][0] == why and len(r["shown"]) == 2 and "Play online" in r["shown"][1], "a refusal for game mods is said once, with what to do: %s" % r["shown"])
    check(json.loads(r["kept"]) == {"text": why, "mods": mods}, "and the host's list is kept for the page as it came")
    r = lines(room("in", members=[me, other]), room("failed", error="the link to the host was lost"))
    check(r["shown"][-1] == "the link to the host was lost" and r["summary"] == r["shown"][-1] and json.loads(r["kept"]) == {"text": r["shown"][-1]}, "a lost room is said")
    lost, gone = {"notice": "Lost the link to the host."}, "the link to the host was lost"
    r = lines(room("in", members=[me, other]), room("failed", error=gone, members=[me, other]), lost, room("failed", error=gone, members=[me]), lost)
    check(r["shown"][1:] == [gone], "and only once, though the game says it as its state, as a notice and as its state again: %s" % r["shown"])
    r = lines(room("in", members=[me, other]), lost, room("failed", error=gone), {"notice": "You left the room."}, room("in", members=[me, other]), room("failed", error=gone))
    check(r["shown"][1:] == [lost["notice"], "You left the room.", r["shown"][0], gone], "the notice first, other news and a second loss: %s" % r["shown"])
    check(lines("not json", "[]", {"online": 5}, {"ctl": "a:b"})["shown"] == [], "other lines are left alone")


def area(run):
    """The picture beside or behind the camera (ScreenArea.java): the same in both directions, nothing covered."""
    def of(*rows):
        out = run("area", *[str(x) for row in rows for x in row]).splitlines()
        return [tuple(int(n) for n in line.split()) for line in out]
    check(of(("bars", 0, 0, 0, 0, 0), ("behind", 0, 0, 0, 0, 0)) == [(0,) * 6] * 2, "no cut-out, square corners: the whole screen")
    a, b, c, d = of(("bars", 136, 0, 0, 0, 0), ("bars", 0, 0, 136, 0, 0), ("behind", 136, 0, 0, 0, 0), ("behind", 0, 0, 136, 0, 0))
    check(a == b == (136, 0, 136, 0, 0, 0), "bars: both sides, the same when the phone is turned")
    check(c == d == (0, 0, 0, 0, 136, 0), "behind: no bars, the margin on both sides")
    check(of(("bars", 0, 90, 0, 0, 0), ("behind", 0, 90, 0, 30, 0)) == [(0, 90, 0, 0, 0, 0), (0, 0, 0, 0, 0, 90)],
          "a cut-out on the long side")
    check(of(("bars", 80, 0, 0, 0, 120))[0] == (120, 0, 120, 0, 0, 0), "the bars are as wide as the corners are round")
    wrong = []
    for behind in ("bars", "behind"):
        cuts = [(l, t, r, b, q) for l in (0, 20, 95, 300) for t in (0, 25, 200) for r in (0, 50) for b in (0, 40) for q in (0, 33, 100, 250)]
        for (l, t, r, b, q), (bl, bt, br, bb, x, y) in zip(cuts, of(*[(behind,) + c for c in cuts])):
            for side, end, bar_side, bar_end in ((l, t, bl, bt), (r, t, br, bt), (l, b, bl, bb), (r, b, br, bb)):
                in_x, in_y = bar_side + x, bar_end + y   # (a health bar's corner, from the screen's corner)
                round_ = in_x < q and in_y < q and (q - in_x) ** 2 + (q - in_y) ** 2 > q * q
                if in_x < side or in_y < end or round_ or x < 0 or y < 0:
                    wrong.append((behind, l, t, r, b, q))
    check(not wrong, "nothing at the margins is covered by a cut-out or a round corner %s" % wrong[:3])


def away(run):
    """When the game stands still, or goes on online without its sound (AwayState.java). Modes: 0 none, 1 it rings, 2 a call
    is spoken, 3 a voice chat."""
    def of(words, want, what):
        got = run("away", *words.split())
        check(got == want, "%s (%s)" % (what, got))
    of("0 hidden 0 seen", "0110", "another app or the lock button, and back")
    of("1 hidden 2 0 seen", "11110", "a call that is taken on its own screen: back only with the game's")
    of("1 0", "10", "a call that rings over the game and is refused")
    of("1 2 0", "110", "a call spoken over the game: until it ends")
    of("1 acted 2 acted 2", "11100", "a button while it rings says nothing; during the call the player plays on")
    of("1 3 0", "110", "a call of another app")
    of("3 2 3", "000", "a voice chat beside the game, or a call from before it: no call that came in")
    of("hidden acted", "10", "a button in the game: it is seen")


def start_picture(run):
    """The picture while the game starts (StartState.java): "answer ms" pairs -> per pair "from to line". """
    def of(words, want, what):
        got = run("startpicture", *words.split()).split("\n")[:-1]
        check(got == want, "%s (%s)" % (what, got))
    of("-1 0 -1 800 -1 1599", ["0.000 0.000 -", "0.350 0.650 -", "0.999 1.000 -"], "nothing to count: a piece moves through the bar")
    of("-1 5 0 100 500 200 999 300 -1 1600", ["0.000 0.004 -", "0.000 0.000 first", "0.000 0.500 first", "0.000 0.999 first", "0.000 0.000 first"],
       "the driver's work is counted: a real part, and its words stay")
    of("-1 0 -1 60000 -1 60001 3 60002", ["0.000 0.000 -", "0.350 0.650 -", "0.351 0.651 long", "0.000 0.003 first"],
       "a minute without anything new says so, until something comes")
    of("10 0 10 60001 11 60002", ["0.000 0.010 first", "0.000 0.010 long", "0.000 0.011 first"], "also while it counts")


UP, DOWN, LEFT, RIGHT, START, BACK, ZOOM, LB, RB, A, B, X, Y, LT, RT, KEYS = 1, 2, 4, 8, 0x10, 0x20, 0x80, 0x100, 0x200, 0x1000, 0x2000, 0x4000, 0x8000, 0x10000, 0x20000, 0x80000
# (screen, pixels in a mm): the AYN Thor, the Fold 4 folded and unfolded, a phone, a small phone, a tablet, split screen
SCREENS = {"Thor": (1920, 1080, 14.45), "folded": (2316, 904, 15.8), "unfolded": (2176, 1812, 14.7), "phone": (2400, 1080, 15.7),
           "small": (1280, 720, 12.6), "tablet": (2560, 1600, 10.8), "half": (1080, 1100, 15.7)}


def touch(tmp, run):
    """The buttons on the screen: their places, and what the fingers hold (TouchArea.java; ANDROID_TOUCH_CONTROLS.md)."""
    def on(screen, *words, layout="stage", move="stick", size=1.0, margins=(0, 0), places=""):
        w, h, mm = SCREENS[screen]
        r = json.loads(run("touch", str(w), str(h), *map(str, margins), str(mm), str(size), layout, move, places or " ", *words))
        r["at"] = {k: [float(x) for x in v[:4]] + [int(v[4])] for k, v in r["at"].items()}
        r["held"] = [int(x) if x.isdigit() else x for x in r["held"]]
        r["keys"] = [[float(x) for x in v] for v in r["keys"]]
        return r

    bad = []
    for screen, (w, h, mm) in SCREENS.items():
        for layout in ("stage:5", "menu", "menu+"):
            for size in (0.7, 1.0, 1.3):
                for mx, my in ((0, 0), (110, 0), (60, 40)):
                    r = on(screen, layout=layout, size=size, margins=(mx, my))
                    at = list(r["at"].items())
                    for i, (n, (x, y, rx, ry, _)) in enumerate(at):
                        if x - rx < mx - 0.01 or x + rx > w - mx + 0.01 or y - ry < my - 0.01 or y + ry > h - my + 0.01:
                            bad.append((screen, layout, size, n, "off the screen"))
                        if (layout == "stage:5" or n in ("LT", "RT")) and y - ry < h * 0.18 - 0.01:
                            bad.append((screen, layout, size, n, "over the health bars"))
                        for m, (x2, y2, rx2, ry2, _) in at[i + 1:]:   # (round ends)
                            a, b = min(rx, ry), min(rx2, ry2)
                            dx, dy = max(0, abs(x - x2) - (rx - a) - (rx2 - b)), max(0, abs(y - y2) - (ry - a) - (ry2 - b))
                            if (dx * dx + dy * dy) ** 0.5 < a + b:
                                bad.append((screen, layout, size, n, m))
    check(not bad, "on every screen no button is cut off, over the health bars or over another one %s" % bad[:4])

    bad = []
    for screen, (w, h, mm) in SCREENS.items():
        for size in (0.7, 1.0, 1.6):
            for mx, my in ((0, 0), (110, 0)):
                for count in (1, 2, 5, 9, 23):
                    r = on(screen, layout="stage:%d" % count, size=size, margins=(mx, my))
                    if len(r["keys"]) != count:
                        bad.append((screen, size, count, "missing"))
                    for i, (x, y, rx, ry) in enumerate(r["keys"]):
                        if x - rx < mx or x + rx > w - mx or y - ry < h * 0.18 - 0.01 or y + ry > r["at"]["BACK"][1] - r["at"]["BACK"][3]:
                            bad.append((screen, size, count, i, "off its place"))
                        if any(abs(x - x2) < rx + rx2 and abs(y - y2) < ry + ry2 for x2, y2, rx2, ry2 in r["keys"][i + 1:]):
                            bad.append((screen, size, count, i, "over another"))
    check(not bad, "the opened keys: all there, on the screen, below the health bars, above BACK and KEYS %s" % bad[:4])
    for screen, rows in (("folded", 1), ("Thor", 2), ("unfolded", 1)):
        r = on(screen, layout="stage:5")
        over = [n for n, (x, y, rx, ry, _) in r["at"].items() for x2, y2, rx2, ry2 in r["keys"] if abs(x - x2) < rx + rx2 and abs(y - y2) < ry + ry2]
        check(not over and len({y for _, y, _, _ in r["keys"]}) == rows, "%s: five keys in %d row(s), over no other button %s" % (screen, rows, over))
    five = on("Thor", layout="stage:5")["keys"]
    k0, k1 = ("%s,%s" % tuple(five[n][:2]) for n in (0, 1))
    t = on("Thor", "down,1," + k0, "down,1,KEYS,KEYS", "up,1", "down,1," + k0, "move,1," + k1, "down,2,A,A", "up,1", "up,2", "down,1," + k1, "clear", layout="stage:5")
    check(t["held"][1:] == [KEYS, 0, "0 key0", "0 key0", "%d key0" % A, A, 0, "0 key1", 0] and t["open"], "KEYS opens them; a key is held until its finger lifts, beside the pad's: %s" % t["held"])
    t = on("Thor", "down,1,KEYS,KEYS", "up,1", "down,1,KEYS,KEYS", "up,1", "down,1," + k0, layout="stage:5")
    check(not t["open"] and "key" not in str(t["held"]), "KEYS again closes them: %s" % t["held"])
    t = on("Thor", "down,1,BACK,BACK", "move,1,KEYS,KEYS", "up,1", layout="stage:5")
    check(not t["open"], "a finger that slides onto KEYS opens nothing")
    t = on("Thor", "down,1,A,A", "down,1,stick,stick", "down,1,KEYS,KEYS", "down,2," + k1, "up,2", layout="stage:5:alone")
    check(t["held"] == ["no", "no", KEYS, "%d key1" % KEYS, KEYS], "with a controller only KEYS and its keys are there: %s" % t["held"])
    check("KEYS" not in on("Thor")["at"] and "KEYS" not in on("Thor", layout="menu:5")["at"], "no keys, or a menu: no KEYS button")
    t = on("Thor", "drag,KEYS,-3,-20", layout="stage:5")
    check(t["places"] == "KEYS -3.0 -20.0" and on("Thor", places=t["places"])["places"] == t["places"], "KEYS is moved like the others, and keeps its place while it isn't there")
    bad, tried = [], 0
    for screen in SCREENS:
        for dx in range(-50, 51, 25):
            for dy in range(-6, -40, -8):
                for count in (5, 9):
                    r = on(screen, "down,1,KEYS,KEYS", "up,1", "down,1,KEYS,KEYS", layout="stage:%d" % count, places="KEYS %d %d" % (dx, dy))
                    kx, ky, krx, kry, _ = r["at"]["KEYS"]
                    if any(n != "KEYS" and abs(kx - x) < krx + rx and abs(ky - y) < kry + ry for n, (x, y, rx, ry, _) in r["at"].items()):
                        continue   # (put onto another button: that one may get the finger)
                    tried += 1
                    if r["open"] or r["held"] != [KEYS, 0, KEYS] or len(r["keys"]) != count:   # (each of the two taps hit it)
                        bad.append((screen, dx, dy, count))
    check(not bad and tried > 60, "wherever KEYS was put, it closes the keys again and they are all there (%d places) %s" % (tried, bad[:4]))

    t = on("Thor", "down,1,X,X", "move,1,X+4.1,X+4.1", "move,1,A,A", "move,1,A,A+30", "move,1,B,B", "up,1")
    check(t["held"] == [X, X | A, A, 0, B, 0], "a finger slides from X to A, both on the way, off and onto B: %s" % t["held"])
    t = on("Thor", "down,1,stick,stick", "down,2,A,A", "move,1,stick+8,stick", "down,3,X,X", "up,2", "up,1", "up,3")
    check(t["held"] == [0, A, A | RIGHT, A | RIGHT | X, RIGHT | X, X, 0], "three fingers, each its own: %s" % t["held"])
    t = on("Thor", "down,1,LT,LT", "down,2,RT,RT", "up,1", "up,2", "down,1,LB,LB", "down,2,BACK,BACK", "down,3,ZOOM,ZOOM", "down,4,START,START", "clear")
    check(t["held"] == [LT, LT | RT, RT, 0, LB, LB | BACK, LB | BACK | ZOOM, LB | BACK | ZOOM | START, 0], "LT held, then RT; the small ones; all let go: %s" % t["held"])
    eight = [(9, 0, RIGHT), (7, -7, RIGHT | UP), (0, -9, UP), (-7, -7, UP | LEFT), (-9, 0, LEFT), (-7, 7, LEFT | DOWN), (0, 9, DOWN), (7, 7, DOWN | RIGHT)]
    for move in ("stick", "dpad"):
        t = on("phone", "down,1,stick,stick", *["move,1,stick%+g,stick%+g" % (x, y) for x, y, _ in eight], move=move)
        check(t["held"] == [0] + [d for *_, d in eight], "the %s's eight directions: %s" % (move, t["held"]))
    # 22.5 degrees is the border between right and right-up: 20 and 26 degrees stay what they were, 30 doesn't
    import math
    def turn(*degrees):
        r = 14.7 * 9
        x, y = 300, 1500
        return on("unfolded", "down,1,%s,%s" % (x, y), *["move,1,%.2f,%.2f" % (x + r * math.cos(math.radians(d)), y - r * math.sin(math.radians(d))) for d in degrees])["held"][1:]
    check(turn(0, 26, 30, 20, 14) == [RIGHT, RIGHT, RIGHT | UP, RIGHT | UP, RIGHT], "a thumb on a border doesn't flicker: %s" % turn(0, 26, 30, 20, 14))
    t = on("Thor", "down,1,250,700", "move,1,275,700", "move,1,800,700", "move,1,760,700", "move,1,580,700", "up,1")
    check(t["held"] == [0, 0, RIGHT, RIGHT, LEFT, 0], "the stick is where the thumb is, rests in the middle and goes along: %s" % t["held"])
    edge = on("Thor", "down,1,40,1060", "move,1,75,1060")
    check(edge["held"] == [0, RIGHT], "a thumb that comes down at the edge begins at rest too: %s" % edge["held"])
    check(abs(float(t["stick"][0]) - t["at"]["stick"][0]) < 0.01, "and is back in its place afterwards")
    t = on("Thor", "down,1,960,540", "down,2,1000,300", "down,3,A,A", layout="stage")
    check(t["held"] == ["no", "no", A], "a touch beside them is the game's window's: %s" % t["held"])
    t = on("Thor", "down,1,stick+20,stick", "down,1,stick+9,stick", layout="menu")
    check(t["held"] == ["no", RIGHT], "in the menus the d-pad stays in its place and a tap on it moves at once: %s" % t["held"])
    check("LT" not in t["at"] and "START" in t["at"], "the menus' layout")
    t = on("Thor", "down,1,LT,LT", "down,2,RT,RT", "up,1", "up,2", layout="menu+")
    check(t["held"] == [LT, LT | RT, RT, 0], "a page with a long list has LT and RT: %s" % t["held"])
    w, u = 1920, float(t["unit"])
    check(t["at"]["LT"][0] - t["at"]["LT"][2] < 2 * u and w - t["at"]["RT"][0] - t["at"]["RT"][2] < 2 * u, "they stand at the edges, over the frame")
    lt, rt = ("%s,%s" % tuple(t["at"][n][:2]) for n in ("LT", "RT"))
    check(on("Thor", "down,1," + lt, "down,2," + rt, layout="menu")["held"] == ["no", "no"], "where they do nothing they are not there, and a touch goes on to the game")

    t = on("folded", "drag,A,-3,-4", "drag,START,500,0", "down,1,A,A")
    check(t["places"].startswith("A -3.0 -4.0;START ") and t["held"][2] == A, "a button is moved, and never off the screen: %s" % t["places"])
    again = on("folded", places=t["places"])
    check(abs(again["at"]["A"][0] - (on("folded")["at"]["A"][0] - 3 * float(again["unit"]))) < 0.5 and again["places"] == t["places"], "and stands there the next time")
    check(on("folded", places="A x 1;Q 1 1;B 1;;X NaN 1;Y 1e9 1")["places"] == "", "a file that was changed by hand does no harm")

    path, moved = os.path.join(tmp, "touch.toml"), os.path.join(tmp, "places.json")
    check(run("touch_set", path, moved, "1920", "1080").strip() == "auto|1.0|0.5|false|true|true||true|false", "no settings: automatic, gone with a controller")
    with open(path, "w") as f:
        f.write('[harmony]\ntouch_controls = "on"\ntouch_size = 9\ntouch_opacity = 0.75\ntouch_move = "dpad"\ntouch_tick = false\ntouch_keys = "off"\n')
    with open(moved, "w") as f:
        json.dump({"18": "A 1.0 2.0", "26": "B 1.0 1.0"}, f)
    check(run("touch_set", path, moved, "1920", "1080").strip() == "on|1.6|0.75|true|false|false|A 1.0 2.0|true|true", "the player's, within what works; the places of this screen's shape")
    run("touch_keep", moved, "1920", "1080", " ")
    run("touch_keep", moved, "2176", "1812", "LB 0.0 5.0")
    with open(moved) as f:
        check(json.load(f) == {"26": "B 1.0 1.0", "12": "LB 0.0 5.0"}, "moving them on one screen leaves the others' places, and a reset takes its own out")
    t = on("Thor", "down,1,ITEM,ITEM", "down,2,RT,RT", "up,1", "up,2")
    check(t["held"] == [0x40000, 0x40000 | RT, RT, 0] and t["at"]["ITEM"][1] < t["at"]["RT"][1], "ITEM above RT: %s" % t["held"])
    check(run("steps", "1", "0.7", "1.3", "0.9", "9").split() == ["31", "10", "43", "21", "44"], "bigger and smaller, one step of the list: %s" % run("steps", "1", "0.7", "1.3", "0.9", "9"))
    check(run("below", *"16:9 2176 1812 auto 2176 1812 16:9 1920 1080 21:9 1920 1080 4:3 2316 904 1920x1080 2176 1812 x 1 1 0:9 5 5".split()).split()
          == ["588", "0", "0", "257", "0", "588", "0", "0"], "a lower picture leaves its room to the buttons")
    path = os.path.join(tmp, "shape.toml")
    shapes = []
    for text in ("", '[harmony]\naspect_ratio = "16:9"\n', '[harmony]\naspect_ratio = "16:9"\n[gpu.xenos]\npresent_scaling = "stretch"\n', '[harmony]\naspect_ratio = "16:9"\n[gpu.xenos]\npresent_scaling = "integer"\n'):
        with open(path, "w") as f:
            f.write(text)
        shapes.append(run("shape", path).strip())
    check(shapes == ["auto", "16:9", "auto", "16:9"], "a stretched picture fills its room and doesn't move up: %s" % shapes)
    check(run("any").strip() == "00011111", "with nothing to draw (a controller, Never) no layer lies over the game; KEYS alone needs one in a stage")
    fits = {(s, n): float(on(s, size=n)["size"]) for s in ("folded", "phone", "tablet") for n in (0.7, 1.0, 1.3)}
    check(fits["folded", 1.0] == fits["folded", 1.3] < 1 and abs(fits["folded", 0.7] - 0.7) < 1e-9 and abs(fits["tablet", 1.3] - 1.3) < 1e-9,
          "the size a screen has room for, so that Bigger and Smaller go on from it: %s" % fits)
    t = on("Thor", "drag,ITEM,-50,-60", "under,ITEM,600,1300,150", "under,ITEM,600,1300,150", "under,A,600,1300,150")
    check(t["held"][1:] == ["moved", "free", "free"], "a button dropped under the page's own ones comes out below them: %s" % t["held"])
    t = on("Thor", "down,1,stick+8,stick", "up,1", "down,1,stick+14,stick", places="stick 42 0")
    check(t["held"][0] != "no" and t["held"][2] == "no", "a stick at the middle of the screen takes a thumb on all of its picture: %s" % t["held"])
    check("|B 1.0 1.0|" in run("touch_set", path, moved, "2316", "904"), "a folded phone has its own")


if __name__ == "__main__":
    sys.exit(main())
