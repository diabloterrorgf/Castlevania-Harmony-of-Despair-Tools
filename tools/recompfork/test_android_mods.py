r"""New characters, script enemies and DLC in an app that makes the game's program itself, on the Android 16 emulator: the checks CH1 to CH7
of C-fork-android-characters, SE1 to SE6 of C-fork-android-script-enemies, PB7 and PB8 of C-fork-android-phone-build. The app's pages
are used as a player does (screen reads and taps); the game is read and driven through its game API over adb, which test apps only have.

  py -3.12 -u -I tools/recompfork/test_android_mods.py [--toolchain DIR] [--work DIR] apk --tree TREE --sdk SDK --kit KIT
  py -3.12 -u -I tools/recompfork/test_android_mods.py [--toolchain DIR] [--work DIR] run --packages FOLDER --mods FOLDER [--seeds FOLDER]
      [--keep] [--look-after PART SCRIPT WORD] [part ...]

apk makes two apps of the same files: ownfiles.apk and update.apk, a later version of it (CH6). --mods: made by
work/pregame_android_1224/make_files.py. --seeds: by make_seeds.py there: compiled files of the game's program, put where the app's
builder looks, so that the device compiles only the parts of DLC 15 and the bat of DLC 4 (the whole program made there: test_android_packages.py
program). --keep: the emulator stays up for a test that goes on. --look-after: runs `SCRIPT WORD` when that part is over and nothing
of ours runs on the device; whatever it says or does, the parts go on. Pictures, logs and a table of the times go to the work folder's run_mods."""
import argparse
import io
import json
import os
import re
import secrets
import subprocess
import sys
import tarfile
import time
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path[:0] = [HERE, TOOLS, os.path.join(TOOLS, "hodsense")]
import test_android_packages as T   # noqa: E402
from hodlib import openhodapi as oa   # noqa: E402
import hs_api   # noqa: E402
import hs_menu   # noqa: E402

E, A, APP, DEV, sh, app, check = T.E, T.A, T.APP, T.DEV, T.sh, T.app, T.check
PARTS = ("make", "enemies", "off", "characters", "one_off", "update", "again", "both_off", "reporter")
EXTRA = ("add",)   # only when asked for: "add" in place of "enemies" and "off", for a short run about the characters (make add characters again)
BUTTONS = {"A": "a", "B": "b", "X": "x", "START": "start", "BACK": "back", "U": "up", "D": "down", "L": "left", "R": "right"}
CONTENT = "files/OpenHoD/0000000000000000/58410A7A/00000002"
BUILT = "files/modloader/player_modules/built"
TAG = [0.0]


def clock(what):
    print("      %4d s  %s" % (time.time() - TAG[0], what), flush=True)


class Game:
    """The running game's API over adb."""

    def __init__(self, access):
        self.adb = [E.ADB, "-s", "emulator-%d" % E.DEVICES[DEV][1]]
        run = lambda cmd, **k: subprocess.run(cmd, env=E.env(), **k)   # noqa: E731

        def connect(seconds):
            client = oa.connect_phone(access[0], access[1]["test"], "android test", adb=self.adb, timeout=seconds, run=run)
            client.timeout = 90   # (an answer comes at the end of a picture, and one that loads can take long here)
            return client
        self.sense = hs_api.ApiSense(connect(90), lambda: connect(5))   # (again only for a moment: a game that is gone stays gone)
        # (the emulator shows about 9 pictures a second: every wait of the menu driver is twice as long)
        self.menu = hs_menu.Driver(None, self.press, now=lambda: time.monotonic() / 2, log=lambda *_: None, sense=self.sense)

    def call(self, name, **args):
        try:
            return self.sense._client().call(name, args)
        except oa.Closed:
            return self.sense._client().call(name, args)

    def press(self, button, ticks=3, then=1.3):
        self.call("input.inject", seat=0, buttons=[BUTTONS[button]], ticks=ticks)
        time.sleep(then)

    def hold(self, buttons, ticks):
        self.call("input.inject", seat=0, buttons=list(buttons), ticks=ticks)

    def main_menu(self):
        """From the start to the main menu; a new player is asked for save data on the way. -> (reached, what it says)"""
        why = ""
        for _ in range(12):
            s = self.menu.read()
            if s.get("unreadable") and self.sense.api.closed:
                raise RuntimeError("the game is gone")
            if s["msgbox"] and not s.get("main_box"):
                self.press("A", then=4)
                continue
            ok, why = self.menu.goto("main")
            if ok:
                return True, why
            time.sleep(3)
        return False, why

    def clock(self):
        """The stage's own seconds, None without a running stage. The emulator plays at about a quarter of the speed: whatever the
        player does is timed by this, never by this PC's clock."""
        try:
            at = (self.call("stage.current") or {}).get("elapsed")
        except (oa.ApiError, TimeoutError):
            return None
        return at if isinstance(at, (int, float)) else None

    def wait(self, seconds):
        """Seconds of the stage's clock, at most 15 times as long here."""
        begin, end = self.clock(), time.time() + 15 * seconds + 5
        while time.time() < end:
            at = self.clock()
            if begin is None or at is None or at < begin or at - begin >= seconds:
                return
            time.sleep(0.03)

    def stage(self, chapter, character, seconds=300):
        """Starts a chapter and waits until it runs: its player is there before the chapter's map page is gone. -> the player or None"""
        self.call("stage.play", chapter=str(chapter), character=str(character))
        begin, left, menu = time.time(), False, 0
        while time.time() - begin < seconds:
            time.sleep(1.5)
            p = self.player()
            menu = menu + 1 if not p and self.menu.read()["type"] in (30, 32, 39, 40) else 0
            if menu > 40:   # (a minute in the menus: the game has dropped the request)
                return None
            left = left or not p   # (from one stage into the next: the old player goes first)
            if p and left and (p.get("hp") or 0) > 0:
                at = self.clock()
                time.sleep(1)
                if at is not None and 0 < at < (self.clock() or 0):
                    self.wait(1)
                    return self.player()
        return None

    def player(self):
        try:
            return next((p for p in self.call("stage.players") or [] if p.get("local")), None)
        except (oa.ApiError, TimeoutError):
            return None

    def foes(self):
        out, at = [], 0
        while at is not None:
            r = self.call("stage.enemies", ids=True, **{"from": at})
            out, at = out + r["enemies"], r.get("next")
        return out


