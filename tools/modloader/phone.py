"""The Mod Loader inside OpenHoD's Android app (docs/research/ANDROID_MOD_LOADER_PLAN.md): the PC's own code, asked by the
app's screens instead of the browser page. No server, no game: it adds mods and gets the files of a start ready.

  py -3 -I tools/modloader/phone.py FOLDER add FILE     a .hodmod: checked, then in the list, off; a .hodchapter or .hodmusic:
                                                        into the game (phone_content.py, with more commands for these)
  py -3 -I tools/modloader/phone.py FOLDER remove ID
  py -3 -I tools/modloader/phone.py FOLDER list         the mods, whether they are on, and why one can't run
  py -3 -I tools/modloader/phone.py FOLDER prepare      the files of a start -> FOLDER/modloader/start.json
  (online, online_start JSON, online_match, online_drop: phone_online.py)
  (profiles, overlaps, updates and more that the PC's page has: phone_extras.py)
  (online_room: beside a running online game, until it ends; from the app only; phone_room.py)
  (game_look, game_build: the player's game packages, from the app only; phone_game.py)

FOLDER is the app's own folder: assets/ (the game), OpenHoD/ (saves, DLC, installed packages), openhod.json (what this
build of the game can do), modloader/ (this Mod Loader's data). The app also writes app.json beside the unpacked tools:
{"lib": its libraries' folder}; kit/ beside it is what a device builds the game's program with, and here a character's template
module (hodlib/phonekit.py). Without a kit such a mod is refused. prepare writes modloader/progress.json, its step of how many
(class Steps), and while it builds it looks for the file modloader/stop, as phone_content.py does. The answer is one JSON line: {"ok", "text", ...}.
run() is what the app calls. One call per process: the folders are fixed when modloader.py is imported."""
import json
import os
import re
import shutil
import sys
import tempfile
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(TOOLS)
if HERE not in sys.path:
    sys.path.append(HERE)
import phone_games  # noqa: E402
PROGRAM = "openhod.program"   # (stands for the game's program, which on a phone is a library inside the app: the PC's code
# wants a file, and finds openhod.json and hodmods/ beside it. OpenHoD, its name elsewhere, is the save folder here)
CHANGED = "changed"
# (what hodmod.Exe takes for OpenHoD off Windows: a program no mod writes into, whose abilities openhod.json names)
STAND_IN = b"\x7fELF: stands for the game's program, which is inside the app.\n"
BUILT_PART = "it needs a part that is built on a PC, so it can't run on this device"
CODE_ENEMIES = ("%s compiled code, which can't run on this device (enemies that run on a script and copies of DLC enemies in a mod of format 2 "
                "can: ask the mod's author for such a version)")


NO_DLC = ("mods with items have to wait until your DLC is added: on the app's first screen press Look for new DLC, "
          "then try again")


SURE_KEYS = re.compile(r"F([1-9]|1\d|2[0-4])|NUM\d|SHIFT|CTRL|ALT|SPACE|TAB|ENTER|ESC|BACKSPACE|INSERT|DELETE|HOME|END|PAGEUP|PAGEDOWN")
OTHER_KEYS = re.compile(r"[A-Z0-9]|UP|DOWN|LEFT|RIGHT")

PC_EXTRAS = ("profiles", "overlaps", "char_order", "chapter_music", "updates", "updates_read", "update_get", "update_put", "update_back")
_ML = [None]    # (the Mod Loader's module, once it is open)
KIT = [False]   # (this app can build a character's template module)


class PhoneError(Exception):
    """Said to the player as it is."""


