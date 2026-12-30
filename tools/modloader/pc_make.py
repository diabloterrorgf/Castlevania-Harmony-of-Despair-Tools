"""OpenHoD on a Windows PC from the player's own Xbox 360 files: from the picked folder to the copy that plays, and its updates
(docs/research/WINDOWS_BUILD_ON_PC_PLAN.md, 4 and 5). The parts are others': gamepackages.py knows and unpacks the packages, pc_code.py makes
the game's code, forkinstall.py installs, updates and rolls back.

  Maker(home, kit).look(folder, dest or exe)    what the files are, what is missing, the space and the work ahead; changes nothing of the player's
  Maker(home, kit).make(folder, dest or exe)    does it. Stopped or broken off, the next call goes on where it was
  Maker(home, kit).size() / remove()            the made parts kept for later updates

home: a folder of these tools' own. It keeps the few files the code is made from, not the whole game a second time:
  assets/, OpenHoD/   the game's program and its modules, as gamepackages.py lays them     code/   pc_code.py's
  build/                    our program with the made parts: what forkinstall.py takes as a build; gone after the install
kit: the folder recompfork/pc_kit.py made. HoD Tools' download brings it (HoD Editor Files\\openhod_kit), None in a package without it. An
update is unzipped over it, so it is compared with its own list first (_check_kit). The player's packages are only read."""
import contextlib
import json
import os
import shutil
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [p for p in (os.path.dirname(HERE), HERE) if p not in sys.path]   # (in this order: modloader is a folder and a file in it)
from hodlib import gamepackages as G, gamepaths, officialdlc   # noqa: E402
from modloader import forkinstall, gamesettings, phone_code   # noqa: E402
sys.modules.setdefault("phone_code", phone_code)   # (one module under both names: pc_code.py and phone_game.py import it by the short one)
from modloader import pc_code, phone_game   # noqa: E402
phone_code = pc_code.phone_code

PARTS = 150 << 20   # (the made DLLs, 100 MB, and room for what grows with them)
SPARE = 200 << 20
DEEP, MANY = 6, 20000   # (how far a picked folder is looked through)
SLIM = "only_code"   # (in assets: the rest of the game was taken out)
CODE = (".xex", ".xexp", ".dll", ".dllp")
MAKING = ".openhod-making"
LIST = "files.json"   # (in the kit: {file: [bytes, SHA-256]} of all it brings)
KIT_BROKEN = ("HoD Tools isn't whole: %s. Close HoD Tools, unzip its download over it again and let it replace the files. If that doesn't help, "
              "look whether a virus scanner took the file away")


class MakeError(ValueError):
    """Said to the player as it is; .log has a program's own words."""

    def __init__(self, text, log=""):
        super().__init__(text)
        self.log = log


class Stopped(Exception):
    pass


def _size(folder):
    return sum(os.path.getsize(os.path.join(d, n)) for d, _, names in os.walk(folder) for n in names)


def _mb(size):
    return (size >> 20) + 1


def _drive(path):
    return os.path.splitdrive(os.path.abspath(path))[0].lower()


def _there(path):
    """The nearest folder of a path that exists: what says how much room its drive has."""
    path = os.path.abspath(path)
    while not os.path.isdir(path) and os.path.dirname(path) != path:
        path = os.path.dirname(path)
    return path


def files_in(folder):
    """Every file that may be a package or an archive of one -> ([paths], whether the folder was too big to look through)."""
    out, seen, top = [], 0, os.path.abspath(folder)
    for d, dirs, names in os.walk(top):
        if os.path.relpath(d, top).count(os.sep) >= DEEP - 1:
            dirs[:] = []
        dirs.sort()
        for n in sorted(names):
            seen += 1
            if seen > MANY:
                return out, True
            path = os.path.join(d, n)
            try:
                with open(path, "rb") as f:
                    head = f.read(8)
            except OSError:
                continue
            if head[:4] in G.stfs.MAGICS or any(head.startswith(m) for m, _ in G.ARCHIVES):
                out.append(path)
    return out, False