class Run(T.Run):
    def __init__(self, a, out):
        super().__init__(a, out)
        with open(os.path.join(a.mods, "about.json"), encoding="utf-8") as f:
            self.about = json.load(f)
        self.times, self.game, self.first, self.rows, self.played = [], None, {}, [], set()

    # ------------------------------------------------------------ helpers
    def note(self, what, seconds):
        self.times.append((what, seconds))
        clock("%s: %d s" % (what, seconds))

    def front(self):
        return self.in_front()

    def close_game(self):
        if self.game:
            self.game.sense.api.close()
            self.game = None
        crashed = self.crashes()
        sh("am force-stop %s; logcat -b crash -c" % APP)
        return crashed

    def access(self):
        """New tokens in the app's folder, for the next start of the game, and no log of an earlier one."""
        app("rm -rf files/logs")
        tokens = {k: secrets.token_hex(16) for k in ("read", "control", "test")}
        ident = secrets.token_hex(8)
        oa.hand_tokens_to_phone(APP, ident, tokens, adb=[E.ADB, "-s", "emulator-%d" % E.DEVICES[DEV][1]],
                                run=lambda cmd, **k: subprocess.run(cmd, env=E.env(), **k))
        return ident, tokens

    def tap_play(self):
        self.s.tap("Play", exact=True)

    def started(self, seconds, access, what):
        """After Play: the game in front, then its API. -> whether it is there"""
        begin = time.time()
        while time.time() - begin < seconds and not self.front():
            time.sleep(1)
        if not check(self.front(), what):
            self.s.shot("failed_%d" % len(T.fails))
            print("      the page says: %s" % self.s.text()[:400].replace("\n", " / "))
            return False
        try:
            self.game = Game(access)
        except (OSError, RuntimeError, oa.ApiError, oa.Closed) as e:
            return check(False, "the game's API answers: %r; %s" % (e, [n for n in self.log_lines("api pipe")][:3]))
        return True

    def log_text(self):
        return app("cat files/logs/*").replace("\0", "")

    def log_lines(self, what):
        return [n for n in self.log_text().split("\n") if what in n]

    def maps(self):
        return sorted(set(re.findall(r"(/data/\S+\.so)", sh("run-as %s cat /proc/$(pidof %s)/maps" % (APP, APP)))))

    def switch(self, title, on):
        """The page Mods: the switch with this name. -> whether it is as asked for"""
        self.open()
        self.s.tap("Mods")
        self.s.until(["Add files"], 60)
        for _ in range(45):
            hit = next((n for n in self.s.nodes() if n["class"].endswith("Switch") and title in n["text"]), None)
            if hit and (hit["checked"] == "true") == on:
                return True
            if hit and hit["enabled"] == "true":
                b = hit["box"]
                if b[1] > 2150:   # (half below the screen's end)
                    sh("input swipe 540 1500 540 1100 400; sleep 0.8")
                    continue
                sh("input tap %d %d" % ((b[0] + b[2]) // 2, (b[1] + b[3]) // 2))
                time.sleep(1.5)
                end = time.time() + 120
                while time.time() < end:   # (a chapter's switch has the Mod Loader work: the page is locked meanwhile)
                    again = next((n for n in self.s.nodes() if n["class"].endswith("Switch") and title in n["text"]), None)
                    if again and (again["checked"] == "true") == on and again["enabled"] == "true":
                        return True
                    if again is None:
                        break
                    time.sleep(2)
                return self.switch_is(title, on)
            if hit:
                return check(False, "the switch of %s can be used" % title)
            sh("input swipe 540 1700 540 700 500; sleep 0.8")
        return check(False, "the switch of %s is on the page" % title)

    def switch_is(self, title, on):
        self.open()
        self.s.tap("Mods")
        self.s.until(["Add files"], 60)
        for _ in range(45):
            hit = next((n for n in self.s.nodes() if n["class"].endswith("Switch") and title in n["text"]), None)
            if hit:
                return check((hit["checked"] == "true") == on, "%s is %s" % (title, "on" if on else "off"))
            sh("input swipe 540 1700 540 700 500; sleep 0.8")
        return check(False, "the switch of %s is on the page" % title)

    def made(self):
        """{a built template module's folder: when it was made}: the same as before means nothing was built."""
        out = {}
        for path in app("find %s -name \"*.json\" 2>/dev/null" % BUILT).split():
            m = re.search(r'"made"\s*:\s*("[^"]*"|[\d.]+)', app("cat \"%s\"" % path))
            if m:
                out[path.split("/")[-2]] = m[1]
        return out

    # ------------------------------------------------------------ parts
    def make(self):
        """The game's files and program from the packages, with DLC 4 and 15. PB7: nothing is left over."""
        self.missing()
        self.gone("some dlc")
        if self.a.seeds:
            names = sorted(n for n in os.listdir(self.a.seeds) if n.endswith(".o"))
            data = io.BytesIO()
            with tarfile.open(fileobj=data, mode="w") as tar:
                for n in names:
                    tar.add(os.path.join(self.a.seeds, n), arcname=n)
            app("mkdir -p files/code/objects")
            T.adb("exec-in", "run-as %s sh -c 'cd files/code/objects && tar xf -'" % APP, input=data.getvalue(), t=300)
            for _ in range(60):   # (adb is done before the device has unpacked the last of them)
                there = app("ls files/code/objects | wc -l").strip()
                if there == str(len(names)):
                    break
                time.sleep(1)
            check(there == str(len(names)), "%s of %d compiled files of the PC are in the app" % (there, len(names)))
        dlc = [next(d for d in self.dlc if d[1]["number"] == n) for n in (4, 15)]
        for one, name in [(self.kinds["game"][0], "the game"), (self.kinds["update"][0], "tu")] + [
                (d, os.path.basename(d[0])) for d in dlc]:   # (their own names: the app names the installed folders by them, and online rooms compare those)
            self.put(one[0], name)
        self.s.tap("Look again")
        text = self.s.until(["Ready to build"], 60)
        check("Ready to build" in text, "game, update and two DLC packages are found")
        start, last = time.time(), ""
        self.s.tap("Build the game")
        while time.time() - start < self.a.minutes * 60:
            time.sleep(8)
            text = self.s.text()
            line = next((n for n in text.split("\n") if n.endswith(" %")), "")
            if line and line != last:
                last = line
                clock("building: " + line)
            elif text and "\nStop" not in text:
                time.sleep(3)
                text = self.s.text()
                if text and "\nStop" not in text:
                    break
        self.s.shot("40_made")
        if not check("program is made:" in text, "made: " + " ".join(text.split("\n")[1:3])[:200]):
            with open(os.path.join(self.out, "program_report.txt"), "w", encoding="utf-8") as f:
                f.write(app("cat files/code/report.txt"))
            raise RuntimeError("no program: nothing else can be tried")
        self.note("files and program", time.time() - start)
        report = app("cat files/code/report.txt")
        said = re.findall(r"Compiling the game's program: (\d+) s, (\d+) files", report)
        print("      its own report: %s" % report.strip().replace("\n", " | ")[-600:])
        check(bool(said) and int(said[-1][1]) > 0, "compiled on the device: %s" % (said[-1:],))
        there = [n for n in app("ls %s" % CONTENT).split() if not n.startswith("HoD")]
        check(sorted(there) == sorted(os.path.basename(d[0]) for d in dlc), "the DLC folders have the packages' own names: %s" % there)
        lib = app("ls files/code/lib-*")
        for n in ("FCbat", "Simon", "FCvkshot"):
            check(n.lower() in lib.lower(), "PB8: the part %s of a DLC is made" % n)
        # (.build_running and .build_answer stay: Building.java)
        left = [n for n in app("ls -a files").split() if n in (".build", ".build_progress", ".build_stop", ".assets_old")]
        left += [n for n in app("ls -a files/code").split() if n not in (".", "..", "code.json", "objects", "report.txt") and not n.startswith("lib-")]
        check(not left and app("ls files/code").count("lib-") == 1, "PB7: nothing is left over: %s" % left)

    def add_all(self):
        """The files of --mods go in by "Add all". -> what the page says"""
        names = sorted(n for n in os.listdir(self.a.mods) if re.search(r"\.hod[a-z]+$", n))
        sh("rm -rf '%s%s'; mkdir -p '%s%s'" % (T.SHARED, T.MODS_DIR, T.SHARED, T.MODS_DIR))
        for n in names:
            self.put(os.path.join(self.a.mods, n), n, T.MODS_DIR)
        self.open()
        self.s.tap("Mods")
        self.s.until(["Add files"], 120)   # (the first time the Mod Loader is unpacked)
        self.s.tap("Choose your mods folder")
        self.s.pick(T.MODS_DIR)
        self.s.until(["Add all"], 60)
        self.s.tap("Add all")
        text = self.s.until([" files added", "went wrong"], 240, 2)
        self.s.shot("41_added")
        check("%d of %d files added" % (len(names), len(names)) in text, "SE1: all files go in, the chapter ahead of its mods: %r" % text.split("\n")[1:3])
        return text

    def add(self):
        """The mods and the chapter without a look at them; the chapter is off, because Play would ask for its mods."""
        self.add_all()
        self.switch(self.about["level"]["title"], False)

    def enemies(self):
        """SE1 to SE5: the files go in, the mods are asked for, the game shows the three enemies and they fight."""
        text = self.add_all()
        check("Old Mist Bat" in text and "compiled code" in text, "SE5: the old mod's enemy is named with the reason")
        self.open()
        self.s.tap("Mods")
        for _ in range(45):
            old = next((n for n in self.s.nodes() if n["class"].endswith("Switch") and n["text"].endswith("Old bat")), None)
            if old:
                break
            sh("input swipe 540 1700 540 700 500; sleep 0.8")
        self.s.shot("42_old_bat")
        check(old and old["enabled"] == "false", "SE5: and it can't be turned on")
        self.open()
        self.tap_play()
        text = self.s.until(["was not started"], 180, 2)
        self.s.shot("43_mods_off")
        check(all(t in text for t in self.about["mods"].values()) and not self.front(), "SE1: with the mods off Play says which to turn on: %r" % text.split("\n")[1:2])
        for title in self.about["mods"].values():
            self.switch(title, True)
        access = self.access()
        self.open()
        self.tap_play()
        if not self.started(240, access, "SE2: with both mods on the game starts"):
            return
        g = self.game
        ok, why = g.main_menu()
        self.s.shot("44_main_menu")
        check(ok, "the main menu is reached: %s" % why[:200])
        stages = g.call("stage.list")
        check(any(str(x.get("chapter_uuid")).lower() == self.about["level"]["uuid"] for x in stages), "SE2: the chapter is on the list (%d chapters)" % len(stages))
        self.fight(g)
        text = self.log_text()
        with open(os.path.join(self.out, "log_enemies.txt"), "w", encoding="utf-8") as f:
            f.write(text)
        ready = re.findall(r"enemy (\S+): script (\S+) ready", text)
        check(len(ready) >= 2, "SE2: the scripts are loaded: %s" % ready)
        bad = [n[-200:] for n in text.split("\n") if re.search(r"script enemies: (?!\d+ kind)|openhod_enemies\.json|\benemy \S+: .*(does not run|turned off|stopped|left out)|refused: .*enem", n)]
        check(not bad, "SE2: no enemy and no script is refused or stopped: %s" % bad[:4])
        check(any("Mist Bat #" in n for n in text.split("\n")), "SE2: the script beside the copied bat runs")
        self.close_game()

    def fight(self, g):
        about = self.about["foes"]
        p = g.stage(self.about["level"]["uuid"], 1)
        if not check(bool(p), "SE3: the chapter's stage starts"):
            self.s.shot("45_no_stage")
            return
        maps = self.maps()
        check(any("DLL_FCbat" in m and "/files/code/lib-" in m for m in maps), "PB8: the copied bat runs on DLC 4's part, made on this device")
        who = lambda f: next((k for k, v in about.items() if str(f.get("uuid")).lower() in (v["uuid"], v["own"])), None)   # noqa: E731
        seen = {k: {"x": [], "y": [], "hp": []} for k in about}
        losses, shots, cues, start, pictures, hp = [], 0, set(), time.time(), 0, p["hp"]
        was, near_was = False, {}   # (the look before: a shot ends as it hits, and a hit throws the player back)
        afar = lambda x: x[2] and (x[3].get("shooter") or 0) > 60 and min(x[3].get(k, 999) for k in ("walker", "mistbat")) > 80   # noqa: E731
        touch = lambda x: not x[2] and x[3].get("walker", 999) <= 80   # noqa: E731
        while time.time() - start < 150:
            foes, p = g.foes(), g.player()
            if not p:
                break
            for f in foes:
                k = who(f)
                if k:
                    for n in ("x", "y", "hp"):
                        seen[k][n].append(f[n])
            objects = g.call("stage.objects", type_word=0x30000)["objects"]
            flying = [o for o in objects if o.get("vtable") == 0x821EA188 or o.get("module") == 0 and o.get("owner")]
            shots += bool(flying)
            for slot in (g.call("sound.cues") or {}).get("slots") or []:
                cues.add(str(slot.get("cue") or slot.get("name")))
            if flying and pictures < 2:
                pictures += 1
                self.s.shot("45_shot_%d" % pictures)
            near = {who(f): abs(f["x"] - p["x"]) for f in foes if who(f) and not f.get("dead")}
            if p["hp"] < hp:
                losses.append((round(time.time() - start), round(hp - p["hp"]), bool(flying or was),
                               {k: round(min(v, near_was.get(k, v))) for k, v in near.items()}))
            hp, was, near_was = p["hp"], bool(flying), near
            if hp < 120:
                g.call("player.heal", h=p["h"], hp=999)
            if any(map(afar, losses)) and any(map(touch, losses)):
                break
            time.sleep(0.3)
        self.s.shot("46_stage")
        clock("the player's losses (at, HP, a shot in the air, how far each enemy): %s" % losses[:8])
        clock("cues: %s" % sorted(cues)[:30])
        span = lambda v: max(v) - min(v) if v else 0   # noqa: E731
        check(all(seen[k]["x"] for k in about), "SE3: all three are in the stage: %s" % {k: len(v["x"]) for k, v in seen.items()})
        check(span(seen["shooter"]["x"]) > 25 and shots > 0, "SE3: the Lua enemy walks (%d px) and shoots (%d reads with a shot)" % (span(seen["shooter"]["x"]), shots))
        w = seen["walker"]
        check(bool(w["x"]) and w["x"][0] - min(w["x"]) > 150 and span(w["y"]) > 15, "SE3: the WebAssembly enemy comes nearer (%d px) and jumps (%d px)" % (
            w["x"][0] - min(w["x"]) if w["x"] else 0, span(w["y"])))
        check(any(map(afar, losses)), "SE3, SE4: a shot hurts the player from afar")
        check(any(map(touch, losses)), "SE3: touching the WebAssembly enemy hurts")
        own = [c for c in cues if re.match(r"VXJ?_O_", c)]
        check(bool(own) and any("ENEMY_O_" in str(b) for b in self.banks(g)), "SE4: an own sound plays, out of a bank of its own: %s" % own[:4])
        before = {k: g.call("save.kills", enemy=v["uuid"]) for k, v in about.items()}
        for k in ("walker", "shooter"):   # (the walker stands at the player by now)
            self.beat(g, k, who, about[k]["uuid"], before[k])
        self.beat_bat(g, who, about["mistbat"]["uuid"], before["mistbat"])
        time.sleep(4)
        after = {k: g.call("save.kills", enemy=v["uuid"]) for k, v in about.items()}
        check(all((after[k] or 0) > (before[k] or 0) for k in about), "SE3: each is counted as defeated: %s, before %s" % (after, before))
        self.s.shot("47_beaten")

    @staticmethod
    def banks(g):
        out, at = [], 0
        while at is not None and len(out) < 2000:
            r = g.call("sound.banks", kind="sound", **{"from": at})
            out, at = out + (r.get("banks") or []), r.get("next")
        return out

    def beat(self, g, name, who, uuid, kills, seconds=300):
        """The player walks up to it and strikes until it is gone."""
        start, first, last, near = time.time(), None, None, []
        while time.time() - start < seconds:
            f, p = next((x for x in g.foes() if who(x) == name and not x.get("dead") and (x["hp"] or 0) > 0), None), g.player()
            if not p or not f:
                break
            first, last = f["hp"] if first is None else first, f["hp"]
            if p["hp"] < 120:
                g.call("player.heal", h=p["h"], hp=999)
            dx = f["x"] - p["x"]
            near = (near + [(round(dx), round(f["y"] - p["y"]), f["hp"])])[-12:]
            if abs(dx) > 45:
                ticks = max(4, min(30, int(abs(dx) / 4)))
                g.hold(["right" if dx > 0 else "left"], ticks)
                g.wait(ticks / 60)
            else:
                g.hold(["right" if dx > 0 else "left"], 2)
                g.wait(0.05)
                g.hold(["x"], 3)
                g.wait(0.5)
        gone = g.player() is not None and not any(who(x) == name and not x.get("dead") and (x["hp"] or 0) > 0 for x in g.foes())
        along = first is None and (g.call("save.kills", enemy=uuid) or 0) > (kills or 0)   # (by strikes meant for the one beside it)
        check(gone and (first is not None or along), "SE3: %s is beaten by the player's own strikes (%s HP, %d s)" % (name, first, time.time() - start))
        if not gone:   # (so that what comes after it can still be looked at)
            clock("%s still has %s of %s HP: ended by the test; the last looks (dx, dy, HP): %s" % (name, last, first, near))
            for x in g.foes():
                if who(x) == name:
                    g.call("entity.kill", h=x["h"])

    def beat_bat(self, g, who, uuid, kills, tries=5):
        """The bat hangs until the player is within 160 px, then flies past him once, as fast as he walks, and never turns: he stands and
        strikes as it comes, and one that got past is tried again in a new stage. Only strikes can beat it here, so its count tells."""
        beaten, looks = lambda: (g.call("save.kills", enemy=uuid) or 0) > (kills or 0), []   # noqa: E731
        for n in range(tries):
            if n and not g.stage(self.about["level"]["uuid"], 1):
                break
            for x in g.foes():
                if n and who(x) in ("walker", "shooter"):   # (back in a new stage)
                    g.call("entity.kill", h=x["h"])
                elif who(x) == "mistbat":   # (24 HP take three strikes, one pass has time for two: 3 HP, as the game's own bat)
                    g.call("entity.set_hp", h=x["h"], hp=3)
            near, end, side = [], time.time() + 240, None
            while time.time() < end and not beaten():
                f, p = next((x for x in g.foes() if who(x) == "mistbat" and not x.get("dead")), None), g.player()
                if not p or not f:
                    g.wait(0.5)   # (its count comes when it is gone)
                    break
                dx = f["x"] - p["x"]
                near = (near + [(round(dx), round(f["y"] - p["y"]), f["hp"])])[-12:]
                if p["hp"] < 120:
                    g.call("player.heal", h=p["h"], hp=999)
                if side is None and abs(dx) > 150:
                    ticks = max(3, min(30, int((abs(dx) - 140) / 1.5)))
                    g.hold(["right" if dx > 0 else "left"], ticks)
                    g.wait(ticks / 60)
                    continue
                if side is None:
                    side = first = dx > 0
                    g.hold([], 0)   # (he stands: a hold counts pictures and outlasts its wait)
                if (dx > 0) != first and abs(dx) > 70:   # (past him)
                    break
                if (dx > 0) == first and abs(dx) > (100, 108, 92, 116, 84)[n]:   # (the axe is down 17 pictures, 51 px, after this look)
                    continue
                if (dx > 0) != side:
                    side = dx > 0
                    g.hold(["right" if side else "left"], 2)
                    g.wait(0.05)
                g.hold(["x"], 3)
                g.wait(0.4)
            looks.append(near[-6:])
            if beaten():
                break
        ok = beaten()
        check(ok, "SE3: mistbat is beaten by the player's own strikes (%d of %d tries)" % (len(looks), tries))
        if not ok:
            clock("the last looks (dx, dy, HP) of each try: %s" % looks)

    def off(self):
        """SE6: one of the mods off: the start is refused; the chapter out: the game starts."""
        title = self.about["mods"]["android-foes"]
        self.switch(title, False)
        self.open()
        self.tap_play()
        text = self.s.until(["was not started"], 180, 2)
        self.s.shot("48_one_off")
        check(title in text and not self.front(), "SE6: one mod off: the start is refused: %r" % text.split("\n")[1:2])
        self.switch(self.about["level"]["title"], False)
        access = self.access()
        self.open()
        self.tap_play()
        if self.started(180, access, "SE6: with the chapter out the game starts"):
            ok, why = self.game.main_menu()
            check(ok and not any(str(x.get("chapter_uuid")).lower() == self.about["level"]["uuid"] for x in self.game.call("stage.list")),
                  "SE6: and the chapter is not on its list (%s)" % why[:120])
            self.close_game()

    def characters(self):
        """CH1, CH2, CH3, CH5, PB8: both characters are built, with a stop and with the screen off, and played."""
        soma, simon = (self.about["characters"][n] for n in ("new-soma", "new-simon"))
        for c in (soma, simon):
            self.switch(c["title"], True)
        self.open()
        self.tap_play()
        text = self.s.until([" of 2: "], 240, 2)
        time.sleep(10)
        self.s.shot("50_building")
        check(" of 2: " in text and "\nStop" in text, "CH1: Play shows how far the build is, with Stop: %r" % text.split("\n")[1:5])
        t = time.time()
        self.s.tap("Stop", 0, exact=True)
        text = self.s.until(["was not started"], 90)
        self.note("Stop until it is said", time.time() - t)
        self.s.shot("51_stopped")
        check("stopped" in text.lower() and time.time() - t < 30 and not self.front(), "CH1: Stop ends it within seconds, the game doesn't start: %r" % text.split("\n")[1:2])
        check(not self.made() and not sh("ps -A -o ARGS | grep '[l]ibtool_'").strip(), "CH1: nothing half built, no tool goes on")
        access, start, seen, least = self.access(), time.time(), {}, 1 << 30
        self.tap_play()
        away = False
        while time.time() - start < self.a.minutes * 60 and not self.front():
            time.sleep(5)
            free = re.search(r"MemAvailable:\s+(\d+)", sh("cat /proc/meminfo"))
            least = min(least, int(free[1]) >> 10) if free else least
            text = self.s.text()
            m = re.search(r"(\d) of 2: ", text)
            if m and m[1] not in seen:
                seen[m[1]] = time.time() - start
                clock("%s of 2" % m[1])
            if m and not away and time.time() - start > 30:
                away = True
                sh("input keyevent HOME; sleep 2; input keyevent SLEEP")
                time.sleep(40)
                notice = "isForeground=true" in sh("dumpsys activity services " + APP)
                awake = re.search(r"PARTIAL_WAKE_LOCK\s+'openhod:build'", sh("dumpsys power"))
                tool = self.tools()
                off = "mWakefulness=Awake" not in sh("dumpsys power")
                check(notice and awake and tool and off, "CH5: in the background with the screen off it goes on, with the notice (%s)" % [
                    bool(notice), bool(awake), bool(tool), bool(off)])
                sh("input keyevent WAKEUP; wm dismiss-keyguard; sleep 1; am start -n %s/dev.openhod.app.Files" % APP)
                time.sleep(2)
                self.s.shot("52_back")
            if "was not started" in text:
                break
            if "\nReady: " in text:   # (done while another app was in front: Android lets no app come up by itself then)
                clock("built while away: Play once more")
                self.tap_play()
        whole = time.time() - start
        self.note("both templates, with 45 s away", whole)
        print("      one template: about %d s and %d s; least free memory %d MB" % (seen.get("2", whole), whole - seen.get("2", 0), least), flush=True)
        if not self.started(60, access, "CH1: Play again goes through and the game starts"):
            return
        self.first = self.made()
        check(len(self.first) == 2, "two templates are built: %s" % self.first)
        ok, why = self.game.main_menu()
        check(ok, "the main menu is reached: %s" % why[:200])
        self.modules(2, ("soma", "simon"))
        rows = self.screen("53_characters")
        check(all(c["name"] in rows for c in (soma, simon)), "CH3: both are on the character screen: %s" % rows)
        self.play_as(soma["uuid"], soma["name"], "54_soma")
        self.play_as(simon["uuid"], simon["name"], "55_simon")
        official = next((r for r in self.rows if r.get("official") and "Simon" in str(r.get("name"))), None)
        if check(bool(official), "PB8: DLC 15's Simon is on the character screen"):
            self.play_as(official["uuid"], "the DLC's Simon", "56_dlc_simon")
            check(any("dllSimon" in m and "/files/code/lib-" in m for m in self.maps()), "PB8: his part, made on this device, is loaded: %s" % [
                os.path.basename(m) for m in self.maps() if "/files/" in m])
        check(not [n for n in self.log_lines("[dlc]") if "turned off" in n], "PB8: no DLC is turned off for want of its part")
        with open(os.path.join(self.out, "log_characters.txt"), "w", encoding="utf-8") as f:
            f.write(self.log_text())
        self.close_game()

    def modules(self, n, names):
        text = self.log_text()
        found = re.findall(r"modules: registered data/player/dllh(\w+)\.dll", text)
        count = re.search(r"modules: (\d+) player module\(s\) run at any address", text)
        check(sorted(found) == sorted(names) and (int(count[1]) if count else 0) == n, "CH2: the game has the modules %s, %s run at any address" % (found, count and count[1]))
        bad = [x[-200:] for x in text.split("\n") if re.search(r"(modules?|char(acter)?s?)\b.*(refused|not loaded|left out)", x)]
        check(not bad, "CH2: none is refused: %s" % bad[:3])
        if n:   # (C-loader-android-mod-saves: the game looks at the folder of the saves when the main menu's save is loaded)
            off = [x[-220:] for x in text.split("\n") if "is not the save's root" in x]
            check(not off, "the mods' own save data is on: %s" % (off[:1] or re.findall(r"store: profile [0-9A-Fa-f]{16}|store: no profile[^:]*", text)[:1]))

    def screen(self, shot):
        """The character screen's names, from the main menu."""
        self.rows = []
        ok, why = self.game.menu.goto("character")
        if not check(ok, "the character screen is reached: %s" % why[:200]):
            self.s.shot(shot)
            return []
        self.rows = self.game.call("menu.char_select")["rows"] or []
        mine = [i for i, r in enumerate(self.rows) if str(r.get("uuid")).lower() in [c["uuid"] for c in self.about["characters"].values()]]
        if mine:
            self.game.menu.move_to(mine[0])
            time.sleep(3)
        self.s.shot(shot)
        ok, why = self.game.menu.goto("single")   # (a chapter can't be started from the character screen)
        check(ok, "back from it: %s" % why[:200])
        return [r["name"] for r in self.rows]

    def play_as(self, uuid, name, shot):
        g = self.game
        p = g.stage(1, uuid)
        if not check(bool(p) and str(p.get("character_uuid")).lower() == uuid.lower(), "CH3: %s starts a stage" % name):
            self.s.shot(shot)
            return
        self.played.add(uuid)
        before = p["x"]
        g.hold(["right"], 40)
        end, far = time.time() + 30, 0
        while time.time() < end and far <= 25:
            far = max(far, (g.player() or p)["x"] - before)
        g.wait(1)
        ground, high = (g.player() or p)["y"], 0
        g.hold(["a"], 15)
        end = time.time() + 30
        while time.time() < end and high <= 25:
            high = max(high, ground - (g.player() or p)["y"])
        g.wait(2)
        kinds, end = set(), time.time() + 30
        while time.time() < end and not kinds:
            g.hold(["x"], 3)
            for _ in range(8):
                kinds |= {(g.player() or {}).get("attack_kind")} - {6, None}
        self.s.shot(shot)
        check(far > 25 and high > 25 and kinds, "CH3: %s walks (%d px), jumps (%d px) and attacks (%s)" % (name, far, high, sorted(kinds)))

    def one_off(self):
        """CH4: one off: nothing is built, he is gone from the screen, the other still plays."""
        soma, simon = (self.about["characters"][n] for n in ("new-soma", "new-simon"))
        self.switch(soma["title"], False)
        access = self.access()
        self.open()
        t = time.time()
        self.tap_play()
        if not self.started(180, access, "CH4: with one off the game starts"):
            return
        self.note("Play until the game is in front, one off", time.time() - t)
        made = self.made()
        check(all(self.first.get(k) == v for k, v in made.items()) and len(made) >= 1, "CH4: nothing is built: %s" % made)
        self.game.main_menu()
        self.modules(1, ("simon",))
        rows = self.screen("57_one_off")
        check(simon["name"] in rows and soma["name"] not in rows, "CH4: he is gone from the screen, the other is there")
        self.play_as(simon["uuid"], simon["name"], "58_simon")
        self.close_game()

    def update(self):
        """CH6: a later version of the app over this one: nothing is built again, and the game's program stays."""
        self.switch(self.about["characters"]["new-soma"]["title"], True)
        path = os.path.join(A.OUT, "ownfiles", "update.apk")
        made, code = self.made(), app("cat files/code/code.json")
        version = lambda: re.findall(r"versionName=(\S+)", sh("dumpsys package " + APP))[:1]   # noqa: E731
        old = version()
        if not check(b"Success" in T.adb("install", "-r", path, t=300), "CH6: the later version goes over the first"):
            return
        check(version() != old, "CH6: it is another version: %s, then %s" % (old, version()))
        access = self.access()
        self.open()
        t = time.time()
        self.tap_play()
        if not self.started(300, access, "CH6: the game starts"):
            return
        self.note("Play until the game is in front, after the update", time.time() - t)
        after = self.made()
        check(len(after) == 2 and all(self.first.get(k) == v for k, v in after.items()), "CH6: no template is built again: %s, before %s" % (after, made))
        check(app("cat files/code/code.json") == code, "CH6: and the game's program is the same")
        self.game.main_menu()
        self.modules(2, ("soma", "simon"))
        self.close_game()

    def again(self, starts=6):
        """CH3 again and again, with both characters on: the run of 2026-12-25 crashed here, below the main menu, the only time it came there. Each start is a new
        one of the game; the last also plays Ana when she has not been played yet. How many crashed is said, and each crash is kept."""
        soma, simon = (self.about["characters"][n] for n in ("new-soma", "new-simon"))
        for c in (soma, simon):
            self.switch(c["title"], True)
        bad = []
        for n in range(starts):
            access, reached = self.access(), False
            self.open()
            self.tap_play()
            try:
                if self.started(180, access, "CH3: start %d of %d with both characters" % (n + 1, starts)):
                    self.game.main_menu()
                    rows = self.screen("61_again_%d" % (n + 1))
                    reached = all(c["name"] in rows for c in (soma, simon))
                    if n == starts - 1 and soma["uuid"] not in self.played:
                        self.play_as(soma["uuid"], soma["name"], "54_soma")
            except Exception as e:   # noqa: BLE001 (a game that is gone: the next start still counts)
                check(False, "CH3: start %d broke off: %r" % (n + 1, e))
            if self.close_game() or not reached:
                bad.append(n + 1)
        check(not bad, "CH3: %d of %d starts with both characters reach the character screen and end without a crash%s" % (starts - len(bad), starts, ", not: %s" % bad if bad else ""))

    def reporter(self):
        """Only measured: does the game's own crash report work inside the app? The game is ended on purpose with the signal of a bad read; its log should say so.
        Without that knowledge a crash without a report says nothing about where it was."""
        access = self.access()
        self.open()
        self.tap_play()
        if not self.started(180, access, "the game starts for the look at its crash report"):
            return
        self.game.main_menu()
        app("kill -SEGV $(pidof %s)" % APP)
        time.sleep(8)
        text = self.log_text()
        clock("MEASURED: the game's own crash report inside the app: %s" % ("written" if "crash report" in text else "NOT written: %r" % text[-300:]))
        self.game.sense.api.close()
        self.game = None
        sh("am force-stop %s; logcat -b crash -c" % APP)      # (this crash was ours)

    def both_off(self):
        """CH7: both off: the game starts as it was."""
        for title in [c["title"] for c in self.about["characters"].values()] + list(self.about["mods"].values()):
            self.switch(title, False)   # (the enemies' mods too: they have a package of their own)
        access = self.access()
        self.open()
        self.tap_play()
        if not self.started(180, access, "CH7: with both off the game starts"):
            return
        self.game.main_menu()
        self.modules(0, ())
        check(not app("ls %s" % CONTENT).count("HoDGameMod_"), "CH7: no package of theirs is left in the game")
        rows = self.screen("59_both_off")
        check(bool(rows) and not [c["name"] for c in self.about["characters"].values() if c["name"] in rows], "CH7: the character screen is the game's own: %s" % rows)
        self.play_as(next((r["uuid"] for r in self.rows if "Soma" in str(r.get("name"))), "1"), "Soma", "60_soma")
        self.close_game()


def look_after(script, word, seconds=300):
    """Another test's look at the device between two parts. It only reports: nothing it says or does changes this run."""
    try:
        r = subprocess.run([sys.executable, "-I", "-B", script, word], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=seconds)
        print(r.stdout.decode("utf-8", "replace").strip(), flush=True)
    except (OSError, subprocess.SubprocessError) as e:
        print("      the look in between gave no answer: %r" % e, flush=True)


def run(a):
    out = os.path.abspath(os.path.join(A.OUT, "ownfiles", "run_mods"))
    os.makedirs(out, exist_ok=True)
    path = os.path.join(A.OUT, "ownfiles", "ownfiles.apk")
    for need in (path, os.path.join(A.OUT, "ownfiles", "update.apk"), os.path.join(a.mods, "about.json")):
        if not os.path.isfile(need):
            raise SystemExit("no %s" % need)
    r = Run(a, out)
    if E.booted(DEV):
        raise SystemExit(DEV + " is running already: not started here, nothing done")
    TAG[0] = time.time()
    try:
        E.start(DEV)
        time.sleep(8)
        sh("svc power stayon true; input keyevent WAKEUP; wm dismiss-keyguard; settings put secure immersive_mode_confirmations confirmed;"
           "settings put system accelerometer_rotation 0; settings put system user_rotation 0; logcat -G 8M; logcat -c; logcat -b crash -c")
        old = os.path.join(out, "dumps_before")   # (of earlier runs, before anything of this one starts)
        os.makedirs(old, exist_ok=True)
        clock("dumps of earlier crashes kept in dumps_before: %s" % r.dumps(old, 12))
        T.adb("uninstall", APP)
        if not check(b"Success" in T.adb("install", "-r", path, t=300), "installed"):
            return
        for part in a.parts or PARTS:
            clock("== " + part)
            try:
                getattr(r, part)()
            except Exception as e:   # noqa: BLE001 (the other parts still run)
                check(False, "%s broke off: %r" % (part, e))
                r.s.shot("broke_" + part)
                if part == "make":
                    print("STOPPED: the other parts need this one", flush=True)
                    break
                try:
                    with open(os.path.join(out, "log_%s_broke.txt" % part), "w", encoding="utf-8") as f:
                        f.write(r.log_text())
                    r.close_game()
                except Exception as e2:   # noqa: BLE001
                    print("      closing it: %r" % e2)
                    r.game = None
                    sh("am force-stop " + APP)
            if a.look_after and part == a.look_after[0]:
                look_after(*a.look_after[1:])
    finally:
        for name, command in (("logcat.txt", "logcat -d -v threadtime"), ("crash.txt", "logcat -d -b crash")):
            with open(os.path.join(out, name), "w", encoding="utf-8") as f:
                f.write(sh(command))
        if a.keep:
            sh("am force-stop " + APP)
            clock("KEPT: the emulator is up with the app and its mods; whoever goes on stops it")
        else:
            sh("rm -rf '%s%s' '%s%s'" % (T.SHARED, T.GAME_DIR, T.SHARED, T.MODS_DIR))
            T.adb("uninstall", APP)
            E.adb(DEV, "emu", "kill", capture_output=True)
        clock("times: %s" % r.times)
    print("LOOK: 41 to 43, 48, 50 to 52: the pages in plain words, nothing cut off. 45_shot_*, 46: the two boxes with L and W and the bat, each with its own "
          "picture, a yellow shot. 53: a new character's name and picture. 54 to 58: the characters drawn whole, in their attack.")
    print("%s, pictures and logs in %s" % ("%d failed" % len(T.fails) if T.fails else "all passed", out))


def apk(a):
    """The app, and the same again as a later version: its Mod Loader is another folder then, as after a real update."""
    tree = os.path.abspath(a.tree)
    stamp = os.path.join(tree, "out", "stage-android", "openhod.json")
    if not os.path.isfile(stamp):
        raise SystemExit("no openhod.json in out/stage-android: android_app.py game makes it")
    libraries = A.without_program(A.game_libraries(tree), os.path.abspath(a.kit))
    folder = os.path.join(A.OUT, "ownfiles")
    make = A.phone_tools.make

    def later(path, *args, **kw):
        out = make(path, *args, **kw)
        with zipfile.ZipFile(path, "a") as z:
            z.writestr("tools/later_version.txt", "1")
        return out
    for name, version in (("update.apk", "0.0.%d-ownfiles" % (a.number + 1)), ("ownfiles.apk", "0.0.%d-ownfiles" % a.number)):
        A.APPS["ownfiles"] = (APP, "OpenHoD own files", "harmonyrecomp", "ownfiles.apk")
        A.phone_tools.make = later if name == "update.apk" else make
        A.pack("ownfiles", os.path.abspath(a.sdk), libraries, version, stamp, kit=os.path.abspath(a.kit), tree=tree, code=a.number)
        if name == "update.apk":
            os.replace(os.path.join(folder, "ownfiles.apk"), os.path.join(folder, name))


def main():
    sys.stdout.reconfigure(errors="backslashreplace")   # (a line of the game's log may hold anything)
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--toolchain", help="the toolchain folder, when this checkout has none (a worktree)")
    p.add_argument("--work", help="folder for the apps made here (default: android_app.py's)")
    sub = p.add_subparsers(dest="op", required=True)
    q = sub.add_parser("apk")
    for n in ("tree", "sdk", "kit"):
        q.add_argument("--" + n, required=True)
    q.add_argument("--number", type=int, default=1, help="of this test app, for Android: the train's number, never below that of an app somebody has")
    q = sub.add_parser("run")
    q.add_argument("--packages", required=True)
    q.add_argument("--mods", required=True)
    q.add_argument("--seeds")
    q.add_argument("--minutes", type=int, default=30, help="how long one build may take")
    q.add_argument("--keep", action="store_true", help="leave the emulator up with the app and its mods, for a test that goes on with them")
    q.add_argument("--look-after", nargs=3, metavar=("PART", "SCRIPT", "WORD"), help="runs SCRIPT WORD when this part is over; it only reports")
    q.add_argument("parts", nargs="*", metavar="part")
    a = p.parse_args()
    if a.op == "run" and set(a.parts) - set(PARTS + EXTRA):
        p.error("parts are: " + ", ".join(PARTS + EXTRA))
    if a.toolchain:
        T.use_toolchain(os.path.abspath(a.toolchain))
    if a.work:
        A.OUT = os.path.abspath(a.work)
    apk(a) if a.op == "apk" else run(a)
    return bool(T.fails)


if __name__ == "__main__":
    sys.exit(main())