def _write(path, value):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".new", "w", encoding="utf-8", newline="\n") as f:
        json.dump(value, f, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(path + ".new", path)


def _read(path):
    """The file's JSON object, {} when there is none. A damaged one is said, never written over."""
    try:
        with open(path, encoding="utf-8") as f:
            v = json.load(f)
    except FileNotFoundError:
        return {}
    except ValueError:
        raise PhoneError("%s is damaged" % os.path.basename(path)) from None
    if not isinstance(v, dict):
        raise PhoneError("%s is damaged" % os.path.basename(path))
    return v


def _app():
    """What the app wrote about itself (LoaderService.java), {} in a test without an app."""
    try:
        with open(os.path.join(ROOT, "app.json"), encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


def _marks(lib, kit):
    """The texts the PC's code looks for in the game's program itself (hodmods.fork_has) and finds here in the program's
    library, or in our half of it where the program is made on the device. Looked for once per version of the app."""
    from hodlib import kinds
    kept = os.path.join(ROOT, "program_marks.json")
    if not os.path.exists(kept):
        path = next((p for p in (os.path.join(kit, "ours", "harmonyrecomp.o"), os.path.join(lib, "libharmonyrecomp.so")) if os.path.isfile(p)), None)
        if not path:
            return []
        with open(path, "rb") as f:
            data = f.read()
        _write(kept, {"marks": [m.decode("ascii") for m in (kinds.UUID_ROWS_MARK,) if m in data]})
    return [m.encode("ascii") for m in _read(kept)["marks"]]


def _libraries(folder, lib):
    """The SDK's libraries beside the stand-in, where the PC's code looks for them: a module is checked against them, and
    modules.txt names their build. Links: the app's folder is another one after each update."""
    names = [n for n in os.listdir(lib) if n.endswith(".so") and n.startswith("librex")]
    for n in os.listdir(folder):
        if n.startswith("librex") and n.endswith(".so") and n not in names:
            os.remove(os.path.join(folder, n))
    for n in names:
        path, link = os.path.join(lib, n), os.path.join(folder, n)
        if os.name == "nt":   # (the tests)
            if not os.path.exists(link):
                shutil.copy2(path, link)
        elif not os.path.islink(link) or os.readlink(link) != path:
            if os.path.lexists(link):
                os.remove(link)
            os.symlink(path, link)


def _builder(folder, app, kit):
    """Template modules are built with the app's kit from here on."""
    from hodlib import phonekit
    lib, tool = app["lib"], os.path.join(app["lib"], "libtool_llvm.so")
    data = os.path.join(folder, "modloader")
    phonekit.use(os.path.join(folder, "assets"), kit, lib, os.path.join(data, "player_modules"), app.get("programs") or {
        "rexglue": [os.path.join(lib, "libtool_rexglue.so")], "clang": [tool, "clang++"], "ld": [tool, "ld.lld"],
        "hodxex": [os.path.join(lib, "libtool_hodxex.so")]}, lambda: os.path.exists(os.path.join(data, "stop")))
    KIT[0] = True


def _home(folder):
    """The app's folder by the name that the game has for it. Android calls it /data/user/0/... and /data/data/...; the game takes the resolved name
    (SDL_GetAndroidInternalStoragePath) and compares it with the ones we write, as text: by the other name no file that a mod changes was ever used."""
    return os.path.realpath(folder)


def _open(folder):
    """The Mod Loader on the app's folders."""
    folder = _home(folder)
    sys.path[:0] = [p for p in (TOOLS, HERE) if p not in sys.path]
    from hodlib import buildtarget
    game, content = os.path.join(folder, "assets"), os.path.join(folder, buildtarget.FOLDER)
    if not os.path.isfile(os.path.join(game, "default.xex")):
        raise PhoneError("the game's files are not here yet")
    if not os.path.isfile(os.path.join(folder, "openhod.json")):
        raise PhoneError("openhod.json is missing: install the app again")
    data, program = os.path.join(folder, "modloader"), os.path.join(folder, PROGRAM)
    os.makedirs(data, exist_ok=True)
    os.makedirs(content, exist_ok=True)
    app, kit = _app(), os.path.join(ROOT, "kit")
    if app:
        _libraries(folder, app["lib"])
    try:
        with open(program, "rb") as f:
            there = f.read().startswith(STAND_IN)
    except OSError:
        there = False
    if not there:
        with open(program, "wb") as f:
            f.write(STAND_IN)
    tempfile.tempdir = os.path.join(data, "tmp")   # (Android has no /tmp; one that broke off leaves its files: gone here)
    shutil.rmtree(tempfile.tempdir, ignore_errors=True)
    os.makedirs(tempfile.tempdir)
    for name in ["imports", "online_out"] + [n for n in os.listdir(data) if n.startswith("hodlist_")]:   # (a room's files: the app ends that process with the game, in the middle of one too)
        shutil.rmtree(os.path.join(data, name), ignore_errors=True)
    os.environ["TMPDIR"] = tempfile.tempdir   # (for the compiler)
    paths = {"exe": program, "content_root": content}
    config = os.path.join(data, "config.json")
    try:
        kept = _read(config)
    except PhoneError:   # (it holds nothing of the player's here)
        kept = {}
    _write(config, dict(kept, **paths))
    _write(os.path.join(ROOT, "paths.json"), dict(paths, game_data=game))   # (the tools' folder: this app's alone)
    os.environ["HOD_LOADER_DATA"] = data
    try:
        import numpy  # noqa: F401
        import PIL.Image  # noqa: F401
    except ImportError:
        for name in [n for n in sys.modules if n.split(".")[0] in ("numpy", "PIL")]:
            del sys.modules[name]
        sys.path.insert(0, os.path.join(HERE, "phone_standins"))
    from modloader import modloader   # (the folder's module)
    _ML[0] = modloader
    from hodlib.scratch import ownrom
    ownrom.KEPT = os.path.join(data, "roms")   # (the player's own games, whole, one copy of each: phone_content take_rom)
    if app:
        text = b"".join([STAND_IN] + [m + b"\n" for m in _marks(app["lib"], kit)])
        with open(program, "rb") as f:
            there = f.read() == text
        if not there:
            with open(program, "wb") as f:
                f.write(text)
        if os.path.isfile(os.path.join(kit, "recipe.json")):
            _builder(folder, app, kit)
    return modloader


def _never(mod):
    """What a listed mod has that no phone can run or make, or None. Enemies: only those with a module of their own."""
    from hodlib import cotmkit
    m = getattr(mod.get("patch"), "m", None) or {}
    # (the manifest as written: hodlib/resources.py's defaults for what it leaves out)
    why = phone_games.never(m)
    if why:
        return why
    spec = cotmkit.spec_of(m, mod.get("builtin"))
    code = cotmkit.compiled(spec) if spec else []
    if code:
        return CODE_ENEMIES % ("%s %s" % ("its enemy" if len(code) == 1 else "its enemies", ", ".join(code[:5])) +
                               (" and %d more" % (len(code) - 5) if len(code) > 5 else "") + (" needs" if len(code) == 1 else " need"))
    new = m.get("mod2")
    return BUILT_PART if (new.characters if new else m.get("characters")) and not KIT[0] else None


phone_games.UNFIT[0] = _never


def _why(mod):
    """Why a listed mod can't run on a phone, or None."""
    never = _never(mod)
    if never:
        return never
    if mod.get("status") == "needs-files":
        asked = phone_games.need(_ML[0], mod)
        if asked and asked["required"]:
            return phone_games.words(asked)
    return mod.get("reason") or None if mod.get("status") not in ("compatible", "potential") else None


def _cant_now(mod):
    """Why a mod can't be turned on now, or None: no phone can run it, or the player's own copy of a game is still to be chosen."""
    return _never(mod) or (_why(mod) if mod.get("status") == "needs-files" else None)


def _for_keyboard(option):
    """Whether an option chooses a key: each choice names one as scripts do (hod.key, bh_debugview.h) or none, and at least one
    is a key nothing else is called like (a letter, a digit or a direction alone may mean something else)."""
    values = [c["value"] for c in option["choices"]]
    return any(SURE_KEYS.fullmatch(v) for v in values) and all(v in ("off", "") or SURE_KEYS.fullmatch(v) or OTHER_KEYS.fullmatch(v) for v in values)


def _mods(ml, cfg):
    """The mods as the app hears of them. Those that can never run here are also written down with the reason: the page
    reads that (ModList.java) without starting Python, and locks their switch. A missing DLC or a clash with another mod is
    not among them: that can change without this being asked again, and the start says it."""
    listed = [m for m in ml.HODMODS.list(cfg) if not m.get("built_in")]   # (part of the game: in no list)
    mods = [{"id": m["id"], "title": m["title"], "on": bool(m.get("enabled")), "problem": _why(m), "builtin": bool(m.get("builtin")),
             "uuid": m.get("uuid")} for m in listed]
    _write(os.path.join(os.environ["HOD_LOADER_DATA"], "problems.json"), {m["id"]: why for m in listed for why in [_never(m)] if why})
    # (what the page asks for: the player's own copy of a game)
    asked = {m["id"]: need for m in listed for need in [phone_games.need(ml, m)] if need}
    for m in mods:
        m["asks"] = asked.get(m["id"])
    _write(os.path.join(os.environ["HOD_LOADER_DATA"], phone_games.NEEDS), asked)
    from hodlib import builtinmods   # (by uuid and by id: the page leaves them out of its list, whoever put the file there)
    _write(os.path.join(os.environ["HOD_LOADER_DATA"], "built_in.json"), builtinmods.names(cfg.get("exe")))
    # (what the player can choose in each, as the PC's page shows it: OptionsActivity.java. Android gives scripts no keyboard)
    _write(os.path.join(os.environ["HOD_LOADER_DATA"], "options.json"),
           {m["id"]: [dict(o, keyboard=True) if _for_keyboard(o) else o for o in m["options"]] for m in listed if m.get("options")})
    return mods


def _stop(data):
    """-> whether the page's Stop was pressed, asked while a mod's files are made."""
    return lambda: os.path.exists(os.path.join(data, "stop"))


def _telling(data):
    """-> the step a mod's making is at, for the page."""
    def tell(what):
        try:
            _write(os.path.join(data, "progress.json"), {"done": 0, "whole": 1, "what": what})
        except OSError:
            pass
    return tell


def _add(ml, cfg, path):
    with open(path, "rb") as f:
        r = ml.HODMODS.add(f.read(), os.path.basename(path))
    mods, bad = _mods(ml, cfg), []
    if any((m["asks"] or {}).get("here") for m in mods):   # (its game's copy is kept already)
        from hodlib import resrecipes
        data = os.environ["HOD_LOADER_DATA"]
        try:
            _made, bad = phone_games.fill_all(ml, cfg, _telling(data), _stop(data))
        except resrecipes.Stopped:   # (the mod is here; its row has a button that makes its files)
            pass
        finally:
            if os.path.exists(os.path.join(data, "progress.json")):
                os.remove(os.path.join(data, "progress.json"))
        mods = _mods(ml, cfg)
    got = next((m for m in mods if m["id"] == (r.get("id") if isinstance(r, dict) else getattr(r, "id", r))), None)
    asked = (got or {}).get("asks") or {}
    return {"text": "%s was added. Turn it on to use it.%s" % (got["title"] if got else "The mod", " " + asked["text"] if asked.get("text") else "") if not (got and got["problem"])
            else "%s was added, but %s." % (got["title"], "; ".join(bad) or got["problem"]), "id": got and got["id"], "mods": mods}


def _content(ml, cfg):
    """The chapters and music packs (phone_content.py)."""
    import phone_content
    def unfit(mods=None):   # (asked each time: one file of several may add such a mod, and the next one need it)
        return {m["uuid"]: m["title"] for m in mods or ml.HODMODS.list(cfg) if m.get("uuid") and _never(m)}
    return phone_content.Content(ml, cfg, lambda path: _add(ml, cfg, path)["text"], unfit)


def _changed(data):
    """The app prepares again before the game's next start (ModList.java): what is in place isn't the player's choice now."""
    with open(os.path.join(data, CHANGED), "w") as f:
        f.write("1\n")


def _half_done(ml, cfg):
    """Half a level, music pack or mods' package, which an install leaves in the game's folder when Android ends the app in the middle of it: gone before
    anything else is done. Nobody else installs here (this process has the lock), so its age doesn't count. chapterpack.sweep_leftovers spares the young
    ones, and it runs inside an install, after phone_content._room() has asked for the very space that they hold."""
    top = ml.marketplace(cfg)
    for name in os.listdir(top) if os.path.isdir(top) else []:
        if name.startswith("hodmod_"):
            shutil.rmtree(os.path.join(top, name), ignore_errors=True)


class Steps:
    """How far prepare is, for the app's page: progress.json {"done", "whole", "what"} and, inside a step that knows it, {"part",
    "parts"}. Only what is really behind it counts. The steps' times go into the answer, which the app writes into Android's log."""
    WHAT = ("reading the mods", "keeping a copy of your saves", "getting the mods' files ready", "checking what is installed",
            "getting the chapters ready", "writing the game's start")

    def __init__(self, data):
        self.path, self.at, self.began, self.times = os.path.join(data, "progress.json"), -1, time.monotonic(), []
        self.stop, self.inside = os.path.join(data, "stop"), 0

    def next(self):
        self.stopped()
        self._time()
        self.at, self.inside = self.at + 1, 0
        self.say(self.WHAT[self.at])

    def say(self, what, part=0, parts=0):
        now = {"done": self.at, "whole": len(self.WHAT), "what": what}
        if parts:   # (never back: a build may begin before the last one is counted as done)
            self.inside = max(self.inside, part * 1000 // parts)
            now.update(part=self.inside, parts=1000)
        try:
            with open(self.path + ".new", "w", encoding="utf-8") as f:
                json.dump(now, f)
            os.replace(self.path + ".new", self.path)
        except OSError:   # (only the bar: a full device is told by the step that needs the space)
            pass

    def stopped(self):
        """The page's Stop counts between two steps and while something is built."""
        if os.path.exists(self.stop):
            raise PhoneError("stopped. The mods are prepared again before the game starts")

    def _time(self):
        now = time.monotonic()
        if self.at >= 0:
            self.times.append([self.WHAT[self.at], round((now - self.began) * 1000)])
        self.began = now

    def end(self):
        self._time()
        for path in (self.path, self.path + ".new", self.stop):
            if os.path.exists(path):
                os.remove(path)
        return self.times


def _packages(ml, cfg, steps):
    """The mods' packages in place, with the template modules of the characters that are on: one that isn't here yet is built,
    which takes minutes, once for each template and version of the game. -> what could not be put right."""
    from hodlib import moduletarget, playerhost
    run, seen = moduletarget.RUN, {}   # (run: phonekit.Runner, where there is a kit)
    before = getattr(run, "builds", 0)
    with playerhost._JLOCK:   # (a build the player stopped is no failure to tell now: it starts again)
        for k in [k for k, j in playerhost._JOBS.items() if j["state"] == "failed"]:
            del playerhost._JOBS[k]
    while True:
        bad = []
        ml.hodmod_packages_sync(cfg, bad)
        wrong = [b for b in bad if b not in ml._PKG_BUILDING]
        if not bad:
            return bad
        # (the PC's page looks again and again; here the start waits. The builds run one after the other)
        while True:
            with playerhost._JLOCK:
                seen.update({k: j["state"] for k, j in playerhost._JOBS.items()})
                threads = [j["thread"] for j in playerhost._JOBS.values() if j["state"] == "running"]
            if not threads:
                break
            ready = sum(s != "running" for s in seen.values())
            files = run.whole if getattr(run, "builds", 0) - before > ready else 0   # (else still the last one's)
            made = min(run.done, files) if files else 0
            steps.say("making new character %d of %d ready, only this first time%s" % (
                min(ready + 1, len(seen)), len(seen), " (%d of %d files)" % (made, files) if files else ""),
                ready * 1000 + (made * 1000 // files if files else 0), len(seen) * 1000)
            threads[0].join(0.5)
        if wrong:   # (told once the others' builds are done: they are kept for the next time)
            with playerhost._JLOCK:
                failed = [str(j["msg"]) for j in playerhost._JOBS.values() if j["state"] == "failed"]
            return wrong + ["a character's program part could not be built (%s)" % m for m in failed if m]
        steps.stopped()


def _lacking(chapters, mods):
    """The chapters in the game that need a mod that is off -> [(chapter's title, [the mods' titles])]."""
    on, out = {str(m[k]).lower() for m in mods if m["on"] for k in ("id", "uuid") if m.get(k)}, []
    for one in chapters:
        off = [n["title"] for n in one["needs"] if not {str(n.get(k)).lower() for k in ("id", "uuid") if n.get(k)} & on] if one["on"] else []
        if off:
            out.append((one["title"], off))
    return out


def _needed(chapters, mods):
    """Refuses the start while a chapter in the game needs a mod that is off (start_setup would too, in the PC page's words)."""
    lines = ["%s needs %s: turn %s on under Mods, or take the chapter out or remove it there" % (title, " and ".join(off), "it" if len(off) == 1 else "them")
             for title, off in _lacking(chapters, mods)]
    if lines:
        raise PhoneError("; ".join(lines))


def _prepare(ml, cfg, data):
    """What the PC does between the press of Start and the game's own start (modloader.launch_game)."""
    steps = Steps(data)
    try:
        out = _prepared(ml, cfg, data, steps)
    finally:
        times = steps.end()
        print("prepare: %s" % ", ".join("%s %d ms" % (what, ms) for what, ms in times), file=sys.stderr, flush=True)
    return dict({"text": out.pop("text"), "times": times}, **out)   # (in front: Android cuts a long line of its log)


def _prepared(ml, cfg, data, steps):
    start = os.path.join(data, "start.json")
    _changed(data)   # (gone at the end: a run that broke off is done again before the game starts)
    steps.next()
    if os.path.exists(start):   # (never an old start's values beside new files)
        os.remove(start)
    mods = _mods(ml, cfg)
    if any(m["on"] and (m["asks"] or {}).get("here") for m in mods):   # (a new version of a mod that is on takes other files: the copy is kept)
        phone_games.fill_all(ml, cfg, steps.say, _stop(data))
        mods = _mods(ml, cfg)
    for m in mods:
        if m["on"] and m["problem"]:
            raise PhoneError("%s is on, but %s: turn it off" % (m["title"], m["problem"]))
    steps.next()
    notes = ml.start_save_backup(cfg)   # (first: the package step and the start both may write)
    steps.next()
    mended = ml.fix_headers(cfg)   # (put right without asking: an install would write the same)
    notes = list(notes) + ["%s was put right: its package header was missing or damaged." % t for t in mended["fixed"]]
    bad = _packages(ml, cfg, steps) if ml._pkg_in_use(cfg) else []
    if bad:
        text = "; ".join(bad)   # (build_package.header_template: a mod's package starts from an official one's header)
        raise PhoneError(NO_DLC if "no official DLC header" in text or "unpacks its DLC at its first start" in text else text)
    steps.next()
    problems, _expect = ml.check_installed(cfg)
    import phone_content
    import phone_online
    if problems:   # (the page Mods says it at that level or music pack, which can be removed there)
        phone_content.write_shown(_content(ml, cfg), data)
        raise PhoneError("; ".join(problems))
    from hodlib import enemyproxy   # (the lists of the installed chapters' enemies: on the PC the Mod Loader's page keeps them)
    try:
        enemies = enemyproxy.sync(cfg["exe"], ml.marketplace(cfg))
    except OSError as e:   # (SyncError is one)
        raise PhoneError("the enemies of the chapters could not be prepared: %s" % e) from None
    notes = list(notes) + enemies["problems"]
    steps.next()
    content = _content(ml, cfg)
    shown = content.shown()   # (for the page too: the start changes no chapter and no music pack)
    _needed(shown["chapters"], mods)
    steps.next()
    st = ml.start_setup(cfg)
    phone_content.write_shown(content, data, shown)
    steps.stopped()   # (the last moment: the start's file isn't there yet)
    # (build: the version of the app, which names the folder our files were unpacked to; another one prepares again)
    _write(start, {"env": st["env"], "mods": [m["id"] for m in st["act"]], "build": os.path.basename(ROOT)})
    os.remove(os.path.join(data, CHANGED))
    told = sum(not m.get("built_in") for m in st["act"])   # (the player's mods; not what is part of the game)
    return {"text": "Ready: %d mod%s on." % (told, "" if told == 1 else "s"), "mods": mods,
            "notes": [phone_online._here(str(n)) for n in notes + list(st.get("save_notes") or [])]}


STOPPED = ("prepare", "take_rom", "make_music", "add", "add_many", "add_host")   # (Stop is on the page while they work, and also counts while a mod's files are made)


def run(folder, command, argument=""):
    """One command -> the answer as JSON text. Never raises: the app has nobody to catch it."""
    try:
        if command in ("game_look", "game_build"):   # (before there is a game: phone_game.py)
            sys.path[:0] = [p for p in (TOOLS, HERE) if p not in sys.path]
            import phone_game
            return json.dumps(dict(phone_game.run(folder, command, argument), ok=True))
        ml = _open(folder)
        from hodlib import resrecipes
        resrecipes.STOP = _stop(os.path.join(_home(folder), "modloader")) if command in STOPPED else None
        cfg, data = ml.config(), os.path.join(_home(folder), "modloader")
        if command == "online_room":   # (its threads take the lock when they read the mods)
            import phone_room
            return json.dumps(dict({"ok": True}, **phone_room.run(ml, data, argument)))
        with ml.LOCK:
            _half_done(ml, cfg)
            import phone_content
            if command == "add" and phone_content.kind_of(argument, argument) in ("mod", None):
                _changed(data)   # (it may be a new version of a mod that is on)
                out = _add(ml, cfg, argument)
            elif command == "add" or command in phone_content.COMMANDS:
                _changed(data)
                content = _content(ml, cfg)
                try:
                    out = phone_content.run(content, data, command, argument)
                finally:   # (also after a refusal: what the screen shows is what is there)
                    phone_content.write_shown(content, data)
                out["mods"] = _mods(ml, cfg)
            elif command in ("save_records", "save_clear"):
                import phone_saves
                if command == "save_clear":   # (the start reads the save: it prepares again)
                    _changed(data)
                out = phone_saves.run(ml, cfg, command, argument)
            elif command == "remove":
                _changed(data)   # (what the mod put in place goes at the next prepare)
                own = ml.HODMODS.layout()[2].get(argument)
                if own and own.get("added") and not own.get("former"):   # (an update of a mod that comes with the app)
                    ml.HODMODS.remove_update(cfg, argument)
                else:
                    ml.HODMODS.remove(cfg, argument)
                out = {"text": "The mod was removed.", "mods": _mods(ml, cfg)}
            elif command == "list":
                out = {"text": "", "mods": _mods(ml, cfg)}
            elif command.startswith("online"):
                import phone_online
                if command not in phone_online.COMMANDS:
                    raise PhoneError("unknown command: %s" % command)
                if command == "online_match":
                    _changed(data)
                out = phone_online.run(ml, cfg, data, command, argument, _cant_now,
                                       lambda: _lacking(_content(ml, cfg).shown()["chapters"], _mods(ml, cfg)))
            elif command == "prepare":
                out = _prepare(ml, cfg, data)
            elif command in PC_EXTRAS:   # (profiles, overlaps, updates, character order, chapter music)
                import phone_extras
                out = phone_extras.run(ml, cfg, command, argument, _never, _cant_now, lambda: _lacking(_content(ml, cfg).shown()["chapters"], _mods(ml, cfg)),
                                       lambda: _changed(data))
                if command in ("profiles", "update_put", "update_back"):   # (problems.json and options.json are read without Python)
                    _mods(ml, cfg)
            else:
                raise PhoneError("unknown command: %s" % command)
            if command in ("list", "remove", "update_put", "update_back"):   # (a chapter may ask for what a mod's enemy needs)
                phone_content.write_shown(_content(ml, cfg), data)
        return json.dumps(dict({"ok": True}, **out))
    except BaseException as e:  # noqa: BLE001
        if type(e).__name__ == "Stopped" and type(e).__module__ == "hodlib.resrecipes":
            return json.dumps({"ok": False, "text": "stopped. The mods are prepared again before the game starts"})
        if not isinstance(e, Exception):
            raise
        if command in ("online_start", "take_rom", "make_music"):   # (its words can hold the host's address, or names of the player's files, and this goes into Android's log: only where, and what kind)
            traceback.print_tb(e.__traceback__)
            print(type(e).__name__, file=sys.stderr, flush=True)
        else:
            traceback.print_exc()
        text = (str(e) or type(e).__name__).removeprefix("the game was not started: ")   # (the app's page says that itself)
        said = isinstance(e, (PhoneError, ValueError)) or type(e).__module__.split(".")[0] in ("hodlib", "phone_missing", "modloader",
                                                                                              "phone_content")
        if not said and "phone_content" in sys.modules:
            text, said = sys.modules["phone_content"].said(e), True
        return json.dumps({"ok": False, "text": text if said else "something went wrong (%s: %s)" % (type(e).__name__, text)})


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4):
        raise SystemExit(__doc__)
    print(run(*sys.argv[1:]))