class _Unpack(G.Build):
    """Of a DLC only what the code is made from: the whole of it goes into the copy (forkinstall.place_dlc)."""

    @staticmethod
    def kept(path):
        return path.lower().endswith(CODE) or path.lower().startswith("000info/")

    def _unpack(self, package, to, what, spelled=False, leave=lambda path: False):
        dlc = os.path.dirname(to) == self.work and os.path.basename(to) != "assets"
        for e in package.files if dlc else []:   # (what stays packed is looked through all the same: the game would find the damage only later)
            if self.stop():
                raise G.Stopped()
            if not e["dir"] and not self.kept(e["path"]):
                for _ in package.blocks_of(e):
                    pass
        super()._unpack(package, to, what, spelled, (lambda path: not self.kept(path)) if dlc else leave)


class Maker:
    def __init__(self, home, kit, progress=lambda done, whole, what: None, stop=lambda: False, running=lambda: False, jobs=None, guard=None):
        """progress(done, whole, words); stop() -> True ends it soon; running() -> True while a game runs; guard: held while a copy is changed."""
        self.guard = guard or contextlib.nullcontext()
        self.home, self.kit, self.progress, self.stop, self.running, self.jobs = os.path.abspath(home), kit, progress, stop, running, jobs
        self.assets, self.built = os.path.join(self.home, "assets"), os.path.join(self.home, "build")

    # ---------------------------------------------------------------- what is here
    def _state(self):
        """The packages the files in place come from, {} when there are none."""
        try:
            with open(os.path.join(self.assets, G.STATE), encoding="utf-8") as f:
                state = json.load(f)
        except (OSError, ValueError):
            return {}
        return state if isinstance(state, dict) and os.path.isfile(os.path.join(self.assets, "default.xex")) else {}

    def _whole_game(self):
        return bool(self._state()) and not os.path.exists(os.path.join(self.assets, SLIM)) and gamepaths.valid_game_data(self.assets)

    def _code(self):
        if not self.kit or not os.path.isfile(os.path.join(self.kit, "recipe.json")):
            raise MakeError(KIT_BROKEN % "the part that makes OpenHoD is missing")
        return pc_code.Code(self.home, self.kit, "", pc_code.programs(self.kit), self.progress, self.stop, self.jobs)

    def _check_kit(self, whole=False):
        """Is the kit as it was packed? whole: every file is read, and what an older version left there is taken away: an update is unzipped over it."""
        try:
            with open(os.path.join(self.kit or "", LIST), encoding="utf-8") as f:
                rows = json.load(f)
        except (OSError, ValueError):
            raise MakeError(KIT_BROKEN % "the part that makes OpenHoD is missing") from None
        for n, (size, sha) in rows.items():
            path = os.path.join(self.kit, *n.split("/"))
            if not os.path.isfile(path):
                raise MakeError(KIT_BROKEN % "the file %s is missing" % n)
            if os.path.getsize(path) != size or whole and forkinstall._sha(path) != sha:
                raise MakeError(KIT_BROKEN % "the file %s is damaged or of another version" % n)
        if whole:
            ours = {n.lower() for n in rows}   # (a file unzipped over another keeps that one's capitals)
            for d, _, names in os.walk(self.kit):
                for n in names:
                    path = os.path.join(d, n)
                    if os.path.relpath(path, self.kit).replace(os.sep, "/").lower() not in ours and not (d == self.kit and n in (LIST, "seen.json")):   # (seen.json: our own PC)
                        os.remove(path)

    def _packages(self, folder, exe):
        """[(path, look()'s answer)], whether not everything was looked at. An OpenHoD's own DLC packages count too, and first."""
        own = os.path.join(os.path.dirname(os.path.abspath(exe)), "dlc") if exe else ""
        paths, cut = files_in(folder) if folder else ([], False)
        paths = (files_in(own)[0] if os.path.isdir(own) else []) + [p for p in paths if not (own and forkinstall._inside(p, own))]
        out = []
        for path in paths:
            try:
                with open(path, "rb") as f:
                    one = G.look(f, os.path.getsize(path), os.path.basename(path))
                    if one and one["kind"] == G.DLC:
                        p = G.Package(f, os.path.getsize(path))
                        try:
                            one["bytes"] = sum(e["size"] for e in p.files if not e["dir"] and _Unpack.kept(e["path"]))
                        finally:
                            p.close()
            except (OSError, G.PackageError):
                one = {"kind": "wrong", "name": os.path.basename(path), "why": "can't be read"}
            if one:
                out.append((path, one))
        return out, cut

    def _plan(self, folder, dest, exe):
        """What a run has to do, from what is there. For look() and make() alike."""
        if bool(dest) == bool(exe):
            raise MakeError("choose the new folder for OpenHoD, or the OpenHoD to update")
        if exe and self.kit:   # (said now, not after the work)
            mine, new = forkinstall.installed_info(exe)[1], forkinstall.read_stamp(os.path.join(self.kit, "program")) or {}
            versions = [forkinstall._vkey(s.get("version")) for s in (mine, new)]
            times = [s.get("commit_time") for s in (mine, new)]
            if versions[1] < versions[0] or versions[0] == versions[1] and all(isinstance(t, int) for t in times) and times[1] < times[0]:
                raise MakeError("your OpenHoD (%s) is newer than the one these HoD Tools make (%s): update HoD Tools first" % (mine.get("version"), new.get("version")))
        if folder and not os.path.isdir(folder):
            raise MakeError("the folder %s is not there" % folder)
        found, cut = self._packages(folder, exe)
        sorted_out, state = G.sort_out([one for _, one in found]), self._state()
        take = [found[i] for i in sorted_out["take"]]
        both = sorted_out["ready"]
        same = both and all(state.get(one["kind"]) == one["root"] for _, one in take if one["kind"] != G.DLC)
        unpack = both and (not same or bool(dest) and not self._whole_game())
        build = _Unpack(self.home, [], lambda done, whole, what: self.progress(done, whole, what), self.stop)
        parts = [t for t in take if (unpack if t[1]["kind"] != G.DLC else not build._installed(t[1]))]
        return {"text": sorted_out["text"], "cut": cut, "found": found, "parts": parts, "dlc": [t for t in take if t[1]["kind"] == G.DLC], "build": build,
                "game": both if dest else unpack or bool(state)}   # (a new copy always with the packages: their DLC goes into it)

    @staticmethod
    def _check_dlc(plan, code, exe):
        """An update must not take a DLC's code out of the copy because its package isn't here."""
        have = {one["number"] for _, one in plan["dlc"]} | set(code.dlc())
        top = os.path.join(gamesettings.effective_save_folder(exe), G.CONTENT, "00000002")   # (where the game unpacked its DLC; a finished build brings the code of
        there = [os.path.join(top, n) for n in os.listdir(top)] if os.path.isdir(top) else []   # DLC the player doesn't have too, so that says nothing)
        lost = {one["dlc"] for one in code.recipe["modules"] if one["dlc"] is not None and one["dlc"] not in have and
                os.path.isfile(os.path.join(os.path.dirname(exe), one["library"])) and any(os.path.isfile(os.path.join(d, *one["path"].split("/"))) for d in there)}
        if lost:
            raise MakeError("your OpenHoD has DLC whose packages aren't here (%s): put them into the folder with your Xbox 360 files" %
                            ", ".join(G.DLC_NAMES.get(n, "DLC %s" % n) for n in sorted(lost)))

    def _opened(self, parts):
        """gamepackages.Build's packages; the caller closes the files."""
        return [(one, open(path, "rb"), os.path.getsize(path)) for path, one in parts]

    def _room(self, plan, code, dest, exe):
        """[(folder, bytes needed on its drive, bytes free)], one per drive."""
        plan["build"].packages = [(one, None, 0) for _, one in plan["parts"]]
        program = _size(os.path.join(self.kit, "program")) + PARTS
        here = plan["build"].needs() + (0 if not plan["parts"] and code.done() and code.ready() else code.needs()) + program
        packages = sum(os.path.getsize(path) for path, _ in self._dlc_to_copy(plan["dlc"], dest or os.path.dirname(exe)))
        game = sum(one["bytes"] for _, one in plan["parts"] if one["kind"] != G.DLC) or (_size(self.assets) if dest else 0)
        there = program + 2 * packages + game if dest else 2 * program + 2 * packages   # (an update keeps the old files as a backup)
        target = _there(dest or os.path.dirname(exe))
        needs = {}
        for place, size in ((self.home, here), (target, there)):
            at = needs.setdefault(_drive(place), [place, SPARE])
            at[1] += size
        return [(place, size, shutil.disk_usage(_there(place)).free) for place, size in needs.values()]

    # ---------------------------------------------------------------- for the page
    def look(self, folder=None, dest=None, exe=None):
        """{"text", "lines", "ready"}: words for the player, and whether make() can do something. Raises MakeError."""
        try:
            return self._look(folder, dest, exe)
        except forkinstall.InstallError as e:
            raise MakeError(str(e)) from e

    def _look(self, folder, dest, exe):
        self._check_kit()
        plan, code = self._plan(folder, dest, exe), self._code()
        if exe and plan["game"]:
            self._check_dlc(plan, code, exe)
        lines = (list(plan["text"]) if folder or not plan["game"] else []) + \
            (["This folder is very big: not all of it was looked at. Choose the folder the packages are in."] if plan["cut"] else [])
        if not plan["game"]:
            return {"text": "Your Xbox 360 files are needed again to make another copy." if self._state() and dest and not folder else
                    "Something is missing.", "lines": lines, "ready": False}
        new = [one["title"] for _, one in plan["parts"] if one["kind"] == G.DLC]
        if exe and not plan["parts"] and code.ready() and self._up_to_date(code, exe) and not self._dlc_to_copy(plan["dlc"], os.path.dirname(exe)):
            return {"text": "OpenHoD is up to date.", "lines": lines, "ready": False}
        count = code.missing() if not plan["parts"] else None
        lines.append(phone_game.AGAIN % count if count and 0 < count[0] < count[1] else phone_game.NONE if count and not count[0] else
                     "The game's program is made on this PC from your files, once. That takes a few minutes on a fast PC and up to half an hour on a slow "
                     "one. Shortly after it began, this page says how long is left. You can stop at any time and go on later.")
        ready = True
        for place, need, free in self._room(plan, code, dest, exe):
            ready = ready and need <= free
            lines.append("Space on drive %s %d MB needed, %d MB free.%s" % (
                os.path.splitdrive(place)[0] or place, _mb(need), free >> 20, "" if need <= free else " That is %d MB too little." % _mb(need - free)))
        return {"text": "There isn't enough space." if not ready else "New: %s." % ", ".join(new) if exe and new else "Ready.", "lines": lines, "ready": ready}

    # ---------------------------------------------------------------- the work
    def make(self, folder=None, dest=None, exe=None, save_location="install", old_saves=None, old_exe=None):
        """-> {"exe", "text", "notes"}. Raises MakeError with words for the player, or Stopped."""
        try:
            return self._make(folder, dest, exe, save_location, old_saves, old_exe)
        except (G.Stopped, phone_code.Stopped):
            raise Stopped() from None
        except phone_code.CodeError as e:
            raise MakeError(str(e), e.log) from e
        except (G.PackageError, forkinstall.InstallError, gamesettings.SettingsError) as e:
            raise MakeError(str(e)) from e
        except PermissionError as e:   # (Windows: another program holds the file)
            raise MakeError("another program holds the file %s, a virus scanner for example: wait a moment, then go on" % (e.filename or ""), repr(e)) from e
        except OSError as e:
            if e.errno == 28 or getattr(e, "winerror", 0) == 112:
                raise MakeError("the drive is full: free some space, then go on", repr(e)) from e
            raise MakeError("a file can't be read or written (%s): try again" % (e.strerror or "unknown reason"), repr(e)) from e

    def _make(self, folder, dest, exe, save_location, old_saves, old_exe):
        os.makedirs(self.home, exist_ok=True)
        self._check_kit(whole=True)
        plan, code = self._plan(folder, dest, exe), self._code()
        if not plan["game"]:
            raise MakeError("the game or its title update is missing in the folder you chose" if folder else "choose the folder with your Xbox 360 files first")
        if exe:
            self._check_dlc(plan, code, exe)
        if dest:
            if not os.path.isabs(dest):
                raise MakeError("choose the new folder for OpenHoD as a full path, such as D:\\Games\\OpenHoD")
            self._check_dest(dest, [old_exe and os.path.dirname(os.path.abspath(old_exe))])   # (said now, not after the work)
            if old_saves and forkinstall._inside(dest, old_saves):
                raise MakeError("%s is in the save folder %s, which is copied into the new copy: pick a folder outside it" % (dest, old_saves))
        for place, need, free in self._room(plan, code, dest, exe):
            if need > free:
                raise MakeError("there isn't enough space on drive %s %d MB more are needed" % (os.path.splitdrive(place)[0] or place, _mb(need - free)))
        if plan["parts"]:
            opened = self._opened(plan["parts"])
            try:
                plan["build"].packages = opened
                said = plan["build"].run()
            finally:
                for _, f, _ in opened:
                    f.close()
            broken = [one["title"] for _, one in plan["parts"] if one["kind"] == G.DLC and not plan["build"]._installed(one)]
            if broken:   # (its characters and stages would lack their code)
                raise MakeError("%s Copy it to this PC again, or take it out of the folder." % said)
        code.run()
        if self.stop():
            raise Stopped()
        self._assemble(code)
        with self.guard:
            if self.running():
                raise MakeError("everything is made. Close the game, then go on: only the last step is left")
            self.progress(0, 1, "Putting OpenHoD in place")
            done = self._install(dest, save_location, old_saves, old_exe, plan["dlc"]) if dest else self._update(exe)
            copied = done.pop("dlc") if dest else self._copy_dlc(plan["dlc"], os.path.dirname(exe))   # (one that fails here is copied by the next run: look() sees it)
            unpacked = forkinstall.place_dlc(done["exe"])   # (after the rename: the save folder may lie in the copy)
        if copied:
            done["notes"].append("%d DLC package%s copied to its dlc folder" % (copied, "" if copied == 1 else "s"))
        done["notes"] += [n for n in [unpacked] if n]
        try:   # (the copy is whole: what can't be taken away now goes with the next run)
            self._slim()
        except OSError:
            pass
        shutil.rmtree(self.built, ignore_errors=True)
        self.progress(1, 1, "Done")
        return done

    def _assemble(self, code):
        """The build: our program from the kit, the parts made here, and the list that says whether it is whole."""
        shutil.rmtree(self.built, ignore_errors=True)
        shutil.copytree(os.path.join(self.kit, "program"), self.built)
        made = code.done()
        for n in made["libraries"]:
            shutil.copyfile(os.path.join(code.top, made["folder"], n), os.path.join(self.built, n))
        rows = {}
        for n in sorted(os.listdir(self.built)):
            path = os.path.join(self.built, n)
            if n.lower().endswith((".exe", ".dll")):
                rows[n] = [os.path.getsize(path), forkinstall._sha(path)]
        with open(os.path.join(self.built, forkinstall.FILES), "w", encoding="utf-8", newline="\n") as f:
            json.dump({"exe_sha256": rows[os.path.basename(forkinstall.program_in(self.built))][1], "files": rows}, f)

    def _up_to_date(self, code, exe):
        """The copy has the kit's program and the parts made here."""
        folder, made = os.path.dirname(os.path.abspath(exe)), code.done()
        pairs = [(os.path.join(code.top, made["folder"], n), n) for n in made["libraries"]] + \
            [(os.path.join(self.kit, "program", n), n) for n in os.listdir(os.path.join(self.kit, "program")) if n.lower().endswith((".exe", ".dll"))]
        return all(os.path.isfile(os.path.join(folder, n)) and os.path.getsize(p) == os.path.getsize(os.path.join(folder, n)) and
                   forkinstall._sha(p) == forkinstall._sha(os.path.join(folder, n)) for p, n in pairs)

    @staticmethod
    def _dlc_to_copy(dlc, folder):
        """[(package, its place in the copy's dlc folder)] of those that aren't there."""
        top = os.path.join(folder, "dlc")
        pairs = [(path, os.path.join(top, officialdlc.own_file_name(path))) for path, _ in dlc if not forkinstall._inside(path, top)]
        return [(path, to) for path, to in pairs if not os.path.exists(to)]

    def _copy_dlc(self, dlc, folder):
        """-> how many packages came into the copy's dlc folder."""
        pairs = self._dlc_to_copy(dlc, folder)
        for path, to in pairs:
            forkinstall._put(path, to)
        return len(pairs)

    def _check_dest(self, dest, protected):
        if forkinstall._inside(dest, self.home) or forkinstall._inside(self.home, dest):
            raise MakeError("%s is a folder of HoD Tools: pick a new empty folder for OpenHoD" % dest)
        return forkinstall._check_dest(dest, protected)   # (the folder with the packages may hold it: they are only read)

    def _install(self, dest, save_location, old_saves, old_exe, dlc):
        """Made beside its place and renamed at the end: a PC that goes off meanwhile leaves no half copy there."""
        dest = self._check_dest(dest, [])
        beside = dest.rstrip("\\/") + MAKING
        shutil.rmtree(beside, ignore_errors=True)
        try:
            done = forkinstall.install(self.built, beside, self.assets, save_location=save_location, old_saves=old_saves, old_exe=old_exe)
            os.remove(os.path.join(beside, "assets", G.STATE))
            copied = self._copy_dlc(dlc, beside)
            if os.path.isdir(dest):   # (empty: _check_dest)
                os.rmdir(dest)
            os.rename(beside, dest)
        except BaseException:
            shutil.rmtree(beside, ignore_errors=True)
            raise
        return {"exe": forkinstall.program_in(dest), "text": "OpenHoD is ready.", "notes": [n.replace(beside, dest) for n in done["notes"]], "dlc": copied}

    def _update(self, exe):
        folder = os.path.dirname(os.path.abspath(exe))
        if forkinstall._same_files(self.built, folder):
            return {"exe": exe, "text": "OpenHoD's program is up to date.", "notes": []}
        build = forkinstall.check_build(exe, self.built)["build"]   # (whole, not older, room for the backup)
        done = forkinstall.apply_update(exe, build)
        return {"exe": done["exe"], "text": "OpenHoD is updated. Your saves and settings are as they were.",
                "notes": ["the files before the update are kept in %s" % done["backup"]] + done.get("taken", []) + [n for n in [done.get("note")] if n]}

    def _slim(self):
        """Takes the game's pictures, sounds and so on out again: the copy has them, and only the code is made from what stays."""
        if not self._state():
            return
        open(os.path.join(self.assets, SLIM), "w").close()
        for d, _, names in os.walk(self.assets, topdown=False):
            for n in names:
                if not n.lower().endswith(CODE) and n not in (SLIM, G.STATE):
                    os.remove(os.path.join(d, n))
            if not os.listdir(d):
                os.rmdir(d)

    # ---------------------------------------------------------------- the made parts
    def size(self):
        """Bytes the kept parts take. (The kit is a part of HoD Tools and stays: an update would bring it back.)"""
        return _size(self.home) if os.path.isdir(self.home) else 0

    def remove(self):
        """Takes them away. OpenHoD plays on; its next update needs the player's files again and makes everything anew. -> bytes freed."""
        before = self.size()
        if before:
            shutil.rmtree(self.home)
        return before - self.size()


