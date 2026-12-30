"""The app's own-files screens on the emulator: game folder, build, DLC, mods folder (T-recomp-fork-x1-android-build-on-phone).

  py -3 -u -I tools/recompfork/test_android_packages.py apk --tree TREE --sdk SDK        makes the test's app
  py -3 -u -I tools/recompfork/test_android_packages.py run --packages FOLDER [--mods FOLDER] [parts]

The app is a package of its own (dev.openhod.ownfiles), so the app and the files another test left on the emulator stay.
FOLDER holds the player's own game, title update and DLC packages; they are only read, copies go to the emulator's shared storage
and are removed at the end. Starts the emulator without a window and stops it again: only when nothing else needs it.
Parts, in this order: missing, wrong, build, dlc, start, mods, camera (default: all). One more, `program`, on its own and only with
an app made with --kit: the app makes the game's program itself from the game, its update and one character's DLC, then the game starts from it. `camera` is C-fork-android-cutout.
Everything is done as a player does it: taps on what the screen shows, Android's own folder picker."""
import argparse
import glob
import json
import os
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import android_app as A   # noqa: E402
import android_emu as E   # noqa: E402

DEV, APP = "android16", "dev.openhod.ownfiles"
GAME_DIR, MODS_DIR = "HoD own files", "HoD mods"   # (folders in the shared storage, with a space in the name)
SHARED = "/sdcard/"
PARTS = ("missing", "wrong", "build", "dlc", "start", "mods", "camera")
ALONE = "program"
fails, T0 = [], time.time()
TURN = [0]   # (the rotation the device is locked to: Screen.nodes puts it back after each look)


def check(ok, what):
    print("%s  %s (%d s)" % ("PASS" if ok else "FAIL", what, time.time() - T0), flush=True)
    if not ok:
        fails.append(what)
    return ok


def adb(*a, t=120, **k):
    try:
        return E.adb(DEV, *a, capture_output=True, timeout=t, **k).stdout
    except subprocess.TimeoutExpired:
        return b""


def sh(command, t=120):
    return adb("shell", command, t=t).decode("utf-8", "replace")


def turn(n):
    TURN[0] = n
    sh("settings put system user_rotation %d" % n)


def app(command, t=120):
    return sh("run-as %s sh -c '%s'" % (APP, command), t)