# ---------------------------------------------------------------- for the Mod Loader's page
def find_kit(top=os.path.dirname(os.path.dirname(HERE))):
    """The kit beside the tools folder, where HoD Tools' download has it. None in a package without it (Linux, Android)."""
    path = os.path.join(top, "openhod_kit")
    return path if os.path.isfile(os.path.join(path, "recipe.json")) or os.path.isfile(os.path.join(path, LIST)) else None


class Job:
    """The one run at a time. The page starts it and asks how it goes; closing the page doesn't stop it, closing HoD Tools does, and the next goes on."""

    def __init__(self):
        self.lock, self.thread, self.stopping = threading.Lock(), None, False
        self.state = {"done": 0, "whole": 1, "what": "", "failed": "", "stopped": False, "result": None}

    def running(self):
        return bool(self.thread and self.thread.is_alive())

    def status(self):
        return dict(self.state, running=self.running())

    def _progress(self, done, whole, what):
        self.state.update(done=done, whole=max(whole, 1), what=what)

    def start(self, home, kit, running, then=lambda result: None, guard=None, **asked):
        """asked: Maker.make's. then(result) follows a good end, in the job."""
        with self.lock:
            if self.running():
                raise MakeError("OpenHoD is being made already")
            self.stopping, self.state = False, {"done": 0, "whole": 1, "what": "Looking at your files", "failed": "", "stopped": False, "result": None}
            maker = Maker(home, kit, self._progress, lambda: self.stopping, running, guard=guard)

            def run():
                try:
                    result = maker.make(**asked)
                    try:
                        then(result)
                    except Exception as e:  # noqa: BLE001  (the copy is there all the same)
                        result["notes"].append("the Mod Loader could not switch to it (%s): choose it in Settings" % e)
                    self.state["result"] = result
                except Stopped:
                    self.state["stopped"] = True
                except Exception as e:  # noqa: BLE001  (told on the page)
                    self.state["failed"] = str(e) if isinstance(e, ValueError) else "%s: %s" % (type(e).__name__, e)
                    self._log(home, e)
            self.thread = threading.Thread(target=run, daemon=True)
            self.thread.start()

    @staticmethod
    def _log(home, e):
        """The programs' own words, for whoever helps the player."""
        try:
            with open(os.path.join(home, "last_error.txt"), "w", encoding="utf-8") as f:
                f.write("%s\n%s\n%s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), e, getattr(e, "log", "") or repr(e)))
        except OSError:
            pass

    def stop(self):
        self.stopping = True