class Screen:
    def __init__(self, out):
        self.out = out

    def nodes(self):
        """What the screen shows. uiautomator locks the rotation to the one it finds: a look while the game (landscape) is in front would leave every page after it
        lying on its side, where the swipes of these tests miss it (2026-12-25)."""
        for _ in range(6):
            x = adb("exec-out", "uiautomator dump /dev/tty; settings put system user_rotation %d" % TURN[0], t=30).decode("utf-8", "replace")
            if "<hierarchy" in x and "</hierarchy>" in x:
                break
            time.sleep(1)
        else:
            return []
        out = []
        for n in ET.fromstring(x[x.index("<hierarchy"):x.index("</hierarchy>") + 12]).iter("node"):
            a = dict(n.attrib)
            a["box"] = [int(v) for v in re.findall(r"-?\d+", a["bounds"])]
            out.append(a)
        return out

    def text(self):
        return "\n".join(n["text"] for n in self.nodes() if n["text"] and n["package"] == APP)

    def tap(self, word, scroll=6, exact=False):
        """Taps what says this (or begins with it, or has it as its description)."""
        for _ in range(scroll + 1):
            hits = [n for n in self.nodes() if n["enabled"] == "true" and any(
                t.lower() == word.lower() or not exact and t.lower().startswith(word.lower()) for t in (n["text"], n["content-desc"]) if t)]
            if hits:
                b = max(hits, key=lambda n: n["clickable"] == "true")["box"]
                sh("input tap %d %d" % ((b[0] + b[2]) // 2, (b[1] + b[3]) // 2))
                time.sleep(1.2)
                return True
            if scroll:
                sh("input swipe 540 1500 540 700 500")
                time.sleep(0.7)
        return check(False, "found on the screen: " + word)

    def until(self, words, seconds, step=1.0):
        """Waits until the app's page shows one of the words. -> the page's text"""
        end = time.time() + seconds
        text = ""
        while time.time() < end:
            text = self.text()
            if any(w in text for w in words):
                return text
            time.sleep(step)
        return text

    def shot(self, name):
        with open(os.path.join(self.out, name + ".png"), "wb") as f:
            f.write(adb("exec-out", "screencap", "-p", t=30))

    def pick(self, folder):
        """Android's folder picker: this folder of the shared storage."""
        for _ in range(10):
            time.sleep(1)
            nodes = self.nodes()
            if any("documentsui" in n["package"] for n in nodes):
                break
        texts = {n["text"] for n in nodes}
        up = next((n for n in nodes if re.match(r"sdk_|Android|Pixel", n["text"])), None)
        if folder not in texts and up:   # (it opens where it was last: the path above the list leads to the top)
            b = up["box"]
            sh("input tap %d %d" % ((b[0] + b[2]) // 2, (b[1] + b[3]) // 2))
            time.sleep(1.5)
        elif folder not in texts:   # (or by its side list)
            self.tap("Show roots", 0)
            roots = [n for n in self.nodes() if "documentsui" in n["package"] and n["resource-id"] == "android:id/title"]
            device = next((n for n in roots if re.search(r"sdk|Android|gphone|Pixel", n["text"])), None)
            if not device:
                return check(False, "the device's storage in the picker: %s" % [n["text"] for n in roots])
            b = device["box"]
            sh("input tap %d %d" % ((b[0] + b[2]) // 2, (b[1] + b[3]) // 2))
            time.sleep(1.5)
        self.tap(folder, exact=True)
        self.shot("picker_" + folder.replace(" ", "_"))
        self.tap("Use this folder", 0)
        self.tap("Allow", 0, exact=True)
        time.sleep(1)


class Pad:
    """A virtual pad like an Xbox 360 one. It is there until close()."""

    def __init__(self, out):
        self.p = subprocess.Popen([E.ADB, "-s", "emulator-%d" % E.DEVICES[DEV][1], "shell", "uinput -"], env=E.env(),
                                  stdin=subprocess.PIPE, stdout=open(os.path.join(out, "uinput.txt"), "ab"), stderr=subprocess.STDOUT)
        keys = [304, 305, 307, 308, 310, 311, 314, 315, 317, 318]
        axes = {0: 32767, 1: 32767, 3: 32767, 4: 32767, 2: 255, 5: 255, 16: 1, 17: 1}
        info = [{"code": a, "info": {"value": 0, "minimum": 0 if m == 255 else -m, "maximum": m, "fuzz": 0, "flat": 0,
                                     "resolution": 0}} for a, m in axes.items()]
        self.send(command="register", name="OpenHoD test pad", vid=0x045E, pid=0x028E, bus="usb", abs_info=info,
                  configuration=[{"type": 100, "data": [1, 3]}, {"type": 101, "data": keys}, {"type": 103, "data": list(axes)}])
        time.sleep(4)   # (SDL looks for new pads every 3 s)

    def send(self, **c):
        self.p.stdin.write((json.dumps(dict(id=1, **c)) + "\n").encode())
        self.p.stdin.flush()

    def press(self, key=304, then=2.0):   # (304: A)
        self.send(command="inject", events=[1, key, 1, 0, 0, 0])
        time.sleep(0.2)
        self.send(command="inject", events=[1, key, 0, 0, 0, 0])
        time.sleep(then)

    def down(self, times=1):
        """The d-pad (axis 17), a second for each step: the game's book drops faster ones."""
        for _ in range(times):
            self.send(command="inject", events=[3, 17, 1, 0, 0, 0])
            time.sleep(0.15)
            self.send(command="inject", events=[3, 17, 0, 0, 0, 0])
            time.sleep(1)

    def close(self):
        self.p.stdin.close()
        try:
            self.p.wait(5)
        except subprocess.TimeoutExpired:
            self.p.kill()


class Run:
    def __init__(self, a, out):
        self.s, self.a, self.out = Screen(out), a, out
        self.reported = set()   # the crash reports of the game that were counted already
        files = sorted(p for p in glob.glob(os.path.join(glob.escape(a.packages), "**", "*"), recursive=True) if os.path.isfile(p))
        sys.path.insert(0, os.path.dirname(HERE))
        from hodlib import gamepackages as G
        self.kinds = {}
        for p in files:
            with open(p, "rb") as f:
                one = G.look(f, os.path.getsize(p), os.path.basename(p))
            if one and one["kind"] != "wrong":
                self.kinds.setdefault(one["kind"], []).append((p, one))
        if not self.kinds.get("game") or not self.kinds.get("update") or len(self.kinds.get("dlc", ())) < 3:
            raise SystemExit("the folder needs the game, title update 2 and three DLC packages")
        self.dlc = sorted(self.kinds["dlc"], key=lambda one: one[1]["bytes"])
        self.expect = {}

    # ------------------------------------------------------------ helpers
    def put(self, path, name, folder=GAME_DIR):
        r = E.adb(DEV, "push", path, SHARED + folder + "/" + name, capture_output=True, text=True, timeout=300)
        if r.returncode:
            check(False, "copied to the device: %s %s" % (name, r.stderr[-200:]))

    def made(self, name, data, folder=GAME_DIR):
        path = os.path.join(self.out, "made_" + re.sub(r"\W", "_", name))
        with open(path, "wb") as f:
            f.write(data)
        self.put(path, name, folder)
        os.remove(path)

    def gone(self, name, folder=GAME_DIR):
        sh("rm -f '%s%s/%s'" % (SHARED, folder, name))

    def open(self, name="Files"):
        sh("am force-stop %s; am start -W -n %s/dev.openhod.app.%s" % (APP, APP, name))
        time.sleep(2)

    def log(self, tag="openhodfiles"):
        return sh("logcat -d -v raw -s %s:*" % tag)

    # ------------------------------------------------------------ parts
    def missing(self):
        """A fresh app: what it needs, the folder picker, nothing there, only DLC there."""
        sh("pm clear %s; rm -rf '%s%s'; mkdir -p '%s%s'" % (APP, SHARED, GAME_DIR, SHARED, GAME_DIR))
        sh("pm grant %s android.permission.POST_NOTIFICATIONS" % APP)   # ("pm clear" takes it back: the first build would ask for it)
        self.open("Start")
        text = self.s.until(["title update 2"], 20)
        self.s.shot("1_first_start")
        check("your own" in text and "title update 2" in text and "HoD Tools" not in text, "a fresh app says what it needs")
        check("Build the game" not in text and "\nPlay" not in text, "no Build and no Play yet")
        self.s.tap("Choose your game folder")
        self.s.pick(GAME_DIR)
        text = self.s.until(["no Xbox 360 packages"], 60)   # (the first look also unpacks the app's Python)
        self.s.shot("2_empty_folder")
        check("There are no Xbox 360 packages in this folder" in text, "an empty folder is said")
        self.put(self.dlc[0][0], "some dlc")
        self.s.tap("Look again")
        text = self.s.until(["Something is missing"], 60)
        self.s.shot("3_only_dlc")
        check("Game: MISSING" in text and "Title update 2: MISSING" in text and self.dlc[0][1]["title"] in text,
              "what is there and what is missing is said")
        check("Build the game" not in text, "still no Build")

    def wrong(self):
        """Files that can't be used, each with its reason; one that has nothing to do with the game is not mentioned."""
        with open(self.kinds["update"][0][0], "rb") as f:
            update = f.read()
        with open(self.dlc[1][0], "rb") as f:
            other = bytearray(f.read(0x20000))
        other[0x360:0x364] = bytes.fromhex("4D5307E6")
        self.made("cut update", update[:len(update) // 2])
        self.made("other game", bytes(other))
        self.made("packed.zip", b"PK\x03\x04" + bytes(5000))
        self.made("holiday.txt", b"hello")
        self.s.tap("Look again")
        text = self.s.until(["packed.zip"], 60)
        self.s.shot("4_wrong_files")
        check("cut update is cut short" in text, "a file that is cut short")
        check("other game belongs to another game" in text, "another game's file")
        check("packed.zip is a zip archive" in text, "an archive")
        check("holiday.txt" not in text, "a file of another kind is not mentioned")
        for n in ("cut update", "other game", "packed.zip", "holiday.txt"):
            self.gone(n)

    def frozen(self, button):
        """Taps the button and holds the helper process once the build runs (it takes seconds, this test's looks at the screen are
        slower). -> (the progress the page shows, the process)"""
        hits = [n for n in self.s.nodes() if n["text"] == button]
        if not hits:
            check(False, "found on the screen: " + button)
            return "", ""
        b = hits[0]["box"]
        pid = sh("run-as %s rm -f files/.build_progress; input tap %d %d; for i in $(seq 1 600); do p=$(pidof %s:loader); "
                 "if [ -n \"$p\" ] && run-as %s test -e files/.build_progress; then run-as %s kill -STOP $p; echo $p; break; fi; sleep 0.03; done"
                 % (APP, (b[0] + b[2]) // 2, (b[1] + b[3]) // 2, APP, APP, APP)).strip()
        time.sleep(1)
        text = self.s.until([" %, "], 10, 0.2)
        return next((line for line in text.split("\n") if " %, " in line), ""), pid

    def build(self):
        """All packages, one of them damaged: stop, go on, the helper process killed, go on, done."""
        self.put(self.kinds["game"][0][0], "the game")
        self.put(self.kinds["update"][0][0], "tu")
        for path, one in self.dlc[1:]:
            with open(path, "rb") as f:
                data = f.read()
            if one is self.dlc[1][1]:
                data = bytearray(data)
                data[len(data) * 3 // 4] ^= 1
                self.made("broken dlc", bytes(data))
            elif one is not self.dlc[2][1]:   # (the third one comes later: part dlc)
                self.put(path, os.path.basename(path))
        self.s.tap("Look again")
        text = self.s.until(["Ready to build", "Something is missing"], 60)
        self.s.shot("5_ready")
        check("Ready to build" in text and "Space needed" in text, "everything found: ready to build")
        line, pid = self.frozen("Build the game")
        check(bool(line), "the build shows how far it is: " + line)
        self.s.shot("6_building")
        self.s.tap("Stop", 0, exact=True)
        app("kill -CONT " + pid)
        text = self.s.until(["Stopped", "in place"], 60)
        self.s.shot("7_stopped")
        check("Stopped" in text and "assets" not in app("ls files"), "stopped, and no half game in place")
        kept = app("du -sk files/.build").split("\t")[0]
        check(kept.strip().isdigit() and int(kept) > 1000, "what was unpacked is kept (%s KB)" % kept.strip())
        line, pid = self.frozen("Build the game")
        if not check(bool(line), "it goes on after Stop: " + line):
            return
        app("kill -9 " + pid)
        text = self.s.until(["stopped before it was done"], 30)
        self.s.shot("8_killed")
        check("stopped before it was done" in text and "assets" not in app("ls files"), "the helper process killed (%s): the page says %r" % (pid, text[:160]))
        self.open()
        text = self.s.until(["Ready to build"], 60)
        check("Ready to build" in text, "opened again: it looks by itself and is ready to go on")
        start = time.time()
        line, pid = self.frozen("Build the game")
        sh("input keyevent HOME")   # (the player looks at another app)
        app("kill -CONT " + pid)
        time.sleep(3)
        sh("am start -n %s/dev.openhod.app.Files" % APP)
        text = self.s.until(["in place", "damaged"], 400)
        self.s.shot("9_built")
        check("The game's files are in place" in text and "broken dlc is damaged" in text,
              "built in %d s, the damaged DLC package is named and the rest is there" % (time.time() - start))
        files = app("ls -a files; ls files/assets | head -40")
        left = [n for n in files.split() if n in (".build", ".build_progress", ".build_stop", ".assets_old")]   # (Building.java's two stay)
        check(not left and "default.xex" in files and "default.xexp" in files, "game and update in place, nothing left over %s" % left)
        check("MISSING" not in text and "\nPlay" in "\n" + text, "Play is there")

    def dlc_later(self):
        """New DLC in the folder later on, and the damaged one replaced."""
        self.put(self.dlc[2][0], "new one")
        self.gone("broken dlc")
        self.put(self.dlc[1][0], "broken dlc")
        self.open()
        self.s.tap("Look for new DLC")
        text = self.s.until(["New: "], 60)
        self.s.shot("10_new_dlc")
        check(all(self.dlc[i][1]["title"] in text.split("New: ")[-1].split("\n")[0] for i in (1, 2)), "the new DLC is named: " + text[:120])
        self.s.tap("Add the new files")
        text = self.s.until(["with 2 DLC packages", "damaged"], 120)
        check("with 2 DLC packages" in text, "it is added")
        n = app("ls files/OpenHoD/0000000000000000/58410A7A/00000002 | wc -l").strip()
        check(n == str(len(self.dlc)), "%s DLC packages are installed, all %d" % (n, len(self.dlc)))
        self.s.tap("Look for new DLC")
        text = self.s.until(["in place already"], 60)
        check("in place already" in text, "looked at again: nothing new")

    def crashes(self):
        """The crash log is cleared by the next start of the game: looked at before, and after a crash kept whole. -> whether there was one"""
        said = sh("logcat -d -b crash")
        first = [n.split(": ", 1)[-1].strip() for n in said.split("\n") if re.search(r"F (libc|DEBUG) .*(signal \d|tid: |#0[0-2] )", n)]
        crashed = APP in said
        # A crash that the game reports itself is in its own log only: under the emulator's translator Android writes nothing then (25 Dec 2026).
        for one in re.findall(r"==== \S+ crash report, .*?(?:==== end of crash report ====|\Z)", app("cat files/logs/*").replace("\0", ""), re.S):
            if one not in self.reported:
                self.reported.add(one)
                crashed = True
                first += [n.strip() for n in one.split("\n") if n.strip()][1:4]
        if crashed:
            self.keep_crash(said)
        check(not crashed, "no crash until here" + (": " + " | ".join(first)[:900] if crashed else ""))
        return crashed

    def keep_crash(self, said):
        """crash_N/: Android's crash log, the system's newest dumps with every thread (the image gives root), the game's own log."""
        n = 1
        while os.path.exists(os.path.join(self.out, "crash_%d" % n)):
            n += 1
        d = os.path.join(self.out, "crash_%d" % n)
        os.makedirs(d)
        for name, text in (("crash.txt", said), ("game_log.txt", app("cat files/logs/*").replace("\0", "")), ("logcat.txt", sh("logcat -d -v threadtime -t 4000"))):
            with open(os.path.join(d, name), "w", encoding="utf-8") as f:
                f.write(text)
        self.dumps(d, 2)

    def dumps(self, d, most):
        """The newest text dumps of crashed programs on the device, copied to the folder d. -> their names"""
        names = [n for n in sh("su 0 ls -t /data/tombstones").split() if re.fullmatch(r"tombstone_\d+", n)][:most]
        for n in names:
            with open(os.path.join(d, n + ".txt"), "w", encoding="utf-8") as f:
                f.write(sh("su 0 cat /data/tombstones/" + n))
        return names

    def program(self):
        """The whole way in an app without the game's program: files, program, Stop and go on, the game."""
        self.missing()
        julius = next(p for p, one in self.dlc if one["number"] == 11)
        self.gone("some dlc")
        for path, name in ((self.kinds["game"][0][0], "the game"), (self.kinds["update"][0][0], "tu"), (julius, "julius")):
            self.put(path, name)
        self.s.tap("Look again")
        text = self.s.until(["Ready to build"], 60)
        self.s.shot("30_ready")
        check("Ready to build" in text and "made on this device" in text, "the page says that the program is made here too")
        start, last, stopped, reopened = time.time(), "", False, False
        self.s.tap("Build the game")
        while time.time() - start < self.a.minutes * 60:
            time.sleep(10)
            text = self.s.text()
            line = next((n for n in text.split("\n") if n.endswith(" %")), "")
            if line and line != last:
                last = line
                memory = re.search(r"MemAvailable:\s+(\d+)", sh("cat /proc/meminfo"))
                print("      %4d s  %s  %s  %s MB free memory" % (time.time() - start, line, text.split("\n")[1][:50] if "\n" in text else "",
                                                                int(memory[1]) >> 10 if memory else "?"), flush=True)
            if line and not stopped and int(line.split()[0]) >= 20:
                stopped = True
                self.s.shot("31_making")
                check(self.tools(), "a tool of the build runs before Stop")
                self.s.tap("Stop", 0, exact=True)
                text = self.s.until(["Stopped"], 60)
                check("What is made stays" in text, "stopped while compiling")
                n = app("ls files/code/objects | wc -l").strip()
                check(n.isdigit() and int(n) > 5 and not self.tools(), "%s files stay, no compiler goes on" % n)
                self.s.tap("Build the game")
            elif line and stopped and not reopened and int(line.split()[0]) >= 25:
                reopened = True
                self.reopened()
            elif text and "\nStop" not in text:   # (the page has Stop as long as it builds; looked at twice)
                time.sleep(3)
                text = self.s.text()
                if text and "\nStop" not in text:
                    break
        self.s.shot("32_made")
        check(stopped and reopened, "Stop and the page's end were both tried")
        if not check("program is made:" in text, "made in %d s: %s" % (time.time() - start, " ".join(text.split("\n")[1:3])[:200])):
            with open(os.path.join(self.out, "program_report.txt"), "w", encoding="utf-8") as f:
                f.write(app("cat files/code/report.txt; ls -la files/code files/code/objects | tail -60"))
            return self.crashes()
        lib = app("ls -la files/code/lib-*").strip()
        check(lib.count(".so") == lib.count("-r-x------") > 7,
              "%d libraries, none can be written to" % lib.count(".so"))
        check("libharmonyrecomp" not in sh("ls -R $(dirname $(pm path %s | cut -d: -f2))" % APP), "the app itself brings none of them")
        log = self.play()
        self.s.shot("33_title")
        size = os.path.getsize(os.path.join(self.out, "33_title.png"))
        check(self.in_front() and size > 60000, "the game starts from its own program, with a picture (%d bytes)" % size)
        maps = sh("run-as %s cat /proc/$(pidof %s)/maps | grep -o '/data/.*libharmonyrecomp.*so' | sort -u" % (APP, APP))
        check("/files/code/lib-" in maps, "its library is the one made here: " + maps.strip()[-120:])
        log = self.play("--play.chapter=1", "--play.character=1", "--play.save=scratch")
        with open(os.path.join(self.out, "program_stage.txt"), "w", encoding="utf-8") as f:
            f.write(log)
        self.s.shot("34_stage")
        maps = sh("run-as %s cat /proc/$(pidof %s)/maps | grep -o '/data/.*libharmonyrecomp.*so' | sort -u" % (APP, APP)).strip().split("\n")
        check(self.in_front() and len(maps) > 1 and all("/files/code/lib-" in m for m in maps),
              "in a stage a character's own part is loaded from there too: %s" % [m.split("/")[-1] for m in maps])
        self.crashes()

    def tools(self):
        """The build's tools that run now. (Not pidof: this Android starts arm64 programs through its translator.)"""
        for _ in range(5):
            said = sh("ps -A -o ARGS | grep '[l]ibtool_'").strip()
            if said:
                break
            time.sleep(0.5)
        return said

    def reopened(self):
        """While it builds: the page's process ends behind another app, the build goes on, a new page finds it."""
        check(re.search(r"PARTIAL_WAKE_LOCK\s+'openhod:build'", sh("dumpsys power")), "the build keeps the processor awake")
        sh("input keyevent HOME")
        time.sleep(3)
        page = sh("pidof " + APP).strip()
        app("kill -9 " + page)
        time.sleep(5)
        check(page and sh("pidof %s" % APP).strip() != page and bool(sh("pidof %s:loader" % APP).strip()) and "isForeground=true" in
              sh("dumpsys activity services " + APP), "the page's process is gone, the build goes on with its notice")
        sh("am start -W -n %s/dev.openhod.app.Files" % APP)   # (not open: that ends the build too)
        text = self.s.until([" %"], 30)
        self.s.shot("31b_reopened")
        check(" %" in text and "\nStop" in text and "Looking at" not in text, "a new page shows how far it is, with Stop")

    def in_front(self):
        return "GameActivity" in sh("dumpsys activity activities | grep topResumedActivity")

    def play(self, *args):
        """Starts the game (args: its command line, for tests). -> its log"""
        self.crashes()
        app("rm -rf files/logs")
        sh("am force-stop %s; logcat -c; logcat -b crash -c" % APP)
        if args:
            sh("am start -n %s/dev.openhod.app.GameActivity --esa args %s" % (APP, ",".join(args)))
        else:
            sh("am start -n %s/dev.openhod.app.Start" % APP)
        for _ in range(60):
            time.sleep(1)
            if self.in_front():
                break
        time.sleep(self.a.wait)
        if args:   # (into a stage: a new player is asked for save data first)
            pad = Pad(self.out)
            try:
                for _ in range(6):   # (a press can get lost while the pad is new; the characters load once the box is gone)
                    if int(app("cat files/logs/* | grep -ac player").strip() or 0) > 12:
                        break
                    pad.press(then=5)
                time.sleep(self.a.load)
            finally:
                pad.close()
        return app("cat files/logs/*")

    def start(self):
        """The icon starts the game at once, twice."""
        for n in (1, 2):
            log = self.play()
            self.s.shot("11_start_%d" % n)
            size = os.path.getsize(os.path.join(self.out, "11_start_%d.png" % n))
            check(self.in_front() and size > 60000, "start %d: the game is in front, with a picture (%d bytes)" % (n, size))
            with open(os.path.join(self.out, "start_%d.txt" % n), "w", encoding="utf-8") as f:
                f.write(log)
        check(APP not in sh("logcat -d -b crash"), "no crash")

    def mods(self):
        """The mods folder: listed, added, on; other kinds are named."""
        if not self.a.mods:
            return check(False, "no --mods folder given")
        app("rm -f files/modloader/hodmods/*")   # (one left by a run before this)
        sh("rm -rf '%s%s'; mkdir -p '%s%s'" % (SHARED, MODS_DIR, SHARED, MODS_DIR))
        names = sorted(n for n in os.listdir(self.a.mods) if re.search(r"\.hod[a-z]+$", n))
        for n in names:
            self.put(os.path.join(self.a.mods, n), n, MODS_DIR)
        self.open()
        self.s.tap("Mods")
        self.s.tap("Choose your mods folder")
        self.s.pick(MODS_DIR)
        mod = next(n for n in names if n.endswith(".hodmod"))
        self.s.until(["Add " + mod], 20)
        text = self.s.text()
        self.s.shot("12_mods_folder")
        check(all(n in text for n in names), "the folder's mod files are listed: %s" % names)
        self.s.tap("Add " + mod)
        time.sleep(8)
        there = app("ls files/modloader/hodmods")
        self.s.shot("13_mod_added")
        check(".hodmod" in there, "the mod is added: " + there.strip())
        self.open()
        self.s.tap("Mods")
        check("Look in your mods folder" in self.s.text() or self.s.tap("Look in your mods folder"), "the folder is remembered")

    def graphics_page(self, name):
        """From a stage: START, Help & Options, Settings, Graphics (the way of the kit gfx_menu_crows). Pictures of its rows."""
        pad = Pad(self.out)
        try:
            pad.press()   # (a jump: a new pad's first press can get lost)
            pad.press(315, 3)
            pad.down()
            pad.press()
            pad.down(2)
            pad.press()
            pad.down(5)
            pad.press(then=3)
            opened = "Graphics page opened" in app("cat files/logs/*")
            self.s.shot(name + "_page")
            if check(opened, "%s: the Graphics page is open" % name):
                pad.down(8)
                self.s.shot(name + "_page_down")
        finally:
            pad.close()

    def camera(self):
        """C-fork-android-cutout, CA1 to CA7: Android's emulated camera hole over the real game in a stage."""
        overlays = re.findall(r"(com\.android\.internal\.(?:display\.cutout\.)?emulation\.\S+)", sh("cmd overlay list"))
        hole = next((o for o in overlays if o.endswith(".pixel_7")), None)
        if not check(bool(hole), "the emulator has the camera hole pixel_7"):
            return
        stage = ("--play.chapter=1", "--play.character=1", "--play.save=scratch")
        toml = app("cat files/OpenHoD.toml").replace("\r", "")   # (adb shell ends lines with \r\n on Windows)

        def area(value):
            text = re.sub(r'(?m)^\s*camera_area.*\n', "", toml if "No such file" not in toml else "")
            text = text.replace("[harmony]\n", '[harmony]\ncamera_area = "%s"\n' % value) if "[harmony]" in text else (
                text + '\n[harmony]\ncamera_area = "%s"\n' % value)
            adb("exec-in", "run-as %s sh -c 'cat > files/OpenHoD.toml'" % APP, input=text.encode())
        sh("settings put system accelerometer_rotation 0")
        turn(1)
        sh("cmd overlay enable --user 0 " + hole)
        time.sleep(4)
        try:
            for value in ("bars", "behind"):
                area(value)
                log = self.play(*stage)
                with open(os.path.join(self.out, "camera_%s.txt" % value), "w", encoding="utf-8") as f:
                    f.write(log)
                shape = re.findall(r"Picture shape auto: the window is (\d+)x(\d+)", log)
                check(bool(shape) and shape[-1] != ("0", "0"), "%s: the log has the window's shape %s" % (value, shape[-1:]))
                self.s.shot("20_%s" % value)
                shown = re.findall(r"type=(statusBars|navigationBars) .*?visible=true", sh("dumpsys window"))
                check(not shown, "%s: no system bar over the game %s" % (value, shown))
                turn(3)
                time.sleep(5)
                self.s.shot("21_%s_turned" % value)
                check(self.in_front(), "%s: turned, the game is still there" % value)
                sh("input swipe 1200 0 1200 500 200")
                time.sleep(6)
                shown = re.findall(r"type=(statusBars|navigationBars) .*?visible=true", sh("dumpsys window"))
                check(not shown, "%s: after a swipe the bars are gone again %s" % (value, shown))
                turn(1)
                time.sleep(2)
                if value == "behind":   # (CA5; F2: the frame rate line, F7: 30 or 60 with a notice of 3 s)
                    sh("input keyevent 132; sleep 2; input keyevent 137; sleep 0.5")
                    self.s.shot("20_behind_line_notice")
                    check("[ui] frame rate:" in app("cat files/logs/*"), "behind: the keys for the frame rate line and the notice arrived")
                    sh("input keyevent 137; sleep 1; input keyevent 132; sleep 4")
                    self.graphics_page("23_hole")
        finally:
            sh("cmd overlay disable --user 0 " + hole)
            time.sleep(4)
        self.play(*stage)
        self.s.shot("22_no_hole")
        self.graphics_page("24_no_hole")
        adb("exec-in", "run-as %s sh -c 'cat > files/OpenHoD.toml'" % APP, input=(toml if "No such file" not in toml else "").encode())
        check(APP not in sh("logcat -d -b crash"), "no crash")
        print("LOOK: 20_* to 22_*: bars of one width, the picture between them; behind: health bars, map and gauges further in; without "
              "a hole the picture fills the screen. 20_behind_line_notice: the frame rate line and the notice are both there, clear of the hole. 23_*, 24_*: the "
              "Graphics page has the camera row with a hole and not without. (Other players' gauges need an online game.)")


def run(a):
    out = os.path.abspath(a.out or os.path.join(A.OUT, "ownfiles", "run"))
    os.makedirs(out, exist_ok=True)
    r = Run(a, out)
    apk = os.path.join(A.OUT, "ownfiles", "ownfiles.apk") if not a.apk else a.apk
    if not os.path.isfile(apk):
        raise SystemExit("no %s: make it first (apk)" % apk)
    if E.booted(DEV):
        raise SystemExit(DEV + " is running already: not started here, nothing done")
    try:
        E.start(DEV)
        time.sleep(8)
        sh("svc power stayon true; input keyevent WAKEUP; wm dismiss-keyguard; settings put secure immersive_mode_confirmations confirmed;"
           "settings put system accelerometer_rotation 0; settings put system user_rotation 0; logcat -G 8M; logcat -c; logcat -b crash -c")
        if not check(b"Success" in adb("install", "-r", apk, t=300), "installed"):
            return
        sh("pm grant %s android.permission.POST_NOTIFICATIONS" % APP)   # (else the first build asks for it, in Android's own words)
        for part in a.parts or PARTS:
            if a.until and time.strftime("%H:%M") >= a.until:
                check(False, "%s was not run: %s has passed" % (part, a.until))
                continue
            print("== " + part, flush=True)
            try:
                before = len(fails)
                getattr(r, "dlc_later" if part == "dlc" else part)()
                if part in ("missing", "build") and len(fails) > before + 1:
                    print("STOPPED: the other parts need this one", flush=True)
                    break
            except Exception as e:   # noqa: BLE001 (the other parts still run)
                check(False, "%s broke off: %r" % (part, e))
    finally:
        for name, command in (("logcat.txt", "logcat -d -v threadtime"), ("crash.txt", "logcat -d -b crash")):
            with open(os.path.join(out, name), "w", encoding="utf-8") as f:
                f.write(sh(command))
        if not a.keep:
            sh("rm -rf '%s%s' '%s%s'" % (SHARED, GAME_DIR, SHARED, MODS_DIR))
            adb("uninstall", APP)
        E.adb(DEV, "emu", "kill", capture_output=True)
    print("%s, pictures and log in %s" % ("%d failed" % len(fails) if fails else "all passed", out))


def apk(a):
    """The game's app as android_app.py packs it, under a name of its own."""
    tree = os.path.abspath(a.tree)
    stage = os.path.join(tree, "out", "stage-android")
    stamp = os.path.join(stage, "openhod.json")
    if not os.path.isfile(stamp):
        raise SystemExit("no openhod.json in %s: android_app.py game makes it" % stage)
    A.APPS["ownfiles"] = (APP, "OpenHoD own files", "harmonyrecomp", "ownfiles.apk")
    libraries = A.game_libraries(tree)
    A.pack("ownfiles", os.path.abspath(a.sdk), A.without_program(libraries, os.path.abspath(a.kit)) if a.kit else libraries,
           "0.0.1-ownfiles", stamp, kit=a.kit and os.path.abspath(a.kit), tree=tree)


def use_toolchain(t):
    """Another checkout's toolchain folder."""
    E.SDK, E.AVD, E.HOME = (os.path.join(t, n) for n in ("android-sdk", "android-avd", "android-home"))
    E.EMU = os.path.join(E.SDK, "emulator", "emulator.exe")
    E.ADB = os.path.join(E.SDK, "platform-tools", "adb.exe")
    A.PYTHON = os.path.join(t, "python-android-3.15.3", "unpacked", "prefix")
    A.KEY = os.path.join(t, "android-keys", "debug.keystore")
    A.fe.ndk_dir = lambda: os.path.join(t, "android-ndk-r30")
    A.phone_libs.TOOLCHAIN, A.phone_libs.PYTHON = t, os.path.join(t, "python-android-3.15.3")
    A.phone_libs.SITE = os.path.join(A.phone_libs.PYTHON, "site")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--toolchain", help="the toolchain folder, when this checkout has none (a worktree)")
    p.add_argument("--work", help="folder for the app made here (default: android_app.py's)")
    sub = p.add_subparsers(dest="op", required=True)
    q = sub.add_parser("apk")
    q.add_argument("--tree", required=True)
    q.add_argument("--sdk", required=True)
    q.add_argument("--kit", help="phone_kit.py's folder: the app makes the game's program itself")
    q = sub.add_parser("run")
    q.add_argument("--packages", required=True)
    q.add_argument("--mods")
    q.add_argument("--apk")
    q.add_argument("--out", default=None)
    q.add_argument("--wait", type=int, default=45, help="seconds the game gets before its picture is taken")
    q.add_argument("--minutes", type=int, default=50, help="how long making the program may take")
    q.add_argument("--load", type=int, default=45, help="seconds a stage gets to load")
    q.add_argument("--until", metavar="HH:MM", help="begin no part after this time")
    q.add_argument("--keep", action="store_true", help="leave the app and the copies on the emulator for the next run")
    q.add_argument("parts", nargs="*", metavar="part")
    a = p.parse_args()
    if a.op == "run" and set(a.parts) - set(PARTS) - {ALONE}:
        p.error("parts are: " + ", ".join(PARTS))
    if a.toolchain:
        use_toolchain(os.path.abspath(a.toolchain))
    if a.work:
        A.OUT = os.path.abspath(a.work)
    apk(a) if a.op == "apk" else run(a)
    return bool(fails)


if __name__ == "__main__":
    sys.exit(main())
